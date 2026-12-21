"""
colab/colab_video_render.py

Renderizador reanudable de producción de video para Google Colab (GPU T4 / L4 / A100)
en Blender 3.6.23 LTS.

Características:
  - Por defecto usa Cycles OptiX GPU (fallback automático a CUDA y CPU).
  - Denoiser OPTIX (RGB_ALBEDO) con fallback seguro a OPENIMAGEDENOISE.
  - 1280x720 @ 100%, `use_persistent_data=True`, `use_auto_tile=True`,
    `tile_size=512`, `use_simplify=True`, `texture_limit_render='1024'`.
  - Soporte opcional `--engine EEVEE` (`GTAO`, `SSR`, `Soft Shadows`, `32` samples).
  - Reanudable 100%: limpia PNGs de 0 bytes antes de empezar, usa
    `use_overwrite=False` y `use_placeholder=True`, omite frames existentes > 0 B,
    y escribe `progress_<preset>.json` cada 10 frames.
  - Respeta `timeline_markers` y keyframes de TWR/puertas en cada frame.

Uso dentro de Colab / Blender:
  /content/blender/blender -b /content/09_MAESTRO_VIDEO_T4.blend \
      --python-exit-code 1 \
      --python "/content/drive/MyDrive/Planos IUAC/colab/colab_video_render.py" -- \
      --preset VIDEO1_INSTITUCIONAL \
      --output-dir "/content/drive/MyDrive/Planos IUAC/renders/video_produccion/video1_institucional"
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import bpy


PRESETS: dict[str, dict[str, Any]] = {
    "VIDEO1_INSTITUCIONAL": {
        "subdir": "video1_institucional",
        "start": 1,
        "end": 1560,
        "frames": None,
        "samples": 28,
        "noise_threshold": 0.035,
        "max_bounces": 6,
        "diffuse_bounces": 3,
        "glossy_bounces": 3,
        "transmission_bounces": 4,
        "transparent_max_bounces": 6,
    },
    "VIDEO2_WALKTHROUGH_COMPLETO": {
        "subdir": "video2_walkthrough",
        "start": 2001,
        "end": 6680,
        "frames": None,
        "samples": 16,
        "noise_threshold": 0.055,
        "max_bounces": 4,
        "diffuse_bounces": 2,
        "glossy_bounces": 2,
        "transmission_bounces": 3,
        "transparent_max_bounces": 4,
    },
    "VIDEO2_PARTE_1": {
        "subdir": "video2_walkthrough",
        "start": 2001,
        "end": 4400,
        "frames": None,
        "samples": 16,
        "noise_threshold": 0.055,
        "max_bounces": 4,
        "diffuse_bounces": 2,
        "glossy_bounces": 2,
        "transmission_bounces": 3,
        "transparent_max_bounces": 4,
    },
    "VIDEO2_PARTE_2": {
        "subdir": "video2_walkthrough",
        "start": 4401,
        "end": 6680,
        "frames": None,
        "samples": 16,
        "noise_threshold": 0.055,
        "max_bounces": 4,
        "diffuse_bounces": 2,
        "glossy_bounces": 2,
        "transmission_bounces": 3,
        "transparent_max_bounces": 4,
    },
    "TEST_5_FRAMES": {
        "subdir": "test_5_frames",
        "start": 1,
        "end": 5950,
        "frames": [1, 420, 780, 1180, 5950],
        "samples": 16,
        "noise_threshold": 0.05,
        "max_bounces": 4,
        "diffuse_bounces": 2,
        "glossy_bounces": 2,
        "transmission_bounces": 3,
        "transparent_max_bounces": 4,
    },
}


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Render reanudable de video IUAC/SVBC en Colab T4.")
    p.add_argument("--preset", choices=sorted(PRESETS.keys()), default="VIDEO1_INSTITUCIONAL")
    p.add_argument("--output-dir", required=True)
    p.add_argument("--engine", choices=["CYCLES", "EEVEE"], default="CYCLES")
    p.add_argument("--start", type=int, default=0, help="Override frame inicial (0 = preset).")
    p.add_argument("--end", type=int, default=0, help="Override frame final (0 = preset).")
    p.add_argument("--samples", type=int, default=0, help="Override muestras (0 = preset).")
    p.add_argument("--noise-threshold", type=float, default=0.0, help="Override noise threshold (0 = preset).")
    p.add_argument("--step", type=int, default=1, help="Paso de frames (default: 1).")
    p.add_argument("--simplify-subdiv", type=int, default=1, help="Límite SUBSURF en render para estabilidad T4 (default: 1).")
    p.add_argument("--overwrite", action="store_true", help="Sobrescribir PNGs existentes.")
    p.add_argument("--progress-json", default="", help="Ruta alternativa para progress_<preset>.json.")
    return p.parse_args(argv)


def clean_zero_byte_pngs(output_dir: Path) -> int:
    removed = 0
    for p in output_dir.glob("*.png"):
        try:
            if p.is_file() and p.stat().st_size == 0:
                p.unlink()
                removed += 1
        except Exception:
            pass
    return removed


def configure_cycles_gpu(scene: bpy.types.Scene) -> tuple[str, list[str]]:
    prefs = bpy.context.preferences
    cycles_addon = prefs.addons.get("cycles")
    if cycles_addon is None:
        raise RuntimeError("El addon 'cycles' no está habilitado.")
    cycles_prefs = cycles_addon.preferences

    selected = None
    active_gpus: list[str] = []
    for backend in ("OPTIX", "CUDA"):
        try:
            cycles_prefs.compute_device_type = backend
            cycles_prefs.get_devices()
        except Exception as exc:
            print(f"[video_render] Backend {backend} no disponible: {exc}")
            continue
        gpus = [d for d in cycles_prefs.devices if d.type != "CPU"]
        if not gpus:
            print(f"[video_render] Backend {backend} sin GPUs.")
            continue
        for dev in cycles_prefs.devices:
            if dev.type == "CPU":
                dev.use = False
            else:
                dev.use = True
                active_gpus.append(f"{dev.name} ({dev.type})")
        selected = backend
        break

    scene.render.engine = "CYCLES"
    if selected and active_gpus:
        scene.cycles.device = "GPU"
        return selected, active_gpus

    cycles_prefs.compute_device_type = "NONE"
    cycles_prefs.get_devices()
    for dev in cycles_prefs.devices:
        dev.use = dev.type == "CPU"
    scene.cycles.device = "CPU"
    print("[video_render][AVISO] No hay GPU OPTIX/CUDA; usando CPU.", file=sys.stderr)
    return "CPU", []


def configure_render(
    scene: bpy.types.Scene,
    engine: str,
    cfg: dict[str, Any],
    samples: int,
    noise_threshold: float,
    overwrite: bool,
    simplify_subdiv: int = 1,
) -> tuple[str, str]:
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.render.fps_base = 1.0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Filmic"
    scene.render.use_overwrite = overwrite
    scene.render.use_placeholder = not overwrite
    scene.render.use_persistent_data = True
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = max(0, simplify_subdiv)
    scene.render.simplify_subdivision_render = max(0, simplify_subdiv)

    if engine == "EEVEE":
        scene.render.engine = "BLENDER_EEVEE"
        scene.eevee.use_gtao = True
        scene.eevee.use_ssr = True
        scene.eevee.use_soft_shadows = True
        scene.eevee.taa_render_samples = max(8, samples if samples > 0 else 32)
        return "EEVEE", "NONE"

    backend, gpus = configure_cycles_gpu(scene)
    scene.cycles.samples = max(1, samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = max(0.001, noise_threshold)
    scene.cycles.max_bounces = int(cfg["max_bounces"])
    scene.cycles.diffuse_bounces = int(cfg["diffuse_bounces"])
    scene.cycles.glossy_bounces = int(cfg["glossy_bounces"])
    scene.cycles.transmission_bounces = int(cfg["transmission_bounces"])
    scene.cycles.transparent_max_bounces = int(cfg["transparent_max_bounces"])
    scene.cycles.use_auto_tile = True
    scene.cycles.tile_size = 512
    scene.cycles.texture_limit_render = "1024"
    scene.cycles.debug_use_spatial_splits = False
    scene.cycles.use_denoising = True
    scene.cycles.denoising_input_passes = "RGB_ALBEDO"

    denoiser_used = "OPENIMAGEDENOISE"
    if backend == "OPTIX":
        try:
            scene.cycles.denoiser = "OPTIX"
            denoiser_used = "OPTIX"
        except Exception as exc:
            print(f"[video_render] OPTIX denoiser no disponible ({exc}); fallback OPENIMAGEDENOISE.")
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
            denoiser_used = "OPENIMAGEDENOISE"
    else:
        try:
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
            denoiser_used = "OPENIMAGEDENOISE"
        except Exception:
            scene.cycles.use_denoising = False
            denoiser_used = "OFF"

    print(
        f"[video_render] CYCLES {backend} GPUs={gpus} | Denoiser={denoiser_used} | "
        f"Samples={scene.cycles.samples} | Noise={scene.cycles.adaptive_threshold} | "
        f"Bounces={scene.cycles.max_bounces}/{scene.cycles.diffuse_bounces}/{scene.cycles.glossy_bounces} | "
        f"TexLimit={scene.cycles.texture_limit_render}"
    )
    return backend, denoiser_used


def sync_marker_camera(scene: bpy.types.Scene, frame: int) -> str:
    """Garantiza que la cámara activa coincida con el timeline_marker vigente."""
    markers = [m for m in scene.timeline_markers if m.camera is not None and m.frame <= frame]
    if markers:
        best = max(markers, key=lambda m: m.frame)
        if scene.camera != best.camera:
            scene.camera = best.camera
        return best.camera.name
    return scene.camera.name if scene.camera else "NONE"


def write_progress(path: Path, payload: dict[str, Any]) -> None:
    payload["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def build_frame_list(cfg: dict[str, Any], args: argparse.Namespace) -> list[int]:
    if args.start > 0 or args.end > 0:
        f_start = args.start if args.start > 0 else int(cfg["start"])
        f_end = args.end if args.end > 0 else int(cfg["end"])
        if f_end < f_start:
            raise ValueError(f"Rango inválido: {f_start}..{f_end}")
        return list(range(f_start, f_end + 1, max(1, args.step)))
    if cfg.get("frames") is not None:
        return [int(f) for f in cfg["frames"]]
    return list(range(int(cfg["start"]), int(cfg["end"]) + 1, max(1, args.step)))


def main() -> int:
    args = parse_args()
    cfg = PRESETS[args.preset]
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    progress_path = (
        Path(args.progress_json).resolve()
        if args.progress_json.strip()
        else output_dir / f"progress_{args.preset}.json"
    )

    removed_empty = clean_zero_byte_pngs(output_dir)
    if removed_empty:
        print(f"[video_render] Limpiados {removed_empty} placeholders PNG de 0 bytes.")

    scene = bpy.context.scene
    samples = args.samples if args.samples > 0 else int(cfg["samples"])
    noise_th = args.noise_threshold if args.noise_threshold > 0 else float(cfg["noise_threshold"])
    backend, denoiser = configure_render(
        scene, args.engine, cfg, samples, noise_th, args.overwrite, args.simplify_subdiv
    )

    frames = build_frame_list(cfg, args)
    total = len(frames)
    completed = 0
    skipped = 0
    t0 = time.time()
    render_times: list[float] = []

    write_progress(
        progress_path,
        {
            "preset": args.preset,
            "status": "running",
            "completed": 0,
            "skipped": 0,
            "total": total,
            "percent": 0.0,
            "elapsed_s": 0.0,
            "sec_per_frame": 0.0,
            "eta_min": 0.0,
            "last_frame": None,
            "engine": args.engine,
            "backend": backend,
            "denoiser": denoiser,
            "output_dir": str(output_dir),
        },
    )

    for idx, frame in enumerate(frames, start=1):
        out_file = output_dir / f"frame_{frame:04d}.png"
        if (not args.overwrite) and out_file.is_file() and out_file.stat().st_size > 0:
            skipped += 1
            if idx % 10 == 0 or idx == total:
                elapsed = time.time() - t0
                avg = (sum(render_times) / len(render_times)) if render_times else 0.0
                rem = total - (completed + skipped)
                write_progress(
                    progress_path,
                    {
                        "preset": args.preset,
                        "status": "running",
                        "completed": completed,
                        "skipped": skipped,
                        "total": total,
                        "percent": round(100.0 * (completed + skipped) / max(1, total), 2),
                        "elapsed_s": round(elapsed, 1),
                        "sec_per_frame": round(avg, 2),
                        "eta_min": round((avg * rem) / 60.0, 2) if avg > 0 else 0.0,
                        "last_frame": frame,
                        "engine": args.engine,
                        "backend": backend,
                        "denoiser": denoiser,
                        "output_dir": str(output_dir),
                    },
                )
            continue

        scene.frame_set(frame)
        cam_name = sync_marker_camera(scene, frame)
        scene.render.filepath = str(out_file)

        tf = time.time()
        try:
            bpy.ops.render.render(write_still=True)
        except Exception as exc:
            if args.engine == "CYCLES" and denoiser == "OPTIX":
                print(f"[video_render] Fallo con OPTIX denoiser ({exc}); reintentando con OPENIMAGEDENOISE...")
                scene.cycles.denoiser = "OPENIMAGEDENOISE"
                denoiser = "OPENIMAGEDENOISE"
                bpy.ops.render.render(write_still=True)
            else:
                write_progress(
                    progress_path,
                    {
                        "preset": args.preset,
                        "status": "error",
                        "error": f"{type(exc).__name__}: {exc}",
                        "completed": completed,
                        "skipped": skipped,
                        "total": total,
                        "percent": round(100.0 * (completed + skipped) / max(1, total), 2),
                        "elapsed_s": round(time.time() - t0, 1),
                        "last_frame": frame,
                        "engine": args.engine,
                        "backend": backend,
                        "denoiser": denoiser,
                        "output_dir": str(output_dir),
                    },
                )
                raise

        dt = time.time() - tf
        render_times.append(dt)
        completed += 1
        if completed == 1 or idx % 10 == 0 or idx == total:
            elapsed = time.time() - t0
            avg = sum(render_times) / len(render_times)
            rem = total - (completed + skipped)
            eta_min = (avg * rem) / 60.0
            print(
                f"[video_render] {args.preset} frame {frame} ({cam_name}) "
                f"| {completed+skipped}/{total} ({100.0*(completed+skipped)/total:.1f}%) "
                f"| {dt:.2f}s/f (avg {avg:.2f}s) | ETA {eta_min:.1f} min"
            )
            write_progress(
                progress_path,
                {
                    "preset": args.preset,
                    "status": "running",
                    "completed": completed,
                    "skipped": skipped,
                    "total": total,
                    "percent": round(100.0 * (completed + skipped) / max(1, total), 2),
                    "elapsed_s": round(elapsed, 1),
                    "sec_per_frame": round(avg, 2),
                    "eta_min": round(eta_min, 2),
                    "last_frame": frame,
                    "engine": args.engine,
                    "backend": backend,
                    "denoiser": denoiser,
                    "output_dir": str(output_dir),
                },
            )

    elapsed = time.time() - t0
    avg = (sum(render_times) / len(render_times)) if render_times else 0.0
    write_progress(
        progress_path,
        {
            "preset": args.preset,
            "status": "done",
            "completed": completed,
            "skipped": skipped,
            "total": total,
            "percent": 100.0,
            "elapsed_s": round(elapsed, 1),
            "sec_per_frame": round(avg, 2),
            "eta_min": 0.0,
            "last_frame": frames[-1] if frames else None,
            "engine": args.engine,
            "backend": backend,
            "denoiser": denoiser,
            "output_dir": str(output_dir),
        },
    )
    print(f"[video_render] COMPLETADO {args.preset}: render={completed}, omitidos={skipped}, tiempo={elapsed:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
