"""
scripts/qa_render_aeropuerto_svbc.py

Renderiza 4 vistas diurnas de validación QA (1280x720, Cycles + OpenImageDenoise)
de escenas/escena_aeropuerto_svbc.blend en renders/aeropuerto_svbc_qa/.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import bpy
from mathutils import Vector

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BLEND_IN = PROJECT_ROOT / "escenas" / "escena_aeropuerto_svbc.blend"
SUMMARY_JSON = PROJECT_ROOT / "assets" / "aeropuerto_svbc_fsx" / "converted" / "resumen_escena_svbc.json"
OUT_DIR = PROJECT_ROOT / "renders" / "aeropuerto_svbc_qa"


def configure_cycles(scene: bpy.types.Scene) -> None:
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.refresh_devices()
    has_gpu = any(d.type in {"CUDA", "OPTIX", "HIP", "ONEAPI"} for d in prefs.devices)
    scene.cycles.device = "GPU" if has_gpu else "CPU"
    scene.cycles.samples = 24
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transparent_max_bounces = 8

    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium Contrast"
    scene.view_settings.exposure = 0.0


def aim_camera(cam_obj: bpy.types.Object, loc: tuple[float, float, float], target: tuple[float, float, float], lens: float) -> None:
    cam_obj.location = loc
    cam_obj.data.lens = lens
    cam_obj.data.clip_start = 0.5
    cam_obj.data.clip_end = 15000.0
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def main() -> None:
    bpy.ops.wm.open_mainfile(filepath=str(BLEND_IN.resolve()))
    scene = bpy.context.scene
    configure_cycles(scene)

    summary = json.loads(SUMMARY_JSON.read_text(encoding="utf-8"))
    kb = summary.get("key_buildings_bounds_m", {})

    cam_data = bpy.data.cameras.new("QA_SVBC_Cam")
    cam_obj = bpy.data.objects.new("QA_SVBC_Cam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    views: list[tuple[str, tuple[float, float, float], tuple[float, float, float], float]] = [
        # 1. Vista aérea panorámica general del aeropuerto completo (pistas 15/33, 02/20, terminales y base aérea)
        ("01_vista_aerea_general.png", (980.0, -1450.0, 920.0), (-260.0, -100.0, 0.0), 30.0),
    ]

    # 2. Terminal Internacional SVBC_Terminal desde el lado plataforma (oeste/suroeste mirando al terminal + aviones)
    if "SVBC_Terminal" in kb:
        c = kb["SVBC_Terminal"]["center"]
        d = kb["SVBC_Terminal"]["dims"]
        span = max(d[0], d[1], 120.0)
        views.append((
            "02_terminal_internacional.png",
            (c[0] - span * 0.95, c[1] - span * 0.65, 58.0),
            (c[0], c[1], 9.0),
            36.0,
        ))

    # 3. Terminal_2 (zona IUAC / RAO / Torre de Control) + HANAGARES_2 (logo Avior) + Panther / Mi-8
    if "Terminal_2" in kb:
        views.append((
            "03_terminal2_iuac_y_hangares.png",
            (-135.0, -145.0, 46.0),
            (35.0, -75.0, 7.0),
            35.0,
        ))

    # 4. Base Aérea Militar (B_Aerea1 / B_Aerea2 + C-130H, Su-30, F-16, helicópteros) desde lado plataforma (este/sureste)
    if "B_Aerea1" in kb:
        c = kb["B_Aerea1"]["center"]
        views.append((
            "04_base_aerea_militar.png",
            (c[0] + 310.0, c[1] - 190.0, 95.0),
            (c[0] + 55.0, c[1] + 55.0, 6.0),
            34.0,
        ))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for fname, loc, tgt, lens in views:
        aim_camera(cam_obj, loc, tgt, lens)
        out_path = OUT_DIR / fname
        scene.render.filepath = str(out_path.resolve())
        bpy.ops.render.render(write_still=True)
        print(f"[QA SVBC] Renderizado: {out_path}")


if __name__ == "__main__":
    main()
