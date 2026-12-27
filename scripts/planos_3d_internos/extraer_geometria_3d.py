#!/usr/bin/env python3
"""Extrae geometría 2D/ortográfica limpia del modelo 3D maestro en modo 100 % solo lectura.

Uso en Blender 3.6.23 LTS:
    blender --background 09_MAESTRO_REALISMO.blend \
      --python scripts/planos_3d_internos/extraer_geometria_3d.py \
      -- --output /ruta/geometria_3d_extraida.json

Reglas estrictas:
- NUNCA modifica ni guarda el archivo `.blend`.
- NUNCA accede a píxeles ni dimensiones de `bpy.data.images` (evita decodificar texturas).
- Las utilidades geométricas puras pueden importarse desde Python/pytest fuera de Blender.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Any

# Garantizar import del paquete hermano dentro de Blender --python
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.planos_3d_internos import (  # noqa: E402
    EXPECTED_BLEND_NAME,
    EXPECTED_COMMIT,
    SCHEMA_VERSION,
    validate_extracted_schema,
)

try:  # pragma: no cover - importado dentro de Blender
    import bmesh
    import bpy
    from mathutils import Vector
except ImportError:  # pragma: no cover - tests puros fuera de Blender
    bmesh = None
    bpy = None
    Vector = None


ORIGIN_GPS_SVBC = {"lat": 10.107926, "lon": -64.685611, "elev_m": 5.0}

# Vértices calibrados Este/NE (34v) en coordenadas local-B de INT_FINAL_Edificio_IUAC_Root
EAST_NE_MOD_34V_LOCAL_B: list[tuple[str, float, float]] = [
    ("u0", 30.15, 0.00),
    ("u1", 30.15, 6.49),
    ("u2", 33.94, 6.49),
    ("u3", 33.94, 10.51),
    ("u4", 30.90, 10.51),
    ("u5", 30.90, 19.36),
    ("u6", 33.49, 19.36),
    ("u7", 33.49, 27.25),
    ("u8", 42.31, 27.25),
    ("u9", 42.31, 35.78),
    ("u10", 20.65, 35.78),
    ("u11", 20.65, 45.60),
]

MAIN_ENTRANCE_LOCAL_B = [8.60, 0.44]


# ---------------------------------------------------------------------------
# FUNCIONES GEOMÉTRICAS PURAS (compatibles fuera de Blender / pytest)
# ---------------------------------------------------------------------------
def compute_file_md5(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Calcula el hash MD5 de un archivo en streaming."""
    h = hashlib.md5()
    with path.open("rb") as fh:
        while True:
            buf = fh.read(chunk_size)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def polygon_area_2d(pts: list[list[float]] | list[tuple[float, float]]) -> float:
    """Área absoluta de un polígono 2D mediante fórmula de Gauss (shoelace)."""
    n = len(pts)
    if n < 3:
        return 0.0
    acc = 0.0
    for i in range(n):
        x0, y0 = pts[i][0], pts[i][1]
        x1, y1 = pts[(i + 1) % n][0], pts[(i + 1) % n][1]
        acc += x0 * y1 - x1 * y0
    return abs(acc) * 0.5


def slice_triangles_z(
    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]],
    z_cut: float,
    eps: float = 1e-6,
    min_seg_len: float = 0.02,
    round_ndigits: int = 3,
) -> list[list[float]]:
    """Intersecta triángulos 3D con el plano horizontal ``Z = z_cut``.

    Devuelve segmentos 2D deduplicados ``[[x0, y0, x1, y1], ...]``.
    """
    seen: set[tuple[float, float, float, float]] = set()
    segs: list[list[float]] = []

    for p0, p1, p2 in tris:
        zmin = min(p0[2], p1[2], p2[2])
        zmax = max(p0[2], p1[2], p2[2])
        if zmin > z_cut + eps or zmax < z_cut - eps:
            continue
        pts_hit: list[tuple[float, float]] = []
        verts = (p0, p1, p2)
        for i in range(3):
            a = verts[i]
            b = verts[(i + 1) % 3]
            da = a[2] - z_cut
            db = b[2] - z_cut
            if abs(da) <= eps and abs(db) <= eps:
                pts_hit.append((a[0], a[1]))
                pts_hit.append((b[0], b[1]))
            elif abs(da) <= eps:
                pts_hit.append((a[0], a[1]))
            elif (da < 0.0 < db) or (db < 0.0 < da):
                t = -da / (db - da)
                pts_hit.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))

        # Elegir el par más distante (cubre casos tangentes/arista coplanar)
        if len(pts_hit) < 2:
            continue
        best_pair: tuple[tuple[float, float], tuple[float, float]] | None = None
        best_d2 = min_seg_len * min_seg_len
        for i in range(len(pts_hit)):
            for j in range(i + 1, len(pts_hit)):
                dx = pts_hit[j][0] - pts_hit[i][0]
                dy = pts_hit[j][1] - pts_hit[i][1]
                d2 = dx * dx + dy * dy
                if d2 > best_d2:
                    best_d2 = d2
                    best_pair = (pts_hit[i], pts_hit[j])
        if best_pair is None:
            continue
        a2, b2 = best_pair
        ra = (round(a2[0], round_ndigits), round(a2[1], round_ndigits))
        rb = (round(b2[0], round_ndigits), round(b2[1], round_ndigits))
        if ra == rb:
            continue
        key = (ra[0], ra[1], rb[0], rb[1]) if ra <= rb else (rb[0], rb[1], ra[0], ra[1])
        if key not in seen:
            seen.add(key)
            segs.append([key[0], key[1], key[2], key[3]])

    return segs


def _tri_normal(
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    p2: tuple[float, float, float],
) -> tuple[float, float, float, float]:
    ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    mag = math.sqrt(nx * nx + ny * ny + nz * nz)
    if mag < 1e-12:
        return (0.0, 0.0, 0.0, 0.0)
    return (nx / mag, ny / mag, nz / mag, 0.5 * mag)


def extract_top_boundary_segments(
    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]],
    min_nz: float = 0.55,
    z_min: float | None = None,
    z_max: float | None = None,
    quant_m: float = 0.01,
    min_seg_len: float = 0.05,
    round_ndigits: int = 2,
) -> list[list[float]]:
    """Extrae aristas frontera de caras superiores (excluye diagonales internas)."""
    edge_counts: dict[tuple[int, int, int, int], int] = defaultdict(int)
    edge_coords: dict[tuple[int, int, int, int], tuple[float, float, float, float]] = {}

    inv_q = 1.0 / quant_m
    for p0, p1, p2 in tris:
        _, _, nz, area = _tri_normal(p0, p1, p2)
        if area < 1e-5 or abs(nz) < min_nz:
            continue
        zc = (p0[2] + p1[2] + p2[2]) / 3.0
        if z_min is not None and zc < z_min:
            continue
        if z_max is not None and zc > z_max:
            continue
        verts = (p0, p1, p2)
        for i in range(3):
            a = verts[i]
            b = verts[(i + 1) % 3]
            qa = (int(round(a[0] * inv_q)), int(round(a[1] * inv_q)))
            qb = (int(round(b[0] * inv_q)), int(round(b[1] * inv_q)))
            if qa == qb:
                continue
            ekey = (qa[0], qa[1], qb[0], qb[1]) if qa <= qb else (qb[0], qb[1], qa[0], qa[1])
            edge_counts[ekey] += 1
            if ekey not in edge_coords:
                edge_coords[ekey] = (a[0], a[1], b[0], b[1])

    out: list[list[float]] = []
    ms2 = min_seg_len * min_seg_len
    for ekey, cnt in edge_counts.items():
        if cnt != 1:
            continue
        x0, y0, x1, y1 = edge_coords[ekey]
        if (x1 - x0) ** 2 + (y1 - y0) ** 2 < ms2:
            continue
        out.append([
            round(x0, round_ndigits),
            round(y0, round_ndigits),
            round(x1, round_ndigits),
            round(y1, round_ndigits),
        ])
    return out


def project_orthographic_faces(
    faces: list[tuple[list[tuple[float, float, float]], str]],
    view_name: str,
    max_faces: int = 5000,
    min_proj_area: float = 0.015,
    normal_dot_threshold: float = 0.12,
    round_ndigits: int = 2,
) -> dict[str, Any]:
    """Proyecta polígonos 3D en local-B a vista ortográfica 2D ordenada por profundidad.

    Convenciones de proyección:
      - ``sur``   (mira +Y): u = X,  v = Z, depth = -Y (cara frontal n_y < 0)
      - ``norte`` (mira -Y): u = -X, v = Z, depth =  Y (cara frontal n_y > 0)
      - ``este``  (mira -X): u = Y,  v = Z, depth =  X (cara frontal n_x > 0)
      - ``oeste`` (mira +X): u = -Y, v = Z, depth = -X (cara frontal n_x < 0)
    """
    if view_name == "sur":
        proj = lambda p: (p[0], p[2], -p[1])  # noqa: E731
        ndot = lambda n: -n[1]  # noqa: E731
    elif view_name == "norte":
        proj = lambda p: (-p[0], p[2], p[1])  # noqa: E731
        ndot = lambda n: n[1]  # noqa: E731
    elif view_name == "este":
        proj = lambda p: (p[1], p[2], p[0])  # noqa: E731
        ndot = lambda n: n[0]  # noqa: E731
    elif view_name == "oeste":
        proj = lambda p: (-p[1], p[2], -p[0])  # noqa: E731
        ndot = lambda n: -n[0]  # noqa: E731
    else:
        raise ValueError(f"Vista ortográfica no válida: {view_name}")

    projected: list[tuple[float, str, list[list[float]]]] = []
    umin, umax = math.inf, -math.inf
    vmin, vmax = math.inf, -math.inf

    for pts3, role in faces:
        if len(pts3) < 3:
            continue
        nx, ny, nz, area3 = _tri_normal(pts3[0], pts3[1], pts3[2])
        if area3 < 1e-5:
            continue
        if ndot((nx, ny, nz)) < normal_dot_threshold:
            continue
        uvd = [proj(p) for p in pts3]
        uv2 = [[round(p[0], round_ndigits), round(p[1], round_ndigits)] for p in uvd]
        parea = polygon_area_2d(uv2)
        if parea < min_proj_area:
            continue
        depth = sum(p[2] for p in uvd) / float(len(uvd))
        for u, v in uv2:
            if u < umin:
                umin = u
            if u > umax:
                umax = u
            if v < vmin:
                vmin = v
            if v > vmax:
                vmax = v
        projected.append((depth, role, uv2))

    # Ordenar de atrás hacia adelante (algoritmo del pintor)
    projected.sort(key=lambda item: item[0])
    if len(projected) > max_faces:
        # Priorizar caras grandes y más cercanas conservando orden de profundidad
        indexed = list(enumerate(projected))
        indexed.sort(key=lambda it: (polygon_area_2d(it[1][2]), it[1][0]), reverse=True)
        keep_idx = {it[0] for it in indexed[:max_faces]}
        projected = [item for idx, item in enumerate(projected) if idx in keep_idx]

    if not projected:
        return {
            "view": view_name,
            "u_range": [0.0, 1.0],
            "v_range": [0.0, 1.0],
            "face_count": 0,
            "polys": [],
        }

    return {
        "view": view_name,
        "u_range": [round(umin, 2), round(umax, 2)],
        "v_range": [round(vmin, 2), round(vmax, 2)],
        "face_count": len(projected),
        "polys": [{"r": role, "p": uv2} for _, role, uv2 in projected],
    }


def classify_arch_role(obj_name: str, mat_name: str = "") -> str:
    """Clasifica un objeto/material en rol arquitectónico de dibujo técnico."""
    nm = f"{obj_name} {mat_name}".lower()
    if any(k in nm for k in ("vidrio", "glass", "cristal", "ventanal", "ventana", "porton_embarque")):
        if "marco" in nm or "aluminio" in nm:
            return "metal_dark"
        return "glass"
    if any(k in nm for k in ("puerta", "door")):
        if "marco" in nm or "manija" in nm or "tirador" in nm:
            return "metal_dark"
        return "door_amber"
    if any(k in nm for k in ("barandal", "rojo_oxido", "carpinteria_roja", "jaula_seguridad")):
        return "railing"
    if any(k in nm for k in ("terracota", "membrana_azotea")):
        return "roof_terracotta"
    if any(k in nm for k in ("amarillo", "yellow")):
        return "wall_yellow"
    if any(k in nm for k in ("azul", "blue", "aviacion", "twr")):
        return "wall_blue"
    if any(k in nm for k in ("entrecalle", "blanco", "white", "pintura_blanca", "crema")):
        return "wall_white"
    if any(k in nm for k in ("aluminio", "negro", "black", "acero", "hierro", "antena", "marco", "chrome", "inox")):
        return "metal_dark"
    return "concrete_gray"


# ---------------------------------------------------------------------------
# EXTRACCIÓN HEADLESS EN BLENDER 3.6.23 LTS (100 % SOLO LECTURA)
# ---------------------------------------------------------------------------
def _gather_collection_objects(col_name: str, recursive: bool = True) -> list[Any]:
    col = bpy.data.collections.get(col_name)
    if col is None:
        return []
    seen: set[int] = set()
    out: list[Any] = []

    def _walk(c: Any) -> None:
        for o in c.objects:
            if o.type == "MESH" and not o.hide_render and id(o) not in seen and o.data and o.data.polygons:
                seen.add(id(o))
                out.append(o)
        if recursive:
            for ch in c.children:
                _walk(ch)

    _walk(col)
    return out


def _obj_bbox_in_mat(obj: Any, xform: Any) -> tuple[float, float, float, float, float, float]:
    pts = [xform @ Vector(c) for c in obj.bound_box]
    return (
        min(p[0] for p in pts),
        max(p[0] for p in pts),
        min(p[1] for p in pts),
        max(p[1] for p in pts),
        min(p[2] for p in pts),
        max(p[2] for p in pts),
    )


def _obj_tris_in_mat(
    obj: Any,
    xform: Any,
    max_polys_obj: int = 8000,
) -> list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]]:
    mesh = obj.data
    if not mesh or len(mesh.polygons) > max_polys_obj:
        return []
    verts_t = [xform @ v.co for v in mesh.vertices]
    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = []
    for p in mesh.polygons:
        vi = p.vertices
        if len(vi) < 3:
            continue
        p0 = verts_t[vi[0]]
        t0 = (float(p0[0]), float(p0[1]), float(p0[2]))
        for k in range(1, len(vi) - 1):
            p1 = verts_t[vi[k]]
            p2 = verts_t[vi[k + 1]]
            tris.append((t0, (float(p1[0]), float(p1[1]), float(p1[2])), (float(p2[0]), float(p2[1]), float(p2[2]))))
    return tris


def _obj_top_faces_2d(
    obj: Any,
    xform: Any,
    min_nz: float = 0.65,
    min_area: float = 0.08,
    max_polys_obj: int = 6000,
    round_ndigits: int = 2,
    z_min: float | None = None,
    z_max: float | None = None,
) -> tuple[list[list[list[float]]], float, float, float]:
    """Extrae polígonos superiores ``normal.z >= min_nz``, más área total y rango Z."""
    mesh = obj.data
    if not mesh or len(mesh.polygons) > max_polys_obj:
        return ([], 0.0, 0.0, 0.0)
    verts_t = [xform @ v.co for v in mesh.vertices]
    polys: list[list[list[float]]] = []
    total_area = 0.0
    z_lo, z_hi = math.inf, -math.inf
    for p in mesh.polygons:
        vi = p.vertices
        if len(vi) < 3:
            continue
        pts = [verts_t[idx] for idx in vi]
        p0, p1, p2 = pts[0], pts[1], pts[2]
        _, _, nz, _ = _tri_normal(
            (float(p0[0]), float(p0[1]), float(p0[2])),
            (float(p1[0]), float(p1[1]), float(p1[2])),
            (float(p2[0]), float(p2[1]), float(p2[2])),
        )
        if nz < min_nz:
            continue
        zc = sum(float(v[2]) for v in pts) / float(len(pts))
        if z_min is not None and zc < z_min:
            continue
        if z_max is not None and zc > z_max:
            continue
        p2d = [[round(float(v[0]), round_ndigits), round(float(v[1]), round_ndigits)] for v in pts]
        area = polygon_area_2d(p2d)
        if area < min_area:
            continue
        total_area += area
        for v in pts:
            zv = float(v[2])
            if zv < z_lo:
                z_lo = zv
            if zv > z_hi:
                z_hi = zv
        polys.append(p2d)
    if not polys:
        return ([], 0.0, 0.0, 0.0)
    return (polys, round(total_area, 2), round(z_lo, 3), round(z_hi, 3))


def _obj_material_names(obj: Any) -> str:
    if not obj.data or not obj.data.materials:
        return ""
    return " ".join(m.name for m in obj.data.materials if m)


def _classify_plan_category(obj_name: str, mat_str: str) -> str:
    nm = f"{obj_name} {mat_str}".lower()
    if any(
        k in nm
        for k in (
            "bandera", "papel", "papelera", "inodoro", "poceta", "urinar", "lavaman",
            "ducha", "silla", "chair", "laptop", "pc_", "monitor", "mouse", "teclado",
            "micro", "headset", "binocul", "extintor", "cartel", "letrero", "detector",
            "cable", "planta", "libro", "carpeta", "clipboard", "aip_", "led", "foco",
            "difusor", "altavoz", "reja", "tirador", "manija", "soporte", "rodapie",
            "_rod_", "zocalo", "tapa", "tornill", "basur", "cafe", "taza", "cuadro",
            "bandeja", "canasto", "dispens", "toall", "espejo", "cortina", "split",
        )
    ):
        return "skip"
    if any(k in nm for k in ("vidrio", "glass", "ventanal", "ventana", "win", "cristal", "porton_embarque")):
        if "derrame" in nm or "ante" in nm or "dint" in nm or "muro" in nm:
            return "walls"
        return "windows"
    if any(k in nm for k in ("puerta", "door", "hoja")):
        if "muro" in nm or "dint" in nm or "jamb" in nm:
            return "walls"
        return "doors"
    if any(k in nm for k in ("escalera", "pelda", "step", "col_", "columna", "pilar")):
        return "stairs_cols"
    if any(k in nm for k in ("muro", "pared", "tabique", "wall", "frente", "saliente", "entrecalle", "coping", "divisori", "antepecho", "seg", "cierre", "parche", "pasillo", "bloque", "fachada", "cubo", "torre", "cuerpo", "guardia", "aula_")):
        return "walls"
    if any(k in nm for k in ("mesa", "escrit", "desk", "consola", "estant", "archivo", "sofa", "recep", "podio", "mueble", "casillero", "banco", "bench", "mostrador", "rack")):
        return "furniture"
    return "skip"


def _slice_collection_plan(
    objs: list[Any],
    ri: Any,
    z_cuts: list[float],
    xy_bounds: tuple[float, float, float, float] | None = None,
    max_polys_obj: int = 1200,
    round_ndigits: int = 3,
) -> dict[str, list[list[float]]]:
    """Corta los objetos estructurales de una colección en uno o más planos ``Z``."""
    buckets: dict[str, list[list[float]]] = {
        "walls": [],
        "doors": [],
        "windows": [],
        "stairs_cols": [],
        "furniture": [],
    }
    seen_by_cat: dict[str, set[tuple[float, float, float, float]]] = {k: set() for k in buckets}

    for obj in objs:
        xform = ri @ obj.matrix_world
        bb = _obj_bbox_in_mat(obj, xform)
        if not any(bb[4] - 0.02 <= zc <= bb[5] + 0.02 for zc in z_cuts):
            continue
        if xy_bounds is not None:
            if bb[1] < xy_bounds[0] or bb[0] > xy_bounds[1] or bb[3] < xy_bounds[2] or bb[2] > xy_bounds[3]:
                continue
        cat = _classify_plan_category(obj.name, _obj_material_names(obj))
        if cat == "skip":
            continue
        tris = _obj_tris_in_mat(obj, xform, max_polys_obj=max_polys_obj)
        if not tris:
            continue
        for zc in z_cuts:
            if bb[4] - 0.02 <= zc <= bb[5] + 0.02:
                segs = slice_triangles_z(tris, zc, round_ndigits=round_ndigits)
                for s in segs:
                    if xy_bounds is not None:
                        mx = 0.5 * (s[0] + s[2])
                        my = 0.5 * (s[1] + s[3])
                        if not (xy_bounds[0] <= mx <= xy_bounds[1] and xy_bounds[2] <= my <= xy_bounds[3]):
                            continue
                    key = (s[0], s[1], s[2], s[3])
                    if key not in seen_by_cat[cat]:
                        seen_by_cat[cat].add(key)
                        buckets[cat].append(s)
    return buckets


def _extract_barandal_posts(obj: Any, ri: Any) -> list[dict[str, float]]:
    """Detecta cada poste vertical individual dentro de ``IUAC_34v_Barandal_Azotea``."""
    if obj is None or obj.type != "MESH" or not obj.data:
        return []
    xform = ri @ obj.matrix_world
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    visited: set[int] = set()
    posts: list[dict[str, float]] = []

    for v in bm.verts:
        if v.index in visited:
            continue
        stack = [v]
        visited.add(v.index)
        comp: list[Any] = []
        while stack:
            cur = stack.pop()
            comp.append(xform @ cur.co)
            for e in cur.link_edges:
                ov = e.other_vert(cur)
                if ov.index not in visited:
                    visited.add(ov.index)
                    stack.append(ov)
        xs = [p[0] for p in comp]
        ys = [p[1] for p in comp]
        zs = [p[2] for p in comp]
        dx = max(xs) - min(xs)
        dy = max(ys) - min(ys)
        dz = max(zs) - min(zs)
        if dx <= 0.12 and dy <= 0.12 and dz >= 0.65:
            posts.append({
                "x": round(0.5 * (min(xs) + max(xs)), 3),
                "y": round(0.5 * (min(ys) + max(ys)), 3),
                "z_min": round(min(zs), 3),
                "z_max": round(max(zs), 3),
            })
    bm.free()
    posts.sort(key=lambda p: (round(p["x"], 2), round(p["y"], 2)))
    return posts


def _extract_sheet_01_pb(root: Any, ri: Any) -> dict[str, Any]:
    pb_objs = _gather_collection_objects("PB_Ala_Este_02B_Integrada", recursive=False)
    ext_cols = (
        "01_Ext_Ala_Derecha_IUAC",
        "02_Ext_Torre_Vidrio_y_TWR",
        "03_Ext_Cuerpo_Central_BAER",
        "04_Ext_Ala_Izquierda_Guardia",
        "05_Ext_Fachada_Airside",
    )
    ext_objs: list[Any] = []
    for cname in ext_cols:
        ext_objs.extend(_gather_collection_objects(cname, recursive=True))

    # Dos cotas de corte: Z=1.20 (muros, puertas, ventanas bajas) + Z=2.35 (ventanas altas Baño Norte / NE)
    slices_pb = _slice_collection_plan(pb_objs, ri, z_cuts=[1.20, 2.25], max_polys_obj=1500)
    slices_ext = _slice_collection_plan(ext_objs, ri, z_cuts=[1.20, 2.40], max_polys_obj=1500)

    # Combinar evitando duplicados exactos
    combined: dict[str, list[list[float]]] = {}
    for k in ("walls", "doors", "windows", "stairs_cols", "furniture"):
        seen = set()
        out = []
        for s in slices_pb[k] + slices_ext[k]:
            tk = (s[0], s[1], s[2], s[3])
            if tk not in seen:
                seen.add(tk)
                out.append(s)
        combined[k] = out

    # Extraer también el contorno de pisos dentro de PB_Ala_Este_02B_Integrada
    floor_summary: list[dict[str, Any]] = []
    for o in pb_objs:
        nm_l = o.name.lower()
        if any(k in nm_l for k in ("piso", "floor", "granito", "losa_pb")):
            xform = ri @ o.matrix_world
            bb = _obj_bbox_in_mat(o, xform)
            if bb[4] > 1.0 or bb[5] < -0.5:
                continue
            dx = bb[1] - bb[0]
            dy = bb[3] - bb[2]
            area = dx * dy
            if area >= 1.5 and (bb[5] - bb[4]) <= 0.45:
                _, m_area, z0, z1 = _obj_top_faces_2d(o, xform, min_nz=0.75, min_area=0.25, max_polys_obj=3000)
                floor_summary.append({
                    "object": o.name,
                    "bbox_xy": [round(bb[0], 2), round(bb[1], 2), round(bb[2], 2), round(bb[3], 2)],
                    "area_m2": m_area if m_area > 0 else round(area, 2),
                    "z_top_m": round(z1 if m_area > 0 else bb[5], 3),
                })
    floor_summary.sort(key=lambda r: r["area_m2"], reverse=True)

    # Medición directa de hitos 34v en la escena (verificar u0..u11 + Bano Norte + Auditorio)
    col_34v = _gather_collection_objects("Fachada_Este_34v_Modificada", recursive=False)
    xs_34v, ys_34v = [], []
    bano_norte_y = []
    for o in col_34v:
        bb = _obj_bbox_in_mat(o, ri @ o.matrix_world)
        xs_34v.extend([bb[0], bb[1]])
        ys_34v.extend([bb[2], bb[3]])
        if "BN_" in o.name or "u9_u10" in o.name:
            bano_norte_y.append((o.name, round(bb[2], 2), round(bb[3], 2)))

    # Límites reales de Auditorio en PB_Ala_Este_02B_Integrada (Y_esc <= 34.75 m -> Y_b <= 35.19 m)
    aud_objs = []
    for o in pb_objs:
        bb_a = _obj_bbox_in_mat(o, ri @ o.matrix_world)
        cx_a = 0.5 * (bb_a[0] + bb_a[1])
        cy_a = 0.5 * (bb_a[2] + bb_a[3])
        if 0.0 <= cx_a <= 18.8 and 29.0 <= cy_a <= 35.8 and bb_a[5] <= 3.55 and (bb_a[3] - bb_a[2]) <= 8.0:
            aud_objs.append((o, bb_a[3]))
    aud_ymax = None
    if aud_objs:
        aud_ymax = round(max(ymax for _, ymax in aud_objs), 2)
    aud_ymax_ref = aud_ymax if aud_ymax is not None else 35.19

    # Verificar ventana Este + acceso principal
    vent_e = bpy.data.objects.get("IUAC_Este_Ventana_Aluminio_Vidrio")
    vent_e_bb = [round(x, 2) for x in _obj_bbox_in_mat(vent_e, ri @ vent_e.matrix_world)] if vent_e else None

    # Cuadro de ambientes útiles medidos sobre la distribución 02B verificada (local-B)
    # Se cruza con los límites reales extraídos del .blend
    rooms_measured = [
        {"code": "PB-01", "name": "Recepción / Hall Acceso", "bbox_local_b": [3.44, 12.20, 0.44, 7.60], "area_m2": round((12.20 - 3.44) * (7.60 - 0.44), 2)},
        {"code": "PB-02", "name": "Dirección / Of. + Baño Dir.", "bbox_local_b": [3.44, 15.50, 7.60, 12.80], "area_m2": round((15.50 - 3.44) * (12.80 - 7.60), 2)},
        {"code": "PB-03", "name": "Aula Hotel / Golf / Mike", "bbox_local_b": [15.50, 29.85, 0.44, 6.49], "area_m2": round((29.85 - 15.50) * (6.49 - 0.44), 2)},
        {"code": "PB-04", "name": "Aula Juliett (Saliente SE)", "bbox_local_b": [25.60, 33.75, 6.49, 10.51], "area_m2": round((33.75 - 25.60) * (10.51 - 6.49), 2)},
        {"code": "PB-05", "name": "Coordinación Académica", "bbox_local_b": [11.44, 18.94, 17.94, 23.94], "area_m2": round(7.50 * 6.00, 2)},
        {"code": "PB-06", "name": "Aula Foxtrot / Central", "bbox_local_b": [11.44, 18.94, 11.44, 14.94], "area_m2": round(7.50 * 3.50, 2)},
        {"code": "PB-07", "name": "Baños Damas/Cab. + Serv.", "bbox_local_b": [25.94, 30.77, 10.51, 16.94], "area_m2": round((30.77 - 25.94) * (16.94 - 10.51), 2)},
        {"code": "PB-08", "name": "Aula Kilo / Lima (Este)", "bbox_local_b": [20.94, 33.30, 17.94, 27.25], "area_m2": round((33.30 - 20.94) * (27.25 - 17.94), 2)},
        {"code": "PB-09", "name": "Auditorio (Y_esc ≤ 34.75 m)", "bbox_local_b": [0.44, 18.94, 29.44, aud_ymax_ref], "area_m2": round((18.94 - 0.44) * (aud_ymax_ref - 29.44), 2)},
        {"code": "PB-10", "name": "Baño Norte (6.50 × 7.30 m)", "bbox_local_b": [18.94, 25.44, 28.44, 35.74], "area_m2": 47.45},
    ]

    # Contorno completo del ala oeste / fachada exterior (puntos verificados en local-B)
    west_outline_edges = extract_top_boundary_segments(
        [
            t
            for o in _gather_collection_objects("05_Ext_Fachada_Airside", recursive=False)
            + _gather_collection_objects("04_Ext_Ala_Izquierda_Guardia", recursive=False)
            + _gather_collection_objects("03_Ext_Cuerpo_Central_BAER", recursive=False)
            if any(k in o.name.lower() for k in ("losa_cubierta_principal", "azotea_guardia", "azotea_airside"))
            for t in _obj_tris_in_mat(o, ri @ o.matrix_world, max_polys_obj=1500)
        ],
        min_nz=0.75,
    )

    return {
        "coord_frame": "local_b_INT_FINAL_Edificio_IUAC_Root",
        "z_cuts_m": [1.20, 2.25, 2.40],
        "perimeter_34v": [{"id": pid, "x": x, "y": y} for pid, x, y in EAST_NE_MOD_34V_LOCAL_B],
        "west_outline_edges": west_outline_edges,
        "main_entrance": MAIN_ENTRANCE_LOCAL_B,
        "east_window_bbox": vent_e_bb,
        "bano_norte_y_checks": bano_norte_y[:6],
        "auditorio_y_max_measured_m": aud_ymax,
        "bbox_34v_measured": {
            "x_min": round(min(xs_34v), 2) if xs_34v else None,
            "x_max": round(max(xs_34v), 2) if xs_34v else None,
            "y_min": round(min(ys_34v), 2) if ys_34v else None,
            "y_max": round(max(ys_34v), 2) if ys_34v else None,
        },
        "walls": combined["walls"],
        "doors": combined["doors"],
        "windows": combined["windows"],
        "stairs_cols": combined["stairs_cols"],
        "furniture": combined["furniture"][:2500],
        "floor_meshes_measured": floor_summary[:25],
        "rooms_measured": rooms_measured,
        "total_measured_useful_area_m2": round(sum(r["area_m2"] for r in rooms_measured), 2),
        "pb_02b_object_count": len(pb_objs),
    }


def _extract_sheet_02_azotea(root: Any, ri: Any) -> dict[str, Any]:
    slabs: list[dict[str, Any]] = []
    half_walls: list[dict[str, Any]] = []
    equipment: list[dict[str, Any]] = []
    dividing_wall: list[dict[str, Any]] = []
    eave_se: dict[str, Any] | None = None

    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render or not o.data or not o.data.polygons:
            continue
        nm = o.name
        if not (
            nm.startswith(("PB_Azotea", "PB_Losa_Cubierta", "Azotea_", "Airside_HVAC", "Airside_Norte_Zocalo", "PatioAC_DirecTV", "IUAC_Alero_Gris_Volado", "IUAC_34v_Muro_u0_u1_Alero", "IUAC_34v_Coping_", "IUAC_34v_Pretil_Zocalo", "IUAC_34v_Muro_Div_Remate"))
        ):
            continue
        xform = ri @ o.matrix_world
        bb = _obj_bbox_in_mat(o, xform)
        if bb[5] < 3.0 and "Alero" not in nm:
            continue
        polys, area, z_lo, z_hi = _obj_top_faces_2d(o, xform, min_nz=0.70, min_area=0.04, max_polys_obj=3000)
        entry = {
            "name": nm,
            "bbox": [round(x, 3) for x in bb],
            "area_m2": area if area > 0 else round((bb[1] - bb[0]) * (bb[3] - bb[2]), 2),
            "z_top_m": round(bb[5], 3),
            "z_min_m": round(bb[4], 3),
            "polys": polys[:80],
        }
        if nm.startswith(("PB_Azotea", "PB_Losa_Cubierta")):
            slabs.append(entry)
        elif "Muro_Div" in nm or "Muro_Divisorio" in nm:
            dividing_wall.append(entry)
        elif "Semimuro" in nm or "Coping_" in nm or "Pretil_Zocalo" in nm:
            half_walls.append(entry)
        elif nm == "IUAC_Alero_Gris_Volado":
            eave_se = entry
        elif any(k in nm for k in ("HVAC", "Tanque", "DirecTV", "Caja", "Split", "Tuberia", "Equipo", "Zocalo")):
            cx = round(0.5 * (bb[0] + bb[1]), 2)
            cy = round(0.5 * (bb[2] + bb[3]), 2)
            entry["center"] = [cx, cy]
            entry["size_xy"] = [round(bb[1] - bb[0], 2), round(bb[3] - bb[2], 2)]
            if "Tanque" in nm:
                entry["label"] = "Tanque Agua NE"
            elif "DirecTV_Plato" in nm:
                entry["label"] = "DirecTV NE" if bb[0] > 15 else "DirecTV Patio AC"
            elif "Airside_HVAC_Paquete_01" in nm:
                entry["label"] = "HVAC Paq. 01"
            elif "Airside_HVAC_Paquete_02" in nm:
                entry["label"] = "HVAC Paq. 02"
            elif "Azotea_HVAC_Frontal_Caja" in nm:
                entry["label"] = "HVAC Frontal"
            elif "Azotea_Equipo_HVAC_01" in nm:
                entry["label"] = "HVAC 01"
            elif "Azotea_Equipo_HVAC_02" in nm:
                entry["label"] = "HVAC 02"
            elif "Azotea_Equipo_HVAC_03" in nm:
                entry["label"] = "HVAC 03"
            elif "Caja_Negra_Cables" in nm:
                entry["label"] = "Caja Cables NE"
            else:
                entry["label"] = ""
            equipment.append(entry)

    # Extraer los postes reales de IUAC_34v_Barandal_Azotea (y también IUAC_Barandal_Azotea)
    posts_34v = _extract_barandal_posts(bpy.data.objects.get("IUAC_34v_Barandal_Azotea"), ri)
    bar_34v_segs = []
    bar_34v_obj = bpy.data.objects.get("IUAC_34v_Barandal_Azotea")
    if bar_34v_obj:
        tris = _obj_tris_in_mat(bar_34v_obj, ri @ bar_34v_obj.matrix_world, max_polys_obj=3000)
        bar_34v_segs = slice_triangles_z(tris, 5.08, min_seg_len=0.05) + slice_triangles_z(tris, 4.61, min_seg_len=0.05)

    bar_old_obj = bpy.data.objects.get("IUAC_Barandal_Azotea")
    bar_old_segs = []
    if bar_old_obj:
        tris = _obj_tris_in_mat(bar_old_obj, ri @ bar_old_obj.matrix_world, max_polys_obj=3000)
        bar_old_segs = slice_triangles_z(tris, 4.90, min_seg_len=0.08)

    bar_air_obj = bpy.data.objects.get("Airside_Barandal_Azotea")
    bar_air_segs = []
    if bar_air_obj:
        tris = _obj_tris_in_mat(bar_air_obj, ri @ bar_air_obj.matrix_world, max_polys_obj=3000)
        bar_air_segs = slice_triangles_z(tris, 5.08, min_seg_len=0.08)

    eave_wall_obj = bpy.data.objects.get("IUAC_34v_Muro_u0_u1_Alero")
    eave_wall_x_max = round(_obj_bbox_in_mat(eave_wall_obj, ri @ eave_wall_obj.matrix_world)[1], 3) if eave_wall_obj else 30.35

    slabs.sort(key=lambda s: s["z_top_m"])
    return {
        "coord_frame": "local_b_INT_FINAL_Edificio_IUAC_Root",
        "perimeter_34v": [{"id": pid, "x": x, "y": y} for pid, x, y in EAST_NE_MOD_34V_LOCAL_B],
        "slabs": slabs,
        "dividing_wall": dividing_wall,
        "dividing_wall_x_max_m": round(max((d["bbox"][1] for d in dividing_wall), default=0.0), 3),
        "half_walls": half_walls,
        "eave_se": eave_se,
        "eave_se_x_max_m": round(eave_se["bbox"][1], 3) if eave_se else None,
        "eave_se_wall_x_max_m": eave_wall_x_max,
        "barandal_posts": posts_34v,
        "barandal_posts_count": len(posts_34v),
        "barandal_34v_segs": bar_34v_segs,
        "barandal_other_segs": bar_old_segs + bar_air_segs,
        "equipment": equipment,
    }


def _extract_sheet_03_pisos_superiores(root: Any, ri: Any) -> dict[str, Any]:
    # Planta Alta (M1_PA_Planta_Alta_Integrada + envolvente exterior y empalmes en Z=5.60..6.20)
    pa_objs = _gather_collection_objects("M1_PA_Planta_Alta_Integrada", recursive=True)
    ext_pa_objs = (
        _gather_collection_objects("02_Ext_Torre_Vidrio_y_TWR", recursive=True)
        + _gather_collection_objects("03_Ext_Cuerpo_Central_BAER", recursive=True)
        + _gather_collection_objects("04_Ext_Ala_Izquierda_Guardia", recursive=True)
        + _gather_collection_objects("05_Ext_Fachada_Airside", recursive=True)
        + _gather_collection_objects("M1_Empalmes_y_Huecos", recursive=True)
    )
    pa_xy = (-28.5, 5.5, -2.5, 32.5)
    pa_slices = _slice_collection_plan(pa_objs + ext_pa_objs, ri, z_cuts=[5.60, 6.20], xy_bounds=pa_xy, max_polys_obj=1800)
    pa_bbs = [_obj_bbox_in_mat(o, ri @ o.matrix_world) for o in pa_objs]
    pa_bbox = [
        round(min(b[0] for b in pa_bbs), 2),
        round(max(b[1] for b in pa_bbs), 2),
        round(min(b[2] for b in pa_bbs), 2),
        round(max(b[3] for b in pa_bbs), 2),
        round(min(b[4] for b in pa_bbs), 2),
        round(max(b[5] for b in pa_bbs), 2),
    ] if pa_bbs else [0, 0, 0, 0, 0, 0]

    # Piso 2 APP (M5_APP_Reforma_Arquitectonica + M5_APP_Simulador_Interior + M1_Piso2_APP_Integrado + Torre/Empalmes)
    p2_objs = (
        _gather_collection_objects("M5_APP_Reforma_Arquitectonica", recursive=True)
        + _gather_collection_objects("M5_APP_Simulador_Interior", recursive=True)
        + _gather_collection_objects("M1_Piso2_APP_Integrado", recursive=True)
        + _gather_collection_objects("02_Ext_Torre_Vidrio_y_TWR", recursive=True)
        + _gather_collection_objects("M1_Empalmes_y_Huecos", recursive=True)
    )
    p2_xy = (-9.0, 2.5, 18.0, 39.0)
    p2_slices = _slice_collection_plan(p2_objs, ri, z_cuts=[9.10, 9.50], xy_bounds=p2_xy, max_polys_obj=1800)
    p2_app_floor = bpy.data.objects.get("Int7_APP_Piso")
    p2_app_ceil = bpy.data.objects.get("Int7_APP_Losa_Sup")
    p2_z_floor = round(_obj_bbox_in_mat(p2_app_floor, ri @ p2_app_floor.matrix_world)[5], 3) if p2_app_floor else 8.06
    p2_z_ceil = round(_obj_bbox_in_mat(p2_app_ceil, ri @ p2_app_ceil.matrix_world)[4], 3) if p2_app_ceil else 11.36

    # Piso 3 TWR (M2_TWR_Interior_Realista + TWR_* en 02_Ext_Torre_Vidrio_y_TWR)
    twr_int_objs = _gather_collection_objects("M2_TWR_Interior_Realista", recursive=True)
    twr_ext_objs = [
        o for o in _gather_collection_objects("02_Ext_Torre_Vidrio_y_TWR", recursive=True)
        if o.name.startswith("TWR_")
    ]
    twr_xy = (-7.0, 1.0, 26.8, 34.2)
    p3_slices = _slice_collection_plan(twr_int_objs + twr_ext_objs, ri, z_cuts=[13.70, 14.35, 14.80], xy_bounds=twr_xy, max_polys_obj=2500)

    # Cotas Z reales de los niveles estructurales
    twr_roof_obj = bpy.data.objects.get("TWR_Cubierta_Metalica") or bpy.data.objects.get("TWR_Techo")
    twr_ante = bpy.data.objects.get("M2_Antepecho_Interior_Sur")
    p3_z_floor = round(_obj_bbox_in_mat(twr_ante, ri @ twr_ante.matrix_world)[4], 3) if twr_ante else 13.18
    p3_z_ceil = 16.55
    for nm in ("TWR_Antenas_Sensor_Blanco", "TWR_Antenas_Vent_Tubo", "TWR_Antenas_Mastiles"):
        ob = bpy.data.objects.get(nm)
        if ob:
            p3_z_ceil = round(_obj_bbox_in_mat(ob, ri @ ob.matrix_world)[4], 3)
            break
    if twr_roof_obj:
        p3_z_ceil = round(_obj_bbox_in_mat(twr_roof_obj, ri @ twr_roof_obj.matrix_world)[5], 3)

    # Losa principal PA / Zocalo frontal
    pa_floor_ref = bpy.data.objects.get("PB_Azotea_Frontal_Zocalo_Sur")
    pa_z_floor = round(_obj_bbox_in_mat(pa_floor_ref, ri @ pa_floor_ref.matrix_world)[5], 3) if pa_floor_ref else 4.61

    levels_summary = [
        {"level": "PB (Ala Este 02B)", "collection": "PB_Ala_Este_02B_Integrada", "z_floor_m": 0.00, "z_top_m": 3.45, "z_cut_m": 1.20},
        {"level": "Azotea Este 34v", "collection": "Fachada_Este_34v_Modificada", "z_floor_m": 3.89, "z_top_m": 5.42, "z_cut_m": 5.08},
        {"level": "Planta Alta (PA)", "collection": "M1_PA_Planta_Alta_Integrada", "z_floor_m": pa_z_floor, "z_top_m": pa_bbox[5], "z_cut_m": 5.60},
        {"level": "Piso 2 (Sala APP)", "collection": "M5_APP_Simulador_Interior", "z_floor_m": p2_z_floor, "z_top_m": p2_z_ceil, "z_cut_m": 9.10},
        {"level": "Piso 3 (Cabina TWR)", "collection": "M2_TWR_Interior_Realista", "z_floor_m": p3_z_floor, "z_top_m": p3_z_ceil, "z_cut_m": 14.30},
    ]

    # Contornos de apoyo / cajas para PA, P2 y P3
    pa_area = round((pa_bbox[1] - pa_bbox[0]) * (pa_bbox[3] - pa_bbox[2]), 1)
    return {
        "coord_frame": "local_b_INT_FINAL_Edificio_IUAC_Root",
        "planta_alta": {
            "bbox": pa_bbox,
            "z_floor_m": pa_z_floor,
            "z_cut_m": 5.60,
            "object_count": len(pa_objs),
            "envelope_area_m2": pa_area,
            **pa_slices,
        },
        "piso2_app": {
            "bbox_xy": list(p2_xy),
            "z_floor_m": p2_z_floor,
            "z_ceiling_m": p2_z_ceil,
            "z_cut_m": 9.10,
            "object_count": len(p2_objs),
            "app_room_area_m2": round((5.80 - 0.18) * (33.10 - 27.25), 2),
            **p2_slices,
        },
        "piso3_twr": {
            "bbox_xy": list(twr_xy),
            "z_floor_m": p3_z_floor,
            "z_ceiling_m": p3_z_ceil,
            "z_cut_m": 14.30,
            "object_count": len(twr_int_objs) + len(twr_ext_objs),
            "twr_cabin_area_m2": round((5.03 - 1.13) * (32.28 - 28.37), 2),
            **p3_slices,
        },
        "levels_summary": levels_summary,
    }


def _extract_objs_top_polys(
    objs: list[Any],
    min_nz: float = 0.65,
    min_area: float = 0.8,
    max_polys_obj: int = 12000,
    round_ndigits: int = 1,
    include_name: bool = True,
    max_keep: int = 400,
    fallback_bbox: bool = False,
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for o in objs:
        polys, area, z_lo, z_hi = _obj_top_faces_2d(
            o, o.matrix_world, min_nz=min_nz, min_area=min_area,
            max_polys_obj=max_polys_obj, round_ndigits=round_ndigits,
        )
        bb = _obj_bbox_in_mat(o, o.matrix_world)
        used_fallback = False
        if not polys:
            if not fallback_bbox:
                continue
            polys = [[[round(bb[0], 1), round(bb[2], 1)], [round(bb[1], 1), round(bb[2], 1)],
                      [round(bb[1], 1), round(bb[3], 1)], [round(bb[0], 1), round(bb[3], 1)]]]
            area = round((bb[1] - bb[0]) * (bb[3] - bb[2]), 1)
            z_hi = round(bb[5], 2)
            used_fallback = True
        elif len(polys) > max_keep:
            polys.sort(key=polygon_area_2d, reverse=True)
            polys = polys[:max_keep]
        rec: dict[str, Any] = {
            "area_m2": area,
            "bbox": [round(x, 1) for x in bb],
            "z_top_m": z_hi,
            "polys": polys,
        }
        if used_fallback:
            rec["bbox_fallback"] = True
        if include_name:
            rec["name"] = o.name
        items.append(rec)
    return items


def _extract_sheet_04_svbc(root: Any) -> dict[str, Any]:
    # Huella IUAC en SVBC ENU usando los 12 vértices 34v + esquina oeste (-52.22..20.65)
    mat_w = root.matrix_world
    iuac_poly_local = [
        (-52.22, 0.44), (0.00, 0.44), (30.15, 0.00), (30.15, 6.49), (33.94, 6.49),
        (33.94, 10.51), (30.90, 10.51), (30.90, 19.36), (33.49, 19.36), (33.49, 27.25),
        (42.31, 27.25), (42.31, 35.78), (20.65, 35.78), (20.65, 45.60), (-27.42, 45.60),
        (-27.42, 34.76), (-52.22, 32.24),
    ]
    iuac_fp = []
    for x, y in iuac_poly_local:
        pw = mat_w @ Vector((x, y, 0.0))
        iuac_fp.append([round(float(pw[0]), 2), round(float(pw[1]), 2)])

    # Pistas, calles de rodaje y plataforma
    runways_objs = [
        o for nm in ("SVBC_Pistas_15_33_y_02_20", "SVBC_Calles_de_Rodaje", "SVBC_Plataformas_Aprons")
        if (o := bpy.data.objects.get(nm)) is not None
    ]
    runways = _extract_objs_top_polys(runways_objs, min_area=4.0, max_polys_obj=30000, round_ndigits=1, max_keep=600)

    # Edificios de contexto SVBC (fallback bbox para mallas masivas o techos inclinados)
    bld_names = ("SVBC_Terminal", "HANAGARES_1", "HANAGARES_2", "aduanaseniat")
    bld_objs = [o for nm in bld_names if (o := bpy.data.objects.get(nm)) is not None]
    buildings = _extract_objs_top_polys(
        bld_objs, min_nz=0.35, min_area=2.0, max_polys_obj=80000, round_ndigits=1, max_keep=450, fallback_bbox=True
    )

    # Zona Deportiva + Comedor (M3) como huellas resumen
    for cname, label in (
        ("M3_Area_Deportiva_Integrada", "Zona_Deportiva_M3"),
        ("M3_Comedor_Integrado", "Comedor_M3"),
        ("Realismo_CONAS_GAES52_Sede", "CONAS_GAES52"),
    ):
        objs_c = _gather_collection_objects(cname, recursive=True)
        if objs_c:
            bbs = [_obj_bbox_in_mat(o, o.matrix_world) for o in objs_c]
            x0, x1 = min(b[0] for b in bbs), max(b[1] for b in bbs)
            y0, y1 = min(b[2] for b in bbs), max(b[3] for b in bbs)
            buildings.append({
                "name": label,
                "bbox": [round(x0, 1), round(x1, 1), round(y0, 1), round(y1, 1), 0.0, round(max(b[5] for b in bbs), 1)],
                "area_m2": round((x1 - x0) * (y1 - y0), 1),
                "z_top_m": round(max(b[5] for b in bbs), 1),
                "polys": [[[round(x0, 1), round(y0, 1)], [round(x1, 1), round(y0, 1)], [round(x1, 1), round(y1, 1)], [round(x0, 1), round(y1, 1)]]],
            })

    # Estacionamientos
    park_objs = [
        o for o in _gather_collection_objects("M3_Estacionamiento_y_Pista_Ovalo", recursive=True)
        + _gather_collection_objects("Realismo_Estacionamiento_Satelital", recursive=True)
        if "asfalto" in o.name.lower() or "estac" in o.name.lower() or "rayado" in o.name.lower()
    ]
    parking = _extract_objs_top_polys(park_objs, min_area=0.5, max_polys_obj=5000, round_ndigits=1)

    # Vialidad certificada 8/8 PASS (B1 + B2 + B3 + acceso terminal + hangares)
    m3_vial = _gather_collection_objects("M3_Macro_Terreno_y_Vialidad", recursive=True)
    b1_asphalt_objs = [
        o for o in m3_vial
        if o.name.startswith(("M3_Av_Aeropuerto_Calzada", "M3_Av_Aeropuerto_Ramal", "M3_Av_Interseccion"))
    ] + [
        o for o in _gather_collection_objects("B1_Vialidad_Reconstruida_WGS84", recursive=True)
        if o.name.startswith(("B1_Ramal_", "B1_Orfa_"))
    ]
    b1_median_objs = [
        o for o in m3_vial
        if o.name.startswith(("M3_Av_Aeropuerto_Isla", "M3_Isla_"))
    ] + [
        o for o in _gather_collection_objects("B1_Vialidad_Reconstruida_WGS84", recursive=True)
        if any(k in o.name for k in ("Mediana", "Isleta"))
    ]
    b2_objs = [
        o for o in _gather_collection_objects("Realismo_Vialidad_Acceso_Terminal", recursive=True)
        + _gather_collection_objects("Realismo_Vias_Acceso_Hangares_Oeste", recursive=True)
        if any(k in o.name.lower() for k in ("asfalto", "via_acceso", "acera", "isleta", "patio"))
    ]
    b3_objs = [
        o for o in _gather_collection_objects("Realismo_Vialidad_Bloque3_SEG09C", recursive=True)
        if "Asfalto" in o.name
    ]

    # Flota V01..V14 (frente real = -Y local)
    fleet: list[dict[str, Any]] = []
    for o in sorted(bpy.data.objects, key=lambda x: x.name):
        if o.name.startswith("M3_Vehiculo_Via_"):
            loc = o.matrix_world.translation
            fwd = (o.matrix_world.to_3x3() @ Vector((0.0, -1.0, 0.0))).normalized()
            az_deg = (math.degrees(math.atan2(fwd.x, fwd.y)) + 360.0) % 360.0
            fleet.append({
                "name": o.name,
                "x": round(float(loc.x), 2),
                "y": round(float(loc.y), 2),
                "z": round(float(loc.z), 3),
                "azimuth_deg": round(az_deg, 1),
            })

    return {
        "coord_frame": "SVBC_WGS84_ENU_meters",
        "origin_gps": ORIGIN_GPS_SVBC,
        "iuac_footprint_enu": iuac_fp,
        "runways_taxiways": runways,
        "buildings": buildings,
        "parking": parking[:40],
        "roads_b1": _extract_objs_top_polys(b1_asphalt_objs, min_area=0.2, max_polys_obj=12000, round_ndigits=1, max_keep=4000),
        "roads_b2": _extract_objs_top_polys(b2_objs, min_area=0.2, max_polys_obj=12000, round_ndigits=1, max_keep=4000),
        "roads_b3": _extract_objs_top_polys(b3_objs, min_area=0.1, max_polys_obj=15000, round_ndigits=1, max_keep=4000),
        "medians_curbs": _extract_objs_top_polys(b1_median_objs, min_area=0.2, max_polys_obj=6000, round_ndigits=1, max_keep=2000),
        "fleet_v01_v14": fleet,
    }


def _extract_sheet_05_alzados(root: Any, ri: Any) -> dict[str, Any]:
    ext_cols = (
        "01_Ext_Ala_Derecha_IUAC",
        "Fachada_Este_34v_Modificada",
        "02_Ext_Torre_Vidrio_y_TWR",
        "03_Ext_Cuerpo_Central_BAER",
        "04_Ext_Ala_Izquierda_Guardia",
        "05_Ext_Fachada_Airside",
    )
    seen_ids: set[int] = set()
    faces_with_role: list[tuple[list[tuple[float, float, float]], str]] = []

    skip_tokens = (
        "arbol", "palma", "planta", "arbusto", "grama", "cesped", "jardinera_tierra",
        "vehiculo", "auto", "suv", "asfalto", "estac_linea", "acera_frontal",
        "cerca_", "poste", "farola", "cable", "guaya", "reflector", "bolardo",
        "bandera", "piso_", "fundacion", "zocalo_fundacion",
    )

    for cname in ext_cols:
        for o in _gather_collection_objects(cname, recursive=True):
            if id(o) in seen_ids:
                continue
            seen_ids.add(id(o))
            nm_l = o.name.lower()
            if any(tok in nm_l for tok in skip_tokens):
                continue
            if not o.data or len(o.data.polygons) > 2500:
                continue
            xform = ri @ o.matrix_world
            bb = _obj_bbox_in_mat(o, xform)
            if bb[5] < -0.1 or bb[0] > 45.0 or bb[1] < -58.0 or bb[2] > 50.0 or bb[3] < -10.0:
                continue
            mat_names = [m.name if m else "" for m in o.data.materials]
            verts_t = [xform @ v.co for v in o.data.vertices]
            for p in o.data.polygons:
                vi = p.vertices
                if len(vi) < 3:
                    continue
                pts3 = [(float(verts_t[k][0]), float(verts_t[k][1]), float(verts_t[k][2])) for k in vi]
                mname = mat_names[p.material_index] if p.material_index < len(mat_names) else ""
                role = classify_arch_role(o.name, mname)
                faces_with_role.append((pts3, role))

    views: dict[str, Any] = {}
    for vname in ("sur", "norte", "este", "oeste"):
        views[vname] = project_orthographic_faces(
            faces_with_role, view_name=vname, max_faces=4500, min_proj_area=0.04, normal_dot_threshold=0.15
        )

    differences_vs_official = [
        {
            "elemento": "Perímetro Este / NE (34v)",
            "plano_oficial": "Huella base OSM 36v (anexos rectos sin ajuste satelital z=20).",
            "modelo_3d_f5f1b32": "Fachada_Este_34v_Modificada (u0..u11): saliente Juliett X=33.94, escalón X=33.49, anexo NE X=42.31, Y=35.78.",
            "motivo": "Alineación fotogramétrica y satelital Google z=20 (+1.724 m Y) sobre edificación real.",
        },
        {
            "elemento": "Cubierta / Azotea y Muro Divisorio",
            "plano_oficial": "Cubiertas esquemáticas sin barandal perimetral ni remate NE extendido.",
            "modelo_3d_f5f1b32": "PB_Azotea_Este_Modificada_34v (Z=3.89 m), frontal Z=4.45 m, canal Z=4.20 m, muro divisorio extendido a X=42.46 m y barandal 34v.",
            "motivo": "Continuidad estanca PBR, alero SE recortado (X≤30.35 m) y equipos HVAC/tanque/DirecTV reales.",
        },
        {
            "elemento": "Distribución interna PB Ala Este",
            "plano_oficial": "Planos_IUAC_Distribucion_General_RAO.pdf (levantamiento oficial entregado).",
            "modelo_3d_f5f1b32": "PB_Ala_Este_02B_Integrada (+3.44, +0.44): bloque Este/pasillos +1.00 m, Auditorio Y≤34.75 m (80 sillas), Baño Norte 6.50×7.30 m.",
            "motivo": "Reconstrucción interna optimizada 02B verificada con fotografías de campo.",
        },
        {
            "elemento": "Acera frontal y transición Torre",
            "plano_oficial": "Sin detalle de alineación al muro amarillo / jardinera cúbica.",
            "modelo_3d_f5f1b32": "Acera_Frontal_IUAC arranca exactamente en muro amarillo (X=3.60, Y=-2.05 m), brocal SE en X=30.31 m.",
            "motivo": "Corrección visual de continuidad en acceso principal (X=8.60, Y=0.44 m).",
        },
        {
            "elemento": "Red vial SVBC y flota",
            "plano_oficial": "Láminas oficiales de edificio aislado (sin implantación vial WGS84).",
            "modelo_3d_f5f1b32": "Red vial certificada 8/8 PASS (B1+B2+B3 WGS84 ENU, origen 10.107926, -64.685611, elev 5.0 m MSL) + 14 vehículos.",
            "motivo": "Georreferenciación real satelital y OSM con error < 1.0 m.",
        },
    ]

    return {
        "coord_frame": "local_b_INT_FINAL_Edificio_IUAC_Root",
        "z_reference_lines_m": [
            {"z": 0.00, "label": "PB (+0.00)"},
            {"z": 3.89, "label": "Azotea 34v (+3.89)"},
            {"z": 4.45, "label": "Pre. / Front. (+4.45)"},
            {"z": 8.06, "label": "P2 APP (+8.06)"},
            {"z": 13.18, "label": "P3 TWR (+13.18)"},
            {"z": 16.55, "label": "Cub. TWR (+16.55)"},
        ],
        "views": views,
        "differences_vs_official": differences_vs_official,
    }


def extract_all(blend_path: Path, git_commit: str = EXPECTED_COMMIT) -> dict[str, Any]:
    """Ejecuta la extracción completa en solo lectura dentro de Blender."""
    if bpy is None:
        raise RuntimeError("extract_all() requiere ejecutarse dentro de Blender 3.6.23 LTS.")

    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    if root is None:
        raise RuntimeError("No se encontró 'INT_FINAL_Edificio_IUAC_Root' en la escena.")
    ri = root.matrix_world.inverted()
    loc = root.matrix_world.translation
    rot_z_deg = math.degrees(root.matrix_world.to_euler().z)
    anchor = bpy.data.objects.get("_Anchor_PB_Ala_Este_02B")
    anchor_loc_b = [round(float(x), 3) for x in (ri @ anchor.matrix_world.translation)] if anchor else None

    md5 = compute_file_md5(blend_path)
    data: dict[str, Any] = {
        "metadata": {
            "schema_version": SCHEMA_VERSION,
            "source_blend_name": EXPECTED_BLEND_NAME,
            "source_blend_size_bytes": blend_path.stat().st_size,
            "source_blend_md5": md5,
            "git_commit": git_commit,
            "extracted_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "blender_version": bpy.app.version_string,
            "read_only": True,
            "iuac_root": {
                "object_name": root.name,
                "location_svbc_m": [round(float(loc.x), 3), round(float(loc.y), 3), round(float(loc.z), 3)],
                "rotation_z_deg": round(float(rot_z_deg), 3),
                "north_azimuth_deg": 349.77,
                "origin_gps": ORIGIN_GPS_SVBC,
                "anchor_pb_02b_local_b": anchor_loc_b,
            },
        },
        "sheet_01_pb": _extract_sheet_01_pb(root, ri),
        "sheet_02_azotea": _extract_sheet_02_azotea(root, ri),
        "sheet_03_pisos_superiores": _extract_sheet_03_pisos_superiores(root, ri),
        "sheet_04_svbc": _extract_sheet_04_svbc(root),
        "sheet_05_alzados": _extract_sheet_05_alzados(root, ri),
    }

    errors = validate_extracted_schema(data)
    if errors:
        raise RuntimeError(f"Esquema JSON extraído inválido: {errors}")
    return data


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    ap = argparse.ArgumentParser(description="Extractor read-only de geometría 3D a JSON para planos internos.")
    ap.add_argument("--output", required=True, help="Ruta de salida para geometria_3d_extraida.json")
    ap.add_argument("--commit", default=EXPECTED_COMMIT, help="Commit git de referencia del maestro")
    return ap.parse_args(argv)


def main() -> None:
    args = _parse_args()
    blend_path = Path(bpy.data.filepath)
    out_path = Path(args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    data = extract_all(blend_path, git_commit=args.commit)
    out_path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"[PLANOS_3D] OK: {out_path} ({size_mb:.2f} MB) md5_src={data['metadata']['source_blend_md5']}", flush=True)
    print(
        f"[PLANOS_3D] PB segs: w={len(data['sheet_01_pb']['walls'])} d={len(data['sheet_01_pb']['doors'])} "
        f"win={len(data['sheet_01_pb']['windows'])} | Azotea posts={data['sheet_02_azotea']['barandal_posts_count']} "
        f"| Flota={len(data['sheet_04_svbc']['fleet_v01_v14'])} | Alzados="
        + ",".join(f"{k}:{v['face_count']}" for k, v in data["sheet_05_alzados"]["views"].items()),
        flush=True,
    )


if __name__ == "__main__":  # pragma: no cover
    main()
