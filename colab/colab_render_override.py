"""
colab/colab_render_override.py

Script auxiliar ejecutado en Google Colab mediante `--python` antes de renderizar:
1. Configura Cycles GPU con OPTIX y fallback automático a CUDA.
2. Habilita todas las GPUs detectadas y deshabilita la CPU si hay al menos una GPU activa.
3. Sobrescribe resolución, muestras, umbral de ruido y ruta de salida según variables de entorno
   (`RENDER_MODE`, `RES_PERCENT`, `SAMPLES`, `NOISE_THRESHOLD`, `OUTPUT_PATTERN`) sin modificar
   el archivo `.blend` original en disco.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import bpy


MODE_DEFAULTS = {
    "PREVIEW": {
        "res_percent": 50,
        "samples": 32,
        "noise_threshold": 0.05,
        "use_overwrite": True,
        "use_placeholder": False,
    },
    "FINAL": {
        "res_percent": 100,
        "samples": 128,
        "noise_threshold": 0.02,
        "use_overwrite": False,
        "use_placeholder": True,
    },
}


def configure_cycles_gpu() -> tuple[str, list[str]]:
    """
    Habilita OPTIX con fallback a CUDA y activa todas las GPUs detectadas.
    Desactiva la CPU cuando existe al menos una GPU activa.
    """
    prefs = bpy.context.preferences
    cycles_addon = prefs.addons.get("cycles")
    if cycles_addon is None:
        raise RuntimeError("El addon 'cycles' no está disponible en esta instalación de Blender.")

    cycles_prefs = cycles_addon.preferences
    selected_backend = None
    active_gpus: list[str] = []

    for backend in ("OPTIX", "CUDA"):
        try:
            cycles_prefs.compute_device_type = backend
            cycles_prefs.get_devices()
        except Exception as exc:
            print(f"[colab_override] Backend {backend} no disponible ({exc}); probando siguiente...")
            continue

        gpu_devices = [d for d in cycles_prefs.devices if d.type != "CPU"]
        if not gpu_devices:
            print(f"[colab_override] Backend {backend} sin GPUs detectadas.")
            continue

        for device in cycles_prefs.devices:
            if device.type == "CPU":
                device.use = False
            else:
                device.use = True
                active_gpus.append(f"{device.name} ({device.type})")

        selected_backend = backend
        break

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"

    if selected_backend and active_gpus:
        scene.cycles.device = "GPU"
        print(f"[colab_override] Cycles GPU activo -> {selected_backend}: {', '.join(active_gpus)}")
        return selected_backend, active_gpus

    # Fallback de emergencia si se ejecuta sin GPU disponible
    cycles_prefs.compute_device_type = "NONE"
    cycles_prefs.get_devices()
    for device in cycles_prefs.devices:
        device.use = device.type == "CPU"
    scene.cycles.device = "CPU"
    print("[AVISO] No se detectaron GPUs OPTIX/CUDA; usando CPU.", file=sys.stderr)
    return "CPU", []


def parse_env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return int(raw)


def parse_env_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return float(raw)


def apply_render_overrides() -> None:
    """Lee variables de entorno y aplica overrides en memoria sobre la escena."""
    mode = os.environ.get("RENDER_MODE", "PREVIEW").strip().upper()
    if mode not in MODE_DEFAULTS:
        print(f"[AVISO] RENDER_MODE='{mode}' desconocido; usando PREVIEW.", file=sys.stderr)
        mode = "PREVIEW"

    defaults = MODE_DEFAULTS[mode]
    res_percent = parse_env_int("RES_PERCENT", defaults["res_percent"])
    samples = parse_env_int("SAMPLES", defaults["samples"])
    noise_threshold = parse_env_float("NOISE_THRESHOLD", defaults["noise_threshold"])

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    res_x = parse_env_int("RES_X", 0)
    res_y = parse_env_int("RES_Y", 0)
    if res_x > 0 and res_y > 0:
        scene.render.resolution_x = res_x
        scene.render.resolution_y = res_y
    scene.render.resolution_percentage = max(1, min(100, res_percent))

    scene.cycles.samples = max(1, samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = max(0.0001, noise_threshold)
    min_samples = parse_env_int("MIN_SAMPLES", 16)
    if hasattr(scene.cycles, "adaptive_min_samples"):
        scene.cycles.adaptive_min_samples = min(max(1, min_samples), scene.cycles.samples)
    scene.cycles.use_animated_seed = True
    pixel_filter = os.environ.get("PIXEL_FILTER", "BLACKMAN_HARRIS").strip() or "BLACKMAN_HARRIS"
    filter_width = parse_env_float("FILTER_WIDTH", 1.05)
    if hasattr(scene.cycles, "pixel_filter_type"):
        scene.cycles.pixel_filter_type = pixel_filter
    if hasattr(scene.cycles, "filter_width"):
        scene.cycles.filter_width = max(0.5, min(3.0, filter_width))
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 12
    if hasattr(scene.cycles, "volume_bounces"):
        scene.cycles.volume_bounces = 0
    scene.cycles.use_light_tree = (os.environ.get("LIGHT_TREE", "1").strip() != "0")
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    if hasattr(scene.cycles, "denoising_prefilter"):
        scene.cycles.denoising_prefilter = "ACCURATE"
    if hasattr(scene.cycles, "denoising_use_gpu"):
        scene.cycles.denoising_use_gpu = (bpy.app.version >= (4, 1, 0))
    try:
        scene.view_settings.view_transform = os.environ.get("VIEW_TRANSFORM", "AgX").strip() or "AgX"
        try:
            scene.view_settings.look = os.environ.get("VIEW_LOOK", "AgX - Medium High Contrast").strip()
        except Exception:
            scene.view_settings.look = "None"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    scene.render.use_persistent_data = True

    scene.render.image_settings.file_format = "PNG"
    scene.render.use_overwrite = defaults["use_overwrite"]
    scene.render.use_placeholder = defaults["use_placeholder"]

    output_pattern = os.environ.get("OUTPUT_PATTERN", "").strip()
    if output_pattern:
        out_path = Path(output_pattern)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(out_path)

    print(
        f"[colab_override] Modo={mode} | Res={scene.render.resolution_percentage}% "
        f"({scene.render.resolution_x}x{scene.render.resolution_y}) | "
        f"Samples={scene.cycles.samples} | NoiseThreshold={scene.cycles.adaptive_threshold} | "
        f"Filter={getattr(scene.cycles, 'filter_width', 'N/A')} | LightTree={scene.cycles.use_light_tree} | "
        f"PersistentData={scene.render.use_persistent_data} | "
        f"Overwrite={scene.render.use_overwrite} | Placeholder={scene.render.use_placeholder} | "
        f"Salida={scene.render.filepath}"
    )


def main() -> None:
    major, minor, patch = bpy.app.version
    print(f"[colab_override] Blender {major}.{minor}.{patch}")
    configure_cycles_gpu()
    apply_render_overrides()


if __name__ == "__main__":
    main()
