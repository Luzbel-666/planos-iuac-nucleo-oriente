"""
scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py

Fase 2 del Módulo M3 — Constructor reproducible en Blender 3.6.23 LTS de la
Macro-Zona Deportiva IUAC (Terreno + Fina Grama Silvestre en antigua zona de
karting + Red vial Av. Aeropuerto extendida > 1.1 km + Estacionamiento +
Galería comercial con 7 locales reales + Plaza abierta Food Kart + Contexto
aeroportuario SVBC + Append no destructivo de `escena_area_deportiva_colab.blend`
y `escena_comedor.blend`).

Diseñado en dos capas limpias:
  - Parte A: utilidades geométricas y de contrato en puro Python (importables sin
    `bpy` para validación y dry-run fuera de Blender).
  - Parte B: constructor 3D completo en Blender 3.6.23 LTS (`bpy`/`bmesh`),
    estrictamente restringido a las 5 colecciones oficiales `M3_*` y a la regla
    PBR `n.type == 'BSDF_PRINCIPLED'` (`get_bsdf()` de `_common.py`).

Uso en Blender 3.6.23 LTS (local o Google Colab):
  blender --factory-startup -b --python-exit-code 1 \\
    --python scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py -- \\
    --qa-render --samples 64
"""
from __future__ import annotations

import argparse
import fnmatch
import gc
import hashlib
import json
import math
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import (  # noqa: E402
    PROJECT_ROOT,
    check_blender_36,
    configure_cycles_auto,
    get_bsdf,
    load_empalme,
    make_col,
    module_paths,
    pack_and_save,
)

# ==============================================================================
# CONSTANTES OFICIALES M3 (SOLO ESTAS 5 COLECCIONES EN EL OUTLINER)
# ==============================================================================
ALLOWED_COLLECTIONS: tuple[str, ...] = (
    "M3_Macro_Terreno_y_Vialidad",
    "M3_Estacionamiento_y_Pista_Ovalo",
    "M3_Area_Deportiva_Integrada",
    "M3_Comedor_Integrado",
    "M3_Camaras_QA",
)

AREA_DEPORTIVA_SOURCE_COLS: tuple[str, ...] = (
    "01_Terreno_y_Vialidad",
    "02_Cerramiento_Perimetral",
    "03_Caminos_Plazas_Rotonda",
    "04_Cancha_FIBA_y_Cubierta",
    "05_Gradas_Techadas",
    "06_Caney_Social",
    "07_Paisajismo_y_Mobiliario",
)

COMEDOR_SOURCE_COLS: tuple[str, ...] = (
    "Comedor_Pisos_Exterior",
    "Comedor_Muros_Fachada",
    "Comedor_Carpinteria_Puertas_Ventanas",
    "Comedor_Rodapies",
    "Comedor_Techos_Luminarias",
    "Comedor_Mobiliario_Mesas_Sillas",
    "Comedor_Cocina_Equipamiento",
    "Comedor_Sanitarios_Equipamiento",
    "Comedor_Fachada_Logos_3D",
    "Comedor_Senalizacion_Arquitectonica",
)

DEFAULT_AREA_DEP_EXCLUDES: tuple[str, ...] = (
    "Terreno_Exterior",
    "Vialidad_Asfalto_Oeste",
    "Acera_Peatonal_Oeste",
    "Vialidad_Linea_*",
)

AREA_DEP_PERIMETER_FENCE_EXCLUDES: tuple[str, ...] = (
    "Valla_Perimetral_Brocal",
    "Valla_Perimetral_Postes",
    "Valla_Perimetral_Malla",
    "Mojon_*",
)

DEFAULT_COMEDOR_EXCLUDES: tuple[str, ...] = (
    "Exterior_Estacionamiento_Losa",
    "Exterior_Terreno_Contexto_O",
    "Exterior_Linea_Puesto_*",
    "Exterior_Tope_Vehicular_*",
)

Z_TERRAIN_BOT = -0.60
Z_TERRAIN_TOP = -0.22
Z_ORTHO_TOP = -0.26
Z_MEADOW_BOT = -0.22
Z_MEADOW_TOP = 0.00
Z_ROAD_BOT = -0.30
Z_ROAD_TOP = -0.15
Z_PARKING_BOT = -0.28
Z_PARKING_TOP = -0.14
Z_PLAZA_BOT = -0.20
Z_PLAZA_TOP = 0.015
Z_FOODKART_BOT = -0.26
Z_FOODKART_TOP = -0.11

TEX_M3_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "m3_macro_deportiva"
TEX_FACH_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "pbr_fachada"
MOD_M3_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "m3_macro_deportiva"
MOD_DEP_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "area_deportiva"
MOD_FACH_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "fachada_360"


# ==============================================================================
# PARTE A — HELPERS PUROS EN PYTHON (IMPORTABLES SIN bpy)
# ==============================================================================
def load_spatial_contract(json_path: Path | None = None) -> dict[str, Any]:
    """Carga el contrato espacial generado por Fase 1 (`analisis_espacial_m3.json`)."""
    path = Path(json_path) if json_path is not None else module_paths("M3")["analisis_json"]
    if not path.is_file():
        raise FileNotFoundError(
            f"No se encontró el contrato espacial M3: {path}. "
            "Ejecuta primero analisis_satelital_m3.py."
        )
    return json.loads(path.read_text(encoding="utf-8"))


def matches_exclude_pattern(name: str, patterns: Sequence[str]) -> bool:
    """Evalúa exclusiones con glob y tolera sufijos numéricos `.001` de Blender."""
    candidates = [name]
    if "." in name:
        base, suffix = name.rsplit(".", 1)
        if suffix.isdigit():
            candidates.append(base)
    for pat in patterns:
        for cand in candidates:
            if fnmatch.fnmatchcase(cand, pat):
                return True
    return False


def split_galeria_around_comedor(
    galeria_bbox: Sequence[float],
    comedor_canopy_x: tuple[float, float] = (-147.20, -130.85),
    comedor_ext_x: tuple[float, float] = (-144.15, -133.90),
    vecino_rear_y_min: float = 21.60,
    height_m: float = 4.60,
) -> list[tuple[str, float, float, float, float, float, float]]:
    """
    Divide el volumen contextual de la Galería Comercial alrededor del Comedor
    y de las fachadas vecinas integradas en `escena_comedor.blend` para evitar
    Z-fighting con `Comedor_*`, `Vecino_Sur_*` y `Vecino_Norte_*`.
    """
    gx0, gx1, gy0, gy1 = (float(v) for v in galeria_bbox)
    cx0, cx1 = float(comedor_canopy_x[0]), float(comedor_canopy_x[1])
    ex0, ex1 = float(comedor_ext_x[0]), float(comedor_ext_x[1])
    z0, z1 = -0.14, float(height_m)

    boxes = [
        ("Galeria_Ala_Oeste", gx0, cx0, gy0, gy1, z0, z1),
        ("Galeria_Ala_Este", cx1, gx1, gy0, gy1, z0, z1),
        ("Galeria_Trasera_Vecino_Sur", cx0, ex0, float(vecino_rear_y_min), gy1, z0, z1),
        ("Galeria_Trasera_Vecino_Norte", ex1, cx1, float(vecino_rear_y_min), gy1, z0, z1),
    ]
    return [b for b in boxes if b[2] - b[1] > 0.05 and b[4] - b[3] > 0.05]


def _liang_barsky_inside_interval(
    p0: tuple[float, float],
    p1: tuple[float, float],
    rect: tuple[float, float, float, float],
) -> tuple[float, float] | None:
    """Devuelve `[t0, t1]` dentro de `rect=(x0,x1,y0,y1)` o `None` si no cruza."""
    rx0, rx1, ry0, ry1 = rect
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, p0[0] - rx0),
        (dx, rx1 - p0[0]),
        (-dy, p0[1] - ry0),
        (dy, ry1 - p0[1]),
    ):
        if abs(p) < 1e-12:
            if q < 0.0:
                return None
        else:
            r = q / p
            if p < 0.0:
                if r > t1:
                    return None
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return None
                if r < t1:
                    t1 = r
    if t1 < t0:
        return None
    return t0, t1


def clip_polyline_outside_rect(
    pts: Sequence[tuple[float, float]],
    rect: tuple[float, float, float, float],
    closed: bool = False,
) -> list[list[tuple[float, float]]]:
    """
    Recorta una polilínea devolviendo únicamente los subtramos estrictamente
    exteriores a `rect=(x0, x1, y0, y1)` usando Liang-Barsky exacto.
    """
    clean = [(float(x), float(y)) for x, y in pts]
    if len(clean) < 2:
        return []

    n = len(clean)
    if closed and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) < 1e-6:
        segs = [(clean[i], clean[i + 1]) for i in range(n - 1)]
    elif closed:
        segs = [(clean[i], clean[(i + 1) % n]) for i in range(n)]
    else:
        segs = [(clean[i], clean[i + 1]) for i in range(n - 1)]

    outside_segs: list[tuple[tuple[float, float], tuple[float, float]]] = []
    eps = 1e-6
    for p0, p1 in segs:
        hit = _liang_barsky_inside_interval(p0, p1, rect)
        if hit is None:
            outside_segs.append((p0, p1))
            continue
        t_in, t_out = hit
        if t_out - t_in <= eps:
            outside_segs.append((p0, p1))
            continue
        if t_in > eps:
            p_in = (p0[0] + t_in * (p1[0] - p0[0]), p0[1] + t_in * (p1[1] - p0[1]))
            if math.hypot(p_in[0] - p0[0], p_in[1] - p0[1]) > 1e-4:
                outside_segs.append((p0, p_in))
        if 1.0 - t_out > eps:
            p_out = (p0[0] + t_out * (p1[0] - p0[0]), p0[1] + t_out * (p1[1] - p0[1]))
            if math.hypot(p1[0] - p_out[0], p1[1] - p_out[1]) > 1e-4:
                outside_segs.append((p_out, p1))

    chains: list[list[tuple[float, float]]] = []
    for a, b in outside_segs:
        if chains and math.hypot(chains[-1][-1][0] - a[0], chains[-1][-1][1] - a[1]) < 1e-3:
            chains[-1].append(b)
        else:
            chains.append([a, b])

    if closed and len(chains) >= 2:
        if math.hypot(chains[-1][-1][0] - chains[0][0][0], chains[-1][-1][1] - chains[0][0][1]) < 1e-3:
            chains[0] = chains[-1][:-1] + chains[0]
            chains.pop()
    return [ch for ch in chains if len(ch) >= 2]


def build_ribbon_quads_2d(
    pts: Sequence[tuple[float, float]],
    half_width: float,
    miter_limit: float = 1.8,
) -> tuple[list[tuple[float, float]], list[tuple[int, int, int, int]]]:
    """Genera vértices 2D y quads para una cinta vial/pista sin NaN ni picos."""
    if half_width <= 0.0:
        raise ValueError("half_width debe ser > 0.")

    clean: list[tuple[float, float]] = []
    for x, y in pts:
        fx, fy = float(x), float(y)
        if not clean or math.hypot(fx - clean[-1][0], fy - clean[-1][1]) > 1e-4:
            clean.append((fx, fy))
    if len(clean) < 2:
        return [], []

    seg_normals: list[tuple[float, float]] = []
    for i in range(len(clean) - 1):
        dx = clean[i + 1][0] - clean[i][0]
        dy = clean[i + 1][1] - clean[i][1]
        ln = math.hypot(dx, dy)
        seg_normals.append((-dy / ln, dx / ln))

    verts: list[tuple[float, float]] = []
    n_pts = len(clean)
    for i in range(n_pts):
        if i == 0:
            nx, ny = seg_normals[0]
            scale = half_width
        elif i == n_pts - 1:
            nx, ny = seg_normals[-1]
            scale = half_width
        else:
            n0x, n0y = seg_normals[i - 1]
            n1x, n1y = seg_normals[i]
            bx, by = n0x + n1x, n0y + n1y
            bl = math.hypot(bx, by)
            if bl < 1e-4:
                nx, ny = n1x, n1y
                scale = half_width
            else:
                nx, ny = bx / bl, by / bl
                dot = max(0.2, nx * n1x + ny * n1y)
                miter = min(miter_limit, 1.0 / dot)
                scale = half_width * miter
        px, py = clean[i]
        verts.append((px + nx * scale, py + ny * scale))
        verts.append((px - nx * scale, py - ny * scale))

    faces: list[tuple[int, int, int, int]] = []
    for i in range(n_pts - 1):
        a = 2 * i
        faces.append((a, a + 1, a + 3, a + 2))
    return verts, faces


def sanitize_ribbon_centerline_2d(
    pts: Sequence[tuple[float, float]],
    half_width: float,
    closed: bool = False,
) -> list[tuple[float, float]]:
    """
    Elimina zigzags/retrocesos GPS agudos y suaviza la polilínea con Chaikin para
    evitar quads retorcidos o "moños" auto-intersectantes al extruir cintas anchas
    (p. ej. el kartódromo de 7.5 m de ancho).
    """
    clean: list[tuple[float, float]] = []
    for x, y in pts:
        fx, fy = float(x), float(y)
        if not clean or math.hypot(fx - clean[-1][0], fy - clean[-1][1]) > 1e-4:
            clean.append((fx, fy))
    if closed and len(clean) >= 2 and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) < 1e-4:
        clean.pop()
    if len(clean) < 3:
        return clean

    min_seg = max(float(half_width) * 0.85, 3.2)

    def _turn_deg(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
        v1x, v1y = b[0] - a[0], b[1] - a[1]
        v2x, v2y = c[0] - b[0], c[1] - b[1]
        l1 = math.hypot(v1x, v1y)
        l2 = math.hypot(v2x, v2y)
        if l1 < 1e-6 or l2 < 1e-6:
            return 180.0
        cos_a = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (l1 * l2)))
        return math.degrees(math.acos(cos_a))

    # 1. Decimación iterativa de vértices demasiado cercanos o con quiebres agudos > 45° en tramos cortos
    work = list(clean)
    for _ in range(12):
        changed = False
        if len(work) < 3:
            break
        n = len(work)
        keep: list[tuple[float, float]] = []
        if closed:
            for i in range(n):
                a = keep[-1] if keep else work[(i - 1) % n]
                b = work[i]
                c = work[(i + 1) % n]
                l1 = math.hypot(b[0] - a[0], b[1] - a[1])
                l2 = math.hypot(c[0] - b[0], c[1] - b[1])
                ang = _turn_deg(a, b, c)
                if (ang > 45.0 and min(l1, l2) < min_seg * 2.2) or (l1 < min_seg and n - (i - len(keep)) > 3):
                    changed = True
                    continue
                keep.append(b)
            if len(keep) >= 3:
                work = keep
        else:
            keep.append(work[0])
            for i in range(1, n - 1):
                a = keep[-1]
                b = work[i]
                c = work[i + 1]
                l1 = math.hypot(b[0] - a[0], b[1] - a[1])
                l2 = math.hypot(c[0] - b[0], c[1] - b[1])
                ang = _turn_deg(a, b, c)
                if (ang > 45.0 and min(l1, l2) < min_seg * 2.2) or l1 < min_seg:
                    changed = True
                    continue
                keep.append(b)
            keep.append(work[-1])
            work = keep
        if not changed:
            break

    # 2. 2 pasadas de suavizado Chaikin (preservando extremos si es cadena abierta)
    for _ in range(2):
        if len(work) < 3:
            break
        nxt: list[tuple[float, float]] = []
        if closed:
            m = len(work)
            for i in range(m):
                p0 = work[i]
                p1 = work[(i + 1) % m]
                nxt.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
                nxt.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
        else:
            nxt.append(work[0])
            for i in range(len(work) - 1):
                p0 = work[i]
                p1 = work[i + 1]
                if i > 0:
                    nxt.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
                if i < len(work) - 2:
                    nxt.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
            nxt.append(work[-1])
        work = nxt

    # 3. Filtrado final de espaciado mínimo >= 1.8 m
    if len(work) < 2:
        return work
    out: list[tuple[float, float]] = [work[0]]
    for pt in work[1:-1]:
        if math.hypot(pt[0] - out[-1][0], pt[1] - out[-1][1]) >= 1.8:
            out.append(pt)
    if closed:
        if math.hypot(work[-1][0] - out[-1][0], work[-1][1] - out[-1][1]) >= 1.8 and math.hypot(work[-1][0] - out[0][0], work[-1][1] - out[0][1]) >= 1.8:
            out.append(work[-1])
    else:
        if math.hypot(work[-1][0] - out[-1][0], work[-1][1] - out[-1][1]) > 1e-4:
            out.append(work[-1])
    return out


def compute_parking_stalls(
    est_bbox: dict[str, Any],
) -> dict[str, list[tuple[float, float, float, float]]]:
    """
    Calcula demarcación de puestos (líneas blancas y topes amarillos) dentro del
    estacionamiento principal respetando Edificio Patio SE, acceso vehicular y
    frente del Comedor IUAC.
    """
    lines: list[tuple[float, float, float, float]] = []
    stops: list[tuple[float, float, float, float]] = []

    stall_w = 2.60
    line_t = 0.11
    stop_w = 1.50
    stop_t = 0.18

    def add_vertical_row(x_start: float, x_end: float, y0: float, y1: float, stop_y: float) -> None:
        count = int(math.floor((x_end - x_start) / stall_w))
        if count <= 0:
            return
        for i in range(count + 1):
            lx = x_start + i * stall_w
            lines.append((round(lx - line_t * 0.5, 3), round(lx + line_t * 0.5, 3), y0, y1))
        for i in range(count):
            cx = x_start + (i + 0.5) * stall_w
            stops.append((round(cx - stop_w * 0.5, 3), round(cx + stop_w * 0.5, 3), round(stop_y - stop_t * 0.5, 3), round(stop_y + stop_t * 0.5, 3)))

    def add_horizontal_row(x0: float, x1: float, y_start: float, y_end: float, stop_x: float) -> None:
        count = int(math.floor((y_end - y_start) / stall_w))
        if count <= 0:
            return
        for i in range(count + 1):
            ly = y_start + i * stall_w
            lines.append((x0, x1, round(ly - line_t * 0.5, 3), round(ly + line_t * 0.5, 3)))
        for i in range(count):
            cy = y_start + (i + 0.5) * stall_w
            stops.append((round(stop_x - stop_t * 0.5, 3), round(stop_x + stop_t * 0.5, 3), round(cy - stop_w * 0.5, 3), round(cy + stop_w * 0.5, 3)))

    # Bahía Norte-Oeste (Galería Comercial, a la izquierda del Comedor)
    add_vertical_row(-201.0, -149.0, 12.20, 17.20, 16.30)
    # Bahía Norte-Este (Galería Comercial, a la derecha del Comedor hasta valla negra)
    add_vertical_row(-129.0, -100.4, 12.20, 17.20, 16.30)
    # Bahía Sur-Oeste (respetando acceso vehicular X in [-163, -153])
    add_vertical_row(-200.6, -164.2, -0.50, 4.50, 0.40)
    # Bahía lateral Oeste de Edificio Patio SE (X=-133.0)
    add_horizontal_row(-139.0, -134.0, -28.0, -4.6, -134.9)

    _ = est_bbox
    return {"lines": lines, "wheel_stops": stops}


def offset_polyline_2d(
    pts: Sequence[tuple[float, float]],
    offset_m: float,
    miter_limit: float = 1.8,
) -> list[tuple[float, float]]:
    """Desplaza lateralmente una polilínea (+ izquierda, - derecha) sin NaN ni picos."""
    clean: list[tuple[float, float]] = []
    for x, y in pts:
        fx, fy = float(x), float(y)
        if not clean or math.hypot(fx - clean[-1][0], fy - clean[-1][1]) > 1e-4:
            clean.append((fx, fy))
    if len(clean) < 2:
        return clean

    normals: list[tuple[float, float]] = []
    for i in range(len(clean) - 1):
        dx = clean[i + 1][0] - clean[i][0]
        dy = clean[i + 1][1] - clean[i][1]
        ln = math.hypot(dx, dy)
        normals.append((-dy / ln, dx / ln))

    out: list[tuple[float, float]] = []
    n_pts = len(clean)
    for i in range(n_pts):
        if i == 0:
            nx, ny = normals[0]
            scale = offset_m
        elif i == n_pts - 1:
            nx, ny = normals[-1]
            scale = offset_m
        else:
            n0x, n0y = normals[i - 1]
            n1x, n1y = normals[i]
            bx, by = n0x + n1x, n0y + n1y
            bl = math.hypot(bx, by)
            if bl < 1e-4:
                nx, ny = n1x, n1y
                scale = offset_m
            else:
                nx, ny = bx / bl, by / bl
                dot = max(0.2, nx * n1x + ny * n1y)
                miter = min(miter_limit, 1.0 / dot)
                scale = offset_m * miter
        out.append((clean[i][0] + nx * scale, clean[i][1] + ny * scale))
    return out


def _sample_point_at_arc(
    pts: Sequence[tuple[float, float]],
    cum_len: Sequence[float],
    s: float,
) -> tuple[float, float, float, float]:
    """Devuelve `(x, y, tx, ty)` interpolado a una distancia de arco `s`."""
    total = cum_len[-1]
    sc = max(0.0, min(total, s))
    for i in range(len(cum_len) - 1):
        if cum_len[i] <= sc <= cum_len[i + 1] or i == len(cum_len) - 2:
            seg = max(1e-9, cum_len[i + 1] - cum_len[i])
            t = max(0.0, min(1.0, (sc - cum_len[i]) / seg))
            x = pts[i][0] + t * (pts[i + 1][0] - pts[i][0])
            y = pts[i][1] + t * (pts[i + 1][1] - pts[i][1])
            dx = pts[i + 1][0] - pts[i][0]
            dy = pts[i + 1][1] - pts[i][1]
            ln = max(1e-9, math.hypot(dx, dy))
            return x, y, dx / ln, dy / ln
    return pts[0][0], pts[0][1], 1.0, 0.0


def compute_road_dash_segments(
    pts: Sequence[tuple[float, float]],
    dash_len: float = 4.0,
    gap_len: float = 5.0,
) -> list[list[tuple[float, float]]]:
    """Genera subtramos discontinuos exactos siguiendo la longitud de arco de una vía."""
    clean = [(float(x), float(y)) for x, y in pts]
    if len(clean) < 2 or dash_len <= 0.0 or gap_len < 0.0:
        return []
    cum = [0.0]
    for i in range(len(clean) - 1):
        cum.append(cum[-1] + math.hypot(clean[i + 1][0] - clean[i][0], clean[i + 1][1] - clean[i][1]))
    total = cum[-1]
    if total < 0.5:
        return []

    dashes: list[list[tuple[float, float]]] = []
    step = dash_len + gap_len
    s0 = 0.0
    while s0 < total - 0.3:
        s1 = min(total, s0 + dash_len)
        sub: list[tuple[float, float]] = []
        p0 = _sample_point_at_arc(clean, cum, s0)
        sub.append((p0[0], p0[1]))
        for i in range(1, len(clean) - 1):
            if s0 < cum[i] < s1:
                sub.append(clean[i])
        p1 = _sample_point_at_arc(clean, cum, s1)
        sub.append((p1[0], p1[1]))
        if math.hypot(sub[-1][0] - sub[0][0], sub[-1][1] - sub[0][1]) > 0.2:
            dashes.append(sub)
        s0 += step
    return dashes


def compute_road_streetlight_poses(
    pts: Sequence[tuple[float, float]],
    spacing_m: float = 32.0,
    lateral_offset_m: float = 0.0,
) -> list[tuple[float, float, float]]:
    """Devuelve poses `(x, y, yaw_rad)` espaciadas para postes de alumbrado vial."""
    clean = [(float(x), float(y)) for x, y in pts]
    if len(clean) < 2 or spacing_m <= 1.0:
        return []
    cum = [0.0]
    for i in range(len(clean) - 1):
        cum.append(cum[-1] + math.hypot(clean[i + 1][0] - clean[i][0], clean[i + 1][1] - clean[i][1]))
    total = cum[-1]
    poses: list[tuple[float, float, float]] = []
    s = min(spacing_m * 0.5, total * 0.5)
    while s < total - 4.0:
        x, y, tx, ty = _sample_point_at_arc(clean, cum, s)
        nx, ny = -ty, tx
        poses.append((x + nx * lateral_offset_m, y + ny * lateral_offset_m, math.atan2(ty, tx)))
        s += spacing_m
    return poses


def compute_galeria_tenant_specs() -> list[dict[str, Any]]:
    """
    Devuelve los 7 locales comerciales reales que flanquean al Comedor IUAC
    (`X in [-147.20, -130.85]`) dentro de `galeria_comercial_strip`
    (`X in [-205.5, -101.5], Y in [19.5, 35.5]`), verificados con Google Maps
    y `Banco de Fotos/IMG_5860.png`.
    """
    return [
        {
            "id": "Erca_Renta_Car",
            "label": "Erca Renta Car Barcelona",
            "x0": -205.50,
            "x1": -193.00,
            "parapet_z": 4.55,
            "wall_mat": "stucco_white",
            "accent_mat": "teal_erca",
            "sign_file": "sign_erca.png",
            "has_grilles": False,
            "style": "erca",
        },
        {
            "id": "Rutaca_Airlines",
            "label": "Rutaca Airlines",
            "x0": -193.00,
            "x1": -179.00,
            "parapet_z": 5.20,
            "wall_mat": "charcoal_facade",
            "accent_mat": "yellow_rutaca",
            "sign_file": "sign_rutaca.png",
            "has_grilles": True,
            "style": "rutaca",
        },
        {
            "id": "Aeroplano_Cafe",
            "label": "Aeroplano Café",
            "x0": -179.00,
            "x1": -162.00,
            "parapet_z": 4.80,
            "wall_mat": "cream_cafe",
            "accent_mat": "coffee_brown",
            "sign_file": "sign_aeroplano.png",
            "has_grilles": False,
            "style": "cafe",
        },
        {
            "id": "HINORIENTE_CA",
            "label": "HINORIENTE, C.A.",
            "x0": -162.00,
            "x1": -147.20,
            "parapet_z": 5.55,
            "wall_mat": "charcoal_facade",
            "accent_mat": "yellow_rutaca",
            "sign_file": "sign_hinoriente.png",
            "has_grilles": True,
            "style": "hinoriente",
        },
        {
            "id": "Local_Norte_1",
            "label": "Local Norte 1",
            "x0": -130.85,
            "x1": -120.50,
            "parapet_z": 4.45,
            "wall_mat": "stucco_light",
            "accent_mat": "concrete_dark",
            "sign_file": None,
            "has_grilles": True,
            "style": "standard",
        },
        {
            "id": "Servicios_Aeroportuarios",
            "label": "Servicios Aeroportuarios",
            "x0": -120.50,
            "x1": -111.00,
            "parapet_z": 4.70,
            "wall_mat": "navy_services",
            "accent_mat": "white_paint",
            "sign_file": "sign_servicios.png",
            "has_grilles": True,
            "style": "standard",
        },
        {
            "id": "Local_Esquina_Norte",
            "label": "Local Esquina Norte",
            "x0": -111.00,
            "x1": -101.50,
            "parapet_z": 4.55,
            "wall_mat": "stucco_light",
            "accent_mat": "concrete_dark",
            "sign_file": None,
            "has_grilles": True,
            "style": "corner",
        },
    ]


def compute_foodkart_container_specs() -> list[dict[str, Any]]:
    """
    Devuelve 10 contenedores marítimos corrugados que reemplazan los muros ciegos
    del antiguo `edificio_patio_se` (`X in [-133, -101], Y in [-33, -1.5]`), dejando
    3 accesos peatonales abiertos hacia estacionamiento, Comedor y cancha/pradera.
    """
    h = 2.60
    return [
        # Borde Oeste (deja paso central Y in [-19.5, -14.5])
        {"name": "FK_Cont_Oeste_01", "x0": -132.4, "x1": -129.9, "y0": -31.8, "y1": -25.6, "h": h, "mat": "fk_charcoal", "open_face": "+X"},
        {"name": "FK_Cont_Oeste_02", "x0": -132.4, "x1": -129.9, "y0": -25.2, "y1": -19.8, "h": h, "mat": "fk_cyan", "open_face": "+X"},
        {"name": "FK_Cont_Oeste_03", "x0": -132.4, "x1": -129.9, "y0": -14.2, "y1": -7.8, "h": h, "mat": "fk_coral", "open_face": "+X"},
        # Borde Sur (esquina a esquina)
        {"name": "FK_Cont_Sur_01", "x0": -128.4, "x1": -121.4, "y0": -32.4, "y1": -29.9, "h": h, "mat": "fk_mustard", "open_face": "+Y"},
        {"name": "FK_Cont_Sur_02", "x0": -120.8, "x1": -113.8, "y0": -32.4, "y1": -29.9, "h": h, "mat": "fk_mint", "open_face": "+Y"},
        {"name": "FK_Cont_Sur_03", "x0": -113.2, "x1": -106.2, "y0": -32.4, "y1": -29.9, "h": h, "mat": "fk_sky", "open_face": "+Y"},
        # Borde Norte (deja paso central X in [-120.5, -113.5])
        {"name": "FK_Cont_Norte_01", "x0": -128.2, "x1": -121.0, "y0": -4.6, "y1": -2.1, "h": h, "mat": "fk_mint", "open_face": "-Y"},
        {"name": "FK_Cont_Norte_02", "x0": -113.0, "x1": -106.0, "y0": -4.6, "y1": -2.1, "h": h, "mat": "fk_charcoal", "open_face": "-Y"},
        # Borde Este (deja paso central Y in [-20.0, -14.0])
        {"name": "FK_Cont_Este_01", "x0": -104.1, "x1": -101.6, "y0": -31.2, "y1": -24.2, "h": h, "mat": "fk_coral", "open_face": "-X"},
        {"name": "FK_Cont_Este_02", "x0": -104.1, "x1": -101.6, "y0": -13.6, "y1": -6.6, "h": h, "mat": "fk_mustard", "open_face": "-X"},
    ]


def _smooth_chaikin_open(pts: Sequence[tuple[float, float]], passes: int = 2) -> list[tuple[float, float]]:
    work = [(float(x), float(y)) for x, y in pts]
    for _ in range(passes):
        if len(work) < 3:
            break
        nxt = [work[0]]
        for i in range(len(work) - 1):
            p0, p1 = work[i], work[i + 1]
            if i > 0:
                nxt.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
            if i < len(work) - 2:
                nxt.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
        nxt.append(work[-1])
        work = nxt
    return work


def _smooth_chaikin_closed(pts: Sequence[tuple[float, float]], passes: int = 2) -> list[tuple[float, float]]:
    work = [(float(x), float(y)) for x, y in pts]
    for _ in range(passes):
        if len(work) < 3:
            break
        nxt: list[tuple[float, float]] = []
        m = len(work)
        for i in range(m):
            p0, p1 = work[i], work[(i + 1) % m]
            nxt.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
            nxt.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
        work = nxt
    return work


def sample_catmull_rom_2d(
    ctrl_pts: Sequence[tuple[float, float]],
    step_m: float = 2.5,
) -> list[tuple[float, float]]:
    """
    Interpola una curva cúbica Catmull-Rom con extremos extrapolados y la
    remuestrea uniformemente por longitud de arco cada `step_m` metros.
    """
    pts = [(float(x), float(y)) for x, y in ctrl_pts]
    if len(pts) < 2:
        return pts
    if len(pts) == 2:
        a, b = pts
        ln = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(2, int(math.ceil(ln / max(0.5, step_m))))
        return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]

    ext = (
        [(2.0 * pts[0][0] - pts[1][0], 2.0 * pts[0][1] - pts[1][1])]
        + pts
        + [(2.0 * pts[-1][0] - pts[-2][0], 2.0 * pts[-1][1] - pts[-2][1])]
    )
    raw: list[tuple[float, float]] = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        seg_len = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        n_sub = max(2, int(math.ceil(seg_len / max(0.4, step_m * 0.5))))
        for k in range(n_sub):
            t = k / n_sub
            t2, t3 = t * t, t * t * t
            x = 0.5 * (
                2.0 * p1[0]
                + (-p0[0] + p2[0]) * t
                + (2.0 * p0[0] - 5.0 * p1[0] + 4.0 * p2[0] - p3[0]) * t2
                + (-p0[0] + 3.0 * p1[0] - 3.0 * p2[0] + p3[0]) * t3
            )
            y = 0.5 * (
                2.0 * p1[1]
                + (-p0[1] + p2[1]) * t
                + (2.0 * p0[1] - 5.0 * p1[1] + 4.0 * p2[1] - p3[1]) * t2
                + (-p0[1] + 3.0 * p1[1] - 3.0 * p2[1] + p3[1]) * t3
            )
            raw.append((x, y))
    raw.append(pts[-1])

    cum = [0.0]
    for a, b in zip(raw[:-1], raw[1:]):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    total = cum[-1]
    if total < 1e-4:
        return [pts[0], pts[-1]]
    n_out = max(2, int(round(total / max(0.5, step_m))))
    res: list[tuple[float, float]] = []
    idx = 0
    for k in range(n_out + 1):
        s = total * k / n_out
        while idx < len(cum) - 2 and cum[idx + 1] < s:
            idx += 1
        d = max(1e-9, cum[idx + 1] - cum[idx])
        u = max(0.0, min(1.0, (s - cum[idx]) / d))
        res.append(
            (
                raw[idx][0] + u * (raw[idx + 1][0] - raw[idx][0]),
                raw[idx][1] + u * (raw[idx + 1][1] - raw[idx][1]),
            )
        )
    return res


def compute_highway_junction_disks() -> list[tuple[float, float, float]]:
    """Discos `(x, y, radio_m)` de exclusión de líneas y brocales en intersecciones reales."""
    return [
        (65.0, -94.0, 13.5),   # 0: Cruce semaforizado Plaza Contemplativa JAA
        (-16.0, -66.0, 10.5),  # 1: Bifurcación en Y borde oeste de Plaza JAA
        (108.0, -36.0, 12.5),  # 2: Incorporación boulevard este
        (-158.0, -57.5, 15.0), # 3: Empalme tangencial en Y ramal suroeste
        (-157.4, -48.4, 18.2), # 4: Embocadura curva acceso estacionamiento (solo borde N)
        (-322.0, 44.0, 12.0),  # 5: Bifurcación acceso Terminal 2 NW
        (-482.0, 41.0, 13.0),  # 6: Nodo distribuidor oeste
        (-368.0, 118.0, 10.5), # 7: Retorno distribuidor oeste
    ]


def compute_highway_islands() -> dict[str, list[tuple[float, float]]]:
    """Polígonos exactos de las 3 islas viales rodeadas de asfalto (>= +1.28 m de holgura)."""
    return {
        "plaza_jaa": [(14.0, -70.0), (44.0, -61.8), (71.5, -54.5), (56.5, -83.5)],
        "gore_se": [(74.5, -87.0), (84.8, -74.0), (85.2, -99.5)],
        "isla_west": [(-434.0, 74.5), (-402.0, 81.2), (-366.0, 80.5), (-374.0, 102.0)],
    }


def compute_extended_highway_polylines(contract: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    Red vial completa de ingeniería civil calibrada a < 0.5 m sobre Google Satellite
    z=19/18 (`secA`..`secD`): 8 calzadas Catmull-Rom suaves + 2 medianas divididas.
    """
    _ = contract
    specs: dict[str, tuple[list[tuple[float, float]], float]] = {
        "calzada_norte": (
            [
                (-565.0, -52.0), (-525.0, -4.0), (-485.0, 38.0), (-445.0, 64.0),
                (-400.0, 73.0), (-355.0, 66.0), (-320.0, 46.0), (-290.0, 22.0),
                (-260.0, -1.0), (-220.0, -26.0), (-180.0, -45.5), (-150.0, -56.5),
                (-120.0, -62.5), (-80.0, -66.0), (-40.0, -66.5), (-15.0, -65.5),
                (15.0, -61.5), (45.0, -55.0), (75.0, -45.5), (105.0, -34.0),
                (140.0, -18.5), (200.0, 4.0), (300.0, 36.0), (400.0, 69.0),
                (500.0, 102.0), (560.0, 122.0),
            ],
            9.2,
        ),
        "calzada_sur": (
            [
                (560.0, 112.0), (500.0, 92.0), (400.0, 59.0), (300.0, 26.0),
                (200.0, -5.0), (150.0, -23.0), (120.0, -36.0), (102.0, -48.0),
                (93.0, -62.0), (91.0, -78.0), (94.0, -94.0), (104.0, -108.0),
                (122.0, -124.0), (150.0, -145.0), (200.0, -180.0), (260.0, -223.0),
                (330.0, -274.0), (380.0, -310.0),
            ],
            8.0,
        ),
        "calzada_se_troncal": (
            [
                (-22.0, -66.0), (-8.0, -67.8), (8.0, -73.0), (28.0, -80.2), (50.0, -89.0),
                (65.0, -96.0), (90.0, -112.0), (115.5, -133.0), (143.5, -154.0),
                (193.5, -189.0), (253.5, -232.0), (323.5, -283.0), (373.5, -319.0),
            ],
            8.0,
        ),
        "ramal_distribuidor": (
            [
                (116.0, -30.5), (101.0, -39.5), (86.0, -52.5), (76.5, -66.0),
                (69.0, -79.5), (63.5, -91.0), (65.0, -96.0),
            ],
            8.0,
        ),
        "ramal_suroeste": (
            [
                (-500.0, -226.0), (-420.0, -185.0), (-340.0, -143.0), (-270.0, -105.0),
                (-220.0, -78.0), (-195.0, -66.5), (-172.0, -60.8), (-152.0, -58.0),
                (-138.0, -59.5),
            ],
            8.2,
        ),
        "ramal_terminal_nw": (
            [
                (-316.0, 42.0), (-332.0, 62.0), (-354.0, 98.0), (-374.0, 134.0),
                (-396.0, 174.0), (-410.0, 198.0),
            ],
            9.0,
        ),
        "ramal_oeste_retorno": (
            [(-482.0, 40.0), (-448.0, 72.0), (-410.0, 96.0), (-366.0, 118.0)],
            7.2,
        ),
        "ramal_oeste_parqueo": (
            [(-482.0, 40.0), (-468.0, 82.0), (-474.0, 132.0), (-492.0, 188.0)],
            7.2,
        ),
        "isla_central": (
            [
                (118.0, -32.0), (150.0, -19.0), (200.0, -0.5), (300.0, 31.0),
                (400.0, 64.0), (500.0, 97.0), (560.0, 117.0),
            ],
            2.2,
        ),
        "isla_central_se": (
            [
                (109.0, -120.5), (118.8, -128.5), (146.8, -149.5), (196.8, -184.5),
                (256.8, -227.5), (326.8, -278.5), (376.8, -314.5),
            ],
            2.4,
        ),
    }
    return {
        key: {"pts": sample_catmull_rom_2d(ctrl, step_m=2.5), "ancho_m": width}
        for key, (ctrl, width) in specs.items()
    }


def compute_highway_vehicle_placements(polylines: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Devuelve 14 vehículos en circulación centrados en carriles y estrictamente
    a >= 18 m de todos los discos de intersección.
    Nota: `car_coupe_2015.glb` apunta a `+Y` en `rot_z=0` => `rot_z = yaw_deg - 90.0`.
    """
    junction_disks = compute_highway_junction_disks()
    specs = [
        ("calzada_norte", 0.27, -2.2, 0, False),
        ("calzada_norte", 0.42, 2.2, 1, True),
        ("calzada_norte", 0.47, -2.2, 3, False),
        ("calzada_norte", 0.56, 2.2, 4, True),
        ("calzada_norte", 0.72, -2.2, 2, False),
        ("calzada_norte", 0.86, 2.2, 0, True),
        ("calzada_sur", 0.16, -2.0, 5, False),
        ("calzada_sur", 0.34, 2.0, 1, False),
        ("calzada_sur", 0.62, -2.0, 3, False),
        ("calzada_sur", 0.84, 2.0, 4, False),
        ("calzada_se_troncal", 0.12, -2.0, 2, False),
        ("calzada_se_troncal", 0.55, 2.0, 0, False),
        ("ramal_suroeste", 0.26, -2.0, 3, False),
        ("ramal_suroeste", 0.62, 2.0, 1, True),
    ]
    out: list[dict[str, Any]] = []
    for key, frac, lat_off, vidx, rev in specs:
        pts = polylines[key]["pts"]
        cum = [0.0]
        for i in range(len(pts) - 1):
            cum.append(cum[-1] + math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]))
        x, y, tx, ty = _sample_point_at_arc(pts, cum, frac * cum[-1])
        nx, ny = -ty, tx
        px, py = x + nx * lat_off, y + ny * lat_off
        if any(math.hypot(px - dx, py - dy) < r + 2.5 for dx, dy, r in junction_disks):
            continue
        yaw_deg = math.degrees(math.atan2(ty, tx))
        if rev:
            yaw_deg += 180.0
        out.append(
            {
                "x": round(px, 2),
                "y": round(py, 2),
                "z": Z_ROAD_TOP,
                "rot_z_deg": round(yaw_deg - 90.0, 2),
                "variant_idx": vidx,
            }
        )
    return out


def compute_wild_meadow_vegetation_placements(contract: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """
    Genera poses determinísticas y libres de colisión para la pradera de fina grama
    silvestre que reemplaza al antiguo kartódromo (`grass_tufts`, `meadow_trees`,
    `meadow_shrubs`), excluyendo parcela 80x40 m, estacionamiento, Plaza Oeste,
    Food Kart, Galería, Cobertizo Norte y franja >= 5.5 m de todas las vías.
    """
    db = contract["area_deportiva_pose_local"]["bbox_local_m3"]
    dep_rect = (db["x_min"] - 1.2, db["x_max"] + 1.2, db["y_min"] - 1.2, db["y_max"] + 1.2)
    plaza_w = (-97.8, -93.6, -20.5, 20.5)
    est_rect = (-206.5, -97.0, -34.0, 18.5)
    fk_rect = (-134.0, -100.0, -34.0, -0.5)
    gal_rect = (-206.5, -100.5, 18.0, 36.5)
    shed_rect = (9.5, 61.5, 38.8, 45.8)
    excl_rects = (dep_rect, plaza_w, est_rect, fk_rect, gal_rect, shed_rect)

    polylines = compute_extended_highway_polylines(contract)
    road_refs = [
        (polylines[k]["pts"], float(polylines[k]["ancho_m"]) * 0.5 + 2.5)
        for k in (
            "calzada_norte",
            "calzada_sur",
            "calzada_se_troncal",
            "ramal_distribuidor",
            "ramal_suroeste",
            "ramal_terminal_nw",
            "ramal_oeste_retorno",
            "ramal_oeste_parqueo",
        )
    ]

    # Líneas de vista críticas para evitar árboles frente a cámaras QA
    cam_clear_pts = [
        (65.0, -55.0, 10.0),
        (-45.0, 2.0, 6.0),
        (-178.0, -28.0, 8.0),
        (-240.0, -78.0, 8.0),
        (-96.8, -6.5, 6.0),
    ]

    def _inside_rect(x: float, y: float, r: tuple[float, float, float, float]) -> bool:
        return r[0] <= x <= r[1] and r[2] <= y <= r[3]

    def _dist_seg(px: float, py: float, a: tuple[float, float], b: tuple[float, float]) -> float:
        dx, dy = b[0] - a[0], b[1] - a[1]
        d2 = dx * dx + dy * dy
        t = 0.0 if d2 < 1e-12 else max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / d2))
        return math.hypot(px - (a[0] + t * dx), py - (a[1] + t * dy))

    def _clear_of_roads(x: float, y: float) -> bool:
        for pts, mind in road_refs:
            for i in range(len(pts) - 1):
                if _dist_seg(x, y, pts[i], pts[i + 1]) < mind:
                    return False
        return True

    def _cn_north_y(x_q: float) -> float:
        pts = polylines["calzada_norte"]["pts"]
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            if (a[0] <= x_q <= b[0]) or (b[0] <= x_q <= a[0]):
                dx = b[0] - a[0]
                t = 0.0 if abs(dx) < 1e-9 else (x_q - a[0]) / dx
                return a[1] + t * (b[1] - a[1])
        return -66.0

    # 1. Matas 3D de grama silvestre agrupadas orgánicamente en bordes de cerca, árboles y vereda vial
    grass_tufts: list[dict[str, Any]] = []
    seed = 1337
    def _rand() -> float:
        nonlocal seed
        seed = (1664525 * seed + 1013904223) & 0xFFFFFFFF
        return seed / 0x100000000

    def _add_tuft_cluster(cx: float, cy: float, count: int, rad: float) -> None:
        for _ in range(count):
            ang = _rand() * 2.0 * math.pi
            rr = rad * math.sqrt(_rand())
            x = cx + math.cos(ang) * rr
            y = cy + math.sin(ang) * rr
            if x < -93.5 or y > 45.4 or y < _cn_north_y(x) + 5.2:
                continue
            if any(_inside_rect(x, y, r) for r in excl_rects):
                continue
            if not _clear_of_roads(x, y):
                continue
            grass_tufts.append(
                {
                    "x": round(x, 2),
                    "y": round(y, 2),
                    "z": Z_MEADOW_TOP,
                    "scale": round(0.95 + 0.45 * _rand(), 2),
                    "rot_z": round(_rand() * 360.0, 1),
                }
            )

    # Clusters orgánicos integrados en la pradera alrededor de la cancha y cerca norte
    for fx in range(-88, -14, 14):
        _add_tuft_cluster(float(fx), -24.0, 3, 3.8)
        _add_tuft_cluster(float(fx), 25.0, 3, 3.8)
    for fy in range(-16, 20, 10):
        _add_tuft_cluster(-8.5, float(fy), 3, 3.8)
    for bx in range(-70, 165, 22):
        _add_tuft_cluster(float(bx), _cn_north_y(float(bx)) + 6.8, 3, 2.4)
    for nx in range(72, 160, 28):
        _add_tuft_cluster(float(nx), 42.5, 3, 2.2)
    # Clusters junto a los árboles de la pradera este/norte
    for ax, ay in ((10.0, 26.0), (28.0, 16.0), (46.0, 24.0), (88.0, 24.0), (112.0, 30.0), (36.0, -14.0), (78.0, -2.0)):
        _add_tuft_cluster(ax, ay, 4, 2.8)
    grass_tufts = grass_tufts[:110]

    # 2. Árboles y palmeras orgánicas (pradera, boulevard, Plaza JAA y treeline de horizonte)
    candidate_trees = [
        # Arboleda Este/Norte de la pradera silvestre
        (10.0, 26.0, 8.2, "shade_a"),
        (28.0, 16.0, 8.8, "palm_a"),
        (46.0, 24.0, 9.0, "shade_b"),
        (68.0, 32.0, 8.4, "palm_b"),
        (88.0, 24.0, 9.4, "shade_a"),
        (112.0, 30.0, 8.6, "palm_a"),
        (134.0, 22.0, 9.1, "shade_b"),
        (158.0, 32.0, 8.5, "palm_a"),
        (182.0, 34.0, 8.8, "shade_a"),
        (206.0, 36.0, 8.2, "palm_b"),
        (12.0, -4.0, 8.6, "palm_b"),
        (36.0, -14.0, 9.2, "shade_a"),
        (78.0, -2.0, 8.5, "palm_a"),
        (102.0, 4.0, 8.9, "shade_b"),
        (128.0, 4.0, 8.3, "palm_b"),
        (156.0, 12.0, 9.0, "shade_a"),
        (-36.0, 31.0, 8.6, "shade_b"),
        (-62.0, 33.0, 8.2, "palm_a"),
        (-84.0, 32.0, 8.8, "palm_b"),
        # Alineación boulevard palmeras a n_hw + 5.2 m al norte de la nueva calzada_norte
        (-196.0, -28.0, 8.4, "palm_a"),
        (-178.0, -37.0, 8.8, "palm_a"),
        (-142.0, -48.5, 8.5, "palm_a"),
        (-114.0, -53.5, 9.1, "palm_a"),
        (-84.0, -56.0, 8.2, "palm_a"),
        (-48.0, -56.5, 8.6, "palm_a"),
        (-12.0, -55.0, 8.9, "palm_a"),
        (24.0, -50.0, 8.4, "palm_a"),
        (110.0, -22.0, 8.5, "palm_a"),
        (146.0, -6.5, 8.7, "palm_a"),
        (225.0, 22.0, 8.6, "palm_a"),
        (268.0, 36.0, 8.8, "palm_a"),
        (316.0, 52.0, 8.4, "palm_a"),
        # Plaza Contemplativa JAA e islas viales con brocal (verificadas >= 4.4 m del asfalto y dentro de isla)
        (23.5, -69.6, 6.8, "palm_a"),
        (61.5, -60.5, 7.2, "palm_a"),
        (49.5, -73.8, 7.0, "palm_a"),
        (-198.0, -57.0, 6.6, "palm_a"),
        (-400.0, 86.0, 7.2, "palm_a"),
        (-378.0, 86.0, 6.8, "palm_a"),
        (165.0, -162.5, 6.5, "palm_a"),
        (215.0, -197.5, 6.5, "palm_a"),
        (265.0, -233.5, 6.5, "palm_a"),
        # Arboleda perimetral de horizonte (suaviza fondo en 02, 03, 05, 07; 0 MB extra RAM)
        (235.0, -145.0, 11.5, "shade_a"),
        (275.0, -125.0, 12.2, "shade_b"),
        (315.0, -95.0, 10.8, "palm_a"),
        (360.0, -65.0, 12.5, "shade_a"),
        (405.0, -35.0, 11.2, "shade_b"),
        (465.0, 52.0, 12.0, "shade_a"),
        (495.0, 75.0, 10.5, "palm_a"),
        (385.0, 105.0, 12.8, "shade_b"),
        (320.0, 120.0, 11.5, "shade_a"),
        (250.0, 118.0, 10.8, "palm_a"),
        (170.0, 112.0, 12.4, "shade_a"),
        (110.0, 110.0, 11.6, "shade_b"),
        (-195.0, -205.0, 12.0, "shade_a"),
        (-95.0, -210.0, 11.4, "shade_b"),
        (15.0, -225.0, 12.6, "shade_a"),
        (145.0, -228.0, 11.8, "shade_b"),
        (240.0, -245.0, 11.0, "palm_a"),
        (-285.0, -110.0, 11.5, "shade_a"),
    ]
    meadow_trees: list[dict[str, Any]] = []
    for idx, (tx, ty, th, kind) in enumerate(candidate_trees, start=1):
        if any(_inside_rect(tx, ty, r) for r in excl_rects):
            continue
        # Permitir palmeras autorizadas dentro de Plaza JAA, islas viales y mediana SE
        is_median_se_palm = 155.0 <= tx <= 275.0 and -240.0 <= ty <= -155.0 and kind == "palm_a"
        is_curbed_island_palm = (
            (18.0 <= tx <= 68.0 and -78.0 <= ty <= -56.0)
            or (-408.0 <= tx <= -372.0 and 82.0 <= ty <= 92.0)
        )
        is_island_palm = is_curbed_island_palm or is_median_se_palm
        if not is_island_palm and not _clear_of_roads(tx, ty):
            continue
        if any(math.hypot(tx - cx, ty - cy) < cr for cx, cy, cr in cam_clear_pts):
            continue
        if is_median_se_palm:
            zt = 0.08
        elif is_curbed_island_palm:
            zt = 0.01
        elif tx >= -95.0 and ty >= _cn_north_y(tx) + 4.75 and ty <= 46.5:
            zt = Z_MEADOW_TOP
        else:
            zt = Z_TERRAIN_TOP
        meadow_trees.append(
            {
                "x": tx,
                "y": ty,
                "z": zt,
                "height_m": th,
                "rot_z": round((idx * 57.0 + 14.0) % 360.0, 1),
                "kind": kind,
            }
        )

    # 3. Arbustos naturales silvestres (36 instancias)
    meadow_shrubs: list[dict[str, Any]] = []
    candidate_shrubs = [
        # Distribución orgánica irregular integrando el complejo deportivo a la pradera
        (-84.0, -25.5, 1.05), (-61.0, -31.0, 0.96), (-38.0, -24.5, 1.12), (-18.0, -33.5, 0.94),
        (-7.5, -18.5, 1.02), (-4.0, -4.5, 0.92), (-8.5, 12.0, 1.08), (4.0, 21.5, 0.95),
        (-21.0, 28.5, 1.05), (-44.0, 25.5, 0.94), (-69.0, 31.0, 1.08), (-87.0, 26.5, 0.96),
        # Entorno cobertizo norte y pradera media
        (8.5, 41.2, 1.12), (8.5, 43.8, 0.95), (62.5, 41.2, 1.06), (62.5, 43.8, 0.92),
        (22.0, 32.0, 1.15), (54.0, 26.0, 1.05), (96.0, 14.0, 1.18), (118.0, 18.0, 1.02),
        (140.0, 16.0, 1.12), (168.0, 26.0, 1.06), (52.0, -4.0, 1.10), (74.0, -14.0, 0.98),
        # Flanqueando rampa acceso, Food Kart y portón
        (-164.8, -36.5, 1.05), (-164.8, -39.5, 0.92), (-151.2, -36.5, 1.00), (-151.2, -39.5, 0.88),
        (-128.0, -34.6, 1.05), (-121.0, -34.6, 0.95), (-114.0, -34.6, 1.12), (-107.0, -34.6, 0.98),
        (-99.2, -29.0, 0.95), (-99.2, -21.0, 1.08), (-99.2, -13.0, 0.92), (-98.8, 7.9, 0.90),
    ]
    for idx, (sx, sy, sc) in enumerate(candidate_shrubs, start=1):
        if any(_inside_rect(sx, sy, r) for r in excl_rects):
            continue
        if not _clear_of_roads(sx, sy):
            continue
        zs = Z_MEADOW_TOP if (sx >= -95.0 and sy >= _cn_north_y(sx) + 4.3 and sy <= 46.5) else Z_TERRAIN_TOP
        meadow_shrubs.append(
            {
                "x": sx,
                "y": sy,
                "z": zs,
                "scale": sc,
                "rot_z": round((idx * 43.0) % 360.0, 1),
            }
        )

    return {
        "grass_tufts": grass_tufts,
        "meadow_trees": meadow_trees,
        "meadow_shrubs": meadow_shrubs,
    }


def compute_qa_camera_specs(contract: dict[str, Any]) -> list[dict[str, Any]]:
    """Devuelve la especificación exacta de las 13 cámaras QA del módulo M3."""
    _ = contract
    return [
        {
            "name": "CAM_M3_01_Cenital_Ortografica",
            "type": "ORTHO",
            "ortho_scale": 460.0,
            "lens": 35.0,
            "loc": (0.0, -8.0, 280.0),
            "target": (0.0, -8.0, 0.0),
            "filename": "qa_m3_01_cenital_ortografica.png",
        },
        {
            "name": "CAM_M3_02_Aerea_SO",
            "type": "PERSP",
            "ortho_scale": 0.0,
            "lens": 26.0,
            "loc": (-245.0, -130.0, 92.0),
            "target": (-30.0, -5.0, 2.0),
            "filename": "qa_m3_02_aerea_so.png",
        },
        {
            "name": "CAM_M3_03_Aerea_NE",
            "type": "PERSP",
            "ortho_scale": 0.0,
            "lens": 26.0,
            "loc": (235.0, 110.0, 92.0),
            "target": (-20.0, -5.0, 2.0),
            "filename": "qa_m3_03_aerea_ne.png",
        },
        {
            "name": "CAM_M3_04_Estacionamiento_y_Comedor",
            "type": "PERSP",
            "ortho_scale": 0.0,
            "lens": 28.0,
            "loc": (-172.0, -6.0, 6.0),
            "target": (-140.0, 23.0, 2.8),
            "filename": "qa_m3_04_estacionamiento_y_comedor.png",
        },
        {
            "name": "CAM_M3_05_Pradera_Silvestre_y_Cancha",
            "type": "PERSP",
            "ortho_scale": 0.0,
            "lens": 28.0,
            "loc": (65.0, -55.0, 26.0),
            "target": (-45.0, 2.0, 2.0),
            "filename": "qa_m3_05_pradera_silvestre_y_cancha.png",
        },
        {
            "name": "CAM_M3_06_Locales_y_FoodKart",
            "type": "PERSP",
            "ortho_scale": 0.0,
            "lens": 26.0,
            "loc": (-178.0, -28.0, 12.0),
            "target": (-125.0, 4.0, 2.5),
            "filename": "qa_m3_06_locales_y_foodkart.png",
        },
        {
            "name": "CAM_M3_07_Corredor_Av_Aeropuerto",
            "type": "PERSP",
            "ortho_scale": 0.0,
            "lens": 24.0,
            "loc": (-232.0, -88.0, 22.0),
            "target": (50.0, -58.0, 1.5),
            "filename": "qa_m3_07_corredor_av_aeropuerto.png",
        },
        {
            "name": "CAM_M3_08_Cancha_Acceso_y_Portal",
            "type": "PERSP",
            "ortho_scale": 0.0,
            "lens": 21.0,
            "loc": (-96.8, -6.5, 1.75),
            "target": (-80.0, -3.5, 2.2),
            "filename": "qa_m3_08_cancha_acceso_y_portal.png",
        },
        {
            "name": "CAM_M3_09_Cancha_Interior_FIBA",
            "type": "PERSP",
            "ortho_scale": 0.0,
            "lens": 21.0,
            "loc": (-68.8, -10.2, 1.70),
            "target": (-45.5, -3.8, 2.6),
            "filename": "qa_m3_09_cancha_interior_fiba.png",
        },
        {
            "name": "CAM_M3_10_Cancha_Caney_Social",
            "type": "PERSP",
            "ortho_scale": 0.0,
            "lens": 20.0,
            "loc": (-82.5, 4.0, 1.65),
            "target": (-83.5, 10.5, 1.35),
            "filename": "qa_m3_10_cancha_caney_social.png",
        },
        {
            "name": "CAM_M3_11_Cancha_Gradas_Norte",
            "type": "PERSP",
            "ortho_scale": 0.0,
            "lens": 22.0,
            "loc": (-71.5, 5.2, 1.75),
            "target": (-49.0, 9.8, 2.3),
            "filename": "qa_m3_11_cancha_gradas_norte.png",
        },
        {
            "name": "CAM_M3_12_Cancha_Plaza_Gradas_Oeste",
            "type": "PERSP",
            "ortho_scale": 0.0,
            "lens": 22.0,
            "loc": (-73.5, -12.8, 1.65),
            "target": (-80.5, 2.5, 2.3),
            "filename": "qa_m3_12_cancha_plaza_gradas_oeste.png",
        },
        {
            "name": "CAM_M3_13_Cancha_Rotonda_y_Parque",
            "type": "PERSP",
            "ortho_scale": 0.0,
            "lens": 24.0,
            "loc": (-37.2, -12.5, 1.65),
            "target": (-26.0, -11.0, 2.3),
            "filename": "qa_m3_13_cancha_rotonda_y_parque.png",
        },
    ]


def compute_parked_vehicle_placements() -> list[tuple[float, float, float, int]]:
    """
    Devuelve 16 poses `(x, y, rot_z_deg, variant_idx)` alineadas a los puestos reales
    de `compute_parking_stalls()`, dejando 100% libre el acceso del Comedor IUAC
    (`X in [-150, -129]`) y la rampa vehicular (`X in [-163, -153], Y < -5`).
    Nota: `car_coupe_2015.glb` tiene su eje longitudinal a lo largo de Y (`rot_z=0` -> frente +Y).
    """
    return [
        # Bahía NO (Galería Comercial Oeste, topes en Y=16.30)
        (-197.10, 14.35, 0.0, 0),
        (-191.90, 14.35, 180.0, 1),
        (-184.10, 14.35, 0.0, 2),
        (-176.30, 14.35, 0.0, 3),
        (-165.90, 14.35, 180.0, 4),
        (-155.50, 14.35, 0.0, 5),
        # Bahía NE (Galería Comercial Este, topes en Y=16.30)
        (-125.10, 14.35, 0.0, 1),
        (-119.90, 14.35, 180.0, 0),
        (-112.10, 14.35, 0.0, 3),
        (-104.30, 14.35, 0.0, 4),
        # Bahía SO (topes en Y=0.40)
        (-196.70, 2.35, 180.0, 2),
        (-183.70, 2.35, 0.0, 5),
        (-170.70, 2.35, 180.0, 0),
        # Bahía lateral Oeste de Food Kart (topes en X=-134.90)
        (-136.85, -24.10, -90.0, 3),
        (-136.85, -16.30, 90.0, 1),
        (-136.85, -8.50, -90.0, 4),
    ]


def compute_m3_prop_placements(contract: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """
    Devuelve poses verificables de mobiliario urbano, mesas Food Kart y farolas
    (`benches`, `trash_bins`, `parking_lamps`, `foodkart_tables`).
    Sin cauchos ni barreras de karting (pista reemplazada por grama silvestre).
    """
    _ = contract
    benches = [
        {"x": -198.5, "y": 18.55, "z": -0.02, "rot_z": 0.0, "axis": "X"},
        {"x": -186.0, "y": 18.55, "z": -0.02, "rot_z": 0.0, "axis": "X"},
        {"x": -169.0, "y": 18.55, "z": -0.02, "rot_z": 0.0, "axis": "X"},
        {"x": -122.0, "y": 18.55, "z": -0.02, "rot_z": 0.0, "axis": "X"},
        {"x": -109.0, "y": 18.55, "z": -0.02, "rot_z": 0.0, "axis": "X"},
        {"x": -95.8, "y": -13.0, "z": Z_PLAZA_TOP, "rot_z": 90.0, "axis": "Y"},
    ]
    trash_bins = [
        {"x": -149.4, "y": 18.4, "z": -0.02, "rot_z": 0.0},
        {"x": -128.8, "y": 18.4, "z": -0.02, "rot_z": 180.0},
        {"x": -175.0, "y": 18.4, "z": -0.02, "rot_z": 0.0},
        {"x": -115.5, "y": 18.4, "z": -0.02, "rot_z": 0.0},
        {"x": -95.8, "y": -9.0, "z": Z_PLAZA_TOP, "rot_z": 90.0},
        {"x": 10.0, "y": 41.0, "z": Z_MEADOW_TOP, "rot_z": 0.0},
        {"x": 61.0, "y": 41.0, "z": Z_MEADOW_TOP, "rot_z": 180.0},
    ]
    parking_lamps = [
        {"x": -203.2, "y": 7.5, "z": Z_PARKING_TOP, "arm_az_deg": 0.0},
        {"x": -185.0, "y": -8.5, "z": Z_PARKING_TOP, "arm_az_deg": 90.0},
        {"x": -146.0, "y": -31.0, "z": Z_PARKING_TOP, "arm_az_deg": 90.0},
    ]
    foodkart_tables = [
        {"x": -122.0, "y": -23.0, "z": -0.095, "rot_z": 0.0},
        {"x": -112.0, "y": -23.0, "z": -0.095, "rot_z": 0.0},
        {"x": -122.0, "y": -17.2, "z": -0.095, "rot_z": 90.0},
        {"x": -112.0, "y": -17.2, "z": -0.095, "rot_z": 90.0},
        {"x": -122.0, "y": -11.5, "z": -0.095, "rot_z": 0.0},
        {"x": -112.0, "y": -11.5, "z": -0.095, "rot_z": 0.0},
    ]
    return {
        "benches": benches,
        "trash_bins": trash_bins,
        "parking_lamps": parking_lamps,
        "foodkart_tables": foodkart_tables,
    }


# ==============================================================================
# PARTE B — CONSTRUCTOR BLENDER 3.6.23 LTS (IMPORTA bpy BAJO DEMANDA)
# ==============================================================================
def _clear_scene_and_setup_collections() -> dict[str, Any]:
    import bpy  # type: ignore

    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for col in list(bpy.context.scene.collection.children):
        bpy.context.scene.collection.children.unlink(col)
    for col in list(bpy.data.collections):
        if col.users == 0:
            bpy.data.collections.remove(col)

    return {name: make_col(name) for name in ALLOWED_COLLECTIONS}


def _find_pbr_map(slug: str, map_key: str, prefer_res: str = "2k") -> Path | None:
    """Busca mapas PBR 2K/1K primero en la carpeta aislada M3 y luego en `pbr_fachada/` (Poly Haven y ambientCG)."""
    res_order = ("1k", "2k", "") if str(prefer_res).lower() == "1k" else ("2k", "1k", "")
    key_aliases = {
        "diff": ("diff", "color"),
        "rough": ("rough", "roughness"),
        "nor_gl": ("nor_gl", "normalgl"),
        "ao": ("ao", "ambientocclusion"),
        "metal": ("metal", "metalness"),
    }
    aliases = key_aliases.get(map_key.lower(), (map_key.lower(),))
    for base in (TEX_M3_DIR / slug, TEX_FACH_DIR / slug):
        if not base.is_dir():
            continue
        for ext in ("jpg", "jpeg", "png"):
            for res in res_order:
                pat = f"*{map_key}*{res}.{ext}" if res else f"*{map_key}*.{ext}"
                hits = sorted(base.glob(pat))
                if hits:
                    return hits[0]
        # Fallback case-insensitive para paquetes ambientCG (*_1K-JPG_Color.jpg, *_NormalGL.jpg, etc.)
        files = sorted(p for p in base.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"})
        for res in res_order:
            for ak in aliases:
                for p in files:
                    nm = p.stem.lower()
                    if (nm.endswith(f"_{ak}") or f"_{ak}_" in nm) and (not res or res in nm):
                        return p
    return None


def _load_img_pbr(path: Path, colorspace: str = "sRGB") -> Any:
    import bpy  # type: ignore

    img = bpy.data.images.load(str(path.resolve()), check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def _make_texset_pbr_mat(
    name: str,
    slug: str,
    uv_scale: tuple[float, float, float] = (0.4, 0.4, 0.4),
    tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
    tint_fac: float = 0.0,
    val_mult: float = 1.0,
    sat_mult: float = 1.0,
    normal_strength: float = 0.9,
    rough_mult: float = 0.92,
    rough_add: float = 0.05,
    specular_val: float = 0.30,
    ao_fac: float = 0.55,
    macro_scale: float = 0.06,
    macro_fac: float = 0.38,
    use_metal_map: bool = False,
    metallic_fallback: float = 0.0,
    prefer_res: str = "2k",
) -> Any | None:
    """Construye un material PBR real (sRGB en Diffuse, Non-Color en Rough/Normal/AO/Metal) en Blender 3.6."""
    import bpy  # type: ignore

    p_diff = _find_pbr_map(slug, "diff", prefer_res=prefer_res)
    if p_diff is None:
        return None
    p_rough = _find_pbr_map(slug, "rough", prefer_res=prefer_res)
    p_nor = _find_pbr_map(slug, "nor_gl", prefer_res=prefer_res)
    p_ao = _find_pbr_map(slug, "ao", prefer_res=prefer_res) if ao_fac > 0.0 else None
    p_met = _find_pbr_map(slug, "metal", prefer_res=prefer_res) if use_metal_map else None

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    if bsdf is None:
        raise RuntimeError(f"Material '{name}' no contiene nodo BSDF_PRINCIPLED.")

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = uv_scale
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    def _img_node(path: Path, cs: str):
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = _load_img_pbr(path, colorspace=cs)
        tn.projection = "BOX"
        tn.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        return tn

    t_diff = _img_node(p_diff, "sRGB")
    color_sock = t_diff.outputs["Color"]

    if p_ao is not None and ao_fac > 0.0:
        t_ao = _img_node(p_ao, "Non-Color")
        mx_ao = nt.nodes.new("ShaderNodeMixRGB")
        mx_ao.blend_type = "MULTIPLY"
        mx_ao.inputs["Fac"].default_value = float(ao_fac)
        nt.links.new(color_sock, mx_ao.inputs["Color1"])
        nt.links.new(t_ao.outputs["Color"], mx_ao.inputs["Color2"])
        color_sock = mx_ao.outputs["Color"]

    if tint_fac > 0.0:
        mx_t = nt.nodes.new("ShaderNodeMixRGB")
        mx_t.blend_type = "MULTIPLY"
        mx_t.inputs["Fac"].default_value = float(tint_fac)
        mx_t.inputs["Color2"].default_value = (*tint, 1.0)
        nt.links.new(color_sock, mx_t.inputs["Color1"])
        color_sock = mx_t.outputs["Color"]

    if abs(val_mult - 1.0) > 1e-3 or abs(sat_mult - 1.0) > 1e-3:
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = float(sat_mult)
        hsv.inputs["Value"].default_value = float(val_mult)
        nt.links.new(color_sock, hsv.inputs["Color"])
        color_sock = hsv.outputs["Color"]

    if macro_fac > 0.0 and macro_scale > 0.0:
        n_mac = nt.nodes.new("ShaderNodeTexNoise")
        n_mac.inputs["Scale"].default_value = float(macro_scale)
        n_mac.inputs["Detail"].default_value = 5.0
        n_mac.inputs["Roughness"].default_value = 0.62
        nt.links.new(tc.outputs["Object"], n_mac.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.25
        ramp.color_ramp.elements[0].color = (0.76, 0.76, 0.76, 1.0)
        ramp.color_ramp.elements[1].position = 0.78
        ramp.color_ramp.elements[1].color = (1.18, 1.16, 1.14, 1.0)
        nt.links.new(n_mac.outputs["Fac"], ramp.inputs["Fac"])
        mx_m = nt.nodes.new("ShaderNodeMixRGB")
        mx_m.blend_type = "MULTIPLY"
        mx_m.inputs["Fac"].default_value = float(macro_fac)
        nt.links.new(color_sock, mx_m.inputs["Color1"])
        nt.links.new(ramp.outputs["Color"], mx_m.inputs["Color2"])
        color_sock = mx_m.outputs["Color"]

    nt.links.new(color_sock, bsdf.inputs["Base Color"])

    if p_rough is not None:
        t_rgh = _img_node(p_rough, "Non-Color")
        m_r = nt.nodes.new("ShaderNodeMath")
        m_r.operation = "MULTIPLY_ADD"
        m_r.use_clamp = True
        m_r.inputs[1].default_value = float(rough_mult)
        m_r.inputs[2].default_value = float(rough_add)
        nt.links.new(t_rgh.outputs["Color"], m_r.inputs[0])
        nt.links.new(m_r.outputs["Value"], bsdf.inputs["Roughness"])

    if p_met is not None:
        t_met = _img_node(p_met, "Non-Color")
        nt.links.new(t_met.outputs["Color"], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Metallic"].default_value = float(metallic_fallback)

    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = float(specular_val)

    if p_nor is not None:
        t_nor = _img_node(p_nor, "Non-Color")
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = float(normal_strength)
        nt.links.new(t_nor.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _make_blended_asphalt_mat(
    name: str,
    brightness_mult: float = 0.68,
    wear_fac: float = 0.45,
    normal_strength: float = 1.0,
) -> Any | None:
    """Mezcla multi-escala de `asphalt_02` + `asphalt_04` 2K (mismo patrón anti-tiling de Fachada 360)."""
    import bpy  # type: ignore

    p_d1, p_r1, p_n1, p_a1 = (_find_pbr_map("asphalt_02", k) for k in ("diff", "rough", "nor_gl", "ao"))
    p_d2, p_r2, p_n2 = (_find_pbr_map("asphalt_04", k) for k in ("diff", "rough", "nor_gl"))
    if not all((p_d1, p_r1, p_n1, p_a1, p_d2, p_r2, p_n2)):
        return None

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    if bsdf is None:
        raise RuntimeError(f"Material '{name}' no contiene nodo BSDF_PRINCIPLED.")

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp1 = nt.nodes.new("ShaderNodeMapping")
    mp1.inputs["Scale"].default_value = (0.42, 0.42, 0.42)
    mp2 = nt.nodes.new("ShaderNodeMapping")
    mp2.inputs["Scale"].default_value = (0.31, 0.31, 0.31)
    mp2.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(37.0))
    nt.links.new(tc.outputs["Object"], mp1.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], mp2.inputs["Vector"])

    def _tex(path: Path, cs: str, mp_node: Any):
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = _load_img_pbr(path, colorspace=cs)
        tn.projection = "BOX"
        tn.projection_blend = 0.25
        nt.links.new(mp_node.outputs["Vector"], tn.inputs["Vector"])
        return tn

    d1, r1, n1, ao1 = _tex(p_d1, "sRGB", mp1), _tex(p_r1, "Non-Color", mp1), _tex(p_n1, "Non-Color", mp1), _tex(p_a1, "Non-Color", mp1)
    d2, r2, n2 = _tex(p_d2, "sRGB", mp2), _tex(p_r2, "Non-Color", mp2), _tex(p_n2, "Non-Color", mp2)

    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.inputs["Scale"].default_value = 0.072
    n_mac.inputs["Detail"].default_value = 5.0
    n_mac.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Object"], n_mac.inputs["Vector"])

    ramp_m = nt.nodes.new("ShaderNodeValToRGB")
    ramp_m.color_ramp.elements[0].position = 0.28
    ramp_m.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_m.color_ramp.elements[1].position = 0.72
    ramp_m.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(n_mac.outputs["Fac"], ramp_m.inputs["Fac"])

    mx_d = nt.nodes.new("ShaderNodeMixRGB")
    nt.links.new(ramp_m.outputs["Color"], mx_d.inputs["Fac"])
    nt.links.new(d1.outputs["Color"], mx_d.inputs["Color1"])
    nt.links.new(d2.outputs["Color"], mx_d.inputs["Color2"])

    mx_ao = nt.nodes.new("ShaderNodeMixRGB")
    mx_ao.blend_type = "MULTIPLY"
    mx_ao.inputs["Fac"].default_value = 0.55
    nt.links.new(mx_d.outputs["Color"], mx_ao.inputs["Color1"])
    nt.links.new(ao1.outputs["Color"], mx_ao.inputs["Color2"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 0.85
    hsv.inputs["Value"].default_value = float(brightness_mult)
    nt.links.new(mx_ao.outputs["Color"], hsv.inputs["Color"])

    n_var = nt.nodes.new("ShaderNodeTexNoise")
    n_var.inputs["Scale"].default_value = 0.038
    n_var.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n_var.inputs["Vector"])
    r_var = nt.nodes.new("ShaderNodeValToRGB")
    r_var.color_ramp.elements[0].position = 0.25
    r_var.color_ramp.elements[0].color = (0.76, 0.76, 0.77, 1.0)
    r_var.color_ramp.elements[1].position = 0.78
    r_var.color_ramp.elements[1].color = (1.16, 1.15, 1.13, 1.0)
    nt.links.new(n_var.outputs["Fac"], r_var.inputs["Fac"])

    mx_v = nt.nodes.new("ShaderNodeMixRGB")
    mx_v.blend_type = "MULTIPLY"
    mx_v.inputs["Fac"].default_value = float(wear_fac)
    nt.links.new(hsv.outputs["Color"], mx_v.inputs["Color1"])
    nt.links.new(r_var.outputs["Color"], mx_v.inputs["Color2"])
    nt.links.new(mx_v.outputs["Color"], bsdf.inputs["Base Color"])

    mx_r = nt.nodes.new("ShaderNodeMixRGB")
    nt.links.new(ramp_m.outputs["Color"], mx_r.inputs["Fac"])
    nt.links.new(r1.outputs["Color"], mx_r.inputs["Color1"])
    nt.links.new(r2.outputs["Color"], mx_r.inputs["Color2"])
    m_r = nt.nodes.new("ShaderNodeMath")
    m_r.operation = "MULTIPLY_ADD"
    m_r.use_clamp = True
    m_r.inputs[1].default_value = 0.85
    m_r.inputs[2].default_value = 0.12
    nt.links.new(mx_r.outputs["Color"], m_r.inputs[0])
    nt.links.new(m_r.outputs["Value"], bsdf.inputs["Roughness"])
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.34

    mx_n = nt.nodes.new("ShaderNodeMixRGB")
    nt.links.new(ramp_m.outputs["Color"], mx_n.inputs["Fac"])
    nt.links.new(n1.outputs["Color"], mx_n.inputs["Color1"])
    nt.links.new(n2.outputs["Color"], mx_n.inputs["Color2"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = float(normal_strength)
    nt.links.new(mx_n.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _make_ortho_with_pbr_mat(
    name: str,
    ortho_path: Path,
    ortho_val: float = 0.82,
    ortho_sat: float = 1.12,
    detail_slug: str = "aerial_grass_rock",
    normal_strength: float = 0.45,
    prefer_res: str = "1k",
) -> Any:
    """Combina ortofoto calibrada (sRGB) con micro-normal y rugosidad 1K reales (Non-Color)."""
    import bpy  # type: ignore

    mat = _make_pbr_mat(
        name,
        (0.45, 0.43, 0.36, 1.0),
        roughness=0.92,
        color_tex=ortho_path,
        ortho_val=ortho_val,
        ortho_sat=ortho_sat,
    )
    p_nor = _find_pbr_map(detail_slug, "nor_gl", prefer_res=prefer_res)
    p_rgh = _find_pbr_map(detail_slug, "rough", prefer_res=prefer_res)
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    if bsdf is None or (p_nor is None and p_rgh is None):
        return mat

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.28, 0.28, 0.28)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    if p_rgh is not None:
        tr = nt.nodes.new("ShaderNodeTexImage")
        tr.image = _load_img_pbr(p_rgh, colorspace="Non-Color")
        tr.projection = "BOX"
        tr.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], tr.inputs["Vector"])
        m_r = nt.nodes.new("ShaderNodeMath")
        m_r.operation = "MULTIPLY_ADD"
        m_r.use_clamp = True
        m_r.inputs[1].default_value = 0.35
        m_r.inputs[2].default_value = 0.65
        nt.links.new(tr.outputs["Color"], m_r.inputs[0])
        nt.links.new(m_r.outputs["Value"], bsdf.inputs["Roughness"])

    if p_nor is not None:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = _load_img_pbr(p_nor, colorspace="Non-Color")
        tn.projection = "BOX"
        tn.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = float(normal_strength)
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _make_park_lawn_mat(name: str = "M3_Cesped_Parque_Realista", prefer_res: str = "1k") -> Any:
    """
    Césped de parque cuidado y realista en espacio `Object` (BOX projection)
    usando `aerial_grass_rock` 1K. Calibrado a sRGB ~(82, 99, 55) (G/R=1.20),
    Specular=0.08 y Roughness 0.88..0.94 para eliminar verde neón, brillo plástico
    y rebote verde bajo las cubiertas metálicas.
    """
    import bpy  # type: ignore

    p_diff = _find_pbr_map("aerial_grass_rock", "diff", prefer_res=prefer_res)
    p_rgh = _find_pbr_map("aerial_grass_rock", "rough", prefer_res=prefer_res)
    p_nor = _find_pbr_map("aerial_grass_rock", "nor_gl", prefer_res=prefer_res)
    if p_diff is None:
        return _make_pbr_mat(
            name,
            (0.028, 0.042, 0.012, 1.0),
            roughness=0.92,
            color_b=(0.040, 0.056, 0.018, 1.0),
            noise_scale=0.08,
            bump_strength=0.14,
        )

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp1 = nt.nodes.new("ShaderNodeMapping")
    mp1.inputs["Scale"].default_value = (0.75, 0.75, 0.75)
    mp1.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(11.0))
    mp2 = nt.nodes.new("ShaderNodeMapping")
    mp2.inputs["Scale"].default_value = (0.28, 0.28, 0.28)
    mp2.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(59.0))
    nt.links.new(tc.outputs["Object"], mp1.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], mp2.inputs["Vector"])

    def _tex(path: Path, cs: str, mp_node: Any):
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = _load_img_pbr(path, colorspace=cs)
        tn.projection = "BOX"
        tn.projection_blend = 0.28
        nt.links.new(mp_node.outputs["Vector"], tn.inputs["Vector"])
        return tn

    d1, d2 = _tex(p_diff, "sRGB", mp1), _tex(p_diff, "sRGB", mp2)
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.inputs["Scale"].default_value = 0.055
    n_mac.inputs["Detail"].default_value = 5.0
    n_mac.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Object"], n_mac.inputs["Vector"])

    ramp_m = nt.nodes.new("ShaderNodeValToRGB")
    ramp_m.color_ramp.elements[0].position = 0.22
    ramp_m.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_m.color_ramp.elements[1].position = 0.78
    ramp_m.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(n_mac.outputs["Fac"], ramp_m.inputs["Fac"])

    mx_d = nt.nodes.new("ShaderNodeMixRGB")
    nt.links.new(ramp_m.outputs["Color"], mx_d.inputs["Fac"])
    nt.links.new(d1.outputs["Color"], mx_d.inputs["Color1"])
    nt.links.new(d2.outputs["Color"], mx_d.inputs["Color2"])

    hsv_p = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_p.inputs["Hue"].default_value = 0.562
    hsv_p.inputs["Saturation"].default_value = 0.66
    hsv_p.inputs["Value"].default_value = 0.28
    nt.links.new(mx_d.outputs["Color"], hsv_p.inputs["Color"])

    mx_t = nt.nodes.new("ShaderNodeMixRGB")
    mx_t.blend_type = "MULTIPLY"
    mx_t.inputs["Fac"].default_value = 0.72
    mx_t.inputs["Color2"].default_value = (0.46, 0.84, 0.48, 1.0)
    nt.links.new(hsv_p.outputs["Color"], mx_t.inputs["Color1"])

    n_patch = nt.nodes.new("ShaderNodeTexNoise")
    n_patch.inputs["Scale"].default_value = 0.075
    n_patch.inputs["Detail"].default_value = 4.0
    n_patch.inputs["Roughness"].default_value = 0.58
    nt.links.new(tc.outputs["Object"], n_patch.inputs["Vector"])

    r_patch = nt.nodes.new("ShaderNodeValToRGB")
    r_patch.color_ramp.elements[0].position = 0.24
    r_patch.color_ramp.elements[0].color = (0.86, 0.88, 0.82, 1.0)
    r_patch.color_ramp.elements[1].position = 0.78
    r_patch.color_ramp.elements[1].color = (1.08, 1.08, 0.98, 1.0)
    nt.links.new(n_patch.outputs["Fac"], r_patch.inputs["Fac"])

    mx_p = nt.nodes.new("ShaderNodeMixRGB")
    mx_p.blend_type = "MULTIPLY"
    mx_p.inputs["Fac"].default_value = 0.45
    nt.links.new(mx_t.outputs["Color"], mx_p.inputs["Color1"])
    nt.links.new(r_patch.outputs["Color"], mx_p.inputs["Color2"])
    nt.links.new(mx_p.outputs["Color"], bsdf.inputs["Base Color"])

    if p_rgh is not None:
        r1 = _tex(p_rgh, "Non-Color", mp1)
        m_r = nt.nodes.new("ShaderNodeMath")
        m_r.operation = "MULTIPLY_ADD"
        m_r.use_clamp = True
        m_r.inputs[1].default_value = 0.06
        m_r.inputs[2].default_value = 0.88
        nt.links.new(r1.outputs["Color"], m_r.inputs[0])
        nt.links.new(m_r.outputs["Value"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.92

    bsdf.inputs["Metallic"].default_value = 0.0
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.08
    if "Sheen" in bsdf.inputs:
        bsdf.inputs["Sheen"].default_value = 0.0
    if "Clearcoat" in bsdf.inputs:
        bsdf.inputs["Clearcoat"].default_value = 0.0
    if "Subsurface" in bsdf.inputs:
        bsdf.inputs["Subsurface"].default_value = 0.0

    normal_sock = None
    if p_nor is not None:
        n1, n2 = _tex(p_nor, "Non-Color", mp1), _tex(p_nor, "Non-Color", mp2)
        mx_n = nt.nodes.new("ShaderNodeMixRGB")
        nt.links.new(ramp_m.outputs["Color"], mx_n.inputs["Fac"])
        nt.links.new(n1.outputs["Color"], mx_n.inputs["Color1"])
        nt.links.new(n2.outputs["Color"], mx_n.inputs["Color2"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 0.50
        nt.links.new(mx_n.outputs["Color"], nm.inputs["Color"])
        normal_sock = nm.outputs["Normal"]

    n_micro = nt.nodes.new("ShaderNodeTexNoise")
    n_micro.inputs["Scale"].default_value = 45.0
    n_micro.inputs["Detail"].default_value = 10.0
    n_micro.inputs["Roughness"].default_value = 0.72
    nt.links.new(tc.outputs["Object"], n_micro.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.18
    bump.inputs["Distance"].default_value = 0.015
    nt.links.new(n_micro.outputs["Fac"], bump.inputs["Height"])
    if normal_sock is not None:
        nt.links.new(normal_sock, bump.inputs["Normal"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    print(f"[OK] {name} construido (Object-space dual-angle, sRGB~(82,99,55), Spec=0.08)", flush=True)
    return mat


def _harmonize_appended_sports_materials(col_dep: Any, meadow_mat: Any | None = None) -> None:
    """
    Reemplaza SOLO en memoria dentro de M3 el material de césped heredado en
    `Parcela_Cesped*` y cualquier slot cuyo material contenga `'cesped'` por
    la misma instancia `M3_Grama_Silvestre` en World Space (integración total sin
    costura, sin tocar árboles/palmeras/arbustos ni el `.blend` fuente en disco).
    """
    target_mat = meadow_mat if meadow_mat is not None else _make_wild_meadow_grass_mat("M3_Grama_Silvestre")
    replaced = 0
    for obj in col_dep.objects:
        if obj.type != "MESH" or not obj.data:
            continue
        is_parcela = obj.name.startswith("Parcela_Cesped")
        for idx, slot_mat in enumerate(obj.data.materials):
            orig_name = slot_mat.name if slot_mat is not None else "<None>"
            if is_parcela or ("cesped" in orig_name.lower()):
                obj.data.materials[idx] = target_mat
                replaced += 1
                print(f"[OK] Slot césped reemplazado en '{obj.name}[{idx}]': '{orig_name}' -> '{target_mat.name}'", flush=True)
    print(f"[OK] _harmonize_appended_sports_materials completado: {replaced} slots reemplazados", flush=True)


def _make_wild_meadow_grass_mat(
    name: str = "M3_Grama_Silvestre",
    prefer_res: str = "1k",
) -> Any:
    """
    Fina grama silvestre costera realista en espacio mundial (`Geometry.Position`,
    BOX projection) usando `aerial_grass_rock` 1K dual-rotado SIN barro agrietado
    (`dry_ground_01`). Permite continuidad exacta entre `Parcela_Cesped_80x40` y
    `M3_Grama_Silvestre_*` sin costuras ni cambio de escala.
    """
    import bpy  # type: ignore

    p_diff = _find_pbr_map("aerial_grass_rock", "diff", prefer_res=prefer_res)
    p_rgh = _find_pbr_map("aerial_grass_rock", "rough", prefer_res=prefer_res)
    p_nor = _find_pbr_map("aerial_grass_rock", "nor_gl", prefer_res=prefer_res)
    if p_diff is None:
        return _make_pbr_mat(
            name,
            (0.031, 0.040, 0.014, 1.0),
            roughness=0.92,
            color_b=(0.046, 0.050, 0.022, 1.0),
            noise_scale=0.065,
            bump_strength=0.14,
        )

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    if bsdf is None:
        raise RuntimeError(f"Material '{name}' no contiene nodo BSDF_PRINCIPLED.")

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    mp1 = nt.nodes.new("ShaderNodeMapping")
    mp1.inputs["Scale"].default_value = (0.38, 0.38, 0.38)
    mp1.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(9.0))
    mp2 = nt.nodes.new("ShaderNodeMapping")
    mp2.inputs["Scale"].default_value = (0.14, 0.14, 0.14)
    mp2.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(57.0))
    nt.links.new(geom.outputs["Position"], mp1.inputs["Vector"])
    nt.links.new(geom.outputs["Position"], mp2.inputs["Vector"])

    def _tex(path: Path, cs: str, mp_node: Any):
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = _load_img_pbr(path, colorspace=cs)
        tn.projection = "BOX"
        tn.projection_blend = 0.28
        nt.links.new(mp_node.outputs["Vector"], tn.inputs["Vector"])
        return tn

    d1, d2 = _tex(p_diff, "sRGB", mp1), _tex(p_diff, "sRGB", mp2)
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.inputs["Scale"].default_value = 0.028
    n_mac.inputs["Detail"].default_value = 6.0
    n_mac.inputs["Roughness"].default_value = 0.62
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    ramp_m = nt.nodes.new("ShaderNodeValToRGB")
    ramp_m.color_ramp.elements[0].position = 0.22
    ramp_m.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_m.color_ramp.elements[1].position = 0.78
    ramp_m.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(n_mac.outputs["Fac"], ramp_m.inputs["Fac"])

    mx_d = nt.nodes.new("ShaderNodeMixRGB")
    nt.links.new(ramp_m.outputs["Color"], mx_d.inputs["Fac"])
    nt.links.new(d1.outputs["Color"], mx_d.inputs["Color1"])
    nt.links.new(d2.outputs["Color"], mx_d.inputs["Color2"])

    hsv_g = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_g.inputs["Hue"].default_value = 0.548
    hsv_g.inputs["Saturation"].default_value = 0.58
    hsv_g.inputs["Value"].default_value = 0.27
    nt.links.new(mx_d.outputs["Color"], hsv_g.inputs["Color"])

    mx_t = nt.nodes.new("ShaderNodeMixRGB")
    mx_t.blend_type = "MULTIPLY"
    mx_t.inputs["Fac"].default_value = 0.68
    mx_t.inputs["Color2"].default_value = (0.54, 0.82, 0.52, 1.0)
    nt.links.new(hsv_g.outputs["Color"], mx_t.inputs["Color1"])

    n_patch = nt.nodes.new("ShaderNodeTexNoise")
    n_patch.inputs["Scale"].default_value = 0.018
    n_patch.inputs["Detail"].default_value = 6.0
    n_patch.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_patch.inputs["Vector"])
    r_patch = nt.nodes.new("ShaderNodeValToRGB")
    r_patch.color_ramp.elements[0].position = 0.34
    r_patch.color_ramp.elements[0].color = (0.86, 0.94, 0.82, 1.0)
    r_patch.color_ramp.elements[1].position = 0.78
    r_patch.color_ramp.elements[1].color = (1.06, 0.96, 0.78, 1.0)
    nt.links.new(n_patch.outputs["Fac"], r_patch.inputs["Fac"])

    mx_p = nt.nodes.new("ShaderNodeMixRGB")
    mx_p.blend_type = "MULTIPLY"
    mx_p.inputs["Fac"].default_value = 0.55
    nt.links.new(mx_t.outputs["Color"], mx_p.inputs["Color1"])
    nt.links.new(r_patch.outputs["Color"], mx_p.inputs["Color2"])
    nt.links.new(mx_p.outputs["Color"], bsdf.inputs["Base Color"])

    if p_rgh is not None:
        r1 = _tex(p_rgh, "Non-Color", mp1)
        m_r = nt.nodes.new("ShaderNodeMath")
        m_r.operation = "MULTIPLY_ADD"
        m_r.use_clamp = True
        m_r.inputs[1].default_value = 0.08
        m_r.inputs[2].default_value = 0.88
        nt.links.new(r1.outputs["Color"], m_r.inputs[0])
        nt.links.new(m_r.outputs["Value"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.92

    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.09

    normal_sock = None
    if p_nor is not None:
        n1, n2 = _tex(p_nor, "Non-Color", mp1), _tex(p_nor, "Non-Color", mp2)
        mx_n = nt.nodes.new("ShaderNodeMixRGB")
        nt.links.new(ramp_m.outputs["Color"], mx_n.inputs["Fac"])
        nt.links.new(n1.outputs["Color"], mx_n.inputs["Color1"])
        nt.links.new(n2.outputs["Color"], mx_n.inputs["Color2"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 0.55
        nt.links.new(mx_n.outputs["Color"], nm.inputs["Color"])
        normal_sock = nm.outputs["Normal"]

    n_micro = nt.nodes.new("ShaderNodeTexNoise")
    n_micro.inputs["Scale"].default_value = 28.0
    n_micro.inputs["Detail"].default_value = 8.0
    n_micro.inputs["Roughness"].default_value = 0.70
    nt.links.new(geom.outputs["Position"], n_micro.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.14
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(n_micro.outputs["Fac"], bump.inputs["Height"])
    if normal_sock is not None:
        nt.links.new(normal_sock, bump.inputs["Normal"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    print(f"[OK] {name} construido (World Space Position, fina grama silvestre sin costuras)", flush=True)
    return mat


def _make_wild_meadow_horizon_mat(name: str = "M3_Grama_Contexto_Extendido") -> Any:
    """
    Sabana costera cohesiva SVBC para el horizonte 3.6x3.2 km SIN barro agrietado
    ni tiling cuadriculado. Calibrado matemáticamente a sRGB ~(89, 91, 69) (G/R=1.02).
    """
    import bpy  # type: ignore

    p_diff = _find_pbr_map("aerial_grass_rock", "diff", prefer_res="1k")
    p_rgh = _find_pbr_map("aerial_grass_rock", "rough", prefer_res="1k")
    p_nor = _find_pbr_map("aerial_grass_rock", "nor_gl", prefer_res="1k")
    if p_diff is None:
        return _make_pbr_mat(
            name,
            (0.034, 0.035, 0.019, 1.0),
            roughness=0.94,
            color_b=(0.056, 0.054, 0.032, 1.0),
            noise_scale=0.02,
            bump_strength=0.10,
        )

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    if bsdf is None:
        raise RuntimeError(f"Material '{name}' no contiene nodo BSDF_PRINCIPLED.")

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp1 = nt.nodes.new("ShaderNodeMapping")
    mp1.inputs["Scale"].default_value = (0.019, 0.019, 0.019)
    mp1.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(13.0))
    mp2 = nt.nodes.new("ShaderNodeMapping")
    mp2.inputs["Scale"].default_value = (0.0073, 0.0073, 0.0073)
    mp2.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(61.0))
    nt.links.new(tc.outputs["Object"], mp1.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], mp2.inputs["Vector"])

    def _tex(path: Path, cs: str, mp_node: Any):
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = _load_img_pbr(path, colorspace=cs)
        tn.projection = "BOX"
        tn.projection_blend = 0.30
        nt.links.new(mp_node.outputs["Vector"], tn.inputs["Vector"])
        return tn

    d1, d2 = _tex(p_diff, "sRGB", mp1), _tex(p_diff, "sRGB", mp2)
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.inputs["Scale"].default_value = 0.007
    n_mac.inputs["Detail"].default_value = 5.0
    n_mac.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Object"], n_mac.inputs["Vector"])

    ramp_m = nt.nodes.new("ShaderNodeValToRGB")
    ramp_m.color_ramp.elements[0].position = 0.22
    ramp_m.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_m.color_ramp.elements[1].position = 0.78
    ramp_m.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(n_mac.outputs["Fac"], ramp_m.inputs["Fac"])

    mx_d = nt.nodes.new("ShaderNodeMixRGB")
    nt.links.new(ramp_m.outputs["Color"], mx_d.inputs["Fac"])
    nt.links.new(d1.outputs["Color"], mx_d.inputs["Color1"])
    nt.links.new(d2.outputs["Color"], mx_d.inputs["Color2"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Hue"].default_value = 0.530
    hsv.inputs["Saturation"].default_value = 0.45
    hsv.inputs["Value"].default_value = 0.25
    nt.links.new(mx_d.outputs["Color"], hsv.inputs["Color"])

    mx_t = nt.nodes.new("ShaderNodeMixRGB")
    mx_t.blend_type = "MULTIPLY"
    mx_t.inputs["Fac"].default_value = 0.58
    mx_t.inputs["Color2"].default_value = (0.64, 0.78, 0.58, 1.0)
    nt.links.new(hsv.outputs["Color"], mx_t.inputs["Color1"])

    n_patch = nt.nodes.new("ShaderNodeTexNoise")
    n_patch.inputs["Scale"].default_value = 0.0028
    n_patch.inputs["Detail"].default_value = 5.0
    n_patch.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Object"], n_patch.inputs["Vector"])
    r_patch = nt.nodes.new("ShaderNodeValToRGB")
    r_patch.color_ramp.elements[0].position = 0.25
    r_patch.color_ramp.elements[0].color = (0.78, 0.84, 0.72, 1.0)
    r_patch.color_ramp.elements[1].position = 0.76
    r_patch.color_ramp.elements[1].color = (1.10, 1.02, 0.86, 1.0)
    nt.links.new(n_patch.outputs["Fac"], r_patch.inputs["Fac"])

    mx_p = nt.nodes.new("ShaderNodeMixRGB")
    mx_p.blend_type = "MULTIPLY"
    mx_p.inputs["Fac"].default_value = 0.65
    nt.links.new(mx_t.outputs["Color"], mx_p.inputs["Color1"])
    nt.links.new(r_patch.outputs["Color"], mx_p.inputs["Color2"])
    nt.links.new(mx_p.outputs["Color"], bsdf.inputs["Base Color"])

    if p_rgh is not None:
        r1 = _tex(p_rgh, "Non-Color", mp1)
        m_r = nt.nodes.new("ShaderNodeMath")
        m_r.operation = "MULTIPLY_ADD"
        m_r.use_clamp = True
        m_r.inputs[1].default_value = 0.06
        m_r.inputs[2].default_value = 0.90
        nt.links.new(r1.outputs["Color"], m_r.inputs[0])
        nt.links.new(m_r.outputs["Value"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.94

    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.08

    if p_nor is not None:
        n1, n2 = _tex(p_nor, "Non-Color", mp1), _tex(p_nor, "Non-Color", mp2)
        mx_n = nt.nodes.new("ShaderNodeMixRGB")
        nt.links.new(ramp_m.outputs["Color"], mx_n.inputs["Fac"])
        nt.links.new(n1.outputs["Color"], mx_n.inputs["Color1"])
        nt.links.new(n2.outputs["Color"], mx_n.inputs["Color2"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 0.14
        nt.links.new(mx_n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _make_highway_asphalt_mat(name: str = "M3_Asfalto_Vial_PBR") -> Any:
    """
    Asfalto vial 2K en espacio `Object` combinado con huellas longitudinales de
    rodamiento y bordes polvorientos guiados por `UV.y` (`0..1`) de `_create_extruded_ribbon`.
    """
    import bpy  # type: ignore

    mat = _make_texset_pbr_mat(
        name,
        "asphalt_02",
        uv_scale=(0.38, 0.38, 0.38),
        val_mult=0.35,
        sat_mult=0.52,
        normal_strength=1.25,
        rough_mult=0.80,
        rough_add=0.14,
        specular_val=0.26,
        ao_fac=0.0,
        macro_scale=0.048,
        macro_fac=0.52,
        prefer_res="2k",
    ) or _make_pbr_mat(
        name,
        (0.055, 0.058, 0.064, 1.0),
        roughness=0.84,
        color_b=(0.095, 0.098, 0.105, 1.0),
        noise_scale=0.75,
        bump_strength=0.18,
    )
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    if bsdf is None:
        return mat
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position = 0.0
    els[0].color = (1.03, 1.01, 0.98, 1.0)
    els[1].position = 1.0
    els[1].color = (1.03, 1.01, 0.98, 1.0)
    for pos, col_rgba in (
        (0.10, (0.98, 0.98, 0.98, 1.0)),
        (0.28, (0.88, 0.88, 0.90, 1.0)),
        (0.50, (0.98, 0.98, 0.98, 1.0)),
        (0.72, (0.88, 0.88, 0.90, 1.0)),
        (0.90, (0.98, 0.98, 0.98, 1.0)),
    ):
        e = els.new(pos)
        e.color = col_rgba
    nt.links.new(sep.outputs["Y"], ramp.inputs["Fac"])

    bc = bsdf.inputs["Base Color"]
    mx = nt.nodes.new("ShaderNodeMixRGB")
    mx.blend_type = "MULTIPLY"
    mx.inputs["Fac"].default_value = 0.24
    if bc.is_linked:
        src_c = bc.links[0].from_socket
        nt.links.remove(bc.links[0])
        nt.links.new(src_c, mx.inputs["Color1"])
    else:
        mx.inputs["Color1"].default_value = tuple(bc.default_value)
    nt.links.new(ramp.outputs["Color"], mx.inputs["Color2"])
    nt.links.new(mx.outputs["Color"], bc)
    return mat


def _make_junction_asphalt_mat(name: str = "M3_Asfalto_Interseccion_PBR") -> Any:
    """
    Asfalto vial 2K para losas de intersección y embocadura en espacio `Object`,
    emparejado 1:1 con `M3_Asfalto_Vial_PBR` sin rampa `UV.y` (0 parches claros).
    """
    return _make_texset_pbr_mat(
        name,
        "asphalt_02",
        uv_scale=(0.38, 0.38, 0.38),
        val_mult=0.345,
        sat_mult=0.52,
        normal_strength=1.25,
        rough_mult=0.80,
        rough_add=0.14,
        specular_val=0.26,
        ao_fac=0.0,
        macro_scale=0.048,
        macro_fac=0.52,
        prefer_res="2k",
    ) or _make_pbr_mat(
        name,
        (0.055, 0.058, 0.064, 1.0),
        roughness=0.84,
        color_b=(0.095, 0.098, 0.105, 1.0),
        noise_scale=0.75,
        bump_strength=0.18,
    )


def _make_plaza_water_mat(name: str = "M3_PlazaJAA_Agua") -> Any:
    """Agua reflectante realista azul-petróleo profundo con micro-ondulación sutil."""
    import bpy  # type: ignore

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    if bsdf is None:
        raise RuntimeError(f"Material '{name}' no contiene nodo BSDF_PRINCIPLED.")
    bsdf.inputs["Base Color"].default_value = (0.015, 0.065, 0.095, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.03
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.55
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 6.5
    noise.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.04
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _make_weathered_parking_concrete_mat(name: str = "M3_Concreto_Estacionamiento") -> Any:
    """
    Concreto envejecido de estacionamiento con juntas de dilatación 5.0x5.0 m
    (ref. `com_IMG_5860.png`) usando `ShaderNodeTexBrick` en espacio `Object`.
    """
    import bpy  # type: ignore

    mat = _make_texset_pbr_mat(
        name,
        "concrete_floor_worn_001",
        uv_scale=(0.34, 0.34, 0.34),
        tint=(0.94, 0.90, 0.82),
        tint_fac=0.42,
        val_mult=0.68,
        sat_mult=0.82,
        normal_strength=1.25,
        rough_mult=0.82,
        rough_add=0.14,
        specular_val=0.22,
        ao_fac=0.0,
        macro_scale=0.065,
        macro_fac=0.62,
        prefer_res="2k",
    ) or _make_pbr_mat(
        name,
        (0.24, 0.23, 0.21, 1.0),
        roughness=0.86,
        color_b=(0.33, 0.31, 0.28, 1.0),
        noise_scale=0.32,
        bump_strength=0.15,
    )
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    if bsdf is None:
        return mat
    tc = nt.nodes.new("ShaderNodeTexCoord")
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0
    brick.squash = 1.0
    brick.inputs["Scale"].default_value = 0.20  # paños 5.0 x 5.0 m
    brick.inputs["Brick Width"].default_value = 1.0
    brick.inputs["Row Height"].default_value = 1.0
    brick.inputs["Mortar Size"].default_value = 0.008
    brick.inputs["Mortar Smooth"].default_value = 0.25
    brick.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
    brick.inputs["Color2"].default_value = (0.96, 0.95, 0.93, 1.0)
    brick.inputs["Mortar"].default_value = (0.42, 0.40, 0.37, 1.0)
    nt.links.new(tc.outputs["Object"], brick.inputs["Vector"])

    bc = bsdf.inputs["Base Color"]
    mx_j = nt.nodes.new("ShaderNodeMixRGB")
    mx_j.blend_type = "MULTIPLY"
    mx_j.inputs["Fac"].default_value = 0.65
    if bc.is_linked:
        src_c = bc.links[0].from_socket
        nt.links.remove(bc.links[0])
        nt.links.new(src_c, mx_j.inputs["Color1"])
    else:
        mx_j.inputs["Color1"].default_value = tuple(bc.default_value)
    nt.links.new(brick.outputs["Color"], mx_j.inputs["Color2"])
    nt.links.new(mx_j.outputs["Color"], bc)
    return mat


def _make_sign_mat(name: str, sign_filename: str) -> Any | None:
    """Crea material de letrero comercial (sRGB) desde `textures/m3_macro_deportiva/`."""
    import bpy  # type: ignore

    p = TEX_M3_DIR / sign_filename
    if not p.is_file():
        return None
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    if bsdf is None:
        return None
    tc = nt.nodes.new("ShaderNodeTexImage")
    tc.image = _load_img_pbr(p, colorspace="sRGB")
    tc.extension = "CLIP"
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.38
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.35
    if "Emission" in bsdf.inputs and "Emission Strength" in bsdf.inputs:
        nt.links.new(tc.outputs["Color"], bsdf.inputs["Emission"])
        bsdf.inputs["Emission Strength"].default_value = 0.18
    return mat


def _create_sign_panel(
    name: str,
    cx: float,
    y_face: float,
    cz: float,
    width_m: float,
    height_m: float,
    mat: Any,
    col: Any,
    facing: str = "-Y",
) -> Any:
    """Crea un panel plano con UV `[0,1]` orientado correctamente (`-Y`, `+Y`, `+X`, `-X`)."""
    import bmesh  # type: ignore
    import bpy  # type: ignore

    hw, hh = width_m * 0.5, height_m * 0.5
    if facing == "-Y":
        pts = [(cx - hw, y_face, cz - hh), (cx + hw, y_face, cz - hh), (cx + hw, y_face, cz + hh), (cx - hw, y_face, cz + hh)]
    elif facing == "+Y":
        pts = [(cx + hw, y_face, cz - hh), (cx - hw, y_face, cz - hh), (cx - hw, y_face, cz + hh), (cx + hw, y_face, cz + hh)]
    elif facing == "+X":
        pts = [(cx, y_face - hw, cz - hh), (cx, y_face + hw, cz - hh), (cx, y_face + hw, cz + hh), (cx, y_face - hw, cz + hh)]
    else:  # "-X"
        pts = [(cx, y_face + hw, cz - hh), (cx, y_face - hw, cz - hh), (cx, y_face - hw, cz + hh), (cx, y_face + hw, cz + hh)]

    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in pts]
    f = bm.faces.new(vs)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for loop, uv in zip(f.loops, uvs):
        loop[uv_layer].uv = uv
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _cap_subsurf_mods(objs: Sequence[Any], max_level: int = 1) -> int:
    capped = 0
    for obj in objs:
        if obj is None or not hasattr(obj, "modifiers"):
            continue
        for mod in obj.modifiers:
            if mod.type == "SUBSURF":
                if mod.levels > max_level:
                    mod.levels = max_level
                    capped += 1
                if mod.render_levels > max_level:
                    mod.render_levels = max_level
                    capped += 1
    return capped


def _log_mem(stage: str) -> None:
    """Imprime RSS y Pico HWM desde /proc/self/status con flush inmediato."""
    try:
        rss_kb = hwm_kb = 0
        with open("/proc/self/status", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    rss_kb = int(line.split()[1])
                elif line.startswith("VmHWM:"):
                    hwm_kb = int(line.split()[1])
        print(f"[MEM] {stage}: RSS={rss_kb / 1024:.1f} MB | Peak={hwm_kb / 1024:.1f} MB", flush=True)
    except Exception:
        print(f"[MEM] {stage}: (sin /proc/self/status)", flush=True)


def _clear_broken_drivers(objs: Sequence[Any]) -> None:
    """Limpia drivers heredados inválidos en objetos, mallas y materiales importados."""
    seen_data: set[int] = set()
    seen_mats: set[int] = set()
    for o in objs:
        if getattr(o, "animation_data", None):
            o.animation_data_clear()
        data = getattr(o, "data", None)
        if data is not None and data.as_pointer() not in seen_data:
            seen_data.add(data.as_pointer())
            if getattr(data, "animation_data", None):
                data.animation_data_clear()
        if o.type == "MESH" and o.data:
            for m in o.data.materials:
                if m is None or m.as_pointer() in seen_mats:
                    continue
                seen_mats.add(m.as_pointer())
                if getattr(m, "animation_data", None):
                    m.animation_data_clear()
                if m.use_nodes and m.node_tree and getattr(m.node_tree, "animation_data", None):
                    m.node_tree.animation_data_clear()


def _deduplicate_images_by_sha256() -> int:
    """Deduplica imágenes idénticas por SHA-256 sobre bytes comprimidos (CERO descompresión a RAM)."""
    import bpy  # type: ignore

    seen_hash: dict[str, Any] = {}
    remap: dict[Any, Any] = {}
    for img in list(bpy.data.images):
        if img.source != "FILE":
            continue
        digest: str | None = None
        if img.packed_file is not None and img.packed_file.data:
            h = hashlib.sha256()
            h.update(memoryview(img.packed_file.data))
            digest = h.hexdigest()
        elif img.filepath:
            fp = Path(bpy.path.abspath(img.filepath))
            if fp.is_file() and fp.stat().st_size <= 64 * 1024 * 1024:
                h = hashlib.sha256()
                with fp.open("rb") as fh:
                    while True:
                        chunk = fh.read(65536)
                        if not chunk:
                            break
                        h.update(chunk)
                digest = h.hexdigest()
        if not digest:
            continue
        cs = img.colorspace_settings.name
        key = f"{digest}:{cs}"
        if key in seen_hash:
            remap[img] = seen_hash[key]
        else:
            seen_hash[key] = img

    if not remap:
        return 0
    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.node_tree:
            continue
        for node in mat.node_tree.nodes:
            if node.type == "TEX_IMAGE" and node.image in remap:
                node.image = remap[node.image]
    removed = 0
    for dup in remap:
        if dup.users == 0:
            bpy.data.images.remove(dup)
            removed += 1
    gc.collect()
    return removed


def _compute_template_bounds(
    tpl_col: Any,
    base_center_z_band: float | None = None,
) -> tuple[Any, Any, Any, float] | None:
    """Calcula `(mn, mx, anchor, arm_az_deg)` usando `bound_box` (8 esquinas) + muestreo rápido."""
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    objs = list(tpl_col.objects)
    mesh_objs = [o for o in objs if o.type == "MESH" and o.data and len(o.data.vertices) > 0]
    if not mesh_objs:
        return None

    was_linked = tpl_col.name in bpy.context.scene.collection.children
    if not was_linked:
        bpy.context.scene.collection.children.link(tpl_col)
    bpy.context.view_layer.update()
    try:
        corners: list[Any] = []
        sampled: list[Any] = []
        for o in mesh_objs:
            mw = o.matrix_world
            for c in o.bound_box:
                corners.append(mw @ Vector(c))
            if base_center_z_band is not None:
                verts = o.data.vertices
                n_v = len(verts)
                stride = max(1, n_v // 4000)
                for idx in range(0, n_v, stride):
                    sampled.append(mw @ verts[idx].co)
    finally:
        if not was_linked:
            bpy.context.scene.collection.children.unlink(tpl_col)

    mn = Vector((min(p.x for p in corners), min(p.y for p in corners), min(p.z for p in corners)))
    mx = Vector((max(p.x for p in corners), max(p.y for p in corners), max(p.z for p in corners)))

    ref_pts = sampled if sampled else corners
    if base_center_z_band is not None:
        base_pts = [p for p in ref_pts if p.z <= mn.z + base_center_z_band]
        if base_pts:
            anchor = Vector((
                0.5 * (min(p.x for p in base_pts) + max(p.x for p in base_pts)),
                0.5 * (min(p.y for p in base_pts) + max(p.y for p in base_pts)),
                mn.z,
            ))
        else:
            anchor = Vector((0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), mn.z))
    else:
        anchor = Vector((0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), mn.z))

    # Dirección local de voladizo usando vértices superiores (o esquinas si no se muestreó)
    top_src = sampled if sampled else []
    if not top_src:
        bpy.context.scene.collection.children.link(tpl_col)
        bpy.context.view_layer.update()
        try:
            for o in mesh_objs:
                mw = o.matrix_world
                verts = o.data.vertices
                stride = max(1, len(verts) // 1000)
                for idx in range(0, len(verts), stride):
                    p = mw @ verts[idx].co
                    if p.z >= mn.z + 0.78 * (mx.z - mn.z):
                        top_src.append(p)
        finally:
            bpy.context.scene.collection.children.unlink(tpl_col)
    else:
        top_src = [p for p in top_src if p.z >= mn.z + 0.78 * (mx.z - mn.z)]

    if top_src:
        hx = sum(p.x for p in top_src) / len(top_src) - anchor.x
        hy = sum(p.y for p in top_src) / len(top_src) - anchor.y
        arm_az_deg = math.degrees(math.atan2(hy, hx)) if math.hypot(hx, hy) > 0.05 else 0.0
    else:
        arm_az_deg = 0.0

    return mn, mx, anchor, arm_az_deg


def _template_from_existing_col(
    col_name: str,
    base_center_z_band: float | None = None,
) -> tuple[Any, Any, Any, Any, float] | None:
    """Reutiliza una colección `_Tpl_*` ya cargada por `append` (0 MB extra de RAM)."""
    import bpy  # type: ignore

    col = bpy.data.collections.get(col_name)
    if col is None:
        return None
    bounds = _compute_template_bounds(col, base_center_z_band=base_center_z_band)
    if bounds is None:
        return None
    mn, mx, anchor, arm_az_deg = bounds
    return col, mn, mx, anchor, arm_az_deg


def _load_template(
    key: str,
    path: Path,
    fmt: str,
    exclude_substrings: tuple[str, ...] = ("boolean", "pared_blanca", "backdrop", "studio"),
    exclude_material_substrings: tuple[str, ...] = (),
    base_center_z_band: float | None = None,
    strip_subsurf: bool = False,
    bake_modifiers: bool = False,
) -> tuple[Any, Any, Any, Any, float] | None:
    """Carga un modelo `.blend`/`.gltf` en colección oculta `_Tpl_M3_<key>` (instancing 0 MB extra)."""
    import bpy  # type: ignore

    if not path.is_file():
        print(f"[AVISO] Asset 3D faltante, se omite o usa fallback: {path}", flush=True)
        return None

    tpl_col = make_col(f"_Tpl_M3_{key}", link_to_scene=False)
    ap = str(path.resolve())
    if fmt == "blend":
        with bpy.data.libraries.load(ap, link=False) as (df, dt):
            dt.objects = list(df.objects)
        raw_objs = [o for o in dt.objects if o is not None]
    else:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=ap)
        raw_objs = [o for o in bpy.data.objects if o not in before]

    imported: list[Any] = []
    for o in raw_objs:
        drop = o.type in {"CAMERA", "LIGHT"} or any(sub in o.name.lower() for sub in exclude_substrings)
        if not drop and exclude_material_substrings and o.type == "MESH" and o.data:
            mnames = " ".join((m.name.lower() if m else "") for m in o.data.materials)
            if any(sub in mnames for sub in exclude_material_substrings):
                drop = True
        if drop:
            if o.name in bpy.data.objects:
                bpy.data.objects.remove(o, do_unlink=True)
            continue
        for c in list(o.users_collection):
            c.objects.unlink(o)
        tpl_col.objects.link(o)
        imported.append(o)

    _cap_subsurf_mods(imported, max_level=1)
    _clear_broken_drivers(imported)
    if strip_subsurf:
        for o in imported:
            if o.type != "MESH":
                continue
            for m in list(o.modifiers):
                if m.type == "SUBSURF":
                    o.modifiers.remove(m)
                elif key == "bk_solar_street_light" and m.type == "BEVEL" and m.segments > 1:
                    m.segments = 1
    if bake_modifiers:
        was_linked_bake = tpl_col.name in bpy.context.scene.collection.children
        if not was_linked_bake:
            bpy.context.scene.collection.children.link(tpl_col)
        try:
            bpy.context.view_layer.update()
            deps = bpy.context.evaluated_depsgraph_get()
            for o in imported:
                if o.type != "MESH" or not o.data or not o.modifiers:
                    continue
                if any(m.type == "NODES" for m in o.modifiers):
                    continue
                oe = o.evaluated_get(deps)
                new_mesh = bpy.data.meshes.new_from_object(oe, preserve_all_data_layers=True, depsgraph=deps)
                old_mesh = o.data
                new_mesh.name = f"{old_mesh.name}_baked"
                o.modifiers.clear()
                o.data = new_mesh
                new_mesh.use_auto_smooth = True
                new_mesh.auto_smooth_angle = math.radians(35.0)
                if old_mesh.users == 0:
                    bpy.data.meshes.remove(old_mesh)
        finally:
            if not was_linked_bake and tpl_col.name in bpy.context.scene.collection.children:
                bpy.context.scene.collection.children.unlink(tpl_col)
    for o in imported:
        o.lock_location = (False, False, False)
        o.lock_rotation = (False, False, False)
        o.lock_scale = (False, False, False)
        if o.type == "MESH" and o.data:
            o.data.use_auto_smooth = True
            o.data.auto_smooth_angle = math.radians(35.0)
            for m in o.data.materials:
                if m is None:
                    continue
                m.use_backface_culling = False
                if m.use_nodes:
                    bsdf = get_bsdf(m)
                    if bsdf is not None and bsdf.inputs["Alpha"].is_linked:
                        m.blend_method = "HASHED"
                        m.shadow_method = "HASHED"

    if key == "grass_bermuda":
        keep_idx = 0
        for o in list(imported):
            if "dead" in o.name.lower():
                bpy.data.objects.remove(o, do_unlink=True)
                imported.remove(o)
                continue
            ang = keep_idx * 2.399963  # ángulo dorado
            rad = 0.22 + 0.72 * math.sqrt((keep_idx % 12) / 11.0)
            o.location.x = math.cos(ang) * rad
            o.location.y = math.sin(ang) * rad
            o.location.z = 0.0
            o.rotation_euler.z = ang * 1.37
            sc = 1.15 if "medium" in o.name.lower() else (0.95 if "small" in o.name.lower() else 1.0)
            o.scale = (sc, sc, sc * (0.92 + 0.25 * (keep_idx % 3) / 2.0))
            keep_idx += 1

    bounds = _compute_template_bounds(tpl_col, base_center_z_band=base_center_z_band)
    if bounds is None:
        print(f"[AVISO] Plantilla '{key}' sin vértices válidos.", flush=True)
        return None
    mn, mx, anchor, arm_az_deg = bounds
    return tpl_col, mn, mx, anchor, arm_az_deg


def _clone_template_with_tint(
    src_tpl: tuple[Any, Any, Any, Any, float],
    new_key: str,
    tint_rgb: tuple[float, float, float],
    match_mat_substrings: tuple[str, ...] | None = None,
    car_paint_mode: bool = False,
    tint_fac: float = 0.65,
) -> tuple[Any, Any, Any, Any, float]:
    """Clona plantilla compartiendo `mesh` (0 MB extra de geometría) y tiñendo materiales por slot OBJECT."""
    import bpy  # type: ignore

    src_col, mn, mx, anchor, arm_az_deg = src_tpl
    dst_col = make_col(f"_Tpl_M3_{new_key}", link_to_scene=False)
    obj_map: dict[Any, Any] = {}
    mat_cache: dict[Any, Any] = {}

    for o in src_col.objects:
        o_new = o.copy()
        o_new.name = f"{new_key}_{o.name}"
        dst_col.objects.link(o_new)
        obj_map[o] = o_new
    for o_old, o_new in obj_map.items():
        if o_old.parent in obj_map:
            o_new.parent = obj_map[o_old.parent]
            o_new.matrix_parent_inverse = o_old.matrix_parent_inverse.copy()

    for o_new in obj_map.values():
        if o_new.type != "MESH" or not o_new.data:
            continue
        for slot in o_new.material_slots:
            m_orig = slot.material
            if m_orig is None:
                continue
            mn_l = m_orig.name.lower()
            if match_mat_substrings is not None and not any(s in mn_l for s in match_mat_substrings):
                continue
            if m_orig not in mat_cache:
                m_dup = m_orig.copy()
                m_dup.name = f"{m_orig.name}_{new_key}"
                if m_dup.use_nodes and m_dup.node_tree:
                    nt = m_dup.node_tree
                    if car_paint_mode:
                        nt.nodes.clear()
                        out_cp = nt.nodes.new("ShaderNodeOutputMaterial")
                        bsdf_cp = nt.nodes.new("ShaderNodeBsdfPrincipled")
                        bsdf_cp.inputs["Base Color"].default_value = (*tint_rgb, 1.0)
                        bsdf_cp.inputs["Metallic"].default_value = 0.58 if max(tint_rgb) < 0.75 else 0.14
                        bsdf_cp.inputs["Roughness"].default_value = 0.17
                        if "Clearcoat" in bsdf_cp.inputs:
                            bsdf_cp.inputs["Clearcoat"].default_value = 1.0
                        if "Clearcoat Roughness" in bsdf_cp.inputs:
                            bsdf_cp.inputs["Clearcoat Roughness"].default_value = 0.04
                        nt.links.new(bsdf_cp.outputs["BSDF"], out_cp.inputs["Surface"])
                    else:
                        bsdf = get_bsdf(m_dup)
                        if bsdf is not None:
                            bc = bsdf.inputs["Base Color"]
                            if bc.is_linked:
                                src_sock = bc.links[0].from_socket
                                nt.links.remove(bc.links[0])
                                mx_c = nt.nodes.new("ShaderNodeMixRGB")
                                mx_c.blend_type = "MIX"
                                mx_c.inputs["Fac"].default_value = float(tint_fac)
                                nt.links.new(src_sock, mx_c.inputs["Color1"])
                                mx_c.inputs["Color2"].default_value = (*tint_rgb, 1.0)
                                nt.links.new(mx_c.outputs["Color"], bc)
                            else:
                                bc.default_value = (*tint_rgb, 1.0)
                mat_cache[m_orig] = m_dup
            slot.link = "OBJECT"
            slot.material = mat_cache[m_orig]

    return dst_col, mn, mx, anchor, arm_az_deg


def _spawn_instance(
    name: str,
    tpl: tuple[Any, Any, Any, Any, float],
    target_col: Any,
    pos: tuple[float, float, float],
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: float | tuple[float, float, float] = 1.0,
) -> Any:
    import bpy  # type: ignore
    from mathutils import Euler, Matrix, Vector  # type: ignore

    tpl_col, _mn, _mx, anchor, _arm_az = tpl
    inst = bpy.data.objects.new(name, None)
    inst.instance_type = "COLLECTION"
    inst.instance_collection = tpl_col
    target_col.objects.link(inst)

    if isinstance(scale, (int, float)):
        sx = sy = sz = float(scale)
    else:
        sx, sy, sz = float(scale[0]), float(scale[1]), float(scale[2])
    rot_m = Euler((math.radians(rot_deg[0]), math.radians(rot_deg[1]), math.radians(rot_deg[2])), "XYZ").to_matrix().to_4x4()
    scale_m = Matrix.Diagonal((sx, sy, sz, 1.0))
    offset_world = (rot_m @ scale_m) @ anchor
    loc = Vector(pos) - Vector((offset_world.x, offset_world.y, offset_world.z))
    inst.matrix_world = Matrix.Translation(loc) @ rot_m @ scale_m
    return inst


def _load_m3_templates() -> dict[str, Any]:
    """
    Reutiliza plantillas ya presentes tras `append` de Área Deportiva (0 MB extra):
    palmeras A, árboles frondosos A/B, arbusto y mesa de picnic.
    Carga modelos 3D reales 1K (BlenderKit `is_free:true`, Poly Haven CC0, Drive `fachada_360`):
    SUV Audi Q3 + Coupé, farola solar LED vial, contenedores 40ft, palmera media, arbusto B,
    condensadores HVAC, sombrillas Food Kart, hidrantes, cajas eléctricas y jardineras.
    """
    import bpy  # type: ignore

    def _reuse_or_load(key: str, col_name: str, fallback: Path | None = None, fmt: str = "blend", base_band: float | None = None):
        tpl = _template_from_existing_col(col_name, base_center_z_band=base_band)
        if tpl is not None:
            print(f"[OK] Reutilizando {col_name} ya cargado (0 MB extra)", flush=True)
            return tpl
        if fallback is not None and fallback.is_file():
            return _load_template(key, fallback, fmt, base_center_z_band=base_band)
        return None

    def _drop_base_tpl(tpl_obj: Any) -> None:
        if tpl_obj is None:
            return
        src_col = tpl_obj[0]
        for o in list(src_col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(src_col)

    palm_a = _reuse_or_load("palm_tree_a", "_Tpl_palm_tree_a", MOD_DEP_DIR / "palm_tree_a.blend", "blend", 0.60)
    palm_b = _load_template(
        "palm_medium_b",
        MOD_M3_DIR / "bk_palm_medium" / "palm_medium_1k.blend",
        "blend",
        base_center_z_band=0.60,
    )
    shade_a = _reuse_or_load("shade_tree_a", "_Tpl_shade_tree_a", MOD_DEP_DIR / "shade_tree_a_png.glb", "glb", 0.50)
    shade_b = _reuse_or_load("shade_tree_b", "_Tpl_shade_tree_b", MOD_DEP_DIR / "shade_tree_b_png.glb", "glb", 0.50)
    shrub = _reuse_or_load("shrub_bush", "_Tpl_shrub_bush", MOD_DEP_DIR / "shrub_bush.blend", "blend")
    shrub_b = _load_template(
        "shrub_02_b",
        MOD_M3_DIR / "ph_shrub_02" / "shrub_02_1k.gltf",
        "glb",
        exclude_substrings=("boolean", "pared_blanca", "backdrop", "studio", "shrub_02_a", "shrub_02_c", "shrub_02_d"),
    )
    picnic_table = _reuse_or_load("picnic_table", "_Tpl_picnic_table", MOD_DEP_DIR / "picnic_table.blend", "blend")

    lamp_1k = MOD_M3_DIR / "street_lamp_01" / "street_lamp_01_1k.gltf"
    lamp_path = lamp_1k if lamp_1k.is_file() else (MOD_FACH_DIR / "ph_street_lamp_01" / "street_lamp_01_2k.gltf")
    hw_lamp_raw = _load_template(
        "bk_solar_street_light",
        MOD_M3_DIR / "bk_solar_street_light" / "solar_street_light_1k.blend",
        "blend",
        base_center_z_band=0.45,
        strip_subsurf=True,
        bake_modifiers=True,
    )
    # Lamp_Head apunta estrictamente a +X (panel solar a -X); fijar arm_az_deg = 0.0 para evitar desvío del centroide.
    hw_lamp = (hw_lamp_raw[0], hw_lamp_raw[1], hw_lamp_raw[2], hw_lamp_raw[3], 0.0) if hw_lamp_raw is not None else None

    tpls: dict[str, Any] = {
        "palm_a": palm_a,
        "palm_b": palm_b or palm_a,
        "shade_tree": shade_a,
        "shade_a": shade_a,
        "shade_b": shade_b or shade_a,
        "shrub": shrub,
        "shrub_b": shrub_b or shrub,
        "picnic_table": picnic_table,
        "street_lamp": _load_template("ph_street_lamp", lamp_path, "glb", base_center_z_band=0.45),
        "highway_lamp": hw_lamp,
        "bench": _load_template("bench", MOD_M3_DIR / "modular_street_seating" / "modular_street_seating_1k.gltf", "glb"),
        "trash_bin": _load_template(
            "trash_bin",
            MOD_M3_DIR / "metal_trash_can" / "metal_trash_can_1k.gltf",
            "glb",
            exclude_substrings=("boolean", "pared_blanca", "backdrop", "studio", "rust"),
        ),
        "grass_bermuda": _load_template("grass_bermuda", MOD_M3_DIR / "grass_bermuda_01" / "grass_bermuda_01_1k.gltf", "glb"),
        "ac_unit": _load_template(
            "ac_unit",
            MOD_M3_DIR / "exterior_aircon_unit" / "exterior_aircon_unit_1k.gltf",
            "glb",
            exclude_substrings=("boolean", "pared_blanca", "backdrop", "studio", "rusted"),
        ),
        "patio_umbrella": _load_template(
            "patio_umbrella",
            MOD_M3_DIR / "bk_beach_umbrella" / "beach_umbrella_1k.blend",
            "blend",
            strip_subsurf=True,
            bake_modifiers=False,
        ),
        "fire_hydrant": _load_template(
            "fire_hydrant",
            MOD_M3_DIR / "ph_fire_hydrant" / "fire_hydrant_1k.gltf",
            "glb",
            exclude_substrings=("boolean", "pared_blanca", "backdrop", "studio", "aged"),
        ),
        "utility_box": _load_template(
            "utility_box",
            MOD_M3_DIR / "ph_utility_box_01" / "utility_box_01_1k.gltf",
            "glb",
        ),
        "planter_box": _load_template(
            "planter_box",
            MOD_M3_DIR / "ph_planter_box_01" / "planter_box_01_1k.gltf",
            "glb",
        ),
    }

    # Contenedores marítimos reales de 40 pies (BlenderKit 1K) para el patio logístico MAERSK
    tpl_cont = _load_template(
        "cargo_container_40ft",
        MOD_M3_DIR / "bk_shipping_container_40ft" / "shipping_container_40ft_1k.blend",
        "blend",
    )
    cargo_variants: dict[str, Any] = {}
    if tpl_cont is not None:
        cargo_variants = {
            "fk_coral": _clone_template_with_tint(tpl_cont, "cont_coral", (0.26, 0.024, 0.018), match_mat_substrings=("containerbody_painted",), tint_fac=0.88),
            "fk_sky": _clone_template_with_tint(tpl_cont, "cont_sky", (0.020, 0.115, 0.30), match_mat_substrings=("containerbody_painted",), tint_fac=0.88),
            "stucco_white": _clone_template_with_tint(tpl_cont, "cont_blanco", (0.52, 0.53, 0.50), match_mat_substrings=("containerbody_painted",), tint_fac=0.88),
            "fk_charcoal": _clone_template_with_tint(tpl_cont, "cont_carbon", (0.038, 0.042, 0.048), match_mat_substrings=("containerbody_painted",), tint_fac=0.88),
        }
        _drop_base_tpl(tpl_cont)
    tpls["cargo_container_variants"] = cargo_variants

    tpl_gb = tpls.get("grass_bermuda")
    if tpl_gb is not None:
        seen_gb_mats: set[int] = set()
        for o_gb in tpl_gb[0].objects:
            if o_gb.type != "MESH" or not o_gb.data:
                continue
            for m_gb in o_gb.data.materials:
                if m_gb is None or m_gb.as_pointer() in seen_gb_mats or not m_gb.use_nodes:
                    continue
                seen_gb_mats.add(m_gb.as_pointer())
                bsdf_gb = get_bsdf(m_gb)
                if bsdf_gb is None:
                    continue
                nt_gb = m_gb.node_tree
                for sock_name in ("Base Color", "Roughness", "Metallic", "Normal", "Alpha"):
                    if sock_name in bsdf_gb.inputs:
                        for lk in list(bsdf_gb.inputs[sock_name].links):
                            nt_gb.links.remove(lk)
                tc_gb = nt_gb.nodes.new("ShaderNodeTexCoord")
                sep_gb = nt_gb.nodes.new("ShaderNodeSeparateXYZ")
                mr_gb = nt_gb.nodes.new("ShaderNodeMapRange")
                mr_gb.clamp = True
                mr_gb.inputs["From Min"].default_value = 0.0
                mr_gb.inputs["From Max"].default_value = 0.14
                mr_gb.inputs["To Min"].default_value = 0.0
                mr_gb.inputs["To Max"].default_value = 1.0
                ramp_gb = nt_gb.nodes.new("ShaderNodeValToRGB")
                ramp_gb.color_ramp.elements[0].position = 0.0
                ramp_gb.color_ramp.elements[0].color = (0.055, 0.072, 0.024, 1.0)
                mid_el = ramp_gb.color_ramp.elements.new(0.55)
                mid_el.color = (0.115, 0.135, 0.048, 1.0)
                ramp_gb.color_ramp.elements[1].position = 1.0
                ramp_gb.color_ramp.elements[1].color = (0.175, 0.190, 0.078, 1.0)
                obj_info_gb = nt_gb.nodes.new("ShaderNodeObjectInfo")
                vr_gb = nt_gb.nodes.new("ShaderNodeValToRGB")
                vr_gb.color_ramp.elements[0].position = 0.0
                vr_gb.color_ramp.elements[0].color = (0.86, 0.90, 0.78, 1.0)
                vr_gb.color_ramp.elements[1].position = 1.0
                vr_gb.color_ramp.elements[1].color = (1.08, 1.04, 0.90, 1.0)
                mix_gb = nt_gb.nodes.new("ShaderNodeMix")
                mix_gb.data_type = "RGBA"
                mix_gb.blend_type = "MULTIPLY"
                mix_gb.inputs["Factor"].default_value = 0.25
                nt_gb.links.new(tc_gb.outputs["Object"], sep_gb.inputs["Vector"])
                nt_gb.links.new(sep_gb.outputs["Z"], mr_gb.inputs["Value"])
                nt_gb.links.new(mr_gb.outputs["Result"], ramp_gb.inputs["Fac"])
                nt_gb.links.new(obj_info_gb.outputs["Random"], vr_gb.inputs["Fac"])
                nt_gb.links.new(ramp_gb.outputs["Color"], mix_gb.inputs[6])
                nt_gb.links.new(vr_gb.outputs["Color"], mix_gb.inputs[7])
                nt_gb.links.new(mix_gb.outputs[2], bsdf_gb.inputs["Base Color"])
                bsdf_gb.inputs["Metallic"].default_value = 0.0
                bsdf_gb.inputs["Roughness"].default_value = 0.72
                bsdf_gb.inputs["Specular"].default_value = 0.22
                bsdf_gb.inputs["Subsurface"].default_value = 0.06
                bsdf_gb.inputs["Subsurface Color"].default_value = (0.14, 0.18, 0.05, 1.0)

    tpl_car = _load_template(
        "car_coupe",
        MOD_M3_DIR / "car_coupe_2015" / "car_coupe_2015.glb",
        "glb",
        base_center_z_band=0.35,
    )
    coupe_vars: list[tuple[str, Any, float]] = []
    if tpl_car is not None:
        coupe_vars = [
            ("Auto_Blanco", _clone_template_with_tint(tpl_car, "auto_blanco", (0.84, 0.85, 0.86), match_mat_substrings=("maincolor",), car_paint_mode=True), 0.85),
            ("Auto_Plata", _clone_template_with_tint(tpl_car, "auto_plata", (0.56, 0.58, 0.61), match_mat_substrings=("maincolor",), car_paint_mode=True), 0.89),
            ("Auto_GrisOscuro", _clone_template_with_tint(tpl_car, "auto_gris", (0.14, 0.15, 0.17), match_mat_substrings=("maincolor",), car_paint_mode=True), 0.85),
            ("Auto_RojoVino", _clone_template_with_tint(tpl_car, "auto_rojovino", (0.30, 0.025, 0.032), match_mat_substrings=("maincolor",), car_paint_mode=True), 0.89),
            ("Auto_AzulMarino", _clone_template_with_tint(tpl_car, "auto_azul", (0.03, 0.08, 0.22), match_mat_substrings=("maincolor",), car_paint_mode=True), 0.85),
            ("Auto_Negro", _clone_template_with_tint(tpl_car, "auto_negro", (0.03, 0.032, 0.036), match_mat_substrings=("maincolor",), car_paint_mode=True), 0.89),
        ]
        _drop_base_tpl(tpl_car)

    # SUV real 2020 Audi Q3 Sportback (Drive fachada_360, frente -Y igual que car_coupe_2015)
    tpl_suv = _load_template(
        "car_suv",
        MOD_M3_DIR / "car_suv" / "car_suv.blend",
        "blend",
        exclude_substrings=(
            "boolean", "pared_blanca", "backdrop", "studio", "cylinder.004",
            "plane.006", "plane.033", "plane.035", "plane.046", "plane.053", "plane.058",
            "plane.066", "plane.100", "plane.101", "plane.102", "plane.106", "plane.107",
        ),
        base_center_z_band=0.35,
        strip_subsurf=True,
        bake_modifiers=True,
    )
    suv_vars: list[tuple[str, Any, float]] = []
    if tpl_suv is not None:
        suv_vars = [
            ("SUV_Blanco", _clone_template_with_tint(tpl_suv, "suv_blanco", (0.85, 0.86, 0.87), match_mat_substrings=("carpaint",), car_paint_mode=True), 1.00),
            ("SUV_Plata", _clone_template_with_tint(tpl_suv, "suv_plata", (0.52, 0.55, 0.58), match_mat_substrings=("carpaint",), car_paint_mode=True), 1.00),
            ("SUV_GrisOscuro", _clone_template_with_tint(tpl_suv, "suv_gris", (0.14, 0.16, 0.18), match_mat_substrings=("carpaint",), car_paint_mode=True), 1.00),
            ("SUV_AzulMarino", _clone_template_with_tint(tpl_suv, "suv_azul", (0.04, 0.09, 0.24), match_mat_substrings=("carpaint",), car_paint_mode=True), 1.00),
        ]
        _drop_base_tpl(tpl_suv)

    if coupe_vars and suv_vars:
        car_variants = [
            coupe_vars[0],
            suv_vars[1],
            coupe_vars[2],
            coupe_vars[3],
            suv_vars[3],
            coupe_vars[5],
            suv_vars[0],
            coupe_vars[1],
            suv_vars[2],
        ]
    else:
        car_variants = coupe_vars or suv_vars

    tpls["car_variants"] = car_variants
    loaded_names = [k for k, v in tpls.items() if v]
    print(f"[OK] Plantillas 3D reales cargadas ({len(loaded_names)}): {loaded_names}", flush=True)
    return tpls


def _build_m3_real_props_and_vehicles(
    contract: dict[str, Any],
    col_terreno: Any,
    col_estac: Any,
    tpls: dict[str, Any],
) -> None:
    """Instancia vehículos (Coupé + SUV estacionados y en vía), mobiliario urbano, sombrillas Food Kart y vegetación silvestre."""
    props = compute_m3_prop_placements(contract)
    polylines = compute_extended_highway_polylines(contract)
    meadow_veg = compute_wild_meadow_vegetation_placements(contract)

    # 1. Vehículos estacionados (16 autos mixtos Coupé + SUV compartiendo malla)
    car_vars = tpls.get("car_variants") or []
    if car_vars:
        for idx, (vx, vy, rdeg, vidx) in enumerate(compute_parked_vehicle_placements(), start=1):
            vtag, tpl_car, sc_car = car_vars[(vidx + idx - 1) % len(car_vars)]
            _spawn_instance(
                f"M3_Vehiculo_{idx:02d}_{vtag}",
                tpl_car,
                col_estac,
                pos=(vx, vy, Z_PARKING_TOP),
                rot_deg=(0.0, 0.0, rdeg),
                scale=sc_car,
            )
        # 1b. Vehículos en circulación sobre la red vial extendida Av. Aeropuerto
        for idx, hv in enumerate(compute_highway_vehicle_placements(polylines), start=1):
            vtag, tpl_car, sc_car = car_vars[(hv["variant_idx"] + idx) % len(car_vars)]
            _spawn_instance(
                f"M3_Vehiculo_Via_{idx:02d}_{vtag}",
                tpl_car,
                col_terreno,
                pos=(hv["x"], hv["y"], hv["z"]),
                rot_deg=(0.0, 0.0, hv["rot_z_deg"]),
                scale=sc_car,
            )

    # 2. Farolas reales adicionales en estacionamiento
    tpl_lamp = tpls.get("street_lamp")
    if tpl_lamp is not None:
        lamp_h = max(0.5, float(tpl_lamp[2].z - tpl_lamp[1].z))
        lamp_arm_az = float(tpl_lamp[4])
        for idx, lp in enumerate(props["parking_lamps"], start=1):
            rot_z = lp["arm_az_deg"] - lamp_arm_az
            _spawn_instance(
                f"M3_Est_Luminaria_{idx:02d}",
                tpl_lamp,
                col_estac,
                pos=(lp["x"], lp["y"], lp["z"]),
                rot_deg=(0.0, 0.0, rot_z),
                scale=7.4 / lamp_h,
            )

    # 3. Bancos urbanos (modular_street_seating 1K GLTF)
    tpl_bench = tpls.get("bench")
    if tpl_bench is not None:
        bw = float(tpl_bench[2].x - tpl_bench[1].x)
        bd = float(tpl_bench[2].y - tpl_bench[1].y)
        bh = max(0.3, float(tpl_bench[2].z - tpl_bench[1].z))
        bench_long_is_y = bd > bw
        sc_b = 0.85 / bh
        for idx, bp in enumerate(props["benches"], start=1):
            base_rot = (90.0 if bp["axis"] == "X" else 0.0) if bench_long_is_y else (0.0 if bp["axis"] == "X" else 90.0)
            _spawn_instance(
                f"M3_Banco_{idx:02d}",
                tpl_bench,
                col_terreno,
                pos=(bp["x"], bp["y"], bp["z"]),
                rot_deg=(0.0, 0.0, base_rot),
                scale=sc_b,
            )

    # 4. Cestos metálicos (metal_trash_can 1K GLTF)
    tpl_bin = tpls.get("trash_bin")
    if tpl_bin is not None:
        bin_h = max(0.3, float(tpl_bin[2].z - tpl_bin[1].z))
        sc_bin = 0.95 / bin_h
        for idx, tp in enumerate(props["trash_bins"], start=1):
            _spawn_instance(
                f"M3_Cesto_{idx:02d}",
                tpl_bin,
                col_terreno,
                pos=(tp["x"], tp["y"], tp["z"]),
                rot_deg=(0.0, 0.0, tp["rot_z"]),
                scale=sc_bin,
            )

    # 4b. Hidrantes reales (Poly Haven 1K GLTF) sobre acera comercial frontal
    tpl_hyd = tpls.get("fire_hydrant")
    if tpl_hyd is not None:
        hh = max(0.3, float(tpl_hyd[2].z - tpl_hyd[1].z))
        sc_hyd = 0.78 / hh
        for idx, (hx, hy, hz, hrot) in enumerate(((-158.0, 17.92, -0.02, 0.0), (-120.7, 17.92, -0.02, 180.0)), start=1):
            _spawn_instance(
                f"M3_Hidrante_{idx:02d}",
                tpl_hyd,
                col_terreno,
                pos=(hx, hy, hz),
                rot_deg=(0.0, 0.0, hrot),
                scale=sc_hyd,
            )

    # 4c. Cajas eléctricas reales (Poly Haven 1K GLTF) junto al cobertizo norte y galería oeste
    tpl_ubox = tpls.get("utility_box")
    if tpl_ubox is not None:
        uh = max(0.3, float(tpl_ubox[2].z - tpl_ubox[1].z))
        sc_ub = 1.45 / uh
        for idx, (ux, uy, uz, urot) in enumerate(((8.4, 42.2, Z_MEADOW_TOP, 90.0), (-206.4, 24.0, Z_TERRAIN_TOP, -90.0)), start=1):
            _spawn_instance(
                f"M3_Caja_Electrica_{idx:02d}",
                tpl_ubox,
                col_terreno,
                pos=(ux, uy, uz),
                rot_deg=(0.0, 0.0, urot),
                scale=sc_ub,
            )

    # 4d. Jardineras reales (Poly Haven 1K GLTF) en galería oeste y borde este estacionamiento
    tpl_planter = tpls.get("planter_box")
    if tpl_planter is not None:
        plh = max(0.2, float(tpl_planter[2].z - tpl_planter[1].z))
        sc_pl = 0.48 / plh
        planter_specs = (
            (-179.0, 18.30, -0.02, 0.0, col_terreno),
            (-162.8, 18.30, -0.02, 0.0, col_terreno),
            (-133.6, -12.6, Z_PARKING_TOP, 90.0, col_estac),
            (-133.6, -21.4, Z_PARKING_TOP, 90.0, col_estac),
        )
        for idx, (px, py, pz, prot, pcol) in enumerate(planter_specs, start=1):
            _spawn_instance(
                f"M3_Jardinera_Real_{idx:02d}",
                tpl_planter,
                pcol,
                pos=(px, py, pz),
                rot_deg=(0.0, 0.0, prot),
                scale=sc_pl,
            )

    # 5. Mesas de madera tipo picnic en patio abierto Food Kart (`_Tpl_picnic_table`, 0 MB extra)
    tpl_picnic = tpls.get("picnic_table")
    if tpl_picnic is not None:
        pt_h = max(0.4, float(tpl_picnic[2].z - tpl_picnic[1].z))
        sc_pt = 0.78 / pt_h
        for idx, mt in enumerate(props["foodkart_tables"], start=1):
            _spawn_instance(
                f"M3_FoodKart_Mesa_{idx:02d}",
                tpl_picnic,
                col_terreno,
                pos=(mt["x"], mt["y"], mt["z"]),
                rot_deg=(0.0, 0.0, mt["rot_z"]),
                scale=sc_pt,
            )

    # 5b. Sombrillas de patio reales (BlenderKit 1K) flanqueando 4 mesas del patio Food Kart
    tpl_umb = tpls.get("patio_umbrella")
    if tpl_umb is not None:
        umb_h = max(0.5, float(tpl_umb[2].z - tpl_umb[1].z))
        sc_umb = 2.45 / umb_h
        umb_specs = (
            (-120.05, -23.0, -0.095, 15.0),
            (-113.95, -23.0, -0.095, 130.0),
            (-120.05, -11.5, -0.095, 70.0),
            (-113.95, -11.5, -0.095, 240.0),
        )
        for idx, (ux, uy, uz, urot) in enumerate(umb_specs, start=1):
            _spawn_instance(
                f"M3_FoodKart_Sombrilla_{idx:02d}",
                tpl_umb,
                col_terreno,
                pos=(ux, uy, uz),
                rot_deg=(0.0, 0.0, urot),
                scale=sc_umb,
            )

    # 6. Matas 3D de fina grama silvestre en toda la antigua zona de karting (`grass_bermuda_01`)
    tpl_grass = tpls.get("grass_bermuda")
    if tpl_grass is not None:
        gh = max(0.08, float(tpl_grass[2].z - tpl_grass[1].z))
        base_gsc = 0.24 / gh
        for idx, gp in enumerate(meadow_veg["grass_tufts"], start=1):
            _spawn_instance(
                f"M3_Grama_Mata_{idx:03d}",
                tpl_grass,
                col_estac,
                pos=(gp["x"], gp["y"], gp["z"] - 0.006),
                rot_deg=(0.0, 0.0, gp["rot_z"]),
                scale=base_gsc * gp["scale"],
            )

    # 7. Árboles frondosos y palmeras reales (palm_a + palm_medium_b) en pradera, boulevard y Plaza JAA
    tree_map = {
        "palm_a": tpls.get("palm_a"),
        "palm_b": tpls.get("palm_b") or tpls.get("palm_a"),
        "shade_a": tpls.get("shade_a"),
        "shade_b": tpls.get("shade_b") or tpls.get("shade_a"),
    }
    for idx, tr in enumerate(meadow_veg["meadow_trees"], start=1):
        tp = tree_map.get(tr["kind"]) or tpls.get("palm_a")
        if tp is not None:
            raw_h = max(0.5, float(tp[2].z - tp[1].z))
            _spawn_instance(
                f"M3_Arbol_Pradera_{idx:02d}",
                tp,
                col_estac,
                pos=(tr["x"], tr["y"], tr["z"]),
                rot_deg=(0.0, 0.0, tr["rot_z"]),
                scale=tr["height_m"] / raw_h,
            )

    # 8. Arbustos ornamentales y silvestres (alternando `_Tpl_shrub_bush` y Poly Haven `shrub_02_b`)
    tpl_shrub = tpls.get("shrub")
    tpl_shrub_b = tpls.get("shrub_b") or tpl_shrub
    if tpl_shrub is not None or tpl_shrub_b is not None:
        for idx, sp in enumerate(meadow_veg["meadow_shrubs"], start=1):
            tp_sh = tpl_shrub_b if (tpl_shrub_b is not None and idx % 2 == 0) else (tpl_shrub or tpl_shrub_b)
            sh_h = max(0.3, float(tp_sh[2].z - tp_sh[1].z))
            _spawn_instance(
                f"M3_Arbusto_{idx:02d}",
                tp_sh,
                col_estac,
                pos=(sp["x"], sp["y"], sp["z"]),
                rot_deg=(0.0, 0.0, sp["rot_z"]),
                scale=(1.22 / sh_h) * sp["scale"],
            )
    print(
        f"[OK] Props y pradera instanciados: grama={len(meadow_veg['grass_tufts'])}, "
        f"arboles={len(meadow_veg['meadow_trees'])}, arbustos={len(meadow_veg['meadow_shrubs'])}, "
        f"mesas_fk={len(props['foodkart_tables'])}, sombrillas=4, hidrantes=2, cajas_elec=2, jardineras=4",
        flush=True,
    )


def _make_pbr_mat(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float = 0.72,
    metallic: float = 0.0,
    color_tex: Path | None = None,
    rough_tex: Path | None = None,
    normal_tex: Path | None = None,
    emission_color: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
    color_b: tuple[float, float, float, float] | None = None,
    noise_scale: float = 0.0,
    noise_detail: float = 6.0,
    bump_strength: float = 0.0,
    ortho_val: float = 1.0,
    ortho_sat: float = 1.0,
) -> Any:
    """Crea material PBR compatible con Blender 3.6.x usando `get_bsdf()`."""
    import bpy  # type: ignore

    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    if bsdf is None:
        raise RuntimeError(f"Material '{name}' no contiene nodo BSDF_PRINCIPLED.")

    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission_color is not None and "Emission" in bsdf.inputs:
        bsdf.inputs["Emission"].default_value = emission_color
    if emission_strength > 0.0 and "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = float(emission_strength)

    if color_tex is not None and color_tex.is_file():
        tex = nt.nodes.new("ShaderNodeTexImage")
        img = bpy.data.images.load(str(color_tex), check_existing=True)
        img.colorspace_settings.name = "sRGB"
        tex.image = img
        tex.location = (-520, 260)
        if abs(ortho_val - 1.0) > 1e-3 or abs(ortho_sat - 1.0) > 1e-3:
            hsv = nt.nodes.new("ShaderNodeHueSaturation")
            hsv.location = (-230, 260)
            hsv.inputs["Saturation"].default_value = float(ortho_sat)
            hsv.inputs["Value"].default_value = float(ortho_val)
            nt.links.new(tex.outputs["Color"], hsv.inputs["Color"])
            nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
        else:
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    elif noise_scale > 0.0:
        tcoord = nt.nodes.new("ShaderNodeTexCoord")
        tcoord.location = (-780, 140)
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.location = (-560, 140)
        noise.inputs["Scale"].default_value = float(noise_scale)
        noise.inputs["Detail"].default_value = float(noise_detail)
        noise.inputs["Roughness"].default_value = 0.65
        nt.links.new(tcoord.outputs["Object"], noise.inputs["Vector"])
        if color_b is not None:
            ramp = nt.nodes.new("ShaderNodeValToRGB")
            ramp.location = (-320, 220)
            ramp.color_ramp.elements[0].position = 0.30
            ramp.color_ramp.elements[0].color = color
            ramp.color_ramp.elements[1].position = 0.72
            ramp.color_ramp.elements[1].color = color_b
            nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
            nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        if bump_strength > 0.0 and normal_tex is None:
            bump = nt.nodes.new("ShaderNodeBump")
            bump.location = (-240, -140)
            bump.inputs["Strength"].default_value = float(bump_strength)
            bump.inputs["Distance"].default_value = 0.04
            nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    if rough_tex is not None and rough_tex.is_file():
        rtex = nt.nodes.new("ShaderNodeTexImage")
        rimg = bpy.data.images.load(str(rough_tex), check_existing=True)
        rimg.colorspace_settings.name = "Non-Color"
        rtex.image = rimg
        rtex.location = (-420, -20)
        nt.links.new(rtex.outputs["Color"], bsdf.inputs["Roughness"])

    if normal_tex is not None and normal_tex.is_file():
        ntex = nt.nodes.new("ShaderNodeTexImage")
        nimg = bpy.data.images.load(str(normal_tex), check_existing=True)
        nimg.colorspace_settings.name = "Non-Color"
        ntex.image = nimg
        ntex.location = (-480, -320)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-210, -320)
        nt.links.new(ntex.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _create_box(
    name: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat: Any,
    col: Any,
    uv_scale: float = 0.0,
) -> Any:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    verts = [
        bm.verts.new((x0, y0, z0)),
        bm.verts.new((x1, y0, z0)),
        bm.verts.new((x1, y1, z0)),
        bm.verts.new((x0, y1, z0)),
        bm.verts.new((x0, y0, z1)),
        bm.verts.new((x1, y0, z1)),
        bm.verts.new((x1, y1, z1)),
        bm.verts.new((x0, y1, z1)),
    ]
    for fidx in (
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
    ):
        bm.faces.new([verts[i] for i in fidx])

    bm.normal_update()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    if uv_scale > 0.0:
        for face in bm.faces:
            n = face.normal
            for loop in face.loops:
                co = loop.vert.co
                if abs(n.z) > 0.6:
                    loop[uv_layer].uv = (co.x / uv_scale, co.y / uv_scale)
                elif abs(n.x) > 0.6:
                    loop[uv_layer].uv = (co.y / uv_scale, co.z / uv_scale)
                else:
                    loop[uv_layer].uv = (co.x / uv_scale, co.z / uv_scale)
    else:
        for face in bm.faces:
            for loop in face.loops:
                co = loop.vert.co
                u = (co.x - x0) / max(1e-6, x1 - x0)
                v = (co.y - y0) / max(1e-6, y1 - y0)
                loop[uv_layer].uv = (u, v)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _create_extruded_poly(
    name: str,
    pts_2d: Sequence[tuple[float, float]],
    z0: float,
    z1: float,
    mat: Any,
    col: Any,
    uv_scale: float = 4.0,
) -> Any:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bot = [bm.verts.new((float(x), float(y), z0)) for x, y in pts_2d]
    top = [bm.verts.new((float(x), float(y), z1)) for x, y in pts_2d]
    n = len(pts_2d)
    bot_f = bm.faces.new(list(reversed(bot)))
    top_f = bm.faces.new(top)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new([bot[i], bot[j], top[j], top[i]])
    bmesh.ops.triangulate(bm, faces=[bot_f, top_f])

    uv_layer = bm.loops.layers.uv.new("UVMap")
    for face in bm.faces:
        for loop in face.loops:
            co = loop.vert.co
            loop[uv_layer].uv = (co.x / uv_scale, co.y / uv_scale)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _create_extruded_ribbon(
    name: str,
    pts_2d: Sequence[tuple[float, float]],
    half_width: float,
    z0: float,
    z1: float,
    mat: Any,
    col: Any,
) -> Any | None:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    verts_2d, faces_2d = build_ribbon_quads_2d(pts_2d, half_width=half_width)
    if not verts_2d or not faces_2d:
        return None

    # Longitud acumulada real por par izquierdo/derecho para UVs longitudinales continuas
    n_pairs = len(verts_2d) // 2
    cum_s = [0.0]
    for i in range(n_pairs - 1):
        cx0 = 0.5 * (verts_2d[2 * i][0] + verts_2d[2 * i + 1][0])
        cy0 = 0.5 * (verts_2d[2 * i][1] + verts_2d[2 * i + 1][1])
        cx1 = 0.5 * (verts_2d[2 * i + 2][0] + verts_2d[2 * i + 3][0])
        cy1 = 0.5 * (verts_2d[2 * i + 2][1] + verts_2d[2 * i + 3][1])
        cum_s.append(cum_s[-1] + math.hypot(cx1 - cx0, cy1 - cy0))

    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    v_bot = [bm.verts.new((x, y, z0)) for x, y in verts_2d]
    v_top = [bm.verts.new((x, y, z1)) for x, y in verts_2d]
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for qi, (a, b, c, d) in enumerate(faces_2d):
        s0 = cum_s[qi] / 6.0
        s1 = cum_s[qi + 1] / 6.0
        f_top = bm.faces.new([v_top[a], v_top[b], v_top[c], v_top[d]])
        for lp, uv_val in zip(f_top.loops, ((s0, 0.0), (s0, 1.0), (s1, 1.0), (s1, 0.0))):
            lp[uv_layer].uv = uv_val
        f_bot = bm.faces.new([v_bot[d], v_bot[c], v_bot[b], v_bot[a]])
        f_l = bm.faces.new([v_bot[d], v_bot[a], v_top[a], v_top[d]])  # borde izquierdo
        f_r = bm.faces.new([v_bot[b], v_bot[c], v_top[c], v_top[b]])  # borde derecho
        extra_fs = [f_bot, f_l, f_r]
        if qi == 0:
            extra_fs.append(bm.faces.new([v_bot[a], v_bot[b], v_top[b], v_top[a]]))
        if qi == len(faces_2d) - 1:
            extra_fs.append(bm.faces.new([v_bot[c], v_bot[d], v_top[d], v_top[c]]))
        for ef in extra_fs:
            for lp in ef.loops:
                co = lp.vert.co
                lp[uv_layer].uv = (co.x / 5.0, co.y / 5.0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _add_fence_run(
    prefix: str,
    p0: tuple[float, float],
    p1: tuple[float, float],
    height_m: float,
    spacing_m: float,
    z_base: float,
    mat_post: Any,
    col: Any,
) -> None:
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    if length < 0.2:
        return
    ux, uy = dx / length, dy / length
    count = max(2, int(math.ceil(length / spacing_m)) + 1)
    for i in range(count):
        t = min(1.0, i * spacing_m / length) if i < count - 1 else 1.0
        px, py = p0[0] + dx * t, p0[1] + dy * t
        _create_box(
            f"{prefix}_Poste_{i:02d}",
            px - 0.06,
            px + 0.06,
            py - 0.06,
            py + 0.06,
            z_base,
            z_base + height_m,
            mat_post,
            col,
        )
    for rz in (z_base + 0.45, z_base + height_m * 0.55, z_base + height_m - 0.08):
        if abs(dx) >= abs(dy):
            x0, x1 = min(p0[0], p1[0]), max(p0[0], p1[0])
            cy = 0.5 * (p0[1] + p1[1])
            _create_box(f"{prefix}_Larguero_{rz:.2f}", x0, x1, cy - 0.03, cy + 0.03, rz - 0.025, rz + 0.025, mat_post, col)
        else:
            y0, y1 = min(p0[1], p1[1]), max(p0[1], p1[1])
            cx = 0.5 * (p0[0] + p1[0])
            _create_box(f"{prefix}_Larguero_{rz:.2f}", cx - 0.03, cx + 0.03, y0, y1, rz - 0.025, rz + 0.025, mat_post, col)
    _ = (ux, uy)


def _link_bmesh_obj(name: str, bm: Any, mat: Any, col: Any) -> Any:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _add_palm_tree(
    name: str,
    x: float,
    y: float,
    z_base: float,
    height_m: float,
    mat_trunk: Any,
    mat_leaf: Any,
    col: Any,
) -> None:
    """Palmera tropical realista (tronco curvo anillado + cocos + 12 frondas arqueadas) en pure bmesh."""
    import bmesh  # type: ignore
    from mathutils import Matrix, Vector  # type: ignore

    # Orientación e inclinación orgánicas deterministas según posición
    seed_angle = ((x * 0.37 + y * 0.71) % (2.0 * math.pi))
    lean_mag = 0.45 + 0.35 * abs(math.sin(x * 0.13 + y * 0.19))
    lean_dx, lean_dy = math.cos(seed_angle) * lean_mag, math.sin(seed_angle) * lean_mag

    # 1. Tronco curvo con 10 anillos cónicos suaves
    bm_t = bmesh.new()
    rings = 10
    segs = 8
    ring_verts: list[list[Any]] = []
    for ri in range(rings + 1):
        t = ri / rings
        # Curva suave tipo palmera caribeña
        off = t * t * 0.65 + t * 0.35
        cx = x + lean_dx * off
        cy = y + lean_dy * off
        cz = z_base + height_m * t
        r_base = 0.25 * (1.0 - t) + 0.125 * t
        if ri == 0:
            r_base *= 1.22
        elif ri % 2 == 1 and ri < rings:
            r_base *= 1.07
        ring = []
        for si in range(segs):
            ang = 2.0 * math.pi * si / segs
            ring.append(bm_t.verts.new((cx + math.cos(ang) * r_base, cy + math.sin(ang) * r_base, cz)))
        ring_verts.append(ring)
    for ri in range(rings):
        r0, r1 = ring_verts[ri], ring_verts[ri + 1]
        for si in range(segs):
            sj = (si + 1) % segs
            bm_t.faces.new([r0[si], r0[sj], r1[sj], r1[si]])
    bm_t.faces.new(list(reversed(ring_verts[0])))
    bm_t.faces.new(ring_verts[-1])

    top_x = x + lean_dx
    top_y = y + lean_dy
    top_z = z_base + height_m

    # Racimo de cocos / corona basal bajo las frondas
    for ci in range(5):
        c_ang = seed_angle + ci * (2.0 * math.pi / 5.0)
        cx = top_x + math.cos(c_ang) * 0.18
        cy = top_y + math.sin(c_ang) * 0.18
        bmesh.ops.create_icosphere(
            bm_t,
            subdivisions=1,
            radius=0.14,
            matrix=Matrix.Translation((cx, cy, top_z - 0.18)),
        )
    _link_bmesh_obj(f"{name}_Tronco", bm_t, mat_trunk, col)

    # 2. 12 frondas pinnadas arqueadas en 2 niveles (6 superiores + 6 inferiores)
    bm_c = bmesh.new()
    frond_len = max(2.8, height_m * 0.44)
    n_seg = 7
    tiers = [
        (6, 0.0, 0.92, 0.95, 1.35),   # superiores: más erguidas
        (6, 0.52, 1.06, 0.42, 2.05),  # inferiores: abiertas y caídas
    ]
    for count, yaw_off, len_mul, pitch_up, droop in tiers:
        flen = frond_len * len_mul
        for fi in range(count):
            az = seed_angle + yaw_off + (2.0 * math.pi * fi / count) + 0.14 * math.sin(fi * 2.1 + x)
            fwd = Vector((math.cos(az), math.sin(az), 0.0))
            side = Vector((-math.sin(az), math.cos(az), 0.0))
            hub = Vector((top_x, top_y, top_z - 0.04)) + fwd * 0.06
            rows_l: list[Any] = []
            rows_m: list[Any] = []
            rows_r: list[Any] = []
            for si in range(n_seg + 1):
                u = si / n_seg
                dist = flen * u
                dz = math.sin(pitch_up) * dist - droop * (u ** 1.85) * 0.85
                center = hub + fwd * (dist * math.cos(pitch_up * 0.45)) + Vector((0.0, 0.0, dz))
                # Perfil ancho al medio con ligera muesca pinnada y punta fina
                half_w = 0.06 if si == 0 else (0.04 if si == n_seg else (0.58 * math.sin(math.pi * (u ** 0.78)) * (0.86 if si % 2 == 0 else 1.05)))
                wing_drop = -0.18 * half_w - 0.08 * u * half_w
                vl = bm_c.verts.new(center - side * half_w + Vector((0.0, 0.0, wing_drop)))
                vm = bm_c.verts.new(center + Vector((0.0, 0.0, 0.04 * (1.0 - u))))
                vr = bm_c.verts.new(center + side * half_w + Vector((0.0, 0.0, wing_drop)))
                rows_l.append(vl)
                rows_m.append(vm)
                rows_r.append(vr)
            for si in range(n_seg):
                bm_c.faces.new([rows_l[si], rows_m[si], rows_m[si + 1], rows_l[si + 1]])
                bm_c.faces.new([rows_m[si], rows_r[si], rows_r[si + 1], rows_m[si + 1]])
    _link_bmesh_obj(f"{name}_Copa", bm_c, mat_leaf, col)


def _add_streetlight(
    name: str,
    x: float,
    y: float,
    yaw_rad: float,
    z_base: float,
    double_arm: bool,
    mat_pole: Any,
    mat_lamp: Any,
    col: Any,
) -> None:
    import bmesh  # type: ignore
    from mathutils import Matrix  # type: ignore

    pole_h = 8.50
    arm_len = 1.70
    # Eje perpendicular hacia la izquierda de la vía (+normal)
    nx, ny = -math.sin(yaw_rad), math.cos(yaw_rad)

    bm_p = bmesh.new()
    bmesh.ops.create_cone(
        bm_p,
        cap_ends=True,
        cap_tris=False,
        segments=10,
        radius1=0.12,
        radius2=0.08,
        depth=pole_h,
        matrix=Matrix.Translation((x, y, z_base + pole_h * 0.5)),
    )
    _link_bmesh_obj(f"{name}_Poste", bm_p, mat_pole, col)

    sides = (-1.0, 1.0) if double_arm else (-1.0,)
    rot_arm = Matrix.Rotation(yaw_rad + math.pi * 0.5, 4, "Z")
    for si, side in enumerate(sides, start=1):
        ax = x + nx * side * (arm_len * 0.5)
        ay = y + ny * side * (arm_len * 0.5)
        bm_a = bmesh.new()
        bmesh.ops.create_cube(
            bm_a,
            size=1.0,
            matrix=Matrix.Translation((ax, ay, z_base + pole_h - 0.12)) @ rot_arm @ Matrix.Diagonal((arm_len, 0.08, 0.08, 1.0)),
        )
        _link_bmesh_obj(f"{name}_Brazo_{si}", bm_a, mat_pole, col)

        lx = x + nx * side * (arm_len - 0.18)
        ly = y + ny * side * (arm_len - 0.18)
        bm_l = bmesh.new()
        bmesh.ops.create_cube(
            bm_l,
            size=1.0,
            matrix=Matrix.Translation((lx, ly, z_base + pole_h - 0.22)) @ rot_arm @ Matrix.Diagonal((0.58, 0.28, 0.10, 1.0)),
        )
        _link_bmesh_obj(f"{name}_LED_{si}", bm_l, mat_lamp, col)


def _split_polyline_outside_x_span(
    pts: Sequence[tuple[float, float]],
    x_min: float,
    x_max: float,
) -> list[list[tuple[float, float]]]:
    """Recorta una polilínea omitiendo el intervalo X `[x_min, x_max]` (ej. vano vehicular)."""
    runs: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    for p in pts:
        if x_min <= p[0] <= x_max:
            if len(cur) >= 2:
                runs.append(cur)
            cur = []
        else:
            cur.append((float(p[0]), float(p[1])))
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def _min_dist_to_polyline(pt: tuple[float, float], ref_pts: Sequence[tuple[float, float]]) -> float:
    px, py = pt
    best = float("inf")
    for i in range(len(ref_pts) - 1):
        ax, ay = ref_pts[i]
        bx, by = ref_pts[i + 1]
        dx, dy = bx - ax, by - ay
        denom = dx * dx + dy * dy
        t = 0.0 if denom < 1e-12 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
        cx, cy = ax + dx * t, ay + dy * t
        d = math.hypot(px - cx, py - cy)
        if d < best:
            best = d
    return best


def _trim_polyline_outside_ribbon(
    pts: Sequence[tuple[float, float]],
    ref_pts: Sequence[tuple[float, float]],
    min_dist: float,
) -> list[list[tuple[float, float]]]:
    """Recorta tramos de una polilínea que entren a menos de `min_dist` del eje `ref_pts`."""
    runs: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    for p in pts:
        fp = (float(p[0]), float(p[1]))
        if _min_dist_to_polyline(fp, ref_pts) <= min_dist:
            if len(cur) >= 2:
                runs.append(cur)
            cur = []
        else:
            cur.append(fp)
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def _trim_polyline_outside_ribbons(
    pts: Sequence[tuple[float, float]],
    blockers: Sequence[tuple[Sequence[tuple[float, float]], float]],
) -> list[list[tuple[float, float]]]:
    runs = [[(float(x), float(y)) for x, y in pts]]
    for ref_pts, min_dist in blockers:
        next_runs: list[list[tuple[float, float]]] = []
        for run in runs:
            next_runs.extend(_trim_polyline_outside_ribbon(run, ref_pts, min_dist))
        runs = next_runs
    return runs


def _clip_polyline_outside_disks(
    pts: Sequence[tuple[float, float]],
    disks: Sequence[tuple[float, float, float]],
) -> list[list[tuple[float, float]]]:
    """Recorta una polilínea eliminando los puntos que caen dentro de cualquier disco `(x, y, r)`."""
    runs: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    for x, y in pts:
        fx, fy = float(x), float(y)
        inside = any(math.hypot(fx - dx, fy - dy) <= r for dx, dy, r in disks)
        if inside:
            if len(cur) >= 2:
                runs.append(cur)
            cur = []
        else:
            cur.append((fx, fy))
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def _create_curbed_island(
    name: str,
    poly_pts: Sequence[tuple[float, float]],
    z_bot: float,
    z_curb: float,
    mat_curb: Any,
    mat_fill: Any,
    col: Any,
    curb_w: float = 0.22,
    smooth_passes: int = 1,
) -> list[tuple[float, float]]:
    """Construye una isla vial elevada con brocal de concreto cerrado e interior de grama natural."""
    pts = _smooth_chaikin_closed(poly_pts, passes=smooth_passes) if smooth_passes > 0 else [(float(x), float(y)) for x, y in poly_pts]
    _create_extruded_poly(f"{name}_Base", pts, z_bot, z_curb - 0.02, mat_fill, col, uv_scale=4.0)
    closed_ring = pts + [pts[0]]
    _create_extruded_ribbon(f"{name}_Brocal", closed_ring, curb_w * 0.5, z_bot, z_curb, mat_curb, col)
    return pts


def _create_oriented_crosswalk(
    name: str,
    cx: float,
    cy: float,
    yaw_rad: float,
    road_width_m: float,
    n_stripes: int,
    stripe_len_m: float,
    z_bot: float,
    z_top: float,
    mat: Any,
    col: Any,
) -> None:
    """Construye un paso de cebra con franjas exactamente perpendiculares al eje vial (`yaw_rad`)."""
    import bmesh  # type: ignore
    import bpy  # type: ignore
    from mathutils import Matrix  # type: ignore

    usable_w = max(2.0, road_width_m - 0.9)
    pitch = usable_w / max(1, n_stripes)
    stripe_w = pitch * 0.54
    bm = bmesh.new()
    rot_m = Matrix.Rotation(yaw_rad, 4, "Z")
    nx, ny = -math.sin(yaw_rad), math.cos(yaw_rad)
    mid_z = 0.5 * (z_bot + z_top)
    hz = max(0.004, z_top - z_bot)
    for si in range(n_stripes):
        lat = -usable_w * 0.5 + (si + 0.5) * pitch
        px = cx + nx * lat
        py = cy + ny * lat
        bmesh.ops.create_cube(
            bm,
            size=1.0,
            matrix=Matrix.Translation((px, py, mid_z)) @ rot_m @ Matrix.Diagonal((stripe_len_m, stripe_w, hz, 1.0)),
        )
    _link_bmesh_obj(name, bm, mat, col)


def _polyline_yaw_near(pts: Sequence[tuple[float, float]], target_x: float, target_y: float) -> float:
    best_d = float("inf")
    best_yaw = 0.0
    for a, b in zip(pts[:-1], pts[1:]):
        mx, my = 0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])
        d = math.hypot(mx - target_x, my - target_y)
        if d < best_d:
            best_d = d
            best_yaw = math.atan2(b[1] - a[1], b[0] - a[0])
    return best_yaw


def _disk_poly_2d(cx: float, cy: float, r: float, segs: int = 16) -> list[tuple[float, float]]:
    return [(cx + r * math.cos(2.0 * math.pi * i / segs), cy + r * math.sin(2.0 * math.pi * i / segs)) for i in range(segs)]


def _build_av_aeropuerto(
    contract: dict[str, Any],
    col: Any,
    mats: dict[str, Any],
    tpls: dict[str, Any] | None = None,
) -> None:
    """
    Construye la red vial de ingeniería civil calibrada sobre Google Satellite z=19/18:
    hombrillos/bermas, 8 calzadas Catmull-Rom, losas unificadas de intersección,
    demarcación recortada fuera de cruces, 5 pasos de cebra perpendiculares,
    4 islas con brocal (incl. Plaza Contemplativa JAA real) y 2 medianas divididas.
    """
    ext = compute_extended_highway_polylines(contract)
    junction_disks = compute_highway_junction_disks()
    islands = compute_highway_islands()

    n_pts = ext["calzada_norte"]["pts"]
    n_hw = ext["calzada_norte"]["ancho_m"] * 0.5
    s_pts = ext["calzada_sur"]["pts"]
    s_hw = ext["calzada_sur"]["ancho_m"] * 0.5
    se_pts = ext["calzada_se_troncal"]["pts"]
    se_hw = ext["calzada_se_troncal"]["ancho_m"] * 0.5
    r_dist_pts = ext["ramal_distribuidor"]["pts"]
    r_dist_hw = ext["ramal_distribuidor"]["ancho_m"] * 0.5
    r_so_pts = ext["ramal_suroeste"]["pts"]
    r_so_hw = ext["ramal_suroeste"]["ancho_m"] * 0.5
    nw_pts = ext["ramal_terminal_nw"]["pts"]
    nw_hw = ext["ramal_terminal_nw"]["ancho_m"] * 0.5
    wret_pts = ext["ramal_oeste_retorno"]["pts"]
    wret_hw = ext["ramal_oeste_retorno"]["ancho_m"] * 0.5
    wpark_pts = ext["ramal_oeste_parqueo"]["pts"]
    wpark_hw = ext["ramal_oeste_parqueo"]["ancho_m"] * 0.5
    i_pts = ext["isla_central"]["pts"]
    i_hw = ext["isla_central"]["ancho_m"] * 0.5
    ise_pts = ext["isla_central_se"]["pts"]
    ise_hw = ext["isla_central_se"]["ancho_m"] * 0.5

    # 1. Hombrillos / bermas compactadas bajo todas las calzadas (+1.25 m por lado)
    # 1. Hombrillos / bermas compactadas estratificados (+1.25 m/lado, 0.5 mm entre sí, 0 Z-fighting)
    for si, (k, r_dict) in enumerate(
        (
            ("Calzada_Norte", ext["calzada_norte"]),
            ("Calzada_Sur", ext["calzada_sur"]),
            ("Calzada_SE_Troncal", ext["calzada_se_troncal"]),
            ("Ramal_Distribuidor", ext["ramal_distribuidor"]),
            ("Ramal_SO", ext["ramal_suroeste"]),
            ("Ramal_Terminal_NW", ext["ramal_terminal_nw"]),
            ("Ramal_Oeste_Retorno", ext["ramal_oeste_retorno"]),
            ("Ramal_Oeste_Parqueo", ext["ramal_oeste_parqueo"]),
        )
    ):
        _create_extruded_ribbon(
            f"M3_Av_Hombrillo_{k}",
            r_dict["pts"],
            r_dict["ancho_m"] * 0.5 + 1.25,
            Z_ROAD_BOT,
            Z_ROAD_TOP - 0.025 - si * 0.0005,
            mats["road_shoulder"],
            col,
        )

    # 2. Losas unificadas de intersección (asphalt_junction sin rampa UV.y, Z_ROAD_TOP - 0.005)
    apron_jaa_pts = _smooth_chaikin_closed(
        [(55.5, -87.2), (64.0, -84.2), (71.5, -85.5), (75.0, -96.5), (69.0, -100.0), (57.5, -93.5)],
        passes=2,
    )
    _create_extruded_poly(
        "M3_Av_Interseccion_PlazaJAA",
        apron_jaa_pts,
        Z_ROAD_BOT,
        Z_ROAD_TOP - 0.005,
        mats["asphalt_junction"],
        col,
        uv_scale=6.0,
    )
    yso_nose_curb = sample_catmull_rom_2d(
        [(-173.78, -53.30), (-170.80, -54.50), (-169.80, -55.30), (-170.80, -56.20), (-173.47, -56.75)],
        step_m=0.6,
    )
    _create_extruded_poly(
        "M3_Av_Interseccion_Y_SO",
        yso_nose_curb + [(-162.0, -56.5), (-162.0, -54.5)],
        Z_ROAD_BOT,
        Z_ROAD_TOP - 0.005,
        mats["asphalt_junction"],
        col,
        uv_scale=6.0,
    )
    _create_extruded_ribbon("M3_Av_YSO_Nariz_Brocal", yso_nose_curb, 0.15, Z_ROAD_BOT, 0.02, mats["concrete_light"], col)
    _create_extruded_poly(
        "M3_Av_Interseccion_PlazaJAA_Oeste",
        [(3.0, -67.6), (17.5, -64.0), (17.5, -73.0)],
        Z_ROAD_BOT,
        Z_ROAD_TOP - 0.005,
        mats["asphalt_junction"],
        col,
        uv_scale=6.0,
    )
    _create_extruded_poly("M3_Av_Interseccion_Oeste_Hub", _disk_poly_2d(-482.0, 41.0, 10.5, 16), Z_ROAD_BOT, Z_ROAD_TOP - 0.005, mats["asphalt_junction"], col, uv_scale=6.0)
    _create_extruded_poly("M3_Av_Interseccion_TermNW_Hub", _disk_poly_2d(-322.0, 44.0, 9.5, 16), Z_ROAD_BOT, Z_ROAD_TOP - 0.005, mats["asphalt_junction"], col, uv_scale=6.0)

    # Embocadura curva abocinada de acceso al estacionamiento (triangulación exacta CCW con tessellate_polygon, 0 normales invertidas)
    def _create_concave_extruded_poly(
        name: str,
        pts_2d: Sequence[tuple[float, float]],
        z0: float,
        z1: float,
        mat: Any,
        uv_scale: float = 5.0,
    ) -> Any:
        import bmesh  # type: ignore
        import mathutils  # type: ignore
        from mathutils.geometry import tessellate_polygon  # type: ignore

        pts = [(float(x), float(y)) for x, y in pts_2d]
        sa = 0.5 * sum(
            pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
            for i in range(len(pts))
        )
        if sa < 0.0:
            pts.reverse()
        bm = bmesh.new()
        bot = [bm.verts.new((x, y, z0)) for x, y in pts]
        top = [bm.verts.new((x, y, z1)) for x, y in pts]
        n = len(pts)
        tris = tessellate_polygon([[mathutils.Vector((x, y, 0.0)) for x, y in pts]])
        for a, b, c in tris:
            pa, pb, pc = pts[a], pts[b], pts[c]
            cr = (pb[0] - pa[0]) * (pc[1] - pa[1]) - (pb[1] - pa[1]) * (pc[0] - pa[0])
            if cr < 0.0:
                b, c = c, b
            if abs(cr) > 1e-9:
                bm.faces.new([top[a], top[b], top[c]])
                bm.faces.new([bot[a], bot[c], bot[b]])
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new([bot[i], bot[j], top[j], top[i]])
        bm.normal_update()
        uv_layer = bm.loops.layers.uv.new("UVMap")
        for f in bm.faces:
            for lp in f.loops:
                co = lp.vert.co
                lp[uv_layer].uv = (co.x / uv_scale, co.y / uv_scale)
        return _link_bmesh_obj(name, bm, mat, col)

    w_flare = sample_catmull_rom_2d(
        [(-162.5, -32.8), (-162.7, -37.8), (-163.8, -42.0), (-166.5, -44.4), (-170.5, -44.4), (-174.74, -42.58)],
        step_m=0.8,
    )
    e_flare = sample_catmull_rom_2d(
        [(-153.5, -32.8), (-153.2, -39.5), (-151.6, -45.5), (-148.5, -49.8), (-144.7, -53.0), (-140.00, -54.16)],
        step_m=0.8,
    )
    acc_poly = list(w_flare) + [(-174.74, -47.0), (-140.00, -58.8)] + list(reversed(e_flare))
    _create_concave_extruded_poly("M3_Av_Aeropuerto_Acceso_Estacionamiento", acc_poly, Z_PARKING_BOT, Z_ROAD_TOP - 0.006, mats["asphalt_junction"], uv_scale=5.0)
    _create_extruded_ribbon("M3_Av_Acceso_Brocal_O", w_flare, 0.16, Z_ROAD_BOT, 0.02, mats["concrete_light"], col)
    _create_extruded_ribbon("M3_Av_Acceso_Brocal_O_Franja", w_flare, 0.13, 0.02, 0.026, mats["yellow_paint"], col)
    _create_extruded_ribbon("M3_Av_Acceso_Brocal_E", e_flare, 0.16, Z_ROAD_BOT, 0.02, mats["concrete_light"], col)
    _create_extruded_ribbon("M3_Av_Acceso_Brocal_E_Franja", e_flare, 0.13, 0.02, 0.026, mats["yellow_paint"], col)

    # 3. Estratificación Z estricta (separación >= 0.5 mm en todas las calzadas y ramales, 0 Z-fighting)
    z_norte = Z_ROAD_TOP
    z_sur = Z_ROAD_TOP - 0.001
    z_se = Z_ROAD_TOP - 0.002
    z_ram = Z_ROAD_TOP - 0.003

    _create_extruded_ribbon("M3_Av_Aeropuerto_Calzada_Norte", n_pts, n_hw, Z_ROAD_BOT, z_norte, mats["asphalt_road"], col)
    _create_extruded_ribbon("M3_Av_Aeropuerto_Calzada_Sur", s_pts, s_hw, Z_ROAD_BOT, z_sur, mats["asphalt_road"], col)
    _create_extruded_ribbon("M3_Av_Aeropuerto_Calzada_SE_Troncal", se_pts, se_hw, Z_ROAD_BOT, z_se, mats["asphalt_road"], col)

    for k, r_dict, z_r in (
        ("Ramal_Distribuidor", ext["ramal_distribuidor"], Z_ROAD_TOP - 0.0030),
        ("Ramal_SO", ext["ramal_suroeste"], Z_ROAD_TOP - 0.0032),
        ("Ramal_Oeste_Retorno", ext["ramal_oeste_retorno"], Z_ROAD_TOP - 0.0035),
        ("Ramal_Oeste_Parqueo", ext["ramal_oeste_parqueo"], Z_ROAD_TOP - 0.0040),
        ("Ramal_Terminal_NW", ext["ramal_terminal_nw"], Z_ROAD_TOP - 0.0045),
    ):
        _create_extruded_ribbon(f"M3_Av_Aeropuerto_{k}", r_dict["pts"], r_dict["ancho_m"] * 0.5, Z_ROAD_BOT, z_r, mats["asphalt_road"], col)

    # 4. Demarcación vial por lado (bordes/brocales exteriores continuos en cruces en T)
    all_road_ribbons = [
        (n_pts, n_hw),
        (s_pts, s_hw),
        (se_pts, se_hw),
        (r_dist_pts, r_dist_hw),
        (r_so_pts, r_so_hw),
        (nw_pts, nw_hw),
        (wret_pts, wret_hw),
        (wpark_pts, wpark_hw),
    ]
    crosswalk_disks = [
        (-141.1, -58.8, 3.6),
        (52.9, -90.2, 3.2),
        (68.7, -80.1, 3.2),
        (77.0, -103.2, 3.2),
    ]

    def _draw_markings(
        tag: str,
        pts: list[tuple[float, float]],
        hw: float,
        z_top: float,
        center_mode: str,
        disks_i: Sequence[tuple[float, float, float]],
        disks_d: Sequence[tuple[float, float, float]],
        disks_c: Sequence[tuple[float, float, float]],
        skip_curbs: bool = False,
    ) -> None:
        edge_blockers = [(op, ohw - 0.10) for op, ohw in all_road_ribbons if op is not pts]
        curb_blockers = [(op, ohw + 0.25) for op, ohw in all_road_ribbons if op is not pts]
        for s_lbl, sgn, s_disks in (("I", 1.0, disks_i), ("D", -1.0, disks_d)):
            edge_raw = offset_polyline_2d(pts, sgn * (hw - 0.35))
            e_runs = _clip_polyline_outside_disks(edge_raw, s_disks) if s_disks else [edge_raw]
            ei = 0
            for e0 in e_runs:
                for run in _trim_polyline_outside_ribbons(e0, edge_blockers):
                    ei += 1
                    _create_extruded_ribbon(f"M3_Av_{tag}_Borde_{s_lbl}_{ei:02d}", run, 0.065, z_top, z_top + 0.006, mats["white_paint"], col)
            if not skip_curbs:
                curb_raw = offset_polyline_2d(pts, sgn * (hw + 0.16))
                c_runs = _clip_polyline_outside_disks(curb_raw, s_disks) if s_disks else [curb_raw]
                ci = 0
                for c0 in c_runs:
                    for run in _trim_polyline_outside_ribbons(c0, curb_blockers):
                        ci += 1
                        _create_extruded_ribbon(f"M3_Av_{tag}_Brocal_{s_lbl}_{ci:02d}", run, 0.15, Z_ROAD_BOT, 0.02, mats["concrete_light"], col)

        # Marcas centrales recortadas también fuera de pasos de cebra y líneas de pare
        center_clip = list(disks_c) + crosswalk_disks
        if center_mode == "dash_white":
            for ri, run in enumerate(_clip_polyline_outside_disks(pts, center_clip), start=1):
                for di, seg in enumerate(compute_road_dash_segments(run, dash_len=3.5, gap_len=5.5), start=1):
                    _create_extruded_ribbon(f"M3_Av_{tag}_Dash_{ri}_{di:02d}", seg, 0.06, z_top, z_top + 0.006, mats["white_paint"], col)
        elif center_mode == "double_yellow_then_dash":
            bidir = [p for p in pts if p[0] <= 106.0]
            dual = [p for p in pts if p[0] >= 118.0]
            for ri, run in enumerate(_clip_polyline_outside_disks(bidir, center_clip), start=1):
                for idx, off in enumerate((-0.14, 0.14), start=1):
                    _create_extruded_ribbon(f"M3_Av_{tag}_DA_{ri}_{idx}", offset_polyline_2d(run, off), 0.055, z_top, z_top + 0.008, mats["yellow_paint"], col)
            for ri, run in enumerate(_clip_polyline_outside_disks(dual, center_clip), start=1):
                for di, seg in enumerate(compute_road_dash_segments(run, dash_len=3.5, gap_len=5.5), start=1):
                    _create_extruded_ribbon(f"M3_Av_{tag}_Dash_{ri}_{di:02d}", seg, 0.06, z_top, z_top + 0.006, mats["white_paint"], col)
        elif center_mode == "ramal_dist":
            # Línea blanca continua últimos 32 m antes de Plaza JAA
            cum = [0.0]
            for a, b in zip(pts[:-1], pts[1:]):
                cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
            split_s = max(0.0, cum[-1] - 32.0)
            dash_part = [p for p, cs in zip(pts, cum) if cs <= split_s + 2.5]
            solid_part = [p for p, cs in zip(pts, cum) if cs >= split_s]
            for ri, run in enumerate(_clip_polyline_outside_disks(dash_part, center_clip), start=1):
                for di, seg in enumerate(compute_road_dash_segments(run, dash_len=3.5, gap_len=5.5), start=1):
                    _create_extruded_ribbon(f"M3_Av_{tag}_Dash_{ri}_{di:02d}", seg, 0.06, z_top, z_top + 0.006, mats["white_paint"], col)
            for ri, run in enumerate(_clip_polyline_outside_disks(solid_part, center_clip), start=1):
                _create_extruded_ribbon(f"M3_Av_{tag}_Solid_{ri}", run, 0.07, z_top, z_top + 0.007, mats["white_paint"], col)
        elif center_mode == "double_yellow":
            for ri, run in enumerate(_clip_polyline_outside_disks(pts, center_clip), start=1):
                for idx, off in enumerate((-0.14, 0.14), start=1):
                    _create_extruded_ribbon(f"M3_Av_{tag}_DA_{ri}_{idx}", offset_polyline_2d(run, off), 0.055, z_top, z_top + 0.008, mats["yellow_paint"], col)

    d = junction_disks
    _draw_markings("Norte", n_pts, n_hw, z_norte, "double_yellow_then_dash", [d[4], d[5], d[6]], [d[1], d[2], d[3]], [d[1], d[2], d[3], d[5], d[6]])
    _draw_markings("Sur", s_pts, s_hw, z_sur, "dash_white", [], [d[2]], [d[2]])
    _draw_markings("SE", se_pts, se_hw, z_se, "dash_white", [d[0], d[1]], [d[1]], [d[0], d[1]])
    _draw_markings("RDist", r_dist_pts, r_dist_hw, z_ram, "ramal_dist", [d[0], d[2]], [d[0], d[2]], [d[0], d[2]])
    _draw_markings("RSO", r_so_pts, r_so_hw, z_ram, "double_yellow", [d[3]], [], [d[3]])
    _draw_markings("RNW", nw_pts, nw_hw, z_ram, "dash_white", [d[5]], [d[5], d[7]], [d[5], d[7]])
    _draw_markings("WRet", wret_pts, wret_hw, z_ram, "dash_white", [d[6], d[7]], [d[6], d[7]], [d[6], d[7]], skip_curbs=True)
    _draw_markings("WPark", wpark_pts, wpark_hw, z_ram, "dash_white", [d[6]], [d[6]], [d[6]], skip_curbs=True)

    # Chevron blanco de divergencia sobre la cuña asfaltada de Plaza JAA Oeste
    def _add_gore_chevrons(
        tag: str,
        apex: tuple[float, float],
        base_l: tuple[float, float],
        base_r: tuple[float, float],
        n_bars: int,
        z_bot: float,
        z_top: float,
    ) -> None:
        _create_extruded_ribbon(f"M3_Av_Gore_{tag}_L", [apex, base_l], 0.08, z_bot, z_top, mats["white_paint"], col)
        _create_extruded_ribbon(f"M3_Av_Gore_{tag}_R", [apex, base_r], 0.08, z_bot, z_top, mats["white_paint"], col)
        for bi in range(1, n_bars + 1):
            t_l = bi / (n_bars + 0.8)
            t_r = min(0.95, t_l + 0.14)
            pl = (apex[0] + (base_l[0] - apex[0]) * t_l, apex[1] + (base_l[1] - apex[1]) * t_l)
            pr = (apex[0] + (base_r[0] - apex[0]) * t_r, apex[1] + (base_r[1] - apex[1]) * t_r)
            _create_extruded_ribbon(f"M3_Av_Gore_{tag}_C{bi}", [pl, pr], 0.14, z_bot, z_top, mats["white_paint"], col)

    _add_gore_chevrons("PlazaJAA_Oeste", (4.0, -67.6), (13.5, -66.3), (13.5, -70.6), 3, z_se, Z_ROAD_TOP + 0.007)

    # 5. 5 pasos de cebra perpendiculares reales + líneas de pare (0.40 m, 2.0 m antes de cada cebra)
    def _add_stop_bar(name: str, cx: float, cy: float, yaw_rad: float, road_width_m: float, offset_along_m: float, z_bot: float, z_top: float) -> None:
        import bmesh  # type: ignore
        from mathutils import Matrix  # type: ignore

        px = cx + math.cos(yaw_rad) * offset_along_m
        py = cy + math.sin(yaw_rad) * offset_along_m
        bm = bmesh.new()
        bmesh.ops.create_cube(
            bm,
            size=1.0,
            matrix=Matrix.Translation((px, py, 0.5 * (z_bot + z_top)))
            @ Matrix.Rotation(yaw_rad, 4, "Z")
            @ Matrix.Diagonal((0.40, max(2.0, road_width_m - 0.9), max(0.004, z_top - z_bot), 1.0)),
        )
        _link_bmesh_obj(name, bm, mats["white_paint"], col)

    _create_oriented_crosswalk("M3_Av_Cebra_Acceso", -158.0, -35.0, math.pi * 0.5, 9.2, 6, 2.2, Z_ROAD_TOP - 0.005, Z_ROAD_TOP + 0.006, mats["white_paint"], col)
    _add_stop_bar("M3_Av_Acceso_Linea_Pare", -158.0, -35.0, math.pi * 0.5, 9.2, -2.0, Z_ROAD_TOP - 0.005, Z_ROAD_TOP + 0.006)

    yaw_aerop = _polyline_yaw_near(n_pts, -141.1, -58.8)
    _create_oriented_crosswalk("M3_Av_Cebra_AvAerop", -141.1, -58.8, yaw_aerop, 8.6, 6, 2.4, z_norte, z_norte + 0.008, mats["white_paint"], col)
    _add_stop_bar("M3_Av_Linea_Pare_AvAerop", -141.1, -58.8, yaw_aerop, 8.6, 2.9, z_norte, z_norte + 0.008)

    yaw_jaa_o = _polyline_yaw_near(se_pts, 52.9, -90.2)
    _create_oriented_crosswalk("M3_Av_Cebra_JAA_Oeste", 52.9, -90.2, yaw_jaa_o, 7.4, 6, 2.2, z_se, Z_ROAD_TOP + 0.008, mats["white_paint"], col)
    _add_stop_bar("M3_Av_Linea_Pare_JAA_Oeste", 52.9, -90.2, yaw_jaa_o, 7.4, -2.0, z_se, Z_ROAD_TOP + 0.008)

    yaw_jaa_n = _polyline_yaw_near(r_dist_pts, 68.7, -80.1)
    _create_oriented_crosswalk("M3_Av_Cebra_JAA_Norte", 68.7, -80.1, yaw_jaa_n, 7.4, 6, 2.2, z_ram, Z_ROAD_TOP + 0.008, mats["white_paint"], col)
    _add_stop_bar("M3_Av_Linea_Pare_JAA_Norte", 68.7, -80.1, yaw_jaa_n, 7.4, -2.0, z_ram, Z_ROAD_TOP + 0.008)

    yaw_jaa_se = _polyline_yaw_near(se_pts, 77.0, -103.2)
    _create_oriented_crosswalk("M3_Av_Cebra_JAA_SE", 77.0, -103.2, yaw_jaa_se, 7.4, 6, 2.2, z_se, Z_ROAD_TOP + 0.008, mats["white_paint"], col)
    _add_stop_bar("M3_Av_Linea_Pare_JAA_SE", 77.0, -103.2, yaw_jaa_se, 7.4, 2.0, z_se, Z_ROAD_TOP + 0.008)

    # 6. 3 islas viales con brocal + 2 medianas divididas con remate semicircular ("nariz de toro")
    _create_curbed_island("M3_Ctx_PlazaJAA", islands["plaza_jaa"], Z_ROAD_BOT, 0.04, mats["concrete_light"], mats["wild_meadow"], col, curb_w=0.28, smooth_passes=1)
    agua_pts = [(25.5, -70.0), (46.5, -63.5), (41.0, -73.5)]
    _create_extruded_poly("M3_Ctx_PlazaJAA_Agua", agua_pts, -0.05, 0.035, mats["plaza_water"], col, uv_scale=2.0)
    _create_extruded_ribbon("M3_Ctx_PlazaJAA_Agua_Borde", agua_pts + [agua_pts[0]], 0.18, -0.05, 0.07, mats["concrete_light"], col)
    _create_extruded_poly("M3_Ctx_PlazaJAA_Anden", [(44.5, -74.5), (64.0, -59.8), (55.5, -76.5)], -0.04, 0.045, mats["concrete_light"], col, uv_scale=3.0)
    _create_extruded_poly("M3_Ctx_PlazaJAA_Isla", [(48.0, -72.8), (60.0, -63.5), (55.0, -74.8)], -0.02, 0.07, mats["terracotta_canopy"], col, uv_scale=2.0)
    _create_box("M3_Ctx_PlazaJAA_Monumento", 54.2, 55.8, -71.2, -69.6, 0.07, 1.95, mats["white_paint"], col)

    _create_curbed_island("M3_Isla_Gore_SE", islands["gore_se"], Z_ROAD_BOT, 0.04, mats["concrete_light"], mats["grass_median"], col, curb_w=0.24, smooth_passes=1)
    _create_curbed_island("M3_Isla_Distribuidor_Oeste", islands["isla_west"], Z_ROAD_BOT, 0.04, mats["concrete_light"], mats["grass_median"], col, curb_w=0.24, smooth_passes=1)

    _create_extruded_ribbon("M3_Av_Aeropuerto_Isla_Central_Brocal", i_pts, i_hw, Z_ROAD_BOT, 0.08, mats["concrete_light"], col)
    _create_extruded_ribbon("M3_Av_Aeropuerto_Isla_Central_Cesped", i_pts, min(0.82, i_hw - 0.24), 0.08, 0.13, mats["grass_median"], col)
    _create_extruded_poly("M3_Av_Aeropuerto_Isla_Central_Nariz_Brocal", _disk_poly_2d(118.0, -32.0, i_hw, 12), Z_ROAD_BOT, 0.079, mats["concrete_light"], col, uv_scale=3.0)
    _create_extruded_poly("M3_Av_Aeropuerto_Isla_Central_Nariz_Cesped", _disk_poly_2d(118.0, -32.0, i_hw - 0.24, 12), 0.079, 0.129, mats["grass_median"], col, uv_scale=3.0)

    _create_extruded_ribbon("M3_Av_Aeropuerto_Isla_Central_SE_Brocal", ise_pts, ise_hw, Z_ROAD_BOT, 0.08, mats["concrete_light"], col)
    _create_extruded_ribbon("M3_Av_Aeropuerto_Isla_Central_SE_Cesped", ise_pts, min(0.92, ise_hw - 0.24), 0.08, 0.13, mats["grass_median"], col)
    _create_extruded_poly("M3_Av_Aeropuerto_Isla_Central_SE_Nariz_Brocal", _disk_poly_2d(109.0, -120.5, ise_hw, 12), Z_ROAD_BOT, 0.079, mats["concrete_light"], col, uv_scale=3.0)
    _create_extruded_poly("M3_Av_Aeropuerto_Isla_Central_SE_Nariz_Cesped", _disk_poly_2d(109.0, -120.5, ise_hw - 0.24, 12), 0.079, 0.129, mats["grass_median"], col, uv_scale=3.0)

    # 7. Defensa metálica galvanizada continua (X in [40, 260], lado norte) + cerca de postes blancos (X in [-94, 210])
    guard_src = [p for p in n_pts if 40.0 <= p[0] <= 260.0]
    if len(guard_src) >= 2:
        guard_line = offset_polyline_2d(guard_src, n_hw + 0.65)
        _create_extruded_ribbon("M3_Av_Aeropuerto_Defensa_Norte_1", guard_line, 0.06, 0.55, 0.80, mats["metal_galv"], col)
        for gi, (gx, gy, _gyaw) in enumerate(compute_road_streetlight_poses(guard_line, spacing_m=4.5, lateral_offset_m=0.0), start=1):
            _create_box(f"M3_Av_Defensa_Poste_1_{gi:02d}", gx - 0.05, gx + 0.05, gy - 0.05, gy + 0.05, Z_TERRAIN_TOP, 0.85, mats["metal_galv"], col)

    wf_src = [p for p in n_pts if -94.0 <= p[0] <= 210.0]
    if len(wf_src) >= 2:
        wf_line = offset_polyline_2d(wf_src, n_hw + 2.0)
        for wi, (wx, wy, _wyaw) in enumerate(compute_road_streetlight_poses(wf_line, spacing_m=5.2, lateral_offset_m=0.0), start=1):
            _create_box(f"M3_Cerca_Blanca_Poste_{wi:02d}", wx - 0.08, wx + 0.08, wy - 0.08, wy + 0.08, Z_MEADOW_TOP, 1.55, mats["white_paint"], col)

    # 8. Postes de alumbrado público reales (estrictamente fuera de discos de intersección y calzadas secundarias)
    def _lamp_dist_to_seg(px: float, py: float, a: tuple[float, float], b: tuple[float, float]) -> float:
        dx, dy = b[0] - a[0], b[1] - a[1]
        d2 = dx * dx + dy * dy
        t = 0.0 if d2 < 1e-12 else max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / d2))
        return math.hypot(px - (a[0] + t * dx), py - (a[1] + t * dy))

    tpl_lamp = (tpls.get("highway_lamp") or tpls.get("street_lamp")) if tpls else None
    north_lamp_src = [p for p in n_pts if -440.0 <= p[0] <= 105.0]
    for li, (lx, ly, lyaw) in enumerate(compute_road_streetlight_poses(north_lamp_src, spacing_m=42.0, lateral_offset_m=n_hw + 0.90), start=1):
        if any(math.hypot(lx - dx, ly - dy) < r + 1.0 for dx, dy, r in junction_disks):
            continue
        if any(
            _lamp_dist_to_seg(lx, ly, opts[i], opts[i + 1]) < ohw + 0.85
            for opts, ohw in all_road_ribbons[1:]
            for i in range(len(opts) - 1)
        ):
            continue
        z_lamp = Z_MEADOW_TOP if (-97.0 <= lx <= 290.0 and ly <= 46.5) else (Z_ROAD_TOP - 0.025)
        if tpl_lamp is not None:
            lamp_h = max(0.5, float(tpl_lamp[2].z - tpl_lamp[1].z))
            arm_az = math.degrees(lyaw) - 90.0 - float(tpl_lamp[4])
            _spawn_instance(f"M3_Av_Luminaria_Norte_{li:02d}", tpl_lamp, col, pos=(lx, ly, z_lamp), rot_deg=(0.0, 0.0, arm_az), scale=8.2 / lamp_h)
        else:
            _add_streetlight(f"M3_Av_Luminaria_Norte_{li:02d}", lx, ly, lyaw, z_lamp, False, mats["metal_galv"], mats["lamp_led"], col)

    for mtag, mpts in (("Este", i_pts), ("SE", ise_pts)):
        for li, (lx, ly, lyaw) in enumerate(compute_road_streetlight_poses(mpts, spacing_m=46.0, lateral_offset_m=0.0), start=1):
            if any(math.hypot(lx - dx, ly - dy) < r + 1.0 for dx, dy, r in junction_disks):
                continue
            if tpl_lamp is not None:
                lamp_h = max(0.5, float(tpl_lamp[2].z - tpl_lamp[1].z))
                for suf, ddeg, sgn in (("A", -90.0, -1.0), ("B", 90.0, 1.0)):
                    lx_s = lx + sgn * 1.15 * math.cos(lyaw)
                    ly_s = ly + sgn * 1.15 * math.sin(lyaw)
                    if any(math.hypot(lx_s - dx, ly_s - dy) < r + 1.0 for dx, dy, r in junction_disks):
                        continue
                    arm_az = math.degrees(lyaw) + ddeg - float(tpl_lamp[4])
                    _spawn_instance(f"M3_Av_Luminaria_{mtag}_{li:02d}_{suf}", tpl_lamp, col, pos=(lx_s, ly_s, 0.13), rot_deg=(0.0, 0.0, arm_az), scale=8.2 / lamp_h)
            else:
                _add_streetlight(f"M3_Av_Luminaria_{mtag}_{li:02d}", lx, ly, lyaw, 0.13, True, mats["metal_galv"], mats["lamp_led"], col)


def _build_galeria_comercial(
    contract: dict[str, Any],
    col: Any,
    mats: dict[str, Any],
    tpls: dict[str, Any] | None = None,
) -> None:
    """Construye los 7 locales reales que flanquean al Comedor IUAC con alero terracota y letreros."""
    gal_bbox = contract["edificios_contexto_existentes_m"]["galeria_comercial_strip"]["bbox_m3"]
    com_ext = contract["comedor_pose_local"]["bbox_exterior_muros_m3"]
    gy0, gy1 = float(gal_bbox[2]), float(gal_bbox[3])

    # Bloques traseros de Vecino_Sur y Vecino_Norte integrados en escena_comedor.blend
    for bname, x0, x1, y0, y1, z0, z1 in split_galeria_around_comedor(
        gal_bbox,
        comedor_canopy_x=(-147.20, -130.85),
        comedor_ext_x=(com_ext["x_min"], com_ext["x_max"]),
    ):
        if bname in ("Galeria_Trasera_Vecino_Sur", "Galeria_Trasera_Vecino_Norte"):
            mat_b = mats["charcoal_facade"] if "Sur" in bname else mats["stucco_light"]
            _create_box(f"M3_{bname}", x0, x1, y0, y1, z0, z1, mat_b, col, uv_scale=4.0)
            _create_box(f"M3_{bname}_Pretil", x0 - 0.08, x1 + 0.08, y0 - 0.08, y1 + 0.08, z1, z1 + 0.35, mats["concrete_dark"], col, uv_scale=3.0)

    # Aceras frontales continuas + aleros corridos rojo terracota (igual a Comedor/IMG_5860.png)
    for wing_lbl, wx0, wx1 in (("Oeste", -205.50, -147.20), ("Este", -130.85, -101.50)):
        _create_box(f"M3_Acera_Galeria_{wing_lbl}", wx0, wx1, 17.48, gy0 - 0.022, Z_PARKING_BOT, -0.02, mats["concrete_light"], col, uv_scale=3.0)
        _create_box(f"M3_Acera_Borde_Terracota_{wing_lbl}", wx0, wx1, 17.46, 17.78, -0.03, -0.015, mats["terracotta_canopy"], col, uv_scale=2.0)
        _create_box(f"M3_Galeria_Alero_{wing_lbl}", wx0, wx1, 18.16, gy0 + 0.06, 2.72, 2.98, mats["terracotta_canopy"], col, uv_scale=3.0)
        _create_box(f"M3_Galeria_Alero_Frente_{wing_lbl}", wx0, wx1, 18.12, 18.22, 2.70, 3.00, mats["terracotta_canopy"], col, uv_scale=2.0)
        # Correas inferiores del alero
        n_raf = max(4, int((wx1 - wx0) // 1.6))
        for ri in range(n_raf + 1):
            rx = wx0 + 0.35 + ri * ((wx1 - wx0 - 0.70) / n_raf)
            _create_box(f"M3_Galeria_Correa_{wing_lbl}_{ri:02d}", rx - 0.035, rx + 0.035, 18.20, gy0 - 0.025, 2.66, 2.718, mats["terracotta_dark"], col)

    # 7 locales diferenciados
    for ten in compute_galeria_tenant_specs():
        tid = ten["id"]
        x0, x1 = float(ten["x0"]), float(ten["x1"])
        pz = float(ten["parapet_z"])
        w_mat = mats.get(ten["wall_mat"], mats["stucco_light"])
        a_mat = mats.get(ten["accent_mat"], mats["concrete_dark"])
        cx = 0.5 * (x0 + x1)
        span = x1 - x0

        # Cuerpo principal + zócalo + cubierta
        _create_box(f"M3_Local_{tid}_Cuerpo", x0, x1, gy0 + 0.35, gy1, Z_PARKING_TOP, 3.95, w_mat, col, uv_scale=4.0)
        _create_box(f"M3_Local_{tid}_Zocalo", x0 + 0.352, x1 - 0.352, gy0 - 0.02, gy0 + 0.36, Z_PARKING_TOP, 0.28, mats["concrete_dark"], col, uv_scale=2.5)
        # Parapeto frontal con altura específica de cada local
        _create_box(f"M3_Local_{tid}_Parapeto", x0 + 0.02, x1 - 0.02, gy0 - 0.04, gy0 + 0.45, 2.98, pz, w_mat, col, uv_scale=3.0)
        # Juntas verticales de paneles prefabricados (IMG_5860.png)
        n_seams = max(2, int(span // 1.85))
        for si in range(1, n_seams):
            sx = x0 + si * (span / n_seams)
            _create_box(f"M3_Local_{tid}_Junta_{si:02d}", sx - 0.018, sx + 0.018, gy0 - 0.055, gy0 - 0.03, 3.00, pz - 0.02, mats["concrete_dark"], col)

        # Bandas de acento corporativo
        if ten["style"] == "hinoriente":
            # Empalme exacto con Vecino_Sur de escena_comedor.blend
            _create_box(f"M3_Local_{tid}_Banda_Sup", x0, x1, gy0 - 0.07, gy0 + 0.48, pz, pz + 0.17, a_mat, col)
            _create_box(f"M3_Local_{tid}_Banda_Bot", x0, x1, gy0 - 0.07, gy0 + 0.05, 2.98, 3.14, a_mat, col)
        elif ten["style"] == "rutaca":
            _create_box(f"M3_Local_{tid}_Banda_Sup", x0, x1, gy0 - 0.07, gy0 + 0.48, pz, pz + 0.16, a_mat, col)
            _create_box(f"M3_Local_{tid}_Banda_Bot", x0, x1, gy0 - 0.07, gy0 + 0.05, 2.98, 3.12, a_mat, col)
        elif ten["style"] == "erca":
            _create_box(f"M3_Local_{tid}_Banda_Teal", x0, x1, gy0 - 0.06, gy0 + 0.06, 2.98, 3.22, a_mat, col)
            _create_box(f"M3_Local_{tid}_Remate_Sup", x0, x1, gy0 - 0.07, gy0 + 0.48, pz, pz + 0.10, mats["alu_silver"], col)
        elif ten["style"] == "cafe":
            _create_box(f"M3_Local_{tid}_Banda_Sup", x0, x1, gy0 - 0.07, gy0 + 0.48, pz, pz + 0.12, a_mat, col)
        else:
            _create_box(f"M3_Local_{tid}_Remate_Sup", x0, x1, gy0 - 0.07, gy0 + 0.48, pz, pz + 0.12, a_mat, col)

        # Pilastras laterales y vitrina retranqueada real con parteluces de aluminio + vidrio + puerta doble
        _create_box(f"M3_Local_{tid}_Pil_O", x0, x0 + 0.35, gy0 - 0.02, gy0 + 0.42, Z_PARKING_TOP, 2.72, w_mat, col, uv_scale=2.0)
        _create_box(f"M3_Local_{tid}_Pil_E", x1 - 0.35, x1, gy0 - 0.02, gy0 + 0.42, Z_PARKING_TOP, 2.72, w_mat, col, uv_scale=2.0)
        vx0, vx1 = x0 + 0.40, x1 - 0.40
        back_mat = mats["interior_warm_glow"] if ten["style"] == "cafe" else mats["storefront_dark"]
        _create_box(f"M3_Local_{tid}_Fondo_Int", vx0, vx1, gy0 + 0.30, gy0 + 0.42, 0.28, 2.70, back_mat, col)
        _create_box(f"M3_Local_{tid}_Vidrio", vx0 + 0.005, vx1 - 0.005, gy0 + 0.12, gy0 + 0.16, 0.342, 2.638, mats["glass_storefront"], col)

        frame_mat = mats["alu_black"] if ten["style"] in ("erca", "rutaca", "hinoriente") else mats["alu_silver"]
        _create_box(f"M3_Local_{tid}_Marco_Bot", vx0, vx1, gy0 + 0.09, gy0 + 0.19, 0.28, 0.34, frame_mat, col)
        _create_box(f"M3_Local_{tid}_Marco_Top", vx0, vx1, gy0 + 0.09, gy0 + 0.19, 2.64, 2.72, frame_mat, col)
        n_muls = max(3, int((vx1 - vx0) // 2.1))
        for mi in range(n_muls + 1):
            mx = vx0 + mi * ((vx1 - vx0) / n_muls)
            _create_box(f"M3_Local_{tid}_Mul_{mi:02d}", mx - 0.03, mx + 0.03, gy0 + 0.09, gy0 + 0.19, 0.28, 2.72, frame_mat, col)
        # Puerta doble central
        _create_box(f"M3_Local_{tid}_Puerta_Marco", cx - 0.90, cx + 0.90, gy0 + 0.08, gy0 + 0.20, 2.12, 2.19, frame_mat, col)
        _create_box(f"M3_Local_{tid}_Puerta_L", cx - 0.88, cx - 0.82, gy0 + 0.08, gy0 + 0.20, 0.0, 2.18, frame_mat, col)
        _create_box(f"M3_Local_{tid}_Puerta_R", cx + 0.82, cx + 0.88, gy0 + 0.08, gy0 + 0.20, 0.0, 2.18, frame_mat, col)
        _create_box(f"M3_Local_{tid}_Puerta_Div", cx - 0.025, cx + 0.025, gy0 + 0.08, gy0 + 0.20, 0.0, 2.18, frame_mat, col)

        # Rejas verticales de seguridad (locales de oficinas / estándar)
        if ten["has_grilles"]:
            n_bars = min(22, max(6, int((vx1 - vx0) / 0.55)))
            for bi in range(1, n_bars):
                bx = vx0 + bi * ((vx1 - vx0) / n_bars)
                _create_box(f"M3_Local_{tid}_Reja_{bi:02d}", bx - 0.012, bx + 0.012, gy0 + 0.04, gy0 + 0.065, 0.34, 2.64, mats["metal_black"], col)

        # Letrero comercial frontal con imagen PNG 512x128
        sign_fn = ten.get("sign_file")
        if sign_fn:
            s_mat = mats.get(f"sign_{sign_fn}")
            if s_mat is not None:
                sw = min(span - 2.2, 6.2)
                sh = sw * 0.25
                cz = 3.04 + 0.5 * (pz - 3.04)
                _create_box(f"M3_Local_{tid}_Letrero_Caja", cx - sw * 0.5 - 0.06, cx + sw * 0.5 + 0.06, gy0 - 0.12, gy0 - 0.04, cz - sh * 0.5 - 0.05, cz + sh * 0.5 + 0.05, mats["concrete_dark"], col)
                _create_sign_panel(f"M3_Local_{tid}_Letrero", cx, gy0 - 0.126, cz, sw, sh, s_mat, col, facing="-Y")

        # Condensadores HVAC reales en azotea (Poly Haven 1K, 1-2 unidades)
        tpl_ac = tpls.get("ac_unit") if tpls else None
        if tpl_ac is not None:
            ac_w = max(0.2, float(tpl_ac[2].x - tpl_ac[1].x))
            sc_ac = 1.05 / ac_w
            _spawn_instance(f"M3_Local_{tid}_HVAC_01", tpl_ac, col, pos=(cx - 0.65, gy1 - 4.75, 3.95), rot_deg=(0.0, 0.0, 0.0), scale=sc_ac)
            if span >= 12.0:
                _spawn_instance(f"M3_Local_{tid}_HVAC_02", tpl_ac, col, pos=(cx + 1.95, gy1 - 5.55, 3.95), rot_deg=(0.0, 0.0, 90.0), scale=sc_ac)
        else:
            _create_box(f"M3_Local_{tid}_HVAC_01", cx - 1.2, cx - 0.1, gy1 - 5.2, gy1 - 4.3, 3.95, 4.72, mats["alu_silver"], col)
            if span >= 12.0:
                _create_box(f"M3_Local_{tid}_HVAC_02", cx + 1.4, cx + 2.5, gy1 - 6.0, gy1 - 5.1, 3.95, 4.65, mats["concrete_light"], col)


def _build_foodkart_plaza(
    contract: dict[str, Any],
    col: Any,
    mats: dict[str, Any],
) -> None:
    """Reemplaza `edificio_patio_se` por la plaza abierta real de contenedores Food Kart Barcelona."""
    px0, px1, py0, py1 = (float(v) for v in contract["edificios_contexto_existentes_m"]["edificio_patio_se"]["bbox_m3"])

    # Losa base exterior + tapete interior de césped silvestre (igual a fotos Google Maps Food Kart)
    _create_box("M3_FoodKart_Piso_Concreto", px0, px1, py0, py1, Z_FOODKART_BOT, Z_FOODKART_TOP, mats["concrete_light"], col, uv_scale=3.5)
    _create_box("M3_FoodKart_Patio_Cesped", -126.5, -107.5, -26.5, -8.0, -0.15, -0.095, mats["wild_meadow"], col, uv_scale=4.0)

    # 10 contenedores marítimos corrugados multicolor con compuerta abatible hacia el patio
    for sp in compute_foodkart_container_specs():
        cname = sp["name"]
        x0, x1, y0, y1, h = sp["x0"], sp["x1"], sp["y0"], sp["y1"], sp["h"]
        cmat = mats.get(sp["mat"], mats["stucco_light"])
        z0 = Z_FOODKART_TOP
        z1 = z0 + h
        _create_box(f"M3_{cname}", x0, x1, y0, y1, z0, z1, cmat, col, uv_scale=2.2)
        _create_box(f"M3_{cname}_Marco_Techo", x0 - 0.04, x1 + 0.04, y0 - 0.04, y1 + 0.04, z1, z1 + 0.08, mats["metal_black"], col)
        for p_idx, (px_c, py_c) in enumerate(((x0, y0), (x1, y0), (x0, y1), (x1, y1)), start=1):
            _create_box(f"M3_{cname}_Esquina_{p_idx}", px_c - 0.055, px_c + 0.055, py_c - 0.055, py_c + 0.055, z0, z1 + 0.06, mats["metal_black"], col)

        of = sp["open_face"]
        if of == "+X":
            _create_box(f"M3_{cname}_Ventana", x1 - 0.02, x1 + 0.04, y0 + 0.8, y1 - 0.8, z0 + 0.95, z0 + 2.15, mats["storefront_dark"], col)
            _create_box(f"M3_{cname}_Barra", x1 + 0.02, x1 + 0.34, y0 + 0.7, y1 - 0.7, z0 + 0.90, z0 + 0.98, mats["concrete_light"], col)
            _create_box(f"M3_{cname}_Compuerta", x1 + 0.02, x1 + 0.95, y0 + 0.8, y1 - 0.8, z0 + 2.14, z0 + 2.22, cmat, col)
        elif of == "-X":
            _create_box(f"M3_{cname}_Ventana", x0 - 0.04, x0 + 0.02, y0 + 0.8, y1 - 0.8, z0 + 0.95, z0 + 2.15, mats["storefront_dark"], col)
            _create_box(f"M3_{cname}_Barra", x0 - 0.34, x0 - 0.02, y0 + 0.7, y1 - 0.7, z0 + 0.90, z0 + 0.98, mats["concrete_light"], col)
            _create_box(f"M3_{cname}_Compuerta", x0 - 0.95, x0 - 0.02, y0 + 0.8, y1 - 0.8, z0 + 2.14, z0 + 2.22, cmat, col)
        elif of == "+Y":
            _create_box(f"M3_{cname}_Ventana", x0 + 0.8, x1 - 0.8, y1 - 0.02, y1 + 0.04, z0 + 0.95, z0 + 2.15, mats["storefront_dark"], col)
            _create_box(f"M3_{cname}_Barra", x0 + 0.7, x1 - 0.7, y1 + 0.02, y1 + 0.34, z0 + 0.90, z0 + 0.98, mats["concrete_light"], col)
            _create_box(f"M3_{cname}_Compuerta", x0 + 0.8, x1 - 0.8, y1 + 0.02, y1 + 0.95, z0 + 2.14, z0 + 2.22, cmat, col)
        elif of == "-Y":
            _create_box(f"M3_{cname}_Ventana", x0 + 0.8, x1 - 0.8, y0 - 0.04, y0 + 0.02, z0 + 0.95, z0 + 2.15, mats["storefront_dark"], col)
            _create_box(f"M3_{cname}_Barra", x0 + 0.7, x1 - 0.7, y0 - 0.34, y0 - 0.02, z0 + 0.90, z0 + 0.98, mats["concrete_light"], col)
            _create_box(f"M3_{cname}_Compuerta", x0 + 0.8, x1 - 0.8, y0 - 0.95, y0 - 0.02, z0 + 2.14, z0 + 2.22, cmat, col)

    # Muro de acento oscuro + letrero Food Kart Barcelona (cara norte-este hacia acceso cancha/estacionamiento)
    _create_box("M3_FoodKart_Muro_Letrero", -104.2, -101.6, -5.6, -2.0, Z_FOODKART_TOP, 3.10, mats["fk_rust"], col, uv_scale=2.0)
    s_fk = mats.get("sign_sign_foodkart.png")
    if s_fk is not None:
        _create_sign_panel("M3_FoodKart_Letrero_Norte", -102.9, -1.94, 2.38, 3.2, 0.80, s_fk, col, facing="+Y")
        _create_sign_panel("M3_FoodKart_Letrero_Oeste", -104.26, -3.8, 2.38, 3.0, 0.75, s_fk, col, facing="-X")
        # Arco de acceso oeste hacia el estacionamiento (visible en qa_m3_06)
        _create_box("M3_FoodKart_Arco_Poste_S", -132.55, -132.33, -19.85, -19.63, Z_FOODKART_TOP, 3.70, mats["metal_black"], col)
        _create_box("M3_FoodKart_Arco_Poste_N", -132.55, -132.33, -14.37, -14.15, Z_FOODKART_TOP, 3.70, mats["metal_black"], col)
        _create_box("M3_FoodKart_Arco_Viga", -132.58, -132.30, -19.90, -14.10, 3.25, 3.75, mats["metal_black"], col)
        _create_sign_panel("M3_FoodKart_Letrero_Acceso", -132.59, -17.0, 3.22, 3.80, 0.95, s_fk, col, facing="-X")

    # 4 mástiles esbeltos de guirnaldas en esquinas del patio central
    for idx, (mx, my) in enumerate(((-127.0, -27.0), (-107.0, -27.0), (-127.0, -7.5), (-107.0, -7.5)), start=1):
        _create_box(f"M3_FoodKart_Mastil_{idx:02d}", mx - 0.06, mx + 0.06, my - 0.06, my + 0.06, Z_FOODKART_TOP, 4.80, mats["metal_black"], col)
        _create_box(f"M3_FoodKart_Foco_{idx:02d}", mx - 0.14, mx + 0.14, my - 0.14, my + 0.14, 4.72, 4.92, mats["lamp_led"], col)

    # Murete/jardinera bajo negro mate junto a la valla negra (ref. IMG_5862.png)
    _create_box("M3_Estacionamiento_Jardinera_Negra", -101.0, -98.2, -1.2, 7.5, Z_PARKING_TOP, 0.95, mats["metal_black"], col)
    _create_box("M3_Estacionamiento_Jardinera_Grama", -100.75, -98.45, -0.95, 7.25, 0.80, 0.92, mats["wild_meadow"], col)


def _build_wild_meadow_zone(
    contract: dict[str, Any],
    col: Any,
    mats: dict[str, Any],
) -> None:
    """
    Reemplaza 100% la pista de karting por una pradera continua de fina grama silvestre
    alrededor de la parcela deportiva 80x40 m y Plaza Oeste, sin solapamientos ni Z-fighting.
    """
    ext = compute_extended_highway_polylines(contract)
    n_pts = ext["calzada_norte"]["pts"]
    db = contract["area_deportiva_pose_local"]["bbox_local_m3"]
    dx0, dx1, dy0, dy1 = float(db["x_min"]), float(db["x_max"]), float(db["y_min"]), float(db["y_max"])

    def _cn_edge_y(x_q: float) -> float:
        for i in range(len(n_pts) - 1):
            a, b = n_pts[i], n_pts[i + 1]
            if (a[0] <= x_q <= b[0]) or (b[0] <= x_q <= a[0]):
                dx = b[0] - a[0]
                t = 0.0 if abs(dx) < 1e-9 else (x_q - a[0]) / dx
                return a[1] + t * (b[1] - a[1]) + 4.75
        return -60.0

    # 1. Franja Norte (detrás de la cancha hasta cerca aeroportuaria Y=46.5)
    _create_box("M3_Grama_Silvestre_Norte", dx0, dx1, dy1, 46.5, Z_MEADOW_BOT, Z_MEADOW_TOP, mats["wild_meadow"], col, uv_scale=8.0)

    # 2. Franja Sur (borde norte Av. Aeropuerto hasta Y=-20.0 de la cancha)
    south_edge_pts = [(float(x), _cn_edge_y(float(x))) for x in range(-97, -13, 6)]
    if south_edge_pts[-1][0] < dx1:
        south_edge_pts.append((dx1, _cn_edge_y(dx1)))
    south_poly = south_edge_pts + [(dx1, dy0), (-97.5, dy0)]
    _create_extruded_poly("M3_Grama_Silvestre_Sur", south_poly, Z_MEADOW_BOT, Z_MEADOW_TOP, mats["wild_meadow"], col, uv_scale=8.0)

    # 3. Gran Pradera Este (toda la antigua pista/óvalo de karting hasta el cruce vial NE)
    east_edge_pts: list[tuple[float, float]] = []
    for x in range(-14, 305, 8):
        ey = _cn_edge_y(float(x))
        if ey >= 45.6:
            break
        east_edge_pts.append((float(x), ey))
    if len(east_edge_pts) >= 2:
        x_end = east_edge_pts[-1][0]
        east_poly = east_edge_pts + [(x_end, 46.5), (dx1, 46.5)]
        _create_extruded_poly("M3_Grama_Silvestre_Este", east_poly, Z_MEADOW_BOT, Z_MEADOW_TOP, mats["wild_meadow"], col, uv_scale=8.0)

    # 4. Pequeña franja verde Oeste entre valla/estacionamiento y borde sur de Plaza Oeste
    _create_box("M3_Grama_Silvestre_Oeste", -97.5, dx0, dy1, 46.5, Z_MEADOW_BOT, Z_MEADOW_TOP, mats["wild_meadow"], col, uv_scale=8.0)


def _build_surrounding_airport_context(
    col: Any,
    mats: dict[str, Any],
    tpls: dict[str, Any] | None = None,
) -> None:
    """
    Construye el contexto arquitectónico real alrededor de M3 para enriquecer el
    campo de ambiente (hangares lado aire, Plaza Contemplativa JAA, galpones y patio MAERSK).
    """
    # 1. Plataforma y 4 Hangares Norte (Aeronáutica Prespuntar S:A / HANAGARES_1), despejando curva oeste
    _create_box("M3_Ctx_Plataforma_Hangares", -262.0, 45.0, 46.5, 185.0, -0.26, -0.16, mats["concrete_parking"], col, uv_scale=10.0)
    _create_box("M3_Ctx_Plataforma_Hangares_Oeste", -330.0, -262.0, 80.0, 185.0, -0.26, -0.16, mats["concrete_parking"], col, uv_scale=10.0)
    hangars = [
        ("01", -315.0, -268.0, 82.0, 175.0, 10.5),
        ("02", -235.0, -178.0, 56.0, 165.0, 10.8),
        ("03", -158.0, -95.0, 56.0, 165.0, 10.8),
        ("04", -80.0, 12.0, 56.0, 165.0, 10.2),
    ]
    for hid, hx0, hx1, hy0, hy1, hh in hangars:
        # Muros laterales beige/crema + interior oscuro + cubierta metálica corrugada con alero
        _create_box(f"M3_Ctx_Hangar_{hid}_Cuerpo", hx0, hx1, hy0 + 4.0, hy1, -0.16, hh - 1.5, mats["stucco_warm"], col, uv_scale=8.0)
        _create_box(f"M3_Ctx_Hangar_{hid}_Bahia_Oscura", hx0 + 2.5, hx1 - 2.5, hy0 + 3.2, hy0 + 4.2, -0.16, hh - 2.2, mats["hangar_door_dark"], col, uv_scale=4.0)
        _create_box(f"M3_Ctx_Hangar_{hid}_Techo_O", hx0 - 1.2, 0.5 * (hx0 + hx1), hy0 - 1.0, hy1 + 1.0, hh - 1.5, hh + 0.4, mats["white_roof"], col, uv_scale=6.0)
        _create_box(f"M3_Ctx_Hangar_{hid}_Techo_E", 0.5 * (hx0 + hx1), hx1 + 1.2, hy0 - 1.0, hy1 + 1.0, hh - 1.5, hh + 0.4, mats["white_roof"], col, uv_scale=6.0)
        _create_box(f"M3_Ctx_Hangar_{hid}_Cumbrera", 0.5 * (hx0 + hx1) - 1.2, 0.5 * (hx0 + hx1) + 1.2, hy0 - 1.2, hy1 + 1.2, hh + 0.35, hh + 1.35, mats["metal_galv"], col)
        n_col = 5
        for ci in range(n_col):
            cx = hx0 + 1.5 + ci * ((hx1 - hx0 - 3.0) / (n_col - 1))
            _create_box(f"M3_Ctx_Hangar_{hid}_Col_{ci + 1}", cx - 0.25, cx + 0.25, hy0 + 0.1, hy0 + 0.6, -0.16, hh - 1.5, mats["white_paint"], col)

    # 2. Plaza Contemplativa JAA ahora se construye con brocal exacto dentro de _build_av_aeropuerto()

    # 3. Galpones y edificios contextuales cruzando Av. Aeropuerto (Drapcom, FAHD, Cendy, PDVSA Gas, BIMBO, Orfa)
    warehouses = [
        ("Drapcom", -165.0, -108.0, -162.0, -120.0, 7.2, "stucco_light", "white_roof"),
        ("Orfa_SO", -345.0, -285.0, -42.0, -8.0, 8.2, "stucco_warm", "white_roof"),
        ("Hotel_Ctx_SO", -265.0, -230.0, -172.0, -125.0, 9.5, "stucco_light", "concrete_dark"),
        ("FAHD_SE", -28.0, 32.0, -198.0, -148.0, 7.8, "stucco_white", "terracotta_canopy"),
        ("Cendy_SE", 48.0, 128.0, -212.0, -168.0, 8.0, "stucco_warm", "white_roof"),
        ("Inversiones4am_E", 160.0, 225.0, -108.0, -56.0, 7.6, "stucco_light", "white_roof"),
        ("PDVSA_Gas_NE", 268.0, 342.0, -55.0, -4.0, 9.2, "stucco_white", "navy_services"),
        ("BIMBO_NE", 365.0, 442.0, -28.0, 28.0, 8.6, "stucco_light", "white_roof"),
    ]
    for wname, x0, x1, y0, y1, wh, wmat_k, rmat_k in warehouses:
        _create_box(f"M3_Ctx_Galpon_{wname}", x0, x1, y0, y1, Z_TERRAIN_TOP, wh, mats[wmat_k], col, uv_scale=6.0)
        _create_box(f"M3_Ctx_Galpon_{wname}_Zocalo", x0 - 0.08, x1 + 0.08, y0 - 0.08, y1 + 0.08, Z_TERRAIN_TOP, 0.85, mats["concrete_dark"], col, uv_scale=4.0)
        _create_box(f"M3_Ctx_Galpon_{wname}_Techo", x0 - 0.5, x1 + 0.5, y0 - 0.5, y1 + 0.5, wh, wh + 0.55, mats[rmat_k], col, uv_scale=6.0)
        _create_box(f"M3_Ctx_Galpon_{wname}_Pretil", x0 - 0.58, x1 + 0.58, y0 - 0.58, y1 + 0.58, wh + 0.55, wh + 0.90, mats["concrete_dark"], col, uv_scale=4.0)
        # Ventanales altos (clerestorio) y portones de carga en la fachada que mira hacia M3/vía
        cx_w = 0.5 * (x0 + x1)
        span_x = x1 - x0
        _create_box(f"M3_Ctx_Galpon_{wname}_Banda_N", x0 + 3.0, x1 - 3.0, y1 - 0.05, y1 + 0.08, wh - 2.2, wh - 1.25, mats["storefront_dark"], col)
        _create_box(f"M3_Ctx_Galpon_{wname}_Banda_O", x0 - 0.08, x0 + 0.05, y0 + 3.0, y1 - 3.0, wh - 2.2, wh - 1.25, mats["storefront_dark"], col)
        for di, dx in enumerate((-span_x * 0.25, 0.0, span_x * 0.25), start=1):
            _create_box(f"M3_Ctx_Galpon_{wname}_Porton_{di}", cx_w + dx - 2.2, cx_w + dx + 2.2, y1 - 0.05, y1 + 0.09, 0.0, 3.8, mats["metal_galv"], col)

    # 4. Patio logístico sur de contenedores MAERSK (visible en IMG_5868/5869)
    _create_box("M3_Ctx_Patio_Maersk_Piso", -122.0, -42.0, -146.0, -96.0, Z_TERRAIN_TOP, -0.14, mats["concrete_parking"], col, uv_scale=6.0)
    maersk_specs = [
        (-112.0, -99.8, -110.0, -107.4, 2.6, "fk_coral"),
        (-96.0, -83.8, -110.0, -107.4, 2.6, "fk_sky"),
        (-78.0, -65.8, -110.0, -107.4, 5.2, "stucco_white"),
        (-112.0, -99.8, -124.0, -121.4, 2.6, "fk_charcoal"),
        (-92.0, -79.8, -124.0, -121.4, 5.2, "fk_coral"),
        (-72.0, -59.8, -124.0, -121.4, 2.6, "fk_sky"),
    ]
    cont_vars = (tpls.get("cargo_container_variants") or {}) if tpls else {}
    for ci, (x0, x1, y0, y1, ch, mk) in enumerate(maersk_specs, start=1):
        tpl_cont = cont_vars.get(mk)
        if tpl_cont is not None:
            cx_c = 0.5 * (x0 + x1)
            cy_c = 0.5 * (y0 + y1)
            cont_h = max(0.5, float(tpl_cont[2].z - tpl_cont[1].z))
            rot_c = 90.0 if (ci % 2 == 1) else -90.0
            _spawn_instance(f"M3_Ctx_Maersk_Cont_{ci:02d}", tpl_cont, col, pos=(cx_c, cy_c, -0.14), rot_deg=(0.0, 0.0, rot_c), scale=1.0)
            if ch >= 5.0:
                _spawn_instance(f"M3_Ctx_Maersk_Cont_{ci:02d}_Sup", tpl_cont, col, pos=(cx_c, cy_c, -0.14 + cont_h), rot_deg=(0.0, 0.0, -rot_c), scale=1.0)
        else:
            _create_box(f"M3_Ctx_Maersk_Cont_{ci:02d}", x0, x1, y0, y1, -0.14, -0.14 + ch, mats[mk], col, uv_scale=2.5)


def _build_macro_terrain_and_roads(
    contract: dict[str, Any],
    col: Any,
    mats: dict[str, Any],
    tpls: dict[str, Any] | None = None,
) -> None:
    # Terreno circular de pradera sabanera extendido al horizonte (radio 3.2 km, sin esquinas ni tiling)
    _create_extruded_poly(
        "M3_Terreno_Contexto_Extendido",
        _disk_poly_2d(0.0, 0.0, 3200.0, 64),
        -0.80,
        Z_TERRAIN_TOP,
        mats["horizon_meadow"],
        col,
        uv_scale=20.0,
    )

    # Ortofoto calibrada conservada bajo la cota del terreno para auditoría/georreferenciación
    cov = contract["fuente_satelital"]["cobertura_local_m3_m"]
    _create_box(
        "M3_Terreno_Ortofoto_Calibrada",
        cov["x_min"],
        cov["x_max"],
        cov["y_min"],
        cov["y_max"],
        Z_TERRAIN_BOT,
        Z_ORTHO_TOP,
        mats["ortho_terrain"],
        col,
    )

    # Red vial real extendida (> 1.1 km) — Av. Aeropuerto, doble calzada SE/NE, ramales y Plaza JAA
    _build_av_aeropuerto(contract, col, mats, tpls=tpls)

    # Sendero peatonal Comedor -> franja sur de Bahía NE -> Portón Peatonal -> Portal Principal 80x40 m
    com_acc = contract["comedor_pose_local"]["acceso_principal_m3"]
    dep_portal = contract["area_deportiva_pose_local"]["portal_principal_m3"]
    porton_x = contract["edificios_contexto_existentes_m"]["valla_postes_negros"]["porton_peatonal"]["x_m"]
    walk_pts = [
        (com_acc[0], com_acc[1] - 2.2),
        (com_acc[0], 10.2),
        (porton_x - 1.4, 10.2),
        (porton_x - 1.4, 12.6),
        (porton_x + 1.75, 12.6),
        (porton_x + 1.75, dep_portal[1]),
        (dep_portal[0], dep_portal[1]),
    ]
    _create_extruded_ribbon("M3_Sendero_Peatonal_Conexion", walk_pts, 1.35, Z_PARKING_TOP, Z_PLAZA_TOP - 0.002, mats["walkway_paver"], col)

    # Valla negra perimetral con hueco de portón peatonal y cerca aeroportuaria norte
    porton_y0, porton_y1 = contract["edificios_contexto_existentes_m"]["valla_postes_negros"]["porton_peatonal"]["y_range_m"]
    _add_fence_run("M3_Valla_Negra_Sur", (porton_x, -38.0), (porton_x, porton_y0), 2.15, 4.0, Z_PARKING_TOP, mats["metal_black"], col)
    _add_fence_run("M3_Valla_Negra_Norte", (porton_x, porton_y1), (porton_x, 45.0), 2.15, 4.0, Z_PARKING_TOP, mats["metal_black"], col)
    _add_fence_run("M3_Cerca_Aeropuerto_Norte", (-206.0, 46.5), (200.0, 46.5), 2.60, 6.0, Z_TERRAIN_TOP, mats["metal_galv"], col)

    # Galería comercial con 7 locales reales + Food Kart + Contexto aeroportuario ampliado
    _build_galeria_comercial(contract, col, mats, tpls=tpls)
    _build_foodkart_plaza(contract, col, mats)
    _build_surrounding_airport_context(col, mats, tpls=tpls)

    # Cobertizo blanco norte (pabellón de servicios rodeado de grama silvestre)
    sx0, sx1, sy0, sy1 = contract["edificios_contexto_existentes_m"]["cobertizo_blanco_norte"]["bbox_m3"]
    _create_box("M3_Cobertizo_Blanco_Norte", sx0, sx1, sy0, sy1, 2.82, 3.22, mats["white_roof"], col, uv_scale=4.0)
    _create_box("M3_Cobertizo_Fascia", sx0, sx1, sy0, sy1, 2.68, 2.82, mats["concrete_dark"], col, uv_scale=3.0)
    _create_box("M3_Cobertizo_Receso", sx0 + 0.35, sx1 - 0.35, sy0 + 0.70, sy1 - 0.10, Z_MEADOW_TOP, 2.68, mats["concrete_dark"], col, uv_scale=4.0)
    n_cols = 7
    for ci in range(n_cols):
        cx = sx0 + 0.40 + ci * ((sx1 - sx0 - 0.80) / (n_cols - 1))
        _create_box(f"M3_Cobertizo_Col_{ci + 1:02d}", cx - 0.10, cx + 0.10, sy0 + 0.10, sy0 + 0.30, Z_MEADOW_TOP, 2.72, mats["metal_galv"], col)


def _build_parking_and_track(
    contract: dict[str, Any],
    col: Any,
    mats: dict[str, Any],
    tpls: dict[str, Any] | None = None,
) -> None:
    """Construye el estacionamiento, Plaza Oeste y la pradera de fina grama silvestre (sin kartódromo)."""
    _ = tpls
    est = contract["estacionamiento_bbox_m"]
    _create_extruded_poly("M3_Estacionamiento_Losa", est["poligono_m"], Z_PARKING_BOT, Z_PARKING_TOP, mats["concrete_parking"], col, uv_scale=4.5)

    stalls = compute_parking_stalls(est)
    for idx, (x0, x1, y0, y1) in enumerate(stalls["lines"], start=1):
        _create_box(f"M3_Est_Linea_{idx:03d}", x0, x1, y0, y1, Z_PARKING_TOP, Z_PARKING_TOP + 0.004, mats["white_paint"], col)
    for idx, (x0, x1, y0, y1) in enumerate(stalls["wheel_stops"], start=1):
        _create_box(f"M3_Est_Tope_{idx:03d}", x0, x1, y0, y1, Z_PARKING_TOP, -0.01, mats["yellow_paint"], col)

    # Plaza de transición Oeste limpia frente al portal (el norte y sur pasan a grama silvestre)
    db = contract["area_deportiva_pose_local"]["bbox_local_m3"]
    _create_box(
        "M3_Plaza_Transicion_Oeste",
        -97.5,
        float(db["x_min"]),
        float(db["y_min"]),
        float(db["y_max"]),
        Z_PLAZA_BOT,
        Z_PLAZA_TOP,
        mats["concrete_light"],
        col,
        uv_scale=3.5,
    )

    # Pradera de fina grama silvestre que reemplaza 100% la pista de karting
    _build_wild_meadow_zone(contract, col, mats)


def append_module_blend(
    blend_path: Path,
    source_cols: Sequence[str],
    dest_col: Any,
    anchor_name: str,
    pose: dict[str, float],
    exclude_patterns: Sequence[str],
    placeholder_dims: tuple[float, float, float],
    skip_append: bool,
    strict: bool,
) -> int:
    """
    Realiza `append` no destructivo de un módulo `.blend`, manteniendo ocultas e
    intactas las colecciones de plantillas (`_Tpl_*`, `Comedor_Tpl_*`) referenciadas
    por Collection Instances.
    """
    import bpy  # type: ignore

    anchor = bpy.data.objects.new(anchor_name, None)
    anchor.empty_display_type = "ARROWS"
    anchor.empty_display_size = 3.0
    anchor.location = (float(pose["x"]), float(pose["y"]), float(pose["z"]))
    anchor.rotation_euler = (0.0, 0.0, math.radians(float(pose["rot_z_deg"])))
    dest_col.objects.link(anchor)

    if skip_append or not blend_path.is_file():
        if strict and not blend_path.is_file():
            raise FileNotFoundError(f"Falta archivo fuente obligatorio para append: {blend_path}")
        lx, ly, lz = placeholder_dims
        ph = _create_box(f"{anchor_name}_Referencia", 0.0, lx, 0.0, ly, 0.0, lz, _make_pbr_mat(f"{anchor_name}_Mat", (0.2, 0.7, 0.4, 0.35)), dest_col)
        ph.display_type = "WIRE"
        ph.parent = anchor
        return 0

    with bpy.data.libraries.load(str(blend_path), link=False) as (data_from, data_to):
        avail = set(data_from.collections)
        chosen = [c for c in source_cols if c in avail]
        data_to.collections = chosen

    kept: list[Any] = []
    seen_ids: set[int] = set()
    to_remove: list[Any] = []
    src_cols_loaded = [c for c in data_to.collections if c is not None]

    for scol in src_cols_loaded:
        for obj in list(scol.all_objects):
            oid = obj.as_pointer()
            if oid in seen_ids:
                continue
            seen_ids.add(oid)
            if obj.type in {"CAMERA", "LIGHT"} or matches_exclude_pattern(obj.name, exclude_patterns):
                to_remove.append(obj)
                continue
            kept.append(obj)

    for obj in kept:
        if obj.name not in dest_col.objects:
            dest_col.objects.link(obj)
        for c in list(obj.users_collection):
            if c != dest_col and c in src_cols_loaded:
                c.objects.unlink(obj)

    kept_set = set(kept)
    for obj in kept:
        if obj.parent is None or obj.parent not in kept_set:
            obj.parent = anchor

    for obj in to_remove:
        if obj.users > 0:
            for c in list(obj.users_collection):
                c.objects.unlink(obj)
        if obj.name in bpy.data.objects:
            bpy.data.objects.remove(obj, do_unlink=True)

    # Desenlazar y remover solo colecciones contenedoras temporales vacías; nunca tocar `_Tpl_*`
    for scol in src_cols_loaded:
        if scol.name.startswith(("_Tpl_", "Comedor_Tpl_", "_Comedor_Tpl_")):
            continue
        if len(scol.objects) == 0 and len(scol.children) == 0 and scol.users == 0:
            bpy.data.collections.remove(scol)

    return len(kept)


def _verify_built_scene(contract: dict[str, Any]) -> None:
    """Auditoría geométrica/estructural previa al empaquetado (sin render Cycles CPU)."""
    import bpy  # type: ignore

    scene_cols = {c.name for c in bpy.context.scene.collection.children}
    expected_cols = set(ALLOWED_COLLECTIONS)
    if scene_cols != expected_cols:
        raise RuntimeError(f"Colecciones inesperadas en escena: {sorted(scene_cols)} != {sorted(expected_cols)}")

    cam_specs = compute_qa_camera_specs(contract)
    missing_cams = [s["name"] for s in cam_specs if s["name"] not in bpy.data.objects]
    if missing_cams:
        raise RuntimeError(f"Faltan cámaras QA obligatorias: {missing_cams}")

    for anchor_name, pose in (
        ("M3_Anchor_Area_Deportiva", contract["area_deportiva_pose_local"]),
        ("M3_Anchor_Comedor", contract["comedor_pose_local"]),
    ):
        obj = bpy.data.objects.get(anchor_name)
        if obj is None:
            raise RuntimeError(f"Falta anchor obligatorio: {anchor_name}")
        err = math.hypot(obj.location.x - float(pose["x"]), obj.location.y - float(pose["y"]))
        if err > 0.01:
            raise RuntimeError(f"Anchor '{anchor_name}' desfasado {err:.4f} m respecto al JSON.")

    ortho_name = Path(contract["fuente_satelital"]["ortofoto_m3_calibrada"]).name
    ortho_ok = False
    legacy_missing: list[str] = []
    for img in bpy.data.images:
        if img.source != "FILE":
            continue
        fp = Path(bpy.path.abspath(img.filepath)) if img.filepath else None
        exists = img.packed_file is not None or (fp is not None and fp.is_file())
        if img.name == ortho_name or (fp is not None and fp.name == ortho_name):
            ortho_ok = exists
        elif not exists and img.users > 0:
            legacy_missing.append(f"{img.name} -> {fp}")

    if not ortho_ok:
        raise RuntimeError(f"Falta la textura principal de ortofoto M3: {ortho_name}")
    if legacy_missing:
        print(f"[AVISO] Imágenes legacy sin empaquetar omitidas ({len(legacy_missing)}): {legacy_missing[:5]}", file=sys.stderr)

    print(
        f"[OK] Auditoría pre-guardado: {len(scene_cols)} colecciones M3_*, "
        f"{len(cam_specs)} cámaras QA, 2 anchors exactos, ortofoto M3 OK "
        f"(legacy sin archivo: {len(legacy_missing)})."
    )


def _setup_lighting_and_cameras(contract: dict[str, Any], col_cam: Any) -> list[dict[str, Any]]:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    scene = bpy.context.scene
    configure_cycles_auto(
        scene,
        samples=64,
        noise_threshold=0.03,
        res_x=1920,
        res_y=1080,
        res_percent=100,
        use_persistent_data=True,
    )
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = 1
    scene.render.simplify_subdivision_render = 1
    scene.cycles.texture_limit = "2048"
    scene.cycles.texture_limit_render = "2048"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 6

    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium Contrast"
    scene.view_settings.exposure = -0.45

    world = bpy.data.worlds.get("M3_World_Nishita") or bpy.data.worlds.new("M3_World_Nishita")
    scene.world = world
    world.use_nodes = True
    wn = world.node_tree
    wn.nodes.clear()
    sky = wn.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_disc = True
    sky.sun_elevation = math.radians(34.0)
    sky.sun_rotation = math.radians(125.0)
    sky.sun_intensity = 0.82
    sky.air_density = 1.25
    sky.dust_density = 0.75
    sky.ozone_density = 2.2
    bg = wn.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.14
    out = wn.nodes.new("ShaderNodeOutputWorld")
    wn.links.new(sky.outputs["Color"], bg.inputs["Color"])
    wn.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Luces AREA de relleno suave bajo cubiertas deportivas (transformadas por anchor (-94,-20,0))
    for lname, lx, ly, lz, energy, sx, sy, col_rgb in (
        ("M3_Fill_Cancha_W", -62.0, -5.0, 5.4, 340.0, 8.0, 6.0, (0.95, 0.97, 1.0)),
        ("M3_Fill_Cancha_E", -49.0, -5.0, 5.4, 340.0, 8.0, 6.0, (0.95, 0.97, 1.0)),
        ("M3_Fill_Caney", -82.5, 10.0, 2.85, 150.0, 4.5, 3.5, (1.0, 0.93, 0.82)),
        ("M3_Fill_Gradas_N1", -62.7, 9.8, 3.85, 170.0, 8.0, 3.5, (0.96, 0.98, 1.0)),
        ("M3_Fill_Gradas_N2", -48.4, 9.8, 3.85, 170.0, 8.0, 3.5, (0.96, 0.98, 1.0)),
        ("M3_Fill_Gradas_O", -82.2, -6.0, 3.85, 170.0, 3.5, 9.0, (0.96, 0.98, 1.0)),
    ):
        ld = bpy.data.lights.new(lname, type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        ld.energy = energy
        ld.color = col_rgb
        lo = bpy.data.objects.new(lname, ld)
        lo.location = (lx, ly, lz)
        col_cam.objects.link(lo)

    specs = compute_qa_camera_specs(contract)
    for idx, spec in enumerate(specs):
        cam_data = bpy.data.cameras.new(spec["name"])
        cam_data.type = spec["type"]
        if spec["type"] == "ORTHO":
            cam_data.ortho_scale = spec["ortho_scale"]
        else:
            cam_data.lens = spec["lens"]
        cam_data.clip_start = 0.2
        cam_data.clip_end = 4200.0
        cam_obj = bpy.data.objects.new(spec["name"], cam_data)
        loc = Vector(spec["loc"])
        target = Vector(spec["target"])
        cam_obj.location = loc
        cam_obj.rotation_euler = (target - loc).to_track_quat("-Z", "Y").to_euler()
        col_cam.objects.link(cam_obj)
        if idx == 0:
            scene.camera = cam_obj
    return specs


def build_scene(
    args: argparse.Namespace,
    *,
    build_sig: str = "",
    local_tmp_save: Path | None = None,
) -> Path:
    import bpy  # type: ignore

    ver = check_blender_36()
    print(f"[OK] Blender verificado: {ver[0]}.{ver[1]}.{ver[2]} LTS", flush=True)

    _ = load_empalme()
    paths = module_paths("M3", ensure_dirs=True)
    contract = load_spatial_contract(paths["analisis_json"])

    cols = _clear_scene_and_setup_collections()
    _log_mem("inicio")
    ortho_path = PROJECT_ROOT / contract["fuente_satelital"]["ortofoto_m3_calibrada"]

    # Materiales PBR reales optimizados para T4 (sRGB en Diffuse, Non-Color en Rough/Normal; sin AO redundante).
    # Protagonistas 2K: asphalt_02, concrete_floor_worn_001, concrete_pavers.
    # Secundarias/contexto 1K: aerial_grass_rock, painted_plaster_wall, corrugated_iron.
    def _fk_mat(mname: str, tint: tuple[float, float, float], val: float = 0.74, sat: float = 0.82):
        return _make_texset_pbr_mat(
            mname,
            "corrugated_iron",
            uv_scale=(0.85, 0.85, 0.85),
            tint=tint,
            tint_fac=0.86,
            val_mult=val,
            sat_mult=sat,
            normal_strength=1.45,
            rough_mult=0.75,
            rough_add=0.16,
            specular_val=0.34,
            ao_fac=0.0,
            macro_scale=0.14,
            macro_fac=0.45,
            use_metal_map=False,
            metallic_fallback=0.48,
            prefer_res="1k",
        ) or _make_pbr_mat(mname, (*tint, 1.0), roughness=0.56, metallic=0.48)

    mats: dict[str, Any] = {
        "ortho_terrain": _make_ortho_with_pbr_mat(
            "M3_Ortofoto_Terreno",
            ortho_path,
            ortho_val=0.82,
            ortho_sat=1.12,
            detail_slug="aerial_grass_rock",
            normal_strength=0.45,
            prefer_res="1k",
        ),
        "horizon_meadow": _make_wild_meadow_horizon_mat("M3_Grama_Contexto_Extendido"),
        "asphalt_road": _make_highway_asphalt_mat("M3_Asfalto_Vial_PBR"),
        "asphalt_junction": _make_junction_asphalt_mat("M3_Asfalto_Interseccion_PBR"),
        "road_shoulder": _make_texset_pbr_mat(
            "M3_Hombrillo_Grava",
            "aerial_grass_rock",
            uv_scale=(0.65, 0.65, 0.65),
            tint=(0.82, 0.78, 0.70),
            tint_fac=0.55,
            sat_mult=0.28,
            val_mult=0.34,
            normal_strength=0.95,
            rough_mult=0.12,
            rough_add=0.84,
            specular_val=0.10,
            ao_fac=0.0,
            macro_scale=0.08,
            macro_fac=0.40,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Hombrillo_Grava", (0.045, 0.042, 0.036, 1.0), roughness=0.92),
        "concrete_parking": _make_weathered_parking_concrete_mat("M3_Concreto_Estacionamiento"),
        "concrete_light": _make_texset_pbr_mat(
            "M3_Concreto_Claro",
            "concrete_floor_worn_001",
            uv_scale=(0.38, 0.38, 0.38),
            tint=(1.06, 1.03, 0.98),
            tint_fac=0.45,
            val_mult=1.02,
            normal_strength=0.70,
            ao_fac=0.0,
            macro_scale=0.06,
            macro_fac=0.25,
            prefer_res="2k",
        ) or _make_pbr_mat(
            "M3_Concreto_Claro",
            (0.42, 0.41, 0.38, 1.0),
            roughness=0.80,
            color_b=(0.52, 0.50, 0.47, 1.0),
            noise_scale=0.48,
            bump_strength=0.10,
        ),
        "walkway_paver": _make_texset_pbr_mat(
            "M3_Sendero_Adoquin",
            "concrete_pavers",
            uv_scale=(0.60, 0.60, 0.60),
            tint=(1.05, 0.95, 0.84),
            tint_fac=0.45,
            normal_strength=0.95,
            ao_fac=0.0,
            macro_scale=0.08,
            macro_fac=0.28,
            prefer_res="2k",
        ) or _make_pbr_mat(
            "M3_Sendero_Adoquin",
            (0.44, 0.39, 0.33, 1.0),
            roughness=0.78,
            color_b=(0.54, 0.48, 0.41, 1.0),
            noise_scale=1.15,
            bump_strength=0.16,
        ),
        "concrete_dark": _make_texset_pbr_mat(
            "M3_Concreto_Pretil",
            "concrete_floor_worn_001",
            uv_scale=(0.45, 0.45, 0.45),
            tint=(0.72, 0.74, 0.76),
            tint_fac=0.45,
            val_mult=0.44,
            normal_strength=0.75,
            ao_fac=0.0,
            macro_scale=0.08,
            macro_fac=0.22,
            prefer_res="2k",
        ) or _make_pbr_mat(
            "M3_Concreto_Pretil",
            (0.19, 0.20, 0.21, 1.0),
            roughness=0.82,
            color_b=(0.25, 0.26, 0.27, 1.0),
            noise_scale=0.60,
            bump_strength=0.10,
        ),
        "stucco_light": _make_texset_pbr_mat(
            "M3_Friso_Galeria",
            "painted_plaster_wall",
            uv_scale=(0.32, 0.32, 0.32),
            tint=(0.86, 0.84, 0.80),
            tint_fac=0.50,
            normal_strength=0.65,
            ao_fac=0.0,
            macro_scale=0.08,
            macro_fac=0.22,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Friso_Galeria", (0.54, 0.52, 0.49, 1.0), roughness=0.86),
        "stucco_white": _make_texset_pbr_mat(
            "M3_Friso_Blanco",
            "painted_plaster_wall",
            uv_scale=(0.32, 0.32, 0.32),
            tint=(0.98, 0.98, 0.97),
            tint_fac=0.60,
            val_mult=0.92,
            sat_mult=0.20,
            normal_strength=0.55,
            ao_fac=0.0,
            macro_scale=0.09,
            macro_fac=0.28,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Friso_Blanco", (0.82, 0.82, 0.80, 1.0), roughness=0.82),
        "charcoal_facade": _make_texset_pbr_mat(
            "M3_Friso_Carbon",
            "painted_plaster_wall",
            uv_scale=(0.32, 0.32, 0.32),
            tint=(0.24, 0.26, 0.29),
            tint_fac=0.75,
            val_mult=0.26,
            sat_mult=0.25,
            normal_strength=0.55,
            ao_fac=0.0,
            macro_scale=0.08,
            macro_fac=0.20,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Friso_Carbon", (0.045, 0.048, 0.055, 1.0), roughness=0.78),
        "cream_cafe": _make_texset_pbr_mat(
            "M3_Friso_Crema_Cafe",
            "painted_plaster_wall",
            uv_scale=(0.32, 0.32, 0.32),
            tint=(1.00, 0.88, 0.64),
            tint_fac=0.70,
            val_mult=1.08,
            normal_strength=0.60,
            ao_fac=0.0,
            macro_scale=0.08,
            macro_fac=0.22,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Friso_Crema_Cafe", (0.72, 0.60, 0.38, 1.0), roughness=0.84),
        "navy_services": _make_texset_pbr_mat(
            "M3_Friso_Azul_Servicios",
            "painted_plaster_wall",
            uv_scale=(0.32, 0.32, 0.32),
            tint=(0.14, 0.28, 0.56),
            tint_fac=0.85,
            val_mult=0.52,
            normal_strength=0.60,
            ao_fac=0.0,
            macro_scale=0.08,
            macro_fac=0.20,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Friso_Azul_Servicios", (0.04, 0.11, 0.24, 1.0), roughness=0.76),
        "stucco_warm": _make_texset_pbr_mat(
            "M3_Friso_Hangar_Beige",
            "painted_plaster_wall",
            uv_scale=(0.32, 0.32, 0.32),
            tint=(0.86, 0.74, 0.60),
            tint_fac=0.65,
            val_mult=0.82,
            normal_strength=0.70,
            ao_fac=0.0,
            macro_scale=0.08,
            macro_fac=0.34,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Friso_Hangar_Beige", (0.50, 0.42, 0.33, 1.0), roughness=0.86),
        "terracotta_canopy": _make_texset_pbr_mat(
            "M3_Alero_Terracota",
            "corrugated_steel_009",
            uv_scale=(0.55, 0.55, 0.55),
            tint=(0.48, 0.14, 0.085),
            tint_fac=0.88,
            val_mult=0.68,
            sat_mult=0.95,
            normal_strength=0.95,
            rough_mult=0.65,
            rough_add=0.25,
            ao_fac=0.35,
            macro_scale=0.14,
            macro_fac=0.28,
            use_metal_map=False,
            metallic_fallback=0.14,
            prefer_res="1k",
        ) or _make_pbr_mat(
            "M3_Alero_Terracota",
            (0.26, 0.085, 0.052, 1.0),
            roughness=0.72,
            metallic=0.08,
            color_b=(0.34, 0.115, 0.072, 1.0),
            noise_scale=0.8,
            bump_strength=0.05,
        ),
        "terracotta_dark": _make_texset_pbr_mat(
            "M3_Alero_Terracota_Correa",
            "corrugated_steel_009",
            uv_scale=(0.65, 0.65, 0.65),
            tint=(0.36, 0.08, 0.035),
            tint_fac=0.90,
            val_mult=0.52,
            normal_strength=0.75,
            ao_fac=0.30,
            macro_fac=0.18,
            use_metal_map=False,
            metallic_fallback=0.22,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Alero_Terracota_Correa", (0.24, 0.05, 0.02, 1.0), roughness=0.72, metallic=0.18),
        "teal_erca": _make_pbr_mat("M3_Acento_Teal_Erca", (0.015, 0.145, 0.132, 1.0), roughness=0.52),
        "yellow_rutaca": _make_pbr_mat("M3_Acento_Amarillo_Rutaca", (0.86, 0.46, 0.008, 1.0), roughness=0.45),
        "coffee_brown": _make_pbr_mat("M3_Acento_Cafe", (0.068, 0.028, 0.012, 1.0), roughness=0.62),
        "alu_silver": _make_texset_pbr_mat(
            "M3_Aluminio_Plata",
            "metal_049a",
            uv_scale=(0.9, 0.9, 0.9),
            tint=(0.76, 0.78, 0.82),
            tint_fac=0.60,
            val_mult=0.88,
            normal_strength=0.45,
            rough_mult=0.55,
            rough_add=0.12,
            ao_fac=0.0,
            macro_fac=0.16,
            use_metal_map=True,
            metallic_fallback=0.88,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Aluminio_Plata", (0.58, 0.60, 0.63, 1.0), roughness=0.28, metallic=0.88),
        "alu_black": _make_texset_pbr_mat(
            "M3_Aluminio_Negro",
            "metal_049a",
            uv_scale=(0.9, 0.9, 0.9),
            tint=(0.12, 0.13, 0.15),
            tint_fac=0.90,
            val_mult=0.22,
            sat_mult=0.20,
            normal_strength=0.45,
            rough_mult=0.60,
            rough_add=0.16,
            ao_fac=0.0,
            macro_fac=0.14,
            use_metal_map=True,
            metallic_fallback=0.78,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Aluminio_Negro", (0.035, 0.038, 0.042, 1.0), roughness=0.34, metallic=0.78),
        "glass_storefront": _make_pbr_mat("M3_Vidrio_Vitrina", (0.03, 0.05, 0.075, 1.0), roughness=0.08, metallic=0.45),
        "storefront_dark": _make_pbr_mat("M3_Vitrina_Oscura", (0.032, 0.038, 0.048, 1.0), roughness=0.45, metallic=0.20),
        "interior_warm_glow": _make_pbr_mat(
            "M3_Interior_Cafe_Calido",
            (0.62, 0.42, 0.20, 1.0),
            roughness=0.65,
            emission_color=(1.0, 0.76, 0.42, 1.0),
            emission_strength=0.45,
        ),
        "plaza_water": _make_plaza_water_mat("M3_PlazaJAA_Agua"),
        "fk_charcoal": _fk_mat("M3_FK_Cont_Carbon", (0.12, 0.13, 0.15), val=0.37, sat=0.20),
        "fk_cyan": _fk_mat("M3_FK_Cont_Cian", (0.18, 0.62, 0.78), val=0.78, sat=0.84),
        "fk_mint": _fk_mat("M3_FK_Cont_Menta", (0.28, 0.74, 0.56), val=0.78, sat=0.80),
        "fk_coral": _fk_mat("M3_FK_Cont_Coral", (0.86, 0.34, 0.30), val=0.75, sat=0.86),
        "fk_mustard": _fk_mat("M3_FK_Cont_Mostaza", (0.90, 0.66, 0.14), val=0.79, sat=0.88),
        "fk_sky": _fk_mat("M3_FK_Cont_AzulCielo", (0.30, 0.52, 0.88), val=0.77, sat=0.82),
        "fk_rust": _fk_mat("M3_FK_Muro_Oxido", (0.36, 0.18, 0.10), val=0.34, sat=0.78),
        "hangar_door_dark": _make_texset_pbr_mat(
            "M3_Hangar_Porton_Oscuro",
            "corrugated_iron",
            uv_scale=(0.55, 0.55, 0.55),
            tint=(0.16, 0.17, 0.19),
            tint_fac=0.85,
            val_mult=0.36,
            sat_mult=0.25,
            normal_strength=1.15,
            rough_mult=0.78,
            rough_add=0.14,
            specular_val=0.32,
            ao_fac=0.0,
            use_metal_map=False,
            metallic_fallback=0.58,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Hangar_Porton_Oscuro", (0.04, 0.045, 0.05, 1.0), roughness=0.55, metallic=0.58),
        "white_roof": _make_texset_pbr_mat(
            "M3_Cobertizo_Blanco",
            "corrugated_iron",
            uv_scale=(0.45, 0.45, 0.45),
            tint=(0.95, 0.96, 0.98),
            tint_fac=0.55,
            val_mult=0.86,
            sat_mult=0.25,
            normal_strength=0.85,
            ao_fac=0.0,
            use_metal_map=False,
            metallic_fallback=0.55,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Cobertizo_Blanco", (0.58, 0.59, 0.60, 1.0), roughness=0.60),
        "white_paint": _make_pbr_mat(
            "M3_Pintura_Blanca",
            (0.66, 0.65, 0.61, 1.0),
            roughness=0.74,
            color_b=(0.76, 0.75, 0.71, 1.0),
            noise_scale=1.2,
            bump_strength=0.06,
        ),
        "yellow_paint": _make_pbr_mat(
            "M3_Pintura_Amarilla",
            (0.56, 0.36, 0.025, 1.0),
            roughness=0.70,
            color_b=(0.68, 0.44, 0.04, 1.0),
            noise_scale=1.2,
            bump_strength=0.06,
        ),
        "metal_black": _make_texset_pbr_mat(
            "M3_Metal_Valla_Negro",
            "metal_049a",
            uv_scale=(0.85, 0.85, 0.85),
            tint=(0.14, 0.14, 0.16),
            tint_fac=0.90,
            val_mult=0.22,
            sat_mult=0.20,
            normal_strength=0.45,
            rough_mult=0.65,
            rough_add=0.22,
            ao_fac=0.0,
            macro_fac=0.16,
            use_metal_map=True,
            metallic_fallback=0.82,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Metal_Valla_Negro", (0.04, 0.04, 0.048, 1.0), roughness=0.46, metallic=0.82),
        "metal_galv": _make_texset_pbr_mat(
            "M3_Metal_Cerca_Galv",
            "metal_049a",
            uv_scale=(0.80, 0.80, 0.80),
            tint=(0.56, 0.59, 0.62),
            tint_fac=0.68,
            val_mult=0.68,
            sat_mult=0.22,
            normal_strength=0.55,
            rough_mult=0.62,
            rough_add=0.20,
            ao_fac=0.0,
            macro_fac=0.22,
            use_metal_map=True,
            metallic_fallback=0.88,
            prefer_res="1k",
        ) or _make_pbr_mat("M3_Metal_Cerca_Galv", (0.34, 0.36, 0.38, 1.0), roughness=0.42, metallic=0.88),
        "palm_trunk": _make_pbr_mat(
            "M3_Palma_Tronco",
            (0.20, 0.15, 0.10, 1.0),
            roughness=0.92,
            color_b=(0.30, 0.22, 0.15, 1.0),
            noise_scale=2.5,
            bump_strength=0.24,
        ),
        "palm_leaf": _make_pbr_mat(
            "M3_Palma_Hoja",
            (0.07, 0.20, 0.045, 1.0),
            roughness=0.58,
            color_b=(0.14, 0.30, 0.07, 1.0),
            noise_scale=1.8,
            bump_strength=0.12,
        ),
        "grass_median": _make_wild_meadow_grass_mat("M3_Cesped_Mediana"),
        "lamp_led": _make_pbr_mat(
            "M3_Luminaria_LED",
            (0.95, 0.96, 0.98, 1.0),
            roughness=0.25,
            emission_color=(1.0, 0.96, 0.86, 1.0),
            emission_strength=2.5,
        ),
    }

    for sign_fn in (
        "sign_erca.png",
        "sign_rutaca.png",
        "sign_aeroplano.png",
        "sign_hinoriente.png",
        "sign_servicios.png",
        "sign_foodkart.png",
    ):
        sm = _make_sign_mat(f"M3_Letrero_{sign_fn[:-4]}", sign_fn)
        if sm is not None:
            mats[f"sign_{sign_fn}"] = sm

    pbr_tex_count = sum(
        1
        for m in mats.values()
        if m.use_nodes and any(n.type == "TEX_IMAGE" for n in m.node_tree.nodes)
    )
    print(f"[OK] Materiales PBR con texturas reales de imagen: {pbr_tex_count}/{len(mats)}", flush=True)
    _log_mem("tras_materiales_pbr")

    # Primero hacer append de Área Deportiva y Comedor para reutilizar `_Tpl_*` y `Dep_Cesped_Parque` (0 MB extra)
    dep_spec = contract["area_deportiva_pose_local"]
    dep_excludes = (
        tuple(dep_spec.get("objetos_entorno_a_excluir_en_append", DEFAULT_AREA_DEP_EXCLUDES))
        + AREA_DEP_PERIMETER_FENCE_EXCLUDES
    )
    dep_cnt = append_module_blend(
        PROJECT_ROOT / dep_spec["archivo_fuente"],
        AREA_DEPORTIVA_SOURCE_COLS,
        cols["M3_Area_Deportiva_Integrada"],
        "M3_Anchor_Area_Deportiva",
        dep_spec,
        dep_excludes,
        (80.0, 40.0, 8.0),
        skip_append=args.skip_append,
        strict=args.strict,
    )
    print(f"[OK] Objetos integrados en M3_Area_Deportiva_Integrada: {dep_cnt}", flush=True)

    # Fina grama silvestre en World Space (Geometry.Position) compartida 1:1 con Parcela_Cesped_80x40
    mats["wild_meadow"] = _make_wild_meadow_grass_mat("M3_Grama_Silvestre")
    if not args.skip_append:
        _harmonize_appended_sports_materials(cols["M3_Area_Deportiva_Integrada"], mats["wild_meadow"])

    com_spec = contract["comedor_pose_local"]
    com_cnt = append_module_blend(
        PROJECT_ROOT / com_spec["archivo_fuente"],
        COMEDOR_SOURCE_COLS,
        cols["M3_Comedor_Integrado"],
        "M3_Anchor_Comedor",
        com_spec,
        com_spec.get("objetos_entorno_a_excluir_en_append", DEFAULT_COMEDOR_EXCLUDES),
        (15.45, 9.95, 4.2),
        skip_append=args.skip_append,
        strict=args.strict,
    )
    print(f"[OK] Objetos integrados en M3_Comedor_Integrado: {com_cnt}", flush=True)
    _log_mem("tras_append_modulos")

    tpls: dict[str, Any] = {} if args.skip_append else _load_m3_templates()
    _log_mem("tras_cargar_templates_m3")

    _build_macro_terrain_and_roads(contract, cols["M3_Macro_Terreno_y_Vialidad"], mats, tpls=tpls)
    _build_parking_and_track(contract, cols["M3_Estacionamiento_y_Pista_Ovalo"], mats, tpls=tpls)
    if tpls:
        _build_m3_real_props_and_vehicles(
            contract,
            cols["M3_Macro_Terreno_y_Vialidad"],
            cols["M3_Estacionamiento_y_Pista_Ovalo"],
            tpls,
        )
    _log_mem("tras_instanciar_props")

    capped_sub = _cap_subsurf_mods(list(bpy.data.objects), max_level=1)
    for _ in range(3):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    _log_mem("tras_orphans_purge")
    dedup_imgs = _deduplicate_images_by_sha256()
    print(f"[OK] Higiene RAM Colab T4: SUBSURF cap={capped_sub} | Imágenes deduplicadas SHA-256={dedup_imgs}", flush=True)
    _log_mem("tras_higiene_sha256")

    cam_specs = _setup_lighting_and_cameras(contract, cols["M3_Camaras_QA"])
    if build_sig:
        bpy.context.scene["m3_build_sig"] = str(build_sig)
    _verify_built_scene(contract)

    out_drive = paths["blend_out"]
    if local_tmp_save is not None:
        saved_local = pack_and_save(local_tmp_save, purge_orphans=True, compress=True)
        out_drive.parent.mkdir(parents=True, exist_ok=True)
        tmp_drive = out_drive.with_suffix(".blend.tmp")
        shutil.copy2(saved_local, tmp_drive)
        os.replace(tmp_drive, out_drive)
        sz_mb = out_drive.stat().st_size / (1024 * 1024)
        print(f"[OK] Copiado atómicamente a Drive: {out_drive} ({sz_mb:.2f} MB)", flush=True)
    else:
        pack_and_save(out_drive, purge_orphans=True, compress=True)
    _log_mem("tras_pack_y_guardar")

    if args.qa_render:
        scene = bpy.context.scene
        scene.cycles.samples = int(args.samples)
        for spec in cam_specs:
            cam_obj = bpy.data.objects[spec["name"]]
            scene.camera = cam_obj
            out_img = paths["renders_qa_dir"] / spec["filename"]
            scene.render.filepath = str(out_img)
            bpy.ops.render.render(write_still=True)
            print(f"[OK] Render QA: {out_img.relative_to(PROJECT_ROOT)}")

    return out_drive


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Fase 2 M3: Constructor 3D en Blender 3.6.23 LTS.")
    ap.add_argument("--qa-render", action="store_true", help="Renderizar las 13 cámaras QA en GPU (usar en Colab GPU, NO CPU VM).")
    ap.add_argument("--samples", type=int, default=64, help="Samples Cycles para renders QA (default: 64).")
    ap.add_argument("--skip-append", action="store_true", help="Omitir append de los 2 .blend fuente y crear bloques wireframe.")
    ap.add_argument("--strict", action="store_true", help="Fallar si falta alguno de los .blend fuente.")
    return ap.parse_args(list(argv))


if __name__ == "__main__":
    build_scene(parse_args())
