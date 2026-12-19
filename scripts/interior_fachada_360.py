"""
scripts/interior_fachada_360.py

Módulo dedicado al modelado fotogramétrico interior 100% a puerta cerrada de
`escenas/escena_fachada_360.blend` (colección `07b_Int_Recorrido_Aeropuerto`),
calibrado a escala 1:1 a partir del Banco de Fotos 2026 (`P01..P22`, `VID02`, `VID04`).

Cero importaciones circulares con `construir_fachada_360.py`: contiene sus propios
helpers mínimos compatibles con Blender 3.6 (localizando siempre Principled BSDF por
`n.type == 'BSDF_PRINCIPLED'`).

Zonas modeladas:
  - INT-1: Hall Azul PB & Portal Vano 0 (P01..P03, P14, P15)
  - INT-2: Torre Escalera Curva Principal en U + Tableros Eléctricos (P07..P19)
  - INT-3A/B: Vestíbulo Superior PA, Pasillo Principal & Remate Oeste / Baño (P20..P22, VID04)
  - INT-4: Galería Oeste GNB + Portal 4 Escudos Destacamento 521 + Corredor GNB (VID04)
  - INT-5A/B: Pasillo 12 (Afiche IUAC, Puerta Mármol) & Pasillo Oeste Banca Turquesa (VID02)
  - INT-6: Escalera Interior Ojo de Buey (3 tramos, 2 ojos de buey con parteluz ┳ invertida)
  - INT-7: Piso 2 · 7. Pasillo (Baño cerrado) + 8. Sala APP (corcho, gabinete cables, casillero 4x8, cielo raso dañado)
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Sequence

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEX_INT_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "interior_fachada"
TEX_GRAF_PA = PROJECT_ROOT / "escenas" / "assets" / "textures" / "grafica_pa"
TEX_FACHADA = PROJECT_ROOT / "escenas" / "assets" / "textures" / "fachada"

COL_NAME_INT = "07b_Int_Recorrido_Aeropuerto"


# =============================================================================
# UTILIDADES BÁSICAS (AUTÓNOMAS, SIN IMPORT CIRCULAR)
# =============================================================================
def _get_bsdf(mat: bpy.types.Material) -> bpy.types.Node | None:
    if not mat.use_nodes or mat.node_tree is None:
        return None
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def _make_col(name: str) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    if col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)
    return col


def _apply_box_uv(me: bpy.types.Mesh, tile_size: float = 1.20) -> None:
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


def _finalize_bm(
    bm: bmesh.types.BMesh,
    name: str,
    mats: bpy.types.Material | Sequence[bpy.types.Material],
    col: bpy.types.Collection,
    smooth: bool = False,
    tile_size: float = 1.20,
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(34.0)
    _apply_box_uv(me, tile_size=tile_size)
    if isinstance(mats, bpy.types.Material):
        me.materials.append(mats)
    else:
        for m in mats:
            me.materials.append(m)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def _add_cyl_bm(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    r0: float,
    r1: float | None = None,
    segs: int = 12,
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


def _box(
    col: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat: bpy.types.Material,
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
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()

    mat_list = [mat]

    def _slot(mt: bpy.types.Material) -> int:
        for i, ex in enumerate(mat_list):
            if ex == mt:
                return i
        mat_list.append(mt)
        return len(mat_list) - 1

    if face_mats:
        for poly in me.polygons:
            n = poly.normal
            k = (
                "-X" if n.x < -0.7 else
                "+X" if n.x > 0.7 else
                "-Y" if n.y < -0.7 else
                "+Y" if n.y > 0.7 else
                "-Z" if n.z < -0.7 else
                "+Z" if n.z > 0.7 else None
            )
            poly.material_index = _slot(face_mats[k]) if (k and k in face_mats) else 0

    for mt in mat_list:
        me.materials.append(mt)
    me.use_auto_smooth = True
    me.auto_smooth_angle = math.radians(32.0)
    _apply_box_uv(me, tile_size=tile_size)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def _cyl(
    col: bpy.types.Collection,
    name: str,
    cx: float,
    cy: float,
    z0: float,
    z1: float,
    radius: float,
    mat: bpy.types.Material,
    segs: int = 24,
) -> bpy.types.Object:
    bm = bmesh.new()
    _add_cyl_bm(bm, Vector((cx, cy, z0)), Vector((cx, cy, z1)), radius, radius, segs=segs)
    return _finalize_bm(bm, name, mat, col, smooth=True, tile_size=1.0)


def _uv_quad(
    col: bpy.types.Collection,
    name: str,
    corners: tuple[Vector, Vector, Vector, Vector],
    mat: bpy.types.Material,
    uv_rect: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
) -> bpy.types.Object:
    """corners en orden CCW visto desde el frente: (BL, BR, TR, TL)."""
    u0, v0, u1, v1 = uv_rect
    bm = bmesh.new()
    vs = [bm.verts.new(c) for c in corners]
    f = bm.faces.new(vs)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
        loop[uv_layer].uv = uv
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def _extruded_poly(
    col: bpy.types.Collection,
    name: str,
    pts_xy: Sequence[tuple[float, float]],
    z0: float,
    z1: float,
    mat_top: bpy.types.Material,
    mat_side: bpy.types.Material,
    tile_size: float = 1.20,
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
    _apply_box_uv(me, tile_size=tile_size)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def _area_light(
    col: bpy.types.Collection,
    name: str,
    loc: tuple[float, float, float],
    energy: float,
    sx: float,
    sy: float,
    color: tuple[float, float, float] = (0.94, 0.97, 1.0),
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    visible_camera: bool = False,
    visible_glossy: bool = False,
) -> bpy.types.Object:
    ld = bpy.data.lights.new(name, type="AREA")
    ld.shape = "RECTANGLE"
    ld.size = sx
    ld.size_y = sy
    ld.energy = energy
    ld.color = color
    lo = bpy.data.objects.new(name, ld)
    lo.location = loc
    lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    lo.visible_camera = visible_camera
    lo.visible_glossy = visible_glossy
    col.objects.link(lo)
    return lo


# =============================================================================
# MATERIALES PBR INTERIORES + TEXTURAS DE SEÑALÉTICA
# =============================================================================
def _load_img(path: Path, colorspace: str = "sRGB") -> bpy.types.Image | None:
    if not path.exists():
        return None
    img = bpy.data.images.load(str(path.resolve()), check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def _make_solid_mat(
    name: str,
    color: tuple[float, float, float],
    roughness: float = 0.65,
    metallic: float = 0.0,
    specular: float = 0.45,
) -> bpy.types.Material:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = _get_bsdf(m)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = specular
    return m


def _make_emissive_mat(
    name: str,
    color: tuple[float, float, float],
    strength: float = 9.0,
) -> bpy.types.Material:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = _get_bsdf(m)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.25
    bsdf.inputs["Emission"].default_value = (*color, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return m


def _make_pbr_img_mat(
    name: str,
    col_path: Path,
    rough_path: Path | None = None,
    bump_path: Path | None = None,
    fallback_rgb: tuple[float, float, float] = (0.55, 0.55, 0.55),
    rough_val: float = 0.5,
    bump_strength: float = 0.14,
    bump_distance: float = 0.008,
    clearcoat: float = 0.0,
    specular: float = 0.5,
    uv_scale: float = 1.0,
) -> bpy.types.Material:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value = rough_val
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = specular
    if "Clearcoat" in bsdf.inputs and clearcoat > 0.0:
        bsdf.inputs["Clearcoat"].default_value = clearcoat
        bsdf.inputs["Clearcoat Roughness"].default_value = 0.22

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (uv_scale, uv_scale, 1.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    img_c = _load_img(col_path, "sRGB")
    if img_c is not None:
        tc_c = nt.nodes.new("ShaderNodeTexImage")
        tc_c.image = img_c
        nt.links.new(mp.outputs["Vector"], tc_c.inputs["Vector"])
        nt.links.new(tc_c.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*fallback_rgb, 1.0)

    if rough_path is not None:
        img_r = _load_img(rough_path, "Non-Color")
        if img_r is not None:
            tc_r = nt.nodes.new("ShaderNodeTexImage")
            tc_r.image = img_r
            nt.links.new(mp.outputs["Vector"], tc_r.inputs["Vector"])
            nt.links.new(tc_r.outputs["Color"], bsdf.inputs["Roughness"])

    if bump_path is not None:
        img_b = _load_img(bump_path, "Non-Color")
        if img_b is not None:
            tc_b = nt.nodes.new("ShaderNodeTexImage")
            tc_b.image = img_b
            nt.links.new(mp.outputs["Vector"], tc_b.inputs["Vector"])
            bump = nt.nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = bump_strength
            bump.inputs["Distance"].default_value = bump_distance
            nt.links.new(tc_b.outputs["Color"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _make_sign_mat(name: str, path: Path, fallback: tuple[float, float, float] = (0.75, 0.75, 0.75), roughness: float = 0.36) -> bpy.types.Material:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value = roughness
    img = _load_img(path, "sRGB")
    if img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.extension = "CLIP"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*fallback, 1.0)
    return m


def build_interior_materials(mats: dict[str, bpy.types.Material]) -> dict[str, bpy.types.Material]:
    """Agrega los materiales PBR interiores calibrados fotogramétricamente a `mats`."""
    mats["int_terrazzo_pb"] = _make_pbr_img_mat(
        "Int_Terrazzo_PB_Gris",
        TEX_INT_DIR / "terrazzo_pb_gris_2k.png",
        TEX_INT_DIR / "terrazzo_pb_gris_rough.png",
        TEX_INT_DIR / "terrazzo_pb_gris_bump.png",
        fallback_rgb=(0.24, 0.28, 0.34),
        rough_val=0.35,
        bump_strength=0.10,
        clearcoat=0.28,
        uv_scale=1.0,
    )
    mats["int_terrazzo_pa"] = _make_pbr_img_mat(
        "Int_Terrazzo_PA_Crema",
        TEX_INT_DIR / "terrazzo_pa_crema_2k.png",
        TEX_INT_DIR / "terrazzo_pa_crema_rough.png",
        TEX_INT_DIR / "terrazzo_pa_crema_bump.png",
        fallback_rgb=(0.36, 0.30, 0.18),
        rough_val=0.28,
        bump_strength=0.10,
        clearcoat=0.36,
        uv_scale=1.0,
    )
    mats["int_ceramica_p2_ocre"] = _make_pbr_img_mat(
        "Int_Ceramica_P2_Ocre",
        TEX_INT_DIR / "ceramica_p2_ocre_2k.png",
        TEX_INT_DIR / "ceramica_p2_ocre_rough.png",
        TEX_INT_DIR / "ceramica_p2_ocre_bump.png",
        fallback_rgb=(0.32, 0.26, 0.14),
        rough_val=0.45,
        bump_strength=0.16,
        uv_scale=1.0,
    )
    mats["int_ceramica_app_blanca"] = _make_pbr_img_mat(
        "Int_Ceramica_APP_Blanca",
        TEX_INT_DIR / "ceramica_app_blanca_2k.png",
        TEX_INT_DIR / "ceramica_app_blanca_rough.png",
        TEX_INT_DIR / "ceramica_app_blanca_bump.png",
        fallback_rgb=(0.64, 0.67, 0.69),
        rough_val=0.24,
        bump_strength=0.14,
        clearcoat=0.32,
        uv_scale=1.0,
    )
    mats["int_corcho_app_real"] = _make_pbr_img_mat(
        "Int_Corcho_APP_Real",
        TEX_INT_DIR / "corcho_app_2k.png",
        None,
        TEX_INT_DIR / "corcho_app_bump.png",
        fallback_rgb=(0.34, 0.22, 0.14),
        rough_val=0.90,
        bump_strength=0.36,
        bump_distance=0.012,
        specular=0.22,
        uv_scale=1.0,
    )
    # Terrazo granito claro monolítico para escalones y descanso de la escalera curva (P07, P16, P18 — sin juntas cuadradas)
    mats["int_terrazzo_esc_claro"] = _make_pbr_img_mat(
        "Int_Terrazzo_Escalera_Claro",
        TEX_INT_DIR / "terrazzo_escalera_claro_2k.png",
        TEX_INT_DIR / "terrazzo_escalera_claro_rough.png",
        TEX_INT_DIR / "terrazzo_escalera_claro_bump.png",
        fallback_rgb=(0.62, 0.61, 0.56),
        rough_val=0.52,
        bump_strength=0.08,
        clearcoat=0.10,
        uv_scale=1.0,
    )
    mats["int_gris_tablero"] = _make_solid_mat("Int_Gris_Tablero_Medio", (0.31, 0.34, 0.37), roughness=0.58)
    mats["int_gris_panel_tab"] = _make_solid_mat("Int_Gris_Panel_Tablero", (0.36, 0.39, 0.42), roughness=0.50)
    mats["int_yeso_descascarado"] = _make_pbr_img_mat(
        "Int_Yeso_Descascarado_APP",
        TEX_INT_DIR / "yeso_descascarado_app_2k.png",
        None,
        None,
        fallback_rgb=(0.56, 0.52, 0.45),
        rough_val=0.88,
        specular=0.25,
    )
    mats["int_puerta_marmol"] = _make_pbr_img_mat(
        "Int_Puerta_Marmol_PA",
        TEX_INT_DIR / "puerta_marmol_pa_2k.png",
        None,
        None,
        fallback_rgb=(0.76, 0.76, 0.74),
        rough_val=0.26,
        clearcoat=0.25,
    )

    # Pinturas y acabados calibrados fotogramétricamente
    mats["int_pared_blanca"] = _make_solid_mat("Int_Pared_Blanca_Satin", (0.80, 0.81, 0.82), roughness=0.72)
    mats["int_techo_blanco"] = _make_solid_mat("Int_Techo_Blanco_Mate", (0.84, 0.84, 0.84), roughness=0.82)
    mats["int_zocalo_gris"] = _make_solid_mat("Int_Zocalo_Gris_Medio", (0.095, 0.115, 0.128), roughness=0.58)
    mats["int_rodapie_negro"] = _make_solid_mat("Int_Rodapie_Negro", (0.025, 0.026, 0.028), roughness=0.52)
    mats["int_azul_liso_pb"] = _make_solid_mat("Int_Azul_Liso_PB", (0.014, 0.068, 0.340), roughness=0.55)
    mats["int_entrecalle_pb"] = _make_solid_mat("Int_Entrecalle_PB", (0.34, 0.38, 0.45), roughness=0.62)
    mats["int_puerta_gris_oscuro"] = _make_solid_mat("Int_Puerta_Gris_Oscuro", (0.08, 0.088, 0.096), roughness=0.42)
    mats["int_puerta_gris_claro"] = _make_solid_mat("Int_Puerta_Gris_Claro", (0.28, 0.30, 0.32), roughness=0.46)
    mats["int_puerta_blanca"] = _make_solid_mat("Int_Puerta_Blanca", (0.78, 0.78, 0.76), roughness=0.42)
    mats["int_puerta_madera_osc"] = _make_solid_mat("Int_Puerta_Madera_Oscura", (0.14, 0.08, 0.045), roughness=0.52)
    mats["int_gabinete_beige_app"] = _make_solid_mat("Int_Gabinete_Beige_APP", (0.50, 0.42, 0.31), roughness=0.50)
    mats["int_casillero_blanco"] = _make_solid_mat("Int_Casillero_Blanco_APP", (0.70, 0.68, 0.63), roughness=0.56)
    mats["int_gaveta_gris_osc"] = _make_solid_mat("Int_Gaveta_Gris_Osc", (0.075, 0.078, 0.082), roughness=0.48, metallic=0.25)
    mats["int_banca_turquesa"] = _make_solid_mat("Int_Banca_Turquesa", (0.075, 0.32, 0.38), roughness=0.44)
    mats["int_banca_verde_salvia"] = _make_solid_mat("Int_Banca_Verde_Salvia", (0.18, 0.31, 0.24), roughness=0.48)
    mats["int_cinta_amarilla_esc"] = _make_solid_mat("Int_Cinta_Amarilla_Escalera", (0.78, 0.56, 0.03), roughness=0.68)
    mats["int_hierro_oxidado_techo"] = _make_solid_mat("Int_Hierro_Oxidado_Techo", (0.14, 0.055, 0.025), roughness=0.82, metallic=0.45)
    mats["int_plafon_60x60"] = _make_solid_mat("Int_Plafon_60x60_APP", (0.74, 0.72, 0.66), roughness=0.84)
    mats["int_tuberia_blanca"] = _make_solid_mat("Int_Tuberia_Blanca_EMT", (0.80, 0.81, 0.83), roughness=0.38)
    mats["int_tuberia_roja"] = _make_solid_mat("Int_Tuberia_Roja_Incendio", (0.38, 0.045, 0.038), roughness=0.40)
    mats["int_tuberia_azul"] = _make_solid_mat("Int_Tuberia_Azul_APP", (0.06, 0.22, 0.38), roughness=0.48)
    mats["int_metal_oscuro"] = _make_solid_mat("Int_Metal_Oscuro", (0.04, 0.044, 0.050), roughness=0.36, metallic=0.75)
    mats["int_inox"] = _make_solid_mat("Int_Acero_Inox", (0.72, 0.74, 0.76), roughness=0.22, metallic=0.92)
    mats["int_led_frio"] = _make_emissive_mat("Int_LED_Frio_5000K", (0.94, 0.97, 1.0), strength=11.0)
    mats["int_led_calido"] = _make_emissive_mat("Int_LED_Calido_4000K", (1.0, 0.94, 0.84), strength=9.5)
    mats["int_cielo_oscuro_camara"] = _make_solid_mat("Int_Vacio_Cielo_Raso", (0.05, 0.045, 0.040), roughness=0.95)
    mats["int_gnb_vinotinto"] = _make_solid_mat("Int_GNB_Vinotinto", (0.145, 0.012, 0.022), roughness=0.44)
    mats["int_gnb_verde"] = _make_solid_mat("Int_GNB_Verde", (0.012, 0.20, 0.045), roughness=0.45)

    # Señalética, afiches y carteleras
    mats["tex_gnb_escudos_521"] = _make_sign_mat("Tex_GNB_Escudos_521", TEX_INT_DIR / "gnb_escudos_destacamento_521_2k.png", (0.16, 0.015, 0.025), 0.32)
    mats["tex_afiche_iuac_p12"] = _make_sign_mat("Tex_Afiche_IUAC_P12", TEX_INT_DIR / "afiche_iuac_pasillo12_2k.png", (0.85, 0.72, 0.12), 0.38)
    mats["tex_cartelera_iuac"] = _make_sign_mat("Tex_Cartelera_IUAC", TEX_INT_DIR / "cartelera_informativa_iuac_2k.png", (0.88, 0.87, 0.84), 0.48)
    mats["tex_cartelera_inac"] = _make_sign_mat("Tex_Cartelera_INAC_NO", TEX_INT_DIR / "cartelera_inac_nucleo_oriente_2k.png", (0.88, 0.88, 0.86), 0.48)
    mats["tex_aviso_bano_pa"] = _make_sign_mat("Tex_Aviso_Bano_PA", TEX_INT_DIR / "aviso_puerta_bano_pa.png", (0.85, 0.86, 0.88), 0.40)
    mats["tex_aviso_limpieza"] = _make_sign_mat("Tex_Aviso_Limpieza_INAC", TEX_INT_DIR / "aviso_limpieza_inac.png", (0.85, 0.86, 0.88), 0.40)

    # Gráfica existente reutilizada
    mats["tex_cuadro_iuac_esc"] = _make_sign_mat("Tex_Cuadro_IUAC_Escalera", TEX_GRAF_PA / "cuadro_iuac_escalera.png", (0.78, 0.78, 0.78), 0.38)
    mats["tex_aviso_voltaje"] = _make_sign_mat("Tex_Aviso_Alto_Voltaje", TEX_GRAF_PA / "aviso_alto_voltaje.png", (0.90, 0.78, 0.08), 0.36)
    mats["tex_retrato_inst"] = _make_sign_mat("Tex_Retrato_Institucional", TEX_GRAF_PA / "retrato_institucional_pasillo.png", (0.55, 0.45, 0.38), 0.42)
    mats["tex_evacuacion_pb"] = _make_sign_mat("Tex_Evacuacion_PB", TEX_FACHADA / "senal_evacuacion_pasaje_512.png", (0.05, 0.48, 0.16), 0.36)

    return mats


# =============================================================================
# COMPONENTES REUTILIZABLES (PUERTAS CERRADAS, LUMINARIAS, BANCAS, CONDUITS)
# =============================================================================
def _build_closed_door(
    col: bpy.types.Collection,
    name: str,
    axis: str,
    pos_const: float,
    span_a: float,
    span_b: float,
    z0: float,
    z1: float,
    normal_sign: float,
    mat_leaf: bpy.types.Material,
    mat_frame: bpy.types.Material,
    mat_handle: bpy.types.Material,
    louver_lower: bool = False,
) -> None:
    """Puerta cerrada 100% hermética con marco, hoja y picaporte."""
    ft = 0.045
    fd = 0.08
    if axis == "Y":
        # Normal +/-Y, ancho en X
        y0, y1 = pos_const - fd * 0.5, pos_const + fd * 0.5
        _box(col, f"{name}_Marco_L", span_a, span_a + ft, y0, y1, z0, z1, mat_frame)
        _box(col, f"{name}_Marco_R", span_b - ft, span_b, y0, y1, z0, z1, mat_frame)
        _box(col, f"{name}_Marco_T", span_a + ft, span_b - ft, y0, y1, z1 - ft, z1, mat_frame)
        _box(col, f"{name}_Hoja", span_a + ft, span_b - ft, pos_const - 0.022, pos_const + 0.022, z0 + 0.005, z1 - ft, mat_leaf, bevel=0.003)
        hx = span_b - ft - 0.085
        ya, yb = sorted((pos_const + normal_sign * 0.022, pos_const + normal_sign * 0.046))
        hy = pos_const + normal_sign * 0.046
        _box(col, f"{name}_Manilla_Placa", hx - 0.018, hx + 0.018, ya, yb, z0 + 0.94, z0 + 1.06, mat_handle)
        _box(col, f"{name}_Manilla", hx - 0.095, hx + 0.010, hy - 0.012, hy + 0.012, z0 + 0.99, z0 + 1.015, mat_handle)
        if louver_lower:
            for k in range(6):
                lz = z0 + 0.14 + k * 0.055
                _box(col, f"{name}_Celosia_{k}", span_a + 0.12, span_b - 0.12, pos_const - 0.028, pos_const + 0.028, lz, lz + 0.028, mat_frame)
    else:
        # Normal +/-X, ancho en Y
        x0, x1 = pos_const - fd * 0.5, pos_const + fd * 0.5
        _box(col, f"{name}_Marco_L", x0, x1, span_a, span_a + ft, z0, z1, mat_frame)
        _box(col, f"{name}_Marco_R", x0, x1, span_b - ft, span_b, z0, z1, mat_frame)
        _box(col, f"{name}_Marco_T", x0, x1, span_a + ft, span_b - ft, z1 - ft, z1, mat_frame)
        _box(col, f"{name}_Hoja", pos_const - 0.022, pos_const + 0.022, span_a + ft, span_b - ft, z0 + 0.005, z1 - ft, mat_leaf, bevel=0.003)
        hy = span_b - ft - 0.085
        xa, xb = sorted((pos_const + normal_sign * 0.022, pos_const + normal_sign * 0.046))
        hx = pos_const + normal_sign * 0.046
        _box(col, f"{name}_Manilla_Placa", xa, xb, hy - 0.018, hy + 0.018, z0 + 0.94, z0 + 1.06, mat_handle)
        _box(col, f"{name}_Manilla", hx - 0.012, hx + 0.012, hy - 0.095, hy + 0.010, z0 + 0.99, z0 + 1.015, mat_handle)
        if louver_lower:
            for k in range(6):
                lz = z0 + 0.14 + k * 0.055
                _box(col, f"{name}_Celosia_{k}", pos_const - 0.028, pos_const + 0.028, span_a + 0.12, span_b - 0.12, lz, lz + 0.028, mat_frame)


def _build_closed_double_door(
    col: bpy.types.Collection,
    name: str,
    axis: str,
    pos_const: float,
    span_a: float,
    span_b: float,
    z0: float,
    z1: float,
    normal_sign: float,
    mat_leaf: bpy.types.Material,
    mat_frame: bpy.types.Material,
    mat_handle: bpy.types.Material,
    mat_upper_panel: bpy.types.Material | None = None,
) -> None:
    mid = 0.5 * (span_a + span_b)
    ft = 0.048
    if axis == "Y":
        y0, y1 = pos_const - 0.04, pos_const + 0.04
        _box(col, f"{name}_Marco_L", span_a, span_a + ft, y0, y1, z0, z1, mat_frame)
        _box(col, f"{name}_Marco_R", span_b - ft, span_b, y0, y1, z0, z1, mat_frame)
        _box(col, f"{name}_Marco_T", span_a + ft, span_b - ft, y0, y1, z1 - ft, z1, mat_frame)
        _box(col, f"{name}_Hoja_L", span_a + ft, mid - 0.004, pos_const - 0.024, pos_const + 0.024, z0 + 0.006, z1 - ft, mat_leaf, bevel=0.003)
        _box(col, f"{name}_Hoja_R", mid + 0.004, span_b - ft, pos_const - 0.024, pos_const + 0.024, z0 + 0.006, z1 - ft, mat_leaf, bevel=0.003)
        ya, yb = sorted((pos_const + normal_sign * 0.036, pos_const + normal_sign * 0.056))
        for idx_h, hx in enumerate((mid - 0.075, mid + 0.075), start=1):
            _box(col, f"{name}_Tirador_{idx_h}", hx - 0.011, hx + 0.011, ya, yb, z0 + 0.90, z0 + 1.18, mat_handle)
        if mat_upper_panel is not None:
            for side, xa, xb in (("L", span_a + ft + 0.10, mid - 0.10), ("R", mid + 0.10, span_b - ft - 0.10)):
                _box(col, f"{name}_PanelSup_{side}", xa, xb, pos_const - 0.028, pos_const + 0.028, z0 + 1.12, z1 - 0.18, mat_upper_panel)
    else:
        x0, x1 = pos_const - 0.04, pos_const + 0.04
        _box(col, f"{name}_Marco_L", x0, x1, span_a, span_a + ft, z0, z1, mat_frame)
        _box(col, f"{name}_Marco_R", x0, x1, span_b - ft, span_b, z0, z1, mat_frame)
        _box(col, f"{name}_Marco_T", x0, x1, span_a + ft, span_b - ft, z1 - ft, z1, mat_frame)
        _box(col, f"{name}_Hoja_L", pos_const - 0.024, pos_const + 0.024, span_a + ft, mid - 0.004, z0 + 0.006, z1 - ft, mat_leaf, bevel=0.003)
        _box(col, f"{name}_Hoja_R", pos_const - 0.024, pos_const + 0.024, mid + 0.004, span_b - ft, z0 + 0.006, z1 - ft, mat_leaf, bevel=0.003)
        xa, xb = sorted((pos_const + normal_sign * 0.036, pos_const + normal_sign * 0.056))
        for idx_h, hy in enumerate((mid - 0.075, mid + 0.075), start=1):
            _box(col, f"{name}_Tirador_{idx_h}", xa, xb, hy - 0.011, hy + 0.011, z0 + 0.90, z0 + 1.18, mat_handle)
        if mat_upper_panel is not None:
            for side, ya, yb in (("L", span_a + ft + 0.10, mid - 0.10), ("R", mid + 0.10, span_b - ft - 0.10)):
                _box(col, f"{name}_PanelSup_{side}", pos_const - 0.028, pos_const + 0.028, ya, yb, z0 + 1.12, z1 - 0.18, mat_upper_panel)


def _build_suspended_linear_led(
    col: bpy.types.Collection,
    name: str,
    cx: float,
    cy: float,
    z_ceil: float,
    drop: float,
    along_axis: str,
    mats: dict[str, bpy.types.Material],
    energy: float = 36.0,
) -> None:
    """Luminaria lineal LED suspendida real (1.20×0.11×0.065 m) con dos varillas y luz AREA 5000K."""
    z_bot = z_ceil - drop
    z_top = z_bot + 0.065
    if along_axis == "X":
        hx, hy = 0.60, 0.055
        rod_pts = ((cx - 0.44, cy), (cx + 0.44, cy))
        lsx, lsy = 1.14, 0.14
    else:
        hx, hy = 0.055, 0.60
        rod_pts = ((cx, cy - 0.44), (cx, cy + 0.44))
        lsx, lsy = 0.14, 1.14
    _box(col, f"{name}_Chasis", cx - hx, cx + hx, cy - hy, cy + hy, z_bot + 0.018, z_top, mats["int_tuberia_blanca"])
    _box(col, f"{name}_Difusor", cx - hx + 0.018, cx + hx - 0.018, cy - hy + 0.014, cy + hy - 0.014, z_bot, z_bot + 0.022, mats["int_led_frio"])
    bm = bmesh.new()
    for rx, ry in rod_pts:
        _add_cyl_bm(bm, Vector((rx, ry, z_top)), Vector((rx, ry, z_ceil)), 0.006, segs=6)
        _add_cyl_bm(bm, Vector((rx, ry, z_ceil - 0.015)), Vector((rx, ry, z_ceil)), 0.022, segs=8)
    _finalize_bm(bm, f"{name}_Varillas", mats["int_tuberia_blanca"], col, smooth=True)
    if energy > 0.0:
        _area_light(col, f"{name}_Luz", (cx, cy, z_bot - 0.03), energy=energy, sx=lsx, sy=lsy, color=(0.94, 0.97, 1.0))


def _build_round_downlight(
    col: bpy.types.Collection,
    name: str,
    cx: float,
    cy: float,
    z_ceil: float,
    mats: dict[str, bpy.types.Material],
    radius: float = 0.13,
    energy: float = 22.0,
) -> None:
    _cyl(col, f"{name}_Aro", cx, cy, z_ceil - 0.018, z_ceil, radius, mats["int_tuberia_blanca"], segs=20)
    _cyl(col, f"{name}_Foco", cx, cy, z_ceil - 0.022, z_ceil - 0.005, radius * 0.78, mats["int_led_frio"], segs=18)
    if energy > 0.0:
        _area_light(col, f"{name}_Luz", (cx, cy, z_ceil - 0.05), energy=energy, sx=radius * 2.0, sy=radius * 2.0, color=(0.95, 0.97, 1.0))


def _build_wall_bulkhead_sconce(
    col: bpy.types.Collection,
    name: str,
    loc: tuple[float, float, float],
    dir_normal: tuple[float, float],
    mats: dict[str, bpy.types.Material],
    energy: float = 16.0,
) -> None:
    nx, ny = dir_normal
    x, y, z = loc
    _cyl(col, f"{name}_Base", x, y, z - 0.03, z + 0.03, 0.075, mats["int_metal_oscuro"], segs=14)
    ox, oy = x + nx * 0.09, y + ny * 0.09
    _box(col, f"{name}_Difusor", ox - 0.06, ox + 0.06, oy - 0.06, oy + 0.06, z - 0.11, z + 0.11, mats["int_led_calido"])
    if energy > 0.0:
        ld = bpy.data.lights.new(f"{name}_Luz", type="POINT")
        ld.energy = energy
        ld.shadow_soft_size = 0.25
        ld.color = (1.0, 0.95, 0.86)
        lo = bpy.data.objects.new(f"{name}_Luz", ld)
        lo.location = (x + nx * 0.22, y + ny * 0.22, z)
        col.objects.link(lo)


def _build_airport_4seat_bench(
    col: bpy.types.Collection,
    name: str,
    x_center: float,
    y_back: float,
    z_floor: float,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Banca aeroportuaria real de 4 conchas moldeadas sin apoyabrazos vista en VID02_00m15s83 (3 turquesa Este + 1 verde salvia Oeste)."""
    w_seat = 0.46
    pitch = 0.54
    total_w = 4 * pitch
    x_start = x_center - total_w * 0.5
    # Viga horizontal y patas metálicas negras en T
    _box(col, f"{name}_Viga", x_start + 0.08, x_start + total_w - 0.08, y_back - 0.34, y_back - 0.26, z_floor + 0.30, z_floor + 0.36, mats["int_metal_oscuro"])
    for lx in (x_start + 0.22, x_start + total_w - 0.22):
        _box(col, f"{name}_Pata_{lx:.2f}", lx - 0.032, lx + 0.032, y_back - 0.56, y_back - 0.12, z_floor, z_floor + 0.038, mats["int_metal_oscuro"])
        _box(col, f"{name}_Poste_{lx:.2f}", lx - 0.028, lx + 0.028, y_back - 0.33, y_back - 0.27, z_floor + 0.038, z_floor + 0.32, mats["int_metal_oscuro"])
    for k in range(4):
        sx = x_start + (k + 0.5) * pitch
        # k=0 es extremo Oeste (verde salvia), k=1..3 son turquesa hacia el Este (VID02_00m15s83)
        smat = mats["int_banca_verde_salvia"] if k == 0 else mats["int_banca_turquesa"]
        _box(col, f"{name}_Asiento_{k+1}", sx - w_seat * 0.5, sx + w_seat * 0.5, y_back - 0.52, y_back - 0.10, z_floor + 0.36, z_floor + 0.415, smat, bevel=0.018)
        bm_rb = bmesh.new()
        m_rb = (
            Matrix.Translation((sx, y_back - 0.095, z_floor + 0.615))
            @ Euler((math.radians(-10.0), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal((w_seat * 0.96, 0.048, 0.42, 1.0))
        )
        bmesh.ops.create_cube(bm_rb, size=1.0, matrix=m_rb)
        bmesh.ops.bevel(bm_rb, geom=list(bm_rb.edges), offset=0.014, segments=2, affect="EDGES", clamp_overlap=True)
        _finalize_bm(bm_rb, f"{name}_Respaldo_{k+1}", smat, col, smooth=True)


def _build_app_flight_strip_cabinet(
    col: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    y_back: float,
    z_floor: float,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Casillero de fichas de vuelo 4×8 de Sala APP (fiel a VID02_01m01s28)."""
    w = x1 - x0
    d = 0.38
    h = 1.66
    y_front = y_back - d
    t = 0.022
    m_cab = mats["int_casillero_blanco"]
    m_drw = mats["int_gaveta_gris_osc"]
    m_hd = mats["int_inox"]

    # Base / zócalo + marco perimetral + respaldo
    _box(col, f"{name}_Base", x0, x1, y_front, y_back, z_floor, z_floor + 0.09, m_cab)
    _box(col, f"{name}_Fondo", x0, x1, y_back - 0.02, y_back, z_floor + 0.09, z_floor + h, m_cab)
    _box(col, f"{name}_Tapa", x0, x1, y_front, y_back, z_floor + h - t, z_floor + h, m_cab)
    cols = 4
    rows = 8
    z_inner0 = z_floor + 0.09
    z_inner1 = z_floor + h - t
    cw = (w - (cols + 1) * t) / cols
    rh = (z_inner1 - z_inner0 - (rows - 1) * t) / rows

    for c in range(cols + 1):
        px = x0 + c * (cw + t)
        _box(col, f"{name}_DivV_{c}", px, px + t, y_front, y_back - 0.02, z_inner0, z_inner1, m_cab)
    for r in range(rows - 1):
        pz = z_inner0 + (r + 1) * rh + r * t
        _box(col, f"{name}_DivH_{r}", x0 + t, x1 - t, y_front, y_back - 0.02, pz, pz + t, m_cab)

    # Ocupación fiel a VID02_01m01s28 (row 0 = arriba, row 7 = abajo)
    occ = [
        [1, 1, 1, 1],
        [0, 1, 0, 1],
        [0, 0, 0, 1],
        [1, 1, 1, 0],
        [1, 0, 0, 1],
        [0, 1, 0, 1],
        [0, 0, 0, 0],
        [0, 0, 0, 0],
    ]
    for r_top in range(rows):
        r_bot = rows - 1 - r_top
        pz0 = z_inner0 + r_bot * (rh + t) + 0.006
        pz1 = pz0 + rh - 0.012
        for c in range(cols):
            if occ[r_top][c] == 1:
                px0 = x0 + t + c * (cw + t) + 0.005
                px1 = px0 + cw - 0.010
                _box(col, f"{name}_Gav_{r_top}_{c}", px0, px1, y_front - 0.008, y_front + 0.028, pz0, pz1, m_drw)
                mx = 0.5 * (px0 + px1)
                mz = 0.5 * (pz0 + pz1)
                _box(col, f"{name}_GavH_{r_top}_{c}", mx - 0.055, mx + 0.055, y_front - 0.022, y_front - 0.008, mz - 0.007, mz + 0.007, m_hd)
                _cyl(col, f"{name}_GavL_{r_top}_{c}", mx, y_front - 0.010, pz1 - 0.032, pz1 - 0.016, 0.009, m_hd, segs=10)

    # Gaveta suelta sobre el tope + marco caído en el piso + tubo azul inclinado cruzando el frente
    _box(col, f"{name}_Gav_Suelta", x0 + 0.44, x0 + 0.72, y_front + 0.04, y_front + 0.30, z_floor + h, z_floor + h + 0.16, m_drw)
    _box(col, f"{name}_Gav_Suelta_H", x0 + 0.53, x0 + 0.63, y_front + 0.026, y_front + 0.040, z_floor + h + 0.075, z_floor + h + 0.090, m_hd)
    _box(col, f"{name}_Marco_Caido", x1 + 0.05, x1 + 0.38, y_front - 0.04, y_front + 0.02, z_floor, z_floor + 0.58, mats["int_banca_turquesa"])
    bm_p = bmesh.new()
    _add_cyl_bm(bm_p, Vector((x0 + 0.18, y_front - 0.09, z_floor + 0.02)), Vector((x0 + 0.78, y_front - 0.06, z_floor + 0.62)), 0.016, segs=8)
    _add_cyl_bm(bm_p, Vector((x0 + 0.78, y_front - 0.06, z_floor + 0.62)), Vector((x1 + 0.24, y_front - 0.05, z_floor + 1.18)), 0.016, segs=8)
    _finalize_bm(bm_p, f"{name}_Tubo_Azul", mats["int_tuberia_azul"], col, smooth=True)


# =============================================================================
# CONSTRUCCIÓN DE LAS 7 ZONAS INTERIORES
# =============================================================================
def build_interior_fachada_360(mats: dict[str, bpy.types.Material]) -> None:
    col = _make_col(COL_NAME_INT)

    m_tpb = mats["int_terrazzo_pb"]
    m_tpa = mats["int_terrazzo_pa"]
    m_cp2 = mats["int_ceramica_p2_ocre"]
    m_capp = mats["int_ceramica_app_blanca"]
    m_cork = mats["int_corcho_app_real"]
    m_peel = mats["int_yeso_descascarado"]
    m_wh = mats["int_pared_blanca"]
    m_ceil = mats["int_techo_blanco"]
    m_zg = mats["int_zocalo_gris"]
    m_rn = mats["int_rodapie_negro"]
    m_bl_pb = mats["int_azul_liso_pb"]
    m_ent_pb = mats["int_entrecalle_pb"]
    m_d_dk = mats["int_puerta_gris_oscuro"]
    m_d_lt = mats["int_puerta_gris_claro"]
    m_d_wh = mats["int_puerta_blanca"]
    m_d_wd = mats["int_puerta_madera_osc"]
    m_d_mb = mats["int_puerta_marmol"]
    m_red_m = mats.get("rojo_oxido_metal", mats["int_tuberia_roja"])
    m_metal = mats["int_metal_oscuro"]
    m_inox = mats["int_inox"]
    m_tub_w = mats["int_tuberia_blanca"]
    m_tub_r = mats["int_tuberia_roja"]
    m_yel = mats["int_cinta_amarilla_esc"]
    m_rust = mats["int_hierro_oxidado_techo"]

    # -------------------------------------------------------------------------
    # INT-1: HALL AZUL PB & PORTAL VANO 0 (P01..P03, P14, P15)
    # X ∈ [-5.84, 3.40], Y ∈ [0.00, 4.10], Z = 0.00..4.30 m
    # -------------------------------------------------------------------------
    m_blue_stucco = mats.get("azul_fachada", m_bl_pb)
    _box(col, "Int1_HallPB_Piso_Terrazzo", -5.84, 3.40, 0.00, 4.10, -0.04, 0.006, m_tpb, tile_size=1.70)
    _box(col, "Int1_HallPB_Techo", -5.84, -0.02, 0.55, 4.10, 4.26, 4.38, m_ceil)
    # Muro Norte interior (Y = 4.10, estuco azul real + rodapié de terrazo gris + 2 entrecalles)
    _box(col, "Int1_HallPB_Muro_Norte", -5.84, 0.00, 4.02, 4.16, 0.00, 4.30, m_blue_stucco)
    _box(col, "Int1_HallPB_Rodapie_N", -5.84, 0.00, 3.99, 4.02, 0.00, 0.09, m_tpb, tile_size=1.70)
    for ze in (1.40, 2.85):
        _box(col, f"Int1_HallPB_Entrecalle_N_{ze:.2f}", -5.84, 0.00, 4.006, 4.022, ze - 0.016, ze + 0.016, m_ent_pb)
    # Muro Oeste interior (X = -5.84..-5.74, Y ∈ [2.25, 4.10]) con puerta ciega/nicho azul liso + hoja de aviso en esquina gris (P15)
    _box(col, "Int1_HallPB_Muro_Oeste", -5.84, -5.74, 2.25, 4.10, 0.00, 4.30, m_blue_stucco)
    _box(col, "Int1_HallPB_Nicho_Azul_Liso", -5.745, -5.725, 2.45, 3.50, 0.00, 2.25, m_bl_pb)
    _box(col, "Int1_HallPB_Rodapie_O", -5.74, -5.71, 2.25, 4.02, 0.00, 0.09, m_tpb, tile_size=1.70)
    for ze in (1.40, 2.85):
        _box(col, f"Int1_HallPB_Ent_O_{ze:.2f}", -5.742, -5.726, 2.25, 4.02, ze - 0.016, ze + 0.016, m_ent_pb)
    _box(col, "Int1_HallPB_Hoja_Aviso_Blanca", -5.736, -5.728, 2.02, 2.22, 1.56, 1.84, m_d_wh)
    # Muro Este con portal abierto hacia Vano 0 (Y ∈ [0.52, 3.57], Z ∈ [0.00, 2.65])
    _box(col, "Int1_HallPB_Muro_E_Sup", -0.14, 0.00, 0.00, 4.10, 2.65, 4.30, m_blue_stucco)
    _box(col, "Int1_HallPB_Muro_E_Sur", -0.14, 0.00, 0.00, 0.52, 0.00, 2.65, m_blue_stucco)
    _box(col, "Int1_HallPB_Muro_E_Norte", -0.14, 0.00, 3.57, 4.10, 0.00, 2.65, m_blue_stucco)
    for ze in (1.40, 2.85):
        if ze < 2.65:
            _box(col, f"Int1_HallPB_Ent_E_S_{ze:.2f}", -0.154, -0.138, 0.00, 0.52, ze - 0.016, ze + 0.016, m_ent_pb)
            _box(col, f"Int1_HallPB_Ent_E_N_{ze:.2f}", -0.154, -0.138, 3.57, 4.10, ze - 0.016, ze + 0.016, m_ent_pb)
        else:
            _box(col, f"Int1_HallPB_Ent_E_T_{ze:.2f}", -0.154, -0.138, 0.00, 4.10, ze - 0.016, ze + 0.016, m_ent_pb)
    # Rodapié interior terrazo gris muro Este
    _box(col, "Int1_HallPB_Rodapie_E_N", -0.16, -0.14, 3.57, 4.10, 0.00, 0.09, m_tpb, tile_size=1.70)
    _box(col, "Int1_HallPB_Rodapie_E_S", -0.16, -0.14, 0.00, 0.52, 0.00, 0.09, m_tpb, tile_size=1.70)
    # Tuberías de techo en Hall PB a lo largo de muro Norte (Y=3.82..3.98, 2 blancas + 1 roja, 2 cajas empalme NO + varillas, P14/P15)
    _box(col, "Int1_HallPB_Caja_Empalme_1", -5.74, -5.56, 3.84, 4.02, 3.22, 3.48, m_d_lt)
    _box(col, "Int1_HallPB_Caja_Empalme_2", -5.74, -5.56, 3.84, 4.02, 2.98, 3.16, m_d_lt)
    bm_p1 = bmesh.new()
    _add_cyl_bm(bm_p1, Vector((-5.60, 3.96, 4.18)), Vector((-0.14, 3.96, 4.18)), 0.026, segs=8)
    _add_cyl_bm(bm_p1, Vector((-5.60, 3.88, 4.18)), Vector((-0.14, 3.88, 4.18)), 0.024, segs=8)
    _add_cyl_bm(bm_p1, Vector((-5.60, 3.96, 3.48)), Vector((-5.60, 3.96, 4.18)), 0.026, segs=8)
    _add_cyl_bm(bm_p1, Vector((-5.60, 3.88, 3.16)), Vector((-5.60, 3.88, 4.18)), 0.024, segs=8)
    for hx_t in (-4.40, -3.00, -1.60):
        _add_cyl_bm(bm_p1, Vector((hx_t, 3.90, 4.06)), Vector((hx_t, 3.90, 4.26)), 0.006, segs=6)
    _finalize_bm(bm_p1, "Int1_HallPB_Conduit_Blanco", m_tub_w, col, smooth=True)
    bm_p1r = bmesh.new()
    _add_cyl_bm(bm_p1r, Vector((-5.60, 3.80, 4.12)), Vector((-0.14, 3.80, 4.12)), 0.026, segs=8)
    _add_cyl_bm(bm_p1r, Vector((-5.60, 3.80, 3.35)), Vector((-5.60, 3.80, 4.12)), 0.026, segs=8)
    _finalize_bm(bm_p1r, "Int1_HallPB_Conduit_Rojo", m_tub_r, col, smooth=True)
    _build_round_downlight(col, "Int1_HallPB_Luminaria", -2.60, 2.25, 4.26, mats, radius=0.16, energy=85.0)
    # Rebote de luz día desde el portal exterior y el pasaje (fiel a P01/P14/P15)
    _area_light(col, "Int1_HallPB_Luz_Portal", (-0.35, 2.05, 1.75), energy=115.0, sx=2.4, sy=2.0, color=(0.86, 0.94, 1.0), rot_deg=(0.0, -90.0, 0.0))
    _area_light(col, "Int1_Pasaje_Luz_Bounce", (1.50, 2.05, 2.50), energy=95.0, sx=2.2, sy=2.0, color=(0.90, 0.95, 1.0), rot_deg=(0.0, 25.0, 0.0))
    # Señal verde de evacuación en muro Este del pasaje sobre entrecalle 1.40 m (mirando -X, fiel a P15)
    _uv_quad(
        col, "Int1_HallPB_Senal_Evac",
        (Vector((3.392, 2.20, 1.58)), Vector((3.392, 1.75, 1.58)),
         Vector((3.392, 1.75, 1.82)), Vector((3.392, 2.20, 1.82))),
        mats["tex_evacuacion_pb"],
    )

    # -------------------------------------------------------------------------
    # INT-2: TORRE ESCALERA CURVA PRINCIPAL EN U + TABLEROS (P07..P19)
    # cx=-3.09, cy=-1.80, R_in=2.75 m, Tramo 1 (E) Z=0->2.25, Descanso Z=2.25, Tramo 2 (O) Z=2.25->4.45
    # -------------------------------------------------------------------------
    cx, cy, r_in = -3.09, -1.80, 2.75
    m_esc_claro = mats["int_terrazzo_esc_claro"]

    def _tower_x_bounds(y_val: float, r_safe: float = 2.735) -> tuple[float, float]:
        dy = max(0.0, cy - y_val)
        if dy >= r_safe:
            return (cx, cx)
        dx = math.sqrt(r_safe * r_safe - dy * dy)
        return (cx - dx, cx + dx)

    def _sloped_wall(name: str, x0: float, x1: float, y0: float, z0b: float, z0t: float, y1: float, z1b: float, z1t: float, mat: bpy.types.Material) -> None:
        bm_w = bmesh.new()
        vs = [
            bm_w.verts.new((x0, y0, z0b)), bm_w.verts.new((x0, y1, z1b)),
            bm_w.verts.new((x0, y1, z1t)), bm_w.verts.new((x0, y0, z0t)),
            bm_w.verts.new((x1, y0, z0b)), bm_w.verts.new((x1, y1, z1b)),
            bm_w.verts.new((x1, y1, z1t)), bm_w.verts.new((x1, y0, z0t)),
        ]
        for fi in ((0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
            bm_w.faces.new([vs[i] for i in fi])
        _finalize_bm(bm_w, name, mat, col, smooth=False)

    # Piso semicircular PB bajo la escalera curva (extendido hasta Y = 0.56)
    pts_pb = [(-5.84, 0.56), (-5.84, -1.80)]
    for i in range(1, 29):
        a = math.radians(180.0 + 180.0 * (i / 28.0))
        pts_pb.append((cx + 2.748 * math.cos(a), cy + 2.748 * math.sin(a)))
    pts_pb.extend([(-0.34, -1.80), (-0.34, 0.56)])
    _extruded_poly(col, "Int2_Torre_Piso_PB_Terrazzo", pts_pb, -0.04, 0.005, m_tpb, m_tpb, tile_size=1.70)

    # Techo del atrio de la torre (Z = 8.86 m) + frentón vertical hasta techo del Vestíbulo PA (Z = 8.06, P19)
    pts_top = [(-5.84, 0.56), (-5.84, -1.80)]
    for i in range(1, 29):
        a = math.radians(180.0 + 180.0 * (i / 28.0))
        pts_top.append((cx + 2.748 * math.cos(a), cy + 2.748 * math.sin(a)))
    pts_top.extend([(-0.34, -1.80), (-0.34, 0.56)])
    _extruded_poly(col, "Int2_Torre_Techo_Atrio", pts_top, 8.86, 8.94, m_ceil, m_ceil)
    _box(col, "Int2_Frenton_Techo_Atrio", -5.84, -0.34, 0.54, 0.58, 8.06, 8.88, m_wh)

    # Muro Oeste divisor interior (deja libre paso hacia Pasillo Principal PA en Y ∈ [2.25, 4.55])
    _box(col, "Int2_Torre_Muro_Oeste_PB", -5.92, -5.80, -1.80, 4.10, 0.00, 2.24, mats["int_gris_tablero"])
    _box(col, "Int2_Torre_Muro_Oeste_PB_Sup", -5.92, -5.80, -1.80, 4.10, 2.24, 4.30, m_wh)
    _box(col, "Int2_Torre_Muro_Oeste_Sup_Atrio", -5.92, -5.80, -1.80, 0.55, 4.30, 8.86, m_wh)
    _box(col, "Int2_Torre_Muro_Oeste_Sup_Vest", -5.92, -5.80, 0.55, 2.25, 4.30, 8.08, m_wh)

    # Zócalo gris inclinado en pared Oeste junto a Tramo 2 con pico nítido en Y = 0.55 (P18/P19) + 2 cuadros pequeños
    _sloped_wall("Int2_Torre_Zocalo_Inclinado_O", -5.798, -5.775, -2.75, 2.25, 3.45, 0.55, 4.45, 6.12, m_zg)
    _sloped_wall("Int2_Torre_Zocalo_Retorno_O", -5.798, -5.775, 0.55, 4.45, 6.12, 2.25, 4.45, 5.65, m_zg)
    _box(col, "Int2_Cuadro_Oeste_1", -5.796, -5.780, 1.15, 1.44, 6.02, 6.42, m_d_lt)
    _box(col, "Int2_Cuadro_Oeste_2", -5.796, -5.780, 1.54, 1.84, 6.06, 6.46, m_d_wh)

    # Zócalo gris inclinado en flanco Este junto a Tramo 1 (entre ventanas, sin tapar LatDerA/B, P07)
    _sloped_wall("Int2_Torre_Zocalo_Inclinado_E", -0.352, -0.338, 0.55, 0.00, 1.25, -0.16, 0.48, 1.72, m_zg)
    _box(col, "Int2_Torre_Zocalo_Pil_ECentro", -0.352, -0.338, -0.96, -0.82, 0.90, 2.24, m_zg)
    _box(col, "Int2_Torre_Zocalo_Pil_EFrente", -0.352, -0.338, -1.80, -1.62, 1.50, 2.82, m_zg)

    # Cajón saliente gris de tableros eléctricos extendido hasta la pared curva (P08/P12/P13)
    _box(col, "Int2_Tableros_Zocalo_Marco", -5.80, -5.66, -2.18, 0.92, 0.00, 2.24, mats["int_gris_tablero"])
    _box(col, "Int2_Tableros_Junta_V", -5.662, -5.656, -1.585, -1.575, 0.00, 2.24, m_zg)
    for idx_tb, (ty0, ty1, tz0, tz1) in enumerate((
        (-1.45, -0.78, 0.55, 1.48),
        (-0.68, -0.04, 0.72, 1.78),
        (0.06, 0.76, 0.90, 2.08),
    ), start=1):
        _box(col, f"Int2_Tablero_Marco_{idx_tb}", -5.66, -5.61, ty0, ty1, tz0, tz1, mats["int_gris_panel_tab"], bevel=0.005)
        _box(col, f"Int2_Tablero_Puerta_{idx_tb}", -5.62, -5.58, ty0 + 0.11, ty1 - 0.11, tz0 + 0.13, tz1 - 0.13, m_metal, bevel=0.004)
        _box(col, f"Int2_Tablero_Manilla_{idx_tb}", -5.58, -5.565, ty1 - 0.155, ty1 - 0.132, 0.5 * (tz0 + tz1) - 0.025, 0.5 * (tz0 + tz1) + 0.025, m_inox)
        ym = 0.5 * (ty0 + ty1)
        zm = 0.5 * (tz0 + tz1) + 0.06
        _uv_quad(
            col, f"Int2_Tablero_Aviso_{idx_tb}",
            (Vector((-5.576, ym - 0.11, zm - 0.11)), Vector((-5.576, ym + 0.11, zm - 0.11)),
             Vector((-5.576, ym + 0.11, zm + 0.11)), Vector((-5.576, ym - 0.11, zm + 0.11))),
            mats["tex_aviso_voltaje"],
        )
    # Puerta metálica gris + 2 paneles verticales estrechos + aviso blanco A4 (P12)
    _box(col, "Int2_Puerta_Registro_Gris", -5.80, -5.75, 1.10, 1.65, 0.45, 1.62, mats["int_gris_panel_tab"], bevel=0.005)
    _box(col, "Int2_Panel_Acceso_Inf", -5.80, -5.75, 1.92, 2.24, 0.15, 0.92, mats["int_gris_panel_tab"], bevel=0.004)
    _box(col, "Int2_Panel_Acceso_Sup", -5.80, -5.75, 1.92, 2.24, 1.00, 1.88, mats["int_gris_panel_tab"], bevel=0.004)
    _uv_quad(
        col, "Int2_Tableros_Aviso_A4",
        (Vector((-5.744, 2.04, 1.74)), Vector((-5.744, 2.22, 1.74)),
         Vector((-5.744, 2.22, 2.02)), Vector((-5.744, 2.04, 2.02))),
        mats["tex_aviso_limpieza"],
    )
    # 2 conduits blancos + cajita interruptor negra + pequeño hueco registro oscuro alto en pared Oeste (P08/P12)
    bm_tc = bmesh.new()
    for py_c in (0.62, 0.72):
        _add_cyl_bm(bm_tc, Vector((-5.75, py_c, 2.08)), Vector((-5.75, py_c, 4.18)), 0.022, segs=8)
    _finalize_bm(bm_tc, "Int2_Tableros_Conduits", m_tub_w, col, smooth=True)
    _box(col, "Int2_Tableros_Cajita_Negra", -5.80, -5.74, 0.42, 0.50, 2.42, 2.52, m_metal)
    _box(col, "Int2_MuroO_Registro_Alto", -5.802, -5.785, 1.42, 1.52, 3.40, 3.52, m_metal)

    # Tramo 1 (Este): 12 huellas / 13 contrahuellas monolíticas con losa inclinada blanca integrada (CERO solapes/Z-fighting)
    bm_s1 = bmesh.new()
    bm_y1 = bmesh.new()
    n_treads = 12
    dz1 = 2.25 / 13.0
    dy_t = 3.30 / n_treads
    for k in range(n_treads):
        y_a = 0.55 - k * dy_t
        y_b = 0.55 - (k + 1) * dy_t
        z_t = (k + 1) * dz1
        z_s_a = max(0.0, (k / n_treads) * 2.06 - 0.16)
        z_s_b = max(0.0, ((k + 1) / n_treads) * 2.06 - 0.16)
        _, x_hi = _tower_x_bounds(y_b)
        sx0, sx1 = -2.55, min(-0.345, x_hi)
        v_0 = bm_s1.verts.new((sx0, y_a, z_s_a))
        v_1 = bm_s1.verts.new((sx0, y_a, z_t))
        v_2 = bm_s1.verts.new((sx0, y_b, z_t))
        v_3 = bm_s1.verts.new((sx0, y_b, z_s_b))
        v_4 = bm_s1.verts.new((sx1, y_a, z_s_a))
        v_5 = bm_s1.verts.new((sx1, y_a, z_t))
        v_6 = bm_s1.verts.new((sx1, y_b, z_t))
        v_7 = bm_s1.verts.new((sx1, y_b, z_s_b))
        f_riser = bm_s1.faces.new((v_0, v_4, v_5, v_1))   # +Y contra-huella (terrazzo)
        f_tread = bm_s1.faces.new((v_1, v_5, v_6, v_2))   # +Z huella (terrazzo)
        f_back = bm_s1.faces.new((v_2, v_6, v_7, v_3))    # -Y oculta (blanco)
        f_sof = bm_s1.faces.new((v_3, v_7, v_4, v_0))     # -Z sofito inclinado (blanco liso)
        f_l = bm_s1.faces.new((v_0, v_1, v_2, v_3))       # -X costado (blanco)
        f_r = bm_s1.faces.new((v_4, v_7, v_6, v_5))       # +X costado (blanco)
        for _f in (f_riser, f_tread):
            _f.material_index = 0
        for _f in (f_back, f_sof, f_l, f_r):
            _f.material_index = 1
        if k <= 5:
            strip_x0 = sx0 + 0.16
            strip_x1 = sx1 - 0.16
            if strip_x1 > strip_x0 + 0.2:
                bmesh.ops.create_cube(
                    bm_y1, size=1.0,
                    matrix=Matrix.Translation((0.5 * (strip_x0 + strip_x1), y_a - 0.045, z_t + 0.003))
                    @ Matrix.Diagonal((strip_x1 - strip_x0, 0.038, 0.006, 1.0)),
                )
    _finalize_bm(bm_s1, "Int2_Escalera_Tramo1", (m_esc_claro, m_wh), col, smooth=False, tile_size=1.2)
    _finalize_bm(bm_y1, "Int2_Escalera_Tramo1_Cinta", m_yel, col, smooth=False)

    # Cierre bajo Norte + estructura alcoba P10/P11 100% BAJO el sofito blanco (pilar + 2 vigas, cero penetración)
    _box(col, "Int2_Cierre_Bajo_Tramo1_N", -2.48, -0.345, 0.45, 0.55, 0.00, 0.18, m_wh)
    _box(col, "Int2_Tramo1_Encuentro_Desc", -2.50, -0.52, -2.76, -2.73, 1.90, 2.08, m_wh)
    _box(col, "Int2_Pilar_Tramo1_PB", -2.52, -2.18, -1.16, -0.86, 0.00, 0.90, m_wh)
    _box(col, "Int2_Viga_Tramo1_1", -2.18, -0.345, -1.16, -0.92, 0.62, 0.88, m_wh)
    _box(col, "Int2_Viga_Tramo1_2", -2.52, -0.345, -2.18, -1.92, 1.24, 1.54, m_wh)

    # Descanso semicircular intermedio Z = 2.06..2.25 con ESCOTE SEMICIRCULAR central del ojo U (P07/P08/P16)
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
        pts_desc.append((cx + r_u_in * math.cos(a), -2.75 + r_u_in * math.sin(a)))
    _extruded_poly(col, "Int2_Escalera_Descanso_Curvo", pts_desc, 2.06, 2.25, m_esc_claro, m_wh, tile_size=1.4)

    # Parapeto curvo semicircular continuo en U (faldón blanco liso inferior + núcleo curvo en descanso P16/P17)
    bm_pu = bmesh.new()
    segs_u = 16
    u_in_b, u_out_b, u_in_t, u_out_t = [], [], [], []
    for i in range(segs_u + 1):
        a = math.radians(180.0 + 180.0 * (i / segs_u))
        ca, sa = math.cos(a), math.sin(a)
        u_in_b.append(bm_pu.verts.new((cx + r_u_in * ca, -2.75 + r_u_in * sa, 2.062)))
        u_out_b.append(bm_pu.verts.new((cx + r_u_out * ca, -2.75 + r_u_out * sa, 2.062)))
        u_in_t.append(bm_pu.verts.new((cx + r_u_in * ca, -2.75 + r_u_in * sa, 3.12)))
        u_out_t.append(bm_pu.verts.new((cx + r_u_out * ca, -2.75 + r_u_out * sa, 3.12)))
    for i in range(segs_u):
        bm_pu.faces.new((u_out_b[i], u_out_b[i + 1], u_out_t[i + 1], u_out_t[i]))
        bm_pu.faces.new((u_in_b[i + 1], u_in_b[i], u_in_t[i], u_in_t[i + 1]))
        bm_pu.faces.new((u_in_t[i], u_out_t[i], u_out_t[i + 1], u_in_t[i + 1]))
        bm_pu.faces.new((u_out_b[i], u_in_b[i], u_in_b[i + 1], u_out_b[i + 1]))
    bm_pu.faces.new((u_in_b[0], u_out_b[0], u_out_t[0], u_in_t[0]))
    bm_pu.faces.new((u_out_b[-1], u_in_b[-1], u_in_t[-1], u_out_t[-1]))
    _finalize_bm(bm_pu, "Int2_Parapeto_Curvo_U", m_wh, col, smooth=True)

    # Tramo 2 (Oeste): 12 huellas / 13 contrahuellas monolíticas con losa inclinada blanca integrada (Y: -2.75 -> +0.55, Z: 2.25 -> 4.45)
    bm_s2 = bmesh.new()
    bm_y2 = bmesh.new()
    dz2 = 2.20 / 13.0
    for k in range(n_treads):
        y_a = -2.75 + k * dy_t
        y_b = -2.75 + (k + 1) * dy_t
        z_t = 2.25 + (k + 1) * dz2
        z_s_a = 2.06 + (k / n_treads) * 2.04
        z_s_b = 2.06 + ((k + 1) / n_treads) * 2.04
        x_lo, _ = _tower_x_bounds(y_a)
        sx0, sx1 = max(-5.795, x_lo), -3.63
        v_0 = bm_s2.verts.new((sx0, y_a, z_s_a))
        v_1 = bm_s2.verts.new((sx0, y_a, z_t))
        v_2 = bm_s2.verts.new((sx0, y_b, z_t))
        v_3 = bm_s2.verts.new((sx0, y_b, z_s_b))
        v_4 = bm_s2.verts.new((sx1, y_a, z_s_a))
        v_5 = bm_s2.verts.new((sx1, y_a, z_t))
        v_6 = bm_s2.verts.new((sx1, y_b, z_t))
        v_7 = bm_s2.verts.new((sx1, y_b, z_s_b))
        f_riser = bm_s2.faces.new((v_0, v_1, v_5, v_4))   # -Y contra-huella (terrazzo)
        f_tread = bm_s2.faces.new((v_1, v_2, v_6, v_5))   # +Z huella (terrazzo)
        f_back = bm_s2.faces.new((v_2, v_3, v_7, v_6))    # +Y oculta (blanco)
        f_sof = bm_s2.faces.new((v_3, v_0, v_4, v_7))     # -Z sofito inclinado (blanco liso)
        f_l = bm_s2.faces.new((v_0, v_3, v_2, v_1))       # -X costado (blanco)
        f_r = bm_s2.faces.new((v_4, v_5, v_6, v_7))       # +X costado (blanco)
        for _f in (f_riser, f_tread):
            _f.material_index = 0
        for _f in (f_back, f_sof, f_l, f_r):
            _f.material_index = 1
        if k <= 5:
            strip_x0 = sx0 + 0.16
            strip_x1 = sx1 - 0.16
            if strip_x1 > strip_x0 + 0.2:
                bmesh.ops.create_cube(
                    bm_y2, size=1.0,
                    matrix=Matrix.Translation((0.5 * (strip_x0 + strip_x1), y_a + 0.045, z_t + 0.003))
                    @ Matrix.Diagonal((strip_x1 - strip_x0, 0.038, 0.006, 1.0)),
                )
    _finalize_bm(bm_s2, "Int2_Escalera_Tramo2", (m_esc_claro, m_wh), col, smooth=False, tile_size=1.2)
    _finalize_bm(bm_y2, "Int2_Escalera_Tramo2_Cinta", m_yel, col, smooth=False)

    # 3 costillas escalonadas monolíticas 100% BLANCAS enrasadas bajo el sofito inclinado de Tramo 2 (P07/P08/P12/P13)
    for idx_sf, (sy0, sy1, sz0, sz1) in enumerate((
        (-2.75, -1.92, 2.06, 2.24),
        (-1.92, -0.92, 2.57, 2.75),
        (-0.92, 0.12, 3.19, 3.37),
    ), start=1):
        xl_rib, _ = _tower_x_bounds(sy0)
        _box(col, f"Int2_Sofito_Tramo2_{idx_sf}", max(-5.795, xl_rib), -3.59, sy0, sy1, sz0, sz1, m_wh)

    # Parapetos inclinados macizos + Retorno PA horizontal completo + fascia blanca ocultando losa azul de PA_Espina_Central (40/41)
    _sloped_wall("Int2_Parapeto_Tramo1", -2.64, -2.50, 0.55, 0.00, 0.94, -2.75, 2.06, 3.12, m_wh)
    _sloped_wall("Int2_Parapeto_Tramo2", -3.68, -3.54, -2.75, 2.06, 3.12, 0.55, 4.10, 5.35, m_wh)
    _box(col, "Int2_Parapeto_Retorno_PA", -3.68, -0.34, 0.53, 0.68, 4.10, 5.35, m_wh)
    _box(col, "Int2_Fascia_Llegada_O", -5.80, -3.68, 0.52, 0.56, 4.10, 4.44, m_wh)
    _box(col, "Int2_Fascia_Llegada_Bot", -5.80, -0.34, 0.52, 2.25, 4.17, 4.205, m_wh)

    # Pasamanos negro completo: platina plana superior + tubo redondo elevado (+0.11 m) + postes cortos
    bm_hr = bmesh.new()

    def _add_hr_seg(p0: Vector, p1: Vector, plate_w: float = 0.16, post_step: float = 0.65) -> None:
        d = p1 - p0
        ln = d.length
        if ln < 1e-4:
            return
        mid = 0.5 * (p0 + p1)
        # Platina plana superior (alineada con eje del segmento)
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

    _add_hr_seg(Vector((-2.57, 0.55, 0.94)), Vector((-2.57, -2.75, 3.12)), post_step=0.68)
    _add_hr_seg(Vector((-3.61, -2.75, 3.12)), Vector((-3.61, 0.55, 5.35)), post_step=0.68)
    _add_hr_seg(Vector((-3.61, 0.615, 5.35)), Vector((-0.34, 0.615, 5.35)), post_step=0.68)
    # Giro curvo semicircular U en pasamanos (24 segmentos + codos esféricos en juntas, P16/P18)
    r_hr_u = 0.52
    segs_hr_u = 24
    for i in range(segs_hr_u):
        a0 = math.radians(180.0 + 180.0 * (i / segs_hr_u))
        a1 = math.radians(180.0 + 180.0 * ((i + 1) / segs_hr_u))
        p0 = Vector((cx + r_hr_u * math.cos(a0), -2.75 + r_hr_u * math.sin(a0), 3.12))
        p1 = Vector((cx + r_hr_u * math.cos(a1), -2.75 + r_hr_u * math.sin(a1), 3.12))
        _add_hr_seg(p0, p1, plate_w=0.15, post_step=0.0)
        bmesh.ops.create_uvsphere(bm_hr, u_segments=8, v_segments=6, radius=0.022, matrix=Matrix.Translation(p0 + Vector((0.0, 0.0, 0.11))))
        if i in (0, 6, 12, 18, segs_hr_u - 1):
            _add_cyl_bm(bm_hr, p0 + Vector((0.0, 0.0, 0.012)), p0 + Vector((0.0, 0.0, 0.11)), 0.012, segs=8)
    _finalize_bm(bm_hr, "Int2_Escalera_Pasamanos", m_metal, col, smooth=True)

    # Aviso blanco A4 en pilastra interior Oeste del descanso (sobre línea gris, P17)
    _uv_quad(
        col, "Int2_Descanso_Aviso_Pilastra",
        (Vector((-5.20, -3.52, 3.50)), Vector((-4.98, -3.72, 3.50)),
         Vector((-4.98, -3.72, 3.80)), Vector((-5.20, -3.52, 3.80))),
        mats["tex_aviso_limpieza"],
    )

    # Cuadro IUAC centrado sobre la puerta doble blanca en muro Norte del Vestíbulo PA (P18/P19)
    _box(col, "Int2_Cuadro_IUAC_Marco", -5.38, -4.12, 4.49, 4.52, 6.72, 7.55, m_metal)
    _uv_quad(
        col, "Int2_Cuadro_IUAC_Grafica",
        (Vector((-5.35, 4.484, 6.75)), Vector((-4.15, 4.484, 6.75)),
         Vector((-4.15, 4.484, 7.52)), Vector((-5.35, 4.484, 7.52))),
        mats["tex_cuadro_iuac_esc"],
    )

    # 2 apliques redondos blancos con conduits en V + 2 lineales LED Vestíbulo PA + domo CCTV (P18/P19)
    _build_wall_bulkhead_sconce(col, "Int2_Aplique_01", (-5.78, -0.45, 6.75), (1.0, 0.0), mats, energy=22.0)
    _build_wall_bulkhead_sconce(col, "Int2_Aplique_02", (-0.38, -0.45, 6.75), (-1.0, 0.0), mats, energy=22.0)
    bm_cv = bmesh.new()
    _add_cyl_bm(bm_cv, Vector((-5.76, -0.45, 6.75)), Vector((-5.76, 0.25, 7.82)), 0.013, segs=6)
    _add_cyl_bm(bm_cv, Vector((-5.76, 0.25, 7.82)), Vector((-5.76, 0.55, 8.04)), 0.013, segs=6)
    _add_cyl_bm(bm_cv, Vector((-0.40, -0.45, 6.75)), Vector((-0.40, 0.25, 7.82)), 0.013, segs=6)
    _add_cyl_bm(bm_cv, Vector((-0.40, 0.25, 7.82)), Vector((-0.40, 0.55, 8.04)), 0.013, segs=6)
    _add_cyl_bm(bm_cv, Vector((-5.76, 0.55, 8.04)), Vector((-0.40, 0.55, 8.04)), 0.013, segs=6)
    _finalize_bm(bm_cv, "Int2_Conduits_Apliques_V", m_tub_w, col, smooth=True)
    _build_suspended_linear_led(col, "Int2_LED_Llegada_PA_1", -4.75, 1.80, 8.06, 0.42, "X", mats, energy=55.0)
    _build_suspended_linear_led(col, "Int2_LED_Llegada_PA_2", -4.75, 3.55, 8.06, 0.42, "X", mats, energy=55.0)
    _cyl(col, "Int2_Domo_CCTV", -4.75, 3.85, 7.96, 8.06, 0.065, m_d_wh, segs=12)

    # Luces de rebote cian suaves desde la torre vidriada hacia tableros, descanso y alcoba bajo Tramo 1 (P07/P10/P12)
    _area_light(col, "Int2_Luz_Tableros_Bounce", (-3.05, -0.50, 2.05), energy=155.0, sx=2.0, sy=1.6, color=(0.76, 0.94, 1.0), rot_deg=(0.0, -78.0, 0.0))
    _area_light(col, "Int2_Luz_BajoDescanso", (-3.05, -1.95, 1.92), energy=95.0, sx=2.2, sy=1.4, color=(0.76, 0.93, 1.0))
    _area_light(col, "Int2_Luz_Alcoba_P10", (-1.15, -1.15, 0.85), energy=65.0, sx=1.1, sy=0.9, color=(0.72, 0.94, 1.0), rot_deg=(0.0, 72.0, 0.0))

    # -------------------------------------------------------------------------
    # INT-3A: VESTÍBULO SUPERIOR PA (P20, P21)
    # X ∈ [-6.00, -0.282], Y ∈ [0.25, 4.60], Z = 4.45..8.10 m
    # -------------------------------------------------------------------------
    _box(col, "Int3A_Vestibulo_Piso", -6.00, -0.282, 0.55, 4.60, 4.38, 4.456, m_tpa, tile_size=1.80)
    _box(col, "Int3A_Vestibulo_Techo", -6.00, -0.282, 0.55, 4.60, 8.06, 8.14, m_ceil)
    # Paredes bicolores estrictamente al Oeste de PA_Espina_Este (-0.28..0.00): zócalo gris 4.45..5.95 + blanco arriba (P20)
    _box(col, "Int3A_MuroE_Antepecho_Win", -0.34, -0.282, 0.78, 3.18, 4.45, 4.78, m_zg)
    _box(col, "Int3A_MuroE_Dintel_Win", -0.34, -0.282, 0.78, 3.18, 6.32, 8.08, m_wh)
    _box(col, "Int3A_MuroE_Pilar_S", -0.34, -0.282, 0.00, 0.78, 4.45, 5.95, m_zg)
    _box(col, "Int3A_MuroE_Pilar_S_Sup", -0.34, -0.282, 0.00, 0.78, 5.95, 8.08, m_wh)
    _box(col, "Int3A_MuroE_Pilar_M", -0.34, -0.282, 3.18, 3.74, 4.45, 5.95, m_zg)
    _box(col, "Int3A_MuroE_Pilar_M_Sup", -0.34, -0.282, 3.18, 3.74, 5.95, 8.08, m_wh)
    _box(col, "Int3A_MuroE_Dintel_Pta", -0.34, -0.282, 3.74, 4.50, 6.40, 8.08, m_wh)
    _box(col, "Int3A_MuroE_Jamba_N", -0.34, -0.282, 4.50, 4.60, 4.45, 5.95, m_zg)
    _box(col, "Int3A_MuroE_Jamba_N_Sup", -0.34, -0.282, 4.50, 4.60, 5.95, 8.08, m_wh)
    # Derrames/molduras grises interiores alrededor del ventanal 3 paños y la puerta de terraza (sin azul interior, P20)
    _box(col, "Int3A_Win_Trim_B", -0.34, -0.22, 0.78, 3.18, 4.78, 4.825, m_d_lt)
    _box(col, "Int3A_Win_Trim_T", -0.34, -0.22, 0.78, 3.18, 6.275, 6.32, m_d_lt)
    _box(col, "Int3A_Win_Trim_S", -0.34, -0.22, 0.78, 0.825, 4.825, 6.275, m_d_lt)
    _box(col, "Int3A_Win_Trim_N", -0.34, -0.22, 3.135, 3.18, 4.825, 6.275, m_d_lt)
    _box(col, "Int3A_PtaTerr_Trim_S", -0.34, -0.22, 3.74, 3.788, 4.456, 6.40, m_d_lt)
    _box(col, "Int3A_PtaTerr_Trim_N", -0.34, -0.22, 4.452, 4.50, 4.456, 6.40, m_d_lt)
    _box(col, "Int3A_PtaTerr_Trim_T", -0.34, -0.22, 3.74, 4.50, 6.352, 6.40, m_d_lt)
    # Rodapié negro Vestíbulo
    _box(col, "Int3A_Rodapie_E_Win", -0.355, -0.34, 0.25, 3.74, 4.456, 4.536, m_rn)
    _box(col, "Int3A_Rodapie_E_N", -0.355, -0.34, 4.50, 4.60, 4.456, 4.536, m_rn)
    # Muro Norte interior del Vestíbulo (puerta doble blanca frente a Tramo 2 + puerta secundaria derecha, P18/P21)
    _box(col, "Int3A_MuroN_Gris", -6.00, -0.282, 4.52, 4.60, 4.45, 5.95, m_zg)
    _box(col, "Int3A_MuroN_Blanco", -6.00, -0.282, 4.52, 4.60, 5.95, 8.08, m_wh)
    _box(col, "Int3A_MuroN_Rodapie", -6.00, -0.282, 4.50, 4.52, 4.456, 4.536, m_rn)
    _build_closed_double_door(col, "Int3A_Puerta_Doble_Blanca", "Y", 4.52, -5.55, -3.95, 4.456, 6.55, -1.0, m_d_wh, m_d_lt, m_inox)
    _build_closed_door(col, "Int3A_Puerta_Sec_Derecha", "Y", 4.505, -3.40, -2.50, 4.456, 6.55, -1.0, m_d_lt, m_d_dk, m_inox)
    # Revestimiento gris interior de la puerta metálica de terraza (sin alterar exterior azul en Cam_33, P20)
    _box(col, "Int3A_Puerta_Terraza_CaraInt", -0.214, -0.206, 3.788, 4.452, 4.456, 6.352, m_d_lt)
    _box(col, "Int3A_Puerta_Terraza_Manilla_Int", -0.255, -0.214, 4.355, 4.395, 5.24, 5.29, m_inox)
    _build_suspended_linear_led(col, "Int3A_LED_01", -3.10, 2.55, 8.06, 0.42, "X", mats, energy=55.0)

    # -------------------------------------------------------------------------
    # INT-3B: PASILLO PRINCIPAL PA & REMATE OESTE / BAÑO (P22, VID04)
    # Pasillo Principal X ∈ [-21.80, -6.00], Remate Oeste X ∈ [-23.30, -21.80] (sin solapes coplanares)
    # -------------------------------------------------------------------------
    _box(col, "Int3B_Pasillo_Piso", -21.80, -6.00, 2.25, 4.55, 4.38, 4.456, m_tpa, tile_size=1.80)
    _box(col, "Int3B_Pasillo_Techo", -21.80, -6.00, 2.25, 4.55, 8.06, 8.14, m_ceil)
    # Muro Norte (X ∈ [-21.80, -6.00], Y = 4.55): zócalo gris 1.60 m + blanco + rodapié
    _box(col, "Int3B_MuroN_Gris", -21.80, -6.00, 4.53, 4.62, 4.45, 6.05, m_zg)
    _box(col, "Int3B_MuroN_Blanco", -21.80, -6.00, 4.53, 4.62, 6.05, 8.08, m_wh)
    _box(col, "Int3B_Rodapie_N", -21.80, -6.00, 4.51, 4.53, 4.456, 4.536, m_rn)
    # Muro Sur (X ∈ [-21.80, -6.00], Y = 2.25) con 4 vanos altos cuadrados rehundidos + puerta oscura cerrada Acceso A/B
    _box(col, "Int3B_MuroS_Gris", -21.80, -6.00, 2.17, 2.26, 4.45, 6.05, m_zg)
    _box(col, "Int3B_MuroS_Rodapie", -21.80, -6.00, 2.26, 2.28, 4.456, 4.536, m_rn)
    # Banda blanca muro Sur con 4 huecos altos (Z = 6.22..6.98)
    _box(col, "Int3B_MuroS_Blanco_Inf", -21.80, -6.00, 2.17, 2.26, 6.05, 6.22, m_wh)
    _box(col, "Int3B_MuroS_Blanco_Sup", -21.80, -6.00, 2.17, 2.26, 6.98, 8.08, m_wh)
    win_xs = [(-10.20, -9.20), (-12.70, -11.70), (-15.20, -14.20), (-17.70, -16.70)]
    cur_x = -6.00
    for idx_w, (wx0, wx1) in enumerate(win_xs, start=1):
        _box(col, f"Int3B_MuroS_Pilar_{idx_w}", wx1, cur_x, 2.17, 2.26, 6.22, 6.98, m_wh)
        # Nicho rehundido limpio (sin estuco azul; PA_Central_Trasero retrocedido a Y=1.96..2.04, fiel a P22)
        _box(col, f"Int3B_MuroS_VanoFondo_{idx_w}", wx0, wx1, 2.04, 2.10, 6.22, 6.98, m_wh)
        _box(col, f"Int3B_MuroS_VanoJ_L_{idx_w}", wx0 - 0.02, wx0 + 0.02, 2.04, 2.256, 6.22, 6.98, m_wh)
        _box(col, f"Int3B_MuroS_VanoJ_R_{idx_w}", wx1 - 0.02, wx1 + 0.02, 2.04, 2.256, 6.22, 6.98, m_wh)
        _box(col, f"Int3B_MuroS_VanoSill_{idx_w}", wx0, wx1, 2.04, 2.256, 6.20, 6.23, m_wh)
        _box(col, f"Int3B_MuroS_VanoHead_{idx_w}", wx0, wx1, 2.04, 2.256, 6.96, 6.99, m_wh)
        cur_x = wx0
    _box(col, "Int3B_MuroS_Pilar_Fin", -21.80, cur_x, 2.17, 2.26, 6.22, 6.98, m_wh)
    # Puerta oscura cerrada Acceso A/B en muro Sur
    _build_closed_door(col, "Int3B_Puerta_Acceso_AB", "Y", 2.26, -13.45, -12.45, 4.456, 6.55, 1.0, m_d_dk, m_metal, m_inox)
    # 4 puertas de registro gris enrasadas al muro + retrato + 2 carteleras en muro Norte (P22)
    for idx_g, gx0 in enumerate((-10.80, -11.95, -14.00, -14.95), start=1):
        _box(col, f"Int3B_Registro_Marco_{idx_g}", gx0, gx0 + 0.62, 4.518, 4.534, 5.55, 6.42, m_d_lt, bevel=0.002)
        _box(col, f"Int3B_Registro_Hoja_{idx_g}", gx0 + 0.03, gx0 + 0.59, 4.514, 4.524, 5.58, 6.39, m_zg, bevel=0.002)
    _uv_quad(
        col, "Int3B_Retrato_Institucional",
        (Vector((-13.12, 4.518, 5.86)), Vector((-12.78, 4.518, 5.86)),
         Vector((-12.78, 4.518, 6.32)), Vector((-13.12, 4.518, 6.32))),
        mats["tex_retrato_inst"],
    )
    # Cartelera INAC Núcleo Oriente + Cartelera Informativa IUAC (orden CCW normal -Y sin espejo)
    _box(col, "Int3B_Cartelera_INAC_Marco", -16.95, -15.65, 4.49, 4.53, 5.38, 6.66, m_d_wh)
    _uv_quad(
        col, "Int3B_Cartelera_INAC_Graf",
        (Vector((-16.90, 4.484, 5.43)), Vector((-15.70, 4.484, 5.43)),
         Vector((-15.70, 4.484, 6.61)), Vector((-16.90, 4.484, 6.61))),
        mats["tex_cartelera_inac"],
    )
    _box(col, "Int3B_Cartelera_IUAC_Marco", -18.55, -17.30, 4.49, 4.53, 5.48, 6.62, m_d_wh)
    _uv_quad(
        col, "Int3B_Cartelera_IUAC_Graf",
        (Vector((-18.50, 4.484, 5.53)), Vector((-17.35, 4.484, 5.53)),
         Vector((-17.35, 4.484, 6.57)), Vector((-18.50, 4.484, 6.57))),
        mats["tex_cartelera_iuac"],
    )
    # Conduit blanco central de techo + 5 luminarias LED lineales suspendidas (P22)
    bm_c3 = bmesh.new()
    _add_cyl_bm(bm_c3, Vector((-22.80, 3.40, 8.03)), Vector((-6.00, 3.40, 8.03)), 0.016, segs=8)
    _finalize_bm(bm_c3, "Int3B_Conduit_Techo", m_tub_w, col, smooth=True)
    for idx_l, lx in enumerate((-7.80, -11.10, -14.40, -17.70, -21.00), start=1):
        _build_suspended_linear_led(col, f"Int3B_LED_{idx_l:02d}", lx, 3.40, 8.06, 0.45, "X", mats, energy=34.0)

    # Remate Oeste & Baño (X ∈ [-23.30, -21.80], Y ∈ [0.60, 6.20], unión exacta con Pasillo sin solape coplanar)
    _box(col, "Int3B_Remate_Piso", -23.30, -21.80, 0.60, 6.20, 4.38, 4.456, m_tpa, tile_size=1.80)
    _box(col, "Int3B_Remate_Techo", -23.30, -21.80, 0.60, 6.20, 8.06, 8.14, m_ceil)
    _box(col, "Int3B_Remate_Muro_O_Gris", -23.30, -23.22, 0.60, 6.20, 4.45, 6.05, m_zg)
    _box(col, "Int3B_Remate_Muro_O_Blanco", -23.30, -23.22, 0.60, 6.20, 6.05, 8.08, m_wh)
    _box(col, "Int3B_Remate_Rodapie_O", -23.22, -23.20, 0.60, 6.20, 4.456, 4.536, m_rn)
    _box(col, "Int3B_Remate_Muro_S_Gris", -23.30, -21.80, 0.56, 0.64, 4.45, 6.05, m_zg)
    _box(col, "Int3B_Remate_Muro_S_Blanco", -23.30, -21.80, 0.56, 0.64, 6.05, 8.08, m_wh)
    _box(col, "Int3B_Remate_Rodapie_S", -23.30, -21.80, 0.64, 0.66, 4.456, 4.536, m_rn)
    _box(col, "Int3B_Remate_Muro_E_Gris", -21.82, -21.74, 4.55, 6.20, 4.45, 6.05, m_zg)
    _box(col, "Int3B_Remate_Muro_E_Blanco", -21.82, -21.74, 4.55, 6.20, 6.05, 8.08, m_wh)
    _box(col, "Int3B_Remate_Rodapie_E", -21.84, -21.82, 4.55, 6.20, 4.456, 4.536, m_rn)
    _box(col, "Int3B_Remate_Muro_ES_Gris", -21.82, -21.74, 0.60, 2.17, 4.45, 6.05, m_zg)
    _box(col, "Int3B_Remate_Muro_ES_Blanco", -21.82, -21.74, 0.60, 2.17, 6.05, 8.08, m_wh)
    _box(col, "Int3B_Remate_Rodapie_ES", -21.84, -21.82, 0.60, 2.17, 4.456, 4.536, m_rn)
    _build_suspended_linear_led(col, "Int3B_Remate_LED", -22.55, 2.80, 8.06, 0.40, "Y", mats, energy=48.0)
    _area_light(col, "Int3B_Remate_Sol_Bounce", (-22.55, 4.40, 6.40), energy=75.0, sx=1.2, sy=1.4, color=(1.0, 0.94, 0.82), rot_deg=(35.0, 0.0, 0.0))
    # Puerta cerrada BAÑO en pared Sur del remate Oeste con rejilla inferior y derrame de celosía (VID04_00m00s61)
    _build_closed_door(col, "Int3B_Puerta_Bano", "Y", 0.65, -23.05, -22.10, 4.456, 6.50, 1.0, m_d_lt, m_d_dk, m_inox)
    _box(col, "Int3B_Puerta_Bano_Rejilla_Baja", -22.92, -22.24, 0.674, 0.686, 4.66, 4.78, m_metal)
    _uv_quad(
        col, "Int3B_Cartel_Bano",
        (Vector((-22.42, 0.684, 5.82)), Vector((-22.74, 0.684, 5.82)),
         Vector((-22.74, 0.684, 6.22)), Vector((-22.42, 0.684, 6.22))),
        mats["tex_aviso_bano_pa"],
    )
    # Celosía oscura de 6 lamas con derrame rehundido de 0.14 m sobre puerta Baño
    _box(col, "Int3B_Bano_Celosia_Derr_L", -23.12, -23.05, 0.56, 0.70, 6.60, 7.14, m_wh)
    _box(col, "Int3B_Bano_Celosia_Derr_R", -22.10, -22.03, 0.56, 0.70, 6.60, 7.14, m_wh)
    _box(col, "Int3B_Bano_Celosia_Derr_B", -23.12, -22.03, 0.56, 0.70, 6.57, 6.62, m_wh)
    _box(col, "Int3B_Bano_Celosia_Derr_T", -23.12, -22.03, 0.56, 0.70, 7.12, 7.17, m_wh)
    _box(col, "Int3B_Bano_Celosia_Marco", -23.08, -22.07, 0.58, 0.64, 6.62, 7.12, m_metal)
    for k in range(6):
        lz = 6.66 + k * 0.072
        _box(col, f"Int3B_Bano_Celosia_Lama_{k}", -23.03, -22.12, 0.59, 0.65, lz, lz + 0.032, m_d_dk)
    # Conduit en T encima de la puerta del baño
    bm_tb = bmesh.new()
    _add_cyl_bm(bm_tb, Vector((-23.22, 0.72, 7.42)), Vector((-21.82, 0.72, 7.42)), 0.015, segs=8)
    _add_cyl_bm(bm_tb, Vector((-22.58, 0.72, 7.42)), Vector((-22.58, 0.72, 7.12)), 0.015, segs=8)
    _finalize_bm(bm_tb, "Int3B_Bano_Conduit_T", m_tub_w, col, smooth=True)

    # -------------------------------------------------------------------------
    # INT-4: GALERÍA OESTE GNB + PORTAL 4 ESCUDOS + CORREDOR GNB (VID04)
    # X ∈ [-23.80, -21.80], Y ∈ [6.20, 14.18], Z = 4.45..7.20 m + corredor hasta Y=19.40
    # -------------------------------------------------------------------------
    _box(col, "Int4_Galeria_Piso", -23.80, -21.80, 6.20, 14.18, 4.38, 4.456, m_tpa, tile_size=1.80)
    _box(col, "Int4_Galeria_Techo", -23.80, -21.80, 6.20, 14.18, 7.16, 7.22, m_ceil)
    _build_suspended_linear_led(col, "Int4_Galeria_LED_01", -22.80, 8.60, 7.16, 0.36, "Y", mats, energy=36.0)
    _build_suspended_linear_led(col, "Int4_Galeria_LED_02", -22.80, 12.20, 7.16, 0.36, "Y", mats, energy=36.0)
    # Portal GNB 4 Escudos Destacamento 521 en Y = 14.18 (Z = 6.35..7.20)
    _uv_quad(
        col, "Int4_GNB_Escudos_Panel",
        (Vector((-23.68, 14.132, 6.35)), Vector((-21.84, 14.132, 6.35)),
         Vector((-21.84, 14.132, 7.18)), Vector((-23.68, 14.132, 7.18))),
        mats["tex_gnb_escudos_521"],
    )
    # Corredor Interior GNB (X ∈ [-23.65, -21.85], Y ∈ [14.18, 19.40], Z = 4.45..7.15 m)
    _box(col, "Int4_GNB_Corr_Piso", -23.65, -21.85, 14.18, 19.40, 4.38, 4.456, m_tpa, tile_size=1.80)
    _box(col, "Int4_GNB_Corr_Techo", -23.65, -21.85, 14.18, 19.40, 7.12, 7.18, m_ceil)
    for side, wx0, wx1 in (("O", -23.72, -23.64), ("E", -21.86, -21.78)):
        _box(col, f"Int4_GNB_Muro_{side}_Gris", wx0, wx1, 14.18, 19.40, 4.45, 6.00, m_zg)
        _box(col, f"Int4_GNB_Muro_{side}_Blanco", wx0, wx1, 14.18, 19.40, 6.00, 7.15, m_wh)
    _box(col, "Int4_GNB_Muro_N_Gris", -23.65, -21.85, 19.38, 19.46, 4.45, 6.00, m_zg)
    _box(col, "Int4_GNB_Muro_N_Blanco", -23.65, -21.85, 19.38, 19.46, 6.00, 7.15, m_wh)
    # 2 puertas oscuras cerradas al Oeste + 1 LED + puerta doble blanca al fondo Norte Y=19.40
    _build_closed_door(col, "Int4_GNB_Puerta_O1", "X", -23.62, 15.10, 16.05, 4.456, 6.50, 1.0, m_d_dk, m_metal, m_inox)
    _build_closed_door(col, "Int4_GNB_Puerta_O2", "X", -23.62, 17.10, 18.05, 4.456, 6.50, 1.0, m_d_dk, m_metal, m_inox)
    _build_suspended_linear_led(col, "Int4_GNB_LED_01", -22.75, 16.80, 7.12, 0.34, "Y", mats, energy=20.0)
    _build_closed_double_door(
        col, "Int4_GNB_Puerta_Fondo", "Y", 19.36, -23.48, -22.02, 4.456, 6.58, -1.0,
        m_d_wh, m_d_lt, m_inox, mat_upper_panel=m_d_dk,
    )

    # -------------------------------------------------------------------------
    # INT-5A: PASILLO 12 (X ∈ [-6.00, -3.95], Y ∈ [4.60, 26.40], Z_floor=4.61)
    # -------------------------------------------------------------------------
    _box(col, "Int5A_Pasillo12_Piso_S", -6.00, -3.95, 4.60, 23.50, 4.52, 4.616, m_tpa, tile_size=1.80)
    _box(col, "Int5A_Pasillo12_Piso_N", -6.00, -3.95, 23.50, 26.40, 4.52, 4.616, m_tpa, tile_size=1.80)
    _box(col, "Int5A_Pasillo12_Techo_S", -6.00, -3.95, 4.60, 23.50, 7.16, 7.22, m_ceil)
    _box(col, "Int5A_Pasillo12_Techo_N", -6.00, -3.95, 23.50, 26.40, 6.99, 7.05, m_ceil)
    # Muros Oeste & Este del tramo Norte Y ∈ [19.20, 26.40]
    _box(col, "Int5A_P12_MuroO_S_Gris", -6.04, -5.96, 4.60, 23.55, 4.61, 6.20, m_zg)
    _box(col, "Int5A_P12_MuroO_S_Blanco", -6.04, -5.96, 4.60, 23.55, 6.20, 7.18, m_wh)
    _box(col, "Int5A_P12_MuroO_N_Gris", -6.04, -5.96, 25.45, 26.40, 4.61, 6.20, m_zg)
    _box(col, "Int5A_P12_MuroO_N_Blanco", -6.04, -5.96, 25.45, 26.40, 6.20, 7.02, m_wh)
    _box(col, "Int5A_P12_Rodapie_O", -5.96, -5.94, 4.60, 23.55, 4.616, 4.696, m_rn)
    _box(col, "Int5A_P12_MuroE_S_Gris", -3.99, -3.91, 4.60, 8.40, 4.61, 6.20, m_zg)
    _box(col, "Int5A_P12_MuroE_S_Blanco", -3.99, -3.91, 4.60, 8.40, 6.20, 7.18, m_wh)
    # Muro Este tramo Norte dividido en 3 pilares + dintel continuo superior (sin solape coplanar negro, VID02_00m08s94)
    for _tag_p, _ya, _yb in (("S", 19.20, 19.65), ("Mid", 20.55, 22.15), ("N", 23.05, 23.58)):
        _box(col, f"Int5A_P12_MuroE_N_{_tag_p}_Gris", -3.99, -3.91, _ya, _yb, 4.61, 6.20, m_zg)
        _box(col, f"Int5A_P12_MuroE_N_{_tag_p}_Blanco", -3.99, -3.91, _ya, _yb, 6.20, 6.62, m_wh)
        _box(col, f"Int5A_P12_Rodapie_E_{_tag_p}", -4.01, -3.99, _ya, _yb, 4.616, 4.696, m_rn)
    _box(col, "Int5A_P12_MuroE_N_Dintel", -3.99, -3.91, 19.20, 23.58, 6.62, 7.18, m_wh)
    _box(col, "Int5A_P12_MuroE_F_Gris", -3.99, -3.91, 25.82, 26.40, 4.61, 6.20, m_zg)
    _box(col, "Int5A_P12_MuroE_F_Blanco", -3.99, -3.91, 25.82, 26.40, 6.20, 7.02, m_wh)
    # Muro Norte fondo completamente blanco con rodapié negro + dintel rebajado de transición (VID02_00m00s94/00m08s94)
    _box(col, "Int5A_P12_MuroN_Fondo", -6.00, -3.95, 26.36, 26.46, 4.61, 7.02, m_wh)
    _box(col, "Int5A_P12_Rodapie_N", -6.00, -3.95, 26.34, 26.36, 4.616, 4.696, m_rn)
    _box(col, "Int5A_P12_Dintel_Transicion", -6.00, -3.95, 23.35, 23.55, 6.55, 7.18, m_wh)
    # Afiche tricolor IUAC en muro ESTE entre los dos nichos profundos (orden CCW normal -X: Y_hi -> Y_lo, sin espejo)
    _box(col, "Int5A_Afiche_IUAC_Marco", -4.02, -3.99, 20.92, 21.84, 5.20, 6.56, m_d_wh)
    _uv_quad(
        col, "Int5A_Afiche_IUAC_Graf",
        (Vector((-4.024, 21.80, 5.24)), Vector((-4.024, 20.96, 5.24)),
         Vector((-4.024, 20.96, 6.52)), Vector((-4.024, 21.80, 6.52))),
        mats["tex_afiche_iuac_p12"],
    )
    # Nichos profundos (0.27 m) bicolor gris/blanco con rodapié y techo blanco (sin rendija negra, VID02_00m08s94)
    for idx_nd, (ya, yb) in enumerate(((19.65, 20.55), (22.15, 23.05)), start=1):
        _box(col, f"Int5A_Nicho_Dep{idx_nd}_Piso", -3.95, -3.68, ya, yb, 4.52, 4.616, m_tpa, tile_size=1.80)
        _box(col, f"Int5A_Nicho_Dep{idx_nd}_Jamb_S_Gris", -3.99, -3.66, ya - 0.04, ya, 4.61, 6.20, m_zg)
        _box(col, f"Int5A_Nicho_Dep{idx_nd}_Jamb_S_Blanco", -3.99, -3.66, ya - 0.04, ya, 6.20, 6.62, m_wh)
        _box(col, f"Int5A_Nicho_Dep{idx_nd}_Rod_S", -3.99, -3.72, ya, ya + 0.02, 4.616, 4.696, m_rn)
        _box(col, f"Int5A_Nicho_Dep{idx_nd}_Jamb_N_Gris", -3.99, -3.66, yb, yb + 0.04, 4.61, 6.20, m_zg)
        _box(col, f"Int5A_Nicho_Dep{idx_nd}_Jamb_N_Blanco", -3.99, -3.66, yb, yb + 0.04, 6.20, 6.62, m_wh)
        _box(col, f"Int5A_Nicho_Dep{idx_nd}_Rod_N", -3.99, -3.72, yb - 0.02, yb, 4.616, 4.696, m_rn)
        _box(col, f"Int5A_Nicho_Dep{idx_nd}_Dintel", -3.91, -3.66, ya - 0.04, yb + 0.04, 6.62, 6.66, m_wh)
    _build_closed_door(col, "Int5A_Puerta_Deposito1", "X", -3.72, 19.65, 20.55, 4.616, 6.62, -1.0, m_d_wh, m_d_lt, m_inox, louver_lower=True)
    _build_closed_door(col, "Int5A_Puerta_Deposito2", "X", -3.72, 22.15, 23.05, 4.616, 6.62, -1.0, m_d_dk, m_metal, m_inox)
    _build_closed_double_door(col, "Int5A_Puerta_Marmol_Norte", "Y", 26.34, -5.78, -4.18, 4.616, 6.72, -1.0, m_d_mb, m_d_lt, m_inox)
    _uv_quad(
        col, "Int5A_Aviso_Limpieza",
        (Vector((-4.16, 26.33, 5.65)), Vector((-3.98, 26.33, 5.65)),
         Vector((-3.98, 26.33, 6.02)), Vector((-4.16, 26.33, 6.02))),
        mats["tex_aviso_limpieza"],
    )
    # Conduit blanco central + 3 luminarias LED suspendidas + domo CCTV + panel LED cuadrado empotrado Norte
    bm_cp12 = bmesh.new()
    _add_cyl_bm(bm_cp12, Vector((-4.98, 4.80, 7.13)), Vector((-4.98, 23.35, 7.13)), 0.015, segs=8)
    _finalize_bm(bm_cp12, "Int5A_P12_Conduit_Techo", m_tub_w, col, smooth=True)
    for idx_p12, py_l in enumerate((8.50, 14.50, 20.50), start=1):
        _build_suspended_linear_led(col, f"Int5A_P12_LED_{idx_p12:02d}", -4.98, py_l, 7.16, 0.36, "Y", mats, energy=36.0)
    _box(col, "Int5A_P12_LED_Norte_Marco", -5.12, -4.84, 24.66, 24.94, 6.976, 6.992, m_tub_w)
    _box(col, "Int5A_P12_LED_Norte_Foco", -5.10, -4.86, 24.68, 24.92, 6.970, 6.982, mats["int_led_frio"])
    _area_light(col, "Int5A_P12_LED_Norte_Luz", (-4.98, 24.80, 6.94), energy=28.0, sx=0.26, sy=0.26, color=(0.95, 0.97, 1.0))
    _cyl(col, "Int5A_P12_CCTV", -4.12, 23.20, 7.04, 7.16, 0.062, m_metal, segs=12)

    # -------------------------------------------------------------------------
    # INT-5B: PASILLO OESTE BANCA TURQUESA (14. Descanso 2, VID02_019)
    # X ∈ [-20.00, -6.00], Y ∈ [23.55, 25.45], Z = 4.61..7.85 m
    # -------------------------------------------------------------------------
    _box(col, "Int5B_Banca_Piso", -20.00, -6.00, 23.55, 25.45, 4.52, 4.616, m_tpa, tile_size=1.80)
    _box(col, "Int5B_Banca_Techo", -20.00, -6.00, 23.55, 25.45, 7.82, 7.90, m_ceil)
    _box(col, "Int5B_Banca_MuroN_Gris", -20.00, -6.00, 25.42, 25.52, 4.61, 6.20, m_zg)
    _box(col, "Int5B_Banca_Rodapie_N", -20.00, -6.00, 25.40, 25.42, 4.616, 4.696, m_rn)
    # Muro Norte blanco con 3 nichos cuadrados realmente rehundidos (0.14 m, blancos, VID02_00m15s83)
    _box(col, "Int5B_Banca_MuroN_Blanco_Inf", -20.00, -6.00, 25.42, 25.52, 6.20, 6.62, m_wh)
    _box(col, "Int5B_Banca_MuroN_Blanco_Sup", -20.00, -6.00, 25.42, 25.52, 7.28, 7.85, m_wh)
    _n_xs = [(-16.84, -16.16), (-13.34, -12.66), (-9.84, -9.16)]
    _cx_n = -20.00
    for idx_n, (nxa, nxb) in enumerate(_n_xs, start=1):
        _box(col, f"Int5B_Banca_MuroN_Pilar_{idx_n}", _cx_n, nxa, 25.42, 25.52, 6.62, 7.28, m_wh)
        _box(col, f"Int5B_Nicho_Fondo_{idx_n}", nxa, nxb, 25.55, 25.58, 6.62, 7.28, m_wh)
        _box(col, f"Int5B_Nicho_Jamb_O_{idx_n}", nxa - 0.02, nxa + 0.02, 25.42, 25.56, 6.62, 7.28, m_wh)
        _box(col, f"Int5B_Nicho_Jamb_E_{idx_n}", nxb - 0.02, nxb + 0.02, 25.42, 25.56, 6.62, 7.28, m_wh)
        _box(col, f"Int5B_Nicho_Sill_{idx_n}", nxa, nxb, 25.425, 25.56, 6.60, 6.63, m_wh)
        _box(col, f"Int5B_Nicho_Head_{idx_n}", nxa, nxb, 25.425, 25.56, 7.26, 7.29, m_wh)
        _cx_n = nxb
    _box(col, "Int5B_Banca_MuroN_Pilar_Fin", _cx_n, -6.00, 25.42, 25.52, 6.62, 7.28, m_wh)
    # Muro Sur CERRADO de piso a techo despejado del antepecho exterior (23.42..23.54, VID02_00m15s83)
    _box(col, "Int5B_Banca_MuroS_Gris", -20.00, -6.00, 23.55, 23.62, 4.61, 6.20, m_zg)
    _box(col, "Int5B_Banca_MuroS_Blanco", -20.00, -6.00, 23.55, 23.62, 6.20, 7.85, m_wh)
    _box(col, "Int5B_Banca_Rodapie_S", -20.00, -6.00, 23.62, 23.64, 4.616, 4.696, m_rn)
    # Banca aeroportuaria de 4 conchas (1 verde salvia Oeste + 3 turquesa Este) + mueble bajo blanco abierto debajo
    _build_airport_4seat_bench(col, "Int5B_Banca_Turquesa", -11.60, 25.40, 4.616, mats)
    _box(col, "Int5B_Mueble_Bajo_Blanco", -9.75, -9.00, 24.94, 25.40, 4.74, 5.20, m_d_wh, bevel=0.006)
    _box(col, "Int5B_Mueble_Bajo_Pata_O", -9.75, -9.70, 24.94, 25.40, 4.616, 4.74, m_d_wh)
    _box(col, "Int5B_Mueble_Bajo_Pata_E", -9.05, -9.00, 24.94, 25.40, 4.616, 4.74, m_d_wh)
    # Ventana exacta 2×2 de aluminio al fondo Oeste con vidrio ahumado oscuro (Y=23.80..25.20, Z=6.21..7.72, VID02_00m15s83)
    _box(col, "Int5B_Vent_Oeste_Antepecho", -20.06, -19.96, 23.55, 25.45, 4.61, 6.21, m_zg)
    _box(col, "Int5B_Vent_Oeste_Pilar_S", -20.06, -19.96, 23.55, 23.80, 6.21, 7.85, m_wh)
    _box(col, "Int5B_Vent_Oeste_Pilar_N", -20.06, -19.96, 25.20, 25.45, 6.21, 7.85, m_wh)
    _box(col, "Int5B_Vent_Oeste_Dintel", -20.06, -19.96, 23.80, 25.20, 7.72, 7.85, m_wh)
    _box(col, "Int5B_Vent_Oeste_Marco_B", -20.02, -19.96, 23.80, 25.20, 6.21, 6.25, m_inox)
    _box(col, "Int5B_Vent_Oeste_Marco_T", -20.02, -19.96, 23.80, 25.20, 7.68, 7.72, m_inox)
    _box(col, "Int5B_Vent_Oeste_Marco_S", -20.02, -19.96, 23.80, 23.84, 6.21, 7.72, m_inox)
    _box(col, "Int5B_Vent_Oeste_Marco_N", -20.02, -19.96, 25.16, 25.20, 6.21, 7.72, m_inox)
    _box(col, "Int5B_Vent_Oeste_Cruz_V", -20.02, -19.96, 24.48, 24.52, 6.21, 7.72, m_inox)
    _box(col, "Int5B_Vent_Oeste_Cruz_H", -20.02, -19.96, 23.80, 25.20, 6.95, 6.99, m_inox)
    _box(col, "Int5B_Vent_Oeste_Vidrio", -20.04, -20.01, 23.82, 25.18, 6.23, 7.70, mats.get("vidrio_oscuro", m_metal))
    # Conduit blanco central de techo con derivación hacia caja en muro Norte
    bm_c5b = bmesh.new()
    _add_cyl_bm(bm_c5b, Vector((-19.95, 24.50, 7.79)), Vector((-6.05, 24.50, 7.79)), 0.015, segs=8)
    _add_cyl_bm(bm_c5b, Vector((-12.80, 24.50, 7.79)), Vector((-12.80, 25.40, 7.79)), 0.014, segs=8)
    _add_cyl_bm(bm_c5b, Vector((-12.80, 25.40, 7.79)), Vector((-12.80, 25.40, 7.52)), 0.014, segs=8)
    _finalize_bm(bm_c5b, "Int5B_Banca_Conduit_Techo", m_tub_w, col, smooth=True)
    _box(col, "Int5B_Banca_Caja_Norte", -12.86, -12.74, 25.36, 25.42, 7.46, 7.58, m_tub_w)
    for idx_bl, bx_l in enumerate((-8.80, -13.00, -17.20), start=1):
        _build_suspended_linear_led(col, f"Int5B_Banca_LED_{idx_bl:02d}", bx_l, 24.50, 7.82, 0.42, "X", mats, energy=36.0)

    # -------------------------------------------------------------------------
    # INT-6: ESCALERA INTERIOR OJO DE BUEY (VID02_001..020, 05_001..004)
    # 3 tramos: 7 + 6 + 7 peldaños (Z = 4.61 -> 5.82 -> 6.85 -> 8.06 m)
    # -------------------------------------------------------------------------
    def _sloped_wall_x(name: str, y0: float, y1: float, x0: float, z0b: float, z0t: float, x1: float, z1b: float, z1t: float, mat: bpy.types.Material) -> None:
        bm_wx = bmesh.new()
        vs = [
            bm_wx.verts.new((x0, y0, z0b)), bm_wx.verts.new((x1, y0, z1b)),
            bm_wx.verts.new((x1, y0, z1t)), bm_wx.verts.new((x0, y0, z0t)),
            bm_wx.verts.new((x0, y1, z0b)), bm_wx.verts.new((x1, y1, z1b)),
            bm_wx.verts.new((x1, y1, z1t)), bm_wx.verts.new((x0, y1, z0t)),
        ]
        for fi in ((0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
            bm_wx.faces.new([vs[i] for i in fi])
        _finalize_bm(bm_wx, name, mat, col, smooth=False)

    # Envolvente interior blanca completa hasta techo Z = 11.18 m (cero muros azules expuestos arriba)
    _box(col, "Int6_Esc_Techo", -3.95, -0.18, 23.58, 25.82, 11.18, 11.26, m_ceil)
    # Muro Norte (hueco limpio para Reja Roja Norte X=-1.20..-0.24, Z=8.06..10.05)
    _box(col, "Int6_Esc_Muro_N_O", -3.95, -1.20, 25.78, 25.86, 4.61, 11.18, m_wh)
    _box(col, "Int6_Esc_Muro_N_E", -0.24, -0.18, 25.78, 25.86, 4.61, 11.18, m_wh)
    _box(col, "Int6_Esc_Muro_N_Inf", -1.20, -0.24, 25.78, 25.86, 4.61, 8.06, m_wh)
    _box(col, "Int6_Esc_Muro_N_Dintel", -1.20, -0.24, 25.78, 25.86, 10.05, 11.18, m_wh)
    # Muro Sur (hueco limpio para Reja Roja Sur X=-1.18..-0.18, Z=8.52..10.50)
    _box(col, "Int6_Esc_Muro_S_O", -3.95, -1.18, 23.50, 23.58, 4.61, 11.18, m_wh)
    _box(col, "Int6_Esc_Muro_S_Ant", -1.18, -0.18, 23.50, 23.58, 4.61, 8.52, m_wh)
    _box(col, "Int6_Esc_Muro_S_Dintel", -1.18, -0.18, 23.50, 23.58, 10.50, 11.18, m_wh)
    # Muro Oeste (deja libre el acceso abierto desde Pasillo 12 en Y=24.82..25.80, Z=4.61..7.16)
    _box(col, "Int6_Esc_Muro_O_Sur", -3.95, -3.89, 23.58, 24.82, 4.61, 11.18, m_wh)
    _box(col, "Int6_Esc_Muro_O_Dintel", -3.95, -3.89, 24.82, 25.80, 7.16, 11.18, m_wh)
    # Interruptores blancos de luz en muro Sur junto a Tramo 2 y muro Norte junto a reja roja (VID02_007/009)
    _box(col, "Int6_Interruptor_S", -2.35, -2.26, 23.58, 23.60, 7.28, 7.40, m_d_wh)
    _box(col, "Int6_Interruptor_N", -1.48, -1.39, 25.76, 25.78, 9.20, 9.32, m_d_wh)

    # Tramo 1 (Norte): 7 peldaños subiendo +X hacia ojo de buey inferior (X -3.35 -> -1.25, Y=24.82..25.80, Z 4.61->5.82)
    bm_o1 = bmesh.new()
    for k in range(7):
        px = -3.35 + (k + 0.5) * (2.10 / 7.0)
        pz_b = 4.61 + k * ((5.82 - 4.61) / 7.0)
        pz_t = 4.61 + (k + 1) * ((5.82 - 4.61) / 7.0)
        bmesh.ops.create_cube(bm_o1, size=1.0, matrix=Matrix.Translation((px, 25.31, 0.5 * (pz_b + pz_t))) @ Matrix.Diagonal((0.308, 0.98, pz_t - pz_b, 1.0)))
    _finalize_bm(bm_o1, "Int6_Esc_Tramo1", m_tpa, col, smooth=False, tile_size=1.2)
    _sloped_wall_x("Int6_Esc_Sofito_T1", 24.82, 25.80, -3.35, 4.46, 4.61, -1.25, 5.64, 5.81, m_wh)

    # Descanso Este (base y cantos blancos lisos, SOLO +Z terrazo crema)
    _box(col, "Int6_Esc_Descanso_E", -1.25, -0.18, 23.58, 25.80, 5.64, 5.82, m_ceil, face_mats={"+Z": m_tpa}, tile_size=1.2)

    # Tramo 2 (Sur): 6 peldaños subiendo -X (X -1.25 -> -3.05, Y=23.58..24.54, Z 5.82->6.85)
    bm_o2 = bmesh.new()
    for k in range(6):
        px = -1.25 - (k + 0.5) * (1.80 / 6.0)
        pz_b = 5.82 + k * ((6.85 - 5.82) / 6.0)
        pz_t = 5.82 + (k + 1) * ((6.85 - 5.82) / 6.0)
        bmesh.ops.create_cube(bm_o2, size=1.0, matrix=Matrix.Translation((px, 24.06, 0.5 * (pz_b + pz_t))) @ Matrix.Diagonal((0.308, 0.96, pz_t - pz_b, 1.0)))
    _finalize_bm(bm_o2, "Int6_Esc_Tramo2", m_tpa, col, smooth=False, tile_size=1.2)
    _sloped_wall_x("Int6_Esc_Sofito_T2", 23.58, 24.54, -1.25, 5.64, 5.81, -3.05, 6.67, 6.84, m_wh)

    # Descanso Oeste (base y cantos blancos lisos, SOLO +Z terrazo crema)
    _box(col, "Int6_Esc_Descanso_O", -3.89, -3.05, 23.58, 25.80, 6.67, 6.85, m_ceil, face_mats={"+Z": m_tpa}, tile_size=1.2)

    # Tramo 3 (Norte): 7 peldaños de concreto crema (como VID02_009/05_001) + sofito inferior 100% BLANCO (elimina cerámica en techo de Cam_49)
    bm_o3 = bmesh.new()
    for k in range(7):
        px = -3.05 + (k + 0.5) * (1.80 / 7.0)
        pz_b = 6.85 + k * ((8.06 - 6.85) / 7.0)
        pz_t = 6.85 + (k + 1) * ((8.06 - 6.85) / 7.0)
        bmesh.ops.create_cube(bm_o3, size=1.0, matrix=Matrix.Translation((px, 25.31, 0.5 * (pz_b + pz_t))) @ Matrix.Diagonal((0.264, 0.98, pz_t - pz_b, 1.0)))
    _finalize_bm(bm_o3, "Int6_Esc_Tramo3", m_tpa, col, smooth=False, tile_size=1.2)
    _sloped_wall_x("Int6_Esc_Sofito_T3", 24.82, 25.80, -3.05, 6.67, 6.84, -1.25, 7.88, 8.05, m_wh)

    # Descanso llegada Piso 2: base/techo inferior 100% BLANCO, SOLO cara +Z en cerámica ocre P2 + rodapié ocre 12 cm (VID02_009/013/05_001)
    _box(col, "Int6_Esc_Descanso_P2", -1.25, -0.18, 23.58, 25.80, 7.88, 8.06, m_ceil, face_mats={"+Z": m_cp2}, tile_size=1.20)
    _box(col, "Int6_DescP2_Rodapie_E", -0.20, -0.18, 23.58, 25.80, 8.06, 8.18, m_cp2, tile_size=1.20)
    _box(col, "Int6_DescP2_Rodapie_S", -1.25, -0.18, 23.58, 23.60, 8.06, 8.18, m_cp2, tile_size=1.20)

    # 3 Parapetos inclinados blancos + guardacorpo horizontal P2 en L (sin Int6_Esc_Muro_Central que tapaba el pasamanos en Cam_49)
    _sloped_wall_x("Int6_Parapeto_T1", 24.71, 24.82, -3.35, 4.61, 5.47, -1.25, 5.64, 6.68, m_wh)
    _sloped_wall_x("Int6_Parapeto_T2", 24.54, 24.65, -1.25, 5.64, 6.68, -3.05, 6.67, 7.71, m_wh)
    _sloped_wall_x("Int6_Parapeto_T3", 24.71, 24.82, -3.05, 6.67, 7.71, -1.25, 7.88, 8.98, m_wh)
    _box(col, "Int6_Parapeto_Guard_P2", -1.36, -1.25, 23.58, 24.82, 7.88, 8.98, m_wh)

    # Pasamanos negro ancho: platina plana (0.16 m) + tubo redondo superior (+0.12 m) + postes cortos en todos los tramos y L superior
    bm_obhr = bmesh.new()

    def _add_ob_hr(p0: Vector, p1: Vector, post_step: float = 0.60) -> None:
        d = p1 - p0
        ln = d.length
        if ln < 1e-4:
            return
        mid = 0.5 * (p0 + p1)
        yaw = math.atan2(d.y, d.x)
        horiz = math.hypot(d.x, d.y)
        pitch = -math.atan2(d.z, horiz)
        m_pl = (
            Matrix.Translation(mid + Vector((0.0, 0.0, 0.0125)))
            @ Euler((0.0, pitch, yaw), "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal((ln + 0.02, 0.16, 0.025, 1.0))
        )
        bmesh.ops.create_cube(bm_obhr, size=1.0, matrix=m_pl)
        _add_cyl_bm(bm_obhr, p0 + Vector((0.0, 0.0, 0.12)), p1 + Vector((0.0, 0.0, 0.12)), 0.022, segs=10)
        n_p = max(1, int(round(ln / post_step)))
        for ip in range(n_p + 1):
            bp = p0.lerp(p1, ip / n_p)
            _add_cyl_bm(bm_obhr, bp + Vector((0.0, 0.0, 0.0125)), bp + Vector((0.0, 0.0, 0.12)), 0.012, segs=8)

    _add_ob_hr(Vector((-3.35, 24.765, 5.47)), Vector((-1.25, 24.765, 6.68)))
    _add_ob_hr(Vector((-1.25, 24.595, 6.68)), Vector((-3.05, 24.595, 7.71)))
    _add_ob_hr(Vector((-3.05, 24.765, 7.71)), Vector((-1.25, 24.765, 8.98)))
    _add_ob_hr(Vector((-1.305, 24.765, 8.98)), Vector((-1.305, 23.58, 8.98)))
    _finalize_bm(bm_obhr, "Int6_Esc_Pasamanos", m_metal, col, smooth=True)

    # Derrame blanco profundo + alféizar concreto gris en vano Sur reja roja (VID02_015/020)
    _box(col, "Int6_VanoSur_Derrame_L", -1.24, -1.18, 23.38, 23.58, 8.52, 10.50, m_wh)
    _box(col, "Int6_VanoSur_Derrame_R", -0.22, -0.18, 23.38, 23.58, 8.52, 10.50, m_wh)
    _box(col, "Int6_VanoSur_Derrame_T", -1.24, -0.18, 23.38, 23.58, 10.48, 10.56, m_wh)
    _box(col, "Int6_VanoSur_Alfeizar_Concreto", -1.18, -0.18, 23.38, 23.60, 8.48, 8.53, m_tpb, tile_size=1.2)

    # Base oxidada de lámpara vintage en techo sobre descanso superior (VID02_011/013/015) + LED descanso Oeste
    _cyl(col, "Int6_Lampara_Oxido_Base", -1.05, 24.60, 11.10, 11.18, 0.13, m_rust, segs=16)
    _cyl(col, "Int6_Lampara_Oxido_Vastago", -1.05, 24.60, 10.90, 11.10, 0.024, m_rust, segs=10)
    _build_round_downlight(col, "Int6_LED_Descanso_O", -3.45, 24.40, 11.18, mats, radius=0.14, energy=28.0)

    # Luz natural suave entrando por ambos ojos de buey (Y=24.82, Z=6.90 y 9.85) y por la reja Sur (Z=9.50)
    _area_light(col, "Int6_OjoBuey_Luz_Bounce", (-0.30, 24.82, 6.90), energy=65.0, sx=0.90, sy=0.90, color=(0.88, 0.96, 1.0), rot_deg=(0.0, -90.0, 0.0))
    _area_light(col, "Int6_OjoBuey_Sup_Bounce", (-0.30, 24.82, 9.85), energy=55.0, sx=0.90, sy=0.90, color=(0.90, 0.96, 1.0), rot_deg=(0.0, -90.0, 0.0))
    _area_light(col, "Int6_RejaSur_Luz_Bounce", (-0.70, 23.68, 9.50), energy=60.0, sx=0.90, sy=1.60, color=(0.98, 0.95, 0.90), rot_deg=(-90.0, 0.0, 0.0))

    # Reja roja óxido Norte ENTREABIERTA ~32° hacia +Y (bisagra en jamba Este X=-0.24, cerradura latón a la izquierda, 05_001)
    _box(col, "Int6_Reja_Jamba_O", -1.23, -1.17, 25.79, 25.85, 8.06, 10.05, m_red_m)
    _box(col, "Int6_Reja_Jamba_E", -0.27, -0.21, 25.79, 25.85, 8.06, 10.05, m_red_m)
    _box(col, "Int6_Reja_Dintel", -1.23, -0.21, 25.79, 25.85, 9.99, 10.05, m_red_m)
    ang_g = math.radians(32.0)
    hinge = Vector((-0.24, 25.82, 0.0))
    dir_g = Vector((-math.cos(ang_g), math.sin(ang_g), 0.0))
    gate_w = 0.94
    bm_rg = bmesh.new()
    for k in range(6):
        gp = hinge + dir_g * (0.04 + k * ((gate_w - 0.08) / 5.0))
        _add_cyl_bm(bm_rg, Vector((gp.x, gp.y, 8.08)), Vector((gp.x, gp.y, 10.00)), 0.015, segs=6)
    p_tip = hinge + dir_g * gate_w
    for gz_r in (8.10, 9.05, 10.00):
        _add_cyl_bm(bm_rg, Vector((hinge.x, hinge.y, gz_r)), Vector((p_tip.x, p_tip.y, gz_r)), 0.020, segs=6)
    _finalize_bm(bm_rg, "Int6_Reja_Roja_Norte", m_red_m, col, smooth=False)
    lk = hinge + dir_g * (gate_w - 0.025)
    _box(col, "Int6_Reja_Cerradura_Laton", lk.x - 0.036, lk.x + 0.036, lk.y - 0.024, lk.y + 0.024, 9.08, 9.19, mats.get("int_gabinete_beige_app", m_yel))

    # -------------------------------------------------------------------------
    # INT-7: PISO 2 · 7. PASILLO + 8. SALA APP (VID02_00m44s..01m03s)
    # -------------------------------------------------------------------------
    # 7. Pasillo: X ∈ [-3.60, -0.18], Y ∈ [25.82, 27.25], Z = 8.06..10.75 m (yeso descascarado + rodapié gris oscuro + marco metálico)
    _box(col, "Int7_PasilloP2_Piso", -3.60, -0.18, 25.82, 27.25, 7.98, 8.064, m_cp2, tile_size=1.20)
    _box(col, "Int7_PasilloP2_MuroN", -3.60, -2.05, 27.20, 27.28, 8.06, 10.75, m_peel, tile_size=1.20)
    _box(col, "Int7_PasilloP2_Rodapie_N", -3.60, -2.05, 27.18, 27.20, 8.064, 8.15, m_zg)
    _box(col, "Int7_PasilloP2_MuroE", -0.26, -0.18, 25.82, 27.25, 8.06, 10.75, m_peel, tile_size=1.20)
    _box(col, "Int7_PasilloP2_MuroO", -3.66, -3.58, 25.82, 27.25, 8.06, 10.75, m_peel, tile_size=1.20)
    # Marco metálico oscuro abierto (0.90 m) hacia Sala APP (VID02_00m46s94)
    _box(col, "Int7_APP_MarcoAcceso_O", -2.08, -2.02, 27.18, 27.30, 8.06, 10.12, m_metal)
    _box(col, "Int7_APP_MarcoAcceso_E", -1.18, -1.12, 27.18, 27.30, 8.06, 10.12, m_metal)
    _box(col, "Int7_APP_MarcoAcceso_T", -2.08, -1.12, 27.18, 27.30, 10.06, 10.12, m_metal)
    # Puerta cerrada de madera oscura "6. Baño" en muro Oeste X = -3.58
    _build_closed_door(col, "Int7_Puerta_Bano_P2", "X", -3.56, 26.05, 26.92, 8.064, 10.08, 1.0, m_d_wd, m_metal, m_inox)
    # Cielo raso 60×60 dañado sobre pasillo P2 dejando ver tubería oxidada
    _box(col, "Int7_PasilloP2_Cielo_L", -3.58, -1.75, 25.84, 27.22, 10.70, 10.76, mats["int_plafon_60x60"])
    _box(col, "Int7_PasilloP2_Cielo_R", -0.95, -0.20, 25.84, 27.22, 10.70, 10.76, mats["int_plafon_60x60"])
    _cyl(col, "Int7_PasilloP2_Tubo_Oxido", -1.35, 26.45, 10.72, 11.15, 0.032, m_rust, segs=10)

    # 8. Sala APP: X ∈ [-5.80, -0.18], Y ∈ [27.25, 33.10], Z = 8.06..11.40 m
    _box(col, "Int7_APP_Piso", -5.80, -0.18, 27.25, 33.10, 7.98, 8.064, m_capp, tile_size=1.60)
    _box(col, "Int7_APP_Losa_Sup", -5.80, -0.18, 27.25, 33.10, 11.36, 11.46, mats["int_cielo_oscuro_camara"])
    # Paredes revestidas en corcho hasta cielo raso Z = 10.95 m (sin banda azul exterior visible arriba, VID02_00m57s06/59s17)
    _box(col, "Int7_APP_Corcho_E", -0.26, -0.18, 27.25, 33.10, 8.06, 10.95, m_cork, tile_size=1.20)
    _box(col, "Int7_APP_Blanco_E", -0.26, -0.18, 27.25, 33.10, 10.95, 11.40, m_wh)
    _box(col, "Int7_APP_Corcho_S", -5.80, -2.08, 27.282, 27.32, 8.06, 10.51, m_cork, tile_size=1.20)
    _box(col, "Int7_APP_Corcho_S_E", -1.12, -0.18, 27.282, 27.32, 8.06, 10.51, m_cork, tile_size=1.20)
    _box(col, "Int7_APP_Blanco_S", -5.80, -0.18, 27.282, 27.32, 10.51, 11.40, m_peel, tile_size=1.20)
    # Luz suave en 7. Pasillo para que el umbral abierto junto a la pilastra no se vea negro puro
    _area_light(col, "Int7_PasilloP2_Luz", (-1.60, 26.50, 10.30), energy=38.0, sx=0.90, sy=0.90, color=(0.98, 0.94, 0.86))
    _box(col, "Int7_APP_Corcho_N_E", -4.40, -0.18, 33.04, 33.14, 8.06, 10.95, m_cork, tile_size=1.20)
    _box(col, "Int7_APP_Blanco_N_E", -4.40, -0.18, 33.04, 33.14, 10.95, 11.40, m_wh)
    _box(col, "Int7_APP_Corcho_N_O", -5.80, -5.40, 33.04, 33.14, 8.06, 10.95, m_cork, tile_size=1.20)
    _box(col, "Int7_APP_Blanco_N_O", -5.80, -5.40, 33.04, 33.14, 10.95, 11.40, m_wh)
    _box(col, "Int7_APP_Dintel_Mirador", -5.40, -4.40, 33.04, 33.14, 10.10, 10.95, m_cork, tile_size=1.20)
    _box(col, "Int7_APP_Dintel_Mirador_Sup", -5.40, -4.40, 33.04, 33.14, 10.95, 11.40, m_wh)
    _box(col, "Int7_APP_Corcho_O_S", -5.82, -5.74, 27.25, 28.90, 8.06, 10.95, m_cork, tile_size=1.20)
    _box(col, "Int7_APP_Corcho_O_N", -5.82, -5.74, 32.60, 33.10, 8.06, 10.95, m_cork, tile_size=1.20)
    _box(col, "Int7_APP_Antepecho_O", -5.82, -5.74, 28.90, 32.60, 8.06, 8.80, m_cork, tile_size=1.20)
    _box(col, "Int7_APP_Dintel_O", -5.82, -5.74, 28.90, 32.60, 10.15, 10.95, m_cork, tile_size=1.20)
    _box(col, "Int7_APP_Dintel_O_Sup", -5.82, -5.74, 27.25, 33.10, 10.95, 11.40, m_wh)

    # Pilastra eléctrica yeso descascarado + gabinete beige doble (puerta derecha abierta ~74°) + cables + rejilla 3 lamas (despejada del acceso, X∈[-4.25,-3.05], VID02_00m57s06)
    _box(col, "Int7_APP_Pilastra_Yeso", -4.25, -3.05, 27.28, 27.52, 8.46, 10.51, m_peel, tile_size=1.20)
    _box(col, "Int7_APP_Pilastra_Sup", -4.25, -3.05, 27.28, 27.52, 10.51, 11.40, m_wh)
    # Rejilla metálica horizontal de 3 lamas bajo la pilastra
    for k in range(3):
        lz = 8.16 + k * 0.082
        _box(col, f"Int7_APP_Rejilla_Lama_{k}", -4.55, -2.78, 27.28, 27.42, lz, lz + 0.032, m_d_lt)
    # Gabinete beige doble (despejado delante de pilastra Y=27.52, puerta derecha abierta ~74°)
    gx0, gx1, gy0, gy1, gz0, gz1 = -4.18, -3.16, 27.52, 27.70, 8.48, 9.40
    _box(col, "Int7_APP_Gab_Fondo", gx0, gx1, gy0, gy0 + 0.025, gz0, gz1, m_d_dk)
    _box(col, "Int7_APP_Gab_Marco_L", gx0, gx0 + 0.04, gy0, gy1, gz0, gz1, mats["int_gabinete_beige_app"])
    _box(col, "Int7_APP_Gab_Marco_R", gx1 - 0.04, gx1, gy0, gy1, gz0, gz1, mats["int_gabinete_beige_app"])
    _box(col, "Int7_APP_Gab_Marco_T", gx0, gx1, gy0, gy1, gz1 - 0.04, gz1, mats["int_gabinete_beige_app"])
    _box(col, "Int7_APP_Gab_Marco_B", gx0, gx1, gy0, gy1, gz0, gz0 + 0.04, mats["int_gabinete_beige_app"])
    # Puerta izquierda cerrada
    _box(col, "Int7_APP_Gab_Puerta_Izq", gx0 + 0.04, -3.68, gy1 - 0.02, gy1 + 0.015, gz0 + 0.04, gz1 - 0.04, mats["int_gabinete_beige_app"], bevel=0.003)
    # Puerta derecha abierta ~74° pivotada en el borde derecho (gx1 - 0.04, gy1)
    bm_dr = bmesh.new()
    m_rot = (
        Matrix.Translation((gx1 - 0.04, gy1, 0.5 * (gz0 + gz1)))
        @ Euler((0.0, 0.0, math.radians(-74.0)), "XYZ").to_matrix().to_4x4()
        @ Matrix.Translation((-0.24, 0.0, 0.0))
        @ Matrix.Diagonal((0.46, 0.028, (gz1 - gz0) - 0.08, 1.0))
    )
    bmesh.ops.create_cube(bm_dr, size=1.0, matrix=m_rot)
    _finalize_bm(bm_dr, "Int7_APP_Gab_Puerta_Der_Abierta", mats["int_gabinete_beige_app"], col, smooth=False)
    # Cables sueltos curvos saliendo del gabinete hacia la rejilla
    bm_cb = bmesh.new()
    for off_x, sag in ((-3.58, 0.16), (-3.48, 0.22), (-3.36, 0.28), (-3.28, 0.19)):
        pts_c = [
            Vector((off_x, gy0 + 0.08, gz0 + 0.22)),
            Vector((off_x + 0.03, gy1 + 0.10, gz0 - 0.04)),
            Vector((off_x + 0.10, gy1 + 0.12, gz0 - sag)),
            Vector((off_x + 0.20, gy1 + 0.06, gz0 - sag + 0.03)),
            Vector((off_x + 0.28, gy0 - 0.04, gz0 - 0.12)),
        ]
        for k_c in range(len(pts_c) - 1):
            _add_cyl_bm(bm_cb, pts_c[k_c], pts_c[k_c + 1], 0.008, segs=6)
    _finalize_bm(bm_cb, "Int7_APP_Gab_Cables", m_tub_w, col, smooth=True)

    # Casillero de fichas de vuelo 4×8 desplazado a X=-3.80..-2.45 (deja 0.60 m de corcho junto al Mirador) + marco de madera caído (VID02_00m59s17)
    _build_app_flight_strip_cabinet(col, "Int7_APP_Casillero_4x8", -3.80, -2.45, 33.04, 8.064, mats)
    bm_mc = bmesh.new()
    m_mc = (
        Matrix.Translation((-4.05, 32.86, 8.28))
        @ Euler((math.radians(18.0), math.radians(-14.0), math.radians(24.0)), "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((0.40, 0.34, 0.04, 1.0))
    )
    bmesh.ops.create_cube(bm_mc, size=1.0, matrix=m_mc)
    _finalize_bm(bm_mc, "Int7_APP_Marco_Madera_Caido", m_d_wd, col, smooth=False)

    # Marco rojo óxido abierto salida Mirador Panorámico (Y=33.10, X∈[-5.40,-4.40], Z=8.06..10.10)
    _box(col, "Int7_APP_Mirador_Marco_L", -5.42, -5.34, 33.02, 33.36, 8.06, 10.10, m_red_m)
    _box(col, "Int7_APP_Mirador_Marco_R", -4.46, -4.38, 33.02, 33.36, 8.06, 10.10, m_red_m)
    _box(col, "Int7_APP_Mirador_Marco_T", -5.42, -4.38, 33.02, 33.36, 10.02, 10.10, m_red_m)

    # Cielo raso reticular 60×60 dañado a Z = 10.95 m (algunos paneles faltantes exponiendo EMT)
    bm_grid = bmesh.new()
    z_g = 10.95
    x_lines = [-5.78 + i * 0.62 for i in range(10)]
    y_lines = [27.28 + j * 0.62 for j in range(10)]
    for xl in x_lines:
        if xl <= -0.20:
            bmesh.ops.create_cube(bm_grid, size=1.0, matrix=Matrix.Translation((xl, 30.18, z_g)) @ Matrix.Diagonal((0.028, 5.78, 0.032, 1.0)))
    for yl in y_lines:
        if yl <= 33.08:
            bmesh.ops.create_cube(bm_grid, size=1.0, matrix=Matrix.Translation((-2.99, yl, z_g)) @ Matrix.Diagonal((5.58, 0.028, 0.032, 1.0)))
    _finalize_bm(bm_grid, "Int7_APP_Cielo_Reticula", m_tub_w, col, smooth=False)

    missing = {(1, 3), (2, 3), (2, 4), (3, 4), (4, 5), (5, 2), (5, 3), (6, 6)}
    bm_pl = bmesh.new()
    for ix in range(len(x_lines) - 1):
        for iy in range(len(y_lines) - 1):
            if (ix, iy) in missing:
                continue
            xa, xb = x_lines[ix] + 0.016, min(-0.22, x_lines[ix + 1] - 0.016)
            ya, yb = y_lines[iy] + 0.016, min(33.06, y_lines[iy + 1] - 0.016)
            if xb > xa + 0.1 and yb > ya + 0.1:
                bmesh.ops.create_cube(
                    bm_pl, size=1.0,
                    matrix=Matrix.Translation((0.5 * (xa + xb), 0.5 * (ya + yb), z_g + 0.012))
                    @ Matrix.Diagonal((xb - xa, yb - ya, 0.018, 1.0)),
                )
    _finalize_bm(bm_pl, "Int7_APP_Cielo_Plafones", mats["int_plafon_60x60"], col, smooth=False)

    # 2 láminas caídas inclinadas en la rotura del cielo raso + conduits EMT oscuros + caja empalme (VID02_00m54s06)
    bm_hang = bmesh.new()
    for hx_p, hy_p, rot_d in ((-3.50, 29.75, (28.0, 16.0, 12.0)), (-2.25, 30.35, (-24.0, 22.0, -18.0))):
        m_hp = (
            Matrix.Translation((hx_p, hy_p, z_g - 0.14))
            @ Euler(tuple(math.radians(a) for a in rot_d), "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal((0.58, 0.58, 0.018, 1.0))
        )
        bmesh.ops.create_cube(bm_hang, size=1.0, matrix=m_hp)
    _finalize_bm(bm_hang, "Int7_APP_Plafones_Caidos", mats["int_plafon_60x60"], col, smooth=False)

    bm_emt = bmesh.new()
    for ex in (-4.40, -3.10, -1.70):
        _add_cyl_bm(bm_emt, Vector((ex, 27.35, 11.16)), Vector((ex, 32.95, 11.16)), 0.018, segs=8)
    _add_cyl_bm(bm_emt, Vector((-3.10, 29.80, 11.16)), Vector((-3.25, 29.60, 10.65)), 0.008, segs=6)
    _add_cyl_bm(bm_emt, Vector((-1.70, 30.80, 11.16)), Vector((-1.62, 30.65, 10.58)), 0.008, segs=6)
    _finalize_bm(bm_emt, "Int7_APP_Conduits_Plenum", m_tub_w, col, smooth=True)
    # Conduits EMT oscuros cruzados + caja de empalme bajo la retícula 60×60
    bm_emtd = bmesh.new()
    _add_cyl_bm(bm_emtd, Vector((-5.60, 29.40, z_g - 0.04)), Vector((-0.30, 30.60, z_g - 0.04)), 0.020, segs=8)
    _add_cyl_bm(bm_emtd, Vector((-5.60, 29.52, z_g - 0.04)), Vector((-0.30, 30.28, z_g - 0.04)), 0.018, segs=8)
    _finalize_bm(bm_emtd, "Int7_APP_Conduits_Oscuros", m_metal, col, smooth=True)
    _box(col, "Int7_APP_Caja_Empalme_Techo", -3.18, -2.98, 29.88, 30.08, z_g - 0.12, z_g - 0.02, m_metal)

    # Luminaria lineal en Sala APP + rebotes de luz natural desde Mirador y Ventanal Oeste (VID02_00m57s06/59s17)
    _build_suspended_linear_led(col, "Int7_APP_LED_01", -3.00, 30.10, 10.95, 0.06, "Y", mats, energy=65.0)
    _area_light(col, "Int7_APP_Luz_Mirador", (-4.90, 32.85, 9.15), energy=110.0, sx=0.90, sy=1.80, color=(1.0, 0.96, 0.88), rot_deg=(90.0, 0.0, 0.0))
    _area_light(col, "Int7_APP_Luz_VentOeste", (-5.55, 30.75, 9.48), energy=65.0, sx=3.20, sy=1.10, color=(0.86, 0.94, 1.0), rot_deg=(0.0, 90.0, 0.0))
