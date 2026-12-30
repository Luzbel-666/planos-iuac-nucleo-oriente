"""
scripts/realismo/render_piloto_l4.py

Runner headless para Google Colab GPU L4 (24 GB VRAM, ~53 GB RAM)
en Blender 4.5.9 LTS + AgX - Medium High Contrast + Cycles GPU
(OPTIX con fallback CUDA) + OPENIMAGEDENOISE (RGB_ALBEDO_NORMAL, ACCURATE, GPU).
Jamas usa `denoiser = "OPTIX"`.

Lote piloto (5 tomas A/B 1:1 contra Storyboard):
  - P1 (v4_2): Exterior Airside / Torre + Azotea (mantiene TWR interior en modo REAL)
  - P2 (v7_2): Exterior Landside / Golden Hour L4 (HDRI 4K + Sol 10 deg 3100K + bruma calida)
  - P3 (v3_4): Interior PB Recepcion / Puertas de vidrio templado
  - P4 (v3_2): Aula PA con persianas translucidas
  - P5 (v5_4): Taller de Mecanica Kilo 02B
  Extras opcionales via `--shots`: P3B (v4_1), P4B (v5_2), P6 (v6_1), P7 (v2_5).

Uso en Colab L4:
  python render_piloto_l4.py --iter 1 --shots P1,P2,P3,P4,P5 --spp 96 --res 2560x1440 --tex-limit NONE
"""
from __future__ import annotations

import argparse
import ctypes
import gc
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

B45_DIR = Path("/content/blender45")
B45_BIN = B45_DIR / "blender"
B45_URL = "https://download.blender.org/release/Blender4.5/blender-4.5.9-linux-x64.tar.xz"
DRIVE_ROOT = Path("/content/drive/MyDrive/Planos IUAC")
DRIVE_BLEND_DEFAULT = DRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L4.blend"
LOCAL_BLEND_DEFAULT = Path("/content/10_MAESTRO_REALISMO_L4.blend")
ASSETS_DIR = Path("/content/l4_assets")
GOLDEN_HDRI_4K = ASSETS_DIR / "qwantani_late_afternoon_puresky_4k.exr"
GOLDEN_HDRI_2K = ASSETS_DIR / "qwantani_late_afternoon_puresky_2k.exr"
UA = {"User-Agent": "Mozilla/5.0"}
L4_CU_PER_HOUR_CONSERVATIVE = 4.8


def check_gpu() -> dict[str, Any]:
    res = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader"],
        capture_output=True,
        text=True,
    )
    info = res.stdout.strip()
    print(f"[PILOTO_L4] GPU: {info} {res.stderr.strip()}", flush=True)
    if res.returncode != 0 or not info:
        raise RuntimeError("No se detecto GPU NVIDIA en Colab — abortando (sin fallback CPU).")
    free = subprocess.run(["free", "-h"], capture_output=True, text=True)
    print(free.stdout.strip(), flush=True)
    return {"nvidia_smi": info}


def ensure_blender45() -> None:
    if not B45_BIN.is_file():
        t0 = time.time()
        print("[PILOTO_L4] Descargando Blender 4.5.9 LTS...", flush=True)
        tar_p = Path("/content/blender-4.5.9.tar.xz")
        subprocess.run(["wget", "-q", "-O", str(tar_p), B45_URL], check=True)
        B45_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-xf", str(tar_p), "-C", str(B45_DIR), "--strip-components=1"], check=True)
        tar_p.unlink(missing_ok=True)
        print(f"[PILOTO_L4] Blender 4.5.9 LTS listo en {time.time() - t0:.1f}s", flush=True)
    ver = subprocess.run([str(B45_BIN), "--version"], capture_output=True, text=True)
    if ver.returncode != 0:
        subprocess.run(["apt-get", "update", "-qq"], check=True)
        subprocess.run(
            [
                "apt-get", "install", "-y", "-qq",
                "libxrender1", "libxi6", "libxxf86vm1", "libxfixes3", "libgl1", "libegl1", "xvfb",
            ],
            check=True,
        )
        ver = subprocess.run([str(B45_BIN), "--version"], capture_output=True, text=True, check=True)
    print("[PILOTO_L4] " + ver.stdout.splitlines()[0], flush=True)


def _load_iuac_module(mod_name: str, rel_subpath: str):
    cand_roots: list[Path] = []
    here_parents = Path(__file__).resolve().parents
    if len(here_parents) >= 3:
        cand_roots.append(here_parents[2])
    cand_roots.extend([Path("/content/iuac_repo"), DRIVE_ROOT, Path("/content")])
    for root_cand in cand_roots:
        mod_path = root_cand / rel_subpath
        if mod_path.is_file():
            try:
                spec_mod = importlib.util.spec_from_file_location(mod_name, str(mod_path))
                if spec_mod and spec_mod.loader:
                    loaded = importlib.util.module_from_spec(spec_mod)
                    sys.modules[mod_name] = loaded
                    spec_mod.loader.exec_module(loaded)
                    return loaded, root_cand
            except Exception as exc:
                print(f"[PILOTO_L4] WARN no se pudo cargar {mod_path}: {exc}", flush=True)
    return None, None


def _check_nvidia_healthy() -> tuple[bool, str]:
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=20,
        )
        info = (res.stdout or "").strip()
        if res.returncode == 0 and info:
            return True, info
        return False, (res.stderr or info or f"nvidia-smi rc={res.returncode}").strip()
    except Exception as exc:
        return False, str(exc)


def _detect_default_handoff_path(out_dir: Path) -> Path:
    if DRIVE_ROOT.is_dir():
        return DRIVE_ROOT / "renders" / "trabajo" / "_pool_t4" / "T4_HANDOFF_NEEDED.json"
    return out_dir / "T4_HANDOFF_NEEDED.json"


def _emit_handoff(
    handoff_path: Path,
    *,
    action: str,
    reason: str,
    worker_id: str,
    completed_items: list[str],
    pending_items: list[str],
    last_error: str,
    resume_command: str,
    ram_peak_mb: float | None = None,
    top_heavy_objects_textures: list[Any] | None = None,
) -> None:
    rp_mod, _ = _load_iuac_module("iuac_core_rp_l4", "scripts/iuac_core/render_profile.py")
    if rp_mod is not None:
        rp_mod.write_t4_handoff_file(
            handoff_path,
            action=action,
            reason=reason,
            worker_id=worker_id,
            completed_items=completed_items,
            pending_items=pending_items,
            last_error=last_error,
            resume_command=resume_command,
            ram_peak_mb=ram_peak_mb,
            top_heavy_objects_textures=top_heavy_objects_textures,
        )
    else:
        payload = {
            "status": "T4_HANDOFF_REQUIRED",
            "action": action,
            "reason": reason,
            "worker_id": worker_id,
            "completed_items": completed_items,
            "pending_items": pending_items,
            "last_error": last_error,
            "resume_command": resume_command,
            "ram_peak_mb": ram_peak_mb,
            "top_heavy_objects_textures": top_heavy_objects_textures or [],
        }
        handoff_path.parent.mkdir(parents=True, exist_ok=True)
        handoff_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tag = "[ALERTA_ESCALAR_RAM]" if action == "ESCALATE_HIGHER_RAM_GPU" else "[ALERTA_T4_RELEVO]"
    print(f"{tag} action={action} reason={reason} -> {handoff_path}", flush=True)


def ensure_golden_hdri(tex4k_dir: Path | None = None) -> Path:
    if tex4k_dir is not None:
        for fn in (
            "qwantani_late_afternoon_puresky_4k_half16_zip.exr",
            "qwantani_late_afternoon_puresky_4k.exr",
        ):
            cand = tex4k_dir / "hdris" / fn
            if cand.is_file() and cand.stat().st_size > 1_000_000:
                print(f"[PILOTO_L4] HDRI Golden 4K (Half16 Hero) listo: {cand} ({cand.stat().st_size / 1048576:.1f} MB)", flush=True)
                return cand
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    if GOLDEN_HDRI_4K.is_file() and GOLDEN_HDRI_4K.stat().st_size > 1_000_000:
        print(f"[PILOTO_L4] HDRI Golden 4K listo: {GOLDEN_HDRI_4K.stat().st_size / 1048576:.1f} MB", flush=True)
        return GOLDEN_HDRI_4K
    try:
        req = urllib.request.Request("https://api.polyhaven.com/files/qwantani_late_afternoon_puresky", headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
        for res_key, dst in (("4k", GOLDEN_HDRI_4K), ("2k", GOLDEN_HDRI_2K)):
            try:
                url = data["hdri"][res_key]["exr"]["url"]
                print(f"[PILOTO_L4] Descargando Poly Haven Golden {res_key}...", flush=True)
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                    dst.write_bytes(r.read())
                print(f"[PILOTO_L4] HDRI Golden {res_key} OK: {dst.stat().st_size / 1048576:.1f} MB", flush=True)
                return dst
            except Exception as e:
                print(f"[PILOTO_L4] WARN fallo descarga {res_key}: {e}", flush=True)
    except Exception as e:
        print(f"[PILOTO_L4] WARN no se pudo consultar Poly Haven: {e}", flush=True)
    return GOLDEN_HDRI_2K if GOLDEN_HDRI_2K.is_file() else GOLDEN_HDRI_4K


def sync_blend(blend_path: Path) -> Path:
    def _ensure_shared_pool(local_blend: Path, drive_blend: Path) -> None:
        if local_blend.parent.name != "releases":
            return
        drive_shared = drive_blend.parent.parent / "tex_base_shared"
        local_shared = local_blend.parent.parent / "tex_base_shared"
        if not drive_shared.is_dir():
            return
        local_shared.mkdir(parents=True, exist_ok=True)
        copied = 0
        for f in drive_shared.iterdir():
            if not f.is_file():
                continue
            dst = local_shared / f.name
            if dst.is_file() and dst.stat().st_size == f.stat().st_size:
                continue
            tmp = dst.with_suffix(dst.suffix + ".part")
            shutil.copy2(f, tmp)
            os.replace(tmp, dst)
            copied += 1
        if copied:
            print(f"[PILOTO_L4] tex_base_shared sincronizado incrementalmente ({copied} archivos).", flush=True)

    if blend_path.is_file():
        print(f"[PILOTO_L4] Blend presente: {blend_path} ({blend_path.stat().st_size / 1048576:.1f} MB)", flush=True)
        if blend_path.parent.name == "releases":
            drive_cand = DRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "releases" / blend_path.name
            if drive_cand.is_file():
                _ensure_shared_pool(blend_path, drive_cand)
        return blend_path
    if blend_path.parent.name == "releases":
        drive_cand = DRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "releases" / blend_path.name
        if drive_cand.is_file():
            blend_path.parent.mkdir(parents=True, exist_ok=True)
            _ensure_shared_pool(blend_path, drive_cand)
            tmp = blend_path.with_suffix(blend_path.suffix + ".part")
            shutil.copy2(drive_cand, tmp)
            os.replace(tmp, blend_path)
            print(f"[PILOTO_L4] Release copiada desde Drive -> {blend_path}", flush=True)
            return blend_path
    if blend_path == LOCAL_BLEND_DEFAULT and DRIVE_BLEND_DEFAULT.is_file():
        t0 = time.time()
        print(f"[PILOTO_L4] Copiando {DRIVE_BLEND_DEFAULT.name} a SSD local...", flush=True)
        shutil.copy2(DRIVE_BLEND_DEFAULT, LOCAL_BLEND_DEFAULT)
        print(f"[PILOTO_L4] Copia lista en {time.time() - t0:.1f}s", flush=True)
        return LOCAL_BLEND_DEFAULT
    raise FileNotFoundError(f"No se encontro {blend_path} ni en Drive ({DRIVE_BLEND_DEFAULT}).")


def _get_vram_used_mb() -> int:
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
        )
        return int(r.stdout.strip().splitlines()[0]) if r.returncode == 0 and r.stdout.strip() else -1
    except Exception:
        return -1


def _host_ram_gib() -> float:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                kb = int(line.split()[1])
                return kb / (1024.0 * 1024.0)
    except Exception:
        pass
    return 64.0


# ---------------------------------------------------------------------------
# Codigo ejecutado dentro de Blender 4.5.9 LTS (--in-blender)
# ---------------------------------------------------------------------------
def _run_in_blender(args: argparse.Namespace) -> int:
    import bpy
    import math
    from mathutils import Vector

    if tuple(bpy.app.version) < (4, 5, 0):
        raise RuntimeError(
            f"Regla inviolable: render_piloto_l4.py requiere Blender >= 4.5.0 para AgX/BSDF v2/OIDN GPU; "
            f"detectado {bpy.app.version_string}."
        )

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    res_x, res_y = [int(v) for v in args.res.lower().split("x")]
    rp_mod, _ = _load_iuac_module("iuac_core_rp_l4_bl", "scripts/iuac_core/render_profile.py")
    fc_mod, _ = _load_iuac_module("iuac_core_fc_l4_bl", "scripts/iuac_core/frustum_culling.py")
    ts_mod, _ = _load_iuac_module("iuac_core_ts_l4_bl", "scripts/iuac_core/texture_swap_4k.py")
    hk_mod, _ = _load_iuac_module("iuac_core_hk_l4_bl", "scripts/iuac_core/lookdev_b45_hook.py")

    raw_tl = str(args.tex_limit or "OFF").strip().upper()
    tex_limit = rp_mod.normalize_tex_limit(raw_tl) if rp_mod is not None else ("OFF" if raw_tl in ("", "NONE", "OFF", "0") else raw_tl)
    preset_name = str(getattr(args, "preset", "HERO_4K_STILL") or "HERO_4K_STILL").upper()
    pcfg = rp_mod.PRESETS_T4.get(preset_name) if rp_mod is not None else None
    spp = int(args.spp) if int(args.spp) > 0 else int(pcfg["samples"] if pcfg else 128)
    selected = [s.strip().upper() for s in args.shots.split(",") if s.strip()]
    golden_hdri_path = Path(args.golden_hdri) if args.golden_hdri else GOLDEN_HDRI_4K
    tex4k_dir = Path(args.tex4k_dir) if getattr(args, "tex4k_dir", "") else None

    # Detectar soporte de scripts/iuac_core/sectores.py
    sectores_mod, sec_root = _load_iuac_module("iuac_core_sectores_l4", "scripts/iuac_core/sectores.py")
    sectores_json = None
    if sectores_mod is not None and sec_root is not None:
        json_cand = sec_root / "04_Trabajo en equipo" / "sectores_escena.json"
        sectores_json = json_cand if json_cand.is_file() else None
        print(f"[PILOTO_L4_BL] sectores.py cargado desde {sec_root} (json={sectores_json}).", flush=True)

    def mem_mb():
        rss = hwm = -1.0
        try:
            for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
                if line.startswith("VmRSS:"):
                    rss = round(int(line.split()[1]) / 1024.0, 1)
                elif line.startswith("VmHWM:"):
                    hwm = round(int(line.split()[1]) / 1024.0, 1)
        except Exception:
            pass
        return rss, hwm

    def trim_ram():
        gc.collect()
        try:
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except Exception:
            pass

    def setup_cycles_l4(scene, cur_res_x: int, cur_res_y: int, zone_type: str = "exterior", tile_override: int | None = None):
        if tuple(bpy.app.version) < (4, 5, 0):
            raise RuntimeError(f"Blender >= 4.5.0 requerido para AgX, detectado {bpy.app.version_string}.")
        req_backend = str(getattr(args, "backend", "OPTIX")).upper()
        if req_backend == "AUTO":
            req_backend = "OPTIX"
        eff_tile = int(tile_override) if tile_override else (int(args.tile_size) if int(getattr(args, "tile_size", 0)) > 0 else (512 if cur_res_x >= 3200 else 1024))
        lt_mode = str(getattr(args, "light_tree", "auto") or "auto").lower()

        if rp_mod is not None:
            info = rp_mod.apply_render_profile(
                bpy,
                scene,
                preset=preset_name,
                zone_type=zone_type,
                samples=spp,
                res_x=cur_res_x,
                res_y=cur_res_y,
                texture_limit=tex_limit,
                tile_size=eff_tile,
                preferred_backend=req_backend,
                require_b45_agx=True,
                require_gpu=True,
                allow_persistent_same_zone=False,
            )
            backend_used = info["backend"]
            gpus_used = info["gpus"]
        else:
            scene.view_settings.view_transform = "AgX"
            if scene.view_settings.view_transform != "AgX":
                raise RuntimeError("AgX no disponible — abortando (prohibido fallback Filmic).")
            try:
                scene.view_settings.look = "AgX - Medium High Contrast"
            except Exception:
                scene.view_settings.look = "None"
            scene.view_settings.exposure = 0.0
            scene.view_settings.gamma = 1.0

            prefs = bpy.context.preferences.addons["cycles"].preferences
            backend_used = ""
            gpus_used = []
            backends_to_try = ("OPTIX", "CUDA") if req_backend == "OPTIX" else ("CUDA",)
            for backend in backends_to_try:
                try:
                    prefs.compute_device_type = backend
                    prefs.get_devices()
                    gpus = [d for d in prefs.devices if d.type == backend]
                    if gpus:
                        for d in prefs.devices:
                            d.use = (d.type == backend)
                            if d.use:
                                gpus_used.append(f"{d.name} ({d.type})")
                        backend_used = backend
                        break
                except Exception as e:
                    print(f"[PILOTO_L4_BL] Backend {backend} no disp: {e}", flush=True)
            if not backend_used:
                raise RuntimeError("No hay GPU NVIDIA OPTIX/CUDA disponible — abortando (sin fallback CPU).")

            scene.render.engine = "CYCLES"
            scene.cycles.device = "GPU"
            scene.cycles.samples = spp
            scene.cycles.use_adaptive_sampling = True
            scene.cycles.adaptive_threshold = 0.010
            if hasattr(scene.cycles, "adaptive_min_samples"):
                scene.cycles.adaptive_min_samples = min(32, spp)
            scene.cycles.use_animated_seed = True
            if hasattr(scene.cycles, "pixel_filter_type"):
                scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
            if hasattr(scene.cycles, "filter_width"):
                scene.cycles.filter_width = 1.00
            if hasattr(scene.cycles, "sample_clamp_direct"):
                scene.cycles.sample_clamp_direct = 0.0
            if hasattr(scene.cycles, "sample_clamp_indirect"):
                scene.cycles.sample_clamp_indirect = 10.0
            if hasattr(scene.cycles, "caustics_reflective"):
                scene.cycles.caustics_reflective = False
            if hasattr(scene.cycles, "caustics_refractive"):
                scene.cycles.caustics_refractive = False
            if hasattr(scene.cycles, "blur_glossy"):
                scene.cycles.blur_glossy = 0.5
            scene.cycles.use_denoising = True
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
            scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
            if hasattr(scene.cycles, "denoising_prefilter"):
                scene.cycles.denoising_prefilter = "ACCURATE"
            if hasattr(scene.cycles, "denoising_use_gpu"):
                scene.cycles.denoising_use_gpu = True
            is_int = zone_type in ("pb_02b", "staircase_pa", "app_m5")
            scene.cycles.max_bounces = 12 if is_int else 10
            scene.cycles.diffuse_bounces = 6 if is_int else 4
            scene.cycles.glossy_bounces = 6 if is_int else 5
            scene.cycles.transmission_bounces = 10 if is_int else 8
            scene.cycles.transparent_max_bounces = 16
            if hasattr(scene.cycles, "volume_bounces"):
                scene.cycles.volume_bounces = 0
            if hasattr(scene.cycles, "texture_limit_render"):
                scene.cycles.texture_limit_render = tex_limit
            scene.cycles.use_auto_tile = True
            scene.cycles.tile_size = eff_tile
            scene.render.use_simplify = True
            scene.render.simplify_subdivision = 0
            scene.render.simplify_subdivision_render = 0
            scene.render.use_persistent_data = False
            scene.render.resolution_x = cur_res_x
            scene.render.resolution_y = cur_res_y
            scene.render.resolution_percentage = 100

        if scene.view_settings.view_transform != "AgX":
            raise RuntimeError(f"Transform inesperado: {scene.view_settings.view_transform} (requerido AgX).")
        if hasattr(scene.cycles, "use_light_tree"):
            if lt_mode == "on":
                scene.cycles.use_light_tree = True
            elif lt_mode == "off":
                scene.cycles.use_light_tree = False
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"

        print(
            f"[PILOTO_L4_BL] Blender={bpy.app.version_string} | CM={scene.view_settings.view_transform}/{scene.view_settings.look} "
            f"| Backend={backend_used} {gpus_used} | OIDN GPU | {cur_res_x}x{cur_res_y} | {spp} spp | "
            f"thr={scene.cycles.adaptive_threshold} | tex={tex_limit} | tile={eff_tile} | "
            f"light_tree={getattr(scene.cycles, 'use_light_tree', None)}",
            flush=True,
        )
        return backend_used

    def snapshot_layer_cols(scene):
        snap_ex, snap_hr = {}, {}

        def walk(lc):
            snap_ex[lc.name] = bool(lc.exclude)
            snap_hr[lc.name] = bool(lc.collection.hide_render)
            for ch in lc.children:
                walk(ch)

        walk(scene.view_layers[0].layer_collection)
        return snap_ex, snap_hr

    def force_twr_real_visible(scene, target_vl):
        # Asegurar consolas/interior TWR en modo REAL visibles desde el exterior (P1)
        # SIN reactivar las subcolecciones hermanas no-TWR (PB, PA, P2/APP, Recorrido Comun).
        for cname in ("SEC_02D_Piso3_Torre_TWR", "M2_TWR_Interior_Realista", "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL"):
            c = bpy.data.collections.get(cname)
            if c is not None:
                c.hide_viewport = False
                c.hide_render = False
        def _col_objs(root_col):
            out = []
            stack = [root_col]
            seen = set()
            while stack:
                cc = stack.pop()
                if cc is None or cc.name in seen:
                    continue
                seen.add(cc.name)
                out.extend(list(cc.objects))
                stack.extend(list(cc.children))
            return out

        sim_c = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
        if sim_c is not None:
            sim_c.hide_viewport = True
            sim_c.hide_render = True
            for o in _col_objs(sim_c):
                try:
                    o.hide_render = True
                except Exception:
                    pass
        real_c = bpy.data.collections.get("M2_Sim_Estado_REAL")
        if real_c is not None:
            for o in _col_objs(real_c):
                try:
                    o.hide_render = False
                except Exception:
                    pass

        targets = {"M2_TWR_Interior_Realista", "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL"}
        on_path = set()

        def _find_on_path(lc):
            if lc.name == "M2_Sim_Estado_SIMULADOR":
                return False
            hit = lc.name in targets
            for ch in lc.children:
                if _find_on_path(ch):
                    hit = True
            if hit:
                on_path.add(lc.name)
            return hit

        for top_ch in target_vl.layer_collection.children:
            _find_on_path(top_ch)

        def _apply_top_down(lc):
            if lc.name == "M2_Sim_Estado_SIMULADOR":
                lc.exclude = True
                lc.collection.hide_render = True
                return
            if lc.name in targets:
                lc.exclude = False
                lc.collection.hide_render = False
                for ch in lc.children:
                    _apply_top_down(ch)
                return
            if lc.name in on_path:
                was_ex = bool(lc.exclude)
                if was_ex:
                    lc.exclude = False
                    lc.collection.hide_render = False
                    for ch in lc.children:
                        if ch.name not in on_path:
                            ch.exclude = True
                for ch in lc.children:
                    if ch.name in on_path:
                        _apply_top_down(ch)

        for top_ch in target_vl.layer_collection.children:
            _apply_top_down(top_ch)
        target_vl.update()

    def _collect_vl_active_cols_and_counts(target_vl):
        active_cols = set()
        active_objs = set()
        active_lights = set()

        def walk(lc, parent_ex=False):
            eff_ex = parent_ex or bool(lc.exclude)
            if not eff_ex:
                active_cols.add(lc.collection)
                if not lc.collection.hide_render:
                    for o in lc.collection.objects:
                        active_objs.add(o)
                        if o.type == "LIGHT" and not o.hide_render:
                            active_lights.add(o)
            for ch in lc.children:
                walk(ch, eff_ex)

        walk(target_vl.layer_collection, False)
        return active_cols, active_objs, active_lights

    def prune_excluded_in_memory(scene, target_vl):
        n_objs_before = len(bpy.data.objects)
        n_imgs_before = len(bpy.data.images)
        _, protected_objs, _ = _collect_vl_active_cols_and_counts(target_vl)

        for nm in ("INT_FINAL_Edificio_IUAC_Root", "Sol_SVBC_Barcelona"):
            o = bpy.data.objects.get(nm)
            if o is not None:
                protected_objs.add(o)
        for o in bpy.data.objects:
            if o.type == "CAMERA":
                protected_objs.add(o)

        # Solo expandir hijos en colecciones realmente referenciadas por instancias o Geometry Nodes
        template_cols = set()
        seen_cols = set()
        seen_objs = set()
        seen_ngs = set()

        def _scan_node_tree(nt):
            if nt is None or nt in seen_ngs:
                return
            seen_ngs.add(nt)
            for node in nt.nodes:
                for attr in ("object", "collection"):
                    ref = getattr(node, attr, None)
                    if isinstance(ref, bpy.types.Object):
                        protected_objs.add(ref)
                    elif isinstance(ref, bpy.types.Collection):
                        template_cols.add(ref)
                for inp in node.inputs:
                    dv = getattr(inp, "default_value", None)
                    if isinstance(dv, bpy.types.Object):
                        protected_objs.add(dv)
                    elif isinstance(dv, bpy.types.Collection):
                        template_cols.add(dv)
                if node.type == "GROUP" and getattr(node, "node_tree", None) is not None:
                    _scan_node_tree(node.node_tree)

        changed = True
        while changed:
            changed = False
            for c in list(template_cols):
                if c in seen_cols:
                    continue
                seen_cols.add(c)
                changed = True
                for ch in c.children:
                    if ch not in template_cols:
                        template_cols.add(ch)
                for o in c.objects:
                    if o not in protected_objs:
                        protected_objs.add(o)
            for o in list(protected_objs):
                if o in seen_objs:
                    continue
                seen_objs.add(o)
                changed = True
                if o.parent is not None and o.parent not in protected_objs:
                    protected_objs.add(o.parent)
                if o.type == "EMPTY" and getattr(o, "instance_collection", None) is not None:
                    ic = o.instance_collection
                    if ic not in template_cols:
                        template_cols.add(ic)
                for mod in o.modifiers:
                    if mod.type == "NODES":
                        for k in mod.keys():
                            val = mod[k]
                            if isinstance(val, bpy.types.Object) and val not in protected_objs:
                                protected_objs.add(val)
                            elif isinstance(val, bpy.types.Collection) and val not in template_cols:
                                template_cols.add(val)
                        _scan_node_tree(getattr(mod, "node_group", None))

        to_remove = [o for o in bpy.data.objects if o not in protected_objs]
        if to_remove:
            if hasattr(bpy.data, "batch_remove"):
                bpy.data.batch_remove(to_remove)
            else:
                for o in to_remove:
                    bpy.data.objects.remove(o, do_unlink=True)

        for _ in range(2):
            try:
                bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
            except Exception:
                pass
        trim_ram()
        rss, hwm = mem_mb()
        n_objs_after = len(bpy.data.objects)
        n_imgs_after = len(bpy.data.images)
        print(
            f"[PILOTO_L4_BL] PRUNE_EXCLUDED: objs={n_objs_before}->{n_objs_after} "
            f"imgs={n_imgs_before}->{n_imgs_after} RAM={rss}/{hwm}MB",
            flush=True,
        )
        return {
            "objs_before": n_objs_before,
            "objs_after": n_objs_after,
            "imgs_before": n_imgs_before,
            "imgs_after": n_imgs_after,
        }

    def _sync_compositor_rlayers(scene, vl_name: str):
        if getattr(scene, "use_nodes", False) and getattr(scene, "node_tree", None):
            for node in scene.node_tree.nodes:
                if node.type == "R_LAYERS" and node.layer != vl_name:
                    node.layer = vl_name

    def apply_fallback_zone(scene, zone, snap_ex, snap_hr, target_vl):
        def should_exclude(name, parent_ex):
            if parent_ex:
                return True
            nl = name.lower()
            if name == "Scene Collection":
                return False
            if zone in ("exterior_day", "exterior_golden"):
                if any(k in nl for k in ("m1_pa_", "m5_", "pb_ala_este_02b", "m6_", "07b_int_", "realismo_volumetria_hero")):
                    return True
                return False
            if zone == "pb_02b":
                return any(k in nl for k in (
                    "m5_", "m1_pa_", "m2_twr_interior", "entorno_50km",
                    "grama_3d", "terreno_modulos", "pantano", "cerros", "hangar",
                    "m4_", "m3_", "bismarckia", "cerca", "garita", "vias_acceso",
                    "carport", "vehic", "auto", "estacionamiento", "deportiv",
                    "horizonte", "conas", "postes", "flora", "arbol", "palma",
                    "realismo_cloud_gobo", "realismo_volumetria_hero",
                ))
            if zone == "staircase_pa":
                return any(k in nl for k in (
                    "m5_", "pb_ala_este_02b", "m6_", "m2_twr_interior", "entorno_50km",
                    "grama_3d", "terreno_modulos", "pantano", "cerros", "hangar",
                    "m4_", "m3_", "bismarckia", "cerca", "garita", "vias_acceso",
                    "carport", "vehic", "auto", "estacionamiento", "deportiv",
                    "horizonte", "conas", "postes", "flora", "arbol", "palma",
                    "realismo_cloud_gobo",
                ))
            if zone == "app_m5":
                return any(k in nl for k in (
                    "pb_ala_este_02b", "m6_", "m1_pa_", "m2_twr_interior", "entorno_50km",
                    "grama_3d", "terreno_modulos", "pantano", "cerros", "hangar",
                    "m4_", "m3_", "bismarckia", "cerca", "garita", "vias_acceso",
                    "carport", "vehic", "auto", "estacionamiento", "deportiv",
                    "horizonte", "conas", "postes", "flora", "arbol", "palma",
                    "realismo_cloud_gobo",
                ))
            return False

        def walk(lc, parent_ex=False):
            name = lc.name
            if name == "Scene Collection":
                for ch in lc.children:
                    walk(ch, False)
                return
            nl = name.lower()
            force_keep = (
                (zone == "pb_02b" and "pb_ala_este_02b" in nl)
                or (zone == "app_m5" and "m5_" in nl)
                or (zone == "staircase_pa" and ("m1_pa_" in nl or "07b_int_" in nl))
                or (zone in ("exterior_day", "exterior_golden") and "realismo_cloud_gobo" in nl)
            )
            ex = should_exclude(name, parent_ex)
            lc.exclude = False if force_keep else (snap_ex.get(name, False) or ex)
            lc.collection.hide_render = False if force_keep else (snap_hr.get(name, False) or ex)
            for ch in lc.children:
                walk(ch, lc.exclude)

        walk(target_vl.layer_collection, False)
        _sync_compositor_rlayers(scene, target_vl.name)
        target_vl.update()

    def set_zone(scene, zone, snap_ex, snap_hr, keep_twr_real=False):
        vl_map = {
            "exterior_day": "VL_Exterior_Aereo_50km",
            "exterior_facade": "VL_Exterior_Cercano_Fachada",
            "exterior_golden": "VL_Exterior_Aereo_50km",
            "pb_02b": "VL_Interior_PB_Ala_Este",
            "staircase_pa": "VL_Interior_PA",
            "app_m5": "VL_Interior_APP",
        }
        desired_name = vl_map.get(zone, "ViewLayer")
        target_vl = scene.view_layers.get(desired_name) or scene.view_layers[0]
        for vl in scene.view_layers:
            vl.use = (vl.name == target_vl.name)
        try:
            bpy.context.window.view_layer = target_vl
        except Exception:
            pass

        has_vl = any(vl.name.startswith("VL_") for vl in scene.view_layers)
        if sectores_mod is not None and has_vl and zone in vl_map:
            try:
                sectores_mod.aplicar_perfil_sector(
                    scene,
                    target_vl.name,
                    view_layer=target_vl,
                    sync_compositor=True,
                    json_path=sectores_json,
                )
            except Exception as exc:
                print(f"[PILOTO_L4_BL] WARN aplicar_perfil_sector fallo ({exc}), usando fallback.", flush=True)
                apply_fallback_zone(scene, zone, snap_ex, snap_hr, target_vl)
        else:
            apply_fallback_zone(scene, zone, snap_ex, snap_hr, target_vl)
            _sync_compositor_rlayers(scene, target_vl.name)

        if keep_twr_real:
            force_twr_real_visible(scene, target_vl)

        active_vls = sum(1 for vl in scene.view_layers if vl.use)
        assert active_vls == 1, f"Se esperaba exactamente 1 ViewLayer activo, hay {active_vls}"
        return target_vl

    def world_env_snapshot(scene):
        info = {"nodes": [], "sun": None, "bg_sky": None}
        w = scene.world
        if w and w.use_nodes and w.node_tree:
            for n in w.node_tree.nodes:
                if n.type == "TEX_ENVIRONMENT":
                    info["nodes"].append((n, n.image))
                elif n.type == "BACKGROUND":
                    ci = n.inputs.get("Color")
                    if ci and ci.is_linked and ci.links[0].from_node.type == "TEX_ENVIRONMENT":
                        info["bg"] = (n, float(n.inputs["Strength"].default_value))
                    else:
                        info["bg_sky"] = (n, float(n.inputs["Strength"].default_value))
                elif n.type == "MAPPING":
                    info["mapping"] = (n, n.inputs["Rotation"].default_value[:])
        sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
        if sun and sun.type == "LIGHT":
            info["sun"] = (
                sun,
                sun.rotation_euler.copy(),
                float(sun.data.energy),
                tuple(sun.data.color),
                float(getattr(sun.data, "angle", 0.015)),
            )
        return info

    def set_golden_mist_compositor(scene, active: bool, target_vl):
        if not scene.use_nodes or scene.node_tree is None:
            return
        nt = scene.node_tree
        base_mix = nt.nodes.get("Mix")
        # Remover nodos de bruma previos
        old_mix = nt.nodes.get("IUAC_L4_GoldenMistMix")
        if old_mix is not None:
            src_in = old_mix.inputs[1] if old_mix.bl_idname == "CompositorNodeMixRGB" else old_mix.inputs[6]
            out_s = old_mix.outputs[0] if old_mix.bl_idname == "CompositorNodeMixRGB" else old_mix.outputs[2]
            if src_in.is_linked:
                prev = src_in.links[0].from_socket
                for lk in list(out_s.links):
                    nt.links.new(prev, lk.to_socket)
        for n in list(nt.nodes):
            if n.name.startswith("IUAC_L4_GoldenMist"):
                nt.nodes.remove(n)

        # Guardar / restaurar bruma base azul-gris del compositor para evitar doble acumulacion de Mist
        if base_mix is not None and base_mix.type == "MIX_RGB":
            if active:
                if not hasattr(set_golden_mist_compositor, "_saved_base_mist"):
                    set_golden_mist_compositor._saved_base_mist = {}
                saved_bm = set_golden_mist_compositor._saved_base_mist
                fac_in = base_mix.inputs.get("Fac") or base_mix.inputs[0]
                if "fac_val" not in saved_bm:
                    saved_bm["fac_val"] = float(fac_in.default_value)
                    saved_bm["fac_from"] = (
                        (fac_in.links[0].from_node.name, fac_in.links[0].from_socket.name)
                        if fac_in.is_linked
                        else None
                    )
                for lk in list(fac_in.links):
                    nt.links.remove(lk)
                fac_in.default_value = 0.0
            else:
                saved_bm = getattr(set_golden_mist_compositor, "_saved_base_mist", None)
                if saved_bm:
                    fac_in = base_mix.inputs.get("Fac") or base_mix.inputs[0]
                    fac_in.default_value = saved_bm.get("fac_val", 0.0)
                    f_ref = saved_bm.get("fac_from")
                    if f_ref is not None:
                        fn_n = nt.nodes.get(f_ref[0])
                        if fn_n is not None and f_ref[1] in fn_n.outputs:
                            nt.links.new(fn_n.outputs[f_ref[1]], fac_in)
                    saved_bm.clear()

        if not active:
            return

        target_vl.use_pass_mist = True
        scene.world.mist_settings.start = 1600.0
        scene.world.mist_settings.depth = 20000.0
        scene.world.mist_settings.falloff = "QUADRATIC"

        rl = next((n for n in nt.nodes if n.type == "R_LAYERS"), None)
        comp = next((n for n in nt.nodes if n.type == "COMPOSITE"), None)
        if rl is None or comp is None or "Mist" not in rl.outputs:
            return
        tgt_in = comp.inputs["Image"]
        if not tgt_in.is_linked:
            return
        src = tgt_in.links[0].from_socket

        mr = nt.nodes.new("CompositorNodeMapRange")
        mr.name = "IUAC_L4_GoldenMistRng"
        mr.use_clamp = True
        mr.inputs["From Min"].default_value = 0.0
        mr.inputs["From Max"].default_value = 1.0
        mr.inputs["To Min"].default_value = 0.0
        mr.inputs["To Max"].default_value = 0.10
        mr.location = (comp.location.x - 560, comp.location.y - 200)
        nt.links.new(rl.outputs["Mist"], mr.inputs["Value"])

        # Mascara de cielo: Mist >= 0.995 (cielo/nubes) recibe 0.0 de tinte atmosferico
        sky_mr = nt.nodes.new("CompositorNodeMapRange")
        sky_mr.name = "IUAC_L4_GoldenMistSkyMask"
        sky_mr.use_clamp = True
        sky_mr.inputs["From Min"].default_value = 0.985
        sky_mr.inputs["From Max"].default_value = 0.999
        sky_mr.inputs["To Min"].default_value = 1.0
        sky_mr.inputs["To Max"].default_value = 0.0
        sky_mr.location = (comp.location.x - 560, comp.location.y - 420)
        nt.links.new(rl.outputs["Mist"], sky_mr.inputs["Value"])

        mul = nt.nodes.new("CompositorNodeMath")
        mul.name = "IUAC_L4_GoldenMistMul"
        mul.operation = "MULTIPLY"
        mul.location = (comp.location.x - 360, comp.location.y - 260)
        nt.links.new(mr.outputs["Value"], mul.inputs[0])
        nt.links.new(sky_mr.outputs["Value"], mul.inputs[1])

        mist_col = (0.74, 0.77, 0.76, 1.0)
        try:
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type = "RGBA"
            mx.blend_type = "MIX"
            mx.name = "IUAC_L4_GoldenMistMix"
            mx.location = (comp.location.x - 180, comp.location.y)
            mx.inputs[7].default_value = mist_col
            nt.links.new(mul.outputs["Value"], mx.inputs[0])
            nt.links.new(src, mx.inputs[6])
            nt.links.new(mx.outputs[2], tgt_in)
        except Exception:
            mx = nt.nodes.new("CompositorNodeMixRGB")
            mx.blend_type = "MIX"
            mx.name = "IUAC_L4_GoldenMistMix"
            mx.location = (comp.location.x - 180, comp.location.y)
            mx.inputs[2].default_value = mist_col
            nt.links.new(mul.outputs["Value"], mx.inputs[0])
            nt.links.new(src, mx.inputs[1])
            nt.links.new(mx.outputs[0], tgt_in)

    def apply_golden_world(scene, snap, active: bool, target_vl, rot_z_deg: float = 120.0):
        if active and golden_hdri_path.is_file():
            img = bpy.data.images.load(str(golden_hdri_path), check_existing=True)
            for cs in ("Linear Rec.709", "Linear", "Non-Color"):
                try:
                    img.colorspace_settings.name = cs
                    break
                except Exception:
                    pass
            for n, _orig in snap["nodes"]:
                n.image = img
            if "bg" in snap:
                snap["bg"][0].inputs["Strength"].default_value = 0.52
            if "bg_sky" in snap and snap["bg_sky"] is not None:
                snap["bg_sky"][0].inputs["Strength"].default_value = 1.05
            if "mapping" in snap:
                rx, ry, _ = snap["mapping"][1]
                snap["mapping"][0].inputs["Rotation"].default_value = (rx, ry, math.radians(rot_z_deg))
            if snap["sun"]:
                sun = snap["sun"][0]
                # Sol bajo ~12.4 deg elevacion proyectando sombras arriba-izquierda (~150 deg / 10:30)
                sun_dir_to_sky = Vector((-0.94, -0.14, 0.215)).normalized()
                sun.rotation_euler = (-sun_dir_to_sky).to_track_quat("-Z", "Y").to_euler()
                sun.data.energy = 10.5
                sun.data.color = (1.0, 0.72, 0.42)
                sun.data.angle = math.radians(0.65)
        else:
            for n, orig_img in snap["nodes"]:
                n.image = orig_img
            if "bg" in snap:
                snap["bg"][0].inputs["Strength"].default_value = snap["bg"][1]
            if "bg_sky" in snap and snap["bg_sky"] is not None:
                snap["bg_sky"][0].inputs["Strength"].default_value = snap["bg_sky"][1]
            if "mapping" in snap:
                snap["mapping"][0].inputs["Rotation"].default_value = snap["mapping"][1]
            if snap["sun"]:
                sun, orig_rot, orig_e, orig_c, orig_a = snap["sun"]
                sun.rotation_euler = orig_rot
                sun.data.energy = orig_e
                sun.data.color = orig_c
                sun.data.angle = orig_a
        set_golden_mist_compositor(scene, active, target_vl)
        target_vl.update()

    def apply_p4_sunbeams(scene, snap, active: bool, r_rot, saved=None):
        if active:
            saved_panels = []
            for pname in ("Panel_L_Alfa_1_Luz", "Panel_L_Alfa_2_Luz"):
                po = bpy.data.objects.get(pname)
                if po and po.type == "LIGHT":
                    saved_panels.append((po, float(po.data.energy), tuple(po.data.color)))
                    po.data.energy = 72.0
                    po.data.color = (0.95, 0.98, 1.0)
            if snap["sun"]:
                sun = snap["sun"][0]
                to_sun = (r_rot @ Vector((0.45, -0.82, 0.34)).normalized()).normalized()
                sun.rotation_euler = (-to_sun).to_track_quat("-Z", "Y").to_euler()
                sun.data.energy = 14.0
                sun.data.color = (1.0, 0.90, 0.74)
                sun.data.angle = math.radians(1.0)
            if "bg" in snap:
                snap["bg"][0].inputs["Strength"].default_value = 0.95
            return saved_panels
        if saved:
            for po, oe, oc in saved:
                po.data.energy = oe
                po.data.color = oc
        return None

    def make_cam(scene, name, loc, tgt, lens, fstop):
        cd = bpy.data.cameras.get(name) or bpy.data.cameras.new(name)
        cd.lens = float(lens)
        cd.sensor_width = 36.0
        cd.clip_start = 0.08
        cd.clip_end = 60000.0
        cd.dof.use_dof = True
        cd.dof.aperture_blades = 9
        cd.dof.aperture_fstop = float(fstop)
        cd.dof.focus_distance = max(1.0, (Vector(tgt) - Vector(loc)).length)
        co = bpy.data.objects.get(name)
        if co is None:
            co = bpy.data.objects.new(name, cd)
            scene.collection.objects.link(co)
        co.data = cd
        co.location = Vector(loc)
        co.rotation_euler = (Vector(tgt) - co.location).to_track_quat("-Z", "Y").to_euler()
        return co

    def add_temp_light(scene, name, loc, energy=65.0, color=(1.0, 0.96, 0.90), size=1.1, spread_deg=105.0):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = float(energy) * 0.65
        ld.color = color
        ld.shape = "SQUARE"
        ld.size = size
        if hasattr(ld, "spread"):
            ld.spread = math.radians(spread_deg)
        lo = bpy.data.objects.new(name, ld)
        lo.location = Vector(loc)
        scene.collection.objects.link(lo)
        return lo

    def verify_png(png_path: Path) -> dict[str, Any]:
        if rp_mod is not None:
            try:
                v = rp_mod.verify_rendered_png(png_path)
                return {
                    "ok": v["ok"],
                    "error_code": v["error_code"],
                    "mean_luma": v["mean_luma_norm"],
                    "mean_luma_255": v["mean_luma"],
                    "mean_luma_norm": v["mean_luma_norm"],
                    "max_luma": round(1.0, 4) if v["mean_luma"] > 5.0 else 0.0,
                    "clip_white_pct": v["clip_white_pct"],
                    "crush_black_pct": v["crush_black_pct"],
                    "magenta_pct": v["magenta_pct"],
                }
            except ImportError:
                pass
        img = bpy.data.images.load(str(png_path), check_existing=False)
        try:
            px = img.pixels[:]
            n = len(px) // 4
            if n <= 0:
                return {"ok": False, "error_code": "ERR_EMPTY", "mean_luma": 0.0, "mean_luma_norm": 0.0, "max_luma": 0.0, "clip_white_pct": 0.0, "crush_black_pct": 100.0, "magenta_pct": 0.0}
            step = max(1, n // 4000)
            s = mx = 0.0
            mag = cw = cb = cnt = 0
            for i in range(0, n, step):
                b = i * 4
                r, g, bl = px[b], px[b + 1], px[b + 2]
                luma = 0.2126 * r + 0.7152 * g + 0.0722 * bl
                pmx = max(r, g, bl)
                s += luma
                mx = max(mx, pmx)
                if pmx >= 0.992:
                    cw += 1
                if pmx <= 0.02:
                    cb += 1
                if r > 0.85 and g < 0.15 and bl > 0.85:
                    mag += 1
                cnt += 1
            ml = round(s / max(1, cnt), 4)
            mp = round(100.0 * mag / max(1, cnt), 3)
            return {
                "ok": (ml >= 0.02 and mp <= 0.1),
                "error_code": "OK" if (ml >= 0.02 and mp <= 0.1) else "ERR_CHECK",
                "mean_luma": ml,
                "mean_luma_norm": ml,
                "max_luma": round(mx, 4),
                "clip_white_pct": round(100.0 * cw / max(1, cnt), 3),
                "crush_black_pct": round(100.0 * cb / max(1, cnt), 3),
                "magenta_pct": mp,
            }
        finally:
            bpy.data.images.remove(img)

    scene = bpy.context.scene
    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None, "Falta INT_FINAL_Edificio_IUAC_Root"
    R = root.matrix_world.copy()

    def bw(x, y, z):
        return R @ Vector((x, y, z))

    snap_ex, snap_hr = snapshot_layer_cols(scene)
    ws = world_env_snapshot(scene)

    # Coordenadas exactas identicas a render_storyboard_t4.py para A/B 1:1 + Gate 4 C1..C5
    catalog = {
        "C1": {
            "sid": "v2_5_facade_l8", "file": "C1_v2_5_fachada_vidrio_2k.png", "zone": "exterior_facade",
            "loc": bw(-1.5, -18.0, 2.8), "tgt": bw(-3.0, 28.0, 13.8), "lens": 26.0, "fstop": 5.0,
            "exp": 0.25, "keep_twr_real": True, "golden": False, "tlights": [], "cam_existing": None,
        },
        "C2": {
            "sid": "v7_2_aerea_golden_l8", "file": "C2_v7_2_aerea_golden_2k.png", "zone": "exterior_golden",
            "loc": Vector((-95.0, 48.0, 44.0)), "tgt": Vector((75.0, -25.0, 6.0)), "lens": 26.0, "fstop": 7.1,
            "exp": -0.18, "keep_twr_real": False, "golden": True, "golden_rot": 120.0, "tlights": [], "cam_existing": None,
        },
        "C3": {
            "sid": "v3_4_aula_pa_l8", "file": "C3_v3_4_aula_pa_2k.png", "zone": "staircase_pa",
            "loc": bw(-1.60, 7.00, 6.08), "tgt": bw(4.30, 7.00, 5.65), "lens": 21.0, "fstop": 4.0,
            "exp": 0.25, "keep_twr_real": False, "golden": False, "tlights": [], "cam_existing": None,
        },
        "C4": {
            "sid": "v4_1_recepcion_pb_l8", "file": "C4_v4_1_recepcion_pb_2k.png", "zone": "pb_02b",
            "loc": bw(7.80, 1.15, 1.60), "tgt": bw(6.45, 7.60, 1.42), "lens": 20.0, "fstop": 3.8,
            "exp": -0.15, "keep_twr_real": False, "golden": False, "tlights": [], "cam_existing": None,
        },
        "C5": {
            "sid": "v2_5_fachada_4k_stress", "file": "C5_v2_5_fachada_4k_stress.png", "zone": "exterior_facade",
            "loc": bw(-1.5, -18.0, 2.8), "tgt": bw(-3.0, 28.0, 13.8), "lens": 26.0, "fstop": 5.0,
            "exp": 0.25, "keep_twr_real": True, "golden": False, "tlights": [], "cam_existing": None,
            "res_override": (3840, 2160), "tile_override": 512,
        },
        "P1": {
            "sid": "v4_2", "file": "P1_v4_2_ext_airside_torre_azotea.png", "zone": "exterior_day",
            "loc": bw(3.0, 56.0, 2.4), "tgt": bw(-3.0, 30.0, 14.2), "lens": 26.0, "fstop": 5.0,
            "exp": 0.0, "keep_twr_real": True, "golden": False, "tlights": [], "cam_existing": None,
        },
        "P2": {
            "sid": "v7_2", "file": "P2_v7_2_ext_landside_golden.png", "zone": "exterior_golden",
            "loc": Vector((-95.0, 48.0, 44.0)), "tgt": Vector((75.0, -25.0, 6.0)), "lens": 26.0, "fstop": 7.1,
            "exp": -0.18, "keep_twr_real": False, "golden": True, "golden_rot": 120.0, "tlights": [], "cam_existing": None,
        },
        "P3": {
            "sid": "v3_4", "file": "P3_v3_4_int_pb_puertas_vidrio.png", "zone": "pb_02b",
            "loc": bw(9.95, 15.95, 1.62), "tgt": bw(24.50, 15.95, 1.50), "lens": 22.0, "fstop": 3.8,
            "exp": -0.15, "keep_twr_real": False, "golden": False,
            "tlights": [
                {"loc": bw(12.0, 16.0, 2.75), "e": 65.0, "c": (1.0, 0.97, 0.92)},
                {"loc": bw(21.0, 16.0, 2.75), "e": 75.0, "c": (1.0, 0.97, 0.92)},
            ],
            "cam_existing": None,
        },
        "P4": {
            "sid": "v3_2", "file": "P4_v3_2_int_aula_pa_persianas.png", "zone": "staircase_pa",
            "loc": bw(-15.42, 1.72, 6.12), "tgt": bw(-20.90, -0.55, 5.55), "lens": 17.5, "fstop": 4.0,
            "exp": 0.15, "keep_twr_real": False, "golden": False, "p4_sunbeams": True,
            "tlights": [],
            "cam_existing": None,
        },
        "P5": {
            "sid": "v5_4", "file": "P5_v5_4_int_taller_kilo_02b.png", "zone": "pb_02b",
            "loc": bw(26.25, 18.25, 1.48), "tgt": bw(29.10, 19.85, 1.12), "lens": 18.0, "fstop": 3.8,
            "exp": 0.0, "keep_twr_real": False, "golden": False,
            "tlights": [{"loc": bw(27.94, 19.44, 2.70), "e": 85.0, "c": (1.0, 0.98, 0.94)}],
            "cam_existing": None,
        },
        # Extras opcionales
        "P3B": {
            "sid": "v4_1", "file": "P3B_v4_1_int_pb_recepcion.png", "zone": "pb_02b",
            "loc": bw(7.80, 1.15, 1.60), "tgt": bw(6.45, 7.60, 1.42), "lens": 20.0, "fstop": 3.8,
            "exp": -0.15, "keep_twr_real": False, "golden": False,
            "tlights": [
                {"loc": bw(6.8, 2.8, 2.65), "e": 80.0, "c": (1.0, 0.97, 0.92)},
                {"loc": bw(6.2, 6.8, 2.65), "e": 65.0, "c": (1.0, 0.97, 0.92)},
            ],
            "cam_existing": None,
        },
        "P4B": {
            "sid": "v5_2", "file": "P4B_v5_2_int_aula_it_mike.png", "zone": "pb_02b",
            "loc": bw(26.15, 26.25, 1.68), "tgt": bw(29.55, 22.15, 1.12), "lens": 17.5, "fstop": 3.8,
            "exp": 0.0, "keep_twr_real": False, "golden": False,
            "tlights": [{"loc": bw(27.94, 24.00, 2.70), "e": 80.0, "c": (0.96, 0.98, 1.0)}],
            "cam_existing": None,
        },
        "P6": {
            "sid": "v6_1", "file": "P6_v6_1_int_app_simulador.png", "zone": "app_m5",
            "loc": bw(-0.90, 27.95, 9.65), "tgt": bw(-3.80, 32.00, 9.10), "lens": 19.0, "fstop": 3.8,
            "exp": 0.05, "keep_twr_real": False, "golden": False,
            "tlights": [{"loc": bw(-3.10, 30.50, 10.40), "e": 32.0, "c": (0.30, 0.68, 1.0)}],
            "cam_existing": "CAM_M5_QA_01_General_Puerta_SE",
        },
        "P7": {
            "sid": "v2_5", "file": "P7_v2_5_int_escalera_sol.png", "zone": "staircase_pa",
            "loc": bw(-10.0, 0.5, 2.5), "tgt": bw(-6.0, 5.0, 5.5), "lens": 24.0, "fstop": 3.8,
            "exp": 0.0, "keep_twr_real": False, "golden": False, "tlights": [],
            "cam_existing": "Cam_M1_QA_04_Escalera_Curva_INT2_PA",
        },
        "QA07": {
            "sid": "qa07_apron", "file": "QA07_ext_airside_apron_limpio.png", "zone": "exterior_day",
            "loc": Vector((160.0, -40.0, 75.0)), "tgt": Vector((-10.0, 20.0, 6.0)), "lens": 28.0, "fstop": 8.0,
            "exp": 0.0, "keep_twr_real": False, "golden": False, "tlights": [],
            "cam_existing": "Cam_M4_02_Terminal2_IUAC_Plataforma",
        },
        "PA_BRAVO": {
            "sid": "qa_pa_bravo", "file": "QA_PA_Bravo.png", "zone": "staircase_pa",
            "loc": bw(-12.15, -0.68, 6.05), "tgt": bw(-6.50, 0.55, 5.45), "lens": 17.5, "fstop": 4.0,
            "exp": 0.15, "keep_twr_real": False, "golden": False, "p4_sunbeams": False,
            "tlights": [],
            "cam_existing": None,
        },
        "PA_PASAB": {
            "sid": "qa_pa_pasab", "file": "QA_PA_PasAB.png", "zone": "staircase_pa",
            "loc": bw(-13.95, 2.25, 6.08), "tgt": bw(-14.02, -2.20, 5.55), "lens": 17.5, "fstop": 4.0,
            "exp": 0.15, "keep_twr_real": False, "golden": False, "p4_sunbeams": False,
            "tlights": [],
            "cam_existing": None,
        },
        "PA_CHARLIE": {
            "sid": "qa_pa_charlie", "file": "QA_PA_Charlie.png", "zone": "staircase_pa",
            "loc": bw(-1.60, 7.00, 6.08), "tgt": bw(4.30, 7.00, 5.65), "lens": 21.0, "fstop": 4.0,
            "exp": 0.15, "keep_twr_real": False, "golden": False, "p4_sunbeams": False,
            "tlights": [],
            "cam_existing": None,
        },
        "PA_ECO": {
            "sid": "qa_pa_eco", "file": "QA_PA_Eco.png", "zone": "staircase_pa",
            "loc": bw(-12.85, 26.10, 6.12), "tgt": bw(-8.40, 30.20, 5.85), "lens": 18.0, "fstop": 4.0,
            "exp": 0.15, "keep_twr_real": False, "golden": False, "p4_sunbeams": False,
            "tlights": [],
            "cam_existing": None,
        },
        "PA_VESTN": {
            "sid": "qa_pa_vestn", "file": "QA_PA_VestN.png", "zone": "staircase_pa",
            "loc": bw(-4.88, 26.60, 6.08), "tgt": bw(-4.88, 31.30, 5.70), "lens": 20.0, "fstop": 4.0,
            "exp": 0.15, "keep_twr_real": False, "golden": False, "p4_sunbeams": False,
            "tlights": [],
            "cam_existing": None,
        },
        "PA_DELTA": {
            "sid": "qa_pa_delta", "file": "QA_PA_Delta.png", "zone": "staircase_pa",
            "loc": bw(-3.75, 31.18, 6.25), "tgt": bw(-1.60, 27.55, 5.55), "lens": 18.0, "fstop": 4.0,
            "exp": 0.15, "keep_twr_real": False, "golden": False, "p4_sunbeams": False,
            "tlights": [],
            "cam_existing": None,
        },
        "PA_EXT_SUR": {
            "sid": "qa_pa_ext_sur", "file": "QA_PA_Ext_Sur.png", "zone": "exterior_day",
            "loc": bw(-16.0, -24.0, 7.5), "tgt": bw(-14.0, -1.0, 5.8), "lens": 28.0, "fstop": 5.6,
            "exp": 0.0, "keep_twr_real": True, "golden": False, "tlights": [],
            "cam_existing": None,
        },
        "QA_ROOF_NW": {
            "sid": "qa_roof_nw", "file": "QA_Roof_NW_Barandal.png", "zone": "exterior_day",
            "loc": bw(-58.0, 52.0, 14.5), "tgt": bw(-37.0, 34.5, 4.5), "lens": 28.0, "fstop": 5.6,
            "exp": 0.0, "keep_twr_real": True, "golden": False, "tlights": [],
            "cam_existing": None,
        },
        "QA_ROOF_NE": {
            "sid": "qa_roof_ne", "file": "QA_Roof_NE_Barandal.png", "zone": "exterior_day",
            "loc": bw(48.0, 52.0, 14.5), "tgt": bw(28.0, 36.5, 4.5), "lens": 28.0, "fstop": 5.6,
            "exp": 0.0, "keep_twr_real": True, "golden": False, "tlights": [],
            "cam_existing": None,
        },
        "QA_FACADE_BAER_PA2": {
            "sid": "qa_facade_baer_pa2", "file": "QA_Facade_BAER_PA2.png", "zone": "exterior_day",
            "loc": bw(-30.0, -24.5, 5.0), "tgt": bw(-17.0, -4.5, 5.6), "lens": 28.0, "fstop": 5.6,
            "exp": 0.0, "keep_twr_real": True, "golden": False, "tlights": [],
            "cam_existing": None,
        },
        "QA_BAER_EAST": {
            "sid": "qa_baer_east", "file": "QA_BAER_East_Lateral.png", "zone": "exterior_day",
            "loc": bw(4.5, -18.5, 3.2), "tgt": bw(-6.2, -13.5, 4.3), "lens": 24.0, "fstop": 5.6,
            "exp": 0.0, "keep_twr_real": True, "golden": False, "tlights": [],
            "cam_existing": None,
        },
        "QA_SE_ALERO": {
            "sid": "qa_se_alero", "file": "QA_SE_Alero_Corner.png", "zone": "exterior_day",
            "loc": bw(35.5, -12.5, 4.8), "tgt": bw(27.5, 1.2, 4.3), "lens": 28.0, "fstop": 5.6,
            "exp": 0.0, "keep_twr_real": True, "golden": False, "tlights": [],
            "cam_existing": None,
        },
        "PA_JEFATURA": {
            "sid": "qa_pa_jefatura", "file": "QA_PA_Jefatura.png", "zone": "staircase_pa",
            "loc": bw(-25.42, 2.32, 5.95), "tgt": bw(-24.90, -0.10, 5.72), "lens": 17.0, "fstop": 4.0,
            "exp": 0.15, "keep_twr_real": False, "golden": False, "p4_sunbeams": False,
            "tlights": [],
            "cam_existing": None,
        },
        "PA_BANO": {
            "sid": "qa_pa_bano", "file": "QA_PA_Bano.png", "zone": "staircase_pa",
            "loc": bw(-21.88, 2.30, 5.92), "tgt": bw(-22.42, -0.10, 5.65), "lens": 16.5, "fstop": 4.0,
            "exp": 0.15, "keep_twr_real": False, "golden": False, "p4_sunbeams": False,
            "tlights": [],
            "cam_existing": None,
        },
        "QA_AERIAL_OESTE_BOSQUE": {
            "sid": "qa_aerial_oeste_bosque", "file": "QA_Aerial_Oeste_Bosque.png", "zone": "exterior_day",
            "loc": Vector((900.0, -450.0, 720.0)), "tgt": Vector((-1600.0, -200.0, 0.0)), "lens": 28.0, "fstop": 8.0,
            "exp": 0.0, "keep_twr_real": False, "golden": False, "tlights": [],
            "cam_existing": None,
        },
        "PB_BN_PASILLO_71": {
            "sid": "pb_bn_pasillo_71", "file": "PB_BN_Pasillo_71.png", "zone": "pb_02b",
            "loc": bw(19.56, 28.75, 1.38), "tgt": bw(19.56, 34.50, 1.25), "lens": 18.0, "fstop": 4.0,
            "exp": 0.15, "keep_twr_real": False, "golden": False, "tlights": [],
            "cam_existing": None,
        },
        "PB_BN_ENTRADA_72": {
            "sid": "pb_bn_entrada_72", "file": "PB_BN_Entrada_72.png", "zone": "pb_02b",
            "loc": bw(20.75, 31.95, 1.48), "tgt": bw(25.10, 32.00, 1.15), "lens": 18.0, "fstop": 4.0,
            "exp": 0.15, "keep_twr_real": False, "golden": False, "tlights": [],
            "cam_existing": None,
        },
        "PB_BN_ESTE_73": {
            "sid": "pb_bn_este_73", "file": "PB_BN_Este_73.png", "zone": "pb_02b",
            "loc": bw(23.15, 32.15, 1.48), "tgt": bw(23.95, 35.30, 1.15), "lens": 18.0, "fstop": 4.0,
            "exp": 0.15, "keep_twr_real": False, "golden": False, "tlights": [],
            "cam_existing": None,
        },
        "PB_BN_OESTE_74": {
            "sid": "pb_bn_oeste_74", "file": "PB_BN_Oeste_74.png", "zone": "pb_02b",
            "loc": bw(19.75, 33.40, 1.48), "tgt": bw(21.75, 35.10, 1.15), "lens": 18.0, "fstop": 4.0,
            "exp": 0.15, "keep_twr_real": False, "golden": False, "tlights": [],
            "cam_existing": None,
        },
    }

    if getattr(args, "spec", ""):
        spec_p = Path(args.spec)
        if spec_p.is_file():
            sdata_spec = json.loads(spec_p.read_text(encoding="utf-8"))
            spec_cams = sdata_spec.get("camaras_qa") or sdata_spec.get("camaras_qa_recomendadas") or []
            for sc in spec_cams:
                cid = str(sc.get("id") or "").strip()
                if not cid:
                    continue
                loc_e = sc.get("loc_enu") or [0.0, 0.0, 10.0]
                tgt_e = sc.get("tgt_enu") or [0.0, 0.0, 0.0]
                res_ov = tuple(int(v) for v in sc["resolucion_px"]) if sc.get("resolucion_px") else None
                entry_spec: dict[str, Any] = {
                    "sid": cid.lower(),
                    "file": str(sc.get("file") or f"{cid}.png"),
                    "zone": str(sc.get("zone") or ("exterior_golden" if sc.get("golden") else "exterior_day")),
                    "loc": Vector((float(loc_e[0]), float(loc_e[1]), float(loc_e[2]))),
                    "tgt": Vector((float(tgt_e[0]), float(tgt_e[1]), float(tgt_e[2]))),
                    "lens": float(sc.get("lens_mm", 35.0)),
                    "fstop": float(sc.get("fstop", 5.6)),
                    "exp": float(sc.get("exp", -0.18 if sc.get("golden") else 0.0)),
                    "keep_twr_real": bool(sc.get("keep_twr_real", False)),
                    "golden": bool(sc.get("golden", False)),
                    "golden_rot": float(sc.get("golden_rot", 120.0)),
                    "tlights": [],
                    "cam_existing": None,
                }
                if res_ov and len(res_ov) == 2:
                    entry_spec["res_override"] = res_ov
                catalog[cid.upper()] = entry_spec
                catalog[cid] = entry_spec

    if getattr(args, "spec_shots", ""):
        selected = [s.strip() for s in str(args.spec_shots).split(",") if s.strip()]

    batch_same_zone = bool(getattr(args, "batch_same_zone", False)) and len(selected) > 1
    batch_prepared = False
    batch_fc_report: dict[str, Any] | None = None
    batch_swap_report: dict[str, Any] | None = None
    batch_hook_report: dict[str, Any] | None = None
    batch_target_vl = None
    batch_missing_active = 0

    def _count_missing_active_images() -> int:
        miss = 0
        for im in bpy.data.images:
            if im.name in ("Render Result", "Viewer Node") or im.type == "RENDER_RESULT":
                continue
            if im.packed_file is None and im.source == "FILE":
                ap = Path(bpy.path.abspath(im.filepath))
                if not ap.is_file() or ap.stat().st_size == 0:
                    miss += 1
        return miss

    t_wall0 = time.time()
    results = []
    backend = "DRY_RUN"
    for shot_idx, code in enumerate(selected):
        spec = catalog.get(code) or catalog.get(code.upper())
        if spec is None:
            print(f"[PILOTO_L4_BL] WARN shot desconocido: {code}", flush=True)
            continue
        cur_rx, cur_ry = spec.get("res_override", (res_x, res_y))
        cur_tile = spec.get("tile_override", None)
        if not getattr(args, "dry_run_zone", False):
            backend = setup_cycles_l4(scene, cur_rx, cur_ry, zone_type=spec["zone"], tile_override=cur_tile)
            if batch_same_zone:
                scene.render.use_persistent_data = True

        if batch_same_zone and batch_prepared:
            target_vl = batch_target_vl
        else:
            target_vl = set_zone(scene, spec["zone"], snap_ex, snap_hr, keep_twr_real=bool(spec.get("keep_twr_real")))
            _, act_objs, act_lights = _collect_vl_active_cols_and_counts(target_vl)
            print(
                f"[PILOTO_L4_BL] ZONE={code} ({target_vl.name}) keep_twr_real={bool(spec.get('keep_twr_real'))} "
                f"| active_objs={len(act_objs)} active_lights={len(act_lights)} | batch={batch_same_zone}",
                flush=True,
            )
            if getattr(args, "prune_excluded", False) and (len(selected) == 1 or batch_same_zone):
                prune_excluded_in_memory(scene, target_vl)
            if batch_same_zone:
                batch_target_vl = target_vl
        if getattr(args, "dry_run_zone", False):
            ex_state = {}

            def _dump_ex(lc, parent_ex=False):
                eff = parent_ex or bool(lc.exclude)
                if lc.name in (
                    "SEC_02_Interiores_IUAC", "SEC_02A_PB_Ala_Este", "SEC_02B_PA_Planta_Alta",
                    "SEC_02C_Piso2_Simulador_APP", "SEC_02D_Piso3_Torre_TWR", "SEC_02E_Recorrido_Comun",
                    "M2_Sim_Estado_REAL", "M2_Sim_Estado_SIMULADOR", "PB_Ala_Este_02B_Integrada",
                    "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves", "SEC_06_Vegetacion_y_Suelos_Cercanos",
                    "SEC_07_Entorno_50km_y_Horizonte", "SEC_09_Plantillas_Tecnicas_Ocultas",
                    "07_Respaldo_Interior_Temporal",
                ):
                    ex_state[lc.name] = eff
                for ch in lc.children:
                    _dump_ex(ch, eff)

            _dump_ex(target_vl.layer_collection, False)
            print("[DRY_RUN_EX_STATE]", json.dumps(ex_state, sort_keys=True), flush=True)
            print(
                "[DRY_RUN_ANCHORS]",
                json.dumps({
                    "Horizonte_Bosque_Perimetral": bpy.data.objects.get("Horizonte_Bosque_Perimetral") is not None,
                    "_Tpl_Horizonte_Assets": bpy.data.collections.get("_Tpl_Horizonte_Assets") is not None,
                    "INT_FINAL_Edificio_IUAC_Root": bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root") is not None,
                    "Sol_SVBC_Barcelona": bpy.data.objects.get("Sol_SVBC_Barcelona") is not None,
                }, sort_keys=True),
                flush=True,
            )
            continue

        apply_golden_world(scene, ws, bool(spec.get("golden")), target_vl, rot_z_deg=float(spec.get("golden_rot", 120.0)))
        p4_saved = apply_p4_sunbeams(scene, ws, bool(spec.get("p4_sunbeams")), R.to_3x3())

        tmp_lights = [
            add_temp_light(scene, f"_tmp_l4_{code}_{i}", tl["loc"], energy=tl["e"], color=tl["c"])
            for i, tl in enumerate(spec.get("tlights", []))
        ]

        cam_used = None
        if spec.get("cam_existing"):
            cand = bpy.data.objects.get(spec["cam_existing"])
            if cand and cand.type == "CAMERA":
                cam_used = cand
        if cam_used is None:
            cam_used = make_cam(scene, f"_L4_CAM_{code}", spec["loc"], spec["tgt"], spec["lens"], spec["fstop"])
        scene.camera = cam_used
        target_vl.update()

        # Orden exacto L8/L11: prune_excluded -> frustum_cull (union en batch) -> swap_4k -> lookdev_b45_hook
        fc_report: dict[str, Any] | None = batch_fc_report
        in_frustum_imgs: set[str] | None = None
        if batch_same_zone and not batch_prepared:
            batch_cams = []
            for b_code in selected:
                b_spec = catalog.get(b_code) or catalog.get(b_code.upper())
                if b_spec is None:
                    continue
                if b_spec.get("cam_existing"):
                    cand_b = bpy.data.objects.get(b_spec["cam_existing"])
                    if cand_b and cand_b.type == "CAMERA":
                        batch_cams.append(cand_b)
                        continue
                batch_cams.append(make_cam(scene, f"_L4_BATCH_CAM_{b_code}", b_spec["loc"], b_spec["tgt"], b_spec["lens"], b_spec["fstop"]))
            target_vl.update()
            if getattr(args, "frustum_cull", True) and fc_mod is not None and batch_cams:
                batch_fc_report = fc_mod.apply_safe_frustum_culling(
                    bpy,
                    scene,
                    cameras=batch_cams,
                    margin=float(getattr(args, "frustum_margin", 0.30)),
                )
                fc_report = batch_fc_report
                in_frustum_imgs = set(batch_fc_report.get("in_frustum_images", []))
                print(
                    f"[PILOTO_L4_BL] BATCH_FRUSTUM_CULL ({len(batch_cams)} cams): in={batch_fc_report['in_frustum_count']} "
                    f"keep={batch_fc_report['reflection_shadow_keep_count']} pruned={batch_fc_report['safe_pruned_count']} "
                    f"est_saved={batch_fc_report['est_ram_saved_mb']}MB",
                    flush=True,
                )
            if tex4k_dir is not None and tex4k_dir.is_dir() and ts_mod is not None:
                batch_swap_report = ts_mod.apply_hero_4k_swap(
                    bpy,
                    tex4k_dir=tex4k_dir,
                    max_extra_vram_mb=float(getattr(args, "max_4k_vram_mb", 2800.0)),
                    zone=spec["zone"],
                    in_frustum_images=in_frustum_imgs,
                )
            if getattr(args, "enable_b45_lookdev", False) and hk_mod is not None:
                batch_hook_report = hk_mod.apply_b45_lookdev_hook(
                    bpy,
                    scene,
                    sky_mode=str(getattr(args, "sky_mode", "auto")),
                )
            batch_missing_active = _count_missing_active_images()
            batch_prepared = True
            swap_report = batch_swap_report
            hook_report = batch_hook_report
        elif batch_same_zone and batch_prepared:
            swap_report = batch_swap_report
            hook_report = batch_hook_report
        else:
            if getattr(args, "frustum_cull", True) and len(selected) == 1 and fc_mod is not None:
                fc_report = fc_mod.apply_safe_frustum_culling(
                    bpy,
                    scene,
                    cameras=[cam_used],
                    margin=float(getattr(args, "frustum_margin", 0.30)),
                )
                in_frustum_imgs = set(fc_report.get("in_frustum_images", []))
                print(
                    f"[PILOTO_L4_BL] FRUSTUM_CULL: in={fc_report['in_frustum_count']} "
                    f"keep={fc_report['reflection_shadow_keep_count']} pruned={fc_report['safe_pruned_count']} "
                    f"est_saved={fc_report['est_ram_saved_mb']}MB",
                    flush=True,
                )

            swap_report = None
            if tex4k_dir is not None and tex4k_dir.is_dir() and ts_mod is not None:
                swap_report = ts_mod.apply_hero_4k_swap(
                    bpy,
                    tex4k_dir=tex4k_dir,
                    max_extra_vram_mb=float(getattr(args, "max_4k_vram_mb", 2800.0)),
                    zone=spec["zone"],
                    in_frustum_images=in_frustum_imgs,
                )
                print(
                    f"[PILOTO_L4_BL] SWAP_4K: swapped={swap_report['swapped_count']} "
                    f"skip_frustum={swap_report['skipped_out_of_frustum_count']} "
                    f"skip_budget={swap_report['skipped_budget_count']} "
                    f"+vram={swap_report['est_added_vram_mb']}MB rss={swap_report['rss_mb_after']}MB",
                    flush=True,
                )

            hook_report = None
            if getattr(args, "enable_b45_lookdev", False) and hk_mod is not None:
                hook_report = hk_mod.apply_b45_lookdev_hook(
                    bpy,
                    scene,
                    sky_mode=str(getattr(args, "sky_mode", "auto")),
                )
                print(f"[PILOTO_L4_BL] B45_HOOK: {json.dumps(hook_report)}", flush=True)
            batch_missing_active = _count_missing_active_images()

        # Guardian de memoria entre tomas en batch mono-zona
        if batch_same_zone and shot_idx > 0:
            _rss_g, hwm_g = mem_mb()
            if hwm_g > 8800.0:
                print(f"[PILOTO_L4_BL] RAM_GUARDIAN: VmHWM={hwm_g} MB > 8800 MB -> gc + malloc_trim", flush=True)
                trim_ram()

        # Garantizar World MIS y re-validar AgX antes de renderizar
        if scene.world is not None and hasattr(scene.world, "cycles"):
            if hasattr(scene.world.cycles, "sampling_method"):
                scene.world.cycles.sampling_method = "MANUAL"
            if hasattr(scene.world.cycles, "sample_map_resolution"):
                scene.world.cycles.sample_map_resolution = 2048
        if scene.view_settings.view_transform != "AgX":
            raise RuntimeError(f"AgX perdido antes de renderizar: {scene.view_settings.view_transform}")
        trim_ram()

        old_exp = scene.view_settings.exposure
        scene.view_settings.exposure = float(spec["exp"])
        out_p = out_dir / spec["file"]
        scene.render.filepath = str(out_p)
        t0 = time.time()
        try:
            bpy.ops.render.render(write_still=True)
            dt = round(time.time() - t0, 2)
            qa = verify_png(out_p)
            if qa.get("mean_luma_norm", qa.get("mean_luma", 0.0)) < 0.02 and backend == "OPTIX":
                print(f"[PILOTO_L4_BL] WARN {code} negro en OPTIX -> reintentando CUDA (sin perdida)...", flush=True)
                prefs = bpy.context.preferences.addons["cycles"].preferences
                prefs.compute_device_type = "CUDA"
                prefs.get_devices()
                for d in prefs.devices:
                    d.use = (d.type == "CUDA")
                backend = "CUDA"
                t1 = time.time()
                bpy.ops.render.render(write_still=True)
                dt = round(time.time() - t1, 2)
                qa = verify_png(out_p)

            rss, hwm = mem_mb()
            vram = _get_vram_used_mb()
            sz_kb = round(out_p.stat().st_size / 1024.0, 1) if out_p.is_file() else 0.0
            status = "OK" if qa.get("ok", True) else str(qa.get("error_code", "ERR_CHECK"))
            row = {
                "code": code,
                "sid": spec["sid"],
                "file": spec["file"],
                "zone": spec["zone"],
                "res": f"{cur_rx}x{cur_ry}",
                "samples": int(scene.cycles.samples),
                "adaptive_threshold": round(float(scene.cycles.adaptive_threshold), 4),
                "adaptive_min_samples": int(getattr(scene.cycles, "adaptive_min_samples", 0)),
                "tile_size": int(scene.cycles.tile_size),
                "light_tree": bool(getattr(scene.cycles, "use_light_tree", False)),
                "tex_limit": str(getattr(scene.cycles, "texture_limit_render", tex_limit)),
                "missing_active_count": int(batch_missing_active),
                "batch_same_zone": bool(batch_same_zone),
                "view_transform": str(scene.view_settings.view_transform),
                "look": str(scene.view_settings.look),
                "denoiser": str(scene.cycles.denoiser),
                "seconds": dt,
                "size_kb": sz_kb,
                "ram_rss_mb": rss,
                "ram_peak_mb": hwm,
                "vram_used_mb": vram,
                "backend": backend,
                "status": status,
                "frustum_cull": fc_report,
                "swap_4k": swap_report,
                "b45_hook": hook_report,
                **qa,
            }
            results.append(row)
            print(
                f"[PILOTO_L4_DONE] {code} ({spec['sid']}) -> {dt:.1f}s | {sz_kb:.0f} KB | "
                f"luma={qa['mean_luma_norm']} clip={qa.get('clip_white_pct')}% crush={qa.get('crush_black_pct')}% mag={qa['magenta_pct']}% | "
                f"RAM={rss}/{hwm}MB VRAM={vram}MB | bk={backend} tile={scene.cycles.tile_size} lt={row['light_tree']} | {status}",
                flush=True,
            )
        finally:
            scene.view_settings.exposure = old_exp
            apply_p4_sunbeams(scene, ws, False, R.to_3x3(), p4_saved)
            for lo in tmp_lights:
                ld = lo.data
                bpy.data.objects.remove(lo, do_unlink=True)
                bpy.data.lights.remove(ld)

    wall_min = round((time.time() - t_wall0) / 60.0, 2)
    report = {
        "iter": int(args.iter),
        "preset": preset_name,
        "blend": str(args.blend),
        "blender_version": bpy.app.version_string,
        "view_transform": scene.view_settings.view_transform,
        "look": scene.view_settings.look,
        "res": f"{res_x}x{res_y}",
        "spp": spp,
        "tex_limit": tex_limit,
        "denoiser": "OPENIMAGEDENOISE",
        "backend_final": backend,
        "wall_minutes": wall_min,
        "estimated_cu_at_4_8_per_h": round(wall_min / 60.0 * L4_CU_PER_HOUR_CONSERVATIVE, 3),
        "shots": results,
    }
    if getattr(args, "dry_run_zone", False):
        print("[PILOTO_L4_BL] DRY_RUN_ZONE completado.", flush=True)
        return 0
    rp = out_dir / args.report_name
    rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[PILOTO_L4_BL] Reporte guardado -> {rp} | wall={wall_min} min | est_cu={report['estimated_cu_at_4_8_per_h']} CU", flush=True)
    return 0


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Runner piloto L4/T4 (Blender 4.5.9 + AgX + OIDN GPU + Swap 4K).")
    ap.add_argument("--blend", default=os.environ.get("L4_BLEND", str(LOCAL_BLEND_DEFAULT)))
    ap.add_argument("--iter", type=int, default=int(os.environ.get("L4_ITER", "1")))
    ap.add_argument("--shots", default=os.environ.get("L4_SHOTS", "C1,C2,C3,C4,C5"))
    ap.add_argument("--spec", default="", help="Ruta a spec_<recinto>.json para cargar camaras_qa.")
    ap.add_argument("--spec-shots", default="", help="Lista separada por comas de IDs de camaras_qa del spec.")
    ap.add_argument("--batch-same-zone", action="store_true", help="Renderiza tomas de la misma zona en 1 proceso Blender con use_persistent_data=True.")
    ap.add_argument("--preset", default=os.environ.get("L4_PRESET", "HERO_4K_STILL"), choices=["HERO_4K_STILL", "VIDEO_T4_HQ", "QA_FAST_2K"])
    ap.add_argument("--spp", type=int, default=int(os.environ.get("L4_SPP", "128")))
    ap.add_argument("--res", default=os.environ.get("L4_RES", "2560x1440"))
    ap.add_argument("--tex-limit", default=os.environ.get("L4_TEX_LIMIT", "OFF"))
    ap.add_argument("--backend", default=os.environ.get("L4_BACKEND", "OPTIX"), choices=["AUTO", "OPTIX", "CUDA"])
    ap.add_argument("--tile-size", type=int, default=0, help="0 = auto (512 en >=3200px, 1024 en <=2560px).")
    ap.add_argument("--light-tree", default="auto", choices=["auto", "on", "off"])
    ap.add_argument("--tex4k-dir", default=os.environ.get("L4_TEX4K_DIR", ""))
    ap.add_argument("--max-4k-vram-mb", type=float, default=2800.0)
    ap.add_argument("--enable-b45-lookdev", action="store_true")
    ap.add_argument("--sky-mode", default="auto", choices=["auto", "hdri4k", "nishita"])
    ap.add_argument("--frustum-cull", dest="frustum_cull", action="store_true", default=True)
    ap.add_argument("--no-frustum-cull", dest="frustum_cull", action="store_false")
    ap.add_argument("--frustum-margin", type=float, default=0.30)
    ap.add_argument("--isolated-per-shot", action="store_true")
    ap.add_argument("--prune-excluded", action="store_true")
    ap.add_argument("--dry-run-zone", action="store_true")
    ap.add_argument("--report-name", default="pilot_l4_report.json")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--golden-hdri", default="")
    ap.add_argument("--handoff-path", default="")
    ap.add_argument("--worker-id", default=os.environ.get("T4_WORKER_ID", "piloto_l4_worker"))
    ap.add_argument("--in-blender", action="store_true")
    return ap.parse_args(argv)


def _run_shot_with_lossless_ladder(
    code: str,
    blend_p: Path,
    args: argparse.Namespace,
    out_local: Path,
    golden_p: Path,
    shot_rep: str,
    do_prune: bool,
) -> tuple[int, dict[str, Any]]:
    rp_mod, _ = _load_iuac_module("iuac_core_rp_l4_outer", "scripts/iuac_core/render_profile.py")
    if str(args.backend).upper() == "CUDA":
        ladder = (("CUDA", int(args.tile_size) or None, bool(args.frustum_cull)), ("CUDA", 256, True))
    elif rp_mod is not None:
        ladder = rp_mod.LOSSLESS_T4_RETRY_LADDER
    else:
        ladder = (("OPTIX", None, True), ("CUDA", None, True), ("CUDA", 256, True))

    last_rc = 1
    last_err = ""
    for attempt_idx, (bk, tile_ov, fc_on) in enumerate(ladder, start=1):
        eff_tile = int(tile_ov) if tile_ov is not None else int(args.tile_size or 0)
        eff_fc = bool(args.frustum_cull) if attempt_idx == 1 else bool(fc_on)
        cmd = [
            str(B45_BIN), "-b", "--factory-startup",
            str(blend_p),
            "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--in-blender",
            "--blend", str(blend_p),
            "--iter", str(args.iter),
            "--preset", str(args.preset),
            "--shots", code,
            "--spp", str(args.spp),
            "--res", str(args.res),
            "--tex-limit", str(args.tex_limit),
            "--backend", bk,
            "--tile-size", str(eff_tile),
            "--light-tree", str(args.light_tree),
            "--max-4k-vram-mb", str(args.max_4k_vram_mb),
            "--sky-mode", str(args.sky_mode),
            "--frustum-margin", str(args.frustum_margin),
            "--report-name", shot_rep,
            "--out-dir", str(out_local),
            "--golden-hdri", str(golden_p),
        ]
        if args.tex4k_dir:
            cmd.extend(["--tex4k-dir", str(args.tex4k_dir)])
        if args.enable_b45_lookdev:
            cmd.append("--enable-b45-lookdev")
        if eff_fc:
            cmd.append("--frustum-cull")
        else:
            cmd.append("--no-frustum-cull")
        if do_prune:
            cmd.append("--prune-excluded")
        if args.dry_run_zone:
            cmd.append("--dry-run-zone")
        if getattr(args, "spec", ""):
            cmd.extend(["--spec", str(args.spec)])
        if getattr(args, "spec_shots", ""):
            cmd.extend(["--spec-shots", str(args.spec_shots)])
        if getattr(args, "batch_same_zone", False):
            cmd.append("--batch-same-zone")
        print(
            f"[PILOTO_L4] === Toma {code} intento {attempt_idx}/{len(ladder)} "
            f"(backend={bk}, tile={eff_tile or 'auto'}, fc={eff_fc}, spp={args.spp}, tex={args.tex_limit}) ===",
            flush=True,
        )
        import re as _re
        re_gpu_peak = _re.compile(r"Peak:([0-9]+(?:\.[0-9]+)?)M")
        re_mem_peak = _re.compile(r"\(Peak ([0-9]+(?:\.[0-9]+)?)M\)")
        cycles_vram_peak_mb = 0.0
        cycles_mem_peak_mb = 0.0
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        assert proc.stdout is not None
        for line in proc.stdout:
            print(line, end="", flush=True)
            for m in re_gpu_peak.finditer(line):
                cycles_vram_peak_mb = max(cycles_vram_peak_mb, float(m.group(1)))
            for m in re_mem_peak.finditer(line):
                cycles_mem_peak_mb = max(cycles_mem_peak_mb, float(m.group(1)))
        last_rc = proc.wait()
        if last_rc == 0:
            rep_p = out_local / shot_rep
            if rep_p.is_file():
                try:
                    sdata = json.loads(rep_p.read_text(encoding="utf-8"))
                    for sh in sdata.get("shots", []):
                        if cycles_vram_peak_mb > 0.0:
                            sh["vram_used_mb"] = round(cycles_vram_peak_mb, 1)
                        if cycles_mem_peak_mb > 0.0:
                            sh["cycles_mem_peak_mb"] = round(cycles_mem_peak_mb, 1)
                    rep_p.write_text(json.dumps(sdata, indent=2, ensure_ascii=False), encoding="utf-8")
                except Exception as exc:
                    print(f"[PILOTO_L4] WARN no se pudo inyectar peak VRAM/Mem Cycles: {exc}", flush=True)
            return 0, {
                "backend_attempt": bk,
                "attempt": attempt_idx,
                "tile_override": eff_tile,
                "frustum_cull": eff_fc,
                "cycles_vram_peak_mb": round(cycles_vram_peak_mb, 1),
                "cycles_mem_peak_mb": round(cycles_mem_peak_mb, 1),
            }
        last_err = f"rc={last_rc} backend={bk} tile={eff_tile or 'auto'}"
        gpu_ok, gpu_info = _check_nvidia_healthy()
        if not gpu_ok:
            return last_rc, {"gpu_healthy": False, "error": f"{last_err} | {gpu_info}"}
        print(f"[PILOTO_L4] WARN {code} fallo sin perdida ({last_err}); siguiente escalon...", flush=True)
    return last_rc, {"gpu_healthy": True, "exhausted": True, "error": last_err}


def main() -> int:
    args = parse_args()
    if args.in_blender:
        return _run_in_blender(args)

    rp_mod, _ = _load_iuac_module("iuac_core_rp_l4_main", "scripts/iuac_core/render_profile.py")
    raw_tl = str(args.tex_limit or "OFF").strip().upper()
    args.tex_limit = rp_mod.normalize_tex_limit(raw_tl) if rp_mod is not None else ("OFF" if raw_tl in ("", "NONE", "OFF", "0") else raw_tl)

    out_local = Path(args.out_dir) if args.out_dir else Path(f"/content/piloto_l4_v3/iter_{args.iter}")
    out_local.mkdir(parents=True, exist_ok=True)
    handoff_p = Path(args.handoff_path) if args.handoff_path else _detect_default_handoff_path(out_local)
    shot_list = [s.strip().upper() for s in str(args.shots).split(",") if s.strip()]

    gpu_ok, gpu_info = _check_nvidia_healthy()
    if not gpu_ok:
        _emit_handoff(
            handoff_p,
            action="SWAP_NEW_T4",
            reason="GPU_LOST",
            worker_id=str(args.worker_id),
            completed_items=[],
            pending_items=shot_list,
            last_error=gpu_info,
            resume_command=" ".join(sys.argv),
        )
        return 2

    check_gpu()
    ensure_blender45()
    tex4k_p = Path(args.tex4k_dir) if args.tex4k_dir else None
    golden_p = ensure_golden_hdri(tex4k_p)
    blend_p = sync_blend(Path(args.blend))

    out_drive = DRIVE_ROOT / "renders" / "trabajo" / "00_realismo_qa" / "piloto_l4_v3" / f"iter_{args.iter}"

    host_ram = _host_ram_gib()
    batch_mode = bool(getattr(args, "batch_same_zone", False))
    isolated = (not batch_mode) and (bool(args.isolated_per_shot) or (host_ram < 20.0) or (len(shot_list) > 1 and bool(args.prune_excluded)))
    do_prune = bool(args.prune_excluded) or (batch_mode) or (isolated and host_ram < 20.0)
    print(
        f"[PILOTO_L4] host_ram={host_ram:.1f} GiB | isolated_per_shot={isolated} | "
        f"prune_excluded={do_prune} | backend_start={args.backend} | tex={args.tex_limit} | spp={args.spp}",
        flush=True,
    )

    t0 = time.time()
    merged_path = out_local / args.report_name
    completed_codes: list[str] = []

    if isolated and len(shot_list) >= 1:
        merged_shots = []
        last_meta: dict[str, Any] = {}
        for idx, code in enumerate(shot_list):
            shot_rep = f"pilot_shot_{code}.json"
            rc, meta = _run_shot_with_lossless_ladder(code, blend_p, args, out_local, golden_p, shot_rep, do_prune)
            if rc != 0:
                cls = (
                    rp_mod.classify_t4_failure(
                        return_code=rc,
                        error_text=meta.get("error", ""),
                        gpu_healthy=bool(meta.get("gpu_healthy", True)),
                        exhausted_lossless_retries=bool(meta.get("exhausted", False)),
                    )
                    if rp_mod is not None
                    else {
                        "action": "ESCALATE_HIGHER_RAM_GPU" if (rc in (-9, 137) and meta.get("exhausted")) else "SWAP_NEW_T4",
                        "reason": "HARDWARE_RAM_EXCEEDED" if (rc in (-9, 137) and meta.get("exhausted")) else "GPU_LOST",
                    }
                )
                act = cls["action"] if cls["action"] in ("SWAP_NEW_T4", "ESCALATE_HIGHER_RAM_GPU") else "SWAP_NEW_T4"
                _emit_handoff(
                    handoff_p,
                    action=act,
                    reason=cls["reason"],
                    worker_id=str(args.worker_id),
                    completed_items=completed_codes,
                    pending_items=shot_list[idx:],
                    last_error=f"Toma {code}: {meta.get('error', f'rc={rc}')}",
                    resume_command=f"python {Path(__file__).resolve()} --shots {','.join(shot_list[idx:])} --spp {args.spp} --res {args.res} --tex-limit {args.tex_limit}",
                )
                return rc
            completed_codes.append(code)
            sp = out_local / shot_rep
            if sp.is_file():
                sdata = json.loads(sp.read_text(encoding="utf-8"))
                last_meta = {k: v for k, v in sdata.items() if k != "shots"}
                merged_shots.extend(sdata.get("shots", []))
            wall_min = round((time.time() - t0) / 60.0, 2)
            merged_report = {
                **last_meta,
                "iter": int(args.iter),
                "blend": str(blend_p),
                "isolated_per_shot": True,
                "wall_minutes": wall_min,
                "estimated_cu_at_4_8_per_h": round(wall_min / 60.0 * L4_CU_PER_HOUR_CONSERVATIVE, 3),
                "shots": merged_shots,
            }
            merged_path.write_text(json.dumps(merged_report, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        rc, meta = _run_shot_with_lossless_ladder(str(args.shots), blend_p, args, out_local, golden_p, str(args.report_name), do_prune)
        if rc != 0:
            raise RuntimeError(f"Blender piloto L4 fallo con rc={rc}: {meta}")
    print(f"[PILOTO_L4] Completado en {(time.time() - t0) / 60.0:.2f} min.", flush=True)

    if DRIVE_ROOT.is_dir():
        out_drive.mkdir(parents=True, exist_ok=True)
        cnt = 0
        for p in sorted(out_local.glob("*")):
            if p.is_file():
                shutil.copy2(p, out_drive / p.name)
                cnt += 1
        print(f"[PILOTO_L4] Respaldados {cnt} archivos en {out_drive}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
