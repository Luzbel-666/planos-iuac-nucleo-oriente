"""
scripts/modulos/int_b_mapa_m3_m4/qa_render_m3_m4.py

Renderizador QA nocturno 100% autónomo (Cycles CPU local por subproceso) para
`escenas/trabajo/00_integracion_final/escena_mapa_svbc_m3_m4.blend`.

- NUNCA degrada texturas, mallas ni materiales del `.blend` entregable.
- Ejecuta 1 subproceso de Blender 3.6.23 LTS por cámara para liberar el 100%
  de la RAM entre vistas y evitar OOM 137 / SIGKILL -9.
- Ajustes solo en memoria: 1280x720 (o 960x540), 24–32 samples (default 28),
  use_adaptive_sampling=True, adaptive_threshold=0.05,
  use_persistent_data=False, OPENIMAGEDENOISE (RGB_ALBEDO).

Uso:
    python3 scripts/modulos/int_b_mapa_m3_m4/qa_render_m3_m4.py --overnight-cpu --res 1280x720 --samples 28
    python3 scripts/modulos/int_b_mapa_m3_m4/qa_render_m3_m4.py --overnight-cpu --res 960x540 --samples 24 --views 2,4
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

try:
    import bpy  # type: ignore
except ImportError:
    bpy = None

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_BLENDER_BIN = Path.home() / ".local" / "bin" / "blender"
DEFAULT_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_mapa_svbc_m3_m4.blend"
DEFAULT_OUT = PROJECT_ROOT / "renders" / "trabajo" / "00_int_b_m3_m4_qa"

VIEWS = [
    ("Cam_INTB_01_Cenital_Satelital_M3_M4", "01_int_b_cenital_satelital_m3_m4.png"),
    ("Cam_INTB_02_Empalme_AvAeropuerto_H1", "02_int_b_empalme_avaeropuerto_h1.png"),
    ("Cam_INTB_03_MacroZona_Deportiva_y_SVBC", "03_int_b_macrozona_deportiva_svbc.png"),
    ("Cam_INTB_04_Corredor_AvAeropuerto_NivelBajo", "04_int_b_corredor_avaeropuerto_bajo.png"),
    ("Cam_INTB_05_Terminal2_SENIAT_H2_Integridad", "05_int_b_terminal2_seniat_h2.png"),
    ("Cam_INTB_06_Distribuidor_Oeste_Empalme_T2", "06_int_b_distribuidor_oeste_t2.png"),
    ("Cam_INTB_07_Zona_Este_Aerocentro_Drapcom", "09_int_b_zona_este_aerocentro_drapcom.png"),
    ("Cam_INTB_08_Zona_Este_Contenedores_Galponcitos", "10_int_b_zona_este_contenedores.png"),
]


def _parse_res(raw: str, default: tuple[int, int] = (1280, 720)) -> tuple[int, int]:
    s = raw.strip().lower().replace("×", "x")
    if "x" not in s:
        return default
    a, b = s.split("x", 1)
    try:
        w, h = int(a), int(b)
        if w > 0 and h > 0:
            return (w, h)
    except ValueError:
        pass
    return default


def _parse_args(argv: list[str]) -> dict[str, Any]:
    tokens = argv[argv.index("--") + 1 :] if "--" in argv else argv[1:]
    opts: dict[str, Any] = {
        "overnight_cpu": False,
        "cpu_mode": False,
        "no_summary": False,
        "res": (1280, 720),
        "samples": 28,
        "views": [],
        "blend": "",
        "out_dir": "",
    }
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "--overnight-cpu":
            opts["overnight_cpu"] = True
        elif tok == "--cpu-mode":
            opts["cpu_mode"] = True
        elif tok == "--no-summary":
            opts["no_summary"] = True
        elif tok == "--res" and i + 1 < len(tokens):
            opts["res"] = _parse_res(tokens[i + 1], opts["res"])
            i += 1
        elif tok == "--samples" and i + 1 < len(tokens):
            opts["samples"] = max(1, int(tokens[i + 1]))
            i += 1
        elif tok == "--view" and i + 1 < len(tokens):
            opts["views"].append(tokens[i + 1].strip())
            i += 1
        elif tok == "--views" and i + 1 < len(tokens):
            opts["views"].extend(p.strip() for p in tokens[i + 1].split(",") if p.strip())
            i += 1
        elif tok == "--blend" and i + 1 < len(tokens):
            opts["blend"] = tokens[i + 1].strip()
            i += 1
        elif tok == "--out-dir" and i + 1 < len(tokens):
            opts["out_dir"] = tokens[i + 1].strip()
            i += 1
        i += 1
    return opts


def _resolve_views(specs: list[str]) -> list[tuple[int, str, str]]:
    if not specs:
        return [(idx + 1, cam, fn) for idx, (cam, fn) in enumerate(VIEWS)]
    w_idx: set[int] = set()
    w_str: set[str] = set()
    for sp in specs:
        if sp.isdigit():
            v = int(sp)
            if 1 <= v <= len(VIEWS):
                w_idx.add(v)
        else:
            w_str.add(sp)
    return [(idx, cam, fn) for idx, (cam, fn) in enumerate(VIEWS, start=1) if idx in w_idx or cam in w_str or fn in w_str]


def _merge_summary(
    qa_dir: Path,
    blend_path: str,
    res_x: int,
    res_y: int,
    samples: int,
    new_timings: list[dict[str, Any]],
    total_seconds: float,
) -> Path:
    sp = qa_dir / "qa_render_summary.json"
    existing: dict[str, dict[str, Any]] = {}
    if sp.is_file():
        try:
            old = json.loads(sp.read_text(encoding="utf-8"))
            for row in old.get("timings", []):
                if row.get("file"):
                    existing[row["file"]] = dict(row)
        except Exception:
            pass
    for row in new_timings:
        existing[row["file"]] = dict(row)
    ordered = [existing[fn] for _, fn in VIEWS if fn in existing]
    summary = {
        "mision": "INT_B",
        "mode": "OVERNIGHT_CPU_SUBPROCESS",
        "blender_version": "3.6.23",
        "backend": "CPU_SUBPROCESS",
        "blend_filepath": blend_path,
        "out_dir": str(qa_dir),
        "resolution_x": res_x,
        "resolution_y": res_y,
        "samples": samples,
        "noise_threshold": 0.05,
        "denoiser": "OPENIMAGEDENOISE",
        "denoising_input_passes": "RGB_ALBEDO",
        "use_persistent_data": False,
        "camera_count": len(new_timings),
        "total_views_in_summary": len(ordered),
        "total_seconds": total_seconds,
        "rendered_files": [t["file"] for t in new_timings],
        "timings": ordered,
    }
    sp.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return sp


def run_orchestrator(opts: dict[str, Any]) -> None:
    blender_bin = str(DEFAULT_BLENDER_BIN if DEFAULT_BLENDER_BIN.is_file() else Path("blender"))
    blend_path = Path(opts["blend"]).resolve() if opts["blend"] else DEFAULT_BLEND
    qa_dir = Path(opts["out_dir"]).resolve() if opts["out_dir"] else DEFAULT_OUT
    qa_dir.mkdir(parents=True, exist_ok=True)
    res_x, res_y = opts["res"]
    samples = int(opts["samples"])
    selected = _resolve_views(opts["views"])
    if not selected:
        raise RuntimeError("Sin vistas válidas para renderizar.")

    print(
        f"[QA INT_B CPU] Blender={blender_bin} | Blend={blend_path.name} | "
        f"Res={res_x}x{res_y} | Samples={samples} | Adaptive=0.05 | OIDN=RGB_ALBEDO | "
        f"PersistentData=False | Views={[v[0] for v in selected]}"
    )

    script_self = str(Path(__file__).resolve())
    t_all = time.time()
    timings: list[dict[str, Any]] = []
    for idx, cam_name, fname in selected:
        out_p = qa_dir / fname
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
        print(f"\n[QA INT_B CPU] >>> Vista {idx}/{len(VIEWS)}: {cam_name} -> {fname}")
        t0 = time.time()
        proc = subprocess.run(cmd, cwd=str(PROJECT_ROOT))
        dt = round(time.time() - t0, 2)
        if proc.returncode != 0:
            raise RuntimeError(f"Subproceso falló en {cam_name} (exit={proc.returncode}, {dt:.2f}s)")
        sz = out_p.stat().st_size if out_p.is_file() else 0
        print(f"[QA INT_B CPU] <<< OK {fname}: {dt:.2f} s ({sz / 1024:.1f} KB)")
        timings.append(
            {
                "camera": cam_name,
                "file": fname,
                "seconds": dt,
                "size_bytes": sz,
                "backend": "CPU_SUBPROCESS",
                "resolution": f"{res_x}x{res_y}",
                "samples": samples,
            }
        )

    total_s = round(time.time() - t_all, 2)
    sp = _merge_summary(qa_dir, str(blend_path), res_x, res_y, samples, timings, total_s)
    print(f"\n[QA INT_B CPU] Resumen: {sp} | Total: {total_s:.2f} s")


def run_worker(opts: dict[str, Any]) -> None:
    major, minor, _ = bpy.app.version
    if (major, minor) != (3, 6):
        raise RuntimeError(f"Se requiere Blender 3.6.x LTS; detectado {bpy.app.version}")
    env_out = os.environ.get("IUAC_QA_OUT_DIR", "").strip()
    qa_dir = Path(opts["out_dir"]).resolve() if opts["out_dir"] else (Path(env_out).resolve() if env_out else DEFAULT_OUT)
    qa_dir.mkdir(parents=True, exist_ok=True)
    in_colab_gpu = (os.environ.get("IUAC_COLAB_GPU") == "1") and not opts["cpu_mode"] and not opts["overnight_cpu"]

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transparent_max_bounces = 12
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium Contrast"
    scene.view_settings.exposure = 0.0

    @bpy.app.handlers.persistent
    def _oidn_cpu(scn: Any, _deps: Any = None) -> None:
        scn.cycles.use_denoising = True
        scn.cycles.denoiser = "OPENIMAGEDENOISE"
        scn.cycles.denoising_input_passes = "RGB_ALBEDO"

    if in_colab_gpu:
        # En Colab GPU (SCRIPT_MODULO), _enforce_gpu_handler de colab_qa_multicam.py
        # gestiona OPTIX/CUDA, denoiser (OPTIX en T4 low-RAM), resolución y samples.
        backend_label = "COLAB_GPU"
    else:
        backend_label = "CPU_SUBPROCESS"
        res_x, res_y = opts["res"]
        samples = int(opts["samples"])
        scene.cycles.device = "CPU"
        scene.render.resolution_x = res_x
        scene.render.resolution_y = res_y
        scene.render.resolution_percentage = 100
        scene.render.use_persistent_data = False
        scene.cycles.samples = samples
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.05
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO"
        bpy.app.handlers.render_init.append(_oidn_cpu)
        bpy.app.handlers.render_pre.append(_oidn_cpu)

    selected = _resolve_views(opts["views"])
    t_all = time.time()
    timings: list[dict[str, Any]] = []
    try:
        for _idx, cam_name, fname in selected:
            cam = bpy.data.objects.get(cam_name)
            if cam is None:
                raise RuntimeError(f"Cámara faltante: {cam_name}")
            scene.camera = cam
            out_p = qa_dir / fname
            scene.render.filepath = str(out_p.resolve())
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            dt = round(time.time() - t0, 2)
            sz = out_p.stat().st_size if out_p.is_file() else 0
            eff_rx, eff_ry = int(scene.render.resolution_x), int(scene.render.resolution_y)
            eff_spp = int(scene.cycles.samples)
            print(f"[QA INT_B WORKER {backend_label}] {fname}: {dt:.2f} s ({sz / 1024:.1f} KB, {eff_rx}x{eff_ry}, {eff_spp} spp)")
            timings.append(
                {
                    "camera": cam_name,
                    "file": fname,
                    "seconds": dt,
                    "size_bytes": sz,
                    "backend": backend_label,
                    "resolution": f"{eff_rx}x{eff_ry}",
                    "samples": eff_spp,
                }
            )
    finally:
        for hlist in (bpy.app.handlers.render_init, bpy.app.handlers.render_pre):
            if _oidn_cpu in hlist:
                hlist.remove(_oidn_cpu)

    if not opts["no_summary"]:
        eff_rx, eff_ry = int(scene.render.resolution_x), int(scene.render.resolution_y)
        eff_spp = int(scene.cycles.samples)
        sp = _merge_summary(qa_dir, bpy.data.filepath, eff_rx, eff_ry, eff_spp, timings, round(time.time() - t_all, 2))
        if in_colab_gpu:
            data = json.loads(sp.read_text(encoding="utf-8"))
            data["mode"] = "COLAB_GPU_SCRIPT_MODULO"
            data["backend"] = "COLAB_GPU"
            data["denoiser"] = scene.cycles.denoiser
            data["use_persistent_data"] = scene.render.use_persistent_data
            sp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    opts = _parse_args(sys.argv)
    if bpy is None or opts["overnight_cpu"]:
        run_orchestrator(opts)
    else:
        run_worker(opts)


if __name__ == "__main__":
    main()
