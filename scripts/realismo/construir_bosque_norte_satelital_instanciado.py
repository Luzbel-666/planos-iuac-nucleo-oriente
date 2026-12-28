#!/usr/bin/env python3
"""
scripts/realismo/construir_bosque_norte_satelital_instanciado.py

Instancia de forma 100% idempotente la gran seccion arborea al Norte de SVBC
(Canal de Alivio, meandros gigantes del Rio Neveri, corredor ribereño de 4+ km,
cerro arbolado urbano Norte, bosque NO, estribaciones NE y setos cercanos a
Hangares Norte / Av. Paparoni / cabecera 20), a partir del analisis satelital
precomputado en `escenas/assets/entorno_50km/bosque_norte_satelital_candidates.npz`.

Garantias de rendimiento y calidad:
  - Exclusivamente Geometry Nodes `Instance on Points` (SIN `Realize Instances`).
  - Tier 1 cercano (`<= 3,000` pts): reutiliza `_Tpl_shade_tree_a` (0 RAM nueva de geometria).
  - Tier 2 gigante (`<= 38,000` pts): 3 arquetipos multi-lobulo ligeros (34-56 tris)
    en `_Tpl_Bosque_Norte_Inst` con tinte aereo `canopy_tint` muestreado de satelite.
  - 0 texturas de imagen nuevas en el `.blend` (PBR procedural).
  - Exclusiones rasterizadas en vivo (+32 m pistas, +20 m edificios/hangares,
    +12 m vialidad publica) + deduplicacion espacial contra TODOS los bosques previos.
  - Guardado atomico `.tmp.blend` -> `os.replace`, `compress=True`.

Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS (cero dependencia de PIL).
"""
from __future__ import annotations

import argparse
import ctypes
import gc
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_NPZ = REPO_ROOT / "escenas" / "assets" / "entorno_50km" / "bosque_norte_satelital_candidates.npz"

COL_NEAR = "Realismo_Bosque_Norte_Cercano"
COL_GIANT = "Realismo_Bosque_Norte_Gigante"
COL_TPL = "_Tpl_Bosque_Norte_Inst"

PARENT_NEAR = "SEC_06_Vegetacion_y_Suelos_Cercanos"
PARENT_GIANT = "Realismo_Entorno_50km"
PARENT_GIANT_FALLBACK = "SEC_07_Entorno_50km_y_Horizonte"

TERRAIN_EXACT_NAMES = (
    "Horizonte_Satelite_SVBC_48km",
    "SVBC_Terreno_Satelital",
    "M4_Terreno_Ortofoto_IUAC_z18",
    "M4_Terreno_Ortofoto_IUAC_z19",
)
TERRAIN_PREFIXES = (
    "B3_Terreno_Extension_",
    "Cerro_",
    "Cordon_",
    "Estribacion_",
    "Serrania_",
    "Fondo_Valle_",
)

PAVED_COLS = ("02_Pistas_Calles_Plataformas", "M4_SVBC_Pistas_PBR")
BLDG_COLS = ("03_Edificios_Terminales_IUAC",)
BLDG_EXACT = ("SVBC_Terminal",)
BLDG_PREFIXES = ("HANAGARES_", "M4_Edif_", "M4_SENIAT_", "Ent50k_CONAS_")
ROAD_COLS = ("06_Ext_Vialidad_y_Entorno",)
ROAD_PREFIXES = ("M3_Av_", "B3_SEG09C_", "INTB_Av_", "INTB_Aero_Bulevar", "Vialidad_", "Asfalto_", "Via_")


def _get_rss_mb() -> float:
    if sys.platform == "win32":
        try:
            class _PMC(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.c_ulong),
                    ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]
            pmc = _PMC()
            pmc.cb = ctypes.sizeof(_PMC)
            k32 = ctypes.windll.kernel32
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            h = k32.GetCurrentProcess()
            fn = getattr(k32, "K32GetProcessMemoryInfo", None) or ctypes.windll.psapi.GetProcessMemoryInfo
            fn.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PMC), ctypes.c_ulong]
            fn.restype = ctypes.c_int
            if fn(h, ctypes.byref(pmc), pmc.cb):
                return pmc.WorkingSetSize / 1048576.0
        except Exception:
            pass
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return float(line.split()[1]) / 1024.0
    except Exception:
        pass
    return -1.0


def _bsdf_input(bsdf: Any, *names: str) -> Any:
    for nm in names:
        s = bsdf.inputs.get(nm)
        if s is not None:
            return s
    return None


def _ensure_gn_socket(ng: Any, name: str, socket_type: str, in_out: str) -> None:
    if hasattr(ng, "interface"):
        for item in ng.interface.items_tree:
            if item.item_type == "SOCKET" and item.in_out == in_out and item.name == name:
                return
        ng.interface.new_socket(name=name, in_out=in_out, socket_type=socket_type)
    else:
        col = ng.inputs if in_out == "INPUT" else ng.outputs
        if name not in col:
            col.new(socket_type, name)


def _named_attr_output(node: Any, want_type: str) -> Any:
    for out in node.outputs:
        if out.name == "Attribute" and out.type == want_type and getattr(out, "enabled", True):
            return out
    for out in node.outputs:
        if out.name == "Attribute" and out.type == want_type:
            return out
    return node.outputs[0]


def _remove_collection_recursive(name: str) -> None:
    col = bpy.data.collections.get(name)
    if col is None:
        return
    for ch in list(col.children):
        _remove_collection_recursive(ch.name)
    for obj in list(col.objects):
        data = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if data is not None and data.users == 0 and isinstance(data, bpy.types.Mesh):
            bpy.data.meshes.remove(data)
    bpy.data.collections.remove(col)


def _cleanup_own_datablocks() -> None:
    for cname in (COL_NEAR, COL_GIANT, COL_TPL):
        _remove_collection_recursive(cname)
    for ng in list(bpy.data.node_groups):
        if ng.name.startswith("GN_BosqueNorte_") and ng.users == 0:
            bpy.data.node_groups.remove(ng)
    for mat in list(bpy.data.materials):
        if mat.name.startswith("Mat_BosqueNorte_") and mat.users == 0:
            bpy.data.materials.remove(mat)
    for me in list(bpy.data.meshes):
        if me.name.startswith("BosqueNorte_") and me.users == 0:
            bpy.data.meshes.remove(me)


def _create_collection(name: str, parent: bpy.types.Collection, hide_vp: bool = False, hide_r: bool = False) -> bpy.types.Collection:
    col = bpy.data.collections.new(name)
    parent.children.link(col)
    col.hide_viewport = hide_vp
    col.hide_render = hide_r
    return col


def _mix_rgba_node(nt: bpy.types.NodeTree, blend_type: str = "MIX", loc: tuple[float, float] = (0.0, 0.0)):
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = blend_type
        n.clamp_factor = True
        n.location = loc
        return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
    except Exception:
        n = nt.nodes.new("ShaderNodeMixRGB")
        n.blend_type = blend_type
        n.location = loc
        return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]


def _make_canopy_mat(
    name: str,
    stops: list[tuple[float, tuple[float, float, float, float]]],
    roughness: float = 0.88,
    bump_strength: float = 0.48,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (860, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (520, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = 0.0
    sp = _bsdf_input(bsdf, "Specular IOR Level", "Specular")
    if sp is not None:
        sp.default_value = 0.11

    oi = nt.nodes.new("ShaderNodeObjectInfo")
    oi.location = (-740, 220)

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-460, 220)
    cr = ramp.color_ramp
    cr.interpolation = "LINEAR"
    while len(cr.elements) > 2:
        cr.elements.remove(cr.elements[-1])
    cr.elements[0].position = stops[0][0]
    cr.elements[0].color = stops[0][1]
    cr.elements[1].position = stops[-1][0]
    cr.elements[1].color = stops[-1][1]
    for pos, rgba in stops[1:-1]:
        el = cr.elements.new(pos)
        el.color = rgba
    nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])

    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.location = (-460, -20)
    attr.attribute_type = "INSTANCER"
    attr.attribute_name = "canopy_tint"

    _, mfac, m1, m2, mout = _mix_rgba_node(nt, "MIX", (-120, 120))
    mfac.default_value = 0.34
    nt.links.new(ramp.outputs["Color"], m1)
    nt.links.new(attr.outputs["Color"], m2)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-720, -280)
    ns1 = nt.nodes.new("ShaderNodeTexNoise")
    ns1.location = (-460, -260)
    ns1.inputs["Scale"].default_value = 1.65
    ns1.inputs["Detail"].default_value = 5.0
    ns1.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], ns1.inputs["Vector"])

    ns_rng = nt.nodes.new("ShaderNodeMapRange")
    ns_rng.clamp = True
    ns_rng.location = (-200, -260)
    ns_rng.inputs["From Min"].default_value = 0.24
    ns_rng.inputs["From Max"].default_value = 0.78
    ns_rng.inputs["To Min"].default_value = 0.70
    ns_rng.inputs["To Max"].default_value = 1.22
    nt.links.new(ns1.outputs["Fac"], ns_rng.inputs["Value"])

    _, m2fac, m2c1, m2c2, m2out = _mix_rgba_node(nt, "MULTIPLY", (180, 120))
    m2fac.default_value = 0.78
    nt.links.new(mout, m2c1)
    nt.links.new(ns_rng.outputs["Result"], m2c2)
    nt.links.new(m2out, bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (200, -220)
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.32
    nt.links.new(ns1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _add_deformed_lobe(
    bm: bmesh.types.BMesh,
    center: tuple[float, float, float],
    rx: float,
    ry: float,
    rz: float,
    segs: int,
    seed: float,
    bury_z: float | None = None,
) -> None:
    res = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=True, segments=segs,
        radius1=1.0, radius2=0.58, depth=1.6,
        matrix=Matrix.Identity(4),
    )
    cx, cy, cz = center
    for i, v in enumerate(res["verts"]):
        wob_x = 0.86 + 0.24 * math.sin(i * 2.13 + seed)
        wob_y = 0.86 + 0.24 * math.cos(i * 1.79 - seed * 0.7)
        x = v.co.x * rx * wob_x
        y = v.co.y * ry * wob_y
        if v.co.z < -0.5:
            z = bury_z if bury_z is not None else (cz - rz * 0.55)
            x *= 0.78
            y *= 0.78
        elif v.co.z > 0.7 and abs(v.co.x) < 0.02 and abs(v.co.y) < 0.02:
            z = cz + rz
        else:
            z = cz + (v.co.z + 0.2) * rz * 0.85 + 0.16 * rz * math.sin(i * 1.91 + seed)
        v.co = Vector((cx + x, cy + y, z))


def _finalize_obj(bm: bmesh.types.BMesh, name: str, mat: bpy.types.Material, col: bpy.types.Collection) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"{name}_Mesh")
    # Asignar material ANTES de bm.to_mesh(me)
    me.materials.append(mat)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.update()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def _tri_count(ob: bpy.types.Object) -> int:
    return sum(max(1, len(p.vertices) - 2) for p in ob.data.polygons)


def _build_archetypes(col_tpl: bpy.types.Collection) -> dict[str, int]:
    m_densa = _make_canopy_mat(
        "Mat_BosqueNorte_Densa",
        [
            (0.00, (0.020, 0.056, 0.017, 1.0)),
            (0.45, (0.036, 0.088, 0.025, 1.0)),
            (0.80, (0.055, 0.114, 0.034, 1.0)),
            (1.00, (0.072, 0.128, 0.040, 1.0)),
        ],
        roughness=0.88, bump_strength=0.50,
    )
    m_oliva = _make_canopy_mat(
        "Mat_BosqueNorte_Oliva",
        [
            (0.00, (0.038, 0.072, 0.022, 1.0)),
            (0.50, (0.064, 0.104, 0.033, 1.0)),
            (1.00, (0.094, 0.128, 0.044, 1.0)),
        ],
        roughness=0.88, bump_strength=0.46,
    )
    m_ribera = _make_canopy_mat(
        "Mat_BosqueNorte_Ribera",
        [
            (0.00, (0.026, 0.068, 0.020, 1.0)),
            (0.50, (0.048, 0.102, 0.029, 1.0)),
            (1.00, (0.078, 0.124, 0.039, 1.0)),
        ],
        roughness=0.90, bump_strength=0.45,
    )

    tris: dict[str, int] = {}

    # 0: Saman multi-lobulo (~16 m diam, ~10.5 m alto) -> 2 lobulos 7 segs = 56 tris
    bm0 = bmesh.new()
    _add_deformed_lobe(bm0, (-1.6, -0.6, 3.6), 6.2, 5.8, 6.2, segs=7, seed=0.4, bury_z=-1.8)
    _add_deformed_lobe(bm0, (2.2, 1.1, 4.4), 5.6, 5.2, 6.1, segs=7, seed=2.1, bury_z=-1.6)
    o0 = _finalize_obj(bm0, "BosqueNorte_Tpl_0_SamanCopa", m_densa, col_tpl)
    tris[o0.name] = _tri_count(o0)

    # 1: Frondoso alto escalonado (~13 m diam, ~12 m alto) -> 2 lobulos 6 segs = 48 tris
    bm1 = bmesh.new()
    _add_deformed_lobe(bm1, (0.0, 0.0, 3.4), 6.0, 5.6, 6.0, segs=6, seed=1.2, bury_z=-1.8)
    _add_deformed_lobe(bm1, (0.8, -0.5, 6.4), 4.4, 4.2, 5.6, segs=6, seed=3.7, bury_z=2.4)
    o1 = _finalize_obj(bm1, "BosqueNorte_Tpl_1_FrondosoAlto", m_oliva, col_tpl)
    tris[o1.name] = _tri_count(o1)

    # 2: Matorral / arbusto ribereño denso (~12 m diam, ~6.2 m alto) -> 2 lobulos bajos 5 segs = 40 tris
    bm2 = bmesh.new()
    _add_deformed_lobe(bm2, (-1.4, 0.4, 1.9), 4.8, 4.4, 4.0, segs=5, seed=0.9, bury_z=-1.6)
    _add_deformed_lobe(bm2, (1.8, -0.7, 2.2), 4.5, 4.2, 4.0, segs=5, seed=4.3, bury_z=-1.6)
    o2 = _finalize_obj(bm2, "BosqueNorte_Tpl_2_MatorralRibera", m_ribera, col_tpl)
    tris[o2.name] = _tri_count(o2)

    return tris


def _collect_objs(cols: tuple[str, ...], exact: tuple[str, ...] = (), prefixes: tuple[str, ...] = ()) -> list[bpy.types.Object]:
    seen: set[str] = set()
    out: list[bpy.types.Object] = []
    for cn in cols:
        c = bpy.data.collections.get(cn)
        if c is None:
            continue
        for o in c.all_objects:
            if o.type == "MESH" and o.data is not None and o.data.polygons and not o.hide_render and o.name not in seen:
                seen.add(o.name)
                out.append(o)
    for o in bpy.data.objects:
        if o.type != "MESH" or o.data is None or not o.data.polygons or o.hide_render or o.name in seen:
            continue
        if o.name in exact or (prefixes and o.name.startswith(prefixes)):
            seen.add(o.name)
            out.append(o)
    return out


def _rasterize_objs(
    objs: list[bpy.types.Object],
    x_min: float, x_max: float, y_min: float, y_max: float,
    cell: float, dilate_cells: int,
) -> np.ndarray:
    nx = int(math.ceil((x_max - x_min) / cell))
    ny = int(math.ceil((y_max - y_min) / cell))
    grid = np.zeros((ny, nx), dtype=bool)
    for ob in objs:
        mw = ob.matrix_world
        verts_w = [mw @ v.co for v in ob.data.vertices]
        for p in ob.data.polygons:
            pts = [verts_w[vi] for vi in p.vertices]
            if len(pts) < 3:
                continue
            px0 = min(pt.x for pt in pts)
            px1 = max(pt.x for pt in pts)
            py0 = min(pt.y for pt in pts)
            py1 = max(pt.y for pt in pts)
            if px1 < x_min or px0 > x_max or py1 < y_min or py0 > y_max:
                continue
            ix0 = max(0, int((px0 - x_min) / cell))
            ix1 = min(nx - 1, int((px1 - x_min) / cell))
            iy0 = max(0, int((py0 - y_min) / cell))
            iy1 = min(ny - 1, int((py1 - y_min) / cell))
            if (ix1 - ix0) * (iy1 - iy0) <= 4:
                grid[iy0 : iy1 + 1, ix0 : ix1 + 1] = True
                continue
            gx = x_min + (np.arange(ix0, ix1 + 1, dtype=np.float32) + 0.5) * cell
            gy = y_min + (np.arange(iy0, iy1 + 1, dtype=np.float32) + 0.5) * cell
            xx, yy = np.meshgrid(gx, gy)
            a = pts[0]
            for k in range(1, len(pts) - 1):
                b, c = pts[k], pts[k + 1]
                d1 = (xx - b.x) * (a.y - b.y) - (a.x - b.x) * (yy - b.y)
                d2 = (xx - c.x) * (b.y - c.y) - (b.x - c.x) * (yy - c.y)
                d3 = (xx - a.x) * (c.y - a.y) - (c.x - a.x) * (yy - a.y)
                inside = ~(((d1 < 0) | (d2 < 0) | (d3 < 0)) & ((d1 > 0) | (d2 > 0) | (d3 > 0)))
                grid[iy0 : iy1 + 1, ix0 : ix1 + 1] |= inside

    if dilate_cells > 0:
        dil = grid.copy()
        r2 = dilate_cells * dilate_cells
        for dy in range(-dilate_cells, dilate_cells + 1):
            for dx in range(-dilate_cells, dilate_cells + 1):
                if dx * dx + dy * dy > r2 or (dx == 0 and dy == 0):
                    continue
                sy0, sy1 = max(0, -dy), ny - max(0, dy)
                dy0, dy1 = max(0, dy), ny - max(0, -dy)
                sx0, sx1 = max(0, -dx), nx - max(0, dx)
                dx0, dx1 = max(0, dx), nx - max(0, -dx)
                if sy1 > sy0 and sx1 > sx0:
                    dil[dy0:dy1, dx0:dx1] |= grid[sy0:sy1, sx0:sx1]
        grid = dil
    return grid


def _sample_raster(xy: np.ndarray, grid: np.ndarray, x_min: float, y_min: float, cell: float) -> np.ndarray:
    ny, nx = grid.shape
    ix = np.floor((xy[:, 0] - x_min) / cell).astype(np.int32)
    iy = np.floor((xy[:, 1] - y_min) / cell).astype(np.int32)
    in_b = (ix >= 0) & (ix < nx) & (iy >= 0) & (iy < ny)
    out = np.zeros(len(xy), dtype=bool)
    out[in_b] = grid[iy[in_b], ix[in_b]]
    return out


def _spatial_hash_keep(pts_xy: np.ndarray, ref_xy: np.ndarray, radius_m: float) -> np.ndarray:
    if len(pts_xy) == 0 or len(ref_xy) == 0:
        return np.ones(len(pts_xy), dtype=bool)
    r = float(radius_m)
    r2 = r * r
    inv_c = 1.0 / r
    px0 = float(pts_xy[:, 0].min()) - 2.0 * r
    px1 = float(pts_xy[:, 0].max()) + 2.0 * r
    py0 = float(pts_xy[:, 1].min()) - 2.0 * r
    py1 = float(pts_xy[:, 1].max()) + 2.0 * r
    rm = (ref_xy[:, 0] >= px0) & (ref_xy[:, 0] <= px1) & (ref_xy[:, 1] >= py0) & (ref_xy[:, 1] <= py1)
    ref_s = ref_xy[rm]
    if len(ref_s) == 0:
        return np.ones(len(pts_xy), dtype=bool)

    buckets: dict[tuple[int, int], list[tuple[float, float]]] = {}
    rx_l = ref_s[:, 0].tolist()
    ry_l = ref_s[:, 1].tolist()
    rx_c = np.floor(ref_s[:, 0] * inv_c).astype(np.int32).tolist()
    ry_c = np.floor(ref_s[:, 1] * inv_c).astype(np.int32).tolist()
    for a, b, rx, ry in zip(rx_c, ry_c, rx_l, ry_l):
        key = (a, b)
        lst = buckets.get(key)
        if lst is None:
            buckets[key] = [(rx, ry)]
        else:
            lst.append((rx, ry))

    keep = np.ones(len(pts_xy), dtype=bool)
    qx_l = pts_xy[:, 0].tolist()
    qy_l = pts_xy[:, 1].tolist()
    qx_c = np.floor(pts_xy[:, 0] * inv_c).astype(np.int32).tolist()
    qy_c = np.floor(pts_xy[:, 1] * inv_c).astype(np.int32).tolist()
    for i, (cx, cy, qx, qy) in enumerate(zip(qx_c, qy_c, qx_l, qy_l)):
        hit = False
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                lst = buckets.get((cx + dx, cy + dy))
                if lst is None:
                    continue
                for rx, ry in lst:
                    ddx = qx - rx
                    ddy = qy - ry
                    if ddx * ddx + ddy * ddy < r2:
                        hit = True
                        break
                if hit:
                    break
            if hit:
                break
        if hit:
            keep[i] = False
    return keep


def _get_cloud_xy(obj_name: str) -> np.ndarray:
    ob = bpy.data.objects.get(obj_name)
    if ob is None or ob.type != "MESH" or not ob.data or not ob.data.vertices:
        return np.zeros((0, 2), dtype=np.float32)
    buf = np.empty(len(ob.data.vertices) * 3, dtype=np.float32)
    ob.data.vertices.foreach_get("co", buf)
    return buf.reshape((-1, 3))[:, :2].copy()


def _stream_raycast_max_z(points_xy: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
    n = len(points_xy)
    hit_mask = np.zeros(n, dtype=bool)
    z_max = np.full(n, -1e9, dtype=np.float32)
    if n == 0:
        return hit_mask, z_max, 0
    xs, ys = points_xy[:, 0], points_xy[:, 1]
    deps = bpy.context.evaluated_depsgraph_get()
    dir_w = Vector((0.0, 0.0, -1.0))

    terrain_objs = [
        o for o in bpy.data.objects
        if o.type == "MESH" and o.data is not None and len(o.data.polygons) > 0
        and (o.name in TERRAIN_EXACT_NAMES or o.name.startswith(TERRAIN_PREFIXES))
    ]
    for obj in terrain_objs:
        mw = obj.matrix_world.copy()
        pts = [mw @ Vector(b) for b in obj.bound_box]
        x0, x1 = min(p.x for p in pts), max(p.x for p in pts)
        y0, y1 = min(p.y for p in pts), max(p.y for p in pts)
        cand = np.flatnonzero((xs >= x0) & (xs <= x1) & (ys >= y0) & (ys <= y1))
        if len(cand) == 0:
            continue
        zs_bb = [p.z for p in pts]
        if (max(zs_bb) - min(zs_bb)) < 0.05 and len(obj.data.polygons) <= 16:
            zf = float(max(zs_bb))
            sel = cand[(~hit_mask[cand]) | (zf > z_max[cand])]
            if len(sel) > 0:
                hit_mask[sel] = True
                z_max[sel] = zf
            continue
        mw_inv = mw.inverted_safe()
        d_loc = (mw_inv.to_3x3() @ dir_w).normalized()
        bvh = BVHTree.FromObject(obj, deps)
        for idx in cand.tolist():
            o_loc = mw_inv @ Vector((float(xs[idx]), float(ys[idx]), 2500.0))
            loc, _nor, _pi, _dist = bvh.ray_cast(o_loc, d_loc, 5000.0)
            if loc is not None:
                pw = mw @ loc
                if (not hit_mask[idx]) or (pw.z > z_max[idx]):
                    hit_mask[idx] = True
                    z_max[idx] = float(pw.z)
        del bvh
        gc.collect()
    return hit_mask, z_max, len(terrain_objs)


def _create_gn_cloud(
    name: str,
    ng_name: str,
    pts_xyz: np.ndarray,
    rot_z: np.ndarray,
    scale_xyz: np.ndarray,
    inst_idx: np.ndarray | None,
    canopy_tint_rgb: np.ndarray | None,
    col_target: bpy.types.Collection,
    col_tpl: bpy.types.Collection,
    pick_instance: bool,
) -> bpy.types.Object:
    me = bpy.data.meshes.new(f"{name}_Mesh")
    me.from_pydata(pts_xyz.tolist(), [], [])

    a_rot = me.attributes.new(name="rot_z", type="FLOAT", domain="POINT")
    a_rot.data.foreach_set("value", np.asarray(rot_z, dtype=np.float32))

    a_sc = me.attributes.new(name="scale_xyz", type="FLOAT_VECTOR", domain="POINT")
    a_sc.data.foreach_set("vector", np.asarray(scale_xyz, dtype=np.float32).ravel())

    if inst_idx is not None:
        a_idx = me.attributes.new(name="inst_idx", type="INT", domain="POINT")
        a_idx.data.foreach_set("value", np.asarray(inst_idx, dtype=np.int32))

    if canopy_tint_rgb is not None:
        rgba = np.ones((len(pts_xyz), 4), dtype=np.float32)
        rgba[:, :3] = np.clip(canopy_tint_rgb, 0.0, 1.0)
        a_col = me.attributes.new(name="canopy_tint", type="FLOAT_COLOR", domain="POINT")
        a_col.data.foreach_set("color", rgba.ravel())
    me.update()

    ob = bpy.data.objects.new(name, me)
    col_target.objects.link(ob)

    ng = bpy.data.node_groups.get(ng_name)
    if ng is not None:
        bpy.data.node_groups.remove(ng, do_unlink=True)
    ng = bpy.data.node_groups.new(ng_name, "GeometryNodeTree")
    _ensure_gn_socket(ng, "Geometry", "NodeSocketGeometry", "INPUT")
    _ensure_gn_socket(ng, "Geometry", "NodeSocketGeometry", "OUTPUT")

    n_in = ng.nodes.new("NodeGroupInput")
    n_in.location = (-720, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (460, 0)

    n_col = ng.nodes.new("GeometryNodeCollectionInfo")
    n_col.location = (-460, 220)
    n_col.transform_space = "ORIGINAL"
    n_col.inputs["Collection"].default_value = col_tpl
    n_col.inputs["Separate Children"].default_value = bool(pick_instance)
    n_col.inputs["Reset Children"].default_value = bool(pick_instance)

    n_rot = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_rot.location = (-460, -80)
    n_rot.data_type = "FLOAT"
    n_rot.inputs["Name"].default_value = "rot_z"

    n_comb = ng.nodes.new("ShaderNodeCombineXYZ")
    n_comb.location = (-220, -80)
    ng.links.new(_named_attr_output(n_rot, "VALUE"), n_comb.inputs["Z"])

    n_sc = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_sc.location = (-460, -240)
    n_sc.data_type = "FLOAT_VECTOR"
    n_sc.inputs["Name"].default_value = "scale_xyz"

    n_iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_iop.location = (180, 0)
    n_iop.inputs["Pick Instance"].default_value = bool(pick_instance)

    ng.links.new(n_in.outputs["Geometry"], n_iop.inputs["Points"])
    ng.links.new(n_col.outputs["Instances"], n_iop.inputs["Instance"])
    ng.links.new(n_comb.outputs["Vector"], n_iop.inputs["Rotation"])
    ng.links.new(_named_attr_output(n_sc, "VECTOR"), n_iop.inputs["Scale"])

    if pick_instance and inst_idx is not None:
        n_idx = ng.nodes.new("GeometryNodeInputNamedAttribute")
        n_idx.location = (-460, 60)
        n_idx.data_type = "INT"
        n_idx.inputs["Name"].default_value = "inst_idx"
        ng.links.new(_named_attr_output(n_idx, "INT"), n_iop.inputs["Instance Index"])

    ng.links.new(n_iop.outputs["Instances"], n_out.inputs["Geometry"])

    mod = ob.modifiers.new(name=ng_name, type="NODES")
    mod.node_group = ng
    mod.show_viewport = False
    mod.show_render = True
    return ob


def _sector_counts(xy: np.ndarray) -> dict[str, int]:
    if len(xy) == 0:
        return {"canal_y1350_1950": 0, "neveri_y1950_3200": 0, "north_y_gt_3200": 0, "close_airport_y_lt_1350": 0}
    y = xy[:, 1]
    return {
        "close_airport_y_lt_1350": int((y < 1350.0).sum()),
        "canal_y1350_1950": int(((y >= 1350.0) & (y < 1950.0)).sum()),
        "neveri_y1950_3200": int(((y >= 1950.0) & (y <= 3200.0)).sum()),
        "north_y_gt_3200": int((y > 3200.0).sum()),
    }


def _parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="", help="Ruta a bosque_norte_satelital_candidates.npz")
    p.add_argument("--output", default="", help="Guardar .blend atomicamente aqui (vacio = dry-run)")
    p.add_argument("--report-json", default="", help="Guardar reporte JSON aqui")
    p.add_argument("--placed-npz", default="", help="Guardar XY finales colocados para overlay satelital")
    return p.parse_args(argv)


def main() -> int:
    t0 = time.time()
    args = _parse_args(sys.argv)
    rss_before = _get_rss_mb()

    npz_path = Path(args.data) if args.data else DEFAULT_NPZ
    if not npz_path.is_file():
        raise FileNotFoundError(f"No se encontro {npz_path}")

    data = np.load(str(npz_path), allow_pickle=False)
    near_xy = data["near_xy"].astype(np.float32)
    near_tint = data["near_tint"].astype(np.float32)
    far_xy = np.vstack([data["far_a_xy"], data["far_b_xy"]]).astype(np.float32)
    far_tint = np.vstack([data["far_a_tint"], data["far_b_tint"]]).astype(np.float32)

    _cleanup_own_datablocks()

    scene_col = bpy.context.scene.collection
    parent_near = bpy.data.collections.get(PARENT_NEAR) or scene_col
    parent_giant = bpy.data.collections.get(PARENT_GIANT) or bpy.data.collections.get(PARENT_GIANT_FALLBACK) or scene_col

    col_near = _create_collection(COL_NEAR, parent_near, hide_vp=False, hide_r=False)
    col_giant = _create_collection(COL_GIANT, parent_giant, hide_vp=False, hide_r=False)
    col_tpl = _create_collection(COL_TPL, scene_col, hide_vp=True, hide_r=True)

    tpl_tris = _build_archetypes(col_tpl)
    shade_tpl = bpy.data.collections.get("_Tpl_shade_tree_a")

    # 1. Exclusiones geometricas rasterizadas EN VIVO desde el .blend
    cell = 4.0
    ex_x0, ex_x1, ex_y0, ex_y1 = -3000.0, 2600.0, -800.0, 2800.0
    paved_objs = _collect_objs(PAVED_COLS)
    bldg_objs = _collect_objs(BLDG_COLS, exact=BLDG_EXACT, prefixes=BLDG_PREFIXES)
    road_objs = _collect_objs(ROAD_COLS, prefixes=ROAD_PREFIXES)

    paved_mask = _rasterize_objs(paved_objs, ex_x0, ex_x1, ex_y0, ex_y1, cell, dilate_cells=8)  # +32 m
    bldg_mask = _rasterize_objs(bldg_objs, ex_x0, ex_x1, ex_y0, ex_y1, cell, dilate_cells=5)    # +20 m
    road_mask = _rasterize_objs(road_objs, ex_x0, ex_x1, ex_y0, ex_y1, cell, dilate_cells=3)    # +12 m
    combined_mask = paved_mask | bldg_mask | road_mask

    def _apply_hard_exclusions(xy: np.ndarray, ct: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict[str, int]]:
        if len(xy) == 0:
            return xy, ct, {"raster": 0, "core_box": 0}
        hit_r = _sample_raster(xy, combined_mask, ex_x0, ex_y0, cell)
        x, y = xy[:, 0], xy[:, 1]
        in_iuac = (x >= -140.0) & (x <= 380.0) & (y >= -560.0) & (y <= 160.0)
        in_hangars = (x >= -110.0) & (x <= 240.0) & (y >= 100.0) & (y <= 445.0)
        in_infield = (x >= -820.0) & (x <= -380.0) & (y >= 1050.0) & (y <= 1510.0)
        in_ponds = (x >= -1560.0) & (x <= -1160.0) & (y >= 1430.0) & (y <= 2010.0)
        bad_box = in_iuac | in_hangars | in_infield | in_ponds
        keep = (~hit_r) & (~bad_box)
        return xy[keep], ct[keep], {"raster": int(hit_r.sum()), "core_box": int((bad_box & (~hit_r)).sum())}

    near_xy, near_tint, ex_n = _apply_hard_exclusions(near_xy, near_tint)
    far_xy, far_tint, ex_f = _apply_hard_exclusions(far_xy, far_tint)

    # 2. Exclusion de edificaciones urbanas OSM (16 m)
    bld_xy = _get_cloud_xy("Ent50k_Edificaciones_Pts")
    kn = _spatial_hash_keep(near_xy, bld_xy, 16.0)
    near_xy, near_tint = near_xy[kn], near_tint[kn]
    kf = _spatial_hash_keep(far_xy, bld_xy, 16.0)
    far_xy, far_tint = far_xy[kf], far_tint[kf]

    # 3. Deduplicacion espacial contra TODOS los bosques previos
    dedup_refs = [
        ("BosqueOeste_Cercano_Pts", 11.0),
        ("BosqueOeste_Fondo_Pts", 12.0),
        ("Ent50k_Bosque_Cerca_Broadleaf_Pts", 9.0),
        ("Ent50k_Bosque_Cerca_Palmas_Pts", 9.0),
        ("Ent50k_Bosque_Lejano_Pts", 12.0),
        ("Horizonte_Bosque_Perimetral", 11.0),
    ]
    dedup_stats: dict[str, dict[str, int]] = {}
    for ref_nm, rad in dedup_refs:
        rxy = _get_cloud_xy(ref_nm)
        if len(rxy) == 0:
            dedup_stats[ref_nm] = {"ref_pts": 0, "dropped_near": 0, "dropped_far": 0}
            continue
        k1 = _spatial_hash_keep(near_xy, rxy, rad)
        k2 = _spatial_hash_keep(far_xy, rxy, rad)
        dedup_stats[ref_nm] = {"ref_pts": int(len(rxy)), "dropped_near": int((~k1).sum()), "dropped_far": int((~k2).sum())}
        near_xy, near_tint = near_xy[k1], near_tint[k1]
        far_xy, far_tint = far_xy[k2], far_tint[k2]

    # Vegetacion cercana M4_SVBC_Vegetacion_Entorno_IUAC (10 m)
    c_m4 = bpy.data.collections.get("M4_SVBC_Vegetacion_Entorno_IUAC")
    m4_xy = np.zeros((0, 2), dtype=np.float32)
    if c_m4 is not None:
        pts_m4 = [(o.matrix_world.translation.x, o.matrix_world.translation.y) for o in c_m4.all_objects]
        if pts_m4:
            m4_xy = np.asarray(pts_m4, dtype=np.float32)
            k1 = _spatial_hash_keep(near_xy, m4_xy, 10.0)
            k2 = _spatial_hash_keep(far_xy, m4_xy, 10.0)
            dedup_stats["M4_SVBC_Vegetacion_Entorno_IUAC"] = {"ref_pts": int(len(m4_xy)), "dropped_near": int((~k1).sum()), "dropped_far": int((~k2).sum())}
            near_xy, near_tint = near_xy[k1], near_tint[k1]
            far_xy, far_tint = far_xy[k2], far_tint[k2]

    # 4. Caps + deduplicar Tier 2 contra Tier 1 sobreviviente (12 m)
    rng = np.random.default_rng(20261229)
    MAX_NEAR = 3000
    MAX_GIANT = 38000
    if len(near_xy) > MAX_NEAR:
        sel = rng.choice(len(near_xy), size=MAX_NEAR, replace=False)
        sel.sort()
        near_xy, near_tint = near_xy[sel], near_tint[sel]

    if len(near_xy) > 0 and len(far_xy) > 0:
        kf_t1 = _spatial_hash_keep(far_xy, near_xy, 12.0)
        far_xy, far_tint = far_xy[kf_t1], far_tint[kf_t1]

    if len(far_xy) > MAX_GIANT:
        sel = rng.choice(len(far_xy), size=MAX_GIANT, replace=False)
        sel.sort()
        far_xy, far_tint = far_xy[sel], far_tint[sel]

    # 5. Proyeccion Z streaming BVH sobre terreno y montañas reales
    n_near = len(near_xy)
    all_xy = np.vstack([near_xy, far_xy]) if (n_near + len(far_xy)) > 0 else np.zeros((0, 2), dtype=np.float32)
    hit_all, z_all, n_terr = _stream_raycast_max_z(all_xy)
    hn, zn = hit_all[:n_near], z_all[:n_near]
    hf, zf = hit_all[n_near:], z_all[n_near:]
    near_xy, near_tint, zn = near_xy[hn], near_tint[hn], zn[hn]
    far_xy, far_tint, zf = far_xy[hf], far_tint[hf], zf[hf]

    # 6. Construir atributos y nubes Geometry Nodes (SIN Realize Instances)
    if len(near_xy) > 0 and shade_tpl is not None:
        m = len(near_xy)
        n_pts = np.column_stack([near_xy, zn]).astype(np.float32)
        n_rot = rng.uniform(0.0, 2.0 * math.pi, size=m).astype(np.float32)
        bs = rng.uniform(1.05, 1.65, size=m).astype(np.float32)
        n_sc = np.column_stack([
            bs * rng.uniform(0.90, 1.12, size=m).astype(np.float32),
            bs * rng.uniform(0.90, 1.12, size=m).astype(np.float32),
            bs * rng.uniform(0.84, 1.18, size=m).astype(np.float32),
        ]).astype(np.float32)
        _create_gn_cloud(
            "BosqueNorte_Cercano_Pts", "GN_BosqueNorte_Cercano",
            n_pts, n_rot, n_sc, None, None, col_near, shade_tpl, pick_instance=False,
        )
    elif len(near_xy) > 0:
        # Fallback si no existiera _Tpl_shade_tree_a: migrar a Tier 2
        far_xy = np.vstack([near_xy, far_xy])
        far_tint = np.vstack([near_tint, far_tint])
        zf = np.concatenate([zn, zf])
        near_xy = np.zeros((0, 2), dtype=np.float32)

    if len(far_xy) > 0:
        m = len(far_xy)
        f_pts = np.column_stack([far_xy, zf]).astype(np.float32)
        f_rot = rng.uniform(0.0, 2.0 * math.pi, size=m).astype(np.float32)
        is_far = far_xy[:, 1] > 3200.0
        bs_lo = np.where(is_far, 1.25, 0.95).astype(np.float32)
        bs_hi = np.where(is_far, 2.20, 1.55).astype(np.float32)
        bs = rng.uniform(bs_lo, bs_hi).astype(np.float32)
        f_sc = np.column_stack([
            bs * rng.uniform(0.88, 1.14, size=m).astype(np.float32),
            bs * rng.uniform(0.88, 1.14, size=m).astype(np.float32),
            bs * rng.uniform(0.80, 1.24, size=m).astype(np.float32),
        ]).astype(np.float32)
        f_idx = rng.choice(np.array([0, 1, 2], dtype=np.int32), size=m, p=[0.44, 0.36, 0.20])
        _create_gn_cloud(
            "BosqueNorte_Gigante_Pts", "GN_BosqueNorte_Gigante",
            f_pts, f_rot, f_sc, f_idx, far_tint, col_giant, col_tpl, pick_instance=True,
        )

    # 7. Verificacion estricta de 0 colisiones sobre puntos colocados
    col_check = {
        "paved_near": int(_sample_raster(near_xy, paved_mask, ex_x0, ex_y0, cell).sum()) if len(near_xy) else 0,
        "paved_giant": int(_sample_raster(far_xy, paved_mask, ex_x0, ex_y0, cell).sum()) if len(far_xy) else 0,
        "bldg_near": int(_sample_raster(near_xy, bldg_mask, ex_x0, ex_y0, cell).sum()) if len(near_xy) else 0,
        "bldg_giant": int(_sample_raster(far_xy, bldg_mask, ex_x0, ex_y0, cell).sum()) if len(far_xy) else 0,
        "road_near": int(_sample_raster(near_xy, road_mask, ex_x0, ex_y0, cell).sum()) if len(near_xy) else 0,
        "road_giant": int(_sample_raster(far_xy, road_mask, ex_x0, ex_y0, cell).sum()) if len(far_xy) else 0,
    }

    if args.placed_npz:
        pp = Path(args.placed_npz)
        pp.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(str(pp), near_xy=near_xy, giant_xy=far_xy)

    unpacked_all = [im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None]

    del paved_mask, bldg_mask, road_mask, combined_mask, bld_xy, m4_xy
    gc.collect()
    bpy.context.view_layer.update()
    rss_after = _get_rss_mb()

    report = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "blender": bpy.app.version_string,
        "npz_source": str(npz_path),
        "templates_tris": tpl_tris,
        "reused_tpl_shade_tree_a": shade_tpl is not None,
        "raster_counts": {"paved_objs": len(paved_objs), "bldg_objs": len(bldg_objs), "road_objs": len(road_objs)},
        "exclusions_near": ex_n,
        "exclusions_giant": ex_f,
        "dedup_stats": dedup_stats,
        "terrain_bvhs": n_terr,
        "near_placed": int(len(near_xy)),
        "giant_placed": int(len(far_xy)),
        "total_placed": int(len(near_xy) + len(far_xy)),
        "near_sectors": _sector_counts(near_xy),
        "giant_sectors": _sector_counts(far_xy),
        "verify_collisions": col_check,
        "unpacked_all_file_images": unpacked_all,
        "realize_instances": False,
        "new_image_textures": 0,
        "rss_before_mb": round(rss_before, 1),
        "rss_after_mb": round(rss_after, 1),
        "rss_delta_mb": round(rss_after - rss_before, 1) if (rss_before > 0 and rss_after > 0) else -1.0,
    }

    if args.output:
        out_p = Path(args.output).resolve()
        tmp_p = out_p.with_suffix(".tmp.blend")
        if tmp_p.exists():
            tmp_p.unlink()
        bpy.ops.wm.save_as_mainfile(filepath=str(tmp_p), compress=True)
        os.replace(str(tmp_p), str(out_p))
        report["saved_to"] = str(out_p)
        report["saved_size_bytes"] = int(out_p.stat().st_size)

    report["elapsed_s"] = round(time.time() - t0, 2)
    if args.report_json:
        rp = Path(args.report_json)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("[BOSQUE_NORTE_DONE]", json.dumps(report, ensure_ascii=False), flush=True)
    assert all(v == 0 for v in col_check.values()), f"Collision detected: {col_check}"
    assert not unpacked_all, f"Unpacked images detected: {unpacked_all}"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
