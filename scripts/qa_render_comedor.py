"""
scripts/qa_render_comedor.py

Renderiza 6 vistas QA en Cycles (960x540 + planta ortográfica 1280x860,
48 samples, OPENIMAGEDENOISE) de `escenas/escena_comedor.blend` en
`renders/comedor_qa/` sin modificar el archivo .blend.

Uso:
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" --factory-startup -b "escenas/escena_comedor.blend" --python-exit-code 1 --python "scripts/qa_render_comedor.py"
"""
from __future__ import annotations

import os
from pathlib import Path

import bpy
from mathutils import Euler, Vector

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_ROOT / "renders" / "comedor_qa"

ROOF_CUTAWAY_NAMES = (
    "Cubierta_Losa_Superior",
    "Parapeto_Retorno_Sur",
    "Parapeto_Retorno_Norte",
    "Parapeto_Retorno_Oeste",
    "Muro_Cocina_Oeste_Sup",
    "Muro_Cocina_Norte_Sup",
    "Muro_ModuloBano_Este_Sup",
    "Muro_Bano1_Sur_Sup",
    "Muro_Bano2_Norte_Sup",
)
TOP_EXTRA_HIDE_NAMES = (
    "Fachada_Este_Parapeto_Blanco",
)


def aim_camera(
    cam_obj: bpy.types.Object,
    eye: tuple[float, float, float],
    target: tuple[float, float, float],
    lens: float,
) -> None:
    cam_obj.data.type = "PERSP"
    cam_obj.data.lens = lens
    cam_obj.location = Vector(eye)
    direction = Vector(target) - Vector(eye)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def configure_cycles(scene: bpy.types.Scene, samples: int = 48) -> None:
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.refresh_devices()
    has_gpu = False
    for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = backend
            prefs.refresh_devices()
            devs = [d for d in prefs.devices if d.type == backend]
            if devs:
                for d in prefs.devices:
                    d.use = (d.type == backend)
                has_gpu = True
                print(f"[QA Comedor] Usando GPU Cycles ({backend}): {[d.name for d in devs]}")
                break
        except Exception:
            continue
    scene.cycles.device = "GPU" if has_gpu else "CPU"
    if not has_gpu:
        print("[QA Comedor] Usando CPU Cycles")
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 4
    scene.render.use_persistent_data = True
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.use_overwrite = True
    scene.render.use_placeholder = False


def set_cutaway_visibility(hide_ceil: bool, hide_parapet: bool) -> None:
    col_ceil = bpy.data.collections.get("Comedor_Techos_Luminarias")
    if col_ceil is not None:
        col_ceil.hide_render = hide_ceil
    col_logos = bpy.data.collections.get("Comedor_Fachada_Logos_3D")
    if col_logos is not None:
        col_logos.hide_render = hide_parapet
    for oname in ROOF_CUTAWAY_NAMES:
        ob = bpy.data.objects.get(oname)
        if ob is not None:
            ob.hide_render = hide_ceil
    for oname in TOP_EXTRA_HIDE_NAMES:
        ob = bpy.data.objects.get(oname)
        if ob is not None:
            ob.hide_render = hide_parapet
    for ob in bpy.data.objects:
        if ob.name.startswith("Vecino_"):
            ob.hide_render = hide_parapet


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    configure_cycles(scene, samples=24)

    cam_data = bpy.data.cameras.new("_QA_Cam_Comedor")
    cam_data.clip_start = 0.05
    cam_data.clip_end = 250.0
    cam_obj = bpy.data.objects.new("_QA_Cam_Comedor", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    only_raw = os.environ.get("COMEDOR_RENDER_ONLY", "").strip()
    only_prefixes = [p.strip() for p in only_raw.split(",") if p.strip()]

    def should_render(fname: str) -> bool:
        return not only_prefixes or any(fname.startswith(pref) for pref in only_prefixes)

    # 1. Planta ortográfica cenital 1:1 (techos, cubierta y parapeto ocultos)
    f_top = "01_planta_ortografica_sin_techo.png"
    if should_render(f_top):
        set_cutaway_visibility(hide_ceil=True, hide_parapet=True)
        scene.render.resolution_x = 1280
        scene.render.resolution_y = 860
        cam_obj.data.type = "ORTHO"
        cam_obj.data.ortho_scale = 18.2
        cam_obj.location = Vector((7.725, 4.975, 16.0))
        cam_obj.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        scene.render.filepath = str(OUT_DIR / f_top)
        bpy.ops.render.render(write_still=True)
        print(f"[QA Comedor OK] Renderizado: {f_top}")

    # Vistas perspectivas 16:9
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    persp_views = (
        # (fname, eye, target, lens, hide_ceil, hide_parapet)
        ("02_isometrica_general_sin_techo.png",  (23.20, 18.750, 14.60), ( 7.55, 4.750, 0.85), 27.0, True,  True),
        ("03_fachada_exterior_comedor.png",      (28.40,  4.975,  2.15), (15.55, 4.975, 2.35), 31.0, False, False),
        ("04_salon_comedor_desde_acceso.png",    (14.92,  4.975,  1.56), ( 1.65, 4.975, 1.40), 19.5, False, False),
        ("05_salon_comedor_hacia_acceso.png",    ( 2.35,  2.150,  1.60), (14.40, 5.450, 1.35), 21.0, False, False),
        ("06_interior_sanitario_sur.png",        ( 0.14,  4.740,  1.46), ( 1.32, 3.960, 0.86), 14.5, False, False),
        ("07_interior_cocina_calentamiento.png", (14.36,  3.450,  1.54), (14.52, 1.250, 0.94), 14.5, False, False),
    )

    for fname, eye, tgt, lens, h_ceil, h_par in persp_views:
        if not should_render(fname):
            continue
        set_cutaway_visibility(hide_ceil=h_ceil, hide_parapet=h_par)
        aim_camera(cam_obj, eye, tgt, lens)
        scene.render.filepath = str(OUT_DIR / fname)
        bpy.ops.render.render(write_still=True)
        print(f"[QA Comedor OK] Renderizado: {fname}")


if __name__ == "__main__":
    main()
