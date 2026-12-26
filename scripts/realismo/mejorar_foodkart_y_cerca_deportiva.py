"""
scripts/realismo/mejorar_foodkart_y_cerca_deportiva.py

Mejora fotorrealista 100% idempotente de FoodKart y el borde sur de Zona Deportiva
sobre `09_MAESTRO_REALISMO.blend`:
  - Bloque A: Sustituye los 10 contenedores primitivos (8 verts / 6 caras) por
    10 instancias que comparten UN único mesh datablock detallado de contenedor
    marítimo ISO 20ft tipo FoodKart (`M3_FK_Container_20ft_HiRes_Data`) con
    corrugación trapezoidal 3D real, columnas/largueros/corner castings ISO,
    bolsillos de montacargas, puertas dobles con 4 barras y 8 bisagras, vano de
    servicio hundido con vidrio/LED cálido/barra inox/escuadras, compuerta
    inclinada +20° con 2 pistones, campana extractora de techo y shaders 2K
    Poly Haven `metal_plate` desgastados (`material_slots[0].link = 'OBJECT'`).
  - Bloque B: Cierra el hueco de ortofoto borrosa (`M4_Terreno_Ortofoto_IUAC_z19`)
    entre `M3_FoodKart_Piso_Concreto` y `M3_Plaza_Transicion_Oeste` /
    `M3_Grama_Silvestre_Sur` con `M3_Relleno_Borde_FoodKart_Deportiva`
    (`M3_Grama_Silvestre` 2K) y matas instanciadas `DepVeg_BordeFoodKart_Pts`.
  - Bloque C: Reconstruye `Mat_Cerca_Airside_Malla_Ciclon` con mapeo triplanar
    vertical romboidal ~6 cm y acabado gris galvanizado mate sin moteado
    especular blanco/azulado.

Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS.
"""
from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Any

import bmesh
from mathutils import Matrix, Vector

METAL_PLATE_DIR = Path(r"G:\Mi unidad\Planos IUAC\escenas\assets\polyhaven_realismo\zona_deportiva\metal_plate")

SHARED_MESH_NAME = "M3_FK_Container_20ft_HiRes_Data"
FILL_OBJ_NAME = "M3_Relleno_Borde_FoodKart_Deportiva"
FILL_PTS_NAME = "DepVeg_BordeFoodKart_Pts"

FK_NAMES = (
    "M3_FK_Cont_Este_01",
    "M3_FK_Cont_Este_02",
    "M3_FK_Cont_Norte_01",
    "M3_FK_Cont_Norte_02",
    "M3_FK_Cont_Oeste_01",
    "M3_FK_Cont_Oeste_02",
    "M3_FK_Cont_Oeste_03",
    "M3_FK_Cont_Sur_01",
    "M3_FK_Cont_Sur_02",
    "M3_FK_Cont_Sur_03",
)

FK_PRIM_SUFFIXES = (
    "",
    "_Barra",
    "_Compuerta",
    "_Esquina_1",
    "_Esquina_2",
    "_Esquina_3",
    "_Esquina_4",
    "_Marco_Techo",
    "_Ventana",
)

FK_PAINT_SPECS = {
    "M3_FK_Cont_Coral": (0.48, 0.17, 0.14),
    "M3_FK_Cont_Mostaza": (0.58, 0.42, 0.10),
    "M3_FK_Cont_Menta": (0.15, 0.36, 0.28),
    "M3_FK_Cont_Carbon": (0.09, 0.10, 0.115),
    "M3_FK_Cont_Cian": (0.11, 0.31, 0.36),
    "M3_FK_Cont_AzulCielo": (0.17, 0.32, 0.46),
}

# Dimensiones base contenedor ISO 20ft
L0 = 6.058
W0 = 2.438
H0 = 2.591


def _get_bsdf(nt: Any) -> Any:
    for n in nt.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    n = nt.nodes.new("ShaderNodeBsdfPrincipled")
    n.location = (520, 0)
    return n


def _set_spec(bsdf: Any, val: float) -> None:
    s = bsdf.inputs.get("Specular IOR Level")
    if s is None:
        s = bsdf.inputs.get("Specular")
    if s is not None:
        s.default_value = float(val)


def _set_transmission(bsdf: Any, val: float) -> None:
    s = bsdf.inputs.get("Transmission Weight")
    if s is None:
        s = bsdf.inputs.get("Transmission")
    if s is not None:
        s.default_value = float(val)


def _set_emission(bsdf: Any, color_rgb: tuple[float, float, float], strength: float) -> None:
    ec = bsdf.inputs.get("Emission Color")
    if ec is None:
        ec = bsdf.inputs.get("Emission")
    if ec is not None:
        ec.default_value = (color_rgb[0], color_rgb[1], color_rgb[2], 1.0)
    es = bsdf.inputs.get("Emission Strength")
    if es is not None:
        es.default_value = float(strength)


def _mix_rgba(nt: Any, blend_type: str = "MIX", fac: float = 0.5, loc: tuple[float, float] = (0, 0), name: str = "FK_Mix"):
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = blend_type
        n.clamp_factor = True
        n.name = name
        n.location = loc
        n.inputs[0].default_value = float(fac)
        return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
    except Exception:
        n = nt.nodes.new("ShaderNodeMixRGB")
        n.blend_type = blend_type
        n.use_clamp = True
        n.name = name
        n.location = loc
        n.inputs["Fac"].default_value = float(fac)
        return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]


def _load_metal_plate_images(bpy: Any) -> dict[str, Any]:
    patterns = {
        "diff": ("metal_plate_diff_2k.jpg", "sRGB"),
        "rough": ("metal_plate_rough_2k.jpg", "Non-Color"),
        "nor": ("metal_plate_nor_gl_2k.jpg", "Non-Color"),
    }
    out: dict[str, Any] = {}
    for key, (fname, cs) in patterns.items():
        img = bpy.data.images.get(fname)
        if img is None:
            cand = METAL_PLATE_DIR / fname
            if not cand.is_file():
                matches = list(METAL_PLATE_DIR.glob(f"*{key}*.jpg")) + list(METAL_PLATE_DIR.glob(f"*{key}*.png"))
                if not matches:
                    raise FileNotFoundError(f"No se encontró mapa {key} de metal_plate en {METAL_PLATE_DIR}")
                cand = matches[0]
            img = bpy.data.images.load(str(cand), check_existing=True)
        if img.colorspace_settings.name != cs:
            img.colorspace_settings.name = cs
        if img.packed_file is None:
            if not img.filepath:
                img.filepath = str(METAL_PLATE_DIR / fname)
            img.pack()
        out[key] = img
    return out


def _build_weathered_paint_mat(
    bpy: Any,
    mat_name: str,
    base_rgb: tuple[float, float, float],
    mp_imgs: dict[str, Any],
) -> Any:
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    mat.use_fake_user = True
    if hasattr(mat, "blend_method"):
        mat.blend_method = "OPAQUE"

    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1180, 0)

    bsdf = _get_bsdf(nt)
    bsdf.location = (860, 0)
    bsdf.inputs["Metallic"].default_value = 0.28
    _set_spec(bsdf, 0.45)

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1080, 200)

    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-860, 40)
    mapping.inputs["Scale"].default_value = (0.72, 0.72, 0.72)
    nt.links.new(geom.outputs["Position"], mapping.inputs["Vector"])

    tex_d = nt.nodes.new("ShaderNodeTexImage")
    tex_d.name = "FK_MetalDiff"
    tex_d.location = (-600, 260)
    tex_d.image = mp_imgs["diff"]
    tex_d.projection = "BOX"
    tex_d.projection_blend = 0.20
    nt.links.new(mapping.outputs["Vector"], tex_d.inputs["Vector"])

    tex_r = nt.nodes.new("ShaderNodeTexImage")
    tex_r.name = "FK_MetalRough"
    tex_r.location = (-600, -40)
    tex_r.image = mp_imgs["rough"]
    tex_r.projection = "BOX"
    tex_r.projection_blend = 0.20
    nt.links.new(mapping.outputs["Vector"], tex_r.inputs["Vector"])

    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.name = "FK_MetalNor"
    tex_n.location = (-600, -340)
    tex_n.image = mp_imgs["nor"]
    tex_n.projection = "BOX"
    tex_n.projection_blend = 0.20
    nt.links.new(mapping.outputs["Vector"], tex_n.inputs["Vector"])

    # Color industrial desaturado modulado levemente por metal_plate gris + ruido de intemperie
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.location = (-300, 280)
    hsv.inputs["Saturation"].default_value = 0.16
    hsv.inputs["Value"].default_value = 1.65
    nt.links.new(tex_d.outputs["Color"], hsv.inputs["Color"])

    _, _, t_a, t_b, t_out = _mix_rgba(nt, "MULTIPLY", 0.90, (-80, 300), "FK_PaintBase")
    t_a.default_value = (base_rgb[0], base_rgb[1], base_rgb[2], 1.0)
    nt.links.new(hsv.outputs["Color"], t_b)

    # Variación orgánica de pintura + escurrimientos verticales leves
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-600, 560)
    noise.inputs["Scale"].default_value = 2.6
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.62
    nt.links.new(geom.outputs["Position"], noise.inputs["Vector"])

    map_streak = nt.nodes.new("ShaderNodeMapping")
    map_streak.location = (-860, 520)
    map_streak.inputs["Scale"].default_value = (2.8, 2.8, 0.45)
    nt.links.new(geom.outputs["Position"], map_streak.inputs["Vector"])

    n_streak = nt.nodes.new("ShaderNodeTexNoise")
    n_streak.location = (-600, 760)
    n_streak.inputs["Scale"].default_value = 3.2
    n_streak.inputs["Detail"].default_value = 5.0
    nt.links.new(map_streak.outputs["Vector"], n_streak.inputs["Vector"])

    mr_var = nt.nodes.new("ShaderNodeMapRange")
    mr_var.location = (-300, 520)
    mr_var.clamp = True
    mr_var.inputs["From Min"].default_value = 0.28
    mr_var.inputs["From Max"].default_value = 0.72
    mr_var.inputs["To Min"].default_value = 0.86
    mr_var.inputs["To Max"].default_value = 1.12
    nt.links.new(noise.outputs["Fac"], mr_var.inputs["Value"])

    hsv_var = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_var.location = (120, 320)
    nt.links.new(t_out, hsv_var.inputs["Color"])
    nt.links.new(mr_var.outputs["Result"], hsv_var.inputs["Value"])

    # Desgaste/óxido leve en aristas expuestas via Pointiness
    mr_pt = nt.nodes.new("ShaderNodeMapRange")
    mr_pt.location = (-300, 760)
    mr_pt.clamp = True
    mr_pt.inputs["From Min"].default_value = 0.515
    mr_pt.inputs["From Max"].default_value = 0.575
    mr_pt.inputs["To Min"].default_value = 0.0
    mr_pt.inputs["To Max"].default_value = 0.34
    nt.links.new(geom.outputs["Pointiness"], mr_pt.inputs["Value"])

    _, rust_fac, r_a, r_b, r_out = _mix_rgba(nt, "MIX", 0.0, (300, 320), "FK_EdgeWear")
    nt.links.new(mr_pt.outputs["Result"], rust_fac)
    nt.links.new(hsv_var.outputs["Color"], r_a)
    r_b.default_value = (0.20, 0.095, 0.055, 1.0)

    # Salpicadura de tierra en base (Z < 0.45 m) + suciedad vertical
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-860, 760)
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])

    mr_z = nt.nodes.new("ShaderNodeMapRange")
    mr_z.location = (-300, 960)
    mr_z.clamp = True
    mr_z.inputs["From Min"].default_value = 0.03
    mr_z.inputs["From Max"].default_value = 0.46
    mr_z.inputs["To Min"].default_value = 0.38
    mr_z.inputs["To Max"].default_value = 0.0
    nt.links.new(sep.outputs["Z"], mr_z.inputs["Value"])

    mul_dirt = nt.nodes.new("ShaderNodeMath")
    mul_dirt.operation = "MULTIPLY"
    mul_dirt.location = (80, 720)
    nt.links.new(mr_z.outputs["Result"], mul_dirt.inputs[0])
    nt.links.new(n_streak.outputs["Fac"], mul_dirt.inputs[1])

    _, dirt_fac, d_a, d_b, d_out = _mix_rgba(nt, "MIX", 0.0, (470, 320), "FK_BaseDirt")
    nt.links.new(mul_dirt.outputs["Value"], dirt_fac)
    nt.links.new(r_out, d_a)
    d_b.default_value = (0.24, 0.19, 0.13, 1.0)

    # AO en valles de las corrugaciones 3D
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.name = "FK_AO"
    ao.samples = 4
    ao.inputs["Distance"].default_value = 0.85
    ao.location = (380, 520)

    _, _, ao_a, ao_b, ao_out = _mix_rgba(nt, "MULTIPLY", 0.42, (640, 260), "FK_AOMul")
    nt.links.new(d_out, ao_a)
    nt.links.new(ao.outputs["AO"], ao_b)
    nt.links.new(ao_out, bsdf.inputs["Base Color"])

    # Roughness 0.38..0.62
    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.location = (380, -40)
    mr_r.clamp = True
    mr_r.inputs["From Min"].default_value = 0.0
    mr_r.inputs["From Max"].default_value = 1.0
    mr_r.inputs["To Min"].default_value = 0.38
    mr_r.inputs["To Max"].default_value = 0.62
    nt.links.new(tex_r.outputs["Color"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    # Normal + micro-bisel
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (220, -320)
    nmap.inputs["Strength"].default_value = 0.32
    nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])

    bevel = nt.nodes.new("ShaderNodeBevel")
    bevel.name = "FK_Bevel"
    bevel.samples = 4
    bevel.inputs["Radius"].default_value = 0.008
    bevel.location = (520, -320)
    nt.links.new(nmap.outputs["Normal"], bevel.inputs["Normal"])
    nt.links.new(bevel.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _build_metal_mat(
    bpy: Any,
    mat_name: str,
    rgb: tuple[float, float, float],
    metallic: float,
    r0: float,
    r1: float,
    nor_str: float,
    bevel_rad: float,
    ao_dist: float,
    mp_imgs: dict[str, Any],
) -> Any:
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    mat.use_fake_user = True
    if hasattr(mat, "blend_method"):
        mat.blend_method = "OPAQUE"
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (900, 0)
    bsdf = _get_bsdf(nt)
    bsdf.location = (580, 0)
    bsdf.inputs["Metallic"].default_value = metallic
    _set_spec(bsdf, 0.52)

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-700, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-480, 0)
    mp.inputs["Scale"].default_value = (1.1, 1.1, 1.1)
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

    tex_r = nt.nodes.new("ShaderNodeTexImage")
    tex_r.image = mp_imgs["rough"]
    tex_r.projection = "BOX"
    tex_r.projection_blend = 0.2
    tex_r.location = (-220, -40)
    nt.links.new(mp.outputs["Vector"], tex_r.inputs["Vector"])

    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.image = mp_imgs["nor"]
    tex_n.projection = "BOX"
    tex_n.projection_blend = 0.2
    tex_n.location = (-220, -320)
    nt.links.new(mp.outputs["Vector"], tex_n.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 4
    ao.inputs["Distance"].default_value = ao_dist
    ao.location = (80, 260)

    _, _, ao_a, ao_b, ao_out = _mix_rgba(nt, "MULTIPLY", 0.35, (340, 220), "FK_AOMul")
    ao_a.default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    nt.links.new(ao.outputs["AO"], ao_b)
    nt.links.new(ao_out, bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.clamp = True
    mr_r.location = (180, -40)
    mr_r.inputs["To Min"].default_value = r0
    mr_r.inputs["To Max"].default_value = r1
    nt.links.new(tex_r.outputs["Color"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = nor_str
    nmap.location = (120, -320)
    nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])

    bv = nt.nodes.new("ShaderNodeBevel")
    bv.samples = 4
    bv.inputs["Radius"].default_value = bevel_rad
    bv.location = (340, -320)
    nt.links.new(nmap.outputs["Normal"], bv.inputs["Normal"])
    nt.links.new(bv.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _build_simple_fk_mats(bpy: Any, mp_imgs: dict[str, Any]) -> dict[str, Any]:
    paint_mats = {
        mn: _build_weathered_paint_mat(bpy, mn, rgb, mp_imgs)
        for mn, rgb in FK_PAINT_SPECS.items()
    }
    m_frame = _build_metal_mat(bpy, "Mat_FK_ISO_SteelFrame", (0.075, 0.082, 0.092), 0.65, 0.34, 0.56, 0.25, 0.006, 0.60, mp_imgs)
    m_galv = _build_metal_mat(bpy, "Mat_FK_Galv_Hardware", (0.62, 0.65, 0.68), 0.84, 0.28, 0.46, 0.22, 0.004, 0.35, mp_imgs)
    m_inox = _build_metal_mat(bpy, "Mat_FK_Stainless_Counter", (0.76, 0.78, 0.80), 0.90, 0.22, 0.36, 0.14, 0.004, 0.35, mp_imgs)

    m_glass = bpy.data.materials.get("Mat_FK_Window_Glass") or bpy.data.materials.new("Mat_FK_Window_Glass")
    m_glass.use_nodes = True
    m_glass.use_fake_user = True
    if hasattr(m_glass, "blend_method"):
        m_glass.blend_method = "BLEND"
    nt_g = m_glass.node_tree
    nt_g.nodes.clear()
    out_g = nt_g.nodes.new("ShaderNodeOutputMaterial")
    out_g.location = (420, 0)
    bs_g = _get_bsdf(nt_g)
    bs_g.location = (120, 0)
    bs_g.inputs["Base Color"].default_value = (0.24, 0.30, 0.32, 1.0)
    bs_g.inputs["Roughness"].default_value = 0.04
    bs_g.inputs["IOR"].default_value = 1.52
    _set_transmission(bs_g, 0.82)
    nt_g.links.new(bs_g.outputs["BSDF"], out_g.inputs["Surface"])

    m_int = bpy.data.materials.get("Mat_FK_Interior_Wall") or bpy.data.materials.new("Mat_FK_Interior_Wall")
    m_int.use_nodes = True
    m_int.use_fake_user = True
    nt_i = m_int.node_tree
    nt_i.nodes.clear()
    out_i = nt_i.nodes.new("ShaderNodeOutputMaterial")
    out_i.location = (420, 0)
    bs_i = _get_bsdf(nt_i)
    bs_i.location = (120, 0)
    bs_i.inputs["Base Color"].default_value = (0.28, 0.27, 0.25, 1.0)
    bs_i.inputs["Roughness"].default_value = 0.80
    nt_i.links.new(bs_i.outputs["BSDF"], out_i.inputs["Surface"])

    m_led = bpy.data.materials.get("Mat_FK_Interior_WarmLED") or bpy.data.materials.new("Mat_FK_Interior_WarmLED")
    m_led.use_nodes = True
    m_led.use_fake_user = True
    nt_l = m_led.node_tree
    nt_l.nodes.clear()
    out_l = nt_l.nodes.new("ShaderNodeOutputMaterial")
    out_l.location = (420, 0)
    bs_l = _get_bsdf(nt_l)
    bs_l.location = (120, 0)
    bs_l.inputs["Base Color"].default_value = (1.0, 0.82, 0.56, 1.0)
    bs_l.inputs["Roughness"].default_value = 0.35
    _set_emission(bs_l, (1.0, 0.78, 0.48), 3.5)
    nt_l.links.new(bs_l.outputs["BSDF"], out_l.inputs["Surface"])

    return {
        "paints": paint_mats,
        "slots": [
            paint_mats["M3_FK_Cont_Coral"],  # 0 (overridden per object)
            m_frame,                         # 1
            m_galv,                          # 2
            m_inox,                          # 3
            m_glass,                         # 4
            m_int,                           # 5
            m_led,                           # 6
        ],
    }


def _add_box(bm: bmesh.types.BMesh, cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, mat_idx: int) -> None:
    mat = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = ret["verts"]
    vset = set(verts)
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx


def _add_cyl_between(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, radius: float, segs: int, mat_idx: int) -> None:
    d = p1 - p0
    length = d.length
    if length < 1e-5:
        return
    mid = (p0 + p1) * 0.5
    rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    mat = Matrix.Translation(mid) @ rot
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=length, matrix=mat)
    vset = set(ret["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx


def _add_trap_rib_y(bm: bmesh.types.BMesh, x_center: float, y_base: float, out_sign: float, z0: float, z1: float, base_w: float, top_w: float, depth: float, mat_idx: int) -> None:
    """Costilla trapezoidal vertical en pared ±Y (out_sign = +1 para +Y, -1 para -Y)."""
    y0 = y_base
    y1 = y_base + out_sign * depth
    hb = base_w * 0.5
    ht = top_w * 0.5
    v = [
        bm.verts.new((x_center - hb, y0, z0)),
        bm.verts.new((x_center - ht, y1, z0)),
        bm.verts.new((x_center + ht, y1, z0)),
        bm.verts.new((x_center + hb, y0, z0)),
        bm.verts.new((x_center - hb, y0, z1)),
        bm.verts.new((x_center - ht, y1, z1)),
        bm.verts.new((x_center + ht, y1, z1)),
        bm.verts.new((x_center + hb, y0, z1)),
    ]
    faces_idx = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (0, 3, 2, 1), (4, 5, 6, 7)]
    for idxs in faces_idx:
        f = bm.faces.new([v[i] for i in idxs])
        f.material_index = mat_idx


def _add_trap_rib_x(bm: bmesh.types.BMesh, y_center: float, x_base: float, out_sign: float, z0: float, z1: float, base_w: float, top_w: float, depth: float, mat_idx: int) -> None:
    """Costilla trapezoidal vertical en testero ±X."""
    x0 = x_base
    x1 = x_base + out_sign * depth
    hb = base_w * 0.5
    ht = top_w * 0.5
    v = [
        bm.verts.new((x0, y_center - hb, z0)),
        bm.verts.new((x1, y_center - ht, z0)),
        bm.verts.new((x1, y_center + ht, z0)),
        bm.verts.new((x0, y_center + hb, z0)),
        bm.verts.new((x0, y_center - hb, z1)),
        bm.verts.new((x1, y_center - ht, z1)),
        bm.verts.new((x1, y_center + ht, z1)),
        bm.verts.new((x0, y_center + hb, z1)),
    ]
    faces_idx = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (0, 3, 2, 1), (4, 5, 6, 7)]
    for idxs in faces_idx:
        f = bm.faces.new([v[i] for i in idxs])
        f.material_index = mat_idx


def _add_trap_rib_roof(bm: bmesh.types.BMesh, x_center: float, y0: float, y1: float, z_base: float, base_w: float, top_w: float, height: float, mat_idx: int) -> None:
    """Costilla trapezoidal transversal en el techo."""
    z0 = z_base
    z1 = z_base + height
    hb = base_w * 0.5
    ht = top_w * 0.5
    v = [
        bm.verts.new((x_center - hb, y0, z0)),
        bm.verts.new((x_center - ht, y0, z1)),
        bm.verts.new((x_center + ht, y0, z1)),
        bm.verts.new((x_center + hb, y0, z0)),
        bm.verts.new((x_center - hb, y1, z0)),
        bm.verts.new((x_center - ht, y1, z1)),
        bm.verts.new((x_center + ht, y1, z1)),
        bm.verts.new((x_center + hb, y1, z0)),
    ]
    faces_idx = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (0, 3, 2, 1), (4, 5, 6, 7)]
    for idxs in faces_idx:
        f = bm.faces.new([v[i] for i in idxs])
        f.material_index = mat_idx


def _add_rotated_box(bm: bmesh.types.BMesh, mat: Matrix, sx: float, sy: float, sz: float, mat_idx: int) -> None:
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat @ Matrix.Diagonal((sx, sy, sz, 1.0)))
    vset = set(ret["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx


def _build_shared_container_mesh(bpy: Any, slot_mats: list[Any]) -> Any:
    me = bpy.data.meshes.get(SHARED_MESH_NAME)
    if me is None:
        me = bpy.data.meshes.new(SHARED_MESH_NAME)
    me.materials.clear()
    for m in slot_mats:
        me.materials.append(m)

    bm = bmesh.new()

    hx = L0 * 0.5   # 3.029
    hy = W0 * 0.5   # 1.219
    post = 0.15
    rail_h = 0.15

    # --- 1. ESTRUCTURA PERIMETRAL ISO (Slot 1) ---
    # 4 columnas esquineras
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            _add_box(bm, sx * (hx - post * 0.5), sy * (hy - post * 0.5), H0 * 0.5, post, post, H0 - 0.10, 1)
    # Largueros inferiores y superiores longitudinales (con bolsillos de montacargas)
    for sy in (-1.0, 1.0):
        _add_box(bm, 0.0, sy * (hy - post * 0.5), rail_h * 0.5, L0 - 0.14, post, rail_h, 1)
        _add_box(bm, 0.0, sy * (hy - post * 0.5), H0 - rail_h * 0.5, L0 - 0.14, post, rail_h, 1)
        # 2 bolsillos oscuros simulados en larguero inferior
        for px in (-1.02, 1.02):
            _add_box(bm, px, sy * (hy + 0.002), 0.075, 0.34, 0.025, 0.085, 5)
    # Travesaños cortos inferiores y superiores
    for sx in (-1.0, 1.0):
        _add_box(bm, sx * (hx - post * 0.5), 0.0, rail_h * 0.5, post, W0 - 0.14, rail_h, 1)
        _add_box(bm, sx * (hx - post * 0.5), 0.0, H0 - rail_h * 0.5, post, W0 - 0.14, rail_h, 1)
    # 8 bloques esquineros ISO (corner castings) sobresalientes con rebaje oscuro
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            for sz_pos in (0.062, H0 - 0.062):
                cx = sx * (hx - 0.082)
                cy = sy * (hy - 0.075)
                _add_box(bm, cx, cy, sz_pos, 0.180, 0.165, 0.124, 1)
                _add_box(bm, cx, sy * (hy + 0.006), sz_pos, 0.095, 0.012, 0.052, 5)

    # --- 2. PARED TRASERA (-Y) con 20 costillas trapezoidales 3D (Slot 0) ---
    _add_box(bm, 0.0, -hy + 0.085, H0 * 0.5, L0 - 0.28, 0.032, H0 - 0.28, 0)
    for i in range(20):
        rx = -2.74 + i * (5.48 / 19.0)
        _add_trap_rib_y(bm, rx, -hy + 0.069, -1.0, 0.15, H0 - 0.15, 0.17, 0.09, 0.042, 0)

    # --- 3. PARED FRONTAL (+Y) con vano de servicio hundido (x[-2.02, 2.02], z[0.94, 2.18]) ---
    # Pilares laterales
    _add_box(bm, -2.455, hy - 0.085, H0 * 0.5, 0.87, 0.032, H0 - 0.28, 0)
    _add_box(bm, +2.455, hy - 0.085, H0 * 0.5, 0.87, 0.032, H0 - 0.28, 0)
    # Faldón inferior y dintel superior
    _add_box(bm, 0.0, hy - 0.085, 0.545, 4.08, 0.032, 0.79, 0)
    _add_box(bm, 0.0, hy - 0.085, 2.31, 4.08, 0.032, 0.26, 0)
    # Costillas laterales (3 por lado)
    for rx in (-2.72, -2.45, -2.18, 2.18, 2.45, 2.72):
        _add_trap_rib_y(bm, rx, hy - 0.069, +1.0, 0.15, H0 - 0.15, 0.16, 0.085, 0.042, 0)
    # Costillas bajo barra y sobre vano (14)
    for i in range(14):
        rx = -1.89 + i * (3.78 / 13.0)
        _add_trap_rib_y(bm, rx, hy - 0.069, +1.0, 0.15, 0.94, 0.16, 0.085, 0.042, 0)
        _add_trap_rib_y(bm, rx, hy - 0.069, +1.0, 2.18, H0 - 0.15, 0.16, 0.085, 0.042, 0)

    # Marco metálico negro del vano de servicio (Slot 1)
    _add_box(bm, 0.0, hy - 0.055, 2.18, 4.14, 0.11, 0.06, 1)
    _add_box(bm, 0.0, hy - 0.055, 0.94, 4.14, 0.11, 0.05, 1)
    for sx in (-1.0, 1.0):
        _add_box(bm, sx * 2.04, hy - 0.055, 1.56, 0.06, 0.11, 1.30, 1)

    # --- 4. TESTERO CERRADO (-X) con 8 costillas trapezoidales 3D (Slot 0) ---
    _add_box(bm, -hx + 0.085, 0.0, H0 * 0.5, 0.032, W0 - 0.28, H0 - 0.28, 0)
    for i in range(8):
        ry = -0.94 + i * (1.88 / 7.0)
        _add_trap_rib_x(bm, ry, -hx + 0.069, -1.0, 0.15, H0 - 0.15, 0.16, 0.085, 0.042, 0)

    # --- 5. TESTERO CON PUERTAS DOBLES ISO (+X) ---
    # Junta central oscura
    _add_box(bm, hx - 0.095, 0.0, H0 * 0.5, 0.035, W0 - 0.26, H0 - 0.28, 5)
    for sy in (-1.0, 1.0):
        leaf_cy = sy * 0.525
        # Hoja de puerta (Slot 0) + marco perimetral (Slot 1)
        _add_box(bm, hx - 0.065, leaf_cy, H0 * 0.5, 0.040, 1.02, H0 - 0.30, 0)
        for z_bar in (0.20, H0 - 0.20):
            _add_box(bm, hx - 0.042, leaf_cy, z_bar, 0.028, 1.02, 0.06, 1)
        # 3 paneles corrugados por hoja
        for k in (-0.30, 0.0, 0.30):
            _add_trap_rib_x(bm, leaf_cy + k, hx - 0.046, +1.0, 0.26, H0 - 0.26, 0.17, 0.095, 0.032, 0)
        # 2 barras verticales de cierre galvanizadas + manijas (Slot 2)
        for by_off in (-0.24, 0.22):
            ry = leaf_cy + by_off
            _add_cyl_between(bm, Vector((hx - 0.012, ry, 0.17)), Vector((hx - 0.012, ry, H0 - 0.17)), 0.019, 8, 2)
            # Levas superior e inferior
            _add_box(bm, hx - 0.010, ry, 0.21, 0.055, 0.065, 0.045, 2)
            _add_box(bm, hx - 0.010, ry, H0 - 0.21, 0.055, 0.065, 0.045, 2)
            # Manija horizontal
            _add_box(bm, hx + 0.020, ry + sy * 0.08, 1.02, 0.025, 0.22, 0.038, 2)
        # 4 bisagras por puerta (Slot 2)
        for hz in (0.38, 0.98, 1.62, 2.20):
            _add_box(bm, hx - 0.018, sy * 1.07, hz, 0.055, 0.095, 0.052, 2)

    # --- 6. TECHO con 18 costillas transversales + campana extractora (Slots 0 y 2) ---
    _add_box(bm, 0.0, 0.0, H0 - 0.085, L0 - 0.26, W0 - 0.26, 0.035, 0)
    for i in range(18):
        rx = -2.68 + i * (5.36 / 17.0)
        _add_trap_rib_roof(bm, rx, -hy + 0.14, hy - 0.14, H0 - 0.068, 0.19, 0.10, 0.032, 0)
    # Campana/ducto extractor compacta en techo (lado -X, lejos de INTB_FK_Aircon_*)
    _add_box(bm, -1.65, -0.35, H0 + 0.08, 0.62, 0.56, 0.16, 2)
    _add_box(bm, -1.65, -0.35, H0 + 0.22, 0.34, 0.34, 0.18, 2)
    _add_box(bm, -1.65, -0.35, H0 + 0.32, 0.44, 0.44, 0.04, 1)

    # --- 7. INTERIOR REBAJADO, VIDRIO, LED CÁLIDO Y BARRA INOX ---
    # Caja interior de 0.85 m de profundidad (Slot 5)
    _add_box(bm, 0.0, hy - 0.88, 1.56, 4.10, 0.04, 1.32, 5)          # fondo
    _add_box(bm, 0.0, hy - 0.48, 2.19, 4.10, 0.84, 0.04, 5)          # techo int
    _add_box(bm, 0.0, hy - 0.48, 0.93, 4.10, 0.84, 0.04, 5)          # piso int
    _add_box(bm, -2.05, hy - 0.48, 1.56, 0.04, 0.84, 1.32, 5)        # lateral izq
    _add_box(bm, +2.05, hy - 0.48, 1.56, 0.04, 0.84, 1.32, 5)        # lateral der
    # Repisa interior inoxidable (Slot 3)
    _add_box(bm, 0.0, hy - 0.34, 0.96, 4.00, 0.48, 0.035, 3)
    # Tira LED interior cálida 3200K (Slot 6)
    _add_box(bm, 0.0, hy - 0.30, 2.14, 3.65, 0.06, 0.035, 6)
    # Vidrio corredizo (2 hojas laterales dejando abertura central, Slot 4) + parteluces (Slot 1)
    for sx in (-1.0, 1.0):
        _add_box(bm, sx * 1.42, hy - 0.14, 1.56, 1.16, 0.018, 1.18, 4)
        _add_box(bm, sx * 0.84, hy - 0.14, 1.56, 0.045, 0.045, 1.22, 1)
    _add_box(bm, 0.0, hy - 0.15, 2.12, 4.00, 0.045, 0.04, 1)

    # Barra de despacho en acero inoxidable (Slot 3) + 4 escuadras metálicas (Slot 1)
    _add_box(bm, 0.0, hy + 0.14, 0.945, 4.12, 0.40, 0.055, 3)
    for bx in (-1.65, -0.55, 0.55, 1.65):
        _add_cyl_between(bm, Vector((bx, hy - 0.01, 0.68)), Vector((bx, hy + 0.28, 0.92)), 0.022, 6, 1)

    # --- 8. COMPUERTA/TOLDO CORRUGADO 3D inclinada +20° arriba + 2 pistones ---
    ang = math.radians(20.0)
    hinge = Vector((0.0, hy + 0.01, 2.18))
    aw_len = 1.12
    aw_w = 4.08
    # Vector saliente del toldo (+Y, +Z a +20°)
    out_dir = Vector((0.0, math.cos(ang), math.sin(ang)))
    aw_nrm = Vector((0.0, -math.sin(ang), math.cos(ang)))
    rot_aw = Matrix((
        (1.0, 0.0, 0.0, 0.0),
        (0.0, out_dir.y, aw_nrm.y, 0.0),
        (0.0, out_dir.z, aw_nrm.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    aw_center = hinge + out_dir * (aw_len * 0.5)
    # Placa principal + costillas longitudinales (Slot 0)
    _add_rotated_box(bm, Matrix.Translation(aw_center) @ rot_aw, aw_w - 0.08, aw_len - 0.08, 0.032, 0)
    for i in range(13):
        rx = -1.86 + i * (3.72 / 12.0)
        rc = hinge + Vector((rx, 0.0, 0.0)) + out_dir * (aw_len * 0.5) + aw_nrm * 0.026
        _add_rotated_box(bm, Matrix.Translation(rc) @ rot_aw, 0.13, aw_len - 0.10, 0.028, 0)
    # Marco negro del toldo (Slot 1)
    for sy_off in (0.02, aw_len - 0.02):
        mc = hinge + out_dir * sy_off
        _add_rotated_box(bm, Matrix.Translation(mc) @ rot_aw, aw_w, 0.055, 0.065, 1)
    for sx_off in (-aw_w * 0.5 + 0.025, aw_w * 0.5 - 0.025):
        mc = hinge + Vector((sx_off, 0.0, 0.0)) + out_dir * (aw_len * 0.5)
        _add_rotated_box(bm, Matrix.Translation(mc) @ rot_aw, 0.055, aw_len, 0.065, 1)
    # 2 pistones neumáticos galvanizados (Slot 2)
    for px in (-1.94, 1.94):
        p_jamb = Vector((px, hy - 0.01, 1.56))
        p_aw = hinge + Vector((px, 0.0, 0.0)) + out_dir * 0.62 - aw_nrm * 0.03
        _add_cyl_between(bm, p_jamb, p_aw, 0.018, 8, 2)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    # UVs cúbicos limpios en metros
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x, co.y)
            elif ax >= ay:
                loop[uv_layer].uv = (co.y, co.z)
            else:
                loop[uv_layer].uv = (co.x, co.z)

    bm.to_mesh(me)
    bm.free()
    me.update()
    me.use_fake_user = True
    return me


def _upgrade_foodkart_containers(bpy: Any) -> dict[str, Any]:
    mp_imgs = _load_metal_plate_images(bpy)
    mat_bundle = _build_simple_fk_mats(bpy, mp_imgs)
    shared_me = _build_shared_container_mesh(bpy, mat_bundle["slots"])

    hidden_prims = 0
    created_or_updated = 0
    orientations: list[dict[str, Any]] = []

    for nm in FK_NAMES:
        orig = bpy.data.objects.get(nm)
        if orig is None or orig.type != "MESH" or orig.data is None:
            continue
        orig_mat = orig.data.materials[0] if orig.data.materials else mat_bundle["paints"]["M3_FK_Cont_Coral"]
        col = orig.users_collection[0] if orig.users_collection else bpy.context.scene.collection

        # Leer geometría y dirección de la ventana en espacio mundo
        vs = [orig.matrix_world @ v.co for v in orig.data.vertices]
        bvs = sorted(vs, key=lambda p: p.z)[:4]
        cx = sum(p.x for p in bvs) / 4.0
        cy = sum(p.y for p in bvs) / 4.0
        z0 = min(p.z for p in vs)
        z1 = max(p.z for p in vs)
        H = z1 - z0

        ds = sorted([((bvs[i] - bvs[0]).length, bvs[i] - bvs[0]) for i in range(1, 4)], key=lambda x: x[0])
        W, L = ds[0][0], ds[1][0]
        v_ax = Vector((ds[0][1].x, ds[0][1].y, 0.0)).normalized()
        u_ax = Vector((ds[1][1].x, ds[1][1].y, 0.0)).normalized()

        win_o = bpy.data.objects.get(nm + "_Ventana")
        if win_o is not None and win_o.data is not None:
            wvs = [win_o.matrix_world @ v.co for v in win_o.data.vertices]
            wcx = sum(p.x for p in wvs) / len(wvs)
            wcy = sum(p.y for p in wvs) / len(wvs)
            win_dir = Vector((wcx - cx, wcy - cy, 0.0))
            if v_ax.dot(win_dir) < 0.0:
                v_ax = -v_ax
        # Base dextrógira (u × v apuntando en +Z) para no invertir escala/normales
        if u_ax.cross(v_ax).z < 0.0:
            u_ax = -u_ax

        # Ocultar contenedor primitivo y sus 8 sub-piezas
        for sfx in FK_PRIM_SUFFIXES:
            po = bpy.data.objects.get(nm + sfx)
            if po is not None and (not po.hide_viewport or not po.hide_render):
                po.hide_viewport = True
                po.hide_render = True
                hidden_prims += 1

        # Crear o actualizar instancia con mesh compartido
        hi_name = f"M3_FK_HiRes_{nm}"
        hi = bpy.data.objects.get(hi_name)
        if hi is None:
            hi = bpy.data.objects.new(hi_name, shared_me)
            col.objects.link(hi)
        else:
            hi.data = shared_me
            if hi.name not in col.objects:
                col.objects.link(hi)

        hi.hide_viewport = False
        hi.hide_render = False
        rot_m = Matrix((
            (u_ax.x, v_ax.x, 0.0, 0.0),
            (u_ax.y, v_ax.y, 0.0, 0.0),
            (0.0, 0.0, 1.0, 0.0),
            (0.0, 0.0, 0.0, 1.0),
        ))
        scale_m = Matrix.Diagonal((L / L0, W / W0, H / H0, 1.0))
        hi.matrix_world = Matrix.Translation((cx, cy, z0)) @ rot_m @ scale_m

        # Variación de color por contenedor compartiendo 1 solo mesh datablock
        hi.material_slots[0].link = "OBJECT"
        hi.material_slots[0].material = orig_mat
        created_or_updated += 1
        orientations.append({
            "name": hi_name,
            "center": [round(cx, 2), round(cy, 2), round(z0, 3)],
            "dims": [round(L, 2), round(W, 2), round(H, 2)],
            "front_vec": [round(v_ax.x, 3), round(v_ax.y, 3)],
            "paint": orig_mat.name,
        })

    return {
        "shared_mesh": SHARED_MESH_NAME,
        "shared_mesh_verts": len(shared_me.vertices),
        "shared_mesh_polys": len(shared_me.polygons),
        "shared_mesh_users": shared_me.users,
        "containers_updated": created_or_updated,
        "primitives_hidden": hidden_prims,
        "orientations": orientations,
    }


def _fill_foodkart_back_edge(bpy: Any) -> dict[str, Any]:
    col = bpy.data.collections.get("M3_Estacionamiento_y_Pista_Ovalo") or bpy.context.scene.collection
    mat_g = bpy.data.materials.get("M3_Grama_Silvestre")

    # Borde trasero exacto de M3_FoodKart_Piso_Concreto: (265.33, 263.62) -> (296.08, 256.82)
    p0 = Vector((265.33, 263.62, 0.0))
    p1 = Vector((296.08, 256.82, 0.0))
    t = (p1 - p0).normalized()
    n = Vector((-t.y, t.x, 0.0))
    if n.y < 0.0:
        n = -n

    seg_len = (p1 - p0).length
    s_vals = [-0.40 + (seg_len + 7.20) * (i / 12.0) for i in range(13)]
    # Fila 0 metida bajo concreto (0.015 < 0.030), Fila 3 metida bajo Plaza (0.155) y Grama_Sur (0.140)
    d_z_rows = (
        (-0.35, 0.015),
        (0.15, 0.048),
        (2.00, 0.115),
        (4.80, 0.135),
    )

    me_name = f"{FILL_OBJ_NAME}_Data"
    me = bpy.data.meshes.get(me_name) or bpy.data.meshes.new(me_name)
    bm = bmesh.new()
    grid_verts = []
    for d, z in d_z_rows:
        row = []
        for s in s_vals:
            wp = p0 + t * s + n * d
            row.append(bm.verts.new((wp.x, wp.y, z)))
        grid_verts.append(row)

    for r in range(len(d_z_rows) - 1):
        for c in range(len(s_vals) - 1):
            bm.faces.new([
                grid_verts[r][c],
                grid_verts[r][c + 1],
                grid_verts[r + 1][c + 1],
                grid_verts[r + 1][c],
            ])
    bm.normal_update()
    for f in bm.faces:
        if f.normal.z < 0.0:
            f.normal_flip()
    bm.normal_update()
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        for lp in f.loops:
            lp[uv_layer].uv = (lp.vert.co.x * 0.25, lp.vert.co.y * 0.25)
    bm.to_mesh(me)
    bm.free()
    me.update()
    me.materials.clear()
    if mat_g is not None:
        me.materials.append(mat_g)

    obj = bpy.data.objects.get(FILL_OBJ_NAME)
    if obj is None:
        obj = bpy.data.objects.new(FILL_OBJ_NAME, me)
        col.objects.link(obj)
    else:
        obj.data = me
        if obj.name not in col.objects:
            col.objects.link(obj)
    obj.matrix_world = Matrix.Identity(4)
    obj.hide_viewport = False
    obj.hide_render = False

    # Matas secas instanciadas (0 RAM extra) reutilizando GN_DepVeg_PastoSeco
    pts_count = 0
    col_veg = bpy.data.collections.get("Realismo_Deportiva_Vegetacion_3D")
    ng_s = bpy.data.node_groups.get("GN_DepVeg_PastoSeco")
    tpl_seco = bpy.data.collections.get("_Tpl_PH_Carpet_PastoSeco")
    if col_veg is not None and ng_s is not None and tpl_seco is not None and len(tpl_seco.objects) > 0:
        rng = random.Random(20261226)
        coords = []
        rots = []
        scls = []
        idxs = []
        n_var = len(tpl_seco.objects)
        for _ in range(60):
            s = rng.uniform(0.5, seg_len + 4.5)
            d = rng.uniform(0.6, 3.2)
            wp = p0 + t * s + n * d
            # Interpolar Z sobre el perfil del relleno
            if d <= 2.0:
                z = 0.048 + (d - 0.15) / (2.0 - 0.15) * (0.115 - 0.048)
            else:
                z = 0.115 + (d - 2.0) / (4.8 - 2.0) * (0.135 - 0.115)
            coords.append((wp.x, wp.y, z - 0.015))
            rots.append(rng.uniform(0.0, math.tau))
            sc = rng.uniform(0.75, 1.22)
            scls.extend((sc, sc, rng.uniform(0.65, 1.10)))
            idxs.append(rng.randrange(n_var))

        pme_name = f"{FILL_PTS_NAME}_Data"
        pme = bpy.data.meshes.get(pme_name) or bpy.data.meshes.new(pme_name)
        pme.clear_geometry()
        for aname in ("rot_z", "scale_xyz", "tpl_idx"):
            old_a = pme.attributes.get(aname)
            if old_a is not None:
                pme.attributes.remove(old_a)
        pme.from_pydata(coords, [], [])
        a_r = pme.attributes.new("rot_z", "FLOAT", "POINT")
        a_r.data.foreach_set("value", rots)
        a_s = pme.attributes.new("scale_xyz", "FLOAT_VECTOR", "POINT")
        a_s.data.foreach_set("vector", scls)
        a_i = pme.attributes.new("tpl_idx", "INT", "POINT")
        a_i.data.foreach_set("value", idxs)
        pme.update()

        pobj = bpy.data.objects.get(FILL_PTS_NAME)
        if pobj is None:
            pobj = bpy.data.objects.new(FILL_PTS_NAME, pme)
            col_veg.objects.link(pobj)
        else:
            pobj.data = pme
            if pobj.name not in col_veg.objects:
                col_veg.objects.link(pobj)
        pobj.matrix_world = Matrix.Identity(4)
        mod = pobj.modifiers.get("GN_PastoSeco") or pobj.modifiers.new("GN_PastoSeco", "NODES")
        mod.node_group = ng_s
        pts_count = len(coords)

    return {
        "fill_obj": FILL_OBJ_NAME,
        "fill_verts": len(me.vertices),
        "fill_polys": len(me.polygons),
        "grass_pts": pts_count,
    }


def _rebuild_chainlink_mat(bpy: Any) -> dict[str, Any]:
    mat = bpy.data.materials.get("Mat_Cerca_Airside_Malla_Ciclon")
    if mat is None:
        return {"found": False}
    mat.use_nodes = True
    if hasattr(mat, "blend_method"):
        mat.blend_method = "CLIP"
    if hasattr(mat, "shadow_method"):
        mat.shadow_method = "CLIP"
    if hasattr(mat, "alpha_threshold"):
        mat.alpha_threshold = 0.35

    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1180, 0)

    # Coordenada triplanar 2D para cercas verticales en cualquier ángulo XY:
    # u = X si |Ny| >= |Nx|, si no Y; v = Z.
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1080, 0)

    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_p.location = (-860, 120)
    nt.links.new(geom.outputs["Position"], sep_p.inputs["Vector"])

    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_n.location = (-860, -140)
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    abs_nx = nt.nodes.new("ShaderNodeMath")
    abs_nx.operation = "ABSOLUTE"
    abs_nx.location = (-660, -80)
    nt.links.new(sep_n.outputs["X"], abs_nx.inputs[0])

    abs_ny = nt.nodes.new("ShaderNodeMath")
    abs_ny.operation = "ABSOLUTE"
    abs_ny.location = (-660, -240)
    nt.links.new(sep_n.outputs["Y"], abs_ny.inputs[0])

    gt = nt.nodes.new("ShaderNodeMath")
    gt.operation = "GREATER_THAN"
    gt.location = (-460, -160)
    nt.links.new(abs_nx.outputs["Value"], gt.inputs[0])
    nt.links.new(abs_ny.outputs["Value"], gt.inputs[1])

    try:
        sel = nt.nodes.new("ShaderNodeMix")
        sel.data_type = "FLOAT"
        sel.location = (-260, 120)
        nt.links.new(gt.outputs["Value"], sel.inputs[0])
        nt.links.new(sep_p.outputs["X"], sel.inputs[2])
        nt.links.new(sep_p.outputs["Y"], sel.inputs[3])
        u_sock = sel.outputs[0]
    except Exception:
        sel = nt.nodes.new("ShaderNodeMixRGB")
        sel.location = (-260, 120)
        nt.links.new(gt.outputs["Value"], sel.inputs["Fac"])
        nt.links.new(sep_p.outputs["X"], sel.inputs["Color1"])
        nt.links.new(sep_p.outputs["Y"], sel.inputs["Color2"])
        u_sock = sel.outputs["Color"]

    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    comb.location = (-60, 100)
    nt.links.new(u_sock, comb.inputs["X"])
    nt.links.new(sep_p.outputs["Z"], comb.inputs["Y"])

    # Rombo de ~6.25 cm (Scale=8.0, Brick Width=Row Height=0.50, Mortar=0.030 -> ~3.7 mm alambre real, Smooth=0.30)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (140, 100)
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(45.0))
    mapping.inputs["Scale"].default_value = (8.0, 8.0, 8.0)
    nt.links.new(comb.outputs["Vector"], mapping.inputs["Vector"])

    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.name = "FK_Chainlink_Brick"
    brick.location = (360, 120)
    brick.offset = 0.0
    brick.squash = 1.0
    brick.inputs["Color1"].default_value = (0.0, 0.0, 0.0, 1.0)
    brick.inputs["Color2"].default_value = (0.0, 0.0, 0.0, 1.0)
    brick.inputs["Mortar"].default_value = (1.0, 1.0, 1.0, 1.0)
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Mortar Size"].default_value = 0.030
    brick.inputs["Mortar Smooth"].default_value = 0.30
    brick.inputs["Bias"].default_value = 0.0
    brick.inputs["Brick Width"].default_value = 0.50
    brick.inputs["Row Height"].default_value = 0.50
    nt.links.new(mapping.outputs["Vector"], brick.inputs["Vector"])

    # En ShaderNodeTexBrick: Fac = 1.0 en mortero (alambre), 0.0 en interior (hueco)
    mr_a = nt.nodes.new("ShaderNodeMapRange")
    mr_a.name = "FK_Chainlink_Alpha"
    mr_a.location = (600, 180)
    mr_a.clamp = True
    mr_a.inputs["From Min"].default_value = 0.0
    mr_a.inputs["From Max"].default_value = 1.0
    mr_a.inputs["To Min"].default_value = 0.0
    mr_a.inputs["To Max"].default_value = 0.82
    nt.links.new(brick.outputs["Fac"], mr_a.inputs["Value"])

    bsdf = _get_bsdf(nt)
    bsdf.location = (620, -100)
    bsdf.inputs["Base Color"].default_value = (0.095, 0.105, 0.115, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.22
    bsdf.inputs["Roughness"].default_value = 0.74
    _set_spec(bsdf, 0.16)

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (620, 40)

    mix_s = nt.nodes.new("ShaderNodeMixShader")
    mix_s.name = "FK_Chainlink_Mix"
    mix_s.location = (920, 20)
    nt.links.new(mr_a.outputs["Result"], mix_s.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_s.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix_s.inputs[2])
    nt.links.new(mix_s.outputs["Shader"], out.inputs["Surface"])

    return {"found": True, "nodes": len(nt.nodes), "links": len(nt.links)}


def mejorar_foodkart_y_cerca_deportiva(bpy: Any) -> dict[str, Any]:
    fk_rep = _upgrade_foodkart_containers(bpy)
    fill_rep = _fill_foodkart_back_edge(bpy)
    fence_rep = _rebuild_chainlink_mat(bpy)
    return {
        "foodkart": fk_rep,
        "back_edge_fill": fill_rep,
        "chainlink_mat": fence_rep,
    }


if __name__ == "__main__":
    import json
    import bpy as _bpy

    print(json.dumps(mejorar_foodkart_y_cerca_deportiva(_bpy), indent=2, ensure_ascii=False))
