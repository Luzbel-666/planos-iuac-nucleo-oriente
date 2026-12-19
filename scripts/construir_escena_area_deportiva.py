"""
scripts/construir_escena_area_deportiva.py

Construye la escena 3D fotorrealista completa del Área Deportiva y Recreativa
del IUAC Núcleo Oriente (80.00 m x 40.00 m = 3.200,00 m²), fiel al milímetro a
`03_Recursos y Scripts/Scripts/exportar_lamina_area_deportiva.py`, totalmente
aislada de Ala Este - Planta Baja (`escena_ala_este_planta_baja.blend`) y Planta Alta.

Salida:
    escenas/escena_area_deportiva.blend

Uso:
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" --factory-startup -b --python-exit-code 1 --python "scripts/construir_escena_area_deportiva.py"
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Iterable, Sequence

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAT_DEP_DIR = PROJECT_ROOT / "escenas" / "assets" / "materials" / "area_deportiva"
MOD_DEP_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "area_deportiva"
HDRI_DEP_DIR = PROJECT_ROOT / "escenas" / "assets" / "hdri" / "area_deportiva"
TEX_DEP_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "area_deportiva"

MAT_CAF_DIR = PROJECT_ROOT / "escenas" / "assets" / "materials" / "cafeteria"
MAT_COORD_DIR = PROJECT_ROOT / "escenas" / "assets" / "materials" / "coordinacion"
MAT_WALL_DIR = PROJECT_ROOT / "escenas" / "assets" / "materials" / "paredes"
LOGO_3D_PATH = PROJECT_ROOT / "escenas" / "assets" / "models" / "logos" / "logo_iuac_3d.blend"

MANIFEST_PATH = MOD_DEP_DIR / "manifest.json"
OUT_BLEND = PROJECT_ROOT / "escenas" / "escena_area_deportiva.blend"


# ==============================================================================
# UTILIDADES DE COLECCIONES, UVs Y GEOMETRÍA BMESH
# ==============================================================================

def get_or_create_collection(name: str, link_to_scene: bool = True) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    if link_to_scene and col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)
    if not link_to_scene and col.name in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.unlink(col)
    return col


def apply_box_metric_uvs(mesh: bpy.types.Mesh, tile_size: float = 1.0) -> None:
    uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            if az >= ax and az >= ay:
                u, v = co.x / tile_size, co.y / tile_size
            elif ax >= ay:
                u, v = co.y / tile_size, co.z / tile_size
            else:
                u, v = co.x / tile_size, co.z / tile_size
            uv_layer.data[li].uv = (u, v)
    mesh.update()


def finalize_mesh_obj(
    bm: bmesh.types.BMesh,
    name: str,
    mat: bpy.types.Material | Sequence[bpy.types.Material],
    col: bpy.types.Collection,
    smooth: bool = False,
    tile_size: float = 1.0,
    auto_uv: bool = True,
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = smooth
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(35.0)
    if auto_uv:
        apply_box_metric_uvs(mesh, tile_size=tile_size)
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    if isinstance(mat, bpy.types.Material):
        obj.data.materials.append(mat)
    else:
        for m in mat:
            obj.data.materials.append(m)
    return obj


def create_box(
    name: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    bevel_w: float = 0.0,
    tile_size: float = 1.0,
) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    for v in bm.verts:
        v.co = Vector((cx + v.co.x * sx, cy + v.co.y * sy, cz + v.co.z * sz))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel_w > 1e-5:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bevel_w,
            offset_type="OFFSET",
            segments=1,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
    return finalize_mesh_obj(bm, name, mat, col, smooth=False, tile_size=tile_size)


def create_beam_segment(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    width: float,
    height: float,
) -> None:
    """Agrega un perfil rectangular/HSS entre p0 y p1 dentro de un BMesh existente."""
    vec = p1 - p0
    length = vec.length
    if length < 1e-5:
        return
    z_axis = vec.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.96 else Vector((1.0, 0.0, 0.0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()

    hw, hh = width * 0.5, height * 0.5
    corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    v0 = [bm.verts.new(p0 + x_axis * cx + y_axis * cy) for cx, cy in corners]
    v1 = [bm.verts.new(p1 + x_axis * cx + y_axis * cy) for cx, cy in corners]

    bm.faces.new((v0[3], v0[2], v0[1], v0[0]))
    bm.faces.new((v1[0], v1[1], v1[2], v1[3]))
    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new((v0[i], v0[j], v1[j], v1[i]))


def create_cyl_segment(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    radius: float,
    segs: int = 10,
) -> None:
    vec = p1 - p0
    length = vec.length
    if length < 1e-5:
        return
    z_axis = vec.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.96 else Vector((1.0, 0.0, 0.0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()

    ring0 = []
    ring1 = []
    for k in range(segs):
        ang = 2.0 * math.pi * k / segs
        off = x_axis * (radius * math.cos(ang)) + y_axis * (radius * math.sin(ang))
        ring0.append(bm.verts.new(p0 + off))
        ring1.append(bm.verts.new(p1 + off))
    bm.faces.new(list(reversed(ring0)))
    bm.faces.new(ring1)
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((ring0[k], ring0[kn], ring1[kn], ring1[k]))


def create_extruded_poly(
    name: str,
    pts_2d: Sequence[tuple[float, float]],
    z0: float,
    z1: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    tile_size: float = 1.0,
) -> bpy.types.Object:
    bm = bmesh.new()
    bot = [bm.verts.new((p[0], p[1], z0)) for p in pts_2d]
    top = [bm.verts.new((p[0], p[1], z1)) for p in pts_2d]
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    n = len(pts_2d)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    return finalize_mesh_obj(bm, name, mat, col, smooth=False, tile_size=tile_size)


def create_annulus(
    name: str,
    xc: float,
    yc: float,
    r_in: float,
    r_out: float,
    z0: float,
    z1: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    segs: int = 48,
    tile_size: float = 1.0,
) -> bpy.types.Object:
    bm = bmesh.new()
    in_b, out_b, in_t, out_t = [], [], [], []
    for i in range(segs):
        ang = 2.0 * math.pi * i / segs
        ca, sa = math.cos(ang), math.sin(ang)
        in_b.append(bm.verts.new((xc + r_in * ca, yc + r_in * sa, z0)))
        out_b.append(bm.verts.new((xc + r_out * ca, yc + r_out * sa, z0)))
        in_t.append(bm.verts.new((xc + r_in * ca, yc + r_in * sa, z1)))
        out_t.append(bm.verts.new((xc + r_out * ca, yc + r_out * sa, z1)))
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new((in_t[i], out_t[i], out_t[j], in_t[j]))
        bm.faces.new((out_b[i], in_b[i], in_b[j], out_b[j]))
        bm.faces.new((out_b[i], out_b[j], out_t[j], out_t[i]))
        bm.faces.new((in_b[j], in_b[i], in_t[i], in_t[j]))
    return finalize_mesh_obj(bm, name, mat, col, smooth=False, tile_size=tile_size)


# ==============================================================================
# MATERIALES PBR
# ==============================================================================

def load_material_from_blend(blend_path: Path, new_name: str, strip_disp: bool = True) -> bpy.types.Material:
    ap = str(blend_path.resolve())
    assert blend_path.exists(), f"Falta material: {ap}"
    with bpy.data.libraries.load(ap, link=False) as (df, dt):
        assert df.materials, f"Sin materiales en {ap}"
        dt.materials = [df.materials[0]]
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


def tint_material(
    mat: bpy.types.Material,
    tint: tuple[float, float, float, float],
    sat: float = 1.0,
    val: float = 1.0,
    fac: float = 0.85,
) -> None:
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return
    bc = bsdf.inputs["Base Color"]
    if bc.is_linked:
        src = bc.links[0].from_socket
        nt.links.remove(bc.links[0])
        hue = nt.nodes.new("ShaderNodeHueSaturation")
        hue.inputs["Saturation"].default_value = sat
        hue.inputs["Value"].default_value = val
        mix = nt.nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MULTIPLY"
        mix.inputs["Fac"].default_value = fac
        mix.inputs["Color2"].default_value = tint
        nt.links.new(src, hue.inputs["Color"])
        nt.links.new(hue.outputs["Color"], mix.inputs["Color1"])
        nt.links.new(mix.outputs["Color"], bc)
    else:
        bc.default_value = tint


def set_mapping_scale(mat: bpy.types.Material, scale: tuple[float, float, float]) -> None:
    if not mat.use_nodes:
        return
    for n in mat.node_tree.nodes:
        if n.type == "MAPPING":
            n.inputs["Scale"].default_value = scale


def add_macro_variation_to_grass(mat: bpy.types.Material) -> None:
    """Agrega variación macro procedural (Noise escala 0.05) sobre el césped para evitar tiling."""
    if not mat.use_nodes:
        return
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return
    bc = bsdf.inputs["Base Color"]

    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.065
    noise.inputs["Detail"].default_value = 4.0
    noise.inputs["Roughness"].default_value = 0.58

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.76, 0.84, 0.72, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (1.08, 1.12, 0.94, 1.0)

    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])

    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs["Fac"].default_value = 0.65
    if bc.is_linked:
        src = bc.links[0].from_socket
        nt.links.remove(bc.links[0])
        nt.links.new(src, mix.inputs["Color1"])
    else:
        mix.inputs["Color1"].default_value = (0.14, 0.30, 0.09, 1.0)
    nt.links.new(ramp.outputs["Color"], mix.inputs["Color2"])
    nt.links.new(mix.outputs["Color"], bc)


def make_simple_mat(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float = 0.45,
    metallic: float = 0.0,
    transmission: float = 0.0,
    ior: float = 1.50,
    alpha: float = 1.0,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if transmission > 0.0:
        bsdf.inputs["Transmission"].default_value = transmission
        bsdf.inputs["IOR"].default_value = ior
    if alpha < 0.99:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND"
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission"].default_value = emission
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def make_pbr_image_mat(
    name: str,
    color_path: Path,
    rough_path: Path | None = None,
    metal_path: Path | None = None,
    bump_path: Path | None = None,
    bump_strength: float = 0.18,
    metallic_val: float = 0.0,
    use_alpha: bool = False,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Metallic"].default_value = metallic_val

    def _load(p: Path, colorspace: str) -> bpy.types.ShaderNodeTexImage:
        img = bpy.data.images.load(str(p.resolve()), check_existing=True)
        img.colorspace_settings.name = colorspace
        tn = nodes.new("ShaderNodeTexImage")
        tn.image = img
        return tn

    tc = _load(color_path, "sRGB")
    links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    if use_alpha:
        links.new(tc.outputs["Alpha"], bsdf.inputs["Alpha"])
        mat.blend_method = "HASHED"
        mat.shadow_method = "HASHED"
        mat.use_backface_culling = False

    if rough_path and rough_path.exists():
        tr = _load(rough_path, "Non-Color")
        links.new(tr.outputs["Color"], bsdf.inputs["Roughness"])

    if metal_path and metal_path.exists():
        tm = _load(metal_path, "Non-Color")
        links.new(tm.outputs["Color"], bsdf.inputs["Metallic"])

    if bump_path and bump_path.exists():
        tb = _load(bump_path, "Non-Color")
        bn = nodes.new("ShaderNodeBump")
        bn.inputs["Strength"].default_value = bump_strength
        bn.inputs["Distance"].default_value = 0.008
        links.new(tb.outputs["Color"], bn.inputs["Height"])
        links.new(bn.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def build_materials() -> dict[str, bpy.types.Material]:
    mats: dict[str, bpy.types.Material] = {}

    # 1. Césped interior + exterior
    m_grass = load_material_from_blend(MAT_DEP_DIR / "grass_bk.blend", "Dep_Cesped_Parque")
    set_mapping_scale(m_grass, (1.0, 1.0, 1.0))
    add_macro_variation_to_grass(m_grass)
    mats["grass"] = m_grass

    m_grass_ext = m_grass.copy()
    m_grass_ext.name = "Dep_Cesped_Exterior"
    tint_material(m_grass_ext, (0.85, 0.88, 0.78, 1.0), sat=0.82, val=0.92, fac=0.75)
    mats["grass_ext"] = m_grass_ext

    # 2. Adoquines en espiga (Herringbone)
    m_herr = load_material_from_blend(MAT_DEP_DIR / "herringbone_paver_bk.blend", "Dep_Adoquin_Espiga")
    set_mapping_scale(m_herr, (1.0, 1.0, 1.0))
    mats["herringbone"] = m_herr

    # 3. Pavimento plazas y pasillos
    m_plaza = load_material_from_blend(MAT_DEP_DIR / "plaza_paving_bk.blend", "Dep_Pavimento_Plaza")
    set_mapping_scale(m_plaza, (1.0, 1.0, 1.0))
    tint_material(m_plaza, (0.94, 0.93, 0.91, 1.0), sat=0.55, val=1.08, fac=0.55)
    mats["plaza"] = m_plaza

    # 4. Asfalto vialidad oeste
    m_asph = load_material_from_blend(MAT_DEP_DIR / "asphalt_bk.blend", "Dep_Asfalto_Acceso")
    set_mapping_scale(m_asph, (1.0, 1.0, 1.0))
    mats["asphalt"] = m_asph

    # 5. Concreto arquitectónico (gradas, brocales, bordillos, losas)
    m_conc = load_material_from_blend(MAT_CAF_DIR / "polished_concrete_bk.blend", "Dep_Concreto_Armado")
    set_mapping_scale(m_conc, (1.0, 1.0, 1.0))
    tint_material(m_conc, (0.92, 0.93, 0.94, 1.0), sat=0.18, val=1.22, fac=0.72)
    mats["concrete"] = m_conc

    m_conc_curb = m_conc.copy()
    m_conc_curb.name = "Dep_Concreto_Bordillo"
    tint_material(m_conc_curb, (0.82, 0.83, 0.84, 1.0), sat=0.18, val=1.08, fac=0.60)
    mats["curb"] = m_conc_curb

    m_caney_floor = m_conc.copy()
    m_caney_floor.name = "Dep_Piso_Caney"
    tint_material(m_caney_floor, (0.92, 0.89, 0.84, 1.0), sat=0.38, val=1.12, fac=0.65)
    mats["caney_floor"] = m_caney_floor

    # 6. Cubiertas metálicas termoacústicas (Azul Marino IUAC superior + intradós arquitectónico claro luminoso)
    m_roof_top = load_material_from_blend(MAT_DEP_DIR / "corrugated_roof_bk.blend", "Dep_Cubierta_Azul_IUAC")
    set_mapping_scale(m_roof_top, (1.0, 1.0, 1.0))
    tint_material(m_roof_top, (0.045, 0.14, 0.27, 1.0), sat=0.95, val=0.85, fac=0.92)
    bsdf_rt = next(n for n in m_roof_top.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf_rt.inputs["Metallic"].default_value = 0.55
    if not bsdf_rt.inputs["Roughness"].is_linked:
        bsdf_rt.inputs["Roughness"].default_value = 0.34
    mats["roof_navy"] = m_roof_top

    mats["roof_under"] = make_simple_mat(
        "Dep_Cubierta_Intrados_Claro", (0.88, 0.90, 0.92, 1.0), roughness=0.42, metallic=0.12
    )

    # 7. Estructuras HSS, granito, madera, estuco blanco, acero inox
    mats["steel_hss"] = load_material_from_blend(MAT_COORD_DIR / "black_powder_coat.blend", "Dep_Acero_HSS")
    mats["granite"] = load_material_from_blend(MAT_CAF_DIR / "granite_grey_bk.blend", "Dep_Granito_Barra")
    mats["stainless"] = load_material_from_blend(MAT_CAF_DIR / "stainless_steel_bk.blend", "Dep_Acero_Inox")
    mats["wood_oak"] = load_material_from_blend(MAT_COORD_DIR / "polished_oak_wood.blend", "Dep_Madera_Caney")
    mats["wall_white"] = load_material_from_blend(MAT_WALL_DIR / "brushed_paint_white_2k.blend", "Dep_Estuco_Blanco")

    # 8. Materiales institucionales y deportivos dedicados
    mats["iuac_navy"] = make_simple_mat("Dep_IUAC_Azul_Marino", (0.035, 0.11, 0.22, 1.0), roughness=0.38, metallic=0.15)
    mats["iuac_red"] = make_simple_mat("Dep_IUAC_Rojo", (0.68, 0.06, 0.08, 1.0), roughness=0.34, metallic=0.05)
    mats["white_paint"] = make_simple_mat("Dep_Pintura_Blanca", (0.94, 0.95, 0.96, 1.0), roughness=0.32, metallic=0.05)
    mats["orange_rim"] = make_simple_mat("Dep_Aro_Naranja", (0.85, 0.22, 0.03, 1.0), roughness=0.28, metallic=0.65)
    mats["yellow_safety"] = make_simple_mat("Dep_Amarillo_Seguridad", (0.92, 0.72, 0.05, 1.0), roughness=0.40, metallic=0.0)
    mats["glass_board"] = make_simple_mat(
        "Dep_Vidrio_Tablero", (0.92, 0.97, 1.0, 1.0), roughness=0.04, metallic=0.0, transmission=0.92, ior=1.52
    )
    mats["net_white"] = make_simple_mat("Dep_Red_Nylon", (0.94, 0.94, 0.92, 1.0), roughness=0.65, metallic=0.0)
    mats["pad_navy"] = make_simple_mat("Dep_Acolchado_Azul", (0.04, 0.13, 0.26, 1.0), roughness=0.52, metallic=0.0)
    mats["soil"] = make_simple_mat("Dep_Tierra_Jardinera", (0.14, 0.09, 0.05, 1.0), roughness=0.92, metallic=0.0)
    mats["led_5000k"] = make_simple_mat(
        "Dep_LED_5000K", (0.96, 0.98, 1.0, 1.0), roughness=0.15,
        emission=(0.95, 0.97, 1.0, 1.0), emission_strength=14.0
    )
    mats["led_3000k"] = make_simple_mat(
        "Dep_LED_3000K", (1.0, 0.91, 0.74, 1.0), roughness=0.20,
        emission=(1.0, 0.87, 0.64, 1.0), emission_strength=10.0
    )

    # 9. Cancha FIBA 4K PBR
    mats["cancha_fiba"] = make_pbr_image_mat(
        "Mat_Cancha_FIBA_4K",
        TEX_DEP_DIR / "cancha_fiba_color.png",
        rough_path=TEX_DEP_DIR / "cancha_fiba_roughness.png",
        bump_path=TEX_DEP_DIR / "cancha_fiba_bump.png",
        bump_strength=0.12,
        metallic_val=0.0,
    )

    # 10. Malla ciclón RGBA transparente
    mats["chainlink"] = make_pbr_image_mat(
        "Mat_Malla_Ciclon",
        TEX_DEP_DIR / "chainlink_color.png",
        rough_path=TEX_DEP_DIR / "chainlink_roughness.png",
        bump_path=TEX_DEP_DIR / "chainlink_bump.png",
        bump_strength=0.20,
        metallic_val=0.80,
        use_alpha=True,
    )

    # 11. 6 Placas PBR institucionales IUAC
    for stem in (
        "acceso_complejo",
        "zona_1_cancha",
        "zona_2_gradas_n1",
        "zona_3_gradas_n2",
        "zona_4_gradas_o",
        "zona_5_caney",
    ):
        mats[f"plaque_{stem}"] = make_pbr_image_mat(
            f"Mat_Placa_{stem}",
            TEX_DEP_DIR / f"{stem}_color.png",
            rough_path=TEX_DEP_DIR / f"{stem}_roughness.png",
            metal_path=TEX_DEP_DIR / f"{stem}_metallic.png",
            bump_path=TEX_DEP_DIR / f"{stem}_bump.png",
            bump_strength=0.08,
        )

    return mats


# ==============================================================================
# CARGA DE PLANTILLAS 3D E INSTANCIACIÓN
# ==============================================================================

def load_template(
    key: str,
    path: Path,
    fmt: str,
    exclude_substrings: tuple[str, ...] = ("boolean", "pared_blanca", "backdrop", "studio"),
    base_center_z_band: float | None = None,
) -> tuple[bpy.types.Collection, Vector, Vector, Vector]:
    """
    Carga un modelo (.blend o .glb) en una colección oculta `_Tpl_<key>`.
    Retorna (tpl_col, bbox_min, bbox_max, anchor_xy_zmin).
    Si `base_center_z_band` está definido (ej. 0.50m para palmeras con tronco inclinado),
    el pivote XY se calcula con los vértices cercanos a la base para centrar el tronco.
    """
    tpl_col = get_or_create_collection(f"_Tpl_{key}", link_to_scene=False)
    ap = str(path.resolve())
    assert path.exists(), f"No existe modelo {ap}"

    imported: list[bpy.types.Object] = []
    if fmt == "blend":
        with bpy.data.libraries.load(ap, link=False) as (df, dt):
            dt.objects = list(df.objects)
        for o in dt.objects:
            if o is None or o.type in {"CAMERA", "LIGHT"}:
                if o is not None and o.name in bpy.data.objects:
                    bpy.data.objects.remove(o, do_unlink=True)
                continue
            if any(sub in o.name.lower() for sub in exclude_substrings):
                bpy.data.objects.remove(o, do_unlink=True)
                continue
            tpl_col.objects.link(o)
            imported.append(o)
    else:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=ap)
        new_objs = [o for o in bpy.data.objects if o not in before]
        for o in new_objs:
            if o.type in {"CAMERA", "LIGHT"} or any(sub in o.name.lower() for sub in exclude_substrings):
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

    # Enlazar temporalmente para evaluar matrix_world y calcular bbox preciso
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
            ax = 0.5 * (min(p.x for p in base_pts) + max(p.x for p in base_pts))
            ay = 0.5 * (min(p.y for p in base_pts) + max(p.y for p in base_pts))
            anchor = Vector((ax, ay, mn.z))
        else:
            anchor = Vector((0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), mn.z))
    else:
        anchor = Vector((0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), mn.z))

    return tpl_col, mn, mx, anchor


def spawn_instance(
    name: str,
    tpl: tuple[bpy.types.Collection, Vector, Vector, Vector],
    target_col: bpy.types.Collection,
    pos: tuple[float, float, float],
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: float | tuple[float, float, float] = 1.0,
    z_ref_mode: str = "min",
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

    z_ref = anchor.z if z_ref_mode == "min" else (0.5 * (mn.z + mx.z) if z_ref_mode == "center" else 0.0)
    ref_local = Vector((anchor.x, anchor.y, z_ref))

    rot_m = Euler((math.radians(rot_deg[0]), math.radians(rot_deg[1]), math.radians(rot_deg[2])), "XYZ").to_matrix().to_4x4()
    scale_m = Matrix.Diagonal((sx, sy, sz, 1.0))
    offset_world = (rot_m @ scale_m) @ ref_local
    loc = Vector(pos) - Vector((offset_world.x, offset_world.y, offset_world.z))

    inst.matrix_world = Matrix.Translation(loc) @ rot_m @ scale_m
    return inst


# ==============================================================================
# PLACAS DE SEÑALIZACIÓN INSTITUCIONAL
# ==============================================================================

def create_plaque(
    name: str,
    center: tuple[float, float, float],
    width: float,
    height: float,
    facing: str,
    mat_face: bpy.types.Material,
    mat_metal: bpy.types.Material,
    col: bpy.types.Collection,
) -> None:
    """
    Crea una placa de aluminio biselada con 4 standoffs cromados mirando en la dirección `facing`
    ('-X', '+X', '-Y', '+Y').
    """
    thick = 0.012
    standoff = 0.018
    cx, cy, cz = center

    # Crear en espacio local mirando hacia -Y (cara frontal en y = -thick/2, ancho en X, alto en Z)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * width, v.co.y * thick, v.co.z * height))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        is_front = poly.normal.y < -0.5
        poly.material_index = 0 if is_front else 1
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            u = (co.x + width * 0.5) / width
            v = (co.z + height * 0.5) / height
            uv_layer.data[li].uv = (u, v)
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    obj.data.materials.append(mat_face)
    obj.data.materials.append(mat_metal)

    # 4 pernos standoffs en el respaldo
    bm_p = bmesh.new()
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            px = sx * (width * 0.5 - 0.025)
            pz = sz * (height * 0.5 - 0.022)
            create_cyl_segment(bm_p, Vector((px, thick * 0.5, pz)), Vector((px, thick * 0.5 + standoff, pz)), 0.007, segs=10)
            create_cyl_segment(bm_p, Vector((px, -thick * 0.5 - 0.004, pz)), Vector((px, -thick * 0.5, pz)), 0.008, segs=10)
    pins_obj = finalize_mesh_obj(bm_p, f"{name}_Pins", mat_metal, col, smooth=True, tile_size=0.2)

    rot_map = {
        "-Y": 0.0,
        "+Y": math.pi,
        "+X": math.pi * 0.5,
        "-X": -math.pi * 0.5,
    }
    rz = rot_map[facing]
    shift_map = {
        "-Y": Vector((0.0, -(standoff + thick * 0.5), 0.0)),
        "+Y": Vector((0.0, +(standoff + thick * 0.5), 0.0)),
        "+X": Vector((+(standoff + thick * 0.5), 0.0, 0.0)),
        "-X": Vector((-(standoff + thick * 0.5), 0.0, 0.0)),
    }
    loc = Vector((cx, cy, cz)) + shift_map[facing]
    for o in (obj, pins_obj):
        o.location = loc
        o.rotation_euler = (0.0, 0.0, rz)


# ==============================================================================
# 1. TERRENO, VIALIDAD Y VALLA PERIMETRAL
# ==============================================================================

def build_terrain_and_perimeter(
    mats: dict[str, bpy.types.Material],
    tpl_logo: tuple[bpy.types.Collection, Vector, Vector, Vector] | None,
) -> None:
    col_ter = get_or_create_collection("01_Terreno_y_Vialidad")
    col_per = get_or_create_collection("02_Cerramiento_Perimetral")

    # Explanada contexto exterior extendida al horizonte (-350..430, -350..390)
    create_box("Terreno_Exterior", -350.0, 430.0, -350.0, 390.0, -0.35, -0.05, mats["grass_ext"], col_ter, tile_size=5.0)

    # Calle de acceso asfaltada al Oeste + acera peatonal extendidas al horizonte
    create_box("Vialidad_Asfalto_Oeste", -13.5, -1.6, -350.0, 390.0, -0.08, -0.02, mats["asphalt"], col_ter, tile_size=3.5)
    create_box("Acera_Peatonal_Oeste", -1.6, 0.0, -60.0, 100.0, -0.05, 0.03, mats["concrete"], col_ter, bevel_w=0.01, tile_size=2.0)
    # Línea vial amarilla discontinua en la calle exterior
    for ly in range(-90, 130, 6):
        create_box(f"Vialidad_Linea_{ly}", -7.65, -7.45, float(ly), float(ly + 3.0), -0.02, -0.015, mats["yellow_safety"], col_ter)

    # Parcela interior 80.00 m x 40.00 m (césped parque en Z = 0.00)
    create_box("Parcela_Cesped_80x40", 0.0, 80.0, 0.0, 40.0, -0.25, 0.00, mats["grass"], col_ter, tile_size=3.0)

    # Valla perimetral H = 2.50 m (interrumpida en Acceso Principal X=0, Y=12..16)
    fence_segments = [
        ((0.0, 0.0), (80.0, 0.0)),      # Sur
        ((80.0, 0.0), (80.0, 40.0)),    # Este
        ((80.0, 40.0), (0.0, 40.0)),    # Norte
        ((0.0, 40.0), (0.0, 16.50)),    # Oeste Norte
        ((0.0, 9.60), (0.0, 0.0)),      # Oeste Sur (hasta el murete totémico Y=9.60..11.50)
    ]

    bm_posts = bmesh.new()
    bm_mesh = bmesh.new()
    bm_curb = bmesh.new()

    for (x0, y0), (x1, y1) in fence_segments:
        p0 = Vector((x0, y0, 0.0))
        p1 = Vector((x1, y1, 0.0))
        seg_len = (p1 - p0).length
        dir_v = (p1 - p0).normalized()

        # Murete/brocal inferior de concreto Z = 0.00..0.30
        create_beam_segment(bm_curb, Vector((x0, y0, 0.15)), Vector((x1, y1, 0.15)), 0.22, 0.30)

        # Travesaños metálicos en Z = 0.35, 1.40 y 2.50
        for rz in (0.35, 1.42, 2.50):
            create_cyl_segment(bm_posts, Vector((x0, y0, rz)), Vector((x1, y1, rz)), 0.028, segs=8)

        # Postes tubulares cada ~4.0 m
        n_div = max(1, int(round(seg_len / 4.0)))
        for k in range(n_div + 1):
            t = k / n_div
            px = x0 + t * (x1 - x0)
            py = y0 + t * (y1 - y0)
            create_cyl_segment(bm_posts, Vector((px, py, 0.28)), Vector((px, py, 2.54)), 0.045, segs=10)

        # Paño de malla ciclón (Z = 0.32..2.50)
        va = bm_mesh.verts.new((x0, y0, 0.32))
        vb = bm_mesh.verts.new((x1, y1, 0.32))
        vc = bm_mesh.verts.new((x1, y1, 2.50))
        vd = bm_mesh.verts.new((x0, y0, 2.50))
        bm_mesh.faces.new((va, vb, vc, vd))

    # 4 Mojones / Columnas esquineras
    for cx, cy in ((0.0, 0.0), (80.0, 0.0), (80.0, 40.0), (0.0, 40.0)):
        create_box(f"Mojon_{int(cx)}_{int(cy)}", cx - 0.18, cx + 0.18, cy - 0.18, cy + 0.18, 0.0, 2.65, mats["concrete"], col_per, bevel_w=0.015)

    finalize_mesh_obj(bm_curb, "Valla_Perimetral_Brocal", mats["concrete"], col_per, tile_size=1.5)
    finalize_mesh_obj(bm_posts, "Valla_Perimetral_Postes", mats["steel_hss"], col_per, smooth=True, tile_size=0.5)
    finalize_mesh_obj(bm_mesh, "Valla_Perimetral_Malla", mats["chainlink"], col_per, smooth=False, tile_size=0.50)

    # Portal Institucional de Acceso Principal (X = 0.00, Y = 12.00..16.00)
    for tag, py in (("Sur", 11.72), ("Norte", 16.28)):
        create_box(f"Portal_Machon_{tag}", -0.28, 0.28, py - 0.28, py + 0.28, 0.0, 2.85, mats["wall_white"], col_per, bevel_w=0.015, tile_size=1.2)
        create_box(f"Portal_Capitel_{tag}", -0.34, 0.34, py - 0.34, py + 0.34, 2.85, 2.98, mats["iuac_navy"], col_per, bevel_w=0.01)
        create_box(f"Portal_Zocalo_{tag}", -0.32, 0.32, py - 0.32, py + 0.32, 0.0, 0.35, mats["iuac_navy"], col_per, bevel_w=0.01)

    # Murete totémico institucional al Sur del Acceso (Y = 9.60..11.45, X = -0.22..0.22, Z = 0.00..2.45)
    create_box("Portal_Murete_Totem", -0.22, 0.22, 9.60, 11.45, 0.0, 2.40, mats["wall_white"], col_per, bevel_w=0.015, tile_size=1.5)
    create_box("Portal_Murete_Remate", -0.26, 0.26, 9.56, 11.48, 2.40, 2.52, mats["iuac_navy"], col_per, bevel_w=0.01)
    create_box("Portal_Murete_Base", -0.26, 0.26, 9.56, 11.48, 0.0, 0.32, mats["iuac_navy"], col_per, bevel_w=0.01)

    # Placa institucional de acceso + Escudo 3D IUAC mirando hacia el Oeste (-X)
    create_plaque("Placa_Acceso_Complejo", (-0.22, 10.52, 0.72), 0.76, 0.23, "-X", mats["plaque_acceso_complejo"], mats["stainless"], col_per)
    if tpl_logo is not None:
        # Escudo 3D IUAC (ancho ~2.20 m en local X -> escalar 0.56 -> 1.23 m de ancho, centrado en Y=10.52, Z=1.68)
        spawn_instance(
            "Logo_IUAC_3D_Portal",
            tpl_logo,
            col_per,
            pos=(-0.225, 10.52, 1.68),
            rot_deg=(0.0, 0.0, -90.0),
            scale=0.56,
            z_ref_mode="center",
        )

    # Portón metálico de doble hoja batiente abierto hacia adentro (75° y -75°)
    for tag, hy, ang_deg in (("Sur", 12.02, 72.0), ("Norte", 15.98, -72.0)):
        bm_g = bmesh.new()
        gw = 1.92
        gh = 2.25
        sign = 1.0 if tag == "Sur" else -1.0
        # Marco rectangular de hoja en local X = 0..gw (pivot en x=0)
        create_beam_segment(bm_g, Vector((0, 0, 0.12)), Vector((gw, 0, 0.12)), 0.05, 0.05)
        create_beam_segment(bm_g, Vector((0, 0, gh)), Vector((gw, 0, gh)), 0.05, 0.05)
        create_beam_segment(bm_g, Vector((0, 0, 1.15)), Vector((gw, 0, 1.15)), 0.04, 0.04)
        create_beam_segment(bm_g, Vector((0.025, 0, 0.12)), Vector((0.025, 0, gh)), 0.05, 0.05)
        create_beam_segment(bm_g, Vector((gw - 0.025, 0, 0.12)), Vector((gw - 0.025, 0, gh)), 0.05, 0.05)
        # Barrotes verticales cada 0.18 m
        for bx in np.linspace(0.18, gw - 0.18, 9):
            create_beam_segment(bm_g, Vector((float(bx), 0, 0.14)), Vector((float(bx), 0, gh - 0.02)), 0.022, 0.022)
        g_obj = finalize_mesh_obj(bm_g, f"Portal_Porton_Hoja_{tag}", mats["steel_hss"], col_per, tile_size=0.5)
        g_obj.location = (0.0, hy, 0.0)
        # Base mirando hacia +Y (Sur) o -Y (Norte), luego abrir hacia +X interior
        base_rz = math.radians(90.0 if sign > 0 else -90.0)
        open_rz = base_rz - math.radians(ang_deg)
        g_obj.rotation_euler = (0.0, 0.0, open_rz)


# ==============================================================================
# 2. PLAZAS, 3 CAMINOS EN ESPIGA (HERRINGBONE) Y ROTONDA ESTE
# ==============================================================================

def catmull_rom_chain(waypoints: Sequence[tuple[float, float]], samples_per_seg: int = 10) -> list[tuple[float, float]]:
    pts = np.array(waypoints, dtype=float)
    result: list[tuple[float, float]] = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for t in np.linspace(0.0, 1.0, samples_per_seg, endpoint=(i == len(pts) - 3)):
            pos = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * (t ** 2)
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * (t ** 3)
            )
            result.append((float(pos[0]), float(pos[1])))
    return result


def build_path_corridor(
    center_pts: Sequence[tuple[float, float]], half_w: float
) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    left_e, right_e = [], []
    n = len(center_pts)
    for i in range(n):
        x, y = center_pts[i]
        if i == 0:
            dx, dy = center_pts[1][0] - x, center_pts[1][1] - y
        elif i == n - 1:
            dx, dy = x - center_pts[i - 1][0], y - center_pts[i - 1][1]
        else:
            dx, dy = center_pts[i + 1][0] - center_pts[i - 1][0], center_pts[i + 1][1] - center_pts[i - 1][1]
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        left_e.append((x + nx * half_w, y + ny * half_w))
        right_e.append((x - nx * half_w, y - ny * half_w))
    return left_e, right_e


def build_ribbon_pathway(
    name: str,
    left_e: Sequence[tuple[float, float]],
    right_e: Sequence[tuple[float, float]],
    mat_paver: bpy.types.Material,
    mat_curb: bpy.types.Material,
    col: bpy.types.Collection,
    z_top: float = 0.048,
    skip_circle: tuple[float, float, float] | None = None,
) -> None:
    bm_p = bmesh.new()
    bm_c = bmesh.new()
    curb_w = 0.10
    curb_z = 0.068

    n = len(left_e)
    for i in range(n - 1):
        lx0, ly0 = left_e[i]
        lx1, ly1 = left_e[i + 1]
        rx0, ry0 = right_e[i]
        rx1, ry1 = right_e[i + 1]

        if skip_circle is not None:
            cx, cy, cr = skip_circle
            mx = 0.25 * (lx0 + lx1 + rx0 + rx1)
            my = 0.25 * (ly0 + ly1 + ry0 + ry1)
            if math.hypot(mx - cx, my - cy) < cr:
                continue

        # Tramo de pavimento adoquín (prisma de z=0.0 a z_top)
        b0 = bm_p.verts.new((lx0, ly0, 0.0))
        b1 = bm_p.verts.new((rx0, ry0, 0.0))
        b2 = bm_p.verts.new((rx1, ry1, 0.0))
        b3 = bm_p.verts.new((lx1, ly1, 0.0))
        t0 = bm_p.verts.new((lx0, ly0, z_top))
        t1 = bm_p.verts.new((rx0, ry0, z_top))
        t2 = bm_p.verts.new((rx1, ry1, z_top))
        t3 = bm_p.verts.new((lx1, ly1, z_top))
        bm_p.faces.new((t0, t1, t2, t3))
        bm_p.faces.new((b3, b2, b1, b0))
        bm_p.faces.new((b0, b3, t3, t0))
        bm_p.faces.new((b1, b2, t2, t1))

        # Bordillos laterales izquierdo y derecho (omitir dentro de radio rotonda + 0.35m)
        draw_curb = True
        if skip_circle is not None:
            cx, cy, cr = skip_circle
            mx = 0.25 * (lx0 + lx1 + rx0 + rx1)
            my = 0.25 * (ly0 + ly1 + ry0 + ry1)
            if math.hypot(mx - cx, my - cy) < cr + 0.45:
                draw_curb = False
        if draw_curb:
            create_beam_segment(bm_c, Vector((lx0, ly0, curb_z * 0.5)), Vector((lx1, ly1, curb_z * 0.5)), curb_w, curb_z)
            create_beam_segment(bm_c, Vector((rx0, ry0, curb_z * 0.5)), Vector((rx1, ry1, curb_z * 0.5)), curb_w, curb_z)

    finalize_mesh_obj(bm_p, f"{name}_Pavimento", mat_paver, col, tile_size=1.35)
    finalize_mesh_obj(bm_c, f"{name}_Bordillos", mat_curb, col, tile_size=1.0)


def build_plazas_paths_rotonda(
    mats: dict[str, bpy.types.Material],
    tpl_bench: tuple[bpy.types.Collection, Vector, Vector, Vector],
) -> None:
    col = get_or_create_collection("03_Caminos_Plazas_Rotonda")

    # Plazas y pasillos peatonales en concreto/adoquín claro (Z = 0.00..0.04 m)
    create_box("Plaza_Acceso_Principal", -1.50, 8.05, 12.00, 16.00, 0.0, 0.04, mats["plaza"], col, bevel_w=0.008, tile_size=2.2)
    create_box("Plaza_Central", 14.95, 23.15, 5.80, 26.05, 0.0, 0.04, mats["plaza"], col, bevel_w=0.008, tile_size=2.4)
    create_box("Pasillo_Norte_GradasOeste", 9.60, 15.05, 21.50, 26.05, 0.0, 0.038, mats["plaza"], col, bevel_w=0.008, tile_size=2.2)
    create_box("Pasillo_Concourse_Norte", 23.05, 53.10, 23.90, 26.55, 0.0, 0.04, mats["plaza"], col, bevel_w=0.008, tile_size=2.4)

    # Camino 1: Acceso Principal -> Caney Sur
    waypoints_caney = [
        (0.0, 14.0), (1.0, 14.0), (2.5, 14.8), (4.5, 17.5),
        (6.8, 21.0), (9.0, 23.8), (10.5, 25.0), (11.5, 25.5), (11.5, 26.0),
    ]
    smooth_caney = catmull_rom_chain(waypoints_caney, 10)
    l1, r1 = build_path_corridor(smooth_caney, half_w=0.70)
    l1[0], r1[0] = (0.0, 14.70), (0.0, 13.30)
    l1[-1], r1[-1] = (10.80, 26.05), (12.20, 26.05)
    build_ribbon_pathway("Camino_01_Acceso_Caney", l1, r1, mats["herringbone"], mats["curb"], col, z_top=0.050)

    # Camino 2: Caney Este -> Concourse Gradas Norte / Cancha
    waypoints_conn = [
        (16.5, 30.0), (17.5, 30.0), (19.0, 29.2), (20.5, 28.0), (21.8, 26.8), (22.8, 26.0),
    ]
    smooth_conn = catmull_rom_chain(waypoints_conn, 10)
    l2, r2 = build_path_corridor(smooth_conn, half_w=0.65)
    l2[0], r2[0] = (16.45, 30.65), (16.45, 29.35)
    build_ribbon_pathway("Camino_02_Caney_Cancha", l2, r2, mats["herringbone"], mats["curb"], col, z_top=0.050)

    # Camino 3: Puerta P-3 Este -> Parque Este y Rotonda (68.0, 9.0)
    path_east_raw = [
        (53.90, 9.20), (53.90, 9.20), (55.5, 9.35), (57.5, 9.8), (60.5, 10.2),
        (63.5, 9.8), (66.5, 9.2), (69.5, 9.0), (72.5, 9.5), (75.2, 10.5), (75.2, 10.5),
    ]
    smooth_east = catmull_rom_chain(path_east_raw, 8)
    l3, r3 = build_path_corridor(smooth_east, half_w=0.90)
    l3[0], r3[0] = (53.85, 10.10), (53.85, 8.30)
    build_ribbon_pathway(
        "Camino_03_Parque_Este", l3, r3, mats["herringbone"], mats["curb"], col,
        z_top=0.050, skip_circle=(68.0, 9.0, 3.85),
    )

    # Rotonda Paisajística Este (xc=68.0, yc=9.0, r_int=2.40, r_ext=4.20)
    r_xc, r_yc = 68.0, 9.0
    create_annulus("Rotonda_Anillo_Adoquin", r_xc, r_yc, 2.40, 4.20, 0.0, 0.056, mats["herringbone"], col, segs=56, tile_size=1.4)
    create_annulus("Rotonda_Bordillo_Ext", r_xc, r_yc, 4.18, 4.34, 0.0, 0.085, mats["curb"], col, segs=56, tile_size=1.0)
    create_annulus("Rotonda_Bordillo_Int", r_xc, r_yc, 2.26, 2.42, 0.0, 0.16, mats["curb"], col, segs=48, tile_size=1.0)

    # Jardinera central elevada (tierra/césped dentro del alcorque de la rotonda)
    bm_j = bmesh.new()
    bmesh.ops.create_cone(bm_j, cap_ends=True, cap_tris=False, segments=48, radius1=2.26, radius2=2.26, depth=0.11)
    for v in bm_j.verts:
        v.co += Vector((r_xc, r_yc, 0.055))
    finalize_mesh_obj(bm_j, "Rotonda_Jardinera_Central", mats["grass"], col, tile_size=2.0)

    # 2 Bancos de Parque alrededor de la Rotonda (135° y 225°, radio = 4.80 m)
    for idx, ang_deg in enumerate((135.0, 225.0), start=1):
        rad = math.radians(ang_deg)
        bx = r_xc + 4.85 * math.cos(rad)
        by = r_yc + 4.85 * math.sin(rad)
        # Base de loseta de concreto rotada tangencialmente
        pad = create_box(f"Rotonda_Banco_Base_{idx}", -1.10, 1.10, -0.45, 0.45, 0.0, 0.04, mats["concrete"], col, bevel_w=0.008)
        pad.location = (bx, by, 0.0)
        pad.rotation_euler = (0.0, 0.0, math.radians(ang_deg + 90.0))
        spawn_instance(
            f"Rotonda_Banco_{idx}",
            tpl_bench,
            col,
            pos=(bx, by, 0.04),
            rot_deg=(0.0, 0.0, ang_deg + 90.0),
            scale=1.0,
        )


# ==============================================================================
# 3. ZONA 1 — CANCHA FIBA, PORTERÍAS, TABLEROS, MALLA Y CUBIERTA HSS
# ==============================================================================

def build_futsal_goal(
    name: str,
    x_line: float,
    x_back: float,
    yc: float,
    z_slab: float,
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> None:
    """Portería reglamentaria de Futsal: 3.00 m ancho x 2.00 m alto x 1.00 m fondo."""
    y0, y1 = yc - 1.50, yc + 1.50
    z_top = z_slab + 2.00
    post_w = 0.085

    # Franjas alternas rojo y blanco en postes y travesaño
    bm_red = bmesh.new()
    bm_wht = bmesh.new()
    step = 0.25
    # Postes verticales
    for py in (y0, y1):
        n_seg = int(round(2.00 / step))
        for k in range(n_seg):
            za = z_slab + k * step
            zb = min(z_top, za + step)
            target = bm_red if k % 2 == 0 else bm_wht
            create_beam_segment(target, Vector((x_line, py, za)), Vector((x_line, py, zb)), post_w, post_w)
    # Travesaño horizontal
    n_seg_h = int(round(3.00 / step))
    for k in range(n_seg_h):
        ya = y0 + k * step
        yb = min(y1, ya + step)
        target = bm_wht if k % 2 == 0 else bm_red
        create_beam_segment(target, Vector((x_line, ya, z_top)), Vector((x_line, yb, z_top)), post_w, post_w)

    finalize_mesh_obj(bm_red, f"{name}_Postes_Rojo", mats["iuac_red"], col, tile_size=0.5)
    finalize_mesh_obj(bm_wht, f"{name}_Postes_Blanco", mats["white_paint"], col, tile_size=0.5)

    # Bastidor trasero metálico (suelo + arquillos traseros)
    bm_frame = bmesh.new()
    x_top_back = x_line + 0.65 * (x_back - x_line)
    for py in (y0, y1):
        create_cyl_segment(bm_frame, Vector((x_line, py, z_slab + 0.03)), Vector((x_back, py, z_slab + 0.03)), 0.025, segs=8)
        create_cyl_segment(bm_frame, Vector((x_line, py, z_top)), Vector((x_top_back, py, z_top)), 0.025, segs=8)
        create_cyl_segment(bm_frame, Vector((x_top_back, py, z_top)), Vector((x_back, py, z_slab + 0.03)), 0.025, segs=8)
    create_cyl_segment(bm_frame, Vector((x_back, y0, z_slab + 0.03)), Vector((x_back, y1, z_slab + 0.03)), 0.025, segs=8)
    create_cyl_segment(bm_frame, Vector((x_top_back, y0, z_top)), Vector((x_top_back, y1, z_top)), 0.025, segs=8)
    finalize_mesh_obj(bm_frame, f"{name}_Bastidor", mats["white_paint"], col, smooth=True, tile_size=0.5)

    # Red de nylon 3D (cordones finos de 5 mm cada ~0.18 m)
    bm_net = bmesh.new()
    r_cord = 0.005
    # Techo de red
    for py in np.linspace(y0, y1, 16):
        create_cyl_segment(bm_net, Vector((x_line, float(py), z_top)), Vector((x_top_back, float(py), z_top)), r_cord, segs=4)
    for frac in np.linspace(0.15, 0.95, 5):
        xm = x_line + float(frac) * (x_top_back - x_line)
        create_cyl_segment(bm_net, Vector((xm, y0, z_top)), Vector((xm, y1, z_top)), r_cord, segs=4)
    # Respaldo inclinado de red
    for py in np.linspace(y0, y1, 16):
        create_cyl_segment(bm_net, Vector((x_top_back, float(py), z_top)), Vector((x_back, float(py), z_slab + 0.03)), r_cord, segs=4)
    for frac in np.linspace(0.08, 0.92, 11):
        xm = x_top_back + float(frac) * (x_back - x_top_back)
        zm = z_top + float(frac) * ((z_slab + 0.03) - z_top)
        create_cyl_segment(bm_net, Vector((xm, y0, zm)), Vector((xm, y1, zm)), r_cord, segs=4)
    # Laterales de red
    for py in (y0, y1):
        for frac in np.linspace(0.10, 0.90, 9):
            zm = z_slab + 0.03 + float(frac) * (z_top - (z_slab + 0.03))
            xb_z = x_back + float(frac) * (x_top_back - x_back)
            create_cyl_segment(bm_net, Vector((x_line, py, zm)), Vector((xb_z, py, zm)), r_cord, segs=4)
        for frac in np.linspace(0.18, 0.85, 4):
            xm_b = x_line + float(frac) * (x_back - x_line)
            xm_t = x_line + float(frac) * (x_top_back - x_line)
            create_cyl_segment(bm_net, Vector((xm_b, py, z_slab + 0.03)), Vector((xm_t, py, z_top)), r_cord, segs=4)
    finalize_mesh_obj(bm_net, f"{name}_Red", mats["net_white"], col, smooth=False, tile_size=0.5)


def build_fiba_basketball_unit(
    name: str,
    x_post: float,
    x_board: float,
    x_rim: float,
    yc: float,
    z_slab: float,
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> None:
    """
    Unidad reglamentaria FIBA (jirafa HSS detrás de la portería de Futsal, sin colisión):
    - Fuste vertical HSS 0.18x0.18m con acolchado protector azul marino hasta Z=2.15m
    - Brazo cuello de ganso sobre Z=2.30m hasta el tablero de vidrio templado 1.80x1.05m
    - Aro naranja reglamentario Ø0.45m a Z = z_slab + 3.05m = 3.15m + red trenzada 3D
    """
    dir_x = 1.0 if x_board > x_post else -1.0
    z_board_bot = z_slab + 2.90   # 3.00 m
    z_board_top = z_board_bot + 1.05  # 4.05 m
    z_board_mid = 0.5 * (z_board_bot + z_board_top)  # 3.525 m
    z_rim = z_slab + 3.05         # 3.15 m

    # 1. Estructura metálica HSS (fuste + brazo horizontal + tornapunta diagonal libre de portería)
    bm_hss = bmesh.new()
    # Placa base
    create_beam_segment(bm_hss, Vector((x_post, yc, z_slab)), Vector((x_post, yc, z_slab + 0.03)), 0.44, 0.44)
    # Fuste vertical hasta Z=3.55
    create_beam_segment(bm_hss, Vector((x_post, yc, z_slab + 0.03)), Vector((x_post, yc, z_board_mid + 0.05)), 0.18, 0.18)
    # Brazo horizontal en voladizo hasta el respaldo del tablero
    x_arm_end = x_board - dir_x * 0.06
    create_beam_segment(bm_hss, Vector((x_post, yc, z_board_mid)), Vector((x_arm_end, yc, z_board_mid)), 0.15, 0.15)
    # Tornapunta diagonal por encima de la portería (sale de Z=2.38 m > 2.10 m)
    x_brace_end = x_post + dir_x * (abs(x_arm_end - x_post) * 0.65)
    create_beam_segment(bm_hss, Vector((x_post, yc, z_slab + 2.32)), Vector((x_brace_end, yc, z_board_mid - 0.05)), 0.10, 0.10)
    # Bastidor trasero en H detrás del tablero
    for dy in (-0.52, 0.52):
        create_beam_segment(bm_hss, Vector((x_arm_end, yc + dy, z_board_bot + 0.15)), Vector((x_arm_end, yc + dy, z_board_top - 0.15)), 0.05, 0.05)
    create_beam_segment(bm_hss, Vector((x_arm_end, yc - 0.52, z_board_mid)), Vector((x_arm_end, yc + 0.52, z_board_mid)), 0.06, 0.06)
    finalize_mesh_obj(bm_hss, f"{name}_Estructura_HSS", mats["steel_hss"], col, tile_size=0.5)

    # Acolchado protector del poste (Z = 0.14..2.12 m)
    create_box(
        f"{name}_Acolchado_Poste",
        x_post - 0.13, x_post + 0.13, yc - 0.13, yc + 0.13, z_slab + 0.04, z_slab + 2.02,
        mats["pad_navy"], col, bevel_w=0.025,
    )

    # 2. Tablero FIBA de vidrio templado (1.80 m x 1.05 m) + marco de aluminio + líneas blancas
    board_t = 0.022
    create_box(
        f"{name}_Tablero_Vidrio",
        x_board - board_t * 0.5, x_board + board_t * 0.5,
        yc - 0.90, yc + 0.90, z_board_bot, z_board_top,
        mats["glass_board"], col,
    )

    # Marco metálico perimetral + líneas blancas FIBA en la cara frontal
    bm_fr = bmesh.new()
    frame_t = 0.036
    create_beam_segment(bm_fr, Vector((x_board, yc - 0.90, z_board_bot)), Vector((x_board, yc + 0.90, z_board_bot)), frame_t, 0.04)
    create_beam_segment(bm_fr, Vector((x_board, yc - 0.90, z_board_top)), Vector((x_board, yc + 0.90, z_board_top)), frame_t, 0.04)
    create_beam_segment(bm_fr, Vector((x_board, yc - 0.90, z_board_bot)), Vector((x_board, yc - 0.90, z_board_top)), frame_t, 0.04)
    create_beam_segment(bm_fr, Vector((x_board, yc + 0.90, z_board_bot)), Vector((x_board, yc + 0.90, z_board_top)), frame_t, 0.04)
    finalize_mesh_obj(bm_fr, f"{name}_Tablero_Marco", mats["stainless"], col, tile_size=0.5)

    # Acolchado inferior del tablero
    create_box(
        f"{name}_Tablero_PadInf",
        x_board - 0.032, x_board + 0.032, yc - 0.91, yc + 0.91, z_board_bot - 0.045, z_board_bot + 0.01,
        mats["pad_navy"], col, bevel_w=0.01,
    )

    # Demarcación blanca FIBA (borde exterior + recuadro de tiro 0.59m x 0.45m)
    xf = x_board + dir_x * (board_t * 0.5 + 0.003)
    bm_ln = bmesh.new()
    lt = 0.045
    # Borde perimetral
    create_beam_segment(bm_ln, Vector((xf, yc - 0.86, z_board_bot + 0.04)), Vector((xf, yc + 0.86, z_board_bot + 0.04)), 0.005, lt)
    create_beam_segment(bm_ln, Vector((xf, yc - 0.86, z_board_top - 0.04)), Vector((xf, yc + 0.86, z_board_top - 0.04)), 0.005, lt)
    create_beam_segment(bm_ln, Vector((xf, yc - 0.86, z_board_bot + 0.04)), Vector((xf, yc - 0.86, z_board_top - 0.04)), 0.005, lt)
    create_beam_segment(bm_ln, Vector((xf, yc + 0.86, z_board_bot + 0.04)), Vector((xf, yc + 0.86, z_board_top - 0.04)), 0.005, lt)
    # Recuadro de tiro 0.59m x 0.45m (borde inferior al nivel del aro Z = 3.15 m)
    sq_b, sq_t = z_rim - 0.02, z_rim + 0.43
    create_beam_segment(bm_ln, Vector((xf, yc - 0.295, sq_b)), Vector((xf, yc + 0.295, sq_b)), 0.005, lt)
    create_beam_segment(bm_ln, Vector((xf, yc - 0.295, sq_t)), Vector((xf, yc + 0.295, sq_t)), 0.005, lt)
    create_beam_segment(bm_ln, Vector((xf, yc - 0.295, sq_b)), Vector((xf, yc - 0.295, sq_t)), 0.005, lt)
    create_beam_segment(bm_ln, Vector((xf, yc + 0.295, sq_b)), Vector((xf, yc + 0.295, sq_t)), 0.005, lt)
    finalize_mesh_obj(bm_ln, f"{name}_Tablero_LineasFIBA", mats["white_paint"], col, tile_size=0.5)

    # 3. Aro reglamentario naranja Ø0.45 m + soporte + red trenzada 3D
    bm_rim = bmesh.new()
    r_rim = 0.225
    segs = 28
    for i in range(segs):
        a0 = 2.0 * math.pi * i / segs
        a1 = 2.0 * math.pi * (i + 1) / segs
        p0 = Vector((x_rim + r_rim * math.cos(a0), yc + r_rim * math.sin(a0), z_rim))
        p1 = Vector((x_rim + r_rim * math.cos(a1), yc + r_rim * math.sin(a1), z_rim))
        create_cyl_segment(bm_rim, p0, p1, 0.011, segs=8)
    # Placa y cuello de anclaje del aro
    create_beam_segment(
        bm_rim,
        Vector((x_board + dir_x * 0.015, yc, z_rim - 0.02)),
        Vector((x_rim - dir_x * r_rim, yc, z_rim)),
        0.13, 0.08,
    )
    finalize_mesh_obj(bm_rim, f"{name}_Aro", mats["orange_rim"], col, smooth=True, tile_size=0.2)

    # Red troncocónica trenzada blanca (12 bucles, 4 niveles de rombos)
    bm_net = bmesh.new()
    n_loops = 12
    levels = [
        (z_rim - 0.01, 0.215),
        (z_rim - 0.13, 0.185),
        (z_rim - 0.26, 0.155),
        (z_rim - 0.39, 0.140),
    ]
    for lv in range(len(levels) - 1):
        za, ra = levels[lv]
        zb, rb = levels[lv + 1]
        phase_a = (lv % 2) * (math.pi / n_loops)
        phase_b = ((lv + 1) % 2) * (math.pi / n_loops)
        for k in range(n_loops):
            ang_a = 2.0 * math.pi * k / n_loops + phase_a
            ang_b1 = 2.0 * math.pi * k / n_loops + phase_b
            ang_b2 = 2.0 * math.pi * ((k - 1 if lv % 2 == 0 else k + 1) % n_loops) / n_loops + phase_b
            pa = Vector((x_rim + ra * math.cos(ang_a), yc + ra * math.sin(ang_a), za))
            pb1 = Vector((x_rim + rb * math.cos(ang_b1), yc + rb * math.sin(ang_b1), zb))
            pb2 = Vector((x_rim + rb * math.cos(ang_b2), yc + rb * math.sin(ang_b2), zb))
            create_cyl_segment(bm_net, pa, pb1, 0.0045, segs=4)
            create_cyl_segment(bm_net, pa, pb2, 0.0045, segs=4)
    finalize_mesh_obj(bm_net, f"{name}_Red_Aro", mats["net_white"], col, smooth=False, tile_size=0.2)


def build_court_and_roof(
    mats: dict[str, bpy.types.Material],
    tpl_bball: tuple[bpy.types.Collection, Vector, Vector, Vector],
    tpl_sball: tuple[bpy.types.Collection, Vector, Vector, Vector],
) -> None:
    col = get_or_create_collection("04_Cancha_FIBA_y_Cubierta")

    slab_x1, slab_x2 = 23.10, 53.90   # 30.80 m
    slab_y1, slab_y2 = 6.10, 23.90    # 17.80 m
    court_yc = 15.00
    z_slab = 0.10

    # 1. Losa deportiva con cara superior mapeada 1:1 a la textura 4K FIBA
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = slab_x2 - slab_x1, slab_y2 - slab_y1, z_slab
    cx, cy, cz = 0.5 * (slab_x1 + slab_x2), 0.5 * (slab_y1 + slab_y2), z_slab * 0.5
    for v in bm.verts:
        v.co = Vector((cx + v.co.x * sx, cy + v.co.y * sy, cz + v.co.z * sz))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Cancha_Losa_FIBA")
    bm.to_mesh(mesh)
    bm.free()

    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        is_top = poly.normal.z > 0.5
        poly.material_index = 0 if is_top else 1
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            if is_top:
                u = (co.x - slab_x1) / (slab_x2 - slab_x1)
                v = (co.y - slab_y1) / (slab_y2 - slab_y1)
                uv_layer.data[li].uv = (u, v)
            else:
                uv_layer.data[li].uv = (co.x / 2.0, co.z / 2.0)
    mesh.update()
    slab_obj = bpy.data.objects.new("Cancha_Losa_FIBA", mesh)
    col.objects.link(slab_obj)
    slab_obj.data.materials.append(mats["cancha_fiba"])
    slab_obj.data.materials.append(mats["concrete"])

    # 2. Equipamiento deportivo Oeste y Este (Futsal + FIBA sin colisión)
    build_futsal_goal("Porteria_Futsal_Oeste", 24.50, 23.50, court_yc, z_slab, mats, col)
    build_futsal_goal("Porteria_Futsal_Este", 52.50, 53.50, court_yc, z_slab, mats, col)
    build_fiba_basketball_unit("Tablero_FIBA_Oeste", 23.35, 25.70, 26.075, court_yc, z_slab, mats, col)
    build_fiba_basketball_unit("Tablero_FIBA_Este", 53.65, 51.30, 50.925, court_yc, z_slab, mats, col)

    # Balones colocados naturalmente en la cancha
    spawn_instance("Balon_Basquet_01", tpl_bball, col, pos=(37.80, 14.70, z_slab), rot_deg=(0.0, 0.0, 25.0), scale=1.0)
    spawn_instance("Balon_Basquet_02", tpl_bball, col, pos=(29.40, 18.20, z_slab), rot_deg=(15.0, 0.0, 80.0), scale=1.0)
    spawn_instance("Balon_Futsal_01", tpl_sball, col, pos=(43.20, 12.80, z_slab), rot_deg=(0.0, 0.0, -40.0), scale=1.0)

    # 3. Malla Atrapabalones Perimetral (H = 4.00 m sobre losa -> Z = 0.10..4.10 m) + 3 Puertas
    z_f0, z_fmid, z_f1 = z_slab, z_slab + 2.10, z_slab + 4.00
    gw_y1, gw_y2 = 21.50, 23.50   # P-1 Oeste
    gn_x1, gn_x2 = 37.50, 39.50   # P-2 Norte
    ge_y1, ge_y2 = 8.20, 10.20    # P-3 Este

    col_c_xs = [float(x) for x in np.linspace(slab_x1, slab_x2, 6)]
    main_cols_xy = [(cx, slab_y1) for cx in col_c_xs] + [(cx, slab_y2) for cx in col_c_xs]

    def near_main_col(px: float, py: float) -> bool:
        return any(math.hypot(px - mx, py - my) < 0.35 for mx, my in main_cols_xy)

    full_segments = [
        ((slab_x1, slab_y1), (slab_x2, slab_y1)),
        ((slab_x2, slab_y1), (slab_x2, ge_y1)),
        ((slab_x2, ge_y2), (slab_x2, slab_y2)),
        ((slab_x1, slab_y2), (gn_x1, slab_y2)),
        ((gn_x2, slab_y2), (slab_x2, slab_y2)),
        ((slab_x1, slab_y1), (slab_x1, gw_y1)),
        ((slab_x1, gw_y2), (slab_x1, slab_y2)),
    ]
    gates = [
        ("P1_Oeste", (slab_x1, gw_y1), (slab_x1, gw_y2), (-1.0, 0.0), -32.0),
        ("P2_Norte", (gn_x1, slab_y2), (gn_x2, slab_y2), (0.0, 1.0), 32.0),
        ("P3_Este", (slab_x2, ge_y1), (slab_x2, ge_y2), (1.0, 0.0), 32.0),
    ]

    bm_fp = bmesh.new()
    bm_fm = bmesh.new()

    for (x0, y0), (x1, y1) in full_segments:
        # Travesaños horizontal inferior, medio y superior
        for rz in (z_f0 + 0.06, z_fmid, z_f1):
            create_cyl_segment(bm_fp, Vector((x0, y0, rz)), Vector((x1, y1, rz)), 0.028, segs=8)
        # Paño completo de malla ciclón
        va = bm_fm.verts.new((x0, y0, z_f0 + 0.06))
        vb = bm_fm.verts.new((x1, y1, z_f0 + 0.06))
        vc = bm_fm.verts.new((x1, y1, z_f1))
        vd = bm_fm.verts.new((x0, y0, z_f1))
        bm_fm.faces.new((va, vb, vc, vd))

    # Postes intermedios de malla (sin duplicar donde hay columna principal HSS)
    for px in np.linspace(slab_x1, slab_x2, 11)[1:-1]:
        pxf = float(px)
        if not near_main_col(pxf, slab_y1):
            create_cyl_segment(bm_fp, Vector((pxf, slab_y1, z_f0)), Vector((pxf, slab_y1, z_f1 + 0.04)), 0.045, segs=10)
        if not (gn_x1 - 0.15 < pxf < gn_x2 + 0.15) and not near_main_col(pxf, slab_y2):
            create_cyl_segment(bm_fp, Vector((pxf, slab_y2, z_f0)), Vector((pxf, slab_y2, z_f1 + 0.04)), 0.045, segs=10)
    for py in np.linspace(slab_y1, slab_y2, 7)[1:-1]:
        pyf = float(py)
        if not (ge_y1 - 0.15 < pyf < ge_y2 + 0.15) and not near_main_col(slab_x2, pyf):
            create_cyl_segment(bm_fp, Vector((slab_x2, pyf, z_f0)), Vector((slab_x2, pyf, z_f1 + 0.04)), 0.045, segs=10)
        if not (gw_y1 - 0.15 < pyf < gw_y2 + 0.15) and not near_main_col(slab_x1, pyf):
            create_cyl_segment(bm_fp, Vector((slab_x1, pyf, z_f0)), Vector((slab_x1, pyf, z_f1 + 0.04)), 0.045, segs=10)

    # Puertas P-1, P-2 y P-3 (dintel + montante superior Z=2.10..4.10 + hoja batiente semiabierta)
    for gname, (gx0, gy0), (gx1, gy1), _, swing_deg in gates:
        # Postes de jamba de puerta + dintel + barra superior
        create_cyl_segment(bm_fp, Vector((gx0, gy0, z_f0)), Vector((gx0, gy0, z_f1 + 0.04)), 0.05, segs=10)
        create_cyl_segment(bm_fp, Vector((gx1, gy1, z_f0)), Vector((gx1, gy1, z_f1 + 0.04)), 0.05, segs=10)
        create_cyl_segment(bm_fp, Vector((gx0, gy0, z_fmid)), Vector((gx1, gy1, z_fmid)), 0.032, segs=8)
        create_cyl_segment(bm_fp, Vector((gx0, gy0, z_f1)), Vector((gx1, gy1, z_f1)), 0.032, segs=8)
        # Malla superior sobre la puerta (transom)
        va = bm_fm.verts.new((gx0, gy0, z_fmid))
        vb = bm_fm.verts.new((gx1, gy1, z_fmid))
        vc = bm_fm.verts.new((gx1, gy1, z_f1))
        vd = bm_fm.verts.new((gx0, gy0, z_f1))
        bm_fm.faces.new((va, vb, vc, vd))

        # Hoja batiente de puerta (pivot en (gx0, gy0), abierta swing_deg)
        gw = math.hypot(gx1 - gx0, gy1 - gy0) - 0.08
        base_ang = math.atan2(gy1 - gy0, gx1 - gx0)
        bm_leaf_f = bmesh.new()
        bm_leaf_m = bmesh.new()
        gh = 2.02
        create_beam_segment(bm_leaf_f, Vector((0, 0, 0.05)), Vector((gw, 0, 0.05)), 0.04, 0.04)
        create_beam_segment(bm_leaf_f, Vector((0, 0, gh)), Vector((gw, 0, gh)), 0.04, 0.04)
        create_beam_segment(bm_leaf_f, Vector((0, 0, 1.02)), Vector((gw, 0, 1.02)), 0.03, 0.03)
        create_beam_segment(bm_leaf_f, Vector((0.02, 0, 0.05)), Vector((0.02, 0, gh)), 0.04, 0.04)
        create_beam_segment(bm_leaf_f, Vector((gw - 0.02, 0, 0.05)), Vector((gw - 0.02, 0, gh)), 0.04, 0.04)
        va = bm_leaf_m.verts.new((0.02, 0.0, 0.07))
        vb = bm_leaf_m.verts.new((gw - 0.02, 0.0, 0.07))
        vc = bm_leaf_m.verts.new((gw - 0.02, 0.0, gh - 0.02))
        vd = bm_leaf_m.verts.new((0.02, 0.0, gh - 0.02))
        bm_leaf_m.faces.new((va, vb, vc, vd))
        lf_obj = finalize_mesh_obj(bm_leaf_f, f"Cancha_Puerta_{gname}_Marco", mats["steel_hss"], col, tile_size=0.5)
        lm_obj = finalize_mesh_obj(bm_leaf_m, f"Cancha_Puerta_{gname}_Malla", mats["chainlink"], col, tile_size=0.50)
        for o in (lf_obj, lm_obj):
            o.location = (gx0, gy0, z_f0)
            o.rotation_euler = (0.0, 0.0, base_ang + math.radians(swing_deg))

    finalize_mesh_obj(bm_fp, "Cancha_Malla_Postes", mats["steel_hss"], col, smooth=True, tile_size=0.5)
    finalize_mesh_obj(bm_fm, "Cancha_Malla_Atrapabalones", mats["chainlink"], col, smooth=False, tile_size=0.50)

    # Placa Zona 1 junto a Puerta P-1 en columna estructural Oeste-Norte (23.10, 23.90)
    create_plaque("Placa_Zona1_Cancha", (22.93, 23.90, 1.72), 0.44, 0.13, "-X", mats["plaque_zona_1_cancha"], mats["stainless"], col)

    # 4. Cubierta Principal Metálica HSS a Dos Aguas (Cumbrera Y=15.00, Z=7.50m, Pendiente 15%)
    roof_x1, roof_x2 = slab_x1 - 0.80, slab_x2 + 0.80  # 22.30..54.70 (32.40 m)
    roof_y1, roof_y2 = slab_y1 - 0.80, slab_y2 + 0.80  # 5.30..24.70  (19.40 m)
    slope = 0.15
    z_ridge = 7.50

    def roof_z(y: float) -> float:
        return z_ridge - slope * abs(y - court_yc)

    z_col_top = roof_z(slab_y1)   # 6.165 m
    z_eave = roof_z(roof_y1)      # 6.045 m
    truss_h = 0.58

    bm_struct = bmesh.new()
    bm_ped = bmesh.new()

    # 12 Columnas HSS + Pedestales de concreto
    for cx in col_c_xs:
        for cy in (slab_y1, slab_y2):
            create_beam_segment(bm_ped, Vector((cx, cy, 0.0)), Vector((cx, cy, 0.28)), 0.48, 0.48)
            create_beam_segment(bm_struct, Vector((cx, cy, 0.28)), Vector((cx, cy, z_col_top)), 0.32, 0.32)

    # 6 Cerchas metálicas trianguladas Pratt salvando 19.40 m (con aleros 0.80 m)
    for cx in col_c_xs:
        # Cordón superior (Sur -> Cumbrera -> Norte)
        create_beam_segment(bm_struct, Vector((cx, roof_y1, roof_z(roof_y1))), Vector((cx, court_yc, z_ridge)), 0.14, 0.16)
        create_beam_segment(bm_struct, Vector((cx, court_yc, z_ridge)), Vector((cx, roof_y2, roof_z(roof_y2))), 0.14, 0.16)
        # Cordón inferior entre columnas (y remate en aleros)
        create_beam_segment(bm_struct, Vector((cx, slab_y1, z_col_top - truss_h)), Vector((cx, court_yc, z_ridge - truss_h)), 0.12, 0.14)
        create_beam_segment(bm_struct, Vector((cx, court_yc, z_ridge - truss_h)), Vector((cx, slab_y2, z_col_top - truss_h)), 0.12, 0.14)
        create_beam_segment(bm_struct, Vector((cx, roof_y1, z_eave - 0.12)), Vector((cx, slab_y1, z_col_top - truss_h)), 0.10, 0.10)
        create_beam_segment(bm_struct, Vector((cx, roof_y2, z_eave - 0.12)), Vector((cx, slab_y2, z_col_top - truss_h)), 0.10, 0.10)

        # Montantes verticales y diagonales en ambos faldones (5 paneles por faldón)
        for ys_arr in (np.linspace(slab_y1, court_yc, 6), np.linspace(court_yc, slab_y2, 6)):
            ys_f = [float(y) for y in ys_arr]
            for i in range(len(ys_f)):
                yi = ys_f[i]
                create_beam_segment(bm_struct, Vector((cx, yi, roof_z(yi) - truss_h)), Vector((cx, yi, roof_z(yi))), 0.08, 0.08)
            for i in range(len(ys_f) - 1):
                ya, yb = ys_f[i], ys_f[i + 1]
                create_beam_segment(bm_struct, Vector((cx, ya, roof_z(ya) - truss_h)), Vector((cx, yb, roof_z(yb))), 0.07, 0.07)

    # Vigas longitudinales de amarre (aleros, columnas y cumbrera)
    for ly in (slab_y1, slab_y2):
        create_beam_segment(bm_struct, Vector((roof_x1, ly, z_col_top - truss_h)), Vector((roof_x2, ly, z_col_top - truss_h)), 0.14, 0.18)
    create_beam_segment(bm_struct, Vector((roof_x1, court_yc, z_ridge)), Vector((roof_x2, court_yc, z_ridge)), 0.14, 0.18)
    create_beam_segment(bm_struct, Vector((roof_x1, court_yc, z_ridge - truss_h)), Vector((roof_x2, court_yc, z_ridge - truss_h)), 0.10, 0.12)

    # Correas longitudinales (7 por faldón)
    for py in list(np.linspace(roof_y1 + 0.15, court_yc - 0.35, 7)) + list(np.linspace(court_yc + 0.35, roof_y2 - 0.15, 7)):
        pyf = float(py)
        pz = roof_z(pyf) + 0.09
        create_beam_segment(bm_struct, Vector((roof_x1, pyf, pz)), Vector((roof_x2, pyf, pz)), 0.06, 0.10)

    # Contraventeo en X en vanos extremos (entre pórticos 0-1 y 4-5)
    for xa, xb in ((col_c_xs[0], col_c_xs[1]), (col_c_xs[4], col_c_xs[5])):
        for ya, yb in ((slab_y1 + 1.5, court_yc - 1.0), (court_yc + 1.0, slab_y2 - 1.5)):
            create_cyl_segment(bm_struct, Vector((xa, ya, roof_z(ya) - 0.05)), Vector((xb, yb, roof_z(yb) - 0.05)), 0.018, segs=6)
            create_cyl_segment(bm_struct, Vector((xb, ya, roof_z(ya) - 0.05)), Vector((xa, yb, roof_z(yb) - 0.05)), 0.018, segs=6)

    # Canales pluviales Norte y Sur + 4 bajantes en esquinas
    bm_gut = bmesh.new()
    for gy in (roof_y1 - 0.06, roof_y2 + 0.06):
        create_beam_segment(bm_gut, Vector((roof_x1, gy, z_eave - 0.02)), Vector((roof_x2, gy, z_eave - 0.02)), 0.16, 0.14)
    for bx in (slab_x1 + 0.20, slab_x2 - 0.20):
        for by_g, by_c in ((roof_y1 - 0.06, slab_y1 - 0.20), (roof_y2 + 0.06, slab_y2 + 0.20)):
            create_cyl_segment(bm_gut, Vector((bx, by_g, z_eave - 0.04)), Vector((bx, by_c, z_eave - 0.35)), 0.055, segs=10)
            create_cyl_segment(bm_gut, Vector((bx, by_c, z_eave - 0.35)), Vector((bx, by_c, 0.05)), 0.055, segs=10)

    finalize_mesh_obj(bm_ped, "Cancha_Columnas_Pedestales", mats["concrete"], col, tile_size=1.0)
    finalize_mesh_obj(bm_struct, "Cancha_Estructura_HSS_Cerchas", mats["steel_hss"], col, tile_size=1.0)
    finalize_mesh_obj(bm_gut, "Cancha_Canales_Bajantes", mats["roof_under"], col, smooth=True, tile_size=1.0)

    # Láminas termoacústicas de cubierta (2 faldones con cara superior azul marino y cara inferior clara)
    bm_roof = bmesh.new()
    thick_r = 0.06
    z_off = 0.14
    for y_start, y_end in ((roof_y1, court_yc), (court_yc, roof_y2)):
        z_s = roof_z(y_start) + z_off
        z_e = roof_z(y_end) + z_off
        # 8 vértices del faldón
        v0 = bm_roof.verts.new((roof_x1, y_start, z_s))
        v1 = bm_roof.verts.new((roof_x2, y_start, z_s))
        v2 = bm_roof.verts.new((roof_x2, y_end, z_e))
        v3 = bm_roof.verts.new((roof_x1, y_end, z_e))
        u0 = bm_roof.verts.new((roof_x1, y_start, z_s + thick_r))
        u1 = bm_roof.verts.new((roof_x2, y_start, z_s + thick_r))
        u2 = bm_roof.verts.new((roof_x2, y_end, z_e + thick_r))
        u3 = bm_roof.verts.new((roof_x1, y_end, z_e + thick_r))
        f_top = bm_roof.faces.new((u0, u1, u2, u3))
        f_top.material_index = 0
        f_bot = bm_roof.faces.new((v3, v2, v1, v0))
        f_bot.material_index = 1
        for quad in ((v0, v1, u1, u0), (v1, v2, u2, u1), (v2, v3, u3, u2), (v3, v0, u0, u3)):
            fs = bm_roof.faces.new(quad)
            fs.material_index = 0

    # Caballete de cumbrera
    create_beam_segment(bm_roof, Vector((roof_x1 - 0.05, court_yc, z_ridge + z_off + thick_r + 0.04)),
                        Vector((roof_x2 + 0.05, court_yc, z_ridge + z_off + thick_r + 0.04)), 0.36, 0.08)
    finalize_mesh_obj(bm_roof, "Cancha_Cubierta_Termoacustica", [mats["roof_navy"], mats["roof_under"]], col, tile_size=1.8)

    # 10 Luminarias LED High-Bay suspendidas bajo cerchas (2 filas x 5 vanos)
    bm_fix = bmesh.new()
    bm_lens = bmesh.new()
    for i in range(5):
        lx = 0.5 * (col_c_xs[i] + col_c_xs[i + 1])
        for ly in (10.50, 19.50):
            z_tr = roof_z(ly) - truss_h
            z_lamp = z_tr - 0.25
            create_cyl_segment(bm_fix, Vector((lx, ly, z_tr)), Vector((lx, ly, z_lamp + 0.12)), 0.02, segs=8)
            create_cyl_segment(bm_fix, Vector((lx, ly, z_lamp + 0.04)), Vector((lx, ly, z_lamp + 0.14)), 0.26, segs=16)
            create_cyl_segment(bm_lens, Vector((lx, ly, z_lamp)), Vector((lx, ly, z_lamp + 0.04)), 0.23, segs=16)
    finalize_mesh_obj(bm_fix, "Cancha_Luminarias_Carcasa", mats["steel_hss"], col, smooth=True, tile_size=0.5)
    finalize_mesh_obj(bm_lens, "Cancha_Luminarias_LED", mats["led_5000k"], col, smooth=True, tile_size=0.5)


# ==============================================================================
# 4. ZONAS 2, 3 Y 4 — GRADERÍAS TECHADAS DE 4 NIVELES
# ==============================================================================

def build_bleacher_concrete_block(
    name: str,
    x1: float,
    x2: float,
    y1: float,
    y2: float,
    facing: str,
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> None:
    """
    Construye un módulo de gradas de concreto armado (7.00 m de profundidad, 4 niveles):
      - Pasillo frontal: 1.20 m (Z = 0.00..0.12 m)
      - 4 gradas escalonadas: huella = 1.15 m, contrahuella = 0.40 m (Z = 0.52, 0.92, 1.32, 1.72 m)
      - Plataforma / cierre trasero: 1.20 m (Z = 1.72 m)
      - Barandales metálicos de seguridad (H = 1.05 m) en respaldo posterior y costados.
    facing == '-Y': Gradas Norte (frente bajo en y1, respaldo alto en y2)
    facing == '+X': Gradas Oeste (frente bajo en x2, respaldo alto en x1)
    """
    z_base = 0.12
    tread = 1.15
    riser = 0.40
    front_apron = 1.20

    bm_c = bmesh.new()
    bm_rail = bmesh.new()
    bm_nose = bmesh.new()

    if facing == "-Y":
        # Losa base frontal + 4 escalones + plataforma trasera
        create_box(f"{name}_Base", x1, x2, y1, y2, 0.0, z_base, mats["concrete"], col, bevel_w=0.008, tile_size=2.0)
        for i in range(4):
            ya = y1 + front_apron + i * tread
            yb = y2
            za = z_base + i * riser
            zb = za + riser
            create_box(f"{name}_Nivel_{i+1}", x1, x2, ya, yb, za, zb, mats["concrete"], col, bevel_w=0.012, tile_size=2.0)
            # Franja antideslizante sutil en borde de cada grada
            create_beam_segment(bm_nose, Vector((x1 + 0.25, ya + 0.04, zb + 0.004)), Vector((x2 - 0.25, ya + 0.04, zb + 0.004)), 0.06, 0.008)

        # Escalera central de acceso (1.20 m ancho con peldaños intermedios de 0.20 m)
        xm = 0.5 * (x1 + x2)
        for i in range(4):
            ya = y1 + front_apron + i * tread
            z_lo = z_base + i * riser
            create_box(f"{name}_Escalon_A_{i+1}", xm - 0.60, xm + 0.60, ya - 0.35, ya, z_lo, z_lo + riser * 0.5, mats["curb"], col, bevel_w=0.006)

        # Barandal posterior en y = y2 - 0.15 (Z = 1.72..2.77)
        z_top_t = z_base + 4 * riser
        yr = y2 - 0.14
        for rz in (z_top_t + 0.35, z_top_t + 0.70, z_top_t + 1.05):
            create_cyl_segment(bm_rail, Vector((x1 + 0.14, yr, rz)), Vector((x2 - 0.14, yr, rz)), 0.022, segs=8)
        n_rp = max(3, int(round((x2 - x1) / 1.7)))
        for px in np.linspace(x1 + 0.14, x2 - 0.14, n_rp):
            create_cyl_segment(bm_rail, Vector((float(px), yr, z_top_t)), Vector((float(px), yr, z_top_t + 1.05)), 0.025, segs=8)

        # Barandales laterales inclinados en x1 + 0.14 y x2 - 0.14
        for sx in (x1 + 0.14, x2 - 0.14):
            p_lo = Vector((sx, y1 + front_apron, z_base + 1.05))
            p_hi = Vector((sx, y1 + front_apron + 4 * tread, z_top_t + 1.05))
            p_bk = Vector((sx, yr, z_top_t + 1.05))
            for dz in (0.0, -0.35, -0.70):
                create_cyl_segment(bm_rail, p_lo + Vector((0, 0, dz)), p_hi + Vector((0, 0, dz)), 0.022, segs=8)
                create_cyl_segment(bm_rail, p_hi + Vector((0, 0, dz)), p_bk + Vector((0, 0, dz)), 0.022, segs=8)
            for i in range(5):
                py_p = y1 + front_apron + i * tread
                pz_p = z_base + i * riser
                create_cyl_segment(bm_rail, Vector((sx, py_p, pz_p)), Vector((sx, py_p, pz_p + 1.05)), 0.025, segs=8)

    elif facing == "+X":
        # Gradas Oeste: frente bajo en x2 (15.00), respaldo alto en x1 (8.00)
        create_box(f"{name}_Base", x1, x2, y1, y2, 0.0, z_base, mats["concrete"], col, bevel_w=0.008, tile_size=2.0)
        for i in range(4):
            xb = x2 - front_apron - i * tread
            xa = x1
            za = z_base + i * riser
            zb = za + riser
            create_box(f"{name}_Nivel_{i+1}", xa, xb, y1, y2, za, zb, mats["concrete"], col, bevel_w=0.012, tile_size=2.0)
            create_beam_segment(bm_nose, Vector((xb - 0.04, y1 + 0.25, zb + 0.004)), Vector((xb - 0.04, y2 - 0.25, zb + 0.004)), 0.06, 0.008)

        # Escalera central de acceso
        ym = 0.5 * (y1 + y2)
        for i in range(4):
            xb = x2 - front_apron - i * tread
            z_lo = z_base + i * riser
            create_box(f"{name}_Escalon_A_{i+1}", xb, xb + 0.35, ym - 0.60, ym + 0.60, z_lo, z_lo + riser * 0.5, mats["curb"], col, bevel_w=0.006)

        # Barandal posterior en x = x1 + 0.14
        z_top_t = z_base + 4 * riser
        xr = x1 + 0.14
        for rz in (z_top_t + 0.35, z_top_t + 0.70, z_top_t + 1.05):
            create_cyl_segment(bm_rail, Vector((xr, y1 + 0.14, rz)), Vector((xr, y2 - 0.14, rz)), 0.022, segs=8)
        n_rp = max(3, int(round((y2 - y1) / 1.7)))
        for py in np.linspace(y1 + 0.14, y2 - 0.14, n_rp):
            create_cyl_segment(bm_rail, Vector((xr, float(py), z_top_t)), Vector((xr, float(py), z_top_t + 1.05)), 0.025, segs=8)

        # Barandales laterales en y1 + 0.14 y y2 - 0.14
        for sy in (y1 + 0.14, y2 - 0.14):
            p_lo = Vector((x2 - front_apron, sy, z_base + 1.05))
            p_hi = Vector((x2 - front_apron - 4 * tread, sy, z_top_t + 1.05))
            p_bk = Vector((xr, sy, z_top_t + 1.05))
            for dz in (0.0, -0.35, -0.70):
                create_cyl_segment(bm_rail, p_lo + Vector((0, 0, dz)), p_hi + Vector((0, 0, dz)), 0.022, segs=8)
                create_cyl_segment(bm_rail, p_hi + Vector((0, 0, dz)), p_bk + Vector((0, 0, dz)), 0.022, segs=8)
            for i in range(5):
                px_p = x2 - front_apron - i * tread
                pz_p = z_base + i * riser
                create_cyl_segment(bm_rail, Vector((px_p, sy, pz_p)), Vector((px_p, sy, pz_p + 1.05)), 0.025, segs=8)

    bm_c.free()
    finalize_mesh_obj(bm_rail, f"{name}_Barandales", mats["steel_hss"], col, smooth=True, tile_size=0.5)
    finalize_mesh_obj(bm_nose, f"{name}_Bordes_Seguridad", mats["iuac_navy"], col, tile_size=0.5)


def build_bleacher_canopy(
    name: str,
    roof_x1: float,
    roof_x2: float,
    roof_y1: float,
    roof_y2: float,
    col_positions: Sequence[tuple[float, float]],
    facing: str,
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> None:
    """
    Construye marquesina metálica en voladizo (Cercha + Tornapunta + Cubierta 10% hacia canal posterior).
    Z_frente = 4.92 m -> Z_posterior = 4.10 m (10% sobre 8.20 m).
    """
    z_front = 4.92
    z_rear = 4.10
    bm_st = bmesh.new()
    bm_gut = bmesh.new()
    bm_rf = bmesh.new()
    thick_r = 0.055

    if facing == "-Y":
        # Frente = roof_y1 (25.90), Trasero = roof_y2 (34.10)
        span = roof_y2 - roof_y1
        def z_at_y(y: float) -> float:
            return z_front + (z_rear - z_front) * ((y - roof_y1) / span)

        for cx, cy in col_positions:
            # Columna trasera HSS (desde Z=0.0 hasta cubierta)
            create_beam_segment(bm_st, Vector((cx, cy, 0.0)), Vector((cx, cy, z_at_y(cy))), 0.30, 0.30)
            # Viga superior en voladizo + cordón inferior inclinado (cercha voladizo)
            create_beam_segment(bm_st, Vector((cx, roof_y2, z_rear)), Vector((cx, roof_y1, z_front)), 0.14, 0.22)
            # Tornapunta estructural diagonal
            create_beam_segment(bm_st, Vector((cx, cy, z_at_y(cy) - 1.35)), Vector((cx, cy - 3.60, z_at_y(cy - 3.60) - 0.10)), 0.12, 0.14)
            # Montante auxiliar en voladizo
            create_beam_segment(bm_st, Vector((cx, cy - 1.80, z_at_y(cy - 1.80) - 0.72)), Vector((cx, cy - 1.80, z_at_y(cy - 1.80) - 0.08)), 0.08, 0.08)

        # Correas longitudinales (6 líneas)
        for py in np.linspace(roof_y1 + 0.20, roof_y2 - 0.20, 6):
            pyf = float(py)
            pz = z_at_y(pyf) + 0.12
            create_beam_segment(bm_st, Vector((roof_x1, pyf, pz)), Vector((roof_x2, pyf, pz)), 0.06, 0.10)

        # Canal posterior Norte + bajantes
        create_beam_segment(bm_gut, Vector((roof_x1, roof_y2 + 0.06, z_rear + 0.06)), Vector((roof_x2, roof_y2 + 0.06, z_rear + 0.06)), 0.16, 0.14)
        for bx in (col_positions[0][0], col_positions[-1][0]):
            create_cyl_segment(bm_gut, Vector((bx, roof_y2 + 0.06, z_rear + 0.04)), Vector((bx, roof_y2 - 0.42, z_rear - 0.30)), 0.05, segs=10)
            create_cyl_segment(bm_gut, Vector((bx, roof_y2 - 0.42, z_rear - 0.30)), Vector((bx, roof_y2 - 0.42, 0.05)), 0.05, segs=10)

        # Lámina techo termoacústica
        z_off = 0.16
        v0 = bm_rf.verts.new((roof_x1, roof_y1, z_front + z_off))
        v1 = bm_rf.verts.new((roof_x2, roof_y1, z_front + z_off))
        v2 = bm_rf.verts.new((roof_x2, roof_y2, z_rear + z_off))
        v3 = bm_rf.verts.new((roof_x1, roof_y2, z_rear + z_off))
        u0 = bm_rf.verts.new((roof_x1, roof_y1, z_front + z_off + thick_r))
        u1 = bm_rf.verts.new((roof_x2, roof_y1, z_front + z_off + thick_r))
        u2 = bm_rf.verts.new((roof_x2, roof_y2, z_rear + z_off + thick_r))
        u3 = bm_rf.verts.new((roof_x1, roof_y2, z_rear + z_off + thick_r))

    else:
        # Gradas Oeste: Frente = roof_x2 (15.60), Trasero = roof_x1 (7.40)
        span = roof_x2 - roof_x1
        def z_at_x(x: float) -> float:
            return z_front + (z_rear - z_front) * ((roof_x2 - x) / span)

        for cx, cy in col_positions:
            create_beam_segment(bm_st, Vector((cx, cy, 0.0)), Vector((cx, cy, z_at_x(cx))), 0.30, 0.30)
            create_beam_segment(bm_st, Vector((roof_x1, cy, z_rear)), Vector((roof_x2, cy, z_front)), 0.14, 0.22)
            create_beam_segment(bm_st, Vector((cx, cy, z_at_x(cx) - 1.35)), Vector((cx + 3.60, cy, z_at_x(cx + 3.60) - 0.10)), 0.12, 0.14)
            create_beam_segment(bm_st, Vector((cx + 1.80, cy, z_at_x(cx + 1.80) - 0.72)), Vector((cx + 1.80, cy, z_at_x(cx + 1.80) - 0.08)), 0.08, 0.08)

        for px in np.linspace(roof_x1 + 0.20, roof_x2 - 0.20, 6):
            pxf = float(px)
            pz = z_at_x(pxf) + 0.12
            create_beam_segment(bm_st, Vector((pxf, roof_y1, pz)), Vector((pxf, roof_y2, pz)), 0.06, 0.10)

        create_beam_segment(bm_gut, Vector((roof_x1 - 0.06, roof_y1, z_rear + 0.06)), Vector((roof_x1 - 0.06, roof_y2, z_rear + 0.06)), 0.16, 0.14)
        for by in (col_positions[0][1], col_positions[-1][1]):
            create_cyl_segment(bm_gut, Vector((roof_x1 - 0.06, by, z_rear + 0.04)), Vector((roof_x1 + 0.42, by, z_rear - 0.30)), 0.05, segs=10)
            create_cyl_segment(bm_gut, Vector((roof_x1 + 0.42, by, z_rear - 0.30)), Vector((roof_x1 + 0.42, by, 0.05)), 0.05, segs=10)

        z_off = 0.16
        v0 = bm_rf.verts.new((roof_x1, roof_y1, z_rear + z_off))
        v1 = bm_rf.verts.new((roof_x2, roof_y1, z_front + z_off))
        v2 = bm_rf.verts.new((roof_x2, roof_y2, z_front + z_off))
        v3 = bm_rf.verts.new((roof_x1, roof_y2, z_rear + z_off))
        u0 = bm_rf.verts.new((roof_x1, roof_y1, z_rear + z_off + thick_r))
        u1 = bm_rf.verts.new((roof_x2, roof_y1, z_front + z_off + thick_r))
        u2 = bm_rf.verts.new((roof_x2, roof_y2, z_front + z_off + thick_r))
        u3 = bm_rf.verts.new((roof_x1, roof_y2, z_rear + z_off + thick_r))

    f_top = bm_rf.faces.new((u0, u1, u2, u3))
    f_top.material_index = 0
    f_bot = bm_rf.faces.new((v3, v2, v1, v0))
    f_bot.material_index = 1
    for quad in ((v0, v1, u1, u0), (v1, v2, u2, u1), (v2, v3, u3, u2), (v3, v0, u0, u3)):
        fs = bm_rf.faces.new(quad)
        fs.material_index = 0

    finalize_mesh_obj(bm_st, f"{name}_Estructura_HSS", mats["steel_hss"], col, tile_size=1.0)
    finalize_mesh_obj(bm_gut, f"{name}_Canal_Pluvial", mats["roof_under"], col, smooth=True, tile_size=1.0)
    finalize_mesh_obj(bm_rf, f"{name}_Cubierta", [mats["roof_navy"], mats["roof_under"]], col, tile_size=1.8)

    # Luminarias lineales LED 5000K bajo la marquesina de gradas
    bm_bl = bmesh.new()
    if facing == "-Y":
        ym_l = 0.5 * (roof_y1 + roof_y2)
        zm_l = 0.5 * (z_front + z_rear) - 0.05
        for lx in np.linspace(roof_x1 + 3.2, roof_x2 - 3.2, 5):
            create_beam_segment(bm_bl, Vector((float(lx) - 0.65, ym_l, zm_l)), Vector((float(lx) + 0.65, ym_l, zm_l)), 0.12, 0.05)
    else:
        xm_l = 0.5 * (roof_x1 + roof_x2)
        zm_l = 0.5 * (z_front + z_rear) - 0.05
        for ly in np.linspace(roof_y1 + 2.6, roof_y2 - 2.6, 4):
            create_beam_segment(bm_bl, Vector((xm_l, float(ly) - 0.65, zm_l)), Vector((xm_l, float(ly) + 0.65, zm_l)), 0.12, 0.05)
    finalize_mesh_obj(bm_bl, f"{name}_Luminarias_LED", mats["led_5000k"], col, tile_size=0.5)


def build_signpost_plaque(
    name: str,
    base_xy: tuple[float, float],
    z_floor: float,
    facing: str,
    mat_face: bpy.types.Material,
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
    pw: float = 0.36,
    ph: float = 0.11,
) -> None:
    """Crea un pedestal/tótem metálico HSS (Z = z_floor..1.32 m) con respaldo y placa institucional."""
    px, py = base_xy
    z_mid = 1.22
    # Poste vertical HSS 0.06x0.06 m
    create_box(f"{name}_Poste", px - 0.03, px + 0.03, py - 0.03, py + 0.03, z_floor, z_mid + ph * 0.5 + 0.04, mats["steel_hss"], col)
    # Placa respaldo metálica oscura detrás de la señalización
    bw, bh, bt = pw + 0.06, ph + 0.05, 0.025
    if facing in ("-Y", "+Y"):
        sgn = -1.0 if facing == "-Y" else 1.0
        y_face = py + sgn * (0.03 + bt)
        create_box(f"{name}_Respaldo", px - bw * 0.5, px + bw * 0.5, min(py + sgn * 0.03, y_face), max(py + sgn * 0.03, y_face), z_mid - bh * 0.5, z_mid + bh * 0.5, mats["steel_hss"], col, bevel_w=0.005)
        create_plaque(name, (px, y_face, z_mid), pw, ph, facing, mat_face, mats["stainless"], col)
    else:
        sgn = 1.0 if facing == "+X" else -1.0
        x_face = px + sgn * (0.03 + bt)
        create_box(f"{name}_Respaldo", min(px + sgn * 0.03, x_face), max(px + sgn * 0.03, x_face), py - bw * 0.5, py + bw * 0.5, z_mid - bh * 0.5, z_mid + bh * 0.5, mats["steel_hss"], col, bevel_w=0.005)
        create_plaque(name, (x_face, py, z_mid), pw, ph, facing, mat_face, mats["stainless"], col)


def build_all_bleachers(mats: dict[str, bpy.types.Material]) -> None:
    col = get_or_create_collection("05_Gradas_Techadas")

    # 2. Gradas Norte 1 y 3. Gradas Norte 2 (miran hacia Sur -Y)
    build_bleacher_concrete_block("Gradas_Norte_1", 24.50, 38.20, 26.50, 33.50, "-Y", mats, col)
    build_bleacher_concrete_block("Gradas_Norte_2", 38.80, 52.50, 26.50, 33.50, "-Y", mats, col)
    # Pasillo central entre Norte 1 y Norte 2
    create_box("Gradas_Norte_PasilloCentral", 38.20, 38.80, 26.50, 33.50, 0.0, 0.12, mats["plaza"], col, tile_size=1.5)
    # Cubierta continua Gradas Norte (5 columnas traseras en Y=33.50)
    cols_n = [(cx, 33.50) for cx in (24.50, 31.50, 38.50, 45.50, 52.50)]
    build_bleacher_canopy("Cubierta_Gradas_Norte", 23.90, 53.10, 25.90, 34.10, cols_n, "-Y", mats, col)

    # 4. Gradas Oeste (mira hacia Este +X)
    build_bleacher_concrete_block("Gradas_Oeste", 8.00, 15.00, 6.50, 21.50, "+X", mats, col)
    cols_w = [(8.00, cy) for cy in (6.50, 11.50, 16.50, 21.50)]
    build_bleacher_canopy("Cubierta_Gradas_Oeste", 7.40, 15.60, 5.90, 22.10, cols_w, "+X", mats, col)

    # Placas institucionales montadas sobre tótems/pedestales metálicos HSS a Z = 1.22 m
    build_signpost_plaque("Placa_Zona2_GradasN1", (24.82, 27.48), 0.12, "-Y", mats["plaque_zona_2_gradas_n1"], mats, col)
    build_signpost_plaque("Placa_Zona3_GradasN2", (39.12, 27.48), 0.12, "-Y", mats["plaque_zona_3_gradas_n2"], mats, col)
    build_signpost_plaque("Placa_Zona4_GradasO", (14.02, 21.15), 0.12, "+X", mats["plaque_zona_4_gradas_o"], mats, col)


# ==============================================================================
# 5. ZONA 5 — CANEY SOCIAL Y RECREATIVO (10.00 m x 8.00 m, TECHO A 4 AGUAS)
# ==============================================================================

def build_caney_social(
    mats: dict[str, bpy.types.Material],
    tpl_picnic: tuple[bpy.types.Collection, Vector, Vector, Vector],
    tpl_sink: tuple[bpy.types.Collection, Vector, Vector, Vector],
) -> None:
    col = get_or_create_collection("06_Caney_Social")

    x1, x2 = 6.50, 16.50
    y1, y2 = 26.00, 34.00
    xc, yc = 11.50, 30.00
    z_slab = 0.12
    z_pony = z_slab + 0.85  # 0.97 m
    z_eave = 3.05
    z_ridge = 3.97          # Pendiente 20% sobre 4.60 m = 0.92 m

    # 1. Losa pulida + borde perimetral
    create_box("Caney_Losa_Piso", x1, x2, y1, y2, 0.0, z_slab, mats["caney_floor"], col, bevel_w=0.01, tile_size=2.0)

    # 2. Muretes de antepecho (0.18 m espesor, h = 0.85 m) recortados limpiamente ENTRE columnas (sin z-fighting)
    wt = 0.18
    inset = 0.03
    wall_segs = [
        ("Oeste", x1 + inset, x1 + inset + wt, y1 + 0.285, y2 - 0.285),
        ("Norte_Oeste", x1 + 0.285, xc - 0.145, y2 - inset - wt, y2 - inset),
        ("Norte_Este", xc + 0.145, x2 - 0.285, y2 - inset - wt, y2 - inset),
        ("Este_Sur", x2 - inset - wt, x2 - inset, y1 + 0.285, 29.00),
        ("Este_Norte", x2 - inset - wt, x2 - inset, 31.00, y2 - 0.285),
        ("Sur_Oeste", x1 + 0.285, 9.955, y1 + inset, y1 + inset + wt),
        ("Sur_Este", 13.045, x2 - 0.285, y1 + inset, y1 + inset + wt),
    ]
    for tag, wx0, wx1, wy0, wy1 in wall_segs:
        create_box(f"Caney_Murete_{tag}", wx0, wx1, wy0, wy1, z_slab, z_pony, mats["wall_white"], col, bevel_w=0.008, tile_size=1.5)
        # Albardilla sobresaliendo únicamente en sentido transversal al murete para no invadir columnas
        if (wx1 - wx0) > (wy1 - wy0):
            create_box(f"Caney_Albardilla_{tag}", wx0 + 0.002, wx1 - 0.002, wy0 - 0.025, wy1 + 0.025, z_pony, z_pony + 0.04, mats["granite"], col, bevel_w=0.006, tile_size=1.0)
        else:
            create_box(f"Caney_Albardilla_{tag}", wx0 - 0.025, wx1 + 0.025, wy0 + 0.002, wy1 - 0.002, z_pony, z_pony + 0.04, mats["granite"], col, bevel_w=0.006, tile_size=1.0)

    # 3. 7 Columnas estructurales + viga corona perimetral
    caney_cols = [
        (x1 + 0.14, y1 + 0.14), (10.10, y1 + 0.14), (12.90, y1 + 0.14), (x2 - 0.14, y1 + 0.14),
        (x1 + 0.14, y2 - 0.14), (xc, y2 - 0.14), (x2 - 0.14, y2 - 0.14),
    ]
    for idx, (cx, cy) in enumerate(caney_cols, start=1):
        create_box(f"Caney_Columna_{idx}", cx - 0.14, cx + 0.14, cy - 0.14, cy + 0.14, z_slab, z_eave, mats["wall_white"], col, bevel_w=0.01, tile_size=1.2)
        create_box(f"Caney_Col_Zocalo_{idx}", cx - 0.16, cx + 0.16, cy - 0.16, cy + 0.16, z_slab, z_slab + 0.28, mats["iuac_navy"], col, bevel_w=0.008)

    # Placa Zona 5 anclada sobre el murete sólido blanco junto al acceso Sur del Caney (Z = 0.62 m)
    create_plaque("Placa_Zona5_Caney", (9.25, y1 + inset, 0.62), 0.44, 0.13, "-Y", mats["plaque_zona_5_caney"], mats["stainless"], col)

    # Viga corona perimetral (Z = 2.86..3.05 m)
    bm_beam = bmesh.new()
    create_beam_segment(bm_beam, Vector((x1 + 0.14, y1 + 0.14, z_eave - 0.10)), Vector((x2 - 0.14, y1 + 0.14, z_eave - 0.10)), 0.22, 0.20)
    create_beam_segment(bm_beam, Vector((x1 + 0.14, y2 - 0.14, z_eave - 0.10)), Vector((x2 - 0.14, y2 - 0.14, z_eave - 0.10)), 0.22, 0.20)
    create_beam_segment(bm_beam, Vector((x1 + 0.14, y1 + 0.14, z_eave - 0.10)), Vector((x1 + 0.14, y2 - 0.14, z_eave - 0.10)), 0.22, 0.20)
    create_beam_segment(bm_beam, Vector((x2 - 0.14, y1 + 0.14, z_eave - 0.10)), Vector((x2 - 0.14, y2 - 0.14, z_eave - 0.10)), 0.22, 0.20)
    finalize_mesh_obj(bm_beam, "Caney_Viga_Corona", mats["wood_oak"], col, tile_size=1.2)

    # 4. Barra de Servicio Oeste (X = 6.68..7.36, Y = 27.80..32.20, Z = 0.12..1.02 m) + Fregadero doble sin tapar pocetas
    bx0, bx1 = 6.68, 7.36
    by0, by1 = 27.80, 32.20
    z_bar = z_slab + 0.90  # 1.02 m
    # Cuerpo inferior de mampostería/gabinete con zócalo remetido (hueco bajo fregadero)
    create_box("Caney_Barra_Base_Sur", bx0, bx1 - 0.05, by0, 29.48, z_slab, z_bar - 0.04, mats["wall_white"], col, bevel_w=0.008)
    create_box("Caney_Barra_Base_Norte", bx0, bx1 - 0.05, 30.52, by1, z_slab, z_bar - 0.04, mats["wall_white"], col, bevel_w=0.008)
    create_box("Caney_Barra_Frente_Centro", bx1 - 0.10, bx1 - 0.05, 29.48, 30.52, z_slab, z_bar - 0.04, mats["wood_oak"], col, bevel_w=0.006)
    # Tope de granito recortado limpiamente alrededor de la bacha (Y = 29.49..30.51, X = 6.77..7.23)
    create_box("Caney_Tope_Sur", bx0, bx1 + 0.03, by0 - 0.02, 29.50, z_bar - 0.04, z_bar, mats["granite"], col, bevel_w=0.006, tile_size=1.2)
    create_box("Caney_Tope_Norte", bx0, bx1 + 0.03, 30.50, by1 + 0.02, z_bar - 0.04, z_bar, mats["granite"], col, bevel_w=0.006, tile_size=1.2)
    create_box("Caney_Tope_FajaTrasera", bx0, 6.78, 29.50, 30.50, z_bar - 0.04, z_bar, mats["granite"], col, bevel_w=0.004, tile_size=1.2)
    create_box("Caney_Tope_FajaFrontal", 7.22, bx1 + 0.03, 29.50, 30.50, z_bar - 0.04, z_bar, mats["granite"], col, bevel_w=0.004, tile_size=1.2)

    # Fregadero doble de acero inoxidable (kitchen_sink.blend sin Sink Boolean; rotado 90° en Z, rim en Z=1.02)
    spawn_instance(
        "Caney_Fregadero_Inox",
        tpl_sink,
        col,
        pos=(7.00, 30.00, z_bar + 0.004),
        rot_deg=(0.0, 0.0, 90.0),
        scale=0.96,
        z_ref_mode="zero",
    )

    # 5. 4 Conjuntos de Mesas Picnic con Bancos (centros exactos CAD)
    # picnic_table nativo: 2.241(X) x 3.022(Y) x 0.746(Z) -> rot_z=90°, scale=(0.58, 0.56, 1.0) => 1.69m(X) x 1.30m(Y) x 0.746m(Z)
    p_idx = 1
    for tx in (9.60, 13.80):
        for ty in (28.00, 32.00):
            spawn_instance(
                f"Caney_Mesa_Picnic_{p_idx}",
                tpl_picnic,
                col,
                pos=(tx, ty, z_slab),
                rot_deg=(0.0, 0.0, 90.0),
                scale=(0.58, 0.56, 1.0),
            )
            p_idx += 1

    # 6. Cubierta a 4 Aguas (alero 0.60 m -> X=5.90..17.10, Y=25.40..34.60; cumbrera X=10.50..12.50, Y=30.00, Z=3.97 m)
    rx1, rx2 = x1 - 0.60, x2 + 0.60
    ry1, ry2 = y1 - 0.60, y2 + 0.60
    cx1, cx2 = xc - 1.00, xc + 1.00
    t_roof = 0.08

    # Estructura vista de madera roble (limatesas + cumbrera + cabios)
    bm_wood = bmesh.new()
    p_c1 = Vector((cx1, yc, z_ridge - 0.06))
    p_c2 = Vector((cx2, yc, z_ridge - 0.06))
    create_beam_segment(bm_wood, p_c1, p_c2, 0.14, 0.18)
    for pc, corner in (
        (p_c1, Vector((rx1, ry1, z_eave - 0.04))),
        (p_c1, Vector((rx1, ry2, z_eave - 0.04))),
        (p_c2, Vector((rx2, ry1, z_eave - 0.04))),
        (p_c2, Vector((rx2, ry2, z_eave - 0.04))),
    ):
        create_beam_segment(bm_wood, pc, corner, 0.12, 0.16)
    # Cabios intermedios Norte y Sur
    for kx in (8.50, 10.50, 11.50, 12.50, 14.50):
        z_hi = z_ridge - 0.06 - 0.20 * max(0.0, cx1 - kx, kx - cx2)
        y_hi = yc + (0.0 if cx1 <= kx <= cx2 else 0.0)
        create_beam_segment(bm_wood, Vector((kx, y_hi, z_hi)), Vector((kx, ry1, z_eave - 0.04)), 0.08, 0.12)
        create_beam_segment(bm_wood, Vector((kx, y_hi, z_hi)), Vector((kx, ry2, z_eave - 0.04)), 0.08, 0.12)
    finalize_mesh_obj(bm_wood, "Caney_Estructura_Madera_Techo", mats["wood_oak"], col, tile_size=1.2)

    # Faldones de cubierta a 4 aguas (4 caras exteriores azul marino + 4 interiores madera roble)
    bm_hip = bmesh.new()
    b_sw = bm_hip.verts.new((rx1, ry1, z_eave))
    b_se = bm_hip.verts.new((rx2, ry1, z_eave))
    b_ne = bm_hip.verts.new((rx2, ry2, z_eave))
    b_nw = bm_hip.verts.new((rx1, ry2, z_eave))
    b_r1 = bm_hip.verts.new((cx1, yc, z_ridge))
    b_r2 = bm_hip.verts.new((cx2, yc, z_ridge))

    t_sw = bm_hip.verts.new((rx1, ry1, z_eave + t_roof))
    t_se = bm_hip.verts.new((rx2, ry1, z_eave + t_roof))
    t_ne = bm_hip.verts.new((rx2, ry2, z_eave + t_roof))
    t_nw = bm_hip.verts.new((rx1, ry2, z_eave + t_roof))
    t_r1 = bm_hip.verts.new((cx1, yc, z_ridge + t_roof))
    t_r2 = bm_hip.verts.new((cx2, yc, z_ridge + t_roof))

    # Caras superiores (mat 0: azul marino)
    for q in ((t_sw, t_se, t_r2, t_r1), (t_ne, t_nw, t_r1, t_r2), (t_nw, t_sw, t_r1), (t_se, t_ne, t_r2)):
        f = bm_hip.faces.new(q)
        f.material_index = 0
    # Caras inferiores interiores (mat 1: madera cálida vista)
    for q in ((b_r1, b_r2, b_se, b_sw), (b_r2, b_r1, b_nw, b_ne), (b_r1, b_sw, b_nw), (b_r2, b_ne, b_se)):
        f = bm_hip.faces.new(q)
        f.material_index = 1
    # Cenefas perimetrales de alero
    for q in ((b_sw, b_se, t_se, t_sw), (b_se, b_ne, t_ne, t_se), (b_ne, b_nw, t_nw, t_ne), (b_nw, b_sw, t_sw, t_nw)):
        f = bm_hip.faces.new(q)
        f.material_index = 0

    finalize_mesh_obj(bm_hip, "Caney_Cubierta_4Aguas", [mats["roof_navy"], mats["wood_oak"]], col, tile_size=1.4)

    # 4 Luminarias cálidas 3000K suspendidas bajo el techo del Caney
    bm_cf = bmesh.new()
    bm_cl = bmesh.new()
    for lx in (9.60, 13.80):
        for ly in (28.00, 32.00):
            create_cyl_segment(bm_cf, Vector((lx, ly, 3.35)), Vector((lx, ly, 2.75)), 0.012, segs=8)
            create_cyl_segment(bm_cf, Vector((lx, ly, 2.66)), Vector((lx, ly, 2.76)), 0.16, segs=16)
            create_cyl_segment(bm_cl, Vector((lx, ly, 2.62)), Vector((lx, ly, 2.66)), 0.13, segs=16)
    finalize_mesh_obj(bm_cf, "Caney_Lamparas_Carcasa", mats["steel_hss"], col, smooth=True, tile_size=0.3)
    finalize_mesh_obj(bm_cl, "Caney_Lamparas_LED", mats["led_3000k"], col, smooth=True, tile_size=0.3)


# ==============================================================================
# 6. ZONA 7 — PAISAJISMO (8 PALMERAS, 7 ÁRBOLES, ARBUSTOS Y BALIZAS LED)
# ==============================================================================

def build_landscaping_and_bollards(
    mats: dict[str, bpy.types.Material],
    tpl_palm_a: tuple[bpy.types.Collection, Vector, Vector, Vector],
    tpl_palm_b: tuple[bpy.types.Collection, Vector, Vector, Vector],
    tpl_tree_a: tuple[bpy.types.Collection, Vector, Vector, Vector],
    tpl_tree_b: tuple[bpy.types.Collection, Vector, Vector, Vector],
    tpl_shrub: tuple[bpy.types.Collection, Vector, Vector, Vector],
) -> None:
    col = get_or_create_collection("07_Paisajismo_y_Mobiliario")

    palm_a_h = float(tpl_palm_a[2].z - tpl_palm_a[1].z)  # ~13.395 m
    tree_a_h = float(tpl_tree_a[2].z - tpl_tree_a[1].z)  # ~6.034 m
    tree_b_h = float(tpl_tree_b[2].z - tpl_tree_b[1].z)  # ~7.333 m

    # 8 Palmeras exactas del plano CAD: (x, y, target_h, rot_deg, with_ring, ring_r)
    palms = [
        (68.0, 9.0, 8.6, 15.0, False, 0.0),    # 1. Palma monumental en rotonda Este
        (1.8, 29.5, 6.5, 48.0, False, 0.0),    # 2. Franja Oeste
        (1.8, 23.5, 6.1, 132.0, False, 0.0),   # 3. Franja Oeste
        (1.8, 17.5, 6.2, 225.0, False, 0.0),   # 4. Franja Oeste
        (2.2, 1.8, 5.6, 305.0, True, 1.15),    # 5. Esquina SO (con alcorque)
        (21.0, 38.6, 6.0, 82.0, True, 1.20),   # 6. Franja Norte (con alcorque)
        (58.5, 5.0, 7.2, 195.0, True, 1.45),   # 7. Parque Este Sur-Oeste (con alcorque)
        (76.0, 4.8, 7.3, 275.0, True, 1.45),   # 8. Parque Este Sur-Este (con alcorque)
    ]
    for idx, (px, py, th, rdeg, with_ring, ring_r) in enumerate(palms, start=1):
        z0 = 0.08 if idx == 1 else 0.0
        if with_ring:
            create_annulus(f"Alcorque_Palma_{idx}", px, py, ring_r - 0.22, ring_r, 0.0, 0.14, mats["curb"], col, segs=32, tile_size=0.8)
            bm_s = bmesh.new()
            bmesh.ops.create_cone(bm_s, cap_ends=True, cap_tris=False, segments=28, radius1=ring_r - 0.22, radius2=ring_r - 0.22, depth=0.08)
            for v in bm_s.verts:
                v.co += Vector((px, py, 0.04))
            finalize_mesh_obj(bm_s, f"Alcorque_Tierra_{idx}", mats["soil"], col, tile_size=1.0)
            z0 = 0.07
        sc = th / max(0.5, palm_a_h)
        spawn_instance(f"Palma_Real_{idx:02d}", tpl_palm_a, col, pos=(px, py, z0), rot_deg=(0.0, 0.0, rdeg), scale=sc)

    # (Sin palmeras ornamentales extra: solo las 8 palmeras frondosas exactas del plano CAD)

    # 7 Árboles frondosos fotorrealistas (shade_tree_a con alturas y rotaciones variadas; cero polígonos facetados)
    trees = [
        (1.8, 38.0, 5.1, False, 20.0),
        (1.8, 8.5, 5.6, False, 95.0),
        (11.5, 38.8, 4.5, False, 165.0),
        (20.0, 32.8, 4.2, False, 240.0),
        (18.5, 1.8, 4.8, False, 310.0),
        (62.5, 13.5, 7.2, False, 45.0),
        (73.5, 13.5, 6.8, False, 140.0),
    ]
    for idx, (tx, ty, th, use_b, rdeg) in enumerate(trees, start=1):
        tpl = tpl_tree_b if use_b else tpl_tree_a
        base_h = tree_b_h if use_b else tree_a_h
        sc = th / max(0.5, base_h)
        spawn_instance(f"Arbol_Frondoso_{idx:02d}", tpl, col, pos=(tx, ty, 0.0), rot_deg=(0.0, 0.0, rdeg), scale=sc)

    # Arbustos ornamentales (shrub_bush) distribuidos en bordes de jardines sin obstruir senderos
    shrubs = [
        (3.5, 10.8, 0.85, 10.0), (5.5, 10.8, 0.78, 70.0), (3.6, 26.8, 0.82, 135.0),
        (17.8, 25.5, 0.75, 45.0), (21.6, 35.6, 0.85, 200.0), (56.2, 12.2, 0.90, 90.0),
        (60.5, 2.2, 0.95, 15.0), (72.0, 2.4, 0.90, 120.0), (77.2, 12.0, 0.85, 250.0),
        (10.5, 2.2, 0.85, 310.0), (35.0, 2.2, 0.85, 60.0), (48.0, 2.2, 0.85, 175.0),
    ]
    for idx, (sx, sy, sc, rdeg) in enumerate(shrubs, start=1):
        spawn_instance(f"Arbusto_Ornamental_{idx:02d}", tpl_shrub, col, pos=(sx, sy, 0.0), rot_deg=(0.0, 0.0, rdeg), scale=sc)

    # Balizas LED peatonales (H = 0.85 m) bordeando senderos y Plaza Central
    bollard_pts = [
        (2.4, 13.0), (5.2, 16.5), (7.9, 20.5), (10.0, 24.8),
        (18.2, 28.4), (21.2, 26.3),
        (15.6, 9.5), (15.6, 15.0), (15.6, 20.5), (22.3, 10.0), (22.3, 18.0),
        (56.8, 11.0), (61.2, 11.4), (63.6, 8.2), (72.5, 11.0),
    ]
    bm_bp = bmesh.new()
    bm_bl = bmesh.new()
    for bx, by in bollard_pts:
        create_cyl_segment(bm_bp, Vector((bx, by, 0.0)), Vector((bx, by, 0.68)), 0.065, segs=12)
        create_cyl_segment(bm_bl, Vector((bx, by, 0.68)), Vector((bx, by, 0.79)), 0.060, segs=12)
        create_cyl_segment(bm_bp, Vector((bx, by, 0.79)), Vector((bx, by, 0.85)), 0.068, segs=12)
    finalize_mesh_obj(bm_bp, "Balizas_Peatonales_Cuerpo", mats["steel_hss"], col, smooth=True, tile_size=0.5)
    finalize_mesh_obj(bm_bl, "Balizas_Peatonales_LED", mats["led_3000k"], col, smooth=True, tile_size=0.5)


# ==============================================================================
# 7. ILUMINACIÓN EXTERIOR, CYCLES Y 9 CÁMARAS QA
# ==============================================================================

def add_camera(
    name: str,
    loc: tuple[float, float, float],
    target: tuple[float, float, float],
    lens: float,
    col: bpy.types.Collection,
    ortho_scale: float | None = None,
) -> bpy.types.Object:
    cd = bpy.data.cameras.new(name)
    cd.clip_start = 0.05
    cd.clip_end = 400.0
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
        # Cenital puro (norte +Y arriba en la imagen)
        co.rotation_euler = (0.0, 0.0, 0.0)
    else:
        co.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(co)
    return co


def setup_world_lighting_and_cameras() -> None:
    col = get_or_create_collection("08_Iluminacion_y_Camaras")
    scene = bpy.context.scene

    # World con HDRI soleado 2K (.exr)
    world = bpy.data.worlds.new("World_Area_Deportiva")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.05

    hdri_files = sorted(HDRI_DEP_DIR.glob("sunny_sky_2k.*"))
    if hdri_files:
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(str(hdri_files[0].resolve()), check_existing=True)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(35.0))
        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    else:
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky.sky_type = "NISHITA"
        sky.sun_elevation = math.radians(42.0)
        sky.sun_rotation = math.radians(-35.0)
        nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    # Sol direccional cálido de tarde/mañana (elevación ~42°) para sombras arquitectónicas definidas
    sun_d = bpy.data.lights.new("Sun_Exterior_Key", type="SUN")
    sun_d.energy = 2.8
    sun_d.angle = math.radians(1.2)
    sun_d.color = (1.0, 0.96, 0.89)
    sun_o = bpy.data.objects.new("Sun_Exterior_Key", sun_d)
    sun_o.rotation_euler = (math.radians(48.0), math.radians(12.0), math.radians(-38.0))
    col.objects.link(sun_o)

    # Luz de relleno suave bajo cubierta de la cancha y del Caney para equilibrar el contraste exterior
    for lname, lx, ly, lz, energy, sx, sy, col_rgb in (
        ("Fill_Cancha_W", 32.0, 15.0, 5.4, 420.0, 8.0, 6.0, (0.95, 0.97, 1.0)),
        ("Fill_Cancha_E", 45.0, 15.0, 5.4, 420.0, 8.0, 6.0, (0.95, 0.97, 1.0)),
        ("Fill_Caney", 11.5, 30.0, 2.85, 190.0, 4.5, 3.5, (1.0, 0.93, 0.82)),
        ("Fill_Gradas_N1", 31.3, 29.8, 3.85, 220.0, 8.0, 3.5, (0.96, 0.98, 1.0)),
        ("Fill_Gradas_N2", 45.6, 29.8, 3.85, 220.0, 8.0, 3.5, (0.96, 0.98, 1.0)),
        ("Fill_Gradas_O", 11.8, 14.0, 3.85, 220.0, 3.5, 9.0, (0.96, 0.98, 1.0)),
    ):
        ld = bpy.data.lights.new(lname, type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        ld.energy = energy
        ld.color = col_rgb
        lo = bpy.data.objects.new(lname, ld)
        lo.location = (lx, ly, lz)
        col.objects.link(lo)

    # 9 Cámaras QA y Presentación
    cam_defs = [
        ("Cam_01_Aerea_SO", (-16.0, -22.0, 27.0), (40.0, 19.0, 1.5), 28.0, None),
        ("Cam_02_Aerea_NE", (94.0, 56.0, 25.0), (38.0, 18.0, 1.5), 28.0, None),
        ("Cam_03_Acceso_Principal", (-7.8, 11.2, 1.70), (11.5, 19.8, 1.75), 22.0, None),
        ("Cam_04_Plaza_GradasOeste", (20.5, 7.2, 1.65), (13.5, 22.5, 2.3), 22.0, None),
        ("Cam_05_Interior_Cancha", (25.2, 9.8, 1.70), (48.5, 16.2, 2.6), 21.0, None),
        ("Cam_06_Gradas_Norte", (22.5, 25.2, 1.75), (45.0, 29.8, 2.3), 22.0, None),
        ("Cam_07_Interior_Caney", (11.5, 24.0, 1.65), (10.5, 30.5, 1.35), 20.0, None),
        ("Cam_08_Parque_Rotonda", (56.8, 7.5, 1.65), (68.0, 9.0, 2.3), 24.0, None),
        ("Cam_09_Cenital_Ortho", (40.0, 20.0, 65.0), (40.0, 20.0, 0.0), 35.0, 86.0),
    ]
    cams = [add_camera(n, loc, tgt, lens, col, ortho) for n, loc, tgt, lens, ortho in cam_defs]
    scene.camera = cams[0]

    # Configuración Cycles + Gestión de Color Filmic + Rebotes transparentes = 24
    scene.render.engine = "CYCLES"
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 24
    scene.render.use_persistent_data = True

    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = -0.15


# ==============================================================================
# MAIN
# ==============================================================================

def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    models_meta = manifest["models"]

    print("[1/7] Construyendo materiales PBR...")
    mats = build_materials()

    print("[2/7] Cargando plantillas 3D de BlenderKit y Logo 3D IUAC...")
    def _load(key: str, base_band: float | None = None):
        meta = models_meta[key]
        bp = meta.get("blend_path")
        gp = meta.get("glb_path")
        if bp and Path(bp).exists():
            return load_template(key, Path(bp), "blend", base_center_z_band=base_band)
        assert gp and Path(gp).exists(), f"Sin archivo válido para {key}"
        return load_template(key, Path(gp), "glb", base_center_z_band=base_band)

    tpl_palm_a = _load("palm_tree_a", base_band=0.60)
    tpl_palm_b = _load("palm_tree_b", base_band=0.25)
    tpl_tree_a = _load("shade_tree_a", base_band=0.50)
    tpl_tree_b = _load("shade_tree_b", base_band=0.50)
    tpl_shrub = _load("shrub_bush")
    tpl_bench = _load("park_bench")
    tpl_picnic = _load("picnic_table")
    tpl_bball = _load("basketball")
    tpl_sball = _load("soccer_ball")
    tpl_sink = _load("kitchen_sink")
    tpl_logo = load_template("logo_iuac_3d", LOGO_3D_PATH, "blend") if LOGO_3D_PATH.exists() else None

    print("[3/7] Terreno, vialidad, valla perimetral y portal institucional...")
    build_terrain_and_perimeter(mats, tpl_logo)

    print("[4/7] Plazas, 3 caminos en espiga y rotonda Este...")
    build_plazas_paths_rotonda(mats, tpl_bench)

    print("[5/7] Cancha FIBA techada, porterías, tableros y malla atrapabalones...")
    build_court_and_roof(mats, tpl_bball, tpl_sball)

    print("[6/7] Graderías de 4 niveles techadas y Caney Social...")
    build_all_bleachers(mats)
    build_caney_social(mats, tpl_picnic, tpl_sink)

    print("[7/7] Paisajismo (8 palmeras, 7 árboles, arbustos, balizas), iluminación y 9 cámaras...")
    build_landscaping_and_bollards(mats, tpl_palm_a, tpl_palm_b, tpl_tree_a, tpl_tree_b, tpl_shrub)
    setup_world_lighting_and_cameras()

    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND.resolve()), compress=True)
    print(f"\n[OK] Escena maestra guardada exitosamente en: {OUT_BLEND}")
    print(f"     Objetos totales: {len(bpy.data.objects)} | Materiales: {len(bpy.data.materials)} | Imágenes: {len(bpy.data.images)}")


if __name__ == "__main__":
    main()
