#!/usr/bin/env python3
"""
scripts/realismo/limpiar_y_mejorar_c2_lote2_l8.py

Lote 2 de correcciones visuales sobre `C2_v7_2_aerea_golden_2k.png` (100% local,
Blender 3.6.23 LTS, +0.00 MB en interiores, 0 imagenes nuevas):
  1. Oculta de forma no destructiva los 3 objetos rechazados por el usuario:
     - `Ant_1_01` (monolito blanco billboard en `05_Torres_Antenas_Iluminacion`)
     - `PA_GNB_Antena_Parabolica` (cilindro blanco sobre azotea terracota en `03_Ext_Cuerpo_Central_BAER`)
     - `Realismo_Totem_GNB_CONAS` (mini escultura verde + pedestal en `Realismo_Hangares_Extra_y_CONAS`)
  2. Oculta los 9 placeholders del edificio auxiliar en L y la caja naranja del
     estacionamiento (`Estac_Edif_Aux_L_*`, `Estac_Edif_Aux_Vent_*`, `Estac_Caseta_Naranja_SO`)
     y los reemplaza en `06_Ext_Vialidad_y_Entorno` (SEC_03, parentado a
     `INT_FINAL_Edificio_IUAC_Root`) por geometria arquitectonica e industrial
     realista (`Estac_Aux_Hero_*`) usando exclusivamente imagenes Poly Haven 2K
     ya empaquetadas en el `.blend`:
     - Acera en L + patio NE de concreto gris con juntas de dilatacion procedurales
       (sin efecto "alfombra marron") y brocal perimetral biselado.
     - Edificio auxiliar en L con zocalo gris, pilastras, gotero, parapeto con
       remate galvanizado, ventanas empotradas con parteluces y parasoles,
       doble puerta tecnica con marquesina, tablero electrico y equipos HVAC en azotea.
     - Base de concreto industrial + 4 bolardos amarillos + contenedor/cabina
       acustica corrugada de generador diesel con marco ISO, rejillas acusticas,
       barras de cierre, silenciador y tubo de escape con capuchon de lluvia.

Uso:
  python scripts/realismo/limpiar_y_mejorar_c2_lote2_l8.py \\
    --input escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \\
    --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \\
    --report-json "04_Trabajo en equipo/00_Integracion_Final/reporte_c2_lote2_l8.json"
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

USER_HIDE_OBJECTS = (
    "Ant_1_01",
    "PA_GNB_Antena_Parabolica",
    "Realismo_Totem_GNB_CONAS",
)

PLACEHOLDER_HIDE_OBJECTS = (
    "Estac_Edif_Aux_L_Base",
    "Estac_Edif_Aux_L_Norte",
    "Estac_Edif_Aux_L_Sur",
    "Estac_Edif_Aux_L_Enlace",
    "Estac_Edif_Aux_Vent_N_Marco",
    "Estac_Edif_Aux_Vent_N_Vidrio",
    "Estac_Edif_Aux_Vent_E_Marco",
    "Estac_Edif_Aux_Vent_E_Vidrio",
    "Estac_Caseta_Naranja_SO",
)

HERO_PREFIX = "Estac_Aux_Hero_"
TARGET_COL_NAME = "06_Ext_Vialidad_y_Entorno"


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


def _facade_fingerprint(bpy_mod: Any, exclude_names: set[str]) -> str:
    h = hashlib.md5()
    seen: set[str] = set()
    for col_name in FACADE_COLLECTIONS:
        col = bpy_mod.data.collections.get(col_name)
        if col is None:
            continue
        for o in sorted(col.all_objects, key=lambda obj: obj.name):
            if o.name in exclude_names or o.name in seen:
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
    nt = mat.node_tree
    nt.nodes.clear()
    return mat


def _set_bsdf_input(bsdf: Any, candidates: tuple[str, ...], value: Any) -> None:
    for nm in candidates:
        sock = bsdf.inputs.get(nm)
        if sock is not None:
            sock.default_value = value
            return


def _new_mix_rgba(nt: Any, blend_type: str, fac: float, col_a: tuple[float, float, float, float] | None = None,
                  col_b: tuple[float, float, float, float] | None = None, loc: tuple[int, int] = (0, 0)) -> tuple[Any, Any, Any, Any, Any]:
    """Crea ShaderNodeMix RGBA compatible con Blender 3.6 y 4.5."""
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


def _build_pbr_from_packed(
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
    rough_min: float = 0.55,
    rough_max: float = 0.90,
    metallic: float = 0.0,
    specular: float = 0.45,
    nor_strength: float = 0.55,
    bevel_radius: float = 0.0,
    noise_weather_scale: float = 0.0,
    noise_weather_amt: float = 0.0,
    concrete_joints_scale: float = 0.0,
    uv_scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> Any:
    mat = _get_or_reset_mat(bpy_mod, mat_name)
    nt = mat.node_tree
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (900, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (580, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    _set_bsdf_input(bsdf, ("Metallic",), metallic)
    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), specular)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1000, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-800, 0)
    mp.inputs["Scale"].default_value = uv_scale
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    # Color base
    t_diff = nt.nodes.new("ShaderNodeTexImage")
    t_diff.location = (-560, 260)
    t_diff.image = diff_img
    nt.links.new(mp.outputs["Vector"], t_diff.inputs["Vector"])
    col_sock = t_diff.outputs["Color"]

    if sat != 1.0 or val != 1.0:
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.location = (-280, 260)
        hsv.inputs["Saturation"].default_value = sat
        hsv.inputs["Value"].default_value = val
        nt.links.new(col_sock, hsv.inputs["Color"])
        col_sock = hsv.outputs["Color"]

    if tint_col is not None and tint_fac > 0.0:
        _, _, s_a, _, s_out = _new_mix_rgba(nt, tint_blend, tint_fac, col_b=tint_col, loc=(-80, 260))
        nt.links.new(col_sock, s_a)
        col_sock = s_out

    if ao_img is not None:
        t_ao = nt.nodes.new("ShaderNodeTexImage")
        t_ao.location = (-560, 0)
        t_ao.image = ao_img
        nt.links.new(mp.outputs["Vector"], t_ao.inputs["Vector"])
        _, _, s_a, s_b, s_out = _new_mix_rgba(nt, "MULTIPLY", 0.55, loc=(110, 220))
        nt.links.new(col_sock, s_a)
        nt.links.new(t_ao.outputs["Color"], s_b)
        col_sock = s_out

    # Intemperismo suave en espacio objeto/mundo
    noise_out = None
    if noise_weather_scale > 0.0 and noise_weather_amt > 0.0:
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.location = (-560, 520)
        ns.inputs["Scale"].default_value = noise_weather_scale
        ns.inputs["Detail"].default_value = 5.0
        ns.inputs["Roughness"].default_value = 0.62
        nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
        noise_out = ns.outputs["Fac"]
        mr_w = nt.nodes.new("ShaderNodeMapRange")
        mr_w.location = (-320, 520)
        mr_w.inputs["From Min"].default_value = 0.30
        mr_w.inputs["From Max"].default_value = 0.72
        mr_w.inputs["To Min"].default_value = 1.0 - noise_weather_amt
        mr_w.inputs["To Max"].default_value = 1.0
        nt.links.new(noise_out, mr_w.inputs["Value"])
        _, _, s_a, s_b, s_out = _new_mix_rgba(nt, "MULTIPLY", 0.75, loc=(280, 260))
        nt.links.new(col_sock, s_a)
        nt.links.new(mr_w.outputs["Result"], s_b)
        col_sock = s_out

    # Juntas de dilatacion reales de concreto (sin capas extra -> 0 Z-fighting)
    joint_bump_sock = None
    if concrete_joints_scale > 0.0:
        brk = nt.nodes.new("ShaderNodeTexBrick")
        brk.location = (-560, -560)
        brk.offset = 0.0
        brk.inputs["Scale"].default_value = concrete_joints_scale
        brk.inputs["Brick Width"].default_value = 1.0
        brk.inputs["Row Height"].default_value = 1.0
        brk.inputs["Mortar Size"].default_value = 0.011
        brk.inputs["Mortar Smooth"].default_value = 0.35
        brk.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
        brk.inputs["Color2"].default_value = (0.93, 0.93, 0.92, 1.0)
        brk.inputs["Mortar"].default_value = (0.34, 0.33, 0.31, 1.0)
        nt.links.new(tc.outputs["Object"], brk.inputs["Vector"])
        _, _, s_a, s_b, s_out = _new_mix_rgba(nt, "MULTIPLY", 0.85, loc=(370, 240))
        nt.links.new(col_sock, s_a)
        nt.links.new(brk.outputs["Color"], s_b)
        col_sock = s_out
        joint_bump_sock = brk.outputs["Fac"]

    nt.links.new(col_sock, bsdf.inputs["Base Color"])

    # Roughness
    if rough_img is not None:
        t_rgh = nt.nodes.new("ShaderNodeTexImage")
        t_rgh.location = (-560, -240)
        t_rgh.image = rough_img
        nt.links.new(mp.outputs["Vector"], t_rgh.inputs["Vector"])
        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.location = (120, -140)
        mr_r.inputs["From Min"].default_value = 0.0
        mr_r.inputs["From Max"].default_value = 1.0
        mr_r.inputs["To Min"].default_value = rough_min
        mr_r.inputs["To Max"].default_value = rough_max
        nt.links.new(t_rgh.outputs["Color"], mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.5 * (rough_min + rough_max)

    # Normal + juntas + bevel
    nor_sock = None
    if nor_img is not None:
        t_nor = nt.nodes.new("ShaderNodeTexImage")
        t_nor.location = (-560, -480)
        t_nor.image = nor_img
        nt.links.new(mp.outputs["Vector"], t_nor.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (100, -420)
        nm.inputs["Strength"].default_value = nor_strength
        nt.links.new(t_nor.outputs["Color"], nm.inputs["Color"])
        nor_sock = nm.outputs["Normal"]

    if joint_bump_sock is not None:
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.location = (270, -420)
        bmp.invert = True
        bmp.inputs["Strength"].default_value = 0.35
        bmp.inputs["Distance"].default_value = 0.012
        nt.links.new(joint_bump_sock, bmp.inputs["Height"])
        if nor_sock is not None:
            nt.links.new(nor_sock, bmp.inputs["Normal"])
        nor_sock = bmp.outputs["Normal"]

    if bevel_radius > 0.0:
        bvl = nt.nodes.new("ShaderNodeBevel")
        bvl.location = (410, -420)
        bvl.samples = 4
        bvl.inputs["Radius"].default_value = bevel_radius
        if nor_sock is not None:
            nt.links.new(nor_sock, bvl.inputs["Normal"])
        nor_sock = bvl.outputs["Normal"]

    if nor_sock is not None:
        nt.links.new(nor_sock, bsdf.inputs["Normal"])

    return mat


def _build_simple_mat(
    bpy_mod: Any,
    mat_name: str,
    color: tuple[float, float, float, float],
    roughness: float,
    metallic: float = 0.0,
    specular: float = 0.45,
) -> Any:
    mat = _get_or_reset_mat(bpy_mod, mat_name)
    nt = mat.node_tree
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (400, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    _set_bsdf_input(bsdf, ("Metallic",), metallic)
    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), specular)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _bm_box(bm: Any, bmesh_mod: Any, mat_utils: Any, x0: float, x1: float, y0: float, y1: float,
            z0: float, z1: float, mat_idx: int = 0, top_mat_idx: int | None = None,
            bevel_width: float = 0.0) -> list[Any]:
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    sx, sy, sz = abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)
    m = mat_utils.Matrix.Translation((cx, cy, cz)) @ mat_utils.Matrix.Diagonal((sx, sy, sz, 1.0))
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


def _bm_cyl_z(bm: Any, bmesh_mod: Any, mat_utils: Any, cx: float, cy: float, z0: float, z1: float,
              radius: float, segs: int = 16, mat_idx: int = 0) -> None:
    h = z1 - z0
    m = mat_utils.Matrix.Translation((cx, cy, z0 + 0.5 * h))
    ret = bmesh_mod.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius, radius2=radius, depth=h, matrix=m,
    )
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx


def _bm_cyl_axis(bm: Any, bmesh_mod: Any, mat_utils: Any, p0: Any, p1: Any,
                 radius: float, segs: int = 16, mat_idx: int = 0) -> None:
    vec = p1 - p0
    length = vec.length
    if length < 1e-6:
        return
    mid = 0.5 * (p0 + p1)
    q = mat_utils.Vector((0.0, 0.0, 1.0)).rotation_difference(vec.normalized())
    m = mat_utils.Matrix.Translation(mid) @ q.to_matrix().to_4x4()
    ret = bmesh_mod.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius, radius2=radius, depth=length, matrix=m,
    )
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx


def _box_project_uv(bm: Any, tile_size: float = 2.2) -> None:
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


def _finalize_hero_obj(bpy_mod: Any, bmesh_mod: Any, name: str, bm: Any, mats: list[Any],
                       col: Any, root: Any, tile_size: float = 2.2,
                       strict_gate2_band: bool = False) -> tuple[Any, int]:
    bmesh_mod.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _box_project_uv(bm, tile_size=tile_size)

    me = bpy_mod.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    obj = bpy_mod.data.objects.new(name, me)
    obj.parent = root
    obj.matrix_parent_inverse.identity()
    col.objects.link(obj)

    # Chequeo de normales: banda Gate 2 estricta en aceras/brocales y cota maxima en solidos multinivel
    bad_top = 0
    zs = [v.co.z for v in me.vertices]
    if zs:
        zmin, zmax = min(zs), max(zs)
        dz = zmax - zmin
        mw_rot = obj.matrix_world.to_3x3()
        for p in me.polygons:
            wnz = (mw_rot @ p.normal).normalized().z
            if strict_gate2_band:
                if wnz < -0.5 and (p.center.z > zmin + 0.65 * dz):
                    bad_top += 1
            else:
                if wnz < -0.5 and (p.center.z >= zmax - 0.002):
                    bad_top += 1
    return obj, bad_top


def _add_window_assembly_y(bm: Any, bmesh_mod: Any, mat_utils: Any, x0: float, x1: float,
                           y_wall: float, outward_sign: float, z0: float, z1: float, bays: int,
                           i_sill: int, i_frame: int, i_glass: int, i_back: int, i_canopy: int) -> None:
    """Ventana empotrada en muro paralelo a X con repisa, parteluces, vidrio y parasol."""
    s = outward_sign
    # Repisa de concreto inferior
    _bm_box(bm, bmesh_mod, mat_utils, x0 - 0.08, x1 + 0.08,
            y_wall - 0.06 * s, y_wall + 0.14 * s, z0 - 0.09, z0 + 0.02, mat_idx=i_sill)
    # Fondo interior oscuro empotrado
    _bm_box(bm, bmesh_mod, mat_utils, x0 + 0.02, x1 - 0.02,
            y_wall - 0.14 * s, y_wall - 0.09 * s, z0 + 0.02, z1 - 0.02, mat_idx=i_back)
    # Cristal reflectivo
    _bm_box(bm, bmesh_mod, mat_utils, x0 + 0.04, x1 - 0.04,
            y_wall - 0.05 * s, y_wall - 0.02 * s, z0 + 0.04, z1 - 0.04, mat_idx=i_glass)
    # Marco exterior perimetral
    fw = 0.07
    y_a, y_b = min(y_wall - 0.08 * s, y_wall + 0.05 * s), max(y_wall - 0.08 * s, y_wall + 0.05 * s)
    _bm_box(bm, bmesh_mod, mat_utils, x0, x1, y_a, y_b, z0 + 0.02, z0 + 0.02 + fw, mat_idx=i_frame)
    _bm_box(bm, bmesh_mod, mat_utils, x0, x1, y_a, y_b, z1 - fw, z1, mat_idx=i_frame)
    for k in range(bays + 1):
        xk = x0 + (x1 - x0) * (k / bays)
        hw = 0.035 if 0 < k < bays else 0.04
        _bm_box(bm, bmesh_mod, mat_utils, xk - hw, xk + hw, y_a, y_b, z0 + 0.02, z1, mat_idx=i_frame)
    # Travesano horizontal fino
    zt = z0 + 0.68 * (z1 - z0)
    _bm_box(bm, bmesh_mod, mat_utils, x0, x1, y_a, y_b, zt - 0.022, zt + 0.022, mat_idx=i_frame)
    # Parasol / visera metalica
    _bm_box(bm, bmesh_mod, mat_utils, x0 - 0.14, x1 + 0.14,
            min(y_wall, y_wall + 0.44 * s), max(y_wall, y_wall + 0.44 * s),
            z1 + 0.05, z1 + 0.13, mat_idx=i_canopy)
    for k in (0, bays):
        xk = x0 + (x1 - x0) * (k / bays)
        _bm_box(bm, bmesh_mod, mat_utils, xk - 0.025, xk + 0.025,
                min(y_wall, y_wall + 0.36 * s), max(y_wall, y_wall + 0.36 * s),
                z1 - 0.02, z1 + 0.05, mat_idx=i_frame)


def _add_window_assembly_x(bm: Any, bmesh_mod: Any, mat_utils: Any, x_wall: float, outward_sign: float,
                           y0: float, y1: float, z0: float, z1: float, bays: int,
                           i_sill: int, i_frame: int, i_glass: int, i_back: int, i_canopy: int) -> None:
    """Ventana empotrada en muro paralelo a Y con repisa, parteluces, vidrio y parasol."""
    s = outward_sign
    _bm_box(bm, bmesh_mod, mat_utils, x_wall - 0.06 * s, x_wall + 0.14 * s,
            y0 - 0.08, y1 + 0.08, z0 - 0.09, z0 + 0.02, mat_idx=i_sill)
    _bm_box(bm, bmesh_mod, mat_utils, x_wall - 0.14 * s, x_wall - 0.09 * s,
            y0 + 0.02, y1 - 0.02, z0 + 0.02, z1 - 0.02, mat_idx=i_back)
    _bm_box(bm, bmesh_mod, mat_utils, x_wall - 0.05 * s, x_wall - 0.02 * s,
            y0 + 0.04, y1 - 0.04, z0 + 0.04, z1 - 0.04, mat_idx=i_glass)
    fw = 0.07
    x_a, x_b = min(x_wall - 0.08 * s, x_wall + 0.05 * s), max(x_wall - 0.08 * s, x_wall + 0.05 * s)
    _bm_box(bm, bmesh_mod, mat_utils, x_a, x_b, y0, y1, z0 + 0.02, z0 + 0.02 + fw, mat_idx=i_frame)
    _bm_box(bm, bmesh_mod, mat_utils, x_a, x_b, y0, y1, z1 - fw, z1, mat_idx=i_frame)
    for k in range(bays + 1):
        yk = y0 + (y1 - y0) * (k / bays)
        hw = 0.035 if 0 < k < bays else 0.04
        _bm_box(bm, bmesh_mod, mat_utils, x_a, x_b, yk - hw, yk + hw, z0 + 0.02, z1, mat_idx=i_frame)
    zt = z0 + 0.68 * (z1 - z0)
    _bm_box(bm, bmesh_mod, mat_utils, x_a, x_b, y0, y1, zt - 0.022, zt + 0.022, mat_idx=i_frame)
    _bm_box(bm, bmesh_mod, mat_utils,
            min(x_wall, x_wall + 0.44 * s), max(x_wall, x_wall + 0.44 * s),
            y0 - 0.14, y1 + 0.14, z1 + 0.05, z1 + 0.13, mat_idx=i_canopy)
    for k in (0, bays):
        yk = y0 + (y1 - y0) * (k / bays)
        _bm_box(bm, bmesh_mod, mat_utils,
                min(x_wall, x_wall + 0.36 * s), max(x_wall, x_wall + 0.36 * s),
                yk - 0.025, yk + 0.025, z1 - 0.02, z1 + 0.05, mat_idx=i_frame)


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

    # Snapshots de integridad pre-edicion
    locked_before = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    mw_iuac_before = _mat_matrix_flat(root)
    mw_pistas_before = _mat_matrix_flat(pistas)
    facade_before = _facade_fingerprint(bpy, {"PA_GNB_Antena_Parabolica"})
    img_count_before = len(bpy.data.images)

    # 1. Ocultar no destructivamente objetos solicitados + placeholders
    hidden_user: list[str] = []
    for nm in USER_HIDE_OBJECTS:
        o = bpy.data.objects.get(nm)
        assert o is not None, f"Falta objeto solicitado para ocultar: {nm}"
        o.hide_render = True
        o.hide_viewport = True
        hidden_user.append(nm)

    hidden_placeholders: list[str] = []
    for nm in PLACEHOLDER_HIDE_OBJECTS:
        o = bpy.data.objects.get(nm)
        if o is not None:
            o.hide_render = True
            o.hide_viewport = True
            hidden_placeholders.append(nm)

    # 2. Idempotencia: limpiar Estac_Aux_Hero_* previos y sus mallas huerfanas
    removed_prev = 0
    for o in list(bpy.data.objects):
        if o.name.startswith(HERO_PREFIX):
            me = o.data if o.type == "MESH" else None
            bpy.data.objects.remove(o, do_unlink=True)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me, do_unlink=True)
            removed_prev += 1

    # 3. Buscar imagenes Poly Haven 2K ya empaquetadas (+0.00 MB extra)
    img_pav_diff = _find_image(bpy, ("concrete_pavement_03_diff_2k.jpg",), ("concrete_pavement_03_diff",))
    img_pav_ao = _find_image(bpy, ("concrete_pavement_03_ao_2k.jpg",), ("concrete_pavement_03_ao",))
    img_pav_rgh = _find_image(bpy, ("concrete_pavement_03_rough_2k.jpg",), ("concrete_pavement_03_rough",))
    img_pav_nor = _find_image(bpy, ("concrete_pavement_03_nor_gl_2k.jpg",), ("concrete_pavement_03_nor_gl",))

    img_w_diff = _find_image(bpy, ("concrete_wall_008_diffuse_2k.jpg", "concrete_wall_008_diff_2k.jpg"), ("concrete_wall_008_diff",))
    img_w_ao = _find_image(bpy, ("concrete_wall_008_ao_2k.jpg",), ("concrete_wall_008_ao",))
    img_w_rgh = _find_image(bpy, ("concrete_wall_008_rough_2k.jpg",), ("concrete_wall_008_rough",))
    img_w_nor = _find_image(bpy, ("concrete_wall_008_nor_gl_2k.jpg",), ("concrete_wall_008_nor_gl",))

    img_met_diff = _find_image(
        bpy,
        ("box_profile_metal_sheet_diffuse_2k.jpg", "corrugated_iron_diff_2k.jpg", "corrugated_iron_diffuse_2k.jpg"),
        ("box_profile_metal_sheet_diff", "corrugated_iron_diff"),
    )
    img_met_rgh = _find_image(
        bpy,
        ("box_profile_metal_sheet_rough_2k.jpg", "corrugated_iron_rough_2k.jpg"),
        ("box_profile_metal_sheet_rough", "corrugated_iron_rough"),
    )
    img_met_nor = _find_image(
        bpy,
        ("box_profile_metal_sheet_nor_gl_2k.jpg", "corrugated_iron_nor_gl_2k.jpg"),
        ("box_profile_metal_sheet_nor_gl", "corrugated_iron_nor_gl"),
    )

    assert img_pav_diff and img_w_diff and img_met_diff, (
        f"Faltan imagenes base empaquetadas: pav={img_pav_diff} wall={img_w_diff} met={img_met_diff}"
    )

    # Materiales PBR (+0.00 MB en texturas nuevas)
    mat_acera = _build_pbr_from_packed(
        bpy, "Mat_EstacAux_Acera_Concreto",
        diff_img=img_pav_diff, ao_img=img_pav_ao, rough_img=img_pav_rgh, nor_img=img_pav_nor,
        sat=0.45, val=1.08, rough_min=0.65, rough_max=0.90, specular=0.40,
        nor_strength=0.60, bevel_radius=0.007, noise_weather_scale=0.35, noise_weather_amt=0.14,
        concrete_joints_scale=0.455,  # ~2.20 m entre juntas
    )
    mat_brocal = _build_pbr_from_packed(
        bpy, "Mat_EstacAux_Brocal_Concreto",
        diff_img=img_pav_diff, ao_img=img_pav_ao, rough_img=img_pav_rgh, nor_img=img_pav_nor,
        sat=0.35, val=1.18, rough_min=0.62, rough_max=0.88, specular=0.42,
        nor_strength=0.50, bevel_radius=0.008, noise_weather_scale=0.60, noise_weather_amt=0.10,
    )
    mat_estuco = _build_pbr_from_packed(
        bpy, "Mat_EstacAux_Estuco_Blanco",
        diff_img=img_w_diff, ao_img=img_w_ao, rough_img=img_w_rgh, nor_img=img_w_nor,
        sat=0.22, val=1.04, tint_col=(0.76, 0.75, 0.72, 1.0), tint_fac=0.55, tint_blend="MIX",
        rough_min=0.66, rough_max=0.90, specular=0.38, nor_strength=0.48, bevel_radius=0.008,
        noise_weather_scale=0.42, noise_weather_amt=0.12,
    )
    mat_zocalo = _build_pbr_from_packed(
        bpy, "Mat_EstacAux_Zocalo_Gris",
        diff_img=img_w_diff, ao_img=img_w_ao, rough_img=img_w_rgh, nor_img=img_w_nor,
        sat=0.30, val=0.42, rough_min=0.70, rough_max=0.94, specular=0.35,
        nor_strength=0.55, bevel_radius=0.006, noise_weather_scale=0.75, noise_weather_amt=0.16,
    )
    mat_techo = _build_pbr_from_packed(
        bpy, "Mat_EstacAux_Techo_Elastomerico",
        diff_img=img_w_diff, ao_img=img_w_ao, rough_img=img_w_rgh, nor_img=img_w_nor,
        sat=0.25, val=0.82, rough_min=0.64, rough_max=0.92, specular=0.35,
        nor_strength=0.45, noise_weather_scale=0.28, noise_weather_amt=0.22,
    )
    mat_cont_oxido = _build_pbr_from_packed(
        bpy, "Mat_EstacAux_Contenedor_Oxido",
        diff_img=img_met_diff, rough_img=img_met_rgh, nor_img=img_met_nor,
        sat=0.55, val=0.95, tint_col=(0.58, 0.24, 0.11, 1.0), tint_fac=0.78, tint_blend="MULTIPLY",
        rough_min=0.45, rough_max=0.78, metallic=0.55, specular=0.50, nor_strength=0.75,
        noise_weather_scale=0.90, noise_weather_amt=0.24,
    )
    mat_cont_marco = _build_simple_mat(
        bpy, "Mat_EstacAux_Contenedor_Marco", (0.32, 0.13, 0.07, 1.0), roughness=0.52, metallic=0.65, specular=0.50
    )
    mat_interior_osc = _build_simple_mat(
        bpy, "Mat_EstacAux_Interior_Oscuro", (0.015, 0.018, 0.022, 1.0), roughness=0.95, metallic=0.0, specular=0.10
    )

    # Reutilizacion directa de materiales existentes de la escena
    mat_alum = bpy.data.materials.get("Mat_ARFF_Aluminio_Oscuro") or _build_simple_mat(
        bpy, "Mat_EstacAux_Aluminio_Oscuro_FB", (0.08, 0.09, 0.10, 1.0), roughness=0.38, metallic=0.80
    )
    mat_vidrio = bpy.data.materials.get("Vidrio_Loggia_Oscuro_Reflectivo") or _build_simple_mat(
        bpy, "Mat_EstacAux_Vidrio_FB", (0.05, 0.08, 0.12, 1.0), roughness=0.06, metallic=0.05, specular=0.9
    )
    mat_galv = bpy.data.materials.get("Mat_Cerca_Airside_Acero_Galv") or _build_simple_mat(
        bpy, "Mat_EstacAux_Acero_Galv_FB", (0.58, 0.60, 0.62, 1.0), roughness=0.36, metallic=0.88
    )
    mat_amarillo = bpy.data.materials.get("Amarillo_Brocal_Vial") or _build_simple_mat(
        bpy, "Mat_EstacAux_Amarillo_FB", (0.85, 0.62, 0.06, 1.0), roughness=0.55
    )

    bad_normals: dict[str, int] = {}
    created_objs: list[str] = []

    # --- 4A. Acera en L + patio NE de concreto gris realista (strictly <= [-79.2, -62.8] x [-129.6, -115.8]) ---
    bm_ac = bmesh.new()
    # Poligono limpio en L en sentido antihorario (normal +Z arriba)
    poly_pts = [
        (-79.00, -122.45),
        (-75.85, -122.45),
        (-75.85, -129.40),
        (-62.98, -129.40),
        (-62.98, -116.00),
        (-79.00, -116.00),
    ]
    z_bot, z_top = -0.14, 0.00
    v_bot = [bm_ac.verts.new((px, py, z_bot)) for px, py in poly_pts]
    v_top = [bm_ac.verts.new((px, py, z_top)) for px, py in poly_pts]
    n_p = len(poly_pts)
    bm_ac.faces.new(list(reversed(v_bot)))
    bm_ac.faces.new(v_top)
    for i in range(n_p):
        j = (i + 1) % n_p
        bm_ac.faces.new([v_bot[i], v_bot[j], v_top[j], v_top[i]])
    obj_ac, bt = _finalize_hero_obj(bpy, bmesh, "Estac_Aux_Hero_Acera_Concreto", bm_ac,
                                    [mat_acera], target_col, root, tile_size=2.2,
                                    strict_gate2_band=True)
    created_objs.append(obj_ac.name)
    bad_normals[obj_ac.name] = bt

    # --- 4B. Brocal perimetral biselado (ancho 0.18 m, top +0.022 m -> 22 mm sobre acera, 0 Z-fighting) ---
    bm_br = bmesh.new()
    curb_w = 0.18
    z_cb0, z_cb1 = -0.14, 0.022
    # Segmentos no solapados estrictamente dentro de [-79.2, -62.8] x [-129.6, -115.8]
    curb_segs = [
        (-79.18, -62.80, -116.00, -115.82),  # Norte
        (-62.98, -62.80, -129.40, -116.00),  # Este
        (-76.03, -62.80, -129.58, -129.40),  # Sur
        (-76.03, -75.85, -129.40, -122.45),  # Oeste ala Sur
        (-79.18, -76.03, -122.63, -122.45),  # Sur ala Norte
        (-79.18, -79.00, -122.45, -116.00),  # Oeste ala Norte
    ]
    for cx0, cx1, cy0, cy1 in curb_segs:
        _bm_box(bm_br, bmesh, mathutils, cx0, cx1, cy0, cy1, z_cb0, z_cb1, mat_idx=0, bevel_width=0.015)
    # Rampa/rebaje peatonal discreto en la esquina NE de acceso
    _bm_box(bm_br, bmesh, mathutils, -67.60, -64.40, -116.05, -115.84, -0.14, 0.008, mat_idx=0)
    obj_br, bt = _finalize_hero_obj(bpy, bmesh, "Estac_Aux_Hero_Brocal_Perimetro", bm_br,
                                    [mat_brocal], target_col, root, tile_size=2.2,
                                    strict_gate2_band=True)
    created_objs.append(obj_br.name)
    bad_normals[obj_br.name] = bt

    # --- 4C. Edificio auxiliar en L con zocalo, pilastras, gotero, parapeto, remate galv y azotea ---
    bm_ed = bmesh.new()
    # mats: 0=estuco, 1=zocalo, 2=techo, 3=galv
    wings = [
        (-78.50, -67.80, -121.80, -116.50),  # L_Norte
        (-75.20, -63.50, -129.00, -124.20),  # L_Sur
        (-70.60, -67.80, -124.20, -121.80),  # L_Enlace
    ]
    for wx0, wx1, wy0, wy1 in wings:
        # Zocalo gris inferior (sobresale 25 mm)
        _bm_box(bm_ed, bmesh, mathutils, wx0 - 0.025, wx1 + 0.025, wy0 - 0.025, wy1 + 0.025,
                0.00, 0.42, mat_idx=1)
        # Cuerpo principal de estuco blanco
        _bm_box(bm_ed, bmesh, mathutils, wx0, wx1, wy0, wy1, 0.42, 3.58, mat_idx=0, top_mat_idx=2)
        # Moldura / gotero perimetral bajo parapeto
        _bm_box(bm_ed, bmesh, mathutils, wx0 - 0.045, wx1 + 0.045, wy0 - 0.045, wy1 + 0.045,
                3.46, 3.56, mat_idx=0, bevel_width=0.01)

    # Parapeto perimetral (Z 3.58..3.96) y remate metalico galvanizado (Z 3.96..4.02)
    pt = 0.24
    # Segmentos exteriores limpios del contorno en L (sin tapar la losa interior)
    parapet_segs = [
        # L_Norte N, O, S(izq), E
        (-78.50, -67.80, -116.50 - pt, -116.50),
        (-78.50, -78.50 + pt, -121.80, -116.50),
        (-78.50, -70.60, -121.80, -121.80 + pt),
        (-67.80 - pt, -67.80, -124.20, -116.50),
        # L_Enlace O
        (-70.60, -70.60 + pt, -124.20, -121.80),
        # L_Sur N(izq), N(der), E, S, O
        (-75.20, -70.60, -124.20 - pt, -124.20),
        (-67.80, -63.50, -124.20 - pt, -124.20),
        (-63.50 - pt, -63.50, -129.00, -124.20),
        (-75.20, -63.50, -129.00, -129.00 + pt),
        (-75.20, -75.20 + pt, -129.00, -124.20),
    ]
    for px0, px1, py0, py1 in parapet_segs:
        _bm_box(bm_ed, bmesh, mathutils, px0, px1, py0, py1, 3.56, 3.96, mat_idx=0)
        _bm_box(bm_ed, bmesh, mathutils, px0 - 0.03, px1 + 0.03, py0 - 0.03, py1 + 0.03,
                3.96, 4.02, mat_idx=3, bevel_width=0.008)

    # Pilastras estructurales cada ~3.5 m en muros visibles
    for px in (-78.38, -74.95, -71.40, -67.92):
        _bm_box(bm_ed, bmesh, mathutils, px - 0.11, px + 0.11, -116.50, -116.44, 0.42, 3.46, mat_idx=0)
    for py in (-121.68, -119.15, -116.62):
        _bm_box(bm_ed, bmesh, mathutils, -67.80, -67.74, py - 0.11, py + 0.11, 0.42, 3.46, mat_idx=0)
        _bm_box(bm_ed, bmesh, mathutils, -78.56, -78.50, py - 0.11, py + 0.11, 0.42, 3.46, mat_idx=0)
    for px in (-75.08, -71.30, -67.50, -63.62):
        _bm_box(bm_ed, bmesh, mathutils, px - 0.11, px + 0.11, -129.06, -129.00, 0.42, 3.46, mat_idx=0)
    for py in (-128.88, -126.60, -124.32):
        _bm_box(bm_ed, bmesh, mathutils, -63.50, -63.44, py - 0.11, py + 0.11, 0.42, 3.46, mat_idx=0)
    # Pilastras en cara +Ly de L_Sur
    for px in (-67.68, -63.62):
        _bm_box(bm_ed, bmesh, mathutils, px - 0.11, px + 0.11, -124.20, -124.14, 0.42, 3.46, mat_idx=0)

    obj_ed, bt = _finalize_hero_obj(bpy, bmesh, "Estac_Aux_Hero_Edif_Cuerpo", bm_ed,
                                    [mat_estuco, mat_zocalo, mat_techo, mat_galv],
                                    target_col, root, tile_size=2.5)
    created_objs.append(obj_ed.name)
    bad_normals[obj_ed.name] = bt

    # --- 4D. Ventanas empotradas, puertas tecnicas, marquesina, tablero electrico y ductos ---
    bm_vp = bmesh.new()
    # mats: 0=brocal/repisa, 1=alum_osc, 2=vidrio, 3=interior_osc, 4=galv
    # Fachada Norte (+Ly = -116.5, frente a C2): 3 modulos
    _add_window_assembly_y(bm_vp, bmesh, mathutils, -76.80, -69.50, -116.50, +1.0, 1.18, 2.38, 3,
                           0, 1, 2, 3, 4)
    # Fachada Este (+Lx = -63.5, izquierda en C2): 2 modulos
    _add_window_assembly_x(bm_vp, bmesh, mathutils, -63.50, +1.0, -128.00, -125.00, 1.18, 2.38, 2,
                           0, 1, 2, 3, 4)
    # Ventana discreta en cara Sur (-Ly = -129.0) y rejilla en Oeste (-Lx = -78.5) para vistas 360/video
    _add_window_assembly_y(bm_vp, bmesh, mathutils, -71.80, -66.80, -129.00, -1.0, 1.30, 2.32, 2,
                           0, 1, 2, 3, 4)
    _bm_box(bm_vp, bmesh, mathutils, -78.56, -78.48, -120.20, -118.40, 1.50, 2.30, mat_idx=1)
    for k in range(6):
        zl = 1.58 + k * 0.12
        _bm_box(bm_vp, bmesh, mathutils, -78.58, -78.52, -120.14, -118.46, zl, zl + 0.03, mat_idx=4)

    # Doble puerta tecnica en patio NE (cara +Lx de L_Norte, x = -67.80)
    _bm_box(bm_vp, bmesh, mathutils, -67.82, -67.70, -120.26, -118.14, 0.00, 2.30, mat_idx=1)  # marco
    _bm_box(bm_vp, bmesh, mathutils, -67.76, -67.68, -120.16, -119.22, 0.02, 2.22, mat_idx=4)  # hoja 1
    _bm_box(bm_vp, bmesh, mathutils, -67.76, -67.68, -119.18, -118.24, 0.02, 2.22, mat_idx=4)  # hoja 2
    for dy_l in (-119.69, -118.71):
        _bm_box(bm_vp, bmesh, mathutils, -67.70, -67.65, dy_l - 0.30, dy_l + 0.30, 0.25, 0.65, mat_idx=1)
    # Manillas
    _bm_box(bm_vp, bmesh, mathutils, -67.68, -67.61, -119.34, -119.29, 0.96, 1.18, mat_idx=1)
    _bm_box(bm_vp, bmesh, mathutils, -67.68, -67.61, -119.11, -119.06, 0.96, 1.18, mat_idx=1)
    # Marquesina de acceso (vuelo 1.10 m) + tensores
    _bm_box(bm_vp, bmesh, mathutils, -67.80, -66.70, -120.60, -117.80, 2.38, 2.48, mat_idx=1)
    for dy_t in (-120.38, -118.02):
        _bm_cyl_axis(bm_vp, bmesh, mathutils,
                     mathutils.Vector((-67.80, dy_t, 3.05)),
                     mathutils.Vector((-66.84, dy_t, 2.48)),
                     radius=0.018, segs=8, mat_idx=4)

    # Puerta tecnica sencilla en patio NE (cara +Ly de L_Sur, y = -124.20)
    _bm_box(bm_vp, bmesh, mathutils, -66.86, -65.64, -124.22, -124.10, 0.00, 2.20, mat_idx=1)
    _bm_box(bm_vp, bmesh, mathutils, -66.76, -65.74, -124.16, -124.08, 0.02, 2.12, mat_idx=4)
    _bm_box(bm_vp, bmesh, mathutils, -66.56, -65.94, -124.10, -124.05, 0.25, 0.62, mat_idx=1)
    _bm_box(bm_vp, bmesh, mathutils, -65.90, -65.85, -124.08, -124.01, 0.95, 1.16, mat_idx=1)
    _bm_box(bm_vp, bmesh, mathutils, -67.05, -65.45, -124.20, -123.38, 2.28, 2.37, mat_idx=1)

    # Tablero electrico exterior + 2 tuberias conduit subiendo al parapeto
    _bm_box(bm_vp, bmesh, mathutils, -65.10, -64.45, -124.20, -123.92, 0.95, 1.85, mat_idx=4, bevel_width=0.01)
    _bm_box(bm_vp, bmesh, mathutils, -65.02, -64.53, -123.93, -123.90, 1.50, 1.72, mat_idx=1)
    for cx_p in (-64.88, -64.66):
        _bm_cyl_z(bm_vp, bmesh, mathutils, cx_p, -124.13, 1.85, 3.92, radius=0.028, segs=10, mat_idx=4)

    obj_vp, bt = _finalize_hero_obj(bpy, bmesh, "Estac_Aux_Hero_Ventanas_y_Puertas", bm_vp,
                                    [mat_brocal, mat_alum, mat_vidrio, mat_interior_osc, mat_galv],
                                    target_col, root, tile_size=1.8)
    created_objs.append(obj_vp.name)
    bad_normals[obj_vp.name] = bt

    # --- 4E. Equipos tecnicos de azotea (2 HVAC condensadoras, escotilla, 2 extractores, bandeja) ---
    bm_az = bmesh.new()
    # mats: 0=galv, 1=alum_osc, 2=brocal/plinto
    for ux, uy in ((-75.0, -119.2), (-68.0, -126.6)):
        # Skid/base
        _bm_box(bm_az, bmesh, mathutils, ux - 0.78, ux + 0.78, uy - 0.50, uy + 0.50, 3.58, 3.72, mat_idx=2)
        # Gabinete HVAC
        _bm_box(bm_az, bmesh, mathutils, ux - 0.68, ux + 0.68, uy - 0.42, uy + 0.42, 3.72, 4.66, mat_idx=0, bevel_width=0.02)
        # Rejilla superior de ventilador y rejillas laterales
        _bm_cyl_z(bm_az, bmesh, mathutils, ux - 0.28, uy, 4.64, 4.71, radius=0.28, segs=18, mat_idx=1)
        _bm_cyl_z(bm_az, bmesh, mathutils, ux + 0.28, uy, 4.64, 4.71, radius=0.28, segs=18, mat_idx=1)
        _bm_box(bm_az, bmesh, mathutils, ux - 0.55, ux + 0.55, uy + 0.40, uy + 0.45, 3.84, 4.50, mat_idx=1)
        _bm_box(bm_az, bmesh, mathutils, ux - 0.55, ux + 0.55, uy - 0.45, uy - 0.40, 3.84, 4.50, mat_idx=1)
        # Ducto entrando a losa
        _bm_box(bm_az, bmesh, mathutils, ux + 0.68, ux + 1.05, uy - 0.14, uy + 0.14, 3.88, 4.18, mat_idx=0)
        _bm_box(bm_az, bmesh, mathutils, ux + 0.85, ux + 1.08, uy - 0.14, uy + 0.14, 3.58, 3.92, mat_idx=0)

    # Escotilla de acceso a azotea
    _bm_box(bm_az, bmesh, mathutils, -71.05, -69.95, -119.75, -118.65, 3.58, 3.94, mat_idx=1, bevel_width=0.015)
    _bm_box(bm_az, bmesh, mathutils, -71.12, -69.88, -119.82, -118.58, 3.94, 4.02, mat_idx=0, bevel_width=0.01)

    # 2 extractores tipo hongo
    for ex, ey in ((-71.8, -127.0), (-65.5, -127.4)):
        _bm_box(bm_az, bmesh, mathutils, ex - 0.30, ex + 0.30, ey - 0.30, ey + 0.30, 3.58, 3.82, mat_idx=1)
        _bm_cyl_z(bm_az, bmesh, mathutils, ex, ey, 3.82, 3.98, radius=0.16, segs=14, mat_idx=0)
        _bm_cyl_z(bm_az, bmesh, mathutils, ex, ey, 3.98, 4.12, radius=0.38, segs=16, mat_idx=0)

    # Bandeja/ducto tecnico uniendo las alas por la cubierta
    _bm_box(bm_az, bmesh, mathutils, -69.50, -69.10, -126.60, -119.20, 3.58, 3.74, mat_idx=0)

    obj_az, bt = _finalize_hero_obj(bpy, bmesh, "Estac_Aux_Hero_Azotea_Equipos", bm_az,
                                    [mat_galv, mat_alum, mat_brocal],
                                    target_col, root, tile_size=1.5)
    created_objs.append(obj_az.name)
    bad_normals[obj_az.name] = bt

    # --- 4F. Pad de concreto del generador + 4 bolardos amarillos ---
    bm_pd = bmesh.new()
    # mats: 0=acera/concreto, 1=amarillo_bolardo, 2=alum_osc
    _bm_box(bm_pd, bmesh, mathutils, -88.40, -80.10, -116.85, -113.15, -0.14, -0.04,
            mat_idx=0, bevel_width=0.018)
    for bx, by in ((-88.20, -116.65), (-80.30, -116.65), (-88.20, -113.35), (-80.30, -113.35)):
        _bm_cyl_z(bm_pd, bmesh, mathutils, bx, by, -0.04, 0.02, radius=0.11, segs=12, mat_idx=2)
        _bm_cyl_z(bm_pd, bmesh, mathutils, bx, by, 0.02, 0.91, radius=0.078, segs=14, mat_idx=1)
        _bm_cyl_z(bm_pd, bmesh, mathutils, bx, by, 0.91, 0.96, radius=0.072, segs=14, mat_idx=2)
    obj_pd, bt = _finalize_hero_obj(bpy, bmesh, "Estac_Aux_Hero_Pad_Generador", bm_pd,
                                    [mat_acera, mat_amarillo, mat_alum],
                                    target_col, root, tile_size=2.2)
    created_objs.append(obj_pd.name)
    bad_normals[obj_pd.name] = bt

    # --- 4G. Contenedor / cabina acustica corrugada de generador diesel ---
    bm_cn = bmesh.new()
    # mats: 0=oxido_corrugado, 1=marco_oscuro, 2=alum_osc, 3=galv
    cx0, cx1, cy0, cy1, cz0, cz1 = -88.00, -80.50, -116.50, -113.50, -0.04, 2.58
    # Cuerpo interior ligeramente remetido para dar relieve real a marco y costillas
    _bm_box(bm_cn, bmesh, mathutils, cx0 + 0.08, cx1 - 0.08, cy0 + 0.06, cy1 - 0.06,
            cz0 + 0.12, cz1 - 0.10, mat_idx=0)
    # Vigas y postes de marco ISO
    pw, ph = 0.18, 0.15
    for px in (cx0, cx1 - pw):
        for py in (cy0, cy1 - pw):
            _bm_box(bm_cn, bmesh, mathutils, px, px + pw, py, py + pw, cz0, cz1, mat_idx=1)
            # Cantoneras ISO (8)
            _bm_box(bm_cn, bmesh, mathutils, px - 0.015, px + pw + 0.015, py - 0.015, py + pw + 0.015,
                    cz0, cz0 + 0.16, mat_idx=1)
            _bm_box(bm_cn, bmesh, mathutils, px - 0.015, px + pw + 0.015, py - 0.015, py + pw + 0.015,
                    cz1 - 0.16, cz1, mat_idx=1)
    # Vigas perimetrales inf/sup
    for py in (cy0, cy1 - 0.14):
        _bm_box(bm_cn, bmesh, mathutils, cx0, cx1, py, py + 0.14, cz0, cz0 + ph, mat_idx=1)
        _bm_box(bm_cn, bmesh, mathutils, cx0, cx1, py, py + 0.14, cz1 - ph, cz1, mat_idx=1)
    for px in (cx0, cx1 - 0.14):
        _bm_box(bm_cn, bmesh, mathutils, px, px + 0.14, cy0, cy1, cz0, cz0 + ph, mat_idx=1)
        _bm_box(bm_cn, bmesh, mathutils, px, px + 0.14, cy0, cy1, cz1 - ph, cz1, mat_idx=1)

    # 26 costillas corrugadas verticales en caras largas (+Ly y -Ly)
    n_ribs = 26
    x_inner0, x_inner1 = cx0 + 0.24, cx1 - 0.24
    span_x = x_inner1 - x_inner0
    rib_w = 0.095
    # Huecos de las 2 rejillas acusticas en la cara +Ly (visible desde C2)
    louver_ranges = ((-86.90, -85.15), (-82.85, -81.30))
    for i in range(n_ribs):
        rx = x_inner0 + (i + 0.5) * (span_x / n_ribs)
        # Cara -Ly (completa)
        _bm_box(bm_cn, bmesh, mathutils, rx - 0.5 * rib_w, rx + 0.5 * rib_w,
                cy0 + 0.015, cy0 + 0.065, cz0 + ph, cz1 - ph, mat_idx=0)
        # Cara +Ly (se interrumpe en las 2 rejillas acusticas)
        in_lv = any((a - 0.05) <= rx <= (b + 0.05) for a, b in louver_ranges)
        if in_lv:
            _bm_box(bm_cn, bmesh, mathutils, rx - 0.5 * rib_w, rx + 0.5 * rib_w,
                    cy1 - 0.065, cy1 - 0.015, cz0 + ph, 0.58, mat_idx=0)
            _bm_box(bm_cn, bmesh, mathutils, rx - 0.5 * rib_w, rx + 0.5 * rib_w,
                    cy1 - 0.065, cy1 - 0.015, 2.02, cz1 - ph, mat_idx=0)
        else:
            _bm_box(bm_cn, bmesh, mathutils, rx - 0.5 * rib_w, rx + 0.5 * rib_w,
                    cy1 - 0.065, cy1 - 0.015, cz0 + ph, cz1 - ph, mat_idx=0)

    # Costillas de techo (22 transversales)
    for i in range(22):
        rx = x_inner0 + (i + 0.5) * (span_x / 22)
        _bm_box(bm_cn, bmesh, mathutils, rx - 0.055, rx + 0.055, cy0 + 0.14, cy1 - 0.14,
                cz1 - 0.10, cz1 - 0.045, mat_idx=0)

    # Costillas en extremo Oeste (-Lx)
    for i in range(10):
        ry = cy0 + 0.24 + (i + 0.5) * ((cy1 - cy0 - 0.48) / 10)
        _bm_box(bm_cn, bmesh, mathutils, cx0 + 0.03, cx0 + 0.085, ry - 0.05, ry + 0.05,
                cz0 + ph, cz1 - ph, mat_idx=0)

    # 2 rejillas acusticas empotradas con lamas en +Ly
    for la, lb in louver_ranges:
        _bm_box(bm_cn, bmesh, mathutils, la, lb, cy1 - 0.085, cy1 - 0.01, 0.58, 2.02, mat_idx=2)
        for k in range(10):
            zl = 0.68 + k * 0.13
            _bm_box(bm_cn, bmesh, mathutils, la + 0.06, lb - 0.06, cy1 - 0.04, cy1 + 0.015,
                    zl, zl + 0.04, mat_idx=1)

    # Doble puerta tecnica en extremo +Lx (visible en C2) con barras galvanizadas y bisagras
    _bm_box(bm_cn, bmesh, mathutils, cx1 - 0.10, cx1 - 0.03, cy0 + 0.20, cy1 - 0.20,
            cz0 + ph, cz1 - ph, mat_idx=0)
    # Junta central y empaque oscuro
    _bm_box(bm_cn, bmesh, mathutils, cx1 - 0.05, cx1 - 0.015, 0.5 * (cy0 + cy1) - 0.03, 0.5 * (cy0 + cy1) + 0.03,
            cz0 + ph, cz1 - ph, mat_idx=2)
    for bar_y in (cy0 + 0.62, cy0 + 1.18, cy1 - 1.18, cy1 - 0.62):
        _bm_cyl_z(bm_cn, bmesh, mathutils, cx1 - 0.005, bar_y, cz0 + ph + 0.08, cz1 - ph - 0.08,
                  radius=0.022, segs=8, mat_idx=3)
        for hz in (0.48, 1.30, 2.10):
            _bm_box(bm_cn, bmesh, mathutils, cx1 - 0.03, cx1 + 0.02, bar_y - 0.04, bar_y + 0.04,
                    hz - 0.03, hz + 0.03, mat_idx=2)
    # Bisagras laterales
    for hy in (cy0 + 0.20, cy1 - 0.20):
        for hz in (0.45, 1.30, 2.12):
            _bm_box(bm_cn, bmesh, mathutils, cx1 - 0.04, cx1 + 0.02, hy - 0.04, hy + 0.04,
                    hz - 0.05, hz + 0.05, mat_idx=2)

    # Silenciador diesel + tubo de escape galvanizado + campana oscura en extremo NO del techo (sat_estac_aux_l.png)
    _bm_box(bm_cn, bmesh, mathutils, -87.85, -86.25, -116.10, -113.90, cz1 - 0.06, cz1 + 0.34,
            mat_idx=2, bevel_width=0.02)
    # Soportes del silenciador
    for sx_b in (-85.35, -84.15):
        _bm_box(bm_cn, bmesh, mathutils, sx_b - 0.06, sx_b + 0.06, -115.25, -114.75,
                cz1 - 0.06, cz1 + 0.26, mat_idx=2)
    # Cilindro silenciador
    _bm_cyl_axis(bm_cn, bmesh, mathutils,
                 mathutils.Vector((-85.65, -115.00, cz1 + 0.44)),
                 mathutils.Vector((-83.85, -115.00, cz1 + 0.44)),
                 radius=0.22, segs=18, mat_idx=3)
    # Tubo vertical + capuchon de lluvia
    _bm_cyl_z(bm_cn, bmesh, mathutils, -85.45, -115.00, cz1 + 0.62, cz1 + 1.28, radius=0.075, segs=12, mat_idx=3)
    _bm_cyl_z(bm_cn, bmesh, mathutils, -85.45, -115.00, cz1 + 1.30, cz1 + 1.34, radius=0.115, segs=12, mat_idx=2)
    # Tubo de bajada hacia techo
    _bm_cyl_z(bm_cn, bmesh, mathutils, -84.10, -115.00, cz1 - 0.05, cz1 + 0.32, radius=0.075, segs=12, mat_idx=3)

    obj_cn, bt = _finalize_hero_obj(bpy, bmesh, "Estac_Aux_Hero_Contenedor_Gen", bm_cn,
                                    [mat_cont_oxido, mat_cont_marco, mat_alum, mat_galv],
                                    target_col, root, tile_size=2.0)
    created_objs.append(obj_cn.name)
    bad_normals[obj_cn.name] = bt

    # --- 5. Aserciones post-proceso obligatorias ---
    bad_total = sum(bad_normals.values())
    assert bad_total == 0, f"TOP_NORMALS_NEG_Z: {bad_normals}"

    locked_after = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = [nm for nm in LOCKED_MATERIALS if locked_before[nm] != locked_after[nm]]
    assert not locked_diffs, f"LOCKED_MATERIALS_MODIFIED: {locked_diffs}"

    d_iuac = max((abs(a - b) for a, b in zip(mw_iuac_before or [], _mat_matrix_flat(root) or [])), default=0.0)
    d_pistas = max((abs(a - b) for a, b in zip(mw_pistas_before or [], _mat_matrix_flat(pistas) or [])), default=0.0)
    assert max(d_iuac, d_pistas) < 1e-6, f"ANCHOR_MOVED: iuac={d_iuac} pistas={d_pistas}"

    facade_after = _facade_fingerprint(bpy, {"PA_GNB_Antena_Parabolica"})
    assert facade_before == facade_after, f"FACADE_MODIFIED: {facade_before} != {facade_after}"

    for nm in USER_HIDE_OBJECTS:
        o = bpy.data.objects.get(nm)
        assert o is not None and o.hide_render is True and o.hide_viewport is True, f"NOT_HIDDEN_USER: {nm}"
    for nm in PLACEHOLDER_HIDE_OBJECTS:
        o = bpy.data.objects.get(nm)
        if o is not None:
            assert o.hide_render is True, f"NOT_HIDDEN_PH: {nm}"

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
        "hidden_user_objects": hidden_user,
        "hidden_placeholder_objects": hidden_placeholders,
        "removed_previous_hero": removed_prev,
        "created_hero_objects": created_objs,
        "collection": TARGET_COL_NAME,
        "bad_top_normals": bad_normals,
        "images_before": img_count_before,
        "images_after": img_count_after,
        "facade_except_antena_intact": True,
        "locked_materials_intact": True,
        "anchor_max_delta": max(d_iuac, d_pistas),
        "unpacked_images": 0,
        "packed_images_reused": {
            "pavement": img_pav_diff.name,
            "wall": img_w_diff.name,
            "metal": img_met_diff.name,
        },
        "isla_central_cesped_z": isla_z,
    }
    if args.report_json:
        rp = Path(args.report_json).resolve()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[C2_LOTE2] OK saved={saved.name} ({report['blend_size_mb']:.2f} MB) | created={len(created_objs)} hidden_user={hidden_user}", flush=True)
    return 0


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Lote 2 de correcciones visuales C2 en Blender 3.6.23 LTS")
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
