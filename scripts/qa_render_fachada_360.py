"""
scripts/qa_render_fachada_360.py

Renderiza las 8 vistas QA en Cycles (GPU automática con fallback CPU + OpenImageDenoise)
de `escenas/escena_fachada_360.blend` en `renders/fachada_360/`:
  1. 01_frente_hero_propuesta.png
  2. 02_acceso_iuac_detalle.png
  3. 03_portico_baer_y_torre_vidrio.png
  4. 04_aerea_34_noreste_ala_iuac.png
  5. 05_aerea_34_sureste_ala_guardia.png
  6. 06_airside_plataforma_posterior.png
  7. 07_detalle_cabina_twr_y_mirador.png
  8. 08_planta_cenital_ortho_360.png

Uso:
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" --factory-startup -b "escenas/escena_fachada_360.blend" --python-exit-code 1 --python "scripts/qa_render_fachada_360.py" -- --samples 48
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bpy

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_ROOT / "renders" / "fachada_360"

VIEWS = [
    ("1", "Cam_01_Frente_Hero_Propuesta", "01_frente_hero_propuesta.png", 1280, 720),
    ("2", "Cam_02_Acceso_IUAC_Detalle", "02_acceso_iuac_detalle.png", 1280, 854),
    ("3", "Cam_03_Portico_BAER_y_Torre", "03_portico_baer_y_torre_vidrio.png", 1280, 720),
    ("4", "Cam_04_Aerea_34_Noreste_IUAC", "04_aerea_34_noreste_ala_iuac.png", 1280, 720),
    ("5", "Cam_05_Aerea_34_Sureste_Guardia", "05_aerea_34_sureste_ala_guardia.png", 1280, 720),
    ("6", "Cam_06_Airside_Plataforma_34", "06_airside_plataforma_posterior.png", 1280, 720),
    ("7", "Cam_07_Detalle_Cabina_TWR_Mirador", "07_detalle_cabina_twr_y_mirador.png", 1280, 854),
    ("8", "Cam_08_Planta_Cenital_Ortho_360", "08_planta_cenital_ortho_360.png", 1280, 1000),
    ("9", "Cam_09_Aerea_Estacionamiento_Completo", "09_aerea_estacionamiento_completo.png", 1280, 720),
    ("10", "Cam_10_Cenital_Estacionamiento_Satelital", "10_cenital_estacionamiento_satelital.png", 1280, 1280),
    ("11", "Cam_11_Torre_Este_Escaleras_Rojas", "11_torre_este_escaleras_rojas.png", 1280, 854),
    ("12", "Cam_12_Ala_Izquierda_Volado_Tricolor", "12_ala_izq_volado_tricolor.png", 1280, 720),
    ("13", "Cam_13_Alzado_Ortho_Frontal_Sur", "13_alzado_ortho_frontal_sur.png", 1600, 520),
    ("14", "Cam_14_Alzado_Ortho_Posterior_Airside", "14_alzado_ortho_posterior_airside.png", 1600, 520),
    ("15", "Cam_15_Alzado_Ortho_Lateral_Este_IUAC", "15_alzado_ortho_lateral_este_iuac.png", 1440, 540),
    ("16", "Cam_16_Alzado_Ortho_Lateral_Oeste_Guardia", "16_alzado_ortho_lateral_oeste_guardia.png", 1440, 540),
    ("17", "Cam_17_Match_P31_Ala_Izq", "17_match_P31_ala_izq.png", 1280, 720),
    ("18", "Cam_18_Match_P32_Central_Oeste", "18_match_P32_central_oeste.png", 1280, 720),
    ("19", "Cam_19_Match_VID08_Volado_SW", "19_match_VID08_volado_sw.png", 960, 1280),
    ("20", "Cam_20_Ortho_Ala_Izq_Zoom", "20_ortho_ala_izq_zoom.png", 1600, 560),
    ("21", "Cam_21_Match_P33_PA_Oeste", "21_match_P33_pa_oeste.png", 1280, 720),
    ("22", "Cam_22_Match_VID04_Galeria_Oeste", "22_match_VID04_galeria_oeste.png", 960, 1280),
    ("23", "Cam_23_Match_Torre_Escalera_Roja", "23_match_torre_escalera_roja.png", 960, 1280),
    ("24", "Cam_24_QA_Zona1_Galeria_Escalera", "24_qa_zona1_galeria_escalera.png", 1280, 720),
    ("25", "Cam_25_QA_Zona2_Torre_P3_Medidas", "25_qa_zona2_torre_p3_medidas.png", 1280, 720),
    ("26", "Cam_26_QA_Zona3_PatioAC_Oeste_Hundido", "26_qa_zona3_patioac_oeste_hundido.png", 1280, 720),
    ("27", "Cam_27_QA_AzoteaEste_Cenital", "27_qa_azoteaeste_cenital.png", 1080, 1080),
    ("28", "Cam_28_QA_AzoteaEste_Match_f1454", "28_qa_azoteaeste_match_f1454.png", 960, 1280),
    ("29", "Cam_29_QA_AzoteaEste_Aerea_SE", "29_qa_azoteaeste_aerea_se.png", 1280, 720),
    ("30", "Cam_30_QA_MiradorSur_Aerea_SE", "30_qa_miradorsur_aerea_se.png", 1280, 720),
    ("31", "Cam_31_QA_MiradorSur_Match_s018", "31_qa_miradorsur_match_s018.png", 1280, 720),
    ("32", "Cam_32_QA_MiradorSur_Match_f2095", "32_qa_miradorsur_match_f2095.png", 1280, 720),
    ("33", "Cam_33_QA_Terraza_Charlie_Detalle", "33_qa_terraza_charlie_detalle.png", 1280, 720),
    ("34", "Cam_34_QA_Palmas_Bismarckia_SW", "34_qa_palmas_bismarckia_sw.png", 1280, 720),
    ("35", "Cam_35_QA_Estac_Oeste_Techos_VID08", "35_qa_estac_oeste_techos_vid08.png", 960, 1280),
    ("36", "Cam_36_QA_Airside_Voladizo_Blanco", "36_qa_airside_voladizo_blanco.png", 1280, 720),
    ("37", "Cam_37_QA_Porton_Casilla_Este", "37_qa_porton_casilla_este.png", 1280, 720),
    ("38", "Cam_38_QA_Caseta_Salida_Sur_y_Paso", "38_qa_caseta_salida_sur_y_paso.png", 1280, 720),
    ("39", "Cam_39_Int_HallPB_Portal_P01", "39_int_hallpb_portal_p01.png", 960, 1280),
    ("40", "Cam_40_Int_Escalera_Curva_P07", "40_int_escalera_curva_p07.png", 960, 1280),
    ("41", "Cam_41_Int_Tableros_P12", "41_int_tableros_p12.png", 1280, 960),
    ("42", "Cam_42_Int_Llegada_PA_Cuadro_P18", "42_int_llegada_pa_cuadro_p18.png", 960, 1280),
    ("43", "Cam_43_Int_Vestibulo_PA_Ventanal_P20", "43_int_vestibulo_pa_ventanal_p20.png", 1280, 960),
    ("44", "Cam_44_Int_Pasillo_Principal_P22", "44_int_pasillo_principal_p22.png", 960, 1280),
    ("45", "Cam_45_Int_Remate_Bano_VID04", "45_int_remate_bano_vid04.png", 720, 1280),
    ("46", "Cam_46_Int_Galeria_GNB_Escudos_VID04", "46_int_galeria_gnb_escudos_vid04.png", 720, 1280),
    ("47", "Cam_47_Int_Pasillo12_Afiche_Marmol", "47_int_pasillo12_afiche_marmol.png", 720, 1280),
    ("48", "Cam_48_Int_Pasillo_Banca_Turquesa", "48_int_pasillo_banca_turquesa.png", 720, 1280),
    ("49", "Cam_49_Int_Escalera_OjoBuey", "49_int_escalera_ojobuey.png", 720, 1280),
    ("50", "Cam_50_Int_Sala_APP_Corcho_Casillero", "50_int_sala_app_corcho_casillero.png", 720, 1280),
    ("51", "Cam_51_Int_Sala_APP_Gabinete", "51_int_sala_app_gabinete.png", 720, 1280),
    ("52", "Cam_52_Int_Bajo_Escalera_P10", "52_int_bajo_escalera_p10.png", 1280, 960),
    ("53", "Cam_53_Int_Descanso_Curvo_P16", "53_int_descanso_curvo_p16.png", 1280, 960),
    ("54", "Cam_54_Int_Escalera_OjoBuey_Sup", "54_int_escalera_ojobuey_sup.png", 720, 1280),
    ("55", "Cam_55_Int_Escalera_RejaNorte", "55_int_escalera_rejanorte.png", 720, 1280),
]

ORTHO_OCCLUDER_PREFIXES = (
    "Entorno_Palma",
    "Entorno_Arbol",
    "Estac_Arbol",
    "Jardin_Guardia_Arbol",
    "Jardin_Guardia_Palma",
    "Avenida_Palmera",
    "Contexto_",
    "Isla_Divisoria_",
    "Estac_Edif_Aux",
    "Estac_Caseta",
    "Torre_Iluminacion_Estac",
    "Guardia_Caseta",
    "Guardia_Letrero",
    "Estac_Oeste_Cerca",
    "Estac_Este_",
    "Estac_Farola",
    "Barrera",
    "Bolardo",
    "Isla_Lector",
    "Lector_Izq",
    "Banca_",
    "Entorno_Arbusto",
    "Isla_Cordyline",
    "Cesped_3D",
    "Isla_Luminaria",
)


ENCLOSED_INT_VIEWS = {"39", "42", "44", "45", "47", "48", "55"}
ENCLOSED_INT_OCCLUDER_PREFIXES = (
    "Estac_Arbol",
    "Avenida_Palmera",
    "Cesped_3D",
    "Contexto_",
)


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--views", default="1,2,3,4,5,6,7,8,9,10")
    p.add_argument("--samples", type=int, default=48)
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--max-bounces", type=int, default=6)
    return p.parse_args(argv)


def configure_cycles(scene: bpy.types.Scene, samples: int, max_bounces: int = 6) -> None:
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.refresh_devices()
    has_gpu = False
    for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            devs = [d for d in prefs.devices if d.type == backend]
            if devs:
                for d in devs:
                    d.use = True
                has_gpu = True
                print(f"[QA] Usando GPU Cycles ({backend}): {[d.name for d in devs]}")
                break
        except Exception:
            continue
    scene.cycles.device = "GPU" if has_gpu else "CPU"
    if not has_gpu:
        print("[QA] Usando CPU Cycles")

    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = max_bounces
    scene.cycles.diffuse_bounces = min(3, max_bounces)
    scene.cycles.glossy_bounces = min(3, max_bounces)
    scene.cycles.transmission_bounces = min(6, max(2, max_bounces))
    scene.cycles.transparent_max_bounces = 16 if max_bounces <= 4 else 24
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.resolution_percentage = 100


def main() -> None:
    args = parse_args()
    wanted = {v.strip() for v in args.views.split(",") if v.strip()}
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    scene = bpy.context.scene
    configure_cycles(scene, samples=args.samples, max_bounces=args.max_bounces)

    # Agrupar vistas por visibilidad para evitar reconstrucciones repetidas de BVH en Cycles
    ortho_ids = {"13", "14", "15", "16", "20"}
    selected = [v for v in VIEWS if v[0] in wanted]
    open_views = [v for v in selected if v[0] not in ortho_ids and v[0] not in ENCLOSED_INT_VIEWS]
    enclosed_views = [v for v in selected if v[0] in ENCLOSED_INT_VIEWS]
    ortho_views = [v for v in selected if v[0] in ortho_ids]

    def _render_group(group: list, hide_mode: str) -> None:
        if not group:
            return
        hidden_prev = []
        if hide_mode == "ortho":
            env_col = bpy.data.collections.get("06_Ext_Vialidad_y_Entorno")
            if env_col is not None:
                for obj in env_col.objects:
                    if obj.name.startswith(ORTHO_OCCLUDER_PREFIXES):
                        hidden_prev.append((obj, obj.hide_render))
                        obj.hide_render = True
            veh_col = bpy.data.collections.get("06b_Ext_Vehiculos_Estacionamiento")
            if veh_col is not None:
                for obj in veh_col.objects:
                    hidden_prev.append((obj, obj.hide_render))
                    obj.hide_render = True
        elif hide_mode == "enclosed":
            env_col = bpy.data.collections.get("06_Ext_Vialidad_y_Entorno")
            if env_col is not None:
                for obj in env_col.objects:
                    if obj.name.startswith(ENCLOSED_INT_OCCLUDER_PREFIXES):
                        hidden_prev.append((obj, obj.hide_render))
                        obj.hide_render = True
            veh_col = bpy.data.collections.get("06b_Ext_Vehiculos_Estacionamiento")
            if veh_col is not None:
                for obj in veh_col.objects:
                    hidden_prev.append((obj, obj.hide_render))
                    obj.hide_render = True
        try:
            for vid, cam_name, fname, rx, ry in group:
                cam = bpy.data.objects.get(cam_name)
                assert cam is not None and cam.type == "CAMERA", f"Falta cámara: {cam_name}"
                scene.camera = cam
                sx = max(2, int(round(rx * args.scale)))
                sy = max(2, int(round(ry * args.scale)))
                sx += sx % 2
                sy += sy % 2
                scene.render.resolution_x = sx
                scene.render.resolution_y = sy
                out_p = OUT_DIR / fname
                scene.render.filepath = str(out_p.resolve())
                print(f"[RENDER {vid}/{len(VIEWS)}] {cam_name} -> {fname} ({sx}x{sy}, {args.samples} samples)", flush=True)
                bpy.ops.render.render(write_still=True)
                assert out_p.exists() and out_p.stat().st_size > 10_000, f"Render vacío o faltante: {out_p}"
                rendered.append(fname)
        finally:
            for obj, prev_h in hidden_prev:
                obj.hide_render = prev_h

    rendered = []
    _render_group(open_views, "open")
    _render_group(enclosed_views, "enclosed")
    _render_group(ortho_views, "ortho")

    print(f"[OK] {len(rendered)} vistas 360° renderizadas en {OUT_DIR}: {rendered}", flush=True)


if __name__ == "__main__":
    main()
