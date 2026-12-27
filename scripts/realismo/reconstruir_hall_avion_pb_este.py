"""
scripts/realismo/reconstruir_hall_avion_pb_este.py

Reconstrucción 100% idempotente del Hall Principal de PB Ala Este (techo
modular sobre rampa/escalones, techo modular de alcoba Este, atrio de doble
altura con claraboya real de 11 ranuras y recorte de cubiertas exteriores) y
de la fachada 3D e interior del Aula Avión (Hotel + India), además de la
corrección de puertas blancas del Hall y del Z-fighting de piso Mesh_38/39.

Basado en fotos reales inéditas de `Banco de Fotos/Originales_Respaldo`
(IMG_5745, IMG_5746, IMG_5748, IMG_5749, IMG_5750, IMG_5751, IMG_5753,
IMG_5756, IMG_5758.HEIC, IMG_5764.HEIC, IMG_5765.HEIC) y 76.png, 34.png,
39.png, 41.png.

Uso:
  blender --background 10_MAESTRO_REALISMO_L4.blend --python-exit-code 1 \
    --python scripts/realismo/reconstruir_hall_avion_pb_este.py -- \
    --output 10_MAESTRO_REALISMO_L4.blend \
    --report-json pb_hall_avion_report.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT_NAME = "INT_FINAL_Edificio_IUAC_Root"
ANCHOR_NAME = "_Anchor_PB_Ala_Este_02B"
TECHOS_PARENT_NAME = "02_Techos_LED"
PAREDES_PARENT_NAME = "Paredes_Puertas_Ventanas"
PGR_NAME = "Pisos_Gradas_Rampa"

COL_PB_NAME = "PB_Ala_Este_02B_Integrada"
COL_TECHOS_NAME = "PB_02B_Techos_LED"
COL_EXT_NAME = "05_Ext_Fachada_Airside"

PREFIX = "PB_HallAvion_"

# Materials reused from master blend
MAT_WALL_WHITE = "Pared_Pintura_Blanca_Cepillada.002"
MAT_GRID_WHITE = "M1_PA_Ceiling_Grid_White"
MAT_LED_EMIT = "Material_57"
MAT_FLOOR_GRANITE = "Bano_Piso_Granito_Gris.002"
MAT_DARK_TRIM = "Material_40"
MAT_GLASS_TINT = "Material_48"
MAT_DOOR_WHITE = "Puerta_BK_Blanca_Satinada"
MAT_ROOF_RED = "Membrana_Azotea_Rojo_Terracota_PBR"

# New procedural materials created by this script (0 external images)
MAT_ACOUSTIC_TILE = "PB_HallAvion_Mat_Plafon_Acustico"
MAT_SKYLIGHT_GLASS = "PB_HallAvion_Mat_Claraboya_Translucido"
MAT_FUSELAGE_WHITE = "PB_Avion_Fuselaje_Blanco"
MAT_FUSELAGE_NAVY = "PB_Avion_Azul_Marino"
MAT_FUSELAGE_BRONZE = "PB_Avion_Bronce_Franja"
MAT_AVION_GLASS = "PB_Avion_Vidrio_Polarizado"
MAT_HVAC_ALU = "PB_HallAvion_Mat_Difusor_Aluminio"

# Key geometry constants in _Anchor_PB_Ala_Este_02B local space (AX, AY, AZ)
SKYLIGHT_X0, SKYLIGHT_X1 = 12.450, 19.750
SKYLIGHT_Y0, SKYLIGHT_Y1 = 7.200, 10.300
ATRIUM_Z_TOP = 4.350

HALL_MOD_Z = 3.060
ALCOBA_MOD_Z = 2.780

FUS_X0, FUS_X1 = 12.075, 20.000
FUS_Y_BACK = 6.425
FUS_Y_WALL = 6.575
FUS_Z0, FUS_Z1 = 0.240, 2.680
FUS_CROWN_Z0 = 2.280

UV_OX = 3.44
UV_OY = 0.44
UV_FLOOR_SCALE = 1.05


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


def _remove_obj(obj: bpy.types.Object | None) -> bool:
    if obj is None:
        return False
    me = obj.data if obj.type == "MESH" else None
    bpy.data.objects.remove(obj, do_unlink=True)
    if me is not None and me.users == 0:
        bpy.data.meshes.remove(me)
    return True


def _ensure_obj(
    name: str,
    col: bpy.types.Collection,
    parent: bpy.types.Object,
    use_existing_data: bool = False,
) -> bpy.types.Object:
    ob = bpy.data.objects.get(name)
    if ob is None:
        me = bpy.data.meshes.new(name + "_Mesh")
        ob = bpy.data.objects.new(name, me)
        col.objects.link(ob)
    else:
        for c in list(ob.users_collection):
            if c != col:
                c.objects.unlink(ob)
        if ob.name not in col.objects:
            col.objects.link(ob)
        if not use_existing_data and ob.data is not None:
            ob.data.clear_geometry()
    ob.parent = parent
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.location = (0.0, 0.0, 0.0)
    ob.rotation_euler = (0.0, 0.0, 0.0)
    ob.scale = (1.0, 1.0, 1.0)
    return ob


def _bbox_in_space(obj: bpy.types.Object, inv_space: Matrix) -> tuple[float, float, float, float, float, float]:
    if obj.type == "MESH" and obj.data and len(obj.data.vertices) > 0:
        pts = [inv_space @ (obj.matrix_world @ v.co) for v in obj.data.vertices]
    else:
        pts = [inv_space @ (obj.matrix_world @ Vector(c)) for c in obj.bound_box]
    return (
        min(p.x for p in pts),
        max(p.x for p in pts),
        min(p.y for p in pts),
        max(p.y for p in pts),
        min(p.z for p in pts),
        max(p.z for p in pts),
    )


def _apply_box_uvs(bm: bmesh.types.BMesh, scale: float = 1.0, ox: float = 0.0, oy: float = 0.0) -> None:
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        if az >= ax and az >= ay:
            for lp in f.loops:
                c = lp.vert.co
                lp[uv_layer].uv = ((c.x - ox) / scale, (c.y - oy) / scale)
        elif ax >= ay:
            for lp in f.loops:
                c = lp.vert.co
                lp[uv_layer].uv = ((c.y - oy) / scale, c.z / scale)
        else:
            for lp in f.loops:
                c = lp.vert.co
                lp[uv_layer].uv = ((c.x - ox) / scale, c.z / scale)


def _add_box(
    bm: bmesh.types.BMesh,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat_idx: int = 0,
    skip_faces: tuple[str, ...] = (),
) -> list[bmesh.types.BMFace]:
    v000 = bm.verts.new((x0, y0, z0))
    v100 = bm.verts.new((x1, y0, z0))
    v110 = bm.verts.new((x1, y1, z0))
    v010 = bm.verts.new((x0, y1, z0))
    v001 = bm.verts.new((x0, y0, z1))
    v101 = bm.verts.new((x1, y0, z1))
    v111 = bm.verts.new((x1, y1, z1))
    v011 = bm.verts.new((x0, y1, z1))
    specs = [
        ("bottom", (v000, v010, v110, v100)),
        ("top", (v001, v101, v111, v011)),
        ("south", (v000, v100, v101, v001)),
        ("north", (v010, v011, v111, v110)),
        ("west", (v000, v001, v011, v010)),
        ("east", (v100, v110, v111, v101)),
    ]
    created = []
    for side, verts in specs:
        if side in skip_faces:
            continue
        f = bm.faces.new(verts)
        f.material_index = mat_idx
        created.append(f)
    return created


def _finalize_mesh(
    ob: bpy.types.Object,
    bm: bmesh.types.BMesh,
    to_parent: Matrix,
    materials: list[bpy.types.Material],
    uv_scale: float = 1.0,
    uv_ox: float = 0.0,
    uv_oy: float = 0.0,
    recalc_normals: bool = True,
    smooth_angle_deg: float | None = None,
) -> None:
    if recalc_normals:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _apply_box_uvs(bm, scale=uv_scale, ox=uv_ox, oy=uv_oy)
    # CRITICAL in Blender 3.6: assign material slots BEFORE bm.to_mesh(),
    # because ob.data.materials.clear() resets every polygon material_index to 0!
    ob.data.materials.clear()
    for m in materials:
        ob.data.materials.append(m)

    bmesh.ops.transform(bm, matrix=to_parent, verts=bm.verts)
    bm.to_mesh(ob.data)
    bm.free()

    if smooth_angle_deg is not None:
        ob.data.use_auto_smooth = True
        ob.data.auto_smooth_angle = math.radians(smooth_angle_deg)
    ob.data.update()


# ---------------------------------------------------------------------------
# Procedural Materials (zero external textures -> 0 unpacked images)
# ---------------------------------------------------------------------------
def _get_or_make_mat(name: str) -> bpy.types.Material:
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    return mat


def _build_materials() -> dict[str, bpy.types.Material]:
    mats = {}

    # 1. Plafón acústico blanco mate micro-punteado procedural
    m = _get_or_make_mat(MAT_ACOUSTIC_TILE)
    nt = m.node_tree
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.85, 0.85, 0.83, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.84
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 180.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.72
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats[MAT_ACOUSTIC_TILE] = m

    # 2. Policarbonato / vidrio esmerilado translúcido de claraboya
    m = _get_or_make_mat(MAT_SKYLIGHT_GLASS)
    nt = m.node_tree
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lp = nt.nodes.new("ShaderNodeLightPath")
    transp_shadow = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp_shadow.inputs["Color"].default_value = (0.94, 0.96, 0.98, 1.0)
    transp_cam = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp_cam.inputs["Color"].default_value = (0.88, 0.94, 1.00, 1.0)
    translucent = nt.nodes.new("ShaderNodeBsdfTranslucent")
    translucent.inputs["Color"].default_value = (0.84, 0.93, 1.00, 1.0)
    glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
    glossy.inputs["Color"].default_value = (0.92, 0.96, 1.00, 1.0)
    glossy.inputs["Roughness"].default_value = 0.18
    mix_cam1 = nt.nodes.new("ShaderNodeMixShader")
    mix_cam1.inputs["Fac"].default_value = 0.42
    mix_cam2 = nt.nodes.new("ShaderNodeMixShader")
    mix_cam2.inputs["Fac"].default_value = 0.14
    mix_shadow = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(transp_cam.outputs["BSDF"], mix_cam1.inputs[1])
    nt.links.new(translucent.outputs["BSDF"], mix_cam1.inputs[2])
    nt.links.new(mix_cam1.outputs["Shader"], mix_cam2.inputs[1])
    nt.links.new(glossy.outputs["BSDF"], mix_cam2.inputs[2])
    nt.links.new(lp.outputs["Is Shadow Ray"], mix_shadow.inputs["Fac"])
    nt.links.new(mix_cam2.outputs["Shader"], mix_shadow.inputs[1])
    nt.links.new(transp_shadow.outputs["BSDF"], mix_shadow.inputs[2])
    nt.links.new(mix_shadow.outputs["Shader"], out.inputs["Surface"])
    m.blend_method = "BLEND"
    mats[MAT_SKYLIGHT_GLASS] = m

    # 3. Blanco fuselaje aeronáutico satinado
    def _painted_metal(mat_name: str, color: tuple, rough: float, metallic: float = 0.04, bump_str: float = 0.025):
        mt = _get_or_make_mat(mat_name)
        n = mt.node_tree
        o = n.nodes.new("ShaderNodeOutputMaterial")
        b = n.nodes.new("ShaderNodeBsdfPrincipled")
        b.inputs["Base Color"].default_value = (*color, 1.0)
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metallic
        if "Clearcoat" in b.inputs:
            b.inputs["Clearcoat"].default_value = 0.12
            b.inputs["Clearcoat Roughness"].default_value = 0.35
        tc = n.nodes.new("ShaderNodeTexCoord")
        ns = n.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = 65.0
        ns.inputs["Detail"].default_value = 4.0
        bp = n.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump_str
        bp.inputs["Distance"].default_value = 0.001
        n.links.new(tc.outputs["Object"], ns.inputs["Vector"])
        n.links.new(ns.outputs["Fac"], bp.inputs["Height"])
        n.links.new(bp.outputs["Normal"], b.inputs["Normal"])
        n.links.new(b.outputs["BSDF"], o.inputs["Surface"])
        return mt

    mats[MAT_FUSELAGE_WHITE] = _painted_metal(MAT_FUSELAGE_WHITE, (0.80, 0.79, 0.76), rough=0.36, metallic=0.04)
    mats[MAT_FUSELAGE_NAVY] = _painted_metal(MAT_FUSELAGE_NAVY, (0.008, 0.030, 0.072), rough=0.40, metallic=0.06)
    mats[MAT_FUSELAGE_BRONZE] = _painted_metal(MAT_FUSELAGE_BRONZE, (0.105, 0.044, 0.015), rough=0.36, metallic=0.15)

    # 4. Difusor HVAC aluminio anodizado mate
    m = _get_or_make_mat(MAT_HVAC_ALU)
    nt = m.node_tree
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.76, 0.78, 0.80, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.65
    bsdf.inputs["Roughness"].default_value = 0.34
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats[MAT_HVAC_ALU] = m

    # 5. Vidrio polarizado oscuro del Aula Avión (ahumado desde Hall, translúcido desde interior)
    m = _get_or_make_mat(MAT_AVION_GLASS)
    nt = m.node_tree
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lp = nt.nodes.new("ShaderNodeLightPath")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.14, 0.16, 0.17, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.04
    bsdf.inputs["IOR"].default_value = 1.45
    if "Transmission" in bsdf.inputs:
        bsdf.inputs["Transmission"].default_value = 0.78
    elif "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.78
    transp_sh = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp_sh.inputs["Color"].default_value = (0.65, 0.68, 0.70, 1.0)
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix_sh.inputs["Fac"])
    nt.links.new(bsdf.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(transp_sh.outputs["BSDF"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    m.blend_method = "BLEND"
    mats[MAT_AVION_GLASS] = m

    return mats


# ---------------------------------------------------------------------------
# 1B & 1C: Modular drop ceiling builder (0 coplanar '+' Z-fighting dots)
# ---------------------------------------------------------------------------
def _build_modular_ceiling(
    tag: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z_bot: float,
    pitch: float,
    diffusers: list[tuple[float, float]],
    downlights: list[tuple[float, float]],
    col: bpy.types.Collection,
    parent: bpy.types.Object,
    to_parent: Matrix,
    mat_tile: bpy.types.Material,
    mat_grid: bpy.types.Material,
    mat_led: bpy.types.Material,
    mat_alu: bpy.types.Material,
    mat_dark: bpy.types.Material,
) -> list[str]:
    created_names = []

    # Acoustic slab (above the T-grid flanges)
    slab_ob = _ensure_obj(f"{PREFIX}TechoMod_{tag}_Plafon", col, parent)
    bm = bmesh.new()
    _add_box(bm, x0, x1, y0, y1, z_bot + 0.004, z_bot + 0.064, mat_idx=0)
    _finalize_mesh(slab_ob, bm, to_parent, [mat_tile], uv_scale=0.60)
    created_names.append(slab_ob.name)

    # T-grid 3D segmented so cross-tees terminate cleanly between main-runners (0 '+' dots)
    grid_ob = _ensure_obj(f"{PREFIX}TechoMod_{tag}_TGrid", col, parent)
    bm = bmesh.new()
    tw = 0.024
    half = tw * 0.5
    th = 0.008
    # Main runners along Y (continuous)
    xs = [x0]
    cx = x0 + pitch
    while cx < x1 - 0.12:
        xs.append(cx)
        cx += pitch
    xs.append(x1)
    ys = [y0]
    cy = y0 + pitch
    while cy < y1 - 0.12:
        ys.append(cy)
        cy += pitch
    ys.append(y1)

    for ix, vx in enumerate(xs):
        bx0 = vx if ix == 0 else vx - half
        bx1 = vx if ix == len(xs) - 1 else vx + half
        if bx1 - bx0 < tw * 0.9:
            bx0 = max(x0, vx - tw) if ix == len(xs) - 1 else vx
            bx1 = min(x1, vx + tw) if ix == 0 else vx
        _add_box(bm, bx0, bx1, y0, y1, z_bot - 0.001, z_bot + th, mat_idx=0)

    # Cross tees along X, strictly segmented between main-runner faces (0.5mm Z offset too)
    for iy, vy in enumerate(ys):
        by0 = vy if iy == 0 else vy - half
        by1 = vy if iy == len(ys) - 1 else vy + half
        if by1 - by0 < tw * 0.9:
            by0 = max(y0, vy - tw) if iy == len(ys) - 1 else vy
            by1 = min(y1, vy + tw) if iy == 0 else vy
        for ix in range(len(xs) - 1):
            sx0 = xs[ix] + (tw if ix == 0 else half) + 0.0005
            sx1 = xs[ix + 1] - (tw if ix == len(xs) - 2 else half) - 0.0005
            if sx1 - sx0 > 0.02:
                _add_box(bm, sx0, sx1, by0, by1, z_bot - 0.0005, z_bot + th - 0.0005, mat_idx=0)

    _finalize_mesh(grid_ob, bm, to_parent, [mat_grid], uv_scale=0.60)
    created_names.append(grid_ob.name)

    # Square HVAC ceiling diffusers (0.34 x 0.34 m with concentric louvers)
    if diffusers:
        dif_ob = _ensure_obj(f"{PREFIX}TechoMod_{tag}_Difusores", col, parent)
        bm = bmesh.new()
        z_d = z_bot - 0.003
        for dx, dy in diffusers:
            # Outer aluminum frame
            outer = 0.170
            rim = 0.028
            _add_box(bm, dx - outer, dx + outer, dy - outer, dy - outer + rim, z_d - 0.009, z_d + 0.010, mat_idx=0)
            _add_box(bm, dx - outer, dx + outer, dy + outer - rim, dy + outer, z_d - 0.009, z_d + 0.010, mat_idx=0)
            _add_box(bm, dx - outer, dx - outer + rim, dy - outer + rim, dy + outer - rim, z_d - 0.009, z_d + 0.010, mat_idx=0)
            _add_box(bm, dx + outer - rim, dx + outer, dy - outer + rim, dy + outer - rim, z_d - 0.009, z_d + 0.010, mat_idx=0)
            # Dark recessed backing cavity
            _add_box(bm, dx - outer + rim, dx + outer - rim, dy - outer + rim, dy + outer - rim, z_d + 0.001, z_d + 0.009, mat_idx=1)
            # Concentric louver rings
            for r_out, r_in, z_off in ((0.118, 0.098, -0.006), (0.074, 0.056, -0.004), (0.032, 0.0, -0.002)):
                if r_in <= 0.001:
                    _add_box(bm, dx - r_out, dx + r_out, dy - r_out, dy + r_out, z_d + z_off, z_d + z_off + 0.008, mat_idx=0)
                else:
                    _add_box(bm, dx - r_out, dx + r_out, dy - r_out, dy - r_in, z_d + z_off, z_d + z_off + 0.008, mat_idx=0)
                    _add_box(bm, dx - r_out, dx + r_out, dy + r_in, dy + r_out, z_d + z_off, z_d + z_off + 0.008, mat_idx=0)
                    _add_box(bm, dx - r_out, dx - r_in, dy - r_in, dy + r_in, z_d + z_off, z_d + z_off + 0.008, mat_idx=0)
                    _add_box(bm, dx + r_in, dx + r_out, dy - r_in, dy + r_in, z_d + z_off, z_d + z_off + 0.008, mat_idx=0)
        _finalize_mesh(dif_ob, bm, to_parent, [mat_alu, mat_dark], uv_scale=0.35)
        created_names.append(dif_ob.name)

    # Round recessed LED downlights (Ø 0.18 m, white bezel + emissive diffuser disc)
    if downlights:
        dl_ob = _ensure_obj(f"{PREFIX}TechoMod_{tag}_Downlights", col, parent)
        bm = bmesh.new()
        segs = 24
        r_out = 0.095
        r_in = 0.074
        z_f = z_bot - 0.003
        for lx, ly in downlights:
            # Bezel ring
            b_bot_o, b_bot_i, b_top_o, b_top_i = [], [], [], []
            d_bot, d_top = [], []
            for k in range(segs):
                ang = 2.0 * math.pi * k / segs
                ca, sa = math.cos(ang), math.sin(ang)
                b_bot_o.append(bm.verts.new((lx + r_out * ca, ly + r_out * sa, z_f - 0.005)))
                b_bot_i.append(bm.verts.new((lx + r_in * ca, ly + r_in * sa, z_f - 0.005)))
                b_top_o.append(bm.verts.new((lx + r_out * ca, ly + r_out * sa, z_f + 0.008)))
                b_top_i.append(bm.verts.new((lx + r_in * ca, ly + r_in * sa, z_f + 0.008)))
                d_bot.append(bm.verts.new((lx + (r_in - 0.001) * ca, ly + (r_in - 0.001) * sa, z_f - 0.002)))
                d_top.append(bm.verts.new((lx + (r_in - 0.001) * ca, ly + (r_in - 0.001) * sa, z_f + 0.006)))
            for k in range(segs):
                kn = (k + 1) % segs
                for verts in (
                    (b_bot_o[k], b_bot_i[k], b_bot_i[kn], b_bot_o[kn]),
                    (b_bot_o[k], b_bot_o[kn], b_top_o[kn], b_top_o[k]),
                    (b_bot_i[kn], b_bot_i[k], b_top_i[k], b_top_i[kn]),
                ):
                    f = bm.faces.new(verts)
                    f.material_index = 0
            f_disc = bm.faces.new(list(reversed(d_bot)))
            f_disc.material_index = 1
            f_disc_t = bm.faces.new(d_top)
            f_disc_t.material_index = 1
        _finalize_mesh(dl_ob, bm, to_parent, [mat_grid, mat_led], uv_scale=0.20, smooth_angle_deg=45.0)
        created_names.append(dl_ob.name)

    return created_names


# ---------------------------------------------------------------------------
# 1E: Aula Avión 3D Fuselage Wall (zero booleans, pure quad rings & smooth crown)
# ---------------------------------------------------------------------------
def _fuselage_y_outer(z: float) -> float:
    if z <= 0.280:
        t = max(0.0, min(1.0, (z - 0.240) / 0.040))
        y_top = 6.785 - 0.018 * ((0.280 - 1.45) / 1.17) ** 2
        return 6.765 + (y_top - 6.765) * t
    if z <= FUS_CROWN_Z0:
        return 6.785 - 0.018 * ((z - 1.45) / 1.17) ** 2
    # Elliptical shoulder curving cleanly back into the double-height wall AY=6.575
    u = max(0.0, min(1.0, (z - FUS_CROWN_Z0) / (FUS_Z1 - FUS_CROWN_Z0)))
    y_start = 6.785 - 0.018 * ((FUS_CROWN_Z0 - 1.45) / 1.17) ** 2
    return FUS_Y_WALL + (y_start - FUS_Y_WALL) * math.sqrt(max(0.0, 1.0 - u * u))


# Exact livery band table: (z0, z1, mat_idx) -> 0=white, 1=navy, 2=bronze
LIVERY_BANDS = [
    (0.240, 0.280, 0),
    (0.280, 0.880, 1),  # Deep navy blue belly (60 cm)
    (0.880, 0.980, 0),  # White gap (10 cm)
    (0.980, 1.070, 2),  # Bronze thick stripe (9 cm)
    (1.070, 1.160, 0),  # White gap (9 cm)
    (1.160, 1.220, 2),  # Bronze medium stripe (6 cm)
    (1.220, 1.310, 0),  # White gap (9 cm)
    (1.310, 1.350, 2),  # Bronze thin pinstripe (4 cm)
    (1.350, 1.440, 0),  # White lower window sill zone
]


def _add_extruded_strip(
    bm: bmesh.types.BMesh,
    x0: float,
    x1: float,
    z_stops: list[float],
    mat_outer: int,
    mat_inner: int = 0,
    cap_west: bool = False,
    cap_east: bool = False,
    cap_bot: bool = False,
    cap_top: bool = False,
    smooth_outer: bool = False,
) -> None:
    """Extrudes a vertical Z-profile strip from y_back=FUS_Y_BACK to y_outer(z)."""
    y_back = FUS_Y_BACK
    fo_w, fo_e, fi_w, fi_e = [], [], [], []
    for z in z_stops:
        yo = _fuselage_y_outer(z)
        fo_w.append(bm.verts.new((x0, yo, z)))
        fo_e.append(bm.verts.new((x1, yo, z)))
        fi_w.append(bm.verts.new((x0, y_back, z)))
        fi_e.append(bm.verts.new((x1, y_back, z)))
    for i in range(len(z_stops) - 1):
        # Outer (+Y)
        f_out = bm.faces.new((fo_w[i], fo_w[i + 1], fo_e[i + 1], fo_e[i]))
        f_out.material_index = mat_outer
        f_out.smooth = smooth_outer
        # Inner (-Y)
        f_in = bm.faces.new((fi_w[i], fi_e[i], fi_e[i + 1], fi_w[i + 1]))
        f_in.material_index = mat_inner
        if cap_west:
            fw = bm.faces.new((fi_w[i], fi_w[i + 1], fo_w[i + 1], fo_w[i]))
            fw.material_index = mat_outer
        if cap_east:
            fe = bm.faces.new((fo_e[i], fo_e[i + 1], fi_e[i + 1], fi_e[i]))
            fe.material_index = mat_outer
    if cap_bot:
        fb = bm.faces.new((fi_w[0], fo_w[0], fo_e[0], fi_e[0]))
        fb.material_index = mat_outer
    if cap_top:
        ft = bm.faces.new((fi_w[-1], fi_e[-1], fo_e[-1], fo_w[-1]))
        ft.material_index = mat_outer


def _rounded_rect_loop(cx: float, cz: float, w: float, h: float, r: float, segs_corner: int = 6) -> list[tuple[float, float]]:
    """Returns CCW (in X,Z looking from +Y? Order: bottom-left -> top-left -> top-right -> bottom-right -> CCW in (X,Z) math)."""
    hx, hz = w * 0.5, h * 0.5
    corners = [
        (cx + hx - r, cz - hz + r, -math.pi * 0.5, 0.0),          # BR
        (cx + hx - r, cz + hz - r, 0.0, math.pi * 0.5),           # TR
        (cx - hx + r, cz + hz - r, math.pi * 0.5, math.pi),       # TL
        (cx - hx + r, cz - hz + r, math.pi, 1.5 * math.pi),       # BL
    ]
    pts = []
    for ccx, ccz, a0, a1 in corners:
        for s in range(segs_corner + 1):
            a = a0 + (a1 - a0) * (s / segs_corner)
            pts.append((ccx + r * math.cos(a), ccz + r * math.sin(a)))
    return pts


def _project_to_rect_border(x: float, z: float, cx: float, cz: float, bx0: float, bx1: float, bz0: float, bz1: float) -> tuple[float, float]:
    """Ray-projects a point from (cx, cz) onto the bounding rectangle [bx0,bx1]x[bz0,bz1]."""
    dx = x - cx
    dz = z - cz
    tx = float("inf")
    tz = float("inf")
    if dx > 1e-9:
        tx = (bx1 - cx) / dx
    elif dx < -1e-9:
        tx = (bx0 - cx) / dx
    if dz > 1e-9:
        tz = (bz1 - cz) / dz
    elif dz < -1e-9:
        tz = (bz0 - cz) / dz
    t = min(tx, tz)
    return (cx + dx * t, cz + dz * t)


def _add_window_panel_bay(
    bm: bmesh.types.BMesh,
    bx0: float,
    bx1: float,
    bz0: float,
    bz1: float,
    hole_pts: list[tuple[float, float]],
    cx: float,
    cz: float,
    mat_white: int = 0,
    mat_glass: int = 3,
    mat_gasket: int = 4,
    bevel: float = 0.015,
    add_gasket: bool = True,
    outer_pts_override: list[tuple[float, float]] | None = None,
) -> None:
    """
    Pure-quad bay panel [bx0,bx1] x [bz0,bz1] with arbitrary convex CCW hole_pts
    projected radially onto the outer rectangle (or explicit outer_pts_override
    when corner vertices must be pinned exactly). Deep tunnel with front+back chamfers
    and recessed tinted glass pane.
    """
    n = len(hole_pts)
    if outer_pts_override is not None:
        assert len(outer_pts_override) == n, "outer_pts_override length must match hole_pts"
        outer_pts = outer_pts_override
    else:
        outer_pts = [_project_to_rect_border(px, pz, cx, cz, bx0, bx1, bz0, bz1) for px, pz in hole_pts]

    # Slightly expanded chamfer ring around hole on outer/inner face
    cham_pts = []
    for px, pz in hole_pts:
        dx, dz = px - cx, pz - cz
        ln = math.hypot(dx, dz) or 1.0
        cham_pts.append((px + bevel * dx / ln, pz + bevel * dz / ln))

    v_out_rect = [bm.verts.new((ox, _fuselage_y_outer(oz), oz)) for ox, oz in outer_pts]
    v_out_cham = [bm.verts.new((px, _fuselage_y_outer(pz), pz)) for px, pz in cham_pts]
    v_out_hole = [bm.verts.new((px, _fuselage_y_outer(pz) - bevel, pz)) for px, pz in hole_pts]

    v_in_rect = [bm.verts.new((ox, FUS_Y_BACK, oz)) for ox, oz in outer_pts]
    v_in_cham = [bm.verts.new((px, FUS_Y_BACK, pz)) for px, pz in cham_pts]
    v_in_hole = [bm.verts.new((px, FUS_Y_BACK + bevel, pz)) for px, pz in hole_pts]

    # Glass pane positioned mid-depth inside tunnel (slight thickness 10 mm)
    y_glass = 6.565

    for i in range(n):
        j = (i + 1) % n
        # Outer flat face (+Y normal): (out_rect[i], out_cham[i], out_cham[j], out_rect[j])
        f = bm.faces.new((v_out_rect[i], v_out_cham[i], v_out_cham[j], v_out_rect[j]))
        f.material_index = mat_white
        # Outer chamfer bevel
        fc_o = bm.faces.new((v_out_cham[i], v_out_hole[i], v_out_hole[j], v_out_cham[j]))
        fc_o.material_index = mat_white
        fc_o.smooth = True
        # Inner flat face (-Y normal)
        fi = bm.faces.new((v_in_rect[i], v_in_rect[j], v_in_cham[j], v_in_cham[i]))
        fi.material_index = mat_white
        # Inner chamfer bevel
        fc_i = bm.faces.new((v_in_cham[i], v_in_cham[j], v_in_hole[j], v_in_hole[i]))
        fc_i.material_index = mat_white
        fc_i.smooth = True
        # Deep tunnel reveal
        ft = bm.faces.new((v_out_hole[i], v_in_hole[i], v_in_hole[j], v_out_hole[j]))
        ft.material_index = mat_white
        ft.smooth = True

    # Glass pane (thin solid double-sided quad? Use n-gon face — clean flat glass at constant Y!)
    # Better: slight thickness 10 mm so both sides refract/reflect consistently
    v_gf = [bm.verts.new((px, y_glass + 0.005, pz)) for px, pz in hole_pts]
    v_gb = [bm.verts.new((px, y_glass - 0.005, pz)) for px, pz in hole_pts]
    fgf = bm.faces.new(v_gf)
    fgf.material_index = mat_glass
    fgb = bm.faces.new(list(reversed(v_gb)))
    fgb.material_index = mat_glass

    # Thin black rubber gasket ring recessed right around glass inside tunnel
    if add_gasket:
        yg0, yg1 = y_glass - 0.012, y_glass + 0.012
        vg_out_a, vg_in_a, vg_out_b, vg_in_b = [], [], [], []
        for px, pz in hole_pts:
            dx, dz = px - cx, pz - cz
            ln = math.hypot(dx, dz) or 1.0
            ix, iz = px - 0.009 * dx / ln, pz - 0.009 * dz / ln
            vg_out_a.append(bm.verts.new((px - 0.0008 * dx / ln, yg0, pz - 0.0008 * dz / ln)))
            vg_in_a.append(bm.verts.new((ix, yg0, iz)))
            vg_out_b.append(bm.verts.new((px - 0.0008 * dx / ln, yg1, pz - 0.0008 * dz / ln)))
            vg_in_b.append(bm.verts.new((ix, yg1, iz)))
        for i in range(n):
            j = (i + 1) % n
            for verts in (
                (vg_out_b[i], vg_in_b[i], vg_in_b[j], vg_out_b[j]),
                (vg_out_a[j], vg_in_a[j], vg_in_a[i], vg_out_a[i]),
                (vg_in_b[i], vg_in_a[i], vg_in_a[j], vg_in_b[j]),
            ):
                fg = bm.faces.new(verts)
                fg.material_index = mat_gasket


def _chamfer_polygon_2d(pts: list[tuple[float, float]], radius: float = 0.015, with_mid: bool = False) -> list[tuple[float, float]]:
    out = []
    n = len(pts)
    for i in range(n):
        p_prev = pts[(i - 1) % n]
        p_curr = pts[i]
        p_next = pts[(i + 1) % n]
        v1 = (p_prev[0] - p_curr[0], p_prev[1] - p_curr[1])
        v2 = (p_next[0] - p_curr[0], p_next[1] - p_curr[1])
        l1 = math.hypot(*v1) or 1.0
        l2 = math.hypot(*v2) or 1.0
        d = min(radius, l1 * 0.25, l2 * 0.25)
        pre = (p_curr[0] + v1[0] * d / l1, p_curr[1] + v1[1] * d / l1)
        post = (p_curr[0] + v2[0] * d / l2, p_curr[1] + v2[1] * d / l2)
        out.append(pre)
        if with_mid:
            # Smooth corner midpoint blended 50% from chord midpoint toward sharp corner
            mx = 0.5 * (0.5 * (pre[0] + post[0]) + p_curr[0])
            mz = 0.5 * (0.5 * (pre[1] + post[1]) + p_curr[1])
            out.append((mx, mz))
        out.append(post)
    return out


def _build_fuselage(
    col: bpy.types.Collection,
    parent: bpy.types.Object,
    to_parent: Matrix,
    mats_fus: list[bpy.types.Material],
    mat_door_white: bpy.types.Material,
    mat_wall_white: bpy.types.Material,
) -> list[str]:
    created = []
    fus_ob = _ensure_obj(f"{PREFIX}Fuselaje_3D", col, parent)
    bm = bmesh.new()

    # Solid lower livery piers (flush with Mesh_413 at AX=12.075; interrupt at India and Hotel doors)
    piers_lower = [
        (12.075, 12.080, True, True),
        (12.960, 14.080, True, True),
        (15.020, 20.000, True, True),
    ]
    for px0, px1, cw, ce in piers_lower:
        for bz0, bz1, mi in LIVERY_BANDS:
            z_sub = [bz0, 0.5 * (bz0 + bz1), bz1] if (bz1 - bz0) > 0.20 else [bz0, bz1]
            _add_extruded_strip(bm, px0, px1, z_sub, mat_outer=mi, mat_inner=0, cap_west=cw, cap_east=ce, cap_bot=(bz0 == 0.240))

    # Window band Z[1.440, 1.920]
    # 1) Pier 0 narrow strip
    _add_extruded_strip(bm, 12.075, 12.080, [1.440, 1.680, 1.920], mat_outer=0, mat_inner=0, cap_west=True, cap_east=True)

    # 2) Cockpit trapezoid bay AX[12.960, 14.080], AZ[1.440, 1.920]
    #    12-point beveled trapezoid paired with explicit 12-point outer rectangle including all 4 exact corners
    #    -> 100% solid flanks (0 vertical slits!).
    cockpit_raw = [
        (13.120, 1.455),
        (13.940, 1.455),
        (13.940, 1.905),
        (13.380, 1.905),
    ]
    cockpit_pts = _chamfer_polygon_2d(cockpit_raw, radius=0.018, with_mid=True)
    cockpit_outer_pts = [
        (12.960, 1.471), (12.960, 1.440), (13.138, 1.440),  # BL corner pinned
        (13.922, 1.440), (14.080, 1.440), (14.080, 1.473),  # BR corner pinned
        (14.080, 1.887), (14.080, 1.920), (13.922, 1.920),  # TR corner pinned
        (13.398, 1.920), (12.960, 1.920), (12.960, 1.889),  # TL corner pinned
    ]
    _add_window_panel_bay(
        bm,
        12.960,
        14.080,
        1.440,
        1.920,
        cockpit_pts,
        cx=13.590,
        cz=1.675,
        mat_white=0,
        mat_glass=3,
        mat_gasket=4,
        bevel=0.016,
        add_gasket=False,  # Real cockpit opening has pure white beveled reveal, no black office frame
        outer_pts_override=cockpit_outer_pts,
    )
    # Close doorway-facing vertical jamb edges of cockpit bay
    for z_j0, z_j1 in ((1.440, 1.920),):
        _add_extruded_strip(bm, 12.960, 12.9601, [z_j0, z_j1], mat_outer=0, mat_inner=0, cap_west=True)
        _add_extruded_strip(bm, 14.0799, 14.080, [z_j0, z_j1], mat_outer=0, mat_inner=0, cap_east=True)

    # 3) Passenger window end strips + 10 rounded-rectangle window bays
    _add_extruded_strip(bm, 15.020, 15.210, [1.440, 1.680, 1.920], mat_outer=0, mat_inner=0, cap_west=True)
    for i in range(10):
        cx = 15.440 + i * 0.460
        bx0 = cx - 0.230
        bx1 = cx + 0.230
        wpts = _rounded_rect_loop(cx, 1.665, w=0.310, h=0.410, r=0.075, segs_corner=6)
        _add_window_panel_bay(
            bm,
            bx0,
            bx1,
            1.440,
            1.920,
            wpts,
            cx=cx,
            cz=1.665,
            mat_white=0,
            mat_glass=3,
            mat_gasket=4,
            bevel=0.015,
            add_gasket=True,
        )
    # Last end strip to AX=20.000
    _add_extruded_strip(bm, 19.810, 20.000, [1.440, 1.680, 1.920], mat_outer=0, mat_inner=0, cap_east=True)

    # Upper vertical white zone Z[1.920, 2.280] (above windows, interrupted by doors up to 2.345)
    for px0, px1, cw, ce in piers_lower:
        _add_extruded_strip(bm, px0, px1, [1.920, 2.100, FUS_CROWN_Z0], mat_outer=0, mat_inner=0, cap_west=cw, cap_east=ce)
        # Jamb continuation between 2.280 and 2.345
        crown_mid = [FUS_CROWN_Z0, 2.312, 2.345]
        _add_extruded_strip(bm, px0, px1, crown_mid, mat_outer=0, mat_inner=0, cap_west=cw, cap_east=ce, smooth_outer=True)

    # Continuous curved upper crown/shoulder Z[2.345, 2.680] across FULL span AX[12.075, 20.000]
    # cap_bot=False avoids coplanar black Z-fighting with the white door frame header at Z=2.345
    crown_z = [2.345 + (FUS_Z1 - 2.345) * (k / 8.0) for k in range(9)]
    _add_extruded_strip(bm, FUS_X0, FUS_X1, crown_z, mat_outer=0, mat_inner=0, cap_west=True, cap_east=True, cap_bot=False, cap_top=True, smooth_outer=True)

    # Door header soffits are provided cleanly by PB_HallAvion_Marco_Puerta_India/Hotel
    _finalize_mesh(fus_ob, bm, to_parent, mats_fus, uv_scale=1.0, recalc_normals=False, smooth_angle_deg=38.0)
    # Ensure normals are strictly outward-consistent on every face via Blender's recalc on closed components
    bm_fix = bmesh.new()
    bm_fix.from_mesh(fus_ob.data)
    bmesh.ops.recalc_face_normals(bm_fix, faces=bm_fix.faces)
    bm_fix.to_mesh(fus_ob.data)
    bm_fix.free()
    fus_ob.data.update()
    created.append(fus_ob.name)

    # White flush door frames tucked cleanly inside curve AY[6.423, 6.765] (no coplanar Z=2.345 overlap)
    for label, dx0, dx1 in (("India", 12.080, 12.960), ("Hotel", 14.080, 15.020)):
        fr_ob = _ensure_obj(f"{PREFIX}Marco_Puerta_{label}", col, parent)
        bm = bmesh.new()
        jw = 0.045
        y_b = FUS_Y_BACK - 0.002
        y_f = 6.765
        _add_box(bm, dx0, dx0 + jw, y_b, y_f, 0.240, 2.345, mat_idx=0)
        _add_box(bm, dx1 - jw, dx1, y_b, y_f, 0.240, 2.345, mat_idx=0)
        _add_box(bm, dx0, dx1, y_b, y_f, 2.342, 2.375, mat_idx=0)
        _finalize_mesh(fr_ob, bm, to_parent, [mat_door_white], uv_scale=0.50)
        created.append(fr_ob.name)

    # 3D painted white aircraft rivets (single lightweight mesh)
    riv_ob = _ensure_obj(f"{PREFIX}Remaches_3D", col, parent)
    bm = bmesh.new()
    r_riv = 0.0075
    d_riv = 0.0045
    rivet_positions: list[tuple[float, float]] = []

    def _in_door(x: float, z: float) -> bool:
        if z <= 2.355 and (12.060 <= x <= 12.980 or 14.060 <= x <= 15.040):
            return True
        return False

    def _in_window(x: float, z: float) -> bool:
        if 13.080 <= x <= 13.980 and 1.410 <= z <= 1.945:
            return True
        for i in range(10):
            cx = 15.440 + i * 0.460
            if (cx - 0.19) <= x <= (cx + 0.19) and 1.425 <= z <= 1.905:
                return True
        return False

    # 3 horizontal rows across fuselage (skip flush wall edge X < 12.10)
    for rz in (2.220, 1.390, 0.905):
        rx = 12.160
        while rx <= 19.960:
            if not _in_door(rx, rz) and not _in_window(rx, rz):
                rivet_positions.append((rx, rz))
            rx += 0.160

    # Vertical seam rivet columns
    for sx in (13.020, 14.020, 15.140, 16.130, 17.510, 18.890, 19.900):
        rz = 0.940
        while rz <= 2.240:
            if not _in_door(sx, rz) and not _in_window(sx, rz):
                rivet_positions.append((sx, rz))
            rz += 0.115

    # Build low-poly hemispherical domes (6 sides)
    segs = 6
    for rx, rz in rivet_positions:
        yb = _fuselage_y_outer(rz) - 0.0005
        v_apex = bm.verts.new((rx, yb + d_riv, rz))
        ring = []
        for s in range(segs):
            a = 2.0 * math.pi * s / segs
            ring.append(bm.verts.new((rx + r_riv * math.cos(a), yb, rz + r_riv * math.sin(a))))
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((ring[s], v_apex, ring[sn]))
            f.material_index = 0
            f.smooth = True

    _finalize_mesh(riv_ob, bm, to_parent, [mats_fus[0]], uv_scale=0.50, recalc_normals=False, smooth_angle_deg=70.0)
    created.append(riv_ob.name)

    # Interior curved fuselage cove inside Aula Avión (matching IMG_5750 / IMG_5751)
    cove_ob = _ensure_obj(f"{PREFIX}Cove_Interior", col, parent)
    bm = bmesh.new()
    cx0, cx1 = 14.075, 19.925
    y_wall = FUS_Y_BACK
    y_ceil = 5.950
    z_bot = 2.320
    z_top = 3.300
    n_seg = 8
    pts_w, pts_e, bk_w, bk_e = [], [], [], []
    for k in range(n_seg + 1):
        th = (math.pi * 0.5) * (k / n_seg)
        # Concave quarter-ellipse sweeping smoothly from wall (6.425, 2.320) to ceiling (5.950, 3.300)
        py = y_wall - (y_wall - y_ceil) * (1.0 - math.cos(th))
        pz = z_bot + (z_top - z_bot) * math.sin(th)
        pts_w.append(bm.verts.new((cx0, py, pz)))
        pts_e.append(bm.verts.new((cx1, py, pz)))
        bk_w.append(bm.verts.new((cx0, y_wall, z_top)))
        bk_e.append(bm.verts.new((cx1, y_wall, z_top)))
    for k in range(n_seg):
        f = bm.faces.new((pts_w[k], pts_e[k], pts_e[k + 1], pts_w[k + 1]))
        f.material_index = 0
        f.smooth = True
    # Top and back closures (single strip against ceiling/wall to prevent light leaks)
    f_w = bm.faces.new([pts_w[k] for k in range(n_seg + 1)] + [bk_w[0]])
    f_w.material_index = 0
    f_e = bm.faces.new([bk_e[0]] + list(reversed(pts_e)))
    f_e.material_index = 0
    _finalize_mesh(cove_ob, bm, to_parent, [mat_wall_white], uv_scale=1.20, smooth_angle_deg=50.0)
    created.append(cove_ob.name)

    return created


# ---------------------------------------------------------------------------
# 1D: Exterior roof slab hollow cut + skylight unit (11 sunlit slots)
# ---------------------------------------------------------------------------
def _rebuild_desnivel_frontal_with_opening(
    obj: bpy.types.Object,
    anchor_to_root: Matrix,
    root_to_obj: Matrix,
    mat_red: bpy.types.Material,
) -> None:
    """Rebuilds PB_Losa_Cubierta_Desnivel_Frontal as a clean watertight 4x4 grid hollow frame
    around the FULL atrium perimeter AX[12.000, 20.250], AY[6.500, 11.000] so zero terracotta
    slab hangs into the double-height atrium."""
    x_stops = [8.035, 12.000, 20.250, 20.955]
    y_stops = [-0.085, 6.500, 11.000, 11.055]
    z0, z1 = 3.750, 4.450

    bm = bmesh.new()
    v_bot = [[bm.verts.new((x, y, z0)) for y in y_stops] for x in x_stops]
    v_top = [[bm.verts.new((x, y, z1)) for y in y_stops] for x in x_stops]

    for i in range(3):
        for j in range(3):
            if i == 1 and j == 1:
                continue  # Skylight shaft opening!
            # Top (+Z)
            f_t = bm.faces.new((v_top[i][j], v_top[i + 1][j], v_top[i + 1][j + 1], v_top[i][j + 1]))
            f_t.material_index = 0
            # Bottom (-Z)
            f_b = bm.faces.new((v_bot[i][j], v_bot[i][j + 1], v_bot[i + 1][j + 1], v_bot[i + 1][j]))
            f_b.material_index = 0

    # Outer perimeter sides
    for i in range(3):
        bm.faces.new((v_bot[i][0], v_bot[i + 1][0], v_top[i + 1][0], v_top[i][0])).material_index = 0  # south
        bm.faces.new((v_bot[i + 1][3], v_bot[i][3], v_top[i][3], v_top[i + 1][3])).material_index = 0  # north
    for j in range(3):
        bm.faces.new((v_bot[0][j + 1], v_bot[0][j], v_top[0][j], v_top[0][j + 1])).material_index = 0  # west
        bm.faces.new((v_bot[3][j], v_bot[3][j + 1], v_top[3][j + 1], v_top[3][j])).material_index = 0  # east

    # Inner skylight shaft walls (facing INTO opening)
    bm.faces.new((v_bot[2][1], v_bot[1][1], v_top[1][1], v_top[2][1])).material_index = 0  # south wall of hole
    bm.faces.new((v_bot[1][2], v_bot[2][2], v_top[2][2], v_top[1][2])).material_index = 0  # north wall of hole
    bm.faces.new((v_bot[1][1], v_bot[1][2], v_top[1][2], v_top[1][1])).material_index = 0  # west wall of hole
    bm.faces.new((v_bot[2][2], v_bot[2][1], v_top[2][1], v_top[2][2])).material_index = 0  # east wall of hole

    to_obj = root_to_obj @ anchor_to_root
    _finalize_mesh(obj, bm, to_obj, [mat_red], uv_scale=4.0, uv_ox=0.0, uv_oy=0.0)


def _boolean_cut_roof_slab(
    obj: bpy.types.Object,
    anchor_world: Matrix,
    cut_x0: float,
    cut_x1: float,
    cut_y0: float,
    cut_y1: float,
    cut_z0: float,
    cut_z1: float,
) -> bool:
    """Applies an EXACT Boolean DIFFERENCE cutter hidden beneath PB_Losa_Cubierta_Desnivel_Frontal."""
    bm = bmesh.new()
    _add_box(bm, cut_x0, cut_x1, cut_y0, cut_y1, cut_z0, cut_z1, mat_idx=0)
    me_c = bpy.data.meshes.new("_tmp_skylight_cutter_me")
    bm.to_mesh(me_c)
    bm.free()
    cutter = bpy.data.objects.new("_tmp_skylight_cutter", me_c)
    bpy.context.scene.collection.objects.link(cutter)
    cutter.matrix_world = anchor_world.copy()
    bpy.context.view_layer.update()

    # Use depsgraph apply via object modifier
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    mod = obj.modifiers.new(name="Cut_Skylight_Atrio", type="BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter
    bpy.ops.object.modifier_apply(modifier=mod.name)

    bpy.data.objects.remove(cutter, do_unlink=True)
    bpy.data.meshes.remove(me_c)
    bpy.context.view_layer.update()
    return True


def _trim_conduit_object(obj: bpy.types.Object, inv_anchor: Matrix, max_x: float = 12.350) -> int:
    if obj is None or obj.type != "MESH":
        return 0
    mw = obj.matrix_world
    mw_inv = mw.inverted()
    anchor_mw = inv_anchor.inverted()
    moved = 0
    for v in obj.data.vertices:
        ap = inv_anchor @ (mw @ v.co)
        if ap.x > max_x and 7.0 <= ap.y <= 10.5 and ap.z >= 4.40:
            ap.x = max_x
            v.co = mw_inv @ (anchor_mw @ ap)
            moved += 1
    if moved:
        obj.data.update()
    return moved


def main() -> int:
    args = _parse_args()
    out_path = Path(args.output)
    report_path = Path(args.report_json)

    root = bpy.data.objects.get(ROOT_NAME)
    anchor = bpy.data.objects.get(ANCHOR_NAME)
    techos_parent = bpy.data.objects.get(TECHOS_PARENT_NAME)
    paredes_parent = bpy.data.objects.get(PAREDES_PARENT_NAME)
    pgr = bpy.data.objects.get(PGR_NAME)

    col_pb = bpy.data.collections.get(COL_PB_NAME)
    col_techos = bpy.data.collections.get(COL_TECHOS_NAME)
    col_ext = bpy.data.collections.get(COL_EXT_NAME)

    assert all(
        x is not None for x in (root, anchor, techos_parent, paredes_parent, pgr, col_pb, col_techos, col_ext)
    ), "Missing required scene anchors/collections"

    mat_wall_white = bpy.data.materials[MAT_WALL_WHITE]
    mat_grid_white = bpy.data.materials[MAT_GRID_WHITE]
    mat_led_emit = bpy.data.materials[MAT_LED_EMIT]
    mat_floor_granite = bpy.data.materials[MAT_FLOOR_GRANITE]
    mat_dark_trim = bpy.data.materials[MAT_DARK_TRIM]
    mat_glass_tint = bpy.data.materials[MAT_GLASS_TINT]
    mat_door_white = bpy.data.materials[MAT_DOOR_WHITE]
    mat_roof_red = bpy.data.materials[MAT_ROOF_RED]

    new_mats = _build_materials()
    mat_acoustic = new_mats[MAT_ACOUSTIC_TILE]
    mat_skylight_glass = new_mats[MAT_SKYLIGHT_GLASS]
    mat_fus_white = new_mats[MAT_FUSELAGE_WHITE]
    mat_fus_navy = new_mats[MAT_FUSELAGE_NAVY]
    mat_fus_bronze = new_mats[MAT_FUSELAGE_BRONZE]
    mat_avion_glass = new_mats[MAT_AVION_GLASS]
    mat_hvac_alu = new_mats[MAT_HVAC_ALU]

    bpy.context.view_layer.update()
    anchor_world = anchor.matrix_world.copy()
    inv_anchor = anchor_world.inverted()
    root_world = root.matrix_world.copy()
    inv_root = root_world.inverted()
    anchor_to_root = inv_root @ anchor_world
    anchor_to_techos = techos_parent.matrix_world.inverted() @ anchor_world
    anchor_to_paredes = paredes_parent.matrix_world.inverted() @ anchor_world
    anchor_to_pgr = pgr.matrix_world.inverted() @ anchor_world

    # 0. Idempotency: remove all previous PB_HallAvion_* objects
    removed_prev = []
    for ob in list(bpy.data.objects):
        if ob.name.startswith(PREFIX):
            nm = ob.name
            if _remove_obj(ob):
                removed_prev.append(nm)

    # 1A. Surgical cleanup of wrong legacy ceiling/ribs and flat fuselage wall
    legacy_ceiling = [
        "Mesh_1089",
        "Mesh_1090", "Mesh_1091", "Mesh_1092", "Mesh_1093",
        "Mesh_1094", "Mesh_1095", "Mesh_1096", "Mesh_1097",
        "Mesh_1098", "Mesh_1099", "Mesh_1100", "Mesh_1101",
        "Mesh_1104",
    ]
    removed_legacy_ceil = []
    for nm in legacy_ceiling:
        ob = bpy.data.objects.get(nm)
        if ob is not None and _remove_obj(ob):
            removed_legacy_ceil.append(nm)

    fus_candidate_names = (
        [f"Mesh_{i}" for i in range(468, 520)]
        + [f"Mesh_{i}" for i in range(525, 589)]
        + [f"Mesh_{i}" for i in range(589, 592)]
        + [f"Mesh_{i}" for i in range(597, 637)]
    )
    removed_legacy_fus = []
    for nm in fus_candidate_names:
        ob = bpy.data.objects.get(nm)
        if ob is None or ob.type != "MESH":
            continue
        bb = _bbox_in_space(ob, inv_anchor)
        # Strict bbox guard inside flat old fuselage wall AX[11.98, 20.02], AY[6.39, 6.62]
        if bb[0] >= 11.98 and bb[1] <= 20.02 and bb[2] >= 6.39 and bb[3] <= 6.62:
            if _remove_obj(ob):
                removed_legacy_fus.append(nm)

    created_objs = []

    # 1B. North Hall modular drop ceiling over ramp & long steps (Z = 3.060 m)
    created_objs += _build_modular_ceiling(
        tag="Norte",
        x0=15.500, x1=20.250,
        y0=11.000, y1=14.500,
        z_bot=HALL_MOD_Z,
        pitch=0.60,
        diffusers=[(17.00, 11.90), (18.80, 11.90)],
        downlights=[(16.80, 11.45), (19.00, 11.45), (16.80, 13.25), (19.00, 13.25)],
        col=col_techos,
        parent=techos_parent,
        to_parent=anchor_to_techos,
        mat_tile=mat_acoustic,
        mat_grid=mat_grid_white,
        mat_led=mat_led_emit,
        mat_alu=mat_hvac_alu,
        mat_dark=mat_dark_trim,
    )

    # 1C. East Alcove modular drop ceiling (Z = 2.780 m, matching IMG_5758.HEIC)
    created_objs += _build_modular_ceiling(
        tag="Alcoba",
        x0=20.250, x1=22.500,
        y0=6.500, y1=10.000,
        z_bot=ALCOBA_MOD_Z,
        pitch=0.60,
        diffusers=[],
        downlights=[(21.375, 8.250)],
        col=col_techos,
        parent=techos_parent,
        to_parent=anchor_to_techos,
        mat_tile=mat_acoustic,
        mat_grid=mat_grid_white,
        mat_led=mat_led_emit,
        mat_alu=mat_hvac_alu,
        mat_dark=mat_dark_trim,
    )

    # 1D-1. Double-height atrium upper shaft walls up to AZ = 4.350 m
    atrium_walls = _ensure_obj(f"{PREFIX}Atrio_Muros_Sup", col_pb, paredes_parent)
    bm = bmesh.new()
    # North fascia over Aula Golf South wall (AX[12.000, 15.575]) tucked 1 cm behind roof north edge (11.055)
    _add_box(bm, 12.000, 15.575, 10.925, 11.045, 3.440, ATRIUM_Z_TOP, mat_idx=0)
    # North fascia drop down to North modular ceiling (AX[15.425, 20.250], AZ[3.060, 4.350])
    _add_box(bm, 15.425, 20.250, 10.925, 11.045, HALL_MOD_Z, ATRIUM_Z_TOP, mat_idx=0)
    # West wall extension (AX[11.925, 12.075])
    _add_box(bm, 11.925, 12.075, 6.425, 11.075, 3.440, ATRIUM_Z_TOP, mat_idx=0)
    # East wall above Baños West wall (AY[9.925, 11.075])
    _add_box(bm, 20.159, 20.325, 9.925, 11.075, 3.440, ATRIUM_Z_TOP, mat_idx=0)
    # East bulkhead/faldón over East Alcove (AY[6.425, 10.000], AZ[2.780, 4.350])
    _add_box(bm, 20.159, 20.325, 6.425, 10.000, ALCOBA_MOD_Z, ATRIUM_Z_TOP, mat_idx=0)
    # South double-height smooth wall above aircraft fuselage (AZ[2.680, 4.350])
    _add_box(bm, 12.000, 20.250, 6.425, 6.575, FUS_Z1, ATRIUM_Z_TOP, mat_idx=0)
    # Small seal piece over Alcoba/East corner fuselage cap (AX[20.000, 20.250], AZ[0.240, 2.680])
    _add_box(bm, 20.000, 20.250, 6.425, 6.575, 0.240, FUS_Z1, mat_idx=0)
    _finalize_mesh(atrium_walls, bm, anchor_to_paredes, [mat_wall_white], uv_scale=2.0)
    created_objs.append(atrium_walls.name)

    # 1D-2. Skylight perimeter soffit at AZ[4.350, 4.450] framing opening AX[12.45,19.75] AY[7.20,10.30]
    #       Placed in 05_Ext_Fachada_Airside so it seals the exterior roof in ALL ViewLayers (including aerials!)
    #       Underside/sides = white plaster (mat_idx=0), exterior TOP (+Z) = terracotta roof membrane (mat_idx=1)
    sof_ob = _ensure_obj(f"{PREFIX}Claraboya_Sofito", col_ext, root)
    bm = bmesh.new()
    _add_box(bm, 12.000, 20.250, 6.500, SKYLIGHT_Y0, ATRIUM_Z_TOP, 4.450, mat_idx=0)   # south
    _add_box(bm, 12.000, 20.250, SKYLIGHT_Y1, 11.000, ATRIUM_Z_TOP, 4.450, mat_idx=0)  # north
    _add_box(bm, 12.000, SKYLIGHT_X0, SKYLIGHT_Y0, SKYLIGHT_Y1, ATRIUM_Z_TOP, 4.450, mat_idx=0)  # west
    _add_box(bm, SKYLIGHT_X1, 20.250, SKYLIGHT_Y0, SKYLIGHT_Y1, ATRIUM_Z_TOP, 4.450, mat_idx=0)  # east
    bm.normal_update()
    for f in bm.faces:
        if f.normal.z > 0.5:
            f.material_index = 1
    _finalize_mesh(sof_ob, bm, anchor_to_root, [mat_wall_white, mat_roof_red], uv_scale=2.0)
    created_objs.append(sof_ob.name)

    # 1D-3. Cut exterior roof slabs cleanly for atrium & skylight shaft
    losa_frontal = bpy.data.objects.get("PB_Losa_Cubierta_Desnivel_Frontal")
    assert losa_frontal is not None, "Missing PB_Losa_Cubierta_Desnivel_Frontal"
    root_to_lf = losa_frontal.matrix_world.inverted() @ root_world
    _rebuild_desnivel_frontal_with_opening(losa_frontal, anchor_to_root, root_to_lf, mat_roof_red)

    cut_lower_slabs = []
    for slab_name in ("PB_Losa_Cubierta_Principal", "PB_Azotea_Este_Modificada_34v"):
        sl = bpy.data.objects.get(slab_name)
        if sl is not None:
            # Expanded cutter hides lower slab edges completely behind the atrium white walls (still under desnivel slab)
            _boolean_cut_roof_slab(sl, anchor_world, 12.020, 20.230, 6.440, 10.980, 3.200, 4.100)
            cut_lower_slabs.append(slab_name)

    conduit_moved = {}
    for cname in ("Azotea_Frontal_Conduit_EMT", "Azotea_Frontal_Conduit_Tacos"):
        co = bpy.data.objects.get(cname)
        if co is not None:
            conduit_moved[cname] = _trim_conduit_object(co, inv_anchor, max_x=12.350)

    # 1D-4. Exterior + Interior 3D Skylight Unit in 05_Ext_Fachada_Airside
    #       (visible in both VL_Interior_PB_Ala_Este and exterior aerial ViewLayers!)
    lamas_ob = _ensure_obj(f"{PREFIX}Claraboya_Ext_Lamas", col_ext, root)
    bm = bmesh.new()
    # Wide structural beam above partition AX=14.00: AX[13.68, 14.14]
    _add_box(bm, 13.680, 14.140, SKYLIGHT_Y0, SKYLIGHT_Y1, ATRIUM_Z_TOP, 4.720, mat_idx=0)
    # East/Center group AX[14.14, 19.75]: 8 louvers -> 9 sky slots (pitch ≈ 0.623 m, louver 0.15 m)
    span_e = SKYLIGHT_X1 - 14.140
    n_slots_e = 9
    slot_w_e = (span_e - 8 * 0.150) / n_slots_e
    louver_xs = []
    for k in range(8):
        lx0 = 14.140 + (k + 1) * slot_w_e + k * 0.150
        lx1 = lx0 + 0.150
        _add_box(bm, lx0, lx1, SKYLIGHT_Y0, SKYLIGHT_Y1, ATRIUM_Z_TOP, 4.720, mat_idx=0)
        louver_xs.append((round(lx0, 3), round(lx1, 3)))
    # West group over Aula India AX[12.45, 13.68]: 1 central louver -> 2 sky slots (total = 11 sky slots!)
    _add_box(bm, 12.990, 13.140, SKYLIGHT_Y0, SKYLIGHT_Y1, ATRIUM_Z_TOP, 4.720, mat_idx=0)
    _finalize_mesh(lamas_ob, bm, anchor_to_root, [mat_wall_white], uv_scale=2.0)
    created_objs.append(lamas_ob.name)

    # Skylight exterior red curb (white inner shaft faces!) + white glazing mullions
    marco_ob = _ensure_obj(f"{PREFIX}Claraboya_Ext_Marco", col_ext, root)
    bm = bmesh.new()
    cw = 0.180
    # Red membrane curb AZ[4.450, 4.660] wrapping skylight perimeter; inner faces facing shaft = mat_idx 2 (white!)
    fs_s = _add_box(bm, SKYLIGHT_X0 - cw, SKYLIGHT_X1 + cw, SKYLIGHT_Y0 - cw, SKYLIGHT_Y0, 4.450, 4.660, mat_idx=0)
    fs_n = _add_box(bm, SKYLIGHT_X0 - cw, SKYLIGHT_X1 + cw, SKYLIGHT_Y1, SKYLIGHT_Y1 + cw, 4.450, 4.660, mat_idx=0)
    fs_w = _add_box(bm, SKYLIGHT_X0 - cw, SKYLIGHT_X0, SKYLIGHT_Y0, SKYLIGHT_Y1, 4.450, 4.660, mat_idx=0)
    fs_e = _add_box(bm, SKYLIGHT_X1, SKYLIGHT_X1 + cw, SKYLIGHT_Y0, SKYLIGHT_Y1, 4.450, 4.660, mat_idx=0)
    bm.normal_update()
    for f in fs_s:
        if f.normal.y > 0.5:
            f.material_index = 2
    for f in fs_n:
        if f.normal.y < -0.5:
            f.material_index = 2
    for f in fs_w:
        if f.normal.x > 0.5:
            f.material_index = 2
    for f in fs_e:
        if f.normal.x < -0.5:
            f.material_index = 2
    # White aluminum cap flashing + glazing grid AZ[4.660, 4.780]
    cap_w = 0.210
    _add_box(bm, SKYLIGHT_X0 - cap_w, SKYLIGHT_X1 + cap_w, SKYLIGHT_Y0 - cap_w, SKYLIGHT_Y0 + 0.03, 4.660, 4.780, mat_idx=1)
    _add_box(bm, SKYLIGHT_X0 - cap_w, SKYLIGHT_X1 + cap_w, SKYLIGHT_Y1 - 0.03, SKYLIGHT_Y1 + cap_w, 4.660, 4.780, mat_idx=1)
    _add_box(bm, SKYLIGHT_X0 - cap_w, SKYLIGHT_X0 + 0.03, SKYLIGHT_Y0 + 0.03, SKYLIGHT_Y1 - 0.03, 4.660, 4.780, mat_idx=1)
    _add_box(bm, SKYLIGHT_X1 - 0.03, SKYLIGHT_X1 + cap_w, SKYLIGHT_Y0 + 0.03, SKYLIGHT_Y1 - 0.03, 4.660, 4.780, mat_idx=1)
    # Central longitudinal purlin stepped 2mm lower/4mm below top to eliminate Z-fighting with cross mullions
    _add_box(bm, SKYLIGHT_X0, SKYLIGHT_X1, 8.715, 8.785, 4.718, 4.776, mat_idx=1)
    # Cross mullions aligned over louvers (matching IMG_5765.HEIC)
    for mx0, mx1 in [(12.990, 13.140), (13.680, 14.140)] + louver_xs:
        mcx = 0.5 * (mx0 + mx1)
        _add_box(bm, mcx - 0.035, mcx + 0.035, SKYLIGHT_Y0, SKYLIGHT_Y1, 4.720, 4.780, mat_idx=1)
    _finalize_mesh(marco_ob, bm, anchor_to_root, [mat_roof_red, mat_grid_white, mat_wall_white], uv_scale=2.0)
    created_objs.append(marco_ob.name)

    # Frosted polycarbonate skylight sheet (shadow-transparent so real sun casts bands)
    vid_ob = _ensure_obj(f"{PREFIX}Claraboya_Ext_Vidrio", col_ext, root)
    bm = bmesh.new()
    _add_box(bm, SKYLIGHT_X0 - 0.02, SKYLIGHT_X1 + 0.02, SKYLIGHT_Y0 - 0.02, SKYLIGHT_Y1 + 0.02, 4.775, 4.795, mat_idx=0)
    _finalize_mesh(vid_ob, bm, anchor_to_root, [mat_skylight_glass], uv_scale=2.0)
    created_objs.append(vid_ob.name)

    # Reposition Luz_Hall_Sur (soft skylight fill) & create PB_HallAvion_Luz_Norte
    luz_hall = bpy.data.objects.get("Luz_Hall_Sur")
    if luz_hall is not None and luz_hall.type == "LIGHT":
        luz_hall.location = (16.100, 8.750, 4.220)
        luz_hall.rotation_euler = (0.0, 0.0, 0.0)
        luz_hall.data.type = "AREA"
        luz_hall.data.shape = "RECTANGLE"
        luz_hall.data.size = 5.40
        luz_hall.data.size_y = 2.40
        luz_hall.data.energy = 160.0
        luz_hall.data.color = (0.95, 0.98, 1.00)
        luz_hall.visible_camera = False

    luz_norte_data = bpy.data.lights.get(f"{PREFIX}Luz_Norte_Data")
    if luz_norte_data is None:
        luz_norte_data = bpy.data.lights.new(name=f"{PREFIX}Luz_Norte_Data", type="AREA")
    luz_norte_data.shape = "RECTANGLE"
    luz_norte_data.size = 3.20
    luz_norte_data.size_y = 2.40
    luz_norte_data.energy = 75.0
    luz_norte_data.color = (0.98, 0.97, 0.95)
    luz_norte = bpy.data.objects.new(f"{PREFIX}Luz_Norte", luz_norte_data)
    col_pb.objects.link(luz_norte)
    luz_norte.parent = anchor
    luz_norte.matrix_parent_inverse = Matrix.Identity(4)
    luz_norte.location = (17.875, 12.750, 2.980)
    luz_norte.rotation_euler = (0.0, 0.0, 0.0)
    luz_norte.visible_camera = False
    created_objs.append(luz_norte.name)

    # 1E. 3D Aula Avión Fuselage Wall + white door frames + rivets + interior cove
    created_objs += _build_fuselage(
        col=col_pb,
        parent=paredes_parent,
        to_parent=anchor_to_paredes,
        mats_fus=[mat_fus_white, mat_fus_navy, mat_fus_bronze, mat_avion_glass, mat_dark_trim],
        mat_door_white=mat_door_white,
        mat_wall_white=mat_wall_white,
    )

    # Relocate Senal_aula_hotel and Senal_aula_india cleanly above curved fuselage crown
    for s_name in ("Senal_aula_hotel", "Senal_aula_india"):
        so = bpy.data.objects.get(s_name)
        if so is not None:
            so.location.y = 6.575
            so.location.z = 2.840

    # 1F-1. Doors to clean white & proper angles (matching IMG_5745, 76.png, IMG_5758.HEIC)
    door_specs = [
        ("Puerta_w_golf_e_0", math.pi * 0.5, ["Mesh_398", "Mesh_399", "Mesh_400"]),
        ("Puerta_w_sec_e_0", math.pi * 0.5, ["Mesh_418", "Mesh_419", "Mesh_420"]),
        ("Puerta_w_jul_w_0", math.radians(102.0), ["Mesh_666", "Mesh_667", "Mesh_668"]),
        ("Puerta_w_nov_n_0", 0.0, ["Mesh_642", "Mesh_643", "Mesh_644"]),
    ]
    updated_doors = []
    for dname, rot_z, frame_meshes in door_specs:
        dobj = bpy.data.objects.get(dname)
        if dobj is not None:
            dobj.rotation_euler.z = rot_z
            updated_doors.append(dname)
        hoja = bpy.data.objects.get(f"{dname}_Hoja")
        if hoja is not None and hoja.data is not None:
            hoja.data.materials.clear()
            hoja.data.materials.append(mat_door_white)
            hoja.data.update()
        for fm in frame_meshes:
            fo = bpy.data.objects.get(fm)
            if fo is not None and fo.data is not None:
                fo.data.materials.clear()
                fo.data.materials.append(mat_door_white)
                fo.data.update()

    # 1F-2. Fix floor Z-fighting: trim Mesh_39 to AX[20.250, 22.500] and raise Mesh_37 top to AZ=0.240
    m39 = bpy.data.objects.get("Mesh_39")
    assert m39 is not None, "Missing Mesh_39"
    m39.parent = pgr
    m39.matrix_parent_inverse = Matrix.Identity(4)
    m39.location = (0.0, 0.0, 0.0)
    m39.rotation_euler = (0.0, 0.0, 0.0)
    m39.scale = (1.0, 1.0, 1.0)
    m39.data.clear_geometry()
    bm = bmesh.new()
    _add_box(bm, 20.250, 22.500, 6.500, 10.000, 0.000, 0.240, mat_idx=0)
    _finalize_mesh(m39, bm, anchor_to_pgr, [mat_floor_granite], uv_scale=UV_FLOOR_SCALE, uv_ox=UV_OX, uv_oy=UV_OY)

    m37 = bpy.data.objects.get("Mesh_37")
    assert m37 is not None, "Missing Mesh_37"
    m37.parent = pgr
    m37.matrix_parent_inverse = Matrix.Identity(4)
    m37.location = (0.0, 0.0, 0.0)
    m37.rotation_euler = (0.0, 0.0, 0.0)
    m37.scale = (1.0, 1.0, 1.0)
    m37.data.clear_geometry()
    bm = bmesh.new()
    # Non-overlapping L-shape at exact Z=0.240 avoids Z-fighting with Mesh_32 (Aula Golf: X[8,15.5], Y[11,14.5])
    _add_box(bm, 12.000, 15.500, 6.500, 11.000, 0.000, 0.240, mat_idx=0)
    _add_box(bm, 15.500, 18.000, 6.500, 13.500, 0.000, 0.240, mat_idx=0)
    _finalize_mesh(m37, bm, anchor_to_pgr, [mat_floor_granite], uv_scale=UV_FLOOR_SCALE, uv_ox=UV_OX, uv_oy=UV_OY)

    bpy.context.view_layer.update()

    # 1G. Mandatory assertions & raycast skylight verification
    for nm in ("Mesh_1089", "Mesh_1090", "Mesh_1091", "Mesh_1092", "Mesh_1093",
               "Mesh_1094", "Mesh_1095", "Mesh_1096", "Mesh_1097", "Mesh_1098",
               "Mesh_1099", "Mesh_1100", "Mesh_1101"):
        assert bpy.data.objects.get(nm) is None, f"Legacy ceiling mesh still present: {nm}"
    for i in range(597, 637):
        assert bpy.data.objects.get(f"Mesh_{i}") is None, f"Legacy oval window mesh still present: Mesh_{i}"

    m38 = bpy.data.objects.get("Mesh_38")
    bb37 = _bbox_in_space(m37, inv_anchor)
    bb38 = _bbox_in_space(m38, inv_anchor)
    bb39 = _bbox_in_space(m39, inv_anchor)
    assert abs(bb37[0] - 12.0) < 0.005 and abs(bb37[1] - 18.0) < 0.005 and abs(bb37[5] - 0.240) < 0.005, f"Mesh_37 misplaced: {bb37}"
    assert bb38[1] <= 20.2505 and abs(bb39[0] - 20.250) < 0.005 and abs(bb39[1] - 22.500) < 0.005 and abs(bb39[5] - 0.240) < 0.005, f"Floor overlap/misplace: m38={bb38}, m39={bb39}"
    bb_lf = _bbox_in_space(losa_frontal, inv_anchor)
    assert abs(bb_lf[0] - 8.035) < 0.01 and abs(bb_lf[1] - 20.955) < 0.01 and abs(bb_lf[5] - 4.450) < 0.01, f"losa_frontal misplaced: {bb_lf}"

    # Raycast vertically from 5 sky-slot sample points inside the atrium up to Z=20 m
    depsgraph = bpy.context.evaluated_depsgraph_get()
    ray_dir = (anchor_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    test_pts = [
        (12.72, 8.10, 2.00),
        (14.37, 8.10, 2.00),
        (15.62, 9.40, 2.00),
        (17.50, 8.10, 2.00),
        (19.45, 9.40, 2.00),
    ]
    ray_results = []
    for tx, ty, tz in test_pts:
        origin = anchor_world @ Vector((tx, ty, tz))
        cur = origin.copy()
        hits = []
        for _ in range(8):
            ok, loc, nrm, idx, hit_obj, mat = bpy.context.scene.ray_cast(depsgraph, cur, ray_dir, distance=25.0)
            if not ok or hit_obj is None:
                break
            ap = inv_anchor @ loc
            hits.append((hit_obj.name, round(ap.z, 3)))
            if hit_obj.name.startswith("PB_Losa_") or hit_obj.name.startswith("PB_Azotea_"):
                raise AssertionError(f"Opaque roof slab blocks skylight at ({tx},{ty}): hit {hit_obj.name} at z={ap.z:.3f}")
            cur = loc + ray_dir * 0.005
        assert any(h[0] == f"{PREFIX}Claraboya_Ext_Vidrio" for h in hits), f"Ray at ({tx},{ty}) did not reach skylight glass: {hits}"
        ray_results.append({"pt": [tx, ty, tz], "hits": hits})

    fus_obj = bpy.data.objects.get(f"{PREFIX}Fuselaje_3D")
    assert fus_obj.data.use_auto_smooth, "Fuselaje_3D auto smooth must be enabled"
    used_mat_idxs = sorted({p.material_index for p in fus_obj.data.polygons})
    assert used_mat_idxs == [0, 1, 2, 3, 4], f"Fuselaje_3D missing material indices! got={used_mat_idxs}"
    sof_mat_idxs = sorted({p.material_index for p in sof_ob.data.polygons})
    assert sof_mat_idxs == [0, 1], f"Claraboya_Sofito missing top roof material! got={sof_mat_idxs}"
    marco_mat_idxs = sorted({p.material_index for p in marco_ob.data.polygons})
    assert marco_mat_idxs == [0, 1, 2], f"Claraboya_Ext_Marco missing white shaft material! got={marco_mat_idxs}"

    # Horizontal -Y raycasts proving cockpit bay flanks are 100% solid (0 open slits!)
    ray_dir_hy = (anchor_world.to_3x3() @ Vector((0.0, -1.0, 0.0))).normalized()
    cockpit_flank_hits = []
    for fx, fz in ((13.030, 1.680), (14.010, 1.680)):
        orig = anchor_world @ Vector((fx, 8.500, fz))
        ok, loc, nrm, idx, hit_obj, mat = bpy.context.scene.ray_cast(depsgraph, orig, ray_dir_hy, distance=5.0)
        assert ok and hit_obj is not None and hit_obj.name == fus_obj.name, (
            f"Cockpit flank gap at ({fx},{fz}): ok={ok} hit={hit_obj.name if hit_obj else None}"
        )
        ap = inv_anchor @ loc
        assert ap.y > 6.70, f"Cockpit flank hit too far back at ({fx},{fz}): y={ap.y:.3f}"
        cockpit_flank_hits.append({"pt": [fx, 8.5, fz], "hit_obj": hit_obj.name, "hit_y": round(ap.y, 4)})

    neg_scales = [ob.name for ob in bpy.data.objects if ob.name.startswith(PREFIX) and (ob.scale.x < 0 or ob.scale.y < 0 or ob.scale.z < 0)]
    unpacked = [im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None]
    assert len(neg_scales) == 0, f"Negative scales: {neg_scales}"
    assert len(unpacked) == 0, f"Unpacked images: {unpacked[:10]}"

    report = {
        "removed_prev_prefix": len(removed_prev),
        "removed_legacy_ceiling": removed_legacy_ceil,
        "removed_legacy_fuselage_count": len(removed_legacy_fus),
        "created_objects": created_objs,
        "cut_lower_slabs": cut_lower_slabs,
        "conduit_verts_clamped": conduit_moved,
        "louver_east_xs": louver_xs,
        "updated_doors": updated_doors,
        "mesh_37_bbox_anchor": [round(v, 4) for v in bb37],
        "mesh_38_bbox_anchor": [round(v, 4) for v in bb38],
        "mesh_39_bbox_anchor": [round(v, 4) for v in bb39],
        "losa_frontal_bbox_anchor": [round(v, 4) for v in bb_lf],
        "skylight_raycasts": ray_results,
        "cockpit_flank_raycasts": cockpit_flank_hits,
        "fuselage_verts": len(fus_obj.data.vertices),
        "fuselage_polys": len(fus_obj.data.polygons),
        "negative_scale_count": len(neg_scales),
        "unpacked_count": len(unpacked),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_path), compress=True)
    print(f"[HALL_AVION_OK] created={len(created_objs)} removed_ceil={len(removed_legacy_ceil)} removed_fus={len(removed_legacy_fus)} fus_v={len(fus_obj.data.vertices)} fus_p={len(fus_obj.data.polygons)}", flush=True)
    print(f"[HALL_AVION_SAVED] {out_path} ({out_path.stat().st_size} B)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
