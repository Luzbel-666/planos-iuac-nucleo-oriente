"""
scripts/realismo/reconstruir_primer_pasillo_pb_este.py

Fase 0 (Muro Fondo Recepcion continuo hasta Z=3.68 m, sin losas, sin bloque azul NE)
+ Reconstruccion 1:1 idempotente del Primer Pasillo (PB Ala Este) en
`10_MAESTRO_REALISMO_L4.blend` (coordenadas Local-B de `INT_FINAL_Edificio_IUAC_Root`).

Referencia metrica: losas reales 1.00 m x 1.00 m (homografia RMS 0.651 px sobre IMG_5708..5722).
Reglas de acabado aprobadas por usuario:
- Techo modular limpio 0.60 x 1.20 m blanco con paneles LED planos empotrados (Z=2.75 / 2.68 m).
- Banca 4 puestos NEGRA en Zona 1 Este (IMG_5708) + 2x3 bancas metalicas plateadas en Zona 2 Oeste (IMG_5711).
- TODO vidrio del Primer Pasillo usa papel ahumado negro reflejante (`PB_Vidrio_Ahumado_Reflejante`).
- Logos vinil PNG empaquetados: CEMA Oriente (`cema_oriente_vidrio.png`) + INAC oficial troquelado (`inac_puerta_vidrio.png`).
- Guardado atomico `.tmp` -> `os.replace`, `compress=True`.
- Slots de materiales asignados ANTES de `bm.to_mesh(me)`.
- Nunca modifica `09_MAESTRO_REALISMO.blend` ni `11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend`.
"""
from __future__ import annotations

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
COL_LED_NAME = "PB_02B_Techos_LED"
TEX_DIR = Path(r"c:\Users\javie\OneDrive\Escritorio\Javier\IUAC\Planos IUAC\escenas\trabajo\00_realismo\texturas_pp")
PBR_DIR = Path(r"c:\Users\javie\OneDrive\Escritorio\Javier\IUAC\Planos IUAC\escenas\assets\textures\pbr_fachada")
BK_REC_DIR = Path(r"c:\Users\javie\OneDrive\Escritorio\Javier\IUAC\Planos IUAC\escenas\assets\models\recepcion_bk")
CEMA_PNG = TEX_DIR / "cema_oriente_vidrio.png"
INAC_PNG = TEX_DIR / "inac_puerta_vidrio.png"

# Objetos antiguos del Primer Pasillo y Fase 0 a ocultar (sin eliminar mallas compartidas con otros sectores)
HIDE_OBJECTS = (
    # Fase 0 Recepcion: quitar losas cuadradas y rectangulo azul visible arriba derecha
    "RecP_Concreto_Panel_R1_C1", "RecP_Concreto_Panel_R2_C1", "RecP_Concreto_Panel_R3_C1",
    "RecP_Concreto_Panel_R1_C2", "RecP_Concreto_Panel_R2_C2", "RecP_Concreto_Panel_R3_C2",
    "RecP_Concreto_Panel_R1_C3", "RecP_Concreto_Panel_R2_C3", "RecP_Concreto_Panel_R3_C3",
    "PB_RecP_Muro_Concreto_Remate",
    "PB_RecP_Trasera_Azul_Esquina_NE",
    # Intrusión Jefatura en Zona 1 Este
    "Mesh_35", "Mesh_36", "Mesh_450", "Mesh_451", "Mesh_452", "Mesh_453", "Mesh_454", "Mesh_455",
    "Mesh_1087", "Mesh_1088",
    # Bancas falsas Este + murete falso + macetas viejas bloqueando
    "Recepcion_Banca_002_Real", "Recepcion_Banca_002_B_Real",
    "Mesh_1002", "Mesh_1003",
    "Mobiliario_planter_001_Real", "Mobiliario_planter_002_Real",
    # Repisa exterior madera CEMA
    "Mesh_1379", "Mesh_1380", "Mesh_1381", "Mesh_1382", "Mesh_1383",
    # Pisos viejos del corredor (reemplazados por PB_PP_Piso continuo 1x1 m)
    "Mesh_9", "Mesh_12",
    # Jambas antiguas Portal 0 (reemplazadas por Portal 0 de 0.50 m espesor)
    "Mesh_133", "Mesh_134", "Mesh_143",
    # Muro Oeste viejo Primer Pasillo (CEMA + Aula + Columna + Ventanal + tabiques corridor)
    "Mesh_135", "Mesh_136", "Mesh_137", "Mesh_138", "Mesh_139", "Mesh_140", "Mesh_141", "Mesh_142",
    "Mesh_144", "Mesh_145", "Mesh_146", "Mesh_147", "Mesh_148", "Mesh_149", "Mesh_150", "Mesh_151",
    "Mesh_152", "Mesh_153", "Mesh_154", "Mesh_155", "Mesh_156", "Mesh_157", "Mesh_158", "Mesh_159",
    "Mesh_160",
    "Mesh_172", "Mesh_173", "Mesh_174", "Mesh_175", "Mesh_176", "Mesh_177", "Mesh_178", "Mesh_179",
    "Mesh_180", "Mesh_181", "Mesh_182", "Mesh_183", "Mesh_184", "Mesh_185", "Mesh_186", "Mesh_187",
    "Mesh_188", "Mesh_189", "Mesh_190", "Mesh_191", "Mesh_192", "Mesh_193", "Mesh_194", "Mesh_195",
    "Mesh_1004", "Mesh_1005", "Mesh_1006", "Mesh_1007",
    # Puertas viejas CEMA y Aula (Fox)
    "Puerta_w_cma_e_0_Jalador_0", "Puerta_w_cma_e_0_Jalador_1", "Puerta_w_cma_e_0_Jalador_2",
    "Puerta_w_cma_e_0_Vidrio",
    "Puerta_w_cma_e_0_Herraje_Inf_0", "Puerta_w_cma_e_0_Herraje_Inf_1", "Puerta_w_cma_e_0_Herraje_Inf_2",
    "Puerta_w_cma_e_0_Herraje_Inf_3", "Puerta_w_cma_e_0_Herraje_Sup_0",
    "Puerta_w_fox_e_0_Jalador_0", "Puerta_w_fox_e_0_Jalador_1", "Puerta_w_fox_e_0_Jalador_2",
    "Puerta_w_fox_e_0_Vidrio",
    "Puerta_w_fox_e_0_Herraje_Inf_0", "Puerta_w_fox_e_0_Herraje_Inf_1", "Puerta_w_fox_e_0_Herraje_Inf_2",
    "Puerta_w_fox_e_0_Herraje_Inf_3", "Puerta_w_fox_e_0_Herraje_Sup_0",
    # Muro Este viejo del corredor + Segunda Entrada vieja
    "Mesh_411", "Mesh_412",
    "Mesh_381", "Mesh_382", "Mesh_383",
    "Mesh_359", "Mesh_360", "Mesh_361", "Mesh_362", "Mesh_363", "Mesh_364", "Mesh_365", "Mesh_366",
    "Puerta_w_segunda_ent_0_Vidrio", "Puerta_w_segunda_ent_0_Jalador_0", "Puerta_w_segunda_ent_0_Jalador_1",
    "Puerta_w_segunda_ent_0_Jalador_2", "Puerta_w_segunda_ent_0_Herraje_Inf_0", "Puerta_w_segunda_ent_0_Herraje_Inf_1",
    "Puerta_w_segunda_ent_0_Herraje_Inf_2", "Puerta_w_segunda_ent_0_Herraje_Inf_3", "Puerta_w_segunda_ent_0_Herraje_Sup_0",
    "Puerta_w_segunda_ent_1_Vidrio", "Puerta_w_segunda_ent_1_Jalador_0", "Puerta_w_segunda_ent_1_Jalador_1",
    "Puerta_w_segunda_ent_1_Jalador_2", "Puerta_w_segunda_ent_1_Herraje_Inf_0", "Puerta_w_segunda_ent_1_Herraje_Inf_1",
    "Puerta_w_segunda_ent_1_Herraje_Inf_2", "Puerta_w_segunda_ent_1_Herraje_Inf_3", "Puerta_w_segunda_ent_1_Herraje_Sup_0",
    # Muro Este viejo Zona 3 (alcoba vitrina)
    "Mesh_303", "Mesh_304",
    # Muro Fondo INAC viejo (todo reemplazado 1:1 IMG_5715)
    "Mesh_269", "Mesh_270", "Mesh_271", "Mesh_272", "Mesh_273", "Mesh_274", "Mesh_275", "Mesh_276",
    "Mesh_277", "Mesh_278", "Mesh_279", "Mesh_280", "Mesh_281", "Mesh_282", "Mesh_283", "Mesh_284",
    "Mesh_285", "Mesh_286", "Mesh_287", "Mesh_288", "Mesh_289", "Mesh_290", "Mesh_291", "Mesh_292",
    "Puerta_w_inac_s_0_Hoja", "Puerta_w_inac_s_0_Manilla_0", "Puerta_w_inac_s_0_Manilla_1", "Puerta_w_inac_s_0_Manilla_2",
    "Puerta_w_inac_s_0_Bisagra_0", "Puerta_w_inac_s_0_Bisagra_1", "Puerta_w_inac_s_0_Bisagra_2",
    "Puerta_w_inac_s_1_Hoja", "Puerta_w_inac_s_1_Manilla_0", "Puerta_w_inac_s_1_Manilla_1", "Puerta_w_inac_s_1_Manilla_2",
    "Puerta_w_inac_s_1_Bisagra_0", "Puerta_w_inac_s_1_Bisagra_1", "Puerta_w_inac_s_1_Bisagra_2",
    # Techos, coves LED falsos y paneles viejos del Primer Pasillo + Hall Caf/Aud + Pasillos Aud/Caf (Z=3.06 -> unificados a Z=2.68)
    "Mesh_1016", "Mesh_1017", "Mesh_1018", "Mesh_1019", "Mesh_1020",
    "Mesh_1021", "Mesh_1022", "Mesh_1023", "Mesh_1024", "Mesh_1025", "Mesh_1026",
    "Techo_Hall_Cafeteria_Auditorio",
    "Panel_LED_Hall_Caf_1", "Panel_LED_Hall_Caf_2",
    "Cove_Hall_Este", "Cove_Hall_Norte", "Cove_Pasillo_Caf_Sur",
    "Techo_Pasillo_Auditorio",
    "Cove_Pasillo_Aud_Oeste", "Cove_Pasillo_Aud_Este", "Cove_Pasillo_Aud_Norte",
    "Panel_LED_Pasillo_Aud_1", "Panel_LED_Pasillo_Aud_2",
    "Luz_Corredor_Aud", "Luz_Pasillo_Aud_N", "Luz_Hall_Caf_Aud",
    "Techo_Pasillo_Cafeteria",
    "Cove_Pasillo_Caf_Norte", "Cove_Pasillo_Caf_Oeste",
    "Panel_LED_Pasillo_Caf_1", "Panel_LED_Pasillo_Caf_2",
    "Luz_Pasillo_Caf",
    # Tabique Sur antiguo del Hall Cafeteria (en Y=19.36; reemplazado por tabique Norte Aula en Y=18.50)
    "Mesh_169", "Mesh_170", "Mesh_171",
    # Coves/muros internos pegados al viejo borde X=6.80 dentro de CEMA/Aula (reemplazados al ensanchar corredor a X=6.00)
    "Mesh_1031", "Mesh_1040", "Mesh_1034", "Mesh_1035", "Mesh_1043", "Mesh_1044",
    # Recepcion: quitar mata izquierda y props viejos falsos (monitor, teclado, lampara)
    "RecP_Maceta_Concreto.001", "RecP_Planta_Ficus.001", "RecP_Maceta_Cuerpo.001", "RecP_Maceta_Tierra.001",
    "RecP_Monitor_Dell", "RecP_Teclado_Mouse", "RecP_Lampara_Escritorio", "RecP_Luz_Lampara_Mesa",
    # Muro Norte viejo del Pasillo Auditorio y puertas claras abiertas (reemplazadas por puertas ahumadas de ancho completo)
    "Mesh_858", "Mesh_859", "Mesh_860", "Mesh_861", "Mesh_862",
    "Mesh_863", "Mesh_864", "Mesh_865", "Mesh_866", "Mesh_867", "Mesh_868",
    "Puerta_w_aud_s_ent_0", "Puerta_w_aud_s_ent_0_Vidrio",
    "Puerta_w_aud_s_ent_0_Herraje_Inf_0", "Puerta_w_aud_s_ent_0_Herraje_Inf_1",
    "Puerta_w_aud_s_ent_0_Herraje_Inf_2", "Puerta_w_aud_s_ent_0_Herraje_Inf_3",
    "Puerta_w_aud_s_ent_0_Herraje_Sup_0",
    "Puerta_w_aud_s_ent_0_Jalador_0", "Puerta_w_aud_s_ent_0_Jalador_1", "Puerta_w_aud_s_ent_0_Jalador_2",
    "Puerta_w_aud_s_ent_1", "Puerta_w_aud_s_ent_1_Vidrio",
    "Puerta_w_aud_s_ent_1_Herraje_Inf_0", "Puerta_w_aud_s_ent_1_Herraje_Inf_1",
    "Puerta_w_aud_s_ent_1_Herraje_Inf_2", "Puerta_w_aud_s_ent_1_Herraje_Inf_3",
    "Puerta_w_aud_s_ent_1_Herraje_Sup_0",
    "Puerta_w_aud_s_ent_1_Jalador_0", "Puerta_w_aud_s_ent_1_Jalador_1", "Puerta_w_aud_s_ent_1_Jalador_2",
)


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


def _remove_obj(ob: bpy.types.Object | None) -> None:
    if ob is None:
        return
    data = ob.data
    otype = ob.type
    bpy.data.objects.remove(ob, do_unlink=True)
    if data is not None and data.users == 0:
        if otype == "MESH":
            bpy.data.meshes.remove(data)
        elif otype == "LIGHT":
            bpy.data.lights.remove(data)


def _link_to_col_root(ob: bpy.types.Object, col: bpy.types.Collection, root: bpy.types.Object) -> None:
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    col.objects.link(ob)
    ob.parent = root
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.location = (0.0, 0.0, 0.0)
    ob.rotation_euler = (0.0, 0.0, 0.0)
    ob.scale = (1.0, 1.0, 1.0)
    ob.hide_viewport = False
    ob.hide_render = False


def _bbox_root(ob: bpy.types.Object, inv_root: Matrix) -> tuple[float, float, float, float, float, float]:
    bpy.context.view_layer.update()
    mw = ob.matrix_world
    if ob.type == "MESH" and ob.data and len(ob.data.vertices) > 0:
        pts = [inv_root @ (mw @ v.co) for v in ob.data.vertices]
    else:
        pts = [inv_root @ (mw @ Vector(c)) for c in ob.bound_box]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def _transform_obj_verts_root(ob: bpy.types.Object, root: bpy.types.Object, fn: Any) -> int:
    if ob is None or ob.type != "MESH" or ob.data is None:
        return 0
    bpy.context.view_layer.update()
    mw_root = root.matrix_world
    r_to_l = ob.matrix_world.inverted() @ mw_root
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


def _add_box(
    bm: bmesh.types.BMesh,
    x0: float, x1: float,
    y0: float, y1: float,
    z0: float, z1: float,
    mat_idx: int = 0,
    face_mats: dict[str, int] | None = None,
) -> list[bmesh.types.BMFace]:
    if x1 < x0:
        x0, x1 = x1, x0
    if y1 < y0:
        y0, y1 = y1, y0
    if z1 < z0:
        z0, z1 = z1, z0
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
        ("south", (v000, v100, v101, v001)),
        ("north", (v110, v010, v011, v111)),
        ("west", (v010, v000, v001, v011)),
        ("east", (v100, v110, v111, v101)),
    )
    faces = []
    for key, verts in specs:
        f = bm.faces.new(verts)
        f.material_index = face_mats.get(key, mat_idx) if face_mats else mat_idx
        f.smooth = False
        faces.append(f)
    return faces


def _add_cyl_z(
    bm: bmesh.types.BMesh,
    cx: float, cy: float,
    radius: float,
    z0: float, z1: float,
    segs: int = 32,
    mat_idx: int = 0,
    smooth: bool = True,
) -> None:
    bot = [bm.verts.new((cx + radius * math.cos(2 * math.pi * i / segs),
                         cy + radius * math.sin(2 * math.pi * i / segs), z0)) for i in range(segs)]
    top = [bm.verts.new((cx + radius * math.cos(2 * math.pi * i / segs),
                         cy + radius * math.sin(2 * math.pi * i / segs), z1)) for i in range(segs)]
    for i in range(segs):
        j = (i + 1) % segs
        f = bm.faces.new((bot[i], bot[j], top[j], top[i]))
        f.material_index = mat_idx
        f.smooth = smooth
    fb = bm.faces.new(bot[::-1])
    fb.material_index = mat_idx
    ft = bm.faces.new(top)
    ft.material_index = mat_idx


def _add_cyl_axis(
    bm: bmesh.types.BMesh,
    p0: Vector, p1: Vector,
    radius: float,
    segs: int = 16,
    mat_idx: int = 0,
) -> None:
    axis = p1 - p0
    length = axis.length
    if length < 1e-5:
        return
    z_dir = axis.normalized()
    up = Vector((0, 0, 1)) if abs(z_dir.z) < 0.9 else Vector((1, 0, 0))
    x_dir = up.cross(z_dir).normalized()
    y_dir = z_dir.cross(x_dir).normalized()
    r0 = [bm.verts.new(p0 + radius * (math.cos(2 * math.pi * i / segs) * x_dir + math.sin(2 * math.pi * i / segs) * y_dir)) for i in range(segs)]
    r1 = [bm.verts.new(p1 + radius * (math.cos(2 * math.pi * i / segs) * x_dir + math.sin(2 * math.pi * i / segs) * y_dir)) for i in range(segs)]
    for i in range(segs):
        j = (i + 1) % segs
        f = bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
        f.material_index = mat_idx
        f.smooth = True
    f0 = bm.faces.new(r0[::-1])
    f0.material_index = mat_idx
    f1 = bm.faces.new(r1)
    f1.material_index = mat_idx


def _finalize_mesh(
    name: str,
    bm: bmesh.types.BMesh,
    materials: list[bpy.types.Material],
    col: bpy.types.Collection,
    root: bpy.types.Object,
    uv_scale: float = 1.0,
    custom_uv_fn: Any | None = None,
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    if custom_uv_fn is not None:
        uv_layer = bm.loops.layers.uv.verify()
        for f in bm.faces:
            for loop in f.loops:
                loop[uv_layer].uv = custom_uv_fn(loop.vert.co)
    else:
        _apply_box_uv(bm, uv_scale=uv_scale)
    me = bpy.data.meshes.new(name)
    # Blender 3.6: asignar slots de materiales ANTES de bm.to_mesh(me)
    for m in materials:
        me.materials.append(m)
    bm.to_mesh(me)
    bm.free()
    me.update()
    ob = bpy.data.objects.new(name, me)
    _link_to_col_root(ob, col, root)
    if hasattr(ob, "visible_shadow"):
        ob.visible_shadow = False
    return ob


def _replace_obj_box_local_b(
    ob: bpy.types.Object,
    root: bpy.types.Object,
    x0: float, x1: float, y0: float, y1: float, z0: float, z1: float,
    override_mat: bpy.types.Material | None = None,
    uv_scale: float = 1.0,
) -> None:
    bpy.context.view_layer.update()
    r_to_l = ob.matrix_world.inverted() @ root.matrix_world
    saved_mats = [override_mat] if override_mat is not None else [m for m in ob.data.materials]
    bm = bmesh.new()
    _add_box(bm, x0, x1, y0, y1, z0, z1, mat_idx=0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _apply_box_uv(bm, uv_scale=uv_scale)
    for v in bm.verts:
        v.co = r_to_l @ v.co
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob.data.materials.clear()
    for m in saved_mats:
        if m is not None:
            ob.data.materials.append(m)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def _shift_group_abs_x(objs: list[bpy.types.Object], root: bpy.types.Object, target_min_x: float) -> float:
    if not objs:
        return 0.0
    inv_root = root.matrix_world.inverted()
    cur_min = min(_bbox_root(o, inv_root)[0] for o in objs)
    dx = target_min_x - cur_min
    if abs(dx) < 1e-4:
        return 0.0
    delta_w = root.matrix_world.to_3x3() @ Vector((dx, 0.0, 0.0))
    for o in objs:
        mw = o.matrix_world.copy()
        mw.translation += delta_w
        o.matrix_world = mw
    bpy.context.view_layer.update()
    return dx


def _place_bench_abs(
    ob: bpy.types.Object,
    root: bpy.types.Object,
    target_x_min: float,
    target_y0: float,
    target_y1: float,
    target_z_min: float = 0.0,
) -> None:
    """Ajusta posicion (y escala Y si hace falta para no invadir pilares) de forma absoluta/idempotente."""
    inv_root = root.matrix_world.inverted()
    bb = _bbox_root(ob, inv_root)
    cur_dy = bb[3] - bb[2]
    want_dy = target_y1 - target_y0
    if cur_dy > 0.1 and abs(cur_dy - want_dy) > 0.04:
        # Escalar solo en eje local que corresponde al eje Y de Local-B
        ratio = want_dy / cur_dy
        l_to_r3 = (inv_root @ ob.matrix_world).to_3x3()
        # Encontrar eje local mas alineado con +Y de Local-B
        best_axis = max(range(3), key=lambda i: abs((l_to_r3 @ Vector(tuple(1.0 if j == i else 0.0 for j in range(3)))).y))
        sc = list(ob.scale)
        sc[best_axis] *= ratio
        ob.scale = tuple(sc)
        bpy.context.view_layer.update()
        bb = _bbox_root(ob, inv_root)

    dx = target_x_min - bb[0]
    dy = (0.5 * (target_y0 + target_y1)) - (0.5 * (bb[2] + bb[3]))
    dz = target_z_min - bb[4]
    delta_w = root.matrix_world.to_3x3() @ Vector((dx, dy, dz))
    mw = ob.matrix_world.copy()
    mw.translation += delta_w
    ob.matrix_world = mw
    bpy.context.view_layer.update()


def _create_materials() -> dict[str, bpy.types.Material]:
    def get_or_new(nm: str) -> bpy.types.Material:
        m = bpy.data.materials.get(nm)
        if m is None:
            m = bpy.data.materials.new(nm)
        m.use_nodes = True
        return m

    def req(nm: str, fallback: str | None = None) -> bpy.types.Material:
        m = bpy.data.materials.get(nm)
        if m is not None:
            return m
        if fallback:
            m2 = bpy.data.materials.get(fallback)
            if m2 is not None:
                return m2
        raise RuntimeError(f"Material requerido no encontrado: {nm}")

    def _load_img(path: Path, colorspace: str = "sRGB") -> bpy.types.Image:
        if not path.exists():
            raise RuntimeError(f"Textura PolyHaven no encontrada: {path}")
        # Crear o reutilizar un datablock apuntando al archivo real en disco (evita rutas /tmp viejas)
        img = None
        for cand in bpy.data.images:
            if cand.filepath.replace("\\", "/").lower() == str(path).replace("\\", "/").lower():
                img = cand
                break
        if img is None:
            img = bpy.data.images.load(str(path), check_existing=False)
        img.colorspace_settings.name = colorspace
        try:
            img.pack()
        except Exception:
            pass
        return img

    def _build_pbr_tex_node(nt_p: bpy.types.NodeTree, mapping_out, img: bpy.types.Image, loc: tuple[int, int]):
        tn = nt_p.nodes.new("ShaderNodeTexImage")
        tn.location = loc
        tn.image = img
        nt_p.links.new(mapping_out, tn.inputs["Vector"])
        return tn

    # 1. PolyHaven 2K painted_plaster_wall — Muro fondo Recepcion continuo liso (sin losas)
    m_liso = get_or_new("PB_RecP_Muro_Fondo_Liso")
    nt = m_liso.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.25)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 1.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    ph_pw = PBR_DIR / "painted_plaster_wall"
    t_pw_d = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_pw / "painted_plaster_wall_diff_2k.jpg", "sRGB"), (-560, 220))
    t_pw_ao = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_pw / "painted_plaster_wall_ao_2k.jpg", "Non-Color"), (-560, -20))
    t_pw_r = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_pw / "painted_plaster_wall_rough_2k.jpg", "Non-Color"), (-560, -260))
    t_pw_n = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_pw / "painted_plaster_wall_nor_gl_2k.jpg", "Non-Color"), (-560, -500))

    ao_mul = nt.nodes.new("ShaderNodeMixRGB")
    ao_mul.blend_type = "MULTIPLY"
    ao_mul.inputs["Fac"].default_value = 0.10
    nt.links.new(t_pw_d.outputs["Color"], ao_mul.inputs["Color1"])
    nt.links.new(t_pw_ao.outputs["Color"], ao_mul.inputs["Color2"])
    hsv_pw = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_pw.inputs["Saturation"].default_value = 0.35
    hsv_pw.inputs["Value"].default_value = 1.24
    nt.links.new(ao_mul.outputs["Color"], hsv_pw.inputs["Color"])
    tint_pw = nt.nodes.new("ShaderNodeMixRGB")
    tint_pw.inputs["Fac"].default_value = 0.62
    tint_pw.inputs["Color2"].default_value = (0.74, 0.735, 0.72, 1.0)
    nt.links.new(hsv_pw.outputs["Color"], tint_pw.inputs["Color1"])
    nt.links.new(tint_pw.outputs["Color"], bsdf.inputs["Base Color"])

    mr_pw = nt.nodes.new("ShaderNodeMapRange")
    mr_pw.inputs["To Min"].default_value = 0.55
    mr_pw.inputs["To Max"].default_value = 0.78
    nt.links.new(t_pw_r.outputs["Color"], mr_pw.inputs["Value"])
    nt.links.new(mr_pw.outputs["Result"], bsdf.inputs["Roughness"])

    nm_pw = nt.nodes.new("ShaderNodeNormalMap")
    nm_pw.inputs["Strength"].default_value = 0.22
    nt.links.new(t_pw_n.outputs["Color"], nm_pw.inputs["Color"])
    nt.links.new(nm_pw.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # 1b. PolyHaven 2K oak_veneer_01 — Tope de madera del meson de Recepcion (RecP_Roble_Natural)
    m_oak = req("RecP_Roble_Natural")
    m_oak.use_nodes = True
    nt = m_oak.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.50)
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), 0.22)
    _set_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.26)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 1.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
    ph_oak = PBR_DIR / "oak_veneer_01"
    t_ok_d = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_oak / "oak_veneer_01_diff_2k.jpg", "sRGB"), (-520, 200))
    t_ok_r = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_oak / "oak_veneer_01_rough_2k.jpg", "Non-Color"), (-520, -60))
    t_ok_n = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_oak / "oak_veneer_01_nor_gl_2k.jpg", "Non-Color"), (-520, -320))
    hsv_ok = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_ok.inputs["Saturation"].default_value = 0.96
    hsv_ok.inputs["Value"].default_value = 0.90
    nt.links.new(t_ok_d.outputs["Color"], hsv_ok.inputs["Color"])
    nt.links.new(hsv_ok.outputs["Color"], bsdf.inputs["Base Color"])
    mr_ok = nt.nodes.new("ShaderNodeMapRange")
    mr_ok.inputs["To Min"].default_value = 0.24
    mr_ok.inputs["To Max"].default_value = 0.46
    nt.links.new(t_ok_r.outputs["Color"], mr_ok.inputs["Value"])
    nt.links.new(mr_ok.outputs["Result"], bsdf.inputs["Roughness"])
    nm_ok = nt.nodes.new("ShaderNodeNormalMap")
    nm_ok.inputs["Strength"].default_value = 0.65
    nt.links.new(t_ok_n.outputs["Color"], nm_ok.inputs["Color"])
    nt.links.new(nm_ok.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Laca blanca meson sutilmente satinada
    m_lac = req("RecP_Laca_Blanca_Mate")
    bsdf_lac = _principled(m_lac)
    _set_input(bsdf_lac, ("Roughness",), 0.28)
    _set_input(bsdf_lac, ("Coat Weight", "Clearcoat"), 0.18)

    # 2. Papel ahumado negro reflejante OBLIGATORIO en TODOS los vidrios del Primer Pasillo
    #    Reflejo nitido pero oscuro (charcoal smoked tint, ~5-11% reflectancia lineal, sin efecto espejo plateado)
    m_glass = get_or_new("PB_Vidrio_Ahumado_Reflejante")
    nt = m_glass.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")

    # Base negro humo opaca (absorbe difuso y evita reflejo metalico brillante)
    p_bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    _set_input(p_bsdf, ("Base Color",), (0.004, 0.005, 0.006, 1.0))
    _set_input(p_bsdf, ("Metallic",), 0.0)
    _set_input(p_bsdf, ("Specular IOR Level", "Specular"), 0.20)
    _set_input(p_bsdf, ("Roughness",), 0.02)
    _set_input(p_bsdf, ("IOR",), 1.52)
    _set_input(p_bsdf, ("Transmission", "Transmission Weight"), 0.0)

    # Translucidez ahumada muy tenue (~3.7% a traves de ambas caras del vidrio de 16 mm)
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.inputs["Color"].default_value = (0.58, 0.60, 0.63, 1.0)
    base_mix = nt.nodes.new("ShaderNodeMixShader")
    base_mix.inputs["Fac"].default_value = 0.32
    nt.links.new(p_bsdf.outputs["BSDF"], base_mix.inputs[1])
    nt.links.new(transp.outputs["BSDF"], base_mix.inputs[2])

    # Reflejo nitido pero oscurecido (papel ahumado negro, no espejo)
    glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
    glossy.inputs["Color"].default_value = (0.17, 0.19, 0.21, 1.0)
    glossy.inputs["Roughness"].default_value = 0.018

    fresnel = nt.nodes.new("ShaderNodeLayerWeight")
    fresnel.inputs["Blend"].default_value = 0.32
    ramp_f = nt.nodes.new("ShaderNodeValToRGB")
    ramp_f.color_ramp.elements[0].position = 0.0
    ramp_f.color_ramp.elements[0].color = (0.22, 0.22, 0.22, 1.0)
    ramp_f.color_ramp.elements[1].position = 0.90
    ramp_f.color_ramp.elements[1].color = (0.56, 0.56, 0.56, 1.0)

    mix_refl = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fresnel.outputs["Facing"], ramp_f.inputs["Fac"])
    nt.links.new(ramp_f.outputs["Color"], mix_refl.inputs["Fac"])
    nt.links.new(base_mix.outputs["Shader"], mix_refl.inputs[1])
    nt.links.new(glossy.outputs["BSDF"], mix_refl.inputs[2])

    # Sombras limpias sin ruido en Cycles (deja pasar sombra ahumada tenue)
    lp = nt.nodes.new("ShaderNodeLightPath")
    sh_transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    sh_transp.inputs["Color"].default_value = (0.22, 0.24, 0.26, 1.0)
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix_sh.inputs["Fac"])
    nt.links.new(mix_refl.outputs["Shader"], mix_sh.inputs[1])
    nt.links.new(sh_transp.outputs["BSDF"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])

    # 3. Aluminio negro mate
    m_alu = get_or_new("PB_Aluminio_Negro_Mate")
    bsdf = _principled(m_alu)
    _set_input(bsdf, ("Base Color",), (0.032, 0.034, 0.038, 1.0))
    _set_input(bsdf, ("Metallic",), 0.88)
    _set_input(bsdf, ("Roughness",), 0.32)

    # 4. Acero inoxidable cepillado
    m_inox = get_or_new("PB_Acero_Inox_Cepillado")
    bsdf = _principled(m_inox)
    _set_input(bsdf, ("Base Color",), (0.76, 0.78, 0.80, 1.0))
    _set_input(bsdf, ("Metallic",), 0.96)
    _set_input(bsdf, ("Roughness",), 0.22)

    # 5. PolyHaven 2K white_plaster_02 — Pared blanca renovada (Primer Pasillo, porticos, Auditorio)
    m_white = get_or_new("PB_Pared_Blanca_Renovada")
    nt = m_white.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.24)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 1.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
    ph_wp = PBR_DIR / "white_plaster_02"
    t_wp_d = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_wp / "white_plaster_02_diff_2k.jpg", "sRGB"), (-520, 200))
    t_wp_r = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_wp / "white_plaster_02_rough_2k.jpg", "Non-Color"), (-520, -60))
    t_wp_n = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_wp / "white_plaster_02_nor_gl_2k.jpg", "Non-Color"), (-520, -320))
    mix_wp = nt.nodes.new("ShaderNodeMixRGB")
    mix_wp.inputs["Fac"].default_value = 0.55
    mix_wp.inputs["Color2"].default_value = (0.86, 0.86, 0.85, 1.0)
    nt.links.new(t_wp_d.outputs["Color"], mix_wp.inputs["Color1"])
    nt.links.new(mix_wp.outputs["Color"], bsdf.inputs["Base Color"])
    mr_wp = nt.nodes.new("ShaderNodeMapRange")
    mr_wp.inputs["To Min"].default_value = 0.58
    mr_wp.inputs["To Max"].default_value = 0.84
    nt.links.new(t_wp_r.outputs["Color"], mr_wp.inputs["Value"])
    nt.links.new(mr_wp.outputs["Result"], bsdf.inputs["Roughness"])
    nm_wp = nt.nodes.new("ShaderNodeNormalMap")
    nm_wp.inputs["Strength"].default_value = 0.34
    nt.links.new(t_wp_n.outputs["Color"], nm_wp.inputs["Color"])
    nt.links.new(nm_wp.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # 6. Zocalo negro mate
    m_base = get_or_new("PB_Zocalo_Negro_Mate")
    bsdf = _principled(m_base)
    _set_input(bsdf, ("Base Color",), (0.025, 0.026, 0.028, 1.0))
    _set_input(bsdf, ("Roughness",), 0.42)
    _set_input(bsdf, ("Metallic",), 0.10)

    # 7. Techo modular blanco acustico (micro-textura PolyHaven white_plaster_02 muy sutil) + perfiles T
    m_ceil = get_or_new("PB_Techo_Modular_Blanco")
    nt = m_ceil.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    _set_input(bsdf, ("Roughness",), 0.86)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.18)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.6, 1.6, 1.6)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
    t_c_d = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_wp / "white_plaster_02_diff_2k.jpg", "sRGB"), (-480, 140))
    t_c_n = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_wp / "white_plaster_02_nor_gl_2k.jpg", "Non-Color"), (-480, -140))
    mix_c = nt.nodes.new("ShaderNodeMixRGB")
    mix_c.inputs["Fac"].default_value = 0.78
    mix_c.inputs["Color2"].default_value = (0.89, 0.895, 0.90, 1.0)
    nt.links.new(t_c_d.outputs["Color"], mix_c.inputs["Color1"])
    nt.links.new(mix_c.outputs["Color"], bsdf.inputs["Base Color"])
    nm_c = nt.nodes.new("ShaderNodeNormalMap")
    nm_c.inputs["Strength"].default_value = 0.18
    nt.links.new(t_c_n.outputs["Color"], nm_c.inputs["Color"])
    nt.links.new(nm_c.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    m_grid = get_or_new("PB_Perfil_Techo_T")
    bsdf = _principled(m_grid)
    _set_input(bsdf, ("Base Color",), (0.64, 0.65, 0.67, 1.0))
    _set_input(bsdf, ("Metallic",), 0.45)
    _set_input(bsdf, ("Roughness",), 0.42)

    # 8. Panel LED plano empotrado (emision limpia 4800K)
    m_led = get_or_new("PB_LED_Panel_Blanco")
    bsdf = _principled(m_led)
    _set_input(bsdf, ("Base Color",), (0.98, 0.99, 1.0, 1.0))
    _set_input(bsdf, ("Emission Color", "Emission"), (0.97, 0.98, 1.0, 1.0))
    _set_input(bsdf, ("Emission Strength",), 10.0)
    _set_input(bsdf, ("Roughness",), 0.15)

    # 9. Cuero negro acolchado banca 4 puestos Zona 1
    m_leather = get_or_new("PB_Cuero_Negro_Asiento")
    bsdf = _principled(m_leather)
    _set_input(bsdf, ("Base Color",), (0.025, 0.026, 0.029, 1.0))
    _set_input(bsdf, ("Roughness",), 0.36)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.48)

    # 10. Madera puerta marron INAC — PolyHaven 2K natural_walnut_veneer (veta vertical via RotZ=90°)
    m_wood = get_or_new("PB_Madera_Puerta_Marron")
    nt = m_wood.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.48)
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), 0.12)
    _set_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.28)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(90.0))
    mp.inputs["Scale"].default_value = (0.85, 0.85, 0.85)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
    ph_nw = PBR_DIR / "natural_walnut_veneer"
    t_nw_d = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_nw / "natural_walnut_veneer_diff_2k.jpg", "sRGB"), (-620, 220))
    t_nw_ao = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_nw / "natural_walnut_veneer_ao_2k.jpg", "Non-Color"), (-620, -20))
    t_nw_r = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_nw / "natural_walnut_veneer_rough_2k.jpg", "Non-Color"), (-620, -260))
    t_nw_n = _build_pbr_tex_node(nt, mp.outputs["Vector"], _load_img(ph_nw / "natural_walnut_veneer_nor_gl_2k.jpg", "Non-Color"), (-620, -500))
    ao_nw = nt.nodes.new("ShaderNodeMixRGB")
    ao_nw.blend_type = "MULTIPLY"
    ao_nw.inputs["Fac"].default_value = 0.16
    nt.links.new(t_nw_d.outputs["Color"], ao_nw.inputs["Color1"])
    nt.links.new(t_nw_ao.outputs["Color"], ao_nw.inputs["Color2"])
    warm_nw = nt.nodes.new("ShaderNodeMixRGB")
    warm_nw.blend_type = "MULTIPLY"
    warm_nw.inputs["Fac"].default_value = 0.30
    warm_nw.inputs["Color2"].default_value = (1.0, 0.78, 0.58, 1.0)
    nt.links.new(ao_nw.outputs["Color"], warm_nw.inputs["Color1"])
    hsv_nw = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_nw.inputs["Saturation"].default_value = 1.15
    hsv_nw.inputs["Value"].default_value = 0.96
    nt.links.new(warm_nw.outputs["Color"], hsv_nw.inputs["Color"])
    nt.links.new(hsv_nw.outputs["Color"], bsdf.inputs["Base Color"])
    mr_nw = nt.nodes.new("ShaderNodeMapRange")
    mr_nw.inputs["To Min"].default_value = 0.30
    mr_nw.inputs["To Max"].default_value = 0.54
    nt.links.new(t_nw_r.outputs["Color"], mr_nw.inputs["Value"])
    nt.links.new(mr_nw.outputs["Result"], bsdf.inputs["Roughness"])
    nm_nw = nt.nodes.new("ShaderNodeNormalMap")
    nm_nw.inputs["Strength"].default_value = 0.45
    nt.links.new(t_nw_n.outputs["Color"], nm_nw.inputs["Color"])
    nt.links.new(nm_nw.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # 11. Concreto escalon / rampa limpia + caja alarma roja + maceta/foliaje + persiana oscura
    m_conc = get_or_new("PB_Concreto_Escalon_Gris")
    bsdf = _principled(m_conc)
    _set_input(bsdf, ("Base Color",), (0.46, 0.47, 0.48, 1.0))
    _set_input(bsdf, ("Roughness",), 0.78)

    m_red = req("PB_RecP_Gabinete_Rojo")
    m_blinds = get_or_new("PB_Persiana_Oscura")
    bsdf = _principled(m_blinds)
    _set_input(bsdf, ("Base Color",), (0.04, 0.042, 0.048, 1.0))
    _set_input(bsdf, ("Roughness",), 0.50)

    m_pot = get_or_new("PB_Maceta_Terracota")
    bsdf = _principled(m_pot)
    _set_input(bsdf, ("Base Color",), (0.38, 0.16, 0.09, 1.0))
    _set_input(bsdf, ("Roughness",), 0.75)

    m_leaf = get_or_new("PB_Follaje_Verde")
    bsdf = _principled(m_leaf)
    _set_input(bsdf, ("Base Color",), (0.08, 0.24, 0.06, 1.0))
    _set_input(bsdf, ("Roughness",), 0.45)

    # 12. Decals PNG empaquetados (CEMA Oriente + INAC oficial)
    def make_decal_mat(mat_name: str, png_path: Path) -> bpy.types.Material:
        if not png_path.exists():
            raise RuntimeError(f"PNG decal no encontrado: {png_path}")
        mat = get_or_new(mat_name)
        mat.blend_method = "BLEND"
        if hasattr(mat, "shadow_method"):
            mat.shadow_method = "NONE"
        nt_d = mat.node_tree
        nt_d.nodes.clear()
        out_d = nt_d.nodes.new("ShaderNodeOutputMaterial")
        bsdf_d = nt_d.nodes.new("ShaderNodeBsdfPrincipled")
        _set_input(bsdf_d, ("Roughness",), 0.25)
        _set_input(bsdf_d, ("Specular IOR Level", "Specular"), 0.35)
        tex = nt_d.nodes.new("ShaderNodeTexImage")
        img = bpy.data.images.get(png_path.name)
        if img is None:
            img = bpy.data.images.load(str(png_path))
        else:
            img.filepath = str(png_path)
            img.reload()
        img.alpha_mode = "STRAIGHT"
        try:
            img.pack()
        except Exception:
            pass
        tex.image = img
        tex.extension = "CLIP"
        nt_d.links.new(tex.outputs["Color"], bsdf_d.inputs["Base Color"])
        nt_d.links.new(tex.outputs["Alpha"], bsdf_d.inputs["Alpha"])
        # Hacer la cara trasera 100% transparente en Cycles para evitar doble reflejo sobre el vidrio
        geom_d = nt_d.nodes.new("ShaderNodeNewGeometry")
        transp_d = nt_d.nodes.new("ShaderNodeBsdfTransparent")
        mix_d = nt_d.nodes.new("ShaderNodeMixShader")
        nt_d.links.new(geom_d.outputs["Backfacing"], mix_d.inputs["Fac"])
        nt_d.links.new(bsdf_d.outputs["BSDF"], mix_d.inputs[1])
        nt_d.links.new(transp_d.outputs["BSDF"], mix_d.inputs[2])
        nt_d.links.new(mix_d.outputs["Shader"], out_d.inputs["Surface"])
        return mat

    m_cema = make_decal_mat("PB_Decal_CEMA_Oriente", CEMA_PNG)
    m_inac = make_decal_mat("PB_Decal_INAC_Puerta", INAC_PNG)

    return {
        "liso": m_liso,
        "stucco": req("PB_RecP_Estuco_Pedroso_Renovado"),
        "joint": req("PB_RecP_Entrecalle_Sombra"),
        "floor": req("Bano_Piso_Granito_Gris.002"),
        "glass": m_glass,
        "alu": m_alu,
        "inox": m_inox,
        "white": m_white,
        "white_lacquer": req("RecP_Laca_Blanca_Mate", "PB_Pared_Blanca_Renovada"),
        "base": m_base,
        "ceil": m_ceil,
        "grid": m_grid,
        "led": m_led,
        "leather": m_leather,
        "wood": m_wood,
        "oak": req("RecP_Roble_Natural", "PB_Madera_Puerta_Marron"),
        "conc": m_conc,
        "red": m_red,
        "blinds": m_blinds,
        "pot": m_pot,
        "leaf": m_leaf,
        "cema_decal": m_cema,
        "inac_decal": m_inac,
    }


def _sync_floor_uv_1x1(ob: bpy.types.Object | None, inv_root: Matrix) -> None:
    if ob is None or ob.type != "MESH" or ob.data is None:
        return
    bpy.context.view_layer.update()
    uv_layer = ob.data.uv_layers.active or ob.data.uv_layers.new(name="UVMap")
    for poly in ob.data.polygons:
        for li in poly.loop_indices:
            vi = ob.data.loops[li].vertex_index
            pb = inv_root @ (ob.matrix_world @ ob.data.vertices[vi].co)
            uv_layer.data[li].uv = (pb.x - 9.34, pb.y - 4.84)
    ob.data.update()


def _create_area_light(
    name: str,
    pos_b: tuple[float, float, float],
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
    ob.rotation_euler = (0.0, 0.0, 0.0)
    ob.scale = (1.0, 1.0, 1.0)
    if hasattr(ob, "visible_camera"):
        ob.visible_camera = False
    return ob


def _build_modular_ceiling(
    name: str,
    x0: float, x1: float, y0: float, y1: float,
    z_ceil: float,
    led_cells: list[tuple[int, int]],  # indices exactos (ix, iy) de bahia 0.60 x 1.20 m
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
    root: bpy.types.Object,
) -> list[tuple[float, float]]:
    """Techo modular real 0.60 x 1.20 m celda por celda con luminarias LED empotradas en la reticula."""
    bm = bmesh.new()
    # mat 0 = ceil (losetas acusticas), mat 1 = grid (perfiles T), mat 2 = led (difusor empotrado)
    step_x, step_y = 0.60, 1.20
    # Centrar retícula dentro del vano
    nx = max(1, int(math.floor((x1 - x0) / step_x)))
    xs = [x0]
    rem_x = (x1 - x0) - nx * step_x
    x_first = x0 + 0.5 * rem_x
    if x_first - x0 > 0.05:
        xs.append(x_first)
    else:
        xs = [x0]
    xv = xs[-1] + step_x
    while xv < x1 - 0.05:
        xs.append(xv)
        xv += step_x
    xs.append(x1)

    ny = max(1, int(math.floor((y1 - y0) / step_y)))
    rem_y = (y1 - y0) - ny * step_y
    y_first = y0 + 0.5 * rem_y
    ys = [y0]
    if y_first - y0 > 0.05:
        ys.append(y_first)
    yv = ys[-1] + step_y
    while yv < y1 - 0.05:
        ys.append(yv)
        yv += step_y
    ys.append(y1)

    # Perfiles T (mat 1 = grid) en TODAS las lineas xs e ys
    bw = 0.022
    for xx in xs:
        _add_box(bm, max(x0, xx - bw * 0.5), min(x1, xx + bw * 0.5), y0, y1, z_ceil - 0.003, z_ceil + 0.005, mat_idx=1)
    for yy in ys:
        _add_box(bm, x0, x1, max(y0, yy - bw * 0.5), min(y1, yy + bw * 0.5), z_ceil - 0.003, z_ceil + 0.005, mat_idx=1)

    # Celdas individuales: loseta opaca O luminaria LED empotrada con marco aluminio hueco
    led_set = set(led_cells)
    lamp_centers: list[tuple[float, float]] = []
    inset = 0.009
    fw = 0.024
    for ix in range(len(xs) - 1):
        cx0, cx1 = xs[ix] + inset, xs[ix + 1] - inset
        if cx1 - cx0 < 0.03:
            continue
        for iy in range(len(ys) - 1):
            cy0, cy1 = ys[iy] + inset, ys[iy + 1] - inset
            if cy1 - cy0 < 0.03:
                continue
            if (ix, iy) in led_set:
                # Luminaria LED empotrada HACIA ARRIBA dentro del hueco de la loseta (sin colgar)
                _add_box(bm, cx0, cx0 + fw, cy0, cy1, z_ceil + 0.003, z_ceil + 0.045, mat_idx=1)
                _add_box(bm, cx1 - fw, cx1, cy0, cy1, z_ceil + 0.003, z_ceil + 0.045, mat_idx=1)
                _add_box(bm, cx0 + fw, cx1 - fw, cy0, cy0 + fw, z_ceil + 0.003, z_ceil + 0.045, mat_idx=1)
                _add_box(bm, cx0 + fw, cx1 - fw, cy1 - fw, cy1, z_ceil + 0.003, z_ceil + 0.045, mat_idx=1)
                # Difusor LED empotrado (recesado 7 mm sobre el ala T)
                _add_box(bm, cx0 + fw, cx1 - fw, cy0 + fw, cy1 - fw, z_ceil + 0.007, z_ceil + 0.016, mat_idx=2)
                # Tapa trasera opaca para evitar fuga de luz superior
                _add_box(bm, cx0, cx1, cy0, cy1, z_ceil + 0.042, z_ceil + 0.052, mat_idx=0)
                lamp_centers.append((0.5 * (cx0 + cx1), 0.5 * (cy0 + cy1)))
            else:
                # Loseta blanca acustica apoyada sobre las alas T
                _add_box(bm, cx0, cx1, cy0, cy1, z_ceil + 0.003, z_ceil + 0.024, mat_idx=0)

    _finalize_mesh(name, bm, [mats["ceil"], mats["grid"], mats["led"]], col, root, uv_scale=1.2)
    print(f"Techo {name}: celdas={len(xs)-1}x{len(ys)-1}, lamparas_empotradas={len(lamp_centers)} -> {[(round(a,2), round(b,2)) for a,b in lamp_centers]}")
    return lamp_centers


def _build_modular_ceiling_union(
    name: str,
    regions: list[tuple[float, float, float, float]],  # (x0, x1, y0, y1)
    grid_origin: tuple[float, float],
    z_ceil: float,
    led_targets: list[tuple[float, float]],
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
    root: bpy.types.Object,
) -> list[tuple[float, float]]:
    """Techo modular continuo 0.60 x 1.20 m sobre una union de rectangulos en fase compartida."""
    bm = bmesh.new()
    step_x, step_y = 0.60, 1.20
    gx0, gy0 = grid_origin
    min_x = min(r[0] for r in regions)
    max_x = max(r[1] for r in regions)
    min_y = min(r[2] for r in regions)
    max_y = max(r[3] for r in regions)

    def _dedup(vals: list[float], tol: float = 0.005) -> list[float]:
        out: list[float] = []
        for v in sorted(vals):
            if not out or abs(v - out[-1]) > tol:
                out.append(v)
        return out

    def _is_grid_line(val: float, origin: float, step: float, tol: float = 0.01) -> bool:
        rem = (val - origin) % step
        return rem < tol or (step - rem) < tol

    def _in_regions(cx: float, cy: float) -> bool:
        for rx0, rx1, ry0, ry1 in regions:
            if rx0 - 1e-5 <= cx <= rx1 + 1e-5 and ry0 - 1e-5 <= cy <= ry1 + 1e-5:
                return True
        return False

    # Lineas puras de reticula dentro del envolvente
    kx0 = int(math.floor((min_x - gx0) / step_x))
    kx1 = int(math.ceil((max_x - gx0) / step_x))
    grid_xs = [gx0 + k * step_x for k in range(kx0, kx1 + 1) if min_x + 0.005 < gx0 + k * step_x < max_x - 0.005]
    ky0 = int(math.floor((min_y - gy0) / step_y))
    ky1 = int(math.ceil((max_y - gy0) / step_y))
    grid_ys = [gy0 + k * step_y for k in range(ky0, ky1 + 1) if min_y + 0.005 < gy0 + k * step_y < max_y - 0.005]

    all_xs = _dedup(grid_xs + [v for r in regions for v in (r[0], r[1])])
    all_ys = _dedup(grid_ys + [v for r in regions for v in (r[2], r[3])])

    nx = len(all_xs) - 1
    ny = len(all_ys) - 1
    active = [
        [_in_regions(0.5 * (all_xs[ix] + all_xs[ix + 1]), 0.5 * (all_ys[iy] + all_ys[iy + 1])) for iy in range(ny)]
        for ix in range(nx)
    ]

    # Perfiles T (mat 1): SOLO sobre lineas de reticula reales o perimetros exteriores (nunca en Y=24.02 ni X=3.95 internos)
    bw = 0.022
    for iy, yy in enumerate(all_ys):
        is_g = _is_grid_line(yy, gy0, step_y)
        run_start: float | None = None
        for ix in range(nx):
            up = active[ix][iy] if iy < ny else False
            dn = active[ix][iy - 1] if iy > 0 else False
            draw_seg = (is_g and (up or dn)) or (up != dn)
            if draw_seg:
                if run_start is None:
                    run_start = all_xs[ix]
            elif run_start is not None:
                _add_box(bm, run_start, all_xs[ix], yy - bw * 0.5, yy + bw * 0.5, z_ceil - 0.003, z_ceil + 0.005, mat_idx=1)
                run_start = None
        if run_start is not None:
            _add_box(bm, run_start, all_xs[-1], yy - bw * 0.5, yy + bw * 0.5, z_ceil - 0.003, z_ceil + 0.005, mat_idx=1)

    for ix, xx in enumerate(all_xs):
        is_g = _is_grid_line(xx, gx0, step_x)
        run_start = None
        for iy in range(ny):
            rt = active[ix][iy] if ix < nx else False
            lf = active[ix - 1][iy] if ix > 0 else False
            draw_seg = (is_g and (rt or lf)) or (rt != lf)
            if draw_seg:
                if run_start is None:
                    run_start = all_ys[iy]
            elif run_start is not None:
                _add_box(bm, xx - bw * 0.5, xx + bw * 0.5, run_start, all_ys[iy], z_ceil - 0.003, z_ceil + 0.005, mat_idx=1)
                run_start = None
        if run_start is not None:
            _add_box(bm, xx - bw * 0.5, xx + bw * 0.5, run_start, all_ys[-1], z_ceil - 0.003, z_ceil + 0.005, mat_idx=1)

    # Identificar bahias puras de reticula para fusionar losetas continuas y ubicar LEDs
    pure_xs = _dedup([min_x] + grid_xs + [max_x])
    pure_ys = _dedup([min_y] + grid_ys + [max_y])

    def _sub_indices(vals: list[float], lo: float, hi: float) -> list[int]:
        return [i for i in range(len(vals) - 1) if vals[i] >= lo - 1e-4 and vals[i + 1] <= hi + 1e-4]

    # Mapear cada led_target a la bahia pura completa (dx>=0.50, dy>=1.00) que lo contiene
    led_bays: set[tuple[int, int]] = set()
    for tx, ty in led_targets:
        placed = False
        for px_i in range(len(pure_xs) - 1):
            bx0, bx1 = pure_xs[px_i], pure_xs[px_i + 1]
            if not (bx0 - 1e-4 <= tx <= bx1 + 1e-4 and (bx1 - bx0) >= 0.50):
                continue
            for py_i in range(len(pure_ys) - 1):
                by0, by1 = pure_ys[py_i], pure_ys[py_i + 1]
                if not (by0 - 1e-4 <= ty <= by1 + 1e-4 and (by1 - by0) >= 1.00):
                    continue
                sxs = _sub_indices(all_xs, bx0, bx1)
                sys_ = _sub_indices(all_ys, by0, by1)
                if sxs and sys_ and all(active[sx][sy] for sx in sxs for sy in sys_):
                    led_bays.add((px_i, py_i))
                    placed = True
                    break
            if placed:
                break
        if not placed:
            print(f"[WARN] LED target sin bahia completa activa en {name}: ({tx:.3f}, {ty:.3f})")

    inset = 0.009
    fw = 0.024
    lamp_centers: list[tuple[float, float]] = []
    for px_i in range(len(pure_xs) - 1):
        bx0, bx1 = pure_xs[px_i], pure_xs[px_i + 1]
        sxs = _sub_indices(all_xs, bx0, bx1)
        for py_i in range(len(pure_ys) - 1):
            by0, by1 = pure_ys[py_i], pure_ys[py_i + 1]
            sys_ = _sub_indices(all_ys, by0, by1)
            if not sxs or not sys_:
                continue
            if (px_i, py_i) in led_bays:
                cx0, cx1 = bx0 + inset, bx1 - inset
                cy0, cy1 = by0 + inset, by1 - inset
                _add_box(bm, cx0, cx0 + fw, cy0, cy1, z_ceil + 0.003, z_ceil + 0.045, mat_idx=1)
                _add_box(bm, cx1 - fw, cx1, cy0, cy1, z_ceil + 0.003, z_ceil + 0.045, mat_idx=1)
                _add_box(bm, cx0 + fw, cx1 - fw, cy0, cy0 + fw, z_ceil + 0.003, z_ceil + 0.045, mat_idx=1)
                _add_box(bm, cx0 + fw, cx1 - fw, cy1 - fw, cy1, z_ceil + 0.003, z_ceil + 0.045, mat_idx=1)
                _add_box(bm, cx0 + fw, cx1 - fw, cy0 + fw, cy1 - fw, z_ceil + 0.007, z_ceil + 0.016, mat_idx=2)
                _add_box(bm, cx0, cx1, cy0, cy1, z_ceil + 0.042, z_ceil + 0.052, mat_idx=0)
                lamp_centers.append((0.5 * (cx0 + cx1), 0.5 * (cy0 + cy1)))
                continue

            if all(active[sx][sy] for sx in sxs for sy in sys_):
                # Bahia pura 100% activa -> UNA unica loseta continua sin juntas falsas
                tx0, tx1 = bx0 + inset, bx1 - inset
                ty0, ty1 = by0 + inset, by1 - inset
                if tx1 - tx0 >= 0.03 and ty1 - ty0 >= 0.03:
                    _add_box(bm, tx0, tx1, ty0, ty1, z_ceil + 0.003, z_ceil + 0.024, mat_idx=0)
            else:
                # Bahia parcial en contorno: inset solo en aristas que tienen perfil T
                for sx in sxs:
                    for sy in sys_:
                        if not active[sx][sy]:
                            continue
                        x_lo, x_hi = all_xs[sx], all_xs[sx + 1]
                        y_lo, y_hi = all_ys[sy], all_ys[sy + 1]
                        bar_l = _is_grid_line(x_lo, gx0, step_x) or (sx == 0 or not active[sx - 1][sy])
                        bar_r = _is_grid_line(x_hi, gx0, step_x) or (sx == nx - 1 or not active[sx + 1][sy])
                        bar_b = _is_grid_line(y_lo, gy0, step_y) or (sy == 0 or not active[sx][sy - 1])
                        bar_t = _is_grid_line(y_hi, gy0, step_y) or (sy == ny - 1 or not active[sx][sy + 1])
                        tx0 = x_lo + (inset if bar_l else 0.0)
                        tx1 = x_hi - (inset if bar_r else 0.0)
                        ty0 = y_lo + (inset if bar_b else 0.0)
                        ty1 = y_hi - (inset if bar_t else 0.0)
                        if tx1 - tx0 >= 0.01 and ty1 - ty0 >= 0.01:
                            _add_box(bm, tx0, tx1, ty0, ty1, z_ceil + 0.003, z_ceil + 0.024, mat_idx=0)

    _finalize_mesh(name, bm, [mats["ceil"], mats["grid"], mats["led"]], col, root, uv_scale=1.2)
    print(f"Techo union {name}: regiones={len(regions)}, Z={z_ceil:.2f}m, lamparas_empotradas={len(lamp_centers)} -> {[(round(a,3), round(b,3)) for a,b in lamp_centers]}")
    return lamp_centers


def _build_black_bench_4(
    name: str,
    x_back: float,
    y0: float, y1: float,
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
    root: bpy.types.Object,
) -> None:
    """Banca de 4 puestos NEGRA acolchada mirando hacia -X (IMG_5708)."""
    bm = bmesh.new()
    # mat 0 = alu (estructura negra), mat 1 = leather (asientos y respaldos acolchados negros)
    # Viga horizontal y patas
    _add_box(bm, x_back - 0.34, x_back - 0.28, y0 + 0.14, y1 - 0.14, 0.30, 0.35, mat_idx=0)
    for py in (y0 + 0.20, 0.5 * (y0 + y1), y1 - 0.20):
        _add_box(bm, x_back - 0.56, x_back - 0.06, py - 0.03, py + 0.03, 0.00, 0.04, mat_idx=0)
        _add_box(bm, x_back - 0.33, x_back - 0.29, py - 0.025, py + 0.025, 0.04, 0.32, mat_idx=0)

    n = 4
    span = y1 - y0
    pitch = span / n
    seat_w = pitch - 0.07
    for i in range(n):
        sy0 = y0 + i * pitch + 0.035
        sy1 = sy0 + seat_w
        # Soporte asiento/respaldo
        _add_box(bm, x_back - 0.52, x_back - 0.08, sy0, sy1, 0.40, 0.46, mat_idx=1)
        # Borde delantero redondeado simulado
        _add_box(bm, x_back - 0.54, x_back - 0.51, sy0 + 0.01, sy1 - 0.01, 0.39, 0.45, mat_idx=1)
        # Respaldo inclinado suave
        _add_box(bm, x_back - 0.14, x_back - 0.05, sy0, sy1, 0.46, 0.84, mat_idx=1)
        # Apoyabrazos laterales en extremos e intermedios
        if i == 0:
            _add_box(bm, x_back - 0.48, x_back - 0.10, sy0 - 0.03, sy0 + 0.005, 0.57, 0.60, mat_idx=0)
            _add_box(bm, x_back - 0.24, x_back - 0.20, sy0 - 0.03, sy0 + 0.005, 0.42, 0.58, mat_idx=0)
        _add_box(bm, x_back - 0.48, x_back - 0.10, sy1 - 0.005, sy1 + 0.03, 0.57, 0.60, mat_idx=0)
        _add_box(bm, x_back - 0.24, x_back - 0.20, sy1 - 0.005, sy1 + 0.03, 0.42, 0.58, mat_idx=0)

    _finalize_mesh(name, bm, [mats["alu"], mats["leather"]], col, root, uv_scale=0.5)


def _create_decal_quad(
    name: str,
    p_bl: Vector, p_br: Vector, p_tr: Vector, p_tl: Vector,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    root: bpy.types.Object,
) -> bpy.types.Object:
    """Quad decal con UV [0,1]x[0,1] sin espejo (visto desde el lado normal)."""
    bm = bmesh.new()
    v0 = bm.verts.new(p_bl)
    v1 = bm.verts.new(p_br)
    v2 = bm.verts.new(p_tr)
    v3 = bm.verts.new(p_tl)
    f = bm.faces.new((v0, v1, v2, v3))
    f.material_index = 0
    uv_layer = bm.loops.layers.uv.verify()
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for loop, uv in zip(f.loops, uvs):
        loop[uv_layer].uv = uv
    me = bpy.data.meshes.new(name)
    me.materials.append(mat)
    bm.to_mesh(me)
    bm.free()
    me.update()
    ob = bpy.data.objects.new(name, me)
    _link_to_col_root(ob, col, root)
    if hasattr(ob, "visible_shadow"):
        ob.visible_shadow = False
    return ob


def _build_framed_glass_panel(
    bm: bmesh.types.BMesh,
    x0: float, x1: float,
    y0: float, y1: float,
    z0: float, z1: float,
    t_frame: float = 0.045,
    axis: str = "X",  # normal axis of glass ("X" = YZ plane, "Y" = XZ plane)
    mat_alu: int = 0,
    mat_glass: int = 1,
) -> None:
    if axis == "X":
        xc = 0.5 * (x0 + x1)
        _add_box(bm, x0, x1, y0, y0 + t_frame, z0, z1, mat_idx=mat_alu)
        _add_box(bm, x0, x1, y1 - t_frame, y1, z0, z1, mat_idx=mat_alu)
        _add_box(bm, x0, x1, y0 + t_frame, y1 - t_frame, z0, z0 + t_frame, mat_idx=mat_alu)
        _add_box(bm, x0, x1, y0 + t_frame, y1 - t_frame, z1 - t_frame, z1, mat_idx=mat_alu)
        _add_box(bm, xc - 0.008, xc + 0.008, y0 + t_frame, y1 - t_frame, z0 + t_frame, z1 - t_frame, mat_idx=mat_glass)
    else:
        yc = 0.5 * (y0 + y1)
        _add_box(bm, x0, x0 + t_frame, y0, y1, z0, z1, mat_idx=mat_alu)
        _add_box(bm, x1 - t_frame, x1, y0, y1, z0, z1, mat_idx=mat_alu)
        _add_box(bm, x0 + t_frame, x1 - t_frame, y0, y1, z0, z0 + t_frame, mat_idx=mat_alu)
        _add_box(bm, x0 + t_frame, x1 - t_frame, y0, y1, z1 - t_frame, z1, mat_idx=mat_alu)
        _add_box(bm, x0 + t_frame, x1 - t_frame, yc - 0.008, yc + 0.008, z0 + t_frame, z1 - t_frame, mat_idx=mat_glass)


def main() -> int:
    blend_path = bpy.data.filepath
    if not blend_path:
        raise RuntimeError("Abrir 10_MAESTRO_REALISMO_L4.blend antes de ejecutar.")
    norm = blend_path.replace("\\", "/")
    if "09_MAESTRO_REALISMO.blend" in norm or "11_MAESTRO_STORYBOARD" in norm:
        raise RuntimeError(f"Archivo protegido, abortando: {blend_path}")

    root = bpy.data.objects.get(ROOT_NAME)
    col_pb = bpy.data.collections.get(COL_PB_NAME)
    col_led = bpy.data.collections.get(COL_LED_NAME) or col_pb
    assert root is not None and col_pb is not None, "Root o coleccion PB no encontrada."
    inv_root = root.matrix_world.inverted()

    # 0. Idempotencia: borrar objetos PB_PP_* y PB_RecP_BK_* previos
    for ob in list(bpy.data.objects):
        if ob.name.startswith("PB_PP_") or ob.name.startswith("PB_RecP_BK_"):
            _remove_obj(ob)

    # 1. Materiales (incluyendo PNG decals empaquetados y texturas PolyHaven 2K)
    mats = _create_materials()

    # 2. Ocultar geometria obsoleta
    hidden_count = 0
    for nm in HIDE_OBJECTS:
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            ob.hide_viewport = True
            ob.hide_render = True
            hidden_count += 1
    # Ocultar todas las hojas Plane.* de la mata izquierda de Recepcion
    for ob in bpy.data.objects:
        if ob.type == "MESH" and ob.name.startswith("Plane."):
            b = _bbox_root(ob, inv_root)
            if b[1] >= 3.40 and b[0] <= 4.70 and b[3] >= 0.35 and b[2] <= 1.60 and b[5] >= 0.00 and b[4] <= 2.30:
                ob.hide_viewport = True
                ob.hide_render = True
                hidden_count += 1
    print(f"Ocultados {hidden_count} objetos obsoletos (incl. mata Recepcion).")

    # 3. FASE 0 — Muro Fondo Recepcion (PolyHaven painted_plaster_wall, Z=3.68 m) + tope meson biselado (oak_veneer_01)
    muro_fondo = bpy.data.objects.get("RecP_Muro_Concreto_Fondo")
    assert muro_fondo is not None, "Falta RecP_Muro_Concreto_Fondo"
    muro_fondo.hide_viewport = False
    muro_fondo.hide_render = False
    _replace_obj_box_local_b(muro_fondo, root, 3.52, 3.59, 0.52, 4.84, 0.00, 3.68, override_mat=mats["liso"], uv_scale=2.0)

    pas_e = bpy.data.objects.get("IUAC_Pasaje_Muro_Este")
    if pas_e is not None:
        pas_e.hide_viewport = False
        pas_e.hide_render = False
        _replace_obj_box_local_b(pas_e, root, 3.40, 3.52, 0.45, 4.84, 0.00, 3.68, uv_scale=1.0)

    # Reconstruir tope del meson con bisel sutil 4 mm y veta PolyHaven oak_veneer_01 a lo largo de Y
    tope_ob = bpy.data.objects.get("RecP_Mostrador_Tope_Roble")
    if tope_ob is not None and tope_ob.type == "MESH":
        r_to_l = tope_ob.matrix_world.inverted() @ root.matrix_world
        bm_tp = bmesh.new()
        _add_box(bm_tp, 4.48, 5.18, 1.34, 4.85, 0.94, 1.00, mat_idx=0)
        bmesh.ops.bevel(bm_tp, geom=list(bm_tp.edges), offset=0.004, segments=2, affect="EDGES", clamp_overlap=True)
        bmesh.ops.recalc_face_normals(bm_tp, faces=bm_tp.faces)
        uv_tp = bm_tp.loops.layers.uv.verify()
        for f in bm_tp.faces:
            n = f.normal
            for loop in f.loops:
                co = loop.vert.co
                if abs(n.z) >= abs(n.x) and abs(n.z) >= abs(n.y):
                    loop[uv_tp].uv = (co.y / 0.85, co.x / 0.85)
                elif abs(n.x) >= abs(n.y):
                    loop[uv_tp].uv = (co.y / 0.85, co.z / 0.45)
                else:
                    loop[uv_tp].uv = (co.x / 0.85, co.z / 0.45)
        for v in bm_tp.verts:
            v.co = r_to_l @ v.co
        tope_ob.data.materials.clear()
        tope_ob.data.materials.append(mats["oak"])
        bm_tp.to_mesh(tope_ob.data)
        bm_tp.free()
        tope_ob.data.update()

    # 3b. Escalar y centrar simetricamente logos 3D IUAC + INAC sobre toda la pared Y[0.52, 4.84]
    def _group_bbox_local_b(root_ob: bpy.types.Object) -> tuple[float, float, float, float, float, float]:
        bpy.context.view_layer.update()
        meshes = [c for c in root_ob.children_recursive if c.type == "MESH"]
        if not meshes and root_ob.type == "MESH":
            meshes = [root_ob]
        xs, ys, zs = [], [], []
        for m in meshes:
            b = _bbox_root(m, inv_root)
            xs.extend((b[0], b[1])); ys.extend((b[2], b[3])); zs.extend((b[4], b[5]))
        return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))

    def _fit_logo_sym(root_name: str, target_w_y: float, target_cy: float, target_cz: float, wall_x: float = 3.590) -> None:
        lob = bpy.data.objects.get(root_name)
        if lob is None:
            print(f"[WARN] Logo no encontrado: {root_name}")
            return
        b = _group_bbox_local_b(lob)
        cur_w = b[3] - b[2]
        if cur_w > 0.05 and abs(target_w_y - cur_w) > 0.01:
            factor = target_w_y / cur_w
            lob.scale = tuple(s * factor for s in lob.scale)
            bpy.context.view_layer.update()
            b = _group_bbox_local_b(lob)
        dx = wall_x - b[0]
        dy = target_cy - 0.5 * (b[2] + b[3])
        dz = target_cz - 0.5 * (b[4] + b[5])
        delta_w = root.matrix_world.to_3x3() @ Vector((dx, dy, dz))
        mw = lob.matrix_world.copy()
        mw.translation += delta_w
        lob.matrix_world = mw
        bpy.context.view_layer.update()
        bf = _group_bbox_local_b(lob)
        print(f"Logo {root_name}: W={bf[3]-bf[2]:.3f}m H={bf[5]-bf[4]:.3f}m X[{bf[0]:.3f},{bf[1]:.3f}] Y[{bf[2]:.3f},{bf[3]:.3f}] Z[{bf[4]:.3f},{bf[5]:.3f}]")

    _fit_logo_sym("Logo_IUAC_Root.001", target_w_y=1.42, target_cy=1.75, target_cz=2.28, wall_x=3.590)
    _fit_logo_sym("Logo_INAC_Root", target_w_y=1.52, target_cy=3.56, target_cz=2.28, wall_x=3.590)

    # 3c. Importar props realistas de BlenderKit sobre el meson de Recepcion (Z_min=1.000 m)
    def _import_bk_asset(
        prefix: str,
        asset_path: Path,
        target_xy: tuple[float, float],
        target_max_dim: float,
        rot_z_deg: float = 0.0,
        z_floor: float = 1.000,
    ) -> list[bpy.types.Object]:
        if not asset_path.exists():
            print(f"[WARN] Asset BK no encontrado: {asset_path}")
            return []
        before = set(bpy.data.objects)
        try:
            if asset_path.suffix.lower() == ".blend":
                with bpy.data.libraries.load(str(asset_path), link=False) as (data_from, data_to):
                    data_to.objects = data_from.objects
                for o in data_to.objects:
                    if o is not None:
                        col_pb.objects.link(o)
            elif asset_path.suffix.lower() == ".glb":
                bpy.ops.import_scene.gltf(filepath=str(asset_path))
            else:
                return []
        except Exception as exc:
            print(f"[WARN] Error importando {asset_path.name}: {exc}")
            return []

        new_objs = [o for o in bpy.data.objects if o not in before]
        mesh_objs = [o for o in new_objs if o.type == "MESH"]
        if not mesh_objs:
            for o in new_objs:
                _remove_obj(o)
            return []

        # Descartar luces/camaras/empties extra no usados, crear empty root controlado en Local-B
        ctrl = bpy.data.objects.new(f"PB_RecP_BK_{prefix}_Root", None)
        col_pb.objects.link(ctrl)
        ctrl.parent = root
        ctrl.matrix_parent_inverse = Matrix.Identity(4)
        ctrl.location = (0.0, 0.0, 0.0)
        ctrl.rotation_euler = (0.0, 0.0, 0.0)
        ctrl.scale = (1.0, 1.0, 1.0)
        bpy.context.view_layer.update()

        keep_set = set(mesh_objs)
        for o in new_objs:
            if o.type in ("CAMERA", "LIGHT"):
                _remove_obj(o)
                continue
            if o.parent not in new_objs:
                mw_keep = o.matrix_world.copy()
                for c in list(o.users_collection):
                    c.objects.unlink(o)
                col_pb.objects.link(o)
                o.parent = ctrl
                o.matrix_world = mw_keep
            if o in keep_set:
                for c in list(o.users_collection):
                    c.objects.unlink(o)
                col_pb.objects.link(o)
                o.hide_viewport = False
                o.hide_render = False
                if not o.name.startswith("PB_RecP_BK_"):
                    o.name = f"PB_RecP_BK_{prefix}_{o.name}"
                # Relinkear texturas PNG extraidas de GLB (Draco/embedded dejan image vacia en Blender 3.6) y empaquetar
                glb_tex_map: dict[str, tuple[Path, str]] = {}
                if prefix == "DeskLamp":
                    td = BK_REC_DIR / "bk_minimalist_led_lamp_tex"
                    glb_tex_map = {
                        "lamp2_mat.001_BaseColor": (td / "lamp2_mat.001_BaseColor.png", "sRGB"),
                        "lamp2_mat.001_Emissive": (td / "lamp2_mat.001_Emissive.png", "sRGB"),
                        "lamp2_mat.001_Metallic": (td / "lamp2_mat.001_Metallic.png-lamp2_mat.001_Roughness.png", "Non-Color"),
                        "lamp2_mat.001_Normal": (td / "lamp2_mat.001_Normal.png", "Non-Color"),
                    }
                elif prefix == "IPPhone":
                    td = BK_REC_DIR / "bk_ip_phone_white_tex"
                    glb_tex_map = {
                        "VideoPhone_material_BaseColor": (td / "VideoPhone_material_BaseColor.png", "sRGB"),
                        "VideoPhone_material_Metallic": (td / "VideoPhone_material_Metallic.png-VideoPhone_material_Roughness.png", "Non-Color"),
                        "VideoPhone_material_Normal": (td / "VideoPhone_material_Normal.png", "Non-Color"),
                    }

                def _load_disk_img_packed(p: Path, cs: str) -> bpy.types.Image:
                    p_norm = str(p).replace("\\", "/").lower()
                    for cand in bpy.data.images:
                        if cand.filepath.replace("\\", "/").lower() == p_norm and tuple(cand.size) != (0, 0):
                            cand.colorspace_settings.name = cs
                            if cand.packed_file is None:
                                try:
                                    cand.pack()
                                except Exception:
                                    pass
                            return cand
                    im = bpy.data.images.load(str(p), check_existing=False)
                    im.colorspace_settings.name = cs
                    try:
                        im.pack()
                    except Exception:
                        pass
                    return im

                # Limpiar materiales de MonitorDell con texturas externas faltantes y empaquetar las validas
                clean_dell_housing = None
                if prefix == "MonitorDell":
                    for cand_m in bpy.data.materials:
                        if (cand_m.name == "metallic paint" or cand_m.name.startswith("metallic paint.")) and "logo" not in cand_m.name:
                            has_bad = False
                            if cand_m.use_nodes and cand_m.node_tree:
                                for nn in cand_m.node_tree.nodes:
                                    if nn.type == "TEX_IMAGE" and (nn.image is None or tuple(nn.image.size) == (0, 0)):
                                        has_bad = True
                            if not has_bad:
                                clean_dell_housing = cand_m
                                break

                for si, mat in enumerate(o.data.materials):
                    if not mat:
                        continue
                    if prefix == "MonitorDell" and mat.name.startswith("metallic paint.logo"):
                        if clean_dell_housing is not None:
                            o.data.materials[si] = clean_dell_housing
                            continue
                        mat.use_nodes = True
                        nt_m = mat.node_tree
                        nt_m.nodes.clear()
                        out_m = nt_m.nodes.new("ShaderNodeOutputMaterial")
                        bsdf_m = nt_m.nodes.new("ShaderNodeBsdfPrincipled")
                        _set_input(bsdf_m, ("Base Color",), (0.56, 0.58, 0.60, 1.0))
                        _set_input(bsdf_m, ("Metallic",), 0.52)
                        _set_input(bsdf_m, ("Roughness",), 0.34)
                        _set_input(bsdf_m, ("Coat Weight", "Clearcoat"), 0.12)
                        nt_m.links.new(bsdf_m.outputs["BSDF"], out_m.inputs["Surface"])
                        continue
                    if prefix == "MonitorDell" and mat.name.startswith("Metal Aluminio preto"):
                        mat.use_nodes = True
                        nt_m = mat.node_tree
                        nt_m.nodes.clear()
                        out_m = nt_m.nodes.new("ShaderNodeOutputMaterial")
                        bsdf_m = nt_m.nodes.new("ShaderNodeBsdfPrincipled")
                        _set_input(bsdf_m, ("Base Color",), (0.04, 0.042, 0.046, 1.0))
                        _set_input(bsdf_m, ("Metallic",), 0.85)
                        _set_input(bsdf_m, ("Roughness",), 0.38)
                        nt_m.links.new(bsdf_m.outputs["BSDF"], out_m.inputs["Surface"])
                        continue
                    if mat.use_nodes and mat.node_tree:
                        for n in mat.node_tree.nodes:
                            if n.type == "TEX_IMAGE" and n.image is not None:
                                matched = False
                                for key, (png_p, cs) in glb_tex_map.items():
                                    if key in n.image.name and png_p.exists():
                                        n.image = _load_disk_img_packed(png_p, cs)
                                        matched = True
                                        break
                                if not matched:
                                    try:
                                        n.image.pack()
                                    except Exception:
                                        pass

        bpy.context.view_layer.update()
        # Normalizar escala segun mayor dimension de los meshes (en espacio mundo)
        def _ctrl_bb() -> tuple[float, float, float, float, float, float]:
            bpy.context.view_layer.update()
            xs, ys, zs = [], [], []
            for mo in mesh_objs:
                if mo.name in bpy.data.objects:
                    b = _bbox_root(mo, inv_root)
                    xs.extend((b[0], b[1])); ys.extend((b[2], b[3])); zs.extend((b[4], b[5]))
            return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))

        b0 = _ctrl_bb()
        cx0, cy0, cz0 = 0.5 * (b0[0] + b0[1]), 0.5 * (b0[2] + b0[3]), b0[4]
        max_d = max(b0[1] - b0[0], b0[3] - b0[2], b0[5] - b0[4])
        # Centrar hijos alrededor de origen de ctrl primero
        dw_c = root.matrix_world.to_3x3() @ Vector((-cx0, -cy0, -cz0))
        for ch in ctrl.children:
            mw = ch.matrix_world.copy()
            mw.translation += dw_c
            ch.matrix_world = mw
        if max_d > 1e-4:
            sc = target_max_dim / max_d
            ctrl.scale = (sc, sc, sc)
        # Usar rot_z_deg=0 para MonitorDell (y ajustar abajo si hace falta): en Blender 3.6 +90°
        ctrl.rotation_euler = (0.0, 0.0, math.radians(rot_z_deg))
        bpy.context.view_layer.update()
        bf = _ctrl_bb()
        # Si el monitor quedo con el lado ancho en X en vez de Y, girarlo 90° automatico
        if prefix == "MonitorDell" and (bf[1] - bf[0]) > (bf[3] - bf[2]):
            ctrl.rotation_euler = (0.0, 0.0, math.radians(rot_z_deg + 90.0))
            bpy.context.view_layer.update()
            bf = _ctrl_bb()
        # Normalizar orientacion final del monitor: comprobar con bbox que W sea en Y
        dx = target_xy[0] - 0.5 * (bf[0] + bf[1])
        dy = target_xy[1] - 0.5 * (bf[2] + bf[3])
        dz = z_floor - bf[4]
        ctrl.location = (ctrl.location.x + dx, ctrl.location.y + dy, ctrl.location.z + dz)
        bpy.context.view_layer.update()
        bf2 = _ctrl_bb()
        print(f"BK {prefix}: X[{bf2[0]:.3f},{bf2[1]:.3f}] Y[{bf2[2]:.3f},{bf2[3]:.3f}] Z[{bf2[4]:.3f},{bf2[5]:.3f}] objs={len(mesh_objs)}")
        return mesh_objs

    def _instance_existing_tpl(prefix: str, tpl_col_name: str, target_xy: tuple[float, float], rot_z_deg: float = 0.0, z_floor: float = 1.000) -> None:
        tpl_col = bpy.data.collections.get(tpl_col_name)
        if tpl_col is None:
            print(f"[WARN] Coleccion plantilla no encontrada: {tpl_col_name}")
            return
        emp = bpy.data.objects.new(f"PB_RecP_BK_{prefix}", None)
        emp.instance_type = "COLLECTION"
        emp.instance_collection = tpl_col
        col_pb.objects.link(emp)
        emp.parent = root
        emp.matrix_parent_inverse = Matrix.Identity(4)
        emp.rotation_euler = (0.0, 0.0, math.radians(rot_z_deg))
        meshes = [o for o in tpl_col.all_objects if o.type == "MESH"]
        if meshes:
            bpy.context.view_layer.update()
            xs, ys, zs = [], [], []
            for m in meshes:
                mw = m.matrix_world
                pts = [mw @ v.co for v in m.data.vertices]
                xs.extend(p.x for p in pts); ys.extend(p.y for p in pts); zs.extend(p.z for p in pts)
            cx = 0.5 * (min(xs) + max(xs))
            cy = 0.5 * (min(ys) + max(ys))
            z0 = min(zs)
            rz = math.radians(rot_z_deg)
            rx = cx * math.cos(rz) - cy * math.sin(rz)
            ry = cx * math.sin(rz) + cy * math.cos(rz)
            emp.location = (target_xy[0] - rx, target_xy[1] - ry, z_floor - z0)
            bpy.context.view_layer.update()
            print(f"BK Inst {prefix} ({tpl_col_name}): target={target_xy} z0={z0:.3f}")
        else:
            emp.location = (target_xy[0], target_xy[1], z_floor)

    # Monitor Dell 24" S2421HN — ancho 0.55 m en eje Y paralelo al meson (pantalla hacia -X)
    _import_bk_asset("MonitorDell", BK_REC_DIR / "bk_dell_monitor_24.blend", (4.84, 3.12), 0.55, rot_z_deg=0.0, z_floor=1.000)

    # Telefono IP blanco BlenderKit (ligeramente mas cerca del monitor tras quitar portalapices y lampara)
    phone_glb = BK_REC_DIR / "bk_ip_phone_white_png.glb"
    if not phone_glb.exists():
        phone_glb = BK_REC_DIR / "bk_ip_phone_white.glb"
    _import_bk_asset("IPPhone", phone_glb, (4.78, 2.42), 0.22, rot_z_deg=-68.0, z_floor=1.000)

    # Teclado + mouse BlenderKit ya existente en el blend
    _instance_existing_tpl("TecladoMouse", "Coord_Tpl_keyboard_mouse_black.002", (4.62, 3.12), rot_z_deg=-90.0, z_floor=1.000)

    # 3d. Rebalancear iluminacion de Recepcion (wash simetrico y suave sin punto caliente en esquina)
    l_wash = bpy.data.objects.get("PB_RecP_Luz_Logos_Wash")
    if l_wash is not None and l_wash.type == "LIGHT":
        l_wash.parent = root
        l_wash.matrix_parent_inverse = Matrix.Identity(4)
        l_wash.location = (4.65, 2.68, 3.58)
        l_wash.rotation_euler = (math.radians(18.0), 0.0, math.radians(90.0))
        l_wash.scale = (1.0, 1.0, 1.0)
        l_wash.data.shape = "RECTANGLE"
        l_wash.data.size = 3.90
        l_wash.data.size_y = 0.65
        l_wash.data.energy = 36.0
        l_wash.data.color = (1.0, 0.96, 0.91)
        if hasattr(l_wash, "visible_camera"):
            l_wash.visible_camera = False

    l_to = bpy.data.objects.get("PB_RecP_Luz_Techo_O")
    if l_to is not None and l_to.type == "LIGHT":
        l_to.parent = root
        l_to.matrix_parent_inverse = Matrix.Identity(4)
        l_to.location = (5.75, 2.68, 3.60)
        l_to.rotation_euler = (0.0, 0.0, 0.0)
        l_to.scale = (1.0, 1.0, 1.0)
        l_to.data.shape = "RECTANGLE"
        l_to.data.size = 2.80
        l_to.data.size_y = 3.40
        l_to.data.energy = 75.0
        l_to.data.color = (0.99, 0.97, 0.94)
        if hasattr(l_to, "visible_camera"):
            l_to.visible_camera = False

    l_tc = bpy.data.objects.get("PB_RecP_Luz_Techo_C")
    if l_tc is not None and l_tc.type == "LIGHT":
        l_tc.data.color = (0.99, 0.97, 0.94)
        if hasattr(l_tc, "visible_camera"):
            l_tc.visible_camera = False

    # 4. Recortar zocalos/desniveles/tabiques/techos de habitaciones vecinas para cero invasion
    def clip_west_infill(p: Vector) -> Vector | None:
        if 5.20 <= p.y < 9.00 and p.x < 12.10:
            return Vector((12.10, p.y, p.z))
        if 9.00 <= p.y <= 18.64 and p.x < 11.70:
            return Vector((11.70, p.y, p.z))
        return None

    for nm in ("Muros_Zocalo_Nivel_Infill", "Rodapies_Faltantes_Globales"):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            # Solo recortar los vertices dentro del corredor ensanchado (X in [10.80, 12.10])
            def clip_r(p: Vector) -> Vector | None:
                if 5.20 <= p.y < 9.00 and 10.60 <= p.x < 12.10:
                    return Vector((12.10, p.y, p.z))
                if 9.00 <= p.y <= 18.64 and 10.60 <= p.x < 11.70:
                    return Vector((11.70, p.y, p.z))
                return None
            mv = _transform_obj_verts_root(ob, root, clip_r)
            if mv:
                print(f"Recortados {mv} verts en {nm}")

    # Pisos y techos Este -> empujar borde Oeste a X=11.74 (Mesh_15 sin solapamiento), Mesh_32 a X=11.86 (no invade 2da Ent!)
    for nm, xmin_lo, xmin_hi in (
        ("Mesh_33", 12.10, 11.70),
        ("Mesh_32", 11.86, 11.86),
        ("Mesh_14", 11.70, 11.70),
        ("Mesh_15", 11.74, 11.74),
        ("Mesh_1074", 12.10, 11.86),
        ("Mesh_1067", 11.86, 11.86),
        ("Mesh_1056", 11.86, 11.86),
        ("Mesh_1047", 11.70, 11.70),
    ):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            def _clip(p: Vector, lo=xmin_lo, hi=xmin_hi) -> Vector | None:
                lim = lo if p.y < 9.0 else hi
                if p.x < lim:
                    return Vector((lim, p.y, p.z))
                return None
            _transform_obj_verts_root(ob, root, _clip)

    # Coves Este interiores dentro de Jefatura/Sec/Fox/Alcoba -> empujar si invaden X < 11.90
    for nm in ("Mesh_1077", "Mesh_1075", "Mesh_1076", "Mesh_1070", "Mesh_1068", "Mesh_1069",
               "Mesh_1059", "Mesh_1057", "Mesh_1058", "Mesh_1050", "Mesh_1048", "Mesh_1049"):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            _transform_obj_verts_root(ob, root, lambda p: Vector((11.96, p.y, p.z)) if p.x < 11.96 else None)

    # Tabiques Este (Jefatura Norte, Sec/Fox, Fox Norte, 2da Ent Norte, Alcoba, INAC Este)
    for nm, lim in (
        ("Mesh_426", 12.10), ("Mesh_427", 12.10),
        ("Mesh_384", 11.86), ("Mesh_385", 11.86),
        ("Mesh_379", 11.86), ("Mesh_380", 11.86),
        ("Mesh_307", 11.86), ("Mesh_308", 11.86),
        ("Mesh_320", 11.70), ("Mesh_321", 11.70),
        ("Mesh_305", 11.70), ("Mesh_306", 11.70),
    ):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            _transform_obj_verts_root(ob, root, lambda p, l=lim: Vector((l, p.y, p.z)) if p.x < l else None)

    # Pisos y techos Oeste (CEMA / Aula / Pasillo Cafeteria) -> empujar borde Este a X=6.00 (o 3.950 en Pasillo Caf/Baño NW para ensanchar Pasillo Auditorio a 2.00 m)
    for nm, xmax in (
        ("Mesh_7", 6.00), ("Mesh_8", 6.00),
        ("Mesh_10", 3.950), ("Mesh_11", 3.950), ("Mesh_28", 3.950),
        ("Mesh_1027", 6.00), ("Mesh_1036", 6.00),
        ("Mesh_1045", 3.950), ("Mesh_1162", 3.950),
        ("Mesh_1028", 5.90), ("Mesh_1029", 5.90), ("Mesh_1037", 5.90), ("Mesh_1038", 5.90),
    ):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            _transform_obj_verts_root(ob, root, lambda p, l=xmax: Vector((l, p.y, p.z)) if p.x > l else None)

    # Sellar borde Oeste de Techo_INAC hasta X=6.48 (antes empezaba en 6.94 bajo Techo_Pasillo_Auditorio)
    techo_inac = bpy.data.objects.get("Techo_INAC")
    if techo_inac is not None:
        mv_ti = _transform_obj_verts_root(techo_inac, root, lambda p: Vector((6.48, p.y, p.z)) if p.x < 7.10 else None)
        if mv_ti:
            print(f"Sellado borde Oeste Techo_INAC -> X=6.48 ({mv_ti} verts)")

    # Ensanchar Pasillo Auditorio a EXACTAMENTE 2.00 m (X[4.020, 6.020]): desplazar muro Oeste rigido (-0.490 m)
    # Solo mover padres de nivel superior para nunca duplicar desplazamiento en hijos (puertas, senaletica)
    m227_ref = bpy.data.objects.get("Mesh_227")
    if m227_ref is not None:
        dx_aud = 3.875 - _bbox_root(m227_ref, inv_root)[0]
        if abs(dx_aud) > 1e-4:
            delta_aud = root.matrix_world.to_3x3() @ Vector((dx_aud, 0.0, 0.0))
            aud_west_objs = (
                "Mesh_227", "Mesh_228", "Mesh_229", "Mesh_230", "Mesh_231", "Mesh_232", "Mesh_233", "Mesh_234",
                "Puerta_w_caf_e_0",
                "Mesh_208", "Mesh_209", "Mesh_210", "Mesh_211", "Mesh_212", "Mesh_213", "Mesh_214", "Mesh_215",
                "Mesh_216", "Mesh_217", "Mesh_218",
                "Puerta_w_ban_nw_e_0",
                "Senal_bano_nw_mixto",
            )
            moved_n = 0
            for _nm in aud_west_objs:
                _ob = bpy.data.objects.get(_nm)
                if _ob is not None:
                    mw = _ob.matrix_world.copy()
                    mw.translation += delta_aud
                    _ob.matrix_world = mw
                    moved_n += 1
            bpy.context.view_layer.update()
            print(f"Desplazado muro Oeste Pasillo Auditorio dx={dx_aud:+.3f} m ({moved_n} objs -> X_este=4.020 m)")

    # Recortar extremos Este de tabiques perpendiculares (Cafeteria/Bano NW/Auditorio Sur) al nuevo muro Oeste
    for nm, xmax in (
        ("Mesh_243", 4.020), ("Mesh_244", 4.020),
        ("Mesh_202", 3.875), ("Mesh_203", 3.875), ("Mesh_204", 3.875),
        ("Mesh_224", 3.950), ("Mesh_225", 3.950), ("Mesh_226", 3.950),
    ):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            _transform_obj_verts_root(ob, root, lambda p, l=xmax: Vector((l, p.y, p.z)) if p.x > l else None)

    # Extender hacia el Oeste el piso Auditorio hasta X=3.950 (muros viejos ocultos y reemplazados por PB_PP_Auditorio_Puertas)
    for nm in ("Mesh_29",):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            _transform_obj_verts_root(ob, root, lambda p: Vector((3.950, p.y, p.z)) if p.x < 4.50 else None)

    # Reubicar RIGIDAMENTE banca Cafeteria y lavamanos+espejo+3 pocetas Bano Noroeste (cero deformacion)
    banca_caf = bpy.data.objects.get("Recepcion_Banca_004_Real")
    if banca_caf is not None:
        dx_bc = _shift_group_abs_x([banca_caf], root, 3.160)
        if abs(dx_bc) > 1e-4:
            print(f"Desplazada Recepcion_Banca_004_Real dx={dx_bc:+.3f} m -> X_min=3.160")
    van_parent = bpy.data.objects.get("Bano_Lavamanos_005")
    m6586_ref = bpy.data.objects.get("Mesh_6586")
    if van_parent is not None and m6586_ref is not None:
        dx_van = 1.770 - _bbox_root(m6586_ref, inv_root)[0]
        if abs(dx_van) > 1e-4:
            delta_van = root.matrix_world.to_3x3() @ Vector((dx_van, 0.0, 0.0))
            mw = van_parent.matrix_world.copy()
            mw.translation += delta_van
            van_parent.matrix_world = mw
            bpy.context.view_layer.update()
            print(f"Desplazado Bano_Lavamanos_005 dx={dx_van:+.3f} m -> Mesh_6586 X_min=1.770")
    for lav_nm, lav_x in (("Bano_Lav005_Real_01", 2.120), ("Bano_Lav005_Real_02", 2.820), ("Bano_Lav005_Real_03", 3.520)):
        _lav = bpy.data.objects.get(lav_nm)
        if _lav is not None:
            bpy.context.view_layer.update()
            _cur = inv_root @ _lav.matrix_world.translation
            _dx = lav_x - _cur.x
            if abs(_dx) > 1e-4:
                _mw = _lav.matrix_world.copy()
                _mw.translation += root.matrix_world.to_3x3() @ Vector((_dx, 0.0, 0.0))
                _lav.matrix_world = _mw
                bpy.context.view_layer.update()
                print(f"Instancia {lav_nm} x: {_cur.x:.3f} -> {lav_x:.3f}")

    # Tabique CEMA / Aula interior (Mesh_167/168) -> recortar X<=6.00 y alinear en Y[11.00, 11.15]
    for nm in ("Mesh_167", "Mesh_168"):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            bb = _bbox_root(ob, inv_root)
            dy = 11.00 - bb[2]
            if abs(dy) > 1e-3:
                delta_w = root.matrix_world.to_3x3() @ Vector((0.0, dy, 0.0))
                mw = ob.matrix_world.copy()
                mw.translation += delta_w
                ob.matrix_world = mw
                bpy.context.view_layer.update()
            _transform_obj_verts_root(ob, root, lambda p: Vector((6.00, p.y, p.z)) if p.x > 6.00 else None)

    # Tabique Norte Aula nuevo (Y[18.50, 18.64], X[0.52, 6.00])
    bm_an = bmesh.new()
    _add_box(bm_an, 0.52, 6.00, 18.50, 18.64, 0.00, 3.06, mat_idx=0)
    _add_box(bm_an, 0.52, 6.00, 18.49, 18.65, 0.00, 0.10, mat_idx=1)
    _finalize_mesh("PB_PP_Tabique_Norte_Aula", bm_an, [mats["white"], mats["base"]], col_pb, root, uv_scale=2.2)

    # Reubicar pizarra flotante Mobiliario_whiteboard_001 (Mesh_1384/1385/1386) al ras (-Y) de PB_PP_Tabique_Norte_Aula
    wb_parent = bpy.data.objects.get("Mobiliario_whiteboard_001")
    wb_frame = bpy.data.objects.get("Mesh_1384")
    if wb_parent is not None and wb_frame is not None:
        bpy.context.view_layer.update()
        wb_bb = _bbox_root(wb_frame, inv_root)
        dy_wb = 18.500 - wb_bb[3]
        if abs(dy_wb) > 1e-4:
            delta_wb = root.matrix_world.to_3x3() @ Vector((0.0, dy_wb, 0.0))
            mw_wb = wb_parent.matrix_world.copy()
            mw_wb.translation += delta_wb
            wb_parent.matrix_world = mw_wb
            bpy.context.view_layer.update()
            wb_new = _bbox_root(wb_frame, inv_root)
            print(f"Reubicada Mobiliario_whiteboard_001 dy={dy_wb:+.3f} m -> L_Y=[{wb_new[2]:.3f}, {wb_new[3]:.3f}]")

    # Desplazar silla y escritorio docente dentro del aula (-Y) para despejar PB_PP_Tabique_Norte_Aula
    def _set_empty_abs_y(obj_name: str, target_y: float) -> None:
        ob = bpy.data.objects.get(obj_name)
        if ob is None:
            return
        bpy.context.view_layer.update()
        cur_b = inv_root @ ob.matrix_world.translation
        dy = target_y - cur_b.y
        if abs(dy) > 1e-4:
            delta_w = root.matrix_world.to_3x3() @ Vector((0.0, dy, 0.0))
            mw = ob.matrix_world.copy()
            mw.translation += delta_w
            ob.matrix_world = mw
            bpy.context.view_layer.update()
            print(f"Instancia {obj_name} y: {cur_b.y:.3f} -> {target_y:.3f}")

    _set_empty_abs_y("Silla_Docente_Aula_001_Inst", 18.100)
    _set_empty_abs_y("Escritorio_Oficina_Ejecutivo_001_Inst", 17.620)

    # Piso continuo CEMA/Aula/Pasillo Cafeteria + Primer Pasillo SIN solapamiento con Mesh_8 (Y<=19.44), Mesh_15 (X=11.74) ni Mesh_29 (Y=23.94)
    bm_fl = bmesh.new()
    _add_box(bm_fl, 6.00, 12.14, 4.84, 8.94, -0.10, 0.00, mat_idx=0)
    _add_box(bm_fl, 6.00, 11.74, 8.94, 23.94, -0.10, 0.00, mat_idx=0)
    _add_box(bm_fl, 3.95, 6.00, 19.44, 23.94, -0.10, 0.00, mat_idx=0)
    _finalize_mesh(
        "PB_PP_Piso_1x1m", bm_fl, [mats["floor"]], col_pb, root,
        custom_uv_fn=lambda co: (co.x - 9.34, co.y - 4.84),
    )

    # Sincronizar fase UV 1.00 x 1.00 m en losas vecinas (incluyendo Mesh_8 y Mesh_29 del Pasillo Auditorio!)
    for nm in ("Mesh_5", "Mesh_6", "Mesh_8", "Mesh_10", "Mesh_15", "Mesh_29"):
        _sync_floor_uv_1x1(bpy.data.objects.get(nm), inv_root)

    # Eliminar union vertical extrana en pared Oeste Pasillo Auditorio (alinear X>4.020 a plano unico X=4.020 + PolyHaven)
    for nm in ("Mesh_208", "Mesh_210", "Mesh_211", "Mesh_213", "Mesh_214", "Mesh_215", "Mesh_227", "Mesh_229", "Mesh_230"):
        ob = bpy.data.objects.get(nm)
        if ob is not None and ob.type == "MESH":
            _transform_obj_verts_root(ob, root, lambda p: Vector((4.020, p.y, p.z)) if p.x > 4.020 else None)
            if nm in ("Mesh_227", "Mesh_229", "Mesh_230", "Mesh_213", "Mesh_214", "Mesh_215"):
                ob.data.materials.clear()
                ob.data.materials.append(mats["white"])
                ob.data.update()
    # Sin faldón PB_PP_Faldon_Auditorio: PB_PP_Techo_Z3 continua plano a Z=2.68 m por Pasillo Auditorio y Cafeteria

    # Regiones XY (+0.15 m margen) del antiguo tabique Sur Hall Cafeteria (Mesh_169..171) para limpiar todo su rodapie huerfano
    old_caf_boxes: list[tuple[float, float, float, float]] = []
    for _nm in ("Mesh_169", "Mesh_170", "Mesh_171"):
        _ob = bpy.data.objects.get(_nm)
        if _ob is not None and _ob.type == "MESH" and _ob.data and _ob.data.vertices:
            _b = _bbox_root(_ob, inv_root)
            old_caf_boxes.append((_b[0] - 0.15, _b[1] + 0.15, _b[2] - 0.15, _b[3] + 0.15))

    def _is_orphan_corridor_rodapie(c: Vector) -> bool:
        if c.z >= 0.35:
            return False
        if 6.14 <= c.x <= 11.69 and 5.00 <= c.y <= 23.85:
            return True
        if 4.44 <= c.x <= 6.14 and 18.66 <= c.y <= 20.82:
            return True
        if 4.05 <= c.x <= 4.65 and 20.80 <= c.y <= 29.45:
            return True
        if 4.02 <= c.x <= 6.40 and 29.30 <= c.y <= 29.55:
            return True
        for x0, x1, y0, y1 in old_caf_boxes:
            if x0 <= c.x <= x1 and y0 <= c.y <= y1:
                return True
        return False

    # Eliminar definitivamente rodapies huerfanos del antiguo muro Oeste y tabique Hall Cafeteria
    rf = bpy.data.objects.get("Rodapies_Faltantes_Globales")
    if rf is not None and rf.type == "MESH" and rf.data is not None:
        bpy.context.view_layer.update()
        l2r = inv_root @ rf.matrix_world
        bm_rf = bmesh.new()
        bm_rf.from_mesh(rf.data)
        to_del = []
        for f in bm_rf.faces:
            c = l2r @ f.calc_center_median()
            if _is_orphan_corridor_rodapie(c):
                to_del.append(f)
        if to_del:
            bmesh.ops.delete(bm_rf, geom=to_del, context="FACES")
            bm_rf.to_mesh(rf.data)
            rf.data.update()
            print(f"Eliminadas {len(to_del)} caras huerfanas en Rodapies_Faltantes_Globales")
        bm_rf.free()

    # 5. Reubicar muebles vecinos con coordenadas absolutas (idempotente)
    sofa = bpy.data.objects.get("Recepcion_Sofa_001_Real")
    if sofa is not None:
        _shift_group_abs_x([sofa], root, 12.26)

    # Restaurar plantilla GA_* si fue desplazada en la corrida previa (antes estaba en X_min=-25.30 en Coord_Tpl_Gabinetes_Aereos)
    ga_objs = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("GA_")]
    if ga_objs:
        min_x = min(_bbox_root(o, inv_root)[0] for o in ga_objs)
        if min_x > 0.0:
            dx = _shift_group_abs_x(ga_objs, root, min_x - 37.200)
            print(f"Restaurada plantilla GA_* dx={dx:+.3f} m ({len(ga_objs)} objs)")

    # Reubicar instancias EMPTY exactas que atravesaban muros X=12.10 (Zona 1) y X=11.70 (Zona 3)
    def _set_empty_abs_x(obj_name: str, target_x: float) -> None:
        ob = bpy.data.objects.get(obj_name)
        if ob is None:
            return
        bpy.context.view_layer.update()
        cur_b = inv_root @ ob.matrix_world.translation
        dx = target_x - cur_b.x
        if abs(dx) > 1e-4:
            delta_w = root.matrix_world.to_3x3() @ Vector((dx, 0.0, 0.0))
            mw = ob.matrix_world.copy()
            mw.translation += delta_w
            ob.matrix_world = mw
            bpy.context.view_layer.update()
            print(f"Instancia {obj_name} x: {cur_b.x:.3f} -> {target_x:.3f}")

    _set_empty_abs_x("RecepDir_Butaca_01", 12.64)
    _set_empty_abs_x("RecepDir_Butaca_02", 12.64)
    _set_empty_abs_x("RecepDir_Mesa_Auxiliar", 12.60)
    _set_empty_abs_x("Coord_Priv_Gabinetes_Aereos", 11.90)
    _set_empty_abs_x("Coord_Priv_Credenza", 11.90)
    _set_empty_abs_x("Coord_Priv_Bandeja", 12.10)
    # Reubicar conjunto Coord_SO_* para que el escritorio L de madera no sobresalga detras del pilar "100%"
    _set_empty_abs_x("Coord_SO_Escritorio_L", 12.60)
    _set_empty_abs_x("Coord_SO_Silla_Ergo", 12.30)
    _set_empty_abs_x("Coord_SO_Bandeja", 12.97)
    _set_empty_abs_x("Coord_SO_Monitor", 13.07)
    _set_empty_abs_x("Coord_SO_Portalapices", 13.07)
    _set_empty_abs_x("Coord_SO_TecladoMouse", 12.84)
    _set_empty_abs_x("Coord_SO_Pizarra_Sur", 13.06)

    # Particion interna INAC (Mesh_262/263/264) alineada tras columna blanca X[5.95, 6.55] para despejar puerta vidrio
    inac_part = [bpy.data.objects.get(n) for n in ("Mesh_262", "Mesh_263", "Mesh_264")]
    inac_part = [o for o in inac_part if o is not None]
    if inac_part:
        min_x = min(_bbox_root(o, inv_root)[0] for o in inac_part)
        if min_x > 6.50:
            dx = _shift_group_abs_x(inac_part, root, 6.40)
            print(f"Desplazado tabique interno INAC Mesh_262..264 dx={dx:+.3f} m")

    recep_dir = [o for o in bpy.data.objects if o.name.startswith("RecepDir_")]
    if recep_dir:
        min_x = min(_bbox_root(o, inv_root)[0] for o in recep_dir)
        if min_x < 11.88:
            dx = _shift_group_abs_x(recep_dir, root, 11.90)
            print(f"Desplazado RecepDir_* dx={dx:+.3f} m")

    fox_wb = [bpy.data.objects.get(n) for n in ("Mesh_2329", "Mesh_2330", "Mesh_2331")]
    fox_wb = [o for o in fox_wb if o is not None]
    if fox_wb:
        dx = _shift_group_abs_x(fox_wb, root, 11.90)
        if abs(dx) > 1e-4:
            print(f"Desplazado pizarra Foxtrot dx={dx:+.3f} m")

    # 6. Actualizar PORTAL 0 (X[7.38, 10.80] = 3.42 m libre, Y[4.84, 5.34] = 0.50 m espesor, Z[0, 2.55])
    for nm in ("PB_RecP_Muro_Norte", "PB_RecP_Entrecalles_Norte", "PB_RecP_Rodapie_Norte",
               "PB_RecP_Portal_Marco_Blanco", "PB_RecP_Portal_Zocalo_Negro"):
        _remove_obj(bpy.data.objects.get(nm))

    # Muro Norte Portal 0 (cara Sur = estuco pedroso renovado, resto = blanco liso; sin caras coplanares con el marco)
    bm_p0 = bmesh.new()
    fm_p0 = {"south": 0, "north": 1, "east": 1, "west": 1, "bot": 1, "top": 1}
    _add_box(bm_p0, 3.52, 7.32, 4.84, 5.34, 0.00, 3.70, face_mats=fm_p0)
    _add_box(bm_p0, 7.32, 10.86, 4.84, 5.34, 2.61, 3.70, face_mats=fm_p0)
    _add_box(bm_p0, 10.86, 12.14, 4.84, 5.34, 0.00, 3.70, face_mats=fm_p0)
    _finalize_mesh("PB_RecP_Muro_Norte", bm_p0, [mats["stucco"], mats["white"]], col_pb, root, uv_scale=1.0)

    # Entrecalles cara Sur (Recepcion)
    bm_en = bmesh.new()
    _add_box(bm_en, 3.52, 7.32, 4.832, 4.842, 1.385, 1.402, mat_idx=0)
    _add_box(bm_en, 10.86, 12.10, 4.832, 4.842, 1.385, 1.402, mat_idx=0)
    _add_box(bm_en, 3.52, 12.10, 4.832, 4.842, 2.835, 2.852, mat_idx=0)
    _finalize_mesh("PB_RecP_Entrecalles_Norte", bm_en, [mats["joint"]], col_pb, root, uv_scale=1.0)

    # Marco blanco interior/exterior Portal 0 + zocalo negro 0.10 m (sin solapamiento interno)
    bm_pm = bmesh.new()
    _add_box(bm_pm, 7.32, 7.38, 4.82, 5.36, 0.10, 2.55, mat_idx=0)
    _add_box(bm_pm, 10.80, 10.86, 4.82, 5.36, 0.10, 2.55, mat_idx=0)
    _add_box(bm_pm, 7.32, 10.86, 4.82, 5.36, 2.55, 2.61, mat_idx=0)
    _finalize_mesh("PB_RecP_Portal_Marco_Blanco", bm_pm, [mats["white_lacquer"]], col_pb, root, uv_scale=1.0)

    bm_pz = bmesh.new()
    _add_box(bm_pz, 7.318, 7.382, 4.818, 5.362, 0.00, 0.10, mat_idx=0)
    _add_box(bm_pz, 10.798, 10.862, 4.818, 5.362, 0.00, 0.10, mat_idx=0)
    _finalize_mesh("PB_RecP_Portal_Zocalo_Negro", bm_pz, [mats["base"]], col_pb, root, uv_scale=1.0)

    bm_rn = bmesh.new()
    _add_box(bm_rn, 3.52, 7.32, 4.828, 4.842, 0.00, 0.10, mat_idx=0)
    _add_box(bm_rn, 10.86, 12.10, 4.828, 4.842, 0.00, 0.10, mat_idx=0)
    _add_box(bm_rn, 6.14, 7.32, 5.34, 5.355, 0.00, 0.10, mat_idx=1)
    _add_box(bm_rn, 10.86, 12.10, 5.34, 5.355, 0.00, 0.10, mat_idx=1)
    _finalize_mesh("PB_RecP_Rodapie_Norte", bm_rn, [mats["white_lacquer"], mats["base"]], col_pb, root, uv_scale=1.0)

    # 7. ZONA 1 — ANTESALA (X[6.14, 12.10], Y[5.34, 8.94], Z_ceil=2.75 m)
    bm_z1 = bmesh.new()
    # mat 0=white, mat 1=base, mat 2=alu, mat 3=glass
    # Muro Este enrasado en X=12.10
    _add_box(bm_z1, 12.10, 12.24, 5.34, 8.94, 0.00, 2.82, mat_idx=0)
    _add_box(bm_z1, 12.088, 12.102, 5.34, 8.94, 0.00, 0.10, mat_idx=1)
    # Relleno Oeste Sur entre Portal 0 (Y=5.34) y ventana CEMA (Y=5.65)
    _add_box(bm_z1, 6.00, 6.14, 5.34, 5.65, 0.00, 2.82, mat_idx=0)
    _add_box(bm_z1, 6.14, 6.152, 5.34, 5.65, 0.00, 0.10, mat_idx=1)
    # Antepecho y dintel ventana CEMA Y[5.65, 8.45]
    _add_box(bm_z1, 6.00, 6.14, 5.65, 8.45, 0.00, 0.95, mat_idx=0)
    _add_box(bm_z1, 6.14, 6.152, 5.65, 8.45, 0.00, 0.10, mat_idx=1)
    _add_box(bm_z1, 6.00, 6.14, 5.65, 8.45, 2.28, 2.82, mat_idx=0)
    # Relleno Oeste entre ventana CEMA (Y=8.45) y Portico 1 (Y=8.94)
    _add_box(bm_z1, 6.00, 6.14, 8.45, 8.94, 0.00, 2.82, mat_idx=0)
    _add_box(bm_z1, 6.14, 6.152, 8.45, 8.94, 0.00, 0.10, mat_idx=1)
    # Ventanal CEMA aluminio negro + vidrio ahumado reflejante + hojas corredizas inferiores
    _build_framed_glass_panel(bm_z1, 6.01, 6.13, 5.65, 8.45, 0.95, 2.28, t_frame=0.045, axis="X", mat_alu=2, mat_glass=3)
    # Travesano horizontal hojas corredizas a Z=1.35 m y divisor vertical central inferior
    _add_box(bm_z1, 6.015, 6.125, 5.695, 8.405, 1.33, 1.375, mat_idx=2)
    _add_box(bm_z1, 6.02, 6.12, 7.03, 7.07, 0.995, 1.33, mat_idx=2)
    _finalize_mesh("PB_PP_Zona1_Muros_CEMA", bm_z1, [mats["white"], mats["base"], mats["alu"], mats["glass"]], col_pb, root, uv_scale=1.0)

    # Decal PNG CEMA Oriente pegado al vidrio (+X cara del paño X[6.062, 6.078] -> X=6.0795)
    cema_h = 0.78
    cema_w = cema_h * 2.0  # 1.56 m centered inside Y[5.70, 8.40]
    cy_c = 7.05
    cz_c = 1.82
    _create_decal_quad(
        "PB_PP_Decal_CEMA_Oriente",
        Vector((6.0795, cy_c - cema_w * 0.5, cz_c - cema_h * 0.5)),
        Vector((6.0795, cy_c + cema_w * 0.5, cz_c - cema_h * 0.5)),
        Vector((6.0795, cy_c + cema_w * 0.5, cz_c + cema_h * 0.5)),
        Vector((6.0795, cy_c - cema_w * 0.5, cz_c + cema_h * 0.5)),
        mats["cema_decal"], col_pb, root,
    )

    # Banca 4 puestos NEGRA en nicho Este Zona 1 (X[11.42, 12.04], Y[6.00, 8.35])
    _build_black_bench_4("PB_PP_Banca4_Negra_Z1", 12.06, 6.00, 8.35, mats, col_pb, root)

    # Camara domo CCTV negra sobre eje de Portal 0 (IMG_5709)
    bm_cc = bmesh.new()
    _add_cyl_z(bm_cc, 8.95, 5.85, 0.075, 2.71, 2.75, segs=20, mat_idx=0)
    _add_cyl_z(bm_cc, 8.95, 5.85, 0.055, 2.66, 2.71, segs=20, mat_idx=1)
    _finalize_mesh("PB_PP_Camara_CCTV_Domo", bm_cc, [mats["white"], mats["alu"]], col_pb, root, uv_scale=0.3)

    # 8. PORTICO 1 (Y[8.94, 9.44]: pilastra O X[6.00,6.44], pilastra E X[10.88,12.27], viga Z[2.48,2.82])
    bm_p1 = bmesh.new()
    _add_box(bm_p1, 6.00, 6.44, 8.94, 9.44, 0.00, 2.82, mat_idx=0)
    _add_box(bm_p1, 10.88, 12.27, 8.94, 9.44, 0.00, 2.82, mat_idx=0)
    _add_box(bm_p1, 6.44, 10.88, 8.94, 9.44, 2.48, 2.82, mat_idx=0)
    # Zocalos negros 0.10 m en pilastras
    _add_box(bm_p1, 5.99, 6.452, 8.928, 9.452, 0.00, 0.10, mat_idx=1)
    _add_box(bm_p1, 10.868, 12.275, 8.928, 9.452, 0.00, 0.10, mat_idx=1)
    _finalize_mesh("PB_PP_Portico_1", bm_p1, [mats["white"], mats["base"]], col_pb, root, uv_scale=1.0)

    # 9. ZONA 2 — CUERPO CENTRAL (X[6.14, 11.70], Y[9.44, 17.94], Z_ceil=2.75 m)
    bm_z2 = bmesh.new()
    # mat: 0=white, 1=base, 2=alu, 3=glass, 4=inox, 5=conc
    # --- OESTE (X[6.00, 6.14]) ---
    # Faja entre Portico 1 (9.44) y puerta CEMA (9.54)
    _add_box(bm_z2, 6.00, 6.14, 9.44, 9.54, 0.00, 2.82, mat_idx=0)
    # Puerta CEMA ahumada Y[9.54, 10.90], Z[0, 2.35]
    _add_box(bm_z2, 6.00, 6.14, 9.54, 10.90, 2.35, 2.82, mat_idx=0)
    _build_framed_glass_panel(bm_z2, 6.02, 6.12, 9.54, 10.90, 0.00, 2.35, t_frame=0.048, axis="X", mat_alu=2, mat_glass=3)
    # Manilla inox puerta CEMA
    _add_cyl_z(bm_z2, 6.165, 9.68, 0.014, 0.88, 1.38, segs=12, mat_idx=4)
    _add_box(bm_z2, 6.11, 6.17, 9.67, 9.69, 0.94, 0.96, mat_idx=4)
    _add_box(bm_z2, 6.11, 6.17, 9.67, 9.69, 1.30, 1.32, mat_idx=4)
    # Pilar CEMA / Aula Y[10.90, 11.22]
    _add_box(bm_z2, 6.00, 6.14, 10.90, 11.22, 0.00, 2.82, mat_idx=0)
    _add_box(bm_z2, 6.14, 6.152, 10.90, 11.22, 0.00, 0.10, mat_idx=1)

    # Modulo entrada Aula (IMG_5714): puerta 11.22..12.17 + paño lateral 12.17..12.77 + antepecho/vidrio 12.77..13.72
    _add_box(bm_z2, 6.00, 6.14, 11.22, 13.72, 2.35, 2.82, mat_idx=0)
    # Puerta Aula con zocalo negro 0.42 m
    _build_framed_glass_panel(bm_z2, 6.02, 6.12, 11.22, 12.17, 0.42, 2.35, t_frame=0.045, axis="X", mat_alu=2, mat_glass=3)
    _add_box(bm_z2, 6.02, 6.12, 11.22, 12.17, 0.00, 0.42, mat_idx=2)
    _add_cyl_z(bm_z2, 6.165, 11.36, 0.014, 0.88, 1.38, segs=12, mat_idx=4)
    _add_box(bm_z2, 6.11, 6.17, 11.35, 11.37, 0.94, 0.96, mat_idx=4)
    _add_box(bm_z2, 6.11, 6.17, 11.35, 11.37, 1.30, 1.32, mat_idx=4)
    # Paño lateral piso-techo ahumado 12.17..12.77
    _build_framed_glass_panel(bm_z2, 6.02, 6.12, 12.17, 12.77, 0.00, 2.35, t_frame=0.045, axis="X", mat_alu=2, mat_glass=3)
    # Antepecho blanco + vidrio ahumado 12.77..13.72
    _add_box(bm_z2, 6.00, 6.14, 12.77, 13.72, 0.00, 1.00, mat_idx=0)
    _add_box(bm_z2, 6.14, 6.152, 12.77, 13.72, 0.00, 0.10, mat_idx=1)
    _build_framed_glass_panel(bm_z2, 6.02, 6.12, 12.77, 13.72, 1.00, 2.35, t_frame=0.045, axis="X", mat_alu=2, mat_glass=3)

    # Pequeño machon detras de columna redonda Y[13.72, 14.05]
    _add_box(bm_z2, 6.00, 6.14, 13.72, 14.05, 0.00, 2.82, mat_idx=0)
    _add_box(bm_z2, 6.14, 6.152, 13.72, 14.05, 0.00, 0.10, mat_idx=1)
    # COLUMNA REDONDA BLANCA Ø 0.32 m en (6.10, 13.88) con anillo base negro 0.10 m
    _add_cyl_z(bm_z2, 6.10, 13.88, 0.16, 0.10, 2.75, segs=32, mat_idx=0, smooth=True)
    _add_cyl_z(bm_z2, 6.10, 13.88, 0.168, 0.00, 0.10, segs=32, mat_idx=1, smooth=True)

    # Ventanal panoramico CONTINUO sin divisiones (Y[14.05, 17.65], Z[1.00, 2.35], IMG_5711)
    _add_box(bm_z2, 6.00, 6.14, 14.05, 17.65, 0.00, 1.00, mat_idx=0)
    _add_box(bm_z2, 6.14, 6.152, 14.05, 17.65, 0.00, 0.10, mat_idx=1)
    _add_box(bm_z2, 6.00, 6.14, 14.05, 17.65, 2.35, 2.82, mat_idx=0)
    _build_framed_glass_panel(
        bm_z2, 6.02, 6.12, 14.05, 17.65, 1.00, 2.35,
        t_frame=0.045, axis="X", mat_alu=2, mat_glass=3,
    )
    # Pilar Norte Aula Y[17.65, 17.94] (topa con Portico 2 en Y=17.94 sin solape coplanar en Y=18.64)
    _add_box(bm_z2, 6.00, 6.14, 17.65, 17.94, 0.00, 2.82, mat_idx=0)
    _add_box(bm_z2, 6.14, 6.152, 17.65, 17.928, 0.00, 0.10, mat_idx=1)

    # --- ESTE (X[11.70, 11.86]) ---
    # Muro blanco liso limpio Y[9.44, 14.74] (rodapie dividido fuera del escalon/rampa Y[12.60, 14.50])
    _add_box(bm_z2, 11.70, 11.86, 9.44, 14.74, 0.00, 2.82, mat_idx=0)
    _add_box(bm_z2, 11.688, 11.702, 9.44, 12.60, 0.00, 0.10, mat_idx=1)
    _add_box(bm_z2, 11.688, 11.702, 14.50, 14.74, 0.00, 0.10, mat_idx=1)

    # Escalon bajo de concreto (1.10 x 0.35 x 0.16 m) + mini-rampa junto al muro Este (IMG_5720)
    _add_box(bm_z2, 11.35, 11.70, 13.40, 14.50, 0.00, 0.16, mat_idx=5)
    # Mini-rampa en cuña de Y=12.60 (z=0.005) a Y=13.40 (z=0.16)
    v_a = bm_z2.verts.new((11.35, 12.60, 0.00))
    v_b = bm_z2.verts.new((11.70, 12.60, 0.00))
    v_c = bm_z2.verts.new((11.70, 13.40, 0.00))
    v_d = bm_z2.verts.new((11.35, 13.40, 0.00))
    v_e = bm_z2.verts.new((11.35, 13.40, 0.16))
    v_f = bm_z2.verts.new((11.70, 13.40, 0.16))
    for verts in ((v_a, v_d, v_c, v_b), (v_a, v_b, v_f, v_e), (v_d, v_e, v_f, v_c), (v_a, v_e, v_d), (v_b, v_c, v_f)):
        f = bm_z2.faces.new(verts)
        f.material_index = 5
        f.smooth = False

    # SEGUNDA ENTRADA Y[14.74, 17.94] = 3.20 m x 2.65 m, 100% vidrio ahumado reflejante (elevada 2 mm sobre piso)
    _add_box(bm_z2, 11.70, 11.86, 14.74, 17.94, 2.65, 2.82, mat_idx=0)
    # Paño fijo Sur 0.65 m (14.74..15.39)
    _build_framed_glass_panel(bm_z2, 11.68, 11.82, 14.74, 15.39, 0.002, 2.20, t_frame=0.045, axis="X", mat_alu=2, mat_glass=3)
    # Doble puerta abatible 1.90 m (15.39..16.34 y 16.34..17.29)
    _build_framed_glass_panel(bm_z2, 11.69, 11.81, 15.39, 16.34, 0.002, 2.20, t_frame=0.045, axis="X", mat_alu=2, mat_glass=3)
    _build_framed_glass_panel(bm_z2, 11.69, 11.81, 16.34, 17.29, 0.002, 2.20, t_frame=0.045, axis="X", mat_alu=2, mat_glass=3)
    # Paño fijo Norte 0.65 m (17.29..17.94)
    _build_framed_glass_panel(bm_z2, 11.68, 11.82, 17.29, 17.94, 0.002, 2.20, t_frame=0.045, axis="X", mat_alu=2, mat_glass=3)
    # Montante superior completo Z[2.20, 2.65] (3 paños alineados)
    _build_framed_glass_panel(bm_z2, 11.68, 11.82, 14.74, 15.39, 2.20, 2.65, t_frame=0.040, axis="X", mat_alu=2, mat_glass=3)
    _build_framed_glass_panel(bm_z2, 11.68, 11.82, 15.39, 17.29, 2.20, 2.65, t_frame=0.040, axis="X", mat_alu=2, mat_glass=3)
    _build_framed_glass_panel(bm_z2, 11.68, 11.82, 17.29, 17.94, 2.20, 2.65, t_frame=0.040, axis="X", mat_alu=2, mat_glass=3)
    # Tiradores verticales acero inox (lado corredor)
    for hy in (16.24, 16.44):
        _add_cyl_z(bm_z2, 11.64, hy, 0.015, 0.85, 1.45, segs=14, mat_idx=4)
        _add_box(bm_z2, 11.64, 11.71, hy - 0.012, hy + 0.012, 0.92, 0.945, mat_idx=4)
        _add_box(bm_z2, 11.64, 11.71, hy - 0.012, hy + 0.012, 1.36, 1.385, mat_idx=4)

    _finalize_mesh(
        "PB_PP_Zona2_Cuerpo", bm_z2,
        [mats["white"], mats["base"], mats["alu"], mats["glass"], mats["inox"], mats["conc"]],
        col_pb, root, uv_scale=1.0,
    )

    # 2x3 bancas plateadas bajo el ventanal panoramico Oeste Zona 2 (X[6.22, 6.90], Y[14.08, 17.62])
    b3a = bpy.data.objects.get("Recepcion_Banca_003_Real")
    b3b = bpy.data.objects.get("Recepcion_Banca_003_B_Real")
    if b3a is not None:
        b3a.hide_viewport = False
        b3a.hide_render = False
        _place_bench_abs(b3a, root, 6.22, 14.08, 15.82, 0.00)
    if b3b is not None:
        b3b.hide_viewport = False
        b3b.hide_render = False
        _place_bench_abs(b3b, root, 6.22, 15.88, 17.62, 0.00)

    # 10. PORTICO 2 (Y[17.94, 18.64]: pilastra O X[6.00,6.44], pilastra "100%" E X[10.66,11.86], viga Z[2.45,2.82])
    bm_p2 = bmesh.new()
    _add_box(bm_p2, 6.00, 6.44, 17.94, 18.64, 0.00, 2.82, mat_idx=0)
    _add_box(bm_p2, 10.66, 11.86, 17.94, 18.64, 0.00, 2.82, mat_idx=0)
    _add_box(bm_p2, 6.44, 10.66, 17.94, 18.64, 2.45, 2.82, mat_idx=0)
    _add_box(bm_p2, 5.99, 6.452, 17.928, 18.652, 0.00, 0.10, mat_idx=1)
    _add_box(bm_p2, 10.648, 11.865, 17.928, 18.652, 0.00, 0.10, mat_idx=1)
    # Caja roja de alarma contra incendios en cara Oeste del pilar "100%" (Z=1.25 m)
    _add_box(bm_p2, 10.615, 10.66, 18.21, 18.37, 1.15, 1.35, mat_idx=2)
    _add_box(bm_p2, 10.608, 10.616, 18.26, 18.32, 1.21, 1.28, mat_idx=3)
    _finalize_mesh("PB_PP_Portico_2", bm_p2, [mats["white"], mats["base"], mats["red"], mats["inox"]], col_pb, root, uv_scale=1.0)

    # 11. ZONA 3 — HALL NORTE Y MURO FONDO INAC (Y[18.64, 24.02], Z_ceil=2.68 m)
    bm_z3 = bmesh.new()
    # mat: 0=white, 1=base, 2=alu, 3=glass, 4=inox, 5=wood, 6=blinds, 7=oak, 8=pot, 9=leaf
    # Muro Este alcoba vitrina (X[11.70, 11.86], Y[18.64, 23.86]) — sin consola por pedido del usuario
    _add_box(bm_z3, 11.70, 11.86, 18.64, 23.86, 0.00, 2.75, mat_idx=0)
    _add_box(bm_z3, 11.688, 11.702, 18.64, 23.86, 0.00, 0.10, mat_idx=1)

    # Muro Fondo INAC (Y[23.86, 24.02]):
    # Paso abierto Pasillo Auditorio X[4.02, 6.02] = 2.00 m (2 losas exactas)!
    # Columna blanca esbelta X[6.02, 6.55] (0.53 m), Y[23.40, 24.02], Z[0, 2.68]
    _add_box(bm_z3, 6.02, 6.55, 23.40, 24.02, 0.00, 2.75, mat_idx=0)
    _add_box(bm_z3, 6.01, 6.56, 23.388, 24.02, 0.00, 0.10, mat_idx=1)

    # Puerta INAC vidrio ahumado X[6.55, 7.55], Z[0, 2.25] + marco fino aluminio negro
    _add_box(bm_z3, 6.55, 7.55, 23.86, 24.02, 2.25, 2.75, mat_idx=0)
    _build_framed_glass_panel(bm_z3, 6.55, 7.55, 23.88, 23.98, 0.00, 2.25, t_frame=0.045, axis="Y", mat_alu=2, mat_glass=3)
    # Tirador vertical inox a la derecha (X=7.45, Z[0.85, 1.45])
    _add_cyl_z(bm_z3, 7.43, 23.83, 0.015, 0.85, 1.45, segs=14, mat_idx=4)
    _add_box(bm_z3, 7.418, 7.442, 23.83, 23.89, 0.92, 0.945, mat_idx=4)
    _add_box(bm_z3, 7.418, 7.442, 23.83, 23.89, 1.36, 1.385, mat_idx=4)

    # Paño muro X[7.55, 7.90]
    _add_box(bm_z3, 7.55, 7.90, 23.86, 24.02, 0.00, 2.75, mat_idx=0)
    _add_box(bm_z3, 7.55, 7.90, 23.848, 23.862, 0.00, 0.10, mat_idx=1)

    # Ventana pequeña negra ahumada X[7.90, 8.68], Z[1.05, 2.15] + persiana horizontal oscura interior
    _add_box(bm_z3, 7.90, 8.68, 23.86, 24.02, 0.00, 1.05, mat_idx=0)
    _add_box(bm_z3, 7.90, 8.68, 23.848, 23.862, 0.00, 0.10, mat_idx=1)
    _add_box(bm_z3, 7.90, 8.68, 23.86, 24.02, 2.15, 2.75, mat_idx=0)
    _build_framed_glass_panel(bm_z3, 7.90, 8.68, 23.88, 23.98, 1.05, 2.15, t_frame=0.042, axis="Y", mat_alu=2, mat_glass=3)
    # Persiana horizontal oscura en Y=23.96
    for si in range(14):
        sz = 1.12 + si * 0.072
        _add_box(bm_z3, 7.94, 8.64, 23.955, 23.98, sz, sz + 0.018, mat_idx=6)

    # Paño muro X[8.68, 9.55] — sin mesita ni macetas por pedido del usuario
    _add_box(bm_z3, 8.68, 9.55, 23.86, 24.02, 0.00, 2.75, mat_idx=0)
    _add_box(bm_z3, 8.68, 9.55, 23.848, 23.862, 0.00, 0.10, mat_idx=1)

    # Puerta de madera marron X[9.55, 10.45], Z[0, 2.15] en marco fino negro
    _add_box(bm_z3, 9.55, 10.45, 23.86, 24.02, 2.15, 2.75, mat_idx=0)
    _add_box(bm_z3, 9.55, 9.595, 23.86, 24.00, 0.00, 2.15, mat_idx=2)
    _add_box(bm_z3, 10.405, 10.45, 23.86, 24.00, 0.00, 2.15, mat_idx=2)
    _add_box(bm_z3, 9.55, 10.45, 23.86, 24.00, 2.105, 2.15, mat_idx=2)
    _add_box(bm_z3, 9.595, 10.405, 23.90, 23.95, 0.00, 2.105, mat_idx=5)
    # Manilla inox derecha
    _add_cyl_axis(bm_z3, Vector((10.34, 23.90, 1.00)), Vector((10.34, 23.84, 1.00)), 0.012, segs=12, mat_idx=4)
    _add_cyl_axis(bm_z3, Vector((10.34, 23.84, 1.00)), Vector((10.22, 23.84, 1.00)), 0.012, segs=12, mat_idx=4)

    # Muro blanco liso final X[10.45, 11.86]
    _add_box(bm_z3, 10.45, 11.86, 23.86, 24.02, 0.00, 2.75, mat_idx=0)
    _add_box(bm_z3, 10.45, 11.86, 23.848, 23.862, 0.00, 0.10, mat_idx=1)

    _finalize_mesh(
        "PB_PP_Zona3_INAC_Fondo", bm_z3,
        [mats["white"], mats["base"], mats["alu"], mats["glass"], mats["inox"],
         mats["wood"], mats["blinds"], mats["oak"], mats["pot"], mats["leaf"]],
        col_pb, root, uv_scale=1.0,
    )

    # Decal PNG OFICIAL INAC pegado al vidrio (-Y cara del paño Y[23.922, 23.938] -> Y=23.9205)
    inac_w = 0.54
    inac_h = inac_w / (1629.0 / 903.0)  # ~0.299 m
    cx_i = 7.05
    cz_i = 1.48
    _create_decal_quad(
        "PB_PP_Decal_INAC_Puerta",
        Vector((cx_i - inac_w * 0.5, 23.9205, cz_i - inac_h * 0.5)),
        Vector((cx_i + inac_w * 0.5, 23.9205, cz_i - inac_h * 0.5)),
        Vector((cx_i + inac_w * 0.5, 23.9205, cz_i + inac_h * 0.5)),
        Vector((cx_i - inac_w * 0.5, 23.9205, cz_i + inac_h * 0.5)),
        mats["inac_decal"], col_pb, root,
    )

    # 11b. PUERTAS DOBLES ANCHO COMPLETO AUDITORIO (X[4.020, 6.400] = 2.380 m, Z[0.000, 2.250], papel ahumado negro)
    bm_aud = bmesh.new()
    # mat: 0=white, 1=base, 2=alu, 3=glass (PB_Vidrio_Ahumado_Reflejante), 4=inox
    # Sello esquina Oeste (entre Mesh_224/226 en X=3.950, Mesh_211 en Y=29.345 y jamba Oeste X=4.020)
    _add_box(bm_aud, 3.875, 4.020, 29.345, 29.531, 0.00, 3.20, mat_idx=0)
    _add_box(bm_aud, 3.950, 4.020, 29.515, 29.531, 0.00, 0.09, mat_idx=1)
    # Sello muro Este INAC-Auditorio (X[6.400, 6.940], sin solapar Mesh_262 en Y<=29.349)
    _add_box(bm_aud, 6.400, 6.940, 29.349, 29.515, 0.00, 3.20, mat_idx=0)
    _add_box(bm_aud, 6.400, 6.940, 29.515, 29.525, 0.00, 0.09, mat_idx=1)
    _add_box(bm_aud, 6.566, 6.940, 29.339, 29.349, 0.00, 0.09, mat_idx=1)
    # Dintel blanco sobre puertas ancho completo (mantiene altura exacta Z=2.250 m)
    _add_box(bm_aud, 4.020, 6.400, 29.349, 29.515, 2.250, 3.200, mat_idx=0)
    # Marco perimetral aluminio negro mate (X[4.020, 6.400], Z[0.000, 2.250])
    _add_box(bm_aud, 4.020, 4.065, 29.355, 29.515, 0.000, 2.250, mat_idx=2)
    _add_box(bm_aud, 6.355, 6.400, 29.355, 29.515, 0.000, 2.250, mat_idx=2)
    _add_box(bm_aud, 4.065, 6.355, 29.355, 29.515, 2.205, 2.250, mat_idx=2)
    # Dos hojas simetricas cerradas al ras (1.142 m c/u, junta central 6 mm en X=5.210, zocalo aluminio 85 mm)
    _build_framed_glass_panel(bm_aud, 4.065, 5.207, 29.390, 29.470, 0.004, 2.203, t_frame=0.045, axis="Y", mat_alu=2, mat_glass=3)
    _add_box(bm_aud, 4.110, 5.162, 29.390, 29.470, 0.049, 0.090, mat_idx=2)
    _build_framed_glass_panel(bm_aud, 5.213, 6.355, 29.390, 29.470, 0.004, 2.203, t_frame=0.045, axis="Y", mat_alu=2, mat_glass=3)
    _add_box(bm_aud, 5.258, 6.310, 29.390, 29.470, 0.049, 0.090, mat_idx=2)
    # Jaladores tubulares verticales de acero inoxidable en AMBAS caras (pasillo -Y y auditorio +Y)
    for hx in (5.105, 5.315):
        _add_cyl_z(bm_aud, hx, 29.335, 0.015, 0.85, 1.45, segs=14, mat_idx=4)
        _add_box(bm_aud, hx - 0.012, hx + 0.012, 29.335, 29.395, 0.92, 0.945, mat_idx=4)
        _add_box(bm_aud, hx - 0.012, hx + 0.012, 29.335, 29.395, 1.36, 1.385, mat_idx=4)
        _add_cyl_z(bm_aud, hx, 29.525, 0.015, 0.85, 1.45, segs=14, mat_idx=4)
        _add_box(bm_aud, hx - 0.012, hx + 0.012, 29.465, 29.525, 0.92, 0.945, mat_idx=4)
        _add_box(bm_aud, hx - 0.012, hx + 0.012, 29.465, 29.525, 1.36, 1.385, mat_idx=4)
    _finalize_mesh(
        "PB_PP_Auditorio_Puertas", bm_aud,
        [mats["white"], mats["base"], mats["alu"], mats["glass"], mats["inox"]],
        col_pb, root, uv_scale=1.0,
    )
    # Centrar senal "Auditorio" sobre el nuevo acceso de ancho completo (X=5.210)
    _set_empty_abs_x("Senal_auditorio", 5.210)

    # 12. Techos modulares reales 0.60 x 1.20 m con luminarias LED empotradas EN LA RETICULA
    c1 = _build_modular_ceiling(
        "PB_PP_Techo_Z1", 6.00, 12.24, 5.34, 8.94, 2.75,
        [(3, 1), (7, 1)],
        mats, col_led, root,
    )
    c2 = _build_modular_ceiling(
        "PB_PP_Techo_Z2", 6.00, 11.86, 9.44, 17.94, 2.75,
        [(2, 2), (6, 2), (2, 5), (6, 5)],
        mats, col_led, root,
    )
    # Zona 3 techo UNIFICADO continuo a Z=2.68 m: Hall Norte + Pasillo Auditorio + Pasillo Cafeteria (sin desnivel)
    c3 = _build_modular_ceiling_union(
        "PB_PP_Techo_Z3",
        [
            (3.95, 11.86, 18.64, 24.02),  # Zona 3 Hall Norte
            (3.95, 6.48, 24.02, 29.42),   # Pasillo Auditorio (interior X=4.02..6.40, Y=24.02..29.36)
            (0.44, 3.95, 18.64, 20.94),   # Pasillo Cafeteria (interior X=0.51..3.95, Y=18.64..20.86)
        ],
        (4.005, 18.93),
        2.68,
        [
            (4.90, 19.53),   # Zona 3 Oeste
            (6.70, 20.73),   # Zona 3 Centro-Oeste
            (9.10, 20.73),   # Zona 3 Este
            (4.905, 25.53),  # Pasillo Auditorio Sur-Medio
            (4.905, 27.93),  # Pasillo Auditorio Norte
            (1.905, 19.53),  # Pasillo Cafeteria Centro
        ],
        mats, col_led, root,
    )

    # Luces Area centradas exactamente bajo cada bahia LED empotrada
    for i, (cx, cy) in enumerate(c1):
        _create_area_light(f"PB_PP_Luz_Z1_{i}", (cx, cy, 2.732), 0.54, 1.12, 72.0, (0.97, 0.985, 1.0), col_led, root)
    for i, (cx, cy) in enumerate(c2):
        _create_area_light(f"PB_PP_Luz_Z2_{i}", (cx, cy, 2.732), 0.54, 1.12, 76.0, (0.97, 0.985, 1.0), col_led, root)
    for i, (cx, cy) in enumerate(c3):
        _create_area_light(f"PB_PP_Luz_Z3_{i}", (cx, cy, 2.662), 0.54, 1.12, 76.0 if i == 0 else 66.0, (0.97, 0.985, 1.0), col_led, root)

    # 13. Validaciones automaticas por raycast
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    M = root.matrix_world
    Mi = M.inverted()
    scene = bpy.context.scene

    def cast_local(p0, p1):
        w0 = M @ Vector(p0)
        w1 = M @ Vector(p1)
        vec = w1 - w0
        dist = vec.length
        d = vec.normalized()
        cur = w0.copy()
        tr = 0.0
        for _ in range(16):
            rem = dist - tr
            if rem <= 1e-4:
                break
            hit, loc, _n, idx, obj, _m = scene.ray_cast(deps, cur, d, distance=rem)
            if not hit:
                return False, None, "", ""
            if obj is not None and obj.hide_render:
                step = (loc - cur).length + 0.004
                tr += step
                cur = cur + d * step
                continue
            mn = ""
            if obj and obj.type == "MESH" and 0 <= idx < len(obj.data.polygons):
                mi = obj.data.polygons[idx].material_index
                if 0 <= mi < len(obj.data.materials) and obj.data.materials[mi]:
                    mn = obj.data.materials[mi].name
            return True, Mi @ loc, obj.name if obj else "", mn
        return False, None, "", ""

    checks = []

    def check(label, ok, detail):
        checks.append((label, ok, detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {label}: {detail}")

    # a) Muro fondo Recepcion liso hasta techo
    for zt in (0.60, 2.00, 3.40):
        h, lp, nm, mn = cast_local((4.20, 4.40, zt), (3.10, 4.40, zt))
        check(f"RecP_Fondo_Z{zt:.1f}", h and nm == "RecP_Muro_Concreto_Fondo" and mn == "PB_RecP_Muro_Fondo_Liso", f"{nm} mat={mn} x={lp.x:.3f}" if h else "MISS")

    # b) Portal 0 despejado y dintel solido
    h, lp, nm, mn = cast_local((9.09, 4.50, 1.50), (9.09, 5.60, 1.50))
    check("Portal0_Despejado", not h, f"hit={nm} {lp}" if h else "CLEAR")
    h, lp, nm, mn = cast_local((9.09, 4.50, 2.65), (9.09, 5.60, 2.65))
    check("Portal0_Dintel", h and nm == "PB_RecP_Muro_Norte", f"{nm} y={lp.y:.3f}" if h else "MISS")

    # c) Linea de vista del corredor despejada de Y=5.10 a Y=23.70
    h, lp, nm, mn = cast_local((9.09, 5.10, 1.55), (9.09, 23.70, 1.55))
    check("Corredor_Despejado", not h, f"hit={nm} y={lp.y:.3f}" if h else "CLEAR")

    # d) Despeje lateral Este Z=0.12 (zocalo recortado fuera de Zona 2)
    h, lp, nm, mn = cast_local((11.65, 9.80, 0.12), (11.65, 12.20, 0.12))
    check("Despeje_Zocalo_Este", not h, f"hit={nm} y={lp.y:.3f}" if h else "CLEAR")

    # e) Vidrio ahumado reflejante / decals
    h, lp, nm, mn = cast_local((7.00, 7.05, 1.82), (5.80, 7.05, 1.82))
    check("CEMA_Decal_Vidrio", h and nm == "PB_PP_Decal_CEMA_Oriente", f"{nm} mat={mn}" if h else "MISS")
    h, lp, nm, mn = cast_local((11.00, 16.00, 1.50), (12.10, 16.00, 1.50))
    check("SegundaEntrada_Ahumado", h and mn == "PB_Vidrio_Ahumado_Reflejante", f"{nm} mat={mn}" if h else "MISS")
    h, lp, nm, mn = cast_local((7.05, 22.80, 1.48), (7.05, 24.10, 1.48))
    check("INAC_Decal_Puerta", h and nm == "PB_PP_Decal_INAC_Puerta", f"{nm} mat={mn}" if h else "MISS")
    h, lp, nm, mn = cast_local((7.05, 22.80, 0.80), (7.05, 24.10, 0.80))
    check("INAC_Vidrio_Ahumado", h and mn == "PB_Vidrio_Ahumado_Reflejante", f"{nm} mat={mn}" if h else "MISS")

    # e2) Puertas dobles ancho completo Auditorio (papel ahumado negro, altura 2.25 m, sello INAC y senal centrada)
    h, lp, nm, mn = cast_local((4.40, 28.50, 1.20), (4.40, 29.80, 1.20))
    check("Auditorio_Puerta_Oeste_Ahumado", h and nm == "PB_PP_Auditorio_Puertas" and mn == "PB_Vidrio_Ahumado_Reflejante", f"{nm} mat={mn}" if h else "MISS")
    h, lp, nm, mn = cast_local((6.00, 28.50, 1.20), (6.00, 29.80, 1.20))
    check("Auditorio_Puerta_Este_Ahumado", h and nm == "PB_PP_Auditorio_Puertas" and mn == "PB_Vidrio_Ahumado_Reflejante", f"{nm} mat={mn}" if h else "MISS")
    h, lp, nm, mn = cast_local((4.60, 28.50, 2.45), (4.60, 29.80, 2.45))
    check("Auditorio_Dintel_Z225", h and nm == "PB_PP_Auditorio_Puertas" and mn == "PB_Pared_Blanca_Renovada", f"{nm} mat={mn}" if h else "MISS")
    h, lp, nm, mn = cast_local((6.75, 28.50, 1.50), (6.75, 29.80, 1.50))
    check("Auditorio_Muro_INAC_Sellado", h and nm == "PB_PP_Auditorio_Puertas", f"{nm} y={lp.y:.3f}" if h else "MISS")
    sen_ob = bpy.data.objects.get("Senal_auditorio_Placa")
    if sen_ob is not None:
        sb = _bbox_root(sen_ob, Mi)
        scx = 0.5 * (sb[0] + sb[1])
        check("Auditorio_Senal_Centrada", (5.19 <= scx <= 5.23) and (sb[3] < 29.349), f"cx={scx:.3f} maxY={sb[3]:.4f}")
    else:
        check("Auditorio_Senal_Centrada", False, "Senal_auditorio_Placa MISSING")

    # f) Paso Pasillo Auditorio despejado, ancho exacto 2.00 m y techo raso continuo a Z=2.68 m (sin faldon ni desnivel)
    h, lp, nm, mn = cast_local((5.20, 22.80, 1.50), (5.20, 24.60, 1.50))
    check("Pasillo_Auditorio_Despejado", not h, f"hit={nm} y={lp.y:.3f}" if h else "CLEAR")
    check("Pasillo_Auditorio_Sin_Faldon", bpy.data.objects.get("PB_PP_Faldon_Auditorio") is None, "removed" if bpy.data.objects.get("PB_PP_Faldon_Auditorio") is None else "STILL_EXISTS")

    aud_ceil_bad = []
    for yt in (22.00, 24.02, 26.00, 28.60):
        hc_, lpc_, nmc_, _ = cast_local((5.00, yt, 1.50), (5.00, yt, 3.50))
        if not (hc_ and nmc_ == "PB_PP_Techo_Z3" and 2.66 <= lpc_.z <= 2.71):
            aud_ceil_bad.append(f"Y={yt}:{nmc_}@{lpc_.z:.3f}" if hc_ else f"Y={yt}:MISS")
    check("Techo_Pasillo_Auditorio_Nivel_268", not aud_ceil_bad, ",".join(aud_ceil_bad) if aud_ceil_bad else "ALL_2.68m")

    hcaf, lpcaf, nmcaf, _ = cast_local((2.20, 19.70, 1.50), (2.20, 19.70, 3.50))
    check("Techo_Pasillo_Cafeteria_Nivel_268", hcaf and nmcaf == "PB_PP_Techo_Z3" and 2.66 <= lpcaf.z <= 2.71, f"{nmcaf}@{lpcaf.z:.3f}" if hcaf else "MISS")

    h_wb, lp_wb, nm_wb, _ = cast_local((5.40, 19.33, 1.50), (1.00, 19.33, 1.50))
    wb_chk = bpy.data.objects.get("Mesh_1384")
    wb_max_y = _bbox_root(wb_chk, Mi)[3] if wb_chk else -1.0
    check(
        "Pasillo_Cafeteria_Sin_Pizarra_Flotante",
        (not h_wb) and (18.48 <= wb_max_y <= 18.52),
        f"ray={'HIT:'+nm_wb if h_wb else 'CLEAR'} Mesh_1384_maxY={wb_max_y:.3f}",
    )

    h_ch1, _lp1, nm_ch1, _ = cast_local((5.40, 18.72, 0.55), (0.80, 18.72, 0.55))
    h_ch2, _lp2, nm_ch2, _ = cast_local((5.40, 18.72, 0.15), (0.80, 18.72, 0.15))
    silla_ob = bpy.data.objects.get("Silla_Docente_Aula_001_Inst")
    silla_y = (Mi @ silla_ob.matrix_world.translation).y if silla_ob else -1.0
    check(
        "Pasillo_Cafeteria_Sin_Silla_Intrusa",
        (not h_ch1) and (not h_ch2) and (silla_ob is not None) and (silla_y <= 18.12),
        f"z055={'HIT:'+nm_ch1 if h_ch1 else 'CLEAR'} z015={'HIT:'+nm_ch2 if h_ch2 else 'CLEAR'} silla_y={silla_y:.3f}",
    )

    hinac, lpinac, nminac, _ = cast_local((6.75, 25.00, 1.50), (6.75, 25.00, 3.50))
    check("Techo_INAC_Cerrado", hinac and nminac == "Techo_INAC" and 3.00 <= lpinac.z <= 3.16, f"{nminac}@{lpinac.z:.3f}" if hinac else "MISS")

    hw, lpw, nmw, _ = cast_local((5.00, 23.65, 1.50), (3.50, 23.65, 1.50))
    he, lpe, nme, _ = cast_local((5.00, 23.65, 1.50), (6.50, 23.65, 1.50))
    hc, lpc, nmc, _ = cast_local((4.30, 22.80, 1.50), (4.30, 28.50, 1.50))
    w_aud = (lpe.x - lpw.x) if (hw and he) else -1.0
    ok_2m = hw and he and (1.96 <= w_aud <= 2.04) and (not hc)
    check("Pasillo_Auditorio_Ancho_2m", ok_2m, f"width={w_aud:.3f}m ({nmw}@{lpw.x:.3f}..{nme}@{lpe.x:.3f}) west_lane={'HIT:'+nmc if hc else 'CLEAR'}")

    b_caf_ob = bpy.data.objects.get("Recepcion_Banca_004_Real")
    m6586_ob = bpy.data.objects.get("Mesh_6586")
    bc_b = _bbox_root(b_caf_ob, Mi) if b_caf_ob else None
    vn_b = _bbox_root(m6586_ob, Mi) if m6586_ob else None
    ok_cb = (bc_b is not None and 3.12 <= bc_b[0] and bc_b[1] <= 3.875) and (vn_b is not None and 1.755 <= vn_b[0] and vn_b[1] <= 3.875)
    check("Cafeteria_Bano_Sin_Solape", ok_cb, f"banca={bc_b[0]:.3f}..{bc_b[1]:.3f} van={vn_b[0]:.3f}..{vn_b[1]:.3f}" if (bc_b and vn_b) else "MISSING")

    # g) Cero caras huerfanas en Rodapies_Faltantes_Globales dentro del corredor y abertura Pasillo Cafeteria
    rf_rem = 0
    rf_chk = bpy.data.objects.get("Rodapies_Faltantes_Globales")
    if rf_chk is not None and rf_chk.type == "MESH" and rf_chk.data is not None:
        l2r_chk = Mi @ rf_chk.matrix_world
        for p in rf_chk.data.polygons:
            c = l2r_chk @ p.center
            if _is_orphan_corridor_rodapie(c):
                rf_rem += 1
    check("Rodapies_Corredor_Limpio", rf_rem == 0, f"remaining_polys={rf_rem}")

    # h) Cero intrusion de butacas en Zona 1 Este ni gabinete GA_* en alcoba Zona 3 Este
    h, lp, nm, mn = cast_local((11.40, 8.00, 0.90), (12.08, 8.00, 0.90))
    check("Zona1_Sin_Armchair_Intruso", not h, f"hit={nm} x={lp.x:.3f}" if h else "CLEAR")
    h, lp, nm, mn = cast_local((10.80, 22.80, 1.65), (11.68, 22.80, 1.65))
    check("Zona3_Sin_GA_Intruso", not h, f"hit={nm} x={lp.x:.3f}" if h else "CLEAR")

    # i) Cero intrusion de escritorio Coord_SO detras de pilar "100%"
    bad_so = []
    for yt in (19.6, 20.4, 20.8):
        h, lp, nm, mn = cast_local((10.80, yt, 0.50), (11.68, yt, 0.50))
        if h:
            bad_so.append(f"Y={yt}:{nm}@{lp.x:.3f}")
    check("Zona3_Sin_CoordSO_Intruso", not bad_so, ",".join(bad_so) if bad_so else "CLEAR")

    # j) Verificar que los assets BlenderKit de Recepcion existan y apoyen en Z=1.000
    bk_ok = True
    bk_info = []
    for pfx in ("MonitorDell", "IPPhone"):
        b_objs = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(f"PB_RecP_BK_{pfx}_")]
        if not b_objs:
            bk_ok = False
            bk_info.append(f"{pfx}=MISSING")
        else:
            zmin = min(_bbox_root(o, Mi)[4] for o in b_objs)
            bk_info.append(f"{pfx}:z0={zmin:.3f}")
            if abs(zmin - 1.000) > 0.02:
                bk_ok = False
    check("RecP_BK_Props_Z1000", bk_ok, " ".join(bk_info))

    # k) Cero texturas faltantes o sin empaquetar en props BlenderKit de Recepcion
    missing_bk_tex = []
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("PB_RecP_BK_"):
            for m in o.data.materials:
                if m and m.use_nodes and m.node_tree:
                    for n in m.node_tree.nodes:
                        if n.type == "TEX_IMAGE":
                            im = n.image
                            if im is None or tuple(im.size) == (0, 0) or im.packed_file is None:
                                missing_bk_tex.append(f"{o.name}:{m.name}:{im.name if im else 'None'}")
    check("RecP_BK_Zero_Missing_Textures", not missing_bk_tex, f"missing={len(missing_bk_tex)} " + ",".join(missing_bk_tex[:4]))

    passed = sum(1 for _, ok, _ in checks if ok)
    total = len(checks)
    print(f"\nVALIDACION PRIMER PASILLO + FASE 0: {passed}/{total} PASS")
    if passed < total:
        print("ABORTANDO GUARDADO por fallos de validacion.")
        return 2

    tmp_path = blend_path + ".tmp"
    print(f"Guardando atomicamente en {tmp_path} ...")
    bpy.ops.wm.save_as_mainfile(filepath=tmp_path, compress=True)
    os.replace(tmp_path, blend_path)
    sz = os.path.getsize(blend_path)
    print(f"GUARDADO EXITOSO: {blend_path} ({sz:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
