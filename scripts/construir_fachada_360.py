"""
scripts/construir_fachada_360.py

Construye la escena 3D fotorrealista independiente `escenas/escena_fachada_360.blend`
correspondiente al 100% de la envolvente 360° de los 4 niveles del Terminal de
Aviación General (IUAC Núcleo Oriente · SVBC / BLA), alineada exactamente 1:1
al sistema de coordenadas unificado de `escenas/escena_ala_este_planta_baja.blend` (Ala Este — Planta Baja, origen
X=0, Y=0 en la unión entre la Torre Semicilíndrica de Vidrio y el Ala Derecha IUAC)
y basada en `03_Recursos y Scripts/Recursos/Investigacion_Fachada/especificacion_fachada_completa_iuac.json`.

Colecciones modulares creadas:
  01_Ext_Ala_Derecha_IUAC
  02_Ext_Torre_Vidrio_y_TWR
  03_Ext_Cuerpo_Central_BAER
  04_Ext_Ala_Izquierda_Guardia
  05_Ext_Fachada_Airside
  06_Ext_Vialidad_y_Entorno
  07_Respaldo_Interior_Temporal
  08_Iluminacion_y_Camaras_360

Uso:
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" --factory-startup -b --python-exit-code 1 --python "scripts/construir_fachada_360.py"
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Sequence

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from interior_fachada_360 import build_interior_fachada_360, build_interior_materials

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ALA_ESTE_PB_BLEND = PROJECT_ROOT / "escenas" / "escena_ala_este_planta_baja.blend"
SVBC_BLEND = PROJECT_ROOT / "escenas" / "escena_aeropuerto_svbc.blend"
SVBC_TEX_DIR = PROJECT_ROOT / "assets" / "aeropuerto_svbc_fsx" / "converted" / "textures"
LOGO_IUAC_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "logos" / "logo_iuac_3d.blend"
SPEC_JSON = (
    PROJECT_ROOT
    / "03_Recursos y Scripts"
    / "Recursos"
    / "Investigacion_Fachada"
    / "especificacion_fachada_completa_iuac.json"
)
VISTA_ASSETS = PROJECT_ROOT / "01_Entregables y Finales" / "Vista_3D_RAO" / "assets"
TEX_FACHADA = PROJECT_ROOT / "escenas" / "assets" / "textures" / "fachada"
PBR_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "pbr_fachada"
MAT_DEP_DIR = PROJECT_ROOT / "escenas" / "assets" / "materials" / "area_deportiva"
MAT_CAF_DIR = PROJECT_ROOT / "escenas" / "assets" / "materials" / "cafeteria"
MAT_PA_DIR = PROJECT_ROOT / "escenas" / "assets" / "materials" / "planta_alta"
MAT_LOGOS_DIR = PROJECT_ROOT / "escenas" / "assets" / "materials" / "logos"
MOD_DEP_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "area_deportiva"
MOD_REC_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "recepcion_principal"
MOD_FACH_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "fachada_360"
MOD_PA_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "planta_alta"
SVBC_MODELS_DIR = PROJECT_ROOT / "assets" / "aeropuerto_svbc_fsx" / "converted" / "models"
MOD_BENCH_PATH = (
    PROJECT_ROOT
    / "escenas"
    / "assets"
    / "models"
    / "waiting-bench-ch_6a8e2480-7c01-48aa-aa0e-e63581c86c54"
    / "waiting-bench-chair_2K_3855db85-f6c4-4c13-9774-a978005a599a.blend"
)
HDRI_PATH = PROJECT_ROOT / "escenas" / "assets" / "hdri" / "kloofendal_48d_partly_cloudy_puresky_2k.exr"
ORTHO_Z20_PATH = TEX_FACHADA / "ortofoto_google_estacionamiento_z20_4k.png"
ORTHO_Z18_PATH = TEX_FACHADA / "ortofoto_google_svbc_contexto_z18_4k.png"

OUT_BLEND = PROJECT_ROOT / "escenas" / "escena_fachada_360.blend"

# Niveles verticales arquitectónicos exactos (Z en metros, Z=0.00 = acera exterior)
Z_ROAD = -0.14
Z_APRON = -0.10
Z_ACERA = 0.00
Z_SILL_PB = 0.45
Z_DOOR_PB = 2.18
Z_GUARDIA_TRANSOM = 2.06
Z_GUARDIA_LINTEL = 2.68
Z_GUARDIA_ENT_SUP = 4.02
Z_GUARDIA_PRETIL = 5.35
Z_CENTRAL_ALERO_BOT = 2.85
Z_CENTRAL_ALERO_TOP = 3.48
Z_LOGGIA_SOFFIT = 2.85
Z_ROOF_PB_SALIENTE = 3.45
Z_BAER_PLAFON = 3.60
Z_GUARDIA_2P_SOFFIT = 3.55
Z_ENTRECALLE = 3.65
Z_PATIO_AC = 3.75
Z_PRETIL_BANO_N = 3.85
Z_ROOF_PB_LOW = 3.90
Z_ROOF_PB_CANAL = 4.20
Z_ROOF_PB = 4.45
Z_PRETIL_PB = 4.45
Z_IUAC_PRETIL = 5.15
Z_BAER_TOP = 5.00
Z_BARANDAL_PB = 5.40
Z_PA_WIN_BOT = 5.45
Z_GUARDIA_2P_TOP = 6.85
Z_PA_WIN_TOP = 6.85
Z_PA_DESCANSO1_TOP = 7.60
Z_PRETIL_PA_LAT = 7.95
Z_P2_TERRAZA = 8.00
Z_PA_CURVO_OESTE = 7.65
Z_PA_CHARLIE_TOP = 8.40
Z_PA_BLOQUE_OESTE = 8.25
Z_PA_NAVE_LOSA = 8.70
Z_ROTONDA_AIR_TOP = 8.85
Z_PRETIL_PA_CEN = 9.05
Z_TORRE_TOP = 9.20
Z_PA_NAVE_NERVADA = 9.25
Z_TORRE_RAIL = 10.15
Z_P3_TERRAZA = 11.80
Z_P3_PASARELA = 13.10
Z_TWR_BASE_TOP = 14.15
Z_TWR_GLASS_TOP = 16.00
Z_TWR_CORNISA = 16.55
Z_TWR_ANTENAS = 21.00


# =============================================================================
# UTILIDADES DE COLECCIONES, UVs Y GEOMETRÍA BMESH
# =============================================================================
def get_bsdf(mat: bpy.types.Material) -> bpy.types.Node | None:
    if not mat.use_nodes or mat.node_tree is None:
        return None
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def make_col(name: str, link_to_scene: bool = True) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    if link_to_scene and col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)
    if not link_to_scene and col.name in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.unlink(col)
    return col


def apply_box_metric_uv(me: bpy.types.Mesh, tile_size: float = 1.20) -> None:
    uv_layer = me.uv_layers.active or me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if az >= ax and az >= ay:
                uv = (co.x / tile_size, co.y / tile_size)
            elif ax >= ay:
                uv = (co.y / tile_size, co.z / tile_size)
            else:
                uv = (co.x / tile_size, co.z / tile_size)
            uv_layer.data[li].uv = uv
    me.update()


def finalize_bm(
    bm: bmesh.types.BMesh,
    name: str,
    mats: bpy.types.Material | Sequence[bpy.types.Material],
    col: bpy.types.Collection,
    smooth: bool = False,
    tile_size: float = 1.20,
    auto_uv: bool = True,
    enforce_up_z: bool = False,
) -> bpy.types.Object:
    if enforce_up_z:
        bm.normal_update()
        for f in bm.faces:
            if f.normal.z < 0.0:
                f.normal_flip()
        bm.normal_update()
    else:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(34.0)
    if auto_uv:
        apply_box_metric_uv(me, tile_size=tile_size)
    if isinstance(mats, bpy.types.Material):
        me.materials.append(mats)
    else:
        for m in mats:
            me.materials.append(m)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def create_box(
    col: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat_default: bpy.types.Material,
    face_mats: dict[str, bpy.types.Material] | None = None,
    tile_size: float = 1.20,
    bevel: float = 0.0,
) -> bpy.types.Object:
    assert x1 > x0 + 1e-5 and y1 > y0 + 1e-5 and z1 > z0 + 1e-5, (
        f"Dimensiones inválidas en {name}: x=({x0},{x1}) y=({y0},{y1}) z=({z0},{z1})"
    )
    bm = bmesh.new()
    m = (
        Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)))
        @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1.0))
    )
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    if bevel > 1e-5:
        bmesh.ops.bevel(
            bm, geom=list(bm.edges), offset=bevel, segments=1, affect="EDGES", clamp_overlap=True
        )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()

    mat_list: list[bpy.types.Material] = [mat_default]

    def slot_of(mat: bpy.types.Material) -> int:
        for i, ex in enumerate(mat_list):
            if ex == mat:
                return i
        mat_list.append(mat)
        return len(mat_list) - 1

    if face_mats:
        for poly in me.polygons:
            n = poly.normal
            key = None
            if n.x < -0.7:
                key = "-X"
            elif n.x > 0.7:
                key = "+X"
            elif n.y < -0.7:
                key = "-Y"
            elif n.y > 0.7:
                key = "+Y"
            elif n.z < -0.7:
                key = "-Z"
            elif n.z > 0.7:
                key = "+Z"
            poly.material_index = slot_of(face_mats[key]) if (key and key in face_mats) else 0

    for mat in mat_list:
        me.materials.append(mat)
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(32.0)
    apply_box_metric_uv(me, tile_size=tile_size)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def create_hollow_parts_bm(
    col: bpy.types.Collection,
    name: str,
    boxes: Sequence[tuple[float, float, float, float, float, float]],
    mat_default: bpy.types.Material,
    face_mats: dict[str, bpy.types.Material] | None = None,
    tile_size: float = 1.20,
) -> bpy.types.Object:
    """Construye un volumen hueco/segmentado como un solo objeto preservando nombre y bbox exterior."""
    bm = bmesh.new()
    for (x0, x1, y0, y1, z0, z1) in boxes:
        assert x1 > x0 + 1e-5 and y1 > y0 + 1e-5 and z1 > z0 + 1e-5, (
            f"Caja hueca inválida en {name}: x=({x0},{x1}) y=({y0},{y1}) z=({z0},{z1})"
        )
        m = (
            Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)))
            @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1.0))
        )
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()

    mat_list: list[bpy.types.Material] = [mat_default]

    def slot_of(mat: bpy.types.Material) -> int:
        for i, ex in enumerate(mat_list):
            if ex == mat:
                return i
        mat_list.append(mat)
        return len(mat_list) - 1

    if face_mats:
        for poly in me.polygons:
            n = poly.normal
            key = (
                "-X" if n.x < -0.7 else
                "+X" if n.x > 0.7 else
                "-Y" if n.y < -0.7 else
                "+Y" if n.y > 0.7 else
                "-Z" if n.z < -0.7 else
                "+Z" if n.z > 0.7 else None
            )
            poly.material_index = slot_of(face_mats[key]) if (key and key in face_mats) else 0

    for mat in mat_list:
        me.materials.append(mat)
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(32.0)
    apply_box_metric_uv(me, tile_size=tile_size)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def add_cyl_bm(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    r0: float,
    r1: float | None = None,
    segs: int = 16,
) -> None:
    if r1 is None:
        r1 = r0
    diff = p1 - p0
    length = diff.length
    if length < 1e-5:
        return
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
        depth=length,
        matrix=mat,
    )


def create_cylinder(
    col: bpy.types.Collection,
    name: str,
    cx: float,
    cy: float,
    z0: float,
    z1: float,
    radius: float,
    mat: bpy.types.Material,
    segs: int = 32,
    tile_size: float = 1.0,
) -> bpy.types.Object:
    bm = bmesh.new()
    add_cyl_bm(bm, Vector((cx, cy, z0)), Vector((cx, cy, z1)), radius, radius, segs=segs)
    return finalize_bm(bm, name, mat, col, smooth=True, tile_size=tile_size)


def create_extruded_poly(
    col: bpy.types.Collection,
    name: str,
    pts_xy: Sequence[tuple[float, float]],
    z0: float,
    z1: float,
    mat_top: bpy.types.Material,
    mat_side: bpy.types.Material,
    tile_size: float = 1.25,
) -> bpy.types.Object:
    bm = bmesh.new()
    bot = [bm.verts.new((x, y, z0)) for (x, y) in pts_xy]
    top = [bm.verts.new((x, y, z1)) for (x, y) in pts_xy]
    n = len(pts_xy)
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_top)
    me.materials.append(mat_side)
    for poly in me.polygons:
        poly.material_index = 0 if poly.normal.z > 0.7 else 1
    apply_box_metric_uv(me, tile_size=tile_size)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def add_railing_segment_bm(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    h: float = 0.95,
    post_step: float = 1.80,
    r_rail: float = 0.022,
    r_post: float = 0.025,
) -> None:
    """Agrega un tramo de barandal de 3 rieles horizontales + postes verticales al BMesh."""
    length = (p1 - p0).length
    if length < 0.05:
        return
    for frac in (0.33, 0.66, 1.0):
        dz = Vector((0.0, 0.0, h * frac))
        add_cyl_bm(bm, p0 + dz, p1 + dz, r_rail, segs=10)
    n_posts = max(2, int(round(length / post_step)) + 1)
    for i in range(n_posts):
        t = i / (n_posts - 1)
        bp = p0.lerp(p1, t)
        add_cyl_bm(bm, bp, bp + Vector((0.0, 0.0, h)), r_post, segs=10)


def add_railing_polyline_bm(
    bm: bmesh.types.BMesh,
    pts_xy: Sequence[tuple[float, float]],
    z_base: float,
    h: float = 0.95,
    post_step: float = 1.80,
    closed: bool = False,
    r_rail: float = 0.022,
    r_post: float = 0.025,
) -> None:
    n = len(pts_xy)
    count = n if closed else n - 1
    for i in range(count):
        x0, y0 = pts_xy[i]
        x1, y1 = pts_xy[(i + 1) % n]
        add_railing_segment_bm(
            bm, Vector((x0, y0, z_base)), Vector((x1, y1, z_base)),
            h=h, post_step=post_step, r_rail=r_rail, r_post=r_post
        )


def add_slender_parapet_railing_bm(
    bm: bmesh.types.BMesh,
    pts_xy: Sequence[tuple[float, float]],
    z_base: float,
    h: float = 0.90,
    post_step: float = 1.60,
    r_top: float = 0.014,
    r_inner: float = 0.0065,
    r_post: float = 0.014,
) -> None:
    """Barandal metálico esbelto de azotea con 4 rieles horizontales finos + postes delgados (11.46.31 PM)."""
    for i in range(len(pts_xy) - 1):
        p0 = Vector((pts_xy[i][0], pts_xy[i][1], z_base))
        p1 = Vector((pts_xy[i + 1][0], pts_xy[i + 1][1], z_base))
        length = (p1 - p0).length
        if length < 0.05:
            continue
        for frac, rad in ((0.25, r_inner), (0.50, r_inner), (0.75, r_inner), (1.00, r_top)):
            dz = Vector((0.0, 0.0, h * frac))
            add_cyl_bm(bm, p0 + dz, p1 + dz, rad, segs=8)
        n_posts = max(2, int(round(length / post_step)) + 1)
        for k in range(n_posts):
            bp = p0.lerp(p1, k / (n_posts - 1))
            add_cyl_bm(bm, bp, bp + Vector((0.0, 0.0, h)), r_post, segs=8)


def create_uv_quad(
    col: bpy.types.Collection,
    name: str,
    corners: tuple[Vector, Vector, Vector, Vector],
    mat: bpy.types.Material,
    uv_rect: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
) -> bpy.types.Object:
    """
    Crea un plano cuadrangular exacto con mapeo UV 1:1.
    corners ordenados CCW vistos desde el frente: (bottom-left, bottom-right, top-right, top-left).
    """
    u0, v0, u1, v1 = uv_rect
    bm = bmesh.new()
    vs = [bm.verts.new(c) for c in corners]
    f = bm.faces.new(vs)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    uvs = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    for loop, uv in zip(f.loops, uvs):
        loop[uv_layer].uv = uv
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def create_framed_window_y(
    col: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    y_center: float,
    z0: float,
    z1: float,
    mullions_x: int,
    mat_frame: bpy.types.Material,
    mat_glass: bpy.types.Material,
    frame_t: float = 0.055,
    frame_d: float = 0.09,
    transom_z: float | None = None,
) -> None:
    """Construye un ventanal acristalado en plano XZ (normal +/-Y) con marco y parteluces."""
    bm_f = bmesh.new()

    def add_bar(ax0, ax1, ay0, ay1, az0, az1):
        m = (
            Matrix.Translation((0.5 * (ax0 + ax1), 0.5 * (ay0 + ay1), 0.5 * (az0 + az1)))
            @ Matrix.Diagonal((ax1 - ax0, ay1 - ay0, az1 - az0, 1.0))
        )
        bmesh.ops.create_cube(bm_f, size=1.0, matrix=m)

    y0 = y_center - frame_d * 0.5
    y1 = y_center + frame_d * 0.5
    # Marco exterior
    add_bar(x0, x1, y0, y1, z0, z0 + frame_t)
    add_bar(x0, x1, y0, y1, z1 - frame_t, z1)
    add_bar(x0, x0 + frame_t, y0, y1, z0 + frame_t, z1 - frame_t)
    add_bar(x1 - frame_t, x1, y0, y1, z0 + frame_t, z1 - frame_t)
    # Parteluces verticales internos
    for k in range(1, mullions_x):
        mx = x0 + (x1 - x0) * (k / mullions_x)
        add_bar(mx - frame_t * 0.45, mx + frame_t * 0.45, y0, y1, z0 + frame_t, z1 - frame_t)
    # Travesaño horizontal opcional
    if transom_z is not None and z0 + 0.15 < transom_z < z1 - 0.15:
        add_bar(
            x0 + frame_t,
            x1 - frame_t,
            y0,
            y1,
            transom_z - frame_t * 0.45,
            transom_z + frame_t * 0.45,
        )
    finalize_bm(bm_f, f"{name}_Marco", mat_frame, col, tile_size=0.5)

    # Hoja de vidrio centrada (0.014 m espesor)
    create_box(
        col,
        f"{name}_Vidrio",
        x0 + frame_t * 0.8,
        x1 - frame_t * 0.8,
        y_center - 0.007,
        y_center + 0.007,
        z0 + frame_t * 0.8,
        z1 - frame_t * 0.8,
        mat_glass,
        tile_size=1.0,
    )


def create_framed_window_x(
    col: bpy.types.Collection,
    name: str,
    x_center: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mullions_y: int,
    mat_frame: bpy.types.Material,
    mat_glass: bpy.types.Material,
    frame_t: float = 0.055,
    frame_d: float = 0.09,
    mat_glass_in: bpy.types.Material | None = None,
    in_face: str = "-X",
) -> None:
    """Construye un ventanal acristalado en plano YZ (normal +/-X)."""
    bm_f = bmesh.new()

    def add_bar(ax0, ax1, ay0, ay1, az0, az1):
        m = (
            Matrix.Translation((0.5 * (ax0 + ax1), 0.5 * (ay0 + ay1), 0.5 * (az0 + az1)))
            @ Matrix.Diagonal((ax1 - ax0, ay1 - ay0, az1 - az0, 1.0))
        )
        bmesh.ops.create_cube(bm_f, size=1.0, matrix=m)

    x0 = x_center - frame_d * 0.5
    x1 = x_center + frame_d * 0.5
    add_bar(x0, x1, y0, y1, z0, z0 + frame_t)
    add_bar(x0, x1, y0, y1, z1 - frame_t, z1)
    add_bar(x0, x1, y0, y0 + frame_t, z0 + frame_t, z1 - frame_t)
    add_bar(x0, x1, y1 - frame_t, y1, z0 + frame_t, z1 - frame_t)
    for k in range(1, mullions_y):
        my = y0 + (y1 - y0) * (k / mullions_y)
        add_bar(x0, x1, my - frame_t * 0.45, my + frame_t * 0.45, z0 + frame_t, z1 - frame_t)
    finalize_bm(bm_f, f"{name}_Marco", mat_frame, col, tile_size=0.5)

    create_box(
        col,
        f"{name}_Vidrio",
        x_center - 0.007,
        x_center + 0.007,
        y0 + frame_t * 0.8,
        y1 - frame_t * 0.8,
        z0 + frame_t * 0.8,
        z1 - frame_t * 0.8,
        mat_glass,
        face_mats={in_face: mat_glass_in} if mat_glass_in is not None else None,
        tile_size=1.0,
    )


def create_airside_boarding_module(
    col: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    y_center: float,
    z0: float,
    z1: float,
    mullions_x: int,
    mat_frame: bpy.types.Material,
    mat_glass: bpy.types.Material,
    mat_handle: bpy.types.Material,
    transom_z: float = 2.55,
    has_double_door: bool = True,
) -> None:
    """
    Módulo real de embarque Airside con carpintería de aluminio blanco/claro y fila superior
    de montantes cuadrados (fiel a TERMINAL2.png, TERMINAL2_1.png, TERMINAL2_0.png y VENT_1.png).
    """
    create_framed_window_y(
        col,
        name,
        x0,
        x1,
        y_center,
        z0,
        z1,
        mullions_x,
        mat_frame,
        mat_glass,
        frame_t=0.075,
        frame_d=0.11,
        transom_z=transom_z,
    )
    if has_double_door and (x1 - x0) >= 3.0:
        cx = 0.5 * (x0 + x1)
        door_w = min(2.05, (x1 - x0) / max(2, mullions_x) * 2.0)
        dx0, dx1 = cx - door_w * 0.5, cx + door_w * 0.5
        # Bastidores reforzados y zócalo de puerta doble de embarque
        create_box(col, f"{name}_Puerta_Zocalo", dx0, dx1, y_center - 0.06, y_center + 0.06, z0 + 0.02, z0 + 0.16, mat_frame)
        create_box(col, f"{name}_Puerta_Cabezal", dx0, dx1, y_center - 0.06, y_center + 0.06, transom_z - 0.10, transom_z, mat_frame)
        bm_hd = bmesh.new()
        for sx in (cx - 0.09, cx + 0.09):
            add_cyl_bm(bm_hd, Vector((sx, y_center + 0.095, z0 + 0.90)), Vector((sx, y_center + 0.095, z0 + 1.38)), 0.016, segs=10)
        finalize_bm(bm_hd, f"{name}_Manillones", mat_handle, col, smooth=True)


def create_louver_band_y(
    col: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    y_center: float,
    z0: float,
    z1: float,
    mat_frame: bpy.types.Material,
    mat_slat: bpy.types.Material,
    n_slats: int = 10,
) -> None:
    """Banda horizontal de celosía metálica de ventilación con lamas 3D inclinadas (Airside Norte)."""
    bm = bmesh.new()
    ft = 0.055
    fd = 0.12

    def add_b(ax0, ax1, ay0, ay1, az0, az1):
        m = (
            Matrix.Translation((0.5 * (ax0 + ax1), 0.5 * (ay0 + ay1), 0.5 * (az0 + az1)))
            @ Matrix.Diagonal((ax1 - ax0, ay1 - ay0, az1 - az0, 1.0))
        )
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)

    add_b(x0, x1, y_center - fd * 0.5, y_center + fd * 0.5, z0, z0 + ft)
    add_b(x0, x1, y_center - fd * 0.5, y_center + fd * 0.5, z1 - ft, z1)
    add_b(x0, x0 + ft, y_center - fd * 0.5, y_center + fd * 0.5, z0 + ft, z1 - ft)
    add_b(x1 - ft, x1, y_center - fd * 0.5, y_center + fd * 0.5, z0 + ft, z1 - ft)
    # Parteluces verticales cada ~2.0 m
    n_div = max(1, int(round((x1 - x0) / 2.1)))
    for k in range(1, n_div):
        mx = x0 + (x1 - x0) * (k / n_div)
        add_b(mx - 0.025, mx + 0.025, y_center - fd * 0.45, y_center + fd * 0.45, z0 + ft, z1 - ft)
    finalize_bm(bm, f"{name}_Marco", mat_frame, col, tile_size=0.5)

    bm_s = bmesh.new()
    for i in range(n_slats):
        zs = z0 + ft + (z1 - z0 - 2 * ft) * ((i + 0.5) / n_slats)
        m_sl = (
            Matrix.Translation((0.5 * (x0 + x1), y_center, zs))
            @ Euler((math.radians(-26.0), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal((x1 - x0 - 2 * ft, 0.095, 0.016, 1.0))
        )
        bmesh.ops.create_cube(bm_s, size=1.0, matrix=m_sl)
    finalize_bm(bm_s, f"{name}_Lamas", mat_slat, col, tile_size=0.5)


def world_bbox(obj: bpy.types.Object) -> tuple[Vector, Vector]:
    pts = [obj.matrix_world @ Vector(b) for b in obj.bound_box]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


# =============================================================================
# MATERIALES PBR 2K Y TEXTURAS INSTITUCIONALES
# =============================================================================
def load_first_material(
    blend_path: Path,
    new_name: str,
    strip_disp: bool = True,
    fallback_color: tuple[float, float, float, float] = (0.45, 0.46, 0.48, 1.0),
    fallback_roughness: float = 0.65,
) -> bpy.types.Material:
    ap = str(blend_path.resolve())
    if not blend_path.exists():
        print(f"[AVISO] Material ausente {ap}; usando respaldo PBR '{new_name}'.")
        return make_pbr_mat(new_name, fallback_color, roughness=fallback_roughness)
    try:
        with bpy.data.libraries.load(ap, link=False) as (df, dt):
            assert df.materials, f"Sin materiales en {ap}"
            dt.materials = [df.materials[0]]
    except OSError as exc:
        print(f"[AVISO] No se pudo leer {ap} en Blender 3.6 ({exc}); usando respaldo PBR '{new_name}'.")
        return make_pbr_mat(new_name, fallback_color, roughness=fallback_roughness)
    orig = dt.materials[0]
    mat = orig.copy()
    mat.name = new_name
    bpy.data.materials.remove(orig)
    if strip_disp and mat.use_nodes:
        out_n = next((n for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out_n is not None:
            for lk in list(out_n.inputs["Displacement"].links):
                mat.node_tree.links.remove(lk)
    return mat


def make_pbr_mat(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float = 0.45,
    metallic: float = 0.0,
    specular: float = 0.50,
    clearcoat: float = 0.0,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = get_bsdf(mat)
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = specular
    if "Clearcoat" in bsdf.inputs:
        bsdf.inputs["Clearcoat"].default_value = clearcoat
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission"].default_value = emission
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def load_img_pbr(path: Path, colorspace: str = "sRGB") -> bpy.types.Image:
    assert path.exists(), f"Falta mapa PBR: {path}"
    img = bpy.data.images.load(str(path.resolve()), check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def find_pbr_map(slug: str, map_key: str) -> Path | None:
    folder = PBR_DIR / slug
    for ext in (".jpg", ".png", ".jpeg"):
        cand = folder / f"{slug}_{map_key}_2k{ext}"
        if cand.exists():
            return cand
    return None


def make_pbr_texset_mat(
    name: str,
    slug: str,
    uv_scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    use_object_coords: bool = False,
    tint: tuple[float, float, float] | None = None,
    tint_mode: str = "MULTIPLY",
    tint_fac: float = 1.0,
    desaturate_diff: bool = False,
    diff_contrast: tuple[float, float] | None = None,
    normal_strength: float = 0.90,
    rough_mult: float = 1.0,
    rough_add: float = 0.0,
    metallic_val: float | None = None,
    specular_val: float = 0.45,
    clearcoat: float = 0.0,
    ao_fac: float = 0.55,
    macro_scale: float = 0.0,
    macro_fac: float = 0.0,
) -> bpy.types.Material:
    """Crea un material PBR completo usando mapas 2K reales de Poly Haven (diff/ao/rough/nor_gl/metal)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    assert bsdf is not None

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = uv_scale
    src_coord = tc.outputs["Object"] if use_object_coords else tc.outputs["UV"]
    nt.links.new(src_coord, mp.inputs["Vector"])

    def add_tex(mkey: str, colorspace: str) -> bpy.types.Node | None:
        p = find_pbr_map(slug, mkey)
        if p is None:
            return None
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = load_img_pbr(p, colorspace=colorspace)
        if use_object_coords:
            tn.projection = "BOX"
            tn.projection_blend = 0.22
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        return tn

    t_diff = add_tex("diff", "sRGB")
    t_ao = add_tex("ao", "Non-Color")
    t_rough = add_tex("rough", "Non-Color")
    t_nor = add_tex("nor_gl", "Non-Color")
    t_metal = add_tex("metal", "Non-Color")

    assert t_diff is not None, f"Falta mapa diffuse en {slug}"
    col_sock = t_diff.outputs["Color"]

    if desaturate_diff:
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(col_sock, bw.inputs["Color"])
        col_sock = bw.outputs["Val"]

    if diff_contrast is not None:
        mr_d = nt.nodes.new("ShaderNodeMapRange")
        mr_d.inputs["From Min"].default_value = 0.10
        mr_d.inputs["From Max"].default_value = 0.90
        mr_d.inputs["To Min"].default_value = diff_contrast[0]
        mr_d.inputs["To Max"].default_value = diff_contrast[1]
        nt.links.new(col_sock, mr_d.inputs["Value"])
        col_sock = mr_d.outputs["Result"]

    if tint is not None:
        mx_t = nt.nodes.new("ShaderNodeMixRGB")
        mx_t.blend_type = tint_mode
        mx_t.inputs["Fac"].default_value = tint_fac
        nt.links.new(col_sock, mx_t.inputs["Color1"])
        mx_t.inputs["Color2"].default_value = (*tint, 1.0)
        col_sock = mx_t.outputs["Color"]

    if t_ao is not None and ao_fac > 0.0:
        mx_ao = nt.nodes.new("ShaderNodeMixRGB")
        mx_ao.blend_type = "MULTIPLY"
        mx_ao.inputs["Fac"].default_value = ao_fac
        nt.links.new(col_sock, mx_ao.inputs["Color1"])
        nt.links.new(t_ao.outputs["Color"], mx_ao.inputs["Color2"])
        col_sock = mx_ao.outputs["Color"]

    nt.links.new(col_sock, bsdf.inputs["Base Color"])

    if t_rough is not None:
        r_sock = t_rough.outputs["Color"]
        if abs(rough_mult - 1.0) > 1e-4 or abs(rough_add) > 1e-4:
            m_mul = nt.nodes.new("ShaderNodeMath")
            m_mul.operation = "MULTIPLY_ADD"
            m_mul.use_clamp = True
            m_mul.inputs[1].default_value = rough_mult
            m_mul.inputs[2].default_value = rough_add
            nt.links.new(r_sock, m_mul.inputs[0])
            r_sock = m_mul.outputs["Value"]
        nt.links.new(r_sock, bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = max(0.05, min(0.98, 0.55 * rough_mult + rough_add))

    if metallic_val is not None:
        bsdf.inputs["Metallic"].default_value = metallic_val
    elif t_metal is not None:
        nt.links.new(t_metal.outputs["Color"], bsdf.inputs["Metallic"])

    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = specular_val
    if "Clearcoat" in bsdf.inputs:
        bsdf.inputs["Clearcoat"].default_value = clearcoat

    if t_nor is not None and normal_strength > 0.0:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = normal_strength
        nt.links.new(t_nor.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    if macro_scale > 0.0 and macro_fac > 0.0:
        add_macro_variation(mat, scale=macro_scale, fac=macro_fac)

    return mat


def make_image_mat(
    name: str,
    img_path: Path,
    roughness: float = 0.42,
    metallic: float = 0.0,
    use_alpha: bool = False,
) -> bpy.types.Material:
    assert img_path.exists(), f"Falta textura de imagen: {img_path}"
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic

    tex = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(str(img_path.resolve()), check_existing=True)
    img.colorspace_settings.name = "sRGB"
    tex.image = img
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if use_alpha:
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        mat.blend_method = "BLEND"
        mat.shadow_method = "NONE"
    return mat


def add_macro_variation(mat: bpy.types.Material, scale: float = 0.055, fac: float = 0.55) -> None:
    if not mat.use_nodes:
        return
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    if bsdf is None:
        return
    bc = bsdf.inputs["Base Color"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 4.0
    noise.inputs["Roughness"].default_value = 0.58
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.78, 0.85, 0.74, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (1.08, 1.12, 0.96, 1.0)
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs["Fac"].default_value = fac
    if bc.is_linked:
        src = bc.links[0].from_socket
        nt.links.remove(bc.links[0])
        nt.links.new(src, mix.inputs["Color1"])
    else:
        mix.inputs["Color1"].default_value = bc.default_value
    nt.links.new(ramp.outputs["Color"], mix.inputs["Color2"])
    nt.links.new(mix.outputs["Color"], bc)


def build_materials() -> dict[str, bpy.types.Material]:
    mats: dict[str, bpy.types.Material] = {}

    # 1. Estuco Rústico Azul Aviación Institucional (Pantone 2758 C) sobre mapas 2K reales de estuco_fachada_2k.blend
    #    (conserva micro-textura física real del friso bajo la pintura nueva, fiel a Propuesta/2.png y render_torre_real.jpg)
    assert ALA_ESTE_PB_BLEND.exists(), f"Falta {ALA_ESTE_PB_BLEND}"
    with bpy.data.libraries.load(str(ALA_ESTE_PB_BLEND), link=False) as (df, dt):
        dt.materials = ["Pared_Pintura_Blanca_Cepillada"] if "Pared_Pintura_Blanca_Cepillada" in df.materials else []
    m_white = bpy.data.materials.get("Pared_Pintura_Blanca_Cepillada") or make_pbr_mat(
        "Pared_Pintura_Blanca_Cepillada", (0.88, 0.89, 0.90, 1.0), roughness=0.55
    )

    def make_stucco_blue_mat(
        name: str,
        base_rgb: tuple[float, float, float],
        tile_scale: float,
        normal_str: float,
        bump_str: float,
        vor_scale: float = 78.0,
        bump_dist: float = 0.016,
    ) -> bpy.types.Material:
        stucco_p = MAT_PA_DIR / "estuco_fachada_2k.blend"
        mat = load_first_material(stucco_p, name, strip_disp=True, fallback_color=(*base_rgb, 1.0), fallback_roughness=0.62)
        nt = mat.node_tree
        bsdf = get_bsdf(mat)
        # Re-escalar coordenadas UV del estuco 2K para micro-grano nítido
        for n in nt.nodes:
            if n.type == "MAPPING":
                n.inputs["Scale"].default_value = (tile_scale, tile_scale, tile_scale)
            elif n.type == "NORMAL_MAP":
                n.inputs["Strength"].default_value = normal_str

        # Relieve 3D procedural de friso rústico salpicado/tirolés planchado en coordenadas métricas (Object)
        # para que Cycles exporte Denoising Normal nítido y OIDN no difumine el estuco a 10 samples
        tc_s = nt.nodes.new("ShaderNodeTexCoord")
        vor_s = nt.nodes.new("ShaderNodeTexVoronoi")
        vor_s.feature = "F1"
        vor_s.inputs["Scale"].default_value = vor_scale
        nt.links.new(tc_s.outputs["Object"], vor_s.inputs["Vector"])

        noi_s = nt.nodes.new("ShaderNodeTexNoise")
        noi_s.inputs["Scale"].default_value = vor_scale * 0.58
        noi_s.inputs["Detail"].default_value = 12.0
        noi_s.inputs["Roughness"].default_value = 0.82
        nt.links.new(tc_s.outputs["Object"], noi_s.inputs["Vector"])

        mix_h = nt.nodes.new("ShaderNodeMixRGB")
        mix_h.blend_type = "MIX"
        mix_h.inputs["Fac"].default_value = 0.55
        nt.links.new(vor_s.outputs["Distance"], mix_h.inputs["Color1"])
        nt.links.new(noi_s.outputs["Fac"], mix_h.inputs["Color2"])

        ramp_h = nt.nodes.new("ShaderNodeValToRGB")
        ramp_h.color_ramp.elements[0].position = 0.28
        ramp_h.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        ramp_h.color_ramp.elements[1].position = 0.70
        ramp_h.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
        nt.links.new(mix_h.outputs["Color"], ramp_h.inputs["Fac"])

        # Reemplazar Base Color: Azul Aviación vivo multiplicado por micro-oclusión del grano salpicado
        bc = bsdf.inputs["Base Color"]
        tex_col = next((n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image and "diffuse" in n.image.name.lower()), None)
        for lk in list(bc.links):
            nt.links.remove(lk)
        mr_cav = nt.nodes.new("ShaderNodeMapRange")
        mr_cav.inputs["From Min"].default_value = 0.0
        mr_cav.inputs["From Max"].default_value = 1.0
        mr_cav.inputs["To Min"].default_value = 0.84
        mr_cav.inputs["To Max"].default_value = 1.08
        nt.links.new(ramp_h.outputs["Color"], mr_cav.inputs["Value"])

        mix_b = nt.nodes.new("ShaderNodeMixRGB")
        mix_b.blend_type = "MULTIPLY"
        mix_b.inputs["Fac"].default_value = 1.0
        mix_b.inputs["Color1"].default_value = (*base_rgb, 1.0)
        nt.links.new(mr_cav.outputs["Result"], mix_b.inputs["Color2"])
        if tex_col is not None:
            mr_val = nt.nodes.new("ShaderNodeMapRange")
            mr_val.inputs["From Min"].default_value = 0.15
            mr_val.inputs["From Max"].default_value = 0.85
            mr_val.inputs["To Min"].default_value = 0.86
            mr_val.inputs["To Max"].default_value = 1.12
            nt.links.new(tex_col.outputs["Color"], mr_val.inputs["Value"])
            mix_b2 = nt.nodes.new("ShaderNodeMixRGB")
            mix_b2.blend_type = "MULTIPLY"
            mix_b2.inputs["Fac"].default_value = 0.75
            nt.links.new(mix_b.outputs["Color"], mix_b2.inputs["Color1"])
            nt.links.new(mr_val.outputs["Result"], mix_b2.inputs["Color2"])
            nt.links.new(mix_b2.outputs["Color"], bc)
        else:
            nt.links.new(mix_b.outputs["Color"], bc)

        # Roughness satinada de pintura acrílica exterior sobre friso (0.54)
        for lk in list(bsdf.inputs["Roughness"].links):
            nt.links.remove(lk)
        bsdf.inputs["Roughness"].default_value = 0.54
        if "Specular" in bsdf.inputs:
            bsdf.inputs["Specular"].default_value = 0.40

        # Encadenar Bump procedural de salpicado grueso sobre el Normal Map 2K
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_str
        bump.inputs["Distance"].default_value = bump_dist
        nt.links.new(ramp_h.outputs["Color"], bump.inputs["Height"])
        n_sock = bsdf.inputs["Normal"]
        if n_sock.is_linked:
            prev_n = n_sock.links[0].from_socket
            nt.links.remove(n_sock.links[0])
            nt.links.new(prev_n, bump.inputs["Normal"])
        nt.links.new(bump.outputs["Normal"], n_sock)
        mat.diffuse_color = (0.04, 0.17, 0.42, 1.0)
        return mat

    # Azul Aviación Institucional profundo (Pantone 2758 C, con grano de estuco salpicado nítido en primer plano)
    mats["azul_fachada"] = make_stucco_blue_mat(
        "Pared_Estuco_Azul_Aviacion",
        base_rgb=(0.010, 0.088, 0.315),
        tile_scale=8.5,
        normal_str=1.65,
        bump_str=0.88,
        vor_scale=78.0,
        bump_dist=0.016,
    )
    mats["blanco_pared"] = m_white
    mats["azul_entrecalle"] = make_pbr_mat("Azul_Entrecalle_Sutil", (0.004, 0.036, 0.145, 1.0), roughness=0.65)
    # Estuco muy rústico para basamento Cabina TWR (render_torre_real.jpg y render_torre_top.png)
    mats["azul_twr_rustico"] = make_stucco_blue_mat(
        "Pared_Azul_Rustica_TWR",
        base_rgb=(0.009, 0.082, 0.300),
        tile_scale=9.5,
        normal_str=2.05,
        bump_str=1.18,
        vor_scale=52.0,
        bump_dist=0.022,
    )

    # 2. Asfalto Real Multi-Escala 2K (asphalt_02 + asphalt_04 de Poly Haven mezclados a escala macro, cero plástico liso)
    def build_blended_asphalt_mat(name: str, brightness_mult: float = 0.74, wear_fac: float = 0.45) -> bpy.types.Material:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = get_bsdf(mat)
        assert bsdf is not None

        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp1 = nt.nodes.new("ShaderNodeMapping")
        mp1.inputs["Scale"].default_value = (0.42, 0.42, 0.42)  # ~2.4 m en coords Object (métricas)
        mp2 = nt.nodes.new("ShaderNodeMapping")
        mp2.inputs["Scale"].default_value = (0.31, 0.31, 0.31)  # ~3.2 m en coords Object
        mp2.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(37.0))
        nt.links.new(tc.outputs["Object"], mp1.inputs["Vector"])
        nt.links.new(tc.outputs["Object"], mp2.inputs["Vector"])

        def tex_img(slug: str, mkey: str, cs: str, mp_node):
            p = find_pbr_map(slug, mkey)
            assert p is not None, f"Falta mapa {slug}/{mkey}"
            tn = nt.nodes.new("ShaderNodeTexImage")
            tn.image = load_img_pbr(p, colorspace=cs)
            tn.projection = "BOX"
            tn.projection_blend = 0.25
            nt.links.new(mp_node.outputs["Vector"], tn.inputs["Vector"])
            return tn

        d1 = tex_img("asphalt_02", "diff", "sRGB", mp1)
        r1 = tex_img("asphalt_02", "rough", "Non-Color", mp1)
        n1 = tex_img("asphalt_02", "nor_gl", "Non-Color", mp1)
        ao1 = tex_img("asphalt_02", "ao", "Non-Color", mp1)

        d2 = tex_img("asphalt_04", "diff", "sRGB", mp2)
        r2 = tex_img("asphalt_04", "rough", "Non-Color", mp2)
        n2 = tex_img("asphalt_04", "nor_gl", "Non-Color", mp2)

        # Máscara macro de desgaste / huella de rodamiento anti-tiling (14 m)
        n_mac = nt.nodes.new("ShaderNodeTexNoise")
        n_mac.inputs["Scale"].default_value = 0.072
        n_mac.inputs["Detail"].default_value = 5.0
        n_mac.inputs["Roughness"].default_value = 0.62
        nt.links.new(tc.outputs["Object"], n_mac.inputs["Vector"])

        ramp_m = nt.nodes.new("ShaderNodeValToRGB")
        ramp_m.color_ramp.elements[0].position = 0.28
        ramp_m.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        ramp_m.color_ramp.elements[1].position = 0.72
        ramp_m.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
        nt.links.new(n_mac.outputs["Fac"], ramp_m.inputs["Fac"])

        # Mezcla de albedo real + AO + ajuste de valor de asfalto real (gris asfalto carbón con grano mineral nítido)
        mx_d = nt.nodes.new("ShaderNodeMixRGB")
        mx_d.blend_type = "MIX"
        nt.links.new(ramp_m.outputs["Color"], mx_d.inputs["Fac"])
        nt.links.new(d1.outputs["Color"], mx_d.inputs["Color1"])
        nt.links.new(d2.outputs["Color"], mx_d.inputs["Color2"])

        mx_ao = nt.nodes.new("ShaderNodeMixRGB")
        mx_ao.blend_type = "MULTIPLY"
        mx_ao.inputs["Fac"].default_value = 0.55
        nt.links.new(mx_d.outputs["Color"], mx_ao.inputs["Color1"])
        nt.links.new(ao1.outputs["Color"], mx_ao.inputs["Color2"])

        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = 0.85
        hsv.inputs["Value"].default_value = brightness_mult
        nt.links.new(mx_ao.outputs["Color"], hsv.inputs["Color"])

        # Variación macro sutil de huellas/parches
        n_var = nt.nodes.new("ShaderNodeTexNoise")
        n_var.inputs["Scale"].default_value = 0.038
        n_var.inputs["Detail"].default_value = 4.0
        nt.links.new(tc.outputs["Object"], n_var.inputs["Vector"])
        r_var = nt.nodes.new("ShaderNodeValToRGB")
        r_var.color_ramp.elements[0].position = 0.25
        r_var.color_ramp.elements[0].color = (0.76, 0.76, 0.77, 1.0)
        r_var.color_ramp.elements[1].position = 0.78
        r_var.color_ramp.elements[1].color = (1.16, 1.15, 1.13, 1.0)
        nt.links.new(n_var.outputs["Fac"], r_var.inputs["Fac"])

        mx_v = nt.nodes.new("ShaderNodeMixRGB")
        mx_v.blend_type = "MULTIPLY"
        mx_v.inputs["Fac"].default_value = wear_fac
        nt.links.new(hsv.outputs["Color"], mx_v.inputs["Color1"])
        nt.links.new(r_var.outputs["Color"], mx_v.inputs["Color2"])
        nt.links.new(mx_v.outputs["Color"], bsdf.inputs["Base Color"])

        # Roughness real mezclada (0.72..0.92 con brillo mineral discreto al sol)
        mx_r = nt.nodes.new("ShaderNodeMixRGB")
        mx_r.blend_type = "MIX"
        nt.links.new(ramp_m.outputs["Color"], mx_r.inputs["Fac"])
        nt.links.new(r1.outputs["Color"], mx_r.inputs["Color1"])
        nt.links.new(r2.outputs["Color"], mx_r.inputs["Color2"])
        m_r = nt.nodes.new("ShaderNodeMath")
        m_r.operation = "MULTIPLY_ADD"
        m_r.use_clamp = True
        m_r.inputs[1].default_value = 0.85
        m_r.inputs[2].default_value = 0.12
        nt.links.new(mx_r.outputs["Color"], m_r.inputs[0])
        nt.links.new(m_r.outputs["Value"], bsdf.inputs["Roughness"])
        if "Specular" in bsdf.inputs:
            bsdf.inputs["Specular"].default_value = 0.34

        # Normal Map 2K combinado (asphalt_02 + asphalt_04)
        mx_n = nt.nodes.new("ShaderNodeMixRGB")
        mx_n.blend_type = "MIX"
        nt.links.new(ramp_m.outputs["Color"], mx_n.inputs["Fac"])
        nt.links.new(n1.outputs["Color"], mx_n.inputs["Color1"])
        nt.links.new(n2.outputs["Color"], mx_n.inputs["Color2"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 1.05
        nt.links.new(mx_n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        return mat

    mats["asfalto"] = build_blended_asphalt_mat("Ext_Asfalto_Aeropuerto_PBR", brightness_mult=0.72, wear_fac=0.45)
    mats["asfalto_bahia"] = build_blended_asphalt_mat("Ext_Asfalto_Bahias_PBR", brightness_mult=0.60, wear_fac=0.62)

    # 2B. Césped Tropical 2K Real (aerial_grass_rock directo + tinte pradera tropical natural + variación macro)
    mats["cesped"] = make_pbr_texset_mat(
        "Ext_Cesped_PBR",
        "aerial_grass_rock",
        uv_scale=(0.55, 0.55, 0.55),
        use_object_coords=True,
        tint=(0.46, 0.72, 0.24),
        tint_mode="MULTIPLY",
        tint_fac=0.68,
        normal_strength=1.15,
        rough_mult=0.92,
        rough_add=0.06,
        specular_val=0.22,
        ao_fac=0.65,
        macro_scale=0.07,
        macro_fac=0.52,
    )

    # 2C. Acera de Concreto Real 2K (concrete_pavers + juntas finas reales + variación de losa)
    m_acr = make_pbr_texset_mat(
        "Ext_Acera_Concreto_Losas",
        "concrete_floor_worn_001",
        uv_scale=(0.42, 0.42, 0.42),
        use_object_coords=True,
        tint=(1.08, 1.04, 0.98),
        tint_mode="MULTIPLY",
        tint_fac=0.65,
        normal_strength=0.90,
        rough_mult=0.95,
        rough_add=0.04,
        specular_val=0.30,
        ao_fac=0.55,
        macro_scale=0.09,
        macro_fac=0.32,
    )
    # Sumar juntas de dilatación sutiles de 1.25 m sobre la textura real de concreto
    nt_c = m_acr.node_tree
    bsdf_c = get_bsdf(m_acr)
    tc_cj = nt_c.nodes.new("ShaderNodeTexCoord")
    brk_j = nt_c.nodes.new("ShaderNodeTexBrick")
    brk_j.offset = 0.0
    brk_j.inputs["Scale"].default_value = 0.80
    brk_j.inputs["Brick Width"].default_value = 1.25
    brk_j.inputs["Row Height"].default_value = 1.25
    brk_j.inputs["Mortar Size"].default_value = 0.008
    brk_j.inputs["Mortar Smooth"].default_value = 0.25
    brk_j.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
    brk_j.inputs["Color2"].default_value = (0.95, 0.94, 0.92, 1.0)
    brk_j.inputs["Mortar"].default_value = (0.48, 0.46, 0.44, 1.0)
    nt_c.links.new(tc_cj.outputs["Object"], brk_j.inputs["Vector"])
    bc_c = bsdf_c.inputs["Base Color"]
    if bc_c.is_linked:
        src_c = bc_c.links[0].from_socket
        nt_c.links.remove(bc_c.links[0])
        mx_cj = nt_c.nodes.new("ShaderNodeMixRGB")
        mx_cj.blend_type = "MULTIPLY"
        mx_cj.inputs["Fac"].default_value = 0.72
        nt_c.links.new(src_c, mx_cj.inputs["Color1"])
        nt_c.links.new(brk_j.outputs["Color"], mx_cj.inputs["Color2"])
        nt_c.links.new(mx_cj.outputs["Color"], bc_c)
    bump_cj = nt_c.nodes.new("ShaderNodeBump")
    bump_cj.inputs["Strength"].default_value = 0.28
    bump_cj.inputs["Distance"].default_value = 0.008
    nt_c.links.new(brk_j.outputs["Fac"], bump_cj.inputs["Height"])
    if bsdf_c.inputs["Normal"].is_linked:
        prev_nc = bsdf_c.inputs["Normal"].links[0].from_socket
        nt_c.links.remove(bsdf_c.inputs["Normal"].links[0])
        nt_c.links.new(prev_nc, bump_cj.inputs["Normal"])
    nt_c.links.new(bump_cj.outputs["Normal"], bsdf_c.inputs["Normal"])
    mats["acera"] = m_acr

    # Concreto Plataforma Airside (2K real de polished_concrete_bk) + Concreto Patio / Terrazas 2K
    conc_path = MAT_CAF_DIR / "polished_concrete_bk.blend"
    mats["concreto_ext"] = load_first_material(
        conc_path,
        "Ext_Concreto_Plataforma_PBR",
        fallback_color=(0.48, 0.49, 0.50, 1.0),
        fallback_roughness=0.72,
    )
    for n in mats["concreto_ext"].node_tree.nodes:
        if n.type == "MAPPING":
            n.inputs["Scale"].default_value = (0.25, 0.25, 0.25)

    mats["concreto_patio"] = make_pbr_texset_mat(
        "Ext_Concreto_Patio_Terrazas_PBR",
        "concrete_pavers",
        uv_scale=(0.38, 0.38, 0.38),
        use_object_coords=True,
        tint=(0.94, 0.91, 0.85),
        tint_mode="MULTIPLY",
        tint_fac=0.55,
        normal_strength=0.95,
        rough_mult=0.95,
        specular_val=0.28,
        ao_fac=0.60,
        macro_scale=0.06,
        macro_fac=0.40,
    )

    # 2D. Manto Asfáltico / Impermeabilizante Real de Azoteas (bitumen + gravel_concrete_03 + juntas de rollos 1 m)
    def build_roof_membrane_mat(
        name: str,
        tint_rgb: tuple[float, float, float],
        brightness: float = 0.88,
        desaturate_diff: bool = False,
        tint_fac: float = 0.78,
        tint_gravel: bool = False,
    ) -> bpy.types.Material:
        mat = make_pbr_texset_mat(
            name,
            "bitumen",
            uv_scale=(0.45, 0.45, 0.45),
            use_object_coords=True,
            tint=tint_rgb,
            tint_mode="MULTIPLY",
            tint_fac=tint_fac,
            desaturate_diff=desaturate_diff,
            diff_contrast=(0.72, 1.06) if desaturate_diff else (1.0, 1.0),
            normal_strength=1.10,
            rough_mult=0.92,
            rough_add=0.06,
            specular_val=0.26,
            ao_fac=0.65,
            macro_scale=0.055,
            macro_fac=0.58,
        )
        nt = mat.node_tree
        bsdf = get_bsdf(mat)
        # Mezclar grava/manchas meteorizadas de gravel_concrete_03 y solapes de rollos de 1.0 m
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp_g = nt.nodes.new("ShaderNodeMapping")
        mp_g.inputs["Scale"].default_value = (0.28, 0.28, 0.28)
        nt.links.new(tc.outputs["Object"], mp_g.inputs["Vector"])
        p_gd = find_pbr_map("gravel_concrete_03", "diff")
        if p_gd is not None and bsdf.inputs["Base Color"].is_linked:
            t_gd = nt.nodes.new("ShaderNodeTexImage")
            t_gd.image = load_img_pbr(p_gd, "sRGB")
            t_gd.projection = "BOX"
            nt.links.new(mp_g.outputs["Vector"], t_gd.inputs["Vector"])
            n_m = nt.nodes.new("ShaderNodeTexNoise")
            n_m.inputs["Scale"].default_value = 0.085
            n_m.inputs["Detail"].default_value = 5.0
            nt.links.new(tc.outputs["Object"], n_m.inputs["Vector"])
            rm = nt.nodes.new("ShaderNodeValToRGB")
            rm.color_ramp.elements[0].position = 0.36
            rm.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
            rm.color_ramp.elements[1].position = 0.68
            g_max = 0.30 if tint_gravel else 0.48
            rm.color_ramp.elements[1].color = (g_max, g_max, g_max, 1.0)
            nt.links.new(n_m.outputs["Fac"], rm.inputs["Fac"])
            src_bc = bsdf.inputs["Base Color"].links[0].from_socket
            nt.links.remove(bsdf.inputs["Base Color"].links[0])
            mx_g = nt.nodes.new("ShaderNodeMixRGB")
            mx_g.blend_type = "MIX"
            nt.links.new(rm.outputs["Color"], mx_g.inputs["Fac"])
            nt.links.new(src_bc, mx_g.inputs["Color1"])
            hsv_g = nt.nodes.new("ShaderNodeHueSaturation")
            hsv_g.inputs["Value"].default_value = brightness
            if tint_gravel:
                hsv_g.inputs["Saturation"].default_value = 0.0
            nt.links.new(t_gd.outputs["Color"], hsv_g.inputs["Color"])
            if tint_gravel:
                mx_gt = nt.nodes.new("ShaderNodeMixRGB")
                mx_gt.blend_type = "MULTIPLY"
                mx_gt.inputs["Fac"].default_value = 0.90
                mx_gt.inputs["Color2"].default_value = (*tint_rgb, 1.0)
                nt.links.new(hsv_g.outputs["Color"], mx_gt.inputs["Color1"])
                nt.links.new(mx_gt.outputs["Color"], mx_g.inputs["Color2"])
            else:
                nt.links.new(hsv_g.outputs["Color"], mx_g.inputs["Color2"])
            nt.links.new(mx_g.outputs["Color"], bsdf.inputs["Base Color"])

        # Juntas lineales sutiles de rollos de manto asfáltico cada ~1.05 m
        wav = nt.nodes.new("ShaderNodeTexWave")
        wav.wave_type = "BANDS"
        wav.bands_direction = "X"
        wav.wave_profile = "SAW"
        wav.inputs["Scale"].default_value = 0.95
        wav.inputs["Distortion"].default_value = 0.45
        wav.inputs["Detail"].default_value = 3.0
        nt.links.new(tc.outputs["Object"], wav.inputs["Vector"])
        rw = nt.nodes.new("ShaderNodeValToRGB")
        rw.color_ramp.elements[0].position = 0.0
        rw.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        rw.color_ramp.elements[1].position = 0.06
        rw.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
        nt.links.new(wav.outputs["Fac"], rw.inputs["Fac"])
        bm_r = nt.nodes.new("ShaderNodeBump")
        bm_r.inputs["Strength"].default_value = 0.22
        bm_r.inputs["Distance"].default_value = 0.008
        nt.links.new(rw.outputs["Color"], bm_r.inputs["Height"])
        if bsdf.inputs["Normal"].is_linked:
            prev_nr = bsdf.inputs["Normal"].links[0].from_socket
            nt.links.remove(bsdf.inputs["Normal"].links[0])
            nt.links.new(prev_nr, bm_r.inputs["Normal"])
        nt.links.new(bm_r.outputs["Normal"], bsdf.inputs["Normal"])
        return mat

    mats["impermeable_techo"] = build_roof_membrane_mat(
        "Membrana_Azotea_Bitumen_PBR", tint_rgb=(0.64, 0.66, 0.69), brightness=0.82
    )
    mats["impermeable_techo_verdegris"] = build_roof_membrane_mat(
        "Membrana_Azotea_VerdeGris_PBR", tint_rgb=(0.56, 0.63, 0.52), brightness=0.76
    )
    mats["impermeable_techo_rojo"] = build_roof_membrane_mat(
        "Membrana_Azotea_Rojo_Terracota_PBR",
        tint_rgb=(0.38, 0.058, 0.048),
        brightness=0.84,
        desaturate_diff=True,
        tint_fac=0.95,
        tint_gravel=True,
    )

    # 3. Materiales Arquitectónicos PBR 2K Reales (Concretos pintados, frisos, metales ACM, demarcación vial y paisaje)
    mats["blanco_columna"] = make_pbr_texset_mat(
        "Blanco_Mate_Columnas",
        "painted_concrete",
        uv_scale=(0.75, 0.75, 0.75),
        use_object_coords=True,
        tint=(0.91, 0.89, 0.85),
        tint_mode="MULTIPLY",
        tint_fac=0.85,
        desaturate_diff=True,
        diff_contrast=(0.86, 1.04),
        normal_strength=0.65,
        rough_mult=0.92,
        rough_add=0.05,
        specular_val=0.35,
        ao_fac=0.45,
    )
    mats["columna_gris_grafito"] = make_pbr_texset_mat(
        "Columna_Gris_Grafito_2026",
        "painted_concrete",
        uv_scale=(0.62, 0.62, 0.62),
        use_object_coords=True,
        tint=(0.095, 0.108, 0.122),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.76, 1.06),
        normal_strength=0.88,
        rough_mult=0.90,
        rough_add=0.05,
        specular_val=0.34,
        ao_fac=0.58,
    )
    mats["rojo_oxido_metal"] = make_pbr_texset_mat(
        "Rojo_Oxido_Metal_2026",
        "metal_plate",
        uv_scale=(1.4, 1.4, 1.4),
        use_object_coords=True,
        tint=(0.30, 0.022, 0.022),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.82, 1.06),
        normal_strength=0.45,
        rough_mult=0.68,
        rough_add=0.06,
        metallic_val=0.50,
        specular_val=0.48,
        ao_fac=0.50,
    )
    mats["concreto_alero_gris"] = make_pbr_texset_mat(
        "Concreto_Alero_Gris_Claro",
        "painted_concrete",
        uv_scale=(0.55, 0.55, 0.55),
        use_object_coords=True,
        tint=(0.46, 0.49, 0.53),
        tint_mode="MULTIPLY",
        tint_fac=0.95,
        desaturate_diff=True,
        diff_contrast=(0.82, 1.06),
        normal_strength=0.72,
        rough_mult=0.92,
        rough_add=0.04,
        specular_val=0.30,
        ao_fac=0.50,
    )
    mats["entrecalle_gris"] = make_pbr_mat(
        "Entrecalle_Gris_Claro_2026", (0.50, 0.53, 0.57, 1.0), roughness=0.78, specular=0.22
    )
    mats["gris_volado_2p"] = make_pbr_texset_mat(
        "Concreto_Volado_Gris_Medio_2P",
        "painted_concrete",
        uv_scale=(0.55, 0.55, 0.55),
        use_object_coords=True,
        tint=(0.135, 0.145, 0.160),
        tint_mode="MULTIPLY",
        tint_fac=0.96,
        desaturate_diff=True,
        diff_contrast=(0.82, 1.06),
        normal_strength=0.65,
        rough_mult=0.92,
        rough_add=0.05,
        specular_val=0.22,
        ao_fac=0.52,
    )
    mats["blanco_fascia_volado"] = make_pbr_texset_mat(
        "Fascia_Blanca_Volado_Oeste",
        "painted_plaster_wall",
        uv_scale=(0.55, 0.55, 0.55),
        use_object_coords=True,
        tint=(0.94, 0.95, 0.96),
        tint_mode="MULTIPLY",
        tint_fac=0.92,
        desaturate_diff=True,
        diff_contrast=(0.88, 1.04),
        normal_strength=0.35,
        rough_mult=0.88,
        rough_add=0.04,
        specular_val=0.26,
        ao_fac=0.35,
    )
    mats["aluminio_ducto_hvac"] = make_pbr_texset_mat(
        "Aluminio_Ducto_HVAC",
        "metal_plate",
        uv_scale=(1.0, 1.0, 1.0),
        use_object_coords=True,
        tint=(0.76, 0.78, 0.80),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.86, 1.06),
        normal_strength=0.30,
        rough_mult=0.45,
        rough_add=0.05,
        metallic_val=0.82,
        specular_val=0.62,
        ao_fac=0.30,
    )
    mats["corcho_acustico_app"] = make_pbr_texset_mat(
        "Corcho_Acustico_APP_PBR",
        "forrest_ground_01",
        uv_scale=(2.4, 2.4, 2.4),
        use_object_coords=True,
        tint=(0.38, 0.24, 0.13),
        tint_mode="MULTIPLY",
        tint_fac=0.95,
        desaturate_diff=True,
        diff_contrast=(0.80, 1.08),
        normal_strength=0.85,
        rough_mult=0.96,
        specular_val=0.14,
        ao_fac=0.55,
    )
    mats["concreto_lavado"] = make_pbr_texset_mat(
        "Concreto_Lavado_Terrazas_PBR",
        "gravel_concrete_03",
        uv_scale=(1.2, 1.2, 1.2),
        use_object_coords=True,
        tint=(0.68, 0.64, 0.59),
        tint_mode="MULTIPLY",
        tint_fac=0.78,
        normal_strength=0.95,
        rough_mult=0.92,
        specular_val=0.24,
        ao_fac=0.55,
    )
    mats["polietileno_negro"] = make_pbr_mat(
        "Tanque_Polietileno_Negro", (0.025, 0.027, 0.030, 1.0), roughness=0.36, specular=0.55
    )
    mats["concreto_baer"] = make_pbr_texset_mat(
        "Concreto_Columnas_BAER",
        "painted_concrete",
        uv_scale=(0.62, 0.62, 0.62),
        use_object_coords=True,
        tint=(0.155, 0.170, 0.190),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.76, 1.08),
        normal_strength=0.95,
        rough_mult=0.90,
        rough_add=0.05,
        specular_val=0.34,
        ao_fac=0.60,
        macro_scale=0.35,
        macro_fac=0.28,
    )
    mats["gris_guardia"] = make_pbr_texset_mat(
        "Caseta_Guardia_Gris",
        "painted_concrete",
        uv_scale=(0.65, 0.65, 0.65),
        use_object_coords=True,
        tint=(0.40, 0.43, 0.46),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.82, 1.06),
        normal_strength=0.88,
        rough_mult=0.90,
        rough_add=0.04,
        specular_val=0.30,
        ao_fac=0.55,
    )
    mats["plafon_blanco"] = make_pbr_texset_mat(
        "Plafon_Blanco_Mate",
        "painted_plaster_wall",
        uv_scale=(0.55, 0.55, 0.55),
        use_object_coords=True,
        tint=(0.94, 0.95, 0.96),
        tint_mode="MULTIPLY",
        tint_fac=0.90,
        desaturate_diff=True,
        diff_contrast=(0.90, 1.04),
        normal_strength=0.42,
        rough_mult=0.95,
        rough_add=0.04,
        specular_val=0.25,
        ao_fac=0.35,
    )
    mats["amarillo_brocal"] = make_pbr_texset_mat(
        "Amarillo_Brocal_Vial",
        "painted_concrete",
        uv_scale=(0.85, 0.85, 0.85),
        use_object_coords=True,
        tint=(0.92, 0.54, 0.012),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.76, 1.08),
        normal_strength=0.92,
        rough_mult=0.92,
        rough_add=0.05,
        specular_val=0.30,
        ao_fac=0.62,
        macro_scale=0.28,
        macro_fac=0.36,
    )
    mats["naranja_vial"] = make_pbr_texset_mat(
        "Naranja_Poste_Vial",
        "painted_concrete",
        uv_scale=(1.1, 1.1, 1.1),
        use_object_coords=True,
        tint=(0.88, 0.24, 0.015),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.82, 1.06),
        normal_strength=0.65,
        rough_mult=0.80,
        specular_val=0.38,
        ao_fac=0.45,
    )

    # Demarcación vial pintada sobre asfalto real (hereda grano normal y rugosidad de asphalt_02 + desgaste real)
    def build_road_paint_mat(name: str, rgb: tuple[float, float, float]) -> bpy.types.Material:
        mat = make_pbr_texset_mat(
            name,
            "asphalt_02",
            uv_scale=(0.45, 0.45, 0.45),
            use_object_coords=True,
            tint=rgb,
            tint_mode="MULTIPLY",
            tint_fac=1.0,
            desaturate_diff=True,
            diff_contrast=(0.74, 1.06),
            normal_strength=0.78,
            rough_mult=0.95,
            rough_add=0.05,
            specular_val=0.22,
            ao_fac=0.50,
            macro_scale=0.32,
            macro_fac=0.45,
        )
        return mat

    mats["pintura_blanca_vial"] = build_road_paint_mat("Pintura_Blanca_Vial", (0.90, 0.90, 0.87))
    mats["pintura_amarilla_vial"] = build_road_paint_mat("Pintura_Amarilla_Vial", (0.94, 0.62, 0.02))

    # Metales arquitectónicos, paneles ACM, cubiertas metálicas y herrajes con mapas 2K reales (metal_plate / corrugated_iron)
    mats["rojo_baer"] = make_pbr_texset_mat(
        "Rojo_Institucional_BAER_TWR",
        "metal_plate",
        uv_scale=(0.55, 0.55, 0.55),
        use_object_coords=True,
        tint=(0.58, 0.022, 0.028),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.86, 1.06),
        normal_strength=0.38,
        rough_mult=0.68,
        rough_add=0.08,
        metallic_val=0.18,
        specular_val=0.52,
        clearcoat=0.15,
        ao_fac=0.35,
    )
    mats["rojo_twr"] = make_pbr_texset_mat(
        "Rojo_Cabina_TWR",
        "painted_concrete",
        uv_scale=(0.95, 0.95, 0.95),
        use_object_coords=True,
        tint=(0.24, 0.008, 0.010),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.82, 1.08),
        normal_strength=0.75,
        rough_mult=0.82,
        rough_add=0.04,
        metallic_val=0.06,
        specular_val=0.42,
        ao_fac=0.45,
    )
    mats["gris_industrial"] = make_pbr_texset_mat(
        "Gris_Industrial_Azotea",
        "metal_plate",
        uv_scale=(0.50, 0.50, 0.50),
        use_object_coords=True,
        tint=(0.62, 0.64, 0.67),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.82, 1.06),
        normal_strength=0.55,
        rough_mult=0.85,
        rough_add=0.06,
        metallic_val=0.25,
        specular_val=0.36,
        ao_fac=0.50,
    )
    mats["panel_balcon_celeste"] = make_pbr_texset_mat(
        "Panel_Balcon_Celeste",
        "metal_plate",
        uv_scale=(0.80, 0.80, 0.80),
        use_object_coords=True,
        tint=(0.48, 0.66, 0.78),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.88, 1.06),
        normal_strength=0.35,
        rough_mult=0.65,
        rough_add=0.06,
        metallic_val=0.22,
        specular_val=0.48,
        ao_fac=0.30,
    )
    mats["aluminio_negro"] = make_pbr_texset_mat(
        "Aluminio_Anodizado_Negro",
        "metal_plate",
        uv_scale=(1.2, 1.2, 1.2),
        use_object_coords=True,
        tint=(0.032, 0.036, 0.042),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.80, 1.08),
        normal_strength=0.35,
        rough_mult=0.62,
        rough_add=0.06,
        metallic_val=0.82,
        specular_val=0.55,
        ao_fac=0.35,
    )
    mats["aluminio_plata"] = make_pbr_texset_mat(
        "Aluminio_Asta_Plata",
        "metal_plate",
        uv_scale=(1.2, 1.2, 1.2),
        use_object_coords=True,
        tint=(0.78, 0.80, 0.83),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.86, 1.06),
        normal_strength=0.30,
        rough_mult=0.45,
        rough_add=0.05,
        metallic_val=0.90,
        specular_val=0.62,
        ao_fac=0.30,
    )
    mats["acero_barandal"] = make_pbr_texset_mat(
        "Acero_Barandal_Oscuro",
        "metal_plate",
        uv_scale=(1.5, 1.5, 1.5),
        use_object_coords=True,
        tint=(0.055, 0.062, 0.072),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.80, 1.06),
        normal_strength=0.45,
        rough_mult=0.72,
        rough_add=0.06,
        metallic_val=0.80,
        ao_fac=0.40,
    )
    mats["acero_barandal_fino"] = make_pbr_texset_mat(
        "Acero_Barandal_Galvanizado_Fino",
        "metal_plate",
        uv_scale=(1.6, 1.6, 1.6),
        use_object_coords=True,
        tint=(0.38, 0.41, 0.44),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        diff_contrast=(0.84, 1.08),
        normal_strength=0.42,
        rough_mult=0.65,
        rough_add=0.05,
        metallic_val=0.82,
        ao_fac=0.35,
    )
    mats["acero_antena_oscuro"] = make_pbr_texset_mat(
        "Acero_Antena_Grafito",
        "metal_plate",
        uv_scale=(1.8, 1.8, 1.8),
        use_object_coords=True,
        tint=(0.065, 0.070, 0.078),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        normal_strength=0.40,
        rough_mult=0.70,
        metallic_val=0.76,
    )
    mats["blanco_antena"] = make_pbr_texset_mat(
        "Blanco_Antena_TWR",
        "metal_plate",
        uv_scale=(1.5, 1.5, 1.5),
        use_object_coords=True,
        tint=(0.88, 0.89, 0.90),
        tint_mode="MULTIPLY",
        tint_fac=1.0,
        desaturate_diff=True,
        normal_strength=0.30,
        rough_mult=0.72,
        metallic_val=0.18,
    )
    mats["techo_corrugado_gris"] = make_pbr_texset_mat(
        "Techo_Corrugado_Hangares_PBR",
        "corrugated_iron",
        uv_scale=(0.35, 0.35, 0.35),
        use_object_coords=True,
        tint=(0.82, 0.82, 0.80),
        tint_mode="MULTIPLY",
        tint_fac=0.80,
        normal_strength=1.15,
        rough_mult=0.88,
        rough_add=0.05,
        metallic_val=0.58,
        ao_fac=0.60,
        macro_scale=0.05,
        macro_fac=0.38,
    )
    mats["techo_corrugado_naranja"] = make_pbr_texset_mat(
        "Techo_Corrugado_Naranja_PBR",
        "corrugated_iron",
        uv_scale=(0.45, 0.45, 0.45),
        use_object_coords=True,
        tint=(0.86, 0.22, 0.045),
        tint_mode="MULTIPLY",
        tint_fac=0.92,
        desaturate_diff=True,
        diff_contrast=(0.78, 1.08),
        normal_strength=1.10,
        rough_mult=0.82,
        rough_add=0.06,
        metallic_val=0.22,
        ao_fac=0.55,
    )
    mats["muro_concreto_vecino"] = make_pbr_texset_mat(
        "Muro_Concreto_Vecino_PBR",
        "painted_concrete",
        uv_scale=(0.45, 0.45, 0.45),
        use_object_coords=True,
        tint=(0.74, 0.72, 0.68),
        tint_mode="MULTIPLY",
        tint_fac=0.92,
        desaturate_diff=True,
        normal_strength=0.95,
        rough_mult=0.92,
        rough_add=0.04,
        ao_fac=0.58,
        macro_scale=0.09,
        macro_fac=0.35,
    )
    mats["techo_aux_blanco"] = make_pbr_texset_mat(
        "Techo_Auxiliar_Blanco_PBR",
        "bitumen",
        uv_scale=(0.50, 0.50, 0.50),
        use_object_coords=True,
        tint=(0.86, 0.87, 0.88),
        tint_mode="MULTIPLY",
        tint_fac=0.92,
        desaturate_diff=True,
        diff_contrast=(0.78, 1.06),
        normal_strength=0.85,
        rough_mult=0.92,
        ao_fac=0.50,
    )

    # Tierra, cantos rodados 2K reales y corteza de palma
    mats["tierra_jardinera"] = make_pbr_texset_mat(
        "Tierra_Jardinera",
        "forrest_ground_01",
        uv_scale=(0.85, 0.85, 0.85),
        use_object_coords=True,
        tint=(0.35, 0.26, 0.18),
        tint_mode="MULTIPLY",
        tint_fac=0.85,
        normal_strength=1.25,
        rough_mult=1.0,
        specular_val=0.14,
        ao_fac=0.70,
    )
    mats["piedra_rio"] = make_pbr_texset_mat(
        "Piedra_Rio_Jardinera",
        "river_small_rocks",
        uv_scale=(2.2, 2.2, 2.2),
        use_object_coords=True,
        tint=(0.82, 0.80, 0.76),
        tint_mode="MULTIPLY",
        tint_fac=0.65,
        normal_strength=1.0,
        rough_mult=0.90,
        ao_fac=0.60,
    )
    mats["piedra_rio_clara"] = make_pbr_texset_mat(
        "Piedra_Rio_Clara",
        "river_small_rocks",
        uv_scale=(2.4, 2.4, 2.4),
        use_object_coords=True,
        tint=(1.12, 1.08, 1.02),
        tint_mode="MULTIPLY",
        tint_fac=0.70,
        normal_strength=0.95,
        rough_mult=0.86,
        ao_fac=0.55,
    )
    mats["piedra_rio_oscura"] = make_pbr_texset_mat(
        "Piedra_Rio_Oscura",
        "river_small_rocks",
        uv_scale=(2.0, 2.0, 2.0),
        use_object_coords=True,
        tint=(0.48, 0.47, 0.45),
        tint_mode="MULTIPLY",
        tint_fac=0.80,
        normal_strength=1.05,
        rough_mult=0.95,
        ao_fac=0.65,
    )
    mats["tronco_palma_pbr"] = make_pbr_texset_mat(
        "Tronco_Palma_Bismarckia_PBR",
        "forrest_ground_01",
        uv_scale=(1.4, 1.4, 1.8),
        use_object_coords=True,
        tint=(0.62, 0.56, 0.48),
        tint_mode="MULTIPLY",
        tint_fac=0.78,
        normal_strength=1.25,
        rough_mult=0.95,
        rough_add=0.05,
        ao_fac=0.65,
    )

    # Terreno satelital georreferenciado Google 4K (z=18 contexto amplio 1700m + z=20 detalle 360m) con micro-normal real
    def build_satellite_terrain_mat(name: str, ortho_path: Path) -> bpy.types.Material:
        assert ortho_path.exists(), f"Falta ortofoto satelital: {ortho_path}"
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = get_bsdf(mat)
        assert bsdf is not None
        tc = nt.nodes.new("ShaderNodeTexCoord")

        t_sat = nt.nodes.new("ShaderNodeTexImage")
        t_sat.image = load_img_pbr(ortho_path, colorspace="sRGB")
        t_sat.extension = "EXTEND"
        nt.links.new(tc.outputs["UV"], t_sat.inputs["Vector"])

        # Calibración cromática sutil para empatar con iluminación diurna Filmic sin lavar el contraste
        hsv_s = nt.nodes.new("ShaderNodeHueSaturation")
        hsv_s.inputs["Saturation"].default_value = 0.96
        hsv_s.inputs["Value"].default_value = 0.88
        nt.links.new(t_sat.outputs["Color"], hsv_s.inputs["Color"])
        nt.links.new(hsv_s.outputs["Color"], bsdf.inputs["Base Color"])

        # Micro-normal y roughness 2K reales de terreno natural (aerial_grass_rock) para evitar aspecto de foto plana
        mp_d = nt.nodes.new("ShaderNodeMapping")
        mp_d.inputs["Scale"].default_value = (0.28, 0.28, 0.28)
        nt.links.new(tc.outputs["Object"], mp_d.inputs["Vector"])
        p_nor = find_pbr_map("aerial_grass_rock", "nor_gl")
        p_rgh = find_pbr_map("aerial_grass_rock", "rough")
        if p_nor is not None:
            t_n = nt.nodes.new("ShaderNodeTexImage")
            t_n.image = load_img_pbr(p_nor, colorspace="Non-Color")
            nt.links.new(mp_d.outputs["Vector"], t_n.inputs["Vector"])
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nm.inputs["Strength"].default_value = 0.55
            nt.links.new(t_n.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        if p_rgh is not None:
            t_r = nt.nodes.new("ShaderNodeTexImage")
            t_r.image = load_img_pbr(p_rgh, colorspace="Non-Color")
            nt.links.new(mp_d.outputs["Vector"], t_r.inputs["Vector"])
            mr_r = nt.nodes.new("ShaderNodeMath")
            mr_r.operation = "MULTIPLY_ADD"
            mr_r.use_clamp = True
            mr_r.inputs[1].default_value = 0.45
            mr_r.inputs[2].default_value = 0.50
            nt.links.new(t_r.outputs["Color"], mr_r.inputs[0])
            nt.links.new(mr_r.outputs["Value"], bsdf.inputs["Roughness"])
        else:
            bsdf.inputs["Roughness"].default_value = 0.90
        if "Specular" in bsdf.inputs:
            bsdf.inputs["Specular"].default_value = 0.16
        return mat

    mats["terreno_satelital_z18"] = build_satellite_terrain_mat("Terreno_Satelital_SVBC_Z18_4K", ORTHO_Z18_PATH)
    mats["terreno_satelital_z20"] = build_satellite_terrain_mat("Terreno_Satelital_Estac_Z20_4K", ORTHO_Z20_PATH)
    mats["horizonte_aeropuerto"] = mats["terreno_satelital_z18"]

    # Emblema 3D IUAC con mapas 2K reales de metal cepillado (metal_plate) + bancas y emisivos
    mats["plata_texto_3d"] = make_pbr_texset_mat(
        "Plata_Texto_IUAC_3D", "metal_plate", uv_scale=(2.0, 2.0, 2.0), use_object_coords=True,
        tint=(0.95, 0.97, 1.00), tint_mode="MULTIPLY", tint_fac=1.0, desaturate_diff=True,
        diff_contrast=(0.90, 1.04), normal_strength=0.22, rough_mult=0.45, rough_add=0.06, metallic_val=0.35, specular_val=0.62,
    )
    mats["iuac_arco_zafiro"] = make_pbr_texset_mat(
        "IUAC_Arco_Zafiro_Brillante", "metal_plate", uv_scale=(2.0, 2.0, 2.0), use_object_coords=True,
        tint=(0.015, 0.125, 0.48), tint_mode="MULTIPLY", tint_fac=1.0, desaturate_diff=True,
        diff_contrast=(0.88, 1.06), normal_strength=0.20, rough_mult=0.48, rough_add=0.06, metallic_val=0.28, specular_val=0.58, clearcoat=0.25,
    )
    mats["iuac_avion_acero"] = make_pbr_texset_mat(
        "IUAC_Avion_Acero_Claro", "metal_plate", uv_scale=(2.2, 2.2, 2.2), use_object_coords=True,
        tint=(0.56, 0.62, 0.72), tint_mode="MULTIPLY", tint_fac=1.0, desaturate_diff=True,
        diff_contrast=(0.88, 1.06), normal_strength=0.24, rough_mult=0.40, rough_add=0.04, metallic_val=0.84, specular_val=0.70,
    )
    mats["iuac_rojo_vivo"] = make_pbr_texset_mat(
        "IUAC_Rojo_Institucional_Vivo", "metal_plate", uv_scale=(2.0, 2.0, 2.0), use_object_coords=True,
        tint=(0.76, 0.022, 0.018), tint_mode="MULTIPLY", tint_fac=1.0, desaturate_diff=True,
        diff_contrast=(0.88, 1.06), normal_strength=0.20, rough_mult=0.42, rough_add=0.06, metallic_val=0.20, specular_val=0.58, clearcoat=0.25,
    )
    mats["iuac_dorado_vivo"] = make_pbr_texset_mat(
        "IUAC_Dorado_Arco_Vivo", "metal_plate", uv_scale=(2.0, 2.0, 2.0), use_object_coords=True,
        tint=(0.96, 0.68, 0.020), tint_mode="MULTIPLY", tint_fac=1.0, desaturate_diff=True,
        diff_contrast=(0.88, 1.06), normal_strength=0.20, rough_mult=0.44, rough_add=0.06, metallic_val=0.35, specular_val=0.60, clearcoat=0.20,
    )
    mats["azul_banca"] = make_pbr_texset_mat(
        "Azul_Banca_Aeropuerto", "metal_plate", uv_scale=(1.4, 1.4, 1.4), use_object_coords=True,
        tint=(0.025, 0.21, 0.58), tint_mode="MULTIPLY", tint_fac=1.0, desaturate_diff=True,
        diff_contrast=(0.86, 1.06), normal_strength=0.28, rough_mult=0.58, rough_add=0.06, metallic_val=0.28, clearcoat=0.20,
    )
    # Cerca metálica ciclón gris galvanizado (malla romboidal 45° con Alpha CLIP para todo perímetro)
    m_fence = bpy.data.materials.new("Cerca_Malla_Ciclon_Gris")
    m_fence.use_nodes = True
    m_fence.blend_method = "CLIP"
    nt_f = m_fence.node_tree
    bsdf_f = get_bsdf(m_fence)
    assert bsdf_f is not None
    bsdf_f.inputs["Base Color"].default_value = (0.44, 0.46, 0.48, 1.0)
    bsdf_f.inputs["Metallic"].default_value = 0.78
    bsdf_f.inputs["Roughness"].default_value = 0.34
    tc_f = nt_f.nodes.new("ShaderNodeTexCoord")
    sep_f = nt_f.nodes.new("ShaderNodeSeparateXYZ")
    nt_f.links.new(tc_f.outputs["Object"], sep_f.inputs["Vector"])
    add_xy = nt_f.nodes.new("ShaderNodeMath")
    add_xy.operation = "ADD"
    nt_f.links.new(sep_f.outputs["X"], add_xy.inputs[0])
    nt_f.links.new(sep_f.outputs["Y"], add_xy.inputs[1])
    comb_f = nt_f.nodes.new("ShaderNodeCombineXYZ")
    nt_f.links.new(add_xy.outputs["Value"], comb_f.inputs["X"])
    nt_f.links.new(sep_f.outputs["Z"], comb_f.inputs["Y"])
    mp_f = nt_f.nodes.new("ShaderNodeMapping")
    mp_f.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(45.0))
    mp_f.inputs["Scale"].default_value = (12.0, 12.0, 12.0)
    nt_f.links.new(comb_f.outputs["Vector"], mp_f.inputs["Vector"])
    brk_f = nt_f.nodes.new("ShaderNodeTexBrick")
    brk_f.offset = 0.0
    brk_f.inputs["Scale"].default_value = 1.0
    brk_f.inputs["Brick Width"].default_value = 0.85
    brk_f.inputs["Row Height"].default_value = 0.85
    brk_f.inputs["Mortar Size"].default_value = 0.16
    brk_f.inputs["Mortar Smooth"].default_value = 0.05
    brk_f.inputs["Color1"].default_value = (0.0, 0.0, 0.0, 1.0)
    brk_f.inputs["Color2"].default_value = (0.0, 0.0, 0.0, 1.0)
    brk_f.inputs["Mortar"].default_value = (1.0, 1.0, 1.0, 1.0)
    nt_f.links.new(mp_f.outputs["Vector"], brk_f.inputs["Vector"])
    nt_f.links.new(brk_f.outputs["Color"], bsdf_f.inputs["Alpha"])
    mats["cerca_malla_gris"] = m_fence
    mats["gris_reflejo_suave"] = make_pbr_mat(
        "Gris_Terminal_Reflejo_Suave", (0.48, 0.50, 0.52, 1.0), roughness=0.70, emission=(0.36, 0.38, 0.40, 1.0), emission_strength=0.45
    )
    mats["cortina_twr_clara"] = make_pbr_mat(
        "Cortina_Interior_TWR", (0.62, 0.65, 0.68, 1.0), roughness=0.78, specular=0.15
    )
    mats["led_techo_twr"] = make_pbr_mat(
        "LED_Techo_Cabina_TWR",
        (0.98, 0.97, 0.94, 1.0),
        roughness=0.20,
        emission=(1.0, 0.98, 0.93, 1.0),
        emission_strength=4.2,
    )
    mats["negro_interior"] = make_pbr_mat(
        "Respaldo_Interior_Oscuro", (0.020, 0.024, 0.032, 1.0), roughness=0.88, specular=0.10
    )
    mats["gris_interior_twr"] = make_pbr_mat(
        "Interior_Cabina_TWR_Gris", (0.14, 0.16, 0.19, 1.0), roughness=0.65
    )
    mats["pantalla_radar"] = make_pbr_mat(
        "Pantalla_Radar_ATC",
        (0.03, 0.16, 0.24, 1.0),
        roughness=0.18,
        emission=(0.06, 0.42, 0.58, 1.0),
        emission_strength=2.2,
    )
    mats["baliza_roja"] = make_pbr_mat(
        "Baliza_Obstruccion_Roja",
        (0.78, 0.008, 0.008, 1.0),
        roughness=0.12,
        emission=(1.0, 0.015, 0.008, 1.0),
        emission_strength=2.4,
    )
    mats["led_plafon"] = make_pbr_mat(
        "LED_Plafon_4000K",
        (0.96, 0.98, 1.0, 1.0),
        roughness=0.15,
        emission=(0.95, 0.97, 1.0, 1.0),
        emission_strength=6.5,
    )
    mats["tuberia_verde_azotea"] = make_pbr_mat(
        "Tuberia_PVC_Verde_Azotea", (0.06, 0.42, 0.14, 1.0), roughness=0.35, specular=0.45
    )
    mats["friso_gnb_vinotinto"] = make_pbr_mat(
        "Friso_GNB_Vinotinto", (0.28, 0.035, 0.055, 1.0), roughness=0.45, specular=0.35
    )
    mats["franja_gnb_verde"] = make_pbr_mat(
        "Franja_GNB_Verde", (0.04, 0.34, 0.12, 1.0), roughness=0.40
    )
    mats["murete_gris_terracota"] = make_pbr_mat(
        "Murete_Divisor_Gris_Oeste", (0.36, 0.38, 0.41, 1.0), roughness=0.72
    )

    # 3B. Materiales PBR procedurales fieles para Palmas Bismarckia nobilis (hoja plateada, seca y variante verde)
    def make_bismarckia_leaf_mat(
        name: str,
        col_a: tuple[float, float, float, float],
        col_b: tuple[float, float, float, float],
        roughness: float = 0.64,
        subsurface: float = 0.14,
        sub_col: tuple[float, float, float, float] = (0.38, 0.46, 0.34, 1.0),
    ) -> bpy.types.Material:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        bsdf = get_bsdf(m)
        assert bsdf is not None
        bsdf.inputs["Roughness"].default_value = roughness
        if "Specular" in bsdf.inputs:
            bsdf.inputs["Specular"].default_value = 0.25
        if subsurface > 0.0 and "Subsurface" in bsdf.inputs:
            bsdf.inputs["Subsurface"].default_value = subsurface
            if "Subsurface Color" in bsdf.inputs:
                bsdf.inputs["Subsurface Color"].default_value = sub_col
        tc = nt.nodes.new("ShaderNodeTexCoord")
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = 6.0
        ns.inputs["Detail"].default_value = 5.0
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.wave_type = "BANDS"
        wv.bands_direction = "X"
        wv.inputs["Scale"].default_value = 18.0
        wv.inputs["Distortion"].default_value = 1.8
        mx_f = nt.nodes.new("ShaderNodeMixRGB")
        mx_f.blend_type = "MIX"
        mx_f.inputs["Fac"].default_value = 0.28
        nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
        nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
        nt.links.new(ns.outputs["Fac"], mx_f.inputs["Color1"])
        nt.links.new(wv.outputs["Fac"], mx_f.inputs["Color2"])
        cr = nt.nodes.new("ShaderNodeValToRGB")
        cr.color_ramp.elements[0].position = 0.22
        cr.color_ramp.elements[0].color = col_a
        cr.color_ramp.elements[1].position = 0.78
        cr.color_ramp.elements[1].color = col_b
        nt.links.new(mx_f.outputs["Color"], cr.inputs["Fac"])
        nt.links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
        return m

    mats["bismarckia_hoja_plateada"] = make_bismarckia_leaf_mat(
        "Bismarckia_Hoja_Plateada_PBR",
        (0.26, 0.36, 0.32, 1.0),
        (0.52, 0.62, 0.57, 1.0),
        roughness=0.64,
        subsurface=0.14,
        sub_col=(0.38, 0.46, 0.34, 1.0),
    )
    mats["bismarckia_hoja_seca"] = make_bismarckia_leaf_mat(
        "Bismarckia_Hoja_Seca_PBR",
        (0.34, 0.24, 0.13, 1.0),
        (0.54, 0.42, 0.26, 1.0),
        roughness=0.86,
        subsurface=0.04,
        sub_col=(0.40, 0.30, 0.18, 1.0),
    )
    mats["bismarckia_peciolo"] = make_pbr_mat(
        "Bismarckia_Peciolo_PBR", (0.32, 0.36, 0.30, 1.0), roughness=0.72, specular=0.20
    )
    mats["bismarckia_hoja_verde"] = make_bismarckia_leaf_mat(
        "Bismarckia_Hoja_Verde_PBR",
        (0.06, 0.20, 0.03, 1.0),
        (0.17, 0.38, 0.08, 1.0),
        roughness=0.46,
        subsurface=0.16,
        sub_col=(0.14, 0.36, 0.08, 1.0),
    )

    # 4. Vidrios arquitectónicos realistas para exterior diurno en Cycles
    # 4A. Vidrio Templado Reflectivo Azul Oscuro (Torre de vidrio + Planta Alta + Ventanales)
    m_vazul = bpy.data.materials.new("Vidrio_Reflectivo_Azul_Oscuro")
    m_vazul.use_nodes = True
    nt = m_vazul.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    fres = nt.nodes.new("ShaderNodeFresnel")
    fres.inputs["IOR"].default_value = 1.62
    # Base refractiva/transparente azul marino-cian profunda
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = (0.05, 0.28, 0.52, 1.0)
    # Reflexión especular intensa cyan-cielo del vidrio reflectivo control solar (11.46.05 PM y Propuesta/1.png)
    gl = nt.nodes.new("ShaderNodeBsdfGlossy")
    gl.inputs["Color"].default_value = (0.30, 0.78, 1.00, 1.0)
    gl.inputs["Roughness"].default_value = 0.025
    # Asegurar reflectividad mínima aún a incidencia perpendicular (vidrio espejo arquitectónico)
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 1.0
    mr.inputs["To Min"].default_value = 0.56
    mr.inputs["To Max"].default_value = 0.94
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fres.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], mix.inputs["Fac"])
    nt.links.new(tr.outputs["BSDF"], mix.inputs[1])
    nt.links.new(gl.outputs["BSDF"], mix.inputs[2])
    # Vidrio unidireccional: desde el exterior conserva 100% aspecto espejo reflectivo,
    # para rayos de sombra (sol) y caras traseras (interior) deja pasar luz cian clara.
    lp = nt.nodes.new("ShaderNodeLightPath")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    m_max = nt.nodes.new("ShaderNodeMath")
    m_max.operation = "MAXIMUM"
    nt.links.new(lp.outputs["Is Shadow Ray"], m_max.inputs[0])
    nt.links.new(geo.outputs["Backfacing"], m_max.inputs[1])
    tr_in = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr_in.inputs["Color"].default_value = (0.36, 0.86, 1.0, 1.0)
    mix_ow = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(m_max.outputs["Value"], mix_ow.inputs["Fac"])
    nt.links.new(mix.outputs["Shader"], mix_ow.inputs[1])
    nt.links.new(tr_in.outputs["BSDF"], mix_ow.inputs[2])
    nt.links.new(mix_ow.outputs["Shader"], out.inputs["Surface"])
    mats["vidrio_azul"] = m_vazul

    # 4A2. Cara interior translúcida cian de los ventanales (P07, P20, Sala APP)
    m_vazul_in = bpy.data.materials.new("Vidrio_Azul_Interior_Translucido")
    m_vazul_in.use_nodes = True
    nti = m_vazul_in.node_tree
    nti.nodes.clear()
    out_i = nti.nodes.new("ShaderNodeOutputMaterial")
    fres_i = nti.nodes.new("ShaderNodeFresnel")
    fres_i.inputs["IOR"].default_value = 1.45
    mr_i = nti.nodes.new("ShaderNodeMapRange")
    mr_i.inputs["From Min"].default_value = 0.0
    mr_i.inputs["From Max"].default_value = 1.0
    mr_i.inputs["To Min"].default_value = 0.08
    mr_i.inputs["To Max"].default_value = 0.42
    tr_i = nti.nodes.new("ShaderNodeBsdfTransparent")
    tr_i.inputs["Color"].default_value = (0.24, 0.78, 0.98, 1.0)
    gl_i = nti.nodes.new("ShaderNodeBsdfGlossy")
    gl_i.inputs["Color"].default_value = (0.45, 0.88, 1.0, 1.0)
    gl_i.inputs["Roughness"].default_value = 0.04
    mix_i = nti.nodes.new("ShaderNodeMixShader")
    nti.links.new(fres_i.outputs["Fac"], mr_i.inputs["Value"])
    nti.links.new(mr_i.outputs["Result"], mix_i.inputs["Fac"])
    nti.links.new(tr_i.outputs["BSDF"], mix_i.inputs[1])
    nti.links.new(gl_i.outputs["BSDF"], mix_i.inputs[2])
    lp_i = nti.nodes.new("ShaderNodeLightPath")
    tr_sh = nti.nodes.new("ShaderNodeBsdfTransparent")
    tr_sh.inputs["Color"].default_value = (0.45, 0.90, 1.0, 1.0)
    mix_sh = nti.nodes.new("ShaderNodeMixShader")
    nti.links.new(lp_i.outputs["Is Shadow Ray"], mix_sh.inputs["Fac"])
    nti.links.new(mix_i.outputs["Shader"], mix_sh.inputs[1])
    nti.links.new(tr_sh.outputs["BSDF"], mix_sh.inputs[2])
    nti.links.new(mix_sh.outputs["Shader"], out_i.inputs["Surface"])
    mats["vidrio_azul_int"] = m_vazul_in

    # 4B. Vidrio oscuro ahumado azulado para loggias y accesos PB (ref_acceso_iuac_v2.png)
    m_vosc = m_vazul.copy()
    m_vosc.name = "Vidrio_Loggia_Oscuro_Reflectivo"
    for n in m_vosc.node_tree.nodes:
        if n.type == "BSDF_TRANSPARENT":
            n.inputs["Color"].default_value = (0.018, 0.055, 0.115, 1.0)
        elif n.type == "BSDF_GLOSSY":
            n.inputs["Color"].default_value = (0.42, 0.60, 0.78, 1.0)
            n.inputs["Roughness"].default_value = 0.04
        elif n.type == "MAP_RANGE":
            n.inputs["To Min"].default_value = 0.22
            n.inputs["To Max"].default_value = 0.80
    mats["vidrio_oscuro"] = m_vosc

    # 4B2. Vidrio verdoso oscuro para caseta GUARDIA (foto real 11.46.05 PM y Propuesta/1.png)
    m_vgr = m_vosc.copy()
    m_vgr.name = "Vidrio_Caseta_Guardia_Verde"
    for n in m_vgr.node_tree.nodes:
        if n.type == "BSDF_TRANSPARENT":
            n.inputs["Color"].default_value = (0.014, 0.115, 0.088, 1.0)
        elif n.type == "BSDF_GLOSSY":
            n.inputs["Color"].default_value = (0.28, 0.56, 0.48, 1.0)
            n.inputs["Roughness"].default_value = 0.05
    mats["vidrio_verde_guardia"] = m_vgr

    # 4C. Vidrio ATC de Cabina TWR (claro/levemente tintado para ver interior de consola)
    m_vtwr = bpy.data.materials.new("Vidrio_ATC_Cabina_TWR")
    m_vtwr.use_nodes = True
    nt_t = m_vtwr.node_tree
    nt_t.nodes.clear()
    out_t = nt_t.nodes.new("ShaderNodeOutputMaterial")
    fres_t = nt_t.nodes.new("ShaderNodeFresnel")
    fres_t.inputs["IOR"].default_value = 1.52
    tr_t = nt_t.nodes.new("ShaderNodeBsdfTransparent")
    tr_t.inputs["Color"].default_value = (0.76, 0.84, 0.88, 1.0)
    gl_t = nt_t.nodes.new("ShaderNodeBsdfGlossy")
    gl_t.inputs["Color"].default_value = (0.88, 0.94, 0.98, 1.0)
    gl_t.inputs["Roughness"].default_value = 0.025
    mix_t = nt_t.nodes.new("ShaderNodeMixShader")
    mr_t = nt_t.nodes.new("ShaderNodeMapRange")
    mr_t.inputs["To Min"].default_value = 0.05
    mr_t.inputs["To Max"].default_value = 0.34
    nt_t.links.new(fres_t.outputs["Fac"], mr_t.inputs["Value"])
    nt_t.links.new(mr_t.outputs["Result"], mix_t.inputs["Fac"])
    nt_t.links.new(tr_t.outputs["BSDF"], mix_t.inputs[1])
    nt_t.links.new(gl_t.outputs["BSDF"], mix_t.inputs[2])
    nt_t.links.new(mix_t.outputs["Shader"], out_t.inputs["Surface"])
    mats["vidrio_twr"] = m_vtwr

    # 5. Texturas institucionales 4K/2K
    mats["faldon_baer_tex"] = make_image_mat(
        "Faldon_BAER_Frontal_4K", TEX_FACHADA / "faldon_baer_frontal_4k.png", roughness=0.35, metallic=0.08
    )
    mats["faldon_baer_lateral_tex"] = make_image_mat(
        "Faldon_BAER_Lateral_4K", TEX_FACHADA / "faldon_baer_lateral_4k.png", roughness=0.35, metallic=0.08
    )
    mats["letrero_guardia_tex"] = make_image_mat(
        "Letrero_GUARDIA_2K", TEX_FACHADA / "letrero_guardia_2k.png", roughness=0.45
    )
    mats["puerta_logos_tex"] = make_image_mat(
        "Puerta_Logos_INAC_IUAC",
        TEX_FACHADA / "puerta_logos_inac_iuac_2k.png",
        roughness=0.25,
        use_alpha=True,
    )
    mats["valla_tricolor_tex"] = make_image_mat(
        "Valla_Tricolor_Azotea", TEX_FACHADA / "valla_tricolor_azotea_2k.png", roughness=0.48
    )
    mats["fascia_industrial_izq_tex"] = make_image_mat(
        "Fascia_Industrial_Izq", TEX_FACHADA / "fascia_industrial_izq_2k.png", roughness=0.55
    )
    mats["bandera_vzla"] = make_image_mat(
        "Bandera_Venezuela_Tela", TEX_FACHADA / "bandera_venezuela_2k.png", roughness=0.72
    )
    mats["bandera_inac"] = make_image_mat(
        "Bandera_INAC_Tela", TEX_FACHADA / "bandera_inac_2k.png", roughness=0.72
    )
    for fkey in ("bandera_vzla", "bandera_inac"):
        bsdf_fl = get_bsdf(mats[fkey])
        if bsdf_fl is not None:
            if "Sheen" in bsdf_fl.inputs:
                bsdf_fl.inputs["Sheen"].default_value = 0.35
            if "Subsurface" in bsdf_fl.inputs:
                bsdf_fl.inputs["Subsurface"].default_value = 0.08

    m_pma = bpy.data.materials.new(name="Puerta_Metalica_Azul_PBR")
    m_pma.use_nodes = True
    bsdf_pma = get_bsdf(m_pma)
    if bsdf_pma is not None:
        bsdf_pma.inputs["Base Color"].default_value = (0.016, 0.088, 0.29, 1.0)
        bsdf_pma.inputs["Metallic"].default_value = 0.72
        bsdf_pma.inputs["Roughness"].default_value = 0.28
        if "Specular" in bsdf_pma.inputs:
            bsdf_pma.inputs["Specular"].default_value = 0.55
        nt_pma = m_pma.node_tree
        ns_pma = nt_pma.nodes.new("ShaderNodeTexNoise")
        ns_pma.inputs["Scale"].default_value = 45.0
        ns_pma.inputs["Detail"].default_value = 4.0
        bmp_pma = nt_pma.nodes.new("ShaderNodeBump")
        bmp_pma.inputs["Strength"].default_value = 0.025
        bmp_pma.inputs["Distance"].default_value = 0.002
        nt_pma.links.new(ns_pma.outputs["Fac"], bmp_pma.inputs["Height"])
        nt_pma.links.new(bmp_pma.inputs["Normal"].links[0].from_socket if False else bmp_pma.outputs["Normal"], bsdf_pma.inputs["Normal"])
    mats["puerta_metalica_azul"] = m_pma

    return mats


# =============================================================================
# CARGA DE PLANTILLAS BLENDERKIT / POLY HAVEN Y EMBLEMA 3D IUAC
# =============================================================================
def load_template(
    key: str,
    path: Path,
    fmt: str,
    exclude_substrings: tuple[str, ...] = ("boolean", "pared_blanca", "backdrop", "studio"),
    exclude_material_substrings: tuple[str, ...] = (),
    include_object_names: tuple[str, ...] | None = None,
    base_center_z_band: float | None = None,
) -> tuple[bpy.types.Collection, Vector, Vector, Vector]:
    tpl_col = make_col(f"_Tpl_{key}", link_to_scene=False)
    ap = str(path.resolve())
    assert path.exists(), f"No existe modelo {ap}"

    raw_objs: list[bpy.types.Object] = []
    if fmt == "blend":
        with bpy.data.libraries.load(ap, link=False) as (df, dt):
            dt.objects = list(df.objects)
        raw_objs = [o for o in dt.objects if o is not None]
    else:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=ap)
        raw_objs = [o for o in bpy.data.objects if o not in before]

    imported: list[bpy.types.Object] = []
    inc_set = {n.lower() for n in include_object_names} if include_object_names else None
    for o in raw_objs:
        drop = False
        if o.type in {"CAMERA", "LIGHT"}:
            drop = True
        elif any(sub in o.name.lower() for sub in exclude_substrings):
            drop = True
        elif inc_set is not None and o.type == "MESH" and o.name.lower() not in inc_set:
            drop = True
        elif exclude_material_substrings and o.type == "MESH" and o.data:
            mnames = " ".join((m.name.lower() if m else "") for m in o.data.materials)
            if any(sub in mnames for sub in exclude_material_substrings):
                drop = True

        if drop:
            if o.name in bpy.data.objects:
                bpy.data.objects.remove(o, do_unlink=True)
            continue
        for c in list(o.users_collection):
            c.objects.unlink(o)
        tpl_col.objects.link(o)
        imported.append(o)

    for o in imported:
        o.lock_location = (False, False, False)
        o.lock_rotation = (False, False, False)
        o.lock_scale = (False, False, False)
        if o.type == "MESH" and o.data:
            o.data.use_auto_smooth = True
            o.data.auto_smooth_angle = math.radians(35.0)
            for m in o.data.materials:
                if m is None:
                    continue
                m.use_backface_culling = False
                if m.use_nodes:
                    bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                    if bsdf and bsdf.inputs["Alpha"].is_linked:
                        m.blend_method = "HASHED"
                        m.shadow_method = "HASHED"

    bpy.context.scene.collection.children.link(tpl_col)
    bpy.context.view_layer.update()
    pts: list[Vector] = []
    for o in imported:
        if o.type == "MESH" and o.data and o.data.vertices:
            mw = o.matrix_world
            pts.extend(mw @ v.co for v in o.data.vertices)
    bpy.context.scene.collection.children.unlink(tpl_col)
    assert pts, f"Plantilla {key} sin vértices"

    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    if base_center_z_band is not None:
        base_pts = [p for p in pts if p.z <= mn.z + base_center_z_band]
        if base_pts:
            anchor = Vector((
                0.5 * (min(p.x for p in base_pts) + max(p.x for p in base_pts)),
                0.5 * (min(p.y for p in base_pts) + max(p.y for p in base_pts)),
                mn.z,
            ))
        else:
            anchor = Vector((0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), mn.z))
    else:
        anchor = Vector((0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), mn.z))
    return tpl_col, mn, mx, anchor


def clone_template_with_tint(
    src_tpl: tuple[bpy.types.Collection, Vector, Vector, Vector],
    new_key: str,
    tint_rgb: tuple[float, float, float],
    match_mat_substrings: tuple[str, ...] | None = None,
    exclude_mat_substrings: tuple[str, ...] = ("bark", "trunk", "stem", "kora", "stonka", "wood", "metal", "glass", "rubber", "tire", "wheel", "light", "chrome", "interior", "plastic"),
    blend_type: str = "MIX",
    blend_fac: float = 0.55,
    sat_mult: float = 1.0,
    val_mult: float = 1.0,
    car_paint_mode: bool = False,
) -> tuple[bpy.types.Collection, Vector, Vector, Vector]:
    """Clona una plantilla compartiendo la geometría de malla (0 MB extra) y tiñendo materiales por slot de objeto."""
    src_col, mn, mx, anchor = src_tpl
    dst_col = make_col(f"_Tpl_{new_key}", link_to_scene=False)
    obj_map: dict[bpy.types.Object, bpy.types.Object] = {}
    mat_cache: dict[bpy.types.Material, bpy.types.Material] = {}

    for o in src_col.objects:
        o_new = o.copy()
        o_new.name = f"{new_key}_{o.name}"
        dst_col.objects.link(o_new)
        obj_map[o] = o_new

    for o_old, o_new in obj_map.items():
        if o_old.parent in obj_map:
            o_new.parent = obj_map[o_old.parent]
            o_new.matrix_parent_inverse = o_old.matrix_parent_inverse.copy()

    for o_new in obj_map.values():
        if o_new.type != "MESH" or not o_new.data:
            continue
        for idx_s, slot in enumerate(o_new.material_slots):
            m_orig = slot.material
            if m_orig is None:
                continue
            mn_l = m_orig.name.lower()
            if match_mat_substrings is not None:
                if not any(s in mn_l for s in match_mat_substrings):
                    continue
            else:
                if any(s in mn_l for s in exclude_mat_substrings):
                    continue

            if m_orig not in mat_cache:
                m_dup = m_orig.copy()
                m_dup.name = f"{m_orig.name}_{new_key}"
                if m_dup.use_nodes and m_dup.node_tree:
                    nt = m_dup.node_tree
                    if car_paint_mode:
                        nt.nodes.clear()
                        out_cp = nt.nodes.new("ShaderNodeOutputMaterial")
                        bsdf_cp = nt.nodes.new("ShaderNodeBsdfPrincipled")
                        bsdf_cp.inputs["Base Color"].default_value = (*tint_rgb, 1.0)
                        bsdf_cp.inputs["Metallic"].default_value = 0.58 if max(tint_rgb) < 0.75 else 0.12
                        bsdf_cp.inputs["Roughness"].default_value = 0.16
                        if "Clearcoat" in bsdf_cp.inputs:
                            bsdf_cp.inputs["Clearcoat"].default_value = 1.0
                        if "Clearcoat Roughness" in bsdf_cp.inputs:
                            bsdf_cp.inputs["Clearcoat Roughness"].default_value = 0.04
                        nt.links.new(bsdf_cp.outputs["BSDF"], out_cp.inputs["Surface"])
                    else:
                        bsdf = get_bsdf(m_dup)
                        if bsdf is not None:
                            bc = bsdf.inputs["Base Color"]
                            if bc.is_linked:
                                src_sock = bc.links[0].from_socket
                                nt.links.remove(bc.links[0])
                                hsv = nt.nodes.new("ShaderNodeHueSaturation")
                                hsv.inputs["Saturation"].default_value = sat_mult
                                hsv.inputs["Value"].default_value = val_mult
                                nt.links.new(src_sock, hsv.inputs["Color"])
                                mx_c = nt.nodes.new("ShaderNodeMixRGB")
                                mx_c.blend_type = blend_type
                                mx_c.inputs["Fac"].default_value = blend_fac
                                nt.links.new(hsv.outputs["Color"], mx_c.inputs["Color1"])
                                mx_c.inputs["Color2"].default_value = (*tint_rgb, 1.0)
                                nt.links.new(mx_c.outputs["Color"], bc)
                            else:
                                bc.default_value = (*tint_rgb, 1.0)
                mat_cache[m_orig] = m_dup

            slot.link = "OBJECT"
            slot.material = mat_cache[m_orig]

    return dst_col, mn, mx, anchor


def build_bismarckia_crown_template(
    key: str,
    mats: dict[str, bpy.types.Material],
    is_silver: bool = True,
    seed: int = 1,
    include_dry_skirt: bool = True,
) -> tuple[bpy.types.Collection, Vector, Vector, Vector]:
    """
    Construye una plantilla botánica 3D fiel de Palma Bismarckia nobilis (y variante abanico verde):
      - Cogollo fibroso central
      - 29 frondas costapalmadas plisadas en V (22 segmentos en estrella radial con puntas agudas)
      - Faldón basal opcional de 6 frondas secas pajizas colgantes
    """
    import random

    rng = random.Random(seed)
    tpl_col = make_col(f"_Tpl_{key}", link_to_scene=False)
    m_leaf = mats["bismarckia_hoja_plateada"] if is_silver else mats["bismarckia_hoja_verde"]
    m_pet = mats["bismarckia_peciolo"]
    m_dry = mats["bismarckia_hoja_seca"]

    bm_hub = bmesh.new()
    bmesh.ops.create_icosphere(
        bm_hub,
        subdivisions=2,
        radius=0.28,
        matrix=Matrix.Translation((0.0, 0.0, 0.02)) @ Matrix.Diagonal((1.0, 1.0, 1.25, 1.0)),
    )
    finalize_bm(bm_hub, f"{key}_Cogollo", mats["tronco_palma_pbr"], tpl_col, smooth=True, tile_size=0.4)

    bm_pet = bmesh.new()
    bm_leaf = bmesh.new()
    bm_dry = bmesh.new()

    def add_costapalmate_frond(
        bm_target_leaf: bmesh.types.BMesh,
        az_deg: float,
        pitch_deg: float,
        pet_len: float,
        fan_r: float,
        n_segs: int = 22,
        fan_span_deg: float = 310.0,
        pleat_amp: float = 0.048,
        tip_droop: float = 0.14,
        tilt_out_deg: float = 32.0,
        arch_drop: float = 0.18,
    ) -> None:
        az = math.radians(az_deg)
        pt = math.radians(pitch_deg)
        dir_horiz = Vector((math.cos(az), math.sin(az), 0.0))
        side_dir = Vector((-math.sin(az), math.cos(az), 0.0))
        base_dir = (dir_horiz * math.cos(pt) + Vector((0.0, 0.0, math.sin(pt)))).normalized()

        # Peciolo curvo en 4 tramos hasta la hástula
        pet_pts = []
        for s_i in range(5):
            t = s_i / 4.0
            p = base_dir * (pet_len * t) + Vector((0.0, 0.0, -arch_drop * (t ** 2)))
            pet_pts.append(p)
        for s_i in range(4):
            ra = 0.036 * (1.0 - 0.50 * (s_i / 4.0))
            rb = 0.036 * (1.0 - 0.50 * ((s_i + 1) / 4.0))
            add_cyl_bm(bm_pet, pet_pts[s_i], pet_pts[s_i + 1], ra, rb, segs=6)

        p_hast = pet_pts[-1]
        tang = (pet_pts[-1] - pet_pts[-2]).normalized()
        up_f = tang.cross(side_dir).normalized()
        # Plano del abanico inclinado hacia afuera para lucir las estrellas plisadas tanto en vista aérea como lateral
        fan_fwd = (tang * math.cos(math.radians(tilt_out_deg)) - up_f * math.sin(math.radians(tilt_out_deg))).normalized()
        fan_nrm = side_dir.cross(fan_fwd).normalized()

        n_rays = 2 * n_segs + 1
        half_span = math.radians(fan_span_deg * 0.5)
        r_mid = 0.52 * fan_r

        v_hub = bm_target_leaf.verts.new(p_hast)
        mid_verts = []
        tip_verts = []
        for j in range(n_rays):
            u = j / (n_rays - 1)
            th = -half_span + u * 2.0 * half_span
            r_dir = (fan_fwd * math.cos(th) + side_dir * math.sin(th)).normalized()
            is_ridge = (j % 2 == 0)
            pleat = pleat_amp if is_ridge else -pleat_amp
            # Ligero ahuecamiento costapalmado y caída en bordes
            cup = -0.10 * fan_r * (math.sin(th) ** 2)
            p_m = p_hast + r_dir * r_mid + fan_nrm * (pleat + cup) + Vector((0.0, 0.0, -0.04 * (abs(th) / math.pi)))
            mid_verts.append(bm_target_leaf.verts.new(p_m))
            if is_ridge:
                tip_verts.append(None)
            else:
                # Cada segmento par/valle tiene una punta afilada propia en r = fan_r
                p_t = (
                    p_hast
                    + r_dir * (fan_r * (0.94 + 0.08 * math.cos(th * 0.5)))
                    + fan_nrm * (cup * 1.45 + pleat * 0.35)
                    + Vector((0.0, 0.0, -tip_droop * (0.65 + 0.45 * abs(math.sin(th)))))
                )
                tip_verts.append(bm_target_leaf.verts.new(p_t))

        # Disco interno continuo plisado en acordeón (0..0.52 R)
        for j in range(n_rays - 1):
            bm_target_leaf.faces.new((v_hub, mid_verts[j], mid_verts[j + 1]))

        # Puntas agudas de lanza plisadas en V (0.52 R .. 1.00 R)
        for k in range(n_segs):
            j_l = 2 * k
            j_v = 2 * k + 1
            j_r = 2 * k + 2
            vt = tip_verts[j_v]
            bm_target_leaf.faces.new((mid_verts[j_l], vt, mid_verts[j_v]))
            bm_target_leaf.faces.new((mid_verts[j_v], vt, mid_verts[j_r]))

    tiers = [
        (5, 62.0, 78.0, 1.08, 1.24, 0.72, 0.84, 24.0, 0.08),
        (8, 32.0, 52.0, 1.20, 1.42, 0.80, 0.94, 30.0, 0.14),
        (9, 4.0, 24.0, 1.26, 1.48, 0.84, 0.96, 36.0, 0.18),
        (7, -24.0, -4.0, 1.12, 1.36, 0.78, 0.90, 42.0, 0.24),
    ]
    idx_g = 0
    phase0 = rng.uniform(0.0, 360.0)
    for cnt, p_lo, p_hi, pl_lo, pl_hi, fr_lo, fr_hi, t_out, adrop in tiers:
        for _ in range(cnt):
            az = phase0 + idx_g * 137.508 + rng.uniform(-7.0, 7.0)
            pitch = rng.uniform(p_lo, p_hi)
            plen = rng.uniform(pl_lo, pl_hi)
            frad = rng.uniform(fr_lo, fr_hi)
            add_costapalmate_frond(
                bm_leaf,
                az_deg=az,
                pitch_deg=pitch,
                pet_len=plen,
                fan_r=frad,
                n_segs=22,
                fan_span_deg=310.0,
                pleat_amp=0.048,
                tip_droop=0.14 + 0.06 * rng.random(),
                tilt_out_deg=t_out,
                arch_drop=adrop,
            )
            idx_g += 1

    if include_dry_skirt:
        for k_d in range(6):
            az_d = phase0 + k_d * 60.0 + rng.uniform(-14.0, 14.0)
            add_costapalmate_frond(
                bm_dry,
                az_deg=az_d,
                pitch_deg=rng.uniform(-74.0, -56.0),
                pet_len=rng.uniform(0.58, 0.84),
                fan_r=rng.uniform(0.58, 0.72),
                n_segs=16,
                fan_span_deg=235.0,
                pleat_amp=0.042,
                tip_droop=0.28,
                tilt_out_deg=55.0,
                arch_drop=0.26,
            )

    finalize_bm(bm_pet, f"{key}_Peciolos", m_pet, tpl_col, smooth=True, tile_size=0.4)
    finalize_bm(bm_leaf, f"{key}_Frondas", m_leaf, tpl_col, smooth=False, tile_size=0.5)
    if include_dry_skirt and len(bm_dry.verts) > 0:
        finalize_bm(bm_dry, f"{key}_Frondas_Secas", m_dry, tpl_col, smooth=False, tile_size=0.5)
    else:
        bm_dry.free()

    bpy.context.scene.collection.children.link(tpl_col)
    bpy.context.view_layer.update()
    pts = []
    for o in tpl_col.objects:
        if o.type == "MESH" and o.data and o.data.vertices:
            pts.extend(o.matrix_world @ v.co for v in o.data.vertices)
    bpy.context.scene.collection.children.unlink(tpl_col)
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return tpl_col, mn, mx, Vector((0.0, 0.0, 0.0))


def spawn_bismarckia_palm_3d(
    col: bpy.types.Collection,
    name: str,
    cx: float,
    cy: float,
    z0: float,
    mats: dict[str, bpy.types.Material],
    tpl_fan_crown: tuple[bpy.types.Collection, Vector, Vector, Vector] | list[tuple[bpy.types.Collection, Vector, Vector, Vector]],
    trunk_h: float = 3.0,
    crown_h: float = 3.6,
    seed: int = 1,
) -> None:
    """
    Palma Bismarckia nobilis fotorrealista con tronco fibroso anillado PBR 2K
    y copa botánica de abanicos costapalmados plisados en estrella radial.
    """
    if trunk_h > 0.20:
        bm_t = bmesh.new()
        n_t = max(8, int(trunk_h * 4.5))
        r_base = max(0.22, min(0.32, 0.20 + trunk_h * 0.032))
        for k in range(n_t):
            za = z0 + trunk_h * (k / n_t)
            zb = z0 + trunk_h * ((k + 1) / n_t)
            flare = 1.22 if k == 0 else (1.09 if k == 1 else 1.0)
            ring = 1.045 if k % 2 == 0 else 0.962
            ra = r_base * (1.0 - 0.22 * (k / n_t)) * flare * ring
            rb = r_base * (1.0 - 0.22 * ((k + 1) / n_t)) * (1.0 if k > 0 else 1.09) * (0.962 if k % 2 == 0 else 1.045)
            add_cyl_bm(bm_t, Vector((cx, cy, za)), Vector((cx, cy, zb)), ra, rb, segs=16)
        finalize_bm(bm_t, f"{name}_Tronco_PBR", mats["tronco_palma_pbr"], col, smooth=True, tile_size=0.6)

    if isinstance(tpl_fan_crown, list):
        tpl_chosen = tpl_fan_crown[abs(seed) % len(tpl_fan_crown)]
    else:
        tpl_chosen = tpl_fan_crown

    sc = crown_h / 3.60
    z_crown = z0 + max(0.15, trunk_h)
    tilt_x = ((seed * 17) % 7) - 3.0
    tilt_y = ((seed * 23) % 7) - 3.0
    spawn_instance(
        f"{name}_Copa",
        tpl_chosen,
        col,
        pos=(cx, cy, z_crown),
        rot_deg=(tilt_x, tilt_y, (seed * 73.0) % 360.0),
        scale=(sc, sc, sc),
    )


def spawn_instance(
    name: str,
    tpl: tuple[bpy.types.Collection, Vector, Vector, Vector],
    target_col: bpy.types.Collection,
    pos: tuple[float, float, float],
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: float | tuple[float, float, float] = 1.0,
) -> bpy.types.Object:
    tpl_col, mn, mx, anchor = tpl
    inst = bpy.data.objects.new(name, None)
    inst.instance_type = "COLLECTION"
    inst.instance_collection = tpl_col
    target_col.objects.link(inst)

    if isinstance(scale, (int, float)):
        sx = sy = sz = float(scale)
    else:
        sx, sy, sz = scale

    rot_m = Euler(
        (math.radians(rot_deg[0]), math.radians(rot_deg[1]), math.radians(rot_deg[2])), "XYZ"
    ).to_matrix().to_4x4()
    scale_m = Matrix.Diagonal((sx, sy, sz, 1.0))
    offset_world = (rot_m @ scale_m) @ anchor
    loc = Vector(pos) - Vector((offset_world.x, offset_world.y, offset_world.z))
    inst.matrix_world = Matrix.Translation(loc) @ rot_m @ scale_m
    return inst


def import_iuac_3d_logo(dst_col: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """Importa Logo_IUAC_3D desde escenas/assets/models/logos/logo_iuac_3d.blend, convierte subtítulos a plata brillante y añade líneas 3 y 4."""
    assert LOGO_IUAC_BLEND.exists(), f"No se encontró {LOGO_IUAC_BLEND}"
    with bpy.data.libraries.load(str(LOGO_IUAC_BLEND), link=False) as (df, dt):
        assert "Logo_IUAC_3D" in df.collections, f"Falta colección Logo_IUAC_3D en {LOGO_IUAC_BLEND}"
        dt.collections = ["Logo_IUAC_3D"]

    imp_col = dt.collections[0]
    root_obj = None
    meshes = []
    for o in list(imp_col.objects):
        dst_col.objects.link(o)
        imp_col.objects.unlink(o)
        if o.type == "EMPTY" and o.name.startswith("Logo_IUAC_Root"):
            root_obj = o
        elif o.type == "MESH":
            meshes.append(o)
    bpy.data.collections.remove(imp_col)
    assert root_obj is not None, "No se encontró Logo_IUAC_Root en logo_iuac_3d.blend"

    # Reasignar materiales contrastantes y espesor real 3D a subtítulos, estrellas, arco azul y avión origami (Propuesta/2.png)
    m_silver = mats["plata_texto_3d"]
    sub_meshes = []
    for m in meshes:
        nm = m.name.lower()
        if "subtitulo" in nm:
            m.data.materials.clear()
            m.data.materials.append(m_silver)
            # Despegar ligeramente a la derecha de la punta del arco y engrosar en Y (~3 cm) para sombra 3D nítida
            for v in m.data.vertices:
                v.co.x += 0.085
                v.co.y *= 2.4
            m.data.update()
            sub_meshes.append(m)
        elif "arco_azul" in nm:
            m.data.materials.clear()
            m.data.materials.append(mats["iuac_arco_zafiro"])
        elif "arco_dorado" in nm:
            m.data.materials.clear()
            m.data.materials.append(mats["iuac_dorado_vivo"])
        elif "letra_" in nm or "arco_rojo" in nm:
            m.data.materials.clear()
            m.data.materials.append(mats["iuac_rojo_vivo"])
        elif "estrella" in nm:
            m.data.materials.clear()
            m.data.materials.append(m_silver)
            for v in m.data.vertices:
                v.co.y -= 0.004
            m.data.update()
        elif "avion" in nm:
            m.data.materials.clear()
            m.data.materials.append(mats["iuac_avion_acero"])

    bpy.context.view_layer.update()
    pts = []
    for m in meshes:
        mn, mx = world_bbox(m)
        pts.extend([mn, mx])
    cur_h = max(p.z for p in pts) - min(p.z for p in pts)
    cur_cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
    cur_cz = 0.5 * (min(p.z for p in pts) + max(p.z for p in pts))
    cur_ymax = max(p.y for p in pts)

    # Agregar líneas 3 ("May. (Av) Miguel Rodríguez") y 4 ("Núcleo Oriente") en 3D biselado grueso bajo Línea 2
    if sub_meshes:
        sub_pts = []
        for sm in sub_meshes:
            mn, mx = world_bbox(sm)
            sub_pts.extend([mn, mx])
        sub_cx = 0.5 * (min(p.x for p in sub_pts) + max(p.x for p in sub_pts))
        sub_zmin = min(p.z for p in sub_pts)
        sub_ymax = max(p.y for p in sub_pts)
        font_bd = Path(r"C:\Windows\Fonts\arialbd.ttf")
        font_nb = Path(r"C:\Windows\Fonts\ARIALNB.TTF")
        bfont_nb = bpy.data.fonts.load(str(font_nb), check_existing=True) if font_nb.exists() else None
        bfont_bd = bpy.data.fonts.load(str(font_bd), check_existing=True) if font_bd.exists() else None

        extra_lines = [
            ("IUAC_Subtitulo_Linea3", '"May. (Av) Miguel Rodríguez"', sub_zmin - 0.152, 0.132, bfont_nb or bfont_bd),
            ("IUAC_Subtitulo_Linea4", "Núcleo Oriente", sub_zmin - 0.312, 0.172, bfont_bd or bfont_nb),
        ]
        for lname, ltxt, lz, lsize, bf in extra_lines:
            fc = bpy.data.curves.new(lname, type="FONT")
            fc.body = ltxt
            fc.size = lsize
            fc.align_x = "CENTER"
            fc.align_y = "CENTER"
            fc.extrude = 0.018
            fc.bevel_depth = 0.0018
            fc.bevel_resolution = 2
            if bf is not None:
                fc.font = bf
            fo = bpy.data.objects.new(lname, fc)
            dst_col.objects.link(fo)
            # Centrado en sub_ymax - 0.018 para que el dorso quede a ras (sub_ymax) y sobresalga -0.036 hacia -Y
            fo.location = (sub_cx, sub_ymax - 0.018, lz)
            fo.rotation_euler = (math.radians(90.0), 0.0, 0.0)
            bpy.context.view_layer.update()
            # Convertir a malla limpia para empaquetado/validación uniforme
            deps = bpy.context.evaluated_depsgraph_get()
            me_txt = bpy.data.meshes.new_from_object(fo.evaluated_get(deps))
            me_txt.name = lname
            me_txt.materials.append(m_silver)
            mo = bpy.data.objects.new(lname, me_txt)
            mo.matrix_world = fo.matrix_world.copy()
            dst_col.objects.link(mo)
            dst_col.objects.unlink(fo)
            bpy.data.objects.remove(fo, do_unlink=True)
            bpy.data.curves.remove(fc, do_unlink=True)
            mo.parent = root_obj
            meshes.append(mo)

    bpy.context.view_layer.update()
    pts = []
    for m in meshes:
        mn, mx = world_bbox(m)
        pts.extend([mn, mx])
    cur_h = max(p.z for p in pts) - min(p.z for p in pts)
    cur_cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
    cur_cz = 0.5 * (min(p.z for p in pts) + max(p.z for p in pts))
    cur_ymax = max(p.y for p in pts)

    # Escala uniforme para que emblema + 4 subtítulos llenen el 90% del friso (Z = 2.85..4.45, fiel a Propuesta/2.png)
    target_h = 1.44
    s = target_h / max(cur_h, 0.1)
    root_obj.rotation_euler = (0.0, 0.0, 0.0)
    root_obj.scale = (s, s, s)
    root_obj.location = (
        8.60 - cur_cx * s,
        -0.004 - cur_ymax * s,
        3.65 - cur_cz * s,
    )
    bpy.context.view_layer.update()
    return root_obj


# =============================================================================
# SECTOR 1: ALA DERECHA IUAC (PLANTA BAJA RAO + ACCESO RENOVADO + BAÑO NORTE)
# =============================================================================
def build_flag_and_pole(
    col: bpy.types.Collection,
    name: str,
    x: float,
    y: float,
    mat_flag: bpy.types.Material,
    mats: dict[str, bpy.types.Material],
    wind_dir: float = 1.0,
) -> None:
    """Pedestal troncocónico blanco + asta de aluminio con remate + bandera ondeada 3D."""
    # Pedestal troncocónico cuadrado (0.42 m en base -> 0.28 m en tope, Z = 0.00..0.44 m)
    bm_p = bmesh.new()
    b0, b1 = 0.21, 0.14
    z0, z1 = 0.00, 0.44
    vb = [
        bm_p.verts.new((x - b0, y - b0, z0)),
        bm_p.verts.new((x + b0, y - b0, z0)),
        bm_p.verts.new((x + b0, y + b0, z0)),
        bm_p.verts.new((x - b0, y + b0, z0)),
    ]
    vt = [
        bm_p.verts.new((x - b1, y - b1, z1)),
        bm_p.verts.new((x + b1, y - b1, z1)),
        bm_p.verts.new((x + b1, y + b1, z1)),
        bm_p.verts.new((x - b1, y + b1, z1)),
    ]
    bm_p.faces.new(list(reversed(vb)))
    bm_p.faces.new(vt)
    for i in range(4):
        j = (i + 1) % 4
        bm_p.faces.new((vb[i], vb[j], vt[j], vt[i]))
    finalize_bm(bm_p, f"{name}_Pedestal", mats["blanco_columna"], col, tile_size=0.5)

    # Asta cilíndrica + bola superior en Z = 3.47 m (fiel a Propuesta/2.png: a la altura de la base de IUAC) + 2 abrazaderas
    bm_a = bmesh.new()
    add_cyl_bm(bm_a, Vector((x, y, z1)), Vector((x, y, 3.43)), 0.034, 0.025, segs=18)
    bmesh.ops.create_uvsphere(
        bm_a, u_segments=16, v_segments=10, radius=0.052, matrix=Matrix.Translation((x, y, 3.47))
    )
    for z_ring in (2.52, 3.35):
        add_cyl_bm(bm_a, Vector((x, y, z_ring - 0.018)), Vector((x, y, z_ring + 0.018)), 0.036, 0.036, segs=14)
    finalize_bm(bm_a, f"{name}_Asta", mats["aluminio_plata"], col, smooth=True, tile_size=0.5)

    # Paño de bandera con caída diagonal natural de brisa suave (Z = 2.50..3.36 m, solapando mitad friso / mitad ventanal)
    nx, nz = 28, 14
    fw, fh = 1.36, 0.86
    z_bot = 2.50
    bm_f = bmesh.new()
    uv_layer = bm_f.loops.layers.uv.new("UVMap")
    grid = []
    for iz in range(nz + 1):
        row = []
        vz = iz / nz
        z = z_bot + vz * fh
        for ix in range(nx + 1):
            ux = ix / nx
            dx = wind_dir * (0.035 + ux * fw)
            # Ondeo textil diagonal orgánico con 3 ondas suaves + caída natural ~29 cm hacia el borde libre (Propuesta/2.png)
            dy = (
                0.135 * (ux ** 1.08) * math.sin(ux * 2.8 * math.pi - vz * 1.55)
                + 0.048 * (ux ** 1.25) * math.cos(ux * 5.2 * math.pi - vz * 2.1)
                - 0.032 * (ux ** 1.6) * (1.0 - vz)
            )
            dz_droop = (
                -0.23 * ux
                - 0.07 * (ux ** 1.8)
                + 0.036 * (ux ** 1.1) * math.sin(ux * 3.0 * math.pi - vz * 1.4)
            )
            row.append(bm_f.verts.new((x + dx, y + dy, z + dz_droop)))
        grid.append(row)

    for iz in range(nz):
        for ix in range(nx):
            v00 = grid[iz][ix]
            v10 = grid[iz][ix + 1]
            v11 = grid[iz + 1][ix + 1]
            v01 = grid[iz + 1][ix]
            verts_f = (v00, v10, v11, v01) if wind_dir > 0 else (v10, v00, v01, v11)
            f = bm_f.faces.new(verts_f)
            u0, u1 = ix / nx, (ix + 1) / nx
            v0, v1 = iz / nz, (iz + 1) / nz
            if wind_dir > 0:
                uvs = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
            else:
                # Desde el frente (-Y), v10 está a la izquierda (mayor ux -> u=0) y v00 a la derecha (menor ux -> u=1):
                # así el Escudo de Venezuela en u=0..0.25 aparece en la esquina superior izquierda (como en Propuesta/2.png)
                uvs = [(1.0 - u1, v0), (1.0 - u0, v0), (1.0 - u0, v1), (1.0 - u1, v1)]
            for lp, uv in zip(f.loops, uvs):
                lp[uv_layer].uv = uv

    obj_flag = finalize_bm(bm_f, f"{name}_Bandera", mat_flag, col, smooth=True, auto_uv=False)
    sol = obj_flag.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = 0.008


def build_areca_palm_young(
    col: bpy.types.Collection,
    name: str,
    cx: float,
    cy: float,
    z0: float,
    mats: dict[str, bpy.types.Material],
    height: float = 2.45,
    seed: int = 1,
) -> None:
    """
    Palma Areca joven frondosa (Propuesta/2.png y v2.png):
      - Tallo anillado principal + 2 brotes basales delgados verde-dorado
      - 18 frondas pinnadas arqueadas con foliolos delgados verde vivo radiando en 3 pisos
    """
    bm_st = bmesh.new()
    bm_lf = bmesh.new()
    trunk_h = height * 0.56
    # Tallo principal ligeramente anillado
    n_seg = 9
    for k in range(n_seg):
        za = z0 + trunk_h * (k / n_seg)
        zb = z0 + trunk_h * ((k + 1) / n_seg)
        ra = 0.058 - 0.016 * (k / n_seg)
        rb = 0.058 - 0.016 * ((k + 1) / n_seg)
        add_cyl_bm(bm_st, Vector((cx, cy, za)), Vector((cx, cy, zb)), ra, rb, segs=12)
    # 2 brotes secundarios cortos en la base
    for ang_d, bh in ((45.0 + seed * 35.0, trunk_h * 0.48), (215.0 + seed * 35.0, trunk_h * 0.36)):
        ar = math.radians(ang_d)
        p_top = Vector((cx + 0.14 * math.cos(ar), cy + 0.14 * math.sin(ar), z0 + bh))
        add_cyl_bm(bm_st, Vector((cx + 0.04 * math.cos(ar), cy + 0.04 * math.sin(ar), z0)), p_top, 0.028, 0.018, segs=8)

    crown_z = z0 + trunk_h
    # 3 coronas de frondas arqueadas (6 bajas, 7 medias, 5 altas = 18 frondas frondosas)
    tiers = [
        (6, 0.0, 1.05, 0.34, -0.28),
        (7, 26.0, 1.15, 0.62, -0.10),
        (5, 52.0, 0.92, 0.88, 0.22),
    ]
    for n_fronds, phase, flen, rise, tip_drop in tiers:
        for i in range(n_fronds):
            ang = math.radians(phase + seed * 23.0 + i * (360.0 / n_fronds))
            ca, sa = math.cos(ang), math.sin(ang)
            dir_xy = Vector((ca, sa, 0.0))
            side_xy = Vector((-sa, ca, 0.0))
            # Raquis curvo en 6 tramos + 12 pares de foliolos largos y delgados
            pts_r = []
            for s_i in range(7):
                t = s_i / 6.0
                r_dist = flen * t
                z_arc = crown_z + rise * math.sin(t * math.pi * 0.72) + tip_drop * (t ** 2)
                pts_r.append(Vector((cx, cy, 0.0)) + dir_xy * r_dist + Vector((0.0, 0.0, z_arc)))
            for s_i in range(6):
                add_cyl_bm(bm_st, pts_r[s_i], pts_r[s_i + 1], 0.012 * (1.0 - 0.6 * s_i / 6.0), 0.012 * (1.0 - 0.6 * (s_i + 1) / 6.0), segs=5)
            # Foliolos pinnados a izquierda y derecha del raquis
            for l_i in range(1, 12):
                u = l_i / 12.0
                idx_f = min(5, int(u * 6))
                frac = u * 6 - idx_f
                base_p = pts_r[idx_f].lerp(pts_r[idx_f + 1], frac)
                tang = (pts_r[idx_f + 1] - pts_r[idx_f]).normalized()
                leaf_len = (0.34 * math.sin(u * math.pi) + 0.08) * (flen / 1.05)
                leaf_w = 0.026 * math.sin(u * math.pi) + 0.010
                for sgn in (-1.0, 1.0):
                    ldir = (side_xy * (sgn * 0.82) + tang * 0.45 + Vector((0.0, 0.0, -0.26))).normalized()
                    mid_p = base_p + ldir * (leaf_len * 0.52) + Vector((0.0, 0.0, 0.035))
                    tip_p = base_p + ldir * leaf_len + Vector((0.0, 0.0, -0.095))
                    v0 = bm_lf.verts.new(base_p - tang * (leaf_w * 0.5))
                    v1 = bm_lf.verts.new(base_p + tang * (leaf_w * 0.5))
                    v2 = bm_lf.verts.new(mid_p + tang * (leaf_w * 0.45))
                    v3 = bm_lf.verts.new(mid_p - tang * (leaf_w * 0.45))
                    vt = bm_lf.verts.new(tip_p)
                    bm_lf.faces.new((v0, v1, v2, v3))
                    bm_lf.faces.new((v3, v2, vt))

    finalize_bm(bm_st, f"{name}_Tallos", mats["palma_areca_tallo"], col, smooth=True, tile_size=0.4)
    finalize_bm(bm_lf, f"{name}_Frondas", mats["palma_areca_hoja"], col, smooth=False, tile_size=0.4)


def build_rosette_plant(
    bm: bmesh.types.BMesh, cx: float, cy: float, z0: float, radius: float = 0.24, n_leaves: int = 12, phase: float = 0.0
) -> None:
    """Agrega una roseta ornamental baja de hojas verde-limón (agave/lazo de amor) al BMesh."""
    for i in range(n_leaves):
        ang = math.radians(phase + i * (360.0 / n_leaves))
        ca, sa = math.cos(ang), math.sin(ang)
        dir_xy = Vector((ca, sa, 0.0))
        side_xy = Vector((-sa, ca, 0.0))
        h_mid = radius * (0.55 if i % 2 == 0 else 0.78)
        r_tip = radius * (1.0 if i % 2 == 0 else 0.78)
        w = 0.032
        p0 = Vector((cx, cy, z0))
        p_mid = p0 + dir_xy * (r_tip * 0.55) + Vector((0.0, 0.0, h_mid))
        p_tip = p0 + dir_xy * r_tip + Vector((0.0, 0.0, h_mid * 0.45))
        v0 = bm.verts.new(p0 - side_xy * w)
        v1 = bm.verts.new(p0 + side_xy * w)
        v2 = bm.verts.new(p_mid + side_xy * (w * 0.8))
        v3 = bm.verts.new(p_mid - side_xy * (w * 0.8))
        vt = bm.verts.new(p_tip)
        bm.faces.new((v0, v1, v2, v3))
        bm.faces.new((v3, v2, vt))


def build_iuac_planter(
    col: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    mats: dict[str, bpy.types.Material],
    tpl_areca,
    tpl_shrub,
    tpl_calathea=None,
    tpl_fern=None,
    tpl_stone=None,
    chamfer_side: str = "left",
    pole_xy: tuple[float, float] | None = None,
) -> None:
    """
    Jardinera frontal IUAC fotorrealista (fiel a Propuesta/2.png):
      - Brocal amarillo PBR concreto pintado con chaflán frontal
      - Tierra PBR 2K + cantos rodados texturizados con river_small_rocks + rocas escaneadas 2K stone_01
      - 3 arbustos frondosos reales + plantas tropicales 3D texturizadas (calathea/fern) + Palma Areca 3D real (sin maceta)
    """
    curb_w = 0.14
    h_curb = 0.22
    ch = 0.65

    if chamfer_side == "left":
        out_pts = [(x0, y0 + ch), (x0 + ch, y0), (x1, y0), (x1, y1), (x0, y1)]
        in_pts = [
            (x0 + curb_w, y0 + ch + curb_w * 0.42),
            (x0 + ch + curb_w * 0.42, y0 + curb_w),
            (x1 - curb_w, y0 + curb_w),
            (x1 - curb_w, y1),
            (x0 + curb_w, y1),
        ]
    else:
        out_pts = [(x0, y0), (x1 - ch, y0), (x1, y0 + ch), (x1, y1), (x0, y1)]
        in_pts = [
            (x0 + curb_w, y0 + curb_w),
            (x1 - ch - curb_w * 0.42, y0 + curb_w),
            (x1 - curb_w, y0 + ch + curb_w * 0.42),
            (x1 - curb_w, y1),
            (x0 + curb_w, y1),
        ]

    create_extruded_poly(col, f"{name}_Brocal", out_pts, 0.0, h_curb, mats["amarillo_brocal"], mats["amarillo_brocal"], tile_size=1.0)
    create_extruded_poly(col, f"{name}_Tierra", in_pts, 0.01, h_curb - 0.04, mats["tierra_jardinera"], mats["tierra_jardinera"], tile_size=1.0)

    # Cama de cantos rodados PBR (river_small_rocks 2K) + acentos de rocas escaneadas 2K (stone_01)
    import random
    rng = random.Random(101 if chamfer_side == "left" else 202)
    bms_st = [bmesh.new(), bmesh.new(), bmesh.new()]
    stone_accents: list[tuple[float, float, float, float]] = []

    def add_pebble_line(p_a: tuple[float, float], p_b: tuple[float, float], step_m: float = 0.145, rows: int = 2, inward: tuple[float, float] = (0.0, 0.11)):
        dist = math.hypot(p_b[0] - p_a[0], p_b[1] - p_a[1])
        cnt = max(2, int(dist / step_m) + 1)
        for r_i in range(rows):
            for i in range(cnt):
                t = i / max(1, cnt - 1)
                px = p_a[0] + (p_b[0] - p_a[0]) * t + inward[0] * r_i + rng.uniform(-0.025, 0.025)
                py = p_a[1] + (p_b[1] - p_a[1]) * t + inward[1] * r_i + rng.uniform(-0.025, 0.025)
                if tpl_stone is not None and (i + r_i) % 4 == 0:
                    stone_accents.append((px, py, rng.uniform(0.75, 1.15), rng.uniform(0.0, 360.0)))
                    continue
                rx = rng.uniform(0.055, 0.088)
                ry = rng.uniform(0.048, 0.075)
                rz = rng.uniform(0.034, 0.052)
                rot_z = rng.uniform(0.0, math.pi)
                m = (
                    Matrix.Translation((px, py, h_curb - 0.004 + rz * 0.42))
                    @ Euler((rng.uniform(-0.18, 0.18), rng.uniform(-0.18, 0.18), rot_z), "XYZ").to_matrix().to_4x4()
                    @ Matrix.Diagonal((rx, ry, rz, 1.0))
                )
                bmesh.ops.create_icosphere(bms_st[rng.randrange(3)], subdivisions=2, radius=1.0, matrix=m)

    if chamfer_side == "left":
        add_pebble_line((x0 + curb_w + 0.08, y0 + ch + 0.06), (x0 + ch + 0.08, y0 + curb_w + 0.09), rows=2, inward=(0.08, 0.08))
        add_pebble_line((x0 + ch + 0.08, y0 + curb_w + 0.09), (x1 - curb_w - 0.08, y0 + curb_w + 0.09), rows=2, inward=(0.0, 0.12))
        add_pebble_line((x1 - curb_w - 0.09, y0 + curb_w + 0.12), (x1 - curb_w - 0.09, y1 - 0.12), rows=2, inward=(-0.12, 0.0))
    else:
        add_pebble_line((x0 + curb_w + 0.08, y0 + curb_w + 0.09), (x1 - ch - 0.08, y0 + curb_w + 0.09), rows=2, inward=(0.0, 0.12))
        add_pebble_line((x1 - ch - 0.08, y0 + curb_w + 0.09), (x1 - curb_w - 0.08, y0 + ch + 0.06), rows=2, inward=(-0.08, 0.08))
        add_pebble_line((x0 + curb_w + 0.09, y0 + curb_w + 0.12), (x0 + curb_w + 0.09, y1 - 0.12), rows=2, inward=(0.12, 0.0))

    if pole_xy is not None:
        for k in range(12):
            ang = math.radians(k * 30.0)
            px = pole_xy[0] + 0.27 * math.cos(ang)
            py = pole_xy[1] + 0.27 * math.sin(ang)
            m = Matrix.Translation((px, py, h_curb - 0.02)) @ Matrix.Diagonal((0.068, 0.058, 0.040, 1.0))
            bmesh.ops.create_icosphere(bms_st[k % 3], subdivisions=2, radius=1.0, matrix=m)

    for idx_m, mkey in enumerate(("piedra_rio", "piedra_rio_clara", "piedra_rio_oscura")):
        if len(bms_st[idx_m].verts) > 0:
            finalize_bm(bms_st[idx_m], f"{name}_Piedras_{idx_m+1}", mats[mkey], col, smooth=True, tile_size=0.35)
        else:
            bms_st[idx_m].free()

    if tpl_stone is not None:
        for s_i, (spx, spy, ssc, srot) in enumerate(stone_accents, start=1):
            spawn_instance(f"{name}_Roca2K_{s_i:02d}", tpl_stone, col, pos=(spx, spy, h_curb - 0.03), rot_deg=(0.0, 0.0, srot), scale=ssc)

    # 3 Arbustos esféricos tupidos verde vivo
    xc = 0.5 * (x0 + x1)
    y_shrub = y0 + 1.08
    shrub_xs = (x0 + 0.72, xc, x1 - 0.68)
    for idx, sx in enumerate(shrub_xs, start=1):
        for sub_i, rot_z in enumerate((idx * 55.0, idx * 55.0 + 115.0)):
            spawn_instance(
                f"{name}_Arbusto_{idx}_{sub_i+1}",
                tpl_shrub,
                col,
                pos=(sx, y_shrub, h_curb - 0.04),
                rot_deg=(0.0, 0.0, rot_z),
                scale=(1.08, 1.08, 1.34),
            )

    # Plantas tropicales 3D texturizadas reales (calathea / fern 2K) al frente de los arbustos (reemplaza rosetas low-poly)
    for r_i, rx in enumerate((x0 + 0.95, xc - 0.35, xc + 0.42, x1 - 0.75)):
        tpl_low = tpl_fern if (r_i % 2 == 0 and tpl_fern is not None) else tpl_calathea
        if tpl_low is not None:
            spawn_instance(
                f"{name}_PlantaBaja2K_{r_i+1}",
                tpl_low,
                col,
                pos=(rx, y0 + 0.56 + (r_i % 2) * 0.08, h_curb - 0.04),
                rot_deg=(0.0, 0.0, r_i * 68.0 + 15.0),
                scale=0.92 if tpl_low == tpl_fern else 0.88,
            )

    # Palma Areca 3D Real (areca_palm_225.blend sin maceta, escalada a 2.28 m bajo las banderas)
    palm_x = xc - 0.35 if chamfer_side == "left" else xc + 0.35
    areca_h_src = max(0.3, float(tpl_areca[2].z - tpl_areca[1].z))
    sc_ar = 2.28 / areca_h_src
    spawn_instance(
        f"{name}_Palma_Areca_3D",
        tpl_areca,
        col,
        pos=(palm_x, y1 - 0.65, h_curb - 0.05),
        rot_deg=(0.0, 0.0, 22.0 if chamfer_side == "left" else 148.0),
        scale=(sc_ar * 0.96, sc_ar * 0.96, sc_ar),
    )


def build_real_rectangular_planter(
    col: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    mats: dict[str, bpy.types.Material],
    tpl_shrub,
    tpl_shrub_red=None,
    seed: int = 1,
) -> None:
    """Jardinera rectangular real 2026 con brocal amarillo y setos continuos verdes/Ixora (sin Areca ni chaflán)."""
    import random
    rng = random.Random(seed * 73 + 11)
    h_curb = 0.24
    t_curb = 0.14
    m_yel = mats["amarillo_brocal"]
    # Brocal perimetral rectangular completo
    create_box(col, f"{name}_Brocal_S", x0, x1, y0, y0 + t_curb, 0.00, h_curb, m_yel, bevel=0.01)
    create_box(col, f"{name}_Brocal_N", x0, x1, y1 - t_curb, y1, 0.00, h_curb, m_yel, bevel=0.01)
    create_box(col, f"{name}_Brocal_O", x0, x0 + t_curb, y0 + t_curb, y1 - t_curb, 0.00, h_curb, m_yel, bevel=0.01)
    create_box(col, f"{name}_Brocal_E", x1 - t_curb, x1, y0 + t_curb, y1 - t_curb, 0.00, h_curb, m_yel, bevel=0.01)
    # Tierra vegetal interior
    create_box(col, f"{name}_Tierra", x0 + t_curb, x1 - t_curb, y0 + t_curb, y1 - t_curb, 0.00, h_curb - 0.04, mats["tierra_jardinera"])

    # Hileras de arbustos bajos verdes e Ixora rojiza
    n_bush = max(2, int(round((x1 - x0) / 0.85)))
    for k in range(n_bush):
        bx = x0 + 0.35 + (k + 0.5) * ((x1 - x0 - 0.70) / max(1, n_bush))
        by_f = y0 + 0.38 + rng.uniform(-0.04, 0.05)
        tpl_b = tpl_shrub_red if (tpl_shrub_red is not None and k % 3 == 1) else tpl_shrub
        sc_b = rng.uniform(0.38, 0.48) if tpl_b == tpl_shrub_red else rng.uniform(0.45, 0.58)
        spawn_instance(
            f"{name}_Arbusto_Frente_{k + 1:02d}",
            tpl_b,
            col,
            pos=(bx, by_f, h_curb - 0.06),
            rot_deg=(0.0, 0.0, k * 53.0 + seed * 19.0),
            scale=sc_b,
        )
        if (y1 - y0) > 1.35:
            by_r = y1 - 0.48 + rng.uniform(-0.05, 0.04)
            spawn_instance(
                f"{name}_Arbusto_Fondo_{k + 1:02d}",
                tpl_shrub,
                col,
                pos=(bx + rng.uniform(-0.08, 0.08), by_r, h_curb - 0.06),
                rot_deg=(0.0, 0.0, k * 89.0 + 31.0),
                scale=rng.uniform(0.48, 0.62),
            )


def build_sector_1_ala_derecha_iuac(
    mats: dict[str, bpy.types.Material],
    tpl_areca,
    tpl_shrub,
    tpl_calathea=None,
    tpl_fern=None,
    tpl_stone=None,
    tpl_shrub_red=None,
) -> bpy.types.Object | None:
    col = make_col("01_Ext_Ala_Derecha_IUAC")
    m_blue = mats["azul_fachada"]
    m_col_gris = mats["columna_gris_grafito"]
    m_alero_gris = mats["concreto_alero_gris"]
    m_entrec = mats["entrecalle_gris"]
    m_plaf = mats["plafon_blanco"]
    m_blk = mats["aluminio_negro"]
    m_vosc = mats["vidrio_oscuro"]
    m_rail_rojo = mats["rojo_oxido_metal"]
    m_roof_rojo = mats["impermeable_techo_rojo"]

    # 1. Frente del Ala Derecha IUAC (X in [0.00, 29.54], Y in [0.00, 0.35], Z = 0.00..4.45)
    # Pilar izquierdo junto a la Torre de Vidrio + bajante pluvial vertical AZUL (real 2026 P06)
    create_box(col, "IUAC_Frente_Pilar_Izq", 0.00, 0.90, 0.00, 0.45, 0.00, Z_LOGGIA_SOFFIT, m_blue)
    create_cylinder(col, "IUAC_Bajante_Pluvial_Azul", 0.14, -0.045, 0.00, Z_IUAC_PRETIL, 0.042, m_blue, segs=16)
    # Muro frontal derecho ciego (X in [13.40, 24.40]) + tramo bajo alero técnico esquina derecha (X in [24.402, 29.238], Z = 0..3.45, SIN solape coplanar)
    create_box(col, "IUAC_Frente_Muro_Der", 13.40, 24.40, 0.00, 0.35, 0.00, Z_IUAC_PRETIL, m_blue, face_mats={"+Y": m_alero_gris})
    create_box(col, "IUAC_Frente_Muro_EsquinaDer", 24.402, 29.238, 0.00, 0.35, 0.00, Z_ROOF_PB_SALIENTE, m_blue)
    # Friso superior continuo sobre la loggia (X in [0.00, 13.40], Z = 2.85..4.20) + Pretil frontal elevado (Z = 4.20..5.15)
    create_box(col, "IUAC_Frente_Friso_Sup", 0.00, 13.40, 0.00, 0.35, Z_LOGGIA_SOFFIT, Z_ROOF_PB_CANAL, m_blue)
    create_box(col, "IUAC_Frente_Pretil_Sup", 0.00, 13.40, 0.00, 0.35, Z_ROOF_PB_CANAL, Z_IUAC_PRETIL, m_blue, face_mats={"+Y": m_alero_gris})
    create_box(col, "IUAC_Pretil_Zocalo_Rojo", 0.005, 11.145, 0.350, 0.375, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.10, m_roof_rojo)
    # Albardilla gris claro de coronamiento del pretil frontal alto (sobresale levemente de X=0 y X=24.40 sin z-fighting)
    create_box(col, "IUAC_Pretil_Coping", -0.01, 24.42, -0.025, 0.375, Z_IUAC_PRETIL - 0.05, Z_IUAC_PRETIL + 0.02, m_alero_gris)
    # 3 Entrecalles horizontales gris claro en muro ciego derecho y friso superior (P04/VID10)
    for z_ent in (1.40, 2.85, 4.00):
        create_box(col, f"IUAC_Frente_Entrecalle_{z_ent:.2f}", 13.40, 24.40, -0.012, 0.002, z_ent - 0.016, z_ent + 0.016, m_entrec)
    create_box(col, "IUAC_Friso_Entrecalle_4.00", 0.00, 13.40, -0.012, 0.002, 4.00 - 0.016, 4.00 + 0.016, m_entrec)
    for z_ent in (1.40, 2.85):
        create_box(col, f"IUAC_EsquinaDer_Entrecalle_{z_ent:.2f}", 24.40, 29.54, -0.012, 0.002, z_ent - 0.016, z_ent + 0.016, m_entrec)

    # 2. Alero/Losa Monolítica Gris Volada Esquina Derecha (cornisa del techo bajo R3: Z = 3.45..3.90, VID10 t=04.12s)
    create_box(col, "IUAC_Alero_Gris_Volado", 24.25, 30.15, -0.62, 1.65, Z_ROOF_PB_SALIENTE, Z_ROOF_PB_LOW, m_alero_gris, bevel=0.015)

    # 3. Loggia Remetida IUAC (X in [0.90, 13.40], soffit en Z = 2.85)
    create_box(col, "IUAC_Loggia_Plafon", 0.90, 13.40, 0.02, 1.45, Z_LOGGIA_SOFFIT, Z_LOGGIA_SOFFIT + 0.16, m_plaf)
    # 3 Columnas cilíndricas GRIS GRAFITO real 2026 (confirmado por usuario, Ø 0.40 m, Z = 0.00..2.85)
    for idx, cx in enumerate((3.60, 7.40, 9.80), start=1):
        create_cylinder(col, f"IUAC_Columna_Gris_{idx:02d}", cx, 0.22, 0.00, Z_LOGGIA_SOFFIT, 0.20, m_col_gris, segs=36)

    # Vano 0: Pasaje abierto real hacia Torre Semicilíndrica / Escalera Curva (X in [0.90, 3.40], sin puerta en Y=2.55)
    create_box(col, "IUAC_Pasaje_Muro_Este", 3.40, 3.60, 0.45, 4.30, 0.00, Z_LOGGIA_SOFFIT, m_blue, face_mats={"-X": m_blue})
    create_box(col, "IUAC_Pasaje_Plafon_Fondo", 0.00, 3.40, 1.45, 4.30, Z_LOGGIA_SOFFIT, Z_LOGGIA_SOFFIT + 0.16, m_plaf)
    create_box(col, "IUAC_Pasaje_Fondo_Muro", 0.00, 3.40, 4.10, 4.30, 0.00, Z_LOGGIA_SOFFIT, m_blue)
    create_box(col, "IUAC_Pasaje_Piso", 0.00, 3.40, 0.00, 4.15, -0.06, 0.00, mats["acera"])
    # Tuberías horizontales grises adosadas al techo del pasaje (visibles en P06)
    bm_pip = bmesh.new()
    for pz_i in (Z_LOGGIA_SOFFIT - 0.06, Z_LOGGIA_SOFFIT - 0.13):
        add_cyl_bm(bm_pip, Vector((0.05, 1.55, pz_i)), Vector((3.35, 1.55, pz_i)), 0.024, segs=8)
    finalize_bm(bm_pip, "IUAC_Pasaje_Tuberias_Techo", mats["gris_industrial"], col, smooth=True)

    # Ventanal izquierdo (X in [3.60, 7.40], Y = 0.44) y derecho (X in [9.80, 13.40], Y = 0.44)
    create_box(col, "IUAC_Loggia_Antepecho_Izq", 3.60, 7.40, 0.36, 0.58, 0.00, Z_SILL_PB, m_blue)
    create_framed_window_y(
        col, "IUAC_Ventanal_Izq", 3.60, 7.40, 0.44, Z_SILL_PB, Z_LOGGIA_SOFFIT, 2, m_blk, m_vosc, frame_t=0.045, transom_z=None
    )
    create_box(col, "IUAC_Loggia_Antepecho_Der", 9.80, 13.40, 0.36, 0.58, 0.00, Z_SILL_PB, m_blue)
    create_framed_window_y(
        col, "IUAC_Ventanal_Der", 9.80, 13.40, 0.44, Z_SILL_PB, Z_LOGGIA_SOFFIT, 2, m_blk, m_vosc, frame_t=0.045, transom_z=None
    )

    # Vano 2: Puerta doble acristalada con calcomanías INAC / IUAC (confirmado por usuario)
    create_framed_window_y(
        col, "IUAC_Puerta_Doble_Bastidor", 7.40, 9.80, 0.44, 0.00, Z_LOGGIA_SOFFIT, 2, m_blk, m_vosc, frame_t=0.055, transom_z=Z_DOOR_PB
    )
    for mx in (7.78, 8.56, 8.64, 9.42):
        create_box(col, f"IUAC_Puerta_Perfil_{mx:.2f}", mx - 0.028, mx + 0.028, 0.385, 0.495, 0.02, Z_DOOR_PB, m_blk)
    create_box(col, "IUAC_Puerta_Cabezal_Hojas", 7.76, 9.44, 0.385, 0.495, Z_DOOR_PB - 0.07, Z_DOOR_PB, m_blk)
    create_box(col, "IUAC_Puerta_Zocalo_Hojas", 7.76, 9.44, 0.385, 0.495, 0.02, 0.11, m_blk)
    create_box(col, "IUAC_Puerta_Placa_Cerradura", 8.52, 8.68, 0.365, 0.515, 0.86, 1.16, m_blk)
    for tx_p in (8.48, 8.72):
        create_box(col, f"IUAC_Puerta_Tirador_Vert_{tx_p:.2f}", tx_p - 0.016, tx_p + 0.016, 0.338, 0.375, 0.88, 1.14, m_blk)
    bm_h = bmesh.new()
    for hz in (0.95, 1.05):
        add_cyl_bm(bm_h, Vector((7.80, 0.355, hz)), Vector((8.54, 0.355, hz)), 0.015, segs=12)
        add_cyl_bm(bm_h, Vector((8.66, 0.355, hz)), Vector((9.40, 0.355, hz)), 0.015, segs=12)
    finalize_bm(bm_h, "IUAC_Puerta_Manillones_Inox", mats["aluminio_plata"], col, smooth=True)

    create_uv_quad(
        col,
        "IUAC_Puerta_Decal_INAC",
        (
            Vector((7.88, 0.402, 1.38)),
            Vector((8.48, 0.402, 1.38)),
            Vector((8.48, 0.402, 1.84)),
            Vector((7.88, 0.402, 1.84)),
        ),
        mats["puerta_logos_tex"],
        uv_rect=(0.04, 0.14, 0.46, 0.86),
    )
    create_uv_quad(
        col,
        "IUAC_Puerta_Decal_IUAC",
        (
            Vector((8.72, 0.402, 1.38)),
            Vector((9.32, 0.402, 1.38)),
            Vector((9.32, 0.402, 1.84)),
            Vector((8.72, 0.402, 1.84)),
        ),
        mats["puerta_logos_tex"],
        uv_rect=(0.54, 0.14, 0.96, 0.86),
    )

    iuac_logo_root = None

    # 5. Paisajismo 100% Real en Entrada IUAC (confirmado por usuario: jardineras rectangulares + franja derecha + cúbica blanca)
    build_real_rectangular_planter(
        col, "Jardinera_Real_IUAC_Izq", 3.60, 7.20, -2.05, -0.04, mats, tpl_shrub, tpl_shrub_red=tpl_shrub_red, seed=1
    )
    build_real_rectangular_planter(
        col, "Jardinera_Real_IUAC_Der_Franja", 10.00, 29.40, -2.05, -0.04, mats, tpl_shrub, tpl_shrub_red=tpl_shrub_red, seed=2
    )
    # Jardinera cúbica de concreto blanco junto a la unión con la Torre Semicilíndrica (P06)
    create_box(col, "Jardinera_Cubica_Blanca_Torre", 0.16, 0.84, -1.04, -0.36, 0.00, 0.62, mats["blanco_columna"], bevel=0.012)
    create_box(col, "Jardinera_Cubica_Blanca_Tierra", 0.22, 0.78, -0.98, -0.42, 0.56, 0.63, mats["tierra_jardinera"])
    spawn_instance(
        "Jardinera_Cubica_Blanca_Arbusto",
        tpl_shrub,
        col,
        pos=(0.50, -0.70, 0.58),
        rot_deg=(0.0, 0.0, 35.0),
        scale=0.46,
    )

    # 6. Escalonamientos Laterales Este (Muro Este con alero gris Z=3.45..3.90 + Salientes 1..2 en Z=3.45 + Baño N en Z=3.85)
    create_box(col, "IUAC_Este_Tramo0", 29.24, 29.54, 0.00, 15.80, 0.00, Z_ROOF_PB_LOW, m_blue)
    for z_ent in (1.40, 2.85):
        create_box(col, f"IUAC_Este_Entrecalle_{z_ent:.2f}_S", 29.542, 29.556, 0.00, 3.19, z_ent - 0.016, z_ent + 0.016, m_entrec)
        create_box(col, f"IUAC_Este_Entrecalle_{z_ent:.2f}_N", 29.542, 29.556, 6.21, 15.80, z_ent - 0.016, z_ent + 0.016, m_entrec)
    # Saliente técnico azul con ventana de aluminio plateado y visera gris en X=29.542 (VID10-032/064)
    create_box(col, "IUAC_Este_Saliente_Ventana", 29.542, 30.08, 3.20, 6.20, 0.00, 3.30, m_blue)
    create_framed_window_x(col, "IUAC_Este_Ventana_Aluminio", 30.08, 3.55, 5.85, 1.55, 2.55, 2, mats["aluminio_plata"], m_vosc, frame_t=0.04)
    create_box(col, "IUAC_Este_Visera_Gris", 30.082, 30.55, 3.05, 6.35, 2.65, 2.88, m_alero_gris, bevel=0.01)

    create_box(col, "IUAC_Este_Saliente1", 29.24, 32.50, 15.80, 19.88, 0.00, Z_ROOF_PB_SALIENTE, m_blue, face_mats={"+Z": m_roof_rojo})
    create_box(col, "IUAC_Este_Saliente2", 29.24, 37.96, 19.88, 26.47, 0.00, Z_ROOF_PB_SALIENTE, m_blue, face_mats={"+Z": m_roof_rojo})
    create_box(
        col,
        "IUAC_Anexo_Bano_Norte",
        33.49,
        45.16,
        26.47,
        35.39,
        0.00,
        Z_PRETIL_BANO_N,
        m_blue,
        face_mats={"+Z": m_roof_rojo},
    )
    create_box(
        col,
        "IUAC_Enlace_Bano_Norte",
        29.23,
        33.49,
        26.47,
        27.91,
        0.00,
        Z_PRETIL_BANO_N,
        m_blue,
        face_mats={"+Z": m_roof_rojo},
    )
    create_framed_window_y(col, "Bano_Norte_Vent_Aseo", 34.80, 38.20, 35.39, 2.35, 2.85, 2, m_blk, mats["vidrio_azul"], frame_t=0.04)
    create_framed_window_y(col, "Bano_Norte_Vent_Duchas", 40.10, 43.80, 35.39, 2.35, 2.85, 3, m_blk, mats["vidrio_azul"], frame_t=0.04)
    create_box(col, "IUAC_Este_Coping_T0", 29.542, 30.15, 1.65, 15.80, Z_ROOF_PB_SALIENTE, Z_ROOF_PB_LOW, m_alero_gris, bevel=0.012)
    create_box(col, "IUAC_Este_Coping_S1_Sur", 29.56, 32.24, 15.78, 16.06, Z_ROOF_PB_SALIENTE - 0.04, Z_ROOF_PB_SALIENTE + 0.12, m_alero_gris)
    create_box(col, "IUAC_Este_Coping_S1_Este", 32.24, 32.52, 15.78, 19.86, Z_ROOF_PB_SALIENTE - 0.04, Z_ROOF_PB_SALIENTE + 0.12, m_alero_gris)
    create_box(col, "IUAC_Este_Coping_S2_Sur", 32.24, 37.70, 19.86, 20.14, Z_ROOF_PB_SALIENTE - 0.04, Z_ROOF_PB_SALIENTE + 0.12, m_alero_gris)
    create_box(col, "IUAC_Este_Coping_S2_Este", 37.70, 37.98, 19.86, 26.49, Z_ROOF_PB_SALIENTE - 0.04, Z_ROOF_PB_SALIENTE + 0.12, m_alero_gris)
    create_box(col, "IUAC_Este_Coping_S2_Norte", 29.23, 37.70, 26.21, 26.49, Z_ROOF_PB_SALIENTE - 0.04, Z_ROOF_PB_SALIENTE + 0.12, m_alero_gris)
    create_box(col, "IUAC_Este_Coping_BN_Sur", 33.75, 44.88, 26.45, 26.73, Z_PRETIL_BANO_N - 0.04, Z_PRETIL_BANO_N + 0.01, m_alero_gris)
    create_box(col, "IUAC_Este_Coping_BN_Este", 44.88, 45.16, 26.45, 35.40, Z_PRETIL_BANO_N - 0.04, Z_PRETIL_BANO_N + 0.01, m_alero_gris)
    create_box(col, "IUAC_Este_Coping_BN_Norte", 33.75, 44.88, 35.12, 35.40, Z_PRETIL_BANO_N - 0.04, Z_PRETIL_BANO_N + 0.01, m_alero_gris)
    create_box(col, "IUAC_Este_Coping_BN_Oeste", 33.47, 33.75, 26.45, 35.40, Z_PRETIL_BANO_N - 0.04, Z_PRETIL_BANO_N + 0.01, m_alero_gris)
    create_box(col, "IUAC_Este_Tramo_Airside", 28.93, 29.23, 27.91, 45.25, 0.00, Z_ROOF_PB_LOW, m_blue)

    # Barandal metálico ROJO ÓXIDO de 4 rieles escalonado en 3 tramos reales (4.45 -> 3.90 -> 3.45) + 3 reflectores LED
    bm_r = bmesh.new()
    add_slender_parapet_railing_bm(
        bm_r,
        [(0.28, 0.14), (24.36, 0.14)],
        z_base=Z_IUAC_PRETIL + 0.02,
        h=0.88,
        post_step=1.60,
    )
    add_slender_parapet_railing_bm(
        bm_r,
        [(24.42, -0.45), (29.95, -0.45), (29.95, 15.68)],
        z_base=Z_ROOF_PB_LOW + 0.02,
        h=0.92,
        post_step=1.60,
    )
    # Tramo inclinado de baranda descendiendo 0.45 m desde Tramo0 (3.92) hacia Saliente 1 (3.57) en VID01 t=60.87s
    for rz_i in (0.30, 0.60, 0.90):
        add_cyl_bm(bm_r, Vector((29.95, 15.68, Z_ROOF_PB_LOW + 0.02 + rz_i)), Vector((30.65, 15.68, Z_ROOF_PB_SALIENTE + 0.12 + rz_i)), 0.016, segs=8)
    add_slender_parapet_railing_bm(
        bm_r,
        [(30.65, 15.68), (32.38, 15.68), (32.38, 19.76), (37.84, 19.76), (37.84, 26.35)],
        z_base=Z_ROOF_PB_SALIENTE + 0.12,
        h=0.90,
        post_step=1.80,
    )
    finalize_bm(bm_r, "IUAC_Barandal_Azotea", m_rail_rojo, col, smooth=True)

    # 3 reflectores LED blancos sobre el barandal esquina derecha (cota real Z_ROOF_PB_LOW + 0.94 = 4.84 m)
    bm_fl_s = bmesh.new()
    bm_fl_h = bmesh.new()
    for fx in (25.4, 27.4, 29.3):
        add_cyl_bm(bm_fl_s, Vector((fx, -0.45, Z_ROOF_PB_LOW + 0.94)), Vector((fx, -0.75, Z_ROOF_PB_LOW + 1.15)), 0.015, segs=8)
        m_lamp = Matrix.Translation((fx, -0.77, Z_ROOF_PB_LOW + 1.16)) @ Euler((math.radians(32.0), 0.0, 0.0), "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((0.24, 0.08, 0.15, 1.0))
        bmesh.ops.create_cube(bm_fl_h, size=1.0, matrix=m_lamp)
    finalize_bm(bm_fl_s, "IUAC_Reflectores_Soportes", m_rail_rojo, col, smooth=True)
    finalize_bm(bm_fl_h, "IUAC_Reflectores_LED", mats["blanco_columna"], col, smooth=False)

    return iuac_logo_root


# =============================================================================
# SECTOR 2: TORRE CILÍNDRICA DE VIDRIO (3 NIV.) + PA ESTE + PISO 2 APP + PISO 3 TWR
# =============================================================================
def build_semicylindrical_glass_tower(
    col: bpy.types.Collection, mats: dict[str, bpy.types.Material]
) -> None:
    """
    Torre Semicilíndrica Acristalada Frontal (real 2026: P07, P17, P18, VID06):
      - 3 columnas de ventanas curvas frontales + 2 columnas en flanco recto Este (5x3 vanos)
      - Pilastras a ras, 4 entrecalles rehundidas gris claro, tambor superior ciego de 2.15 m
      - Zócalo curvo de concreto lavado, barandal rojo óxido y escalera interior curva U de 26 peldaños
    """
    cx, cy, R = -3.09, -1.80, 3.09
    m_blue = mats["azul_fachada"]
    m_glass = mats["vidrio_azul"]
    m_blk = mats["aluminio_negro"]
    m_rail_rojo = mats["rojo_oxido_metal"]
    m_entrec = mats["entrecalle_gris"]
    m_lavado = mats["concreto_lavado"]

    def make_arc_ring_shell(
        name: str,
        r_in: float,
        r_out: float,
        z0: float,
        z1: float,
        ang_deg_0: float,
        ang_deg_1: float,
        segs: int,
        mat: bpy.types.Material,
        smooth: bool = True,
        mat_in: bpy.types.Material | None = None,
    ) -> bpy.types.Object:
        bm = bmesh.new()
        in_b, out_b, in_t, out_t = [], [], [], []
        for i in range(segs + 1):
            a = math.radians(ang_deg_0 + (ang_deg_1 - ang_deg_0) * (i / segs))
            ca, sa = math.cos(a), math.sin(a)
            in_b.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, z0)))
            out_b.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, z0)))
            in_t.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, z1)))
            out_t.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, z1)))
        for i in range(segs):
            f_out = bm.faces.new((out_b[i], out_b[i + 1], out_t[i + 1], out_t[i]))
            f_out.material_index = 0
            f_in = bm.faces.new((in_b[i + 1], in_b[i], in_t[i], in_t[i + 1]))
            f_top = bm.faces.new((in_t[i], out_t[i], out_t[i + 1], in_t[i + 1]))
            f_bot = bm.faces.new((out_b[i], in_b[i], in_b[i + 1], out_b[i + 1]))
            if mat_in is not None:
                f_in.material_index = 1
                f_top.material_index = 1
                f_bot.material_index = 1
        f_s0 = bm.faces.new((in_b[0], out_b[0], out_t[0], in_t[0]))
        f_s1 = bm.faces.new((out_b[-1], in_b[-1], in_t[-1], out_t[-1]))
        if mat_in is not None:
            f_s0.material_index = 1
            f_s1.material_index = 1
            return finalize_bm(bm, name, (mat, mat_in), col, smooth=smooth, tile_size=1.20)
        return finalize_bm(bm, name, mat, col, smooth=smooth, tile_size=1.20)

    m_int_gris = mats.get("int_zocalo_gris", mats["columna_gris_grafito"])
    m_int_bl = mats.get("int_pared_blanca", mats["plafon_blanco"])

    # 0. Zócalo curvo de concreto lavado en base exterior (VID06)
    make_arc_ring_shell("Torre_Zocalo_Lavado_Curvo", R - 0.08, R + 0.55, 0.00, 0.15, 180.0, 360.0, 48, m_lavado, smooth=True)
    create_box(col, "Torre_Zocalo_Lavado_FlancoDer", -0.08, 0.55, -1.80, -1.06, 0.00, 0.15, m_lavado)

    # 1. Anillos horizontales continuos en Azul Aviación exterior + blanco en PB / gris en descanso / blanco arriba (P07..P17)
    for tag, z0, z1, m_in_ring in (
        ("Anillo_Base", 0.00, 0.56, m_int_bl),
        ("Anillo_N1", 2.22, 2.60, m_int_gris),
        ("Anillo_N2", 4.48, 4.80, m_int_bl),
        ("Tambor_Superior", 6.85, Z_TORRE_TOP, m_int_bl),
    ):
        make_arc_ring_shell(f"Torre_{tag}_Curvo", R - 0.34, R, z0, z1, 180.0, 360.0, 48, m_blue, mat_in=m_in_ring)
        create_box(col, f"Torre_{tag}_Flanco_Der", -0.34, 0.00, -1.80, 0.00, z0, z1, m_blue, face_mats={"-X": m_in_ring})
        create_box(col, f"Torre_{tag}_Flanco_Izq", -6.18, -5.84, -1.80, 0.00, z0, z1, m_blue, face_mats={"+X": m_in_ring})

    # Entrecalles horizontales rehundidas gris claro (sin solape coplanar en flanco Este X=0.00)
    for z_ent in (2.42, 4.64, 7.05, 8.05):
        make_arc_ring_shell(f"Torre_Entrecalle_{z_ent:.2f}", R - 0.015, R + 0.004, z_ent - 0.015, z_ent + 0.015, 180.0, 360.0, 48, m_entrec)
        create_box(col, f"Torre_Entrecalle_FlancoDer_{z_ent:.2f}", 0.002, 0.010, -1.80, 0.00, z_ent - 0.015, z_ent + 0.015, m_entrec)

    # 2. 5 Pilastras verticales A RAS (4 columnas de ventanas retrato + pilastra central en 270°, P07/P08/P09/P16/VID06_025)
    pilaster_spans = [(180.0, 192.0), (222.0, 232.0), (265.0, 275.0), (308.0, 318.0), (348.0, 360.0)]
    level_zs = [(0.56, 2.22), (2.60, 4.48), (4.80, 6.85)]
    for lvl_i, (zb, zt) in enumerate(level_zs, start=1):
        for idx, (a0, a1) in enumerate(pilaster_spans, start=1):
            if lvl_i == 1:
                make_arc_ring_shell(
                    f"Torre_Pilastra_{idx:02d}_N{lvl_i}", R - 0.34, R, zb + 0.002, zt - 0.002, a0, a1, 8, m_blue, smooth=True, mat_in=m_int_bl
                )
            elif lvl_i == 2:
                make_arc_ring_shell(
                    f"Torre_Pilastra_{idx:02d}_N{lvl_i}_Inf", R - 0.34, R, zb + 0.002, 3.45, a0, a1, 8, m_blue, smooth=True, mat_in=m_int_gris
                )
                make_arc_ring_shell(
                    f"Torre_Pilastra_{idx:02d}_N{lvl_i}_Sup", R - 0.34, R, 3.45, zt - 0.002, a0, a1, 8, m_blue, smooth=True, mat_in=m_int_bl
                )
            else:
                make_arc_ring_shell(
                    f"Torre_Pilastra_{idx:02d}_N{lvl_i}", R - 0.34, R, zb + 0.002, zt - 0.002, a0, a1, 8, m_blue, smooth=True, mat_in=m_int_bl
                )

    # Saliente interior rectangular continuo (0.14 m) en las 3 pilastras curvas interiores (P09, P16, P17)
    for idx in (2, 3, 4):
        a0, a1 = pilaster_spans[idx - 1]
        make_arc_ring_shell(f"Torre_Pilastra_IntSal_{idx:02d}_PB", R - 0.48, R - 0.335, 0.00, 2.22, a0, a1, 2, m_int_bl, smooth=False)
        make_arc_ring_shell(f"Torre_Pilastra_IntSal_{idx:02d}_Gris", R - 0.48, R - 0.335, 2.22, 3.45, a0, a1, 2, m_int_gris, smooth=False)
        make_arc_ring_shell(f"Torre_Pilastra_IntSal_{idx:02d}_Sup", R - 0.48, R - 0.335, 3.45, 6.85, a0, a1, 2, m_int_bl, smooth=False)

    # 3. 4 Paños curvos frontales retrato + 2 columnas verticales en flanco recto Este (retranqueados 0.28 m)
    window_spans = [(192.0, 222.0), (232.0, 265.0), (275.0, 308.0), (318.0, 348.0)]
    for lvl_i, (zb, zt) in enumerate(level_zs, start=1):
        for pan_i, (a0, a1) in enumerate(window_spans, start=1):
            make_arc_ring_shell(
                f"Torre_Vidrio_N{lvl_i}_P{pan_i}",
                R - 0.28,
                R - 0.25,
                zb + 0.04,
                zt - 0.04,
                a0 + 0.5,
                a1 - 0.5,
                14,
                m_glass,
                smooth=True,
                mat_in=mats["vidrio_azul_int"],
            )
            make_arc_ring_shell(
                f"Torre_MarcoInf_N{lvl_i}_P{pan_i}", R - 0.31, R - 0.22, zb, zb + 0.05, a0, a1, 10, m_blk, smooth=False
            )
            make_arc_ring_shell(
                f"Torre_MarcoSup_N{lvl_i}_P{pan_i}", R - 0.31, R - 0.22, zt - 0.05, zt, a0, a1, 10, m_blk, smooth=False
            )
            # Montantes verticales negros en los bordes laterales del marco (4 lados cerrados, P07/P09/P16)
            make_arc_ring_shell(
                f"Torre_MarcoIzq_N{lvl_i}_P{pan_i}", R - 0.31, R - 0.22, zb + 0.04, zt - 0.04, a0, a0 + 0.9, 2, m_blk, smooth=False
            )
            make_arc_ring_shell(
                f"Torre_MarcoDer_N{lvl_i}_P{pan_i}", R - 0.31, R - 0.22, zb + 0.04, zt - 0.04, a1 - 0.9, a1, 2, m_blk, smooth=False
            )

        # 2 Ventanas verticales retranqueadas 0.26 m en flanco recto Este (X = 0.00)
        create_framed_window_x(col, f"Torre_Ventana_LatDerA_N{lvl_i}", -0.26, -1.62, -0.96, zb, zt, 1, m_blk, m_glass, mat_glass_in=mats["vidrio_azul_int"], in_face="-X")
        create_framed_window_x(col, f"Torre_Ventana_LatDerB_N{lvl_i}", -0.26, -0.82, -0.16, zb, zt, 1, m_blk, m_glass, mat_glass_in=mats["vidrio_azul_int"], in_face="-X")

        # Pilares del flanco Este y Oeste segmentados por nivel (PB blanco para alcoba P10, descanso gris, arriba blanco)
        if lvl_i == 2:
            for p_tag, py0, py1 in (("Frente", -1.80, -1.62), ("Centro", -0.96, -0.82), ("Atras", -0.16, 0.00)):
                create_box(col, f"Torre_FlancoDer_Pilar_{p_tag}_N{lvl_i}_Inf", -0.34, 0.00, py0, py1, zb + 0.002, 3.45, m_blue, face_mats={"-X": m_int_gris})
                create_box(col, f"Torre_FlancoDer_Pilar_{p_tag}_N{lvl_i}_Sup", -0.34, 0.00, py0, py1, 3.45, zt - 0.002, m_blue, face_mats={"-X": m_int_bl})
            create_box(col, f"Torre_FlancoIzq_Cerrado_N{lvl_i}_Inf", -6.18, -5.84, -1.80, 0.00, zb + 0.002, 3.45, m_blue, face_mats={"+X": m_int_gris})
            create_box(col, f"Torre_FlancoIzq_Cerrado_N{lvl_i}_Sup", -6.18, -5.84, -1.80, 0.00, 3.45, zt - 0.002, m_blue, face_mats={"+X": m_int_bl})
        else:
            m_in_fl = m_int_bl
            create_box(col, f"Torre_FlancoDer_Pilar_Frente_N{lvl_i}", -0.34, 0.00, -1.80, -1.62, zb + 0.002, zt - 0.002, m_blue, face_mats={"-X": m_in_fl})
            create_box(col, f"Torre_FlancoDer_Pilar_Centro_N{lvl_i}", -0.34, 0.00, -0.96, -0.82, zb + 0.002, zt - 0.002, m_blue, face_mats={"-X": m_in_fl})
            create_box(col, f"Torre_FlancoDer_Pilar_Atras_N{lvl_i}", -0.34, 0.00, -0.16, 0.00, zb + 0.002, zt - 0.002, m_blue, face_mats={"-X": m_in_fl})
            create_box(col, f"Torre_FlancoIzq_Cerrado_N{lvl_i}", -6.18, -5.84, -1.80, 0.00, zb + 0.002, zt - 0.002, m_blue, face_mats={"+X": m_in_fl})

    # 4. Losa de azotea roja de la Torre Cilíndrica extendida hasta Y = 0.00 (r_in=R-0.34, Z=8.92..9.18) + Barandal circular ROJO ÓXIDO (tope 10.15 m)
    pts_roof = [(-5.84, 0.00), (-5.84, -1.80)]
    for i in range(1, 36):
        a = math.radians(180.0 + 180.0 * (i / 36.0))
        pts_roof.append((cx + (R - 0.34) * math.cos(a), cy + (R - 0.34) * math.sin(a)))
    pts_roof.extend([(-0.34, -1.80), (-0.34, 0.00)])
    create_extruded_poly(col, "Torre_Losa_Azotea", pts_roof, 8.92, 9.198, mats["impermeable_techo_rojo"], m_blue)

    pts_rail = [(-6.06, -0.05), (-6.06, -1.80)]
    for i in range(1, 32):
        a = math.radians(180.0 + 180.0 * (i / 32.0))
        pts_rail.append((cx + (R - 0.12) * math.cos(a), cy + (R - 0.12) * math.sin(a)))
    pts_rail.extend([(-0.12, -1.80), (-0.12, -0.05)])
    bm_tr = bmesh.new()
    add_railing_polyline_bm(bm_tr, pts_rail, z_base=Z_TORRE_TOP, h=0.95, post_step=1.10)
    finalize_bm(bm_tr, "Torre_Barandal_Circular", m_rail_rojo, col, smooth=True)

    # 5. Escalera interior curva U + Hall PB + Tableros eléctricos se construyen con detalle fotogramétrico
    # en `scripts/interior_fachada_360.py` (colección `07b_Int_Recorrido_Aeropuerto`, zonas INT-1 e INT-2).


def build_sector_2_torre_y_espina_twr(mats: dict[str, bpy.types.Material], tpl_outdoor_ac=None) -> None:
    col = make_col("02_Ext_Torre_Vidrio_y_TWR")
    m_blue = mats["azul_fachada"]
    m_rustic = mats["azul_twr_rustico"]
    m_red = mats["rojo_baer"]
    m_red_metal = mats["rojo_oxido_metal"]
    m_col_gris = mats["columna_gris_grafito"]
    m_alero_gris = mats["concreto_alero_gris"]
    m_entrec = mats["entrecalle_gris"]
    m_conc = mats["concreto_patio"]
    m_roof_rojo = mats["impermeable_techo_rojo"]
    m_blk = mats["aluminio_negro"]
    m_vazul = mats["vidrio_azul"]
    m_vtwr = mats["vidrio_twr"]
    m_rail = mats["acero_barandal"]

    # 2A. Torre Semicilíndrica de Vidrio + Escalera Curva U de 26 peldaños
    build_semicylindrical_glass_tower(col, mats)

    # 2B. Planta Alta Este y Espina Central (Z = 4.20..8.40) + Terraza Sur de Aula Charlie (4.60x4.25 m reales)
    create_box(
        col, "PA_Charlie_Terraza_Losa", 0.005, 5.845, 0.355, 4.60, Z_PATIO_AC, Z_ROOF_PB_CANAL, m_blue,
        face_mats={"+Z": m_roof_rojo},
    )
    # Split AC vertical en cara Este de PA_Este_Aula_Charlie (X = 4.60, Y ~ 5.55) con soportes L y tubería blanca
    if tpl_outdoor_ac is not None:
        spawn_instance(
            "PA_Charlie_East_Condensadora_AC",
            tpl_outdoor_ac,
            col,
            pos=(4.58, 5.55, 5.15),
            rot_deg=(90.0, 0.0, 90.0),
            scale=0.78,
        )
    else:
        create_box(col, "PA_Charlie_East_Condensadora_AC", 4.60, 4.92, 5.15, 5.95, 4.80, 5.48, mats["gris_industrial"], bevel=0.01)
    bm_acs = bmesh.new()
    for by_ac in (5.26, 5.84):
        bmesh.ops.create_cube(bm_acs, size=1.0, matrix=Matrix.Translation((4.62, by_ac, 4.67)) @ Matrix.Diagonal((0.04, 0.05, 0.30, 1.0)))
        bmesh.ops.create_cube(bm_acs, size=1.0, matrix=Matrix.Translation((4.75, by_ac, 4.79)) @ Matrix.Diagonal((0.30, 0.05, 0.04, 1.0)))
    finalize_bm(bm_acs, "PA_Charlie_East_AC_Soportes", mats["gris_industrial"], col, smooth=False)
    bm_acl = bmesh.new()
    add_cyl_bm(bm_acl, Vector((4.74, 5.95, 5.18)), Vector((4.68, 5.95, 5.46)), 0.022, segs=8)
    add_cyl_bm(bm_acl, Vector((4.68, 5.95, 5.46)), Vector((4.62, 5.95, 5.75)), 0.022, segs=8)
    finalize_bm(bm_acl, "PA_Charlie_East_AC_Tuberia", mats["plafon_blanco"], col, smooth=True)

    # Bloque Aula Charlie (X in [0.00, 4.60], Y in [4.60, 8.40], Z = 3.75..8.40 — plano oficial 6.40x3.60 m):
    # 3 nichos cuadrados profundos (0.36 m), repisa horizontal continua abajo, paneles azules cerrados, SIN cejas (P24 / VID01 t=69.53s)
    create_box(
        col, "PA_Este_Aula_Charlie_Cuerpo", 0.00, 4.60, 4.96, 8.40, Z_PATIO_AC, Z_PA_CHARLIE_TOP, m_blue, face_mats={"+Z": m_roof_rojo}
    )
    create_box(col, "PA_Charlie_Frente_Inf", 0.00, 4.60, 4.60, 4.96, Z_PATIO_AC, 5.65, m_blue)
    create_box(col, "PA_Charlie_Frente_Sup", 0.00, 4.60, 4.60, 4.96, 6.65, Z_PA_CHARLIE_TOP, m_blue, face_mats={"+Z": m_roof_rojo})
    for tag, px0, px1 in (("P0", 0.00, 0.46), ("P1", 1.34, 1.62), ("P2", 2.50, 2.78), ("P3", 3.66, 4.60)):
        create_box(col, f"PA_Charlie_Frente_{tag}", px0, px1, 4.60, 4.96, 5.65, 6.65, m_blue)
    for idx, (vx0, vx1) in enumerate(((0.46, 1.34), (1.62, 2.50), (2.78, 3.66)), start=1):
        create_box(col, f"PA_Charlie_Nicho_Fondo_{idx}", vx0 + 0.002, vx1 - 0.002, 4.92, 4.958, 5.652, 6.648, m_blue)
        cx_n = 0.5 * (vx0 + vx1)
        create_box(col, f"PA_Charlie_Nicho_Parteluz_V_{idx}", cx_n - 0.015, cx_n + 0.015, 4.89, 4.92, 5.66, 6.64, m_blue)
        create_box(col, f"PA_Charlie_Nicho_Parteluz_H_{idx}", vx0 + 0.01, vx1 - 0.01, 4.89, 4.92, 6.135, 6.165, m_blue)
    # Repisa continua inferior bajo los 3 nichos + 2 entrecalles gris claro alineadas con PA_Espina (7.05 / 8.05 m) + talud 45°
    create_box(col, "PA_Charlie_Repisa_Inf", 0.00, 4.60, 4.48, 4.64, 5.52, 5.65, m_blue)
    for z_ent in (7.05, 8.05):
        create_box(col, f"PA_Charlie_Entrecalle_{z_ent:.2f}", 0.002, 4.60, 4.588, 4.602, z_ent - 0.015, z_ent + 0.015, m_entrec)
        create_box(col, f"PA_Charlie_Entrecalle_E_{z_ent:.2f}", 4.598, 4.612, 4.60, 8.40, z_ent - 0.015, z_ent + 0.015, m_entrec)
    bm_tal = bmesh.new()
    tx0, tx1 = -6.18, -3.85
    ty0, ty1 = 8.40, 9.40
    tz_b, tz_hi, tz_lo = Z_PRETIL_PB, Z_PA_CHARLIE_TOP, Z_PA_DESCANSO1_TOP
    v00b = bm_tal.verts.new((tx0, ty0, tz_b))
    v10b = bm_tal.verts.new((tx1, ty0, tz_b))
    v11b = bm_tal.verts.new((tx1, ty1, tz_b))
    v01b = bm_tal.verts.new((tx0, ty1, tz_b))
    v00t = bm_tal.verts.new((tx0, ty0, tz_hi))
    v10t = bm_tal.verts.new((tx1, ty0, tz_hi))
    v11t = bm_tal.verts.new((tx1, ty1, tz_lo))
    v01t = bm_tal.verts.new((tx0, ty1, tz_lo))
    f_slope = bm_tal.faces.new((v00t, v10t, v11t, v01t))
    f_slope.material_index = 1
    bm_tal.faces.new((v01b, v11b, v11t, v01t)).material_index = 0
    bm_tal.faces.new((v10b, v11b, v11t, v10t)).material_index = 0
    bm_tal.faces.new((v00b, v00t, v01t, v01b)).material_index = 0
    bm_tal.faces.new((v00b, v10b, v10t, v00t)).material_index = 0
    bm_tal.faces.new((v00b, v01b, v11b, v10b)).material_index = 0
    finalize_bm(bm_tal, "PA_Charlie_Transicion_Talud", (m_blue, m_roof_rojo), col, smooth=False)

    # Descanso 1 — Pasillo cubierto (X in [-6.00, -3.95]) + Terraza roja abierta a ras (X in [-3.95, 0.00]), Y in [8.40, 19.20]
    create_box(col, "PA_Descanso1_Piso", -6.00, -3.95, 8.40, 19.20, Z_PRETIL_PB, 4.61, m_conc)
    create_box(col, "PA_Descanso1_Muro_Bajo", -6.18, -5.98, 8.40, 19.20, 4.61, 6.05, m_col_gris)
    create_box(col, "PA_Descanso1_Muro_Alto", -6.18, -5.98, 8.40, 19.20, 6.05, 7.20, mats["plafon_blanco"])
    create_box(
        col, "PA_Descanso1_Cubierta", -6.18, -3.85, 8.40, 19.20, 7.20, Z_PA_DESCANSO1_TOP, m_blue,
        face_mats={"+Z": m_roof_rojo, "-Z": mats["plafon_blanco"]},
    )
    for idx, cy_col in enumerate((12.00, 15.60), start=1):
        create_cylinder(col, f"PA_Descanso1_Columna_Gris_{idx:02d}", -4.05, cy_col, 4.61, 7.20, 0.14, m_col_gris, segs=28)
    # Luminarias lineales reales suspendidas de Descanso 1 / Pasillo 12 se construyen en INT-5A (interior_fachada_360.py)
    # Portal Norte de Descanso 1 despejado (sin cajas negras ni puerta falsa) para conexión continua con Pasillo 12 (INT-5A)
    create_box(col, "PA_Descanso1_Terraza_Roja", -3.95, 0.00, 8.40, 19.20, Z_PATIO_AC, 4.61, m_blue, face_mats={"+Z": m_roof_rojo})
    create_box(col, "PA_Descanso1_Borde_Impermeable", -3.98, -3.92, 8.40, 19.20, 4.61, 4.635, m_roof_rojo)
    create_box(
        col, "PA_Descanso1_Murete_Este", 0.00, 0.20, 8.40, 19.20, Z_PATIO_AC, 5.36, m_blue,
        face_mats={"-X": mats["murete_gris_terracota"]},
    )
    create_box(col, "PA_Descanso1_Murete_Albardilla", -0.03, 0.23, 8.38, 19.22, 5.36, 5.46, m_alero_gris)
    bm_d1r = bmesh.new()
    # Tramo Oeste junto a borde pasillo (X = -3.92, Y in [18.20, 19.18])
    for by_r in (18.20, 18.40, 18.60, 18.80, 19.00, 19.18):
        add_cyl_bm(bm_d1r, Vector((-3.92, by_r, 4.61)), Vector((-3.92, by_r, 7.20)), 0.014, segs=8)
    for hz_r in (4.65, 5.90, 7.15):
        add_cyl_bm(bm_d1r, Vector((-3.92, 18.20, hz_r)), Vector((-3.92, 19.18, hz_r)), 0.016, segs=8)
    # Tramo Sur sobre zanca de Tramo 1 (Y = 19.14, X in [-3.90, -1.65])
    for k_r in range(11):
        bx_r = -3.90 + k_r * 0.22
        z_str = 4.61 + ((bx_r - (-3.90)) / (-0.80 - (-3.90))) * (Z_P2_TERRAZA - 4.61)
        if z_str < 7.12:
            add_cyl_bm(bm_d1r, Vector((bx_r, 19.14, max(4.65, z_str))), Vector((bx_r, 19.14, 7.20)), 0.013, segs=6)
    add_cyl_bm(bm_d1r, Vector((-3.90, 19.14, 7.18)), Vector((-1.65, 19.14, 7.18)), 0.018, segs=8)
    add_cyl_bm(bm_d1r, Vector((-3.90, 19.14, 5.90)), Vector((-2.72, 19.14, 5.90)), 0.014, segs=8)
    finalize_bm(bm_d1r, "PA_Descanso1_Reja_Norte", m_red_metal, col, smooth=True)

    # Espina central Planta Alta AHUECADA preservando bbox exacto [-6.178..-0.28, 0.00..8.40, 4.20..9.20]
    # para alojar Hall Azul PB (INT-1), Vestíbulo PA (INT-3A) y arranque de Pasillo 12 (INT-5A)
    create_hollow_parts_bm(
        col,
        "PA_Espina_Central",
        [
            (-6.178, -0.28, 0.00, 8.40, 8.14, Z_TORRE_TOP),       # Losa techo superior (roja +Z)
            (-6.178, -5.98, 4.55, 8.40, Z_ROOF_PB_CANAL, 8.14),   # Muro Oeste macizo (despeja Pasillo Principal PA Y=2.25..4.55)
            (-3.91, -0.28, 4.60, 8.40, Z_ROOF_PB_CANAL, 8.14),    # Cuerpo Este tras Pasillo 12 (Aula Charlie interior cerrado)
            (-3.91, -0.28, 0.55, 4.60, Z_ROOF_PB_CANAL, 4.38),    # Losa base bajo Vestíbulo PA (despeja escalera hasta Y=0.55)
            (-6.178, -3.91, 0.55, 8.40, Z_ROOF_PB_CANAL, 4.38),   # Losa base bajo Pasillo 12 / llegada escalera
        ],
        m_blue,
        face_mats={"+Z": m_roof_rojo},
    )
    create_box(col, "PA_Espina_Este_Banda_Sup", -0.28, 0.00, 0.355, 4.60, 6.40, Z_TORRE_TOP, m_blue, face_mats={"+Z": m_roof_rojo})
    create_box(col, "PA_Espina_Este_Sobre_Pretil", -0.28, -0.002, 0.005, 0.355, Z_IUAC_PRETIL, Z_TORRE_TOP, m_blue, face_mats={"+Z": m_roof_rojo})
    create_box(col, "PA_Espina_Este_Norte_Charlie", -0.28, -0.002, 4.60, 8.40, Z_ROOF_PB_CANAL, Z_TORRE_TOP, m_blue, face_mats={"+Z": m_roof_rojo})
    create_box(col, "PA_Espina_Este_Pilar_Sur", -0.28, 0.00, 0.355, 0.78, Z_ROOF_PB_CANAL, 6.40, m_blue)
    create_box(col, "PA_Espina_Este_Antepecho_Win", -0.28, 0.00, 0.78, 3.18, Z_ROOF_PB_CANAL, 4.78, m_blue)
    create_box(col, "PA_Espina_Este_Dintel_Win", -0.28, 0.00, 0.78, 3.18, 6.32, 6.40, m_blue)
    create_box(col, "PA_Espina_Este_Pilar_Med", -0.28, 0.00, 3.18, 3.74, Z_ROOF_PB_CANAL, 6.40, m_blue)
    create_box(col, "PA_Espina_Este_Umbral_Pta", -0.28, 0.00, 3.74, 4.50, Z_ROOF_PB_CANAL, 4.35, m_blue)
    create_box(col, "PA_Espina_Este_Jamba_Norte", -0.28, 0.00, 4.50, 4.60, Z_ROOF_PB_CANAL, 6.40, m_blue)
    create_framed_window_x(col, "PA_Terr_Ventanal_3Panos", -0.18, 0.78, 3.18, 4.78, 6.32, 3, m_col_gris, m_vazul, frame_t=0.045, mat_glass_in=mats["vidrio_azul_int"], in_face="-X")
    m_puerta_azul = mats["puerta_metalica_azul"]
    create_box(col, "PA_Terr_Puerta_Marco_S", -0.22, -0.13, 3.74, 3.788, 4.35, 6.40, m_puerta_azul, bevel=0.004)
    create_box(col, "PA_Terr_Puerta_Marco_N", -0.22, -0.13, 4.452, 4.50, 4.35, 6.40, m_puerta_azul, bevel=0.004)
    create_box(col, "PA_Terr_Puerta_Marco_Sup", -0.22, -0.13, 3.74, 4.50, 6.352, 6.40, m_puerta_azul, bevel=0.004)

    # Hoja metálica azul pintada entablerada (2 paneles con relieve y biseles)
    bm_hoja = bmesh.new()
    def _add_hoja_box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> None:
        mat_b = (
            Matrix.Translation(((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5))
            @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1.0))
        )
        bmesh.ops.create_cube(bm_hoja, size=1.0, matrix=mat_b)

    # Núcleo base de la hoja
    _add_hoja_box(-0.205, -0.165, 3.788, 4.452, 4.365, 6.352)
    # Montantes y travesaños perimetrales + travesaño medio (X = -0.165..-0.150)
    _add_hoja_box(-0.165, -0.150, 3.788, 3.895, 4.365, 6.352)  # Montante Sur (bisagras)
    _add_hoja_box(-0.165, -0.150, 4.345, 4.452, 4.365, 6.352)  # Montante Norte (cerradura)
    _add_hoja_box(-0.165, -0.150, 3.895, 4.345, 4.365, 4.495)  # Zócalo inferior
    _add_hoja_box(-0.165, -0.150, 3.895, 4.345, 5.190, 5.340)  # Travesaño medio
    _add_hoja_box(-0.165, -0.150, 3.895, 4.345, 6.232, 6.352)  # Cabezal superior
    # Tableros interiores en relieve dentro de los 2 nichos (X = -0.165..-0.156)
    _add_hoja_box(-0.165, -0.156, 3.925, 4.315, 4.525, 5.160)  # Panel inferior
    _add_hoja_box(-0.165, -0.156, 3.925, 4.315, 5.370, 6.202)  # Panel superior
    bmesh.ops.bevel(bm_hoja, geom=list(bm_hoja.edges), offset=0.003, segments=2, affect="EDGES")
    finalize_bm(bm_hoja, "PA_Terr_Puerta_Hoja", [m_puerta_azul], col, smooth=False)

    # 3 bisagras cilíndricas de acero inoxidable (lado Sur Y=3.788, izquierda vista desde la terraza)
    bm_bis = bmesh.new()
    for z_bis in (4.68, 5.36, 6.04):
        add_cyl_bm(bm_bis, Vector((-0.146, 3.788, z_bis - 0.0425)), Vector((-0.146, 3.788, z_bis + 0.0425)), 0.011, segs=14)
    finalize_bm(bm_bis, "PA_Terr_Puerta_Bisagras", [mats["aluminio_plata"]], col, smooth=True)

    # Perilla esférica metálica + roseta + cilindro de cerrojo (lado Norte Y=4.390, derecha vista desde la terraza)
    bm_per = bmesh.new()
    add_cyl_bm(bm_per, Vector((-0.150, 4.390, 5.27)), Vector((-0.140, 4.390, 5.27)), 0.036, segs=24)  # Roseta
    add_cyl_bm(bm_per, Vector((-0.140, 4.390, 5.27)), Vector((-0.112, 4.390, 5.27)), 0.013, segs=18)  # Vástago
    mat_knob = Matrix.Translation((-0.092, 4.390, 5.27)) @ Matrix.Diagonal((0.78, 1.0, 1.0, 1.0))
    bmesh.ops.create_uvsphere(bm_per, u_segments=20, v_segments=14, radius=0.029, matrix=mat_knob)
    add_cyl_bm(bm_per, Vector((-0.150, 4.390, 5.40)), Vector((-0.132, 4.390, 5.40)), 0.025, segs=20)  # Cerrojo superior
    finalize_bm(bm_per, "PA_Terr_Puerta_Perilla", [mats["aluminio_plata"]], col, smooth=True)
    create_box(col, "PA_Terr_Puerta_Cerradura_Ranura", -0.132, -0.129, 4.388, 4.392, 5.391, 5.409, mats["negro_interior"])
    create_box(col, "PA_Terr_Puerta_Escalon", 0.00, 0.24, 3.70, 4.54, Z_ROOF_PB_CANAL, 4.35, m_blue, bevel=0.008)
    for z_ent in (7.05, 8.05):
        create_box(col, f"PA_Espina_Este_Entrecalle_{z_ent:.2f}", 0.002, 0.012, 0.005, 4.602, z_ent - 0.015, z_ent + 0.015, m_entrec)

    # Losa continua de transición entre PA_Central (Y=3.50, Z=9.05) y Nave_Central (Y=5.50, Z=8.70) — AHUECADA para no bloquear Pasillo Principal PA (INT-3B)
    create_hollow_parts_bm(
        col,
        "PA_Central_Transicion_Losa",
        [
            (-20.15, -6.18, 3.50, 5.50, 8.14, Z_PA_NAVE_LOSA),   # Cubierta superior roja
            (-20.15, -6.18, 4.62, 5.50, Z_PRETIL_PB, 8.14),      # Muro Norte de fondo del pasillo
            (-20.15, -6.18, 3.50, 4.62, Z_PRETIL_PB, 4.455),     # Labio inferior rasante (conserva bbox exacto)
        ],
        m_blue,
        face_mats={"+Z": m_roof_rojo},
    )

    # 2C. TORRE ANTIGUA SEGÚN PLANOS MEDIDOS A MANO (Piso 2 Y=[19.20, 33.30] + Mirador [33.30, 38.00])
    # Piso2_Base_Bloque AHUECADO preservando bbox exacto [-6.00..0.20, 19.20..23.40, 3.75..8.00]
    # y despejando Pasillo 12 (X in [-6.00, -3.95], Z in [4.61, 7.20])
    create_hollow_parts_bm(
        col,
        "Piso2_Base_Bloque",
        [
            (-6.00, 0.20, 19.20, 23.40, Z_PATIO_AC, 4.52),        # Losa inferior
            (-6.00, 0.20, 19.20, 23.40, 7.22, Z_P2_TERRAZA),      # Losa superior roja (terraza P2)
            (-3.64, 0.20, 19.20, 23.40, 4.52, 7.22),              # Volumen Este tras nichos profundos de Pasillo 12 (con ventanas Este)
        ],
        m_rustic,
        face_mats={"+Z": m_roof_rojo},
    )
    create_framed_window_x(col, "Piso2_Base_Vent_Este_01", 0.20, 21.15, 22.00, 6.20, 6.88, 2, m_blk, m_vazul, frame_t=0.03)
    create_framed_window_x(col, "Piso2_Base_Vent_Este_02", 0.20, 22.35, 23.00, 6.20, 6.88, 1, m_blk, m_vazul, frame_t=0.03)

    # ESCALERA EXTERIOR ROJA TRAMO 1 (Adosada a cara Sur Y=19.20 subiendo en +X: Z=4.61 -> 8.00 + Descanso enrasado SE)
    bm_t1 = bmesh.new()
    x1_s, x1_e = -3.90, -0.80
    z1_s, z1_e = 4.61, Z_P2_TERRAZA
    for sy_t1 in (18.22, 19.14):
        add_cyl_bm(bm_t1, Vector((x1_s, sy_t1, z1_s)), Vector((x1_e, sy_t1, z1_e - 0.04)), 0.042, segs=8)
    n_t1 = 15
    for k in range(n_t1):
        px_t1 = x1_s + (k + 0.5) * ((x1_e - x1_s) / n_t1)
        pz_t1 = z1_s + (k + 1) * ((z1_e - z1_s) / n_t1)
        m_step = Matrix.Translation((px_t1, 18.68, pz_t1 - 0.02)) @ Matrix.Diagonal((0.207, 0.92, 0.036, 1.0))
        bmesh.ops.create_cube(bm_t1, size=1.0, matrix=m_step)
    # Descanso superior 1.00 m x 1.00 m enrasado con cara Este (X in [-0.80, +0.20], Y in [18.20, 19.20]) + poste único sobre albardilla + riostras
    m_land1 = Matrix.Translation((-0.30, 18.70, Z_P2_TERRAZA - 0.04)) @ Matrix.Diagonal((1.00, 1.00, 0.08, 1.0))
    bmesh.ops.create_cube(bm_t1, size=1.0, matrix=m_land1)
    add_cyl_bm(bm_t1, Vector((0.10, 18.22, 5.46)), Vector((0.10, 18.22, Z_P2_TERRAZA)), 0.045, segs=10)
    add_cyl_bm(bm_t1, Vector((0.10, 18.22, 7.92)), Vector((0.10, 19.24, 7.35)), 0.025, segs=8)
    # Barandal inclinado de 4 rieles + postes + celosia diagonal
    for rz_off in (0.24, 0.48, 0.72, 0.96):
        add_cyl_bm(bm_t1, Vector((x1_s, 18.22, z1_s + rz_off)), Vector((x1_e, 18.22, z1_e + rz_off)), 0.018, segs=8)
        add_cyl_bm(bm_t1, Vector((x1_s, 19.14, z1_s + rz_off)), Vector((x1_e, 19.14, z1_e + rz_off)), 0.016, segs=8)
    for k_p in range(5):
        fp = k_p / 4.0
        px_p = x1_s + fp * (x1_e - x1_s)
        pz_p = z1_s + fp * (z1_e - z1_s)
        add_cyl_bm(bm_t1, Vector((px_p, 18.22, pz_p)), Vector((px_p, 18.22, pz_p + 0.96)), 0.018, segs=8)
        if k_p < 4:
            px_pn = x1_s + ((k_p + 1) / 4.0) * (x1_e - x1_s)
            pz_pn = z1_s + ((k_p + 1) / 4.0) * (z1_e - z1_s)
            add_cyl_bm(bm_t1, Vector((px_p, 18.22, pz_p)), Vector((px_pn, 18.22, pz_pn + 0.96)), 0.012, segs=6)
    add_railing_polyline_bm(
        bm_t1, [(-0.80, 18.22), (0.18, 18.22), (0.18, 19.20)], z_base=Z_P2_TERRAZA, h=0.96, post_step=0.55,
    )
    finalize_bm(bm_t1, "Torre_Escalera_Roja_Tramo1", m_red_metal, col, smooth=False)

    # JAULA DE SEGURIDAD ROJA PISO 2 AL BORDE SUR REAL (Y = 19.25 m, X in [-3.85, +0.18], h = 2.20 m + puerta abatible; FOTO_163217 / VID02 e_010, b_01..b_08)
    bm_j2 = bmesh.new()
    z_j0, z_j1 = Z_P2_TERRAZA, Z_P2_TERRAZA + 2.20
    # Cara Sur extendida hasta el borde de PA_Descanso1_Cubierta (X in [-3.85, -0.82], Y = 19.25, 16 vanos / 15 barrotes internos)
    jx_w, jx_gate = -3.85, -0.82
    add_cyl_bm(bm_j2, Vector((jx_w, 19.25, z_j0)), Vector((jx_w, 19.25, z_j1)), 0.026, segs=8)
    for k_jx in range(1, 16):
        jx = jx_w + k_jx * ((jx_gate - jx_w) / 16.0)
        add_cyl_bm(bm_j2, Vector((jx, 19.25, z_j0)), Vector((jx, 19.25, z_j1)), 0.012, segs=6)
    add_cyl_bm(bm_j2, Vector((jx_w, 19.25, z_j0 + 0.02)), Vector((jx_gate, 19.25, z_j0 + 0.02)), 0.020, segs=6)
    for jz in (z_j0 + 0.44, z_j0 + 0.88, z_j0 + 1.32, z_j0 + 1.76):
        add_cyl_bm(bm_j2, Vector((jx_w, 19.25, jz)), Vector((jx_gate, 19.25, jz)), 0.010, segs=6)
    add_cyl_bm(bm_j2, Vector((jx_w, 19.25, z_j1)), Vector((jx_gate, 19.25, z_j1)), 0.024, segs=8)
    # Puerta abatible roja en borde Sur (X in [-0.82, +0.16], Y = 19.25)
    add_cyl_bm(bm_j2, Vector((-0.82, 19.25, z_j0)), Vector((-0.82, 19.25, z_j1)), 0.028, segs=8)
    add_cyl_bm(bm_j2, Vector((0.16, 19.25, z_j0)), Vector((0.16, 19.25, z_j1)), 0.028, segs=8)
    add_cyl_bm(bm_j2, Vector((-0.82, 19.25, z_j1)), Vector((0.16, 19.25, z_j1)), 0.028, segs=8)
    for k_pg in range(6):
        gx = -0.70 + k_pg * 0.16
        add_cyl_bm(bm_j2, Vector((gx, 19.25, z_j0)), Vector((gx, 19.25, z_j1 - 0.04)), 0.013, segs=6)
    for gz in (z_j0 + 0.55, z_j0 + 1.10, z_j0 + 1.65):
        add_cyl_bm(bm_j2, Vector((-0.80, 19.25, gz)), Vector((0.14, 19.25, gz)), 0.014, segs=6)
    bmesh.ops.create_cube(bm_j2, size=1.0, matrix=Matrix.Translation((-0.76, 19.25, 9.05)) @ Matrix.Diagonal((0.10, 0.04, 0.20, 1.0)))
    # Cara Este (X = +0.18, Y in [19.25, 23.35], 8 horizontales)
    for k_eh in range(8):
        hz_e = z_j0 + 0.28 + k_eh * ((z_j1 - (z_j0 + 0.28)) / 7.0)
        add_cyl_bm(bm_j2, Vector((0.18, 19.25, hz_e)), Vector((0.18, 23.35, hz_e)), 0.016, segs=6)
    for jy in (19.25, 20.62, 21.98, 23.35):
        add_cyl_bm(bm_j2, Vector((0.18, jy, z_j0)), Vector((0.18, jy, z_j1)), 0.022, segs=8)
    finalize_bm(bm_j2, "Piso2_Jaula_Seguridad_Roja", m_red_metal, col, smooth=False)

    # PUERTA INTERIOR PISO 2 + PLATAFORMA ELEVADA ESTRIADA (Z = 8.52) + 3 PELDAÑOS (sin fondo negro falso; comunica con INT-6)
    bm_p2p = bmesh.new()
    bmesh.ops.create_cube(bm_p2p, size=1.0, matrix=Matrix.Translation((-0.66, 22.78, 8.48)) @ Matrix.Diagonal((1.16, 1.20, 0.08, 1.0)))
    for lx_p in (-1.20, -0.12):
        add_cyl_bm(bm_p2p, Vector((lx_p, 22.18, Z_P2_TERRAZA)), Vector((lx_p, 22.18, 8.46)), 0.028, segs=8)
        # Zanca lateral inclinando desde el frente de la plataforma hasta el piso de Piso 2 (elimina peldaños flotantes)
        add_cyl_bm(bm_p2p, Vector((lx_p, 22.18, 8.44)), Vector((lx_p, 21.34, Z_P2_TERRAZA + 0.02)), 0.026, segs=8)
    for k_sp in range(3):
        py_sp = 22.02 - k_sp * 0.25
        pz_sp = 8.38 - k_sp * 0.13
        bmesh.ops.create_cube(bm_p2p, size=1.0, matrix=Matrix.Translation((-0.68, py_sp, pz_sp)) @ Matrix.Diagonal((1.05, 0.24, 0.036, 1.0)))
    add_cyl_bm(bm_p2p, Vector((-0.15, 22.18, 8.52 + 0.92)), Vector((-0.15, 21.35, Z_P2_TERRAZA + 0.85)), 0.020, segs=8)
    add_cyl_bm(bm_p2p, Vector((-0.15, 21.35, Z_P2_TERRAZA)), Vector((-0.15, 21.35, Z_P2_TERRAZA + 0.85)), 0.020, segs=8)
    # Reja puerta interior (Y = 23.37)
    for k_ig in range(7):
        gx_i = -1.14 + k_ig * 0.155
        add_cyl_bm(bm_p2p, Vector((gx_i, 23.37, 8.52)), Vector((gx_i, 23.37, 10.48)), 0.014, segs=6)
    for gz_i in (8.55, 9.15, 9.75, 10.46):
        add_cyl_bm(bm_p2p, Vector((-1.18, 23.37, gz_i)), Vector((-0.18, 23.37, gz_i)), 0.016, segs=6)
    finalize_bm(bm_p2p, "Piso2_Puerta_Interior_Plataforma", m_red_metal, col, smooth=False)

    # ESCALERA EXTERIOR ROJA TRAMO 2: posada sobre borde Oeste de la plataforma roja (X=-1.24, Z=8.52)
    # y terminando enrasada con la pared Oeste de Piso3_Terraza_Sur (descanso X in [-6.20, -5.20], Z=11.80)
    bm_t2 = bmesh.new()
    t2_x0, t2_x1 = -1.24, -5.20
    t2_z0, t2_z1 = 8.52, Z_P3_TERRAZA
    for sy_t2 in (22.42, 23.32):
        add_cyl_bm(bm_t2, Vector((t2_x0, sy_t2, t2_z0 - 0.04)), Vector((t2_x1, sy_t2, t2_z1 - 0.04)), 0.042, segs=8)
    n_t2 = 15
    for k in range(n_t2):
        px_t2 = t2_x0 + (k + 0.5) * ((t2_x1 - t2_x0) / n_t2)
        pz_t2 = t2_z0 + (k + 1) * ((t2_z1 - t2_z0) / n_t2)
        m_step2 = Matrix.Translation((px_t2, 22.87, pz_t2 - 0.02)) @ Matrix.Diagonal((0.26, 0.85, 0.036, 1.0))
        bmesh.ops.create_cube(bm_t2, size=1.0, matrix=m_step2)
    # Descanso superior enrasado con borde Oeste de Piso3_Terraza_Sur (X in [-6.20, -5.20], Y in [22.38, 23.42]) + 2 riostras a muro
    m_land2 = Matrix.Translation((-5.70, 22.90, Z_P3_TERRAZA - 0.04)) @ Matrix.Diagonal((1.00, 1.04, 0.08, 1.0))
    bmesh.ops.create_cube(bm_t2, size=1.0, matrix=m_land2)
    for rx_br in (-5.90, -5.26):
        add_cyl_bm(bm_t2, Vector((rx_br, 22.44, Z_P3_TERRAZA - 0.06)), Vector((rx_br, 23.44, Z_P3_TERRAZA - 0.65)), 0.024, segs=8)
    for rz_off in (0.24, 0.48, 0.72, 0.96):
        add_cyl_bm(bm_t2, Vector((t2_x0, 22.42, t2_z0 + rz_off)), Vector((t2_x1, 22.42, t2_z1 + rz_off)), 0.018, segs=8)
    for k_p2 in range(5):
        fp2 = k_p2 / 4.0
        px_p2 = t2_x0 + fp2 * (t2_x1 - t2_x0)
        pz_p2 = t2_z0 + fp2 * (t2_z1 - t2_z0)
        add_cyl_bm(bm_t2, Vector((px_p2, 22.42, pz_p2)), Vector((px_p2, 22.42, pz_p2 + 0.96)), 0.018, segs=8)
    add_railing_polyline_bm(bm_t2, [(-5.20, 22.42), (-6.16, 22.42), (-6.16, 23.48)], z_base=Z_P3_TERRAZA, h=0.96, post_step=0.80)
    finalize_bm(bm_t2, "Torre_Escalera_Roja_Tramo2", m_red_metal, col, smooth=False)

    # FUSTE PRINCIPAL DE LA TORRE ANTIGUA AHUECADO preservando bbox exacto [-6.00..-0.18, 23.40..33.30, 3.75..11.55]
    # para alojar Paso Norte Pasillo 12 (INT-5A), Escalera Ojo de Buey (INT-6), Pasillo P2 y Sala APP (INT-7)
    create_hollow_parts_bm(
        col,
        "Torre_Antigua_Nucleo_Int",
        [
            (-6.00, -0.18, 23.40, 33.30, Z_PATIO_AC, 4.52),          # Base inferior sólida
            (-6.00, -0.18, 23.40, 33.30, 11.46, Z_P3_TERRAZA - 0.25),# Coronamiento superior
            (-6.00, -3.66, 26.46, 27.20, 4.52, 11.46),               # Macizo Oeste junto a Pasillo P2 / Baño
            (-6.00, -3.95, 23.40, 26.46, 7.90, 11.46),               # Macizo superior Oeste sobre INT-5B y Pasillo 12
            (-6.00, -5.96, 25.45, 26.46, 4.52, 7.90),                # Piel exterior Oeste tras remate Norte de Pasillo 12
            (-6.00, -5.82, 27.20, 28.90, 4.52, 11.46),               # Muro exterior Oeste Sala APP (sur)
            (-6.00, -5.82, 32.60, 33.30, 4.52, 11.46),               # Muro exterior Oeste Sala APP (norte)
            (-6.00, -5.82, 28.90, 32.60, 4.52, 8.80),                # Antepecho Oeste Sala APP
            (-6.00, -5.82, 28.90, 32.60, 10.15, 11.46),              # Dintel Oeste Sala APP
            (-6.00, -5.40, 33.14, 33.30, 8.06, 11.46),               # Muro Norte Mirador izq
            (-4.40, -0.18, 33.14, 33.30, 8.06, 11.46),               # Muro Norte Mirador der
            (-5.40, -4.40, 33.14, 33.30, 10.10, 11.46),              # Dintel Norte Mirador
            (-6.00, -0.18, 27.20, 33.30, 4.52, 7.98),                # Nivel bajo Sala APP (cerrado PB/PA)
            (-3.95, -1.18, 23.40, 23.54, 4.52, 11.46),               # Muro Sur exterior Torre Antigua (Este de Pasillo 12, izq de puerta)
            (-6.00, -3.95, 23.40, 23.54, 7.18, 11.46),               # Dintel Sur exterior sobre acceso a Pasillo 12
            (-1.18, -0.18, 23.40, 23.54, 4.52, 8.52),                # Muro Sur exterior Torre Antigua (bajo puerta)
            (-1.18, -0.18, 23.40, 23.54, 10.50, 11.46),              # Muro Sur exterior Torre Antigua (dintel puerta)
        ],
        m_rustic,
        face_mats={"+Z": m_roof_rojo},
    )
    create_box(col, "Torre_Antigua_Nucleo_Corb_N", -6.00, -0.18, 26.00, 33.30, Z_P3_TERRAZA - 0.25, Z_P3_TERRAZA, m_rustic, face_mats={"+Z": m_roof_rojo})
    # Cara Este frontal (Y in [23.40, 28.05]) con 2 ABERTURAS REALES CIRCULARES (Ojos de Buey Ø=1.12 m en Y=24.82, Z=6.90 y 9.85)
    bm_wall_ob = bmesh.new()
    y_ob = 24.82
    r_ob = 0.56
    n_ob = 24
    for (za, zb, has_hole, z_c) in (
        (Z_PATIO_AC, 6.20, False, 0.0),
        (6.20, 7.60, True, 6.90),
        (7.60, 9.15, False, 0.0),
        (9.15, 10.55, True, 9.85),
        (10.55, Z_P3_TERRAZA - 0.25, False, 0.0),
    ):
        if not has_hole:
            m_b = Matrix.Translation((0.01, 25.725, 0.5 * (za + zb))) @ Matrix.Diagonal((0.38, 4.65, zb - za, 1.0))
            bmesh.ops.create_cube(bm_wall_ob, size=1.0, matrix=m_b)
        else:
            # Combinar 32 ángulos uniformes + los 4 ángulos exactos de las esquinas del paño (cierre hermético sin muescas triangulares)
            y_lo_ob, y_hi_ob = 23.40, 28.05
            raw_angs = [2.0 * math.pi * (k_o / 32.0) for k_o in range(32)]
            for cy_e, cz_e in ((y_lo_ob, za), (y_hi_ob, za), (y_hi_ob, zb), (y_lo_ob, zb)):
                raw_angs.append(math.atan2(cz_e - z_c, cy_e - y_ob) % (2.0 * math.pi))
            raw_angs.sort()
            angs = []
            for a_val in raw_angs:
                if not angs or (a_val - angs[-1]) > 0.005:
                    angs.append(a_val)
            if len(angs) > 1 and (2.0 * math.pi - angs[-1] + angs[0]) <= 0.005:
                angs.pop()
            v_ox_in, v_ox_out = [], []
            v_ix_in, v_ix_out = [], []
            for ang in angs:
                ca, sa = math.cos(ang), math.sin(ang)
                ty_p = ((y_hi_ob - y_ob) if ca > 0 else (y_lo_ob - y_ob)) / ca if abs(ca) > 1e-6 else 1e9
                tz_p = ((zb - z_c) if sa > 0 else (za - z_c)) / sa if abs(sa) > 1e-6 else 1e9
                t_edge = min(abs(ty_p), abs(tz_p))
                ey = max(y_lo_ob, min(y_hi_ob, y_ob + ca * t_edge))
                ez = max(za, min(zb, z_c + sa * t_edge))
                iy = y_ob + ca * r_ob
                iz = z_c + sa * r_ob
                v_ox_out.append(bm_wall_ob.verts.new((0.20, ey, ez)))
                v_ox_in.append(bm_wall_ob.verts.new((-0.18, ey, ez)))
                v_ix_out.append(bm_wall_ob.verts.new((0.20, iy, iz)))
                v_ix_in.append(bm_wall_ob.verts.new((-0.18, iy, iz)))
            m_ob = len(angs)
            for k_o in range(m_ob):
                kn = (k_o + 1) % m_ob
                bm_wall_ob.faces.new((v_ix_out[k_o], v_ox_out[k_o], v_ox_out[kn], v_ix_out[kn]))
                bm_wall_ob.faces.new((v_ox_in[k_o], v_ix_in[k_o], v_ix_in[kn], v_ox_in[kn]))
                bm_wall_ob.faces.new((v_ix_in[k_o], v_ix_out[k_o], v_ix_out[kn], v_ix_in[kn]))
                bm_wall_ob.faces.new((v_ox_out[k_o], v_ox_in[k_o], v_ox_in[kn], v_ox_out[kn]))
    ob_wall_obj = finalize_bm(bm_wall_ob, "Torre_Antigua_Este_OjosBuey_Muro", [m_rustic, mats["plafon_blanco"]], col, smooth=False, tile_size=1.2)
    for _p_ob in ob_wall_obj.data.polygons:
        if _p_ob.normal.x < -0.5:
            _p_ob.material_index = 1
    create_box(col, "Torre_Antigua_Este_Corb_N", -0.18, 0.20, 26.00, 28.05, Z_P3_TERRAZA - 0.25, Z_P3_TERRAZA, m_rustic, face_mats={"+Z": m_roof_rojo})

    bm_ob_mull = bmesh.new()
    bm_ob_gl = bmesh.new()
    for z_c in (6.90, 9.85):
        v_gl = [
            bm_ob_gl.verts.new((-0.15, y_ob + (r_ob - 0.02) * math.cos(2 * math.pi * k / 24), z_c + (r_ob - 0.02) * math.sin(2 * math.pi * k / 24)))
            for k in range(24)
        ]
        bm_ob_gl.faces.new(v_gl)
        add_cyl_bm(bm_ob_mull, Vector((-0.12, y_ob - r_ob, z_c)), Vector((-0.12, y_ob + r_ob, z_c)), 0.022, segs=8)
        add_cyl_bm(bm_ob_mull, Vector((-0.12, y_ob, z_c)), Vector((-0.12, y_ob, z_c - r_ob)), 0.022, segs=8)
        # Aro perimetral metálico negro delgado en cara interior del ojo de buey (VID02_001/004/006)
        n_ring = 24
        for kr in range(n_ring):
            a0_r = 2.0 * math.pi * kr / n_ring
            a1_r = 2.0 * math.pi * (kr + 1) / n_ring
            p0_r = Vector((-0.14, y_ob + (r_ob - 0.010) * math.cos(a0_r), z_c + (r_ob - 0.010) * math.sin(a0_r)))
            p1_r = Vector((-0.14, y_ob + (r_ob - 0.010) * math.cos(a1_r), z_c + (r_ob - 0.010) * math.sin(a1_r)))
            add_cyl_bm(bm_ob_mull, p0_r, p1_r, 0.020, segs=6)
    finalize_bm(bm_ob_mull, "Torre_OjosBuey_Parteluz_T", m_blk, col, smooth=True)
    finalize_bm(bm_ob_gl, "Torre_OjosBuey_Vidrios", mats["vidrio_azul_int"], col, smooth=True)

    for z_ent in (6.20, 8.65, 10.95):
        create_box(col, f"Torre_Este_Entrecalle_{z_ent:.2f}", 0.195, 0.212, 23.40, 33.30, z_ent - 0.015, z_ent + 0.015, m_entrec)
    create_box(col, "Torre_Este_Pilastra_Ductos", 0.20, 0.34, 28.05, 28.65, Z_ROOF_PB_LOW, Z_P3_TERRAZA, m_rustic)
    bm_tp = bmesh.new()
    for py_p in (28.16, 28.32, 28.48):
        add_cyl_bm(bm_tp, Vector((0.36, py_p, Z_ROOF_PB_LOW)), Vector((0.36, py_p, Z_P3_TERRAZA)), 0.028, segs=8)
    finalize_bm(bm_tp, "Torre_Este_Tuberias_Azules", m_rustic, col, smooth=True)
    create_cylinder(col, "Torre_Este_Tuberia_Roja", 0.38, 27.95, Z_ROOF_PB_LOW, Z_P3_TERRAZA, 0.032, m_red_metal, segs=10)
    create_cylinder(col, "Torre_Este_Bajante_PVC_Negro", 0.30, 23.42, 4.75, Z_P2_TERRAZA, 0.042, mats["polietileno_negro"], segs=10)

    # Relieve ciego monumental de 3 paños en flanco APP (Y in [28.65, 33.30], repisa enrasada Z=7.78..8.00, paños 8.00..11.40)
    create_box(col, "Torre_Este_Relieve_Repisa", 0.18, 0.65, 28.68, 33.22, 7.78, Z_P2_TERRAZA, m_rustic)
    create_box(col, "Torre_Este_Relieve_Fondo", -0.18, 0.20, 28.65, 33.30, Z_ROOF_PB_LOW, Z_P3_TERRAZA, m_rustic)
    for idx_pil, (py0, py1) in enumerate(((28.65, 29.00), (30.08, 30.43), (31.52, 31.87), (32.95, 33.30)), start=1):
        create_box(col, f"Torre_Este_Relieve_Pilastra_{idx_pil}", 0.20, 0.52, py0, py1, Z_P2_TERRAZA, 11.40, m_rustic)
    create_box(col, "Torre_Este_Relieve_Dintel", 0.20, 0.52, 28.65, 33.30, 11.40, Z_P3_TERRAZA, m_rustic)

    # Cara Norte Torre Antigua (Y = 33.30): Salida Sala APP abierta con marco rojo óxido hacia Mirador (corcho calibrado en INT-7)
    create_box(col, "Piso2_Puerta_Mirador_D6_MarcoL", -5.42, -5.34, 33.27, 33.38, Z_P2_TERRAZA, 10.10, m_red_metal)
    create_box(col, "Piso2_Puerta_Mirador_D6_MarcoR", -4.46, -4.38, 33.27, 33.38, Z_P2_TERRAZA, 10.10, m_red_metal)
    create_box(col, "Piso2_Puerta_Mirador_D6_MarcoT", -5.42, -4.38, 33.27, 33.38, 10.02, 10.10, m_red_metal)
    create_framed_window_x(col, "Piso2_Ventanal_APP_Oeste", -6.02, 28.90, 32.60, 8.80, 10.15, 3, m_blk, m_vazul, mat_glass_in=mats["vidrio_azul_int"], in_face="+X")

    mir_cx, mir_y_neck = -2.90, 34.45
    mir_rx, mir_ry = 2.95, 3.55
    pts_mir = [(-5.85, 33.30), (-5.85, mir_y_neck)]
    for i in range(1, 48):
        a = math.pi - math.pi * (i / 48.0)
        pts_mir.append((mir_cx + mir_rx * math.cos(a), mir_y_neck + mir_ry * math.sin(a)))
    pts_mir.extend([(0.05, mir_y_neck), (0.05, 33.30)])
    # Base semicircular sólida hasta la azotea Airside inferior (Z_ROOF_PB_LOW = 3.90 m, sin voladizo flotante)
    create_extruded_poly(col, "Piso2_Mirador_Losa", pts_mir, Z_ROOF_PB_LOW, Z_P2_TERRAZA + 0.04, m_roof_rojo, m_rustic)
    pts_mir_ent = [(-5.854, 33.30), (-5.854, mir_y_neck)]
    for i in range(1, 48):
        a = math.pi - math.pi * (i / 48.0)
        pts_mir_ent.append((mir_cx + (mir_rx + 0.008) * math.cos(a), mir_y_neck + (mir_ry + 0.008) * math.sin(a)))
    pts_mir_ent.extend([(0.058, mir_y_neck), (0.058, 33.30)])
    create_extruded_poly(col, "Piso2_Mirador_Entrecalle_6.20", pts_mir_ent, 6.185, 6.215, m_entrec, m_entrec)
    pts_mir_r = [
        (-5.75, 33.35), (-5.75, 33.625), (-5.75, 33.900), (-5.75, 34.175), (-5.75, mir_y_neck),
    ]
    for i in range(1, 36):
        a = math.pi - math.pi * (i / 36.0)
        pts_mir_r.append((mir_cx + (mir_rx - 0.10) * math.cos(a), mir_y_neck + (mir_ry - 0.10) * math.sin(a)))
    pts_mir_r.extend([
        (-0.05, mir_y_neck), (-0.05, 34.175), (-0.05, 33.900), (-0.05, 33.625), (-0.05, 33.35),
    ])
    bm_mr = bmesh.new()
    add_railing_polyline_bm(bm_mr, pts_mir_r, z_base=Z_P2_TERRAZA + 0.04, h=0.98, post_step=0.95)
    finalize_bm(bm_mr, "Piso2_Mirador_Barandal", m_red_metal, col, smooth=True)

    # NAVE CENTRAL — 5 TRAGALUCES TAPIADOS ANCHOS (X in [-21.80, -6.18], Y in [5.50, 23.50], VID02 057/061 + satélite Z20)
    # Losa base Z = 8.70 m + 5 tapas anchas de 2.96 m (paso 3.65 m, rendija 0.69 m) con bordillo retraído y pilastras Este
    create_box(
        col, "Nave_Central_Cubierta_Nervada_Losa", -21.80, -6.18, 5.50, 23.50, Z_PRETIL_PB, Z_PA_NAVE_LOSA, m_blue, face_mats={"+Z": m_roof_rojo}
    )
    create_box(col, "Nave_Central_Murete_Este", -6.28, -6.00, 8.40, 23.50, Z_P2_TERRAZA, Z_PA_NAVE_LOSA - 0.02, m_blue)
    bm_pil_n = bmesh.new()
    for idx_v, vy_b in enumerate((7.20, 10.85, 14.50, 18.15, 21.80), start=1):
        # El tragaluz 05 se retranquea en su esquina Este para despejar la escalera de cruce (Piso2_Escalera_Cruce_4Peldanos)
        x_end_tapa = -7.05 if idx_v == 5 else -6.20
        x_end_alma = -7.25 if idx_v == 5 else -6.55
        create_box(
            col, f"Nave_Central_Viga_Inv_{idx_v:02d}_Alma", -21.65, x_end_alma, vy_b - 1.22, vy_b + 1.22, Z_PA_NAVE_LOSA, 9.12, m_roof_rojo
        )
        create_box(
            col, f"Nave_Central_Viga_Inv_{idx_v:02d}", -21.75, x_end_tapa, vy_b - 1.48, vy_b + 1.48, 9.12, Z_PA_NAVE_NERVADA, m_roof_rojo, bevel=0.015
        )
        if idx_v < 5:
            for py_off in (-1.20, 0.0, 1.20):
                bmesh.ops.create_cube(
                    bm_pil_n, size=1.0,
                    matrix=Matrix.Translation((-6.33, vy_b + py_off, 0.5 * (Z_PA_NAVE_LOSA + 9.12)))
                    @ Matrix.Diagonal((0.18, 0.18, 9.12 - Z_PA_NAVE_LOSA, 1.0)),
                )
    finalize_bm(bm_pil_n, "Nave_Central_Tragaluces_Pilastras_Este", m_roof_rojo, col, smooth=False)
    bm_c4 = bmesh.new()
    for sy_c in (22.15, 22.95):
        add_cyl_bm(bm_c4, Vector((-6.00, sy_c, Z_P2_TERRAZA)), Vector((-6.95, sy_c, Z_PA_NAVE_LOSA + 0.03)), 0.032, segs=8)
        for rz_off in (0.24, 0.48, 0.72, 0.96):
            add_cyl_bm(bm_c4, Vector((-6.00, sy_c, Z_P2_TERRAZA + rz_off)), Vector((-6.95, sy_c, Z_PA_NAVE_LOSA + 0.03 + rz_off)), 0.016, segs=8)
        for px_c4, pz_c4 in ((-6.00, Z_P2_TERRAZA), (-6.48, 0.5 * (Z_P2_TERRAZA + Z_PA_NAVE_LOSA)), (-6.95, Z_PA_NAVE_LOSA + 0.03)):
            add_cyl_bm(bm_c4, Vector((px_c4, sy_c, pz_c4)), Vector((px_c4, sy_c, pz_c4 + 0.96)), 0.018, segs=8)
    for k4 in range(4):
        cx4 = -6.08 - k4 * 0.22
        cz4 = Z_P2_TERRAZA + 0.175 * (k4 + 1)
        m_s4 = Matrix.Translation((cx4, 22.55, cz4 - 0.02)) @ Matrix.Diagonal((0.24, 0.78, 0.035, 1.0))
        bmesh.ops.create_cube(bm_c4, size=1.0, matrix=m_s4)
    add_railing_polyline_bm(bm_c4, [(-6.95, 22.95), (-6.95, 24.40)], z_base=Z_PA_NAVE_LOSA + 0.03, h=0.96, post_step=0.75)
    finalize_bm(bm_c4, "Piso2_Escalera_Cruce_4Peldanos", m_red_metal, col, smooth=False)
    bm_gv = bmesh.new()
    add_cyl_bm(bm_gv, Vector((-5.96, 23.50, 8.40)), Vector((-5.96, 8.44, 8.40)), 0.032, segs=10)
    add_cyl_bm(bm_gv, Vector((-5.96, 8.44, 8.40)), Vector((-3.85, 8.44, 8.40)), 0.032, segs=10)
    add_cyl_bm(bm_gv, Vector((-3.85, 8.44, 8.40)), Vector((-3.85, 8.44, 7.62)), 0.030, segs=10)
    finalize_bm(bm_gv, "Nave_Murete_Tuberia_Verde", mats["tuberia_verde_azotea"], col, smooth=True)

    # Equipo HVAC / manejadora plateada-blanca y gabinete negro en zona Sur de Nave_Central / PA_Central_Transicion_Losa (VID01 f_02095 y VID02 p_10/p_11)
    # Ubicados en Y in [3.65, 5.62] para despejar Nave_Central_Viga_Inv_01 (Y>=5.72) y quedar ocultos tras PA_Central (Z=9.05) desde el estacionamiento frontal
    create_box(col, "Nave_Central_Gabinete_Negro_Sur", -7.55, -6.95, 4.45, 5.20, Z_PA_NAVE_LOSA, Z_PA_NAVE_LOSA + 1.28, mats["negro_interior"], bevel=0.015)
    create_box(col, "Nave_Central_HVAC_Sur_Base", -10.85, -7.80, 3.85, 5.60, Z_PA_NAVE_LOSA, Z_PA_NAVE_LOSA + 0.56, mats["aluminio_ducto_hvac"], bevel=0.02)
    create_cylinder(col, "Nave_Central_HVAC_Sur_Plenum", -9.25, 4.72, Z_PA_NAVE_LOSA + 0.56, Z_PA_NAVE_LOSA + 1.22, 0.90, mats["aluminio_ducto_hvac"], segs=16)
    create_box(col, "Nave_Central_HVAC_Sur_Ducto_E", -8.35, -7.55, 4.05, 5.45, Z_PA_NAVE_LOSA + 0.45, Z_PA_NAVE_LOSA + 1.15, mats["plafon_blanco"], bevel=0.015)
    create_box(col, "Nave_Central_HVAC_Sur_Caja_O", -11.55, -10.85, 4.05, 5.35, Z_PA_NAVE_LOSA, Z_PA_NAVE_LOSA + 1.05, mats["gris_industrial"], bevel=0.015)

    # 2D. PISO 3 — Terraza Superior 2.60 m (Y=[23.40, 26.00]) + Escalera 6 Peldaños (1.10 m) + Pasarela 7.30 m (Y=[26.00, 33.30]) + Cabina TWR (4.40x4.35)
    z_t3_low = Z_P3_TERRAZA
    create_box(col, "Piso3_Terraza_Sur", -6.20, 0.20, 23.40, 26.00, 11.55, z_t3_low, m_roof_rojo, face_mats={"-X": m_rustic, "+X": m_rustic, "-Y": m_rustic})
    create_box(col, "Piso3_Pasarela_Losa", -6.20, 0.20, 26.00, 33.30, z_t3_low, Z_P3_PASARELA - 0.08, m_rustic)
    create_box(col, "Piso3_Pasarela_Losa_Tope", -6.22, 0.22, 25.98, 33.32, Z_P3_PASARELA - 0.08, Z_P3_PASARELA, m_conc)

    bm_st = bmesh.new()
    for sx_z in (-1.65, -0.60):
        add_cyl_bm(bm_st, Vector((sx_z, 24.90, z_t3_low)), Vector((sx_z, 26.00, Z_P3_PASARELA)), 0.044, segs=8)
    for k in range(6):
        sy0 = 24.90 + k * (1.10 / 6.0)
        sz = z_t3_low + (k + 1) * ((Z_P3_PASARELA - z_t3_low) / 6.0)
        m_tr = Matrix.Translation((-1.125, sy0 + 0.095, sz - 0.02)) @ Matrix.Diagonal((1.03, 0.20, 0.042, 1.0))
        bmesh.ops.create_cube(bm_st, size=1.0, matrix=m_tr)
    for rx in (-1.65, -0.60):
        add_cyl_bm(bm_st, Vector((rx, 24.90, z_t3_low)), Vector((rx, 24.90, z_t3_low + 0.96)), 0.022, segs=8)
        add_cyl_bm(bm_st, Vector((rx, 26.00, Z_P3_PASARELA)), Vector((rx, 26.00, Z_P3_PASARELA + 0.96)), 0.022, segs=8)
        add_cyl_bm(bm_st, Vector((rx, 24.90, z_t3_low + 0.96)), Vector((rx, 26.00, Z_P3_PASARELA + 0.96)), 0.024, segs=10)
        add_cyl_bm(bm_st, Vector((rx, 24.90, z_t3_low + 0.50)), Vector((rx, 26.00, Z_P3_PASARELA + 0.50)), 0.018, segs=10)
    finalize_bm(bm_st, "Piso3_Escalera_Metalica", m_red_metal, col, smooth=False)

    bm_p3r = bmesh.new()
    add_railing_polyline_bm(
        bm_p3r, [(-6.08, 23.60), (-6.08, 25.95)],
        z_base=z_t3_low, h=0.96, post_step=1.15, r_rail=0.020, r_post=0.024,
    )
    add_railing_polyline_bm(
        bm_p3r, [(-5.20, 23.48), (0.08, 23.48), (0.08, 25.95)],
        z_base=z_t3_low, h=0.96, post_step=1.40, r_rail=0.020, r_post=0.024,
    )
    add_railing_polyline_bm(
        bm_p3r, [(-1.65, 26.08), (-6.08, 26.08), (-6.08, 33.20), (0.08, 33.20), (0.08, 26.08), (-0.60, 26.08)],
        z_base=Z_P3_PASARELA, h=0.96, post_step=1.40, r_rail=0.022, r_post=0.026,
    )
    finalize_bm(bm_p3r, "Piso3_Pasarela_Barandales", m_red_metal, col, smooth=True)

    # CABINA TWR (X in [-5.25, -0.85] = 4.40 m, Y in [28.15, 32.50] = 4.35 m; márgenes: 2.15 S / 0.80 N / 0.95 O / 1.05 E)
    bx0, bx1 = -5.25, -0.85
    by0, by1 = 28.15, 32.50
    tw = 0.22
    y_door0, y_door1 = 28.39, 29.19
    z_door_top = Z_P3_PASARELA + 2.10
    create_box(col, "TWR_Base_Sur", bx0, bx1, by0, by0 + tw, Z_P3_PASARELA, Z_TWR_BASE_TOP, m_rustic)
    create_box(col, "TWR_Base_Norte", bx0, bx1, by1 - tw, by1, Z_P3_PASARELA, Z_TWR_BASE_TOP, m_rustic)
    create_box(col, "TWR_Base_Este", bx1 - tw, bx1, by0 + tw, by1 - tw, Z_P3_PASARELA, Z_TWR_BASE_TOP, m_rustic)
    create_box(col, "TWR_Base_Oeste_Sur", bx0, bx0 + tw, by0 + tw, y_door0, Z_P3_PASARELA, Z_TWR_BASE_TOP, m_rustic)
    create_box(col, "TWR_Base_Oeste_Norte", bx0, bx0 + tw, y_door1, by1 - tw, Z_P3_PASARELA, Z_TWR_BASE_TOP, m_rustic)
    create_box(col, "TWR_Puerta_Umbral", bx0 - 0.02, bx0 + tw + 0.02, y_door0, y_door1, Z_P3_PASARELA, Z_P3_PASARELA + 0.028, m_conc)
    create_box(col, "TWR_Piso_Interior", bx0 + tw, bx1 - tw, by0 + tw, by1 - tw, Z_P3_PASARELA, Z_P3_PASARELA + 0.08, mats["gris_interior_twr"])
    create_box(col, "TWR_Interior_Antepecho_N", bx0 + 0.24, bx1 - 0.24, by1 - 0.28, by1 - 0.22, Z_P3_PASARELA + 0.08, Z_TWR_BASE_TOP + 0.02, mats["plafon_blanco"])
    create_box(col, "TWR_Interior_Antepecho_E", bx1 - 0.28, bx1 - 0.22, by0 + 0.24, by1 - 0.24, Z_P3_PASARELA + 0.08, Z_TWR_BASE_TOP + 0.02, mats["plafon_blanco"])
    create_box(col, "TWR_Interior_Antepecho_O", bx0 + 0.22, bx0 + 0.28, y_door1 + 0.02, by1 - 0.24, Z_P3_PASARELA + 0.08, Z_TWR_BASE_TOP + 0.02, mats["plafon_blanco"])
    create_box(col, "TWR_Techo_Interior", bx0 - 0.34, bx1 + 0.34, by0 - 0.34, by1 + 0.34, Z_TWR_GLASS_TOP - 0.12, Z_TWR_GLASS_TOP - 0.02, mats["plafon_blanco"])
    for ix, lx_p in enumerate((-4.30, -3.05, -1.80), start=1):
        for iy, ly_p in enumerate((29.30, 31.40), start=1):
            create_box(
                col, f"TWR_Techo_LED_{ix}_{iy}",
                lx_p - 0.38, lx_p + 0.38, ly_p - 0.24, ly_p + 0.24,
                Z_TWR_GLASS_TOP - 0.132, Z_TWR_GLASS_TOP - 0.118, mats["led_techo_twr"],
            )

    flare = 0.46
    tx0, tx1 = bx0 - flare, bx1 + flare
    ty0, ty1 = by0 - flare, by1 + flare
    b_corners = [
        Vector((bx0, by0, Z_TWR_BASE_TOP)),
        Vector((bx1, by0, Z_TWR_BASE_TOP)),
        Vector((bx1, by1, Z_TWR_BASE_TOP)),
        Vector((bx0, by1, Z_TWR_BASE_TOP)),
    ]
    t_corners = [
        Vector((tx0, ty0, Z_TWR_GLASS_TOP)),
        Vector((tx1, ty0, Z_TWR_GLASS_TOP)),
        Vector((tx1, ty1, Z_TWR_GLASS_TOP)),
        Vector((tx0, ty1, Z_TWR_GLASS_TOP)),
    ]

    b30_34 = b_corners[3].lerp(b_corners[0], 0.75)
    t30_34 = t_corners[3].lerp(t_corners[0], 0.75)
    fz_door = (z_door_top - Z_TWR_BASE_TOP) / (Z_TWR_GLASS_TOP - Z_TWR_BASE_TOP)
    p_mull_mid = b30_34.lerp(t30_34, fz_door)
    p_sw_mid = b_corners[0].lerp(t_corners[0], fz_door)

    bm_gl = bmesh.new()
    for i in range(3):
        j = (i + 1) % 4
        bm_gl.faces.new((bm_gl.verts.new(b_corners[i]), bm_gl.verts.new(b_corners[j]), bm_gl.verts.new(t_corners[j]), bm_gl.verts.new(t_corners[i])))
    bm_gl.faces.new((bm_gl.verts.new(b_corners[3]), bm_gl.verts.new(b30_34), bm_gl.verts.new(t30_34), bm_gl.verts.new(t_corners[3])))
    bm_gl.faces.new((bm_gl.verts.new(p_mull_mid), bm_gl.verts.new(p_sw_mid), bm_gl.verts.new(t_corners[0]), bm_gl.verts.new(t30_34)))
    f_d0 = (by1 - y_door0) / (by1 - by0)
    f_d1 = (by1 - y_door1) / (by1 - by0)
    b_d0 = b_corners[3].lerp(b_corners[0], f_d0)
    t_d0 = t_corners[3].lerp(t_corners[0], f_d0)
    p_d0_mid = b_d0.lerp(t_d0, fz_door)
    b_d1 = b_corners[3].lerp(b_corners[0], f_d1)
    t_d1 = t_corners[3].lerp(t_corners[0], f_d1)
    p_d1_mid = b_d1.lerp(t_d1, fz_door)
    bm_gl.faces.new((bm_gl.verts.new(b30_34), bm_gl.verts.new(b_d1), bm_gl.verts.new(p_d1_mid), bm_gl.verts.new(p_mull_mid)))
    bm_gl.faces.new((bm_gl.verts.new(b_d0), bm_gl.verts.new(b_corners[0]), bm_gl.verts.new(p_sw_mid), bm_gl.verts.new(p_d0_mid)))
    p_d0_vtop = Vector((bx0, y_door0, z_door_top))
    p_d1_vtop = Vector((bx0, y_door1, z_door_top))
    bm_gl.faces.new((bm_gl.verts.new(b_d0), bm_gl.verts.new(p_d0_vtop), bm_gl.verts.new(p_d0_mid)))
    bm_gl.faces.new((bm_gl.verts.new(b_d1), bm_gl.verts.new(p_d1_mid), bm_gl.verts.new(p_d1_vtop)))
    obj_twr_gl = finalize_bm(bm_gl, "TWR_Cristales_Inclinados_360", m_vtwr, col, smooth=False, tile_size=1.0)
    sol_g = obj_twr_gl.modifiers.new("Solidify", "SOLIDIFY")
    sol_g.thickness = 0.018

    create_box(
        col, "TWR_Puerta_Capota", p_d0_mid.x, bx0 + 0.08, y_door0 - 0.02, y_door1 + 0.02,
        z_door_top - 0.035, z_door_top + 0.015, m_red_metal, face_mats={"-Z": mats["plafon_blanco"]},
    )
    create_box(col, "TWR_Puerta_Marco_Sur", bx0 + 0.005, bx0 + 0.11, y_door0, y_door0 + 0.048, Z_P3_PASARELA + 0.028, z_door_top - 0.035, m_blk)
    create_box(col, "TWR_Puerta_Marco_Norte", bx0 + 0.005, bx0 + 0.11, y_door1 - 0.048, y_door1, Z_P3_PASARELA + 0.028, z_door_top - 0.035, m_blk)
    create_box(col, "TWR_Puerta_Marco_Cabezal", bx0 + 0.005, bx0 + 0.11, y_door0, y_door1, z_door_top - 0.085, z_door_top - 0.035, m_blk)

    hinge_p = Vector((bx0 + 0.055, y_door0 + 0.048, Z_P3_PASARELA + 0.034))
    leaf_w = (y_door1 - y_door0) - 0.096
    leaf_h = (z_door_top - 0.085) - (Z_P3_PASARELA + 0.034)
    rot_door = Matrix.Translation(hinge_p) @ Euler((0.0, 0.0, math.radians(-3.5)), "XYZ").to_matrix().to_4x4()

    def add_door_part(bm_t, lx0, lx1, ly0, ly1, lz0, lz1):
        ml = Matrix.Translation((0.5 * (lx0 + lx1), 0.5 * (ly0 + ly1), 0.5 * (lz0 + lz1))) @ Matrix.Diagonal((lx1 - lx0, ly1 - ly0, lz1 - lz0, 1.0))
        bmesh.ops.create_cube(bm_t, size=1.0, matrix=rot_door @ ml)

    bm_dl = bmesh.new()
    add_door_part(bm_dl, -0.024, 0.024, 0.00, leaf_w, 0.00, 1.05)
    add_door_part(bm_dl, -0.024, 0.024, 0.00, 0.14, 1.05, 1.80)
    add_door_part(bm_dl, -0.024, 0.024, leaf_w - 0.14, leaf_w, 1.05, 1.80)
    add_door_part(bm_dl, -0.024, 0.024, 0.00, leaf_w, 1.80, leaf_h)
    finalize_bm(bm_dl, "TWR_Puerta_Hoja", mats["blanco_columna"], col, smooth=False, tile_size=0.6)

    bm_df = bmesh.new()
    add_door_part(bm_df, -0.028, 0.028, 0.14, leaf_w - 0.14, 1.05, 1.08)
    add_door_part(bm_df, -0.028, 0.028, 0.14, leaf_w - 0.14, 1.77, 1.80)
    add_door_part(bm_df, -0.028, 0.028, 0.14, 0.17, 1.08, 1.77)
    add_door_part(bm_df, -0.028, 0.028, leaf_w - 0.17, leaf_w - 0.14, 1.08, 1.77)
    finalize_bm(bm_df, "TWR_Puerta_Mirilla_Marco", m_blk, col, smooth=False)

    bm_dg = bmesh.new()
    add_door_part(bm_dg, -0.007, 0.007, 0.17, leaf_w - 0.17, 1.08, 1.77)
    finalize_bm(bm_dg, "TWR_Puerta_Mirilla_Vidrio", m_vtwr, col, smooth=False)

    bm_dh = bmesh.new()
    for hz_b in (0.28, 1.00, 1.72):
        add_cyl_bm(bm_dh, rot_door @ Vector((0.024, 0.004, hz_b - 0.05)), rot_door @ Vector((0.024, 0.004, hz_b + 0.05)), 0.011, segs=8)
    for side_x in (-1.0, 1.0):
        add_door_part(bm_dh, side_x * 0.024, side_x * 0.034, leaf_w - 0.11, leaf_w - 0.05, 0.90, 1.05)
        add_cyl_bm(bm_dh, rot_door @ Vector((side_x * 0.032, leaf_w - 0.08, 0.98)), rot_door @ Vector((side_x * 0.078, leaf_w - 0.08, 0.98)), 0.012, segs=8)
        add_cyl_bm(bm_dh, rot_door @ Vector((side_x * 0.075, leaf_w - 0.08, 0.98)), rot_door @ Vector((side_x * 0.075, leaf_w - 0.22, 0.98)), 0.012, segs=8)
    finalize_bm(bm_dh, "TWR_Puerta_Herrajes", mats["aluminio_plata"], col, smooth=True)

    # Carpintería roja 3 paños Sur/Norte (i=0,2) x 4 paños Este/Oeste (i=1,3)
    bm_mull = bmesh.new()
    for i in range(4):
        j = (i + 1) % 4
        add_cyl_bm(bm_mull, b_corners[i], t_corners[i], 0.095, 0.095, segs=4)
        if i == 3:
            add_cyl_bm(bm_mull, b_corners[3], b_d1, 0.056, 0.056, segs=4)
            add_cyl_bm(bm_mull, b_d0, b_corners[0], 0.056, 0.056, segs=4)
            add_cyl_bm(bm_mull, p_mull_mid, p_sw_mid, 0.042, 0.042, segs=4)
            add_cyl_bm(bm_mull, b_d0, p_d0_mid, 0.032, 0.032, segs=4)
            add_cyl_bm(bm_mull, b_d1, p_d1_mid, 0.032, 0.032, segs=4)
            add_cyl_bm(bm_mull, p_d0_vtop, p_d0_mid, 0.028, 0.028, segs=4)
            add_cyl_bm(bm_mull, p_d1_vtop, p_d1_mid, 0.028, 0.028, segs=4)
        else:
            add_cyl_bm(bm_mull, b_corners[i], b_corners[j], 0.056, 0.056, segs=4)
        add_cyl_bm(bm_mull, t_corners[i], t_corners[j], 0.058, 0.058, segs=4)
        fracs = (1.0 / 3.0, 2.0 / 3.0) if i in (0, 2) else (0.25, 0.50, 0.75)
        for frac in fracs:
            pb = b_corners[i].lerp(b_corners[j], frac)
            pt = t_corners[i].lerp(t_corners[j], frac)
            add_cyl_bm(bm_mull, pb, pt, 0.042, 0.042, segs=4)
    finalize_bm(bm_mull, "TWR_Carpinteria_Roja", m_red_metal, col, smooth=False)

    create_box(col, "TWR_Cornisa_Gotero", tx0 - 0.04, tx1 + 0.04, ty0 - 0.04, ty1 + 0.04, Z_TWR_GLASS_TOP - 0.015, Z_TWR_GLASS_TOP + 0.01, m_blk)
    create_box(
        col, "TWR_Cornisa_Roja", tx0 - 0.06, tx1 + 0.06, ty0 - 0.06, ty1 + 0.06,
        Z_TWR_GLASS_TOP, Z_TWR_CORNISA, m_red_metal, face_mats={"+Z": m_roof_rojo}, bevel=0.012,
    )

    bm_lad = bmesh.new()
    lx_c = -1.45
    lw = 0.23
    p_bot_l = Vector((lx_c - lw, by0 - 0.15, Z_P3_PASARELA))
    p_bot_r = Vector((lx_c + lw, by0 - 0.15, Z_P3_PASARELA))
    p_top_l = Vector((lx_c - lw, ty0 - 0.15, Z_TWR_CORNISA))
    p_top_r = Vector((lx_c + lw, ty0 - 0.15, Z_TWR_CORNISA))
    add_cyl_bm(bm_lad, p_bot_l, p_top_l, 0.024, segs=10)
    add_cyl_bm(bm_lad, p_bot_r, p_top_r, 0.024, segs=10)
    for k in range(1, 13):
        f = k / 13.0
        add_cyl_bm(bm_lad, p_bot_l.lerp(p_top_l, f), p_bot_r.lerp(p_top_r, f), 0.015, segs=8)
    for f_st in (0.08, 0.28, 0.88, 0.98):
        for pa, pb in ((p_bot_l, p_top_l), (p_bot_r, p_top_r)):
            ps = pa.lerp(pb, f_st)
            add_cyl_bm(bm_lad, ps, ps + Vector((0.0, 0.18, 0.0)), 0.015, segs=8)
    for sx in (lx_c - lw, lx_c + lw):
        pts_hoop = []
        for k in range(15):
            ang = math.radians(180.0 * (k / 14.0))
            hy = (ty0 + 0.12) - 0.27 * math.cos(ang)
            hz = Z_TWR_CORNISA + 0.92 * math.sin(ang)
            pts_hoop.append(Vector((sx, hy, hz)))
        for k in range(len(pts_hoop) - 1):
            add_cyl_bm(bm_lad, pts_hoop[k], pts_hoop[k + 1], 0.024, segs=10)
    finalize_bm(bm_lad, "TWR_Escalera_Marinera", m_red_metal, col, smooth=True)

    bm_cx = bmesh.new()
    cx_pts = [
        Vector((tx1 - 0.06, ty0 + 0.15, Z_TWR_CORNISA - 0.04)),
        Vector((tx1 - 0.18, ty0 + 0.18, Z_TWR_GLASS_TOP - 0.35)),
        Vector((bx1 - 0.04, by0 - 0.04, Z_TWR_BASE_TOP + 0.05)),
        Vector((bx1 - 0.02, by0 - 0.06, Z_P3_PASARELA + 0.04)),
    ]
    for k in range(len(cx_pts) - 1):
        add_cyl_bm(bm_cx, cx_pts[k], cx_pts[k + 1], 0.008, segs=6)
    finalize_bm(bm_cx, "TWR_Antenas_Cable_Coaxial", m_blk, col, smooth=True)

    bm_ant_dk = bmesh.new()
    bm_ant_wh = bmesh.new()
    bm_ant_al = bmesh.new()
    bm_bcn = bmesh.new()
    bm_gw = bmesh.new()
    z0_r = Z_TWR_CORNISA

    def add_flange_base(bm_t, ax: float, ay: float, sz: float = 0.16):
        m = Matrix.Translation((ax, ay, z0_r + 0.015)) @ Matrix.Diagonal((sz, sz, 0.03, 1.0))
        bmesh.ops.create_cube(bm_t, size=1.0, matrix=m)

    def add_beacon_dome(ax: float, ay: float, zb: float, r: float = 0.048, h: float = 0.10):
        add_cyl_bm(bm_ant_dk, Vector((ax, ay, zb)), Vector((ax, ay, zb + 0.04)), r * 1.15, r * 1.05, segs=12)
        add_cyl_bm(bm_bcn, Vector((ax, ay, zb + 0.04)), Vector((ax, ay, zb + 0.04 + h * 0.65)), r, r * 0.92, segs=12)
        bmesh.ops.create_uvsphere(
            bm_bcn, u_segments=12, v_segments=8, radius=r * 0.92, matrix=Matrix.Translation((ax, ay, zb + 0.04 + h * 0.65))
        )

    a1x, a1y = -5.18, 28.23
    add_flange_base(bm_ant_dk, a1x, a1y, 0.14)
    add_cyl_bm(bm_ant_dk, Vector((a1x, a1y, z0_r)), Vector((a1x, a1y, z0_r + 0.42)), 0.034, 0.030, segs=10)
    add_cyl_bm(bm_ant_dk, Vector((a1x, a1y, z0_r + 0.42)), Vector((a1x, a1y, z0_r + 0.86)), 0.020, 0.016, segs=10)
    add_beacon_dome(a1x, a1y, z0_r + 0.86, r=0.036, h=0.085)

    ax_w, ay_w = -5.32, 28.00
    add_flange_base(bm_ant_dk, ax_w, ay_w, 0.12)
    add_cyl_bm(bm_ant_dk, Vector((ax_w, ay_w, z0_r)), Vector((ax_w, ay_w, z0_r + 2.45)), 0.022, 0.014, segs=8)
    for ang_arm in (0.0, 90.0, 180.0, 270.0):
        ra = math.radians(ang_arm)
        add_cyl_bm(
            bm_ant_dk,
            Vector((ax_w, ay_w, z0_r + 2.15)),
            Vector((ax_w + 0.36 * math.cos(ra), ay_w + 0.36 * math.sin(ra), z0_r + 2.18)),
            0.010, segs=6,
        )

    a2x, a2y = -4.78, 28.90
    add_flange_base(bm_ant_dk, a2x, a2y, 0.16)
    add_cyl_bm(bm_ant_dk, Vector((a2x, a2y, z0_r)), Vector((a2x, a2y, z0_r + 1.38)), 0.042, 0.036, segs=12)
    add_cyl_bm(bm_ant_dk, Vector((a2x, a2y, z0_r + 1.31)), Vector((a2x, a2y, z0_r + 1.44)), 0.066, 0.066, segs=12)
    add_cyl_bm(bm_ant_dk, Vector((a2x, a2y, z0_r + 1.44)), Vector((a2x, a2y, z0_r + 1.88)), 0.044, 0.036, segs=12)
    add_cyl_bm(bm_ant_dk, Vector((a2x, a2y, z0_r + 1.88)), Vector((a2x, a2y, z0_r + 2.55)), 0.018, 0.009, segs=10)

    a3x, a3y = -3.88, 29.90
    add_flange_base(bm_ant_dk, a3x, a3y, 0.18)
    add_cyl_bm(bm_ant_dk, Vector((a3x, a3y, z0_r)), Vector((a3x, a3y, z0_r + 1.85)), 0.034, 0.028, segs=12)
    for zc in (1.85, 2.85):
        add_cyl_bm(bm_ant_dk, Vector((a3x, a3y, z0_r + zc - 0.045)), Vector((a3x, a3y, z0_r + zc + 0.045)), 0.052, 0.052, segs=10)
    add_cyl_bm(bm_ant_dk, Vector((a3x, a3y, z0_r + 1.85)), Vector((a3x, a3y, z0_r + 4.45)), 0.022, 0.008, segs=10)

    a4x, a4y = -2.68, 29.25
    add_flange_base(bm_ant_dk, a4x, a4y, 0.20)
    add_cyl_bm(bm_ant_dk, Vector((a4x, a4y, z0_r)), Vector((a4x, a4y, z0_r + 3.48)), 0.050, 0.034, segs=12)
    for z_arm, d_arm, l_arm, has_horn in (
        (1.30, Vector((-1.0, 0.0, 0.0)), 0.28, True),
        (2.10, Vector((1.0, 0.0, 0.0)), 0.26, False),
        (3.12, Vector((-1.0, 0.0, 0.0)), 0.15, False),
    ):
        p_hub = Vector((a4x, a4y, z0_r + z_arm))
        p_tip = p_hub + d_arm * l_arm + Vector((0.0, 0.0, 0.035))
        p_gus = p_hub + Vector((0.0, 0.0, -0.15))
        add_cyl_bm(bm_ant_dk, p_hub + Vector((0.0, 0.0, -0.045)), p_hub + Vector((0.0, 0.0, 0.045)), 0.062, 0.062, segs=10)
        add_cyl_bm(bm_ant_dk, p_hub, p_tip, 0.024, 0.016, segs=8)
        if l_arm > 0.20:
            add_cyl_bm(bm_ant_dk, p_gus, p_hub.lerp(p_tip, 0.82), 0.016, 0.011, segs=8)
        if has_horn:
            add_cyl_bm(bm_ant_dk, p_tip + Vector((0.0, 0.0, -0.05)), p_tip + Vector((0.0, 0.0, 0.08)), 0.024, 0.016, segs=8)
    add_beacon_dome(a4x, a4y, z0_r + 3.48, r=0.062, h=0.14)

    a5x, a5y = -2.08, 29.70
    add_flange_base(bm_ant_dk, a5x, a5y, 0.16)
    add_cyl_bm(bm_ant_dk, Vector((a5x, a5y, z0_r)), Vector((a5x, a5y, z0_r + 2.62)), 0.040, 0.026, segs=10)
    for zc, span in ((0.32, 0.15), (1.22, 0.12)):
        add_cyl_bm(bm_ant_dk, Vector((a5x, a5y, z0_r + zc - 0.04)), Vector((a5x, a5y, z0_r + zc + 0.04)), 0.056, 0.056, segs=10)
        add_cyl_bm(bm_ant_dk, Vector((a5x - span, a5y, z0_r + zc)), Vector((a5x + span, a5y, z0_r + zc)), 0.018, segs=8)
    add_beacon_dome(a5x, a5y, z0_r + 2.62, r=0.032, h=0.08)

    v6x, v6y = -1.16, 28.40
    add_cyl_bm(bm_ant_al, Vector((v6x, v6y, z0_r)), Vector((v6x, v6y, z0_r + 0.82)), 0.030, 0.030, segs=10)
    add_cyl_bm(bm_ant_al, Vector((v6x - 0.075, v6y, z0_r + 0.80)), Vector((v6x + 0.075, v6y, z0_r + 0.80)), 0.026, 0.026, segs=10)
    s6x, s6y = -3.30, 28.40
    add_cyl_bm(bm_ant_wh, Vector((s6x, s6y, z0_r)), Vector((s6x, s6y, z0_r + 0.22)), 0.068, 0.068, segs=12)
    bmesh.ops.create_uvsphere(bm_ant_wh, u_segments=12, v_segments=8, radius=0.068, matrix=Matrix.Translation((s6x, s6y, z0_r + 0.22)))

    add_cyl_bm(bm_gw, Vector((a2x, a2y, z0_r + 0.06)), Vector((a3x, a3y, z0_r + 2.85)), 0.007, segs=6)
    p_sw_c = Vector((tx0 - 0.05, ty0 + 0.06, z0_r - 0.14))
    p_sw_rail = Vector((-6.08, 28.05, Z_P3_PASARELA + 0.96))
    add_cyl_bm(bm_gw, p_sw_c, p_sw_rail, 0.007, segs=6)
    add_cyl_bm(bm_gw, p_sw_c.lerp(p_sw_rail, 0.18), p_sw_c.lerp(p_sw_rail, 0.32), 0.018, segs=8)
    add_cyl_bm(bm_gw, Vector((tx1 + 0.05, ty0 + 0.22, z0_r - 0.18)), Vector((0.08, 28.85, Z_P3_PASARELA + 0.96)), 0.007, segs=6)

    finalize_bm(bm_ant_dk, "TWR_Antenas_Mastiles", mats["acero_antena_oscuro"], col, smooth=True)
    finalize_bm(bm_ant_wh, "TWR_Antenas_Sensor_Blanco", mats["blanco_antena"], col, smooth=True)
    finalize_bm(bm_ant_al, "TWR_Antenas_Vent_Tubo", mats["aluminio_plata"], col, smooth=True)
    finalize_bm(bm_gw, "TWR_Antenas_Guayas", m_rail, col, smooth=False)
    finalize_bm(bm_bcn, "TWR_Balizas_Obstruccion", mats["baliza_roja"], col, smooth=True)


# =============================================================================
# SECTOR 3: CUERPO CENTRAL PB/PA + MARQUESINA ROJA BAER (6 COLUMNAS) + OBELISCO
# =============================================================================
def build_sector_3_cuerpo_central_baer(mats: dict[str, bpy.types.Material], tpl_outdoor_ac=None) -> None:
    col = make_col("03_Ext_Cuerpo_Central_BAER")
    m_blue = mats["azul_fachada"]
    m_red = mats["rojo_baer"]
    m_rail_rojo = mats["rojo_oxido_metal"]
    m_plaf = mats["plafon_blanco"]
    m_col_gris = mats["columna_gris_grafito"]
    m_alero_gris = mats["concreto_alero_gris"]
    m_entrec = mats["entrecalle_gris"]
    m_blk = mats["aluminio_negro"]
    m_vazul = mats["vidrio_azul"]
    m_vosc = mats["vidrio_oscuro"]
    m_roof_rojo = mats["impermeable_techo_rojo"]
    m_lavado = mats["concreto_lavado"]

    # 1. Frente PB Cuerpo Central (X in [-28.38, -6.18], Y = -4.09, Z = 0.00..3.48 m — volumen bajo de 1 nivel!)
    # Tramo izquierdo saliente: muros bajos 0.00..2.85 m + 2 pares asimétricos de ventanitas + entrecalle 1.42 m + losa-alero 2.85..3.48 m
    create_box(col, "Central_PB_Frente_Izq_Inf_L", -28.38, -23.00, -4.09, -3.75, 0.00, 1.88, m_blue)
    create_box(col, "Central_PB_Frente_Izq_Sup_L", -28.38, -23.00, -4.09, -3.75, 2.36, Z_CENTRAL_ALERO_BOT, m_blue)
    create_box(col, "Central_PB_Frente_Izq_Inf_R", -23.00, -15.30, -4.09, -3.75, 0.00, 1.92, m_blue)
    create_box(col, "Central_PB_Frente_Izq_Sup_R", -23.00, -15.30, -4.09, -3.75, 2.28, Z_CENTRAL_ALERO_BOT, m_blue)
    for tag, px0, px1, pz0, pz1 in (
        ("P0", -28.38, -26.70, 1.88, 2.36),
        ("P1", -25.65, -25.37, 1.88, 2.36),
        ("P2", -24.32, -23.00, 1.88, 2.36),
        ("P2b", -23.00, -21.25, 1.92, 2.28),
        ("P3", -20.62, -20.04, 1.92, 2.28),
        ("P4", -19.12, -15.30, 1.92, 2.28),
    ):
        create_box(col, f"Central_PB_Frente_Izq_{tag}", px0, px1, -4.09, -3.75, pz0, pz1, m_blue)
    pb_small_wins = [
        (-26.70, -25.65, 1.88, 2.36, 5),
        (-25.37, -24.32, 1.88, 2.36, 5),
        (-21.25, -20.62, 1.92, 2.28, 3),
        (-20.04, -19.12, 1.92, 2.28, 4),
    ]
    for idx, (vx0, vx1, vz0, vz1, n_bars) in enumerate(pb_small_wins, start=1):
        create_box(col, f"Central_PB_Vent_Fondo_{idx}", vx0, vx1, -3.78, -3.70, vz0, vz1, mats["negro_interior"])
        create_framed_window_y(col, f"Central_PB_Vent_{idx}", vx0, vx1, -3.86, vz0, vz1, 1, m_blk, m_vosc, frame_t=0.032)
        bm_rj = bmesh.new()
        for k_b in range(1, n_bars + 1):
            bx_r = vx0 + k_b * ((vx1 - vx0) / (n_bars + 1))
            add_cyl_bm(bm_rj, Vector((bx_r, -3.95, vz0 + 0.02)), Vector((bx_r, -3.95, vz1 - 0.02)), 0.009, segs=6)
        add_cyl_bm(bm_rj, Vector((vx0 + 0.03, -3.95, 0.5 * (vz0 + vz1))), Vector((vx1 - 0.03, -3.95, 0.5 * (vz0 + vz1))), 0.009, segs=6)
        finalize_bm(bm_rj, f"Central_PB_Vent_Reja_{idx}", mats["acero_barandal_fino"], col, smooth=True)
    create_box(col, "Central_PB_Entrecalle_142", -28.38, -16.10, -4.102, -4.088, 1.405, 1.435, m_entrec)
    create_box(col, "Central_PB_Lat_Entrecalle_142", -28.392, -28.378, -4.09, 0.34, 1.405, 1.435, m_entrec)

    # Losa-Alero envolvente plana única (Z = 2.85..3.48 m, techo rojo plano) + ranura de sombra en 3.12 m
    create_box(
        col, "Central_PB_Alero_Izq", -28.95, -16.10, -4.78, 0.34,
        Z_CENTRAL_ALERO_BOT, Z_CENTRAL_ALERO_TOP, m_blue, face_mats={"+Z": m_roof_rojo},
    )
    create_box(col, "Central_PB_Alero_Ranura_F", -28.96, -16.10, -4.792, -4.778, 3.12, 3.145, m_entrec)
    create_box(col, "Central_PB_Alero_Ranura_O", -28.962, -28.948, -4.78, 0.34, 3.12, 3.145, m_entrec)
    create_box(col, "Central_PB_Lateral_Oeste", -28.38, -28.05, -3.75, 0.34, 0.00, Z_CENTRAL_ALERO_BOT, m_blue)

    # Parapeto continuo Y = +0.34 m detrás de Central_PB_Saliente (coplanar con Guardia PB hasta Z = 5.35 m)
    create_box(col, "Guardia_Continuacion_Parapeto", -28.38, -20.15, 0.34, 0.55, Z_CENTRAL_ALERO_TOP, Z_GUARDIA_PRETIL, m_blue)
    create_box(col, "Guardia_Continuacion_Entrecalle_402", -28.38, -20.15, 0.330, 0.342, Z_GUARDIA_ENT_SUP - 0.014, Z_GUARDIA_ENT_SUP + 0.014, m_entrec)

    # Acceso bajo Marquesina BAER retrasado a Y = -1.70 m (fiel a VID06_t06.925s_f0059)
    create_box(col, "Central_PB_Friso_Bajo_BAER", -16.10, -6.18, -4.09, -3.75, Z_CENTRAL_ALERO_BOT, Z_CENTRAL_ALERO_TOP, m_blue)
    create_box(col, "BAER_Portico_Techo_Trasero", -16.10, -6.18, -4.09, -1.70, Z_CENTRAL_ALERO_TOP, 3.58, m_blue, face_mats={"-Z": m_plaf, "+Z": m_roof_rojo})
    create_box(col, "Central_PB_Pilar_Izq_BAER", -16.10, -15.30, -1.70, -1.35, 0.00, Z_CENTRAL_ALERO_TOP, m_blue)
    create_box(col, "Central_PB_Pilar_Der_BAER", -7.20, -6.18, -1.70, -1.35, 0.00, Z_CENTRAL_ALERO_TOP, m_blue)
    create_box(col, "Central_PB_Friso_Acceso_BAER", -15.30, -7.20, -1.70, -1.35, 2.85, Z_CENTRAL_ALERO_TOP, m_blue)
    create_box(col, "Central_PB_BAER_Entrecalle_142_L", -16.10, -15.30, -1.712, -1.698, 1.405, 1.435, m_entrec)
    create_box(col, "Central_PB_BAER_Entrecalle_142_R", -7.20, -6.18, -1.712, -1.698, 1.405, 1.435, m_entrec)
    create_framed_window_y(
        col, "Central_PB_Acceso_Principal", -15.30, -7.20, -1.52, 0.00, 2.85, 5, m_blk, m_vosc, transom_z=2.20
    )

    # 2. Planta Alta Bloque Retranqueado a Y = -1.70 m (PA_Central AHUECADO preservando bboxes exactos y despejando INT-3B)
    y_pa_front = -1.70
    z_pa_w0, z_pa_w1 = Z_PA_WIN_BOT, Z_PA_WIN_TOP
    create_hollow_parts_bm(
        col,
        "PA_Central_Base",
        [
            (-20.15, -6.18, y_pa_front, 3.50, Z_CENTRAL_ALERO_TOP, 4.38),   # Losa inferior bajo pasillo PA
            (-20.15, -6.18, y_pa_front, -1.48, 4.38, z_pa_w0),              # Muro frontal Sur bajo ventanas
            (-20.15, -19.93, y_pa_front, 2.17, 4.38, z_pa_w0),              # Cierre lateral Oeste (Sur de pasillo)
            (-6.40, -6.18, y_pa_front, 2.17, 4.38, z_pa_w0),                # Cierre lateral Este (Sur de pasillo)
        ],
        m_blue,
    )
    create_hollow_parts_bm(
        col,
        "PA_Central_Superior",
        [
            (-20.15, -6.18, y_pa_front, 3.50, 8.14, Z_PRETIL_PA_CEN),       # Losa cubierta superior roja
            (-20.15, -6.18, y_pa_front, -1.48, z_pa_w1, 8.14),              # Friso frontal Sur sobre ventanas
            (-20.15, -19.93, y_pa_front, 2.17, z_pa_w1, 8.14),              # Lateral Oeste (Sur de pasillo)
            (-6.40, -6.18, y_pa_front, 2.17, z_pa_w1, 8.14),                # Lateral Este (Sur de pasillo)
        ],
        m_blue,
        face_mats={"+Z": m_roof_rojo},
    )
    pa_piers = [
        (-20.15, -18.65),
        (-16.80, -16.40),
        (-14.55, -14.15),
        (-12.30, -11.90),
        (-10.05, -9.65),
        (-7.80, -6.18),
    ]
    for idx_p, (px0, px1) in enumerate(pa_piers, start=1):
        create_box(col, f"PA_Central_Pilar_{idx_p}", px0, px1, y_pa_front, y_pa_front + 0.42, z_pa_w0, z_pa_w1, m_blue)
    create_box(col, "PA_Central_Lat_Oeste", -20.15, -19.80, y_pa_front + 0.42, 2.17, z_pa_w0, z_pa_w1, m_blue)
    create_box(col, "PA_Central_Lat_Este", -6.53, -6.18, y_pa_front + 0.42, 2.17, z_pa_w0, z_pa_w1, m_blue)
    create_box(col, "PA_Central_Trasero", -19.80, -6.53, 1.96, 2.04, z_pa_w0, z_pa_w1, m_blue)
    pa_wins = [(-18.65, -16.80), (-16.40, -14.55), (-14.15, -12.30), (-11.90, -10.05), (-9.65, -7.80)]
    for idx_w, (wx0, wx1) in enumerate(pa_wins, start=1):
        create_box(col, f"PA_Central_Vent_Fondo_{idx_w}", wx0, wx1, y_pa_front + 0.36, y_pa_front + 0.44, z_pa_w0, z_pa_w1, mats["negro_interior"])
        create_framed_window_y(col, f"PA_Central_Ventana_{idx_w:02d}", wx0, wx1, y_pa_front + 0.34, z_pa_w0, z_pa_w1, 1, m_blk, m_vazul)
    # Marco azul en relieve alrededor de la banda de 5 ventanas (macro_01_P32)
    create_box(col, "PA_Central_Marco_Relieve_Sup", -18.80, -7.65, y_pa_front - 0.10, y_pa_front, z_pa_w1, z_pa_w1 + 0.14, m_blue)
    create_box(col, "PA_Central_Marco_Relieve_Inf", -18.80, -7.65, y_pa_front - 0.10, y_pa_front, z_pa_w0 - 0.14, z_pa_w0, m_blue)
    create_box(col, "PA_Central_Marco_Relieve_Izq", -18.80, -18.65, y_pa_front - 0.10, y_pa_front, z_pa_w0, z_pa_w1, m_blue)
    create_box(col, "PA_Central_Marco_Relieve_Der", -7.80, -7.65, y_pa_front - 0.10, y_pa_front, z_pa_w0, z_pa_w1, m_blue)
    # 3 Entrecalles exactas en PA_Central (5.35 / 7.35 / 8.25 m) + retorno Oeste hacia Y = +0.34 m
    for z_pc_e, tag_pc in ((Z_GUARDIA_PRETIL, "535"), (7.35, "735"), (Z_PA_BLOQUE_OESTE, "825")):
        create_box(col, f"PA_Central_Entrecalle_{tag_pc}", -20.15, -6.18, y_pa_front - 0.010, y_pa_front + 0.002, z_pc_e - 0.014, z_pc_e + 0.014, m_entrec)
        create_box(col, f"PA_Central_Entrecalle_O_{tag_pc}", -20.162, -20.148, y_pa_front, 0.34, z_pc_e - 0.014, z_pc_e + 0.014, m_entrec)

    # Unidad HVAC chiller + ducto plateado apoyados sobre el techo de Central_PB (Z = 3.48 m) delante de PA_Central
    create_box(col, "PA_Central_HVAC_PB_Izq", -19.20, -17.65, -3.10, -1.80, Z_CENTRAL_ALERO_TOP, 5.05, m_col_gris, bevel=0.02)
    create_box(col, "PA_Central_HVAC_PB_Rejilla", -19.05, -17.80, -3.12, -3.09, Z_CENTRAL_ALERO_TOP + 0.14, 4.88, mats["negro_interior"])
    create_box(col, "PA_Central_HVAC_PB_Ducto", -17.65, -16.85, -3.00, -1.85, Z_CENTRAL_ALERO_TOP + 0.17, 4.95, mats["aluminio_ducto_hvac"], bevel=0.01)
    create_box(col, "PA_Central_HVAC_PB_Caja", -19.95, -19.65, -1.82, y_pa_front, 4.55, 4.95, mats["gris_industrial"], bevel=0.01)

    # 3. Planta Alta Bloque Retranqueado Izquierdo FLUSH en Y = +0.34 m — AHUECADO para despejar Remate Oeste/Baño y Galería Oeste
    create_hollow_parts_bm(
        col,
        "PA_Bloque_Retranqueado_Oeste",
        [
            (-23.35, -20.15, 0.34, 7.50, 8.14, Z_PA_BLOQUE_OESTE),   # Losa techo superior roja
            (-23.35, -20.15, 0.34, 0.56, Z_GUARDIA_PRETIL, 8.14),    # Muro frontal Sur exterior
            (-23.35, -23.30, 0.34, 1.90, Z_GUARDIA_PRETIL, 8.14),    # Cierre exterior Oeste Sur (sin invadir Remate Baño)
            (-23.35, -23.18, 6.20, 7.50, 7.58, 8.14),                # Fascia superior Oeste Norte
            (-23.35, -21.74, 6.20, 6.40, 7.20, 8.14),                # Dintel Norte sobre acceso Galería Oeste
            (-21.74, -20.15, 4.62, 7.50, Z_GUARDIA_PRETIL, 8.14),    # Volumen Este tras Galería Oeste
        ],
        m_blue,
        face_mats={"+Z": m_roof_rojo},
    )
    create_hollow_parts_bm(
        col,
        "PA_Bloque_Retranqueado_Base",
        [
            (-23.35, -20.15, 0.48, 0.56, Z_ROOF_PB, Z_GUARDIA_PRETIL),   # Frente Sur bajo Remate Oeste
            (-23.35, -23.30, 0.48, 1.90, Z_ROOF_PB, Z_GUARDIA_PRETIL),   # Cierre exterior Oeste bajo Remate
            (-21.74, -20.15, 4.62, 7.50, Z_ROOF_PB, Z_GUARDIA_PRETIL),   # Base Este tras Galería Oeste
        ],
        m_blue,
    )
    # A. PA_Galeria_Oeste_GNB (X in [-23.80, -21.80], Y in [6.20, 14.20], Z = 4.45..7.60 m) — VID04_f119/f140
    create_box(col, "PA_Galeria_Oeste_Piso", -23.80, -21.80, 6.20, 14.20, Z_PRETIL_PB - 0.06, 4.448, mats["concreto_lavado"], tile_size=1.2)
    create_box(col, "PA_Galeria_Oeste_Muro_Bajo", -21.82, -21.65, 6.20, 14.20, 4.45, 5.75, mats["columna_gris_grafito"])
    create_box(col, "PA_Galeria_Oeste_Muro_Alto", -21.82, -21.65, 6.20, 14.20, 5.75, 7.20, mats["plafon_blanco"])
    create_box(
        col, "PA_Galeria_Oeste_Cubierta", -23.85, -21.65, 6.20, 14.20, 7.20, 7.60, m_blue,
        face_mats={"+Z": m_roof_rojo, "-Z": mats["plafon_blanco"]},
    )
    for idx_gc, gy_c in enumerate((8.40, 11.60), start=1):
        create_cylinder(col, f"PA_Galeria_Oeste_Col_{idx_gc:02d}", -23.62, gy_c, 4.45, 7.20, 0.16, mats["columna_gris_grafito"], segs=24)
    # Portal GNB Destacamento 521 en Y = 14.18 (fondo negro y parteluces viejos retirados; usa textura 2K de INT-4)
    create_box(col, "PA_Galeria_GNB_Friso_Vinotinto", -23.65, -21.82, 14.15, 14.22, 6.45, 7.20, mats["friso_gnb_vinotinto"])
    create_box(col, "PA_Galeria_GNB_Franja_Verde", -23.65, -21.82, 14.145, 14.16, 6.46, 6.56, mats["franja_gnb_verde"])

    # B. Terraza Oeste GNB + Murete Divisor Gris (X in [-27.95, -27.65], Y in [6.20, 20.00], Z = 3.75..5.38 m)
    create_box(
        col, "Murete_Divisor_Gris_Oeste", -27.95, -27.65, 6.20, 20.00, Z_PATIO_AC, 5.38, m_blue,
        face_mats={"+X": mats["murete_gris_terracota"]},
    )
    create_box(col, "Murete_Divisor_Gris_Albardilla", -27.98, -27.62, 6.18, 20.02, 5.38, 5.46, m_alero_gris)

    # C. PA_Bloque_GNB_Norte (AHUECADO en X=[-23.72..-21.80], Y=[14.20..19.46], Z=[4.45..7.18] para Corredor Interior GNB INT-4)
    create_hollow_parts_bm(
        col,
        "PA_Bloque_GNB_Norte",
        [
            (-27.65, -23.72, 14.20, 23.50, Z_PATIO_AC, 7.60),   # Ala Oeste sólida
            (-23.72, -21.80, 19.46, 23.50, Z_PATIO_AC, 7.60),   # Fondo Norte sólido
            (-23.72, -21.80, 14.20, 19.46, Z_PATIO_AC, 4.38),   # Losa inferior corredor GNB
            (-23.72, -21.80, 14.20, 19.46, 7.18, 7.60),         # Cubierta superior roja corredor GNB
        ],
        m_blue,
        face_mats={"+Z": m_roof_rojo},
    )
    bm_bj = bmesh.new()
    add_cyl_bm(bm_bj, Vector((-27.71, 14.12, Z_ROOF_PB + 0.03)), Vector((-27.71, 14.12, 7.52)), 0.045, segs=10)
    add_cyl_bm(bm_bj, Vector((-27.71, 14.12, 7.52)), Vector((-27.65, 14.22, 7.52)), 0.045, segs=10)
    finalize_bm(bm_bj, "PA_GNB_Bajante_Rojo", m_rail_rojo, col, smooth=True)
    create_cylinder(col, "PA_GNB_Antena_Parabolica", -25.80, 15.20, 7.60, 8.25, 0.28, m_alero_gris, segs=16)

    # D. PA_Bloque_GNB_NW_Ventanas (X in [-34.50, -27.65], Y in [20.00, 26.50], Z = 3.75..8.00 m) + 2 ventanas + A/C
    create_box(
        col, "PA_Bloque_GNB_NW_Ventanas", -34.50, -27.65, 20.00, 26.50, Z_PATIO_AC, 8.00, m_blue, face_mats={"+Z": m_roof_rojo}
    )
    create_box(col, "PA_GNB_NW_Vent_Fondo_1", -32.80, -31.00, 20.02, 20.12, 6.10, 7.20, mats["negro_interior"])
    create_framed_window_y(col, "PA_GNB_NW_Vent_1", -32.80, -31.00, 19.99, 6.10, 7.20, 2, m_blk, m_vosc)
    create_box(col, "PA_GNB_NW_Vent_Fondo_2", -30.20, -28.40, 20.02, 20.12, 6.10, 7.20, mats["negro_interior"])
    create_framed_window_y(col, "PA_GNB_NW_Vent_2", -30.20, -28.40, 19.99, 6.10, 7.20, 2, m_blk, m_vosc)
    create_box(col, "PA_GNB_NW_AC_Ventana", -28.95, -28.25, 19.45, 20.02, 6.15, 6.85, mats["blanco_columna"], bevel=0.01)
    bm_gnbr = bmesh.new()
    add_slender_parapet_railing_bm(bm_gnbr, [(-34.40, 20.12), (-27.75, 20.12)], z_base=8.00, h=0.90, post_step=1.75)
    finalize_bm(bm_gnbr, "PA_GNB_NW_Barandal", mats["acero_barandal_fino"], col)
    build_telecom_mast(col, "Azotea_Torreta_Telecom_GNB", -31.80, 21.00, 8.00, 6.50, mats, is_lattice=True)

    # E. PA_Bloque_Oeste_Intermedio (X in [-38.50, -34.50], Y in [17.80, 25.00], Z = 3.75..7.95 m) + Patio AC Hundido Encerrado + 6 Splits
    create_box(
        col, "PA_Bloque_Oeste_Intermedio", -38.50, -34.50, 17.80, 25.00, Z_PATIO_AC, 7.95, m_blue, face_mats={"+Z": m_roof_rojo}
    )
    create_box(col, "PA_Oeste_Interm_Entrecalle_E", -34.51, -34.49, 17.80, 25.00, 6.79, 6.81, m_entrec)
    create_box(col, "PA_Oeste_Interm_Ranura_Fondo", -38.10, -37.20, 17.78, 17.84, 6.35, 6.65, mats["negro_interior"])
    create_framed_window_y(col, "PA_Oeste_Interm_Ranura", -38.10, -37.20, 17.79, 6.35, 6.65, 1, m_rail_rojo, m_vosc, frame_t=0.03)
    create_box(col, "PA_Oeste_Interm_Repisa", -38.20, -37.15, 17.65, 17.80, 5.85, 5.98, m_blue)
    create_box(col, "PA_Coord_Vent_Reja_Fondo", -36.55, -35.45, 17.78, 17.84, 5.65, 6.68, mats["negro_interior"])
    create_framed_window_y(col, "PA_Coord_Vent_Reja_Norte", -36.55, -35.45, 17.79, 5.65, 6.68, 3, m_rail_rojo, m_vosc, frame_t=0.035)
    create_box(col, "Murete_Patio_AC_Oeste", -34.78, -34.50, 7.25, 17.80, Z_PATIO_AC, 5.38, m_blue)
    create_box(col, "Murete_Patio_AC_Oeste_Albardilla", -34.81, -34.47, 7.22, 17.82, 5.38, 5.46, m_alero_gris)
    create_box(col, "PatioAC_Oeste_Murete_Sur", -34.78, -27.65, 7.25, 7.55, Z_PATIO_AC, 5.38, m_blue)
    create_box(col, "PatioAC_Oeste_Murete_Sur_Albardilla", -34.81, -27.62, 7.22, 7.58, 5.38, 5.46, m_alero_gris)
    for idx_ac, ay_ac in enumerate((8.70, 10.10, 15.10, 16.25, 17.40, 18.55), start=1):
        if tpl_outdoor_ac is not None:
            spawn_instance(f"PatioAC_Oeste_Split_{idx_ac:02d}", tpl_outdoor_ac, col, pos=(-34.50, ay_ac, 4.55), rot_deg=(90.0, 0.0, 90.0), scale=0.82)
        else:
            create_box(col, f"PatioAC_Oeste_Split_{idx_ac:02d}", -34.48, -34.05, ay_ac - 0.38, ay_ac + 0.38, 4.22, 4.76, mats["blanco_columna"])
    bm_odrn = bmesh.new()
    add_cyl_bm(bm_odrn, Vector((-34.15, 15.10, 3.84)), Vector((-28.40, 12.20, 3.82)), 0.028, segs=8)
    for f_bk in (0.22, 0.52, 0.82):
        bx_bk = -34.15 + f_bk * (-28.40 - (-34.15))
        by_bk = 15.10 + f_bk * (12.20 - 15.10)
        bmesh.ops.create_cube(bm_odrn, size=1.0, matrix=Matrix.Translation((bx_bk, by_bk, 3.785)) @ Matrix.Diagonal((0.14, 0.14, 0.07, 1.0)))
    finalize_bm(bm_odrn, "PatioAC_Oeste_Tuberia_Drenaje", mats["polietileno_negro"], col, smooth=True)
    for idx_jw, (jx0, jx1) in enumerate(((-22.55, -21.55), (-21.25, -20.35)), start=1):
        create_box(col, f"PA_Ventana_Jefatura_Fondo_{idx_jw}", jx0, jx1, 0.38, 0.46, 6.50, 6.98, mats["negro_interior"])
        create_framed_window_y(col, f"PA_Ventana_Jefatura_{idx_jw}", jx0, jx1, 0.33, 6.50, 6.98, 1, m_blk, m_vazul)
        create_box(col, f"PA_Ventana_Jefatura_Repisa_{idx_jw}", jx0 - 0.04, jx1 + 0.04, 0.24, 0.34, 6.42, 6.50, m_blue)
    create_box(col, "PA_Bloque_Oeste_Entrecalle_535", -23.35, -20.15, 0.328, 0.342, Z_GUARDIA_PRETIL - 0.014, Z_GUARDIA_PRETIL + 0.014, m_entrec)
    create_box(col, "PA_Bloque_Oeste_Entrecalle", -23.35, -20.15, 0.328, 0.342, 7.35 - 0.014, 7.35 + 0.014, m_entrec)
    create_box(col, "PA_Bloque_Oeste_Ent_LatO", -23.362, -23.348, 0.34, 1.85, 7.35 - 0.014, 7.35 + 0.014, m_entrec)
    # 2 tuberías conduit verticales azules en rincón interno (X = -20.22..-20.08, Y = 0.28 -> -1.70, macro_01_P32)
    for idx_cd, cx_cd in enumerate((-20.22, -20.08), start=1):
        create_cylinder(col, f"PA_Oeste_Conduit_Azul_{idx_cd:02d}", cx_cd, 0.28, 4.60, 8.65, 0.048, m_blue, segs=12)
        bm_ch = bmesh.new()
        add_cyl_bm(bm_ch, Vector((cx_cd, 0.28, 4.58 + idx_cd * 0.09)), Vector((cx_cd, -1.70, 4.58 + idx_cd * 0.09)), 0.042, segs=10)
        finalize_bm(bm_ch, f"PA_Oeste_Conduit_TramoY_{idx_cd:02d}", m_blue, col, smooth=True)
    create_box(col, "PA_Oeste_Conduit_Cajita_Sup", -20.45, -20.15, 0.22, 0.34, 8.45, 8.70, m_alero_gris)

    # Volumen Curvo Cuarto de Cilindro (X in [-27.20, -23.35], Y in [+1.85, +6.20], Z = 5.35..7.65 m)
    pts_curvo = [(-23.35, 1.85), (-25.20, 1.85)]
    c_cx, c_cy, c_r = -25.20, 3.85, 2.00
    for i in range(1, 20):
        a = math.radians(-90.0 - 90.0 * (i / 20.0))
        pts_curvo.append((c_cx + c_r * math.cos(a), c_cy + c_r * math.sin(a)))
    pts_curvo.extend([(-27.20, 6.20), (-23.35, 6.20)])
    create_extruded_poly(col, "PA_Bloque_Curvo_Oeste", pts_curvo, Z_ROOF_PB, Z_PA_CURVO_OESTE, m_roof_rojo, m_blue)
    # Ventanita cuadrada con reja en el paño plano de PA_Curvo junto a PA_Retranqueado (macro_01_P32)
    create_box(col, "PA_Oeste_Esquina_Vent_Fondo", -24.55, -23.75, 1.88, 1.98, 5.85, 6.55, mats["negro_interior"])
    create_framed_window_y(col, "PA_Oeste_Esquina_Vent_Reja", -24.55, -23.75, 1.84, 5.85, 6.55, 1, m_blk, m_vosc, frame_t=0.035)
    # Barandal ROJO ÓXIDO en línea recta continua sobre Y = 0.40 m (Z = 5.35..6.25 m) hasta topar PA_Retranqueado!
    bm_pa_r = bmesh.new()
    add_railing_polyline_bm(
        bm_pa_r, [(-28.80, 0.40), (-23.35, 0.40), (-23.35, 1.85)], z_base=Z_GUARDIA_PRETIL, h=0.90, post_step=1.60,
    )
    finalize_bm(bm_pa_r, "PA_Oeste_Barandal_Terraza_Rojo", m_rail_rojo, col, smooth=True)

    # 4. MARQUESINA ROJA BAER (X in [-16.10, -6.22] = 9.88 m, Y in [-25.15, -4.09] = 21.06 m)
    # 6 Columnas cilíndricas GRIS GRAFITO real 2026 (confirmado por usuario)
    col_idx = 1
    for cx in (-14.95, -7.37):
        for cy in (-23.60, -14.60, -6.20):
            create_cylinder(col, f"BAER_Columna_{col_idx:02d}", cx, cy, Z_ROAD, Z_BAER_PLAFON, 0.28, m_col_gris, segs=36)
            create_cylinder(col, f"BAER_Columna_Base_{col_idx:02d}", cx, cy, Z_ROAD, Z_ROAD + 0.14, 0.32, mats["gris_guardia"], segs=24)
            col_idx += 1

    # 3 Islas Peatonales Transversales de Concreto Lavado con Extremos Curvos bajo los 3 pares de columnas BAER
    for idx_is, iy_c in enumerate((-23.60, -14.60, -6.20), start=1):
        isl_o = sample_rounded_rect(-15.85, -6.47, iy_c - 0.68, iy_c + 0.68, r_tl=0.66, r_tr=0.66, r_br=0.66, r_bl=0.66, segs=8)
        isl_i = sample_rounded_rect(-15.65, -6.67, iy_c - 0.50, iy_c + 0.50, r_tl=0.48, r_tr=0.48, r_br=0.48, r_bl=0.48, segs=8)
        create_extruded_poly(col, f"BAER_Isla_Peatonal_Brocal_{idx_is:02d}", isl_o, Z_ROAD, Z_ACERA + 0.015, mats["amarillo_brocal"], mats["amarillo_brocal"])
        create_extruded_poly(col, f"BAER_Isla_Peatonal_Relleno_{idx_is:02d}", isl_i, Z_ROAD + 0.01, Z_ACERA + 0.022, m_lavado, m_lavado, tile_size=1.4)
    # Pasos peatonales cebra blancos entre las islas bajo la marquesina
    for cy_z in (-19.10, -10.40):
        for k_z in range(5):
            zx0 = -14.20 + k_z * 1.35
            create_box(col, f"BAER_Paso_Cebra_{cy_z:.0f}_{k_z+1}", zx0, zx0 + 0.65, cy_z - 1.15, cy_z + 1.15, Z_ROAD, Z_ROAD + 0.008, mats["pintura_blanca_vial"])

    create_box(
        col, "BAER_Marquesina_Cuerpo", -16.10, -6.22, -25.15, -1.71,
        Z_BAER_PLAFON, Z_BAER_TOP, m_red, face_mats={"-Z": m_plaf, "+Z": m_roof_rojo}, bevel=0.015,
    )
    # Focos LED redondos empotrados bajo plafón BAER (reemplazan cajas cuadradas negras)
    for lx in (-13.10, -9.22):
        for ly in (-22.2, -18.0, -13.8, -9.6, -5.8):
            create_cylinder(col, f"BAER_Plafon_LED_Aro_{lx:.1f}_{ly:.1f}", lx, ly, Z_BAER_PLAFON - 0.006, Z_BAER_PLAFON, 0.14, mats["blanco_columna"], segs=18)
            create_cylinder(col, f"BAER_Plafon_LED_Foco_{lx:.1f}_{ly:.1f}", lx, ly, Z_BAER_PLAFON - 0.010, Z_BAER_PLAFON - 0.002, 0.10, mats["led_plafon"], segs=16)

    # Rótulo frontal 4K + Rótulos Laterales 4K en AMBOS faldones de 21.06 m (Este y Oeste, VID05)
    create_uv_quad(
        col,
        "BAER_Rotulo_Frontal_4K",
        (
            Vector((-16.08, -25.158, Z_BAER_PLAFON + 0.02)),
            Vector((-6.24, -25.158, Z_BAER_PLAFON + 0.02)),
            Vector((-6.24, -25.158, Z_BAER_TOP - 0.02)),
            Vector((-16.08, -25.158, Z_BAER_TOP - 0.02)),
        ),
        mats["faldon_baer_tex"],
    )
    create_uv_quad(
        col,
        "BAER_Rotulo_Lateral_Este_4K",
        (
            Vector((-6.212, -25.13, Z_BAER_PLAFON + 0.02)),
            Vector((-6.212, -1.73, Z_BAER_PLAFON + 0.02)),
            Vector((-6.212, -1.73, Z_BAER_TOP - 0.02)),
            Vector((-6.212, -25.13, Z_BAER_TOP - 0.02)),
        ),
        mats["faldon_baer_lateral_tex"],
    )
    create_uv_quad(
        col,
        "BAER_Rotulo_Lateral_Oeste_4K",
        (
            Vector((-16.108, -1.73, Z_BAER_PLAFON + 0.02)),
            Vector((-16.108, -25.13, Z_BAER_PLAFON + 0.02)),
            Vector((-16.108, -25.13, Z_BAER_TOP - 0.02)),
            Vector((-16.108, -1.73, Z_BAER_TOP - 0.02)),
        ),
        mats["faldon_baer_lateral_tex"],
    )

    bm_br = bmesh.new()
    add_railing_polyline_bm(
        bm_br, [(-16.00, -1.80), (-16.00, -25.05), (-6.32, -25.05), (-6.32, -1.80)],
        z_base=Z_BAER_TOP, h=0.35, post_step=2.20, r_rail=0.014, r_post=0.016,
    )
    finalize_bm(bm_br, "BAER_Barandal_Superior", m_rail_rojo, col, smooth=True)

    bm_fl = bmesh.new()
    for fx in (-14.70, -12.35, -9.95, -7.60):
        add_cyl_bm(bm_fl, Vector((fx, -25.05, Z_BAER_TOP)), Vector((fx, -25.48, Z_BAER_TOP + 0.25)), 0.013, segs=8)
        m = (
            Matrix.Translation((fx, -25.52, Z_BAER_TOP + 0.27))
            @ Euler((math.radians(34.0), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal((0.20, 0.08, 0.12, 1.0))
        )
        bmesh.ops.create_cube(bm_fl, size=1.0, matrix=m)
    finalize_bm(bm_fl, "BAER_Reflectores_Superiores", mats["blanco_columna"], col, smooth=False)

    ox, oy = -12.60, -26.80
    bm_ob = bmesh.new()
    b0, b1 = 0.44, 0.24
    vb = [
        bm_ob.verts.new((ox - b0, oy - b0, 0.00)), bm_ob.verts.new((ox + b0, oy - b0, 0.00)),
        bm_ob.verts.new((ox + b0, oy + b0, 0.00)), bm_ob.verts.new((ox - b0, oy + b0, 0.00)),
    ]
    vt = [
        bm_ob.verts.new((ox - b1, oy - b1, 1.62)), bm_ob.verts.new((ox + b1, oy - b1, 1.62)),
        bm_ob.verts.new((ox + b1, oy + b1, 1.62)), bm_ob.verts.new((ox - b1, oy + b1, 1.62)),
    ]
    bm_ob.faces.new(list(reversed(vb)))
    bm_ob.faces.new(vt)
    for i in range(4):
        j = (i + 1) % 4
        bm_ob.faces.new((vb[i], vb[j], vt[j], vt[i]))
    finalize_bm(bm_ob, "BAER_Obelisco_Blanco", mats["blanco_columna"], col, tile_size=0.8)
    create_box(col, "BAER_Obelisco_Remate", ox - 0.30, ox + 0.30, oy - 0.30, oy + 0.30, 1.62, 1.75, mats["blanco_columna"], bevel=0.01)
    create_box(col, "BAER_Obelisco_Placa_Roja", ox - 0.16, ox + 0.16, oy - 0.31, oy - 0.29, 1.64, 1.73, m_red)


# =============================================================================
# SECTOR 4: ALA IZQUIERDA (GUARDIA) + 2DO PISO VOLADO GRIS + BÓVEDA ESCALERA
# =============================================================================
def build_sector_4_ala_izquierda_guardia(mats: dict[str, bpy.types.Material], tpl_outdoor_ac=None) -> None:
    col = make_col("04_Ext_Ala_Izquierda_Guardia")
    m_blue = mats["azul_fachada"]
    m_col_gris = mats["columna_gris_grafito"]
    m_vol = mats["gris_volado_2p"]
    m_vol_bl = mats["blanco_fascia_volado"]
    m_entrec = mats["entrecalle_gris"]
    m_plaf = mats["plafon_blanco"]
    m_blk = mats["aluminio_negro"]
    m_vazul = mats["vidrio_azul"]
    m_vosc = mats["vidrio_oscuro"]
    m_roof_rojo = mats["impermeable_techo_rojo"]

    # 1. Tramo frontal Guardia (X in [-40.22, -28.38], Y = 0.34, Z = 0.00..5.35 m; 4 bandas de 1.34 m!)
    create_box(col, "Guardia_Frente_Pilar_Izq", -40.22, -38.45, 0.34, 1.05, 0.00, Z_GUARDIA_LINTEL, m_blue)
    create_box(col, "Guardia_Puerta_Fondo", -38.45, -36.45, 1.05, 1.25, 0.00, Z_GUARDIA_LINTEL, mats["negro_interior"])
    # Puerta doble con hojas oscuras abajo (0..2.06) y montante cian arriba (2.06..2.68, macro_03_P31)
    create_framed_window_y(
        col, "Guardia_Puerta_Doble", -38.45, -36.45, 0.90, 0.00, Z_GUARDIA_TRANSOM, 2, m_blk, m_vosc, frame_t=0.048,
    )
    create_framed_window_y(
        col, "Guardia_Puerta_Montante", -38.45, -36.45, 0.90, Z_GUARDIA_TRANSOM, Z_GUARDIA_LINTEL, 1, m_blk, m_vazul, frame_t=0.048,
    )
    create_box(col, "Guardia_Machon_Central", -36.45, -35.75, 0.34, 1.05, 0.00, Z_GUARDIA_LINTEL, m_blue)
    create_box(col, "Guardia_Frente_Friso_Sup", -40.22, -28.38, 0.34, 1.05, Z_GUARDIA_LINTEL, Z_GUARDIA_PRETIL, m_blue)
    for z_ent in (1.34, Z_GUARDIA_LINTEL):
        create_box(col, f"Guardia_Frente_Entrecalle_{z_ent:.2f}", -40.22, -38.45, 0.330, 0.342, z_ent - 0.014, z_ent + 0.014, m_entrec)
        create_box(col, f"Guardia_Machon_Entrecalle_{z_ent:.2f}", -36.45, -35.75, 0.330, 0.342, z_ent - 0.014, z_ent + 0.014, m_entrec)
    create_box(col, "Guardia_Entrecalle_Sup", -40.22, -28.38, 0.330, 0.342, Z_GUARDIA_ENT_SUP - 0.014, Z_GUARDIA_ENT_SUP + 0.014, m_entrec)

    # Loggia piso-a-techo SIN antepecho azul (Z = 0.00..2.68) + 2 Columnas cilíndricas GRIS GRAFITO (r = 0.16 m)
    create_box(col, "Guardia_Loggia_Plafon", -35.75, -28.38, 0.36, 3.20, Z_GUARDIA_LINTEL, Z_GUARDIA_LINTEL + 0.14, m_plaf)
    for idx, cx in enumerate((-33.35, -30.95), start=1):
        create_cylinder(col, f"Guardia_Columna_Gris_{idx:02d}", cx, 0.70, 0.00, Z_GUARDIA_LINTEL, 0.16, m_col_gris, segs=32)
    create_box(col, "Guardia_Loggia_Fondo", -35.75, -30.95, 1.25, 1.40, 0.00, Z_GUARDIA_LINTEL, mats["negro_interior"])
    create_framed_window_y(col, "Guardia_Loggia_Ventanal", -35.75, -30.95, 0.96, 0.00, Z_GUARDIA_LINTEL, 2, m_blk, m_vosc, frame_t=0.055)
    create_box(col, "Guardia_Pasaje_Fondo", -30.95, -28.38, 3.10, 3.30, 0.00, Z_GUARDIA_LINTEL, mats["negro_interior"])

    # Muro lateral de retranqueo (X = -40.22, Y in [0.34, 10.97], Z = 0.00..5.35 m) con 2 vanos verticales oscuros estrechos (macro_04_P34)
    create_box(col, "Guardia_Muro_Retranqueo_S", -40.22, -39.90, 1.05, 7.60, 0.00, Z_GUARDIA_LINTEL, m_blue)
    create_box(col, "Guardia_Muro_Retranqueo_M", -40.22, -39.90, 8.75, 9.15, 0.00, Z_GUARDIA_LINTEL, m_blue)
    create_box(col, "Guardia_Muro_Retranqueo_N", -40.22, -39.90, 10.45, 10.97, 0.00, Z_GUARDIA_LINTEL, m_blue)
    create_box(col, "Guardia_Muro_Retranqueo_Sup", -40.22, -39.90, 1.05, 10.97, Z_GUARDIA_LINTEL, Z_GUARDIA_PRETIL, m_blue)
    create_box(col, "Guardia_Muro_Retranqueo_Vano1", -39.92, -39.65, 7.60, 8.75, 0.00, Z_GUARDIA_LINTEL, mats["negro_interior"])
    create_box(col, "Guardia_Muro_Retranqueo_Vano2", -39.92, -39.65, 9.15, 10.45, 0.00, Z_GUARDIA_LINTEL, mats["negro_interior"])
    for z_ent in (1.34, Z_GUARDIA_LINTEL, Z_GUARDIA_ENT_SUP):
        create_box(col, f"Guardia_Retranqueo_Entrecalle_{z_ent:.2f}", -40.23, -40.21, 0.34, 10.97, z_ent - 0.014, z_ent + 0.014, m_entrec)

    # 2. Tramo Extremo Izquierdo: PB Azul Retranqueado (X in [-52.60, -40.22]) + 3 Columnas Azules + 2do Piso Volado (3.55..6.85 m)
    create_box(col, "Guardia_Ext_PB_Antepecho", -52.60, -42.00, 10.97, 11.35, 0.00, 0.40, m_blue)
    create_box(col, "Guardia_Ext_PB_Friso", -52.60, -40.22, 10.97, 11.35, 2.35, Z_GUARDIA_2P_SOFFIT, m_blue)
    create_box(col, "Guardia_Ext_PB_Pilar_Oeste", -52.60, -51.90, 10.97, 25.35, 0.00, Z_GUARDIA_2P_SOFFIT, m_blue)
    create_framed_window_x(col, "Guardia_Ext_PB_Vent_Lat_Oeste", -52.61, 11.40, 12.60, 0.40, 2.35, 1, m_blk, m_vazul, frame_t=0.04)
    # 2 columnas/montantes estructurales delgados gris grafito separando muro cortina cian (macro_04_P34)
    for idx_m, cx_m in enumerate((-48.80, -45.40), start=1):
        create_box(col, f"Guardia_Ext_PB_Col_Gris_{idx_m}", cx_m - 0.09, cx_m + 0.09, 10.96, 11.35, 0.40, 2.35, m_col_gris)
    create_framed_window_y(col, "Guardia_Ext_PB_Ventanal_Cian_1", -51.90, -48.89, 11.12, 0.40, 2.35, 2, m_blk, m_vazul)
    create_framed_window_y(col, "Guardia_Ext_PB_Ventanal_Cian_2", -48.71, -45.49, 11.12, 0.40, 2.35, 2, m_blk, m_vazul)
    create_framed_window_y(col, "Guardia_Ext_PB_Ventanal_Cian_3", -45.31, -42.00, 11.12, 0.40, 2.35, 2, m_blk, m_vazul)
    create_box(col, "Guardia_Ext_PB_Pasaje_Fondo", -42.00, -40.22, 12.80, 13.00, 0.00, 2.35, mats["negro_interior"])

    # 3 Columnas Cuadradas Azules bajo el Volado Oeste (X = -54.85, Z = 0.00..3.55)
    for idx, cy_v in enumerate((10.60, 14.80, 19.00), start=1):
        create_box(col, f"Guardia_Volado_Columna_Azul_{idx:02d}", -55.05, -54.65, cy_v - 0.20, cy_v + 0.20, 0.00, Z_GUARDIA_2P_SOFFIT, m_blue)

    # Segundo Piso Volado Gris Medio (X in [-55.40, -40.22], Y in [9.80, 25.35], Z = 3.55..6.85 m)
    # Banda 1: Viga/antepecho inferior gris medio (3.55..4.80 Sur/Oeste; Este bajado a 4.35 para despejar muro cortina plateado!)
    create_box(
        col, "Guardia_2P_Volado_Losa_Inf", -55.40, -40.32, 9.80, 25.35, Z_GUARDIA_2P_SOFFIT, 4.80, m_vol,
        face_mats={"-Z": m_plaf}, bevel=0.012,
    )
    create_box(
        col, "Guardia_2P_Volado_Losa_Inf_Este", -40.32, -40.22, 9.80, 25.35, Z_GUARDIA_2P_SOFFIT, 4.35, m_vol,
        face_mats={"-Z": m_plaf}, bevel=0.010,
    )
    # Banda 2: Núcleo remetido + Banda corrida ventanas/letrero de 14 módulos (4.80..5.60)
    create_box(col, "Guardia_2P_Volado_Nucleo", -55.20, -40.32, 10.00, 25.35, 4.80, 6.25, m_vol)
    create_box(col, "Guardia_2P_Banda_Pilares_Fondo", -55.38, -55.12, 9.80, 10.05, 4.80, 5.60, m_vol)
    create_box(col, "Guardia_2P_Banda_Pilares_Atras", -55.38, -55.12, 25.05, 25.35, 4.80, 5.60, m_vol)
    create_box(col, "Guardia_2P_Banda_Este_Fondo", -40.32, -40.22, 9.80, 10.30, 4.35, 6.25, m_vol)
    create_box(col, "Guardia_2P_Banda_Este_Atras", -40.32, -40.22, 24.70, 25.35, 4.35, 6.25, m_vol)
    create_box(col, "Guardia_Fascia_Marco_Inf", -55.38, -40.22, 9.90, 10.00, 4.80, 4.84, m_blk)
    create_box(col, "Guardia_Fascia_Marco_Sup", -55.38, -40.22, 9.90, 10.00, 5.56, 5.60, m_blk)
    create_uv_quad(
        col,
        "Guardia_Fascia_Industrial_Frente",
        (
            Vector((-55.36, 9.940, 4.80)),
            Vector((-40.24, 9.940, 4.80)),
            Vector((-40.24, 9.940, 5.60)),
            Vector((-55.36, 9.940, 5.60)),
        ),
        mats["fascia_industrial_izq_tex"],
    )
    create_framed_window_x(col, "Guardia_2P_Banda_Ventanales_Oeste", -55.34, 10.05, 25.05, 4.80, 5.60, 13, m_blk, m_vosc, frame_t=0.04)
    # Fachada Este real de Guardia_2P_Volado: muro cortina aluminio plateado 3 filas x 10 módulos (Z=4.35..6.20, VID04_f197/VID03_v3_007)
    create_box(col, "Guardia_2P_Este_Fondo", -40.30, -40.23, 10.30, 24.70, 4.35, 6.20, mats["negro_interior"])
    create_framed_window_x(col, "Guardia_2P_Banda_Ventanales_Este", -40.21, 10.30, 24.70, 4.35, 6.20, 10, mats["aluminio_plata"], m_vosc, frame_t=0.04)
    bm_eh = bmesh.new()
    for hz_e in (5.30, 5.80):
        bmesh.ops.create_cube(bm_eh, size=1.0, matrix=Matrix.Translation((-40.20, 17.50, hz_e)) @ Matrix.Diagonal((0.04, 14.40, 0.045, 1.0)))
    add_cyl_bm(bm_eh, Vector((-40.24, 9.86, 6.85)), Vector((-40.24, 9.86, 7.72)), 0.018, segs=8)
    add_cyl_bm(bm_eh, Vector((-40.24, 9.86, 7.72)), Vector((-40.24, 11.40, 6.85)), 0.016, segs=8)
    finalize_bm(bm_eh, "Guardia_2P_Este_Travesanos_y_Tirante", mats["aluminio_plata"], col, smooth=False)
    for idx_vs, vy_s in enumerate((11.40, 15.80), start=1):
        if tpl_outdoor_ac is not None:
            spawn_instance(f"Guardia_2P_Este_Split_{idx_vs:02d}", tpl_outdoor_ac, col, pos=(-40.22, vy_s, 4.18), rot_deg=(90.0, 0.0, 90.0), scale=0.72)
        else:
            create_box(col, f"Guardia_2P_Este_Split_{idx_vs:02d}", -40.20, -39.85, vy_s - 0.34, vy_s + 0.34, 3.85, 4.32, mats["blanco_columna"])

    # Banda 3: Tricolor Sur borde-a-borde + Franja Blanca Oeste + esquineros cerrados (5.60..6.25)
    create_box(col, "Guardia_2P_Esquina_Sup_Oeste", -55.40, -55.12, 9.82, 10.05, 5.60, 6.25, m_vol)
    create_box(col, "Guardia_2P_Esquina_Sup_Este", -40.32, -40.22, 9.82, 10.05, 5.60, 6.25, m_vol)
    create_uv_quad(
        col,
        "Guardia_Valla_Tricolor_Frente",
        (
            Vector((-55.38, 9.800, 5.60)),
            Vector((-40.22, 9.800, 5.60)),
            Vector((-40.22, 9.800, 6.25)),
            Vector((-55.38, 9.800, 6.25)),
        ),
        mats["valla_tricolor_tex"],
    )
    create_box(col, "Guardia_2P_Fascia_Blanca_Oeste", -55.38, -55.18, 9.95, 25.35, 5.60, 6.25, m_vol_bl)

    # Banda 4: Cornisa/Remate Superior Volado Gris Medio (6.25..6.85, vuelo 8 cm proyectando sombra fina sobre amarillo)
    create_box(
        col, "Guardia_2P_Volado_Remate_Sup", -55.46, -40.18, 9.72, 25.35, 6.25, Z_GUARDIA_2P_TOP, m_vol,
        face_mats={"+Z": m_roof_rojo}, bevel=0.010,
    )

    # Barandal perimetral superior de 4 barras galvanizado del 2do Piso Volado (Z = 6.85..7.72) + pararrayos SO
    bm_vs = bmesh.new()
    add_slender_parapet_railing_bm(
        bm_vs, [(-40.30, 9.86), (-55.34, 9.86), (-55.34, 25.25)], z_base=Z_GUARDIA_2P_TOP, h=0.88, post_step=1.55
    )
    finalize_bm(bm_vs, "Guardia_2P_Barandal_Superior", mats["acero_barandal_fino"], col)
    create_cylinder(col, "Guardia_2P_Pararrayos_SO", -55.25, 9.95, Z_GUARDIA_2P_TOP, Z_GUARDIA_2P_TOP + 1.65, 0.018, mats["acero_barandal_fino"], segs=8)

    # Escalera metálica exterior con bóveda de lámina acanalada gris bajo el volado Oeste (X = -53.70, VID07/VID08)
    bm_eb = bmesh.new()
    for sx_e in (-54.22, -53.18):
        add_cyl_bm(bm_eb, Vector((sx_e, 15.00, 0.00)), Vector((sx_e, 21.20, Z_GUARDIA_2P_SOFFIT)), 0.036, segs=8)
    n_eb = 15
    for k_e in range(n_eb):
        ey_e = 15.00 + (k_e + 0.5) * (6.20 / n_eb)
        ez_e = (k_e + 1) * (Z_GUARDIA_2P_SOFFIT / n_eb)
        m_se = Matrix.Translation((-53.70, ey_e, ez_e - 0.02)) @ Matrix.Diagonal((1.00, 0.28, 0.036, 1.0))
        bmesh.ops.create_cube(bm_eb, size=1.0, matrix=m_se)
    finalize_bm(bm_eb, "Guardia_Ext_Escalera_Metalica", m_blk, col, smooth=False)

    bm_bv = bmesh.new()
    r_bv = 0.70
    cx_bv = -53.70
    n_arc = 12
    for j_seg in range(10):
        y0_s = 15.20 + j_seg * 0.62
        y1_s = y0_s + 0.62
        z0_s = 2.05 + j_seg * ((Z_GUARDIA_2P_SOFFIT - 1.25) / 10.0)
        z1_s = 2.05 + (j_seg + 1) * ((Z_GUARDIA_2P_SOFFIT - 1.25) / 10.0)
        for k_a in range(n_arc):
            a0 = math.pi * (k_a / n_arc)
            a1 = math.pi * ((k_a + 1) / n_arc)
            v0 = bm_bv.verts.new((cx_bv + r_bv * math.cos(a0), y0_s, z0_s + r_bv * 0.55 * math.sin(a0)))
            v1 = bm_bv.verts.new((cx_bv + r_bv * math.cos(a1), y0_s, z0_s + r_bv * 0.55 * math.sin(a1)))
            v2 = bm_bv.verts.new((cx_bv + r_bv * math.cos(a1), y1_s, z1_s + r_bv * 0.55 * math.sin(a1)))
            v3 = bm_bv.verts.new((cx_bv + r_bv * math.cos(a0), y1_s, z1_s + r_bv * 0.55 * math.sin(a0)))
            bm_bv.faces.new((v0, v1, v2, v3))
    finalize_bm(bm_bv, "Guardia_Ext_Escalera_Boveda", mats["techo_corrugado_gris"], col, smooth=True)

    # Barandal de azotea PB Ala Izquierda (Z = 5.35..6.25) en ACERO GALVANIZADO FINO + 2 reflectores LED (macro_03_P31)
    bm_gr = bmesh.new()
    add_slender_parapet_railing_bm(
        bm_gr, [(-28.80, 0.40), (-40.10, 0.40), (-40.10, 9.75)], z_base=Z_GUARDIA_PRETIL, h=0.90, post_step=1.60,
    )
    finalize_bm(bm_gr, "Guardia_Barandal_Azotea", mats["acero_barandal_fino"], col, smooth=True)
    for idx_rf, x_rf in enumerate((-37.4, -30.2), start=1):
        create_box(col, f"Guardia_Reflector_{idx_rf}", x_rf - 0.10, x_rf + 0.10, 0.36, 0.44, Z_GUARDIA_PRETIL + 0.58, Z_GUARDIA_PRETIL + 0.70, mats["blanco_columna"])


# =============================================================================
# SECTOR 5: FACHADA POSTERIOR AIRSIDE (56.66 M) + PA ECO/DELTA + LOSA CUBIERTA PB
# =============================================================================
def build_sector_5_fachada_airside(mats: dict[str, bpy.types.Material], tpl_outdoor_ac=None) -> None:
    col = make_col("05_Ext_Fachada_Airside")
    m_blue = mats["azul_fachada"]
    m_blk = mats["aluminio_negro"]
    m_vazul = mats["vidrio_azul"]
    m_vosc = mats["vidrio_oscuro"]
    m_rail_rojo = mats["rojo_oxido_metal"]
    m_roof_rojo = mats["impermeable_techo_rojo"]
    m_alero_gris = mats["concreto_alero_gris"]
    m_col_gris = mats["columna_gris_grafito"]

    # 1. Frente Recto Principal de Plataforma Airside (56.65 m: X in [-27.42, +29.23], Y = 45.60, Z = 0.00..4.45)
    bays = [(-21.50, -15.00), (-10.50, -4.50), (-0.50, 4.00), (8.50, 14.00), (18.00, 24.00)]
    y_air = 45.60
    create_box(col, "Airside_Friso_Superior", -27.42, 29.23, y_air - 0.35, y_air, 2.75, Z_PRETIL_PB, m_blue)
    create_box(col, "Airside_Entrecalle", -27.42, 29.23, y_air, y_air + 0.010, Z_ENTRECALLE - 0.012, Z_ENTRECALLE + 0.012, mats["entrecalle_gris"])

    cur_x = -27.42
    for idx, (bx0, bx1) in enumerate(bays, start=1):
        create_box(col, f"Airside_Pilar_{idx:02d}", cur_x, bx0, y_air - 0.35, y_air, 0.00, 2.75, m_blue)
        create_framed_window_y(col, f"Airside_Porton_Embarque_{idx:02d}", bx0, bx1, y_air - 0.14, 0.00, 2.75, 4, m_blk, m_vosc, transom_z=2.15)
        cur_x = bx1
    create_box(col, "Airside_Pilar_Final", cur_x, 29.23, y_air - 0.35, y_air, 0.00, 2.75, m_blue)

    # Voladizo blanco horizontal en fachada Norte Airside (X in [-20.00, -9.00], Y in [45.60, 48.10], Z = 3.15..3.55 m)
    create_box(
        col, "Airside_Voladizo_Blanco_Cuerpo", -20.00, -9.00, y_air, y_air + 2.50, 3.15, 3.55,
        mats["blanco_columna"], face_mats={"+Z": mats["techo_aux_blanco"], "-Z": mats["plafon_blanco"]}, bevel=0.015,
    )
    bm_vb = bmesh.new()
    for bx0, bx1, by0, by1 in (
        (-20.02, -8.98, y_air + 2.48, y_air + 2.52),
        (-20.02, -19.98, y_air, y_air + 2.48),
        (-9.02, -8.98, y_air, y_air + 2.48),
    ):
        bmesh.ops.create_cube(
            bm_vb, size=1.0,
            matrix=Matrix.Translation((0.5 * (bx0 + bx1), 0.5 * (by0 + by1), 3.55))
            @ Matrix.Diagonal((bx1 - bx0, by1 - by0, 0.04, 1.0)),
        )
    finalize_bm(bm_vb, "Airside_Voladizo_Blanco_Borde", mats["aluminio_plata"], col, smooth=False)
    bm_vm = bmesh.new()
    for mx_b in (-19.20, -16.85, -14.50, -12.15, -9.80):
        hw_b = 0.05
        v0 = bm_vm.verts.new((mx_b - hw_b, y_air, 2.82))
        v1 = bm_vm.verts.new((mx_b + hw_b, y_air, 2.82))
        v2 = bm_vm.verts.new((mx_b + hw_b, y_air + 1.80, 3.07))
        v3 = bm_vm.verts.new((mx_b - hw_b, y_air + 1.80, 3.07))
        v4 = bm_vm.verts.new((mx_b - hw_b, y_air + 1.80, 3.15))
        v5 = bm_vm.verts.new((mx_b + hw_b, y_air + 1.80, 3.15))
        v6 = bm_vm.verts.new((mx_b + hw_b, y_air, 3.15))
        v7 = bm_vm.verts.new((mx_b - hw_b, y_air, 3.15))
        bm_vm.faces.new((v0, v1, v2, v3))
        bm_vm.faces.new((v4, v5, v6, v7))
        bm_vm.faces.new((v0, v3, v4, v7))
        bm_vm.faces.new((v1, v6, v5, v2))
        bm_vm.faces.new((v3, v2, v5, v4))
        bm_vm.faces.new((v0, v7, v6, v1))
    finalize_bm(bm_vm, "Airside_Voladizo_Blanco_Mensulas", mats["blanco_columna"], col, smooth=False)
    for lx_v in (-18.5, -15.8, -13.2, -10.5):
        create_cylinder(col, f"Airside_Voladizo_LED_Aro_{lx_v:.1f}", lx_v, y_air + 1.25, 3.144, 3.15, 0.12, mats["blanco_columna"], segs=16)
        create_cylinder(col, f"Airside_Voladizo_LED_Foco_{lx_v:.1f}", lx_v, y_air + 1.25, 3.140, 3.148, 0.085, mats["led_plafon"], segs=14)

    # Barandal metálico ROJO ÓXIDO de 2 rieles sobre pretil Airside (z_base = Z_PRETIL_PB = 4.45 m, tope 5.40 m, VID01)
    bm_ar = bmesh.new()
    add_railing_polyline_bm(
        bm_ar, [(-27.30, y_air - 0.12), (29.10, y_air - 0.12)], z_base=Z_PRETIL_PB, h=0.95, post_step=2.00
    )
    finalize_bm(bm_ar, "Airside_Barandal_Azotea", m_rail_rojo, col, smooth=True)

    # 2. 3 Escalonamientos Ortogonales Suroeste (X in [-55.40, -27.42])
    create_box(col, "Airside_SW_Lat1", -27.42, -27.08, 34.76, 45.25, 0.00, Z_ROOF_PB_LOW, m_blue)
    create_box(col, "Airside_SW_Muro1", -40.92, -27.42, 34.42, 34.76, 0.00, 4.05, m_blue)
    create_framed_window_y(col, "Airside_SW_Ventana1", -38.50, -30.50, 34.77, 1.45, 2.55, 4, m_blk, m_vosc)
    create_box(col, "Airside_SW_Lat2", -40.92, -40.58, 32.23, 34.42, 0.00, 4.05, m_blue)
    create_box(col, "Airside_SW_Muro2", -52.34, -40.92, 31.89, 32.23, 0.00, 4.05, m_blue)
    create_framed_window_y(col, "Airside_SW_Ventana2", -50.20, -43.20, 32.24, 1.45, 2.55, 3, m_blk, m_vosc)
    create_box(col, "Airside_SW_Lat3", -52.34, -52.00, 25.35, 31.89, 0.00, 4.05, m_blue)
    create_box(col, "Airside_SW_Muro3", -55.05, -52.34, 25.00, 25.35, 0.00, Z_GUARDIA_2P_SOFFIT, m_blue)

    # 3. Frente Airside de Planta Alta (Aula Eco + Área de Descanso 2 en Y = 23.50..30.60, sin colisión con Nave Central!)
    create_box(
        col, "PA_Airside_Aula_Eco", -20.18, -6.18, 25.60, 30.60, Z_PRETIL_PB, Z_PRETIL_PA_LAT, m_blue, face_mats={"+Z": m_roof_rojo}
    )
    create_box(col, "PA_Area_Descanso_2_Losa", -20.18, -6.18, 23.50, 25.50, Z_ROOF_PB_LOW, Z_PRETIL_PB + 0.16, m_roof_rojo)
    create_box(col, "PA_Area_Descanso_2_Antepecho_S", -20.18, -6.18, 23.42, 23.54, Z_PRETIL_PB + 0.16, 5.55, m_blue)
    create_box(col, "PA_Area_Descanso_2_Antepecho_O", -20.18, -20.00, 23.54, 25.50, Z_PRETIL_PB + 0.16, 5.55, m_blue)
    create_box(col, "PA_Area_Descanso_2_Albardilla", -20.20, -6.18, 23.40, 23.55, 5.55, 5.65, m_alero_gris)
    # Paso abierto hacia INT-5B (Pasillo Oeste Banca Turquesa) y cubierta superior en Z = 7.95 m
    create_box(
        col, "PA_Area_Descanso_2_Cubierta", -20.18, -6.00, 23.50, 25.50, 7.90, 8.15, m_blue,
        face_mats={"+Z": m_roof_rojo, "-Z": mats["plafon_blanco"]},
    )
    create_framed_window_y(col, "PA_Descanso2_Vent_Celosia_1", -17.80, -15.60, 25.48, 5.80, 6.75, 2, m_blk, m_vosc)
    create_framed_window_y(col, "PA_Descanso2_Vent_Celosia_2", -13.20, -11.00, 25.48, 5.80, 6.75, 2, m_blk, m_vosc)
    create_cylinder(col, "PA_Descanso2_Bajante_Rojo", -6.32, 25.35, Z_PRETIL_PB + 0.16, Z_PRETIL_PA_LAT, 0.036, m_rail_rojo, segs=10)
    create_cylinder(col, "PA_Descanso2_Columna_Gris", -9.20, 23.56, Z_PRETIL_PB + 0.16, 7.60, 0.16, m_col_gris, segs=24)

    create_framed_window_y(col, "PA_Airside_Eco_Vent1", -19.20, -13.60, 30.62, 5.65, 6.75, 4, m_blk, m_vazul)
    create_framed_window_y(col, "PA_Airside_Eco_Vent2", -12.40, -6.80, 30.62, 5.65, 6.75, 4, m_blk, m_vazul)

    # 4. Sistema Multi-Nivel Real de Cubiertas Exteriores Rojas PB (6 cotas distintas: 3.45 / 3.75 / 3.85 / 3.90 / 4.05 / 4.20 / 4.45 m)
    pb_roof_poly = [
        (0.01, 0.36),
        (29.22, 0.36),
        (29.22, 15.80),
        (29.10, 26.47),
        (29.10, 45.45),
        (-27.30, 45.45),
        (-27.30, 34.62),
        (-40.80, 34.62),
        (-40.80, 32.10),
        (-52.22, 32.10),
        (-52.22, 11.10),
        (-40.10, 11.10),
        (-40.10, 0.48),
        (-6.18, 0.48),
    ]
    # Losa base estanca en Z_PATIO_AC = 3.75 m (el Patio Tecnico A/C queda hundido en 3.75 m!)
    create_extruded_poly(col, "PB_Losa_Cubierta_Principal", pb_roof_poly, 3.45, Z_PATIO_AC, m_roof_rojo, m_blue, tile_size=2.0)

    # R3: Azotea Central Baja + Franja Este Baja (Z = 3.90 m)
    create_box(col, "PB_Azotea_Este_Baja_y_EsquinaDer", 11.47, 29.235, 11.50, 22.00, Z_PATIO_AC, Z_ROOF_PB_LOW, m_blue, face_mats={"+Z": m_roof_rojo})
    create_box(col, "PB_Azotea_EsquinaDer_Frontal", 24.405, 29.235, 0.355, 11.495, Z_PATIO_AC, Z_ROOF_PB_LOW, m_blue, face_mats={"+Z": m_roof_rojo})
    # R4: Azotea Airside Norte (Z = 3.90 m) + HVAC paquete y codo al Oeste (f_00697/f_00765)
    create_box(col, "PB_Azotea_Airside_Norte", -27.30, 29.10, 28.50, 45.45, Z_PATIO_AC, Z_ROOF_PB_LOW, m_blue, face_mats={"+Z": m_roof_rojo})
    create_box(col, "Airside_HVAC_Zocalo_01", 10.45, 12.65, 30.15, 32.15, Z_ROOF_PB_LOW, Z_ROOF_PB_LOW + 0.18, m_roof_rojo)
    create_box(col, "Airside_HVAC_Paquete_01", 10.50, 12.60, 30.20, 32.10, Z_ROOF_PB_LOW + 0.18, 5.15, mats["gris_industrial"], bevel=0.02)
    create_box(col, "Airside_HVAC_Zocalo_02", 9.30, 10.50, 30.45, 31.85, Z_ROOF_PB_LOW, Z_ROOF_PB_LOW + 0.14, m_roof_rojo)
    create_box(col, "Airside_HVAC_Paquete_02", 9.35, 10.50, 30.50, 31.80, Z_ROOF_PB_LOW + 0.14, 4.82, mats["aluminio_ducto_hvac"], bevel=0.015)
    create_box(col, "Airside_Norte_Zocalo_Este", 16.50, 18.30, 31.20, 32.60, Z_ROOF_PB_LOW, Z_ROOF_PB_LOW + 0.24, m_roof_rojo)
    # R4-Oeste: Azotea Airside SW (Z = 4.05 m) — dividida en 2 escalones interiores sin solape coplanar ni voladizo en esquina NW
    create_box(col, "PB_Azotea_Airside_SW_E", -40.575, -27.425, 20.00, 34.415, Z_PATIO_AC, 4.05, m_blue, face_mats={"+Z": m_roof_rojo})
    create_box(col, "PB_Azotea_Airside_SW_W", -51.995, -40.575, 20.00, 31.885, Z_PATIO_AC, 4.05, m_blue, face_mats={"+Z": m_roof_rojo})
    # R2: Bahía Oeste Media + Canal Norte-Este + Plataforma NE + Chaflán 45° (Z = 4.20 m) + Muro Divisorio Airside
    create_box(col, "PB_Azotea_Bahia_Oeste_Media", 5.85, 11.15, 0.355, 28.40, Z_PATIO_AC, Z_ROOF_PB_CANAL, m_blue, face_mats={"+Z": m_roof_rojo})
    create_box(col, "PB_Losa_Cubierta_Desnivel_Frontal_O", 4.605, 5.845, 4.605, 8.40, Z_PATIO_AC, Z_ROOF_PB_CANAL, m_blue, face_mats={"+Z": m_roof_rojo})
    create_box(col, "PB_Azotea_Canal_Norte_Este", 11.15, 24.40, 22.00, 28.40, Z_PATIO_AC, Z_ROOF_PB_CANAL, m_blue, face_mats={"+Z": m_roof_rojo})
    create_box(col, "PB_Azotea_Norte_PatioAC_Enlace", 0.20, 5.85, 25.60, 28.40, Z_PATIO_AC, Z_ROOF_PB_LOW, m_blue, face_mats={"+Z": m_roof_rojo})
    create_box(col, "PB_Azotea_NE_Plataforma", 24.72, 29.235, 20.50, 28.40, Z_PATIO_AC, Z_ROOF_PB_CANAL, m_blue, face_mats={"+Z": m_roof_rojo})
    bm_chf = bmesh.new()
    v_chf = [
        bm_chf.verts.new((24.72, 19.88, Z_ROOF_PB_LOW)),
        bm_chf.verts.new((29.235, 19.88, Z_ROOF_PB_LOW)),
        bm_chf.verts.new((29.235, 20.50, Z_ROOF_PB_LOW)),
        bm_chf.verts.new((24.72, 20.50, Z_ROOF_PB_LOW)),
        bm_chf.verts.new((24.72, 20.50, Z_ROOF_PB_CANAL)),
        bm_chf.verts.new((29.235, 20.50, Z_ROOF_PB_CANAL)),
    ]
    bm_chf.faces.new((v_chf[0], v_chf[1], v_chf[5], v_chf[4]))
    bm_chf.faces.new((v_chf[3], v_chf[4], v_chf[5], v_chf[2]))
    bm_chf.faces.new((v_chf[0], v_chf[3], v_chf[2], v_chf[1]))
    bm_chf.faces.new((v_chf[0], v_chf[4], v_chf[3]))
    bm_chf.faces.new((v_chf[1], v_chf[2], v_chf[5]))
    finalize_bm(bm_chf, "PB_Azotea_NE_Chaflan", m_roof_rojo, col, smooth=False)

    create_box(col, "Azotea_Muro_Divisorio_Airside", 0.20, 28.90, 28.40, 28.72, Z_ROOF_PB_LOW, 5.80, m_blue)
    create_box(col, "Azotea_Muro_Div_Botagua", 0.20, 28.90, 28.34, 28.42, 5.50, 5.68, mats["aluminio_plata"])
    create_box(col, "Azotea_Muro_Div_Zocalo", 5.85, 28.90, 28.05, 28.40, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.22, m_roof_rojo)

    # R1: Plataforma Frontal Alta (Z = 4.45 m, contrahuellas rojas) + Guardia PB Alta (4.45 m) dejando hueco hundido PatioAC_Oeste
    create_box(col, "PB_Losa_Cubierta_Desnivel_Frontal", 11.475, 24.395, 0.355, 11.495, Z_PATIO_AC, Z_ROOF_PB, m_roof_rojo)
    create_box(col, "PB_Azotea_Frontal_Zocalo_Sur", 11.47, 24.40, 0.36, 1.85, Z_ROOF_PB, Z_ROOF_PB + 0.16, m_roof_rojo)
    create_box(
        col, "PB_Azotea_Guardia_Central_Alta", -27.95, -6.18, 0.48, 19.50, Z_PATIO_AC, Z_ROOF_PB, m_blue, face_mats={"+Z": m_roof_rojo}
    )
    create_box(
        col, "PB_Azotea_Guardia_Frontal_Sur", -40.10, -27.95, 0.48, 7.50, Z_PATIO_AC, Z_ROOF_PB, m_blue, face_mats={"+Z": m_roof_rojo}
    )
    create_box(
        col, "PB_Azotea_Guardia_Lateral_Oeste", -40.10, -34.50, 7.50, 20.00, Z_PATIO_AC, Z_ROOF_PB, m_blue, face_mats={"+Z": m_roof_rojo}
    )

    # Semimuro continuo en Z (Z_top = 5.05 m, espesor 0.32 m) + guardacantos rojos + pretil frontal Oeste
    create_box(col, "Azotea_Este_Semimuro_Z1_Sur", 11.15, 11.47, 0.36, 11.50, Z_ROOF_PB_LOW, 5.05, m_alero_gris, face_mats={"+X": m_blue})
    create_box(col, "Azotea_Este_Semimuro_Z1_Norte", 11.15, 11.47, 11.50, 22.00, Z_ROOF_PB_LOW, 5.05, m_alero_gris)
    create_box(col, "Azotea_Este_Semimuro_Z2_Centro", 11.47, 24.40, 21.68, 22.00, Z_ROOF_PB_LOW, 5.05, m_alero_gris)
    create_box(col, "Azotea_Este_Semimuro_Z3_Este", 24.40, 24.72, 21.68, 28.40, Z_ROOF_PB_LOW, 5.05, m_alero_gris)
    bm_zr = bmesh.new()
    for zx0, zx1, zy0, zy1, zz0, zz1 in (
        (11.13, 11.15, 0.36, 22.00, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.12),
        (11.47, 11.49, 11.50, 21.68, Z_ROOF_PB_LOW, Z_ROOF_PB_LOW + 0.12),
        (11.15, 24.40, 22.00, 22.02, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.12),
        (11.47, 24.72, 21.66, 21.68, Z_ROOF_PB_LOW, Z_ROOF_PB_LOW + 0.12),
        (24.38, 24.40, 22.00, 28.40, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.12),
        (24.72, 24.74, 21.68, 28.40, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.12),
    ):
        m_zr = Matrix.Translation((0.5 * (zx0 + zx1), 0.5 * (zy0 + zy1), 0.5 * (zz0 + zz1))) @ Matrix.Diagonal((zx1 - zx0, zy1 - zy0, zz1 - zz0, 1.0))
        bmesh.ops.create_cube(bm_zr, size=1.0, matrix=m_zr)
    finalize_bm(bm_zr, "Azotea_Este_Semimuro_Zocalo_Rojo", m_roof_rojo, col, smooth=False)

    # Equipamiento exacto Plataforma Frontal Alta (Z = 4.45 m)
    create_box(col, "Azotea_HVAC_Frontal_Zocalo", 13.70, 15.50, 4.40, 5.85, Z_ROOF_PB, Z_ROOF_PB + 0.18, m_roof_rojo)
    create_box(col, "Azotea_HVAC_Frontal_Caja", 15.40, 17.50, 4.20, 6.10, Z_ROOF_PB + 0.35, Z_ROOF_PB + 1.48, mats["gris_industrial"], bevel=0.02)
    bm_hpat = bmesh.new()
    for px_h in (15.52, 17.38):
        for py_h in (4.32, 5.98):
            add_cyl_bm(bm_hpat, Vector((px_h, py_h, Z_ROOF_PB)), Vector((px_h, py_h, Z_ROOF_PB + 0.35)), 0.035, segs=8)
    finalize_bm(bm_hpat, "Azotea_HVAC_Frontal_Patas", m_blk, col, smooth=True)
    create_box(col, "Azotea_HVAC_Frontal_Codo_Plata", 14.00, 15.40, 4.65, 5.60, Z_ROOF_PB + 0.18, Z_ROOF_PB + 1.18, mats["aluminio_ducto_hvac"], bevel=0.015)
    create_box(col, "Azotea_Frontal_Tapa_Registro", 12.30, 13.45, 10.45, 11.05, Z_ROOF_PB, Z_ROOF_PB + 0.04, mats["aluminio_plata"])
    bm_emt = bmesh.new()
    add_cyl_bm(bm_emt, Vector((11.48, 8.60, 4.58)), Vector((16.40, 8.60, 4.58)), 0.018, segs=8)
    add_cyl_bm(bm_emt, Vector((11.52, 8.60, 4.58)), Vector((11.52, 8.60, 4.82)), 0.018, segs=8)
    finalize_bm(bm_emt, "Azotea_Frontal_Conduit_EMT", mats["aluminio_plata"], col, smooth=True)
    create_box(col, "Azotea_Frontal_Caja_EMT", 11.47, 11.62, 8.48, 8.72, 4.82, 4.98, m_alero_gris)
    bm_tco = bmesh.new()
    for tx_c in (12.40, 13.60, 14.80, 15.90):
        bmesh.ops.create_cube(bm_tco, size=1.0, matrix=Matrix.Translation((tx_c, 8.60, Z_ROOF_PB + 0.065)) @ Matrix.Diagonal((0.12, 0.12, 0.13, 1.0)))
    finalize_bm(bm_tco, "Azotea_Frontal_Conduit_Tacos", m_roof_rojo, col, smooth=False)

    # Bahía Central Baja (Z = 3.90 m): Zócalo en L + 2 zócalos bajos
    create_box(col, "Azotea_Este_Zocalo_L_1", 16.60, 18.60, 12.10, 13.00, Z_ROOF_PB_LOW, Z_ROOF_PB_LOW + 0.22, m_roof_rojo)
    create_box(col, "Azotea_Este_Zocalo_L_2", 17.70, 18.60, 13.00, 14.40, Z_ROOF_PB_LOW, Z_ROOF_PB_LOW + 0.22, m_roof_rojo)
    create_box(col, "Azotea_Este_Zocalo_Centro_02", 21.20, 22.80, 17.60, 19.20, Z_ROOF_PB_LOW, Z_ROOF_PB_LOW + 0.20, m_roof_rojo)
    create_box(col, "Azotea_Este_Zocalo_Centro_03", 21.20, 22.10, 14.60, 15.50, Z_ROOF_PB_LOW, Z_ROOF_PB_LOW + 0.20, m_roof_rojo)

    # Bahía Oeste (Z = 4.20 m): HVAC #1 + codo + zócalos + split + cajas + tuberías negras
    create_box(col, "Azotea_HVAC_Oeste_Base_1", 8.15, 8.60, 4.25, 5.65, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.25, m_roof_rojo)
    create_box(col, "Azotea_HVAC_Oeste_Base_2", 9.25, 9.70, 4.25, 5.65, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.25, m_roof_rojo)
    create_box(col, "Azotea_HVAC_Oeste_Caja", 8.10, 9.75, 4.20, 5.70, Z_ROOF_PB_CANAL + 0.25, Z_ROOF_PB_CANAL + 1.18, mats["gris_industrial"], bevel=0.02)
    create_box(col, "Azotea_HVAC_Oeste_Codo", 9.75, 10.65, 4.50, 5.40, Z_ROOF_PB_CANAL + 0.18, Z_ROOF_PB_CANAL + 0.92, mats["aluminio_plata"], bevel=0.01)
    create_box(col, "Azotea_Este_Zocalo_Oeste_01", 8.20, 9.60, 13.80, 14.55, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.22, m_roof_rojo)
    create_box(col, "Azotea_Este_Zocalo_Oeste_02", 8.80, 10.20, 14.70, 15.35, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.22, m_roof_rojo)
    if tpl_outdoor_ac is not None:
        spawn_instance("Azotea_Canal_Split_Piso", tpl_outdoor_ac, col, pos=(7.35, 24.45, Z_ROOF_PB_CANAL + 0.65), rot_deg=(90.0, 0.0, 0.0), scale=0.90)
    create_box(col, "Azotea_Canal_Split_Base", 6.95, 7.75, 24.15, 24.75, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.28, m_blk)
    create_box(col, "Azotea_Canal_Split_Cajita", 6.55, 6.75, 24.00, 24.20, Z_ROOF_PB_CANAL + 0.06, Z_ROOF_PB_CANAL + 0.22, m_alero_gris)
    create_box(col, "Azotea_Canal_Caja_Gris", 9.10, 9.58, 25.35, 25.68, Z_ROOF_PB_CANAL + 0.14, Z_ROOF_PB_CANAL + 0.72, m_alero_gris, bevel=0.01)
    create_box(col, "Azotea_Canal_Caja_Beige", 8.70, 9.05, 25.15, 25.42, 4.30, 4.54, mats["blanco_columna"])
    bm_ctub = bmesh.new()
    for p_a, p_b in (
        (Vector((7.80, 25.50, 4.46)), Vector((9.10, 25.50, 4.46))),
        (Vector((9.30, 22.80, 4.42)), Vector((9.30, 25.35, 4.42))),
        (Vector((9.58, 25.50, 4.46)), Vector((11.15, 25.50, 4.42))),
        (Vector((11.15, 22.15, 4.36)), Vector((24.40, 22.15, 4.36))),
    ):
        add_cyl_bm(bm_ctub, p_a, p_b, 0.045, segs=8)
    finalize_bm(bm_ctub, "Azotea_Canal_Tuberias_Negras", mats["polietileno_negro"], col, smooth=True)
    bm_ctac = bmesh.new()
    for tx_k, ty_k in ((8.45, 25.50), (9.30, 24.00), (10.35, 25.50), (14.50, 22.15), (20.50, 22.15)):
        bmesh.ops.create_cube(bm_ctac, size=1.0, matrix=Matrix.Translation((tx_k, ty_k, Z_ROOF_PB_CANAL + 0.07)) @ Matrix.Diagonal((0.16, 0.16, 0.14, 1.0)))
    finalize_bm(bm_ctac, "Azotea_Canal_Tuberias_Tacos", m_roof_rojo, col, smooth=False)

    # Canal Norte-Este (Z = 4.20 m): Caja roja vertical + poste rojo vertical
    create_box(col, "Azotea_Canal_Caja_Roja", 14.20, 14.75, 24.70, 25.05, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.80, m_rail_rojo, bevel=0.01)
    create_cylinder(col, "Azotea_Canal_Poste_Rojo", 23.95, 25.80, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.85, 0.025, m_rail_rojo, segs=8)

    # PATIO TÉCNICO DE A/C HUNDIDO JUNTO A TORRE ANTIGUA (X in [0.20, 5.65], Y in [8.40, 25.60], piso Z = 3.75 m)
    create_box(
        col, "PatioAC_Murete_Este", 5.65, 5.85, 8.40, 25.60, Z_PATIO_AC, 5.08, m_blue,
        face_mats={
            "+X": mats["murete_gris_terracota"],
            "-Y": mats["murete_gris_terracota"],
            "+Y": mats["murete_gris_terracota"],
        },
    )
    create_box(col, "PatioAC_Murete_Este_Albardilla", 5.62, 5.88, 8.38, 25.62, 5.08, 5.18, m_alero_gris)
    create_box(
        col, "PatioAC_Murete_Norte", 0.20, 5.65, 25.40, 25.60, Z_PATIO_AC, 5.08, m_blue,
        face_mats={"+Y": mats["murete_gris_terracota"]},
    )
    create_box(col, "PatioAC_Murete_Norte_Albardilla", 0.20, 5.62, 25.38, 25.62, 5.08, 5.18, m_alero_gris)
    create_box(
        col, "PatioAC_Murete_Sur", 0.20, 5.65, 8.40, 8.60, Z_PATIO_AC, 5.08, m_blue,
        face_mats={"-Y": mats["murete_gris_terracota"]},
    )
    create_box(col, "PatioAC_Murete_Sur_Albardilla", 0.20, 5.62, 8.38, 8.62, 5.08, 5.18, m_alero_gris)
    if tpl_outdoor_ac is not None:
        spawn_instance("PatioAC_Split_Murete_01", tpl_outdoor_ac, col, pos=(0.18, 10.80, 4.55), rot_deg=(90.0, 0.0, 90.0), scale=0.82)
        for idx_p_ac, py_ac in enumerate((21.60, 23.05, 24.35), start=1):
            spawn_instance(f"PatioAC_Split_{idx_p_ac:02d}", tpl_outdoor_ac, col, pos=(0.18, py_ac, 4.48), rot_deg=(90.0, 0.0, 90.0), scale=0.82)
        spawn_instance("PatioAC_Split_04", tpl_outdoor_ac, col, pos=(0.18, 26.55, 4.82), rot_deg=(90.0, 0.0, 90.0), scale=0.82)
        spawn_instance("PatioAC_Condensadora_Piso", tpl_outdoor_ac, col, pos=(1.05, 19.65, Z_PATIO_AC), rot_deg=(0.0, 0.0, 0.0), scale=1.25)
    bm_pdr = bmesh.new()
    add_cyl_bm(bm_pdr, Vector((0.30, 23.45, 4.75)), Vector((5.65, 23.45, 4.75)), 0.042, segs=8)
    add_cyl_bm(bm_pdr, Vector((2.90, 23.45, Z_PATIO_AC)), Vector((2.90, 23.45, 4.75)), 0.032, segs=8)
    finalize_bm(bm_pdr, "PatioAC_Tuberia_Drenaje_Negra", mats["polietileno_negro"], col, smooth=True)
    # Antena parabólica gris DirecTV sobre murete NE del patio técnico
    create_cylinder(col, "PatioAC_DirecTV_Mastil", 5.55, 25.35, 5.18, 5.58, 0.025, mats["aluminio_plata"], segs=8)
    create_cylinder(col, "PatioAC_DirecTV_Plato", 5.50, 25.35, 5.50, 5.90, 0.34, mats["gris_industrial"], segs=16)

    # TANQUE CILÍNDRICO NEGRO DE AGUA NE + CAJA NEGRA + PARABÓLICA (Plataforma NE, Z = 4.20 m, f_01894/f_01912)
    create_cylinder(col, "Azotea_Tanque_Agua_Negro_NE", 27.15, 26.85, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 1.25, 0.68, mats["polietileno_negro"], segs=24)
    create_cylinder(col, "Azotea_Tanque_Agua_Negro_NE_Tapa", 27.15, 26.85, Z_ROOF_PB_CANAL + 1.22, Z_ROOF_PB_CANAL + 1.32, 0.76, mats["polietileno_negro"], segs=24)
    create_box(col, "Azotea_NE_Caja_Negra_Cables", 25.25, 25.85, 26.80, 27.30, Z_ROOF_PB_CANAL, Z_ROOF_PB_CANAL + 0.78, m_blk)
    create_cylinder(col, "Azotea_NE_DirecTV_Mastil", 25.10, 27.85, Z_ROOF_PB_CANAL, 5.45, 0.024, mats["aluminio_plata"], segs=8)
    create_cylinder(col, "Azotea_NE_DirecTV_Plato", 25.10, 27.85, 5.10, 5.75, 0.32, mats["gris_industrial"], segs=16)

    # 5. Equipamiento técnico adicional en azoteas bajas
    if tpl_outdoor_ac is not None:
        ac_spots = [
            (14.0, 29.5, Z_ROOF_PB_LOW, 180.0, 1.20),
            (16.2, 29.5, Z_ROOF_PB_LOW, 180.0, 1.20),
        ]
        for idx_ac, (ax, ay, az, arot, asc) in enumerate(ac_spots, start=1):
            spawn_instance(f"Azotea_Condensadora_AC_{idx_ac:02d}", tpl_outdoor_ac, col, pos=(ax, ay, az), rot_deg=(0.0, 0.0, arot), scale=asc)
    for idx_v, (vx, vy, vw, vd, vh) in enumerate((
        (11.5, 34.0, 1.8, 1.6, 0.65),
        (-28.0, 24.5, 2.4, 1.5, 0.70),
        (-42.5, 22.0, 2.0, 1.4, 0.62),
    ), start=1):
        create_box(col, f"Azotea_Equipo_HVAC_{idx_v:02d}", vx, vx + vw, vy, vy + vd, Z_ROOF_PB_LOW, Z_ROOF_PB_LOW + vh, mats["gris_industrial"], face_mats={"+Z": mats["techo_corrugado_gris"]}, bevel=0.015)


# =============================================================================
# SECTOR 6: VIALIDAD LANDSIDE, CASETA GUARDIA, PAISAJISMO Y PLATAFORMA AIRSIDE
# =============================================================================
def build_painted_arrow(
    col: bpy.types.Collection,
    name: str,
    x: float,
    y: float,
    z: float,
    mat: bpy.types.Material,
    kind: str = "y_large",
    scale: float = 1.0,
) -> None:
    """Flechas blancas viales en asfalto (+6 mm sobre Z_ROAD, fieles a 11.46.05 PM y Propuesta/1.png)."""
    bm = bmesh.new()

    def add_poly(pts_2d):
        bm.faces.new([bm.verts.new((x + px * scale, y + py * scale, z)) for px, py in pts_2d])

    def add_curved_branch(p0, p1, p2, w0: float, w1: float, head_len: float, head_half_w: float, steps: int = 22):
        l_verts, r_verts = [], []
        end_p = p2
        end_t = (1.0, 0.0)
        for i in range(steps + 1):
            t = i / steps
            mt = 1.0 - t
            px = mt * mt * p0[0] + 2.0 * mt * t * p1[0] + t * t * p2[0]
            py = mt * mt * p0[1] + 2.0 * mt * t * p1[1] + t * t * p2[1]
            tx = 2.0 * mt * (p1[0] - p0[0]) + 2.0 * t * (p2[0] - p1[0])
            ty = 2.0 * mt * (p1[1] - p0[1]) + 2.0 * t * (p2[1] - p1[1])
            ln = max(1e-6, math.hypot(tx, ty))
            ux, uy = tx / ln, ty / ln
            nx, ny = -uy, ux
            hw = 0.5 * (w0 + (w1 - w0) * t)
            l_verts.append(bm.verts.new((x + (px + nx * hw) * scale, y + (py + ny * hw) * scale, z)))
            r_verts.append(bm.verts.new((x + (px - nx * hw) * scale, y + (py - ny * hw) * scale, z)))
            if i == steps:
                end_p = (px, py)
                end_t = (ux, uy)
        for i in range(steps):
            bm.faces.new((r_verts[i], r_verts[i + 1], l_verts[i + 1], l_verts[i]))
        ux, uy = end_t
        nx, ny = -uy, ux
        tip = (end_p[0] + ux * head_len, end_p[1] + uy * head_len)
        b_l = (end_p[0] + nx * head_half_w, end_p[1] + ny * head_half_w)
        b_r = (end_p[0] - nx * head_half_w, end_p[1] - ny * head_half_w)
        add_poly([b_r, tip, b_l])

    if kind == "y_large":
        # Gran flecha en Y en primer plano con ramas curvas Bézier G1 suaves (fiel a 11.46.05 PM y Propuesta/1.png)
        add_poly([(-0.21, -2.65), (0.21, -2.65), (0.21, -0.95), (-0.21, -0.95)])
        add_curved_branch((-0.105, -0.95), (-0.105, 0.05), (-1.52, 0.95), 0.21, 0.32, 0.88, 0.54, steps=22)
        add_curved_branch((0.105, -0.95), (0.105, 0.05), (1.56, 0.92), 0.21, 0.32, 0.88, 0.54, steps=22)
    elif kind == "y_rear":
        # Segunda flecha bifurcada detrás del bolardo amarillo/negro con curvas suaves
        add_poly([(-0.19, -1.65), (0.19, -1.65), (0.19, -0.55), (-0.19, -0.55)])
        add_curved_branch((-0.095, -0.55), (-0.095, 0.18), (-1.22, 0.96), 0.19, 0.28, 0.72, 0.46, steps=20)
        add_curved_branch((0.095, -0.55), (0.095, 0.18), (1.22, 0.96), 0.19, 0.28, 0.72, 0.46, steps=20)
    elif kind == "left_slim":
        # Flecha delgada apuntando a la izquierda junto al brocal de la isla central
        add_poly([(1.10, -0.14), (1.10, 0.14), (-0.55, 0.14), (-0.55, -0.14)])
        add_poly([(-0.55, -0.38), (-0.55, 0.38), (-1.35, 0.00)])
    else:
        add_poly([(-0.22, -2.00), (0.22, -2.00), (0.22, 0.60), (-0.22, 0.60)])
        add_poly([(-0.68, 0.60), (0.68, 0.60), (0.00, 1.85)])
    finalize_bm(bm, name, mat, col, tile_size=1.0, enforce_up_z=True)


def build_bollard_yellow_black(
    col: bpy.types.Collection,
    name: str,
    x: float,
    y: float,
    z0: float,
    mats: dict[str, bpy.types.Material],
    with_stripes: bool = True,
    hw: float = 0.13,
    height: float = 1.24,
) -> None:
    """Bolardo cuadrado amarillo (con 2 franjas negras o liso, fiel a Propuesta/1.png)."""
    create_box(col, f"{name}_Base", x - hw * 2.1, x + hw * 2.1, y - hw * 2.1, y + hw * 2.1, z0, z0 + 0.085, mats["amarillo_brocal"], bevel=0.012)
    if with_stripes:
        z_s1 = z0 + height * 0.60
        z_s2 = z0 + height * 0.78
        create_box(col, f"{name}_Inf", x - hw, x + hw, y - hw, y + hw, z0 + 0.085, z_s1, mats["amarillo_brocal"], bevel=0.008)
        create_box(col, f"{name}_Franja1", x - hw - 0.003, x + hw + 0.003, y - hw - 0.003, y + hw + 0.003, z_s1, z_s1 + 0.11, mats["aluminio_negro"])
        create_box(col, f"{name}_Mid", x - hw, x + hw, y - hw, y + hw, z_s1 + 0.11, z_s2, mats["amarillo_brocal"])
        create_box(col, f"{name}_Franja2", x - hw - 0.003, x + hw + 0.003, y - hw - 0.003, y + hw + 0.003, z_s2, z_s2 + 0.11, mats["aluminio_negro"])
        create_box(col, f"{name}_Tope", x - hw, x + hw, y - hw, y + hw, z_s2 + 0.11, z0 + height, mats["amarillo_brocal"], bevel=0.01)
    else:
        create_box(col, f"{name}_Cuerpo", x - hw, x + hw, y - hw, y + hw, z0 + 0.085, z0 + height, mats["amarillo_brocal"], bevel=0.012)


def build_curved_curb_island(
    col: bpy.types.Collection,
    name: str,
    outer_pts: Sequence[tuple[float, float]],
    inner_pts: Sequence[tuple[float, float]],
    z_base: float,
    z_top: float,
    mat_fill: bpy.types.Material,
    mat_curb: bpy.types.Material,
    tile_size: float = 2.5,
) -> None:
    """Crea una isla poligonal/curva con brocal amarillo perimetral sobresaliendo 2 cm sobre el relleno."""
    create_extruded_poly(col, f"{name}_Brocal", outer_pts, z_base, z_top + 0.018, mat_curb, mat_curb, tile_size=1.2)
    create_extruded_poly(col, f"{name}_Relleno", inner_pts, z_base + 0.02, z_top + 0.024, mat_fill, mat_fill, tile_size=tile_size)


def build_telecom_mast(
    col: bpy.types.Collection,
    name: str,
    x: float,
    y: float,
    z0: float,
    h: float,
    mats: dict[str, bpy.types.Material],
    is_lattice: bool = True,
) -> None:
    """Torreta/mástil de telecomunicaciones sobre azotea izquierda/central (Propuesta/1.png y 11.46.05 PM)."""
    bm = bmesh.new()
    if is_lattice:
        # Mástil tubular blanco/plata bien legible con 4 brazos dipolo cortos (Propuesta/1.png sobre PA_Central)
        add_cyl_bm(bm, Vector((x, y, z0)), Vector((x, y, z0 + h)), 0.048, 0.022, segs=10)
        for dz, side in ((h * 0.36, -1.0), (h * 0.56, 1.0), (h * 0.74, -1.0), (h * 0.90, 1.0)):
            add_cyl_bm(bm, Vector((x, y, z0 + dz)), Vector((x + side * 0.34, y, z0 + dz + 0.05)), 0.018, 0.012, segs=6)
            add_cyl_bm(bm, Vector((x + side * 0.34, y, z0 + dz - 0.14)), Vector((x + side * 0.34, y, z0 + dz + 0.22)), 0.014, segs=6)
        add_cyl_bm(bm, Vector((x, y, z0 + h)), Vector((x, y, z0 + h + 0.85)), 0.020, 0.008, segs=8)
    else:
        add_cyl_bm(bm, Vector((x, y, z0)), Vector((x, y, z0 + h)), 0.036, 0.012, segs=8)
    finalize_bm(bm, name, mats["blanco_antena"], col, smooth=True)


def build_floodlight_mast(
    col: bpy.types.Collection, name: str, x: float, y: float, z0: float, h: float, mats: dict[str, bpy.types.Material]
) -> None:
    """Poste alto de iluminación aeroportuaria con parrilla de 6 reflectores oscuros contrastados."""
    bm_p = bmesh.new()
    add_cyl_bm(bm_p, Vector((x, y, z0)), Vector((x, y, z0 + h)), 0.16, 0.085, segs=12)
    add_cyl_bm(bm_p, Vector((x - 1.25, y, z0 + h)), Vector((x + 1.25, y, z0 + h)), 0.045, segs=8)
    add_cyl_bm(bm_p, Vector((x - 1.10, y, z0 + h - 0.45)), Vector((x + 1.10, y, z0 + h - 0.45)), 0.038, segs=8)
    finalize_bm(bm_p, f"{name}_Poste", mats["aluminio_plata"], col, smooth=True)

    bm_h = bmesh.new()
    for dx in (-0.90, 0.0, 0.90):
        for dz in (0.06, -0.40):
            m = Matrix.Translation((x + dx, y - 0.16, z0 + h + dz)) @ Matrix.Diagonal((0.40, 0.22, 0.26, 1.0))
            bmesh.ops.create_cube(bm_h, size=1.0, matrix=m)
    finalize_bm(bm_h, f"{name}_Luminarias", mats["aluminio_negro"], col, smooth=False)


def build_bismarckia_fan_palm(
    col: bpy.types.Collection,
    name: str,
    cx: float,
    cy: float,
    z0: float,
    mats: dict[str, bpy.types.Material],
    trunk_h: float = 3.2,
    crown_r: float = 2.6,
    mat_leaf_key: str = "palma_bismarckia_hoja",
    seed: int = 1,
) -> None:
    """
    Palma abanico robusta (Bismarckia nobilis / palma compacta frondosa) fiel a Propuesta/1.png y 11.46.05 PM:
      - Tronco grueso anillado y copa esférica muy frondosa de 28 grandes hojas abanico radiales
    """
    bm_t = bmesh.new()
    bm_l = bmesh.new()
    # Tronco grueso ligeramente cónico
    n_t = max(4, int(trunk_h * 2.2))
    r_base = max(0.18, min(0.34, 0.14 + trunk_h * 0.045))
    for k in range(n_t):
        za = z0 + trunk_h * (k / n_t)
        zb = z0 + trunk_h * ((k + 1) / n_t)
        ra = r_base * (1.0 - 0.18 * (k / n_t))
        rb = r_base * (1.0 - 0.18 * ((k + 1) / n_t))
        add_cyl_bm(bm_t, Vector((cx, cy, za)), Vector((cx, cy, zb)), ra, rb, segs=12)

    cz = z0 + trunk_h + crown_r * 0.14
    # Distribución continua en espiral áurea de 42 frondas abanico (incluyendo faldón bajo inclinado -36°..-18°)
    import random
    rng_p = random.Random(seed * 97 + 13)
    n_fronds = 42
    golden_ang = 137.508
    for i in range(n_fronds):
        frac = i / max(1, n_fronds - 1)
        elev_deg = -36.0 + 112.0 * (frac ** 0.90) + rng_p.uniform(-4.5, 4.5)
        az_deg = i * golden_ang + seed * 29.0 + rng_p.uniform(-7.0, 7.0)
        fscale = (1.06 - 0.22 * abs(frac - 0.45)) * rng_p.uniform(0.92, 1.08)
        el = math.radians(elev_deg)
        az = math.radians(az_deg)
        d_v = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el))).normalized()
        side = Vector((-math.sin(az), math.cos(az), 0.0)).normalized()
        up_v = side.cross(d_v).normalized()
        pet_len = crown_r * 0.44 * fscale
        fan_len = crown_r * 0.64 * fscale
        p_base = Vector((cx, cy, cz + rng_p.uniform(-0.10, 0.12)))
        p_hub = p_base + d_v * pet_len
        add_cyl_bm(bm_t, p_base, p_hub, 0.032, 0.020, segs=5)
        n_rays = 7
        for r_i in range(n_rays):
            f_ang = math.radians(-66.0 + 132.0 * (r_i / (n_rays - 1)))
            ray_dir = (d_v * math.cos(f_ang) + side * math.sin(f_ang) - up_v * (0.12 * abs(math.sin(f_ang)))).normalized()
            r_len = fan_len * (0.80 + 0.22 * math.cos(f_ang))
            w_seg = fan_len * 0.068
            p_mid = p_hub + ray_dir * (r_len * 0.54) + up_v * (0.05 * (1 if r_i % 2 == 0 else -1))
            p_tip = p_hub + ray_dir * r_len - Vector((0.0, 0.0, r_len * 0.16))
            ortho = ray_dir.cross(up_v).normalized()
            v0 = bm_l.verts.new(p_hub - ortho * (w_seg * 0.35))
            v1 = bm_l.verts.new(p_hub + ortho * (w_seg * 0.35))
            v2 = bm_l.verts.new(p_mid + ortho * w_seg)
            v3 = bm_l.verts.new(p_mid - ortho * w_seg)
            vt = bm_l.verts.new(p_tip)
            bm_l.faces.new((v0, v1, v2, v3))
            bm_l.faces.new((v3, v2, vt))

    finalize_bm(bm_t, f"{name}_Tronco", mats["palma_bismarckia_tronco"], col, smooth=True, tile_size=0.6)
    finalize_bm(bm_l, f"{name}_Copa", mats[mat_leaf_key], col, smooth=False, tile_size=0.6)


def build_cordyline_burgundy_clump(
    col: bpy.types.Collection,
    name: str,
    cx: float,
    cy: float,
    z0: float,
    mats: dict[str, bpy.types.Material],
    scale: float = 1.0,
    seed: int = 1,
) -> None:
    """Mata ornamental tropical Cordyline/Dracaena vinotinto-carmesí de hojas lanceoladas radiantes (Propuesta/1.png)."""
    import random
    rng_c = random.Random(seed * 41 + 7)
    bm = bmesh.new()
    for sub in range(3):
        ox = cx + rng_c.uniform(-0.26, 0.26) * scale
        oy = cy + rng_c.uniform(-0.22, 0.22) * scale
        n_l = 18
        for i in range(n_l):
            frac = i / max(1, n_l - 1)
            ang = math.radians(i * 137.5 + sub * 53.0 + rng_c.uniform(-10.0, 10.0))
            el = math.radians(18.0 + 58.0 * frac + rng_c.uniform(-6.0, 6.0))
            llen = (0.58 + 0.34 * (1.0 - abs(frac - 0.45))) * scale
            lw = 0.068 * scale
            d_xy = Vector((math.cos(ang), math.sin(ang), 0.0))
            s_xy = Vector((-math.sin(ang), math.cos(ang), 0.0))
            p0 = Vector((ox, oy, z0 + 0.05 * scale))
            p_mid = p0 + d_xy * (llen * 0.56 * math.cos(el)) + Vector((0.0, 0.0, llen * 0.62 * math.sin(el)))
            p_tip = p0 + d_xy * (llen * math.cos(el * 0.72)) + Vector((0.0, 0.0, llen * 0.42 * math.sin(el)))
            v0 = bm.verts.new(p0 - s_xy * (lw * 0.35))
            v1 = bm.verts.new(p0 + s_xy * (lw * 0.35))
            v2 = bm.verts.new(p_mid + s_xy * lw)
            v3 = bm.verts.new(p_mid - s_xy * lw)
            vt = bm.verts.new(p_tip)
            bm.faces.new((v0, v1, v2, v3))
            bm.faces.new((v3, v2, vt))
    finalize_bm(bm, name, mats["cordyline_vinotinto"], col, smooth=False, tile_size=0.4)


def build_airport_tandem_bench(
    col: bpy.types.Collection,
    name: str,
    cx: float,
    cy: float,
    z0: float,
    rot_deg: float,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Banca tándem azul brillante de 2 plazas (asientos y respaldos azules sobre bastidor oscuro, fiel a Propuesta/1.png)."""
    bm_bl = bmesh.new()
    bm_mt = bmesh.new()
    rot_m = Matrix.Translation((cx, cy, z0)) @ Euler((0.0, 0.0, math.radians(rot_deg)), "XYZ").to_matrix().to_4x4()

    def add_box_m(bm_target, x0, x1, y0, y1, za, zb, tilt_x_deg=0.0):
        loc_m = (
            Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (za + zb)))
            @ Euler((math.radians(tilt_x_deg), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal((x1 - x0, y1 - y0, zb - za, 1.0))
        )
        bmesh.ops.create_cube(bm_target, size=1.0, matrix=rot_m @ loc_m)

    # Bastidor y patas metálicas negras
    add_box_m(bm_mt, -0.62, 0.62, -0.05, 0.05, 0.34, 0.40)
    for lx in (-0.54, 0.54):
        add_box_m(bm_mt, lx - 0.03, lx + 0.03, -0.26, 0.26, 0.00, 0.05)
        add_box_m(bm_mt, lx - 0.03, lx + 0.03, -0.04, 0.04, 0.05, 0.38)
    # 2 Conchas de asiento + respaldo inclinado en azul aeropuerto brillante
    for sx in (-0.34, 0.34):
        add_box_m(bm_bl, sx - 0.27, sx + 0.27, -0.26, 0.22, 0.40, 0.47, tilt_x_deg=-4.0)
        add_box_m(bm_bl, sx - 0.27, sx + 0.27, 0.18, 0.25, 0.46, 0.94, tilt_x_deg=-14.0)
    finalize_bm(bm_bl, f"{name}_Asientos", mats["azul_banca"], col, smooth=False, tile_size=0.5)
    finalize_bm(bm_mt, f"{name}_Marco", mats["aluminio_negro"], col, smooth=False, tile_size=0.5)


def sample_bezier_quad(p0, p1, p2, steps: int = 24) -> list[tuple[float, float]]:
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt * mt * p0[0] + 2.0 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2.0 * mt * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def build_curved_lane_stripe(
    col: bpy.types.Collection, name: str, pts_xy: Sequence[tuple[float, float]], width: float, z: float, mat: bpy.types.Material
) -> None:
    """Traza una línea blanca continua curva pintada sobre el asfalto."""
    bm = bmesh.new()
    hw = width * 0.5
    left_v, right_v = [], []
    n = len(pts_xy)
    for i, (px, py) in enumerate(pts_xy):
        if i == 0:
            dx, dy = pts_xy[1][0] - px, pts_xy[1][1] - py
        elif i == n - 1:
            dx, dy = px - pts_xy[i - 1][0], py - pts_xy[i - 1][1]
        else:
            dx, dy = pts_xy[i + 1][0] - pts_xy[i - 1][0], pts_xy[i + 1][1] - pts_xy[i - 1][1]
        ln = max(1e-5, math.hypot(dx, dy))
        nx, ny = -dy / ln, dx / ln
        left_v.append(bm.verts.new((px + nx * hw, py + ny * hw, z)))
        right_v.append(bm.verts.new((px - nx * hw, py - ny * hw, z)))
    for i in range(n - 1):
        bm.faces.new((left_v[i], right_v[i], right_v[i + 1], left_v[i + 1]))
    finalize_bm(bm, name, mat, col, tile_size=1.0, enforce_up_z=True)


def add_stripe_quad_obj(
    col: bpy.types.Collection,
    name: str,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    width: float,
    z: float,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Crea una línea vial/estacionamiento pintada sobre asfalto entre (x0,y0) y (x1,y1)."""
    dx, dy = x1 - x0, y1 - y0
    ln = max(1e-5, math.hypot(dx, dy))
    nx, ny = -dy / ln * (width * 0.5), dx / ln * (width * 0.5)
    bm = bmesh.new()
    v0 = bm.verts.new((x0 + nx, y0 + ny, z))
    v1 = bm.verts.new((x0 - nx, y0 - ny, z))
    v2 = bm.verts.new((x1 - nx, y1 - ny, z))
    v3 = bm.verts.new((x1 + nx, y1 + ny, z))
    bm.faces.new((v0, v1, v2, v3))
    return finalize_bm(bm, name, mat, col, smooth=False, tile_size=1.0, enforce_up_z=True)


def add_wheel_stop_bm(
    bm: bmesh.types.BMesh, cx: float, cy: float, rot_deg: float, z0: float, length: float = 1.72
) -> None:
    """Agrega un tope de rueda de concreto trapezoidal (wheel stop) al BMesh."""
    m = (
        Matrix.Translation((cx, cy, z0 + 0.055))
        @ Euler((0.0, 0.0, math.radians(rot_deg)), "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((length, 0.16, 0.11, 1.0))
    )
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)


def build_curb_polyline_strip(
    col: bpy.types.Collection,
    name: str,
    pts_xy: Sequence[tuple[float, float]],
    width: float,
    z0: float,
    z1: float,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Extruye un brocal 3D continuo de ancho `width` a lo largo de una polilínea abierta."""
    bm = bmesh.new()
    hw = width * 0.5
    n = len(pts_xy)
    lb, rb, lt, rt = [], [], [], []
    for i, (px, py) in enumerate(pts_xy):
        if i == 0:
            dx, dy = pts_xy[1][0] - px, pts_xy[1][1] - py
        elif i == n - 1:
            dx, dy = px - pts_xy[i - 1][0], py - pts_xy[i - 1][1]
        else:
            dx, dy = pts_xy[i + 1][0] - pts_xy[i - 1][0], pts_xy[i + 1][1] - pts_xy[i - 1][1]
        ln = max(1e-5, math.hypot(dx, dy))
        nx, ny = -dy / ln * hw, dx / ln * hw
        lb.append(bm.verts.new((px + nx, py + ny, z0)))
        rb.append(bm.verts.new((px - nx, py - ny, z0)))
        lt.append(bm.verts.new((px + nx, py + ny, z1)))
        rt.append(bm.verts.new((px - nx, py - ny, z1)))
    for i in range(n - 1):
        bm.faces.new((lt[i], rt[i], rt[i + 1], lt[i + 1]))
        bm.faces.new((lb[i + 1], rb[i + 1], rb[i], lb[i]))
        bm.faces.new((lb[i], lb[i + 1], lt[i + 1], lt[i]))
        bm.faces.new((rb[i + 1], rb[i], rt[i], rt[i + 1]))
    bm.faces.new((lb[0], lt[0], rt[0], rb[0]))
    bm.faces.new((rb[-1], rt[-1], lt[-1], lb[-1]))
    return finalize_bm(bm, name, mat, col, smooth=False, tile_size=1.2)


def sample_rounded_rect(x0: float, x1: float, y0: float, y1: float, r_tl: float = 0.0, r_tr: float = 0.0, r_br: float = 0.0, r_bl: float = 0.0, segs: int = 8) -> list[tuple[float, float]]:
    """Polígono CCW de rectángulo con radios de esquina independientes."""
    pts: list[tuple[float, float]] = []
    corners = [
        (x0 + r_bl, y0 + r_bl, r_bl, 180.0, 270.0),
        (x1 - r_br, y0 + r_br, r_br, 270.0, 360.0),
        (x1 - r_tr, y1 - r_tr, r_tr, 0.0, 90.0),
        (x0 + r_tl, y1 - r_tl, r_tl, 90.0, 180.0),
    ]
    for cx, cy, r, a0, a1 in corners:
        if r <= 0.05:
            pts.append((cx, cy))
        else:
            for k in range(segs + 1):
                a = math.radians(a0 + (a1 - a0) * (k / segs))
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def build_metallic_perimeter_fence(
    col: bpy.types.Collection,
    name: str,
    pts_xy: Sequence[tuple[float, float]],
    z0: float,
    height: float,
    mats: dict[str, bpy.types.Material],
    post_step: float = 3.2,
) -> None:
    """Construye cerca perimetral metálica gris galvanizada (postes, 3 rieles y malla ciclón)."""
    bm_frame = bmesh.new()
    bm_mesh = bmesh.new()
    z_top = z0 + height
    for i in range(len(pts_xy) - 1):
        x0, y0 = pts_xy[i]
        x1, y1 = pts_xy[i + 1]
        p0 = Vector((x0, y0, z0))
        p1 = Vector((x1, y1, z0))
        seg_len = (p1 - p0).length
        if seg_len < 0.05:
            continue
        n_posts = max(1, int(math.ceil(seg_len / post_step)))
        for k in range(n_posts + (1 if i == len(pts_xy) - 2 else 0)):
            f = min(1.0, k / n_posts)
            pp = p0.lerp(p1, f)
            add_cyl_bm(bm_frame, pp, pp + Vector((0.0, 0.0, height)), 0.032, segs=8)
        for rz in (0.14, height * 0.50, height - 0.04):
            add_cyl_bm(bm_frame, p0 + Vector((0.0, 0.0, rz)), p1 + Vector((0.0, 0.0, rz)), 0.020, segs=6)
        v0 = bm_mesh.verts.new((x0, y0, z0 + 0.06))
        v1 = bm_mesh.verts.new((x1, y1, z0 + 0.06))
        v2 = bm_mesh.verts.new((x1, y1, z_top - 0.04))
        v3 = bm_mesh.verts.new((x0, y0, z_top - 0.04))
        bm_mesh.faces.new((v0, v1, v2, v3))
    finalize_bm(bm_frame, f"{name}_Postes_Rieles", mats["acero_barandal"], col, smooth=True)
    finalize_bm(bm_mesh, f"{name}_Malla_Ciclon", mats["cerca_malla_gris"], col, smooth=False, tile_size=1.0)


def build_mechanical_barrier_arm(
    col: bpy.types.Collection,
    prefix: str,
    p0_xy: tuple[float, float],
    p1_xy: tuple[float, float],
    z_road: float,
    z_acera: float,
    mats: dict[str, bpy.types.Material],
    n_seg: int = 16,
) -> None:
    """Construye una barrera vehicular completa (gabinete blanco en p0, brazo rojo/blanco orientado a p1 y poste en p1)."""
    x0, y0 = p0_xy
    x1, y1 = p1_xy
    dx, dy = x1 - x0, y1 - y0
    arm_len = math.hypot(dx, dy)
    ang = math.atan2(dy, dx)
    m_blk = mats["aluminio_negro"]
    m_red = mats["rojo_baer"]
    m_wht = mats["blanco_columna"]

    # Gabinete blanco + pantalla orientada perpendicular al brazo
    bm_cab = bmesh.new()
    rot_cab = Matrix.Translation((x0, y0, 0.5 * (z_acera + 0.02 + 1.32))) @ Euler((0.0, 0.0, ang), "XYZ").to_matrix().to_4x4()
    bmesh.ops.create_cube(bm_cab, size=1.0, matrix=rot_cab @ Matrix.Diagonal((0.56, 0.52, 1.30, 1.0)))
    finalize_bm(bm_cab, f"{prefix}_Mecanismo_Blanco", m_wht, col, smooth=False, tile_size=0.8)

    bm_scr = bmesh.new()
    rot_scr = Matrix.Translation((x0, y0, 1.05)) @ Euler((0.0, 0.0, ang), "XYZ").to_matrix().to_4x4()
    bmesh.ops.create_cube(bm_scr, size=1.0, matrix=rot_scr @ Matrix.Translation((0.0, -0.27, 0.0)) @ Matrix.Diagonal((0.30, 0.04, 0.26, 1.0)))
    finalize_bm(bm_scr, f"{prefix}_Mecanismo_Pantalla", m_blk, col, smooth=False)

    # Brazo articulado rojo/blanco desde gabinete hasta poste receptor
    bm_red = bmesh.new()
    bm_wht = bmesh.new()
    seg_w = arm_len / n_seg
    rot_arm = Matrix.Translation((x0, y0, 0.99)) @ Euler((0.0, 0.0, ang), "XYZ").to_matrix().to_4x4()
    for k in range(n_seg):
        cx_s = (k + 0.5) * seg_w
        bm_t = bm_red if k % 2 == 0 else bm_wht
        bmesh.ops.create_cube(bm_t, size=1.0, matrix=rot_arm @ Matrix.Translation((cx_s, 0.0, 0.0)) @ Matrix.Diagonal((seg_w, 0.09, 0.10, 1.0)))
    finalize_bm(bm_red, f"{prefix}_Brazo_Rojo", m_red, col, smooth=False)
    finalize_bm(bm_wht, f"{prefix}_Brazo_Blanco", m_wht, col, smooth=False)

    # Poste receptor naranja/negro en p1
    create_box(col, f"{prefix}_Poste_Base", x1 - 0.16, x1 + 0.16, y1 - 0.16, y1 + 0.16, z_road, z_road + 0.14, mats["acera"], bevel=0.01)
    create_box(col, f"{prefix}_Poste_Inf_Naranja", x1 - 0.09, x1 + 0.09, y1 - 0.09, y1 + 0.09, z_road + 0.14, 0.34, mats["naranja_vial"])
    create_box(col, f"{prefix}_Poste_Mid_Negro", x1 - 0.09, x1 + 0.09, y1 - 0.09, y1 + 0.09, 0.34, 0.78, m_blk)
    create_box(col, f"{prefix}_Poste_Sup_Naranja", x1 - 0.09, x1 + 0.09, y1 - 0.09, y1 + 0.09, 0.78, 1.12, mats["naranja_vial"], bevel=0.008)


def _add_rect_bar_bm(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    w: float,
    h: float,
) -> None:
    diff = p1 - p0
    length = diff.length
    if length < 1e-5:
        return
    mid = 0.5 * (p0 + p1)
    dir_v = diff.normalized()
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(dir_v.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    side_v = dir_v.cross(up_ref).normalized()
    up_v = side_v.cross(dir_v).normalized()
    rot_m = Matrix((
        (side_v.x, dir_v.x, up_v.x, 0.0),
        (side_v.y, dir_v.y, up_v.y, 0.0),
        (side_v.z, dir_v.z, up_v.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    mat = Matrix.Translation(mid) @ rot_m @ Matrix.Diagonal((w, length, h, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=mat)


def build_open_parking_carport(
    col: bpy.types.Collection,
    prefix: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z_ground: float,
    z_eave: float,
    z_ridge: float,
    n_bays: int,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Construye un techo metálico abierto de estacionamiento (2 aguas, cerchas, correas y postes de acero)."""
    x_mid = 0.5 * (x0 + x1)
    half_w = 0.5 * (x1 - x0)
    inset = 0.55
    x_w = x0 + inset
    x_e = x1 - inset
    slope = (z_ridge - z_eave) / max(0.5, x_mid - x_w)
    z_eave_tip = z_eave - slope * inset

    bm_ped = bmesh.new()
    bm_stl = bmesh.new()
    for iy in range(n_bays + 1):
        py = (y0 + 0.45) + iy * (((y1 - 0.45) - (y0 + 0.45)) / max(1, n_bays))
        for px in (x_w, x_e):
            bmesh.ops.create_cube(
                bm_ped, size=1.0,
                matrix=Matrix.Translation((px, py, z_ground + 0.07)) @ Matrix.Diagonal((0.26, 0.26, 0.14, 1.0)),
            )
            _add_rect_bar_bm(bm_stl, Vector((px, py, z_ground + 0.14)), Vector((px, py, z_eave)), 0.11, 0.11)
        # Cercha triangular A-frame (tirante horizontal, pares inclinados hasta alero, pendolón y diagonales)
        _add_rect_bar_bm(bm_stl, Vector((x_w, py, z_eave)), Vector((x_e, py, z_eave)), 0.08, 0.09)
        _add_rect_bar_bm(bm_stl, Vector((x0, py, z_eave_tip)), Vector((x_mid, py, z_ridge)), 0.08, 0.10)
        _add_rect_bar_bm(bm_stl, Vector((x1, py, z_eave_tip)), Vector((x_mid, py, z_ridge)), 0.08, 0.10)
        _add_rect_bar_bm(bm_stl, Vector((x_mid, py, z_eave)), Vector((x_mid, py, z_ridge)), 0.07, 0.07)
        _add_rect_bar_bm(bm_stl, Vector((x_mid, py, z_eave)), Vector((0.5 * (x_w + x_mid), py, 0.5 * (z_eave + z_ridge))), 0.055, 0.055)
        _add_rect_bar_bm(bm_stl, Vector((x_mid, py, z_eave)), Vector((0.5 * (x_e + x_mid), py, 0.5 * (z_eave + z_ridge))), 0.055, 0.055)

    # Vigas longitudinales de alero y 8 correas longitudinales (4 por faldón)
    for px in (x_w, x_e):
        _add_rect_bar_bm(bm_stl, Vector((px, y0 + 0.15, z_eave + 0.02)), Vector((px, y1 - 0.15, z_eave + 0.02)), 0.10, 0.12)
    for frac in (0.14, 0.40, 0.66, 0.92):
        for sx in (-1.0, 1.0):
            px_p = x_mid + sx * frac * half_w
            pz_p = z_ridge - slope * (frac * half_w) + 0.04
            _add_rect_bar_bm(bm_stl, Vector((px_p, y0, pz_p)), Vector((px_p, y1, pz_p)), 0.055, 0.065)

    finalize_bm(bm_ped, f"{prefix}_Pedestales", mats["concreto_patio"], col, smooth=False)
    finalize_bm(bm_stl, f"{prefix}_Estructura_Acero", mats["acero_barandal"], col, smooth=False)

    # Cubierta metálica corrugada naranja a dos aguas (cara superior naranja, intradós gris galvanizado)
    bm_rf = bmesh.new()
    th_r = 0.055
    for sx0, sz0, sx1, sz1 in (
        (x0, z_eave_tip + 0.05, x_mid, z_ridge + 0.05),
        (x_mid, z_ridge + 0.05, x1, z_eave_tip + 0.05),
    ):
        v00b = bm_rf.verts.new((sx0, y0, sz0))
        v10b = bm_rf.verts.new((sx1, y0, sz1))
        v11b = bm_rf.verts.new((sx1, y1, sz1))
        v01b = bm_rf.verts.new((sx0, y1, sz0))
        v00t = bm_rf.verts.new((sx0, y0, sz0 + th_r))
        v10t = bm_rf.verts.new((sx1, y0, sz1 + th_r))
        v11t = bm_rf.verts.new((sx1, y1, sz1 + th_r))
        v01t = bm_rf.verts.new((sx0, y1, sz0 + th_r))
        bm_rf.faces.new((v00t, v10t, v11t, v01t))
        bm_rf.faces.new((v00b, v01b, v11b, v10b))
        bm_rf.faces.new((v00b, v10b, v10t, v00t))
        bm_rf.faces.new((v11b, v01b, v01t, v11t))
        bm_rf.faces.new((v01b, v00b, v00t, v01t))
        bm_rf.faces.new((v10b, v11b, v11t, v10t))
    # Cumbrera central
    bmesh.ops.create_cube(
        bm_rf, size=1.0,
        matrix=Matrix.Translation((x_mid, 0.5 * (y0 + y1), z_ridge + 0.095)) @ Matrix.Diagonal((0.24, y1 - y0 + 0.04, 0.045, 1.0)),
    )
    obj_rf = finalize_bm(bm_rf, f"{prefix}_Techo_Naranja", [mats["techo_corrugado_naranja"], mats["techo_corrugado_gris"]], col, smooth=False, tile_size=1.8)
    for poly in obj_rf.data.polygons:
        poly.material_index = 0 if poly.normal.z > 0.3 else 1

    # Tope amarillo de concreto a lo largo de la fila Este de postes
    create_box(col, f"{prefix}_Topes_Amarillos", x_e - 0.22, x_e - 0.06, y0 + 0.50, y1 - 0.50, z_ground, z_ground + 0.14, mats["amarillo_brocal"], bevel=0.01)


def build_estacionamiento_completo_satelital(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    tpls: dict[str, tuple],
) -> None:
    """
    Reconstruye 1:1 en geometría 3D + materiales PBR 2K todo el estacionamiento real,
    vías de acceso, islas, luminarias, edificios vecinos y contexto aeroportuario SVBC
    trazados exactamente sobre Google Satellite z=20 (lamina_04_estacionamiento_satelital_google_z20.png).
    """
    m_asp = mats["asfalto"]
    m_bah = mats["asfalto_bahia"]
    m_grs = mats["cesped"]
    m_acr = mats["acera"]
    m_pat = mats["concreto_patio"]
    m_yel = mats["amarillo_brocal"]
    m_wht = mats["pintura_blanca_vial"]
    m_yw = mats["pintura_amarilla_vial"]
    m_wall = mats["muro_concreto_vecino"]
    m_cg = mats["techo_corrugado_gris"]
    m_co = mats["techo_corrugado_naranja"]

    tpl_palm_a = tpls["palm_a"]
    tpl_tree_a = tpls["tree_a"]
    tpl_shrub = tpls["shrub"]
    tpl_fan_silver = tpls.get("bismarckia_silver_vars", tpls["fan_palm_silver"])
    tpl_street_lamp = tpls["street_lamp"]
    tpl_citation = tpls.get("citation")

    palm_a_h = max(0.5, float(tpl_palm_a[2].z - tpl_palm_a[1].z))
    tree_a_h = max(0.5, float(tpl_tree_a[2].z - tpl_tree_a[1].z))
    lamp_h = max(0.5, float(tpl_street_lamp[2].z - tpl_street_lamp[1].z))

    # 1. Terreno satelital georreferenciado Google 4K (z=18 contexto SVBC 1700m + z=20 detalle 360m)
    create_uv_quad(
        col,
        "Entorno_Horizonte_Aeropuerto",
        (
            Vector((-850.0, -850.0, Z_ROAD - 0.16)),
            Vector((850.0, -850.0, Z_ROAD - 0.16)),
            Vector((850.0, 850.0, Z_ROAD - 0.16)),
            Vector((-850.0, 850.0, Z_ROAD - 0.16)),
        ),
        mats["terreno_satelital_z18"],
    )
    create_uv_quad(
        col,
        "Entorno_Satelital_Z20_Detalle",
        (
            Vector((-180.0, -250.0, Z_ROAD - 0.12)),
            Vector((180.0, -250.0, Z_ROAD - 0.12)),
            Vector((180.0, 110.0, Z_ROAD - 0.12)),
            Vector((-180.0, 110.0, Z_ROAD - 0.12)),
        ),
        mats["terreno_satelital_z20"],
    )

    # 2. Red Vial Asfáltica 3D Exacta (Z = Z_ROAD = -0.14) respetando áreas de sabana/terreno satelital fuera de calzadas
    # 2A. Explanada frontal + Estacionamiento Este IUAC (borde curvo oriental cerrando en X=64.5)
    east_asph_poly = [
        (-42.0, -55.5), (2.5, -55.5), (5.0, -48.5), (34.0, -44.8), (54.0, -41.5),
        (61.5, -35.0), (65.0, -24.0), (63.0, -14.0), (49.0, -6.5),
        (33.5, -2.5), (32.0, 0.5), (-42.0, 0.5),
    ]
    create_extruded_poly(col, "Asfalto_Explanada_Frontal_Este", east_asph_poly, Z_ROAD - 0.12, Z_ROAD, m_asp, m_asp, tile_size=4.0)

    # 2B. Explanada Guardia + Vía Perimetral Oeste + Dos Lotes de Estacionamiento Oeste + Calle Transversal Sur
    # Desfases milimétricos en Z (-2 mm / -4 mm) para evitar z-fighting coplanar en Cycles entre losas asfálticas
    create_box(col, "Asfalto_Explanada_Guardia_Oeste", -116.0, -28.0, -25.0, 46.8, Z_ROAD - 0.12, Z_ROAD - 0.002, m_asp, tile_size=4.0)
    create_box(col, "Asfalto_Lotes_Oeste_y_Perimetral", -106.5, -18.0, -144.8, -24.0, Z_ROAD - 0.12, Z_ROAD - 0.004, m_asp, tile_size=4.0)

    # 2C. Avenida Principal Dividida de Acceso al Terminal (Y in [-215, -35], curvándose suavemente al SE desde Y=-140)
    def build_road_ribbon(name: str, center_pts: Sequence[tuple[float, float]], half_w: float, z_top: float, mat: bpy.types.Material):
        bm = bmesh.new()
        n = len(center_pts)
        lb, rb, lt, rt = [], [], [], []
        for i, (px, py) in enumerate(center_pts):
            if i == 0:
                dx, dy = center_pts[1][0] - px, center_pts[1][1] - py
            elif i == n - 1:
                dx, dy = px - center_pts[i - 1][0], py - center_pts[i - 1][1]
            else:
                dx, dy = center_pts[i + 1][0] - center_pts[i - 1][0], center_pts[i + 1][1] - center_pts[i - 1][1]
            ln = max(1e-5, math.hypot(dx, dy))
            nx, ny = -dy / ln * half_w, dx / ln * half_w
            lb.append(bm.verts.new((px + nx, py + ny, z_top - 0.11)))
            rb.append(bm.verts.new((px - nx, py - ny, z_top - 0.11)))
            lt.append(bm.verts.new((px + nx, py + ny, z_top)))
            rt.append(bm.verts.new((px - nx, py - ny, z_top)))
        for i in range(n - 1):
            bm.faces.new((lt[i], rt[i], rt[i + 1], lt[i + 1]))
            bm.faces.new((lb[i], lb[i + 1], lt[i + 1], lt[i]))
            bm.faces.new((rb[i + 1], rb[i], rt[i], rt[i + 1]))
        finalize_bm(bm, name, mat, col, smooth=False, tile_size=4.0)

    ave_pts = [
        (-10.2, -35.0), (-10.2, -75.0), (-10.2, -115.0), (-9.8, -142.0),
        (-7.6, -162.0), (-4.0, -184.0), (0.8, -206.0), (4.5, -222.0),
    ]
    build_road_ribbon("Asfalto_Avenida_Acceso_Terminal", ave_pts, half_w=8.4, z_top=Z_ROAD + 0.001, mat=m_asp)

    # Avenida Aeropuerto Curva Sur + Ramal Diagonal Suroeste
    av_aero_pts = sample_bezier_quad((-142.0, -160.0), (-62.0, -166.0), (-4.0, -214.0), steps=28)
    build_road_ribbon("Asfalto_Av_Aeropuerto_Sur", av_aero_pts, half_w=5.8, z_top=Z_ROAD + 0.003, mat=m_asp)
    slip_sw_pts = sample_bezier_quad((-101.5, -108.0), (-108.0, -138.0), (-136.0, -158.0), steps=18)
    build_road_ribbon("Asfalto_Ramal_Diagonal_SO", slip_sw_pts, half_w=4.4, z_top=Z_ROAD + 0.002, mat=m_asp)
    # Triángulo verde con brocal entre Av. Perimetral Oeste, Calle Sur y Ramal Diagonal SO
    build_curved_curb_island(
        col, "Isla_Triangulo_SO",
        [(-102.5, -124.0), (-101.5, -139.0), (-113.5, -144.0)],
        [(-102.2, -125.0), (-101.8, -138.5), (-112.4, -143.2)],
        Z_ROAD, Z_ACERA, m_grs, m_yel, tile_size=2.0,
    )

    # Isla separadora central de la Avenida de Acceso (brocal amarillo + césped + palmeras + farolas)
    med_n_out = [(-11.4, -57.2), (-10.0, -57.2), (-10.0, -134.0), (-11.4, -134.0)]
    med_n_in = [(-11.18, -57.5), (-10.22, -57.5), (-10.22, -133.7), (-11.18, -133.7)]
    build_curved_curb_island(col, "Avenida_Isla_Separadora_Norte", med_n_out, med_n_in, Z_ROAD, Z_ACERA, m_grs, m_yel, tile_size=2.0)
    # Demarcación blanca de borde de avenida y líneas de carril
    build_curved_lane_stripe(col, "Avenida_Linea_Este", [(-2.6, -56.0), (-2.6, -138.0), (0.8, -166.0), (8.6, -206.0)], 0.14, Z_ROAD + 0.008, m_wht)
    build_curved_lane_stripe(col, "Avenida_Linea_Oeste", [(-18.0, -56.0), (-18.0, -138.0), (-15.0, -166.0), (-7.0, -206.0)], 0.14, Z_ROAD + 0.008, m_wht)
    build_curved_lane_stripe(col, "Av_Aeropuerto_Linea_Central", av_aero_pts, 0.14, Z_ROAD + 0.009, m_yw)

    # 3. SECTOR ESTACIONAMIENTO ESTE / IUAC (Isla Bismarckia de 46 m + 28 bahías Norte/Sur + brocal curvo Este)
    bm_stops = bmesh.new()
    line_idx = 0

    def next_line_name(prefix: str) -> str:
        nonlocal line_idx
        line_idx += 1
        return f"Estac_Linea_{prefix}_{line_idx:03d}"

    # 3A. Fila Frontal IUAC (Y in [-8.5, -3.3], despejando 100% entrada IUAC X in [5.2, 12.0] para Cam_02)
    iuac_line_xs = [2.2, 5.0, 12.2, 15.0, 17.8, 20.6, 23.4, 26.2, 29.0]
    for px in iuac_line_xs:
        add_stripe_quad_obj(col, next_line_name("IUAC"), px, -8.50, px, -3.40, 0.12, Z_ROAD + 0.006, m_wht)
    for cx_s in (3.6, 13.6, 16.4, 19.2, 22.0, 24.8, 27.6):
        add_wheel_stop_bm(bm_stops, cx_s, -4.15, 0.0, Z_ROAD)

    # 3B. Isla Alargada de Palmas Bismarckia (46 m x 6.2 m reales: X in [7.3, 53.8], Y in [-29.6, -23.4])
    # Conserva exacta la nariz occidental para Cam_01 y ensancha la isla según el satélite Google z=20
    isl_bis_out = [
        (7.3, -21.2), (6.9, -22.6), (9.6, -27.4), (11.5, -29.6),
        (52.5, -29.6), (53.8, -28.2), (53.8, -24.8), (52.5, -23.4),
        (12.4, -23.6), (11.0, -21.0),
    ]
    isl_bis_in = [
        (7.55, -21.45), (7.22, -22.55), (9.85, -27.20), (11.68, -29.32),
        (52.32, -29.32), (53.50, -28.05), (53.50, -24.95), (52.32, -23.68),
        (12.22, -23.86), (10.80, -21.28),
    ]
    build_curved_curb_island(col, "Isla_Divisoria_Der_Bismarckia", isl_bis_out, isl_bis_in, Z_ROAD, Z_ACERA, m_grs, m_yel, tile_size=2.2)

    # 8 Palmas Abanico Bismarckia nobilis 3D realistas a lo largo de la isla Este + torre de iluminación
    bismarckia_east = [
        ("Der1", 10.3, -22.6, 2.25, 3.65, 21),
        ("Der2", 12.6, -26.5, 2.55, 3.95, 31),
        ("Der3", 18.2, -26.5, 2.35, 3.80, 43),
        ("Der4", 23.8, -26.5, 2.65, 4.05, 57),
        ("Der5", 29.6, -26.5, 2.30, 3.75, 71),
        ("Der6", 35.4, -26.5, 2.50, 3.90, 83),
        ("Der7", 41.8, -26.5, 2.40, 3.85, 97),
        ("Der8", 48.8, -26.5, 2.20, 3.65, 109),
    ]
    for tag_b, bx, by, th, ch, bseed in bismarckia_east:
        spawn_bismarckia_palm_3d(col, f"Entorno_Palma_Bismarckia_{tag_b}", bx, by, Z_ACERA, mats, tpl_fan_silver, trunk_h=th, crown_h=ch, seed=bseed)
    build_floodlight_mast(col, "Torre_Iluminacion_Estac_Este", 32.4, -26.5, Z_ACERA, 14.2, mats)

    # 3C. Doble Bahía de Estacionamiento Norte y Sur de la Isla Bismarckia (14 + 14 = 28 puestos)
    create_box(col, "Asfalto_Bahia_Este_Norte", 12.5, 51.0, -23.4, -17.8, Z_ROAD - 0.01, Z_ROAD + 0.002, m_bah, tile_size=3.0)
    create_box(col, "Asfalto_Bahia_Este_Sur", 12.5, 51.0, -35.2, -29.6, Z_ROAD - 0.01, Z_ROAD + 0.002, m_bah, tile_size=3.0)
    for k in range(15):
        px = 12.5 + k * 2.75
        add_stripe_quad_obj(col, next_line_name("EsteN"), px, -23.4, px, -17.8, 0.12, Z_ROAD + 0.006, m_wht)
        add_stripe_quad_obj(col, next_line_name("EsteS"), px, -35.2, px, -29.6, 0.12, Z_ROAD + 0.006, m_wht)
        if k < 14:
            add_wheel_stop_bm(bm_stops, px + 1.375, -22.65, 0.0, Z_ROAD)
            add_wheel_stop_bm(bm_stops, px + 1.375, -30.35, 0.0, Z_ROAD)

    # Brocal perimetral curvo del lazo Este
    east_curb_pts = [
        (16.0, -45.5), (34.0, -44.6), (53.5, -41.4), (61.2, -34.8),
        (64.6, -24.0), (62.5, -14.2), (48.5, -6.8), (33.5, -3.0),
    ]
    build_curb_polyline_strip(col, "Estac_Este_Brocal_Perimetral", east_curb_pts, 0.24, Z_ROAD, Z_ACERA + 0.012, m_yel)

    # 4. ISLA JARDÍN GUARDIA (frente al ala retranqueada Oeste, X in [-55.5, -39.0], Y in [-9.5, +0.3])
    ig_out = sample_rounded_rect(-55.5, -39.0, -9.5, 0.3, r_bl=2.5, r_br=4.0, r_tr=0.0, r_tl=0.0, segs=6)
    ig_in = sample_rounded_rect(-55.22, -39.28, -9.22, 0.02, r_bl=2.2, r_br=3.7, r_tr=0.0, r_tl=0.0, segs=6)
    build_curved_curb_island(col, "Isla_Jardin_Guardia", ig_out, ig_in, Z_ROAD, Z_ACERA, m_grs, m_yel, tile_size=2.2)
    iv_out = sample_rounded_rect(-56.0, -42.2, 1.5, 9.4, r_bl=0.5, r_br=0.5, r_tr=0.5, r_tl=0.5, segs=4)
    iv_in = sample_rounded_rect(-55.72, -42.48, 1.78, 9.12, r_bl=0.3, r_br=0.3, r_tr=0.3, r_tl=0.3, segs=4)
    build_curved_curb_island(col, "Isla_Jardin_Volado", iv_out, iv_in, Z_ROAD, Z_ACERA, m_grs, m_yel, tile_size=2.2)
    spawn_bismarckia_palm_3d(col, "Jardin_Guardia_Palma_Bismarckia", cx=-52.2, cy=6.8, z0=Z_ACERA - 0.04, mats=mats, tpl_fan_crown=tpl_fan_silver, trunk_h=2.65, crown_h=3.85, seed=53)
    for idx_js, (sx_j, sy_j) in enumerate(((-53.2, 7.6), (-51.4, 7.5), (-52.2, 8.2)), start=1):
        spawn_instance(f"Entorno_Arbusto_Guardia_{idx_js:02d}", tpl_shrub, col, pos=(sx_j, sy_j, Z_ACERA), rot_deg=(0.0, 0.0, idx_js * 65.0), scale=0.72)
    spawn_bismarckia_palm_3d(col, "Jardin_Guardia_Palma_Bismarckia_Sur", cx=-50.8, cy=-5.2, z0=Z_ACERA - 0.04, mats=mats, tpl_fan_crown=tpl_fan_silver, trunk_h=3.05, crown_h=4.25, seed=67)

    # 5. SUB-LOTE NORTE-OESTE DEL ESTACIONAMIENTO (X in [-95.5, -39.5], Y in [-54.2, -25.0])
    # Brocal perimetral curvo NO (con entrada abierta al Este hacia Guardia/Plaza y paso al Sur)
    nw_curb_pts = [
        (-95.5, -54.0), (-95.5, -33.5), (-94.2, -29.2), (-91.2, -26.4), (-87.0, -25.2), (-40.5, -25.2),
    ]
    build_curb_polyline_strip(col, "Estac_NO_Brocal_Perimetral", nw_curb_pts, 0.26, Z_ROAD, Z_ACERA + 0.015, m_yel)

    # Fila NO-1: 18 líneas perpendiculares contra el brocal Norte (Y in [-30.6, -25.4], X in [-88.5, -41.5])
    create_box(col, "Asfalto_Bahia_NO_1", -88.5, -41.5, -30.6, -25.4, Z_ROAD - 0.01, Z_ROAD + 0.002, m_bah, tile_size=3.0)
    for k in range(18):
        px = -88.5 + k * 2.76
        add_stripe_quad_obj(col, next_line_name("NO1"), px, -30.6, px, -25.4, 0.12, Z_ROAD + 0.006, m_wht)
        if k < 17:
            add_wheel_stop_bm(bm_stops, px + 1.38, -26.15, 0.0, Z_ROAD)

    # Espina Central NO-2 en espiga 60° (Y in [-44.5, -34.5], X in [-81.5, -45.5]): 14 Norte + 14 Sur = 28 puestos
    add_stripe_quad_obj(col, next_line_name("NO2_Espina"), -81.5, -39.5, -45.5, -39.5, 0.14, Z_ROAD + 0.006, m_wht)
    dx_ang = 5.0 / math.tan(math.radians(60.0))  # ~2.89 m
    for k in range(14):
        px = -80.2 + k * 2.65
        add_stripe_quad_obj(col, next_line_name("NO2N"), px, -39.5, px - dx_ang, -34.5, 0.12, Z_ROAD + 0.006, m_wht)
        add_stripe_quad_obj(col, next_line_name("NO2S"), px, -39.5, px + dx_ang, -44.5, 0.12, Z_ROAD + 0.006, m_wht)

    # 6. ISLA DIVISORIA VERDE DIVIDIDA EN 2 TRAMOS CON 3 PASOS VEHICULARES ABIERTOS (Oeste, Centro y Este, Google z=20)
    for seg_id, sx0, sx1, sh_xs, lm_xs in (
        ("Seg1", -89.2, -61.5, (-84.5, -75.5, -66.5), (-80.0, -70.5)),
        ("Seg2", -55.5, -24.0, (-50.5, -42.0, -34.0, -27.5), (-46.0, -30.5)),
    ):
        d_out = sample_rounded_rect(sx0, sx1, -58.2, -54.2, r_tl=1.4, r_tr=1.4, r_br=1.4, r_bl=1.4, segs=6)
        d_in = sample_rounded_rect(sx0 + 0.28, sx1 - 0.28, -57.92, -54.48, r_tl=1.1, r_tr=1.1, r_br=1.1, r_bl=1.1, segs=6)
        build_curved_curb_island(col, f"Isla_Divisoria_Oeste_{seg_id}", d_out, d_in, Z_ROAD, Z_ACERA, m_grs, m_yel, tile_size=2.4)
        for idx_sh, shx in enumerate(sh_xs, start=1):
            spawn_instance(f"Isla_Divisoria_{seg_id}_Arbusto_{idx_sh:02d}", tpl_shrub, col, pos=(shx, -56.2, Z_ACERA), rot_deg=(0.0, 0.0, idx_sh * 47.0), scale=0.82)
        for idx_lm, lmx in enumerate(lm_xs, start=1):
            spawn_instance(f"Isla_Divisoria_{seg_id}_Farola_{idx_lm:02d}", tpl_street_lamp, col, pos=(lmx, -56.2, Z_ACERA), rot_deg=(0.0, 0.0, 90.0), scale=5.8 / lamp_h)
    build_painted_arrow(col, "Asfalto_Paso_Divisoria_Oeste", -92.3, -56.2, Z_ROAD + 0.006, m_wht, kind="y_rear", scale=0.95)
    build_painted_arrow(col, "Asfalto_Paso_Divisoria_Centro", -58.5, -56.2, Z_ROAD + 0.006, m_wht, kind="y_rear", scale=0.95)

    # 7. GRAN LOTE PRINCIPAL SUR-OESTE DEL ESTACIONAMIENTO (X in [-96.0, -18.5], Y in [-134.5, -58.2])
    # Brocales perimetrales (Oeste + esquina SO redondeada + Sur + Este con salida vehicular Sur en Y=[-131.5, -124.8])
    sw_curb_w_s = [
        (-96.0, -58.2), (-96.0, -123.5), (-94.8, -128.0), (-92.0, -131.5),
        (-88.0, -133.8), (-83.5, -134.5), (-22.0, -134.5),
    ]
    build_curb_polyline_strip(col, "Estac_SO_Brocal_Oeste_Sur", sw_curb_w_s, 0.26, Z_ROAD, Z_ACERA + 0.015, m_yel)
    build_curb_polyline_strip(col, "Estac_SO_Brocal_Este_Mid", [(-18.6, -67.0), (-18.6, -120.8)], 0.26, Z_ROAD, Z_ACERA + 0.015, m_yel)

    # Fila SO-1 dividida en 2 tramos para despejar los pasos vehiculares Oeste y Centro
    create_box(col, "Asfalto_Bahia_SO_1_Oeste", -89.0, -61.5, -63.8, -58.4, Z_ROAD - 0.01, Z_ROAD + 0.002, m_bah, tile_size=3.2)
    for k in range(10):
        px = -89.0 + k * 2.78
        add_stripe_quad_obj(col, next_line_name("SO1W"), px, -58.4, px - 0.75, -63.8, 0.12, Z_ROAD + 0.006, m_wht)
        if k < 9:
            add_wheel_stop_bm(bm_stops, px + 1.25, -59.2, 8.0, Z_ROAD)
    create_box(col, "Asfalto_Bahia_SO_1_Este", -55.5, -24.5, -63.8, -58.4, Z_ROAD - 0.01, Z_ROAD + 0.002, m_bah, tile_size=3.2)
    for k in range(12):
        px = -55.5 + k * 2.78
        add_stripe_quad_obj(col, next_line_name("SO1E"), px, -58.4, px - 0.75, -63.8, 0.12, Z_ROAD + 0.006, m_wht)
        if k < 11:
            add_wheel_stop_bm(bm_stops, px + 1.25, -59.2, 8.0, Z_ROAD)

    # Espina SO-2 (doble hilera 60°: Y in [-79.5, -69.5], X in [-92.0, -26.5]) + 2 torres de iluminación 15 m en (-74,-74.5) y (-29.5,-74.5)
    add_stripe_quad_obj(col, next_line_name("SO2_Espina"), -92.0, -74.5, -26.5, -74.5, 0.14, Z_ROAD + 0.006, m_wht)
    for k in range(24):
        px = -90.5 + k * 2.74
        add_stripe_quad_obj(col, next_line_name("SO2N"), px, -74.5, px - dx_ang, -69.5, 0.12, Z_ROAD + 0.006, m_wht)
        add_stripe_quad_obj(col, next_line_name("SO2S"), px, -74.5, px + dx_ang, -79.5, 0.12, Z_ROAD + 0.006, m_wht)
    for idx_ft, (ftx, fty) in enumerate(((-74.0, -74.5), (-29.5, -74.5)), start=1):
        create_box(col, f"Estac_SO_Pedestal_Torre_{idx_ft}", ftx - 0.65, ftx + 0.65, fty - 0.65, fty + 0.65, Z_ROAD, Z_ACERA + 0.25, m_pat, bevel=0.02)
        create_box(col, f"Estac_SO_Banda_Torre_{idx_ft}", ftx - 0.67, ftx + 0.67, fty - 0.67, fty + 0.67, Z_ROAD, Z_ROAD + 0.14, m_yel)
        build_floodlight_mast(col, f"Torre_Iluminacion_Estac_SO_{idx_ft}", ftx, fty, Z_ACERA + 0.25, 15.0, mats)

    # Espina SO-3 (doble hilera 60°: Y in [-95.0, -85.0], X in [-92.0, -26.5])
    add_stripe_quad_obj(col, next_line_name("SO3_Espina"), -92.0, -90.0, -26.5, -90.0, 0.14, Z_ROAD + 0.006, m_wht)
    for k in range(24):
        px = -90.5 + k * 2.74
        add_stripe_quad_obj(col, next_line_name("SO3N"), px, -90.0, px - dx_ang, -85.0, 0.12, Z_ROAD + 0.006, m_wht)
        add_stripe_quad_obj(col, next_line_name("SO3S"), px, -90.0, px + dx_ang, -95.0, 0.12, Z_ROAD + 0.006, m_wht)

    # Espina SO-4 (doble hilera perpendicular: Y in [-109.5, -100.0], X in [-88.5, -23.5])
    add_stripe_quad_obj(col, next_line_name("SO4_Espina"), -88.5, -104.8, -23.5, -104.8, 0.14, Z_ROAD + 0.006, m_wht)
    for k in range(23):
        px = -87.5 + k * 2.82
        add_stripe_quad_obj(col, next_line_name("SO4N"), px, -104.8, px, -100.0, 0.12, Z_ROAD + 0.006, m_wht)
        add_stripe_quad_obj(col, next_line_name("SO4S"), px, -104.8, px, -109.5, 0.12, Z_ROAD + 0.006, m_wht)

    # Fila SO-5 Sur (X in [-60.0, -24.0], Y in [-134.2, -128.5], 13 puestos)
    for k in range(14):
        px = -60.0 + k * 2.76
        add_stripe_quad_obj(col, next_line_name("SO5"), px, -134.2, px, -128.5, 0.12, Z_ROAD + 0.006, m_wht)
        if k < 13:
            add_wheel_stop_bm(bm_stops, px + 1.38, -133.4, 0.0, Z_ROAD)

    # Finalizar todos los topes de rueda de concreto en una única malla optimizada
    finalize_bm(bm_stops, "Estac_Topes_Rueda_Concreto", m_pat, col, smooth=False, tile_size=1.0)

    # 7B. Cerca Perimetral Metálica Gris alrededor del Estacionamiento Oeste-Sur (abierta en Salida Sur Y=[-131.5, -120.8])
    fence_west_pts = [
        (-39.5, -25.2), (-87.0, -25.2), (-91.2, -26.4), (-94.2, -29.2), (-95.5, -33.5),
        (-96.0, -123.5), (-94.8, -128.0), (-92.0, -131.5), (-88.0, -133.8), (-83.5, -134.5),
        (-18.6, -134.5), (-18.6, -131.5),
    ]
    build_metallic_perimeter_fence(col, "Estac_Oeste_Cerca_Perimetral", fence_west_pts, Z_ACERA, 2.10, mats, post_step=3.2)
    build_metallic_perimeter_fence(col, "Estac_Oeste_Cerca_Este_Norte", [(-18.6, -120.8), (-18.6, -53.2)], Z_ACERA, 2.10, mats, post_step=3.2)

    # Casilla de Salida Sur del Estacionamiento (X in [-24.0, -20.0], Y in [-124.6, -121.6], Google z=20) + Barrera + Carril de salida
    create_box(col, "Asfalto_Salida_Sur_Enlace", -24.5, -16.0, -132.5, -125.2, Z_ROAD - 0.02, Z_ROAD + 0.001, m_asp, tile_size=3.0)
    create_box(col, "Estac_Caseta_Salida_Sur_Brocal", -24.8, -19.0, -125.4, -120.8, Z_ROAD, Z_ACERA + 0.015, m_yel, bevel=0.01)
    create_box(col, "Estac_Caseta_Salida_Sur_Acera", -24.5, -19.3, -125.1, -121.1, Z_ROAD + 0.01, Z_ACERA + 0.02, m_acr)
    create_box(col, "Estac_Caseta_Salida_Sur_Muro_Inf", -24.0, -20.0, -124.6, -121.6, Z_ACERA, 1.15, mats["gris_guardia"])
    for cx_s in (-24.0, -20.24):
        for cy_s in (-124.6, -121.84):
            create_box(col, f"Estac_Caseta_Salida_Sur_Col_{cx_s:.1f}_{cy_s:.1f}", cx_s, cx_s + 0.24, cy_s, cy_s + 0.24, 1.15, 2.52, mats["gris_guardia"])
    create_framed_window_y(col, "Estac_Caseta_Salida_Sur_Vent_S", -23.76, -20.24, -124.54, 1.15, 2.52, 2, mats["aluminio_negro"], mats["vidrio_oscuro"])
    create_framed_window_y(col, "Estac_Caseta_Salida_Sur_Vent_N", -23.76, -20.24, -121.66, 1.15, 2.52, 2, mats["aluminio_negro"], mats["vidrio_oscuro"])
    create_framed_window_x(col, "Estac_Caseta_Salida_Sur_Vent_E", -20.06, -124.36, -121.84, 1.15, 2.52, 2, mats["aluminio_negro"], mats["vidrio_oscuro"])
    create_framed_window_x(col, "Estac_Caseta_Salida_Sur_Vent_O", -23.94, -124.36, -121.84, 1.15, 2.52, 2, mats["aluminio_negro"], mats["vidrio_oscuro"])
    create_box(col, "Estac_Caseta_Salida_Sur_Techo", -24.45, -19.55, -125.05, -121.15, 2.52, 3.05, mats["gris_guardia"], face_mats={"+Z": mats["impermeable_techo"]}, bevel=0.012)
    build_mechanical_barrier_arm(col, "Barrera_Salida_Sur", (-19.8, -125.5), (-19.8, -131.2), Z_ROAD, Z_ACERA, mats, n_seg=12)

    # Edificio Auxiliar Blanco en L en esquina SO del estacionamiento (X in [-78.5, -63.5], Y in [-129.0, -116.5], Google z=20)
    create_box(col, "Estac_Edif_Aux_L_Base", -79.2, -62.8, -129.6, -115.8, Z_ROAD, Z_ACERA, m_acr)
    create_box(col, "Estac_Edif_Aux_L_Norte", -78.5, -67.8, -121.8, -116.5, Z_ACERA, 3.55, mats["blanco_columna"], face_mats={"+Z": mats["techo_aux_blanco"]}, bevel=0.015)
    create_box(col, "Estac_Edif_Aux_L_Sur", -75.2, -63.5, -129.0, -124.2, Z_ACERA, 3.55, mats["blanco_columna"], face_mats={"+Z": mats["techo_aux_blanco"]}, bevel=0.015)
    create_box(col, "Estac_Edif_Aux_L_Enlace", -70.6, -67.8, -124.2, -121.8, Z_ACERA, 3.55, mats["blanco_columna"], face_mats={"+Z": mats["techo_aux_blanco"]})
    create_framed_window_y(col, "Estac_Edif_Aux_Vent_N", -76.8, -69.5, -116.48, 1.15, 2.35, 3, mats["aluminio_negro"], mats["vidrio_oscuro"])
    create_framed_window_x(col, "Estac_Edif_Aux_Vent_E", -63.48, -128.0, -125.0, 1.15, 2.35, 2, mats["aluminio_negro"], mats["vidrio_oscuro"])
    # Caseta/contenedor auxiliar naranja junto al edificio en L (X in [-88.0, -80.5], Y in [-116.5, -113.5])
    create_box(col, "Estac_Caseta_Naranja_SO", -88.0, -80.5, -116.5, -113.5, Z_ROAD, 2.65, mats["naranja_vial"], face_mats={"+Z": m_co}, bevel=0.02)

    # Alumbrado perimetral, palmeras de avenida y arbolado real del estacionamiento (posiciones satelitales exactas)
    for idx_l, (lx, ly, lrot) in enumerate((
        (-97.5, -38.0, 0.0), (-97.5, -68.0, 0.0), (-97.5, -96.0, 0.0), (-97.5, -122.0, 0.0),
        (-19.0, -72.0, 180.0), (-19.0, -98.0, 180.0), (-19.0, -120.0, 180.0),
        (-10.7, -64.0, 90.0), (-10.7, -92.0, 90.0), (-10.7, -120.0, 90.0),
        (-7.0, -162.0, 90.0), (-3.0, -186.0, 90.0),
    ), start=1):
        spawn_instance(f"Estac_Farola_Vial_{idx_l:02d}", tpl_street_lamp, col, pos=(lx, ly, Z_ACERA), rot_deg=(0.0, 0.0, lrot), scale=6.2 / lamp_h)

    for idx_pm, (px, py, ph) in enumerate((
        (-10.7, -78.0, 7.6), (-10.7, -106.0, 7.2), (-10.7, -152.0, 7.8),
        (-5.5, -172.0, 7.5), (-1.2, -194.0, 7.4),
        (5.5, -148.0, 7.2), (6.5, -168.0, 7.6), (8.0, -186.0, 7.4),
    ), start=1):
        spawn_instance(f"Avenida_Palmera_Real_{idx_pm:02d}", tpl_palm_a, col, pos=(px, py, Z_ACERA), rot_deg=(0.0, 0.0, idx_pm * 53.0), scale=ph / palm_a_h)

    for idx_tr, (tx, ty, th) in enumerate((
        (-20.0, -90.5, 6.2), (-19.6, -101.5, 8.8),
        (-107.5, -42.0, 7.5), (-108.5, -52.0, 8.2), (-107.5, -63.0, 7.8), (-108.5, -75.0, 8.5),
    ), start=1):
        spawn_instance(f"Estac_Arbol_Perimetral_{idx_tr:02d}", tpl_tree_a, col, pos=(tx, ty, Z_ROAD), rot_deg=(0.0, 0.0, idx_tr * 61.0), scale=th / tree_a_h)

    # 8. EDIFICACIONES VECINAS DE CONTEXTO SATELITAL Y AERONAVE AIRSIDE (100% alineadas a Google z=20)
    # 8A. Recinto Técnico / Subestación Amurallado Este (X in [2.5, 28.5], Y in [-106.5, -51.0])
    create_box(col, "Contexto_Subestacion_Patio", 2.5, 28.5, -106.5, -51.0, Z_ROAD - 0.04, Z_ACERA + 0.02, m_pat, tile_size=3.5)
    create_box(col, "Contexto_Subestacion_Muro_O", 2.5, 2.95, -106.5, -51.0, Z_ACERA, 2.65, m_wall)
    create_box(col, "Contexto_Subestacion_Muro_E", 28.05, 28.5, -106.5, -51.0, Z_ACERA, 2.65, m_wall)
    create_box(col, "Contexto_Subestacion_Muro_N", 2.5, 28.5, -51.45, -51.0, Z_ACERA, 2.65, m_wall)
    create_box(col, "Contexto_Subestacion_Muro_S", 2.5, 28.5, -106.5, -106.05, Z_ACERA, 2.65, m_wall)
    create_box(col, "Contexto_Subestacion_Edificio", 7.5, 22.5, -83.0, -66.5, Z_ACERA, 5.20, m_wall, face_mats={"+Z": m_cg}, bevel=0.02)
    # Rampa curva de concreto al Sur del recinto técnico
    sub_drive_pts = sample_bezier_quad((-2.5, -124.0), (14.5, -122.0), (19.0, -106.5), steps=14)
    build_road_ribbon("Contexto_Subestacion_Rampa_Concreto", sub_drive_pts, half_w=2.4, z_top=Z_ROAD + 0.02, mat=m_pat)
    # Edificio Anexo Sur de cubierta oscura (X in [12.0, 27.5], Y in [-182.0, -130.0])
    create_box(col, "Contexto_Anexo_Sur_Este", 12.0, 27.5, -182.0, -130.0, Z_ROAD, 4.65, m_wall, face_mats={"+Z": mats["impermeable_techo"]})

    # 8B. 6 Naves de Hangares Orientales con techos metálicos corrugados 2K (orientadas a -21° según Google z=20)
    ang_h = math.radians(-21.0)
    ca_h, sa_h = math.cos(ang_h), math.sin(ang_h)
    for idx_h in range(6):
        hx = 91.0 - idx_h * 7.8
        hy = -84.0 - idx_h * 20.5
        bm_h = bmesh.new()
        rot_h = Matrix.Translation((hx, hy, Z_ROAD)) @ Euler((0.0, 0.0, ang_h), "XYZ").to_matrix().to_4x4()
        # Cuerpo del hangar (38 m x 19 m x 6.5 m)
        bmesh.ops.create_cube(bm_h, size=1.0, matrix=rot_h @ Matrix.Translation((0.0, 0.0, 3.25)) @ Matrix.Diagonal((38.0, 19.0, 6.5, 1.0)))
        o_h = finalize_bm(bm_h, f"Contexto_Hangar_Este_{idx_h+1:02d}", [m_wall, m_cg], col, smooth=False, tile_size=3.0)
        for poly in o_h.data.polygons:
            poly.material_index = 1 if poly.normal.z > 0.7 else 0

    # 8C. Techos metálicos abiertos de estacionamiento Oeste, pasillo peatonal curvo, torre de iluminación y cercas (Google z=20 + VID08)
    build_open_parking_carport(col, "Contexto_Estac_Oeste_Techo_01", -71.60, -64.60, 18.20, 46.20, Z_ROAD, 2.55, 3.85, 8, mats)
    build_open_parking_carport(col, "Contexto_Estac_Oeste_Techo_02", -114.60, -107.60, 11.20, 43.20, Z_ROAD, 2.55, 3.85, 9, mats)

    # Pasillo peatonal techado curvo al Este de Carport #1 (014/015/019_VID08)
    create_box(col, "Contexto_Pasillo_Curvo_Acera", -62.05, -58.15, 15.20, 46.20, Z_ROAD, Z_ACERA, m_acr, tile_size=1.8)
    bm_ps = bmesh.new()
    bm_pt = bmesh.new()
    pw_x0, pw_x1 = -62.10, -58.10
    pw_xm = 0.5 * (pw_x0 + pw_x1)
    pw_hw = 0.5 * (pw_x1 - pw_x0)
    z_spr, z_crw = 2.28, 2.74
    n_arc_p = 12
    for idx_py in range(10):
        py_c = 15.60 + idx_py * ((45.80 - 15.60) / 9.0)
        for px_c in (-61.80, -58.40):
            _add_rect_bar_bm(bm_ps, Vector((px_c, py_c, Z_ACERA)), Vector((px_c, py_c, z_spr)), 0.085, 0.085)
        for k_a in range(n_arc_p):
            f0, f1 = k_a / n_arc_p, (k_a + 1) / n_arc_p
            ax0 = pw_x0 + f0 * (pw_x1 - pw_x0)
            ax1 = pw_x0 + f1 * (pw_x1 - pw_x0)
            az0 = z_spr + (z_crw - z_spr) * (1.0 - ((ax0 - pw_xm) / pw_hw) ** 2)
            az1 = z_spr + (z_crw - z_spr) * (1.0 - ((ax1 - pw_xm) / pw_hw) ** 2)
            _add_rect_bar_bm(bm_ps, Vector((ax0, py_c, az0 - 0.03)), Vector((ax1, py_c, az1 - 0.03)), 0.055, 0.055)
    for px_c in (-61.80, -58.40):
        _add_rect_bar_bm(bm_ps, Vector((px_c, 15.20, z_spr)), Vector((px_c, 46.20, z_spr)), 0.075, 0.085)

    for k_a in range(n_arc_p):
        f0, f1 = k_a / n_arc_p, (k_a + 1) / n_arc_p
        ax0 = pw_x0 + f0 * (pw_x1 - pw_x0)
        ax1 = pw_x0 + f1 * (pw_x1 - pw_x0)
        az0 = z_spr + (z_crw - z_spr) * (1.0 - ((ax0 - pw_xm) / pw_hw) ** 2)
        az1 = z_spr + (z_crw - z_spr) * (1.0 - ((ax1 - pw_xm) / pw_hw) ** 2)
        v0b = bm_pt.verts.new((ax0, 15.20, az0))
        v1b = bm_pt.verts.new((ax1, 15.20, az1))
        v2b = bm_pt.verts.new((ax1, 46.20, az1))
        v3b = bm_pt.verts.new((ax0, 46.20, az0))
        v0t = bm_pt.verts.new((ax0, 15.20, az0 + 0.04))
        v1t = bm_pt.verts.new((ax1, 15.20, az1 + 0.04))
        v2t = bm_pt.verts.new((ax1, 46.20, az1 + 0.04))
        v3t = bm_pt.verts.new((ax0, 46.20, az0 + 0.04))
        bm_pt.faces.new((v0t, v1t, v2t, v3t))
        bm_pt.faces.new((v0b, v3b, v2b, v1b))
        bm_pt.faces.new((v0b, v1b, v1t, v0t))
        bm_pt.faces.new((v2b, v3b, v3t, v2t))
    finalize_bm(bm_ps, "Contexto_Pasillo_Curvo_Estructura", mats["aluminio_negro"], col, smooth=False)
    obj_pt = finalize_bm(bm_pt, "Contexto_Pasillo_Curvo_Techo", [mats["techo_aux_blanco"], mats["aluminio_negro"]], col, smooth=True, tile_size=1.4)
    for poly in obj_pt.data.polygons:
        poly.material_index = 0 if poly.normal.z > 0.0 else 1

    # Conector transversal curvo entre Carport #1 (X=-64.60) y Pasillo Curvo (X=-61.85) en Y=[23.20, 26.20]
    bm_cs = bmesh.new()
    bm_ct = bmesh.new()
    cy_0, cy_1 = 23.20, 26.20
    cy_m = 0.5 * (cy_0 + cy_1)
    cy_hw = 0.5 * (cy_1 - cy_0)
    z_ccrw = 2.66
    for cx_r in (-64.50, -61.95):
        for k_a in range(10):
            f0, f1 = k_a / 10.0, (k_a + 1) / 10.0
            ay0 = cy_0 + f0 * (cy_1 - cy_0)
            ay1 = cy_0 + f1 * (cy_1 - cy_0)
            az0 = z_spr + (z_ccrw - z_spr) * (1.0 - ((ay0 - cy_m) / cy_hw) ** 2)
            az1 = z_spr + (z_ccrw - z_spr) * (1.0 - ((ay1 - cy_m) / cy_hw) ** 2)
            _add_rect_bar_bm(bm_cs, Vector((cx_r, ay0, az0 - 0.03)), Vector((cx_r, ay1, az1 - 0.03)), 0.05, 0.05)
    for k_a in range(10):
        f0, f1 = k_a / 10.0, (k_a + 1) / 10.0
        ay0 = cy_0 + f0 * (cy_1 - cy_0)
        ay1 = cy_0 + f1 * (cy_1 - cy_0)
        az0 = z_spr + (z_ccrw - z_spr) * (1.0 - ((ay0 - cy_m) / cy_hw) ** 2)
        az1 = z_spr + (z_ccrw - z_spr) * (1.0 - ((ay1 - cy_m) / cy_hw) ** 2)
        v0b = bm_ct.verts.new((-64.60, ay0, az0))
        v1b = bm_ct.verts.new((-61.85, ay0, az0))
        v2b = bm_ct.verts.new((-61.85, ay1, az1))
        v3b = bm_ct.verts.new((-64.60, ay1, az1))
        v0t = bm_ct.verts.new((-64.60, ay0, az0 + 0.04))
        v1t = bm_ct.verts.new((-61.85, ay0, az0 + 0.04))
        v2t = bm_ct.verts.new((-61.85, ay1, az1 + 0.04))
        v3t = bm_ct.verts.new((-64.60, ay1, az1 + 0.04))
        bm_ct.faces.new((v0t, v1t, v2t, v3t))
        bm_ct.faces.new((v0b, v3b, v2b, v1b))
        bm_ct.faces.new((v0b, v1b, v1t, v0t))
        bm_ct.faces.new((v2b, v3b, v3t, v2t))
    finalize_bm(bm_cs, "Contexto_Pasillo_Curvo_Conector_Estructura", mats["aluminio_negro"], col, smooth=False)
    obj_ct = finalize_bm(bm_ct, "Contexto_Pasillo_Curvo_Conector_Techo", [mats["techo_aux_blanco"], mats["aluminio_negro"]], col, smooth=True, tile_size=1.2)
    for poly in obj_ct.data.polygons:
        poly.material_index = 0 if poly.normal.z > 0.0 else 1

    # Torre de iluminación alta al Oeste de Carport #1 (019/021_VID08) + cercas de malla ciclón
    create_box(col, "Contexto_Torre_Ilum_Carport_Base", -74.1, -73.1, 22.5, 23.5, Z_ROAD, Z_ROAD + 0.85, mats["gris_guardia"], bevel=0.015)
    create_box(col, "Contexto_Torre_Ilum_Carport_Banda", -74.11, -73.09, 22.49, 23.51, Z_ROAD + 0.25, Z_ROAD + 0.55, mats["amarillo_brocal"])
    build_floodlight_mast(col, "Torre_Iluminacion_Estac_Oeste_Carport", -73.6, 23.0, Z_ROAD + 0.85, 13.8, mats)
    build_metallic_perimeter_fence(col, "Estac_Oeste_Cerca_Apron_N", [(-120.0, 47.0), (-55.6, 47.0)], Z_ROAD, 2.45, mats, post_step=3.4)
    build_metallic_perimeter_fence(col, "Estac_Oeste_Cerca_Guardia_SW", [(-56.0, -4.5), (-56.0, 10.6), (-55.0, 10.6)], Z_ROAD, 2.00, mats, post_step=2.5)

    # Garita de acceso Oeste entre Carport #1 y Ala Guardia (009_VID07, X in [-64.8, -62.0], Y in [-7.8, -5.2])
    create_box(col, "Contexto_Garita_Oeste_Brocal", -65.3, -61.6, -8.2, -4.8, Z_ROAD, Z_ACERA + 0.015, m_yel, bevel=0.01)
    create_box(col, "Contexto_Garita_Oeste_Base", -65.1, -61.8, -8.0, -5.0, Z_ROAD + 0.01, Z_ACERA + 0.02, m_acr)
    create_box(col, "Contexto_Garita_Oeste_Cuerpo", -64.8, -62.0, -7.8, -5.2, Z_ACERA, 1.15, mats["azul_fachada"])
    for gx_b in (-64.8, -62.18):
        for gy_b in (-7.8, -5.38):
            create_box(col, f"Contexto_Garita_Oeste_Poste_{gx_b:.1f}_{gy_b:.1f}", gx_b, gx_b + 0.18, gy_b, gy_b + 0.18, 1.15, 2.35, mats["blanco_columna"])
    create_framed_window_y(col, "Contexto_Garita_Oeste_Vent_S", -64.62, -62.18, -7.74, 1.15, 2.35, 2, mats["aluminio_negro"], mats["vidrio_azul"])
    create_framed_window_y(col, "Contexto_Garita_Oeste_Vent_N", -64.62, -62.18, -5.26, 1.15, 2.35, 2, mats["aluminio_negro"], mats["vidrio_azul"])
    create_framed_window_x(col, "Contexto_Garita_Oeste_Vent_E", -62.06, -7.62, -5.38, 1.15, 2.35, 2, mats["aluminio_negro"], mats["vidrio_azul"])
    create_framed_window_x(col, "Contexto_Garita_Oeste_Vent_O", -64.74, -7.62, -5.38, 1.15, 2.35, 2, mats["aluminio_negro"], mats["vidrio_azul"])
    create_box(col, "Contexto_Garita_Oeste_Techo", -65.2, -61.6, -8.2, -4.8, 2.35, 2.58, mats["blanco_columna"], bevel=0.01)
    create_box(col, "Contexto_Garita_Oeste_Techo_Top", -65.18, -61.62, -8.18, -4.82, 2.58, 2.66, mats["impermeable_techo_rojo"])
    create_box(col, "Contexto_Garita_Oeste_Poste_Paso", -58.55, -58.43, -6.56, -6.44, Z_ROAD, 1.15, mats["aluminio_negro"])
    bm_cono = bmesh.new()
    add_cyl_bm(bm_cono, Vector((-61.5, -7.8, Z_ROAD)), Vector((-61.5, -7.8, Z_ROAD + 0.52)), 0.16, r1=0.04, segs=12)
    finalize_bm(bm_cono, "Contexto_Garita_Oeste_Cono", mats["naranja_vial"], col, smooth=True)

    # Recinto Sur de Equipos GSE (012_VID07, X in [-95.5, -65.2], Y in [-13.0, -1.5]): cerca, furgoneta, cisterna, 2 escaleras y carros
    build_metallic_perimeter_fence(
        col, "Estac_Oeste_Cerca_GSE_Sur",
        [(-95.5, -13.0), (-86.0, -10.5), (-65.2, -10.5), (-65.2, -5.0)],
        Z_ROAD, 2.00, mats, post_step=3.2,
    )
    # Furgoneta blanca aeropuerto
    create_box(col, "Contexto_GSE_Sur_Furgoneta_Cuerpo", -71.5, -69.6, -8.5, -3.5, Z_ROAD + 0.25, 2.05, mats["blanco_columna"], bevel=0.04)
    create_box(col, "Contexto_GSE_Sur_Furgoneta_Vidrios", -71.52, -69.58, -7.8, -4.0, 1.15, 1.65, mats["vidrio_oscuro"])
    create_cylinder(col, "Contexto_GSE_Sur_Furgoneta_Baliza", -70.55, -4.2, 2.05, 2.18, 0.08, mats["naranja_vial"], segs=12)
    # Cisterna horizontal de agua/combustible
    bm_tnk = bmesh.new()
    add_cyl_bm(bm_tnk, Vector((-75.35, -8.0, 1.10)), Vector((-75.35, -2.8, 1.10)), 0.85, segs=20)
    bmesh.ops.create_cube(bm_tnk, size=1.0, matrix=Matrix.Translation((-75.35, -5.4, 0.35)) @ Matrix.Diagonal((1.95, 5.4, 0.22, 1.0)))
    finalize_bm(bm_tnk, "Contexto_GSE_Sur_Cisterna", mats["blanco_columna"], col, smooth=True)
    # 2 Escaleras móviles de embarque de aeronaves
    for idx_es, ex_s in enumerate((-81.5, -85.0), start=1):
        bm_es = bmesh.new()
        bmesh.ops.create_cube(bm_es, size=1.0, matrix=Matrix.Translation((ex_s, -6.2, 0.22)) @ Matrix.Diagonal((1.65, 6.2, 0.24, 1.0)))
        bmesh.ops.create_cube(bm_es, size=1.0, matrix=Matrix.Translation((ex_s, -3.7, 2.95)) @ Matrix.Diagonal((1.55, 1.4, 0.16, 1.0)))
        _add_rect_bar_bm(bm_es, Vector((ex_s - 0.72, -9.1, 0.30)), Vector((ex_s - 0.72, -4.3, 2.95)), 0.16, 0.22)
        _add_rect_bar_bm(bm_es, Vector((ex_s + 0.72, -9.1, 0.30)), Vector((ex_s + 0.72, -4.3, 2.95)), 0.16, 0.22)
        _add_rect_bar_bm(bm_es, Vector((ex_s - 0.72, -9.1, 1.15)), Vector((ex_s - 0.72, -4.3, 3.85)), 0.04, 0.04)
        _add_rect_bar_bm(bm_es, Vector((ex_s + 0.72, -9.1, 1.15)), Vector((ex_s + 0.72, -4.3, 3.85)), 0.04, 0.04)
        finalize_bm(bm_es, f"Contexto_GSE_Sur_Escalera_{idx_es:02d}", mats["blanco_columna"], col, smooth=False)
    # 2 Carros cubiertos de equipaje
    for idx_bg, bx_g in enumerate((-89.5, -93.0), start=1):
        create_box(col, f"Contexto_GSE_Sur_Carro_{idx_bg:02d}_Base", bx_g - 0.90, bx_g + 0.90, -9.2, -4.6, Z_ROAD + 0.22, 1.55, mats["gris_industrial"])
        create_box(col, f"Contexto_GSE_Sur_Carro_{idx_bg:02d}_Techo", bx_g - 0.95, bx_g + 0.95, -9.3, -4.5, 1.55, 1.72, mats["blanco_columna"], bevel=0.02)

    # Fila Norte de camiones de servicio y remolcadores entre Carport #1 y #2 (021_VID08 + Google z=20)
    for idx_tr, (tx, ty0, ty1, th_t, m_t) in enumerate((
        (-93.5, 34.0, 42.5, 2.95, mats["blanco_columna"]),
        (-90.2, 32.0, 40.5, 3.15, mats["blanco_columna"]),
        (-87.0, 32.5, 41.0, 2.65, mats["blanco_columna"]),
        (-83.5, 32.0, 41.5, 3.05, mats["gris_industrial"]),
        (-80.0, 32.5, 40.0, 2.85, mats["blanco_columna"]),
        (-76.8, 33.0, 39.5, 2.15, mats["gris_guardia"]),
    ), start=1):
        create_box(col, f"Contexto_GSE_Norte_Vehiculo_{idx_tr:02d}_Caja", tx - 1.05, tx + 1.05, ty0 + 1.8, ty1, Z_ROAD + 0.35, th_t, m_t, bevel=0.04)
        create_box(col, f"Contexto_GSE_Norte_Vehiculo_{idx_tr:02d}_Cabina", tx - 1.00, tx + 1.00, ty0, ty0 + 1.75, Z_ROAD + 0.35, min(2.35, th_t), mats["blanco_columna"], bevel=0.04)
        create_box(col, f"Contexto_GSE_Norte_Vehiculo_{idx_tr:02d}_Parabrisa", tx - 0.90, tx + 0.90, ty0 - 0.02, ty0 + 0.45, 1.35, 2.05, mats["vidrio_oscuro"])

    # Galpones auxiliares al Oeste de Carport #2 + segunda torre de iluminación Oeste (Google z=20)
    create_box(col, "Contexto_Galpon_Aux_Oeste_01", -124.5, -115.8, 20.5, 36.0, Z_ROAD, 3.80, m_wall, face_mats={"+Z": mats["impermeable_techo"]}, bevel=0.02)
    create_box(col, "Contexto_Galpon_Aux_Oeste_02", -124.5, -118.2, 38.0, 46.8, Z_ROAD, 3.50, m_wall, face_mats={"+Z": mats["impermeable_techo"]}, bevel=0.02)
    create_box(col, "Contexto_Torre_Ilum_Carport2_Base", -106.3, -105.3, 36.3, 37.3, Z_ROAD, Z_ROAD + 0.85, mats["gris_guardia"], bevel=0.015)
    create_box(col, "Contexto_Torre_Ilum_Carport2_Banda", -106.31, -105.29, 36.29, 37.31, Z_ROAD + 0.25, Z_ROAD + 0.55, mats["amarillo_brocal"])
    build_floodlight_mast(col, "Torre_Iluminacion_Estac_Oeste_Carport2", -105.8, 36.8, Z_ROAD + 0.85, 13.8, mats)

    # 8E. Patio Este, Vía de Acceso, Casilla Azul + Porche Curvo y Portón Blanco de Acceso Restringido (VID01/VID09 + Google z=20)
    east_gate_road_pts = [(58.0, -23.0), (66.0, -19.5), (73.0, -13.0), (77.5, -2.0), (79.5, 16.0), (79.5, 42.0)]
    build_road_ribbon("Estac_Este_Via_Porton", east_gate_road_pts, half_w=4.6, z_top=Z_ROAD - 0.001, mat=m_pat)
    east_yard_poly = [
        (31.0, -2.0), (49.0, -6.8), (62.8, -13.5), (72.5, -9.5),
        (76.2, 4.0), (76.2, 37.5), (38.5, 37.5), (38.5, 26.5), (32.5, 20.0), (31.0, 15.5),
    ]
    create_extruded_poly(col, "Estac_Este_Patio_Cesped", east_yard_poly, Z_ROAD - 0.04, Z_ROAD + 0.01, m_grs, m_grs, tile_size=3.5)
    create_box(col, "Estac_Este_Plataforma_Norte", 29.2, 84.0, 37.5, 46.5, Z_ROAD - 0.04, Z_APRON, m_pat, tile_size=4.0)
    build_curb_polyline_strip(col, "Estac_Este_Muro_Contencion_Sur", [(34.0, -3.0), (49.0, -7.2), (62.8, -13.8)], 0.30, Z_ROAD, Z_ACERA + 0.35, m_pat)

    # Casilla Azul + Porche Metálico Curvo (163/164/166_VID01, centro en (66.5, -13.5), rot -24°)
    rot_cas = Matrix.Translation((66.5, -13.5, Z_ROAD)) @ Euler((0.0, 0.0, math.radians(-24.0)), "XYZ").to_matrix().to_4x4()
    bm_cp_pad = bmesh.new()
    bmesh.ops.create_cube(bm_cp_pad, size=1.0, matrix=rot_cas @ Matrix.Translation((0.0, 0.0, 0.07)) @ Matrix.Diagonal((7.6, 5.2, 0.14, 1.0)))
    finalize_bm(bm_cp_pad, "Contexto_Casilla_Porton_Este_Base", m_acr, col, smooth=False, tile_size=1.5)

    bm_cp_blue = bmesh.new()
    bmesh.ops.create_cube(bm_cp_blue, size=1.0, matrix=rot_cas @ Matrix.Translation((0.0, 0.0, 1.38)) @ Matrix.Diagonal((6.4, 4.2, 2.48, 1.0)))
    finalize_bm(bm_cp_blue, "Contexto_Casilla_Porton_Este_Cuerpo", mats["azul_fachada"], col, smooth=False, tile_size=1.2)

    bm_cp_win = bmesh.new()
    bmesh.ops.create_cube(bm_cp_win, size=1.0, matrix=rot_cas @ Matrix.Translation((0.4, -2.11, 1.65)) @ Matrix.Diagonal((2.8, 0.04, 1.05, 1.0)))
    bmesh.ops.create_cube(bm_cp_win, size=1.0, matrix=rot_cas @ Matrix.Translation((3.21, 0.0, 1.65)) @ Matrix.Diagonal((0.04, 2.2, 1.05, 1.0)))
    finalize_bm(bm_cp_win, "Contexto_Casilla_Porton_Este_Ventanas", mats["vidrio_oscuro"], col, smooth=False)

    bm_cp_wht = bmesh.new()
    bmesh.ops.create_cube(bm_cp_wht, size=1.0, matrix=rot_cas @ Matrix.Translation((0.0, 0.0, 2.77)) @ Matrix.Diagonal((7.3, 5.1, 0.30, 1.0)))
    bmesh.ops.create_cube(bm_cp_wht, size=1.0, matrix=rot_cas @ Matrix.Translation((-3.22, 0.0, 1.65)) @ Matrix.Diagonal((0.05, 1.30, 0.72, 1.0)))
    bmesh.ops.create_cube(bm_cp_wht, size=1.0, matrix=rot_cas @ Matrix.Translation((0.6, 0.4, 3.09)) @ Matrix.Diagonal((1.1, 0.8, 0.35, 1.0)))
    finalize_bm(bm_cp_wht, "Contexto_Casilla_Porton_Este_Techo", mats["blanco_columna"], col, smooth=False)

    # Porche metálico curvo adosado en lado SE (+X/-Y local)
    bm_pr_st = bmesh.new()
    bm_pr_rf = bmesh.new()
    for py_p in (-2.0, 0.0, 2.0):
        p_bot = rot_cas @ Vector((6.6, py_p, 0.14))
        p_top = rot_cas @ Vector((6.6, py_p, 2.28))
        _add_rect_bar_bm(bm_pr_st, p_bot, p_top, 0.08, 0.08)
    for k_a in range(10):
        f0, f1 = k_a / 10.0, (k_a + 1) / 10.0
        lx0 = 3.2 + f0 * 3.6
        lx1 = 3.2 + f1 * 3.6
        lz0 = 2.28 + 0.36 * (1.0 - ((f0 - 0.5) * 2.0) ** 2)
        lz1 = 2.28 + 0.36 * (1.0 - ((f1 - 0.5) * 2.0) ** 2)
        va0 = rot_cas @ Vector((lx0, -2.3, lz0))
        va1 = rot_cas @ Vector((lx1, -2.3, lz1))
        va2 = rot_cas @ Vector((lx1, 2.3, lz1))
        va3 = rot_cas @ Vector((lx0, 2.3, lz0))
        vb0 = rot_cas @ Vector((lx0, -2.3, lz0 + 0.04))
        vb1 = rot_cas @ Vector((lx1, -2.3, lz1 + 0.04))
        vb2 = rot_cas @ Vector((lx1, 2.3, lz1 + 0.04))
        vb3 = rot_cas @ Vector((lx0, 2.3, lz0 + 0.04))
        v_a = [bm_pr_rf.verts.new(p) for p in (va0, va1, va2, va3)]
        v_b = [bm_pr_rf.verts.new(p) for p in (vb0, vb1, vb2, vb3)]
        bm_pr_rf.faces.new((v_b[0], v_b[1], v_b[2], v_b[3]))
        bm_pr_rf.faces.new((v_a[0], v_a[3], v_a[2], v_a[1]))
    finalize_bm(bm_pr_st, "Contexto_Casilla_Porton_Este_Porche_Postes", mats["blanco_columna"], col, smooth=False)
    finalize_bm(bm_pr_rf, "Contexto_Casilla_Porton_Este_Porche", mats["techo_corrugado_gris"], col, smooth=True)

    # Portón Blanco de Acceso Restringido con Letrero Amarillo (046/048_VID09 + 166_VID01, entre (61.8,-24.6) y (68.6,-18.2))
    gp0 = Vector((61.8, -24.6, Z_ROAD))
    gp1 = Vector((68.6, -18.2, Z_ROAD))
    gp_dir = (gp1 - gp0).normalized()
    gp_len = (gp1 - gp0).length
    gp_ang = math.atan2(gp_dir.y, gp_dir.x)
    rot_gt = Matrix.Translation(gp0) @ Euler((0.0, 0.0, gp_ang), "XYZ").to_matrix().to_4x4()
    bm_gt_yel = bmesh.new()
    bmesh.ops.create_cube(bm_gt_yel, size=1.0, matrix=rot_gt @ Matrix.Translation((0.5 * gp_len, 0.0, 0.04)) @ Matrix.Diagonal((gp_len + 0.4, 0.45, 0.08, 1.0)))
    bm_gt_yel.verts.ensure_lookup_table()
    # Letrero amarillo centrado en el portón (2.20 x 1.15 m, Z = 0.95..2.10)
    bmesh.ops.create_cube(bm_gt_yel, size=1.0, matrix=rot_gt @ Matrix.Translation((0.5 * gp_len, 0.0, 1.52)) @ Matrix.Diagonal((2.20, 0.06, 1.15, 1.0)))
    finalize_bm(bm_gt_yel, "Contexto_Porton_Acceso_Este_Letrero", m_yel, col, smooth=False)

    bm_gt_wht = bmesh.new()
    for gf in (0.0, 0.25, 0.50, 0.75, 1.0):
        gx_l = gf * gp_len
        p_b = rot_gt @ Vector((gx_l, 0.0, 0.08))
        p_t = rot_gt @ Vector((gx_l, 0.0, 4.20))
        add_cyl_bm(bm_gt_wht, p_b, p_t, 0.075, segs=12)
    add_cyl_bm(bm_gt_wht, rot_gt @ Vector((0.0, 0.0, 4.05)), rot_gt @ Vector((gp_len, 0.0, 4.05)), 0.070, segs=12)
    for rz_g in (0.14, 1.25, 2.45):
        add_cyl_bm(bm_gt_wht, rot_gt @ Vector((0.08, 0.0, rz_g)), rot_gt @ Vector((gp_len - 0.08, 0.0, rz_g)), 0.032, segs=8)
    n_bars_g = int(gp_len / 0.22)
    for kb in range(1, n_bars_g):
        bx_g = kb * (gp_len / n_bars_g)
        add_cyl_bm(bm_gt_wht, rot_gt @ Vector((bx_g, 0.0, 0.14)), rot_gt @ Vector((bx_g, 0.0, 2.45)), 0.016, segs=6)
    finalize_bm(bm_gt_wht, "Contexto_Porton_Acceso_Este_Marco", mats["blanco_columna"], col, smooth=True)

    # Cercas perimetrales del Patio Este y casetas auxiliares Norte (Google z=20 + 166_VID01)
    build_metallic_perimeter_fence(
        col, "Estac_Este_Cerca_Patio_S",
        [(32.5, -2.5), (48.5, -7.0), (62.8, -13.6)],
        Z_ROAD, 2.20, mats, post_step=3.2,
    )
    build_metallic_perimeter_fence(
        col, "Estac_Este_Cerca_Patio_EN",
        [(70.2, -11.5), (76.2, 4.0), (76.2, 37.5), (38.5, 37.5), (29.2, 37.5)],
        Z_ROAD, 2.20, mats, post_step=3.5,
    )
    build_metallic_perimeter_fence(
        col, "Estac_Este_Cerca_Porton_SE",
        [(61.8, -24.6), (54.0, -41.5)],
        Z_ROAD, 2.20, mats, post_step=3.2,
    )
    create_box(col, "Contexto_Patio_Este_Caseta_N", 39.5, 45.5, 31.0, 36.8, Z_ROAD, 3.20, m_wall, face_mats={"+Z": m_cg}, bevel=0.02)
    create_box(col, "Contexto_Patio_Este_Deposito_N", 46.5, 53.5, 32.5, 36.8, Z_ROAD, 2.85, m_wall, face_mats={"+Z": mats["impermeable_techo"]}, bevel=0.02)

    # 8D. Aeronave Ejecutiva Citation II en Plataforma Airside (donde aparece en la ortofoto satelital)
    if tpl_citation is not None:
        spawn_instance(
            "Airside_Aeronave_Citation_II",
            tpl_citation,
            col,
            pos=(-18.0, 64.0, Z_APRON),
            rot_deg=(0.0, 0.0, 90.0),
            scale=1.0,
        )


def build_vehiculos_estacionamiento(
    car_variants: list[tuple[str, tuple, float]],
) -> None:
    """
    Crea la colección conmutable `06b_Ext_Vehiculos_Estacionamiento` con ~26 vehículos 3D PBR reales
    distribuidos en los puestos del Estacionamiento Este (bajo palmas Bismarckia y extremo derecho IUAC,
    dejando 100% libre el acceso IUAC X in [-6, +15] para Cam_02) y en los Lotes Oeste-Sur.
    """
    col = make_col("06b_Ext_Vehiculos_Estacionamiento")
    # (x, y, rot_z_deg, variant_index) — coches alineados a los puestos exactos de Google z=20
    # Nota: car_suv y car_sedan tienen su eje longitudinal a lo largo de Y (rot_z=0 -> frente hacia +Y / edificio)
    placements: list[tuple[float, float, float, int]] = [
        # Extremo derecho fila frontal IUAC (X >= 16.4 -> 100% fuera del encuadre de Cam_02)
        (16.4, -6.1, 0.0, 0),
        (19.2, -6.1, 180.0, 1),
        (24.8, -6.1, 0.0, 2),
        (27.6, -6.1, 0.0, 3),
        # Bahía Norte Isla Bismarckia Este (Y ~ -20.6, replicando vehículos reales de 11.46.05 PM y Google z=20)
        (16.6, -20.6, 180.0, 4),
        (22.1, -20.6, 180.0, 0),
        (24.9, -20.6, 180.0, 5),
        (30.4, -20.6, 0.0, 1),
        (35.9, -20.6, 180.0, 2),
        (44.1, -20.6, 180.0, 3),
        # Bahía Sur Isla Bismarckia Este (Y ~ -32.4, replicando grupo de autos en Google z=20)
        (19.4, -32.4, 0.0, 5),
        (22.1, -32.4, 0.0, 3),
        (27.6, -32.4, 0.0, 0),
        (33.1, -32.4, 180.0, 4),
        (38.6, -32.4, 0.0, 1),
        # Sub-lote Norte-Oeste (Fila NO-1 y Espina NO-2 60°)
        (-81.6, -28.0, 0.0, 2),
        (-73.3, -28.0, 0.0, 0),
        (-56.7, -28.0, 180.0, 4),
        (-65.5, -37.2, -30.0, 1),
        (-57.6, -42.0, 150.0, 5),
        # Lote Principal Sur-Oeste (Fila SO-1, Espinas SO-2/SO-3/SO-4 y grupo real en X=-40..-30, Y=-119)
        (-79.5, -61.2, 8.0, 3),
        (-60.0, -61.2, 8.0, 0),
        (-40.5, -61.2, 8.0, 2),
        (-59.0, -72.0, -30.0, 4),
        (-48.0, -77.0, 150.0, 1),
        (-68.0, -87.5, -30.0, 5),
        (-36.5, -119.5, 0.0, 3),
        (-33.5, -119.5, 0.0, 0),
        (-30.5, -119.5, 0.0, 4),
        # Vehículos estacionados bajo Carport Oeste #1 (014/019_VID08, transversales)
        (-68.1, 20.0, 90.0, 1),
        (-68.1, 22.8, 90.0, 2),
        (-68.1, 29.0, 90.0, 0),
        (-68.1, 35.8, -90.0, 4),
        (-68.1, 42.2, 90.0, 3),
        # Vehículos estacionados bajo Carport Oeste #2
        (-111.1, 14.5, 90.0, 0),
        (-111.1, 22.0, -90.0, 5),
        (-111.1, 31.5, 90.0, 1),
        (-111.1, 39.0, 90.0, 2),
        # Pickup blanca junto a fila GSE Norte (021_VID08) + autos en Patio Este junto a cerca Sur (166_VID01 + Google z=20)
        (-76.5, 29.0, 15.0, 0),
        (44.5, -2.2, 74.0, 1),
        (48.5, -3.3, 74.0, 0),
        (52.5, -4.4, 74.0, 0),
        (56.5, -5.5, 74.0, 2),
    ]
    n_vars = len(car_variants)
    for idx, (cx, cy, rdeg, vidx) in enumerate(placements, start=1):
        vtag, tpl_car, sc_car = car_variants[vidx % n_vars]
        spawn_instance(
            f"Estac_Vehiculo_{idx:02d}_{vtag}",
            tpl_car,
            col,
            pos=(cx, cy, Z_ROAD),
            rot_deg=(0.0, 0.0, rdeg),
            scale=sc_car,
        )


def build_sector_6_vialidad_y_entorno(
    mats: dict[str, bpy.types.Material],
    tpls: dict[str, tuple],
) -> None:
    col = make_col("06_Ext_Vialidad_y_Entorno")
    m_grs = mats["cesped"]
    m_acr = mats["acera"]
    m_cnc = mats["concreto_ext"]
    m_yel = mats["amarillo_brocal"]
    m_wht = mats["pintura_blanca_vial"]
    m_yw = mats["pintura_amarilla_vial"]
    m_red = mats["rojo_baer"]
    m_blk = mats["aluminio_negro"]
    m_vgr = mats["vidrio_verde_guardia"]

    tpl_palm_a = tpls["palm_a"]
    tpl_tree_a = tpls["tree_a"]
    tpl_shrub = tpls["shrub"]
    tpl_shrub_red = tpls["shrub_red"]
    tpl_bench = tpls.get("bench")
    tpl_fan_silver = tpls.get("bismarckia_silver_vars", tpls["fan_palm_silver"])
    tpl_fan_green = tpls.get("bismarckia_green", tpls["fan_palm_green"])
    tpl_calathea_red = tpls.get("calathea_red")
    tpl_grass_tuft = tpls.get("grass_tuft")

    palm_a_h = max(0.5, float(tpl_palm_a[2].z - tpl_palm_a[1].z))
    tree_a_h = max(0.5, float(tpl_tree_a[2].z - tpl_tree_a[1].z))

    # 1. Estacionamiento completo trazado 1:1 sobre Google Satellite z=20 + terreno satelital SVBC z=18/z=20
    build_estacionamiento_completo_satelital(col, mats, tpls)

    # 2. Plataforma de Aviación General Airside (Y in [+45.60, +115.0], concreto aeronáutico con demarcación PBR)
    create_box(col, "Entorno_Plataforma_Airside", -95.0, 82.0, 45.60, 115.0, Z_APRON - 0.20, Z_APRON, m_cnc, tile_size=6.0)
    create_box(col, "Airside_Linea_Seguridad_Roja", -55.0, 45.0, 50.20, 50.45, Z_APRON, Z_APRON + 0.005, m_red)
    for idx, px in enumerate((-18.0, 0.0, 18.0), start=1):
        create_box(col, f"Airside_LeadIn_{idx}", px - 0.10, px + 0.10, 56.0, 78.0, Z_APRON, Z_APRON + 0.005, m_yw)
        create_box(col, f"Airside_StopBar_{idx}", px - 2.60, px + 2.60, 58.2, 58.45, Z_APRON, Z_APRON + 0.005, m_yw)
    create_box(col, "Airside_Taxiway_Centerline", -76.0, 68.0, 78.0, 78.28, Z_APRON, Z_APRON + 0.005, m_yw)

    # 3. Acera perimetral inmediata al edificio (Z = Z_ROAD..0.00)
    create_box(col, "Acera_Frontal_IUAC", -6.20, 31.50, -3.20, 0.44, Z_ROAD, Z_ACERA, m_acr, tile_size=2.0)
    create_box(col, "Acera_Frontal_IUAC_Brocal_Der", 14.20, 31.50, -3.38, -3.20, Z_ROAD, Z_ACERA + 0.012, m_yel, bevel=0.01)
    create_box(col, "Acera_Frontal_Guardia", -41.50, -28.00, -2.50, 0.50, Z_ROAD, Z_ACERA, m_acr, tile_size=2.0)
    create_box(col, "Acera_Frontal_Guardia_Brocal", -41.50, -28.00, -2.68, -2.50, Z_ROAD, Z_ACERA + 0.012, m_yel, bevel=0.01)
    create_box(col, "Acera_Acceso_BAER", -16.10, -6.22, -6.20, -3.85, Z_ROAD, Z_ACERA, m_acr, tile_size=2.0)

    # 4. Isla Plaza Central Curva frente a Marquesina BAER (dimensiones satelitales Google z=20: 33.0m x 19.2m + nariz SE hasta Y=-53.2)
    outer_cen = [
        (-34.0, -25.6), (-36.0, -26.4), (-37.0, -28.0), (-37.2, -29.6),
        (-37.2, -41.4), (-36.6, -43.2), (-35.4, -44.3), (-33.8, -44.8),
        (-17.0, -44.8), (-14.2, -45.5), (-11.8, -46.8), (-9.8, -48.8),
        (-8.4, -51.2), (-7.4, -52.8), (-6.0, -53.2), (-4.6, -52.2),
        (-4.2, -50.2), (-4.6, -42.0), (-5.0, -34.0), (-5.4, -28.6),
        (-6.2, -26.8), (-7.4, -25.9), (-8.6, -25.6),
    ]
    inner_cen = [
        (-33.92, -25.88), (-35.80, -26.64), (-36.74, -28.14), (-36.92, -29.65),
        (-36.92, -41.35), (-36.34, -43.04), (-35.22, -44.06), (-33.75, -44.52),
        (-16.95, -44.52), (-14.08, -45.24), (-11.60, -46.58), (-9.56, -48.62),
        (-8.14, -51.06), (-7.18, -52.54), (-6.00, -52.90), (-4.84, -52.00),
        (-4.48, -50.15), (-4.88, -42.00), (-5.28, -34.00), (-5.68, -28.68),
        (-6.44, -27.02), (-7.54, -26.16), (-8.65, -25.88),
    ]
    build_curved_curb_island(col, "Isla_Central", outer_cen, inner_cen, Z_ROAD, Z_ACERA, m_acr, m_yel, tile_size=1.8)

    # 6 paños de césped + nariz verde SE sobre base de acera continua (dejando acera perimetral ~1.4m y caminerías en cruz ++)
    no_grass_pts = [
        (-33.8, -27.0), (-35.1, -27.8), (-35.6, -29.4), (-35.6, -31.4), (-25.8, -31.4), (-25.8, -27.0),
    ]
    create_extruded_poly(col, "Isla_Central_Cesped_NO", no_grass_pts, Z_ACERA - 0.01, Z_ACERA + 0.025, m_grs, m_grs, tile_size=2.2)
    create_box(col, "Isla_Central_Cesped_NC", -24.0, -13.6, -31.4, -27.0, Z_ACERA - 0.01, Z_ACERA + 0.025, m_grs, tile_size=2.2)
    ne_grass_pts = [
        (-11.6, -27.0), (-11.6, -31.4), (-6.7, -31.4), (-6.7, -28.9), (-7.2, -27.6), (-8.5, -27.0),
    ]
    create_extruded_poly(col, "Isla_Central_Cesped_NE", ne_grass_pts, Z_ACERA - 0.01, Z_ACERA + 0.025, m_grs, m_grs, tile_size=2.2)
    so_grass_pts = [
        (-35.6, -33.2), (-35.6, -41.2), (-35.0, -42.6), (-33.6, -43.3), (-25.8, -43.3), (-25.8, -33.2),
    ]
    create_extruded_poly(col, "Isla_Central_Cesped_SO", so_grass_pts, Z_ACERA - 0.01, Z_ACERA + 0.025, m_grs, m_grs, tile_size=2.2)
    create_box(col, "Isla_Central_Cesped_SC", -24.0, -13.6, -43.3, -33.2, Z_ACERA - 0.01, Z_ACERA + 0.025, m_grs, tile_size=2.2)
    se_grass_pts = [
        (-11.6, -33.2), (-11.6, -44.8), (-10.6, -45.6), (-8.5, -48.0),
        (-7.2, -50.6), (-6.2, -51.4), (-5.7, -49.8), (-6.0, -42.0), (-6.4, -33.2),
    ]
    create_extruded_poly(col, "Isla_Central_Cesped_SE", se_grass_pts, Z_ACERA - 0.01, Z_ACERA + 0.025, m_grs, m_grs, tile_size=2.2)

    # 4 Bancas tándem azules 3D REALES en el cuadrante central de la plaza (2 en borde Norte E-O y 2 en borde Oeste SC)
    if tpl_bench is not None:
        bench_h = max(0.2, float(tpl_bench[2].z - tpl_bench[1].z))
        sc_b = 0.96 / bench_h
        spawn_instance("Banca_Tandem_Azul_01", tpl_bench, col, pos=(-21.8, -31.10, Z_ACERA + 0.025), rot_deg=(0.0, 0.0, 0.0), scale=sc_b)
        spawn_instance("Banca_Tandem_Azul_02", tpl_bench, col, pos=(-19.2, -31.10, Z_ACERA + 0.025), rot_deg=(0.0, 0.0, 0.0), scale=sc_b)
        spawn_instance("Banca_Tandem_Azul_03", tpl_bench, col, pos=(-23.2, -35.60, Z_ACERA + 0.025), rot_deg=(0.0, 0.0, 90.0), scale=sc_b)
        spawn_instance("Banca_Tandem_Azul_04", tpl_bench, col, pos=(-23.2, -38.60, Z_ACERA + 0.025), rot_deg=(0.0, 0.0, 90.0), scale=sc_b)
    else:
        build_airport_tandem_bench(col, "Banca_Tandem_Azul_01", -21.8, -31.10, Z_ACERA + 0.025, rot_deg=0.0, mats=mats)
        build_airport_tandem_bench(col, "Banca_Tandem_Azul_02", -19.2, -31.10, Z_ACERA + 0.025, rot_deg=0.0, mats=mats)
        build_airport_tandem_bench(col, "Banca_Tandem_Azul_03", -23.2, -35.60, Z_ACERA + 0.025, rot_deg=90.0, mats=mats)
        build_airport_tandem_bench(col, "Banca_Tandem_Azul_04", -23.2, -38.60, Z_ACERA + 0.025, rot_deg=90.0, mats=mats)
    # Banca baja azul PBR bajo la palma central izquierda
    create_box(col, "Banca_Baja_Azul_Asiento", -17.6, -15.8, -30.95, -30.40, Z_ACERA + 0.36, Z_ACERA + 0.43, mats["azul_banca"], bevel=0.012)
    for bx in (-17.4, -16.0):
        create_box(col, f"Banca_Baja_Pata_{bx:.1f}", bx - 0.04, bx + 0.04, -30.87, -30.47, Z_ACERA + 0.02, Z_ACERA + 0.36, mats["azul_banca"])

    # 2 Luminarias bajas azules en el césped a la derecha del obelisco
    for idx, (lx, ly) in enumerate(((-10.2, -29.4), (-8.6, -29.4)), start=1):
        create_box(col, f"Isla_Luminaria_Azul_{idx}", lx - 0.14, lx + 0.14, ly - 0.14, ly + 0.14, Z_ACERA + 0.02, Z_ACERA + 0.42, mats["azul_banca"], bevel=0.01)

    # Matas ornamentales 3D REALES vinotinto-carmesí flanqueando el Obelisco blanco
    vin_spots = [
        (-16.0, -27.7, 0.92, 15.0), (-15.1, -27.6, 1.02, 75.0), (-14.2, -27.7, 0.85, 140.0),
        (-11.0, -27.7, 0.90, 210.0), (-10.1, -27.6, 0.98, 280.0), (-9.2, -27.7, 0.86, 35.0), (-8.3, -27.7, 0.78, 115.0),
    ]
    for idx, (vx, vy, vsc, vrot) in enumerate(vin_spots, start=1):
        spawn_instance(f"Isla_Cordyline_Vinotinto_{idx:02d}", tpl_shrub_red, col, pos=(vx, vy, Z_ACERA + 0.01), rot_deg=(0.0, 0.0, vrot), scale=(vsc * 0.88, vsc * 0.88, vsc * 0.78))
        if tpl_calathea_red is not None:
            spawn_instance(f"Isla_Cordyline_Detalle_{idx:02d}", tpl_calathea_red, col, pos=(vx + 0.18, vy - 0.25, Z_ACERA + 0.01), rot_deg=(0.0, 0.0, vrot + 45.0), scale=vsc * 1.15)

    # Matas de grama 3D real (grass_bermuda_01) a lo largo de los bordes visibles en primer plano (Cam_01 / Cam_03)
    if tpl_grass_tuft is not None:
        for idx_g, (gx_t, gy_t, grot) in enumerate((
            (-16.5, -42.8, 12.0), (-14.4, -42.8, 65.0), (-9.5, -46.5, 118.0), (-6.8, -49.5, 205.0),
            (3.2, -48.2, 35.0), (5.5, -47.4, 92.0), (8.2, -47.4, 165.0), (-17.5, -28.2, 240.0),
        ), start=1):
            spawn_instance(f"Cesped_3D_Borde_{idx_g:02d}", tpl_grass_tuft, col, pos=(gx_t, gy_t, Z_ACERA + 0.01), rot_deg=(0.0, 0.0, grot), scale=1.65)

    # 5. Barrera Vehicular Principal + Bolardos + Islas + Flechas (ajustadas a la plaza ampliada hasta Y=-53.2)
    build_mechanical_barrier_arm(col, "Barrera", (-4.50, -50.60), (2.40, -51.60), Z_ROAD, Z_ACERA, mats, n_seg=18)
    bm_hose = bmesh.new()
    hose_pts = [
        Vector((-4.80, -50.60, 0.78)),
        Vector((-5.08, -50.68, 0.56)),
        Vector((-5.12, -50.68, 0.24)),
        Vector((-4.84, -50.60, 0.04)),
    ]
    for k in range(len(hose_pts) - 1):
        add_cyl_bm(bm_hose, hose_pts[k], hose_pts[k + 1], 0.018, segs=8)
    finalize_bm(bm_hose, "Barrera_Manguera_Lateral", mats["gris_industrial"], col, smooth=True)

    build_bollard_yellow_black(col, "Bolardo_Central_01", -6.20, -53.80, Z_ROAD, mats, with_stripes=True, hw=0.148, height=1.30)

    isl_sw_out, isl_sw_in = [], []
    cx_sw, cy_sw = -14.6, -52.8
    for i in range(28):
        a = math.radians(360.0 * (i / 28.0))
        isl_sw_out.append((cx_sw + 1.75 * math.cos(a), cy_sw + 1.15 * math.sin(a)))
        isl_sw_in.append((cx_sw + 1.50 * math.cos(a), cy_sw + 0.92 * math.sin(a)))
    build_curved_curb_island(col, "Isla_PrimerPlano_Izq", isl_sw_out, isl_sw_in, Z_ROAD, Z_ACERA, m_acr, m_yel, tile_size=1.8)
    build_bollard_yellow_black(col, "Bolardo_PrimerPlano_Izq", -14.60, -52.30, Z_ACERA, mats, with_stripes=False, hw=0.135, height=1.14)

    isl_se_out = [
        (2.5, -51.0), (2.5, -49.2), (3.8, -47.4), (6.0, -46.8),
        (18.0, -46.8), (18.0, -51.0),
    ]
    isl_se_in = [
        (2.78, -50.72), (2.78, -49.15), (3.98, -47.62), (6.05, -47.08),
        (17.72, -47.08), (17.72, -50.72),
    ]
    build_curved_curb_island(col, "Isla_PrimerPlano_Der", isl_se_out, isl_se_in, Z_ROAD, Z_ACERA, m_grs, m_yel, tile_size=2.2)

    # 6. Flechas blancas direccionales en asfalto (con grano PBR del pavimento)
    build_painted_arrow(col, "Asfalto_Flecha_Y_PrimerPlano", -7.20, -56.20, Z_ROAD + 0.006, m_wht, kind="y_large", scale=1.22)
    build_painted_arrow(col, "Asfalto_Flecha_Y_Trasera", -10.80, -49.60, Z_ROAD + 0.006, m_wht, kind="y_rear", scale=1.05)
    build_painted_arrow(col, "Asfalto_Flecha_Izquierda", -15.50, -46.60, Z_ROAD + 0.006, m_wht, kind="left_slim", scale=1.0)
    build_curved_lane_stripe(
        col,
        "Asfalto_Linea_Borde_Der",
        sample_bezier_quad((-1.2, -56.5), (-2.2, -51.8), (2.6, -47.4), steps=24),
        width=0.09,
        z=Z_ROAD + 0.006,
        mat=m_wht,
    )

    # 7. Caseta de Seguridad GUARDIA (posición satelital exacta Google z=20 al Sur de la plaza ampliada)
    gx0, gx1 = -19.8, -16.4
    gy0, gy1 = -52.2, -48.6
    create_box(col, "Guardia_Caseta_Base_Acera", gx0 - 0.5, gx1 + 0.5, gy0 - 0.5, gy1 + 0.5, Z_ROAD, Z_ACERA, m_acr)
    create_box(col, "Guardia_Caseta_Brocal", gx0 - 0.68, gx1 + 0.68, gy0 - 0.68, gy1 + 0.68, Z_ROAD, Z_ACERA + 0.015, m_yel, bevel=0.01)
    create_box(col, "Guardia_Caseta_Muro_Inf", gx0, gx1, gy0, gy1, Z_ACERA, 1.15, mats["gris_guardia"])
    for cx_c in (gx0, gx1 - 0.24):
        for cy_c in (gy0, gy1 - 0.24):
            create_box(col, f"Guardia_Caseta_Col_{cx_c:.1f}_{cy_c:.1f}", cx_c, cx_c + 0.24, cy_c, cy_c + 0.24, 1.15, 2.52, mats["gris_guardia"])
    create_framed_window_y(col, "Guardia_Caseta_Vent_S", gx0 + 0.24, gx1 - 0.24, gy0 + 0.06, 1.15, 2.52, 2, m_blk, m_vgr)
    create_framed_window_y(col, "Guardia_Caseta_Vent_N", gx0 + 0.24, gx1 - 0.24, gy1 - 0.06, 1.15, 2.52, 2, m_blk, m_vgr)
    create_framed_window_x(col, "Guardia_Caseta_Vent_E", gx1 - 0.06, gy0 + 0.24, gy1 - 0.24, 1.15, 2.52, 2, m_blk, m_vgr)
    create_framed_window_x(col, "Guardia_Caseta_Vent_O", gx0 + 0.06, gy0 + 0.24, gy1 - 0.24, 1.15, 2.52, 2, m_blk, m_vgr)
    create_box(col, "Guardia_Caseta_Techo", gx0 - 0.42, gx1 + 0.42, gy0 - 0.42, gy1 + 0.42, 2.52, 3.06, mats["gris_guardia"], face_mats={"+Z": mats["impermeable_techo"]}, bevel=0.012)
    create_uv_quad(
        col,
        "Guardia_Letrero_Frente_S",
        (
            Vector((gx0 - 0.36, gy0 - 0.43, 2.55)),
            Vector((gx1 + 0.36, gy0 - 0.43, 2.55)),
            Vector((gx1 + 0.36, gy0 - 0.43, 3.03)),
            Vector((gx0 - 0.36, gy0 - 0.43, 3.03)),
        ),
        mats["letrero_guardia_tex"],
    )
    create_uv_quad(
        col,
        "Guardia_Letrero_Frente_E",
        (
            Vector((gx1 + 0.43, gy0 - 0.36, 2.55)),
            Vector((gx1 + 0.43, gy1 + 0.36, 2.55)),
            Vector((gx1 + 0.43, gy1 + 0.36, 3.03)),
            Vector((gx1 + 0.43, gy0 - 0.36, 3.03)),
        ),
        mats["letrero_guardia_tex"],
    )

    # Brazo mecánico de acceso al estacionamiento Oeste-Sur al lado Norte de la caseta GUARDIA
    build_mechanical_barrier_arm(col, "Barrera_Guardia", (-18.0, -48.0), (-18.0, -45.0), Z_ROAD, Z_ACERA, mats, n_seg=12)

    lx0, lx1, ly0, ly1 = -15.8, -14.2, -50.6, -49.2
    create_box(col, "Isla_Lector_Izq_Brocal", lx0 - 0.16, lx1 + 0.16, ly0 - 0.16, ly1 + 0.16, Z_ROAD, Z_ACERA + 0.015, m_yel, bevel=0.01)
    create_box(col, "Isla_Lector_Izq_Acera", lx0, lx1, ly0, ly1, Z_ROAD + 0.02, Z_ACERA + 0.02, m_acr)
    px_l, py_l = -15.0, -49.90
    for k in range(5):
        zm0 = Z_ACERA + 0.02 + k * 0.11
        mat_st = m_yel if k % 2 == 0 else m_blk
        create_box(col, f"Lector_Izq_Base_{k}", px_l - 0.22, px_l + 0.22, py_l - 0.22, py_l + 0.22, zm0, zm0 + 0.11, mat_st)
    create_box(col, "Lector_Izq_Caja_Blanca", px_l - 0.20, px_l + 0.20, py_l - 0.18, py_l + 0.18, Z_ACERA + 0.57, Z_ACERA + 1.48, mats["blanco_columna"], bevel=0.012)
    create_box(col, "Lector_Izq_Pantalla", px_l - 0.12, px_l + 0.12, py_l - 0.19, py_l - 0.17, Z_ACERA + 1.05, Z_ACERA + 1.32, m_blk)

    # 8. Paisajismo Tropical 3D Real (palmas abanico altas y frondosas)
    spawn_bismarckia_palm_3d(col, "Entorno_Palma_IslaCentral", cx=-18.2, cy=-28.4, z0=Z_ACERA, mats=mats, tpl_fan_crown=tpl_fan_green, trunk_h=0.85, crown_h=3.10, seed=11)
    spawn_bismarckia_palm_3d(col, "Entorno_Palma_IslaCentral_Brote", cx=-19.8, cy=-29.2, z0=Z_ACERA, mats=mats, tpl_fan_crown=tpl_fan_green, trunk_h=0.15, crown_h=1.55, seed=17)
    spawn_bismarckia_palm_3d(col, "Entorno_Palma_Bismarckia_Izq", cx=-31.2, cy=-35.0, z0=Z_ACERA, mats=mats, tpl_fan_crown=tpl_fan_silver, trunk_h=2.45, crown_h=3.80, seed=41)
    spawn_instance("Isla_Central_Arbusto_NO", tpl_shrub, col, pos=(-30.5, -28.8, Z_ACERA + 0.02), rot_deg=(0.0, 0.0, 35.0), scale=0.85)

    for idx, (px, py, pz, th, rdeg) in enumerate(((36.5, -6.0, Z_ROAD, 7.2, 40.0),), start=1):
        spawn_instance(f"Entorno_Palma_Ext_{idx:02d}", tpl_palm_a, col, pos=(px, py, pz), rot_deg=(0.0, 0.0, rdeg), scale=th / palm_a_h)

    trees_cfg = [
        (32.5, 15.6, Z_ROAD, 10.6, 20.0),
        (33.3, 14.6, Z_ROAD, 10.2, 155.0),
        (36.8, 15.5, Z_ROAD, 9.4, 260.0),
    ]
    for idx, (tx, ty, tz, th, rdeg) in enumerate(trees_cfg, start=1):
        spawn_instance(f"Entorno_Arbol_{idx:02d}", tpl_tree_a, col, pos=(tx, ty, tz), rot_deg=(0.0, 0.0, rdeg), scale=th / tree_a_h)
    for idx, (cx_d, cy_d, cz_d, sc_d, rd_d) in enumerate((
        (32.2, 15.5, 5.8, (4.6, 4.3, 4.8), 15.0),
        (33.3, 14.8, 5.5, (4.2, 3.9, 4.3), 140.0),
        (31.4, 15.8, 5.5, (3.8, 3.8, 4.0), 255.0),
    ), start=1):
        spawn_instance(f"Entorno_Arbol_Copa_Densa_{idx:02d}", tpl_shrub, col, pos=(cx_d, cy_d, cz_d), rot_deg=(0.0, 0.0, rd_d), scale=sc_d)

    shrubs_cfg = [
        (-21.5, -27.2, Z_ACERA, 0.95, 20.0),
        (-26.8, -32.8, Z_ACERA, 0.85, 95.0),
        (-37.8, -1.35, Z_ACERA, 0.55, 35.0),
        (-35.2, -1.35, Z_ACERA, 0.58, 95.0),
        (-32.8, -1.35, Z_ACERA, 0.55, 145.0),
        (-30.0, -1.35, Z_ACERA, 0.56, 210.0),
    ]
    for idx, (sx, sy, sz, sc, rdeg) in enumerate(shrubs_cfg, start=1):
        spawn_instance(f"Entorno_Arbusto_{idx:02d}", tpl_shrub, col, pos=(sx, sy, sz), rot_deg=(0.0, 0.0, rdeg), scale=(sc, sc, sc * 0.65))

    # 9. Torres de iluminación de aeropuerto + Torretas de telecomunicaciones en azotea
    build_floodlight_mast(col, "Torre_Iluminacion_Izq", -33.5, 36.0, Z_ROAD, 14.5, mats)
    build_floodlight_mast(col, "Torre_Iluminacion_Der", 33.5, -6.0, Z_ROAD, 14.2, mats)
    build_floodlight_mast(col, "Torre_Iluminacion_Airside", 38.0, 56.0, Z_APRON, 15.5, mats)
    build_telecom_mast(col, "Azotea_Torreta_Telecom_PA", -19.3, 0.50, Z_PRETIL_PA_CEN, 4.1, mats, is_lattice=True)
    build_telecom_mast(col, "Azotea_Torreta_Telecom_Guardia", -32.2, 16.5, Z_ROOF_PB, 4.8, mats, is_lattice=True)
    build_telecom_mast(col, "Azotea_Mastil_Pararrayos_Izq", -26.8, 3.8, Z_PRETIL_PA_LAT, 5.2, mats, is_lattice=False)


# =============================================================================
# SECTOR 7: RESPALDO INTERIOR TEMPORAL (CONMUTABLE AL INTEGRAR ESCENAS INTERIORES)
# =============================================================================
def build_sector_7_respaldo_interior_temporal(mats: dict[str, bpy.types.Material]) -> None:
    """
    Cierra visualmente los interiores detrás de los cristales exteriores (sin afectar
    el sistema de coordenadas ni interferir en la futura fusión de escenas interiores).
    Basta ocultar o eliminar esta colección al insertar escena_ala_este_planta_baja.blend (Ala Este — Planta Baja) / Planta Alta.
    """
    col = make_col("07_Respaldo_Interior_Temporal")
    m_dark = mats["negro_interior"]
    m_twr_in = mats["gris_interior_twr"]
    m_scr = mats["pantalla_radar"]

    # 1. Respaldo oscuro detrás de loggia IUAC, Acceso BAER, Ala Guardia y Portones Airside
    create_box(col, "Tmp_Respaldo_Loggia_IUAC", 3.50, 13.50, 2.20, 2.40, 0.00, 3.00, m_dark)
    create_box(col, "Tmp_Respaldo_Acceso_BAER", -15.40, -7.00, 0.20, 0.40, 0.00, 3.00, m_dark)
    create_box(col, "Tmp_Respaldo_Ala_Guardia", -39.40, -29.20, 2.40, 2.60, 0.00, 3.00, m_dark)
    create_box(col, "Tmp_Respaldo_Ala_Guardia_Ext", -51.80, -40.60, 13.00, 13.20, 0.00, 3.00, m_dark)
    create_box(col, "Tmp_Respaldo_Airside", -26.00, 28.00, 42.80, 43.00, 0.00, 3.00, m_dark)

    # 3. Respaldo interior detrás de los 3 ventanales de Planta Alta (Alfa, Pasillo, Bravo)
    create_box(col, "Tmp_Respaldo_PA_Central", -19.50, -6.80, -0.80, -0.60, 4.45, 7.80, m_dark)
    create_box(col, "Tmp_Respaldo_PA_Airside", -19.80, -6.20, 28.60, 28.80, 4.45, 7.80, m_dark)

    # 4. Mobiliario técnico ATC dentro de la Cabina TWR (Y desplazado +11.50 m en +Y)
    z_f = Z_P3_PASARELA + 0.08
    create_box(col, "Tmp_TWR_Consola_Principal", -4.70, -1.40, 32.00, 33.00, z_f, z_f + 0.82, m_twr_in)
    create_box(col, "Tmp_TWR_Consola_Ala_O", -4.70, -4.00, 31.20, 32.00, z_f, z_f + 0.82, m_twr_in)
    create_box(col, "Tmp_TWR_Consola_Ala_E", -2.10, -1.40, 31.20, 32.00, z_f, z_f + 0.82, m_twr_in)
    create_box(col, "Tmp_TWR_Bahia_Tiras", -3.70, -2.40, 32.15, 32.50, z_f + 0.82, z_f + 0.90, mats["acera"])
    for idx, mx in enumerate((-4.20, -3.05, -1.90), start=1):
        create_box(col, f"Tmp_TWR_Monitor_{idx}", mx - 0.30, mx + 0.30, 32.62, 32.72, z_f + 0.84, z_f + 1.24, mats["aluminio_negro"])
        create_box(col, f"Tmp_TWR_Pantalla_{idx}", mx - 0.27, mx + 0.27, 32.60, 32.62, z_f + 0.87, z_f + 1.21, m_scr)
    for idx, sx in enumerate((-3.75, -2.35), start=1):
        create_cylinder(col, f"Tmp_TWR_Silla_Base_{idx}", sx, 31.60, z_f, z_f + 0.46, 0.24, mats["aluminio_negro"], segs=12)
        create_box(col, f"Tmp_TWR_Silla_Resp_{idx}", sx - 0.24, sx + 0.24, 31.36, 31.44, z_f + 0.46, z_f + 1.08, mats["aluminio_negro"])


# =============================================================================
# SECTOR 8: ILUMINACIÓN DIURNA HDRI + 8 CÁMARAS 360° + CYCLES
# =============================================================================
def add_camera(
    col: bpy.types.Collection,
    name: str,
    loc: tuple[float, float, float],
    target: tuple[float, float, float],
    lens: float = 28.0,
    ortho_scale: float | None = None,
) -> bpy.types.Object:
    cd = bpy.data.cameras.new(name)
    cd.clip_start = 0.08
    cd.clip_end = 1800.0
    if ortho_scale is not None:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho_scale
    else:
        cd.type = "PERSP"
        cd.lens = lens
    co = bpy.data.objects.new(name, cd)
    co.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    if abs(direction.x) < 1e-4 and abs(direction.y) < 1e-4:
        co.rotation_euler = (0.0, 0.0, 0.0)
    else:
        co.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(co)
    return co


def build_lighting_and_cameras() -> None:
    col = make_col("08_Iluminacion_y_Camaras_360")
    scene = bpy.context.scene

    # World Diurno Realista con HDRI 2K fotográfico (kloofendal_48d_partly_cloudy_puresky_2k.exr, espacio Linear)
    assert HDRI_PATH.exists(), f"Falta HDRI 2K: {HDRI_PATH}"
    world = bpy.data.worlds.new("World_Fachada_SVBC_Dia")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out_w = nt.nodes.new("ShaderNodeOutputWorld")

    tc_w = nt.nodes.new("ShaderNodeTexCoord")
    mp_w = nt.nodes.new("ShaderNodeMapping")
    mp_w.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(35.0))
    nt.links.new(tc_w.outputs["Generated"], mp_w.inputs["Vector"])

    env_w = nt.nodes.new("ShaderNodeTexEnvironment")
    hdri_img = bpy.data.images.load(str(HDRI_PATH.resolve()), check_existing=True)
    hdri_img.colorspace_settings.name = "Linear"
    env_w.image = hdri_img
    nt.links.new(mp_w.outputs["Vector"], env_w.inputs["Vector"])

    hsv_w = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_w.inputs["Saturation"].default_value = 1.10
    hsv_w.inputs["Value"].default_value = 1.00
    nt.links.new(env_w.outputs["Color"], hsv_w.inputs["Color"])

    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.inputs["Strength"].default_value = 1.15
    nt.links.new(hsv_w.outputs["Color"], bg_cam.inputs["Color"])

    bg_diff = nt.nodes.new("ShaderNodeBackground")
    bg_diff.inputs["Strength"].default_value = 0.78
    nt.links.new(hsv_w.outputs["Color"], bg_diff.inputs["Color"])

    lp_w = nt.nodes.new("ShaderNodeLightPath")
    math_vis = nt.nodes.new("ShaderNodeMath")
    math_vis.operation = "MAXIMUM"
    nt.links.new(lp_w.outputs["Is Camera Ray"], math_vis.inputs[0])
    nt.links.new(lp_w.outputs["Is Glossy Ray"], math_vis.inputs[1])

    mix_bg = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(math_vis.outputs["Value"], mix_bg.inputs["Fac"])
    nt.links.new(bg_diff.outputs["Background"], mix_bg.inputs[1])
    nt.links.new(bg_cam.outputs["Background"], mix_bg.inputs[2])
    nt.links.new(mix_bg.outputs["Shader"], out_w.inputs["Surface"])

    # Sol principal diurno tropical de tarde (sombras nítidas calibradas con HDRI real)
    sun_d = bpy.data.lights.new("Sun_SVBC_Key", type="SUN")
    sun_d.energy = 3.6
    sun_d.angle = math.radians(0.85)
    sun_d.color = (1.0, 0.97, 0.92)
    sun_o = bpy.data.objects.new("Sun_SVBC_Key", sun_d)
    sun_o.rotation_euler = (math.radians(44.0), math.radians(16.0), math.radians(-28.0))
    col.objects.link(sun_o)

    # Luces suaves mínimas de rebote bajo Marquesina BAER y Loggia IUAC (conservando sombra diurna natural realista)
    for lname, lx, ly, lz, energy, sx, sy in (
        ("Fill_Marquesina_BAER_1", -11.15, -18.50, 3.32, 35.0, 7.0, 7.0),
        ("Fill_Marquesina_BAER_2", -11.15, -9.50, 3.32, 35.0, 7.0, 7.0),
        ("Fill_Loggia_IUAC", 8.60, 0.25, 2.75, 45.0, 6.5, 1.0),
    ):
        ld = bpy.data.lights.new(lname, type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        ld.energy = energy
        ld.color = (0.97, 0.98, 1.0)
        lo = bpy.data.objects.new(lname, ld)
        lo.location = (lx, ly, lz)
        col.objects.link(lo)

    # Luz interior difusa en Cabina TWR para iluminar suavemente el plafón blanco alrededor de los 6 paneles LED (render_torre_top.png)
    ltwr_d = bpy.data.lights.new("Fill_Cabina_TWR_Interior", type="POINT")
    ltwr_d.energy = 240.0
    ltwr_d.shadow_soft_size = 1.25
    ltwr_d.color = (1.0, 0.98, 0.94)
    ltwr_o = bpy.data.objects.new("Fill_Cabina_TWR_Interior", ltwr_d)
    ltwr_o.location = (-3.05, 30.30, Z_P3_PASARELA + 1.95)
    col.objects.link(ltwr_o)

    # 12 Cámaras de presentación y verificación 360° + estacionamiento satelital completo
    cam_defs = [
        ("Cam_01_Frente_Hero_Propuesta", (-8.5, -58.2, 1.78), (-9.8, -4.0, 4.45), 22.0, None),
        ("Cam_02_Acceso_IUAC_Detalle", (8.60, -7.65, 1.72), (8.60, 0.00, 2.48), 25.6, None),
        ("Cam_03_Portico_BAER_y_Torre", (-1.6, -40.0, 2.25), (-6.2, -4.0, 5.15), 23.0, None),
        ("Cam_04_Aerea_34_Noreste_IUAC", (58.0, -34.0, 28.0), (4.0, 10.0, 4.5), 28.0, None),
        ("Cam_05_Aerea_34_Sureste_Guardia", (-68.0, -38.0, 26.0), (-12.0, 10.0, 4.5), 28.0, None),
        ("Cam_06_Airside_Plataforma_34", (-16.0, 88.0, 14.5), (-2.0, 28.0, 5.5), 28.0, None),
        ("Cam_07_Detalle_Cabina_TWR_Mirador", (-6.02, 22.63, 13.70), (-2.80, 30.00, 14.95), 21.8, None),
        ("Cam_08_Planta_Cenital_Ortho_360", (-5.12, 10.22, 95.0), (-5.12, 10.22, 0.0), 35.0, 118.0),
        ("Cam_09_Aerea_Estacionamiento_Completo", (-52.0, -162.0, 48.0), (-16.0, -38.0, 2.0), 24.0, None),
        ("Cam_10_Cenital_Estacionamiento_Satelital", (-18.0, -52.0, 260.0), (-18.0, -52.0, 0.0), 35.0, 235.0),
        ("Cam_11_Torre_Este_Escaleras_Rojas", (11.5, 11.0, 6.8), (-1.5, 24.5, 10.6), 24.0, None),
        ("Cam_12_Ala_Izquierda_Volado_Tricolor", (-62.5, -10.5, 2.4), (-46.0, 12.5, 3.8), 26.0, None),
        ("Cam_13_Alzado_Ortho_Frontal_Sur", (-5.1, -95.0, 9.5), (-5.1, 0.0, 9.5), 35.0, 112.0),
        ("Cam_14_Alzado_Ortho_Posterior_Airside", (-5.1, 115.0, 9.5), (-5.1, 45.6, 9.5), 35.0, 112.0),
        ("Cam_15_Alzado_Ortho_Lateral_Este_IUAC", (95.0, 10.2, 9.5), (29.5, 10.2, 9.5), 35.0, 84.0),
        ("Cam_16_Alzado_Ortho_Lateral_Oeste_Guardia", (-105.0, 10.2, 9.5), (-55.4, 10.2, 9.5), 35.0, 84.0),
        ("Cam_17_Match_P31_Ala_Izq", (-41.89, -24.16, 1.55), (-38.0, 2.5, 4.10), 26.8, None),
        ("Cam_18_Match_P32_Central_Oeste", (-42.02, -24.66, 1.55), (-25.0, 0.8, 3.65), 27.5, None),
        ("Cam_19_Match_VID08_Volado_SW", (-64.5, 1.5, 1.65), (-51.5, 14.5, 4.25), 28.0, None),
        ("Cam_20_Ortho_Ala_Izq_Zoom", (-35.5, -80.0, 5.20), (-35.5, 0.0, 5.20), 35.0, 43.0),
        ("Cam_21_Match_P33_PA_Oeste", (-40.91, -24.10, 1.55), (-21.0, -2.8, 2.95), 27.0, None),
        ("Cam_22_Match_VID04_Galeria_Oeste", (-23.10, 9.20, 6.10), (-36.50, 14.80, 6.15), 25.0, None),
        ("Cam_23_Match_Torre_Escalera_Roja", (-3.20, 12.20, 6.20), (-1.60, 19.20, 6.80), 24.0, None),
        ("Cam_24_QA_Zona1_Galeria_Escalera", (5.5, 10.5, 10.8), (-2.2, 17.8, 5.8), 24.0, None),
        ("Cam_25_QA_Zona2_Torre_P3_Medidas", (-9.8, 18.2, 18.2), (-2.8, 28.5, 13.2), 26.0, None),
        ("Cam_26_QA_Zona3_PatioAC_Oeste_Hundido", (-23.2, 3.0, 12.2), (-30.8, 13.8, 4.6), 24.0, None),
        ("Cam_27_QA_AzoteaEste_Cenital", (17.5, 14.5, 48.0), (17.5, 14.5, 4.0), 35.0, 34.0),
        ("Cam_28_QA_AzoteaEste_Match_f1454", (11.1, 24.2, 5.7), (12.8, 8.0, 4.4), 24.0, None),
        ("Cam_29_QA_AzoteaEste_Aerea_SE", (34.0, 6.0, 14.5), (17.0, 16.5, 4.4), 24.0, None),
        ("Cam_30_QA_MiradorSur_Aerea_SE", (10.5, -8.5, 15.2), (-3.8, 3.2, 7.8), 30.0, None),
        ("Cam_31_QA_MiradorSur_Match_s018", (-2.6, 19.8, 9.5), (-2.2, 4.0, 7.4), 28.0, None),
        ("Cam_32_QA_MiradorSur_Match_f2095", (12.5, 4.2, 6.1), (0.6, 2.2, 7.2), 34.0, None),
        ("Cam_33_QA_Terraza_Charlie_Detalle", (5.6, 1.4, 5.75), (0.2, 2.8, 5.55), 24.0, None),
        ("Cam_34_QA_Palmas_Bismarckia_SW", (-58.5, -18.5, 2.2), (-49.0, 2.0, 4.2), 26.0, None),
        ("Cam_35_QA_Estac_Oeste_Techos_VID08", (-65.8, 5.2, 1.85), (-65.2, 24.0, 2.55), 24.0, None),
        ("Cam_36_QA_Airside_Voladizo_Blanco", (-26.5, 62.5, 7.5), (-14.5, 46.5, 3.3), 28.0, None),
        ("Cam_37_QA_Porton_Casilla_Este", (42.0, -25.0, 5.2), (65.5, -16.5, 2.2), 26.0, None),
        ("Cam_38_QA_Caseta_Salida_Sur_y_Paso", (-42.0, -148.0, 24.0), (-36.0, -92.0, 1.5), 24.0, None),
        # 17 Cámaras QA interiores (INT-1..INT-7, emparejadas a P01..P22, VID02 y VID04 + escaleras abajo/arriba)
        ("Cam_39_Int_HallPB_Portal_P01", (-3.50, 2.15, 1.55), (3.40, 2.05, 1.55), 22.0, None),
        ("Cam_40_Int_Escalera_Curva_P07", (-2.05, 1.35, 1.55), (-3.15, -3.40, 2.85), 18.0, None),
        ("Cam_41_Int_Tableros_P12", (-2.55, 0.35, 1.48), (-5.75, -0.25, 1.55), 20.0, None),
        ("Cam_42_Int_Llegada_PA_Cuadro_P18", (-4.74, -2.05, 3.88), (-4.74, 4.48, 5.75), 22.0, None),
        ("Cam_43_Int_Vestibulo_PA_Ventanal_P20", (-4.30, 1.85, 5.75), (-0.28, 2.65, 5.65), 24.0, None),
        ("Cam_44_Int_Pasillo_Principal_P22", (-7.10, 3.40, 6.00), (-22.60, 3.40, 5.85), 22.0, None),
        ("Cam_45_Int_Remate_Bano_VID04", (-22.60, 5.80, 5.95), (-22.60, 0.65, 5.75), 22.0, None),
        ("Cam_46_Int_Galeria_GNB_Escudos_VID04", (-23.00, 11.40, 5.85), (-22.70, 19.35, 6.05), 22.0, None),
        ("Cam_47_Int_Pasillo12_Afiche_Marmol", (-4.78, 18.20, 5.95), (-4.70, 26.35, 5.75), 22.0, None),
        ("Cam_48_Int_Pasillo_Banca_Turquesa", (-7.95, 24.42, 5.95), (-19.95, 24.50, 5.85), 22.0, None),
        ("Cam_49_Int_Escalera_OjoBuey", (-2.65, 25.30, 6.28), (-0.18, 24.98, 6.72), 22.0, None),
        ("Cam_50_Int_Sala_APP_Corcho_Casillero", (-1.45, 29.00, 9.65), (-4.20, 32.95, 9.35), 20.0, None),
        ("Cam_51_Int_Sala_APP_Gabinete", (-3.65, 30.80, 9.55), (-3.65, 27.45, 9.15), 22.0, None),
        ("Cam_52_Int_Bajo_Escalera_P10", (-2.85, -2.45, 1.18), (-0.34, -0.75, 0.95), 19.0, None),
        ("Cam_53_Int_Descanso_Curvo_P16", (-1.60, -2.55, 3.25), (-4.35, -3.55, 2.85), 20.0, None),
        ("Cam_54_Int_Escalera_OjoBuey_Sup", (-2.35, 25.28, 8.68), (-0.35, 24.55, 9.45), 21.0, None),
        ("Cam_55_Int_Escalera_RejaNorte", (-0.95, 24.45, 9.05), (-0.85, 27.15, 8.95), 22.0, None),
    ]
    cams = [add_camera(col, n, loc, tgt, lens, ortho) for n, loc, tgt, lens, ortho in cam_defs]
    scene.camera = cams[0]

    # Configuración Cycles + Filmic
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 24
    scene.render.use_persistent_data = True
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 810
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = -0.15


# =============================================================================
# VALIDACIÓN GEOMÉTRICA Y DE MATERIALES AUTOMÁTICA
# =============================================================================
def validate_fachada_360(iuac_logo_root: bpy.types.Object | None) -> None:
    bpy.context.view_layer.update()

    # 1. Presencia de las 9 colecciones principales
    req_cols = [
        "01_Ext_Ala_Derecha_IUAC",
        "02_Ext_Torre_Vidrio_y_TWR",
        "03_Ext_Cuerpo_Central_BAER",
        "04_Ext_Ala_Izquierda_Guardia",
        "05_Ext_Fachada_Airside",
        "06_Ext_Vialidad_y_Entorno",
        "06b_Ext_Vehiculos_Estacionamiento",
        "07_Respaldo_Interior_Temporal",
        "07b_Int_Recorrido_Aeropuerto",
        "08_Iluminacion_y_Camaras_360",
    ]
    for cname in req_cols:
        c = bpy.data.collections.get(cname)
        assert c is not None and len(c.objects) > 0, f"Colección vacía o faltante: {cname}"

    # 1B. Verificar 10 cámaras, HDRI .exr real en World y líneas de estacionamiento >= 180
    req_cams = [
        "Cam_01_Frente_Hero_Propuesta",
        "Cam_02_Acceso_IUAC_Detalle",
        "Cam_03_Portico_BAER_y_Torre",
        "Cam_04_Aerea_34_Noreste_IUAC",
        "Cam_05_Aerea_34_Sureste_Guardia",
        "Cam_06_Airside_Plataforma_34",
        "Cam_07_Detalle_Cabina_TWR_Mirador",
        "Cam_08_Planta_Cenital_Ortho_360",
        "Cam_09_Aerea_Estacionamiento_Completo",
        "Cam_10_Cenital_Estacionamiento_Satelital",
    ]
    for cam_name in req_cams:
        cam_o = bpy.data.objects.get(cam_name)
        assert cam_o is not None and cam_o.type == "CAMERA", f"Falta cámara requerida: {cam_name}"

    world = bpy.context.scene.world
    assert world is not None and world.use_nodes, "Falta World con nodos"
    env_nodes = [n for n in world.node_tree.nodes if n.type == "TEX_ENVIRONMENT"]
    assert len(env_nodes) > 0, "World no contiene nodo TEX_ENVIRONMENT (HDRI)"
    assert any(
        n.image is not None and n.image.size[0] > 0 and n.image.filepath.lower().endswith(".exr")
        for n in env_nodes
    ), "World no tiene cargado un HDRI .exr válido"

    estac_lines = [o for o in bpy.data.objects if o.name.startswith("Estac_Linea_")]
    assert len(estac_lines) >= 180, f"Pocas líneas de estacionamiento: {len(estac_lines)} (esperadas >= 180)"

    # 2. Envolvente edificada (colecciones 01..05) debe medir 100.56 m x 70.75 m y cornisa TWR 15.10 m
    bldg_cols = req_cols[:5]
    xs, ys, zs_no_ant = [], [], []
    zs_all = []
    for cname in bldg_cols:
        for o in bpy.data.collections[cname].objects:
            if o.type != "MESH" or not o.data or not o.data.vertices:
                continue
            mn, mx = world_bbox(o)
            if "Obelisco" not in o.name and "Reflectores" not in o.name and "Airside_Voladizo" not in o.name:
                xs.extend([mn.x, mx.x])
                ys.extend([mn.y, mx.y])
            zs_all.extend([mn.z, mx.z])
            if "Antenas" not in o.name and "Balizas" not in o.name and "Escalera_Marinera" not in o.name:
                zs_no_ant.extend([mn.z, mx.z])

    x_min, x_max = min(xs), max(xs)
    y_min, y_max = min(ys), max(ys)
    z_twr_cornisa = max(zs_no_ant)
    z_max_ant = max(zs_all)
    width_x = x_max - x_min
    depth_y = y_max - y_min

    assert abs(x_min - (-55.40)) <= 0.15, f"x_min fuera de tolerancia: {x_min:.3f}"
    assert abs(x_max - 45.16) <= 0.15, f"x_max fuera de tolerancia: {x_max:.3f}"
    assert abs(width_x - 100.56) <= 0.25, f"Ancho total X fuera de rango: {width_x:.3f}"
    assert abs(depth_y - 70.75) <= 1.20, f"Profundidad total Y fuera de rango: {depth_y:.3f} (y=[{y_min:.2f}, {y_max:.2f}])"
    assert abs(z_twr_cornisa - Z_TWR_CORNISA) <= 0.08, f"Cornisa TWR fuera de rango: {z_twr_cornisa:.3f}"
    assert (Z_TWR_ANTENAS - 0.30) <= z_max_ant <= (Z_TWR_ANTENAS + 0.30), f"Punta antenas fuera de rango: {z_max_ant:.3f}"

    # 3. Conteo de columnas clave (6 BAER, 3 IUAC gris, 2 Guardia gris + 3 Guardia volado azul)
    baer_cols = [o for o in bpy.data.objects if o.name.startswith("BAER_Columna_0")]
    iuac_cols = [o for o in bpy.data.objects if o.name.startswith("IUAC_Columna_Gris_")]
    guar_cols = [o for o in bpy.data.objects if o.name.startswith("Guardia_Columna_Gris_")]
    guar_vol_cols = [o for o in bpy.data.objects if o.name.startswith("Guardia_Volado_Columna_Azul_")]
    assert len(baer_cols) == 6, f"Se esperaban 6 columnas BAER, hay {len(baer_cols)}"
    assert len(iuac_cols) == 3, f"Se esperaban 3 columnas IUAC gris, hay {len(iuac_cols)}"
    assert len(guar_cols) == 2, f"Se esperaban 2 columnas Guardia gris, hay {len(guar_cols)}"
    assert len(guar_vol_cols) == 3, f"Se esperaban 3 columnas Guardia volado azul, hay {len(guar_vol_cols)}"

    # 3B. Hitos arquitectónicos v3.0 (P0-P4) y verificación de cotas Z
    for req_obj in (
        "Torre_Escalera_Roja_Tramo1",
        "Torre_Escalera_Roja_Tramo2",
        "Piso2_Jaula_Seguridad_Roja",
        "Nave_Central_Viga_Inv_05",
        "BAER_Rotulo_Lateral_Este_4K",
        "BAER_Rotulo_Lateral_Oeste_4K",
        "Guardia_2P_Banda_Ventanales_Oeste_Vidrio",
        "IUAC_Alero_Gris_Volado",
        "Jardinera_Cubica_Blanca_Torre",
        "Cam_13_Alzado_Ortho_Frontal_Sur",
        "Cam_14_Alzado_Ortho_Posterior_Airside",
        "Cam_15_Alzado_Ortho_Lateral_Este_IUAC",
        "Cam_16_Alzado_Ortho_Lateral_Oeste_Guardia",
        "Cam_17_Match_P31_Ala_Izq",
        "Cam_18_Match_P32_Central_Oeste",
        "Cam_19_Match_VID08_Volado_SW",
        "Cam_20_Ortho_Ala_Izq_Zoom",
        "Cam_21_Match_P33_PA_Oeste",
        "PA_Oeste_Barandal_Terraza_Rojo",
        "Guardia_2P_Fascia_Blanca_Oeste",
        "PA_Galeria_Oeste_Col_01",
        "PA_Bloque_Oeste_Intermedio",
        "PA_Bloque_GNB_Norte",
        "Murete_Divisor_Gris_Oeste",
        "Cam_22_Match_VID04_Galeria_Oeste",
        "Cam_23_Match_Torre_Escalera_Roja",
    ):
        assert bpy.data.objects.get(req_obj) is not None, f"Falta objeto clave v4.0: {req_obj}"

    for absent_obj in ("PA_Central_HVAC_Azotea", "Guardia_Loggia_Antepecho"):
        assert bpy.data.objects.get(absent_obj) is None, f"Objeto fantasma v4.0 aún presente: {absent_obj}"

    for obj_name, z_exp in (
        ("IUAC_Alero_Gris_Volado", 3.90),
        ("Guardia_2P_Volado_Remate_Sup", Z_GUARDIA_2P_TOP),
        ("Guardia_Frente_Friso_Sup", Z_GUARDIA_PRETIL),
        ("Central_PB_Alero_Izq", Z_CENTRAL_ALERO_TOP),
        ("PA_Central_Superior", 9.05),
        ("PA_Este_Aula_Charlie_Cuerpo", 8.40),
        ("Nave_Central_Viga_Inv_05", 9.25),
        ("PB_Losa_Cubierta_Desnivel_Frontal", 4.45),
        ("PA_Descanso1_Terraza_Roja", 4.61),
    ):
        z_got = world_bbox(bpy.data.objects[obj_name])[1].z
        assert abs(z_got - z_exp) <= 0.05, f"Cota Z v3.0 fuera de rango en {obj_name}: got={z_got:.3f}, exp={z_exp:.3f}"

    # 3C. Aserciones de regresión Zonas 1, 2 y 3 (fotogrametría + planos medidos a mano + patio oeste hundido)
    d1_cols = [o for o in bpy.data.objects if o.name.startswith("PA_Descanso1_Columna_Gris_")]
    assert len(d1_cols) == 2, f"Se esperaban 2 columnas en Descanso 1, hay {len(d1_cols)}"
    murete_e_mn, murete_e_mx = world_bbox(bpy.data.objects["PA_Descanso1_Murete_Este"])
    assert murete_e_mx.y <= 19.25 and murete_e_mx.x <= 0.25, f"PA_Descanso1_Murete_Este excede límite: {murete_e_mx}"
    p2b_mn, p2b_mx = world_bbox(bpy.data.objects["Piso2_Base_Bloque"])
    assert abs((p2b_mx.y - p2b_mn.y) - 4.20) <= 0.15, f"Piso2_Base_Bloque profundidad Y={p2b_mx.y - p2b_mn.y:.3f}"
    p3t_mn, p3t_mx = world_bbox(bpy.data.objects["Piso3_Terraza_Sur"])
    assert abs((p3t_mx.y - p3t_mn.y) - 2.60) <= 0.05, f"Piso3_Terraza_Sur profundidad Y={p3t_mx.y - p3t_mn.y:.3f}"
    p3p_mn, p3p_mx = world_bbox(bpy.data.objects["Piso3_Pasarela_Losa"])
    assert abs((p3p_mx.y - p3p_mn.y) - 7.30) <= 0.05, f"Piso3_Pasarela_Losa profundidad Y={p3p_mx.y - p3p_mn.y:.3f}"
    twr_s_mn, _ = world_bbox(bpy.data.objects["TWR_Base_Sur"])
    _, twr_n_mx = world_bbox(bpy.data.objects["TWR_Base_Norte"])
    assert abs((twr_s_mn.y - p3p_mn.y) - 2.15) <= 0.05, f"Margen Sur TWR={twr_s_mn.y - p3p_mn.y:.3f}"
    assert abs((p3p_mx.y - twr_n_mx.y) - 0.80) <= 0.05, f"Margen Norte TWR={p3p_mx.y - twr_n_mx.y:.3f}"
    assert bpy.data.objects.get("Azotea_Condensadora_AC_05") is None, "Azotea_Condensadora_AC_05 debe estar eliminada"
    assert bpy.data.objects.get("PatioAC_Oeste_Murete_Sur") is not None, "Falta PatioAC_Oeste_Murete_Sur"
    oeste_splits = [o for o in bpy.data.objects if o.name.startswith("PatioAC_Oeste_Split_")]
    assert len(oeste_splits) == 6, f"Se esperaban 6 splits en PatioAC_Oeste, hay {len(oeste_splits)}"

    # 3D. Aserciones de regresión Azotea Este (VID01 30 fps)
    assert bpy.data.objects.get("Azotea_Este_Murete_U_Sur") is None, "Azotea_Este_Murete_U_Sur debe estar eliminada"
    assert bpy.data.objects.get("Azotea_HVAC_Ducto_Plateado_1") is None, "Azotea_HVAC_Ducto_Plateado_1 debe estar eliminada"
    for req_e in (
        "Azotea_Este_Semimuro_Z1_Sur",
        "Azotea_Este_Semimuro_Z1_Norte",
        "Azotea_Este_Semimuro_Z2_Centro",
        "Azotea_Este_Semimuro_Z3_Este",
        "PB_Azotea_NE_Chaflan",
        "Azotea_Frontal_Tapa_Registro",
        "Azotea_HVAC_Oeste_Caja",
        "Azotea_Canal_Caja_Gris",
    ):
        assert bpy.data.objects.get(req_e) is not None, f"Falta objeto Azotea Este: {req_e}"
    assert abs(world_bbox(bpy.data.objects["Azotea_Este_Semimuro_Z2_Centro"])[1].z - 5.05) <= 0.05
    assert abs(world_bbox(bpy.data.objects["PB_Azotea_Bahia_Oeste_Media"])[1].z - 4.20) <= 0.05

    # 3E. Aserciones de regresión Mirador Sur / PA_Espina_Central / PA_Central_Transicion_Losa
    for req_ms in (
        "PA_Central_Transicion_Losa",
        "Nave_Central_HVAC_Sur_Plenum",
        "Nave_Central_Gabinete_Negro_Sur",
    ):
        assert bpy.data.objects.get(req_ms) is not None, f"Falta objeto Mirador Sur: {req_ms}"
    assert bpy.data.objects.get("PA_Escalera_Acceso_Mirador_Sur") is None, "PA_Escalera_Acceso_Mirador_Sur debe estar eliminada"
    assert bpy.data.objects.get("PA_Terraza_Condensadora_AC") is None, "PA_Terraza_Condensadora_AC debe estar eliminada"
    assert bpy.data.objects.get("PA_Terr_Ventanal_Zocalo") is None, "PA_Terr_Ventanal_Zocalo debe estar eliminada"
    assert bpy.data.objects.get("PA_Charlie_Nicho_Marco_1") is None, "PA_Charlie_Nicho_Marco_1 debe estar eliminada"
    assert bpy.data.objects.get("Contexto_Galpon_Naranja_Oeste_01") is None, "Contexto_Galpon_Naranja_Oeste_01 debe estar eliminada"
    assert bpy.data.objects.get("PA_Charlie_East_Condensadora_AC") is not None, "Falta PA_Charlie_East_Condensadora_AC"
    assert abs(world_bbox(bpy.data.objects["PA_Espina_Central"])[1].z - Z_TORRE_TOP) <= 0.05
    assert abs(world_bbox(bpy.data.objects["PA_Espina_Este_Banda_Sup"])[1].z - Z_TORRE_TOP) <= 0.05
    vb_mn, vb_mx = world_bbox(bpy.data.objects["Airside_Voladizo_Blanco_Cuerpo"])
    assert vb_mn.x <= -19.95 and vb_mx.x >= -9.05 and vb_mx.y >= 48.05, f"Airside_Voladizo_Blanco_Cuerpo fuera de rango: {vb_mn}..{vb_mx}"
    for req_est_w in (
        "Contexto_Estac_Oeste_Techo_01_Techo_Naranja",
        "Contexto_Estac_Oeste_Techo_02_Techo_Naranja",
        "Contexto_Pasillo_Curvo_Techo",
        "Isla_Divisoria_Oeste_Seg1_Brocal",
        "Isla_Divisoria_Oeste_Seg2_Brocal",
        "Estac_Caseta_Salida_Sur_Techo",
        "Contexto_Casilla_Porton_Este_Cuerpo",
        "Contexto_Porton_Acceso_Este_Marco",
        "Contexto_Garita_Oeste_Cuerpo",
    ):
        assert bpy.data.objects.get(req_est_w) is not None, f"Falta objeto estacionamiento/patio: {req_est_w}"
    assert abs(world_bbox(bpy.data.objects["PA_Central_Transicion_Losa"])[1].z - Z_PA_NAVE_LOSA) <= 0.05
    # 3G. Aserciones de regresión interior a puerta cerrada (INT-1..INT-7)
    for req_int in (
        "Int1_HallPB_Piso_Terrazzo",
        "Int2_Escalera_Tramo1",
        "Int2_Parapeto_Curvo_U",
        "Int2_Pilar_Tramo1_PB",
        "Int2_Sofito_Tramo2_1",
        "Int2_Tablero_Aviso_1",
        "Int3B_Pasillo_Piso",
        "Int3B_Puerta_Bano_Hoja",
        "Int4_GNB_Escudos_Panel",
        "Int5A_Puerta_Marmol_Norte_Hoja_L",
        "Int5B_Banca_Turquesa_Asiento_1",
        "Int6_Esc_Tramo3",
        "Int6_Parapeto_Guard_P2",
        "Int7_APP_Corcho_E",
        "Int7_APP_Casillero_4x8_Base",
        "Cam_39_Int_HallPB_Portal_P01",
        "Cam_44_Int_Pasillo_Principal_P22",
        "Cam_46_Int_Galeria_GNB_Escudos_VID04",
        "Cam_49_Int_Escalera_OjoBuey",
        "Cam_50_Int_Sala_APP_Corcho_Casillero",
        "Cam_51_Int_Sala_APP_Gabinete",
        "Cam_52_Int_Bajo_Escalera_P10",
        "Cam_53_Int_Descanso_Curvo_P16",
        "Cam_54_Int_Escalera_OjoBuey_Sup",
        "Cam_55_Int_Escalera_RejaNorte",
    ):
        assert bpy.data.objects.get(req_int) is not None, f"Falta objeto/cámara interior clave: {req_int}"
    for absent_int in (
        "PA_Descanso1_Portal_Fondo",
        "PA_Descanso1_Portal_Puerta",
        "PA_Terr_Ventanal_Fondo",
        "PA_Terr_Puerta_Fondo",
        "Piso2_Puerta_Int_Fondo",
        "PA_Descanso_2_Puerta_Hoja",
        "PA_Galeria_GNB_Portal_Fondo",
        "Int2_Pilar_Bajo_Escalera",
        "Int2_Escalera_Llegada_PA",
        "Int6_Esc_Muro_Central",
    ):
        assert bpy.data.objects.get(absent_int) is None, f"Caja negra/puerta bloqueadora aún presente: {absent_int}"
    j2_mn, j2_mx = world_bbox(bpy.data.objects["Piso2_Jaula_Seguridad_Roja"])
    assert j2_mn.x <= -3.82 and j2_mx.x >= 0.16, f"Piso2_Jaula_Seguridad_Roja rango X inesperado: [{j2_mn.x:.2f}, {j2_mx.x:.2f}]"
    t2_mn, t2_mx = world_bbox(bpy.data.objects["Torre_Escalera_Roja_Tramo2"])
    assert -6.28 <= t2_mn.x <= -6.12 and -1.30 <= t2_mx.x <= -1.18, f"Torre_Escalera_Roja_Tramo2 rango X inesperado: [{t2_mn.x:.2f}, {t2_mx.x:.2f}]"

    # 3F. Aserciones de regresión Terraza Charlie, Colisiones, Marquesina BAER y Palmas Bismarckia SW
    for req_7 in (
        "PA_Terr_Ventanal_3Panos_Vidrio",
        "PA_Terr_Puerta_Hoja",
        "PB_Azotea_Airside_SW_E",
        "PB_Azotea_Airside_SW_W",
        "Jardin_Guardia_Palma_Bismarckia_Sur_Tronco_PBR",
    ):
        assert bpy.data.objects.get(req_7) is not None, f"Falta objeto v5.0: {req_7}"
    baer_mn, baer_mx = world_bbox(bpy.data.objects["BAER_Marquesina_Cuerpo"])
    assert baer_mx.y >= -1.75, f"BAER_Marquesina_Cuerpo no llega hasta PA_Central: y_max={baer_mx.y:.2f}"
    ch_mn, ch_mx = world_bbox(bpy.data.objects["PA_Este_Aula_Charlie_Cuerpo"])
    assert ch_mx.x >= 4.55 and ch_mn.y >= 4.55, f"PA_Este_Aula_Charlie_Cuerpo fuera de rango: X=[{ch_mn.x:.2f},{ch_mx.x:.2f}] Y=[{ch_mn.y:.2f},{ch_mx.y:.2f}]"
    assert bpy.data.objects.get("Azotea_Este_Pretil_Frontal_Oeste") is None, "Azotea_Este_Pretil_Frontal_Oeste debe estar eliminada"
    assert abs(world_bbox(bpy.data.objects["IUAC_Frente_Pretil_Sup"])[1].z - Z_IUAC_PRETIL) <= 0.05
    per_mn, per_mx = world_bbox(bpy.data.objects["PA_Terr_Puerta_Perilla"])
    assert 0.5 * (per_mn.y + per_mx.y) > 4.30, f"Perilla debe ir a la derecha/Norte: y_mid={0.5*(per_mn.y+per_mx.y):.3f}"
    bis_mn, bis_mx = world_bbox(bpy.data.objects["PA_Terr_Puerta_Bisagras"])
    assert 0.5 * (bis_mn.y + bis_mx.y) < 3.85, f"Bisagras deben ir a la izquierda/Sur: y_mid={0.5*(bis_mn.y+bis_mx.y):.3f}"
    ic_mn, ic_mx = world_bbox(bpy.data.objects["Isla_Central_Brocal"])
    assert ic_mn.x <= -36.8 and ic_mx.x >= -4.6 and ic_mn.y <= -52.5 and ic_mx.y >= -26.0, f"Isla_Central_Brocal fuera de rango satelital: {ic_mn}..{ic_mx}"
    gc_mn, gc_mx = world_bbox(bpy.data.objects["Guardia_Caseta_Techo"])
    assert gc_mx.y < -48.0, f"Guardia_Caseta_Techo debe estar al Sur de Y=-48.0: y_max={gc_mx.y:.2f}"

    # 4. Emblema 3D IUAC montado a ras mirando a -Y (si está presente)
    if iuac_logo_root is not None:
        logo_meshes = [c for c in iuac_logo_root.children_recursive if c.type == "MESH"]
        assert len(logo_meshes) >= 15, f"Pocas mallas en emblema 3D IUAC: {len(logo_meshes)}"
        l_ymax = max(world_bbox(m)[1].y for m in logo_meshes)
        l_ymin = min(world_bbox(m)[0].y for m in logo_meshes)
        assert -0.02 <= l_ymax <= 0.02, f"Logo IUAC no está a ras del friso Y=0: y_max={l_ymax:.4f}"
        assert l_ymin < l_ymax - 0.01, f"Logo IUAC no sobresale hacia -Y: y=[{l_ymin:.4f}, {l_ymax:.4f}]"
        logo_info = f"Logo 3D IUAC Y=[{l_ymin:.3f}..{l_ymax:.3f}]"
    else:
        logo_info = "Friso IUAC sin logo superior"

    # 5. Materiales PBR clave con texturas de imagen válidas y cero texturas activas rotas
    req_pbr_mats = [
        "Ext_Asfalto_Aeropuerto_PBR",
        "Membrana_Azotea_Bitumen_PBR",
        "Membrana_Azotea_VerdeGris_PBR",
        "Membrana_Azotea_Rojo_Terracota_PBR",
        "Ext_Acera_Concreto_Losas",
        "Ext_Cesped_PBR",
        "Concreto_Columnas_BAER",
        "Columna_Gris_Grafito_2026",
        "Rojo_Oxido_Metal_2026",
        "Blanco_Mate_Columnas",
        "Caseta_Guardia_Gris",
        "Amarillo_Brocal_Vial",
        "Terreno_Satelital_SVBC_Z18_4K",
        "Terreno_Satelital_Estac_Z20_4K",
    ]
    for mname in req_pbr_mats:
        pm = bpy.data.materials.get(mname)
        assert pm is not None and pm.use_nodes, f"Falta material PBR clave: {mname}"
        tex_nodes = [
            n for n in pm.node_tree.nodes
            if n.type == "TEX_IMAGE" and n.image is not None and n.image.size[0] > 0 and n.image.size[1] > 0
        ]
        assert len(tex_nodes) > 0, f"Material PBR '{mname}' no tiene ninguna textura TEX_IMAGE válida"

    for m in bpy.data.materials:
        if not m.use_nodes or m.users == 0:
            continue
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE":
                if not any(out.is_linked for out in n.outputs):
                    continue
                assert n.image is not None, f"TEX_IMAGE sin imagen en material {m.name}"
                assert n.image.size[0] > 0 and n.image.size[1] > 0, (
                    f"Imagen vacía/faltante '{n.image.name}' en material {m.name}"
                )

    print(
        f"[VALIDACION OK] Envolvente 360° verificada: X=[{x_min:.2f}..{x_max:.2f}] ({width_x:.2f} m) | "
        f"Y=[{y_min:.2f}..{y_max:.2f}] ({depth_y:.2f} m) | Cornisa TWR={z_twr_cornisa:.2f} m | "
        f"Antenas={z_max_ant:.2f} m | 6 col BAER, 3 col IUAC, 3 col Guardia | "
        f"{logo_info} | "
        f"Estac_Linea={len(estac_lines)} | 10 Cámaras + HDRI .exr OK"
    )


# =============================================================================
# MAIN
# =============================================================================
def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert SPEC_JSON.exists(), f"Falta especificación JSON: {SPEC_JSON}"
    _ = json.loads(SPEC_JSON.read_text(encoding="utf-8"))

    print("[1/7] Construyendo materiales PBR 2K e importando shaders de escena_ala_este_planta_baja.blend (Ala Este — Planta Baja)...")
    mats = build_materials()
    build_interior_materials(mats)

    print("[2/7] Cargando plantillas 3D reales (vegetación, mobiliario, vehículos, HVAC y Citation II)...")
    tpl_palm_a = load_template("palm_tree_a", MOD_DEP_DIR / "palm_tree_a.blend", "blend", base_center_z_band=0.60)
    tpl_tree_a = load_template("shade_tree_a", MOD_DEP_DIR / "shade_tree_a_png.glb", "glb", base_center_z_band=0.50)
    # Enriquecer follaje de shade_tree_a con verde tropical vivo (evitando aspecto seco/grisáceo tras el ala derecha)
    for o in tpl_tree_a[0].objects:
        if o.type == "MESH" and o.data:
            for slot in o.material_slots:
                m_t = slot.material
                if m_t and m_t.use_nodes and "bark" not in m_t.name.lower() and "trunk" not in m_t.name.lower():
                    nt_t = m_t.node_tree
                    bsdf_t = get_bsdf(m_t)
                    if bsdf_t is not None and bsdf_t.inputs["Base Color"].is_linked:
                        src_t = bsdf_t.inputs["Base Color"].links[0].from_socket
                        nt_t.links.remove(bsdf_t.inputs["Base Color"].links[0])
                        mix_g = nt_t.nodes.new("ShaderNodeMixRGB")
                        mix_g.blend_type = "MULTIPLY"
                        mix_g.inputs["Fac"].default_value = 0.80
                        mix_g.inputs["Color2"].default_value = (0.14, 0.44, 0.08, 1.0)
                        nt_t.links.new(src_t, mix_g.inputs["Color1"])
                        nt_t.links.new(mix_g.outputs["Color"], bsdf_t.inputs["Base Color"])

    tpl_shrub = load_template("shrub_bush", MOD_DEP_DIR / "shrub_bush.blend", "blend")
    tpl_shrub_red = clone_template_with_tint(
        tpl_shrub, "shrub_bush_red", (0.17, 0.015, 0.022), blend_type="MIX", blend_fac=0.82
    )
    tpl_areca = load_template(
        "areca_palm_225",
        MOD_FACH_DIR / "areca_palm_225.blend",
        "blend",
        base_center_z_band=0.40,
        exclude_material_substrings=("kvetinac", "sadra"),
    )
    tpl_bismarckia_silver_vars = [
        build_bismarckia_crown_template("bismarckia_silver_v1", mats, is_silver=True, seed=11, include_dry_skirt=True),
        build_bismarckia_crown_template("bismarckia_silver_v2", mats, is_silver=True, seed=29, include_dry_skirt=True),
        build_bismarckia_crown_template("bismarckia_silver_v3", mats, is_silver=True, seed=47, include_dry_skirt=True),
    ]
    tpl_bismarckia_green = build_bismarckia_crown_template("bismarckia_green_v1", mats, is_silver=False, seed=73, include_dry_skirt=False)
    tpl_fan_silver = tpl_bismarckia_silver_vars[0]
    tpl_fan_green = tpl_bismarckia_green
    tpl_calathea = load_template(
        "ph_calathea",
        MOD_FACH_DIR / "ph_calathea_orbifolia_01" / "calathea_orbifolia_01_2k.gltf",
        "glb",
        include_object_names=("calathea_orbifolia_01_a",),
    )
    tpl_calathea_red = clone_template_with_tint(
        tpl_calathea, "calathea_red", (0.24, 0.015, 0.025), blend_type="MIX", blend_fac=0.72
    )
    tpl_fern = load_template(
        "ph_fern",
        MOD_FACH_DIR / "ph_fern_02" / "fern_02_2k.gltf",
        "glb",
        include_object_names=("fern_02_a",),
    )
    tpl_grass_tuft = load_template(
        "ph_grass_bermuda",
        MOD_FACH_DIR / "ph_grass_bermuda_01" / "grass_bermuda_01_2k.gltf",
        "glb",
        include_object_names=(
            "grass_bermuda_01_medium_a",
            "grass_bermuda_01_medium_b",
            "grass_bermuda_01_medium_c",
        ),
    )
    tpl_stone = load_template(
        "ph_stone",
        MOD_FACH_DIR / "ph_stone_01" / "stone_01_2k.gltf",
        "glb",
    )
    tpl_street_lamp = load_template(
        "ph_street_lamp",
        MOD_FACH_DIR / "ph_street_lamp_01" / "street_lamp_01_2k.gltf",
        "glb",
        base_center_z_band=0.45,
    )
    ac_blend = MOD_PA_DIR / "outdoor_ac_unit.blend"
    tpl_outdoor_ac = (
        load_template(
            "outdoor_ac_unit",
            ac_blend,
            "blend",
            exclude_substrings=("boolean", "pared_blanca", "backdrop", "studio", "plane.001"),
        )
        if ac_blend.exists()
        else None
    )
    cit_glb = SVBC_MODELS_DIR / "CITATION_II.glb"
    tpl_citation = load_template("citation_ii", cit_glb, "glb") if cit_glb.exists() else None

    tpl_bench = None
    if MOD_BENCH_PATH.exists():
        tpl_bench_raw = load_template("waiting_bench", MOD_BENCH_PATH, "blend")
        tpl_bench = clone_template_with_tint(
            tpl_bench_raw,
            "waiting_bench_azul",
            (0.025, 0.21, 0.58),
            match_mat_substrings=("leather",),
            blend_type="MIX",
            blend_fac=0.82,
        )

    tpls = {
        "palm_a": tpl_palm_a,
        "tree_a": tpl_tree_a,
        "shrub": tpl_shrub,
        "shrub_red": tpl_shrub_red,
        "areca": tpl_areca,
        "fan_palm_silver": tpl_fan_silver,
        "fan_palm_green": tpl_fan_green,
        "bismarckia_silver_vars": tpl_bismarckia_silver_vars,
        "bismarckia_green": tpl_bismarckia_green,
        "calathea": tpl_calathea,
        "calathea_red": tpl_calathea_red,
        "fern": tpl_fern,
        "grass_tuft": tpl_grass_tuft,
        "stone": tpl_stone,
        "street_lamp": tpl_street_lamp,
        "outdoor_ac": tpl_outdoor_ac,
        "citation": tpl_citation,
        "bench": tpl_bench,
    }

    # Vehículos 3D PBR reales (Audi Q3 SUV + Sport Sedan en 6 variantes cromáticas compartiendo malla)
    tpl_suv = load_template("car_suv", MOD_FACH_DIR / "car_suv.blend", "blend", base_center_z_band=0.35)
    tpl_sedan = load_template("car_sedan", MOD_FACH_DIR / "car_sedan.blend", "blend", base_center_z_band=0.35)
    car_variants = [
        ("SUV_Blanco", clone_template_with_tint(tpl_suv, "suv_blanco", (0.86, 0.87, 0.88), match_mat_substrings=("carpaint",), car_paint_mode=True), 1.0),
        ("Sedan_Plata", clone_template_with_tint(tpl_sedan, "sedan_plata", (0.58, 0.60, 0.63), match_mat_substrings=("car paint",), car_paint_mode=True), 0.84),
        ("SUV_GrisOscuro", clone_template_with_tint(tpl_suv, "suv_gris", (0.14, 0.15, 0.17), match_mat_substrings=("carpaint",), car_paint_mode=True), 1.0),
        ("Sedan_RojoVino", clone_template_with_tint(tpl_sedan, "sedan_rojovino", (0.32, 0.025, 0.032), match_mat_substrings=("car paint",), car_paint_mode=True), 0.84),
        ("SUV_AzulMarino", clone_template_with_tint(tpl_suv, "suv_azul", (0.03, 0.08, 0.22), match_mat_substrings=("carpaint",), car_paint_mode=True), 1.0),
        ("Sedan_Negro", clone_template_with_tint(tpl_sedan, "sedan_negro", (0.028, 0.030, 0.034), match_mat_substrings=("car paint",), car_paint_mode=True), 0.84),
    ]

    print("[3/7] Modelando Sector 1 (Ala Derecha IUAC + Acceso Renovado + Baño Norte)...")
    iuac_logo_root = build_sector_1_ala_derecha_iuac(
        mats,
        tpls["areca"],
        tpls["shrub"],
        tpl_calathea=tpls["calathea"],
        tpl_fern=tpls["fern"],
        tpl_stone=tpls["stone"],
        tpl_shrub_red=tpls["shrub_red"],
    )

    print("[4/7] Modelando Sector 2 (Torre Cilíndrica + PA Este + Piso 2 APP/Mirador + Piso 3 Cabina TWR)...")
    build_sector_2_torre_y_espina_twr(mats, tpl_outdoor_ac=tpls["outdoor_ac"])

    print("[5/7] Modelando Sectores 3, 4 y 5 (Cuerpo Central BAER + Ala Guardia + Fachada Airside 56.66m)...")
    build_sector_3_cuerpo_central_baer(mats, tpl_outdoor_ac=tpls["outdoor_ac"])
    build_sector_4_ala_izquierda_guardia(mats, tpl_outdoor_ac=tpls["outdoor_ac"])
    build_sector_5_fachada_airside(mats, tpl_outdoor_ac=tpls["outdoor_ac"])

    print("[6/7] Modelando Sectores 6 y 7 (Estacionamiento Satelital, Vehículos, Plataforma Airside y Respaldo Interior)...")
    build_sector_6_vialidad_y_entorno(mats, tpls)
    build_vehiculos_estacionamiento(car_variants)
    build_sector_7_respaldo_interior_temporal(mats)
    print("       Construyendo interior fotogramétrico a puerta cerrada (INT-1..INT-7)...")
    build_interior_fachada_360(mats)

    print("[7/7] Configurando HDRI 2K real, iluminación, 10 cámaras 360° y validando geometría...")
    build_lighting_and_cameras()
    validate_fachada_360(iuac_logo_root)

    try:
        bpy.ops.file.pack_all()
    except RuntimeError as exc:
        print(f"[AVISO] pack_all omitió algún archivo no crítico: {exc}")
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND.resolve()), compress=True)
    size_mb = OUT_BLEND.stat().st_size / (1024 * 1024)
    print(f"[OK] escenas/escena_fachada_360.blend guardado exitosamente ({size_mb:.2f} MB).")
    print(
        f"     Objetos: {len(bpy.data.objects)} | Materiales: {len(bpy.data.materials)} | "
        f"Imágenes empaquetadas: {len(bpy.data.images)}"
    )


if __name__ == "__main__":
    main()
