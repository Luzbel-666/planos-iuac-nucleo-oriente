"""Upgrade L7: realistic tropical foliage, leafy mid-ground trees & 3D-rotated far forest canopies.

Idempotent, Blender 3.6 LTS + 4.5 LTS compatible, atomic save.
- NEVER modifies the 9 locked interior/stucco materials in mats_probe.json.
- NEVER modifies SVBC_Pistas_15_33_y_02_20 or INT_FINAL_Edificio_IUAC_Root (Gate 8).
- NEVER uses Realize Instances and adds 0 new image textures.
- Upgrades mid-ground BosqueOeste_Cercano_Pts (4,948 pts) from smooth domes to leafy _Tpl_shade_tree_a.
- Rebuilds all 8 far-forest archetypes in-place as asymmetric faceted multi-cluster crowns + root-anchored trunks.
- Adds full deterministic 3D random rotation (`rot_xyz`) across all 8 Geometry Nodes forest clouds + gentle tilt on foreground trees/palms.
- Upgrades hero mango, broadleaf, far-canopy, and date-palm frond shaders for varied per-tree light reflection.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import sys
import zlib
from pathlib import Path
from typing import Any

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

LOCKED_MATERIALS = (
    "Pared_Estuco_Azul_Aviacion",
    "Int_Terrazzo_PB_Gris",
    "Int_Azul_Liso_PB",
    "Int_Techo_Blanco_Mate",
    "Int_Pared_Blanca_Satin",
    "Int_Zocalo_Gris_Medio",
    "Int_Terrazzo_Escalera_Claro",
    "Int_Gris_Tablero_Medio",
    "Int_Metal_Oscuro",
)

BARK_MAT_NAME = "Mat_Bosque_Tronco_L7"

# (obj_name, gn_name, max_tilt_deg, apply_aniso_xy)
FOREST_CLOUDS = (
    ("BosqueNorte_Gigante_Pts", "GN_BosqueNorte_Gigante", 18.0, True),
    ("BosqueOeste_Fondo_Pts", "GN_BosqueOeste_Fondo", 18.0, True),
    ("Ent50k_Bosque_Lejano_Pts", "GN_Ent50k_Bosque_Lejano", 20.0, True),
    ("BosqueNorte_Cercano_Pts", "GN_BosqueNorte_Cercano", 6.0, False),
    ("BosqueOeste_Cercano_Pts", "GN_BosqueOeste_Cercano", 6.0, False),
    ("Ent50k_Bosque_Cerca_Broadleaf_Pts", "GN_Ent50k_Bosque_Broadleaf", 7.0, False),
    ("Ent50k_Bosque_Cerca_Palmas_Pts", "GN_Ent50k_Bosque_Palmas", 8.0, False),
    ("Horizonte_Palmas_Perimetral", "GN_Horizonte_Palmas_Perimetral", 8.0, False),
)

# (collection, object_name, style, width, height, n_clusters, seed)
FAR_ARCHETYPES = (
    ("_Tpl_Bosque_Norte_Inst", "BosqueNorte_Tpl_0_SamanCopa", "umbrella", 13.2, 10.6, 13, 7101),
    ("_Tpl_Bosque_Norte_Inst", "BosqueNorte_Tpl_1_FrondosoAlto", "tall", 9.6, 13.2, 12, 7102),
    ("_Tpl_Bosque_Norte_Inst", "BosqueNorte_Tpl_2_MatorralRibera", "scrub", 9.4, 6.8, 10, 7103),
    ("_Tpl_Bosque_Oeste_Inst", "BosqueOeste_Tpl_0_CopaDensa", "tall", 11.4, 11.0, 12, 7201),
    ("_Tpl_Bosque_Oeste_Inst", "BosqueOeste_Tpl_1_CopaOliva", "umbrella", 13.0, 9.2, 12, 7202),
    ("_Tpl_Bosque_Oeste_Inst", "BosqueOeste_Tpl_2_MatorralBajo", "scrub", 9.8, 5.2, 9, 7203),
    ("_Tpl_Entorno_50km_TreesFar", "Ent50k_Tree_0_CopaOscura", "tall", 12.0, 12.8, 12, 7301),
    ("_Tpl_Entorno_50km_TreesFar", "Ent50k_Tree_1_CopaOliva", "umbrella", 14.0, 9.8, 13, 7302),
)

# (mat_name, use_canopy_tint, palette_4_stops_linear_rgba)
FAR_CANOPY_PALETTES = (
    (
        "Mat_BosqueNorte_Densa",
        True,
        [(0.0, (0.016, 0.042, 0.013, 1.0)), (0.38, (0.030, 0.068, 0.020, 1.0)), (0.72, (0.048, 0.082, 0.026, 1.0)), (1.0, (0.068, 0.088, 0.034, 1.0))],
    ),
    (
        "Mat_BosqueNorte_Oliva",
        True,
        [(0.0, (0.028, 0.050, 0.017, 1.0)), (0.38, (0.050, 0.074, 0.024, 1.0)), (0.74, (0.076, 0.092, 0.033, 1.0)), (1.0, (0.098, 0.096, 0.044, 1.0))],
    ),
    (
        "Mat_BosqueNorte_Ribera",
        True,
        [(0.0, (0.020, 0.048, 0.015, 1.0)), (0.40, (0.038, 0.074, 0.023, 1.0)), (0.75, (0.062, 0.086, 0.029, 1.0)), (1.0, (0.084, 0.090, 0.038, 1.0))],
    ),
    (
        "Mat_BosqueOeste_Densa",
        True,
        [(0.0, (0.018, 0.044, 0.014, 1.0)), (0.40, (0.034, 0.070, 0.021, 1.0)), (0.74, (0.055, 0.084, 0.028, 1.0)), (1.0, (0.078, 0.090, 0.038, 1.0))],
    ),
    (
        "Mat_BosqueOeste_Oliva",
        True,
        [(0.0, (0.032, 0.052, 0.018, 1.0)), (0.38, (0.056, 0.076, 0.026, 1.0)), (0.74, (0.084, 0.094, 0.036, 1.0)), (1.0, (0.108, 0.098, 0.046, 1.0))],
    ),
    (
        "Mat_BosqueOeste_Matorral",
        True,
        [(0.0, (0.030, 0.046, 0.018, 1.0)), (0.38, (0.052, 0.068, 0.026, 1.0)), (0.72, (0.078, 0.082, 0.036, 1.0)), (1.0, (0.102, 0.090, 0.048, 1.0))],
    ),
    (
        "Mat_Ent50k_Copa_Oscura",
        False,
        [(0.0, (0.017, 0.042, 0.014, 1.0)), (0.40, (0.032, 0.068, 0.021, 1.0)), (0.75, (0.054, 0.082, 0.028, 1.0)), (1.0, (0.076, 0.090, 0.036, 1.0))],
    ),
    (
        "Mat_Ent50k_Copa_Oliva",
        False,
        [(0.0, (0.032, 0.052, 0.018, 1.0)), (0.40, (0.056, 0.078, 0.027, 1.0)), (0.74, (0.084, 0.096, 0.036, 1.0)), (1.0, (0.110, 0.100, 0.048, 1.0))],
    ),
)


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", type=str, default="")
    return ap.parse_args(argv)


def get_rss_mb() -> float:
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
            fn = getattr(k32, "K32GetProcessMemoryInfo", None) or ctypes.windll.psapi.GetProcessMemoryInfo
            fn.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PMC), ctypes.c_ulong]
            fn.restype = ctypes.c_int
            if fn(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
                return round(pmc.WorkingSetSize / 1048576.0, 1)
        except Exception:
            pass
    return -1.0


def find_sock(node: bpy.types.Node, name: str, stype: str, is_out: bool = False):
    col = node.outputs if is_out else node.inputs
    for s in col:
        if s.name == name and s.type == stype:
            return s
    for s in col:
        if s.type == stype and getattr(s, "enabled", True):
            return s
    for s in col:
        if s.type == stype:
            return s
    raise KeyError(f"Socket {name} ({stype}) missing on {node.name} ({node.type})")


def set_bsdf_input(bsdf: bpy.types.Node, names: tuple[str, ...], val: Any) -> str | None:
    for nm in names:
        s = bsdf.inputs.get(nm)
        if s is not None:
            s.default_value = val
            return nm
    return None


def get_bsdf_socket(bsdf: bpy.types.Node, names: tuple[str, ...]):
    for nm in names:
        s = bsdf.inputs.get(nm)
        if s is not None:
            return s
    return None


def _new_rgba_mix(
    nt: bpy.types.NodeTree,
    blend_type: str,
    fac: float | bpy.types.NodeSocket,
    a: Any,
    b: Any,
    loc: tuple[float, float],
    name: str,
) -> bpy.types.NodeSocket:
    mx = nt.nodes.new("ShaderNodeMix")
    mx.name = name
    mx.data_type = "RGBA"
    mx.blend_type = blend_type
    mx.clamp_factor = True
    mx.location = loc
    if isinstance(fac, (int, float)):
        mx.inputs[0].default_value = float(fac)
    else:
        nt.links.new(fac, mx.inputs[0])
    a_in = find_sock(mx, "A", "RGBA", False)
    b_in = find_sock(mx, "B", "RGBA", False)
    if isinstance(a, tuple):
        a_in.default_value = a
    else:
        nt.links.new(a, a_in)
    if isinstance(b, tuple):
        b_in.default_value = b
    else:
        nt.links.new(b, b_in)
    return find_sock(mx, "Result", "RGBA", True)


def _new_val_mix(
    nt: bpy.types.NodeTree,
    fac: float | bpy.types.NodeSocket,
    a: float | bpy.types.NodeSocket,
    b: float | bpy.types.NodeSocket,
    loc: tuple[float, float],
    name: str,
) -> bpy.types.NodeSocket:
    mx = nt.nodes.new("ShaderNodeMix")
    mx.name = name
    mx.data_type = "FLOAT"
    mx.clamp_factor = True
    mx.location = loc
    if isinstance(fac, (int, float)):
        mx.inputs[0].default_value = float(fac)
    else:
        nt.links.new(fac, mx.inputs[0])
    a_in = find_sock(mx, "A", "VALUE", False)
    b_in = find_sock(mx, "B", "VALUE", False)
    if isinstance(a, (int, float)):
        a_in.default_value = float(a)
    else:
        nt.links.new(a, a_in)
    if isinstance(b, (int, float)):
        b_in.default_value = float(b)
    else:
        nt.links.new(b, b_in)
    return find_sock(mx, "Result", "VALUE", True)


def _named_attr_output(node: bpy.types.Node, want_type: str):
    for out in node.outputs:
        if out.name == "Attribute" and out.type == want_type and getattr(out, "enabled", True):
            return out
    for out in node.outputs:
        if out.name == "Attribute" and out.type == want_type:
            return out
    return node.outputs[0]


def snapshot_mat_sig(mat: bpy.types.Material | None) -> dict[str, Any] | str:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return "MISSING_OR_NO_NODES"
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    binfo: dict[str, Any] = {}
    if bsdf:
        for sn in ("Base Color", "Roughness", "Metallic", "Clearcoat", "Coat Weight", "Normal"):
            s = bsdf.inputs.get(sn)
            if s is None:
                continue
            if s.is_linked:
                lk = s.links[0]
                binfo[sn] = f"LINK:{lk.from_node.name}({lk.from_node.type}).{lk.from_socket.name}"
            elif sn == "Base Color":
                binfo[sn] = [round(float(x), 4) for x in s.default_value]
            elif sn != "Normal":
                binfo[sn] = round(float(s.default_value), 4)
    return {"bsdf": binfo, "node_count": len(nt.nodes), "link_count": len(nt.links)}


def det_seed(tag: str) -> int:
    return (zlib.crc32(tag.encode("utf-8")) & 0xFFFFFFFF) ^ 0x7A17F0E5


# ---------------------------------------------------------------------------
# 2B. Shared bark material & asymmetric faceted multi-cluster tree archetypes
# ---------------------------------------------------------------------------
def ensure_bark_material() -> bpy.types.Material:
    mat = bpy.data.materials.get(BARK_MAT_NAME) or bpy.data.materials.new(BARK_MAT_NAME)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (300, 0)
    bsdf.inputs["Roughness"].default_value = 0.92
    set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.08)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-760, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (4.5, 4.5, 1.2)
    mp.location = (-560, 0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 6.0
    ns.inputs["Detail"].default_value = 8.0
    ns.inputs["Roughness"].default_value = 0.72
    ns.location = (-340, 0)
    nt.links.new(mp.outputs["Vector"], ns.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-100, 140)
    cr = ramp.color_ramp
    cr.elements[0].position = 0.25
    cr.elements[0].color = (0.042, 0.032, 0.022, 1.0)
    cr.elements[1].position = 0.78
    cr.elements[1].color = (0.095, 0.074, 0.052, 1.0)
    nt.links.new(ns.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.45
    bp.inputs["Distance"].default_value = 0.02
    bp.location = (60, -140)
    nt.links.new(ns.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _add_tapered_limb(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    r0: float,
    r1: float,
    sides: int,
    mat_idx: int,
) -> None:
    d = p1 - p0
    ln = d.length
    if ln < 1e-4:
        return
    z_ax = d.normalized()
    ref = Vector((1.0, 0.0, 0.0)) if abs(z_ax.x) < 0.85 else Vector((0.0, 1.0, 0.0))
    x_ax = z_ax.cross(ref).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    v_bot = []
    v_top = []
    for i in range(sides):
        ang = 2.0 * math.pi * i / sides
        ca, sa = math.cos(ang), math.sin(ang)
        off = x_ax * ca + y_ax * sa
        v_bot.append(bm.verts.new(p0 + off * r0))
        v_top.append(bm.verts.new(p1 + off * r1))
    for i in range(sides):
        j = (i + 1) % sides
        f = bm.faces.new((v_bot[i], v_bot[j], v_top[j], v_top[i]))
        f.material_index = mat_idx
        f.smooth = False
    f_cap = bm.faces.new(v_top)
    f_cap.material_index = mat_idx
    f_cap.smooth = False


def _add_leaf_tuft(
    bm: bmesh.types.BMesh,
    center: Vector,
    rx: float,
    ry: float,
    rz: float,
    rng: np.random.Generator,
    mat_idx: int,
) -> None:
    res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    verts = res["verts"]
    px, py, pz = float(rng.uniform(0, 6.28)), float(rng.uniform(0, 6.28)), float(rng.uniform(0, 6.28))
    yaw = float(rng.uniform(0.0, 2.0 * math.pi))
    cy, sy = math.cos(yaw), math.sin(yaw)
    for v in verts:
        n = v.co.normalized()
        disp = (
            1.0
            + 0.16 * math.sin(n.x * 3.7 + px) * math.cos(n.y * 3.1 + py)
            + 0.12 * math.sin(n.z * 4.3 + pz)
            + float(rng.uniform(-0.14, 0.14))
        )
        lx = n.x * rx * disp
        ly = n.y * ry * disp
        lz = n.z * rz * disp
        # Slightly flatten underside of each bough tuft for tropical realism
        if lz < 0.0:
            lz *= 0.72
        wx = cy * lx - sy * ly
        wy = sy * lx + cy * ly
        v.co = center + Vector((wx, wy, lz))

    vset = set(verts)
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx
            f.smooth = False  # Faceted organic tuft lighting!


def rebuild_far_archetype(
    col_name: str,
    obj_name: str,
    style: str,
    width: float,
    height: float,
    n_clusters: int,
    seed: int,
    bark_mat: bpy.types.Material,
) -> dict[str, Any]:
    col = bpy.data.collections.get(col_name)
    obj = bpy.data.objects.get(obj_name)
    if obj is None or obj.type != "MESH" or obj.data is None:
        return {"status": "MISSING", "col": col_name}
    me = obj.data
    rng = np.random.default_rng(seed)

    # Preserve slot 0 foliage material, ensure slot 1 is shared bark
    fol_mat = me.materials[0] if len(me.materials) >= 1 and me.materials[0] is not None else None
    me.materials.clear()
    me.materials.append(fol_mat)
    me.materials.append(bark_mat)

    bm = bmesh.new()

    if style == "scrub":
        # Multi-stem gnarly base anchored deep at Z = -0.80 m
        for _ in range(3):
            p0 = Vector((float(rng.uniform(-0.45, 0.45)), float(rng.uniform(-0.45, 0.45)), -0.80))
            p1 = Vector((float(rng.uniform(-1.5, 1.5)), float(rng.uniform(-1.5, 1.5)), height * float(rng.uniform(0.32, 0.48))))
            _add_tapered_limb(bm, p0, p1, 0.24, 0.11, 5, mat_idx=1)

        # Wide ragged low clump crown
        for i in range(n_clusters):
            ang = 2.0 * math.pi * i / max(n_clusters - 1, 1) + float(rng.uniform(-0.35, 0.35))
            if i == n_clusters - 1:
                rad = float(rng.uniform(0.0, width * 0.14))
                cz = height * float(rng.uniform(0.55, 0.72))
            else:
                rad = width * float(rng.uniform(0.16, 0.38))
                cz = height * float(rng.uniform(0.28, 0.62))
            cx = rad * math.cos(ang) + float(rng.uniform(-0.5, 0.5))
            cy = rad * math.sin(ang) + float(rng.uniform(-0.5, 0.5))
            rx = width * float(rng.uniform(0.16, 0.26))
            ry = width * float(rng.uniform(0.14, 0.24))
            rz = height * float(rng.uniform(0.22, 0.34))
            _add_leaf_tuft(bm, Vector((cx, cy, cz)), rx, ry, rz, rng, mat_idx=0)
    else:
        # Root-anchored crooked trunk (Z = -0.95 m prevents floating even at +/-20 deg tilt on slopes!)
        trunk_h = height * (0.44 if style == "umbrella" else 0.40)
        p0 = Vector((0.0, 0.0, -0.95))
        p_mid = Vector((float(rng.uniform(-0.35, 0.35)), float(rng.uniform(-0.35, 0.35)), trunk_h * 0.48))
        p_top = Vector((float(rng.uniform(-0.60, 0.60)), float(rng.uniform(-0.60, 0.60)), trunk_h))
        r_base = width * 0.048
        r_mid = width * 0.036
        r_top = width * 0.025
        _add_tapered_limb(bm, p0, p_mid, r_base, r_mid, 6, mat_idx=1)
        _add_tapered_limb(bm, p_mid, p_top, r_mid, r_top, 6, mat_idx=1)

        # 3 asymmetric primary forked limbs reaching into foliage boughs
        n_limbs = 3
        base_ang = float(rng.uniform(0.0, 2.0 * math.pi))
        for k in range(n_limbs):
            la = base_ang + (2.0 * math.pi * k / n_limbs) + float(rng.uniform(-0.38, 0.38))
            lr = width * float(rng.uniform(0.20, 0.34))
            lz = height * (float(rng.uniform(0.60, 0.72)) if style == "umbrella" else float(rng.uniform(0.56, 0.74)))
            lp = Vector((p_top.x + lr * math.cos(la), p_top.y + lr * math.sin(la), lz))
            _add_tapered_limb(bm, p_top - Vector((0.0, 0.0, 0.35)), lp, r_top * 0.9, r_top * 0.42, 5, mat_idx=1)

        if style == "umbrella":
            # Layered wide spreading Saman / tropical umbrella crown with daylight gaps
            n_lower = n_clusters - 4
            for i in range(n_lower):
                ang = 2.0 * math.pi * i / n_lower + float(rng.uniform(-0.30, 0.30))
                rad = width * float(rng.uniform(0.24, 0.42))
                cx = p_top.x + rad * math.cos(ang)
                cy = p_top.y + rad * math.sin(ang)
                cz = height * float(rng.uniform(0.58, 0.74))
                rx = width * float(rng.uniform(0.16, 0.24))
                ry = width * float(rng.uniform(0.13, 0.21))
                rz = height * float(rng.uniform(0.12, 0.19))
                _add_leaf_tuft(bm, Vector((cx, cy, cz)), rx, ry, rz, rng, mat_idx=0)
            for i in range(4):
                ang = base_ang + 2.0 * math.pi * i / 4.0 + float(rng.uniform(-0.4, 0.4))
                rad = width * float(rng.uniform(0.06, 0.22))
                cx = p_top.x + rad * math.cos(ang)
                cy = p_top.y + rad * math.sin(ang)
                cz = height * float(rng.uniform(0.75, 0.88))
                rx = width * float(rng.uniform(0.17, 0.26))
                ry = width * float(rng.uniform(0.15, 0.23))
                rz = height * float(rng.uniform(0.13, 0.18))
                _add_leaf_tuft(bm, Vector((cx, cy, cz)), rx, ry, rz, rng, mat_idx=0)
        else:
            # Tall uneven multi-tier tropical broadleaf with one off-center upper peak
            n_low = max(4, n_clusters // 2)
            for i in range(n_low):
                ang = 2.0 * math.pi * i / n_low + float(rng.uniform(-0.32, 0.32))
                rad = width * float(rng.uniform(0.20, 0.36))
                cx = p_top.x + rad * math.cos(ang)
                cy = p_top.y + rad * math.sin(ang)
                cz = height * float(rng.uniform(0.46, 0.64))
                rx = width * float(rng.uniform(0.17, 0.26))
                ry = width * float(rng.uniform(0.15, 0.24))
                rz = height * float(rng.uniform(0.15, 0.23))
                _add_leaf_tuft(bm, Vector((cx, cy, cz)), rx, ry, rz, rng, mat_idx=0)
            n_mid = max(3, n_clusters - n_low - 1)
            for i in range(n_mid):
                ang = base_ang + 2.0 * math.pi * i / n_mid + float(rng.uniform(-0.4, 0.4))
                rad = width * float(rng.uniform(0.12, 0.28))
                cx = p_top.x + rad * math.cos(ang)
                cy = p_top.y + rad * math.sin(ang)
                cz = height * float(rng.uniform(0.66, 0.80))
                rx = width * float(rng.uniform(0.16, 0.24))
                ry = width * float(rng.uniform(0.14, 0.22))
                rz = height * float(rng.uniform(0.14, 0.22))
                _add_leaf_tuft(bm, Vector((cx, cy, cz)), rx, ry, rz, rng, mat_idx=0)
            # Off-center upper peak bough so rotation dramatically alters silhouette
            peak_a = base_ang + float(rng.uniform(0.3, 1.2))
            peak_r = width * float(rng.uniform(0.08, 0.16))
            _add_leaf_tuft(
                bm,
                Vector((p_top.x + peak_r * math.cos(peak_a), p_top.y + peak_r * math.sin(peak_a), height * 0.86)),
                width * 0.19,
                width * 0.16,
                height * 0.16,
                rng,
                mat_idx=0,
            )

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    if hasattr(me, "use_auto_smooth"):
        me.use_auto_smooth = False
    me.update()

    # Check actual triangle count
    tri_est = sum(max(1, len(p.vertices) - 2) for p in me.polygons)
    return {
        "col": col.name if col else None,
        "verts": len(me.vertices),
        "polys": len(me.polygons),
        "tris": tri_est,
        "any_smooth": any(p.use_smooth for p in me.polygons),
        "dims": [round(float(d), 2) for d in obj.dimensions],
    }


# ---------------------------------------------------------------------------
# 2A + 2C. Forest point clouds: rot_xyz 3D rotation, aniso scale & mid-ground upgrade
# ---------------------------------------------------------------------------
def _set_vec3_attr(me: bpy.types.Mesh, name: str, data: np.ndarray) -> None:
    old = me.attributes.get(name)
    if old is not None and (old.data_type != "FLOAT_VECTOR" or old.domain != "POINT"):
        me.attributes.remove(old)
        old = None
    attr = old if old is not None else me.attributes.new(name=name, type="FLOAT_VECTOR", domain="POINT")
    attr.data.foreach_set("vector", np.asarray(data, dtype=np.float32).ravel())


def upgrade_forest_clouds() -> dict[str, Any]:
    col_shade_a = bpy.data.collections.get("_Tpl_shade_tree_a")
    rep: dict[str, Any] = {}

    for obj_nm, gn_nm, max_tilt_deg, do_aniso in FOREST_CLOUDS:
        obj = bpy.data.objects.get(obj_nm)
        ng = bpy.data.node_groups.get(gn_nm)
        if obj is None or obj.type != "MESH" or ng is None:
            rep[obj_nm] = {"status": "MISSING", "gn": gn_nm}
            continue
        me = obj.data
        n = len(me.vertices)
        if n == 0:
            rep[obj_nm] = {"status": "EMPTY"}
            continue

        rng = np.random.default_rng(det_seed(obj_nm))
        tilt_rad = math.radians(max_tilt_deg)
        rx = rng.uniform(-tilt_rad, tilt_rad, size=n).astype(np.float32)
        ry = rng.uniform(-tilt_rad, tilt_rad, size=n).astype(np.float32)
        rz = rng.uniform(0.0, 2.0 * math.pi, size=n).astype(np.float32)
        rot_xyz = np.stack([rx, ry, rz], axis=1)
        _set_vec3_attr(me, "rot_xyz", rot_xyz)

        aniso_applied = False
        if do_aniso and not obj.get("iuac_l7_aniso_done"):
            sc_attr = me.attributes.get("scale_xyz")
            if sc_attr is not None and sc_attr.data_type == "FLOAT_VECTOR" and len(sc_attr.data) == n:
                sc = np.empty(n * 3, dtype=np.float32)
                sc_attr.data.foreach_get("vector", sc)
                sc = sc.reshape(n, 3)
                sc[:, 0] *= rng.uniform(0.88, 1.12, size=n).astype(np.float32)
                sc[:, 1] *= rng.uniform(0.88, 1.12, size=n).astype(np.float32)
                sc_attr.data.foreach_set("vector", sc.ravel())
                obj["iuac_l7_aniso_done"] = True
                aniso_applied = True

        # Clean prior L7 GN helper nodes for strict idempotency
        for nd in list(ng.nodes):
            if nd.name.startswith("IUAC_L7_"):
                ng.nodes.remove(nd)

        iop = next((nd for nd in ng.nodes if nd.type == "INSTANCE_ON_POINTS"), None)
        if iop is None:
            rep[obj_nm] = {"status": "NO_IOP", "n": n}
            continue

        # Wire full 3D rot_xyz attribute -> Instance on Points.Rotation
        nd_rot = ng.nodes.new("GeometryNodeInputNamedAttribute")
        nd_rot.name = "IUAC_L7_RotXYZ"
        nd_rot.data_type = "FLOAT_VECTOR"
        nd_rot.inputs["Name"].default_value = "rot_xyz"
        nd_rot.location = (iop.location.x - 280, iop.location.y - 120)
        for lk in list(iop.inputs["Rotation"].links):
            ng.links.remove(lk)
        ng.links.new(_named_attr_output(nd_rot, "FLOAT_VECTOR"), iop.inputs["Rotation"])

        inst_col_name = None
        if obj_nm == "BosqueOeste_Cercano_Pts" and col_shade_a is not None:
            # 2A: Replace smooth domes with leafy _Tpl_shade_tree_a (already in RAM!)
            ci = next((nd for nd in ng.nodes if nd.type == "COLLECTION_INFO"), None)
            if ci is not None:
                ci.inputs[0].default_value = col_shade_a
                ci.inputs[1].default_value = False
                ci.inputs[2].default_value = False
                inst_col_name = col_shade_a.name
            iop.inputs["Pick Instance"].default_value = False
            for lk in list(iop.inputs["Instance Index"].links):
                ng.links.remove(lk)

            # Splice scale compensation (1.50, 1.50, 1.40) between scale_xyz and Scale
            sc_lks = list(iop.inputs["Scale"].links)
            if sc_lks:
                src_sock = sc_lks[0].from_socket
                for lk in sc_lks:
                    ng.links.remove(lk)
                vm = ng.nodes.new("ShaderNodeVectorMath")
                vm.name = "IUAC_L7_ScaleComp"
                vm.operation = "MULTIPLY"
                vm.inputs[1].default_value = (1.50, 1.50, 1.40)
                vm.location = (iop.location.x - 200, iop.location.y - 260)
                ng.links.new(src_sock, vm.inputs[0])
                ng.links.new(vm.outputs["Vector"], iop.inputs["Scale"])
        else:
            ci = next((nd for nd in ng.nodes if nd.type == "COLLECTION_INFO"), None)
            if ci is not None and ci.inputs[0].default_value is not None:
                inst_col_name = ci.inputs[0].default_value.name

        me.update()
        rep[obj_nm] = {
            "n": n,
            "gn": gn_nm,
            "inst_collection": inst_col_name,
            "aniso_applied_now": aniso_applied,
            "rot_x_deg": [round(float(np.degrees(rx.min())), 2), round(float(np.degrees(rx.max())), 2), round(float(np.degrees(rx.std())), 2)],
            "rot_y_deg": [round(float(np.degrees(ry.min())), 2), round(float(np.degrees(ry.max())), 2), round(float(np.degrees(ry.std())), 2)],
            "rot_z_deg": [round(float(np.degrees(rz.min())), 2), round(float(np.degrees(rz.max())), 2), round(float(np.degrees(rz.std())), 2)],
        }
    return rep


def tilt_foreground_trees_and_palms() -> dict[str, int]:
    counts = {"m4_shade": 0, "tpl_shade_empty": 0, "date_palm_empty": 0, "bismarckia": 0}
    max_rad = math.radians(3.0)
    for o in bpy.data.objects:
        if o.hide_render:
            continue
        key = None
        if o.name.startswith("M4_Veg_shade_a_"):
            key = "m4_shade"
        elif o.name.startswith("Realismo_Bismarckia_") and o.type == "EMPTY":
            key = "bismarckia"
        elif o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection:
            cn = o.instance_collection.name
            if cn == "_Tpl_shade_tree_a":
                key = "tpl_shade_empty"
            elif cn == "_Tpl_Date_Palm_SVBC":
                key = "date_palm_empty"
        if key is None:
            continue
        rng = np.random.default_rng(det_seed(o.name))
        o.rotation_mode = "XYZ"
        o.rotation_euler.x = float(rng.uniform(-max_rad, max_rad))
        o.rotation_euler.y = float(rng.uniform(-max_rad, max_rad))
        counts[key] += 1
    return counts


# ---------------------------------------------------------------------------
# 2D. Foliage material upgrades
# ---------------------------------------------------------------------------
def _find_image_by_prefix(mat: bpy.types.Material, needle: str) -> bpy.types.Image | None:
    if mat.use_nodes and mat.node_tree:
        for nd in mat.node_tree.nodes:
            if nd.type == "TEX_IMAGE" and nd.image and needle.lower() in nd.image.name.lower():
                return nd.image
    for im in bpy.data.images:
        if needle.lower() in im.name.lower() and im.packed_file is not None:
            return im
    return None


def upgrade_mango_material() -> str:
    mat = bpy.data.materials.get("Mat_Mango_Tree_Hojas")
    if mat is None:
        return "MISSING"
    img = _find_image_by_prefix(mat, "MangoTree_leaves_Alpha")
    if img is None:
        return "MISSING_IMAGE"

    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1100, 0)
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.name = "IUAC_L7_MangoTex"; tex.image = img; tex.location = (-900, 120)

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.name = "IUAC_L7_MangoHSV"
    hsv.inputs["Hue"].default_value = 0.490
    hsv.inputs["Saturation"].default_value = 0.72
    hsv.inputs["Value"].default_value = 0.52
    hsv.location = (-580, 220)
    nt.links.new(tex.outputs["Color"], hsv.inputs["Color"])

    geom = nt.nodes.new("ShaderNodeNewGeometry"); geom.location = (-900, -200)
    ns_m = nt.nodes.new("ShaderNodeTexNoise")
    ns_m.inputs["Scale"].default_value = 1.6
    ns_m.inputs["Detail"].default_value = 6.0
    ns_m.inputs["Roughness"].default_value = 0.65
    ns_m.location = (-680, -140)
    nt.links.new(geom.outputs["Position"], ns_m.inputs["Vector"])
    mr_m = nt.nodes.new("ShaderNodeMapRange"); mr_m.clamp = True
    mr_m.inputs["From Min"].default_value = 0.25; mr_m.inputs["From Max"].default_value = 0.75
    mr_m.inputs["To Min"].default_value = 0.72; mr_m.inputs["To Max"].default_value = 1.24
    mr_m.location = (-460, -140)
    nt.links.new(ns_m.outputs["Fac"], mr_m.inputs["Value"])

    c_mot = _new_rgba_mix(nt, "MULTIPLY", 0.50, hsv.outputs["Color"], mr_m.outputs["Result"], (-240, 200), "IUAC_L7_MangoMot")

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.samples = 8; ao.inputs["Distance"].default_value = 1.8; ao.location = (-240, 420)
    c_ao = _new_rgba_mix(nt, "MULTIPLY", 0.35, c_mot, ao.outputs["Color"], (-40, 220), "IUAC_L7_MangoAO")

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (220, 200)
    bsdf.inputs["Roughness"].default_value = 0.62
    set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.24)
    nt.links.new(c_ao, bsdf.inputs["Base Color"])

    # Subtle leaf-surface micro-bump
    ns_b = nt.nodes.new("ShaderNodeTexNoise")
    ns_b.inputs["Scale"].default_value = 18.0; ns_b.inputs["Detail"].default_value = 5.0
    ns_b.location = (-460, -380)
    nt.links.new(geom.outputs["Position"], ns_b.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.18; bp.inputs["Distance"].default_value = 0.004
    bp.location = (-40, -320)
    nt.links.new(ns_b.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])

    # Warm olive sunlit leaf transmission (NOT neon lime!)
    thsv = nt.nodes.new("ShaderNodeHueSaturation")
    thsv.inputs["Hue"].default_value = 0.486; thsv.inputs["Saturation"].default_value = 0.78; thsv.inputs["Value"].default_value = 0.58
    thsv.location = (-40, -60)
    nt.links.new(tex.outputs["Color"], thsv.inputs["Color"])
    transl = nt.nodes.new("ShaderNodeBsdfTranslucent"); transl.location = (220, -100)
    nt.links.new(thsv.outputs["Color"], transl.inputs["Color"])

    mx_lit = nt.nodes.new("ShaderNodeMixShader"); mx_lit.inputs["Fac"].default_value = 0.16; mx_lit.location = (540, 80)
    nt.links.new(bsdf.outputs["BSDF"], mx_lit.inputs[1])
    nt.links.new(transl.outputs["BSDF"], mx_lit.inputs[2])

    # Crisp cutout alpha
    mr_a = nt.nodes.new("ShaderNodeMapRange"); mr_a.clamp = True
    mr_a.inputs["From Min"].default_value = 0.35; mr_a.inputs["From Max"].default_value = 0.65
    mr_a.location = (220, -280)
    nt.links.new(tex.outputs["Alpha"], mr_a.inputs["Value"])
    transp = nt.nodes.new("ShaderNodeBsdfTransparent"); transp.location = (540, -160)
    mx_a = nt.nodes.new("ShaderNodeMixShader"); mx_a.location = (820, 0)
    nt.links.new(mr_a.outputs["Result"], mx_a.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mx_a.inputs[1])
    nt.links.new(mx_lit.outputs["Shader"], mx_a.inputs[2])
    nt.links.new(mx_a.outputs["Shader"], out.inputs["Surface"])
    return "upgraded(hsv=0.490/0.72/0.52,rough=0.62,spec=0.24,ao=1.8,transl=0.16)"


def upgrade_broadleaf_material(mat_name: str) -> str:
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes:
        return "MISSING"
    bc_img = _find_image_by_prefix(mat, "Tree_Leaves_01_BC")
    rh_img = _find_image_by_prefix(mat, "Tree_Leaves_01_RH")
    if bc_img is None or rh_img is None:
        return f"MISSING_IMG(bc={bc_img is not None},rh={rh_img is not None})"

    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1120, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (380, 120)

    tx_bc = nt.nodes.new("ShaderNodeTexImage"); tx_bc.image = bc_img; tx_bc.location = (-980, 260)
    tx_rh = nt.nodes.new("ShaderNodeTexImage"); tx_rh.image = rh_img; tx_rh.location = (-980, -180)
    sep_rh = nt.nodes.new("ShaderNodeSeparateColor"); sep_rh.location = (-700, -180)
    nt.links.new(tx_rh.outputs["Color"], sep_rh.inputs["Color"])

    # Per-instance Object Info -> Random drives species color, gloss & roughness variation
    oi = nt.nodes.new("ShaderNodeObjectInfo"); oi.name = "IUAC_L7_ObjInfo"; oi.location = (-980, 560)

    def _rnd_mr(to_min: float, to_max: float, loc: tuple[float, float], nm: str, src_sock=None):
        mr = nt.nodes.new("ShaderNodeMapRange"); mr.name = nm; mr.clamp = True
        mr.inputs["From Min"].default_value = 0.0; mr.inputs["From Max"].default_value = 1.0
        mr.inputs["To Min"].default_value = to_min; mr.inputs["To Max"].default_value = to_max
        mr.location = loc
        nt.links.new(src_sock if src_sock is not None else oi.outputs["Random"], mr.inputs["Value"])
        return mr.outputs["Result"]

    # Decorrelated hash for roughness/spec
    m_add = nt.nodes.new("ShaderNodeMath"); m_add.operation = "ADD"; m_add.inputs[1].default_value = 0.37; m_add.location = (-780, 420)
    nt.links.new(oi.outputs["Random"], m_add.inputs[0])
    m_frc = nt.nodes.new("ShaderNodeMath"); m_frc.operation = "FRACT"; m_frc.location = (-620, 420)
    nt.links.new(m_add.outputs["Value"], m_frc.inputs[0])

    hue_s = _rnd_mr(0.468, 0.522, (-560, 740), "IUAC_L7_HueR")
    sat_s = _rnd_mr(0.58, 0.88, (-560, 580), "IUAC_L7_SatR")
    val_s = _rnd_mr(0.36, 0.78, (-560, 420), "IUAC_L7_ValR")
    spc_s = _rnd_mr(0.10, 0.34, (-300, 560), "IUAC_L7_SpecR", src_sock=m_frc.outputs["Value"])
    rgh_off = _rnd_mr(0.08, 0.34, (-440, -180), "IUAC_L7_RoughOff", src_sock=m_frc.outputs["Value"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation"); hsv.name = "IUAC_L7_LeafHSV"; hsv.location = (-280, 280)
    nt.links.new(hue_s, hsv.inputs["Hue"])
    nt.links.new(sat_s, hsv.inputs["Saturation"])
    nt.links.new(val_s, hsv.inputs["Value"])
    nt.links.new(tx_bc.outputs["Color"], hsv.inputs["Color"])

    # World-space bough mottling
    geom = nt.nodes.new("ShaderNodeNewGeometry"); geom.location = (-980, -480)
    ns_m = nt.nodes.new("ShaderNodeTexNoise")
    ns_m.inputs["Scale"].default_value = 0.75; ns_m.inputs["Detail"].default_value = 5.0
    ns_m.location = (-720, -480)
    nt.links.new(geom.outputs["Position"], ns_m.inputs["Vector"])
    mr_m = nt.nodes.new("ShaderNodeMapRange"); mr_m.clamp = True
    mr_m.inputs["From Min"].default_value = 0.25; mr_m.inputs["From Max"].default_value = 0.75
    mr_m.inputs["To Min"].default_value = 0.76; mr_m.inputs["To Max"].default_value = 1.22
    mr_m.location = (-480, -480)
    nt.links.new(ns_m.outputs["Fac"], mr_m.inputs["Value"])
    col_out = _new_rgba_mix(nt, "MULTIPLY", 0.45, hsv.outputs["Color"], mr_m.outputs["Result"], (60, 260), "IUAC_L7_BoughMot")
    nt.links.new(col_out, bsdf.inputs["Base Color"])

    # Metallic preserved from RH blue channel * 0 (dielectric leaves)
    m_met = nt.nodes.new("ShaderNodeMath"); m_met.operation = "MULTIPLY"; m_met.inputs[1].default_value = 0.0; m_met.location = (-220, -340)
    nt.links.new(sep_rh.outputs["Blue"], m_met.inputs[0])
    nt.links.new(m_met.outputs["Value"], bsdf.inputs["Metallic"])

    # Roughness = base green + per-instance offset, clamped [0.48, 0.92]
    r_add = nt.nodes.new("ShaderNodeMath"); r_add.operation = "ADD"; r_add.location = (-220, -140)
    nt.links.new(sep_rh.outputs["Green"], r_add.inputs[0])
    nt.links.new(rgh_off, r_add.inputs[1])
    mr_rcl = nt.nodes.new("ShaderNodeMapRange"); mr_rcl.clamp = True
    mr_rcl.inputs["From Min"].default_value = 0.48; mr_rcl.inputs["From Max"].default_value = 0.92
    mr_rcl.inputs["To Min"].default_value = 0.48; mr_rcl.inputs["To Max"].default_value = 0.92
    mr_rcl.location = (40, -140)
    nt.links.new(r_add.outputs["Value"], mr_rcl.inputs["Value"])
    nt.links.new(mr_rcl.outputs["Result"], bsdf.inputs["Roughness"])

    sp_sock = get_bsdf_socket(bsdf, ("Specular IOR Level", "Specular"))
    if sp_sock is not None:
        nt.links.new(spc_s, sp_sock)
    bsdf.inputs["Alpha"].default_value = 1.0  # Alpha cutout handled cleanly by mx_a below

    # Warm olive translucency (Fac=0.14)
    thsv = nt.nodes.new("ShaderNodeHueSaturation")
    thsv.inputs["Hue"].default_value = 0.488; thsv.inputs["Saturation"].default_value = 0.76; thsv.inputs["Value"].default_value = 0.62
    thsv.location = (60, -20)
    nt.links.new(hsv.outputs["Color"], thsv.inputs["Color"])
    transl = nt.nodes.new("ShaderNodeBsdfTranslucent"); transl.location = (380, -260)
    nt.links.new(thsv.outputs["Color"], transl.inputs["Color"])

    # Alpha-safe translucency mix: keep transparent cutout clean on alpha=0!
    mx_lit = nt.nodes.new("ShaderNodeMixShader"); mx_lit.inputs["Fac"].default_value = 0.14; mx_lit.location = (680, 40)
    nt.links.new(bsdf.outputs["BSDF"], mx_lit.inputs[1])
    nt.links.new(transl.outputs["BSDF"], mx_lit.inputs[2])
    transp = nt.nodes.new("ShaderNodeBsdfTransparent"); transp.location = (680, -180)
    mx_a = nt.nodes.new("ShaderNodeMixShader"); mx_a.location = (900, 0)
    nt.links.new(tx_bc.outputs["Alpha"], mx_a.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mx_a.inputs[1])
    nt.links.new(mx_lit.outputs["Shader"], mx_a.inputs[2])
    nt.links.new(mx_a.outputs["Shader"], out.inputs["Surface"])

    return "upgraded(per_inst_HSV/Rough/Spec+bough_mot+transl=0.14+alpha_safe)"


def upgrade_far_canopy_material(
    mat_name: str,
    use_canopy_tint: bool,
    stops: list[tuple[float, tuple[float, float, float, float]]],
) -> str:
    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        return "MISSING"
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1280, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (660, 80)

    oi = nt.nodes.new("ShaderNodeObjectInfo"); oi.location = (-1220, 320)
    # Decorrelated secondary hash per instance for roughness & specular reflection diversity
    m_add = nt.nodes.new("ShaderNodeMath"); m_add.operation = "ADD"; m_add.inputs[1].default_value = 0.37; m_add.location = (-980, 480)
    nt.links.new(oi.outputs["Random"], m_add.inputs[0])
    m_frc = nt.nodes.new("ShaderNodeMath"); m_frc.operation = "FRACT"; m_frc.location = (-800, 480)
    nt.links.new(m_add.outputs["Value"], m_frc.inputs[0])

    ramp = nt.nodes.new("ShaderNodeValToRGB"); ramp.location = (-920, 220)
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
    col_cur = ramp.outputs["Color"]

    if use_canopy_tint:
        attr = nt.nodes.new("ShaderNodeAttribute")
        attr.attribute_type = "INSTANCER"
        attr.attribute_name = "canopy_tint"
        attr.location = (-920, -20)
        col_cur = _new_rgba_mix(nt, "MIX", 0.30, col_cur, attr.outputs["Color"], (-600, 180), "IUAC_L7_TintMix")

    # Per-instance value spread (0.56..1.32) so neighboring rotated trees differ strongly
    mr_val = nt.nodes.new("ShaderNodeMapRange"); mr_val.clamp = True
    mr_val.inputs["From Min"].default_value = 0.0; mr_val.inputs["From Max"].default_value = 1.0
    mr_val.inputs["To Min"].default_value = 0.56; mr_val.inputs["To Max"].default_value = 1.32
    mr_val.location = (-600, 380)
    nt.links.new(oi.outputs["Random"], mr_val.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.85, col_cur, mr_val.outputs["Result"], (-380, 200), "IUAC_L7_InstVal")

    # Top-to-bottom canopy self-shadowing (darker interior/lower boughs, bright sunlit tips)
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-1220, -240)
    sep_z = nt.nodes.new("ShaderNodeSeparateXYZ"); sep_z.location = (-960, -200)
    nt.links.new(tc.outputs["Object"], sep_z.inputs["Vector"])
    mr_z = nt.nodes.new("ShaderNodeMapRange"); mr_z.clamp = True
    mr_z.inputs["From Min"].default_value = 1.5; mr_z.inputs["From Max"].default_value = 10.5
    mr_z.inputs["To Min"].default_value = 0.55; mr_z.inputs["To Max"].default_value = 1.20
    mr_z.location = (-720, -200)
    nt.links.new(sep_z.outputs["Z"], mr_z.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.65, col_cur, mr_z.outputs["Result"], (-160, 200), "IUAC_L7_GradZ")

    # Coarse bough mottling
    ns_c = nt.nodes.new("ShaderNodeTexNoise")
    ns_c.inputs["Scale"].default_value = 0.90; ns_c.inputs["Detail"].default_value = 6.0; ns_c.inputs["Roughness"].default_value = 0.68
    ns_c.location = (-920, -440)
    nt.links.new(tc.outputs["Object"], ns_c.inputs["Vector"])
    mr_c = nt.nodes.new("ShaderNodeMapRange"); mr_c.clamp = True
    mr_c.inputs["From Min"].default_value = 0.25; mr_c.inputs["From Max"].default_value = 0.75
    mr_c.inputs["To Min"].default_value = 0.72; mr_c.inputs["To Max"].default_value = 1.28
    mr_c.location = (-680, -440)
    nt.links.new(ns_c.outputs["Fac"], mr_c.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.55, col_cur, mr_c.outputs["Result"], (60, 200), "IUAC_L7_BoughMot")

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.samples = 8; ao.inputs["Distance"].default_value = 4.0; ao.location = (60, 420)
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.48, col_cur, ao.outputs["Color"], (320, 200), "IUAC_L7_AO")
    nt.links.new(col_cur, bsdf.inputs["Base Color"])

    # Per-instance roughness (0.54..0.95) & specular (0.08..0.38)
    mr_r = nt.nodes.new("ShaderNodeMapRange"); mr_r.clamp = True
    mr_r.inputs["From Min"].default_value = 0.0; mr_r.inputs["From Max"].default_value = 1.0
    mr_r.inputs["To Min"].default_value = 0.54; mr_r.inputs["To Max"].default_value = 0.95
    mr_r.location = (320, -40)
    nt.links.new(m_frc.outputs["Value"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    mr_s = nt.nodes.new("ShaderNodeMapRange"); mr_s.clamp = True
    mr_s.inputs["From Min"].default_value = 0.0; mr_s.inputs["From Max"].default_value = 1.0
    mr_s.inputs["To Min"].default_value = 0.08; mr_s.inputs["To Max"].default_value = 0.38
    mr_s.location = (320, 420)
    nt.links.new(m_frc.outputs["Value"], mr_s.inputs["Value"])
    sp_sock = get_bsdf_socket(bsdf, ("Specular IOR Level", "Specular"))
    if sp_sock is not None:
        nt.links.new(mr_s.outputs["Result"], sp_sock)

    # Crisp leaf-tuft Voronoi + Noise bump
    vor_t = nt.nodes.new("ShaderNodeTexVoronoi"); vor_t.feature = "F1"; vor_t.inputs["Scale"].default_value = 3.8; vor_t.location = (-920, -720)
    nt.links.new(tc.outputs["Object"], vor_t.inputs["Vector"])
    ns_t = nt.nodes.new("ShaderNodeTexNoise"); ns_t.inputs["Scale"].default_value = 5.5; ns_t.inputs["Detail"].default_value = 8.0; ns_t.inputs["Roughness"].default_value = 0.72; ns_t.location = (-920, -940)
    nt.links.new(tc.outputs["Object"], ns_t.inputs["Vector"])
    b_mix = _new_val_mix(nt, 0.50, vor_t.outputs["Distance"], ns_t.outputs["Fac"], (-560, -800), "IUAC_L7_TuftMix")
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.72; bp.inputs["Distance"].default_value = 0.16; bp.location = (320, -340)
    nt.links.new(b_mix, bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])

    # Subtle warm backlit translucency (Fac=0.14)
    thsv = nt.nodes.new("ShaderNodeHueSaturation")
    thsv.inputs["Hue"].default_value = 0.490; thsv.inputs["Saturation"].default_value = 0.85; thsv.inputs["Value"].default_value = 1.05
    thsv.location = (380, -180)
    nt.links.new(col_cur, thsv.inputs["Color"])
    transl = nt.nodes.new("ShaderNodeBsdfTranslucent"); transl.location = (660, -240)
    nt.links.new(thsv.outputs["Color"], transl.inputs["Color"])
    mx_lit = nt.nodes.new("ShaderNodeMixShader"); mx_lit.inputs["Fac"].default_value = 0.14; mx_lit.location = (980, 0)
    nt.links.new(bsdf.outputs["BSDF"], mx_lit.inputs[1])
    nt.links.new(transl.outputs["BSDF"], mx_lit.inputs[2])
    nt.links.new(mx_lit.outputs["Shader"], out.inputs["Surface"])

    return f"upgraded(tint={use_canopy_tint},val=0.56..1.32,rough=0.54..0.95,spec=0.08..0.38,gradZ,ao=4.0,tuft_bump=0.72,transl=0.14)"


def polish_date_palm_fronds() -> str:
    mat = bpy.data.materials.get("Mat_DatePalm_SVBC_Fronds")
    if mat is None or not mat.use_nodes:
        return "MISSING"
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return "NO_BSDF"

    # Unwrap any prior L7 HSV splice on Base Color cleanly for idempotency
    old_hsv = nt.nodes.get("IUAC_L7_PalmHSV")
    if old_hsv is not None and old_hsv.inputs["Color"].is_linked:
        src = old_hsv.inputs["Color"].links[0].from_socket
        for lk in list(old_hsv.outputs["Color"].links):
            nt.links.new(src, lk.to_socket)
    for nd in list(nt.nodes):
        if nd.name.startswith("IUAC_L7_"):
            nt.nodes.remove(nd)

    oi = nt.nodes.new("ShaderNodeObjectInfo"); oi.name = "IUAC_L7_PalmOI"; oi.location = (bsdf.location.x - 620, bsdf.location.y + 320)
    mr_v = nt.nodes.new("ShaderNodeMapRange"); mr_v.name = "IUAC_L7_PalmVal"; mr_v.clamp = True
    mr_v.inputs["From Min"].default_value = 0.0; mr_v.inputs["From Max"].default_value = 1.0
    mr_v.inputs["To Min"].default_value = 0.72; mr_v.inputs["To Max"].default_value = 1.15
    mr_v.location = (bsdf.location.x - 420, bsdf.location.y + 380)
    nt.links.new(oi.outputs["Random"], mr_v.inputs["Value"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation"); hsv.name = "IUAC_L7_PalmHSV"; hsv.location = (bsdf.location.x - 200, bsdf.location.y + 260)
    hsv.inputs["Hue"].default_value = 0.50; hsv.inputs["Saturation"].default_value = 0.94
    nt.links.new(mr_v.outputs["Result"], hsv.inputs["Value"])
    if bsdf.inputs["Base Color"].is_linked:
        nt.links.new(bsdf.inputs["Base Color"].links[0].from_socket, hsv.inputs["Color"])
    else:
        hsv.inputs["Color"].default_value = tuple(bsdf.inputs["Base Color"].default_value)
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange"); mr_r.name = "IUAC_L7_PalmRough"; mr_r.clamp = True
    mr_r.inputs["From Min"].default_value = 0.0; mr_r.inputs["From Max"].default_value = 1.0
    mr_r.inputs["To Min"].default_value = 0.52; mr_r.inputs["To Max"].default_value = 0.78
    mr_r.location = (bsdf.location.x - 220, bsdf.location.y + 40)
    nt.links.new(oi.outputs["Random"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    return "polished(val=0.72..1.15,rough=0.52..0.78)"


def main() -> int:
    args = parse_args()
    blend_path = Path(bpy.data.filepath)
    if not blend_path.is_file():
        raise RuntimeError(f"Expected open .blend file, got {bpy.data.filepath!r}")
    norm = str(blend_path).replace("\\", "/")
    if "09_MAESTRO_REALISMO.blend" in norm or "11_MAESTRO_STORYBOARD" in norm:
        raise RuntimeError(f"Protected file, aborting: {blend_path}")

    locked_before = {nm: snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    imgs_before = len(bpy.data.images)

    # 2B. Shared bark & 8 asymmetric faceted multi-cluster far archetypes
    bark_mat = ensure_bark_material()
    archetypes_rep = {
        obj_nm: rebuild_far_archetype(col_nm, obj_nm, style, w, h, nc, seed, bark_mat)
        for col_nm, obj_nm, style, w, h, nc, seed in FAR_ARCHETYPES
    }

    # 2A + 2C. Forest point clouds (rot_xyz + aniso XY + BosqueOeste_Cercano -> _Tpl_shade_tree_a)
    clouds_rep = upgrade_forest_clouds()
    fg_tilts_rep = tilt_foreground_trees_and_palms()

    # 2D. Foliage materials
    mats_rep = {
        "Mat_Mango_Tree_Hojas": upgrade_mango_material(),
        "M Broadleaf Dense Tree Leaf": upgrade_broadleaf_material("M Broadleaf Dense Tree Leaf"),
        "M Broadleaf Dense Tree Leaf.001": upgrade_broadleaf_material("M Broadleaf Dense Tree Leaf.001"),
        "Mat_DatePalm_SVBC_Fronds": polish_date_palm_fronds(),
    }
    for m_nm, use_tint, stops in FAR_CANOPY_PALETTES:
        mats_rep[m_nm] = upgrade_far_canopy_material(m_nm, use_tint, stops)

    locked_after = {nm: snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = {
        nm: {"before": locked_before[nm], "after": locked_after[nm]}
        for nm in LOCKED_MATERIALS
        if locked_before[nm] != locked_after[nm]
    }
    if locked_diffs:
        raise RuntimeError(f"Locked materials mutated: {json.dumps(locked_diffs)}")

    unpacked = [im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None]
    imgs_added = len(bpy.data.images) - imgs_before

    report: dict[str, Any] = {
        "blend": str(blend_path),
        "blender_version": bpy.app.version_string,
        "dry_run": args.dry_run,
        "images_added": imgs_added,
        "rss_mb": get_rss_mb(),
        "archetypes": archetypes_rep,
        "forest_clouds": clouds_rep,
        "foreground_tilts": fg_tilts_rep,
        "materials": mats_rep,
        "locked_materials_diffs": locked_diffs,
        "unpacked_file_images": unpacked,
    }

    if not args.dry_run:
        if unpacked:
            raise RuntimeError(f"Refusing to save with unpacked FILE images: {unpacked}")
        if imgs_added != 0:
            raise RuntimeError(f"Expected 0 new images, got {imgs_added}")
        tmp_path = blend_path.with_name(blend_path.stem + ".tmp.blend")
        bpy.ops.wm.save_as_mainfile(filepath=str(tmp_path), compress=True)
        sz = tmp_path.stat().st_size
        if sz < 100_000_000:
            raise RuntimeError(f"Saved tmp blend unexpectedly small: {sz}")
        os.replace(tmp_path, blend_path)
        report["saved_bytes"] = blend_path.stat().st_size

    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("L7_REPORT=" + json.dumps(report, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
