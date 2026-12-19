"""
scripts/render_logos_3d.py

Renderiza las vistas de estudio frontal (fondo blanco) y arquitectónica 3/4 en pared
blanca para `escenas/assets/models/logos/logo_inac_3d.blend` y `escenas/assets/models/logos/logo_iuac_3d.blend`.

Uso:
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" --factory-startup -b --python scripts/render_logos_3d.py -- --preview
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" --factory-startup -b --python scripts/render_logos_3d.py -- --final
"""
from __future__ import annotations

import sys
from pathlib import Path

import bpy
from mathutils import Vector

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_ROOT / "renders" / "logos"
INAC_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "logos" / "logo_inac_3d.blend"
IUAC_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "logos" / "logo_iuac_3d.blend"


def aim_cam(cam_obj: bpy.types.Object, loc: tuple[float, float, float],
            tgt: tuple[float, float, float], lens: float) -> None:
    cam_obj.location = Vector(loc)
    cam_obj.data.lens = lens
    cam_obj.data.clip_start = 0.05
    cam_obj.data.clip_end = 50.0
    cam_obj.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def render_logo_views(
    blend_path: Path,
    prefix: str,
    front_loc: tuple[float, float, float],
    angle_loc: tuple[float, float, float],
    res: tuple[int, int],
    samples: int,
) -> None:
    bpy.ops.wm.open_mainfile(filepath=str(blend_path.resolve()))
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.refresh_devices()
    has_gpu = any(d.type in {"CUDA", "OPTIX", "HIP", "ONEAPI"} for d in prefs.devices)
    scene.cycles.device = "GPU" if has_gpu else "CPU"
    scene.cycles.samples = samples
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"

    scene.render.resolution_x = res[0]
    scene.render.resolution_y = res[1]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    cam_data = bpy.data.cameras.new("Render_Cam")
    cam_obj = bpy.data.objects.new("Render_Cam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    wall = bpy.data.objects.get("Pared_Blanca_Arquitectonica")

    # 1. Vista frontal de estudio (fondo blanco puro, pared oculta)
    if wall:
        wall.hide_render = True
    aim_cam(cam_obj, front_loc, (0.0, -0.02, 0.0), lens=95.0)
    out_front = OUT_DIR / f"{prefix}_frente_estudio.png"
    scene.render.filepath = str(out_front)
    bpy.ops.render.render(write_still=True)
    print(f"[RENDER] {out_front}")

    # 2. Vista 3/4 montado en pared blanca arquitectónica
    if wall:
        wall.hide_render = False
    aim_cam(cam_obj, angle_loc, (0.0, -0.02, 0.0), lens=52.0)
    out_wall = OUT_DIR / f"{prefix}_pared_34.png"
    scene.render.filepath = str(out_wall)
    bpy.ops.render.render(write_still=True)
    print(f"[RENDER] {out_wall}")


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    is_final = "--final" in args
    res = (1920, 1080) if is_final else (960, 540)
    samples = 64 if is_final else 20

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if "--only-iuac" not in args:
        render_logo_views(
            INAC_BLEND,
            "logo_inac",
            front_loc=(0.0, -6.2, 0.0),
            angle_loc=(-1.55, -2.85, -0.22),
            res=res,
            samples=samples,
        )
    if "--only-inac" not in args:
        render_logo_views(
            IUAC_BLEND,
            "logo_iuac",
            front_loc=(0.0, -7.8, 0.0),
            angle_loc=(-1.95, -3.65, -0.32),
            res=res,
            samples=samples,
        )


if __name__ == "__main__":
    main()
