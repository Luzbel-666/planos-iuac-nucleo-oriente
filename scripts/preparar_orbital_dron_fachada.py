"""
scripts/preparar_orbital_dron_fachada.py

Prepara la escena `escenas/escena_fachada_360_orbital_colab.blend` con una cámara
orbital cinematográfica tipo dron (360° continuos, 360 cuadros a 24 fps = 15 s)
lista para renderizar en Google Colab GPU con máxima calidad Cycles (1080p/4K,
192 muestras + OpenImageDenoise + Filmic).

Uso:
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" --factory-startup -b --python-exit-code 1 --python "scripts/preparar_orbital_dron_fachada.py" -- --preview-frames 1,90,180,270
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_BLEND = PROJECT_ROOT / "escenas" / "escena_fachada_360.blend"
OUT_BLEND = PROJECT_ROOT / "escenas" / "escena_fachada_360_orbital_colab.blend"
PREVIEW_DIR = PROJECT_ROOT / "renders" / "orbital_dron_preview"

TOTAL_FRAMES = 360
FPS = 24


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Prepara cámara orbital tipo dron y escena Colab.")
    parser.add_argument(
        "--preview-frames",
        type=str,
        default="",
        help="Lista de frames separados por coma para renderizar previsualizaciones locales rápidas (ej. 1,90,180,270).",
    )
    parser.add_argument(
        "--preview-samples",
        type=int,
        default=16,
        help="Muestras Cycles para las previsualizaciones locales (por defecto: 16).",
    )
    return parser.parse_args(argv)


def setup_drone_orbit_camera() -> tuple[bpy.types.Object, bpy.types.Object]:
    scene = bpy.context.scene

    # Reutilizar o crear colección 09_Camara_Orbital_Dron
    col_name = "09_Camara_Orbital_Dron"
    col = bpy.data.collections.get(col_name)
    if col is None:
        col = bpy.data.collections.new(col_name)
        scene.collection.children.link(col)
    else:
        for obj in list(col.objects):
            bpy.data.objects.remove(obj, do_unlink=True)

    # Empty objetivo con respiración vertical suave sobre el cuerpo central del terminal
    target = bpy.data.objects.new("Drone_Target_Terminal", None)
    target.empty_display_type = "PLAIN_AXES"
    target.empty_display_size = 2.0
    target.location = Vector((-6.0, 6.0, 5.5))
    col.objects.link(target)

    # Cámara cinematográfica tipo dron (28 mm full-frame)
    cam_data = bpy.data.cameras.new("Cam_Drone_Orbital_Fachada")
    cam_data.type = "PERSP"
    cam_data.lens = 28.0
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 1800.0
    cam_data.dof.use_dof = False

    cam_obj = bpy.data.objects.new("Cam_Drone_Orbital_Fachada", cam_data)
    col.objects.link(cam_obj)

    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    # Trayectoria elíptica 360° perfecta (Rx=82 m, Ry=86 m) iniciando en ángulo -115° (frente SW)
    cx, cy = -6.0, 4.0
    rx, ry = 82.0, 86.0
    start_deg = -115.0

    scene.frame_start = 1
    scene.frame_end = TOTAL_FRAMES
    scene.render.fps = FPS

    for f in range(1, TOTAL_FRAMES + 1):
        u = (f - 1) / TOTAL_FRAMES  # 0.0 .. <1.0 (loop sin salto entre frame 360 y frame 1)
        ang_rad = math.radians(start_deg + 360.0 * u)
        px = cx + rx * math.cos(ang_rad)
        py = cy + ry * math.sin(ang_rad)
        pz = 28.5 - 5.0 * math.cos(ang_rad + math.radians(115.0)) + 2.5 * math.sin(2.0 * ang_rad)

        cam_obj.location = Vector((px, py, pz))
        cam_obj.keyframe_insert(data_path="location", frame=f)

        tz = 5.5 - 0.9 * math.cos(ang_rad + math.radians(115.0))
        target.location = Vector((-6.0, 6.0, tz))
        target.keyframe_insert(data_path="location", frame=f)

    # Interpolación lineal entre muestras de cada frame para movimiento orbital sin deriva
    for obj in (cam_obj, target):
        if obj.animation_data and obj.animation_data.action:
            for fcurve in obj.animation_data.action.fcurves:
                for kp in fcurve.keyframe_points:
                    kp.interpolation = "LINEAR"

    scene.camera = cam_obj
    return cam_obj, target


def configure_high_quality_cycles() -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.use_persistent_data = True

    scene.cycles.samples = 192
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 8
    scene.cycles.transparent_max_bounces = 24

    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = -0.15


def main() -> None:
    args = parse_args()
    assert SRC_BLEND.exists(), f"No se encontró la escena base: {SRC_BLEND}"

    bpy.ops.wm.open_mainfile(filepath=str(SRC_BLEND.resolve()))
    cam_obj, _ = setup_drone_orbit_camera()
    configure_high_quality_cycles()

    try:
        bpy.ops.file.pack_all()
    except RuntimeError as exc:
        print(f"[AVISO] pack_all omitió algún archivo no crítico: {exc}")

    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND.resolve()), compress=True)
    size_mb = OUT_BLEND.stat().st_size / (1024 * 1024)
    print(
        f"[OK] {OUT_BLEND} guardado ({size_mb:.2f} MB) | Cámara={cam_obj.name} | "
        f"Frames=1..{TOTAL_FRAMES} ({FPS} fps = {TOTAL_FRAMES / FPS:.1f} s) | "
        f"1920x1080 @ 192 samples Cycles"
    )

    if args.preview_frames.strip():
        frames = [int(t.strip()) for t in args.preview_frames.split(",") if t.strip()]
        scene = bpy.context.scene
        scene.cycles.device = "CPU"
        scene.render.resolution_x = 960
        scene.render.resolution_y = 540
        scene.render.resolution_percentage = 100
        scene.cycles.samples = max(4, args.preview_samples)
        scene.cycles.adaptive_threshold = 0.05
        PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
        for fr in frames:
            scene.frame_set(fr)
            out_png = PREVIEW_DIR / f"frame_{fr:04d}.png"
            scene.render.filepath = str(out_png.resolve())
            bpy.ops.render.render(write_still=True)
            print(f"[PREVIEW] Renderizado {out_png}")


if __name__ == "__main__":
    main()
