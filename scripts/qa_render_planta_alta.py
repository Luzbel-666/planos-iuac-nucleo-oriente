"""
scripts/qa_render_planta_alta.py

Renderiza 16 vistas QA en Cycles (960x540, 48 samples, OPENIMAGEDENOISE) de
`escenas/planta_alta_colab.blend` en `renders/planta_alta_qa/` sin modificar el .blend.

Uso:
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" --factory-startup -b "escenas/planta_alta_colab.blend" --python-exit-code 1 --python "scripts/qa_render_planta_alta.py"
"""
from __future__ import annotations

import os
from pathlib import Path

import bpy
from mathutils import Vector

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_ROOT / "renders" / "planta_alta_qa"

# (filename, eye, target, lens_mm, hide_ceilings)
VIEWS: tuple[tuple[str, tuple[float, float, float], tuple[float, float, float], float, bool], ...] = (
    ("01_isometrica_techada_completa.png",  (-21.0, -26.0, 30.0), ( -5.0,   7.5,  1.2), 24.0, False),
    ("01b_isometrica_corte_sin_techo.png",  (-21.0, -26.0, 30.0), ( -5.0,   7.5,  0.5), 24.0, True),
    ("02a_escalera_tramo1_mirador_pb.png",  (  2.25, -2.55, -2.85), ( 1.55, -9.20, -1.75), 18.0, False),
    ("02b_escalera_tramo2_llegada_pa.png",  (  1.15, -2.35,  1.62), ( 1.45, -8.80, -0.35), 18.0, False),
    ("03_jefatura_nucleo.png",              (-18.84, -3.22,  1.58), (-19.04, -5.25,  0.92), 14.0, False),
    ("03b_jefatura_reja.png",               (-19.18, -1.25,  1.38), (-19.18, -3.05,  1.25), 22.0, False),
    ("04_bano_uso_multiple.png",            (-14.95, -3.32,  1.48), (-15.32, -5.45,  0.90), 16.0, False),
    ("04b_bano_fachada_pasillo.png",        (-15.35, -0.55,  1.52), (-15.55, -3.10,  1.42), 22.0, False),
    ("05_coordinacion_academica.png",       (-16.10,  0.72,  1.68), (-18.10,  2.75,  1.15), 14.0, False),
    ("06_pasillo_alfa_bravo.png",           ( -7.42, -3.22,  1.54), ( -7.40, -7.80,  1.16), 17.5, False),
    ("06b_aula_alfa.png",                   ( -8.68, -3.52,  1.60), (-12.50, -6.30,  1.06), 15.5, False),
    ("07_aula_bravo.png",                   ( -6.32, -4.65,  1.66), ( -0.45, -5.55,  1.12), 16.0, False),
    ("08_aula_charlie.png",                 (  3.22,  1.95,  1.64), (  8.90,  1.75,  1.05), 16.5, False),
    ("08b_aula_charlie_frente.png",         (  8.80,  1.80,  1.58), (  3.10,  1.90,  1.15), 20.0, False),
    ("09_pasillo_principal_y_torre.png",    (  1.85, -2.85,  1.58), (  1.85,  4.50,  1.52), 17.0, False),
    ("09b_pasillo_principal_oeste.png",     (  2.45, -1.45,  1.60), ( -9.50, -1.55,  1.48), 18.5, False),
    ("10a_deposito_1.png",                  (  3.18, 11.10,  1.62), (  6.75, 11.45,  0.88), 15.5, False),
    ("10b_deposito_2.png",                  (  3.12, 13.72,  1.48), (  6.80, 14.18,  0.96), 16.0, False),
    ("11_vestibulo_norte.png",              (  1.50, 18.75,  1.54), (  1.55, 22.95,  1.22), 18.0, False),
    ("11b_aula_delta.png",                  (  3.55, 22.48,  1.66), (  5.35, 19.35,  1.12), 18.0, False),
    ("12_aula_eco.png",                     ( -0.65, 22.10,  1.64), ( -4.60, 18.15,  1.12), 15.0, False),
    ("12b_aula_eco_general.png",            ( -6.42, 18.38,  1.62), ( -1.65, 22.45,  1.18), 15.5, False),
    ("12c_aula_eco_anexo_oeste.png",        ( -7.45, 18.50,  1.62), (-11.60, 20.10,  1.14), 15.5, False),
    ("13_balcon_descanso2_y_patio.png",     ( -1.10, 16.75,  1.58), (-11.50, 16.85,  1.15), 20.0, False),
)


def aim_camera(
    cam_obj: bpy.types.Object,
    eye: tuple[float, float, float],
    target: tuple[float, float, float],
    lens: float,
) -> None:
    cam_obj.location = Vector(eye)
    direction = Vector(target) - Vector(eye)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.lens = lens


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene

    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.refresh_devices()
    has_gpu = any(d.type in {"CUDA", "OPTIX", "HIP", "ONEAPI"} for d in prefs.devices)
    scene.cycles.device = "GPU" if has_gpu else "CPU"
    scene.cycles.samples = 48 if has_gpu else 20
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025 if has_gpu else 0.045
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 6 if has_gpu else 4
    scene.cycles.diffuse_bounces = 4 if has_gpu else 3
    scene.cycles.glossy_bounces = 3 if has_gpu else 2
    scene.cycles.transmission_bounces = 6 if has_gpu else 4
    scene.cycles.transparent_max_bounces = 6 if has_gpu else 4
    scene.render.use_persistent_data = True

    scene.render.resolution_x = 960 if has_gpu else 800
    scene.render.resolution_y = 540 if has_gpu else 450
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.use_overwrite = True
    scene.render.use_placeholder = False

    cam_data = bpy.data.cameras.new("_QA_Cam_PA")
    cam_data.clip_start = 0.05
    cam_data.clip_end = 250.0
    cam_obj = bpy.data.objects.new("_QA_Cam_PA", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    col_ceil = bpy.data.collections.get("PA_Techos_Luminarias")
    col_roof = bpy.data.collections.get("PA_Cubierta_Exterior")
    only_raw = os.environ.get("PA_RENDER_ONLY", "").strip()
    only_prefixes = [p.strip() for p in only_raw.split(",") if p.strip()]

    for fname, eye, target, lens, hide_ceil in VIEWS:
        if only_prefixes and not any(fname.startswith(pref) for pref in only_prefixes):
            continue
        if col_ceil is not None:
            col_ceil.hide_render = hide_ceil
        if col_roof is not None:
            col_roof.hide_render = hide_ceil
        aim_camera(cam_obj, eye, target, lens)
        out_path = OUT_DIR / fname
        scene.render.filepath = str(out_path)
        bpy.ops.render.render(write_still=True)
        print(f"[QA PA OK] Renderizado: {out_path.name}")


if __name__ == "__main__":
    main()
