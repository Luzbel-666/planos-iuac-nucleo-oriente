"""
scripts/realismo/reconstruir_hall_y_bajo_escalera_pb.py

Reconstruccion 1:1 idempotente del Hall PB de entrada a las escaleras (Hall Azul,
Portal Este hacia Vano 0, tuberias de techo y plafon), muro de tableros electricos
y estructura real de la escalera curva en U hacia Planta Alta (Tramo 1 + estructura
monolitica bajo Tramo 1 + descanso semicircular con 3 vigas radiales + Tramo 2 con
sofito inclinado continuo y 3 vigas transversales descolgadas integrales).

Sistema de coordenadas: Local-B de `INT_FINAL_Edificio_IUAC_Root`.
Invarianza exterior estricta: 0 modificaciones a la envolvente exterior de fachada
(solo expansion hacia el Norte en vacio interior PB hasta Y = 4.72 m).

Reglas:
- Prefijo unico `PB_HallEsc_*` para idempotencia total (reemplazable sin residuos).
- Asignar SIEMPRE `me.materials.append(...)` ANTES de `bm.to_mesh(me)`.
- Localizar Principled BSDF por `n.type == 'BSDF_PRINCIPLED'`.
- Empaquetar toda imagen cargada (`img.pack()`).
- Guardado atomico `.tmp` -> `os.replace`, `compress=True` solo si se pasa `--save-blend`.
- Soporta `--render-out` + `--render-mode` + `--render-views` en la misma sesion Blender.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Sequence

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
TEX_INT_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "interior_fachada"
TEX_GRAF_PA = PROJECT_ROOT / "escenas" / "assets" / "textures" / "grafica_pa"
TEX_FACHADA = PROJECT_ROOT / "escenas" / "assets" / "textures" / "fachada"

ROOT_NAME = "INT_FINAL_Edificio_IUAC_Root"
COL_INT_NAME = "07b_Int_Recorrido_Aeropuerto"
COL_EXT_IUAC = "01_Ext_Ala_Derecha_IUAC"
PREFIX = "PB_HallEsc_"

# Objetos obsoletos a ocultar (NO borrar mallas compartidas; NO tocar Int2_Cuadro_IUAC/Apliques/LED/Atrio/Int3A)
HIDE_OBSOLETE: tuple[str, ...] = (
    # INT-1 Hall Azul PB
    "Int1_HallPB_Caja_Empalme_1",
    "Int1_HallPB_Caja_Empalme_2",
    "Int1_HallPB_Conduit_Blanco",
    "Int1_HallPB_Conduit_Rojo",
    "Int1_HallPB_Ent_E_N_1.40",
    "Int1_HallPB_Ent_E_S_1.40",
    "Int1_HallPB_Ent_E_T_2.85",
    "Int1_HallPB_Ent_O_1.40",
    "Int1_HallPB_Ent_O_2.85",
    "Int1_HallPB_Entrecalle_N_1.40",
    "Int1_HallPB_Entrecalle_N_2.85",
    "Int1_HallPB_Hoja_Aviso_Blanca",
    "Int1_HallPB_Luminaria_Aro",
    "Int1_HallPB_Luminaria_Foco",
    "Int1_HallPB_Luminaria_Luz",
    "Int1_HallPB_Luz_Portal",
    "Int1_HallPB_Muro_E_Norte",
    "Int1_HallPB_Muro_E_Sup",
    "Int1_HallPB_Muro_E_Sur",
    "Int1_HallPB_Muro_Norte",
    "Int1_HallPB_Muro_Oeste",
    "Int1_HallPB_Nicho_Azul_Liso",
    "Int1_HallPB_Piso_Terrazzo",
    "Int1_HallPB_Rodapie_E_N",
    "Int1_HallPB_Rodapie_E_S",
    "Int1_HallPB_Rodapie_N",
    "Int1_HallPB_Rodapie_O",
    "Int1_HallPB_Senal_Evac",
    "Int1_HallPB_Techo",
    "Int1_Pasaje_Luz_Bounce",
    # INT-2 Torre Escalera PB + Bajo Escalera + Tableros (preserva PA arriba: Cuadro IUAC, Apliques, LED, Domo, Techo Atrio, MuroO Sup)
    "Int2_Cierre_Bajo_Tramo1_N",
    "Int2_Descanso_Aviso_Pilastra",
    "Int2_Escalera_Descanso_Curvo",
    "Int2_Escalera_Pasamanos",
    "Int2_Escalera_Tramo1",
    "Int2_Escalera_Tramo1_Cinta",
    "Int2_Escalera_Tramo2",
    "Int2_Escalera_Tramo2_Cinta",
    "Int2_Fascia_Llegada_Bot",   # causaba Z-fighting negro enorme con techo Hall PB
    "Int2_Fascia_Llegada_O",
    "Int2_Luz_Alcoba_P10",
    "Int2_Luz_BajoDescanso",
    "Int2_Luz_Tableros_Bounce",
    "Int2_MuroO_Registro_Alto",
    "Int2_Panel_Acceso_Inf",
    "Int2_Panel_Acceso_Sup",
    "Int2_Parapeto_Curvo_U",
    "Int2_Parapeto_Retorno_PA",
    "Int2_Parapeto_Tramo1",
    "Int2_Parapeto_Tramo2",
    "Int2_Pilar_Tramo1_PB",
    "Int2_Puerta_Registro_Gris",
    "Int2_Sofito_Tramo2_1",
    "Int2_Sofito_Tramo2_2",
    "Int2_Sofito_Tramo2_3",
    "Int2_Tablero_Aviso_1",
    "Int2_Tablero_Aviso_2",
    "Int2_Tablero_Aviso_3",
    "Int2_Tablero_Manilla_1",
    "Int2_Tablero_Manilla_2",
    "Int2_Tablero_Manilla_3",
    "Int2_Tablero_Marco_1",
    "Int2_Tablero_Marco_2",
    "Int2_Tablero_Marco_3",
    "Int2_Tablero_Puerta_1",
    "Int2_Tablero_Puerta_2",
    "Int2_Tablero_Puerta_3",
    "Int2_Tableros_Aviso_A4",
    "Int2_Tableros_Cajita_Negra",
    "Int2_Tableros_Conduits",
    "Int2_Tableros_Junta_V",
    "Int2_Tableros_Zocalo_Marco",
    "Int2_Torre_Muro_Oeste_PB",
    "Int2_Torre_Muro_Oeste_PB_Sup",
    "Int2_Torre_Piso_PB_Terrazzo",
    "Int2_Torre_Zocalo_Inclinado_E",
    "Int2_Torre_Zocalo_Inclinado_O",
    "Int2_Torre_Zocalo_Pil_ECentro",
    "Int2_Torre_Zocalo_Pil_EFrente",
    "Int2_Torre_Zocalo_Retorno_O",
    "Int2_Tramo1_Encuentro_Desc",
    "Int2_Viga_Tramo1_1",
    "Int2_Viga_Tramo1_2",
)

# Parametros geometricos y de calibracion (ajustados en Iteraciones A/B 01..20)
PARAMS = {
    # Hall Azul PB (expandido al Norte en vacio interior real; 0 cambios exteriores)
    "y_north_inner": 4.72,
    "y_north_outer": 4.86,
    "x_hall_w": -5.84,
    "x_portal_in": -0.34,
    "x_portal_out": 0.00,
    "y_portal_s": 1.18,
    "y_portal_n": 4.30,
    "z_portal_lintel": 2.52,
    "z_hall_ceil": 4.18,   # 2 cm bajo PA_Espina_Central (4.20) => 0 franja azul, 100% 3 tercios (1.40/2.82/4.18)
    "z_baseboard": 0.13,
    "z_ent1": 1.40,
    "z_ent2": 2.82,
    "tile_2x2_size": 2.00,  # 2x2 losas por textura => 1.00 m x 1.00 m exacto
    "uv_phase_x": 0.34,
    "uv_phase_y": 0.72,
    # Pasaje Vano 0
    "z_pasaje_ceil": 3.68,
    "z_pasaje_blue_wall_top": 3.55,
    # Muro Oeste azul y nicho ciego liso
    "y_hall_west_s": 2.35,
    "y_niche_s": 2.66,
    "y_niche_n": 3.98,
    "z_niche_top": 2.38,
    # Torre semicircular (inmutable exterior)
    "cx": -3.09,
    "cy": -1.80,
    "r_in": 2.75,
    # Escalera curva en U
    "y_stair_foot": 0.55,
    "y_land_edge": -2.75,
    "z_land_bot": 2.06,
    "z_land_top": 2.25,
    "z_pa_top": 4.45,
    "n_risers_t1": 13,
    "n_risers_t2": 13,
    "x_t1_w": -2.55,
    "x_t2_e": -3.63,
    "slab_thick_t1": 0.19,
    "slab_thick_t2": 0.21,
    # Parametros iterables (se van afinando en Iter 01..20)
    "iter_tag": "iter_20_final",
    "enable_pasaje_sync": True,
    "enable_pipes_plafon": True,
    "enable_stairs_v2": True,
    "enable_under_t1_beams": True,
    "enable_radial_landing_beams": True,
    "enable_t2_transverse_beams": True,
    "enable_tableros_v2": True,
}


# =============================================================================
# UTILIDADES BÁSICAS
# =============================================================================
def _get_bsdf(mat: bpy.types.Material) -> bpy.types.Node | None:
    if not mat.use_nodes or mat.node_tree is None:
        return None
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def _get_or_make_col(name: str) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def _link_local_b(obj: bpy.types.Object, root: bpy.types.Object, col: bpy.types.Collection) -> None:
    if obj.name not in col.objects:
        col.objects.link(obj)
    obj.parent = root
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.matrix_basis = Matrix.Identity(4)


def _bbox_lb(obj: bpy.types.Object, inv_root: Matrix) -> tuple[float, float, float, float, float, float]:
    if obj.type == "MESH" and obj.data and len(obj.data.vertices) > 0:
        mw = obj.matrix_world
        pts = [inv_root @ (mw @ v.co) for v in obj.data.vertices]
    else:
        pts = [inv_root @ (obj.matrix_world @ Vector(c)) for c in obj.bound_box]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def _apply_box_uv(
    me: bpy.types.Mesh,
    tile_size: float = 1.20,
    phase_x: float = 0.0,
    phase_y: float = 0.0,
    phase_z: float = 0.0,
) -> None:
    uv_layer = me.uv_layers.active or me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if az >= ax and az >= ay:
                uv = ((co.x + phase_x) / tile_size, (co.y + phase_y) / tile_size)
            elif ax >= ay:
                uv = ((co.y + phase_y) / tile_size, (co.z + phase_z) / tile_size)
            else:
                uv = ((co.x + phase_x) / tile_size, (co.z + phase_z) / tile_size)
            uv_layer.data[li].uv = uv
    me.update()


def _finalize_bm(
    bm: bmesh.types.BMesh,
    name: str,
    mats: bpy.types.Material | Sequence[bpy.types.Material],
    root: bpy.types.Object,
    col: bpy.types.Collection,
    smooth: bool = False,
    tile_size: float = 1.20,
    phase_x: float = 0.0,
    phase_y: float = 0.0,
    phase_z: float = 0.0,
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    # REGLA: asignar slots de materiales ANTES de bm.to_mesh(me)
    if isinstance(mats, bpy.types.Material):
        me.materials.append(mats)
    else:
        for m in mats:
            me.materials.append(m)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(34.0)
    _apply_box_uv(me, tile_size=tile_size, phase_x=phase_x, phase_y=phase_y, phase_z=phase_z)
    obj = bpy.data.objects.new(name, me)
    _link_local_b(obj, root, col)
    return obj


def _add_cyl_bm(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    r0: float,
    r1: float | None = None,
    segs: int = 12,
    mat_idx: int = 0,
) -> None:
    if r1 is None:
        r1 = r0
    diff = p1 - p0
    ln = diff.length
    if ln < 1e-5:
        return
    prev_faces = set(bm.faces)
    mid = 0.5 * (p0 + p1)
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(diff.normalized())
    mat = Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r0,
        radius2=r1,
        depth=ln,
        matrix=mat,
    )
    if mat_idx != 0:
        for f in bm.faces:
            if f not in prev_faces:
                f.material_index = mat_idx


def _add_box_bm(
    bm: bmesh.types.BMesh,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat_idx: int = 0,
    bevel: float = 0.0,
) -> None:
    if x1 <= x0 + 1e-5 or y1 <= y0 + 1e-5 or z1 <= z0 + 1e-5:
        return
    prev_faces = set(bm.faces)
    prev_edges = set(bm.edges)
    m = (
        Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)))
        @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1.0))
    )
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    if bevel > 1e-5:
        new_edges = [e for e in bm.edges if e not in prev_edges]
        bmesh.ops.bevel(bm, geom=new_edges, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
    if mat_idx != 0:
        for f in bm.faces:
            if f not in prev_faces:
                f.material_index = mat_idx


def _box(
    root: bpy.types.Object,
    col: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat: bpy.types.Material,
    tile_size: float = 1.20,
    phase_x: float = 0.0,
    phase_y: float = 0.0,
    phase_z: float = 0.0,
    bevel: float = 0.0,
) -> bpy.types.Object:
    assert x1 > x0 + 1e-5 and y1 > y0 + 1e-5 and z1 > z0 + 1e-5, f"Invalid box {name}: {(x0,x1,y0,y1,z0,z1)}"
    bm = bmesh.new()
    _add_box_bm(bm, x0, x1, y0, y1, z0, z1, mat_idx=0, bevel=bevel)
    return _finalize_bm(
        bm, name, mat, root, col, smooth=False,
        tile_size=tile_size, phase_x=phase_x, phase_y=phase_y, phase_z=phase_z,
    )


def _uv_quad(
    root: bpy.types.Object,
    col: bpy.types.Collection,
    name: str,
    corners: tuple[Vector, Vector, Vector, Vector],
    mat: bpy.types.Material,
    uv_rect: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
    no_shadow: bool = False,
) -> bpy.types.Object:
    u0, v0, u1, v1 = uv_rect
    bm = bmesh.new()
    vs = [bm.verts.new(c) for c in corners]
    f = bm.faces.new(vs)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
        loop[uv_layer].uv = uv
    me = bpy.data.meshes.new(name)
    me.materials.append(mat)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    if no_shadow:
        obj.visible_shadow = False
    _link_local_b(obj, root, col)
    return obj


def _extruded_poly(
    root: bpy.types.Object,
    col: bpy.types.Collection,
    name: str,
    pts_xy: Sequence[tuple[float, float]],
    z0: float,
    z1: float,
    mat_top: bpy.types.Material,
    mat_side: bpy.types.Material,
    tile_size: float = 1.20,
    phase_x: float = 0.0,
    phase_y: float = 0.0,
) -> bpy.types.Object:
    bm = bmesh.new()
    bot = [bm.verts.new((x, y, z0)) for (x, y) in pts_xy]
    top = [bm.verts.new((x, y, z1)) for (x, y) in pts_xy]
    n = len(pts_xy)
    f_bot = bm.faces.new(list(reversed(bot)))
    f_top = bm.faces.new(top)
    f_bot.material_index = 1
    f_top.material_index = 0
    for i in range(n):
        j = (i + 1) % n
        fs = bm.faces.new((bot[i], bot[j], top[j], top[i]))
        fs.material_index = 1
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    me.materials.append(mat_top)
    me.materials.append(mat_side)
    bm.to_mesh(me)
    bm.free()
    _apply_box_uv(me, tile_size=tile_size, phase_x=phase_x, phase_y=phase_y)
    obj = bpy.data.objects.new(name, me)
    _link_local_b(obj, root, col)
    return obj


def _sloped_prism(
    root: bpy.types.Object,
    col: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    y0: float,
    z0b: float,
    z0t: float,
    y1: float,
    z1b: float,
    z1t: float,
    mat: bpy.types.Material,
    tile_size: float = 1.20,
) -> bpy.types.Object:
    bm = bmesh.new()
    vs = [
        bm.verts.new((x0, y0, z0b)), bm.verts.new((x0, y1, z1b)),
        bm.verts.new((x0, y1, z1t)), bm.verts.new((x0, y0, z0t)),
        bm.verts.new((x1, y0, z0b)), bm.verts.new((x1, y1, z1b)),
        bm.verts.new((x1, y1, z1t)), bm.verts.new((x1, y0, z0t)),
    ]
    for fi in ((0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
        bm.faces.new([vs[i] for i in fi])
    return _finalize_bm(bm, name, mat, root, col, smooth=False, tile_size=tile_size)


def _area_light(
    root: bpy.types.Object,
    col: bpy.types.Collection,
    name: str,
    loc_lb: tuple[float, float, float],
    energy: float,
    sx: float,
    sy: float,
    color: tuple[float, float, float] = (0.94, 0.97, 1.0),
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    ld = bpy.data.lights.new(name, type="AREA")
    ld.shape = "RECTANGLE"
    ld.size = sx
    ld.size_y = sy
    ld.energy = energy
    ld.color = color
    lo = bpy.data.objects.new(name, ld)
    _link_local_b(lo, root, col)
    lo.location = Vector(loc_lb)
    lo.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")
    lo.visible_camera = False
    lo.visible_glossy = False
    return lo


# =============================================================================
# MATERIALES (REUSA Y EMPACA TEXTURAS EXISTENTES)
# =============================================================================
def _load_pack_image(path: Path, colorspace: str = "sRGB") -> bpy.types.Image | None:
    if not path.exists():
        return None
    img = bpy.data.images.load(str(path.resolve()), check_existing=True)
    img.colorspace_settings.name = colorspace
    if img.packed_file is None:
        try:
            img.pack()
        except Exception:
            pass
    return img


def _ensure_sign_mat(name: str, img_path: Path, fallback: tuple[float, float, float], roughness: float = 0.36, extension: str = "CLIP") -> bpy.types.Material:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value = roughness
    img = _load_pack_image(img_path, "sRGB")
    if img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.extension = extension
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*fallback, 1.0)
    return m


def _ensure_solid_mat(name: str, rgb: tuple[float, float, float], roughness: float = 0.55, metallic: float = 0.0, spec: float = 0.45) -> bpy.types.Material:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = _get_bsdf(m)
    if bsdf is None:
        nt = m.node_tree
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None) or nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = spec
    return m


def _ensure_alpha_decal_mat(name: str, img_path: Path, roughness: float = 0.34) -> bpy.types.Material:
    """Material de calcomania con Alpha real + Backfacing->Transparent en Cycles (sin recuadro blanco)."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = roughness
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    mix_a = nt.nodes.new("ShaderNodeMixShader")
    mix_bf = nt.nodes.new("ShaderNodeMixShader")
    img = _load_pack_image(img_path, "sRGB")
    if img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.extension = "CLIP"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Alpha"], mix_a.inputs["Fac"])
    else:
        bsdf.inputs["Base Color"].default_value = (0.92, 0.84, 0.12, 1.0)
        mix_a.inputs["Fac"].default_value = 1.0
    nt.links.new(transp.outputs["BSDF"], mix_a.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix_a.inputs[2])
    nt.links.new(geom.outputs["Backfacing"], mix_bf.inputs["Fac"])
    nt.links.new(mix_a.outputs["Shader"], mix_bf.inputs[1])
    nt.links.new(transp.outputs["BSDF"], mix_bf.inputs[2])
    nt.links.new(mix_bf.outputs["Shader"], out.inputs["Surface"])
    return m


def _ensure_materials() -> dict[str, bpy.types.Material]:
    def req(nm: str, fallback_rgb=(0.5, 0.5, 0.5), rough=0.6) -> bpy.types.Material:
        m = bpy.data.materials.get(nm)
        if m is not None:
            return m
        return _ensure_solid_mat(nm, fallback_rgb, roughness=rough)

    def _dup_mat(src_nm: str, dst_nm: str, fallback_rgb=(0.33, 0.37, 0.41), rough=0.52) -> bpy.types.Material:
        existing = bpy.data.materials.get(dst_nm)
        if existing is not None:
            bpy.data.materials.remove(existing, do_unlink=True)
        src = bpy.data.materials.get(src_nm)
        if src is not None:
            dup = src.copy()
            dup.name = dst_nm
            return dup
        return _ensure_solid_mat(dst_nm, fallback_rgb, roughness=rough)

    def _splice_hsv(mat: bpy.types.Material, sat: float, val: float, hue: float = 0.5) -> None:
        bsdf = _get_bsdf(mat)
        if bsdf is None or not mat.use_nodes:
            return
        nt = mat.node_tree
        inp = bsdf.inputs["Base Color"]
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Hue"].default_value = hue
        hsv.inputs["Saturation"].default_value = sat
        hsv.inputs["Value"].default_value = val
        if inp.is_linked:
            src_sock = inp.links[0].from_socket
            nt.links.remove(inp.links[0])
            nt.links.new(src_sock, hsv.inputs["Color"])
        else:
            hsv.inputs["Color"].default_value = tuple(inp.default_value)
        nt.links.new(hsv.outputs["Color"], inp)

    def _splice_rough_scale(mat: bpy.types.Material, mult: float, clamp_min: float = 0.08, clamp_max: float = 0.96) -> None:
        bsdf = _get_bsdf(mat)
        if bsdf is None or not mat.use_nodes:
            return
        nt = mat.node_tree
        inp = bsdf.inputs["Roughness"]
        if inp.is_linked:
            src_sock = inp.links[0].from_socket
            nt.links.remove(inp.links[0])
            mr = nt.nodes.new("ShaderNodeMath")
            mr.operation = "MULTIPLY"
            mr.inputs[1].default_value = mult
            cl = nt.nodes.new("ShaderNodeClamp")
            cl.inputs["Min"].default_value = clamp_min
            cl.inputs["Max"].default_value = clamp_max
            nt.links.new(src_sock, mr.inputs[0])
            nt.links.new(mr.outputs["Value"], cl.inputs["Value"])
            nt.links.new(cl.outputs["Result"], inp)
        else:
            inp.default_value = max(clamp_min, min(clamp_max, inp.default_value * mult))

    # --- Iter 16 PBR Fase 1: clones exclusivos PB_HallEsc_* (NUNCA mutar materiales compartidos!) ---
    m_blue_stucco = _dup_mat("Pared_Estuco_Azul_Aviacion", "PB_HallEsc_Estuco_Azul_Int", (0.015, 0.075, 0.44), 0.72)
    if m_blue_stucco.use_nodes:
        nt_b = m_blue_stucco.node_tree
        hsv1 = nt_b.nodes.get("IUAC_LD_HSV")
        if hsv1 and hsv1.type == "HUE_SAT":
            hsv1.inputs["Saturation"].default_value = 1.24
            hsv1.inputs["Value"].default_value = 0.92
        hsv2 = nt_b.nodes.get("IUAC_LD3_StuccoHSV")
        if hsv2 and hsv2.type == "HUE_SAT":
            hsv2.inputs["Saturation"].default_value = 1.20
            hsv2.inputs["Value"].default_value = 0.95
        for n in nt_b.nodes:
            if n.type == "NORMAL_MAP":
                n.inputs["Strength"].default_value = 0.95
            elif n.type == "BUMP":
                n.inputs["Strength"].default_value = 0.52
                n.inputs["Distance"].default_value = 0.006

    m_blue_smooth = _dup_mat("Int_Azul_Liso_PB", "PB_HallEsc_Azul_Liso", (0.010, 0.062, 0.44), 0.46)
    bsdf_bs = _get_bsdf(m_blue_smooth)
    if bsdf_bs is not None:
        if not bsdf_bs.inputs["Base Color"].is_linked:
            bsdf_bs.inputs["Base Color"].default_value = (0.010, 0.062, 0.44, 1.0)
        if not bsdf_bs.inputs["Roughness"].is_linked:
            bsdf_bs.inputs["Roughness"].default_value = 0.46

    m_terrazzo_pb = _dup_mat("Int_Terrazzo_PB_Gris", "PB_HallEsc_Terrazzo_1m", (0.20, 0.24, 0.28), 0.30)
    _splice_hsv(m_terrazzo_pb, sat=1.06, val=0.68)
    _splice_rough_scale(m_terrazzo_pb, mult=0.72, clamp_min=0.18, clamp_max=0.58)
    bsdf_tp = _get_bsdf(m_terrazzo_pb)
    if bsdf_tp is not None:
        if "Clearcoat" in bsdf_tp.inputs:
            bsdf_tp.inputs["Clearcoat"].default_value = 0.34
        elif "Coat Weight" in bsdf_tp.inputs:
            bsdf_tp.inputs["Coat Weight"].default_value = 0.34
    if m_terrazzo_pb.use_nodes:
        gb = m_terrazzo_pb.node_tree.nodes.get("IUAC_LD3_FloorGroutBump")
        if gb and gb.type == "BUMP":
            gb.inputs["Strength"].default_value = 0.32
            gb.inputs["Distance"].default_value = 0.005

    m_rodapie_gran = _dup_mat("Int_Terrazzo_PB_Gris", "PB_HallEsc_Rodapie_Granito", (0.14, 0.17, 0.20), 0.34)
    _splice_hsv(m_rodapie_gran, sat=1.02, val=0.46)
    _splice_rough_scale(m_rodapie_gran, mult=0.80, clamp_min=0.22, clamp_max=0.62)

    # --- Iter 17 PBR Fase 2: concreto blanco, zocalo gris claro, terrazzo escalera, tableros y pasamanos ---
    m_wall_white = _dup_mat("Int_Pared_Blanca_Satin", "PB_HallEsc_Concreto_Blanco", (0.82, 0.84, 0.86), 0.78)
    _splice_rough_scale(m_wall_white, mult=1.16, clamp_min=0.55, clamp_max=0.92)
    if m_wall_white.use_nodes:
        rb = m_wall_white.node_tree.nodes.get("IUAC_LD3_RollerBump")
        if rb and rb.type == "BUMP":
            rb.inputs["Strength"].default_value = 0.06
            rb.inputs["Distance"].default_value = 0.004

    m_zocalo_gris = _dup_mat("Int_Zocalo_Gris_Medio", "PB_HallEsc_Zocalo_Gris", (0.28, 0.31, 0.34), 0.56)
    _splice_hsv(m_zocalo_gris, sat=0.85, val=1.95)

    m_terrazzo_esc = _dup_mat("Int_Terrazzo_Escalera_Claro", "PB_HallEsc_Terrazzo_Esc", (0.68, 0.65, 0.58), 0.50)
    _splice_hsv(m_terrazzo_esc, sat=1.18, val=1.16, hue=0.495)
    if m_terrazzo_esc.use_nodes:
        gb2 = m_terrazzo_esc.node_tree.nodes.get("IUAC_LD3_FloorGroutBump")
        if gb2 and gb2.type == "BUMP":
            gb2.inputs["Strength"].default_value = 0.18

    m_gris_tablero = _dup_mat("Int_Gris_Tablero_Medio", "PB_HallEsc_Gris_Tablero", (0.29, 0.33, 0.37), 0.48)
    bsdf_gt = _get_bsdf(m_gris_tablero)
    if bsdf_gt is not None and m_gris_tablero.use_nodes:
        if not bsdf_gt.inputs["Base Color"].is_linked:
            bsdf_gt.inputs["Base Color"].default_value = (0.29, 0.33, 0.37, 1.0)
        if not bsdf_gt.inputs["Roughness"].is_linked:
            bsdf_gt.inputs["Roughness"].default_value = 0.48
        nt_gt = m_gris_tablero.node_tree
        tc = nt_gt.nodes.new("ShaderNodeTexCoord")
        ns = nt_gt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = 120.0
        ns.inputs["Detail"].default_value = 4.0
        bm_n = nt_gt.nodes.new("ShaderNodeBump")
        bm_n.inputs["Strength"].default_value = 0.025
        bm_n.inputs["Distance"].default_value = 0.0015
        nt_gt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
        nt_gt.links.new(ns.outputs["Fac"], bm_n.inputs["Height"])
        nt_gt.links.new(bm_n.outputs["Normal"], bsdf_gt.inputs["Normal"])

    m_gris_panel = _dup_mat("PB_HallEsc_Gris_Tablero", "PB_HallEsc_Gris_Panel", (0.29, 0.33, 0.37), 0.44)
    bsdf_gp = _get_bsdf(m_gris_panel)
    if bsdf_gp is not None and not bsdf_gp.inputs["Roughness"].is_linked:
        bsdf_gp.inputs["Roughness"].default_value = 0.44

    m_metal_dark = _dup_mat("Int_Metal_Oscuro", "PB_HallEsc_Pasamanos_Metal", (0.032, 0.036, 0.044), 0.28)
    _splice_rough_scale(m_metal_dark, mult=0.76, clamp_min=0.16, clamp_max=0.46)
    bsdf_md = _get_bsdf(m_metal_dark)
    if bsdf_md is not None:
        bsdf_md.inputs["Metallic"].default_value = 0.84

    mats = {
        "blue_stucco": m_blue_stucco,
        "blue_smooth": m_blue_smooth,
        "entrecalle": req("Int_Entrecalle_PB", (0.36, 0.40, 0.47), 0.62),
        "terrazzo_pb": m_terrazzo_pb,
        "rodapie_granito": m_rodapie_gran,
        "terrazzo_esc": m_terrazzo_esc,
        "ceil_white": req("Int_Techo_Blanco_Mate", (0.86, 0.87, 0.88), 0.80),
        "wall_white": m_wall_white,
        "zocalo_gris": m_zocalo_gris,
        "gris_tablero": m_gris_tablero,
        "gris_panel": m_gris_panel,
        "metal_dark": m_metal_dark,
        "navy_panel": _ensure_solid_mat("PB_HallEsc_Tablero_AzulMarino", (0.014, 0.024, 0.058), roughness=0.38, metallic=0.35),
        "inox": req("Int_Acero_Inox", (0.74, 0.76, 0.78), 0.22),
        "pipe_white": req("Int_Tuberia_Blanca_EMT", (0.76, 0.78, 0.80), 0.36),
        "pipe_red": req("Int_Tuberia_Roja_Incendio", (0.40, 0.045, 0.035), 0.42),
        "pipe_dark": _ensure_solid_mat("PB_HallEsc_Tuberia_Oscura", (0.06, 0.065, 0.07), roughness=0.52, metallic=0.55),
        "jbox_grey": req("Int_Puerta_Gris_Claro", (0.28, 0.30, 0.32), 0.46),
        "notice_white": req("Int_Puerta_Blanca", (0.82, 0.82, 0.80), 0.42),
        "led_frio": req("Int_LED_Frio_5000K", (0.94, 0.97, 1.0), 0.20),
        "dark_gap": _ensure_solid_mat("PB_HallEsc_Rendija_Oscura", (0.012, 0.014, 0.018), roughness=0.95),
        "yellow_tape": _ensure_sign_mat("PB_HallEsc_Cinta_AmarillaNegra", TEX_INT_DIR / "cinta_antideslizante_amarilla_negra.png", (0.78, 0.56, 0.03), 0.65, extension="REPEAT"),
        "tex_volt": _ensure_alpha_decal_mat("PB_HallEsc_Tex_Volt_Tri", TEX_INT_DIR / "aviso_alto_voltaje_triangular.png", 0.34),
        "tex_limp": _ensure_sign_mat("Tex_Aviso_Limpieza_INAC", TEX_INT_DIR / "aviso_limpieza_inac.png", (0.85, 0.86, 0.88), 0.42),
        "tex_evac": _ensure_sign_mat("PB_HallEsc_Tex_Evac", TEX_INT_DIR / "senal_evacuacion_izq_512.png", (0.05, 0.48, 0.16), 0.34),
    }
    return mats


# =============================================================================
# LIMPIEZA IDEMPOTENTE + INVARIANZA + CORTE INTERNO PB_Losa_Cubierta_Principal
# =============================================================================
def _remove_prefix_objs(prefix: str) -> int:
    to_del = [o for o in bpy.data.objects if o.name.startswith(prefix)]
    for o in to_del:
        data = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if data is not None and data.users == 0:
            if isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
            elif isinstance(data, bpy.types.Light):
                bpy.data.lights.remove(data)
    return len(to_del)


def _snapshot_exterior(inv_root: Matrix) -> dict[str, tuple[float, float, float, float, float, float]]:
    snap = {}
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render:
            continue
        if o.name.startswith((
            "Torre_Anillo_", "Torre_Tambor_", "Torre_Pilastra_", "Torre_Vidrio_",
            "Torre_Ventana_", "Torre_Zocalo_", "Torre_Losa_Azotea", "Torre_Barandal_",
            "IUAC_Frente_", "IUAC_Columna_Gris_", "IUAC_Ventanal_", "IUAC_Puerta_Doble_",
            "PA_Espina_Central", "PA_Espina_Este_", "PA_Charlie_", "Jardinera_",
            "PB_RecP_Muro_Norte", "PB_PP_Piso_1x1m", "RecP_Muro_Concreto_Fondo",
        )):
            snap[o.name] = _bbox_lb(o, inv_root)
    return snap


def _cut_losa_cubierta_north_void(root: bpy.types.Object, col_ext: bpy.types.Collection, y_north_outer: float) -> bool:
    """Corte booleano idempotente en PB_Losa_Cubierta_Principal (100% oculto bajo PA_Espina_Central)."""
    losa = bpy.data.objects.get("PB_Losa_Cubierta_Principal")
    if losa is None or losa.type != "MESH":
        return False
    # Check if already cut (raycast up at (-3.0, 4.5, 3.0) -> shouldn't hit losa)
    inv_losa = losa.matrix_world.inverted()
    mw_root = root.matrix_world
    hit, _, _, _ = losa.ray_cast(inv_losa @ (mw_root @ Vector((-3.0, 4.45, 3.0))), (inv_losa.to_3x3() @ (mw_root.to_3x3() @ Vector((0, 0, 1)))).normalized(), distance=1.2)
    if not hit:
        return False

    cutter = _box(
        root, col_ext, f"{PREFIX}Tmp_LosaCutter",
        -5.90, 0.04, 4.00, y_north_outer + 0.06, 3.35, 3.85,
        bpy.data.materials.get("Int_Techo_Blanco_Mate") or bpy.data.materials[0],
    )
    try:
        mod = losa.modifiers.new(name="PB_HallEsc_Cut_Tmp", type="BOOLEAN")
        mod.operation = "DIFFERENCE"
        mod.solver = "EXACT"
        mod.object = cutter
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        eval_obj = losa.evaluated_get(deps)
        new_me = bpy.data.meshes.new_from_object(eval_obj)
        old_me = losa.data
        losa.modifiers.remove(mod)
        losa.data = new_me
        new_me.name = old_me.name + "_tmp"
        if old_me.users == 0:
            bpy.data.meshes.remove(old_me)
        new_me.name = "PB_Losa_Cubierta_Principal"
        return True
    finally:
        me_c = cutter.data
        bpy.data.objects.remove(cutter, do_unlink=True)
        if me_c and me_c.users == 0:
            bpy.data.meshes.remove(me_c)


# =============================================================================
# CONSTRUCCIÓN DEL HALL AZUL PB + PORTAL ESTE + PASAJE VANO 0 + TUBERÍAS
# =============================================================================
def _build_hall_pb(root: bpy.types.Object, col: bpy.types.Collection, mats: dict[str, bpy.types.Material], P: dict) -> None:
    yn = P["y_north_inner"]
    yn_out = P["y_north_outer"]
    xw = P["x_hall_w"]
    xpi = P["x_portal_in"]
    xpo = P["x_portal_out"]
    yps = P["y_portal_s"]
    ypn = P["y_portal_n"]
    zpl = P["z_portal_lintel"]
    zc = P["z_hall_ceil"]
    zb = P["z_baseboard"]
    ze1 = P["z_ent1"]
    ze2 = P["z_ent2"]
    ts = P["tile_2x2_size"]
    px = P["uv_phase_x"]
    py = P["uv_phase_y"]
    cx = P["cx"]
    cy = P["cy"]
    r_in = P["r_in"]

    # 1. Piso continuo PB (Hall Azul + Pasaje Vano 0) calibrado a 1.00 m x 1.00 m exactos
    _box(root, col, f"{PREFIX}Hall_Piso", xw, 3.40, 0.00, yn, -0.04, 0.006, mats["terrazzo_pb"], tile_size=ts, phase_x=px, phase_y=py)
    # Piso semicircular torre PB (se une en Y=0.00 sin z-fighting: z1=0.005)
    pts_pb = [(xw, 0.00), (xw, cy)]
    for i in range(1, 29):
        a = math.radians(180.0 + 180.0 * (i / 28.0))
        pts_pb.append((cx + (r_in - 0.002) * math.cos(a), cy + (r_in - 0.002) * math.sin(a)))
    pts_pb.extend([(xpo - 0.34, cy), (xpo - 0.34, 0.00)])
    _extruded_poly(root, col, f"{PREFIX}Torre_Piso_PB", pts_pb, -0.04, 0.005, mats["terrazzo_pb"], mats["terrazzo_pb"], tile_size=ts, phase_x=px, phase_y=py)
    # Banda de umbral continua de 0.34 m bajo portal Este (X in [-0.34, 0.00])
    _box(root, col, f"{PREFIX}Portal_Umbral", xpi, xpo, yps, ypn, 0.006, 0.009, mats["terrazzo_pb"], tile_size=ts, phase_x=px, phase_y=py)

    # 2. Techo blanco liso Hall PB (Z=4.18..4.198, 2 mm bajo PA_Espina_Central Z=4.20 => 0 franja azul, 0 Z-fighting!)
    _box(root, col, f"{PREFIX}Hall_Techo", xw, xpo, P["y_stair_foot"], yn, zc, zc + 0.018, mats["ceil_white"], tile_size=2.0)

    # 3. Muro Norte Hall Azul (extendido a Y=4.72..4.86) + rodapie granito 0.13 m + 2 entrecalles
    _box(root, col, f"{PREFIX}Muro_Norte", xw, xpo, yn, yn_out, 0.00, zc + 0.02, mats["blue_stucco"], tile_size=1.4)
    _box(root, col, f"{PREFIX}Rodapie_N", xw + 0.10, xpi, yn - 0.022, yn, 0.006, zb, mats["rodapie_granito"], tile_size=0.48)
    for ze in (ze1, ze2):
        _box(root, col, f"{PREFIX}Ent_N_{ze:.2f}", xw + 0.10, xpi, yn - 0.012, yn + 0.002, ze - 0.016, ze + 0.016, mats["entrecalle"])

    # 4. Muro Oeste azul (Y in [2.35, 4.72]) + puerta/nicho ciego azul liso + rodapie + entrecalles
    yw_s = P["y_hall_west_s"]
    _box(root, col, f"{PREFIX}Muro_Oeste", xw, xw + 0.10, yw_s, yn, 0.00, zc + 0.02, mats["blue_stucco"], tile_size=1.4)
    _box(root, col, f"{PREFIX}Nicho_Azul_Liso", xw + 0.095, xw + 0.112, P["y_niche_s"], P["y_niche_n"], 0.006, P["z_niche_top"], mats["blue_smooth"], tile_size=1.4)
    _box(root, col, f"{PREFIX}Rodapie_O", xw + 0.10, xw + 0.122, yw_s, yn - 0.022, 0.006, zb, mats["rodapie_granito"], tile_size=0.48)
    # Liston/entrecalle cruza pared oeste y nicho azul liso limpiamente
    for ze in (ze1, ze2):
        x_e = xw + 0.118 if ze < P["z_niche_top"] else xw + 0.108
        _box(root, col, f"{PREFIX}Ent_O_{ze:.2f}", xw + 0.096, x_e, yw_s, yn, ze - 0.016, ze + 0.016, mats["entrecalle"])
    # Liston azul superior sobre nicho (soporte de conduits en 005/006, Z~3.05..3.25)
    _box(root, col, f"{PREFIX}Liston_Oeste_Sup", xw + 0.10, xw + 0.165, P["y_niche_s"] + 0.25, P["y_niche_n"] - 0.15, 3.04, 3.24, mats["blue_smooth"], bevel=0.006)

    # 5. Muro Portal Este de espesor estructural real 0.34 m (X in [-0.34, 0.00])
    # Pilar Sur Y[0.30, 1.00], Vano Y[1.00, 4.18] x Z[0, 2.55], Pilar Norte Y[4.18, 4.72]
    _box(root, col, f"{PREFIX}Portal_Muro_Sup", xpi, xpo, 0.00, yn, zpl, zc + 0.02, mats["blue_stucco"], tile_size=1.4)
    _box(root, col, f"{PREFIX}Portal_Pilar_S", xpi, xpo, 0.00, yps, 0.00, zpl, mats["blue_stucco"], tile_size=1.4)
    _box(root, col, f"{PREFIX}Portal_Pilar_N", xpi, xpo, ypn, yn, 0.00, zpl, mats["blue_stucco"], tile_size=1.4)
    # Rodapies envolviendo jambas Sur y Norte
    _box(root, col, f"{PREFIX}Rodapie_E_N", xpi - 0.022, xpi, ypn, yn - 0.022, 0.006, zb, mats["rodapie_granito"], tile_size=0.48)
    _box(root, col, f"{PREFIX}Rodapie_E_N_Jamb", xpi - 0.022, xpo + 0.002, ypn - 0.022, ypn, 0.006, zb, mats["rodapie_granito"], tile_size=0.48)
    _box(root, col, f"{PREFIX}Rodapie_E_S", xpi - 0.022, xpi, 0.30, yps, 0.006, zb, mats["rodapie_granito"], tile_size=0.48)
    _box(root, col, f"{PREFIX}Rodapie_E_S_Jamb", xpi - 0.022, xpo + 0.002, yps, yps + 0.022, 0.006, zb, mats["rodapie_granito"], tile_size=0.48)
    # Paramento interior blanco+gris junto a Tramo 1 en X=-0.34 (hasta techo Z=4.18, sin franja azul en CAM_D2)
    yf_h = P["y_stair_foot"]
    _box(root, col, f"{PREFIX}MuroE_Tramo1_Inf", xpi - 0.012, xpi + 0.002, 0.00, yf_h + 0.02, 0.006, 1.32, mats["zocalo_gris"])
    _box(root, col, f"{PREFIX}MuroE_Tramo1_Sup", xpi - 0.012, xpi + 0.002, 0.00, yf_h + 0.02, 1.32, zc, mats["wall_white"])
    # Entrecalles muro Este envolviendo derrames del portal en Z=1.40 (arrancan desde Y=yf_h+0.02 en el lado Sur)
    _box(root, col, f"{PREFIX}Ent_E_N_1.40", xpi - 0.012, xpi + 0.002, ypn, yn, ze1 - 0.016, ze1 + 0.016, mats["entrecalle"])
    _box(root, col, f"{PREFIX}Ent_E_N_Jamb_1.40", xpi - 0.012, xpo + 0.002, ypn - 0.012, ypn + 0.002, ze1 - 0.016, ze1 + 0.016, mats["entrecalle"])
    _box(root, col, f"{PREFIX}Ent_E_S_1.40", xpi - 0.012, xpi + 0.002, yf_h + 0.02, yps, ze1 - 0.016, ze1 + 0.016, mats["entrecalle"])
    _box(root, col, f"{PREFIX}Ent_E_S_Jamb_1.40", xpi - 0.012, xpo + 0.002, yps - 0.002, yps + 0.012, ze1 - 0.016, ze1 + 0.016, mats["entrecalle"])
    _box(root, col, f"{PREFIX}Ent_E_T_2.84", xpi - 0.012, xpi + 0.002, yf_h + 0.02, yn, ze2 - 0.016, ze2 + 0.016, mats["entrecalle"])

    # 6. Sincronizacion interior del Pasaje Vano 0 (0 cambios a fachada exterior)
    if P["enable_pasaje_sync"]:
        pas_fondo = bpy.data.objects.get("IUAC_Pasaje_Fondo_Muro")
        if pas_fondo is not None:
            pas_fondo.hide_viewport = True
            pas_fondo.hide_render = True
        # Nuevo muro Norte de Vano 0 alineado a Y=4.72..4.86 (delante de Mesh_59 Y=4.865)
        zp_c = P["z_pasaje_ceil"]
        _box(root, col, f"{PREFIX}Pasaje_Muro_N", 0.00, 3.40, yn, yn_out, 0.00, zp_c + 0.02, mats["blue_stucco"], tile_size=1.4)
        _box(root, col, f"{PREFIX}Pasaje_Rodapie_N", 0.00, 3.40, yn - 0.022, yn, 0.006, zb, mats["rodapie_granito"], tile_size=0.48)
        for ze in (ze1, ze2):
            _box(root, col, f"{PREFIX}Pasaje_Ent_N_{ze:.2f}", 0.00, 3.40, yn - 0.012, yn + 0.002, ze - 0.016, ze + 0.016, mats["entrecalle"])
        # Plafon extension Norte de Vano 0 (cubre hueco Y=4.30..4.86 sin tocar exterior)
        _box(root, col, f"{PREFIX}Pasaje_Plafon_ExtN", -0.02, 3.44, 4.28, yn_out, zp_c, zp_c + 0.06, mats["ceil_white"], tile_size=1.8)
        # Cara interior azul lisa en X=3.40 (Z=0..3.55) + labio superior + rendija oscura (Z=3.55..3.68), sin tocar Recepcion (X>=3.52)
        zb_top = P["z_pasaje_blue_wall_top"]
        _box(root, col, f"{PREFIX}Pasaje_Muro_E_Liso", 3.36, 3.40, 0.45, yn, 0.00, zb_top, mats["blue_smooth"], tile_size=1.4)
        _box(root, col, f"{PREFIX}Pasaje_Rendija_E_Sup", 3.385, 3.405, 0.45, yn, zb_top, zp_c, mats["dark_gap"])
        # Finisima junta/moldura horizontal bajo el dintel de la rendija (como en IMG20261217162649)
        _box(root, col, f"{PREFIX}Pasaje_Labio_E_Sup", 3.356, 3.385, 0.45, yn, zb_top - 0.025, zb_top, mats["entrecalle"])
        # Señal verde/roja evacuacion (<-) en muro Norte de Vano 0 mirando -Y (visible desde Hall en 006)
        _uv_quad(
            root, col, f"{PREFIX}Pasaje_Senal_Evac",
            (Vector((1.48, yn - 0.018, ze1 + 0.18)), Vector((1.96, yn - 0.018, ze1 + 0.18)),
             Vector((1.96, yn - 0.018, ze1 + 0.42)), Vector((1.48, yn - 0.018, ze1 + 0.42))),
            mats["tex_evac"], no_shadow=True,
        )

    # 7. Tuberias expuestas de techo + 2 cajas empalme NO + plafon redondo 3D centrado (005_Techo / 006_Hall)
    if P["enable_pipes_plafon"]:
        bm_jb = bmesh.new()
        # Caja superior mas grande + caja inferior pegadas al rincon NO (005_Techo)
        _add_box_bm(bm_jb, xw + 0.10, xw + 0.24, yn - 0.22, yn - 0.01, 3.44, 3.74, 0, bevel=0.006)
        _add_box_bm(bm_jb, xw + 0.10, xw + 0.22, yn - 0.18, yn - 0.01, 3.12, 3.36, 0, bevel=0.006)
        _finalize_bm(bm_jb, f"{PREFIX}Cajas_Empalme_NO", mats["jbox_grey"], root, col)

        bm_pw = bmesh.new()
        bm_pd = bmesh.new()
        bm_pr = bmesh.new()
        # 2 conduits blancos + 1 tubo oscuro muro Oeste sobre liston azul bajando hacia las cajas
        def _add_poly_pipe(bm_target: bmesh.types.BMesh, pts: Sequence[Vector], r: float, segs: int = 10) -> None:
            for a, b in zip(pts[:-1], pts[1:]):
                _add_cyl_bm(bm_target, a, b, r, segs=segs)
                bmesh.ops.create_uvsphere(bm_target, u_segments=8, v_segments=6, radius=r * 1.02, matrix=Matrix.Translation(b))

        _add_poly_pipe(bm_pw, [
            Vector((xw + 0.155, 2.38, 3.32)),
            Vector((xw + 0.175, 2.75, 3.22)),
            Vector((xw + 0.165, yn - 0.12, 3.22)),
        ], 0.022)
        _add_poly_pipe(bm_pw, [
            Vector((xw + 0.155, 2.38, 3.68)),
            Vector((xw + 0.175, 3.60, 3.46)),
            Vector((xw + 0.175, yn - 0.12, 3.54)),
        ], 0.022)
        _add_poly_pipe(bm_pd, [
            Vector((xw + 0.150, 2.38, 3.92)),
            Vector((xw + 0.185, yn - 0.12, 3.68)),
        ], 0.020)

        # Tuberia 1 (Superior EMT blanca/gris sobre el TECHO BLANCO con codo curvo negro y 4 abrazaderas + quiebre Este)
        def _curve_arc(p0: Vector, ctrl: Vector, p1: Vector, n_seg: int = 8) -> list[Vector]:
            pts_c = []
            for ii in range(n_seg + 1):
                t = ii / n_seg
                q = (1 - t) ** 2 * p0 + 2 * (1 - t) * t * ctrl + t ** 2 * p1
                pts_c.append(q)
            return pts_c

        y_p1 = yn - 0.44
        z_p1 = zc - 0.036
        # Codo curvo oscuro desde caja superior hasta techo blanco
        codo1 = _curve_arc(Vector((xw + 0.21, yn - 0.14, 3.68)), Vector((xw + 0.21, y_p1, z_p1)), Vector((xw + 0.56, y_p1, z_p1)), 8)
        _add_poly_pipe(bm_pd, codo1, 0.025, segs=10)
        p1_run = [
            Vector((xw + 0.56, y_p1, z_p1)),
            Vector((-1.32, y_p1, z_p1)),
            Vector((-0.34, yn - 0.12, z_p1 - 0.16)),
        ]
        _add_poly_pipe(bm_pw, p1_run, 0.024, segs=10)
        for bx_c in (-4.68, -3.52, -2.42, -1.42):
            _add_box_bm(bm_pd, bx_c - 0.026, bx_c + 0.026, y_p1 - 0.048, y_p1 + 0.048, z_p1 - 0.030, zc, 0)

        # Tuberia 2 (Media EMT blanca/gris con codo curvo 90° pegada cerca del techo en varillas roscadas)
        y_p2 = yn - 0.14
        z_p2 = zc - 0.22
        codo2 = _curve_arc(Vector((xw + 0.24, y_p2, 3.55)), Vector((xw + 0.28, y_p2, z_p2)), Vector((xw + 0.62, y_p2, z_p2)), 8)
        _add_poly_pipe(bm_pw, codo2, 0.023, segs=10)
        _add_poly_pipe(bm_pw, [
            Vector((xw + 0.62, y_p2, z_p2)),
            Vector((-1.25, y_p2, z_p2)),
            Vector((-0.18, y_p2, z_p2 - 0.08)),
        ], 0.023, segs=10)
        for hx_r in (-4.40, -3.10, -1.75):
            _add_cyl_bm(bm_pd, Vector((hx_r, y_p2, z_p2 - 0.03)), Vector((hx_r, y_p2, zc)), 0.008, segs=6)
            _add_cyl_bm(bm_pd, Vector((hx_r, y_p2, zc - 0.015)), Vector((hx_r, y_p2, zc)), 0.024, segs=8)

        # Tuberia 3 (Roja inferior con bayoneta suave 45° abrazando a Tuberia 2 hacia Vano 0)
        y_p3 = yn - 0.09
        z_p3 = zc - 0.33
        r_pts = [
            Vector((xw + 0.23, y_p3, 3.44)),
            Vector((xw + 0.50, y_p3, 3.44)),
            Vector((xw + 0.86, y_p3, z_p3)),
            Vector((-0.02, y_p3, z_p3)),
        ]
        _add_poly_pipe(bm_pr, r_pts, 0.021, segs=10)
        for hx_r in (-4.10, -2.55, -1.10):
            _add_cyl_bm(bm_pd, Vector((hx_r, y_p3, z_p3 - 0.028)), Vector((hx_r, y_p3, zc)), 0.006, segs=6)

        _finalize_bm(bm_pw, f"{PREFIX}Conduits_EMT_Blanco", mats["pipe_white"], root, col, smooth=True)
        _finalize_bm(bm_pd, f"{PREFIX}Conduits_Abrazaderas_Osc", mats["pipe_dark"], root, col, smooth=True)
        _finalize_bm(bm_pr, f"{PREFIX}Conduit_Rojo_Incendio", mats["pipe_red"], root, col, smooth=True)

        # Plafon redondo blanco montado en superficie (aro blanco + centro blanco + anillo socket interior como 005/006)
        lx, ly = -2.85, 2.95
        bm_lr = bmesh.new()
        _add_cyl_bm(bm_lr, Vector((lx, ly, zc - 0.072)), Vector((lx, ly, zc)), 0.150, 0.158, segs=28)
        for i_cl in range(3):
            ang = math.radians(i_cl * 120.0 + 30.0)
            cx_c = lx + 0.152 * math.cos(ang)
            cy_c = ly + 0.152 * math.sin(ang)
            _add_box_bm(bm_lr, cx_c - 0.011, cx_c + 0.011, cy_c - 0.011, cy_c + 0.011, zc - 0.076, zc - 0.036, 0)
        _finalize_bm(bm_lr, f"{PREFIX}Plafon_Aro_3D", mats["ceil_white"], root, col, smooth=True)
        bm_lr_in = bmesh.new()
        _add_cyl_bm(bm_lr_in, Vector((lx, ly, zc - 0.076)), Vector((lx, ly, zc - 0.070)), 0.122, 0.126, segs=24)
        _finalize_bm(bm_lr_in, f"{PREFIX}Plafon_Aro_Int", mats["jbox_grey"], root, col, smooth=True)
        bm_ld = bmesh.new()
        _add_cyl_bm(bm_ld, Vector((lx, ly, zc - 0.077)), Vector((lx, ly, zc - 0.068)), 0.112, 0.115, segs=24)
        _finalize_bm(bm_ld, f"{PREFIX}Plafon_Difusor_3D", mats["ceil_white"], root, col, smooth=True)
        bm_ls = bmesh.new()
        _add_cyl_bm(bm_ls, Vector((lx, ly, zc - 0.080)), Vector((lx, ly, zc - 0.074)), 0.022, 0.022, segs=12)
        _finalize_bm(bm_ls, f"{PREFIX}Plafon_Socket", mats["jbox_grey"], root, col, smooth=True)
        _area_light(root, col, f"{PREFIX}Plafon_Luz", (lx, ly, zc - 0.12), energy=14.0, sx=0.30, sy=0.30, color=(0.95, 0.97, 1.0))


# =============================================================================
# ESCALERA CURVA EN U + ESTRUCTURA MONOLITICA BAJO TRAMO 1, DESCANSO Y TRAMO 2
# =============================================================================
def _tower_x_bounds(y_val: float, cx: float, cy: float, r_safe: float = 2.735) -> tuple[float, float]:
    dy = max(0.0, cy - y_val)
    if dy >= r_safe:
        return (cx, cx)
    dx = math.sqrt(r_safe * r_safe - dy * dy)
    return (cx - dx, cx + dx)


def _build_stairs_and_understructure(root: bpy.types.Object, col: bpy.types.Collection, mats: dict[str, bpy.types.Material], P: dict) -> None:
    cx, cy, r_in = P["cx"], P["cy"], P["r_in"]
    yf = P["y_stair_foot"]
    yl = P["y_land_edge"]
    z_lb = P["z_land_bot"]
    z_lt = P["z_land_top"]
    z_pa = P["z_pa_top"]
    n1 = P["n_risers_t1"]
    n2 = P["n_risers_t2"]
    nt1 = n1 - 1
    nt2 = n2 - 1
    dy1 = (yf - yl) / nt1
    dz1 = z_lt / n1
    dy2 = (yf - yl) / nt2
    dz2 = (z_pa - z_lt) / n2
    st1 = P["slab_thick_t1"]
    st2 = P["slab_thick_t2"]
    m_esc = mats["terrazzo_esc"]
    m_wh = mats["wall_white"]
    m_zg = mats["zocalo_gris"]
    m_yel = mats["yellow_tape"]
    m_metal = mats["metal_dark"]

    def z_sof1(y: float) -> float:
        # Sofito inclinado real bajo Tramo 1: termina en z_lb=2.06 en yl=-2.75 (sin doble resta!)
        t = max(0.0, min(1.0, (yf - y) / (yf - yl)))
        return max(0.0, t * z_lt - 0.14) if t < 0.96 else z_lb

    def z_sof2(y: float) -> float:
        t = (y - yl) / (yf - yl)
        return z_lb + t * (z_pa - st2 - z_lb)

    # ---- TRAMO 1 (Este, sube de Y=yf hacia Y=yl, Z=0 -> z_lt) ----
    bm_s1 = bmesh.new()
    bm_y1 = bmesh.new()
    for k in range(nt1):
        y_a = yf - k * dy1
        y_b = yf - (k + 1) * dy1
        z_t = (k + 1) * dz1
        z_sa = z_sof1(y_a)
        z_sb = z_sof1(y_b)
        _, x_hi = _tower_x_bounds(y_b, cx, cy)
        sx0, sx1 = P["x_t1_w"], min(-0.345, x_hi)
        v = [
            bm_s1.verts.new((sx0, y_a, z_sa)), bm_s1.verts.new((sx0, y_a, z_t)),
            bm_s1.verts.new((sx0, y_b, z_t)),  bm_s1.verts.new((sx0, y_b, z_sb)),
            bm_s1.verts.new((sx1, y_a, z_sa)), bm_s1.verts.new((sx1, y_a, z_t)),
            bm_s1.verts.new((sx1, y_b, z_t)),  bm_s1.verts.new((sx1, y_b, z_sb)),
        ]
        for fi, mi in (
            ((0, 4, 5, 1), 0), ((1, 5, 6, 2), 0),
            ((2, 6, 7, 3), 1), ((3, 7, 4, 0), 1),
            ((0, 1, 2, 3), 1), ((4, 7, 6, 5), 1),
        ):
            f = bm_s1.faces.new([v[i] for i in fi])
            f.material_index = mi
        if k <= 4:
            strip_x0, strip_x1 = sx0 + 0.18, sx1 - 0.18
            if strip_x1 > strip_x0 + 0.2:
                _add_box_bm(bm_y1, strip_x0, strip_x1, y_a - 0.064, y_a - 0.026, z_t + 0.001, z_t + 0.006, 0)
    # Ultima contrahuella de llegada al descanso
    z_top_last = nt1 * dz1
    _add_box_bm(bm_s1, P["x_t1_w"], -0.45, yl - 0.04, yl + 0.02, z_lb, z_lt, 0)
    _finalize_bm(bm_s1, f"{PREFIX}Tramo1", (m_esc, m_wh), root, col, tile_size=1.2)
    _finalize_bm(bm_y1, f"{PREFIX}Tramo1_Cinta", m_yel, root, col, tile_size=1.2)

    # Cierre bajo Norte de Tramo 1 (hasta suelo Y=yf)
    _box(root, col, f"{PREFIX}Cierre_T1_Norte", P["x_t1_w"], -0.34, yf - 0.14, yf + 0.02, 0.00, 0.28, m_wh)

    # ---- ESTRUCTURA MONOLITICA REAL BAJO TRAMO 1 (001_Espacio_Bajo_Escalera / 002_Detalle_Viga) ----
    # REGLA: Todo tope superior va con _sloped_prism <= z_sof1(y) - 0.005 para CERO penetracion en peldaños!
    if P["enable_under_t1_beams"]:
        # Pilar cuadrado esbelto (~0.24 x 0.24 m) enrasado con faldón/parapeto interno de Tramo 1 (alineado a Pilar_Centro)
        y_pil_n, y_pil_s = -0.78, -1.00
        _sloped_prism(
            root, col, f"{PREFIX}BajoT1_Pilar",
            -2.63, -2.39,
            y_pil_n, 0.005, z_sof1(y_pil_n) - 0.002,
            y_pil_s, 0.005, z_sof1(y_pil_s) - 0.002,
            m_wh,
        )
        # Viga Transversal #1 monolitica (esbelta, h=0.17 m, alineada a Torre_FlancoDer_Pilar_Centro Y[-0.96,-0.82])
        _sloped_prism(
            root, col, f"{PREFIX}BajoT1_Viga1",
            -2.39, -0.34,
            -0.80, max(0.56, z_sof1(-0.80) - 0.17), z_sof1(-0.80) - 0.002,
            -0.98, max(0.68, z_sof1(-0.98) - 0.17), z_sof1(-0.98) - 0.002,
            m_wh,
        )
        # Viga Transversal #2 monolitica (fascia esbelta h=0.16 m en el borde frontal sin tapar LatDerA_N1!)
        _sloped_prism(
            root, col, f"{PREFIX}BajoT1_Viga2",
            -2.63, -0.34,
            -1.62, max(1.24, z_sof1(-1.62) - 0.04), z_sof1(-1.62) - 0.004,
            -1.80, max(1.24, z_sof1(-1.80) - 0.16), z_sof1(-1.80) - 0.004,
            m_wh,
        )
        # Muro de cierre vertical bajo el inicio de Tramo 1 estrictamente bajo sofito (fondo del nicho bajo escalera)
        _sloped_prism(
            root, col, f"{PREFIX}BajoT1_MuroFondo",
            -2.63, -0.34,
            -0.02, 0.005, max(0.18, z_sof1(-0.02) - 0.006),
            -0.16, 0.005, max(0.24, z_sof1(-0.16) - 0.006),
            m_wh,
        )

    # ---- DESCANSO CURVO SEMICIRCULAR (Z = 2.06..2.25) ----
    r_desc = 2.742
    r_u_in = 0.45
    r_u_out = 0.59
    a_half = math.degrees(math.asin(0.95 / r_desc))
    a_left = 180.0 + a_half
    a_right = 360.0 - a_half
    pts_desc = []
    for i in range(29):
        a = math.radians(a_left + (a_right - a_left) * (i / 28.0))
        pts_desc.append((cx + r_desc * math.cos(a), cy + r_desc * math.sin(a)))
    for i in range(17):
        a = math.radians(360.0 - 180.0 * (i / 16.0))
        pts_desc.append((cx + r_u_in * math.cos(a), yl + r_u_in * math.sin(a)))
    _extruded_poly(root, col, f"{PREFIX}Descanso_Curvo", pts_desc, z_lb, z_lt, m_esc, m_wh, tile_size=1.4)

    # 3 Vigas radiales esbeltas bajo descanso alineadas al centro de Torre_Pilastra_02/03/04 (227°, 270°, 313°)
    if P["enable_radial_landing_beams"]:
        bm_rb = bmesh.new()
        for ang_deg in (227.0, 270.0, 313.0):
            a = math.radians(ang_deg)
            p_pil = Vector((cx + (r_desc + 0.02) * math.cos(a), cy + (r_desc + 0.02) * math.sin(a), z_lb - 0.085))
            # Punto de arranque en el borde del ojo en U hacia la pilastra
            dir_r = (p_pil - Vector((cx, yl, z_lb - 0.085))).normalized()
            p0 = Vector((cx, yl, z_lb - 0.085)) + dir_r * 0.48
            d = p_pil - p0
            ln = d.length
            mid = 0.5 * (p0 + p_pil)
            yaw = math.atan2(d.y, d.x)
            m = Matrix.Translation(mid) @ Euler((0.0, 0.0, yaw), "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((ln, 0.19, 0.17, 1.0))
            bmesh.ops.create_cube(bm_rb, size=1.0, matrix=m)
        _finalize_bm(bm_rb, f"{PREFIX}Descanso_VigasRadiales", m_wh, root, col)

    # ---- TRAMO 2 (Oeste, sube de Y=yl hacia Y=yf, Z=z_lt -> z_pa) ----
    bm_s2 = bmesh.new()
    bm_y2 = bmesh.new()
    for k in range(nt2):
        y_a = yl + k * dy2
        y_b = yl + (k + 1) * dy2
        z_t = z_lt + (k + 1) * dz2
        z_sa = z_sof2(y_a)
        z_sb = z_sof2(y_b)
        x_lo, _ = _tower_x_bounds(y_a, cx, cy)
        sx0, sx1 = max(-5.795, x_lo), P["x_t2_e"]
        v = [
            bm_s2.verts.new((sx0, y_a, z_sa)), bm_s2.verts.new((sx0, y_a, z_t)),
            bm_s2.verts.new((sx0, y_b, z_t)),  bm_s2.verts.new((sx0, y_b, z_sb)),
            bm_s2.verts.new((sx1, y_a, z_sa)), bm_s2.verts.new((sx1, y_a, z_t)),
            bm_s2.verts.new((sx1, y_b, z_t)),  bm_s2.verts.new((sx1, y_b, z_sb)),
        ]
        for fi, mi in (
            ((0, 1, 5, 4), 0), ((1, 2, 6, 5), 0),
            ((2, 3, 7, 6), 1), ((3, 0, 4, 7), 1),
            ((0, 3, 2, 1), 1), ((4, 5, 6, 7), 1),
        ):
            f = bm_s2.faces.new([v[i] for i in fi])
            f.material_index = mi
        if k <= 4:
            strip_x0, strip_x1 = sx0 + 0.18, sx1 - 0.18
            if strip_x1 > strip_x0 + 0.2:
                _add_box_bm(bm_y2, strip_x0, strip_x1, y_a + 0.026, y_a + 0.064, z_t + 0.001, z_t + 0.006, 0)
    _finalize_bm(bm_s2, f"{PREFIX}Tramo2", (m_esc, m_wh), root, col, tile_size=1.2)
    _finalize_bm(bm_y2, f"{PREFIX}Tramo2_Cinta", m_yel, root, col, tile_size=1.2)

    # ---- 3 VIGAS TRANSVERSALES DESCOLGADAS INTEGRALES BAJO TRAMO 2 (REEMPLAZAN LAS 3 REPISAS FALSAS) ----
    if P["enable_t2_transverse_beams"]:
        # REGLA: _sloped_prism con fondo horizontal y tope inclinado <= z_sof2(y) - 0.004 => CERO perforacion en peldaños!
        for idx_b, (by0, by1, drop) in enumerate((
            (yl + 0.00, yl + 0.34, 0.16),    # Viga #0 borde descanso
            (-1.66, -1.30, 0.25),            # Viga #1 baja-media
            (-0.56, -0.18, 0.27),            # Viga #2 alta-media
        )):
            xl_b, _ = _tower_x_bounds(by0, cx, cy)
            bx0 = max(-5.795, xl_b)
            bx1 = -3.54
            z_bot_b = z_sof2(by0) - drop
            _sloped_prism(
                root, col, f"{PREFIX}Tramo2_VigaTransv_{idx_b}",
                bx0, bx1,
                by0, z_bot_b, z_sof2(by0) - 0.004,
                by1, z_bot_b, z_sof2(by1) - 0.004,
                m_wh,
            )

    # ---- PARAPETO CURVO EN U + PARAPETOS INCLINADOS + FASCIA PA (SIN Z-FIGHTING CON TECHO HALL) ----
    bm_pu = bmesh.new()
    segs_u = 20
    u_in_b, u_out_b, u_in_t, u_out_t = [], [], [], []
    for i in range(segs_u + 1):
        a = math.radians(180.0 + 180.0 * (i / segs_u))
        ca, sa = math.cos(a), math.sin(a)
        u_in_b.append(bm_pu.verts.new((cx + r_u_in * ca, yl + r_u_in * sa, z_lb + 0.002)))
        u_out_b.append(bm_pu.verts.new((cx + r_u_out * ca, yl + r_u_out * sa, z_lb + 0.002)))
        u_in_t.append(bm_pu.verts.new((cx + r_u_in * ca, yl + r_u_in * sa, 3.12)))
        u_out_t.append(bm_pu.verts.new((cx + r_u_out * ca, yl + r_u_out * sa, 3.12)))
    for i in range(segs_u):
        bm_pu.faces.new((u_out_b[i], u_out_b[i + 1], u_out_t[i + 1], u_out_t[i]))
        bm_pu.faces.new((u_in_b[i + 1], u_in_b[i], u_in_t[i], u_in_t[i + 1]))
        bm_pu.faces.new((u_in_t[i], u_out_t[i], u_out_t[i + 1], u_in_t[i + 1]))
        bm_pu.faces.new((u_out_b[i], u_in_b[i], u_in_b[i + 1], u_out_b[i + 1]))
    bm_pu.faces.new((u_in_b[0], u_out_b[0], u_out_t[0], u_in_t[0]))
    bm_pu.faces.new((u_out_b[-1], u_in_b[-1], u_in_t[-1], u_out_t[-1]))
    _finalize_bm(bm_pu, f"{PREFIX}Parapeto_Curvo_U", m_wh, root, col, smooth=True)

    _sloped_prism(root, col, f"{PREFIX}Parapeto_Tramo1", -2.64, -2.50, yf, 0.00, 0.94, yl, z_lb, 3.12, m_wh)
    # Parapeto Tramo 2 sigue exactamente el sofito inclinado z_sof2(y) abajo para dejar sobresalir limpiamente las 3 vigas!
    _sloped_prism(root, col, f"{PREFIX}Parapeto_Tramo2", -3.68, -3.54, yl, z_lb, 3.12, yf, z_sof2(yf), 5.35, m_wh)
    _box(root, col, f"{PREFIX}Parapeto_Retorno_PA", -3.68, -0.34, yf - 0.02, yf + 0.13, 4.12, 5.35, m_wh)
    # Fascia vertical blanca sobre llegada (desde Z=4.19 hacia arriba para 0 franja azul ni Z-fighting)
    _box(root, col, f"{PREFIX}Fascia_Llegada_O", -5.80, -3.68, yf - 0.03, yf + 0.01, 4.195, 4.46, m_wh)
    # Sello blanco interior de cielo en atrio PA (elimina franja azul superior en CAM_G sin tocar exterior)
    _box(root, col, f"{PREFIX}PA_Atrio_Cielo_Sello", -5.84, -0.34, -0.20, 0.56, 8.055, 8.065, mats["ceil_white"], tile_size=2.0)

    # Pasamanos metalico negro continuo (platina + tubo redondo + postes cortos + poste vertical frontal Tramo 1)
    bm_hr = bmesh.new()

    def _add_hr_seg(p0: Vector, p1: Vector, plate_w: float = 0.16, post_step: float = 0.65) -> None:
        d = p1 - p0
        ln = d.length
        if ln < 1e-4:
            return
        mid = 0.5 * (p0 + p1)
        yaw = math.atan2(d.y, d.x)
        horiz = math.hypot(d.x, d.y)
        pitch = -math.atan2(d.z, horiz)
        m_pl = (
            Matrix.Translation(mid + Vector((0.0, 0.0, 0.012)))
            @ Euler((0.0, pitch, yaw), "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal((ln + 0.02, plate_w, 0.024, 1.0))
        )
        bmesh.ops.create_cube(bm_hr, size=1.0, matrix=m_pl)
        _add_cyl_bm(bm_hr, p0 + Vector((0.0, 0.0, 0.11)), p1 + Vector((0.0, 0.0, 0.11)), 0.022, segs=10)
        if post_step > 0.0:
            n_p = max(1, int(round(ln / post_step)))
            for ip in range(n_p + 1):
                bp = p0.lerp(p1, ip / n_p)
                _add_cyl_bm(bm_hr, bp + Vector((0.0, 0.0, 0.012)), bp + Vector((0.0, 0.0, 0.11)), 0.012, segs=8)

    _add_hr_seg(Vector((-2.57, yf, 0.94)), Vector((-2.57, yl, 3.12)), post_step=0.68)
    _add_cyl_bm(bm_hr, Vector((-2.57, yf, 0.005)), Vector((-2.57, yf, 1.05)), 0.022, segs=10)
    _add_hr_seg(Vector((-3.61, yl, 3.12)), Vector((-3.61, yf, 5.35)), post_step=0.68)
    _add_hr_seg(Vector((-3.61, yf + 0.065, 5.35)), Vector((-0.34, yf + 0.065, 5.35)), post_step=0.68)
    r_hr_u = 0.52
    for i in range(24):
        a0 = math.radians(180.0 + 180.0 * (i / 24.0))
        a1 = math.radians(180.0 + 180.0 * ((i + 1) / 24.0))
        p0 = Vector((cx + r_hr_u * math.cos(a0), yl + r_hr_u * math.sin(a0), 3.12))
        p1 = Vector((cx + r_hr_u * math.cos(a1), yl + r_hr_u * math.sin(a1), 3.12))
        _add_hr_seg(p0, p1, plate_w=0.15, post_step=0.0)
        bmesh.ops.create_uvsphere(bm_hr, u_segments=8, v_segments=6, radius=0.022, matrix=Matrix.Translation(p0 + Vector((0.0, 0.0, 0.11))))
        if i in (0, 6, 12, 18, 23):
            _add_cyl_bm(bm_hr, p0 + Vector((0.0, 0.0, 0.012)), p0 + Vector((0.0, 0.0, 0.11)), 0.012, segs=8)
    _finalize_bm(bm_hr, f"{PREFIX}Pasamanos", m_metal, root, col, smooth=True)

    # Zocalos grises inclinados junto a Tramo 1 y Tramo 2
    _sloped_prism(root, col, f"{PREFIX}Zocalo_Inc_E", -0.352, -0.338, yf, 0.00, 1.25, -0.16, 0.48, 1.72, m_zg)
    _box(root, col, f"{PREFIX}Zocalo_Pil_EC", -0.352, -0.338, -0.96, -0.82, 0.90, 2.24, m_zg)
    _box(root, col, f"{PREFIX}Zocalo_Pil_EF", -0.352, -0.338, -1.80, -1.62, 1.50, 2.82, m_zg)
    _sloped_prism(root, col, f"{PREFIX}Zocalo_Inc_O", -5.798, -5.775, yl, 2.25, 3.45, yf, 4.45, 6.12, m_zg)
    _sloped_prism(root, col, f"{PREFIX}Zocalo_Ret_O", -5.798, -5.775, yf, 4.45, 6.12, 2.25, 4.45, 5.65, m_zg)
    # Aviso blanco A4 en pilastra interior Oeste del descanso
    _uv_quad(
        root, col, f"{PREFIX}Descanso_Aviso_Pil",
        (Vector((-5.20, -3.52, 3.50)), Vector((-4.98, -3.72, 3.50)),
         Vector((-4.98, -3.72, 3.80)), Vector((-5.20, -3.52, 3.80))),
        mats["tex_limp"], no_shadow=True,
    )


# =============================================================================
# MURO OESTE TABLEROS ELECTRICOS + REGISTROS + CONDUITS (003 / 004)
# =============================================================================
def _build_tableros_wall(root: bpy.types.Object, col: bpy.types.Collection, mats: dict[str, bpy.types.Material], P: dict) -> None:
    yw_s = P["y_hall_west_s"]
    zc = P["z_hall_ceil"]
    # Muro base Oeste PB remetido en X[-5.92, -5.80] (sobre los 3 tableros Y[-1.80, 0.88] queda remetido!)
    _box(root, col, f"{PREFIX}MuroO_PB_Gris", -5.92, -5.80, -1.80, 0.88, 0.00, 2.24, mats["gris_tablero"])
    _box(root, col, f"{PREFIX}MuroO_PB_Blanco", -5.92, -5.80, -1.80, 0.88, 2.24, zc + 0.01, mats["wall_white"])

    # Tramo Norte saliente REAL (002_Escalera_Curva, 003_Tableros): enrasado a X=-5.65 de piso a techo (Y[0.88, yw_s])
    _box(root, col, f"{PREFIX}MuroO_Sal_Gris", -5.92, -5.65, 0.88, yw_s, 0.00, 2.24, mats["gris_tablero"])
    _box(root, col, f"{PREFIX}MuroO_Sal_Blanco", -5.92, -5.65, 0.88, yw_s, 2.24, zc + 0.01, mats["wall_white"])

    if not P["enable_tableros_v2"]:
        return

    # Cajon saliente gris claro de los 3 tableros (Y[-2.18, 0.88]) con junta vertical
    _box(root, col, f"{PREFIX}Tab_Cajon", -5.80, -5.65, -2.18, 0.88, 0.005, 2.24, mats["gris_tablero"])
    _box(root, col, f"{PREFIX}Tab_Junta_V", -5.652, -5.646, -1.56, -1.55, 0.005, 2.24, mats["zocalo_gris"])

    bm_bolts = bmesh.new()
    # 3 cajas escalonadas mas esbeltas/altas fieles a 003_Tableros y 004_Tableros
    for idx_tb, (ty0, ty1, tz0, tz1) in enumerate((
        (-1.38, -0.82, 0.36, 1.32),
        (-0.68, -0.14, 0.52, 1.62),
        ( 0.00,  0.56, 0.70, 1.98),
    ), start=1):
        _box(root, col, f"{PREFIX}Tab_Marco_{idx_tb}", -5.65, -5.605, ty0, ty1, tz0, tz1, mats["gris_panel"], bevel=0.005)
        _box(root, col, f"{PREFIX}Tab_Puerta_{idx_tb}", -5.61, -5.588, ty0 + 0.11, ty1 - 0.11, tz0 + 0.13, tz1 - 0.13, mats["navy_panel"], bevel=0.004)
        _box(root, col, f"{PREFIX}Tab_Manilla_{idx_tb}", -5.588, -5.570, ty1 - 0.145, ty1 - 0.122, 0.5 * (tz0 + tz1) - 0.022, 0.5 * (tz0 + tz1) + 0.022, mats["inox"])
        ym = 0.5 * (ty0 + ty1)
        zm = 0.5 * (tz0 + tz1) + 0.08
        _uv_quad(
            root, col, f"{PREFIX}Tab_Aviso_{idx_tb}",
            (Vector((-5.583, ym - 0.105, zm - 0.105)), Vector((-5.583, ym + 0.105, zm - 0.105)),
             Vector((-5.583, ym + 0.105, zm + 0.105)), Vector((-5.583, ym - 0.105, zm + 0.105))),
            mats["tex_volt"], no_shadow=True,
        )
        for by_b in (ty0 + 0.028, ty1 - 0.028):
            for bz_b in (tz0 + 0.036, tz1 - 0.036):
                _add_cyl_bm(bm_bolts, Vector((-5.606, by_b, bz_b)), Vector((-5.596, by_b, bz_b)), 0.007, segs=6)

    # Elementos del tramo saliente (X=-5.65, Y[0.88, yw_s]): puerta registro gris + escotilla + 2 paneles con junta oscura perimetral + aviso A4
    def _flush_panel_with_seam(nm: str, py0: float, py1: float, pz0: float, pz1: float, bm_seam: bmesh.types.BMesh, seam_w: float = 0.004) -> None:
        _box(root, col, nm, -5.652, -5.640, py0, py1, pz0, pz1, mats["gris_panel"], bevel=0.002)
        # Marco fino de junta oscura rehundida (4 bordes de 3-4 mm)
        _add_box_bm(bm_seam, -5.651, -5.639, py0 - seam_w, py1 + seam_w, pz0 - seam_w, pz0, 0)
        _add_box_bm(bm_seam, -5.651, -5.639, py0 - seam_w, py1 + seam_w, pz1, pz1 + seam_w, 0)
        _add_box_bm(bm_seam, -5.651, -5.639, py0 - seam_w, py0, pz0, pz1, 0)
        _add_box_bm(bm_seam, -5.651, -5.639, py1, py1 + seam_w, pz0, pz1, 0)

    bm_seams = bmesh.new()
    _flush_panel_with_seam(f"{PREFIX}Reg_Puerta_Gris", 1.08, 1.66, 0.48, 1.66, bm_seams)
    _flush_panel_with_seam(f"{PREFIX}Reg_Escotilla_Baja", 1.18, 1.56, 0.06, 0.34, bm_seams)
    _flush_panel_with_seam(f"{PREFIX}Panel_Acc_Inf", 1.88, 2.24, 0.12, 0.92, bm_seams)
    _flush_panel_with_seam(f"{PREFIX}Panel_Acc_Sup", 1.88, 2.24, 1.00, 1.92, bm_seams)
    _finalize_bm(bm_seams, f"{PREFIX}Reg_Juntas_Oscuras", mats["dark_gap"], root, col)

    for by_p in (1.92, 2.20):
        for bz_p in (0.18, 0.86, 1.06, 1.86):
            _add_cyl_bm(bm_bolts, Vector((-5.641, by_p, bz_p)), Vector((-5.633, by_p, bz_p)), 0.006, segs=6)
    _finalize_bm(bm_bolts, f"{PREFIX}Tab_Tornillos_Inox", mats["inox"], root, col, smooth=True)

    _uv_quad(
        root, col, f"{PREFIX}Tab_Aviso_A4",
        (Vector((-5.635, 2.08, 1.68)), Vector((-5.635, 2.29, 1.68)),
         Vector((-5.635, 2.29, 1.98)), Vector((-5.635, 2.08, 1.98))),
        mats["tex_limp"], no_shadow=True,
    )
    # 2 conduits blancos verticales en rincon remetido (X=-5.76) + cajita negra + hueco registro cuadrado oscuro alto en cara saliente (X=-5.65)
    bm_tc = bmesh.new()
    for py_c in (0.64, 0.76):
        _add_cyl_bm(bm_tc, Vector((-5.76, py_c, 2.24)), Vector((-5.76, py_c, zc)), 0.024, segs=8)
    _finalize_bm(bm_tc, f"{PREFIX}Tab_Conduits_V", mats["pipe_white"], root, col, smooth=True)
    _box(root, col, f"{PREFIX}Tab_Cajita_Negra", -5.80, -5.73, 0.42, 0.52, 2.48, 2.58, mats["metal_dark"])
    _box(root, col, f"{PREFIX}MuroO_Registro_Alto", -5.655, -5.638, 1.44, 1.54, 3.38, 3.50, mats["dark_gap"])


# =============================================================================
# ILUMINACION NATURAL / REBOTES CIAN SUAVES (SIN MANCHON EN DINTEL)
# =============================================================================
def _build_lighting(root: bpy.types.Object, col: bpy.types.Collection, P: dict) -> None:
    # Rebote exterior suave desde el portal Este (lejos del dintel para evitar manchon artificial; Vano 0 luminoso vs Hall Azul profundo)
    _area_light(root, col, f"{PREFIX}Luz_Portal_Bounce", (0.85, 2.58, 1.55), energy=110.0, sx=2.6, sy=2.0, color=(0.93, 0.97, 1.0), rot_deg=(0.0, -90.0, 0.0))
    _area_light(root, col, f"{PREFIX}Luz_Pasaje_Fill", (2.10, 2.40, 2.85), energy=48.0, sx=2.0, sy=2.4, color=(0.96, 0.98, 1.0))
    # Rebotes cian fisicos desde los ventanales azules curvos de la torre hacia tableros, descanso y alcoba bajo Tramo 1
    _area_light(root, col, f"{PREFIX}Luz_Tableros_Cyan", (-3.15, -0.35, 1.95), energy=175.0, sx=2.2, sy=1.6, color=(0.32, 0.78, 1.0), rot_deg=(0.0, -78.0, 0.0))
    _area_light(root, col, f"{PREFIX}Luz_BajoDesc_Cyan", (-3.10, -2.20, 1.80), energy=115.0, sx=2.4, sy=1.5, color=(0.32, 0.78, 1.0))
    _area_light(root, col, f"{PREFIX}Luz_AlcobaT1_Cyan", (-1.15, -1.25, 0.95), energy=95.0, sx=1.2, sy=0.9, color=(0.30, 0.76, 1.0), rot_deg=(0.0, 72.0, 0.0))


# =============================================================================
# RUNNER PRINCIPAL
# =============================================================================
def rebuild(overrides: dict | None = None) -> dict:
    P = dict(PARAMS)
    if overrides:
        P.update(overrides)

    root = bpy.data.objects.get(ROOT_NAME)
    if root is None:
        raise RuntimeError(f"Missing {ROOT_NAME}")
    inv_root = root.matrix_world.inverted()
    col_int = _get_or_make_col(COL_INT_NAME)
    col_ext = _get_or_make_col(COL_EXT_IUAC)

    snap_before = _snapshot_exterior(inv_root)
    removed = _remove_prefix_objs(PREFIX)

    hidden = 0
    for nm in HIDE_OBSOLETE:
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            ob.hide_viewport = True
            ob.hide_render = True
            hidden += 1

    cut_done = _cut_losa_cubierta_north_void(root, col_ext, P["y_north_outer"])
    mats = _ensure_materials()

    _build_hall_pb(root, col_int, mats, P)
    _build_tableros_wall(root, col_int, mats, P)
    _build_stairs_and_understructure(root, col_int, mats, P)
    _build_lighting(root, col_int, P)

    # Mantener idempotencia del cierre exterior ligero (0 luces, sin duplicar mallas)
    col_respaldo = bpy.data.collections.get("07_Respaldo_Interior_Temporal")
    linked_respaldo = 0
    if col_respaldo is not None:
        existing_resp = {o.name for o in col_respaldo.objects}
        for ob in bpy.data.objects:
            if ob.name.startswith(PREFIX) and ob.type == "MESH" and not ob.hide_render:
                if ob.name not in existing_resp:
                    col_respaldo.objects.link(ob)
                    existing_resp.add(ob.name)
                    linked_respaldo += 1

    bpy.context.view_layer.update()
    snap_after = _snapshot_exterior(inv_root)
    max_ext_delta = 0.0
    worst_ext = None
    for nm, b0 in snap_before.items():
        b1 = snap_after.get(nm)
        if b1 is None:
            continue
        d = max(abs(a - b) for a, b in zip(b0, b1))
        if d > max_ext_delta:
            max_ext_delta = d
            worst_ext = nm

    # Verificacion de texturas sin empaquetar (todas las imagenes FILE de la escena)
    unpacked = [im.name for im in bpy.data.images if im.name.startswith(("aviso_", "senal_", "terrazzo_")) and im.packed_file is None and im.source == "FILE"]
    unpacked_all = [im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None]

    # Raycasts internos clave
    mw_root = root.matrix_world
    deps = bpy.context.evaluated_depsgraph_get()

    def _ray(p0, p1):
        w0 = mw_root @ Vector(p0)
        w1 = mw_root @ Vector(p1)
        d = w1 - w0
        hit, loc, _, _, ob, _ = bpy.context.scene.ray_cast(deps, w0, d.normalized(), distance=d.length)
        if not hit:
            return None
        lb = inv_root @ loc
        return (ob.name, round(lb.x, 3), round(lb.y, 3), round(lb.z, 3))

    rays = {
        "Hall_Centro_Up": _ray((-2.8, 2.5, 0.2), (-2.8, 2.5, 4.8)),
        "Hall_NorteExt_Up": _ray((-2.8, 4.45, 0.2), (-2.8, 4.45, 4.8)),
        "Hall_NorteExt_North": _ray((-2.8, 1.0, 1.6), (-2.8, 5.2, 1.6)),
        "Portal_Center_East": _ray((-2.0, 2.5, 1.5), (3.6, 2.5, 1.5)),
        "BajoT1_Up": _ray((-1.5, -1.4, 0.2), (-1.5, -1.4, 2.5)),
        "BajoT2_Up": _ray((-4.7, -1.0, 0.2), (-4.7, -1.0, 4.5)),
        "CAM_G_Top_Sliver": _ray((-4.72, -2.90, 3.65), (-4.72, 2.50, 8.10)),
    }

    report = {
        "iter_tag": P["iter_tag"],
        "removed_prev": removed,
        "hidden_obsolete": hidden,
        "linked_respaldo_exterior": linked_respaldo,
        "losa_cut_performed": cut_done,
        "exterior_objects_checked": len(snap_before),
        "max_exterior_delta_m": round(max_ext_delta, 6),
        "worst_exterior_obj": worst_ext,
        "unpacked_key_images": unpacked,
        "unpacked_all_file_images": unpacked_all,
        "raycasts": rays,
    }
    print(f"[HALL_ESC_REBUILD] {json.dumps(report, ensure_ascii=False)}", flush=True)
    return report


def _save_atomic(path: Path) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp), compress=True)
    os.replace(str(tmp), str(path))
    print(f"[SAVED_ATOMIC] {path} ({path.stat().st_size} bytes)", flush=True)


def _parse_cli() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    p = argparse.ArgumentParser()
    p.add_argument("--params-json", default="")
    p.add_argument("--save-blend", default="")
    p.add_argument("--report-json", default="")
    p.add_argument("--render-out", default="")
    p.add_argument("--render-mode", choices=("fast", "hq"), default="fast")
    p.add_argument("--render-views", default="")
    p.add_argument("--check-magenta", action="store_true")
    return p.parse_args(argv)


if __name__ == "__main__":
    args = _parse_cli()
    ov = json.loads(args.params_json) if args.params_json else None
    rep = rebuild(ov)
    if args.report_json:
        Path(args.report_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report_json).write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.save_blend:
        _save_atomic(Path(args.save_blend))
    if args.render_out:
        harness_dir = r"C:\Users\javie\.gemini\antigravity\brain\3a5a5fe9-d9da-45f5-8e25-6a0386ee2e43\scratch\pb_stairs_ab"
        if harness_dir not in sys.path:
            sys.path.insert(0, harness_dir)
        import render_ab_suite  # type: ignore
        vf = {v.strip() for v in args.render_views.split(",") if v.strip()} if args.render_views else None
        render_ab_suite.render_suite(args.render_out, mode=args.render_mode, view_filter=vf, check_magenta=args.check_magenta)
