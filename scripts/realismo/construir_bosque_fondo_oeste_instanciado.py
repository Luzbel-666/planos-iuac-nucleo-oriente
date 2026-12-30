#!/usr/bin/env python3
"""
scripts/realismo/construir_bosque_fondo_oeste_instanciado.py

Densifica de forma 100% idempotente las zonas verdes/bosque tropical faltantes
alrededor de SVBC (especialmente Oeste, SO, NO y Sur, alineado a mapa satelital
Apple Maps / ortofoto empaquetada), usando exclusivamente:
  - Geometry Nodes `Instance on Points` (SIN `Realize Instances`).
  - 3 arquetipos ligeros de copa tropical (24-36 tris) en `_Tpl_Bosque_Oeste_Inst`.
  - 0 texturas de imagen nuevas (materiales PBR procedurales + tinte aereo via
    atributo `canopy_tint` muestreado de la ortofoto empaquetada bajo cada punto).
  - Mascaras estrictas de exclusion (pistas/calles de rodaje/plataformas dilatadas
    +28 m, terminales +18 m, cerca/hangares/IUAC, edificios OSM +16 m, agua/salinas).

Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS.

Uso:
  blender -b 10_MAESTRO_REALISMO_L4.blend --python scripts/realismo/construir_bosque_fondo_oeste_instanciado.py -- --output 10_MAESTRO_REALISMO_L4.blend --report-json report.json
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

COL_NEAR = "Realismo_Bosque_Oeste_Cercano"
COL_FAR = "Realismo_Bosque_Oeste_Fondo"
COL_TPL = "_Tpl_Bosque_Oeste_Inst"

PARENT_NEAR = "SEC_06_Vegetacion_y_Suelos_Cercanos"
PARENT_FAR = "Realismo_Entorno_50km"

TERRAIN_EXACT_NAMES = (
    "Horizonte_Satelite_SVBC_48km",
    "SVBC_Terreno_Satelital",
    "M4_Terreno_Ortofoto_IUAC_z18",
    "M4_Terreno_Ortofoto_IUAC_z19",
)
TERRAIN_PREFIXES = (
    "Cerro_",
    "Cordon_",
    "Estribacion_",
    "Serrania_",
    "Fondo_Valle_",
)

# Colecciones cuya huella geometrica se excluye por completo (0 colisiones)
EXCLUSION_PAVED_COLS = ("02_Pistas_Calles_Plataformas", "M4_SVBC_Pistas_PBR")
EXCLUSION_BLDG_COLS = ("03_Edificios_Terminales_IUAC",)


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
        if data is not None and data.users == 0:
            if isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
    bpy.data.collections.remove(col)


def _cleanup_own_datablocks() -> None:
    for cname in (COL_NEAR, COL_FAR, COL_TPL):
        _remove_collection_recursive(cname)
    for ng in list(bpy.data.node_groups):
        if ng.name.startswith("GN_BosqueOeste_") and ng.users == 0:
            bpy.data.node_groups.remove(ng)
    for mat in list(bpy.data.materials):
        if mat.name.startswith("Mat_BosqueOeste_") and mat.users == 0:
            bpy.data.materials.remove(mat)
    for me in list(bpy.data.meshes):
        if me.name.startswith("BosqueOeste_") and me.users == 0:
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
    bump_strength: float = 0.45,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (820, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (480, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = 0.0
    sp = _bsdf_input(bsdf, "Specular IOR Level", "Specular")
    if sp is not None:
        sp.default_value = 0.10

    oi = nt.nodes.new("ShaderNodeObjectInfo")
    oi.location = (-720, 220)

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-440, 220)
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

    # Tinte aereo muestreado de la ortofoto satelital bajo cada instancia (0 texturas extra!)
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.location = (-440, -20)
    attr.attribute_type = "INSTANCER"
    attr.attribute_name = "canopy_tint"

    _, mfac, m1, m2, mout = _mix_rgba_node(nt, "MIX", (-120, 120))
    mfac.default_value = 0.30
    nt.links.new(ramp.outputs["Color"], m1)
    nt.links.new(attr.outputs["Color"], m2)

    # Subtle micro tonal noise to break smooth blobs at close/mid range
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-680, -280)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.location = (-440, -280)
    ns.inputs["Scale"].default_value = 1.45
    ns.inputs["Detail"].default_value = 5.0
    ns.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])

    ns_rng = nt.nodes.new("ShaderNodeMapRange")
    ns_rng.clamp = True
    ns_rng.location = (-200, -280)
    ns_rng.inputs["From Min"].default_value = 0.25
    ns_rng.inputs["From Max"].default_value = 0.78
    ns_rng.inputs["To Min"].default_value = 0.72
    ns_rng.inputs["To Max"].default_value = 1.18
    nt.links.new(ns.outputs["Fac"], ns_rng.inputs["Value"])

    _, m2fac, m2c1, m2c2, m2out = _mix_rgba_node(nt, "MULTIPLY", (160, 120))
    m2fac.default_value = 0.75
    nt.links.new(mout, m2c1)
    nt.links.new(ns_rng.outputs["Result"], m2c2)
    nt.links.new(m2out, bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (180, -220)
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.28
    nt.links.new(ns.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _finalize_obj(bm: bmesh.types.BMesh, name: str, mat: bpy.types.Material, col: bpy.types.Collection) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    me.update()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def _tri_count(ob: bpy.types.Object) -> int:
    return sum(max(1, len(p.vertices) - 2) for p in ob.data.polygons)


def _build_archetypes(col_tpl: bpy.types.Collection) -> tuple[dict[str, int], dict[str, str]]:
    """Crea 3 arquetipos ligeros de copa tropical (24-36 tris) ordenados alfabeticamente 0..2."""
    m_densa = _make_canopy_mat(
        "Mat_BosqueOeste_Densa",
        [
            (0.00, (0.022, 0.058, 0.018, 1.0)),
            (0.45, (0.038, 0.088, 0.026, 1.0)),
            (0.80, (0.058, 0.112, 0.033, 1.0)),
            (1.00, (0.072, 0.125, 0.038, 1.0)),
        ],
        roughness=0.88, bump_strength=0.48,
    )
    m_oliva = _make_canopy_mat(
        "Mat_BosqueOeste_Oliva",
        [
            (0.00, (0.040, 0.074, 0.023, 1.0)),
            (0.50, (0.068, 0.106, 0.035, 1.0)),
            (1.00, (0.095, 0.126, 0.044, 1.0)),
        ],
        roughness=0.88, bump_strength=0.44,
    )
    m_matorral = _make_canopy_mat(
        "Mat_BosqueOeste_Matorral",
        [
            (0.00, (0.034, 0.068, 0.022, 1.0)),
            (0.50, (0.058, 0.098, 0.030, 1.0)),
            (1.00, (0.086, 0.118, 0.040, 1.0)),
        ],
        roughness=0.90, bump_strength=0.42,
    )

    tris: dict[str, int] = {}

    # 0: Broadleaf tropical dense cluster (32 tris, ~14 m diam, ~10 m tall, buried skirt z=-1.6 m)
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=True, segments=8,
        radius1=7.0, radius2=4.0, depth=7.2,
        matrix=Matrix.Translation((0.0, 0.0, 2.8)),
    )
    for i, v in enumerate(bm.verts):
        if v.co.z < -0.5:
            v.co.z = -1.6
            v.co.x *= 0.84
            v.co.y *= 0.84
        elif v.co.z > 6.2 and abs(v.co.x) < 0.01 and abs(v.co.y) < 0.01:
            v.co.z = 8.4
        else:
            wob = 0.86 + 0.24 * math.sin(i * 2.31 + 0.4)
            v.co.x *= wob
            v.co.y *= 0.88 + 0.22 * math.cos(i * 1.87 - 0.3)
            v.co.z += 1.05 * math.sin(i * 1.63)
    o0 = _finalize_obj(bm, "BosqueOeste_Tpl_0_CopaDensa", m_densa, col_tpl)
    tris[o0.name] = _tri_count(o0)

    # 1: Wide umbrella tropical saman/mangrove canopy (36 tris, ~17 m diam, ~9 m tall)
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=True, segments=9,
        radius1=8.6, radius2=5.4, depth=6.2,
        matrix=Matrix.Translation((0.0, 0.0, 2.6)),
    )
    for i, v in enumerate(bm.verts):
        if v.co.z < -0.3:
            v.co.z = -1.6
            v.co.x *= 0.78
            v.co.y *= 0.78
        elif v.co.z > 5.5 and abs(v.co.x) < 0.01 and abs(v.co.y) < 0.01:
            v.co.z = 7.4
        else:
            wob = 0.87 + 0.22 * math.cos(i * 2.09 + 0.9)
            v.co.x *= wob
            v.co.y *= 0.86 + 0.24 * math.sin(i * 1.71 + 0.2)
            v.co.z += 0.90 * math.cos(i * 2.41)
    o1 = _finalize_obj(bm, "BosqueOeste_Tpl_1_CopaOliva", m_oliva, col_tpl)
    tris[o1.name] = _tri_count(o1)

    # 2: Low dense coastal scrub / bush clump (24 tris, ~13 m diam, ~5.5 m tall)
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=True, segments=6,
        radius1=6.5, radius2=3.6, depth=4.0,
        matrix=Matrix.Translation((0.0, 0.0, 1.4)),
    )
    for i, v in enumerate(bm.verts):
        if v.co.z < -0.4:
            v.co.z = -1.4
            v.co.x *= 0.85
            v.co.y *= 0.85
        elif v.co.z > 3.2 and abs(v.co.x) < 0.01 and abs(v.co.y) < 0.01:
            v.co.z = 4.1
        else:
            wob = 0.85 + 0.26 * math.sin(i * 2.67 + 1.1)
            v.co.x *= wob
            v.co.y *= 0.88 + 0.22 * math.cos(i * 2.13)
            v.co.z += 0.55 * math.sin(i * 1.91)
    o2 = _finalize_obj(bm, "BosqueOeste_Tpl_2_MatorralBajo", m_matorral, col_tpl)
    tris[o2.name] = _tri_count(o2)

    return tris, {"0": m_densa.name, "1": m_oliva.name, "2": m_matorral.name}


def _load_image_rgb_array(img_name: str) -> tuple[np.ndarray, int, int] | None:
    im = bpy.data.images.get(img_name)
    if im is None:
        return None
    w, h = int(im.size[0]), int(im.size[1])
    if w <= 0 or h <= 0:
        return None
    buf = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(buf)
    rgb = buf.reshape((h, w, 4))[:, :, :3].copy()
    del buf
    return rgb, w, h


def _srgb_to_linear_arr(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, np.power(np.clip((c + 0.055) / 1.055, 0.0, 1.0), 2.4)).astype(np.float32)


def _sample_patch_green(
    xy: np.ndarray,
    rgb: np.ndarray,
    w: int,
    h: int,
    bounds: tuple[float, float, float, float],
) -> tuple[np.ndarray, np.ndarray]:
    """Devuelve (green_ok_bool[N], tint_linear_rgb[N,3]) evaluando parche 3x3."""
    x0, x1, y0, y1 = bounds
    n = len(xy)
    ok = np.zeros(n, dtype=bool)
    tint = np.zeros((n, 3), dtype=np.float32)
    if n == 0:
        return ok, tint

    u = (xy[:, 0] - x0) / (x1 - x0)
    v = (xy[:, 1] - y0) / (y1 - y0)
    in_b = (u >= 0.002) & (u <= 0.998) & (v >= 0.002) & (v <= 0.998)
    idx = np.flatnonzero(in_b)
    if len(idx) == 0:
        return ok, tint

    cx = np.clip((u[idx] * (w - 1)).astype(np.int32), 1, w - 2)
    cy = np.clip((v[idx] * (h - 1)).astype(np.int32), 1, h - 2)

    sum_rgb = np.zeros((len(idx), 3), dtype=np.float32)
    green_hits = np.zeros(len(idx), dtype=np.int32)
    water_hits = np.zeros(len(idx), dtype=np.int32)

    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            p = rgb[cy + dy, cx + dx]  # (M, 3)
            sum_rgb += p
            r, g, b = p[:, 0], p[:, 1], p[:, 2]
            exg = 2.0 * g - r - b
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            is_g = (g > r * 1.015) & (g > b * 1.06) & (exg > 0.024) & (lum >= 0.032) & (lum <= 0.44)
            is_w = (b > g * 0.96) & (b > r * 1.02)
            green_hits += is_g.astype(np.int32)
            water_hits += is_w.astype(np.int32)

    mean_rgb = sum_rgb / 9.0
    mr, mg, mb = mean_rgb[:, 0], mean_rgb[:, 1], mean_rgb[:, 2]
    mexg = 2.0 * mg - mr - mb
    mlum = 0.299 * mr + 0.587 * mg + 0.114 * mb

    # Strict green forest/vegetation test rejecting tan salt pans, concrete, dirt, roofs & ocean
    passed = (
        (mg > mr * 1.020)
        & (mg > mb * 1.065)
        & (mexg > 0.026)
        & (mlum >= 0.035)
        & (mlum <= 0.42)
        & (green_hits >= 5)
        & (water_hits == 0)
    )
    ok[idx[passed]] = True

    # Convert sampled patch RGB to linear and gently lift/saturate for realistic AgX canopy tint
    lin = _srgb_to_linear_arr(np.clip(mean_rgb[passed], 0.0, 1.0))
    # Clamp luminance to lush tropical foliage range so shadowed ortho pixels don't turn black
    luma_lin = np.maximum(0.2126 * lin[:, 0] + 0.7152 * lin[:, 1] + 0.0722 * lin[:, 2], 1e-4)
    target_luma = np.clip(luma_lin * 1.25, 0.045, 0.145)
    lin = lin * (target_luma / luma_lin)[:, None]
    # Keep canopy tint biased natural olive/emerald green
    lin[:, 1] = np.clip(lin[:, 1] * 1.12, 0.03, 0.20)
    lin[:, 0] = np.clip(lin[:, 0] * 0.92, 0.015, 0.14)
    lin[:, 2] = np.clip(lin[:, 2] * 0.78, 0.008, 0.07)
    tint[idx[passed]] = lin
    return ok, tint


def _build_exclusion_raster(
    col_names: tuple[str, ...],
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    cell: float,
    dilate_cells: int,
) -> np.ndarray:
    """Rasteriza todos los poligonos de `col_names` en una grilla bool y la dilata."""
    nx = int(math.ceil((x_max - x_min) / cell))
    ny = int(math.ceil((y_max - y_min) / cell))
    grid = np.zeros((ny, nx), dtype=bool)

    for cname in col_names:
        col = bpy.data.collections.get(cname)
        if col is None:
            continue
        for ob in col.all_objects:
            if ob.type != "MESH" or ob.data is None or not ob.data.polygons:
                continue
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
                # Triangulate fan & scanline fill with vectorized point-in-triangle
                gx = x_min + (np.arange(ix0, ix1 + 1, dtype=np.float32) + 0.5) * cell
                gy = y_min + (np.arange(iy0, iy1 + 1, dtype=np.float32) + 0.5) * cell
                XX, YY = np.meshgrid(gx, gy)
                a = pts[0]
                for k in range(1, len(pts) - 1):
                    b, c = pts[k], pts[k + 1]
                    d1 = (XX - b.x) * (a.y - b.y) - (a.x - b.x) * (YY - b.y)
                    d2 = (XX - c.x) * (b.y - c.y) - (b.x - c.x) * (YY - c.y)
                    d3 = (XX - a.x) * (c.y - a.y) - (c.x - a.x) * (YY - a.y)
                    has_neg = (d1 < 0) | (d2 < 0) | (d3 < 0)
                    has_pos = (d1 > 0) | (d2 > 0) | (d3 > 0)
                    inside = ~(has_neg & has_pos)
                    grid[iy0 : iy1 + 1, ix0 : ix1 + 1] |= inside

    if dilate_cells > 0:
        dil = grid.copy()
        r2 = dilate_cells * dilate_cells
        for dy in range(-dilate_cells, dilate_cells + 1):
            for dx in range(-dilate_cells, dilate_cells + 1):
                if dx * dx + dy * dy > r2 or (dx == 0 and dy == 0):
                    continue
                src_y0 = max(0, -dy)
                src_y1 = ny - max(0, dy)
                dst_y0 = max(0, dy)
                dst_y1 = ny - max(0, -dy)
                src_x0 = max(0, -dx)
                src_x1 = nx - max(0, dx)
                dst_x0 = max(0, dx)
                dst_x1 = nx - max(0, -dx)
                if src_y1 > src_y0 and src_x1 > src_x0:
                    dil[dst_y0:dst_y1, dst_x0:dst_x1] |= grid[src_y0:src_y1, src_x0:src_x1]
        grid = dil
    return grid


def _sample_raster_mask(xy: np.ndarray, grid: np.ndarray, x_min: float, y_min: float, cell: float) -> np.ndarray:
    ny, nx = grid.shape
    ix = np.floor((xy[:, 0] - x_min) / cell).astype(np.int32)
    iy = np.floor((xy[:, 1] - y_min) / cell).astype(np.int32)
    in_b = (ix >= 0) & (ix < nx) & (iy >= 0) & (iy < ny)
    out = np.zeros(len(xy), dtype=bool)
    out[in_b] = grid[iy[in_b], ix[in_b]]
    return out


def _build_spatial_hash_filter(pts_xy: np.ndarray, ref_xy: np.ndarray, radius_m: float) -> np.ndarray:
    """Devuelve mascara True para puntos en `pts_xy` cuya distancia a todo `ref_xy` >= radius_m."""
    if len(pts_xy) == 0 or len(ref_xy) == 0:
        return np.ones(len(pts_xy), dtype=bool)
    cell = float(radius_m)
    inv_c = 1.0 / cell
    # Clip ref_xy to bounding box of pts_xy + margin to keep dict tiny
    px0, py0 = float(pts_xy[:, 0].min()) - cell * 2, float(pts_xy[:, 1].min()) - cell * 2
    px1, py1 = float(pts_xy[:, 0].max()) + cell * 2, float(pts_xy[:, 1].max()) + cell * 2
    rm = (ref_xy[:, 0] >= px0) & (ref_xy[:, 0] <= px1) & (ref_xy[:, 1] >= py0) & (ref_xy[:, 1] <= py1)
    ref_s = ref_xy[rm]
    if len(ref_s) == 0:
        return np.ones(len(pts_xy), dtype=bool)

    occ: set[tuple[int, int]] = set()
    rx_c = np.floor(ref_s[:, 0] * inv_c).astype(np.int32).tolist()
    ry_c = np.floor(ref_s[:, 1] * inv_c).astype(np.int32).tolist()
    for a, b in zip(rx_c, ry_c):
        occ.add((a, b))

    keep = np.ones(len(pts_xy), dtype=bool)
    qx_c = np.floor(pts_xy[:, 0] * inv_c).astype(np.int32).tolist()
    qy_c = np.floor(pts_xy[:, 1] * inv_c).astype(np.int32).tolist()
    for i, (cx, cy) in enumerate(zip(qx_c, qy_c)):
        hit = False
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if (cx + dx, cy + dy) in occ:
                    hit = True
                    break
            if hit:
                break
        if hit:
            keep[i] = False
    return keep


def _stream_raycast_max_z(points_xy: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
    """Proyecta XY al terreno/cordones reales (1 BVHTree vivo a la vez)."""
    n = len(points_xy)
    hit_mask = np.zeros(n, dtype=bool)
    z_max = np.full(n, -1e9, dtype=np.float32)
    if n == 0:
        return hit_mask, z_max, 0

    xs = points_xy[:, 0]
    ys = points_xy[:, 1]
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
        x0 = min(p.x for p in pts)
        x1 = max(p.x for p in pts)
        y0 = min(p.y for p in pts)
        y1 = max(p.y for p in pts)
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


def _jittered_hex_grid(
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    spacing: float,
    jitter: float,
    rng: np.random.Generator,
) -> np.ndarray:
    dy = spacing * math.sqrt(3.0) * 0.5
    ys = np.arange(y0, y1, dy, dtype=np.float32)
    xs_base = np.arange(x0, x1, spacing, dtype=np.float32)
    rows = []
    for ri, yv in enumerate(ys):
        off = 0.5 * spacing if (ri % 2 == 1) else 0.0
        xr = xs_base + off
        yr = np.full_like(xr, yv)
        rows.append(np.column_stack([xr, yr]))
    if not rows:
        return np.zeros((0, 2), dtype=np.float32)
    pts = np.vstack(rows)
    pts[:, 0] += rng.uniform(-jitter, jitter, size=len(pts)).astype(np.float32)
    pts[:, 1] += rng.uniform(-jitter, jitter, size=len(pts)).astype(np.float32)
    return pts


def _create_cloud_with_gn(
    name: str,
    ng_name: str,
    pts_xyz: np.ndarray,
    rot_z: np.ndarray,
    scale_xyz: np.ndarray,
    inst_idx: np.ndarray,
    canopy_tint_rgb: np.ndarray,
    col_target: bpy.types.Collection,
    col_tpl: bpy.types.Collection,
) -> bpy.types.Object:
    me = bpy.data.meshes.new(f"{name}_Mesh")
    me.from_pydata(pts_xyz.tolist(), [], [])

    a_rot = me.attributes.new(name="rot_z", type="FLOAT", domain="POINT")
    a_rot.data.foreach_set("value", np.asarray(rot_z, dtype=np.float32))

    a_sc = me.attributes.new(name="scale_xyz", type="FLOAT_VECTOR", domain="POINT")
    a_sc.data.foreach_set("vector", np.asarray(scale_xyz, dtype=np.float32).ravel())

    a_idx = me.attributes.new(name="inst_idx", type="INT", domain="POINT")
    a_idx.data.foreach_set("value", np.asarray(inst_idx, dtype=np.int32))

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
    n_col.inputs["Separate Children"].default_value = True
    n_col.inputs["Reset Children"].default_value = True

    n_idx = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_idx.location = (-460, 60)
    n_idx.data_type = "INT"
    n_idx.inputs["Name"].default_value = "inst_idx"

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
    n_iop.inputs["Pick Instance"].default_value = True

    ng.links.new(n_in.outputs["Geometry"], n_iop.inputs["Points"])
    ng.links.new(n_col.outputs["Instances"], n_iop.inputs["Instance"])
    ng.links.new(_named_attr_output(n_idx, "INT"), n_iop.inputs["Instance Index"])
    ng.links.new(n_comb.outputs["Vector"], n_iop.inputs["Rotation"])
    ng.links.new(_named_attr_output(n_sc, "VECTOR"), n_iop.inputs["Scale"])
    ng.links.new(n_iop.outputs["Instances"], n_out.inputs["Geometry"])

    mod = ob.modifiers.new(name=ng_name, type="NODES")
    mod.node_group = ng
    mod.show_viewport = False
    mod.show_render = True
    return ob


def _quadrant_counts(xy: np.ndarray) -> dict[str, int]:
    if len(xy) == 0:
        return {"W": 0, "NW": 0, "SW": 0, "S": 0, "E": 0, "N": 0}
    ang = np.degrees(np.arctan2(xy[:, 1], xy[:, 0]))
    return {
        "W": int(((ang >= 150) | (ang <= -150)).sum()),
        "NW": int(((ang >= 110) & (ang < 150)).sum()),
        "SW": int(((ang > -150) & (ang <= -110)).sum()),
        "S": int(((ang > -110) & (ang <= -60)).sum()),
        "N": int(((ang >= 60) & (ang < 110)).sum()),
        "E": int(((ang > -60) & (ang < 60)).sum()),
    }


def _parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    p = argparse.ArgumentParser()
    p.add_argument("--output", default="", help="Guardar .blend aqui (vacio = no guarda)")
    p.add_argument("--report-json", default="", help="Guardar resumen JSON aqui")
    return p.parse_args(argv)


def main() -> int:
    t0 = time.time()
    args = _parse_args(sys.argv)
    rss_before = _get_rss_mb()

    _cleanup_own_datablocks()

    scene_col = bpy.context.scene.collection
    parent_near = bpy.data.collections.get(PARENT_NEAR) or scene_col
    parent_far = bpy.data.collections.get(PARENT_FAR) or bpy.data.collections.get("SEC_07_Entorno_50km_y_Horizonte") or scene_col

    col_near = _create_collection(COL_NEAR, parent_near, hide_vp=False, hide_r=False)
    col_far = _create_collection(COL_FAR, parent_far, hide_vp=False, hide_r=False)
    col_tpl = _create_collection(COL_TPL, scene_col, hide_vp=True, hide_r=True)

    tpl_tris, tpl_mats = _build_archetypes(col_tpl)

    rng = np.random.default_rng(20261227)

    # Candidate sampling grids (stratified hexagonal jitter)
    cand_near = _jittered_hex_grid(-1600.0, 1200.0, -1600.0, 1600.0, spacing=17.0, jitter=6.0, rng=rng)
    cand_near = cand_near[cand_near[:, 0] <= 160.0]
    rn = np.hypot(cand_near[:, 0], cand_near[:, 1])
    cand_near = cand_near[(rn >= 190.0) & (rn <= 1500.0)]

    cand_mid = _jittered_hex_grid(-3600.0, 2300.0, -3600.0, 2700.0, spacing=30.0, jitter=10.5, rng=rng)
    cand_mid = cand_mid[cand_mid[:, 0] <= 160.0]
    rm = np.hypot(cand_mid[:, 0], cand_mid[:, 1])
    cand_mid = cand_mid[(rm > 1450.0) & (rm <= 3500.0)]

    cand_outer = _jittered_hex_grid(-6500.0, 2500.0, -6500.0, 4800.0, spacing=46.0, jitter=16.0, rng=rng)
    cand_outer = cand_outer[cand_outer[:, 0] <= 160.0]
    ro = np.hypot(cand_outer[:, 0], cand_outer[:, 1])
    cand_outer = cand_outer[(ro > 3450.0) & (ro <= 6500.0)]

    cand_far = np.vstack([cand_mid, cand_outer])

    # Load packed ortho images sequentially to keep transient RAM minimal
    near_ok = np.zeros(len(cand_near), dtype=bool)
    near_tint = np.zeros((len(cand_near), 3), dtype=np.float32)
    far_ok = np.zeros(len(cand_far), dtype=bool)
    far_tint = np.zeros((len(cand_far), 3), dtype=np.float32)

    img_sources = [
        ("svbc_iuac_ortho_z18_4k.png", (-650.0, 650.0, -750.0, 650.0), 0.0, 620.0),
        ("SVBC_ORTHOPHOTO_SAT.png", (-3217.4, 2201.2, -2818.4, 2565.1), 0.0, 3200.0),
        ("svbc_satelite_esri_48km_4k.jpg", (-24000.0, 24000.0, -24000.0, 24000.0), 0.0, 7000.0),
    ]
    r_near_all = np.hypot(cand_near[:, 0], cand_near[:, 1])
    r_far_all = np.hypot(cand_far[:, 0], cand_far[:, 1])
    ortho_diag: dict[str, dict[str, Any]] = {}

    for img_name, bounds, rmin, rmax in img_sources:
        loaded = _load_image_rgb_array(img_name)
        if loaded is None:
            ortho_diag[img_name] = {"found": False}
            continue
        rgb, w, h = loaded
        n_sel = np.flatnonzero((~near_ok) & (r_near_all >= rmin) & (r_near_all <= rmax))
        # Restrict to points inside bounds for priority fallthrough
        bx0, bx1, by0, by1 = bounds
        if len(n_sel) > 0:
            sub_ok, sub_tint = _sample_patch_green(cand_near[n_sel], rgb, w, h, bounds)
            near_ok[n_sel[sub_ok]] = True
            near_tint[n_sel[sub_ok]] = sub_tint[sub_ok]
            n_hit = int(sub_ok.sum())
        else:
            n_hit = 0
        f_sel = np.flatnonzero((~far_ok) & (r_far_all >= rmin) & (r_far_all <= rmax))
        if len(f_sel) > 0:
            sub_ok_f, sub_tint_f = _sample_patch_green(cand_far[f_sel], rgb, w, h, bounds)
            far_ok[f_sel[sub_ok_f]] = True
            far_tint[f_sel[sub_ok_f]] = sub_tint_f[sub_ok_f]
            f_hit = int(sub_ok_f.sum())
        else:
            f_hit = 0
        ortho_diag[img_name] = {"found": True, "size": [w, h], "near_hits": n_hit, "far_hits": f_hit}
        del rgb, loaded
        gc.collect()

    near_xy = cand_near[near_ok]
    near_ct = near_tint[near_ok]
    far_xy = cand_far[far_ok]
    far_ct = far_tint[far_ok]

    # Exclusion 1: Exact rasterized runways/taxiways/aprons (+28 m) & terminals (+18 m)
    cell = 4.0
    ex_x0, ex_x1, ex_y0, ex_y1 = -2000.0, 600.0, -2000.0, 2000.0
    paved_mask = _build_exclusion_raster(EXCLUSION_PAVED_COLS, ex_x0, ex_x1, ex_y0, ex_y1, cell, dilate_cells=7)
    bldg_mask = _build_exclusion_raster(EXCLUSION_BLDG_COLS, ex_x0, ex_x1, ex_y0, ex_y1, cell, dilate_cells=5)
    combined_mask = paved_mask | bldg_mask

    def _apply_geometric_exclusions(xy: np.ndarray, ct: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict[str, int]]:
        if len(xy) == 0:
            return xy, ct, {"paved_or_term": 0, "iuac_hangar_box": 0}
        hit_r = _sample_raster_mask(xy, combined_mask, ex_x0, ex_y0, cell)
        # Hard core boxes: IUAC/terminales/hangares + cerca perimetral hangares
        x, y = xy[:, 0], xy[:, 1]
        in_core = (x >= -130.0) & (x <= 440.0) & (y >= -560.0) & (y <= 120.0)
        in_hangars = (x >= -110.0) & (x <= 300.0) & (y >= 35.0) & (y <= 585.0)
        in_r190 = np.hypot(x, y) < 190.0
        bad_box = in_core | in_hangars | in_r190
        keep = (~hit_r) & (~bad_box)
        return xy[keep], ct[keep], {"paved_or_term": int(hit_r.sum()), "iuac_hangar_box": int((bad_box & (~hit_r)).sum())}

    near_xy, near_ct, ex_n = _apply_geometric_exclusions(near_xy, near_ct)
    far_xy, far_ct, ex_f = _apply_geometric_exclusions(far_xy, far_ct)

    # Exclusion 2: Urban buildings from Ent50k_Edificaciones_Pts (16 m buffer) & dedup existing Ent50k_Bosque_Lejano_Pts (12 m)
    ob_blds = bpy.data.objects.get("Ent50k_Edificaciones_Pts")
    bld_xy = np.zeros((0, 2), dtype=np.float32)
    if ob_blds and ob_blds.type == "MESH" and ob_blds.data.vertices:
        bv = np.empty(len(ob_blds.data.vertices) * 3, dtype=np.float32)
        ob_blds.data.vertices.foreach_get("co", bv)
        bld_xy = bv.reshape((-1, 3))[:, :2].copy()
        del bv

    ob_et = bpy.data.objects.get("Ent50k_Bosque_Lejano_Pts")
    et_xy = np.zeros((0, 2), dtype=np.float32)
    if ob_et and ob_et.type == "MESH" and ob_et.data.vertices:
        tv = np.empty(len(ob_et.data.vertices) * 3, dtype=np.float32)
        ob_et.data.vertices.foreach_get("co", tv)
        et_xy = tv.reshape((-1, 3))[:, :2].copy()
        del tv

    kn_b = _build_spatial_hash_filter(near_xy, bld_xy, 16.0)
    near_xy, near_ct = near_xy[kn_b], near_ct[kn_b]
    kf_b = _build_spatial_hash_filter(far_xy, bld_xy, 16.0)
    far_xy, far_ct = far_xy[kf_b], far_ct[kf_b]

    kn_t = _build_spatial_hash_filter(near_xy, et_xy, 12.0)
    near_xy, near_ct = near_xy[kn_t], near_ct[kn_t]
    kf_t = _build_spatial_hash_filter(far_xy, et_xy, 12.0)
    far_xy, far_ct = far_xy[kf_t], far_ct[kf_t]

    # Cap density gently if huge (keep best coverage evenly distributed)
    MAX_NEAR = 22000
    MAX_FAR = 52000
    if len(near_xy) > MAX_NEAR:
        sel = rng.choice(len(near_xy), size=MAX_NEAR, replace=False)
        sel.sort()
        near_xy, near_ct = near_xy[sel], near_ct[sel]
    if len(far_xy) > MAX_FAR:
        sel = rng.choice(len(far_xy), size=MAX_FAR, replace=False)
        sel.sort()
        far_xy, far_ct = far_xy[sel], far_ct[sel]

    # Streaming BVH Z projection onto terrain & mountain cordons
    n_near = len(near_xy)
    all_xy = np.vstack([near_xy, far_xy]) if (n_near + len(far_xy)) > 0 else np.zeros((0, 2), dtype=np.float32)
    hit_all, z_all, n_terr = _stream_raycast_max_z(all_xy)

    hn, zn = hit_all[:n_near], z_all[:n_near]
    hf, zf = hit_all[n_near:], z_all[n_near:]
    near_xy, near_ct, zn = near_xy[hn], near_ct[hn], zn[hn]
    far_xy, far_ct, zf = far_xy[hf], far_ct[hf], zf[hf]

    # Assemble point attributes
    def _build_attrs(xy: np.ndarray, zs: np.ndarray, sc_lo: float, sc_hi: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        m = len(xy)
        pts = np.column_stack([xy, zs]).astype(np.float32) if m > 0 else np.zeros((0, 3), dtype=np.float32)
        rot_z = rng.uniform(0.0, 2.0 * math.pi, size=m).astype(np.float32)
        base_s = rng.uniform(sc_lo, sc_hi, size=m).astype(np.float32)
        sc_xyz = np.column_stack([
            base_s * rng.uniform(0.88, 1.14, size=m).astype(np.float32),
            base_s * rng.uniform(0.88, 1.14, size=m).astype(np.float32),
            base_s * rng.uniform(0.76, 1.24, size=m).astype(np.float32),
        ]).astype(np.float32)
        # 45% dense broadleaf, 35% olive umbrella, 20% low scrub
        idx = rng.choice(np.array([0, 1, 2], dtype=np.int32), size=m, p=[0.45, 0.35, 0.20])
        return pts, rot_z, sc_xyz, idx

    n_pts, n_rot, n_sc, n_idx = _build_attrs(near_xy, zn, 0.65, 1.15)
    f_pts, f_rot, f_sc, f_idx = _build_attrs(far_xy, zf, 1.35, 2.35)

    # Zero-collision verification directly on final placed points
    col_paved_near = int(_sample_raster_mask(near_xy, paved_mask, ex_x0, ex_y0, cell).sum()) if len(near_xy) else 0
    col_paved_far = int(_sample_raster_mask(far_xy, paved_mask, ex_x0, ex_y0, cell).sum()) if len(far_xy) else 0
    col_term_near = int(_sample_raster_mask(near_xy, bldg_mask, ex_x0, ex_y0, cell).sum()) if len(near_xy) else 0
    col_term_far = int(_sample_raster_mask(far_xy, bldg_mask, ex_x0, ex_y0, cell).sum()) if len(far_xy) else 0

    if len(n_pts) > 0:
        _create_cloud_with_gn(
            "BosqueOeste_Cercano_Pts", "GN_BosqueOeste_Cercano",
            n_pts, n_rot, n_sc, n_idx, near_ct, col_near, col_tpl,
        )
    if len(f_pts) > 0:
        _create_cloud_with_gn(
            "BosqueOeste_Fondo_Pts", "GN_BosqueOeste_Fondo",
            f_pts, f_rot, f_sc, f_idx, far_ct, col_far, col_tpl,
        )

    # Release large temporary arrays before RSS reading & save
    del paved_mask, bldg_mask, combined_mask, bld_xy, et_xy, cand_near, cand_mid, cand_outer, cand_far
    gc.collect()
    bpy.context.view_layer.update()
    rss_after = _get_rss_mb()

    report = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "blender": bpy.app.version_string,
        "templates_tris": tpl_tris,
        "template_mats": tpl_mats,
        "ortho_diag": ortho_diag,
        "terrain_bvhs": n_terr,
        "exclusions_near": ex_n,
        "exclusions_far": ex_f,
        "near_count": int(len(n_pts)),
        "far_count": int(len(f_pts)),
        "total_added": int(len(n_pts) + len(f_pts)),
        "near_quadrants": _quadrant_counts(near_xy),
        "far_quadrants": _quadrant_counts(far_xy),
        "verify_collisions": {
            "paved_near": col_paved_near,
            "paved_far": col_paved_far,
            "term_near": col_term_near,
            "term_far": col_term_far,
        },
        "realize_instances": False,
        "new_image_textures": 0,
        "rss_before_mb": round(rss_before, 1),
        "rss_after_mb": round(rss_after, 1),
        "rss_delta_mb": round(rss_after - rss_before, 1) if (rss_before > 0 and rss_after > 0) else -1.0,
    }

    if args.output:
        bpy.ops.file.pack_all()
        out_p = Path(args.output).resolve()
        tmp_p = out_p.with_suffix(".tmp.blend")
        if tmp_p.exists():
            tmp_p.unlink()
        bpy.ops.wm.save_as_mainfile(filepath=str(tmp_p), compress=True)
        os.replace(tmp_p, out_p)
        report["saved_to"] = str(out_p)
        report["saved_size_bytes"] = out_p.stat().st_size

    report["elapsed_s"] = round(time.time() - t0, 2)
    if args.report_json:
        rp = Path(args.report_json)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("[BOSQUE_OESTE_DONE]", json.dumps(report, ensure_ascii=False), flush=True)
    assert col_paved_near == 0 and col_paved_far == 0 and col_term_near == 0 and col_term_far == 0, (
        f"Collision detected: {report['verify_collisions']}"
    )
    assert report["total_added"] >= 15000, f"Too few green forest points added: {report['total_added']}"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
