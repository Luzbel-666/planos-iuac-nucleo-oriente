"""Perfil único de render Blender 4.5.9 LTS + AgX + Cycles GPU + OIDN, presets T4,
protocolo de fallback en dos rutas (`SWAP_NEW_T4` vs `ESCALATE_HIGHER_RAM_GPU`) y
verificación PNG de exposición/luma/magenta.

Regla estricta:
- Cycles GPU usa `OPTIX` (fallback sin pérdida a `CUDA` -> `CUDA + tile_size=256`).
- El denoiser obligatorio es `OPENIMAGEDENOISE` (`RGB_ALBEDO_NORMAL`, `ACCURATE`).
- El uso de denoiser `OPTIX` está **explícitamente prohibido** (provoca frames negros en T4).
- Prohibido degradar `128 spp`, `tex_limit = "OFF"`, `AgX`, resolución ni caer a `CPU`.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BLENDER_RENDER_VERSION: str = "4.5.9"
VIEW_TRANSFORM: str = "AgX"
VIEW_LOOK: str = "AgX - Medium High Contrast"
DENOISER: str = "OPENIMAGEDENOISE"
DENOISING_INPUT_PASSES: str = "RGB_ALBEDO_NORMAL"
DENOISING_PREFILTER: str = "ACCURATE"
FORBIDDEN_DENOISERS: tuple[str, ...] = ("OPTIX",)

# Escalera de reintentos sin pérdida visual en T4: (backend, tile_size_override, frustum_cull)
LOSSLESS_T4_RETRY_LADDER: tuple[tuple[str, int | None, bool], ...] = (
    ("OPTIX", None, True),
    ("CUDA", None, True),
    ("CUDA", 256, True),
)

PRESETS_T4: dict[str, dict[str, Any]] = {
    "HERO_4K_STILL": {
        "samples": 128,
        "use_adaptive_sampling": True,
        "adaptive_threshold": 0.010,
        "adaptive_min_samples": 32,
        "pixel_filter_type": "BLACKMAN_HARRIS",
        "filter_width": 1.00,
        "sample_clamp_direct": 0.0,
        "sample_clamp_indirect": 10.0,
        "caustics_reflective": False,
        "caustics_refractive": False,
        "blur_glossy": 0.5,
        "transparent_max_bounces": 16,
        "exterior_bounces": (10, 4, 5, 8, 0),
        "interior_bounces": (12, 6, 6, 10, 0),
        "texture_limit": "OFF",
        "denoiser": DENOISER,
        "use_animated_seed": True,
    },
    "VIDEO_T4_HQ": {
        "samples": 128,
        "use_adaptive_sampling": True,
        "adaptive_threshold": 0.015,
        "adaptive_min_samples": 24,
        "pixel_filter_type": "BLACKMAN_HARRIS",
        "filter_width": 1.00,
        "sample_clamp_direct": 0.0,
        "sample_clamp_indirect": 10.0,
        "caustics_reflective": False,
        "caustics_refractive": False,
        "blur_glossy": 0.5,
        "transparent_max_bounces": 16,
        "exterior_bounces": (10, 4, 5, 8, 0),
        "interior_bounces": (12, 6, 6, 10, 0),
        "texture_limit": "OFF",
        "denoiser": DENOISER,
        "use_animated_seed": True,
    },
    "QA_FAST_2K": {
        "samples": 48,
        "use_adaptive_sampling": True,
        "adaptive_threshold": 0.020,
        "adaptive_min_samples": 16,
        "pixel_filter_type": "BLACKMAN_HARRIS",
        "filter_width": 1.00,
        "sample_clamp_direct": 0.0,
        "sample_clamp_indirect": 10.0,
        "caustics_reflective": False,
        "caustics_refractive": False,
        "blur_glossy": 0.5,
        "transparent_max_bounces": 16,
        "exterior_bounces": (8, 4, 4, 6, 0),
        "interior_bounces": (10, 5, 5, 8, 0),
        "texture_limit": "OFF",
        "denoiser": DENOISER,
        "use_animated_seed": True,
    },
    "EXTERIOR_HERO_256": {
        "samples": 256,
        "use_adaptive_sampling": True,
        "adaptive_threshold": 0.008,
        "adaptive_min_samples": 48,
        "pixel_filter_type": "BLACKMAN_HARRIS",
        "filter_width": 1.00,
        "sample_clamp_direct": 0.0,
        "sample_clamp_indirect": 10.0,
        "caustics_reflective": False,
        "caustics_refractive": False,
        "blur_glossy": 0.5,
        "transparent_max_bounces": 16,
        "exterior_bounces": (10, 4, 5, 8, 0),
        "interior_bounces": (12, 6, 6, 10, 0),
        "texture_limit": "OFF",
        "denoiser": DENOISER,
        "use_animated_seed": True,
    },
    "INTERIOR_HERO_384": {
        "samples": 384,
        "use_adaptive_sampling": True,
        "adaptive_threshold": 0.006,
        "adaptive_min_samples": 48,
        "pixel_filter_type": "BLACKMAN_HARRIS",
        "filter_width": 1.00,
        "sample_clamp_direct": 0.0,
        "sample_clamp_indirect": 10.0,
        "caustics_reflective": False,
        "caustics_refractive": False,
        "blur_glossy": 0.5,
        "transparent_max_bounces": 16,
        "exterior_bounces": (10, 4, 5, 8, 0),
        "interior_bounces": (12, 6, 6, 10, 0),
        "texture_limit": "OFF",
        "denoiser": DENOISER,
        "use_animated_seed": True,
    },
    "INTERIOR_FLAGSHIP_512": {
        "samples": 512,
        "use_adaptive_sampling": True,
        "adaptive_threshold": 0.005,
        "adaptive_min_samples": 64,
        "pixel_filter_type": "BLACKMAN_HARRIS",
        "filter_width": 1.00,
        "sample_clamp_direct": 0.0,
        "sample_clamp_indirect": 10.0,
        "caustics_reflective": False,
        "caustics_refractive": False,
        "blur_glossy": 0.5,
        "transparent_max_bounces": 16,
        "exterior_bounces": (10, 4, 5, 8, 0),
        "interior_bounces": (12, 6, 6, 10, 0),
        "texture_limit": "OFF",
        "denoiser": DENOISER,
        "use_animated_seed": True,
    },
}

# Tiers oficiales Storyboard 2.0 (14 + 20 + 10 = 44 tomas 3D)
STORYBOARD_2_0_EXTERIOR_256: tuple[str, ...] = (
    "v1_5", "v2_1", "v2_2", "v2_3", "v2_4", "v2_5",
    "v4_2", "v4_3", "v6_7",
    "v7_1", "v7_2", "v7_3", "v7_4", "v7_5",
)
STORYBOARD_2_0_INTERIOR_384: tuple[str, ...] = (
    "v2_7", "v2_8",
    "v3_2", "v3_3", "v3_5", "v3_6",
    "v5_1", "v5_3", "v5_5", "v5_6", "v5_7", "v5_8", "v5_9", "v5_10", "v5_11", "v5_12", "v5_13",
    "v6_2", "v6_3", "v6_6",
)
STORYBOARD_2_0_FLAGSHIP_512: tuple[str, ...] = (
    "v2_6", "v3_1", "v3_4", "v3_7", "v4_1", "v5_2", "v5_4", "v6_1", "v6_4", "v6_5",
)
STORYBOARD_2_0_SHOT_TIERS: dict[str, str] = {
    **{sid: "EXTERIOR_HERO_256" for sid in STORYBOARD_2_0_EXTERIOR_256},
    **{sid: "INTERIOR_HERO_384" for sid in STORYBOARD_2_0_INTERIOR_384},
    **{sid: "INTERIOR_FLAGSHIP_512" for sid in STORYBOARD_2_0_FLAGSHIP_512},
}


def resolve_storyboard_quality(shot_id: str, quality_tier: str = "storyboard_2_0") -> dict[str, Any]:
    """Resuelve preset, samples y adaptive sampling para una toma del Storyboard."""
    tier_norm = str(quality_tier or "storyboard_2_0").strip().lower()
    sid_norm = str(shot_id or "").strip().lower()
    if tier_norm == "qa_128":
        preset_name = "HERO_4K_STILL"
    elif tier_norm in ("storyboard_2_0", "auto"):
        preset_name = STORYBOARD_2_0_SHOT_TIERS.get(sid_norm, "EXTERIOR_HERO_256")
    else:
        raise ValueError(
            f"quality_tier desconocido: {quality_tier!r}. Validos: 'auto', 'qa_128', 'storyboard_2_0'."
        )
    cfg = PRESETS_T4[preset_name]
    return {
        "preset": preset_name,
        "samples": int(cfg["samples"]),
        "adaptive_threshold": float(cfg["adaptive_threshold"]),
        "adaptive_min_samples": int(cfg["adaptive_min_samples"]),
        "quality_tier": tier_norm,
    }


def normalize_tex_limit(value: str | None) -> str:
    raw = str(value or "OFF").strip().upper()
    if raw in ("", "NONE", "OFF", "0"):
        return "OFF"
    return raw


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


def classify_t4_failure(
    *,
    return_code: int = 0,
    error_text: str = "",
    gpu_healthy: bool = True,
    exhausted_lossless_retries: bool = False,
) -> dict[str, str]:
    """Clasifica fallos T4 en Ruta A (`SWAP_NEW_T4`) o Ruta B (`ESCALATE_HIGHER_RAM_GPU`)."""
    low = (error_text or "").lower()
    quota_tokens = ("quota", "usage limit", "limit reached", "session disconnected", "runtime disconnected", "no backend", "gpu lost", "device not found", "no gpu")
    if (not gpu_healthy) or any(tok in low for tok in quota_tokens):
        reason = "GPU_LOST" if not gpu_healthy else ("GPU_QUOTA_EXHAUSTED" if "quota" in low or "limit" in low else "SESSION_DISCONNECTED")
        return {
            "action": "SWAP_NEW_T4",
            "reason": reason,
            "recommended_gpu": "Tesla T4 (15 GB VRAM / 12.67 GiB Host RAM)",
            "alert_tag": "[ALERTA_T4_RELEVO]",
        }
    if return_code in (-9, 137) or "oom" in low or "out of memory" in low or "killed" in low:
        if exhausted_lossless_retries:
            return {
                "action": "ESCALATE_HIGHER_RAM_GPU",
                "reason": "HARDWARE_RAM_EXCEEDED",
                "recommended_gpu": "Colab L4 (53 GB RAM)",
                "alert_tag": "[ALERTA_ESCALAR_RAM]",
            }
        return {
            "action": "RETRY_LOSSLESS",
            "reason": "TRANSIENT_OOM_RETRY_LADDER",
            "recommended_gpu": "Tesla T4 (misma sesion)",
            "alert_tag": "[REINTENTO_SIN_PERDIDA]",
        }
    return {
        "action": "SWAP_NEW_T4",
        "reason": "SESSION_DISCONNECTED",
        "recommended_gpu": "Tesla T4 (15 GB VRAM / 12.67 GiB Host RAM)",
        "alert_tag": "[ALERTA_T4_RELEVO]",
    }


def write_t4_handoff_file(
    handoff_path: str | os.PathLike[str],
    *,
    action: str,
    reason: str,
    worker_id: str,
    completed_items: list[str] | None = None,
    pending_items: list[str] | None = None,
    last_error: str = "",
    resume_command: str = "",
    ram_peak_mb: float | None = None,
    top_heavy_objects_textures: list[Any] | None = None,
    recommended_gpu: str | None = None,
) -> dict[str, Any]:
    """Escribe de forma atomica `T4_HANDOFF_NEEDED.json` cumpliendo el Protocolo en Dos Rutas."""
    if action not in ("SWAP_NEW_T4", "ESCALATE_HIGHER_RAM_GPU"):
        raise ValueError(f"Accion de handoff invalida: {action!r}")
    payload: dict[str, Any] = {
        "status": "T4_HANDOFF_REQUIRED",
        "action": action,
        "reason": reason,
        "worker_id": worker_id,
        "completed_items": list(completed_items or []),
        "pending_items": list(pending_items or []),
        "last_error": str(last_error),
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "resume_command": resume_command,
    }
    if action == "ESCALATE_HIGHER_RAM_GPU":
        payload["ram_peak_mb"] = ram_peak_mb
        payload["top_heavy_objects_textures"] = list(top_heavy_objects_textures or [])
        payload["recommended_gpu"] = recommended_gpu or "Colab L4 (53 GB RAM)"

    dest = Path(handoff_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, dest)
    return payload


def clear_t4_handoff_file(handoff_path: str | os.PathLike[str]) -> bool:
    p = Path(handoff_path)
    if p.is_file():
        p.unlink(missing_ok=True)
        return True
    return False


def apply_render_profile(
    bpy_module: Any = None,
    scene: Any = None,
    *,
    preset: str | None = None,
    zone_type: str = "exterior",
    samples: int | None = None,
    adaptive_threshold: float | None = None,
    adaptive_min_samples: int | None = None,
    res_x: int | None = None,
    res_y: int | None = None,
    res_percent: int = 100,
    max_bounces: int | None = None,
    texture_limit: str = "OFF",
    tile_size: int | None = None,
    simplify_subdiv: int = 0,
    view_transform: str = VIEW_TRANSFORM,
    look: str = VIEW_LOOK,
    exposure: float = 0.0,
    gamma: float = 1.0,
    denoiser: str = DENOISER,
    preferred_backend: str = "OPTIX",
    require_b45_agx: bool = False,
    require_gpu: bool = False,
    allow_persistent_same_zone: bool = False,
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

    app_ver = tuple(getattr(bpy_module.app, "version", (0, 0, 0)))
    if require_b45_agx and app_ver < (4, 5, 0):
        raise RuntimeError(
            f"Regla inviolable: se requiere Blender >= 4.5.0 para renderizar con AgX, "
            f"detectado {app_ver}."
        )

    pcfg = PRESETS_T4.get(preset.upper()) if preset else None
    if preset and pcfg is None:
        raise ValueError(f"Preset T4 desconocido: {preset!r}. Validos: {sorted(PRESETS_T4.keys())}")

    eff_samples = int(samples) if samples is not None else int(pcfg["samples"] if pcfg else 128)
    eff_thr = float(adaptive_threshold) if adaptive_threshold is not None else float(pcfg["adaptive_threshold"] if pcfg else 0.010)
    eff_min_spp = int(adaptive_min_samples) if adaptive_min_samples is not None else int(pcfg["adaptive_min_samples"] if pcfg else 32)
    eff_tex_limit = normalize_tex_limit(texture_limit if texture_limit is not None else (pcfg["texture_limit"] if pcfg else "OFF"))

    target_scene = scene if scene is not None else bpy_module.context.scene
    prefs = bpy_module.context.preferences
    cycles_addon = prefs.addons.get("cycles")
    selected_backend = "CPU"
    active_gpus: list[str] = []

    req_bk = str(preferred_backend or "OPTIX").strip().upper()
    bk_order = ("OPTIX", "CUDA") if req_bk == "OPTIX" else ("CUDA",)

    if cycles_addon is not None:
        cprefs = cycles_addon.preferences
        for backend in bk_order:
            try:
                cprefs.compute_device_type = backend
                cprefs.get_devices()
            except Exception:
                continue
            gpu_devices = [d for d in cprefs.devices if getattr(d, "type", "") == backend]
            if not gpu_devices:
                continue
            for dev in cprefs.devices:
                is_match = getattr(dev, "type", "") == backend
                dev.use = is_match
                if is_match:
                    active_gpus.append(f"{dev.name} ({dev.type})")
            selected_backend = backend
            break

        if not active_gpus and not require_gpu:
            try:
                cprefs.compute_device_type = "NONE"
                cprefs.get_devices()
                for dev in cprefs.devices:
                    dev.use = getattr(dev, "type", "") == "CPU"
            except Exception:
                pass

    if require_gpu and not active_gpus:
        raise RuntimeError("No se detecto GPU NVIDIA para Cycles GPU (fallback CPU prohibido).")

    target_scene.render.engine = "CYCLES"
    target_scene.cycles.device = "GPU" if active_gpus else "CPU"
    target_scene.cycles.samples = max(1, eff_samples)
    target_scene.cycles.use_adaptive_sampling = True
    target_scene.cycles.adaptive_threshold = max(0.0001, eff_thr)
    if hasattr(target_scene.cycles, "adaptive_min_samples"):
        target_scene.cycles.adaptive_min_samples = min(eff_samples, max(1, eff_min_spp))

    is_interior = str(zone_type).lower().startswith("int") or str(zone_type).lower() in ("pb_02b", "planta_alta", "staircase_pa", "staircase_fpv", "app_m5", "twr_transition", "twr_sim", "twr_real_golden", "comedor")
    if pcfg is not None:
        mb, db, gb, tb, vb = pcfg["interior_bounces"] if is_interior else pcfg["exterior_bounces"]
        target_scene.cycles.max_bounces = int(max_bounces) if max_bounces is not None else mb
        target_scene.cycles.diffuse_bounces = db
        target_scene.cycles.glossy_bounces = gb
        target_scene.cycles.transmission_bounces = tb
        target_scene.cycles.transparent_max_bounces = int(pcfg["transparent_max_bounces"])
        if hasattr(target_scene.cycles, "volume_bounces"):
            target_scene.cycles.volume_bounces = vb
        if hasattr(target_scene.cycles, "sample_clamp_direct"):
            target_scene.cycles.sample_clamp_direct = float(pcfg["sample_clamp_direct"])
        if hasattr(target_scene.cycles, "sample_clamp_indirect"):
            target_scene.cycles.sample_clamp_indirect = float(pcfg["sample_clamp_indirect"])
        if hasattr(target_scene.cycles, "caustics_reflective"):
            target_scene.cycles.caustics_reflective = bool(pcfg["caustics_reflective"])
        if hasattr(target_scene.cycles, "caustics_refractive"):
            target_scene.cycles.caustics_refractive = bool(pcfg["caustics_refractive"])
        if hasattr(target_scene.cycles, "blur_glossy"):
            target_scene.cycles.blur_glossy = float(pcfg["blur_glossy"])
        if hasattr(target_scene.cycles, "pixel_filter_type"):
            target_scene.cycles.pixel_filter_type = str(pcfg["pixel_filter_type"])
        if hasattr(target_scene.cycles, "filter_width"):
            target_scene.cycles.filter_width = float(pcfg["filter_width"])
        if hasattr(target_scene.cycles, "use_animated_seed"):
            target_scene.cycles.use_animated_seed = bool(pcfg["use_animated_seed"])
    else:
        mb = int(max_bounces) if max_bounces is not None else (12 if is_interior else 10)
        target_scene.cycles.max_bounces = max(1, mb)
        target_scene.cycles.diffuse_bounces = min(6 if is_interior else 4, mb)
        target_scene.cycles.glossy_bounces = min(6 if is_interior else 5, mb)
        target_scene.cycles.transmission_bounces = min(10 if is_interior else 8, mb)
        target_scene.cycles.transparent_max_bounces = 16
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
        target_scene.cycles.denoising_use_gpu = bool(active_gpus and app_ver >= (4, 1, 0))

    if hasattr(target_scene.cycles, "texture_limit_render"):
        target_scene.cycles.texture_limit_render = eff_tex_limit

    if res_x and int(res_x) > 0:
        target_scene.render.resolution_x = int(res_x)
    if res_y and int(res_y) > 0:
        target_scene.render.resolution_y = int(res_y)
    target_scene.render.resolution_percentage = max(1, min(100, int(res_percent)))

    eff_res_x = int(getattr(target_scene.render, "resolution_x", 1920))
    if tile_size is not None and int(tile_size) > 0:
        eff_tile = int(tile_size)
    else:
        eff_tile = 512 if eff_res_x >= 3200 else 1024
    if hasattr(target_scene.cycles, "use_auto_tile"):
        target_scene.cycles.use_auto_tile = True
    if hasattr(target_scene.cycles, "tile_size"):
        target_scene.cycles.tile_size = eff_tile

    target_scene.render.use_simplify = True
    if hasattr(target_scene.render, "simplify_subdivision"):
        target_scene.render.simplify_subdivision = int(simplify_subdiv)
    target_scene.render.simplify_subdivision_render = int(simplify_subdiv)

    ram_gb = get_system_ram_gb()
    low_ram = ram_gb is not None and ram_gb < 20.0
    target_scene.render.use_persistent_data = bool(allow_persistent_same_zone) if low_ram else True

    target_scene.view_settings.view_transform = view_transform
    if require_b45_agx and target_scene.view_settings.view_transform != "AgX":
        raise RuntimeError(
            f"Regla inviolable: view_transform debe ser 'AgX', activo '{target_scene.view_settings.view_transform}'."
        )
    try:
        target_scene.view_settings.look = look
    except Exception:
        target_scene.view_settings.look = "None"
    target_scene.view_settings.exposure = float(exposure)
    target_scene.view_settings.gamma = float(gamma)

    return {
        "preset": preset,
        "backend": selected_backend,
        "device": target_scene.cycles.device,
        "gpus": active_gpus,
        "denoiser": target_scene.cycles.denoiser,
        "denoising_input_passes": target_scene.cycles.denoising_input_passes,
        "view_transform": target_scene.view_settings.view_transform,
        "look": target_scene.view_settings.look,
        "gamma": target_scene.view_settings.gamma,
        "samples": target_scene.cycles.samples,
        "adaptive_threshold": target_scene.cycles.adaptive_threshold,
        "adaptive_min_samples": getattr(target_scene.cycles, "adaptive_min_samples", None),
        "tex_limit": eff_tex_limit,
        "tile_size": eff_tile,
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

    Retorna dict estructurado con `ok`, `error_code`, `errors`, `mean_luma` (0..255),
    `mean_luma_norm` (0..1), `clip_white_pct`, `crush_black_pct`, `magenta_pct`, etc.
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
            "mean_luma_norm": 0.0,
            "clip_white_pct": 0.0,
            "crush_black_pct": 100.0,
            "magenta_pct": 0.0,
            "elapsed_s": round(time.perf_counter() - t0, 4),
        }

    size_bytes = p.stat().st_size
    from PIL import Image

    with Image.open(p) as im:
        width, height = im.size
        rgb_im = im.convert("RGB")
        if width * height > 2048 * 1152:
            rgb_im.thumbnail((1280, 720))

        try:
            import numpy as np

            arr = np.asarray(rgb_im, dtype=np.uint8)
            r = arr[:, :, 0].astype(np.float32)
            g = arr[:, :, 1].astype(np.float32)
            b = arr[:, :, 2].astype(np.float32)
            mean_luma = float((0.2126 * r + 0.7152 * g + 0.0722 * b).mean())
            mx = np.maximum(np.maximum(r, g), b)
            clip_white_pct = float((mx >= 253.0).mean() * 100.0)
            crush_black_pct = float((mx <= 5.0).mean() * 100.0)
            magenta_mask = (r >= 220.0) & (g <= 35.0) & (b >= 200.0) & (np.abs(r - b) <= 40.0)
            magenta_pct = float(magenta_mask.mean() * 100.0)
        except ImportError:
            pixels = list(rgb_im.get_flattened_data() if hasattr(rgb_im, "get_flattened_data") else rgb_im.getdata())
            total = max(1, len(pixels))
            luma_sum = 0.0
            mag_count = 0
            clip_w = 0
            crush_b = 0
            for rv, gv, bv in pixels:
                luma_sum += 0.2126 * rv + 0.7152 * gv + 0.0722 * bv
                m = max(rv, gv, bv)
                if m >= 253:
                    clip_w += 1
                if m <= 5:
                    crush_b += 1
                if rv >= 220 and gv <= 35 and bv >= 200 and abs(rv - bv) <= 40:
                    mag_count += 1
            mean_luma = luma_sum / total
            clip_white_pct = (clip_w / total) * 100.0
            crush_black_pct = (crush_b / total) * 100.0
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
        "mean_luma_norm": round(mean_luma / 255.0, 4),
        "clip_white_pct": round(clip_white_pct, 3),
        "crush_black_pct": round(crush_black_pct, 3),
        "magenta_pct": round(magenta_pct, 4),
        "elapsed_s": round(time.perf_counter() - t0, 4),
    }


def evaluate_gate4_shot_checks(
    shot_row: dict[str, Any],
    *,
    require_spp: int = 128,
    max_ram_mb: float = 9500.0,
    max_vram_mb: float = 9500.0,
) -> dict[str, Any]:
    """Evaluador unificado de Gate 4 (normaliza `tex_limit=OFF` y `missing_active_count`)."""
    raw_tl = shot_row.get("tex_limit", shot_row.get("tex_limit_used", "OFF"))
    eff_tl = normalize_tex_limit(str(raw_tl))
    missing_active = int(shot_row.get("missing_active_count", 0))
    view_tf = str(shot_row.get("view_transform", ""))
    samples = int(shot_row.get("samples", 0))
    denoiser = str(shot_row.get("denoiser", "")).upper()
    png_ok = bool(shot_row.get("ok", shot_row.get("status") == "OK"))
    magenta_pct = float(shot_row.get("magenta_pct", 0.0))
    ram_peak_mb = float(shot_row.get("ram_peak_mb", 0.0))
    vram_mb = float(shot_row.get("vram_used_mb", shot_row.get("vram_peak_mb", 0.0)))

    checks = {
        "tex_limit_off": eff_tl == "OFF",
        "missing_active_zero": missing_active == 0,
        "view_transform_agx": view_tf == VIEW_TRANSFORM,
        "samples_match": samples >= int(require_spp),
        "denoiser_oidn": denoiser == DENOISER,
        "png_ok": png_ok,
        "magenta_zero": magenta_pct == 0.0,
        "ram_within_limit": (ram_peak_mb <= 0.0) or (ram_peak_mb <= float(max_ram_mb)),
        "vram_within_limit": (vram_mb <= 0.0) or (vram_mb <= float(max_vram_mb)),
    }
    failures = [k for k, ok in checks.items() if not ok]
    return {
        "pass": len(failures) == 0,
        "normalized_tex_limit": eff_tl,
        "missing_active_count": missing_active,
        "checks": checks,
        "failures": failures,
    }


__all__ = [
    "BLENDER_RENDER_VERSION",
    "VIEW_TRANSFORM",
    "VIEW_LOOK",
    "DENOISER",
    "DENOISING_INPUT_PASSES",
    "DENOISING_PREFILTER",
    "FORBIDDEN_DENOISERS",
    "LOSSLESS_T4_RETRY_LADDER",
    "PRESETS_T4",
    "STORYBOARD_2_0_EXTERIOR_256",
    "STORYBOARD_2_0_INTERIOR_384",
    "STORYBOARD_2_0_FLAGSHIP_512",
    "STORYBOARD_2_0_SHOT_TIERS",
    "resolve_storyboard_quality",
    "normalize_tex_limit",
    "get_system_ram_gb",
    "classify_t4_failure",
    "write_t4_handoff_file",
    "clear_t4_handoff_file",
    "apply_render_profile",
    "verify_rendered_png",
    "evaluate_gate4_shot_checks",
]
