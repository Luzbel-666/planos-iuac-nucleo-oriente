"""
scripts/generar_planta_alta_3d.py

Genera la escena 3D fotorrealista completa de la Planta Alta Recuperada
(Áreas Recuperadas y Ocupadas — 14 zonas, 284.74 m²) en:
    escenas/planta_alta_colab.blend

Reutiliza en modo solo lectura los materiales PBR verificados y colecciones de
mobiliario/puertas/señalización de `escenas/escena_ala_este_planta_baja.blend` (Ala Este — Planta Baja) y BlenderKit,
aplicando el mismo estándar institucional IUAC de Planta Baja.

Uso:
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" --factory-startup -b --python-exit-code 1 --python "scripts/generar_planta_alta_3d.py"
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import planta_alta_3d_spec as pa_spec  # noqa: E402

ESCENA_BASE = PROJECT_ROOT / "escenas" / "escena_ala_este_planta_baja.blend"
ESCENA_COMEDOR = PROJECT_ROOT / "escenas" / "escena_comedor.blend"
OUTPUT_BLEND = PROJECT_ROOT / "escenas" / "planta_alta_colab.blend"
FLAT_DOOR_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "puertas" / "bk_flat_door_wood_2k.blend"
BK_BATH_SIGN_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "senalizacion" / "metal_3d_bathroom_signage.blend"
TEX_SENAL_PA = PROJECT_ROOT / "escenas" / "assets" / "textures" / "senalizacion_pa"
TEX_SENAL_BASE = PROJECT_ROOT / "escenas" / "assets" / "textures" / "senalizacion"
TEX_GRAFICA_PA = PROJECT_ROOT / "escenas" / "assets" / "textures" / "grafica_pa"
MAPA_AERO_PNG = PROJECT_ROOT / "escenas" / "assets" / "models" / "direccion_academica" / "mapa_aeronautico_venezuela_2k.png"
PA_MAT_DIR = PROJECT_ROOT / "escenas" / "assets" / "materials" / "planta_alta"
CONCRETE_EXT_BLEND = PROJECT_ROOT / "escenas" / "assets" / "materials" / "cafeteria" / "polished_concrete_bk.blend"
LOGO_IUAC_PNG = PROJECT_ROOT / "01_Entregables y Finales" / "Vista_3D_RAO" / "assets" / "logo_iuac.png"
WC_TOILET_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "comedor" / "wc_toilet_v36.blend"
URINAL_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "bano_hombre" / "mojave_urinal_bk.blend"
OVAL_SINK_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "bano_hombre" / "oval_washbasin_bk.blend"
WOODEN_BROOM_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "cuarto_servicio" / "wooden_broom_v36.blend"
BASKETBALL_GLB = PROJECT_ROOT / "escenas" / "assets" / "models" / "area_deportiva" / "basketball_png.glb"
PLANT_POT_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "cafeteria" / "plant_bar_1.blend"
USED_BUCKET_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "cuarto_servicio" / "used_bucket_v36.blend"
PA_MODELS_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "planta_alta"
MODELS_ROOT = PROJECT_ROOT / "escenas" / "assets" / "models"

TILE_GRANITE = 1.05
TILE_WALL = 1.00
TILE_BATH = 0.78

REQUIRED_MATERIALS = [
    "Bano_Piso_Granito_Gris",
    "Pared_Pintura_Blanca_Cepillada",
    "Pared_Pintura_Azul_Cepillada",
    "Bano_Pared_Mosaico_Crema",
    "Bano_Pared_Azulejo_Franjas",
    "RecP_Techo_Blanco_Mate",
    "RecP_LED_Calido_3000K",
    "RecP_Metal_Negro_Mate",
    "RecP_Concreto_Panel",
    "RecP_Roble_Natural",
    "Puerta_BK_Madera_2K",
    "Puerta_BK_Blanca_Satinada",
    "Puerta_BK_Grafito_Mate",
    "Puerta_BK_Marco_Aluminio_Negro",
    "Puerta_BK_Vidrio_Claro",
    "Puerta_BK_Vidrio_Esmerilado",
    "Senal_Acero_Standoff",
    "Senal_Aluminio_Borde",
    "Senal_Icono_Metal_Oscuro",
]

OPTIONAL_TEMPLATE_COLS = [
    "Serv_Tpl_shelf_blk_wood",
    "Serv_Tpl_storage_box",
    "Serv_Tpl_soap_dispenser",
    "Serv_Tpl_ceiling_lamp",
    "Coord_Tpl_Cafetera_BK",
    "Coord_Tpl_Microondas_BK",
    "Coord_Tpl_coffee_mug",
    "Serv_Tpl_gallon_cleaner",
    "Serv_Tpl_yellow_pail",
    "Serv_Tpl_plastic_broom",
]

REQUIRED_TEMPLATE_COLS = [
    "Unidad_Mesa_Silla",
    "Escritorio_Docente_Aula",
    "Silla_Docente_Aula",
    "Coord_Tpl_Pizarra_Acrilica",
    "Coord_Tpl_Escritorio_Ejecutivo",
    "Coord_Tpl_Credenza_Estante",
    "Coord_Tpl_chair_exec",
    "Coord_Tpl_chair_visitor_alt",
    "Coord_Tpl_monitor_dell_24",
    "Coord_Tpl_keyboard_mouse_black",
    "Coord_Tpl_trash_bin_office",
    "Template_Archivero_Coordinacion",
    "Template_Printer_Brother",
    "Taller_Tpl_metal_shelf",
    "Taller_Tpl_storage_box",
    "Taller_Tpl_plastic_crate",
    "Bano_Hombre_Tpl_Lavamanos_BK",
    "Tpl_VideoBeam_Soporte_Techo",
    "Tpl_VideoBeam_Cuerpo",
]


def get_principled_bsdf(mat: bpy.types.Material) -> bpy.types.Node:
    nt = mat.node_tree
    direct = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"]
    if direct:
        return direct[0]
    for n in nt.nodes:
        if n.type == "GROUP" and n.node_tree:
            inner = [gn for gn in n.node_tree.nodes if gn.type == "BSDF_PRINCIPLED"]
            if inner:
                return inner[0]
    raise RuntimeError(f"Material '{mat.name}' no tiene nodo BSDF_PRINCIPLED")


def _find_bsdf_with_tree(mat: bpy.types.Material) -> tuple[bpy.types.NodeTree, bpy.types.Node]:
    nt = mat.node_tree
    direct = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"]
    if direct:
        return nt, direct[0]
    for n in nt.nodes:
        if n.type == "GROUP" and n.node_tree:
            inner = [gn for gn in n.node_tree.nodes if gn.type == "BSDF_PRINCIPLED"]
            if inner:
                return n.node_tree, inner[0]
    raise RuntimeError(f"Material '{mat.name}' no tiene nodo BSDF_PRINCIPLED")


def _multiply_base_color(
    mat: bpy.types.Material,
    tint_rgb: tuple[float, float, float],
) -> None:
    """Multiplica el Base Color del Principled BSDF por tint_rgb usando ShaderNodeMixRGB (Blender 3.6)."""
    nt, bsdf = _find_bsdf_with_tree(mat)
    bc_in = bsdf.inputs["Base Color"]
    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs["Fac"].default_value = 1.0
    mix.inputs["Color2"].default_value = (tint_rgb[0], tint_rgb[1], tint_rgb[2], 1.0)
    if bc_in.is_linked:
        src_sock = bc_in.links[0].from_socket
        nt.links.remove(bc_in.links[0])
        nt.links.new(src_sock, mix.inputs["Color1"])
    else:
        mix.inputs["Color1"].default_value = tuple(bc_in.default_value)
    nt.links.new(mix.outputs["Color"], bc_in)


def _overlay_metric_grid(
    mat: bpy.types.Material,
    tile_w: float,
    tile_h: float,
    mortar_size: float,
    mortar_rgba: tuple[float, float, float, float],
    color2_rgba: tuple[float, float, float, float] = (0.97, 0.97, 0.96, 1.0),
    bump_strength: float = 0.0,
    bump_distance: float = 0.005,
    bump_invert: bool = True,
) -> None:
    """Superpone una retícula ortogonal métrica en espacio mundo (XY) sobre Base Color y Normal opcional."""
    nt, bsdf = _find_bsdf_with_tree(mat)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    brk = nt.nodes.new("ShaderNodeTexBrick")
    brk.offset = 0.0
    brk.inputs["Scale"].default_value = 1.0
    brk.inputs["Mortar Size"].default_value = mortar_size
    brk.inputs["Mortar Smooth"].default_value = 0.06
    brk.inputs["Bias"].default_value = 0.0
    brk.inputs["Brick Width"].default_value = tile_w
    brk.inputs["Row Height"].default_value = tile_h
    brk.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
    brk.inputs["Color2"].default_value = color2_rgba
    brk.inputs["Mortar"].default_value = mortar_rgba
    nt.links.new(geo.outputs["Position"], brk.inputs["Vector"])

    bc_in = bsdf.inputs["Base Color"]
    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs["Fac"].default_value = 1.0
    if bc_in.is_linked:
        src = bc_in.links[0].from_socket
        nt.links.remove(bc_in.links[0])
        nt.links.new(src, mix.inputs["Color1"])
    else:
        mix.inputs["Color1"].default_value = tuple(bc_in.default_value)
    nt.links.new(brk.outputs["Color"], mix.inputs["Color2"])
    nt.links.new(mix.outputs["Color"], bc_in)

    if bump_strength > 0.0:
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.invert = bump_invert
        bmp.inputs["Strength"].default_value = bump_strength
        bmp.inputs["Distance"].default_value = bump_distance
        nt.links.new(brk.outputs["Fac"], bmp.inputs["Height"])
        n_in = bsdf.inputs["Normal"]
        if n_in.is_linked:
            prev_n = n_in.links[0].from_socket
            nt.links.remove(n_in.links[0])
            nt.links.new(prev_n, bmp.inputs["Normal"])
        nt.links.new(bmp.outputs["Normal"], n_in)


def _ensure_uv_and_colorspaces(mat: bpy.types.Material) -> None:
    """Fuerza coordenadas UV métricas (Scale=1) y espacios de color sRGB/Non-Color correctos."""
    if not mat.use_nodes or not mat.node_tree:
        return
    nt, bsdf = _find_bsdf_with_tree(mat)

    def _collect_upstream(sock: bpy.types.NodeSocket, visited: set[bpy.types.Node]) -> None:
        for lnk in sock.links:
            fn = lnk.from_node
            if fn not in visited:
                visited.add(fn)
                for inp in fn.inputs:
                    if inp.is_linked:
                        _collect_upstream(inp, visited)

    base_color_nodes: set[bpy.types.Node] = set()
    if "Base Color" in bsdf.inputs and bsdf.inputs["Base Color"].is_linked:
        _collect_upstream(bsdf.inputs["Base Color"], base_color_nodes)

    # Revisar árbol principal (y subárbol si BSDF está dentro de grupo)
    trees = [mat.node_tree] if nt == mat.node_tree else [mat.node_tree, nt]
    non_color_tokens = ("rough", "norm", "nrm", "bump", "disp", "height", "metal", "ao", "gloss", "spec", "arm")

    for tree in trees:
        tex_coords = [n for n in tree.nodes if n.type == "TEX_COORD"]
        tc = tex_coords[0] if tex_coords else None
        mappings = [n for n in tree.nodes if n.type == "MAPPING"]
        tex_imgs = [n for n in tree.nodes if n.type == "TEX_IMAGE"]

        if (mappings or tex_imgs) and tc is None:
            tc = tree.nodes.new("ShaderNodeTexCoord")

        for mp in mappings:
            if "Scale" in mp.inputs and not mp.inputs["Scale"].is_linked:
                mp.inputs["Scale"].default_value = (1.0, 1.0, 1.0)
            if "Vector" in mp.inputs and tc is not None:
                vec_in = mp.inputs["Vector"]
                if not vec_in.is_linked:
                    tree.links.new(tc.outputs["UV"], vec_in)
                else:
                    src_n = vec_in.links[0].from_node
                    if src_n.type == "TEX_COORD" and vec_in.links[0].from_socket.name != "UV":
                        tree.links.remove(vec_in.links[0])
                        tree.links.new(src_n.outputs["UV"], vec_in)

        for ti in tex_imgs:
            if "Vector" in ti.inputs and not ti.inputs["Vector"].is_linked and tc is not None:
                tree.links.new(tc.outputs["UV"], ti.inputs["Vector"])
            img = ti.image
            if img is not None:
                lname = img.name.lower()
                is_non_color_name = any(tok in lname for tok in non_color_tokens)
                if ti in base_color_nodes and not is_non_color_name:
                    img.colorspace_settings.name = "sRGB"
                elif ti not in base_color_nodes or is_non_color_name:
                    img.colorspace_settings.name = "Non-Color"


def load_bk_material(
    blend_path: Path,
    dest_name: str,
    tint_rgb: tuple[float, float, float] | None = None,
) -> bpy.types.Material:
    """Importa un material PBR 2K de BlenderKit (Blender 3.6 compatible) con UV métricas y tint opcional."""
    resolved = blend_path.resolve()
    assert resolved.exists(), f"No se encontró material BlenderKit: {resolved}"

    before = set(bpy.data.materials)
    with bpy.data.libraries.load(str(resolved), link=False) as (df, dt):
        assert df.materials, f"El archivo {resolved.name} no contiene materiales"
        dt.materials = list(df.materials)

    added = [m for m in bpy.data.materials if m not in before]
    assert added, f"No se cargaron materiales desde {resolved.name}"

    def _score(m: bpy.types.Material) -> tuple[int, int, int]:
        if not m.use_nodes or not m.node_tree:
            return (0, 0, 0)
        n_img = sum(1 for n in m.node_tree.nodes if n.type == "TEX_IMAGE")
        has_bsdf = 1 if any(n.type == "BSDF_PRINCIPLED" for n in m.node_tree.nodes) else 0
        return (1, n_img, has_bsdf)

    added.sort(key=_score, reverse=True)
    mat = added[0]
    for extra in added[1:]:
        if extra.users == 0:
            bpy.data.materials.remove(extra)

    mat.name = dest_name
    mat.use_fake_user = True
    if hasattr(mat, "cycles") and hasattr(mat.cycles, "displacement_method"):
        mat.cycles.displacement_method = "BUMP"

    _ensure_uv_and_colorspaces(mat)
    if tint_rgb is not None:
        _multiply_base_color(mat, tint_rgb)
    return mat


def make_tinted_copy(
    src_mat: bpy.types.Material,
    dest_name: str,
    tint_rgb: tuple[float, float, float],
    roughness_override: float | None = None,
) -> bpy.types.Material:
    mat = src_mat.copy()
    mat.name = dest_name
    mat.use_fake_user = True
    _multiply_base_color(mat, tint_rgb)
    if roughness_override is not None:
        _, bsdf = _find_bsdf_with_tree(mat)
        if not bsdf.inputs["Roughness"].is_linked:
            bsdf.inputs["Roughness"].default_value = roughness_override
    return mat


def make_corridor_bitone_mat(src_white: bpy.types.Material) -> bpy.types.Material:
    """Crea pared bitono institucional de pasillos: zócalo gris medio (Z<=1.30m) + blanco superior (Z>1.30m)."""
    mat = src_white.copy()
    mat.name = "PA_Pared_Pasillo_Bitono"
    mat.use_fake_user = True
    nt, bsdf = _find_bsdf_with_tree(mat)

    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    gt = nt.nodes.new("ShaderNodeMath")
    gt.operation = "GREATER_THAN"
    gt.inputs[1].default_value = 1.30

    mix_band = nt.nodes.new("ShaderNodeMixRGB")
    mix_band.blend_type = "MIX"
    # Gris medio frío institucional (zócalo inferior Z <= 1.30 m) y blanco limpio superior (Z > 1.30 m)
    mix_band.inputs["Color1"].default_value = (0.38, 0.41, 0.44, 1.0)
    mix_band.inputs["Color2"].default_value = (0.96, 0.96, 0.95, 1.0)

    nt.links.new(geo.outputs["Position"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], gt.inputs[0])
    nt.links.new(gt.outputs["Value"], mix_band.inputs["Fac"])

    bc_in = bsdf.inputs["Base Color"]
    mix_mul = nt.nodes.new("ShaderNodeMixRGB")
    mix_mul.blend_type = "MULTIPLY"
    mix_mul.inputs["Fac"].default_value = 1.0
    if bc_in.is_linked:
        src_sock = bc_in.links[0].from_socket
        nt.links.remove(bc_in.links[0])
        nt.links.new(src_sock, mix_mul.inputs["Color1"])
    else:
        mix_mul.inputs["Color1"].default_value = tuple(bc_in.default_value)
    nt.links.new(mix_band.outputs["Color"], mix_mul.inputs["Color2"])
    nt.links.new(mix_mul.outputs["Color"], bc_in)
    return mat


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
    """Asigna UVs box-metric en espacio mundo para texturas PBR sin estiramiento."""
    tv = tile_v if tile_v is not None else tile_u
    me = obj.data
    uv_layer = me.uv_layers.active or me.uv_layers.new(name="UVMap")
    mw = obj.matrix_world
    n3 = mw.to_3x3()

    for poly in me.polygons:
        nw = (n3 @ poly.normal).normalized()
        is_horiz = abs(nw.z) >= 0.5
        use_yz = abs(nw.x) >= abs(nw.y)
        for li in poly.loop_indices:
            w = mw @ me.vertices[me.loops[li].vertex_index].co
            if is_horiz:
                uv = (w.x / tile_u, w.y / tile_u)
            elif use_yz:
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
) -> bpy.types.Object:
    xmin, xmax = min(x1, x2), max(x1, x2)
    ymin, ymax = min(y1, y2), max(y1, y2)
    zmin, zmax = min(z1, z2), max(z1, z2)
    cx, cy, cz = 0.5 * (xmin + xmax), 0.5 * (ymin + ymax), 0.5 * (zmin + zmax)
    sx, sy, sz = max(1e-5, xmax - xmin), max(1e-5, ymax - ymin), max(1e-5, zmax - zmin)

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()

    obj = bpy.data.objects.new(name, me)
    obj.location = (cx, cy, cz)
    me.materials.append(mat)
    link_only(obj, col)
    if uv_tile is not None:
        bpy.context.view_layer.update()
        assign_box_metric_uvs(obj, tile_u=uv_tile, tile_v=uv_tile_v)
    return obj


def create_beveled_box(
    name: str,
    x1: float,
    y1: float,
    z1: float,
    x2: float,
    y2: float,
    z2: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    bevel_offset: float = 0.020,
    segments: int = 3,
) -> bpy.types.Object:
    xmin, xmax = min(x1, x2), max(x1, x2)
    ymin, ymax = min(y1, y2), max(y1, y2)
    zmin, zmax = min(z1, z2), max(z1, z2)
    cx, cy, cz = 0.5 * (xmin + xmax), 0.5 * (ymin + ymax), 0.5 * (zmin + zmax)
    sx, sy, sz = max(1e-5, xmax - xmin), max(1e-5, ymax - ymin), max(1e-5, zmax - zmin)

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    eff_off = min(bevel_offset, 0.36 * min(sx, sy, sz))
    if eff_off > 1e-4:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=eff_off,
            segments=segments,
            affect="EDGES",
            clamp_overlap=True,
        )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(48.0)

    obj = bpy.data.objects.new(name, me)
    obj.location = (cx, cy, cz)
    me.materials.append(mat)
    link_only(obj, col)
    return obj


def create_hose_coil(
    name: str,
    cx: float,
    cy: float,
    cz: float,
    major_r: float,
    tube_r: float,
    turns: float,
    pitch: float,
    axis: str,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    segs_per_turn: int = 28,
    segs_tube: int = 10,
) -> bpy.types.Object:
    """Construye una manguera enrollada hueca 3D (hélice toroidal real en bmesh)."""
    bm = bmesh.new()
    total_steps = max(16, int(turns * segs_per_turn))
    rings: list[list[bmesh.types.BMVert]] = []
    for i in range(total_steps + 1):
        t = (i / total_steps) * turns
        ang = t * 2.0 * math.pi
        z_local = t * pitch
        c_pt = Vector((major_r * math.cos(ang), major_r * math.sin(ang), z_local))
        rad_dir = Vector((math.cos(ang), math.sin(ang), 0.0))
        up_dir = Vector((0.0, 0.0, 1.0))
        ring = []
        for j in range(segs_tube):
            phi = j * (2.0 * math.pi / segs_tube)
            pt = c_pt + rad_dir * (tube_r * math.cos(phi)) + up_dir * (tube_r * math.sin(phi))
            ring.append(bm.verts.new(pt))
        rings.append(ring)
    for i in range(total_steps):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(segs_tube):
            jn = (j + 1) % segs_tube
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(45.0)
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    obj.location = (cx, cy, cz)
    if axis == "Y":
        obj.rotation_euler = (math.pi / 2, 0.0, 0.0)
    elif axis == "X":
        obj.rotation_euler = (0.0, math.pi / 2, 0.0)
    link_only(obj, col)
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
    segs: int = 32,
    uv_tile: float | None = None,
) -> bpy.types.Object:
    h = max(1e-5, z2 - z1)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=h)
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
    if uv_tile is not None:
        bpy.context.view_layer.update()
        assign_box_metric_uvs(obj, tile_u=uv_tile)
    return obj


def make_simple_mat(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float = 0.45,
    metallic: float = 0.0,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = get_principled_bsdf(mat)
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission is not None and emission_strength > 0.0:
        if "Emission" in bsdf.inputs:
            bsdf.inputs["Emission"].default_value = emission
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def load_library_assets() -> tuple[dict[str, bpy.types.Material], dict[str, bpy.types.Collection]]:
    """Carga materiales PBR y colecciones plantilla en modo solo lectura desde escena_ala_este_planta_baja.blend (Ala Este — Planta Baja)."""
    assert ESCENA_BASE.exists(), f"No se encontró librería base: {ESCENA_BASE}"

    with bpy.data.libraries.load(str(ESCENA_BASE), link=False) as (df, dt):
        missing_m = [m for m in REQUIRED_MATERIALS if m not in df.materials]
        assert not missing_m, f"Faltan materiales en escena_ala_este_planta_baja.blend (Ala Este — Planta Baja): {missing_m}"
        dt.materials = list(REQUIRED_MATERIALS)

        missing_c = [c for c in REQUIRED_TEMPLATE_COLS if c not in df.collections]
        assert not missing_c, f"Faltan colecciones en escena_ala_este_planta_baja.blend (Ala Este — Planta Baja): {missing_c}"
        avail_opt = [c for c in OPTIONAL_TEMPLATE_COLS if c in df.collections]
        # También cargamos temporalmente colecciones de soporte para extraer WC, Ficus, Logos y Banca
        extra_cols = [c for c in ("Logos_Recepcion_3D", "Recepcion_Principal_Nueva", "Bano_Hombre_Nuevo") if c in df.collections]
        dt.collections = list(REQUIRED_TEMPLATE_COLS) + avail_opt + extra_cols

        # Banca de espera realista y WC de baño
        extra_objs = [o for o in ("Recepcion_Banca_001_Real",) if o in df.objects]
        dt.objects = extra_objs

    # Fallback: cargar colecciones opcionales faltantes desde planta_alta_colab.blend si existe
    missing_opt = [c for c in OPTIONAL_TEMPLATE_COLS if c not in bpy.data.collections]
    if missing_opt and OUTPUT_BLEND.exists():
        with bpy.data.libraries.load(str(OUTPUT_BLEND), link=False) as (df2, dt2):
            dt2.collections = [c for c in missing_opt if c in df2.collections]

    mats: dict[str, bpy.types.Material] = {m: bpy.data.materials[m] for m in REQUIRED_MATERIALS}
    for m in mats.values():
        m.use_fake_user = True

    # Material granito exterior (copia ligeramente más mate de Bano_Piso_Granito_Gris)
    m_gran_ext = mats["Bano_Piso_Granito_Gris"].copy()
    m_gran_ext.name = "PA_Piso_Granito_Exterior"
    bsdf_ext = get_principled_bsdf(m_gran_ext)
    if not bsdf_ext.inputs["Roughness"].is_linked:
        bsdf_ext.inputs["Roughness"].default_value = 0.45
    mats["granite_outdoor"] = m_gran_ext

    # --- Materiales PBR 2K de BlenderKit mapeados a las fotos reales de Planta Alta ---
    mats["terrazzo_pasillo"] = load_bk_material(
        PA_MAT_DIR / "terrazzo_pasillos_2k.blend",
        "PA_Piso_Terrazo_Pasillo_BK",
        tint_rgb=(0.96, 0.90, 0.78),
    )
    _overlay_metric_grid(
        mats["terrazzo_pasillo"],
        tile_w=0.40,
        tile_h=0.40,
        mortar_size=0.0032,
        mortar_rgba=(0.56, 0.52, 0.44, 1.0),
        color2_rgba=(0.98, 0.97, 0.95, 1.0),
        bump_strength=0.04,
        bump_distance=0.002,
    )
    mats["ceramica_aula"] = load_bk_material(
        PA_MAT_DIR / "ceramica_aulas_beige_2k.blend",
        "PA_Piso_Ceramica_Aula_BK",
        tint_rgb=(0.98, 0.93, 0.86),
    )
    _overlay_metric_grid(
        mats["ceramica_aula"],
        tile_w=0.45,
        tile_h=0.45,
        mortar_size=0.0045,
        mortar_rgba=(0.36, 0.33, 0.29, 1.0),
        color2_rgba=(0.96, 0.95, 0.93, 1.0),
        bump_strength=0.06,
        bump_distance=0.003,
    )
    mats["piso_bano"] = load_bk_material(
        PA_MAT_DIR / "piso_bano_beige_2k.blend",
        "PA_Piso_Bano_Beige_BK",
        tint_rgb=(0.50, 0.39, 0.22),
    )
    # Superponer patrón métrico 15x30 cm a matajunta con junta oscura sobre la cerámica 2K (foto 20_bano_2.jpeg)
    nt_pb, bsdf_pb = _find_bsdf_with_tree(mats["piso_bano"])
    geo_pb = nt_pb.nodes.new("ShaderNodeNewGeometry")
    sep_pb = nt_pb.nodes.new("ShaderNodeSeparateXYZ")
    cmb_pb = nt_pb.nodes.new("ShaderNodeCombineXYZ")
    brk_pb = nt_pb.nodes.new("ShaderNodeTexBrick")
    brk_pb.offset = 0.5
    brk_pb.offset_frequency = 2
    brk_pb.inputs["Scale"].default_value = 1.0
    brk_pb.inputs["Mortar Size"].default_value = 0.008
    brk_pb.inputs["Mortar Smooth"].default_value = 0.12
    brk_pb.inputs["Bias"].default_value = 0.0
    brk_pb.inputs["Brick Width"].default_value = 0.30   # 30 cm eje Norte-Sur (Y)
    brk_pb.inputs["Row Height"].default_value = 0.15    # 15 cm eje Este-Oeste (X)
    brk_pb.inputs["Color1"].default_value = (1.00, 1.00, 1.00, 1.0)
    brk_pb.inputs["Color2"].default_value = (0.82, 0.80, 0.75, 1.0)
    brk_pb.inputs["Mortar"].default_value = (0.24, 0.20, 0.14, 1.0)
    nt_pb.links.new(geo_pb.outputs["Position"], sep_pb.inputs["Vector"])
    nt_pb.links.new(sep_pb.outputs["Y"], cmb_pb.inputs["X"])
    nt_pb.links.new(sep_pb.outputs["X"], cmb_pb.inputs["Y"])
    nt_pb.links.new(cmb_pb.outputs["Vector"], brk_pb.inputs["Vector"])
    bc_pb = bsdf_pb.inputs["Base Color"]
    mix_pb = nt_pb.nodes.new("ShaderNodeMixRGB")
    mix_pb.blend_type = "MULTIPLY"
    mix_pb.inputs["Fac"].default_value = 1.0
    if bc_pb.is_linked:
        src_pb = bc_pb.links[0].from_socket
        nt_pb.links.remove(bc_pb.links[0])
        nt_pb.links.new(src_pb, mix_pb.inputs["Color1"])
    else:
        mix_pb.inputs["Color1"].default_value = tuple(bc_pb.default_value)
    nt_pb.links.new(brk_pb.outputs["Color"], mix_pb.inputs["Color2"])
    nt_pb.links.new(mix_pb.outputs["Color"], bc_pb)
    mats["pared_bano_blanca"] = load_bk_material(
        PA_MAT_DIR / "pared_bano_blanca_2k.blend",
        "PA_Pared_Bano_Blanca_BK",
    )
    # Máscara de altura en azulejo blanco de baño (Z<=2.60 m cerámica 20x20, Z>2.60 m pintura blanca lisa, foto 20)
    nt_bb, bsdf_bb = _find_bsdf_with_tree(mats["pared_bano_blanca"])
    geo_bb = nt_bb.nodes.new("ShaderNodeNewGeometry")
    sep_bb = nt_bb.nodes.new("ShaderNodeSeparateXYZ")
    gt_bb = nt_bb.nodes.new("ShaderNodeMath")
    gt_bb.operation = "GREATER_THAN"
    gt_bb.inputs[1].default_value = 2.60
    nt_bb.links.new(geo_bb.outputs["Position"], sep_bb.inputs["Vector"])
    nt_bb.links.new(sep_bb.outputs["Z"], gt_bb.inputs[0])
    # Mezclar Base Color -> blanco mate arriba de Z=2.60
    bc_bb = bsdf_bb.inputs["Base Color"]
    mix_bc_bb = nt_bb.nodes.new("ShaderNodeMixRGB")
    mix_bc_bb.blend_type = "MIX"
    mix_bc_bb.inputs["Color2"].default_value = (0.93, 0.93, 0.91, 1.0)
    if bc_bb.is_linked:
        src_bc = bc_bb.links[0].from_socket
        nt_bb.links.remove(bc_bb.links[0])
        nt_bb.links.new(src_bc, mix_bc_bb.inputs["Color1"])
    else:
        mix_bc_bb.inputs["Color1"].default_value = tuple(bc_bb.default_value)
    nt_bb.links.new(gt_bb.outputs["Value"], mix_bc_bb.inputs["Fac"])
    nt_bb.links.new(mix_bc_bb.outputs["Color"], bc_bb)
    # Mezclar Roughness -> 0.58 arriba de Z=2.60
    rgh_bb = bsdf_bb.inputs["Roughness"]
    mix_r_bb = nt_bb.nodes.new("ShaderNodeMixRGB")
    mix_r_bb.blend_type = "MIX"
    mix_r_bb.inputs["Color2"].default_value = (0.58, 0.58, 0.58, 1.0)
    if rgh_bb.is_linked:
        src_r = rgh_bb.links[0].from_socket
        nt_bb.links.remove(rgh_bb.links[0])
        nt_bb.links.new(src_r, mix_r_bb.inputs["Color1"])
    else:
        rv = float(rgh_bb.default_value)
        mix_r_bb.inputs["Color1"].default_value = (rv, rv, rv, 1.0)
    nt_bb.links.new(gt_bb.outputs["Value"], mix_r_bb.inputs["Fac"])
    nt_bb.links.new(mix_r_bb.outputs["Color"], rgh_bb)
    # Atenuar relieve/normal a 0 por encima de Z=2.60
    if bsdf_bb.inputs["Normal"].is_linked:
        n_node = bsdf_bb.inputs["Normal"].links[0].from_node
        if "Strength" in n_node.inputs and not n_node.inputs["Strength"].is_linked:
            orig_str = float(n_node.inputs["Strength"].default_value)
            inv_bb = nt_bb.nodes.new("ShaderNodeMath")
            inv_bb.operation = "SUBTRACT"
            inv_bb.inputs[0].default_value = 1.0
            nt_bb.links.new(gt_bb.outputs["Value"], inv_bb.inputs[1])
            mul_bb = nt_bb.nodes.new("ShaderNodeMath")
            mul_bb.operation = "MULTIPLY"
            mul_bb.inputs[1].default_value = orig_str
            nt_bb.links.new(inv_bb.outputs["Value"], mul_bb.inputs[0])
            nt_bb.links.new(mul_bb.outputs["Value"], n_node.inputs["Strength"])

    mats["marmol_bano_este"] = load_bk_material(
        PA_MAT_DIR / "marmol_bano_gris_oro_2k.blend",
        "PA_Marmol_Bano_Este_BK",
    )
    mats["techo_modular"] = load_bk_material(
        PA_MAT_DIR / "techo_modular_acustico_2k.blend",
        "PA_Techo_Modular_Acustico_BK",
    )
    # Retícula metálica T-bar de 0.61 x 1.22 m en espacio mundo sobre cielorraso modular acústico (fotos 03, 07–09, 11–12, 15–16, 22)
    nt_tm, bsdf_tm = _find_bsdf_with_tree(mats["techo_modular"])
    geo_tm = nt_tm.nodes.new("ShaderNodeNewGeometry")
    brk_tm = nt_tm.nodes.new("ShaderNodeTexBrick")
    brk_tm.offset = 0.0
    brk_tm.inputs["Scale"].default_value = 1.0
    brk_tm.inputs["Mortar Size"].default_value = 0.022
    brk_tm.inputs["Mortar Smooth"].default_value = 0.08
    brk_tm.inputs["Bias"].default_value = 0.0
    brk_tm.inputs["Brick Width"].default_value = 1.22
    brk_tm.inputs["Row Height"].default_value = 0.61
    brk_tm.inputs["Color1"].default_value = (1.00, 1.00, 1.00, 1.0)
    brk_tm.inputs["Color2"].default_value = (0.965, 0.965, 0.955, 1.0)
    brk_tm.inputs["Mortar"].default_value = (0.34, 0.36, 0.38, 1.0)
    nt_tm.links.new(geo_tm.outputs["Position"], brk_tm.inputs["Vector"])
    bc_tm = bsdf_tm.inputs["Base Color"]
    mix_tm = nt_tm.nodes.new("ShaderNodeMixRGB")
    mix_tm.blend_type = "MULTIPLY"
    mix_tm.inputs["Fac"].default_value = 1.0
    if bc_tm.is_linked:
        src_tm = bc_tm.links[0].from_socket
        nt_tm.links.remove(bc_tm.links[0])
        nt_tm.links.new(src_tm, mix_tm.inputs["Color1"])
    else:
        mix_tm.inputs["Color1"].default_value = tuple(bc_tm.default_value)
    nt_tm.links.new(brk_tm.outputs["Color"], mix_tm.inputs["Color2"])
    nt_tm.links.new(mix_tm.outputs["Color"], bc_tm)
    bmp_tm = nt_tm.nodes.new("ShaderNodeBump")
    bmp_tm.invert = True
    bmp_tm.inputs["Strength"].default_value = 0.20
    bmp_tm.inputs["Distance"].default_value = 0.008
    nt_tm.links.new(brk_tm.outputs["Fac"], bmp_tm.inputs["Height"])
    n_tm_in = bsdf_tm.inputs["Normal"]
    if n_tm_in.is_linked:
        prev_n_tm = n_tm_in.links[0].from_socket
        nt_tm.links.remove(n_tm_in.links[0])
        nt_tm.links.new(prev_n_tm, bmp_tm.inputs["Normal"])
    nt_tm.links.new(bmp_tm.outputs["Normal"], n_tm_in)
    mats["puerta_marmol"] = load_bk_material(
        PA_MAT_DIR / "puerta_marmol_carrara_2k.blend",
        "PA_Puerta_Marmol_Carrara_BK",
    )
    mats["fachada_azul_bk"] = load_bk_material(
        PA_MAT_DIR / "estuco_fachada_2k.blend",
        "PA_Fachada_Azul_BAER_BK",
        tint_rgb=(0.14, 0.34, 0.58),
    )
    mats["concreto_ext"] = load_bk_material(
        CONCRETE_EXT_BLEND,
        "PA_Concreto_Exterior_BK",
    )

    # Derivados institucionales de paredes y puertas según fotos reales
    mats["pared_pasillo_bitono"] = make_corridor_bitone_mat(mats["Pared_Pintura_Blanca_Cepillada"])
    mats["tabique_crema"] = make_tinted_copy(
        mats["Pared_Pintura_Blanca_Cepillada"],
        "PA_Tabique_Crema_AB",
        tint_rgb=(0.93, 0.89, 0.78),
    )
    mats["puerta_dark_wood"] = make_tinted_copy(
        mats["Puerta_BK_Madera_2K"],
        "PA_Puerta_Nogal_Oscuro_BK",
        tint_rgb=(0.38, 0.20, 0.12),
    )
    mats["puerta_grey_satin"] = make_simple_mat("PA_Puerta_Gris_Satinada", (0.52, 0.54, 0.56, 1.0), roughness=0.35, metallic=0.05)
    mats["puerta_slate_blue"] = make_simple_mat("PA_Puerta_Azul_Pizarra", (0.13, 0.19, 0.26, 1.0), roughness=0.38, metallic=0.05)
    mats["puerta_cream"] = make_simple_mat("PA_Puerta_Crema", (0.88, 0.84, 0.74, 1.0), roughness=0.36, metallic=0.0)
    mats["alu_silver"] = make_simple_mat("PA_Marco_Aluminio_Plata", (0.76, 0.78, 0.80, 1.0), roughness=0.28, metallic=0.88)

    # Concreto arquitectónico fallback para elementos técnicos
    mats["concrete_roof"] = mats["concreto_ext"]
    mats["led_panel_neutral"] = make_simple_mat(
        "PA_LED_Panel_Neutro",
        (1.0, 0.98, 0.95, 1.0),
        roughness=0.18,
        emission=(1.0, 0.97, 0.92, 1.0),
        emission_strength=5.5,
    )
    mats["led_panel_warm"] = make_simple_mat(
        "PA_LED_Panel_Calido",
        (1.0, 0.94, 0.84, 1.0),
        roughness=0.18,
        emission=(1.0, 0.90, 0.74, 1.0),
        emission_strength=5.0,
    )
    mats["chrome"] = make_simple_mat("PA_Cromo_Satinado", (0.85, 0.87, 0.89, 1.0), roughness=0.15, metallic=0.96)
    mats["mirror"] = make_simple_mat("PA_Espejo_Bano", (0.95, 0.97, 0.98, 1.0), roughness=0.02, metallic=0.98)
    mats["vanity_stone"] = make_simple_mat("PA_Tope_Lavamanos_Piedra", (0.92, 0.91, 0.88, 1.0), roughness=0.22)
    mats["nosing_dark"] = make_simple_mat("PA_Antideslizante_Grada", (0.05, 0.055, 0.06, 1.0), roughness=0.62, metallic=0.15)
    mats["ceramic_wc"] = make_simple_mat("PA_Ceramica_Blanca", (0.96, 0.96, 0.97, 1.0), roughness=0.08)
    mats["pvc_white"] = make_simple_mat("PA_PVC_Blanco", (0.91, 0.91, 0.89, 1.0), roughness=0.26)
    mats["gold_trim"] = make_simple_mat("PA_Liston_Ocre_Marmol", (0.58, 0.43, 0.20, 1.0), roughness=0.32, metallic=0.25)
    m_curt = bpy.data.materials.new("PA_Cortina_Bano_Blanca")
    m_curt.use_nodes = True
    m_curt.use_fake_user = True
    bsdf_ct = get_principled_bsdf(m_curt)
    bsdf_ct.inputs["Base Color"].default_value = (0.94, 0.96, 0.98, 1.0)
    bsdf_ct.inputs["Roughness"].default_value = 0.52
    bsdf_ct.inputs["IOR"].default_value = 1.05
    if "Transmission" in bsdf_ct.inputs:
        bsdf_ct.inputs["Transmission"].default_value = 0.68
    if "Emission" in bsdf_ct.inputs:
        bsdf_ct.inputs["Emission"].default_value = (0.62, 0.84, 0.98, 1.0)
    if "Emission Strength" in bsdf_ct.inputs:
        bsdf_ct.inputs["Emission Strength"].default_value = 0.22
    mats["bath_curtain"] = m_curt
    mats["iuac_frame_maroon"] = make_simple_mat("PA_Marco_IUAC_Vinotinto", (0.26, 0.04, 0.05, 1.0), roughness=0.32, metallic=0.10)
    mats["iuac_frame_navy"] = make_simple_mat("PA_Marco_IUAC_AzulMarino", (0.05, 0.09, 0.16, 1.0), roughness=0.30, metallic=0.15)
    mats["green_exit_led"] = make_simple_mat(
        "PA_Gabinete_Verde_LED",
        (0.10, 0.90, 0.45, 1.0),
        roughness=0.22,
        emission=(0.12, 0.95, 0.48, 1.0),
        emission_strength=3.5,
    )

    # Materiales específicos fieles al compendio fotográfico de Planta Alta
    mats["dark_dep1"] = make_simple_mat("PA_Techo_Oscuro_Dep1", (0.04, 0.045, 0.05, 1.0), roughness=0.86)
    mats["rodapie_rojo_charlie"] = make_simple_mat("PA_Rodapie_Rojo_Charlie", (0.46, 0.045, 0.055, 1.0), roughness=0.45)
    mats["terracotta_desk"] = make_simple_mat("PA_Escritorio_Naranja_Jef", (0.50, 0.16, 0.045, 1.0), roughness=0.32)
    mats["pupitre_wood"] = make_tinted_copy(mats["Puerta_BK_Madera_2K"], "PA_Madera_Pupitre_Miel", (0.98, 0.78, 0.46), roughness_override=0.28)
    mats["charlie_desk_wood"] = make_tinted_copy(mats["Puerta_BK_Madera_2K"], "PA_Madera_Escritorio_Charlie", (0.64, 0.32, 0.16), roughness_override=0.30)
    mats["cubicle_honey_wood"] = make_tinted_copy(mats["Puerta_BK_Madera_2K"], "PA_Madera_Cubiculo_Coord", (0.84, 0.50, 0.22), roughness_override=0.34)
    mats["pupitre_grey_top"] = make_simple_mat("PA_Tope_Pupitre_Gris", (0.34, 0.36, 0.38, 1.0), roughness=0.38)
    mats["pupitre_white_top"] = make_simple_mat("PA_Tope_Pupitre_Blanco", (0.91, 0.91, 0.89, 1.0), roughness=0.30)
    mats["metal_grey_frame"] = make_simple_mat("PA_Metal_Gris_Claro", (0.58, 0.60, 0.62, 1.0), roughness=0.36, metallic=0.55)
    mats["metal_dark_desk"] = make_simple_mat("PA_Metal_Escritorio_Eco", (0.16, 0.18, 0.20, 1.0), roughness=0.34, metallic=0.62)
    mats["cabinet_grey_light"] = make_simple_mat("PA_Armario_Gris_Claro", (0.66, 0.68, 0.70, 1.0), roughness=0.38, metallic=0.24)
    mats["cabinet_grey_med"] = make_simple_mat("PA_Gabinete_Gris_Medio", (0.28, 0.30, 0.32, 1.0), roughness=0.38, metallic=0.28)
    mats["closet_charcoal"] = make_simple_mat("PA_Armario_Carbon_Dep2", (0.036, 0.040, 0.046, 1.0), roughness=0.52, metallic=0.06)
    mats["turquoise_bench"] = make_simple_mat("PA_Banca_Turquesa_VestN", (0.075, 0.30, 0.32, 1.0), roughness=0.28)
    mats["chair_blue_fabric"] = make_simple_mat("PA_Silla_Tela_AzulRey", (0.008, 0.024, 0.22, 1.0), roughness=0.78)
    mats["chair_black_fabric"] = make_simple_mat("PA_Silla_Tela_Negra", (0.022, 0.024, 0.028, 1.0), roughness=0.75)
    mats["yellow_cabinet"] = make_simple_mat("PA_Gabinete_Amarillo_Eco", (0.88, 0.66, 0.03, 1.0), roughness=0.30, metallic=0.22)
    mats["orange_upholstery"] = make_simple_mat("PA_Tapiz_Naranja_Dep1", (0.84, 0.27, 0.05, 1.0), roughness=0.58)
    mats["kraft_cardboard"] = make_simple_mat("PA_Carton_Kraft", (0.48, 0.34, 0.20, 1.0), roughness=0.78)
    # Malla galvanizada con textura procedural de trama hexagonal/romboidal metálica (foto 21_depositos_1.jpg)
    m_gm = bpy.data.materials.new("PA_Malla_Galvanizada")
    m_gm.use_nodes = True
    m_gm.use_fake_user = True
    nt_gm = m_gm.node_tree
    bsdf_gm = get_principled_bsdf(m_gm)
    bsdf_gm.inputs["Metallic"].default_value = 0.88
    bsdf_gm.inputs["Roughness"].default_value = 0.30
    tc_gm = nt_gm.nodes.new("ShaderNodeTexCoord")
    vor_gm = nt_gm.nodes.new("ShaderNodeTexVoronoi")
    vor_gm.feature = "DISTANCE_TO_EDGE"
    vor_gm.inputs["Scale"].default_value = 58.0
    vor_gm.inputs["Randomness"].default_value = 0.08
    ramp_gm = nt_gm.nodes.new("ShaderNodeValToRGB")
    ramp_gm.color_ramp.elements[0].position = 0.08
    ramp_gm.color_ramp.elements[0].color = (0.78, 0.80, 0.82, 1.0)
    ramp_gm.color_ramp.elements[1].position = 0.26
    ramp_gm.color_ramp.elements[1].color = (0.09, 0.10, 0.11, 1.0)
    bmp_gm = nt_gm.nodes.new("ShaderNodeBump")
    bmp_gm.invert = True
    bmp_gm.inputs["Strength"].default_value = 0.45
    bmp_gm.inputs["Distance"].default_value = 0.008
    nt_gm.links.new(tc_gm.outputs["Object"], vor_gm.inputs["Vector"])
    nt_gm.links.new(vor_gm.outputs["Distance"], ramp_gm.inputs["Fac"])
    nt_gm.links.new(ramp_gm.outputs["Color"], bsdf_gm.inputs["Base Color"])
    nt_gm.links.new(vor_gm.outputs["Distance"], bmp_gm.inputs["Height"])
    nt_gm.links.new(bmp_gm.outputs["Normal"], bsdf_gm.inputs["Normal"])
    mats["galv_mesh"] = m_gm
    mats["green_hose"] = make_simple_mat("PA_Manguera_Verde", (0.06, 0.34, 0.16, 1.0), roughness=0.38)
    mats["blue_hose"] = make_simple_mat("PA_Manguera_Azul", (0.09, 0.32, 0.68, 1.0), roughness=0.38)
    mats["white_abs"] = make_simple_mat("PA_ABS_Blanco", (0.94, 0.95, 0.96, 1.0), roughness=0.22)
    mats["white_paint_metal"] = make_simple_mat("PA_Reja_Hierro_Blanco", (0.93, 0.93, 0.91, 1.0), roughness=0.34, metallic=0.25)
    mats["tv_screen_black"] = make_simple_mat("PA_TV_Pantalla_Negra", (0.015, 0.016, 0.018, 1.0), roughness=0.06, metallic=0.10)
    mats["board_white_acrylic"] = make_simple_mat("PA_Pizarra_Acrilica_Blanca", (0.95, 0.96, 0.97, 1.0), roughness=0.12)
    mats["ac_beige_unit"] = make_simple_mat("PA_Consola_AC_Beige_Dep1", (0.78, 0.76, 0.70, 1.0), roughness=0.42, metallic=0.12)
    mats["trash_grey_plastic"] = make_simple_mat("PA_Papelera_Plastico_Gris", (0.46, 0.47, 0.48, 1.0), roughness=0.44)
    mats["black_paint_bucket"] = make_simple_mat("PA_Cunete_Negro", (0.04, 0.044, 0.048, 1.0), roughness=0.28)
    mats["faucet_blue"] = make_simple_mat("PA_Grifo_Agua_Fria", (0.06, 0.30, 0.78, 1.0), roughness=0.25)
    mats["faucet_red"] = make_simple_mat("PA_Grifo_Agua_Caliente", (0.76, 0.08, 0.08, 1.0), roughness=0.25)
    mats["plant_pot_clay"] = make_simple_mat("PA_Maceta_Pequena", (0.58, 0.28, 0.16, 1.0), roughness=0.65)
    mats["plant_leaf_green"] = make_simple_mat("PA_Hoja_Planta_Coord", (0.08, 0.32, 0.10, 1.0), roughness=0.45)
    mats["mint_helmet"] = make_simple_mat("PA_Casco_VerdeMenta_Alfa", (0.14, 0.72, 0.46, 1.0), roughness=0.16, metallic=0.08)
    mats["balloon_yellow"] = make_simple_mat("PA_Globo_Amarillo_Eco", (0.95, 0.78, 0.02, 1.0), roughness=0.18)
    mats["balloon_blue"] = make_simple_mat("PA_Globo_Azul_Eco", (0.03, 0.10, 0.62, 1.0), roughness=0.18)
    mats["balloon_red"] = make_simple_mat("PA_Globo_Rojo_Eco", (0.78, 0.04, 0.06, 1.0), roughness=0.18)
    mats["jef_beige_strip"] = make_simple_mat("PA_Baldosa_Beige_Jef", (0.70, 0.63, 0.46, 1.0), roughness=0.26)
    mats["dep1_ochre_patch"] = make_simple_mat("PA_Parche_Ocre_Dep1", (0.58, 0.42, 0.17, 1.0), roughness=0.26)
    _overlay_metric_grid(
        mats["dep1_ochre_patch"],
        tile_w=0.40,
        tile_h=0.40,
        mortar_size=0.0042,
        mortar_rgba=(0.45, 0.36, 0.22, 1.0),
        color2_rgba=(0.94, 0.90, 0.84, 1.0),
        bump_strength=0.05,
        bump_distance=0.002,
    )
    mats["yellow_cable"] = make_simple_mat("PA_Cable_Amarillo", (0.92, 0.74, 0.04, 1.0), roughness=0.36)
    mats["microwave_cream"] = make_simple_mat("PA_Microondas_Crema_Dep2", (0.88, 0.84, 0.74, 1.0), roughness=0.26, metallic=0.06)
    mats["cardboard_green_band"] = make_simple_mat("PA_Carton_BandaVerde", (0.20, 0.32, 0.18, 1.0), roughness=0.72)

    # Cortina azul rey profunda para ventanas Sur de Alfa, Pasillo A/B y Bravo (fotos 07, 08, 09)
    m_cblue = bpy.data.materials.new("PA_Cortina_Azul_Rey")
    m_cblue.use_nodes = True
    m_cblue.use_fake_user = True
    bsdf_cb = get_principled_bsdf(m_cblue)
    bsdf_cb.inputs["Base Color"].default_value = (0.012, 0.12, 0.56, 1.0)
    bsdf_cb.inputs["Roughness"].default_value = 0.52
    bsdf_cb.inputs["IOR"].default_value = 1.08
    if "Transmission" in bsdf_cb.inputs:
        bsdf_cb.inputs["Transmission"].default_value = 0.16
    if "Emission" in bsdf_cb.inputs:
        bsdf_cb.inputs["Emission"].default_value = (0.012, 0.14, 0.58, 1.0)
    if "Emission Strength" in bsdf_cb.inputs:
        bsdf_cb.inputs["Emission Strength"].default_value = 0.04
    mats["curtain_royal_blue"] = m_cblue

    # Policarbonato azul translúcido para botellones de agua 20L (fotos 05, 09, 21)
    m_jug = bpy.data.materials.new("PA_Botellon_Agua_Azul")
    m_jug.use_nodes = True
    m_jug.use_fake_user = True
    bsdf_jg = get_principled_bsdf(m_jug)
    bsdf_jg.inputs["Base Color"].default_value = (0.12, 0.54, 0.88, 1.0)
    bsdf_jg.inputs["Roughness"].default_value = 0.08
    bsdf_jg.inputs["IOR"].default_value = 1.38
    if "Transmission" in bsdf_jg.inputs:
        bsdf_jg.inputs["Transmission"].default_value = 0.78
    mats["water_jug_blue"] = m_jug

    # Revestimiento interior Depósitos 1 y 2: zócalo cerámico 20x20 (Z<=1.25m) +
    # verde petróleo (Y<12.85m, foto 21) o blanco mate (Y>=12.85m, foto 22)
    m_dep_wall = load_bk_material(PA_MAT_DIR / "pared_bano_blanca_2k.blend", "PA_Pared_Depositos_Interior")
    nt_dw, bsdf_dw = _find_bsdf_with_tree(m_dep_wall)
    geo_dw = nt_dw.nodes.new("ShaderNodeNewGeometry")
    sep_dw = nt_dw.nodes.new("ShaderNodeSeparateXYZ")
    gt_z_dw = nt_dw.nodes.new("ShaderNodeMath")
    gt_z_dw.operation = "GREATER_THAN"
    gt_z_dw.inputs[1].default_value = 1.25
    gt_y_dw = nt_dw.nodes.new("ShaderNodeMath")
    gt_y_dw.operation = "GREATER_THAN"
    gt_y_dw.inputs[1].default_value = 12.85
    nt_dw.links.new(geo_dw.outputs["Position"], sep_dw.inputs["Vector"])
    nt_dw.links.new(sep_dw.outputs["Z"], gt_z_dw.inputs[0])
    nt_dw.links.new(sep_dw.outputs["Y"], gt_y_dw.inputs[0])
    mix_upper_dw = nt_dw.nodes.new("ShaderNodeMixRGB")
    mix_upper_dw.blend_type = "MIX"
    mix_upper_dw.inputs["Color1"].default_value = (0.035, 0.30, 0.32, 1.0)  # Depósito 1 verde petróleo
    mix_upper_dw.inputs["Color2"].default_value = (0.93, 0.93, 0.91, 1.0)   # Depósito 2 blanco mate
    nt_dw.links.new(gt_y_dw.outputs["Value"], mix_upper_dw.inputs["Fac"])
    bc_dw = bsdf_dw.inputs["Base Color"]
    mix_bc_dw = nt_dw.nodes.new("ShaderNodeMixRGB")
    mix_bc_dw.blend_type = "MIX"
    if bc_dw.is_linked:
        src_dw = bc_dw.links[0].from_socket
        nt_dw.links.remove(bc_dw.links[0])
        nt_dw.links.new(src_dw, mix_bc_dw.inputs["Color1"])
    else:
        mix_bc_dw.inputs["Color1"].default_value = tuple(bc_dw.default_value)
    nt_dw.links.new(gt_z_dw.outputs["Value"], mix_bc_dw.inputs["Fac"])
    nt_dw.links.new(mix_upper_dw.outputs["Color"], mix_bc_dw.inputs["Color2"])
    nt_dw.links.new(mix_bc_dw.outputs["Color"], bc_dw)
    rgh_dw = bsdf_dw.inputs["Roughness"]
    mix_r_dw = nt_dw.nodes.new("ShaderNodeMixRGB")
    mix_r_dw.blend_type = "MIX"
    mix_r_dw.inputs["Color2"].default_value = (0.58, 0.58, 0.58, 1.0)
    if rgh_dw.is_linked:
        src_rdw = rgh_dw.links[0].from_socket
        nt_dw.links.remove(rgh_dw.links[0])
        nt_dw.links.new(src_rdw, mix_r_dw.inputs["Color1"])
    else:
        rv = float(rgh_dw.default_value)
        mix_r_dw.inputs["Color1"].default_value = (rv, rv, rv, 1.0)
    nt_dw.links.new(gt_z_dw.outputs["Value"], mix_r_dw.inputs["Fac"])
    nt_dw.links.new(mix_r_dw.outputs["Color"], rgh_dw)
    inv_dw = nt_dw.nodes.new("ShaderNodeMath")
    inv_dw.operation = "SUBTRACT"
    inv_dw.inputs[0].default_value = 1.0
    nt_dw.links.new(gt_z_dw.outputs["Value"], inv_dw.inputs[1])
    if bsdf_dw.inputs["Normal"].is_linked:
        n_dw = bsdf_dw.inputs["Normal"].links[0].from_node
        if "Strength" in n_dw.inputs and not n_dw.inputs["Strength"].is_linked:
            orig_s = float(n_dw.inputs["Strength"].default_value)
            mul_dw = nt_dw.nodes.new("ShaderNodeMath")
            mul_dw.operation = "MULTIPLY"
            mul_dw.inputs[1].default_value = orig_s
            nt_dw.links.new(inv_dw.outputs["Value"], mul_dw.inputs[0])
            nt_dw.links.new(mul_dw.outputs["Value"], n_dw.inputs["Strength"])
    # Atenuar también cualquier nodo Displacement (Cycles displacement_method=BUMP) a 0 por encima de Z=1.25 m
    for disp_n in [n for n in nt_dw.nodes if n.type == "DISPLACEMENT"]:
        if "Scale" in disp_n.inputs and not disp_n.inputs["Scale"].is_linked:
            orig_ds = float(disp_n.inputs["Scale"].default_value)
            mul_ds = nt_dw.nodes.new("ShaderNodeMath")
            mul_ds.operation = "MULTIPLY"
            mul_ds.inputs[1].default_value = orig_ds
            nt_dw.links.new(inv_dw.outputs["Value"], mul_ds.inputs[0])
            nt_dw.links.new(mul_ds.outputs["Value"], disp_n.inputs["Scale"])
    mats["dep_interior_wall"] = m_dep_wall

    # Vidrio arquitectónico azul celeste para el mirador curvo y ventana alta de Escalera Principal (Propuesta/27 y 28)
    m_bglass = bpy.data.materials.new("PA_Vidrio_Azul_Escalera")
    m_bglass.use_nodes = True
    m_bglass.use_fake_user = True
    bsdf_bg = get_principled_bsdf(m_bglass)
    bsdf_bg.inputs["Base Color"].default_value = (0.55, 0.85, 0.98, 1.0)
    bsdf_bg.inputs["Roughness"].default_value = 0.04
    bsdf_bg.inputs["IOR"].default_value = 1.48
    if "Transmission" in bsdf_bg.inputs:
        bsdf_bg.inputs["Transmission"].default_value = 0.88
    if "Emission" in bsdf_bg.inputs:
        bsdf_bg.inputs["Emission"].default_value = (0.35, 0.74, 0.96, 1.0)
    if "Emission Strength" in bsdf_bg.inputs:
        bsdf_bg.inputs["Emission Strength"].default_value = 0.35
    mats["glass_stair_blue"] = m_bglass

    # Cinta antideslizante negra/ámbar diagonal para peldaños de Escalera Principal (Propuesta/28 y Dossier)
    m_haz = bpy.data.materials.new("PA_Cinta_Antideslizante")
    m_haz.use_nodes = True
    m_haz.use_fake_user = True
    nt_h = m_haz.node_tree
    bsdf_h = get_principled_bsdf(m_haz)
    bsdf_h.inputs["Roughness"].default_value = 0.68
    tc_h = nt_h.nodes.new("ShaderNodeTexCoord")
    wav_h = nt_h.nodes.new("ShaderNodeTexWave")
    wav_h.wave_type = "BANDS"
    wav_h.bands_direction = "DIAGONAL"
    wav_h.wave_profile = "SAW"
    wav_h.inputs["Scale"].default_value = 3.6
    ramp_h = nt_h.nodes.new("ShaderNodeValToRGB")
    ramp_h.color_ramp.interpolation = "CONSTANT"
    ramp_h.color_ramp.elements[0].position = 0.0
    ramp_h.color_ramp.elements[0].color = (0.015, 0.015, 0.018, 1.0)
    ramp_h.color_ramp.elements[1].position = 0.58
    ramp_h.color_ramp.elements[1].color = (0.48, 0.34, 0.02, 1.0)
    nt_h.links.new(tc_h.outputs["UV"], wav_h.inputs["Vector"])
    nt_h.links.new(wav_h.outputs["Fac"], ramp_h.inputs["Fac"])
    nt_h.links.new(ramp_h.outputs["Color"], bsdf_h.inputs["Base Color"])
    mats["hazard_strip"] = m_haz

    # Desvincular todas las colecciones plantilla de la raíz de escena y marcar fake user
    tpls: dict[str, bpy.types.Collection] = {}
    for cn in REQUIRED_TEMPLATE_COLS + OPTIONAL_TEMPLATE_COLS:
        col = bpy.data.collections.get(cn)
        if col is None:
            continue
        col.use_fake_user = True
        if col.name in bpy.context.scene.collection.children:
            bpy.context.scene.collection.children.unlink(col)
        tpls[cn] = col
    if "Serv_Tpl_storage_box" not in tpls:
        tpls["Serv_Tpl_storage_box"] = tpls["Taller_Tpl_storage_box"]

    # --- Extraer PA_Tpl_Banca desde Recepcion_Banca_001_Real ---
    banca_src = bpy.data.objects.get("Recepcion_Banca_001_Real")
    if banca_src is not None:
        col_banca = bpy.data.collections.new("PA_Tpl_Banca")
        col_banca.use_fake_user = True
        # Normalizar centro XY y base Z=0 en el mesh de la banca
        pts = [banca_src.matrix_world @ v.co for v in banca_src.data.vertices]
        cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
        cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
        z0 = min(p.z for p in pts)
        sx = max(p.x for p in pts) - min(p.x for p in pts)
        sy = max(p.y for p in pts) - min(p.y for p in pts)
        bm = bmesh.new()
        bm.from_mesh(banca_src.data)
        mw = banca_src.matrix_world
        # Orientar el eje largo de la banca a lo largo de +X local
        swap_xy = sy > sx
        for v in bm.verts:
            w = mw @ v.co
            dx, dy, dz = w.x - cx, w.y - cy, w.z - z0
            v.co = Vector((dy, -dx, dz)) if swap_xy else Vector((dx, dy, dz))
        me_b = bpy.data.meshes.new("PA_Tpl_Banca_m")
        bm.to_mesh(me_b)
        bm.free()
        for m in banca_src.data.materials:
            me_b.materials.append(m)
        ob_b = bpy.data.objects.new("PA_Tpl_Banca_Obj", me_b)
        col_banca.objects.link(ob_b)
        bpy.data.objects.remove(banca_src, do_unlink=True)
        tpls["PA_Tpl_Banca"] = col_banca

    # --- Extraer PA_Tpl_Planta_Ficus desde Recepcion_Principal_Nueva ---
    col_recp = bpy.data.collections.get("Recepcion_Principal_Nueva")
    if col_recp is not None:
        col_plant = bpy.data.collections.new("PA_Tpl_Planta_Ficus")
        col_plant.use_fake_user = True
        maceta = bpy.data.objects.get("RecP_Maceta_Concreto")
        planta = bpy.data.objects.get("RecP_Planta_Ficus")
        keep_roots = [o for o in (maceta, planta) if o is not None]
        keep_all: set[bpy.types.Object] = set()
        for r in keep_roots:
            keep_all.add(r)
            keep_all.update(r.children_recursive)
        # Evaluar bbox de la maceta+planta para centrar en (0, 0, 0)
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
            tpls["PA_Tpl_Planta_Ficus"] = col_plant
        # Limpiar resto de Recepcion_Principal_Nueva
        bpy.context.scene.collection.children.unlink(col_recp)
        for o in list(col_recp.all_objects):
            if o not in keep_all:
                bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(col_recp)

    # --- Extraer PA_Tpl_Logos_IUAC_INAC desde Logos_Recepcion_3D ---
    col_logos = bpy.data.collections.get("Logos_Recepcion_3D")
    if col_logos is not None:
        bpy.context.scene.collection.children.link(col_logos)
        bpy.context.view_layer.update()
        pts = []
        for o in col_logos.all_objects:
            if o.type == "MESH" and o.data and o.data.vertices:
                pts.extend(o.matrix_world @ v.co for v in o.data.vertices)
        if pts:
            # Originalmente montados en muro oeste (X=0.145..0.192, mirando +X, Y=1.164..3.449, Z=1.712..2.369)
            x0 = min(p.x for p in pts)
            cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
            cz = 0.5 * (min(p.z for p in pts) + max(p.z for p in pts))
            # Crear Empty pivote y rotar para que en espacio local el logo esté en plano XZ mirando -Y
            piv = bpy.data.objects.new("PA_Logos_Pivot", None)
            col_logos.objects.link(piv)
            piv.location = (0.0, 0.0, 0.0)
            for o in list(col_logos.objects):
                if o is piv or o.parent is not None:
                    continue
                o.location = o.location - Vector((x0, cy, cz))
                # Intercambiar orden lateral y escalonar altura para que mirando +Y (rot_z=pi)
                # INAC quede a la izquierda y más arriba, e IUAC a la derecha y más abajo (fotos 03 y 17)
                if o.name == "Logo_INAC_Root":
                    o.location = o.location + Vector((0.0, -1.28, 0.20))
                elif o.name == "Logo_IUAC_Root":
                    o.location = o.location + Vector((0.0, 1.28, -0.10))
                o.parent = piv
            # Original mira +X (ancho en +Y, alto en +Z). Rotar -90° en Z -> mira -Y (ancho en +X, alto en +Z)
            piv.rotation_euler = (0.0, 0.0, -math.pi / 2)
        bpy.context.scene.collection.children.unlink(col_logos)
        col_logos.use_fake_user = True
        tpls["Logos_Recepcion_3D"] = col_logos

    # Oscurecer tapicería de Coord_Tpl_chair_exec a negro ejecutivo real (fotos 03 y 05)
    if "Coord_Tpl_chair_exec" in tpls:
        seen_exec_mats: set[bpy.types.Material] = set()
        for o in tpls["Coord_Tpl_chair_exec"].all_objects:
            if o.type == "MESH" and o.data:
                for m in o.data.materials:
                    if m and m not in seen_exec_mats and (m.name.startswith("Fabric") or m.name.startswith("Leather")):
                        seen_exec_mats.add(m)
                        _multiply_base_color(m, (0.018, 0.018, 0.020))

    # --- Limpiar Bano_Hombre_Nuevo si se cargó (solo nos interesan sus materiales ya cargados) ---
    col_bh = bpy.data.collections.get("Bano_Hombre_Nuevo")
    if col_bh is not None:
        for o in list(col_bh.all_objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(col_bh)

    # --- Cargar electrodomésticos de Depósito 2 desde escena_comedor.blend (Blender 3.6) ---
    if ESCENA_COMEDOR.exists():
        comedor_cols = ["Comedor_Tpl_MiniFreezer_Vert_BK", "Comedor_Tpl_Microondas_BK"]
        with bpy.data.libraries.load(str(ESCENA_COMEDOR.resolve()), link=False) as (dfc, dtc):
            dtc.collections = [c for c in comedor_cols if c in dfc.collections]
        for cn in comedor_cols:
            col_c = bpy.data.collections.get(cn)
            if col_c is not None:
                col_c.use_fake_user = True
                if col_c.name in bpy.context.scene.collection.children:
                    bpy.context.scene.collection.children.unlink(col_c)
                tpls[cn] = col_c
        # Variante crema cálida del microondas para Depósito 2 (foto 22_depositos_2.jpeg)
        if "Comedor_Tpl_Microondas_BK" in tpls:
            col_mw_cr = bpy.data.collections.new("PA_Tpl_Microondas_Crema_Dep2")
            col_mw_cr.use_fake_user = True
            for src_o in tpls["Comedor_Tpl_Microondas_BK"].all_objects:
                if src_o.type != "MESH":
                    continue
                ob_cp = src_o.copy()
                ob_cp.data = src_o.data.copy()
                ob_cp.name = f"Dep2MW_{src_o.name}"
                if src_o.name.endswith("_o01"):
                    ob_cp.data.materials.clear()
                    ob_cp.data.materials.append(mats["microwave_cream"])
                col_mw_cr.objects.link(ob_cp)
            tpls["PA_Tpl_Microondas_Crema_Dep2"] = col_mw_cr

    # --- Cargar planta en maceta real (plant_bar_1.blend) para Nicho 3 de Coordinación (foto 05) ---
    if PLANT_POT_BLEND.exists():
        before_pl = set(bpy.data.objects)
        with bpy.data.libraries.load(str(PLANT_POT_BLEND.resolve()), link=False) as (dfp, dtp):
            dtp.objects = list(dfp.objects)
        added_pl = list(set(bpy.data.objects) - before_pl)
        meshes_pl = [o for o in added_pl if o.type == "MESH" and o.data and o.data.vertices]
        if meshes_pl:
            col_pl = bpy.data.collections.new("PA_Tpl_Planta_Maceta_Peq")
            col_pl.use_fake_user = True
            for o in added_pl:
                if o.name not in bpy.context.scene.collection.objects:
                    bpy.context.scene.collection.objects.link(o)
            bpy.context.view_layer.update()
            pts_pl = [o.matrix_world @ v.co for o in meshes_pl for v in o.data.vertices]
            cx_pl = 0.5 * (min(p.x for p in pts_pl) + max(p.x for p in pts_pl))
            cy_pl = 0.5 * (min(p.y for p in pts_pl) + max(p.y for p in pts_pl))
            z0_pl = min(p.z for p in pts_pl)
            for o in added_pl:
                if o.parent is None:
                    o.location = o.location - Vector((cx_pl, cy_pl, z0_pl))
                link_only(o, col_pl)
            tpls["PA_Tpl_Planta_Maceta_Peq"] = col_pl

    # --- Cargar cuñete plástico real de 5 galones (used_bucket_v36.blend) en variantes negra y blanca (fotos 21 y 22) ---
    if USED_BUCKET_BLEND.exists():
        before_bk = set(bpy.data.objects)
        with bpy.data.libraries.load(str(USED_BUCKET_BLEND.resolve()), link=False) as (dfk, dtk):
            dtk.objects = list(dfk.objects)
        added_bk = list(set(bpy.data.objects) - before_bk)
        meshes_bk = [o for o in added_bk if o.type == "MESH" and o.data and o.data.vertices]
        if meshes_bk:
            for o in added_bk:
                if o.name not in bpy.context.scene.collection.objects:
                    bpy.context.scene.collection.objects.link(o)
            bpy.context.view_layer.update()
            pts_bk = [o.matrix_world @ v.co for o in meshes_bk for v in o.data.vertices]
            cx_bk = 0.5 * (min(p.x for p in pts_bk) + max(p.x for p in pts_bk))
            cy_bk = 0.5 * (min(p.y for p in pts_bk) + max(p.y for p in pts_bk))
            z0_bk = min(p.z for p in pts_bk)
            h_bk = max(0.01, max(p.z for p in pts_bk) - z0_bk)
            sc_bk = 0.37 / h_bk  # normalizar altura total a ~37 cm de cuñete estándar
            for vkey, bmat in (("Negro", mats["black_paint_bucket"]), ("Blanco", mats["pvc_white"])):
                col_cu = bpy.data.collections.new(f"PA_Tpl_Cunete_{vkey}")
                col_cu.use_fake_user = True
                for idx_m, src_o in enumerate(meshes_bk):
                    bm_cu = bmesh.new()
                    bm_cu.from_mesh(src_o.data)
                    mw_cu = src_o.matrix_world
                    for v in bm_cu.verts:
                        w = mw_cu @ v.co
                        v.co = Vector(((w.x - cx_bk) * sc_bk, (w.y - cy_bk) * sc_bk, (w.z - z0_bk) * sc_bk))
                    bmesh.ops.recalc_face_normals(bm_cu, faces=bm_cu.faces)
                    me_cu = bpy.data.meshes.new(f"PA_Cunete_{vkey}_{idx_m}_m")
                    bm_cu.to_mesh(me_cu)
                    bm_cu.free()
                    for p in me_cu.polygons:
                        p.use_smooth = True
                    me_cu.use_auto_smooth = True
                    me_cu.materials.append(bmat)
                    ob_cu = bpy.data.objects.new(f"PA_Cunete_{vkey}_{idx_m}", me_cu)
                    col_cu.objects.link(ob_cu)
                tpls[f"PA_Tpl_Cunete_{vkey}"] = col_cu
            for o in added_bk:
                if o.name in bpy.data.objects:
                    bpy.data.objects.remove(o, do_unlink=True)

    # --- Cargar escoba de madera (wooden_broom_v36.blend) para Depósito 1 ---
    if WOODEN_BROOM_BLEND.exists():
        before_b = set(bpy.data.objects)
        with bpy.data.libraries.load(str(WOODEN_BROOM_BLEND.resolve()), link=False) as (dfb, dtb):
            dtb.objects = list(dfb.objects)
        added_b = [o for o in set(bpy.data.objects) - before_b if o.type == "MESH"]
        if added_b:
            col_br = bpy.data.collections.new("PA_Tpl_Escoba_Madera")
            col_br.use_fake_user = True
            for o in added_b:
                bpy.context.scene.collection.objects.link(o)
            bpy.context.view_layer.update()
            pts_b = [o.matrix_world @ v.co for o in added_b for v in o.data.vertices]
            cx_b = 0.5 * (min(p.x for p in pts_b) + max(p.x for p in pts_b))
            cy_b = 0.5 * (min(p.y for p in pts_b) + max(p.y for p in pts_b))
            z0_b = min(p.z for p in pts_b)
            for o in added_b:
                o.parent = None
                o.location = o.location - Vector((cx_b, cy_b, z0_b))
                link_only(o, col_br)
            tpls["PA_Tpl_Escoba_Madera"] = col_br

    # --- Importar balón de baloncesto (basketball_png.glb) para Depósito 2 ---
    if BASKETBALL_GLB.exists():
        before_g = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(BASKETBALL_GLB.resolve()))
        added_g = list(set(bpy.data.objects) - before_g)
        meshes_g = [o for o in added_g if o.type == "MESH" and o.data and o.data.vertices]
        if meshes_g:
            col_bb = bpy.data.collections.new("PA_Tpl_Balon_Basket")
            col_bb.use_fake_user = True
            bpy.context.view_layer.update()
            pts_g = [o.matrix_world @ v.co for o in meshes_g for v in o.data.vertices]
            cx_g = 0.5 * (min(p.x for p in pts_g) + max(p.x for p in pts_g))
            cy_g = 0.5 * (min(p.y for p in pts_g) + max(p.y for p in pts_g))
            z0_g = min(p.z for p in pts_g)
            for o in added_g:
                if o.parent is None:
                    o.location = o.location - Vector((cx_g, cy_g, z0_g))
                link_only(o, col_bb)
            tpls["PA_Tpl_Balon_Basket"] = col_bb

    # --- Cargador normalizado de modelos 3D reales de BlenderKit (.blend / _png.glb) ---
    def _enforce_pbr_colorspaces(obj_list: list[bpy.types.Object]) -> None:
        seen_m: set[bpy.types.Material] = set()
        for ob in obj_list:
            if ob.type != "MESH" or not ob.data:
                continue
            for m in ob.data.materials:
                if not m or not m.use_nodes or m in seen_m:
                    continue
                seen_m.add(m)
                nt = m.node_tree
                bsdfs = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"]
                if not bsdfs:
                    continue
                bsdf = bsdfs[0]
                for lk in nt.links:
                    if lk.from_node.type != "TEX_IMAGE" or not lk.from_node.image:
                        continue
                    img = lk.from_node.image
                    # Recorrer hacia adelante si pasa por NormalMap/ColorRamp/Mix
                    dst_n = lk.to_node
                    dst_s = lk.to_socket.name
                    if dst_n.type == "NORMAL_MAP" or dst_s in ("Roughness", "Metallic", "Normal", "Height", "Specular", "Alpha"):
                        try:
                            img.colorspace_settings.name = "Non-Color"
                        except Exception:
                            pass
                    elif dst_n == bsdf and dst_s == "Base Color":
                        try:
                            img.colorspace_settings.name = "sRGB"
                        except Exception:
                            pass

    def _load_bk_model_as_template(
        tpl_name: str,
        filepath: Path,
        rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
        scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
        target_dims: tuple[float | None, float | None, float | None] | None = None,
        anchor: str = "floor_center",  # "floor_center" | "wall_back"
        include_names: set[str] | None = None,
        exclude_names: set[str] | None = None,
        mat_overrides: dict[str, bpy.types.Material] | None = None,
        override_all_mat: bpy.types.Material | None = None,
        tint_all_rgb: tuple[float, float, float] | None = None,
        pre_shift_by_name: dict[str, tuple[float, float, float]] | None = None,
        mirror_replace: tuple[str, str] | None = None,  # (src_name, dst_to_replace_name) mirror X
    ) -> bpy.types.Collection | None:
        if not filepath.exists():
            return None
        before_objs = set(bpy.data.objects)
        if filepath.suffix.lower() == ".blend":
            with bpy.data.libraries.load(str(filepath.resolve()), link=False) as (dfb, dtb):
                dtb.objects = list(dfb.objects)
            added = list(set(bpy.data.objects) - before_objs)
            for o in added:
                if o.name not in bpy.context.scene.collection.objects:
                    bpy.context.scene.collection.objects.link(o)
        else:
            bpy.ops.import_scene.gltf(filepath=str(filepath.resolve()))
            added = list(set(bpy.data.objects) - before_objs)
        bpy.context.view_layer.update()

        meshes = []
        for o in added:
            if o.type != "MESH" or not o.data or not o.data.vertices:
                continue
            if include_names is not None and o.name not in include_names:
                continue
            if exclude_names is not None and o.name in exclude_names:
                continue
            if mirror_replace and o.name == mirror_replace[1]:
                continue
            meshes.append(o)

        if not meshes:
            for o in added:
                if o.name in bpy.data.objects:
                    bpy.data.objects.remove(o, do_unlink=True)
            return None

        # Matriz de rotación + pre-transformación a espacio mundo horneado
        m_rot = Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        baked_entries: list[tuple[bpy.types.Object, bpy.types.Mesh]] = []
        all_pts: list[Vector] = []
        col_tpl = bpy.data.collections.new(tpl_name)
        col_tpl.use_fake_user = True

        def _bake_one(src_o: bpy.types.Object, suffix: str, extra_xform: Matrix | None = None) -> None:
            me_cp = src_o.data.copy()
            me_cp.name = f"{tpl_name}_{src_o.name}{suffix}_m"
            mw = src_o.matrix_world.copy()
            if pre_shift_by_name and src_o.name in pre_shift_by_name:
                mw = Matrix.Translation(Vector(pre_shift_by_name[src_o.name])) @ mw
            xf = m_rot @ mw
            if extra_xform is not None:
                xf = extra_xform @ xf
            me_cp.transform(xf)
            if xf.determinant() < 0:
                bm_fix = bmesh.new()
                bm_fix.from_mesh(me_cp)
                bmesh.ops.recalc_face_normals(bm_fix, faces=bm_fix.faces)
                bm_fix.to_mesh(me_cp)
                bm_fix.free()
            me_cp.update()
            if override_all_mat is not None:
                me_cp.materials.clear()
                me_cp.materials.append(override_all_mat)
            elif mat_overrides:
                for mi, m in enumerate(me_cp.materials):
                    if m and m.name in mat_overrides:
                        me_cp.materials[mi] = mat_overrides[m.name]
            if tint_all_rgb is not None:
                for mi, m in enumerate(me_cp.materials):
                    if m:
                        m_cp = m.copy()
                        _multiply_base_color(m_cp, tint_all_rgb)
                        me_cp.materials[mi] = m_cp
            if hasattr(me_cp, "use_auto_smooth"):
                me_cp.use_auto_smooth = True
            ob_new = bpy.data.objects.new(f"{tpl_name}_{src_o.name}{suffix}", me_cp)
            col_tpl.objects.link(ob_new)
            baked_entries.append((ob_new, me_cp))
            all_pts.extend(v.co.copy() for v in me_cp.vertices)

        for o in meshes:
            _bake_one(o, "")
            if mirror_replace and o.name == mirror_replace[0]:
                # Duplicar puerta cerrada reflejada en X para reemplazar puerta entreabierta
                _bake_one(o, "_MirX", extra_xform=Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0)))

        # Eliminar objetos originales importados
        for o in added:
            if o.name in bpy.data.objects:
                bpy.data.objects.remove(o, do_unlink=True)

        if not all_pts:
            return None

        x1, x2 = min(p.x for p in all_pts), max(p.x for p in all_pts)
        y1, y2 = min(p.y for p in all_pts), max(p.y for p in all_pts)
        z1, z2 = min(p.z for p in all_pts), max(p.z for p in all_pts)
        dx = max(1e-5, x2 - x1)
        dy = max(1e-5, y2 - y1)
        dz = max(1e-5, z2 - z1)

        sx, sy, sz = scale
        if target_dims is not None:
            tx, ty, tz = target_dims
            if tx is not None:
                sx = tx / dx
            if ty is not None:
                sy = ty / dy
            if tz is not None:
                sz = tz / dz

        cx = 0.5 * (x1 + x2)
        cy = y1 if anchor == "wall_back" else 0.5 * (y1 + y2)
        cz = 0.5 * (z1 + z2) if anchor == "wall_back" else z1

        m_norm = Matrix.Diagonal((sx, sy, sz, 1.0)) @ Matrix.Translation(Vector((-cx, -cy, -cz)))
        for ob_n, me_n in baked_entries:
            me_n.transform(m_norm)
            me_n.update()

        _enforce_pbr_colorspaces([ob_n for ob_n, _ in baked_entries])
        tpls[tpl_name] = col_tpl
        return col_tpl

    # 1) Aire Acondicionado Split Midea real (7 unidades en Planta Alta) — respaldo Y=0, frente +Y, Z centrado
    _load_bk_model_as_template(
        "PA_Tpl_Split_AC",
        PA_MODELS_DIR / "split_ac_midea.blend",
        rot_euler=(math.pi / 2, 0.0, math.pi),
        scale=(1.02, 1.02, 1.02),
        anchor="wall_back",
    )

    # 2) Unidad condensadora / consola A/C real de BlenderKit para Depósito 1
    _load_bk_model_as_template(
        "PA_Tpl_Outdoor_AC_BK",
        PA_MODELS_DIR / "outdoor_ac_unit.blend",
        rot_euler=(math.pi / 2, 0.0, math.pi),
        scale=(0.86, 0.86, 0.86),
        anchor="floor_center",
        exclude_names={"Plane.001"},
    )

    # 3) Televisor LED 48" de pared real de BlenderKit para Aula Alfa — respaldo Y=0, pantalla +Y
    _load_bk_model_as_template(
        "PA_Tpl_TV_Wall_BK",
        PA_MODELS_DIR / "wall_tv_led.blend",
        rot_euler=(math.pi / 2, 0.0, math.pi),
        scale=(0.75, 0.75, 0.75),
        anchor="wall_back",
    )

    # 4) Dispensador de agua real de BlenderKit (17.541 verts) + pedestal blanco inferior (altura total 1.32 m)
    col_disp_bk = _load_bk_model_as_template(
        "PA_Tpl_Dispensador_Agua",
        PA_MODELS_DIR / "water_cooler_bk.blend",
        rot_euler=(0.0, 0.0, math.pi),
        scale=(1.0, 1.0, 1.0),
        anchor="floor_center",
    )
    if col_disp_bk is not None:
        m_lift = Matrix.Translation(Vector((0.0, 0.0, 0.52)))
        for ob_d in list(col_disp_bk.objects):
            if ob_d.type == "MESH" and ob_d.data:
                ob_d.data.transform(m_lift)
                ob_d.data.update()
        create_box("DispBK_Pedestal", -0.157, -0.185, 0.0, 0.157, 0.185, 0.524, mats["white_abs"], col_disp_bk)
        create_box("DispBK_Puerta", -0.142, 0.182, 0.04, 0.142, 0.190, 0.48, mats["pvc_white"], col_disp_bk)

    # 5) Cámara CCTV IP Hikvision real de BlenderKit montada horizontalmente a muro (respaldo Y=0, lente +Y)
    _load_bk_model_as_template(
        "PA_Tpl_CCTV_BK",
        PA_MODELS_DIR / "cctv_camera_png.glb",
        rot_euler=(math.pi / 2, 0.0, math.pi),
        scale=(1.25, 1.25, 1.25),
        anchor="wall_back",
    )

    # 6) Locker metálico doble real de BlenderKit (con ambas puertas cerradas ordenadamente) para Coordinación NE
    _load_bk_model_as_template(
        "PA_Tpl_Locker_BK",
        PA_MODELS_DIR / "locker_cabinet_png.glb",
        rot_euler=(0.0, 0.0, math.pi),
        target_dims=(0.90, 0.48, 1.88),
        anchor="floor_center",
        override_all_mat=mats["cabinet_grey_light"],
        mirror_replace=("Куб.012", "Куб.013"),
    )

    # 7) Gabinete bajo de oficina real de BlenderKit para impresora en Coordinación
    _load_bk_model_as_template(
        "PA_Tpl_Cabinet_Low_BK",
        PA_MODELS_DIR / "office_cabinet_low_png.glb",
        rot_euler=(0.0, 0.0, 0.0),
        target_dims=(0.84, 0.44, 1.00),
        anchor="floor_center",
        override_all_mat=mats["cabinet_grey_med"],
    )

    # 8) Silla giratoria azul cobalto real de BlenderKit (malla "Chair" de office-desk-chair_2K)
    chair_bk_dir = MODELS_ROOT / "office-desk-chai_e10dd1ba-6268-46dd-bce0-150a9c30ead3"
    chair_bk_files = list(chair_bk_dir.glob("*.blend")) if chair_bk_dir.exists() else []
    if chair_bk_files:
        _load_bk_model_as_template(
            "PA_Tpl_Silla_Giratoria_Azul",
            chair_bk_files[0],
            rot_euler=(0.0, 0.0, 0.0),
            scale=(0.92, 0.92, 0.92),
            anchor="floor_center",
            include_names={"Chair"},
            mat_overrides={"Seat_Fabric": mats["chair_blue_fabric"]},
        )

    # 9) Laptop 14" aluminio real de BlenderKit para Coordinación (chasis aluminio plateado neutro)
    laptop_bk_dir = MODELS_ROOT / "laptop-14-inches_b859d115-d541-4337-9a15-177ae38fb95a"
    laptop_bk_files = list(laptop_bk_dir.glob("*.blend")) if laptop_bk_dir.exists() else []
    if laptop_bk_files:
        _load_bk_model_as_template(
            "PA_Tpl_Laptop_14",
            laptop_bk_files[0],
            rot_euler=(0.0, 0.0, 0.0),
            scale=(1.0, 1.0, 1.0),
            anchor="floor_center",
            mat_overrides={"Laptop14_mat.001": mats["alu_silver"]},
        )

    # 10) Assets locales BlenderKit del proyecto para oficinas, aulas y depósitos ordenados
    _load_bk_model_as_template("PA_Tpl_Papelera_BK", MODELS_ROOT / "coordinacion" / "trash_bin_office.blend", anchor="floor_center")
    _load_bk_model_as_template("PA_Tpl_Libros_BK", MODELS_ROOT / "coordinacion" / "books_set_blend.blend", scale=(0.76, 0.76, 0.76), anchor="floor_center")
    _load_bk_model_as_template("PA_Tpl_Carpetas_BK", MODELS_ROOT / "coordinacion" / "folder_documents_png.glb", anchor="floor_center")
    _load_bk_model_as_template("PA_Tpl_BandejaDoc_BK", MODELS_ROOT / "coordinacion" / "doc_tray_mesh_png.glb", anchor="floor_center")
    _load_bk_model_as_template("PA_Tpl_Lapicero_BK", MODELS_ROOT / "coordinacion" / "pencil_cup_png.glb", anchor="floor_center")
    _load_bk_model_as_template(
        "PA_Tpl_Archivero_Alto_BK",
        MODELS_ROOT / "coordinacion" / "filing_cabinet_tall.blend",
        rot_euler=(0.0, 0.0, math.pi),
        anchor="floor_center",
        override_all_mat=mats["cabinet_grey_med"],
        pre_shift_by_name={"Drawer_Green": (0.0, 0.255, 0.0)},
    )
    _load_bk_model_as_template(
        "PA_Tpl_Meson_Taller_BK",
        MODELS_ROOT / "taller_aeronautico" / "metal_workbench_table_v36.blend",
        scale=(1.0, 0.88, 1.0),
        anchor="floor_center",
    )
    _load_bk_model_as_template("PA_Tpl_Estante_Metal_BK", MODELS_ROOT / "taller_aeronautico" / "metal_shelf_v36.blend", anchor="floor_center")
    _load_bk_model_as_template("PA_Tpl_Estante_Madera_BK", MODELS_ROOT / "comedor" / "shelving_unit_v36.blend", anchor="floor_center")
    _load_bk_model_as_template("PA_Tpl_Caja_Almacen_BK", MODELS_ROOT / "taller_aeronautico" / "storage_box.blend", scale=(0.66, 0.66, 0.66), anchor="floor_center")
    _load_bk_model_as_template("PA_Tpl_Cesta_Plastica_BK", MODELS_ROOT / "taller_aeronautico" / "plastic_crate_v36.blend", anchor="floor_center")
    _load_bk_model_as_template("PA_Tpl_Escalera_BK", MODELS_ROOT / "cuarto_servicio" / "step_ladder_v36.blend", anchor="floor_center")

    # Habilitar auto_smooth en mallas de plantillas para evitar avisos de WeightedNormal
    for tc in tpls.values():
        for o in tc.all_objects:
            if o.type == "MESH" and o.data and hasattr(o.data, "use_auto_smooth"):
                o.data.use_auto_smooth = True

    return mats, tpls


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
        "_PA_Tpl_Door_Leaf",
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
            f"_PA_Tpl_Latch_{lname[:10]}",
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
            f"_PA_Tpl_Hinge_{hname}",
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
    include_latch: bool = True,
) -> None:
    u_n = Vector((dir_u.x, dir_u.y, 0.0)).normalized()
    v_n = Vector((-u_n.y, u_n.x, 0.0))
    basis = Matrix((
        (u_n.x, v_n.x, 0.0, hinge_pt.x),
        (u_n.y, v_n.y, 0.0, hinge_pt.y),
        (0.0,   0.0,   1.0, z0),
        (0.0,   0.0,   0.0, 1.0),
    ))

    # Hoja principal escalada a (leaf_w, 1.0, leaf_h) con UVs métricas 1:1 para mármol/madera
    me_leaf = door_tpl["leaf"].copy()
    me_leaf.materials.clear()
    me_leaf.materials.append(leaf_mat)
    uv_layer = me_leaf.uv_layers.active or me_leaf.uv_layers.new(name="UVMap")
    for poly in me_leaf.polygons:
        pn = poly.normal
        for li in poly.loop_indices:
            co = me_leaf.vertices[me_leaf.loops[li].vertex_index].co
            if abs(pn.y) >= 0.5:
                uv_layer.data[li].uv = (co.x * leaf_w, co.z * leaf_h)
            elif abs(pn.x) >= 0.5:
                uv_layer.data[li].uv = (co.y, co.z * leaf_h)
            else:
                uv_layer.data[li].uv = (co.x * leaf_w, co.y)
    me_leaf.update()
    ob_leaf = bpy.data.objects.new(f"{name}_Hoja", me_leaf)
    ob_leaf.matrix_world = basis @ Matrix.Diagonal((leaf_w, 1.0, leaf_h, 1.0))
    link_only(ob_leaf, col)

    # Manilla + cerradura en escala 1:1 en el borde del pestillo (u = leaf_w, z = 1.00)
    if include_latch:
        m_latch = basis @ Matrix.Translation((leaf_w, 0.0, min(1.00, leaf_h * 0.48)))
        for idx, me_l in enumerate(door_tpl["latch"]):
            ob_l = bpy.data.objects.new(f"{name}_Herraje_{idx}", me_l)
            ob_l.matrix_world = m_latch
            link_only(ob_l, col)

    # 3 bisagras en el eje de bisagra (u = 0)
    for idx, (z_frac, me_h) in enumerate(door_tpl["hinges"]):
        ob_h = bpy.data.objects.new(f"{name}_Bisagra_{idx}", me_h)
        ob_h.matrix_world = basis @ Matrix.Translation((0.0, 0.0, z_frac * leaf_h))
        link_only(ob_h, col)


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
    uv_tile: float | None = None,
    uv_tile_v: float | None = None,
    z_uv_origin: float = 0.0,
) -> bpy.types.Object:
    """Crea una caja alineada a los ejes locales (u_vec, v_vec, +Z) en el rango [s1,s2] x [v1,v2] x [z1,z2]."""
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

    if uv_tile is not None:
        bpy.context.view_layer.update()
        assign_box_metric_uvs(obj, tile_u=uv_tile, tile_v=uv_tile_v, z_origin=z_uv_origin)
    return obj


def build_walls_doors_windows_baseboards(
    spec: dict[str, Any],
    mats: dict[str, bpy.types.Material],
    door_tpl: dict[str, Any],
    col_walls: bpy.types.Collection,
    col_doors: bpy.types.Collection,
    col_windows: bpy.types.Collection,
    col_rodapies: bpy.types.Collection,
) -> None:
    m_white = mats["Pared_Pintura_Blanca_Cepillada"]
    m_bitono = mats["pared_pasillo_bitono"]
    m_tabique = mats["tabique_crema"]
    m_fachada = mats["fachada_azul_bk"]
    m_bath = mats["pared_bano_blanca"]
    m_dep_wall = mats["dep_interior_wall"]
    m_rod_red = mats["rodapie_rojo_charlie"]
    m_marmol = mats["puerta_marmol"]
    m_black = mats["RecP_Metal_Negro_Mate"]
    m_frame_wood = mats["Puerta_BK_Madera_2K"]
    m_frame_dark_wood = mats["puerta_dark_wood"]
    m_frame_alu = mats["Puerta_BK_Marco_Aluminio_Negro"]
    m_alu_silver = mats["alu_silver"]
    m_glass_clear = mats["Puerta_BK_Vidrio_Claro"]
    m_glass_frost = mats["Puerta_BK_Vidrio_Esmerilado"]

    door_mat_map = {
        "wood": mats["Puerta_BK_Madera_2K"],
        "white": mats["Puerta_BK_Blanca_Satinada"],
        "dark": mats["Puerta_BK_Grafito_Mate"],
        "closed_white": mats["Puerta_BK_Blanca_Satinada"],
        "closed_dark": mats["Puerta_BK_Grafito_Mate"],
        "marble": mats["puerta_marmol"],
        "grey_satin": mats["puerta_grey_satin"],
        "cream": mats["puerta_cream"],
        "slate_blue": mats["puerta_slate_blue"],
        "dark_wood": mats["puerta_dark_wood"],
        "eco_biface": mats["puerta_dark_wood"],
    }

    # Emitir primero muros verticales y luego horizontales, recortando solapamientos AABB en 2D (eje x Z)
    # para eliminar Z-fighting en esquinas sin generar rendijas cuando un muro bajo cruza uno alto.
    emitted_aabbs: list[tuple[float, float, float, float, float, float]] = []

    def subtract_rect_2d(
        rects: list[tuple[float, float, float, float]],
        ca1: float,
        ca2: float,
        cz1: float,
        cz2: float,
    ) -> list[tuple[float, float, float, float]]:
        eps = 1e-4
        out: list[tuple[float, float, float, float]] = []
        for a1, a2, r_z1, r_z2 in rects:
            if ca2 <= a1 + eps or ca1 >= a2 - eps or cz2 <= r_z1 + eps or cz1 >= r_z2 - eps:
                out.append((a1, a2, r_z1, r_z2))
                continue
            if a1 < ca1 - eps:
                out.append((a1, ca1, r_z1, r_z2))
            if a2 > ca2 + eps:
                out.append((ca2, a2, r_z1, r_z2))
            ma1 = max(a1, ca1)
            ma2 = min(a2, ca2)
            if ma2 - ma1 > eps:
                if r_z1 < cz1 - eps:
                    out.append((ma1, ma2, r_z1, cz1))
                if r_z2 > cz2 + eps:
                    out.append((ma1, ma2, cz2, r_z2))
        return out

    ordered_walls = sorted(
        spec["walls"],
        key=lambda wd: 0 if abs(wd["x2"] - wd["x1"]) < 1e-4 else 1,
    )

    for wdef in ordered_walls:
        wid = wdef["id"]
        p1 = Vector((wdef["x1"], wdef["y1"], 0.0))
        p2 = Vector((wdef["x2"], wdef["y2"], 0.0))
        diff = p2 - p1
        length = diff.length
        assert length > 1e-4, f"Muro degenerado {wid}"
        u = diff.normalized()
        v = Vector((-u.y, u.x, 0.0))  # normal izquierda (+90°)
        half_t = 0.5 * wdef["t"]
        zb = wdef["z_base"]
        zt = zb + wdef["h"]
        is_vert = abs(u.x) < 1e-4

        wall_mat_key = wdef["mat"]
        if wall_mat_key == "tabique_crema":
            w_mat = m_tabique
            uv_t = TILE_WALL
            uv_tv = TILE_WALL
        elif wall_mat_key == "tabique_madera":
            w_mat = m_frame_wood
            uv_t = 1.15
            uv_tv = 1.15
        else:
            w_mat = m_white
            uv_t = TILE_WALL
            uv_tv = TILE_WALL
        ext_side = wdef.get("ext_side") if wdef.get("is_exterior", False) else None
        corridor_side = wdef.get("corridor_side")

        openings = sorted(wdef["openings"], key=lambda o: o["s1"])

        def emit_wall_piece(sub: str, s1: float, s2: float, z1: float, z2: float) -> None:
            if (s2 - s1) < 1e-3 or (z2 - z1) < 1e-3:
                return
            # Recortar en 2D (longitud x altura) contra cualquier AABB de muro ya emitido (cero Z-fighting y cero rendijas)
            if is_vert:
                tx1, tx2 = p1.x - half_t, p1.x + half_t
                a1 = p1.y + u.y * s1
                a2 = p1.y + u.y * s2
                rects = [(min(a1, a2), max(a1, a2), z1, z2)]
                for ex1, ey1, ez1, ex2, ey2, ez2 in emitted_aabbs:
                    if min(tx2, ex2) - max(tx1, ex1) > 1e-4:
                        rects = subtract_rect_2d(rects, ey1, ey2, ez1, ez2)
            else:
                ty1, ty2 = p1.y - half_t, p1.y + half_t
                a1 = p1.x + u.x * s1
                a2 = p1.x + u.x * s2
                rects = [(min(a1, a2), max(a1, a2), z1, z2)]
                for ex1, ey1, ez1, ex2, ey2, ez2 in emitted_aabbs:
                    if min(ty2, ey2) - max(ty1, ey1) > 1e-4:
                        rects = subtract_rect_2d(rects, ex1, ex2, ez1, ez2)

            for seg_i, (lo, hi, rz1, rz2) in enumerate(rects):
                if (hi - lo) < 2e-3 or (rz2 - rz1) < 2e-3:
                    continue
                if is_vert:
                    ss1 = (lo - p1.y) / u.y
                    ss2 = (hi - p1.y) / u.y
                    if ss1 > ss2:
                        ss1, ss2 = ss2, ss1
                    aabb = (p1.x - half_t, lo, rz1, p1.x + half_t, hi, rz2)
                else:
                    ss1 = (lo - p1.x) / u.x
                    ss2 = (hi - p1.x) / u.x
                    if ss1 > ss2:
                        ss1, ss2 = ss2, ss1
                    aabb = (lo, p1.y - half_t, rz1, hi, p1.y + half_t, rz2)
                emitted_aabbs.append(aabb)
                seg_name = f"{wid}_{sub}" if seg_i == 0 else f"{wid}_{sub}_{seg_i}"
                ob = create_oriented_box(
                    seg_name, p1, u, v, ss1, ss2, -half_t, half_t, rz1, rz2,
                    w_mat, col_walls, uv_tile=uv_t, uv_tile_v=uv_tv, z_uv_origin=zb,
                )
                # Pintar por cara según rol real (interior baño, pasillo bitono, fachada azul exterior)
                # Muro Este del Baño queda en pintura blanca lisa arriba + zócalo marmoleado gris/dorado abajo (foto 20)
                bath_face_check = {
                    "w_bano_norte": lambda nw: nw.y < -0.9,
                    "w_bano_sur":   lambda nw: nw.y > 0.9,
                    "w_bano_oeste": lambda nw: nw.x > 0.9,
                }.get(wid)
                dep_face_check = {
                    "w_desc1_norte": lambda nw: nw.y > 0.9,
                    "w_dep_oeste":   lambda nw: nw.x > 0.9,
                    "w_dep_este":    lambda nw: nw.x < -0.9,
                    "w_dep_div":     lambda nw: abs(nw.y) > 0.9,
                    "w_dep_norte":   lambda nw: nw.y < -0.9,
                    "w_dep_norte_e": lambda nw: nw.y < -0.9,
                }.get(wid)

                if bath_face_check is not None or dep_face_check is not None or corridor_side is not None or ext_side is not None:
                    me = ob.data
                    n3 = ob.matrix_world.to_3x3()
                    uv_layer = me.uv_layers.active
                    slot_cache: dict[str, int] = {}

                    def _slot(mat_ref: bpy.types.Material) -> int:
                        if mat_ref.name not in slot_cache:
                            me.materials.append(mat_ref)
                            slot_cache[mat_ref.name] = len(me.materials) - 1
                        return slot_cache[mat_ref.name]

                    for poly in me.polygons:
                        nw = (n3 @ poly.normal).normalized()
                        dot_v = nw.dot(v)
                        dot_u = nw.dot(u)
                        s_poly = ((ob.matrix_world @ poly.center) - p1).dot(u)
                        use_y = abs(nw.x) > 0.5
                        if bath_face_check is not None and bath_face_check(nw):
                            poly.material_index = _slot(m_bath)
                            for li in poly.loop_indices:
                                wco = ob.matrix_world @ me.vertices[me.loops[li].vertex_index].co
                                uv_layer.data[li].uv = ((wco.y if use_y else wco.x) / TILE_BATH, (wco.z - zb) / TILE_BATH)
                        elif dep_face_check is not None and dep_face_check(nw):
                            poly.material_index = _slot(m_dep_wall)
                            for li in poly.loop_indices:
                                wco = ob.matrix_world @ me.vertices[me.loops[li].vertex_index].co
                                uv_layer.data[li].uv = ((wco.y if use_y else wco.x) / TILE_BATH, (wco.z - zb) / TILE_BATH)
                        elif ext_side is not None and (
                            (ext_side == "left" and dot_v > 0.85)
                            or (ext_side == "right" and dot_v < -0.85)
                            or (abs(dot_u) > 0.85 and (s_poly <= 0.02 or s_poly >= length - 0.02))
                        ):
                            poly.material_index = _slot(m_fachada)
                            for li in poly.loop_indices:
                                wco = ob.matrix_world @ me.vertices[me.loops[li].vertex_index].co
                                uv_layer.data[li].uv = ((wco.y if use_y else wco.x) / 1.20, (wco.z - zb) / 1.20)
                        elif corridor_side is not None and (
                            (corridor_side == "both" and abs(dot_v) > 0.85)
                            or (corridor_side == "left" and dot_v > 0.85)
                            or (corridor_side == "right" and dot_v < -0.85)
                        ):
                            poly.material_index = _slot(m_bitono)
                            for li in poly.loop_indices:
                                wco = ob.matrix_world @ me.vertices[me.loops[li].vertex_index].co
                                uv_layer.data[li].uv = ((wco.y if use_y else wco.x) / TILE_WALL, (wco.z - zb) / TILE_WALL)
                    me.update()

        def emit_rodapie(sub: str, s1: float, s2: float) -> None:
            if (s2 - s1) < 0.04 or zb > 0.05:
                return
            rod_h = 0.09
            rod_t = 0.006
            eps = 0.0005
            mat_l = m_rod_red if wid in ("w_charlie_este", "w_charlie_sur_p2", "w_charlie_sur_e") else m_black
            mat_r = m_rod_red if wid in ("w_charlie_norte", "w_charlie_oeste") else m_black
            if wdef.get("rodapie_left", False):
                create_oriented_box(
                    f"Rod_{wid}_{sub}_L", p1, u, v, s1, s2, half_t + eps, half_t + eps + rod_t,
                    0.0, rod_h, mat_l, col_rodapies,
                )
            if wdef.get("rodapie_right", False):
                create_oriented_box(
                    f"Rod_{wid}_{sub}_R", p1, u, v, s1, s2, -half_t - eps - rod_t, -half_t - eps,
                    0.0, rod_h, mat_r, col_rodapies,
                )

        # Agrupar aberturas que comparten el mismo rango horizontal [s1, s2] (ej. puerta + montante con persiana)
        openings_sorted = sorted(wdef["openings"], key=lambda o: (round(o["s1"], 4), o["z1"]))
        op_columns: list[tuple[float, float, list[dict[str, Any]]]] = []
        for op in openings_sorted:
            if (
                op_columns
                and abs(op["s1"] - op_columns[-1][0]) < 1e-3
                and abs(op["s2"] - op_columns[-1][1]) < 1e-3
            ):
                op_columns[-1][2].append(op)
            else:
                op_columns.append((op["s1"], op["s2"], [op]))

        cur_s = 0.0
        global_op_idx = 0
        for col_idx, (col_s1, col_s2, col_ops) in enumerate(op_columns):
            # Tramo sólido previo
            if col_s1 > cur_s + 1e-4:
                emit_wall_piece(f"p{col_idx}", cur_s, col_s1, zb, zt)
                emit_rodapie(f"p{col_idx}", cur_s, col_s1)

            # Franjas sólidas verticales entre aberturas apiladas (antepecho, dintel intermedio, cabezal superior)
            cur_z = zb
            for k_z, op_z in enumerate(col_ops):
                if op_z["z1"] > cur_z + 1e-4:
                    emit_wall_piece(f"vband_{col_idx}_{k_z}", col_s1, col_s2, cur_z, op_z["z1"])
                    if cur_z <= zb + 1e-4:
                        emit_rodapie(f"sill_{col_idx}_{k_z}", col_s1, col_s2)
                cur_z = max(cur_z, op_z["z2"])
            if cur_z < zt - 1e-4:
                emit_wall_piece(f"lint_{col_idx}", col_s1, col_s2, cur_z, zt)

            # Construir Carpintería para cada abertura en la columna
            for op in col_ops:
                idx = global_op_idx
                global_op_idx += 1
                s1, s2 = op["s1"], op["s2"]
                z1, z2 = op["z1"], op["z2"]

                if op["type"] in ("door", "double_door"):
                    kind_s = str(op["kind"])
                    lbl_s = str(op.get("label", ""))
                    if kind_s == "cream" or wall_mat_key == "tabique_crema" or lbl_s == "CerradaTorreN":
                        frame_mat = m_alu_silver
                    elif kind_s == "dark_wood":
                        frame_mat = m_frame_dark_wood
                    elif kind_s == "wood":
                        frame_mat = m_frame_wood
                    else:
                        frame_mat = m_frame_alu
                    leaf_mat = door_mat_map[kind_s]
                    jt = 0.040  # espesor jamba/cabezal
                    fw_ext = half_t + 0.008  # sobresale 8 mm del muro sin Z-fighting
                    # Jamba izquierda (s1..s1+jt), jamba derecha (s2-jt..s2), cabezal (z2-jt..z2) sin solaparse
                    create_oriented_box(f"Marco_{wid}_{idx}_J1", p1, u, v, s1, s1 + jt, -fw_ext, fw_ext, z1, z2 - jt, frame_mat, col_doors)
                    create_oriented_box(f"Marco_{wid}_{idx}_J2", p1, u, v, s2 - jt, s2, -fw_ext, fw_ext, z1, z2 - jt, frame_mat, col_doors)
                    create_oriented_box(f"Marco_{wid}_{idx}_Top", p1, u, v, s1, s2, -fw_ext, fw_ext, z2 - jt, z2, frame_mat, col_doors)

                    clear_s1 = s1 + jt + 0.003
                    clear_s2 = s2 - jt - 0.003
                    clear_h = (z2 - jt) - z1 - 0.005

                    if op["type"] == "door":
                        leaf_w = clear_s2 - clear_s1
                        ang = math.radians(op["open_angle"])
                        sgn = op["swing_sign"]
                        if op["hinge"] == "start":
                            hinge_pt = p1 + u * clear_s1
                            dir_u = u * math.cos(ang) + v * (sgn * math.sin(ang))
                        else:
                            hinge_pt = p1 + u * clear_s2
                            dir_u = (-u) * math.cos(ang) + v * (sgn * math.sin(ang))
                        spawn_bk_door_leaf(
                            f"Puerta_{wid}_{op.get('label', idx)}",
                            hinge_pt, z1 + 0.004, leaf_w, clear_h, dir_u, leaf_mat, door_tpl, col_doors,
                        )
                        # Cartel institucional laminado adherido sobre la hoja de la puerta (fotos 04, 06, 09, 10, 12, 16)
                        door_sign_cfg = {
                            "Coord": ("cartel_puerta_coord.png", -1.0),
                            "AccesoAB": ("cartel_puerta_ab.png", 1.0),
                            "Alfa": ("cartel_puerta_alfa.png", 1.0),
                            "Bravo": ("cartel_puerta_bravo.png", 1.0),
                            "Charlie": ("cartel_puerta_charlie.png", -1.0),
                            "Delta": ("cartel_puerta_delta.png", 1.0),
                            "CerradaTorreN": ("cartel_puerta_restringido.png", -1.0),
                        }.get(lbl_s)
                        if door_sign_cfg is not None:
                            sgn_file, face_sgn = door_sign_cfg
                            sgn_path = TEX_GRAFICA_PA / sgn_file
                            if sgn_path.exists():
                                du_s = Vector((dir_u.x, dir_u.y, 0.0)).normalized()
                                dv_s = Vector((-du_s.y, du_s.x, 0.0))
                                ctr_s = hinge_pt + du_s * (0.5 * leaf_w) + dv_s * (face_sgn * 0.023) + Vector((0.0, 0.0, z1 + 1.54))
                                build_graphic_board(
                                    f"CartelPuerta_{lbl_s}",
                                    sgn_path,
                                    (ctr_s.x, ctr_s.y, ctr_s.z),
                                    (dv_s.x * face_sgn, dv_s.y * face_sgn),
                                    0.26,
                                    0.185,
                                    col_doors,
                                    thick=0.003,
                                    roughness=0.22,
                                )
                        # Rejilla inferior horizontal de ventilación en puertas Baño, Jefatura y Coordinación (fotos 02, 04, 19)
                        if lbl_s in ("Bano", "Jefatura", "Coord"):
                            rej_mat = leaf_mat if lbl_s == "Bano" else mats["pvc_white"]
                            du_n = Vector((dir_u.x, dir_u.y, 0.0)).normalized()
                            dv_n = Vector((-du_n.y, du_n.x, 0.0))
                            lu1 = 0.5 * leaf_w - 0.21
                            lu2 = 0.5 * leaf_w + 0.21
                            lz1, lz2 = z1 + 0.18, z1 + 0.31
                            gt_l = 0.014
                            create_oriented_box(f"Puerta_{wid}_Rej_Bot", hinge_pt, du_n, dv_n, lu1, lu2, -0.025, 0.025, lz1, lz1 + gt_l, rej_mat, col_doors)
                            create_oriented_box(f"Puerta_{wid}_Rej_Top", hinge_pt, du_n, dv_n, lu1, lu2, -0.025, 0.025, lz2 - gt_l, lz2, rej_mat, col_doors)
                            create_oriented_box(f"Puerta_{wid}_Rej_L",   hinge_pt, du_n, dv_n, lu1, lu1 + gt_l, -0.025, 0.025, lz1 + gt_l, lz2 - gt_l, rej_mat, col_doors)
                            create_oriented_box(f"Puerta_{wid}_Rej_R",   hinge_pt, du_n, dv_n, lu2 - gt_l, lu2, -0.025, 0.025, lz1 + gt_l, lz2 - gt_l, rej_mat, col_doors)
                            create_oriented_box(f"Puerta_{wid}_Rej_Bk",  hinge_pt, du_n, dv_n, lu1 + gt_l, lu2 - gt_l, -0.021, 0.021, lz1 + gt_l, lz2 - gt_l, m_frame_alu, col_doors)
                            for si_l in range(5):
                                sz_c = lz1 + gt_l + (si_l + 0.5) * ((lz2 - lz1 - 2 * gt_l) / 5.0)
                                create_oriented_box(f"Puerta_{wid}_Rej_S{si_l}", hinge_pt, du_n, dv_n, lu1 + gt_l, lu2 - gt_l, -0.024, 0.024, sz_c - 0.005, sz_c + 0.005, rej_mat, col_doors)
                    else:
                        # Puerta doble: 2 hojas simétricas desde clear_s1 y clear_s2
                        mid_s = 0.5 * (clear_s1 + clear_s2)
                        leaf_w = (mid_s - clear_s1) - 0.003
                        ang = math.radians(op["open_angle"])
                        sgn = op["swing_sign"]
                        use_std_latch = kind_s != "eco_biface"
                        h1 = p1 + u * clear_s1
                        du1 = u * math.cos(ang) + v * (sgn * math.sin(ang))
                        spawn_bk_door_leaf(
                            f"PuertaDoble_{wid}_{idx}_L",
                            h1, z1 + 0.004, leaf_w, clear_h, du1, leaf_mat, door_tpl, col_doors,
                            include_latch=use_std_latch,
                        )
                        h2 = p1 + u * clear_s2
                        du2 = (-u) * math.cos(ang) + v * (sgn * math.sin(ang))
                        spawn_bk_door_leaf(
                            f"PuertaDoble_{wid}_{idx}_R",
                            h2, z1 + 0.004, leaf_w, clear_h, du2, leaf_mat, door_tpl, col_doors,
                            include_latch=use_std_latch,
                        )
                        # Molduras de 3 tableros en relieve en puertas dobles de pasillo (fotos 17 y 18)
                        if lbl_s in ("DobleSurP12", "DobleNorteP12"):
                            m_mld = mats["cabinet_grey_light"]
                            for side_tag, h_pt, d_u in (("L", h1, du1), ("R", h2, du2)):
                                dun = Vector((d_u.x, d_u.y, 0.0)).normalized()
                                dvn = Vector((-dun.y, dun.x, 0.0))
                                pu1, pu2 = 0.14, leaf_w - 0.14
                                bt = 0.024
                                for pi_m, (pz1, pz2) in enumerate(((0.16, 0.68), (0.80, 1.38), (1.50, 2.02)), start=1):
                                    create_oriented_box(f"Mld_{wid}_{side_tag}_{pi_m}_B", h_pt, dun, dvn, pu1, pu2, -0.025, 0.025, pz1, pz1 + bt, m_mld, col_doors)
                                    create_oriented_box(f"Mld_{wid}_{side_tag}_{pi_m}_T", h_pt, dun, dvn, pu1, pu2, -0.025, 0.025, pz2 - bt, pz2, m_mld, col_doors)
                                    create_oriented_box(f"Mld_{wid}_{side_tag}_{pi_m}_L", h_pt, dun, dvn, pu1, pu1 + bt, -0.025, 0.025, pz1 + bt, pz2 - bt, m_mld, col_doors)
                                    create_oriented_box(f"Mld_{wid}_{side_tag}_{pi_m}_R", h_pt, dun, dvn, pu2 - bt, pu2, -0.025, 0.025, pz1 + bt, pz2 - bt, m_mld, col_doors)
                        # Cara exterior (Vestíbulo Norte, -v = +X) en mármol Carrara + listón central madera oscura + pomo cromado (fotos 14 y 15)
                        if kind_s == "eco_biface" and abs(ang) < 1e-3:
                            create_oriented_box(
                                f"PuertaDoble_{wid}_Marmol_L", p1, u, v, clear_s1 + 0.004, mid_s - 0.020,
                                -0.027, -0.022, z1 + 0.008, z1 + clear_h - 0.004, m_marmol, col_doors, uv_tile=1.0,
                            )
                            create_oriented_box(
                                f"PuertaDoble_{wid}_Marmol_R", p1, u, v, mid_s + 0.020, clear_s2 - 0.004,
                                -0.027, -0.022, z1 + 0.008, z1 + clear_h - 0.004, m_marmol, col_doors, uv_tile=1.0,
                            )
                            create_oriented_box(
                                f"PuertaDoble_{wid}_Astragal", p1, u, v, mid_s - 0.022, mid_s + 0.022,
                                -0.032, -0.020, z1 + 0.006, z1 + clear_h - 0.002, m_frame_dark_wood, col_doors,
                            )
                            # Zócalo inferior de mármol blanco en cara interior madera (foto 15_aula_eco_2.jpg)
                            create_oriented_box(
                                f"PuertaDoble_{wid}_UmbralInt", p1, u, v, clear_s1 + 0.004, clear_s2 - 0.004,
                                0.021, 0.026, z1 + 0.004, z1 + 0.085, m_marmol, col_doors, uv_tile=1.0,
                            )
                            # Pomo cromado redondo discreto a ambos lados junto al listón central (fotos 14 y 15)
                            knob_pt = p1 + u * (mid_s - 0.075)
                            for ktag, dv_k in (("Ext", -0.042), ("Int", 0.040)):
                                kpos = knob_pt + v * dv_k + Vector((0.0, 0.0, z1 + 0.99))
                                bm_k = bmesh.new()
                                bmesh.ops.create_uvsphere(bm_k, u_segments=16, v_segments=10, radius=0.024)
                                me_k = bpy.data.meshes.new(f"PuertaDoble_{wid}_Pomo_{ktag}_m")
                                bm_k.to_mesh(me_k)
                                bm_k.free()
                                for p_k in me_k.polygons:
                                    p_k.use_smooth = True
                                me_k.materials.append(mats["chrome"])
                                ob_k = bpy.data.objects.new(f"PuertaDoble_{wid}_Pomo_{ktag}", me_k)
                                ob_k.location = kpos
                                link_only(ob_k, col_doors)

                elif op["type"] == "window":
                    ft = 0.045
                    fd = half_t - 0.015
                    if op["kind"] == "glass_stair_blue":
                        g_mat = mats["glass_stair_blue"]
                    elif op["kind"] == "glass_frosted":
                        g_mat = m_glass_frost
                    else:
                        g_mat = m_glass_clear
                    win_frame_mat = m_alu_silver if wall_mat_key == "tabique_crema" else m_frame_alu
                    # Marco perimetral aluminio (sin caras coplanares)
                    create_oriented_box(f"Win_{wid}_{idx}_Bot", p1, u, v, s1, s2, -fd, fd, z1, z1 + ft, win_frame_mat, col_windows)
                    create_oriented_box(f"Win_{wid}_{idx}_Top", p1, u, v, s1, s2, -fd, fd, z2 - ft, z2, win_frame_mat, col_windows)
                    create_oriented_box(f"Win_{wid}_{idx}_L", p1, u, v, s1, s1 + ft, -fd, fd, z1 + ft, z2 - ft, win_frame_mat, col_windows)
                    create_oriented_box(f"Win_{wid}_{idx}_R", p1, u, v, s2 - ft, s2, -fd, fd, z1 + ft, z2 - ft, win_frame_mat, col_windows)
                    # Parteluces verticales
                    n_mul = int(op.get("mullions", 2))
                    for m_i in range(1, n_mul):
                        ms = s1 + (s2 - s1) * (m_i / n_mul)
                        create_oriented_box(
                            f"Win_{wid}_{idx}_M{m_i}", p1, u, v, ms - 0.018, ms + 0.018, -fd * 0.7, fd * 0.7,
                            z1 + ft, z2 - ft, win_frame_mat, col_windows,
                        )
                    # Panel de vidrio único centrado
                    create_oriented_box(
                        f"Win_{wid}_{idx}_Glass", p1, u, v, s1 + ft, s2 - ft, -0.006, 0.006,
                        z1 + ft, z2 - ft, g_mat, col_windows,
                    )

                elif op["type"] == "louver":
                    # Ventana montante con persiana metálica gris de lamas horizontales (foto 19_bano_1.jpeg)
                    ft = 0.028
                    fd = 0.030  # empotrada al centro del muro dejando mochetas blancas visibles
                    m_louv = mats["puerta_grey_satin"]
                    create_oriented_box(f"Louv_{wid}_{idx}_Bot", p1, u, v, s1, s2, -fd, fd, z1, z1 + ft, m_louv, col_windows)
                    create_oriented_box(f"Louv_{wid}_{idx}_Top", p1, u, v, s1, s2, -fd, fd, z2 - ft, z2, m_louv, col_windows)
                    create_oriented_box(f"Louv_{wid}_{idx}_L",   p1, u, v, s1, s1 + ft, -fd, fd, z1 + ft, z2 - ft, m_louv, col_windows)
                    create_oriented_box(f"Louv_{wid}_{idx}_R",   p1, u, v, s2 - ft, s2, -fd, fd, z1 + ft, z2 - ft, m_louv, col_windows)
                    n_slats = int(op.get("slats", 6))
                    inner_h = (z2 - ft) - (z1 + ft)
                    for sl_i in range(n_slats):
                        zc = (z1 + ft) + (sl_i + 0.5) * (inner_h / n_slats)
                        slat_ob = create_oriented_box(
                            f"Louv_{wid}_{idx}_S{sl_i}", p1, u, v, s1 + ft, s2 - ft, -0.024, 0.024,
                            zc - 0.007, zc + 0.007, m_louv, col_windows,
                        )
                        # Inclinar cada lama 28° sobre su eje longitudinal u
                        slat_ob.matrix_world = slat_ob.matrix_world @ Matrix.Rotation(math.radians(28.0), 4, "X")

            cur_s = col_s2

        # Tramo sólido final
        if length > cur_s + 1e-4:
            emit_wall_piece("end", cur_s, length, zb, zt)
            emit_rodapie("end", cur_s, length)

    # Zócalo continuo marmoleado gris/dorado Calacatta Paonazzo en mitad inferior del muro Este del Baño (Z<=1.55m, foto 20)
    create_box("Bano_Zocalo_Marmol_Este", -14.609, -5.795, 0.00, -14.600, -3.155, 1.55, mats["marmol_bano_este"], col_walls, uv_tile=1.35)
    create_box("Bano_Cenefa_Marmol_Este", -14.611, -5.795, 1.55, -14.600, -3.155, 1.564, mats["gold_trim"], col_walls)

    # Rejas metálicas blancas de seguridad exteriores en Jefatura (cerrada, foto 02) y Coordinación (abierta 82°, foto 04)
    def build_reja_seguridad_blanca(
        rname: str,
        hinge_xy: tuple[float, float],
        width: float,
        height: float,
        dir_u_xy: tuple[float, float],
        has_mid_plate: bool = False,
        n_bars: int = 5,
    ) -> None:
        m_rj = mats["white_paint_metal"]
        orig = Vector((hinge_xy[0], hinge_xy[1], 0.0))
        ru = Vector((dir_u_xy[0], dir_u_xy[1], 0.0)).normalized()
        rv = Vector((-ru.y, ru.x, 0.0))
        ft = 0.036
        fd = 0.016
        # Marco perimetral
        create_oriented_box(f"{rname}_L", orig, ru, rv, 0.0, ft, -fd, fd, 0.02, height, m_rj, col_doors)
        create_oriented_box(f"{rname}_R", orig, ru, rv, width - ft, width, -fd, fd, 0.02, height, m_rj, col_doors)
        create_oriented_box(f"{rname}_B", orig, ru, rv, ft, width - ft, -fd, fd, 0.02, 0.02 + ft, m_rj, col_doors)
        create_oriented_box(f"{rname}_T", orig, ru, rv, ft, width - ft, -fd, fd, height - ft, height, m_rj, col_doors)
        # Barrotes verticales cuadrados (14 mm)
        for bi in range(1, n_bars + 1):
            bs = ft + (width - 2 * ft) * (bi / (n_bars + 1))
            create_oriented_box(f"{rname}_V{bi}", orig, ru, rv, bs - 0.007, bs + 0.007, -0.007, 0.007, 0.02 + ft, height - ft, m_rj, col_doors)
        # 3 travesaños horizontales
        for hi, hz in enumerate((0.56, 1.08, 1.60), start=1):
            create_oriented_box(f"{rname}_H{hi}", orig, ru, rv, ft, width - ft, -0.008, 0.008, hz - 0.008, hz + 0.008, m_rj, col_doors)
        if has_mid_plate:
            # Chapa ciega central + caja cerradura vista en Coordinación (foto 04)
            create_oriented_box(f"{rname}_Plate", orig, ru, rv, ft, width - ft, -0.012, 0.012, 0.86, 1.24, m_rj, col_doors)
            create_oriented_box(f"{rname}_Lock", orig, ru, rv, width - 0.14, width - 0.02, -0.028, 0.028, 0.96, 1.12, m_rj, col_doors)
        else:
            # Pestaña/caja de cerradura blanca en el lado derecho (izquierdo mirando puerta desde pasillo, foto 02)
            create_oriented_box(f"{rname}_LockTab", orig, ru, rv, width - 0.01, width + 0.035, -0.020, 0.024, 0.88, 1.08, m_rj, col_doors)

    # Jefatura: puerta en w_jef_norte X in [-19.60, -18.75], cara pasillo Y = -2.99 (cerrada, 6 barrotes, foto 02)
    build_reja_seguridad_blanca("Reja_Jefatura", (-19.60, -2.99), 0.85, 2.05, (1.0, 0.0), has_mid_plate=False, n_bars=6)
    # Coordinación: puerta en w_coord_sur X in [-16.50, -15.60], cara pasillo Y = -0.01, bisagra Este (-15.60) abierta 82° hacia -Y (foto 04)
    ang_rc = math.radians(82.0)
    build_reja_seguridad_blanca(
        "Reja_Coordinacion",
        (-15.60, -0.01),
        0.90,
        2.05,
        (-math.cos(ang_rc), -math.sin(ang_rc)),
        has_mid_plate=True,
        n_bars=6,
    )


def create_prism_x(
    name: str,
    x1: float,
    x2: float,
    yz_poly: list[tuple[float, float]],
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    uv_tile: float | None = 1.0,
) -> bpy.types.Object:
    """Extruye un polígono 2D en el plano YZ entre x1 y x2 para losas/pretiles/pasamanos inclinados sin escalonado."""
    xa, xb = min(x1, x2), max(x1, x2)
    bm = bmesh.new()
    v_a = [bm.verts.new((xa, y, z)) for y, z in yz_poly]
    v_b = [bm.verts.new((xb, y, z)) for y, z in yz_poly]
    bm.faces.new(v_a)
    bm.faces.new(list(reversed(v_b)))
    n = len(yz_poly)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v_a[i], v_b[i], v_b[j], v_a[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    me.materials.append(mat)
    link_only(obj, col)
    if uv_tile is not None:
        bpy.context.view_layer.update()
        assign_box_metric_uvs(obj, tile_u=uv_tile)
    return obj


def create_poly_prism_z(
    name: str,
    xy_poly: list[tuple[float, float]],
    z1: float,
    z2: float,
    mat_top: bpy.types.Material,
    mat_other: bpy.types.Material,
    col: bpy.types.Collection,
    uv_tile: float = 1.0,
) -> bpy.types.Object:
    """Extruye un polígono XY convexo entre z1 y z2 asignando mat_top a la cara superior y mat_other al resto."""
    za, zb = min(z1, z2), max(z1, z2)
    bm = bmesh.new()
    v_bot = [bm.verts.new((x, y, za)) for x, y in xy_poly]
    v_top = [bm.verts.new((x, y, zb)) for x, y in xy_poly]
    bm.faces.new(list(reversed(v_bot)))
    bm.faces.new(v_top)
    n = len(xy_poly)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v_bot[i], v_bot[j], v_top[j], v_top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_other)
    me.materials.append(mat_top)
    for poly in me.polygons:
        poly.material_index = 1 if poly.normal.z > 0.85 else 0
    obj = bpy.data.objects.new(name, me)
    link_only(obj, col)
    bpy.context.view_layer.update()
    assign_box_metric_uvs(obj, tile_u=uv_tile)
    return obj


def build_stairs_and_railings(
    mats: dict[str, bpy.types.Material],
    col_stairs: bpy.types.Collection,
    col_ceil: bpy.types.Collection,
    col_roof: bpy.types.Collection,
) -> None:
    m_gran = mats["Bano_Piso_Granito_Gris"]
    m_terrazzo = mats["terrazzo_pasillo"]
    m_dark = mats["nosing_dark"]
    m_strip = mats["hazard_strip"]
    m_black = mats["RecP_Metal_Negro_Mate"]
    m_white = mats["Pared_Pintura_Blanca_Cepillada"]
    m_blue = mats["fachada_azul_bk"]
    m_bglass = mats["glass_stair_blue"]
    m_green = mats["green_exit_led"]

    # ==================================================================
    # 1. ESCALERA PRINCIPAL DE ENTRADA EN U (2 TRAMOS + MIRADOR CURVO SUR)
    #    Fiel al Dossier (págs. 25–26) y Banco de Fotos/Zona Escaleras (27.png y 28.png)
    #    - Tramo 1 (Este, X in [1.58, 3.00]): sube hacia -Y de Z=-4.48 (PB) a Z=-2.24 (Descanso)
    #    - Descanso Intermedio Sur (Z=-2.24, Y in [-10.12, -8.00]): bahía curva acristalada azul
    #    - Tramo 2 (Oeste, X in [0.00, 1.42]): sube hacia +Y de Z=-2.24 a Z=0.00 (Planta Alta)
    # ==================================================================
    z_pb = pa_spec.PB_Z       # -4.48 m
    z_land = pa_spec.LAND_Z   # -2.24 m
    z_pa = 0.00
    n_steps = 14
    tread = 5.00 / n_steps    # 0.35714 m
    riser = (z_land - z_pb) / n_steps  # 0.160 m

    # 1A. Piso, rodapiés, cerramiento y detalles del vestíbulo/pasillo de Planta Baja (Z = -4.48)
    create_box("EscPrinc_PB_Piso", -0.15, -8.05, z_pb - 0.22, 3.15, 1.40, z_pb, m_gran, col_stairs, uv_tile=TILE_GRANITE)
    create_box("EscPrinc_PB_Rodapie_Oeste", 0.00, -8.00, z_pb, 0.015, 1.25, z_pb + 0.10, m_gran, col_stairs, uv_tile=TILE_GRANITE)
    create_box("EscPrinc_PB_Rodapie_Este",  2.985, -8.00, z_pb, 3.00, 1.25, z_pb + 0.10, m_gran, col_stairs, uv_tile=TILE_GRANITE)
    # Muros perimetrales y techo del vestíbulo PB bajo Pasillo Principal (Y in [-3.00, 1.40])
    create_box("EscPrinc_PB_Muro_OesteN", -0.15, -3.00, z_pb, 0.00, 1.40, -0.22, m_white, col_stairs, uv_tile=TILE_WALL)
    create_box("EscPrinc_PB_Muro_EsteN",   3.00, -3.00, z_pb, 3.15, 1.40, -0.22, m_white, col_stairs, uv_tile=TILE_WALL)
    create_box("EscPrinc_PB_Muro_Norte",  -0.15,  1.25, z_pb, 3.15, 1.40, -0.22, m_white, col_stairs, uv_tile=TILE_WALL)
    create_box("EscPrinc_PB_Techo_Vest",  -0.05, -3.00, -0.36, 3.05, 1.30, -0.22, m_white, col_stairs, uv_tile=TILE_WALL)
    # 3 gabinetes eléctricos blancos empotrados con señal luminosa verde bajo Tramo 2 (Propuesta/27.png)
    for gi, gy in enumerate((-4.40, -5.25, -6.10), start=1):
        create_box(f"EscPrinc_PB_GabMarco_{gi}", 0.00, gy - 0.30, -3.65, 0.024, gy + 0.30, -2.78, m_white, col_stairs, uv_tile=TILE_WALL)
        create_box(f"EscPrinc_PB_GabHoja_{gi}",  0.020, gy - 0.25, -3.60, 0.030, gy + 0.25, -2.83, m_white, col_stairs, uv_tile=TILE_WALL)
        create_box(f"EscPrinc_PB_GabSenal_{gi}", 0.030, gy - 0.07, -3.30, 0.036, gy + 0.07, -3.10, m_green, col_stairs)

    # 1B. Tramo 1 (Este: X in [1.69, 2.996] entre pretil y muro Este — cero caras coplanares)
    create_prism_x(
        "EscPrinc_Losa_Tramo1", 1.69, 2.996,
        [(-3.00, z_pb), (-8.00, z_land), (-8.00, z_land - 0.22), (-3.00, z_pb - 0.22)],
        m_white, col_stairs, uv_tile=TILE_WALL,
    )
    for i in range(n_steps):
        y_hi = -3.00 - i * tread
        y_lo = -3.00 - (i + 1) * tread
        zt = z_pb + (i + 1) * riser
        zb = z_pb + i * riser
        create_box(
            f"EscPrinc_T1_Step_{i+1:02d}",
            1.69, y_lo, zb, 2.996, y_hi + 0.018, zt,
            m_terrazzo, col_stairs, uv_tile=0.75,
        )
        create_box(
            f"EscPrinc_T1_Nos_{i+1:02d}",
            1.82, y_hi - 0.082, zt + 0.0005, 2.86, y_hi - 0.026, zt + 0.005,
            m_strip, col_stairs, uv_tile=1.0,
        )
    # Pretil macizo blanco inclinado + pasamanos metálico negro mate + poste frontal en Tramo 1
    create_prism_x(
        "EscPrinc_Pretil_Tramo1", 1.58, 1.69,
        [(-2.95, z_pb), (-2.95, z_pb + 0.88), (-8.00, z_land + 0.88), (-8.00, z_land - 0.22)],
        m_white, col_stairs, uv_tile=TILE_WALL,
    )
    create_prism_x(
        "EscPrinc_Pasamanos_T1", 1.565, 1.705,
        [(-2.90, z_pb + 0.91), (-2.90, z_pb + 0.96), (-8.02, z_land + 0.96), (-8.02, z_land + 0.91)],
        m_black, col_stairs, uv_tile=None,
    )
    create_box("EscPrinc_Poste_Arranque_T1", 1.605, -2.95, z_pb, 1.665, -2.89, z_pb + 0.96, m_black, col_stairs)
    for k in range(1, 5):
        frac = k / 5.0
        sy = -3.00 - frac * 5.00
        sz = z_pb + frac * (z_land - z_pb)
        create_box(f"EscPrinc_SopT1_{k}", 1.615, sy - 0.015, sz + 0.87, 1.655, sy + 0.015, sz + 0.92, m_black, col_stairs)
    # Zocalillos inclinados negros en Tramo 1 (Propuesta/27.png)
    zoc_t1_poly = [(-3.00, z_pb), (-3.00, z_pb + 0.10), (-8.00, z_land + 0.10), (-8.00, z_land)]
    create_prism_x("EscPrinc_Zocalo_T1_E", 2.990, 3.000, zoc_t1_poly, m_black, col_stairs, uv_tile=None)
    create_prism_x("EscPrinc_Zocalo_T1_W", 1.690, 1.700, zoc_t1_poly, m_black, col_stairs, uv_tile=None)

    # 1C. Descanso Intermedio Sur + Mirador Poligonal Curvo de 6 Segmentos (Y <= -8.00)
    arc_pts = [
        (3.00, -8.00),
        (2.76, -9.12),
        (2.16, -9.88),
        (1.50, -10.12),
        (0.84, -9.88),
        (0.24, -9.12),
        (0.00, -8.00),
    ]
    create_poly_prism_z("EscPrinc_Descanso_Losa", arc_pts, z_land - 0.22, z_land, m_terrazzo, m_white, col_stairs, uv_tile=0.75)
    create_poly_prism_z("EscPrinc_Mirador_PisoPB", arc_pts, z_pb - 0.22, z_pb, m_gran, m_gran, col_stairs, uv_tile=TILE_GRANITE)
    # Cielorraso interior blanco del mirador a la altura real del núcleo de escalera (CEIL_HIGH = 3.70 m)
    create_poly_prism_z(
        "EscPrinc_Mirador_Techo",
        arc_pts,
        pa_spec.CEIL_HIGH,
        3.76,
        m_white,
        m_white,
        col_ceil,
        uv_tile=TILE_WALL,
    )
    # Cubierta exterior curva de concreto + pretil perimetral del mirador (Z = 3.85..3.93 m + pretil 0.16 m)
    arc_pts_roof: list[tuple[float, float]] = [(3.15, -8.00)]
    for px, py in arc_pts[1:-1]:
        rad_v = Vector((px - 1.50, py - (-8.00), 0.0)).normalized()
        arc_pts_roof.append((px + rad_v.x * 0.16, py + rad_v.y * 0.16))
    arc_pts_roof.append((-0.15, -8.00))
    create_poly_prism_z(
        "EscPrinc_Mirador_Cubierta_Ext",
        arc_pts_roof,
        pa_spec.HIGH_WALL_H,
        pa_spec.HIGH_WALL_H + 0.08,
        mats["concreto_ext"],
        m_blue,
        col_roof,
        uv_tile=2.20,
    )
    for k in range(len(arc_pts_roof) - 1):
        ra_pt = Vector((arc_pts_roof[k][0], arc_pts_roof[k][1], 0.0))
        rb_pt = Vector((arc_pts_roof[k + 1][0], arc_pts_roof[k + 1][1], 0.0))
        rseg = rb_pt - ra_pt
        rlen = rseg.length
        ru = rseg.normalized()
        rv = Vector((-ru.y, ru.x, 0.0))  # hacia afuera
        create_oriented_box(
            f"EscMir_Pretil_Ext_{k}_In", ra_pt, ru, rv, 0.0, rlen, -0.15, -0.075,
            pa_spec.HIGH_WALL_H + 0.08, pa_spec.HIGH_WALL_H + 0.24,
            m_white, col_roof, uv_tile=TILE_WALL,
        )
        create_oriented_box(
            f"EscMir_Pretil_Ext_{k}_Out", ra_pt, ru, rv, 0.0, rlen, -0.075, 0.00,
            pa_spec.HIGH_WALL_H + 0.08, pa_spec.HIGH_WALL_H + 0.24,
            m_blue, col_roof, uv_tile=1.20,
        )

    # Columnas verticales intermedias y ventanales curvos azules de doble nivel hasta HIGH_WALL_H (3.85 m)
    for k in range(1, len(arc_pts) - 1):
        px, py = arc_pts[k]
        # Vector radial hacia afuera desde (1.50, -8.00)
        rad_v = Vector((px - 1.50, py - (-8.00), 0.0)).normalized()
        cx_in = px + rad_v.x * 0.05
        cy_in = py + rad_v.y * 0.05
        create_box(f"EscPrinc_MirCol_{k}", cx_in - 0.11, cy_in - 0.11, z_pb, cx_in + 0.11, cy_in + 0.11, pa_spec.HIGH_WALL_H, m_white, col_stairs, uv_tile=TILE_WALL)
        cx_out = px + rad_v.x * 0.13
        cy_out = py + rad_v.y * 0.13
        create_box(f"EscPrinc_MirColExt_{k}", cx_out - 0.07, cy_out - 0.07, z_pb, cx_out + 0.07, cy_out + 0.07, pa_spec.HIGH_WALL_H, m_blue, col_stairs, uv_tile=1.20)

    for k in range(len(arc_pts) - 1):
        pa_pt = Vector((arc_pts[k][0], arc_pts[k][1], 0.0))
        pb_pt = Vector((arc_pts[k + 1][0], arc_pts[k + 1][1], 0.0))
        seg = pb_pt - pa_pt
        seg_len = seg.length
        u_s = seg.normalized()
        v_s = Vector((-u_s.y, u_s.x, 0.0))  # apunta hacia afuera (exterior)
        s_lo, s_hi = 0.07, seg_len - 0.07

        # Franjas sólidas (interior blanco v=[0.0,0.08], exterior azul BAER v=[0.08,0.16])
        for tag, z_a, z_b in (
            ("PBSill", z_pb, -3.55),
            ("LandSill", z_land - 0.22, z_land + 0.16),
            ("MidBand", 0.35, 0.72),
            ("TopBand", 3.42, pa_spec.HIGH_WALL_H),
        ):
            create_oriented_box(f"EscMir_{k}_{tag}_In", pa_pt, u_s, v_s, 0.0, seg_len, 0.00, 0.08, z_a, z_b, m_white, col_stairs, uv_tile=TILE_WALL)
            create_oriented_box(f"EscMir_{k}_{tag}_Out", pa_pt, u_s, v_s, 0.0, seg_len, 0.08, 0.16, z_a, z_b, m_blue, col_stairs, uv_tile=1.20)

        # Ventanales azul celeste con marco oscuro en 3 niveles (PB, descanso inferior, nivel superior)
        for wtag, wz1, wz2 in (
            ("WinPB", -3.55, z_land - 0.22),
            ("WinLo", z_land + 0.16, 0.35),
            ("WinHi", 0.72, 3.42),
        ):
            ft = 0.042
            create_oriented_box(f"EscMir_{k}_{wtag}_B", pa_pt, u_s, v_s, s_lo, s_hi, 0.03, 0.12, wz1, wz1 + ft, m_black, col_stairs)
            create_oriented_box(f"EscMir_{k}_{wtag}_T", pa_pt, u_s, v_s, s_lo, s_hi, 0.03, 0.12, wz2 - ft, wz2, m_black, col_stairs)
            create_oriented_box(f"EscMir_{k}_{wtag}_L", pa_pt, u_s, v_s, s_lo, s_lo + ft, 0.03, 0.12, wz1 + ft, wz2 - ft, m_black, col_stairs)
            create_oriented_box(f"EscMir_{k}_{wtag}_R", pa_pt, u_s, v_s, s_hi - ft, s_hi, 0.03, 0.12, wz1 + ft, wz2 - ft, m_black, col_stairs)
            create_oriented_box(f"EscMir_{k}_{wtag}_G", pa_pt, u_s, v_s, s_lo + ft, s_hi - ft, 0.068, 0.082, wz1 + ft, wz2 - ft, m_bglass, col_stairs)

    # 1D. Tramo 2 (Oeste: X in [0.004, 1.31] entre muro Oeste y pretil — cero caras coplanares)
    create_prism_x(
        "EscPrinc_Losa_Tramo2", 0.004, 1.31,
        [(-8.00, z_land), (-3.00, z_pa), (-3.00, z_pa - 0.22), (-8.00, z_land - 0.22)],
        m_white, col_stairs, uv_tile=TILE_WALL,
    )
    for i in range(n_steps):
        y_lo = -8.00 + i * tread
        y_hi = -8.00 + (i + 1) * tread
        zt = z_land + (i + 1) * riser
        zb = z_land + i * riser
        create_box(
            f"EscPrinc_T2_Step_{i+1:02d}",
            0.004, y_lo - 0.018, zb, 1.31, y_hi, zt,
            m_terrazzo, col_stairs, uv_tile=0.75,
        )
        create_box(
            f"EscPrinc_T2_Nos_{i+1:02d}",
            0.14, y_lo + 0.026, zt + 0.0005, 1.18, y_lo + 0.082, zt + 0.005,
            m_strip, col_stairs, uv_tile=1.0,
        )

    # Pretil macizo blanco inclinado Tramo 2 + retorno en U en descanso + pasamanos metálico negro
    create_prism_x(
        "EscPrinc_Pretil_Tramo2", 1.31, 1.42,
        [(-8.00, z_land - 0.22), (-8.00, z_land + 0.88), (-3.00, z_pa + 0.88), (-3.00, z_pa - 0.22)],
        m_white, col_stairs, uv_tile=TILE_WALL,
    )
    create_box("EscPrinc_Pretil_GiroU", 1.31, -8.08, z_land - 0.22, 1.69, -7.96, z_land + 0.88, m_white, col_stairs, uv_tile=TILE_WALL)
    create_box("EscPrinc_Pasamanos_GiroU", 1.295, -8.09, z_land + 0.91, 1.705, -7.95, z_land + 0.96, m_black, col_stairs)
    create_prism_x(
        "EscPrinc_Pasamanos_T2", 1.295, 1.435,
        [(-8.02, z_land + 0.91), (-8.02, z_land + 0.96), (-3.00, z_pa + 0.96), (-3.00, z_pa + 0.91)],
        m_black, col_stairs, uv_tile=None,
    )
    for k in range(1, 5):
        frac = k / 5.0
        sy = -8.00 + frac * 5.00
        sz = z_land + frac * (z_pa - z_land)
        create_box(f"EscPrinc_SopT2_{k}", 1.345, sy - 0.015, sz + 0.87, 1.385, sy + 0.015, sz + 0.92, m_black, col_stairs)

    # 1E. Antepecho macizo blanco horizontal con faldón profundo cerrando vacío del Tramo 1 en Planta Alta (Propuesta/28.png)
    create_box("EscPrinc_Pretil_PA_Horiz", 1.31, -3.11, -0.58, 3.00, -3.00, 0.88, m_white, col_stairs, uv_tile=TILE_WALL)
    create_box("EscPrinc_Pasamanos_PA_Horiz", 1.295, -3.115, 0.92, 3.00, -2.995, 0.97, m_black, col_stairs)
    for px in (1.42, 1.92, 2.42, 2.90):
        create_box(f"EscPrinc_SopPA_{px:.2f}", px - 0.015, -3.07, 0.88, px + 0.015, -3.04, 0.925, m_black, col_stairs)
    # Zocalillos inclinados negros en Tramo 2 + reloj mural arquitectónico en muro Este (Propuesta/28.png)
    zoc_t2_poly = [(-8.00, z_land), (-8.00, z_land + 0.10), (-3.00, z_pa + 0.10), (-3.00, z_pa)]
    create_prism_x("EscPrinc_Zocalo_T2_W", 0.000, 0.010, zoc_t2_poly, m_black, col_stairs, uv_tile=None)
    create_prism_x("EscPrinc_Zocalo_T2_E", 1.300, 1.310, zoc_t2_poly, m_black, col_stairs, uv_tile=None)
    for cname, rad, depth, x_off, cmat in (
        ("EscPrinc_Reloj_Aro", 0.19, 0.036, 2.982, m_black),
        ("EscPrinc_Reloj_Esfera", 0.168, 0.014, 2.966, mats["white_abs"]),
    ):
        bm_ck = bmesh.new()
        bmesh.ops.create_cone(bm_ck, cap_ends=True, segments=32, radius1=rad, radius2=rad, depth=depth)
        me_ck = bpy.data.meshes.new(f"{cname}_m")
        bm_ck.to_mesh(me_ck)
        bm_ck.free()
        me_ck.materials.append(cmat)
        ob_ck = bpy.data.objects.new(cname, me_ck)
        ob_ck.location = (x_off, -3.85, 2.42)
        ob_ck.rotation_euler = (0.0, math.pi / 2, 0.0)
        link_only(ob_ck, col_stairs)
    create_box("EscPrinc_Reloj_Min", 2.954, -3.856, 2.415, 2.961, -3.844, 2.545, m_black, col_stairs)
    create_box("EscPrinc_Reloj_Hora", 2.953, -3.855, 2.414, 2.960, -3.760, 2.426, m_black, col_stairs)

    # 2. ESCALERA INTERMEDIA A TORRE ANTIGUA (X in [3.00, 6.70], Y in [15.55, 19.05])
    # Doble tramo con murete divisor central en Y = 17.30
    n2 = 9
    landing_x = 5.85
    tread2 = (landing_x - 3.00) / n2  # 0.3167 m
    riser2 = 0.17  # 9 * 0.17 = 1.53 m
    # Tramo norte (sube en +X, Y in [17.35, 18.90])
    for i in range(n2):
        x1 = 3.00 + i * tread2
        x2 = x1 + tread2
        zt = (i + 1) * riser2
        zb = max(0.0, i * riser2 - 0.16)
        create_box(f"EscTorre_N_{i+1:02d}", x1, 17.36, zb, x2, 18.90, zt, m_gran, col_stairs, uv_tile=TILE_GRANITE)
        create_box(f"EscTorre_NNos_{i+1:02d}", x1 + 0.02, 17.42, zt, x1 + 0.06, 18.84, zt + 0.004, m_dark, col_stairs)
    # Descanso intermedio al Este (X in [5.85, 6.70], Y in [15.70, 18.90], Z = 1.53)
    z_land = n2 * riser2
    create_box("EscTorre_Descanso", landing_x, 15.70, z_land - 0.18, 6.70, 18.90, z_land, m_gran, col_stairs, uv_tile=TILE_GRANITE)
    # Tramo sur (sube en -X desde descanso hacia Torre Antigua, Y in [15.70, 17.24])
    for i in range(n2):
        x2 = landing_x - i * tread2
        x1 = x2 - tread2
        zt = z_land + (i + 1) * riser2
        zb = z_land + i * riser2 - 0.16
        create_box(f"EscTorre_S_{i+1:02d}", x1, 15.70, zb, x2, 17.24, zt, m_gran, col_stairs, uv_tile=TILE_GRANITE)
        create_box(f"EscTorre_SNos_{i+1:02d}", x2 - 0.06, 15.76, zt, x2 - 0.02, 17.18, zt + 0.004, m_dark, col_stairs)
    # Muro divisor central entre ambos tramos
    create_box("EscTorre_Divisor", 3.00, 17.24, 0.00, landing_x, 17.36, z_land + 1.00, m_white, col_stairs, uv_tile=TILE_WALL)

    # 3. BARANDA DE SEGURIDAD EN ÁREA DE DESCANSO 2 / BALCÓN (sobre antepecho h=1.05 m)
    # Sur: X in [-14.18, 0.00], Y = 15.825, tubo superior a Z = 1.22
    create_box("Baranda_Desc2_Top_S", -14.18, 15.805, 1.20, 0.00, 15.845, 1.24, m_black, col_stairs)
    create_box("Baranda_Desc2_Top_W", -14.195, 15.825, 1.20, -14.155, 17.90, 1.24, m_black, col_stairs)
    for bx in (-14.15, -12.40, -10.60, -8.80, -7.00, -5.20, -3.40, -1.60, -0.10):
        create_cyl(f"Baranda_Post_S_{bx:.1f}", bx, 15.825, 1.05, 1.21, 0.015, m_black, col_stairs, segs=10)
    for by in (16.50, 17.20, 17.85):
        create_cyl(f"Baranda_Post_W_{by:.1f}", -14.175, by, 1.05, 1.21, 0.015, m_black, col_stairs, segs=10)


def build_ceilings_and_lights(
    spec: dict[str, Any],
    mats: dict[str, bpy.types.Material],
    col_ceil: bpy.types.Collection,
    col_roof: bpy.types.Collection,
    col_lights: bpy.types.Collection,
) -> None:
    m_ceil_smooth = mats["RecP_Techo_Blanco_Mate"]
    m_ceil_mod = mats["techo_modular"]
    m_roof_conc = mats["concreto_ext"]
    m_white = mats["Pared_Pintura_Blanca_Cepillada"]
    m_led_n = mats["led_panel_neutral"]
    m_led_w = mats["led_panel_warm"]
    m_black = mats["RecP_Metal_Negro_Mate"]

    # 1. Cielorrasos interiores por habitación (espesor 0.08 m en PA_Techos_Luminarias)
    for cl in spec["ceilings"]:
        cmat_key = cl.get("mat", "smooth")
        is_mod = cmat_key == "modular"
        if is_mod:
            cmat = m_ceil_mod
        elif cmat_key == "dark_dep1":
            cmat = mats["dark_dep1"]
        else:
            cmat = m_ceil_smooth
        create_box(
            f"Techo_{cl['id']}",
            cl["x1"], cl["y1"], cl["z"],
            cl["x2"], cl["y2"], cl["z"] + 0.08,
            cmat,
            col_ceil,
            uv_tile=1.20 if is_mod else None,
        )

    # 2. Cubiertas estructurales exteriores escalonadas + pretiles perimetrales (PA_Cubierta_Exterior)
    pt = 0.15
    for rf in spec["exterior_roofs"]:
        rid = rf["id"]
        x1, y1, x2, y2 = rf["x1"], rf["y1"], rf["x2"], rf["y2"]
        z_bot, z_top = rf["z_bot"], rf["z_top"]
        ph = rf.get("parapet_h", 0.14)
        ob_rf = create_box(
            f"Cubierta_{rid}",
            x1, y1, z_bot,
            x2, y2, z_top,
            m_white,
            col_roof,
            uv_tile=TILE_WALL,
        )
        # Cara superior en concreto impermeable 2K; cantos verticales en blanco arquitectónico limpio
        me_rf = ob_rf.data
        me_rf.materials.append(m_roof_conc)
        uv_rf = me_rf.uv_layers.active
        for poly in me_rf.polygons:
            if poly.normal.z > 0.85:
                poly.material_index = 1
                for li in poly.loop_indices:
                    wco = ob_rf.matrix_world @ me_rf.vertices[me_rf.loops[li].vertex_index].co
                    uv_rf.data[li].uv = (wco.x / 2.20, wco.y / 2.20)
        me_rf.update()
        if ph <= 1e-4:
            continue

        # Parsear lados con pretil evitando solapamientos en esquinas (N/S cubren esquinas; E/W recortan pt)
        ns_ranges: dict[str, list[tuple[float, float]]] = {"N": [], "S": []}
        ew_ranges: dict[str, list[tuple[float, float]]] = {"E": [], "W": []}
        for edge in rf.get("parapet_edges", []):
            if isinstance(edge, str):
                if edge in ("N", "S"):
                    ns_ranges[edge].append((x1, x2))
                elif edge in ("E", "W"):
                    ew_ranges[edge].append((y1, y2))
            else:
                side, lo, hi = edge
                if side in ("N", "S"):
                    ns_ranges[side].append((lo, hi))
                elif side in ("E", "W"):
                    ew_ranges[side].append((lo, hi))

        def _covers_x(side: str, x_val: float) -> bool:
            return any(lo - 1e-3 <= x_val <= hi + 1e-3 for lo, hi in ns_ranges[side])

        for side in ("N", "S"):
            py1, py2 = (y2 - pt, y2) if side == "N" else (y1, y1 + pt)
            for idx_p, (px1, px2) in enumerate(ns_ranges[side]):
                if px2 - px1 > 1e-3:
                    create_box(
                        f"Pretil_{rid}_{side}_{idx_p}",
                        px1, py1, z_top, px2, py2, z_top + ph,
                        m_white, col_roof, uv_tile=TILE_WALL,
                    )

        for side in ("E", "W"):
            px1, px2 = (x2 - pt, x2) if side == "E" else (x1, x1 + pt)
            x_chk = x2 - 0.5 * pt if side == "E" else x1 + 0.5 * pt
            trim_s = _covers_x("S", x_chk)
            trim_n = _covers_x("N", x_chk)
            for idx_p, (py1, py2) in enumerate(ew_ranges[side]):
                a = py1 + pt if (trim_s and abs(py1 - y1) < 1e-3) else py1
                b = py2 - pt if (trim_n and abs(py2 - y2) < 1e-3) else py2
                if b - a > 1e-3:
                    create_box(
                        f"Pretil_{rid}_{side}_{idx_p}",
                        px1, a, z_top, px2, b, z_top + ph,
                        m_white, col_roof, uv_tile=TILE_WALL,
                    )

    for ld in spec["lights"]:
        lx, ly, lz = ld["pos"]
        sx, sy = ld["sx"], ld["sy"]
        is_warm = ld["temp"] == "warm"
        style = ld.get("style", "panel")
        led_mat = m_led_w if is_warm else m_led_n
        m_abs = mats["white_abs"]

        if style == "linear_tube":
            # Luminaria LED lineal adosada blanca (fotos 08, 09, 11, 12)
            create_box(
                f"Panel_{ld['id']}_Carcasa",
                lx - sx / 2, ly - sy / 2, lz - 0.008,
                lx + sx / 2, ly + sy / 2, lz + 0.020,
                m_abs, col_ceil,
            )
            create_box(
                f"Panel_{ld['id']}_Difusor",
                lx - sx / 2 + 0.015, ly - sy / 2 + 0.015, lz - 0.018,
                lx + sx / 2 - 0.015, ly + sy / 2 - 0.015, lz - 0.007,
                led_mat, col_ceil,
            )
        elif style == "round_surface":
            # Plafón circular LED blanco adosado (fotos 03, 15)
            rad = 0.5 * min(sx, sy)
            create_cyl(f"Panel_{ld['id']}_Carcasa", lx, ly, lz - 0.014, lz + 0.020, rad, m_abs, col_ceil, segs=28)
            create_cyl(f"Panel_{ld['id']}_Difusor", lx, ly, lz - 0.018, lz - 0.013, max(0.05, rad - 0.016), led_mat, col_ceil, segs=28)
        elif style == "square_surface":
            # Plafón cuadrado compacto LED blanco adosado (foto 07)
            create_box(
                f"Panel_{ld['id']}_Carcasa",
                lx - sx / 2, ly - sy / 2, lz - 0.012,
                lx + sx / 2, ly + sy / 2, lz + 0.020,
                m_abs, col_ceil,
            )
            create_box(
                f"Panel_{ld['id']}_Difusor",
                lx - sx / 2 + 0.018, ly - sy / 2 + 0.018, lz - 0.016,
                lx + sx / 2 - 0.018, ly + sy / 2 - 0.018, lz - 0.011,
                led_mat, col_ceil,
            )
        else:
            # Panel LED empotrado con marco ultradelgado (pasillos y escalera)
            create_box(
                f"Panel_{ld['id']}_Marco",
                lx - sx / 2 - 0.015, ly - sy / 2 - 0.015, lz + 0.008,
                lx + sx / 2 + 0.015, ly + sy / 2 + 0.015, lz + 0.022,
                m_black, col_ceil,
            )
            create_box(
                f"Panel_{ld['id']}_Difusor",
                lx - sx / 2, ly - sy / 2, lz + 0.005,
                lx + sx / 2, ly + sy / 2, lz + 0.012,
                led_mat, col_ceil,
            )

        # Luz de área Cycles debajo de la luminaria
        ldata = bpy.data.lights.new(name=ld["id"], type="AREA")
        if style == "round_surface":
            ldata.shape = "DISK"
            ldata.size = sx
        else:
            ldata.shape = "RECTANGLE"
            ldata.size = sx
            ldata.size_y = sy
        ldata.energy = ld["power"]
        ldata.color = (1.0, 0.92, 0.80) if is_warm else (1.0, 0.97, 0.93)
        lobj = bpy.data.objects.new(ld["id"], ldata)
        lobj.location = (lx, ly, lz - 0.026)
        link_only(lobj, col_lights)


def build_signage_plaques(
    spec: dict[str, Any],
    mats: dict[str, bpy.types.Material],
    col_signs: bpy.types.Collection,
) -> None:
    """Construye las 11 placas de aluminio cepillado (3mm + 4mm shadow gap + 4 standoffs + iconos 3D baño)."""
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
        # Extraer figuras hombre/mujer por nombre o posición X
        mesh_objs = [o for o in added if o.type == "MESH" and o.data and len(o.data.vertices) > 20]
        # Agrupar por sub-mallas: ordenar por X del centroide
        mesh_objs.sort(key=lambda o: sum((o.matrix_world @ v.co).x for v in o.data.vertices) / len(o.data.vertices))
        if len(mesh_objs) >= 2:
            for key, src_o in (("woman", mesh_objs[0]), ("man", mesh_objs[-1])):
                pts = [src_o.matrix_world @ v.co for v in src_o.data.vertices]
                cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
                cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
                cz = 0.5 * (min(p.z for p in pts) + max(p.z for p in pts))
                dz = max(1e-4, max(p.z for p in pts) - min(p.z for p in pts))
                dy = max(1e-4, max(p.y for p in pts) - min(p.y for p in pts))
                # Si está echado en XY, detectar eje de altura
                dx = max(1e-4, max(p.x for p in pts) - min(p.x for p in pts))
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
                me_i = bpy.data.meshes.new(f"PA_Icon_{key}_m")
                bm.to_mesh(me_i)
                bm.free()
                me_i.materials.append(m_icon)
                bath_icons[key] = me_i
        for o in added:
            if o.name in bpy.data.objects:
                bpy.data.objects.remove(o, do_unlink=True)

    for pq in spec["plaques"]:
        pid = pq["id"]
        stem = pq["stem"]
        px, py, pz = pq["pos"]
        nx, ny = pq["n"]
        w, h = pq["w"], pq["h"]
        is_bath = pq["kind"] == "bath_mixto"
        tex_dir = TEX_SENAL_BASE if is_bath else TEX_SENAL_PA

        # Crear material PBR de la cara frontal de la placa
        mat_face = bpy.data.materials.new(f"PA_Senal_Cara_{pid}")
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

        # Sistema local de la placa:
        #   n_vec = normal hacia afuera del muro (eje -Y local para que +X sea derecha mirando la placa)
        #   right_vec = (-ny, nx, 0) si n_vec apunta hacia observador:
        #   Un observador mirando la placa ve hacia -n_vec; su derecha es (+ny, -nx, 0) -> cross(-n, +Z) = (-ny, nx, 0)?
        #   Comprobación: n = (0, 1, 0) [muro mira +Y], observador mira -Y -> su derecha es -X = (-1, 0, 0).
        #   n = (0, -1, 0) [muro mira -Y], observador mira +Y -> su derecha es +X = (+1, 0, 0).
        #   n = (1, 0, 0) [muro mira +X], observador mira -X -> su derecha es +Y = (0, 1, 0).
        #   n = (-1, 0, 0) [muro mira -X], observador mira +X -> su derecha es -Y = (0, -1, 0).
        #   Fórmula exacta: right = (-ny, nx, 0) !! Comprobado:
        #     n=(0,1) -> (-1,0); n=(0,-1) -> (1,0); n=(1,0) -> (0,1); n=(-1,0) -> (0,-1).
        n_vec = Vector((nx, ny, 0.0)).normalized()
        right = Vector((-n_vec.y, n_vec.x, 0.0))
        origin = Vector((px, py, pz)) + n_vec * (shadow_gap + 0.5 * thick)

        basis = Matrix((
            (right.x, n_vec.x, 0.0, origin.x),
            (right.y, n_vec.y, 0.0, origin.y),
            (0.0,     0.0,     1.0, origin.z),
            (0.0,     0.0,     0.0, 1.0),
        ))

        # Cuerpo de placa con cara frontal (+Y local = n_vec) mapeada [0,1]x[0,1]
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
                    u_coord = (co.x + 0.5 * w) / w
                    v_coord = (co.z + 0.5 * h) / h
                    uv_layer.data[li].uv = (u_coord, v_coord)
            else:
                poly.material_index = 0
        me.update()
        ob_p = bpy.data.objects.new(f"Senal_{pid}", me)
        ob_p.matrix_world = basis
        link_only(ob_p, col_signs)

        # 4 separadores (standoffs) de acero satinado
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

        # Figuras 3D en Baño Mixto
        if is_bath and bath_icons:
            for key, ox in (("woman", -0.052), ("man", 0.052)):
                if key in bath_icons:
                    ob_ic = bpy.data.objects.new(f"Senal_{pid}_Icon_{key}", bath_icons[key])
                    ob_ic.matrix_world = basis @ Matrix.Translation((ox, 0.5 * thick + 0.003, 0.020))
                    link_only(ob_ic, col_signs)


def build_graphic_board(
    name: str,
    img_path: Path,
    center: tuple[float, float, float],
    normal_xy: tuple[float, float],
    w: float,
    h: float,
    col: bpy.types.Collection,
    frame_mat: bpy.types.Material | None = None,
    frame_w: float = 0.016,
    thick: float = 0.012,
    roughness: float = 0.28,
) -> bpy.types.Object:
    """Crea un cuadro, afiche, cartelera o aviso físico con textura sRGB mapeada [0,1]x[0,1] sin espejo."""
    assert img_path.exists(), f"Falta textura gráfica: {img_path}"
    mat_face = bpy.data.materials.new(f"Mat_{name}")
    mat_face.use_nodes = True
    nt = mat_face.node_tree
    bsdf = get_principled_bsdf(mat_face)
    bsdf.inputs["Roughness"].default_value = roughness
    img = bpy.data.images.load(str(img_path.resolve()), check_existing=True)
    img.colorspace_settings.name = "sRGB"
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    n_vec = Vector((normal_xy[0], normal_xy[1], 0.0)).normalized()
    right = Vector((-n_vec.y, n_vec.x, 0.0))
    orig = Vector(center) + n_vec * (0.5 * thick + 0.002)
    basis = Matrix((
        (right.x, n_vec.x, 0.0, orig.x),
        (right.y, n_vec.y, 0.0, orig.y),
        (0.0,     0.0,     1.0, orig.z),
        (0.0,     0.0,     0.0, 1.0),
    ))

    edge_mat = frame_mat or mat_face
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(w, thick, h), verts=bm.verts)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(edge_mat)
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
    ob = bpy.data.objects.new(name, me)
    ob.matrix_world = basis
    link_only(ob, col)

    if frame_mat is not None and frame_w > 1e-4:
        fw = frame_w
        fd = thick + 0.006
        for tag, sx, sz, ox, oz in (
            ("T", w + 2 * fw, fw, 0.0, 0.5 * h + 0.5 * fw),
            ("B", w + 2 * fw, fw, 0.0, -0.5 * h - 0.5 * fw),
            ("L", fw, h, -0.5 * w - 0.5 * fw, 0.0),
            ("R", fw, h, 0.5 * w + 0.5 * fw, 0.0),
        ):
            bm_f = bmesh.new()
            bmesh.ops.create_cube(bm_f, size=1.0)
            bmesh.ops.scale(bm_f, vec=(sx, fd, sz), verts=bm_f.verts)
            bmesh.ops.translate(bm_f, vec=(ox, 0.002, oz), verts=bm_f.verts)
            me_f = bpy.data.meshes.new(f"{name}_F{tag}_m")
            bm_f.to_mesh(me_f)
            bm_f.free()
            me_f.materials.append(frame_mat)
            ob_f = bpy.data.objects.new(f"{name}_F{tag}", me_f)
            ob_f.matrix_world = basis
            link_only(ob_f, col)
    return ob


def build_framed_whiteboard(
    name: str,
    pos: tuple[float, float, float],
    rot_z: float,
    w: float,
    h: float,
    frame_kind: str,
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
    tex_path: Path | None = None,
) -> None:
    """Construye pizarra acrílica con marco aluminio o madera natural + bandeja y marcadores."""
    n_xy = (-math.sin(rot_z), math.cos(rot_z))
    f_mat = mats["pupitre_wood"] if frame_kind == "wood" else mats["alu_silver"]
    fw = 0.036 if frame_kind == "wood" else 0.024
    if tex_path is not None and tex_path.exists():
        build_graphic_board(name, tex_path, pos, n_xy, w, h, col, frame_mat=f_mat, frame_w=fw, thick=0.014, roughness=0.14)
    else:
        n_vec = Vector((n_xy[0], n_xy[1], 0.0)).normalized()
        right = Vector((-n_vec.y, n_vec.x, 0.0))
        orig = Vector(pos) + n_vec * 0.009
        create_oriented_box(f"{name}_Tablero", orig, right, n_vec, -0.5 * w, 0.5 * w, -0.007, 0.007, -0.5 * h, 0.5 * h, mats["board_white_acrylic"], col)
        create_oriented_box(f"{name}_FT", orig, right, n_vec, -0.5 * w - fw, 0.5 * w + fw, -0.009, 0.012, 0.5 * h, 0.5 * h + fw, f_mat, col, uv_tile=0.8)
        create_oriented_box(f"{name}_FB", orig, right, n_vec, -0.5 * w - fw, 0.5 * w + fw, -0.009, 0.012, -0.5 * h - fw, -0.5 * h, f_mat, col, uv_tile=0.8)
        create_oriented_box(f"{name}_FL", orig, right, n_vec, -0.5 * w - fw, -0.5 * w, -0.009, 0.012, -0.5 * h, 0.5 * h, f_mat, col, uv_tile=0.8)
        create_oriented_box(f"{name}_FR", orig, right, n_vec, 0.5 * w, 0.5 * w + fw, -0.009, 0.012, -0.5 * h, 0.5 * h, f_mat, col, uv_tile=0.8)

    # Bandeja inferior portamarcadores + borrador
    n_vec = Vector((n_xy[0], n_xy[1], 0.0)).normalized()
    right = Vector((-n_vec.y, n_vec.x, 0.0))
    orig = Vector(pos) + n_vec * 0.018
    tray_w = min(0.55, w * 0.45)
    create_oriented_box(f"{name}_Bandeja", orig, right, n_vec, -0.5 * tray_w, 0.5 * tray_w, 0.0, 0.048, -0.5 * h - fw - 0.012, -0.5 * h - fw + 0.004, mats["alu_silver"], col)
    create_oriented_box(f"{name}_Borrador", orig, right, n_vec, -0.14, -0.03, 0.006, 0.042, -0.5 * h - fw + 0.004, -0.5 * h - fw + 0.036, mats["RecP_Metal_Negro_Mate"], col)


def build_blue_window_curtain(
    name: str,
    x1: float,
    x2: float,
    y_plane: float,
    z1: float,
    z2: float,
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> None:
    """Cortina plisada azul rey translúcida + barra metálica en ventanas Sur (fotos 07, 08, 09)."""
    bm_rod = bmesh.new()
    bmesh.ops.create_cone(bm_rod, cap_ends=True, segments=14, radius1=0.009, radius2=0.009, depth=(x2 - x1) + 0.08)
    me_rod = bpy.data.meshes.new(f"{name}_Tubo_m")
    bm_rod.to_mesh(me_rod)
    bm_rod.free()
    me_rod.materials.append(mats["alu_silver"])
    ob_rod = bpy.data.objects.new(f"{name}_Tubo", me_rod)
    ob_rod.location = (0.5 * (x1 + x2), y_plane, z2 + 0.014)
    ob_rod.rotation_euler = (0.0, math.pi / 2, 0.0)
    link_only(ob_rod, col)

    n_cols, n_rows = max(36, int((x2 - x1) * 18)), 10
    bm_ct = bmesh.new()
    grid_v = []
    waves = max(6.0, (x2 - x1) * 3.8)
    for ri in range(n_rows + 1):
        vf = ri / n_rows
        zv = z1 + vf * (z2 - z1)
        row_v = []
        for ci in range(n_cols + 1):
            uf = ci / n_cols
            xv = x1 + uf * (x2 - x1)
            amp = 0.022 + 0.016 * (1.0 - vf)
            yv = y_plane + amp * math.sin(uf * waves * 2.0 * math.pi)
            row_v.append(bm_ct.verts.new((xv, yv, zv)))
        grid_v.append(row_v)
    for ri in range(n_rows):
        for ci in range(n_cols):
            bm_ct.faces.new((grid_v[ri][ci], grid_v[ri][ci + 1], grid_v[ri + 1][ci + 1], grid_v[ri + 1][ci]))
    bmesh.ops.recalc_face_normals(bm_ct, faces=bm_ct.faces)
    me_ct = bpy.data.meshes.new(f"{name}_Tela_m")
    bm_ct.to_mesh(me_ct)
    bm_ct.free()
    for p in me_ct.polygons:
        p.use_smooth = True
    me_ct.materials.append(mats["curtain_royal_blue"])
    ob_ct = bpy.data.objects.new(name, me_ct)
    link_only(ob_ct, col)


def build_photo_faithful_templates(
    mats: dict[str, bpy.types.Material],
    tpls: dict[str, bpy.types.Collection],
) -> None:
    """Construye las plantillas normalizadas 3D PBR fieles a las 25 fotografías de Planta Alta."""

    def _new_tpl_col(cname: str) -> bpy.types.Collection:
        c = bpy.data.collections.new(cname)
        c.use_fake_user = True
        return c

    # ------------------------------------------------------------------
    # 1. PUPITRE VENEZOLANO INDIVIDUAL (Estructura tubo cuadrado + madera barnizada)
    #    Origen (0,0,0) en piso al centro de la mesa; estudiante mira +Y (silla en -Y).
    # ------------------------------------------------------------------
    def _add_chair_parts(col_dst: bpy.types.Collection, prefix: str, y_off: float, frame_mat: bpy.types.Material) -> None:
        m_wood = mats["pupitre_wood"]
        t = 0.020
        # 4 patas verticales (delanteras hasta asiento Z=0.422, traseras continuas hasta Z=0.79)
        for sx in (-0.185, 0.185):
            create_box(f"{prefix}_PataF_{sx:+.2f}", sx - t / 2, y_off + 0.175 - t / 2, 0.0, sx + t / 2, y_off + 0.175 + t / 2, 0.422, frame_mat, col_dst)
            create_box(f"{prefix}_PataR_{sx:+.2f}", sx - t / 2, y_off - 0.175 - t / 2, 0.0, sx + t / 2, y_off - 0.175 + t / 2, 0.790, frame_mat, col_dst)
            # Travesaños laterales superior (bajo asiento) e inferior (parrilla porta-libros Z=0.13)
            create_box(f"{prefix}_SideTop_{sx:+.2f}", sx - t / 2, y_off - 0.165, 0.402, sx + t / 2, y_off + 0.165, 0.422, frame_mat, col_dst)
            create_box(f"{prefix}_SideBot_{sx:+.2f}", sx - t / 2, y_off - 0.165, 0.125, sx + t / 2, y_off + 0.165, 0.145, frame_mat, col_dst)
        # Travesaños frontales/traseros + parrilla inferior porta-libros de 3 barras (fotos 03, 07, 08, 11, 13)
        for sy in (y_off - 0.175, y_off + 0.175):
            create_box(f"{prefix}_CrossTop_{sy:+.2f}", -0.175, sy - t / 2, 0.402, 0.175, sy + t / 2, 0.422, frame_mat, col_dst)
            create_box(f"{prefix}_CrossBot_{sy:+.2f}", -0.175, sy - t / 2, 0.125, 0.175, sy + t / 2, 0.145, frame_mat, col_dst)
        for bi, by in enumerate((-0.09, 0.0, 0.09), start=1):
            create_box(f"{prefix}_Rack_{bi}", -0.175, y_off + by - 0.007, 0.130, 0.175, y_off + by + 0.007, 0.144, frame_mat, col_dst)
        # Asiento de madera barnizada (0.40 x 0.39 x 0.018 m)
        create_box(f"{prefix}_Asiento", -0.20, y_off - 0.195, 0.422, 0.20, y_off + 0.195, 0.440, m_wood, col_dst, uv_tile=0.85)
        # Espaldar de listón de madera barnizada (Z = 0.63..0.78 m)
        create_box(f"{prefix}_Espaldar", -0.195, y_off - 0.195, 0.635, 0.195, y_off - 0.175, 0.785, m_wood, col_dst, uv_tile=0.85)

    # Plantilla silla escolar independiente (Jefatura y Delta SE)
    col_silla_esc = _new_tpl_col("PA_Tpl_Silla_Escolar")
    _add_chair_parts(col_silla_esc, "SillaEsc", 0.0, mats["RecP_Metal_Negro_Mate"])
    tpls["PA_Tpl_Silla_Escolar"] = col_silla_esc

    # 3 variantes de pupitre (madera natural, tope gris, tope blanco)
    for var_key, top_mat, frame_mat in (
        ("wood",  mats["pupitre_wood"],      mats["RecP_Metal_Negro_Mate"]),
        ("grey",  mats["pupitre_grey_top"],  mats["metal_grey_frame"]),
        ("white", mats["pupitre_white_top"], mats["RecP_Metal_Negro_Mate"]),
    ):
        col_pup = _new_tpl_col(f"PA_Tpl_Pupitre_{var_key}")
        tm = 0.024
        # 4 patas metálicas mesa (0.60 x 0.45 x 0.75 m)
        for sx in (-0.278, 0.278):
            for sy in (-0.202, 0.202):
                create_box(f"Pup_{var_key}_Leg_{sx:+.2f}_{sy:+.2f}", sx - tm / 2, sy - tm / 2, 0.0, sx + tm / 2, sy + tm / 2, 0.728, frame_mat, col_pup)
            # Largueros laterales superior e inferior (reposapiés a Z=0.125)
            create_box(f"Pup_{var_key}_TopY_{sx:+.2f}", sx - tm / 2, -0.190, 0.704, sx + tm / 2, 0.190, 0.728, frame_mat, col_pup)
            create_box(f"Pup_{var_key}_BotY_{sx:+.2f}", sx - tm / 2, -0.190, 0.120, sx + tm / 2, 0.190, 0.142, frame_mat, col_pup)
        # Largueros frontales/traseros superiores + barra inferior trasera (lado +Y frente alumno)
        for sy in (-0.202, 0.202):
            create_box(f"Pup_{var_key}_TopX_{sy:+.2f}", -0.266, sy - tm / 2, 0.704, 0.266, sy + tm / 2, 0.728, frame_mat, col_pup)
        create_box(f"Pup_{var_key}_BotX", -0.266, 0.202 - tm / 2, 0.120, 0.266, 0.202 + tm / 2, 0.142, frame_mat, col_pup)
        # Tablero mesa (3 listones juntos en variante madera para mayor realismo fotográfico)
        if var_key == "wood":
            for pi_i, (py1, py2) in enumerate(((-0.225, -0.077), (-0.074, 0.074), (0.077, 0.225)), start=1):
                create_box(f"Pup_wood_Tab_{pi_i}", -0.30, py1, 0.728, 0.30, py2, 0.750, top_mat, col_pup, uv_tile=0.90)
        else:
            create_box(f"Pup_{var_key}_Tab", -0.30, -0.225, 0.728, 0.30, 0.225, 0.750, top_mat, col_pup)
        # Silla emparejada en Y = -0.43 mirando +Y
        _add_chair_parts(col_pup, f"Pup_{var_key}_Ch", -0.43, frame_mat)
        tpls[f"PA_Tpl_Pupitre_{var_key}"] = col_pup

    # ------------------------------------------------------------------
    # 2. UNIDAD INTERIOR AIRE ACONDICIONADO SPLIT (PA_Tpl_Split_AC — respaldo procedural)
    #    Solo se construye si no se cargó el modelo real de BlenderKit (split_ac_midea.blend).
    # ------------------------------------------------------------------
    if "PA_Tpl_Split_AC" not in tpls:
        col_ac = _new_tpl_col("PA_Tpl_Split_AC")
        create_box("SplitAC_Cuerpo", -0.45, 0.00, -0.13, 0.45, 0.19, 0.13, mats["white_abs"], col_ac)
        create_box("SplitAC_Frente", -0.445, 0.19, -0.08, 0.445, 0.22, 0.12, mats["white_abs"], col_ac)
        create_box("SplitAC_Rejilla", -0.40, 0.185, -0.125, 0.40, 0.215, -0.082, mats["RecP_Metal_Negro_Mate"], col_ac)
        create_box("SplitAC_Aleta", -0.39, 0.20, -0.112, 0.39, 0.232, -0.102, mats["white_abs"], col_ac)
        create_box("SplitAC_Display", 0.24, 0.218, -0.015, 0.34, 0.224, 0.015, mats["green_exit_led"], col_ac)
        tpls["PA_Tpl_Split_AC"] = col_ac

    # ------------------------------------------------------------------
    # 3. BOTELLÓN 20L AZUL TRANSLÚCIDO Y DISPENSADOR DE AGUA (fotos 05, 09, 21)
    # ------------------------------------------------------------------
    def _build_botellon(col_dst: bpy.types.Collection, prefix: str, z_base: float, inverted: bool = False) -> None:
        m_jg = mats["water_jug_blue"]
        m_cap = mats["faucet_blue"]
        if not inverted:
            create_cyl(f"{prefix}_Body", 0.0, 0.0, z_base, z_base + 0.34, 0.135, m_jg, col_dst, segs=24)
            # Anillos de refuerzo
            for rz in (0.10, 0.22):
                create_cyl(f"{prefix}_Rib_{rz:.2f}", 0.0, 0.0, z_base + rz, z_base + rz + 0.014, 0.139, m_jg, col_dst, segs=24)
            # Hombro cónico + cuello + tapa
            bm_sh = bmesh.new()
            bmesh.ops.create_cone(bm_sh, cap_ends=True, segments=24, radius1=0.135, radius2=0.032, depth=0.09)
            me_sh = bpy.data.meshes.new(f"{prefix}_Sh_m")
            bm_sh.to_mesh(me_sh)
            bm_sh.free()
            for p in me_sh.polygons:
                p.use_smooth = True
            ob_sh = bpy.data.objects.new(f"{prefix}_Shoulder", me_sh)
            ob_sh.location = (0.0, 0.0, z_base + 0.385)
            me_sh.materials.append(m_jg)
            link_only(ob_sh, col_dst)
            create_cyl(f"{prefix}_Cap", 0.0, 0.0, z_base + 0.43, z_base + 0.47, 0.034, m_cap, col_dst, segs=18)
        else:
            # Invertido sobre el dispensador de agua
            bm_sh = bmesh.new()
            bmesh.ops.create_cone(bm_sh, cap_ends=True, segments=24, radius1=0.040, radius2=0.135, depth=0.08)
            me_sh = bpy.data.meshes.new(f"{prefix}_InvSh_m")
            bm_sh.to_mesh(me_sh)
            bm_sh.free()
            for p in me_sh.polygons:
                p.use_smooth = True
            ob_sh = bpy.data.objects.new(f"{prefix}_InvShoulder", me_sh)
            ob_sh.location = (0.0, 0.0, z_base + 0.04)
            me_sh.materials.append(m_jg)
            link_only(ob_sh, col_dst)
            create_cyl(f"{prefix}_InvBody", 0.0, 0.0, z_base + 0.08, z_base + 0.42, 0.135, m_jg, col_dst, segs=24)
            for rz in (0.18, 0.30):
                create_cyl(f"{prefix}_InvRib_{rz:.2f}", 0.0, 0.0, z_base + rz, z_base + rz + 0.014, 0.139, m_jg, col_dst, segs=24)

    col_bot = _new_tpl_col("PA_Tpl_Botellon_Azul")
    _build_botellon(col_bot, "Bot20L", 0.0, inverted=False)
    tpls["PA_Tpl_Botellon_Azul"] = col_bot

    if "PA_Tpl_Dispensador_Agua" not in tpls:
        col_disp = _new_tpl_col("PA_Tpl_Dispensador_Agua")
        create_box("Disp_Gabinete", -0.155, -0.16, 0.0, 0.155, 0.16, 0.96, mats["white_abs"], col_disp)
        create_box("Disp_Nicho", -0.115, 0.08, 0.62, 0.115, 0.166, 0.84, mats["cabinet_grey_light"], col_disp)
        create_box("Disp_Bandeja", -0.12, 0.09, 0.60, 0.12, 0.175, 0.625, mats["RecP_Metal_Negro_Mate"], col_disp)
        create_box("Disp_GrifoFrio", -0.055, 0.145, 0.77, -0.025, 0.185, 0.815, mats["faucet_blue"], col_disp)
        create_box("Disp_GrifoCal", 0.025, 0.145, 0.77, 0.055, 0.185, 0.815, mats["faucet_red"], col_disp)
        create_box("Disp_PuertaInf", -0.14, 0.158, 0.04, 0.14, 0.166, 0.54, mats["pvc_white"], col_disp)
        create_cyl("Disp_Cuello", 0.0, 0.0, 0.96, 1.00, 0.11, mats["white_abs"], col_disp, segs=24)
        _build_botellon(col_disp, "Disp_Bot", 0.98, inverted=True)
        tpls["PA_Tpl_Dispensador_Agua"] = col_disp

    # ------------------------------------------------------------------
    # 4. SILLAS GIRATORIAS OPERATIVAS (respaldo procedural si falta BlenderKit)
    #    Frente +Y, base 5 ruedas + pistón + asiento/espaldar ergonómico.
    # ------------------------------------------------------------------
    for skey, fab_mat in (("Azul", mats["chair_blue_fabric"]), ("Negra", mats["chair_black_fabric"])):
        if f"PA_Tpl_Silla_Giratoria_{skey}" in tpls:
            continue
        col_sg = _new_tpl_col(f"PA_Tpl_Silla_Giratoria_{skey}")
        m_blk = mats["RecP_Metal_Negro_Mate"]
        # Base 5 brazos con ruedas
        for ai in range(5):
            ang = ai * (2.0 * math.pi / 5.0)
            u_a = Vector((math.cos(ang), math.sin(ang), 0.0))
            v_a = Vector((-u_a.y, u_a.x, 0.0))
            create_oriented_box(f"SG_{skey}_Arm_{ai}", Vector((0.0, 0.0, 0.0)), u_a, v_a, 0.02, 0.27, -0.016, 0.016, 0.055, 0.085, m_blk, col_sg)
            create_cyl(f"SG_{skey}_Whl_{ai}", u_a.x * 0.26, u_a.y * 0.26, 0.0, 0.055, 0.025, m_blk, col_sg, segs=14)
        # Pistón central y mecanismo
        create_cyl(f"SG_{skey}_Piston", 0.0, 0.0, 0.07, 0.43, 0.024, m_blk, col_sg, segs=18)
        create_box(f"SG_{skey}_Mec", -0.09, -0.10, 0.41, 0.09, 0.08, 0.45, m_blk, col_sg)
        # Cojín de asiento ergonómico contorneado con frente redondeado y bordes suaves (foto 05)
        bm_st = bmesh.new()
        bmesh.ops.create_cube(bm_st, size=1.0)
        bmesh.ops.subdivide_edges(bm_st, edges=list(bm_st.edges), cuts=3, use_grid_fill=True)
        for v in bm_st.verts:
            ux, uy, uz = v.co.x * 2.0, v.co.y * 2.0, v.co.z * 2.0
            # Redondeo de planta ovalada-cuadrada (superelipse) + ligera caída frontal waterfall
            r_rad = math.sqrt(ux * ux * 0.72 + uy * uy * 0.72)
            shrink = 1.0 - 0.14 * max(0.0, r_rad - 0.55)
            nx_s = ux * 0.22 * shrink
            ny_s = uy * 0.215 * shrink + 0.005
            nz_s = 0.485 + uz * 0.036 * (1.0 - 0.20 * (ux * ux + uy * uy) * 0.5) - (0.012 if uy > 0.6 else 0.0)
            v.co = Vector((nx_s, ny_s, nz_s))
        bmesh.ops.recalc_face_normals(bm_st, faces=bm_st.faces)
        me_st = bpy.data.meshes.new(f"SG_{skey}_Seat_m")
        bm_st.to_mesh(me_st)
        bm_st.free()
        for p in me_st.polygons:
            p.use_smooth = True
        me_st.use_auto_smooth = True
        me_st.materials.append(fab_mat)
        ob_st = bpy.data.objects.new(f"SG_{skey}_Seat", me_st)
        link_only(ob_st, col_sg)

        # Brazo soporte espaldar + cojín espaldar arqueado ergonómico (foto 05 sillas azules)
        create_box(f"SG_{skey}_SpineV", -0.025, -0.24, 0.45, 0.025, -0.21, 0.74, m_blk, col_sg)
        bm_bk = bmesh.new()
        bmesh.ops.create_cube(bm_bk, size=1.0)
        bmesh.ops.subdivide_edges(bm_bk, edges=list(bm_bk.edges), cuts=3, use_grid_fill=True)
        for v in bm_bk.verts:
            ux, uy, uz = v.co.x * 2.0, v.co.y * 2.0, v.co.z * 2.0
            # Arco superior suave (más estrecho arriba) + ligera concavidad lumbar
            top_taper = 1.0 - 0.14 * max(0.0, uz)
            arch_z = -0.045 * (ux * ux) * max(0.0, uz)
            nx_b = ux * 0.205 * top_taper
            ny_b = -0.232 + uy * 0.032 * (1.0 - 0.22 * (ux * ux + uz * uz) * 0.45) + 0.022 * (ux * ux) - 0.015 * uz
            nz_b = 0.775 + uz * 0.185 + arch_z
            v.co = Vector((nx_b, ny_b, nz_b))
        bmesh.ops.recalc_face_normals(bm_bk, faces=bm_bk.faces)
        me_bk = bpy.data.meshes.new(f"SG_{skey}_Back_m")
        bm_bk.to_mesh(me_bk)
        bm_bk.free()
        for p in me_bk.polygons:
            p.use_smooth = True
        me_bk.use_auto_smooth = True
        me_bk.materials.append(fab_mat)
        ob_bk = bpy.data.objects.new(f"SG_{skey}_Back", me_bk)
        link_only(ob_bk, col_sg)
        tpls[f"PA_Tpl_Silla_Giratoria_{skey}"] = col_sg

    # ------------------------------------------------------------------
    # 5. BANCA TÁNDEM TURQUESA DE 4 PUESTOS (Vestíbulo Norte — foto 16)
    #    Reutiliza la malla real de 8.544 vértices (PA_Tpl_Banca) con asiento/espaldar turquesa.
    # ------------------------------------------------------------------
    col_bt = _new_tpl_col("PA_Tpl_Banca_Turquesa_4P")
    m_turq = mats["turquoise_bench"]
    if "PA_Tpl_Banca" in tpls:
        src_banca = next((o for o in tpls["PA_Tpl_Banca"].all_objects if o.type == "MESH"), None)
        if src_banca is not None:
            me_bt = src_banca.data.copy()
            me_bt.name = "PA_Tpl_Banca_Turquesa_4P_m"
            for mi, mat_s in enumerate(me_bt.materials):
                if mat_s is not None and "leather" in mat_s.name.lower():
                    me_bt.materials[mi] = m_turq
            ob_bt = bpy.data.objects.new("PA_Tpl_Banca_Turquesa_Obj", me_bt)
            col_bt.objects.link(ob_bt)
    if not col_bt.objects:
        m_chr = mats["chrome"]
        m_blk = mats["RecP_Metal_Negro_Mate"]
        create_box("BT_Viga", -0.96, -0.04, 0.36, 0.96, 0.04, 0.41, m_blk, col_bt)
        for lx in (-0.82, 0.0, 0.82):
            create_box(f"BT_Post_{lx:+.2f}", lx - 0.022, -0.022, 0.03, lx + 0.022, 0.022, 0.38, m_chr, col_bt)
            create_box(f"BT_Foot_{lx:+.2f}", lx - 0.024, -0.25, 0.00, lx + 0.024, 0.25, 0.035, m_chr, col_bt)
        for si, sx in enumerate((-0.75, -0.25, 0.25, 0.75), start=1):
            create_beveled_box(f"BT_Seat_{si}", sx - 0.22, -0.18, 0.41, sx + 0.22, 0.22, 0.455, m_turq, col_bt, bevel_offset=0.016, segments=3)
            ob_bk = create_beveled_box(f"BT_Back_{si}", sx - 0.21, -0.23, 0.44, sx + 0.21, -0.18, 0.84, m_turq, col_bt, bevel_offset=0.016, segments=3)
            ob_bk.rotation_euler = (math.radians(-10.0), 0.0, 0.0)
            ob_bk.location = (sx, -0.21, 0.64)
    tpls["PA_Tpl_Banca_Turquesa_4P"] = col_bt

    # ------------------------------------------------------------------
    # 6. ESCRITORIO METÁLICO GRIS CLÁSICO DOCENTE (Aula Eco — foto 15)
    #    1.18 m ancho X, 0.68 m fondo Y, 0.76 m alto Z. Frente usuario +Y (cajonera derecha +X).
    # ------------------------------------------------------------------
    col_em = _new_tpl_col("PA_Tpl_Escritorio_Metal_Eco")
    m_md = mats["metal_dark_desk"]
    m_al = mats["alu_silver"]
    # Tope metálico oscuro con cenefa perimetral aluminio cepillado
    create_box("EcoDesk_Top", -0.59, -0.34, 0.725, 0.59, 0.34, 0.760, m_md, col_em)
    create_box("EcoDesk_TrimF", -0.592, 0.335, 0.728, 0.592, 0.345, 0.758, m_al, col_em)
    create_box("EcoDesk_TrimB", -0.592, -0.345, 0.728, 0.592, -0.335, 0.758, m_al, col_em)
    create_box("EcoDesk_TrimL", -0.595, -0.345, 0.728, -0.585, 0.345, 0.758, m_al, col_em)
    create_box("EcoDesk_TrimR", 0.585, -0.345, 0.728, 0.595, 0.345, 0.758, m_al, col_em)
    # Falda posterior (-Y) y costado izquierdo
    create_box("EcoDesk_Modesty", -0.55, -0.31, 0.28, 0.55, -0.285, 0.725, m_md, col_em)
    create_box("EcoDesk_SideL", -0.56, -0.31, 0.28, -0.535, 0.31, 0.725, m_md, col_em)
    # Cajonera derecha (X in [0.16, 0.56], 2 cajones con tiradores aluminio hacia +Y)
    create_box("EcoDesk_Ped", 0.16, -0.31, 0.26, 0.56, 0.31, 0.725, m_md, col_em)
    for di, (dz1, dz2) in enumerate(((0.50, 0.70), (0.28, 0.48)), start=1):
        create_box(f"EcoDesk_Drw_{di}", 0.18, 0.305, dz1, 0.54, 0.320, dz2, m_md, col_em)
        create_box(f"EcoDesk_Hdl_{di}", 0.31, 0.320, 0.5 * (dz1 + dz2) - 0.012, 0.41, 0.334, 0.5 * (dz1 + dz2) + 0.012, m_al, col_em)
    # 4 patas metálicas tubulares
    for lx in (-0.545, 0.545):
        for ly in (-0.295, 0.295):
            create_box(f"EcoDesk_Leg_{lx:+.2f}_{ly:+.2f}", lx - 0.018, ly - 0.018, 0.0, lx + 0.018, ly + 0.018, 0.725, m_md, col_em)
    tpls["PA_Tpl_Escritorio_Metal_Eco"] = col_em


def populate_rooms_and_furniture(
    spec: dict[str, Any],
    mats: dict[str, bpy.types.Material],
    tpls: dict[str, bpy.types.Collection],
    col_furn: bpy.types.Collection,
    col_bano: bpy.types.Collection,
) -> None:
    build_photo_faithful_templates(mats, tpls)

    # ------------------------------------------------------------------
    # 1. LAS 5 AULAS (Alfa, Bravo, Charlie, Delta, Eco) — 1:1 con fotos 06–15
    # ------------------------------------------------------------------
    for cls in spec["classrooms"]:
        cid = cls["id"]
        bd = cls["board"]
        build_framed_whiteboard(
            f"Aula_{cid}_Pizarra",
            bd["pos"],
            bd["rot_z"],
            bd["w"],
            bd["h"],
            bd.get("frame", "alu"),
            mats,
            col_furn,
        )
        # Unidades Split A/C de pared
        for ac_i, ac in enumerate(cls.get("ac_units", []), start=1):
            instance_col(
                f"Aula_{cid}_SplitAC_{ac_i}",
                tpls["PA_Tpl_Split_AC"],
                ac["pos"],
                rot_z=ac["rot_z"],
                dest_col=col_furn,
            )
        # Pupitres venezolanos auténticos (wood / grey / white)
        for idx, dk in enumerate(cls["desks"], start=1):
            var = dk.get("variant", "wood")
            instance_col(
                f"Aula_{cid}_Pupitre_{idx:02d}",
                tpls[f"PA_Tpl_Pupitre_{var}"],
                dk["pos"],
                rot_z=dk["rot_z"],
                dest_col=col_furn,
            )

    # --- Accesorios específicos Aula ALFA (CEIL_AB = 2.50 m — distribución ordenada) ---
    # Dos cortinas azules plisadas en ventanas Sur dejando visto el machón blanco central
    build_blue_window_curtain("Alfa_Cortina_Sur_1", -13.12, -11.35, -7.93, 0.88, 2.14, mats, col_furn)
    build_blue_window_curtain("Alfa_Cortina_Sur_2", -10.85, -9.04, -7.93, 0.88, 2.14, mats, col_furn)
    # Televisor LED 48" real de BlenderKit montado en muro Oeste a la derecha de la pizarra (Z=1.84)
    if "PA_Tpl_TV_Wall_BK" in tpls:
        instance_col("Alfa_TV_Pantalla", tpls["PA_Tpl_TV_Wall_BK"], (-13.94, -3.95, 1.84), rot_z=-math.pi / 2, dest_col=col_furn)
    else:
        create_box("Alfa_TV_Carcasa", -13.90, -4.49, 1.53, -13.86, -3.41, 2.15, mats["RecP_Metal_Negro_Mate"], col_furn)
        create_box("Alfa_TV_Pantalla", -13.862, -4.46, 1.56, -13.854, -3.44, 2.12, mats["tv_screen_black"], col_furn)
    # Mesita atril alta de madera bajo borde derecho de pizarra + papelera metálica BK + mesa auxiliar blanca en Este
    create_box("Alfa_Atril_Top", -13.80, -5.12, 0.88, -13.34, -4.54, 0.905, mats["pupitre_wood"], col_furn, uv_tile=0.85)
    for lx in (-13.78, -13.36):
        for ly in (-5.10, -4.56):
            create_box(f"Alfa_Atril_L_{lx:.2f}_{ly:.2f}", lx - 0.012, ly - 0.012, 0.0, lx + 0.012, ly + 0.012, 0.88, mats["RecP_Metal_Negro_Mate"], col_furn)
    if "PA_Tpl_Papelera_BK" in tpls:
        instance_col("Alfa_Papelera", tpls["PA_Tpl_Papelera_BK"], (-13.64, -4.22, 0.0), rot_z=0.0, dest_col=col_furn)
    create_box("Alfa_MesaAux_Top", -8.94, -5.40, 0.728, -8.28, -4.76, 0.750, mats["pupitre_white_top"], col_furn)
    for lx in (-8.92, -8.30):
        for ly in (-5.38, -4.78):
            create_box(f"Alfa_MesaAux_L_{lx:.2f}_{ly:.2f}", lx - 0.012, ly - 0.012, 0.0, lx + 0.012, ly + 0.012, 0.728, mats["RecP_Metal_Negro_Mate"], col_furn)

    # --- Accesorios específicos Aula BRAVO (CEIL_AB = 2.50 m — distribución ordenada) ---
    build_blue_window_curtain("Bravo_Cortina_Sur", -5.74, -0.96, -7.93, 0.88, 2.14, mats, col_furn)
    # Papelera de malla metálica real de BlenderKit en esquina NO (-6.22, -3.50)
    if "PA_Tpl_Papelera_BK" in tpls:
        instance_col("Bravo_Papelera", tpls["PA_Tpl_Papelera_BK"], (-6.22, -3.50, 0.0), rot_z=0.0, dest_col=col_furn)
    else:
        create_cyl("Bravo_Papelera_Cuerpo", -6.20, -3.55, 0.00, 0.42, 0.165, mats["trash_grey_plastic"], col_furn, segs=22)
    # 2 franjas oscuras de reparación de canalización en piso cerámico
    create_box("Bravo_CanalPiso_1", -5.85, -5.05, 0.0006, -5.79, -3.45, 0.0020, mats["cabinet_grey_med"], col_furn)
    create_box("Bravo_CanalPiso_2", -5.05, -7.75, 0.0006, -4.99, -6.10, 0.0020, mats["cabinet_grey_med"], col_furn)
    # Cajetín eléctrico blanco empotrado + soporte articulado negro de TV en muro Norte (-3.85, -3.16, Z=1.78)
    create_box("Bravo_CajaElec_N", -4.65, -3.17, 1.56, -4.25, -3.145, 2.02, mats["pvc_white"], col_furn)
    create_box("Bravo_TVMount_Base", -3.96, -3.17, 1.70, -3.72, -3.145, 1.88, mats["RecP_Metal_Negro_Mate"], col_furn)
    create_box("Bravo_TVMount_Brazo", -3.88, -3.26, 1.76, -3.80, -3.16, 1.83, mats["RecP_Metal_Negro_Mate"], col_furn)

    # --- Accesorios específicos Aula CHARLIE (CEIL_CHARLIE = 2.60 m — distribución ordenada) ---
    # Escritorio docente caoba con pasacables circular y base negra en NO (3.88, 2.88) mirando Este (+X)
    create_box("Charlie_EscDoc_Top", 3.58, 2.34, 0.725, 4.18, 3.42, 0.755, mats["charlie_desk_wood"], col_furn, uv_tile=0.95)
    create_cyl("Charlie_EscDoc_Grommet", 3.98, 2.52, 0.752, 0.760, 0.028, mats["RecP_Metal_Negro_Mate"], col_furn, segs=18)
    create_box("Charlie_EscDoc_PanelE", 4.12, 2.38, 0.04, 4.15, 3.38, 0.725, mats["RecP_Metal_Negro_Mate"], col_furn)
    create_box("Charlie_EscDoc_SideN", 3.60, 3.37, 0.00, 4.16, 3.40, 0.725, mats["RecP_Metal_Negro_Mate"], col_furn)
    create_box("Charlie_EscDoc_SideS", 3.60, 2.36, 0.00, 4.16, 2.39, 0.725, mats["RecP_Metal_Negro_Mate"], col_furn)
    instance_col("Charlie_SillaDocente", tpls["PA_Tpl_Silla_Escolar"], (3.34, 2.88, 0.0), rot_z=-math.pi / 2, dest_col=col_furn)
    if "PA_Tpl_Lapicero_BK" in tpls:
        instance_col("Charlie_Lapicero", tpls["PA_Tpl_Lapicero_BK"], (3.92, 3.22, 0.755), rot_z=0.0, dest_col=col_furn)
    if "PA_Tpl_Papelera_BK" in tpls:
        instance_col("Charlie_Papelera", tpls["PA_Tpl_Papelera_BK"], (3.34, 3.40, 0.0), rot_z=0.0, dest_col=col_furn)
    # Tablero eléctrico blanco + triángulo amarillo Alto Voltaje + 3 ventanales cegados con cruceta en relieve en muro Sur (foto 11)
    create_box("Charlie_TableroElec_Marco", 4.86, 0.00, 1.32, 5.24, 0.026, 1.76, mats["pvc_white"], col_furn)
    create_box("Charlie_TableroElec_Hoja", 4.90, 0.022, 1.36, 5.20, 0.032, 1.72, mats["white_abs"], col_furn)
    build_graphic_board(
        "Charlie_Aviso_Voltaje",
        TEX_GRAFICA_PA / "aviso_alto_voltaje.png",
        (5.05, 0.005, 1.94),
        (0.0, 1.0),
        0.22,
        0.22,
        col_furn,
        thick=0.004,
    )
    for wi, wx in enumerate((6.25, 7.35, 8.45), start=1):
        m_vc = mats["pvc_white"]
        create_box(f"Charlie_VentCiega_{wi}", wx - 0.44, 0.00, 1.36, wx + 0.44, 0.016, 2.20, mats["Pared_Pintura_Blanca_Cepillada"], col_furn)
        create_box(f"Charlie_VC_{wi}_T", wx - 0.45, 0.014, 2.17, wx + 0.45, 0.034, 2.21, m_vc, col_furn)
        create_box(f"Charlie_VC_{wi}_B", wx - 0.45, 0.014, 1.35, wx + 0.45, 0.034, 1.39, m_vc, col_furn)
        create_box(f"Charlie_VC_{wi}_L", wx - 0.45, 0.014, 1.39, wx - 0.41, 0.034, 2.17, m_vc, col_furn)
        create_box(f"Charlie_VC_{wi}_R", wx + 0.41, 0.014, 1.39, wx + 0.45, 0.034, 2.17, m_vc, col_furn)
        create_box(f"Charlie_VC_{wi}_MH", wx - 0.41, 0.014, 1.76, wx + 0.41, 0.030, 1.795, m_vc, col_furn)
        create_box(f"Charlie_VC_{wi}_MV", wx - 0.018, 0.014, 1.39, wx + 0.018, 0.030, 2.17, m_vc, col_furn)

    # --- Accesorios específicos Aula DELTA (foto 13, CEIL_DELTA = 2.68 m) ---
    # Bajante PVC blanco en esquina SO + carta aeronáutica colgada + silla auxiliar SE + cajetín + protector A/C + tubería horizontal Este
    create_cyl("Delta_Bajante_PVC", 3.26, 19.16, 0.00, spec["CEIL_DELTA"], 0.055, mats["pvc_white"], col_furn, segs=18)
    create_cyl("Delta_Bajante_Acople", 3.26, 19.16, 1.02, 1.12, 0.068, mats["pvc_white"], col_furn, segs=18)
    if MAPA_AERO_PNG.exists():
        build_graphic_board(
            "Delta_Carta_Aeronautica",
            MAPA_AERO_PNG,
            (3.48, 19.18, 1.54),
            (0.0, 1.0),
            0.54,
            0.70,
            col_furn,
            frame_mat=mats["alu_silver"],
            frame_w=0.008,
            thick=0.008,
        )
    instance_col("Delta_SillaAux_SE", tpls["PA_Tpl_Silla_Escolar"], (6.36, 19.44, 0.0), rot_z=0.0, dest_col=col_furn)
    create_box("Delta_CajaElec_E", 6.66, 19.24, 0.92, 6.70, 19.56, 1.28, mats["pvc_white"], col_furn)
    create_box("Delta_ProtectorAC", 6.64, 20.66, 1.94, 6.695, 20.76, 2.08, mats["RecP_Metal_Negro_Mate"], col_furn)
    create_box("Delta_Resalte_E", 6.56, 19.06, 1.76, 6.70, 22.98, 1.80, mats["Pared_Pintura_Blanca_Cepillada"], col_furn)
    create_box("Delta_Tuberia_E1", 6.65, 19.06, 0.16, 6.70, 22.98, 0.21, mats["pvc_white"], col_furn)
    create_box("Delta_Tuberia_E2", 6.65, 19.06, 0.23, 6.70, 22.98, 0.27, mats["RecP_Metal_Negro_Mate"], col_furn)

    # --- Accesorios específicos Aula ECO (CEIL_ECO = 2.46 m — dividida a la mitad en X=-7.00 por pared de madera + frente docente Sur) ---
    # Carpintería de detalle del tabique divisorio de madera (X=-7.00, puerta SW en Y=18.02..18.90): zócalo, corona y tapajuntas verticales
    m_div_trim = mats["puerta_dark_wood"]
    create_box("Eco_DivMad_ZocaloE", -6.952, 18.96, 0.00, -6.942, 23.00, 0.09, m_div_trim, col_furn)
    create_box("Eco_DivMad_ZocaloW", -7.058, 18.96, 0.00, -7.048, 23.00, 0.09, m_div_trim, col_furn)
    create_box("Eco_DivMad_CoronaE", -6.952, 17.90, 2.40, -6.940, 23.00, 2.46, m_div_trim, col_furn)
    create_box("Eco_DivMad_CoronaW", -7.060, 17.90, 2.40, -7.048, 23.00, 2.46, m_div_trim, col_furn)
    for bi_m, by_m in enumerate((19.75, 20.55, 21.35, 22.15), start=1):
        create_box(f"Eco_DivMad_ListonE_{bi_m}", -6.951, by_m - 0.018, 0.09, -6.942, by_m + 0.018, 2.40, m_div_trim, col_furn)
        create_box(f"Eco_DivMad_ListonW_{bi_m}", -7.058, by_m - 0.018, 0.09, -7.049, by_m + 0.018, 2.40, m_div_trim, col_furn)
    # Gabinete metálico amarillo de 2 puertas en esquina NE + rejilla inferior
    create_box("Eco_GabAmarillo_Cuerpo", -1.14, 22.66, 0.72, -0.18, 22.99, 1.60, mats["yellow_cabinet"], col_furn)
    create_box("Eco_GabAmarillo_Ranura", -0.668, 22.650, 0.74, -0.652, 22.665, 1.58, mats["RecP_Metal_Negro_Mate"], col_furn)
    create_box("Eco_Rejilla_NE", -1.12, 22.96, 0.16, -0.20, 22.995, 0.64, mats["metal_grey_frame"], col_furn)
    # 2 Mesones técnicos reales de BlenderKit alineados al muro Norte (X in [-3.98, -1.20], Y in [22.12, 22.94])
    if "PA_Tpl_Meson_Taller_BK" in tpls:
        instance_col("Eco_MesonBK_1", tpls["PA_Tpl_Meson_Taller_BK"], (-3.28, 22.52, 0.0), rot_z=0.0, dest_col=col_furn)
        instance_col("Eco_MesonBK_2", tpls["PA_Tpl_Meson_Taller_BK"], (-1.90, 22.52, 0.0), rot_z=0.0, dest_col=col_furn)
    else:
        create_box("Eco_MesonNegro_Top1", -3.95, 22.14, 0.725, -2.57, 22.95, 0.760, mats["RecP_Metal_Negro_Mate"], col_furn)
        create_box("Eco_MesonNegro_Top2", -2.55, 22.14, 0.725, -1.16, 22.95, 0.760, mats["RecP_Metal_Negro_Mate"], col_furn)
    # Pendón cuadrado IUAC bajo el Split A/C Norte (-4.55) + ventanillas altas del muro Norte del salón Este
    build_graphic_board(
        "Eco_Banner_IUAC",
        TEX_GRAFICA_PA / "banner_iuac_cuadrado.png",
        (-4.55, 22.98, 1.72),
        (0.0, -1.0),
        0.56,
        0.56,
        col_furn,
        frame_mat=mats["alu_silver"],
        frame_w=0.010,
        thick=0.008,
    )
    create_box("Eco_Ventanilla_Alta_N", -3.80, 22.97, 2.04, -2.00, 22.995, 2.28, mats["alu_silver"], col_furn)
    create_box("Eco_Ventanilla_Vidrio_N", -3.76, 22.964, 2.07, -2.04, 22.974, 2.25, mats["Puerta_BK_Vidrio_Esmerilado"], col_furn)
    create_box("Eco_Vent_Oscura_N", -6.55, 22.965, 2.04, -5.85, 22.995, 2.32, mats["RecP_Metal_Negro_Mate"], col_furn)
    # Frente docente en la pared Sur (pizarra principal en -3.60, escritorio metálico y silla mirando +Y Norte hacia los alumnos)
    instance_col("Eco_EscritorioDocente_Metal", tpls["PA_Tpl_Escritorio_Metal_Eco"], (-1.05, 18.88, 0.0), rot_z=math.pi, dest_col=col_furn)
    eco_chair_tpl = tpls.get("Silla_Docente_Aula", tpls["PA_Tpl_Silla_Giratoria_Negra"])
    instance_col("Eco_SillaDocente", eco_chair_tpl, (-1.22, 18.28, 0.0), rot_z=math.pi, dest_col=col_furn)
    if "PA_Tpl_Lapicero_BK" in tpls:
        instance_col("Eco_Lapicero", tpls["PA_Tpl_Lapicero_BK"], (-0.68, 18.86, 0.760), rot_z=0.0, dest_col=col_furn)
    if "PA_Tpl_Carpetas_BK" in tpls:
        instance_col("Eco_Carpeta_Doc", tpls["PA_Tpl_Carpetas_BK"], (-0.60, 19.04, 0.760), rot_z=math.pi / 2, dest_col=col_furn)
    if "PA_Tpl_Papelera_BK" in tpls:
        instance_col("Eco_Papelera", tpls["PA_Tpl_Papelera_BK"], (-0.38, 18.28, 0.0), rot_z=0.0, dest_col=col_furn)
    # Mapas y láminas didácticas flanqueando la pizarra en muro Sur (Y=17.91) y sobre la pared divisoria de madera (X=-6.94)
    if MAPA_AERO_PNG.exists():
        build_graphic_board("Eco_Mapa_S2", MAPA_AERO_PNG, (-5.35, 17.91, 1.54), (0.0, 1.0), 0.92, 0.70, col_furn, frame_mat=mats["alu_silver"], frame_w=0.010)
        build_graphic_board("Eco_Mapa_Div1", MAPA_AERO_PNG, (-6.940, 20.15, 1.52), (1.0, 0.0), 0.70, 0.54, col_furn, frame_mat=mats["alu_silver"], frame_w=0.010)
        build_graphic_board("Eco_Mapa_W1", MAPA_AERO_PNG, (-13.99, 20.45, 1.54), (1.0, 0.0), 0.92, 0.70, col_furn, frame_mat=mats["alu_silver"], frame_w=0.010)
    build_graphic_board("Eco_LaminaAmarilla_S1", TEX_GRAFICA_PA / "lamina_amarilla_eco.png", (-2.05, 17.91, 1.54), (0.0, 1.0), 0.68, 0.90, col_furn, frame_mat=mats["alu_silver"], frame_w=0.010)
    build_graphic_board("Eco_LaminaAmarilla_Div2", TEX_GRAFICA_PA / "lamina_amarilla_eco.png", (-6.940, 21.75, 1.52), (1.0, 0.0), 0.62, 0.84, col_furn, frame_mat=mats["alu_silver"], frame_w=0.010)
    # Pizarra secundaria ordenada en la pared Sur del salón anexo Oeste (post-división)
    build_framed_whiteboard("Eco_Pizarra_AnexoOeste", (-10.90, 17.91, 1.54), 0.0, 1.80, 1.05, "wood", mats, col_furn)

    # ------------------------------------------------------------------
    # 2. ZONA 3 — OFICINA JEFATURA DE NÚCLEO (X in [-20.00, -18.00], Y in [-5.80, -3.15], CEIL_JEF=2.32 m)
    #    Replicado 1:1 según fotos 02_jefatura_1.jpeg y 03_jefatura_2.jpeg
    # ------------------------------------------------------------------
    # Franja de baldosas beige lisas junto al muro Este (foto 03_jefatura_2.jpeg izquierda)
    create_box("Jef_Franja_Piso_Este", -18.52, -5.78, 0.0008, -18.00, -3.35, 0.0022, mats["jef_beige_strip"], col_furn)
    # Escritorio institucional naranja/terracota con canto gris y patas metálicas grises en T invertida
    create_box("Jef_Desk_Top", -19.73, -4.90, 0.724, -18.51, -4.26, 0.752, mats["terracotta_desk"], col_furn)
    create_box("Jef_Desk_EdgeF", -19.735, -4.262, 0.724, -18.505, -4.250, 0.752, mats["metal_grey_frame"], col_furn)
    create_box("Jef_Desk_EdgeB", -19.735, -4.910, 0.724, -18.505, -4.898, 0.752, mats["metal_grey_frame"], col_furn)
    create_box("Jef_Desk_EdgeL", -19.740, -4.910, 0.724, -19.728, -4.250, 0.752, mats["metal_grey_frame"], col_furn)
    create_box("Jef_Desk_EdgeR", -18.512, -4.910, 0.724, -18.500, -4.250, 0.752, mats["metal_grey_frame"], col_furn)
    create_box("Jef_Desk_Modesty", -19.66, -4.34, 0.24, -18.58, -4.315, 0.724, mats["terracotta_desk"], col_furn)
    for lx in (-19.66, -18.58):
        create_cyl(f"Jef_Desk_Col_{lx:.2f}", lx, -4.58, 0.04, 0.724, 0.026, mats["metal_grey_frame"], col_furn, segs=18)
        create_box(f"Jef_Desk_Foot_{lx:.2f}", lx - 0.030, -4.86, 0.00, lx + 0.030, -4.30, 0.042, mats["metal_grey_frame"], col_furn)
    # Accesorios de escritorio ordenados (bandeja de documentos, lapicero y carpeta BlenderKit) + papelera metálica
    if "PA_Tpl_BandejaDoc_BK" in tpls:
        instance_col("Jef_BandejaDoc", tpls["PA_Tpl_BandejaDoc_BK"], (-18.74, -4.60, 0.752), rot_z=0.0, dest_col=col_furn)
    if "PA_Tpl_Lapicero_BK" in tpls:
        instance_col("Jef_Lapicero", tpls["PA_Tpl_Lapicero_BK"], (-19.52, -4.44, 0.752), rot_z=0.0, dest_col=col_furn)
    if "PA_Tpl_Carpetas_BK" in tpls:
        instance_col("Jef_Carpeta_Desk", tpls["PA_Tpl_Carpetas_BK"], (-19.58, -4.74, 0.752), rot_z=math.pi / 2, dest_col=col_furn)
    if "PA_Tpl_Papelera_BK" in tpls:
        instance_col("Jef_Papelera", tpls["PA_Tpl_Papelera_BK"], (-19.72, -5.24, 0.0), rot_z=0.0, dest_col=col_furn)
    # Silla ejecutiva negra centrada tras el escritorio mirando +Y (frente local Coord_Tpl_chair_exec es -Y -> rot_z=pi)
    instance_col("Jef_SillaEjecutiva", tpls["Coord_Tpl_chair_exec"], (-19.12, -5.18, 0.0), rot_z=math.pi, dest_col=col_furn)
    # 2 Sillas de visita alineadas ortogonalmente (centrada frente al escritorio + pegada limpiamente al muro Este)
    instance_col("Jef_SillaVis_Frente", tpls["PA_Tpl_Silla_Escolar"], (-19.12, -3.92, 0.0), rot_z=math.pi, dest_col=col_furn)
    instance_col("Jef_SillaVis_Este", tpls["PA_Tpl_Silla_Escolar"], (-18.24, -4.85, 0.0), rot_z=math.pi / 2, dest_col=col_furn)
    # Pizarra aluminio con notas (muro Sur izquierda vista desde puerta) + Logos 3D INAC/IUAC escalonados (muro Sur derecha)
    build_framed_whiteboard(
        "Jef_Pizarra",
        (-18.58, -5.79, 1.50),
        0.0,
        1.06,
        0.72,
        "alu",
        mats,
        col_furn,
        tex_path=TEX_GRAFICA_PA / "pizarra_notas_jefatura.png",
    )
    if "Logos_Recepcion_3D" in tpls:
        instance_col("Jef_Logos_INAC_IUAC", tpls["Logos_Recepcion_3D"], (-19.50, -5.79, 1.62), rot_z=math.pi, scale=(0.30, 0.30, 0.30), dest_col=col_furn)
    # Afiche tricolor IUAC / IMA / ICA / CTA / ETA en muro Este
    build_graphic_board(
        "Jef_Poster_IUAC",
        TEX_GRAFICA_PA / "poster_jefatura_iuac.png",
        (-18.01, -4.50, 1.54),
        (-1.0, 0.0),
        0.52,
        0.76,
        col_furn,
        thick=0.008,
    )
    # Tablero blanco eléctrico y canaleta vertical ordenada en muro Oeste (sin cables sueltos en el piso)
    create_box("Jef_CajaOeste", -19.99, -4.85, 1.72, -19.86, -4.45, 2.02, mats["white_abs"], col_furn)
    create_box("Jef_CanaletaOeste", -19.995, -4.66, 0.36, -19.97, -4.62, 1.72, mats["pvc_white"], col_furn)
    create_box("Jef_AvisoOeste_1", -19.995, -3.96, 1.56, -19.985, -3.70, 1.84, mats["pvc_white"], col_furn)
    create_box("Jef_AvisoOeste_2", -19.995, -3.96, 1.24, -19.985, -3.70, 1.52, mats["pvc_white"], col_furn)
    create_box("Jef_TomaOeste", -19.995, -4.68, 0.30, -19.96, -4.56, 0.42, mats["white_abs"], col_furn)

    # ------------------------------------------------------------------
    # 3. ZONA 4 — BAÑO DE USO MÚLTIPLE (X in [-16.50, -14.60], Y in [-5.80, -3.15])
    #    Replicado fielmente según fotos reales 19_bano_1.jpeg y 20_bano_2.jpeg
    # ------------------------------------------------------------------
    m_bath_tile = mats["pared_bano_blanca"]
    m_chrome = mats["chrome"]
    m_mirror = mats["mirror"]
    m_alu_s = mats["alu_silver"]
    m_cer = mats["ceramic_wc"]
    m_pvc = mats["pvc_white"]
    m_curt = mats["bath_curtain"]

    # 3A. Ducha en esquina NO (X in [-16.50, -15.51], Y in [-4.42, -3.15]) con MURETE MACIZO CERÁMICO (foto 20 derecha)
    create_box("Bano_Ducha_Murete_Este", -15.63, -4.42, 0.00, -15.51, -3.15, 2.08, m_bath_tile, col_bano, uv_tile=TILE_BATH)
    create_box("Bano_Ducha_Brocal_Sur",  -16.50, -4.42, 0.00, -15.51, -4.30, 0.11, m_bath_tile, col_bano, uv_tile=TILE_BATH)
    # Desagüe y regadera cromada en muro Oeste (X = -16.50, Y = -3.78)
    create_cyl("Bano_Ducha_Desague", -16.06, -3.78, 0.00, 0.008, 0.055, m_chrome, col_bano, segs=18)
    create_box("Bano_Ducha_Mezcladora", -16.50, -3.85, 1.08, -16.44, -3.71, 1.20, m_chrome, col_bano)
    create_box("Bano_Ducha_Brazo", -16.50, -3.80, 2.08, -16.22, -3.76, 2.11, m_chrome, col_bano)
    create_cyl("Bano_Ducha_Regadera", -16.22, -3.78, 2.02, 2.08, 0.09, m_chrome, col_bano, segs=24)

    # 3B. Lavamanos blanco de porcelana SUSPENDIDO en muro Este (X = -14.61, Y = -3.96) + sifón PVC blanco (foto 20 izq.)
    assert OVAL_SINK_BLEND.exists(), f"Falta modelo de lavamanos: {OVAL_SINK_BLEND}"
    sink_keep = {"Oval washbasin .white.", "Faucet ", "Faucet - foot", "lower sink drain", "upper sink drain"}
    with bpy.data.libraries.load(str(OVAL_SINK_BLEND.resolve()), link=False) as (df_s, dt_s):
        dt_s.objects = [n for n in df_s.objects if n in sink_keep]
    sink_objs = [o for o in dt_s.objects if o is not None and o.type == "MESH"]
    rot_sink = Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Diagonal((1.12, 1.08, 1.12, 1.0))
    for o in sink_objs:
        o.parent = None
        o.matrix_world = rot_sink @ o.matrix_world
        o.data.use_auto_smooth = True
        o.data.materials.clear()
        o.data.materials.append(m_cer if "washbasin" in o.name.lower() else m_chrome)
        link_only(o, col_bano)
    bpy.context.view_layer.update()
    basin_ob = next(o for o in sink_objs if "washbasin" in o.name.lower())
    b_pts = [basin_ob.matrix_world @ v.co for v in basin_ob.data.vertices]
    b_dx = -14.609 - max(p.x for p in b_pts)
    b_dy = -3.96 - 0.5 * (min(p.y for p in b_pts) + max(p.y for p in b_pts))
    b_dz = 0.83 - max(p.z for p in b_pts)
    for o in sink_objs:
        o.location += Vector((b_dx, b_dy, b_dz))
        o.name = f"Bano_LavSusp_{o.name.strip().replace(' ', '_')}"
    bpy.context.view_layer.update()
    b_pts2 = [basin_ob.matrix_world @ v.co for v in basin_ob.data.vertices]
    siphon_x = 0.5 * (min(p.x for p in b_pts2) + max(p.x for p in b_pts2))
    siphon_top = min(p.z for p in b_pts2) + 0.02
    # Sifón expuesto de PVC blanco en U bajo el lavamanos (foto 20 esquina inferior izquierda)
    create_cyl("Bano_Lav_Sifon_Vert", siphon_x, -3.96, 0.49, siphon_top, 0.019, m_pvc, col_bano, segs=18)
    create_cyl("Bano_Lav_Sifon_Vaso", siphon_x, -3.96, 0.42, 0.51, 0.030, m_pvc, col_bano, segs=20)
    pipe_len = max(0.05, -14.609 - siphon_x)
    bm_p = bmesh.new()
    bmesh.ops.create_cone(bm_p, cap_ends=True, segments=18, radius1=0.020, radius2=0.020, depth=pipe_len)
    me_p = bpy.data.meshes.new("Bano_Lav_Sifon_Horiz_m")
    bm_p.to_mesh(me_p)
    bm_p.free()
    me_p.materials.append(m_pvc)
    ob_p = bpy.data.objects.new("Bano_Lav_Sifon_Horiz", me_p)
    ob_p.location = (siphon_x + 0.5 * pipe_len, -3.96, 0.48)
    ob_p.rotation_euler = (0.0, math.pi / 2, 0.0)
    link_only(ob_p, col_bano)
    create_box("Bano_Lav_Sifon_Roseta", -14.622, -3.995, 0.445, -14.609, -3.925, 0.515, m_pvc, col_bano)

    # Portapapel cerámico blanco empotrado entre lavamanos y poceta (foto 20)
    create_box("Bano_Portapapel_Ceram", -14.635, -4.60, 0.72, -14.609, -4.44, 0.86, m_cer, col_bano)
    create_cyl("Bano_Portapapel_Rollo", -14.645, -4.52, 0.74, 0.84, 0.042, m_pvc, col_bano, segs=18)

    # Espejo rectangular con marco fino plateado cabalgando sobre mármol/pintura (foto 20 izquierda)
    create_box("Bano_Espejo_Marco", -14.624, -4.32, 1.10, -14.609, -3.62, 1.84, m_alu_s, col_bano)
    create_box("Bano_Espejo_Vidrio", -14.629, -4.295, 1.125, -14.622, -3.645, 1.815, m_mirror, col_bano)

    # 3C. Inodoro / Poceta blanca de porcelana de 2 piezas (wc_toilet_v36.blend) en muro Este Y = -5.06 (foto 20)
    assert WC_TOILET_BLEND.exists(), f"Falta modelo WC: {WC_TOILET_BLEND}"
    wc_keep = {"toilet2", "toilet2.001", "Button"}
    with bpy.data.libraries.load(str(WC_TOILET_BLEND.resolve()), link=False) as (df_w, dt_w):
        dt_w.objects = [n for n in df_w.objects if n in wc_keep]
    wc_objs = [o for o in dt_w.objects if o is not None and o.type == "MESH"]
    rot_wc = Matrix.Rotation(-math.pi / 2, 4, "Z")
    for o in wc_objs:
        o.parent = None
        o.matrix_world = rot_wc @ o.matrix_world
        o.data.use_auto_smooth = True
        o.data.materials.clear()
        o.data.materials.append(m_chrome if o.name == "Button" else m_cer)
        link_only(o, col_bano)
    bpy.context.view_layer.update()
    wc_pts = [o.matrix_world @ v.co for o in wc_objs for v in o.data.vertices]
    wc_dx = -14.611 - max(p.x for p in wc_pts)
    wc_dy = -5.06 - 0.5 * (min(p.y for p in wc_pts) + max(p.y for p in wc_pts))
    wc_dz = 0.00 - min(p.z for p in wc_pts)
    for o in wc_objs:
        o.location += Vector((wc_dx, wc_dy, wc_dz))
        o.name = f"Bano_WC_Real_{o.name}"

    # 3D. Urinario blanco suspendido de porcelana en muro Sur (mojave_urinal_bk.blend, X=-15.72, Y=-5.796, foto 20)
    assert URINAL_BLEND.exists(), f"Falta modelo urinario: {URINAL_BLEND}"
    with bpy.data.libraries.load(str(URINAL_BLEND.resolve()), link=False) as (df_u, dt_u):
        dt_u.objects = [n for n in df_u.objects if n == "Urinal"]
    ur_objs = [o for o in dt_u.objects if o is not None and o.type == "MESH"]
    assert ur_objs, "No se encontró malla 'Urinal' en mojave_urinal_bk.blend"
    ur_ob = ur_objs[0]
    ur_ob.parent = None
    ur_ob.name = "Bano_Urinario_Sur"
    ur_ob.location = (-15.72, -5.796, 0.88)
    ur_ob.rotation_euler = (0.0, 0.0, math.pi)
    ur_ob.scale = (0.86, 0.84, 0.70)
    ur_ob.data.use_auto_smooth = True
    for mi in range(len(ur_ob.data.materials)):
        ur_ob.data.materials[mi] = m_chrome if mi == 1 else m_cer
    if not ur_ob.data.materials:
        ur_ob.data.materials.append(m_cer)
    link_only(ur_ob, col_bano)
    # Válvula cromada superior + sifón/desagüe expuesto de PVC blanco bajo el urinario (foto 20)
    create_cyl("Bano_Urin_Valvula", -15.72, -5.755, 0.88, 0.935, 0.016, m_chrome, col_bano, segs=16)
    create_cyl("Bano_Urin_Sifon_V", -15.72, -5.705, 0.31, 0.445, 0.018, m_pvc, col_bano, segs=16)
    create_cyl("Bano_Urin_Sifon_U", -15.72, -5.705, 0.295, 0.34, 0.026, m_pvc, col_bano, segs=16)
    bm_up = bmesh.new()
    bmesh.ops.create_cone(bm_up, cap_ends=True, segments=16, radius1=0.018, radius2=0.018, depth=0.10)
    me_up = bpy.data.meshes.new("Bano_Urin_Sifon_H_m")
    bm_up.to_mesh(me_up)
    bm_up.free()
    me_up.materials.append(m_pvc)
    ob_up = bpy.data.objects.new("Bano_Urin_Sifon_H", me_up)
    ob_up.location = (-15.72, -5.748, 0.335)
    ob_up.rotation_euler = (math.pi / 2, 0.0, 0.0)
    link_only(ob_up, col_bano)

    # 3E. Cortina blanca plisada translúcida + tubo cromado sobre ventana alta Sur (foto 20 arriba derecha)
    bm_rod = bmesh.new()
    bmesh.ops.create_cone(bm_rod, cap_ends=True, segments=16, radius1=0.008, radius2=0.008, depth=1.20)
    me_rod = bpy.data.meshes.new("Bano_Cortina_Tubo_m")
    bm_rod.to_mesh(me_rod)
    bm_rod.free()
    me_rod.materials.append(m_chrome)
    ob_rod = bpy.data.objects.new("Bano_Cortina_Tubo", me_rod)
    ob_rod.location = (-15.88, -5.755, 2.535)
    ob_rod.rotation_euler = (0.0, math.pi / 2, 0.0)
    link_only(ob_rod, col_bano)

    n_cols, n_rows = 48, 10
    cx1, cx2 = -16.46, -15.30
    cz1, cz2 = 1.76, 2.525
    bm_ct = bmesh.new()
    grid_v = []
    for ri in range(n_rows + 1):
        vf = ri / n_rows
        zv = cz1 + vf * (cz2 - cz1)
        row_v = []
        for ci in range(n_cols + 1):
            uf = ci / n_cols
            xv = cx1 + uf * (cx2 - cx1)
            # Pliegues orgánicos más marcados en la caída inferior, más recogidos arriba en el tubo
            amp = 0.015 + 0.014 * (1.0 - vf)
            yv = -5.755 + amp * math.sin(uf * 8.5 * 2.0 * math.pi) + 0.006 * math.sin(vf * math.pi)
            row_v.append(bm_ct.verts.new((xv, yv, zv)))
        grid_v.append(row_v)
    for ri in range(n_rows):
        for ci in range(n_cols):
            bm_ct.faces.new((grid_v[ri][ci], grid_v[ri][ci + 1], grid_v[ri + 1][ci + 1], grid_v[ri + 1][ci]))
    bmesh.ops.recalc_face_normals(bm_ct, faces=bm_ct.faces)
    me_ct = bpy.data.meshes.new("Bano_Cortina_Sur_m")
    bm_ct.to_mesh(me_ct)
    bm_ct.free()
    for p in me_ct.polygons:
        p.use_smooth = True
    me_ct.materials.append(m_curt)
    ob_ct = bpy.data.objects.new("Bano_Cortina_Sur", me_ct)
    link_only(ob_ct, col_bano)

    # ------------------------------------------------------------------
    # 4. ZONA 5 — COORDINACIÓN ACADÉMICA (X in [-20.00, -15.50], Y in [0.15, 4.00], CEIL_HIGH=3.70 m)
    #    Replicado 1:1 según fotos 04_coordinacion_1.jpeg y 05_coordinacion_2.jpeg
    # ------------------------------------------------------------------
    m_wall_w = mats["Pared_Pintura_Blanca_Cepillada"]
    # 4A. Trasdosado interior blanco en muro Oeste (X in [-20.00, -19.85]) con 3 nichos empotrados (Z=1.28..2.12 m)
    z_ch = spec["CEIL_HIGH"]
    create_box("Coord_Nicho_BandaInf", -20.00, 0.16, 0.00, -19.85, 3.99, 1.28, m_wall_w, col_furn, uv_tile=TILE_WALL)
    create_box("Coord_Nicho_BandaSup", -20.00, 0.16, 2.12, -19.85, 3.99, z_ch, m_wall_w, col_furn, uv_tile=TILE_WALL)
    for pi_n, (ny1, ny2) in enumerate(((0.16, 1.05), (1.70, 2.02), (2.72, 3.02), (3.68, 3.99)), start=1):
        create_box(f"Coord_Nicho_Pilar_{pi_n}", -20.00, ny1, 1.28, -19.85, ny2, 2.12, m_wall_w, col_furn, uv_tile=TILE_WALL)
    # Contenido ordenado de los 3 nichos: libros reales BK rectos en Nicho 1, Split A/C Midea real sobre Nicho 2, 2 plantas reales en Nicho 3
    if "PA_Tpl_Libros_BK" in tpls:
        instance_col("Coord_Nicho1_Libros", tpls["PA_Tpl_Libros_BK"], (-19.92, 1.38, 1.285), rot_z=-math.pi / 2, dest_col=col_furn)
    else:
        for bi, (by, col_b) in enumerate(((1.32, mats["cabinet_grey_light"]), (1.36, mats["pvc_white"]), (1.40, mats["RecP_Metal_Negro_Mate"])), start=1):
            create_box(f"Coord_Nicho1_Carpeta_{bi}", -19.98, by - 0.015, 1.285, -19.86, by + 0.015, 1.56, col_b, col_furn)
    instance_col("Coord_SplitAC_Oeste", tpls["PA_Tpl_Split_AC"], (-19.84, 2.37, 2.42), rot_z=-math.pi / 2, dest_col=col_furn)
    create_box("Coord_ProtectorAC", -19.85, 2.52, 2.04, -19.79, 2.60, 2.14, mats["RecP_Metal_Negro_Mate"], col_furn)
    if "PA_Tpl_Planta_Maceta_Peq" in tpls:
        instance_col("Coord_Nicho3_PlantaReal_1", tpls["PA_Tpl_Planta_Maceta_Peq"], (-19.92, 3.18, 1.285), rot_z=0.3, scale=(0.62, 0.62, 0.62), dest_col=col_furn)
        instance_col("Coord_Nicho3_PlantaReal_2", tpls["PA_Tpl_Planta_Maceta_Peq"], (-19.92, 3.52, 1.285), rot_z=2.1, scale=(0.56, 0.56, 0.68), dest_col=col_furn)
    else:
        for mp_i, my_p in enumerate((3.18, 3.52), start=1):
            create_cyl(f"Coord_Nicho3_Maceta_{mp_i}", -19.92, my_p, 1.285, 1.40, 0.045, mats["plant_pot_clay"], col_furn, segs=14)
            create_cyl(f"Coord_Nicho3_Planta_{mp_i}", -19.92, my_p, 1.40, 1.62, 0.055, mats["plant_leaf_green"], col_furn, segs=10)

    # 4B. Mampara / cubículo de madera miel en esquina SO + 2 sillas giratorias azul cobalto reales de BlenderKit ordenadas
    create_box("Coord_Cubiculo_Norte", -19.84, 1.20, 0.00, -18.72, 1.26, 1.44, mats["cubicle_honey_wood"], col_furn, uv_tile=1.0)
    create_box("Coord_Cubiculo_Este",  -18.78, 0.30, 0.00, -18.72, 1.20, 1.44, mats["cubicle_honey_wood"], col_furn, uv_tile=1.0)
    create_box("Coord_Cubiculo_Mesa",  -19.82, 0.35, 0.72, -18.79, 1.18, 0.75, mats["cubicle_honey_wood"], col_furn, uv_tile=1.0)
    instance_col("Coord_SillaAzul_1", tpls["PA_Tpl_Silla_Giratoria_Azul"], (-19.30, 1.66, 0.0), rot_z=math.pi, dest_col=col_furn)
    instance_col("Coord_SillaAzul_2", tpls["PA_Tpl_Silla_Giratoria_Azul"], (-18.42, 1.66, 0.0), rot_z=math.pi, dest_col=col_furn)

    # 4C. Gabinete bajo de oficina real de BlenderKit contra muro Oeste + Impresora Brother centrada
    if "PA_Tpl_Cabinet_Low_BK" in tpls:
        instance_col("Coord_GabGris_Cuerpo", tpls["PA_Tpl_Cabinet_Low_BK"], (-19.62, 2.38, 0.0), rot_z=-math.pi / 2, dest_col=col_furn)
        imp_z = 1.00
    else:
        create_box("Coord_GabGris_Cuerpo", -19.84, 1.96, 0.00, -19.40, 2.80, 1.02, mats["cabinet_grey_med"], col_furn)
        create_box("Coord_GabGris_Ranura", -19.402, 2.375, 0.04, -19.392, 2.385, 0.98, mats["RecP_Metal_Negro_Mate"], col_furn)
        imp_z = 1.02
    instance_col("Coord_Impresora", tpls["Template_Printer_Brother"], (-19.62, 2.38, imp_z), rot_z=-math.pi / 2, dest_col=col_furn)

    # 4D. Estación NO ordenada: escritorio marmoleado + monitor Dell + teclado + silla ejecutiva remetida mirando monitor
    create_box("Coord_DeskNO_Top", -19.56, 3.06, 0.725, -18.74, 3.62, 0.754, mats["puerta_marmol"], col_furn, uv_tile=0.9)
    for lx in (-19.53, -18.77):
        for ly in (3.09, 3.59):
            create_box(f"Coord_DeskNO_L_{lx:.2f}_{ly:.2f}", lx - 0.015, ly - 0.015, 0.0, lx + 0.015, ly + 0.015, 0.725, mats["RecP_Metal_Negro_Mate"], col_furn)
    create_box("Coord_DeskNO_Shelf", -19.52, 3.12, 0.56, -18.78, 3.58, 0.585, mats["cabinet_grey_med"], col_furn)
    create_box("Coord_DeskNO_Mod", -19.52, 3.58, 0.42, -18.78, 3.60, 0.725, mats["cabinet_grey_light"], col_furn)
    instance_col("Coord_Monitor_NO", tpls["Coord_Tpl_monitor_dell_24"], (-19.16, 3.44, 0.754), rot_z=0.0, dest_col=col_furn)
    instance_col("Coord_Teclado_NO", tpls["Coord_Tpl_keyboard_mouse_black"], (-19.16, 3.22, 0.754), rot_z=0.0, dest_col=col_furn)
    instance_col("Coord_SillaExec_NO", tpls["Coord_Tpl_chair_exec"], (-19.16, 2.74, 0.0), rot_z=math.pi, dest_col=col_furn)
    instance_col("Coord_SillaAux_NO", tpls["Coord_Tpl_chair_visitor_alt"], (-18.42, 3.34, 0.0), rot_z=math.pi / 2, dest_col=col_furn)

    # 4E. Estación Centro-Norte ordenada: escritorio madera + laptop 14" aluminio BK + bandeja/lapicero + silla real 56K-vert
    create_box("Coord_DeskC_Top", -18.06, 2.18, 0.725, -17.44, 3.34, 0.755, mats["pupitre_wood"], col_furn, uv_tile=0.95)
    for ly in (2.28, 3.24):
        create_box(f"Coord_DeskC_Col_{ly:.2f}", -17.79, ly - 0.032, 0.04, -17.71, ly + 0.032, 0.725, mats["RecP_Metal_Negro_Mate"], col_furn)
        create_box(f"Coord_DeskC_Foot_{ly:.2f}", -18.04, ly - 0.028, 0.00, -17.46, ly + 0.028, 0.042, mats["RecP_Metal_Negro_Mate"], col_furn)
    if "PA_Tpl_Laptop_14" in tpls:
        instance_col("Coord_DeskC_Laptop", tpls["PA_Tpl_Laptop_14"], (-17.74, 2.76, 0.755), rot_z=math.pi / 2, dest_col=col_furn)
    else:
        create_box("Coord_DeskC_Laptop", -17.88, 2.64, 0.755, -17.60, 2.90, 0.772, mats["alu_silver"], col_furn)
    if "PA_Tpl_BandejaDoc_BK" in tpls:
        instance_col("Coord_DeskC_Bandeja", tpls["PA_Tpl_BandejaDoc_BK"], (-17.78, 2.38, 0.755), rot_z=-math.pi / 2, dest_col=col_furn)
    if "PA_Tpl_Lapicero_BK" in tpls:
        instance_col("Coord_DeskC_Lapicero", tpls["PA_Tpl_Lapicero_BK"], (-17.84, 3.16, 0.755), rot_z=0.0, dest_col=col_furn)
    if "PA_Tpl_Carpetas_BK" in tpls:
        instance_col("Coord_DeskC_Carpeta", tpls["PA_Tpl_Carpetas_BK"], (-17.64, 3.18, 0.755), rot_z=0.0, dest_col=col_furn)
    if "PA_Tpl_Papelera_BK" in tpls:
        instance_col("Coord_Papelera", tpls["PA_Tpl_Papelera_BK"], (-17.32, 3.48, 0.0), rot_z=0.0, dest_col=col_furn)
    coord_c_chair = tpls.get("Silla_Docente_Aula", tpls["PA_Tpl_Silla_Giratoria_Negra"])
    coord_c_rot = -math.pi / 2 if coord_c_chair is tpls.get("Silla_Docente_Aula") else math.pi / 2
    instance_col("Coord_SillaNegra_C", coord_c_chair, (-17.16, 2.76, 0.0), rot_z=coord_c_rot, dest_col=col_furn)

    # 4F. Locker metálico doble real de BlenderKit pegado al muro Este (puertas cerradas, tope despejado)
    if "PA_Tpl_Locker_BK" in tpls:
        instance_col("Coord_LockerNE_Cuerpo", tpls["PA_Tpl_Locker_BK"], (-15.82, 3.09, 0.0), rot_z=math.pi / 2, dest_col=col_furn)
    else:
        create_box("Coord_LockerNE_Cuerpo", -16.08, 2.62, 0.00, -15.58, 3.54, 1.88, mats["cabinet_grey_light"], col_furn)
        create_box("Coord_LockerNE_Ranura", -16.086, 3.075, 0.04, -16.076, 3.085, 1.84, mats["RecP_Metal_Negro_Mate"], col_furn)

    # 4G. Estación de Café y Agua potable contra muro Este (-15.86, 1.95)
    create_box("Coord_Cafe_MesaTop", -16.12, 1.38, 0.755, -15.62, 2.54, 0.785, mats["cabinet_grey_light"], col_furn)
    for lx in (-16.10, -15.64):
        for ly in (1.40, 2.52):
            create_box(f"Coord_Cafe_Leg_{lx:.2f}_{ly:.2f}", lx - 0.015, ly - 0.015, 0.0, lx + 0.015, ly + 0.015, 0.755, mats["RecP_Metal_Negro_Mate"], col_furn)
    if "Coord_Tpl_Microondas_BK" in tpls:
        instance_col("Coord_Microondas", tpls["Coord_Tpl_Microondas_BK"], (-15.84, 2.24, 0.785), rot_z=math.pi / 2, dest_col=col_furn)
        # Mantel azul + botella deportiva negra alta con franjas blancas + 3 tazas encima del microondas (foto 05 esquina inf. derecha)
        create_box("Coord_Mantel_Azul", -16.02, 2.02, 1.071, -15.66, 2.46, 1.078, mats["chair_blue_fabric"], col_furn)
        create_cyl("Coord_Termo_Negro", -15.80, 2.34, 1.078, 1.35, 0.042, mats["RecP_Metal_Negro_Mate"], col_furn, segs=18)
        create_cyl("Coord_Termo_Franja", -15.80, 2.34, 1.18, 1.22, 0.0435, mats["pvc_white"], col_furn, segs=18)
        if "Coord_Tpl_coffee_mug" in tpls:
            instance_col("Coord_Taza_1", tpls["Coord_Tpl_coffee_mug"], (-15.90, 2.14, 1.078), rot_z=0.4, dest_col=col_furn)
            instance_col("Coord_Taza_2", tpls["Coord_Tpl_coffee_mug"], (-15.76, 2.18, 1.078), rot_z=1.2, dest_col=col_furn)
            instance_col("Coord_Taza_3", tpls["Coord_Tpl_coffee_mug"], (-15.86, 2.26, 1.078), rot_z=2.3, dest_col=col_furn)
    if "Coord_Tpl_Cafetera_BK" in tpls:
        instance_col("Coord_Cafetera", tpls["Coord_Tpl_Cafetera_BK"], (-15.86, 1.84, 0.785), rot_z=math.pi / 2, dest_col=col_furn)
    instance_col("Coord_Botellon_Agua", tpls["PA_Tpl_Botellon_Azul"], (-15.86, 1.54, 0.785), rot_z=0.0, dest_col=col_furn)

    # 4H. Aplique luminoso circular de pared en muro Norte + canaleta vertical y horizontal blanca (foto 05 fondo)
    create_box("Coord_Canaleta_N", -18.07, 3.98, 0.35, -18.03, 4.00, 2.38, mats["pvc_white"], col_furn)
    create_box("Coord_Canaleta_HorizN", -19.50, 3.98, 0.44, -18.03, 4.00, 0.47, mats["pvc_white"], col_furn)
    bm_ap = bmesh.new()
    bmesh.ops.create_cone(bm_ap, cap_ends=True, segments=24, radius1=0.11, radius2=0.11, depth=0.035)
    me_ap = bpy.data.meshes.new("Coord_ApliqueN_m")
    bm_ap.to_mesh(me_ap)
    bm_ap.free()
    me_ap.materials.append(mats["led_panel_neutral"])
    ob_ap = bpy.data.objects.new("Coord_Aplique_Norte", me_ap)
    ob_ap.location = (-18.05, 3.975, 2.42)
    ob_ap.rotation_euler = (math.pi / 2, 0.0, 0.0)
    link_only(ob_ap, col_furn)

    # ------------------------------------------------------------------
    # 5. ZONA 9 — DEPÓSITO 1 Y DEPÓSITO 2 (ALMACENAMIENTO INSTITUCIONAL ORDENADO CON BLENDERKIT)
    # ------------------------------------------------------------------
    # --- 5A. DEPÓSITO 1 (X in [3.00, 7.30], Y in [10.15, 12.85], CEIL_DEP1=3.05 m) ---
    # Parche cuadrado ocre de cerámica con juntas en piso junto a muro Sur
    create_box("Dep1_ParchePiso_Ocre", 4.45, 10.22, 0.0008, 5.95, 11.12, 0.0022, mats["dep1_ochre_patch"], col_furn)
    # Unidad condensadora A/C real de BlenderKit alineada sobre el parche ocre junto al muro Sur
    if "PA_Tpl_Outdoor_AC_BK" in tpls:
        instance_col("Dep1_ConsolaAC_Cuerpo", tpls["PA_Tpl_Outdoor_AC_BK"], (5.20, 10.50, 0.00), rot_z=0.0, dest_col=col_furn)
    else:
        create_box("Dep1_ConsolaAC_Cuerpo", 4.95, 10.30, 0.00, 6.25, 10.72, 0.72, mats["ac_beige_unit"], col_furn)
    # 2 Estanterías metálicas industriales reales de BlenderKit alineadas contra muro Norte (Y=12.50, 1.00x0.50x2.00 m)
    if "PA_Tpl_Estante_Metal_BK" in tpls:
        for ei, ex in enumerate((4.65, 5.75), start=1):
            instance_col(f"Dep1_EstanteMetal_{ei}", tpls["PA_Tpl_Estante_Metal_BK"], (ex, 12.48, 0.00), rot_z=math.pi, dest_col=col_furn)
            # Cajas de almacenamiento, cestas plásticas y limpiadores ordenados sobre las repisas exactas (Z=0.107, 0.731, 1.146, 1.520)
            if "PA_Tpl_Caja_Almacen_BK" in tpls:
                instance_col(f"Dep1_Caja_{ei}_1a", tpls["PA_Tpl_Caja_Almacen_BK"], (ex - 0.24, 12.48, 0.731), rot_z=0.0, dest_col=col_furn)
                instance_col(f"Dep1_Caja_{ei}_1b", tpls["PA_Tpl_Caja_Almacen_BK"], (ex + 0.24, 12.48, 0.731), rot_z=0.0, dest_col=col_furn)
                instance_col(f"Dep1_Caja_{ei}_2a", tpls["PA_Tpl_Caja_Almacen_BK"], (ex - 0.24, 12.48, 1.520), rot_z=0.0, dest_col=col_furn)
                instance_col(f"Dep1_Caja_{ei}_2b", tpls["PA_Tpl_Caja_Almacen_BK"], (ex + 0.24, 12.48, 1.520), rot_z=0.0, dest_col=col_furn)
            if "PA_Tpl_Cesta_Plastica_BK" in tpls:
                instance_col(f"Dep1_Cesta_{ei}_1", tpls["PA_Tpl_Cesta_Plastica_BK"], (ex - 0.26, 12.48, 1.146), rot_z=0.0, dest_col=col_furn)
                instance_col(f"Dep1_Cesta_{ei}_2", tpls["PA_Tpl_Cesta_Plastica_BK"], (ex + 0.24, 12.48, 1.146), rot_z=0.0, dest_col=col_furn)
            if "Serv_Tpl_gallon_cleaner" in tpls:
                instance_col(f"Dep1_Galon_{ei}_1", tpls["Serv_Tpl_gallon_cleaner"], (ex - 0.28, 12.48, 0.107), rot_z=0.0, dest_col=col_furn)
                instance_col(f"Dep1_Galon_{ei}_2", tpls["Serv_Tpl_gallon_cleaner"], (ex + 0.04, 12.48, 0.107), rot_z=0.0, dest_col=col_furn)
    # 2 Pupitres de reserva derechos y alineados ordenadamente contra muro Este (sin "_Pupitre_" en nombre para conteo 93)
    instance_col("Dep1_ReservaMesa_1", tpls["PA_Tpl_Pupitre_grey"], (6.80, 12.16, 0.00), rot_z=math.pi / 2, dest_col=col_furn)
    instance_col("Dep1_ReservaMesa_2", tpls["PA_Tpl_Pupitre_grey"], (6.80, 11.42, 0.00), rot_z=math.pi / 2, dest_col=col_furn)
    # Butaca tapizada naranja/negro alineada limpiamente junto a muro Este (SE)
    create_beveled_box("Dep1_Butaca_Base", 6.56, 10.30, 0.00, 7.12, 10.82, 0.44, mats["orange_upholstery"], col_furn, bevel_offset=0.022, segments=3)
    create_beveled_box("Dep1_Butaca_Asiento", 6.54, 10.30, 0.44, 7.12, 10.82, 0.50, mats["chair_black_fabric"], col_furn, bevel_offset=0.018, segments=3)
    create_beveled_box("Dep1_Butaca_Espaldar", 7.00, 10.30, 0.50, 7.14, 10.82, 1.06, mats["orange_upholstery"], col_furn, bevel_offset=0.022, segments=3)
    create_box("Dep1_Butaca_Franja", 6.99, 10.50, 0.50, 7.145, 10.62, 1.06, mats["chair_black_fabric"], col_furn)
    # 3 Botellones de agua azules 20L en fila recta ordenada junto al muro Sur
    for bi, bx in enumerate((6.16, 6.46, 6.76), start=1):
        instance_col(f"Dep1_Botellon_{bi}", tpls["PA_Tpl_Botellon_Azul"], (bx, 11.02, 0.0), rot_z=0.0, dest_col=col_furn)
    # Zona NO ordenada: escalera de tijera BK, rollo hueco de malla galvanizada, 2 escobas rectas y 2 cuñetes limpios alineados
    create_box("Dep1_Regleta_Norte", 3.30, 12.73, 1.48, 4.05, 12.775, 1.53, mats["white_abs"], col_furn)
    if "PA_Tpl_Escalera_BK" in tpls:
        instance_col("Dep1_Escalera", tpls["PA_Tpl_Escalera_BK"], (3.42, 12.46, 0.00), rot_z=math.pi, dest_col=col_furn)
    bm_rm = bmesh.new()
    bmesh.ops.create_cone(bm_rm, cap_ends=False, segments=32, radius1=0.15, radius2=0.15, depth=1.04)
    me_rm = bpy.data.meshes.new("Dep1_RolloMalla_m")
    bm_rm.to_mesh(me_rm)
    bm_rm.free()
    for p_rm in me_rm.polygons:
        p_rm.use_smooth = True
    me_rm.materials.append(mats["galv_mesh"])
    ob_rm = bpy.data.objects.new("Dep1_RolloMalla", me_rm)
    ob_rm.location = (3.88, 12.52, 0.52)
    mod_sol = ob_rm.modifiers.new("Solidify", "SOLIDIFY")
    mod_sol.thickness = 0.016
    mod_sol.offset = -1.0
    link_only(ob_rm, col_furn)
    if "PA_Tpl_Escoba_Madera" in tpls:
        b1 = instance_col("Dep1_Escoba_1", tpls["PA_Tpl_Escoba_Madera"], (3.16, 12.48, 0.0), rot_z=0.0, dest_col=col_furn)
        b1.rotation_euler = (math.radians(-4.0), 0.0, 0.0)
        b2 = instance_col("Dep1_Escoba_2", tpls["PA_Tpl_Escoba_Madera"], (3.24, 12.48, 0.0), rot_z=0.0, dest_col=col_furn)
        b2.rotation_euler = (math.radians(-4.0), 0.0, 0.0)
    if "PA_Tpl_Cunete_Blanco" in tpls:
        instance_col("Dep1_Cunete_B1", tpls["PA_Tpl_Cunete_Blanco"], (3.46, 12.02, 0.00), rot_z=0.0, dest_col=col_furn)
    if "PA_Tpl_Cunete_Negro" in tpls:
        instance_col("Dep1_Cunete_N1", tpls["PA_Tpl_Cunete_Negro"], (3.84, 12.02, 0.00), rot_z=0.0, dest_col=col_furn)

    # --- 5B. DEPÓSITO 2 (X in [3.00, 7.30], Y in [12.85, 15.55], CEIL_DEP2=2.48 m — ARCHIVO Y EQUIPOS ORDENADOS) ---
    # Armario alto gris carbón oscuro 2 puertas + maletero 3 puertas en muro Este
    create_box("Dep2_Armario_Cuerpo", 6.72, 14.16, 0.00, 7.28, 15.40, 1.88, mats["closet_charcoal"], col_furn)
    create_box("Dep2_Armario_Ranura", 6.712, 14.775, 0.04, 6.724, 14.785, 1.84, mats["RecP_Metal_Negro_Mate"], col_furn)
    create_box("Dep2_Maletero_Cuerpo", 6.68, 14.14, 1.88, 7.28, 15.42, 2.44, mats["closet_charcoal"], col_furn)
    for my_r in (14.56, 15.00):
        create_box(f"Dep2_Maletero_R_{my_r:.2f}", 6.672, my_r - 0.005, 1.90, 6.684, my_r + 0.005, 2.42, mats["RecP_Metal_Negro_Mate"], col_furn)
    # Mini-nevera vertical blanca + Microondas crema centrados ordenadamente en esquina SE
    if "Comedor_Tpl_MiniFreezer_Vert_BK" in tpls:
        instance_col("Dep2_MiniNevera", tpls["Comedor_Tpl_MiniFreezer_Vert_BK"], (6.46, 13.02, 0.0), rot_z=0.0, dest_col=col_furn)
    mw_dep2_tpl = tpls.get("PA_Tpl_Microondas_Crema_Dep2", tpls.get("Comedor_Tpl_Microondas_BK"))
    if mw_dep2_tpl is not None:
        instance_col("Dep2_Microondas", mw_dep2_tpl, (6.67, 13.31, 0.87), rot_z=math.pi / 2, dest_col=col_furn)
    # 2 Estanterías madera/metal reales de BlenderKit alineadas a lo largo del muro Sur (Y=13.10, repisas Z=0.39, 0.75, 1.11, 1.47)
    if "PA_Tpl_Estante_Madera_BK" in tpls:
        for si_d2, sx_d2 in enumerate((4.35, 5.25), start=1):
            instance_col(f"Dep2_Estante_{si_d2}", tpls["PA_Tpl_Estante_Madera_BK"], (sx_d2, 13.10, 0.00), rot_z=0.0, dest_col=col_furn)
            if "PA_Tpl_Caja_Almacen_BK" in tpls:
                instance_col(f"Dep2_Caja_{si_d2}_1", tpls["PA_Tpl_Caja_Almacen_BK"], (sx_d2, 13.10, 0.390), rot_z=0.0, dest_col=col_furn)
                instance_col(f"Dep2_Caja_{si_d2}_2", tpls["PA_Tpl_Caja_Almacen_BK"], (sx_d2, 13.10, 1.470), rot_z=0.0, dest_col=col_furn)
            if "PA_Tpl_Carpetas_BK" in tpls:
                for fi_d2, fx_off in enumerate((-0.24, -0.14, -0.04, 0.06, 0.16), start=1):
                    instance_col(f"Dep2_Carpeta_{si_d2}_{fi_d2}", tpls["PA_Tpl_Carpetas_BK"], (sx_d2 + fx_off, 13.10, 1.110), rot_z=0.0, dest_col=col_furn)
            if "PA_Tpl_Libros_BK" in tpls:
                instance_col(f"Dep2_Libros_{si_d2}", tpls["PA_Tpl_Libros_BK"], (sx_d2, 13.10, 0.750), rot_z=0.0, dest_col=col_furn)
    # Archivero metálico gris alto real de BlenderKit (cajones cerrados) alineado contra muro Norte
    if "PA_Tpl_Archivero_Alto_BK" in tpls:
        instance_col("Dep2_Archivero_Norte", tpls["PA_Tpl_Archivero_Alto_BK"], (5.92, 15.22, 0.00), rot_z=math.pi, dest_col=col_furn)
    if "PA_Tpl_Cunete_Blanco" in tpls:
        instance_col("Dep2_Cunete_Blanco", tpls["PA_Tpl_Cunete_Blanco"], (3.62, 13.16, 0.00), rot_z=0.0, dest_col=col_furn)

    # ------------------------------------------------------------------
    # 6. PASILLO ALFA/BRAVO, PASILLO PRINCIPAL, VESTÍBULO NORTE Y ÁREAS DE DESCANSO
    # ------------------------------------------------------------------
    # --- 6A. PASILLO ACCESO ALFA / BRAVO (X in [-8.15, -6.65], Y in [-8.00, -3.00], foto 09) ---
    build_blue_window_curtain("PasAB_Cortina_Sur", -7.84, -6.96, -7.93, 0.88, 2.14, mats, col_furn)
    # 2 Dispensadores de agua con botellón azul al fondo Sur-Oeste mirando Norte (+Y)
    instance_col("PasAB_Dispensador_1", tpls["PA_Tpl_Dispensador_Agua"], (-7.82, -7.72, 0.0), rot_z=0.0, dest_col=col_furn)
    instance_col("PasAB_Dispensador_2", tpls["PA_Tpl_Dispensador_Agua"], (-7.46, -7.72, 0.0), rot_z=0.0, dest_col=col_furn)
    # Pizarra acrílica con trípode metálico al fondo Sur-Este mirando Norte-Oeste
    tp_orig = Vector((-7.00, -7.52, 0.0))
    tp_ang = 0.22
    tp_n = (math.sin(tp_ang), math.cos(tp_ang))
    build_graphic_board(
        "PasAB_Pizarra_Tripode",
        TEX_GRAFICA_PA / "pizarra_tripode_ab.png",
        (-7.00, -7.52, 1.05),
        tp_n,
        0.72,
        0.54,
        col_furn,
        frame_mat=mats["alu_silver"],
        frame_w=0.015,
        thick=0.016,
    )
    # Tablero blanco pequeño superior en el trípode (foto 09_pasillo_alfa_bravo.jpeg)
    tp_n_v = Vector((tp_n[0], tp_n[1], 0.0)).normalized()
    tp_r_v = Vector((-tp_n_v.y, tp_n_v.x, 0.0))
    create_oriented_box("PasAB_Pizarra_Tripode_Top", Vector((-7.00, -7.56, 0.0)), tp_r_v, tp_n_v, -0.26, 0.26, -0.008, 0.008, 1.34, 1.54, mats["board_white_acrylic"], col_furn)
    # 3 patas del trípode metálico
    for pi_t, (dx, dy) in enumerate(((-0.28, 0.14), (0.28, 0.14), (0.0, -0.32)), start=1):
        p_bot = tp_orig + Vector((dx, dy, 0.0))
        p_top = tp_orig + Vector((0.0, 0.0, 1.48))
        seg = p_top - p_bot
        bm_l = bmesh.new()
        bmesh.ops.create_cone(bm_l, cap_ends=True, segments=10, radius1=0.010, radius2=0.010, depth=seg.length)
        me_l = bpy.data.meshes.new(f"PasAB_TripLeg_{pi_t}_m")
        bm_l.to_mesh(me_l)
        bm_l.free()
        me_l.materials.append(mats["alu_silver"])
        ob_l = bpy.data.objects.new(f"PasAB_TripLeg_{pi_t}", me_l)
        ob_l.location = 0.5 * (p_bot + p_top)
        ob_l.rotation_euler = seg.normalized().to_track_quat("Z", "Y").to_euler()
        link_only(ob_l, col_furn)
    # Cartelera Institucional IUAC Núcleo Oriente en tabique Este (w_bravo_oeste, foto 09 izquierda)
    build_graphic_board(
        "PasAB_Cartelera_IUAC",
        TEX_GRAFICA_PA / "cartelera_pasillo_ab.png",
        (-6.66, -4.82, 1.54),
        (-1.0, 0.0),
        1.02,
        0.70,
        col_furn,
        frame_mat=mats["alu_silver"],
        frame_w=0.014,
        thick=0.016,
    )
    # Perfilería modular de aluminio plateado piso-a-techo en tabiques w_alfa_este y w_bravo_oeste (fotos 06 y 09)
    m_alu_mod = mats["alu_silver"]
    for pi_a, py_a in enumerate((-7.98, -7.60, -6.52, -5.44, -4.35, -4.06, -3.19), start=1):
        create_box(f"PasAB_AluAlfa_Post_{pi_a}", -8.308, py_a - 0.018, 0.00, -8.142, py_a + 0.018, spec["CEIL_AB"], m_alu_mod, col_furn)
    create_box("PasAB_AluAlfa_RailTop", -8.308, -8.00, 2.468, -8.142, -3.15, spec["CEIL_AB"], m_alu_mod, col_furn)
    create_box("PasAB_AluAlfa_RailHdr", -8.308, -8.00, 2.065, -8.142, -3.15, 2.098, m_alu_mod, col_furn)
    create_box("PasAB_AluAlfa_RailSil", -8.308, -8.00, 0.984, -8.142, -4.06, 1.016, m_alu_mod, col_furn)
    for pi_b, py_b in enumerate((-7.98, -6.86, -5.99, -5.70, -4.52, -3.35, -3.17), start=1):
        create_box(f"PasAB_AluBravo_Post_{pi_b}", -6.658, py_b - 0.018, 0.00, -6.492, py_b + 0.018, spec["CEIL_AB"], m_alu_mod, col_furn)
    create_box("PasAB_AluBravo_RailTop", -6.658, -8.00, 2.468, -6.492, -3.15, spec["CEIL_AB"], m_alu_mod, col_furn)
    create_box("PasAB_AluBravo_RailHdr", -6.658, -8.00, 2.065, -6.492, -3.15, 2.098, m_alu_mod, col_furn)
    create_box("PasAB_AluBravo_RailSilS", -6.658, -8.00, 0.984, -6.492, -6.86, 1.016, m_alu_mod, col_furn)
    create_box("PasAB_AluBravo_RailSilN", -6.658, -5.99, 0.984, -6.492, -3.15, 1.016, m_alu_mod, col_furn)

    # --- 6B. SEÑALIZACIÓN FOCAL, AVISOS Y CUADROS EN PASILLO PRINCIPAL (fotos 17, 18, 19) ---
    # Cuadro institucional rectangular IUAC sobre dintel derecho + machón hacia Charlie (foto 18_pasillo_2_torre_antigua.jpeg)
    cuadro_iuac_tex = TEX_GRAFICA_PA / "cuadro_iuac_escalera.png"
    if cuadro_iuac_tex.exists():
        build_graphic_board(
            "PA_Cuadro_IUAC_Escalera",
            cuadro_iuac_tex,
            (2.30, -0.012, 2.74),
            (0.0, -1.0),
            1.08,
            0.70,
            col_furn,
            frame_mat=mats["iuac_frame_navy"],
            frame_w=0.016,
            thick=0.014,
            roughness=0.22,
        )

    # Logos 3D institucionales INAC (izq-arriba) + IUAC (der-abajo) en muro Norte de Aula Bravo mirando +Y (foto 17)
    if "Logos_Recepcion_3D" in tpls:
        instance_col(
            "PA_Logo_Focal_PasilloPrincipal",
            tpls["Logos_Recepcion_3D"],
            (-0.95, -2.99, 1.68),
            rot_z=math.pi,
            scale=(0.48, 0.48, 0.48),
            dest_col=col_furn,
        )
    # Cuadro retrato enmarcado sobre la línea bitono + aviso verde SALIDA DE EMERGENCIA a la derecha + canaleta PVC (foto 17)
    build_graphic_board(
        "PasP_Retrato_Institucional",
        TEX_GRAFICA_PA / "retrato_institucional_pasillo.png",
        (-0.98, -2.988, 1.32),
        (0.0, 1.0),
        0.30,
        0.38,
        col_furn,
        frame_mat=mats["pupitre_wood"],
        frame_w=0.016,
        thick=0.012,
    )
    build_graphic_board(
        "PasP_SalidaEmerg_Bravo",
        TEX_GRAFICA_PA / "salida_emergencia_verde.png",
        (-1.68, -2.99, 1.22),
        (0.0, 1.0),
        0.22,
        0.22,
        col_furn,
        thick=0.005,
    )
    # Tubería PVC blanca con cajetín superior e interruptor en la esquina Bravo / Pasillo Principal (foto 17)
    create_box("PasP_Conduit_Vert", -2.04, -3.00, 1.15, -2.01, -2.972, 2.18, mats["pvc_white"], col_furn)
    create_box("PasP_Conduit_Horiz", -2.04, -3.00, 2.16, -0.82, -2.975, 2.19, mats["pvc_white"], col_furn)
    create_box("PasP_Conduit_CajaTop", -2.07, -3.00, 2.12, -1.98, -2.95, 2.22, mats["pvc_white"], col_furn)
    create_box("PasP_Conduit_Switch", -2.06, -3.00, 1.10, -1.99, -2.96, 1.20, mats["white_abs"], col_furn)
    # Segundo aviso verde SALIDA DE EMERGENCIA junto a puerta del Baño (foto 19, despejado de placa bano_mixto_pa)
    build_graphic_board(
        "PasP_SalidaEmerg_Bano",
        TEX_GRAFICA_PA / "salida_emergencia_verde.png",
        (-16.24, -2.99, 1.44),
        (0.0, 1.0),
        0.22,
        0.22,
        col_furn,
        thick=0.005,
    )
    # Placa vinotinto <- GNB + prohibiciones 2x2 a la izquierda de puerta doble Sur Pasillo 12 (foto 18)
    build_graphic_board(
        "PasP_GNB_Prohibiciones",
        TEX_GRAFICA_PA / "gnb_prohibiciones_pasillo.png",
        (-0.44, -0.01, 1.44),
        (0.0, -1.0),
        0.46,
        0.54,
        col_furn,
        thick=0.006,
    )
    # 5 cuadros institucionales con gráfica real alineados a lo largo del muro Norte del Pasillo Principal (foto 17 derecha)
    pas_n_texs = (
        TEX_GRAFICA_PA / "banner_iuac_cuadrado.png",
        MAPA_AERO_PNG if MAPA_AERO_PNG.exists() else TEX_GRAFICA_PA / "lamina_amarilla_eco.png",
        TEX_GRAFICA_PA / "lamina_amarilla_eco.png",
        TEX_GRAFICA_PA / "poster_jefatura_iuac.png",
        MAPA_AERO_PNG if MAPA_AERO_PNG.exists() else TEX_GRAFICA_PA / "banner_iuac_cuadrado.png",
    )
    for qi, (qx, qtex) in enumerate(zip((-4.50, -6.00, -7.50, -9.00, -10.50), pas_n_texs), start=1):
        build_graphic_board(
            f"PasP_CuadroN_{qi}",
            qtex,
            (qx, -0.006, 1.55),
            (0.0, -1.0),
            0.46,
            0.54,
            col_furn,
            frame_mat=mats["iuac_frame_navy"],
            frame_w=0.014,
            thick=0.012,
        )
    # Cámara CCTV IP Hikvision real de BlenderKit montada rasante sobre dintel del Pasillo Principal mirando Sur (-Y)
    if "PA_Tpl_CCTV_BK" in tpls:
        ob_cctv = instance_col("PasP_CCTV_BK", tpls["PA_Tpl_CCTV_BK"], (1.48, -0.005, 2.94), rot_z=math.pi, dest_col=col_furn)
        ob_cctv.rotation_euler = (math.radians(-16.0), 0.0, math.pi)
    else:
        create_cyl("PasP_CCTV_Base", 1.48, -0.18, spec["CEIL_HIGH"] - 0.08, spec["CEIL_HIGH"], 0.045, mats["white_abs"], col_furn, segs=16)
        create_box("PasP_CCTV_Cuerpo", 1.43, -0.30, spec["CEIL_HIGH"] - 0.14, 1.53, -0.14, spec["CEIL_HIGH"] - 0.06, mats["white_abs"], col_furn)
        create_cyl("PasP_CCTV_Lente", 1.48, -0.305, spec["CEIL_HIGH"] - 0.11, spec["CEIL_HIGH"] - 0.09, 0.020, mats["RecP_Metal_Negro_Mate"], col_furn, segs=14)

    # --- 6C. VESTÍBULO NORTE Y ÁREAS DE DESCANSO EXTERIORES ---
    # Vestíbulo Norte: banca tándem turquesa real de 4 puestos bajo ventana de Aula Delta + hoja Aviso + cajetines (foto 16)
    instance_col("VestN_Banca_Turquesa", tpls["PA_Tpl_Banca_Turquesa_4P"], (2.62, 21.85, 0.0), rot_z=math.pi / 2, dest_col=col_furn)
    build_graphic_board(
        "VestN_Aviso_Derecho",
        TEX_GRAFICA_PA / "aviso_vestibulo_norte.png",
        (2.985, 19.34, 1.62),
        (-1.0, 0.0),
        0.24,
        0.30,
        col_furn,
        thick=0.004,
    )
    create_box("VestN_Cajetin_E1", 2.975, 22.64, 1.30, 3.00, 22.72, 1.40, mats["RecP_Metal_Negro_Mate"], col_furn)
    create_box("VestN_Cajetin_E2", 2.975, 22.76, 1.30, 3.00, 22.84, 1.40, mats["pvc_white"], col_furn)

    # Áreas de Descanso exteriores (Descanso 1 y Descanso 2 — sin inventar bancas ni plantas en Pasillo Principal ni Coordinación)
    if "PA_Tpl_Banca" in tpls:
        instance_col("Desc1_Banca_1", tpls["PA_Tpl_Banca"], (5.75, 5.50, 0.0), rot_z=math.pi / 2, scale=(0.92, 0.92, 1.0), dest_col=col_furn)
        instance_col("Desc1_Banca_2", tpls["PA_Tpl_Banca"], (5.75, 8.20, 0.0), rot_z=math.pi / 2, scale=(0.92, 0.92, 1.0), dest_col=col_furn)
        instance_col("Desc2_Banca_1", tpls["PA_Tpl_Banca"], (-10.80, 17.42, 0.0), rot_z=0.0, scale=(0.92, 0.92, 1.0), dest_col=col_furn)
        instance_col("Desc2_Banca_2", tpls["PA_Tpl_Banca"], (-6.80, 17.42, 0.0), rot_z=0.0, scale=(0.92, 0.92, 1.0), dest_col=col_furn)
        instance_col("Desc2_Banca_3", tpls["PA_Tpl_Banca"], (-2.80, 17.42, 0.0), rot_z=0.0, scale=(0.92, 0.92, 1.0), dest_col=col_furn)

    if "PA_Tpl_Planta_Ficus" in tpls:
        plant_locs = (
            ("Planta_Desc1_Sur", (5.55, 4.15, 0.0)),
            ("Planta_Desc1_Norte", (5.55, 9.55, 0.0)),
            ("Planta_Desc2_Oeste", (-13.45, 16.55, 0.0)),
            ("Planta_Desc2_Este", (-0.65, 16.55, 0.0)),
        )
        for pname, ploc in plant_locs:
            instance_col(pname, tpls["PA_Tpl_Planta_Ficus"], ploc, rot_z=0.0, scale=(0.82, 0.82, 0.82), dest_col=col_furn)


def configure_world_and_render(col_cam: bpy.types.Collection) -> None:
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
    scene.render.simplify_subdivision = 1

    # Color Management Filmic (idéntico estándar Planta Baja)
    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.15

    # Mundo cielo natural luminoso
    world = bpy.data.worlds.new("PA_World_Sky")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_disc = True
    sky.sun_elevation = math.radians(42.0)
    sky.sun_rotation = math.radians(-38.0)
    sky.air_density = 1.0
    sky.dust_density = 1.0
    bg.inputs["Strength"].default_value = 0.35
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Cámara principal isométrica por defecto
    cam_data = bpy.data.cameras.new("Cam_Isometrica_PlantaAlta")
    cam_data.lens = 28.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = 250.0
    cam_obj = bpy.data.objects.new("Cam_Isometrica_PlantaAlta", cam_data)
    eye = Vector((-22.0, -24.0, 29.0))
    tgt = Vector((-5.5, 7.5, 0.5))
    cam_obj.location = eye
    cam_obj.rotation_euler = (tgt - eye).to_track_quat("-Z", "Y").to_euler()
    link_only(cam_obj, col_cam)
    scene.camera = cam_obj

    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"


def run_validations(spec: dict[str, Any]) -> None:
    bpy.context.view_layer.update()
    # 1. Validar que existan las 11 placas
    for pq in spec["plaques"]:
        ob = bpy.data.objects.get(f"Senal_{pq['id']}")
        assert ob is not None, f"Falta placa de señalización Senal_{pq['id']}"

    # 2. Validar conteo exacto de pupitres (93) y unidades Split A/C (>= 7)
    total_desks = sum(len(c["desks"]) for c in spec["classrooms"])
    created_desks = [o for o in bpy.data.objects if "_Pupitre_" in o.name]
    assert len(created_desks) == total_desks, f"Pupitres creados {len(created_desks)} != {total_desks}"
    created_acs = [o for o in bpy.data.objects if "_SplitAC_" in o.name]
    assert len(created_acs) >= 7, f"Split A/Cs creados {len(created_acs)} < 7"

    # 3. Validar mobiliario clave de cada recinto fotografiado
    key_objs = (
        "Jef_Desk_Top", "Jef_Poster_IUAC", "Coord_DeskC_Top", "Coord_LockerNE_Cuerpo",
        "PasAB_Dispensador_1", "PasAB_Pizarra_Tripode", "Alfa_TV_Pantalla",
        "Charlie_EscDoc_Top", "Eco_GabAmarillo_Cuerpo", "Eco_EscritorioDocente_Metal",
        "VestN_Banca_Turquesa", "Dep1_ConsolaAC_Cuerpo", "Dep2_Armario_Cuerpo",
    )
    missing_keys = [k for k in key_objs if bpy.data.objects.get(k) is None]
    assert not missing_keys, f"Faltan objetos clave de mobiliario: {missing_keys}"

    # 4. Validar que ninguna imagen FILE quede sin empaquetar
    unpacked = [
        img.name for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None
    ]
    assert not unpacked, f"Imágenes sin empaquetar: {unpacked}"

    print(
        f"[VALIDACION PA OK] Objetos totales: {len(bpy.data.objects)}, "
        f"pupitres: {len(created_desks)}, split_ac: {len(created_acs)}, "
        f"placas: {len(spec['plaques'])}, imágenes empaquetadas: {len(bpy.data.images)} (0 sin empaquetar)."
    )


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    spec = pa_spec.build_planta_alta_spec()

    col_floors = make_collection("PA_Pisos_Losas")
    col_walls = make_collection("PA_Muros_Columnas")
    col_doors = make_collection("PA_Puertas_BK")
    col_windows = make_collection("PA_Ventanas")
    col_rodapies = make_collection("PA_Rodapies")
    col_stairs = make_collection("PA_Escaleras_Barandas")
    col_ceil = make_collection("PA_Techos_Luminarias")
    col_roof = make_collection("PA_Cubierta_Exterior")
    col_lights = make_collection("PA_Iluminacion_Cycles")
    col_furn = make_collection("PA_Mobiliario_Equipamiento")
    col_bano = make_collection("PA_Bano_Uso_Multiple")
    col_signs = make_collection("PA_Senalizacion_Arquitectonica")
    col_cam = make_collection("PA_Camaras")

    mats, tpls = load_library_assets()
    door_tpl = load_bk_door_templates()

    # 1. Pisos (texturas PBR 2K de BlenderKit por zona)
    floor_mat_map = {
        "terrazzo_pasillo": (mats["terrazzo_pasillo"], 0.80),
        "ceramica_aula":    (mats["ceramica_aula"],    1.80),
        "piso_bano":        (mats["piso_bano"],        1.35),
        "granite":          (mats["Bano_Piso_Granito_Gris"], TILE_GRANITE),
        "granite_outdoor":  (mats["granite_outdoor"],  TILE_GRANITE),
        "concreto_ext":     (mats["concreto_ext"],     2.20),
        "concrete_roof":    (mats["concreto_ext"],     2.20),
    }
    for fl in spec["floors"]:
        fmat, ftile = floor_mat_map[fl["mat"]]
        create_box(
            fl["id"],
            fl["x1"], fl["y1"], fl["z"] - fl["thick"],
            fl["x2"], fl["y2"], fl["z"],
            fmat,
            col_floors,
            uv_tile=ftile,
        )
    # Plataforma contextual exterior del terminal a nivel real de Planta Baja (Z = -4.48 m)
    z_pb = spec["PB_Z"]
    create_box(
        "PA_Entorno_Terminal_Base",
        -75.0, -65.0, z_pb - 0.24,
        65.0, 80.0, z_pb,
        mats["concreto_ext"],
        col_floors,
        uv_tile=4.0,
    )
    # Basamento arquitectónico exterior de Planta Baja rasante a la huella real (Z in [-4.48, -0.22], fachada azul BAER)
    # Deja totalmente libre el recinto de Escalera Principal (X in [-0.15, 3.15], Y in [-10.30, 1.40])
    pb_blocks = (
        ("PB_Masa_SW",        -20.15,  -5.95, -14.10,   0.00, -0.22),
        ("PB_Masa_SurAB",     -14.10,  -8.15,  -0.15,   0.00, -0.22),
        ("PB_Masa_CoordW",    -20.15,   0.00, -14.025,  4.15, -0.22),
        ("PB_Masa_NW",        -18.15,   4.15, -14.025, 13.15, -0.22),
        ("PB_Masa_EsteSur",     3.15,  -3.15,   9.55,  10.15, -0.22),
        ("PB_Masa_EsteDep",     3.15,  10.15,   7.45,  15.70, -0.22),
        ("PB_Masa_EsteTorre",   3.15,  15.70,   6.85,  23.15, -0.22),
        ("PB_Masa_Norte",     -14.15,  15.75,   3.15,  23.17, -0.22),
        ("PB_Masa_P12",        -0.15,   1.40,   3.15,  15.75, -0.22),
        ("PB_Masa_Patio",     -14.10,   0.00,  -0.15,  15.75, -0.60),
    )
    for bname, bx1, by1, bx2, by2, bz2 in pb_blocks:
        create_box(bname, bx1, by1, z_pb, bx2, by2, bz2, mats["fachada_azul_bk"], col_walls, uv_tile=1.20)
        if bname not in ("PB_Masa_Patio", "PB_Masa_P12"):
            create_box(
                f"{bname}_CintaLosa",
                bx1 + 0.002, by1 + 0.002, -0.22,
                bx2 - 0.002, by2 - 0.002, -0.002,
                mats["Pared_Pintura_Blanca_Cepillada"],
                col_walls,
                uv_tile=TILE_WALL,
            )
    # Ventanales arquitectónicos oscuros de Planta Baja en fachada Sur (fotos 23 y 24)
    pb_win_bays = (
        ("PB_WinSur_Alfa",  -13.05, -9.05, -8.165, -3.35, -1.15, 4),
        ("PB_WinSur_Bravo",  -5.75, -0.95, -8.165, -3.35, -1.15, 4),
        ("PB_WinSur_SW",    -19.35, -14.95, -5.965, -3.35, -1.35, 3),
    )
    for wname, wx1, wx2, wy, wz1, wz2, n_mul in pb_win_bays:
        create_box(f"{wname}_Marco", wx1, wy - 0.025, wz1, wx2, wy + 0.020, wz2, mats["RecP_Metal_Negro_Mate"], col_windows)
        create_box(f"{wname}_Vidrio", wx1 + 0.045, wy - 0.032, wz1 + 0.045, wx2 - 0.045, wy - 0.018, wz2 - 0.045, mats["tv_screen_black"], col_windows)
        for mi in range(1, n_mul):
            mx = wx1 + (wx2 - wx1) * (mi / n_mul)
            create_box(f"{wname}_Mul_{mi}", mx - 0.022, wy - 0.038, wz1 + 0.04, mx + 0.022, wy + 0.015, wz2 - 0.04, mats["RecP_Metal_Negro_Mate"], col_windows)

    # 2. Muros, Puertas, Ventanas y Rodapiés
    build_walls_doors_windows_baseboards(spec, mats, door_tpl, col_walls, col_doors, col_windows, col_rodapies)

    # 3. Columnas en Pasillo 12 / Descanso 1
    for cdef in spec["columns"]:
        create_cyl(
            cdef["id"], cdef["x"], cdef["y"], cdef["z1"], cdef["z2"],
            cdef["r"], mats["Pared_Pintura_Blanca_Cepillada"], col_walls, segs=32, uv_tile=TILE_WALL,
        )

    # 4. Escaleras y Barandas (incluye techo interior y cubierta exterior curva del mirador Sur)
    build_stairs_and_railings(mats, col_stairs, col_ceil, col_roof)

    # 5. Cielorrasos Interiores, Cubierta Exterior Escalonada y Luminarias
    build_ceilings_and_lights(spec, mats, col_ceil, col_roof, col_lights)
    col_ceil.hide_viewport = False
    col_ceil.hide_render = False
    col_roof.hide_viewport = False
    col_roof.hide_render = False

    # 6. Mobiliario y Equipamiento
    populate_rooms_and_furniture(spec, mats, tpls, col_furn, col_bano)

    # 7. Señalización PBR
    build_signage_plaques(spec, mats, col_signs)

    # 8. Mundo, Iluminación y Cámara por defecto
    configure_world_and_render(col_cam)

    # 9. Purgar huérfanos primero (elimina referencias muertas de plantillas), luego empaquetar, validar y guardar
    if door_tpl["leaf"].users == 0:
        bpy.data.meshes.remove(door_tpl["leaf"])
    for _ in range(4):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    # Eliminar imágenes huérfanas con ruta inexistente si quedase alguna sin usuarios
    for img in list(bpy.data.images):
        if img.source == "FILE" and img.packed_file is None and img.users == 0:
            bpy.data.images.remove(img)
    bpy.ops.file.pack_all()
    for _ in range(2):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    run_validations(spec)

    OUTPUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    tmp_blend = OUTPUT_BLEND.with_name(f"{OUTPUT_BLEND.stem}_tmp.blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp_blend.resolve()), compress=True)
    tmp_blend.replace(OUTPUT_BLEND)
    print(f"[OK] Escena Planta Alta guardada en: {OUTPUT_BLEND}")


if __name__ == "__main__":
    main()
