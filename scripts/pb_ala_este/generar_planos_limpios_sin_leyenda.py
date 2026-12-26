"""
Genera SOLO LOS PLANOS LIMPIOS (sin leyenda, sin logo, sin encabezado, sin marcos)
y SIN SOMBRAS DE MOBILIARIO, con codificacion estricta:
  - AMARILLO (#FACC15 / #B45309): PUERTAS
  - AZUL     (#2563EB / #1E3A8A): VENTANAS / VENTANALES
  - NARANJA  (#F97316):           PERIMETRO DE LA FACHADA EXTERIOR DE LA ESCENA FINAL

Lienzo metrico UNIFICADO 1:100 exacto — ORIGEN UNIVERSAL (0, 0) = CENTRO PUERTA PRINCIPAL:
  - X in [-66.0, 39.0] m  (105.0 m)
  - Y in [-27.0, 48.0] m  (75.0 m)
  - PDF: 2976.3780 x 2125.9843 pt (28.3464567 pt/m)
  - PNG: 5250 x 3750 px (50.00 px/m exactos; origen (0,0) en pixel (3300, 2400))
  - Perimetro naranja = Perimetro real modificado 34 vertices (Este/NE ajustado a escena_ala_este_planta_baja + Satelite z=20 + OSM v13..v34) + Torre Cilindrica + vanos PB fachada
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

import fitz
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle
import numpy as np
from PIL import Image, ImageDraw, ImageFont

CONV_DIR = Path(r"C:\Users\javie\.gemini\antigravity\brain\78d953eb-8bcb-46b3-bf06-cf9c1d48a539")
SCRATCH_DIR = CONV_DIR / "scratch"
sys.path.insert(0, str(SCRATCH_DIR))
import reconciliar_pb_iterativo as rec

PDF_RAO_PATH = CONV_DIR / ".user_uploaded" / "media_1798252219875_40f05247.pdf"
CAD_JSON_PATH = SCRATCH_DIR / "geometria_cad_pb_nueva.json"
ESCENA_CAD_JSON_PATH = SCRATCH_DIR / "geometria_cad_escena_ala_este_pb.json"
ANCHORS_PATH = Path(r"G:\Mi unidad\Planos IUAC\04_Trabajo en equipo\PB_Ala_Este_Centralizada\Consenso\pb_master_anchors.json")
SPEC_FACHADA_PATH = Path(r"c:\Users\javie\OneDrive\Escritorio\Javier\IUAC\Planos IUAC\03_Recursos y Scripts\Recursos\Investigacion_Fachada\especificacion_fachada_completa_iuac.json")
ORTHO_Z20_PATH = Path(r"c:\Users\javie\OneDrive\Escritorio\Javier\IUAC\Planos IUAC\escenas\assets\textures\fachada\ortofoto_google_estacionamiento_z20_4k.png")
OUT_DIR = CONV_DIR / "planos_limpios_sin_leyenda"
OUT_DIR.mkdir(parents=True, exist_ok=True)

X_MIN, X_MAX = -66.0, 39.0  # 105.0 m
Y_MIN, Y_MAX = -27.0, 48.0  # 75.0 m
W_M = X_MAX - X_MIN
H_M = Y_MAX - Y_MIN

RAO_OX_PT = 688.26
RAO_OY_PT = 1019.32
PT_PER_M_100 = 72.0 / 2.54  # 28.34645669 pt/m
W_PT = W_M * PT_PER_M_100   # 2976.3780 pt
H_PT = H_M * PT_PER_M_100   # 2125.9843 pt
W_IN = W_M / 2.54
H_IN = H_M / 2.54
DPI_EXACT = 127
PX_PER_M = 50.0             # 127 dpi / 2.54 = 50.00 px/m exactos
W_PX, H_PX = 5250, 3750
FOOTER_H = 116

# Anclaje universal unico: centro de la Puerta Doble de Entrada Principal = (0.0000, 0.0000)
RAO_DOOR_X, RAO_DOOR_Y = 6.0000, 0.0000    # RAO: X in [5.00, 7.00], Y = 0.00
ESC_DOOR_X, ESC_DOOR_Y = 5.1600, 0.0000    # Escena 15/12: Mesh_72 X in [4.24, 6.08], Y = 0.00
PB3D_DOOR_X, PB3D_DOOR_Y = 8.6000, 0.4400  # PB3D & Fachada: X in [7.40, 9.80], Y = 0.44

# Calibracion satelital Google z=20 contra linea roja de entrada/ventanales (media_1798258993471_edd44045.jpg):
# Y_door_red = +1.724 m (dX_center = +0.008 m -> 0.000 m). Mueve la ortofoto -1.724 m en Y
# para que Entrada + Ventanas (Y_door=0.000) queden sobre el borde frontal real y todo el edificio calce 1:1.
SAT_X_OFFSET_M = 0.0000
SAT_Y_OFFSET_M = 1.7240

X_SPLIT_RAO_RAW = 8.0000
X_SPLIT_DOOR = X_SPLIT_RAO_RAW - RAO_DOOR_X      # +2.0000 m
X_SPLIT_3D_RAW = X_SPLIT_DOOR + PB3D_DOOR_X      # 10.6000 m

# Paleta estricta solicitada
COL_DOOR_FILL = "#FACC15"   # Amarillo brillante
COL_DOOR_EDGE = "#B45309"   # Borde ambar oscuro (maxima legibilidad)
COL_WIN_FILL = "#38BDF8"    # Azul claro luminoso
COL_WIN_EDGE = "#1D4ED8"    # Azul electrico oscuro
COL_FACADE_ORANGE = "#F97316"  # Naranja perimetral modificado (34 vertices: Este/NE ajustado + Satelite z=20 + OSM v13..v34)

# Huella base de 36 vertices (OpenStreetMap Way 118845960 / lamina_03_diagnostico_empalme_blender.png)
SPEC_FACHADA = json.loads(SPEC_FACHADA_PATH.read_text(encoding="utf-8"))
AIRPORT_36V_OSM_RAW: list[tuple[float, float]] = [
    (float(v["x_ext_m"]), float(v["y_ext_m"])) for v in SPEC_FACHADA["poligono_exterior_36_vertices"]
]

# Extension Este del plano morado en memoria (sin tocar el .blend ni el JSON extraido)
ESC_EAST_EXT_M = 1.00

# Perimetro Este/NE modificado (media_1798259889010_4bc5a423.jpg + holguras Aula November / Auditorio / extension +1.0m):
EAST_NE_MOD_3D_RAW: list[tuple[float, float]] = [
    (30.15, 0.00),   # u0:  SE esquina ampliada (X_door=+21.55, cubre Aula November +21.41 y ventana Este)
    (30.15, 6.49),   # u1:  quiebre Sur hacia saliente Aula Juliett (X_door=+21.55, Y_door=+6.05)
    (33.94, 6.49),   # u2:  esquina SE Aula Juliett (X_door=+25.34, Y_door=+6.05)
    (33.94, 10.51),  # u3:  esquina NE Aula Juliett (X_door=+25.34, Y_door=+10.07)
    (30.90, 10.51),  # u4:  retorno muro medio Este (X_door=+22.30, cubre Banos +22.16 y Serv/Kilo/Mike +21.91)
    (30.90, 19.36),  # u5:  tramo medio Este hasta escalon 1 (X_door=+22.30, Y_door=+18.92)
    (33.49, 19.36),  # u6:  escalon 1 Este (X_door=+24.89, Y_door=+18.92; verificado satelite)
    (33.49, 27.25),  # u7:  tramo medio alto Este (X_door=+24.89, Y_door=+26.81)
    (42.31, 27.25),  # u8:  escalon 2 Este hacia anexo NE (X_door=+33.71, Y_door=+26.81)
    (42.31, 35.78),  # u9:  esquina NE anexo (X_door=+33.71, Y_door=+35.34; OSM v7=35.39)
    (20.65, 35.78),  # u10: borde Norte real +0.66m E (X_door=+12.05, cubre Auditorio NE +11.91)
    (20.65, 45.60),  # u11: retorno vertical Norte hacia muro Airside (X_door=+12.05, Y_door=+45.16)
]

# Perimetro real modificado de 34 vertices (u0..u11 + OSM v13..v34; omite v35 duplicado)
AIRPORT_REAL_PERIMETER_3D_RAW: list[tuple[float, float]] = EAST_NE_MOD_3D_RAW + AIRPORT_36V_OSM_RAW[13:35]

# Saliente tecnico de ventana Este en X=30.08 (construir_fachada_360.py L3535)
ESTE_VENT_BUMP_3D_RAW = [(29.54, 3.20), (30.08, 3.20), (30.08, 6.20), (29.54, 6.20)]

# Puertas y portones PB que salen en la fachada exterior (construir_fachada_360.py Sectores 1-5)
FACADE_PB_DOORS_3D_RAW: list[tuple[float, float, float, float, str]] = [
    (7.40, 0.44, 9.80, 0.44, "H"),        # IUAC_Puerta_Doble (ORIGEN 0,0)
    (-15.30, -1.52, -7.20, -1.52, "H"),   # Central_PB_Acceso_Principal (bajo Marquesina BAER)
    (-38.45, 0.90, -36.45, 0.90, "H"),    # Guardia_Puerta_Doble
    (-39.92, 7.60, -39.92, 8.75, "V"),    # Guardia_Retranqueo_Vano1
    (-39.92, 9.15, -39.92, 10.45, "V"),   # Guardia_Retranqueo_Vano2
    (-21.50, 45.46, -15.00, 45.46, "H"),  # Airside_Porton_Embarque_01
    (-10.50, 45.46, -4.50, 45.46, "H"),   # Airside_Porton_Embarque_02
    (-0.50, 45.46, 4.00, 45.46, "H"),     # Airside_Porton_Embarque_03
    (8.50, 45.46, 14.00, 45.46, "H"),     # Airside_Porton_Embarque_04
    (14.80, 45.46, 19.40, 45.46, "H"),    # Airside_Porton_Embarque_05 (rectificado <= X_ext=19.99)
]

# Ventanas y ventanales PB que salen en la fachada exterior (construir_fachada_360.py Sectores 1-5)
FACADE_PB_WINDOWS_3D_RAW: list[tuple[float, float, float, float, str]] = [
    (3.60, 0.44, 7.40, 0.44, "H"),        # IUAC_Ventanal_Izq
    (9.80, 0.44, 12.10, 0.44, "H"),       # IUAC_Ventanal_Der (auditado 2026 F03)
    (30.15, 3.55, 30.15, 5.85, "V"),      # IUAC_Este_Ventana_Aluminio (enrasada en u0-u1 X_ext=30.15)
    (34.50, 35.78, 37.50, 35.78, "H"),    # Bano_Norte_Vent_Aseo (borde Norte calibrado Y_ext=35.78)
    (38.60, 35.78, 41.60, 35.78, "H"),    # Bano_Norte_Vent_Duchas (borde Norte calibrado Y_ext=35.78)
    (-0.26, -1.62, -0.26, -0.96, "V"),    # Torre_Ventana_LatDerA_N1
    (-0.26, -0.82, -0.26, -0.16, "V"),    # Torre_Ventana_LatDerB_N1
    (-26.70, -3.86, -25.65, -3.86, "H"),  # Central_PB_Vent_1
    (-25.37, -3.86, -24.32, -3.86, "H"),  # Central_PB_Vent_2
    (-21.25, -3.86, -20.62, -3.86, "H"),  # Central_PB_Vent_3
    (-20.04, -3.86, -19.12, -3.86, "H"),  # Central_PB_Vent_4
    (-35.75, 0.96, -30.95, 0.96, "H"),    # Guardia_Loggia_Ventanal
    (-52.61, 11.40, -52.61, 12.60, "V"),  # Guardia_Ext_PB_Vent_Lat_Oeste
    (-51.90, 11.12, -48.89, 11.12, "H"),  # Guardia_Ext_PB_Ventanal_Cian_1
    (-48.71, 11.12, -45.49, 11.12, "H"),  # Guardia_Ext_PB_Ventanal_Cian_2
    (-45.31, 11.12, -42.00, 11.12, "H"),  # Guardia_Ext_PB_Ventanal_Cian_3
    (-38.50, 34.77, -30.50, 34.77, "H"),  # Airside_SW_Ventana1
    (-50.20, 32.24, -43.20, 32.24, "H"),  # Airside_SW_Ventana2
]

# 4 panos curvos PB de la Torre Semicilindrica (Torre_Vidrio_N1_P1..P4)
TORRE_CENTER_3D_RAW = (-3.09, -1.80)
TORRE_R_EXT = 3.09
TORRE_R_GLASS = 2.83
TORRE_WIN_SPANS_DEG = [(192.5, 221.5), (232.5, 264.5), (275.5, 307.5), (318.5, 347.5)]


def ensure_exact_px(img: Image.Image) -> Image.Image:
    if img.size != (W_PX, H_PX):
        assert abs(img.size[0] - W_PX) <= 2 and abs(img.size[1] - H_PX) <= 2, f"Tamano inesperado: {img.size}"
        img = img.resize((W_PX, H_PX), Image.Resampling.LANCZOS)
    return img


def pt_to_m_rao(x: float, y: float) -> tuple[float, float]:
    return ((x - RAO_OX_PT) / PT_PER_M_100, (RAO_OY_PT - y) / PT_PER_M_100)


def pt_to_m_door(x: float, y: float) -> tuple[float, float]:
    xr, yr = pt_to_m_rao(x, y)
    return (xr - RAO_DOOR_X, yr - RAO_DOOR_Y)


def shift_rao_west(rw: dict[str, Any], dx: float = -RAO_DOOR_X, dy: float = -RAO_DOOR_Y) -> dict[str, Any]:
    return {
        "walls": [[x0 + dx, y0 + dy, x1 + dx, y1 + dy] for x0, y0, x1, y1 in rw["walls"]],
        "windows": [[[p0[0] + dx, p0[1] + dy], [p1[0] + dx, p1[1] + dy]] for p0, p1 in rw["windows"]],
        "doors_segs": [[[p0[0] + dx, p0[1] + dy], [p1[0] + dx, p1[1] + dy]] for p0, p1 in rw["doors_segs"]],
        "doors_dashed": list(rw["doors_dashed"]),
    }


def draw_facade_orange_perimeter(ax, lw: float = 4.0, zorder: int = 18) -> None:
    """Dibuja el perimetro real modificado (34 vertices: Este/NE ajustado + Satelite z=20 + OSM v13..v34) + arco Torre + puertas/ventanas PB."""
    dx, dy = PB3D_DOOR_X, PB3D_DOOR_Y
    # 1. Poligono exterior real cerrado de 34 vertices (u0..u11 modificado + OSM v13..v34)
    pts = [(x - dx, y - dy) for x, y in AIRPORT_REAL_PERIMETER_3D_RAW]
    pts.append(pts[0])
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=COL_FACADE_ORANGE, lw=lw, solid_joinstyle="miter", zorder=zorder)

    # 2. Arco semicircular exterior de la Torre Cilindrica Acristalada
    tcx, tcy = TORRE_CENTER_3D_RAW
    ths = np.linspace(np.pi, 2.0 * np.pi, 48)
    arc_x = [(-6.18 - dx)] + [tcx + TORRE_R_EXT * np.cos(t) - dx for t in ths] + [(0.00 - dx)]
    arc_y = [(0.00 - dy)] + [tcy + TORRE_R_EXT * np.sin(t) - dy for t in ths] + [(0.00 - dy)]
    ax.plot(arc_x, arc_y, color=COL_FACADE_ORANGE, lw=2.6, solid_joinstyle="round", zorder=zorder)

    # 4. Referencias internas de modulo en naranja punteado fino (NO son muros exteriores)
    ax.plot([0.00 - dx, 0.00 - dx], [0.00 - dy, 45.60 - dy], color=COL_FACADE_ORANGE, lw=1.5, ls="--", alpha=0.65, zorder=zorder - 1)
    ax.plot(
        [0.00 - dx, 3.50 - dx, 3.50 - dx],
        [4.20 - dy, 4.20 - dy, 0.00 - dy],
        color=COL_FACADE_ORANGE, lw=1.5, ls="--", alpha=0.65, zorder=zorder - 1,
    )

    # 5. Puertas y portones PB de fachada (AMARILLO, espesor 0.34 m)
    thk = 0.34
    for x0, y0, x1, y1, orient in FACADE_PB_DOORS_3D_RAW:
        if orient == "H":
            rx, ry, rw, rh = x0 - dx, y0 - thk * 0.5 - dy, x1 - x0, thk
        else:
            rx, ry, rw, rh = x0 - thk * 0.5 - dx, y0 - dy, thk, y1 - y0
        ax.add_patch(
            Rectangle(
                (rx, ry), rw, rh,
                facecolor=COL_DOOR_FILL, edgecolor=COL_DOOR_EDGE,
                lw=1.1, alpha=0.92, zorder=zorder + 1,
            )
        )

    # 6. Ventanas y ventanales PB de fachada (AZUL, espesor 0.34 m)
    for x0, y0, x1, y1, orient in FACADE_PB_WINDOWS_3D_RAW:
        if orient == "H":
            rx, ry, rw, rh = x0 - dx, y0 - thk * 0.5 - dy, x1 - x0, thk
        else:
            rx, ry, rw, rh = x0 - thk * 0.5 - dx, y0 - dy, thk, y1 - y0
        ax.add_patch(
            Rectangle(
                (rx, ry), rw, rh,
                facecolor=COL_WIN_FILL, edgecolor=COL_WIN_EDGE,
                lw=1.1, alpha=0.94, zorder=zorder + 1,
            )
        )

    # 7. 4 panos curvos PB de la Torre Semicilindrica (AZUL doble trazo)
    for a0_deg, a1_deg in TORRE_WIN_SPANS_DEG:
        rad = np.deg2rad(np.linspace(a0_deg, a1_deg, 18))
        wx = tcx + TORRE_R_GLASS * np.cos(rad) - dx
        wy = tcy + TORRE_R_GLASS * np.sin(rad) - dy
        ax.plot(wx, wy, color=COL_WIN_EDGE, lw=5.5, solid_capstyle="butt", zorder=zorder + 1)
        ax.plot(wx, wy, color=COL_WIN_FILL, lw=3.0, solid_capstyle="butt", zorder=zorder + 2)


def extract_rao_doors_and_windows(x_max_clip_rao: float | None = None) -> dict[str, Any]:
    """Extrae puertas (amarillo) y ventanas (azul) de Pagina 2 del PDF RAO en coords Origen=Puerta Principal."""
    doc = fitz.open(str(PDF_RAO_PATH))
    pg = doc[1]
    doors_lines: list[tuple[list[tuple[float, float]], bool]] = []
    door_bands: list[tuple[float, float, float, float]] = []
    win_lines: list[list[tuple[float, float]]] = []

    def to_door(p: tuple[float, float]) -> tuple[float, float]:
        return (p[0] - RAO_DOOR_X, p[1] - RAO_DOOR_Y)

    def clip_pt_seg(p0, p1):
        if x_max_clip_rao is None:
            return (p0, p1)
        x0, y0 = p0; x1, y1 = p1
        if x0 > x_max_clip_rao and x1 > x_max_clip_rao:
            return None
        if x0 <= x_max_clip_rao and x1 <= x_max_clip_rao:
            return (p0, p1)
        t = (x_max_clip_rao - x0) / (x1 - x0) if abs(x1 - x0) > 1e-9 else 0.0
        yc = y0 + t * (y1 - y0)
        return ((x0, y0), (x_max_clip_rao, yc)) if x0 <= x_max_clip_rao else ((x_max_clip_rao, yc), (x1, y1))

    for d in pg.get_drawings():
        r = d["rect"]
        bx0, by0 = pt_to_m_rao(r.x0, r.y1)
        bx1, by1 = pt_to_m_rao(r.x1, r.y0)
        if bx1 < -0.3 or bx0 > 30.5 or by1 < -0.3 or by0 > 32.0:
            continue
        col = d.get("color")
        fill = d.get("fill")
        dashes = d.get("dashes") or ""
        width = d.get("width") or 0.0

        # Ventanas azules RAO (12 trazos exactos en X=3.50, X=10.50, X=15.50)
        if col and col[2] > 0.65 and col[0] < 0.25 and fill is None:
            for it in d["items"]:
                if it[0] == "l":
                    p0, p1 = pt_to_m_rao(it[1].x, it[1].y), pt_to_m_rao(it[2].x, it[2].y)
                    cl = clip_pt_seg(p0, p1)
                    if cl:
                        win_lines.append([to_door(cl[0]), to_door(cl[1])])
            continue

        # Puertas cerradas (hoja blanca con borde oscuro)
        if fill and fill[0] > 0.98 and col and abs(col[0] - 0.067) < 0.025:
            if (bx1 - bx0 < 0.08 and 0.4 < by1 - by0 < 1.6) or (by1 - by0 < 0.08 and 0.4 < bx1 - bx0 < 1.6):
                if x_max_clip_rao is None or bx0 <= x_max_clip_rao:
                    cx1 = min(bx1, x_max_clip_rao or 99.0)
                    if by1 - by0 < 0.08:
                        door_bands.append((bx0 - RAO_DOOR_X, by0 - 0.07 - RAO_DOOR_Y, cx1 - RAO_DOOR_X, by1 + 0.07 - RAO_DOOR_Y))
                    else:
                        door_bands.append((bx0 - 0.07 - RAO_DOOR_X, by0 - RAO_DOOR_Y, bx1 + 0.07 - RAO_DOOR_X, by1 - RAO_DOOR_Y))
            continue

        # Umbrales de puerta ("[ 1 1.65 ] 0"), arcos ("[ 4.07 1.76 ] 0") y hojas abiertas (width ~1.4)
        if col and abs(col[0] - 0.067) < 0.025 and fill is None and (bx1 - bx0 < 2.2) and (by1 - by0 < 2.2):
            is_thresh = "[ 1 1.65 ]" in dashes
            is_arc = "[ 4.07 1.76 ]" in dashes
            is_leaf = abs(width - 1.4) < 0.08 and dashes.startswith("[]")
            if not (is_thresh or is_arc or is_leaf):
                continue
            if is_thresh and len(d["items"]) == 1 and d["items"][0][0] == "l":
                p0, p1 = pt_to_m_rao(d["items"][0][1].x, d["items"][0][1].y), pt_to_m_rao(d["items"][0][2].x, d["items"][0][2].y)
                cl = clip_pt_seg(p0, p1)
                if cl:
                    (x0, y0), (x1, y1) = cl
                    if abs(y1 - y0) < 0.03:
                        door_bands.append((min(x0, x1) - RAO_DOOR_X, y0 - 0.09 - RAO_DOOR_Y, max(x0, x1) - RAO_DOOR_X, y0 + 0.09 - RAO_DOOR_Y))
                    elif abs(x1 - x0) < 0.03:
                        door_bands.append((x0 - 0.09 - RAO_DOOR_X, min(y0, y1) - RAO_DOOR_Y, x0 + 0.09 - RAO_DOOR_X, max(y0, y1) - RAO_DOOR_Y))
            for it in d["items"]:
                if it[0] == "l":
                    p0, p1 = pt_to_m_rao(it[1].x, it[1].y), pt_to_m_rao(it[2].x, it[2].y)
                    cl = clip_pt_seg(p0, p1)
                    if cl:
                        doors_lines.append(([to_door(cl[0]), to_door(cl[1])], is_arc))
                elif it[0] == "c":
                    pts = [pt_to_m_rao(it[k].x, it[k].y) for k in (1, 2, 3, 4)]
                    ts = np.linspace(0.0, 1.0, 18)
                    poly = []
                    for t in ts:
                        mt = 1.0 - t
                        px = mt**3 * pts[0][0] + 3 * mt**2 * t * pts[1][0] + 3 * mt * t**2 * pts[2][0] + t**3 * pts[3][0]
                        py = mt**3 * pts[0][1] + 3 * mt**2 * t * pts[1][1] + 3 * mt * t**2 * pts[2][1] + t**3 * pts[3][1]
                        poly.append((px, py))
                    for k in range(len(poly) - 1):
                        cl = clip_pt_seg(poly[k], poly[k + 1])
                        if cl:
                            doors_lines.append(([to_door(cl[0]), to_door(cl[1])], True))
    doc.close()
    return {"door_bands": door_bands, "doors_lines": doors_lines, "win_lines": win_lines}


def draw_rao_dw_colored(ax, rdw: dict[str, Any], zorder: int = 12) -> None:
    # Ventanas RAO en AZUL
    for p0, p1 in rdw["win_lines"]:
        ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color=COL_WIN_EDGE, lw=3.2, solid_capstyle="butt", zorder=zorder)
        ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color=COL_WIN_FILL, lw=1.6, solid_capstyle="butt", zorder=zorder + 1)
    # Puertas RAO en AMARILLO (banda de vano + hoja/arco)
    for x0, y0, x1, y1 in rdw["door_bands"]:
        ax.add_patch(Rectangle((x0, y0), max(0.06, x1 - x0), max(0.06, y1 - y0),
                               facecolor=COL_DOOR_FILL, edgecolor=COL_DOOR_EDGE, lw=0.95, alpha=0.92, zorder=zorder))
    for (p0, p1), is_arc in rdw["doors_lines"]:
        ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color=COL_DOOR_EDGE,
                lw=1.05 if is_arc else 1.75, ls="--" if is_arc else "-", zorder=22)


def classify_3d_door_or_window(name: str) -> str:
    """Clasifica con 100% precision cada abertura 3D en 'door' (amarillo) o 'window' (azul)."""
    low = name.lower()
    if any(k in low for k in (
        "ventanal", "ventana", "vidrio_", "v_cema", "v_aula", "junta_550", "junta_1095",
        "montante_", "sill1", "fuselaje_vent", "fuselaje_vidr",
    )):
        return "window"
    if any(k in low for k in (
        "puerta", "p_dir_", "p_aula_", "p_secretaria", "p_bano", "portal_",
        "p_seccion_media", "p_licencias", "p_cema", "p_cabina", "p_vest_",
        "p_galeria", "p_cuarto", "marco_nicho", "storefront_aula_eco",
    )):
        # Dentro de Storefront_Aula_Eco hay un acceso central
        return "door"
    return "window"


def draw_3d_walls_and_dw(ax, cad: dict[str, Any], dx: float = -PB3D_DOOR_X, dy: float = -PB3D_DOOR_Y,
                         wall_fill: str = "#E2E8F0", wall_edge: str = "#0F172A",
                         alpha_wall: float = 1.0, lw_wall: float = 1.0,
                         door_color: str = COL_DOOR_FILL, door_edge: str = COL_DOOR_EDGE,
                         win_color: str = COL_WIN_FILL, win_edge: str = COL_WIN_EDGE,
                         show_skylight: bool = True, zorder_base: int = 3) -> None:
    # CERO MOBILIARIO (furniture completamente omitido!)
    # Tragaluz / claraboya (solo referencia de techo en trazo fino)
    if show_skylight:
        for sr in cad["skylight_ramp"]:
            x0, y0, x1, y1 = sr["bbox"]
            if sr["kind"] in ("skylight_lama", "claraboya"):
                ax.add_patch(Rectangle((x0 + dx, y0 + dy), x1 - x0, y1 - y0,
                                       facecolor="none", edgecolor="#64748B", lw=0.5,
                                       linestyle="--" if sr["kind"] == "skylight_lama" else ":",
                                       alpha=0.55, zorder=zorder_base))

    # Muros rectangulares cortados a Z=1.25 m
    for w in cad["walls_rect"]:
        x0, y0, x1, y1 = w["bbox"]
        nm = w["name"].lower()
        if "sill1" in nm:
            # Vano F04 (A/C Aula Delta) o F05 (Claraboya Airside) -> VENTANA AZUL
            pad_x = 0.04 if (x1 - x0) < (y1 - y0) else 0.0
            pad_y = 0.04 if (y1 - y0) < (x1 - x0) else 0.0
            ax.add_patch(Rectangle((x0 + dx - pad_x, y0 + dy - pad_y),
                                   (x1 - x0) + 2 * pad_x, (y1 - y0) + 2 * pad_y,
                                   facecolor=win_color, edgecolor=win_edge, lw=1.2, alpha=0.92, zorder=zorder_base + 5))
            continue
        if "airside_s2" in nm:
            y1 = min(y1, 34.40)
        if w["kind"] == "col_round":
            cx, cy = (x0 + x1) / 2.0 + dx, (y0 + y1) / 2.0 + dy
            r = max(x1 - x0, y1 - y0) / 2.0
            ax.add_patch(Circle((cx, cy), r, facecolor=wall_fill, edgecolor=wall_edge,
                                lw=lw_wall, alpha=min(1.0, alpha_wall + 0.25), zorder=zorder_base + 3))
        else:
            ax.add_patch(Rectangle((x0 + dx, y0 + dy), max(0.03, x1 - x0), max(0.03, y1 - y0),
                                   facecolor=wall_fill, edgecolor=wall_edge,
                                   lw=lw_wall, alpha=alpha_wall, zorder=zorder_base + 2))

    # Muros curvos y piel del fuselaje
    for ws in cad["walls_segs"]:
        lw_s = lw_wall + 0.55 if ws["kind"] in ("curve_wall", "fuselage") else lw_wall
        for p0, p1 in ws["segs"]:
            ax.plot([p0[0] + dx, p1[0] + dx], [p0[1] + dy, p1[1] + dy],
                    color=wall_edge, lw=lw_s, alpha=min(1.0, alpha_wall + 0.35), zorder=zorder_base + 3)

    # Puertas (AMARILLO) y Ventanas (AZUL) agrupadas por vano limpio
    for dw in cad["doors_windows"]:
        x0, y0, x1, y1 = dw["bbox"]
        low = dw["name"].lower()
        if "montante_" in low:
            # montantes altos Z>=2.50 m -> omitir para no confundir con puertas a Z=1.25 m
            continue
        kind = classify_3d_door_or_window(dw["name"])
        cx, cy = (x0 + x1) / 2.0 + dx, (y0 + y1) / 2.0 + dy
        w_b, h_b = max(0.03, x1 - x0), max(0.03, y1 - y0)
        # Engrosar ligeramente los vidrios/hojas delgadas para legibilidad nitida a 1:100
        if w_b < 0.14 and h_b > w_b:
            w_b = 0.20
        elif h_b < 0.14 and w_b > h_b:
            h_b = 0.20
        if kind == "door":
            ax.add_patch(Rectangle((cx - w_b / 2.0, cy - h_b / 2.0), w_b, h_b,
                                   facecolor=door_color, edgecolor=door_edge, lw=0.95, alpha=0.94, zorder=zorder_base + 6))
        else:
            ax.add_patch(Rectangle((cx - w_b / 2.0, cy - h_b / 2.0), w_b, h_b,
                                   facecolor=win_color, edgecolor=win_edge, lw=0.95, alpha=0.94, zorder=zorder_base + 6))


def make_fullbleed_fig():
    fig = plt.figure(figsize=(W_IN, H_IN), dpi=DPI_EXACT)
    fig.patch.set_facecolor("none")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(X_MIN, X_MAX)
    ax.set_ylim(Y_MIN, Y_MAX)
    ax.set_aspect("equal")
    ax.axis("off")
    return fig, ax


def build_clean_rao(rdw_all: dict[str, Any]) -> tuple[Path, Path, Path]:
    src = fitz.open(str(PDF_RAO_PATH))
    pg = src[1]
    redacts = [
        fitz.Rect(0, 0, 595, 1130.4),
        fitz.Rect(595, 0, 770, 195),
        fitz.Rect(0, 0, 1814.4, 38),
        fitz.Rect(0, 1104, 1814.4, 1130.4),
        fitz.Rect(1750, 0, 1814.4, 1130.4),
    ]
    for rr in redacts:
        pg.add_redact_annot(rr, fill=(1, 1, 1))
    pg.apply_redactions(images=fitz.PDF_REDACT_IMAGE_REMOVE)

    # Fix exacto sin estiramiento: recortar clip_req contra pg.rect y mapear al sub-rectangulo dest_rect
    clip_req = fitz.Rect(
        RAO_OX_PT + (X_MIN + RAO_DOOR_X) * PT_PER_M_100,
        RAO_OY_PT - (Y_MAX + RAO_DOOR_Y) * PT_PER_M_100,
        RAO_OX_PT + (X_MAX + RAO_DOOR_X) * PT_PER_M_100,
        RAO_OY_PT - (Y_MIN + RAO_DOOR_Y) * PT_PER_M_100,
    )
    clip_valid = clip_req & pg.rect
    dest_rect = fitz.Rect(
        clip_valid.x0 - clip_req.x0,
        clip_valid.y0 - clip_req.y0,
        clip_valid.x1 - clip_req.x0,
        clip_valid.y1 - clip_req.y0,
    )
    tmp_doc = fitz.open()
    npg = tmp_doc.new_page(width=W_PT, height=H_PT)
    npg.show_pdf_page(dest_rect, src, 1, clip=clip_valid)
    pix = npg.get_pixmap(matrix=fitz.Matrix(W_PX / W_PT, H_PX / H_PT), alpha=False)
    rao_bg = ensure_exact_px(Image.frombytes("RGB", [pix.width, pix.height], pix.samples))
    tmp_doc.close()
    src.close()

    # Componer base RAO + puertas amarillas + ventanas azules + perimetro fachada naranja
    fig, ax = make_fullbleed_fig()
    fig.patch.set_facecolor("#FFFFFF")
    ax.imshow(np.array(rao_bg), extent=[X_MIN, X_MAX, Y_MIN, Y_MAX], origin="upper", zorder=1)
    draw_rao_dw_colored(ax, rdw_all, zorder=8)
    draw_facade_orange_perimeter(ax, lw=4.0, zorder=18)

    out_pdf = OUT_DIR / "01_SOLO_PLANO_RAO_Original_1_100.pdf"
    out_png = OUT_DIR / "01_SOLO_PLANO_RAO_Original_1_100.png"
    fig.savefig(str(out_pdf), format="pdf")
    fig.savefig(str(out_png), format="png", dpi=DPI_EXACT, facecolor="#FFFFFF")
    plt.close(fig)
    ensure_exact_px(Image.open(out_png)).save(str(out_png), "PNG")

    # Version transparente (fondo blanco -> alpha 0)
    arr = np.array(Image.open(out_png).convert("RGBA"))
    is_white = (arr[:, :, 0] >= 246) & (arr[:, :, 1] >= 246) & (arr[:, :, 2] >= 246)
    arr[is_white, 3] = 0
    out_rgba = OUT_DIR / "01_SOLO_PLANO_RAO_Original_TRANSPARENTE.png"
    Image.fromarray(arr, mode="RGBA").save(str(out_rgba), "PNG")
    return out_pdf, out_png, out_rgba


def build_clean_3d_plan(cad: dict[str, Any], anchors: dict[str, Any]) -> tuple[Path, Path, Path]:
    # Opaco limpio SIN mobiliario, puertas amarillas, ventanas azules, perimetro naranja
    fig, ax = make_fullbleed_fig()
    fig.patch.set_facecolor("#FFFFFF")
    ax.add_patch(Rectangle((X_MIN, Y_MIN), W_M, H_M, facecolor="#FFFFFF", edgecolor="none", zorder=0))

    for z in anchors["zonas"]:
        x0, x1 = z["X_min"] - PB3D_DOOR_X, z["X_max"] - PB3D_DOOR_X
        y0, y1 = z["Y_min"] - PB3D_DOOR_Y, z["Y_max"] - PB3D_DOOR_Y
        nm = z["recinto"].lower()
        if any(k in nm for k in ("sinfoto", "cema", "anexo_oeste", "respaldo_nw")):
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor="#F4F5F7", edgecolor="#94A3B8",
                                   hatch="///", lw=0.5, zorder=1))
        elif any(k in nm for k in ("pasillo", "galeria", "vestibulo", "acceso", "hall_sur")):
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor="#FAFBFC", edgecolor="none", zorder=1))

    draw_3d_walls_and_dw(
        ax, cad, dx=-PB3D_DOOR_X, dy=-PB3D_DOOR_Y,
        wall_fill="#E2E8F0", wall_edge="#0F172A",
        alpha_wall=1.0, lw_wall=1.0, show_skylight=True, zorder_base=3
    )
    draw_facade_orange_perimeter(ax, lw=4.0, zorder=18)

    labels_3d = [
        (7.85, 2.00, "1. RECEPCIÓN", 6.8), (13.62, 2.02, "2. JEFATURA", 5.6),
        (13.15, 5.75, "3. SECRETARÍA", 5.6), (16.30, 3.00, "4. CAB.", 5.0),
        (20.45, 3.00, "5. AULA AVIÓN", 6.4), (26.32, 3.00, "6. AULA MIKE", 6.4),
        (2.25, 10.80, "7. AULA ALFA", 6.0), (1.75, 22.10, "8. CAFETÍN", 5.6),
        (5.75, 22.10, "9. LIC. INAC", 5.6), (11.50, 11.65, "10. BRAVO", 6.2),
        (18.15, 10.80, "11. HALL SUR", 6.0), (26.20, 7.50, "12. DELTA PB", 6.0),
        (25.20, 11.20, "13. BAÑOS D/C", 6.0), (27.67, 13.90, "SERV.", 4.6),
        (12.70, 19.80, "15. COORDINACIÓN", 6.8), (21.30, 23.60, "16. KILO / SEC. MEDIA", 6.4),
        (27.10, 18.70, "17. ECO / JUL.", 5.4), (27.20, 25.00, "18. GALERÍA", 5.4),
        (25.02, 31.00, "19. BAÑO NORTE", 6.4), (17.07, 15.10, "SEGUNDO PASILLO PRINCIPAL", 5.8),
        (2.25, 6.05, "CEMA (s/foto)", 5.2), (8.70, 26.05, "Área Técnica NW (s/foto)", 5.8),
    ]
    for cx, cy, txt, fs in labels_3d:
        ax.text(cx - PB3D_DOOR_X, cy - (PB3D_DOOR_Y - 0.40), txt, fontsize=fs, fontweight="bold", color="#0B2847", ha="center", va="center", zorder=14,
                bbox=dict(boxstyle="round,pad=0.06", fc="#FFFFFF", alpha=0.72, ec="none"))

    out_pdf = OUT_DIR / "02_SOLO_PLANO_PB_Nueva_3D_1_100.pdf"
    out_png = OUT_DIR / "02_SOLO_PLANO_PB_Nueva_3D_1_100.png"
    fig.savefig(str(out_pdf), format="pdf")
    fig.savefig(str(out_png), format="png", dpi=DPI_EXACT, facecolor="#FFFFFF")
    plt.close(fig)
    ensure_exact_px(Image.open(out_png)).save(str(out_png), "PNG")

    # Capa transparente roja (muros 3D rojos + puertas amarillas + ventanas azules + perimetro naranja)
    fig, ax = make_fullbleed_fig()
    draw_3d_walls_and_dw(
        ax, cad, dx=-PB3D_DOOR_X, dy=-PB3D_DOOR_Y,
        wall_fill="#DC2626", wall_edge="#991B1B",
        alpha_wall=0.45, lw_wall=1.1, show_skylight=True, zorder_base=3
    )
    draw_facade_orange_perimeter(ax, lw=4.0, zorder=18)
    out_red = OUT_DIR / "02_SOLO_PLANO_PB_Nueva_3D_ROJO_TRANSPARENTE.png"
    fig.savefig(str(out_red), format="png", dpi=DPI_EXACT, transparent=True)
    plt.close(fig)
    ensure_exact_px(Image.open(out_red)).save(str(out_red), "PNG")
    return out_pdf, out_png, out_red


def build_clean_hybrid_step1(rw_shifted: dict[str, Any], rdw_west: dict[str, Any], cad_east: dict[str, Any], anchors: dict[str, Any]) -> tuple[Path, Path, Path]:
    fig, ax = make_fullbleed_fig()
    fig.patch.set_facecolor("#FFFFFF")
    ax.add_patch(Rectangle((X_MIN, Y_MIN), W_M, H_M, facecolor="#FFFFFF", edgecolor="none", zorder=0))

    # Fondos de los recintos Oeste RAO trasladados al Origen Puerta Principal
    for rx, ry, rw_m, rh_m, fc, ec, ht in [
        (0.0, 0.0, 8.0, 4.5, "#FFFFFF", "none", None),
        (3.5, 4.5, 4.5, 19.0, "#F8FAFC", "none", None),
        (0.0, 19.0, 3.5, 1.5, "#F8FAFC", "none", None),
        (0.0, 11.5, 3.5, 7.5, "#FFFFFF", "none", None),
        (0.0, 20.5, 2.5, 4.0, "#FFFFFF", "none", None),
        (0.0, 4.5, 3.5, 7.0, "#F1F5F9", "#64748B", "///"),
        (3.5, 23.5, 4.5, 3.5, "#F1F5F9", "#64748B", "///"),
    ]:
        ax.add_patch(
            Rectangle(
                (rx - RAO_DOOR_X, ry - RAO_DOOR_Y), rw_m, rh_m,
                facecolor=fc, edgecolor=ec, hatch=ht, lw=0.7 if ht else 0.0, zorder=2 if ht else 1,
            )
        )

    for z in anchors["zonas"]:
        x0, x1 = max(X_SPLIT_3D_RAW, z["X_min"]), z["X_max"]
        if x1 <= X_SPLIT_3D_RAW + 0.02:
            continue
        x0d, x1d = x0 - PB3D_DOOR_X, x1 - PB3D_DOOR_X
        y0d, y1d = z["Y_min"] - PB3D_DOOR_Y, z["Y_max"] - PB3D_DOOR_Y
        nm = z["recinto"].lower()
        fc = "#F4F5F7" if ("sinfoto" in nm or "respaldo" in nm) else ("#FAFBFC" if any(k in nm for k in ("pasillo", "galeria", "hall", "vestibulo")) else "#FFFFFF")
        hatch = "///" if ("sinfoto" in nm or "respaldo" in nm) else None
        ax.add_patch(Rectangle((x0d, y0d), x1d - x0d, y1d - y0d, facecolor=fc, edgecolor="#CBD5E1" if hatch else "none", hatch=hatch, lw=0.4, zorder=1))

    rec.draw_rao_west(ax, rw_shifted, fill_wall="#CBD5E1", edge_wall="#065F46", win_col=COL_WIN_EDGE, door_col=COL_DOOR_EDGE, lw_wall=1.1, show_floors=False, zorder_base=3)
    draw_rao_dw_colored(ax, rdw_west, zorder=12)
    draw_3d_walls_and_dw(ax, cad_east, dx=-PB3D_DOOR_X, dy=-PB3D_DOOR_Y, wall_fill="#E2E8F0", wall_edge="#334155", alpha_wall=0.95, lw_wall=0.95, zorder_base=3)
    ax.axvline(X_SPLIT_DOOR, color="#059669", lw=1.3, ls="--", alpha=0.75, zorder=16)
    draw_facade_orange_perimeter(ax, lw=4.0, zorder=18)

    out_pdf = OUT_DIR / "03_SOLO_PLANO_Hibrido_Paso1_Oeste_1_100.pdf"
    out_png = OUT_DIR / "03_SOLO_PLANO_Hibrido_Paso1_Oeste_1_100.png"
    fig.savefig(str(out_pdf), format="pdf")
    fig.savefig(str(out_png), format="png", dpi=DPI_EXACT, facecolor="#FFFFFF")
    plt.close(fig)
    ensure_exact_px(Image.open(out_png)).save(str(out_png), "PNG")

    # Capa transparente Paso 1 (Oeste verde + Este rojo + puertas amarillas + ventanas azules + perimetro naranja)
    fig, ax = make_fullbleed_fig()
    rec.draw_rao_west(ax, rw_shifted, fill_wall="#10B981", edge_wall="#065F46", win_col=COL_WIN_EDGE, door_col=COL_DOOR_EDGE, alpha_wall=0.58, lw_wall=1.45, show_floors=False, zorder_base=3)
    draw_rao_dw_colored(ax, rdw_west, zorder=12)
    draw_3d_walls_and_dw(ax, cad_east, dx=-PB3D_DOOR_X, dy=-PB3D_DOOR_Y, wall_fill="#DC2626", wall_edge="#991B1B", alpha_wall=0.45, lw_wall=1.05, zorder_base=3)
    ax.axvline(X_SPLIT_DOOR, color="#059669", lw=2.0, ls="--", alpha=0.9, zorder=16)
    draw_facade_orange_perimeter(ax, lw=4.0, zorder=18)
    out_layer = OUT_DIR / "_tmp_paso1_layer_rgba.png"
    fig.savefig(str(out_layer), format="png", dpi=DPI_EXACT, transparent=True)
    plt.close(fig)
    return out_pdf, out_png, out_layer


def extend_escena_east_corridors(cad_esc: dict[str, Any], dx_ext: float = ESC_EAST_EXT_M) -> dict[str, Any]:
    """Extiende en memoria el bloque Este del plano morado +dx_ext (sin tocar el .blend ni el JSON fuente).

    Alarga Pasillo Central, Hall Central y el Mini-pasillo (1.00 m -> 2.00 m) manteniendo sellados
    Mesh_803 (Aula Mike Norte -> Bano Norte) y Mesh_650 (Aula Juliett Norte -> Banos Sur).
    """
    out = copy.deepcopy(cad_esc)
    shift_walls = {
        # Banos Damas/Caballeros
        "Mesh_674", "Mesh_677", "Mesh_680", "Mesh_683", "Mesh_685", "Mesh_688", "Mesh_691",
        "Mesh_4360", "Mesh_4361", "Mesh_4371", "Mesh_4372", "Mesh_4382", "Mesh_4383",
        "Bano_Hombre_Muro_Cub_1", "Bano_Hombre_Muro_Cub_2", "Bano_Hombre_Muro_Cub_3",
        # Cuarto de Servicio
        "Mesh_709", "Mesh_711", "Mesh_717", "Mesh_752",
        # Aula Lima + Aula Kilo + Aula Mike
        "Mesh_727", "Mesh_729", "Mesh_735", "Mesh_754", "Mesh_757", "Mesh_759", "Mesh_762",
        "Mesh_775", "Mesh_778", "Mesh_806",
    }
    stretch_x1_walls = {"Mesh_803"}  # Aula Mike Norte: mantiene x0 en Mesh_830, extiende x1
    trim_x0_walls = {"Mesh_650"}     # Aula Juliett Norte: recorta x0 flush con Mesh_674, mantiene x1
    shift_windows = {"Mesh_745"}     # Ventana Aula Kilo hacia Pasillo Central
    shift_door_bands = {
        "Mesh_4362", "Mesh_4373", "Mesh_4384", "Mesh_4412", "Mesh_4423", "Mesh_4434",
        "Mesh_687", "Mesh_690", "Mesh_716", "Mesh_731", "Mesh_764", "Mesh_777",
    }
    shift_door_leaves = {
        "Puerta_w_ban_n_0", "Puerta_w_ban_n_1", "Puerta_w_kilo_s_0",
        "Puerta_w_lima_e_km_0", "Puerta_w_lima_s_0", "Puerta_w_serv_w_0",
    }
    shift_floors = {"Mesh_18", "Mesh_20", "Mesh_21", "Mesh_24", "Mesh_25"}
    stretch_x1_floors = {"Mesh_15", "Mesh_16", "Mesh_17", "Mesh_22", "Mesh_23", "Mesh_38", "Mesh_48"}

    found: set[str] = set()
    for w in out.get("walls_rect", []):
        nm = w["name"]
        if nm in shift_walls:
            w["bbox"][0] += dx_ext
            w["bbox"][2] += dx_ext
            found.add(nm)
        elif nm in stretch_x1_walls:
            w["bbox"][2] += dx_ext
            found.add(nm)
        elif nm in trim_x0_walls:
            w["bbox"][0] += dx_ext
            found.add(nm)

    for win in out.get("windows", []):
        nm = win["name"]
        if nm in shift_windows:
            win["bbox"][0] += dx_ext
            win["bbox"][2] += dx_ext
            found.add(nm)

    for db in out.get("doors_bands", []):
        nm = db["name"]
        if nm in shift_door_bands:
            db["bbox"][0] += dx_ext
            db["bbox"][2] += dx_ext
            found.add(nm)

    for dl in out.get("doors_leaves", []):
        nm = dl["name"]
        if nm in shift_door_leaves:
            dl["segs"] = [[[p0[0] + dx_ext, p0[1]], [p1[0] + dx_ext, p1[1]]] for p0, p1 in dl.get("segs", [])]
            found.add(nm)

    for fl in out.get("floors", []):
        nm = fl["name"]
        if nm in shift_floors:
            fl["bbox"][0] += dx_ext
            fl["bbox"][2] += dx_ext
            found.add(nm)
        elif nm in stretch_x1_floors:
            fl["bbox"][2] += dx_ext
            found.add(nm)

    expected = (
        shift_walls | stretch_x1_walls | trim_x0_walls | shift_windows
        | shift_door_bands | shift_door_leaves | shift_floors | stretch_x1_floors
    )
    missing = expected - found
    assert not missing, f"Meshes faltantes al extender plano morado: {sorted(missing)}"

    # Aserciones de contencion 100% dentro del perimetro naranja modificado (X_door, Y_door)
    for w in out.get("walls_rect", []):
        x0, y0, x1, y1 = w["bbox"]
        xd0, xd1 = x0 - ESC_DOOR_X, x1 - ESC_DOOR_X
        yd0, yd1 = y0 - ESC_DOOR_Y, y1 - ESC_DOOR_Y
        nm = w["name"]
        assert xd1 <= 25.34 + 1e-3, f"Muro {nm} excede Este Juliett (+25.34): {xd1:.3f}"
        assert yd1 <= 37.08 + 1e-3, f"Muro {nm} excede Norte Auditorio (+37.08): {yd1:.3f}"
        if yd1 <= 6.05 and yd0 < 6.00:
            assert xd1 <= 21.55 + 1e-3, f"Muro {nm} excede Este November (+21.55): {xd1:.3f}"
        if yd0 >= 10.05 and yd1 <= 18.92:
            assert xd1 <= 22.30 + 1e-3, f"Muro {nm} excede Este medio (+22.30): {xd1:.3f}"
        if yd1 > 35.34:
            assert xd1 <= 12.05 + 1e-3, f"Muro {nm} excede corte Auditorio NE (+12.05): {xd1:.3f}"
        if xd0 > 12.05:
            assert yd1 <= 35.34 + 1e-3, f"Muro {nm} excede borde Norte Bano Norte (+35.34): {yd1:.3f}"

    print(f"OK EXTEND MORADO +{dx_ext:.2f}m: {len(found)} elementos actualizados y 100% contenidos dentro del perimetro naranja")
    return out


def adapt_auditorio_and_bano_norte(cad_esc: dict[str, Any]) -> dict[str, Any]:
    """Adapta en memoria Auditorio y Bano Norte segun trazos rojos (media_1798261038616_9cbc2102.jpg).

    - Auditorio: techo/muro Norte bajado de Y_door=+37.08 a +34.75 m, tope Este flush en +10.27 m.
    - Bano Norte: ensanchado simetricamente 3.50 m -> 6.50 m (X_door=[+10.34, +16.84]),
      alineado con Coordinacion/INAC (+10.34) y Aula Lima/Mike (+16.84), Norte en Y_door=[+35.16, +35.30].
    - Puerta Este de INAC reubicada -1.08 m hacia el Sur (Y=[27.00, 27.84]) para evitar choque con Bano Norte.
    """
    out = copy.deepcopy(cad_esc)
    ox = ESC_DOOR_X

    remove_walls = {"Mesh_855", "Mesh_881", "Mesh_801"}
    remove_floors = {"Mesh_30"}

    wc_walls = {
        "Mesh_943", "Mesh_946", "Mesh_949", "Mesh_952", "Mesh_924",
        "Mesh_927", "Mesh_941", "Mesh_939", "Mesh_937", "Mesh_922",
    }
    sh_walls = {"Mesh_887", "Mesh_890", "Mesh_893", "Mesh_896", "Mesh_883", "Mesh_885"}
    wc_doors = {"Puerta_w_bd_wc_front_0", "Puerta_w_bd_wc_front_1", "Puerta_w_bd_wc_front_2", "Puerta_w_bd_camb_e_0"}
    sh_doors = {"Puerta_w_bd_sh_front_0", "Puerta_w_bd_sh_front_1", "Puerta_w_bd_sh_front_2"}
    stage_steps = {"Mesh_5638", "Mesh_5640", "Mesh_5642", "Mesh_5644"}

    found_walls: set[str] = set()
    found_other: set[str] = set()

    new_walls: list[dict[str, Any]] = []
    for w in out.get("walls_rect", []):
        nm = w["name"]
        if nm in remove_walls:
            found_walls.add(nm)
            continue
        bb = w["bbox"]
        if nm == "Mesh_849":
            bb[3] = 34.82
            found_walls.add(nm)
        elif nm == "Mesh_852":
            w["bbox"] = [-8.23 + ox, 34.68, 10.27 + ox, 34.82]
            found_walls.add(nm)
        elif nm == "Mesh_788":
            bb[3] = 27.00
            found_walls.add(nm)
        elif nm == "Mesh_809":
            bb[0] -= 1.50
            bb[2] -= 1.50
            bb[3] = 35.30
            found_walls.add(nm)
        elif nm == "Mesh_833":
            bb[0] += 1.50
            bb[2] += 1.50
            bb[3] = 35.30
            found_walls.add(nm)
        elif nm == "Mesh_830":
            bb[0] += 1.50
            bb[2] += 1.50
            found_walls.add(nm)
        elif nm == "Mesh_803":
            bb[0] = 16.91 + ox
            found_walls.add(nm)
        elif nm == "Mesh_836":
            bb[0] = 10.41 + ox
            found_walls.add(nm)
        elif nm == "Mesh_839":
            bb[2] = 16.77 + ox
            found_walls.add(nm)
        elif nm == "Mesh_812":
            w["bbox"] = [10.41 + ox, 35.16, 10.90 + ox, 35.30]
            found_walls.add(nm)
        elif nm == "Mesh_814":
            w["bbox"] = [10.90 + ox, 35.16, 16.30 + ox, 35.30]
            found_walls.add(nm)
        elif nm == "Mesh_817":
            w["bbox"] = [16.30 + ox, 35.16, 16.77 + ox, 35.30]
            found_walls.add(nm)
        elif nm in wc_walls:
            bb[0] -= 1.50
            bb[2] -= 1.50
            found_walls.add(nm)
        elif nm in sh_walls:
            bb[0] -= 1.50
            bb[2] -= 1.50
            bb[1] += 0.24
            bb[3] += 0.24
            found_walls.add(nm)
        new_walls.append(w)

    new_walls.append({"name": "Mesh_788_top", "kind": "wall", "bbox": [10.27 + ox, 27.84, 10.41 + ox, 28.07]})
    new_walls.append({"name": "Mesh_885_close", "kind": "wall", "bbox": [13.77 + ox, 34.07, 13.85 + ox, 35.16]})
    out["walls_rect"] = new_walls

    for win in out.get("windows", []):
        if win["name"] == "Mesh_829":
            win["bbox"] = [10.90 + ox, 35.22, 16.30 + ox, 35.24]
            found_other.add("Mesh_829")

    for db in out.get("doors_bands", []):
        nm = db["name"]
        bb = db["bbox"]
        if nm == "Mesh_790":
            bb[1] = 27.00
            bb[3] = 27.84
            found_other.add(nm)
        elif nm in wc_doors:
            bb[0] -= 1.50
            bb[2] -= 1.50
            found_other.add(f"band:{nm}")
        elif nm in sh_doors:
            bb[0] -= 1.50
            bb[2] -= 1.50
            bb[1] += 0.24
            bb[3] += 0.24
            found_other.add(f"band:{nm}")

    for dl in out.get("doors_leaves", []):
        nm = dl["name"]
        if nm == "Puerta_w_corr_w_0":
            dl["segs"] = [[[p0[0], p0[1] - 1.08], [p1[0], p1[1] - 1.08]] for p0, p1 in dl.get("segs", [])]
            found_other.add(nm)
        elif nm in wc_doors:
            dl["segs"] = [[[p0[0] - 1.50, p0[1]], [p1[0] - 1.50, p1[1]]] for p0, p1 in dl.get("segs", [])]
            found_other.add(f"leaf:{nm}")
        elif nm in sh_doors:
            dl["segs"] = [[[p0[0] - 1.50, p0[1] + 0.24], [p1[0] - 1.50, p1[1] + 0.24]] for p0, p1 in dl.get("segs", [])]
            found_other.add(f"leaf:{nm}")

    new_floors: list[dict[str, Any]] = []
    for fl in out.get("floors", []):
        nm = fl["name"]
        if nm in remove_floors:
            found_other.add(nm)
            continue
        if nm == "Mesh_31":
            fl["bbox"][2] = 10.34 + ox
            fl["bbox"][3] = 34.75
            found_other.add(nm)
        elif nm == "Mesh_26":
            fl["bbox"] = [10.34 + ox, 28.00, 16.84 + ox, 35.23]
            found_other.add(nm)
        elif nm == "Mesh_27":
            fl["bbox"] = [10.34 + ox, 26.50, 16.84 + ox, 28.00]
            found_other.add(nm)
        new_floors.append(fl)
    out["floors"] = new_floors

    for st in out.get("stairs", []):
        nm = st["name"]
        if nm == "Mesh_5636":
            st["bbox"][0] -= 1.50
            st["bbox"][2] -= 1.50
            st["bbox"][3] = 34.68
            found_other.add(nm)
        elif nm in stage_steps:
            st["bbox"][0] -= 1.50
            st["bbox"][2] -= 1.50
            found_other.add(nm)

    expected_walls = (
        remove_walls | wc_walls | sh_walls | {
            "Mesh_849", "Mesh_852", "Mesh_788", "Mesh_809", "Mesh_833",
            "Mesh_830", "Mesh_803", "Mesh_836", "Mesh_839", "Mesh_812", "Mesh_814", "Mesh_817",
        }
    )
    expected_other = (
        remove_floors | stage_steps | {"Mesh_829", "Mesh_790", "Puerta_w_corr_w_0", "Mesh_31", "Mesh_26", "Mesh_27", "Mesh_5636"}
        | {f"band:{n}" for n in (wc_doors | sh_doors)}
        | {f"leaf:{n}" for n in (wc_doors | sh_doors)}
    )
    missing_w = expected_walls - found_walls
    missing_o = expected_other - found_other
    assert not missing_w, f"Muros faltantes en Aud/BN: {sorted(missing_w)}"
    assert not missing_o, f"Elementos faltantes en Aud/BN: {sorted(missing_o)}"

    # Asercion global: 100% de los muros <= Y_door=+35.34 y <= X_door=+25.34
    max_y = max(w["bbox"][3] - ESC_DOOR_Y for w in out["walls_rect"])
    max_x = max(w["bbox"][2] - ESC_DOOR_X for w in out["walls_rect"])
    assert max_y <= 35.34 + 1e-3, f"Muro excede Norte calibrado (+35.34): {max_y:.3f}"
    assert max_x <= 25.34 + 1e-3, f"Muro excede Este Juliett (+25.34): {max_x:.3f}"
    bn_w = [w for w in out["walls_rect"] if w["name"] == "Mesh_809"][0]["bbox"]
    bn_e = [w for w in out["walls_rect"] if w["name"] == "Mesh_833"][0]["bbox"]
    assert abs((bn_w[0] + bn_w[2]) / 2.0 - ox - 10.34) < 0.02
    assert abs((bn_e[0] + bn_e[2]) / 2.0 - ox - 16.84) < 0.02
    assert abs(bn_w[3] - 35.30) < 0.01 and abs(bn_e[3] - 35.30) < 0.01

    print(
        f"OK ADAPT AUD/BN: {len(found_walls)} muros + {len(found_other)} otros actualizados | "
        f"max_Y_door={max_y:+.2f}m (<=+35.34) | max_X_door={max_x:+.2f}m (<=+25.34)"
    )
    return out


def draw_escena_pb_walls_and_dw(
    ax,
    cad_esc: dict[str, Any],
    dx: float = -ESC_DOOR_X,
    dy: float = -ESC_DOOR_Y,
    wall_fill: str = "#E2E8F0",
    wall_edge: str = "#0F172A",
    alpha_wall: float = 1.0,
    lw_wall: float = 1.0,
    show_floors: bool = True,
    door_color: str = COL_DOOR_FILL,
    door_edge: str = COL_DOOR_EDGE,
    win_color: str = COL_WIN_FILL,
    win_edge: str = COL_WIN_EDGE,
    zorder_base: int = 3,
) -> None:
    """Dibuja escena_ala_este_planta_baja.blend alineada al Origen=Puerta Principal — CERO mobiliario."""
    # Fondos suaves de piso (solo en la lamina opaca)
    if show_floors:
        for fl in cad_esc.get("floors", []):
            x0, y0, x1, y1 = fl["bbox"]
            ax.add_patch(
                Rectangle(
                    (x0 + dx, y0 + dy), x1 - x0, y1 - y0,
                    facecolor="#F8FAFC", edgecolor="#CBD5E1", lw=0.35, zorder=1
                )
            )

    # Escaleras / estrado del auditorio (lineas arquitectonicas tenues)
    for st in cad_esc.get("stairs", []):
        x0, y0, x1, y1 = st["bbox"]
        ax.add_patch(
            Rectangle(
                (x0 + dx, y0 + dy), x1 - x0, y1 - y0,
                facecolor="#F1F5F9" if show_floors else "none",
                edgecolor="#64748B", lw=0.65,
                alpha=0.80 if show_floors else 0.55,
                linestyle="--" if st.get("kind") == "stage" else "-",
                zorder=zorder_base,
            )
        )

    # Muros rectangulares, tabiques y columnas
    for w in cad_esc.get("walls_rect", []):
        x0, y0, x1, y1 = w["bbox"]
        kind = w.get("kind", "wall")
        if kind == "col_round":
            cx, cy = (x0 + x1) / 2.0 + dx, (y0 + y1) / 2.0 + dy
            r = max(x1 - x0, y1 - y0) / 2.0
            ax.add_patch(
                Circle(
                    (cx, cy), r,
                    facecolor=wall_fill, edgecolor=wall_edge,
                    lw=lw_wall, alpha=min(1.0, alpha_wall + 0.25),
                    zorder=zorder_base + 3,
                )
            )
        elif kind == "partition":
            ax.add_patch(
                Rectangle(
                    (x0 + dx, y0 + dy), max(0.04, x1 - x0), max(0.04, y1 - y0),
                    facecolor=wall_fill, edgecolor=wall_edge,
                    lw=max(0.6, lw_wall * 0.72), alpha=max(0.35, alpha_wall * 0.85),
                    zorder=zorder_base + 2,
                )
            )
        else:
            ax.add_patch(
                Rectangle(
                    (x0 + dx, y0 + dy), max(0.04, x1 - x0), max(0.04, y1 - y0),
                    facecolor=wall_fill, edgecolor=wall_edge,
                    lw=lw_wall, alpha=alpha_wall,
                    zorder=zorder_base + 2,
                )
            )

    # Muro curvo de Bano Direccion
    for ws in cad_esc.get("walls_segs", []):
        lw_s = lw_wall + 0.55
        for p0, p1 in ws["segs"]:
            ax.plot(
                [p0[0] + dx, p1[0] + dx], [p0[1] + dy, p1[1] + dy],
                color=wall_edge, lw=lw_s,
                alpha=min(1.0, alpha_wall + 0.35),
                zorder=zorder_base + 3,
            )

    # Ventanas (AZUL) — incluyendo 10 ventanillas ovaladas en Y=6.50 y pasaplatos Cafeteria (Mesh_257)
    win_items = list(cad_esc.get("windows", []))
    for db in cad_esc.get("doors_bands", []):
        if db.get("name") == "Mesh_257":
            win_items.append({"name": "Mesh_257", "kind": "pasaplatos", "bbox": db["bbox"]})
    for win in win_items:
        x0, y0, x1, y1 = win["bbox"]
        cx, cy = (x0 + x1) / 2.0 + dx, (y0 + y1) / 2.0 + dy
        w_b, h_b = max(0.04, x1 - x0), max(0.04, y1 - y0)
        if w_b < 0.20 and h_b >= w_b:
            w_b = 0.20
        elif h_b < 0.20 and w_b > h_b:
            h_b = 0.20
        ax.add_patch(
            Rectangle(
                (cx - w_b / 2.0, cy - h_b / 2.0), w_b, h_b,
                facecolor=win_color, edgecolor=win_edge,
                lw=0.95, alpha=0.95, zorder=zorder_base + 7,
            )
        )

    # Bandas de vanos de puerta (AMARILLO)
    for db in cad_esc.get("doors_bands", []):
        if db.get("name") == "Mesh_257":
            continue
        x0, y0, x1, y1 = db["bbox"]
        kind = db.get("kind", "")
        dx_b, dy_b = x1 - x0, y1 - y0
        # Si una hoja sin dintel esta abierta en angulo, dejar que doors_leaves trace la hoja inclinada
        if kind == "leaf_no_lintel" and min(dx_b, dy_b) > 0.14:
            continue
        cx, cy = (x0 + x1) / 2.0 + dx, (y0 + y1) / 2.0 + dy
        w_b, h_b = max(0.04, dx_b), max(0.04, dy_b)
        if w_b < 0.20 and h_b >= w_b:
            w_b = 0.20
        elif h_b < 0.20 and w_b > h_b:
            h_b = 0.20
        ax.add_patch(
            Rectangle(
                (cx - w_b / 2.0, cy - h_b / 2.0), w_b, h_b,
                facecolor=door_color, edgecolor=door_edge,
                lw=0.90, alpha=0.92, zorder=zorder_base + 6,
            )
        )

    # Hojas de puerta bisectadas en XY (AMARILLO con borde ambar, sobre banda amarilla de fachada)
    for dl in cad_esc.get("doors_leaves", []):
        for p0, p1 in dl.get("segs", []):
            ax.plot(
                [p0[0] + dx, p1[0] + dx], [p0[1] + dy, p1[1] + dy],
                color=door_edge, lw=2.8, solid_capstyle="round", zorder=22,
            )
            ax.plot(
                [p0[0] + dx, p1[0] + dx], [p0[1] + dy, p1[1] + dy],
                color=door_color, lw=1.4, solid_capstyle="round", zorder=23,
            )


def build_clean_escena_pb(cad_esc: dict[str, Any]) -> tuple[Path, Path, Path]:
    # 1. Version opaca limpia 1:100 (sin leyenda, sin mobiliario, puertas amarillas, ventanas azules, fachada naranja)
    fig, ax = make_fullbleed_fig()
    fig.patch.set_facecolor("#FFFFFF")
    ax.add_patch(Rectangle((X_MIN, Y_MIN), W_M, H_M, facecolor="#FFFFFF", edgecolor="none", zorder=0))

    draw_escena_pb_walls_and_dw(
        ax, cad_esc, dx=-ESC_DOOR_X, dy=-ESC_DOOR_Y,
        wall_fill="#E2E8F0", wall_edge="#0F172A",
        alpha_wall=1.0, lw_wall=1.0, show_floors=True, zorder_base=3,
    )
    draw_facade_orange_perimeter(ax, lw=4.0, zorder=18)

    labels_esc = [
        (5.80, 2.25, "1. RECEPCIÓN", 6.2),
        (1.75, 8.00, "CMA", 6.0),
        (1.75, 15.25, "2. FOXTROT", 6.0),
        (-2.00, 22.50, "3.\nCAFETERÍA", 4.5),
        (-0.38, 26.75, "BAÑO\nNW", 4.5),
        (6.25, 31.85, "AUDITORIO", 7.2),
        (9.50, 26.25, "INAC", 6.4),
        (5.75, 12.50, "VESTÍBULO", 5.8),
        (12.90, 20.50, "COORDINACIÓN", 5.6),
        (10.35, 3.50, "DIRECCIÓN", 5.2),
        (9.50, 8.80, "SEC.", 5.0),
        (11.10, 7.95, "BAÑO\nDIR.", 4.3),
        (11.75, 12.75, "AULA GOLF", 5.8),
        (13.00, 3.25, "INDIA", 5.1),
        (17.00, 3.25, "AULA HOTEL\n(AVIÓN)", 5.8),
        (23.50, 3.25, "NOVEMBER", 5.8),
        (24.50, 8.25, "AULA JULIET", 5.6),
        (21.47 + ESC_EAST_EXT_M, 12.25, "BAÑO\nDAMAS", 4.2),
        (23.78 + ESC_EAST_EXT_M, 12.25, "BAÑO\nCAB.", 4.2),
        (25.25 + ESC_EAST_EXT_M, 15.60, "SERV.", 4.8),
        (18.75 + ESC_EAST_EXT_M, 21.50, "AULA LIMA", 6.0),
        (23.50 + ESC_EAST_EXT_M, 19.00, "AULA KILO", 5.6),
        (23.50 + ESC_EAST_EXT_M, 23.50, "AULA MIKE", 5.8),
        (18.75, 31.60, "BAÑO\nNORTE", 5.2),
        (17.00, 16.00, "PASILLO CENTRAL", 5.8),
    ]
    for cx, cy, txt, fs in labels_esc:
        ax.text(
            cx - ESC_DOOR_X, cy - ESC_DOOR_Y, txt,
            fontsize=fs, fontweight="bold", color="#0B2847",
            ha="center", va="center", zorder=14,
            bbox=dict(boxstyle="round,pad=0.06", fc="#FFFFFF", alpha=0.72, ec="none"),
        )

    out_pdf = OUT_DIR / "06_SOLO_PLANO_Escena_Ala_Este_PB_1_100.pdf"
    out_png = OUT_DIR / "06_SOLO_PLANO_Escena_Ala_Este_PB_1_100.png"
    fig.savefig(str(out_pdf), format="pdf")
    fig.savefig(str(out_png), format="png", dpi=DPI_EXACT, facecolor="#FFFFFF")
    plt.close(fig)
    ensure_exact_px(Image.open(out_png)).save(str(out_png), "PNG")

    # 2. Capa transparente morada (muros morados + puertas amarillas + ventanas azules + fachada naranja)
    fig, ax = make_fullbleed_fig()
    draw_escena_pb_walls_and_dw(
        ax, cad_esc, dx=-ESC_DOOR_X, dy=-ESC_DOOR_Y,
        wall_fill="#7C3AED", wall_edge="#4C1D95",
        alpha_wall=0.45, lw_wall=1.1, show_floors=False, zorder_base=3,
    )
    draw_facade_orange_perimeter(ax, lw=4.0, zorder=18)
    out_purple = OUT_DIR / "06_SOLO_PLANO_Escena_Ala_Este_PB_MORADO_TRANSPARENTE.png"
    fig.savefig(str(out_purple), format="png", dpi=DPI_EXACT, transparent=True)
    plt.close(fig)
    ensure_exact_px(Image.open(out_purple)).save(str(out_purple), "PNG")
    return out_pdf, out_png, out_purple


def build_clean_facade_only() -> tuple[Path, Path]:
    """Lamina 00: SOLO perimetro real 36 vertices + Torre + puertas/ventanas PB de fachada."""
    fig, ax = make_fullbleed_fig()
    fig.patch.set_facecolor("#FFFFFF")
    ax.add_patch(Rectangle((X_MIN, Y_MIN), W_M, H_M, facecolor="#FFFFFF", edgecolor="none", zorder=0))
    draw_facade_orange_perimeter(ax, lw=4.0, zorder=18)

    out_pdf = OUT_DIR / "00_SOLO_PERIMETRO_REAL_FACHADA_PB_1_100.pdf"
    out_png = OUT_DIR / "00_SOLO_PERIMETRO_REAL_FACHADA_PB_1_100.png"
    fig.savefig(str(out_pdf), format="pdf")
    fig.savefig(str(out_png), format="png", dpi=DPI_EXACT, facecolor="#FFFFFF")
    plt.close(fig)
    ensure_exact_px(Image.open(out_png)).save(str(out_png), "PNG")
    return out_pdf, out_png


def build_satellite_overlay(layer_esc: Image.Image) -> Path:
    """Lamina 09: Google Satellite z=20 (4096x4096) re-muestreado exacto al lienzo 5250x3750 + layer_esc."""
    ortho = Image.open(str(ORTHO_Z20_PATH)).convert("RGB")
    ow, oh = ortho.size
    assert (ow, oh) == (4096, 4096), f"Ortofoto inesperada: {ortho.size}"
    scale_x = (1.0 / PX_PER_M) * (ow / 360.0)
    scale_y = (1.0 / PX_PER_M) * (oh / 360.0)
    c_off = ((X_MIN + PB3D_DOOR_X + SAT_X_OFFSET_M + 180.0) / 360.0) * ow
    f_off = ((110.0 - (Y_MAX + PB3D_DOOR_Y + SAT_Y_OFFSET_M)) / 360.0) * oh
    sat_crop = ortho.transform(
        (W_PX, H_PX),
        Image.Transform.AFFINE,
        (scale_x, 0.0, c_off, 0.0, scale_y, f_off),
        resample=Image.Resampling.BICUBIC,
    ).convert("RGBA")
    comp = Image.alpha_composite(sat_crop, layer_esc)
    out_09 = OUT_DIR / "09_SUPERPOSICION_SATELITE_GOOGLE_Z20_PERIMETRO_REAL_1_100.png"
    ov_09 = add_subtle_grid_and_footer(
        comp,
        "1:1 SATÉLITE GOOGLE z=20 (Calib. ΔY=-1.72m · Origen (0,0) = Puerta Principal) — Naranja = Perímetro Real Modificado | Morado = escena_15/12 (+1.0m + Aud/BN) | Amarillo = Puertas | Azul = Ventanas",
        dark_bg=True,
    )
    ov_09.save(str(out_09), "PNG")
    return out_09


def add_subtle_grid_and_footer(base_rgba: Image.Image, footer_text: str, dark_bg: bool = False) -> Image.Image:
    canvas = Image.new("RGBA", (W_PX, H_PX + FOOTER_H), (255, 255, 255, 255))
    canvas.paste(base_rgba, (0, 0))
    draw = ImageDraw.Draw(canvas, "RGBA")
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 36)
        font_sm = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf" if dark_bg else "C:/Windows/Fonts/arial.ttf", 26)
        font_org = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 26)
    except Exception:
        font = ImageFont.load_default()
        font_sm = font
        font_org = font

    col_grid = (255, 255, 255, 70) if dark_bg else (71, 85, 105, 52)
    col_zero = (250, 204, 21, 185) if dark_bg else (11, 40, 71, 135)
    col_txt_g = (248, 250, 252, 240) if dark_bg else (51, 65, 85, 205)
    col_txt_0 = (250, 204, 21, 255) if dark_bg else (11, 40, 71, 235)
    pill_bg = (11, 40, 71, 215) if dark_bg else (255, 255, 255, 225)
    pill_fg = (250, 204, 21, 255) if dark_bg else (11, 40, 71, 255)

    tick_pill_bg = (11, 40, 71, 185)
    for xm in range(-65, 40, 5):
        px = int(round((xm - X_MIN) * PX_PER_M))
        if 0 <= px <= W_PX:
            is_zero = (xm == 0)
            draw.line([(px, 0), (px, H_PX)], fill=col_zero if is_zero else col_grid, width=3 if is_zero else 2)
            if xm % 10 == 0 or is_zero:
                txt = f"X={xm}m"
                tx, ty = px + 8, H_PX - 40
                if dark_bg:
                    tw = draw.textlength(txt, font=font_sm)
                    draw.rectangle([tx - 6, ty - 4, min(W_PX - 2, tx + tw + 6), min(H_PX - 2, ty + 30)], fill=tick_pill_bg)
                draw.text((tx, ty), txt, fill=col_txt_0 if is_zero else col_txt_g, font=font_sm)
    for ym in range(-25, 50, 5):
        py = int(round((Y_MAX - ym) * PX_PER_M))
        if 0 <= py <= H_PX:
            is_zero = (ym == 0)
            draw.line([(0, py), (W_PX, py)], fill=col_zero if is_zero else col_grid, width=3 if is_zero else 2)
            if ym % 10 == 0 or is_zero:
                txt = f"Y={ym}m"
                tx, ty = 14, py + 6
                if dark_bg:
                    tw = draw.textlength(txt, font=font_sm)
                    draw.rectangle([max(2, tx - 6), ty - 4, min(W_PX - 2, tx + tw + 6), min(H_PX - 2, ty + 30)], fill=tick_pill_bg)
                draw.text((tx, ty), txt, fill=col_txt_0 if is_zero else col_txt_g, font=font_sm)

    # Marcador discreto del origen universal (0,0) = Centro Puerta Principal
    px_0 = int(round((0.0 - X_MIN) * PX_PER_M))
    py_0 = int(round((Y_MAX - 0.0) * PX_PER_M))
    draw.ellipse([px_0 - 16, py_0 - 16, px_0 + 16, py_0 + 16], outline=col_txt_0, width=3)
    draw.line([(px_0 - 24, py_0), (px_0 + 24, py_0)], fill=col_txt_0, width=3)
    draw.line([(px_0, py_0 - 24), (px_0, py_0 + 24)], fill=col_txt_0, width=3)
    lbl = "+ ORIGEN (0,0) = Puerta Principal"
    tw = draw.textlength(lbl, font=font_org)
    draw.rectangle([px_0 - tw / 2 - 12, py_0 + 40, px_0 + tw / 2 + 12, py_0 + 78], fill=pill_bg, outline=col_txt_0, width=2)
    draw.text((px_0 - tw / 2, py_0 + 44), lbl, fill=pill_fg, font=font_org)

    draw.rectangle([0, H_PX, W_PX, H_PX + FOOTER_H], fill=(11, 40, 71, 255))
    draw.text((40, H_PX + 38), footer_text, fill=(248, 250, 252, 255), font=font)
    return canvas.convert("RGB")


def main() -> None:
    assert len(AIRPORT_36V_OSM_RAW) == 36, f"Se esperaban 36 vertices OSM, se obtuvieron {len(AIRPORT_36V_OSM_RAW)}"
    assert len(AIRPORT_REAL_PERIMETER_3D_RAW) == 34, f"Se esperaban 34 vertices modificados, se obtuvieron {len(AIRPORT_REAL_PERIMETER_3D_RAW)}"
    cad_full = json.loads(CAD_JSON_PATH.read_text(encoding="utf-8"))
    cad_esc = extend_escena_east_corridors(json.loads(ESCENA_CAD_JSON_PATH.read_text(encoding="utf-8")), dx_ext=ESC_EAST_EXT_M)
    cad_esc = adapt_auditorio_and_bano_norte(cad_esc)
    cad_east = rec.clip_cad_3d_min_x(cad_full, x_min=X_SPLIT_3D_RAW)
    rw_raw = rec.extract_rao_west_vector(x_max_clip=8.075)
    rw_shifted = shift_rao_west(rw_raw, dx=-RAO_DOOR_X, dy=-RAO_DOOR_Y)
    rdw_all = extract_rao_doors_and_windows(x_max_clip_rao=None)
    rdw_west = extract_rao_doors_and_windows(x_max_clip_rao=8.075)
    anchors = json.loads(ANCHORS_PATH.read_text(encoding="utf-8"))

    # Aserciones matematicas: puerta principal centrada en (0.000, 0.000) en las 4 fuentes
    rao_main = [b for b in rdw_all["door_bands"] if abs((b[1] + b[3]) / 2.0) < 0.05 and abs((b[0] + b[2]) / 2.0) < 0.1]
    assert rao_main, "No se encontro puerta principal RAO en (0,0)"
    rao_c = ((rao_main[0][0] + rao_main[0][2]) / 2.0, (rao_main[0][1] + rao_main[0][3]) / 2.0)
    esc_band = [b for b in cad_esc["doors_bands"] if b["name"] == "Mesh_72"][0]["bbox"]
    esc_c = ((esc_band[0] + esc_band[2]) / 2.0 - ESC_DOOR_X, (esc_band[1] + esc_band[3]) / 2.0 - ESC_DOOR_Y)
    pb3_dw = [d for d in cad_full["doors_windows"] if d["name"] == "IUAC_Puerta_Doble_Bastidor_Marco"][0]["bbox"]
    pb3_c = ((pb3_dw[0] + pb3_dw[2]) / 2.0 - PB3D_DOOR_X, (pb3_dw[1] + pb3_dw[3]) / 2.0 - PB3D_DOOR_Y)
    fac_c = ((7.40 + 9.80) / 2.0 - PB3D_DOOR_X, 0.44 - PB3D_DOOR_Y)
    for label, (cx, cy) in [("RAO", rao_c), ("ESC_15_12", esc_c), ("PB_NUEVA_3D", pb3_c), ("FACHADA", fac_c)]:
        assert abs(cx) < 0.001 and abs(cy) < 0.001, f"Origen desalineado en {label}: ({cx}, {cy})"
        print(f"OK ORIGIN {label:12s}: ({cx:.4f}, {cy:.4f}) m")

    print("PERIMETRO REAL MODIFICADO:", len(AIRPORT_REAL_PERIMETER_3D_RAW), "(OSM base:", len(AIRPORT_36V_OSM_RAW), ") | PUERTAS PB FACHADA:", len(FACADE_PB_DOORS_3D_RAW), "| VENTANAS PB FACHADA:", len(FACADE_PB_WINDOWS_3D_RAW), "+", len(TORRE_WIN_SPANS_DEG), "curvas")
    print("RAO DW ALL:", {k: len(v) for k, v in rdw_all.items()})

    fac_pdf, fac_png = build_clean_facade_only()
    rao_pdf, rao_png, rao_rgba = build_clean_rao(rdw_all)
    n3d_pdf, n3d_png, n3d_red_rgba = build_clean_3d_plan(cad_full, anchors)
    hyb_pdf, hyb_png, hyb_layer_path = build_clean_hybrid_step1(rw_shifted, rdw_west, cad_east, anchors)
    esc_pdf, esc_png, esc_purple_rgba = build_clean_escena_pb(cad_esc)

    base_rao = Image.open(rao_png).convert("RGBA")
    layer_3d = Image.open(n3d_red_rgba).convert("RGBA")
    layer_p1 = ensure_exact_px(Image.open(hyb_layer_path).convert("RGBA"))
    layer_esc = Image.open(esc_purple_rgba).convert("RGBA")
    assert base_rao.size == layer_3d.size == layer_p1.size == layer_esc.size == (W_PX, H_PX)

    ov_04 = add_subtle_grid_and_footer(
        Image.alpha_composite(base_rao, layer_3d),
        "1:1 (5250×3750 px · Origen (0,0) = Puerta Principal) — Negro = RAO | Rojo = PB Nueva 3D | Amarillo = Puertas PB | Azul = Ventanas PB | Naranja = Perímetro Real Modificado"
    )
    out_04 = OUT_DIR / "04_SUPERPOSICION_LIMPIA_RAO_vs_3D_1_100.png"
    ov_04.save(str(out_04), "PNG")

    ov_05 = add_subtle_grid_and_footer(
        Image.alpha_composite(base_rao, layer_p1),
        "1:1 PASO 1 (5250×3750 px · Origen (0,0) = Puerta Principal) — Verde = Oeste RAO | Rojo = Este 3D | Amarillo = Puertas PB | Azul = Ventanas PB | Naranja = Perímetro Real Modificado"
    )
    out_05 = OUT_DIR / "05_SUPERPOSICION_LIMPIA_PASO1_Oeste_Ajustado_1_100.png"
    ov_05.save(str(out_05), "PNG")

    ov_07 = add_subtle_grid_and_footer(
        Image.alpha_composite(base_rao, layer_esc),
        "1:1 RAO vs ESCENA 15/12 (+1.0m + Aud/BN) — Negro = RAO | Morado = escena_15/12 (+1.0m + Aud/BN) | Amarillo = Puertas | Azul = Ventanas | Naranja = Perímetro Real Modificado"
    )
    out_07 = OUT_DIR / "07_SUPERPOSICION_LIMPIA_RAO_vs_Escena_Ala_Este_PB_1_100.png"
    ov_07.save(str(out_07), "PNG")

    white_bg = Image.new("RGBA", (W_PX, H_PX), (255, 255, 255, 255))
    ov_08 = add_subtle_grid_and_footer(
        Image.alpha_composite(Image.alpha_composite(white_bg, layer_esc), layer_3d),
        "1:1 ESCENA 15/12 (+1.0m + Aud/BN) vs PB NUEVA 3D — Morado = escena_15/12 (+1.0m + Aud/BN) | Rojo = PB_Ala_Este_DEFINITIVO | Naranja = Perímetro Real Modificado"
    )
    out_08 = OUT_DIR / "08_SUPERPOSICION_LIMPIA_Escena_Ala_Este_PB_vs_PB_Nueva_3D_1_100.png"
    ov_08.save(str(out_08), "PNG")

    out_09 = build_satellite_overlay(layer_esc)

    hyb_layer_path.unlink(missing_ok=True)

    for pdf_p in (fac_pdf, rao_pdf, n3d_pdf, hyb_pdf, esc_pdf):
        d = fitz.open(str(pdf_p)); r = d[0].rect; d.close()
        assert abs(r.width - W_PT) < 0.05 and abs(r.height - H_PT) < 0.05, f"PDF mismatch {pdf_p.name}: {r}"
        print(f"OK PDF {pdf_p.name}: {r.width:.2f} x {r.height:.2f} pt ({pdf_p.stat().st_size} B)")
    for png_p in (fac_png, rao_png, rao_rgba, n3d_png, n3d_red_rgba, hyb_png, esc_png, esc_purple_rgba):
        sz = Image.open(png_p).size
        assert sz == (W_PX, H_PX), f"PNG mismatch {png_p.name}: {sz}"
        print(f"OK PNG {png_p.name}: {sz[0]} x {sz[1]} px ({png_p.stat().st_size} B)")
    for ov_p in (out_04, out_05, out_07, out_08, out_09):
        sz = Image.open(ov_p).size
        assert sz == (W_PX, H_PX + FOOTER_H), f"OVL mismatch {ov_p.name}: {sz}"
        print(f"OK OVL {ov_p.name}: {sz[0]} x {sz[1]} px ({ov_p.stat().st_size} B)")


if __name__ == "__main__":
    main()
