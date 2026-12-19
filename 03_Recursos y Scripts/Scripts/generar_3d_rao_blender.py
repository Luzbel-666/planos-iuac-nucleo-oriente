"""
Generador de Escena 3D y Renders Fotorrealistas en Blender 3.6
IUAC Núcleo Oriente — Planta Baja (RAO)

Lee:  01_Entregables y Finales/Vista_3D_RAO/rao_3d_spec.json (generado por rao_3d_spec.py)
Crea: 01_Entregables y Finales/Vista_3D_RAO/IUAC_Planta_Baja_RAO_3D.blend
      01_Entregables y Finales/Vista_3D_RAO/renders/*.png
"""
from __future__ import annotations
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import bpy
import bmesh
from mathutils import Euler, Vector

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import rao_3d_spec  # noqa: E402

OUT_DIR = SCRIPT_DIR.parent.parent / "01_Entregables y Finales" / "Vista_3D_RAO"
ASSETS_DIR = OUT_DIR / "assets"
RENDERS_DIR = OUT_DIR / "renders"
RENDERS_DIR.mkdir(parents=True, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def get_or_create_collection(name: str, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def link_obj(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def make_principled_mat(
    name: str,
    color: Tuple[float, float, float, float],
    roughness: float = 0.5,
    metallic: float = 0.0,
    transmission: float = 0.0,
    ior: float = 1.45,
    emission: Tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
    tex_path: Path | None = None,
    tex_scale: float = 1.0,
    alpha_blend: bool = False,
):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Transmission" in bsdf.inputs and transmission > 0:
        bsdf.inputs["Transmission"].default_value = transmission
        bsdf.inputs["IOR"].default_value = ior
    if "Alpha" in bsdf.inputs and color[3] < 0.99:
        bsdf.inputs["Alpha"].default_value = color[3]
        if hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"
    if emission is not None and emission_strength > 0:
        if "Emission" in bsdf.inputs:
            bsdf.inputs["Emission"].default_value = emission
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emission_strength

    if tex_path is not None and tex_path.exists():
        img = bpy.data.images.load(str(tex_path), check_existing=True)
        tex_node = nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        if tex_scale != 1.0:
            coord = nodes.new("ShaderNodeTexCoord")
            mapping = nodes.new("ShaderNodeMapping")
            mapping.inputs["Scale"].default_value = (tex_scale, tex_scale, tex_scale)
            links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
            links.new(mapping.outputs["Vector"], tex_node.inputs["Vector"])
            tex_node.projection = "BOX"
            tex_node.projection_blend = 0.2
        links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
        if alpha_blend and "Alpha" in bsdf.inputs:
            links.new(tex_node.outputs["Alpha"], bsdf.inputs["Alpha"])
            if hasattr(mat, "blend_method"):
                mat.blend_method = "BLEND"

    return mat


def build_materials() -> Dict[str, Any]:
    mats = {}
    mats["terrazzo"] = make_principled_mat(
        "M_Terrazzo", (0.85, 0.84, 0.80, 1.0), roughness=0.22,
        tex_path=ASSETS_DIR / "terrazzo_tile.png", tex_scale=0.83
    )
    mats["tile_bath"] = make_principled_mat(
        "M_TileBath", (0.90, 0.90, 0.88, 1.0), roughness=0.26,
        tex_path=ASSETS_DIR / "terrazzo_tile.png", tex_scale=1.1
    )
    mats["wall_ivory"] = make_principled_mat("M_WallIvory", (0.94, 0.91, 0.85, 1.0), roughness=0.72)
    mats["wall_white_pure"] = make_principled_mat("M_WallWhitePure", (0.97, 0.97, 0.97, 1.0), roughness=0.60)
    mats["wall_stony"] = make_principled_mat(
        "M_WallStony", (0.93, 0.90, 0.83, 1.0), roughness=0.82,
        tex_path=ASSETS_DIR / "stony_wall.png", tex_scale=1.4
    )
    mats["microcement"] = make_principled_mat("M_Microcement", (0.68, 0.69, 0.70, 1.0), roughness=0.65)
    mats["blue_aviation"] = make_principled_mat("M_BlueAviation", (0.04, 0.14, 0.36, 1.0), roughness=0.55)
    mats["fuselage_stripes"] = make_principled_mat("M_FuselageStripes", (0.58, 0.42, 0.14, 1.0), roughness=0.45, metallic=0.25)
    mats["alu_black"] = make_principled_mat("M_AluBlack", (0.06, 0.06, 0.07, 1.0), roughness=0.35, metallic=0.75)
    mats["alu_silver"] = make_principled_mat("M_AluSilver", (0.72, 0.74, 0.76, 1.0), roughness=0.28, metallic=0.85)
    mats["stainless"] = make_principled_mat("M_Stainless", (0.78, 0.80, 0.82, 1.0), roughness=0.24, metallic=0.92)
    mats["wood_oak"] = make_principled_mat("M_WoodOak", (0.70, 0.50, 0.30, 1.0), roughness=0.48)
    mats["wood_door_dark"] = make_principled_mat("M_WoodDoor", (0.58, 0.38, 0.21, 1.0), roughness=0.45)
    mats["fabric_charcoal"] = make_principled_mat("M_FabricCharcoal", (0.14, 0.15, 0.17, 1.0), roughness=0.82)
    mats["fabric_blue"] = make_principled_mat("M_FabricBlue", (0.06, 0.16, 0.40, 1.0), roughness=0.75)
    mats["glass_clear"] = make_principled_mat(
        "M_GlassClear", (0.62, 0.78, 0.88, 0.28), roughness=0.06, metallic=0.1, transmission=0.72
    )
    mats["glass_aero"] = make_principled_mat(
        "M_GlassAero", (0.55, 0.76, 0.90, 0.34), roughness=0.08, metallic=0.1, transmission=0.65
    )
    mats["glass_frosted"] = make_principled_mat(
        "M_GlassFrosted", (0.86, 0.88, 0.90, 0.65), roughness=0.35
    )
    mats["screen_black"] = make_principled_mat("M_ScreenBlack", (0.03, 0.04, 0.05, 1.0), roughness=0.18, metallic=0.2)
    mats["ceramic_white"] = make_principled_mat("M_CeramicWhite", (0.96, 0.96, 0.97, 1.0), roughness=0.15)
    mats["stone_beige"] = make_principled_mat("M_StoneBeige", (0.87, 0.84, 0.78, 1.0), roughness=0.28)
    mats["concrete_pot"] = make_principled_mat("M_ConcretePot", (0.52, 0.53, 0.54, 1.0), roughness=0.78)
    mats["plant_green"] = make_principled_mat("M_PlantGreen", (0.10, 0.36, 0.12, 1.0), roughness=0.58)
    mats["partition_gray"] = make_principled_mat("M_PartitionGray", (0.78, 0.77, 0.74, 1.0), roughness=0.45)
    mats["asphalt"] = make_principled_mat("M_Asphalt", (0.18, 0.19, 0.21, 1.0), roughness=0.88)
    mats["grass"] = make_principled_mat("M_Grass", (0.14, 0.38, 0.13, 1.0), roughness=0.88)
    mats["concrete_paving"] = make_principled_mat("M_ConcretePaving", (0.68, 0.69, 0.68, 1.0), roughness=0.82)
    mats["curb_yellow"] = make_principled_mat("M_CurbYellow", (0.88, 0.68, 0.06, 1.0), roughness=0.65)
    mats["annex_floor"] = make_principled_mat("M_AnnexFloor", (0.74, 0.75, 0.77, 1.0), roughness=0.75)
    mats["led_warm"] = make_principled_mat(
        "M_LedWarm", (1.0, 0.85, 0.62, 1.0), roughness=0.2,
        emission=(1.0, 0.82, 0.52, 1.0), emission_strength=4.5
    )
    mats["led_panel"] = make_principled_mat(
        "M_LedPanel", (1.0, 0.98, 0.95, 1.0), roughness=0.2,
        emission=(1.0, 0.97, 0.92, 1.0), emission_strength=6.0
    )
    mats["banner_baer"] = make_principled_mat(
        "M_BannerBaer", (0.76, 0.11, 0.14, 1.0), roughness=0.42,
        tex_path=ASSETS_DIR / "banner_baer.png"
    )
    mats["flag_venezuela"] = make_principled_mat(
        "M_FlagVE", (1.0, 0.8, 0.0, 1.0), roughness=0.65,
        tex_path=ASSETS_DIR / "flag_venezuela.png"
    )
    mats["flag_inac"] = make_principled_mat(
        "M_FlagINAC", (0.95, 0.95, 0.95, 1.0), roughness=0.65,
        tex_path=ASSETS_DIR / "flag_inac.png"
    )
    mats["logo_iuac"] = make_principled_mat(
        "M_LogoIUAC", (1.0, 1.0, 1.0, 1.0), roughness=0.4,
        tex_path=ASSETS_DIR / "logo_iuac.png", alpha_blend=True
    )
    mats["logo_inac"] = make_principled_mat(
        "M_LogoINAC", (1.0, 1.0, 1.0, 1.0), roughness=0.4,
        tex_path=ASSETS_DIR / "logo_inac.png", alpha_blend=True
    )
    mats["logo_iuac_inac"] = make_principled_mat(
        "M_LogoIUAC_INAC", (1.0, 1.0, 1.0, 1.0), roughness=0.4,
        tex_path=ASSETS_DIR / "logo_iuac_inac.png", alpha_blend=True
    )
    mats["artwork_aero"] = make_principled_mat(
        "M_ArtworkAero", (0.85, 0.85, 0.85, 1.0), roughness=0.4,
        tex_path=ASSETS_DIR / "artwork_aero.png"
    )
    mats["red_accent"] = make_principled_mat("M_RedAccent", (0.76, 0.11, 0.14, 1.0), roughness=0.4)
    mats["gold"] = make_principled_mat("M_Gold", (0.85, 0.66, 0.18, 1.0), roughness=0.25, metallic=0.90)
    mats["binder_blue"] = make_principled_mat("M_BinderBlue", (0.08, 0.25, 0.62, 1.0), roughness=0.55)
    mats["binder_red"] = make_principled_mat("M_BinderRed", (0.68, 0.14, 0.16, 1.0), roughness=0.55)
    mats["binder_gray"] = make_principled_mat("M_BinderGray", (0.28, 0.30, 0.32, 1.0), roughness=0.55)
    return mats


def create_box(
    name: str,
    cx: float,
    cy: float,
    cz: float,
    sx: float,
    sy: float,
    sz: float,
    mat,
    col,
    rot_z: float = 0.0,
    rot_x: float = 0.0,
    rot_y: float = 0.0,
):
    mesh = bpy.data.meshes.new(name + "_m")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (cx, cy, cz)
    obj.rotation_euler = (rot_x, rot_y, rot_z)
    obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def create_cyl(
    name: str,
    cx: float,
    cy: float,
    cz: float,
    r: float,
    h: float,
    mat,
    col,
    segs: int = 24,
    rot_euler=(0.0, 0.0, 0.0),
):
    mesh = bpy.data.meshes.new(name + "_m")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r, depth=h)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (cx, cy, cz)
    obj.rotation_euler = rot_euler
    obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def create_plane_uv(
    name: str,
    cx: float,
    cy: float,
    cz: float,
    w: float,
    h: float,
    mat,
    col,
    rot_euler=(math.pi / 2, 0.0, 0.0),
):
    """Crea un plano vertical con UVs limpios [0,1]x[0,1] para logotipos/banderas/cuadros."""
    mesh = bpy.data.meshes.new(name + "_m")
    verts = [(-w / 2, -h / 2, 0.0), (w / 2, -h / 2, 0.0), (w / 2, h / 2, 0.0), (-w / 2, h / 2, 0.0)]
    faces = [(0, 1, 2, 3)]
    mesh.from_pydata(verts, [], faces)
    uv_layer = mesh.uv_layers.new(name="UVMap")
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for i, uv in enumerate(uvs):
        uv_layer.data[i].uv = uv
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (cx, cy, cz)
    obj.rotation_euler = rot_euler
    obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def create_text_3d(name: str, text: str, x: float, y: float, z: float, rot_z_deg: float, size: float, mat, col):
    curve = bpy.data.curves.new(name=name + "_c", type="FONT")
    curve.body = text
    curve.size = size
    curve.extrude = 0.015
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    obj = bpy.data.objects.new(name, curve)
    obj.location = (x, y, z)
    obj.rotation_euler = (math.pi / 2, 0.0, math.radians(rot_z_deg + 90.0))
    obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def build_furniture_item(idx: int, item: Dict[str, Any], mats: Dict[str, Any], col_furn, col_signs):
    kind = item["kind"]
    x, y, z = item["x"], item["y"], item["z"]
    rz = math.radians(item.get("rot", 0.0))
    c, s = math.cos(rz), math.sin(rz)

    def local_pt(lx: float, ly: float, lz: float) -> Tuple[float, float, float]:
        return (x + lx * c - ly * s, y + lx * s + ly * c, z + lz)

    def box(sub: str, lx: float, ly: float, lz: float, sx: float, sy: float, sz: float, mat_key: str, lrz: float = 0.0):
        px, py, pz = local_pt(lx, ly, lz)
        create_box(f"F_{idx}_{sub}", px, py, pz, sx, sy, sz, mats[mat_key], col_furn, rot_z=rz + lrz)

    def cyl(sub: str, lx: float, ly: float, lz: float, r: float, h: float, mat_key: str, segs: int = 16):
        px, py, pz = local_pt(lx, ly, lz)
        create_cyl(f"F_{idx}_{sub}", px, py, pz, r, h, mats[mat_key], col_furn, segs=segs)

    def chair_at(sub: str, lx: float, ly: float, lrz: float = 0.0, exec_style: bool = False):
        # Silla ergonómica con patas/estrella, asiento y respaldo
        lc, ls = math.cos(rz + lrz), math.sin(rz + lrz)
        def cp(ax, ay, az):
            wx, wy, wz = local_pt(lx, ly, 0.0)
            return (wx + ax * lc - ay * ls, wy + ax * ls + ay * lc, wz + az)

        seat_w = 0.50 if exec_style else 0.44
        seat_d = 0.48 if exec_style else 0.44
        back_h = 0.62 if exec_style else 0.36
        # Asiento
        px, py, pz = cp(0, 0, 0.46)
        create_box(f"F_{idx}_{sub}_seat", px, py, pz, seat_d, seat_w, 0.06, mats["fabric_charcoal"], col_furn, rot_z=rz + lrz)
        # Respaldo (en lado -X local de la silla, mirando hacia +X)
        px, py, pz = cp(-seat_d / 2 + 0.03, 0, 0.46 + back_h / 2)
        create_box(f"F_{idx}_{sub}_back", px, py, pz, 0.05, seat_w, back_h, mats["fabric_charcoal"], col_furn, rot_z=rz + lrz)
        if exec_style:
            px, py, pz = cp(0, 0, 0.23)
            create_cyl(f"F_{idx}_{sub}_stem", px, py, pz, 0.03, 0.42, mats["alu_black"], col_furn, segs=10)
            px, py, pz = cp(0, 0, 0.04)
            create_cyl(f"F_{idx}_{sub}_base", px, py, pz, 0.26, 0.05, mats["alu_black"], col_furn, segs=5)
        else:
            for sx_l in (-0.19, 0.19):
                for sy_l in (-0.19, 0.19):
                    px, py, pz = cp(sx_l, sy_l, 0.22)
                    create_box(f"F_{idx}_{sub}_leg", px, py, pz, 0.025, 0.025, 0.44, mats["alu_black"], col_furn, rot_z=rz + lrz)

    if kind == "student_desk":
        # Pupitre individual roble + estructura tubular negra + silla mirando en +X local
        box("top", 0.0, 0.0, 0.74, 0.52, 0.70, 0.03, "wood_oak")
        for sx_l in (-0.23, 0.23):
            for sy_l in (-0.31, 0.31):
                box("leg", sx_l, sy_l, 0.365, 0.03, 0.03, 0.73, "alu_black")
        box("rail_l", 0.0, -0.31, 0.03, 0.48, 0.03, 0.03, "alu_black")
        box("rail_r", 0.0, 0.31, 0.03, 0.48, 0.03, 0.03, "alu_black")
        chair_at("ch", -0.42, 0.0, 0.0, exec_style=False)

    elif kind == "pc_desk":
        box("top", 0.0, 0.0, 0.74, 0.58, 0.84, 0.03, "wood_oak")
        for sx_l in (-0.25, 0.25):
            for sy_l in (-0.38, 0.38):
                box("leg", sx_l, sy_l, 0.365, 0.03, 0.03, 0.73, "alu_black")
        box("mon_stand", 0.14, 0.0, 0.85, 0.06, 0.14, 0.18, "alu_black")
        box("mon", 0.12, 0.0, 1.00, 0.03, 0.54, 0.32, "screen_black")
        box("kbd", -0.06, -0.05, 0.77, 0.14, 0.38, 0.02, "alu_black")
        box("mouse", -0.06, 0.21, 0.77, 0.09, 0.06, 0.025, "alu_black")
        chair_at("ch", -0.45, 0.0, 0.0, exec_style=True)

    elif kind == "pc_station_compact":
        box("mon_stand", 0.06, 0.0, 0.84, 0.05, 0.12, 0.16, "alu_black")
        box("mon", 0.04, 0.0, 0.98, 0.03, 0.50, 0.30, "screen_black")
        box("kbd", -0.10, -0.04, 0.78, 0.13, 0.36, 0.02, "alu_black")
        chair_at("ch", -0.46, 0.0, 0.0, exec_style=True)

    elif kind == "floating_bench":
        L = item.get("length", 2.8)
        D = item.get("depth", 0.50)
        box("slab", 0.0, 0.0, 0.0, D, L, 0.045, "wood_oak")
        box("led", -D / 2 + 0.05, 0.0, -0.03, 0.03, L - 0.10, 0.015, "led_warm")

    elif kind == "exec_desk":
        W = item.get("w", 1.50)
        D = item.get("d", 0.72)
        box("top", 0.0, 0.0, 0.74, D, W, 0.04, "wood_oak")
        box("modesty", D / 2 - 0.08, 0.0, 0.44, 0.03, W - 0.08, 0.56, "wood_oak")
        box("side_l", 0.0, -W / 2 + 0.03, 0.36, D - 0.04, 0.04, 0.72, "wood_oak")
        box("side_r", 0.0, W / 2 - 0.03, 0.36, D - 0.04, 0.04, 0.72, "wood_oak")
        chair_at("ch_exec", -0.52, 0.0, 0.0, exec_style=True)
        guest = item.get("guest", False)
        if guest is True or guest == 1:
            chair_at("ch_g1", 0.65, 0.0, math.pi, exec_style=False)
        elif guest == 2:
            chair_at("ch_g1", 0.72, -0.45, math.pi, exec_style=True)
            chair_at("ch_g2", 0.72, 0.45, math.pi, exec_style=True)

    elif kind == "l_desk":
        box("main", -0.10, 0.0, 0.74, 0.65, 1.60, 0.04, "wood_oak")
        box("ret", 0.35, 0.55, 0.74, 0.90, 0.55, 0.04, "wood_oak")
        box("ped_l", -0.10, -0.76, 0.36, 0.62, 0.04, 0.72, "alu_black")
        box("ped_r", 0.35, 0.78, 0.36, 0.85, 0.04, 0.72, "alu_black")
        chair_at("ch", 0.35, -0.15, math.radians(-135), exec_style=True)

    elif kind == "pc_unit":
        if item.get("dual"):
            for oy in (-0.28, 0.28):
                box(f"m_{oy}", 0.10, oy, 0.22, 0.03, 0.50, 0.30, "screen_black")
                box(f"st_{oy}", 0.12, oy, 0.09, 0.05, 0.12, 0.16, "alu_black")
        else:
            box("m", 0.10, 0.0, 0.23, 0.03, 0.54, 0.32, "screen_black")
            box("st", 0.12, 0.0, 0.09, 0.05, 0.14, 0.18, "alu_black")
        box("kbd", -0.08, 0.0, 0.015, 0.14, 0.38, 0.02, "alu_black")

    elif kind == "office_chair":
        chair_at("solo", 0.0, 0.0, 0.0, exec_style=True)

    elif kind == "reception_counter":
        L = item.get("length", 2.60)
        D = item.get("depth", 0.65)
        box("body", 0.0, 0.0, 0.48, D - 0.08, L - 0.04, 0.96, "wall_white_pure")
        box("top", 0.04, 0.0, 0.985, D + 0.06, L + 0.04, 0.05, "wood_oak")
        box("led_strip", D / 2 + 0.02, 0.0, 0.945, 0.03, L - 0.06, 0.025, "led_warm")
        box("toe", 0.0, 0.0, 0.03, D - 0.12, L - 0.08, 0.06, "alu_black")

    elif kind == "waiting_bench":
        seats = item.get("seats", 3)
        L = seats * 0.58
        box("beam", 0.0, 0.0, 0.34, 0.07, L - 0.10, 0.05, "alu_black")
        for lx_l in (-L / 2 + 0.22, L / 2 - 0.22):
            box(f"leg_{lx_l:.1f}", 0.0, lx_l, 0.17, 0.05, 0.05, 0.34, "alu_black")
            box(f"foot_{lx_l:.1f}", 0.0, lx_l, 0.02, 0.44, 0.05, 0.03, "alu_black")
        for i in range(seats):
            sy_l = -L / 2 + 0.29 + i * 0.58
            box(f"s_{i}", 0.03, sy_l, 0.42, 0.44, 0.48, 0.07, "fabric_blue")
            box(f"b_{i}", -0.18, sy_l, 0.66, 0.07, 0.48, 0.42, "fabric_blue")

    elif kind == "auditorium_row":
        seats = item.get("seats", 3)
        pitch = 0.50
        L = seats * pitch
        box("beam", 0.0, 0.0, 0.28, 0.06, L - 0.08, 0.05, "alu_black")
        for lx_l in (-L / 2 + 0.16, L / 2 - 0.16):
            box(f"leg_{lx_l:.1f}", 0.0, lx_l, 0.14, 0.05, 0.05, 0.28, "alu_black")
            box(f"foot_{lx_l:.1f}", 0.0, lx_l, 0.015, 0.42, 0.05, 0.03, "alu_black")
        for i in range(seats):
            sy_l = -L / 2 + (i + 0.5) * pitch
            box(f"s_{i}", 0.04, sy_l, 0.42, 0.44, 0.42, 0.08, "fabric_blue")
            box(f"b_{i}", -0.18, sy_l, 0.70, 0.08, 0.42, 0.50, "fabric_blue")
        for a_i in range(seats + 1):
            ay_l = -L / 2 + a_i * pitch
            box(f"arm_{a_i}", 0.02, ay_l, 0.55, 0.36, 0.035, 0.04, "alu_black")

    elif kind == "podium":
        box("base", 0.0, 0.0, 0.02, 0.48, 0.58, 0.04, "alu_black")
        box("col", -0.05, 0.0, 0.56, 0.18, 0.38, 1.04, "wood_oak")
        box("front", 0.14, 0.0, 0.58, 0.04, 0.52, 1.06, "blue_aviation")
        box("top", 0.02, 0.0, 1.12, 0.44, 0.60, 0.04, "wood_oak")

    elif kind == "whiteboard":
        W = item.get("w", 2.20)
        H = item.get("h", 1.05)
        box("frame", 0.0, 0.0, 0.0, 0.035, W + 0.05, H + 0.05, "alu_black")
        box("board", 0.015, 0.0, 0.0, 0.02, W, H, "wall_white_pure")

    elif kind == "wood_slats":
        W = item.get("w", 3.0)
        H = item.get("h", 3.0)
        n_slats = max(6, int(W / 0.08))
        for i in range(n_slats):
            sy_l = -W / 2 + (i + 0.5) * (W / n_slats)
            box(f"sl_{i}", 0.018, sy_l, 0.0, 0.035, 0.038, H, "wood_oak")

    elif kind == "accent_wall":
        W = item.get("w", 4.0)
        H = item.get("h", 3.0)
        box("panel", 0.01, 0.0, 0.0, 0.02, W, H, item.get("mat", "blue_aviation"))

    elif kind == "blue_stripe":
        W = item.get("w", 4.0)
        box("stripe", 0.01, 0.0, 0.0, 0.015, W, 0.18, "blue_aviation")

    elif kind == "tarima":
        W, D, H = item.get("w", 3.8), item.get("d", 1.15), item.get("h", 0.20)
        box("riser", 0.0, 0.0, H / 2 - 0.01, W, D, H - 0.02, "blue_aviation")
        box("deck", 0.0, 0.0, H - 0.01, W + 0.02, D + 0.02, 0.02, "terrazzo")

    elif kind == "copier":
        box("body", 0.0, 0.0, 0.48, 0.58, 0.62, 0.96, "wall_white_pure")
        box("top", 0.0, 0.0, 1.02, 0.56, 0.60, 0.14, "fabric_charcoal")

    elif kind == "printer_cabinet":
        box("cab", 0.0, 0.0, 0.40, 0.52, 0.72, 0.80, "wall_white_pure")
        box("top", 0.0, 0.0, 0.82, 0.54, 0.74, 0.03, "wood_oak")
        box("prn", 0.0, 0.0, 0.98, 0.44, 0.52, 0.30, "fabric_charcoal")

    elif kind == "bookshelf":
        W = item.get("w", 1.40)
        for sz_l in (-0.25, 0.22):
            box(f"sh_{sz_l:.1f}", 0.13, 0.0, sz_l, 0.26, W, 0.03, "wood_oak")
            for k in range(5):
                bmat = ["binder_blue", "binder_red", "binder_gray"][k % 3]
                box(f"b_{sz_l:.1f}_{k}", 0.12, -W / 2 + 0.14 + k * 0.09, sz_l + 0.16, 0.20, 0.06, 0.28, bmat)

    elif kind == "planter":
        sc = item.get("size", 1.1)
        cyl("pot", 0.0, 0.0, 0.22 * sc, 0.21 * sc, 0.44 * sc, "concrete_pot", segs=18)
        cyl("stem", 0.0, 0.0, 0.55 * sc, 0.04 * sc, 0.35 * sc, "plant_green", segs=10)
        for a_deg in range(0, 360, 40):
            ar = math.radians(a_deg)
            px, py, pz = local_pt(0.16 * sc * math.cos(ar), 0.16 * sc * math.sin(ar), 0.72 * sc)
            create_box(
                f"F_{idx}_fr_{a_deg}",
                px, py, pz,
                0.38 * sc, 0.09 * sc, 0.02 * sc,
                mats["plant_green"], col_furn,
                rot_z=rz + ar, rot_y=math.radians(24),
            )

    elif kind == "artwork":
        px, py, pz = local_pt(0.02, 0.0, 0.0)
        create_box(f"F_{idx}_frm", px, py, pz, 0.03, 1.10, 0.82, mats["alu_black"], col_furn, rot_z=rz)
        px2, py2, pz2 = local_pt(0.04, 0.0, 0.0)
        create_plane_uv(
            f"F_{idx}_art", px2, py2, pz2, 0.96, 0.68, mats["artwork_aero"], col_furn,
            rot_euler=(math.pi / 2, 0.0, rz + math.pi / 2),
        )

    elif kind == "flag_indoor":
        cyl("pole", 0.0, 0.0, 1.15, 0.018, 2.30, "gold", segs=12)
        cyl("base", 0.0, 0.0, 0.03, 0.16, 0.06, "gold", segs=16)
        fmat = "flag_venezuela" if item.get("flag") == "venezuela" else "flag_inac"
        px, py, pz = local_pt(0.0, 0.025, 1.85)
        create_plane_uv(f"F_{idx}_fl", px, py, pz, 0.72, 0.48, mats[fmat], col_furn, rot_euler=(math.pi / 2, 0.0, rz + math.pi))

    elif kind == "logo_wall":
        lkey = {"IUAC": "logo_iuac", "INAC": "logo_inac", "IUAC_INAC": "logo_iuac_inac"}[item.get("logo", "IUAC_INAC")]
        w_l = 1.90 if lkey == "logo_iuac_inac" else 1.15
        h_l = 0.78 if lkey == "logo_iuac_inac" else 0.78
        px, py, pz = local_pt(0.02, 0.0, 0.0)
        create_plane_uv(
            f"F_{idx}_lg", px, py, pz, w_l, h_l, mats[lkey], col_signs,
            rot_euler=(math.pi / 2, 0.0, rz + math.pi / 2),
        )

    elif kind == "sign_3d":
        create_text_3d(
            f"Sign_{idx}_{item['text']}", item["text"], x, y, z, item.get("rot", 0.0),
            0.22 if item["text"] == "IUAC" else 0.15, mats["alu_black"], col_signs
        )

    elif kind == "round_column":
        r_c = item.get("r", 0.16)
        h_c = item.get("h", 3.05)
        cyl("col", 0.0, 0.0, h_c / 2, r_c, h_c, "wall_stony", segs=24)
        cyl("base", 0.0, 0.0, 0.04, r_c + 0.01, 0.08, "alu_black", segs=24)

    elif kind == "kitchen_galley":
        L = item.get("length", 2.25)
        box("ctr", 0.0, 0.0, 0.45, 0.60, L, 0.90, "stainless")
        box("sink", 0.0, -0.55, 0.91, 0.42, 0.52, 0.04, "alu_black")
        box("griddle", 0.0, 0.50, 0.92, 0.50, 0.65, 0.06, "alu_silver")
        box("hood", -0.02, 0.50, 2.25, 0.62, 0.85, 0.45, "stainless")
        box("shelf", -0.14, -0.50, 1.55, 0.28, 0.95, 0.03, "stainless")

    elif kind == "kitchen_back":
        L = item.get("length", 1.05)
        box("ctr", 0.0, 0.0, 0.45, 0.55, L, 0.90, "stainless")
        box("oven", 0.0, 0.15, 1.06, 0.36, 0.52, 0.32, "alu_black")
        box("sh1", -0.12, 0.0, 1.55, 0.26, L, 0.03, "stainless")

    elif kind == "bar_ledge":
        box("ledge", 0.0, 0.0, 0.0, 0.34, item.get("length", 1.90), 0.05, "stone_beige")

    elif kind == "bar_stool":
        cyl("seat", 0.0, 0.0, 0.72, 0.18, 0.05, "wood_oak", segs=16)
        cyl("stem", 0.0, 0.0, 0.36, 0.025, 0.70, "alu_black", segs=10)
        cyl("foot", 0.0, 0.0, 0.02, 0.18, 0.03, "alu_black", segs=16)

    elif kind == "bath_vanity":
        L = item.get("length", 2.40)
        n = item.get("basins", 3)
        box("base", 0.0, 0.0, 0.41, 0.50, L, 0.82, "stone_beige")
        box("mirror", -0.22, 0.0, 1.48, 0.02, L - 0.12, 1.00, "glass_clear")
        for i in range(n):
            by_l = -L / 2 + (i + 0.5) * (L / n)
            cyl(f"bsn_{i}", 0.03, by_l, 0.84, 0.18, 0.05, "ceramic_white", segs=18)
            box(f"tap_{i}", -0.14, by_l, 0.89, 0.08, 0.03, 0.12, "stainless")

    elif kind == "wc_stall":
        box("side1", 0.0, -0.52, 0.95, 1.22, 0.04, 1.90, "partition_gray")
        box("side2", 0.0, 0.52, 0.95, 1.22, 0.04, 1.90, "partition_gray")
        box("door", 0.58, 0.0, 0.95, 0.04, 0.96, 1.80, "wood_oak")
        box("tank", -0.45, 0.0, 0.58, 0.18, 0.38, 0.38, "ceramic_white")
        cyl("bowl", -0.22, 0.0, 0.22, 0.18, 0.42, "ceramic_white", segs=16)

    elif kind == "urinal":
        box("div", 0.14, -0.28, 1.05, 0.34, 0.03, 0.85, "ceramic_white")
        box("body", 0.08, 0.0, 0.85, 0.24, 0.32, 0.52, "ceramic_white")

    elif kind == "toilet_unit":
        box("tank", 0.08, 0.0, 0.58, 0.18, 0.38, 0.38, "ceramic_white")
        cyl("bowl", 0.28, 0.0, 0.22, 0.18, 0.42, "ceramic_white", segs=16)

    elif kind == "shower_set":
        box("curb", 0.0, -0.68, 0.06, 1.05, 0.08, 0.12, "tile_bath")
        box("glass", -0.32, -0.68, 1.05, 0.42, 0.02, 1.95, "glass_clear")
        cyl("head", 0.0, 0.0, 2.05, 0.09, 0.03, "stainless", segs=14)

    elif kind == "bench_simple":
        box("bench", 0.0, 0.0, 0.24, item.get("w", 0.40), item.get("d", 1.0), 0.48, "wood_oak")

    elif kind == "utility_sink":
        box("batea", 0.0, 0.0, 0.35, 0.52, 0.62, 0.70, "ceramic_white")

    elif kind == "metal_rack":
        for sz_l in (0.30, 0.90, 1.50):
            box(f"sh_{sz_l:.1f}", 0.0, 0.0, sz_l, 0.40, 0.95, 0.03, "alu_silver")
        for lx_l in (-0.18, 0.18):
            for ly_l in (-0.45, 0.45):
                box(f"p_{lx_l}_{ly_l}", lx_l, ly_l, 0.85, 0.03, 0.03, 1.70, "alu_silver")

    elif kind == "trash_bin":
        box("b1", 0.0, -0.18, 0.30, 0.28, 0.28, 0.60, "stone_beige")
        box("b2", 0.0, 0.18, 0.30, 0.28, 0.28, 0.60, "microcement")


def build_blender_scene(spec: Dict[str, Any]):
    clear_scene()
    mats = build_materials()

    col_floors = get_or_create_collection("01_Pisos_y_Gradas")
    col_walls = get_or_create_collection("02_Muros_y_Vanos")
    col_ext = get_or_create_collection("03_Fachada_Exterior")
    col_ceil = get_or_create_collection("04_Techos_y_Luminarias")
    col_furn = get_or_create_collection("05_Mobiliario_y_Equipos")
    col_signs = get_or_create_collection("06_Senaletica_y_Logos")
    col_cam = get_or_create_collection("07_Camaras_y_Luces")

    # 1. Losas de piso, gradas y rampa
    for s in spec["slabs"]:
        cx = 0.5 * (s["x1"] + s["x2"])
        cy = 0.5 * (s["y1"] + s["y2"])
        cz = s["z"] + 0.5 * s["h"]
        create_box(f"Slab_{s['id']}", cx, cy, cz, s["x2"] - s["x1"], s["y2"] - s["y1"], s["h"], mats[s["mat"]], col_floors)

    for i, st in enumerate(spec["stairs_ramps"]["steps"]):
        cx = 0.5 * (st["x1"] + st["x2"])
        cy = 0.5 * (st["y1"] + st["y2"])
        create_box(f"Step_{i}", cx, cy, st["z"] + 0.5 * st["h"], st["x2"] - st["x1"], st["y2"] - st["y1"], st["h"], mats["terrazzo"], col_floors)

    rmp = spec["stairs_ramps"]["ramp"]
    # Cuña prismática exacta para la rampa accesible con mapeo UV y pasamanos ADA
    x1_r, x2_r = rmp["x1"], rmp["x2"]
    yl_r, yh_r = rmp["y_low"], rmp["y_high"]
    zl_r, zh_r = rmp["z_low"] + 0.002, rmp["z_high"]
    rmp_mesh = bpy.data.meshes.new("ADA_Ramp_m")
    verts = [
        (x1_r, yl_r, 0.0),
        (x2_r, yl_r, 0.0),
        (x2_r, yh_r, 0.0),
        (x1_r, yh_r, 0.0),
        (x1_r, yl_r, zl_r),
        (x2_r, yl_r, zl_r),
        (x2_r, yh_r, zh_r),
        (x1_r, yh_r, zh_r),
    ]
    faces = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    rmp_mesh.from_pydata(verts, [], faces)
    rmp_mesh.update()
    bm_r = bmesh.new()
    bm_r.from_mesh(rmp_mesh)
    uv_r = bm_r.loops.layers.uv.verify()
    for f_r in bm_r.faces:
        for lp_r in f_r.loops:
            lp_r[uv_r].uv = (lp_r.vert.co.x / 1.2, lp_r.vert.co.y / 1.2)
    bm_r.to_mesh(rmp_mesh)
    bm_r.free()
    rmp_obj = bpy.data.objects.new("ADA_Ramp", rmp_mesh)
    rmp_obj.data.materials.append(mats["terrazzo"])
    link_obj(rmp_obj, col_floors)

    # Bandas antideslizantes y pasamanos inoxidable divisorio
    x_strip_max = min(x2_r, 19.16)
    create_box("ADA_Ramp_StripBot", 0.5 * (x1_r + 0.04 + x_strip_max), yl_r - 0.04, rmp["z_low"] + 0.004, x_strip_max - (x1_r + 0.04), 0.05, 0.004, mats["alu_black"], col_floors)
    create_box("ADA_Ramp_StripTop", 0.5 * (x1_r + 0.04 + x_strip_max), yh_r + 0.04, zh_r - 0.001, x_strip_max - (x1_r + 0.04), 0.05, 0.004, mats["alu_black"], col_floors)

    def _ramp_z(y_v: float) -> float:
        return zl_r + ((yl_r - y_v) / (yl_r - yh_r)) * (zh_r - zl_r)

    def _sloped_cyl(cname: str, p1: Tuple[float, float, float], p2: Tuple[float, float, float], rad: float):
        v1, v2 = Vector(p1), Vector(p2)
        d = v2 - v1
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=rad, depth=d.length, location=tuple(v1 + 0.5 * d))
        obj = bpy.context.active_object
        obj.name = cname
        obj.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        obj.data.materials.append(mats["stainless"])
        link_obj(obj, col_floors)

    rx_rail = x1_r + 0.025
    for idx_p, py_p in enumerate((yl_r - 0.05, 0.5 * (yl_r + yh_r), yh_r + 0.05)):
        create_cyl(f"ADA_RailPost_{idx_p}", rx_rail, py_p, _ramp_z(py_p) + 0.42, 0.018, 0.84, mats["stainless"], col_floors, segs=12)
    _sloped_cyl("ADA_RailTop", (rx_rail, yl_r - 0.05, _ramp_z(yl_r - 0.05) + 0.84), (rx_rail, yh_r + 0.05, _ramp_z(yh_r + 0.05) + 0.84), 0.020)
    _sloped_cyl("ADA_RailMid", (rx_rail, yl_r - 0.05, _ramp_z(yl_r - 0.05) + 0.45), (rx_rail, yh_r + 0.05, _ramp_z(yh_r + 0.05) + 0.45), 0.014)

    # 2. Muros, revestimientos exteriores, vidrios, marcos y puertas
    for w in spec["walls"]:
        sliced = rao_3d_spec.slice_wall_boxes(w)
        for j, wb in enumerate(sliced["wall_boxes"]):
            create_box(
                f"W_{w['id']}_{j}",
                wb["cx"], wb["cy"], wb["cz"],
                wb["length"], wb["thick"], wb["height"],
                mats[wb["mat"]], col_walls, rot_z=wb["rot_z"],
            )
            # Zócalo negro mate en base de muros interiores
            if wb["cz"] - wb["height"] / 2.0 <= w["z_base"] + 0.05:
                create_box(
                    f"Zoc_{w['id']}_{j}",
                    wb["cx"], wb["cy"], w["z_base"] + 0.045,
                    wb["length"], wb["thick"] + 0.012, 0.09,
                    mats["alu_black"], col_walls, rot_z=wb["rot_z"],
                )
        for j, eb in enumerate(sliced["ext_boxes"]):
            create_box(
                f"ExtClad_{w['id']}_{j}",
                eb["cx"], eb["cy"], eb["cz"],
                eb["length"], eb["thick"], eb["height"],
                mats[eb["mat"]], col_walls, rot_z=eb["rot_z"],
            )
        for j, fb in enumerate(sliced["frame_boxes"]):
            create_box(
                f"Frm_{w['id']}_{j}",
                fb["cx"], fb["cy"], fb["cz"],
                fb["length"], fb["thick"], fb["height"],
                mats[fb["mat"]], col_walls, rot_z=fb["rot_z"],
            )
        for j, gb in enumerate(sliced["glass_boxes"]):
            create_box(
                f"Gls_{w['id']}_{j}",
                gb["cx"], gb["cy"], gb["cz"],
                gb["length"], gb["thick"], gb["height"],
                mats[gb["mat"]], col_walls, rot_z=gb["rot_z"],
            )
        for j, dl in enumerate(sliced["door_leaves"]):
            ang = dl["rot_z"]
            half_len = (dl["w"] / 2.0) * dl["dir"]
            cx = dl["hx"] + math.cos(ang) * half_len
            cy = dl["hy"] + math.sin(ang) * half_len
            cz = dl["hz"] + dl["h"] / 2.0
            dmat = "glass_clear" if dl["kind"] == "glass_door" else (
                "glass_frosted" if dl["kind"] == "frosted_door" else (
                    "alu_black" if dl["kind"] == "black_door" else (
                        "wall_white_pure" if dl["kind"] == "white_door" else "wood_door_dark"
                    )
                )
            )
            create_box(f"Door_{w['id']}_{j}", cx, cy, cz, dl["w"], dl["t"], dl["h"], mats[dmat], col_walls, rot_z=ang)
            if dl["kind"] == "glass_door":
                # Marco alrededor de la hoja de vidrio
                create_box(f"DoorFrmB_{w['id']}_{j}", cx, cy, dl["hz"] + 0.12, dl["w"], 0.05, 0.22, mats["alu_black"], col_walls, rot_z=ang)

    # 3. Fachada Exterior, Pórtico, Banner BAER, Torreta de Vidrio, Banderas y Palmas
    ext = spec["exterior"]
    can = ext["canopy"]
    create_box(
        "Ext_Canopy",
        0.5 * (can["x1"] + can["x2"]), 0.5 * (can["y1"] + can["y2"]), can["z"] + 0.5 * can["h"],
        can["x2"] - can["x1"], can["y2"] - can["y1"], can["h"],
        mats["blue_aviation"], col_ext,
    )
    create_box(
        "Ext_Canopy_Soffit",
        0.5 * (can["x1"] + can["x2"]), 0.5 * (can["y1"] + can["y2"]), can["z"] - 0.01,
        can["x2"] - can["x1"] - 0.04, can["y2"] - can["y1"] - 0.04, 0.03,
        mats["wall_white_pure"], col_ext,
    )
    for idx_c, (cx_c, cy_c) in enumerate(ext["canopy_columns"]):
        create_cyl(f"Ext_CanopyCol_{idx_c}", cx_c, cy_c, can["z"] / 2, 0.22, can["z"], mats["wall_white_pure"], col_ext, segs=24)

    rb = ext["red_banner"]
    create_box(
        "Ext_Banner_Backing",
        0.5 * (rb["x1"] + rb["x2"]), rb["y"] + 0.03, 0.5 * (rb["z1"] + rb["z2"]),
        rb["x2"] - rb["x1"], 0.05, rb["z2"] - rb["z1"],
        mats["red_accent"], col_ext,
    )
    create_plane_uv(
        "Ext_Banner_BAER",
        0.5 * (rb["x1"] + rb["x2"]), rb["y"] - 0.01, 0.5 * (rb["z1"] + rb["z2"]),
        rb["x2"] - rb["x1"], rb["z2"] - rb["z1"],
        mats["banner_baer"], col_ext, rot_euler=(math.pi / 2, 0.0, 0.0),
    )

    # Torre circular de vidrio (si está definida en la especificación)
    gt = ext.get("glass_tower_bay")
    if gt:
        create_cyl("Ext_GlassTower_Glass", gt["cx"], gt["cy"], gt["z_base"] + 0.5 * gt["h"], gt["r"], gt["h"], mats["glass_clear"], col_ext, segs=28)
        create_cyl("Ext_GlassTower_Cap", gt["cx"], gt["cy"], gt["z_base"] + gt["h"] + 0.18, gt["r"] + 0.08, 0.36, mats["blue_aviation"], col_ext, segs=28)
        for band_z in (0.20, 2.75, 5.10):
            create_cyl(f"Ext_GlassTower_Ring_{band_z:.1f}", gt["cx"], gt["cy"], band_z, gt["r"] + 0.03, 0.14, mats["blue_aviation"], col_ext, segs=28)

    # Logo IUAC grande sobre la fachada azul (sobre la fachada sur continua y=0.0)
    create_plane_uv("Ext_Logo_IUAC_Facade", 18.0, -0.115, 2.45, 2.20, 1.45, mats["logo_iuac"], col_signs, rot_euler=(math.pi / 2, 0.0, 0.0))

    # Banderas exteriores
    for i, fp in enumerate(ext["flagpoles"]):
        create_cyl(f"Ext_FlagPole_{i}", fp["x"], fp["y"], fp["h"] / 2, 0.04, fp["h"], mats["alu_silver"], col_ext, segs=12)
        fmat = "flag_venezuela" if fp["flag"] == "venezuela" else "flag_inac"
        create_plane_uv(f"Ext_Flag_{i}", fp["x"] + 0.72, fp["y"], fp["h"] - 0.55, 1.40, 0.90, mats[fmat], col_ext, rot_euler=(math.pi / 2, 0.0, 0.0))

    # Palmeras exteriores (frondas arqueadas hacia abajo como palmas reales)
    for i, (px, py) in enumerate(ext["exterior_palms"]):
        create_cyl(f"Ext_PalmTrunk_{i}", px, py, 1.50, 0.14, 3.00, mats["wood_oak"], col_ext, segs=12)
        create_cyl(f"Ext_PalmCrown_{i}", px, py, 3.05, 0.24, 0.30, mats["plant_green"], col_ext, segs=12)
        for ang_d in range(0, 360, 36):
            ar = math.radians(ang_d)
            create_box(
                f"Ext_PalmFrond1_{i}_{ang_d}",
                px + 0.55 * math.cos(ar), py + 0.55 * math.sin(ar), 3.12,
                1.05, 0.26, 0.035, mats["plant_green"], col_ext, rot_z=ar, rot_y=math.radians(12),
            )
            create_box(
                f"Ext_PalmFrond2_{i}_{ang_d}",
                px + 1.25 * math.cos(ar), py + 1.25 * math.sin(ar), 2.86,
                0.85, 0.20, 0.03, mats["plant_green"], col_ext, rot_z=ar, rot_y=math.radians(38),
            )

    # 4. Techos / Cielorrasos Drywall con Foseados LED perimetrales y Paneles Lumínicos
    for c_item in spec["ceilings"]:
        cx = 0.5 * (c_item["x1"] + c_item["x2"])
        cy = 0.5 * (c_item["y1"] + c_item["y2"])
        w_c = c_item["x2"] - c_item["x1"]
        d_c = c_item["y2"] - c_item["y1"]
        z_c = c_item["z"]
        create_box(f"Ceil_{c_item['id']}", cx, cy, z_c + 0.06, w_c, d_c, 0.10, mats["wall_white_pure"], col_ceil)
        if c_item.get("cove"):
            # 4 tiras LED perimetrales finas en foseado (no una placa completa)
            m_off = 0.14
            create_box(f"CoveS_{c_item['id']}", cx, c_item["y1"] + m_off, z_c - 0.005, max(0.2, w_c - 0.28), 0.05, 0.02, mats["led_warm"], col_ceil)
            create_box(f"CoveN_{c_item['id']}", cx, c_item["y2"] - m_off, z_c - 0.005, max(0.2, w_c - 0.28), 0.05, 0.02, mats["led_warm"], col_ceil)
            create_box(f"CoveW_{c_item['id']}", c_item["x1"] + m_off, cy, z_c - 0.005, 0.05, max(0.2, d_c - 0.28), 0.02, mats["led_warm"], col_ceil)
            create_box(f"CoveE_{c_item['id']}", c_item["x2"] - m_off, cy, z_c - 0.005, 0.05, max(0.2, d_c - 0.28), 0.02, mats["led_warm"], col_ceil)
        if c_item.get("skylight"):
            for lx in range(13, 21, 1):
                create_box(f"SkylightLouver_{lx}", lx + 0.3, cy, z_c - 0.08, 0.12, d_c - 0.6, 0.18, mats["wall_white_pure"], col_ceil)
        else:
            # Paneles LED empotrados en retícula limpia
            nx = max(1, int(w_c / 2.6))
            ny = max(1, int(d_c / 2.6))
            for ix in range(nx):
                for iy in range(ny):
                    px = c_item["x1"] + (ix + 0.5) * (w_c / nx)
                    py = c_item["y1"] + (iy + 0.5) * (d_c / ny)
                    create_box(f"LedPnl_{c_item['id']}_{ix}_{iy}", px, py, z_c - 0.005, 0.58, 0.58, 0.02, mats["led_panel"], col_ceil)

    # 5. Mobiliario y Señalética 3D
    for idx, f_item in enumerate(spec["furniture"]):
        build_furniture_item(idx, f_item, mats, col_furn, col_signs)

    # 6. Iluminación de Escena (Sol + Luces de Área Interiores)
    scene = bpy.context.scene
    world = bpy.data.worlds.new("IUAC_World")
    scene.world = world
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.72, 0.84, 0.98, 1.0)
    bg.inputs["Strength"].default_value = 0.85

    sun_data = bpy.data.lights.new(name="Sun_Key", type="SUN")
    sun_data.energy = 3.2
    sun_data.color = (1.0, 0.96, 0.90)
    sun_obj = bpy.data.objects.new("Sun_Key", sun_data)
    sun_obj.rotation_euler = (math.radians(48), math.radians(15), math.radians(-35))
    link_obj(sun_obj, col_cam)

    # Luces suaves de relleno interior en zonas clave para que los renders interiores luzcan limpios
    fill_lights = [
        ("L_Rec", 4.5, 2.25, 2.70, 120, 3.0),
        ("L_Vest", 5.8, 12.0, 2.70, 140, 4.0),
        ("L_Fox", 1.75, 15.2, 2.75, 120, 3.0),
        ("L_Caf", 1.25, 22.5, 2.75, 80, 2.0),
        ("L_Coord", 11.75, 20.5, 2.75, 220, 4.5),
        ("L_Pasillo", 16.5, 16.0, 2.75, 200, 5.0),
        ("L_HallSur", 17.0, 9.5, 3.85, 280, 5.0),
        ("L_Hotel", 17.0, 3.25, 2.95, 175, 4.0),
        ("L_Mike", 23.5, 23.5, 2.75, 180, 3.8),
        ("L_Lima", 18.75, 21.5, 2.75, 180, 4.0),
        ("L_Jef", 10.0, 3.50, 2.95, 160, 4.2),
        ("L_Sec", 10.0, 9.0, 2.95, 110, 3.0),
        ("L_Aud1", 5.5, 29.25, 2.90, 220, 4.5),
        ("L_Aud2", 11.5, 29.25, 2.90, 220, 4.5),
        ("L_Stage", 15.2, 29.65, 2.90, 200, 3.2),
        ("L_BanNW", 1.25, 25.75, 2.80, 90, 2.2),
    ]
    for lname, lx, ly, lz, lpow, lsize in fill_lights:
        ldata = bpy.data.lights.new(name=lname, type="AREA")
        ldata.energy = lpow
        ldata.size = lsize
        ldata.color = (1.0, 0.94, 0.85)
        lobj = bpy.data.objects.new(lname, ldata)
        lobj.location = (lx, ly, lz)
        link_obj(lobj, col_cam)

    # Ajustes de Motor de Render (EEVEE alta calidad)
    try:
        scene.render.engine = "BLENDER_EEVEE"
    except TypeError:
        pass
    eevee = scene.eevee
    eevee.taa_render_samples = 32
    eevee.use_gtao = True
    eevee.gtao_distance = 0.9
    eevee.use_ssr = True
    eevee.use_ssr_refraction = True
    eevee.use_bloom = True
    eevee.bloom_intensity = 0.04
    eevee.shadow_cube_size = "2048"
    eevee.shadow_cascade_size = "2048"
    eevee.use_soft_shadows = True

    bg.inputs["Color"].default_value = (0.36, 0.62, 0.94, 1.0)
    bg.inputs["Strength"].default_value = 0.95

    scene.render.resolution_x = 1600
    scene.render.resolution_y = 900
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    return col_ceil, col_cam


def add_camera(name: str, loc: Tuple[float, float, float], target: Tuple[float, float, float], lens: float, col_cam):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens
    cam_data.clip_start = 0.05
    cam_data.clip_end = 250.0
    cam_obj = bpy.data.objects.new(name, cam_data)
    cam_obj.location = loc
    direction = Vector(target) - Vector(loc)
    rot_quat = direction.to_track_quat("-Z", "Y")
    cam_obj.rotation_euler = rot_quat.to_euler()
    link_obj(cam_obj, col_cam)
    return cam_obj


def main():
    spec = rao_3d_spec.build_rao_spec()
    col_ceil, col_cam = build_blender_scene(spec)

    # Empaquetar todas las texturas dentro del .blend para portabilidad total
    try:
        bpy.ops.file.pack_all()
    except Exception as ex:
        print("Aviso pack_all:", ex)

    # Crear cámaras de entrega
    cameras = [
        ("01_Vista_Isometrica_General.png", (-15.5, -21.5, 33.5), (14.5, 15.2, 0.8), 32.0, False),
        ("02_Vista_Isometrica_Ala_Este.png", (43.5, 38.5, 27.5), (14.8, 16.0, 0.8), 32.0, False),
        ("03_Fachada_Exterior.png", (9.5, -20.0, 3.3), (11.0, 1.5, 2.1), 26.0, True),
        ("04_Interior_Recepcion.png", (6.8, 2.25, 1.55), (2.5, 2.65, 1.35), 22.0, True),
        ("05_Interior_Ala_Sur_Aula_Avion.png", (17.3, 15.8, 1.75), (16.5, 6.5, 1.25), 21.0, True),
        ("06_Interior_Coordinacion_Academica.png", (11.75, 18.60, 1.55), (11.75, 23.2, 1.35), 18.0, True),
        ("07_Interior_Jefatura.png", (10.0, 6.45, 1.85), (10.0, 0.5, 1.30), 21.0, True),
        ("08_Detalle_Rampa_Pasillo.png", (16.6, 16.2, 1.65), (18.4, 12.6, 0.25), 22.0, True),
        ("09_Interior_Auditorio.png", (1.2, 29.25, 1.95), (16.0, 29.55, 1.35), 19.0, True),
    ]

    cam_objs = {}
    for fname, loc, tgt, lens, show_ceil in cameras:
        cam_objs[fname] = (add_camera("Cam_" + fname[:-4], loc, tgt, lens, col_cam), show_ceil)

    # Guardar .blend con techos visibles por defecto (vista completa)
    col_ceil.hide_render = False
    col_ceil.hide_viewport = False
    bpy.context.scene.camera = cam_objs["01_Vista_Isometrica_General.png"][0]
    blend_path = OUT_DIR / "IUAC_Planta_Baja_RAO_3D.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    print("Archivo Blender guardado:", blend_path)

    # Renderizar vistas (todas por defecto, o filtradas con RAO_RENDER_ONLY ej. "02,07")
    only_raw = os.environ.get("RAO_RENDER_ONLY", "").strip()
    only_prefixes = [p.strip() for p in only_raw.split(",") if p.strip()]
    for fname, (cam, show_ceil) in cam_objs.items():
        if only_prefixes and not any(fname.startswith(pref) for pref in only_prefixes):
            continue
        col_ceil.hide_render = not show_ceil
        bpy.context.scene.camera = cam
        out_png = RENDERS_DIR / fname
        bpy.context.scene.render.filepath = str(out_png)
        bpy.ops.render.render(write_still=True)
        print("Render generado:", out_png)


if __name__ == "__main__":
    main()
