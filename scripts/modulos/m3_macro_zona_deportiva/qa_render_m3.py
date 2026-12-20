"""
scripts/modulos/m3_macro_zona_deportiva/qa_render_m3.py

Script autónomo de construcción + QA multi-cámara para la **Granja Colab GPU**
(Celda 6 / Celda 5 de `colab/render_por_modulo.ipynb` en modo `SCRIPT_MODULO`).

Reglas aplicadas:
  - Exige Blender 3.6.23 LTS (`check_blender_36()`).
  - Calcula firma SHA-256 de `construir_macro_m3.py` + `analisis_espacial_m3.json`:
    si el `.blend` M3 no existe, no está abierto (ej. bootstrap con
    `escena_aeropuerto_svbc.blend`) o su `m3_build_sig` cambió, reconstruye la
    escena completa desde cero (`read_factory_settings(use_empty=True)`) con
    `strict=True` y la guarda empaquetada de forma atómica en Drive.
  - Reutiliza `configure_cycles_auto()` de `scripts/modulos/_common.py`
    (OPTIX -> CUDA, OPENIMAGEDENOISE RGB_ALBEDO_NORMAL, persistent data).
  - Calidad completa sin degradación: 1920x1080 (100%), 64 samples, noise 0.03.
  - Respeta `IUAC_LOCAL_BLEND` e `IUAC_QA_OUT_DIR` exportadas por
    `colab/colab_qa_multicam.py`.
"""
from __future__ import annotations

import argparse
import ctypes
import gc
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
MODULOS_DIR = SCRIPT_DIR.parent
for _p in (str(MODULOS_DIR), str(SCRIPT_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _common import check_blender_36, configure_cycles_auto, module_paths  # noqa: E402

EXPECTED_QA_CAMERAS: tuple[str, ...] = (
    "CAM_M3_01_Cenital_Ortografica",
    "CAM_M3_02_Aerea_SO",
    "CAM_M3_03_Aerea_NE",
    "CAM_M3_04_Estacionamiento_y_Comedor",
    "CAM_M3_05_Pradera_Silvestre_y_Cancha",
    "CAM_M3_06_Locales_y_FoodKart",
    "CAM_M3_07_Corredor_Av_Aeropuerto",
    "CAM_M3_08_Cancha_Acceso_y_Portal",
    "CAM_M3_09_Cancha_Interior_FIBA",
    "CAM_M3_10_Cancha_Caney_Social",
    "CAM_M3_11_Cancha_Gradas_Norte",
    "CAM_M3_12_Cancha_Plaza_Gradas_Oeste",
    "CAM_M3_13_Cancha_Rotonda_y_Parque",
)

CAMERA_FILENAMES: dict[str, str] = {
    "CAM_M3_01_Cenital_Ortografica": "qa_m3_01_cenital_ortografica.png",
    "CAM_M3_02_Aerea_SO": "qa_m3_02_aerea_so.png",
    "CAM_M3_03_Aerea_NE": "qa_m3_03_aerea_ne.png",
    "CAM_M3_04_Estacionamiento_y_Comedor": "qa_m3_04_estacionamiento_y_comedor.png",
    "CAM_M3_05_Pradera_Silvestre_y_Cancha": "qa_m3_05_pradera_silvestre_y_cancha.png",
    "CAM_M3_06_Locales_y_FoodKart": "qa_m3_06_locales_y_foodkart.png",
    "CAM_M3_07_Corredor_Av_Aeropuerto": "qa_m3_07_corredor_av_aeropuerto.png",
    "CAM_M3_08_Cancha_Acceso_y_Portal": "qa_m3_08_cancha_acceso_y_portal.png",
    "CAM_M3_09_Cancha_Interior_FIBA": "qa_m3_09_cancha_interior_fiba.png",
    "CAM_M3_10_Cancha_Caney_Social": "qa_m3_10_cancha_caney_social.png",
    "CAM_M3_11_Cancha_Gradas_Norte": "qa_m3_11_cancha_gradas_norte.png",
    "CAM_M3_12_Cancha_Plaza_Gradas_Oeste": "qa_m3_12_cancha_plaza_gradas_oeste.png",
    "CAM_M3_13_Cancha_Rotonda_y_Parque": "qa_m3_13_cancha_rotonda_y_parque.png",
}


def _log_mem(stage: str) -> None:
    """Imprime RSS y Pico HWM desde /proc/self/status con flush inmediato."""
    try:
        rss_kb = hwm_kb = 0
        with open("/proc/self/status", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    rss_kb = int(line.split()[1])
                elif line.startswith("VmHWM:"):
                    hwm_kb = int(line.split()[1])
        print(f"[MEM] {stage}: RSS={rss_kb / 1024:.1f} MB | Peak={hwm_kb / 1024:.1f} MB", flush=True)
    except Exception:
        print(f"[MEM] {stage}: (sin /proc/self/status)", flush=True)


def _trim_heap() -> None:
    """Libera referencias Python y devuelve páginas libres al SO con glibc malloc_trim."""
    gc.collect()
    try:
        libc = ctypes.CDLL("libc.so.6")
        libc.malloc_trim(0)
    except Exception:
        pass


def compute_build_signature(builder_py: Path, contract_json: Path) -> str:
    """Devuelve firma corta SHA-256 del constructor y contrato espacial M3."""
    h = hashlib.sha256()
    h.update(builder_py.read_bytes())
    h.update(b"\n---\n")
    h.update(contract_json.read_bytes())
    return h.hexdigest()[:16]


def _parse_cli_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build & QA render M3 (GPU Colab o CPU VM 1 vista/proceso).")
    parser.add_argument("--build-only", action="store_true", help="Construye y guarda el .blend completo sin renderizar.")
    parser.add_argument("--skip-build", action="store_true", help="No reconstruye el .blend; renderiza el archivo abierto.")
    parser.add_argument("--view", type=int, default=0, help="Renderiza solo la vista 1..13 indicada (1 cámara por proceso).")
    parser.add_argument("--res-x", type=int, default=0, help="Ancho QA en memoria (0 = automático: 1920 GPU / 960 CPU).")
    parser.add_argument("--res-y", type=int, default=0, help="Alto QA en memoria (0 = automático: 1080 GPU / 540 CPU).")
    parser.add_argument("--samples", type=int, default=0, help="Muestras QA en memoria (0 = automático: 64 GPU / 24 CPU).")
    parser.add_argument("--noise-threshold", type=float, default=0.0, help="Adaptive threshold (0 = automático: 0.03 GPU / 0.05 CPU).")
    parser.add_argument("--out-dir", type=str, default="", help="Directorio de salida opcional para PNG y resumen.")
    raw = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    return parser.parse_args(raw)


def main() -> None:
    import bpy  # type: ignore

    cli = _parse_cli_args()
    if cli.view != 0 and not (1 <= cli.view <= len(EXPECTED_QA_CAMERAS)):
        raise ValueError(f"--view fuera de rango: {cli.view} (esperado 1..{len(EXPECTED_QA_CAMERAS)})")

    ver = check_blender_36()
    print(f"[qa_m3] Blender verificado: {ver[0]}.{ver[1]}.{ver[2]} LTS", flush=True)

    paths = module_paths("M3", ensure_dirs=True)
    builder_py = SCRIPT_DIR / "construir_macro_m3.py"
    contract_json = paths["analisis_json"]
    sig = compute_build_signature(builder_py, contract_json)

    env_out = os.environ.get("IUAC_QA_OUT_DIR", "").strip()
    if cli.out_dir.strip():
        out_dir = Path(cli.out_dir).resolve()
    elif env_out:
        out_dir = Path(env_out).resolve()
    else:
        out_dir = paths["renders_qa_dir"].resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    drive_blend = paths["blend_out"].resolve()
    current_blend = Path(bpy.data.filepath).resolve() if bpy.data.filepath else None
    current_sig = str(bpy.context.scene.get("m3_build_sig", ""))

    need_build = False if cli.skip_build else (
        not drive_blend.is_file()
        or current_blend is None
        or current_blend.name != drive_blend.name
        or current_sig != sig
    )

    if need_build:
        print(
            f"[qa_m3] Auto-construcción M3 activada | exists={drive_blend.is_file()} | "
            f"open={current_blend.name if current_blend else 'none'} | "
            f"sig_open={current_sig or 'none'} -> sig_new={sig}",
            flush=True,
        )
        bpy.ops.wm.read_factory_settings(use_empty=True)
        _trim_heap()
        import construir_macro_m3  # type: ignore

        local_tmp = Path("/content") / drive_blend.name if Path("/content").is_dir() else None
        build_args = argparse.Namespace(
            qa_render=False,
            samples=64,
            skip_append=False,
            strict=True,
        )
        t_bld = time.time()
        construir_macro_m3.build_scene(build_args, build_sig=sig, local_tmp_save=local_tmp)
        print(f"[qa_m3] Escena M3 construida y empaquetada en {time.time() - t_bld:.1f} s (sig={sig})", flush=True)
        if cli.build_only:
            print("[qa_m3] --build-only completado (sin renderizar ni degradar el .blend).", flush=True)
            return
        if local_tmp is not None and local_tmp.is_file():
            print(f"[qa_m3] Recarga limpia desde {local_tmp} para liberar heap temporal de build", flush=True)
            bpy.ops.wm.open_mainfile(filepath=str(local_tmp))
        _trim_heap()
    else:
        if cli.build_only:
            print(f"[qa_m3] --build-only: .blend M3 ya actualizado (sig={sig}): {current_blend}", flush=True)
            return
        if current_blend is None and drive_blend.is_file():
            print(f"[qa_m3] Abriendo .blend M3 actualizado: {drive_blend}", flush=True)
            bpy.ops.wm.open_mainfile(filepath=str(drive_blend))
            current_blend = drive_blend
        print(f"[qa_m3] Reutilizando .blend M3 actualizado (sig={sig}): {current_blend}", flush=True)
        _trim_heap()

    scene = bpy.context.scene
    # Detectar disponibilidad GPU vía configure_cycles_auto antes de fijar defaults CPU vs GPU
    backend, active_gpus = configure_cycles_auto(
        scene,
        samples=64,
        noise_threshold=0.03,
        res_x=1920,
        res_y=1080,
        res_percent=100,
        use_persistent_data=True,
    )
    is_cpu = backend == "CPU"
    req_rx, req_ry, req_samples, req_noise = 1920, 1080, 64, 0.03
    if not is_cpu and os.environ.get("IUAC_COLAB_GPU") == "1":
        req_path = out_dir / "render_request.json"
        if req_path.is_file():
            try:
                req_data = json.loads(req_path.read_text(encoding="utf-8"))
                preset_l = str(req_data.get("res_preset", "")).lower()
                if "1280x720" in preset_l or "hd" in preset_l:
                    req_rx, req_ry = 1280, 720
                rs = int(req_data.get("samples") or 0)
                if rs > 0:
                    req_samples = rs
                rn = float(req_data.get("noise_threshold") or 0.0)
                if rn > 0.0:
                    req_noise = rn
            except Exception:
                pass
    eff_rx = cli.res_x if cli.res_x > 0 else (960 if is_cpu else req_rx)
    eff_ry = cli.res_y if cli.res_y > 0 else (540 if is_cpu else req_ry)
    eff_samples = cli.samples if cli.samples > 0 else (24 if is_cpu else req_samples)
    eff_noise = cli.noise_threshold if cli.noise_threshold > 0.0 else (0.05 if is_cpu else req_noise)

    # Overrides SOLO en memoria (NUNCA se guarda el .blend después de esto)
    scene.render.resolution_x = int(eff_rx)
    scene.render.resolution_y = int(eff_ry)
    scene.render.resolution_percentage = 100
    scene.cycles.samples = int(eff_samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = float(eff_noise)
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO" if is_cpu else "RGB_ALBEDO_NORMAL"
    scene.render.use_persistent_data = False if is_cpu else True
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = 1
    scene.render.simplify_subdivision_render = 1
    scene.cycles.texture_limit = "2048"
    scene.cycles.texture_limit_render = "2048"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 6

    packed_bytes = sum(
        len(img.packed_file.data)
        for img in bpy.data.images
        if getattr(img, "packed_file", None) is not None and img.packed_file.data is not None
    )
    print(
        f"[qa_m3] Config en memoria: backend={backend} | {eff_rx}x{eff_ry} | "
        f"samples={eff_samples} | noise={eff_noise} | denoiser=OIDN({scene.cycles.denoising_input_passes}) | "
        f"persistent={scene.render.use_persistent_data} | images={len(bpy.data.images)} | "
        f"packed={packed_bytes / (1024 * 1024):.1f} MB",
        flush=True,
    )
    _log_mem("pre_render")

    missing = [name for name in EXPECTED_QA_CAMERAS if name not in bpy.data.objects]
    if missing:
        raise RuntimeError(f"Faltan cámaras QA M3 en el .blend: {missing}")

    from bpy.app.handlers import persistent  # type: ignore

    @persistent
    def _m3_oidn_handler(sc: Any, depsgraph: Any = None) -> None:
        # Fuerza OPENIMAGEDENOISE (RGB_ALBEDO en CPU VM, RGB_ALBEDO_NORMAL en GPU Colab)
        sc.cycles.use_denoising = True
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
        sc.cycles.denoising_input_passes = "RGB_ALBEDO" if sc.cycles.device == "CPU" else "RGB_ALBEDO_NORMAL"

    selected_cams = (
        [(cli.view, EXPECTED_QA_CAMERAS[cli.view - 1])]
        if cli.view > 0
        else list(enumerate(EXPECTED_QA_CAMERAS, start=1))
    )

    orig_cam = scene.camera
    new_timings: list[dict[str, Any]] = []
    t_total_0 = time.time()

    bpy.app.handlers.render_init.append(_m3_oidn_handler)
    bpy.app.handlers.render_pre.append(_m3_oidn_handler)
    try:
        for idx, cam_name in selected_cams:
            cam_obj = bpy.data.objects[cam_name]
            if cam_obj.name not in scene.objects:
                scene.collection.objects.link(cam_obj)
            out_name = CAMERA_FILENAMES[cam_name]
            out_png = out_dir / out_name
            scene.camera = cam_obj
            scene.render.filepath = str(out_png)
            print(f"[qa_m3] [{idx}/{len(EXPECTED_QA_CAMERAS)}] Renderizando {cam_name} -> {out_name}", flush=True)
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            dt = round(time.time() - t0, 2)
            sz = out_png.stat().st_size if out_png.is_file() else 0
            print(f"[qa_m3]   -> OK en {dt:.2f} s ({sz / 1024:.1f} KB)", flush=True)
            _log_mem(f"post_cam_{idx}")
            new_timings.append(
                {
                    "camera": cam_name,
                    "file": out_name,
                    "seconds": dt,
                    "size_bytes": sz,
                }
            )
    finally:
        for hlist in (bpy.app.handlers.render_init, bpy.app.handlers.render_pre):
            if _m3_oidn_handler in hlist:
                hlist.remove(_m3_oidn_handler)
        scene.camera = orig_cam

    summary_path = out_dir / "qa_render_summary.json"
    merged_by_cam: dict[str, dict[str, Any]] = {}
    if cli.view > 0 and summary_path.is_file():
        try:
            prev = json.loads(summary_path.read_text(encoding="utf-8"))
            if (
                prev.get("build_sig") == current_sig
                and prev.get("resolution_x") == scene.render.resolution_x
                and prev.get("resolution_y") == scene.render.resolution_y
                and prev.get("samples") == scene.cycles.samples
                and prev.get("backend") == backend
            ):
                for item in prev.get("timings") or []:
                    if isinstance(item, dict) and item.get("camera"):
                        merged_by_cam[str(item["camera"])] = item
        except Exception:
            merged_by_cam = {}
    for item in new_timings:
        merged_by_cam[item["camera"]] = item

    ordered_timings = [merged_by_cam[c] for c in EXPECTED_QA_CAMERAS if c in merged_by_cam]
    ordered_files = [it["file"] for it in ordered_timings]
    total_sec = round(sum(float(it.get("seconds", 0.0)) for it in ordered_timings), 2) if cli.view > 0 else round(time.time() - t_total_0, 2)

    summary = {
        "mode": "CPU_LOCAL_PER_VIEW" if (is_cpu and cli.view > 0) else ("CPU_LOCAL" if is_cpu else "SCRIPT_MODULO"),
        "modulo": "M3",
        "build_sig": current_sig if cli.skip_build else sig,
        "rebuilt": need_build,
        "blender_version": ".".join(str(v) for v in bpy.app.version),
        "backend": backend,
        "gpus": active_gpus,
        "blend_filepath": str(current_blend if (cli.skip_build and current_blend) else drive_blend),
        "blend_size_bytes": drive_blend.stat().st_size if drive_blend.is_file() else 0,
        "out_dir": str(out_dir),
        "resolution_x": scene.render.resolution_x,
        "resolution_y": scene.render.resolution_y,
        "resolution_percentage": scene.render.resolution_percentage,
        "samples": scene.cycles.samples,
        "noise_threshold": scene.cycles.adaptive_threshold,
        "denoising_input_passes": scene.cycles.denoising_input_passes,
        "use_persistent_data": scene.render.use_persistent_data,
        "texture_limit_render": scene.cycles.texture_limit_render,
        "packed_images_count": len(bpy.data.images),
        "packed_images_bytes": packed_bytes,
        "camera_count": len(ordered_timings),
        "total_seconds": total_sec,
        "rendered_files": ordered_files,
        "timings": ordered_timings,
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[qa_m3] Resumen guardado ({len(ordered_timings)}/13 vistas): {summary_path}", flush=True)


if __name__ == "__main__":
    main()
