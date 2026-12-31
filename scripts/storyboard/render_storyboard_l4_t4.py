"""
scripts/storyboard/render_storyboard_l4_t4.py

Runner headless para renderizar las 34 viñetas del Storyboard IUAC (1.5 -> 7.5)
DIRECTAMENTE desde `10_MAESTRO_REALISMO_L4.blend` (ESTRICTAMENTE SOLO LECTURA)
en una instancia dedicada Google Colab GPU Tesla T4 (`sb_l4_t4`).

Perfil estricto T4 / Blender 4.5.9 LTS:
  - AgX - Medium High Contrast, gamma=1.0
  - Cycles GPU ONLY (CUDA en host RAM < 20 GiB para evitar OOM de OptiX; CERO CPU fallback)
  - OPENIMAGEDENOISE GPU (RGB_ALBEDO_NORMAL, ACCURATE) — JAMAS denoiser="OPTIX"
  - Un subproceso Blender aislado por zona + prune_excluded_in_memory() para caber holgado
    en 12.67 GiB RAM de Colab T4; fallback automatico a 1 toma por subproceso si una zona falla.
  - Respaldo progresivo a Google Drive tras cada zona completada.

Variables de entorno (para `colab exec --env ... -f ...`) o flags CLI:
  SB_PROBE=1 / --probe             -> 960x540 @ 16 spp, out_subdir=l4_t4_probe
  SB_ONLY=v1_5,v2_1 / --shots      -> subconjunto de tomas
  SB_ZONES=exterior_day / --zones  -> subconjunto de zonas
  SB_RES=1280x720 / --res
  SB_SPP=48 / --spp
  SB_SKIP_EXISTING=1 / --skip-existing
  SB_OUT_SUBDIR=l4_t4 / --out-subdir
  SB_ISOLATED=1 / --isolated-per-shot
"""
from __future__ import annotations

import argparse
import ctypes
import gc
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT_HINT = Path(__file__).resolve().parents[2]
B45_DIR = Path("/content/blender45")
B45_BIN = B45_DIR / "blender"
B45_URL = "https://download.blender.org/release/Blender4.5/blender-4.5.9-linux-x64.tar.xz"
DRIVE_ROOT = Path("/content/drive/MyDrive/Planos IUAC")
CURRENT_JSON_REL = Path("escenas/trabajo/00_realismo/render_pkg_t4/releases/CURRENT.json")
DRIVE_BLEND_DEFAULT = DRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L4.blend"
LOCAL_BLEND_DEFAULT = Path("/content/10_MAESTRO_REALISMO_L4.blend")
ASSETS_DIR = Path("/content/l4_assets")
GOLDEN_HDRI_4K = ASSETS_DIR / "evening_road_01_puresky_4k.exr"
GOLDEN_HDRI_2K = ASSETS_DIR / "evening_road_01_puresky_2k.exr"
UA = {"User-Agent": "Mozilla/5.0"}

# Orden canonico de zonas y tomas (44 shots 3D: v1_5 .. v7_5, alineado 1:1 con build_storyboard_html.py)
ZONE_ORDER = [
    "exterior_day",
    "staircase_fpv",
    "planta_alta",
    "pb_02b",
    "pb_02b_extview",
    "app_m5",
    "twr_transition",
    "twr_sim",
    "twr_real_golden",
    "exterior_golden",
]

SHOT_ORDER = [
    "v1_5",
    "v2_1", "v2_2", "v2_3", "v2_4", "v2_5", "v4_2", "v4_3",
    "v2_6", "v2_7", "v2_8", "v5_8", "v5_9",
    "v3_1", "v3_2", "v3_3", "v3_4", "v3_5", "v3_6", "v5_10", "v5_11",
    "v3_7", "v4_1", "v5_1", "v5_2", "v5_3", "v5_4", "v5_5", "v5_6", "v5_7",
    "v5_12", "v5_13", "v6_1", "v6_2",
    "v6_3", "v6_4",
    "v6_5", "v6_6",
    "v6_7",
    "v7_1", "v7_2", "v7_3", "v7_4", "v7_5",
]

SHOT_TO_ZONE = {
    "v1_5": "exterior_day",
    "v2_1": "exterior_day", "v2_2": "exterior_day", "v2_3": "exterior_day",
    "v2_4": "exterior_day", "v2_5": "exterior_day", "v4_2": "exterior_day", "v4_3": "exterior_day",
    "v2_6": "staircase_fpv", "v2_7": "staircase_fpv", "v2_8": "staircase_fpv",
    "v5_8": "staircase_fpv", "v5_9": "staircase_fpv",
    "v3_1": "planta_alta", "v3_2": "planta_alta", "v3_3": "planta_alta",
    "v3_4": "planta_alta", "v3_5": "planta_alta", "v3_6": "planta_alta",
    "v5_10": "planta_alta", "v5_11": "planta_alta",
    "v3_7": "pb_02b", "v4_1": "pb_02b", "v5_1": "pb_02b",
    "v5_2": "pb_02b", "v5_3": "pb_02b", "v5_4": "pb_02b",
    "v5_5": "pb_02b", "v5_6": "pb_02b", "v5_7": "pb_02b_extview",
    "v5_12": "app_m5", "v5_13": "app_m5", "v6_1": "app_m5", "v6_2": "app_m5",
    "v6_3": "twr_transition", "v6_4": "twr_transition",
    "v6_5": "twr_sim", "v6_6": "twr_sim",
    "v6_7": "twr_real_golden",
    "v7_1": "exterior_golden", "v7_2": "exterior_golden", "v7_3": "exterior_golden",
    "v7_4": "exterior_golden", "v7_5": "exterior_golden",
}

_FALLBACK_SHOT_TIERS: dict[str, tuple[str, int, float, int]] = {
    **{sid: ("EXTERIOR_HERO_256", 256, 0.008, 48) for sid in (
        "v1_5", "v2_1", "v2_2", "v2_3", "v2_4", "v2_5", "v4_2", "v4_3", "v6_7",
        "v7_1", "v7_2", "v7_3", "v7_4", "v7_5",
    )},
    **{sid: ("INTERIOR_HERO_384", 384, 0.006, 48) for sid in (
        "v2_7", "v2_8", "v3_2", "v3_3", "v3_5", "v3_6",
        "v5_1", "v5_3", "v5_5", "v5_6", "v5_7", "v5_8", "v5_9", "v5_10", "v5_11", "v5_12", "v5_13",
        "v6_2", "v6_3", "v6_6",
    )},
    **{sid: ("INTERIOR_FLAGSHIP_512", 512, 0.005, 64) for sid in (
        "v2_6", "v3_1", "v3_4", "v3_7", "v4_1", "v5_2", "v5_4", "v6_1", "v6_4", "v6_5",
    )},
}


def resolve_blend_auto(blend_arg: str) -> Path:
    raw = str(blend_arg or "").strip()
    if raw.lower() != "auto":
        return Path(raw)
    roots = [REPO_ROOT_HINT, Path.cwd(), DRIVE_ROOT, Path("/content/iuac_repo"), Path("/content/pool_cache")]
    for root_cand in roots:
        cur_p = root_cand / CURRENT_JSON_REL
        if cur_p.is_file():
            try:
                data = json.loads(cur_p.read_text(encoding="utf-8"))
                b_rel = str(data.get("blend_rel") or "").strip()
                if b_rel:
                    cand = root_cand / Path(b_rel)
                    if cand.is_file():
                        return cand
                    # En Colab, revisar cache local en /content/pool_cache/render_pkg_t4/releases/<name>
                    cached = Path("/content/pool_cache/render_pkg_t4/releases") / Path(b_rel).name
                    if cached.is_file():
                        return cached
                    return cand
            except Exception:
                continue
    return LOCAL_BLEND_DEFAULT


def _load_rp_mod_outer():
    for root_cand in (REPO_ROOT_HINT, Path("/content/iuac_repo"), DRIVE_ROOT, Path("/content")):
        mp = root_cand / "scripts" / "iuac_core" / "render_profile.py"
        if mp.is_file():
            try:
                sp = importlib.util.spec_from_file_location("iuac_core_rp_sb_outer", str(mp))
                if sp and sp.loader:
                    m = importlib.util.module_from_spec(sp)
                    sys.modules["iuac_core_rp_sb_outer"] = m
                    sp.loader.exec_module(m)
                    return m
            except Exception:
                continue
    return None


def _resolve_shot_quality(
    sid: str,
    quality_tier: str,
    cli_spp: int,
    cli_thr: float,
    cli_min_spp: int,
    rp_mod: Any = None,
) -> dict[str, Any]:
    tier_norm = str(quality_tier or "auto").strip().lower()
    if tier_norm == "auto" and cli_spp > 0:
        eff_thr = float(cli_thr) if cli_thr > 0.0 else (0.010 if cli_spp >= 96 else (0.030 if cli_spp <= 20 else 0.018))
        eff_min = int(cli_min_spp) if cli_min_spp > 0 else min(32 if cli_spp >= 96 else 16, cli_spp)
        return {
            "preset": "CUSTOM_CLI",
            "quality_tier": tier_norm,
            "samples": int(cli_spp),
            "adaptive_threshold": eff_thr,
            "adaptive_min_samples": eff_min,
        }
    if rp_mod is not None and hasattr(rp_mod, "resolve_storyboard_quality"):
        info = rp_mod.resolve_storyboard_quality(sid, tier_norm)
    else:
        if tier_norm == "qa_128":
            p_name, p_spp, p_thr, p_min = "HERO_4K_STILL", 128, 0.010, 32
        else:
            p_name, p_spp, p_thr, p_min = _FALLBACK_SHOT_TIERS.get(sid.lower(), ("EXTERIOR_HERO_256", 256, 0.008, 48))
        info = {
            "preset": p_name,
            "quality_tier": tier_norm,
            "samples": p_spp,
            "adaptive_threshold": p_thr,
            "adaptive_min_samples": p_min,
        }
    eff_spp = int(cli_spp) if cli_spp > 0 else int(info["samples"])
    eff_thr = float(cli_thr) if cli_thr > 0.0 else float(info["adaptive_threshold"])
    eff_min = int(cli_min_spp) if cli_min_spp > 0 else min(eff_spp, int(info["adaptive_min_samples"]))
    return {
        "preset": str(info["preset"]),
        "quality_tier": tier_norm,
        "samples": eff_spp,
        "adaptive_threshold": eff_thr,
        "adaptive_min_samples": eff_min,
    }


def check_gpu() -> dict[str, Any]:
    res = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader"],
        capture_output=True,
        text=True,
    )
    info = res.stdout.strip()
    print(f"[SB_L4] GPU: {info} {res.stderr.strip()}", flush=True)
    if res.returncode != 0 or not info:
        raise RuntimeError("No se detecto GPU NVIDIA en Colab — abortando (sin fallback CPU).")
    free = subprocess.run(["free", "-h"], capture_output=True, text=True)
    print(free.stdout.strip(), flush=True)
    return {"nvidia_smi": info}


def ensure_blender45() -> None:
    if not B45_BIN.is_file():
        t0 = time.time()
        print("[SB_L4] Descargando Blender 4.5.9 LTS...", flush=True)
        tar_p = Path("/content/blender-4.5.9.tar.xz")
        subprocess.run(["wget", "-q", "-O", str(tar_p), B45_URL], check=True)
        B45_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-xf", str(tar_p), "-C", str(B45_DIR), "--strip-components=1"], check=True)
        tar_p.unlink(missing_ok=True)
        print(f"[SB_L4] Blender 4.5.9 LTS listo en {time.time() - t0:.1f}s", flush=True)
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
    print("[SB_L4] " + ver.stdout.splitlines()[0], flush=True)


def ensure_golden_hdri() -> Path:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for local_cand in (
        Path("/content/pool_cache/textures_4k_hero/hdris/evening_road_01_puresky_4k_half16_zip.exr"),
        REPO_ROOT_HINT / "escenas" / "assets" / "textures_4k_hero" / "hdris" / "evening_road_01_puresky_4k_half16_zip.exr",
        REPO_ROOT_HINT / "escenas" / "assets" / "polyhaven_realismo" / "hdris" / "evening_road_01_puresky_4k.exr",
        GOLDEN_HDRI_4K,
    ):
        if local_cand.is_file() and local_cand.stat().st_size > 1_000_000:
            print(f"[SB_L4] HDRI Golden 4K listo: {local_cand.name} ({local_cand.stat().st_size / 1048576:.1f} MB)", flush=True)
            return local_cand
    try:
        req = urllib.request.Request("https://api.polyhaven.com/files/evening_road_01_puresky", headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
        for res_key, dst in (("4k", GOLDEN_HDRI_4K), ("2k", GOLDEN_HDRI_2K)):
            try:
                url = data["hdri"][res_key]["exr"]["url"]
                print(f"[SB_L4] Descargando Poly Haven Golden {res_key}...", flush=True)
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                    dst.write_bytes(r.read())
                print(f"[SB_L4] HDRI Golden {res_key} OK: {dst.stat().st_size / 1048576:.1f} MB", flush=True)
                return dst
            except Exception as e:
                print(f"[SB_L4] WARN fallo descarga {res_key}: {e}", flush=True)
    except Exception as e:
        print(f"[SB_L4] WARN no se pudo consultar Poly Haven: {e}", flush=True)
    return GOLDEN_HDRI_2K if GOLDEN_HDRI_2K.is_file() else GOLDEN_HDRI_4K


def sync_blend(blend_path: Path) -> Path:
    if blend_path.is_file() and blend_path.stat().st_size > 100_000_000:
        print(f"[SB_L4] Blend presente: {blend_path} ({blend_path.stat().st_size / 1048576:.1f} MB)", flush=True)
        return blend_path
    if blend_path == LOCAL_BLEND_DEFAULT and DRIVE_BLEND_DEFAULT.is_file():
        t0 = time.time()
        print(f"[SB_L4] Copiando {DRIVE_BLEND_DEFAULT.name} a SSD local...", flush=True)
        shutil.copy2(DRIVE_BLEND_DEFAULT, LOCAL_BLEND_DEFAULT)
        print(f"[SB_L4] Copia lista en {time.time() - t0:.1f}s ({LOCAL_BLEND_DEFAULT.stat().st_size / 1048576:.1f} MB)", flush=True)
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


def _ensure_pillow() -> bool:
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "Pillow"], check=True)
            return True
        except Exception as exc:
            print(f"[SB_L4] WARN no se pudo instalar Pillow: {exc}", flush=True)
            return False


def _build_contact_sheet(img_dir: Path, shot_ids: list[str], title: str) -> Path | None:
    if not _ensure_pillow():
        return None
    from PIL import Image, ImageDraw, ImageFont

    present = [sid for sid in shot_ids if (img_dir / f"{sid}.png").is_file() and (img_dir / f"{sid}.png").stat().st_size > 10_000]
    if not present:
        return None
    cols = 5 if len(present) > 12 else min(4, max(1, len(present)))
    tw, th, pad, hh = 384, 216, 10, 48
    rows = (len(present) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * tw + (cols + 1) * pad, hh + rows * th + (rows + 1) * pad), (10, 15, 26))
    draw = ImageDraw.Draw(canvas)
    try:
        ft = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
        fl = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
    except Exception:
        ft = ImageFont.load_default()
        fl = ImageFont.load_default()
    draw.text((pad, 13), title, fill=(240, 246, 255), font=ft)
    for i, sid in enumerate(present):
        r, c = divmod(i, cols)
        x0 = pad + c * (tw + pad)
        y0 = hh + pad + r * (th + pad)
        p = img_dir / f"{sid}.png"
        try:
            with Image.open(p).convert("RGB") as im:
                im = im.resize((tw, th), Image.Resampling.LANCZOS)
                canvas.paste(im, (x0, y0))
        except Exception:
            draw.rectangle([x0, y0, x0 + tw, y0 + th], fill=(80, 20, 20))
        draw.rectangle([x0, y0, x0 + 96, y0 + 24], fill=(8, 16, 32))
        draw.text((x0 + 8, y0 + 4), sid.upper().replace("_", "."), fill=(250, 204, 21), font=fl)
    out = img_dir / "contact_sheet_l4.png"
    canvas.save(out, format="PNG")
    print(f"[SB_L4] Contact sheet -> {out} ({len(present)} frames)", flush=True)
    return out


# ---------------------------------------------------------------------------
# Codigo ejecutado dentro de Blender 4.5.9 LTS (--in-blender)
# ---------------------------------------------------------------------------
def _run_in_blender(args: argparse.Namespace) -> int:
    import bmesh
    import bpy
    from mathutils import Matrix, Vector

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    res_x, res_y = [int(v) for v in args.res.lower().split("x")]
    spp = int(args.spp)
    selected = [s.strip().lower() for s in args.shots.split(",") if s.strip()]
    golden_hdri_path = Path(args.golden_hdri) if args.golden_hdri else GOLDEN_HDRI_4K
    zone_name = str(args.zone_override or "").strip().lower()
    if not zone_name and selected:
        zone_name = SHOT_TO_ZONE.get(selected[0], "")
    raycast_only = bool(getattr(args, "raycast_check_only", False))

    # Cargar soporte opcional Worker C (scripts/iuac_core/sectores.py)
    sectores_mod = None
    sectores_json = None
    cand_roots = [DRIVE_ROOT, Path("/content/iuac_repo"), REPO_ROOT_HINT, Path("/content")]
    here_parents = Path(__file__).resolve().parents
    if len(here_parents) >= 3 and here_parents[2] not in cand_roots:
        cand_roots.append(here_parents[2])
    for root_cand in cand_roots:
        sec_cand = root_cand / "scripts" / "iuac_core" / "sectores.py"
        if sec_cand.is_file():
            try:
                spec_mod = importlib.util.spec_from_file_location("iuac_core_sectores_sb", str(sec_cand))
                if spec_mod and spec_mod.loader:
                    _sec = importlib.util.module_from_spec(spec_mod)
                    sys.modules["iuac_core_sectores_sb"] = _sec
                    spec_mod.loader.exec_module(_sec)
                    sectores_mod = _sec
                    json_cand = root_cand / "04_Trabajo en equipo" / "sectores_escena.json"
                    sectores_json = json_cand if json_cand.is_file() else None
                    print(f"[SB_L4_BL] sectores.py cargado desde {sec_cand} (json={sectores_json}).", flush=True)
                    break
            except Exception as exc:
                print(f"[SB_L4_BL] WARN no se pudo cargar sectores.py ({sec_cand}): {exc}", flush=True)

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

    def zone_tex_limit(z: str) -> str:
        req = str(args.tex_limit or "OFF").strip().upper()
        if req in ("AUTO", "NONE", "OFF", "0", ""):
            return "OFF"
        return req

    def setup_cycles_l4(scene, tex_lim: str):
        if tuple(bpy.app.version) < (4, 5, 0):
            raise RuntimeError(
                f"Regla inviolable: render_storyboard_l4_t4.py requiere Blender >= 4.5.0 para AgX/OIDN GPU; "
                f"detectado {bpy.app.version_string}."
            )
        scene.view_settings.view_transform = "AgX"
        if scene.view_settings.view_transform != "AgX":
            raise RuntimeError(
                f"Regla inviolable: view_transform debe ser 'AgX', activo '{scene.view_settings.view_transform}' (prohibido fallback Filmic)."
            )
        try:
            scene.view_settings.look = "AgX - Medium High Contrast"
        except Exception:
            scene.view_settings.look = "None"
        scene.view_settings.exposure = 0.0
        scene.view_settings.gamma = 1.0

        req_backend = str(args.backend).upper()
        if req_backend == "CPU":
            raise RuntimeError("Fallback CPU prohibido en Planos IUAC — use GPU NVIDIA (OPTIX/CUDA).")
        prefs = bpy.context.preferences.addons["cycles"].preferences
        backend_used = ""
        gpus_used = []
        backends_to_try = ("CUDA",) if req_backend == "CUDA" else ("OPTIX", "CUDA")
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
                print(f"[SB_L4_BL] Backend {backend} no disp: {e}", flush=True)
        if not backend_used:
            raise RuntimeError("No hay backend GPU Cycles disponible — abortando (sin fallback CPU).")

        scene.render.engine = "CYCLES"
        scene.cycles.device = "GPU"
        scene.cycles.samples = spp
        scene.cycles.use_adaptive_sampling = True
        cli_thr = float(getattr(args, "adaptive_threshold", 0.0) or 0.0)
        cli_min = int(getattr(args, "adaptive_min_samples", 0) or 0)
        scene.cycles.adaptive_threshold = cli_thr if cli_thr > 0.0 else (0.010 if spp >= 96 else (0.03 if spp <= 20 else 0.018))
        if hasattr(scene.cycles, "adaptive_min_samples"):
            scene.cycles.adaptive_min_samples = min(spp, cli_min if cli_min > 0 else min(32 if spp >= 96 else 16, spp))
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

        # Siempre OPENIMAGEDENOISE GPU
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        if hasattr(scene.cycles, "denoising_prefilter"):
            scene.cycles.denoising_prefilter = "ACCURATE"
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = True
        oidn_mode = "OIDN GPU"

        is_int = zone_name in ("staircase_fpv", "planta_alta", "pb_02b", "pb_02b_extview", "app_m5", "twr_transition", "twr_sim", "twr_real_golden")
        scene.cycles.max_bounces = 12 if is_int else 10
        scene.cycles.diffuse_bounces = 6 if is_int else 4
        scene.cycles.glossy_bounces = 6 if is_int else 5
        scene.cycles.transmission_bounces = 10 if is_int else 8
        scene.cycles.transparent_max_bounces = 16
        if hasattr(scene.cycles, "volume_bounces"):
            scene.cycles.volume_bounces = 0
        if hasattr(scene.cycles, "use_light_tree"):
            scene.cycles.use_light_tree = True
        if hasattr(scene.cycles, "texture_limit_render"):
            scene.cycles.texture_limit_render = tex_lim
        eff_tile = int(getattr(args, "tile_size", 0)) if int(getattr(args, "tile_size", 0)) > 0 else (512 if res_x >= 3200 else 1024)
        scene.cycles.use_auto_tile = True
        scene.cycles.tile_size = eff_tile

        scene.render.use_simplify = True
        scene.render.simplify_subdivision = 0
        scene.render.simplify_subdivision_render = 0
        scene.render.use_persistent_data = False
        scene.render.resolution_x = res_x
        scene.render.resolution_y = res_y
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"

        print(
            f"[SB_L4_BL] Blender={bpy.app.version_string} | CM={scene.view_settings.view_transform}/{scene.view_settings.look} "
            f"| Backend={backend_used} {gpus_used} | {oidn_mode} | {res_x}x{res_y} | {spp} spp | "
            f"tex={tex_lim} | tile={eff_tile} | zone={zone_name}",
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

    def _sync_compositor_rlayers(scene, vl_name: str):
        if getattr(scene, "use_nodes", False) and getattr(scene, "node_tree", None):
            for node in scene.node_tree.nodes:
                if node.type == "R_LAYERS" and node.layer != vl_name:
                    node.layer = vl_name

    def _unexclude_branch(target_vl, col_name: str):
        """Des-excluye la coleccion y sus ancestros SIN encender hermanas no deseadas."""
        c = bpy.data.collections.get(col_name)
        if c is not None:
            c.hide_viewport = False
            c.hide_render = False
        on_path = set()

        def find_path(lc):
            hit = (lc.collection.name == col_name)
            for ch in lc.children:
                if find_path(ch):
                    hit = True
            if hit:
                on_path.add(lc.collection.name)
            return hit

        find_path(target_vl.layer_collection)
        if not on_path:
            return False

        def apply_path(lc):
            cn = lc.collection.name
            if cn == col_name:
                lc.exclude = False
                lc.collection.hide_render = False
                return
            if cn in on_path:
                was_ex = bool(lc.exclude)
                if was_ex:
                    lc.exclude = False
                    lc.collection.hide_render = False
                    for ch in lc.children:
                        if ch.collection.name not in on_path:
                            ch.exclude = True
                for ch in lc.children:
                    if ch.collection.name in on_path:
                        apply_path(ch)

        apply_path(target_vl.layer_collection)
        target_vl.update()
        return True

    def force_twr_real_visible(target_vl):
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

        for nm in ("M2_TWR_Interior_Realista", "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL"):
            _unexclude_branch(target_vl, nm)

        def hide_sim_lc(lc):
            if lc.collection.name == "M2_Sim_Estado_SIMULADOR":
                lc.exclude = True
                lc.collection.hide_render = True
                return
            for ch in lc.children:
                hide_sim_lc(ch)

        hide_sim_lc(target_vl.layer_collection)
        target_vl.update()

    def set_twr_mode(scene, sim_active: bool):
        col_fixed = bpy.data.collections.get("M2_Sim_Hardware_Fijo")
        col_real = bpy.data.collections.get("M2_Sim_Estado_REAL")
        col_sim = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
        if col_fixed:
            col_fixed.hide_viewport = False
            col_fixed.hide_render = False
        if col_real:
            col_real.hide_viewport = sim_active
            col_real.hide_render = sim_active
            for o in list(col_real.all_objects):
                try:
                    o.hide_viewport = sim_active
                    o.hide_render = sim_active
                except Exception:
                    pass
        if col_sim:
            col_sim.hide_viewport = not sim_active
            col_sim.hide_render = not sim_active
            for o in list(col_sim.all_objects):
                try:
                    o.hide_viewport = not sim_active
                    o.hide_render = not sim_active
                except Exception:
                    pass

        target_vl = bpy.context.view_layer

        def sync_lc(lc):
            cn = lc.collection.name
            if cn == "M2_Sim_Estado_REAL":
                lc.exclude = sim_active
            elif cn == "M2_Sim_Estado_SIMULADOR":
                lc.exclude = not sim_active
            elif cn == "M2_Sim_Hardware_Fijo":
                lc.exclude = False
            for ch in lc.children:
                sync_lc(ch)

        sync_lc(target_vl.layer_collection)

        led_mat = bpy.data.materials.get("LED_Techo_Cabina_TWR")
        if led_mat and led_mat.use_nodes and led_mat.node_tree:
            bsdf = next((n for n in led_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf and "Emission Strength" in bsdf.inputs and not bsdf.inputs["Emission Strength"].is_linked:
                bsdf.inputs["Emission Strength"].default_value = 0.15 if sim_active else 2.2

        targets = {
            "M2_Luz_Techo_Norte": (0.5, (0.55, 0.78, 1.0)) if sim_active else (18.0, (0.85, 0.92, 1.0)),
            "M2_Luz_Techo_Sur": (0.4, (0.55, 0.78, 1.0)) if sim_active else (14.0, (0.85, 0.92, 1.0)),
            "M2_Luz_Consola_O": (2.6, (0.50, 0.78, 1.0)) if sim_active else (6.5, (0.55, 0.80, 1.0)),
            "M2_Luz_Consola_E": (2.6, (0.50, 0.78, 1.0)) if sim_active else (6.5, (0.55, 0.80, 1.0)),
        }
        for lname, (en, col) in targets.items():
            lo = bpy.data.objects.get(lname)
            if lo and lo.type == "LIGHT":
                lo.hide_render = False
                lo.data.energy = en
                lo.data.color = col
        target_vl.update()

    def apply_fallback_zone(scene, zone, snap_ex, snap_hr, target_vl):
        def should_exclude(name, parent_ex):
            if parent_ex:
                return True
            nl = name.lower()
            if name == "Scene Collection":
                return False
            if zone in ("exterior_day", "exterior_golden"):
                return any(k in nl for k in ("m1_pa_", "m5_", "pb_ala_este_02b", "m6_", "07b_int_", "realismo_volumetria_hero"))
            if zone == "pb_02b":
                return any(k in nl for k in (
                    "m5_", "m1_pa_", "m2_twr_interior", "entorno_50km",
                    "grama_3d", "terreno_modulos", "pantano", "cerros", "hangar",
                    "m4_", "m3_", "bismarckia", "cerca", "garita", "vias_acceso",
                    "carport", "vehic", "auto", "estacionamiento", "deportiv",
                    "horizonte", "conas", "postes", "flora", "arbol", "palma",
                    "realismo_cloud_gobo", "realismo_volumetria_hero",
                ))
            if zone in ("planta_alta", "staircase_fpv"):
                drop = [
                    "m5_", "pb_ala_este_02b", "m6_", "m2_twr_interior", "entorno_50km",
                    "terreno_modulos", "pantano", "cerros", "hangar",
                    "m4_", "m3_", "deportiv", "horizonte", "conas", "realismo_cloud_gobo",
                ]
                if zone == "planta_alta":
                    drop.extend(["grama_3d", "bismarckia", "cerca", "garita", "vias_acceso", "carport", "vehic", "auto", "estacionamiento", "postes", "flora", "arbol", "palma"])
                return any(k in nl for k in drop)
            if zone == "app_m5":
                return any(k in nl for k in (
                    "pb_ala_este_02b", "m6_", "m1_pa_", "m2_twr_interior", "entorno_50km",
                    "grama_3d", "terreno_modulos", "pantano", "cerros", "hangar",
                    "m4_", "m3_", "bismarckia", "cerca", "garita", "vias_acceso",
                    "carport", "vehic", "auto", "estacionamiento", "deportiv",
                    "horizonte", "conas", "postes", "flora", "arbol", "palma",
                    "realismo_cloud_gobo",
                ))
            if zone in ("twr_transition", "twr_sim", "twr_real_golden"):
                return any(k in nl for k in ("pb_ala_este_02b", "m6_", "m1_pa_", "m5_", "m3_comedor", "realismo_volumetria_hero"))
            return False

        def walk(lc, parent_ex=False):
            name = lc.collection.name
            if name == "Scene Collection":
                for ch in lc.children:
                    walk(ch, False)
                return
            nl = name.lower()
            force_keep = (
                (zone in ("pb_02b", "pb_02b_extview") and "pb_ala_este_02b" in nl)
                or (zone == "pb_02b_extview" and any(k in nl for k in ("estacionamiento", "bismarckia", "vialidad", "terreno", "grama_3d", "horizonte", "baer", "hangar", "vehic")))
                or (zone == "app_m5" and ("m5_" in nl or "07b_int_" in nl))
                or (zone in ("planta_alta", "staircase_fpv") and ("m1_pa_" in nl or "07b_int_" in nl))
                or (zone == "staircase_fpv" and ("bismarckia" in nl or "estacionamiento" in nl))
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

    def set_zone(scene, zone, snap_ex, snap_hr):
        vl_map = {
            "exterior_day": "VL_Exterior_Aereo_50km",
            "exterior_golden": "VL_Exterior_Aereo_50km",
            "staircase_fpv": "VL_Interior_PA",
            "planta_alta": "VL_Interior_PA",
            "pb_02b": "VL_Interior_PB_Ala_Este",
            "pb_02b_extview": "VL_Interior_PB_Ala_Este",
            "app_m5": "VL_Interior_APP",
            "twr_transition": "VL_Interior_TWR",
            "twr_sim": "VL_Interior_TWR",
            "twr_real_golden": "VL_Interior_TWR",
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
                print(f"[SB_L4_BL] WARN aplicar_perfil_sector fallo ({exc}), usando fallback.", flush=True)
                apply_fallback_zone(scene, zone, snap_ex, snap_hr, target_vl)
        else:
            apply_fallback_zone(scene, zone, snap_ex, snap_hr, target_vl)
            _sync_compositor_rlayers(scene, target_vl.name)

        # Ajustes puntuales por zona ANTES de prune_excluded_in_memory
        if zone in ("exterior_day", "exterior_golden"):
            force_twr_real_visible(target_vl)
        elif zone == "staircase_fpv":
            # Mostrar estacionamiento real, fachada portico azul y palmeras Bismarckia por los ventanales turquesa
            _unexclude_branch(target_vl, "SEC_01_Edificio_IUAC_Fachada_y_Estructura")
            _unexclude_branch(target_vl, "03_Ext_Cuerpo_Central_BAER")
            _unexclude_branch(target_vl, "SEC_02E_Recorrido_Comun")
            _unexclude_branch(target_vl, "07b_Int_Recorrido_Aeropuerto")
            _unexclude_branch(target_vl, "SEC_03_Vialidad_Estacionamiento_y_Accesos")
            _unexclude_branch(target_vl, "Realismo_Palmas_Bismarckia")
            _unexclude_branch(target_vl, "Realismo_Estacionamiento_Satelital")
        elif zone == "planta_alta":
            _unexclude_branch(target_vl, "SEC_02E_Recorrido_Comun")
            _unexclude_branch(target_vl, "07b_Int_Recorrido_Aeropuerto")
        elif zone == "pb_02b":
            # Permite vista exterior limpia desde Recepcion PB hacia estacionamiento y palmas
            _unexclude_branch(target_vl, "Realismo_Palmas_Bismarckia")
            _unexclude_branch(target_vl, "Realismo_Estacionamiento_Satelital")
        elif zone == "pb_02b_extview":
            # Vista exterior completa a traves de las puertas de vidrio de Recepcion PB (v5_7)
            for nm in (
                "01_Terreno_Satelital_SVBC",
                "M4_SVBC_Terreno_AltaRes",
                "SEC_03_Vialidad_Estacionamiento_y_Accesos",
                "06_Ext_Vialidad_y_Entorno",
                "B1_Vialidad_Reconstruida_WGS84",
                "Realismo_Vialidad_Acceso_Terminal",
                "Realismo_Estacionamiento_Satelital",
                "Realismo_Palmas_Bismarckia",
                "Realismo_Grama_3D_PolyHaven",
                "03_Ext_Cuerpo_Central_BAER",
                "05_Ext_Fachada_Airside",
                "04_Hangares_y_Base_Aerea",
                "Realismo_Horizonte_SVBC",
                "Realismo_Vehiculos_SVBC",
            ):
                _unexclude_branch(target_vl, nm)
        elif zone == "app_m5":
            # Mostrar pasillo exterior Piso 2 para la transicion v5_12/v5_13 desde corredor neutro hacia puerta M5
            _unexclude_branch(target_vl, "SEC_02E_Recorrido_Comun")
            _unexclude_branch(target_vl, "07b_Int_Recorrido_Aeropuerto")
        elif zone == "twr_transition":
            for nm in (
                "SEC_02D_Piso3_Torre_TWR", "M2_TWR_Interior_Realista",
                "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL", "M2_Sim_Estado_SIMULADOR",
            ):
                _unexclude_branch(target_vl, nm)
            sim_c = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
            if sim_c is not None:
                sim_c.hide_viewport = False
                sim_c.hide_render = False
                for o in list(sim_c.all_objects):
                    try:
                        o.hide_viewport = False
                        o.hide_render = False
                    except Exception:
                        pass
            def _ex_twr_vol_t(lc):
                if lc.collection.name == "Realismo_Volumetria_Hero":
                    lc.exclude = True
                    lc.collection.hide_render = True
                    return
                for ch in lc.children:
                    _ex_twr_vol_t(ch)
            _ex_twr_vol_t(target_vl.layer_collection)
            for _vo in bpy.data.objects:
                if "iuac_ld2_vol_" in _vo.name.lower() or _vo.name == "IUAC_LD2_CloudGobo":
                    _vo.hide_render = True
        elif zone == "twr_sim":
            set_twr_mode(scene, True)
            def _ex_twr_vol_s(lc):
                if lc.collection.name == "Realismo_Volumetria_Hero":
                    lc.exclude = True
                    lc.collection.hide_render = True
                    return
                for ch in lc.children:
                    _ex_twr_vol_s(ch)
            _ex_twr_vol_s(target_vl.layer_collection)
            for _vo in bpy.data.objects:
                if "iuac_ld2_vol_" in _vo.name.lower() or _vo.name == "IUAC_LD2_CloudGobo":
                    _vo.hide_render = True
        elif zone == "twr_real_golden":
            set_twr_mode(scene, False)
            def _ex_twr_vol_g(lc):
                if lc.collection.name == "Realismo_Volumetria_Hero":
                    lc.exclude = True
                    lc.collection.hide_render = True
                    return
                for ch in lc.children:
                    _ex_twr_vol_g(ch)
            _ex_twr_vol_g(target_vl.layer_collection)
            for _vo in bpy.data.objects:
                if "iuac_ld2_vol_" in _vo.name.lower() or _vo.name == "IUAC_LD2_CloudGobo":
                    _vo.hide_render = True

        # Asegurar que Plantillas Tecnicas Ocultas sigan excluidas de render
        for tpl_sec in ("SEC_09_Plantillas_Tecnicas_Ocultas",):
            def _ex_tpl(lc):
                if lc.collection.name == tpl_sec:
                    lc.exclude = True
                    lc.collection.hide_render = True
                    return
                for ch in lc.children:
                    _ex_tpl(ch)
            _ex_tpl(target_vl.layer_collection)

        target_vl.update()
        return target_vl

    def _collect_vl_active_objs(target_vl):
        active_objs = set()
        active_lights = set()

        def walk(lc, parent_ex=False):
            eff_ex = parent_ex or bool(lc.exclude)
            if not eff_ex and not lc.collection.hide_render:
                for o in lc.collection.objects:
                    active_objs.add(o)
                    if o.type == "LIGHT" and not o.hide_render:
                        active_lights.add(o)
            for ch in lc.children:
                walk(ch, eff_ex)

        walk(target_vl.layer_collection, False)
        return active_objs, active_lights

    def prune_excluded_in_memory(scene, target_vl):
        n_objs_before = len(bpy.data.objects)
        n_imgs_before = len(bpy.data.images)
        protected_objs, _ = _collect_vl_active_objs(target_vl)

        for nm in ("INT_FINAL_Edificio_IUAC_Root", "Sol_SVBC_Barcelona"):
            o = bpy.data.objects.get(nm)
            if o is not None:
                protected_objs.add(o)
        for o in bpy.data.objects:
            if o.type == "CAMERA":
                protected_objs.add(o)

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
        print(
            f"[SB_L4_BL] PRUNE_EXCLUDED: objs={n_objs_before}->{len(bpy.data.objects)} "
            f"imgs={n_imgs_before}->{len(bpy.data.images)} RAM={rss}/{hwm}MB",
            flush=True,
        )

    def world_env_snapshot(scene):
        info = {
            "nodes": [], "sun": None, "bg_sky": None, "sky_hsv": None,
            "mix_fac_link": None, "mix_node": None, "mix_fac_val": 0.0,
            "mist": None, "legacy_mist_mix": None,
        }
        w = scene.world
        if w and hasattr(w, "mist_settings"):
            info["mist"] = (float(w.mist_settings.start), float(w.mist_settings.depth), str(w.mist_settings.falloff))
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
                elif n.type == "HUE_SAT" and n.name == "IUAC_L5_SkyHSV":
                    info["sky_hsv"] = (
                        n,
                        float(n.inputs["Saturation"].default_value),
                        float(n.inputs["Value"].default_value),
                    )
                elif n.type == "MAPPING":
                    info["mapping"] = (n, n.inputs["Rotation"].default_value[:])
                elif n.type == "MIX_SHADER":
                    info["mix_node"] = n
                    info["mix_fac_val"] = float(n.inputs["Fac"].default_value)
                    if n.inputs["Fac"].is_linked:
                        lk = n.inputs["Fac"].links[0]
                        info["mix_fac_link"] = (lk.from_node, lk.from_socket.name)
        if scene.use_nodes and scene.node_tree is not None:
            cnt = scene.node_tree
            leg_mix = cnt.nodes.get("Mix")
            if leg_mix is None:
                for nd in cnt.nodes:
                    if nd.type == "MIX_RGB" and not nd.name.startswith("IUAC_"):
                        fac_in = nd.inputs.get("Fac") or nd.inputs[0]
                        if fac_in.is_linked and fac_in.links[0].from_node.name == "Math.002":
                            leg_mix = nd
                            break
            if leg_mix is not None:
                info["legacy_mist_mix"] = (leg_mix, bool(leg_mix.mute))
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

    def _resolve_golden_hdri():
        cands = [golden_hdri_path]
        if getattr(args, "tex4k_dir", ""):
            t4h = Path(args.tex4k_dir) / "hdris"
            cands.append(t4h / "evening_road_01_puresky_4k_half16_zip.exr")
            cands.append(t4h / "evening_road_01_puresky_4k.exr")
        if len(here_parents) >= 3:
            ph_h4k = here_parents[2] / "escenas" / "assets" / "textures_4k_hero" / "hdris"
            cands.append(ph_h4k / "evening_road_01_puresky_4k_half16_zip.exr")
            ph_dir = here_parents[2] / "escenas" / "assets" / "polyhaven_realismo" / "hdris"
            cands.append(ph_dir / "evening_road_01_puresky_4k.exr")
            cands.append(ph_dir / "evening_road_01_puresky_2k.exr")
        cands.extend([GOLDEN_HDRI_4K, GOLDEN_HDRI_2K])
        for p in cands:
            try:
                if p and Path(p).is_file() and Path(p).stat().st_size > 1_000_000:
                    return Path(p)
            except Exception:
                continue
        return None

    def set_golden_mist_compositor(scene, snap, active: bool, target_vl):
        if not scene.use_nodes or scene.node_tree is None:
            return
        nt = scene.node_tree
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

        leg_info = snap.get("legacy_mist_mix")
        if not active:
            if leg_info is not None:
                leg_info[0].mute = leg_info[1]
            if snap.get("mist") is not None and scene.world and hasattr(scene.world, "mist_settings"):
                ms_s, ms_d, ms_f = snap["mist"]
                scene.world.mist_settings.start = ms_s
                scene.world.mist_settings.depth = ms_d
                scene.world.mist_settings.falloff = ms_f
            return

        # Silenciar el Mist legado azul-gris para eliminar el doble pase de niebla
        if leg_info is not None:
            leg_info[0].mute = True

        target_vl.use_pass_mist = True
        scene.world.mist_settings.start = 650.0
        scene.world.mist_settings.depth = 14000.0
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
        mr.inputs["To Max"].default_value = 0.07
        mr.location = (comp.location.x - 560, comp.location.y - 180)
        nt.links.new(rl.outputs["Mist"], mr.inputs["Value"])

        sky_cut = nt.nodes.new("CompositorNodeMapRange")
        sky_cut.name = "IUAC_L4_GoldenMistSkyCut"
        sky_cut.use_clamp = True
        sky_cut.inputs["From Min"].default_value = 0.90
        sky_cut.inputs["From Max"].default_value = 0.998
        sky_cut.inputs["To Min"].default_value = 1.0
        sky_cut.inputs["To Max"].default_value = 0.0
        sky_cut.location = (comp.location.x - 560, comp.location.y - 380)
        nt.links.new(rl.outputs["Mist"], sky_cut.inputs["Value"])

        mul = nt.nodes.new("CompositorNodeMath")
        mul.name = "IUAC_L4_GoldenMistMul"
        mul.operation = "MULTIPLY"
        mul.use_clamp = True
        mul.location = (comp.location.x - 360, comp.location.y - 240)
        nt.links.new(mr.outputs["Value"], mul.inputs[0])
        nt.links.new(sky_cut.outputs["Value"], mul.inputs[1])

        if bpy.app.version >= (4, 0, 0):
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type = "RGBA"
            mx.blend_type = "MIX"
            mx.name = "IUAC_L4_GoldenMistMix"
            mx.location = (comp.location.x - 180, comp.location.y)
            mx.inputs[7].default_value = (1.0, 0.87, 0.70, 1.0)
            nt.links.new(mul.outputs["Value"], mx.inputs[0])
            nt.links.new(src, mx.inputs[6])
            nt.links.new(mx.outputs[2], tgt_in)
        else:
            mx = nt.nodes.new("CompositorNodeMixRGB")
            mx.blend_type = "MIX"
            mx.name = "IUAC_L4_GoldenMistMix"
            mx.location = (comp.location.x - 180, comp.location.y)
            mx.inputs[2].default_value = (1.0, 0.87, 0.70, 1.0)
            nt.links.new(mul.outputs["Value"], mx.inputs[0])
            nt.links.new(src, mx.inputs[1])
            nt.links.new(mx.outputs[0], tgt_in)

    def apply_golden_world(scene, snap, active: bool, target_vl, rot_z_deg: float = 120.0):
        wnt = scene.world.node_tree if (scene.world and scene.world.use_nodes and scene.world.node_tree) else None
        # Limpiar nodos temporales previos de cielo dorado
        if wnt is not None:
            for nd in list(wnt.nodes):
                if nd.name.startswith("IUAC_SB_GoldSky_"):
                    wnt.nodes.remove(nd)
        resolved_hdri = _resolve_golden_hdri() if active else None
        if active and resolved_hdri is not None:
            img = bpy.data.images.load(str(resolved_hdri), check_existing=True)
            for cs in ("Linear Rec.709", "Linear", "Non-Color"):
                try:
                    img.colorspace_settings.name = cs
                    break
                except Exception:
                    pass
            for n, _orig in snap["nodes"]:
                n.image = img
            # Usar el HDRI dorado REAL de Poly Haven en rayos de camara, glossy y GI (sin ColorRamp gris sintetico)
            if snap.get("mix_node") is not None and wnt is not None:
                if snap.get("bg_sky") is not None:
                    wnt.links.new(snap["bg_sky"][0].outputs["Background"], snap["mix_node"].inputs[2])
                fac_in = snap["mix_node"].inputs["Fac"]
                if snap.get("mix_fac_link") is not None and not fac_in.is_linked:
                    fn, fs = snap["mix_fac_link"]
                    wnt.links.new(fn.outputs[fs], fac_in)
            if "bg" in snap:
                snap["bg"][0].inputs["Strength"].default_value = 0.72
            if "bg_sky" in snap and snap["bg_sky"] is not None:
                snap["bg_sky"][0].inputs["Strength"].default_value = 1.55
            if snap.get("sky_hsv") is not None:
                hsv_nd = snap["sky_hsv"][0]
                hsv_nd.inputs["Saturation"].default_value = 1.04
                hsv_nd.inputs["Value"].default_value = 0.96
            if "mapping" in snap:
                rx, ry, _ = snap["mapping"][1]
                snap["mapping"][0].inputs["Rotation"].default_value = (rx, ry, math.radians(rot_z_deg))
            if snap["sun"]:
                sun = snap["sun"][0]
                sun_dir_to_sky = Vector((-0.94, -0.14, 0.215)).normalized()
                sun.rotation_euler = (-sun_dir_to_sky).to_track_quat("-Z", "Y").to_euler()
                sun.data.energy = 5.8
                sun.data.color = (1.0, 0.74, 0.45)
                sun.data.angle = math.radians(0.55)
            print(f"[SB_L4_BL] GOLDEN_HDRI={resolved_hdri.name} rot_z={rot_z_deg:.2f}deg", flush=True)
        elif active and wnt is not None:
            # Fallback fisico Nishita si no existe el EXR dorado en disco
            sky = wnt.nodes.new("ShaderNodeTexSky")
            sky.name = "IUAC_SB_GoldSky_Nishita"
            sky.sky_type = "NISHITA"
            sky.sun_disc = True
            sky.sun_elevation = math.radians(11.5)
            sky.sun_rotation = math.radians(rot_z_deg)
            sky.air_density = 1.1
            sky.dust_density = 1.0
            sky.ozone_density = 1.8
            bg_n = wnt.nodes.new("ShaderNodeBackground")
            bg_n.name = "IUAC_SB_GoldSky_BG"
            bg_n.inputs["Strength"].default_value = 0.85
            wnt.links.new(sky.outputs["Color"], bg_n.inputs["Color"])
            if "bg" in snap:
                wnt.links.new(sky.outputs["Color"], snap["bg"][0].inputs["Color"])
                snap["bg"][0].inputs["Strength"].default_value = 0.75
            if snap.get("mix_node") is not None:
                wnt.links.new(bg_n.outputs["Background"], snap["mix_node"].inputs[2])
            if snap["sun"]:
                sun = snap["sun"][0]
                sun_dir_to_sky = Vector((-0.94, -0.14, 0.215)).normalized()
                sun.rotation_euler = (-sun_dir_to_sky).to_track_quat("-Z", "Y").to_euler()
                sun.data.energy = 6.2
                sun.data.color = (1.0, 0.78, 0.52)
                sun.data.angle = math.radians(0.60)
            print("[SB_L4_BL] GOLDEN_FALLBACK=NISHITA (EXR no encontrado)", flush=True)
        else:
            for n, orig_img in snap["nodes"]:
                n.image = orig_img
            if wnt is not None and "bg" in snap and snap["nodes"]:
                wnt.links.new(snap["nodes"][0][0].outputs["Color"], snap["bg"][0].inputs["Color"])
            if snap.get("mix_node") is not None and wnt is not None:
                if snap.get("bg_sky") is not None:
                    wnt.links.new(snap["bg_sky"][0].outputs["Background"], snap["mix_node"].inputs[2])
                fac_in = snap["mix_node"].inputs["Fac"]
                fac_in.default_value = snap.get("mix_fac_val", 0.0)
                if snap.get("mix_fac_link") is not None and not fac_in.is_linked:
                    fn, fs = snap["mix_fac_link"]
                    wnt.links.new(fn.outputs[fs], fac_in)
            if "bg" in snap:
                snap["bg"][0].inputs["Strength"].default_value = snap["bg"][1]
            if "bg_sky" in snap and snap["bg_sky"] is not None:
                snap["bg_sky"][0].inputs["Strength"].default_value = snap["bg_sky"][1]
            if snap.get("sky_hsv") is not None:
                hsv_nd, orig_sat, orig_val = snap["sky_hsv"]
                hsv_nd.inputs["Saturation"].default_value = orig_sat
                hsv_nd.inputs["Value"].default_value = orig_val
            if "mapping" in snap:
                snap["mapping"][0].inputs["Rotation"].default_value = snap["mapping"][1]
            if snap["sun"]:
                sun, orig_rot, orig_e, orig_c, orig_a = snap["sun"]
                sun.rotation_euler = orig_rot
                sun.data.energy = orig_e
                sun.data.color = orig_c
                sun.data.angle = orig_a
        set_golden_mist_compositor(scene, snap, active, target_vl)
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
            saved_sun = None
            if snap["sun"]:
                sun = snap["sun"][0]
                saved_sun = (sun.rotation_euler.copy(), float(sun.data.energy), tuple(sun.data.color), float(sun.data.angle))
                to_sun = (r_rot @ Vector((0.45, -0.82, 0.34)).normalized()).normalized()
                sun.rotation_euler = (-to_sun).to_track_quat("-Z", "Y").to_euler()
                sun.data.energy = 14.0
                sun.data.color = (1.0, 0.90, 0.74)
                sun.data.angle = math.radians(1.0)
            saved_bg = None
            if "bg" in snap:
                saved_bg = float(snap["bg"][0].inputs["Strength"].default_value)
                snap["bg"][0].inputs["Strength"].default_value = 0.95
            return (saved_panels, saved_sun, saved_bg)
        if saved:
            saved_panels, saved_sun, saved_bg = saved
            for po, oe, oc in saved_panels:
                po.data.energy = oe
                po.data.color = oc
            if saved_sun and snap["sun"]:
                sun = snap["sun"][0]
                sun.rotation_euler, sun.data.energy, sun.data.color, sun.data.angle = saved_sun
            if saved_bg is not None and "bg" in snap:
                snap["bg"][0].inputs["Strength"].default_value = saved_bg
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

    def check_ray_clear(scene, loc, tgt, max_block_dist=0.55):
        depsgraph = bpy.context.evaluated_depsgraph_get()
        direction = Vector(tgt) - Vector(loc)
        dist = direction.length
        if dist < 1e-3:
            return True, None, 0.0
        hit, hit_loc, _normal, _idx, hit_obj, _mat = scene.ray_cast(
            depsgraph, Vector(loc), direction.normalized(), distance=dist
        )
        if hit and hit_obj is not None:
            hd = (hit_loc - Vector(loc)).length
            if hd < max_block_dist:
                return False, hit_obj.name, round(hd, 2)
            return True, hit_obj.name, round(hd, 2)
        return True, None, round(dist, 2)

    def verify_png(png_path: Path) -> dict[str, Any]:
        img = bpy.data.images.load(str(png_path), check_existing=False)
        try:
            px = img.pixels[:]
            n = len(px) // 4
            if n <= 0:
                return {"mean_luma": 0.0, "max_luma": 0.0, "magenta_pct": 0.0}
            step = max(1, n // 4000)
            s = mx = 0.0
            mag = 0
            cnt = 0
            for i in range(0, n, step):
                b = i * 4
                r, g, bl = px[b], px[b + 1], px[b + 2]
                luma = 0.2126 * r + 0.7152 * g + 0.0722 * bl
                s += luma
                mx = max(mx, r, g, bl)
                if r > 0.85 and g < 0.15 and bl > 0.85:
                    mag += 1
                cnt += 1
            return {
                "mean_luma": round(s / max(1, cnt), 4),
                "max_luma": round(mx, 4),
                "magenta_pct": round(100.0 * mag / max(1, cnt), 3),
            }
        finally:
            bpy.data.images.remove(img)

    scene = bpy.context.scene
    tex_lim = zone_tex_limit(zone_name)
    backend = "RAYCAST_LOCAL" if raycast_only else setup_cycles_l4(scene, tex_lim)
    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None, "Falta INT_FINAL_Edificio_IUAC_Root"
    R = root.matrix_world.copy()
    R_inv = R.inverted_safe()

    def bw(x, y, z):
        return R @ Vector((x, y, z))

    snap_ex, snap_hr = snapshot_layer_cols(scene)
    ws = world_env_snapshot(scene)

    # Helpers para transicion TWR (v6_3 persianas a media altura, v6_4 proyectores activos)
    def _ensure_twr_proj_beam_mat():
        name = "SB_Mat_ProjBeam"
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (420, 0)
        mix = nt.nodes.new("ShaderNodeMixShader")
        mix.location = (200, 0)
        mix.inputs["Fac"].default_value = 0.14
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        tr.location = (-80, 100)
        em = nt.nodes.new("ShaderNodeEmission")
        em.location = (-80, -80)
        em.inputs["Color"].default_value = (0.55, 0.85, 1.0, 1.0)
        em.inputs["Strength"].default_value = 1.15
        nt.links.new(tr.outputs["BSDF"], mix.inputs[1])
        nt.links.new(em.outputs["Emission"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
        return mat

    def _build_twr_beam_pyramid(name: str, apex_local: Vector, corners_local: list[Vector], mat):
        old = bpy.data.objects.get(name)
        if old is not None:
            bpy.data.objects.remove(old, do_unlink=True)
        bm = bmesh.new()
        va = bm.verts.new(apex_local)
        vcs = [bm.verts.new(c) for c in corners_local]
        for i in range(4):
            bm.faces.new((va, vcs[i], vcs[(i + 1) % 4]))
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat)
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        ob.parent = root
        ob.matrix_parent_inverse = Matrix.Identity(4)
        ob.matrix_basis = Matrix.Identity(4)
        ob.visible_shadow = False
        return ob

    def _apply_twr_transition_mode(mode: str | None) -> dict[str, Any]:
        if not mode:
            return {}
        info: dict[str, Any] = {"mode": mode}
        # Asegurar des-exclusion y evaluacion de matriz ANTES de leer matrix_world (evita bug v1.0)
        for nm in (
            "SEC_02D_Piso3_Torre_TWR", "M2_TWR_Interior_Realista",
            "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL", "M2_Sim_Estado_SIMULADOR",
        ):
            _unexclude_branch(target_vl, nm)
        col_real = bpy.data.collections.get("M2_Sim_Estado_REAL")
        if col_real is not None:
            col_real.hide_viewport = True
            col_real.hide_render = True
            for o in list(col_real.all_objects):
                o.hide_viewport = True
                o.hide_render = True
        col_sim = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
        if col_sim is not None:
            col_sim.hide_viewport = False
            col_sim.hide_render = False
            for o in list(col_sim.all_objects):
                o.hide_viewport = False
                o.hide_render = False
        target_vl.update()
        deps = bpy.context.evaluated_depsgraph_get()

        blinds_top = (
            ("M2_Sim_Pantalla_Oeste", 15.812),
            ("M2_Sim_Pantalla_Norte", 15.812),
            ("M2_Sim_Pantalla_Este", 15.812),
            ("M2_Sim_Blackout_Sur", 15.812),
            ("M2_Sim_Blackout_Sobrepuerta", 15.812),
            ("M2_Sim_Estor_Puerta_Oeste", 14.945),
        )
        is_half = (mode == "blinds_half")
        frac = 0.52 if is_half else 1.00
        # Almacenar coordenadas originales en memoria si ya se escalaron antes en el mismo subproceso
        for ob_name, z_top in blinds_top:
            ob = bpy.data.objects.get(ob_name)
            if ob is None or ob.type != "MESH" or ob.data is None:
                continue
            if ob.data.users > 1:
                ob.data = ob.data.copy()
            eob = ob.evaluated_get(deps)
            mw = eob.matrix_world.copy()
            mw_inv = mw.inverted_safe()
            cache_key = "_sb2_orig_local_verts"
            if cache_key not in ob:
                orig_pts = []
                for v in ob.data.vertices:
                    pl = R_inv @ (mw @ v.co)
                    orig_pts.append((float(pl.x), float(pl.y), float(pl.z)))
                ob[cache_key] = [coord for pt in orig_pts for coord in pt]
            flat = list(ob[cache_key])
            for idx_v, v in enumerate(ob.data.vertices):
                ox, oy, oz = flat[idx_v * 3], flat[idx_v * 3 + 1], flat[idx_v * 3 + 2]
                nz = z_top + (oz - z_top) * frac
                v.co = mw_inv @ (R @ Vector((ox, oy, nz)))
            ob.data.update()
            if ob_name == "M2_Sim_Pantalla_Norte":
                pts_chk = [R_inv @ (mw @ v.co) for v in ob.data.vertices]
                info["norte_z_range_local"] = [
                    round(min(p.z for p in pts_chk), 3),
                    round(max(p.z for p in pts_chk), 3),
                ]

        # Opticas laser activas
        for o in bpy.data.objects:
            if o.name.startswith("M2_EB810E_Optica_Activa_"):
                o.hide_viewport = is_half
                o.hide_render = is_half

        # Conos volumetricos de proyeccion Epson
        for bname in ("SB_TWR_ProjBeam_Norte", "SB_TWR_ProjBeam_Oeste", "SB_TWR_ProjBeam_Este"):
            old_b = bpy.data.objects.get(bname)
            if old_b is not None:
                bpy.data.objects.remove(old_b, do_unlink=True)
        if not is_half and not raycast_only:
            beam_mat = _ensure_twr_proj_beam_mat()
            beam_defs = (
                (
                    "SB_TWR_ProjBeam_Norte",
                    Vector((-3.050, 31.725, 15.635)),
                    [Vector((-4.980, 32.228, 14.208)), Vector((-1.120, 32.228, 14.208)),
                     Vector((-1.120, 32.228, 15.808)), Vector((-4.980, 32.228, 15.808))],
                ),
                (
                    "SB_TWR_ProjBeam_Oeste",
                    Vector((-4.420, 30.730, 15.635)),
                    [Vector((-4.978, 29.224, 14.208)), Vector((-4.978, 32.230, 14.208)),
                     Vector((-4.978, 32.230, 15.808)), Vector((-4.978, 29.224, 15.808))],
                ),
                (
                    "SB_TWR_ProjBeam_Este",
                    Vector((-1.680, 30.730, 15.635)),
                    [Vector((-1.122, 32.230, 14.208)), Vector((-1.122, 28.410, 14.208)),
                     Vector((-1.122, 28.410, 15.808)), Vector((-1.122, 32.230, 15.808))],
                ),
            )
            for bname, apex, corners in beam_defs:
                _build_twr_beam_pyramid(bname, apex, corners, beam_mat)

        # Pantallas ALR: negro mate opaco en v6_3 (blackout bajando) vs proyeccion viva en v6_4
        for mname in ("M2_Sim_Pantalla_Oeste_ALR", "M2_Sim_Pantalla_Norte_ALR", "M2_Sim_Pantalla_Este_ALR"):
            mat = bpy.data.materials.get(mname)
            if mat is None or not mat.use_nodes or mat.node_tree is None:
                continue
            nt = mat.node_tree
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None:
                continue
            bc_in = bsdf.inputs.get("Base Color")
            hsv = nt.nodes.get("SB2_ScreenPowerHSV")
            if bc_in is not None and bc_in.is_linked and hsv is None:
                src_sock = bc_in.links[0].from_socket
                hsv = nt.nodes.new("ShaderNodeHueSaturation")
                hsv.name = "SB2_ScreenPowerHSV"
                hsv.location = (bsdf.location.x - 180, bsdf.location.y + 120)
                nt.links.new(src_sock, hsv.inputs["Color"])
                nt.links.new(hsv.outputs["Color"], bc_in)
            if hsv is not None:
                hsv.inputs["Value"].default_value = 0.025 if is_half else 1.0
            es = bsdf.inputs.get("Emission Strength")
            if es is not None and not es.is_linked:
                es.default_value = 0.0 if is_half else 1.65
            rg = bsdf.inputs.get("Roughness")
            if rg is not None and not rg.is_linked:
                rg.default_value = 0.85 if is_half else 0.45

        # Iluminacion de cabina TWR
        led_mat = bpy.data.materials.get("LED_Techo_Cabina_TWR")
        if led_mat and led_mat.use_nodes and led_mat.node_tree:
            bsdf = next((n for n in led_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf and "Emission Strength" in bsdf.inputs and not bsdf.inputs["Emission Strength"].is_linked:
                bsdf.inputs["Emission Strength"].default_value = 1.45 if is_half else 0.15
        targets = {
            "M2_Luz_Techo_Norte": (12.0, (0.85, 0.92, 1.0)) if is_half else (0.5, (0.55, 0.78, 1.0)),
            "M2_Luz_Techo_Sur": (10.0, (0.85, 0.92, 1.0)) if is_half else (0.4, (0.55, 0.78, 1.0)),
            "M2_Luz_Consola_O": (4.8, (0.55, 0.80, 1.0)) if is_half else (2.6, (0.50, 0.78, 1.0)),
            "M2_Luz_Consola_E": (4.8, (0.55, 0.80, 1.0)) if is_half else (2.6, (0.50, 0.78, 1.0)),
        }
        for lname, (en, col) in targets.items():
            lo = bpy.data.objects.get(lname)
            if lo and lo.type == "LIGHT":
                lo.hide_render = False
                lo.data.energy = en
                lo.data.color = col
        target_vl.update()
        print(f"[SB_L4_BL] TWR_TRANSITION mode={mode} frac={frac} info={info}", flush=True)
        return info

    # Lookdev L5 en memoria para v6_7 (Torre Real -> Balconcillo al atardecer dorado)
    v6_7_l5_applied = False

    def _apply_v6_7_l5_lookdev() -> None:
        nonlocal v6_7_l5_applied
        if v6_7_l5_applied or raycast_only:
            return
        v6_7_l5_applied = True
        sun_old = bpy.data.objects.get("Sol_SVBC_Barcelona")
        if sun_old is not None and sun_old.type == "LIGHT":
            sun_old.hide_render = True
            sun_old.hide_viewport = True

        world = scene.world
        if world is None:
            world = bpy.data.worlds.new("World_L5_Nishita")
            scene.world = world
        world.use_nodes = True
        wnt = world.node_tree
        wnt.nodes.clear()
        n_sky = wnt.nodes.new("ShaderNodeTexSky")
        n_sky.name = "L5_Nishita_Sky"
        n_sky.sky_type = "NISHITA"
        n_sky.sun_disc = True
        n_sky.sun_size = math.radians(0.75)
        n_sky.sun_intensity = 1.05
        n_sky.sun_elevation = math.radians(10.5)
        n_sky.sun_rotation = math.radians(255.0)
        n_sky.altitude = 15.0
        n_sky.air_density = 1.35
        n_sky.dust_density = 1.95
        n_sky.ozone_density = 1.50
        n_bg = wnt.nodes.new("ShaderNodeBackground")
        n_bg.inputs["Strength"].default_value = 0.55
        n_wout = wnt.nodes.new("ShaderNodeOutputWorld")
        wnt.links.new(n_sky.outputs["Color"], n_bg.inputs["Color"])
        wnt.links.new(n_bg.outputs["Background"], n_wout.inputs["Surface"])

        target_vl.use_pass_mist = True
        if hasattr(world, "mist_settings"):
            world.mist_settings.start = 650.0
            world.mist_settings.depth = 9500.0
            world.mist_settings.falloff = "QUADRATIC"

        # Luces interiores rebalanceadas sin reflejos rectangulares en cristales
        for lname, (en, col_rgb) in {
            "M2_Luz_Techo_Norte": (2.5, (1.0, 0.93, 0.84)),
            "M2_Luz_Techo_Sur": (2.05, (1.0, 0.93, 0.84)),
            "M2_Luz_Consola_O": (1.2, (0.95, 0.93, 0.90)),
            "M2_Luz_Consola_E": (1.2, (0.95, 0.93, 0.90)),
        }.items():
            lo = bpy.data.objects.get(lname)
            if lo is not None and lo.type == "LIGHT":
                lo.hide_render = False
                lo.data.energy = en
                lo.data.color = col_rgb
                if hasattr(lo, "visible_glossy"):
                    lo.visible_glossy = False
                if hasattr(lo, "visible_transmission"):
                    lo.visible_transmission = False

        def _get_bsdf(mat):
            if mat is None or not mat.use_nodes or mat.node_tree is None:
                return None
            return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)

        def _set_sock(node, names, val, unlink=False):
            for nm in names:
                s = node.inputs.get(nm)
                if s is None:
                    continue
                if unlink and s.is_linked:
                    for lk in list(s.links):
                        node.id_data.links.remove(lk)
                if not s.is_linked:
                    try:
                        s.default_value = val
                        return
                    except Exception:
                        pass

        led_bs = _get_bsdf(bpy.data.materials.get("LED_Techo_Cabina_TWR"))
        if led_bs is not None:
            _set_sock(led_bs, ("Emission Strength",), 0.25, unlink=True)
            _set_sock(led_bs, ("Emission Color", "Emission"), (1.0, 0.95, 0.88, 1.0), unlink=True)

        # Light Portals en ventanas Oeste/Sur y puerta Oeste
        portal_col = bpy.data.collections.get("L5_TWR_Portals") or bpy.data.collections.new("L5_TWR_Portals")
        if portal_col.name not in scene.collection.children:
            scene.collection.children.link(portal_col)
        for pname, ploc, ptgt, sx, sy in (
            ("L5_Portal_TWR_Oeste", (-5.40, 30.35, 14.95), (-3.00, 30.35, 14.80), 3.4, 1.65),
            ("L5_Portal_TWR_Sur", (-3.05, 28.05, 14.95), (-3.05, 30.50, 14.80), 3.8, 1.65),
            ("L5_Portal_TWR_Puerta", (-5.35, 28.80, 14.30), (-3.20, 29.00, 14.30), 1.15, 2.05),
        ):
            if bpy.data.objects.get(pname) is not None:
                continue
            ld = bpy.data.lights.new(pname, type="AREA")
            ld.shape = "RECTANGLE"
            ld.size = sx
            ld.size_y = sy
            if hasattr(ld, "is_portal"):
                ld.is_portal = True
            lo = bpy.data.objects.new(pname, ld)
            wloc = R @ Vector(ploc)
            wtgt = R @ Vector(ptgt)
            lo.location = wloc
            lo.rotation_euler = (wtgt - wloc).to_track_quat("-Z", "Y").to_euler()
            portal_col.objects.link(lo)

        # Flat shading en parantes rojos + micro-material Rojo_Oxido_Metal_2026
        carp_obj = bpy.data.objects.get("TWR_Carpinteria_Roja")
        if carp_obj is not None and carp_obj.type == "MESH" and carp_obj.data is not None:
            for poly in carp_obj.data.polygons:
                poly.use_smooth = False
            carp_obj.data.update()
        rojo_bs = _get_bsdf(bpy.data.materials.get("Rojo_Oxido_Metal_2026"))
        if rojo_bs is not None:
            nt_r = rojo_bs.id_data
            if nt_r.nodes.get("L5_RojoOxido_HSV") is None:
                bc_in = rojo_bs.inputs["Base Color"]
                src = bc_in.links[0].from_socket if bc_in.is_linked else None
                hsv = nt_r.nodes.new("ShaderNodeHueSaturation")
                hsv.name = "L5_RojoOxido_HSV"
                hsv.inputs["Saturation"].default_value = 0.78
                hsv.inputs["Value"].default_value = 0.68
                if src is not None:
                    nt_r.links.new(src, hsv.inputs["Color"])
                else:
                    hsv.inputs["Color"].default_value = tuple(bc_in.default_value)
                nt_r.links.new(hsv.outputs["Color"], bc_in)
            _set_sock(rojo_bs, ("Metallic",), 0.22, unlink=True)
            _set_sock(rojo_bs, ("Coat Weight", "Coat", "Clearcoat"), 0.14)
            _set_sock(rojo_bs, ("Coat Roughness", "Clearcoat Roughness"), 0.28)
            _set_sock(rojo_bs, ("Roughness",), 0.40, unlink=True)

        # Vidrio panoramico nitido sin niebla ni distorsion
        vid_mat = bpy.data.materials.get("Vidrio_ATC_Cabina_TWR")
        if vid_mat is not None:
            vid_mat.use_nodes = True
            nt_v = vid_mat.node_tree
            nt_v.nodes.clear()
            out_v = nt_v.nodes.new("ShaderNodeOutputMaterial")
            lw = nt_v.nodes.new("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.5
            pw = nt_v.nodes.new("ShaderNodeMath")
            pw.operation = "POWER"
            pw.inputs[1].default_value = 3.6
            mr = nt_v.nodes.new("ShaderNodeMapRange")
            mr.clamp = True
            mr.inputs["To Min"].default_value = 0.045
            mr.inputs["To Max"].default_value = 0.46
            tr = nt_v.nodes.new("ShaderNodeBsdfTransparent")
            tr.inputs["Color"].default_value = (0.945, 0.970, 0.960, 1.0)
            gl = nt_v.nodes.new("ShaderNodeBsdfGlossy")
            gl.inputs["Color"].default_value = (0.97, 0.99, 1.0, 1.0)
            gl.inputs["Roughness"].default_value = 0.004
            mx = nt_v.nodes.new("ShaderNodeMixShader")
            lp = nt_v.nodes.new("ShaderNodeLightPath")
            tr_sh = nt_v.nodes.new("ShaderNodeBsdfTransparent")
            tr_sh.inputs["Color"].default_value = (0.985, 0.995, 0.985, 1.0)
            mx_sh = nt_v.nodes.new("ShaderNodeMixShader")
            nt_v.links.new(lw.outputs["Facing"], pw.inputs[0])
            nt_v.links.new(pw.outputs["Value"], mr.inputs["Value"])
            nt_v.links.new(mr.outputs["Result"], mx.inputs["Fac"])
            nt_v.links.new(tr.outputs["BSDF"], mx.inputs[1])
            nt_v.links.new(gl.outputs["BSDF"], mx.inputs[2])
            nt_v.links.new(lp.outputs["Is Shadow Ray"], mx_sh.inputs["Fac"])
            nt_v.links.new(mx.outputs["Shader"], mx_sh.inputs[1])
            nt_v.links.new(tr_sh.outputs["BSDF"], mx_sh.inputs[2])
            nt_v.links.new(mx_sh.outputs["Shader"], out_v.inputs["Surface"])

        # Letrero EXIT verde esmerilado retroiluminado
        exit_mat = bpy.data.materials.get("M2_Letrero_Salida_Emisivo")
        if exit_mat is not None and exit_mat.use_nodes and exit_mat.node_tree is not None:
            nt_e = exit_mat.node_tree
            out_e = next((n for n in nt_e.nodes if n.type == "OUTPUT_MATERIAL"), None)
            bs_e = _get_bsdf(exit_mat)
            if bs_e is not None and out_e is not None and nt_e.nodes.get("L5_Exit_Translucent") is None:
                _set_sock(bs_e, ("Roughness",), 0.14, unlink=True)
                _set_sock(bs_e, ("Emission Strength",), 2.10, unlink=True)
                _set_sock(bs_e, ("Emission Color", "Emission"), (0.24, 0.94, 0.48, 1.0), unlink=True)
                trl = nt_e.nodes.new("ShaderNodeBsdfTranslucent")
                trl.name = "L5_Exit_Translucent"
                trl.inputs["Color"].default_value = (0.30, 0.92, 0.52, 1.0)
                mx_e = nt_e.nodes.new("ShaderNodeMixShader")
                mx_e.inputs["Fac"].default_value = 0.22
                for lk in list(out_e.inputs["Surface"].links):
                    nt_e.links.remove(lk)
                nt_e.links.new(bs_e.outputs["BSDF"], mx_e.inputs[1])
                nt_e.links.new(trl.outputs["BSDF"], mx_e.inputs[2])
                nt_e.links.new(mx_e.outputs["Shader"], out_e.inputs["Surface"])

        # Tapajuntas grafito sobre M2_Repisa_Antepecho_360 / TWR_Base_Sur
        rep_obj = bpy.data.objects.get("M2_Repisa_Antepecho_360")
        base_s = bpy.data.objects.get("TWR_Base_Sur")
        enc_mat = bpy.data.materials.get("M2_Consola_Encimera_Grafito")
        if rep_obj is not None and base_s is not None and enc_mat is not None and bpy.data.objects.get("L5_SillCap_Sur") is None:
            r_pts = [R_inv @ (rep_obj.matrix_world @ Vector(c)) for c in rep_obj.bound_box]
            b_pts = [R_inv @ (base_s.matrix_world @ Vector(c)) for c in base_s.bound_box]
            bx0, bx1 = min(p.x for p in b_pts), max(p.x for p in b_pts)
            by0, by1 = min(p.y for p in b_pts), max(p.y for p in b_pts)
            bz1 = max(p.z for p in b_pts)
            rz1 = max(p.z for p in r_pts)
            if rz1 >= bz1 - 0.15:
                bm = bmesh.new()
                cap_y0, cap_y1 = by0 - 0.015, by1 + 0.085
                cap_z0, cap_z1 = min(bz1, rz1) - 0.055, max(bz1, rz1) + 0.008
                bmesh.ops.create_cube(
                    bm, size=1.0,
                    matrix=Matrix.Translation((0.5 * (bx0 + bx1), 0.5 * (cap_y0 + cap_y1), 0.5 * (cap_z0 + cap_z1)))
                    @ Matrix.Diagonal((bx1 - bx0 + 0.02, cap_y1 - cap_y0, cap_z1 - cap_z0, 1.0)),
                )
                me_c = bpy.data.meshes.new("L5_SillCap_Sur_Mesh")
                me_c.materials.append(enc_mat)
                bm.to_mesh(me_c)
                bm.free()
                cap_o = bpy.data.objects.new("L5_SillCap_Sur", me_c)
                scene.collection.objects.link(cap_o)
                cap_o.parent = root
                cap_o.matrix_parent_inverse = Matrix.Identity(4)
                cap_o.matrix_basis = Matrix.Identity(4)

        # Elevacion sutil de negros aplastados en consolas y antepechos
        for mn, bc_val, met, rval in (
            ("M2_Consola_Cuerpo_GrisAzul", (0.032, 0.052, 0.080, 1.0), 0.12, 0.40),
            ("M2_Consola_Encimera_Grafito", (0.042, 0.046, 0.052, 1.0), 0.06, 0.32),
            ("M2_Goma_Negra_Mate", (0.028, 0.030, 0.033, 1.0), 0.0, 0.64),
        ):
            bs_c = _get_bsdf(bpy.data.materials.get(mn))
            if bs_c is not None:
                _set_sock(bs_c, ("Base Color",), bc_val, unlink=True)
                _set_sock(bs_c, ("Metallic",), met, unlink=True)
                _set_sock(bs_c, ("Roughness",), rval, unlink=True)

        # Compositor L5 limpio (sin doble Mist azul-gris legado)
        try:
            scene.use_nodes = True
            cnt = scene.node_tree
            cnt.nodes.clear()
            rl = cnt.nodes.new("CompositorNodeRLayers")
            rl.layer = target_vl.name
            mr_dist = cnt.nodes.new("CompositorNodeMapRange")
            mr_dist.use_clamp = True
            mr_dist.inputs["To Max"].default_value = 0.10
            cnt.links.new(rl.outputs["Mist"], mr_dist.inputs["Value"])
            sky_cut = cnt.nodes.new("CompositorNodeMapRange")
            sky_cut.use_clamp = True
            sky_cut.inputs["From Min"].default_value = 0.90
            sky_cut.inputs["From Max"].default_value = 0.998
            sky_cut.inputs["To Min"].default_value = 1.0
            sky_cut.inputs["To Max"].default_value = 0.0
            cnt.links.new(rl.outputs["Mist"], sky_cut.inputs["Value"])
            mul_m = cnt.nodes.new("CompositorNodeMath")
            mul_m.operation = "MULTIPLY"
            mul_m.use_clamp = True
            cnt.links.new(mr_dist.outputs["Value"], mul_m.inputs[0])
            cnt.links.new(sky_cut.outputs["Value"], mul_m.inputs[1])
            mx_m = cnt.nodes.new("ShaderNodeMix") if bpy.app.version >= (4, 0, 0) else cnt.nodes.new("CompositorNodeMixRGB")
            if bpy.app.version >= (4, 0, 0):
                mx_m.data_type = "RGBA"
                mx_m.blend_type = "MIX"
                mx_m.inputs[7].default_value = (1.0, 0.87, 0.70, 1.0)
                cnt.links.new(mul_m.outputs["Value"], mx_m.inputs[0])
                cnt.links.new(rl.outputs["Image"], mx_m.inputs[6])
                m_out = mx_m.outputs[2]
            else:
                mx_m.blend_type = "MIX"
                mx_m.inputs[2].default_value = (1.0, 0.87, 0.70, 1.0)
                cnt.links.new(mul_m.outputs["Value"], mx_m.inputs[0])
                cnt.links.new(rl.outputs["Image"], mx_m.inputs[1])
                m_out = mx_m.outputs[0]
            cb = cnt.nodes.new("CompositorNodeColorBalance")
            cb.correction_method = "LIFT_GAMMA_GAIN"
            cb.lift = (0.992, 0.996, 1.004)
            cb.gamma = (1.008, 1.002, 0.992)
            cb.gain = (1.032, 1.008, 0.972)
            cnt.links.new(m_out, cb.inputs["Image"])
            comp = cnt.nodes.new("CompositorNodeComposite")
            cnt.links.new(cb.outputs["Image"], comp.inputs["Image"])
        except Exception as exc:
            print(f"[SB_L4_BL] WARN compositor L5 v6_7: {exc}", flush=True)
        print("[SB_L4_BL] V6_7_L5_LOOKDEV aplicado en memoria (Nishita sunset + portals + glass + sill cap).", flush=True)

    # Catalogo exacto de las 44 tomas 3D (1.5 -> 7.5, alineado 1:1 con build_storyboard_html.py)
    catalog: dict[str, dict[str, Any]] = {
        # --- ZONA 1: EXTERIOR DAY (8 shots, 0% mar) ---
        "v1_5": {
            "zone": "exterior_day", "loc": bw(15.0, -45.0, 620.0), "tgt": bw(15.0, 30.0, 0.0),
            "lens": 28.0, "fstop": 8.0, "exp": -0.22, "golden": False, "tlights": [],
        },
        "v2_1": {
            "zone": "exterior_day", "loc": bw(-88.0, -24.0, 30.0), "tgt": bw(-4.0, 8.0, 5.0),
            "lens": 28.0, "fstop": 7.1, "exp": -0.22, "golden": False, "tlights": [],
        },
        "v2_2": {
            "zone": "exterior_day", "loc": bw(-44.0, -78.0, 28.0), "tgt": bw(4.0, 8.0, 5.0),
            "lens": 28.0, "fstop": 7.1, "exp": -0.22, "golden": False, "tlights": [],
        },
        "v2_3": {
            "zone": "exterior_day", "loc": bw(58.0, -44.0, 26.0), "tgt": bw(0.0, 8.0, 5.5),
            "lens": 28.0, "fstop": 7.1, "exp": -0.22, "golden": False, "tlights": [],
        },
        "v2_4": {
            "zone": "exterior_day", "loc": bw(90.0, -10.0, 28.0), "tgt": bw(-8.0, 12.0, 5.0),
            "lens": 26.0, "fstop": 7.1, "exp": -0.22, "golden": False, "tlights": [],
        },
        "v2_5": {
            "zone": "exterior_day", "loc": bw(4.5, -16.5, 2.3), "tgt": bw(-1.8, -1.0, 2.6),
            "lens": 20.0, "fstop": 5.6, "exp": -0.22, "golden": False, "tlights": [],
        },
        "v4_2": {
            "zone": "exterior_day", "loc": bw(-5.5, 68.0, 13.0), "tgt": bw(-3.0, 28.0, 8.6),
            "lens": 28.0, "fstop": 7.1, "exp": -0.22, "golden": False, "tlights": [],
        },
        "v4_3": {
            "zone": "exterior_day", "loc": bw(-22.0, 74.0, 22.0), "tgt": bw(16.0, 18.0, 4.5),
            "lens": 24.0, "fstop": 7.1, "exp": -0.22, "golden": False, "tlights": [],
        },

        # --- ZONA 2: STAIRCASE FPV (5 shots: v2_6..v2_8 + dron v5_8..v5_9) ---
        "v2_6": {
            "zone": "staircase_fpv", "loc": bw(-2.05, 1.35, 1.55), "tgt": bw(-3.15, -3.40, 2.85),
            "lens": 18.0, "fstop": 4.0, "exp": 0.10, "golden": False, "tlights": [],
        },
        "v2_7": {
            "zone": "staircase_fpv", "loc": bw(-4.74, -2.05, 3.88), "tgt": bw(-4.74, 4.48, 5.75),
            "lens": 20.0, "fstop": 4.0, "exp": 0.10, "golden": False, "tlights": [],
        },
        "v2_8": {
            "zone": "staircase_fpv", "loc": bw(-4.30, 1.85, 5.75), "tgt": bw(-0.28, 2.65, 5.65),
            "lens": 20.0, "fstop": 4.0, "exp": 0.12, "golden": False, "tlights": [],
        },
        "v5_8": {
            "zone": "staircase_fpv", "loc": bw(2.80, 0.40, 1.72), "tgt": bw(-1.45, 1.55, 1.75),
            "lens": 19.0, "fstop": 4.0, "exp": 0.22, "golden": False, "tlights": [],
        },
        "v5_9": {
            "zone": "staircase_fpv", "loc": bw(-4.74, 1.20, 5.40), "tgt": bw(-4.85, 8.75, 5.90),
            "lens": 18.0, "fstop": 4.0, "exp": 0.08, "golden": False, "tlights": [],
        },

        # --- ZONA 3: PLANTA ALTA (8 shots: v3_1..v3_6 + dron v5_10..v5_11) ---
        "v3_1": {
            "zone": "planta_alta", "loc": bw(-7.20, 3.62, 6.00), "tgt": bw(-27.70, 3.62, 5.70),
            "lens": 22.0, "fstop": 4.0, "exp": 0.15, "golden": False, "tlights": [],
        },
        "v3_2": {
            "zone": "planta_alta", "loc": bw(-15.42, 1.72, 6.12), "tgt": bw(-20.90, -0.55, 5.55),
            "lens": 17.5, "fstop": 4.0, "exp": 0.15, "golden": False, "p4_sunbeams": True, "tlights": [],
        },
        "v3_3": {
            "zone": "planta_alta", "loc": bw(-12.15, -0.68, 6.05), "tgt": bw(-6.50, 0.55, 5.45),
            "lens": 17.5, "fstop": 4.0, "exp": 0.15, "golden": False, "tlights": [],
        },
        "v3_4": {
            "zone": "planta_alta", "loc": bw(-1.60, 7.00, 6.08), "tgt": bw(4.30, 7.00, 5.65),
            "lens": 21.0, "fstop": 4.0, "exp": 0.15, "golden": False, "tlights": [],
        },
        "v3_5": {
            "zone": "planta_alta", "loc": bw(-3.75, 31.18, 6.25), "tgt": bw(-1.60, 27.55, 5.55),
            "lens": 18.0, "fstop": 4.0, "exp": 0.15, "golden": False, "tlights": [],
        },
        "v3_6": {
            "zone": "planta_alta", "loc": bw(-12.85, 26.10, 6.12), "tgt": bw(-8.40, 30.20, 5.85),
            "lens": 18.0, "fstop": 4.0, "exp": 0.15, "golden": False, "tlights": [],
        },
        "v5_10": {
            "zone": "planta_alta", "loc": bw(-4.98, 15.50, 5.95), "tgt": bw(-4.98, 23.90, 5.88),
            "lens": 20.0, "fstop": 4.0, "exp": 0.12, "golden": False, "tlights": [],
        },
        "v5_11": {
            "zone": "planta_alta", "loc": bw(-1.85, 24.95, 6.85), "tgt": bw(-0.75, 24.65, 7.15),
            "lens": 17.0, "fstop": 4.0, "exp": 0.12, "golden": False, "tlights": [],
        },

        # --- ZONA 4: PLANTA BAJA ALA ESTE 02B (9 shots: v3_7, v4_1, v5_1..v5_4 + dron v5_5..v5_7) ---
        "v3_7": {
            "zone": "pb_02b", "loc": bw(7.80, 1.15, 1.60), "tgt": bw(6.45, 7.60, 1.42),
            "lens": 20.0, "fstop": 3.8, "exp": -0.15, "golden": False,
            "tlights": [
                {"loc": bw(6.8, 2.8, 2.65), "e": 80.0, "c": (1.0, 0.97, 0.92)},
                {"loc": bw(6.2, 6.8, 2.65), "e": 65.0, "c": (1.0, 0.97, 0.92)},
            ],
        },
        "v4_1": {
            "zone": "pb_02b", "loc": bw(9.95, 15.95, 1.62), "tgt": bw(24.50, 15.95, 1.50),
            "lens": 22.0, "fstop": 3.8, "exp": -0.15, "golden": False,
            "tlights": [
                {"loc": bw(12.0, 16.0, 2.75), "e": 65.0, "c": (1.0, 0.97, 0.92)},
                {"loc": bw(21.0, 16.0, 2.75), "e": 75.0, "c": (1.0, 0.97, 0.92)},
            ],
        },
        "v5_1": {
            "zone": "pb_02b", "loc": bw(13.80, 16.30, 1.62), "tgt": bw(26.50, 16.30, 1.50),
            "lens": 22.0, "fstop": 3.8, "exp": -0.10, "golden": False,
            "tlights": [
                {"loc": bw(15.5, 16.3, 2.75), "e": 65.0, "c": (0.97, 0.98, 1.0)},
                {"loc": bw(22.5, 16.3, 2.75), "e": 70.0, "c": (0.97, 0.98, 1.0)},
            ],
        },
        "v5_2": {
            "zone": "pb_02b", "loc": bw(26.15, 26.25, 1.68), "tgt": bw(29.55, 22.15, 1.12),
            "lens": 17.5, "fstop": 3.8, "exp": 0.0, "golden": False,
            "tlights": [{"loc": bw(27.94, 24.00, 2.70), "e": 80.0, "c": (0.96, 0.98, 1.0)}],
        },
        "v5_3": {
            "zone": "pb_02b", "loc": bw(16.25, 5.80, 1.66), "tgt": bw(17.00, 1.50, 1.05),
            "lens": 16.5, "fstop": 3.8, "exp": 0.0, "golden": False,
            "tlights": [{"loc": bw(16.44, 3.69, 2.70), "e": 75.0, "c": (0.96, 0.98, 1.0)}],
        },
        "v5_4": {
            "zone": "pb_02b", "loc": bw(26.95, 18.35, 1.48), "tgt": bw(29.15, 19.85, 1.12),
            "lens": 18.0, "fstop": 3.8, "exp": 0.0, "golden": False,
            "tlights": [{"loc": bw(27.94, 19.44, 2.70), "e": 85.0, "c": (1.0, 0.98, 0.94)}],
        },
        "v5_5": {
            "zone": "pb_02b", "loc": bw(25.20, 17.15, 1.62), "tgt": bw(17.50, 16.05, 1.55),
            "lens": 18.0, "fstop": 3.8, "exp": -0.08, "golden": False,
            "tlights": [{"loc": bw(23.0, 16.1, 2.72), "e": 65.0, "c": (1.0, 0.97, 0.92)}],
        },
        "v5_6": {
            "zone": "pb_02b", "loc": bw(13.80, 16.15, 1.62), "tgt": bw(7.20, 15.85, 1.52),
            "lens": 20.0, "fstop": 3.8, "exp": -0.08, "golden": False,
            "tlights": [{"loc": bw(11.5, 15.9, 2.72), "e": 65.0, "c": (1.0, 0.97, 0.92)}],
        },
        "v5_7": {
            "zone": "pb_02b_extview", "loc": bw(8.10, 6.50, 1.62), "tgt": bw(8.22, -0.10, 1.58),
            "lens": 19.0, "fstop": 3.8, "exp": -0.10, "golden": False,
            "tlights": [{"loc": bw(7.6, 4.5, 2.70), "e": 70.0, "c": (1.0, 0.97, 0.92)}],
        },

        # --- ZONA 5: SIMULADOR APP PISO 2 M5 (4 shots: dron v5_12, umbral v5_13, v6_1, v6_2) ---
        "v5_12": {
            "zone": "app_m5", "loc": bw(-1.35, 26.15, 9.36), "tgt": bw(-1.60, 29.80, 9.20),
            "lens": 17.5, "fstop": 3.8, "exp": 0.10, "golden": False, "dim_m5_cool": True,
            "hide_subs": ["IUAC_LD2_Vol_APP", "Int6_Esc_Muro_N_O"],
            "tlights": [
                {"loc": bw(-1.30, 26.20, 10.15), "e": 55.0, "c": (1.0, 0.98, 0.96)},
                {"loc": bw(-2.85, 30.60, 10.40), "e": 75.0, "c": (0.22, 0.65, 1.0)},
            ],
        },
        "v5_13": {
            "zone": "app_m5", "loc": bw(-1.60, 26.72, 9.38), "tgt": bw(-1.60, 31.80, 9.15),
            "lens": 18.0, "fstop": 3.8, "exp": 0.08, "golden": False, "dim_m5_cool": True,
            "hide_subs": ["IUAC_LD2_Vol_APP", "Int6_Esc_Muro_N_O"],
            "tlights": [
                {"loc": bw(-1.60, 26.85, 10.20), "e": 65.0, "c": (1.0, 0.98, 0.96)},
                {"loc": bw(-2.85, 30.60, 10.40), "e": 80.0, "c": (0.22, 0.65, 1.0)},
            ],
        },
        "v6_1": {
            "zone": "app_m5", "loc": bw(-0.90, 27.95, 9.65), "tgt": bw(-3.80, 32.00, 9.10),
            "lens": 19.0, "fstop": 3.8, "exp": 0.05, "golden": False, "dim_m5_cool": True,
            "close_hinges": ["Hinge_M5_PuertaD6"],
            "cam_existing": "CAM_M5_QA_01_General_Puerta_SE",
            "tlights": [{"loc": bw(-3.10, 30.50, 10.40), "e": 32.0, "c": (0.30, 0.68, 1.0)}],
        },
        "v6_2": {
            "zone": "app_m5", "loc": bw(-2.90, 30.85, 9.32), "tgt": bw(-2.95, 32.30, 9.12),
            "lens": 34.0, "fstop": 2.4, "exp": 0.05, "golden": False, "dim_m5_cool": True,
            "cam_existing": "CAM_M5_QA_03_PrimerPlano_Radar_VCCS",
            "tlights": [{"loc": bw(-2.95, 31.30, 9.95), "e": 14.0, "c": (0.35, 0.72, 1.0)}],
        },

        # --- ZONA 6: TRANSICION TORRE TWR (2 shots: persianas bajando + proyectores Epson activos) ---
        "v6_3": {
            "zone": "twr_transition", "loc": bw(-1.97, 28.75, 14.79), "tgt": bw(-3.40, 32.10, 14.95),
            "lens": 17.0, "fstop": 4.0, "exp": 0.12, "golden": False,
            "close_hinges": ["Hinge_TWR_Puerta"],
            "twr_transition_mode": "blinds_half", "tlights": [],
        },
        "v6_4": {
            "zone": "twr_transition", "loc": bw(-2.60, 28.69, 14.79), "tgt": bw(-3.05, 32.10, 14.85),
            "lens": 17.0, "fstop": 4.0, "exp": 0.12, "golden": False,
            "close_hinges": ["Hinge_TWR_Puerta"],
            "twr_transition_mode": "projectors_active", "tlights": [],
        },

        # --- ZONA 7: TORRE TWR PISO 3 SIMULADOR 360 (2 shots: v6_5 arc + v6_6 general) ---
        "v6_5": {
            "zone": "twr_sim", "loc": bw(-1.65, 29.05, 14.85), "tgt": bw(-3.60, 32.10, 14.55),
            "lens": 18.0, "fstop": 4.0, "exp": 0.12, "golden": False,
            "close_hinges": ["Hinge_TWR_Puerta"],
            "cam_existing": "CAM_M2_QA_08_Sim_Diagonal_Inmersion", "tlights": [],
        },
        "v6_6": {
            "zone": "twr_sim", "loc": bw(-4.55, 28.75, 15.10), "tgt": bw(-2.40, 32.00, 14.45),
            "lens": 17.0, "fstop": 4.0, "exp": 0.12, "golden": False,
            "close_hinges": ["Hinge_TWR_Puerta"],
            "cam_existing": "CAM_M2_QA_07_Sim_Evaluadores_270", "tlights": [],
        },

        # --- ZONA 8: TORRE TWR PISO 3 REAL -> BALCONCILLO ATARDECER DORADO (1 shot: v6_7 L5) ---
        "v6_7": {
            "zone": "twr_real_golden", "loc": bw(-1.85, 29.20, 14.82), "tgt": bw(-6.20, 29.05, 14.35),
            "lens": 22.0, "fstop": 4.5, "exp": 0.15, "golden": False, "v6_7_l5": True,
            "hide_subs": ["M2_Sim_Blackout_", "IUAC_LD2_Vol_", "IUAC_LD2_CloudGobo"],
            "tlights": [],
        },

        # --- ZONA 9: EXTERIORES ATARDECER DORADO (5 shots, 0% mar) ---
        "v7_1": {
            "zone": "exterior_golden", "loc": bw(-12.5, 36.5, 16.0), "tgt": bw(-1.5, 28.0, 14.2),
            "lens": 24.0, "fstop": 5.6, "exp": -0.10, "golden": True, "golden_rot": 110.0, "tlights": [],
        },
        "v7_2": {
            "zone": "exterior_golden", "loc": Vector((-95.0, 48.0, 44.0)), "tgt": Vector((75.0, -25.0, 6.0)),
            "lens": 26.0, "fstop": 7.1, "exp": -0.18, "golden": True, "golden_rot": 120.0, "tlights": [],
        },
        "v7_3": {
            "zone": "exterior_golden", "loc": Vector((-160.0, 65.0, 72.0)), "tgt": Vector((240.0, -85.0, 46.0)),
            "lens": 24.0, "fstop": 7.1, "exp": -0.15, "golden": True, "golden_rot": 125.0, "tlights": [],
        },
        "v7_4": {
            "zone": "exterior_golden", "loc": Vector((-190.0, 75.0, 82.0)), "tgt": Vector((260.0, -95.0, 195.0)),
            "lens": 24.0, "fstop": 8.0, "exp": -0.10, "golden": True, "golden_rot": 120.0, "tlights": [],
        },
        "v7_5": {
            "zone": "exterior_golden", "loc": Vector((-210.0, 82.0, 110.0)), "tgt": Vector((260.0, -95.0, 265.0)),
            "lens": 24.0, "fstop": 8.0, "exp": -0.10, "golden": True, "golden_rot": 120.0, "tlights": [],
        },
    }

    target_vl = set_zone(scene, zone_name, snap_ex, snap_hr)
    act_objs, act_lights = _collect_vl_active_objs(target_vl)
    print(f"[SB_L4_BL] ZONE={zone_name} VL={target_vl.name} active_objs={len(act_objs)} active_lights={len(act_lights)}", flush=True)

    if args.prune_excluded and not raycast_only:
        prune_excluded_in_memory(scene, target_vl)

    def _load_sb_mod(mod_name: str, rel_subpath: str):
        for root_cand in cand_roots:
            mp = root_cand / rel_subpath
            if mp.is_file():
                try:
                    spec_m = importlib.util.spec_from_file_location(mod_name, str(mp))
                    if spec_m and spec_m.loader:
                        m = importlib.util.module_from_spec(spec_m)
                        sys.modules[mod_name] = m
                        spec_m.loader.exec_module(m)
                        return m
                except Exception as exc:
                    print(f"[SB_L4_BL] WARN no se pudo cargar {mp}: {exc}", flush=True)
        return None

    fc_mod = _load_sb_mod("iuac_core_fc_sb", "scripts/iuac_core/frustum_culling.py")
    ts_mod = _load_sb_mod("iuac_core_ts_sb", "scripts/iuac_core/texture_swap_4k.py")
    hk_mod = _load_sb_mod("iuac_core_hk_sb", "scripts/iuac_core/lookdev_b45_hook.py")
    rp_mod = _load_sb_mod("iuac_core_rp_sb", "scripts/iuac_core/render_profile.py")

    def _count_missing_active() -> int:
        miss = 0
        for im in bpy.data.images:
            if im.name in ("Render Result", "Viewer Node") or getattr(im, "type", "") == "RENDER_RESULT":
                continue
            if getattr(im, "packed_file", None) is None and getattr(im, "source", "") == "FILE":
                ap = Path(bpy.path.abspath(im.filepath))
                if not ap.is_file() or ap.stat().st_size == 0:
                    miss += 1
        return miss

    in_frustum_imgs_sb: set[str] | None = None
    swapped_4k_count = 0
    if not raycast_only and getattr(args, "frustum_cull", False) and fc_mod is not None:
        zone_cams = []
        for sid_c in selected:
            sp_c = catalog.get(sid_c)
            if not sp_c:
                continue
            ce = bpy.data.objects.get(sp_c["cam_existing"]) if sp_c.get("cam_existing") else None
            if ce is None or ce.type != "CAMERA":
                ce = make_cam(scene, f"_SB_L4_CAM_{sid_c}", sp_c["loc"], sp_c["tgt"], sp_c["lens"], sp_c["fstop"])
            if ce not in zone_cams:
                zone_cams.append(ce)
        if zone_cams:
            # Critico: actualizar view_layer ANTES de frustum culling para evitar matrix_world=Identity
            bpy.context.view_layer.update()
            fc_res = fc_mod.apply_safe_frustum_culling(bpy, scene, cameras=zone_cams, margin=float(getattr(args, "frustum_margin", 0.30)))
            in_frustum_imgs_sb = set(fc_res.get("in_frustum_images", []))
            print(f"[SB_L4_BL] FRUSTUM_CULL: in={fc_res['in_frustum_count']} keep={fc_res['reflection_shadow_keep_count']} pruned={fc_res['safe_pruned_count']}", flush=True)

    if not raycast_only and getattr(args, "tex4k_dir", "") and ts_mod is not None and Path(args.tex4k_dir).is_dir():
        sw = ts_mod.apply_hero_4k_swap(
            bpy,
            tex4k_dir=Path(args.tex4k_dir),
            max_extra_vram_mb=float(getattr(args, "max_4k_vram_mb", 2800.0)),
            zone=zone_name,
            in_frustum_images=in_frustum_imgs_sb,
        )
        swapped_4k_count = int(sw.get("swapped_count", 0))
        print(f"[SB_L4_BL] SWAP_4K: swapped={swapped_4k_count} +vram={sw['est_added_vram_mb']}MB", flush=True)

    if not raycast_only and getattr(args, "enable_b45_lookdev", False) and hk_mod is not None:
        hk_res = hk_mod.apply_b45_lookdev_hook(bpy, scene, sky_mode=str(getattr(args, "sky_mode", "auto")))
        print(f"[SB_L4_BL] B45_HOOK: {json.dumps(hk_res)}", flush=True)

    missing_active_count = 0 if raycast_only else _count_missing_active()

    # Reemplazo in-memory de pantallas M5 con displays ATC realistas (NUNCA guarda el .blend)
    if zone_name == "app_m5" and getattr(args, "m5_screens_dir", ""):
        scr_dir = Path(args.m5_screens_dir)
        scr_map = {
            "M5_Scr_PPI_APP1": ("m5_radar_ppi_app1.png", 1.75),
            "M5_Scr_PPI_APP2": ("m5_radar_ppi_app2.png", 1.75),
            "M5_Scr_PPI_APP3": ("m5_radar_ppi_app3.png", 1.75),
            "M5_Scr_EFS": ("m5_upper_efs_fichas.png", 1.55),
            "M5_Scr_METAR_TAF": ("m5_upper_metar_taf_svbc.png", 1.55),
            "M5_Scr_STAR_IAC": ("m5_upper_star_iac_chart.png", 1.55),
            "M5_Scr_VCCS": ("m5_vccs_touch_panel.png", 1.65),
            "M5_Scr_Wall_TMA_70": ("m5_wall_tma_barcelona_70in.png", 1.70),
            "M5_Scr_Inst_Left": ("m5_instructor_sim_left.png", 1.60),
            "M5_Scr_Inst_Right": ("m5_instructor_sim_right.png", 1.60),
        }
        swapped = 0
        for mname, (fname, em_str) in scr_map.items():
            mat = bpy.data.materials.get(mname)
            fp = scr_dir / fname
            if mat is None or not mat.use_nodes or mat.node_tree is None or not fp.is_file():
                continue
            img_new = bpy.data.images.load(str(fp), check_existing=False)
            try:
                img_new.colorspace_settings.name = "sRGB"
            except Exception:
                pass
            for nd in mat.node_tree.nodes:
                if nd.type == "TEX_IMAGE":
                    nd.image = img_new
                    swapped += 1
                elif nd.type == "EMISSION":
                    nd.inputs["Strength"].default_value = em_str
                elif nd.type == "BSDF_PRINCIPLED":
                    es = nd.inputs.get("Emission Strength")
                    if es is not None and not es.is_linked:
                        es.default_value = em_str
        print(f"[SB_L4_BL] M5_SCREENS_SWAPPED={swapped} from {scr_dir}", flush=True)

    def _set_double_door_open(prefix: str, open_deg: float = 68.0) -> list[tuple[Any, Any]]:
        """Abre ambas hojas de una puerta doble pivotando sobre sus bisagras hacia el pasillo (+Y local)."""
        saved_xforms: list[tuple[Any, Any]] = []
        hoja_l = bpy.data.objects.get(f"{prefix}_Hoja_L")
        hoja_r = bpy.data.objects.get(f"{prefix}_Hoja_R")
        tir_1 = bpy.data.objects.get(f"{prefix}_Tirador_1")
        tir_2 = bpy.data.objects.get(f"{prefix}_Tirador_2")
        if hoja_l is None or hoja_r is None:
            return saved_xforms
        target_vl.update()

        def _local_pts(ob):
            return [R_inv @ (ob.matrix_world @ Vector(c)) for c in ob.bound_box]

        pts_l = _local_pts(hoja_l)
        pts_r = _local_pts(hoja_r)
        # Bisagra izquierda = min X de Hoja_L; bisagra derecha = max X de Hoja_R; centro Y de cada hoja
        piv_l_local = Vector((min(p.x for p in pts_l), 0.5 * (min(p.y for p in pts_l) + max(p.y for p in pts_l)), 0.0))
        piv_r_local = Vector((max(p.x for p in pts_r), 0.5 * (min(p.y for p in pts_r) + max(p.y for p in pts_r)), 0.0))
        ang = math.radians(float(open_deg))
        # Hoja_L gira +ang (hacia +Y local, dentro del corredor Int5A); Hoja_R gira -ang
        pairs = [((hoja_l, tir_1), piv_l_local, ang), ((hoja_r, tir_2), piv_r_local, -ang)]
        for objs, piv_loc, theta in pairs:
            piv_w = R @ piv_loc
            z_axis_w = (R.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
            rot_w = Matrix.Translation(piv_w) @ Matrix.Rotation(theta, 4, z_axis_w) @ Matrix.Translation(-piv_w)
            for ob in objs:
                if ob is None:
                    continue
                saved_xforms.append((ob, ob.matrix_world.copy()))
                ob.matrix_world = rot_w @ ob.matrix_world
        target_vl.update()
        return saved_xforms

    def _restore_xforms(saved_xforms: list[tuple[Any, Any]]) -> None:
        for ob, mw in saved_xforms:
            try:
                ob.matrix_world = mw
            except Exception:
                pass
        if saved_xforms:
            target_vl.update()

    def _close_hinges_temp(hinge_names: list[str]) -> list[tuple[Any, float]]:
        saved_rot: list[tuple[Any, float]] = []
        for hn in hinge_names:
            h = bpy.data.objects.get(hn)
            if h is None:
                continue
            prev_z = float(h.rotation_euler.z)
            closed_deg = float(h.get("door_closed_rot_z_deg", 0.0))
            saved_rot.append((h, prev_z))
            h.rotation_euler.z = math.radians(closed_deg)
        if saved_rot:
            target_vl.update()
        return saved_rot

    def _restore_hinge_rots(saved_rot: list[tuple[Any, float]]) -> None:
        for h, prev_z in saved_rot:
            try:
                h.rotation_euler.z = prev_z
            except Exception:
                pass
        if saved_rot:
            target_vl.update()

    m5_light_backups = []

    def set_m5_cool(active: bool):
        nonlocal m5_light_backups
        if active and not m5_light_backups:
            for lo in bpy.data.objects:
                if lo.type == "LIGHT" and ("m5_" in lo.name.lower() or "app_" in lo.name.lower()):
                    m5_light_backups.append((lo, float(lo.data.energy), tuple(lo.data.color)))
                    lo.data.energy = float(lo.data.energy) * 0.25
                    lo.data.color = (0.35, 0.70, 1.0)
        elif not active and m5_light_backups:
            for lo, oe, oc in m5_light_backups:
                try:
                    lo.data.energy = oe
                    lo.data.color = oc
                except Exception:
                    pass
            m5_light_backups = []

    t_wall0 = time.time()
    results = []
    out_suffix = str(getattr(args, "output_suffix", "") or "")
    q_tier = str(getattr(args, "quality_tier", "auto") or "auto").strip().lower()
    if not out_suffix and q_tier == "storyboard_2_0":
        out_suffix = "_raw"
    cli_thr_arg = float(getattr(args, "adaptive_threshold", 0.0) or 0.0)
    cli_min_arg = int(getattr(args, "adaptive_min_samples", 0) or 0)

    for sid in selected:
        if sid not in catalog:
            print(f"[SB_L4_BL] WARN shot desconocido: {sid}", flush=True)
            continue
        out_p = out_dir / f"{sid}{out_suffix}.png"
        if not raycast_only and args.skip_existing and out_p.is_file() and out_p.stat().st_size > 50_000:
            print(f"[SB_L4_BL] SKIP {sid} (ya existe)", flush=True)
            results.append({"id": sid, "zone": zone_name, "file": out_p.name, "skipped": True, "status": "OK"})
            continue

        spec = catalog[sid]
        q_info = _resolve_shot_quality(sid, q_tier, spp if q_tier == "auto" else (int(args.spp_override) if int(getattr(args, "spp_override", 0) or 0) > 0 else 0), cli_thr_arg, cli_min_arg, rp_mod=rp_mod)
        if not raycast_only:
            scene.cycles.samples = int(q_info["samples"])
            scene.cycles.adaptive_threshold = float(q_info["adaptive_threshold"])
            if hasattr(scene.cycles, "adaptive_min_samples"):
                scene.cycles.adaptive_min_samples = min(int(q_info["samples"]), int(q_info["adaptive_min_samples"]))

        twr_tr_info = _apply_twr_transition_mode(spec.get("twr_transition_mode"))
        if spec.get("v6_7_l5"):
            _apply_v6_7_l5_lookdev()
        else:
            apply_golden_world(scene, ws, bool(spec.get("golden")), target_vl, rot_z_deg=float(spec.get("golden_rot", 120.0)))
        set_m5_cool(bool(spec.get("dim_m5_cool", False)))
        p4_saved = apply_p4_sunbeams(scene, ws, bool(spec.get("p4_sunbeams")), R.to_3x3())

        hidden_prev = []
        hide_subs = spec.get("hide_subs", [])
        if hide_subs:
            for o in bpy.data.objects:
                if any(sub.lower() in o.name.lower() for sub in hide_subs):
                    hidden_prev.append((o, bool(o.hide_viewport), bool(o.hide_render)))
                    o.hide_viewport = True
                    o.hide_render = True
        opened_door_xforms = _set_double_door_open(spec["open_double_door"], 68.0) if spec.get("open_double_door") else []
        closed_hinge_rots = _close_hinges_temp(list(spec.get("close_hinges", [])))

        tmp_lights = [] if raycast_only else [
            add_temp_light(scene, f"_tmp_sb_{sid}_{i}", tl["loc"], energy=tl["e"], color=tl["c"])
            for i, tl in enumerate(spec.get("tlights", []))
        ]

        cam_used = None
        if spec.get("cam_existing"):
            cand = bpy.data.objects.get(spec["cam_existing"])
            if cand and cand.type == "CAMERA":
                if cand.name not in scene.objects:
                    try:
                        scene.collection.objects.link(cand)
                    except Exception:
                        pass
                cam_used = cand
        if cam_used is None:
            cam_used = make_cam(scene, f"_SB_L4_CAM_{sid}", spec["loc"], spec["tgt"], spec["lens"], spec["fstop"])
        elif cam_used.data.type == "PERSP":
            cam_used.data.dof.use_dof = True
            cam_used.data.dof.aperture_blades = 9
            cam_used.data.dof.aperture_fstop = float(spec["fstop"])
            cam_used.data.dof.focus_distance = max(1.0, (Vector(spec["tgt"]) - cam_used.matrix_world.translation).length)

        scene.camera = cam_used
        bpy.context.view_layer.update()
        cam_loc = cam_used.matrix_world.translation
        cam_fwd = (cam_used.matrix_world.to_3x3() @ Vector((0, 0, -1))).normalized()
        clear, hit_name, hit_dist = check_ray_clear(scene, cam_loc, cam_loc + cam_fwd * 4.0, max_block_dist=0.55)

        if raycast_only:
            row_rc = {
                "id": sid,
                "zone": spec["zone"],
                "file": out_p.name,
                "camera": cam_used.name,
                "loc_w": [round(float(v), 2) for v in cam_loc],
                "fwd_w": [round(float(v), 3) for v in cam_fwd],
                "lens": round(float(cam_used.data.lens), 1),
                "preset": q_info["preset"],
                "samples": int(q_info["samples"]),
                "adaptive_threshold": float(q_info["adaptive_threshold"]),
                "adaptive_min_samples": int(q_info["adaptive_min_samples"]),
                "ray_clear": clear,
                "ray_hit": hit_name,
                "ray_dist_m": hit_dist,
                "twr_transition": twr_tr_info,
                "status": "RAY_OK" if clear else "RAY_BLOCKED",
            }
            results.append(row_rc)
            print(
                f"[SB_RAYCAST] {sid} ({spec['zone']}) clear={clear} hit={hit_name}@{hit_dist}m "
                f"preset={q_info['preset']} ({q_info['samples']}spp) {twr_tr_info or ''}",
                flush=True,
            )
            apply_p4_sunbeams(scene, ws, False, R.to_3x3(), p4_saved)
            set_m5_cool(False)
            _restore_hinge_rots(closed_hinge_rots)
            _restore_xforms(opened_door_xforms)
            for o, prev_hv, prev_hr in hidden_prev:
                try:
                    o.hide_viewport = prev_hv
                    o.hide_render = prev_hr
                except Exception:
                    pass
            continue

        old_exp = scene.view_settings.exposure
        scene.view_settings.exposure = float(spec["exp"])
        scene.render.filepath = str(out_p)
        t0 = time.time()
        try:
            bpy.ops.render.render(write_still=True)
            dt = round(time.time() - t0, 2)
            qa_basic = verify_png(out_p)
            vp_full: dict[str, Any] = {}
            if rp_mod is not None and hasattr(rp_mod, "verify_rendered_png"):
                try:
                    vp_full = rp_mod.verify_rendered_png(out_p)
                except Exception:
                    vp_full = {}
            rss, hwm = mem_mb()
            vram = _get_vram_used_mb()
            sz_kb = round(out_p.stat().st_size / 1024.0, 1) if out_p.is_file() else 0.0
            status = "OK"
            if qa_basic["max_luma"] < 0.02 or (vp_full and "ERR_BLACK_FRAME" in str(vp_full.get("error_code", ""))):
                status = "BLACK_FRAME_ALERT"
            elif qa_basic["magenta_pct"] > 0.1 or float(vp_full.get("magenta_pct", 0.0)) > 0.1:
                status = "MAGENTA_TEXTURE_ALERT"
            row = {
                "id": sid,
                "zone": spec["zone"],
                "file": out_p.name,
                "camera": cam_used.name,
                "res": f"{res_x}x{res_y}",
                "quality_tier": q_info["quality_tier"],
                "preset": q_info["preset"],
                "blender_version": bpy.app.version_string,
                "view_transform": str(scene.view_settings.view_transform),
                "look": str(scene.view_settings.look),
                "gamma": float(scene.view_settings.gamma),
                "denoiser": str(scene.cycles.denoiser),
                "samples": int(scene.cycles.samples),
                "adaptive_threshold": round(float(scene.cycles.adaptive_threshold), 4),
                "adaptive_min_samples": int(getattr(scene.cycles, "adaptive_min_samples", 0)),
                "tex_limit": str(getattr(scene.cycles, "texture_limit_render", tex_lim)),
                "tile_size": int(scene.cycles.tile_size),
                "missing_active_count": int(missing_active_count),
                "swapped_4k_count": int(swapped_4k_count),
                "loc_w": [round(float(v), 2) for v in cam_loc],
                "fwd_w": [round(float(v), 3) for v in cam_fwd],
                "lens": round(float(cam_used.data.lens), 1),
                "seconds": dt,
                "size_kb": sz_kb,
                "ram_rss_mb": rss,
                "ram_peak_mb": hwm,
                "vram_used_mb": vram,
                "vram_peak_mb": vram,
                "backend": backend,
                "backend_used": backend,
                "ray_clear": clear,
                "ray_hit": hit_name,
                "ray_dist_m": hit_dist,
                "ok": status == "OK" and bool(vp_full.get("ok", True)),
                "error_code": str(vp_full.get("error_code", "OK" if status == "OK" else status)),
                "status": status,
                "verify_png": vp_full or qa_basic,
                **qa_basic,
            }
            if vp_full:
                row["magenta_pct"] = float(vp_full.get("magenta_pct", qa_basic["magenta_pct"]))
                row["mean_luma_255"] = float(vp_full.get("mean_luma", 0.0))
                row["clip_white_pct"] = float(vp_full.get("clip_white_pct", 0.0))
                row["crush_black_pct"] = float(vp_full.get("crush_black_pct", 0.0))
            if twr_tr_info:
                row["twr_transition"] = twr_tr_info
            results.append(row)
            # Emitir shot_{sid}.json por toma (atomico)
            shot_json_p = out_dir / f"shot_{sid}.json"
            tmp_sj = shot_json_p.with_suffix(".json.tmp")
            tmp_sj.write_text(json.dumps({
                "blend": str(args.blend),
                "blender_version": bpy.app.version_string,
                "view_transform": str(scene.view_settings.view_transform),
                "look": str(scene.view_settings.look),
                "res": f"{res_x}x{res_y}",
                "tex_limit": tex_lim,
                "denoiser": str(scene.cycles.denoiser),
                "backend": backend,
                "shots": [row],
            }, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_sj, shot_json_p)
            print(
                f"[SB_L4_DONE] {sid} ({cam_used.name}) -> {dt:.1f}s | {sz_kb:.0f} KB | "
                f"{q_info['preset']} {row['samples']}spp thr={row['adaptive_threshold']} | "
                f"luma={qa_basic['mean_luma']}/{qa_basic['max_luma']} mag={row['magenta_pct']}% | "
                f"clear={clear} ({hit_name}@{hit_dist}m) | RAM={rss}/{hwm}MB VRAM={vram}MB | {status}",
                flush=True,
            )
        finally:
            scene.view_settings.exposure = old_exp
            apply_p4_sunbeams(scene, ws, False, R.to_3x3(), p4_saved)
            set_m5_cool(False)
            _restore_hinge_rots(closed_hinge_rots)
            _restore_xforms(opened_door_xforms)
            for o, prev_hv, prev_hr in hidden_prev:
                try:
                    o.hide_viewport = prev_hv
                    o.hide_render = prev_hr
                except Exception:
                    pass
            for lo in tmp_lights:
                ld = lo.data
                bpy.data.objects.remove(lo, do_unlink=True)
                bpy.data.lights.remove(ld)
            trim_ram()

    wall_min = round((time.time() - t_wall0) / 60.0, 2)
    report = {
        "blend": str(args.blend),
        "blender_version": bpy.app.version_string,
        "view_transform": str(scene.view_settings.view_transform),
        "look": str(scene.view_settings.look),
        "res": f"{res_x}x{res_y}",
        "spp": spp,
        "quality_tier": q_tier,
        "tex_limit": tex_lim,
        "denoiser": "OPENIMAGEDENOISE" if not raycast_only else "RAYCAST_ONLY",
        "backend": backend,
        "zone": zone_name,
        "wall_minutes": wall_min,
        "shots": results,
    }
    rp = out_dir / args.report_name
    rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[SB_L4_BL] Reporte guardado -> {rp} | wall={wall_min} min", flush=True)
    return 0


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    env_probe = os.environ.get("SB_PROBE", "").strip().lower() in ("1", "true", "yes")
    env_skip = os.environ.get("SB_SKIP_EXISTING", "").strip().lower() in ("1", "true", "yes")
    env_iso = os.environ.get("SB_ISOLATED", "").strip().lower() in ("1", "true", "yes")

    ap = argparse.ArgumentParser(description="Storyboard 2.0 T4 renderer (44 tomas 3D, AgX, 256/384/512 spp, CURRENT.json).")
    ap.add_argument("--blend", default=os.environ.get("SB_BLEND", "auto"), help="'auto' resuelve releases/CURRENT.json.")
    ap.add_argument("--shots", default=os.environ.get("SB_ONLY", ""))
    ap.add_argument("--zones", default=os.environ.get("SB_ZONES", ""))
    ap.add_argument("--probe", action="store_true", default=env_probe)
    ap.add_argument("--spp", type=int, default=int(os.environ.get("SB_SPP", "0")))
    ap.add_argument("--adaptive-threshold", type=float, default=float(os.environ.get("SB_ADAPTIVE_THR", "0")))
    ap.add_argument("--adaptive-min-samples", type=int, default=int(os.environ.get("SB_ADAPTIVE_MIN", "0")))
    ap.add_argument("--quality-tier", default=os.environ.get("SB_QUALITY_TIER", "auto"), choices=["auto", "qa_128", "storyboard_2_0"])
    ap.add_argument("--output-suffix", default=os.environ.get("SB_OUTPUT_SUFFIX", ""))
    ap.add_argument("--raycast-check-only", "--raycast-only", dest="raycast_check_only", action="store_true")
    ap.add_argument("--blender", default="")
    ap.add_argument("--res", default=os.environ.get("SB_RES", ""))
    ap.add_argument("--tex-limit", default=os.environ.get("SB_TEX_LIMIT", "OFF"))
    ap.add_argument("--backend", default=os.environ.get("SB_BACKEND", "OPTIX"), choices=["AUTO", "OPTIX", "CUDA"])
    ap.add_argument("--tile-size", type=int, default=0)
    ap.add_argument("--frustum-cull", dest="frustum_cull", action="store_true", default=True)
    ap.add_argument("--no-frustum-cull", dest="frustum_cull", action="store_false")
    ap.add_argument("--frustum-margin", type=float, default=0.30)
    ap.add_argument("--tex4k-dir", default=os.environ.get("SB_TEX4K_DIR", ""))
    ap.add_argument("--max-4k-vram-mb", type=float, default=2800.0)
    ap.add_argument("--enable-b45-lookdev", action="store_true")
    ap.add_argument("--sky-mode", default="auto", choices=["auto", "hdri4k", "nishita"])
    ap.add_argument("--handoff-path", default="")
    ap.add_argument("--worker-id", default=os.environ.get("T4_WORKER_ID", "sb_l4_t4"))
    ap.add_argument("--skip-existing", action="store_true", default=env_skip)
    ap.add_argument("--isolated-per-shot", action="store_true", default=env_iso)
    ap.add_argument("--prune-excluded", action="store_true")
    ap.add_argument("--zone-override", default="")
    ap.add_argument("--out-subdir", default=os.environ.get("SB_OUT_SUBDIR", ""))
    ap.add_argument("--report-name", default="render_manifest_l4.json")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--golden-hdri", default="")
    ap.add_argument("--m5-screens-dir", default=os.environ.get("SB_M5_SCREENS_DIR", ""))
    ap.add_argument("--in-blender", action="store_true")
    args = ap.parse_args(argv)
    args.spp_override = int(args.spp)

    if args.probe:
        if not args.res:
            args.res = "960x540"
        if args.spp <= 0:
            args.spp = 16
        if not args.out_subdir:
            args.out_subdir = "l4_t4_probe"
    elif args.quality_tier == "storyboard_2_0":
        if not args.res:
            args.res = "3840x2160"
        if args.spp <= 0:
            args.spp = 256
        if not args.output_suffix:
            args.output_suffix = "_raw"
        if not args.out_subdir:
            args.out_subdir = "storyboard_2_0"
    elif args.quality_tier == "qa_128":
        if not args.res:
            args.res = "2560x1440"
        if args.spp <= 0:
            args.spp = 128
        if not args.out_subdir:
            args.out_subdir = "l4_t4_qa128"
    else:
        if not args.res:
            args.res = "1280x720"
        if args.spp <= 0:
            args.spp = 48
        if not args.out_subdir:
            args.out_subdir = "l4_t4"
    return args


def _sync_dir_to_drive(local_dir: Path, drive_dir: Path) -> None:
    if not DRIVE_ROOT.is_dir():
        print("[SB_L4] WARN Drive no montado, omitiendo respaldo.", flush=True)
        return
    drive_dir.mkdir(parents=True, exist_ok=True)
    cnt = 0
    for p in sorted(local_dir.glob("*")):
        if p.is_file():
            dst = drive_dir / p.name
            if not dst.is_file() or dst.stat().st_size != p.stat().st_size or p.stat().st_mtime > dst.stat().st_mtime:
                shutil.copy2(p, dst)
                cnt += 1
    print(f"[SB_L4] Sync Drive -> {drive_dir} ({cnt} archivos actualizados)", flush=True)


def _run_blender_subproc(
    blend_p: Path,
    zone: str,
    shots: list[str],
    args: argparse.Namespace,
    out_local: Path,
    golden_p: Path,
    report_name: str,
    *,
    backend_override: str | None = None,
    tile_override: int | None = None,
) -> int:
    bk = str(backend_override or args.backend).upper()
    if bk == "AUTO":
        bk = "OPTIX"
    eff_tile = int(tile_override) if tile_override is not None else int(getattr(args, "tile_size", 0))
    cmd = [
        str(B45_BIN), "-b", "--factory-startup",
        str(blend_p),
        "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()),
        "--", "--in-blender",
        "--blend", str(blend_p),
        "--shots", ",".join(shots),
        "--zone-override", zone,
        "--spp", str(args.spp),
        "--adaptive-threshold", str(getattr(args, "adaptive_threshold", 0.0)),
        "--adaptive-min-samples", str(getattr(args, "adaptive_min_samples", 0)),
        "--quality-tier", str(getattr(args, "quality_tier", "auto")),
        "--output-suffix", str(getattr(args, "output_suffix", "")),
        "--res", str(args.res),
        "--tex-limit", str(args.tex_limit),
        "--backend", bk,
        "--tile-size", str(eff_tile),
        "--frustum-margin", str(getattr(args, "frustum_margin", 0.30)),
        "--max-4k-vram-mb", str(getattr(args, "max_4k_vram_mb", 2800.0)),
        "--sky-mode", str(getattr(args, "sky_mode", "auto")),
        "--report-name", report_name,
        "--out-dir", str(out_local),
        "--golden-hdri", str(golden_p),
        "--prune-excluded",
    ]
    if getattr(args, "frustum_cull", True):
        cmd.append("--frustum-cull")
    else:
        cmd.append("--no-frustum-cull")
    if getattr(args, "tex4k_dir", ""):
        cmd.extend(["--tex4k-dir", str(args.tex4k_dir)])
    if getattr(args, "enable_b45_lookdev", False):
        cmd.append("--enable-b45-lookdev")
    if args.skip_existing:
        cmd.append("--skip-existing")
    if getattr(args, "m5_screens_dir", ""):
        cmd.extend(["--m5-screens-dir", str(args.m5_screens_dir)])
    print(f"[SB_L4] >>> Subproceso zona={zone} shots={shots} res={args.res} spp={args.spp} tier={getattr(args, 'quality_tier', 'auto')} bk={bk} tile={eff_tile or 'auto'}", flush=True)
    re_gpu_peak = re.compile(r"Peak:([0-9]+(?:\.[0-9]+)?)M")
    re_mem_peak = re.compile(r"\(Peak ([0-9]+(?:\.[0-9]+)?)M\)")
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
    rc = int(proc.wait())
    if rc == 0 and (cycles_vram_peak_mb > 0.0 or cycles_mem_peak_mb > 0.0):
        rep_p = out_local / report_name
        targets_json = [rep_p] + [out_local / f"shot_{sid}.json" for sid in shots]
        for jp in targets_json:
            if not jp.is_file():
                continue
            try:
                jdata = json.loads(jp.read_text(encoding="utf-8"))
                for sh in jdata.get("shots", []):
                    if cycles_vram_peak_mb > 0.0:
                        sh["vram_peak_mb"] = round(cycles_vram_peak_mb, 1)
                        sh["vram_used_mb"] = round(cycles_vram_peak_mb, 1)
                    if cycles_mem_peak_mb > 0.0:
                        sh["cycles_mem_peak_mb"] = round(cycles_mem_peak_mb, 1)
                jp.write_text(json.dumps(jdata, indent=2, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass
    return rc


def _write_sb_handoff(handoff_p: Path, *, action: str, reason: str, worker_id: str, completed: list[str], pending: list[str], last_error: str) -> None:
    payload = {
        "status": "T4_HANDOFF_REQUIRED",
        "action": action,
        "reason": reason,
        "worker_id": worker_id,
        "completed_items": completed,
        "pending_items": pending,
        "last_error": last_error,
        "recommended_gpu": "Colab L4 (53 GB RAM)" if action == "ESCALATE_HIGHER_RAM_GPU" else "Tesla T4",
    }
    handoff_p.parent.mkdir(parents=True, exist_ok=True)
    handoff_p.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tag = "[ALERTA_ESCALAR_RAM]" if action == "ESCALATE_HIGHER_RAM_GPU" else "[ALERTA_T4_RELEVO]"
    print(f"{tag} action={action} reason={reason} -> {handoff_p}", flush=True)


def main() -> int:
    args = parse_args()
    if args.in_blender:
        return _run_in_blender(args)

    # Resolver tomas y zonas solicitadas
    raw_shots_arg = str(args.shots or "").strip()
    if raw_shots_arg.upper() in ("ALL", "ALL_44"):
        wanted_shots = list(SHOT_ORDER)
    elif raw_shots_arg:
        wanted_shots = [s.strip().lower() for s in raw_shots_arg.split(",") if s.strip()]
    else:
        wanted_shots = list(SHOT_ORDER)
    wanted_zones = [z.strip().lower() for z in args.zones.split(",") if z.strip()] if args.zones else list(ZONE_ORDER)

    grouped: dict[str, list[str]] = {}
    for sid in wanted_shots:
        z = SHOT_TO_ZONE.get(sid)
        if not z:
            print(f"[SB_L4] WARN shot desconocido omitido: {sid}", flush=True)
            continue
        if z not in wanted_zones:
            continue
        grouped.setdefault(z, []).append(sid)

    if args.raycast_check_only:
        blender_bin = Path(args.blender) if str(args.blender or "").strip() else B45_BIN
        blend_p = resolve_blend_auto(args.blend)
        out_local = Path(args.out_dir) if args.out_dir else (REPO_ROOT_HINT / "renders" / "trabajo" / "raycast_doors")
        out_local.mkdir(parents=True, exist_ok=True)
        print(f"[SB_RAYCAST] blender={blender_bin} blend={blend_p} out={out_local} total_shots={sum(len(v) for v in grouped.values())}", flush=True)
        all_rows: list[dict[str, Any]] = []
        for z in ZONE_ORDER:
            shots = grouped.get(z)
            if not shots:
                continue
            z_rep = f"raycast_zone_{z}.json"
            cmd = [
                str(blender_bin), "-b", "--factory-startup",
                str(blend_p),
                "--python-exit-code", "1",
                "--python", str(Path(__file__).resolve()),
                "--", "--in-blender", "--raycast-check-only",
                "--blend", str(blend_p),
                "--shots", ",".join(shots),
                "--zone-override", z,
                "--report-name", z_rep,
                "--out-dir", str(out_local),
            ]
            print(f"[SB_RAYCAST] >>> Zona {z}: {shots}", flush=True)
            rc = subprocess.run(cmd).returncode
            if rc != 0:
                raise RuntimeError(f"[SB_RAYCAST] Fallo zona {z} (rc={rc})")
            zp = out_local / z_rep
            if zp.is_file():
                zdata = json.loads(zp.read_text(encoding="utf-8"))
                all_rows.extend(zdata.get("shots", []))
        by_id_rc = {r["id"]: r for r in all_rows if "id" in r}
        ordered_rc = [by_id_rc[sid] for sid in SHOT_ORDER if sid in by_id_rc]
        blocked = [r for r in ordered_rc if not r.get("ray_clear", False)]
        summary = {
            "blend": str(blend_p),
            "blender": str(blender_bin),
            "total_shots": len(ordered_rc),
            "clear_count": len(ordered_rc) - len(blocked),
            "blocked_count": len(blocked),
            "blocked_shots": [r["id"] for r in blocked],
            "shots": ordered_rc,
        }
        rep_out = out_local / "raycast_44_report.json"
        rep_out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(
            f"[SB_RAYCAST_SUMMARY] {summary['clear_count']}/{summary['total_shots']} clear | "
            f"blocked={summary['blocked_count']} {summary['blocked_shots']} -> {rep_out}",
            flush=True,
        )
        return 0 if summary["blocked_count"] == 0 else 1

    check_gpu()
    ensure_blender45()
    golden_p = ensure_golden_hdri()
    blend_p = sync_blend(resolve_blend_auto(args.blend))

    out_local = Path(args.out_dir) if args.out_dir else Path(f"/content/sb_{args.out_subdir}")
    out_local.mkdir(parents=True, exist_ok=True)
    out_drive = DRIVE_ROOT / "renders" / "storyboard" / args.out_subdir

    # Si skip-existing, traer PNGs previos desde Drive a local para saltar correctamente
    if args.skip_existing and out_drive.is_dir():
        for p in out_drive.glob("*.png"):
            dst = out_local / p.name
            if not dst.is_file() and p.stat().st_size > 50_000:
                shutil.copy2(p, dst)

    host_ram = _host_ram_gib()
    if str(args.backend).upper() == "AUTO":
        args.backend = "OPTIX"
    handoff_p = (
        Path(args.handoff_path)
        if getattr(args, "handoff_path", "")
        else (DRIVE_ROOT / "renders" / "trabajo" / "_pool_t4" / "T4_HANDOFF_NEEDED.json" if DRIVE_ROOT.is_dir() else out_local / "T4_HANDOFF_NEEDED.json")
    )
    print(
        f"[SB_L4] host_ram={host_ram:.1f} GiB | backend={args.backend} | tex={args.tex_limit} | out={out_local} | "
        f"drive={out_drive} | zones={list(grouped.keys())} | total_shots={sum(len(v) for v in grouped.values())}",
        flush=True,
    )

    t0 = time.time()
    merged_shots: list[dict[str, Any]] = []
    merged_path = out_local / "render_manifest_l4.json"
    if merged_path.is_file():
        try:
            old = json.loads(merged_path.read_text(encoding="utf-8"))
            merged_shots = list(old.get("shots", []))
        except Exception:
            merged_shots = []
    # Indexar por id para reemplazar entradas si se re-renderiza un shot
    by_id = {row["id"]: row for row in merged_shots if "id" in row}
    last_meta: dict[str, Any] = {}

    for z in ZONE_ORDER:
        shots = grouped.get(z)
        if not shots:
            continue
        z_rep = f"manifest_zone_{z}.json"
        if args.isolated_per_shot and len(shots) > 1:
            rc = 1
        else:
            rc = _run_blender_subproc(blend_p, z, shots, args, out_local, golden_p, z_rep)
        if rc != 0:
            # Escalera sin perdida por shot aislado: OPTIX -> CUDA -> CUDA + tile=256 + frustum_cull
            print(f"[SB_L4] WARN zona {z} rc={rc} -> reintentando 1 shot por subproceso (sin perdida)...", flush=True)
            for sid in shots:
                p_out = out_local / f"{sid}.png"
                if args.skip_existing and p_out.is_file() and p_out.stat().st_size > 50_000:
                    continue
                s_rep = f"manifest_shot_{sid}.json"
                ladder = (("OPTIX", None), ("CUDA", None), ("CUDA", 256)) if str(args.backend).upper() == "OPTIX" else (("CUDA", None), ("CUDA", 256))
                rc_s = 1
                for l_bk, l_tile in ladder:
                    rc_s = _run_blender_subproc(blend_p, z, [sid], args, out_local, golden_p, s_rep, backend_override=l_bk, tile_override=l_tile)
                    if rc_s == 0:
                        break
                if rc_s != 0:
                    gpu_chk = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True)
                    action = "SWAP_NEW_T4" if gpu_chk.returncode != 0 else ("ESCALATE_HIGHER_RAM_GPU" if rc_s in (-9, 137) else "SWAP_NEW_T4")
                    reason = "GPU_LOST" if gpu_chk.returncode != 0 else ("HARDWARE_RAM_EXCEEDED" if rc_s in (-9, 137) else "SESSION_DISCONNECTED")
                    _write_sb_handoff(
                        handoff_p,
                        action=action,
                        reason=reason,
                        worker_id=str(getattr(args, "worker_id", "sb_l4_t4")),
                        completed=sorted(by_id.keys()),
                        pending=[sid],
                        last_error=f"Blender fallo en shot {sid} (zona {z}) con rc={rc_s}",
                    )
                    raise RuntimeError(f"Blender fallo en shot {sid} (zona {z}) con rc={rc_s}")
                sp = out_local / s_rep
                if sp.is_file():
                    sdata = json.loads(sp.read_text(encoding="utf-8"))
                    last_meta = {k: v for k, v in sdata.items() if k != "shots"}
                    for row in sdata.get("shots", []):
                        by_id[row["id"]] = row
        else:
            zp = out_local / z_rep
            if zp.is_file():
                zdata = json.loads(zp.read_text(encoding="utf-8"))
                last_meta = {k: v for k, v in zdata.items() if k != "shots"}
                for row in zdata.get("shots", []):
                    by_id[row["id"]] = row

        # Actualizar manifest global y respaldar progresivamente en Drive tras CADA zona
        ordered_rows = [by_id[sid] for sid in SHOT_ORDER if sid in by_id]
        merged_report = {
            **last_meta,
            "res": args.res,
            "spp": args.spp,
            "wall_minutes_total": round((time.time() - t0) / 60.0, 2),
            "shots_count": len(ordered_rows),
            "shots": ordered_rows,
        }
        merged_path.write_text(json.dumps(merged_report, indent=2, ensure_ascii=False), encoding="utf-8")
        _sync_dir_to_drive(out_local, out_drive)

    # Generar contact sheet con todos los PNGs presentes en out_local
    tag = "PROBE" if args.probe else f"{args.res} @ {args.spp} spp"
    _build_contact_sheet(out_local, SHOT_ORDER, f"IUAC Storyboard L4 T4 ({tag})")
    _sync_dir_to_drive(out_local, out_drive)

    print(f"[SB_L4] COMPLETADO en {(time.time() - t0) / 60.0:.2f} min | out={out_local}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
