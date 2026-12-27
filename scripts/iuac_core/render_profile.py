"""Perfil único de render Blender 4.5.9 LTS + AgX + Cycles GPU + OIDN y verificación PNG.

Regla estricta:
- Cycles GPU usa `OPTIX` (fallback `CUDA`, y `CPU` solo si no hay GPU NVIDIA).
- El denoiser obligatorio es `OPENIMAGEDENOISE` (`RGB_ALBEDO_NORMAL`, `ACCURATE`).
- El uso de denoiser `OPTIX` está **explícitamente prohibido** (provoca frames negros en T4).
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

BLENDER_RENDER_VERSION: str = "4.5.9"
VIEW_TRANSFORM: str = "AgX"
VIEW_LOOK: str = "AgX - Medium High Contrast"
DENOISER: str = "OPENIMAGEDENOISE"
DENOISING_INPUT_PASSES: str = "RGB_ALBEDO_NORMAL"
DENOISING_PREFILTER: str = "ACCURATE"
FORBIDDEN_DENOISERS: tuple[str, ...] = ("OPTIX",)


def get_system_ram_gb() -> float | None:
    """Lee la memoria RAM total del sistema en GiB desde `/proc/meminfo` (Linux/Colab)."""
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        return None
    try:
        for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("MemTotal:"):
                parts = line.split()
                if len(parts) >= 2:
                    return round(int(parts[1]) / (1024.0 * 1024.0), 2)
    except OSError:
        return None
    return None


def apply_render_profile(
    bpy_module: Any = None,
    scene: Any = None,
    *,
    samples: int = 48,
    adaptive_threshold: float = 0.02,
    res_x: int | None = None,
    res_y: int | None = None,
    res_percent: int = 100,
    max_bounces: int = 8,
    texture_limit: str = "1024",
    tile_size: int = 512,
    simplify_subdiv: int = 0,
    view_transform: str = VIEW_TRANSFORM,
    look: str = VIEW_LOOK,
    exposure: float = 0.0,
    gamma: float = 1.0,
    denoiser: str = DENOISER,
) -> dict[str, Any]:
    """Aplica el perfil oficial AgX + Cycles GPU (OPTIX/CUDA) + OPENIMAGEDENOISE sobre una escena."""
    den_upper = str(denoiser).strip().upper()
    if den_upper in FORBIDDEN_DENOISERS:
        raise ValueError(
            f"Denoiser '{denoiser}' prohibido en Planos IUAC (causa frames negros en T4). "
            f"Usa '{DENOISER}'."
        )

    if bpy_module is None:
        import bpy as bpy_module  # type: ignore[no-redef]

    target_scene = scene if scene is not None else bpy_module.context.scene
    prefs = bpy_module.context.preferences
    cycles_addon = prefs.addons.get("cycles")
    selected_backend = "CPU"
    active_gpus: list[str] = []

    if cycles_addon is not None:
        cprefs = cycles_addon.preferences
        for backend in ("OPTIX", "CUDA"):
            try:
                cprefs.compute_device_type = backend
                cprefs.get_devices()
            except Exception:
                continue
            gpu_devices = [d for d in cprefs.devices if getattr(d, "type", "") != "CPU"]
            if not gpu_devices:
                continue
            for dev in cprefs.devices:
                is_cpu = getattr(dev, "type", "") == "CPU"
                dev.use = not is_cpu
                if not is_cpu:
                    active_gpus.append(f"{dev.name} ({dev.type})")
            selected_backend = backend
            break

        if not active_gpus:
            try:
                cprefs.compute_device_type = "NONE"
                cprefs.get_devices()
                for dev in cprefs.devices:
                    dev.use = getattr(dev, "type", "") == "CPU"
            except Exception:
                pass

    target_scene.render.engine = "CYCLES"
    target_scene.cycles.device = "GPU" if active_gpus else "CPU"
    target_scene.cycles.samples = max(1, int(samples))
    target_scene.cycles.use_adaptive_sampling = True
    target_scene.cycles.adaptive_threshold = max(0.0001, float(adaptive_threshold))
    target_scene.cycles.max_bounces = max(1, int(max_bounces))
    target_scene.cycles.diffuse_bounces = min(4, target_scene.cycles.max_bounces)
    target_scene.cycles.glossy_bounces = min(4, target_scene.cycles.max_bounces)
    target_scene.cycles.transmission_bounces = min(6, target_scene.cycles.max_bounces)
    target_scene.cycles.transparent_max_bounces = 12
    if hasattr(target_scene.cycles, "volume_bounces"):
        target_scene.cycles.volume_bounces = 0
    if hasattr(target_scene.cycles, "use_light_tree"):
        target_scene.cycles.use_light_tree = True

    target_scene.cycles.use_denoising = True
    target_scene.cycles.denoiser = den_upper
    target_scene.cycles.denoising_input_passes = DENOISING_INPUT_PASSES
    if hasattr(target_scene.cycles, "denoising_prefilter"):
        target_scene.cycles.denoising_prefilter = DENOISING_PREFILTER
    if hasattr(target_scene.cycles, "denoising_use_gpu"):
        app_ver = getattr(bpy_module.app, "version", (0, 0, 0))
        target_scene.cycles.denoising_use_gpu = bool(active_gpus and app_ver >= (4, 1, 0))

    if hasattr(target_scene.cycles, "texture_limit_render"):
        target_scene.cycles.texture_limit_render = str(texture_limit)
    if hasattr(target_scene.cycles, "use_auto_tile"):
        target_scene.cycles.use_auto_tile = True
    if hasattr(target_scene.cycles, "tile_size"):
        target_scene.cycles.tile_size = int(tile_size)

    target_scene.render.use_simplify = True
    target_scene.render.simplify_subdivision_render = int(simplify_subdiv)

    ram_gb = get_system_ram_gb()
    low_ram = ram_gb is not None and ram_gb < 20.0
    target_scene.render.use_persistent_data = not low_ram

    if res_x and int(res_x) > 0:
        target_scene.render.resolution_x = int(res_x)
    if res_y and int(res_y) > 0:
        target_scene.render.resolution_y = int(res_y)
    target_scene.render.resolution_percentage = max(1, min(100, int(res_percent)))

    target_scene.view_settings.view_transform = view_transform
    try:
        target_scene.view_settings.look = look
    except Exception:
        target_scene.view_settings.look = "None"
    target_scene.view_settings.exposure = float(exposure)
    target_scene.view_settings.gamma = float(gamma)

    return {
        "backend": selected_backend,
        "device": target_scene.cycles.device,
        "gpus": active_gpus,
        "denoiser": target_scene.cycles.denoiser,
        "denoising_input_passes": target_scene.cycles.denoising_input_passes,
        "view_transform": target_scene.view_settings.view_transform,
        "look": target_scene.view_settings.look,
        "gamma": target_scene.view_settings.gamma,
        "samples": target_scene.cycles.samples,
        "ram_gb": ram_gb,
        "use_persistent_data": target_scene.render.use_persistent_data,
    }


def verify_rendered_png(
    path: str | os.PathLike[str],
    *,
    min_luma: float = 5.0,
    max_luma: float = 250.0,
    max_magenta_pct: float = 0.1,
) -> dict[str, Any]:
    """Inspecciona un PNG renderizado en < 0.2 s y detecta frames negros, quemados o magenta.

    Retorna dict estructurado con `ok`, `error_code`, `errors`, `mean_luma`, `magenta_pct`, etc.
    """
    t0 = time.perf_counter()
    p = Path(path)
    if not p.is_file() or p.stat().st_size == 0:
        return {
            "ok": False,
            "error_code": "ERR_MISSING_OR_EMPTY",
            "errors": [f"Archivo inexistente o vacío: {p}"],
            "path": str(p),
            "width": 0,
            "height": 0,
            "size_bytes": 0,
            "mean_luma": 0.0,
            "magenta_pct": 0.0,
            "elapsed_s": round(time.perf_counter() - t0, 4),
        }

    size_bytes = p.stat().st_size
    from PIL import Image

    with Image.open(p) as im:
        width, height = im.size
        rgb_im = im.convert("RGB")
        # Submuestreo ligero solo para imágenes gigantes (>2K) manteniendo exactitud <0.2 s
        if width * height > 2048 * 1152:
            rgb_im.thumbnail((1280, 720))

        try:
            import numpy as np

            arr = np.asarray(rgb_im, dtype=np.uint8)
            r = arr[:, :, 0].astype(np.float32)
            g = arr[:, :, 1].astype(np.float32)
            b = arr[:, :, 2].astype(np.float32)
            mean_luma = float((0.2126 * r + 0.7152 * g + 0.0722 * b).mean())
            magenta_mask = (r >= 220.0) & (g <= 35.0) & (b >= 200.0) & (np.abs(r - b) <= 40.0)
            magenta_pct = float(magenta_mask.mean() * 100.0)
        except ImportError:
            pixels = list(rgb_im.get_flattened_data() if hasattr(rgb_im, "get_flattened_data") else rgb_im.getdata())
            total = max(1, len(pixels))
            luma_sum = 0.0
            mag_count = 0
            for rv, gv, bv in pixels:
                luma_sum += 0.2126 * rv + 0.7152 * gv + 0.0722 * bv
                if rv >= 220 and gv <= 35 and bv >= 200 and abs(rv - bv) <= 40:
                    mag_count += 1
            mean_luma = luma_sum / total
            magenta_pct = (mag_count / total) * 100.0

    errors: list[str] = []
    codes: list[str] = []
    if mean_luma < min_luma:
        codes.append("ERR_BLACK_FRAME")
        errors.append(f"Frame negro detectado (mean_luma={mean_luma:.2f} < {min_luma}).")
    if mean_luma > max_luma:
        codes.append("ERR_OVEREXPOSED_FRAME")
        errors.append(f"Frame quemado detectado (mean_luma={mean_luma:.2f} > {max_luma}).")
    if magenta_pct > max_magenta_pct:
        codes.append("ERR_MAGENTA_TEXTURE")
        errors.append(
            f"Textura rota magenta detectada (magenta_pct={magenta_pct:.3f}% > {max_magenta_pct}%)."
        )

    return {
        "ok": len(errors) == 0,
        "error_code": "OK" if not codes else "|".join(codes),
        "errors": errors,
        "path": str(p),
        "width": width,
        "height": height,
        "size_bytes": size_bytes,
        "mean_luma": round(mean_luma, 3),
        "magenta_pct": round(magenta_pct, 4),
        "elapsed_s": round(time.perf_counter() - t0, 4),
    }


__all__ = [
    "BLENDER_RENDER_VERSION",
    "VIEW_TRANSFORM",
    "VIEW_LOOK",
    "DENOISER",
    "DENOISING_INPUT_PASSES",
    "DENOISING_PREFILTER",
    "FORBIDDEN_DENOISERS",
    "get_system_ram_gb",
    "apply_render_profile",
    "verify_rendered_png",
]
