"""
scripts/qa_render_area_deportiva.py

Renderiza las 9 vistas QA y de presentación de `escenas/escena_area_deportiva_colab.blend`
en `renders/area_deportiva_qa/` usando Cycles (GPU si está disponible, o CPU) + OpenImageDenoise
con `transparent_max_bounces = 24`.

Permite filtrar vistas pasando prefijos vía variable de entorno `DEPORTIVA_RENDER_ONLY`
(ejemplo: `DEPORTIVA_RENDER_ONLY=03,05,07`).

Uso:
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" --factory-startup -b "escenas/escena_area_deportiva_colab.blend" --python-exit-code 1 --python "scripts/qa_render_area_deportiva.py"
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import bpy

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_ROOT / "renders" / "area_deportiva_qa"

VIEWS: list[tuple[str, str]] = [
    ("01_aerea_general_suroeste.png", "Cam_01_Aerea_SO"),
    ("02_aerea_general_noreste.png", "Cam_02_Aerea_NE"),
    ("03_acceso_principal_y_sendero.png", "Cam_03_Acceso_Principal"),
    ("04_plaza_central_y_gradas_oeste.png", "Cam_04_Plaza_GradasOeste"),
    ("05_interior_cancha_fiba.png", "Cam_05_Interior_Cancha"),
    ("06_gradas_norte_y_pasillo.png", "Cam_06_Gradas_Norte"),
    ("07_interior_caney_social.png", "Cam_07_Interior_Caney"),
    ("08_parque_este_y_rotonda.png", "Cam_08_Parque_Rotonda"),
    ("09_cenital_ortografica_qa.png", "Cam_09_Cenital_Ortho"),
]


def configure_device(scene: bpy.types.Scene) -> str:
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = backend
            prefs.refresh_devices()
            gpu_devs = [d for d in prefs.devices if d.type == backend]
            if gpu_devs:
                for d in prefs.devices:
                    d.use = (d.type == backend)
                scene.cycles.device = "GPU"
                return f"GPU ({backend}: {gpu_devs[0].name})"
        except Exception:
            continue
    prefs.compute_device_type = "NONE"
    scene.cycles.device = "CPU"
    return "CPU"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    dev_label = configure_device(scene)
    print(f"[QA] Dispositivo Cycles activo: {dev_label}")

    samples = int(os.environ.get("DEPORTIVA_SAMPLES", "22"))
    res_x = int(os.environ.get("DEPORTIVA_RES_X", "1120"))
    res_y = int(os.environ.get("DEPORTIVA_RES_Y", "630"))

    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.035
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 14
    scene.render.use_persistent_data = True
    scene.render.use_overwrite = True
    scene.render.use_placeholder = False

    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    only_raw = os.environ.get("DEPORTIVA_RENDER_ONLY", "").strip()
    only_prefixes = [p.strip() for p in only_raw.split(",") if p.strip()]

    t_all = time.time()
    rendered = 0
    for fname, cam_name in VIEWS:
        if only_prefixes and not any(fname.startswith(p) for p in only_prefixes):
            continue
        cam = bpy.data.objects.get(cam_name)
        assert cam is not None, f"Falta cámara {cam_name} en la escena"
        scene.camera = cam
        out_path = OUT_DIR / fname
        scene.render.filepath = str(out_path.resolve())
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"[OK] Renderizada {fname} ({res_x}x{res_y}, {samples} spp) en {time.time() - t0:.1f}s")
        rendered += 1

    print(f"\n[QA] Completadas {rendered} vistas en {time.time() - t_all:.1f}s -> {OUT_DIR}")


if __name__ == "__main__":
    main()
