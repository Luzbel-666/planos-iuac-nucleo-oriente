#!/usr/bin/env python3
"""
scripts/realismo/mejorar_anexo_svbc_c2_lote3_l8.py

Lote 3 de correcciones visuales sobre `C2_v7_2_aerea_golden_2k.png`
(coleccion `Realismo_Edif_Anexo_SVBC`, 100% local en Blender 3.6.23 LTS,
0 imagenes nuevas, +0.00 MB en interiores):
  1. Oculta de forma no destructiva los 7 objetos obsoletos/obstructores:
     - `SVBC_Anexo_Generador_Este` (obstruia la entrada del porton Este)
     - `SVBC_Anexo_Porton_Este` (placeholder plano de 8 vertices)
     - `SVBC_Anexo_Bloque_Remate_Top`
     - `SVBC_Anexo_Bloque_Techo_Metal`
     - `SVBC_Anexo_Bloque_Alero_Norte`
     - `SVBC_Anexo_Bloque_Caseta_Blanca`
     - `SVBC_Anexo_Bloque_Caseta_Borde`
  2. Construye 3 mallas hero `SVBC_Anexo_Hero_*` dentro de `Realismo_Edif_Anexo_SVBC`
     reutilizando exclusivamente imagenes Poly Haven 2K ya empaquetadas:
     - `SVBC_Anexo_Hero_Porton_Este`: porton vehicular industrial doble hoja
       con zocalo ciego corrugado, celosia de barrotes, bisagras, pasador,
       cerradura y tiradores detallados en ambas caras (`-lx` y `+lx`).
     - `SVBC_Anexo_Hero_Techo_Bloque`: parapeto perimetral crema con flashing
       oscuro, cubierta metalica standing-seam (24 nervios 3D reales), canaleta
       y bajantes, sector SO blanco elastomerico integrado, escotilla, 2
       extractores y ducto hacia la base de la chimenea.
     - `SVBC_Anexo_Hero_Chimenea_Ind`: chimenea industrial en `(-18.15, +0.85)`
       con pedestal anclado, tolva, fuste conico con gradiente de hollin,
       4 bridas, 3 puntales tripode, escalera con jaula y plataforma circular,
       supresor de chispas/capuchon y luz aeronautica roja.

Uso:
  python scripts/realismo/mejorar_anexo_svbc_c2_lote3_l8.py \\
    --input escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \\
    --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \\
    --report-json "04_Trabajo en equipo/00_Integracion_Final/reporte_c2_lote3_l8.json"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin  # noqa: E402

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

FACADE_COLLECTIONS = (
    "01_Ext_Ala_Derecha_IUAC",
    "Fachada_Este_34v_Modificada",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
)

HIDE_OBJECTS = (
    "SVBC_Anexo_Generador_Este",
    "SVBC_Anexo_Porton_Este",
    "SVBC_Anexo_Bloque_Remate_Top",
    "SVBC_Anexo_Bloque_Techo_Metal",
    "SVBC_Anexo_Bloque_Alero_Norte",
    "SVBC_Anexo_Bloque_Caseta_Blanca",
    "SVBC_Anexo_Bloque_Caseta_Borde",
)

TARGET_COL_NAME = "Realismo_Edif_Anexo_SVBC"
HERO_PREFIX = "SVBC_Anexo_Hero_"

# Constantes del sistema local del recinto (aplicar_ajustes_aerea_4zonas.py)
COMP_CX = 34.4
COMP_CY = 47.8
COMP_ROT_DEG = 10.4
Z_GROUND = -0.092
COMP_SX = 50.0
COMP_SY = 29.0
WALL_T = 0.38


def _snapshot_mat_sig(mat: Any) -> str:
    if mat is None or not mat.use_nodes or not mat.node_tree:
        return "MISSING"
    nt = mat.node_tree
    nodes = sorted(
        (n.name, n.bl_idname, getattr(getattr(n, "image", None), "name", None))
        for n in nt.nodes
    )
    links = sorted(
        (lk.from_node.name, lk.from_socket.name, lk.to_node.name, lk.to_socket.name)
        for lk in nt.links
    )
    return json.dumps({"nodes": nodes, "links": links}, sort_keys=True)


def _mat_matrix_flat(obj: Any) -> list[float] | None:
    if obj is None:
        return None
    return [float(v) for row in obj.matrix_world for v in row]


def _facade_fingerprint(bpy_mod: Any) -> str:
    h = hashlib.md5()
    seen: set[str] = set()
    for col_name in FACADE_COLLECTIONS:
        col = bpy_mod.data.collections.get(col_name)
        if col is None:
            continue
        for o in sorted(col.all_objects, key=lambda obj: obj.name):
            if o.name in seen:
                continue
            seen.add(o.name)
            row: dict[str, Any] = {
                "name": o.name,
                "hide_render": bool(o.hide_render),
                "mw": [round(float(v), 5) for r in o.matrix_world for v in r],
            }
            if o.type == "MESH" and o.data is not None:
                row["n_verts"] = len(o.data.vertices)
                row["n_polys"] = len(o.data.polygons)
                row["mats"] = [m.name if m else None for m in o.data.materials]
            h.update(json.dumps(row, sort_keys=True).encode("utf-8"))
    return h.hexdigest()


def _find_image(bpy_mod: Any, exact_candidates: tuple[str, ...], substrings: tuple[str, ...]) -> Any:
    for nm in exact_candidates:
        im = bpy_mod.data.images.get(nm)
        if im is not None:
            return im
    for sub in substrings:
        sub_l = sub.lower()
        for im in sorted(bpy_mod.data.images, key=lambda x: x.name):
            if sub_l in im.name.lower():
                return im
    return None


def _get_or_reset_mat(bpy_mod: Any, name: str) -> Any:
    mat = bpy_mod.data.materials.get(name)
    if mat is None:
        mat = bpy_mod.data.materials.new(name=name)
    mat.use_nodes = True
    mat.node_tree.nodes.clear()
    return mat


def _set_bsdf_input(bsdf: Any, candidates: tuple[str, ...], value: Any) -> None:
    for nm in candidates:
        sock = bsdf.inputs.get(nm)
        if sock is not None:
            sock.default_value = value
            return


def _new_mix_rgba(
    nt: Any,
    blend_type: str,
    fac: float,
    col_a: tuple[float, float, float, float] | None = None,
    col_b: tuple[float, float, float, float] | None = None,
    loc: tuple[int, int] = (0, 0),
) -> tuple[Any, Any, Any, Any, Any]:
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = blend_type
    mx.clamp_factor = True
    mx.clamp_result = True
    mx.location = loc
    s_fac = mx.inputs[0]
    s_a = mx.inputs[6]
    s_b = mx.inputs[7]
    s_out = mx.outputs[2]
    s_fac.default_value = fac
    if col_a is not None:
        s_a.default_value = col_a
    if col_b is not None:
        s_b.default_value = col_b
    return mx, s_fac, s_a, s_b, s_out


def _build_pbr_mat(
    bpy_mod: Any,
    mat_name: str,
    *,
    diff_img: Any,
    ao_img: Any = None,
    rough_img: Any = None,
    nor_img: Any = None,
    sat: float = 1.0,
    val: float = 1.0,
    tint_col: tuple[float, float, float, float] | None = None,
    tint_fac: float = 0.0,
    tint_blend: str = "MULTIPLY",
    rough_min: float = 0.45,
    rough_max: float = 0.80,
    metallic: float = 0.0,
    specular: float = 0.45,
    nor_strength: float = 0.55,
    bevel_radius: float = 0.0,
    noise_weather_scale: float = 0.0,
    noise_weather_amt: float = 0.0,
    brick_joints_scale: float = 0.0,
    soot_top_gradient: bool = False,
) -> Any:
    mat = _get_or_reset_mat(bpy_mod, mat_name)
    nt = mat.node_tree
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1020, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (680, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    _set_bsdf_input(bsdf, ("Metallic",), metallic)
    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), specular)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1040, 0)
    t_diff = nt.nodes.new("ShaderNodeTexImage")
    t_diff.location = (-680, 260)
    t_diff.image = diff_img
    nt.links.new(tc.outputs["UV"], t_diff.inputs["Vector"])
    col_sock = t_diff.outputs["Color"]

    if sat != 1.0 or val != 1.0:
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.location = (-400, 260)
        hsv.inputs["Saturation"].default_value = sat
        hsv.inputs["Value"].default_value = val
        nt.links.new(col_sock, hsv.inputs["Color"])
        col_sock = hsv.outputs["Color"]

    if tint_col is not None and tint_fac > 0.0:
        _, _, s_a, _, s_out = _new_mix_rgba(nt, tint_blend, tint_fac, col_b=tint_col, loc=(-180, 260))
        nt.links.new(col_sock, s_a)
        col_sock = s_out

    if ao_img is not None:
        t_ao = nt.nodes.new("ShaderNodeTexImage")
        t_ao.location = (-680, 0)
        t_ao.image = ao_img
        nt.links.new(tc.outputs["UV"], t_ao.inputs["Vector"])
        _, _, s_a, s_b, s_out = _new_mix_rgba(nt, "MULTIPLY", 0.50, loc=(40, 220))
        nt.links.new(col_sock, s_a)
        nt.links.new(t_ao.outputs["Color"], s_b)
        col_sock = s_out

    if noise_weather_scale > 0.0 and noise_weather_amt > 0.0:
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.location = (-680, 520)
        ns.inputs["Scale"].default_value = noise_weather_scale
        ns.inputs["Detail"].default_value = 5.0
        ns.inputs["Roughness"].default_value = 0.62
        nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
        mr_w = nt.nodes.new("ShaderNodeMapRange")
        mr_w.location = (-420, 520)
        mr_w.inputs["From Min"].default_value = 0.30
        mr_w.inputs["From Max"].default_value = 0.72
        mr_w.inputs["To Min"].default_value = 1.0 - noise_weather_amt
        mr_w.inputs["To Max"].default_value = 1.0
        nt.links.new(ns.outputs["Fac"], mr_w.inputs["Value"])
        _, _, s_a, s_b, s_out = _new_mix_rgba(nt, "MULTIPLY", 0.75, loc=(220, 260))
        nt.links.new(col_sock, s_a)
        nt.links.new(mr_w.outputs["Result"], s_b)
        col_sock = s_out

    joint_bump_sock = None
    if brick_joints_scale > 0.0:
        brk = nt.nodes.new("ShaderNodeTexBrick")
        brk.location = (-680, -540)
        brk.offset = 0.0
        brk.inputs["Scale"].default_value = brick_joints_scale
        brk.inputs["Brick Width"].default_value = 1.0
        brk.inputs["Row Height"].default_value = 1.0
        brk.inputs["Mortar Size"].default_value = 0.010
        brk.inputs["Mortar Smooth"].default_value = 0.45
        brk.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
        brk.inputs["Color2"].default_value = (0.95, 0.95, 0.94, 1.0)
        brk.inputs["Mortar"].default_value = (0.58, 0.57, 0.55, 1.0)
        nt.links.new(tc.outputs["Object"], brk.inputs["Vector"])
        _, _, s_a, s_b, s_out = _new_mix_rgba(nt, "MULTIPLY", 0.60, loc=(370, 260))
        nt.links.new(col_sock, s_a)
        nt.links.new(brk.outputs["Color"], s_b)
        col_sock = s_out
        joint_bump_sock = brk.outputs["Fac"]

    if soot_top_gradient:
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep.location = (-680, 760)
        nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
        mr_s = nt.nodes.new("ShaderNodeMapRange")
        mr_s.location = (-420, 760)
        mr_s.clamp = True
        mr_s.inputs["From Min"].default_value = 0.78
        mr_s.inputs["From Max"].default_value = 0.98
        mr_s.inputs["To Min"].default_value = 0.0
        mr_s.inputs["To Max"].default_value = 0.82
        nt.links.new(sep.outputs["Z"], mr_s.inputs["Value"])
        _, s_fac, s_a, _, s_out = _new_mix_rgba(
            nt, "MIX", 0.0, col_b=(0.14, 0.13, 0.12, 1.0), loc=(480, 280)
        )
        nt.links.new(mr_s.outputs["Result"], s_fac)
        nt.links.new(col_sock, s_a)
        col_sock = s_out

    nt.links.new(col_sock, bsdf.inputs["Base Color"])

    if rough_img is not None:
        t_rgh = nt.nodes.new("ShaderNodeTexImage")
        t_rgh.location = (-680, -240)
        t_rgh.image = rough_img
        nt.links.new(tc.outputs["UV"], t_rgh.inputs["Vector"])
        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.location = (80, -140)
        mr_r.inputs["From Min"].default_value = 0.0
        mr_r.inputs["From Max"].default_value = 1.0
        mr_r.inputs["To Min"].default_value = rough_min
        mr_r.inputs["To Max"].default_value = rough_max
        nt.links.new(t_rgh.outputs["Color"], mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.5 * (rough_min + rough_max)

    nor_sock = None
    if nor_img is not None:
        t_nor = nt.nodes.new("ShaderNodeTexImage")
        t_nor.location = (-680, -420)
        t_nor.image = nor_img
        nt.links.new(tc.outputs["UV"], t_nor.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (80, -420)
        nm.inputs["Strength"].default_value = nor_strength
        nt.links.new(t_nor.outputs["Color"], nm.inputs["Color"])
        nor_sock = nm.outputs["Normal"]

    if joint_bump_sock is not None:
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.location = (280, -420)
        bmp.invert = True
        bmp.inputs["Strength"].default_value = 0.22
        bmp.inputs["Distance"].default_value = 0.008
        nt.links.new(joint_bump_sock, bmp.inputs["Height"])
        if nor_sock is not None:
            nt.links.new(nor_sock, bmp.inputs["Normal"])
        nor_sock = bmp.outputs["Normal"]

    if bevel_radius > 0.0:
        bvl = nt.nodes.new("ShaderNodeBevel")
        bvl.location = (460, -420)
        bvl.samples = 4
        bvl.inputs["Radius"].default_value = bevel_radius
        if nor_sock is not None:
            nt.links.new(nor_sock, bvl.inputs["Normal"])
        nor_sock = bvl.outputs["Normal"]

    if nor_sock is not None:
        nt.links.new(nor_sock, bsdf.inputs["Normal"])

    return mat


def _build_beacon_mat(bpy_mod: Any, name: str) -> Any:
    mat = _get_or_reset_mat(bpy_mod, name)
    nt = mat.node_tree
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    bsdf.inputs["Base Color"].default_value = (0.72, 0.04, 0.03, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.16
    _set_bsdf_input(bsdf, ("Emission Color", "Emission"), (0.95, 0.08, 0.04, 1.0))
    _set_bsdf_input(bsdf, ("Emission Strength",), 2.5)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _build_simple_mat(
    bpy_mod: Any, name: str, color: tuple[float, float, float, float], roughness: float, metallic: float = 0.0
) -> Any:
    mat = _get_or_reset_mat(bpy_mod, name)
    nt = mat.node_tree
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (400, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    _set_bsdf_input(bsdf, ("Metallic",), metallic)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _bm_box(
    bm: Any,
    bmesh_mod: Any,
    mu: Any,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat_idx: int = 0,
    top_mat_idx: int | None = None,
    bevel_width: float = 0.0,
) -> list[Any]:
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    sx, sy, sz = abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)
    m = mu.Matrix.Translation((cx, cy, cz)) @ mu.Matrix.Diagonal((sx, sy, sz, 1.0))
    ret = bmesh_mod.ops.create_cube(bm, size=1.0, matrix=m)
    verts = ret["verts"]
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = top_mat_idx if (top_mat_idx is not None and f.normal.z > 0.7) else mat_idx
    if bevel_width > 0.0:
        edges = list({e for v in verts for e in v.link_edges})
        bv = bmesh_mod.ops.bevel(
            bm, geom=edges, offset=bevel_width, segments=1,
            affect="EDGES", clamp_overlap=True,
        )
        faces = [f for f in set(faces) | set(bv.get("faces", [])) if f.is_valid]
        for f in faces:
            f.material_index = top_mat_idx if (top_mat_idx is not None and f.normal.z > 0.7) else mat_idx
    return faces


def _bm_box_rotated_x(
    bm: Any,
    bmesh_mod: Any,
    mu: Any,
    cx: float,
    cy: float,
    cz: float,
    sx: float,
    sy: float,
    sz: float,
    rot_x_rad: float,
    mat_idx: int = 0,
) -> None:
    m = (
        mu.Matrix.Translation((cx, cy, cz))
        @ mu.Euler((rot_x_rad, 0.0, 0.0), "XYZ").to_matrix().to_4x4()
        @ mu.Matrix.Diagonal((sx, sy, sz, 1.0))
    )
    ret = bmesh_mod.ops.create_cube(bm, size=1.0, matrix=m)
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx


def _bm_cone_z(
    bm: Any,
    bmesh_mod: Any,
    mu: Any,
    cx: float,
    cy: float,
    z0: float,
    z1: float,
    r1: float,
    r2: float,
    segs: int = 24,
    mat_idx: int = 0,
) -> None:
    h = z1 - z0
    m = mu.Matrix.Translation((cx, cy, z0 + 0.5 * h))
    ret = bmesh_mod.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r1, radius2=r2, depth=h, matrix=m,
    )
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx


def _bm_cyl_axis(
    bm: Any,
    bmesh_mod: Any,
    mu: Any,
    p0: Any,
    p1: Any,
    radius: float,
    segs: int = 12,
    mat_idx: int = 0,
) -> None:
    vec = p1 - p0
    length = vec.length
    if length < 1e-6:
        return
    mid = 0.5 * (p0 + p1)
    q = mu.Vector((0.0, 0.0, 1.0)).rotation_difference(vec.normalized())
    m = mu.Matrix.Translation(mid) @ q.to_matrix().to_4x4()
    ret = bmesh_mod.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius, radius2=radius, depth=length, matrix=m,
    )
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx


def _box_project_uv(bm: Any, tile_size: float = 2.0) -> None:
    uv_layer = bm.loops.layers.uv.verify()
    inv_t = 1.0 / max(tile_size, 1e-3)
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            co = lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (co.x * inv_t, co.y * inv_t)
            elif ax >= ay:
                lp[uv_layer].uv = (co.y * inv_t, co.z * inv_t)
            else:
                lp[uv_layer].uv = (co.x * inv_t, co.z * inv_t)


def _finalize_obj(
    bpy_mod: Any, bmesh_mod: Any, name: str, bm: Any, mats: list[Any], col: Any, mat_comp: Any, tile_size: float = 2.0
) -> tuple[Any, int]:
    bmesh_mod.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _box_project_uv(bm, tile_size=tile_size)

    me = bpy_mod.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    obj = bpy_mod.data.objects.new(name, me)
    obj.matrix_world = mat_comp.copy()
    col.objects.link(obj)

    bad_top = 0
    zs = [v.co.z for v in me.vertices]
    if zs:
        zmax = max(zs)
        mw_rot = obj.matrix_world.to_3x3()
        for p in me.polygons:
            wnz = (mw_rot @ p.normal).normalized().z
            if wnz < -0.5 and (p.center.z >= zmax - 0.002):
                bad_top += 1
    return obj, bad_top


def _roof_z(ly: float) -> float:
    """Cota superior de la cubierta metalica standing-seam (pendiente N->S)."""
    t = (ly - (-9.00)) / (8.20 - (-9.00))
    return 5.98 + t * (6.32 - 5.98)


def _run_in_blender(args: argparse.Namespace) -> int:
    import bmesh
    import bpy
    import mathutils

    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None, "Falta INT_FINAL_Edificio_IUAC_Root"
    pistas = bpy.data.objects.get("SVBC_Pistas_15_33_y_02_20")
    assert pistas is not None, "Falta SVBC_Pistas_15_33_y_02_20"
    target_col = bpy.data.collections.get(TARGET_COL_NAME)
    assert target_col is not None, f"Falta coleccion {TARGET_COL_NAME}"

    # Snapshots de integridad
    locked_before = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    mw_iuac_before = _mat_matrix_flat(root)
    mw_pistas_before = _mat_matrix_flat(pistas)
    facade_before = _facade_fingerprint(bpy)
    img_count_before = len(bpy.data.images)

    # 1. Ocultar no destructivamente los 7 objetos obsoletos/obstructores
    hidden_objs: list[str] = []
    for nm in HIDE_OBJECTS:
        o = bpy.data.objects.get(nm)
        assert o is not None, f"Falta objeto esperado en {TARGET_COL_NAME}: {nm}"
        o.hide_render = True
        o.hide_viewport = True
        hidden_objs.append(nm)

    # 2. Idempotencia: limpiar SVBC_Anexo_Hero_* previos y sus mallas huerfanas
    removed_prev = 0
    for o in list(bpy.data.objects):
        if o.name.startswith(HERO_PREFIX):
            me = o.data if o.type == "MESH" else None
            bpy.data.objects.remove(o, do_unlink=True)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me, do_unlink=True)
            removed_prev += 1

    # 3. Buscar imagenes Poly Haven 2K ya empaquetadas (+0.00 MB)
    img_w_diff = _find_image(bpy, ("concrete_wall_008_diffuse_2k.jpg", "concrete_wall_008_diff_2k.jpg"), ("concrete_wall_008_diff",))
    img_w_ao = _find_image(bpy, ("concrete_wall_008_ao_2k.jpg",), ("concrete_wall_008_ao",))
    img_w_rgh = _find_image(bpy, ("concrete_wall_008_rough_2k.jpg",), ("concrete_wall_008_rough",))
    img_w_nor = _find_image(bpy, ("concrete_wall_008_nor_gl_2k.jpg",), ("concrete_wall_008_nor_gl",))

    img_cor_diff = _find_image(bpy, ("corrugated_iron_diff_2k.jpg", "corrugated_iron_diffuse_2k.jpg"), ("corrugated_iron_diff",))
    img_cor_rgh = _find_image(bpy, ("corrugated_iron_rough_2k.jpg",), ("corrugated_iron_rough",))
    img_cor_nor = _find_image(bpy, ("corrugated_iron_nor_gl_2k.jpg",), ("corrugated_iron_nor_gl",))

    img_met_diff = _find_image(
        bpy,
        ("metal_plate_diff_2k.jpg", "box_profile_metal_sheet_diffuse_2k.jpg", "corrugated_iron_diff_2k.jpg"),
        ("metal_plate_diff", "box_profile_metal_sheet_diff", "corrugated_iron_diff"),
    )
    img_met_rgh = _find_image(
        bpy,
        ("metal_plate_rough_2k.jpg", "box_profile_metal_sheet_rough_2k.jpg", "corrugated_iron_rough_2k.jpg"),
        ("metal_plate_rough", "box_profile_metal_sheet_rough", "corrugated_iron_rough"),
    )
    img_met_nor = _find_image(
        bpy,
        ("metal_plate_nor_gl_2k.jpg", "box_profile_metal_sheet_nor_gl_2k.jpg", "corrugated_iron_nor_gl_2k.jpg"),
        ("metal_plate_nor_gl", "box_profile_metal_sheet_nor_gl", "corrugated_iron_nor_gl"),
    )
    assert img_w_diff and img_cor_diff and img_met_diff, (
        f"Faltan imagenes base empaquetadas: wall={img_w_diff} cor={img_cor_diff} met={img_met_diff}"
    )

    # Materiales PBR (+0.00 MB en texturas nuevas)
    mat_crema = _build_pbr_mat(
        bpy, "Mat_AnexoHero_Estuco_Crema",
        diff_img=img_w_diff, ao_img=img_w_ao, rough_img=img_w_rgh, nor_img=img_w_nor,
        sat=0.35, val=1.02, tint_col=(0.76, 0.72, 0.62, 1.0), tint_fac=0.60, tint_blend="MIX",
        rough_min=0.66, rough_max=0.90, specular=0.38, nor_strength=0.45, bevel_radius=0.008,
        noise_weather_scale=0.35, noise_weather_amt=0.10,
    )
    mat_techo_galv = _build_pbr_mat(
        bpy, "Mat_AnexoHero_Techo_Metal_Galv",
        diff_img=img_cor_diff, rough_img=img_cor_rgh, nor_img=img_cor_nor,
        sat=0.18, val=0.92, rough_min=0.36, rough_max=0.68, metallic=0.72, specular=0.52,
        nor_strength=0.65, noise_weather_scale=0.25, noise_weather_amt=0.20,
    )
    mat_techo_blanco = _build_pbr_mat(
        bpy, "Mat_AnexoHero_Techo_Blanco_Elast",
        diff_img=img_w_diff, ao_img=img_w_ao, rough_img=img_w_rgh, nor_img=img_w_nor,
        sat=0.12, val=1.05, tint_col=(0.76, 0.76, 0.74, 1.0), tint_fac=0.62, tint_blend="MIX",
        rough_min=0.60, rough_max=0.88, specular=0.35, nor_strength=0.42, bevel_radius=0.006,
        noise_weather_scale=0.32, noise_weather_amt=0.16, brick_joints_scale=0.45,
    )
    mat_acero_porton = _build_pbr_mat(
        bpy, "Mat_AnexoHero_Acero_Porton",
        diff_img=img_met_diff, rough_img=img_met_rgh, nor_img=img_met_nor,
        sat=0.25, val=0.85, tint_col=(0.18, 0.20, 0.22, 1.0), tint_fac=0.72, tint_blend="MIX",
        rough_min=0.38, rough_max=0.62, metallic=0.78, specular=0.50, nor_strength=0.55,
        noise_weather_scale=0.95, noise_weather_amt=0.14,
    )
    mat_acero_chim = _build_pbr_mat(
        bpy, "Mat_AnexoHero_Acero_Chimenea",
        diff_img=img_met_diff, rough_img=img_met_rgh, nor_img=img_met_nor,
        sat=0.15, val=0.96, tint_col=(0.55, 0.56, 0.57, 1.0), tint_fac=0.62, tint_blend="MIX",
        rough_min=0.34, rough_max=0.58, metallic=0.82, specular=0.55, nor_strength=0.45,
        noise_weather_scale=0.70, noise_weather_amt=0.14, soot_top_gradient=True,
    )
    mat_baliza = _build_beacon_mat(bpy, "Mat_AnexoHero_Baliza_Roja")

    mat_osc = bpy.data.materials.get("Mat_ARFF_Aluminio_Oscuro") or _build_simple_mat(
        bpy, "Mat_AnexoHero_Osc_FB", (0.09, 0.10, 0.12, 1.0), roughness=0.40, metallic=0.78
    )
    mat_galv = bpy.data.materials.get("Mat_Cerca_Airside_Acero_Galv") or _build_simple_mat(
        bpy, "Mat_AnexoHero_Galv_FB", (0.58, 0.60, 0.62, 1.0), roughness=0.36, metallic=0.86
    )

    mat_comp = (
        mathutils.Matrix.Translation(mathutils.Vector((COMP_CX, COMP_CY, Z_GROUND)))
        @ mathutils.Euler((0.0, 0.0, math.radians(COMP_ROT_DEG)), "XYZ").to_matrix().to_4x4()
    )

    created_objs: list[str] = []
    bad_normals: dict[str, int] = {}

    # ------------------------------------------------------------------
    # 4A. SVBC_Anexo_Hero_Porton_Este (doble hoja industrial, dos caras)
    # ------------------------------------------------------------------
    bm_gt = bmesh.new()
    # mats: 0=acero_porton, 1=galv, 2=alum_osc
    gx = COMP_SX * 0.5 - WALL_T * 0.5  # 24.81
    # Marco estructural empotrado en jambas, dintel y umbral
    _bm_box(bm_gt, bmesh, mathutils, gx - 0.17, gx + 0.17, -1.90, -1.78, 0.28, 3.01, mat_idx=2)
    _bm_box(bm_gt, bmesh, mathutils, gx - 0.17, gx + 0.17, 1.78, 1.90, 0.28, 3.01, mat_idx=2)
    _bm_box(bm_gt, bmesh, mathutils, gx - 0.17, gx + 0.17, -1.90, 1.90, 2.93, 3.02, mat_idx=2)
    _bm_box(bm_gt, bmesh, mathutils, gx - 0.18, gx + 0.18, -1.90, 1.90, 0.28, 0.32, mat_idx=1)
    # Postes bisagra reforzados
    _bm_box(bm_gt, bmesh, mathutils, gx - 0.08, gx + 0.08, -1.87, -1.79, 0.32, 2.95, mat_idx=0)
    _bm_box(bm_gt, bmesh, mathutils, gx - 0.08, gx + 0.08, 1.79, 1.87, 0.32, 2.95, mat_idx=0)

    # 2 hojas vehiculares simetricas detalladas en -lx y +lx
    x0_l, x1_l = gx - 0.045, gx + 0.045
    leaves = ((-1.79, -0.015, -1.0), (0.015, 1.79, +1.0))
    for y0, y1, sgn in leaves:
        # Marco tubular perimetral + travesanos
        fw = 0.08
        _bm_box(bm_gt, bmesh, mathutils, x0_l, x1_l, y0, y0 + fw, 0.33, 2.93, mat_idx=0)
        _bm_box(bm_gt, bmesh, mathutils, x0_l, x1_l, y1 - fw, y1, 0.33, 2.93, mat_idx=0)
        _bm_box(bm_gt, bmesh, mathutils, x0_l, x1_l, y0, y1, 0.33, 0.41, mat_idx=0)
        _bm_box(bm_gt, bmesh, mathutils, x0_l, x1_l, y0, y1, 1.18, 1.26, mat_idx=0)
        _bm_box(bm_gt, bmesh, mathutils, x0_l, x1_l, y0, y1, 2.85, 2.93, mat_idx=0)
        # Zocalo ciego corrugado (chapa base + nervios verticales 3D en ambas caras)
        _bm_box(bm_gt, bmesh, mathutils, gx - 0.022, gx + 0.022, y0 + fw, y1 - fw, 0.41, 1.18, mat_idx=0)
        n_c = 11
        span_y = (y1 - fw) - (y0 + fw)
        for k in range(n_c):
            yk = (y0 + fw) + (k + 0.5) * (span_y / n_c)
            _bm_box(bm_gt, bmesh, mathutils, gx - 0.036, gx + 0.036, yk - 0.028, yk + 0.028,
                    0.42, 1.17, mat_idx=0)
        # Refuerzo diagonal sutil en cara interior (-lx) del zocalo
        diag_p0 = mathutils.Vector((gx - 0.042, y0 + fw + 0.05, 0.44))
        diag_p1 = mathutils.Vector((gx - 0.042, y1 - fw - 0.05, 1.14))
        if sgn > 0:
            diag_p0.z, diag_p1.z = diag_p1.z, diag_p0.z
        _bm_cyl_axis(bm_gt, bmesh, mathutils, diag_p0, diag_p1, radius=0.014, segs=6, mat_idx=2)

        # Reja / celosia superior industrial: 9 barrotes verticales + 2 barras horizontales
        for k in range(9):
            yk = (y0 + fw) + (k + 0.5) * (span_y / 9)
            _bm_box(bm_gt, bmesh, mathutils, gx - 0.018, gx + 0.018, yk - 0.016, yk + 0.016,
                    1.26, 2.85, mat_idx=0)
        for zh in (1.79, 2.33):
            _bm_box(bm_gt, bmesh, mathutils, gx - 0.026, gx + 0.026, y0 + fw, y1 - fw,
                    zh - 0.020, zh + 0.020, mat_idx=0)

        # 3 bisagras cilindricas galvanizadas por hoja
        hy_hinge = y0 if sgn < 0 else y1
        for hz in (0.62, 1.65, 2.66):
            _bm_cone_z(bm_gt, bmesh, mathutils, gx - 0.06, hy_hinge, hz - 0.075, hz + 0.075,
                       0.028, 0.028, segs=10, mat_idx=1)
            _bm_cone_z(bm_gt, bmesh, mathutils, gx + 0.06, hy_hinge, hz - 0.075, hz + 0.075,
                       0.028, 0.028, segs=10, mat_idx=1)

        # Caja de cerradura y tiradores dobles (ambas caras)
        y_lock = (y1 - 0.14) if sgn < 0 else (y0 + 0.14)
        _bm_box(bm_gt, bmesh, mathutils, gx - 0.055, gx + 0.055, y_lock - 0.06, y_lock + 0.06,
                1.08, 1.38, mat_idx=2)
        _bm_box(bm_gt, bmesh, mathutils, gx - 0.095, gx - 0.055, y_lock - 0.016, y_lock + 0.016,
                1.10, 1.34, mat_idx=1)
        _bm_box(bm_gt, bmesh, mathutils, gx + 0.055, gx + 0.095, y_lock - 0.016, y_lock + 0.016,
                1.10, 1.34, mat_idx=1)

    # Pasador central vertical y tope de piso
    _bm_cone_z(bm_gt, bmesh, mathutils, gx - 0.062, -0.045, 0.30, 1.32, 0.018, 0.018, segs=8, mat_idx=1)
    _bm_box(bm_gt, bmesh, mathutils, gx - 0.07, gx + 0.07, -0.09, 0.09, 0.28, 0.35, mat_idx=2)

    obj_gt, bt = _finalize_obj(
        bpy, bmesh, "SVBC_Anexo_Hero_Porton_Este", bm_gt,
        [mat_acero_porton, mat_galv, mat_osc], target_col, mat_comp, tile_size=1.8,
    )
    created_objs.append(obj_gt.name)
    bad_normals[obj_gt.name] = bt

    # ------------------------------------------------------------------
    # 4B. SVBC_Anexo_Hero_Techo_Bloque (standing-seam + parapeto + SW deck)
    # ------------------------------------------------------------------
    bm_rf = bmesh.new()
    # mats: 0=crema, 1=galv_techo(standing seam), 2=blanco_elast, 3=alum_osc, 4=galv_limpio
    bx0, bx1, by0, by1 = -19.30, 0.30, -9.30, 8.50
    pt = 0.30
    # Parapeto perimetral crema + flashing metalico oscuro (003_Mirador)
    parapet_segs = [
        (bx0, bx1, by1 - pt, by1),          # Norte
        (bx0, bx1, by0, by0 + pt),          # Sur
        (bx0, bx0 + pt, by0 + pt, by1 - pt),  # Oeste
        (bx1 - pt, bx1, by0 + pt, by1 - pt),  # Este
    ]
    for px0, px1, py0, py1 in parapet_segs:
        _bm_box(bm_rf, bmesh, mathutils, px0, px1, py0, py1, 5.90, 6.42, mat_idx=0)
        _bm_box(bm_rf, bmesh, mathutils, px0 - 0.03, px1 + 0.03, py0 - 0.03, py1 + 0.03,
                6.42, 6.50, mat_idx=3, bevel_width=0.008)

    # Placa metalica base inclinada suavemente (N 6.32 -> S 5.98 sobre 17.20 m)
    y_in0, y_in1 = -9.00, 8.20
    x_in0, x_in1 = -19.00, 0.00
    slope_ang = math.atan2(6.32 - 5.98, y_in1 - y_in0)
    span_len = math.hypot(y_in1 - y_in0, 6.32 - 5.98)
    _bm_box_rotated_x(
        bm_rf, bmesh, mathutils,
        0.5 * (x_in0 + x_in1), 0.5 * (y_in0 + y_in1), 0.5 * (5.98 + 6.32) - 0.06,
        x_in1 - x_in0, span_len, 0.12, slope_ang, mat_idx=1,
    )

    # 24 nervios standing-seam 3D reales siguiendo la pendiente (interrumpidos bajo el deck SW blanco)
    n_ribs = 24
    sw_x1, sw_y1 = -9.80, -0.20
    for i in range(n_ribs):
        rx = x_in0 + (i + 0.5) * ((x_in1 - x_in0) / n_ribs)
        ry_start = sw_y1 + 0.04 if rx <= sw_x1 else y_in0 + 0.18
        ry_end = y_in1 - 0.10
        seg_dy = ry_end - ry_start
        if seg_dy <= 0.2:
            continue
        z0_s = _roof_z(ry_start)
        z1_s = _roof_z(ry_end)
        rib_len = math.hypot(seg_dy, z1_s - z0_s)
        _bm_box_rotated_x(
            bm_rf, bmesh, mathutils,
            rx, 0.5 * (ry_start + ry_end), 0.5 * (z0_s + z1_s) + 0.03,
            0.045, rib_len, 0.06, slope_ang, mat_idx=1,
        )

    # Cumbrera / tapajuntas Norte + canaleta de desague Sur con 2 embudos
    _bm_box(bm_rf, bmesh, mathutils, x_in0, x_in1, y_in1 - 0.28, y_in1, 6.28, 6.41, mat_idx=4)
    _bm_box(bm_rf, bmesh, mathutils, sw_x1, x_in1, y_in0, y_in0 + 0.22, 5.90, 6.02, mat_idx=4)
    for dx_e in (-9.20, -0.55):
        _bm_cone_z(bm_rf, bmesh, mathutils, dx_e, y_in0 + 0.12, 5.88, 6.03, 0.09, 0.09, segs=10, mat_idx=3)

    # Sector SO impermeable blanco integrado (fiel a sat_anexo_zoom.png)
    _bm_box(bm_rf, bmesh, mathutils, x_in0, sw_x1, y_in0, sw_y1, 5.94, 6.36, mat_idx=2)
    curb_w = 0.18
    for cx0, cx1, cy0, cy1 in (
        (x_in0, sw_x1, sw_y1 - curb_w, sw_y1),
        (sw_x1 - curb_w, sw_x1, y_in0, sw_y1 - curb_w),
    ):
        _bm_box(bm_rf, bmesh, mathutils, cx0, cx1, cy0, cy1, 6.36, 6.54, mat_idx=2)
        _bm_box(bm_rf, bmesh, mathutils, cx0 - 0.02, cx1 + 0.02, cy0 - 0.02, cy1 + 0.02,
                6.54, 6.59, mat_idx=4, bevel_width=0.006)

    # Escotilla metalica de mantenimiento en (-5.5, +4.2)
    zh_base = _roof_z(4.2) - 0.04
    _bm_box(bm_rf, bmesh, mathutils, -6.08, -4.92, 3.62, 4.78, zh_base, zh_base + 0.34, mat_idx=3, bevel_width=0.012)
    _bm_box(bm_rf, bmesh, mathutils, -6.14, -4.86, 3.56, 4.84, zh_base + 0.34, zh_base + 0.42, mat_idx=4, bevel_width=0.01)

    # 2 extractores tipo hongo galvanizados en (-4.8, -3.5) y (-2.2, -3.5)
    for ex, ey in ((-4.8, -3.5), (-2.2, -3.5)):
        ez = _roof_z(ey) - 0.03
        _bm_box(bm_rf, bmesh, mathutils, ex - 0.34, ex + 0.34, ey - 0.34, ey + 0.34, ez, ez + 0.24, mat_idx=3)
        _bm_cone_z(bm_rf, bmesh, mathutils, ex, ey, ez + 0.24, ez + 0.44, 0.18, 0.18, segs=14, mat_idx=4)
        _bm_cone_z(bm_rf, bmesh, mathutils, ex, ey, ez + 0.44, ez + 0.62, 0.44, 0.36, segs=16, mat_idx=4)

    # Ducto metalico galvanizado aislado desde bloque tecnico SO (-14.5, -1.6) hacia chimenea (-18.15, +0.85) a escala 0.5x
    p_d0 = mathutils.Vector((-14.50, -1.60, 6.52))
    p_d1 = mathutils.Vector((-14.50, 0.85, 6.52))
    p_d2 = mathutils.Vector((-18.15, 0.85, 6.62))
    _bm_cyl_axis(bm_rf, bmesh, mathutils, p_d0, p_d1, radius=0.14, segs=16, mat_idx=4)
    _bm_cyl_axis(bm_rf, bmesh, mathutils, p_d1, p_d2, radius=0.14, segs=16, mat_idx=4)
    # Codo / caja de conexion y soportes a losa
    _bm_box(bm_rf, bmesh, mathutils, -14.78, -14.22, -1.88, -1.32, 6.34, 6.72, mat_idx=3)
    _bm_box(bm_rf, bmesh, mathutils, -14.76, -14.24, 0.59, 1.11, 6.34, 6.72, mat_idx=4)
    for sx_s, sy_s, z_bot_s in ((-14.50, -0.35, 6.34), (-16.10, 0.85, _roof_z(0.85) - 0.02)):
        _bm_box(bm_rf, bmesh, mathutils, sx_s - 0.08, sx_s + 0.08, sy_s - 0.08, sy_s + 0.08,
                z_bot_s, 6.50, mat_idx=3)

    obj_rf, bt = _finalize_obj(
        bpy, bmesh, "SVBC_Anexo_Hero_Techo_Bloque", bm_rf,
        [mat_crema, mat_techo_galv, mat_techo_blanco, mat_osc, mat_galv],
        target_col, mat_comp, tile_size=2.4,
    )
    created_objs.append(obj_rf.name)
    bad_normals[obj_rf.name] = bt

    # ------------------------------------------------------------------
    # 4C. SVBC_Anexo_Hero_Chimenea_Ind (en (-18.15, +0.85))
    # ------------------------------------------------------------------
    bm_ch = bmesh.new()
    # mats: 0=acero_chimenea (con hollin en tope), 1=galv, 2=alum_osc, 3=baliza_roja
    chx, chy = -18.15, 0.85
    # Pedestal/curb de azotea + brida cuadrada anclada con 8 pernos
    _bm_box(bm_ch, bmesh, mathutils, chx - 0.74, chx + 0.74, chy - 0.74, chy + 0.74,
            6.00, 6.66, mat_idx=2, bevel_width=0.015)
    _bm_box(bm_ch, bmesh, mathutils, chx - 0.80, chx + 0.80, chy - 0.80, chy + 0.80,
            6.66, 6.72, mat_idx=1, bevel_width=0.008)
    for bx_o in (-0.64, 0.0, 0.64):
        for by_o in (-0.64, 0.0, 0.64):
            if bx_o == 0.0 and by_o == 0.0:
                continue
            _bm_cone_z(bm_ch, bmesh, mathutils, chx + bx_o, chy + by_o, 6.72, 6.79, 0.032, 0.032, segs=6, mat_idx=2)

    # Tolva / transicion conica (octogonal -> cilindro r=0.44)
    _bm_cone_z(bm_ch, bmesh, mathutils, chx, chy, 6.72, 7.58, 0.62, 0.44, segs=12, mat_idx=0)
    # Fuste cilindrico industrial conico (lz=7.58..13.90, r=0.44 -> 0.34)
    _bm_cone_z(bm_ch, bmesh, mathutils, chx, chy, 7.58, 13.90, 0.44, 0.34, segs=24, mat_idx=0)

    def _stack_r(z_val: float) -> float:
        return 0.44 + (0.34 - 0.44) * ((z_val - 7.58) / (13.90 - 7.58))

    # 4 bridas / anillos circunferenciales atornillados
    for zf in (8.40, 9.95, 11.50, 13.05):
        rf = _stack_r(zf)
        _bm_cone_z(bm_ch, bmesh, mathutils, chx, chy, zf - 0.045, zf + 0.045,
                   rf + 0.075, rf + 0.075, segs=24, mat_idx=2)

    # 3 puntales tubulares metalicos en tripode (estrictamente dentro de lx > -19.0)
    z_col_brace = 9.40
    r_col_brace = _stack_r(z_col_brace)
    _bm_cone_z(bm_ch, bmesh, mathutils, chx, chy, z_col_brace - 0.08, z_col_brace + 0.08,
               r_col_brace + 0.06, r_col_brace + 0.06, segs=24, mat_idx=2)
    brace_feet = [
        (chx + 1.75, chy, _roof_z(chy)),          # +X sobre cubierta metalica
        (chx, chy + 1.75, _roof_z(chy + 1.75)),   # +Y sobre cubierta metalica
        (chx + 1.25, chy - 1.25, 6.36),           # +X/-Y sobre deck blanco SW
    ]
    for fx, fy, fz in brace_feet:
        ang_b = math.atan2(fy - chy, fx - chx)
        p_top = mathutils.Vector((chx + (r_col_brace + 0.04) * math.cos(ang_b),
                                  chy + (r_col_brace + 0.04) * math.sin(ang_b),
                                  z_col_brace))
        p_bot = mathutils.Vector((fx, fy, fz + 0.04))
        _bm_cyl_axis(bm_ch, bmesh, mathutils, p_bot, p_top, radius=0.045, segs=10, mat_idx=1)
        _bm_box(bm_ch, bmesh, mathutils, fx - 0.16, fx + 0.16, fy - 0.16, fy + 0.16,
                fz - 0.03, fz + 0.06, mat_idx=2)

    # Escalera industrial con jaula de seguridad en el lado +X (lz=6.45..11.40)
    lx_lad = chx + 0.62
    for dy_rail in (-0.21, 0.21):
        _bm_box(bm_ch, bmesh, mathutils, lx_lad - 0.02, lx_lad + 0.02,
                chy + dy_rail - 0.02, chy + dy_rail + 0.02, 6.45, 11.40, mat_idx=1)
    for k in range(14):
        zr = 6.65 + k * 0.35
        _bm_cyl_axis(bm_ch, bmesh, mathutils,
                     mathutils.Vector((lx_lad, chy - 0.21, zr)),
                     mathutils.Vector((lx_lad, chy + 0.21, zr)),
                     radius=0.015, segs=6, mat_idx=1)
    # 5 aros guardacuerpo + 3 pletinas verticales de jaula
    cage_cx, cage_cy, cage_r = lx_lad + 0.34, chy, 0.36
    for zc in (8.10, 8.92, 9.74, 10.56, 11.35):
        n_arc = 10
        pts = [
            mathutils.Vector((
                cage_cx + cage_r * math.cos(math.radians(-115 + 230 * (j / n_arc))),
                cage_cy + cage_r * math.sin(math.radians(-115 + 230 * (j / n_arc))),
                zc,
            ))
            for j in range(n_arc + 1)
        ]
        for j in range(n_arc):
            _bm_cyl_axis(bm_ch, bmesh, mathutils, pts[j], pts[j + 1], radius=0.014, segs=6, mat_idx=1)
    for ang_s in (-90.0, 0.0, 90.0):
        sx = cage_cx + cage_r * math.cos(math.radians(ang_s))
        sy = cage_cy + cage_r * math.sin(math.radians(ang_s))
        _bm_cyl_axis(bm_ch, bmesh, mathutils,
                     mathutils.Vector((sx, sy, 8.10)),
                     mathutils.Vector((sx, sy, 11.35)),
                     radius=0.012, segs=6, mat_idx=1)

    # Plataforma / anillo circular de inspeccion en lz=11.40 con barandilla
    r_plat = _stack_r(11.40) + 0.56
    _bm_cone_z(bm_ch, bmesh, mathutils, chx, chy, 11.36, 11.42, r_plat, r_plat, segs=20, mat_idx=2)
    n_p = 12
    for j in range(n_p):
        a0 = 2.0 * math.pi * (j / n_p)
        a1 = 2.0 * math.pi * ((j + 1) / n_p)
        px0, py0 = chx + (r_plat - 0.03) * math.cos(a0), chy + (r_plat - 0.03) * math.sin(a0)
        px1, py1 = chx + (r_plat - 0.03) * math.cos(a1), chy + (r_plat - 0.03) * math.sin(a1)
        _bm_cyl_axis(bm_ch, bmesh, mathutils,
                     mathutils.Vector((px0, py0, 11.42)),
                     mathutils.Vector((px0, py0, 12.38)),
                     radius=0.018, segs=6, mat_idx=1)
        for z_hr in (11.90, 12.38):
            _bm_cyl_axis(bm_ch, bmesh, mathutils,
                         mathutils.Vector((px0, py0, z_hr)),
                         mathutils.Vector((px1, py1, z_hr)),
                         radius=0.016, segs=6, mat_idx=1)

    # Corona supresora de chispas + capuchon conico de lluvia sobre 4 patas (13.90..14.48)
    _bm_cone_z(bm_ch, bmesh, mathutils, chx, chy, 13.86, 14.02, 0.40, 0.40, segs=24, mat_idx=2)
    for ang_leg in (0.0, 90.0, 180.0, 270.0):
        rl = 0.34
        lx_p = chx + rl * math.cos(math.radians(ang_leg))
        ly_p = chy + rl * math.sin(math.radians(ang_leg))
        _bm_cyl_axis(bm_ch, bmesh, mathutils,
                     mathutils.Vector((lx_p, ly_p, 13.98)),
                     mathutils.Vector((lx_p, ly_p, 14.28)),
                     radius=0.018, segs=6, mat_idx=1)
    _bm_cone_z(bm_ch, bmesh, mathutils, chx, chy, 14.26, 14.48, 0.56, 0.06, segs=24, mat_idx=2)

    # Luz aeronautica roja de obstruccion en brazo lateral superior (lz=14.20)
    _bm_cyl_axis(bm_ch, bmesh, mathutils,
                 mathutils.Vector((chx + 0.35, chy, 13.98)),
                 mathutils.Vector((chx + 0.62, chy, 14.12)),
                 radius=0.018, segs=6, mat_idx=1)
    _bm_cone_z(bm_ch, bmesh, mathutils, chx + 0.62, chy, 14.10, 14.18, 0.075, 0.075, segs=12, mat_idx=2)
    _bm_cone_z(bm_ch, bmesh, mathutils, chx + 0.62, chy, 14.18, 14.34, 0.070, 0.055, segs=12, mat_idx=3)

    # Escala 0.5x uniforme desde pivote de base en azotea (chx, chy, 6.00)
    ch_pivot = mathutils.Vector((chx, chy, 6.00))
    for v in bm_ch.verts:
        v.co = ch_pivot + 0.5 * (v.co - ch_pivot)

    obj_ch, bt = _finalize_obj(
        bpy, bmesh, "SVBC_Anexo_Hero_Chimenea_Ind", bm_ch,
        [mat_acero_chim, mat_galv, mat_osc, mat_baliza],
        target_col, mat_comp, tile_size=1.8,
    )
    obj_ch["iuac_scaled_half"] = True
    created_objs.append(obj_ch.name)
    bad_normals[obj_ch.name] = bt

    # ------------------------------------------------------------------
    # 5. Aserciones post-proceso obligatorias
    # ------------------------------------------------------------------
    assert sum(bad_normals.values()) == 0, f"TOP_NORMALS_NEG_Z: {bad_normals}"

    locked_after = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = [nm for nm in LOCKED_MATERIALS if locked_before[nm] != locked_after[nm]]
    assert not locked_diffs, f"LOCKED_MATERIALS_MODIFIED: {locked_diffs}"

    d_iuac = max((abs(a - b) for a, b in zip(mw_iuac_before or [], _mat_matrix_flat(root) or [])), default=0.0)
    d_pistas = max((abs(a - b) for a, b in zip(mw_pistas_before or [], _mat_matrix_flat(pistas) or [])), default=0.0)
    assert max(d_iuac, d_pistas) < 1e-6, f"ANCHOR_MOVED: iuac={d_iuac} pistas={d_pistas}"

    facade_after = _facade_fingerprint(bpy)
    assert facade_before == facade_after, f"FACADE_MODIFIED: {facade_before} != {facade_after}"

    for nm in HIDE_OBJECTS:
        o = bpy.data.objects.get(nm)
        assert o is not None and o.hide_render is True and o.hide_viewport is True, f"NOT_HIDDEN: {nm}"

    img_count_after = len(bpy.data.images)
    assert img_count_after <= img_count_before, f"NEW_IMAGES_ADDED: {img_count_before} -> {img_count_after}"

    unpacked = [
        im.name for im in bpy.data.images
        if im.name not in ("Render Result", "Viewer Node") and im.source == "FILE" and im.packed_file is None
    ]
    assert not unpacked, f"UNPACKED_IMAGES: {unpacked[:10]}"

    baer_mat = bpy.data.materials.get("Ext_Acera_Concreto_Losas_BAER_1022")
    assert baer_mat and baer_mat.use_nodes and baer_mat.node_tree.nodes.get("BAER_Losas_Brick_Map_1022"), (
        "Falta BAER_Losas_Brick_Map_1022"
    )
    isla_z = {
        o.name: round(max((o.matrix_world @ mathutils.Vector(c)).z for c in o.bound_box), 4)
        for o in bpy.data.objects
        if o.name.startswith("Isla_Central_Cesped") and o.type == "MESH"
    }
    assert all(abs(z - 0.1400) < 0.005 for z in isla_z.values()), f"ISLA_Z_BAD: {isla_z}"

    out_path = Path(args.output).resolve()
    saved = safe_save_blend(bpy, out_path, compress=True)

    report = {
        "status": "PASS",
        "blend_output": str(saved),
        "blend_size_mb": round(saved.stat().st_size / 1048576.0, 2),
        "hidden_objects": hidden_objs,
        "removed_previous_hero": removed_prev,
        "created_hero_objects": created_objs,
        "collection": TARGET_COL_NAME,
        "chimenea_local_xy": [chx, chy],
        "bad_top_normals": bad_normals,
        "images_before": img_count_before,
        "images_after": img_count_after,
        "facades_intact": True,
        "locked_materials_intact": True,
        "anchor_max_delta": max(d_iuac, d_pistas),
        "unpacked_images": 0,
        "packed_images_reused": {
            "wall": img_w_diff.name,
            "corrugated": img_cor_diff.name,
            "metal": img_met_diff.name,
        },
        "isla_central_cesped_z": isla_z,
    }
    if args.report_json:
        rp = Path(args.report_json).resolve()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(
        f"[C2_LOTE3] OK saved={saved.name} ({report['blend_size_mb']:.2f} MB) | "
        f"created={len(created_objs)} hidden={len(hidden_objs)}",
        flush=True,
    )
    return 0


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Lote 3 de correcciones visuales C2 en Realismo_Edif_Anexo_SVBC (Blender 3.6.23 LTS)")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--report-json", default="")
    p.add_argument("--blender-bin", default="")
    p.add_argument("--in-blender", action="store_true")
    return p.parse_args(argv)


def main() -> int:
    args = _parse_args()
    if args.in_blender:
        return _run_in_blender(args)

    blender_bin = resolve_blender_bin(args.blender_bin or None, version="3.6")
    if not blender_bin.is_file():
        raise FileNotFoundError(f"Blender 3.6 no encontrado en: {blender_bin}")
    cmd = [
        str(blender_bin),
        "-b",
        "--factory-startup",
        str(Path(args.input).resolve()),
        "--python-exit-code",
        "1",
        "--python",
        str(Path(__file__).resolve()),
        "--",
        "--in-blender",
        "--input",
        str(Path(args.input).resolve()),
        "--output",
        str(Path(args.output).resolve()),
    ]
    if args.report_json:
        cmd.extend(["--report-json", str(Path(args.report_json).resolve())])
    res = subprocess.run(cmd)
    return int(res.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
