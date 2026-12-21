"""
scripts/modulos/m5_simulador_app_piso2/qa_render_m5.py

Renderiza las 9 vistas QA de la Sala APP / TRACON (M5) usando exclusivamente
Cycles CPU local (854x480 en memoria, 16-20 spp, noise_threshold=0.06,
OPENIMAGEDENOISE, use_persistent_data=False). NO altera la resolución nativa
(1920x1080) guardada dentro del .blend.
Soporta `--view 1..9` para ejecutar **1 cámara por subproceso Blender**.

Uso:
  for v in 1 2 3 4 5 6 7 8 9; do
    /home/antigravity/tools/blender-3.6.23-linux-x64/blender --factory-startup -b \
      escenas/trabajo/M5_simulador_app_piso2/escena_app_simulador_m5.blend \
      --python-exit-code 1 --python scripts/modulos/m5_simulador_app_piso2/qa_render_m5.py -- --view $v
  done
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, check_blender_36

DEFAULT_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M5_simulador_app_piso2" / "escena_app_simulador_m5.blend"
DEFAULT_OUT_DIR = PROJECT_ROOT / "renders" / "trabajo" / "M5_qa"

QA_CAMERAS: list[tuple[str, str]] = [
    ("CAM_M5_QA_01_General_Puerta_SE", "01_general_desde_puerta_se.png"),
    ("CAM_M5_QA_02_Consolas_y_Muro_INAC", "02_consolas_radar_y_muro_inac_iuac.png"),
    ("CAM_M5_QA_03_PrimerPlano_Radar_VCCS", "03_primer_plano_radar_svbc_y_vccs.png"),
    ("CAM_M5_QA_04_Instructor_Hacia_Consolas", "04_vista_instructor_hacia_consolas.png"),
    ("CAM_M5_QA_05_Muro_Oeste_Ventana_Sellada", "05_muro_oeste_ventana_sellada_inac.png"),
    ("CAM_M5_QA_06_Rack42U_AC_PuertaSE", "06_esquina_rack42u_ac_evaluadores_se.png"),
    ("CAM_M5_QA_07_Muro_Este_TMA_Pizarra", "07_muro_este_pantalla_tma_pizarra_vor.png"),
    ("CAM_M5_QA_08_Techo_LED_y_Salida_D6", "08_techo_acustico_led_y_salida_d6.png"),
    ("CAM_M5_QA_09_Cenital_Planta", "09_cenital_planta_distribucion.png"),
]

ROOF_HIDE_PREFIXES: tuple[str, ...] = (
    "Torre_Antigua_Nucleo_",
    "Torre_Este_Relieve_",
    "Int7_APP_Losa_Sup",
    "M5_Arq_Cielo_",
    "M5_Arq_Foseado_",
    "M5_Arq_Difusor_",
    "M5_Arq_Exit_Sign_BK",
    "M5_Int_Detector_Humo",
    "M5_Arq_Dintel_Saliente_",
    "M5_Luz_Foseado_",
)


def parse_args(argv: list[str]) -> argparse.Namespace:
    args_list = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser(description="QA Render Cycles CPU local para M5 (1 cámara por subproceso).")
    parser.add_argument("--view", type=int, default=0, help="Índice 1..9 (0 = todas).")
    parser.add_argument("--samples", type=int, default=18, help="Muestras Cycles QA (16-20 recomendado).")
    parser.add_argument("--res-x", type=int, default=854, help="Ancho PNG QA (en memoria; .blend nativo 1920x1080).")
    parser.add_argument("--res-y", type=int, default=480, help="Alto PNG QA (en memoria; .blend nativo 1920x1080).")
    parser.add_argument("--noise-threshold", type=float, default=0.06, help="Adaptive threshold QA.")
    parser.add_argument("--out-dir", type=str, default="", help="Carpeta salida opcional.")
    parser.add_argument("--dry-run", action="store_true", help="Solo validar cámaras.")
    return parser.parse_args(args_list)


def main() -> None:
    ver = check_blender_36()
    args = parse_args(sys.argv)
    print(f"[qa_render_m5] Blender {ver[0]}.{ver[1]}.{ver[2]}")

    if not bpy.data.filepath:
        if not DEFAULT_BLEND.is_file():
            raise FileNotFoundError(f"No existe {DEFAULT_BLEND}")
        bpy.ops.wm.open_mainfile(filepath=str(DEFAULT_BLEND), use_scripts=False)

    out_dir = Path(args.out_dir).resolve() if args.out_dir.strip() else DEFAULT_OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene

    # Forzar Cycles CPU local estricto (sin GPU / sin Colab)
    prefs = bpy.context.preferences
    cycles_prefs = prefs.addons["cycles"].preferences
    cycles_prefs.compute_device_type = "NONE"
    cycles_prefs.get_devices()
    for dev in cycles_prefs.devices:
        dev.use = dev.type == "CPU"

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.render.resolution_x = int(args.res_x)
    scene.render.resolution_y = int(args.res_y)
    scene.render.resolution_percentage = 100
    scene.cycles.samples = max(16, int(args.samples))
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = float(args.noise_threshold)
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.sample_clamp_indirect = 8.0
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 6
    scene.render.use_persistent_data = False
    scene.render.image_settings.file_format = "PNG"

    missing = [cn for cn, _ in QA_CAMERAS if bpy.data.objects.get(cn) is None]
    if missing:
        raise RuntimeError(f"Faltan cámaras QA M5: {missing}")

    if args.view:
        if not (1 <= args.view <= len(QA_CAMERAS)):
            raise RuntimeError(f"--view={args.view} fuera de rango (1..{len(QA_CAMERAS)})")
        selected = [QA_CAMERAS[args.view - 1]]
    else:
        selected = QA_CAMERAS

    roof_hide_names = sorted(
        o.name
        for o in bpy.data.objects
        if o.name.startswith(ROOF_HIDE_PREFIXES)
    )
    print(f"[qa_render_m5] CPU local | {scene.render.resolution_x}x{scene.render.resolution_y} | {scene.cycles.samples} spp | OIDN | persistent_data=False")
    print(f"[qa_render_m5] Objetos de techo ocultables en cenital: {len(roof_hide_names)}")

    if args.dry_run:
        for cn, fn in selected:
            print(f"  [DRY-RUN] {cn} -> {fn}")
        return

    summary_path = out_dir / "qa_render_summary.json"
    summary: dict[str, Any] = {}
    if summary_path.is_file():
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except Exception:
            summary = {}
    timings_by_file: dict[str, dict[str, Any]] = {
        t["file"]: t for t in summary.get("timings", []) if isinstance(t, dict) and "file" in t
    }

    # También ocultar los objetos M5_Luz_Area si se necesitara? NO, mantener luz foseado o ajustar
    # En vista cenital usamos iluminación de techo temporal si se oculta foseado
    for cn, fn in selected:
        cam_obj = bpy.data.objects[cn]
        scene.camera = cam_obj
        out_png = out_dir / fn
        scene.render.filepath = str(out_png)

        hidden_prev: dict[str, bool] = {}
        temp_light_obj: bpy.types.Object | None = None
        orig_exp = scene.view_settings.exposure
        try:
            if "cenital" in fn:
                for nm in roof_hide_names:
                    ob = bpy.data.objects.get(nm)
                    if ob is not None:
                        hidden_prev[nm] = ob.hide_render
                        ob.hide_render = True
                # Luz cenital suave para lectura arquitectónica de planta (no oscurecida)
                ld = bpy.data.lights.new("TMP_M5_Cenital_Fill", type="AREA")
                ld.energy = 115.0
                ld.size = 5.3
                ld.size_y = 5.5
                ld.color = (0.94, 0.96, 1.0)
                temp_light_obj = bpy.data.objects.new("TMP_M5_Cenital_Fill", ld)
                temp_light_obj.location = (-2.99, 30.18, 11.02)
                temp_light_obj.visible_camera = False
                scene.collection.objects.link(temp_light_obj)
                scene.view_settings.exposure = -0.15

            print(f"[qa_render_m5] Renderizando {cn} -> {out_png.name} ...", flush=True)
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            dt = round(time.time() - t0, 2)
        finally:
            scene.view_settings.exposure = orig_exp
            if temp_light_obj is not None:
                ld = temp_light_obj.data
                bpy.data.objects.remove(temp_light_obj, do_unlink=True)
                bpy.data.lights.remove(ld)
            for nm, prev in hidden_prev.items():
                ob = bpy.data.objects.get(nm)
                if ob is not None:
                    ob.hide_render = prev

        if not out_png.is_file() or out_png.stat().st_size == 0:
            raise RuntimeError(f"Render falló o está vacío: {out_png}")
        kb = out_png.stat().st_size / 1024.0
        print(f"[qa_render_m5] OK {out_png.name} en {dt:.2f} s ({kb:.1f} KB)", flush=True)
        timings_by_file[fn] = {
            "camera": cn,
            "file": fn,
            "seconds": dt,
            "size_bytes": out_png.stat().st_size,
            "samples": scene.cycles.samples,
            "res": f"{scene.render.resolution_x}x{scene.render.resolution_y}",
        }

    timings_list = [timings_by_file[fn] for _, fn in QA_CAMERAS if fn in timings_by_file]
    summary = {
        "module": "M5",
        "backend": "CPU",
        "denoiser": "OPENIMAGEDENOISE",
        "persistent_data": False,
        "resolution": f"{scene.render.resolution_x}x{scene.render.resolution_y}",
        "samples": scene.cycles.samples,
        "noise_threshold": scene.cycles.adaptive_threshold,
        "blender_version": ".".join(map(str, bpy.app.version)),
        "blend_filepath": bpy.data.filepath,
        "rendered_count": len(timings_list),
        "total_seconds": round(sum(t["seconds"] for t in timings_list), 2),
        "timings": timings_list,
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[qa_render_m5] Resumen actualizado: {summary_path}")


if __name__ == "__main__":
    main()
