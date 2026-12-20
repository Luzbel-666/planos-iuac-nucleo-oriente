"""
scripts/modulos/m4_ecosistema_svbc/detalle_hangares_seniat_m4.py

Módulo auxiliar de M4 (`m4_iter_07`):
  1. Remodelado arquitectónico 3D + materiales PBR 2K de `aduanaseniat` (SENIAT
     Aduana Subalterna Aérea de Barcelona), fiel a fotos reales (`mazo4f_seniat.jpg`,
     `ADUANASENIAT3.png`, `ADUANASENIAT5.png`).
  2. Remodelado arquitectónico 3D + empresas reales SVBC en `HANAGARES_1` (Zona Norte),
     fiel a foto real `aviatechs_frente.jpg` (portones corredizos de aluminio
     semiabiertos, columnas amarillo/negro, oficinas/mezzanine interiores, LEDs
     industriales, líneas amarillas y carteles 2K).
  3. Remodelado arquitectónico + apertura no destructiva de portones en memoria en
     `HANAGARES_2` (Avior Airlines #2, ISCAR/Amerijet Cargo #3, Rutaca Airlines #4).
  4. Flota 100% civil (`M4_Aircraft_*`) estacionada dentro y en boca de hangares +
     equipos GSE reales (`M4_GSE_*`: montacargas, contenedores, pallets, remolcadores,
     carros GPU, escaleras amarillas, cajas de herramientas y conos).

No modifica `escenas/escena_aeropuerto_svbc.blend` ni `Terminal_2`.
Compatible estrictamente con Blender 3.6.23 LTS.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Callable

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

from _common import get_bsdf


def _set_spec(bsdf: bpy.types.Node, val: float) -> None:
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = val
    elif "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = val


def _load_img(path: Path, colorspace: str = "sRGB") -> bpy.types.Image:
    if not path.is_file():
        raise FileNotFoundError(f"Textura faltante: {path}")
    ap = str(path.resolve())
    for img in bpy.data.images:
        if img.type == "IMAGE" and img.filepath and bpy.path.abspath(img.filepath) == ap:
            img.colorspace_settings.name = colorspace
            return img
    img = bpy.data.images.load(ap, check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def _make_pbr_solid(
    name: str,
    color: tuple[float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.45,
    specular: float = 0.45,
    emission: tuple[float, float, float] | None = None,
    emission_strength: float = 0.0,
    alpha: float = 1.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    out_n.location = (420, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    _set_spec(bsdf, specular)
    if emission is not None and emission_strength > 0.0 and "Emission" in bsdf.inputs:
        bsdf.inputs["Emission"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if alpha < 0.999:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND"
        if hasattr(mat, "shadow_method"):
            mat.shadow_method = "NONE"
    else:
        mat.blend_method = "OPAQUE"
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])
    return mat


def _make_sign_mat(
    name: str,
    img_path: Path,
    roughness: float = 0.36,
    metallic: float = 0.05,
    use_alpha: bool = False,
    emission_strength: float = 0.08,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    out_n.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-160, 120)
    tex.image = _load_img(img_path, "sRGB")
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    _set_spec(bsdf, 0.38)
    if emission_strength > 0.0 and "Emission" in bsdf.inputs:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission"])
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if use_alpha:
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        mat.blend_method = "BLEND"
        if hasattr(mat, "shadow_method"):
            mat.shadow_method = "NONE"
    else:
        mat.blend_method = "OPAQUE"
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])
    return mat


def _make_textured_pbr_mat(
    name: str,
    find_pbr_fn: Callable[[str, str], Path | None],
    slug: str,
    tint_rgb: tuple[float, float, float] | None = None,
    scale: float = 0.25,
    metallic: float = 0.0,
    rough_base: float = 0.48,
    rough_gain: float = 0.35,
    normal_strength: float = 0.55,
    specular: float = 0.38,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    out_n.location = (640, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (320, 0)
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-860, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-660, 0)
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    diff_p = find_pbr_fn(slug, "diff")
    ao_p = find_pbr_fn(slug, "ao")
    r_p = find_pbr_fn(slug, "rough")
    nm_p = find_pbr_fn(slug, "nor_gl")

    if diff_p and diff_p.is_file():
        td = nt.nodes.new("ShaderNodeTexImage")
        td.location = (-400, 280)
        td.image = _load_img(diff_p, "sRGB")
        td.projection = "BOX"
        td.projection_blend = 0.15
        nt.links.new(mp.outputs["Vector"], td.inputs["Vector"])
        col_sock = td.outputs["Color"]
        if ao_p and ao_p.is_file():
            ta = nt.nodes.new("ShaderNodeTexImage")
            ta.location = (-400, 40)
            ta.image = _load_img(ao_p, "Non-Color")
            ta.projection = "BOX"
            ta.projection_blend = 0.15
            nt.links.new(mp.outputs["Vector"], ta.inputs["Vector"])
            mx_ao = nt.nodes.new("ShaderNodeMix")
            mx_ao.data_type = "RGBA"
            mx_ao.blend_type = "MULTIPLY"
            mx_ao.inputs[0].default_value = 0.45
            mx_ao.location = (-120, 220)
            nt.links.new(col_sock, mx_ao.inputs[6])
            nt.links.new(ta.outputs["Color"], mx_ao.inputs[7])
            col_sock = mx_ao.outputs[2]
        if tint_rgb is not None:
            mx_t = nt.nodes.new("ShaderNodeMix")
            mx_t.data_type = "RGBA"
            mx_t.blend_type = "MULTIPLY"
            mx_t.inputs[0].default_value = 0.85
            mx_t.inputs[7].default_value = (*tint_rgb, 1.0)
            mx_t.location = (80, 220)
            nt.links.new(col_sock, mx_t.inputs[6])
            col_sock = mx_t.outputs[2]
        nt.links.new(col_sock, bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*(tint_rgb or (0.6, 0.6, 0.6)), 1.0)

    if r_p and r_p.is_file():
        tr = nt.nodes.new("ShaderNodeTexImage")
        tr.location = (-400, -200)
        tr.image = _load_img(r_p, "Non-Color")
        tr.projection = "BOX"
        tr.projection_blend = 0.15
        nt.links.new(mp.outputs["Vector"], tr.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMath")
        mr.operation = "MULTIPLY_ADD"
        mr.use_clamp = True
        mr.inputs[1].default_value = rough_gain
        mr.inputs[2].default_value = rough_base
        mr.location = (-60, -180)
        nt.links.new(tr.outputs["Color"], mr.inputs[0])
        nt.links.new(mr.outputs["Value"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = rough_base

    if nm_p and nm_p.is_file():
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.location = (-400, -440)
        tn.image = _load_img(nm_p, "Non-Color")
        tn.projection = "BOX"
        tn.projection_blend = 0.15
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = normal_strength
        nm.location = (-40, -420)
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = metallic
    _set_spec(bsdf, specular)
    mat.blend_method = "OPAQUE"
    return mat


def _bm_box(
    bm: bmesh.types.BMesh,
    center: Vector,
    size: tuple[float, float, float],
    rot_mat: Matrix | None = None,
    mat_idx: int = 0,
) -> None:
    xf = Matrix.Translation(center)
    if rot_mat is not None:
        xf = xf @ rot_mat.to_4x4()
    xf = xf @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=xf)
    verts_set = set(res["verts"])
    for f in bm.faces:
        if all(v in verts_set for v in f.verts):
            f.material_index = mat_idx


def _bm_box_uv(bm: bmesh.types.BMesh, scale: float = 0.25) -> None:
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x * scale, co.y * scale)
            elif ax >= ay:
                loop[uv_layer].uv = (co.y * scale, co.z * scale)
            else:
                loop[uv_layer].uv = (co.x * scale, co.z * scale)


def _bm_add_oriented_quad(
    bm: bmesh.types.BMesh,
    uv_layer: Any,
    center: Vector,
    n_out: Vector,
    width: float,
    height: float,
    mat_idx: int = 0,
) -> None:
    """
    Crea un quad con normal +n_out y UVs garantizados izquierda->derecha para quien
    mira de frente al cartel (`right = up x n_out = (-ny, nx, 0)`).
    """
    n_h = Vector((n_out.x, n_out.y, 0.0)).normalized()
    up = Vector((0.0, 0.0, 1.0))
    right = Vector((-n_h.y, n_h.x, 0.0)).normalized()
    hw, hh = width * 0.5, height * 0.5
    v0 = bm.verts.new(center - right * hw - up * hh)
    v1 = bm.verts.new(center + right * hw - up * hh)
    v2 = bm.verts.new(center + right * hw + up * hh)
    v3 = bm.verts.new(center - right * hw + up * hh)
    f = bm.faces.new((v0, v1, v2, v3))
    f.material_index = mat_idx
    uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
    for loop, uv in zip(f.loops, uvs):
        loop[uv_layer].uv = uv


def _add_framed_sign(
    name: str,
    target_col: bpy.types.Collection,
    center: Vector,
    n_out: Vector,
    width: float,
    height: float,
    mat_sign: bpy.types.Material,
    mat_frame: bpy.types.Material,
    depth: float = 0.08,
    border: float = 0.08,
) -> bpy.types.Object:
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()
    n_h = Vector((n_out.x, n_out.y, 0.0)).normalized()
    right = Vector((-n_h.y, n_h.x, 0.0)).normalized()
    up = Vector((0.0, 0.0, 1.0))
    rot_m = Matrix((
        (right.x, n_h.x, up.x),
        (right.y, n_h.y, up.y),
        (right.z, n_h.z, up.z),
    ))
    _bm_box(bm, center + n_h * (depth * 0.5), (width + border * 2.0, depth, height + border * 2.0), rot_m, mat_idx=1)
    _bm_add_oriented_quad(bm, uv_layer, center + n_h * (depth + 0.015), n_h, width, height, mat_idx=0)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat_sign)
    mesh.materials.append(mat_frame)
    obj = bpy.data.objects.new(name, mesh)
    target_col.objects.link(obj)
    return obj


def _basis_from_dir(dir_xy: tuple[float, float]) -> Matrix:
    """Devuelve rotación 3x3 donde local +Y apunta hacia dir_xy y local +X hacia derecha."""
    d = Vector((dir_xy[0], dir_xy[1], 0.0)).normalized()
    r = Vector((d.y, -d.x, 0.0))
    u = Vector((0.0, 0.0, 1.0))
    return Matrix((
        (r.x, d.x, u.x),
        (r.y, d.y, u.y),
        (r.z, d.z, u.z),
    ))


def _heading_z_from_nose_dir(dx: float, dy: float) -> float:
    """Convierte vector dirección deseada de la nariz (+Y local) a ángulo rot_z en radianes."""
    return math.atan2(-dx, dy)


def _make_flag_cloth_mat(img_path: Path) -> bpy.types.Material:
    """Material textil PBR realista (CERO emisión): tejido weave bump + sheen + translucidez solar."""
    name = "M4_SENIAT_Bandera_VE"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    out_n.location = (780, 0)
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.location = (560, 0)
    mix_sh.inputs["Fac"].default_value = 0.25
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 140)
    transl = nt.nodes.new("ShaderNodeBsdfTranslucent")
    transl.location = (260, -180)

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-440, 160)
    tex.image = _load_img(img_path, "sRGB")
    tex.extension = "CLIP"
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.location = (-120, 160)
    hsv.inputs["Saturation"].default_value = 0.88
    hsv.inputs["Value"].default_value = 0.86
    nt.links.new(tex.outputs["Color"], hsv.inputs["Color"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(hsv.outputs["Color"], transl.inputs["Color"])

    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.84
    _set_spec(bsdf, 0.14)
    if "Sheen" in bsdf.inputs:
        bsdf.inputs["Sheen"].default_value = 0.75
    elif "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.75
    if "Sheen Tint" in bsdf.inputs:
        bsdf.inputs["Sheen Tint"].default_value = 0.35

    # Relieve sutil de trama/urdimbre procedural
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-780, -260)
    wx = nt.nodes.new("ShaderNodeTexWave")
    wx.wave_type = "BANDS"
    wx.bands_direction = "X"
    wx.inputs["Scale"].default_value = 160.0
    wx.inputs["Distortion"].default_value = 0.0
    wx.location = (-520, -180)
    wy = nt.nodes.new("ShaderNodeTexWave")
    wy.wave_type = "BANDS"
    wy.bands_direction = "Y"
    wy.inputs["Scale"].default_value = 160.0
    wy.inputs["Distortion"].default_value = 0.0
    wy.location = (-520, -380)
    nt.links.new(tc.outputs["UV"], wx.inputs["Vector"])
    nt.links.new(tc.outputs["UV"], wy.inputs["Vector"])
    mx_w = nt.nodes.new("ShaderNodeMix")
    mx_w.data_type = "FLOAT"
    mx_w.inputs["Factor"].default_value = 0.5
    mx_w.location = (-260, -260)
    nt.links.new(wx.outputs["Fac"], mx_w.inputs["A"])
    nt.links.new(wy.outputs["Fac"], mx_w.inputs["B"])
    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = 0.09
    bmp.inputs["Distance"].default_value = 0.004
    bmp.location = (-40, -240)
    nt.links.new(mx_w.outputs["Result"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bmp.outputs["Normal"], transl.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(transl.outputs["BSDF"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out_n.inputs["Surface"])
    mat.blend_method = "OPAQUE"
    return mat


def _build_realistic_seniat_flag(
    target_col: bpy.types.Collection,
    pole_xy: Vector,
    r_drum: Vector,
    n_drum: Vector,
    mat_flag_cloth: bpy.types.Material,
    mat_steel: bpy.types.Material,
    mat_conc: bpy.types.Material,
) -> list[str]:
    """Construye asta arquitectónica completa + bandera simulada con física Cloth/Wind/Turbulence."""
    mat_brass = _make_pbr_solid("M4_SENIAT_Laton_Mastil", (0.78, 0.58, 0.22), metallic=0.95, roughness=0.22, specular=0.85)
    mat_rope = _make_pbr_solid("M4_SENIAT_Driza_Cuerda", (0.74, 0.72, 0.66), metallic=0.0, roughness=0.86, specular=0.12)
    mat_mast_ss = _make_pbr_solid("M4_SENIAT_Mastil_Inox", (0.74, 0.76, 0.79), metallic=0.94, roughness=0.24, specular=0.82)

    # Dirección del viento alisio costero (24° hacia el fondo-derecha para silueta 3/4 y luz rasante)
    wind_dir = (r_drum * math.cos(math.radians(24.0)) - n_drum * math.sin(math.radians(24.0))).normalized()
    wind_n = Vector((-wind_dir.y, wind_dir.x, 0.0)).normalized()

    # --- 1. Mástil arquitectónico (M4_SENIAT_Flagpole_Mast) ---
    bm_m = bmesh.new()
    # Plinto escalonado de concreto (2 niveles)
    _bm_box(bm_m, pole_xy + Vector((0, 0, 0.05)), (0.88, 0.88, 0.20), None, mat_idx=0)
    _bm_box(bm_m, pole_xy + Vector((0, 0, 0.27)), (0.60, 0.60, 0.24), None, mat_idx=0)

    def _tag_smooth(verts_list: list[Any], mat_idx: int, smooth: bool = True) -> None:
        vs = set(verts_list)
        for f in bm_m.faces:
            if all(v in vs for v in f.verts):
                f.material_index = mat_idx
                f.smooth = smooth

    # Brida circular inoxidable + 4 pernos de anclaje
    res_fl = bmesh.ops.create_cone(
        bm_m, cap_ends=True, cap_tris=False, segments=20,
        radius1=0.16, radius2=0.16, depth=0.04,
        matrix=Matrix.Translation(pole_xy + Vector((0, 0, 0.41))),
    )
    _tag_smooth(res_fl["verts"], 1, False)
    for ang_b in (45, 135, 225, 315):
        ra = math.radians(ang_b)
        bp = pole_xy + Vector((math.cos(ra) * 0.12, math.sin(ra) * 0.12, 0.44))
        rb = bmesh.ops.create_cone(
            bm_m, cap_ends=True, cap_tris=False, segments=6,
            radius1=0.016, radius2=0.016, depth=0.025,
            matrix=Matrix.Translation(bp),
        )
        _tag_smooth(rb["verts"], 2, False)

    # Fuste cónico de acero inoxidable cepillado (24 segmentos, Z=0.39..10.80)
    res_shaft = bmesh.ops.create_cone(
        bm_m, cap_ends=True, cap_tris=False, segments=24,
        radius1=0.072, radius2=0.042, depth=10.41,
        matrix=Matrix.Translation(pole_xy + Vector((0, 0, 0.39 + 10.41 * 0.5))),
    )
    _tag_smooth(res_shaft["verts"], 1, True)

    # Collarín / polea superior (truck) en Z=10.76
    res_tr = bmesh.ops.create_cone(
        bm_m, cap_ends=True, cap_tris=False, segments=20,
        radius1=0.078, radius2=0.072, depth=0.09,
        matrix=Matrix.Translation(pole_xy + Vector((0, 0, 10.76))),
    )
    _tag_smooth(res_tr["verts"], 1, True)

    # Esfera remate (finial) de latón/bronce pulido en Z=10.92
    res_ball = bmesh.ops.create_uvsphere(
        bm_m, u_segments=20, v_segments=12, radius=0.095,
        matrix=Matrix.Translation(pole_xy + Vector((0, 0, 10.92))),
    )
    _tag_smooth(res_ball["verts"], 2, True)

    # Driza vertical (cuerda mate gris-crema) + cornamusa + 2 mosquetones de latón
    rope_xy = pole_xy + wind_dir * 0.068
    res_rp = bmesh.ops.create_cone(
        bm_m, cap_ends=True, cap_tris=False, segments=8,
        radius1=0.007, radius2=0.007, depth=9.07,
        matrix=Matrix.Translation(rope_xy + Vector((0, 0, 1.65 + 9.07 * 0.5))),
    )
    _tag_smooth(res_rp["verts"], 3, True)
    # Cornamusa metálica a Z=1.65 m
    rot_w = Matrix(((wind_dir.x, wind_n.x, 0.0), (wind_dir.y, wind_n.y, 0.0), (0.0, 0.0, 1.0)))
    _bm_box(bm_m, pole_xy + wind_dir * 0.080 + Vector((0, 0, 1.65)), (0.045, 0.035, 0.08), rot_w, mat_idx=1)
    _bm_box(bm_m, pole_xy + wind_dir * 0.098 + Vector((0, 0, 1.65)), (0.018, 0.024, 0.24), rot_w, mat_idx=1)
    # Dos mosquetones de bronce conectando driza con ojales de la bandera
    for z_hook in (10.62, 9.14):
        rh = bmesh.ops.create_cone(
            bm_m, cap_ends=True, cap_tris=False, segments=10,
            radius1=0.016, radius2=0.016, depth=0.035,
            matrix=Matrix.Translation(rope_xy + Vector((0, 0, z_hook))),
        )
        _tag_smooth(rh["verts"], 2, True)

    _bm_box_uv(bm_m, 1.0)
    mm = bpy.data.meshes.new("M4_SENIAT_Flagpole_Mast")
    bm_m.to_mesh(mm)
    bm_m.free()
    for m in (mat_conc, mat_mast_ss, mat_brass, mat_rope):
        mm.materials.append(m)
    o_mast = bpy.data.objects.new("M4_SENIAT_Flagpole_Mast", mm)
    target_col.objects.link(o_mast)

    # --- 2. Bandera con física Cloth + Wind + Turbulence horneada a malla suave ---
    nx_f, nz_f = 48, 32
    fw_m, fh_m = 2.40, 1.56
    z_top_f = 10.66
    bm_f = bmesh.new()
    uv_f = bm_f.loops.layers.uv.verify()
    grid_v = []
    idx_pin_top_bot: list[int] = []
    idx_pin_mid: list[int] = []
    for iz in range(nz_f + 1):
        row = []
        v_frac = iz / nz_f  # 0 = borde superior, 1 = borde inferior
        vz = z_top_f - v_frac * fh_m
        for ix in range(nx_f + 1):
            u_frac = ix / nx_f
            # Perturbación inicial sutil (0.04 m) para romper simetría en la sim Cloth
            seed_disp = math.sin(u_frac * math.pi * 2.8 + v_frac * 1.2) * 0.04 * u_frac
            pos = rope_xy + wind_dir * (u_frac * fw_m) + wind_n * seed_disp
            pos.z = vz
            v = bm_f.verts.new(pos)
            row.append(v)
        grid_v.append(row)
    bm_f.verts.ensure_lookup_table()
    bm_f.verts.index_update()
    for iz in range(nz_f + 1):
        if iz <= 2 or iz >= nz_f - 2:
            idx_pin_top_bot.append(grid_v[iz][0].index)
        else:
            idx_pin_mid.append(grid_v[iz][0].index)
    for iz in range(nz_f):
        for ix in range(nx_f):
            f = bm_f.faces.new((grid_v[iz + 1][ix], grid_v[iz + 1][ix + 1], grid_v[iz][ix + 1], grid_v[iz][ix]))
            f.smooth = True
            u0, u1 = ix / nx_f, (ix + 1) / nx_f
            v0, v1 = 1.0 - (iz + 1) / nz_f, 1.0 - iz / nz_f
            for lp, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                lp[uv_f].uv = uv

    idx_tl = grid_v[0][0].index
    idx_tr = grid_v[0][nx_f].index
    idx_bot = [grid_v[nz_f][ix].index for ix in range(nx_f + 1)]
    m_sim = bpy.data.meshes.new("_tmp_flag_sim")
    bm_f.to_mesh(m_sim)
    bm_f.free()
    o_sim = bpy.data.objects.new("_tmp_flag_sim", m_sim)
    bpy.context.scene.collection.objects.link(o_sim)

    vg = o_sim.vertex_groups.new(name="Pin")
    vg.add(idx_pin_top_bot, 1.0, "REPLACE")
    vg.add(idx_pin_mid, 0.92, "REPLACE")

    cloth = o_sim.modifiers.new("FlagCloth", "CLOTH")
    cs = cloth.settings
    cs.quality = 6
    cs.mass = 0.12
    cs.tension_stiffness = 18.0
    cs.compression_stiffness = 18.0
    cs.shear_stiffness = 8.0
    cs.bending_stiffness = 0.08
    cs.air_damping = 0.8
    cs.vertex_group_mass = "Pin"
    cs.effector_weights.gravity = 0.18
    cloth.point_cache.frame_start = 1
    cloth.point_cache.frame_end = 40

    # Campos temporales Wind (local +Z) y Turbulence (parámetros verificados -> droop~0.49m, cross~0.50m, hem~0.38m)
    bpy.ops.object.effector_add(type="WIND", location=tuple(rope_xy - wind_dir * 1.5 + Vector((0, 0, 9.88))))
    o_wind = bpy.context.active_object
    o_wind.name = "_tmp_flag_wind"
    wind_vec = (wind_dir + Vector((0.0, 0.0, 0.08))).normalized()
    o_wind.rotation_euler = wind_vec.to_track_quat("Z", "Y").to_euler()
    o_wind.field.strength = 120.0
    o_wind.field.flow = 0.0
    if hasattr(o_wind.field, "noise"):
        o_wind.field.noise = 30.0
    o_wind.field.use_max_distance = False

    bpy.ops.object.effector_add(type="TURBULENCE", location=tuple(rope_xy + wind_dir * 1.2 + wind_n * 0.1 + Vector((0, 0, 9.88))))
    o_turb = bpy.context.active_object
    o_turb.name = "_tmp_flag_turb"
    o_turb.field.strength = 220.0
    if hasattr(o_turb.field, "size"):
        o_turb.field.size = 0.90
    o_turb.field.flow = 0.0
    if hasattr(o_turb.field, "noise"):
        o_turb.field.noise = 1.0

    # Simular 30 frames para obtener pliegues orgánicos S-wave y caída natural al borde libre
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 40
    for fnum in range(1, 31):
        scene.frame_set(fnum)
    deps = bpy.context.evaluated_depsgraph_get()
    ev_flag = o_sim.evaluated_get(deps)
    m_baked = bpy.data.meshes.new_from_object(ev_flag)
    m_baked.name = "M4_SENIAT_Flag_Cloth"
    m_baked.use_auto_smooth = False
    for poly in m_baked.polygons:
        poly.use_smooth = True
    m_baked.materials.clear()
    m_baked.materials.append(mat_flag_cloth)

    # Medición numérica de caída y ondulación real
    top_left_z = m_baked.vertices[idx_tl].co.z
    top_right_z = m_baked.vertices[idx_tr].co.z
    bot_zs = [m_baked.vertices[k].co.z for k in idx_bot]
    cross_vals = [(m_baked.vertices[k].co - rope_xy).dot(wind_n) for k in range(len(m_baked.vertices))]
    fly_z_droop = top_left_z - top_right_z
    cross_wave_amp = max(cross_vals) - min(cross_vals)
    z_hem_wave = max(bot_zs) - min(bot_zs)
    print(
        f"[M4] Bandera Cloth horneada (frame 30): verts={len(m_baked.vertices)} "
        f"fly_z_droop={fly_z_droop:.3f}m cross_wave_amp={cross_wave_amp:.3f}m z_hem_wave={z_hem_wave:.3f}m"
    )

    o_flag = bpy.data.objects.new("M4_SENIAT_Flag_Cloth", m_baked)
    target_col.objects.link(o_flag)

    # Limpieza de temporales y reset de frame
    for tmp_o in (o_sim, o_wind, o_turb):
        for col_u in list(tmp_o.users_collection):
            col_u.objects.unlink(tmp_o)
        bpy.data.objects.remove(tmp_o, do_unlink=True)
    if m_sim.users == 0:
        bpy.data.meshes.remove(m_sim)
    scene.frame_set(1)
    return [o_mast.name, o_flag.name]


# ==============================================================================
# 1. REMODELADO ARQUITECTÓNICO DE `aduanaseniat` (SENIAT BARCELONA)
# ==============================================================================

def _add_subtle_stucco_bump(mat: bpy.types.Material, scale: float = 28.0, strength: float = 0.055) -> None:
    """Agrega relieve sutil procedural de estuco/concreto (0 texturas extra, 0 VRAM extra)."""
    bsdf = get_bsdf(mat)
    if bsdf is None or not mat.use_nodes:
        return
    if bsdf.inputs["Normal"].is_linked:
        return
    nt = mat.node_tree
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-680, -240)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.location = (-440, -240)
    ns.inputs["Scale"].default_value = scale
    ns.inputs["Detail"].default_value = 6.0
    ns.inputs["Roughness"].default_value = 0.65
    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (-160, -240)
    bmp.inputs["Strength"].default_value = strength
    bmp.inputs["Distance"].default_value = 0.015
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
    nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])


def upgrade_aduanaseniat_architecture(
    cols: dict[str, bpy.types.Collection],
    paths: dict[str, Path],
    find_pbr_fn: Callable[[str, str], Path | None],
    ac_mesh: bpy.types.Mesh | None = None,
) -> dict[str, Any]:
    ad = bpy.data.objects.get("aduanaseniat")
    if ad is None or ad.type != "MESH":
        return {"skipped": "missing_aduanaseniat"}

    target_col = cols["M4_SVBC_Detalles_Prioritarios"]
    sdir = paths["textures_dir"] / "signage"
    mwa = ad.matrix_world

    # --- Materiales PBR fieles a fotos reales ---
    # Preservar aduanaseniat_mat01_ADUANASENIAT1 intacto (aerial_grass_rock requerido por V6)
    mat_conc_clean = _make_pbr_solid("M4_SENIAT_Concreto_Limpio", (0.78, 0.77, 0.74), metallic=0.0, roughness=0.68, specular=0.22)
    _add_subtle_stucco_bump(mat_conc_clean, scale=28.0, strength=0.055)
    mat_alu = _make_pbr_solid("M4_SENIAT_Aluminio_Anod", (0.56, 0.59, 0.63), metallic=0.78, roughness=0.28, specular=0.65)
    mat_alu_dark = _make_pbr_solid("M4_SENIAT_Aluminio_Osc", (0.16, 0.19, 0.23), metallic=0.72, roughness=0.34, specular=0.55)
    mat_vinotinto = _make_pbr_solid("M4_SENIAT_Friso_Vinotinto", (0.22, 0.020, 0.042), metallic=0.18, roughness=0.38, specular=0.50)
    mat_glass_navy = _make_pbr_solid("M4_SENIAT_Vidrio_Navy", (0.032, 0.088, 0.155), metallic=0.38, roughness=0.06, specular=0.92)
    mat_glass_sky = _make_pbr_solid("M4_SENIAT_Vidrio_Azul_Curvo", (0.055, 0.165, 0.295), metallic=0.42, roughness=0.05, specular=0.95)
    mat_glass_canopy = _make_pbr_solid("M4_SENIAT_Vidrio_Marquesina", (0.12, 0.28, 0.38), metallic=0.15, roughness=0.08, specular=0.90, alpha=0.58)
    mat_steel_rail = _make_pbr_solid("M4_SENIAT_Acero_Inox", (0.76, 0.78, 0.80), metallic=0.92, roughness=0.22, specular=0.80)
    mat_step_conc = _make_pbr_solid("M4_SENIAT_Concreto_Escalon", (0.64, 0.63, 0.60), metallic=0.0, roughness=0.78, specular=0.20)
    mat_sign_logo = _make_sign_mat("M4_SENIAT_Sign_Logo", sdir / "seniat_logo_2k.png", roughness=0.32, emission_strength=0.06)
    mat_sign_title = _make_sign_mat("M4_SENIAT_Sign_Title", sdir / "seniat_aduana_title_2k.png", roughness=0.34, emission_strength=0.05)
    mat_sign_curved = _make_sign_mat("M4_SENIAT_Banner_Curvo", sdir / "seniat_curved_banner_2k.png", roughness=0.28, use_alpha=True, emission_strength=0.08)
    mat_flag_vz = _make_flag_cloth_mat(sdir / "bandera_venezuela_1k.png")

    # Actualizar materiales nativos de aduanaseniat (excepto mat01 césped)
    for m in ad.data.materials:
        if m is None or not m.use_nodes:
            continue
        mu = m.name.upper()
        bsdf = get_bsdf(m)
        if bsdf is None or "ADUANASENIAT1" in mu:
            continue
        if "ADUANASENIAT0" in mu or "ADUANASENIAT3" in mu or "ADUANASENIAT4" in mu or "ADUANASENIAT5" in mu:
            # Concreto arquitectónico limpio crema/gris (evita fantasmas de rótulos FSX tras placas 3D)
            for l in list(bsdf.inputs["Base Color"].links):
                m.node_tree.links.remove(l)
            bsdf.inputs["Base Color"].default_value = (0.72, 0.71, 0.68, 1.0)
            bsdf.inputs["Roughness"].default_value = 0.70
            _set_spec(bsdf, 0.24)
            _add_subtle_stucco_bump(m, scale=28.0, strength=0.055)
        elif "ADUANASENIAT2" in mu:
            for l in list(bsdf.inputs["Base Color"].links):
                m.node_tree.links.remove(l)
            bsdf.inputs["Base Color"].default_value = (0.032, 0.088, 0.155, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.36
            bsdf.inputs["Roughness"].default_value = 0.06
            _set_spec(bsdf, 0.92)
        elif "ADUANASENIAT6" in mu:
            for l in list(bsdf.inputs["Base Color"].links):
                m.node_tree.links.remove(l)
            bsdf.inputs["Base Color"].default_value = (0.055, 0.165, 0.295, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.42
            bsdf.inputs["Roughness"].default_value = 0.05
            _set_spec(bsdf, 0.95)
        elif m.name == "aduanaseniat_mat07":
            bsdf.inputs["Base Color"].default_value = (0.50, 0.53, 0.57, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.68
            bsdf.inputs["Roughness"].default_value = 0.34
            _set_spec(bsdf, 0.55)

    created: list[str] = []

    # --- A. Parteluces y travesaños 3D en los 4 ventanales verticales mat[2] ---
    bm_w = bmesh.new()
    m2_idx = next((i for i, m in enumerate(ad.data.materials) if m and "ADUANASENIAT2" in m.name.upper()), None)
    if m2_idx is not None:
        groups: dict[tuple[int, int, int], list[Vector]] = {}
        group_ns: dict[tuple[int, int, int], list[Vector]] = {}
        for p in ad.data.polygons:
            if p.material_index != m2_idx:
                continue
            wn = (mwa.to_3x3() @ p.normal).normalized()
            vs = [mwa @ ad.data.vertices[vi].co for vi in p.vertices]
            ctr = sum(vs, Vector((0.0, 0.0, 0.0))) / len(vs)
            key = (int(round(wn.x * 5)), int(round(wn.y * 5)), int(round(ctr.x / 6.0)))
            groups.setdefault(key, []).extend(vs)
            group_ns.setdefault(key, []).append(wn)
        for key, pts in groups.items():
            wn = sum(group_ns[key], Vector((0.0, 0.0, 0.0))).normalized()
            n_h = Vector((wn.x, wn.y, 0.0)).normalized()
            right = Vector((-n_h.y, n_h.x, 0.0)).normalized()
            up = Vector((0.0, 0.0, 1.0))
            orig = sum(pts, Vector((0.0, 0.0, 0.0))) / len(pts)
            us = [(p - orig).dot(right) for p in pts]
            zs = [p.z for p in pts]
            u0, u1 = min(us), max(us)
            z0, z1 = min(zs), max(zs)
            w = u1 - u0
            h = z1 - z0
            if w < 0.8 or h < 2.0:
                continue
            ctr = orig + right * (0.5 * (u0 + u1))
            ctr.z = 0.5 * (z0 + z1)
            rot_m = Matrix((
                (right.x, n_h.x, up.x),
                (right.y, n_h.y, up.y),
                (right.z, n_h.z, up.z),
            ))
            # Panel vidrio navy +0.03 m delante del gris plano
            _bm_box(bm_w, ctr + n_h * 0.025, (w, 0.04, h), rot_m, mat_idx=1)
            # Marco perimetral + parteluz central + 5 travesaños en aluminio 3D
            fw = 0.14
            fd = 0.11
            _bm_box(bm_w, ctr - right * (w * 0.5) + n_h * 0.055, (fw, fd, h + fw), rot_m, mat_idx=0)
            _bm_box(bm_w, ctr + right * (w * 0.5) + n_h * 0.055, (fw, fd, h + fw), rot_m, mat_idx=0)
            if w >= 2.2:
                _bm_box(bm_w, ctr + n_h * 0.055, (0.09, fd, h), rot_m, mat_idx=0)
            for frac in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
                p_bar = Vector((ctr.x, ctr.y, z0 + h * frac)) + n_h * 0.055
                _bm_box(bm_w, p_bar, (w + fw, fd, 0.10), rot_m, mat_idx=0)
    _bm_box_uv(bm_w, 0.5)
    mw_obj = bpy.data.meshes.new("M4_SENIAT_Window_Mullions")
    bm_w.to_mesh(mw_obj)
    bm_w.free()
    mw_obj.materials.append(mat_alu)
    mw_obj.materials.append(mat_glass_navy)
    o_win = bpy.data.objects.new("M4_SENIAT_Window_Mullions", mw_obj)
    target_col.objects.link(o_win)
    created.append(o_win.name)

    # --- B. Tambor curvo frontal NO (muro cortina + parteluces + friso vinotinto + gráfica curva) ---
    m6_idx = next((i for i, m in enumerate(ad.data.materials) if m and "ADUANASENIAT6" in m.name.upper()), None)
    curve_cols: list[Vector] = []
    z_top_drum = 10.39
    z_bot_drum = 0.0
    # Exact measured drum center & outward axis (facing NW toward Cam_M4_08, zero atan2 ±pi branch cut)
    drum_ctr = Vector((197.90, -232.75, 0.0))
    n_drum = Vector((-0.70710678, 0.70710678, 0.0))
    r_drum = Vector((-n_drum.y, n_drum.x, 0.0))  # (-0.7071, -0.7071, 0): viewer-left NE -> viewer-right SW
    if m6_idx is not None:
        raw_pts = []
        for p in ad.data.polygons:
            if p.material_index != m6_idx:
                continue
            for vi in p.vertices:
                raw_pts.append(mwa @ ad.data.vertices[vi].co)
        # Dedup XY de las columnas del arco curvo
        seen_xy: list[Vector] = []
        for pt in raw_pts:
            if pt.z > 5.0 and all(math.hypot(pt.x - s.x, pt.y - s.y) > 0.35 for s in seen_xy):
                seen_xy.append(Vector((pt.x, pt.y, 0.0)))
        if len(seen_xy) >= 4:
            def _theta(p: Vector) -> float:
                rel = p - drum_ctr
                return math.atan2(rel.dot(r_drum), rel.dot(n_drum))
            curve_cols = sorted(seen_xy, key=_theta)
            z_top_drum = max(p.z for p in raw_pts)
            z_bot_drum = max(-0.08, min(p.z for p in raw_pts))

    bm_c = bmesh.new()
    uv_c = bm_c.loops.layers.uv.verify()
    if len(curve_cols) >= 4:
        arc_pts = curve_cols
        # 1. Parteluces verticales 3D + vidrio azul cielo detrás
        for i_c, cp in enumerate(arc_pts):
            out_n = (cp - drum_ctr).normalized()
            right = Vector((-out_n.y, out_n.x, 0.0))
            rot_m = Matrix(((right.x, out_n.x, 0.0), (right.y, out_n.y, 0.0), (0.0, 0.0, 1.0)))
            _bm_box(
                bm_c,
                Vector((cp.x, cp.y, 0.5 * (z_bot_drum + 9.48))) + out_n * 0.06,
                (0.10, 0.14, 9.48 - z_bot_drum),
                rot_m,
                mat_idx=0,
            )
            if i_c < len(arc_pts) - 1:
                p0 = arc_pts[i_c]
                p1 = arc_pts[i_c + 1]
                seg = p1 - p0
                slen = seg.length
                if slen < 0.05:
                    continue
                seg_r = seg / slen
                seg_n = Vector((seg_r.y, -seg_r.x, 0.0)).normalized()
                if seg_n.dot((p0 - drum_ctr)) < 0:
                    seg_n = -seg_n
                srot = Matrix(((seg_r.x, seg_n.x, 0.0), (seg_r.y, seg_n.y, 0.0), (0.0, 0.0, 1.0)))
                mid_xy = (p0 + p1) * 0.5
                # Travesaños horizontales (incl. zócalo y dintel)
                for z_bar in (0.35, 3.35, 6.35, 9.42):
                    _bm_box(bm_c, Vector((mid_xy.x, mid_xy.y, z_bar)) + seg_n * 0.06, (slen + 0.08, 0.14, 0.12), srot, mat_idx=0)
                # Vidrio reflectante azul cielo sobre arco FSX (+0.02 m)
                _bm_box(bm_c, Vector((mid_xy.x, mid_xy.y, 4.90)) + seg_n * 0.02, (slen + 0.02, 0.04, 9.10), srot, mat_idx=2)
                # Friso superior curvo VINOTINTO institucional (fiel a mazo4f_seniat.jpg)
                _bm_box(bm_c, Vector((mid_xy.x, mid_xy.y, 10.02)) + seg_n * 0.18, (slen + 0.14, 0.34, 1.16), srot, mat_idx=1)
                # Remate metálico plateado superior del friso
                _bm_box(bm_c, Vector((mid_xy.x, mid_xy.y, 10.62)) + seg_n * 0.22, (slen + 0.16, 0.42, 0.10), srot, mat_idx=0)

        # 2. Panel curvo de rotulación SENIAT únicamente en el arco frontal (-55°..+55°) facing Cam_M4_08
        front_segs: list[tuple[Vector, Vector, float]] = []
        for i_c in range(len(arc_pts) - 1):
            p0, p1 = arc_pts[i_c], arc_pts[i_c + 1]
            mid_rel = (p0 + p1) * 0.5 - drum_ctr
            th_deg = math.degrees(math.atan2(mid_rel.dot(r_drum), mid_rel.dot(n_drum)))
            if -55.0 <= th_deg <= 55.0:
                front_segs.append((p0, p1, (p1 - p0).length))
        tot_len = max(sum(s[2] for s in front_segs), 1e-3)
        z_b0, z_b1 = 6.62, 9.18
        acc = 0.0
        for p0, p1, slen in front_segs:
            n0 = (p0 - drum_ctr).normalized()
            n1 = (p1 - drum_ctr).normalized()
            u0 = acc / tot_len
            acc += slen
            u1 = acc / tot_len
            v0 = bm_c.verts.new(Vector((p0.x, p0.y, z_b0)) + n0 * 0.16)
            v1 = bm_c.verts.new(Vector((p1.x, p1.y, z_b0)) + n1 * 0.16)
            v2 = bm_c.verts.new(Vector((p1.x, p1.y, z_b1)) + n1 * 0.16)
            v3 = bm_c.verts.new(Vector((p0.x, p0.y, z_b1)) + n0 * 0.16)
            f = bm_c.faces.new((v0, v1, v2, v3))
            f.material_index = 3
            for lp, uv in zip(f.loops, ((u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0))):
                lp[uv_c].uv = uv
    _bm_box_uv_skip = set()
    for f in bm_c.faces:
        if f.material_index == 3:
            _bm_box_uv_skip.add(f)
    for f in bm_c.faces:
        if f in _bm_box_uv_skip:
            continue
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            co = lp.vert.co
            lp[uv_c].uv = (co.x * 0.4, co.y * 0.4) if (az >= ax and az >= ay) else ((co.y * 0.4, co.z * 0.4) if ax >= ay else (co.x * 0.4, co.z * 0.4))
    mc = bpy.data.meshes.new("M4_SENIAT_Curved_Facade")
    bm_c.to_mesh(mc)
    bm_c.free()
    mc.materials.append(mat_alu)
    mc.materials.append(mat_vinotinto)
    mc.materials.append(mat_glass_sky)
    mc.materials.append(mat_sign_curved)
    o_curve = bpy.data.objects.new("M4_SENIAT_Curved_Facade", mc)
    target_col.objects.link(o_curve)
    created.append(o_curve.name)

    # --- C. Placas 3D nítidas en fachada SE (Cam_M4_06) y pilón NO (Cam_M4_08) ---
    # Normales y centros reales medidos desde mat[4] / mat[5] / mat[3] en aduanaseniat
    n_se = Vector((0.717, -0.697, 0.0)).normalized()
    n_nw = Vector((-0.605, 0.796, 0.0)).normalized()
    o_s1 = _add_framed_sign(
        "M4_SENIAT_Sign_SE_Logo", target_col,
        Vector((198.25, -243.65, 8.85)), n_se, 5.1, 2.55, mat_sign_logo, mat_alu_dark, depth=0.07, border=0.08,
    )
    o_s2 = _add_framed_sign(
        "M4_SENIAT_Sign_SE_Title", target_col,
        Vector((205.55, -236.15, 8.85)), n_se, 8.2, 2.05, mat_sign_title, mat_alu_dark, depth=0.07, border=0.08,
    )
    o_s3 = _add_framed_sign(
        "M4_SENIAT_Sign_NW_Pylon_Logo", target_col,
        Vector((187.33, -232.26, 9.78)) + n_nw * 0.08, n_nw, 4.6, 1.06, mat_sign_logo, mat_alu_dark, depth=0.07, border=0.06,
    )
    o_s4 = _add_framed_sign(
        "M4_SENIAT_Sign_NW_Pylon_Title", target_col,
        Vector((200.60, -222.10, 9.78)) + n_nw * 0.08, n_nw, 5.0, 1.06, mat_sign_title, mat_alu_dark, depth=0.07, border=0.06,
    )
    created.extend([o_s1.name, o_s2.name, o_s3.name, o_s4.name])

    # --- D. Marquesinas, escalones, parapeto azotea, cuarto técnico y asta bandera ---
    bm_e = bmesh.new()
    uv_e = bm_e.loops.layers.uv.verify()
    # Marquesina de acceso + escalones en fachada SE (visible en Cam_M4_06)
    r_se = Vector((-n_se.y, n_se.x, 0.0)).normalized()
    rot_se = Matrix(((r_se.x, n_se.x, 0.0), (r_se.y, n_se.y, 0.0), (0.0, 0.0, 1.0)))
    se_door = Vector((201.95, -239.95, 0.0))
    _bm_box(bm_e, se_door + n_se * 1.45 + Vector((0, 0, 3.35)), (5.6, 2.7, 0.14), rot_se, mat_idx=0)
    _bm_box(bm_e, se_door + n_se * 1.45 + Vector((0, 0, 3.24)), (5.2, 2.3, 0.06), rot_se, mat_idx=2)
    for sx in (-2.55, 2.55):
        _bm_box(bm_e, se_door + r_se * sx + n_se * 2.55 + Vector((0, 0, 1.65)), (0.14, 0.14, 3.35), rot_se, mat_idx=1)
    # Escalones SE + pasamanos inox
    for st_i, (dz, d_out, dep) in enumerate(((0.12, 0.70, 1.4), (0.28, 1.45, 0.9), (0.44, 2.10, 0.7))):
        _bm_box(bm_e, se_door + n_se * (3.0 - d_out) + Vector((0, 0, dz * 0.5)), (5.4, dep, max(0.16, dz)), rot_se, mat_idx=3)
    for sx in (-2.4, 2.4):
        _bm_box(bm_e, se_door + r_se * sx + n_se * 1.55 + Vector((0, 0, 0.98)), (0.05, 2.6, 0.05), rot_se, mat_idx=4)
        _bm_box(bm_e, se_door + r_se * sx + n_se * 2.75 + Vector((0, 0, 0.48)), (0.05, 0.05, 0.98), rot_se, mat_idx=4)
    # Puerta doble vidrio/aluminio bajo marquesina SE (vestíbulo oscuro, hojas gemelas, parteluz, travesaño, zócalos y tiradores inox)
    _bm_box(bm_e, se_door + n_se * 0.04 + Vector((0, 0, 1.55)), (3.4, 0.08, 2.85), rot_se, mat_idx=1)  # fondo vestíbulo oscuro
    _bm_box(bm_e, se_door + n_se * 0.14 + Vector((0, 0, 1.55)), (3.4, 0.10, 2.85), rot_se, mat_idx=0)  # marco perimetral alu
    _bm_box(bm_e, se_door + n_se * 0.19 + Vector((0, 0, 2.62)), (3.12, 0.06, 0.42), rot_se, mat_idx=5)  # montante superior (transom)
    _bm_box(bm_e, se_door + n_se * 0.21 + Vector((0, 0, 2.38)), (3.30, 0.10, 0.09), rot_se, mat_idx=0)  # travesaño Z=2.38
    for sx_l in (-0.79, 0.79):
        _bm_box(bm_e, se_door + r_se * sx_l + n_se * 0.19 + Vector((0, 0, 1.24)), (1.46, 0.06, 2.18), rot_se, mat_idx=5)  # hoja vidrio
        _bm_box(bm_e, se_door + r_se * sx_l + n_se * 0.215 + Vector((0, 0, 0.26)), (1.44, 0.05, 0.22), rot_se, mat_idx=4)  # zócalo inox
    _bm_box(bm_e, se_door + n_se * 0.22 + Vector((0, 0, 1.52)), (0.09, 0.10, 2.74), rot_se, mat_idx=0)  # parteluz central
    for sx_h in (-0.14, 0.14):
        _bm_box(bm_e, se_door + r_se * sx_h + n_se * 0.28 + Vector((0, 0, 1.18)), (0.04, 0.05, 0.90), rot_se, mat_idx=4)  # tirador inox
        for zh_s in (0.80, 1.56):
            _bm_box(bm_e, se_door + r_se * sx_h + n_se * 0.245 + Vector((0, 0, zh_s)), (0.035, 0.06, 0.035), rot_se, mat_idx=4)

    # Marquesina de entrada curva frontal NO + escalones (alineada tangente al tambor curvo)
    r_nw = r_drum
    rot_nw = Matrix(((r_nw.x, n_drum.x, 0.0), (r_nw.y, n_drum.y, 0.0), (0.0, 0.0, 1.0)))
    nw_entry = Vector((191.85, -226.70, 0.0))
    _bm_box(bm_e, nw_entry + n_drum * 1.85 + Vector((0, 0, 3.45)), (6.6, 3.2, 0.16), rot_nw, mat_idx=6)
    _bm_box(bm_e, nw_entry + n_drum * 1.85 + Vector((0, 0, 3.30)), (6.0, 2.7, 0.06), rot_nw, mat_idx=2)
    for sx in (-3.0, 3.0):
        _bm_box(bm_e, nw_entry + r_nw * sx + n_drum * 3.15 + Vector((0, 0, 1.70)), (0.16, 0.16, 3.40), rot_nw, mat_idx=1)
    # Puerta doble arquitectónica frontal NO (vestíbulo oscuro, transom, zócalos y tiradores inox)
    _bm_box(bm_e, nw_entry + n_drum * 0.26 + Vector((0, 0, 1.60)), (3.8, 0.10, 2.95), rot_nw, mat_idx=1)  # fondo vestíbulo oscuro
    _bm_box(bm_e, nw_entry + n_drum * 0.35 + Vector((0, 0, 1.60)), (3.8, 0.14, 2.95), rot_nw, mat_idx=0)  # marco perimetral alu
    _bm_box(bm_e, nw_entry + n_drum * 0.42 + Vector((0, 0, 2.66)), (3.46, 0.08, 0.46), rot_nw, mat_idx=5)  # montante superior (transom)
    _bm_box(bm_e, nw_entry + n_drum * 0.44 + Vector((0, 0, 2.38)), (3.68, 0.12, 0.10), rot_nw, mat_idx=0)  # travesaño Z=2.38
    for sx_l in (-0.88, 0.88):
        _bm_box(bm_e, nw_entry + r_nw * sx_l + n_drum * 0.42 + Vector((0, 0, 1.24)), (1.62, 0.08, 2.18), rot_nw, mat_idx=5)  # hoja vidrio
        _bm_box(bm_e, nw_entry + r_nw * sx_l + n_drum * 0.455 + Vector((0, 0, 0.26)), (1.58, 0.06, 0.22), rot_nw, mat_idx=4)  # zócalo inox
    _bm_box(bm_e, nw_entry + n_drum * 0.45 + Vector((0, 0, 1.56)), (0.10, 0.12, 2.82), rot_nw, mat_idx=0)  # parteluz central
    for sx_h in (-0.14, 0.14):
        _bm_box(bm_e, nw_entry + r_nw * sx_h + n_drum * 0.52 + Vector((0, 0, 1.18)), (0.045, 0.055, 0.90), rot_nw, mat_idx=4)  # tirador inox
        for zh_s in (0.80, 1.56):
            _bm_box(bm_e, nw_entry + r_nw * sx_h + n_drum * 0.48 + Vector((0, 0, zh_s)), (0.038, 0.065, 0.038), rot_nw, mat_idx=4)
    # Escalones NO + pasamanos dobles inox
    for dz, dep in ((0.18, 2.8), (0.36, 1.8)):
        _bm_box(bm_e, nw_entry + n_drum * 1.65 + Vector((0, 0, dz * 0.5)), (6.4, dep, dz), rot_nw, mat_idx=3)
    for sx in (-2.9, 2.9):
        _bm_box(bm_e, nw_entry + r_nw * sx + n_drum * 1.65 + Vector((0, 0, 0.98)), (0.05, 2.7, 0.05), rot_nw, mat_idx=4)
        _bm_box(bm_e, nw_entry + r_nw * sx + n_drum * 2.92 + Vector((0, 0, 0.49)), (0.05, 0.05, 0.98), rot_nw, mat_idx=4)
        _bm_box(bm_e, nw_entry + r_nw * sx + n_drum * 0.78 + Vector((0, 0, 0.58)), (0.05, 0.05, 0.80), rot_nw, mat_idx=4)

    # Cuarto técnico / lucernario en azotea (Z=10.39 m)
    roof_ctr = Vector((197.9, -234.0, 10.39))
    _bm_box(bm_e, roof_ctr + Vector((0, 0, 1.15)), (6.4, 5.2, 2.30), rot_se, mat_idx=7)
    _bm_box(bm_e, roof_ctr + Vector((0, 0, 2.38)), (6.7, 5.5, 0.16), rot_se, mat_idx=1)

    for f in bm_e.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            co = lp.vert.co
            lp[uv_e].uv = (co.x * 0.35, co.y * 0.35) if (az >= ax and az >= ay) else ((co.y * 0.35, co.z * 0.35) if ax >= ay else (co.x * 0.35, co.z * 0.35))

    me = bpy.data.meshes.new("M4_SENIAT_Canopy_Steps_Roof")
    bm_e.to_mesh(me)
    bm_e.free()
    for m in (mat_alu, mat_alu_dark, mat_glass_canopy, mat_step_conc, mat_steel_rail, mat_glass_navy, mat_vinotinto, mat_conc_clean):
        me.materials.append(m)
    o_ext = bpy.data.objects.new("M4_SENIAT_Canopy_Steps_Roof", me)
    target_col.objects.link(o_ext)
    created.append(o_ext.name)

    # Mástil arquitectónico + bandera Cloth/Wind/Turbulence realista en flanco exterior despejado
    pole_xy = Vector((178.5, -228.5, 0.0))
    flag_objs = _build_realistic_seniat_flag(
        target_col, pole_xy, r_drum, n_drum, mat_flag_vz, mat_steel_rail, mat_step_conc,
    )
    created.extend(flag_objs)

    # 4 HVAC en azotea de aduanaseniat si existe la malla real
    ac_placed = 0
    if ac_mesh is not None:
        ac_z = 10.39
        for i_ac, (dx, dy) in enumerate(((-2.8, 3.8), (-1.2, 3.8), (2.4, 3.2), (4.0, 3.2))):
            p = Vector((197.9, -234.0, ac_z)) + r_se * dx + n_se * dy
            ao = bpy.data.objects.new(f"M4_SENIAT_RoofAC_{i_ac:02d}", ac_mesh)
            ao.location = p
            ao.rotation_euler = Euler((0.0, 0.0, math.radians(-52.75)), "XYZ")
            target_col.objects.link(ao)
            created.append(ao.name)
            ac_placed += 1

    return {"seniat_objects": len(created), "seniat_roof_ac": ac_placed, "curve_cols": len(curve_cols)}


# ==============================================================================
# 2. REMODELADO ARQUITECTÓNICO DE `HANAGARES_1` (EMPRESAS REALES SVBC)
# ==============================================================================

H1_ANG_DEG = -12.80
H1_ANG_RAD = math.radians(H1_ANG_DEG)
H1_U = Vector((math.cos(H1_ANG_RAD), math.sin(H1_ANG_RAD), 0.0))      # ESE along row
H1_V = Vector((-math.sin(H1_ANG_RAD), math.cos(H1_ANG_RAD), 0.0))     # NNW across rows


def h1_uv_to_world(u: float, v: float, z: float = 0.0) -> Vector:
    return H1_U * u + H1_V * v + Vector((0.0, 0.0, z))


def upgrade_hanagares1_architecture(
    cols: dict[str, bpy.types.Collection],
    paths: dict[str, Path],
    find_pbr_fn: Callable[[str, str], Path | None],
) -> dict[str, Any]:
    h1 = bpy.data.objects.get("HANAGARES_1")
    if h1 is None:
        return {"skipped": "missing_HANAGARES_1"}

    target_col = cols["M4_SVBC_Detalles_Prioritarios"]
    sdir = paths["textures_dir"] / "signage"

    # --- Mejorar materiales PBR de HANAGARES_1 (quitar ladrillo oxidado repetitivo) ---
    for m in h1.data.materials:
        if m is None or not m.use_nodes:
            continue
        mu = m.name.upper()
        bsdf = get_bsdf(m)
        if bsdf is None:
            continue
        if "TECHO1" in mu:
            bsdf.inputs["Metallic"].default_value = 0.58
            bsdf.inputs["Roughness"].default_value = 0.36
            _set_spec(bsdf, 0.60)
        elif "PARED_C" in mu:
            # Concreto arquitectónico limpio blanco-gris en vez de ladrillo oxidado
            for l in list(bsdf.inputs["Base Color"].links):
                m.node_tree.links.remove(l)
            bsdf.inputs["Base Color"].default_value = (0.76, 0.77, 0.78, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.02
            bsdf.inputs["Roughness"].default_value = 0.64
            _set_spec(bsdf, 0.25)
        elif "STEEL_BRUSHED" in mu:
            bsdf.inputs["Metallic"].default_value = 0.48
            bsdf.inputs["Roughness"].default_value = 0.34
            _set_spec(bsdf, 0.58)
        elif "CONCRETE_CUAD" in mu:
            bsdf.inputs["Roughness"].default_value = 0.76
            _set_spec(bsdf, 0.20)

    # Materiales nuevos para detalles M4_H1_*
    mat_alu_frame = _make_pbr_solid("M4_H1_Alu_Frame", (0.72, 0.75, 0.79), metallic=0.72, roughness=0.30, specular=0.62)
    mat_alu_panel = _make_pbr_solid("M4_H1_Alu_Panel_Perf", (0.78, 0.80, 0.83), metallic=0.72, roughness=0.30, specular=0.62)
    nt_ap = mat_alu_panel.node_tree
    bsdf_ap = get_bsdf(mat_alu_panel)
    if bsdf_ap is not None:
        tc_ap = nt_ap.nodes.new("ShaderNodeTexCoord")
        tc_ap.location = (-560, -180)
        wv_ap = nt_ap.nodes.new("ShaderNodeTexWave")
        wv_ap.wave_type = "BANDS"
        wv_ap.bands_direction = "X"
        wv_ap.inputs["Scale"].default_value = 28.0
        wv_ap.inputs["Distortion"].default_value = 0.0
        wv_ap.location = (-340, -180)
        bmp_ap = nt_ap.nodes.new("ShaderNodeBump")
        bmp_ap.inputs["Strength"].default_value = 0.24
        bmp_ap.inputs["Distance"].default_value = 0.02
        bmp_ap.location = (-120, -180)
        nt_ap.links.new(tc_ap.outputs["Object"], wv_ap.inputs["Vector"])
        nt_ap.links.new(wv_ap.outputs["Fac"], bmp_ap.inputs["Height"])
        nt_ap.links.new(bmp_ap.outputs["Normal"], bsdf_ap.inputs["Normal"])
    mat_track_dark = _make_pbr_solid("M4_H1_Track_Dark", (0.14, 0.16, 0.19), metallic=0.75, roughness=0.38)
    mat_fascia_white = _make_pbr_solid("M4_H1_Fascia_Blanca", (0.90, 0.91, 0.92), metallic=0.08, roughness=0.44)
    mat_office_blue = _make_pbr_solid("M4_H1_Oficina_Azul", (0.34, 0.49, 0.64), metallic=0.05, roughness=0.55)
    mat_office_glass = _make_pbr_solid("M4_H1_Oficina_Vidrio", (0.04, 0.09, 0.14), metallic=0.35, roughness=0.08, specular=0.90)
    mat_led = _make_pbr_solid("M4_H1_LED_HighBay", (1.0, 0.96, 0.86), roughness=0.20, emission=(1.0, 0.95, 0.82), emission_strength=6.5)
    mat_yellow_line = _make_pbr_solid("M4_H1_Linea_Amarilla", (0.94, 0.74, 0.08), roughness=0.62, specular=0.22)
    mat_hazard = _make_sign_mat("M4_H1_Hazard_Stripes", sdir / "sign_h1_hazard_stripes.png", roughness=0.50, emission_strength=0.0)
    for _nh in mat_hazard.node_tree.nodes:
        if _nh.type == "TEX_IMAGE":
            _nh.extension = "REPEAT"

    rot_h1 = Matrix(((H1_U.x, H1_V.x, 0.0), (H1_U.y, H1_V.y, 0.0), (0.0, 0.0, 1.0)))

    # Filas de bahías exactas medidas sobre HANAGARES_1
    row_defs = [
        ("R1_NNW", [-24.1, 10.1, 44.3, 78.5], 34.2, 163.5, +1.0, 7.30, 120.2, [
            "sign_h1_aviatechs.png", "sign_h1_aviatechs.png", "sign_h1_sundance.png", "sign_h1_fbo.png",
        ]),
        ("R2_SSE", [-24.1, 10.1, 44.3, 78.5, 112.7], 34.2, 201.8, -1.0, 7.30, 231.2, [
            "sign_h1_pdvsa.png", "sign_h1_aviatechs.png", "sign_h1_avior_reg.png", "sign_h1_aeroejecutivos.png", "sign_h1_aeroclub.png",
        ]),
        ("R2_NNW", [-24.1, 10.1, 44.3, 78.5, 112.7], 34.2, 261.7, +1.0, 7.30, 232.2, [
            "sign_h1_aviatechs.png", "sign_h1_fbo.png", "sign_h1_sundance.png", "sign_h1_tas.png", "sign_h1_baer.png",
        ]),
        ("R3_SSE", [-24.8, -0.3, 24.2, 48.7, 73.2, 97.7, 122.2], 24.5, 294.0, -1.0, 6.10, 315.5, [
            "sign_h1_tas.png", "sign_h1_fbo.png", "sign_h1_saa.png", "sign_h1_helisur.png", "sign_h1_inac.png", "sign_h1_baer.png", "sign_h1_aviatechs.png",
        ]),
    ]

    # --- 1. Portones corredizos de aluminio semiabiertos (dejan ~68% libre, ~23.2 m en R1/R2) ---
    bm_d = bmesh.new()
    # --- 2. Protectores de columna amarillo/negro (1.6 m alto) ---
    bm_h = bmesh.new()
    # --- 3. Oficinas/mezzanines interiores + fascias blancas + LEDs industriales ---
    bm_o = bmesh.new()
    # --- 4. Líneas amarillas de entrada en plataforma ---
    bm_l = bmesh.new()

    sign_objs: list[str] = []
    sign_mat_cache: dict[str, bpy.types.Material] = {}

    def _get_sign_mat(fn: str) -> bpy.types.Material:
        if fn not in sign_mat_cache:
            sign_mat_cache[fn] = _make_sign_mat(f"M4_Sign_{fn[:-4]}", sdir / fn, roughness=0.34, emission_strength=0.07)
        return sign_mat_cache[fn]

    for rname, u_starts, w_bay, v_mouth, open_dir, z_eave, v_back, signs in row_defs:
        n_out = H1_V * open_dir
        # Columnas en cada junta entre bahías
        col_us = list(u_starts) + [u_starts[-1] + w_bay]
        for cu in col_us:
            cp = h1_uv_to_world(cu, v_mouth, 0.85)
            _bm_box(bm_h, cp, (0.76, 0.76, 1.65), rot_h1, mat_idx=0)
            # Base de concreto pequeña
            _bm_box(bm_d, h1_uv_to_world(cu, v_mouth, 0.14), (0.60, 0.60, 0.10), rot_h1, mat_idx=2)

        for bi, u0 in enumerate(u_starts):
            uc = u0 + w_bay * 0.5
            # Riel inferior y guía superior
            _bm_box(bm_d, h1_uv_to_world(uc, v_mouth, 0.12), (w_bay - 0.6, 0.24, 0.08), rot_h1, mat_idx=2)
            # Portones corredizos a media altura (3.1 m, fiel a aviatechs_frente.jpg): 2 hojas a los lados
            leaf_w = w_bay * 0.15
            leaf_h = 3.10
            for side in (-1.0, 1.0):
                lu = (u0 + 0.35 + leaf_w * 0.5) if side < 0 else (u0 + w_bay - 0.35 - leaf_w * 0.5)
                lp = h1_uv_to_world(lu, v_mouth + open_dir * 0.12, 0.14 + leaf_h * 0.5)
                _bm_box(bm_d, lp, (leaf_w, 0.10, leaf_h), rot_h1, mat_idx=1)
                # Marco perimetral + cruceta aluminio
                _bm_box(bm_d, lp + Vector((0, 0, leaf_h * 0.5)), (leaf_w + 0.08, 0.15, 0.12), rot_h1, mat_idx=0)
                _bm_box(bm_d, lp - Vector((0, 0, leaf_h * 0.5)), (leaf_w + 0.08, 0.15, 0.12), rot_h1, mat_idx=0)
                for frac in (-0.48, 0.0, 0.48):
                    _bm_box(bm_d, lp + H1_U * (frac * leaf_w), (0.10, 0.15, leaf_h), rot_h1, mat_idx=0)
                _bm_box(bm_d, lp, (leaf_w, 0.14, 0.08), rot_h1, mat_idx=0)

            # Fascia blanca frontal a lo largo del alero + cartel corporativo 2K (debajo de la corona del arco)
            _bm_box(bm_o, h1_uv_to_world(uc, v_mouth + open_dir * 0.22, z_eave - 0.30), (w_bay - 0.2, 0.16, 0.62), rot_h1, mat_idx=0)
            s_fn = signs[bi % len(signs)]
            sw = min(13.2, w_bay * 0.44)
            sh = sw * (320.0 / 1536.0)
            sign_ctr = h1_uv_to_world(uc, v_mouth + open_dir * 0.36, z_eave + 0.55)
            so = _add_framed_sign(
                f"M4_H1_Sign_{rname}_B{bi + 1}", target_col,
                sign_ctr, n_out, sw, sh, _get_sign_mat(s_fn), mat_track_dark, depth=0.06, border=0.06,
            )
            sign_objs.append(so.name)

            # Luminarias LED high-bay bajo el techo para iluminar aviones en el interior oscuro
            v_led_1 = v_mouth - open_dir * (6.5 if rname != "R3_SSE" else 5.2)
            v_led_2 = v_mouth - open_dir * (14.5 if rname != "R3_SSE" else 11.0)
            for du in (-w_bay * 0.20, w_bay * 0.20):
                for vl in (v_led_1, v_led_2):
                    _bm_box(bm_o, h1_uv_to_world(uc + du, vl, z_eave - 0.22), (2.4, 0.55, 0.10), rot_h1, mat_idx=3)

            # Oficinas/mezzanine 2 pisos en el muro posterior en Row 1 NNW y Row 2 SSE
            if rname in ("R1_NNW", "R2_SSE"):
                off_w = w_bay * 0.56
                off_d = 4.6
                off_h = 5.0
                off_ctr = h1_uv_to_world(uc, v_back + open_dir * (off_d * 0.5), 0.10 + off_h * 0.5)
                _bm_box(bm_o, off_ctr, (off_w, off_d, off_h), rot_h1, mat_idx=1)
                # Franja de ventanales tintados planta alta y puerta/ventana planta baja
                _bm_box(bm_o, off_ctr + n_out * (off_d * 0.5 + 0.04) + Vector((0, 0, 1.05)), (off_w * 0.80, 0.06, 1.25), rot_h1, mat_idx=2)
                _bm_box(bm_o, off_ctr + n_out * (off_d * 0.5 + 0.04) + Vector((0, 0, -1.05)), (off_w * 0.52, 0.06, 1.65), rot_h1, mat_idx=2)
                # Mural interior de la misma empresa sobre pared de oficina
                if bi < 4 and rname == "R2_SSE":
                    m_in = _add_framed_sign(
                        f"M4_H1_InnerSign_{rname}_B{bi + 1}", target_col,
                        off_ctr + n_out * (off_d * 0.5 + 0.08) + Vector((0, 0, -0.05)),
                        n_out, min(8.0, off_w * 0.45), min(1.66, off_w * 0.45 * 320.0 / 1536.0),
                        _get_sign_mat(s_fn), mat_alu_frame, depth=0.05, border=0.05,
                    )
                    sign_objs.append(m_in.name)

            # Línea amarilla de guía entrando a la bahía
            _bm_box(bm_l, h1_uv_to_world(uc, v_mouth - open_dir * 4.0, 0.118), (0.18, 22.0, 0.015), rot_h1, mat_idx=0)
            # Barra transversal de parada T dentro de la bahía
            _bm_box(bm_l, h1_uv_to_world(uc, v_mouth - open_dir * 10.5, 0.118), (2.2, 0.18, 0.015), rot_h1, mat_idx=0)

    _bm_box_uv(bm_d, 0.5)
    md = bpy.data.meshes.new("M4_H1_Sliding_Doors")
    bm_d.to_mesh(md); bm_d.free()
    md.materials.append(mat_alu_frame); md.materials.append(mat_alu_panel); md.materials.append(mat_track_dark)
    o_d = bpy.data.objects.new("M4_H1_Sliding_Doors", md); target_col.objects.link(o_d)

    # UVs verticales 0..1 exactas para franjas amarillo/negro
    uv_h = bm_h.loops.layers.uv.verify()
    for f in bm_h.faces:
        for lp in f.loops:
            co = lp.vert.co
            lp[uv_h].uv = ((co.x + co.y) * 0.65, co.z * 0.65)
    mh = bpy.data.meshes.new("M4_H1_Column_Hazards")
    bm_h.to_mesh(mh); bm_h.free()
    mh.materials.append(mat_hazard)
    o_h = bpy.data.objects.new("M4_H1_Column_Hazards", mh); target_col.objects.link(o_h)

    _bm_box_uv(bm_o, 0.25)
    mo = bpy.data.meshes.new("M4_H1_Offices_And_LEDs")
    bm_o.to_mesh(mo); bm_o.free()
    mo.materials.append(mat_fascia_white); mo.materials.append(mat_office_blue); mo.materials.append(mat_office_glass); mo.materials.append(mat_led)
    o_o = bpy.data.objects.new("M4_H1_Offices_And_LEDs", mo); target_col.objects.link(o_o)

    _bm_box_uv(bm_l, 0.5)
    ml = bpy.data.meshes.new("M4_H1_Apron_Markings")
    bm_l.to_mesh(ml); bm_l.free()
    ml.materials.append(mat_yellow_line)
    o_l = bpy.data.objects.new("M4_H1_Apron_Markings", ml); target_col.objects.link(o_l)

    return {"h1_core_objs": 4, "h1_sign_objs": len(sign_objs), "h1_rows": len(row_defs)}


# ==============================================================================
# 3. REMODELADO ARQUITECTÓNICO DE `HANAGARES_2` (AVIOR, ISCAR/AMERIJET, RUTACA)
# ==============================================================================

def upgrade_hanagares2_architecture(
    cols: dict[str, bpy.types.Collection],
    paths: dict[str, Path],
    find_pbr_fn: Callable[[str, str], Path | None],
) -> dict[str, Any]:
    h2 = bpy.data.objects.get("HANAGARES_2")
    if h2 is None or h2.type != "MESH":
        return {"skipped": "missing_HANAGARES_2"}

    target_col = cols["M4_SVBC_Detalles_Prioritarios"]
    sdir = paths["textures_dir"] / "signage"
    mw2 = h2.matrix_world
    mw2_inv = mw2.inverted()

    # --- Mejorar materiales PBR de HANAGARES_2 + sustituir logos 2K ---
    for m in h2.data.materials:
        if m is None or not m.use_nodes:
            continue
        mu = m.name.upper()
        bsdf = get_bsdf(m)
        if bsdf is None:
            continue
        if "TECHO_H" in mu:
            for l in list(bsdf.inputs["Base Color"].links):
                m.node_tree.links.remove(l)
            bsdf.inputs["Base Color"].default_value = (0.48, 0.052, 0.042, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.44
            bsdf.inputs["Roughness"].default_value = 0.36
            _set_spec(bsdf, 0.56)
        elif "LOGOAVIOR" in mu:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE":
                    n.image = _load_img(sdir / "logo_avior_2k.png", "sRGB")
            bsdf.inputs["Roughness"].default_value = 0.32
        elif "ISCAR_1" in mu:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE":
                    n.image = _load_img(sdir / "iscar_amerijet_banner_2k.png", "sRGB")
            bsdf.inputs["Roughness"].default_value = 0.34
        elif "ISCAR_2" in mu:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE":
                    n.image = _load_img(sdir / "iscar_cargo_wall_2k.png", "sRGB")
            bsdf.inputs["Roughness"].default_value = 0.44
        elif "DOORS0258" in mu:
            bsdf.inputs["Metallic"].default_value = 0.46
            bsdf.inputs["Roughness"].default_value = 0.36
            _set_spec(bsdf, 0.55)
        elif "VENT_1" in mu:
            bsdf.inputs["Roughness"].default_value = 0.08
            bsdf.inputs["Metallic"].default_value = 0.25
            _set_spec(bsdf, 0.88)

    # --- Apertura NO destructiva (solo en memoria) de 3 portones DOORS0258 visibles en Cam_M4_04 ---
    portals = [
        ("AVIOR_NE_H2", Vector((171.8, -320.2, 0.0)) + Vector((-0.60, 0.80, 0.0)) * 0.35, Vector((0.80, 0.60, 0.0)).normalized(), 12.20, 11.65),
        ("ISCAR_NE_H3", Vector((116.4, -248.6, 0.0)), Vector((0.80, 0.60, 0.0)).normalized(), 6.35, 8.15),
        ("RUTACA_SE_H4", Vector((53.1, -185.7, 0.0)), Vector((0.60, -0.80, 0.0)).normalized(), 10.85, 7.15),
    ]
    d_idx = next((i for i, m in enumerate(h2.data.materials) if m and "DOORS0258" in m.name.upper()), None)
    opened_faces = 0
    if d_idx is not None:
        bm = bmesh.new()
        bm.from_mesh(h2.data)
        to_del = []
        for f in bm.faces:
            if f.material_index != d_idx:
                continue
            wpts = [mw2 @ v.co for v in f.verts]
            wc = sum(wpts, Vector((0.0, 0.0, 0.0))) / len(wpts)
            z_max = max(p.z for p in wpts)
            if wc.z < 0.05:
                continue
            for pname, pctr, pn, half_w, h_lim in portals:
                pt = Vector((-pn.y, pn.x, 0.0))
                d_n = abs((wc - pctr).dot(pn))
                d_t = abs((wc - pctr).dot(pt))
                if d_n < 1.8 and d_t <= half_w and z_max <= h_lim + 0.15:
                    to_del.append(f)
                    break
        if to_del:
            opened_faces = len(to_del)
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
            bm.to_mesh(h2.data)
            h2.data.update()
        bm.free()

    # --- Interiores, pisos epóxicos, cerchas, luces LED, rieles, puertas apiladas, ventiladores y letreros ---
    mat_epoxy = _make_pbr_solid("M4_H2_Piso_Epoxico", (0.28, 0.30, 0.33), metallic=0.05, roughness=0.38, specular=0.42)
    mat_inner = _make_pbr_solid("M4_H2_Interior_Oscuro", (0.14, 0.16, 0.19), metallic=0.28, roughness=0.62)
    mat_steel = _make_pbr_solid("M4_H2_Acero_Riel", (0.58, 0.61, 0.66), metallic=0.76, roughness=0.34, specular=0.62)
    mat_door_leaf = _make_pbr_solid("M4_H2_Hoja_Puerta", (0.68, 0.70, 0.72), metallic=0.48, roughness=0.38, specular=0.52)
    mat_red_trim = _make_pbr_solid("M4_H2_Cumbrera_Roja", (0.44, 0.048, 0.040), metallic=0.46, roughness=0.35)
    mat_led = _make_pbr_solid("M4_H2_LED_Interior", (1.0, 0.96, 0.88), roughness=0.20, emission=(1.0, 0.95, 0.85), emission_strength=7.5)
    mat_frame_dark = _make_pbr_solid("M4_H2_Marco_Osc", (0.12, 0.14, 0.18), metallic=0.70, roughness=0.36)

    mat_avior = _make_sign_mat("M4_H2_Sign_Avior", sdir / "logo_avior_2k.png", roughness=0.32, emission_strength=0.08)
    mat_iscar = _make_sign_mat("M4_H2_Sign_ISCAR", sdir / "iscar_amerijet_banner_2k.png", roughness=0.34, emission_strength=0.07)
    mat_rutaca = _make_sign_mat("M4_H2_Sign_Rutaca", sdir / "rutaca_hangar4_2k.png", roughness=0.32, emission_strength=0.08)

    bm_i = bmesh.new()
    # 1. Interiores + puertas corredizas abiertas a los lados + cerchas + LEDs
    for pname, pctr, pn, half_w, h_lim in portals:
        pt = Vector((-pn.y, pn.x, 0.0)).normalized()
        rot_p = Matrix(((pt.x, pn.x, 0.0), (pt.y, pn.y, 0.0), (0.0, 0.0, 1.0)))
        depth = 34.0 if pname != "RUTACA_SE_H4" else 22.0
        roof_z = 14.5 if pname == "AVIOR_NE_H2" else (9.5 if pname == "ISCAR_NE_H3" else 6.8)
        door_h = 11.45 if pname == "AVIOR_NE_H2" else (7.95 if pname == "ISCAR_NE_H3" else 6.95)

        # Piso epóxico interior Z=0.12
        _bm_box(bm_i, pctr - pn * (depth * 0.5) + Vector((0, 0, 0.12)), (half_w * 2.0 - 0.6, depth, 0.06), rot_p, mat_idx=0)
        # Pared trasera interior oscura (da profundidad real sin z-fighting)
        _bm_box(bm_i, pctr - pn * (depth - 0.6) + Vector((0, 0, roof_z * 0.45)), (half_w * 1.9, 0.25, roof_z * 0.88), rot_p, mat_idx=1)
        # Riel superior de acero para puertas corredizas
        _bm_box(bm_i, pctr + pn * 0.28 + Vector((0, 0, door_h + 0.18)), (half_w * 2.45, 0.32, 0.30), rot_p, mat_idx=2)
        # Hojas de puerta corrediza apiladas a izquierda y derecha del vano abierto
        for side in (-1.0, 1.0):
            _bm_box(bm_i, pctr + pt * (side * (half_w + 1.85)) + pn * 0.30 + Vector((0, 0, door_h * 0.5)), (3.2, 0.26, door_h), rot_p, mat_idx=3)
        # Cerchas interiores + luminarias LED encendidas
        for d_in in (4.5, 11.5, 18.5):
            if d_in < depth - 2.0:
                _bm_box(bm_i, pctr - pn * d_in + Vector((0, 0, roof_z - 0.85)), (half_w * 1.85, 0.35, 0.42), rot_p, mat_idx=2)
                for tx in (-half_w * 0.45, 0.0, half_w * 0.45):
                    _bm_box(bm_i, pctr - pn * d_in + pt * tx + Vector((0, 0, roof_z - 1.15)), (2.8, 0.65, 0.12), rot_p, mat_idx=5)

    # 2. Cumbreras metálicas + extractores eólicos de techo en los 3 hangares rojos (picos reales medidos)
    ridge_specs = [
        (Vector((156.2, -332.0, 15.32)), Vector((0.80, 0.60, 0.0)).normalized(), 39.5),
        (Vector((90.0, -244.9, 15.37)), Vector((0.80, 0.60, 0.0)).normalized(), 37.5),
        (Vector((41.0, -169.6, 12.31)), Vector((0.60, -0.80, 0.0)).normalized(), 38.0),
    ]
    for rc, rn, rlen in ridge_specs:
        rt = Vector((-rn.y, rn.x, 0.0)).normalized()
        rm = Matrix(((rt.x, rn.x, 0.0), (rt.y, rn.y, 0.0), (0.0, 0.0, 1.0)))
        _bm_box(bm_i, rc, (0.75, rlen, 0.28), rm, mat_idx=4)
        for off in (-rlen * 0.32, 0.0, rlen * 0.32):
            vp = rc + rn * off + Vector((0, 0, 0.55))
            res_v = bmesh.ops.create_cone(
                bm_i, cap_ends=True, cap_tris=False, segments=12,
                radius1=0.62, radius2=0.48, depth=0.72,
                matrix=Matrix.Translation(vp),
            )
            vset = set(res_v["verts"])
            for f in bm_i.faces:
                if all(v in vset for v in f.verts):
                    f.material_index = 2

    # 3. Marquesina metálica de muelle de carga en ISCAR Hangar #3 (NE derecha del portón)
    isc_n = Vector((0.80, 0.60, 0.0)).normalized()
    isc_t = Vector((-isc_n.y, isc_n.x, 0.0)).normalized()
    isc_rot = Matrix(((isc_t.x, isc_n.x, 0.0), (isc_t.y, isc_n.y, 0.0), (0.0, 0.0, 1.0)))
    dock_ctr = Vector((116.4, -248.6, 0.0)) + isc_t * 18.0 + isc_n * 2.2
    _bm_box(bm_i, dock_ctr + Vector((0, 0, 4.4)), (16.5, 4.4, 0.16), isc_rot, mat_idx=2)
    for dx in (-7.6, 0.0, 7.6):
        _bm_box(bm_i, dock_ctr + isc_t * dx + isc_n * 1.9 + Vector((0, 0, 2.2)), (0.18, 0.18, 4.4), isc_rot, mat_idx=2)

    _bm_box_uv(bm_i, 0.25)
    mi = bpy.data.meshes.new("M4_H2_Interiors_And_Details")
    bm_i.to_mesh(mi); bm_i.free()
    for m in (mat_epoxy, mat_inner, mat_steel, mat_door_leaf, mat_red_trim, mat_led):
        mi.materials.append(m)
    o_i = bpy.data.objects.new("M4_H2_Interiors_And_Details", mi); target_col.objects.link(o_i)

    # 4. Carteles corporativos 2K nítidos dentro de los hastiales y fascias de los 3 hangares rojos
    s_av = _add_framed_sign(
        "M4_H2_Sign_Avior_NE", target_col,
        Vector((172.0, -320.0, 12.70)) + isc_n * 0.48,
        isc_n, 8.4, 2.35, mat_avior, mat_frame_dark, depth=0.08, border=0.08,
    )
    s_is = _add_framed_sign(
        "M4_H2_Sign_ISCAR_NE", target_col,
        Vector((105.2, -233.4, 9.55)) + isc_n * 0.42,
        isc_n, 16.4, 2.85, mat_iscar, mat_frame_dark, depth=0.08, border=0.08,
    )
    rut_n = Vector((0.60, -0.80, 0.0)).normalized()
    s_ru = _add_framed_sign(
        "M4_H2_Sign_Rutaca_SE", target_col,
        Vector((53.1, -185.7, 8.48)) + rut_n * 0.45,
        rut_n, 10.8, 2.25, mat_rutaca, mat_frame_dark, depth=0.08, border=0.08,
    )

    return {
        "h2_opened_door_faces": opened_faces,
        "h2_signs": [s_av.name, s_is.name, s_ru.name],
    }


# ==============================================================================
# 4. FLOTA 100% CIVIL DENTRO DE HANGARES + EQUIPOS GSE REALES
# ==============================================================================

def _build_tow_tug_mesh() -> bpy.types.Mesh:
    """Tractor remolcador de aviación general blanco (fiel a aviatechs_frente.jpg)."""
    bm = bmesh.new()
    m_white = _make_pbr_solid("M4_GSE_Tug_Blanco", (0.90, 0.91, 0.92), metallic=0.15, roughness=0.34, specular=0.55)
    m_dark = _make_pbr_solid("M4_GSE_Tug_Osc", (0.12, 0.13, 0.15), metallic=0.18, roughness=0.68)
    m_yel = _make_pbr_solid("M4_GSE_Tug_Amarillo", (0.94, 0.72, 0.06), metallic=0.12, roughness=0.40)
    m_glass = _make_pbr_solid("M4_GSE_Tug_Vidrio", (0.05, 0.10, 0.15), metallic=0.25, roughness=0.08, specular=0.90)
    # Chasis + carrocería
    _bm_box(bm, Vector((0, 0, 0.55)), (1.35, 2.75, 0.58), None, 0)
    _bm_box(bm, Vector((0, -0.35, 1.05)), (1.28, 1.05, 0.48), None, 3)
    # Barra de tiro amarilla adelante (+Y)
    _bm_box(bm, Vector((0, 2.15, 0.32)), (0.10, 1.75, 0.10), None, 2)
    _bm_box(bm, Vector((0, 3.00, 0.32)), (0.55, 0.10, 0.10), None, 2)
    # Baliza techo ámbar
    _bm_box(bm, Vector((0, -0.35, 1.38)), (0.22, 0.22, 0.16), None, 2)
    # 4 ruedas
    for sx in (-0.68, 0.68):
        for sy in (-0.85, 0.85):
            r = bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=12,
                radius1=0.28, radius2=0.28, depth=0.20,
                matrix=Matrix.Translation((sx, sy, 0.28)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y"),
            )
            vs = set(r["verts"])
            for f in bm.faces:
                if all(v in vs for v in f.verts):
                    f.material_index = 1
    _bm_box_uv(bm, 0.5)
    mesh = bpy.data.meshes.new("M4_Mesh_Tow_Tug")
    bm.to_mesh(mesh); bm.free()
    for m in (m_white, m_dark, m_yel, m_glass):
        mesh.materials.append(m)
    return mesh


def _build_gpu_cart_mesh() -> bpy.types.Mesh:
    """Carro generador GPU blanco sobre ruedas (fiel a aviatechs_frente.jpg)."""
    bm = bmesh.new()
    m_white = _make_pbr_solid("M4_GSE_GPU_Blanco", (0.91, 0.92, 0.93), metallic=0.20, roughness=0.35)
    m_dark = _make_pbr_solid("M4_GSE_GPU_Osc", (0.14, 0.15, 0.17), metallic=0.25, roughness=0.65)
    m_yel = _make_pbr_solid("M4_GSE_GPU_Cable", (0.95, 0.74, 0.08), metallic=0.05, roughness=0.46)
    _bm_box(bm, Vector((0, 0, 0.88)), (1.15, 2.05, 1.05), None, 0)
    _bm_box(bm, Vector((0, 0, 0.34)), (1.20, 2.15, 0.12), None, 1)
    # Rejilla lateral + bobina cable amarillo
    _bm_box(bm, Vector((0.59, 0.20, 0.92)), (0.04, 0.85, 0.55), None, 1)
    _bm_box(bm, Vector((0.0, 1.15, 0.65)), (0.55, 0.24, 0.45), None, 2)
    _bm_box(bm, Vector((0.0, 1.55, 0.34)), (0.08, 0.95, 0.08), None, 1)
    for sx in (-0.60, 0.60):
        for sy in (-0.68, 0.68):
            r = bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=12,
                radius1=0.24, radius2=0.24, depth=0.16,
                matrix=Matrix.Translation((sx, sy, 0.24)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y"),
            )
            vs = set(r["verts"])
            for f in bm.faces:
                if all(v in vs for v in f.verts):
                    f.material_index = 1
    _bm_box_uv(bm, 0.5)
    mesh = bpy.data.meshes.new("M4_Mesh_GPU_Cart")
    bm.to_mesh(mesh); bm.free()
    for m in (m_white, m_dark, m_yel):
        mesh.materials.append(m)
    return mesh


def _build_maint_stairs_mesh() -> bpy.types.Mesh:
    """Escalera/plataforma rodante amarilla de mantenimiento aeronáutico."""
    bm = bmesh.new()
    m_yel = _make_pbr_solid("M4_GSE_Stairs_Amarillo", (0.94, 0.72, 0.06), metallic=0.25, roughness=0.38)
    m_dark = _make_pbr_solid("M4_GSE_Stairs_Osc", (0.16, 0.17, 0.19), metallic=0.55, roughness=0.50)
    # Plataforma superior
    _bm_box(bm, Vector((0, 0.65, 2.15)), (1.45, 1.15, 0.12), None, 1)
    # Escalones
    for k in range(8):
        t = k / 7.0
        _bm_box(bm, Vector((0, -1.55 + t * 1.65, 0.25 + t * 1.85)), (1.30, 0.26, 0.08), None, 1)
    # Largueros y barandas amarillas
    for sx in (-0.70, 0.70):
        _bm_box(bm, Vector((sx, 0.65, 2.65)), (0.06, 1.15, 0.06), None, 0)
        _bm_box(bm, Vector((sx, 0.10, 1.08)), (0.08, 0.08, 2.16), None, 0)
        _bm_box(bm, Vector((sx, 1.18, 1.40)), (0.08, 0.08, 2.80), None, 0)
        _bm_box(bm, Vector((sx, -1.55, 0.45)), (0.08, 0.08, 0.90), None, 0)
        _bm_box(bm, Vector((sx, -0.72, 1.62)), (0.06, 2.25, 0.06), Matrix.Rotation(math.radians(48), 3, "X"), 0)
        _bm_box(bm, Vector((sx, -0.15, 0.18)), (0.10, 2.75, 0.10), None, 0)
    _bm_box_uv(bm, 0.5)
    mesh = bpy.data.meshes.new("M4_Mesh_Maint_Stairs")
    bm.to_mesh(mesh); bm.free()
    mesh.materials.append(m_yel); mesh.materials.append(m_dark)
    return mesh


def _build_tool_chest_mesh() -> bpy.types.Mesh:
    """Carro de herramientas rojo de mecánica aeronáutica (ligero, 0 texturas extra)."""
    bm = bmesh.new()
    m_red = _make_pbr_solid("M4_GSE_ToolChest_Rojo", (0.58, 0.045, 0.045), metallic=0.38, roughness=0.30, specular=0.65)
    m_chr = _make_pbr_solid("M4_GSE_ToolChest_Cromo", (0.80, 0.82, 0.85), metallic=0.92, roughness=0.22, specular=0.80)
    m_dark = _make_pbr_solid("M4_GSE_ToolChest_Osc", (0.10, 0.11, 0.13), metallic=0.15, roughness=0.72)
    # Cuerpo principal y tapa goma antideslizante
    _bm_box(bm, Vector((0, 0, 0.54)), (0.92, 0.48, 0.78), None, 0)
    _bm_box(bm, Vector((0, 0, 0.945)), (0.94, 0.50, 0.03), None, 2)
    # Asa lateral cromada
    _bm_box(bm, Vector((0.52, 0, 0.82)), (0.04, 0.36, 0.04), None, 1)
    for sy in (-0.16, 0.16):
        _bm_box(bm, Vector((0.48, sy, 0.82)), (0.08, 0.03, 0.03), None, 1)
    # 6 gavetas frontales (+Y) con tiradores cromados
    for i_d, (zd, hd) in enumerate(((0.85, 0.07), (0.76, 0.07), (0.67, 0.07), (0.56, 0.10), (0.43, 0.12), (0.28, 0.14))):
        _bm_box(bm, Vector((0, 0.248, zd)), (0.82, 0.018, hd - 0.012), None, 0)
        _bm_box(bm, Vector((0, 0.268, zd + hd * 0.15)), (0.72, 0.020, 0.020), None, 1)
    # 4 ruedas pivotantes
    for sx in (-0.37, 0.37):
        for sy in (-0.17, 0.17):
            r = bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=10,
                radius1=0.075, radius2=0.075, depth=0.05,
                matrix=Matrix.Translation((sx, sy, 0.075)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y"),
            )
            vs = set(r["verts"])
            for f in bm.faces:
                if all(v in vs for v in f.verts):
                    f.material_index = 2
    _bm_box_uv(bm, 1.0)
    mesh = bpy.data.meshes.new("M4_Mesh_Tool_Chest")
    bm.to_mesh(mesh); bm.free()
    for m in (m_red, m_chr, m_dark):
        mesh.materials.append(m)
    return mesh


def _decimate_mesh(mesh: bpy.types.Mesh, ratio: float, weld_dist: float = 0.0) -> bpy.types.Mesh:
    """Reduce vértices vía Weld opcional + Decimate y elimina la malla original huérfana."""
    old_name = mesh.name
    old_v = len(mesh.vertices)
    tmp_o = bpy.data.objects.new("_tmp_dec", mesh)
    bpy.context.scene.collection.objects.link(tmp_o)
    if weld_dist > 0.0:
        wm = tmp_o.modifiers.new("Weld", "WELD")
        wm.merge_threshold = weld_dist
    dm = tmp_o.modifiers.new("Dec", "DECIMATE")
    dm.ratio = ratio
    deps = bpy.context.evaluated_depsgraph_get()
    ev = tmp_o.evaluated_get(deps)
    new_m = bpy.data.meshes.new_from_object(ev)
    bpy.context.scene.collection.objects.unlink(tmp_o)
    bpy.data.objects.remove(tmp_o)
    if mesh.users == 0:
        bpy.data.meshes.remove(mesh)
    new_m.name = old_name
    print(f"[M4] Decimate {old_name}: {old_v} -> {len(new_m.vertices)} verts (ratio={ratio}, weld={weld_dist})")
    return new_m


def _enhance_civil_aircraft_pbr() -> int:
    count = 0
    for nm in ("CITATION_II", "ESDG", "aia_737_200", "aia_737_200_01", "aia_emb_120", "bell_214st"):
        obj = bpy.data.objects.get(nm)
        if obj is None or obj.type != "MESH" or obj.data is None:
            continue
        for m in obj.data.materials:
            if m is None or not m.use_nodes:
                continue
            bsdf = get_bsdf(m)
            if bsdf is None or m.blend_method == "BLEND":
                continue
            mu = m.name.upper()
            if any(k in mu for k in ("GLASS", "WNDSHLD", "WIN")):
                bsdf.inputs["Roughness"].default_value = 0.06
                bsdf.inputs["Metallic"].default_value = 0.25
                _set_spec(bsdf, 0.92)
            elif any(k in mu for k in ("GEAR", "WHEEL", "TIRE")):
                bsdf.inputs["Roughness"].default_value = 0.62
            elif any(k in mu for k in ("FAN", "NACELLE", "PROP", "CHROME", "METAL")):
                bsdf.inputs["Metallic"].default_value = 0.72
                bsdf.inputs["Roughness"].default_value = 0.26
            else:
                bsdf.inputs["Roughness"].default_value = 0.24
                _set_spec(bsdf, 0.62)
            count += 1
    return count


def _bake_normalized_copy(src_mesh: bpy.types.Mesh, name: str, scale: float = 1.0, rot_z_deg: float = 0.0, z_shift_override: float | None = None) -> tuple[bpy.types.Mesh, float]:
    """Crea copia independiente normalizada (nariz +Y, min_z=0.0) sin alterar la aeronave base."""
    m = src_mesh.copy()
    m.name = name
    xf = Matrix.Rotation(math.radians(rot_z_deg), 4, "Z") @ Matrix.Diagonal((scale, scale, scale, 1.0))
    m.transform(xf)
    zs = [v.co.z for v in m.vertices]
    zmin = min(zs) if z_shift_override is None else z_shift_override
    m.transform(Matrix.Translation((0.0, 0.0, -zmin)))
    m.update()
    xs = [v.co.x for v in m.vertices]; ys = [v.co.y for v in m.vertices]; zs2 = [v.co.z for v in m.vertices]
    return m, round(max(xs) - min(xs), 2)


def populate_hangar_aircraft_and_gse(
    cols: dict[str, bpy.types.Collection],
    paths: dict[str, Path],
    load_shared_fn: Callable[..., tuple[bpy.types.Mesh, Vector]],
) -> dict[str, Any]:
    target_col = cols["M4_SVBC_Detalles_Prioritarios"]
    models_dir = paths["models_dir"]

    ac_pbr_count = _enhance_civil_aircraft_pbr()

    # 1. Mallas civiles compartidas (base SVBC ya verificadas nariz = +Y)
    ac_meshes: dict[str, bpy.types.Mesh] = {}
    for key, src_name in (
        ("citation2", "CITATION_II"),
        ("citationx", "ESDG"),
        ("emb120", "aia_emb_120"),
        ("b737", "aia_737_200"),
        ("bell214", "bell_214st"),
    ):
        src = bpy.data.objects.get(src_name)
        if src and src.data:
            m_norm, span = _bake_normalized_copy(src.data, f"M4_SharedAC_{key}", scale=1.0, rot_z_deg=0.0)
            ac_meshes[key] = m_norm

    # 2. Cargar Cessna 172 real de BlenderKit (nariz original -Y -> rotar 180° Z a +Y, escalar a 11.0 m, decimar para T4)
    cessna_p = models_dir / "bk_cessna_172" / "bk_cessna_172.glb"
    if cessna_p.is_file():
        m_raw, _ = load_shared_fn("m4_bk_cessna172", cessna_p, "gltf", max_img_dim=1024, remove_subsurf=True)
        raw_span = max(v.co.x for v in m_raw.vertices) - min(v.co.x for v in m_raw.vertices)
        sc = 11.0 / max(raw_span, 1e-3)
        m_cessna, _ = _bake_normalized_copy(m_raw, "M4_SharedAC_cessna172", scale=sc, rot_z_deg=180.0)
        if m_raw.users == 0:
            bpy.data.meshes.remove(m_raw)
        m_cessna = _decimate_mesh(m_cessna, ratio=0.38)
        ac_meshes["cessna172"] = m_cessna

    # 3. Cargar props GSE reales BlenderKit (NO cargamos bk_exec_jet militar ni bk_toolbox de 47 imágenes!)
    gse_meshes: dict[str, bpy.types.Mesh] = {}
    gse_specs = [
        ("forklift", models_dir / "bk_forklift" / "bk_forklift.glb", {"target_height_m": 2.75}),
        ("container", models_dir / "bk_cargo_container" / "bk_cargo_container.glb", {"target_height_m": 2.55}),
        ("pallet", models_dir / "bk_eur_pallet" / "bk_eur_pallet.glb", {"target_height_m": 0.144}),
        ("cone", models_dir / "bk_traffic_cone" / "bk_traffic_cone.glb", {"target_height_m": 0.78}),
    ]
    for gkey, gpath, gkw in gse_specs:
        if gpath.is_file():
            gm, _ = load_shared_fn(f"m4_bk_{gkey}", gpath, "gltf", max_img_dim=1024, remove_subsurf=True, **gkw)
            if gkey == "container":
                gm = _decimate_mesh(gm, ratio=0.08, weld_dist=0.01)
                gm.name = "M4_SharedGSE_container"
            elif gkey == "forklift":
                gm_old = gm
                gm, _ = _bake_normalized_copy(gm_old, "M4_SharedGSE_forklift", scale=1.0, rot_z_deg=180.0)
                if gm_old.users == 0:
                    bpy.data.meshes.remove(gm_old)
                gm = _decimate_mesh(gm, ratio=0.45)
            gse_meshes[gkey] = gm

    gse_meshes["tow_tug"] = _build_tow_tug_mesh()
    gse_meshes["gpu_cart"] = _build_gpu_cart_mesh()
    gse_meshes["maint_stairs"] = _build_maint_stairs_mesh()
    gse_meshes["toolbox"] = _build_tool_chest_mesh()

    # 4. Colocación exacta de las 18 aeronaves civiles dentro/en boca de hangares y plataforma GA
    hdg_nnw = _heading_z_from_nose_dir(H1_V.x, H1_V.y)                          # +12.80°
    hdg_sse = _heading_z_from_nose_dir(-H1_V.x, -H1_V.y)                       # -167.20°
    hdg_h2_ne = _heading_z_from_nose_dir(0.80, 0.60)                           # -53.13°
    hdg_h4_se = _heading_z_from_nose_dir(0.60, -0.80)                          # -143.13°

    # (label, mesh_key, x, y, z_floor, rot_z_rad)
    placements: list[tuple[str, str, float, float, float, float]] = [
        # --- HANAGARES_1 Row 1 NNW (abren NNW, Z_floor=0.10, Z_clear=7.1 m) ---
        ("H1_R1B1_Aviatechs_CitII", "citation2", *h1_uv_to_world(-7.0, 148.5)[:2], 0.10, hdg_nnw),
        ("H1_R1B2_Aviatechs_C172", "cessna172", *h1_uv_to_world(21.0, 147.0)[:2], 0.10, hdg_nnw),
        ("H1_R1B2_Aviatechs_C172b", "cessna172", *h1_uv_to_world(34.5, 149.5)[:2], 0.10, hdg_nnw),
        ("H1_R1B3_Sundance_EMB120", "emb120", *h1_uv_to_world(61.4, 148.0)[:2], 0.10, hdg_nnw),
        ("H1_R1B4_FBO_CitII", "citation2", *h1_uv_to_world(95.6, 150.0)[:2], 0.10, hdg_nnw),
        # --- HANAGARES_1 Row 2 SSE (foco principal Cam_M4_03 y Cam_M4_09, Z_clear=7.1 m) ---
        ("H1_R2B1_PDVSA_CitX", "citationx", *h1_uv_to_world(-7.0, 211.0)[:2], 0.10, hdg_sse),
        ("H1_R2B2_Aviatechs_CitII", "citation2", *h1_uv_to_world(27.2, 212.0)[:2], 0.10, hdg_sse),
        ("H1_R2B3_AviorReg_EMB120", "emb120", *h1_uv_to_world(61.4, 211.0)[:2], 0.10, hdg_sse),
        ("H1_R2B4_Aeroejec_CitII", "citation2", *h1_uv_to_world(95.6, 212.5)[:2], 0.10, hdg_sse),
        ("H1_R2B5_Aeroclub_C172a", "cessna172", *h1_uv_to_world(122.5, 211.5)[:2], 0.10, hdg_sse),
        ("H1_R2B5_Aeroclub_C172b", "cessna172", *h1_uv_to_world(136.5, 210.0)[:2], 0.10, hdg_sse),
        # --- HANAGARES_1 Row 3 SSE (Z_clear=5.9 m, ancho 24.5 m) ---
        ("H1_R3B2_FBO_CitII", "citation2", *h1_uv_to_world(11.9, 303.5)[:2], 0.10, hdg_sse),
        ("H1_R3B4_Helisur_Bell214", "bell214", *h1_uv_to_world(61.0, 304.5)[:2], 0.10, hdg_sse),
        ("H1_R3B5_INAC_C172", "cessna172", *h1_uv_to_world(85.5, 303.0)[:2], 0.10, hdg_sse),
        ("H1_R3B6_BAER_C172", "cessna172", *h1_uv_to_world(110.0, 302.5)[:2], 0.10, hdg_sse),
        # --- HANAGARES_2 (Hangares Rojos abiertos en Cam_M4_04, Z_floor=0.15 sobre piso epóxico) ---
        # Avior #2 NE (puerta abierta 24.4 m x 11.65 m -> EMB-120 Brasilia 19.72 m span, nariz afuera NE)
        ("H2_Avior_EMB120", "emb120", *(Vector((171.8, -320.2)) + Vector((-0.60, 0.80)) * 0.35 - Vector((0.80, 0.60)) * 4.0), 0.15, hdg_h2_ne),
        # ISCAR #3 NE (puerta abierta 12.6 m x 8.15 m -> C172 11.0 m span adentro/asomando)
        ("H2_ISCAR_C172", "cessna172", *(Vector((116.4, -248.6)) - Vector((0.80, 0.60)) * 3.8), 0.15, hdg_h2_ne),
        # Rutaca #4 SE (puerta abierta 21.6 m x 7.15 m -> Citation II 15.0 m span, nariz afuera SE)
        ("H2_Rutaca_CitII", "citation2", *(Vector((53.1, -185.7)) - Vector((0.60, -0.80)) * 3.5), 0.15, hdg_h4_se),
    ]

    ac_placed: list[str] = []
    ac_counts: dict[str, int] = {}
    for lbl, mkey, ax, ay, az, rot_z in placements:
        mesh = ac_meshes.get(mkey)
        if mesh is None:
            continue
        obj = bpy.data.objects.new(f"M4_Aircraft_{lbl}", mesh)
        obj.location = (ax, ay, az)
        obj.rotation_euler = Euler((0.0, 0.0, rot_z), "XYZ")
        target_col.objects.link(obj)
        ac_placed.append(obj.name)
        ac_counts[mkey] = ac_counts.get(mkey, 0) + 1

    # 5. Props GSE reales frente a hangares abiertos y muelle de carga ISCAR
    gse_placed: list[str] = []
    gse_counts: dict[str, int] = {}

    def _put_gse(lbl: str, key: str, x: float, y: float, z: float, rot_deg: float) -> None:
        gm = gse_meshes.get(key)
        if gm is None:
            return
        o = bpy.data.objects.new(f"M4_GSE_{lbl}", gm)
        o.location = (x, y, z)
        o.rotation_euler = Euler((0.0, 0.0, math.radians(rot_deg)), "XYZ")
        target_col.objects.link(o)
        gse_placed.append(o.name)
        gse_counts[key] = gse_counts.get(key, 0) + 1

    # HANAGARES_1 Row 2 SSE apron (ultra visible en Cam_M4_09, fiel a aviatechs_frente.jpg)
    r2_apron_z = -0.02
    _put_gse("H1_Tug_B1", "tow_tug", *h1_uv_to_world(-15.5, 195.5)[:2], r2_apron_z, math.degrees(hdg_sse) + 25.0)
    _put_gse("H1_GPU_B2", "gpu_cart", *h1_uv_to_world(18.5, 197.5)[:2], r2_apron_z, math.degrees(hdg_sse) - 18.0)
    _put_gse("H1_Stairs_B2", "maint_stairs", *h1_uv_to_world(35.0, 198.2)[:2], 0.10, math.degrees(hdg_sse) + 90.0)
    _put_gse("H1_Toolbox_B2", "toolbox", *h1_uv_to_world(15.2, 200.2)[:2], 0.10, -12.8)
    _put_gse("H1_GPU_B3", "gpu_cart", *h1_uv_to_world(52.5, 197.2)[:2], r2_apron_z, math.degrees(hdg_sse) + 14.0)
    _put_gse("H1_Stairs_B3", "maint_stairs", *h1_uv_to_world(70.5, 197.8)[:2], 0.10, math.degrees(hdg_sse) - 85.0)
    _put_gse("H1_Tug_B4", "tow_tug", *h1_uv_to_world(87.0, 196.2)[:2], r2_apron_z, math.degrees(hdg_sse) - 22.0)
    _put_gse("H1_Toolbox_B4", "toolbox", *h1_uv_to_world(103.5, 200.2)[:2], 0.10, 77.2)
    # Conos de seguridad alineados frente a las alas de los aviones en Row 2
    cone_i = 0
    for cu in (-19.2, 1.0, 19.5, 35.0, 53.0, 70.0, 88.0, 104.0, 118.0, 129.0, 142.0):
        cone_i += 1
        _put_gse(f"H1_Cone_{cone_i:02d}", "cone", *h1_uv_to_world(cu, 194.2)[:2], r2_apron_z, 0.0)

    # Row 1 NNW GSE
    _put_gse("H1_R1_GPU_B1", "gpu_cart", *h1_uv_to_world(-14.5, 168.0)[:2], -0.02, math.degrees(hdg_nnw) + 15.0)
    _put_gse("H1_R1_Stairs_B3", "maint_stairs", *h1_uv_to_world(71.5, 166.5)[:2], 0.10, math.degrees(hdg_nnw) + 85.0)
    _put_gse("H1_R1_Tug_B4", "tow_tug", *h1_uv_to_world(87.5, 169.0)[:2], -0.02, math.degrees(hdg_nnw) - 18.0)

    # HANAGARES_2 ISCAR Cargo Dock NE (muy visible en Cam_M4_04, libre de la avenida -52.75°)
    isc_n = Vector((0.80, 0.60, 0.0)).normalized()
    isc_t = Vector((-isc_n.y, isc_n.x, 0.0)).normalized()
    isc_base = Vector((116.4, -248.6, 0.0))
    isc_ang = math.degrees(math.atan2(isc_n.y, isc_n.x))
    # 2 contenedores de carga bajo/junto a la marquesina ISCAR
    c1 = isc_base + isc_t * 14.2 + isc_n * 3.8
    c2 = isc_base + isc_t * 21.8 + isc_n * 3.8
    _put_gse("ISCAR_Container_01", "container", c1.x, c1.y, -0.04, isc_ang)
    _put_gse("ISCAR_Container_02", "container", c2.x, c2.y, -0.04, isc_ang)
    # Montacargas operando frente al muelle (holgura limpia ~1.8 m respecto a pallets y contenedores)
    fk = isc_base + isc_t * 11.8 + isc_n * 8.8
    _put_gse("ISCAR_Forklift_01", "forklift", fk.x, fk.y, -0.04, isc_ang + 18.0)
    # 4 pallets EUR (2 apilados + 2 en línea)
    p1 = isc_base + isc_t * 8.2 + isc_n * 4.5
    p2 = isc_base + isc_t * 8.2 + isc_n * 6.2
    _put_gse("ISCAR_Pallet_01", "pallet", p1.x, p1.y, -0.04, isc_ang)
    _put_gse("ISCAR_Pallet_02", "pallet", p1.x, p1.y, 0.105, isc_ang + 4.0)
    _put_gse("ISCAR_Pallet_03", "pallet", p2.x, p2.y, -0.04, isc_ang - 6.0)
    _put_gse("ISCAR_Pallet_04", "pallet", p2.x, p2.y, 0.105, isc_ang - 2.0)

    # Avior #2 NE GSE + Rutaca #4 SE GSE
    av_base = Vector((171.8, -320.2, 0.0))
    _put_gse("Avior_Stairs_01", "maint_stairs", *(av_base + isc_t * 13.5 + isc_n * 9.5)[:2], -0.04, math.degrees(hdg_h2_ne) - 85.0)
    _put_gse("Avior_GPU_01", "gpu_cart", *(av_base - isc_t * 13.5 + isc_n * 8.0)[:2], -0.04, math.degrees(hdg_h2_ne) + 20.0)
    _put_gse("Avior_Tug_01", "tow_tug", *(av_base + isc_n * 17.5)[:2], -0.04, math.degrees(hdg_h2_ne))
    for k, dt in enumerate((-15.0, -9.0, 9.0, 15.0)):
        cp = av_base + isc_t * dt + isc_n * 13.5
        _put_gse(f"Avior_Cone_{k + 1:02d}", "cone", cp.x, cp.y, -0.04, 0.0)

    rut_n = Vector((0.60, -0.80, 0.0)).normalized()
    rut_t = Vector((-rut_n.y, rut_n.x, 0.0)).normalized()
    rut_base = Vector((53.1, -185.7, 0.0))
    _put_gse("Rutaca_GPU_01", "gpu_cart", *(rut_base + rut_t * 8.5 + rut_n * 5.5)[:2], -0.04, math.degrees(hdg_h4_se) - 20.0)
    for k, dt in enumerate((-8.0, 11.2)):
        cp = rut_base + rut_t * dt + rut_n * 6.8
        _put_gse(f"Rutaca_Cone_{k + 1:02d}", "cone", cp.x, cp.y, -0.04, 0.0)

    return {
        "aircraft_pbr_enhanced": ac_pbr_count,
        "aircraft_total": len(ac_placed),
        "aircraft_by_type": ac_counts,
        "gse_total": len(gse_placed),
        "gse_by_type": gse_counts,
    }
