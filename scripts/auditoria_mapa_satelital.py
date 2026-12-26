"""
scripts/auditoria_mapa_satelital.py

Auditoría espacial 100% fiel y de SOLO LECTURA de `09_MAESTRO_REALISMO.blend`
para generar el Mapa Satelital Interactivo JS (`auditoria_mapa_satelital/`).

Etapa 1 (--blender-extract <tmp_json>):
  Corre dentro de Blender 3.6.23 LTS en modo headless sobre
  `09_MAESTRO_REALISMO.blend` (nunca modifica el archivo). Calcula la matriz
  mundo REAL recorriendo la cadena de padres (`parent.matrix_world @ matrix_local`)
  para no caer en `matrix_world` obsoletos de colecciones ocultas (ej.
  `M2_Sim_Estado_SIMULADOR`). Extrae geometría proyectada fiel (caras 2D,
  segmentos verticales, OBB rotado de 8 esquinas o grillas adaptativas para
  mallas densas/nubes Geometry Nodes) — nunca AABBs inflados.

Etapa 2 (Python del sistema con numpy/shapely/PIL):
  Reconstruye polígonos/multipolígonos exactos con `shapely.unary_union`,
  clasifica el 100% de los objetos en módulos y sub-zonas reales, detecta
  colisiones 3D volumétricas, riesgo de Z-fighting y solapes 2D verticales
  usando `STRtree`, captura anomalías (huérfanos M6 en (0,0), matrices
  obsoletas en M2_Sim_Estado_SIMULADOR, objetos ocultos legacy), inventaría
  `.blend` y scripts `.py` reales en disco, genera overlays WebP calibrados
  (z19/z18) y exporta `audit_data.json` + `audit_data.js`.

Uso:
  python scripts/auditoria_mapa_satelital.py
  python scripts/auditoria_mapa_satelital.py --skip-blender
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

# ==============================================================================
# RUTAS Y CONSTANTES GEODÉSICAS VERIFICADAS
# ==============================================================================
PROJECT_ROOT = Path(__file__).resolve().parents[1]
BLENDER_EXE = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")
DEFAULT_BLEND = Path(r"G:\Mi unidad\Planos IUAC\escenas\trabajo\00_realismo\09_MAESTRO_REALISMO.blend")
G_DRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")

OUT_DIR = PROJECT_ROOT / "auditoria_mapa_satelital"
DATA_DIR = OUT_DIR / "data"
ASSETS_DIR = OUT_DIR / "assets"
RAW_DUMP_PATH = DATA_DIR / "_raw_blender_dump.json"

ORTHO_Z19_PNG = G_DRIVE_ROOT / "escenas" / "assets" / "textures" / "m4_svbc" / "svbc_iuac_ortho_z19_4k.png"
ORTHO_Z19_JSON = G_DRIVE_ROOT / "escenas" / "assets" / "textures" / "m4_svbc" / "svbc_iuac_ortho_z19_bounds.json"
ORTHO_Z18_PNG = G_DRIVE_ROOT / "escenas" / "assets" / "textures" / "m4_svbc" / "svbc_iuac_ortho_z18_4k.png"
ORTHO_Z18_JSON = G_DRIVE_ROOT / "escenas" / "assets" / "textures" / "m4_svbc" / "svbc_iuac_ortho_z18_bounds.json"

CATALOGO_JSON = PROJECT_ROOT / "04_Trabajo en equipo" / "catalogo_nombres_claros.json"
ANALISIS_M3_JSON = PROJECT_ROOT / "04_Trabajo en equipo" / "M3_Macro_Zona_Deportiva_Comedor" / "analisis_espacial_m3.json"
CALIB_INT_FINAL_JSON = PROJECT_ROOT / "04_Trabajo en equipo" / "00_Integracion_Final" / "calibracion_int_final.json"

# WGS84 idéntico a scripts/modulos/m4_ecosistema_svbc/generar_assets_m4.py
ORIGIN_LAT = 10.107926
ORIGIN_LON = -64.685611
_WGS84_A = 6378137.0
_WGS84_E2 = 0.00669437999014

# Transformación Edificio Fachada360/INT_A -> SVBC (calibracion_int_final.json)
INTA_LOC_X = -47.14
INTA_LOC_Y = 16.39
INTA_LOC_Z = 0.105
INTA_ROT_Z_DEG = 100.217


def _radii(origin_lat: float = ORIGIN_LAT) -> tuple[float, float]:
    phi0 = math.radians(origin_lat)
    s = math.sin(phi0)
    r_n = _WGS84_A / math.sqrt(1.0 - _WGS84_E2 * s * s)
    r_m = _WGS84_A * (1.0 - _WGS84_E2) / ((1.0 - _WGS84_E2 * s * s) ** 1.5)
    return r_n, r_m


_R_N, _R_M = _radii(ORIGIN_LAT)
_COS_PHI0 = math.cos(math.radians(ORIGIN_LAT))


def xy_to_latlon(x_m: float, y_m: float) -> tuple[float, float]:
    lat = ORIGIN_LAT + math.degrees(y_m / _R_M)
    lon = ORIGIN_LON + math.degrees(x_m / (_R_N * _COS_PHI0))
    return lat, lon


def inta_local_to_svbc(lx: float, ly: float) -> tuple[float, float]:
    rad = math.radians(INTA_ROT_Z_DEG)
    c, s = math.cos(rad), math.sin(rad)
    return INTA_LOC_X + lx * c - ly * s, INTA_LOC_Y + lx * s + ly * c


# ==============================================================================
# ETAPA 1 — EXTRACTOR DENTRO DE BLENDER 3.6.23 LTS (100% SOLO LECTURA)
# ==============================================================================
def run_blender_extract(out_json_path: str) -> None:
    import bpy
    import numpy as np
    from mathutils import Matrix, Vector

    scene = bpy.context.scene

    # Mapa de colecciones: ruta, si algún ancestro está oculto, profundidad
    col_info: dict[str, dict[str, Any]] = {}

    def walk_cols(col: Any, path: list[str], anc_hidden: bool, depth: int) -> None:
        cur_hidden = anc_hidden or bool(col.hide_viewport) or bool(col.hide_render)
        cur_path = path + [col.name]
        col_info[col.name] = {
            "path": "/".join(cur_path[1:]) if len(cur_path) > 1 else col.name,
            "hidden": cur_hidden,
            "hide_viewport": bool(col.hide_viewport),
            "hide_render": bool(col.hide_render),
            "depth": depth,
        }
        for ch in col.children:
            walk_cols(ch, cur_path, cur_hidden, depth + 1)

    walk_cols(scene.collection, [], False, 0)

    # Caché de matriz mundo real (recorre ancestros con matrix_local)
    mw_cache: dict[str, Matrix] = {}

    def true_world_matrix(obj: Any) -> Matrix:
        nm = obj.name
        if nm in mw_cache:
            return mw_cache[nm]
        if obj.parent is None:
            m = obj.matrix_basis.copy()
        else:
            m = true_world_matrix(obj.parent) @ obj.matrix_parent_inverse @ obj.matrix_basis
        mw_cache[nm] = m
        return m

    # Caché de bounding corners de instance_collection (espacio local de colección)
    inst_col_bbox_cache: dict[str, list[list[float]] | None] = {}

    def get_inst_col_corners(col: Any) -> list[list[float]] | None:
        if col.name in inst_col_bbox_cache:
            return inst_col_bbox_cache[col.name]
        xs, ys, zs = [], [], []
        stack = [(col, Matrix.Identity(4))]
        visited = 0
        while stack and visited < 500:
            c, base_m = stack.pop()
            visited += 1
            for o in c.objects:
                if o.type == "MESH" and o.data and len(o.data.vertices) > 0:
                    om = base_m @ o.matrix_local
                    for corner in o.bound_box:
                        p = om @ Vector(corner)
                        xs.append(p.x)
                        ys.append(p.y)
                        zs.append(p.z)
                elif o.type == "EMPTY" and o.instance_collection is not None:
                    stack.append((o.instance_collection, base_m @ o.matrix_local))
            for ch in c.children:
                stack.append((ch, base_m))
        if not xs:
            inst_col_bbox_cache[col.name] = None
            return None
        x0, x1 = min(xs), max(xs)
        y0, y1 = min(ys), max(ys)
        z0, z1 = min(zs), max(zs)
        corners = [
            [x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
            [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1],
        ]
        inst_col_bbox_cache[col.name] = corners
        return corners

    def is_scatter_name(name: str) -> bool:
        return any(tok in name for tok in ("_Pts", "Grama3D_Puntos", "DepVeg_", "ParcheOeste_", "Veg_EsteTec_", "Veg_AnexoOeste_", "Vegetacion_"))

    def mat_to_np(m: Matrix) -> tuple[np.ndarray, np.ndarray]:
        arr = np.array(m, dtype=np.float64)
        return arr[:3, :3], arr[:3, 3]

    def obb_pts_from_corners(corners_local: list[list[float]], m: Matrix) -> tuple[list[list[float]], float, float]:
        pts = [m @ Vector(c) for c in corners_local]
        pts2d = [[round(float(p.x), 3), round(float(p.y), 3)] for p in pts]
        zs = [float(p.z) for p in pts]
        return pts2d, round(min(zs), 3), round(max(zs), 3)

    extracted: list[dict[str, Any]] = []
    skipped_types: Counter[str] = Counter()
    non_inst_empties = 0
    zero_vert_meshes = 0

    for obj in scene.objects:
        otype = obj.type
        if otype in ("CAMERA", "LIGHT", "LIGHT_PROBE", "SPEAKER", "ARMATURE", "LATTICE"):
            skipped_types[otype] += 1
            continue
        if otype not in ("MESH", "EMPTY", "CURVE", "FONT"):
            skipped_types[otype] += 1
            continue

        # Elegir colección más específica (mayor depth en el árbol)
        ucols = [c.name for c in obj.users_collection if c.name in col_info]
        if ucols:
            col_name = max(ucols, key=lambda n: col_info[n]["depth"])
            cinfo = col_info[col_name]
            col_path = cinfo["path"]
            col_hidden = all(col_info[n]["hidden"] for n in ucols)
        else:
            col_name = "Scene Collection"
            col_path = "Scene Collection"
            col_hidden = False

        obj_hidden = bool(obj.hide_viewport or obj.hide_render)
        visible = (not obj_hidden) and (not col_hidden)

        if otype == "EMPTY" and obj.instance_collection is None:
            non_inst_empties += 1
            continue

        tm = true_world_matrix(obj)
        raw_t = obj.matrix_world.translation
        true_t = tm.translation
        stale_delta = (raw_t - true_t).length
        stale_mw = bool(stale_delta > 0.05)

        raw_mw_bbox = None
        if stale_mw:
            if otype == "EMPTY" and obj.instance_collection is not None:
                c_loc = get_inst_col_corners(obj.instance_collection)
                pts_r = [obj.matrix_world @ Vector(c) for c in (c_loc or [[0, 0, 0]])]
            else:
                pts_r = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
            raw_mw_bbox = [
                round(min(p.x for p in pts_r), 2),
                round(max(p.x for p in pts_r), 2),
                round(min(p.y for p in pts_r), 2),
                round(max(p.y for p in pts_r), 2),
                round(min(p.z for p in pts_r), 2),
                round(max(p.z for p in pts_r), 2),
            ]

        cprops: dict[str, Any] = {}
        for k in ("m1_room", "m1_wing", "m1_src_col", "m1_role", "m5_group", "m6_v2", "iuac_dp_orig_tpl"):
            if k in obj:
                v = obj[k]
                cprops[k] = str(v) if not isinstance(v, (int, float, bool)) else v

        rec: dict[str, Any] = {
            "name": obj.name,
            "type": otype,
            "col": col_name,
            "col_path": col_path,
            "parent": obj.parent.name if obj.parent else None,
            "visible": visible,
            "obj_hidden": obj_hidden,
            "col_hidden": col_hidden,
            "stale_mw": stale_mw,
            "stale_delta_m": round(float(stale_delta), 3) if stale_mw else 0.0,
            "raw_mw_bbox": raw_mw_bbox,
            "props": cprops,
            "verts": 0,
            "polys": 0,
        }

        if otype == "EMPTY":
            c_loc = get_inst_col_corners(obj.instance_collection)
            rec["inst_col"] = obj.instance_collection.name
            if c_loc is None:
                rec["kind"] = "point"
                rec["pt"] = [round(float(true_t.x), 3), round(float(true_t.y), 3)]
                rec["z_min"] = round(float(true_t.z), 3)
                rec["z_max"] = round(float(true_t.z), 3)
            else:
                pts2d, z0, z1 = obb_pts_from_corners(c_loc, tm)
                rec["kind"] = "inst_empty"
                rec["pts"] = pts2d
                rec["z_min"] = z0
                rec["z_max"] = z1
            extracted.append(rec)
            continue

        if otype in ("CURVE", "FONT"):
            corners = [list(c) for c in obj.bound_box]
            pts2d, z0, z1 = obb_pts_from_corners(corners, tm)
            rec["kind"] = "obb_8"
            rec["pts"] = pts2d
            rec["z_min"] = z0
            rec["z_max"] = z1
            extracted.append(rec)
            continue

        # MESH
        me = obj.data
        if me is None or len(me.vertices) == 0:
            zero_vert_meshes += 1
            continue

        n_verts = len(me.vertices)
        n_polys = len(me.polygons)
        rec["verts"] = n_verts
        rec["polys"] = n_polys

        R, t = mat_to_np(tm)
        co = np.empty(n_verts * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3).astype(np.float64)
        w = co @ R.T + t

        x0, y0, z0 = w.min(axis=0)
        x1, y1, z1 = w.max(axis=0)
        dx = float(x1 - x0)
        dy = float(y1 - y0)
        diag = math.hypot(dx, dy)
        area_bb = dx * dy
        rec["z_min"] = round(float(z0), 3)
        rec["z_max"] = round(float(z1), 3)

        is_scatter = (n_polys == 0) or (is_scatter_name(obj.name) and n_polys < n_verts)

        if is_scatter:
            # Agrupamiento en celdas de grilla adaptativa según escala real
            if "Ent50k_" in obj.name or diag > 3000.0:
                cell = 200.0
            elif diag > 600.0:
                cell = 8.0
            elif diag > 120.0:
                cell = 3.0
            else:
                cell = 1.5
            gx = np.floor(w[:, 0] / cell).astype(np.int64)
            gy = np.floor(w[:, 1] / cell).astype(np.int64)
            cells = np.unique(np.stack([gx, gy], axis=1), axis=0)
            # Limitar celdas extremas para JSON ligero manteniendo silueta
            if len(cells) > 3500:
                step = int(math.ceil(len(cells) / 3500))
                cells = cells[::step]
            rec["kind"] = "scatter_grid"
            rec["cell"] = cell
            rec["cells"] = cells.tolist()
            extracted.append(rec)
            continue

        if diag <= 6.0 and area_bb <= 16.0:
            corners = [list(c) for c in obj.bound_box]
            pts2d, _, _ = obb_pts_from_corners(corners, tm)
            rec["kind"] = "obb_8"
            rec["pts"] = pts2d
            extracted.append(rec)
            continue

        # Malla grande / cóncava / multi-isla / vial / edificio
        if n_polys <= 4500:
            faces_out: list[list[list[float]]] = []
            segs_out: list[list[list[float]]] = []
            # Usar numpy para velocidad
            xy = w[:, :2]
            for poly in me.polygons:
                vi = poly.vertices
                m_v = len(vi)
                if m_v < 3:
                    continue
                pts = xy[list(vi)]
                # Shoelace area 2D
                px = pts[:, 0]
                py = pts[:, 1]
                a2 = abs(float(np.dot(px, np.roll(py, -1)) - np.dot(py, np.roll(px, -1)))) * 0.5
                if a2 < 0.0025:
                    # Cara vertical o muy delgada -> segmento 2D principal
                    span_x = float(px.max() - px.min())
                    span_y = float(py.max() - py.min())
                    if span_x >= span_y and span_x > 0.02:
                        i0 = int(px.argmin())
                        i1 = int(px.argmax())
                        segs_out.append([
                            [round(float(px[i0]), 2), round(float(py[i0]), 2)],
                            [round(float(px[i1]), 2), round(float(py[i1]), 2)],
                        ])
                    elif span_y > 0.02:
                        i0 = int(py.argmin())
                        i1 = int(py.argmax())
                        segs_out.append([
                            [round(float(px[i0]), 2), round(float(py[i0]), 2)],
                            [round(float(px[i1]), 2), round(float(py[i1]), 2)],
                        ])
                else:
                    # Si la cara tiene muchos vértices, mantener fiel redondeado a 1 cm
                    faces_out.append([[round(float(p[0]), 2), round(float(p[1]), 2)] for p in pts])
            # Deduplicar segmentos idénticos
            if segs_out:
                seen_s = set()
                uniq_s = []
                for s in segs_out:
                    key = (s[0][0], s[0][1], s[1][0], s[1][1]) if tuple(s[0]) <= tuple(s[1]) else (s[1][0], s[1][1], s[0][0], s[0][1])
                    if key not in seen_s:
                        seen_s.add(key)
                        uniq_s.append(s)
                segs_out = uniq_s
            rec["kind"] = "mesh_faces"
            rec["faces"] = faces_out
            if segs_out:
                rec["segs"] = segs_out
            extracted.append(rec)
            continue

        # Malla densa (> 4500 polys): grilla adaptativa sobre vértices + centroides + caras grandes
        if diag > 5000.0:
            cell = max(100.0, diag / 90.0)
        elif diag > 800.0:
            cell = max(6.0, diag / 130.0)
        elif diag > 120.0:
            cell = max(1.5, diag / 130.0)
        else:
            cell = max(0.5, diag / 100.0)

        gx = np.floor(w[:, 0] / cell).astype(np.int64)
        gy = np.floor(w[:, 1] / cell).astype(np.int64)
        cells_list = [np.unique(np.stack([gx, gy], axis=1), axis=0)]

        # Si hay caras muy grandes respecto a cell, añadirlas como faces exactas
        big_faces: list[list[list[float]]] = []
        xy = w[:, :2]
        # Sample centers in batches if huge
        if n_polys <= 40000:
            for poly in me.polygons:
                vi = list(poly.vertices)
                if len(vi) < 3:
                    continue
                pts = xy[vi]
                px = pts[:, 0]
                py = pts[:, 1]
                sx = float(px.max() - px.min())
                sy = float(py.max() - py.min())
                if sx > cell * 1.8 or sy > cell * 1.8:
                    a2 = abs(float(np.dot(px, np.roll(py, -1)) - np.dot(py, np.roll(px, -1)))) * 0.5
                    if a2 >= max(0.5, cell * cell * 0.25) and len(big_faces) < 1200:
                        big_faces.append([[round(float(p[0]), 2), round(float(p[1]), 2)] for p in pts])
                    else:
                        cx = int(math.floor(float(px.mean()) / cell))
                        cy = int(math.floor(float(py.mean()) / cell))
                        cells_list.append(np.array([[cx, cy]], dtype=np.int64))

        all_cells = np.unique(np.vstack(cells_list), axis=0)
        if len(all_cells) > 5000:
            # Engrosar cell x2 si salió muy grande
            cell2 = cell * 2.0
            c_xy = (all_cells.astype(np.float64) + 0.5) * cell
            all_cells = np.unique(np.floor(c_xy / cell2).astype(np.int64), axis=0)
            cell = cell2
        rec["kind"] = "mesh_grid"
        rec["cell"] = round(float(cell), 3)
        rec["cells"] = all_cells.tolist()
        if big_faces:
            rec["faces"] = big_faces
        extracted.append(rec)

    payload = {
        "blend_path": bpy.data.filepath,
        "blender_version": list(bpy.app.version),
        "total_scene_objects": len(scene.objects),
        "extracted_count": len(extracted),
        "non_inst_empties": non_inst_empties,
        "zero_vert_meshes": zero_vert_meshes,
        "skipped_types": dict(skipped_types),
        "collections": col_info,
        "objects": extracted,
    }
    out_p = Path(out_json_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(
        f"[BLENDER EXTRACT OK] scene_objs={len(scene.objects)} extracted={len(extracted)} "
        f"empties={non_inst_empties} zero_v={zero_vert_meshes} skipped={dict(skipped_types)} "
        f"size_mb={out_p.stat().st_size / (1024*1024):.2f}"
    )


# ==============================================================================
# ETAPA 2 — TAXONOMÍA, SHAPELY, COLISIONES, INVENTARIO Y EXPORTACIÓN JS
# ==============================================================================
MODULE_META: dict[str, dict[str, str]] = {
    "M4": {
        "id": "M4",
        "label": "M4 · Aeropuerto SVBC (Pistas, Hangares, SENIAT)",
        "short": "M4 SVBC",
        "color": "#38bdf8",
        "desc": "Base FSX + ecosistema aeroportuario SVBC: pistas, plataformas, hangares, SENIAT, aeronaves y vegetación prioritaria.",
    },
    "M1": {
        "id": "M1",
        "label": "M1 · Edificio IUAC (Fachada 360° y Planta Alta)",
        "short": "M1 Fachada/PA",
        "color": "#a78bfa",
        "desc": "Envolvente exterior 360°, recorrido interior aeropuerto, Planta Alta (11 recintos), Piso 2 Baño/Mirador y empalmes.",
    },
    "M6": {
        "id": "M6",
        "label": "M6 · Planta Baja RAO (Ala Este)",
        "short": "M6 PB RAO",
        "color": "#fb923c",
        "desc": "Planta Baja Ala Este (RAO), auditoría V2 de salones/recepción/baños y objetos huérfanos detectados.",
    },
    "M5": {
        "id": "M5",
        "label": "M5 · Simulador APP (Piso 2)",
        "short": "M5 APP P2",
        "color": "#2dd4bf",
        "desc": "Reforma arquitectónica sin ventana e interior completo del Simulador de Aproximación APP/TRACON.",
    },
    "M2": {
        "id": "M2",
        "label": "M2 · Torre de Control TWR (Piso 3)",
        "short": "M2 TWR P3",
        "color": "#f472b6",
        "desc": "Cabina dual REAL / SIMULADOR 360° de la Torre de Control en Piso 3.",
    },
    "M3": {
        "id": "M3",
        "label": "M3 · Macro-Zona Deportiva y Comedor",
        "short": "M3 Deportiva/Comedor",
        "color": "#4ade80",
        "desc": "Cancha FIBA, Comedor IUAC, estacionamiento, FoodKart 3D, galería comercial, Av. Aeropuerto y galpones.",
    },
    "INT_B": {
        "id": "INT_B",
        "label": "INT_B / INT_FINAL · Integración y Zona Este",
        "short": "INT_B / Final",
        "color": "#facc15",
        "desc": "Elevación 3D satelital de Zona Este (Aero*, Drapcom, SENIATE, contenedores), zócalo de fundación del edificio y empalmes.",
    },
    "09R": {
        "id": "09R",
        "label": "09R · Parches y Entorno de Realismo",
        "short": "09R Realismo",
        "color": "#c084fc",
        "desc": "22 colecciones `Realismo_*`: grama 3D, Bismarckia, cerca perimetral, garita NE, pantano, estacionamiento satelital, anexo, CONAS 52 y entorno 50 km.",
    },
    "REF": {
        "id": "REF",
        "label": "Referencias 2D / Contratos JSON",
        "short": "Ref 2D/JSON",
        "color": "#94a3b8",
        "desc": "Capas de referencia (no generan colisiones): 20 recintos de `rao_3d_spec.py` y contrato `analisis_espacial_m3.json`.",
    },
    "OCULTOS": {
        "id": "OCULTOS",
        "label": "Ocultos / Legacy (Desactivados)",
        "short": "Ocultos/Legacy",
        "color": "#64748b",
        "desc": "Objetos desactivados en 09R (`Terminal_2` FSX, 90 primitivas `M3_FK_Cont_*`, 11 artefactos `#0d`, ocultos en M6/M1/M4).",
    },
}

# Blends principales que se referencian en sub-zonas
BLEND_KEYS = {
    "09R": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\00_realismo\09_MAESTRO_REALISMO.blend",
    "09R_NC": r"G:\Mi unidad\Planos IUAC\01_Entregables y Finales\Escenas_3D_Nombres_Claros\09R_MAESTRO_REALISMO_SVBC_y_IUAC.blend",
    "INT_FINAL": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\00_integracion_final\escena_maestra_svbc_iuac_completa.blend",
    "INT_FINAL_L": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\00_integracion_final\escena_maestra_svbc_iuac_linked.blend",
    "INT_A": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\00_integracion_final\escena_edificio_iuac_m1_m2.blend",
    "INT_B": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\00_integracion_final\escena_mapa_svbc_m3_m4.blend",
    "M1": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\M1_ensamblaje_edificio\escena_edificio_completo_m1.blend",
    "M2": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\M2_torre_control_twr\escena_twr_interior_m2.blend",
    "M2_BASE": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\M2_torre_control_twr\base_clonada_twr_piso3.blend",
    "M3": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\M3_macro_zona_deportiva\escena_macro_zona_deportiva_m3.blend",
    "M4": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\M4_ecosistema_svbc\escena_aeropuerto_svbc_m4.blend",
    "M5": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\M5_simulador_app_piso2\escena_app_simulador_m5.blend",
    "M5_BASE": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\M5_simulador_app_piso2\base_clonada_app_piso2.blend",
    "M6": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\M6_auditoria_rao_pb\escena_rao_pb_m6.blend",
    "M6_E": r"G:\Mi unidad\Planos IUAC\escenas\trabajo\00_realismo\02_M6_PB_RAO_ESTANDAR.blend",
    "BASE_SVBC": str(PROJECT_ROOT / "escenas" / "escena_aeropuerto_svbc.blend"),
    "BASE_FACH": str(PROJECT_ROOT / "escenas" / "escena_fachada_360.blend"),
    "BASE_PA": str(PROJECT_ROOT / "escenas" / "planta_alta_colab.blend"),
    "BASE_PB": str(PROJECT_ROOT / "escenas" / "escena_ala_este_planta_baja.blend"),
    "BASE_DEP": str(PROJECT_ROOT / "escenas" / "escena_area_deportiva_colab.blend"),
    "BASE_COM": str(PROJECT_ROOT / "escenas" / "escena_comedor.blend"),
}

# Mapeo de colecciones Realismo_* a scripts exactos de scripts/realismo/
REALISMO_SCRIPTS_MAP: dict[str, tuple[str, list[str], str, bool]] = {
    "Realismo_Grama_3D_PolyHaven": (
        "Grama 3D Poly Haven (43k pts)",
        ["scripts/realismo/aplicar_grama_3d_polyhaven.py", "scripts/realismo/mejorar_densidad_grama_3d.py", "scripts/realismo/pulir_portada_islas_bismarckia_suv.py"],
        "terreno",
        False,
    ),
    "Realismo_Palmas_Bismarckia": (
        "Palmeras Bismarckia nobilis (13)",
        ["scripts/realismo/aplicar_bismarckia_y_suelo_natural.py", "scripts/realismo/pulir_portada_islas_bismarckia_suv.py", "scripts/realismo/agregar_acera_isla_bismarckia.py"],
        "exterior",
        False,
    ),
    "Realismo_Postes_Aeropuerto": (
        "Postes y Luminarias Aeropuerto (45)",
        ["scripts/realismo/aplicar_lookdev_postes_y_correcciones.py"],
        "exterior",
        False,
    ),
    "Realismo_Horizonte_SVBC": (
        "Horizonte, Satélite 48 km y Cerros DEM",
        ["scripts/realismo/aplicar_horizonte_natural_svbc.py", "scripts/realismo/aplicar_topografia_real_svbc.py", "scripts/realismo/aplicar_cerros_blenderkit_y_satelite.py"],
        "macro",
        True,
    ),
    "Realismo_Canal_Pantanoso_SVBC": (
        "Canal Pantanoso Hangares",
        ["scripts/realismo/aplicar_suelo_pantanoso_hangares.py", "scripts/realismo/aplicar_realismo_hangares_pantano_y_garita.py"],
        "terreno",
        False,
    ),
    "Realismo_Edif_Anexo_SVBC": (
        "Edificio Anexo / Subestación SVBC (50×29 m)",
        ["scripts/realismo/aplicar_ajustes_aerea_4zonas.py", "scripts/realismo/sustituir_palmeras_date_palm_svbc.py"],
        "exterior",
        False,
    ),
    "Realismo_Suelo_Terroso_Oeste": (
        "Suelo Terroso y Sabana Oeste",
        ["scripts/realismo/aplicar_ajustes_aerea_4zonas.py"],
        "terreno",
        False,
    ),
    "Realismo_Empalme_Cerca_MiniPlaza": (
        "Empalme Cerca Mini-Plaza",
        ["scripts/realismo/aplicar_ajustes_aerea_4zonas.py"],
        "exterior",
        False,
    ),
    "Realismo_Estacionamiento_Satelital": (
        "Estacionamiento Satelital (Rayado/Topes)",
        ["scripts/realismo/aplicar_asfalto_y_autos_estacionamiento.py", "scripts/realismo/corregir_estacionamiento_satelital.py", "scripts/realismo/corregir_3_anotaciones_aerea_06.py"],
        "terreno",
        False,
    ),
    "Realismo_Cerca_Perimetral_Hangares": (
        "Cerca Perimetral Hangares y Portón Airside",
        ["scripts/realismo/construir_cerca_perimetral_hangares.py"],
        "exterior",
        False,
    ),
    "Realismo_Garita_y_Paso_Airside_NE": (
        "Garita Principal y Paso Airside NE",
        ["scripts/realismo/aplicar_realismo_hangares_pantano_y_garita.py"],
        "exterior",
        False,
    ),
    "Realismo_Vias_Acceso_Hangares_Oeste": (
        "Vías Acceso Hangares Oeste",
        ["scripts/realismo/corregir_3_anotaciones_aerea_06.py", "scripts/realismo/reparar_vialidad_y_accesos_svbc.py"],
        "terreno",
        False,
    ),
    "Realismo_Vialidad_Acceso_Terminal": (
        "Vialidad Acceso Terminal e Isleta",
        ["scripts/realismo/reparar_vialidad_y_accesos_svbc.py", "scripts/realismo/agregar_acera_isla_bismarckia.py"],
        "terreno",
        False,
    ),
    "Realismo_Terreno_Modulos_Tecnicos_Este": (
        "Terreno Módulos Técnicos Este",
        ["scripts/realismo/corregir_3_anotaciones_aerea_06.py"],
        "terreno",
        False,
    ),
    "Realismo_Hangares_Extra_y_CONAS": (
        "Hangares Extra (+20 Aviones, Oficinas, Carport GNB)",
        ["scripts/realismo/mejorar_hangares_norte_y_conas.py", "scripts/realismo/generar_texturas_senaletica_pil.py"],
        "exterior",
        False,
    ),
    "Realismo_Mezcla_Verde_Parche_Oeste": (
        "Mezcla Orgánica Parche Oeste",
        ["scripts/realismo/mezclar_parche_marron_con_verde.py"],
        "terreno",
        False,
    ),
    "Realismo_Entorno_50km": (
        "Entorno Urbano y Bosques 50 km",
        ["scripts/realismo/construir_entorno_urbano_y_bosques_50km.py", "scripts/realismo/sustituir_palmeras_date_palm_svbc.py"],
        "macro",
        True,
    ),
    "Realismo_CONAS_GAES52_Sede": (
        "Sede CONAS - GAES 52 (Nueva Barcelona)",
        ["scripts/realismo/construir_entorno_urbano_y_bosques_50km.py", "scripts/realismo/generar_texturas_senaletica_pil.py"],
        "macro",
        False,
    ),
    "Realismo_Compuesto_Orfa_SO": (
        "Compuesto Reubicado Orfa SO (Patio/Muro)",
        ["scripts/realismo/corregir_zona_orfa_y_suelo_anexo_06.py"],
        "exterior",
        False,
    ),
    "Realismo_Borde_Oeste_Anexo_SVBC": (
        "Borde Oeste Anexo SVBC",
        ["scripts/realismo/corregir_zona_orfa_y_suelo_anexo_06.py"],
        "terreno",
        False,
    ),
    "Realismo_Deportiva_Vegetacion_3D": (
        "Vegetación 3D Deportiva + Borde FoodKart",
        ["scripts/realismo/auditar_y_mejorar_zona_deportiva_polyhaven.py", "scripts/realismo/mejorar_foodkart_y_cerca_deportiva.py"],
        "terreno",
        False,
    ),
}

# Paleta diferenciada de sub-zonas (ciclo curado legible sobre satélite oscuro)
SUBZONE_PALETTE = [
    "#38bdf8", "#a78bfa", "#fb923c", "#4ade80", "#f472b6", "#2dd4bf",
    "#facc15", "#f87171", "#60a5fa", "#c084fc", "#fbbf24", "#34d399",
    "#e879f9", "#22d3ee", "#a3e635", "#fb7185", "#818cf8", "#fdba74",
]

ARTEFACTOS_0D_NAMES = {
    "M3_Ctx_PlazaJAA_Monumento",
    "INTB_Dock_Cendy_SE_1", "INTB_Dock_Cendy_SE_2", "INTB_Dock_Cendy_SE_3",
    "INTB_DockCanopy_Cendy_SE_1", "INTB_DockCanopy_Cendy_SE_2", "INTB_DockCanopy_Cendy_SE_3",
    "INTB_DockLight_Cendy_SE_1", "INTB_DockLight_Cendy_SE_2", "INTB_DockLight_Cendy_SE_3", "INTB_DockLight_Cendy_SE_4",
}

PA_ROOM_LABELS = {
    "alfa": "PA · 01 Aula Alfa",
    "bravo": "PA · 02 Aula Bravo",
    "pasillo_ab": "PA · Pasillo A/B",
    "charlie": "PA · 03 Aula Charlie",
    "delta": "PA · 10 Aula Delta (Reubicada 09R)",
    "eco": "PA · 04 Aula Eco",
    "coordinacion": "PA · Coordinación Académica",
    "jefatura": "PA · Jefatura de Núcleo",
    "bano": "PA · Baño Uso Múltiple",
    "depositos": "PA · Depósitos 1 y 2",
    "zona_noroeste": "PA · Vestíbulo Norte / Escalera TWR",
}

INT7B_LABELS = {
    "Int1": "Int 1 · Acceso Principal / Lobby",
    "Int2": "Int 2 · Pasillo Llegadas / Terminal",
    "Int3A": "Int 3A · Área Pública / Locales A",
    "Int3B": "Int 3B · Baños / Pasillo Sur J",
    "Int4": "Int 4 · Ala GNB / Galería",
    "Int5A": "Int 5A · Pasillo P12 / Depósito 1",
    "Int5B": "Int 5B · Banca Turquesa / Ventanas O",
    "Int6": "Int 6 · Escalera Principal",
    "Int7": "Int 7 · Piso 2 APP Legacy",
}

M6V2_LABELS = {
    "RecP": "M6V2 · Recepción Principal",
    "PP": "M6V2 · Primer Pasillo",
    "SE": "M6V2 · Segunda Entrada",
    "PC": "M6V2 · Pasillo Central",
    "Portal": "M6V2 · Portal Entrada",
    "Arch": "M6V2 · Archivo / Gobernabilidad",
    "India": "M6V2 · Aula India",
    "Jul": "M6V2 · Aula Juliett",
    "Kilo": "M6V2 · Aula Kilo (Taller)",
    "Lima": "M6V2 · Aula Lima",
    "NE": "M6V2 · Corredor Noreste",
    "BN": "M6V2 · Baño Norte (7.75×6.00m)",
}


def classify_object(obj: dict[str, Any]) -> dict[str, Any]:
    """Clasifica 100% de objetos en (module_id, subzone_id, label, z_cat, blends, scripts, pdfs, flags)."""
    name: str = obj["name"]
    col: str = obj["col"]
    props: dict[str, Any] = obj.get("props", {})
    visible: bool = obj["visible"]
    parent = obj.get("parent")
    z0, z1 = obj["z_min"], obj["z_max"]

    def make(
        module_id: str,
        subzone_id: str,
        label: str,
        z_cat: str,
        blends: list[str],
        scripts: list[str],
        pdfs: list[str] | None = None,
        is_bg: bool = False,
        is_legacy: bool = False,
        is_veg: bool = False,
        anomaly_tag: str | None = None,
    ) -> dict[str, Any]:
        return {
            "module_id": module_id,
            "subzone_id": subzone_id,
            "label": label,
            "z_cat": z_cat,
            "blends": list(dict.fromkeys(blends)),
            "scripts": list(dict.fromkeys(scripts)),
            "pdfs": list(dict.fromkeys(pdfs or [])),
            "is_bg": is_bg,
            "is_legacy": is_legacy,
            "is_veg": is_veg,
            "anomaly_tag": anomaly_tag,
        }

    # --- Objetos ocultos notables (capturados en OCULTOS para auditar su huella) ---
    if name == "Terminal_2":
        return make(
            "OCULTOS", "OC_Terminal_2_FSX", "Terminal_2 (FSX Oculto en INT_FINAL)",
            "exterior", ["09R", "INT_FINAL", "M4", "BASE_SVBC"],
            ["scripts/construir_aeropuerto_svbc_blender.py", "scripts/modulos/int_final/ensamblar_maestra_svbc_iuac.py"],
            is_legacy=True, anomaly_tag="legacy_hidden",
        )
    if name in ARTEFACTOS_0D_NAMES and not visible:
        return make(
            "OCULTOS", "OC_Artefactos_0d_AvAero", "11 Artefactos Blancos Ocultos (#0d Av. Aeropuerto)",
            "exterior", ["09R", "INT_B", "M3"],
            ["scripts/realismo/auditar_y_mejorar_zona_deportiva_polyhaven.py"],
            is_legacy=True, anomaly_tag="legacy_hidden",
        )
    if name.startswith("M3_FK_Cont_") and not visible:
        return make(
            "OCULTOS", "OC_M3_FK_Cont_Legacy", "FoodKart Primitivas Ocultas (90 M3_FK_Cont_*)",
            "exterior", ["09R", "M3"],
            ["scripts/realismo/mejorar_foodkart_y_cerca_deportiva.py"],
            is_legacy=True, anomaly_tag="legacy_hidden",
        )

    # --- Colección M2_Sim_Estado_SIMULADOR (col_hidden=True, stale matrix_world!) ---
    if col == "M2_Sim_Estado_SIMULADOR":
        return make(
            "M2", "M2_Sim_Estado_SIMULADOR", "TWR · Estado SIMULADOR 360° (Col. Oculta / Matrix Obsoleta)",
            "p3", ["09R", "INT_FINAL", "INT_A", "M2", "M2_BASE"],
            ["scripts/modulos/m2_torre_control_twr/construir_twr_m2.py", "scripts/modulos/int_final/ensamblar_maestra_svbc_iuac.py"],
            ["01_Entregables y Finales/Planos_IUAC_Piso3.pdf"],
            anomaly_tag="stale_matrix_world" if obj.get("stale_mw") else "hidden_mode_sim",
        )

    # --- Otros objetos ocultos (no M2_Sim_Estado_SIMULADOR) ---
    if not visible:
        return make(
            "OCULTOS", f"OC_{col}", f"Ocultos en {col}",
            "exterior", ["09R"],
            ["scripts/modulos/int_final/ensamblar_maestra_svbc_iuac.py"],
            is_legacy=True,
        )

    # --- 1) M4: SVBC BASE + M4 MEJORAS ---
    if col == "01_Terreno_Satelital_SVBC":
        return make(
            "M4", "M4_Terreno_Satelital_z16", "SVBC · Terreno Satelital Base z16",
            "terreno", ["09R", "INT_FINAL", "INT_B", "M4", "BASE_SVBC"],
            ["scripts/construir_aeropuerto_svbc_blender.py"],
            is_bg=True,
        )
    if col == "M4_SVBC_Terreno_AltaRes":
        if "z19" in name.lower():
            return make(
                "M4", "M4_Ortho_z19", "SVBC · Ortofoto Alta Res z19 (IUAC)",
                "terreno", ["09R", "INT_FINAL", "INT_B", "M4"],
                ["scripts/modulos/m4_ecosistema_svbc/generar_assets_m4.py", "scripts/modulos/m4_ecosistema_svbc/mejorar_svbc_m4.py"],
                is_bg=True,
            )
        return make(
            "M4", "M4_Ortho_z18", "SVBC · Ortofoto Alta Res z18",
            "terreno", ["09R", "INT_FINAL", "INT_B", "M4"],
            ["scripts/modulos/m4_ecosistema_svbc/generar_assets_m4.py", "scripts/modulos/m4_ecosistema_svbc/mejorar_svbc_m4.py"],
            is_bg=True,
        )
    if col == "02_Pistas_Calles_Plataformas":
        if "Pista" in name or "Demarcacion" in name:
            return make("M4", "M4_Pistas_Base", "SVBC · Pistas 15/33 y 02/20 (Base FSX)", "terreno",
                        ["09R", "INT_FINAL", "INT_B", "M4", "BASE_SVBC"], ["scripts/construir_aeropuerto_svbc_blender.py"])
        if "Plataforma" in name:
            return make("M4", "M4_Plataformas_Aprons", "SVBC · Plataformas / Aprons (Base FSX)", "terreno",
                        ["09R", "INT_FINAL", "INT_B", "M4", "BASE_SVBC"], ["scripts/construir_aeropuerto_svbc_blender.py"])
        return make("M4", "M4_Calles_Rodaje", "SVBC · Calles de Rodaje (Base FSX)", "terreno",
                    ["09R", "INT_FINAL", "INT_B", "M4", "BASE_SVBC"], ["scripts/construir_aeropuerto_svbc_blender.py"])
    if col == "M4_SVBC_Pistas_PBR":
        return make("M4", "M4_Pistas_PBR", "SVBC · Pistas / Rodajes PBR (M4)", "terreno",
                    ["09R", "INT_FINAL", "INT_B", "M4"], ["scripts/modulos/m4_ecosistema_svbc/mejorar_svbc_m4.py"])
    if col == "03_Edificios_Terminales_IUAC":
        if name == "aduanaseniat":
            return make("M4", "M4_Aduana_SENIAT", "SVBC · Aduana SENIAT", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M4", "BASE_SVBC"],
                        ["scripts/construir_aeropuerto_svbc_blender.py", "scripts/modulos/m4_ecosistema_svbc/detalle_hangares_seniat_m4.py"])
        return make("M4", "M4_SVBC_Terminal", "SVBC · Terminal Comercial Principal", "exterior",
                    ["09R", "INT_FINAL", "INT_B", "M4", "BASE_SVBC"], ["scripts/construir_aeropuerto_svbc_blender.py"])
    if col == "04_Hangares_y_Base_Aerea":
        if name == "HANAGARES_1":
            return make("M4", "M4_HANAGARES_1", "SVBC · HANAGARES_1 (Norte)", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M4", "BASE_SVBC"],
                        ["scripts/construir_aeropuerto_svbc_blender.py", "scripts/modulos/m4_ecosistema_svbc/detalle_hangares_seniat_m4.py", "scripts/realismo/mejorar_hangares_norte_y_conas.py"])
        if name == "HANAGARES_2":
            return make("M4", "M4_HANAGARES_2", "SVBC · HANAGARES_2 (Sur)", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M4", "BASE_SVBC"],
                        ["scripts/construir_aeropuerto_svbc_blender.py", "scripts/modulos/m4_ecosistema_svbc/detalle_hangares_seniat_m4.py"])
        if name in ("B_Aerea1", "B_Aerea2"):
            return make("M4", f"M4_{name}", f"SVBC · Base Aérea Militar ({name})", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M4", "BASE_SVBC"], ["scripts/construir_aeropuerto_svbc_blender.py"])
        return make("M4", "M4_Galpones_FSX", "SVBC · Galpones y ESDG (FSX)", "exterior",
                    ["09R", "INT_FINAL", "INT_B", "M4", "BASE_SVBC"], ["scripts/construir_aeropuerto_svbc_blender.py"])
    if col == "05_Torres_Antenas_Iluminacion":
        return make("M4", "M4_Torres_Antenas_Ilum", "SVBC · Torres, Antenas e Iluminación FSX", "exterior",
                    ["09R", "INT_FINAL", "INT_B", "M4", "BASE_SVBC"], ["scripts/construir_aeropuerto_svbc_blender.py"])
    if col == "06_Aeronaves_y_Vehiculos":
        return make("M4", "M4_Aeronaves_FSX", "SVBC · Aeronaves y Vehículos Base FSX", "exterior",
                    ["09R", "INT_FINAL", "INT_B", "M4", "BASE_SVBC"], ["scripts/construir_aeropuerto_svbc_blender.py"])
    if col == "M4_SVBC_Detalles_Prioritarios":
        if name.startswith("M4_Baliza"):
            return make("M4", "M4_Balizas_ICAO", "M4 · Balizas ICAO Pistas y Rodajes", "terreno",
                        ["09R", "INT_FINAL", "INT_B", "M4"], ["scripts/modulos/m4_ecosistema_svbc/mejorar_svbc_m4.py"])
        if name.startswith("M4_Edif_ARFF"):
            return make("M4", "M4_Edif_ARFF", "M4 · Estación Bomberos ARFF", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M4"], ["scripts/modulos/m4_ecosistema_svbc/mejorar_svbc_m4.py"])
        if name.startswith("M4_Aircraft"):
            return make("M4", "M4_Aeronaves_Civiles_M4", "M4 · Aeronaves Civiles Hangares", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M4"], ["scripts/modulos/m4_ecosistema_svbc/detalle_hangares_seniat_m4.py"])
        if name.startswith("M4_GSE"):
            return make("M4", "M4_GSE_Hangares", "M4 · Equipos GSE Hangares", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M4"], ["scripts/modulos/m4_ecosistema_svbc/detalle_hangares_seniat_m4.py"])
        return make("M4", "M4_Props_Prioritarios", "M4 · Señalética, Autos y Props Prioritarios", "exterior",
                    ["09R", "INT_FINAL", "INT_B", "M4"], ["scripts/modulos/m4_ecosistema_svbc/mejorar_svbc_m4.py", "scripts/modulos/m4_ecosistema_svbc/detalle_hangares_seniat_m4.py"])
    if col == "M4_SVBC_Vegetacion_Entorno_IUAC":
        return make("M4", "M4_Vegetacion_Prioritaria", "M4 · Vegetación Entorno IUAC / Date Palm", "exterior",
                    ["09R", "INT_FINAL", "INT_B", "M4"],
                    ["scripts/modulos/m4_ecosistema_svbc/mejorar_svbc_m4.py", "scripts/realismo/sustituir_palmeras_date_palm_svbc.py"],
                    is_veg=True)

    # --- 2) M1: FACHADA 360° + RECORRIDO + PA + PISO 2 ---
    if col == "01_Ext_Ala_Derecha_IUAC":
        return make("M1", "M1_Ext_Ala_Derecha_IUAC", "Fachada 01 · Ala Derecha IUAC", "pb",
                    ["09R", "INT_FINAL", "INT_A", "M1", "BASE_FACH"],
                    ["scripts/construir_fachada_360.py", "scripts/realismo/auditar_y_corregir_pb_este.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Elevaciones_y_Perfiles_Acotados.pdf"])
    if col == "02_Ext_Torre_Vidrio_y_TWR":
        return make("M1", "M1_Ext_Torre_Vidrio_TWR", "Fachada 02 · Torre Vidrio y Cascarón TWR", "p3",
                    ["09R", "INT_FINAL", "INT_A", "M1", "M2_BASE", "BASE_FACH"],
                    ["scripts/construir_fachada_360.py", "scripts/modulos/m1_ensamblaje_edificio/ensamblar_m1.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Elevaciones_y_Perfiles_Acotados.pdf", "01_Entregables y Finales/Planos_IUAC_Piso3.pdf"])
    if col == "03_Ext_Cuerpo_Central_BAER":
        return make("M1", "M1_Ext_Cuerpo_Central_BAER", "Fachada 03 · Cuerpo Central BAER", "exterior",
                    ["09R", "INT_FINAL", "INT_A", "M1", "BASE_FACH"],
                    ["scripts/construir_fachada_360.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Elevaciones_y_Perfiles_Acotados.pdf"])
    if col == "04_Ext_Ala_Izquierda_Guardia":
        return make("M1", "M1_Ext_Ala_Izquierda_Guardia", "Fachada 04 · Ala Izquierda Guardia", "exterior",
                    ["09R", "INT_FINAL", "INT_A", "M1", "BASE_FACH"],
                    ["scripts/construir_fachada_360.py", "scripts/realismo/mejorar_hangares_norte_y_conas.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Elevaciones_y_Perfiles_Acotados.pdf"])
    if col == "05_Ext_Fachada_Airside":
        return make("M1", "M1_Ext_Fachada_Airside", "Fachada 05 · Posterior Airside", "exterior",
                    ["09R", "INT_FINAL", "INT_A", "M1", "BASE_FACH"],
                    ["scripts/construir_fachada_360.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Elevaciones_y_Perfiles_Acotados.pdf"])
    if col == "06_Ext_Vialidad_y_Entorno":
        return make("M1", "M1_Ext_Vialidad_y_Entorno", "Fachada 06 · Vialidad, Aceras y Entorno Terminal", "terreno",
                    ["09R", "INT_FINAL", "INT_A", "M1", "BASE_FACH"],
                    ["scripts/construir_fachada_360.py", "scripts/realismo/agregar_acera_isla_bismarckia.py", "scripts/realismo/sustituir_palmeras_date_palm_svbc.py"])
    if col == "06b_Ext_Vehiculos_Estacionamiento":
        return make("M1", "M1_Ext_Vehiculos_Estac", "Fachada 06b · Vehículos Estacionamiento", "exterior",
                    ["09R", "INT_FINAL", "INT_A", "M1", "BASE_FACH"],
                    ["scripts/construir_fachada_360.py", "scripts/realismo/aplicar_asfalto_y_autos_estacionamiento.py", "scripts/realismo/corregir_estacionamiento_satelital.py"])
    if col == "07_Respaldo_Interior_Temporal":
        return make("M1", "M1_Respaldo_Int_Temp", "Fachada 07 · Respaldo Interior Temporal", "pb",
                    ["09R", "INT_FINAL", "INT_A", "M1", "BASE_FACH"],
                    ["scripts/construir_fachada_360.py", "scripts/modulos/m1_ensamblaje_edificio/ensamblar_m1.py"])
    if col == "07b_Int_Recorrido_Aeropuerto":
        pref = name.split("_")[0]
        lbl = INT7B_LABELS.get(pref, f"Int Recorrido · {pref}")
        zcat = "p2" if pref == "Int7" else ("pa" if pref in ("Int5A", "Int5B", "Int6") else "pb")
        return make("M1", f"M1_Int7b_{pref}", lbl, zcat,
                    ["09R", "INT_FINAL", "INT_A", "M1", "BASE_FACH"],
                    ["scripts/interior_fachada_360.py"])
    if col == "M1_Empalmes_y_Huecos":
        return make("M1", "M1_Empalmes_y_Huecos", "M1 · Empalmes, Umbrales y Sellos", "pa",
                    ["09R", "INT_FINAL", "INT_A", "M1"],
                    ["scripts/modulos/m1_ensamblaje_edificio/ensamblar_m1.py"])
    if col == "M1_Piso2_APP_Integrado":
        return make("M1", "M1_Piso2_APP_Integrado", "M1 · Piso 2 (Baño P2 y Mirador)", "p2",
                    ["09R", "INT_FINAL", "INT_A", "M1"],
                    ["scripts/modulos/m1_ensamblaje_edificio/ensamblar_m1.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Piso2.pdf"])
    if col == "M1_PA_Planta_Alta_Integrada":
        room = str(props.get("m1_room", "")).strip() or "sin_tag"
        lbl = PA_ROOM_LABELS.get(room, f"PA · {room}")
        sc = ["scripts/modulos/m1_ensamblaje_edificio/ensamblar_m1.py", "scripts/generar_planta_alta_3d.py"]
        room_py = PROJECT_ROOT / "scripts" / "modulos" / "m1_ensamblaje_edificio" / "pa_rooms" / f"room_{room}.py"
        if room_py.is_file():
            sc.insert(0, f"scripts/modulos/m1_ensamblaje_edificio/pa_rooms/room_{room}.py")
        if room in ("delta", "zona_noroeste"):
            sc.insert(0, "scripts/realismo/auditar_y_corregir_pa_delta_y_salones.py")
        return make("M1", f"M1_PA_{room}", lbl, "pa",
                    ["09R", "INT_FINAL", "INT_A", "M1", "BASE_PA"], sc,
                    ["01_Entregables y Finales/Planos_IUAC_Planta_Alta_Recuperada.pdf"])

    # --- 3) M6: PLANTA BAJA RAO + AUDITORÍA V2 ---
    if col == "M6_PB_RAO_Corregido":
        # Detectar objetos huérfanos en (0, 0) o lejos de la huella del edificio IUAC (-98..-40, -10..56)
        if parent is None and name.startswith("Mesh_"):
            return make("M6", "M6_ANOMALIA_Huerfanos_0_0", "🚨 ANOMALÍA M6 · Objetos Huérfanos en (0,0)", "pb",
                        ["09R", "INT_FINAL", "INT_A", "M6", "M6_E"],
                        ["scripts/modulos/m6_auditoria_rao_pb/construir_rao_m6.py", "scripts/realismo/auditar_y_corregir_pb_este.py"],
                        ["01_Entregables y Finales/Planos_IUAC_Distribucion_General_RAO.pdf"],
                        anomaly_tag="orphan_at_origin")
        src = str(props.get("m1_src_col", "Scene Collection")).strip()
        if src == "Scene Collection":
            sub_id, lbl = "M6_Estructura_Base_RAO", "M6 · Estructura Base PB (Paredes/Pisos/Techos)"
        elif src == "Mobiliario_Realista":
            sub_id, lbl = "M6_Mobiliario_Realista", "M6 · Mobiliario Realista PB"
        elif src == "Recepcion_Principal_Nueva":
            sub_id, lbl = "M6_Recepcion_Principal", "M6 · Recepción Principal"
        elif src == "Auditorio_Sillas_Estudiantes":
            sub_id, lbl = "M6_Auditorio_Sillas", "M6 · Auditorio (Sillas/Mobiliario)"
        elif src == "Coordinacion_Academica_Nueva":
            sub_id, lbl = "M6_Coordinacion_Acad", "M6 · Coordinación Académica PB"
        elif src == "Recepcion_Direccion_Nueva":
            sub_id, lbl = "M6_Recepcion_Direccion", "M6 · Recepción Dirección"
        elif src == "Senalizacion_Arquitectonica":
            sub_id, lbl = "M6_Senalizacion", "M6 · Señalética Arquitectónica PB"
        elif src == "Logos_Recepcion_3D":
            sub_id, lbl = "M6_Logos_3D", "M6 · Logos 3D Recepción"
        elif src == "Bano_Hombre_Nuevo":
            sub_id, lbl = "M6_Bano_Hombre", "M6 · Baño Hombre PB"
        elif src == "Cuarto_Servicio_Nuevo":
            sub_id, lbl = "M6_Cuarto_Servicio", "M6 · Cuarto de Servicio PB"
        else:
            sub_id, lbl = f"M6_{src}", f"M6 · {src.replace('_', ' ')}"
        return make("M6", sub_id, lbl, "pb",
                    ["09R", "INT_FINAL", "INT_A", "M6", "M6_E", "BASE_PB"],
                    ["scripts/modulos/m6_auditoria_rao_pb/construir_rao_m6.py", "03_Recursos y Scripts/Scripts/generar_3d_rao_blender.py", "scripts/realismo/auditar_y_corregir_pb_este.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Distribucion_General_RAO.pdf"])

    if col == "M6_PB_Auditoria_V2":
        parts = name.split("_")
        code = parts[1] if len(parts) >= 2 else "Otros"
        lbl = M6V2_LABELS.get(code, f"M6V2 · {code}")
        return make("M6", f"M6V2_{code}", lbl, "pb",
                    ["09R"],
                    ["scripts/realismo/auditar_y_corregir_pb_este.py", "scripts/realismo/generar_texturas_senaletica_pil.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Distribucion_General_RAO.pdf"])

    # --- 4) M5: SIMULADOR APP PISO 2 ---
    if col == "M5_APP_Reforma_Arquitectonica":
        return make("M5", "M5_APP_Reforma_Arq", "M5 · Reforma Arquitectónica APP (Piso 2)", "p2",
                    ["09R", "INT_FINAL", "INT_A", "M5", "M5_BASE"],
                    ["scripts/modulos/m5_simulador_app_piso2/construir_app_m5.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Piso2.pdf"])
    if col == "M5_APP_Simulador_Interior":
        return make("M5", "M5_APP_Simulador_Int", "M5 · Interior Simulador Radar APP (Piso 2)", "p2",
                    ["09R", "INT_FINAL", "INT_A", "M5"],
                    ["scripts/modulos/m5_simulador_app_piso2/construir_app_m5.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Piso2.pdf"])

    # --- 5) M2: TORRE DE CONTROL TWR PISO 3 ---
    if col == "M2_TWR_Interior_Realista":
        return make("M2", "M2_TWR_Interior", "M2 · Cabina TWR Interior Realista", "p3",
                    ["09R", "INT_FINAL", "INT_A", "M2", "M2_BASE"],
                    ["scripts/modulos/m2_torre_control_twr/construir_twr_m2.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Piso3.pdf"])
    if col == "M2_Sim_Hardware_Fijo":
        return make("M2", "M2_Sim_Hardware_Fijo", "M2 · Hardware Fijo Dual TWR (Proyectores)", "p3",
                    ["09R", "INT_FINAL", "INT_A", "M2"],
                    ["scripts/modulos/m2_torre_control_twr/construir_twr_m2.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Piso3.pdf"])
    if col == "M2_Sim_Estado_REAL":
        return make("M2", "M2_Sim_Estado_REAL", "M2 · TWR Estado REAL Activo", "p3",
                    ["09R", "INT_FINAL", "INT_A", "M2"],
                    ["scripts/modulos/m2_torre_control_twr/construir_twr_m2.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Piso3.pdf"])

    # --- 6) M3: DEPORTIVA, COMEDOR, ESTACIONAMIENTO, FOODKART, VIALIDAD, GALPONES ---
    if col == "M3_Area_Deportiva_Integrada":
        if any(k in name for k in ("Gradas", "Cubierta_Gradas")):
            return make("M3", "M3_Dep_Gradas", "M3 · Gradas Techadas (Norte/Oeste)", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M3", "BASE_DEP"],
                        ["scripts/construir_escena_area_deportiva.py", "scripts/realismo/auditar_y_mejorar_zona_deportiva_polyhaven.py"],
                        ["01_Entregables y Finales/Planos_IUAC_Area_Deportiva.pdf"])
        if "Caney" in name or "Picnic" in name or "Mesa" in name:
            return make("M3", "M3_Dep_Caney", "M3 · Caney Social y Mobiliario", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M3", "BASE_DEP"],
                        ["scripts/construir_escena_area_deportiva.py", "scripts/realismo/auditar_y_mejorar_zona_deportiva_polyhaven.py"],
                        ["01_Entregables y Finales/Planos_IUAC_Area_Deportiva.pdf"])
        if any(k in name for k in ("Palm", "Tree", "Shrub", "Bush", "Arbol", "Valla", "Cerca", "Malla", "Poste", "Porton")):
            return make("M3", "M3_Dep_Cerramiento_Paisajismo", "M3 · Cerramiento y Paisajismo Deportivo", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M3", "BASE_DEP"],
                        ["scripts/construir_escena_area_deportiva.py", "scripts/realismo/sustituir_palmeras_date_palm_svbc.py", "scripts/realismo/mejorar_foodkart_y_cerca_deportiva.py"],
                        ["01_Entregables y Finales/Planos_IUAC_Area_Deportiva.pdf"],
                        is_veg=any(k in name for k in ("Palm", "Tree", "Shrub", "Bush", "Arbol")))
        return make("M3", "M3_Dep_Cancha_FIBA", "M3 · Cancha FIBA y Parcela (80×40 m)", "terreno",
                    ["09R", "INT_FINAL", "INT_B", "M3", "BASE_DEP"],
                    ["scripts/construir_escena_area_deportiva.py", "scripts/realismo/auditar_y_mejorar_zona_deportiva_polyhaven.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Area_Deportiva.pdf"])

    if col == "M3_Comedor_Integrado":
        return make("M3", "M3_Comedor_Integrado", "M3 · Comedor IUAC (Salón, Cocina, Baños)", "pb",
                    ["09R", "INT_FINAL", "INT_B", "M3", "BASE_COM"],
                    ["scripts/generar_comedor_3d.py", "scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py", "scripts/realismo/auditar_y_mejorar_zona_deportiva_polyhaven.py"],
                    ["01_Entregables y Finales/Planos_IUAC_Comedor.pdf"])

    if col == "M3_Estacionamiento_y_Pista_Ovalo":
        if name.startswith("M3_FK_") or "FoodKart" in name:
            return make("M3", "M3_FoodKart_3D", "M3 · FoodKart Contenedores ISO 20ft 3D", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M3"],
                        ["scripts/realismo/mejorar_foodkart_y_cerca_deportiva.py", "scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py"])
        if any(k in name for k in ("Grama", "Arbol", "Palm", "Shrub", "Jardinera")):
            return make("M3", "M3_Pradera_Kartodromo", "M3 · Pradera y Vegetación Antiguo Kartódromo", "terreno",
                        ["09R", "INT_FINAL", "INT_B", "M3"],
                        ["scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py", "scripts/realismo/sustituir_palmeras_date_palm_svbc.py"],
                        is_veg=True)
        return make("M3", "M3_Estacionamiento_Plaza", "M3 · Estacionamiento y Plaza de Transición", "terreno",
                    ["09R", "INT_FINAL", "INT_B", "M3"],
                    ["scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py", "scripts/realismo/auditar_y_mejorar_zona_deportiva_polyhaven.py"])

    if col == "M3_Macro_Terreno_y_Vialidad":
        if name.startswith("M3_Ctx_Galpon_"):
            parts = name.split("_")
            gname = parts[3] if len(parts) >= 4 else "Otro"
            if gname == "Orfa":
                return make("M3", "M3_Galpon_Orfa", "M3 · Galpón Orfa SO (Reubicado 09R)", "exterior",
                            ["09R", "INT_FINAL", "INT_B", "M3"],
                            ["scripts/realismo/corregir_zona_orfa_y_suelo_anexo_06.py", "scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py"])
            return make("M3", f"M3_Galpon_{gname}", f"M3 · Galpón {gname}", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M3"],
                        ["scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py"])
        if name.startswith("M3_Local_") or name.startswith("M3_Galeria_") or name.startswith("M3_Cobertizo"):
            return make("M3", "M3_Galeria_Locales", "M3 · Galería Comercial y 7 Locales", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M3"],
                        ["scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py", "scripts/realismo/auditar_y_mejorar_zona_deportiva_polyhaven.py"])
        if name.startswith("M3_FK_") or name.startswith("M3_FoodKart"):
            return make("M3", "M3_FoodKart_3D", "M3 · FoodKart Contenedores ISO 20ft 3D", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M3"],
                        ["scripts/realismo/mejorar_foodkart_y_cerca_deportiva.py", "scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py"])
        if name.startswith("M3_Cerca_") or name.startswith("M3_Valla_"):
            return make("M3", "M3_Cercas_y_Vallas", "M3 · Cercas y Vallas Perimetrales M3", "exterior",
                        ["09R", "INT_FINAL", "INT_B", "M3"],
                        ["scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py", "scripts/realismo/mejorar_foodkart_y_cerca_deportiva.py"])
        if name.startswith("M3_Av_"):
            return make("M3", "M3_Av_Aeropuerto", "M3 · Vialidad Av. Aeropuerto y Distribuidor", "terreno",
                        ["09R", "INT_FINAL", "INT_B", "M3"],
                        ["scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py", "scripts/modulos/int_b_mapa_m3_m4/fusionar_m3_m4.py"])
        return make("M3", "M3_Macro_Otros", "M3 · Plazas, Vehículos y Mobiliario Vial", "terreno",
                    ["09R", "INT_FINAL", "INT_B", "M3"],
                    ["scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py"])

    # --- 7) INT_B / INT_FINAL ---
    if col == "00_Slot_Edificio_IUAC_M1_M2":
        return make("INT_B", "INT_FINAL_Zocalo", "INT_FINAL · Zócalo Fundación Edificio IUAC", "terreno",
                    ["09R", "INT_FINAL"], ["scripts/modulos/int_final/ensamblar_maestra_svbc_iuac.py"])
    if col == "INT_B_Realismo_BK_PBR":
        if name.startswith("INTB_Aero_Sur"):
            return make("INT_B", "INTB_Aero_Sur", "INT_B · Complejo Aero Sur", "exterior",
                        ["09R", "INT_FINAL", "INT_B"], ["scripts/modulos/int_b_mapa_m3_m4/construir_zona_este_int_b.py"])
        if name.startswith("INTB_Aero_Oeste"):
            return make("INT_B", "INTB_Aero_Oeste", "INT_B · Complejo Aero Oeste", "exterior",
                        ["09R", "INT_FINAL", "INT_B"], ["scripts/modulos/int_b_mapa_m3_m4/construir_zona_este_int_b.py"])
        if name.startswith("INTB_Aero_FAHD"):
            return make("INT_B", "INTB_Aero_FAHD", "INT_B · Complejo Aero FAHD", "exterior",
                        ["09R", "INT_FINAL", "INT_B"], ["scripts/modulos/int_b_mapa_m3_m4/construir_zona_este_int_b.py"])
        if name.startswith("INTB_Drapcom"):
            return make("INT_B", "INTB_Drapcom", "INT_B · Complejo Drapcom", "exterior",
                        ["09R", "INT_FINAL", "INT_B"], ["scripts/modulos/int_b_mapa_m3_m4/construir_zona_este_int_b.py"])
        if name.startswith("INTB_SENIAT"):
            return make("INT_B", "INTB_SENIATE", "INT_B · Zona Este SENIAT / SENIATE", "exterior",
                        ["09R", "INT_FINAL", "INT_B"], ["scripts/modulos/int_b_mapa_m3_m4/construir_zona_este_int_b.py"])
        if name.startswith("INTB_Cont_"):
            return make("INT_B", "INTB_Contenedores", "INT_B · Contenedores Este/Oeste", "exterior",
                        ["09R", "INT_FINAL", "INT_B"], ["scripts/modulos/int_b_mapa_m3_m4/enriquecer_realismo_int_b.py"])
        if name.startswith("INTB_ARFF"):
            return make("INT_B", "INTB_ARFF", "INT_B · Bomberos ARFF (INT_B)", "exterior",
                        ["09R", "INT_FINAL", "INT_B"], ["scripts/modulos/int_b_mapa_m3_m4/enriquecer_realismo_int_b.py"])
        if name.startswith("INTB_Veg") or name.startswith("INTB_Aero_Tree"):
            return make("INT_B", "INTB_Vegetacion", "INT_B · Vegetación y Árboles Zona Este", "exterior",
                        ["09R", "INT_FINAL", "INT_B"], ["scripts/modulos/int_b_mapa_m3_m4/enriquecer_realismo_int_b.py", "scripts/realismo/sustituir_palmeras_date_palm_svbc.py"],
                        is_veg=True)
        return make("INT_B", "INTB_Otros_ZonaEste", "INT_B · Patios, Nodos, Señalética y Props Este", "exterior",
                    ["09R", "INT_FINAL", "INT_B"], ["scripts/modulos/int_b_mapa_m3_m4/construir_zona_este_int_b.py", "scripts/modulos/int_b_mapa_m3_m4/enriquecer_realismo_int_b.py"])

    # --- 8) 09R REALISMO_* ---
    if col in REALISMO_SCRIPTS_MAP:
        lbl, sc, zcat, is_bg = REALISMO_SCRIPTS_MAP[col]
        is_veg = any(k in col for k in ("Grama", "Palmas", "Vegetacion", "Mezcla_Verde"))
        return make("09R", col, f"09R · {lbl}", zcat, ["09R"], sc, is_bg=is_bg, is_veg=is_veg)

    # Fallback (nunca debería perder ningún objeto)
    return make("09R", f"OTHER_{col}", f"{col}", "exterior", ["09R"], ["scripts/realismo/patch_y_render_qa_overnight.py"])


def make_valid_2d(geom: Any) -> Any:
    from shapely.validation import make_valid

    if geom is None or geom.is_empty:
        return None
    if not geom.is_valid:
        geom = make_valid(geom)
    # Quedar solo con polígonos / multipolígonos
    gtype = geom.geom_type
    if gtype in ("Polygon", "MultiPolygon"):
        return geom
    if gtype == "GeometryCollection":
        from shapely.ops import unary_union
        polys = [g for g in geom.geoms if g.geom_type in ("Polygon", "MultiPolygon") and g.area > 0]
        return unary_union(polys) if polys else None
    return None


def build_object_polygon(obj: dict[str, Any]) -> Any:
    from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
    from shapely.ops import unary_union

    kind = obj["kind"]
    if kind == "obb_8" or kind == "inst_empty":
        pts = obj["pts"]
        hull = MultiPoint(pts).convex_hull
        if hull.geom_type == "Polygon" and hull.area >= 0.01:
            return hull
        return hull.buffer(0.05)

    if kind == "point":
        return Point(obj["pt"][0], obj["pt"][1]).buffer(0.8)

    if kind == "scatter_grid" or kind == "mesh_grid":
        cell = float(obj["cell"])
        cells = obj.get("cells", [])
        parts = []
        if cells:
            # Fusionar eficientemente rectángulos de grilla con unary_union
            # Agrupar corridas horizontales en Y para reducir 10x el número de boxes!
            by_y: dict[int, list[int]] = defaultdict(list)
            for gx, gy in cells:
                by_y[int(gy)].append(int(gx))
            for gy, gxs in by_y.items():
                gxs.sort()
                y0 = gy * cell
                y1 = y0 + cell
                run_start = run_end = gxs[0]
                for gx in gxs[1:]:
                    if gx == run_end + 1:
                        run_end = gx
                    else:
                        parts.append(box(run_start * cell, y0, (run_end + 1) * cell, y1))
                        run_start = run_end = gx
                parts.append(box(run_start * cell, y0, (run_end + 1) * cell, y1))
        for ring in obj.get("faces", []):
            if len(ring) >= 3:
                try:
                    p = Polygon(ring)
                    if not p.is_valid:
                        p = p.buffer(0)
                    if p.area > 0.002:
                        parts.append(p)
                except Exception:
                    pass
        if not parts:
            return None
        return make_valid_2d(unary_union(parts))

    if kind == "mesh_faces":
        parts = []
        for ring in obj.get("faces", []):
            if len(ring) >= 3:
                try:
                    p = Polygon(ring)
                    if not p.is_valid:
                        p = p.buffer(0)
                    if p.area > 0.002:
                        parts.append(p)
                except Exception:
                    pass
        for s in obj.get("segs", []):
            if s[0] != s[1]:
                parts.append(LineString(s).buffer(0.06, cap_style=2))
        if not parts:
            return None
        return make_valid_2d(unary_union(parts))

    return None


def geom_to_geojson_wgs84(geom: Any, simplify_m: float = 0.0) -> dict[str, Any] | None:
    if geom is None or geom.is_empty:
        return None
    if simplify_m > 0.0:
        geom = geom.simplify(simplify_m, preserve_topology=True)
    geom = make_valid_2d(geom)
    if geom is None or geom.is_empty:
        return None

    def ring_to_ll(coords: Any) -> list[list[float]]:
        out = []
        for x, y in coords:
            lat, lon = xy_to_latlon(float(x), float(y))
            out.append([round(lon, 7), round(lat, 7)])
        return out

    if geom.geom_type == "Polygon":
        if geom.area < 0.005:
            return None
        rings = [ring_to_ll(geom.exterior.coords)]
        for intr in geom.interiors:
            if len(intr.coords) >= 4:
                rings.append(ring_to_ll(intr.coords))
        return {"type": "Polygon", "coordinates": rings}

    if geom.geom_type == "MultiPolygon":
        polys = []
        for p in geom.geoms:
            if p.area < 0.005:
                continue
            rings = [ring_to_ll(p.exterior.coords)]
            for intr in p.interiors:
                if len(intr.coords) >= 4:
                    rings.append(ring_to_ll(intr.coords))
            polys.append(rings)
        if not polys:
            return None
        return {"type": "MultiPolygon", "coordinates": polys}
    return None


def geom_bounds_ll(geom: Any) -> list[float]:
    x0, y0, x1, y1 = geom.bounds
    lat0, lon0 = xy_to_latlon(x0, y0)
    lat1, lon1 = xy_to_latlon(x1, y1)
    return [round(lat0, 7), round(lon0, 7), round(lat1, 7), round(lon1, 7)]


def generate_ortho_overlays() -> list[dict[str, Any]]:
    from PIL import Image

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    overlays: list[dict[str, Any]] = []
    specs = [
        ("ortho_z19", "Ortofoto Blender z19 (IUAC)", ORTHO_Z19_PNG, ORTHO_Z19_JSON, "ortho_z19.webp", 2048),
        ("ortho_z18", "Ortofoto Blender z18 (SVBC)", ORTHO_Z18_PNG, ORTHO_Z18_JSON, "ortho_z18.webp", 2048),
    ]
    for oid, label, png_path, json_path, out_name, max_px in specs:
        if not (png_path.is_file() and json_path.is_file()):
            print(f"[AVISO] Ortofoto no encontrada: {png_path}")
            continue
        b = json.loads(json_path.read_text(encoding="utf-8"))
        out_path = ASSETS_DIR / out_name
        # Re-generar solo si no existe o es más viejo
        if not out_path.is_file() or out_path.stat().st_mtime < png_path.stat().st_mtime:
            im = Image.open(png_path)
            if im.width > max_px or im.height > max_px:
                im = im.resize((max_px, max_px), Image.Resampling.LANCZOS)
            im.save(out_path, format="WEBP", quality=82, method=4)
        # Bounds geodésicos EXACTOS desde x_min_m..x_max_m con la proyección del proyecto
        lat_s, lon_w = xy_to_latlon(float(b["x_min_m"]), float(b["y_min_m"]))
        lat_n, lon_e = xy_to_latlon(float(b["x_max_m"]), float(b["y_max_m"]))
        overlays.append({
            "id": oid,
            "label": label,
            "url": f"assets/{out_name}",
            "zoom": b["zoom"],
            "size_mb": round(out_path.stat().st_size / (1024 * 1024), 2),
            "bounds_ll": [[round(lat_s, 7), round(lon_w, 7)], [round(lat_n, 7), round(lon_e, 7)]],
            "bounds_svbc": [b["x_min_m"], b["y_min_m"], b["x_max_m"], b["y_max_m"]],
            "bounds_json_ll": [[b["south_lat"], b["west_lon"]], [b["north_lat"], b["east_lon"]]],
        })
        print(f"[OVERLAY OK] {out_name}: {overlays[-1]['size_mb']} MB")
    return overlays


def build_reference_layers() -> list[dict[str, Any]]:
    from shapely.geometry import Polygon

    ref_zones: list[dict[str, Any]] = []
    # 1) RAO PB 20 recintos desde rao_3d_spec.py transformados a SVBC
    try:
        sys.path.insert(0, str(PROJECT_ROOT / "03_Recursos y Scripts" / "Scripts"))
        import rao_3d_spec
        spec = rao_3d_spec.build_rao_spec()
        for z in spec.get("zones", []):
            b = z.get("bounds")
            if not b or len(b) != 4:
                continue
            bx0, by0, bx1, by1 = [float(v) for v in b]
            corners_local = [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)]
            corners_svbc = [inta_local_to_svbc(lx, ly) for lx, ly in corners_local]
            pg = Polygon(corners_svbc)
            gj = geom_to_geojson_wgs84(pg, 0.0)
            if not gj:
                continue
            c = pg.centroid
            clat, clon = xy_to_latlon(c.x, c.y)
            fz = float(z.get("floor_z", 0.0)) + INTA_LOC_Z
            ref_zones.append({
                "id": f"REF_RAO_{z['id']}",
                "module_id": "REF",
                "label": f"Ref RAO · {z['name']}",
                "color": "#94a3b8",
                "z_cat": "pb",
                "collection": "rao_3d_spec.py (REF 2D/3D)",
                "area_m2": round(float(pg.area), 2),
                "spec_area_m2": z.get("area_m2"),
                "dims": z.get("dims", ""),
                "perim_m": round(float(pg.length), 2),
                "bbox_svbc": [round(v, 2) for v in pg.bounds],
                "dx_dy": [round(bx1 - bx0, 2), round(by1 - by0, 2)],
                "z_min": round(fz, 2),
                "z_max": round(fz + 3.2, 2),
                "center_svbc": [round(c.x, 2), round(c.y, 2)],
                "center_ll": [round(clat, 7), round(clon, 7)],
                "bounds_ll": geom_bounds_ll(pg),
                "obj_count": 0,
                "obj_vis": 0,
                "obj_hid": 0,
                "verts": 0,
                "polys": 0,
                "is_bg": False,
                "is_legacy": False,
                "is_ref": True,
                "is_veg": False,
                "anomaly_tag": None,
                "blends": [BLEND_KEYS["BASE_PB"], BLEND_KEYS["M6"]],
                "scripts": ["03_Recursos y Scripts/Scripts/rao_3d_spec.py", "03_Recursos y Scripts/Scripts/exportar_lamina_rao.py"],
                "pdfs": ["01_Entregables y Finales/Planos_IUAC_Distribucion_General_RAO.pdf"],
                "sample_objects": [z.get("desc", "")],
                "geometry": gj,
            })
    except Exception as exc:
        print(f"[AVISO] No se pudo cargar rao_3d_spec.py: {exc}")

    # 2) Contrato M3 desde analisis_espacial_m3.json
    if ANALISIS_M3_JSON.is_file():
        m3 = json.loads(ANALISIS_M3_JSON.read_text(encoding="utf-8"))
        for rid, lbl, pts_key in (
            ("REF_M3_Macro_Contrato", "Ref M3 · Polígono Macro Contrato JSON", m3.get("poligono_macro_svbc_m")),
            ("REF_M3_Deportiva_Contrato", "Ref M3 · Parcela Deportiva 80×40 m", m3.get("area_deportiva_pose_local", {}).get("esquinas_svbc_m")),
            ("REF_M3_Comedor_Contrato", "Ref M3 · Comedor Pose Contrato", m3.get("comedor_pose_local", {}).get("esquinas_svbc_m")),
        ):
            if not pts_key:
                continue
            pg = make_valid_2d(Polygon(pts_key))
            gj = geom_to_geojson_wgs84(pg, 0.0)
            if not pg or not gj:
                continue
            c = pg.centroid
            clat, clon = xy_to_latlon(c.x, c.y)
            ref_zones.append({
                "id": rid,
                "module_id": "REF",
                "label": lbl,
                "color": "#cbd5e1",
                "z_cat": "terreno",
                "collection": "analisis_espacial_m3.json (REF)",
                "area_m2": round(float(pg.area), 2),
                "perim_m": round(float(pg.length), 2),
                "bbox_svbc": [round(v, 2) for v in pg.bounds],
                "dx_dy": [round(pg.bounds[2] - pg.bounds[0], 2), round(pg.bounds[3] - pg.bounds[1], 2)],
                "z_min": 0.0,
                "z_max": 0.1,
                "center_svbc": [round(c.x, 2), round(c.y, 2)],
                "center_ll": [round(clat, 7), round(clon, 7)],
                "bounds_ll": geom_bounds_ll(pg),
                "obj_count": 0,
                "obj_vis": 0,
                "obj_hid": 0,
                "verts": 0,
                "polys": 0,
                "is_bg": False,
                "is_legacy": False,
                "is_ref": True,
                "is_veg": False,
                "anomaly_tag": None,
                "blends": [BLEND_KEYS["M3"]],
                "scripts": ["scripts/modulos/m3_macro_zona_deportiva/analisis_satelital_m3.py"],
                "pdfs": ["01_Entregables y Finales/Planos_IUAC_Area_Deportiva.pdf", "01_Entregables y Finales/Planos_IUAC_Comedor.pdf"],
                "sample_objects": [],
                "geometry": gj,
            })

    return ref_zones


def scan_blends_inventory() -> list[dict[str, Any]]:
    catalogo_map: dict[str, dict[str, Any]] = {}
    if CATALOGO_JSON.is_file():
        cat = json.loads(CATALOGO_JSON.read_text(encoding="utf-8"))
        for e in cat.get("entradas", []):
            catalogo_map[e["archivo_limpio"]] = e
            catalogo_map[Path(e["ruta_tecnica_blend"]).name] = e

    seen: set[str] = set()
    items: list[dict[str, Any]] = []
    scan_dirs = [
        ("repo_base", PROJECT_ROOT / "escenas", False),
        ("drive_trabajo", G_DRIVE_ROOT / "escenas" / "trabajo", True),
        ("drive_nombres_claros", G_DRIVE_ROOT / "01_Entregables y Finales" / "Escenas_3D_Nombres_Claros", False),
    ]
    for group, base, rec in scan_dirs:
        if not base.is_dir():
            continue
        files = sorted(base.rglob("*.blend") if rec else base.glob("*.blend"))
        for p in files:
            ps = str(p)
            if ps in seen:
                continue
            seen.add(ps)
            st = p.stat()
            meta = catalogo_map.get(p.name, {})
            items.append({
                "name": p.name,
                "path": ps,
                "drive_group": group,
                "size_mb": round(st.st_size / (1024 * 1024), 2),
                "mtime": dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
                "codigo": meta.get("codigo_interno", ""),
                "nombre_claro": meta.get("nombre_claro", p.stem),
                "tipo": meta.get("tipo", group),
                "que_contiene": meta.get("que_contiene", ""),
            })
    return items


def scan_scripts_inventory(subzone_scripts: dict[str, list[str]]) -> list[dict[str, Any]]:
    # Mapa inverso script -> subzone_ids
    script_to_zones: dict[str, list[str]] = defaultdict(list)
    for sid, scs in subzone_scripts.items():
        for sc in scs:
            script_to_zones[sc.replace("\\", "/")].append(sid)

    items: list[dict[str, Any]] = []
    for folder, recurse in (
        (PROJECT_ROOT / "scripts", False),
        (PROJECT_ROOT / "scripts" / "modulos", True),
        (PROJECT_ROOT / "scripts" / "realismo", False),
        (PROJECT_ROOT / "03_Recursos y Scripts" / "Scripts", False),
    ):
        if not folder.is_dir():
            continue
        files = sorted(folder.rglob("*.py") if recurse else folder.glob("*.py"))
        for f in files:
            if "__pycache__" in f.parts:
                continue
            rel = f.relative_to(PROJECT_ROOT).as_posix()
            txt = f.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r'"""(.*?)"""', txt, re.S)
            desc = ""
            if m:
                lines = [ln.strip() for ln in m.group(1).strip().splitlines() if ln.strip() and not ln.strip().endswith(".py")]
                desc = " ".join(lines[:2])[:180]
            items.append({
                "name": f.name,
                "path": rel,
                "abs_path": str(f),
                "folder": f.parent.relative_to(PROJECT_ROOT).as_posix(),
                "size_kb": round(f.stat().st_size / 1024.0, 1),
                "desc": desc,
                "zone_ids": sorted(set(script_to_zones.get(rel, []))),
            })
    return items


def run_stage2(raw_path: Path) -> None:
    import shapely
    from shapely.ops import unary_union
    from shapely.strtree import STRtree

    print(f"[STAGE 2] Cargando dump: {raw_path} ({raw_path.stat().st_size / (1024*1024):.2f} MB) | Shapely {shapely.__version__}")
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    objs = raw["objects"]

    # Verificación geodésica numérica contra svbc_iuac_ortho_z19_bounds.json
    if ORTHO_Z19_JSON.is_file():
        zb = json.loads(ORTHO_Z19_JSON.read_text(encoding="utf-8"))
        c_lat, c_lon = xy_to_latlon(float(zb["x_max_m"]), float(zb["y_max_m"]))
        err_lat_m = abs(c_lat - float(zb["north_lat"])) * _R_M * math.pi / 180.0
        err_lon_m = abs(c_lon - float(zb["east_lon"])) * _R_N * _COS_PHI0 * math.pi / 180.0
        print(f"[GEODESIA CHECK z19 NE] err_lat={err_lat_m:.4f} m | err_lon={err_lon_m:.4f} m")

    # 1) Construir polígonos Shapely por objeto y agrupar en sub-zonas
    obj_records: list[dict[str, Any]] = []
    sub_meta: dict[str, dict[str, Any]] = {}
    sub_polys: dict[str, list[Any]] = defaultdict(list)
    sub_objs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    unclassified = 0

    for obj in objs:
        cls = classify_object(obj)
        if not cls["subzone_id"]:
            unclassified += 1
        sid = cls["subzone_id"]
        poly = build_object_polygon(obj)
        if poly is None or poly.is_empty:
            continue

        obj["cls"] = cls
        obj["poly"] = poly
        obj_records.append(obj)

        sub_polys[sid].append(poly)
        sub_objs[sid].append(obj)
        if sid not in sub_meta:
            sub_meta[sid] = {
                "id": sid,
                "module_id": cls["module_id"],
                "label": cls["label"],
                "z_cat": cls["z_cat"],
                "blends": [BLEND_KEYS.get(k, k) for k in cls["blends"]],
                "scripts": cls["scripts"],
                "pdfs": cls["pdfs"],
                "is_bg": cls["is_bg"],
                "is_legacy": cls["is_legacy"],
                "is_veg": cls["is_veg"],
                "anomaly_tag": cls["anomaly_tag"],
            }
        else:
            # Acumular anomaly_tag si aparece stale_mw o orphan_at_origin
            if cls["anomaly_tag"] and not sub_meta[sid]["anomaly_tag"]:
                sub_meta[sid]["anomaly_tag"] = cls["anomaly_tag"]

    print(f"[GEOM] Objetos con polígono válido: {len(obj_records)} / {len(objs)} | Sub-zonas: {len(sub_meta)} | Sin clasificar: {unclassified}")

    # 2) Uniones Shapely por Sub-Zona
    zones_out: list[dict[str, Any]] = []
    sub_union_map: dict[str, Any] = {}
    mod_color_idx: Counter[str] = Counter()
    subzone_scripts: dict[str, list[str]] = {}

    for sid in sorted(sub_meta.keys()):
        meta = sub_meta[sid]
        pols = sub_polys[sid]
        olist = sub_objs[sid]
        u = make_valid_2d(unary_union(pols))
        if u is None or u.is_empty:
            continue
        sub_union_map[sid] = u
        mid = meta["module_id"]

        # Simplificación adaptativa para fidelidad total y tamaño compacto
        if meta["is_bg"] and u.area > 5_000_000:
            simp = 25.0
        elif meta["is_bg"]:
            simp = 0.50
        elif mid in ("M1", "M2", "M5", "M6"):
            simp = 0.03
        elif mid == "M3":
            simp = 0.08
        elif u.area > 200_000:
            simp = 0.50
        else:
            simp = 0.12

        gj = geom_to_geojson_wgs84(u, simplify_m=simp)
        if gj is None:
            continue

        b = u.bounds
        c = u.centroid
        clat, clon = xy_to_latlon(c.x, c.y)
        z0 = min(o["z_min"] for o in olist)
        z1 = max(o["z_max"] for o in olist)
        vis_cnt = sum(1 for o in olist if o["visible"])
        hid_cnt = len(olist) - vis_cnt
        cols_cnt = Counter(o["col"] for o in olist)
        top_col = cols_cnt.most_common(1)[0][0]
        total_verts = sum(o.get("verts", 0) for o in olist)
        total_polys = sum(o.get("polys", 0) for o in olist)
        stale_cnt = sum(1 for o in olist if o.get("stale_mw"))

        # Color coherente por módulo con ligero salto en sub-zonas
        base_col = MODULE_META[mid]["color"]
        color = base_col if mid in ("REF", "OCULTOS") else SUBZONE_PALETTE[mod_color_idx[mid] % len(SUBZONE_PALETTE)]
        if meta["anomaly_tag"] == "orphan_at_origin":
            color = "#ef4444"
        elif meta["anomaly_tag"] == "stale_matrix_world":
            color = "#f97316"
        mod_color_idx[mid] += 1

        subzone_scripts[sid] = meta["scripts"]
        zones_out.append({
            "id": sid,
            "module_id": mid,
            "label": meta["label"],
            "color": color,
            "z_cat": meta["z_cat"],
            "collection": top_col,
            "all_collections": [k for k, _ in cols_cnt.most_common(5)],
            "area_m2": round(float(u.area), 2),
            "perim_m": round(float(u.length), 2),
            "bbox_svbc": [round(float(v), 2) for v in b],
            "dx_dy": [round(float(b[2] - b[0]), 2), round(float(b[3] - b[1]), 2)],
            "z_min": round(float(z0), 2),
            "z_max": round(float(z1), 2),
            "center_svbc": [round(float(c.x), 2), round(float(c.y), 2)],
            "center_ll": [round(clat, 7), round(clon, 7)],
            "bounds_ll": geom_bounds_ll(u),
            "obj_count": len(olist),
            "obj_vis": vis_cnt,
            "obj_hid": hid_cnt,
            "stale_mw_count": stale_cnt,
            "verts": int(total_verts),
            "polys": int(total_polys),
            "is_bg": meta["is_bg"],
            "is_legacy": meta["is_legacy"],
            "is_ref": False,
            "is_veg": meta["is_veg"],
            "anomaly_tag": meta["anomaly_tag"],
            "blends": meta["blends"],
            "scripts": meta["scripts"],
            "pdfs": meta["pdfs"],
            "sample_objects": [o["name"] for o in sorted(olist, key=lambda x: -x["poly"].area)[:12]],
            "geometry": gj,
        })

    # Añadir capas de referencia (no entran en colisiones)
    ref_zones = build_reference_layers()
    for rz in ref_zones:
        subzone_scripts[rz["id"]] = rz["scripts"]
    zones_out.extend(ref_zones)

    # 3) Macro-Zonas (1 polígono real por módulo M1..M6, INT_B, 09R, excluyendo background/legacy)
    macro_out: list[dict[str, Any]] = []
    for mid in ("M4", "M3", "INT_B", "M1", "M6", "M5", "M2", "09R"):
        m_polys = [sub_union_map[sid] for sid, meta in sub_meta.items()
                   if meta["module_id"] == mid and not meta["is_bg"] and not meta["is_legacy"]
                   and sid in sub_union_map and meta["anomaly_tag"] != "orphan_at_origin"]
        if not m_polys:
            continue
        mu = make_valid_2d(unary_union(m_polys))
        if not mu:
            continue
        simp_m = 0.25 if mid in ("M4", "M3", "INT_B", "09R") else 0.06
        gj = geom_to_geojson_wgs84(mu, simplify_m=simp_m)
        if not gj:
            continue
        c = mu.centroid
        clat, clon = xy_to_latlon(c.x, c.y)
        z_s = [z for z in zones_out if z["module_id"] == mid and not z["is_bg"] and not z["is_legacy"]]
        macro_out.append({
            "id": f"MACRO_{mid}",
            "module_id": mid,
            "label": MODULE_META[mid]["label"],
            "color": MODULE_META[mid]["color"],
            "area_m2": round(float(mu.area), 2),
            "perim_m": round(float(mu.length), 2),
            "bbox_svbc": [round(float(v), 2) for v in mu.bounds],
            "dx_dy": [round(float(mu.bounds[2] - mu.bounds[0]), 2), round(float(mu.bounds[3] - mu.bounds[1]), 2)],
            "z_min": min(z["z_min"] for z in z_s),
            "z_max": max(z["z_max"] for z in z_s),
            "center_svbc": [round(float(c.x), 2), round(float(c.y), 2)],
            "center_ll": [round(clat, 7), round(clon, 7)],
            "bounds_ll": geom_bounds_ll(mu),
            "subzone_count": len(z_s),
            "obj_count": sum(z["obj_count"] for z in z_s),
            "geometry": gj,
        })

    # 4) Motor EXACTO de Detección de Colisiones y Superposiciones (Shapely STRtree)
    print("[COLISIONES] Indexando objetos visibles no-background...")
    coll_objs = [
        o for o in obj_records
        if o["visible"] and not o["cls"]["is_bg"] and not o["cls"]["is_legacy"]
        and o["poly"].area >= 0.02
    ]
    geoms = [o["poly"] for o in coll_objs]
    tree = STRtree(geoms)

    # Agrupación: (sidA, sidB, kind) -> {'polys': [], 'pairs': [], 'z_lo':, 'z_hi':}
    groups: dict[tuple[str, str, str], dict[str, Any]] = {}
    pair_checked = 0
    pair_hit = 0

    for i, obj_a in enumerate(coll_objs):
        poly_a = geoms[i]
        sid_a = obj_a["cls"]["subzone_id"]
        za0, za1 = obj_a["z_min"], obj_a["z_max"]
        dz_a = za1 - za0
        # Shapely 2.x query returns integer indices
        hits = tree.query(poly_a, predicate="intersects")
        for j_raw in hits:
            j = int(j_raw)
            if j <= i:
                continue
            obj_b = coll_objs[j]
            sid_b = obj_b["cls"]["subzone_id"]
            if sid_a == sid_b:
                continue
            pair_checked += 1
            try:
                inter = poly_a.intersection(geoms[j])
                inter = make_valid_2d(inter)
            except Exception:
                continue
            if inter is None or inter.is_empty:
                continue
            area = float(inter.area)
            if area < 0.04:
                continue

            zb0, zb1 = obj_b["z_min"], obj_b["z_max"]
            dz_b = zb1 - zb0
            z_ov = min(za1, zb1) - max(za0, zb0)
            z_gap = max(za0, zb0) - min(za1, zb1)

            if z_ov > 0.05 and not (z_ov <= 0.08 and max(dz_a, dz_b) < 0.30 and area > 0.5):
                kind = "colision_3d"
            elif z_gap <= 0.06 and area >= 0.25:
                kind = "z_fighting"
            elif z_gap > 0.06 and area >= 0.25:
                kind = "solape_2d_vertical"
            else:
                continue

            pair_hit += 1
            if sid_a < sid_b:
                k_a, k_b, oa, ob = sid_a, sid_b, obj_a, obj_b
            else:
                k_a, k_b, oa, ob = sid_b, sid_a, obj_b, obj_a

            key = (k_a, k_b, kind)
            if key not in groups:
                groups[key] = {
                    "polys": [],
                    "pairs": [],
                    "z_lo": float("inf"),
                    "z_hi": float("-inf"),
                    "max_z_ov": -999.0,
                    "min_z_gap": 999.0,
                    "pair_count": 0,
                }
            g = groups[key]
            g["polys"].append(inter)
            g["pair_count"] += 1
            g["z_lo"] = min(g["z_lo"], max(oa["z_min"], ob["z_min"]))
            g["z_hi"] = max(g["z_hi"], min(oa["z_max"], ob["z_max"]))
            g["max_z_ov"] = max(g["max_z_ov"], z_ov)
            g["min_z_gap"] = min(g["min_z_gap"], max(0.0, z_gap))
            g["pairs"].append({
                "a": oa["name"],
                "b": ob["name"],
                "area_m2": round(area, 2),
                "z_ov": round(z_ov, 3),
                "z_gap": round(max(0.0, z_gap), 3),
                "za": [round(oa["z_min"], 2), round(oa["z_max"], 2)],
                "zb": [round(ob["z_min"], 2), round(ob["z_max"], 2)],
            })

    print(f"[COLISIONES] Pares evaluados={pair_checked} | Impactos={pair_hit} | Grupos={len(groups)}")

    # Construir lista ordenada de colisiones con geometría exacta GeoJSON
    sub_area_map = {z["id"]: z["area_m2"] for z in zones_out}
    sub_mod_map = {z["id"]: z["module_id"] for z in zones_out}
    sub_lbl_map = {z["id"]: z["label"] for z in zones_out}
    sub_veg_map = {z["id"]: z.get("is_veg", False) for z in zones_out}

    kind_rank = {"colision_3d": 0, "z_fighting": 1, "solape_2d_vertical": 2}
    collisions_raw: list[dict[str, Any]] = []
    for (ka, kb, kind), g in groups.items():
        u = make_valid_2d(unary_union(g["polys"]))
        if u is None or u.is_empty or u.area < 0.05:
            continue
        area = float(u.area)
        ma, mb = sub_mod_map.get(ka, ""), sub_mod_map.get(kb, "")
        cross = (ma != mb)
        is_veg = bool(sub_veg_map.get(ka) or sub_veg_map.get(kb))
        denom = max(0.1, min(sub_area_map.get(ka, area), sub_area_map.get(kb, area)))
        pct_min = min(100.0, area / denom * 100.0)
        g["pairs"].sort(key=lambda x: -x["area_m2"])
        collisions_raw.append({
            "a_id": ka,
            "b_id": kb,
            "a_label": sub_lbl_map.get(ka, ka),
            "b_label": sub_lbl_map.get(kb, kb),
            "a_mod": ma,
            "b_mod": mb,
            "kind": kind,
            "cross_module": cross,
            "involves_veg": is_veg,
            "area_m2": round(area, 2),
            "pct_of_smaller": round(pct_min, 1),
            "pair_count": g["pair_count"],
            "z_ov_max": round(float(g["max_z_ov"]), 3),
            "z_gap_min": round(float(g["min_z_gap"]), 3),
            "z_range": [round(float(g["z_lo"]), 2), round(float(g["z_hi"]), 2)] if g["z_lo"] <= g["z_hi"] else [round(float(g["z_hi"]), 2), round(float(g["z_lo"]), 2)],
            "top_pairs": g["pairs"][:12],
            "geom": u,
        })

    # Prioridad: inter-módulo colision_3d no-veg, luego colision_3d, luego z_fighting, luego solape_2d
    collisions_raw.sort(key=lambda x: (
        kind_rank[x["kind"]],
        0 if (x["cross_module"] and not x["involves_veg"]) else (1 if not x["involves_veg"] else 2),
        -x["area_m2"],
    ))

    # Limitar geometrías exportadas a top 180 por tipo si hubiera cientos, manteniendo conteos totales
    counts_by_kind = Counter(c["kind"] for c in collisions_raw)
    collisions_out: list[dict[str, Any]] = []
    kept_by_kind: Counter[str] = Counter()
    for c in collisions_raw:
        k = c["kind"]
        cap = 160 if k == "colision_3d" else (120 if k == "z_fighting" else 90)
        if kept_by_kind[k] >= cap:
            continue
        simp = 0.04 if c["geom"].area < 50 else (0.12 if c["geom"].area < 2000 else 0.40)
        gj = geom_to_geojson_wgs84(c["geom"], simplify_m=simp)
        if not gj:
            continue
        kept_by_kind[k] += 1
        cent = c["geom"].centroid
        clat, clon = xy_to_latlon(cent.x, cent.y)
        collisions_out.append({
            "id": f"COL_{len(collisions_out) + 1:03d}",
            "a_id": c["a_id"],
            "b_id": c["b_id"],
            "a_label": c["a_label"],
            "b_label": c["b_label"],
            "a_mod": c["a_mod"],
            "b_mod": c["b_mod"],
            "kind": k,
            "cross_module": c["cross_module"],
            "involves_veg": c["involves_veg"],
            "area_m2": c["area_m2"],
            "pct_of_smaller": c["pct_of_smaller"],
            "pair_count": c["pair_count"],
            "z_ov_max": c["z_ov_max"],
            "z_gap_min": c["z_gap_min"],
            "z_range": c["z_range"],
            "center_svbc": [round(cent.x, 2), round(cent.y, 2)],
            "center_ll": [round(clat, 7), round(clon, 7)],
            "bounds_ll": geom_bounds_ll(c["geom"]),
            "top_pairs": c["top_pairs"],
            "geometry": gj,
        })

    # 5) Anomalías Automáticas
    anomalies_out: list[dict[str, Any]] = []
    # a) Huérfanos M6 en (0, 0)
    m6_orph = [o for o in obj_records if o["cls"]["subzone_id"] == "M6_ANOMALIA_Huerfanos_0_0"]
    if m6_orph:
        u_o = make_valid_2d(unary_union([o["poly"] for o in m6_orph]))
        c_o = u_o.centroid
        clat, clon = xy_to_latlon(c_o.x, c_o.y)
        anomalies_out.append({
            "id": "ANOM_M6_ORPHANS_0_0",
            "severity": "alta",
            "title": f"M6 · {len(m6_orph)} objetos huérfanos en origen SVBC (0, 0)",
            "zone_id": "M6_ANOMALIA_Huerfanos_0_0",
            "desc": "Objetos sin padre dentro de `M6_PB_RAO_Corregido` quedaron sin emparentar a `INT_FINAL_Edificio_IUAC_Root` y flotan en el origen (0, 0) de SVBC, fuera del edificio IUAC (~55 m al SE).",
            "objects": [o["name"] for o in m6_orph],
            "center_svbc": [round(c_o.x, 2), round(c_o.y, 2)],
            "center_ll": [round(clat, 7), round(clon, 7)],
            "bounds_ll": geom_bounds_ll(u_o),
            "bbox_svbc": [round(v, 2) for v in u_o.bounds],
        })

    # b) Objetos con matrix_world obsoleta (colecciones ocultas)
    stale_objs = [o for o in obj_records if o.get("stale_mw")]
    if stale_objs:
        by_col = defaultdict(list)
        for o in stale_objs:
            by_col[o["col"]].append(o)
        for col_n, lst in by_col.items():
            u_s = make_valid_2d(unary_union([o["poly"] for o in lst]))
            c_s = u_s.centroid
            clat, clon = xy_to_latlon(c_s.x, c_s.y)
            raw_b = lst[0].get("raw_mw_bbox")
            raw_ll = None
            if raw_b:
                rla0, rlo0 = xy_to_latlon(raw_b[0], raw_b[2])
                rla1, rlo1 = xy_to_latlon(raw_b[1], raw_b[3])
                raw_ll = [round((rla0 + rla1) * 0.5, 7), round((rlo0 + rlo1) * 0.5, 7)]
            anomalies_out.append({
                "id": f"ANOM_STALE_{col_n}",
                "severity": "media",
                "title": f"{col_n} · {len(lst)} objetos con matrix_world obsoleta",
                "zone_id": col_n if col_n in sub_union_map else "M2_Sim_Estado_SIMULADOR",
                "desc": f"Al estar la colección `{col_n}` oculta (`hide_viewport=True`), Blender no evaluó `matrix_world` (los reporta cerca de su origen local). Este mapa reconstruyó su posición real con `parent.matrix_world @ matrix_local`.",
                "objects": [o["name"] for o in lst[:15]],
                "center_svbc": [round(c_s.x, 2), round(c_s.y, 2)],
                "center_ll": [round(clat, 7), round(clon, 7)],
                "bounds_ll": geom_bounds_ll(u_s),
                "stale_raw_ll": raw_ll,
                "max_delta_m": max(o["stale_delta_m"] for o in lst),
            })

    # c) Legacy ocultos notables
    for zid, title, desc in (
        ("OC_Terminal_2_FSX", "Terminal_2 FSX oculto (reemplazado por INT_A)", "Malla heredada oculta bajo el edificio IUAC actual; su huella se puede encender en la capa Ocultos/Legacy."),
        ("OC_Artefactos_0d_AvAero", "11 artefactos blancos ocultos en Av. Aeropuerto (#0d)", "Props huérfanos desplazados ~150 m desde Cendy SE ocultados por `auditar_y_mejorar_zona_deportiva_polyhaven.py`."),
        ("OC_M3_FK_Cont_Legacy", "90 primitivas FoodKart ocultas (M3_FK_Cont_*)", "Contenedores primitivos reemplazados por 10 contenedores ISO 20ft 3D instanciados en `mejorar_foodkart_y_cerca_deportiva.py`."),
    ):
        if zid in sub_union_map:
            u_l = sub_union_map[zid]
            c_l = u_l.centroid
            clat, clon = xy_to_latlon(c_l.x, c_l.y)
            anomalies_out.append({
                "id": f"ANOM_{zid}",
                "severity": "info",
                "title": title,
                "zone_id": zid,
                "desc": desc,
                "objects": [o["name"] for o in sub_objs[zid][:12]],
                "center_svbc": [round(c_l.x, 2), round(c_l.y, 2)],
                "center_ll": [round(clat, 7), round(clon, 7)],
                "bounds_ll": geom_bounds_ll(u_l),
            })

    # 6) Inventarios en disco y Overlays calibrados
    blends_inv = scan_blends_inventory()
    scripts_inv = scan_scripts_inventory(subzone_scripts)
    overlays = generate_ortho_overlays()

    # Estadísticas de colisión por sub-zona
    coll_count_by_zone: Counter[str] = Counter()
    for c in collisions_raw:
        if c["kind"] in ("colision_3d", "z_fighting"):
            coll_count_by_zone[c["a_id"]] += 1
            coll_count_by_zone[c["b_id"]] += 1
    for z in zones_out:
        z["collision_count"] = coll_count_by_zone.get(z["id"], 0)

    # 7) Exportación final
    payload = {
        "meta": {
            "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "blend_source": raw["blend_path"],
            "blender_version": ".".join(str(v) for v in raw["blender_version"]),
            "origin_lat": ORIGIN_LAT,
            "origin_lon": ORIGIN_LON,
            "r_n": _R_N,
            "r_m": _R_M,
            "cos_phi0": _COS_PHI0,
            "inta_transform": {
                "loc_x": INTA_LOC_X,
                "loc_y": INTA_LOC_Y,
                "loc_z": INTA_LOC_Z,
                "rot_z_deg": INTA_ROT_Z_DEG,
            },
            "total_scene_objects": raw["total_scene_objects"],
            "extracted_objects": raw["extracted_count"],
            "polygonized_objects": len(obj_records),
            "non_inst_empties": raw["non_inst_empties"],
            "zero_vert_meshes": raw["zero_vert_meshes"],
            "skipped_types": raw["skipped_types"],
            "unclassified_objects": unclassified,
            "collision_totals": dict(counts_by_kind),
            "collision_exported": dict(kept_by_kind),
            "collision_cross_module_3d": sum(1 for c in collisions_raw if c["kind"] == "colision_3d" and c["cross_module"] and not c["involves_veg"]),
            "zone_count": len(zones_out),
            "macro_count": len(macro_out),
            "anomaly_count": len(anomalies_out),
            "blend_count": len(blends_inv),
            "script_count": len(scripts_inv),
        },
        "modules": MODULE_META,
        "overlays": overlays,
        "zones": zones_out,
        "macros": macro_out,
        "collisions": collisions_out,
        "anomalies": anomalies_out,
        "blends": blends_inv,
        "scripts": scripts_inv,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    json_path = DATA_DIR / "audit_data.json"
    js_path = DATA_DIR / "audit_data.js"
    txt = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    json_path.write_text(txt, encoding="utf-8")
    js_path.write_text(f"window.IUAC_AUDIT_DATA = {txt};\n", encoding="utf-8")

    print("=" * 72)
    print(f"[EXPORT OK] audit_data.json = {json_path.stat().st_size / (1024*1024):.2f} MB")
    print(f"[EXPORT OK] audit_data.js   = {js_path.stat().st_size / (1024*1024):.2f} MB")
    print(f"  Zonas: {len(zones_out)} | Macros: {len(macro_out)} | Colisiones totales: {dict(counts_by_kind)} | Exportadas: {dict(kept_by_kind)}")
    print(f"  Anomalías: {len(anomalies_out)} | Blends: {len(blends_inv)} | Scripts: {len(scripts_inv)}")
    print("  --- TOP 12 COLISIONES 3D (sin vegetación) ---")
    c3d_nv = [c for c in collisions_raw if c["kind"] == "colision_3d" and not c["involves_veg"]][:12]
    for c in c3d_nv:
        print(f"    [{'CROSS' if c['cross_module'] else 'INTRA'}] {c['a_id']} <-> {c['b_id']} | area={c['area_m2']} m2 | z_ov={c['z_ov_max']}m | pairs={c['pair_count']} | ex: {c['top_pairs'][0]['a']} x {c['top_pairs'][0]['b']}")
    print("  --- TOP 10 Z-FIGHTING (sin vegetación) ---")
    zf_nv = [c for c in collisions_raw if c["kind"] == "z_fighting" and not c["involves_veg"]][:10]
    for c in zf_nv:
        print(f"    [{'CROSS' if c['cross_module'] else 'INTRA'}] {c['a_id']} <-> {c['b_id']} | area={c['area_m2']} m2 | gap={c['z_gap_min']}m | pairs={c['pair_count']} | ex: {c['top_pairs'][0]['a']} x {c['top_pairs'][0]['b']}")
    print("=" * 72)


def main() -> None:
    # Detectar ejecución dentro de Blender
    if "--blender-extract" in sys.argv:
        idx = sys.argv.index("--blender-extract")
        run_blender_extract(sys.argv[idx + 1])
        return

    parser = argparse.ArgumentParser(description="Auditoría espacial satelital de 09_MAESTRO_REALISMO.blend")
    parser.add_argument("--blend", default=str(DEFAULT_BLEND))
    parser.add_argument("--skip-blender", action="store_true")
    parser.add_argument("--keep-raw", action="store_true")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not args.skip_blender:
        blend_path = Path(args.blend)
        if not blend_path.is_file():
            raise FileNotFoundError(f"No existe el .blend: {blend_path}")
        if not BLENDER_EXE.is_file():
            raise FileNotFoundError(f"No existe Blender 3.6: {BLENDER_EXE}")
        cmd = [
            str(BLENDER_EXE),
            "--factory-startup",
            "-b",
            str(blend_path),
            "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--",
            "--blender-extract", str(RAW_DUMP_PATH),
        ]
        print("[STAGE 1] Ejecutando Blender 3.6 headless (solo lectura)...")
        proc = subprocess.run(cmd, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"Blender falló con código {proc.returncode}")

    if not RAW_DUMP_PATH.is_file():
        raise FileNotFoundError(f"No existe dump intermedio: {RAW_DUMP_PATH}")

    run_stage2(RAW_DUMP_PATH)

    if not args.keep_raw and RAW_DUMP_PATH.is_file():
        RAW_DUMP_PATH.unlink()
        print("[LIMPIEZA] Dump temporal eliminado.")


if __name__ == "__main__":
    main()
