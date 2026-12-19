"""
scripts/generar_comedor_3d.py

Construye desde cero la escena 3D fotorrealista completa del Comedor General y
Sanitarios del IUAC Núcleo Oriente (Aeropuerto Internacional G/D José Antonio
Anzoátegui — 15.45 m × 9.95 m = 153.72 m², 96 comensales en 16 mesas) en:
    escenas/escena_comedor.blend

Fidelidad geométrica 1:1 con `03_Recursos y Scripts/Scripts/exportar_lamina_comedor.py`
(`Planos_IUAC_Comedor.pdf`) y estética oficial de `Banco de Fotos/Propuesta/24.png`
(fachada exterior) y `Banco de Fotos/Propuesta/25.png` (salón interior).

Uso:
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" --factory-startup -b --python-exit-code 1 --python "scripts/generar_comedor_3d.py"
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent

ESCENA_BASE = PROJECT_ROOT / "escenas" / "escena_ala_este_planta_baja.blend"
LOGO_IUAC_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "logos" / "logo_iuac_3d.blend"
FLAT_DOOR_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "puertas" / "bk_flat_door_wood_2k.blend"
BK_BATH_SIGN_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "senalizacion" / "metal_3d_bathroom_signage.blend"
BK_COMEDOR_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "comedor"
BK_SERVICIO_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "cuarto_servicio"
BK_CAFETERIA_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "cafeteria"
TEX_SENAL_COMEDOR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "senalizacion_comedor"
TEX_SENAL_BASE = PROJECT_ROOT / "escenas" / "assets" / "textures" / "senalizacion"
OUTPUT_BLEND = PROJECT_ROOT / "escenas" / "escena_comedor.blend"

FONT_ARIAL_BD = Path(r"C:\Windows\Fonts\arialbd.ttf")
FONT_ARIAL_NB = Path(r"C:\Windows\Fonts\ARIALNB.TTF")

# =============================================================================
# CONSTANTES ARQUITECTÓNICAS 1:1 (exportar_lamina_comedor.py)
# =============================================================================
W_WALL = 0.15
X_MIN, X_MAX = 0.00, 15.45
Y_MIN, Y_MAX = 0.00, 9.95
X_EXT_MIN, X_EXT_MAX = -W_WALL, X_MAX + W_WALL
Y_EXT_MIN, Y_EXT_MAX = -W_WALL, Y_MAX + W_WALL

# Módulo sanitario (Oeste: X in [0.00, 1.50], Y in [3.47, 6.47])
BATH_X_MAX = 1.50
BATH_Y_S = 3.47
BATH_Y_MID = 4.97
BATH_Y_N = 6.47
BATH_DOOR_X1 = 0.05
BATH_DOOR_X2 = 0.85

# Acceso principal Este (Y in [4.07, 5.88], vano 1.81 m x 2.10 m)
DOOR_E_Y1 = 4.07
DOOR_E_Y2 = 5.88

# Habitación cerrada de Cocina / Calentamiento (Esquina Sur-Este: interior X in [13.65, 15.35], Y in [0.00, 3.75])
KITCH_W = 0.12
KITCH_X_IN_MIN = 13.65
KITCH_X_IN_MAX = 15.35
KITCH_Y_IN_MAX = 3.75
KITCH_DOOR_X1 = 13.78
KITCH_DOOR_X2 = 14.62

# Cotas verticales
Z_PARKING = -0.14
Z_FLOOR = 0.00
Z_DOOR_TOP = 2.10
Z_BATH_CEIL = 2.60
Z_KITCH_CEIL = 2.60
Z_STOREFRONT_TOP = 2.68
Z_CANOPY_BOT = 2.84
Z_CANOPY_TOP = 2.98
Z_CEIL_HALL = 3.60
Z_COVE_TOP = 3.74
Z_ROOF_TOP = 3.92
Z_PARAPET_TOP = 5.65

# Distribución exacta de 16 mesas (96 comensales)
TABLE_XS = (4.20, 6.90, 9.60, 12.30)
TABLE_YS = (1.15, 2.65, 7.30, 8.80)
CHAIR_CXS = (-0.54, 0.00, 0.54)
CHAIR_Y_OFF = 0.45

TILE_GRANITE = 1.05
TILE_PORCELAIN = 1.20
TILE_WALL = 1.00
TILE_BATH = 1.60

REQUIRED_MATERIALS = [
    "Bano_Piso_Granito_Gris",
    "Pared_Pintura_Blanca_Cepillada",
    "Bano_Pared_Mosaico_Crema",
    "Bano_Pared_Azulejo_Franjas",
    "RecP_Techo_Blanco_Mate",
    "RecP_LED_Calido_3000K",
    "RecP_Metal_Negro_Mate",
    "RecP_Roble_Natural",
    "Puerta_BK_Madera_2K",
    "Puerta_BK_Blanca_Satinada",
    "Puerta_BK_Marco_Aluminio_Negro",
    "Puerta_BK_Vidrio_Claro",
    "Senal_Acero_Standoff",
    "Senal_Aluminio_Borde",
    "Senal_Icono_Metal_Oscuro",
]

REQUIRED_TEMPLATE_COLS = [
    "Serv_Tpl_soap_dispenser",
    "Coord_Tpl_trash_bin_office",
]


# =============================================================================
# UTILIDADES GENERALES
# =============================================================================
def get_principled_bsdf(mat: bpy.types.Material) -> bpy.types.Node:
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def make_collection(name: str, parent: bpy.types.Collection | None = None, link: bool = True) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    if link:
        target = parent or bpy.context.scene.collection
        if col.name not in target.children:
            target.children.link(col)
    return col


def link_only(obj: bpy.types.Object, col: bpy.types.Collection) -> None:
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def assign_box_metric_uvs(
    obj: bpy.types.Object,
    tile_u: float = 1.0,
    tile_v: float | None = None,
    z_origin: float = 0.0,
) -> None:
    tv = tile_v if tile_v is not None else tile_u
    me = obj.data
    uv_layer = me.uv_layers.active or me.uv_layers.new(name="UVMap")
    mw = obj.matrix_world
    n3 = mw.to_3x3()

    for poly in me.polygons:
        nw = (n3 @ poly.normal).normalized()
        ax, ay, az = abs(nw.x), abs(nw.y), abs(nw.z)
        for li in poly.loop_indices:
            w = mw @ me.vertices[me.loops[li].vertex_index].co
            if az >= ax and az >= ay:
                uv = (w.x / tile_u, w.y / tile_u)
            elif ax >= ay:
                uv = (w.y / tile_u, (w.z - z_origin) / tv)
            else:
                uv = (w.x / tile_u, (w.z - z_origin) / tv)
            uv_layer.data[li].uv = uv
    me.update()


def create_box(
    name: str,
    x1: float,
    y1: float,
    z1: float,
    x2: float,
    y2: float,
    z2: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    uv_tile: float | None = None,
    uv_tile_v: float | None = None,
    face_mats: dict[str, tuple[bpy.types.Material, float, float]] | None = None,
    bevel: float = 0.0,
) -> bpy.types.Object:
    xmin, xmax = min(x1, x2), max(x1, x2)
    ymin, ymax = min(y1, y2), max(y1, y2)
    zmin, zmax = min(z1, z2), max(z1, z2)
    cx, cy, cz = 0.5 * (xmin + xmax), 0.5 * (ymin + ymax), 0.5 * (zmin + zmax)
    sx, sy, sz = max(1e-5, xmax - xmin), max(1e-5, ymax - ymin), max(1e-5, zmax - zmin)

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bevel,
            segments=2,
            affect="EDGES",
            clamp_overlap=True,
        )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()

    obj = bpy.data.objects.new(name, me)
    obj.location = (cx, cy, cz)
    me.materials.append(mat)
    link_only(obj, col)

    if uv_tile is not None or face_mats:
        bpy.context.view_layer.update()
        assign_box_metric_uvs(obj, tile_u=uv_tile or 1.0, tile_v=uv_tile_v)

    if face_mats:
        n3 = obj.matrix_world.to_3x3()
        uv_layer = me.uv_layers.active or me.uv_layers.new(name="UVMap")
        mat_slots: dict[bpy.types.Material, int] = {mat: 0}
        for poly in me.polygons:
            nw = (n3 @ poly.normal).normalized()
            key = None
            if nw.x < -0.7:
                key = "-X"
            elif nw.x > 0.7:
                key = "+X"
            elif nw.y < -0.7:
                key = "-Y"
            elif nw.y > 0.7:
                key = "+Y"
            elif nw.z < -0.7:
                key = "-Z"
            elif nw.z > 0.7:
                key = "+Z"
            if key and key in face_mats:
                fmat, tu, tv = face_mats[key]
                if fmat not in mat_slots:
                    me.materials.append(fmat)
                    mat_slots[fmat] = len(me.materials) - 1
                poly.material_index = mat_slots[fmat]
                ax, ay, az = abs(nw.x), abs(nw.y), abs(nw.z)
                for li in poly.loop_indices:
                    w = obj.matrix_world @ me.vertices[me.loops[li].vertex_index].co
                    if az >= ax and az >= ay:
                        uv = (w.x / tu, w.y / tu)
                    elif ax >= ay:
                        uv = (w.y / tu, w.z / tv)
                    else:
                        uv = (w.x / tu, w.z / tv)
                    uv_layer.data[li].uv = uv
        me.update()

    return obj


def create_cyl(
    name: str,
    cx: float,
    cy: float,
    z1: float,
    z2: float,
    radius: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    segs: int = 24,
) -> bpy.types.Object:
    h = max(1e-5, abs(z2 - z1))
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=radius,
        radius2=radius,
        depth=h,
    )
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(35.0)
    obj = bpy.data.objects.new(name, me)
    obj.location = (cx, cy, 0.5 * (z1 + z2))
    me.materials.append(mat)
    link_only(obj, col)
    return obj


def create_oriented_box(
    name: str,
    origin: Vector,
    u_vec: Vector,
    v_vec: Vector,
    s1: float,
    s2: float,
    v1: float,
    v2: float,
    z1: float,
    z2: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    sc = 0.5 * (s1 + s2)
    vc = 0.5 * (v1 + v2)
    zc = 0.5 * (z1 + z2)
    su = max(1e-5, abs(s2 - s1))
    sv = max(1e-5, abs(v2 - v1))
    sz = max(1e-5, abs(z2 - z1))

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(su, sv, sz), verts=bm.verts)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()

    center = origin + u_vec * sc + v_vec * vc + Vector((0.0, 0.0, zc))
    basis = Matrix((
        (u_vec.x, v_vec.x, 0.0, center.x),
        (u_vec.y, v_vec.y, 0.0, center.y),
        (0.0,     0.0,     1.0, center.z),
        (0.0,     0.0,     0.0, 1.0),
    ))
    obj = bpy.data.objects.new(name, me)
    obj.matrix_world = basis
    me.materials.append(mat)
    link_only(obj, col)
    return obj


def add_cylinder_to_bmesh(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    radius: float,
    segments: int = 16,
) -> None:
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
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=length,
        matrix=mat,
    )


def make_simple_mat(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float = 0.45,
    metallic: float = 0.0,
    specular: float = 0.5,
    clearcoat: float = 0.0,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.diffuse_color = color
    mat.use_nodes = True
    bsdf = get_principled_bsdf(mat)
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = specular
    if clearcoat > 0.0 and "Clearcoat" in bsdf.inputs:
        bsdf.inputs["Clearcoat"].default_value = clearcoat
    if emission is not None and emission_strength > 0.0:
        if "Emission" in bsdf.inputs:
            bsdf.inputs["Emission"].default_value = emission
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def instance_col(
    name: str,
    tpl_col: bpy.types.Collection,
    loc: tuple[float, float, float],
    rot_z: float = 0.0,
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    dest_col: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    inst = bpy.data.objects.new(name, None)
    inst.empty_display_type = "PLAIN_AXES"
    inst.empty_display_size = 0.20
    inst.instance_type = "COLLECTION"
    inst.instance_collection = tpl_col
    inst.location = loc
    inst.rotation_euler = (0.0, 0.0, rot_z)
    inst.scale = scale
    link_only(inst, dest_col or bpy.context.scene.collection)
    return inst


# =============================================================================
# 1. CARGA DE MATERIALES PBR Y PLANTILLAS BASE (escena_ala_este_planta_baja.blend — Ala Este, Planta Baja)
# =============================================================================
def build_porcelain_floor_mat() -> bpy.types.Material:
    """Porcelanato gran formato 120×120 cm marfil-perla pulido (Propuesta/25.png)."""
    mat = bpy.data.materials.new("Comedor_Piso_Porcelanato_Marfil")
    mat.diffuse_color = (0.91, 0.88, 0.83, 1.0)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.16
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.58
    if "Clearcoat" in bsdf.inputs:
        bsdf.inputs["Clearcoat"].default_value = 0.32
    if "Clearcoat Roughness" in bsdf.inputs:
        bsdf.inputs["Clearcoat Roughness"].default_value = 0.09

    tc = nt.nodes.new("ShaderNodeTexCoord")
    # Junta rectificada ultra fina cada 1.20 m usando UV box-metric (1 unidad UV = 1.20 m)
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Mortar Size"].default_value = 0.0065
    brick.inputs["Mortar Smooth"].default_value = 0.25
    brick.inputs["Bias"].default_value = 0.0
    brick.inputs["Brick Width"].default_value = 1.0
    brick.inputs["Row Height"].default_value = 1.0
    brick.inputs["Color1"].default_value = (0.76, 0.70, 0.61, 1.0)
    brick.inputs["Color2"].default_value = (0.73, 0.67, 0.58, 1.0)
    brick.inputs["Mortar"].default_value = (0.46, 0.41, 0.35, 1.0)
    nt.links.new(tc.outputs["UV"], brick.inputs["Vector"])

    # Veta mineral sutil marmoleada del porcelanato
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.2
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.55
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    mix_vein = nt.nodes.new("ShaderNodeMixRGB")
    mix_vein.blend_type = "MIX"
    mix_vein.inputs["Fac"].default_value = 0.08
    mix_vein.inputs["Color2"].default_value = (0.76, 0.71, 0.63, 1.0)
    nt.links.new(brick.outputs["Color"], mix_vein.inputs["Color1"])
    nt.links.new(mix_vein.outputs["Color"], bsdf.inputs["Base Color"])

    # Roughness ligeramente más mate en la junta
    mr_rgh = nt.nodes.new("ShaderNodeMapRange")
    mr_rgh.inputs["From Min"].default_value = 0.0
    mr_rgh.inputs["From Max"].default_value = 1.0
    mr_rgh.inputs["To Min"].default_value = 0.14
    mr_rgh.inputs["To Max"].default_value = 0.55
    nt.links.new(brick.outputs["Fac"], mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    # Relieve mínimo de la junta rectificada
    inv_m = nt.nodes.new("ShaderNodeMath")
    inv_m.operation = "SUBTRACT"
    inv_m.inputs[0].default_value = 1.0
    nt.links.new(brick.outputs["Fac"], inv_m.inputs[1])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.0015
    nt.links.new(inv_m.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def build_storefront_glass_mat() -> bpy.types.Material:
    """Vidrio arquitectónico polarizado oscuro: reflejo nítido exterior y luz solar limpia en Cycles."""
    mat = bpy.data.materials.new("Comedor_Vidrio_Polarizado_Fachada")
    mat.diffuse_color = (0.06, 0.08, 0.10, 0.75)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lp = nt.nodes.new("ShaderNodeLightPath")
    fresnel = nt.nodes.new("ShaderNodeLayerWeight")
    fresnel.inputs["Blend"].default_value = 0.28

    trans_cam = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans_cam.inputs["Color"].default_value = (0.14, 0.16, 0.19, 1.0)

    glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
    glossy.inputs["Color"].default_value = (0.90, 0.94, 0.98, 1.0)
    glossy.inputs["Roughness"].default_value = 0.03

    mix_vis = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fresnel.outputs["Facing"], mix_vis.inputs["Fac"])
    nt.links.new(trans_cam.outputs["BSDF"], mix_vis.inputs[1])
    nt.links.new(glossy.outputs["BSDF"], mix_vis.inputs[2])

    # Dejar pasar luz solar sin ruido en rayos de sombra
    trans_sh = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans_sh.inputs["Color"].default_value = (0.72, 0.74, 0.76, 1.0)

    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix_sh.inputs["Fac"])
    nt.links.new(mix_vis.outputs["Shader"], mix_sh.inputs[1])
    nt.links.new(trans_sh.outputs["BSDF"], mix_sh.inputs[2])

    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def build_concrete_parking_mat(name: str, base_rgb: tuple[float, float, float], rough: float = 0.80) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*base_rgb, 1.0)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = rough
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.30

    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise1 = nt.nodes.new("ShaderNodeTexNoise")
    noise1.inputs["Scale"].default_value = 2.8
    noise1.inputs["Detail"].default_value = 8.0
    noise1.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], noise1.inputs["Vector"])

    noise2 = nt.nodes.new("ShaderNodeTexNoise")
    noise2.inputs["Scale"].default_value = 24.0
    noise2.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], noise2.inputs["Vector"])

    mix_c = nt.nodes.new("ShaderNodeMixRGB")
    mix_c.blend_type = "MIX"
    mix_c.inputs["Color1"].default_value = (base_rgb[0] * 0.86, base_rgb[1] * 0.86, base_rgb[2] * 0.85, 1.0)
    mix_c.inputs["Color2"].default_value = (min(1.0, base_rgb[0] * 1.08), min(1.0, base_rgb[1] * 1.08), min(1.0, base_rgb[2] * 1.07), 1.0)
    nt.links.new(noise1.outputs["Fac"], mix_c.inputs["Fac"])
    nt.links.new(mix_c.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.14
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(noise2.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def load_library_assets() -> tuple[dict[str, bpy.types.Material], dict[str, bpy.types.Collection]]:
    """Carga materiales PBR verificados y colecciones plantilla desde escena_ala_este_planta_baja.blend (Ala Este — Planta Baja)."""
    assert ESCENA_BASE.exists(), f"No se encontró librería base: {ESCENA_BASE}"

    with bpy.data.libraries.load(str(ESCENA_BASE), link=False) as (df, dt):
        missing_m = [m for m in REQUIRED_MATERIALS if m not in df.materials]
        assert not missing_m, f"Faltan materiales en escena_ala_este_planta_baja.blend (Ala Este — Planta Baja): {missing_m}"
        dt.materials = list(REQUIRED_MATERIALS)

        missing_c = [c for c in REQUIRED_TEMPLATE_COLS if c not in df.collections]
        assert not missing_c, f"Faltan colecciones en escena_ala_este_planta_baja.blend (Ala Este — Planta Baja): {missing_c}"
        extra_cols = [c for c in ("Recepcion_Principal_Nueva",) if c in df.collections]
        dt.collections = list(REQUIRED_TEMPLATE_COLS) + extra_cols

    mats: dict[str, bpy.types.Material] = {m: bpy.data.materials[m] for m in REQUIRED_MATERIALS}
    for m in mats.values():
        m.use_fake_user = True

    # Materiales específicos del Comedor General
    mats["porcelain_floor"] = build_porcelain_floor_mat()
    mats["storefront_glass"] = build_storefront_glass_mat()
    mats["stucco_ext"] = build_concrete_parking_mat("Comedor_Estuco_Blanco_Fachada", (0.86, 0.85, 0.83), rough=0.72)
    mats["sidewalk"] = build_concrete_parking_mat("Comedor_Acera_Concreto", (0.58, 0.56, 0.52), rough=0.82)
    mats["parking"] = build_concrete_parking_mat("Comedor_Estacionamiento_Concreto", (0.48, 0.45, 0.40), rough=0.86)
    mats["canopy_terracotta"] = make_simple_mat("Comedor_Alero_Terracota", (0.42, 0.11, 0.08, 1.0), roughness=0.52, metallic=0.12)
    mats["canopy_underside"] = make_simple_mat("Comedor_Alero_Inferior", (0.28, 0.08, 0.06, 1.0), roughness=0.62, metallic=0.10)
    mats["yellow_paint"] = make_simple_mat("Comedor_Pintura_Amarillo_Vial", (0.85, 0.62, 0.02, 1.0), roughness=0.52)
    mats["alu_silver"] = make_simple_mat("Comedor_Aluminio_Plata", (0.76, 0.78, 0.80, 1.0), roughness=0.24, metallic=0.92)
    mats["chrome"] = make_simple_mat("Comedor_Cromo_Satinado", (0.86, 0.88, 0.90, 1.0), roughness=0.14, metallic=0.96)
    mats["mirror"] = make_simple_mat("Comedor_Espejo_Bano", (0.95, 0.97, 0.98, 1.0), roughness=0.02, metallic=0.98)
    mats["vanity_stone"] = make_simple_mat("Comedor_Tope_Cuarzo", (0.92, 0.91, 0.88, 1.0), roughness=0.20)
    mats["ceramic_wc"] = make_simple_mat("Comedor_Ceramica_Blanca", (0.96, 0.96, 0.97, 1.0), roughness=0.12, clearcoat=0.35)
    mats["table_top"] = make_simple_mat("Comedor_Mesa_Tablero_Blanco", (0.84, 0.83, 0.81, 1.0), roughness=0.26, specular=0.45)
    mats["table_edge"] = make_simple_mat("Comedor_Mesa_Canto_Gris", (0.14, 0.14, 0.15, 1.0), roughness=0.45)
    mats["chair_shell"] = make_simple_mat("Comedor_Silla_Polipropileno_Topo", (0.072, 0.064, 0.056, 1.0), roughness=0.38, specular=0.45)
    mats["neighbor_dark"] = make_simple_mat("Comedor_Vecino_Oscuro", (0.045, 0.048, 0.052, 1.0), roughness=0.55)
    mats["neighbor_yellow"] = make_simple_mat("Comedor_Vecino_Amarillo", (0.78, 0.54, 0.03, 1.0), roughness=0.42)
    mats["neighbor_light"] = make_simple_mat("Comedor_Vecino_Claro", (0.72, 0.72, 0.71, 1.0), roughness=0.68)
    mats["led_cove_warm"] = make_simple_mat(
        "Comedor_LED_Foseado_3000K",
        (1.0, 0.88, 0.68, 1.0),
        roughness=0.20,
        emission=(1.0, 0.76, 0.42, 1.0),
        emission_strength=16.0,
    )
    mats["led_downlight"] = make_simple_mat(
        "Comedor_LED_Downlight_3500K",
        (1.0, 0.96, 0.89, 1.0),
        roughness=0.15,
        emission=(1.0, 0.94, 0.82, 1.0),
        emission_strength=11.0,
    )
    mats["led_canopy"] = make_simple_mat(
        "Comedor_LED_Alero_3000K",
        (1.0, 0.88, 0.64, 1.0),
        roughness=0.15,
        emission=(1.0, 0.76, 0.40, 1.0),
        emission_strength=20.0,
    )

    tpls: dict[str, bpy.types.Collection] = {}
    for cn in REQUIRED_TEMPLATE_COLS:
        col = bpy.data.collections[cn]
        col.use_fake_user = True
        if col.name in bpy.context.scene.collection.children:
            bpy.context.scene.collection.children.unlink(col)
        tpls[cn] = col

    # Extraer planta Ficus + maceta de concreto desde Recepcion_Principal_Nueva
    col_recp = bpy.data.collections.get("Recepcion_Principal_Nueva")
    if col_recp is not None:
        col_plant = bpy.data.collections.new("Comedor_Tpl_Planta_Ficus")
        col_plant.use_fake_user = True
        maceta = bpy.data.objects.get("RecP_Maceta_Concreto")
        planta = bpy.data.objects.get("RecP_Planta_Ficus")
        keep_roots = [o for o in (maceta, planta) if o is not None]
        keep_all: set[bpy.types.Object] = set()
        for r in keep_roots:
            keep_all.add(r)
            keep_all.update(r.children_recursive)
        bpy.context.scene.collection.children.link(col_recp)
        bpy.context.view_layer.update()
        pts = []
        for o in keep_all:
            if o.type == "MESH" and o.data and o.data.vertices:
                pts.extend(o.matrix_world @ v.co for v in o.data.vertices)
        if pts:
            cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
            cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
            z0 = min(p.z for p in pts)
            offset = Vector((-cx, -cy, -z0))
            for r in keep_roots:
                r.location = r.location + offset
            for o in keep_all:
                link_only(o, col_plant)
            tpls["Comedor_Tpl_Planta_Ficus"] = col_plant
        bpy.context.scene.collection.children.unlink(col_recp)
        for o in list(col_recp.all_objects):
            if o not in keep_all:
                bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(col_recp)

    return mats, tpls


# =============================================================================
# 2. PUERTAS BLENDERKIT 3D PARA SANITARIOS
# =============================================================================
def load_bk_door_templates() -> dict[str, Any]:
    """Carga y normaliza el modelo real de puerta plana BlenderKit (hoja + manilla + cerradura + bisagras)."""
    assert FLAT_DOOR_BLEND.exists(), f"Falta {FLAT_DOOR_BLEND}"
    flat_names = [
        "tafla_przy",
        "klamka.004",
        "zamek.004",
        "item_0069365_swing-door_lock_t_right_t_opened_details_3.007",
        "zawias.006",
        "zawias.007",
        "zawias.008",
    ]
    before = set(bpy.data.objects)
    with bpy.data.libraries.load(str(FLAT_DOOR_BLEND), link=False) as (df, dt):
        for n in flat_names:
            assert n in df.objects, f"Falta '{n}' en {FLAT_DOOR_BLEND}"
        dt.objects = list(flat_names)

    loaded = {n: o for n, o in zip(flat_names, dt.objects) if o is not None}
    added = list(set(bpy.data.objects) - before)
    for o in added:
        if o.name not in bpy.context.scene.collection.objects:
            bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.update()

    leaf_obj = loaded["tafla_przy"]
    leaf_pts = [leaf_obj.matrix_world @ v.co for v in leaf_obj.data.vertices]
    x_hinge_raw = max(p.x for p in leaf_pts)
    x_latch_raw = min(p.x for p in leaf_pts)
    y_mid_raw = 0.5 * (min(p.y for p in leaf_pts) + max(p.y for p in leaf_pts))
    z_bot_raw = min(p.z for p in leaf_pts)
    w_raw = x_hinge_raw - x_latch_raw
    h_raw = max(p.z for p in leaf_pts) - z_bot_raw

    def bake_mesh(src_obj: bpy.types.Object, new_name: str, xform_fn, flip_normals: bool = False) -> bpy.types.Mesh:
        bm = bmesh.new()
        bm.from_mesh(src_obj.data)
        mw = src_obj.matrix_world
        for v in bm.verts:
            v.co = Vector(xform_fn(mw @ v.co))
        if flip_normals:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(new_name)
        bm.to_mesh(me)
        bm.free()
        for m in src_obj.data.materials:
            me.materials.append(m)
        return me

    leaf_me = bake_mesh(
        leaf_obj,
        "_Comedor_Tpl_Door_Leaf",
        lambda w: ((x_hinge_raw - w.x) / w_raw, w.y - y_mid_raw, (w.z - z_bot_raw) / h_raw),
        flip_normals=True,
    )
    # Limpiar materiales originales de la hoja plantilla (evita referencias muertas a Wood048_4K_*)
    leaf_me.materials.clear()
    z_handle_ref = 1.00
    latch_parts = []
    for lname in ("klamka.004", "zamek.004", "item_0069365_swing-door_lock_t_right_t_opened_details_3.007"):
        lo = loaded[lname]
        me_l = bake_mesh(
            lo,
            f"_Comedor_Tpl_Latch_{lname[:10]}",
            lambda w: (x_latch_raw - w.x, w.y - y_mid_raw, (w.z - z_bot_raw) - z_handle_ref),
            flip_normals=True,
        )
        latch_parts.append(me_l)

    hinge_parts = []
    for hname in ("zawias.006", "zawias.007", "zawias.008"):
        ho = loaded[hname]
        h_pts = [ho.matrix_world @ v.co for v in ho.data.vertices]
        z_frac = (0.5 * (min(p.z for p in h_pts) + max(p.z for p in h_pts)) - z_bot_raw) / h_raw
        z_mid = 0.5 * (min(p.z for p in h_pts) + max(p.z for p in h_pts))
        me_h = bake_mesh(
            ho,
            f"_Comedor_Tpl_Hinge_{hname}",
            lambda w, zm=z_mid: (x_hinge_raw - w.x, w.y - y_mid_raw, w.z - zm),
            flip_normals=True,
        )
        hinge_parts.append((z_frac, me_h))

    for o in added:
        if o.name in bpy.data.objects:
            bpy.data.objects.remove(o, do_unlink=True)

    return {"leaf": leaf_me, "latch": latch_parts, "hinges": hinge_parts}


def spawn_bk_door_leaf(
    name: str,
    hinge_pt: Vector,
    z0: float,
    leaf_w: float,
    leaf_h: float,
    dir_u: Vector,
    leaf_mat: bpy.types.Material,
    door_tpl: dict[str, Any],
    col: bpy.types.Collection,
) -> None:
    u_n = Vector((dir_u.x, dir_u.y, 0.0)).normalized()
    v_n = Vector((-u_n.y, u_n.x, 0.0))
    basis = Matrix((
        (u_n.x, v_n.x, 0.0, hinge_pt.x),
        (u_n.y, v_n.y, 0.0, hinge_pt.y),
        (0.0,   0.0,   1.0, z0),
        (0.0,   0.0,   0.0, 1.0),
    ))

    me_leaf = door_tpl["leaf"].copy()
    me_leaf.materials.clear()
    me_leaf.materials.append(leaf_mat)
    ob_leaf = bpy.data.objects.new(f"{name}_Hoja", me_leaf)
    ob_leaf.matrix_world = basis @ Matrix.Diagonal((leaf_w, 1.0, leaf_h, 1.0))
    link_only(ob_leaf, col)

    m_latch = basis @ Matrix.Translation((leaf_w, 0.0, min(1.00, leaf_h * 0.48)))
    for idx, me_l in enumerate(door_tpl["latch"]):
        ob_l = bpy.data.objects.new(f"{name}_Herraje_{idx}", me_l)
        ob_l.matrix_world = m_latch
        link_only(ob_l, col)

    for idx, (z_frac, me_h) in enumerate(door_tpl["hinges"]):
        ob_h = bpy.data.objects.new(f"{name}_Bisagra_{idx}", me_h)
        ob_h.matrix_world = basis @ Matrix.Translation((0.0, 0.0, z_frac * leaf_h))
        link_only(ob_h, col)


# =============================================================================
# 3. PISOS Y URBANISMO EXTERIOR (ACERA + ESTACIONAMIENTO + CONTEXTO)
# =============================================================================
def build_floors_and_exterior(mats: dict[str, bpy.types.Material], col: bpy.types.Collection) -> None:
    m_porc = mats["porcelain_floor"]
    m_gran = mats["Bano_Piso_Granito_Gris"]
    m_sidewalk = mats["sidewalk"]
    m_parking = mats["parking"]
    m_yellow = mats["yellow_paint"]

    # Pisos interiores del Salón Comedor (sin solapamiento con el módulo sanitario)
    create_box("Piso_Salon_Principal", BATH_X_MAX, Y_MIN, -0.14, X_MAX, Y_MAX, Z_FLOOR, m_porc, col, uv_tile=TILE_PORCELAIN)
    create_box("Piso_Salon_Oeste_Sur", X_MIN, Y_MIN, -0.14, BATH_X_MAX, BATH_Y_S, Z_FLOOR, m_porc, col, uv_tile=TILE_PORCELAIN)
    create_box("Piso_Salon_Oeste_Norte", X_MIN, BATH_Y_N, -0.14, BATH_X_MAX, Y_MAX, Z_FLOOR, m_porc, col, uv_tile=TILE_PORCELAIN)

    # Pisos de Baño 1 (Sur) y Baño 2 (Norte) en granito gris institucional
    create_box("Piso_Bano1_Sur", X_MIN, BATH_Y_S, -0.14, BATH_X_MAX, BATH_Y_MID, Z_FLOOR, m_gran, col, uv_tile=TILE_GRANITE)
    create_box("Piso_Bano2_Norte", X_MIN, BATH_Y_MID, -0.14, BATH_X_MAX, BATH_Y_N, Z_FLOOR, m_gran, col, uv_tile=TILE_GRANITE)

    # Umbral de acceso Este (X in [15.45, 15.60], Y in [4.07, 5.88])
    create_box("Umbral_Acceso_Este", X_MAX, DOOR_E_Y1, -0.14, X_EXT_MAX, DOOR_E_Y2, Z_FLOOR, m_porc, col, uv_tile=TILE_PORCELAIN)

    # Base de cimentación perimetral bajo muros exteriores
    create_box("Base_Cimentacion_Comedor", X_EXT_MIN, Y_EXT_MIN, -0.30, X_EXT_MAX, Y_EXT_MAX, -0.14, m_sidewalk, col)

    # Acera exterior Este (X in [15.60, 17.45], Y in [-3.20, 13.15], Z in [-0.14, 0.00])
    create_box("Exterior_Acera_Este", X_EXT_MAX, -3.20, Z_PARKING, 17.45, 13.15, Z_FLOOR, m_sidewalk, col, uv_tile=1.5)
    # Juntas de dilatación sutiles en acera
    for jy in (-0.15, 3.30, 6.65, 10.10):
        create_box(f"Exterior_Acera_Junta_{jy:.1f}", X_EXT_MAX, jy - 0.006, Z_FLOOR - 0.002, 17.45, jy + 0.006, Z_FLOOR + 0.001, mats["RecP_Metal_Negro_Mate"], col)

    # Brocal amarillo vial (X in [17.45, 17.60], Z in [-0.14, 0.02])
    create_box("Exterior_Brocal_Amarillo", 17.45, -3.20, Z_PARKING, 17.60, 13.15, 0.02, m_yellow, col, bevel=0.015)

    # Estacionamiento de concreto frente al comedor (X in [17.60, 28.50], Z in [-0.30, -0.14])
    create_box("Exterior_Estacionamiento_Losa", 17.60, -5.00, -0.30, 28.50, 14.95, Z_PARKING, m_parking, col, uv_tile=2.5)
    # Suelo de contexto circundante (Oeste, Sur, Norte) para evitar fondo vacío bajo el edificio
    create_box("Exterior_Terreno_Contexto_O", -6.00, -5.00, -0.32, 17.60, 14.95, -0.145, m_parking, col, uv_tile=2.5)

    # Líneas divisorias amarillas de puestos de estacionamiento (4 puestos frente a fachada de 9.95 m)
    stall_ys = (-0.15, 2.38, 4.975, 7.57, 10.10)
    for idx, sy in enumerate(stall_ys):
        create_box(
            f"Exterior_Linea_Puesto_{idx+1}",
            17.68, sy - 0.055, Z_PARKING,
            22.60, sy + 0.055, Z_PARKING + 0.004,
            m_yellow, col,
        )

    # 4 Topes vehiculares amarillos centrados en cada puesto (X in [18.30, 18.50])
    wheel_stop_ys = (1.12, 3.68, 6.27, 8.83)
    for idx, wy in enumerate(wheel_stop_ys):
        create_box(
            f"Exterior_Tope_Vehicular_{idx+1}",
            18.32, wy - 0.72, Z_PARKING,
            18.50, wy + 0.72, Z_PARKING + 0.13,
            m_yellow, col, bevel=0.025,
        )


# =============================================================================
# 4. MUROS PERIMETRALES, MÓDULO SANITARIO, FACHADA ALTA, ALERO Y FLANCOS
# =============================================================================
def build_walls_and_facade(
    mats: dict[str, bpy.types.Material],
    col_walls: bpy.types.Collection,
    col_rodapies: bpy.types.Collection,
) -> None:
    m_white = mats["Pared_Pintura_Blanca_Cepillada"]
    m_stucco = mats["stucco_ext"]
    m_bath = mats["Bano_Pared_Mosaico_Crema"]
    m_band = mats["Bano_Pared_Azulejo_Franjas"]
    m_black = mats["RecP_Metal_Negro_Mate"]
    m_terra = mats["canopy_terracotta"]
    m_terra_u = mats["canopy_underside"]

    rod_h = 0.09
    rod_t = 0.008
    eps = 0.0005

    # --- 1. MURO SUR (Y in [-0.15, 0.00], X in [-0.15, 15.60], Z in [0.00, 3.75]) ---
    create_box(
        "Muro_Perimetral_Sur",
        X_EXT_MIN, Y_EXT_MIN, Z_FLOOR,
        X_EXT_MAX, Y_MIN, 3.75,
        m_stucco, col_walls, uv_tile=TILE_WALL,
        face_mats={"+Y": (m_white, TILE_WALL, TILE_WALL)},
    )
    create_box("Rodapie_Muro_Sur", X_MIN, Y_MIN + eps, Z_FLOOR, X_MAX, Y_MIN + eps + rod_t, rod_h, m_black, col_rodapies)

    # --- 2. MURO NORTE (Y in [9.95, 10.10], X in [-0.15, 15.60], Z in [0.00, 3.75]) ---
    create_box(
        "Muro_Perimetral_Norte",
        X_EXT_MIN, Y_MAX, Z_FLOOR,
        X_EXT_MAX, Y_EXT_MAX, 3.75,
        m_stucco, col_walls, uv_tile=TILE_WALL,
        face_mats={"-Y": (m_white, TILE_WALL, TILE_WALL)},
    )
    create_box("Rodapie_Muro_Norte", X_MIN, Y_MAX - eps - rod_t, Z_FLOOR, X_MAX, Y_MAX - eps, rod_h, m_black, col_rodapies)

    # --- 3. MURO OESTE (X in [-0.15, 0.00], Y in [0.00, 9.95], Z in [0.00, 3.75]) ---
    # Ventanas altas 2x2 en Y in [1.18, 2.28] y Y in [7.67, 8.77], Z in [1.75, 2.85]
    west_solid_spans = (
        ("Muro_Oeste_S1", 0.00, 1.18, 0.00, 3.75, m_white),
        ("Muro_Oeste_WinS_Antepecho", 1.18, 2.28, 0.00, 1.75, m_white),
        ("Muro_Oeste_WinS_Dintel", 1.18, 2.28, 2.85, 3.75, m_white),
        ("Muro_Oeste_S2", 2.28, BATH_Y_S, 0.00, 3.75, m_white),
        ("Muro_Oeste_Banos_Inf", BATH_Y_S, BATH_Y_N, 0.00, Z_BATH_CEIL, m_bath),
        ("Muro_Oeste_Banos_Sup", BATH_Y_S, BATH_Y_N, Z_BATH_CEIL, 3.75, m_white),
        ("Muro_Oeste_N1", BATH_Y_N, 7.67, 0.00, 3.75, m_white),
        ("Muro_Oeste_WinN_Antepecho", 7.67, 8.77, 0.00, 1.75, m_white),
        ("Muro_Oeste_WinN_Dintel", 7.67, 8.77, 2.85, 3.75, m_white),
        ("Muro_Oeste_N2", 8.77, Y_MAX, 0.00, 3.75, m_white),
    )
    for wname, y1, y2, z1, z2, mat_in in west_solid_spans:
        tu = TILE_BATH if mat_in == m_bath else TILE_WALL
        tv = 3.20 if mat_in == m_bath else TILE_WALL
        create_box(
            wname, X_EXT_MIN, y1, z1, X_MIN, y2, z2,
            m_stucco, col_walls, uv_tile=TILE_WALL,
            face_mats={"+X": (mat_in, tu, tv)},
        )
    # Rodapiés interiores en tramos salón del muro Oeste (fuera del módulo sanitario)
    create_box("Rodapie_Muro_Oeste_Sur", X_MIN + eps, Y_MIN, Z_FLOOR, X_MIN + eps + rod_t, BATH_Y_S - W_WALL, rod_h, m_black, col_rodapies)
    create_box("Rodapie_Muro_Oeste_Norte", X_MIN + eps, BATH_Y_N + W_WALL, Z_FLOOR, X_MIN + eps + rod_t, Y_MAX, rod_h, m_black, col_rodapies)

    # --- 4. MÓDULO SANITARIO (Zonas 2 y 3: X in [0.00, 1.50], Y in [3.47, 6.47]) ---
    # Muro Este del módulo (X in [1.50, 1.65], Y in [3.32, 6.62], Z in [0.00, 3.60])
    create_box(
        "Muro_ModuloBano_Este_Inf",
        BATH_X_MAX, BATH_Y_S - W_WALL, Z_FLOOR,
        BATH_X_MAX + W_WALL, BATH_Y_N + W_WALL, Z_BATH_CEIL,
        m_white, col_walls, uv_tile=TILE_WALL,
        face_mats={"-X": (m_bath, TILE_BATH, 3.20)},
    )
    create_box(
        "Muro_ModuloBano_Este_Sup",
        BATH_X_MAX, BATH_Y_S - W_WALL, Z_BATH_CEIL,
        BATH_X_MAX + W_WALL, BATH_Y_N + W_WALL, Z_CEIL_HALL,
        m_white, col_walls, uv_tile=TILE_WALL,
    )
    create_box(
        "Rodapie_ModuloBano_Este",
        BATH_X_MAX + W_WALL + eps, BATH_Y_S - W_WALL, Z_FLOOR,
        BATH_X_MAX + W_WALL + eps + rod_t, BATH_Y_N + W_WALL, rod_h,
        m_black, col_rodapies,
    )

    # Muro divisorio central entre Baño 1 (Sur) y Baño 2 (Norte)
    create_box(
        "Muro_ModuloBano_Divisor",
        X_MIN, BATH_Y_MID - W_WALL / 2, Z_FLOOR,
        BATH_X_MAX, BATH_Y_MID + W_WALL / 2, Z_BATH_CEIL,
        m_bath, col_walls, uv_tile=TILE_BATH, uv_tile_v=3.20,
    )

    # Muro Sur de Baño 1 (Y in [3.32, 3.47], vano puerta X in [0.05, 0.85], Z in [0.00, 2.10])
    create_box(
        "Muro_Bano1_Sur_JambaO", X_MIN, BATH_Y_S - W_WALL, Z_FLOOR, BATH_DOOR_X1, BATH_Y_S, Z_BATH_CEIL,
        m_white, col_walls, uv_tile=TILE_WALL, face_mats={"+Y": (m_bath, TILE_BATH, 3.20)},
    )
    create_box(
        "Muro_Bano1_Sur_Dintel_Inf", BATH_DOOR_X1, BATH_Y_S - W_WALL, Z_DOOR_TOP, BATH_DOOR_X2, BATH_Y_S, Z_BATH_CEIL,
        m_white, col_walls, uv_tile=TILE_WALL, face_mats={"+Y": (m_bath, TILE_BATH, 3.20)},
    )
    create_box(
        "Muro_Bano1_Sur_TramoE", BATH_DOOR_X2, BATH_Y_S - W_WALL, Z_FLOOR, BATH_X_MAX, BATH_Y_S, Z_BATH_CEIL,
        m_white, col_walls, uv_tile=TILE_WALL, face_mats={"+Y": (m_bath, TILE_BATH, 3.20)},
    )
    create_box(
        "Muro_Bano1_Sur_Sup", X_MIN, BATH_Y_S - W_WALL, Z_BATH_CEIL, BATH_X_MAX, BATH_Y_S, Z_CEIL_HALL,
        m_white, col_walls, uv_tile=TILE_WALL,
    )
    create_box(
        "Rodapie_Bano1_Sur_Ext", BATH_DOOR_X2, BATH_Y_S - W_WALL - eps - rod_t, Z_FLOOR,
        BATH_X_MAX + W_WALL, BATH_Y_S - W_WALL - eps, rod_h, m_black, col_rodapies,
    )

    # Muro Norte de Baño 2 (Y in [6.47, 6.62], vano puerta X in [0.05, 0.85], Z in [0.00, 2.10])
    create_box(
        "Muro_Bano2_Norte_JambaO", X_MIN, BATH_Y_N, Z_FLOOR, BATH_DOOR_X1, BATH_Y_N + W_WALL, Z_BATH_CEIL,
        m_white, col_walls, uv_tile=TILE_WALL, face_mats={"-Y": (m_bath, TILE_BATH, 3.20)},
    )
    create_box(
        "Muro_Bano2_Norte_Dintel_Inf", BATH_DOOR_X1, BATH_Y_N, Z_DOOR_TOP, BATH_DOOR_X2, BATH_Y_N + W_WALL, Z_BATH_CEIL,
        m_white, col_walls, uv_tile=TILE_WALL, face_mats={"-Y": (m_bath, TILE_BATH, 3.20)},
    )
    create_box(
        "Muro_Bano2_Norte_TramoE", BATH_DOOR_X2, BATH_Y_N, Z_FLOOR, BATH_X_MAX, BATH_Y_N + W_WALL, Z_BATH_CEIL,
        m_white, col_walls, uv_tile=TILE_WALL, face_mats={"-Y": (m_bath, TILE_BATH, 3.20)},
    )
    create_box(
        "Muro_Bano2_Norte_Sup", X_MIN, BATH_Y_N, Z_BATH_CEIL, BATH_X_MAX, BATH_Y_N + W_WALL, Z_CEIL_HALL,
        m_white, col_walls, uv_tile=TILE_WALL,
    )
    create_box(
        "Rodapie_Bano2_Norte_Ext", BATH_DOOR_X2, BATH_Y_N + W_WALL + eps, Z_FLOOR,
        BATH_X_MAX + W_WALL, BATH_Y_N + W_WALL + eps + rod_t, rod_h, m_black, col_rodapies,
    )

    # Cenefas decorativas de azulejo en Baño 1 y Baño 2 (offset 2 mm hacia adentro, sin Z-fighting)
    z_b1, z_b2 = 1.12, 1.38
    y_div_s = BATH_Y_MID - W_WALL / 2
    y_div_n = BATH_Y_MID + W_WALL / 2
    # Baño 1 (Sur)
    create_box("Bano1_Cenefa_Oeste", 0.002, BATH_Y_S + 0.01, z_b1, 0.006, y_div_s - 0.01, z_b2, m_band, col_walls, uv_tile=1.2)
    create_box("Bano1_Cenefa_Este", BATH_X_MAX - 0.006, BATH_Y_S + 0.01, z_b1, BATH_X_MAX - 0.002, y_div_s - 0.01, z_b2, m_band, col_walls, uv_tile=1.2)
    create_box("Bano1_Cenefa_Norte", 0.01, y_div_s - 0.006, z_b1, BATH_X_MAX - 0.01, y_div_s - 0.002, z_b2, m_band, col_walls, uv_tile=1.2)
    create_box("Bano1_Cenefa_Sur", BATH_DOOR_X2 + 0.01, BATH_Y_S + 0.002, z_b1, BATH_X_MAX - 0.01, BATH_Y_S + 0.006, z_b2, m_band, col_walls, uv_tile=1.2)
    # Baño 2 (Norte)
    create_box("Bano2_Cenefa_Oeste", 0.002, y_div_n + 0.01, z_b1, 0.006, BATH_Y_N - 0.01, z_b2, m_band, col_walls, uv_tile=1.2)
    create_box("Bano2_Cenefa_Este", BATH_X_MAX - 0.006, y_div_n + 0.01, z_b1, BATH_X_MAX - 0.002, BATH_Y_N - 0.01, z_b2, m_band, col_walls, uv_tile=1.2)
    create_box("Bano2_Cenefa_Sur", 0.01, y_div_n + 0.002, z_b1, BATH_X_MAX - 0.01, y_div_n + 0.006, z_b2, m_band, col_walls, uv_tile=1.2)
    create_box("Bano2_Cenefa_Norte", BATH_DOOR_X2 + 0.01, BATH_Y_N - 0.006, z_b1, BATH_X_MAX - 0.01, BATH_Y_N - 0.002, z_b2, m_band, col_walls, uv_tile=1.2)

    # --- 4B. HABITACIÓN CERRADA DE COCINA / CALENTAMIENTO (Esquina Sur-Este: X in [13.53, 15.44], Y in [0.00, 3.87]) ---
    # Respaldo interior Este detrás de Vidriera_Sur: cara +X oscura (sin brillo desde la calle), cara -X blanca interior
    create_box(
        "Muro_Cocina_Respaldo_Este",
        KITCH_X_IN_MAX, Y_MIN, Z_FLOOR,
        X_MAX - 0.01, KITCH_Y_IN_MAX + KITCH_W, Z_STOREFRONT_TOP,
        mats["neighbor_dark"], col_walls, uv_tile=TILE_WALL,
        face_mats={"-X": (m_white, TILE_WALL, TILE_WALL)},
    )
    # Muro Oeste de la habitación cerrada (X in [13.53, 13.65], Y in [0.00, 3.87])
    create_box(
        "Muro_Cocina_Oeste_Inf",
        KITCH_X_IN_MIN - KITCH_W, Y_MIN, Z_FLOOR,
        KITCH_X_IN_MIN, KITCH_Y_IN_MAX + KITCH_W, Z_KITCH_CEIL,
        m_white, col_walls, uv_tile=TILE_WALL,
    )
    create_box(
        "Muro_Cocina_Oeste_Sup",
        KITCH_X_IN_MIN - KITCH_W, Y_MIN, Z_KITCH_CEIL,
        KITCH_X_IN_MIN, KITCH_Y_IN_MAX + KITCH_W, Z_CEIL_HALL,
        m_white, col_walls, uv_tile=TILE_WALL,
    )
    # Muro Norte de la habitación cerrada (Y in [3.75, 3.87]) con vano puerta X in [13.78, 14.62], Z in [0.00, 2.10]
    create_box(
        "Muro_Cocina_Norte_JambaO",
        KITCH_X_IN_MIN, KITCH_Y_IN_MAX, Z_FLOOR,
        KITCH_DOOR_X1, KITCH_Y_IN_MAX + KITCH_W, Z_KITCH_CEIL,
        m_white, col_walls, uv_tile=TILE_WALL,
    )
    create_box(
        "Muro_Cocina_Norte_Dintel_Inf",
        KITCH_DOOR_X1, KITCH_Y_IN_MAX, Z_DOOR_TOP,
        KITCH_DOOR_X2, KITCH_Y_IN_MAX + KITCH_W, Z_KITCH_CEIL,
        m_white, col_walls, uv_tile=TILE_WALL,
    )
    create_box(
        "Muro_Cocina_Norte_TramoE",
        KITCH_DOOR_X2, KITCH_Y_IN_MAX, Z_FLOOR,
        KITCH_X_IN_MAX, KITCH_Y_IN_MAX + KITCH_W, Z_KITCH_CEIL,
        m_white, col_walls, uv_tile=TILE_WALL,
    )
    create_box(
        "Muro_Cocina_Norte_Sup",
        KITCH_X_IN_MIN, KITCH_Y_IN_MAX, Z_KITCH_CEIL,
        X_MAX - 0.01, KITCH_Y_IN_MAX + KITCH_W, Z_CEIL_HALL,
        m_white, col_walls, uv_tile=TILE_WALL,
    )
    # Rodapiés exteriores e interiores de la habitación de cocina
    create_box(
        "Rodapie_Cocina_Oeste_Ext",
        KITCH_X_IN_MIN - KITCH_W - eps - rod_t, Y_MIN, Z_FLOOR,
        KITCH_X_IN_MIN - KITCH_W - eps, KITCH_Y_IN_MAX + KITCH_W, rod_h,
        m_black, col_rodapies,
    )
    create_box(
        "Rodapie_Cocina_Norte_Ext_O",
        KITCH_X_IN_MIN - KITCH_W, KITCH_Y_IN_MAX + KITCH_W + eps, Z_FLOOR,
        KITCH_DOOR_X1, KITCH_Y_IN_MAX + KITCH_W + eps + rod_t, rod_h,
        m_black, col_rodapies,
    )
    create_box(
        "Rodapie_Cocina_Norte_Ext_E",
        KITCH_DOOR_X2, KITCH_Y_IN_MAX + KITCH_W + eps, Z_FLOOR,
        X_MAX, KITCH_Y_IN_MAX + KITCH_W + eps + rod_t, rod_h,
        m_black, col_rodapies,
    )
    create_box(
        "Rodapie_Cocina_Int_Oeste",
        KITCH_X_IN_MIN + eps, Y_MIN, Z_FLOOR,
        KITCH_X_IN_MIN + eps + rod_t, KITCH_Y_IN_MAX, rod_h,
        m_black, col_rodapies,
    )
    create_box(
        "Rodapie_Cocina_Int_Este",
        KITCH_X_IN_MAX - eps - rod_t, Y_MIN, Z_FLOOR,
        KITCH_X_IN_MAX - eps, KITCH_Y_IN_MAX, rod_h,
        m_black, col_rodapies,
    )
    create_box(
        "Rodapie_Cocina_Int_Norte_E",
        KITCH_DOOR_X2, KITCH_Y_IN_MAX - eps - rod_t, Z_FLOOR,
        KITCH_X_IN_MAX, KITCH_Y_IN_MAX - eps, rod_h,
        m_black, col_rodapies,
    )

    # --- 5. FACHADA ESTE (X in [15.45, 15.60], Z in [0.00, 2.98]) ---
    # Pilastras sólidas
    east_pilasters = (
        ("Fachada_Este_Pilastra_Sur", 0.00, 0.25),
        ("Fachada_Este_Pilastra_CentroS", 3.87, DOOR_E_Y1),
        ("Fachada_Este_Pilastra_CentroN", DOOR_E_Y2, 6.08),
        ("Fachada_Este_Pilastra_Norte", 9.70, Y_MAX),
    )
    for pname, y1, y2 in east_pilasters:
        create_box(
            pname, X_MAX, y1, Z_FLOOR, X_EXT_MAX, y2, Z_CANOPY_TOP,
            m_stucco, col_walls, uv_tile=TILE_WALL,
            face_mats={"-X": (m_white, TILE_WALL, TILE_WALL)},
        )

    # Antepechos bajos (Z in [0.00, 0.28]) bajo los dos ventanales frontales
    for sname, y1, y2 in (("Fachada_Este_Antepecho_Sur", 0.25, 3.87), ("Fachada_Este_Antepecho_Norte", 6.08, 9.70)):
        create_box(
            sname, X_MAX, y1, Z_FLOOR, X_EXT_MAX, y2, 0.28,
            m_stucco, col_walls, uv_tile=TILE_WALL,
            face_mats={"-X": (m_white, TILE_WALL, TILE_WALL)},
        )
    # Rodapiés interiores en cara Este (tramos sur fuera de cocina y norte de la fachada)
    create_box("Rodapie_Muro_Este_Sur", X_MAX - eps - rod_t, KITCH_Y_IN_MAX + KITCH_W, Z_FLOOR, X_MAX - eps, DOOR_E_Y1, rod_h, m_black, col_rodapies)
    create_box("Rodapie_Muro_Este_Norte", X_MAX - eps - rod_t, DOOR_E_Y2, Z_FLOOR, X_MAX - eps, Y_MAX, rod_h, m_black, col_rodapies)

    # Dinteles sobre ventanales y puerta doble (Z in [2.68, 2.98])
    for lname, y1, y2 in (
        ("Fachada_Este_Dintel_Sur", 0.25, 3.87),
        ("Fachada_Este_Dintel_Puerta", DOOR_E_Y1, DOOR_E_Y2),
        ("Fachada_Este_Dintel_Norte", 6.08, 9.70),
    ):
        create_box(
            lname, X_MAX, y1, Z_STOREFRONT_TOP, X_EXT_MAX, y2, Z_CANOPY_TOP,
            m_stucco, col_walls, uv_tile=TILE_WALL,
            face_mats={"-X": (m_white, TILE_WALL, TILE_WALL)},
        )

    # Parapeto superior blanco monumental (X in [15.45, 15.60], Y in [-0.15, 10.10], Z in [2.98, 5.65])
    create_box(
        "Fachada_Este_Parapeto_Blanco",
        X_MAX, Y_EXT_MIN, Z_CANOPY_TOP,
        X_EXT_MAX, Y_EXT_MAX, Z_PARAPET_TOP,
        m_stucco, col_walls, uv_tile=1.5,
        face_mats={"-X": (m_white, TILE_WALL, TILE_WALL)},
    )
    # Retornos laterales del parapeto y cubierta superior de remate
    create_box("Cubierta_Losa_Superior", X_EXT_MIN, Y_EXT_MIN, 3.75, X_MAX, Y_EXT_MAX, Z_ROOF_TOP, m_stucco, col_walls)
    create_box("Parapeto_Retorno_Sur", X_EXT_MIN, Y_EXT_MIN, Z_ROOF_TOP, X_MAX, Y_MIN, 4.35, m_stucco, col_walls)
    create_box("Parapeto_Retorno_Norte", X_EXT_MIN, Y_MAX, Z_ROOF_TOP, X_MAX, Y_EXT_MAX, 4.35, m_stucco, col_walls)
    create_box("Parapeto_Retorno_Oeste", X_EXT_MIN, Y_MIN, Z_ROOF_TOP, X_MIN, Y_MAX, 4.35, m_stucco, col_walls)

    # --- 6. ALERO EXTERIOR ROJO TERRACOTA (Propuesta/24.png) ---
    create_box("Alero_Terracota_Placa", X_EXT_MAX, -3.20, Z_CANOPY_BOT + 0.04, 16.82, 13.15, Z_CANOPY_TOP, m_terra, col_walls)
    create_box("Alero_Terracota_Frente", 16.74, -3.20, Z_CANOPY_BOT - 0.02, 16.84, 13.15, Z_CANOPY_TOP + 0.02, m_terra, col_walls)
    # Correas estructurales visibles bajo el alero
    for ri in range(16):
        ry = -2.80 + ri * 1.05
        create_box(f"Alero_Correa_{ri+1:02d}", X_EXT_MAX, ry - 0.03, Z_CANOPY_BOT - 0.01, 16.74, ry + 0.03, Z_CANOPY_BOT + 0.04, m_terra_u, col_walls)

    # --- 7. FLANCOS CONTEXTUALES DE LOCALES ADYACENTES (Encuadre Propuesta/24.png) ---
    # Local vecino Sur (oscuro con franja amarilla arriba/abajo, idéntico a 24.png izquierda)
    create_box("Vecino_Sur_Fachada_Sup", 15.35, -3.20, Z_CANOPY_TOP, 15.58, Y_EXT_MIN, 5.55, mats["neighbor_dark"], col_walls)
    create_box("Vecino_Sur_Franja_Top", 15.35, -3.20, 5.55, 15.60, Y_EXT_MIN, 5.72, mats["neighbor_yellow"], col_walls)
    create_box("Vecino_Sur_Franja_Bot", 15.35, -3.20, Z_CANOPY_TOP, 15.60, Y_EXT_MIN, Z_CANOPY_TOP + 0.16, mats["neighbor_yellow"], col_walls)
    create_box("Vecino_Sur_Vidriera", 15.35, -3.20, Z_FLOOR, 15.54, Y_EXT_MIN, Z_CANOPY_BOT, mats["storefront_glass"], col_walls)
    create_box("Vecino_Sur_Fondo", 13.50, -3.20, Z_FLOOR, 15.35, Y_EXT_MIN, Z_CANOPY_BOT, mats["neighbor_dark"], col_walls)

    # Local vecino Norte (parapeto gris claro más bajo, idéntico a 24.png derecha)
    create_box("Vecino_Norte_Fachada_Sup", 15.30, Y_EXT_MAX, Z_CANOPY_TOP, 15.52, 13.15, 4.45, mats["neighbor_light"], col_walls)
    create_box("Vecino_Norte_Vidriera", 15.35, Y_EXT_MAX, Z_FLOOR, 15.50, 13.15, Z_CANOPY_BOT, mats["storefront_glass"], col_walls)
    create_box("Vecino_Norte_Marco_M", 15.48, 11.45, Z_FLOOR, 15.54, 11.53, Z_CANOPY_BOT, mats["alu_silver"], col_walls)
    create_box("Vecino_Norte_Fondo", 13.50, Y_EXT_MAX, Z_FLOOR, 15.35, 13.15, Z_CANOPY_BOT, mats["neighbor_dark"], col_walls)


# =============================================================================
# 5. CARPINTERÍA: ACCESO DOBLE ESTE, VIDRIERAS + REJAS, PUERTAS BAÑO, VENTANAS OESTE
# =============================================================================
def build_doors_and_windows(
    mats: dict[str, bpy.types.Material],
    door_tpl: dict[str, Any],
    col: bpy.types.Collection,
) -> None:
    m_alu_blk = mats["Puerta_BK_Marco_Aluminio_Negro"]
    m_alu_sil = mats["alu_silver"]
    m_glass_dark = mats["storefront_glass"]
    m_glass_clr = mats["Puerta_BK_Vidrio_Claro"]
    m_white_door = mats["Puerta_BK_Blanca_Satinada"]
    m_chrome = mats["chrome"]

    # --- 1. VIDRIERAS FRONTALES ESTE (Sur Y=[0.25, 3.87], Norte Y=[6.08, 9.70], Z=[0.28, 2.68]) ---
    for tag, y1, y2 in (("Sur", 0.25, 3.87), ("Norte", 6.08, 9.70)):
        ym = 0.5 * (y1 + y2)
        ft = 0.050
        x_mid = 15.525
        # Marco perimetral aluminio negro mate
        create_box(f"Vidriera_{tag}_Bot", x_mid - 0.045, y1, 0.28, x_mid + 0.045, y2, 0.28 + ft, m_alu_blk, col)
        create_box(f"Vidriera_{tag}_Top", x_mid - 0.045, y1, Z_STOREFRONT_TOP - ft, x_mid + 0.045, y2, Z_STOREFRONT_TOP, m_alu_blk, col)
        create_box(f"Vidriera_{tag}_L", x_mid - 0.045, y1, 0.28 + ft, x_mid + 0.045, y1 + ft, Z_STOREFRONT_TOP - ft, m_alu_blk, col)
        create_box(f"Vidriera_{tag}_R", x_mid - 0.045, y2 - ft, 0.28 + ft, x_mid + 0.045, y2, Z_STOREFRONT_TOP - ft, m_alu_blk, col)
        # Parteluz central vertical
        create_box(f"Vidriera_{tag}_Mul", x_mid - 0.035, ym - 0.025, 0.28 + ft, x_mid + 0.035, ym + 0.025, Z_STOREFRONT_TOP - ft, m_alu_blk, col)
        # Panel de vidrio polarizado
        create_box(f"Vidriera_{tag}_Vidrio", x_mid - 0.005, y1 + ft, 0.28 + ft, x_mid + 0.005, y2 - ft, Z_STOREFRONT_TOP - ft, m_glass_dark, col)

        # Reja protectora metálica negra mate (barrotes verticales cada ~13.5 cm + 3 travesaños horizontales)
        x_reja = x_mid + 0.032
        n_bars = 24
        for bi in range(1, n_bars):
            by = y1 + ft + (y2 - y1 - 2 * ft) * (bi / n_bars)
            if abs(by - ym) < 0.045:
                continue
            create_box(f"Vidriera_{tag}_BarV_{bi:02d}", x_reja - 0.007, by - 0.007, 0.28 + ft, x_reja + 0.007, by + 0.007, Z_STOREFRONT_TOP - ft, m_alu_blk, col)
        for hi, hz in enumerate((0.88, 1.48, 2.08), start=1):
            create_box(f"Vidriera_{tag}_BarH_{hi}", x_reja - 0.008, y1 + ft, hz - 0.008, x_reja + 0.008, y2 - ft, hz + 0.008, m_alu_blk, col)

    # --- 2. ACCESO PRINCIPAL DOBLE HOJA ESTE (Zona 4: Y in [4.07, 5.88], Z in [0.00, 2.10] + Montante [2.10, 2.68]) ---
    x_door = 15.525
    y_mid_e = 0.5 * (DOOR_E_Y1 + DOOR_E_Y2)  # 4.975
    # Marco exterior de aluminio plata satinado del vano puerta doble
    create_box("AccesoEste_Marco_S", x_door - 0.050, DOOR_E_Y1, 0.00, x_door + 0.050, DOOR_E_Y1 + 0.040, Z_STOREFRONT_TOP, m_alu_sil, col)
    create_box("AccesoEste_Marco_N", x_door - 0.050, DOOR_E_Y2 - 0.040, 0.00, x_door + 0.050, DOOR_E_Y2, Z_STOREFRONT_TOP, m_alu_sil, col)
    create_box("AccesoEste_Marco_Transom", x_door - 0.050, DOOR_E_Y1 + 0.040, Z_DOOR_TOP, x_door + 0.050, DOOR_E_Y2 - 0.040, Z_DOOR_TOP + 0.050, m_alu_sil, col)
    create_box("AccesoEste_Marco_Top", x_door - 0.050, DOOR_E_Y1 + 0.040, Z_STOREFRONT_TOP - 0.045, x_door + 0.050, DOOR_E_Y2 - 0.040, Z_STOREFRONT_TOP, m_alu_blk, col)

    # Montante de vidrio superior (Z in [2.15, 2.635])
    create_box("AccesoEste_Montante_Vidrio", x_door - 0.005, DOOR_E_Y1 + 0.040, Z_DOOR_TOP + 0.050, x_door + 0.005, DOOR_E_Y2 - 0.040, Z_STOREFRONT_TOP - 0.045, m_glass_dark, col)
    for bi in range(1, 12):
        by = DOOR_E_Y1 + 0.040 + (DOOR_E_Y2 - DOOR_E_Y1 - 0.080) * (bi / 12)
        create_box(f"AccesoEste_Montante_Bar_{bi:02d}", x_door + 0.025, by - 0.006, Z_DOOR_TOP + 0.050, x_door + 0.037, by + 0.006, Z_STOREFRONT_TOP - 0.045, m_alu_blk, col)

    # Dos hojas comerciales simétricas de puerta doble (aluminio plata + vidrio polarizado + reja + tiradores)
    for ltag, ly1, ly2, handle_y in (
        ("Hoja_Sur", DOOR_E_Y1 + 0.044, y_mid_e - 0.005, y_mid_e - 0.085),
        ("Hoja_Norte", y_mid_e + 0.005, DOOR_E_Y2 - 0.044, y_mid_e + 0.085),
    ):
        st = 0.055  # montante lateral de hoja
        bt = 0.095  # zócalo inferior de hoja
        tt = 0.065  # cabezal de hoja
        # Bastidor de aluminio anodizado plata
        create_box(f"AccesoEste_{ltag}_Stile1", x_door - 0.024, ly1, 0.008, x_door + 0.024, ly1 + st, Z_DOOR_TOP - 0.006, m_alu_sil, col)
        create_box(f"AccesoEste_{ltag}_Stile2", x_door - 0.024, ly2 - st, 0.008, x_door + 0.024, ly2, Z_DOOR_TOP - 0.006, m_alu_sil, col)
        create_box(f"AccesoEste_{ltag}_BotRail", x_door - 0.024, ly1 + st, 0.008, x_door + 0.024, ly2 - st, 0.008 + bt, m_alu_sil, col)
        create_box(f"AccesoEste_{ltag}_TopRail", x_door - 0.024, ly1 + st, Z_DOOR_TOP - 0.006 - tt, x_door + 0.024, ly2 - st, Z_DOOR_TOP - 0.006, m_alu_sil, col)
        # Vidrio de hoja
        create_box(f"AccesoEste_{ltag}_Vidrio", x_door - 0.005, ly1 + st, 0.008 + bt, x_door + 0.005, ly2 - st, Z_DOOR_TOP - 0.006 - tt, m_glass_dark, col)
        # Reja integrada dentro de la hoja
        for bi in range(1, 6):
            by = ly1 + st + (ly2 - ly1 - 2 * st) * (bi / 6)
            create_box(f"AccesoEste_{ltag}_RejaV_{bi}", x_door + 0.015, by - 0.005, 0.008 + bt, x_door + 0.025, by + 0.005, Z_DOOR_TOP - 0.006 - tt, m_alu_blk, col)
        for hi, hz in enumerate((0.68, 1.32), start=1):
            create_box(f"AccesoEste_{ltag}_RejaH_{hi}", x_door + 0.014, ly1 + st, hz - 0.006, x_door + 0.026, ly2 - st, hz + 0.006, m_alu_blk, col)
        # Tirador vertical tipo D en acero inoxidable (ambas caras)
        for side_tag, sx_sign in (("Ext", 1.0), ("Int", -1.0)):
            hx_bar = x_door + sx_sign * 0.068
            create_cyl(f"AccesoEste_{ltag}_Tirador_{side_tag}", hx_bar, handle_y, 0.94, 1.24, 0.011, m_chrome, col, segs=16)
            for sz in (0.97, 1.21):
                create_box(
                    f"AccesoEste_{ltag}_Sop_{side_tag}_{sz:.2f}",
                    min(x_door + sx_sign * 0.024, hx_bar), handle_y - 0.009, sz - 0.009,
                    max(x_door + sx_sign * 0.024, hx_bar), handle_y + 0.009, sz + 0.009,
                    m_chrome, col,
                )

    # --- 3. PUERTAS BLENDERKIT 3D PARA BAÑO 1 (SUR) Y BAÑO 2 (NORTE) ---
    jt = 0.038
    fw_ext = 0.5 * W_WALL + 0.008
    bath_doors = (
        ("Bano1_Sur", Vector((0.0, BATH_Y_S - 0.5 * W_WALL, 0.0)), Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)), +1.0, 32.0),
        ("Bano2_Norte", Vector((0.0, BATH_Y_N + 0.5 * W_WALL, 0.0)), Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)), -1.0, 32.0),
    )
    for dtag, origin, u_v, v_v, swing_sgn, open_deg in bath_doors:
        s1, s2 = BATH_DOOR_X1, BATH_DOOR_X2
        create_oriented_box(f"Marco_{dtag}_J1", origin, u_v, v_v, s1, s1 + jt, -fw_ext, fw_ext, Z_FLOOR, Z_DOOR_TOP - jt, m_white_door, col)
        create_oriented_box(f"Marco_{dtag}_J2", origin, u_v, v_v, s2 - jt, s2, -fw_ext, fw_ext, Z_FLOOR, Z_DOOR_TOP - jt, m_white_door, col)
        create_oriented_box(f"Marco_{dtag}_Top", origin, u_v, v_v, s1, s2, -fw_ext, fw_ext, Z_DOOR_TOP - jt, Z_DOOR_TOP, m_white_door, col)

        clear_s1 = s1 + jt + 0.003
        clear_s2 = s2 - jt - 0.003
        leaf_w = clear_s2 - clear_s1
        leaf_h = (Z_DOOR_TOP - jt) - Z_FLOOR - 0.005
        hinge_pt = origin + u_v * clear_s1 + v_v * (swing_sgn * 0.035)
        ang = math.radians(open_deg)
        dir_u = u_v * math.cos(ang) + v_v * (swing_sgn * math.sin(ang))
        spawn_bk_door_leaf(
            f"Puerta_{dtag}",
            hinge_pt, Z_FLOOR + 0.004, leaf_w, leaf_h, dir_u, m_white_door, door_tpl, col,
        )

    # --- 3B. PUERTA BLENDERKIT 3D PARA HABITACIÓN CERRADA DE COCINA / CALENTAMIENTO ---
    fw_k = 0.5 * KITCH_W + 0.008
    k_origin = Vector((0.0, KITCH_Y_IN_MAX + 0.5 * KITCH_W, 0.0))
    k_u = Vector((1.0, 0.0, 0.0))
    k_v = Vector((0.0, 1.0, 0.0))
    create_oriented_box("Marco_Cocina_J1", k_origin, k_u, k_v, KITCH_DOOR_X1, KITCH_DOOR_X1 + jt, -fw_k, fw_k, Z_FLOOR, Z_DOOR_TOP - jt, m_white_door, col)
    create_oriented_box("Marco_Cocina_J2", k_origin, k_u, k_v, KITCH_DOOR_X2 - jt, KITCH_DOOR_X2, -fw_k, fw_k, Z_FLOOR, Z_DOOR_TOP - jt, m_white_door, col)
    create_oriented_box("Marco_Cocina_Top", k_origin, k_u, k_v, KITCH_DOOR_X1, KITCH_DOOR_X2, -fw_k, fw_k, Z_DOOR_TOP - jt, Z_DOOR_TOP, m_white_door, col)

    k_clear_s1 = KITCH_DOOR_X1 + jt + 0.003
    k_clear_s2 = KITCH_DOOR_X2 - jt - 0.003
    k_leaf_w = k_clear_s2 - k_clear_s1
    k_leaf_h = (Z_DOOR_TOP - jt) - Z_FLOOR - 0.005
    k_hinge_pt = k_origin + k_u * k_clear_s1 + k_v * (-1.0 * 0.035)
    k_ang = math.radians(68.0)
    k_dir_u = k_u * math.cos(k_ang) + k_v * (-1.0 * math.sin(k_ang))
    spawn_bk_door_leaf(
        "Puerta_Cocina",
        k_hinge_pt, Z_FLOOR + 0.004, k_leaf_w, k_leaf_h, k_dir_u, m_white_door, door_tpl, col,
    )

    # --- 4. VENTANAS ALTAS 2x2 EN MURO OESTE (Propuesta/25.png + IMG_5861.png) ---
    for wtag, wy1, wy2 in (("Oeste_Sur", 1.18, 2.28), ("Oeste_Norte", 7.67, 8.77)):
        wz1, wz2 = 1.75, 2.85
        wym = 0.5 * (wy1 + wy2)
        wzm = 0.5 * (wz1 + wz2)
        ft = 0.048
        wx0, wx1 = -0.115, -0.025
        # Marco blanco satinado
        create_box(f"Win_{wtag}_Bot", wx0, wy1, wz1, wx1, wy2, wz1 + ft, m_white_door, col)
        create_box(f"Win_{wtag}_Top", wx0, wy1, wz2 - ft, wx1, wy2, wz2, m_white_door, col)
        create_box(f"Win_{wtag}_L", wx0, wy1, wz1 + ft, wx1, wy1 + ft, wz2 - ft, m_white_door, col)
        create_box(f"Win_{wtag}_R", wx0, wy2 - ft, wz1 + ft, wx1, wy2, wz2 - ft, m_white_door, col)
        # Cruz interior 2x2
        create_box(f"Win_{wtag}_MulV", wx0 + 0.015, wym - 0.018, wz1 + ft, wx1 - 0.015, wym + 0.018, wz2 - ft, m_white_door, col)
        create_box(f"Win_{wtag}_MulH", wx0 + 0.015, wy1 + ft, wzm - 0.018, wx1 - 0.015, wy2 - ft, wzm + 0.018, m_white_door, col)
        # Vidrio claro
        create_box(f"Win_{wtag}_Vidrio", -0.074, wy1 + ft, wz1 + ft, -0.066, wy2 - ft, wz2 - ft, m_glass_clr, col)


# =============================================================================
# 6. CIELORRASOS, FOSEADO PERIMETRAL LED 3000K Y LUMINARIAS (Propuesta/25.png)
# =============================================================================
def build_ceilings_and_lights(
    mats: dict[str, bpy.types.Material],
    col_ceil: bpy.types.Collection,
    col_lights: bpy.types.Collection,
) -> None:
    m_ceil = mats["RecP_Techo_Blanco_Mate"]
    m_cove = mats["led_cove_warm"]
    m_down = mats["led_downlight"]
    m_led_can = mats["led_canopy"]

    cove_w = 0.18
    kx_cove = KITCH_X_IN_MIN - KITCH_W - cove_w   # 13.35
    ky_cove = KITCH_Y_IN_MAX + KITCH_W + cove_w   # 4.05
    # Placa principal suspendida del salón comedor (Z in [3.60, 3.68]) con foseado perimetral de 18 cm
    # Segmentada limpiamente sin solapar el módulo sanitario Oeste ni el cuarto cerrado de cocina Sur-Este
    create_box("Techo_Salon_Principal", BATH_X_MAX + W_WALL + cove_w, cove_w, Z_CEIL_HALL, kx_cove, Y_MAX - cove_w, Z_CEIL_HALL + 0.08, m_ceil, col_ceil)
    create_box("Techo_Salon_Este_Norte", kx_cove, ky_cove, Z_CEIL_HALL, X_MAX - cove_w, Y_MAX - cove_w, Z_CEIL_HALL + 0.08, m_ceil, col_ceil)
    create_box("Techo_Salon_Oeste_Sur", cove_w, cove_w, Z_CEIL_HALL, BATH_X_MAX + W_WALL + cove_w, BATH_Y_S - W_WALL - cove_w, Z_CEIL_HALL + 0.08, m_ceil, col_ceil)
    create_box("Techo_Salon_Oeste_Norte", cove_w, BATH_Y_N + W_WALL + cove_w, Z_CEIL_HALL, BATH_X_MAX + W_WALL + cove_w, Y_MAX - cove_w, Z_CEIL_HALL + 0.08, m_ceil, col_ceil)

    # Tapa superior continua del foseado (Z in [3.74, 3.78]) cerrando todo el techo
    create_box("Techo_Foseado_Fondo_Superior", X_MIN, Y_MIN, Z_COVE_TOP, X_MAX, Y_MAX, 3.78, m_ceil, col_ceil)

    # Cintas físicas de LED neón-flex cálido 3000K ocultas en los foseados perimetrales
    cove_strips = (
        ("Cove_Sur", cove_w, cove_w - 0.025, kx_cove, cove_w - 0.003),
        ("Cove_Norte", cove_w, Y_MAX - cove_w + 0.003, X_MAX - cove_w, Y_MAX - cove_w + 0.025),
        ("Cove_Este", X_MAX - cove_w + 0.003, ky_cove, X_MAX - cove_w + 0.025, Y_MAX - cove_w),
        ("Cove_Cocina_O", kx_cove + 0.003, cove_w, kx_cove + 0.025, ky_cove),
        ("Cove_Cocina_N", kx_cove, ky_cove - 0.025, X_MAX - cove_w, ky_cove - 0.003),
        ("Cove_Oeste_Sur", cove_w - 0.025, cove_w, cove_w - 0.003, BATH_Y_S - W_WALL - cove_w),
        ("Cove_Oeste_Norte", cove_w - 0.025, BATH_Y_N + W_WALL + cove_w, cove_w - 0.003, Y_MAX - cove_w),
        ("Cove_ModuloBano_E", BATH_X_MAX + W_WALL + cove_w - 0.025, BATH_Y_S - W_WALL - cove_w, BATH_X_MAX + W_WALL + cove_w - 0.003, BATH_Y_N + W_WALL + cove_w),
    )
    for cname, x1, y1, x2, y2 in cove_strips:
        create_box(f"LED_{cname}", x1, y1, Z_CEIL_HALL + 0.055, x2, y2, Z_CEIL_HALL + 0.082, m_cove, col_ceil)

    # Luces de área cálidas en los foseados laterales (bañan suavemente los muros Sur, Norte, Oeste y Cocina)
    cove_lights = (
        ("Luz_Cove_Sur", (6.75, 0.14, Z_CEIL_HALL + 0.09), (12.60, 0.12), 46.0),
        ("Luz_Cove_Norte", (7.80, 9.81, Z_CEIL_HALL + 0.09), (14.40, 0.12), 52.0),
        ("Luz_Cove_Oeste_S", (0.14, 1.66, Z_CEIL_HALL + 0.09), (0.12, 2.90), 22.0),
        ("Luz_Cove_Oeste_N", (0.14, 8.28, Z_CEIL_HALL + 0.09), (0.12, 2.90), 22.0),
        ("Luz_Cove_ModuloE", (1.76, 4.97, Z_CEIL_HALL + 0.09), (0.12, 3.20), 26.0),
        ("Luz_Cove_CocinaO", (13.43, 2.00, Z_CEIL_HALL + 0.09), (0.12, 3.60), 26.0),
        ("Luz_Cove_CocinaN", (14.40, 3.96, Z_CEIL_HALL + 0.09), (1.80, 0.12), 16.0),
    )
    for lname, loc, (sx, sy), power in cove_lights:
        ld = bpy.data.lights.new(name=lname, type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        ld.energy = power
        ld.color = (1.0, 0.78, 0.46)
        lo = bpy.data.objects.new(lname, ld)
        lo.location = loc
        link_only(lo, col_lights)

    # 14 Luminarias circulares empotradas trimless en el salón abierto (3 filas × 5 columnas menos la del cuarto cocina)
    dl_xs = (2.85, 5.65, 8.45, 11.25, 14.05)
    dl_ys = (2.05, 4.975, 7.90)
    idx_dl = 0
    for dx in dl_xs:
        for dy in dl_ys:
            if dx > 13.30 and dy < 4.05:
                continue
            idx_dl += 1
            # Aro blanco fino + difusor circular luminoso a ras de cielorraso
            create_cyl(f"Downlight_Aro_{idx_dl:02d}", dx, dy, Z_CEIL_HALL - 0.004, Z_CEIL_HALL + 0.005, 0.095, m_ceil, col_ceil, segs=24)
            create_cyl(f"Downlight_Dif_{idx_dl:02d}", dx, dy, Z_CEIL_HALL - 0.006, Z_CEIL_HALL + 0.002, 0.075, m_down, col_ceil, segs=24)
            ld = bpy.data.lights.new(name=f"Luz_Downlight_{idx_dl:02d}", type="AREA")
            ld.shape = "DISK"
            ld.size = 0.22
            ld.energy = 38.0
            ld.color = (1.0, 0.94, 0.85)
            lo = bpy.data.objects.new(f"Luz_Downlight_{idx_dl:02d}", ld)
            lo.location = (dx, dy, Z_CEIL_HALL - 0.025)
            link_only(lo, col_lights)

    # Cielorraso y 2 luminarias dedicadas de la Habitación Cerrada de Cocina / Calentamiento (Z = 2.60 m)
    create_box("Techo_Cuarto_Cocina", KITCH_X_IN_MIN, Y_MIN, Z_KITCH_CEIL, KITCH_X_IN_MAX, KITCH_Y_IN_MAX, Z_KITCH_CEIL + 0.08, m_ceil, col_ceil)
    for ki, (kx_l, ky_l) in enumerate(((14.50, 2.75), (14.50, 1.10)), start=1):
        create_cyl(f"Downlight_Cocina_{ki}_Aro", kx_l, ky_l, Z_KITCH_CEIL - 0.004, Z_KITCH_CEIL + 0.004, 0.095, m_ceil, col_ceil, segs=20)
        create_cyl(f"Downlight_Cocina_{ki}_Dif", kx_l, ky_l, Z_KITCH_CEIL - 0.006, Z_KITCH_CEIL + 0.002, 0.075, m_down, col_ceil, segs=20)
        ld_k = bpy.data.lights.new(name=f"Luz_Cocina_{ki}", type="AREA")
        ld_k.shape = "DISK"
        ld_k.size = 0.36
        ld_k.energy = 32.0
        ld_k.color = (1.0, 0.95, 0.88)
        lo_k = bpy.data.objects.new(f"Luz_Cocina_{ki}", ld_k)
        lo_k.location = (kx_l, ky_l, Z_KITCH_CEIL - 0.025)
        link_only(lo_k, col_lights)

    # Cielorrasos y luminarias dedicadas de Baño 1 (Sur) y Baño 2 (Norte) a Z = 2.60 m
    for btag, by1, by2 in (("Bano1_Sur", BATH_Y_S, BATH_Y_MID - W_WALL / 2), ("Bano2_Norte", BATH_Y_MID + W_WALL / 2, BATH_Y_N)):
        create_box(f"Techo_{btag}", X_MIN, by1, Z_BATH_CEIL, BATH_X_MAX, by2, Z_BATH_CEIL + 0.08, m_ceil, col_ceil)
        bx_c, by_c = 0.75, 0.5 * (by1 + by2)
        create_cyl(f"Downlight_{btag}_Dif", bx_c, by_c, Z_BATH_CEIL - 0.005, Z_BATH_CEIL + 0.002, 0.085, m_down, col_ceil, segs=20)
        ld = bpy.data.lights.new(name=f"Luz_{btag}", type="AREA")
        ld.shape = "DISK"
        ld.size = 0.35
        ld.energy = 28.0
        ld.color = (1.0, 0.95, 0.88)
        lo = bpy.data.objects.new(f"Luz_{btag}", ld)
        lo.location = (bx_c, by_c, Z_BATH_CEIL - 0.025)
        link_only(lo, col_lights)

    # Barra lineal LED cálida 3000K bajo el alero rojo terracota exterior (Propuesta/24.png)
    create_box("LED_Alero_Exterior_Barra", 15.72, 0.05, Z_CANOPY_BOT - 0.028, 15.77, 9.90, Z_CANOPY_BOT - 0.004, m_led_can, col_ceil)
    ld_ext = bpy.data.lights.new(name="Luz_Alero_Exterior_LED", type="AREA")
    ld_ext.shape = "RECTANGLE"
    ld_ext.size = 0.14
    ld_ext.size_y = 9.70
    ld_ext.energy = 180.0
    ld_ext.color = (1.0, 0.76, 0.44)
    lo_ext = bpy.data.objects.new("Luz_Alero_Exterior_LED", ld_ext)
    lo_ext.location = (15.75, 4.975, Z_CANOPY_BOT - 0.04)
    link_only(lo_ext, col_lights)


# =============================================================================
# 7. PLANTILLAS 100% BLENDERKIT DE MOBILIARIO DE COMEDOR Y SANITARIOS
# =============================================================================
def load_bk_v36_meshes(blend_path: Path) -> list[bpy.types.Object]:
    """Importa los objetos MESH reales de un .blend BlenderKit (filtrando backdrops) con transformaciones horneadas."""
    assert blend_path.exists(), f"Falta plantilla BlenderKit: {blend_path}"
    before = set(bpy.data.objects)
    with bpy.data.libraries.load(str(blend_path), link=False) as (df, dt):
        dt.objects = list(df.objects)
    added = list(set(bpy.data.objects) - before)
    tmp_col = bpy.data.collections.new("_Tmp_BK_Load")
    bpy.context.scene.collection.children.link(tmp_col)
    for o in added:
        link_only(o, tmp_col)
    bpy.context.view_layer.update()

    backdrop_prefixes = ("plane", "backdrop", "studio", "background", "shadow_catcher", "ground", "floor")
    mesh_objs: list[bpy.types.Object] = []
    for o in added:
        if o.type == "MESH" and o.data and len(o.data.vertices) > 0 and len(o.data.polygons) > 0:
            pts = [o.matrix_world @ v.co for v in o.data.vertices]
            sx = max(p.x for p in pts) - min(p.x for p in pts)
            sy = max(p.y for p in pts) - min(p.y for p in pts)
            sz = max(p.z for p in pts) - min(p.z for p in pts)
            nm = o.name.lower()
            is_bg = (
                (nm.startswith(backdrop_prefixes) and (sx > 0.6 or sy > 0.6) and min(sx, sy, sz) < 0.05)
                or (nm.startswith("circle") and sz < 0.02 and sx > 0.4 and sy > 0.4)
                or (max(sx, sy) > 2.5 and sz < 0.05 and len(o.data.polygons) < 50)
            )
            if is_bg:
                continue
            mw = o.matrix_world.copy()
            o.parent = None
            o.matrix_world = mw
            mesh_objs.append(o)
    for o in added:
        if o not in mesh_objs and o.name in bpy.data.objects:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.scene.collection.children.unlink(tmp_col)
    bpy.data.collections.remove(tmp_col)
    assert mesh_objs, f"Sin mallas válidas en {blend_path}"
    return mesh_objs


def bake_normalized_bk_collection(
    col_name: str,
    mesh_objs: list[bpy.types.Object],
    pre_rot: Matrix | None = None,
    target_size: tuple[float | None, float | None, float | None] = (None, None, None),
    align_x: str = "center",  # "center", "min", "max"
    align_y: str = "center",  # "center", "min", "max"
    align_z: str = "min",     # "min", "center", "max"
) -> bpy.types.Collection:
    """
    Aplica rotación, escala y alineación exacta directamente sobre los vértices de
    las mallas BlenderKit y las empaqueta en una colección plantilla oculta (use_fake_user=True).
    """
    col = bpy.data.collections.new(col_name)
    col.use_fake_user = True
    rot_m = pre_rot if pre_rot is not None else Matrix.Identity(4)

    # 1. Calcular bbox global tras rot_m @ o.matrix_world
    pts: list[Vector] = []
    for o in mesh_objs:
        m = rot_m @ o.matrix_world
        pts.extend(m @ v.co for v in o.data.vertices)
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    sz = mx - mn

    sx = (target_size[0] / sz.x) if (target_size[0] is not None and sz.x > 1e-6) else 1.0
    sy = (target_size[1] / sz.y) if (target_size[1] is not None and sz.y > 1e-6) else 1.0
    sz_f = (target_size[2] / sz.z) if (target_size[2] is not None and sz.z > 1e-6) else 1.0
    scale_m = Matrix.Diagonal((sx, sy, sz_f, 1.0))

    # 2. Calcular traslación final según alineación pedida
    mn_s = Vector((mn.x * sx, mn.y * sy, mn.z * sz_f))
    mx_s = Vector((mx.x * sx, mx.y * sy, mx.z * sz_f))

    def axis_shift(a_min: float, a_max: float, mode: str) -> float:
        if mode == "min":
            return -a_min
        if mode == "max":
            return -a_max
        return -0.5 * (a_min + a_max)

    shift = Vector((
        axis_shift(mn_s.x, mx_s.x, align_x),
        axis_shift(mn_s.y, mx_s.y, align_y),
        axis_shift(mn_s.z, mx_s.z, align_z),
    ))
    final_prefix = Matrix.Translation(shift) @ scale_m @ rot_m

    for idx, o in enumerate(mesh_objs, start=1):
        xf = final_prefix @ o.matrix_world
        me = o.data.copy()
        me.name = f"{col_name}_m{idx:02d}"
        me.transform(xf)
        me.update()
        new_o = bpy.data.objects.new(f"{col_name}_o{idx:02d}", me)
        new_o.matrix_world = Matrix.Identity(4)
        col.objects.link(new_o)
        bpy.data.objects.remove(o, do_unlink=True)

    return col


def build_dining_chair_template(mats: dict[str, bpy.types.Material]) -> bpy.types.Collection:
    """
    Silla ergonómica de comedor aprobada (concha monobloque gris topo con abertura lumbar +
    4 patas tubulares inclinadas negro mate, mirando hacia +Y local).
    """
    col = bpy.data.collections.new("Comedor_Tpl_Silla")
    col.use_fake_user = True

    m_shell = mats["chair_shell"]
    m_blk = mats["RecP_Metal_Negro_Mate"]
    m_cap = mats["table_edge"]

    x_cols = (-0.212, -0.118, 0.118, 0.212)
    profile_rows = (
        ( 0.205, 0.432,  0.000,  0.000),  # 0: borde cascada frontal
        ( 0.175, 0.452,  0.008,  0.000),  # 1: frente asiento
        ( 0.030, 0.446,  0.014,  0.000),  # 2: centro asiento
        (-0.125, 0.448,  0.022,  0.006),  # 3: fondo asiento
        (-0.185, 0.490,  0.016,  0.022),  # 4: curva asiento-respaldo (borde inferior calado)
        (-0.208, 0.560,  0.004,  0.034),  # 5: borde superior calado lumbar
        (-0.232, 0.675,  0.000,  0.044),  # 6: mitad respaldo envolvente
        (-0.256, 0.795, -0.006,  0.036),  # 7: coronación respaldo
    )

    bm = bmesh.new()
    grid: list[list[bmesh.types.BMVert]] = []
    for r_idx, (yb, zb, cz, cy) in enumerate(profile_rows):
        row_v: list[bmesh.types.BMVert] = []
        for c_idx, xv in enumerate(x_cols):
            is_outer = c_idx in (0, 3)
            x_scale = 0.94 if r_idx == 0 else (0.96 if r_idx == len(profile_rows) - 1 else 1.0)
            y_pos = yb + (cy if is_outer else 0.0)
            z_pos = zb + (cz if is_outer else 0.0)
            row_v.append(bm.verts.new((xv * x_scale, y_pos, z_pos)))
        grid.append(row_v)

    for r in range(len(profile_rows) - 1):
        for c in range(len(x_cols) - 1):
            if r == 4 and c == 1:
                continue
            bm.faces.new((grid[r][c], grid[r][c + 1], grid[r + 1][c + 1], grid[r + 1][c]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me_shell = bpy.data.meshes.new("Tpl_Silla_Concha_m")
    bm.to_mesh(me_shell)
    bm.free()
    for p in me_shell.polygons:
        p.use_smooth = True
    me_shell.use_auto_smooth = True
    me_shell.auto_smooth_angle = math.radians(40.0)
    me_shell.materials.append(m_shell)

    ob_shell = bpy.data.objects.new("Tpl_Silla_Concha", me_shell)
    col.objects.link(ob_shell)
    mod_sub = ob_shell.modifiers.new("Subsurf", "SUBSURF")
    mod_sub.levels = 2
    mod_sub.render_levels = 2
    mod_sol = ob_shell.modifiers.new("Solidify", "SOLIDIFY")
    mod_sol.thickness = 0.013
    mod_sol.offset = 0.0

    bm_legs = bmesh.new()
    r_leg = 0.011
    p_fl_t, p_fl_b = Vector((-0.145,  0.125, 0.438)), Vector((-0.190,  0.195, 0.008))
    p_fr_t, p_fr_b = Vector(( 0.145,  0.125, 0.438)), Vector(( 0.190,  0.195, 0.008))
    p_bl_t, p_bl_b = Vector((-0.140, -0.135, 0.440)), Vector((-0.190, -0.245, 0.008))
    p_br_t, p_br_b = Vector(( 0.140, -0.135, 0.440)), Vector(( 0.190, -0.245, 0.008))

    for p0, p1 in (
        (p_fl_t, p_fl_b), (p_fr_t, p_fr_b), (p_bl_t, p_bl_b), (p_br_t, p_br_b),
        (p_fl_t, p_fr_t), (p_bl_t, p_br_t), (p_fl_t, p_bl_t), (p_fr_t, p_br_t),
    ):
        add_cylinder_to_bmesh(bm_legs, p0, p1, r_leg, segments=12)

    bmesh.ops.recalc_face_normals(bm_legs, faces=bm_legs.faces)
    me_legs = bpy.data.meshes.new("Tpl_Silla_Patas_m")
    bm_legs.to_mesh(me_legs)
    bm_legs.free()
    for p in me_legs.polygons:
        p.use_smooth = True
    me_legs.use_auto_smooth = True
    me_legs.auto_smooth_angle = math.radians(38.0)
    me_legs.materials.append(m_blk)
    ob_legs = bpy.data.objects.new("Tpl_Silla_Patas", me_legs)
    col.objects.link(ob_legs)

    for idx, pb in enumerate((p_fl_b, p_fr_b, p_bl_b, p_br_b), start=1):
        create_cyl(f"Tpl_Silla_Regaton_{idx}", pb.x, pb.y, 0.000, 0.012, 0.013, m_cap, col, segs=10)

    return col


def build_bk_furniture_templates(mats: dict[str, bpy.types.Material]) -> dict[str, bpy.types.Collection]:
    """Carga y normaliza los modelos 3D reales de BlenderKit y restaura la silla ergonómica aprobada."""
    bk_tpls: dict[str, bpy.types.Collection] = {}

    # 1. Mesa de Comedor: Dual Base Table (1.98 x 0.98 x 0.7515 m -> 1.80 x 0.80 x 0.75 m, eje largo en X)
    t_objs = load_bk_v36_meshes(BK_COMEDOR_DIR / "dining_table_v36.blend")
    pts_t = [o.matrix_world @ v.co for o in t_objs for v in o.data.vertices]
    sz_tx = max(p.x for p in pts_t) - min(p.x for p in pts_t)
    sz_ty = max(p.y for p in pts_t) - min(p.y for p in pts_t)
    t_rot = Matrix.Rotation(math.pi / 2, 4, "Z") if sz_ty > sz_tx else Matrix.Identity(4)
    col_mesa = bake_normalized_bk_collection(
        "Comedor_Tpl_Mesa_BK",
        t_objs,
        pre_rot=t_rot,
        target_size=(1.80, 0.80, 0.75),
        align_x="center",
        align_y="center",
        align_z="min",
    )
    # Desplazar los dos pedestales metálicos en X hacia los extremos (|x| ~ 0.65..0.78 m) para cero colisión con sillas exteriores
    for o in col_mesa.objects:
        me = o.data
        zs = [v.co.z for v in me.vertices]
        if zs and min(zs) < 0.05 and max(zs) < 0.70:
            bm = bmesh.new()
            bm.from_mesh(me)
            visited: set[bmesh.types.BMVert] = set()
            islands: list[list[bmesh.types.BMVert]] = []
            for v in bm.verts:
                if v in visited:
                    continue
                comp: list[bmesh.types.BMVert] = []
                stack = [v]
                visited.add(v)
                while stack:
                    cur = stack.pop()
                    comp.append(cur)
                    for e in cur.link_edges:
                        nxt = e.other_vert(cur)
                        if nxt not in visited:
                            visited.add(nxt)
                            stack.append(nxt)
                islands.append(comp)
            moved_island = False
            for comp in islands:
                xs = [v.co.x for v in comp]
                if max(xs) < -0.05:
                    for v in comp:
                        v.co.x -= 0.18
                    moved_island = True
                elif min(xs) > 0.05:
                    for v in comp:
                        v.co.x += 0.18
                    moved_island = True
            if not moved_island:
                for v in bm.verts:
                    if v.co.x < -0.18:
                        v.co.x -= 0.18
                    elif v.co.x > 0.18:
                        v.co.x += 0.18
            bm.to_mesh(me)
            bm.free()
            me.update()
    bk_tpls["Comedor_Tpl_Mesa_BK"] = col_mesa

    # 2. Silla de Comedor: modelo ergonómico aprobado gris topo con calado lumbar y patas negras
    bk_tpls["Comedor_Tpl_Silla"] = build_dining_chair_template(mats)

    # 3. Inodoro WC: Bathroom WC Toilet (cisterna en +Y -> rotar -pi/2 para quedar en +X contra muro Este, mirando -X)
    wc_objs = load_bk_v36_meshes(BK_COMEDOR_DIR / "wc_toilet_v36.blend")
    pts_w = [o.matrix_world @ v.co for o in wc_objs for v in o.data.vertices]
    wx = 0.5 * (min(p.x for p in pts_w) + max(p.x for p in pts_w))
    wy = 0.5 * (min(p.y for p in pts_w) + max(p.y for p in pts_w))
    zmin_w, zmax_w = min(p.z for p in pts_w), max(p.z for p in pts_w)
    up_w = [p for p in pts_w if p.z >= zmin_w + 0.60 * (zmax_w - zmin_w)]
    ux_w = sum(p.x for p in up_w) / len(up_w) - wx
    uy_w = sum(p.y for p in up_w) / len(up_w) - wy
    # Queremos que la cisterna quede en +X (ángulo 0)
    wc_rot = round((0.0 - math.atan2(uy_w, ux_w)) / (math.pi / 2)) * (math.pi / 2)
    bk_tpls["Comedor_Tpl_WC_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_WC_BK",
        wc_objs,
        pre_rot=Matrix.Rotation(wc_rot, 4, "Z"),
        target_size=(None, None, None),
        align_x="max",
        align_y="center",
        align_z="min",
    )

    # 4. Mueble Lavamanos con Grifería: Small bathroom cabinet (ancho X=0.52, fondo Y=0.37 con espalda plana en +Y)
    # Rotar -pi/2 en Z -> espalda plana en +X (contra muro Este X=1.50), puertas mirando -X, ancho 0.52 en Y
    van_objs = load_bk_v36_meshes(BK_COMEDOR_DIR / "bathroom_vanity_v36.blend")
    bk_tpls["Comedor_Tpl_Vanity_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_Vanity_BK",
        van_objs,
        pre_rot=Matrix.Rotation(-math.pi / 2, 4, "Z"),
        target_size=(None, None, None),
        align_x="max",
        align_y="center",
        align_z="min",
    )

    # 5. Espejo Iluminado de Baño: Mirror (acostado en XY, espesor 0.0192 en Z)
    # Detectar si la cara "Mirror" apunta a +Z o -Z para orientarla estrictamente hacia -X (hacia el baño)
    mir_objs = load_bk_v36_meshes(BK_COMEDOR_DIR / "bathroom_mirror_v36.blend")
    mirror_nz = 0.0
    for o in mir_objs:
        n3 = o.matrix_world.to_3x3()
        for poly in o.data.polygons:
            if poly.material_index < len(o.data.materials):
                mat_p = o.data.materials[poly.material_index]
                if mat_p and "mirror" in mat_p.name.lower():
                    mirror_nz += (n3 @ poly.normal).normalized().z
    # Si la cara Mirror mira +Z: Ry(-pi/2) lleva +Z -> -X y +X(1.0m) -> +Z(alto), +Y(0.7m) -> +Y(ancho)
    # Si mira -Z: Ry(+pi/2) lleva -Z -> -X
    mir_rot = Matrix.Rotation(-math.pi / 2 if mirror_nz >= 0.0 else math.pi / 2, 4, "Y")
    bk_tpls["Comedor_Tpl_Mirror_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_Mirror_BK",
        mir_objs,
        pre_rot=mir_rot,
        target_size=(0.024, 0.50, 0.68),
        align_x="max",
        align_y="center",
        align_z="center",
    )

    # 6. Portarrollos de Papel Higiénico: Toilet paper holder (placa pared en Y_max=+0.0188, rollo sale hacia -Y)
    tp_objs = load_bk_v36_meshes(BK_COMEDOR_DIR / "toilet_paper_holder_v36.blend")
    # Asegurar color blanco papel limpio si las texturas externas faltantes del autor fueron purgadas
    for o in tp_objs:
        for m in o.data.materials:
            if m and m.use_nodes and ("paper" in m.name.lower()):
                bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf is not None and not bsdf.inputs["Base Color"].is_linked:
                    bsdf.inputs["Base Color"].default_value = (0.93, 0.92, 0.90, 1.0)
                    bsdf.inputs["Roughness"].default_value = 0.78
    bk_tpls["Comedor_Tpl_PaperHolder_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_PaperHolder_BK",
        tp_objs,
        pre_rot=Matrix.Identity(4),
        target_size=(None, None, None),
        align_x="center",
        align_y="max",
        align_z="center",
    )

    # --- PLANTILLAS 100% BLENDERKIT DE LA HABITACIÓN CERRADA DE COCINA / CALENTAMIENTO ---
    # Convención canónica para muebles adosados a pared: ancho en X (center), fondo en Y con espalda en Y=0 (min) y frente hacia +Y, base en Z=0 (min).

    # 7. Mesón de Calentamiento: Lakin White Oak Sideboard (nativo: ancho 1.80 en Y, fondo 0.50 en X, puertas en +X -> rot +pi/2 lleva +X -> +Y)
    cnt_objs = load_bk_v36_meshes(BK_COMEDOR_DIR / "warming_counter_v36.blend")
    bk_tpls["Comedor_Tpl_Meson_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_Meson_BK",
        cnt_objs,
        pre_rot=Matrix.Rotation(math.pi / 2, 4, "Z"),
        target_size=(1.62, 0.48, 0.85),
        align_x="center",
        align_y="min",
        align_z="min",
    )

    # 8. Horno Microondas: Microwave Brastemp BMS45CB (nativo: ancho 0.539 en X, frente vidrio/teclado en -Y -> rot pi lleva -Y -> +Y)
    mw_objs = load_bk_v36_meshes(BK_COMEDOR_DIR / "microwave_v36.blend")
    bk_tpls["Comedor_Tpl_Microondas_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_Microondas_BK",
        mw_objs,
        pre_rot=Matrix.Rotation(math.pi, 4, "Z"),
        target_size=(0.54, 0.42, 0.32),
        align_x="center",
        align_y="min",
        align_z="min",
    )

    # 9. Minifreezer Horizontal: Chest Freezer HF 400 AL HC (nativo: ancho 1.168 en X, labio frontal de tapa en -Y -> rot pi lleva -Y -> +Y)
    mfc_objs = load_bk_v36_meshes(BK_COMEDOR_DIR / "mini_freezer_chest_v36.blend")
    bk_tpls["Comedor_Tpl_MiniFreezer_Horiz_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_MiniFreezer_Horiz_BK",
        mfc_objs,
        pre_rot=Matrix.Rotation(math.pi, 4, "Z"),
        target_size=(0.96, 0.58, 0.86),
        align_x="center",
        align_y="min",
        align_z="min",
    )

    # 10. Minifreezer Vertical Ejecutivo: Fridge compacto con congelador (nativo: ancho 0.615 en X, puerta en -Y -> rot pi lleva -Y -> +Y)
    mfv_objs = load_bk_v36_meshes(BK_COMEDOR_DIR / "mini_freezer_upright_v36.blend")
    bk_tpls["Comedor_Tpl_MiniFreezer_Vert_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_MiniFreezer_Vert_BK",
        mfv_objs,
        pre_rot=Matrix.Rotation(math.pi, 4, "Z"),
        target_size=(0.56, 0.58, 0.87),
        align_x="center",
        align_y="min",
        align_z="min",
    )

    # 11. Estantería de pie Madera + Metal Negro: Shelf (nativo: ancho 0.80 en X, refuerzos traseros en +Y -> rot pi deja frente abierto en +Y)
    sh_objs = load_bk_v36_meshes(BK_COMEDOR_DIR / "shelving_unit_v36.blend")
    bk_tpls["Comedor_Tpl_Estanteria_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_Estanteria_BK",
        sh_objs,
        pre_rot=Matrix.Rotation(math.pi, 4, "Z"),
        target_size=(0.72, 0.34, 1.83),
        align_x="center",
        align_y="min",
        align_z="min",
    )

    # 12. Estante mural flotante madera + soportes negros (shelf_blk_wood_v36.blend):
    # Nativo: tabla en Z=[0.007..0.157], espesor en Y=[0..0.02], pernos en Z=0.004, Y=0.09 -> Rx(-pi/2) deja tabla horizontal arriba proyectando +Y y escuadras debajo contra pared Y=0.
    ws_objs = load_bk_v36_meshes(BK_SERVICIO_DIR / "shelf_blk_wood_v36.blend")
    bk_tpls["Comedor_Tpl_EstantePared_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_EstantePared_BK",
        ws_objs,
        pre_rot=Matrix.Rotation(-math.pi / 2, 4, "X"),
        target_size=(0.60, 0.16, 0.125),
        align_x="center",
        align_y="min",
        align_z="min",
    )

    # 13. Accesorios BlenderKit de cocina y estantería (hervidor, portatoallas, cestas, vajilla cerámica)
    pt_objs = load_bk_v36_meshes(BK_SERVICIO_DIR / "paper_towel_v36.blend")
    bk_tpls["Comedor_Tpl_Portatoallas_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_Portatoallas_BK",
        pt_objs,
        target_size=(None, None, None),
        align_x="center",
        align_y="center",
        align_z="min",
    )
    bsk_objs = load_bk_v36_meshes(BK_SERVICIO_DIR / "basket_white_v36.blend")
    bk_tpls["Comedor_Tpl_Cesta_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_Cesta_BK",
        bsk_objs,
        target_size=(0.306, 0.230, 0.120),
        align_x="center",
        align_y="center",
        align_z="min",
    )
    ket_objs = load_bk_v36_meshes(BK_CAFETERIA_DIR / "electric_kettle.blend")
    bk_tpls["Comedor_Tpl_Hervidor_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_Hervidor_BK",
        ket_objs,
        target_size=(None, None, None),
        align_x="center",
        align_y="center",
        align_z="min",
    )
    plt_objs = load_bk_v36_meshes(BK_CAFETERIA_DIR / "plates_bowls.blend")
    bk_tpls["Comedor_Tpl_Vajilla_BK"] = bake_normalized_bk_collection(
        "Comedor_Tpl_Vajilla_BK",
        plt_objs,
        target_size=(None, None, None),
        align_x="center",
        align_y="center",
        align_z="min",
    )

    return bk_tpls


def populate_dining_hall(
    tpls: dict[str, bpy.types.Collection],
    col_furn: bpy.types.Collection,
) -> tuple[int, int]:
    """Instancia 16 mesas BlenderKit + 96 sillas ergonómicas aprobadas + 2 Ficus BK."""
    tpl_table = tpls["Comedor_Tpl_Mesa_BK"]
    tpl_chair = tpls["Comedor_Tpl_Silla"]

    n_tables = 0
    n_chairs = 0
    for tx in TABLE_XS:
        for ty in TABLE_YS:
            n_tables += 1
            instance_col(
                f"Comedor_Mesa_{n_tables:02d}",
                tpl_table,
                (tx, ty, Z_FLOOR),
                rot_z=0.0,
                dest_col=col_furn,
            )
            # 3 sillas lado Sur mirando hacia +Y (rot_z = 0.0)
            for ci, cx in enumerate(CHAIR_CXS, start=1):
                n_chairs += 1
                instance_col(
                    f"Comedor_Silla_{n_tables:02d}_S{ci}",
                    tpl_chair,
                    (tx + cx, ty - CHAIR_Y_OFF, Z_FLOOR),
                    rot_z=0.0,
                    dest_col=col_furn,
                )
            # 3 sillas lado Norte mirando hacia -Y (rot_z = pi)
            for ci, cx in enumerate(CHAIR_CXS, start=1):
                n_chairs += 1
                instance_col(
                    f"Comedor_Silla_{n_tables:02d}_N{ci}",
                    tpl_chair,
                    (tx + cx, ty + CHAIR_Y_OFF, Z_FLOOR),
                    rot_z=math.pi,
                    dest_col=col_furn,
                )

    # Biofilia institucional: 2 plantas Ficus BlenderKit (esquina Sur-Oeste + esquina Nor-Este libre)
    assert "Comedor_Tpl_Planta_Ficus" in tpls, "Falta Comedor_Tpl_Planta_Ficus de BlenderKit"
    instance_col("Comedor_Planta_Oeste_Sur", tpls["Comedor_Tpl_Planta_Ficus"], (0.62, 0.62, Z_FLOOR), rot_z=0.35, scale=(0.86, 0.86, 0.86), dest_col=col_furn)
    instance_col("Comedor_Planta_Este_Norte", tpls["Comedor_Tpl_Planta_Ficus"], (14.80, 9.33, Z_FLOOR), rot_z=-0.55, scale=(0.86, 0.86, 0.86), dest_col=col_furn)

    return n_tables, n_chairs


def detect_shelf_top_zs(col: bpy.types.Collection, mat_hint: str = "wood", min_span: float = 0.08) -> list[float]:
    """Detecta las cotas Z exactas de las caras superiores horizontales de las repisas de una plantilla."""
    raw_zs: list[float] = []
    for o in col.objects:
        if o.type != "MESH" or not o.data:
            continue
        me = o.data
        for poly in me.polygons:
            if poly.normal.z < 0.90:
                continue
            if mat_hint:
                if poly.material_index >= len(me.materials) or not me.materials[poly.material_index]:
                    continue
                mname = me.materials[poly.material_index].name.lower()
                if mat_hint not in mname and "madeira" not in mname:
                    continue
            verts = [me.vertices[vi].co for vi in poly.vertices]
            if (max(v.x for v in verts) - min(v.x for v in verts)) >= min_span:
                raw_zs.append(max(v.z for v in verts))
    if not raw_zs:
        return [0.21, 0.57, 0.93, 1.29, 1.65]
    raw_zs.sort()
    clusters: list[list[float]] = []
    for z in raw_zs:
        if not clusters or (z - clusters[-1][-1]) > 0.04:
            clusters.append([z])
        else:
            clusters[-1].append(z)
    return [round(max(c), 4) for c in clusters]


def populate_kitchen_room(
    tpls: dict[str, bpy.types.Collection],
    col_cocina: bpy.types.Collection,
) -> None:
    """Equipa la Habitación Cerrada de Cocina / Calentamiento Sur-Este 100% con modelos BlenderKit."""
    x_east_wall = KITCH_X_IN_MAX - 0.015   # 15.335 (espalda contra respaldo Este, mirando -X con rot_z=+pi/2)
    x_west_wall = KITCH_X_IN_MIN + 0.015   # 13.665 (espalda contra muro Oeste cocina, mirando +X con rot_z=-pi/2)
    y_south_wall = Y_MIN + 0.015           # 0.015  (espalda contra muro Sur, mirando +Y con rot_z=0.0)

    # --- 1. MURO ESTE INTERIOR: Mesón de calentamiento + 2 Microondas + Accesorios + 2 Estantes Murales + 2 Minifreezers ---
    instance_col("Cocina_Meson_BK", tpls["Comedor_Tpl_Meson_BK"], (x_east_wall, 2.72, Z_FLOOR), rot_z=math.pi / 2, dest_col=col_cocina)
    instance_col("Cocina_Microondas_1_BK", tpls["Comedor_Tpl_Microondas_BK"], (x_east_wall - 0.03, 3.19, 0.850), rot_z=math.pi / 2, dest_col=col_cocina)
    instance_col("Cocina_Microondas_2_BK", tpls["Comedor_Tpl_Microondas_BK"], (x_east_wall - 0.03, 2.25, 0.850), rot_z=math.pi / 2, dest_col=col_cocina)
    instance_col("Cocina_Hervidor_BK", tpls["Comedor_Tpl_Hervidor_BK"], (15.08, 2.80, 0.850), rot_z=math.pi / 2, dest_col=col_cocina)
    instance_col("Cocina_Portatoallas_BK", tpls["Comedor_Tpl_Portatoallas_BK"], (15.08, 2.61, 0.850), rot_z=0.0, dest_col=col_cocina)

    ws_zs = detect_shelf_top_zs(tpls["Comedor_Tpl_EstantePared_BK"], mat_hint="wood", min_span=0.20)
    ws_top_z = ws_zs[-1] if ws_zs else 0.165
    z_wall_shelf = 1.46
    instance_col("Cocina_EstantePared_1_BK", tpls["Comedor_Tpl_EstantePared_BK"], (x_east_wall, 3.19, z_wall_shelf), rot_z=math.pi / 2, dest_col=col_cocina)
    instance_col("Cocina_EstantePared_2_BK", tpls["Comedor_Tpl_EstantePared_BK"], (x_east_wall, 2.25, z_wall_shelf), rot_z=math.pi / 2, dest_col=col_cocina)
    instance_col("Cocina_Vajilla_Pared_1_BK", tpls["Comedor_Tpl_Vajilla_BK"], (x_east_wall - 0.085, 3.19, z_wall_shelf + ws_top_z), rot_z=0.0, scale=(0.68, 0.68, 0.68), dest_col=col_cocina)
    instance_col("Cocina_Vajilla_Pared_2_BK", tpls["Comedor_Tpl_Vajilla_BK"], (x_east_wall - 0.085, 2.25, z_wall_shelf + ws_top_z), rot_z=0.35, scale=(0.68, 0.68, 0.68), dest_col=col_cocina)

    instance_col("Cocina_MiniFreezer_Vert_1_BK", tpls["Comedor_Tpl_MiniFreezer_Vert_BK"], (x_east_wall, 1.56, Z_FLOOR), rot_z=math.pi / 2, dest_col=col_cocina)
    instance_col("Cocina_MiniFreezer_Horiz_BK", tpls["Comedor_Tpl_MiniFreezer_Horiz_BK"], (x_east_wall, 0.72, Z_FLOOR), rot_z=math.pi / 2, dest_col=col_cocina)

    # --- 2. MURO SUR INTERIOR: Segundo Minifreezer Vertical + Papelera ---
    instance_col("Cocina_MiniFreezer_Vert_2_BK", tpls["Comedor_Tpl_MiniFreezer_Vert_BK"], (14.12, y_south_wall, Z_FLOOR), rot_z=0.0, dest_col=col_cocina)
    instance_col("Cocina_Papelera_BK", tpls["Coord_Tpl_trash_bin_office"], (14.58, 0.24, Z_FLOOR), rot_z=0.0, scale=(0.85, 0.85, 0.85), dest_col=col_cocina)

    # --- 3. MURO OESTE INTERIOR: 3 Estanterías modulares equipadas con cestas y vajilla ---
    shelf_ys = (2.52, 1.77, 1.02)
    for si, sy in enumerate(shelf_ys, start=1):
        instance_col(f"Cocina_Estanteria_{si}_BK", tpls["Comedor_Tpl_Estanteria_BK"], (x_west_wall, sy, Z_FLOOR), rot_z=-math.pi / 2, dest_col=col_cocina)

    plank_zs = detect_shelf_top_zs(tpls["Comedor_Tpl_Estanteria_BK"], mat_hint="wood", min_span=0.25)
    # Seleccionar repisas intermedias y superiores válidas
    z_low = plank_zs[1] if len(plank_zs) > 1 else 0.56
    z_mid = plank_zs[2] if len(plank_zs) > 2 else 0.92
    z_hi = plank_zs[3] if len(plank_zs) > 3 else 1.28
    x_shelf_mid = x_west_wall + 0.175  # 13.84 (centrado en el fondo de 0.34 m de la estantería)

    instance_col("Cocina_Cesta_1_BK", tpls["Comedor_Tpl_Cesta_BK"], (x_shelf_mid, 2.52, z_mid), rot_z=-math.pi / 2, dest_col=col_cocina)
    instance_col("Cocina_Cesta_2_BK", tpls["Comedor_Tpl_Cesta_BK"], (x_shelf_mid, 1.77, z_hi), rot_z=-math.pi / 2, dest_col=col_cocina)
    instance_col("Cocina_Cesta_3_BK", tpls["Comedor_Tpl_Cesta_BK"], (x_shelf_mid, 1.02, z_mid), rot_z=-math.pi / 2, dest_col=col_cocina)
    instance_col("Cocina_Cesta_4_BK", tpls["Comedor_Tpl_Cesta_BK"], (x_shelf_mid, 1.02, z_low), rot_z=-math.pi / 2, dest_col=col_cocina)
    instance_col("Cocina_Vajilla_Estante_1_BK", tpls["Comedor_Tpl_Vajilla_BK"], (x_shelf_mid, 2.52, z_hi), rot_z=0.0, dest_col=col_cocina)
    instance_col("Cocina_Vajilla_Estante_2_BK", tpls["Comedor_Tpl_Vajilla_BK"], (x_shelf_mid, 1.77, z_mid), rot_z=0.40, dest_col=col_cocina)


# =============================================================================
# 8. EQUIPAMIENTO 100% BLENDERKIT DE SANITARIOS 1 Y 2
# =============================================================================
def populate_bathrooms(
    tpls: dict[str, bpy.types.Collection],
    col_bano: bpy.types.Collection,
) -> None:
    y_div_s = BATH_Y_MID - W_WALL / 2  # 4.895
    y_div_n = BATH_Y_MID + W_WALL / 2  # 5.045

    configs = (
        # (tag, wc_y, tp_y, tp_rot_z, vanity_y, bin_y, soap_y_off)
        ("Bano1_Sur",   4.40, y_div_s - 0.002, 0.0,     3.76, 4.73, -0.17),
        ("Bano2_Norte", 5.54, y_div_n + 0.002, math.pi, 6.18, 5.21, -0.17),
    )

    for tag, wc_y, tp_y, tp_rot_z, van_y, bin_y, soap_y_off in configs:
        # 1. Inodoro cerámico BlenderKit montado contra muro Este (X = 1.50, mirando -X)
        instance_col(
            f"{tag}_WC_BK",
            tpls["Comedor_Tpl_WC_BK"],
            (BATH_X_MAX - 0.004, wc_y, Z_FLOOR),
            rot_z=0.0,
            dest_col=col_bano,
        )
        # 2. Portarrollos metálico con papel BlenderKit en muro divisorio central
        instance_col(
            f"{tag}_Portarrollos_BK",
            tpls["Comedor_Tpl_PaperHolder_BK"],
            (1.06, tp_y, 0.68),
            rot_z=tp_rot_z,
            dest_col=col_bano,
        )
        # 3. Gabinete compacto + lavamanos cerámico + grifo BlenderKit contra muro Este (X = 1.50)
        instance_col(
            f"{tag}_Vanity_BK",
            tpls["Comedor_Tpl_Vanity_BK"],
            (BATH_X_MAX - 0.004, van_y, Z_FLOOR),
            rot_z=0.0,
            dest_col=col_bano,
        )
        # 4. Dispensador de jabón BlenderKit sobre esquina libre del borde cerámico (Z = 0.85 m, lejos del grifo)
        instance_col(
            f"{tag}_Jabon_BK",
            tpls["Serv_Tpl_soap_dispenser"],
            (BATH_X_MAX - 0.085, van_y + soap_y_off, 0.850),
            rot_z=0.0,
            scale=(0.82, 0.82, 0.82),
            dest_col=col_bano,
        )
        # 5. Espejo iluminado de baño BlenderKit sobre el lavamanos (encima del grifo Z=1.01 m)
        instance_col(
            f"{tag}_Espejo_BK",
            tpls["Comedor_Tpl_Mirror_BK"],
            (BATH_X_MAX - 0.003, van_y, 1.44),
            rot_z=0.0,
            dest_col=col_bano,
        )
        # 6. Papelera BlenderKit junto al inodoro
        instance_col(
            f"{tag}_Papelera_BK",
            tpls["Coord_Tpl_trash_bin_office"],
            (1.28, bin_y, Z_FLOOR),
            rot_z=0.0,
            scale=(0.80, 0.80, 0.80),
            dest_col=col_bano,
        )


# =============================================================================
# 9. RÓTULO MONUMENTAL 3D DE FACHADA: LOGO IUAC + SUBTÍTULOS + "COMEDOR"
# =============================================================================
def create_3d_facade_text(
    name: str,
    text: str,
    font_path: Path,
    size: float,
    extrude: float,
    bevel_depth: float,
    loc: tuple[float, float, float],
    mat: bpy.types.Material,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    """
    Crea texto 3D extruido convertido a malla montado en Fachada Este (normal +X,
    leyendo de izquierda a derecha hacia +Y, arriba hacia +Z, sin inversión especular).
    """
    curve = bpy.data.curves.new(name=f"{name}_c", type="FONT")
    curve.body = text
    curve.size = size
    curve.extrude = extrude
    curve.bevel_depth = bevel_depth
    curve.bevel_resolution = 2
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    if font_path.exists():
        curve.font = bpy.data.fonts.load(str(font_path), check_existing=True)

    tmp_obj = bpy.data.objects.new(f"{name}_tmp", curve)
    bpy.context.scene.collection.objects.link(tmp_obj)
    # Orientación exacta verificada: Euler((+pi/2, 0, +pi/2), 'XYZ')
    #   +X_texto -> +Y_mundo (derecha del observador mirando -X)
    #   +Y_texto -> +Z_mundo (arriba)
    #   +Z_extrusión -> +X_mundo (hacia afuera de la fachada)
    tmp_obj.rotation_euler = Euler((math.pi / 2, 0.0, math.pi / 2), "XYZ")
    tmp_obj.location = (loc[0] + extrude, loc[1], loc[2])
    bpy.context.view_layer.update()

    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = tmp_obj.evaluated_get(depsgraph)
    me = bpy.data.meshes.new_from_object(eval_obj)
    me.name = f"{name}_m"
    me.materials.clear()
    me.materials.append(mat)

    mesh_obj = bpy.data.objects.new(name, me)
    mesh_obj.matrix_world = tmp_obj.matrix_world.copy()
    link_only(mesh_obj, col)

    bpy.data.objects.remove(tmp_obj, do_unlink=True)
    bpy.data.curves.remove(curve)
    return mesh_obj


def build_facade_3d_signage(mats: dict[str, bpy.types.Material], col_logos: bpy.types.Collection) -> None:
    """Importa el logo 3D CAD IUAC y crea subtítulos + letras corpóreas 3D 'COMEDOR' en fachada Este."""
    assert LOGO_IUAC_BLEND.exists(), f"Falta {LOGO_IUAC_BLEND}"

    before = set(bpy.data.objects)
    with bpy.data.libraries.load(str(LOGO_IUAC_BLEND), link=False) as (df, dt):
        logo_names = [n for n in df.objects if n.startswith("IUAC_")]
        assert logo_names, f"Sin objetos IUAC_* en {LOGO_IUAC_BLEND}"
        dt.objects = logo_names

    loaded_objs = [o for o in (set(bpy.data.objects) - before) if o.type == "MESH"]
    for o in loaded_objs:
        link_only(o, col_logos)
    bpy.context.view_layer.update()

    # Calcular bbox en espacio original del logo (ancho X, profundidad Y<=0, alto Z)
    pts = [o.matrix_world @ v.co for o in loaded_objs for v in o.data.vertices]
    min_x, max_x = min(p.x for p in pts), max(p.x for p in pts)
    max_y = max(p.y for p in pts)  # plano trasero a ras de pared
    min_z, max_z = min(p.z for p in pts), max(p.z for p in pts)
    cx_orig = 0.5 * (min_x + max_x)
    cz_orig = 0.5 * (min_z + max_z)
    w_orig = max(1e-4, max_x - min_x)

    # Escalar para ocupar ~3.25 m de ancho en la mitad izquierda (Sur) del parapeto (Y_center ≈ 2.65, Z_center ≈ 4.52)
    target_w = 3.25
    sc = target_w / w_orig

    # Pivote en Fachada Este (X = 15.602), rotado +90° en Z:
    # Local +X -> World +Y (izquierda a derecha viendo la fachada desde el estacionamiento)
    # Local -Y -> World +X (saliente hacia el estacionamiento)
    piv = bpy.data.objects.new("Fachada_Logo_IUAC_Pivot", None)
    piv.empty_display_type = "PLAIN_AXES"
    piv.empty_display_size = 0.30
    link_only(piv, col_logos)
    piv.location = (X_EXT_MAX + 0.004, 2.68, 4.55)
    piv.rotation_euler = (0.0, 0.0, math.pi / 2)
    piv.scale = (sc, sc, sc)

    for o in loaded_objs:
        # Eliminar cualquier parent original y centrar alrededor de (cx_orig, max_y, cz_orig)
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Translation((-cx_orig, -max_y, -cz_orig)) @ mw
        o.parent = piv

    # Material oscuro metálico para los subtítulos y el rótulo "COMEDOR"
    m_dark_sub = bpy.data.materials.get("BM_IUAC_Azul_Oscuro") or mats["RecP_Metal_Negro_Mate"]
    m_comedor = mats["RecP_Metal_Negro_Mate"]

    # Dos líneas extra de subtítulo debajo de "Instituto Universitario de Aeronáutica Civil" (Propuesta/24.png)
    # Nota: los subtítulos originales del logo están alineados bajo "IUAC" (ligeramente a la derecha del centro del arco)
    create_3d_facade_text(
        "Fachada_Subtitulo_Linea3",
        "“May. (Av) Miguel Rodríguez”",
        FONT_ARIAL_NB,
        size=0.175,
        extrude=0.014,
        bevel_depth=0.002,
        loc=(X_EXT_MAX + 0.002, 3.16, 3.43),
        mat=m_dark_sub,
        col=col_logos,
    )
    create_3d_facade_text(
        "Fachada_Subtitulo_Linea4",
        "Núcleo Oriente",
        FONT_ARIAL_NB,
        size=0.175,
        extrude=0.014,
        bevel_depth=0.002,
        loc=(X_EXT_MAX + 0.002, 3.16, 3.22),
        mat=m_dark_sub,
        col=col_logos,
    )

    # Rótulo monumental 3D negro mate "COMEDOR" en la mitad derecha (Norte) del parapeto (Propuesta/24.png)
    create_3d_facade_text(
        "Fachada_Texto_COMEDOR",
        "COMEDOR",
        FONT_ARIAL_BD,
        size=0.84,
        extrude=0.055,
        bevel_depth=0.006,
        loc=(X_EXT_MAX + 0.002, 7.22, 4.30),
        mat=m_comedor,
        col=col_logos,
    )


# =============================================================================
# 10. SEÑALIZACIÓN ARQUITECTÓNICA PBR (5 PLACAS CON STANDOFFS E ÍCONOS 3D)
# =============================================================================
def build_signage_plaques(mats: dict[str, bpy.types.Material], col_signs: bpy.types.Collection) -> None:
    m_edge = mats["Senal_Aluminio_Borde"]
    m_stand = mats["Senal_Acero_Standoff"]
    m_icon = mats["Senal_Icono_Metal_Oscuro"]

    shadow_gap = 0.004
    thick = 0.003
    stand_r = 0.0045
    stand_inset = 0.012

    # Cargar figuras 3D de baño desde BlenderKit
    bath_icons: dict[str, bpy.types.Mesh] = {}
    if BK_BATH_SIGN_BLEND.exists():
        before = set(bpy.data.objects)
        with bpy.data.libraries.load(str(BK_BATH_SIGN_BLEND), link=False) as (df, dt):
            dt.objects = list(df.objects)
        added = list(set(bpy.data.objects) - before)
        for o in added:
            if o.name not in bpy.context.scene.collection.objects:
                bpy.context.scene.collection.objects.link(o)
        bpy.context.view_layer.update()

        mesh_objs = [o for o in added if o.type == "MESH" and o.data and len(o.data.vertices) > 20]
        mesh_objs.sort(key=lambda o: sum((o.matrix_world @ v.co).x for v in o.data.vertices) / len(o.data.vertices))
        if len(mesh_objs) >= 2:
            for key, src_o in (("woman", mesh_objs[0]), ("man", mesh_objs[-1])):
                pts = [src_o.matrix_world @ v.co for v in src_o.data.vertices]
                cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
                cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
                cz = 0.5 * (min(p.z for p in pts) + max(p.z for p in pts))
                dx = max(1e-4, max(p.x for p in pts) - min(p.x for p in pts))
                dy = max(1e-4, max(p.y for p in pts) - min(p.y for p in pts))
                dz = max(1e-4, max(p.z for p in pts) - min(p.z for p in pts))
                bm = bmesh.new()
                bm.from_mesh(src_o.data)
                mw = src_o.matrix_world
                if dz >= dy and dz >= dx:
                    sc = 0.088 / dz
                    for v in bm.verts:
                        w = mw @ v.co
                        v.co = Vector(((w.x - cx) * sc, (w.y - cy) * sc * 0.35, (w.z - cz) * sc))
                else:
                    sc = 0.088 / max(dy, dx)
                    for v in bm.verts:
                        w = mw @ v.co
                        v.co = Vector(((w.x - cx) * sc, (w.z - cz) * sc * 0.35, (w.y - cy) * sc))
                bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
                me_i = bpy.data.meshes.new(f"Comedor_Icon_{key}_m")
                bm.to_mesh(me_i)
                bm.free()
                me_i.materials.append(m_icon)
                bath_icons[key] = me_i
        for o in added:
            if o.name in bpy.data.objects:
                bpy.data.objects.remove(o, do_unlink=True)

    plaques = (
        # (id, stem, tex_dir, pos, normal_xy, w, h, icon_key)
        ("Comedor_Acceso",   "comedor_general", TEX_SENAL_COMEDOR, (X_EXT_MAX, 0.05, 1.52), ( 1.0,  0.0), 0.34, 0.105, None),
        ("Cocina_Puerta",    "cocina_comedor",  TEX_SENAL_COMEDOR, (14.98, KITCH_Y_IN_MAX + KITCH_W, 1.52), ( 0.0,  1.0), 0.30, 0.10, None),
        ("Bano1_Puerta",     "bano_damas",      TEX_SENAL_BASE,    (1.15, BATH_Y_S - W_WALL, 1.50), ( 0.0, -1.0), 0.18, 0.18, "woman"),
        ("Bano2_Puerta",     "bano_caballeros", TEX_SENAL_BASE,    (1.15, BATH_Y_N + W_WALL, 1.50), ( 0.0,  1.0), 0.18, 0.18, "man"),
        ("Bano1_FrenteEste", "bano_damas",      TEX_SENAL_BASE,    (BATH_X_MAX + W_WALL, 3.92, 1.52), ( 1.0,  0.0), 0.18, 0.18, "woman"),
        ("Bano2_FrenteEste", "bano_caballeros", TEX_SENAL_BASE,    (BATH_X_MAX + W_WALL, 6.02, 1.52), ( 1.0,  0.0), 0.18, 0.18, "man"),
    )

    for pid, stem, tex_dir, (px, py, pz), (nx, ny), w, h, icon_key in plaques:
        mat_face = bpy.data.materials.new(f"Comedor_Senal_Cara_{pid}")
        mat_face.use_nodes = True
        nt = mat_face.node_tree
        bsdf = get_principled_bsdf(mat_face)

        def load_tex(suffix: str, non_color: bool) -> bpy.types.ShaderNodeTexImage:
            fpath = tex_dir / f"{stem}_{suffix}.png"
            assert fpath.exists(), f"Falta textura de señalización: {fpath}"
            img = bpy.data.images.load(str(fpath), check_existing=True)
            img.colorspace_settings.name = "Non-Color" if non_color else "sRGB"
            node = nt.nodes.new("ShaderNodeTexImage")
            node.image = img
            return node

        n_col = load_tex("color", False)
        n_met = load_tex("metallic", True)
        n_rgh = load_tex("roughness", True)
        n_bmp = load_tex("bump", True)
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.08
        bump.inputs["Distance"].default_value = 0.001

        nt.links.new(n_col.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(n_met.outputs["Color"], bsdf.inputs["Metallic"])
        nt.links.new(n_rgh.outputs["Color"], bsdf.inputs["Roughness"])
        nt.links.new(n_bmp.outputs["Color"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

        # Sistema local de la placa: +Y_local = n_vec (hacia afuera), +X_local = right = (-ny, nx, 0)
        n_vec = Vector((nx, ny, 0.0)).normalized()
        right = Vector((-n_vec.y, n_vec.x, 0.0))
        origin = Vector((px, py, pz)) + n_vec * (shadow_gap + 0.5 * thick)

        basis = Matrix((
            (right.x, n_vec.x, 0.0, origin.x),
            (right.y, n_vec.y, 0.0, origin.y),
            (0.0,     0.0,     1.0, origin.z),
            (0.0,     0.0,     0.0, 1.0),
        ))

        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(w, thick, h), verts=bm.verts)
        me = bpy.data.meshes.new(f"Senal_{pid}_m")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(m_edge)
        me.materials.append(mat_face)
        uv_layer = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            if poly.normal.y > 0.9:
                poly.material_index = 1
                for li in poly.loop_indices:
                    co = me.vertices[me.loops[li].vertex_index].co
                    uv_layer.data[li].uv = ((co.x + 0.5 * w) / w, (co.z + 0.5 * h) / h)
            else:
                poly.material_index = 0
        me.update()
        ob_p = bpy.data.objects.new(f"Senal_{pid}", me)
        ob_p.matrix_world = basis
        link_only(ob_p, col_signs)

        # 4 standoffs de acero satinado
        for sx_s in (-0.5 * w + stand_inset, 0.5 * w - stand_inset):
            for sz_s in (-0.5 * h + stand_inset, 0.5 * h - stand_inset):
                bm_s = bmesh.new()
                st_len = shadow_gap + thick + 0.002
                bmesh.ops.create_cone(
                    bm_s, cap_ends=True, segments=14, radius1=stand_r, radius2=stand_r, depth=st_len
                )
                bmesh.ops.rotate(bm_s, matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=bm_s.verts)
                bmesh.ops.translate(bm_s, vec=(sx_s, 0.5 * (st_len - thick) - shadow_gap, sz_s), verts=bm_s.verts)
                me_s = bpy.data.meshes.new(f"Senal_{pid}_st_m")
                bm_s.to_mesh(me_s)
                bm_s.free()
                me_s.materials.append(m_stand)
                ob_s = bpy.data.objects.new(f"Senal_{pid}_Standoff", me_s)
                ob_s.matrix_world = basis
                link_only(ob_s, col_signs)

        if icon_key and icon_key in bath_icons:
            ob_ic = bpy.data.objects.new(f"Senal_{pid}_Icon_{icon_key}", bath_icons[icon_key])
            ob_ic.matrix_world = basis @ Matrix.Translation((0.0, 0.5 * thick + 0.003, 0.020))
            link_only(ob_ic, col_signs)


# =============================================================================
# 11. MUNDO SKY NISHITA, CYCLES Y CÁMARAS DE REFERENCIA
# =============================================================================
def configure_world_and_cameras(col_cam: bpy.types.Collection) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"
    scene.cycles.samples = 64
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 6
    scene.render.use_persistent_data = True
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = 2

    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = -0.30

    # Cielo soleado venezolano (análogo a Propuesta/24.png)
    world = bpy.data.worlds.new("Comedor_World_Sky")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_disc = True
    sky.sun_elevation = math.radians(38.0)
    sky.sun_rotation = math.radians(-118.0)  # sol desde SE iluminando la fachada Este con sombras suaves
    sky.air_density = 1.0
    sky.dust_density = 1.0
    bg.inputs["Strength"].default_value = 0.14
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Cámaras guardadas en la escena
    cam_defs = (
        ("Cam_Salon_Comedor_Principal",       (14.85,  4.975, 1.58), ( 2.20, 4.975, 1.38), 21.0, True),
        ("Cam_Fachada_Exterior",              (26.20,  4.975, 2.35), (15.55, 4.975, 2.55), 32.0, False),
        ("Cam_Isometrica_General",            (23.20, 18.750, 14.60), ( 7.55, 4.750, 0.85), 27.0, False),
        ("Cam_Interior_Cocina_Calentamiento", (14.36,  3.450, 1.54), (14.52, 1.250, 0.94), 14.5, False),
    )
    for cname, eye, tgt, lens, is_active in cam_defs:
        cdata = bpy.data.cameras.new(cname)
        cdata.lens = lens
        cdata.clip_start = 0.05
        cdata.clip_end = 250.0
        cobj = bpy.data.objects.new(cname, cdata)
        cobj.location = Vector(eye)
        cobj.rotation_euler = (Vector(tgt) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
        link_only(cobj, col_cam)
        if is_active:
            scene.camera = cobj

    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"


# =============================================================================
# 12. VALIDACIONES PROGRAMÁTICAS ESTRICTAS
# =============================================================================
def instance_world_aabb(inst: bpy.types.Object) -> tuple[Vector, Vector]:
    """Calcula el AABB 3D real en coordenadas de mundo de una instancia de colección."""
    col = inst.instance_collection
    assert col is not None, f"{inst.name} sin instance_collection"
    mw = inst.matrix_world
    pts: list[Vector] = []
    for o in col.all_objects:
        if o.type == "MESH" and o.data and o.data.vertices:
            xm = mw @ o.matrix_world
            pts.extend(xm @ v.co for v in o.data.vertices)
    assert pts, f"{inst.name} sin vértices en {col.name}"
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def run_validations(n_tables: int, n_chairs: int) -> None:
    bpy.context.view_layer.update()

    # 1. Exactamente 16 mesas y 96 sillas con coordenadas verificadas
    tables = [o for o in bpy.data.objects if o.name.startswith("Comedor_Mesa_")]
    chairs = [o for o in bpy.data.objects if o.name.startswith("Comedor_Silla_")]
    assert n_tables == 16 and len(tables) == 16, f"Mesas esperadas 16, hay {len(tables)}"
    assert n_chairs == 96 and len(chairs) == 96, f"Sillas esperadas 96, hay {len(chairs)}"
    expected_xy = {(tx, ty) for tx in TABLE_XS for ty in TABLE_YS}
    actual_xy = {(round(o.location.x, 2), round(o.location.y, 2)) for o in tables}
    assert actual_xy == expected_xy, f"Coordenadas de mesas no coinciden: {actual_xy ^ expected_xy}"

    # 2. Política estricta: 100% mobiliario, sanitarios y cocina deben ser instancias COLLECTION
    col_furn = bpy.data.collections["Comedor_Mobiliario_Mesas_Sillas"]
    col_bano = bpy.data.collections["Comedor_Sanitarios_Equipamiento"]
    col_cocina = bpy.data.collections["Comedor_Cocina_Equipamiento"]
    non_bk_furn = [o.name for o in col_furn.objects if not (o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection)]
    non_bk_bano = [o.name for o in col_bano.objects if not (o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection)]
    non_bk_cocina = [o.name for o in col_cocina.objects if not (o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection)]
    assert not non_bk_furn, f"Objetos procedurales detectados en Mobiliario: {non_bk_furn}"
    assert not non_bk_bano, f"Objetos procedurales detectados en Sanitarios: {non_bk_bano}"
    assert not non_bk_cocina, f"Objetos procedurales detectados en Cocina: {non_bk_cocina}"
    assert len(col_furn.objects) == 114, f"Mobiliario esperado 114 instancias (16+96+2), hay {len(col_furn.objects)}"
    assert len(col_bano.objects) == 12, f"Sanitarios esperados 12 instancias (2x6), hay {len(col_bano.objects)}"
    for o in col_furn.objects:
        if o.name.startswith("Comedor_Planta_"):
            assert not (o.location.x >= KITCH_X_IN_MIN - KITCH_W and o.location.y <= KITCH_Y_IN_MAX + KITCH_W), (
                f"Planta {o.name} quedó atrapada dentro de la habitación de cocina: {o.location}"
            )

    # 3. Validaciones estrictas del equipamiento de la Habitación Cerrada de Cocina / Calentamiento
    k_mesones = [o for o in col_cocina.objects if "Meson" in o.name]
    k_micros = [o for o in col_cocina.objects if "Microondas" in o.name]
    k_freezers = [o for o in col_cocina.objects if "MiniFreezer" in o.name]
    k_estantes = [o for o in col_cocina.objects if "Estanteria_" in o.name]
    k_wall_sh = [o for o in col_cocina.objects if "EstantePared_" in o.name]
    assert len(k_mesones) == 1, f"Mesones esperados 1, hay {len(k_mesones)}"
    assert len(k_micros) == 2, f"Microondas esperados 2, hay {len(k_micros)}"
    assert len(k_freezers) == 3, f"Minifreezers esperados 3 (1 horiz + 2 vert), hay {len(k_freezers)}"
    assert len(k_estantes) == 3, f"Estanterías de pie esperadas 3, hay {len(k_estantes)}"
    assert len(k_wall_sh) == 2, f"Estantes murales esperados 2, hay {len(k_wall_sh)}"

    k_aabbs: dict[str, tuple[Vector, Vector]] = {}
    for o in col_cocina.objects:
        mn, mx = instance_world_aabb(o)
        k_aabbs[o.name] = (mn, mx)
        assert mn.x >= KITCH_X_IN_MIN - 0.01 and mx.x <= KITCH_X_IN_MAX + 0.01, (
            f"{o.name} fuera de X cocina [{KITCH_X_IN_MIN}, {KITCH_X_IN_MAX}]: [{mn.x:.3f}, {mx.x:.3f}]"
        )
        assert mn.y >= Y_MIN - 0.01 and mx.y <= KITCH_Y_IN_MAX + 0.01, (
            f"{o.name} fuera de Y cocina [{Y_MIN}, {KITCH_Y_IN_MAX}]: [{mn.y:.3f}, {mx.y:.3f}]"
        )
        assert mn.z >= -0.01 and mx.z <= Z_KITCH_CEIL - 0.05, (
            f"{o.name} fuera de Z cocina: [{mn.z:.3f}, {mx.z:.3f}]"
        )

    # Cero penetración > 5 mm entre unidades apoyadas en el piso de la cocina
    floor_units = [
        o.name for o in col_cocina.objects
        if any(tag in o.name for tag in ("Meson", "MiniFreezer", "Estanteria_", "Papelera"))
    ]
    tol = 0.005
    for i in range(len(floor_units)):
        for j in range(i + 1, len(floor_units)):
            n1, n2 = floor_units[i], floor_units[j]
            mn1, mx1 = k_aabbs[n1]
            mn2, mx2 = k_aabbs[n2]
            ox = min(mx1.x, mx2.x) - max(mn1.x, mn2.x)
            oy = min(mx1.y, mx2.y) - max(mn1.y, mn2.y)
            oz = min(mx1.z, mx2.z) - max(mn1.z, mn2.z)
            assert not (ox > tol and oy > tol and oz > tol), (
                f"Colisión 3D detectada en cocina entre {n1} y {n2}: overlap=({ox:.3f}, {oy:.3f}, {oz:.3f})"
            )

    west_shelf_xmax = max(k_aabbs[o.name][1].x for o in k_estantes)
    east_equip_xmin = min(
        k_aabbs[o.name][0].x
        for o in (k_mesones + [f for f in k_freezers if "Vert_2" not in f.name])
    )
    aisle_w = east_equip_xmin - west_shelf_xmax
    assert aisle_w >= 0.72, f"Pasillo interior de cocina muy estrecho: {aisle_w:.3f} m (< 0.72 m)"

    # 4. Placas de señalización, puertas y equipamiento sanitario BK
    plaques = [o for o in bpy.data.objects if o.name.startswith("Senal_") and not ("Standoff" in o.name or "Icon" in o.name)]
    assert len(plaques) == 6, f"Se esperaban 6 placas Senal_*, hay {len(plaques)}: {[o.name for o in plaques]}"

    bath_door_leaves = [o for o in bpy.data.objects if o.name.startswith("Puerta_Bano") and o.name.endswith("_Hoja")]
    assert len(bath_door_leaves) == 2, f"Se esperaban 2 puertas de baño BK, hay {len(bath_door_leaves)}"
    assert bpy.data.objects.get("Puerta_Cocina_Hoja") is not None, "Falta Puerta_Cocina_Hoja"

    east_leaves = [o for o in bpy.data.objects if o.name.startswith("AccesoEste_Hoja_") and o.name.endswith("_Vidrio")]
    assert len(east_leaves) == 2, f"Se esperaban 2 hojas de acceso Este, hay {len(east_leaves)}"

    vanities = [o for o in col_bano.objects if o.name.endswith("_Vanity_BK")]
    wcs = [o for o in col_bano.objects if o.name.endswith("_WC_BK")]
    mirrors = [o for o in col_bano.objects if o.name.endswith("_Espejo_BK")]
    tp_holders = [o for o in col_bano.objects if o.name.endswith("_Portarrollos_BK")]
    assert len(vanities) == 2 and len(wcs) == 2 and len(mirrors) == 2 and len(tp_holders) == 2, (
        f"Sanitarios BK incompletos: wcs={len(wcs)}, vanities={len(vanities)}, mirrors={len(mirrors)}, tp={len(tp_holders)}"
    )

    # Verificar que todos los sanitarios estén dentro de los límites de los cubículos
    for o in col_bano.objects:
        assert 0.0 <= o.location.x <= BATH_X_MAX + 0.01, f"{o.name} fuera de X sanitario: {o.location.x}"
        assert BATH_Y_S <= o.location.y <= BATH_Y_N, f"{o.name} fuera de Y sanitario: {o.location.y}"

    # 5. Logo 3D IUAC y texto 3D COMEDOR en fachada
    assert bpy.data.objects.get("Fachada_Logo_IUAC_Pivot") is not None, "Falta Fachada_Logo_IUAC_Pivot"
    assert bpy.data.objects.get("Fachada_Texto_COMEDOR") is not None, "Falta Fachada_Texto_COMEDOR"

    # 6. Cero imágenes FILE sin empaquetar
    unpacked = [img.name for img in bpy.data.images if img.source == "FILE" and img.packed_file is None]
    assert not unpacked, f"Imágenes sin empaquetar: {unpacked}"

    print(
        f"[VALIDACION COMEDOR + COCINA SE OK] Objetos: {len(bpy.data.objects)}, "
        f"mobiliario salón: {len(col_furn.objects)} (16 mesas + 96 sillas + 2 plantas), "
        f"cocina BK: {len(col_cocina.objects)} instancias (pasillo libre {aisle_w:.2f} m), "
        f"sanitarios BK: {len(col_bano.objects)}, placas: {len(plaques)}, "
        f"imágenes empaquetadas: {len(bpy.data.images)} (0 sin empaquetar)."
    )


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)

    col_floors = make_collection("Comedor_Pisos_Exterior")
    col_walls = make_collection("Comedor_Muros_Fachada")
    col_doors = make_collection("Comedor_Carpinteria_Puertas_Ventanas")
    col_rodapies = make_collection("Comedor_Rodapies")
    col_ceil = make_collection("Comedor_Techos_Luminarias")
    col_lights = make_collection("Comedor_Iluminacion_Cycles")
    col_furn = make_collection("Comedor_Mobiliario_Mesas_Sillas")
    col_cocina = make_collection("Comedor_Cocina_Equipamiento")
    col_bano = make_collection("Comedor_Sanitarios_Equipamiento")
    col_logos = make_collection("Comedor_Fachada_Logos_3D")
    col_signs = make_collection("Comedor_Senalizacion_Arquitectonica")
    col_cam = make_collection("Comedor_Camaras")

    mats, tpls = load_library_assets()
    tpls.update(build_bk_furniture_templates(mats))
    door_tpl = load_bk_door_templates()

    build_floors_and_exterior(mats, col_floors)
    build_walls_and_facade(mats, col_walls, col_rodapies)
    build_doors_and_windows(mats, door_tpl, col_doors)
    build_ceilings_and_lights(mats, col_ceil, col_lights)
    n_tables, n_chairs = populate_dining_hall(tpls, col_furn)
    populate_kitchen_room(tpls, col_cocina)
    populate_bathrooms(tpls, col_bano)
    build_facade_3d_signage(mats, col_logos)
    build_signage_plaques(mats, col_signs)
    configure_world_and_cameras(col_cam)

    # Limpieza de huérfanos, redimensionado máx 1024px de texturas BK importadas y empaquetado 100% autocontenido
    if door_tpl["leaf"].users == 0:
        bpy.data.meshes.remove(door_tpl["leaf"])
    for _ in range(4):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    for img in list(bpy.data.images):
        if img.source == "FILE" and img.packed_file is None:
            fp = Path(bpy.path.abspath(img.filepath))
            if img.users == 0 or not fp.exists():
                for mat in bpy.data.materials:
                    if mat.use_nodes and mat.node_tree:
                        for node in list(mat.node_tree.nodes):
                            if node.type == "TEX_IMAGE" and node.image == img:
                                mat.node_tree.nodes.remove(node)
                bpy.data.images.remove(img)
                continue
        if img.source in {"FILE", "GENERATED"} and not any(k in img.name.lower() for k in ("comedor_general", "cocina_comedor", "bano_")):
            w, h = img.size[0], img.size[1]
            if w > 1024 or h > 1024:
                sc = 1024.0 / float(max(w, h))
                try:
                    img.scale(max(64, int(w * sc)), max(64, int(h * sc)))
                except Exception:
                    pass
    bpy.ops.file.pack_all()
    for _ in range(2):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    run_validations(n_tables, n_chairs)

    OUTPUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT_BLEND.resolve()), compress=True)
    print(f"[OK] Escena Comedor General guardada en: {OUTPUT_BLEND}")


if __name__ == "__main__":
    main()
