"""scripts/iuac_core/roof_membrane.py

Construccion y asignacion idempotente del material realista de cubierta del
terminal IUAC/BAER (`Membrana_Techo_Terminal_Real_L10_7`).

Caracteristicas clave:
  - Compatible con Blender 3.6 LTS y 4.5 LTS (sockets `Specular`/`Specular IOR Level`,
    `Clearcoat`/`Coat Weight`, `ShaderNodeOutputAOV.name`/`.aov_name`).
  - Mapeo World-Space -> Building-Local 1:1 m (`INT_FINAL_Edificio_IUAC_Root`),
    alineando los rollos de 1.00 m con el eje longitudinal X del edificio (-10.22 deg)
    con offset aleatorio por objeto (`Object Info.Random`).
  - Correccion anti-velo azul cielo DENTRO del propio material (sin tocar
    `SVBC_Daylight_World`): mezcla Fresnel/Facing entre BSDF mate (`Specular=0`)
    y BSDF con `Specular` contenido y rugosidad semi-satinada (`0.34..0.94`).
  - Relieve fisico independiente de UVs de malla: decodifica `nor_gl` macro +
    `micro_nor_gl` en espacio local del edificio, combina por whiteout blend,
    rota a espacio mundo (+root_rot_z) y encadena con `Bump(height.exr, Distance=1.0)`.
  - Cero parches HSV: modulacion macro multi-escala procedural +-6% (3/12/40 m)
    y micro-AO desde el mapa `ao`.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

DEFAULT_MAT_NAME = "Membrana_Techo_Terminal_Real_L10_7"
MACRO_TILE_W_M = 10.0
MACRO_TILE_H_M = 8.0
MICRO_TILE_M = 0.50

DEFAULT_PARAMS: dict[str, Any] = {
    "spec_level": 0.13,
    "gloss_mix_nadir": 1.00,
    "gloss_mix_grazing": 0.00,
    "gloss_facing_min": 0.58,
    "gloss_facing_max": 0.69,
    "macro_nor_str": 1.45,
    "micro_nor_str": 0.80,
    "bump_strength": 1.0,
    "ao_mix": 0.65,
    "rough_micro_mix": 0.15,
    "rough_min": 0.34,
    "rough_max": 0.94,
    "macro_var_amp": 0.07,
    "albedo_gain": (0.94, 0.89, 0.85),
    "seam_rough_delta": -0.04,
}

EXPECTED_2K_FILES: tuple[str, ...] = (
    "techo_terminal_2k_albedo.png",
    "techo_terminal_2k_height.exr",
    "techo_terminal_2k_nor_gl.png",
    "techo_terminal_2k_rough.png",
    "techo_terminal_2k_ao.png",
    "techo_terminal_2k_masks.png",
    "techo_terminal_2k_micro_nor_gl.png",
    "techo_terminal_2k_micro_rough.png",
)


def _set_bsdf_input(bsdf: Any, names: tuple[str, ...], value: Any) -> bool:
    for nm in names:
        inp = bsdf.inputs.get(nm)
        if inp is not None:
            inp.default_value = value
            return True
    return False


def _load_image_unique(bpy_module: Any, path: Path, colorspace: str) -> Any:
    if not path.is_file():
        raise FileNotFoundError(f"Falta textura requerida para techo terminal: {path}")
    resolved = str(path.resolve())
    existing = bpy_module.data.images.get(path.name)
    if existing is not None:
        cur_p = str(Path(bpy_module.path.abspath(existing.filepath)).resolve()) if existing.filepath else ""
        if cur_p == resolved:
            existing.colorspace_settings.name = colorspace
            return existing
        # Evitar colisiones re-apuntando el datablock homonimo si corresponde al mismo archivo logico
        existing.filepath = resolved
        if hasattr(existing, "reload"):
            existing.reload()
        existing.colorspace_settings.name = colorspace
        return existing
    img = bpy_module.data.images.load(resolved, check_existing=True)
    img.name = path.name
    img.colorspace_settings.name = colorspace
    return img


def _resolve_root_transform(bpy_module: Any, root_matrix: Any) -> tuple[tuple[float, float, float], float]:
    mw = root_matrix
    if mw is None:
        root_ob = (
            bpy_module.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
            or bpy_module.data.objects.get("Lookdev_Root")
        )
        if root_ob is not None:
            mw = root_ob.matrix_world
    if mw is None:
        return (0.0, 0.0, 0.0), 0.0
    loc = mw.translation
    rot_z = float(mw.to_euler("XYZ").z)
    return (float(loc.x), float(loc.y), float(loc.z)), rot_z


def _make_tex_node(nt: Any, img: Any, vec_socket: Any, loc: tuple[float, float], label: str) -> Any:
    nd = nt.nodes.new("ShaderNodeTexImage")
    nd.name = label
    nd.label = label
    nd.location = loc
    nd.image = img
    nd.extension = "REPEAT"
    nt.links.new(vec_socket, nd.inputs["Vector"])
    return nd


def _decode_normal_xy(nt: Any, tex_out: Any, strength: float, base_loc: tuple[float, float], prefix: str) -> tuple[Any, Any, Any]:
    """Decodifica RGB [0..1] -> (nx*strength, ny*strength, nz) en espacio local."""
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.name = f"{prefix}_Sep"
    sep.location = (base_loc[0], base_loc[1])
    nt.links.new(tex_out, sep.inputs["Color"])

    outs = []
    for i, ch in enumerate(("Red", "Green", "Blue")):
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.name = f"{prefix}_MR_{ch[0]}"
        mr.clamp = False
        mr.location = (base_loc[0] + 170, base_loc[1] - i * 160)
        mr.inputs["From Min"].default_value = 0.0
        mr.inputs["From Max"].default_value = 1.0
        if i < 2:
            mr.inputs["To Min"].default_value = -strength
            mr.inputs["To Max"].default_value = strength
        else:
            mr.inputs["To Min"].default_value = -1.0
            mr.inputs["To Max"].default_value = 1.0
        nt.links.new(sep.outputs[ch], mr.inputs["Value"])
        outs.append(mr.outputs["Result"])
    return outs[0], outs[1], outs[2]


def build_terminal_roof_material(
    bpy_module: Any,
    tex_dir: Path | str,
    *,
    root_matrix: Any = None,
    mat_name: str = DEFAULT_MAT_NAME,
    params: dict[str, Any] | None = None,
) -> Any:
    """Construye (o reconstruye de forma idempotente) el material `Membrana_Techo_Terminal_Real_L10_7`."""
    cfg = dict(DEFAULT_PARAMS)
    if params:
        cfg.update(params)

    tdir = Path(tex_dir)
    img_albedo = _load_image_unique(bpy_module, tdir / "techo_terminal_2k_albedo.png", "sRGB")
    img_height = _load_image_unique(bpy_module, tdir / "techo_terminal_2k_height.exr", "Non-Color")
    img_nor = _load_image_unique(bpy_module, tdir / "techo_terminal_2k_nor_gl.png", "Non-Color")
    img_rough = _load_image_unique(bpy_module, tdir / "techo_terminal_2k_rough.png", "Non-Color")
    img_ao = _load_image_unique(bpy_module, tdir / "techo_terminal_2k_ao.png", "Non-Color")
    img_masks = _load_image_unique(bpy_module, tdir / "techo_terminal_2k_masks.png", "Non-Color")
    img_mnor = _load_image_unique(bpy_module, tdir / "techo_terminal_2k_micro_nor_gl.png", "Non-Color")
    img_mrough = _load_image_unique(bpy_module, tdir / "techo_terminal_2k_micro_rough.png", "Non-Color")

    root_loc, root_rot_z = _resolve_root_transform(bpy_module, root_matrix)

    mat = bpy_module.data.materials.get(mat_name) or bpy_module.data.materials.new(mat_name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    # 1. Coordenadas World-Space -> Building-Local (1:1 m, eje X = longitud de rollo)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "Roof_Geom"
    geom.location = (-2100, 120)

    sub_root = nt.nodes.new("ShaderNodeVectorMath")
    sub_root.name = "Roof_SubRoot"
    sub_root.operation = "SUBTRACT"
    sub_root.location = (-1900, 120)
    sub_root.inputs[1].default_value = root_loc
    nt.links.new(geom.outputs["Position"], sub_root.inputs[0])

    rot_to_local = nt.nodes.new("ShaderNodeVectorRotate")
    rot_to_local.name = "Roof_ToLocal"
    rot_to_local.rotation_type = "Z_AXIS"
    rot_to_local.location = (-1700, 120)
    rot_to_local.inputs["Angle"].default_value = -root_rot_z
    nt.links.new(sub_root.outputs["Vector"], rot_to_local.inputs["Vector"])

    # Offset aleatorio por objeto para romper repeticion entre azoteas
    obj_info = nt.nodes.new("ShaderNodeObjectInfo")
    obj_info.name = "Roof_ObjInfo"
    obj_info.location = (-1900, -140)

    rand_u = nt.nodes.new("ShaderNodeMath")
    rand_u.name = "Roof_RandU"
    rand_u.operation = "MULTIPLY"
    rand_u.location = (-1700, -110)
    rand_u.inputs[1].default_value = 7.31
    nt.links.new(obj_info.outputs["Random"], rand_u.inputs[0])

    rand_v_mul = nt.nodes.new("ShaderNodeMath")
    rand_v_mul.name = "Roof_RandV_Mul"
    rand_v_mul.operation = "MULTIPLY"
    rand_v_mul.location = (-1780, -240)
    rand_v_mul.inputs[1].default_value = 8.0
    nt.links.new(obj_info.outputs["Random"], rand_v_mul.inputs[0])

    rand_v = nt.nodes.new("ShaderNodeMath")
    rand_v.name = "Roof_RandV"
    rand_v.operation = "FLOOR"
    rand_v.location = (-1620, -240)
    nt.links.new(rand_v_mul.outputs["Value"], rand_v.inputs[0])

    rand_vec = nt.nodes.new("ShaderNodeCombineXYZ")
    rand_vec.name = "Roof_RandVec"
    rand_vec.location = (-1460, -160)
    nt.links.new(rand_u.outputs["Value"], rand_vec.inputs["X"])
    nt.links.new(rand_v.outputs["Value"], rand_vec.inputs["Y"])

    local_off = nt.nodes.new("ShaderNodeVectorMath")
    local_off.name = "Roof_LocalOff"
    local_off.operation = "ADD"
    local_off.location = (-1340, 100)
    nt.links.new(rot_to_local.outputs["Vector"], local_off.inputs[0])
    nt.links.new(rand_vec.outputs["Vector"], local_off.inputs[1])

    map_macro = nt.nodes.new("ShaderNodeMapping")
    map_macro.name = "Roof_MapMacro"
    map_macro.location = (-1140, 220)
    map_macro.inputs["Scale"].default_value = (1.0 / MACRO_TILE_W_M, 1.0 / MACRO_TILE_H_M, 1.0)
    nt.links.new(local_off.outputs["Vector"], map_macro.inputs["Vector"])

    map_micro = nt.nodes.new("ShaderNodeMapping")
    map_micro.name = "Roof_MapMicro"
    map_micro.location = (-1140, -180)
    map_micro.inputs["Scale"].default_value = (1.0 / MICRO_TILE_M, 1.0 / MICRO_TILE_M, 1.0)
    nt.links.new(local_off.outputs["Vector"], map_micro.inputs["Vector"])

    # 2. Texturas macro (10x8 m) y micro (0.50x0.50 m)
    t_alb = _make_tex_node(nt, img_albedo, map_macro.outputs["Vector"], (-880, 620), "Roof_Tex_Albedo")
    t_ao = _make_tex_node(nt, img_ao, map_macro.outputs["Vector"], (-880, 340), "Roof_Tex_AO")
    t_rough = _make_tex_node(nt, img_rough, map_macro.outputs["Vector"], (-880, 60), "Roof_Tex_Rough")
    t_masks = _make_tex_node(nt, img_masks, map_macro.outputs["Vector"], (-880, -220), "Roof_Tex_Masks")
    t_height = _make_tex_node(nt, img_height, map_macro.outputs["Vector"], (-880, -500), "Roof_Tex_Height")
    t_nor = _make_tex_node(nt, img_nor, map_macro.outputs["Vector"], (-880, -780), "Roof_Tex_NorGL")

    t_mrough = _make_tex_node(nt, img_mrough, map_micro.outputs["Vector"], (-880, -1100), "Roof_Tex_MicroRough")
    t_mnor = _make_tex_node(nt, img_mnor, map_micro.outputs["Vector"], (-880, -1380), "Roof_Tex_MicroNorGL")

    # 3. Modulacion macro procedural multi-escala (3 / 12 / 40 m -> +-6%, SIN parches HSV)
    n3 = nt.nodes.new("ShaderNodeTexNoise")
    n3.name = "Roof_MacroN3"
    n3.location = (-880, 900)
    n3.inputs["Scale"].default_value = 1.0 / 3.0
    n3.inputs["Detail"].default_value = 2.0
    nt.links.new(rot_to_local.outputs["Vector"], n3.inputs["Vector"])

    n12 = nt.nodes.new("ShaderNodeTexNoise")
    n12.name = "Roof_MacroN12"
    n12.location = (-880, 1140)
    n12.inputs["Scale"].default_value = 1.0 / 12.0
    n12.inputs["Detail"].default_value = 2.0
    nt.links.new(rot_to_local.outputs["Vector"], n12.inputs["Vector"])

    n40 = nt.nodes.new("ShaderNodeTexNoise")
    n40.name = "Roof_MacroN40"
    n40.location = (-880, 1380)
    n40.inputs["Scale"].default_value = 1.0 / 40.0
    n40.inputs["Detail"].default_value = 1.5
    nt.links.new(rot_to_local.outputs["Vector"], n40.inputs["Vector"])

    m_12 = nt.nodes.new("ShaderNodeMath")
    m_12.operation = "MULTIPLY_ADD"
    m_12.location = (-600, 1140)
    m_12.inputs[1].default_value = 0.55
    m_12.inputs[2].default_value = 0.0
    nt.links.new(n12.outputs["Fac"], m_12.inputs[0])

    m_3 = nt.nodes.new("ShaderNodeMath")
    m_3.operation = "MULTIPLY_ADD"
    m_3.location = (-600, 960)
    m_3.inputs[1].default_value = 0.25
    nt.links.new(n3.outputs["Fac"], m_3.inputs[0])
    nt.links.new(m_12.outputs["Value"], m_3.inputs[2])

    m_40 = nt.nodes.new("ShaderNodeMath")
    m_40.operation = "MULTIPLY_ADD"
    m_40.location = (-420, 1080)
    m_40.inputs[1].default_value = 0.20
    nt.links.new(n40.outputs["Fac"], m_40.inputs[0])
    nt.links.new(m_3.outputs["Value"], m_40.inputs[2])

    amp = float(cfg["macro_var_amp"])
    mr_var = nt.nodes.new("ShaderNodeMapRange")
    mr_var.name = "Roof_MacroVarRange"
    mr_var.clamp = True
    mr_var.location = (-240, 1080)
    mr_var.inputs["From Min"].default_value = 0.20
    mr_var.inputs["From Max"].default_value = 0.80
    mr_var.inputs["To Min"].default_value = 1.0 - amp
    mr_var.inputs["To Max"].default_value = 1.0 + amp
    nt.links.new(m_40.outputs["Value"], mr_var.inputs["Value"])

    # Multiplicar albedo x variacion macro x micro-AO (y opcional ganancia escalar)
    mix_var = nt.nodes.new("ShaderNodeMix")
    mix_var.name = "Roof_Albedo_MacroVar"
    mix_var.data_type = "RGBA"
    mix_var.blend_type = "MULTIPLY"
    mix_var.location = (-460, 620)
    mix_var.inputs[0].default_value = 1.0
    nt.links.new(t_alb.outputs["Color"], mix_var.inputs[6])
    nt.links.new(mr_var.outputs["Result"], mix_var.inputs[7])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.name = "Roof_Albedo_AO"
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.location = (-240, 520)
    mix_ao.inputs[0].default_value = float(cfg["ao_mix"])
    nt.links.new(mix_var.outputs[2], mix_ao.inputs[6])
    nt.links.new(t_ao.outputs["Color"], mix_ao.inputs[7])

    albedo_out = mix_ao.outputs[2]
    g_rgb = tuple(float(x) for x in cfg["albedo_gain"])
    if any(abs(c - 1.0) > 1e-4 for c in g_rgb):
        mix_gain = nt.nodes.new("ShaderNodeMix")
        mix_gain.name = "Roof_Albedo_Gain"
        mix_gain.data_type = "RGBA"
        mix_gain.blend_type = "MULTIPLY"
        mix_gain.location = (-40, 520)
        mix_gain.inputs[0].default_value = 1.0
        mix_gain.inputs[7].default_value = (g_rgb[0], g_rgb[1], g_rgb[2], 1.0)
        nt.links.new(albedo_out, mix_gain.inputs[6])
        albedo_out = mix_gain.outputs[2]

    # 4. Rugosidad (85% macro + 15% micro + sutil ajuste cordon desde masks.R, clamp [0.34, 0.94])
    mix_r = nt.nodes.new("ShaderNodeMix")
    mix_r.name = "Roof_Rough_Mix"
    mix_r.data_type = "FLOAT"
    mix_r.location = (-460, 40)
    mix_r.inputs[0].default_value = float(cfg["rough_micro_mix"])
    nt.links.new(t_rough.outputs["Color"], mix_r.inputs[2])
    nt.links.new(t_mrough.outputs["Color"], mix_r.inputs[3])

    sep_m = nt.nodes.new("ShaderNodeSeparateColor")
    sep_m.name = "Roof_Masks_Sep"
    sep_m.location = (-560, -220)
    nt.links.new(t_masks.outputs["Color"], sep_m.inputs["Color"])

    seam_r = nt.nodes.new("ShaderNodeMath")
    seam_r.name = "Roof_Seam_RoughDelta"
    seam_r.operation = "MULTIPLY_ADD"
    seam_r.location = (-260, -60)
    seam_r.inputs[1].default_value = float(cfg["seam_rough_delta"])
    nt.links.new(sep_m.outputs["Red"], seam_r.inputs[0])
    nt.links.new(mix_r.outputs[0], seam_r.inputs[2])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.name = "Roof_Rough_Clamp"
    mr_r.clamp = True
    mr_r.location = (-60, 40)
    mr_r.inputs["From Min"].default_value = float(cfg["rough_min"])
    mr_r.inputs["From Max"].default_value = float(cfg["rough_max"])
    mr_r.inputs["To Min"].default_value = float(cfg["rough_min"])
    mr_r.inputs["To Max"].default_value = float(cfg["rough_max"])
    nt.links.new(seam_r.outputs["Value"], mr_r.inputs["Value"])

    # 5. Relieve fisico independiente de UVs (preserva normales de techos inclinados + delta XY rotado + Bump height.exr)
    nx1, ny1, _nz1 = _decode_normal_xy(nt, t_nor.outputs["Color"], float(cfg["macro_nor_str"]), (-560, -780), "Roof_MN")
    nx2, ny2, _nz2 = _decode_normal_xy(nt, t_mnor.outputs["Color"], float(cfg["micro_nor_str"]), (-560, -1380), "Roof_uN")

    add_nx = nt.nodes.new("ShaderNodeMath")
    add_nx.operation = "ADD"
    add_nx.location = (-180, -820)
    nt.links.new(nx1, add_nx.inputs[0])
    nt.links.new(nx2, add_nx.inputs[1])

    add_ny = nt.nodes.new("ShaderNodeMath")
    add_ny.operation = "ADD"
    add_ny.location = (-180, -980)
    nt.links.new(ny1, add_ny.inputs[0])
    nt.links.new(ny2, add_ny.inputs[1])

    comb_d = nt.nodes.new("ShaderNodeCombineXYZ")
    comb_d.name = "Roof_Normal_DeltaLocal"
    comb_d.location = (10, -940)
    nt.links.new(add_nx.outputs["Value"], comb_d.inputs["X"])
    nt.links.new(add_ny.outputs["Value"], comb_d.inputs["Y"])
    comb_d.inputs["Z"].default_value = 0.0

    rot_to_world = nt.nodes.new("ShaderNodeVectorRotate")
    rot_to_world.name = "Roof_Normal_DeltaWorld"
    rot_to_world.rotation_type = "Z_AXIS"
    rot_to_world.location = (190, -940)
    rot_to_world.inputs["Angle"].default_value = root_rot_z
    nt.links.new(comb_d.outputs["Vector"], rot_to_world.inputs["Vector"])

    add_geo = nt.nodes.new("ShaderNodeVectorMath")
    add_geo.name = "Roof_Normal_AddGeo"
    add_geo.operation = "ADD"
    add_geo.location = (370, -940)
    nt.links.new(geom.outputs["Normal"], add_geo.inputs[0])
    nt.links.new(rot_to_world.outputs["Vector"], add_geo.inputs[1])

    norm_n = nt.nodes.new("ShaderNodeVectorMath")
    norm_n.name = "Roof_Normal_Normalize"
    norm_n.operation = "NORMALIZE"
    norm_n.location = (530, -940)
    nt.links.new(add_geo.outputs["Vector"], norm_n.inputs[0])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.name = "Roof_Height_Bump"
    bump.location = (700, -680)
    bump.inputs["Distance"].default_value = 1.0
    bump.inputs["Strength"].default_value = float(cfg["bump_strength"])
    nt.links.new(t_height.outputs["Color"], bump.inputs["Height"])
    nt.links.new(norm_n.outputs["Vector"], bump.inputs["Normal"])

    # 6. Anti-velo azul cielo dentro del material (BSDF_Matte Spec=0 <-> BSDF_Spec Spec=0.12..0.22 via Facing)
    bsdf_matte = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf_matte.name = "Roof_BSDF_Matte"
    bsdf_matte.location = (260, 320)
    _set_bsdf_input(bsdf_matte, ("Specular IOR Level", "Specular"), 0.0)
    _set_bsdf_input(bsdf_matte, ("Coat Weight", "Clearcoat"), 0.0)
    _set_bsdf_input(bsdf_matte, ("Metallic",), 0.0)
    nt.links.new(albedo_out, bsdf_matte.inputs["Base Color"])
    nt.links.new(mr_r.outputs["Result"], bsdf_matte.inputs["Roughness"])
    nt.links.new(bump.outputs["Normal"], bsdf_matte.inputs["Normal"])

    bsdf_spec = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf_spec.name = "Roof_BSDF_Spec"
    bsdf_spec.location = (260, -140)
    _set_bsdf_input(bsdf_spec, ("Specular IOR Level", "Specular"), float(cfg["spec_level"]))
    _set_bsdf_input(bsdf_spec, ("Coat Weight", "Clearcoat"), 0.0)
    _set_bsdf_input(bsdf_spec, ("Metallic",), 0.0)
    nt.links.new(albedo_out, bsdf_spec.inputs["Base Color"])
    nt.links.new(mr_r.outputs["Result"], bsdf_spec.inputs["Roughness"])
    nt.links.new(bump.outputs["Normal"], bsdf_spec.inputs["Normal"])

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.name = "Roof_Facing"
    lw.location = (200, 620)
    lw.inputs["Blend"].default_value = 0.50

    mr_gm = nt.nodes.new("ShaderNodeMapRange")
    mr_gm.name = "Roof_GlossMix_Facing"
    mr_gm.clamp = True
    mr_gm.location = (400, 620)
    mr_gm.inputs["From Min"].default_value = float(cfg.get("gloss_facing_min", 0.58))
    mr_gm.inputs["From Max"].default_value = float(cfg.get("gloss_facing_max", 0.69))
    mr_gm.inputs["To Min"].default_value = float(cfg["gloss_mix_nadir"])
    mr_gm.inputs["To Max"].default_value = float(cfg["gloss_mix_grazing"])
    nt.links.new(lw.outputs["Facing"], mr_gm.inputs["Value"])

    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.name = "Roof_AntiVeil_Mix"
    mix_sh.location = (680, 160)
    nt.links.new(mr_gm.outputs["Result"], mix_sh.inputs[0])
    nt.links.new(bsdf_matte.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(bsdf_spec.outputs["BSDF"], mix_sh.inputs[2])

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.name = "Material Output"
    out.location = (940, 160)
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])

    # AOV `roof_mask` compatible Blender 3.6 y 4.5
    aov = nt.nodes.new("ShaderNodeOutputAOV")
    if hasattr(aov, "aov_name"):
        aov.aov_name = "roof_mask"
    else:
        aov.name = "roof_mask"
    aov.location = (940, -140)
    aov.inputs["Value"].default_value = 1.0

    return mat


def assign_terminal_roof_faces(bpy_module: Any, scope_data: dict[str, Any], mat: Any) -> dict[str, Any]:
    """Reasigna UNICAMENTE `material_index` de las caras listadas en `alcance_techo_terminal.json`."""
    objs_map = scope_data.get("objects", {})
    reassigned_objs = 0
    reassigned_faces = 0
    total_area_m2 = 0.0

    for obj_name, info in sorted(objs_map.items()):
        ob = bpy_module.data.objects.get(obj_name)
        if ob is None or ob.type != "MESH" or ob.data is None:
            raise RuntimeError(f"Objeto de alcance no encontrado en .blend: {obj_name}")
        if ob.data.users > 1:
            ob.data = ob.data.copy()
        me = ob.data
        slot_idx = None
        for idx, slot in enumerate(ob.material_slots):
            if slot.material is not None and slot.material.name == mat.name:
                slot_idx = idx
                break
        if slot_idx is None:
            me.materials.append(mat)
            slot_idx = len(me.materials) - 1

        fset = {int(fi) for fi in info["face_indices"]}
        changed = 0
        for poly in me.polygons:
            if poly.index in fset:
                poly.material_index = slot_idx
                changed += 1
        if changed != len(fset):
            raise RuntimeError(f"Mismatch caras en {obj_name}: esperadas={len(fset)}, asignadas={changed}")
        me.update()
        reassigned_objs += 1
        reassigned_faces += changed
        total_area_m2 += float(info.get("area_m2", 0.0))

    return {
        "objects_count": reassigned_objs,
        "faces_count": reassigned_faces,
        "area_m2": round(total_area_m2, 3),
    }


__all__ = [
    "DEFAULT_MAT_NAME",
    "DEFAULT_PARAMS",
    "EXPECTED_2K_FILES",
    "assign_terminal_roof_faces",
    "build_terminal_roof_material",
]
