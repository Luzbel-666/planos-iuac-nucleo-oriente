"""
scripts/modulos/m3_macro_zona_deportiva/analisis_satelital_m3.py

Fase 1 del Módulo M3 — Análisis Satelital y Contrato Espacial Georreferenciado
(Macro-Zona Deportiva + Comedor + Estacionamiento + Pista/Óvalo de Karting).

Reutiliza `scripts/modulos/_common.py` y replica la proyección WGS84 <-> SVBC de
`scripts/construir_aeropuerto_svbc_blender.py` y la descarga de teselas Google de
`scripts/descargar_pbr_y_satelite_fachada.py` (puro Python 3 + Pillow, sin exigir
numpy ni matplotlib).

Salidas:
  - 04_Trabajo en equipo/M3_Macro_Zona_Deportiva_Comedor/analisis_espacial_m3.json
  - escenas/assets/textures/m3_macro_deportiva/ortofoto_m3_macro_calibrada.png
  - renders/trabajo/M3_qa/01_lamina_satelital_macro_zona_m3.png
  - renders/trabajo/M3_qa/02_detalle_comedor_estacionamiento_y_acceso_m3.png
  - renders/trabajo/M3_qa/03_contexto_svbc_georreferenciado_m3.png

Uso:
  python3 scripts/modulos/m3_macro_zona_deportiva/analisis_satelital_m3.py --offline
  python3 scripts/modulos/m3_macro_zona_deportiva/analisis_satelital_m3.py --zoom 20
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import sys
import time
import urllib.request
from io import BytesIO
from pathlib import Path
from typing import Any, Callable, Sequence

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, load_empalme, module_paths  # noqa: E402

# ==============================================================================
# CONSTANTES DE GEORREFERENCIACIÓN SVBC (construir_aeropuerto_svbc_blender.py)
# ==============================================================================
ORIGIN_LAT = 10.107926
ORIGIN_LON = -64.685611
AIRPORT_ELEV_M = 7.62

_A_WGS84 = 6378137.0
_E2_WGS84 = 0.00669437999014
_PHI0 = math.radians(ORIGIN_LAT)
_SIN_PHI0 = math.sin(_PHI0)
_R_N = _A_WGS84 / math.sqrt(1.0 - _E2_WGS84 * _SIN_PHI0 * _SIN_PHI0)
_R_M = _A_WGS84 * (1.0 - _E2_WGS84) / ((1.0 - _E2_WGS84 * _SIN_PHI0 * _SIN_PHI0) ** 1.5)

SPEC_FACHADA_JSON = (
    PROJECT_ROOT
    / "03_Recursos y Scripts"
    / "Recursos"
    / "Investigacion_Fachada"
    / "especificacion_fachada_completa_iuac.json"
)
ORTHO_Z18_FALLBACK = (
    PROJECT_ROOT
    / "escenas"
    / "assets"
    / "textures"
    / "fachada"
    / "ortofoto_google_svbc_contexto_z18_4k.png"
)
ORTHO_Z18_EXT_BOUNDS = (-850.0, 850.0, -850.0, 850.0)  # x_min, x_max, y_min, y_max
HEADERS_WEB = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}

# ==============================================================================
# MARCO LOCAL CANÓNICO M3 (VERIFICADO SOBRE ORTOFOTO CALIBRADA + GPS CAMPO)
# ==============================================================================
# Ancla GPS de campo (IMG_5860.HEIC frente al Comedor)
ANCHOR_GPS_LAT = 10.1099444
ANCHOR_GPS_LON = -64.6833417

# Azimut longitudinal del sitio (+X_m3, paralelo a Pista 02/20 y cerca aeroportuaria)
AXIS_AZIMUTH_DEG = 12.47
ROT_Z_M3_TO_SVBC_DEG = 90.0 - AXIS_AZIMUTH_DEG  # 77.53 deg CCW en Blender (SVBC)

# Desplazamiento del origen local M3 (0,0) respecto al ancla IMG_5860 en marco (S, W)
ORIGIN_OFFSET_S_M = 144.0
ORIGIN_OFFSET_W_M = -6.0

# Cobertura de la ortofoto local calibrada para Fase 2
ORTHO_M3_X_MIN, ORTHO_M3_X_MAX = -220.0, 220.0
ORTHO_M3_Y_MIN, ORTHO_M3_Y_MAX = -75.0, 76.25
ORTHO_M3_W_PX, ORTHO_M3_H_PX = 4096, 1408

# Fotografías de campo georreferenciadas (EXIF HEIC en Banco de Fotos/Zona Cancha/Originales)
GPS_FIELD_PHOTOS = [
    {
        "id": "IMG_5860",
        "descripcion": "Frente local Comedor hacia fachada",
        "lat": 10.1099444,
        "lon": -64.6833417,
        "heading_deg": 284.16,
    },
    {
        "id": "IMG_5862",
        "descripcion": "Estacionamiento junto a valla y portón hacia pista",
        "lat": 10.1102917,
        "lon": -64.6833111,
        "heading_deg": 11.21,
    },
    {
        "id": "IMG_5868",
        "descripcion": "Curva SO de la pista mirando al SE",
        "lat": 10.1108444,
        "lon": -64.6834417,
        "heading_deg": 140.26,
    },
    {
        "id": "IMG_5870",
        "descripcion": "Recta principal de la pista de karting",
        "lat": 10.1113222,
        "lon": -64.6833417,
        "heading_deg": 150.98,
    },
]

# ==============================================================================
# GEOMETRÍAS TRAZADAS EN MARCO LOCAL M3 (metros; x_m3 = S - 144, y_m3 = W + 6)
# ==============================================================================
POLIGONO_MACRO_M: list[tuple[float, float]] = [
    (-206.0, 46.5),
    (200.0, 46.5),
    (206.0, 20.0),
    (146.0, -4.0),
    (71.0, -28.0),
    (11.0, -44.0),
    (-54.0, -48.0),
    (-99.0, -39.0),
    (-159.0, -34.0),
    (-206.0, -10.0),
]

GALERIA_COMERCIAL_BBOX_M = (-205.5, -101.5, 19.5, 35.5)  # 104.0 x 16.0 m
EDIFICIO_PATIO_SE_BBOX_M = (-133.0, -101.0, -33.0, -1.5)  # 32.0 x 31.5 m

VALLA_NEGRA_SEGMENTO_M = [(-97.5, -38.0), (-97.5, 45.0)]
PORTON_PEATONAL_M = {"x_m": -97.5, "y_range_m": [11.0, 16.0]}

ESTACIONAMIENTO_POLIGONO_M: list[tuple[float, float]] = [
    (-205.5, 17.5),
    (-97.5, 17.5),
    (-97.5, -1.5),
    (-133.0, -1.5),
    (-133.0, -33.0),
    (-159.0, -33.0),
    (-205.5, -10.0),
]
PLAZA_TRANSICION_BBOX_M = (-97.5, -77.0, -36.0, 37.0)
ACCESO_VEHICULAR_AV_M = {"x_range_m": [-163.0, -153.0], "y_m": -34.0, "ancho_m": 10.0}

TRACK_OUTER_POLY_M: list[tuple[float, float]] = [
    (-77.5, 16.0),
    (-67.0, 30.0),
    (-52.0, 34.5),
    (96.0, 34.5),
    (112.0, 24.5),
    (130.0, 35.0),
    (160.0, 40.5),
    (176.0, 34.0),
    (178.0, 22.0),
    (168.0, 12.0),
    (112.0, -9.0),
    (79.0, -20.0),
    (77.0, -32.0),
    (40.0, -37.0),
    (-10.0, -38.0),
    (-44.0, -50.0),
    (-62.0, -48.0),
    (-77.5, -36.0),
]
TRACK_CENTERLINE_M: list[tuple[float, float]] = [
    (-65.0, -35.0),
    (-65.0, 18.0),
    (-60.0, 26.0),
    (-48.0, 30.0),
    (95.0, 29.5),
    (104.0, 24.0),
    (111.0, 18.0),
    (120.0, 21.0),
    (132.0, 30.0),
    (156.0, 35.5),
    (168.0, 33.0),
    (173.0, 25.0),
    (168.0, 17.0),
    (148.0, 10.0),
    (122.0, 0.0),
    (106.0, -4.0),
    (97.0, 3.0),
    (88.0, 12.0),
    (76.0, 15.5),
    (42.0, 15.5),
    (28.0, 12.0),
    (16.0, 4.0),
    (4.0, 5.0),
    (-14.0, 11.0),
    (-36.0, 11.0),
    (-44.0, 4.0),
    (-46.0, -6.0),
    (-39.0, -15.0),
    (-28.0, -16.0),
    (-10.0, -10.0),
    (12.0, -13.0),
    (28.0, -12.0),
    (46.0, -8.0),
    (62.0, -10.0),
    (74.0, -18.0),
    (72.0, -28.0),
    (58.0, -32.0),
    (38.0, -31.0),
    (16.0, -34.0),
    (-8.0, -31.0),
    (-24.0, -37.0),
    (-42.0, -45.0),
    (-56.0, -44.0),
    (-65.0, -35.0),
]
TRACK_PIT_LANE_M: list[tuple[float, float]] = [(-73.5, -32.0), (-73.5, 16.0), (-66.0, 26.0)]
TRACK_INNER_LINK_M: list[tuple[float, float]] = [(4.0, 29.5), (2.0, 10.0)]
TRACK_CROSSOVER_2_M: list[tuple[float, float]] = [(18.0, -13.0), (18.0, -33.0)]
TRACK_SHED_BBOX_M = (11.0, 60.0, 40.0, 44.5)
TRACK_WIDTH_TYP_M = 7.5

# Red vial real — Av. Aeropuerto, doble calzada SE, isla central, ramales y acceso vehicular
AV_CALZADA_NORTE_CTRL_M: list[tuple[float, float]] = [
    (-220.0, -21.0),
    (-204.0, -29.0),
    (-184.0, -40.0),
    (-164.0, -49.0),
    (-144.0, -56.0),
    (-124.0, -60.5),
    (-104.0, -63.5),
    (-84.0, -65.5),
    (-64.0, -66.0),
    (-44.0, -66.0),
    (-24.0, -64.5),
    (-4.0, -62.0),
    (16.0, -58.5),
    (36.0, -54.0),
    (60.0, -49.0),
    (80.0, -42.5),
    (100.0, -34.0),
    (120.0, -25.5),
    (140.0, -17.5),
    (160.0, -10.5),
    (180.0, -3.0),
    (200.0, 4.5),
    (220.0, 12.0),
]
AV_CALZADA_NORTE_WIDTH_M = 8.0

AV_CALZADA_SUR_CTRL_M: list[tuple[float, float]] = [
    (62.0, -75.0),
    (69.0, -68.0),
    (78.0, -60.0),
    (88.0, -53.0),
    (100.0, -46.0),
    (120.0, -36.5),
    (140.0, -28.0),
    (160.0, -20.5),
    (180.0, -13.0),
    (200.0, -5.5),
    (220.0, 2.0),
]
AV_CALZADA_SUR_WIDTH_M = 7.2

AV_ISLA_CENTRAL_CTRL_M: list[tuple[float, float]] = [
    (96.0, -40.5),
    (110.0, -34.5),
    (120.0, -31.0),
    (140.0, -22.75),
    (160.0, -15.5),
    (180.0, -8.0),
    (200.0, -0.5),
    (220.0, 7.0),
]
AV_ISLA_CENTRAL_WIDTH_M = 1.8

AV_RAMAL_DISTRIBUIDOR_CTRL_M: list[tuple[float, float]] = [
    (70.0, -75.0),
    (76.0, -62.0),
    (84.0, -49.5),
    (94.0, -39.5),
    (108.0, -31.0),
]
AV_RAMAL_DISTRIBUIDOR_WIDTH_M = 6.0

AV_RAMAL_SO_CTRL_M: list[tuple[float, float]] = [
    (-220.0, -61.0),
    (-200.0, -56.5),
    (-180.0, -52.5),
    (-164.0, -49.0),
]
AV_RAMAL_SO_WIDTH_M = 6.5

AV_ACCESO_ESTACIONAMIENTO_POLY_M: list[tuple[float, float]] = [
    (-166.0, -48.5),
    (-150.0, -53.5),
    (-153.0, -32.5),
    (-163.0, -32.5),
]

# Poses propuestas para los 2 módulos Blender existentes
AREA_DEPORTIVA_POSE = {"x": -94.0, "y": -20.0, "z": 0.0, "rot_z_deg": 0.0}
AREA_DEPORTIVA_DIMS = (80.00, 40.00)
# Sub-bloques exactos de scripts/construir_escena_area_deportiva.py (coords locales parcela)
DEP_SUBZONES = {
    "cancha_fiba_losa": {"rect": (23.10, 53.90, 6.10, 23.90), "label": "Cancha FIBA\n30.8×17.8 m"},
    "gradas_norte_1": {"rect": (24.50, 38.20, 26.50, 33.50), "label": "Gradas N1\n13.7×7.0"},
    "gradas_norte_2": {"rect": (38.80, 52.50, 26.50, 33.50), "label": "Gradas N2\n13.7×7.0"},
    "gradas_oeste": {"rect": (8.00, 15.00, 6.50, 21.50), "label": "Gradas O\n7×15"},
    "caney_social": {"rect": (6.50, 16.50, 26.00, 34.00), "label": "Caney\n10×8 m"},
    "rotonda_este": {"center": (68.0, 9.0), "r_ext": 4.20, "r_int": 2.40, "label": "Rotonda"},
    "portal_principal": {"x": 0.0, "y_range": (12.0, 16.0)},
}

COMEDOR_POSE = {"x": -144.0, "y": 35.0, "z": 0.0, "rot_z_deg": -90.0}
COMEDOR_INT_DIMS = (15.45, 9.95)  # +X_com = fondo hacia estacionamiento, +Y_com = ancho frente


# ==============================================================================
# UTILIDADES MATEMÁTICAS Y DE PROYECCIÓN (PURO PYTHON)
# ==============================================================================
def latlon_to_svbc(lat: float, lon: float) -> tuple[float, float]:
    x = math.radians(lon - ORIGIN_LON) * _R_N * math.cos(_PHI0)
    y = math.radians(lat - ORIGIN_LAT) * _R_M
    return x, y


def svbc_to_latlon(sx: float, sy: float) -> tuple[float, float]:
    lon = ORIGIN_LON + math.degrees(sx / (_R_N * math.cos(_PHI0)))
    lat = ORIGIN_LAT + math.degrees(sy / _R_M)
    return lat, lon


def _solve_3x3(mat: list[list[float]], rhs: list[float]) -> list[float]:
    aug = [list(mat[i]) + [rhs[i]] for i in range(3)]
    for i in range(3):
        piv = max(range(i, 3), key=lambda r: abs(aug[r][i]))
        aug[i], aug[piv] = aug[piv], aug[i]
        div = aug[i][i]
        aug[i] = [v / div for v in aug[i]]
        for r in range(3):
            if r != i:
                fac = aug[r][i]
                aug[r] = [aug[r][c] - fac * aug[i][c] for c in range(4)]
    return [aug[i][3] for i in range(3)]


def _fit_affine(pts_in: Sequence[tuple[float, float]], vals_out: Sequence[float]) -> list[float]:
    ata = [[0.0] * 3 for _ in range(3)]
    atb = [0.0] * 3
    for (u, v), val in zip(pts_in, vals_out):
        row = (u, v, 1.0)
        for i in range(3):
            atb[i] += row[i] * val
            for j in range(3):
                ata[i][j] += row[i] * row[j]
    return _solve_3x3(ata, atb)


def load_fachada_affine() -> tuple[Callable[[float, float], tuple[float, float]], Callable[[float, float], tuple[float, float]], float, float]:
    spec = json.loads(SPEC_FACHADA_JSON.read_text(encoding="utf-8"))
    verts = spec["poligono_exterior_36_vertices"]
    ll_pts = [(v["lat"], v["lon"]) for v in verts]
    bx = [v["x_ext_m"] for v in verts]
    by = [v["y_ext_m"] for v in verts]
    cx = _fit_affine(ll_pts, bx)
    cy = _fit_affine(ll_pts, by)

    err_x = max(abs(cx[0] * la + cx[1] * lo + cx[2] - x) for (la, lo), x in zip(ll_pts, bx))
    err_y = max(abs(cy[0] * la + cy[1] * lo + cy[2] - y) for (la, lo), y in zip(ll_pts, by))
    if err_x >= 0.02 or err_y >= 0.02:
        raise RuntimeError(f"Error afín Fachada 360 excesivo: dx={err_x:.4f} m, dy={err_y:.4f} m")

    det = cx[0] * cy[1] - cx[1] * cy[0]

    def latlon_to_ext(lat: float, lon: float) -> tuple[float, float]:
        return cx[0] * lat + cx[1] * lon + cx[2], cy[0] * lat + cy[1] * lon + cy[2]

    def ext_to_latlon(xe: float, ye: float) -> tuple[float, float]:
        dx, dy = xe - cx[2], ye - cy[2]
        return (cy[1] * dx - cx[1] * dy) / det, (-cy[0] * dx + cx[0] * dy) / det

    return latlon_to_ext, ext_to_latlon, err_x, err_y


def build_m3_frame() -> dict[str, Any]:
    az_rad = math.radians(AXIS_AZIMUTH_DEG)
    u_x = (math.sin(az_rad), math.cos(az_rad))  # +X_m3 (NNE) == (cos(77.53°), sin(77.53°))
    u_y = (-math.cos(az_rad), math.sin(az_rad))  # +Y_m3 (WNW) == (-sin(77.53°), cos(77.53°))
    anc_sx, anc_sy = latlon_to_svbc(ANCHOR_GPS_LAT, ANCHOR_GPS_LON)
    ox = anc_sx + ORIGIN_OFFSET_S_M * u_x[0] + ORIGIN_OFFSET_W_M * u_y[0]
    oy = anc_sy + ORIGIN_OFFSET_S_M * u_x[1] + ORIGIN_OFFSET_W_M * u_y[1]
    lat_c, lon_c = svbc_to_latlon(ox, oy)
    return {
        "u_x": u_x,
        "u_y": u_y,
        "origin_svbc": (ox, oy),
        "origin_latlon": (lat_c, lon_c),
        "anchor_svbc": (anc_sx, anc_sy),
    }


def m3_to_svbc(frame: dict[str, Any], xm: float, ym: float) -> tuple[float, float]:
    ox, oy = frame["origin_svbc"]
    ux, uy = frame["u_x"], frame["u_y"]
    return ox + xm * ux[0] + ym * uy[0], oy + xm * ux[1] + ym * uy[1]


def svbc_to_m3(frame: dict[str, Any], sx: float, sy: float) -> tuple[float, float]:
    ox, oy = frame["origin_svbc"]
    ux, uy = frame["u_x"], frame["u_y"]
    dx, dy = sx - ox, sy - oy
    return dx * ux[0] + dy * ux[1], dx * uy[0] + dy * uy[1]


def local_to_parent(px: float, py: float, pose: dict[str, float]) -> tuple[float, float]:
    rad = math.radians(pose["rot_z_deg"])
    c, s = math.cos(rad), math.sin(rad)
    return pose["x"] + px * c - py * s, pose["y"] + px * s + py * c


def poly_area_m2(pts: Sequence[tuple[float, float]]) -> float:
    acc = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        acc += x1 * y2 - x2 * y1
    return abs(acc) * 0.5


def poly_length_m(pts: Sequence[tuple[float, float]]) -> float:
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))


def catmull_rom_chain(
    pts: Sequence[tuple[float, float]],
    samples_per_seg: int = 6,
    closed: bool = True,
) -> list[tuple[float, float]]:
    """Interpola una polilínea con spline Catmull-Rom estándar (tensión 0.5) en puro Python."""
    if len(pts) < 3 or samples_per_seg <= 1:
        return [(float(x), float(y)) for x, y in pts]

    ctrl = [(float(x), float(y)) for x, y in pts]
    if closed and math.hypot(ctrl[0][0] - ctrl[-1][0], ctrl[0][1] - ctrl[-1][1]) < 1e-6:
        ctrl = ctrl[:-1]
    n = len(ctrl)
    if n < 3:
        return [(float(x), float(y)) for x, y in pts]

    out: list[tuple[float, float]] = []
    seg_count = n if closed else n - 1
    for i in range(seg_count):
        if closed:
            p0 = ctrl[(i - 1) % n]
            p1 = ctrl[i]
            p2 = ctrl[(i + 1) % n]
            p3 = ctrl[(i + 2) % n]
        else:
            p0 = ctrl[max(0, i - 1)]
            p1 = ctrl[i]
            p2 = ctrl[min(n - 1, i + 1)]
            p3 = ctrl[min(n - 1, i + 2)]
        for s in range(samples_per_seg):
            t = s / samples_per_seg
            t2 = t * t
            t3 = t2 * t
            x = 0.5 * (
                (2.0 * p1[0])
                + (-p0[0] + p2[0]) * t
                + (2.0 * p0[0] - 5.0 * p1[0] + 4.0 * p2[0] - p3[0]) * t2
                + (-p0[0] + 3.0 * p1[0] - 3.0 * p2[0] + p3[0]) * t3
            )
            y = 0.5 * (
                (2.0 * p1[1])
                + (-p0[1] + p2[1]) * t
                + (2.0 * p0[1] - 5.0 * p1[1] + 4.0 * p2[1] - p3[1]) * t2
                + (-p0[1] + 3.0 * p1[1] - 3.0 * p2[1] + p3[1]) * t3
            )
            out.append((x, y))
    if closed:
        out.append(out[0])
    else:
        out.append(ctrl[-1])
    return out


def south_edge_y_at_x(poly: Sequence[tuple[float, float]], x: float) -> float:
    """Devuelve la cota Y más baja (borde sur) del polígono para una abscisa X dada."""
    ys: list[float] = []
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (x1 <= x <= x2) or (x2 <= x <= x1):
            if abs(x2 - x1) < 1e-9:
                ys.extend([y1, y2])
            else:
                t = (x - x1) / (x2 - x1)
                ys.append(y1 + t * (y2 - y1))
    if not ys:
        raise ValueError(f"Abscisa X={x} fuera del rango del polígono.")
    return min(ys)


def poly_bbox(pts: Sequence[tuple[float, float]]) -> tuple[float, float, float, float]:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), max(xs), min(ys), max(ys)


def bbox_to_poly(x0: float, x1: float, y0: float, y1: float) -> list[tuple[float, float]]:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def round_pt(pt: Sequence[float], nd: int = 2) -> list[float]:
    return [round(float(v), nd) for v in pt]


def rect_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return not (a[1] <= b[0] or b[1] <= a[0] or a[3] <= b[2] or b[3] <= a[2])


def segments_intersect(
    p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float], p4: tuple[float, float]
) -> bool:
    def cross(o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    d1, d2 = cross(p3, p4, p1), cross(p3, p4, p2)
    d3, d4 = cross(p1, p2, p3), cross(p1, p2, p4)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0))


def point_in_rect(pt: tuple[float, float], rect: tuple[float, float, float, float]) -> bool:
    return rect[0] <= pt[0] <= rect[1] and rect[2] <= pt[1] <= rect[3]


def polyline_hits_rect(pts: Sequence[tuple[float, float]], rect: tuple[float, float, float, float]) -> bool:
    if any(point_in_rect(p, rect) for p in pts):
        return True
    edges = [
        ((rect[0], rect[2]), (rect[1], rect[2])),
        ((rect[1], rect[2]), (rect[1], rect[3])),
        ((rect[1], rect[3]), (rect[0], rect[3])),
        ((rect[0], rect[3]), (rect[0], rect[2])),
    ]
    for i in range(len(pts) - 1):
        for e0, e1 in edges:
            if segments_intersect(pts[i], pts[i + 1], e0, e1):
                return True
    return False


# ==============================================================================
# DESCARGA DE TESELAS GOOGLE (CON FALLBACK CALIBRADO OFFLINE)
# ==============================================================================
def fetch_google_tile(tx: int, ty: int, z: int) -> tuple[int, int, Image.Image]:
    srv = (tx + ty) % 4
    url = f"https://mt{srv}.google.com/vt/lyrs=s&x={tx}&y={ty}&z={z}"
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=HEADERS_WEB)
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw = resp.read()
            return tx, ty, Image.open(BytesIO(raw)).convert("RGB")
        except Exception as exc:
            last_err = exc
            time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"Tile Google z={z} ({tx},{ty}) falló: {last_err}")


def build_google_ortho_m3(
    out_path: Path,
    frame: dict[str, Any],
    zoom: int,
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    out_w: int,
    out_h: int,
) -> Path:
    n_tiles = 2.0 ** zoom

    def latlon_to_px_global(lat: float, lon: float) -> tuple[float, float]:
        lr = math.radians(lat)
        gx = (lon + 180.0) / 360.0 * n_tiles * 256.0
        gy = (1.0 - math.asinh(math.tan(lr)) / math.pi) / 2.0 * n_tiles * 256.0
        return gx, gy

    pad = 8.0
    corners = [
        (x_min - pad, y_min - pad),
        (x_max + pad, y_min - pad),
        (x_max + pad, y_max + pad),
        (x_min - pad, y_max + pad),
    ]
    gpts = [latlon_to_px_global(*svbc_to_latlon(*m3_to_svbc(frame, x, y))) for x, y in corners]
    tx0 = int(min(p[0] for p in gpts) // 256)
    tx1 = int(max(p[0] for p in gpts) // 256)
    ty0 = int(min(p[1] for p in gpts) // 256)
    ty1 = int(max(p[1] for p in gpts) // 256)
    nx, ny = tx1 - tx0 + 1, ty1 - ty0 + 1
    print(f"[SAT] Descargando Google z={zoom}: {nx}x{ny} = {nx * ny} teselas...")

    mosaic = Image.new("RGB", (nx * 256, ny * 256))
    coords = [(tx, ty) for ty in range(ty0, ty1 + 1) for tx in range(tx0, tx1 + 1)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(fetch_google_tile, tx, ty, zoom) for tx, ty in coords]
        for fut in concurrent.futures.as_completed(futs):
            tx, ty, tile_im = fut.result()
            mosaic.paste(tile_im, ((tx - tx0) * 256, (ty - ty0) * 256))

    def uv_to_mxy(u: float, v: float) -> tuple[float, float]:
        xm = x_min + (u / out_w) * (x_max - x_min)
        ym = y_max - (v / out_h) * (y_max - y_min)
        la, lo = svbc_to_latlon(*m3_to_svbc(frame, xm, ym))
        gx, gy = latlon_to_px_global(la, lo)
        return gx - tx0 * 256.0, gy - ty0 * 256.0

    p00, p10, p01 = uv_to_mxy(0.0, 0.0), uv_to_mxy(float(out_w), 0.0), uv_to_mxy(0.0, float(out_h))
    coeffs = (
        (p10[0] - p00[0]) / out_w,
        (p01[0] - p00[0]) / out_h,
        p00[0],
        (p10[1] - p00[1]) / out_w,
        (p01[1] - p00[1]) / out_h,
        p00[1],
    )
    ortho = mosaic.transform((out_w, out_h), Image.Transform.AFFINE, coeffs, resample=Image.Resampling.BICUBIC)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ortho.save(str(out_path), "PNG", optimize=True)
    return out_path


def warp_z18_to_m3(
    z18_im: Image.Image,
    frame: dict[str, Any],
    latlon_to_ext: Callable[[float, float], tuple[float, float]],
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    out_w: int,
    out_h: int,
) -> Image.Image:
    zw, zh = z18_im.size
    ex0, ex1, ey0, ey1 = ORTHO_Z18_EXT_BOUNDS

    def uv_to_z18(u: float, v: float) -> tuple[float, float]:
        xm = x_min + (u / out_w) * (x_max - x_min)
        ym = y_max - (v / out_h) * (y_max - y_min)
        la, lo = svbc_to_latlon(*m3_to_svbc(frame, xm, ym))
        xe, ye = latlon_to_ext(la, lo)
        return (xe - ex0) / (ex1 - ex0) * zw, (ey1 - ye) / (ey1 - ey0) * zh

    p00, p10, p01 = uv_to_z18(0.0, 0.0), uv_to_z18(float(out_w), 0.0), uv_to_z18(0.0, float(out_h))
    coeffs = (
        (p10[0] - p00[0]) / out_w,
        (p01[0] - p00[0]) / out_h,
        p00[0],
        (p10[1] - p00[1]) / out_w,
        (p01[1] - p00[1]) / out_h,
        p00[1],
    )
    return z18_im.transform((out_w, out_h), Image.Transform.AFFINE, coeffs, resample=Image.Resampling.BICUBIC)


def warp_z18_to_svbc_northup(
    z18_im: Image.Image,
    latlon_to_ext: Callable[[float, float], tuple[float, float]],
    sx_min: float,
    sx_max: float,
    sy_min: float,
    sy_max: float,
    out_w: int,
    out_h: int,
) -> Image.Image:
    zw, zh = z18_im.size
    ex0, ex1, ey0, ey1 = ORTHO_Z18_EXT_BOUNDS

    def uv_to_z18(u: float, v: float) -> tuple[float, float]:
        sx = sx_min + (u / out_w) * (sx_max - sx_min)
        sy = sy_max - (v / out_h) * (sy_max - sy_min)
        xe, ye = latlon_to_ext(*svbc_to_latlon(sx, sy))
        return (xe - ex0) / (ex1 - ex0) * zw, (ey1 - ye) / (ey1 - ey0) * zh

    p00, p10, p01 = uv_to_z18(0.0, 0.0), uv_to_z18(float(out_w), 0.0), uv_to_z18(0.0, float(out_h))
    coeffs = (
        (p10[0] - p00[0]) / out_w,
        (p01[0] - p00[0]) / out_h,
        p00[0],
        (p10[1] - p00[1]) / out_w,
        (p01[1] - p00[1]) / out_h,
        p00[1],
    )
    return z18_im.transform((out_w, out_h), Image.Transform.AFFINE, coeffs, resample=Image.Resampling.BICUBIC)


# ==============================================================================
# UTILIDADES GRÁFICAS (PILLOW)
# ==============================================================================
def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
            r"C:\Windows\Fonts\arial.ttf",
        ]
    )
    for c in candidates:
        if Path(c).is_file():
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def draw_dashed_line(
    dr: ImageDraw.ImageDraw,
    p0: tuple[float, float],
    p1: tuple[float, float],
    fill: tuple[int, ...],
    width: int = 2,
    dash: float = 10.0,
    gap: float = 7.0,
) -> None:
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    dist = math.hypot(dx, dy)
    if dist < 1e-3:
        return
    ux, uy = dx / dist, dy / dist
    pos = 0.0
    while pos < dist:
        end = min(dist, pos + dash)
        dr.line(
            [(p0[0] + ux * pos, p0[1] + uy * pos), (p0[0] + ux * end, p0[1] + uy * end)],
            fill=fill,
            width=width,
        )
        pos += dash + gap


def draw_dashed_poly(
    dr: ImageDraw.ImageDraw,
    pts: Sequence[tuple[float, float]],
    fill: tuple[int, ...],
    width: int = 2,
    dash: float = 10.0,
    gap: float = 7.0,
) -> None:
    for i in range(len(pts)):
        draw_dashed_line(dr, pts[i], pts[(i + 1) % len(pts)], fill=fill, width=width, dash=dash, gap=gap)


def draw_arrow(
    dr: ImageDraw.ImageDraw,
    p0: tuple[float, float],
    p1: tuple[float, float],
    fill: tuple[int, ...],
    width: int = 3,
    head_len: float = 12.0,
    head_w: float = 7.0,
) -> None:
    dr.line([p0, p1], fill=fill, width=width)
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    ln = math.hypot(dx, dy)
    if ln < 1e-3:
        return
    ux, uy = dx / ln, dy / ln
    nx, ny = -uy, ux
    base = (p1[0] - ux * head_len, p1[1] - uy * head_len)
    tri = [p1, (base[0] + nx * head_w, base[1] + ny * head_w), (base[0] - nx * head_w, base[1] - ny * head_w)]
    dr.polygon(tri, fill=fill)


def draw_dim_arrow(
    dr: ImageDraw.ImageDraw,
    p0: tuple[float, float],
    p1: tuple[float, float],
    label: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    color: tuple[int, ...] = (255, 255, 255, 255),
    bg: tuple[int, ...] = (11, 40, 71, 220),
    offset: tuple[float, float] = (0.0, -16.0),
) -> None:
    draw_arrow(dr, p0, p1, color, width=2, head_len=9.0, head_w=5.0)
    draw_arrow(dr, p1, p0, color, width=2, head_len=9.0, head_w=5.0)
    mx = 0.5 * (p0[0] + p1[0]) + offset[0]
    my = 0.5 * (p0[1] + p1[1]) + offset[1]
    bbox = dr.textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 6, 3
    dr.rounded_rectangle(
        [mx - tw / 2 - pad_x, my - th / 2 - pad_y, mx + tw / 2 + pad_x, my + th / 2 + pad_y],
        radius=4,
        fill=bg,
        outline=color,
        width=1,
    )
    dr.text((mx - tw / 2, my - th / 2 - bbox[1]), label, font=font, fill=(255, 255, 255, 255))


def draw_label_pill(
    dr: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fg: tuple[int, ...] = (255, 255, 255, 255),
    bg: tuple[int, ...] = (11, 40, 71, 220),
    border: tuple[int, ...] | None = None,
    anchor_center: bool = True,
    pad: tuple[int, int] = (7, 4),
) -> None:
    lines = text.split("\n")
    line_boxes = [dr.textbbox((0, 0), ln, font=font) for ln in lines]
    max_w = max(b[2] - b[0] for b in line_boxes)
    line_hs = [b[3] - b[1] for b in line_boxes]
    gap = 3
    tot_h = sum(line_hs) + gap * (len(lines) - 1)
    x, y = xy
    if anchor_center:
        x0, y0 = x - max_w / 2 - pad[0], y - tot_h / 2 - pad[1]
    else:
        x0, y0 = x, y
    x1, y1 = x0 + max_w + 2 * pad[0], y0 + tot_h + 2 * pad[1]
    dr.rounded_rectangle([x0, y0, x1, y1], radius=4, fill=bg, outline=border or fg, width=1)
    cy = y0 + pad[1]
    for ln, b, lh in zip(lines, line_boxes, line_hs):
        lw = b[2] - b[0]
        lx = x0 + pad[0] + (max_w - lw) / 2 if anchor_center else x0 + pad[0]
        dr.text((lx, cy - b[1]), ln, font=font, fill=fg)
        cy += lh + gap


def draw_north_rose(
    dr: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: float,
    north_angle_rad_img: float,
    font_b: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    font_s: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> None:
    """Dibuja rosa de los vientos en coords de imagen (+u derecha, +v abajo)."""
    dr.ellipse(
        [cx - radius - 8, cy - radius - 8, cx + radius + 8, cy + radius + 8],
        fill=(11, 40, 71, 225),
        outline=(255, 255, 255, 230),
        width=2,
    )
    ux, uy = math.cos(north_angle_rad_img), math.sin(north_angle_rad_img)
    nx, ny = -uy, ux
    tip_n = (cx + ux * (radius - 10), cy + uy * (radius - 10))
    tip_s = (cx - ux * (radius - 10), cy - uy * (radius - 10))
    left = (cx + nx * (radius * 0.24), cy + ny * (radius * 0.24))
    right = (cx - nx * (radius * 0.24), cy - ny * (radius * 0.24))
    dr.polygon([tip_n, left, (cx, cy)], fill=(216, 35, 42, 255))
    dr.polygon([tip_n, right, (cx, cy)], fill=(255, 255, 255, 255))
    dr.polygon([tip_s, left, (cx, cy)], fill=(140, 155, 175, 220))
    dr.polygon([tip_s, right, (cx, cy)], fill=(90, 105, 125, 220))
    # Etiqueta N fuera de la punta
    ln_x = cx + ux * (radius - 1)
    ln_y = cy + uy * (radius - 1)
    bb = dr.textbbox((0, 0), "N", font=font_b)
    dr.text((ln_x - (bb[2] - bb[0]) / 2, ln_y - (bb[3] - bb[1]) / 2 - bb[1]), "N", font=font_b, fill=(255, 230, 80, 255))
    dr.text((cx - 18, cy + radius + 12), "Norte", font=font_s, fill=(255, 255, 255, 240))


def draw_scale_bar(
    dr: ImageDraw.ImageDraw,
    x0: float,
    y0: float,
    px_per_m: float,
    total_m: int,
    step_m: int,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> None:
    h = 10
    bar_w = total_m * px_per_m
    dr.rounded_rectangle([x0 - 12, y0 - 24, x0 + bar_w + 34, y0 + h + 22], radius=5, fill=(11, 40, 71, 220), outline=(255, 255, 255, 190), width=1)
    dr.text((x0, y0 - 20), "ESCALA GRÁFICA (m)", font=font, fill=(230, 240, 255, 255))
    n_seg = total_m // step_m
    for i in range(n_seg):
        sx0 = x0 + i * step_m * px_per_m
        sx1 = x0 + (i + 1) * step_m * px_per_m
        col = (255, 255, 255, 255) if i % 2 == 0 else (20, 35, 55, 255)
        dr.rectangle([sx0, y0, sx1, y0 + h], fill=col, outline=(255, 255, 255, 255), width=1)
        dr.text((sx0 - 4, y0 + h + 3), f"{i * step_m}", font=font, fill=(255, 255, 255, 255))
    dr.text((x0 + bar_w - 8, y0 + h + 3), f"{total_m} m", font=font, fill=(255, 255, 255, 255))


def draw_header_bar(
    dr: ImageDraw.ImageDraw,
    width: int,
    height: int,
    title: str,
    subtitle: str,
    badge: str,
) -> None:
    dr.rectangle([0, 0, width, height], fill=(11, 40, 71, 255))
    dr.rectangle([0, height - 6, width, height], fill=(216, 35, 42, 255))
    f_tag = load_font(18, bold=True)
    f_title = load_font(34, bold=True)
    f_sub = load_font(20, bold=False)
    f_badge = load_font(18, bold=True)
    dr.text((34, 14), "PLANOS IUAC  ·  NÚCLEO ORIENTE (ANZOÁTEGUI)  ·  AEROPUERTO INTERNACIONAL SVBC", font=f_tag, fill=(255, 210, 90, 255))
    dr.text((34, 40), title, font=f_title, fill=(255, 255, 255, 255))
    dr.text((34, 82), subtitle, font=f_sub, fill=(210, 224, 240, 255))
    # Badge derecho
    bb = dr.textbbox((0, 0), badge, font=f_badge)
    bw = bb[2] - bb[0] + 30
    dr.rounded_rectangle([width - bw - 34, 34, width - 34, 82], radius=8, fill=(216, 35, 42, 255), outline=(255, 255, 255, 230), width=2)
    dr.text((width - bw - 19, 46), badge, font=f_badge, fill=(255, 255, 255, 255))


# ==============================================================================
# CONSTRUCCIÓN DE LÁMINAS DIAGNÓSTICAS QA (FASE 1)
# ==============================================================================
def _compute_derived_metrics(frame: dict[str, Any]) -> dict[str, Any]:
    ox, oy = frame["origin_svbc"]
    lat_c, lon_c = frame["origin_latlon"]

    # Comedor interior y exterior (muros + alero terracota)
    com_int_corners_loc = bbox_to_poly(0.0, COMEDOR_INT_DIMS[0], 0.0, COMEDOR_INT_DIMS[1])
    com_int_corners_m3 = [local_to_parent(px, py, COMEDOR_POSE) for px, py in com_int_corners_loc]
    com_int_bbox = poly_bbox(com_int_corners_m3)

    com_ext_corners_loc = bbox_to_poly(-0.15, 15.60, -0.15, 10.10)
    com_ext_corners_m3 = [local_to_parent(px, py, COMEDOR_POSE) for px, py in com_ext_corners_loc]
    com_ext_bbox = poly_bbox(com_ext_corners_m3)

    com_canopy_loc = bbox_to_poly(15.60, 16.84, -3.20, 13.15)
    com_canopy_m3 = [local_to_parent(px, py, COMEDOR_POSE) for px, py in com_canopy_loc]
    com_door_mid_m3 = local_to_parent(15.45, 4.975, COMEDOR_POSE)

    # Área Deportiva (80×40 m)
    dep_corners_loc = bbox_to_poly(0.0, AREA_DEPORTIVA_DIMS[0], 0.0, AREA_DEPORTIVA_DIMS[1])
    dep_corners_m3 = [local_to_parent(px, py, AREA_DEPORTIVA_POSE) for px, py in dep_corners_loc]
    dep_bbox = poly_bbox(dep_corners_m3)
    dep_portal_mid_m3 = local_to_parent(0.0, 14.0, AREA_DEPORTIVA_POSE)

    # Separaciones y verificación de solapes
    track_centerline_smooth = catmull_rom_chain(TRACK_CENTERLINE_M, samples_per_seg=6, closed=True)
    gap_x_com_int_to_dep = dep_bbox[0] - com_int_bbox[1]
    gap_x_com_ext_to_dep = dep_bbox[0] - com_ext_bbox[1]
    overlap_com_dep = rect_overlap(com_ext_bbox, dep_bbox)
    overlap_dep_patio = rect_overlap(dep_bbox, EDIFICIO_PATIO_SE_BBOX_M)
    overlap_com_patio = rect_overlap(com_ext_bbox, EDIFICIO_PATIO_SE_BBOX_M)
    overlap_dep_track_nw = (
        polyline_hits_rect(track_centerline_smooth, dep_bbox)
        or polyline_hits_rect(TRACK_PIT_LANE_M, dep_bbox)
        or polyline_hits_rect(TRACK_INNER_LINK_M, dep_bbox)
        or polyline_hits_rect(TRACK_CROSSOVER_2_M, dep_bbox)
    )
    overlap_dep_strip = rect_overlap(dep_bbox, GALERIA_COMERCIAL_BBOX_M)

    # Transformaciones a SVBC de macro-zona para M4
    macro_svbc = [m3_to_svbc(frame, x, y) for x, y in POLIGONO_MACRO_M]
    macro_svbc_bbox = poly_bbox(macro_svbc)
    macro_latlon = [svbc_to_latlon(sx, sy) for sx, sy in macro_svbc]

    # Error numérico de inversión M3 -> SVBC -> WGS84 -> SVBC -> M3
    max_inv_err = 0.0
    for xm, ym in [(-206.0, 46.5), (0.0, 0.0), (200.0, 46.5), (-144.0, 35.0), (-94.0, 3.0), (150.0, -30.0)]:
        sx, sy = m3_to_svbc(frame, xm, ym)
        la, lo = svbc_to_latlon(sx, sy)
        sx2, sy2 = latlon_to_svbc(la, lo)
        xm2, ym2 = svbc_to_m3(frame, sx2, sy2)
        max_inv_err = max(max_inv_err, math.hypot(xm2 - xm, ym2 - ym))

    # Puntos GPS de campo en M3 y SVBC
    gps_checks = []
    for p in GPS_FIELD_PHOTOS:
        sx, sy = latlon_to_svbc(p["lat"], p["lon"])
        xm, ym = svbc_to_m3(frame, sx, sy)
        gps_checks.append(
            {
                **p,
                "svbc_xy_m": round_pt((sx, sy), 2),
                "m3_xy_m": round_pt((xm, ym), 2),
            }
        )

    # Distancias libres de Área Deportiva respecto a cerca, pista, Patio SE y borde sur macro
    margin_fence_n_m = 46.5 - dep_bbox[3]
    margin_valla_negra_o_m = dep_bbox[0] - PORTON_PEATONAL_M["x_m"]
    margin_south_macro_min_m = min(
        dep_bbox[2] - south_edge_y_at_x(POLIGONO_MACRO_M, x) for x in (-94.0, -54.0, -14.0)
    )
    margin_south_macro_center_m = dep_bbox[2] - south_edge_y_at_x(POLIGONO_MACRO_M, -54.0)
    margin_north_track_edge_m = (29.5 - TRACK_WIDTH_TYP_M * 0.5) - dep_bbox[3]
    dist_north_track_axis_m = 29.5 - dep_bbox[3]
    gap_dep_to_patio_se_m = dep_bbox[0] - EDIFICIO_PATIO_SE_BBOX_M[1]
    recta_norte_libre = not polyline_hits_rect([(-48.0, 29.5), (95.0, 29.5)], dep_bbox)
    curva_sur_libre = not polyline_hits_rect(
        [(72.0, -28.0), (58.0, -32.0), (16.0, -34.0), (-42.0, -45.0), (-56.0, -44.0)],
        dep_bbox,
    )

    # Red vial real suavizada (Av. Aeropuerto + doble calzada SE + isla central + ramales)
    av_norte_smooth = catmull_rom_chain(AV_CALZADA_NORTE_CTRL_M, samples_per_seg=4, closed=False)
    av_sur_smooth = catmull_rom_chain(AV_CALZADA_SUR_CTRL_M, samples_per_seg=4, closed=False)
    av_isla_smooth = catmull_rom_chain(AV_ISLA_CENTRAL_CTRL_M, samples_per_seg=4, closed=False)
    av_ramal_dist_smooth = catmull_rom_chain(AV_RAMAL_DISTRIBUIDOR_CTRL_M, samples_per_seg=4, closed=False)
    av_ramal_so_smooth = catmull_rom_chain(AV_RAMAL_SO_CTRL_M, samples_per_seg=4, closed=False)
    av_norte_len_m = poly_length_m(av_norte_smooth)
    av_sur_len_m = poly_length_m(av_sur_smooth)
    overlap_road_dep = (
        polyline_hits_rect(av_norte_smooth, dep_bbox)
        or polyline_hits_rect(av_sur_smooth, dep_bbox)
        or polyline_hits_rect(av_ramal_dist_smooth, dep_bbox)
        or polyline_hits_rect(av_ramal_so_smooth, dep_bbox)
    )

    return {
        "origin_svbc": (ox, oy),
        "origin_latlon": (lat_c, lon_c),
        "com_int_corners_m3": com_int_corners_m3,
        "com_int_bbox": com_int_bbox,
        "com_ext_corners_m3": com_ext_corners_m3,
        "com_ext_bbox": com_ext_bbox,
        "com_canopy_m3": com_canopy_m3,
        "com_door_mid_m3": com_door_mid_m3,
        "dep_corners_m3": dep_corners_m3,
        "dep_bbox": dep_bbox,
        "dep_portal_mid_m3": dep_portal_mid_m3,
        "gap_x_com_int_to_dep": gap_x_com_int_to_dep,
        "gap_x_com_ext_to_dep": gap_x_com_ext_to_dep,
        "overlap_com_dep": overlap_com_dep,
        "overlap_dep_patio": overlap_dep_patio,
        "overlap_com_patio": overlap_com_patio,
        "overlap_dep_strip": overlap_dep_strip,
        "overlap_dep_track_nw": overlap_dep_track_nw,
        "overlap_road_dep": overlap_road_dep,
        "margin_fence_n_m": margin_fence_n_m,
        "margin_valla_negra_o_m": margin_valla_negra_o_m,
        "margin_south_macro_min_m": margin_south_macro_min_m,
        "margin_south_macro_center_m": margin_south_macro_center_m,
        "margin_north_track_edge_m": margin_north_track_edge_m,
        "dist_north_track_axis_m": dist_north_track_axis_m,
        "gap_dep_to_patio_se_m": gap_dep_to_patio_se_m,
        "recta_norte_libre": recta_norte_libre,
        "curva_sur_libre": curva_sur_libre,
        "macro_svbc": macro_svbc,
        "macro_svbc_bbox": macro_svbc_bbox,
        "macro_latlon": macro_latlon,
        "macro_area_m2": poly_area_m2(POLIGONO_MACRO_M),
        "parking_area_m2": poly_area_m2(ESTACIONAMIENTO_POLIGONO_M),
        "plaza_transicion_area_m2": (PLAZA_TRANSICION_BBOX_M[1] - PLAZA_TRANSICION_BBOX_M[0]) * (PLAZA_TRANSICION_BBOX_M[3] - PLAZA_TRANSICION_BBOX_M[2]),
        "track_outer_area_m2": poly_area_m2(TRACK_OUTER_POLY_M),
        "track_centerline_smooth": track_centerline_smooth,
        "track_centerline_len_m": poly_length_m(track_centerline_smooth),
        "av_norte_smooth": av_norte_smooth,
        "av_sur_smooth": av_sur_smooth,
        "av_isla_smooth": av_isla_smooth,
        "av_ramal_dist_smooth": av_ramal_dist_smooth,
        "av_ramal_so_smooth": av_ramal_so_smooth,
        "av_norte_len_m": av_norte_len_m,
        "av_sur_len_m": av_sur_len_m,
        "max_inv_err_m": max_inv_err,
        "gps_checks": gps_checks,
    }


def _draw_dep_subzones(
    dr: ImageDraw.ImageDraw,
    to_px: Callable[[float, float], tuple[float, float]],
    show_labels: bool = False,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont | None = None,
) -> None:
    colors = {
        "cancha_fiba_losa": ((25, 95, 225, 195), (255, 255, 255, 240)),
        "gradas_norte_1": ((215, 220, 230, 200), (30, 45, 70, 240)),
        "gradas_norte_2": ((215, 220, 230, 200), (30, 45, 70, 240)),
        "gradas_oeste": ((215, 220, 230, 200), (30, 45, 70, 240)),
        "caney_social": ((235, 168, 52, 210), (110, 60, 10, 240)),
    }
    for key, (fc, oc) in colors.items():
        x0, x1, y0, y1 = DEP_SUBZONES[key]["rect"]
        pts = [to_px(*local_to_parent(x, y, AREA_DEPORTIVA_POSE)) for x, y in bbox_to_poly(x0, x1, y0, y1)]
        dr.polygon(pts, fill=fc, outline=oc, width=2)
        if show_labels and font is not None:
            cx_m, cy_m = local_to_parent(0.5 * (x0 + x1), 0.5 * (y0 + y1), AREA_DEPORTIVA_POSE)
            fg = (255, 255, 255, 255) if key == "cancha_fiba_losa" else (15, 25, 40, 255)
            bg = (11, 40, 71, 210) if key == "cancha_fiba_losa" else (255, 255, 255, 215)
            draw_label_pill(dr, to_px(cx_m, cy_m), DEP_SUBZONES[key]["label"], font, fg=fg, bg=bg, border=oc, pad=(4, 2))

    # Rotonda paisajística Este
    rcx, rcy = DEP_SUBZONES["rotonda_este"]["center"]
    r_ext = DEP_SUBZONES["rotonda_este"]["r_ext"]
    cx_m, cy_m = local_to_parent(rcx, rcy, AREA_DEPORTIVA_POSE)
    p_c = to_px(cx_m, cy_m)
    p_r = to_px(cx_m + r_ext, cy_m)
    rpx = abs(p_r[0] - p_c[0])
    dr.ellipse([p_c[0] - rpx, p_c[1] - rpx, p_c[0] + rpx, p_c[1] + rpx], fill=(200, 175, 130, 190), outline=(255, 255, 255, 230), width=2)
    r_in = rpx * (DEP_SUBZONES["rotonda_este"]["r_int"] / r_ext)
    dr.ellipse([p_c[0] - r_in, p_c[1] - r_in, p_c[0] + r_in, p_c[1] + r_in], fill=(40, 145, 70, 220), outline=(255, 255, 255, 200), width=1)


def _draw_gps_markers(
    dr: ImageDraw.ImageDraw,
    frame: dict[str, Any],
    gps_checks: list[dict[str, Any]],
    to_px: Callable[[float, float], tuple[float, float]],
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    arrow_len_m: float = 20.0,
    filter_x: tuple[float, float] | None = None,
) -> None:
    for p in gps_checks:
        xm, ym = p["m3_xy_m"]
        if filter_x is not None and not (filter_x[0] <= xm <= filter_x[1]):
            continue
        sx, sy = p["svbc_xy_m"]
        hdg = math.radians(p["heading_deg"])
        len_m = min(arrow_len_m, 11.0) if p["id"] == "IMG_5868" else arrow_len_m
        sx2 = sx + len_m * math.sin(hdg)
        sy2 = sy + len_m * math.cos(hdg)
        xm2, ym2 = svbc_to_m3(frame, sx2, sy2)
        p0, p1 = to_px(xm, ym), to_px(xm2, ym2)
        draw_arrow(dr, p0, p1, (255, 65, 54, 255), width=3, head_len=10.0, head_w=6.0)
        r = 7
        dr.ellipse([p0[0] - r, p0[1] - r, p0[0] + r, p0[1] + r], fill=(255, 45, 40, 255), outline=(255, 255, 255, 255), width=2)
        dy_lbl = -22 if p["id"] in ("IMG_5868", "IMG_5870") else 18
        draw_label_pill(
            dr,
            (p0[0], p0[1] + dy_lbl),
            f"{p['id']} ({p['heading_deg']:.0f}°)",
            font,
            fg=(255, 255, 255, 255),
            bg=(155, 22, 22, 230),
            border=(255, 220, 220, 255),
            pad=(5, 2),
        )


def _draw_road_corridor(
    dr: ImageDraw.ImageDraw,
    to_px: Callable[[float, float], tuple[float, float]],
    ppm: float,
    metrics: dict[str, Any],
) -> None:
    """Dibuja la red vial real (Av. Aeropuerto, doble calzada SE, isla central, ramales y acceso)."""
    # Acceso vehicular abocinado
    dr.polygon(
        [to_px(*p) for p in AV_ACCESO_ESTACIONAMIENTO_POLY_M],
        fill=(50, 56, 66, 135),
        outline=(160, 225, 255, 235),
        width=2,
    )
    # Bandas de asfalto con ancho real escalado en píxeles
    road_specs = [
        (metrics["av_ramal_dist_smooth"], AV_RAMAL_DISTRIBUIDOR_WIDTH_M, (220, 228, 240, 200)),
        (metrics["av_ramal_so_smooth"], AV_RAMAL_SO_WIDTH_M, (220, 228, 240, 200)),
        (metrics["av_sur_smooth"], AV_CALZADA_SUR_WIDTH_M, (235, 240, 248, 220)),
        (metrics["av_norte_smooth"], AV_CALZADA_NORTE_WIDTH_M, (255, 228, 95, 225)),
    ]
    for pts, width_m, line_col in road_specs:
        px_pts = [to_px(*p) for p in pts]
        w_px = max(4, int(round(width_m * ppm)))
        dr.line(px_pts, fill=(38, 44, 54, 145), width=w_px, joint="curve")
        for i in range(0, len(px_pts) - 1, 2):
            dr.line([px_pts[i], px_pts[i + 1]], fill=line_col, width=2)

    # Isla central / mediana elevada (doble calzada SE)
    isla_px = [to_px(*p) for p in metrics["av_isla_smooth"]]
    isla_w = max(3, int(round(AV_ISLA_CENTRAL_WIDTH_M * ppm)))
    dr.line(isla_px, fill=(175, 225, 140, 220), width=isla_w, joint="curve")


def render_sheet_01_macro(
    out_path: Path,
    ortho_m3: Image.Image,
    z18_im: Image.Image,
    frame: dict[str, Any],
    metrics: dict[str, Any],
    latlon_to_ext: Callable[[float, float], tuple[float, float]],
    source_tag: str,
) -> Path:
    W, H = 3200, 2000
    HDR_H = 122
    MAP_X0, MAP_Y0 = 40, HDR_H + 22
    MAP_W, MAP_H = 3120, 1020
    # Rango de vista en marco local M3 (aspecto exacto MAP_W / MAP_H = 3.0588 -> 440 / 143.85 m)
    vx0, vx1 = -220.0, 220.0
    vy0, vy1 = -72.0, 71.85
    ppm = MAP_W / (vx1 - vx0)

    sheet = Image.new("RGBA", (W, H), (242, 245, 249, 255))
    dr_sheet = ImageDraw.Draw(sheet)
    draw_header_bar(
        dr_sheet,
        W,
        HDR_H,
        "MÓDULO M3 — ANÁLISIS SATELITAL Y UBICACIÓN MACRO-ZONA DEPORTIVA",
        "Fase 1 · Contrato espacial georreferenciado respecto al origen SVBC (Terminal_2: 10.107926° N, -64.685611° W) · Pista/Óvalo + Estacionamiento + Área Deportiva 80×40 m + Comedor 15.45×9.95 m",
        "FASE 1 · REVISIÓN EQUIPO",
    )

    # Recortar ortofoto calibrada M3 al viewport exacto
    ow, oh = ortho_m3.size
    cu0 = (vx0 - ORTHO_M3_X_MIN) / (ORTHO_M3_X_MAX - ORTHO_M3_X_MIN) * ow
    cu1 = (vx1 - ORTHO_M3_X_MIN) / (ORTHO_M3_X_MAX - ORTHO_M3_X_MIN) * ow
    cv0 = (ORTHO_M3_Y_MAX - vy1) / (ORTHO_M3_Y_MAX - ORTHO_M3_Y_MIN) * oh
    cv1 = (ORTHO_M3_Y_MAX - vy0) / (ORTHO_M3_Y_MAX - ORTHO_M3_Y_MIN) * oh
    map_bg = ortho_m3.crop((int(round(cu0)), int(round(cv0)), int(round(cu1)), int(round(cv1)))).resize((MAP_W, MAP_H), Image.Resampling.BICUBIC).convert("RGBA")

    ov = Image.new("RGBA", (MAP_W, MAP_H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)

    def to_px(xm: float, ym: float) -> tuple[float, float]:
        return (xm - vx0) / (vx1 - vx0) * MAP_W, (vy1 - ym) / (vy1 - vy0) * MAP_H

    f_grid = load_font(15, bold=True)
    f_lbl_s = load_font(14, bold=True)
    f_lbl_m = load_font(17, bold=True)
    f_lbl_l = load_font(20, bold=True)

    # Grilla métrica M3 (menor 20 m, mayor 50 m)
    for x in range(-220, 221, 10):
        px, _ = to_px(float(x), 0.0)
        if x % 50 == 0:
            dr.line([(px, 0), (px, MAP_H)], fill=(255, 255, 160, 125), width=2)
            dr.text((px + 4, 6), f"X={x:+d}m", font=f_grid, fill=(255, 245, 140, 235))
            dr.text((px + 4, MAP_H - 22), f"X={x:+d}m", font=f_grid, fill=(255, 245, 140, 235))
        elif x % 20 == 0:
            dr.line([(px, 0), (px, MAP_H)], fill=(255, 255, 255, 52), width=1)
    for y in range(-70, 71, 10):
        _, py = to_px(0.0, float(y))
        if y % 20 == 0:
            dr.line([(0, py), (MAP_W, py)], fill=(150, 240, 255, 100), width=1 if y != 0 else 2)
            dr.text((6, py + 2), f"Y={y:+d}m", font=f_grid, fill=(160, 245, 255, 235))

    # Contexto exterior etiquetado (HANAGARES_1 / Av. Aeropuerto)
    draw_label_pill(dr, to_px(-20.0, 61.0), "LÍMITE AEROPUERTO SVBC  ·  PLATAFORMA Y HANGARES (HANAGARES_1)", f_lbl_m, fg=(255, 255, 255, 255), bg=(30, 38, 48, 210), border=(255, 230, 120, 220))
    draw_label_pill(dr, to_px(142.0, -56.0), "AV. AEROPUERTO (DOBLE CALZADA SE / CORREDOR VIAL)", f_lbl_m, fg=(255, 255, 255, 255), bg=(30, 38, 48, 215), border=(210, 220, 235, 225))

    # 0. Red vial real (Av. Aeropuerto, doble calzada SE, isla central, ramales y acceso)
    _draw_road_corridor(dr, to_px, ppm, metrics)

    # 1. Polígono macro-zona (amarillo)
    dr.polygon([to_px(*p) for p in POLIGONO_MACRO_M], fill=(255, 220, 40, 24), outline=(255, 225, 0, 255), width=5)

    # 2. Estacionamiento y plaza de transición (cian)
    dr.polygon([to_px(*p) for p in ESTACIONAMIENTO_POLIGONO_M], fill=(0, 175, 255, 58), outline=(0, 225, 255, 240), width=3)
    dr.polygon([to_px(*p) for p in bbox_to_poly(*PLAZA_TRANSICION_BBOX_M)], fill=(0, 195, 230, 38), outline=(110, 235, 255, 220), width=2)

    # 3. Edificios existentes (galería comercial y edificio patio SE)
    dr.polygon([to_px(*p) for p in bbox_to_poly(*GALERIA_COMERCIAL_BBOX_M)], fill=(195, 200, 210, 58), outline=(245, 245, 250, 235), width=2)
    dr.polygon([to_px(*p) for p in bbox_to_poly(*EDIFICIO_PATIO_SE_BBOX_M)], fill=(185, 145, 95, 68), outline=(245, 205, 150, 235), width=2)
    dr.polygon([to_px(*p) for p in bbox_to_poly(*TRACK_SHED_BBOX_M)], fill=(230, 230, 235, 110), outline=(255, 255, 255, 230), width=2)

    # 4. Pista de carreras / Kartódromo (naranja)
    dr.polygon([to_px(*p) for p in TRACK_OUTER_POLY_M], fill=(255, 140, 0, 36), outline=(255, 165, 0, 245), width=4)
    dr.line([to_px(*p) for p in metrics["track_centerline_smooth"]], fill=(255, 205, 60, 230), width=6, joint="curve")
    dr.line([to_px(*p) for p in TRACK_PIT_LANE_M], fill=(255, 165, 40, 215), width=4)
    dr.line([to_px(*p) for p in TRACK_INNER_LINK_M], fill=(255, 205, 60, 200), width=4)
    dr.line([to_px(*p) for p in TRACK_CROSSOVER_2_M], fill=(255, 205, 60, 200), width=4)

    # 5. Valla de postes negros y portón peatonal
    draw_dashed_line(dr, to_px(*VALLA_NEGRA_SEGMENTO_M[0]), to_px(*VALLA_NEGRA_SEGMENTO_M[1]), fill=(255, 255, 255, 245), width=3, dash=9, gap=6)

    # 6. Área Deportiva 80×40 m (verde esmeralda) + sub-zonas reales + Portal Principal
    dr.polygon([to_px(*p) for p in metrics["dep_corners_m3"]], fill=(20, 210, 105, 88), outline=(65, 255, 145, 255), width=5)
    dr.line([to_px(-94.0, -8.0), to_px(-94.0, -4.0)], fill=(255, 230, 60, 255), width=6)
    _draw_dep_subzones(dr, to_px, show_labels=False)

    # 7. Comedor 15.45×9.95 m (magenta/rojo) + alero terracota + flecha acceso
    dr.polygon([to_px(*p) for p in metrics["com_canopy_m3"]], fill=(230, 110, 50, 150), outline=(255, 190, 120, 255), width=2)
    dr.polygon([to_px(*p) for p in metrics["com_int_corners_m3"]], fill=(225, 35, 85, 165), outline=(255, 100, 145, 255), width=4)
    dm = metrics["com_door_mid_m3"]
    draw_arrow(dr, to_px(dm[0], dm[1]), to_px(dm[0], dm[1] - 7.5), (255, 245, 120, 255), width=4, head_len=11, head_w=6)

    # Origen local M3 (0, 0)
    po = to_px(0.0, 0.0)
    dr.line([(po[0] - 14, po[1]), (po[0] + 14, po[1])], fill=(255, 255, 255, 255), width=3)
    dr.line([(po[0], po[1] - 14), (po[0], po[1] + 14)], fill=(255, 255, 255, 255), width=3)
    dr.ellipse([po[0] - 6, po[1] - 6, po[0] + 6, po[1] + 6], fill=(255, 225, 0, 255), outline=(11, 40, 71, 255), width=2)

    # Cotas principales y etiquetas limpias sin solape
    draw_dim_arrow(dr, to_px(-206.0, 51.0), to_px(206.0, 51.0), "Largo macro-zona ≈ 412.0 m", f_lbl_m, color=(255, 230, 60, 255), offset=(0.0, -14.0))
    draw_dim_arrow(dr, to_px(-94.0, -25.0), to_px(-14.0, -25.0), "80.00 m", f_lbl_s, color=(80, 255, 155, 255), bg=(10, 65, 35, 235), offset=(0.0, 15.0))
    draw_dim_arrow(dr, to_px(-134.05, 27.0), to_px(-94.0, 27.0), "Libre 40.05 m", f_lbl_s, color=(255, 255, 255, 255), bg=(11, 40, 71, 230), offset=(0.0, -17.0))

    draw_label_pill(dr, to_px(-139.0, 41.5), "COMEDOR IUAC\n15.45 × 9.95 m (153.72 m²)", f_lbl_s, fg=(255, 255, 255, 255), bg=(155, 18, 60, 240), border=(255, 160, 190, 255))
    draw_label_pill(dr, to_px(-180.0, 27.5), "GALERÍA\nCOMERCIAL", f_lbl_s, fg=(255, 255, 255, 255), bg=(45, 55, 70, 215), border=(225, 230, 240, 220))
    draw_label_pill(dr, to_px(-162.0, -2.0), f"ESTACIONAMIENTO\n≈ {metrics['parking_area_m2']:,.0f} m²", f_lbl_m, fg=(255, 255, 255, 255), bg=(0, 88, 130, 230), border=(110, 235, 255, 255))
    draw_label_pill(dr, to_px(-117.0, -17.0), "EDIFICIO\nPATIO SE", f_lbl_s, fg=(255, 255, 255, 255), bg=(95, 65, 30, 225), border=(240, 200, 150, 230))
    draw_label_pill(dr, to_px(-54.0, 22.8), "ÁREA DEPORTIVA 80×40 m (3,200 m²) — CENTRADA EN FRANJA", f_lbl_s, fg=(255, 255, 255, 255), bg=(12, 95, 50, 240), border=(100, 255, 165, 255))
    draw_label_pill(dr, to_px(108.0, -22.0), f"PISTA DE CARRERAS / KARTÓDROMO\nEnvolvente ≈ {metrics['track_outer_area_m2']:,.0f} m²  ·  Eje ≈ {metrics['track_centerline_len_m']:,.0f} m", f_lbl_m, fg=(255, 255, 255, 255), bg=(135, 65, 5, 235), border=(255, 195, 80, 255))
    draw_label_pill(dr, to_px(37.5, 49.0), "Cobertizo blanco", f_lbl_s, fg=(240, 245, 255, 255), bg=(45, 55, 70, 205), border=(230, 235, 245, 220))
    draw_label_pill(dr, to_px(0.0, -11.0), "O(0,0) M3", f_lbl_s, fg=(11, 40, 71, 255), bg=(255, 228, 80, 240), border=(11, 40, 71, 255), pad=(5, 2))

    # Puntos GPS de campo
    _draw_gps_markers(dr, frame, metrics["gps_checks"], to_px, load_font(12, bold=True), arrow_len_m=18.0)

    # Rosa de los vientos (Norte real en coords de imagen: +u = +X_m3 az 12.47°, -v = +Y_m3 az 282.47°)
    az_r = math.radians(AXIS_AZIMUTH_DEG)
    north_img_ang = math.atan2(-math.sin(az_r), math.cos(az_r))
    draw_north_rose(dr, MAP_W - 88, 92, 52, north_img_ang, load_font(18, bold=True), load_font(13, bold=True))

    # Barra de escala (100 m)
    draw_scale_bar(dr, 32, MAP_H - 58, ppm, total_m=100, step_m=25, font=load_font(14, bold=True))

    # Componer mapa dentro de la lámina
    map_comp = Image.alpha_composite(map_bg, ov)
    sheet.paste(map_comp, (MAP_X0, MAP_Y0))
    dr_sheet.rectangle([MAP_X0 - 2, MAP_Y0 - 2, MAP_X0 + MAP_W + 2, MAP_Y0 + MAP_H + 2], outline=(11, 40, 71, 255), width=4)

    # ==========================================================================
    # PANEL INFERIOR — 4 TARJETAS TÉCNICAS SIN SOLAPE
    # ==========================================================================
    BOT_Y0 = MAP_Y0 + MAP_H + 24
    BOT_H = H - BOT_Y0 - 28
    cards = [
        (40, 620, "1. LEYENDA DE CAPAS Y TRAZADOS"),
        (680, 790, "2. GEORREFERENCIACIÓN Y MÉTRICAS (SVBC)"),
        (1490, 910, "3. POSES LOCALES M3 Y AUDITORÍA DE SOLAPES"),
        (2420, 740, "4. CONTEXTO SVBC (ORIGEN TERMINAL_2)"),
    ]
    f_card_t = load_font(18, bold=True)
    f_body = load_font(15, bold=False)
    f_body_b = load_font(15, bold=True)

    for cx, cw, ctitle in cards:
        dr_sheet.rounded_rectangle([cx, BOT_Y0, cx + cw, BOT_Y0 + BOT_H], radius=10, fill=(255, 255, 255, 255), outline=(11, 40, 71, 255), width=2)
        dr_sheet.rectangle([cx + 2, BOT_Y0 + 2, cx + cw - 2, BOT_Y0 + 46], fill=(11, 40, 71, 255))
        dr_sheet.text((cx + 18, BOT_Y0 + 13), ctitle, font=f_card_t, fill=(255, 255, 255, 255))

    # Tarjeta 1: Leyenda
    legend_items = [
        ((255, 225, 0), "Polígono Macro-Zona M3 (412.0 × 94.5 m)"),
        ((0, 195, 255), "Estacionamiento principal y plaza de transición"),
        ((255, 165, 0), "Pista / Óvalo de Karting (envolvente y eje)"),
        ((20, 210, 105), "Área Deportiva 80.00 × 40.00 m (FIBA+Gradas+Caney)"),
        ((225, 35, 85), "Comedor IUAC 15.45 × 9.95 m (+ alero terracota)"),
        ((60, 68, 80), "Av. Aeropuerto + Doble Calzada SE + Acceso Vehicular"),
        ((200, 205, 215), "Galería Comercial existente (104.0 × 16.0 m)"),
        ((185, 145, 95), "Edificio Patio SE existente (32.0 × 31.5 m)"),
        ((255, 45, 40), "Fotos de campo GPS (IMG_5860..5870) + rumbo"),
        ((255, 255, 255), "Valla negra perimetral + portón peatonal (línea punteada)"),
    ]
    ly = BOT_Y0 + 66
    for rgb, txt in legend_items:
        dr_sheet.rectangle([62, ly + 2, 92, ly + 22], fill=rgb, outline=(30, 40, 55), width=2)
        dr_sheet.text((106, ly + 2), txt, font=f_body, fill=(25, 35, 50))
        ly += 40
    dr_sheet.text((62, BOT_Y0 + BOT_H - 125), "FUENTE SATELITAL:", font=f_body_b, fill=(11, 40, 71))
    dr_sheet.text((62, BOT_Y0 + BOT_H - 101), source_tag, font=f_body, fill=(45, 55, 70))
    dr_sheet.text((62, BOT_Y0 + BOT_H - 72), "Nota: al ejecutar con red externa (--zoom 20), el script", font=f_body, fill=(75, 85, 100))
    dr_sheet.text((62, BOT_Y0 + BOT_H - 50), "reemplaza automáticamente la base por teselas z=20.", font=f_body, fill=(75, 85, 100))

    # Tarjeta 2: Georreferenciación y métricas
    ox, oy = metrics["origin_svbc"]
    lat_c, lon_c = metrics["origin_latlon"]
    rows_2 = [
        ("Origen SVBC (0,0)", "Terminal_2 · 10.107926° N, -64.685611° W"),
        ("Elevación aeropuerto", f"{AIRPORT_ELEV_M:.2f} m sobre el nivel del mar"),
        ("Origen local M3 (0,0)", f"lat={lat_c:.6f}°, lon={lon_c:.6f}°"),
        ("Anclaje SVBC (E, N, Z)", f"({ox:.2f} m, {oy:.2f} m, 0.00 m)"),
        ("Azimut eje +X_m3", f"{AXIS_AZIMUTH_DEG:.2f}° NNE (paralelo Pista 02/20)"),
        ("Rotación Blender Z", f"+{ROT_Z_M3_TO_SVBC_DEG:.2f}° (M3 local → SVBC)"),
        ("Error máx. inversión", f"{metrics['max_inv_err_m'] * 1000:.4f} mm (WGS84 ↔ SVBC ↔ M3)"),
        ("Área Macro-Zona", f"{metrics['macro_area_m2']:,.1f} m² (412.0 × 94.5 m)"),
        ("Estacionamiento", f"{metrics['parking_area_m2']:,.1f} m² (+ plaza {metrics['plaza_transicion_area_m2']:,.0f} m²)"),
        ("Pista / Kartódromo", f"{metrics['track_outer_area_m2']:,.1f} m² (eje ≈ {metrics['track_centerline_len_m']:,.0f} m)"),
        ("Av. Aeropuerto", f"N: {metrics['av_norte_len_m']:,.0f} m · S: {metrics['av_sur_len_m']:,.0f} m + 2 ramales"),
        ("Área Deportiva (mód.)", "3,200.0 m² (80.00 × 40.00 m)"),
        ("Comedor IUAC (mód.)", "153.72 m² (15.45 × 9.95 m interior)"),
    ]
    ry = BOT_Y0 + 60
    for i, (k, v) in enumerate(rows_2):
        if i % 2 == 0:
            dr_sheet.rectangle([692, ry - 3, 1458, ry + 29], fill=(242, 246, 251))
        dr_sheet.text((702, ry + 2), k, font=f_body_b, fill=(11, 40, 71))
        dr_sheet.text((942, ry + 2), v, font=f_body, fill=(30, 40, 55))
        ry += 38
    # Footer card 2
    dr_sheet.text((702, BOT_Y0 + BOT_H - 52), "Contrato JSON: 04_Trabajo en equipo/M3_Macro_Zona_Deportiva_Comedor/analisis_espacial_m3.json", font=load_font(12, bold=False), fill=(90, 100, 115))

    # Tarjeta 3: Poses y auditoría
    db = metrics["dep_bbox"]
    sy = BOT_Y0 + 64
    dr_sheet.text((1514, sy), "ÁREA DEPORTIVA (escena_area_deportiva_colab.blend):", font=f_body_b, fill=(12, 105, 55))
    dr_sheet.text((1514, sy + 24), f"  pose_local = (x={AREA_DEPORTIVA_POSE['x']:.2f}, y={AREA_DEPORTIVA_POSE['y']:.2f}, z={AREA_DEPORTIVA_POSE['z']:.2f}, rot_z={AREA_DEPORTIVA_POSE['rot_z_deg']:.1f}°)", font=f_body, fill=(25, 35, 50))
    dr_sheet.text((1514, sy + 46), f"  bbox M3: X ∈ [{db[0]:.2f}, {db[1]:.2f}] · Y ∈ [{db[2]:.2f}, {db[3]:.2f}]", font=f_body, fill=(25, 35, 50))
    dr_sheet.text((1514, sy + 68), f"  margen cerca aeropuerto (N): {metrics['margin_fence_n_m']:.1f} m · distancia portón (O): {metrics['margin_valla_negra_o_m']:.1f} m", font=f_body, fill=(25, 35, 50))

    sy += 108
    dr_sheet.text((1514, sy), "COMEDOR IUAC (escena_comedor.blend):", font=f_body_b, fill=(165, 22, 65))
    dr_sheet.text((1514, sy + 24), "  pose_local = (x=-144.00, y=35.00, z=0.00, rot_z=-90.0°)", font=f_body, fill=(25, 35, 50))
    dr_sheet.text((1514, sy + 46), "  bbox int. M3: X ∈ [-144.00, -134.05] · Y ∈ [19.55, 35.00]", font=f_body, fill=(25, 35, 50))
    dr_sheet.text((1514, sy + 68), "  fachada y acceso doble orientados a -Y_m3 (estacionamiento, az 102.5°)", font=f_body, fill=(25, 35, 50))

    sy += 110
    dr_sheet.text((1514, sy), "AUDITORÍA DE NO SOLAPAMIENTO:", font=f_body_b, fill=(11, 40, 71))
    checks = [
        (not metrics["overlap_com_dep"], f"Comedor vs Área Deportiva: OK (separación libre {metrics['gap_x_com_int_to_dep']:.2f} m)"),
        (not metrics["overlap_dep_patio"], "Área Deportiva vs Edificio Patio SE: OK (sin cruce)"),
        (not metrics["overlap_dep_strip"], "Área Deportiva vs Galería Comercial: OK (sin cruce)"),
        (False, "ALERTA PISTA/ÓVALO: tramo centro-oeste interior bajo parcela (N y S libres)"),
    ]
    cy = sy + 28
    for ok, msg in checks:
        col = (20, 145, 70) if ok else (210, 115, 10)
        mark = "✔" if ok else "▲"
        dr_sheet.text((1520, cy), f"{mark}  {msg}", font=f_body_b if not ok else f_body, fill=col)
        cy += 30

    # Recuadro de decisión para confirmación Fase 1
    dr_sheet.rounded_rectangle([1512, BOT_Y0 + BOT_H - 126, 2378, BOT_Y0 + BOT_H - 22], radius=8, fill=(255, 247, 225), outline=(215, 140, 15), width=2)
    dr_sheet.text((1528, BOT_Y0 + BOT_H - 114), "DECISIÓN REQUERIDA ANTES DE FASE 2:", font=f_body_b, fill=(145, 80, 0))
    dr_sheet.text((1528, BOT_Y0 + BOT_H - 88), f"Parcela 80×40 m centrada a {metrics['margin_fence_n_m']:.1f} m de los hangares (recta norte y", font=f_body, fill=(55, 45, 25))
    dr_sheet.text((1528, BOT_Y0 + BOT_H - 66), "curva sur de la pista quedan libres; ocupa solo el tramo centro-oeste", font=f_body, fill=(55, 45, 25))
    dr_sheet.text((1528, BOT_Y0 + BOT_H - 44), "interior del kartódromo). Confirmar esta ubicación para pasar a Fase 2.", font=f_body, fill=(55, 45, 25))

    # Tarjeta 4: Mini-mapa SVBC contexto (North-Up)
    mm_x0, mm_y0, mm_w, mm_h = 2444, BOT_Y0 + 62, 692, BOT_H - 102
    sxmin, sxmax, symin, symax = -160.0, 500.0, -180.0, 620.0
    mm_bg = warp_z18_to_svbc_northup(z18_im, latlon_to_ext, sxmin, sxmax, symin, symax, mm_w, mm_h).convert("RGBA")
    mm_ov = Image.new("RGBA", (mm_w, mm_h), (0, 0, 0, 0))
    mdr = ImageDraw.Draw(mm_ov)

    def m_to_px(sx: float, sy: float) -> tuple[float, float]:
        return (sx - sxmin) / (sxmax - sxmin) * mm_w, (symax - sy) / (symax - symin) * mm_h

    # Terminal_2 (0,0) y HANAGARES_1
    empalme = load_empalme()
    ed = empalme["sistema_coordenadas_mapa_svbc"]["edificios_clave_bounds_m"]
    for name, col, lbl in [
        ("Terminal_2", (255, 80, 80), "Terminal_2\nIUAC (0,0)"),
        ("HANAGARES_1", (120, 210, 255), "HANAGARES_1"),
    ]:
        b = ed[name]
        pts = [m_to_px(*p) for p in bbox_to_poly(b["min"][0], b["max"][0], b["min"][1], b["max"][1])]
        mdr.polygon(pts, fill=col + (55,), outline=col + (240,), width=2)
        cpx = m_to_px(b["center"][0], b["center"][1])
        draw_label_pill(mdr, cpx, lbl, load_font(11, bold=True), bg=(11, 40, 71, 215), border=col + (255,), pad=(4, 2))

    # Macro-zona M3
    mdr.polygon([m_to_px(*p) for p in metrics["macro_svbc"]], fill=(255, 225, 0, 70), outline=(255, 230, 0, 255), width=3)
    draw_label_pill(mdr, m_to_px(ox + 15.0, oy - 35.0), "RESERVA M3\n(Norte-arriba)", load_font(12, bold=True), bg=(135, 95, 0, 235), border=(255, 235, 110, 255), pad=(4, 2))
    mdr.ellipse([m_to_px(0, 0)[0] - 5, m_to_px(0, 0)[1] - 5, m_to_px(0, 0)[0] + 5, m_to_px(0, 0)[1] + 5], fill=(255, 50, 50, 255), outline=(255, 255, 255, 255), width=2)

    sheet.paste(Image.alpha_composite(mm_bg, mm_ov), (mm_x0, mm_y0))
    dr_sheet.rectangle([mm_x0 - 1, mm_y0 - 1, mm_x0 + mm_w + 1, mm_y0 + mm_h + 1], outline=(11, 40, 71), width=2)
    dr_sheet.text((mm_x0 + 4, mm_y0 + mm_h + 8), "SVBC Norte-arriba · E∈[-160, +500] m · N∈[-180, +620] m", font=load_font(12, bold=False), fill=(70, 80, 95))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(str(out_path), "PNG", optimize=True)
    return out_path


def render_sheet_02_detail(
    out_path: Path,
    ortho_m3: Image.Image,
    frame: dict[str, Any],
    metrics: dict[str, Any],
    source_tag: str,
) -> Path:
    W, H = 2400, 1500
    HDR_H = 114
    MAP_X0, MAP_Y0 = 40, HDR_H + 20
    MAP_W, MAP_H = 2320, 1100
    # Zoom métrico: 210 m x 99.57 m -> ~11.05 px/m (incluye Av. Aeropuerto y acceso vehicular)
    vx0, vx1 = -215.0, -5.0
    vy0, vy1 = -52.0, 47.57
    ppm = MAP_W / (vx1 - vx0)

    sheet = Image.new("RGBA", (W, H), (242, 245, 249, 255))
    dr_sheet = ImageDraw.Draw(sheet)
    draw_header_bar(
        dr_sheet,
        W,
        HDR_H,
        "DETALLE MÉTRICO — COMEDOR, ESTACIONAMIENTO Y ACCESO AL ÁREA DEPORTIVA",
        "Acercamiento en marco local M3 (grilla 5 m / 10 m) · Verificación de empalme peatonal Comedor → Portón (IMG_5862) → Portal Principal 80×40 m",
        "ZOOM 11 px/m · M3",
    )

    ow, oh = ortho_m3.size
    cu0 = (vx0 - ORTHO_M3_X_MIN) / (ORTHO_M3_X_MAX - ORTHO_M3_X_MIN) * ow
    cu1 = (vx1 - ORTHO_M3_X_MIN) / (ORTHO_M3_X_MAX - ORTHO_M3_X_MIN) * ow
    cv0 = (ORTHO_M3_Y_MAX - vy1) / (ORTHO_M3_Y_MAX - ORTHO_M3_Y_MIN) * oh
    cv1 = (ORTHO_M3_Y_MAX - vy0) / (ORTHO_M3_Y_MAX - ORTHO_M3_Y_MIN) * oh
    map_bg = ortho_m3.crop((int(round(cu0)), int(round(cv0)), int(round(cu1)), int(round(cv1)))).resize((MAP_W, MAP_H), Image.Resampling.BICUBIC).convert("RGBA")
    ov = Image.new("RGBA", (MAP_W, MAP_H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)

    def to_px(xm: float, ym: float) -> tuple[float, float]:
        return (xm - vx0) / (vx1 - vx0) * MAP_W, (vy1 - ym) / (vy1 - vy0) * MAP_H

    f_grid = load_font(14, bold=True)
    f_lbl_s = load_font(13, bold=True)
    f_lbl_m = load_font(16, bold=True)

    # Grilla fina 5 m / 10 m
    for x in range(-215, -4, 5):
        px, _ = to_px(float(x), 0.0)
        if x % 20 == 0:
            dr.line([(px, 0), (px, MAP_H)], fill=(255, 255, 130, 145), width=2)
            dr.text((px + 3, 6), f"X={x:+d}", font=f_grid, fill=(255, 245, 120, 245))
            dr.text((px + 3, MAP_H - 22), f"X={x:+d}", font=f_grid, fill=(255, 245, 120, 245))
        elif x % 10 == 0:
            dr.line([(px, 0), (px, MAP_H)], fill=(255, 255, 255, 70), width=1)
        else:
            dr.line([(px, 0), (px, MAP_H)], fill=(255, 255, 255, 30), width=1)
    for y in range(-50, 48, 5):
        _, py = to_px(0.0, float(y))
        if y % 10 == 0:
            dr.line([(0, py), (MAP_W, py)], fill=(150, 240, 255, 120), width=1 if y != 0 else 2)
            dr.text((6, py + 2), f"Y={y:+d}", font=f_grid, fill=(160, 245, 255, 245))
        else:
            dr.line([(0, py), (MAP_W, py)], fill=(255, 255, 255, 30), width=1)

    # Red vial real (Av. Aeropuerto y acceso vehicular)
    _draw_road_corridor(dr, to_px, ppm, metrics)

    # Capas base
    dr.polygon([to_px(*p) for p in ESTACIONAMIENTO_POLIGONO_M], fill=(0, 175, 255, 58), outline=(0, 225, 255, 245), width=3)
    dr.polygon([to_px(*p) for p in bbox_to_poly(*PLAZA_TRANSICION_BBOX_M)], fill=(0, 195, 230, 40), outline=(120, 235, 255, 225), width=2)
    dr.polygon([to_px(*p) for p in bbox_to_poly(*GALERIA_COMERCIAL_BBOX_M)], fill=(200, 205, 215, 55), outline=(245, 245, 250, 240), width=3)
    dr.polygon([to_px(*p) for p in bbox_to_poly(*EDIFICIO_PATIO_SE_BBOX_M)], fill=(185, 145, 95, 65), outline=(245, 205, 150, 240), width=3)

    # Pista / Kartódromo visible a la derecha
    dr.polygon([to_px(*p) for p in TRACK_OUTER_POLY_M], fill=(255, 140, 0, 38), outline=(255, 165, 0, 240), width=3)
    dr.line([to_px(*p) for p in metrics["track_centerline_smooth"]], fill=(255, 205, 60, 220), width=8, joint="curve")
    dr.line([to_px(*p) for p in TRACK_PIT_LANE_M], fill=(255, 165, 40, 215), width=5)
    dr.line([to_px(*p) for p in TRACK_CROSSOVER_2_M], fill=(255, 205, 60, 200), width=4)

    # Valla negra y portón peatonal
    draw_dashed_line(dr, to_px(-97.5, -38.0), to_px(-97.5, 11.0), fill=(255, 255, 255, 245), width=4, dash=9, gap=6)
    draw_dashed_line(dr, to_px(-97.5, 16.0), to_px(-97.5, 45.0), fill=(255, 255, 255, 245), width=4, dash=9, gap=6)
    dr.line([to_px(-97.5, 11.0), to_px(-97.5, 16.0)], fill=(255, 230, 60, 255), width=7)

    # Área Deportiva + subzonas con etiquetas + Portal Principal
    dr.polygon([to_px(*p) for p in metrics["dep_corners_m3"]], fill=(20, 210, 105, 86), outline=(70, 255, 150, 255), width=5)
    dr.line([to_px(-94.0, -8.0), to_px(-94.0, -4.0)], fill=(255, 230, 60, 255), width=7)
    _draw_dep_subzones(dr, to_px, show_labels=True, font=load_font(12, bold=True))

    # Resaltar zona de solape centro-oeste con la pista
    dr.line([to_px(-73.5, -20.0), to_px(-73.5, 16.0)], fill=(255, 90, 30, 255), width=6)
    draw_label_pill(dr, to_px(-52.0, -26.5), "▲ Tramo centro-oeste del kartódromo bajo parcela 80×40 m; recta N y curva S libres", load_font(12, bold=True), fg=(255, 255, 255, 255), bg=(180, 60, 10, 235), border=(255, 210, 120, 255))

    # Acceso vehicular desde Av. Aeropuerto
    draw_arrow(dr, to_px(-158.0, -49.5), to_px(-158.0, -31.0), (0, 235, 255, 255), width=5, head_len=14, head_w=8)
    draw_label_pill(dr, to_px(-141.5, -42.0), "Acceso vehicular\nAv. Aeropuerto (~10 m)", f_lbl_s, bg=(0, 88, 130, 235), border=(120, 235, 255, 255))

    # Comedor + exterior + alero + acceso doble
    dr.polygon([to_px(*p) for p in metrics["com_canopy_m3"]], fill=(235, 115, 48, 175), outline=(255, 210, 145, 255), width=2)
    dr.polygon([to_px(*p) for p in metrics["com_ext_corners_m3"]], fill=(225, 35, 85, 165), outline=(255, 255, 255, 240), width=2)
    dr.polygon([to_px(*p) for p in metrics["com_int_corners_m3"]], fill=(225, 35, 85, 175), outline=(255, 115, 155, 255), width=3)
    dm = metrics["com_door_mid_m3"]
    draw_arrow(dr, to_px(dm[0], dm[1]), to_px(dm[0], dm[1] - 6.0), (255, 240, 100, 255), width=4, head_len=12, head_w=6)

    # Recorrido peatonal sugerido Comedor -> Portón -> Portal Área Deportiva
    pm = metrics["dep_portal_mid_m3"]
    route = [(dm[0], dm[1] - 6.0), (-118.0, 13.5), (-97.5, 13.5), (-95.75, 13.5), (-95.75, pm[1]), (pm[0], pm[1])]
    route_len_m = poly_length_m(route)
    for i in range(len(route) - 1):
        draw_dashed_line(dr, to_px(*route[i]), to_px(*route[i + 1]), fill=(255, 235, 65, 255), width=4, dash=12, gap=7)
    draw_arrow(dr, to_px(-95.75, pm[1]), to_px(pm[0], pm[1]), (255, 235, 65, 255), width=4, head_len=12, head_w=6)

    # Línea de referencia vertical tenue desde borde oeste parcela hasta cota 40.05 m libres
    draw_dashed_line(dr, to_px(-94.0, 20.0), to_px(-94.0, 42.5), fill=(255, 255, 255, 155), width=2, dash=6, gap=6)

    # Cotas y rótulos limpios
    draw_dim_arrow(dr, to_px(-144.0, 38.0), to_px(-134.05, 38.0), "9.95 m", f_lbl_s, color=(255, 140, 170, 255), bg=(155, 18, 60, 235), offset=(0.0, -14.0))
    draw_dim_arrow(dr, to_px(-147.8, 19.55), to_px(-147.8, 35.0), "15.45 m", f_lbl_s, color=(255, 140, 170, 255), bg=(155, 18, 60, 235), offset=(-34.0, 0.0))
    draw_dim_arrow(dr, to_px(-134.05, 41.5), to_px(-94.0, 41.5), "40.05 m libres", f_lbl_s, color=(255, 255, 255, 255), bg=(11, 40, 71, 235), offset=(0.0, -15.0))
    draw_dim_arrow(dr, to_px(-94.0, 24.0), to_px(-14.0, 24.0), "Parcela Área Deportiva: 80.00 m", f_lbl_m, color=(90, 255, 165, 255), bg=(12, 95, 50, 235), offset=(0.0, -16.0))
    draw_dim_arrow(dr, to_px(-11.0, -20.0), to_px(-11.0, 20.0), "40.00 m", f_lbl_s, color=(90, 255, 165, 255), bg=(12, 95, 50, 235), offset=(0.0, 0.0))

    draw_label_pill(dr, to_px(-139.0, 27.3), "COMEDOR\nIUAC\n15.45×9.95", f_lbl_s, bg=(155, 18, 60, 235), border=(255, 165, 195, 255))
    draw_label_pill(dr, to_px(-175.0, 27.5), "GALERÍA COMERCIAL\n(104.0 × 16.0 m)", f_lbl_m, bg=(45, 55, 70, 220), border=(225, 230, 240, 220))
    draw_label_pill(dr, to_px(-174.0, 1.0), f"ESTACIONAMIENTO PRINCIPAL\n≈ {metrics['parking_area_m2']:,.0f} m² (losa de concreto)", f_lbl_m, bg=(0, 88, 130, 230), border=(110, 235, 255, 255))
    draw_label_pill(dr, to_px(-117.0, -17.0), "EDIFICIO PATIO SE\n32.0 × 31.5 m", f_lbl_m, bg=(95, 65, 30, 225), border=(240, 200, 150, 230))
    draw_label_pill(dr, to_px(-104.0, 14.8), "Portón\npeatonal", f_lbl_s, bg=(120, 95, 0, 235), border=(255, 235, 90, 255), pad=(4, 2))
    draw_label_pill(dr, to_px(-90.0, -6.0), "Portal\nPrincipal", load_font(11, bold=True), bg=(120, 95, 0, 235), border=(255, 235, 90, 255), pad=(3, 2))
    draw_label_pill(dr, to_px(-87.0, 29.0), f"Plaza transición\nconcreto (≈{metrics['plaza_transicion_area_m2']:,.0f} m²)", f_lbl_s, bg=(0, 100, 130, 220), border=(140, 235, 255, 235))
    draw_label_pill(dr, to_px(-116.0, 17.5), f"Sendero peatonal\nsugerido (~{route_len_m:.0f} m)", f_lbl_s, bg=(110, 90, 0, 235), border=(255, 235, 100, 255), pad=(4, 2))

    # GPS locales visibles
    _draw_gps_markers(dr, frame, metrics["gps_checks"], to_px, load_font(12, bold=True), arrow_len_m=15.0, filter_x=(-210.0, -15.0))

    az_r = math.radians(AXIS_AZIMUTH_DEG)
    draw_north_rose(dr, MAP_W - 78, 86, 46, math.atan2(-math.sin(az_r), math.cos(az_r)), load_font(16, bold=True), load_font(12, bold=True))
    draw_scale_bar(dr, 28, 52, ppm, total_m=50, step_m=10, font=load_font(14, bold=True))

    sheet.paste(Image.alpha_composite(map_bg, ov), (MAP_X0, MAP_Y0))
    dr_sheet.rectangle([MAP_X0 - 2, MAP_Y0 - 2, MAP_X0 + MAP_W + 2, MAP_Y0 + MAP_H + 2], outline=(11, 40, 71), width=4)

    # Franja inferior resumen
    fy0 = MAP_Y0 + MAP_H + 22
    fh = H - fy0 - 24
    dr_sheet.rounded_rectangle([40, fy0, W - 40, fy0 + fh], radius=10, fill=(255, 255, 255), outline=(11, 40, 71), width=2)
    f_b = load_font(16, bold=True)
    f_t = load_font(15, bold=False)
    dr_sheet.text((64, fy0 + 20), "VALIDACIÓN DE CAMPO (EXIF GPS + FOTOS):", font=f_b, fill=(11, 40, 71))
    dr_sheet.text((64, fy0 + 48), "• IMG_5860 (10.109944° N, -64.683342° W, hdg 284°): coincide con frente del local Comedor mirando hacia fachada (-Y_m3 → +Y_m3).", font=f_t, fill=(30, 40, 55))
    dr_sheet.text((64, fy0 + 76), "• IMG_5862 (10.110292° N, -64.683311° W, hdg 11°): junto a valla negra y portón peatonal mirando al NNE hacia la recta y curvas de la pista.", font=f_t, fill=(30, 40, 55))
    dr_sheet.text((64, fy0 + 104), "• IMG_5868 (10.110844° N, -64.683442° W, hdg 140°): desde curva SO de la pista mirando al SE hacia el estacionamiento y galería comercial.", font=f_t, fill=(30, 40, 55))
    dr_sheet.text((64, fy0 + 132), "• Separación Comedor ↔ Área Deportiva: 40.05 m (interior) / 39.90 m (exterior muros) — sin solapamiento. Fuente: " + source_tag, font=f_t, fill=(12, 105, 55))
    dr_sheet.text((64, fy0 + 162), "• Excluir al hacer append en Fase 2: Terreno_Exterior, Vialidad_Asfalto_Oeste, Acera_Peatonal_Oeste, Vialidad_Linea_* (de Área Deportiva) y losa externa de Comedor si solapa.", font=load_font(14, bold=True), fill=(160, 70, 0))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(str(out_path), "PNG", optimize=True)
    return out_path


def render_sheet_03_svbc_context(
    out_path: Path,
    z18_im: Image.Image,
    frame: dict[str, Any],
    metrics: dict[str, Any],
    latlon_to_ext: Callable[[float, float], tuple[float, float]],
    source_tag: str,
) -> Path:
    W, H = 2000, 2000
    HDR_H = 120
    MAP_X0, MAP_Y0 = 40, HDR_H + 22
    MAP_W, MAP_H = 1360, 1816
    # E in [-160, +520] (680 m), N in [-280, +628] (908 m) -> exact aspect 1360/1816 = 0.7489 (2.0 px/m!)
    sxmin, sxmax = -160.0, 520.0
    symin, symax = -280.0, 628.0
    ppm = MAP_W / (sxmax - sxmin)

    sheet = Image.new("RGBA", (W, H), (242, 245, 249, 255))
    dr_sheet = ImageDraw.Draw(sheet)
    draw_header_bar(
        dr_sheet,
        W,
        HDR_H,
        "CONTEXTO SVBC NORTE-ARRIBA — RESERVA ESPACIAL M3 PARA M4",
        "Georreferenciación global respecto a Terminal_2 (0,0) · Límite de reserva para evitar vegetación/objetos de M4 dentro de la macro-zona",
        "COORDINACIÓN M3 ↔ M4",
    )

    map_bg = warp_z18_to_svbc_northup(z18_im, latlon_to_ext, sxmin, sxmax, symin, symax, MAP_W, MAP_H).convert("RGBA")
    ov = Image.new("RGBA", (MAP_W, MAP_H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)

    def to_px(sx: float, sy: float) -> tuple[float, float]:
        return (sx - sxmin) / (sxmax - sxmin) * MAP_W, (symax - sy) / (symax - symin) * MAP_H

    f_grid = load_font(14, bold=True)
    f_lbl = load_font(14, bold=True)
    f_lbl_m = load_font(16, bold=True)

    # Grilla 50 m / 100 m SVBC
    for e in range(-150, 521, 50):
        px, _ = to_px(float(e), 0.0)
        is_maj = e % 100 == 0
        dr.line([(px, 0), (px, MAP_H)], fill=(255, 255, 160, 140 if is_maj else 60), width=2 if is_maj else 1)
        if is_maj:
            dr.text((px + 4, 8), f"E={e:+d}m", font=f_grid, fill=(255, 245, 140, 245))
            dr.text((px + 4, MAP_H - 22), f"E={e:+d}m", font=f_grid, fill=(255, 245, 140, 245))
    for n in range(-250, 629, 50):
        _, py = to_px(0.0, float(n))
        is_maj = n % 100 == 0
        dr.line([(0, py), (MAP_W, py)], fill=(150, 240, 255, 140 if is_maj else 60), width=2 if is_maj else 1)
        if is_maj:
            dr.text((8, py + 3), f"N={n:+d}m", font=f_grid, fill=(160, 245, 255, 245))

    # Edificios clave desde empalme_maestro.json
    empalme = load_empalme()
    ed = empalme["sistema_coordenadas_mapa_svbc"]["edificios_clave_bounds_m"]
    palette = {
        "Terminal_2": ((225, 55, 55), "Terminal_2 (IUAC M1+M2)\nORIGEN SVBC (0, 0)"),
        "HANAGARES_1": ((60, 175, 255), "HANAGARES_1\n(Prioridad alta M4)"),
        "HANAGARES_2": ((175, 125, 255), "HANAGARES_2\n(Prioridad alta M4)"),
        "aduanaseniat": ((255, 190, 50), "aduanaseniat"),
    }
    for name, (rgb, lbl) in palette.items():
        if name not in ed:
            continue
        b = ed[name]
        pts = [to_px(*p) for p in bbox_to_poly(b["min"][0], b["max"][0], b["min"][1], b["max"][1])]
        if name == "HANAGARES_1":
            dr.polygon(pts, fill=rgb + (28,))
            draw_dashed_poly(dr, pts, fill=rgb + (240,), width=3, dash=10, gap=6)
        else:
            dr.polygon(pts, fill=rgb + (42,), outline=rgb + (240,), width=3)
        draw_label_pill(dr, to_px(b["center"][0], b["center"][1]), lbl, f_lbl, bg=(11, 40, 71, 225), border=rgb + (255,))

    # Eje de Terminal_2 origen (0,0)
    p0 = to_px(0.0, 0.0)
    dr.ellipse([p0[0] - 8, p0[1] - 8, p0[0] + 8, p0[1] + 8], fill=(255, 60, 60, 255), outline=(255, 255, 255, 255), width=2)

    # Reserva M3 + Bbox de exclusión SVBC para M4
    m_b = metrics["macro_svbc_bbox"]
    draw_dashed_poly(dr, [to_px(*p) for p in bbox_to_poly(*m_b)], fill=(255, 130, 0, 235), width=3, dash=12, gap=8)
    dr.polygon([to_px(*p) for p in metrics["macro_svbc"]], fill=(255, 225, 0, 48), outline=(255, 230, 0, 255), width=4)

    # Corredor vial Av. Aeropuerto en coords SVBC
    for road_pts in (metrics["av_norte_smooth"], metrics["av_sur_smooth"]):
        road_svbc = [to_px(*m3_to_svbc(frame, x, y)) for x, y in road_pts]
        dr.line(road_svbc, fill=(40, 46, 56, 175), width=6, joint="curve")
        dr.line(road_svbc, fill=(230, 236, 245, 220), width=2, joint="curve")

    # Módulos internos dentro de M3 en coords SVBC
    dep_svbc = [to_px(*m3_to_svbc(frame, x, y)) for x, y in metrics["dep_corners_m3"]]
    com_svbc = [to_px(*m3_to_svbc(frame, x, y)) for x, y in metrics["com_int_corners_m3"]]
    trk_svbc = [to_px(*m3_to_svbc(frame, x, y)) for x, y in TRACK_OUTER_POLY_M]
    dr.polygon(trk_svbc, fill=(255, 150, 0, 45), outline=(255, 175, 0, 240), width=2)
    dr.polygon(dep_svbc, fill=(20, 210, 105, 145), outline=(70, 255, 150, 255), width=3)
    dr.polygon(com_svbc, fill=(225, 35, 85, 175), outline=(255, 115, 155, 255), width=3)

    ox, oy = metrics["origin_svbc"]
    po = to_px(ox, oy)
    dr.ellipse([po[0] - 6, po[1] - 6, po[0] + 6, po[1] + 6], fill=(255, 230, 0, 255), outline=(11, 40, 71, 255), width=2)
    draw_label_pill(dr, to_px(ox + 95.0, oy + 125.0), "RESERVA M3\n(NO poblar en M4)", f_lbl_m, bg=(135, 90, 0, 240), border=(255, 235, 100, 255))
    draw_arrow(dr, to_px(ox + 75.0, oy + 98.0), to_px(ox + 20.0, oy + 45.0), (255, 230, 0, 255), width=3, head_len=10, head_w=6)

    # Vector desde Terminal_2 (0,0) al origen M3
    draw_dashed_line(dr, p0, po, fill=(255, 255, 255, 235), width=3, dash=10, gap=6)
    dist_t2 = math.hypot(ox, oy)
    draw_label_pill(dr, to_px(ox * 0.48 + 30.0, oy * 0.48 - 22.0), f"Δ = {dist_t2:.1f} m\n({ox:+.1f}, {oy:+.1f})", f_lbl, bg=(11, 40, 71, 235), border=(255, 255, 255, 240))

    # Rosa de los vientos Norte arriba (angle = -pi/2 en coords imagen)
    draw_north_rose(dr, MAP_W - 82, 86, 48, -math.pi / 2.0, load_font(17, bold=True), load_font(12, bold=True))
    draw_scale_bar(dr, 28, MAP_H - 60, ppm, total_m=150, step_m=50, font=load_font(14, bold=True))

    sheet.paste(Image.alpha_composite(map_bg, ov), (MAP_X0, MAP_Y0))
    dr_sheet.rectangle([MAP_X0 - 2, MAP_Y0 - 2, MAP_X0 + MAP_W + 2, MAP_Y0 + MAP_H + 2], outline=(11, 40, 71), width=4)

    # Panel derecho técnico
    PX0 = MAP_X0 + MAP_W + 28
    PW = W - PX0 - 40
    dr_sheet.rounded_rectangle([PX0, MAP_Y0, PX0 + PW, MAP_Y0 + MAP_H], radius=10, fill=(255, 255, 255), outline=(11, 40, 71), width=2)
    dr_sheet.rectangle([PX0 + 2, MAP_Y0 + 2, PX0 + PW - 2, MAP_Y0 + 50], fill=(11, 40, 71))
    dr_sheet.text((PX0 + 18, MAP_Y0 + 14), "DATOS DE ENSAMBLAJE M3 → M4", font=load_font(18, bold=True), fill=(255, 255, 255))

    lat_c, lon_c = metrics["origin_latlon"]
    f_b = load_font(16, bold=True)
    f_t = load_font(15, bold=False)
    ty = MAP_Y0 + 76
    sections = [
        (
            "Anclaje Global SVBC",
            [
                f"lat_centro:  {lat_c:.7f}°",
                f"lon_centro:  {lon_c:.7f}°",
                f"svbc_x_m:    {ox:.2f} m (Este)",
                f"svbc_y_m:    {oy:.2f} m (Norte)",
                "svbc_z_m:    0.00 m",
                f"rot_z_deg:   +{ROT_Z_M3_TO_SVBC_DEG:.2f}° (CCW)",
                f"Azimut +X:   {AXIS_AZIMUTH_DEG:.2f}° NNE",
                f"Dist. T2:    {dist_t2:.1f} m (NE)",
            ],
        ),
        (
            "BBox de Reserva para M4 (SVBC)",
            [
                f"E min / max: {m_b[0]:.1f} / {m_b[1]:.1f} m",
                f"N min / max: {m_b[2]:.1f} / {m_b[3]:.1f} m",
                f"Área macro:  {metrics['macro_area_m2']:,.1f} m²",
                "Acción M4:   Mantener libre de",
                "  árboles/props dentro de este",
                "  polígono para evitar solapes",
                "  al ensamblar M3 en INT_FINAL.",
                "  Nota: bbox AABB HANAGARES_1",
                "  incluye margen por rotación",
                "  12.5° (sin cruce real en foto).",
            ],
        ),
        (
            "Colecciones M3 Reservadas",
            [
                "• M3_Macro_Terreno_y_Vialidad",
                "• M3_Estacionamiento_y_Pista_Ovalo",
                "• M3_Area_Deportiva_Integrada",
                "• M3_Comedor_Integrado",
                "• M3_Camaras_QA",
            ],
        ),
        (
            "Módulos Dentro de la Macro-Zona",
            [
                "Área Deportiva (80×40 m):",
                f"  M3 local: ({AREA_DEPORTIVA_POSE['x']:.1f}, {AREA_DEPORTIVA_POSE['y']:.1f}, {AREA_DEPORTIVA_POSE['z']:.1f}, rot {AREA_DEPORTIVA_POSE['rot_z_deg']:.0f}°)",
                "Comedor IUAC (15.45×9.95 m):",
                "  M3 local: (-144.0, 35.0, 0.0, rot -90°)",
                f"Separación libre: {metrics['gap_x_com_int_to_dep']:.2f} m",
                "Cobertura kartódromo:",
                f"  ~{metrics['track_outer_area_m2']:,.0f} m² (N y S libres)",
            ],
        ),
        (
            "Vértices del Polígono Macro (SVBC)",
            [f"V{i:02d}: ({sx:6.1f}, {sy:6.1f}) m" for i, (sx, sy) in enumerate(metrics["macro_svbc"])],
        ),
        (
            "Trazabilidad",
            [
                f"Base satelital: {source_tag}",
                f"Error inv. máx: {metrics['max_inv_err_m']*1000:.4f} mm",
                "Rama: mod/m3-macro-zona-deportiva",
            ],
        ),
    ]
    for stitle, lines in sections:
        dr_sheet.text((PX0 + 20, ty), stitle, font=f_b, fill=(11, 40, 71))
        dr_sheet.line([(PX0 + 20, ty + 24), (PX0 + PW - 20, ty + 24)], fill=(216, 35, 42), width=2)
        ty += 32
        for ln in lines:
            dr_sheet.text((PX0 + 24, ty), ln, font=f_t, fill=(35, 45, 60))
            ty += 24
        ty += 18

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(str(out_path), "PNG", optimize=True)
    return out_path


# ==============================================================================
# EXPORTACIÓN DE CONTRATO JSON (analisis_espacial_m3.json)
# ==============================================================================
def build_analisis_json(
    frame: dict[str, Any],
    metrics: dict[str, Any],
    ortho_out_path: Path,
    source_tag: str,
    zoom_used: int,
    affine_err_xy: tuple[float, float],
    qa_paths: dict[str, Path],
) -> dict[str, Any]:
    ox, oy = metrics["origin_svbc"]
    lat_c, lon_c = metrics["origin_latlon"]
    m_b = metrics["macro_svbc_bbox"]
    dep_bbox = metrics["dep_bbox"]
    com_int_bbox = metrics["com_int_bbox"]
    com_ext_bbox = metrics["com_ext_bbox"]
    est_bbox = poly_bbox(ESTACIONAMIENTO_POLIGONO_M)
    trk_bbox = poly_bbox(TRACK_OUTER_POLY_M)

    dep_svbc_corners = [round_pt(m3_to_svbc(frame, x, y), 2) for x, y in metrics["dep_corners_m3"]]
    com_svbc_corners = [round_pt(m3_to_svbc(frame, x, y), 2) for x, y in metrics["com_int_corners_m3"]]

    data: dict[str, Any] = {
        "schema_version": "1.0",
        "modulo": "M3",
        "fase": "fase_1_analisis_satelital",
        "estado": "fase1_completada_pendiente_confirmacion_usuario",
        "rama_git": "mod/m3-macro-zona-deportiva",
        # Campos exigidos directamente por INSTRUCCIONES_M3.md
        "lat_centro": round(lat_c, 7),
        "lon_centro": round(lon_c, 7),
        "svbc_x_m": round(ox, 2),
        "svbc_y_m": round(oy, 2),
        "svbc_z_m": 0.0,
        "rot_z_deg": round(ROT_Z_M3_TO_SVBC_DEG, 3),
        "sistema_coordenadas": {
            "origen_svbc_terminal2": {
                "lat": ORIGIN_LAT,
                "lon": ORIGIN_LON,
                "elev_m": AIRPORT_ELEV_M,
            },
            "azimut_eje_x_m3_deg": AXIS_AZIMUTH_DEG,
            "azimut_eje_y_m3_deg": round((AXIS_AZIMUTH_DEG - 90.0) % 360.0, 2),
            "descripcion_ejes": "+X_m3 longitudinal NNE (paralelo Pista 02/20 y cerca aeroportuaria); +Y_m3 transversal WNW hacia HANAGARES_1; Z=0.0 cota nivel terreno SVBC.",
            "formula_m3_a_svbc": "E = svbc_x_m + x*cos(rot_z_deg) - y*sin(rot_z_deg); N = svbc_y_m + x*sin(rot_z_deg) + y*cos(rot_z_deg)",
            "ancla_gps_campo": {"id": "IMG_5860", "lat": ANCHOR_GPS_LAT, "lon": ANCHOR_GPS_LON, "offset_origen_m": [ORIGIN_OFFSET_S_M, ORIGIN_OFFSET_W_M]},
            "error_ajuste_afin_fachada360_m": {"max_dx": round(affine_err_xy[0], 5), "max_dy": round(affine_err_xy[1], 5)},
            "error_max_inversion_wgs84_svbc_m3_mm": round(metrics["max_inv_err_m"] * 1000.0, 5),
        },
        "fuente_satelital": {
            "origen": source_tag,
            "zoom_utilizado": zoom_used,
            "ortofoto_m3_calibrada": str(ortho_out_path.relative_to(PROJECT_ROOT)),
            "resolucion_px": [ORTHO_M3_W_PX, ORTHO_M3_H_PX],
            "cobertura_local_m3_m": {
                "x_min": ORTHO_M3_X_MIN,
                "x_max": ORTHO_M3_X_MAX,
                "y_min": ORTHO_M3_Y_MIN,
                "y_max": ORTHO_M3_Y_MAX,
            },
            "nota": "En VM sin salida directa a mt0..mt3.google.com se usó la ortofoto Google z=18 calibrada de Drive; al ejecutar sin --offline con internet se descarga z=19/20.",
        },
        "poligono_macro_m": [round_pt(p, 2) for p in POLIGONO_MACRO_M],
        "poligono_macro_svbc_m": [round_pt(p, 2) for p in metrics["macro_svbc"]],
        "poligono_macro_latlon": [[round(la, 7), round(lo, 7)] for la, lo in metrics["macro_latlon"]],
        "macro_metricas": {
            "largo_m": 412.0,
            "ancho_max_m": 94.5,
            "area_m2": round(metrics["macro_area_m2"], 1),
        },
        "edificios_contexto_existentes_m": {
            "galeria_comercial_strip": {
                "bbox_m3": list(GALERIA_COMERCIAL_BBOX_M),
                "dimensiones_m": [104.0, 16.0],
                "descripcion": "Franja comercial existente donde se aloja el Comedor IUAC",
            },
            "edificio_patio_se": {
                "bbox_m3": list(EDIFICIO_PATIO_SE_BBOX_M),
                "dimensiones_m": [32.0, 31.5],
                "descripcion": "Edificio comercial cuadrado con patio interior al SE del estacionamiento",
            },
            "valla_postes_negros": {
                "segmento_m3": [round_pt(p, 2) for p in VALLA_NEGRA_SEGMENTO_M],
                "porton_peatonal": PORTON_PEATONAL_M,
            },
            "cobertizo_blanco_norte": {
                "bbox_m3": list(TRACK_SHED_BBOX_M),
                "dimensiones_m": [
                    round(TRACK_SHED_BBOX_M[1] - TRACK_SHED_BBOX_M[0], 1),
                    round(TRACK_SHED_BBOX_M[3] - TRACK_SHED_BBOX_M[2], 1),
                ],
            },
        },
        "vialidad_av_aeropuerto_m": {
            "nombre": "Av. Aeropuerto y Distribuidor Vial SE (SVBC)",
            "calzada_norte": {
                "ancho_m": AV_CALZADA_NORTE_WIDTH_M,
                "longitud_m": round(metrics["av_norte_len_m"], 1),
                "eje_control_m": [round_pt(p, 2) for p in AV_CALZADA_NORTE_CTRL_M],
                "eje_suavizado_m": [round_pt(p, 2) for p in metrics["av_norte_smooth"]],
            },
            "calzada_sur": {
                "ancho_m": AV_CALZADA_SUR_WIDTH_M,
                "longitud_m": round(metrics["av_sur_len_m"], 1),
                "eje_control_m": [round_pt(p, 2) for p in AV_CALZADA_SUR_CTRL_M],
                "eje_suavizado_m": [round_pt(p, 2) for p in metrics["av_sur_smooth"]],
            },
            "isla_central": {
                "ancho_m": AV_ISLA_CENTRAL_WIDTH_M,
                "eje_suavizado_m": [round_pt(p, 2) for p in metrics["av_isla_smooth"]],
            },
            "ramal_distribuidor": {
                "ancho_m": AV_RAMAL_DISTRIBUIDOR_WIDTH_M,
                "eje_suavizado_m": [round_pt(p, 2) for p in metrics["av_ramal_dist_smooth"]],
            },
            "ramal_suroeste": {
                "ancho_m": AV_RAMAL_SO_WIDTH_M,
                "eje_suavizado_m": [round_pt(p, 2) for p in metrics["av_ramal_so_smooth"]],
            },
            "acceso_estacionamiento_poligono_m": [round_pt(p, 2) for p in AV_ACCESO_ESTACIONAMIENTO_POLY_M],
            "acceso_estacionamiento_ancho_m": 10.0,
        },
        "estacionamiento_bbox_m": {
            "x_min": est_bbox[0],
            "x_max": est_bbox[1],
            "y_min": est_bbox[2],
            "y_max": est_bbox[3],
            "area_m2": round(metrics["parking_area_m2"], 1),
            "poligono_m": [round_pt(p, 2) for p in ESTACIONAMIENTO_POLIGONO_M],
            "plaza_transicion_bbox_m": list(PLAZA_TRANSICION_BBOX_M),
            "plaza_transicion_area_m2": round(metrics["plaza_transicion_area_m2"], 1),
            "acceso_vehicular_av_aeropuerto": ACCESO_VEHICULAR_AV_M,
        },
        "pista_ovalo_geometria_m": {
            "tipo": "kartodromo_circuito_asfaltado_con_pit_lane",
            "bbox_m3": {"x_min": trk_bbox[0], "x_max": trk_bbox[1], "y_min": trk_bbox[2], "y_max": trk_bbox[3]},
            "largo_envuelta_m": round(trk_bbox[1] - trk_bbox[0], 1),
            "ancho_max_envuelta_m": round(trk_bbox[3] - trk_bbox[2], 1),
            "area_envolvente_m2": round(metrics["track_outer_area_m2"], 1),
            "longitud_eje_central_aprox_m": round(metrics["track_centerline_len_m"], 1),
            "ancho_calzada_tipico_m": TRACK_WIDTH_TYP_M,
            "poligono_exterior_m": [round_pt(p, 2) for p in TRACK_OUTER_POLY_M],
            "eje_central_circuito_m": [round_pt(p, 2) for p in TRACK_CENTERLINE_M],
            "eje_central_suavizado_m": [round_pt(p, 2) for p in metrics["track_centerline_smooth"]],
            "pit_lane_m": [round_pt(p, 2) for p in TRACK_PIT_LANE_M],
            "enlace_interno_m": [round_pt(p, 2) for p in TRACK_INNER_LINK_M],
            "enlace_sur_m": [round_pt(p, 2) for p in TRACK_CROSSOVER_2_M],
        },
        "area_deportiva_pose_local": {
            **AREA_DEPORTIVA_POSE,
            "archivo_fuente": "escenas/escena_area_deportiva_colab.blend",
            "dimensiones_m": list(AREA_DEPORTIVA_DIMS),
            "area_m2": 3200.0,
            "bbox_local_m3": {"x_min": dep_bbox[0], "x_max": dep_bbox[1], "y_min": dep_bbox[2], "y_max": dep_bbox[3]},
            "esquinas_svbc_m": dep_svbc_corners,
            "portal_principal_m3": round_pt(metrics["dep_portal_mid_m3"], 2),
            "objetos_entorno_a_excluir_en_append": [
                "Terreno_Exterior",
                "Vialidad_Asfalto_Oeste",
                "Acera_Peatonal_Oeste",
                "Vialidad_Linea_*",
            ],
            "coleccion_destino": "M3_Area_Deportiva_Integrada",
        },
        "comedor_pose_local": {
            **COMEDOR_POSE,
            "archivo_fuente": "escenas/escena_comedor.blend",
            "dimensiones_interiores_m": list(COMEDOR_INT_DIMS),
            "area_m2": 153.72,
            "bbox_interior_local_m3": {"x_min": round(com_int_bbox[0], 2), "x_max": round(com_int_bbox[1], 2), "y_min": round(com_int_bbox[2], 2), "y_max": round(com_int_bbox[3], 2)},
            "bbox_exterior_muros_m3": {"x_min": round(com_ext_bbox[0], 2), "x_max": round(com_ext_bbox[1], 2), "y_min": round(com_ext_bbox[2], 2), "y_max": round(com_ext_bbox[3], 2)},
            "esquinas_svbc_m": com_svbc_corners,
            "orientacion_fachada_principal": "-Y_m3 (hacia estacionamiento, azimut 102.47° ESE)",
            "acceso_principal_m3": round_pt(metrics["com_door_mid_m3"], 2),
            "objetos_entorno_a_excluir_en_append": [
                "Exterior_Estacionamiento_Losa",
                "Exterior_Terreno_Contexto_O",
                "Exterior_Linea_Puesto_*",
                "Exterior_Tope_Vehicular_*",
            ],
            "nota_append": "Revisar/excluir losas exteriores placeholder de Comedor (Exterior_Estacionamiento_Losa, Exterior_Terreno_Contexto_O) y locales vecinos placeholder al integrar en Fase 2.",
            "coleccion_destino": "M3_Comedor_Integrado",
        },
        "verificacion_no_solapamiento": {
            "sin_solapamiento": bool(not metrics["overlap_com_dep"] and not metrics["overlap_dep_patio"] and not metrics["overlap_dep_strip"] and not metrics["overlap_com_patio"]),
            "separacion_comedor_int_a_area_deportiva_m": round(metrics["gap_x_com_int_to_dep"], 2),
            "separacion_comedor_ext_a_area_deportiva_m": round(metrics["gap_x_com_ext_to_dep"], 2),
            "margen_norte_area_deportiva_a_cerca_m": round(metrics["margin_fence_n_m"], 2),
            "margen_sur_area_deportiva_a_borde_macro_m": round(metrics["margin_south_macro_min_m"], 2),
            "margen_sur_centro_area_deportiva_a_borde_macro_m": round(metrics["margin_south_macro_center_m"], 2),
            "margen_norte_area_deportiva_a_borde_recta_pista_m": round(metrics["margin_north_track_edge_m"], 2),
            "distancia_norte_area_deportiva_a_eje_recta_pista_m": round(metrics["dist_north_track_axis_m"], 2),
            "separacion_area_deportiva_a_edificio_patio_se_m": round(metrics["gap_dep_to_patio_se_m"], 2),
            "distancia_area_deportiva_a_porton_m": round(metrics["margin_valla_negra_o_m"], 2),
            "recta_norte_kartodromo_libre": bool(metrics["recta_norte_libre"]),
            "curva_sur_kartodromo_libre": bool(metrics["curva_sur_libre"]),
            "comedor_vs_area_deportiva_solapa": bool(metrics["overlap_com_dep"]),
            "area_deportiva_vs_edificio_patio_se_solapa": bool(metrics["overlap_dep_patio"]),
            "area_deportiva_vs_galeria_comercial_solapa": bool(metrics["overlap_dep_strip"]),
            "area_deportiva_solapa_sector_no_kartodromo": bool(metrics["overlap_dep_track_nw"]),
            "av_aeropuerto_vs_area_deportiva_solapa": bool(metrics["overlap_road_dep"]),
            "alerta_revision_fase1": "La parcela 80x40 m centrada en (-94.0, -20.0) queda a 26.5 m libres de la cerca aeroportuaria (hangares) dejando despejadas la recta norte y la curva sur de la pista; ocupa solo el tramo centro-oeste interior del kartódromo antiguo. Confirmar con coordinación antes de Fase 2.",
        },
        "verificacion_gps_campo": metrics["gps_checks"],
        "reserva_para_m4": {
            "accion": "mantener_libre_de_vegetacion_y_props_m4",
            "poligono_svbc_m": [round_pt(p, 2) for p in metrics["macro_svbc"]],
            "bbox_svbc_m": {
                "x_min": round(m_b[0], 2),
                "x_max": round(m_b[1], 2),
                "y_min": round(m_b[2], 2),
                "y_max": round(m_b[3], 2),
            },
            "coleccion_slot_m4": "00_Slot_Macro_Zona_Deportiva_M3",
        },
        "bloque_para_empalme_maestro": {
            "estado": "fase1_propuesta_pendiente_aprobacion",
            "lat_centro": round(lat_c, 7),
            "lon_centro": round(lon_c, 7),
            "svbc_x_m": round(ox, 2),
            "svbc_y_m": round(oy, 2),
            "svbc_z_m": 0.0,
            "rot_z_deg": round(ROT_Z_M3_TO_SVBC_DEG, 3),
            "area_deportiva_pose_local": AREA_DEPORTIVA_POSE,
            "comedor_pose_local": COMEDOR_POSE,
        },
        "laminas_qa_fase1": {k: str(v.relative_to(PROJECT_ROOT)) for k, v in qa_paths.items()},
    }
    return data


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Fase 1 M3: Análisis satelital y contrato espacial.")
    ap.add_argument("--zoom", type=int, default=20, choices=(18, 19, 20), help="Zoom objetivo de teselas Google (default: 20).")
    ap.add_argument("--offline", action="store_true", help="Usar directamente la ortofoto Google z=18 calibrada en Drive/local.")
    return ap.parse_args()


def main() -> None:
    args = parse_args()
    paths = module_paths("M3", ensure_dirs=True)
    latlon_to_ext, _ext_to_latlon, err_x, err_y = load_fachada_affine()
    print(f"[OK] Ajuste afín Fachada 360 (36 vértices GPS): max_dx={err_x:.5f} m, max_dy={err_y:.5f} m")

    frame = build_m3_frame()
    metrics = _compute_derived_metrics(frame)
    print(
        f"[OK] Origen local M3 (0,0): SVBC=({metrics['origin_svbc'][0]:.2f}, {metrics['origin_svbc'][1]:.2f}) m | "
        f"GPS=({metrics['origin_latlon'][0]:.6f}, {metrics['origin_latlon'][1]:.6f}) | "
        f"rot_z={ROT_Z_M3_TO_SVBC_DEG:.2f}° | max_inv_err={metrics['max_inv_err_m']*1000:.4f} mm"
    )

    if not ORTHO_Z18_FALLBACK.is_file():
        raise FileNotFoundError(
            f"Falta la ortofoto z=18 calibrada de Drive: {ORTHO_Z18_FALLBACK}. "
            "Descárgala desde escenas/assets/textures/fachada/ antes de ejecutar."
        )
    z18_im = Image.open(str(ORTHO_Z18_FALLBACK)).convert("RGB")

    ortho_out = paths["textures_dir"] / "ortofoto_m3_macro_calibrada.png"
    source_tag = "google_z18_calibrada_4k_offline"
    zoom_used = 18

    if not args.offline:
        try:
            build_google_ortho_m3(
                ortho_out,
                frame,
                zoom=args.zoom,
                x_min=ORTHO_M3_X_MIN,
                x_max=ORTHO_M3_X_MAX,
                y_min=ORTHO_M3_Y_MIN,
                y_max=ORTHO_M3_Y_MAX,
                out_w=ORTHO_M3_W_PX,
                out_h=ORTHO_M3_H_PX,
            )
            ortho_m3 = Image.open(str(ortho_out)).convert("RGB")
            source_tag = f"google_tiles_z{args.zoom}"
            zoom_used = args.zoom
            print(f"[OK] Ortofoto online descargada ({source_tag}): {ortho_out.relative_to(PROJECT_ROOT)}")
        except Exception as exc:
            print(f"[AVISO] Descarga online z={args.zoom} no disponible ({exc}); fallback a z=18 calibrada.")
            ortho_m3 = warp_z18_to_m3(
                z18_im,
                frame,
                latlon_to_ext,
                ORTHO_M3_X_MIN,
                ORTHO_M3_X_MAX,
                ORTHO_M3_Y_MIN,
                ORTHO_M3_Y_MAX,
                ORTHO_M3_W_PX,
                ORTHO_M3_H_PX,
            )
            ortho_m3.save(str(ortho_out), "PNG", optimize=True)
    else:
        ortho_m3 = warp_z18_to_m3(
            z18_im,
            frame,
            latlon_to_ext,
            ORTHO_M3_X_MIN,
            ORTHO_M3_X_MAX,
            ORTHO_M3_Y_MIN,
            ORTHO_M3_Y_MAX,
            ORTHO_M3_W_PX,
            ORTHO_M3_H_PX,
        )
        ortho_m3.save(str(ortho_out), "PNG", optimize=True)
        print(f"[OK] Ortofoto calibrada M3 guardada (offline z=18): {ortho_out.relative_to(PROJECT_ROOT)}")

    qa_dir = paths["renders_qa_dir"]
    p1 = render_sheet_01_macro(qa_dir / "01_lamina_satelital_macro_zona_m3.png", ortho_m3, z18_im, frame, metrics, latlon_to_ext, source_tag)
    p2 = render_sheet_02_detail(qa_dir / "02_detalle_comedor_estacionamiento_y_acceso_m3.png", ortho_m3, frame, metrics, source_tag)
    p3 = render_sheet_03_svbc_context(qa_dir / "03_contexto_svbc_georreferenciado_m3.png", z18_im, frame, metrics, latlon_to_ext, source_tag)
    qa_paths = {"macro": p1, "detalle": p2, "contexto_svbc": p3}
    for k, vp in qa_paths.items():
        print(f"[OK] Lámina QA ({k}): {vp.relative_to(PROJECT_ROOT)} ({vp.stat().st_size / 1e6:.2f} MB)")

    analisis = build_analisis_json(frame, metrics, ortho_out, source_tag, zoom_used, (err_x, err_y), qa_paths)
    json_out = paths["analisis_json"]
    json_out.write_text(json.dumps(analisis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[OK] Contrato espacial JSON guardado: {json_out.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
