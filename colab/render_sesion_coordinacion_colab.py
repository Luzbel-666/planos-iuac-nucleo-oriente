"""
colab/render_sesion_coordinacion_colab.py

Renderiza las 8 vistas de Coordinación Académica en Google Colab GPU (Cycles OPTIX/CUDA)
usando Blender 3.6.23 LTS sobre `escenas/escena_ala_este_planta_baja.blend` (Ala Este — Planta Baja).

Uso:
    blender --background escenas/escena_ala_este_planta_baja.blend \
      --python colab/render_sesion_coordinacion_colab.py -- \
      --output-dir renders/coordinacion_academica_colab \
      --width 1920 --height 1080 --samples 96
"""
import argparse
import os
import sys
import time
import bpy
from mathutils import Vector


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--output-dir", required=True)
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--samples", type=int, default=96)
    p.add_argument("--noise-threshold", type=float, default=0.02)
    return p.parse_args(argv)


def enable_cycles_gpu(scene):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons.get("cycles")
    activated = False
    if prefs:
        cp = prefs.preferences
        for dev_type in ("OPTIX", "CUDA"):
            try:
                cp.compute_device_type = dev_type
                cp.get_devices()
                gpu_devs = [d for d in cp.devices if d.type != "CPU"]
                if gpu_devs:
                    for d in cp.devices:
                        d.use = d.type != "CPU"
                    scene.cycles.device = "GPU"
                    print(f"[Colab GPU] Activado Cycles con {dev_type}: {[d.name for d in gpu_devs]}", flush=True)
                    activated = True
                    break
            except Exception as e:
                print(f"[Colab GPU] {dev_type} no disponible: {e}", flush=True)
    if not activated:
        scene.cycles.device = "CPU"
        print("[Colab GPU] AVISO: No se detectó GPU CUDA/OPTIX, usando CPU.", flush=True)


def main():
    args = parse_args()
    os.makedirs(args.output_dir, exist_ok=True)

    scene = bpy.context.scene
    enable_cycles_gpu(scene)

    scene.cycles.samples = args.samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = args.noise_threshold
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.render.use_persistent_data = True

    scene.render.resolution_x = args.width
    scene.render.resolution_y = args.height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.use_overwrite = True

    # Identificar paneles de techo de 02_Techos_LED sobre Coordinación
    techos = bpy.data.objects.get("02_Techos_LED")
    coord_ceil_panels = []
    if techos:
        for ch in techos.children:
            if ch.type == "MESH" and ch.bound_box:
                pts = [ch.matrix_world @ Vector(b) for b in ch.bound_box]
                mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
                mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
                if mx.x >= 8.0 and mn.x <= 15.5 and mx.y >= 17.5 and mn.y <= 23.5:
                    coord_ceil_panels.append(ch)
    print(f"[Colab] Paneles de techo sobre Coordinación: {len(coord_ceil_panels)}", flush=True)

    cam_data = bpy.data.cameras.new("Colab_Sesion_CamData")
    cam_obj = bpy.data.objects.new("Colab_Sesion_Cam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    views = [
        ("01_vista_cenital_general.png",    True,  (11.75, 17.60, 9.60), (11.75, 20.55, 0.50), 24.0),
        ("02_pasillo_central_norte.png",    False, (11.75, 17.75, 1.55), (11.75, 23.00, 1.15), 22.0),
        ("03_estacion_pared_norte.png",     False, (11.75, 20.85, 1.80), (11.75, 23.25, 1.10), 26.0),
        ("04_oficina_privada_interior.png", False, (10.22, 20.80, 1.62), (8.95, 22.35, 0.95),  22.0),
        ("05_oficina_privada_cenital.png",  True,  (9.25, 19.85, 5.80),  (9.25, 22.15, 0.50),  26.0),
        ("06_cubiculo_NE.png",              False, (12.60, 20.85, 1.65), (14.45, 22.35, 0.95), 22.0),
        ("07_cubiculo_SO_pizarra.png",      False, (10.90, 19.50, 1.60), (8.95, 18.55, 0.95),  20.0),
        ("08_cubiculo_SE_pizarra.png",      False, (12.50, 19.55, 1.60), (14.35, 18.50, 0.95), 20.0),
    ]

    t_total = time.perf_counter()
    for fname, hide_ceil, loc, target, lens in views:
        for p in coord_ceil_panels:
            p.hide_render = hide_ceil
        cam_obj.data.lens = lens
        cam_obj.location = Vector(loc)
        direction = Vector(target) - cam_obj.location
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        bpy.context.view_layer.update()
        out_path = os.path.join(args.output_dir, fname)
        scene.render.filepath = out_path
        print(f"[Colab] Renderizando {fname} ({args.width}x{args.height}, {args.samples} muestras)...", flush=True)
        t_view = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        view_elapsed = time.perf_counter() - t_view
        print(f"[Colab] Listo: {out_path} ({view_elapsed:.1f} s)", flush=True)

    total_elapsed = time.perf_counter() - t_total
    print(f"[Colab] ¡Las 8 vistas de Coordinación Académica han terminado! (Tiempo total: {total_elapsed:.1f} s)", flush=True)


if __name__ == "__main__":
    main()
