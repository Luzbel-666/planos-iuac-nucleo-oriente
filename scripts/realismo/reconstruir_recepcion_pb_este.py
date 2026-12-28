"""
scripts/realismo/reconstruir_recepcion_pb_este.py

Reconstrucción 1:1 renovada e idempotente de Recepción Principal PB Ala Este,
Portal enmarcado hacia Primer Pasillo y cara azul trasera del Portal Azul en
`10_MAESTRO_REALISMO_L4.blend` (coordenadas Local-B de `INT_FINAL_Edificio_IUAC_Root`).

Referencia métrica: losas de piso reales `1.00 m x 1.00 m`
(`IMG_5706.HEIC`, `IMG_5709.DNG`, `IMG20261217162649.jpg`, `IMG20261217162705.jpg`).

Uso:
  blender --background 10_MAESTRO_REALISMO_L4.blend --python-exit-code 1 \
    --python scripts/realismo/reconstruir_recepcion_pb_este.py -- \
    --output 10_MAESTRO_REALISMO_L4.blend \
    --report-json reconstruir_recepcion_report.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT_NAME = "INT_FINAL_Edificio_IUAC_Root"
COL_PB_NAME = "PB_Ala_Este_02B_Integrada"
COL_EXT_NAME = "01_Ext_Ala_Derecha_IUAC"

OBSOLETE_OBJECTS = (
    # Plafón flotante a medias, tiras cove, paneles grandes, pinspots y apliques negros
    "RecP_Plafon_Flotante",
    "RecP_Plafon_Cuello",
    "RecP_Cove_LED_Der",
    "RecP_Cove_LED_Fondo",
    "RecP_Cove_LED_Izq",
    "RecP_Panel_LED_Techo_01",
    "RecP_Panel_LED_Techo_02",
    "RecP_Panel_LED_MarcoN_01",
    "RecP_Panel_LED_MarcoS_01",
    "RecP_Panel_LED_MarcoW_01",
    "RecP_Panel_LED_MarcoE_01",
    "RecP_Panel_LED_MarcoN_02",
    "RecP_Panel_LED_MarcoS_02",
    "RecP_Panel_LED_MarcoW_02",
    "RecP_Panel_LED_MarcoE_02",
    "RecP_PinSpot_01",
    "RecP_PinSpot_02",
    "RecP_Aplique_Pared_01",
    "RecP_Aplique_Pared_02",
    "RecP_Aplique_Pared_03",
    # Techo bajo Z=3.06 m y lámparas partidas
    "Mesh_1008",
    "Mesh_1009",
    "Mesh_1010",
    "Mesh_1011",
    "Mesh_1012",
    "Mesh_1013",
    "Mesh_1014",
    "Mesh_1015",
    # Muro blanco intrusivo y tuberías/señal obsoleta en Portal Azul
    "Mesh_56",
    "Mesh_57",
    "IUAC_Pasaje_Tuberias_Techo",
    "Int1_HallPB_Senal_Evac",
    # Paneles beige lisos antiguos de pared Norte
    "RecP_Estuco_Der_Fondo",
    "RecP_Estuco_Der_Panel_01",
    "RecP_Estuco_Der_Panel_02",
    "RecP_Estuco_Der_Panel_03",
    "RecP_Rodapie_Der",
    # Luces antiguas de luminarias eliminadas
    "RecP_Luz_Cove_Der",
    "RecP_Luz_Cove_Fondo",
    "RecP_Luz_Cove_Izq",
    "RecP_Luz_Techo_01",
    "RecP_Luz_Techo_02",
    "RecP_Luz_PinSpot_01",
    "RecP_Luz_PinSpot_02",
    "RecP_Spot_Aplique_01",
    "RecP_Spot_Aplique_02",
    "RecP_Spot_Aplique_03",
    "RecP_Luz_Rebote_Techo",
    "Luz_Recepcion",
)


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True)
    ap.add_argument("--report-json", required=True)
    return ap.parse_args(argv)


def _principled(mat: bpy.types.Material) -> bpy.types.Node:
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    bsdf = mat.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
    out = next((n for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if out is None:
        out = mat.node_tree.nodes.new("ShaderNodeOutputMaterial")
    mat.node_tree.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return bsdf


def _set_input(node: bpy.types.Node, names: tuple[str, ...], val: Any) -> None:
    for nm in names:
        sock = node.inputs.get(nm)
        if sock is not None:
            sock.default_value = val
            return


def _remove_obj(ob: bpy.types.Object | None) -> bool:
    if ob is None:
        return False
    data = ob.data
    otype = ob.type
    bpy.data.objects.remove(ob, do_unlink=True)
    if data is not None and data.users == 0:
        if otype == "MESH":
            bpy.data.meshes.remove(data)
        elif otype == "LIGHT":
            bpy.data.lights.remove(data)
    return True


def _link_to_col_root(ob: bpy.types.Object, col: bpy.types.Collection, root: bpy.types.Object) -> None:
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    col.objects.link(ob)
    ob.parent = root
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.location = (0.0, 0.0, 0.0)
    ob.rotation_euler = (0.0, 0.0, 0.0)
    ob.scale = (1.0, 1.0, 1.0)


def _bbox_root(ob: bpy.types.Object, inv_root: Matrix) -> tuple[float, float, float, float, float, float]:
    mw = ob.matrix_world
    pts = [inv_root @ (mw @ Vector(c)) for c in ob.bound_box]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def _ensure_evaluated_mesh_bbox_root(ob: bpy.types.Object, inv_root: Matrix) -> tuple[float, float, float, float, float, float]:
    bpy.context.view_layer.update()
    mw = ob.matrix_world
    if ob.type == "MESH" and ob.data and len(ob.data.vertices) > 0:
        pts = [inv_root @ (mw @ v.co) for v in ob.data.vertices]
        xs = [p.x for p in pts]
        ys = [p.y for p in pts]
        zs = [p.z for p in pts]
        return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))
    return _bbox_root(ob, inv_root)


def _apply_box_uv(bm: bmesh.types.BMesh, uv_scale: float = 1.0) -> None:
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x, co.y
            elif ax >= ay:
                u, v = co.y, co.z
            else:
                u, v = co.x, co.z
            loop[uv_layer].uv = (u / uv_scale, v / uv_scale)


def _add_box_to_bm(
    bm: bmesh.types.BMesh,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat_idx: int = 0,
    face_mats: dict[str, int] | None = None,
) -> list[bmesh.types.BMFace]:
    """Crea caja eje-alineada en coordenadas Local-B con normales hacia afuera."""
    v000 = bm.verts.new((x0, y0, z0))
    v100 = bm.verts.new((x1, y0, z0))
    v110 = bm.verts.new((x1, y1, z0))
    v010 = bm.verts.new((x0, y1, z0))
    v001 = bm.verts.new((x0, y0, z1))
    v101 = bm.verts.new((x1, y0, z1))
    v111 = bm.verts.new((x1, y1, z1))
    v011 = bm.verts.new((x0, y1, z1))
    specs = (
        ("bot", (v000, v010, v110, v100)),
        ("top", (v001, v101, v111, v011)),
        ("south", (v000, v100, v101, v001)),  # -Y
        ("north", (v110, v010, v011, v111)),  # +Y
        ("west", (v010, v000, v001, v011)),   # -X
        ("east", (v100, v110, v111, v101)),   # +X
    )
    faces = []
    for key, verts in specs:
        f = bm.faces.new(verts)
        f.material_index = face_mats.get(key, mat_idx) if face_mats else mat_idx
        faces.append(f)
    return faces


def _finalize_mesh_obj(
    name: str,
    bm: bmesh.types.BMesh,
    materials: list[bpy.types.Material],
    col: bpy.types.Collection,
    root: bpy.types.Object,
    uv_scale: float = 1.0,
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _apply_box_uv(bm, uv_scale=uv_scale)
    me = bpy.data.meshes.new(name)
    # Blender 3.6: asignar slots ANTES de bm.to_mesh() para preservar material_index!
    for m in materials:
        me.materials.append(m)
    bm.to_mesh(me)
    bm.free()
    me.update()
    ob = bpy.data.objects.new(name, me)
    _link_to_col_root(ob, col, root)
    return ob


def _create_box_obj(
    name: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    materials: list[bpy.types.Material],
    col: bpy.types.Collection,
    root: bpy.types.Object,
    mat_idx: int = 0,
    face_mats: dict[str, int] | None = None,
    uv_scale: float = 1.0,
) -> bpy.types.Object:
    bm = bmesh.new()
    _add_box_to_bm(bm, x0, x1, y0, y1, z0, z1, mat_idx=mat_idx, face_mats=face_mats)
    return _finalize_mesh_obj(name, bm, materials, col, root, uv_scale=uv_scale)


def _replace_obj_box_local_b(
    ob: bpy.types.Object,
    root: bpy.types.Object,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    uv_scale: float = 1.0,
    override_mat: bpy.types.Material | None = None,
) -> None:
    """Reemplaza la geometría de un objeto existente en Local-B preservando su padre/colección."""
    bpy.context.view_layer.update()
    mw_inv = ob.matrix_world.inverted()
    mw_root = root.matrix_world
    mat_r_to_l = mw_inv @ mw_root

    # Preservar slots existentes si no se pide reemplazo explícito
    saved_mats = [override_mat] if override_mat is not None else [m for m in ob.data.materials]
    bm = bmesh.new()
    _add_box_to_bm(bm, x0, x1, y0, y1, z0, z1, mat_idx=0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _apply_box_uv(bm, uv_scale=uv_scale)
    # Llevar vértices desde Local-B al espacio local del objeto existente
    for v in bm.verts:
        v.co = mat_r_to_l @ v.co
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob.data.materials.clear()
    for m in saved_mats:
        if m is not None:
            ob.data.materials.append(m)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def _transform_obj_verts_root(
    ob: bpy.types.Object,
    root: bpy.types.Object,
    fn: Any,
) -> int:
    bpy.context.view_layer.update()
    mw_inv = ob.matrix_world.inverted()
    mw_root = root.matrix_world
    r_to_l = mw_inv @ mw_root
    l_to_r = mw_root.inverted() @ ob.matrix_world
    moved = 0
    for v in ob.data.vertices:
        pb = l_to_r @ v.co
        nb = fn(pb)
        if nb is not None and (nb - pb).length > 1e-6:
            v.co = r_to_l @ nb
            moved += 1
    if moved:
        ob.data.update()
    return moved


def _shift_obj_world_by_root_delta(ob: bpy.types.Object, root: bpy.types.Object, dx: float, dy: float, dz: float) -> None:
    bpy.context.view_layer.update()
    delta_w = root.matrix_world.to_3x3() @ Vector((dx, dy, dz))
    mw = ob.matrix_world.copy()
    mw.translation += delta_w
    ob.matrix_world = mw
    bpy.context.view_layer.update()


def _set_obj_pos_local_b(ob: bpy.types.Object, root: bpy.types.Object, pos_b: tuple[float, float, float]) -> None:
    bpy.context.view_layer.update()
    cur_b = root.matrix_world.inverted() @ ob.matrix_world.translation
    _shift_obj_world_by_root_delta(ob, root, pos_b[0] - cur_b.x, pos_b[1] - cur_b.y, pos_b[2] - cur_b.z)


def _create_materials() -> dict[str, bpy.types.Material]:
    def get_existing(nm: str, fallback: str | None = None) -> bpy.types.Material:
        m = bpy.data.materials.get(nm)
        if m is not None:
            return m
        if fallback:
            m2 = bpy.data.materials.get(fallback)
            if m2 is not None:
                return m2
        raise RuntimeError(f"Missing required material: {nm}")

    # 1. Estuco pedroso renovado (marfil cálido limpio + grano fino de granito proyectado)
    m_stucco = bpy.data.materials.get("PB_RecP_Estuco_Pedroso_Renovado")
    if m_stucco is None:
        m_stucco = bpy.data.materials.new("PB_RecP_Estuco_Pedroso_Renovado")
    m_stucco.use_nodes = True
    nt = m_stucco.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (440, 0)
    _set_input(bsdf, ("Roughness",), 0.78)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.24)

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-860, 0)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-660, 0)
    mapping.inputs["Scale"].default_value = (1.6, 1.6, 1.6)
    nt.links.new(tex_coord.outputs["UV"], mapping.inputs["Vector"])

    # Buscar texturas Stucco Wall V3 empaquetadas (misma familia de grano real que la fachada)
    img_diff = bpy.data.images.get("Stucco Wall V3_diffuseOriginal.jpg.001") or bpy.data.images.get("Stucco Wall V3_diffuseOriginal.jpg")
    img_norm = bpy.data.images.get("Stucco Wall V3_normal.jpg")

    # Micro-relieve pedroso procedural para asegurar textura nítida 1:1
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.location = (-400, -260)
    vor.inputs["Scale"].default_value = 130.0
    nt.links.new(mapping.outputs["Vector"], vor.inputs["Vector"])

    noi = nt.nodes.new("ShaderNodeTexNoise")
    noi.location = (-400, -480)
    noi.inputs["Scale"].default_value = 48.0
    noi.inputs["Detail"].default_value = 8.0
    noi.inputs["Roughness"].default_value = 0.68
    nt.links.new(mapping.outputs["Vector"], noi.inputs["Vector"])

    mix_h = nt.nodes.new("ShaderNodeMixRGB")
    mix_h.location = (-160, -340)
    mix_h.inputs["Fac"].default_value = 0.48
    nt.links.new(vor.outputs["Distance"], mix_h.inputs["Color1"])
    nt.links.new(noi.outputs["Fac"], mix_h.inputs["Color2"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.location = (-140, 260)
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.35

    if img_diff is not None:
        t_diff = nt.nodes.new("ShaderNodeTexImage")
        t_diff.location = (-420, 120)
        t_diff.image = img_diff
        nt.links.new(mapping.outputs["Vector"], t_diff.inputs["Vector"])
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.location = (-160, 120)
        hsv.inputs["Saturation"].default_value = 0.25
        hsv.inputs["Value"].default_value = 1.08
        nt.links.new(t_diff.outputs["Color"], hsv.inputs["Color"])
        tint = nt.nodes.new("ShaderNodeMixRGB")
        tint.blend_type = "MIX"
        tint.location = (40, 120)
        tint.inputs["Fac"].default_value = 0.62
        tint.inputs["Color2"].default_value = (0.83, 0.80, 0.74, 1.0)
        nt.links.new(hsv.outputs["Color"], tint.inputs["Color1"])
        raw_base = tint.outputs["Color"]
    else:
        tint = nt.nodes.new("ShaderNodeMixRGB")
        tint.location = (40, 120)
        tint.inputs["Fac"].default_value = 0.14
        tint.inputs["Color1"].default_value = (0.84, 0.81, 0.75, 1.0)
        tint.inputs["Color2"].default_value = (0.72, 0.69, 0.63, 1.0)
        nt.links.new(mix_h.outputs["Color"], tint.inputs["Fac"])
        raw_base = tint.outputs["Color"]

    speck = nt.nodes.new("ShaderNodeMixRGB")
    speck.blend_type = "MULTIPLY"
    speck.location = (140, 120)
    speck.inputs["Fac"].default_value = 0.20
    nt.links.new(raw_base, speck.inputs["Color1"])
    ramp_sp = nt.nodes.new("ShaderNodeValToRGB")
    ramp_sp.location = (-20, -190)
    ramp_sp.color_ramp.elements[0].position = 0.15
    ramp_sp.color_ramp.elements[0].color = (0.72, 0.69, 0.63, 1.0)
    ramp_sp.color_ramp.elements[1].position = 0.85
    ramp_sp.color_ramp.elements[1].color = (1.0, 0.99, 0.96, 1.0)
    nt.links.new(mix_h.outputs["Color"], ramp_sp.inputs["Fac"])
    nt.links.new(ramp_sp.outputs["Color"], speck.inputs["Color2"])
    base_out = speck.outputs["Color"]

    ao_mul = nt.nodes.new("ShaderNodeMixRGB")
    ao_mul.blend_type = "MULTIPLY"
    ao_mul.location = (280, 140)
    ao_mul.inputs["Fac"].default_value = 0.35
    nt.links.new(base_out, ao_mul.inputs["Color1"])
    nt.links.new(ao.outputs["AO"], ao_mul.inputs["Color2"])
    nt.links.new(ao_mul.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (180, -280)
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 0.010
    nt.links.new(mix_h.outputs["Color"], bump.inputs["Height"])

    if img_norm is not None:
        t_norm = nt.nodes.new("ShaderNodeTexImage")
        t_norm.location = (-420, -60)
        t_norm.image = img_norm
        nt.links.new(mapping.outputs["Vector"], t_norm.inputs["Vector"])
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-60, -80)
        nmap.inputs["Strength"].default_value = 1.25
        nt.links.new(t_norm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bump.inputs["Normal"])

    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # 2. Entrecalle sombra piedra
    m_joint = bpy.data.materials.get("PB_RecP_Entrecalle_Sombra") or bpy.data.materials.new("PB_RecP_Entrecalle_Sombra")
    m_joint.use_nodes = True
    bsdf_j = _principled(m_joint)
    _set_input(bsdf_j, ("Base Color",), (0.56, 0.54, 0.49, 1.0))
    _set_input(bsdf_j, ("Roughness",), 0.85)
    _set_input(bsdf_j, ("Metallic",), 0.0)

    # 3. LED suave mesón (sin quemar laca blanca)
    m_led_desk = bpy.data.materials.get("PB_RecP_LED_Meson_Suave") or bpy.data.materials.new("PB_RecP_LED_Meson_Suave")
    m_led_desk.use_nodes = True
    bsdf_ld = _principled(m_led_desk)
    _set_input(bsdf_ld, ("Base Color",), (1.0, 0.78, 0.50, 1.0))
    _set_input(bsdf_ld, ("Emission Color", "Emission"), (1.0, 0.74, 0.44, 1.0))
    _set_input(bsdf_ld, ("Emission Strength",), 3.0)
    _set_input(bsdf_ld, ("Roughness",), 0.25)

    # 4. Downlight circular empotrado 3600K
    m_dl = bpy.data.materials.get("PB_RecP_Downlight_LED") or bpy.data.materials.new("PB_RecP_Downlight_LED")
    m_dl.use_nodes = True
    bsdf_dl = _principled(m_dl)
    _set_input(bsdf_dl, ("Base Color",), (1.0, 0.93, 0.82, 1.0))
    _set_input(bsdf_dl, ("Emission Color", "Emission"), (1.0, 0.90, 0.76, 1.0))
    _set_input(bsdf_dl, ("Emission Strength",), 9.0)
    _set_input(bsdf_dl, ("Roughness",), 0.18)

    # 5. Gabinete rojo contra incendio
    m_red = bpy.data.materials.get("PB_RecP_Gabinete_Rojo") or bpy.data.materials.new("PB_RecP_Gabinete_Rojo")
    m_red.use_nodes = True
    bsdf_r = _principled(m_red)
    _set_input(bsdf_r, ("Base Color",), (0.52, 0.03, 0.03, 1.0))
    _set_input(bsdf_r, ("Roughness",), 0.35)
    _set_input(bsdf_r, ("Metallic",), 0.25)

    # 6. Vidrio oscuro gabinete incendio / manilla
    m_glass = get_existing("Vidrio_Loggia_Oscuro_Reflectivo", "Aluminio_Anodizado_Negro")
    m_metal = get_existing("Aluminio_Asta_Plata", "Metal.007")

    return {
        "stucco": m_stucco,
        "joint": m_joint,
        "led_desk": m_led_desk,
        "downlight": m_dl,
        "red": m_red,
        "glass": m_glass,
        "metal": m_metal,
        "ceil": get_existing("RecP_Techo_Blanco_Mate.002", "Plafon_Blanco_Mate"),
        "white_lacquer": get_existing("RecP_Laca_Blanca_Mate", "Pared_Pintura_Blanca_Cepillada.002"),
        "white_hall": get_existing("Pared_Pintura_Blanca_Cepillada.002", "RecP_Laca_Blanca_Mate"),
        "oak": get_existing("RecP_Roble_Natural"),
        "concrete_panel": get_existing("RecP_Concreto_Panel"),
        "concrete_joint": get_existing("RecP_Concreto_Junta", "RecP_Concreto_Panel"),
        "blue": get_existing("Pared_Estuco_Azul_Aviacion"),
        "base_black": get_existing("Material_40", "RecP_Metal_Negro_Mate"),
    }


def _create_downlights_mesh(
    name: str,
    centers_xy: list[tuple[float, float]],
    z_ceil: float,
    m_bezel: bpy.types.Material,
    m_lens: bpy.types.Material,
    col: bpy.types.Collection,
    root: bpy.types.Object,
) -> bpy.types.Object:
    bm = bmesh.new()
    segs = 24
    r_outer = 0.095
    r_inner = 0.075
    z_bot = z_ceil - 0.008
    z_top = z_ceil + 0.004

    for cx, cy in centers_xy:
        ring_out_b = []
        ring_out_t = []
        ring_in_b = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            ca, sa = math.cos(a), math.sin(a)
            ring_out_b.append(bm.verts.new((cx + r_outer * ca, cy + r_outer * sa, z_bot)))
            ring_out_t.append(bm.verts.new((cx + r_outer * ca, cy + r_outer * sa, z_top)))
            ring_in_b.append(bm.verts.new((cx + r_inner * ca, cy + r_inner * sa, z_bot)))
        for i in range(segs):
            j = (i + 1) % segs
            f_side = bm.faces.new((ring_out_b[i], ring_out_b[j], ring_out_t[j], ring_out_t[i]))
            f_side.material_index = 0
            f_rim = bm.faces.new((ring_out_b[i], ring_in_b[i], ring_in_b[j], ring_out_b[j]))
            f_rim.material_index = 0
        f_lens = bm.faces.new(ring_in_b[::-1])
        f_lens.material_index = 1

    return _finalize_mesh_obj(name, bm, [m_bezel, m_lens], col, root, uv_scale=0.5)


def _create_area_light(
    name: str,
    pos_b: tuple[float, float, float],
    target_b: tuple[float, float, float] | None,
    size_x: float,
    size_y: float,
    energy: float,
    color: tuple[float, float, float],
    col: bpy.types.Collection,
    root: bpy.types.Object,
) -> bpy.types.Object:
    ldata = bpy.data.lights.new(name, type="AREA")
    ldata.shape = "RECTANGLE"
    ldata.size = size_x
    ldata.size_y = size_y
    ldata.energy = energy
    ldata.color = color
    ob = bpy.data.objects.new(name, ldata)
    col.objects.link(ob)
    ob.parent = root
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.location = Vector(pos_b)
    if target_b is not None:
        d = (Vector(target_b) - Vector(pos_b)).normalized()
        ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    else:
        ob.rotation_euler = (0.0, 0.0, 0.0)
    ob.scale = (1.0, 1.0, 1.0)
    return ob


def main() -> int:
    args = _parse_args()
    out_path = Path(args.output).resolve()
    report_path = Path(args.report_json).resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)

    root = bpy.data.objects.get(ROOT_NAME)
    col_pb = bpy.data.collections.get(COL_PB_NAME)
    col_ext = bpy.data.collections.get(COL_EXT_NAME)
    assert root is not None, f"Missing {ROOT_NAME}"
    assert col_pb is not None, f"Missing {COL_PB_NAME}"
    assert col_ext is not None, f"Missing {COL_EXT_NAME}"

    inv_root = root.matrix_world.inverted()
    report: dict[str, Any] = {"removed_prev_pb_recp": [], "removed_obsolete": [], "modified": [], "created": []}

    # 1.1 Limpieza idempotente
    for ob in list(bpy.data.objects):
        if ob.name.startswith("PB_RecP_"):
            nm = ob.name
            _remove_obj(ob)
            report["removed_prev_pb_recp"].append(nm)
    for nm in OBSOLETE_OBJECTS:
        ob = bpy.data.objects.get(nm)
        if _remove_obj(ob):
            report["removed_obsolete"].append(nm)

    # 1.2 Materiales
    mats = _create_materials()
    # Verificar que Mesh_5 (piso) tenga UV exacto de 1.00 m x 1.00 m
    m5 = bpy.data.objects.get("Mesh_5")
    assert m5 is not None and m5.type == "MESH", "Missing Mesh_5"
    uv_layer = m5.data.uv_layers.active
    assert uv_layer is not None, "Mesh_5 has no active UV layer"
    bpy.context.view_layer.update()
    for poly in m5.data.polygons:
        for li in poly.loop_indices:
            vi = m5.data.loops[li].vertex_index
            pb = inv_root @ (m5.matrix_world @ m5.data.vertices[vi].co)
            uv_layer.data[li].uv = (pb.x - 3.44, pb.y - 0.58)
    m5.data.update()
    report["modified"].append("Mesh_5_UV_1x1m")

    # 1.4 Corrección de techo alto Z=3.68 m y trasera azul en Portal Azul
    # Corte booleano idempotente en PB_Losa_Cubierta_Principal (Z[3.45,3.75]) sobre Recepción + Pasaje Azul
    losa_pr = bpy.data.objects.get("PB_Losa_Cubierta_Principal")
    assert losa_pr is not None and losa_pr.type == "MESH", "Missing PB_Losa_Cubierta_Principal"
    cutter = _create_box_obj(
        "PB_RecP_Tmp_Losa_Cutter",
        -0.01, 12.14, 0.44, 5.00, 3.35, 3.85,
        [], col_ext, root, uv_scale=1.0,
    )
    try:
        mod = losa_pr.modifiers.new(name="PB_RecP_Cut_Tmp", type="BOOLEAN")
        mod.operation = "DIFFERENCE"
        mod.solver = "EXACT"
        mod.object = cutter
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        eval_obj = losa_pr.evaluated_get(deps)
        new_me = bpy.data.meshes.new_from_object(eval_obj)
        old_me = losa_pr.data
        losa_pr.modifiers.remove(mod)
        losa_pr.data = new_me
        new_me.name = old_me.name + "_tmp"
        if old_me.users == 0:
            bpy.data.meshes.remove(old_me)
        new_me.name = "PB_Losa_Cubierta_Principal"
        report["modified"].append("PB_Losa_Cubierta_Principal_cut_RecP_Pasaje")
    finally:
        _remove_obj(cutter)
    bpy.context.view_layer.update()

    loggia_pl = bpy.data.objects.get("IUAC_Loggia_Plafon")
    assert loggia_pl is not None, "Missing IUAC_Loggia_Plafon"
    _transform_obj_verts_root(
        loggia_pl, root,
        lambda p: Vector((p.x, 0.44, p.z)) if p.y > 0.44 else None,
    )
    report["modified"].append("IUAC_Loggia_Plafon_trimmed_Y044")

    pas_pl = bpy.data.objects.get("IUAC_Pasaje_Plafon_Fondo")
    assert pas_pl is not None, "Missing IUAC_Pasaje_Plafon_Fondo"
    _replace_obj_box_local_b(pas_pl, root, -0.02, 3.52, 0.44, 4.30, 3.68, 3.74, uv_scale=1.0)
    report["modified"].append("IUAC_Pasaje_Plafon_Fondo_raised_Z368")

    pas_fondo = bpy.data.objects.get("IUAC_Pasaje_Fondo_Muro")
    assert pas_fondo is not None, "Missing IUAC_Pasaje_Fondo_Muro"
    _transform_obj_verts_root(
        pas_fondo, root,
        lambda p: Vector((p.x, p.y, 3.72)) if p.z > 2.0 else None,
    )
    report["modified"].append("IUAC_Pasaje_Fondo_Muro_raised_Z372")

    pas_muro_e = bpy.data.objects.get("IUAC_Pasaje_Muro_Este")
    assert pas_muro_e is not None, "Missing IUAC_Pasaje_Muro_Este"
    pas_muro_e.hide_viewport = False
    pas_muro_e.hide_render = False
    _replace_obj_box_local_b(pas_muro_e, root, 3.40, 3.52, 0.45, 4.30, 0.00, 2.75, uv_scale=1.0)
    report["modified"].append("IUAC_Pasaje_Muro_Este_Z275_blue")

    _create_box_obj(
        "PB_RecP_Pasaje_Dintel_Sur_Azul",
        -0.02, 3.54, 0.35, 0.45, 2.85, 3.72,
        [mats["blue"]], col_ext, root, uv_scale=1.0,
    )
    _create_box_obj(
        "PB_RecP_Trasera_Azul_Esquina_NE",
        3.40, 3.52, 4.10, 4.88, 0.00, 3.72,
        [mats["blue"]], col_ext, root, uv_scale=1.0,
    )
    _create_box_obj(
        "PB_RecP_Techo_Alto",
        3.48, 12.18, 0.44, 5.02, 3.68, 3.74,
        [mats["ceil"]], col_pb, root, uv_scale=1.0,
    )
    dl_centers = [
        (x, y)
        for x in (4.65, 6.55, 8.95, 10.95)
        for y in (1.85, 3.55)
    ]
    _create_downlights_mesh(
        "PB_RecP_Downlights_Techo",
        dl_centers, 3.68, mats["ceil"], mats["downlight"], col_pb, root,
    )

    # 1.5 Pared Izquierda (Sur Interior) y Ventanales
    for ant_nm in ("IUAC_Loggia_Antepecho_Izq", "IUAC_Loggia_Antepecho_Der"):
        ant = bpy.data.objects.get(ant_nm)
        if ant is not None:
            _transform_obj_verts_root(
                ant, root,
                lambda p: Vector((p.x, 0.44, p.z)) if p.y > 0.44 else None,
            )
            report["modified"].append(f"{ant_nm}_trimmed_Y044")

    # Antepechos interiores renovados + repisa superior + rodapié blanco
    _create_box_obj(
        "PB_RecP_Antepecho_Int_O",
        3.56, 7.40, 0.44, 0.60, 0.00, 0.48,
        [mats["stucco"]], col_pb, root, uv_scale=1.0,
    )
    _create_box_obj(
        "PB_RecP_Antepecho_Repisa_O",
        3.56, 7.40, 0.44, 0.612, 0.46, 0.492,
        [mats["white_lacquer"]], col_pb, root, uv_scale=1.0,
    )
    _create_box_obj(
        "PB_RecP_Rodapie_Sur_O",
        3.56, 7.40, 0.60, 0.612, 0.00, 0.10,
        [mats["white_lacquer"]], col_pb, root, uv_scale=1.0,
    )

    _create_box_obj(
        "PB_RecP_Antepecho_Int_E",
        9.80, 12.12, 0.44, 0.60, 0.00, 0.48,
        [mats["stucco"]], col_pb, root, uv_scale=1.0,
    )
    _create_box_obj(
        "PB_RecP_Antepecho_Repisa_E",
        9.80, 12.12, 0.44, 0.612, 0.46, 0.492,
        [mats["white_lacquer"]], col_pb, root, uv_scale=1.0,
    )
    _create_box_obj(
        "PB_RecP_Rodapie_Sur_E",
        9.80, 12.12, 0.60, 0.612, 0.00, 0.10,
        [mats["white_lacquer"]], col_pb, root, uv_scale=1.0,
    )

    # Faja/viga superior pedrosa + jambas laterales Sur
    _create_box_obj(
        "PB_RecP_Faja_Sur_Sup",
        3.52, 12.14, 0.44, 0.62, 2.84, 3.70,
        [mats["stucco"]], col_pb, root, uv_scale=1.0,
    )
    _create_box_obj(
        "PB_RecP_Jamba_Sur_O",
        3.52, 3.63, 0.45, 0.60, 0.48, 2.85,
        [mats["stucco"]], col_pb, root, uv_scale=1.0,
    )
    _create_box_obj(
        "PB_RecP_Jamba_Sur_E",
        12.02, 12.12, 0.45, 0.60, 0.48, 2.85,
        [mats["stucco"]], col_pb, root, uv_scale=1.0,
    )

    # Afinar parteluz central negro en ventanales izquierdo y derecho (junta silicón 6 mm)
    v_izq = bpy.data.objects.get("IUAC_Ventanal_Izq_Marco")
    if v_izq is not None:
        _transform_obj_verts_root(
            v_izq, root,
            lambda p: Vector((5.497 if p.x < 5.50 else 5.503, p.y, p.z)) if 5.47 <= p.x <= 5.53 else None,
        )
        report["modified"].append("IUAC_Ventanal_Izq_Marco_slim_mullion")
    v_der = bpy.data.objects.get("IUAC_Ventanal_Der_Marco")
    if v_der is not None:
        _transform_obj_verts_root(
            v_der, root,
            lambda p: Vector((11.597 if p.x < 11.60 else 11.603, p.y, p.z)) if 11.57 <= p.x <= 11.63 else None,
        )
        report["modified"].append("IUAC_Ventanal_Der_Marco_slim_mullion")

    # 1.6 Muro Norte, Portal blanco enmarcado a Primer Pasillo y Muro Este
    for nm in ("Mesh_128", "Mesh_130"):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            _transform_obj_verts_root(
                ob, root,
                lambda p: Vector((p.x, p.y, 3.70)) if p.z > 3.0 else None,
            )
            report["modified"].append(f"{nm}_raised_Z370")
    for nm in ("Mesh_129", "Mesh_131"):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            ob.hide_viewport = True
            ob.hide_render = True
            report["modified"].append(f"{nm}_hidden_replaced_by_recp_base")

    # Muro Norte: estuco pedroso hacia Recepción (-Y), blanco liso hacia Primer Pasillo (+Y)
    bm_n = bmesh.new()
    fm_norte = {"north": 1}
    _add_box_to_bm(bm_n, 3.52, 7.45, 4.84, 5.02, 0.00, 3.70, mat_idx=0, face_mats=fm_norte)
    _add_box_to_bm(bm_n, 7.45, 10.40, 4.84, 5.02, 2.55, 3.70, mat_idx=0, face_mats=fm_norte)
    _add_box_to_bm(bm_n, 10.40, 12.12, 4.84, 5.02, 0.00, 3.70, mat_idx=0, face_mats=fm_norte)
    _finalize_mesh_obj("PB_RecP_Muro_Norte", bm_n, [mats["stucco"], mats["white_hall"]], col_pb, root, uv_scale=1.0)

    # Entrecalles horizontales muro Norte (respetando el vano X[7.45,10.40] en Z=1.39)
    bm_en = bmesh.new()
    _add_box_to_bm(bm_en, 3.52, 7.39, 4.832, 4.842, 1.385, 1.402, mat_idx=0)
    _add_box_to_bm(bm_en, 10.46, 12.10, 4.832, 4.842, 1.385, 1.402, mat_idx=0)
    _add_box_to_bm(bm_en, 3.52, 12.10, 4.832, 4.842, 2.835, 2.852, mat_idx=0)
    _finalize_mesh_obj("PB_RecP_Entrecalles_Norte", bm_en, [mats["joint"]], col_pb, root, uv_scale=1.0)

    # Rodapiés blancos lado Recepción (-Y) y rodapiés negros lado Primer Pasillo (+Y)
    bm_rn = bmesh.new()
    _add_box_to_bm(bm_rn, 3.52, 7.39, 4.828, 4.842, 0.00, 0.10, mat_idx=0)
    _add_box_to_bm(bm_rn, 10.46, 12.10, 4.828, 4.842, 0.00, 0.10, mat_idx=0)
    _add_box_to_bm(bm_rn, 7.01, 7.39, 5.018, 5.032, 0.00, 0.09, mat_idx=1)
    _add_box_to_bm(bm_rn, 10.46, 10.86, 5.018, 5.032, 0.00, 0.09, mat_idx=1)
    _finalize_mesh_obj("PB_RecP_Rodapie_Norte", bm_rn, [mats["white_lacquer"], mats["base_black"]], col_pb, root, uv_scale=1.0)

    # Portal blanco enmarcado (X[7.45,10.40], Z[0.00,2.55], fiel a IMG_5709.DNG)
    bm_pm = bmesh.new()
    _add_box_to_bm(bm_pm, 7.39, 7.47, 4.82, 5.05, 0.10, 2.61, mat_idx=0)
    _add_box_to_bm(bm_pm, 10.38, 10.46, 4.82, 5.05, 0.10, 2.61, mat_idx=0)
    _add_box_to_bm(bm_pm, 7.39, 10.46, 4.82, 5.05, 2.53, 2.61, mat_idx=0)
    _finalize_mesh_obj("PB_RecP_Portal_Marco_Blanco", bm_pm, [mats["white_lacquer"]], col_pb, root, uv_scale=1.0)

    bm_pz = bmesh.new()
    _add_box_to_bm(bm_pz, 7.388, 7.472, 4.818, 5.052, 0.00, 0.10, mat_idx=0)
    _add_box_to_bm(bm_pz, 10.378, 10.462, 4.818, 5.052, 0.00, 0.10, mat_idx=0)
    _finalize_mesh_obj("PB_RecP_Portal_Zocalo_Negro", bm_pz, [mats["base_black"]], col_pb, root, uv_scale=1.0)

    # Muro Este renovado + entrecalles + rodapié blanco
    _create_box_obj(
        "PB_RecP_Muro_Este",
        12.085, 12.115, 0.60, 4.84, 0.00, 3.70,
        [mats["stucco"]], col_pb, root, uv_scale=1.0,
    )
    bm_ee = bmesh.new()
    _add_box_to_bm(bm_ee, 12.078, 12.087, 0.60, 4.84, 1.385, 1.402, mat_idx=0)
    _add_box_to_bm(bm_ee, 12.078, 12.087, 0.60, 4.84, 2.835, 2.852, mat_idx=0)
    _finalize_mesh_obj("PB_RecP_Entrecalles_Este", bm_ee, [mats["joint"]], col_pb, root, uv_scale=1.0)
    _create_box_obj(
        "PB_RecP_Rodapie_Este",
        12.073, 12.087, 0.60, 4.84, 0.00, 0.10,
        [mats["white_lacquer"]], col_pb, root, uv_scale=1.0,
    )

    # Gabinete rojo contra incendio en muro Este (IMG_5709.DNG)
    bm_gab = bmesh.new()
    # Marco exterior rojo (4 lados + fondo)
    _add_box_to_bm(bm_gab, 12.00, 12.09, 4.05, 4.60, 1.00, 1.72, mat_idx=0)
    _add_box_to_bm(bm_gab, 11.975, 12.00, 4.05, 4.60, 1.00, 1.06, mat_idx=0)
    _add_box_to_bm(bm_gab, 11.975, 12.00, 4.05, 4.60, 1.66, 1.72, mat_idx=0)
    _add_box_to_bm(bm_gab, 11.975, 12.00, 4.05, 4.11, 1.06, 1.66, mat_idx=0)
    _add_box_to_bm(bm_gab, 11.975, 12.00, 4.54, 4.60, 1.06, 1.66, mat_idx=0)
    # Vidrio oscuro frontal empotrado
    _add_box_to_bm(bm_gab, 11.985, 11.998, 4.11, 4.54, 1.06, 1.66, mat_idx=1)
    # Manilla metálica pequeña
    _add_box_to_bm(bm_gab, 11.958, 11.975, 4.13, 4.15, 1.31, 1.41, mat_idx=2)
    _finalize_mesh_obj(
        "PB_RecP_Gabinete_Incendio",
        bm_gab,
        [mats["red"], mats["glass"], mats["metal"]],
        col_pb, root, uv_scale=0.5,
    )

    # Alinear banca Este despejando gabinete contra incendio
    banca = bpy.data.objects.get("Recepcion_Banca_001_Real")
    if banca is not None:
        bb_b = _bbox_root(banca, inv_root)
        cx_cur = 0.5 * (bb_b[0] + bb_b[1])
        cy_cur = 0.5 * (bb_b[2] + bb_b[3])
        _shift_obj_world_by_root_delta(banca, root, 11.64 - cx_cur, 2.59 - cy_cur, -bb_b[4])
        report["modified"].append("Recepcion_Banca_001_Real_aligned")

    # 1.7 Muro de concreto tras mesón (Z=2.75 m), mesón 1:1 empotrado a muro Norte y props
    muro_conc = bpy.data.objects.get("RecP_Muro_Concreto_Fondo")
    assert muro_conc is not None, "Missing RecP_Muro_Concreto_Fondo"
    _replace_obj_box_local_b(muro_conc, root, 3.52, 3.58, 0.52, 4.84, 0.00, 2.75, uv_scale=1.0)
    report["modified"].append("RecP_Muro_Concreto_Fondo_Z275")

    row_z = {1: (0.00, 0.91), 2: (0.92, 1.83), 3: (1.84, 2.75)}
    col_y = {1: (0.52, 1.95), 2: (1.96, 3.40), 3: (3.41, 4.84)}
    for r_idx in (1, 2, 3):
        for c_idx in (1, 2, 3):
            p_nm = f"RecP_Concreto_Panel_R{r_idx}_C{c_idx}"
            p_ob = bpy.data.objects.get(p_nm)
            if p_ob is not None:
                z0, z1 = row_z[r_idx]
                y0, y1 = col_y[c_idx]
                _replace_obj_box_local_b(p_ob, root, 3.58, 3.592, y0, y1, z0, z1, uv_scale=1.5)
    _create_box_obj(
        "PB_RecP_Muro_Concreto_Remate",
        3.52, 3.596, 0.52, 4.84, 2.74, 2.768,
        [mats["concrete_panel"]], col_pb, root, uv_scale=1.5,
    )

    # Mesón 1:1 (losa 1x1 m): pegado a pared Norte (Y=4.84), paso izq 0.80 m (Y=0.60..1.40)
    counter_specs = [
        ("RecP_Mostrador_Zocalo",      4.55, 5.08, 1.42, 4.84, 0.00, 0.05, None),
        ("RecP_Mostrador_Cuerpo",      4.82, 5.12, 1.40, 4.84, 0.05, 0.94, None),
        ("RecP_Mostrador_Costado_Izq", 4.55, 4.82, 1.40, 1.46, 0.05, 0.94, None),
        ("RecP_Mostrador_Costado_Der", 4.55, 4.82, 4.78, 4.84, 0.05, 0.94, None),
        ("RecP_Mostrador_Tope_Roble",  4.48, 5.18, 1.34, 4.85, 0.94, 1.00, None),
        ("RecP_Mostrador_LED",         5.12, 5.14, 1.41, 4.83, 0.92, 0.94, mats["led_desk"]),
    ]
    for nm, x0, x1, y0, y1, z0, z1, omat in counter_specs:
        ob = bpy.data.objects.get(nm)
        assert ob is not None, f"Missing counter object: {nm}"
        _replace_obj_box_local_b(ob, root, x0, x1, y0, y1, z0, z1, uv_scale=1.0, override_mat=omat)
        report["modified"].append(f"{nm}_1a1")

    # Props sobre el mesón, maceta y logos 3D centrados en Y=3.12
    mon = bpy.data.objects.get("RecP_Monitor_Dell")
    if mon is not None:
        _set_obj_pos_local_b(mon, root, (4.86, 3.12, 1.00))
        report["modified"].append("RecP_Monitor_Dell_moved")
    kbd = bpy.data.objects.get("RecP_Teclado_Mouse")
    if kbd is not None:
        _set_obj_pos_local_b(kbd, root, (4.68, 3.12, 1.00))
        report["modified"].append("RecP_Teclado_Mouse_moved")

    lamp = bpy.data.objects.get("RecP_Lampara_Escritorio")
    if lamp is not None:
        _shift_obj_world_by_root_delta(lamp, root, -0.42, 0.18, 0.0)
        report["modified"].append("RecP_Lampara_Escritorio_moved")
    lamp_l = bpy.data.objects.get("RecP_Luz_Lampara_Mesa")
    if lamp_l is not None:
        _shift_obj_world_by_root_delta(lamp_l, root, -0.42, 0.18, 0.0)
        report["modified"].append("RecP_Luz_Lampara_Mesa_moved")

    desk_led = bpy.data.objects.get("RecP_Luz_Mostrador_LED")
    if desk_led is not None and desk_led.type == "LIGHT":
        _set_obj_pos_local_b(desk_led, root, (5.16, 3.12, 0.92))
        desk_led.data.energy = 5.5
        desk_led.data.color = (1.0, 0.78, 0.52)
        if hasattr(desk_led.data, "size"):
            desk_led.data.size = 3.20
        report["modified"].append("RecP_Luz_Mostrador_LED_softened")

    for plant_nm in ("RecP_Maceta_Concreto.001", "RecP_Planta_Ficus.001"):
        p_ob = bpy.data.objects.get(plant_nm)
        if p_ob is not None:
            cur_b = inv_root @ p_ob.matrix_world.translation
            _set_obj_pos_local_b(p_ob, root, (4.02, 0.98, cur_b.z))
            report["modified"].append(f"{plant_nm}_moved")

    logo_iuac = bpy.data.objects.get("Logo_IUAC_Root.001")
    if logo_iuac is not None:
        _set_obj_pos_local_b(logo_iuac, root, (3.59, 2.48, 2.08))
        report["modified"].append("Logo_IUAC_Root.001_centered")
    logo_inac = bpy.data.objects.get("Logo_INAC_Root")
    if logo_inac is not None:
        _set_obj_pos_local_b(logo_inac, root, (3.59, 3.76, 2.08))
        report["modified"].append("Logo_INAC_Root_centered")

    # 1.8 Iluminación interior equilibrada
    _create_area_light("PB_RecP_Luz_Techo_O", (5.60, 2.70, 3.60), None, 2.2, 2.2, 60.0, (1.0, 0.93, 0.84), col_pb, root)
    _create_area_light("PB_RecP_Luz_Techo_C", (8.95, 2.70, 3.60), None, 2.4, 2.4, 65.0, (1.0, 0.94, 0.86), col_pb, root)
    _create_area_light("PB_RecP_Luz_Techo_E", (10.95, 2.70, 3.60), None, 1.8, 2.2, 45.0, (1.0, 0.94, 0.86), col_pb, root)
    _create_area_light(
        "PB_RecP_Luz_Logos_Wash",
        (4.15, 3.12, 3.40),
        (3.58, 3.12, 1.95),
        2.8, 0.45, 44.0, (1.0, 0.86, 0.68), col_pb, root,
    )

    pas_bounce = bpy.data.objects.get("Int1_Pasaje_Luz_Bounce")
    if pas_bounce is not None and pas_bounce.type == "LIGHT":
        cur_p = inv_root @ pas_bounce.matrix_world.translation
        _set_obj_pos_local_b(pas_bounce, root, (cur_p.x, cur_p.y, 3.45))
        report["modified"].append("Int1_Pasaje_Luz_Bounce_Z345")

    report["created"] = sorted(o.name for o in bpy.data.objects if o.name.startswith("PB_RecP_"))

    # 1.9 Aserciones geométricas obligatorias
    bpy.context.view_layer.update()
    bb_loggia = _ensure_evaluated_mesh_bbox_root(bpy.data.objects["IUAC_Loggia_Plafon"], inv_root)
    assert bb_loggia[3] <= 0.445, f"IUAC_Loggia_Plafon invades Reception: Y_max={bb_loggia[3]:.4f}"

    bb_pas_pl = _ensure_evaluated_mesh_bbox_root(bpy.data.objects["IUAC_Pasaje_Plafon_Fondo"], inv_root)
    assert bb_pas_pl[4] >= 3.67 and bb_pas_pl[5] <= 3.745, f"IUAC_Pasaje_Plafon_Fondo bad Z: {bb_pas_pl[4]:.4f}..{bb_pas_pl[5]:.4f}"

    bb_techo = _ensure_evaluated_mesh_bbox_root(bpy.data.objects["PB_RecP_Techo_Alto"], inv_root)
    assert bb_techo[4] >= 3.67 and bb_techo[5] <= 3.745, f"PB_RecP_Techo_Alto bad Z: {bb_techo[4]:.4f}..{bb_techo[5]:.4f}"

    assert bpy.data.objects.get("Mesh_56") is None, "Mesh_56 must be removed"
    assert bpy.data.objects.get("Mesh_57") is None, "Mesh_57 must be removed"

    pas_e = bpy.data.objects["IUAC_Pasaje_Muro_Este"]
    bb_pas_e = _ensure_evaluated_mesh_bbox_root(pas_e, inv_root)
    assert not pas_e.hide_render and bb_pas_e[5] <= 2.76, f"IUAC_Pasaje_Muro_Este bad state: hide={pas_e.hide_render} Z_max={bb_pas_e[5]:.4f}"

    bb_cuerpo = _ensure_evaluated_mesh_bbox_root(bpy.data.objects["RecP_Mostrador_Cuerpo"], inv_root)
    assert bb_cuerpo[3] >= 4.835, f"RecP_Mostrador_Cuerpo gap to North wall: Y_max={bb_cuerpo[3]:.4f}"
    assert bb_cuerpo[2] <= 1.41, f"RecP_Mostrador_Cuerpo too short: Y_min={bb_cuerpo[2]:.4f}"
    assert bb_cuerpo[1] <= 5.13, f"RecP_Mostrador_Cuerpo too far forward: X_max={bb_cuerpo[1]:.4f}"

    bb_tope = _ensure_evaluated_mesh_bbox_root(bpy.data.objects["RecP_Mostrador_Tope_Roble"], inv_root)
    assert bb_tope[3] >= 4.845, f"RecP_Mostrador_Tope_Roble gap to North wall: Y_max={bb_tope[3]:.4f}"
    assert (bb_tope[3] - bb_tope[2]) >= 3.45, f"RecP_Mostrador_Tope_Roble length < 3.45: {bb_tope[3] - bb_tope[2]:.4f}"

    for ant_int_nm in ("PB_RecP_Antepecho_Int_O", "PB_RecP_Antepecho_Int_E"):
        o_ai = bpy.data.objects.get(ant_int_nm)
        assert o_ai is not None, f"Missing {ant_int_nm}"
        assert any(m and m.name == "PB_RecP_Estuco_Pedroso_Renovado" for m in o_ai.data.materials), f"{ant_int_nm} missing stucco mat"
    bb_ant_ext = _ensure_evaluated_mesh_bbox_root(bpy.data.objects["IUAC_Loggia_Antepecho_Izq"], inv_root)
    assert bb_ant_ext[3] <= 0.445, f"IUAC_Loggia_Antepecho_Izq invades interior: Y_max={bb_ant_ext[3]:.4f}"

    # Verificar 0 escalas negativas en PB_RecP_* y modificados
    check_names = set(report["created"]) | {
        "IUAC_Loggia_Plafon", "IUAC_Pasaje_Plafon_Fondo", "IUAC_Pasaje_Fondo_Muro",
        "IUAC_Pasaje_Muro_Este", "IUAC_Loggia_Antepecho_Izq", "IUAC_Loggia_Antepecho_Der",
        "RecP_Mostrador_Cuerpo", "RecP_Mostrador_Tope_Roble", "RecP_Mostrador_Zocalo",
        "RecP_Mostrador_Costado_Izq", "RecP_Mostrador_Costado_Der", "RecP_Mostrador_LED",
        "RecP_Muro_Concreto_Fondo", "Mesh_5",
    }
    neg_scales = []
    for nm in sorted(check_names):
        o = bpy.data.objects.get(nm)
        if o is not None and any(s < 0.0 for s in o.scale):
            neg_scales.append((nm, tuple(o.scale)))
    assert not neg_scales, f"Negative scales detected: {neg_scales}"

    # Verificar material slots en mallas multi-material
    dl_ob = bpy.data.objects["PB_RecP_Downlights_Techo"]
    assert sorted({p.material_index for p in dl_ob.data.polygons}) == [0, 1], "Downlights material indices broken"
    gab_ob = bpy.data.objects["PB_RecP_Gabinete_Incendio"]
    assert sorted({p.material_index for p in gab_ob.data.polygons}) == [0, 1, 2], "Gabinete material indices broken"
    mn_ob = bpy.data.objects["PB_RecP_Muro_Norte"]
    assert sorted({p.material_index for p in mn_ob.data.polygons}) == [0, 1], "Muro Norte material indices broken"
    rn_ob = bpy.data.objects["PB_RecP_Rodapie_Norte"]
    assert sorted({p.material_index for p in rn_ob.data.polygons}) == [0, 1], "Rodapie Norte material indices broken"

    # Raycasts verticales hacia arriba (verificar corte booleano de PB_Losa_Cubierta_Principal)
    deps_rc = bpy.context.evaluated_depsgraph_get()
    mw_root = root.matrix_world
    d_up = (mw_root.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    rc_results: dict[str, Any] = {}
    for px, py, exp_name in (
        (2.0, 2.5, "IUAC_Pasaje_Plafon_Fondo"),
        (5.0, 2.5, "PB_RecP_Techo_Alto"),
        (8.0, 2.5, "PB_RecP_Techo_Alto"),
        (10.5, 2.5, "PB_RecP_Techo_Alto"),
    ):
        ok, loc, _n, _idx, hit_ob, _m = bpy.context.scene.ray_cast(
            deps_rc, mw_root @ Vector((px, py, 1.50)), d_up, distance=10.0
        )
        assert ok and hit_ob is not None, f"Upward raycast miss at ({px},{py})"
        hit_z = (inv_root @ loc).z
        assert hit_ob.name == exp_name, f"Upward raycast ({px},{py}) hit {hit_ob.name} Z={hit_z:.3f} (expected {exp_name})"
        assert 3.67 <= hit_z <= 3.69, f"Upward raycast ({px},{py}) bad Z={hit_z:.3f}"
        rc_results[f"up_{px}_{py}"] = {"hit": hit_ob.name, "z": round(hit_z, 4)}

    # Safety raycasts fuera de Recepción: PB_Losa_Cubierta_Principal sigue intacta en Z=3.45
    for sx, sy in ((-3.0, 8.0), (8.0, 8.0)):
        ok, loc, _n, _idx, hit_ob, _m = bpy.context.scene.ray_cast(
            deps_rc, mw_root @ Vector((sx, sy, 3.30)), d_up, distance=10.0
        )
        assert ok and hit_ob is not None, f"Safety raycast miss at ({sx},{sy})"
        hz = (inv_root @ loc).z
        assert hit_ob.name == "PB_Losa_Cubierta_Principal" and 3.44 <= hz <= 3.46, (
            f"Safety raycast ({sx},{sy}) expected PB_Losa_Cubierta_Principal@3.45, got {hit_ob.name}@{hz:.3f}"
        )
        rc_results[f"safety_{sx}_{sy}"] = {"hit": hit_ob.name, "z": round(hz, 4)}

    report["assertions"] = {
        "IUAC_Loggia_Plafon_Ymax": round(bb_loggia[3], 4),
        "IUAC_Pasaje_Plafon_Fondo_Z": [round(bb_pas_pl[4], 4), round(bb_pas_pl[5], 4)],
        "PB_RecP_Techo_Alto_Z": [round(bb_techo[4], 4), round(bb_techo[5], 4)],
        "IUAC_Pasaje_Muro_Este_Zmax": round(bb_pas_e[5], 4),
        "gap_above_muro_azul_m": round(bb_pas_pl[4] - bb_pas_e[5], 4),
        "RecP_Mostrador_Cuerpo_XY": [round(bb_cuerpo[0], 4), round(bb_cuerpo[1], 4), round(bb_cuerpo[2], 4), round(bb_cuerpo[3], 4)],
        "RecP_Mostrador_Tope_Roble_len_m": round(bb_tope[3] - bb_tope[2], 4),
        "IUAC_Loggia_Antepecho_Izq_Ymax": round(bb_ant_ext[3], 4),
        "raycasts": rc_results,
        "neg_scales": 0,
        "status": "PASS",
    }

    # Guardado atómico con compress=True
    tmp_out = out_path.with_suffix(".tmp.blend")
    if tmp_out.exists():
        tmp_out.unlink()
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp_out), compress=True)
    os.replace(str(tmp_out), str(out_path))
    report["output_blend"] = str(out_path)
    report["output_size_bytes"] = out_path.stat().st_size

    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[RECP_OK] Saved {out_path} ({report['output_size_bytes']} B) | created={len(report['created'])} | obsolete_removed={len(report['removed_obsolete'])} | gap_m={report['assertions']['gap_above_muro_azul_m']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
