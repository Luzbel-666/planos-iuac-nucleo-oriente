"""
colab/colab_qa_multicam.py

Runner headless multi-cámara de QA para Google Colab (GPU NVIDIA A100 / L4 / T4)
en Blender 3.6.23 LTS. Nunca modifica ni sobrescribe el archivo `.blend` original.

Modos:
  - AUTO_CAMARAS (default): detecta automáticamente todas las cámaras de la escena,
    renderiza cada una en PNG dentro de `--out-dir` y escribe `qa_render_summary.json`.
  - SCRIPT_MODULO: ejecuta el script `qa_render_m<X>.py` del colaborador forzando
    Cycles GPU (OPTIX -> CUDA), OPENIMAGEDENOISE y `use_persistent_data=True` antes
    de cada render mediante handlers persistentes (`render_init` y `render_pre`).

Ejemplo de ejecución:
    blender -b /content/escena.blend --python-exit-code 1 --python colab/colab_qa_multicam.py -- \
        --mode AUTO_CAMARAS --out-dir "/content/drive/MyDrive/Planos IUAC/renders/trabajo/M1_qa" \
        --samples 64 --noise-threshold 0.03
"""
from __future__ import annotations

import argparse
import json
import os
import re
import runpy
import sys
import time
from pathlib import Path
from typing import Any

import bpy
from bpy.app.handlers import persistent


def sanitize_filename(name: str) -> str:
    """Convierte el nombre de una cámara en un nombre de archivo seguro."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip())
    cleaned = cleaned.strip("._-")
    return cleaned or "camera"


def configure_cycles_gpu(scene: Any = None) -> tuple[str, list[str]]:
    """
    Habilita OPTIX con fallback a CUDA y activa todas las GPUs detectadas.
    Desactiva la CPU cuando existe al menos una GPU activa.
    """
    prefs = bpy.context.preferences
    cycles_addon = prefs.addons.get("cycles")
    if cycles_addon is None:
        raise RuntimeError("El addon 'cycles' no está disponible en esta instalación de Blender.")

    cycles_prefs = cycles_addon.preferences
    selected_backend: str | None = None
    active_gpus: list[str] = []

    for backend in ("OPTIX", "CUDA"):
        try:
            cycles_prefs.compute_device_type = backend
            cycles_prefs.get_devices()
        except Exception as exc:
            print(f"[colab_qa] Backend {backend} no disponible ({exc}); probando siguiente...")
            continue

        gpu_devices = [d for d in cycles_prefs.devices if d.type != "CPU"]
        if not gpu_devices:
            print(f"[colab_qa] Backend {backend} sin GPUs detectadas.")
            continue

        for device in cycles_prefs.devices:
            if device.type == "CPU":
                device.use = False
            else:
                device.use = True
                active_gpus.append(f"{device.name} ({device.type})")

        selected_backend = backend
        break

    target_scene = scene if scene is not None else bpy.context.scene
    target_scene.render.engine = "CYCLES"

    if selected_backend and active_gpus:
        target_scene.cycles.device = "GPU"
        print(f"[colab_qa] Cycles GPU activo -> {selected_backend}: {', '.join(active_gpus)}")
        return selected_backend, active_gpus

    # Fallback de emergencia (solo si no hay GPU NVIDIA disponible)
    cycles_prefs.compute_device_type = "NONE"
    cycles_prefs.get_devices()
    for device in cycles_prefs.devices:
        device.use = device.type == "CPU"
    target_scene.cycles.device = "CPU"
    print(
        "[AVISO] No se detectaron GPUs OPTIX/CUDA; usando CPU. "
        "En Google Colab activa Entorno de ejecución -> GPU A100.",
        file=sys.stderr,
    )
    return "CPU", []


def get_system_ram_gb() -> float | None:
    """Lee MemTotal desde /proc/meminfo en Linux (devuelve None en Windows/otros)."""
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        return None
    try:
        for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("MemTotal:"):
                parts = line.split()
                if len(parts) >= 2:
                    return round(int(parts[1]) / (1024 * 1024), 2)
    except Exception:
        return None
    return None


def apply_cycles_quality(
    scene: Any,
    *,
    backend: str,
    res_x: int = 0,
    res_y: int = 0,
    res_percent: int | None = None,
    samples: int | None = None,
    noise_threshold: float | None = None,
    use_persistent_data: bool = True,
    low_ram: bool = False,
) -> None:
    """Aplica parámetros de Cycles GPU, denoiser y resolución sin guardar el `.blend`."""
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU" if backend in ("OPTIX", "CUDA") else "CPU"

    if res_x and res_x > 0 and res_y and res_y > 0:
        scene.render.resolution_x = int(res_x)
        scene.render.resolution_y = int(res_y)
    if res_percent is not None and res_percent > 0:
        scene.render.resolution_percentage = max(1, min(100, int(res_percent)))

    if samples is not None and samples > 0:
        scene.cycles.samples = max(1, int(samples))
    scene.cycles.use_adaptive_sampling = True
    if noise_threshold is not None and noise_threshold > 0:
        scene.cycles.adaptive_threshold = max(0.0001, float(noise_threshold))

    scene.cycles.use_denoising = True
    if backend == "OPTIX" and low_ram:
        try:
            scene.cycles.denoiser = "OPTIX"
            scene.cycles.denoising_input_passes = "RGB_ALBEDO"
        except Exception:
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
            scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    else:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"

    scene.render.use_persistent_data = False if low_ram else bool(use_persistent_data)
    if low_ram:
        scene.render.use_simplify = True
        try:
            scene.cycles.texture_limit_render = "1024"
        except Exception:
            pass
        try:
            scene.cycles.use_auto_tile = True
            scene.cycles.tile_size = 512
        except Exception:
            pass
    scene.render.image_settings.file_format = "PNG"


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    script_args = argv[argv.index("--") + 1 :] if "--" in argv else []

    parser = argparse.ArgumentParser(description="QA Multi-Cámara Cycles GPU para Google Colab.")
    parser.add_argument(
        "--mode",
        choices=("AUTO_CAMARAS", "SCRIPT_MODULO"),
        default=os.environ.get("QA_MODE", "AUTO_CAMARAS").strip().upper() or "AUTO_CAMARAS",
    )
    parser.add_argument(
        "--out-dir",
        default=os.environ.get("QA_OUT_DIR", "").strip(),
        help="Carpeta destino para los PNG de QA.",
    )
    parser.add_argument(
        "--camera-filter",
        default=os.environ.get("QA_CAMERA_FILTER", "").strip(),
        help="Subcadena opcional (insensible a mayúsculas) para filtrar cámaras.",
    )
    parser.add_argument("--res-x", type=int, default=int(os.environ.get("QA_RES_X", "0") or "0"))
    parser.add_argument("--res-y", type=int, default=int(os.environ.get("QA_RES_Y", "0") or "0"))
    parser.add_argument(
        "--res-percent",
        type=int,
        default=int(os.environ.get("QA_RES_PERCENT", "100") or "100"),
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=int(os.environ.get("QA_SAMPLES", "64") or "64"),
    )
    parser.add_argument(
        "--noise-threshold",
        type=float,
        default=float(os.environ.get("QA_NOISE_THRESHOLD", "0.03") or "0.03"),
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        default=os.environ.get("QA_SKIP_EXISTING", "").strip().lower() in ("1", "true", "yes"),
    )
    parser.add_argument(
        "--script",
        default=os.environ.get("QA_SCRIPT", "").strip(),
        help="Ruta al script qa_render_m<X>.py para modo SCRIPT_MODULO.",
    )
    parser.add_argument(
        "--override-samples",
        type=int,
        default=int(os.environ.get("QA_OVERRIDE_SAMPLES", "0") or "0"),
        help="En SCRIPT_MODULO, sobrescribe muestras si > 0 (0 = respetar script).",
    )
    parser.add_argument(
        "--override-res-percent",
        type=int,
        default=int(os.environ.get("QA_OVERRIDE_RES_PERCENT", "0") or "0"),
        help="En SCRIPT_MODULO, sobrescribe porcentaje de resolución si > 0 (0 = respetar script).",
    )
    parser.add_argument(
        "--override-res-x",
        type=int,
        default=int(os.environ.get("QA_OVERRIDE_RES_X", "0") or "0"),
        help="En SCRIPT_MODULO, sobrescribe resolution_x si > 0 junto con --override-res-y.",
    )
    parser.add_argument(
        "--override-res-y",
        type=int,
        default=int(os.environ.get("QA_OVERRIDE_RES_Y", "0") or "0"),
        help="En SCRIPT_MODULO, sobrescribe resolution_y si > 0 junto con --override-res-x.",
    )
    return parser.parse_args(script_args)


def run_auto_camaras(args: argparse.Namespace) -> None:
    if not args.out_dir:
        raise ValueError("El modo AUTO_CAMARAS requiere --out-dir.")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    scene = bpy.context.scene
    backend, active_gpus = configure_cycles_gpu(scene)
    ram_gb = get_system_ram_gb()
    low_ram = ram_gb is not None and ram_gb < 20.0
    apply_cycles_quality(
        scene,
        backend=backend,
        res_x=args.res_x,
        res_y=args.res_y,
        res_percent=args.res_percent,
        samples=args.samples,
        noise_threshold=args.noise_threshold,
        use_persistent_data=True,
        low_ram=low_ram,
    )
    ram_label = f"{ram_gb:.1f} GB" if ram_gb is not None else "N/A"
    print(
        f"[colab_qa] RAM={ram_label} | low_ram={low_ram} | "
        f"denoiser={scene.cycles.denoiser} ({scene.cycles.denoising_input_passes}) | "
        f"persistent_data={scene.render.use_persistent_data}"
    )

    all_cameras = sorted(
        (obj for obj in scene.objects if obj.type == "CAMERA"),
        key=lambda obj: obj.name.lower(),
    )
    if not all_cameras:
        all_cameras = sorted(
            (obj for obj in bpy.data.objects if obj.type == "CAMERA"),
            key=lambda obj: obj.name.lower(),
        )
    if not all_cameras:
        raise RuntimeError("No se encontraron objetos de tipo CAMERA en el archivo .blend.")

    cam_filter = args.camera_filter.strip().lower()
    if cam_filter:
        selected_cameras = [c for c in all_cameras if cam_filter in c.name.lower()]
        if not selected_cameras:
            print(
                f"[AVISO] Filtro '{args.camera_filter}' no coincidió con ninguna cámara; "
                f"se renderizarán las {len(all_cameras)} cámaras disponibles.",
                file=sys.stderr,
            )
            selected_cameras = all_cameras
    else:
        selected_cameras = all_cameras

    orig_camera = scene.camera
    orig_overwrite = scene.render.use_overwrite
    orig_placeholder = scene.render.use_placeholder
    scene.render.use_overwrite = not args.skip_existing
    scene.render.use_placeholder = False

    print(
        f"[colab_qa] AUTO_CAMARAS | Cámaras={len(selected_cameras)} | "
        f"Res={scene.render.resolution_x}x{scene.render.resolution_y} ({scene.render.resolution_percentage}%) | "
        f"Samples={scene.cycles.samples} | Noise={scene.cycles.adaptive_threshold} | Out={out_dir}"
    )

    t_total_0 = time.time()
    timings: list[dict[str, Any]] = []
    rendered_files: list[str] = []
    used_stems: dict[str, int] = {}

    try:
        for idx, cam in enumerate(selected_cameras, start=1):
            base_stem = sanitize_filename(cam.name)
            count = used_stems.get(base_stem, 0)
            used_stems[base_stem] = count + 1
            stem = base_stem if count == 0 else f"{base_stem}_{count + 1}"
            out_png = out_dir / f"{stem}.png"

            if args.skip_existing and out_png.is_file() and out_png.stat().st_size > 0:
                print(f"[colab_qa] [{idx}/{len(selected_cameras)}] Omitida (ya existe): {out_png.name}")
                timings.append(
                    {
                        "camera": cam.name,
                        "file": out_png.name,
                        "skipped": True,
                        "seconds": 0.0,
                        "size_bytes": out_png.stat().st_size,
                    }
                )
                rendered_files.append(out_png.name)
                continue

            if cam.name not in scene.objects:
                scene.collection.objects.link(cam)
            scene.camera = cam
            scene.render.filepath = str(out_png)
            print(f"[colab_qa] [{idx}/{len(selected_cameras)}] Renderizando cámara '{cam.name}' -> {out_png.name}")
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            dt = round(time.time() - t0, 2)
            size_bytes = out_png.stat().st_size if out_png.is_file() else 0
            print(f"[colab_qa]   -> OK en {dt:.2f} s ({size_bytes / 1024:.1f} KB)")
            timings.append(
                {
                    "camera": cam.name,
                    "file": out_png.name,
                    "skipped": False,
                    "seconds": dt,
                    "size_bytes": size_bytes,
                }
            )
            rendered_files.append(out_png.name)
    finally:
        scene.camera = orig_camera
        scene.render.use_overwrite = orig_overwrite
        scene.render.use_placeholder = orig_placeholder

    total_seconds = round(time.time() - t_total_0, 2)
    summary = {
        "mode": "AUTO_CAMARAS",
        "blender_version": ".".join(str(v) for v in bpy.app.version),
        "backend": backend,
        "gpus": active_gpus,
        "system_ram_gb": ram_gb,
        "low_ram_mode": low_ram,
        "denoiser": scene.cycles.denoiser,
        "use_persistent_data": scene.render.use_persistent_data,
        "blend_filepath": bpy.data.filepath,
        "out_dir": str(out_dir),
        "resolution_x": scene.render.resolution_x,
        "resolution_y": scene.render.resolution_y,
        "resolution_percentage": scene.render.resolution_percentage,
        "samples": scene.cycles.samples,
        "noise_threshold": scene.cycles.adaptive_threshold,
        "camera_filter": args.camera_filter,
        "camera_count": len(selected_cameras),
        "total_seconds": total_seconds,
        "rendered_files": rendered_files,
        "timings": timings,
    }
    summary_path = out_dir / "qa_render_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[colab_qa] Resumen guardado: {summary_path} | Total: {total_seconds:.2f} s")


def run_script_modulo(args: argparse.Namespace) -> None:
    if not args.script:
        raise ValueError("El modo SCRIPT_MODULO requiere --script.")

    script_path = Path(args.script).resolve()
    if not script_path.is_file():
        raise FileNotFoundError(f"No se encontró el script del módulo: {script_path}")

    out_dir = Path(args.out_dir).resolve() if args.out_dir else None
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)

    backend, active_gpus = configure_cycles_gpu(bpy.context.scene)
    ram_gb = get_system_ram_gb()
    low_ram = ram_gb is not None and ram_gb < 20.0
    override_samples = args.override_samples if args.override_samples > 0 else None
    override_res_percent = args.override_res_percent if args.override_res_percent > 0 else None
    override_res_x = args.override_res_x if args.override_res_x > 0 else 0
    override_res_y = args.override_res_y if args.override_res_y > 0 else 0

    @persistent
    def _enforce_gpu_handler(scene: Any, depsgraph: Any = None) -> None:
        # Si el script abrió otro .blend, asegurar preferencias de dispositivo GPU
        prefs = bpy.context.preferences
        cycles_addon = prefs.addons.get("cycles")
        if cycles_addon is not None and backend in ("OPTIX", "CUDA"):
            cp = cycles_addon.preferences
            if cp.compute_device_type != backend:
                cp.compute_device_type = backend
                cp.get_devices()
            for dev in cp.devices:
                dev.use = dev.type != "CPU"

        apply_cycles_quality(
            scene,
            backend=backend,
            res_x=override_res_x,
            res_y=override_res_y,
            res_percent=override_res_percent,
            samples=override_samples,
            noise_threshold=None,
            use_persistent_data=True,
            low_ram=low_ram,
        )

    bpy.app.handlers.render_init.append(_enforce_gpu_handler)
    bpy.app.handlers.render_pre.append(_enforce_gpu_handler)

    os.environ["IUAC_COLAB_GPU"] = "1"
    if bpy.data.filepath:
        os.environ["IUAC_LOCAL_BLEND"] = bpy.data.filepath
    if out_dir is not None:
        os.environ["IUAC_QA_OUT_DIR"] = str(out_dir)

    script_dir = str(script_path.parent)
    modulos_dir = str(script_path.parent.parent)
    for extra in (modulos_dir, script_dir):
        if extra not in sys.path:
            sys.path.insert(0, extra)

    ram_label = f"{ram_gb:.1f} GB" if ram_gb is not None else "N/A"
    print(
        f"[colab_qa] SCRIPT_MODULO | Script={script_path} | Backend={backend} | "
        f"GPUs={active_gpus or ['CPU']} | RAM={ram_label} | low_ram={low_ram} | "
        f"OverrideSamples={override_samples or 'script'} | "
        f"OverrideRes={override_res_x}x{override_res_y} | "
        f"OverrideResPercent={override_res_percent or 'script'}"
    )

    prev_argv = sys.argv[:]
    t0 = time.time()
    try:
        sys.argv = [str(script_path)]
        runpy.run_path(str(script_path), run_name="__main__")
    finally:
        sys.argv = prev_argv
        for hlist in (bpy.app.handlers.render_init, bpy.app.handlers.render_pre):
            if _enforce_gpu_handler in hlist:
                hlist.remove(_enforce_gpu_handler)

    print(f"[colab_qa] SCRIPT_MODULO finalizado en {time.time() - t0:.2f} s")


def main() -> None:
    major, minor, patch = bpy.app.version
    print(f"[colab_qa] Blender {major}.{minor}.{patch}")
    args = parse_args()
    if args.mode == "AUTO_CAMARAS":
        run_auto_camaras(args)
    else:
        run_script_modulo(args)


if __name__ == "__main__":
    main()
