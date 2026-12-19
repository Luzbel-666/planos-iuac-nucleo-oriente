"""
Generador del Paquete Técnico de Investigación 360° de la Fachada del Terminal
IUAC Núcleo Oriente — Aeropuerto Internacional G/D José Antonio Anzoátegui (SVBC / BLA)

Produce en 03_Recursos y Scripts/Recursos/Investigacion_Fachada/:
  1. especificacion_fachada_completa_iuac.json
  2. lamina_01_huella_satelital_multinivel.png
  3. lamina_02_alzados_4_fachadas_360.png
  4. lamina_03_diagnostico_empalme_blender.png
"""
from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

import matplotlib.image as mpimg
import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np


SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent.parent
RESOURCES_DIR = SCRIPT_DIR.parent / "Recursos"
OUT_DIR = RESOURCES_DIR / "Investigacion_Fachada"
LOGO_PATH = RESOURCES_DIR / "logo_iuac_tight.png"
if not LOGO_PATH.exists():
    LOGO_PATH = RESOURCES_DIR / "logo_iuac.png"

ARTIFACT_DIR = Path(
    r"C:\Users\javie\.gemini\antigravity\brain\7b9fb4f3-b29f-477c-900d-5239ea679a02"
)
CACHE_PATH = ARTIFACT_DIR / "scratch" / "geodata_cache.json"

# Paleta institucional IUAC / BAER
C_NAVY = "#0B2847"
C_RED = "#D8232A"
C_BLUE_FACADE = "#1B4F9C"
C_BLUE_DARK = "#123A73"
C_BLUE_GLASS = "#3A86C8"
C_GLASS_DARK = "#1B334B"
C_WHITE = "#FFFFFF"
C_CONCRETE = "#DCE2E8"
C_TWR_RED = "#B81D24"
C_SLATE = "#4A5568"
C_GRID = "#CBD5E1"


def merc_y(lat_deg: float) -> float:
    return math.log(math.tan(math.pi / 4.0 + math.radians(lat_deg) / 2.0))


def load_geodata():
    cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    coords = cache["way_118845960"]  # list of [lat, lon]
    lat0, lon0 = coords[0]
    m_lat = 110606.0
    m_lon = 111320.0 * math.cos(math.radians(lat0))

    xy = [((lon - lon0) * m_lon, (lat - lat0) * m_lat) for lat, lon in coords]
    # Edge 12 -> 13 is the 56.66m straight airside apron wall
    x1, y1 = xy[12]
    x2, y2 = xy[13]
    ang12 = math.atan2(y2 - y1, x2 - x1)
    theta = -ang12

    uv_raw = [
        (x * math.cos(theta) - y * math.sin(theta), x * math.sin(theta) + y * math.cos(theta))
        for x, y in xy
    ]
    min_u = min(p[0] for p in uv_raw)
    min_v = min(p[1] for p in uv_raw)

    def latlon_to_uv(lat: float, lon: float):
        x = (lon - lon0) * m_lon
        y = (lat - lat0) * m_lat
        u = x * math.cos(theta) - y * math.sin(theta) - min_u
        v = x * math.sin(theta) + y * math.cos(theta) - min_v
        return u, v

    def uv_to_ext(u: float, v: float):
        # X_ext: +Right (NNE, Ala IUAC), 0 at junction between Glass Tower and Ala IUAC
        # Y_ext: +Airside (WNW, Plataforma), 0 at Ala IUAC front facade (V=45.60)
        return 45.16 - u, 45.60 - v

    uv = [(p[0] - min_u, p[1] - min_v) for p in uv_raw]
    ext = [uv_to_ext(u, v) for u, v in uv]

    pc_uv = [latlon_to_uv(lat, lon) for lat, lon in cache.get("way_803704533", [])]
    pc_ext = [uv_to_ext(u, v) for u, v in pc_uv]

    gps_ext = []
    for g in cache.get("gps_photos", []):
        u, v = latlon_to_uv(g["lat"], g["lon"])
        xe, ye = uv_to_ext(u, v)
        gps_ext.append({**g, "u": round(u, 2), "v": round(v, 2), "x_ext": round(xe, 2), "y_ext": round(ye, 2)})

    return {
        "cache": cache,
        "coords_latlon": coords,
        "uv": uv,
        "ext": ext,
        "pc_latlon": cache.get("way_803704533", []),
        "pc_ext": pc_ext,
        "gps_ext": gps_ext,
        "ang12_deg": math.degrees(ang12),
    }


def export_spec_json(geo: dict) -> dict:
    verts = []
    for i, ((lat, lon), (u, v), (xe, ye)) in enumerate(
        zip(geo["coords_latlon"], geo["uv"], geo["ext"])
    ):
        verts.append(
            {
                "index": i,
                "lat": round(lat, 7),
                "lon": round(lon, 7),
                "u_m": round(u, 2),
                "v_m": round(v, 2),
                "x_ext_m": round(xe, 2),
                "y_ext_m": round(ye, 2),
            }
        )

    spec = {
        "meta": {
            "edificio": "Terminal de Aviación General (Antiguo Terminal Nacional) — Aeropuerto Internacional G/D José Antonio Anzoátegui",
            "iata": "BLA",
            "oaci": "SVBC",
            "ubicacion": "Barcelona, Estado Anzoátegui, Venezuela",
            "administrador": "Bolivariana de Aeropuertos (BAER S.A.) / INAC / IUAC Núcleo Oriente",
            "coordenadas_centro_gps": {"lat": 10.108024, "lon": -64.686158},
            "fuentes_verificadas": [
                "OpenStreetMap Way 118845960 (36 vértices) + Way 803704533 (Marquesina cubierta) + Way 118845944 (Plataforma)",
                "ArcGIS World Imagery (Zoom 17, sin nubes) rectificada métricamente en (X_ext, Y_ext)",
                "45 fotografías originales .DNG con EXIF GPS (IMG_5707..IMG_5756) + fotografías 2026 de campo y Torre/Escaleras",
                "Planos arquitectónicos oficiales IUAC (Planta Baja RAO, Planta Alta, Piso 2 APP, Piso 3 TWR)",
                "Dossier de Fotos y registros fotográficos multi-época del repositorio",
                "Levantamiento 3D histórico MDLX Terminal_2_IUAC.glb (SVBC - Barcelona) con texturas fotográficas Airside reales (TERMINAL2, TERMINAL2_0, TERMINAL2_1, PARED_T2, TECHO_H)",
                "Integración georreferenciada del complejo aeroportuario SVBC (pistas 15/33 y 02/20, plataformas, HANAGARES_1, HANAGARES_2, aduanaseniat, SVBC_Terminal)",
            ],
            "dimensiones_envolvente_total_m": {
                "ancho_frente_total_x": 100.56,
                "profundidad_total_con_marquesina_y": 72.50,
                "profundidad_cuerpo_edificado_y": 50.48,
                "altura_maxima_cabina_twr_z": 17.20,
                "altura_maxima_antenas_z": 21.62,
            },
        },
        "sistema_coordenadas": {
            "descripcion": "Sistema métrico unificado alineado con escenas/escena_ala_este_planta_baja.blend (Ala Este — Planta Baja RAO)",
            "origen_x0": "Unión entre la Torre Cilíndrica Acristalada (-X) y el Ala Derecha IUAC (+X)",
            "origen_y0": "Plano de fachada frontal del Ala Derecha IUAC (Recepción Principal)",
            "orientacion_geografica_real": {
                "normal_frente_landside_y_neg": "Azimut 79.77° (Este-Noreste, hacia estacionamiento y Av. Aeropuerto)",
                "normal_posterior_airside_y_pos": "Azimut 259.77° (Oeste-Suroeste, hacia plataforma de aeronaves y pista)",
                "eje_x_pos_ala_derecha_iuac": "Azimut 349.77° (Norte-Noroeste)",
                "eje_x_neg_ala_izquierda_guardia": "Azimut 169.77° (Sur-Sureste)",
            },
            "transformacion_osm_a_ext": "x_ext = 45.16 - U; y_ext = 45.60 - V",
        },
        "niveles_verticales_z_m": {
            "acera_exterior": 0.00,
            "antepecho_ventanales_pb": 0.45,
            "dintel_puerta_doble_pb": 2.18,
            "cielo_raso_loggia_pb": 2.85,
            "plafon_marquesina_baer": 3.60,
            "entrecalle_friso_pb": 3.65,
            "pretil_azotea_pb": 4.45,
            "tope_faldon_marquesina_baer": 5.05,
            "tope_barandal_azotea_pb": 5.40,
            "ventanales_ribbon_planta_alta": [5.60, 6.60],
            "pretil_planta_alta_lateral": 8.45,
            "pretil_planta_alta_central": 9.16,
            "remate_rotonda_airside_y_mirador": 8.85,
            "remate_torre_cilindrica": 9.50,
            "barandal_torre_cilindrica": 10.45,
            "losa_piso_3_terraza_superior": 12.45,
            "losa_piso_3_pasarela_twr": 13.75,
            "tope_antepecho_azul_twr": 14.80,
            "tope_vidrio_inclinado_twr": 16.65,
            "tope_cornisa_roja_twr": 17.20,
            "punta_antenas_twr": 21.62,
        },
        "poligono_exterior_36_vertices": verts,
        "sectores_volumetricos": {
            "sector_1_ala_derecha_iuac": {
                "rango_x_m": [0.00, 45.16],
                "frente_x_m": [0.00, 29.54],
                "frente_y_m": 0.00,
                "altura_pretil_z_m": 4.45,
                "barandal_z_m": [4.45, 5.40],
                "loggia_columnas_blancas": {
                    "cantidad": 3,
                    "diametro_m": 0.40,
                    "altura_m": 2.85,
                    "posiciones_x_m": [3.60, 7.40, 9.80],
                    "modulos": [
                        {"id": "vano_0_escalera_pa", "x_m": [0.90, 3.40], "tipo": "pasaje_abierto_remetido"},
                        {"id": "vano_1_ventanal_izq", "x_m": [3.80, 7.20], "z_m": [0.45, 2.85], "tipo": "vidrio_fijo_oscuro"},
                        {"id": "vano_2_puerta_doble", "x_m": [7.60, 9.60], "z_m": [0.00, 2.85], "tipo": "puerta_doble_con_montante"},
                        {"id": "vano_3_ventanal_der", "x_m": [10.00, 13.40], "z_m": [0.45, 2.85], "tipo": "vidrio_fijo_oscuro"},
                    ],
                },
                "escalonamientos_laterales_este": [
                    {"tramo": "Aula_November_Banos_Servicio", "x_m": 29.54, "y_m": [0.00, 15.79]},
                    {"tramo": "Saliente_1_Aula_Juliett_Taller", "x_m": 32.49, "y_m": [15.80, 19.88]},
                    {"tramo": "Saliente_2_Aula_Lima_Mike", "x_m": 37.95, "y_m": [19.87, 26.47]},
                    {"tramo": "Saliente_3_Anexo_Bano_Norte", "x_m": 45.16, "y_m": [26.47, 35.39], "ancho_norte_m": 11.67},
                ],
                "rotulacion": "Emblema 3D IUAC + subtítulos en pretil (X=8.60, Z=3.65), logos INAC/IUAC en puerta doble, banderas Venezuela e INAC en astas frontales",
            },
            "sector_2_torre_cilindrica_y_espina_twr": {
                "torre_semicilindrica_frontal": {
                    "rango_x_m": [-6.18, 0.00],
                    "proyeccion_y_m": [-4.89, 0.00],
                    "radio_m": 3.09,
                    "altura_z_m": [0.00, 9.50],
                    "barandal_circular_z_m": [9.50, 10.45],
                    "niveles_vidrio_curvo": 3,
                    "panos_frontales_por_nivel": 4,
                },
                "cuerpo_este_planta_alta": {
                    "rango_x_m": [0.00, 6.40],
                    "rango_y_m": [0.00, 23.00],
                    "altura_z_m": [4.45, 7.85],
                    "elementos": ["Area_Clausurada", "Aula_Charlie", "Descanso_1_Columnata_Blanca_Este", "Depositos_1_2", "Escalera_Torre_Antigua", "Aula_Delta"],
                },
                "rotonda_semicilindrica_airside": {
                    "rango_x_m": [-6.18, 0.00],
                    "centro_xy_m": [-3.09, 40.80],
                    "proyeccion_y_m": [38.20, 44.20],
                    "radio_m": 3.09,
                    "altura_z_m": [5.15, 8.85],
                    "panos_curvos_airside": 4,
                    "funcion_cubierta": "Base estructural del Mirador Panorámico Semicircular de Piso 2 APP",
                },
                "piso_2_app_y_mirador": {
                    "rango_x_m": [-5.80, -0.20],
                    "ancho_m": 5.60,
                    "rango_y_m": [18.50, 38.20],
                    "largo_total_m": 19.70,
                    "altura_z_m": [8.85, 12.45],
                    "acceso_mirador": "Puerta individual acristalada con marco blanco (Propuesta/29.png y foto real APP)",
                    "mirador_panoramico_semicircular": {"rx_m": 3.09, "ry_m": 3.09, "rango_y_m": [38.20, 43.89], "orientacion": "+Y (Plataforma/Pista)"},
                },
                "piso_3_cabina_twr": {
                    "plataforma_x_m": [-6.20, 0.20],
                    "plataforma_y_m": [19.40, 32.65],
                    "ancho_m": 6.40,
                    "largo_m": 13.25,
                    "terraza_sur_y_m": [19.40, 25.35],
                    "pasarela_y_m": [25.35, 32.65],
                    "cabina_x_m": [-5.25, -0.85],
                    "cabina_y_m": [27.50, 31.85],
                    "cabina_base_m": [4.40, 4.35],
                    "antepecho_azul_z_m": [13.75, 14.80],
                    "cristal_inclinado_z_m": [14.80, 16.65],
                    "inclinacion_vidrio_deg": 14.0,
                    "cornisa_roja_z_m": [16.65, 17.20],
                    "placa_institucional_pasarela": "IUAC | INAC — Simulador Aeródromo Barcelona (muro frontal pasarela Y=25.35m)",
                    "escalera_marinera": "Cara Sur, extremo derecho, con doble aro guardacuerpo",
                },
            },
            "sector_3_cuerpo_central_y_marquesina_baer": {
                "rango_x_m": [-28.39, -6.18],
                "frente_pb_y_m": -4.09,
                "marquesina_baer": {
                    "rango_x_m": [-16.10, -6.22],
                    "ancho_m": 9.88,
                    "rango_y_m": [-25.15, -4.09],
                    "proyeccion_total_m": 21.06,
                    "plafon_blanco_z_m": 3.60,
                    "faldon_rojo_z_m": [3.60, 5.05],
                    "columnas_cilindricas": {"cantidad": 6, "disposicion": "2 filas x 3 columnas", "diametro_m": 0.55},
                    "rotulacion_roja": "BAER BOLIVARIANA DE AEROPUERTOS | AEROPUERTO INTERNACIONAL / G/D. JOSE ANTONIO ANZOATEGUI / TERMINAL DE AVIACION GENERAL",
                },
                "planta_alta_bloque_adelantado": {
                    "rango_x_m": [-20.15, -6.18],
                    "ancho_m": 13.97,
                    "altura_z_m": [4.45, 8.50],
                    "ventanales_ribbon_azul_m": [
                        {"zona": "Aula_Bravo", "ancho_m": 4.70, "z_m": [5.60, 6.60]},
                        {"zona": "Pasillo_Alfa_Bravo", "ancho_m": 0.80, "z_m": [5.60, 6.60]},
                        {"zona": "Aula_Alfa", "ancho_m": 3.90, "z_m": [5.60, 6.60]},
                    ],
                },
                "planta_alta_bloque_retranqueado_izq": {
                    "rango_x_m": [-26.20, -20.15],
                    "retranqueo_norte_m": 2.20,
                    "altura_z_m": [4.45, 7.85],
                    "zonas": ["Bano_PA", "Jefatura_PA"],
                },
            },
            "sector_4_ala_izquierda_guardia": {
                "tramo_frontal": {"rango_x_m": [-40.22, -28.38], "ancho_m": 11.85, "y_m": 0.34, "z_m": [0.00, 4.45], "columnas_blancas": 3},
                "tramo_extremo_retranqueado": {"rango_x_m": [-55.40, -40.19], "ancho_m": 15.20, "y_m": 10.97, "z_m": [0.00, 4.45]},
                "muro_lateral_izquierdo": {"x_m": -55.40, "y_m": [10.97, 25.35], "largo_m": 14.38},
                "elementos_exteriores": ["Caseta_GUARDIA", "Barrera_vehicular_roja_blanca", "Islas_verdes_brocal_amarillo", "Obelisco_blanco_central", "Galpon_Techo_Rojo_Acanalado_Sur"],
                "galpon_rojo_sur_techo_h": {
                    "rango_x_m": [-66.80, -58.30],
                    "rango_y_m": [14.50, 44.50],
                    "z_cumbrera_m": 4.35,
                    "cubierta": "Lámina metálica acanalada roja terracota a dos aguas sobre pórticos de acero",
                },
            },
            "sector_5_fachada_posterior_plataforma_airside": {
                "muro_recto_principal": {"rango_x_m": [-27.42, 29.23], "largo_m": 56.66, "y_m": 45.60, "z_m": [0.00, 4.45]},
                "marquesina_fascia_volada_airside": {
                    "rango_x_m": [-27.60, 29.40],
                    "rango_y_m": [45.55, 47.35],
                    "z_m": [3.80, 5.15],
                    "barandal_superior_z_m": [5.15, 6.08],
                    "rotulacion_monumental": "AEROPUERTO INTERNACIONAL \"G/D. JOSÉ ANTONIO ANZOÁTEGUI\" · BARCELONA",
                },
                "sector_norte_carga_y_celosias": {
                    "rango_x_m": [5.00, 29.23],
                    "porton_carga_x_m": [19.80, 25.40],
                    "bandas_celosia_x_m": [[10.20, 18.60], [5.60, 9.40]],
                },
                "sector_central_sur_embarque": {
                    "rango_x_m": [-27.42, 5.00],
                    "modulos_carpinteria_blanca": 4,
                    "tipologia": "Puertas dobles y ventanales multi-paño de aluminio blanco con fila superior de montantes cuadrados",
                },
                "frente_airside_planta_alta": {
                    "y_m": 38.20,
                    "tramo_este_delta_x_m": [0.00, 16.50],
                    "rotonda_airside_x_m": [-6.18, 0.00],
                    "aula_eco_ventanal_7panos_x_m": [-17.00, -6.18],
                    "volumen_reticula_5x4": {"rango_x_m": [-24.80, -17.00], "rango_y_m": [38.20, 40.40], "z_m": [4.45, 9.05]},
                    "cierre_suroeste_pa_x_m": [-38.50, -24.80],
                    "nave_central_cubierta_acanalada": {"rango_x_m": [-24.80, -6.18], "rango_y_m": [7.50, 32.50]},
                },
                "escalonamientos_suroeste": [
                    {"retranqueo_m": 10.84, "tramo_x_m": 13.48, "y_m": 34.76, "acristalamiento": "Carpintería blanca multi-paño + alero volado"},
                    {"retranqueo_m": 2.52, "tramo_x_m": 11.40, "y_m": 32.23, "acristalamiento": "Carpintería blanca multi-paño + alero volado"},
                    {"retranqueo_m": 6.88, "tramo_x_m": 3.02, "y_m": 25.35, "acristalamiento": "Alero volado y portal lateral Guardia"},
                ],
            },
            "sector_9_contexto_aeropuerto_svbc_360": {
                "fuente": "escenas/escena_aeropuerto_svbc.blend",
                "rotacion_z_deg": -100.217,
                "traslacion_svbc_m": [47.14, -16.39, -0.16],
                "elementos": ["SVBC_Terreno_Satelital (5x5km)", "Pistas 15/33 y 02/20", "Calles de rodaje", "HANAGARES_1", "HANAGARES_2", "aduanaseniat", "SVBC_Terminal", "B_Aerea1/2", "LightTower", "Aeronaves ejecutivas en plataforma"],
            },
        },
        "paleta_materiales_pbr": {
            "muros_exteriores_azul": {"nombre": "Azul Aviación Institucional (Pantone 2758 C)", "hex": "#0D3B7A", "acabado": "Pintura satinada sobre friso rústico de concreto (conservar micro-textura)"},
            "columnas_loggia": {"nombre": "Blanco Mate Arquitectónico", "hex": "#F4F6F8", "acabado": "Pintura acrílica mate sobre concreto liso"},
            "columnas_marquesina_baer": {"nombre": "Gris Claro / Blanco Renovado", "hex": "#DCE2E8", "acabado": "Concreto pintado liso"},
            "faldon_baer_y_twr": {"nombre": "Rojo Institucional BAER / TWR", "hex": "#C41E25", "acabado": "Panel metálico / pintura esmalte mate"},
            "vidrio_fachada_y_torre": {"nombre": "Vidrio Templado Reflectivo Azul Oscuro", "hex": "#1B4A73", "roughness": 0.06, "ior": 1.52},
            "barandales_azotea": {"nombre": "Acero Tubular Negro / Gris Oscuro", "hex": "#2B3138", "metallic": 0.80, "roughness": 0.38},
            "brocales_acera": {"nombre": "Amarillo Vial de Seguridad", "hex": "#F0B400", "roughness": 0.65},
        },
        "diagnostico_blender_ala_este_planta_baja": {
            "archivo": "escenas/escena_ala_este_planta_baja.blend",
            "objetos_actuales": 4894,
            "bbox_actual_m": {"x": [-3.00, 30.00], "y": [0.00, 37.00], "z": [-0.15, 4.30]},
            "cobertura_edificio_real_pct": 29.5,
            "empalme_critico": "La ampliación interior en X=[-3.00, 0.00] ocurre solo para Y>=4.50m; Recepción Principal inicia en X=0.00m (Y=0..4.5m). La Torre Cilíndrica Acristalada encaja sin colisión en X=[-6.18, 0.00], Y=[-4.89, +4.50], quedando el tramo [-3.00, 0.00] absorbido limpiamente dentro del Cuerpo Central.",
        },
    }

    out_json = OUT_DIR / "especificacion_fachada_completa_iuac.json"
    out_json.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] JSON generado: {out_json}")
    return spec


def draw_institutional_frame(fig, title_line1: str, title_line2: str, subtitle: str):
    ax_s = fig.add_axes([0, 0, 1, 1])
    ax_s.set_xlim(0, 2400)
    ax_s.set_ylim(0, 1500)
    ax_s.axis("off")
    ax_s.add_patch(patches.Rectangle((0, 0), 2400, 1500, facecolor="#FFFFFF", edgecolor="none"))
    ax_s.add_patch(patches.Rectangle((22, 22), 2356, 1456, facecolor="none", edgecolor=C_NAVY, linewidth=2.6))
    ax_s.add_patch(patches.Rectangle((30, 30), 2340, 1440, facecolor="none", edgecolor=C_NAVY, linewidth=0.9))

    if LOGO_PATH.exists():
        logo = mpimg.imread(str(LOGO_PATH))
        ax_logo = fig.add_axes([46 / 2400, 1345 / 1500, 165 / 2400, 112 / 1500])
        ax_logo.imshow(logo)
        ax_logo.axis("off")

    ax_s.plot([228, 228], [1345, 1455], color=C_NAVY, linewidth=2.0)
    ax_s.text(250, 1432, title_line1, fontsize=15.5, fontweight="bold", color=C_NAVY, va="baseline")
    ax_s.text(250, 1392, title_line2, fontsize=20.0, fontweight="heavy", color=C_RED, va="baseline")
    ax_s.text(250, 1356, subtitle, fontsize=11.5, fontweight="semibold", color="#334155", va="baseline")
    ax_s.plot([42, 2358], [1330, 1330], color=C_NAVY, linewidth=1.2)

    # Pie técnico
    ax_s.plot([42, 2358], [64, 64], color="#CBD5E1", linewidth=0.9)
    ax_s.text(
        48, 42,
        "IUAC NÚCLEO ORIENTE (ANZOÁTEGUI)  •  AEROPUERTO INTERNACIONAL G/D JOSÉ ANTONIO ANZOÁTEGUI (SVBC / BLA)  •  INVESTIGACIÓN ARQUITECTÓNICA 360°",
        fontsize=8.5, color="#475569", fontweight="semibold", va="center"
    )
    ax_s.text(
        2352, 42,
        "GPS: 10.108024° N, -64.686158° W  |  OSM Way 118845960  |  COTAS EN METROS",
        fontsize=8.5, color=C_NAVY, fontweight="bold", ha="right", va="center"
    )
    return ax_s


def generate_lamina_01(geo: dict):
    fig = plt.figure(figsize=(24, 15), dpi=200)
    draw_institutional_frame(
        fig,
        "INVESTIGACIÓN ARQUITECTÓNICA Y GEOESPACIAL — LÁMINA 01 DE 03",
        "HUELLA SATELITAL REAL (36 VÉRTICES) Y SUPERPOSICIÓN MULTINIVEL",
        "Correlación exacta: Ortofoto ArcGIS World Imagery + OpenStreetMap Way 118845960 + 4 Niveles Oficiales IUAC + 45 Puntos GPS de Campo",
    )

    # --- PANEL IZQUIERDO: ORTOFOTO SATELITAL + POLÍGONO OSM ---
    ax_sat = fig.add_axes([0.032, 0.085, 0.43, 0.77])
    orto_path = OUT_DIR / "00_ortofoto_terminal_detalle.png"
    orto_img = mpimg.imread(str(orto_path))
    b = geo["cache"]["ortofoto_detalle_bbox"]  # [lon_min, lat_min, lon_max, lat_max]
    H, W = orto_img.shape[:2]

    def lonlat_to_px(lon, lat):
        px = (lon - b[0]) / (b[2] - b[0]) * W
        my_min, my_max = merc_y(b[1]), merc_y(b[3])
        py = (my_max - merc_y(lat)) / (my_max - my_min) * H
        return px, py

    ax_sat.imshow(orto_img)
    pts_px = [lonlat_to_px(lon, lat) for lat, lon in geo["coords_latlon"]]
    poly_sat = patches.Polygon(
        pts_px, closed=True, facecolor=(0.11, 0.31, 0.61, 0.22),
        edgecolor="#00E5FF", linewidth=2.2, zorder=5, label="Huella OSM Way 118845960 (36 vértices)"
    )
    ax_sat.add_patch(poly_sat)

    # Marquesina BAER
    if geo["pc_latlon"]:
        pc_px = [lonlat_to_px(lon, lat) for lat, lon in geo["pc_latlon"]]
        ax_sat.plot(
            [p[0] for p in pc_px], [p[1] for p in pc_px],
            color="#FF3B30", linewidth=4.0, zorder=6, label="Marquesina BAER (Way 803704533)"
        )

    # Puntos GPS reales
    gpx = [lonlat_to_px(g["lon"], g["lat"]) for g in geo["gps_ext"]]
    ax_sat.scatter(
        [p[0] for p in gpx], [p[1] for p in gpx],
        s=18, c="#FFD600", edgecolors="#111111", linewidths=0.5, zorder=7,
        label="45 Fotos EXIF GPS en sitio (.DNG)"
    )

    # Etiquetas de contexto satelital
    for txt, (lon, lat), col in [
        ("PLATAFORMA AVIACIÓN\nGENERAL (AIRSIDE)", (-64.68692, 10.10790), "#FFFFFF"),
        ("ESTACIONAMIENTO\nY AV. AEROPUERTO\n(LANDSIDE)", (-64.68525, 10.10805), "#FFFFFF"),
        ("ALA DERECHA IUAC\n(PLANTA BAJA RAO)", (-64.68615, 10.10843), "#FFF59D"),
        ("MARQUESINA\nROJA BAER", (-64.68562, 10.10802), "#FFCDD2"),
        ("ALA IZQUIERDA\n(SECTOR GUARDIA)", (-64.68615, 10.10752), "#B3E5FC"),
    ]:
        px, py = lonlat_to_px(lon, lat)
        ax_sat.text(
            px, py, txt, fontsize=8.0, fontweight="bold", color=col, ha="center", va="center",
            bbox=dict(boxstyle="round,pad=0.25", facecolor="#0B2847", edgecolor=col, alpha=0.82, linewidth=0.8),
            zorder=9
        )

    # Rosa náutica Norte Geográfico
    ax_sat.annotate(
        "N\n(GEO)", xy=(W * 0.91, H * 0.06), xytext=(W * 0.91, H * 0.16),
        arrowprops=dict(arrowstyle="-|>", color="#FFFFFF", lw=2.2),
        color="#FFFFFF", fontsize=9.5, fontweight="heavy", ha="center", va="top",
        bbox=dict(boxstyle="round,pad=0.2", facecolor="#0B2847", edgecolor="#FFFFFF", alpha=0.85),
        zorder=10
    )

    ax_sat.set_title(
        "A. ORTOFOTO SATELITAL REAL (ARCGIS WORLD IMAGERY) + VECTOR OSM",
        fontsize=11.0, fontweight="bold", color=C_NAVY, pad=10
    )
    ax_sat.legend(loc="lower left", fontsize=8.0, framealpha=0.92, facecolor="#FFFFFF", edgecolor=C_NAVY)
    ax_sat.set_xticks([])
    ax_sat.set_yticks([])

    # --- PANEL DERECHO: PLANTA MÉTRICA UNIFICADA (4 NIVELES SUPERPUESTOS) ---
    ax_m = fig.add_axes([0.495, 0.095, 0.475, 0.755])
    ax_m.set_aspect("equal")
    ax_m.set_facecolor("#F8FAFC")

    # Grilla métrica cada 5m
    ax_m.set_xticks(np.arange(-60, 55, 10))
    ax_m.set_yticks(np.arange(-30, 55, 10))
    ax_m.grid(True, linestyle=":", color="#CBD5E1", linewidth=0.8, zorder=0)

    # 1. Polígono completo del edificio (Planta Baja 100%)
    ext_pts = geo["ext"]
    ax_m.add_patch(
        patches.Polygon(
            ext_pts, closed=True, facecolor="#DCE9F7", edgecolor=C_NAVY,
            linewidth=2.0, zorder=2, label="Envolvente Real Planta Baja (100.56 m × 70.75 m)"
        )
    )

    # 2. Zona Planta Baja RAO IUAC (modelo interior actual)
    rao_poly = [
        (0.0, 0.0), (26.5, 0.0), (26.5, 6.5), (30.0, 6.5), (30.0, 10.0),
        (25.75, 10.0), (25.75, 14.5), (26.0, 14.5), (26.0, 26.5),
        (20.5, 26.5), (20.5, 35.0), (17.0, 35.0), (17.0, 37.0),
        (-3.0, 37.0), (-3.0, 4.5), (0.0, 4.5)
    ]
    ax_m.add_patch(
        patches.Polygon(
            rao_poly, closed=True, facecolor="#3B82F6", alpha=0.25,
            edgecolor="#1D4ED8", linewidth=1.6, linestyle="--", zorder=3,
            label="Nivel 0: Ala Este — Planta Baja RAO IUAC (escena_ala_este_planta_baja.blend)"
        )
    )

    # 3. Planta Alta Recuperada (trasladada: Escalera Principal en X=[-3.0, 0.0], Y=[-4.8, 0.2])
    # Aulas Alfa+Bravo [-17.0, -3.0], Jefatura/Baño [-23.0, -17.6], Aula Charlie [0.0, 6.4], Aula Eco/Delta Y=21..26
    pa_rects = [
        (-17.0, -4.5, 14.0, 5.0),   # Aulas Alfa + Pasillo + Bravo
        (-23.0, -2.3, 6.0, 2.8),    # Jefatura + Baño (retranqueado 2.2m)
        (-23.0, 0.5, 29.4, 3.0),    # Pasillo Principal + Área Clausurada
        (-23.0, 3.5, 4.5, 4.0),     # Coordinación Académica PA
        (0.0, 3.5, 6.4, 3.6),       # Aula Charlie
        (-3.0, 3.5, 3.0, 22.5),     # Pasillo a Torre Antigua
        (0.0, 13.6, 4.3, 5.4),      # Depósitos 1 y 2
        (0.0, 19.0, 3.7, 7.5),      # Escalera Torre + Aula Delta
        (-17.0, 21.4, 14.0, 5.1),   # Aula Eco (Frente Airside)
    ]
    for i, (rx, ry, rw, rh) in enumerate(pa_rects):
        ax_m.add_patch(
            patches.Rectangle(
                (rx, ry), rw, rh, facecolor="#F59E0B", alpha=0.32,
                edgecolor="#B45309", linewidth=1.3, zorder=4,
                label="Nivel 1: Planta Alta IUAC (Z = 4.45–8.50 m)" if i == 0 else None
            )
        )

    # Torre Cilíndrica Acristalada
    theta_c = np.linspace(math.pi, 2 * math.pi, 40)
    cx_t, cy_t, r_t = -3.09, -1.80, 3.09
    tower_pts = [(-6.18, 0.0)] + [(cx_t + r_t * math.cos(a), cy_t + r_t * math.sin(a)) for a in theta_c] + [(0.0, 0.0)]
    ax_m.add_patch(
        patches.Polygon(
            tower_pts, closed=True, facecolor="#0EA5E9", alpha=0.45,
            edgecolor="#0369A1", linewidth=2.0, zorder=5,
            label="Torre Cilíndrica de Vidrio (3 niveles, Z = 0–9.50 m)"
        )
    )

    # Marquesina Roja BAER
    ax_m.add_patch(
        patches.Rectangle(
            (-16.10, -25.15), 9.88, 21.06, facecolor="#EF4444", alpha=0.22,
            edgecolor=C_RED, linewidth=2.0, linestyle="-.", zorder=4,
            label="Marquesina Roja BAER (9.88 × 21.06 m, 6 columnas)"
        )
    )

    # 4. Rotonda Airside + Piso 2 APP + Mirador Panorámico Semicircular (triangulación real)
    ax_m.add_patch(
        patches.Rectangle(
            (-5.80, 18.50), 5.60, 19.70, facecolor="#10B981", alpha=0.35,
            edgecolor="#047857", linewidth=1.6, zorder=6,
            label="Nivel 2: APP y Mirador Semicircular (Z = 8.85–12.45 m)"
        )
    )
    ang_m = np.linspace(0, math.pi, 40)
    mir_pts = [(-6.18, 38.20), (-6.18, 40.80)] + [
        (-3.09 + 3.09 * math.cos(a), 40.80 + 3.09 * math.sin(a)) for a in ang_m
    ] + [(0.00, 40.80), (0.00, 38.20)]
    ax_m.add_patch(
        patches.Polygon(mir_pts, closed=True, facecolor="#0EA5E9", alpha=0.50, edgecolor="#0369A1", linewidth=1.8, zorder=6,
                        label="Rotonda Semicilíndrica Airside + Mirador P2 (Y = 38.2–43.9 m)")
    )
    # Galpón rojo sur TECHO_H
    ax_m.add_patch(
        patches.Rectangle(
            (-66.80, 14.50), 8.50, 30.00, facecolor="#DC2626", alpha=0.30,
            edgecolor="#991B1B", linewidth=1.6, linestyle="--", zorder=4,
            label="Galpón Sur Techo Rojo Acanalado (TECHO_H)"
        )
    )

    # 5. Piso 3: Cabina TWR (triangulación real Y = 27.50..31.85)
    ax_m.add_patch(
        patches.Rectangle(
            (-6.20, 19.40), 6.40, 13.25, facecolor="none",
            edgecolor="#DC2626", linewidth=1.4, linestyle=":", zorder=7
        )
    )
    ax_m.add_patch(
        patches.Rectangle(
            (-5.25, 27.50), 4.40, 4.35, facecolor="#DC2626", alpha=0.68,
            edgecolor="#7F1D1D", linewidth=2.0, zorder=8,
            label="Nivel 3: Cabina Torre de Control TWR (Z = 13.75–17.20 m)"
        )
    )

    # 45 puntos GPS en sitio
    ax_m.scatter(
        [g["x_ext"] for g in geo["gps_ext"]], [g["y_ext"] for g in geo["gps_ext"]],
        s=14, c="#FACC15", edgecolors="#111111", linewidths=0.45, zorder=9,
        label="Posiciones GPS reales de levantamiento (.DNG)"
    )

    # Cotas principales
    def dim_h(x1, x2, y, txt):
        ax_m.annotate("", xy=(x1, y), xytext=(x2, y), arrowprops=dict(arrowstyle="<->", color=C_NAVY, lw=1.2))
        ax_m.text((x1 + x2) / 2, y + 0.9, txt, ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=C_NAVY,
                  bbox=dict(boxstyle="square,pad=0.12", facecolor="#F8FAFC", edgecolor="none"))

    def dim_v(x, y1, y2, txt):
        ax_m.annotate("", xy=(x, y1), xytext=(x, y2), arrowprops=dict(arrowstyle="<->", color=C_NAVY, lw=1.2))
        ax_m.text(x - 1.1, (y1 + y2) / 2, txt, ha="right", va="center", rotation=90, fontsize=8.5, fontweight="bold", color=C_NAVY,
                  bbox=dict(boxstyle="square,pad=0.12", facecolor="#F8FAFC", edgecolor="none"))

    dim_h(-55.40, 45.16, 49.5, "ANCHO TOTAL DEL TERMINAL: 100.56 m")
    dim_h(-27.42, 29.23, 46.8, "FRENTE RECTO PLATAFORMA (AIRSIDE): 56.66 m")
    dim_h(0.0, 29.54, -4.8, "ALA DERECHA IUAC: 29.54 m")
    dim_v(-58.5, -25.15, 45.60, "PROFUNDIDAD TOTAL: 70.75 m")
    dim_v(48.5, 0.0, 45.60, "CUERPO EDIFICADO: 45.60 m")

    # Rótulos de zonas
    ax_m.text(-44.0, 18.0, "ALA IZQUIERDA\n(GUARDIA)", ha="center", va="center", fontsize=8.0, fontweight="bold", color=C_NAVY)
    ax_m.text(-11.1, -15.0, "MARQUESINA\nBAER\n9.88×21.06 m", ha="center", va="center", fontsize=7.5, fontweight="bold", color="#991B1B")
    ax_m.text(14.5, 15.0, "ALA DERECHA IUAC\n(PLANTA BAJA RAO)", ha="center", va="center", fontsize=8.5, fontweight="bold", color="#1E3A8A")
    ax_m.text(39.0, 31.0, "BAÑO\nNORTE", ha="center", va="center", fontsize=7.0, fontweight="bold", color=C_NAVY)
    ax_m.text(-3.0, 29.7, "TWR", ha="center", va="center", fontsize=7.5, fontweight="heavy", color="#FFFFFF", zorder=10)
    ax_m.text(-3.0, 41.2, "ROTONDA /\nMIRADOR", ha="center", va="center", fontsize=6.4, fontweight="bold", color="#065F46", zorder=10)

    # Flechas de orientación
    ax_m.text(-22.0, -30.5, "▼ FACHADA FRONTAL / LANDSIDE (AZIMUT 79.77° E-NE · PLANOS: 'SUR') ▼",
              ha="center", va="center", fontsize=8.0, fontweight="heavy", color=C_RED)
    ax_m.text(-5.0, 53.5, "▲  FACHADA POSTERIOR / PLATAFORMA AIRSIDE (AZIMUT REAL 259.77° O-SO · PLANOS: 'NORTE')  ▲",
              ha="center", va="center", fontsize=8.3, fontweight="heavy", color=C_NAVY)

    ax_m.set_xlim(-70, 53)
    ax_m.set_ylim(-33.5, 56)
    ax_m.set_xlabel("Eje X_ext (metros — Izquierda Guardia [-X]  ↔  Derecha IUAC [+X])", fontsize=9.0, fontweight="bold", color=C_NAVY)
    ax_m.set_ylabel("Eje Y_ext (metros — Estacionamiento [-Y]  ↔  Plataforma [+Y])", fontsize=9.0, fontweight="bold", color=C_NAVY)
    ax_m.set_title(
        "B. PLANTA MAESTRA MÉTRICA UNIFICADA — INTEGRACIÓN DE LOS 4 NIVELES",
        fontsize=11.0, fontweight="bold", color=C_NAVY, pad=10
    )
    ax_m.legend(loc="lower right", fontsize=7.0, framealpha=0.96, edgecolor=C_NAVY, ncol=1)

    out_p = OUT_DIR / "lamina_01_huella_satelital_multinivel.png"
    plt.savefig(str(out_p), dpi=200, facecolor="white")
    plt.close(fig)
    if ARTIFACT_DIR.exists():
        shutil.copy2(out_p, ARTIFACT_DIR / out_p.name)
    print(f"[OK] Lámina 01 generada: {out_p}")


def draw_railing_elev(ax, x1, x2, z_base, h=0.95, color="#334155"):
    # 3 tubos horizontales + postes cada ~1.8m
    for f in (0.33, 0.66, 1.0):
        ax.plot([x1, x2], [z_base + h * f, z_base + h * f], color=color, linewidth=0.75, zorder=8)
    n_posts = max(2, int(abs(x2 - x1) / 1.8) + 1)
    for px in np.linspace(x1, x2, n_posts):
        ax.plot([px, px], [z_base, z_base + h], color=color, linewidth=0.75, zorder=8)


def draw_twr_cab(ax, cx, z_deck=13.75, show_ladder=True, width=4.40):
    # Base azul rústica (1.05m)
    ax.add_patch(patches.Rectangle((cx - width / 2, z_deck), width, 1.05, facecolor=C_BLUE_DARK, edgecolor="#0F172A", lw=1.2, zorder=6))
    # Vidrio trapezoidal inclinado hacia afuera (+0.38m por lado)
    z_g1, z_g2 = z_deck + 1.05, z_deck + 2.90
    w1, w2 = width / 2, width / 2 + 0.38
    trap = [(cx - w1, z_g1), (cx + w1, z_g1), (cx + w2, z_g2), (cx - w2, z_g2)]
    ax.add_patch(patches.Polygon(trap, closed=True, facecolor="#60A5FA", alpha=0.55, edgecolor=C_TWR_RED, lw=1.6, zorder=6))
    # 2 montantes intermedios rojos
    for frac in (-0.33, 0.33):
        ax.plot([cx + w1 * frac, cx + w2 * frac], [z_g1, z_g2], color=C_TWR_RED, lw=1.3, zorder=7)
    # Cornisa roja superior (0.55m)
    ax.add_patch(patches.Rectangle((cx - w2 - 0.05, z_g2), 2 * w2 + 0.10, 0.55, facecolor=C_TWR_RED, edgecolor="#7F1D1D", lw=1.2, zorder=7))
    # Escalera marinera si aplica
    if show_ladder:
        lx = cx + w1 * 0.62
        ax.plot([lx - 0.18, lx - 0.18], [z_deck, z_g2 + 1.1], color="#1E293B", lw=1.1, zorder=8)
        ax.plot([lx + 0.18, lx + 0.18], [z_deck, z_g2 + 1.1], color="#1E293B", lw=1.1, zorder=8)
        for rz in np.linspace(z_deck + 0.3, z_g2 + 0.45, 9):
            ax.plot([lx - 0.18, lx + 0.18], [rz, rz], color="#1E293B", lw=0.8, zorder=8)
    # Antenas VHF y mástiles
    for dx, ah in [(-1.8, 3.2), (-0.7, 4.1), (0.3, 3.8), (1.1, 2.9), (1.9, 3.5)]:
        ax.plot([cx + dx, cx + dx], [z_g2 + 0.55, z_g2 + 0.55 + ah], color="#475569", lw=1.0, zorder=5)
    ax.scatter([cx - 0.7, cx + 1.1], [z_g2 + 0.55 + 4.1, z_g2 + 0.55 + 2.9], s=14, c="#EF4444", zorder=9)


def style_elev_ax(ax, title: str, xlim: tuple, xlabel: str):
    ax.set_xlim(*xlim)
    ax.set_ylim(-1.2, 23.2)
    ax.set_aspect("equal")
    ax.set_facecolor("#F0F7FF")
    ax.axhline(0.0, color="#1E293B", lw=2.0, zorder=10)
    # Líneas guía de niveles Z
    for zv, zlbl in [(4.45, "+4.45"), (8.85, "+8.85"), (12.45, "+12.45"), (17.20, "+17.20")]:
        ax.axhline(zv, color="#94A3B8", linestyle="--", lw=0.6, alpha=0.7, zorder=1)
        ax.text(xlim[1] - 0.6, zv + 0.18, f"Z={zlbl}m", ha="right", va="bottom", fontsize=6.8, color="#475569", fontweight="semibold")
    ax.set_title(title, fontsize=10.5, fontweight="heavy", color=C_NAVY, loc="left", pad=6)
    ax.set_xlabel(xlabel, fontsize=8.0, fontweight="bold", color="#334155")
    ax.set_ylabel("Cota Z (m)", fontsize=8.0, fontweight="bold", color="#334155")
    ax.tick_params(labelsize=7.5)


def generate_lamina_02(geo: dict):
    fig = plt.figure(figsize=(24, 15), dpi=200)
    draw_institutional_frame(
        fig,
        "INVESTIGACIÓN ARQUITECTÓNICA Y FOTOGRAMÉTRICA — LÁMINA 02 DE 03",
        "ALZADOS ORTOGONALES COMPLETOS 360° (LAS 4 FACHADAS ACOTADAS)",
        "Reconstrucción integral de Frente Landside (100.56 m), Plataforma Airside (100.56 m), Lateral Derecho IUAC (70.75 m) y Lateral Izquierdo Guardia (70.75 m)",
    )

    # 4 franjas apiladas verticalmente en 2x2 o 4 horizontales; 2x2 da gran escala sin deformar X vs Z
    # 1. ALZADO FRONTAL (LANDSIDE) — Arriba Izquierda (ancho completo 100.56m -> mejor 2 filas anchas arriba y 2 más cortas abajo!)
    ax_f = fig.add_axes([0.045, 0.565, 0.915, 0.285])
    ax_r = fig.add_axes([0.045, 0.295, 0.915, 0.225])
    ax_e = fig.add_axes([0.045, 0.085, 0.435, 0.165])
    ax_w = fig.add_axes([0.525, 0.085, 0.435, 0.165])

    # ==========================================================
    # 1. ALZADO FRONTAL (ESTE-NORESTE / LANDSIDE — 100.56 m)
    # ==========================================================
    style_elev_ax(ax_f, "1. ALZADO PRINCIPAL / FRONTAL (LANDSIDE — AZIMUT 79.77° E-NE · ANCHO TOTAL 100.56 m)", (-58, 49), "X_ext (m)  [Izquierda: Sector Guardia  |  Centro: BAER + Torre  |  Derecha: Ala IUAC]")
    # Volumen extremo izquierdo retranqueado (-55.40..-40.19)
    ax_f.add_patch(patches.Rectangle((-55.40, 0.0), 15.21, 4.45, facecolor="#2563A8", edgecolor=C_NAVY, lw=1.2, zorder=2))
    ax_f.add_patch(patches.Rectangle((-53.5, 0.0), 12.0, 2.85, facecolor=C_GLASS_DARK, edgecolor="#0F172A", lw=0.8, zorder=3))
    for cx in (-51.0, -47.5, -44.0):
        ax_f.add_patch(patches.Rectangle((cx - 0.20, 0.0), 0.40, 2.85, facecolor=C_WHITE, edgecolor="#475569", lw=0.7, zorder=4))
    # Estructura valla tricolor en techo izquierdo
    ax_f.add_patch(patches.Rectangle((-54.0, 4.45), 11.0, 1.35, facecolor="#FACC15", edgecolor=C_NAVY, lw=0.8, zorder=2))
    ax_f.add_patch(patches.Rectangle((-54.0, 4.45), 11.0, 0.45, facecolor="#DC2626", edgecolor="none", zorder=2))
    ax_f.add_patch(patches.Rectangle((-54.0, 4.90), 11.0, 0.45, facecolor="#1D4ED8", edgecolor="none", zorder=2))

    # Ala izquierda frontal (-40.22..-28.38)
    ax_f.add_patch(patches.Rectangle((-40.22, 0.0), 11.84, 4.45, facecolor=C_BLUE_FACADE, edgecolor=C_NAVY, lw=1.3, zorder=3))
    ax_f.add_patch(patches.Rectangle((-39.2, 0.0), 9.8, 2.85, facecolor=C_GLASS_DARK, edgecolor="#0F172A", lw=0.9, zorder=4))
    for cx in (-37.5, -34.3, -31.1):
        ax_f.add_patch(patches.Rectangle((cx - 0.20, 0.0), 0.40, 2.85, facecolor=C_WHITE, edgecolor="#475569", lw=0.7, zorder=5))
    draw_railing_elev(ax_f, -40.2, -28.4, 4.45)

    # Cuerpo central PB (-28.38..-6.18) y PA bloque retranqueado (-26.20..-20.15) + bloque central adelantado (-20.15..-6.18)
    ax_f.add_patch(patches.Rectangle((-28.38, 0.0), 22.20, 4.45, facecolor=C_BLUE_DARK, edgecolor=C_NAVY, lw=1.3, zorder=3))
    ax_f.add_patch(patches.Rectangle((-26.20, 4.45), 6.05, 3.40, facecolor="#245AA5", edgecolor=C_NAVY, lw=1.2, zorder=3))
    ax_f.add_patch(patches.Rectangle((-20.15, 4.45), 13.97, 4.05, facecolor=C_BLUE_FACADE, edgecolor=C_NAVY, lw=1.5, zorder=4))
    # 3 ventanales horizontales azules en Planta Alta (Alfa, Pasillo, Bravo)
    for wx, ww in [(-19.20, 3.90), (-14.10, 0.80), (-12.05, 4.70)]:
        ax_f.add_patch(patches.Rectangle((wx, 5.60), ww, 1.05, facecolor=C_BLUE_GLASS, edgecolor="#0F172A", lw=1.0, zorder=5))

    # Piso 2 & Piso 3 Cabina TWR (triangulación real Z=13.75..17.20)
    ax_f.add_patch(patches.Rectangle((-5.80, 8.85), 5.60, 3.60, facecolor="#1E4A8A", edgecolor=C_NAVY, lw=1.1, zorder=2))
    draw_railing_elev(ax_f, -6.20, 0.20, 12.45)
    draw_twr_cab(ax_f, cx=-3.05, z_deck=13.75, show_ladder=True, width=4.40)

    # Torre Cilíndrica Acristalada Frontal (-6.18..0.00, Z=0..9.50)
    ax_f.add_patch(patches.Rectangle((-6.18, 0.0), 6.18, 9.50, facecolor=C_BLUE_FACADE, edgecolor=C_NAVY, lw=1.6, zorder=6))
    for zb, zh in [(0.45, 2.55), (3.45, 2.55), (6.45, 2.40)]:
        for px in (-5.65, -4.15, -2.65, -1.15):
            ax_f.add_patch(patches.Rectangle((px, zb), 1.05, zh, facecolor=C_BLUE_GLASS, edgecolor="#0F172A", lw=0.9, zorder=7))
    draw_railing_elev(ax_f, -6.18, 0.0, 9.50)

    # Cuerpo Este Planta Alta (Aula Charlie / Área Clausurada, X=0.0..6.4, Z=4.45..7.85)
    ax_f.add_patch(patches.Rectangle((0.0, 4.45), 6.40, 3.40, facecolor="#245AA5", edgecolor=C_NAVY, lw=1.2, zorder=4))
    # Ala Derecha IUAC (X=0.0..29.54, Z=0..4.45) + escalonamiento visible al fondo derecho (29.54..45.16)
    ax_f.add_patch(patches.Rectangle((29.54, 0.0), 15.62, 4.10, facecolor="#2B67B2", edgecolor=C_NAVY, lw=1.0, zorder=2))
    ax_f.add_patch(patches.Rectangle((0.0, 0.0), 29.54, 4.45, facecolor=C_BLUE_FACADE, edgecolor=C_NAVY, lw=1.5, zorder=5))
    ax_f.plot([0.0, 29.54], [3.65, 3.65], color="#93C5FD", lw=0.8, zorder=6)  # entrecalle horizontal
    # Loggia IUAC (X=0.9..13.4, Z=0..2.85)
    ax_f.add_patch(patches.Rectangle((0.90, 0.0), 2.50, 2.85, facecolor="#0B1320", edgecolor="#0F172A", lw=0.9, zorder=6))  # pasaje escalera PA
    ax_f.add_patch(patches.Rectangle((3.80, 0.45), 3.40, 2.40, facecolor=C_GLASS_DARK, edgecolor="#0F172A", lw=0.9, zorder=6))
    ax_f.add_patch(patches.Rectangle((7.60, 0.00), 2.00, 2.85, facecolor="#264666", edgecolor="#0F172A", lw=1.0, zorder=6))
    ax_f.plot([8.60, 8.60], [0.0, 2.85], color="#0F172A", lw=0.9, zorder=7)
    ax_f.plot([7.60, 9.60], [2.18, 2.18], color="#0F172A", lw=0.9, zorder=7)
    ax_f.add_patch(patches.Rectangle((10.00, 0.45), 3.40, 2.40, facecolor=C_GLASS_DARK, edgecolor="#0F172A", lw=0.9, zorder=6))
    for cx in (3.60, 7.40, 9.80):
        ax_f.add_patch(patches.Rectangle((cx - 0.20, 0.0), 0.40, 2.85, facecolor=C_WHITE, edgecolor="#475569", lw=0.8, zorder=7))
    ax_f.text(8.60, 3.65, "IUAC", ha="center", va="center", fontsize=8.5, fontweight="heavy", color="#FEF08A",
              bbox=dict(boxstyle="round,pad=0.14", facecolor=C_RED, edgecolor="#FFFFFF", lw=0.7), zorder=8)
    draw_railing_elev(ax_f, 6.40, 29.54, 4.45)

    # Marquesina Roja BAER en primer plano (-16.10..-6.22, Z=3.60..5.05) + 6 columnas
    for cx in (-15.40, -11.16, -6.92):
        ax_f.add_patch(patches.Rectangle((cx - 0.28, 0.0), 0.56, 3.60, facecolor=C_CONCRETE, edgecolor="#334155", lw=0.9, zorder=8))
    ax_f.add_patch(patches.Rectangle((-16.10, 3.60), 9.88, 1.45, facecolor=C_RED, edgecolor="#7F1D1D", lw=1.4, zorder=9))
    ax_f.text(-11.16, 4.32, "BAER · AEROPUERTO G/D JOSÉ ANTONIO ANZOÁTEGUI\nTERMINAL DE AVIACIÓN GENERAL",
              ha="center", va="center", fontsize=5.2, fontweight="heavy", color="#FFFFFF", zorder=10)
    draw_railing_elev(ax_f, -16.10, -6.22, 5.05, h=0.55)

    # Anotaciones Alzado Frontal
    for tx, tz, lbl in [
        (-47.5, 6.8, "Ala Ext. Izq.\n(Retranq. 10.6m)"),
        (-34.3, 6.4, "Ala Izquierda\n(3 col. blancas)"),
        (-13.2, 9.6, "Cuerpo Central PA\n(Aulas Alfa / Bravo)"),
        (14.5, 6.5, "Ala Derecha IUAC\n(Loggia 3 col. + Emblema)"),
        (37.5, 5.5, "Escalonamiento\nEste + Baño Norte"),
    ]:
        ax_f.text(tx, tz, lbl, ha="center", va="bottom", fontsize=7.0, fontweight="bold", color=C_NAVY,
                  bbox=dict(boxstyle="round,pad=0.16", facecolor="#FFFFFF", edgecolor="#94A3B8", alpha=0.92), zorder=11)
    ax_f.annotate(
        "Cabina TWR (P3)\n+ Torre Vidrio (3 niv.)", xy=(0.0, 14.2), xytext=(10.5, 14.5),
        arrowprops=dict(arrowstyle="-|>", color=C_NAVY, lw=1.2),
        ha="center", va="center", fontsize=7.0, fontweight="bold", color=C_NAVY,
        bbox=dict(boxstyle="round,pad=0.18", facecolor="#FFFFFF", edgecolor=C_RED, alpha=0.95), zorder=11
    )

    # ==========================================================
    # 2. ALZADO POSTERIOR / PLATAFORMA AIRSIDE (100.56 m)
    # Mirando desde la plataforma (+Y hacia -Y): Izquierda es +X (Baño Norte +45.16), Derecha es -X (Guardia -55.40)
    # ==========================================================
    style_elev_ax(ax_r, "2. ALZADO POSTERIOR / PLATAFORMA AIRSIDE (AZIMUT 259.77° O-SO · FRENTE RECTO DE PLATAFORMA 56.66 m)", (-49, 58), "Eje Horizontal Mirando Desde Plataforma  [Izquierda: Baño Norte / Ala IUAC  |  Centro: Mirador P2 + TWR  |  Derecha: Ala Guardia]")
    # Transformación espejo horizontal x_p = -x_ext para vista mirando desde Airside hacia el edificio
    # Anexo Baño Norte a la izquierda: x_ext in [33.49, 45.16] -> x_p in [-45.16, -33.49]
    ax_r.add_patch(patches.Rectangle((-45.16, 0.0), 11.67, 4.10, facecolor="#2563A8", edgecolor=C_NAVY, lw=1.2, zorder=3))
    ax_r.add_patch(patches.Rectangle((-43.0, 2.10), 7.5, 0.65, facecolor=C_BLUE_GLASS, edgecolor="#0F172A", lw=0.8, zorder=4))
    # Enlace intermedio Ala IUAC (-33.49..-29.23)
    ax_r.add_patch(patches.Rectangle((-33.49, 0.0), 4.26, 4.10, facecolor="#2E6CB8", edgecolor=C_NAVY, lw=1.0, zorder=2))
    # Frente recto principal de plataforma 56.66 m: x_ext in [-27.42, 29.23] -> x_p in [-29.23, 27.42]
    ax_r.add_patch(patches.Rectangle((-29.23, 0.0), 56.65, 3.80, facecolor=C_BLUE_FACADE, edgecolor=C_NAVY, lw=1.6, zorder=5))
    # Marquesina/fascia volada Airside con rotulación monumental BARCELONA (Z = 3.80..5.15)
    ax_r.add_patch(patches.Rectangle((-29.40, 3.80), 57.00, 1.35, facecolor="#123A73", edgecolor=C_NAVY, lw=1.5, zorder=7))
    ax_r.text(-1.0, 4.48, 'AEROPUERTO INTERNACIONAL  "G/D. JOSÉ ANTONIO ANZOÁTEGUI"   ·   BARCELONA',
              ha="center", va="center", fontsize=6.4, fontweight="heavy", color="#FFFFFF", zorder=8)
    draw_railing_elev(ax_r, -29.23, 27.42, 5.15)
    # Sector Norte (izq., x_p = -29.2..-5.0): Portón carga gris + 2 bandas celosías
    ax_r.add_patch(patches.Rectangle((-25.4, 0.0), 5.6, 3.05, facecolor="#94A3B8", edgecolor="#1E293B", lw=1.0, zorder=6))
    for lx, lw_c in [(-18.6, 8.4), (-9.4, 3.8)]:
        ax_r.add_patch(patches.Rectangle((lx, 1.65), lw_c, 1.30, facecolor="#64748B", edgecolor="#1E293B", lw=0.8, zorder=6))
    # Sector Central-Sur Embarque (x_p = -4.2..+25.6): 4 módulos carpintería blanca + montantes cuadrados
    for vx, vw in [(-4.2, 5.8), (3.2, 6.4), (11.2, 6.4), (19.2, 6.4)]:
        ax_r.add_patch(patches.Rectangle((vx, 0.0), vw, 3.35, facecolor=C_GLASS_DARK, edgecolor="#E2E8F0", lw=1.2, zorder=6))
        ax_r.plot([vx, vx + vw], [2.55, 2.55], color="#E2E8F0", lw=1.0, zorder=7)

    # Escalonamientos suroeste a la derecha (x_p in [27.42, 55.40]) + Galpón Rojo Sur (x_p in [58.3, 66.8])
    ax_r.add_patch(patches.Rectangle((27.42, 0.0), 13.48, 4.25, facecolor="#2563A8", edgecolor=C_NAVY, lw=1.2, zorder=3))
    ax_r.add_patch(patches.Rectangle((29.0, 0.0), 10.4, 3.25, facecolor=C_GLASS_DARK, edgecolor="#E2E8F0", lw=1.0, zorder=4))
    ax_r.add_patch(patches.Rectangle((40.90, 0.0), 14.50, 4.05, facecolor="#2E6CB8", edgecolor=C_NAVY, lw=1.1, zorder=2))
    ax_r.add_patch(patches.Rectangle((42.4, 0.0), 8.4, 3.15, facecolor=C_GLASS_DARK, edgecolor="#E2E8F0", lw=1.0, zorder=3))

    # Volumen Planta Alta Airside completo: Este Delta (-16.5..0), Rotonda Airside (0..6.18), Aula Eco 7 paños (6.18..17.0), Retícula 5x4 (17.0..24.8), Cierre SO (24.8..38.5)
    ax_r.add_patch(patches.Rectangle((-16.50, 5.15), 16.50, 3.30, facecolor="#1E4A8A", edgecolor=C_NAVY, lw=1.2, zorder=4))
    ax_r.add_patch(patches.Rectangle((-15.0, 6.35), 13.5, 1.00, facecolor=C_BLUE_GLASS, edgecolor="#0F172A", lw=0.8, zorder=5))
    ax_r.add_patch(patches.Rectangle((6.18, 5.15), 10.82, 3.70, facecolor="#1E4A8A", edgecolor=C_NAVY, lw=1.3, zorder=4))
    ax_r.add_patch(patches.Rectangle((6.80, 5.35), 9.40, 2.70, facecolor=C_BLUE_GLASS, edgecolor="#0F172A", lw=0.9, zorder=5))
    ax_r.add_patch(patches.Rectangle((17.00, 5.15), 7.80, 3.90, facecolor=C_BLUE_FACADE, edgecolor=C_NAVY, lw=1.4, zorder=5))
    ax_r.add_patch(patches.Rectangle((18.70, 5.45), 4.40, 3.00, facecolor=C_GLASS_DARK, edgecolor="#FFFFFF", lw=1.1, zorder=6))
    ax_r.add_patch(patches.Rectangle((24.80, 5.15), 13.70, 3.30, facecolor="#245AA5", edgecolor=C_NAVY, lw=1.2, zorder=3))
    ax_r.add_patch(patches.Rectangle((26.2, 6.35), 10.5, 1.00, facecolor=C_BLUE_GLASS, edgecolor="#0F172A", lw=0.8, zorder=4))

    # Rotonda Semicilíndrica Acristalada Airside (x_p in [0.00, 6.18], Z = 5.15..8.85) + Mirador Piso 2 encima
    ax_r.add_patch(patches.Rectangle((0.00, 5.15), 6.18, 3.70, facecolor=C_BLUE_FACADE, edgecolor=C_NAVY, lw=1.5, zorder=6))
    for rx_p in (0.55, 2.00, 3.45, 4.90):
        ax_r.add_patch(patches.Rectangle((rx_p, 5.60), 0.92, 2.65, facecolor=C_BLUE_GLASS, edgecolor="#0F172A", lw=0.8, zorder=7))
    draw_railing_elev(ax_r, 0.05, 6.13, 8.85, h=1.00, color="#1E293B")
    # Piso 2 APP + Piso 3 Cabina TWR (Z = 8.85..17.20)
    ax_r.add_patch(patches.Rectangle((0.20, 8.85), 5.60, 3.60, facecolor=C_BLUE_FACADE, edgecolor=C_NAVY, lw=1.4, zorder=5))
    draw_railing_elev(ax_r, -0.20, 6.20, 12.45)
    draw_twr_cab(ax_r, cx=3.05, z_deck=13.75, show_ladder=False, width=4.40)

    for tx, tz, lbl in [
        (-39.3, 5.2, "Anexo Baño Norte\n(11.67 m)"),
        (-16.0, 6.2, "Frente Recto de Plataforma Airside (56.66 m)\nAccesos a Rampa y Ventanales"),
        (14.5, 8.8, "Planta Alta Airside\n(Aula Eco 14m + Delta)"),
        (41.5, 5.6, "Escalonamientos\nSuroeste (3 tramos)"),
    ]:
        ax_r.text(tx, tz, lbl, ha="center", va="bottom", fontsize=6.8, fontweight="bold", color=C_NAVY,
                  bbox=dict(boxstyle="round,pad=0.15", facecolor="#FFFFFF", edgecolor="#94A3B8", alpha=0.92), zorder=11)
    ax_r.annotate(
        "Cabina TWR (P3)\n+ Mirador Semicircular (P2)", xy=(5.6, 13.8), xytext=(19.5, 14.5),
        arrowprops=dict(arrowstyle="-|>", color=C_NAVY, lw=1.2),
        ha="center", va="center", fontsize=6.8, fontweight="bold", color=C_NAVY,
        bbox=dict(boxstyle="round,pad=0.18", facecolor="#FFFFFF", edgecolor=C_RED, alpha=0.95), zorder=11
    )

    # ==========================================================
    # 3. ALZADO LATERAL DERECHO (NORTE-NOROESTE / ALA IUAC — 70.75 m)
    # Eje Y_ext de -28 (Marquesina BAER) a +48 (Plataforma Airside)
    # ==========================================================
    style_elev_ax(ax_e, "3. ALZADO LATERAL DERECHO (ALA IUAC — AZIMUT 349.77° N-NO · 70.75 m)", (-28, 49), "Y_ext (m)  [Izquierda: Marquesina BAER (-Y)  ↔  Derecha: Plataforma (+Y)]")
    # Marquesina BAER en perfil al fondo (-25.15..-4.09)
    for cy in (-23.8, -14.5, -5.5):
        ax_e.add_patch(patches.Rectangle((cy - 0.28, 0.0), 0.56, 3.60, facecolor=C_CONCRETE, edgecolor="#475569", lw=0.8, zorder=2))
    ax_e.add_patch(patches.Rectangle((-25.15, 3.60), 21.06, 1.45, facecolor=C_RED, edgecolor="#7F1D1D", lw=1.1, zorder=3))
    # Torre Cilíndrica de Vidrio (-4.89..0.00, Z=0..9.50)
    ax_e.add_patch(patches.Rectangle((-4.89, 0.0), 4.89, 9.50, facecolor=C_BLUE_FACADE, edgecolor=C_NAVY, lw=1.3, zorder=4))
    for zb, zh in [(0.45, 2.55), (3.45, 2.55), (6.45, 2.40)]:
        ax_e.add_patch(patches.Rectangle((-4.3, zb), 3.6, zh, facecolor=C_BLUE_GLASS, edgecolor="#0F172A", lw=0.8, zorder=5))
    draw_railing_elev(ax_e, -4.89, 0.0, 9.50)

    # Perfil escalonado lateral derecho (Ala IUAC PB: Y=0..15.79, 15.8..19.88, 19.87..26.47, Baño Norte 26.47..35.39, cierre a 45.60)
    ax_e.add_patch(patches.Rectangle((0.0, 0.0), 45.60, 4.45, facecolor=C_BLUE_FACADE, edgecolor=C_NAVY, lw=1.3, zorder=4))
    for ystep in (15.79, 19.88, 26.47, 35.39):
        ax_e.plot([ystep, ystep], [0.0, 4.45], color="#93C5FD", lw=1.1, linestyle="--", zorder=5)
    # Resaltar anexo Baño Norte en primer plano lateral (Y=26.47..35.39)
    ax_e.add_patch(patches.Rectangle((26.47, 0.0), 8.92, 4.10, facecolor="#1D56A5", edgecolor=C_NAVY, lw=1.4, zorder=6))
    draw_railing_elev(ax_e, 0.0, 26.47, 4.45)

    # Planta Alta Perfil Este + Rotonda Airside (Y=38.2..43.9) + Piso 2 APP (Y=18.5..38.2) + Piso 3 Cabina TWR (Y=27.5..31.85)
    ax_e.add_patch(patches.Rectangle((0.0, 4.45), 38.20, 4.40, facecolor="#245AA5", edgecolor=C_NAVY, lw=1.2, zorder=3))
    ax_e.add_patch(patches.Rectangle((7.0, 4.45), 6.55, 2.85, facecolor="#E2E8F0", edgecolor=C_NAVY, lw=0.9, zorder=4))
    for col_y in (8.2, 10.2, 12.2):
        ax_e.add_patch(patches.Rectangle((col_y - 0.18, 4.45), 0.36, 2.85, facecolor=C_WHITE, edgecolor="#475569", lw=0.7, zorder=5))
    ax_e.add_patch(patches.Rectangle((38.20, 5.15), 5.69, 3.70, facecolor=C_BLUE_FACADE, edgecolor=C_NAVY, lw=1.2, zorder=5))
    ax_e.add_patch(patches.Rectangle((38.60, 5.60), 4.60, 2.65, facecolor=C_BLUE_GLASS, edgecolor="#0F172A", lw=0.8, zorder=6))
    ax_e.add_patch(patches.Rectangle((22.45, 8.85), 15.75, 3.60, facecolor="#1E4A8A", edgecolor=C_NAVY, lw=1.2, zorder=4))
    draw_railing_elev(ax_e, 18.50, 22.45, 8.85)
    draw_railing_elev(ax_e, 38.20, 43.89, 8.85)  # Mirador semicircular sobre Rotonda Airside
    draw_railing_elev(ax_e, 19.40, 32.65, 12.45)
    draw_twr_cab(ax_e, cx=29.68, z_deck=13.75, show_ladder=False, width=4.35)

    ax_e.text(-14.6, 6.2, "Marquesina\nBAER (21m)", ha="center", va="bottom", fontsize=6.4, fontweight="bold", color="#991B1B")
    ax_e.annotate(
        "Columnata\nDescanso 1", xy=(10.2, 6.2), xytext=(4.8, 12.2),
        arrowprops=dict(arrowstyle="-|>", color=C_NAVY, lw=1.0),
        ha="center", va="bottom", fontsize=6.2, fontweight="bold", color=C_NAVY,
        bbox=dict(boxstyle="round,pad=0.14", facecolor="#FFFFFF", edgecolor="#94A3B8", alpha=0.92), zorder=11
    )
    ax_e.text(31.0, 5.2, "Anexo Baño\nNorte (saliente)", ha="center", va="bottom", fontsize=6.2, fontweight="bold", color=C_NAVY)
    ax_e.annotate(
        "Mirador P2 (4.70 m)", xy=(25.0, 8.6), xytext=(33.5, 12.2),
        arrowprops=dict(arrowstyle="-|>", color="#047857", lw=1.0),
        ha="center", va="bottom", fontsize=6.2, fontweight="bold", color="#047857",
        bbox=dict(boxstyle="round,pad=0.14", facecolor="#FFFFFF", edgecolor="#047857", alpha=0.92), zorder=11
    )

    # ==========================================================
    # 4. ALZADO LATERAL IZQUIERDO (SUR-SURESTE / ALA GUARDIA — 70.75 m)
    # Mirando desde -X hacia +X: Izquierda es Plataforma (+Y=+45.6), Derecha es Marquesina (-Y=-25.15)
    # ==========================================================
    style_elev_ax(ax_w, "4. ALZADO LATERAL IZQUIERDO (ALA GUARDIA — AZIMUT 169.77° S-SE · 70.75 m)", (-49, 34), "Eje Horizontal Mirando Desde Ala Guardia  [Izquierda: Plataforma (+Y)  ↔  Derecha: Marquesina BAER (-Y)]")
    # Espejo y_w = -y_ext
    # Cuerpo principal de plataforma a frente (-45.60..+4.09)
    ax_w.add_patch(patches.Rectangle((-45.60, 0.0), 49.69, 4.45, facecolor="#2563A8", edgecolor=C_NAVY, lw=1.2, zorder=2))
    # Muro lateral extremo izquierdo en primer plano (Y_ext in [10.97, 25.35] -> y_w in [-25.35, -10.97])
    ax_w.add_patch(patches.Rectangle((-25.35, 0.0), 14.38, 4.45, facecolor=C_BLUE_FACADE, edgecolor=C_NAVY, lw=1.5, zorder=5))
    # Tramo frontal ala izquierda (Y_ext in [0.34, 10.97] -> y_w in [-10.97, -0.34])
    ax_w.add_patch(patches.Rectangle((-10.97, 0.0), 10.63, 4.45, facecolor="#1F5CA8", edgecolor=C_NAVY, lw=1.2, zorder=4))
    draw_railing_elev(ax_w, -25.35, -0.34, 4.45)

    # Marquesina BAER a la derecha (Y_ext in [-25.15, -4.09] -> y_w in [4.09, 25.15])
    for cy in (5.5, 14.5, 23.8):
        ax_w.add_patch(patches.Rectangle((cy - 0.28, 0.0), 0.56, 3.60, facecolor=C_CONCRETE, edgecolor="#475569", lw=0.8, zorder=3))
    ax_w.add_patch(patches.Rectangle((4.09, 3.60), 21.06, 1.45, facecolor=C_RED, edgecolor="#7F1D1D", lw=1.1, zorder=4))

    # Galpón Rojo Sur TECHO_H en primer plano lateral izquierdo (Y_ext in [14.5, 44.5] -> y_w in [-44.5, -14.5])
    ax_w.add_patch(patches.Rectangle((-44.50, 3.15), 30.00, 1.20, facecolor="#C83228", edgecolor="#7F1D1D", lw=1.2, zorder=7))
    for gcy in np.linspace(-44.0, -15.0, 6):
        ax_w.plot([gcy, gcy], [0.0, 3.15], color="#475569", lw=1.2, zorder=6)

    # Silueta Cuerpo Central PA + Rotonda Airside + Piso 2 APP + Cabina TWR triangulada
    ax_w.add_patch(patches.Rectangle((-38.20, 4.45), 42.70, 4.40, facecolor="#1E4A8A", edgecolor=C_NAVY, lw=1.1, zorder=3))
    ax_w.add_patch(patches.Rectangle((-38.20, 8.85), 15.75, 3.60, facecolor="#1B4682", edgecolor=C_NAVY, lw=1.1, zorder=4))
    draw_railing_elev(ax_w, -43.89, -38.20, 8.85)
    draw_railing_elev(ax_w, -32.65, -19.40, 12.45)
    draw_twr_cab(ax_w, cx=-29.68, z_deck=13.75, show_ladder=False, width=4.35)

    ax_w.text(-36.5, 5.5, "Escalonamientos\nAirside (3 tramos)", ha="center", va="bottom", fontsize=6.3, fontweight="bold", color=C_NAVY)
    ax_w.annotate(
        "Muro Lateral Izq.\n(14.38 m)", xy=(-18.1, 3.2), xytext=(-36.5, 12.0),
        arrowprops=dict(arrowstyle="-|>", color=C_NAVY, lw=1.0),
        ha="center", va="bottom", fontsize=6.2, fontweight="bold", color=C_NAVY,
        bbox=dict(boxstyle="round,pad=0.14", facecolor="#FFFFFF", edgecolor="#94A3B8", alpha=0.92), zorder=11
    )
    ax_w.text(14.6, 6.2, "Marquesina\nBAER (21m)", ha="center", va="bottom", fontsize=6.4, fontweight="bold", color="#991B1B")

    out_p = OUT_DIR / "lamina_02_alzados_4_fachadas_360.png"
    plt.savefig(str(out_p), dpi=200, facecolor="white")
    plt.close(fig)
    if ARTIFACT_DIR.exists():
        shutil.copy2(out_p, ARTIFACT_DIR / out_p.name)
    print(f"[OK] Lámina 02 generada: {out_p}")


def generate_lamina_03(geo: dict):
    fig = plt.figure(figsize=(24, 15), dpi=200)
    draw_institutional_frame(
        fig,
        "DIAGNÓSTICO DE INTEGRACIÓN 3D EN BLENDER — LÁMINA 03 DE 03",
        "ESTADO ACTUAL (ALA ESTE — PLANTA BAJA) VS. ENVOLVENTE REAL 360°",
        "Análisis de cobertura volumétrica (~29.5% modelado en 1 nivel vs. 100% real en 4 niveles) y verificación de empalme sin colisión con la Torre Cilíndrica",
    )

    # Panel Izquierdo: Superposición en Planta
    ax_p = fig.add_axes([0.045, 0.10, 0.51, 0.74])
    ax_p.set_aspect("equal")
    ax_p.set_facecolor("#F8FAFC")
    ax_p.grid(True, linestyle=":", color="#CBD5E1", lw=0.8)

    # Envolvente real faltante (rojo suave rayado)
    ax_p.add_patch(
        patches.Polygon(
            geo["ext"], closed=True, facecolor="#FEE2E2", edgecolor=C_RED,
            lw=2.0, hatch="///", alpha=0.85, zorder=2,
            label="FALTANTE (~70.5%): Cuerpo Central, Marquesina BAER, Ala Izq. y Airside"
        )
    )
    # Lo que YA existe en escena_ala_este_planta_baja.blend (Ala Este — Planta Baja)
    rao_poly = [
        (0.0, 0.0), (26.5, 0.0), (26.5, 6.5), (30.0, 6.5), (30.0, 10.0),
        (25.75, 10.0), (25.75, 14.5), (26.0, 14.5), (26.0, 26.5),
        (20.5, 26.5), (20.5, 35.0), (17.0, 35.0), (17.0, 37.0),
        (-3.0, 37.0), (-3.0, 4.5), (0.0, 4.5)
    ]
    ax_p.add_patch(
        patches.Polygon(
            rao_poly, closed=True, facecolor="#2563EB", alpha=0.55,
            edgecolor="#1E3A8A", lw=2.2, zorder=4,
            label="EXISTENTE en escena_ala_este_planta_baja.blend (solo Ala Este PB RAO, Z ≤ 4.30 m)"
        )
    )
    # Zona de ampliación interior [-3.0, 0.0] x [4.5, 37.0]
    ax_p.add_patch(
        patches.Rectangle(
            (-3.0, 4.5), 3.0, 32.5, facecolor="#F59E0B", alpha=0.55,
            edgecolor="#B45309", lw=1.6, zorder=5,
            label="Ampliación interior RAO (X ∈ [-3, 0], Y ≥ 4.5m): absorbida en Cuerpo Central"
        )
    )
    # Torre Cilíndrica Acristalada
    theta_c = np.linspace(math.pi, 2 * math.pi, 40)
    cx_t, cy_t, r_t = -3.09, -1.80, 3.09
    tower_pts = [(-6.18, 0.0)] + [(cx_t + r_t * math.cos(a), cy_t + r_t * math.sin(a)) for a in theta_c] + [(0.0, 0.0)]
    ax_p.add_patch(
        patches.Polygon(
            tower_pts, closed=True, facecolor="#06B6D4", alpha=0.75,
            edgecolor="#0E7490", lw=2.2, zorder=6,
            label="Empalme Limpio: Torre Cilíndrica (X ∈ [-6.18, 0], Y ∈ [-4.89, 0])"
        )
    )

    # Callout de empalme sin colisión
    ax_p.annotate(
        "EMPALME SIN COLISIÓN EN (X=0, Y=0)\nRecepción inicia en X=0.0m;\nAmpliación -3.0m inicia recién en Y=4.5m",
        xy=(0.0, 0.0), xytext=(8.0, -17.0),
        arrowprops=dict(arrowstyle="-|>", color="#0E7490", lw=2.0),
        fontsize=8.5, fontweight="bold", color="#0F172A",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#ECFEFF", edgecolor="#0E7490", lw=1.3),
        zorder=10
    )

    ax_p.set_xlim(-60, 50)
    ax_p.set_ylim(-29, 51)
    ax_p.set_xlabel("X_blend / X_ext (metros)", fontsize=9.0, fontweight="bold", color=C_NAVY)
    ax_p.set_ylabel("Y_blend / Y_ext (metros)", fontsize=9.0, fontweight="bold", color=C_NAVY)
    ax_p.set_title("A. COMPARATIVA EN PLANTA: MODELO ACTUAL VS. EDIFICIO COMPLETO", fontsize=11.0, fontweight="bold", color=C_NAVY, pad=10)
    ax_p.legend(loc="upper left", fontsize=7.6, framealpha=0.95, edgecolor=C_NAVY)

    # Panel Derecho Arriba: Comparativa de Corte Vertical / Alturas
    ax_z = fig.add_axes([0.60, 0.48, 0.365, 0.36])
    ax_z.set_facecolor("#F8FAFC")
    ax_z.grid(True, axis="y", linestyle=":", color="#CBD5E1")
    cats = ["Actual\nBlender\n(RAO PB)", "Ala IUAC\nReal\n(PB+Bar.)", "Planta\nAlta\nCentral", "Torre\nVidrio\n(3 Niv.)", "Piso 2\nAPP +\nMirador", "Piso 3\nCabina\nTWR"]
    vals = [3.20, 5.40, 9.16, 10.45, 12.45, 17.20]
    cols = ["#94A3B8", "#3B82F6", "#F59E0B", "#0EA5E9", "#10B981", "#DC2626"]
    bars = ax_z.bar(cats, vals, color=cols, edgecolor=C_NAVY, lw=1.2, width=0.58, zorder=3)
    for b_bar, v in zip(bars, vals):
        ax_z.text(b_bar.get_x() + b_bar.get_width() / 2, v + 0.35, f"{v:.2f} m", ha="center", va="bottom", fontsize=8.5, fontweight="heavy", color=C_NAVY)
    ax_z.set_ylim(0, 19.8)
    ax_z.set_ylabel("Altura Z sobre acera (m)", fontsize=9.0, fontweight="bold", color=C_NAVY)
    ax_z.set_title("B. PERFIL DE ALTURAS: BRECHA VERTICAL ACTUAL VS. REAL", fontsize=10.5, fontweight="bold", color=C_NAVY, pad=8)
    ax_z.tick_params(labelsize=8.0)

    # Panel Derecho Abajo: Render actual + Estrategia Modular de Colecciones Blender
    ax_txt = fig.add_axes([0.60, 0.09, 0.365, 0.33])
    ax_txt.axis("off")
    ax_txt.add_patch(patches.Rectangle((0, 0), 1, 1, facecolor="#F8FAFC", edgecolor=C_NAVY, lw=1.4))
    ax_txt.text(0.04, 0.91, "C. ARQUITECTURA MODULAR RECOMENDADA PARA BLENDER", fontsize=10.2, fontweight="heavy", color=C_NAVY, va="top")
    ax_txt.plot([0.04, 0.96], [0.83, 0.83], color=C_RED, lw=1.5)

    lines = [
        ("1. Ext_Ala_Derecha_IUAC:", "Pretil a Z=4.45m, 3 col. blancas, loggia, emblema 3D\nIUAC, astas/banderas y barandal de azotea."),
        ("2. Ext_Torre_Vidrio_TWR:", "Torre curva 3 niv. + fuste APP + mirador semicircular\ny cabina TWR roja/azul en Piso 3."),
        ("3. Ext_Central_BAER:", "Bloque 2 niv. (3 ventanales PA), marquesina roja de\n6 columnas, aviso BAER y obelisco frontal."),
        ("4. Ext_Ala_Izq_Guardia:", "Ala simétrica oeste (3 col.), retranqueo de 10.63m,\nmuro lateral de 14.38m y valla en cubierta."),
        ("5. Ext_Airside_360:", "Muro recto de plataforma 56.66m, 3 escalonamientos\nsuroeste y anexo saliente Baño Norte."),
        ("6. Ext_Vialidad_Entorno:", "Asfalto 4K, cunetas, rejillas, garita GUARDIA,\nbarrera vehicular, palmeras y alumbrado curvo."),
        ("9. Contexto_SVBC_360:", "Aeropuerto SVBC real (5x5km): pistas 15/33 y 02/20,\nhangares, aduana y Terminal Internacional."),
    ]
    y_cur = 0.79
    for head, body in lines:
        ax_txt.text(0.035, y_cur, head, fontsize=7.9, fontweight="heavy", color=C_NAVY, va="top")
        ax_txt.text(0.355, y_cur, body, fontsize=7.5, color="#1E293B", va="top", linespacing=1.18)
        y_cur -= 0.112

    out_p = OUT_DIR / "lamina_03_diagnostico_empalme_blender.png"
    plt.savefig(str(out_p), dpi=200, facecolor="white")
    plt.close(fig)
    if ARTIFACT_DIR.exists():
        shutil.copy2(out_p, ARTIFACT_DIR / out_p.name)
    print(f"[OK] Lámina 03 generada: {out_p}")


def generate_lamina_04(geo: dict):
    """
    Lámina 04 de 04: Evidencia Forense 360° (Fachada Airside Real, Triangulación TWR,
    Levantamiento Fotogramétrico Terminal_2_IUAC.glb y Contexto Aeroportuario SVBC 5x5 km).
    """
    fig = plt.figure(figsize=(24, 15), dpi=200)
    draw_institutional_frame(
        fig,
        "INVESTIGACIÓN FORENSE 360° MULTIFUENTE — LÁMINA 04 DE 04",
        "EVIDENCIA AIRSIDE REAL, TRIANGULACIÓN TWR Y CONTEXTO AEROPORTUARIO SVBC",
        "Correlación integral: Ortofoto Satelital Rectificada + Texturas Fotográficas Airside (TERMINAL2 / PARED_T2 / TECHO_H) + Triangulación 3 Cámaras + Mapa SVBC",
    )

    # Panel A (Sup. Izq.): Ortofoto rectificada en (X_ext, Y_ext) con huella OSM + TWR real + Rotonda Airside + Galpón Rojo
    ax_a = fig.add_axes([0.04, 0.50, 0.43, 0.36])
    orto_path = OUT_DIR / "00_ortofoto_terminal_detalle.png"
    orto_img = mpimg.imread(str(orto_path))
    H_o, W_o = orto_img.shape[:2]
    b = geo["cache"]["ortofoto_detalle_bbox"]
    coords = geo["coords_latlon"]
    lat0, lon0 = coords[0]
    m_lat = 110606.0
    m_lon = 111320.0 * math.cos(math.radians(lat0))
    xy = [((lon - lon0) * m_lon, (lat - lat0) * m_lat) for lat, lon in coords]
    x1, y1 = xy[12]
    x2, y2 = xy[13]
    theta = -math.atan2(y2 - y1, x2 - x1)
    uv_raw = [(x * math.cos(theta) - y * math.sin(theta), x * math.sin(theta) + y * math.cos(theta)) for x, y in xy]
    min_u, min_v = min(p[0] for p in uv_raw), min(p[1] for p in uv_raw)

    xe_g = np.linspace(-72.0, 52.0, 620)
    ye_g = np.linspace(58.0, -32.0, 450)
    XE, YE = np.meshgrid(xe_g, ye_g)
    U = 45.16 - XE + min_u
    V = 45.60 - YE + min_v
    ct, st = math.cos(-theta), math.sin(-theta)
    LON = lon0 + (U * ct - V * st) / m_lon
    LAT = lat0 + (U * st + V * ct) / m_lat
    my_min, my_max = merc_y(b[1]), merc_y(b[3])
    PX = np.clip(((LON - b[0]) / (b[2] - b[0]) * W_o).astype(np.int32), 0, W_o - 1)
    PY = np.clip(((my_max - np.log(np.tan(math.pi / 4.0 + np.radians(LAT) / 2.0))) / (my_max - my_min) * H_o).astype(np.int32), 0, H_o - 1)
    rect_img = orto_img[PY, PX]

    ax_a.imshow(rect_img, extent=[-72.0, 52.0, -32.0, 58.0], aspect="equal")
    ax_a.add_patch(patches.Polygon(geo["ext"], closed=True, facecolor="none", edgecolor="#00E5FF", lw=2.0, label="Huella OSM (36 vértices)"))
    ax_a.add_patch(patches.Rectangle((-5.25, 27.50), 4.40, 4.35, facecolor="#EF4444", alpha=0.55, edgecolor="#FFFFFF", lw=1.6, label="TWR Real (Y=27.5..31.85 m)"))
    ang_r = np.linspace(0, math.pi, 32)
    rot_pts = [(-6.18, 38.20), (-6.18, 40.80)] + [(-3.09 + 3.09 * math.cos(a), 40.80 + 3.09 * math.sin(a)) for a in ang_r] + [(0.0, 40.80), (0.0, 38.20)]
    ax_a.add_patch(patches.Polygon(rot_pts, closed=True, facecolor="#38BDF8", alpha=0.55, edgecolor="#FFFFFF", lw=1.4, label="Rotonda Airside + Mirador P2"))
    ax_a.add_patch(patches.Rectangle((-66.80, 14.50), 8.50, 30.00, facecolor="none", edgecolor="#FACC15", lw=2.0, linestyle="--", label="Galpón Rojo TECHO_H"))
    ax_a.grid(True, color="#FACC15", alpha=0.35, linestyle=":", lw=0.7)
    ax_a.set_title("A. ORTOFOTO SATELITAL RECTIFICADA EN (X_ext, Y_ext) + VERIFICACIÓN VOLUMÉTRICA", fontsize=10.2, fontweight="heavy", color=C_NAVY, pad=6)
    ax_a.set_xlabel("X_ext (m) — Guardia [-X] ↔ IUAC [+X]", fontsize=8.0, fontweight="bold")
    ax_a.set_ylabel("Y_ext (m) — Landside [-Y] ↔ Airside [+Y]", fontsize=8.0, fontweight="bold")
    ax_a.legend(loc="lower right", fontsize=7.0, framealpha=0.92)

    # Panel B (Sup. Der.): Perfil de Triangulación Fotogramétrica (Cam_01, Cam_03 vs Torre de Vidrio y Cabina TWR)
    ax_b = fig.add_axes([0.52, 0.50, 0.44, 0.36])
    ax_b.set_facecolor("#F8FAFC")
    ax_b.grid(True, linestyle=":", color="#CBD5E1")
    # Silueta simplificada en perfil Y_ext vs Z
    ax_b.add_patch(patches.Rectangle((-4.89, 0.0), 4.89, 9.50, facecolor="#0EA5E9", alpha=0.35, edgecolor="#0369A1", lw=1.6, label="Torre Vidrio Frontal (Z=9.50 + barandal 10.45 m)"))
    ax_b.plot([-4.89, 0.0], [10.45, 10.45], color="#0369A1", lw=1.6, linestyle="--")
    ax_b.add_patch(patches.Rectangle((27.50, 13.75), 4.35, 3.45, facecolor="#DC2626", alpha=0.55, edgecolor="#7F1D1D", lw=1.8, label="Cabina TWR Triangulada (Y=27.5..31.85, Z=17.20 m)"))
    ax_b.plot([29.68, 29.68], [17.20, 21.62], color="#334155", lw=1.6)
    ax_b.add_patch(patches.Rectangle((38.20, 5.15), 5.69, 3.70, facecolor="#38BDF8", alpha=0.45, edgecolor="#0284C7", lw=1.5, label="Rotonda Airside + Mirador P2 (Y=38.2..43.9 m)"))
    # Rayos ópticos desde Cam_01 (-52.2, 1.78) y Cam_03 (-39.2, 2.25) rasantes a Torre de Vidrio
    ys_r = np.linspace(-52.2, 34.0, 50)
    z_r1_sol = 1.78 + ((9.50 - 1.78) / 47.31) * (ys_r + 52.2)
    z_r1_rail = 1.78 + ((10.45 - 1.78) / 47.31) * (ys_r + 52.2)
    ys_r3 = np.linspace(-39.2, 34.0, 50)
    z_r3_rail = 2.25 + ((10.45 - 2.25) / 34.31) * (ys_r3 + 39.2)
    ax_b.plot(ys_r, z_r1_sol, color="#16A34A", lw=1.5, label="Cam_01 (Y=-52.2): TWR asoma sobre Z=9.50m (11.46.05 PM)")
    ax_b.plot(ys_r, z_r1_rail, color="#16A34A", lw=1.1, linestyle=":")
    ax_b.plot(ys_r3, z_r3_rail, color="#EA580C", lw=1.6, linestyle="-.", label="Cam_03 (Y=-39.2): Solo antenas visibles (aeropuerto-7.jpg)")
    ax_b.set_xlim(-55, 48)
    ax_b.set_ylim(0, 23.5)
    ax_b.set_title("B. TRIANGULACIÓN FOTOGRAMÉTRICA EN PERFIL (Y_ext vs. Z) — 3 CÁMARAS REALES", fontsize=10.2, fontweight="heavy", color=C_NAVY, pad=6)
    ax_b.set_xlabel("Y_ext (m) — Cámaras Landside [-Y] ↔ Edificio ↔ Airside [+Y]", fontsize=8.0, fontweight="bold")
    ax_b.set_ylabel("Cota Z (m)", fontsize=8.0, fontweight="bold")
    ax_b.legend(loc="upper left", fontsize=7.0, framealpha=0.94)

    # Panel C (Inf. Izq.): Evidencia Fotográfica Airside Real (TERMINAL2.png + PARED_T2.png + TECHO_H.png)
    tex_svbc = PROJECT_DIR / "assets" / "aeropuerto_svbc_fsx" / "converted" / "textures"
    ax_c1 = fig.add_axes([0.04, 0.25, 0.43, 0.16])
    t2_p = tex_svbc / "TERMINAL2.png"
    if t2_p.exists():
        ax_c1.imshow(mpimg.imread(str(t2_p)))
    ax_c1.set_xticks([]); ax_c1.set_yticks([])
    ax_c1.set_title("C1. EVIDENCIA FOTOGRÁFICA AIRSIDE REAL (TERMINAL2.png): RÓTULO BARCELONA + CARGA + EMBARQUE", fontsize=8.8, fontweight="heavy", color=C_NAVY, pad=4)

    ax_c2 = fig.add_axes([0.04, 0.085, 0.135, 0.135])
    pt2_p = tex_svbc / "PARED_T2.png"
    if pt2_p.exists():
        ax_c2.imshow(mpimg.imread(str(pt2_p)))
    ax_c2.set_xticks([]); ax_c2.set_yticks([])
    ax_c2.set_title("C2. RETÍCULA 5×4 PA", fontsize=8.0, fontweight="bold", color=C_NAVY, pad=3)

    ax_c3 = fig.add_axes([0.19, 0.085, 0.135, 0.135])
    t21_p = tex_svbc / "TERMINAL2_1.png"
    if t21_p.exists():
        ax_c3.imshow(mpimg.imread(str(t21_p)))
    ax_c3.set_xticks([]); ax_c3.set_yticks([])
    ax_c3.set_title("C3. CARPINTERÍA BLANCA SO", fontsize=8.0, fontweight="bold", color=C_NAVY, pad=3)

    ax_c4 = fig.add_axes([0.335, 0.085, 0.135, 0.135])
    th_p = tex_svbc / "TECHO_H.png"
    if th_p.exists():
        ax_c4.imshow(mpimg.imread(str(th_p)))
    ax_c4.set_xticks([]); ax_c4.set_yticks([])
    ax_c4.set_title("C4. GALPÓN SUR TECHO_H", fontsize=8.0, fontweight="bold", color=C_NAVY, pad=3)

    # Panel D (Inf. Der.): Contexto Georreferenciado SVBC 5x5 km
    ax_d = fig.add_axes([0.52, 0.085, 0.44, 0.34])
    ctx_p = OUT_DIR / "00_ortofoto_contexto_aeropuerto.png"
    if ctx_p.exists():
        ax_d.imshow(mpimg.imread(str(ctx_p)))
    ax_d.set_xticks([]); ax_d.set_yticks([])
    ax_d.set_title("D. CONTEXTO GEORREFERENCIADO 360° SVBC (COLECCIÓN 09: PISTAS 15/33 · 02/20 · HANGARES · TERMINAL INT.)", fontsize=8.8, fontweight="heavy", color=C_NAVY, pad=5)

    out_p = OUT_DIR / "lamina_04_evidencia_360_airside_y_contexto_svbc.png"
    plt.savefig(str(out_p), dpi=200, facecolor="white")
    plt.close(fig)
    if ARTIFACT_DIR.exists():
        shutil.copy2(out_p, ARTIFACT_DIR / out_p.name)
    print(f"[OK] Lámina 04 generada: {out_p}")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    geo = load_geodata()
    export_spec_json(geo)
    generate_lamina_01(geo)
    generate_lamina_02(geo)
    generate_lamina_03(geo)
    generate_lamina_04(geo)
    print("[OK] Paquete completo de investigación 360° (4 láminas + JSON) generado con éxito.")


if __name__ == "__main__":
    main()
