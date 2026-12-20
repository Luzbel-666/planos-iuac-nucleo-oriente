"""
scripts/modulos/m4_ecosistema_svbc/qa_render_m4.py

Renderiza las 9 vistas QA de
`escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend`
en `renders/trabajo/M4_qa/` y genera la lámina comparativa antes/después
(`00_m4_comparativa_antes_despues.png`) junto con `qa_render_summary.json`.

Soporta dos modos sin degradar nunca el `.blend` entregable:
1) Colab GPU (A100/T4, `OPTIX`/`CUDA` + `OPENIMAGEDENOISE` `RGB_ALBEDO_NORMAL`,
   `1920x1080`, `64 spp`, `noise_threshold=0.03`, `use_persistent_data=True`).
2) Modo nocturno autónomo CPU local (`--overnight-cpu` ejecutado con `python3`
   o `--cpu-mode` / `--allow-cpu` dentro de Blender):
   - Lanza 1 subproceso de Blender 3.6.23 LTS por cámara para liberar el 100%
     de la RAM entre vistas y evitar OOM 137 / SIGKILL -9.
   - Solo en memoria (sin modificar el `.blend`): `1280x720` (o `960x540`),
     `24–32 samples` (default `28`), `use_adaptive_sampling=True`,
     `adaptive_threshold=0.05`, `use_persistent_data=False`,
     `OPENIMAGEDENOISE` (`RGB_ALBEDO`).
   - Con `--check-colab` verifica frescura de `_colab_a100_worker.json`
     (<= 180 s); si no hay worker activo o expira, cae inmediato a CPU local.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import bpy  # type: ignore
except ImportError:
    bpy = None  # Invocado con python3 como orquestador --overnight-cpu

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_MODULOS = Path(__file__).resolve().parent.parent
COLAB_WORKER_DRIVE_ID = "1BRyaf4lqcvdNy8kNvm4pFCNLv126cOvx"
DEFAULT_BLENDER_BIN = Path.home() / ".local" / "bin" / "blender"

VIEWS = [
    ("Cam_M4_01_Aerea_General", "01_m4_aerea_general.png"),
    ("Cam_M4_02_Terminal2_IUAC_Plataforma", "02_m4_terminal2_iuac_plataforma.png"),
    ("Cam_M4_03_Hangares1_Entorno_Norte", "03_m4_hangares1_entorno_norte.png"),
    ("Cam_M4_04_Hangares2_AduanaSENIAT", "04_m4_hangares2_aduanaseniat.png"),
    ("Cam_M4_05_Rasante_Pista_Taxiway_PBR", "05_m4_rasante_pista_taxiway_pbr.png"),
    ("Cam_M4_06_Vegetacion_3D_Perimetral_IUAC", "06_m4_vegetacion_3d_perimetral_iuac.png"),
    ("Cam_M4_07_Interseccion_Pistas_HoldShort", "07_m4_interseccion_pistas_holdshort.png"),
    ("Cam_M4_08_SENIAT_Fachada_Frontal", "08_m4_seniat_fachada_frontal.png"),
    ("Cam_M4_09_Hangares1_Interior_Aeronaves", "09_m4_hangares1_interior_aeronaves.png"),
]


def _parse_res(raw: str, default: tuple[int, int] = (1280, 720)) -> tuple[int, int]:
    s = raw.strip().lower().replace("×", "x")
    if "x" not in s:
        return default
    parts = s.split("x", 1)
    try:
        w, h = int(parts[0]), int(parts[1])
        if w > 0 and h > 0:
            return (w, h)
    except ValueError:
        pass
    return default


def _parse_script_args(argv: list[str]) -> dict[str, Any]:
    """Parsea flags tanto tras `--` (dentro de Blender) como directos (python3)."""
    tokens = argv[argv.index("--") + 1 :] if "--" in argv else argv[1:]
    opts: dict[str, Any] = {
        "overnight_cpu": False,
        "cpu_mode": False,
        "allow_cpu": False,
        "check_colab": False,
        "no_summary": False,
        "res": (1280, 720),
        "samples": 28,
        "views": [],
        "out_dir": "",
        "blend": "",
        "only_tokens": set(),
    }
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "--overnight-cpu":
            opts["overnight_cpu"] = True
        elif tok == "--cpu-mode":
            opts["cpu_mode"] = True
            opts["allow_cpu"] = True
        elif tok == "--allow-cpu":
            opts["allow_cpu"] = True
        elif tok == "--check-colab":
            opts["check_colab"] = True
        elif tok == "--no-summary":
            opts["no_summary"] = True
        elif tok == "--res" and i + 1 < len(tokens):
            opts["res"] = _parse_res(tokens[i + 1], opts["res"])
            i += 1
        elif tok == "--samples" and i + 1 < len(tokens):
            try:
                opts["samples"] = max(1, int(tokens[i + 1]))
            except ValueError:
                pass
            i += 1
        elif tok == "--view" and i + 1 < len(tokens):
            opts["views"].append(tokens[i + 1].strip())
            i += 1
        elif tok == "--views" and i + 1 < len(tokens):
            for part in tokens[i + 1].split(","):
                p = part.strip()
                if p:
                    opts["views"].append(p)
            i += 1
        elif tok == "--out-dir" and i + 1 < len(tokens):
            opts["out_dir"] = tokens[i + 1].strip()
            i += 1
        elif tok == "--blend" and i + 1 < len(tokens):
            opts["blend"] = tokens[i + 1].strip()
            i += 1
        elif not tok.startswith("-"):
            opts["only_tokens"].add(tok.strip())
        i += 1
    return opts


def _resolve_views(view_specs: list[str], only_tokens: set[str]) -> list[tuple[int, str, str]]:
    """Resuelve índices (1..9), nombres de cámara o nombres de archivo a lista ordenada."""
    if not view_specs and not only_tokens:
        return [(idx + 1, cam, fn) for idx, (cam, fn) in enumerate(VIEWS)]
    wanted_idx: set[int] = set()
    wanted_str: set[str] = set(only_tokens)
    for sp in view_specs:
        if sp.isdigit():
            val = int(sp)
            if 1 <= val <= len(VIEWS):
                wanted_idx.add(val)
        else:
            wanted_str.add(sp)
    out: list[tuple[int, str, str]] = []
    for idx, (cam, fn) in enumerate(VIEWS, start=1):
        if idx in wanted_idx or cam in wanted_str or fn in wanted_str:
            out.append((idx, cam, fn))
    return out


def _is_colab_worker_fresh(max_age_sec: int = 180) -> tuple[bool, str]:
    """Comprueba frescura del heartbeat `_colab_a100_worker.json` en Google Drive."""
    tmp_p = Path("/tmp/_colab_a100_worker_check.json")
    try:
        subprocess.run(
            ["gdrive", "readonly", "download", COLAB_WORKER_DRIVE_ID, "-o", str(tmp_p)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=25,
        )
        data = json.loads(tmp_p.read_text(encoding="utf-8"))
        ts_raw = str(data.get("updated_at_utc", "")).replace("Z", "+00:00")
        dt_utc = datetime.fromisoformat(ts_raw)
        age = (datetime.now(timezone.utc) - dt_utc).total_seconds()
        state = str(data.get("state", "unknown"))
        if age <= max_age_sec and state in ("idle", "rendering"):
            return True, f"activo (state={state}, age={age:.0f}s)"
        return False, f"inactivo (state={state}, age={age:.0f}s > {max_age_sec}s)"
    except Exception as exc:
        return False, f"no verificable ({exc})"


def build_before_after_sheet(qa_dir: Path) -> None:
    code = r'''
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

root = Path(sys.argv[1])
qa_dir = Path(sys.argv[2])
b1 = root / "renders" / "aeropuerto_svbc_qa" / "01_vista_aerea_general.png"
b2 = root / "renders" / "aeropuerto_svbc_qa" / "03_terminal2_iuac_y_hangares.png"
a1 = qa_dir / "01_m4_aerea_general.png"
a2 = qa_dir / "02_m4_terminal2_iuac_plataforma.png"
if not all(p.is_file() for p in (b1, b2, a1, a2)):
    sys.exit(0)

def load_font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if Path(p).is_file():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()

tw, th, pad, hdr = 960, 540, 24, 52
sheet = Image.new("RGB", (tw * 2 + pad * 3, th * 2 + hdr * 2 + pad * 3), (18, 22, 28))
dr = ImageDraw.Draw(sheet)
font = load_font(22)
pairs = [
    (b1, a1, "ANTES — Vista Aérea General (Base z=16)", "DESPUÉS M4 — Vista Aérea General (PBR + z=18/19 + Vegetación 3D)", pad),
    (b2, a2, "ANTES — Terminal_2 / IUAC (Base FSX)", "DESPUÉS M4 — Terminal_2 / IUAC + Plataforma Concreto PBR", pad + th + hdr + pad),
]
for before_p, after_p, lbl_b, lbl_a, y_top in pairs:
    dr.text((pad, y_top), lbl_b, fill=(210, 220, 232), font=font)
    dr.text((pad * 2 + tw, y_top), lbl_a, fill=(140, 235, 175), font=font)
    sheet.paste(Image.open(before_p).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS), (pad, y_top + hdr - 12))
    sheet.paste(Image.open(after_p).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS), (pad * 2 + tw, y_top + hdr - 12))
out_p = qa_dir / "00_m4_comparativa_antes_despues.png"
sheet.save(str(out_p), "PNG", optimize=True)
print(f"[QA M4] Lámina comparativa: {out_p}")
'''
    try:
        subprocess.run(["python3", "-c", code, str(PROJECT_ROOT), str(qa_dir)], check=True)
    except Exception as exc:
        print(f"[AVISO] No se pudo generar lámina comparativa: {exc}")


def _merge_summary(
    qa_dir: Path,
    backend: str,
    gpus: list[str],
    blend_path: str,
    res_x: int,
    res_y: int,
    samples: int,
    noise_threshold: float,
    new_timings: list[dict[str, Any]],
    total_seconds: float,
    blender_version: str = "3.6.23",
) -> Path:
    summary_path = qa_dir / "qa_render_summary.json"
    existing_by_file: dict[str, dict[str, Any]] = {}
    if summary_path.is_file():
        try:
            old = json.loads(summary_path.read_text(encoding="utf-8"))
            for row in old.get("timings", []):
                fn = row.get("file")
                if fn:
                    row_copy = dict(row)
                    row_copy.setdefault("backend", old.get("backend", "OPTIX"))
                    row_copy.setdefault("resolution", f"{old.get('resolution_x', 1920)}x{old.get('resolution_y', 1080)}")
                    row_copy.setdefault("samples", old.get("samples", 64))
                    existing_by_file[fn] = row_copy
        except Exception:
            pass

    for row in new_timings:
        row_copy = dict(row)
        row_copy.setdefault("backend", backend)
        row_copy.setdefault("resolution", f"{res_x}x{res_y}")
        row_copy.setdefault("samples", samples)
        existing_by_file[row_copy["file"]] = row_copy

    ordered_timings = [existing_by_file[fn] for _, fn in VIEWS if fn in existing_by_file]
    summary = {
        "mode": "OVERNIGHT_CPU_SUBPROCESS" if backend == "CPU_SUBPROCESS" else "SCRIPT_MODULO",
        "blender_version": blender_version,
        "backend": backend,
        "gpus": gpus,
        "blend_filepath": blend_path,
        "out_dir": str(qa_dir),
        "resolution_x": res_x,
        "resolution_y": res_y,
        "resolution_percentage": 100,
        "samples": samples,
        "noise_threshold": noise_threshold,
        "denoiser": "OPENIMAGEDENOISE",
        "denoising_input_passes": "RGB_ALBEDO" if "CPU" in backend else "RGB_ALBEDO_NORMAL",
        "use_persistent_data": False if "CPU" in backend else True,
        "camera_count": len(new_timings),
        "total_views_in_summary": len(ordered_timings),
        "total_seconds": total_seconds,
        "rendered_files": [t["file"] for t in new_timings],
        "timings": ordered_timings,
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary_path


def run_overnight_cpu_orchestrator(opts: dict[str, Any]) -> None:
    """Lanza 1 subproceso Blender 3.6.23 LTS independiente por cada cámara solicitada."""
    if opts["check_colab"]:
        fresh, reason = _is_colab_worker_fresh(max_age_sec=180)
        print(f"[QA M4] Detección worker Colab A100: {reason}")
        if fresh:
            print("[QA M4] Worker Colab activo; usa protocolo render_request.json si deseas GPU.")
            return

    blender_bin = str(DEFAULT_BLENDER_BIN if DEFAULT_BLENDER_BIN.is_file() else Path("blender"))
    blend_path = (
        Path(opts["blend"]).resolve()
        if opts["blend"]
        else (PROJECT_ROOT / "escenas" / "trabajo" / "M4_ecosistema_svbc" / "escena_aeropuerto_svbc_m4.blend")
    )
    qa_dir = (
        Path(opts["out_dir"]).resolve()
        if opts["out_dir"]
        else (PROJECT_ROOT / "renders" / "trabajo" / "M4_qa")
    )
    qa_dir.mkdir(parents=True, exist_ok=True)

    res_x, res_y = opts["res"]
    samples = int(opts["samples"])
    selected = _resolve_views(opts["views"], opts["only_tokens"])
    if not selected:
        raise RuntimeError("No se encontraron vistas válidas para renderizar.")

    print(
        f"[QA M4 OVERNIGHT CPU] Blender={blender_bin} | Blend={blend_path.name} | "
        f"Res={res_x}x{res_y} | Samples={samples} | Adaptive=0.05 | OIDN=RGB_ALBEDO | "
        f"PersistentData=False | Views={[v[0] for v in selected]}"
    )

    script_self = str(Path(__file__).resolve())
    t_all = time.time()
    new_timings: list[dict[str, Any]] = []

    for idx, cam_name, fname in selected:
        out_path = qa_dir / fname
        cmd = [
            blender_bin,
            "-b",
            str(blend_path),
            "--python",
            script_self,
            "--",
            "--cpu-mode",
            "--no-summary",
            "--view",
            str(idx),
            "--res",
            f"{res_x}x{res_y}",
            "--samples",
            str(samples),
            "--out-dir",
            str(qa_dir),
        ]
        print(f"\n[QA M4 OVERNIGHT CPU] >>> Vista {idx}/{len(VIEWS)}: {cam_name} -> {fname}")
        t0 = time.time()
        proc = subprocess.run(cmd, cwd=str(PROJECT_ROOT))
        dt = round(time.time() - t0, 2)
        if proc.returncode != 0:
            raise RuntimeError(
                f"Subproceso Blender falló para {cam_name} (exit={proc.returncode}, {dt:.2f}s)."
            )
        sz = out_path.stat().st_size if out_path.is_file() else 0
        print(f"[QA M4 OVERNIGHT CPU] <<< OK {fname}: {dt:.2f} s ({sz / 1024:.1f} KB)")
        new_timings.append(
            {
                "camera": cam_name,
                "file": fname,
                "skipped": False,
                "seconds": dt,
                "size_bytes": sz,
                "backend": "CPU_SUBPROCESS",
                "resolution": f"{res_x}x{res_y}",
                "samples": samples,
            }
        )

    total_s = round(time.time() - t_all, 2)
    summary_path = _merge_summary(
        qa_dir=qa_dir,
        backend="CPU_SUBPROCESS",
        gpus=[],
        blend_path=str(blend_path),
        res_x=res_x,
        res_y=res_y,
        samples=samples,
        noise_threshold=0.05,
        new_timings=new_timings,
        total_seconds=total_s,
    )
    print(f"\n[QA M4 OVERNIGHT CPU] Resumen actualizado: {summary_path} | Total: {total_s:.2f} s")

    rendered_names = {t["file"] for t in new_timings}
    if "01_m4_aerea_general.png" in rendered_names or "02_m4_terminal2_iuac_plataforma.png" in rendered_names:
        build_before_after_sheet(qa_dir)


def setup_cycles_a100(
    scene: Any,
    allow_cpu: bool = False,
    cpu_mode: bool = False,
    res_xy: tuple[int, int] = (1280, 720),
    samples: int = 28,
) -> tuple[str, list[str]]:
    """Configura Cycles GPU (Colab A100/T4) o CPU ligero solo en memoria (VM nocturna)."""
    sys.path.insert(0, str(SCRIPTS_MODULOS))
    from _common import configure_cycles_auto

    if cpu_mode:
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.render.resolution_x = int(res_xy[0])
        scene.render.resolution_y = int(res_xy[1])
        scene.render.resolution_percentage = 100
        scene.render.use_persistent_data = False
        scene.cycles.samples = int(samples)
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.05
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO"
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 3
        scene.cycles.glossy_bounces = 3
        scene.cycles.transparent_max_bounces = 12
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"
        scene.view_settings.view_transform = "Filmic"
        scene.view_settings.look = "Medium Contrast"
        scene.view_settings.exposure = 0.0
        return "CPU", []

    backend, active_gpus = configure_cycles_auto(
        scene,
        samples=64,
        noise_threshold=0.03,
        res_x=1920,
        res_y=1080,
        res_percent=100,
        use_persistent_data=True,
    )
    if backend == "CPU" and not allow_cpu:
        raise RuntimeError(
            "Usa --overnight-cpu (python3) o --cpu-mode (Blender) para QA CPU seguro por subproceso, "
            "o ejecuta en Google Colab GPU."
        )

    if backend == "CPU":
        # Modo CPU de respaldo seguro solo en memoria
        scene.render.resolution_x = int(res_xy[0])
        scene.render.resolution_y = int(res_xy[1])
        scene.cycles.samples = int(samples)
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.05
        scene.render.use_persistent_data = False
        scene.cycles.denoising_input_passes = "RGB_ALBEDO"
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 3
        scene.cycles.glossy_bounces = 3
        scene.cycles.transparent_max_bounces = 12
    else:
        scene.cycles.max_bounces = 8
        scene.cycles.diffuse_bounces = 4
        scene.cycles.glossy_bounces = 4
        scene.cycles.transparent_max_bounces = 16

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium Contrast"
    scene.view_settings.exposure = 0.0
    return backend, active_gpus


def main() -> None:
    opts = _parse_script_args(sys.argv)
    if bpy is None or opts["overnight_cpu"]:
        run_overnight_cpu_orchestrator(opts)
        return

    sys.path.insert(0, str(SCRIPTS_MODULOS))
    from _common import check_blender_36, module_paths

    check_blender_36()
    paths = module_paths("M4", ensure_dirs=False)

    env_out = os.environ.get("IUAC_QA_OUT_DIR", "").strip()
    qa_dir = (
        Path(opts["out_dir"]).resolve()
        if opts["out_dir"]
        else (Path(env_out).resolve() if env_out else paths["renders_qa_dir"])
    )
    qa_dir.mkdir(parents=True, exist_ok=True)

    # Reutilizar la escena ya abierta desde SSD local (Colab o subproceso -b <blend>)
    current_path = Path(bpy.data.filepath) if bpy.data.filepath else None
    if current_path is None or current_path.name != "escena_aeropuerto_svbc_m4.blend":
        env_blend = os.environ.get("IUAC_LOCAL_BLEND", "").strip()
        if opts["blend"] and Path(opts["blend"]).is_file():
            blend_path = Path(opts["blend"])
        elif env_blend and Path(env_blend).is_file():
            blend_path = Path(env_blend)
        else:
            blend_path = paths["blend_out"]
        bpy.ops.wm.open_mainfile(filepath=str(blend_path.resolve()))

    scene = bpy.context.scene
    backend, active_gpus = setup_cycles_a100(
        scene,
        allow_cpu=bool(opts["allow_cpu"]),
        cpu_mode=bool(opts["cpu_mode"]),
        res_xy=opts["res"],
        samples=int(opts["samples"]),
    )
    oidn_passes = "RGB_ALBEDO" if backend == "CPU" else "RGB_ALBEDO_NORMAL"
    print(
        f"[QA M4] Backend={backend} | GPUs={active_gpus or ['CPU']} | "
        f"Res={scene.render.resolution_x}x{scene.render.resolution_y} ({scene.render.resolution_percentage}%) | "
        f"Samples={scene.cycles.samples} | Adaptive={scene.cycles.adaptive_threshold} | "
        f"OIDN={oidn_passes} | PersistentData={scene.render.use_persistent_data} | Out={qa_dir}"
    )

    @bpy.app.handlers.persistent
    def _m4_oidn_handler(scn: Any, _deps: Any = None) -> None:
        scn.cycles.use_denoising = True
        scn.cycles.denoiser = "OPENIMAGEDENOISE"
        scn.cycles.denoising_input_passes = oidn_passes

    bpy.app.handlers.render_init.append(_m4_oidn_handler)
    bpy.app.handlers.render_pre.append(_m4_oidn_handler)

    selected = _resolve_views(opts["views"], opts["only_tokens"])
    t_total_0 = time.time()
    timings: list[dict[str, Any]] = []

    try:
        for _idx, cam_name, fname in selected:
            cam_obj = bpy.data.objects.get(cam_name)
            if cam_obj is None:
                print(f"[WARN] Cámara faltante: {cam_name}")
                continue
            if cam_obj.name not in scene.objects:
                scene.collection.objects.link(cam_obj)
            scene.camera = cam_obj
            out_path = qa_dir / fname
            scene.render.filepath = str(out_path.resolve())
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            dt = round(time.time() - t0, 2)
            size_bytes = out_path.stat().st_size if out_path.is_file() else 0
            print(f"[QA M4] Renderizado en {dt:.2f} s ({size_bytes / 1024:.1f} KB): {out_path}")
            timings.append(
                {
                    "camera": cam_name,
                    "file": fname,
                    "skipped": False,
                    "seconds": dt,
                    "size_bytes": size_bytes,
                }
            )
    finally:
        for hlist in (bpy.app.handlers.render_init, bpy.app.handlers.render_pre):
            if _m4_oidn_handler in hlist:
                hlist.remove(_m4_oidn_handler)

    total_seconds = round(time.time() - t_total_0, 2)
    if not opts["no_summary"]:
        summary_path = _merge_summary(
            qa_dir=qa_dir,
            backend=backend,
            gpus=active_gpus,
            blend_path=bpy.data.filepath,
            res_x=scene.render.resolution_x,
            res_y=scene.render.resolution_y,
            samples=scene.cycles.samples,
            noise_threshold=scene.cycles.adaptive_threshold,
            new_timings=timings,
            total_seconds=total_seconds,
            blender_version=".".join(str(v) for v in bpy.app.version),
        )
        print(f"[QA M4] Resumen guardado: {summary_path} | Total: {total_seconds:.2f} s")
        build_before_after_sheet(qa_dir)


if __name__ == "__main__":
    main()
