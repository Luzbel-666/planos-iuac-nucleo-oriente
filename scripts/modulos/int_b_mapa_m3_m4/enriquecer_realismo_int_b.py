"""
scripts/modulos/int_b_mapa_m3_m4/enriquecer_realismo_int_b.py

Upgrade de fotorrealismo para `INT_B` usando:
- Modelos 3D reales gratuitos de BlenderKit (`is_free:true`) + biblioteca local
  Poly Haven / BlenderKit de `Planos IUAC` (instancing por colección, 0 duplicación RAM).
- Texturas PBR reales `2K-JPG` CC0 de ambientCG (`CorrugatedSteel007A`,
  `CorrugatedSteel005`, `Concrete034`, `Asphalt031`, `Grass004`, `Ground037`).
- Reparación en memoria de los 3 techos negros de `M4_Edif_H1_*`
  (`UV/FLAT` -> `Object/BOX` en `Mat_M4_Edif_*`).

Compatible estrictamente con Blender 3.6.23 LTS:
- Principled BSDF localizado por `n.type == 'BSDF_PRINCIPLED'`.
- `sRGB` en Color/Albedo y `Non-Color` en Roughness/Metallic/Normal.
- Todos los props nuevos viven en `00_Slot_Macro_Zona_Deportiva_M3/INT_B_Realismo_BK_PBR`.
- Ninguna colección plantilla `_Tpl_INTB_*` queda ligada a `scene.collection`.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, get_bsdf, make_col
from construir_zona_este_int_b import build_east_industrial_zone

TEX_INTB = PROJECT_ROOT / "escenas" / "assets" / "textures" / "int_b_m3_m4"
MOD_INTB = PROJECT_ROOT / "escenas" / "assets" / "models" / "int_b_m3_m4"
MOD_M4 = PROJECT_ROOT / "escenas" / "assets" / "models" / "m4_svbc"
MOD_F360 = PROJECT_ROOT / "escenas" / "assets" / "models" / "fachada_360"
CAL_JSON = PROJECT_ROOT / "04_Trabajo en equipo" / "00_Integracion_Final" / "calibracion_satelital_int_b.json"

Z_GROUND_Z18 = -0.092
Z_ISLAND_TOP = 0.160
Z_MEADOW_TOP = 0.058


def _load_img(path: Path, colorspace: str) -> bpy.types.Image:
    key = path.name
    for im in bpy.data.images:
        if im.name == key or (im.filepath and Path(bpy.path.abspath(im.filepath)).resolve() == path.resolve()):
            im.colorspace_settings.name = colorspace
            return im
    im = bpy.data.images.load(str(path.resolve()), check_existing=True)
    im.colorspace_settings.name = colorspace
    return im


def _acg_files(asset_id: str) -> dict[str, Path]:
    d = TEX_INTB / asset_id
    out: dict[str, Path] = {}
    for suf, k in (
        ("_Color.jpg", "color"),
        ("_Roughness.jpg", "rough"),
        ("_NormalGL.jpg", "normal"),
        ("_Metalness.jpg", "metal"),
    ):
        p = d / f"{asset_id}_2K-JPG{suf}"
        if p.is_file():
            out[k] = p
    return out


def _make_box_pbr_material(
    name: str,
    asset_id: str,
    scale: float,
    tint_rgb: tuple[float, float, float] | None = None,
    tint_fac: float = 0.0,
    rough_bias: tuple[float, float] | None = None,
    metallic_override: float | None = None,
    normal_strength: float = 0.85,
    weathering_noise: float = 0.0,
    weathering_scale: float = 0.05,
) -> bpy.types.Material:
    files = _acg_files(asset_id)
    if "color" not in files:
        raise FileNotFoundError(f"Faltan texturas ambientCG para {asset_id} en {TEX_INTB / asset_id}")

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    out_n.location = (700, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (380, 0)
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-860, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-660, 0)
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

    img_col = nt.nodes.new("ShaderNodeTexImage")
    img_col.location = (-400, 260)
    img_col.image = _load_img(files["color"], "sRGB")
    img_col.projection = "BOX"
    img_col.projection_blend = 0.25
    nt.links.new(mp.outputs["Vector"], img_col.inputs["Vector"])

    col_out = img_col.outputs["Color"]
    if tint_rgb is not None and tint_fac > 0.0:
        mix_t = nt.nodes.new("ShaderNodeMixRGB")
        mix_t.location = (-80, 260)
        mix_t.blend_type = "MIX"
        mix_t.inputs["Fac"].default_value = tint_fac
        mix_t.inputs["Color2"].default_value = (tint_rgb[0], tint_rgb[1], tint_rgb[2], 1.0)
        nt.links.new(col_out, mix_t.inputs["Color1"])
        col_out = mix_t.outputs["Color"]

    if weathering_noise > 0.0:
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.location = (-400, 520)
        ns.inputs["Scale"].default_value = weathering_scale
        ns.inputs["Detail"].default_value = 5.0
        ns.inputs["Roughness"].default_value = 0.62
        nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
        cr = nt.nodes.new("ShaderNodeValToRGB")
        cr.location = (-160, 520)
        cr.color_ramp.elements[0].position = 0.28
        cr.color_ramp.elements[0].color = (0.76, 0.74, 0.70, 1.0)
        cr.color_ramp.elements[1].position = 0.74
        cr.color_ramp.elements[1].color = (1.0, 1.0, 0.99, 1.0)
        nt.links.new(ns.outputs["Fac"], cr.inputs["Fac"])
        mix_w = nt.nodes.new("ShaderNodeMixRGB")
        mix_w.location = (120, 280)
        mix_w.blend_type = "MULTIPLY"
        mix_w.inputs["Fac"].default_value = weathering_noise
        nt.links.new(col_out, mix_w.inputs["Color1"])
        nt.links.new(cr.outputs["Color"], mix_w.inputs["Color2"])
        col_out = mix_w.outputs["Color"]

    nt.links.new(col_out, bsdf.inputs["Base Color"])

    if "metal" in files and metallic_override is None:
        img_met = nt.nodes.new("ShaderNodeTexImage")
        img_met.location = (-400, -10)
        img_met.image = _load_img(files["metal"], "Non-Color")
        img_met.projection = "BOX"
        img_met.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], img_met.inputs["Vector"])
        nt.links.new(img_met.outputs["Color"], bsdf.inputs["Metallic"])
    elif metallic_override is not None:
        bsdf.inputs["Metallic"].default_value = metallic_override

    if "rough" in files:
        img_rgh = nt.nodes.new("ShaderNodeTexImage")
        img_rgh.location = (-400, -260)
        img_rgh.image = _load_img(files["rough"], "Non-Color")
        img_rgh.projection = "BOX"
        img_rgh.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], img_rgh.inputs["Vector"])
        if rough_bias is not None:
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.location = (-60, -260)
            mr.clamp = True
            mr.inputs["To Min"].default_value = rough_bias[0]
            mr.inputs["To Max"].default_value = rough_bias[1]
            nt.links.new(img_rgh.outputs["Color"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
        else:
            nt.links.new(img_rgh.outputs["Color"], bsdf.inputs["Roughness"])

    if "normal" in files:
        img_nor = nt.nodes.new("ShaderNodeTexImage")
        img_nor.location = (-400, -520)
        img_nor.image = _load_img(files["normal"], "Non-Color")
        img_nor.projection = "BOX"
        img_nor.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], img_nor.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (-60, -520)
        nm.inputs["Strength"].default_value = normal_strength
        nt.links.new(img_nor.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _build_tropical_meadow_material(name: str, green_bias: float = 0.52) -> bpy.types.Material:
    """Mezcla PBR real 2K de Grass004 + Ground037 (tierra arenosa tropical) por ruido multi-escala."""
    grass = _acg_files("Grass004")
    ground = _acg_files("Ground037")
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    out_n.location = (820, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (520, 0)
    bsdf.inputs["Specular"].default_value = 0.28
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-980, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-780, 0)
    mp.inputs["Scale"].default_value = (0.18, 0.18, 0.18)
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

    # Máscara multi-escala (manchas secas orgánicas tropicales)
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.location = (-760, 420)
    n_mac.inputs["Scale"].default_value = 0.032
    n_mac.inputs["Detail"].default_value = 6.0
    n_mac.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.location = (-500, 420)
    lo = max(0.15, 0.62 - green_bias * 0.45)
    hi = min(0.85, lo + 0.30)
    cr.color_ramp.elements[0].position = lo
    cr.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cr.color_ramp.elements[1].position = hi
    cr.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(n_mac.outputs["Fac"], cr.inputs["Fac"])

    def _tex(path: Path, cs: str, y: float) -> bpy.types.Node:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.location = (-480, y)
        tn.image = _load_img(path, cs)
        tn.projection = "BOX"
        tn.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        return tn

    g_col = _tex(grass["color"], "sRGB", 180)
    s_col = _tex(ground["color"], "sRGB", -60)
    g_rgh = _tex(grass["rough"], "Non-Color", -300)
    s_rgh = _tex(ground["rough"], "Non-Color", -520)
    g_nor = _tex(grass["normal"], "Non-Color", -760)
    s_nor = _tex(ground["normal"], "Non-Color", -980)

    # Mezcla Color (Grass -> Ground en zonas secas)
    mix_c = nt.nodes.new("ShaderNodeMixRGB")
    mix_c.location = (-80, 160)
    nt.links.new(cr.outputs["Color"], mix_c.inputs["Fac"])
    nt.links.new(g_col.outputs["Color"], mix_c.inputs["Color1"])
    nt.links.new(s_col.outputs["Color"], mix_c.inputs["Color2"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.location = (180, 160)
    hsv.inputs["Hue"].default_value = 0.495
    hsv.inputs["Saturation"].default_value = 0.88
    hsv.inputs["Value"].default_value = 0.90
    nt.links.new(mix_c.outputs["Color"], hsv.inputs["Color"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

    # Mezcla Roughness (0.76..0.95 mate natural)
    mix_r = nt.nodes.new("ShaderNodeMixRGB")
    mix_r.location = (-80, -340)
    nt.links.new(cr.outputs["Color"], mix_r.inputs["Fac"])
    nt.links.new(g_rgh.outputs["Color"], mix_r.inputs["Color1"])
    nt.links.new(s_rgh.outputs["Color"], mix_r.inputs["Color2"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.location = (180, -340)
    mr.clamp = True
    mr.inputs["To Min"].default_value = 0.78
    mr.inputs["To Max"].default_value = 0.95
    nt.links.new(mix_r.outputs["Color"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    # Mezcla Normal
    mix_n = nt.nodes.new("ShaderNodeMixRGB")
    mix_n.location = (-80, -820)
    nt.links.new(cr.outputs["Color"], mix_n.inputs["Fac"])
    nt.links.new(g_nor.outputs["Color"], mix_n.inputs["Color1"])
    nt.links.new(s_nor.outputs["Color"], mix_n.inputs["Color2"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.location = (180, -820)
    nm.inputs["Strength"].default_value = 0.90
    nt.links.new(mix_n.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _preserve_m3_world_grass(name: str = "M3_Grama_Silvestre") -> bool:
    """Preserva el shader World Space (`NEW_GEOMETRY`) de M3 (`m3_iter_24`) sin sobrescribirlo."""
    mat = bpy.data.materials.get(name)
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nodes = mat.node_tree.nodes
    if not any(n.type == "NEW_GEOMETRY" for n in nodes):
        return False
    for n in nodes:
        if n.type == "TEX_IMAGE" and n.image is not None:
            nl = n.image.name.lower()
            if any(k in nl for k in ("_rough", "_nor", "_ao", "_metal")):
                n.image.colorspace_settings.name = "Non-Color"
            elif any(k in nl for k in ("_diff", "_color")):
                n.image.colorspace_settings.name = "sRGB"
    print(f"[GRASS PRESERVED] {name} World Space (m3_iter_24) conservado intacto")
    return True


def _build_photoreal_coastal_meadow_material(
    name: str,
    soil_thresh: float = 0.54,
    dry_fac: float = 0.42,
) -> bpy.types.Material:
    """Pradera costera tropical PBR 2K en World Space (Grass004 + Ground037 + Ground109)."""
    grass = _acg_files("Grass004")
    sparse = _acg_files("Ground037")
    soil = _acg_files("Ground109")
    if "color" not in grass or "color" not in sparse or "color" not in soil:
        raise FileNotFoundError(f"Faltan texturas 2K (Grass004/Ground037/Ground109) en {TEX_INTB}")

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    out_n.location = (1450, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (1140, 0)
    bsdf.inputs["Specular"].default_value = 0.20
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1650, 0)

    def _mapping(scale: float, rot_z_deg: float, loc_xy: tuple[float, float], y: float) -> bpy.types.Node:
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-1380, y)
        mp.inputs["Scale"].default_value = (scale, scale, scale)
        mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot_z_deg))
        mp.inputs["Location"].default_value = (loc_xy[0], loc_xy[1], 0.0)
        nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])
        return mp

    def _tex(path: Path, cs: str, mp: bpy.types.Node, x: float, y: float) -> bpy.types.Node:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.location = (x, y)
        tn.image = _load_img(path, cs)
        tn.projection = "BOX"
        tn.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        return tn

    # Capa 1: Grama 2K real sin tiling (doble muestreo rotado y desfasado)
    mp_ga = _mapping(0.24, 11.0, (0.0, 0.0), 460)
    mp_gb = _mapping(0.068, 67.0, (13.7, -9.3), 200)
    ga_col = _tex(grass["color"], "sRGB", mp_ga, -1080, 460)
    gb_col = _tex(grass["color"], "sRGB", mp_gb, -1080, 200)

    ns_tile = nt.nodes.new("ShaderNodeTexNoise")
    ns_tile.location = (-1080, 680)
    ns_tile.inputs["Scale"].default_value = 0.055
    ns_tile.inputs["Detail"].default_value = 5.0
    ns_tile.inputs["Roughness"].default_value = 0.62
    nt.links.new(geom.outputs["Position"], ns_tile.inputs["Vector"])

    mr_tile = nt.nodes.new("ShaderNodeMapRange")
    mr_tile.location = (-840, 680)
    mr_tile.clamp = True
    mr_tile.inputs["From Min"].default_value = 0.34
    mr_tile.inputs["From Max"].default_value = 0.66
    mr_tile.inputs["To Min"].default_value = 0.0
    mr_tile.inputs["To Max"].default_value = 0.45
    nt.links.new(ns_tile.outputs["Fac"], mr_tile.inputs["Value"])

    mix_g = nt.nodes.new("ShaderNodeMixRGB")
    mix_g.location = (-600, 380)
    nt.links.new(mr_tile.outputs["Result"], mix_g.inputs["Fac"])
    nt.links.new(ga_col.outputs["Color"], mix_g.inputs["Color1"])
    nt.links.new(gb_col.outputs["Color"], mix_g.inputs["Color2"])

    hsv_fresh = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_fresh.location = (-360, 440)
    hsv_fresh.inputs["Hue"].default_value = 0.495
    hsv_fresh.inputs["Saturation"].default_value = 0.90
    hsv_fresh.inputs["Value"].default_value = 0.72
    nt.links.new(mix_g.outputs["Color"], hsv_fresh.inputs["Color"])

    # Capa 2: Variación orgánica de pasto dorado/soleado al sol (rampa ajustada al rango Perlin [0.30..0.70])
    hsv_gold = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_gold.location = (-360, 220)
    hsv_gold.inputs["Hue"].default_value = 0.455
    hsv_gold.inputs["Saturation"].default_value = 0.76
    hsv_gold.inputs["Value"].default_value = 0.88
    nt.links.new(mix_g.outputs["Color"], hsv_gold.inputs["Color"])

    ns_gold = nt.nodes.new("ShaderNodeTexNoise")
    ns_gold.location = (-840, 920)
    ns_gold.inputs["Scale"].default_value = 0.024
    ns_gold.inputs["Detail"].default_value = 8.0
    ns_gold.inputs["Roughness"].default_value = 0.68
    ns_gold.inputs["Distortion"].default_value = 0.40
    nt.links.new(geom.outputs["Position"], ns_gold.inputs["Vector"])

    cr_gold = nt.nodes.new("ShaderNodeValToRGB")
    cr_gold.location = (-580, 920)
    cr_gold.color_ramp.elements[0].position = 0.38
    cr_gold.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cr_gold.color_ramp.elements[1].position = 0.62
    cr_gold.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ns_gold.outputs["Fac"], cr_gold.inputs["Fac"])

    mul_gold = nt.nodes.new("ShaderNodeMath")
    mul_gold.location = (-320, 920)
    mul_gold.operation = "MULTIPLY"
    mul_gold.inputs[1].default_value = min(0.85, dry_fac * 1.45)
    nt.links.new(cr_gold.outputs["Color"], mul_gold.inputs[0])

    mix_l12 = nt.nodes.new("ShaderNodeMixRGB")
    mix_l12.location = (-80, 380)
    nt.links.new(mul_gold.outputs["Value"], mix_l12.inputs["Fac"])
    nt.links.new(hsv_fresh.outputs["Color"], mix_l12.inputs["Color1"])
    nt.links.new(hsv_gold.outputs["Color"], mix_l12.inputs["Color2"])

    # Capa 3: Transición de grama rala (Ground037) + claros de tierra seca costera (Ground109)
    mp_sp = _mapping(0.18, 37.0, (-4.1, 7.6), -60)
    mp_so = _mapping(0.14, 23.0, (5.9, 11.2), -320)
    sp_col = _tex(sparse["color"], "sRGB", mp_sp, -1080, -60)
    so_col = _tex(soil["color"], "sRGB", mp_so, -1080, -320)

    hsv_sp = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_sp.location = (-740, -60)
    hsv_sp.inputs["Hue"].default_value = 0.490
    hsv_sp.inputs["Saturation"].default_value = 0.86
    hsv_sp.inputs["Value"].default_value = 0.78
    nt.links.new(sp_col.outputs["Color"], hsv_sp.inputs["Color"])

    hsv_so = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_so.location = (-740, -320)
    hsv_so.inputs["Hue"].default_value = 0.500
    hsv_so.inputs["Saturation"].default_value = 0.88
    hsv_so.inputs["Value"].default_value = 0.78
    nt.links.new(so_col.outputs["Color"], hsv_so.inputs["Color"])

    # Máscara orgánica multi-escala (macro + detalle, centrada en Perlin [0.35..0.65])
    ns_m1 = nt.nodes.new("ShaderNodeTexNoise")
    ns_m1.location = (-1080, -620)
    ns_m1.inputs["Scale"].default_value = 0.022
    ns_m1.inputs["Detail"].default_value = 8.0
    ns_m1.inputs["Roughness"].default_value = 0.68
    ns_m1.inputs["Distortion"].default_value = 0.42
    nt.links.new(geom.outputs["Position"], ns_m1.inputs["Vector"])

    ns_m2 = nt.nodes.new("ShaderNodeTexNoise")
    ns_m2.location = (-1080, -860)
    ns_m2.inputs["Scale"].default_value = 0.095
    ns_m2.inputs["Detail"].default_value = 6.0
    ns_m2.inputs["Roughness"].default_value = 0.74
    nt.links.new(geom.outputs["Position"], ns_m2.inputs["Vector"])

    mix_mask = nt.nodes.new("ShaderNodeMixRGB")
    mix_mask.location = (-800, -720)
    mix_mask.inputs["Fac"].default_value = 0.42
    nt.links.new(ns_m1.outputs["Fac"], mix_mask.inputs["Color1"])
    nt.links.new(ns_m2.outputs["Fac"], mix_mask.inputs["Color2"])

    cr_sp = nt.nodes.new("ShaderNodeValToRGB")
    cr_sp.location = (-520, -560)
    cr_sp.color_ramp.elements[0].position = max(0.20, soil_thresh - 0.12)
    cr_sp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cr_sp.color_ramp.elements[1].position = min(0.82, soil_thresh + 0.02)
    cr_sp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(mix_mask.outputs["Color"], cr_sp.inputs["Fac"])

    mul_sp = nt.nodes.new("ShaderNodeMath")
    mul_sp.location = (-220, -560)
    mul_sp.operation = "MULTIPLY"
    mul_sp.inputs[1].default_value = 0.78
    nt.links.new(cr_sp.outputs["Color"], mul_sp.inputs[0])

    mix_l3a = nt.nodes.new("ShaderNodeMixRGB")
    mix_l3a.location = (200, 320)
    nt.links.new(mul_sp.outputs["Value"], mix_l3a.inputs["Fac"])
    nt.links.new(mix_l12.outputs["Color"], mix_l3a.inputs["Color1"])
    nt.links.new(hsv_sp.outputs["Color"], mix_l3a.inputs["Color2"])

    cr_so = nt.nodes.new("ShaderNodeValToRGB")
    cr_so.location = (-520, -820)
    cr_so.color_ramp.elements[0].position = max(0.28, soil_thresh - 0.03)
    cr_so.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cr_so.color_ramp.elements[1].position = min(0.88, soil_thresh + 0.10)
    cr_so.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(mix_mask.outputs["Color"], cr_so.inputs["Fac"])

    mix_col = nt.nodes.new("ShaderNodeMixRGB")
    mix_col.location = (480, 300)
    nt.links.new(cr_so.outputs["Color"], mix_col.inputs["Fac"])
    nt.links.new(mix_l3a.outputs["Color"], mix_col.inputs["Color1"])
    nt.links.new(hsv_so.outputs["Color"], mix_col.inputs["Color2"])

    # Variación meso-escala de densidad de macollas (evita aspecto liso tras denoiser OIDN)
    ns_clump = nt.nodes.new("ShaderNodeTexNoise")
    ns_clump.location = (200, 620)
    ns_clump.inputs["Scale"].default_value = 0.14
    ns_clump.inputs["Detail"].default_value = 8.0
    ns_clump.inputs["Roughness"].default_value = 0.75
    nt.links.new(geom.outputs["Position"], ns_clump.inputs["Vector"])

    cr_clump = nt.nodes.new("ShaderNodeValToRGB")
    cr_clump.location = (460, 620)
    cr_clump.color_ramp.elements[0].position = 0.34
    cr_clump.color_ramp.elements[0].color = (0.58, 0.56, 0.48, 1.0)
    cr_clump.color_ramp.elements[1].position = 0.66
    cr_clump.color_ramp.elements[1].color = (1.12, 1.08, 0.96, 1.0)
    nt.links.new(ns_clump.outputs["Fac"], cr_clump.inputs["Fac"])

    mix_clump = nt.nodes.new("ShaderNodeMixRGB")
    mix_clump.location = (800, 300)
    mix_clump.blend_type = "MULTIPLY"
    mix_clump.inputs["Fac"].default_value = 0.42
    nt.links.new(mix_col.outputs["Color"], mix_clump.inputs["Color1"])
    nt.links.new(cr_clump.outputs["Color"], mix_clump.inputs["Color2"])
    nt.links.new(mix_clump.outputs["Color"], bsdf.inputs["Base Color"])

    # Capa 4: Roughness mate y relieve físico (NormalMap + meso/micro-Bump)
    ga_rgh = _tex(grass["rough"], "Non-Color", mp_ga, -1080, -1120)
    so_rgh = _tex(soil["rough"], "Non-Color", mp_so, -1080, -1360)
    mix_r = nt.nodes.new("ShaderNodeMixRGB")
    mix_r.location = (220, -1160)
    nt.links.new(cr_so.outputs["Color"], mix_r.inputs["Fac"])
    nt.links.new(ga_rgh.outputs["Color"], mix_r.inputs["Color1"])
    nt.links.new(so_rgh.outputs["Color"], mix_r.inputs["Color2"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.location = (560, -1160)
    mr_r.clamp = True
    mr_r.inputs["To Min"].default_value = 0.80
    mr_r.inputs["To Max"].default_value = 0.96
    nt.links.new(mix_r.outputs["Color"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    ga_nor = _tex(grass["normal"], "Non-Color", mp_ga, -1080, -1620)
    so_nor = _tex(soil["normal"], "Non-Color", mp_so, -1080, -1860)
    mix_n = nt.nodes.new("ShaderNodeMixRGB")
    mix_n.location = (220, -1680)
    nt.links.new(cr_so.outputs["Color"], mix_n.inputs["Fac"])
    nt.links.new(ga_nor.outputs["Color"], mix_n.inputs["Color1"])
    nt.links.new(so_nor.outputs["Color"], mix_n.inputs["Color2"])

    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.location = (520, -1680)
    nm.inputs["Strength"].default_value = 1.25
    nt.links.new(mix_n.outputs["Color"], nm.inputs["Color"])

    ns_micro = nt.nodes.new("ShaderNodeTexNoise")
    ns_micro.location = (220, -1960)
    ns_micro.inputs["Scale"].default_value = 12.0
    ns_micro.inputs["Detail"].default_value = 8.0
    ns_micro.inputs["Roughness"].default_value = 0.72
    nt.links.new(geom.outputs["Position"], ns_micro.inputs["Vector"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (820, -1680)
    bmp.inputs["Strength"].default_value = 0.30
    bmp.inputs["Distance"].default_value = 0.04
    nt.links.new(ns_micro.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(nm.outputs["Normal"], bmp.inputs["Normal"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    print(f"[GRASS PBR 2K] {name} reconstruido en World Space (soil_thresh={soil_thresh}, dry_fac={dry_fac})")
    return mat


def _harmonize_grass_bermuda_ramp() -> bool:
    """Eleva la rampa oscura de grass_bermuda_01 a grama tropical soleada coherente con M3_Grama_Silvestre."""
    mat = bpy.data.materials.get("grass_bermuda_01")
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    updated = False
    for n in mat.node_tree.nodes:
        if n.type == "VALTORGB" and len(n.color_ramp.elements) >= 2:
            e0 = n.color_ramp.elements[0]
            e1 = n.color_ramp.elements[1]
            if e0.color[0] < 0.20 and e0.color[1] < 0.20:
                e0.position = 0.0
                e0.color = (0.085, 0.105, 0.038, 1.0)
                e1.position = 1.0
                e1.color = (0.210, 0.230, 0.092, 1.0)
                updated = True
    if updated:
        print("[GRASS PBR 2K] grass_bermuda_01 armonizado a tonos tropicales soleados")
    return updated


def _fix_m4_edif_black_roofs() -> tuple[int, int]:
    """
    Corrige en memoria los techos negros de M4_Edif_*:
    1) Materiales UV/FLAT -> Object/BOX + Mix blanco luminoso.
    2) Geometría coplanar Z-fighting: eleva +0.04 m las caras superiores de
       techo (`Mat_M4_Edif_Techo_*`) que coinciden al mismo Z con muros
       (`Mat_M4_Edif_Muro_Concreto`) en los 9 edificios afectados.
    """
    fixed = 0
    for mn in ("Mat_M4_Edif_Techo_Losa_Blanca", "Mat_M4_Edif_Muro_Concreto", "Mat_M4_Edif_Zocalo_Oscuro"):
        m = bpy.data.materials.get(mn)
        if m is None or not m.use_nodes:
            continue
        nt = m.node_tree
        tc = next((n for n in nt.nodes if n.type == "TEX_COORD"), None)
        mp = next((n for n in nt.nodes if n.type == "MAPPING"), None)
        if tc is not None and mp is not None:
            for lk in list(nt.links):
                if lk.from_node == tc and lk.to_node == mp and lk.from_socket.name == "UV":
                    nt.links.remove(lk)
                    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
                    fixed += 1
        for n in nt.nodes:
            if n.type == "TEX_IMAGE":
                n.projection = "BOX"
                n.projection_blend = 0.25
                if n.image and n.image.name.lower().endswith(("_color.jpg", "_diff.jpg", "_diff.png")):
                    n.image.colorspace_settings.name = "sRGB"
        # Asegurar techo blanco luminoso real (sin Mix multiplicativo oscuro)
        if mn == "Mat_M4_Edif_Techo_Losa_Blanca":
            for n in nt.nodes:
                if n.type == "MIX" and n.data_type == "RGBA":
                    n.inputs[0].default_value = 0.45
                    n.inputs[7].default_value = (0.86, 0.85, 0.82, 1.0)
                    fixed += 1
                elif n.type == "MIX_RGB":
                    n.inputs["Fac"].default_value = 0.45
                    n.inputs["Color2"].default_value = (0.86, 0.85, 0.82, 1.0)
                    fixed += 1

    # Geometría Z-fighting: levantar f17 (+0.04 m) cuando coincide con tope de muro
    lifted_buildings = 0
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.name.startswith("M4_Edif_") or not o.data:
            continue
        mw = o.matrix_world
        rot3 = mw.to_3x3()
        slots = [ms.material.name if ms.material else "" for ms in o.material_slots]
        wall_top_zs: list[float] = []
        wall_verts: set[int] = set()
        for p in o.data.polygons:
            mn = slots[p.material_index] if p.material_index < len(slots) else ""
            if mn == "Mat_M4_Edif_Muro_Concreto":
                wall_verts.update(p.vertices)
                wn = (rot3 @ p.normal).normalized()
                if wn.z > 0.9 and p.area > 5.0:
                    wall_top_zs.append((mw @ p.center).z)
        if not wall_top_zs:
            continue
        lift_verts: set[int] = set()
        for p in o.data.polygons:
            mn = slots[p.material_index] if p.material_index < len(slots) else ""
            if not mn.startswith("Mat_M4_Edif_Techo_"):
                continue
            wn = (rot3 @ p.normal).normalized()
            if wn.z > 0.9 and p.area > 5.0:
                wc_z = (mw @ p.center).z
                if any(abs(wc_z - wz) < 0.008 for wz in wall_top_zs):
                    if not (set(p.vertices) & wall_verts):
                        lift_verts.update(p.vertices)
        if lift_verts:
            dz_local = 0.04 / max(abs(o.scale.z), 1e-3)
            for vi in lift_verts:
                o.data.vertices[vi].co.z += dz_local
            o.data.update()
            lifted_buildings += 1
            print(f"[FIX Z-FIGHT] {o.name}: +{dz_local:.3f}m en {len(lift_verts)} verts de losa de techo")

    return fixed, lifted_buildings


def _open_hanagares1_sides() -> dict[str, int]:
    """
    Abre `HANAGARES_1` de lado y lado (SOLO en memoria durante INT_B; no toca M4):
    - Elimina muros de cierre/división (`PARED_C_1`, `PARED_1` y tabique central `mat01`
      de Fila 2 con `Z <= 5.25`) manteniendo intactas todas las columnas, cerchas altas,
      techos arqueados, losas de piso y el anexo sur `BUILDINGS0117_S` (`V < 115`).
    - Elimina cajas azules de oficina (`M4_H1_Oficina_Azul` / `M4_H1_Oficina_Vidrio`)
      que tapaban la vista a través de Fila 1/2 y sus carteles interiores flotantes
      `M4_H1_InnerSign_R2_SSE_B1..B4`. Conserva `Fascia_Blanca` y `LED_HighBay`.
    """
    ang = math.radians(-12.80)
    h1_u = Vector((math.cos(ang), math.sin(ang), 0.0))
    h1_v = Vector((-math.sin(ang), math.cos(ang), 0.0))

    wall_faces_del = 0
    h1 = bpy.data.objects.get("HANAGARES_1")
    if h1 is not None and h1.type == "MESH" and h1.data:
        mw = h1.matrix_world
        slots = [m.name if m else "" for m in h1.data.materials]
        bm = bmesh.new()
        bm.from_mesh(h1.data)
        to_del = []
        for f in bm.faces:
            mn = slots[f.material_index] if f.material_index < len(slots) else ""
            if mn not in ("HANAGARES_1_mat08_PARED_C_1", "HANAGARES_1_mat06_PARED_1", "HANAGARES_1_mat01"):
                continue
            wpts = [mw @ v.co for v in f.verts]
            vs = [w.dot(h1_v) for w in wpts]
            if min(vs) < 115.0:
                continue
            if mn in ("HANAGARES_1_mat08_PARED_C_1", "HANAGARES_1_mat06_PARED_1"):
                to_del.append(f)
            else:
                # HANAGARES_1_mat01: quitar solo muro central espina Fila 2 (sin tocar techo Z>=5.5 ni losa Z<=0.15)
                us = [w.dot(h1_u) for w in wpts]
                zs = [w.z for w in wpts]
                vc = sum(vs) / len(vs)
                span = max(max(us) - min(us), max(vs) - min(vs))
                if max(zs) <= 5.25 and (span > 2.5 or (230.0 <= vc <= 233.5 and max(zs) > 0.25)):
                    # Evitar borrar losa horizontal pura del piso (Z <= 0.15)
                    if max(zs) > 0.20:
                        to_del.append(f)
        if to_del:
            wall_faces_del = len(to_del)
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
            loose_v = [v for v in bm.verts if not v.link_faces]
            if loose_v:
                bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
            bm.to_mesh(h1.data)
            h1.data.update()
        bm.free()

    office_faces_del = 0
    off_obj = bpy.data.objects.get("M4_H1_Offices_And_LEDs")
    if off_obj is not None and off_obj.type == "MESH" and off_obj.data:
        slots = [m.name if m else "" for m in off_obj.data.materials]
        bm = bmesh.new()
        bm.from_mesh(off_obj.data)
        to_del = [
            f for f in bm.faces
            if (slots[f.material_index] if f.material_index < len(slots) else "") in ("M4_H1_Oficina_Azul", "M4_H1_Oficina_Vidrio")
        ]
        if to_del:
            office_faces_del = len(to_del)
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
            loose_v = [v for v in bm.verts if not v.link_faces]
            if loose_v:
                bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
            bm.to_mesh(off_obj.data)
            off_obj.data.update()
        bm.free()

    inner_signs_del = 0
    for sname in (
        "M4_H1_InnerSign_R2_SSE_B1",
        "M4_H1_InnerSign_R2_SSE_B2",
        "M4_H1_InnerSign_R2_SSE_B3",
        "M4_H1_InnerSign_R2_SSE_B4",
    ):
        so = bpy.data.objects.get(sname)
        if so is not None:
            for c in list(so.users_collection):
                c.objects.unlink(so)
            bpy.data.objects.remove(so, do_unlink=True)
            inner_signs_del += 1

    print(
        f"[H1 OPEN] wall_faces_del={wall_faces_del}, "
        f"office_faces_del={office_faces_del}, inner_signs_del={inner_signs_del}"
    )
    return {
        "wall_faces_del": wall_faces_del,
        "office_faces_del": office_faces_del,
        "inner_signs_del": inner_signs_del,
    }


def _upgrade_foodkart_corrugated() -> int:
    """Mejora Roughness/Normal de contenedores FoodKart con CorrugatedSteel005 2K manteniendo color de marca."""
    files = _acg_files("CorrugatedSteel005")
    if "normal" not in files or "rough" not in files:
        return 0
    upgraded = 0
    for m in bpy.data.materials:
        if not m.name.startswith("M3_FK_Cont_") or not m.use_nodes:
            continue
        nt = m.node_tree
        bsdf = get_bsdf(m)
        if bsdf is None:
            continue
        # Localizar Mapping existente o crear uno nuevo
        tc = next((n for n in nt.nodes if n.type == "TEX_COORD"), None)
        if tc is None:
            tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = next((n for n in nt.nodes if n.type == "MAPPING"), None)
        if mp is None:
            mp = nt.nodes.new("ShaderNodeMapping")
            nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        mp.inputs["Scale"].default_value = (0.55, 0.55, 0.55)
        for n in nt.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                inl = n.image.name.lower()
                if "rough" in inl:
                    n.image = _load_img(files["rough"], "Non-Color")
                    n.projection = "BOX"
                    n.projection_blend = 0.20
                elif "nor" in inl:
                    n.image = _load_img(files["normal"], "Non-Color")
                    n.projection = "BOX"
                    n.projection_blend = 0.20
        bsdf.inputs["Metallic"].default_value = 0.35
        upgraded += 1
    return upgraded


def _upgrade_asphalt_2k() -> bool:
    """Unifica M3_Asfalto_Vial_PBR / Interseccion con Asphalt031_2K soleado y mejora M3_Hombrillo_Grava a Concrete034_2K arenoso."""
    files = _acg_files("Asphalt031")
    conc_files = _acg_files("Concrete034")
    if "color" not in files:
        return False
    upgraded = 0
    for mname in ("M3_Asfalto_Vial_PBR", "M3_Asfalto_Interseccion_PBR"):
        m = bpy.data.materials.get(mname)
        if m is None or not m.use_nodes:
            continue
        nt = m.node_tree
        bsdf = get_bsdf(m)
        for n in nt.nodes:
            if n.type == "MAPPING":
                n.inputs["Scale"].default_value = (0.22, 0.22, 0.22)
            elif n.type == "TEX_IMAGE" and n.image:
                inl = n.image.name.lower()
                if "diff" in inl or "color" in inl:
                    n.image = _load_img(files["color"], "sRGB")
                    n.projection = "BOX"
                    n.projection_blend = 0.25
                elif "rough" in inl:
                    n.image = _load_img(files["rough"], "Non-Color")
                    n.projection = "BOX"
                    n.projection_blend = 0.25
                elif "nor" in inl:
                    n.image = _load_img(files["normal"], "Non-Color")
                    n.projection = "BOX"
                    n.projection_blend = 0.25
            elif n.type == "HUE_SAT":
                n.inputs["Hue"].default_value = 0.50
                n.inputs["Saturation"].default_value = 0.70
                n.inputs["Value"].default_value = 0.68
            elif n.type == "MATH" and n.operation == "MULTIPLY_ADD":
                # Roughness real soleado [0.64, 0.90]
                n.inputs[1].default_value = 0.26
                n.inputs[2].default_value = 0.64
        # Inyectar mezcla cálida de polvo tropical modulada por ruido de mundo (una sola vez)
        if bsdf is not None and nt.nodes.get("INTB_Asphalt_DustMix") is None:
            bc_in = bsdf.inputs["Base Color"]
            if bc_in.links:
                src_sock = bc_in.links[0].from_socket
                nt.links.remove(bc_in.links[0])
                geom = nt.nodes.new("ShaderNodeNewGeometry")
                geom.name = "INTB_Asphalt_Geom"
                geom.location = (-360, 560)
                ns = nt.nodes.new("ShaderNodeTexNoise")
                ns.name = "INTB_Asphalt_DustNoise"
                ns.location = (-160, 560)
                ns.inputs["Scale"].default_value = 0.04
                ns.inputs["Detail"].default_value = 4.0
                ns.inputs["Roughness"].default_value = 0.60
                nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
                mr = nt.nodes.new("ShaderNodeMapRange")
                mr.name = "INTB_Asphalt_DustFac"
                mr.location = (40, 560)
                mr.clamp = True
                mr.inputs["From Min"].default_value = 0.25
                mr.inputs["From Max"].default_value = 0.75
                mr.inputs["To Min"].default_value = 0.10
                mr.inputs["To Max"].default_value = 0.22
                nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
                mix_d = nt.nodes.new("ShaderNodeMixRGB")
                mix_d.name = "INTB_Asphalt_DustMix"
                mix_d.location = (240, 320)
                mix_d.blend_type = "MIX"
                mix_d.inputs["Color2"].default_value = (0.45, 0.43, 0.39, 1.0)
                nt.links.new(mr.outputs["Result"], mix_d.inputs["Fac"])
                nt.links.new(src_sock, mix_d.inputs["Color1"])
                nt.links.new(mix_d.outputs["Color"], bc_in)
        upgraded += 1

    # Upgrade de M3_Hombrillo_Grava -> Concrete034_2K arenoso claro (cero borde oscuro)
    hm = bpy.data.materials.get("M3_Hombrillo_Grava")
    if hm is not None and hm.use_nodes and "color" in conc_files:
        nt = hm.node_tree
        for n in nt.nodes:
            if n.type == "MAPPING":
                n.inputs["Scale"].default_value = (0.24, 0.24, 0.24)
            elif n.type == "TEX_IMAGE" and n.image:
                inl = n.image.name.lower()
                if "diff" in inl or "color" in inl:
                    n.image = _load_img(conc_files["color"], "sRGB")
                    n.projection = "BOX"
                    n.projection_blend = 0.25
                elif "rough" in inl and "rough" in conc_files:
                    n.image = _load_img(conc_files["rough"], "Non-Color")
                    n.projection = "BOX"
                    n.projection_blend = 0.25
                elif "nor" in inl and "normal" in conc_files:
                    n.image = _load_img(conc_files["normal"], "Non-Color")
                    n.projection = "BOX"
                    n.projection_blend = 0.25
            elif n.type == "MIX_RGB" and n.blend_type == "MULTIPLY":
                if n.name == "Mix (Legacy)":
                    n.blend_type = "MIX"
                    n.inputs["Fac"].default_value = 0.45
                    n.inputs["Color2"].default_value = (0.74, 0.71, 0.65, 1.0)
            elif n.type == "HUE_SAT":
                n.inputs["Hue"].default_value = 0.50
                n.inputs["Saturation"].default_value = 0.55
                n.inputs["Value"].default_value = 0.95
            elif n.type == "MATH" and n.operation == "MULTIPLY_ADD":
                n.inputs[1].default_value = 0.16
                n.inputs[2].default_value = 0.78

    return upgraded == 2


def _import_template_collection(
    tpl_name: str,
    file_path: Path,
    decimate_ratio: float | None = None,
) -> tuple[bpy.types.Collection, tuple[float, float, float]]:
    """
    Importa un .glb/.gltf UNA sola vez dentro de una colección plantilla NO ligada
    a scene.collection, normaliza su pivote en (center_x, center_y, min_z) = (0,0,0),
    limita SUBSURF <= 1 y devuelve (col, (dim_x, dim_y, dim_z)).
    """
    if not file_path.is_file():
        raise FileNotFoundError(f"Modelo 3D faltante: {file_path}")

    existing = bpy.data.collections.get(tpl_name)
    if existing is not None:
        bpy.data.collections.remove(existing, do_unlink=True)

    scene = bpy.context.scene
    objs_before = set(bpy.data.objects)
    cols_before = set(bpy.data.collections)

    bpy.ops.import_scene.gltf(filepath=str(file_path.resolve()))
    new_objs = [o for o in bpy.data.objects if o not in objs_before]

    # Normalizar pivote (center_x, center_y, min_z) MIENTRAS siguen en el view_layer
    meshes = [o for o in new_objs if o.type == "MESH" and o.data and len(o.data.vertices) > 0]
    if decimate_ratio is not None and 0.05 <= decimate_ratio < 0.99:
        for mo in meshes:
            if len(mo.data.polygons) > 2000:
                dm = mo.modifiers.new("INTB_Dec", "DECIMATE")
                dm.ratio = decimate_ratio
                bpy.context.view_layer.objects.active = mo
                bpy.ops.object.modifier_apply(modifier=dm.name)
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    min_x, max_x = min(p.x for p in pts), max(p.x for p in pts)
    min_y, max_y = min(p.y for p in pts), max(p.y for p in pts)
    min_z, max_z = min(p.z for p in pts), max(p.z for p in pts)
    cx, cy = 0.5 * (min_x + max_x), 0.5 * (min_y + max_y)
    dim = (max_x - min_x, max_y - min_y, max_z - min_z)

    roots = [o for o in new_objs if o.parent is None]
    for r in roots:
        r.matrix_world = Matrix.Translation((-cx, -cy, -min_z)) @ r.matrix_world
    bpy.context.view_layer.update()

    tpl_col = bpy.data.collections.new(tpl_name)
    # NO vincular tpl_col a scene.collection (cero leaks)

    for o in new_objs:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        tpl_col.objects.link(o)
        # Higiene RAM: SUBSURF <= 1
        for mod in o.modifiers:
            if mod.type == "SUBSURF":
                mod.levels = min(mod.levels, 1)
                mod.render_levels = min(mod.render_levels, 1)
        # Asegurar colorspace correcto en Principled BSDF
        if o.type == "MESH":
            for ms in o.material_slots:
                m = ms.material
                if m and m.use_nodes:
                    for n in m.node_tree.nodes:
                        if n.type == "TEX_IMAGE" and n.image:
                            nm = n.image.name.lower()
                            if any(k in nm for k in ("_rough", "_nor", "_arm", "_orm", "_metal", "metallic", "normal", "occlusion")):
                                n.image.colorspace_settings.name = "Non-Color"

    # Eliminar cualquier subcolección vacía generada por el importador
    for c in list(bpy.data.collections):
        if c not in cols_before and c != tpl_col and len(c.objects) == 0 and len(c.children) == 0:
            bpy.data.collections.remove(c)

    # Doble seguridad: asegurar que tpl_col no esté en scene.collection
    if tpl_col.name in scene.collection.children:
        scene.collection.children.unlink(tpl_col)
    tpl_col.use_fake_user = False
    return tpl_col, dim


def _spawn_instance(
    name: str,
    tpl_col: bpy.types.Collection,
    target_col: bpy.types.Collection,
    loc: tuple[float, float, float],
    rot_z_deg: float = 0.0,
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> bpy.types.Object:
    inst = bpy.data.objects.new(name, None)
    inst.instance_type = "COLLECTION"
    inst.instance_collection = tpl_col
    inst.location = Vector(loc)
    inst.rotation_euler = Euler((0.0, 0.0, math.radians(rot_z_deg)), "XYZ")
    inst.scale = Vector(scale)
    target_col.objects.link(inst)
    return inst


def _split_shrub_templates(src_tpl: bpy.types.Collection, prefix: str = "_Tpl_INTB_PH_Shrub_") -> list[bpy.types.Collection]:
    """Divide la fila de 4 arbustos de shrub_02_2k.gltf en 4 plantillas individuales centradas en (0,0,min_z)."""
    out: list[bpy.types.Collection] = []
    meshes = sorted([o for o in src_tpl.objects if o.type == "MESH" and o.data and len(o.data.vertices) > 0], key=lambda x: x.name)
    for idx, src_o in enumerate(meshes):
        tname = f"{prefix}{chr(65 + idx)}"
        old = bpy.data.collections.get(tname)
        if old is not None:
            bpy.data.collections.remove(old, do_unlink=True)
        col = bpy.data.collections.new(tname)
        o = src_o.copy()
        o.data = src_o.data
        o.parent = None
        col.objects.link(o)
        # Centrar usando matrix_basis (sin depender de view_layer)
        mb = o.matrix_basis
        pts = [mb @ Vector(c) for c in o.bound_box]
        cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
        cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
        mz = min(p.z for p in pts)
        o.matrix_basis = Matrix.Translation((-cx, -cy, -mz)) @ mb
        col.use_fake_user = False
        out.append(col)
    # Borrar la fila completa original para que no se instancie como muro de 6.57 m
    for o in list(src_tpl.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(src_tpl)
    return out


def _make_grass_clump_template(src_tpl: bpy.types.Collection, tname: str = "_Tpl_INTB_PH_Grass_Clump") -> bpy.types.Collection:
    """Arma una macolla orgánica circular usando variantes medium/seedling/small de grass_bermuda_01_2k.gltf."""
    old = bpy.data.collections.get(tname)
    if old is not None:
        bpy.data.collections.remove(old, do_unlink=True)
    col = bpy.data.collections.new(tname)
    cands = sorted(
        [
            o for o in src_tpl.objects
            if o.type == "MESH" and any(k in o.name for k in ("medium_", "seedling_", "small_"))
        ],
        key=lambda x: x.name,
    )
    if not cands:
        cands = [o for o in src_tpl.objects if o.type == "MESH"]
    # 9 briznas distribuidas en disco orgánico (r <= 0.45 m, escala 2.4x -> ~0.35 m alto)
    offsets = [
        (0.00, 0.00, 0.0, 2.8),
        (0.24, 0.12, 42.0, 2.5),
        (-0.22, 0.18, 118.0, 2.6),
        (-0.18, -0.22, 205.0, 2.4),
        (0.26, -0.16, 290.0, 2.5),
        (0.06, 0.36, 75.0, 2.2),
        (-0.38, -0.02, 160.0, 2.3),
        (0.38, 0.04, 245.0, 2.2),
        (-0.04, -0.37, 325.0, 2.4),
    ]
    for i, (ox, oy, rdeg, sc) in enumerate(offsets):
        src_o = cands[i % len(cands)]
        o = src_o.copy()
        o.data = src_o.data
        o.parent = None
        mb = src_o.matrix_basis
        pts = [mb @ Vector(c) for c in src_o.bound_box]
        cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
        cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
        mz = min(p.z for p in pts)
        xf = Matrix.Translation((ox, oy, 0.0)) @ Matrix.Rotation(math.radians(rdeg), 4, "Z") @ Matrix.Scale(sc, 4) @ Matrix.Translation((-cx, -cy, -mz))
        o.matrix_basis = xf @ mb
        col.objects.link(o)
    for o in list(src_tpl.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(src_tpl)
    col.use_fake_user = False
    return col


def _verify_new_images_2k(imgs_before: set[str]) -> int:
    """Capa únicamente imágenes nuevas recién importadas > 2048px (NO degrada texturas M3/M4 existentes)."""
    capped = 0
    for im in bpy.data.images:
        if im.name in imgs_before:
            continue
        w, h = im.size
        if max(w, h) > 2048 and im.source == "FILE":
            ratio = 2048.0 / float(max(w, h))
            im.scale(max(1, int(w * ratio)), max(1, int(h * ratio)))
            capped += 1
    return capped


def _hollow_galpon_pretil(obj: bpy.types.Object, wall_thickness_m: float = 0.45) -> bool:
    """Reemplaza un bloque sólido de pretil por 4 muros perimetrales huecos dejando expuesto el techo corrugado."""
    if obj.type != "MESH" or not obj.data or len(obj.data.vertices) < 8:
        return False
    xs = [c[0] for c in obj.bound_box]
    ys = [c[1] for c in obj.bound_box]
    zs = [c[2] for c in obj.bound_box]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    z0, z1 = min(zs), max(zs)
    sx = max(abs(obj.scale.x), 1e-3)
    sy = max(abs(obj.scale.y), 1e-3)
    tx = min(wall_thickness_m / sx, (x1 - x0) * 0.20)
    ty = min(wall_thickness_m / sy, (y1 - y0) * 0.20)
    if tx <= 0.0 or ty <= 0.0 or (x1 - x0) <= 2.0 * tx or (y1 - y0) <= 2.0 * ty:
        return False

    bm = bmesh.new()

    def _add_box(xa: float, xb: float, ya: float, yb: float, za: float, zb: float) -> None:
        vs = [
            bm.verts.new((xa, ya, za)), bm.verts.new((xb, ya, za)),
            bm.verts.new((xb, yb, za)), bm.verts.new((xa, yb, za)),
            bm.verts.new((xa, ya, zb)), bm.verts.new((xb, ya, zb)),
            bm.verts.new((xb, yb, zb)), bm.verts.new((xa, yb, zb)),
        ]
        for f in (
            (0, 3, 2, 1), (4, 5, 6, 7),
            (0, 1, 5, 4), (2, 3, 7, 6),
            (0, 4, 7, 3), (1, 2, 6, 5),
        ):
            bm.faces.new([vs[i] for i in f])

    # Norte, Sur, Oeste, Este
    _add_box(x0, x1, y1 - ty, y1, z0, z1)
    _add_box(x0, x1, y0, y0 + ty, z0, z1)
    _add_box(x0, x0 + tx, y0 + ty, y1 - ty, z0, z1)
    _add_box(x1 - tx, x1, y0 + ty, y1 - ty, z0, z1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return True


def _keep_single_hydrant(tpl_col: bpy.types.Collection) -> None:
    """Elimina la variante gemela `_aged` de Poly Haven fire_hydrant_1k y centra el hidrante único en (0,0,min_z)."""
    for o in list(tpl_col.objects):
        if "_aged" in o.name:
            bpy.data.objects.remove(o, do_unlink=True)
    meshes = [o for o in tpl_col.objects if o.type == "MESH" and o.data and len(o.data.vertices) > 0]
    if not meshes:
        return
    pts = [o.matrix_basis @ Vector(c) for o in meshes for c in o.bound_box]
    cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
    cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
    mz = min(p.z for p in pts)
    for o in tpl_col.objects:
        if o.parent is None:
            o.matrix_basis = Matrix.Translation((-cx, -cy, -mz)) @ o.matrix_basis


def _stagger_road_z_layers() -> dict[str, Any]:
    """Separa cotas Z de hombrillos y calzadas superpuestas y recorta la cola sur de Ramal_Oeste_Retorno."""
    target_tops = {
        "M3_Av_Hombrillo_Calzada_Norte": -0.0360,
        "M3_Av_Hombrillo_Ramal_SO": -0.0380,
        "M3_Av_Hombrillo_Ramal_Terminal_NW": -0.0400,
        "M3_Av_Hombrillo_Ramal_Oeste_Retorno": -0.0420,
        "M3_Av_Hombrillo_Calzada_Sur": -0.0440,
        "M3_Av_Hombrillo_Calzada_SE_Troncal": -0.0460,
        "M3_Av_Hombrillo_Ramal_Distribuidor": -0.0480,
        "M3_Av_Interseccion_Y_SO": -0.0120,
        "M3_Av_Interseccion_TermNW_Hub": -0.0165,
        "M3_Av_Aeropuerto_Calzada_Norte": -0.0100,
        "M3_Av_Aeropuerto_Ramal_SO": -0.0115,
        "M3_Av_Aeropuerto_Ramal_Terminal_NW": -0.0135,
        "M3_Av_Aeropuerto_Ramal_Oeste_Retorno": -0.0140,
    }
    staggered = 0
    for oname, z_top in target_tops.items():
        obj = bpy.data.objects.get(oname)
        if obj is None or obj.type != "MESH" or not obj.data or len(obj.data.vertices) == 0:
            continue
        mw = obj.matrix_world
        inv = mw.inverted()
        changed = False
        for v in obj.data.vertices:
            wp = mw @ v.co
            if wp.z > -0.055:
                if abs(wp.z - z_top) > 1e-5:
                    wp.z = z_top
                    v.co = inv @ wp
                    changed = True
        if changed:
            obj.data.update()
            staggered += 1

    # Recortar cola sur de Ramal_Oeste_Retorno en diagonal para empalme suave con Calzada_Norte
    clipped: list[str] = []
    for oname in ("M3_Av_Aeropuerto_Ramal_Oeste_Retorno", "M3_Av_Hombrillo_Ramal_Oeste_Retorno"):
        obj = bpy.data.objects.get(oname)
        if obj is None or obj.type != "MESH" or not obj.data:
            continue
        mw = obj.matrix_world
        inv = mw.inverted()
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        vb = len(bm.verts)
        plane_co = inv @ Vector((126.0, -72.0, 0.0))
        plane_no = (inv.to_3x3() @ Vector((0.45, 0.89, 0.0))).normalized()
        bmesh.ops.bisect_plane(
            bm,
            geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
            plane_co=plane_co,
            plane_no=plane_no,
            clear_inner=True,
            clear_outer=False,
            dist=1e-4,
        )
        # Bajar ligeramente los vértices de la zona de empalme (Y in [-74, -52]) para evitar Z-fighting lateral
        is_road = "Aeropuerto" in oname
        for v in bm.verts:
            wp = mw @ v.co
            if wp.z > -0.055 and wp.y < -52.0:
                wp.z = -0.0148 if is_road else -0.0430
                v.co = inv @ wp
        bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=list(bm.edges))
        va = len(bm.verts)
        if va != vb:
            bm.to_mesh(obj.data)
            obj.data.update()
            clipped.append(f"{oname}:{vb}->{va}")
        bm.free()

    for bname in ("M3_Av_WRet_Borde_D_01", "M3_Av_WRet_Borde_I_01"):
        bo = bpy.data.objects.get(bname)
        if bo is None or bo.type != "MESH" or not bo.data:
            continue
        mw = bo.matrix_world
        bm = bmesh.new()
        bm.from_mesh(bo.data)
        to_del = [f for f in bm.faces if (mw @ f.calc_center_median()).y < -70.0]
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
            bm.to_mesh(bo.data)
            bo.data.update()
            clipped.append(f"{bname}:del_{len(to_del)}f")
        bm.free()

    return {"roads_z_staggered": staggered, "west_merge_clipped": clipped}


def _create_flat_ribbon(
    name: str,
    col: bpy.types.Collection,
    pts_xy: list[tuple[float, float]],
    width: float,
    z_bot: float,
    z_top: float,
    mat: bpy.types.Material,
    cast_shadow: bool = True,
) -> bpy.types.Object | None:
    if len(pts_xy) < 2:
        return None
    hw = width * 0.5
    bm = bmesh.new()
    rings: list[tuple[bmesh.types.BMVert, bmesh.types.BMVert, bmesh.types.BMVert, bmesh.types.BMVert]] = []
    n = len(pts_xy)
    for i, (x, y) in enumerate(pts_xy):
        if i == 0:
            dx, dy = pts_xy[1][0] - x, pts_xy[1][1] - y
        elif i == n - 1:
            dx, dy = x - pts_xy[i - 1][0], y - pts_xy[i - 1][1]
        else:
            dx, dy = pts_xy[i + 1][0] - pts_xy[i - 1][0], pts_xy[i + 1][1] - pts_xy[i - 1][1]
        ln = math.hypot(dx, dy)
        if ln < 1e-6:
            continue
        nx, ny = -dy / ln, dx / ln
        v_lb = bm.verts.new((x + nx * hw, y + ny * hw, z_bot))
        v_rb = bm.verts.new((x - nx * hw, y - ny * hw, z_bot))
        v_lt = bm.verts.new((x + nx * hw, y + ny * hw, z_top))
        v_rt = bm.verts.new((x - nx * hw, y - ny * hw, z_top))
        rings.append((v_lb, v_rb, v_lt, v_rt))
    for i in range(len(rings) - 1):
        a, b = rings[i], rings[i + 1]
        bm.faces.new([a[2], a[3], b[3], b[2]])  # top
        bm.faces.new([a[0], b[0], b[2], a[2]])  # left
        bm.faces.new([a[3], a[1], b[1], b[3]])  # right
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    obj.data.materials.append(mat)
    obj.visible_shadow = cast_shadow
    col.objects.link(obj)
    return obj


def _create_arrow_decal(
    name: str,
    col: bpy.types.Collection,
    center_xy: tuple[float, float],
    dir_xy: tuple[float, float],
    z_top: float,
    mat: bpy.types.Material,
    scale: float = 1.0,
) -> bpy.types.Object:
    """Flecha vial INTT/MUTCD con base dextrógira garantizando normal +Z (sin inversión)."""
    ln = max(math.hypot(dir_xy[0], dir_xy[1]), 1e-6)
    fx, fy = dir_xy[0] / ln, dir_xy[1] / ln
    # Normal IZQUIERDA (det = fx*ly - fy*lx = fx^2 + fy^2 = +1.0 -> CCW = +Z)
    lx, ly = -fy, fx

    def _p(u: float, v: float) -> tuple[float, float, float]:
        return (center_xy[0] + (u * fx + v * lx) * scale, center_xy[1] + (u * fy + v * ly) * scale, z_top)

    bm = bmesh.new()
    # Flecha vial recta INTT: 4.80 m total, asta 0.32 m, cabeza 0.96 m (vértices CCW -> +Z)
    s_verts = [bm.verts.new(_p(u, v)) for u, v in ((-2.50, -0.16), (0.55, -0.16), (0.55, 0.16), (-2.50, 0.16))]
    h_verts = [bm.verts.new(_p(u, v)) for u, v in ((0.55, -0.48), (2.30, 0.0), (0.55, 0.48))]
    bm.faces.new(s_verts)
    bm.faces.new(h_verts)
    bm.normal_update()
    for f in bm.faces:
        if f.normal.z < 0.0:
            f.normal_flip()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    assert len(me.polygons) == 2 and all(p.normal.z > 0.9 for p in me.polygons), f"Arrow {name} normal invalida: {[tuple(p.normal) for p in me.polygons]}"
    obj = bpy.data.objects.new(name, me)
    obj.data.materials.append(mat)
    obj.visible_shadow = False
    col.objects.link(obj)
    return obj


def _create_flat_quad_sheet(
    name: str,
    col: bpy.types.Collection,
    quads_xy: list[list[tuple[float, float]]],
    z_top: float,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Crea una malla plana única de franjas garantizando normal +Z y sin sombra."""
    bm = bmesh.new()
    for q in quads_xy:
        f = bm.faces.new([bm.verts.new((x, y, z_top)) for x, y in q])
        f.normal_update()
        if f.normal.z < 0.0:
            f.normal_flip()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    assert all(p.normal.z > 0.9 for p in me.polygons), f"Sheet {name} normal invalida"
    obj = bpy.data.objects.new(name, me)
    obj.data.materials.append(mat)
    obj.visible_shadow = False
    col.objects.link(obj)
    return obj


def _create_dashed_curve(
    prefix: str,
    col: bpy.types.Collection,
    pts_xy: list[tuple[float, float]],
    dash_len: float,
    gap_len: float,
    width: float,
    z_bot: float,
    z_top: float,
    mat: bpy.types.Material,
) -> int:
    """Genera trazos discontinuos uniformes a lo largo de la longitud de arco de `pts_xy`."""
    if len(pts_xy) < 2:
        return 0
    arc = [0.0]
    for i in range(1, len(pts_xy)):
        arc.append(arc[-1] + math.hypot(pts_xy[i][0] - pts_xy[i - 1][0], pts_xy[i][1] - pts_xy[i - 1][1]))
    total = arc[-1]
    if total < 0.3:
        return 0

    def _interp(s: float) -> tuple[float, float]:
        s = max(0.0, min(total, s))
        for i in range(1, len(arc)):
            if arc[i] >= s:
                seg = max(arc[i] - arc[i - 1], 1e-9)
                t = (s - arc[i - 1]) / seg
                return (
                    pts_xy[i - 1][0] + (pts_xy[i][0] - pts_xy[i - 1][0]) * t,
                    pts_xy[i - 1][1] + (pts_xy[i][1] - pts_xy[i - 1][1]) * t,
                )
        return pts_xy[-1]

    created = 0
    s_cur = 0.0
    step = dash_len + gap_len
    idx = 1
    while s_cur < total - 0.35:
        s_end = min(total, s_cur + dash_len)
        if s_end - s_cur >= 0.45:
            sub = [_interp(s_cur + (s_end - s_cur) * (k / 4.0)) for k in range(5)]
            if _create_flat_ribbon(f"{prefix}_{idx:02d}", col, sub, width, z_bot, z_top, mat, cast_shadow=False):
                created += 1
                idx += 1
        s_cur += step
    return created


def _trim_mesh_by_y(oname: str, y_lo: float, y_hi: float) -> int:
    ob = bpy.data.objects.get(oname)
    if ob is None or ob.type != "MESH" or not ob.data:
        return 0
    mw = ob.matrix_world
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    to_del = [f for f in bm.faces if y_lo <= (mw @ f.calc_center_median()).y <= y_hi]
    cnt = len(to_del)
    if cnt:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
        loose_v = [v for v in bm.verts if not v.link_faces]
        if loose_v:
            bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
        bm.to_mesh(ob.data)
        ob.data.update()
    bm.free()
    return cnt


def _trim_mesh_by_proj(
    oname: str,
    origin_xy: tuple[float, float],
    dir_xy: tuple[float, float],
    s_lo: float,
    s_hi: float,
) -> int:
    """Elimina caras cuyo centro proyectado sobre (origin_xy, dir_xy) caiga en [s_lo, s_hi]."""
    ob = bpy.data.objects.get(oname)
    if ob is None or ob.type != "MESH" or not ob.data:
        return 0
    mw = ob.matrix_world
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    to_del = []
    for f in bm.faces:
        wc = mw @ f.calc_center_median()
        s = (wc.x - origin_xy[0]) * dir_xy[0] + (wc.y - origin_xy[1]) * dir_xy[1]
        if s_lo <= s <= s_hi:
            to_del.append(f)
    cnt = len(to_del)
    if cnt:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
        loose_v = [v for v in bm.verts if not v.link_faces]
        if loose_v:
            bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
        bm.to_mesh(ob.data)
        ob.data.update()
    bm.free()
    return cnt


def _sample_stripe_y(
    oname: str,
    y_tgt: float,
    half_band: float = 3.5,
    z_min: float = -0.015,
) -> tuple[float, float, float, float] | None:
    """Devuelve (cx, cy, tx, ty) locales en y_tgt con tangente unitaria orientada hacia +Y."""
    ob = bpy.data.objects.get(oname)
    if ob is None or ob.type != "MESH" or not ob.data:
        return None
    mw = ob.matrix_world
    pts = [mw @ v.co for v in ob.data.vertices]
    band = [p for p in pts if p.z > z_min and abs(p.y - y_tgt) <= half_band]
    if len(band) < 2:
        return None
    lo = [p for p in band if p.y <= y_tgt]
    hi = [p for p in band if p.y >= y_tgt]
    cx = sum(p.x for p in band) / len(band)
    cy = sum(p.y for p in band) / len(band)
    if lo and hi:
        p0x = sum(p.x for p in lo) / len(lo)
        p0y = sum(p.y for p in lo) / len(lo)
        p1x = sum(p.x for p in hi) / len(hi)
        p1y = sum(p.y for p in hi) / len(hi)
        dx, dy = p1x - p0x, p1y - p0y
    else:
        p_lo = min(band, key=lambda p: p.y)
        p_hi = max(band, key=lambda p: p.y)
        dx, dy = p_hi.x - p_lo.x, p_hi.y - p_lo.y
    ln = math.hypot(dx, dy)
    if ln < 1e-4:
        return (cx, cy, 0.0, 1.0)
    tx, ty = dx / ln, dy / ln
    if ty < 0.0:
        tx, ty = -tx, -ty
    return (cx, cy, tx, ty)


def _endpoint_with_tangent(
    oname: str,
    pick_max_y: bool,
    span_y: float = 7.0,
    z_min: float = -0.015,
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Devuelve (end_xy, unit_tangent_xy) medidos únicamente en los últimos `span_y` metros (+Y)."""
    ob = bpy.data.objects.get(oname)
    if ob is None or ob.type != "MESH" or not ob.data:
        return None
    mw = ob.matrix_world
    pts = [mw @ v.co for v in ob.data.vertices if (mw @ v.co).z > z_min]
    if len(pts) < 2:
        return None
    ext_y = max(p.y for p in pts) if pick_max_y else min(p.y for p in pts)
    end_band = [p for p in pts if abs(p.y - ext_y) <= 0.65]
    if not end_band:
        end_band = [max(pts, key=lambda p: p.y) if pick_max_y else min(pts, key=lambda p: p.y)]
    ex = sum(p.x for p in end_band) / len(end_band)
    ey = sum(p.y for p in end_band) / len(end_band)

    if pick_max_y:
        inner = [p for p in pts if (ext_y - span_y) <= p.y <= (ext_y - 1.5)]
    else:
        inner = [p for p in pts if (ext_y + 1.5) <= p.y <= (ext_y + span_y)]
    if not inner:
        inner = [p for p in pts if abs(p.y - ext_y) <= span_y]
    ix = sum(p.x for p in inner) / len(inner)
    iy = sum(p.y for p in inner) / len(inner)

    dx, dy = (ex - ix, ey - iy) if pick_max_y else (ix - ex, iy - ey)
    ln = math.hypot(dx, dy)
    if ln < 1e-4:
        return ((ex, ey), (0.0, 1.0))
    tx, ty = dx / ln, dy / ln
    if ty < 0.0:
        tx, ty = -tx, -ty
    return ((ex, ey), (tx, ty))


def _endpoint_with_tangent_x(
    oname: str,
    pick_max_x: bool,
    span_x: float = 8.0,
    z_min: float = -0.015,
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Devuelve (end_xy, unit_tangent_xy) medidos en X (+X) para ramales E-O como RNW."""
    ob = bpy.data.objects.get(oname)
    if ob is None or ob.type != "MESH" or not ob.data:
        return None
    mw = ob.matrix_world
    pts = [mw @ v.co for v in ob.data.vertices if (mw @ v.co).z > z_min]
    if len(pts) < 2:
        return None
    ext_x = max(p.x for p in pts) if pick_max_x else min(p.x for p in pts)
    end_band = [p for p in pts if abs(p.x - ext_x) <= 0.65]
    if not end_band:
        end_band = [max(pts, key=lambda p: p.x) if pick_max_x else min(pts, key=lambda p: p.x)]
    ex = sum(p.x for p in end_band) / len(end_band)
    ey = sum(p.y for p in end_band) / len(end_band)

    if pick_max_x:
        inner = [p for p in pts if (ext_x - span_x) <= p.x <= (ext_x - 1.5)]
    else:
        inner = [p for p in pts if (ext_x + 1.5) <= p.x <= (ext_x + span_x)]
    if not inner:
        inner = [p for p in pts if abs(p.x - ext_x) <= span_x]
    ix = sum(p.x for p in inner) / len(inner)
    iy = sum(p.y for p in inner) / len(inner)

    dx, dy = (ex - ix, ey - iy) if pick_max_x else (ix - ex, iy - ey)
    ln = math.hypot(dx, dy)
    if ln < 1e-4:
        return ((ex, ey), (1.0, 0.0))
    tx, ty = dx / ln, dy / ln
    if tx < 0.0:
        tx, ty = -tx, -ty
    return ((ex, ey), (tx, ty))


def _hermite_curve(
    p0: tuple[float, float],
    t0: tuple[float, float],
    p1: tuple[float, float],
    t1: tuple[float, float],
    steps: int = 16,
    handle_frac: float = 0.36,
) -> list[tuple[float, float]]:
    """Curva cúbica de Hermite C1 suave entre (p0, t0) y (p1, t1)."""
    dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    hlen = dist * handle_frac
    m0x, m0y = t0[0] * hlen, t0[1] * hlen
    m1x, m1y = t1[0] * hlen, t1[1] * hlen
    out: list[tuple[float, float]] = []
    for k in range(steps + 1):
        s = k / float(steps)
        s2 = s * s
        s3 = s2 * s
        h00 = 2.0 * s3 - 3.0 * s2 + 1.0
        h10 = s3 - 2.0 * s2 + s
        h01 = -2.0 * s3 + 3.0 * s2
        h11 = s3 - s2
        out.append((
            h00 * p0[0] + h10 * m0x + h01 * p1[0] + h11 * m1x,
            h00 * p0[1] + h10 * m0y + h01 * p1[1] + h11 * m1y,
        ))
    return out


def _offset_polyline(pts: list[tuple[float, float]], off: float) -> list[tuple[float, float]]:
    """Desplaza una polilínea `off` metros hacia la derecha según la normal local."""
    out: list[tuple[float, float]] = []
    n = len(pts)
    for i, (x, y) in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - x, pts[1][1] - y
        elif i == n - 1:
            dx, dy = x - pts[i - 1][0], y - pts[i - 1][1]
        else:
            dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        ln = max(math.hypot(dx, dy), 1e-6)
        rx, ry = dy / ln, -dx / ln
        out.append((x + rx * off, y + ry * off))
    return out


def _upgrade_road_paint_materials() -> dict[str, int]:
    """Reconstruye M3_Pintura_Blanca y Amarilla en World Space termoplástico real y quita sombras."""
    specs = {
        "M3_Pintura_Blanca": ((0.66, 0.65, 0.61, 1.0), (0.86, 0.85, 0.82, 1.0), 0.72, 0.22),
        "M3_Pintura_Amarilla": ((0.66, 0.42, 0.025, 1.0), (0.88, 0.58, 0.03, 1.0), 0.70, 0.24),
    }
    mats_upd = 0
    for mn, (c_lo, c_hi, rgh, spec_v) in specs.items():
        mat = bpy.data.materials.get(mn)
        if mat is None:
            continue
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out_n = nt.nodes.new("ShaderNodeOutputMaterial")
        out_n.location = (620, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (320, 0)
        bsdf.inputs["Roughness"].default_value = rgh
        bsdf.inputs["Specular"].default_value = spec_v
        nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.location = (-740, 0)

        n_mac = nt.nodes.new("ShaderNodeTexNoise")
        n_mac.location = (-480, 180)
        n_mac.inputs["Scale"].default_value = 0.18
        n_mac.inputs["Detail"].default_value = 5.0
        n_mac.inputs["Roughness"].default_value = 0.60
        nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

        n_fine = nt.nodes.new("ShaderNodeTexNoise")
        n_fine.location = (-480, -140)
        n_fine.inputs["Scale"].default_value = 6.5
        n_fine.inputs["Detail"].default_value = 4.0
        n_fine.inputs["Roughness"].default_value = 0.65
        nt.links.new(geom.outputs["Position"], n_fine.inputs["Vector"])

        mix_n = nt.nodes.new("ShaderNodeMixRGB")
        mix_n.location = (-220, 140)
        mix_n.blend_type = "MIX"
        mix_n.inputs["Fac"].default_value = 0.35
        nt.links.new(n_mac.outputs["Fac"], mix_n.inputs["Color1"])
        nt.links.new(n_fine.outputs["Fac"], mix_n.inputs["Color2"])

        cr = nt.nodes.new("ShaderNodeValToRGB")
        cr.location = (20, 180)
        cr.color_ramp.elements[0].position = 0.25
        cr.color_ramp.elements[0].color = c_lo
        cr.color_ramp.elements[1].position = 0.72
        cr.color_ramp.elements[1].color = c_hi
        nt.links.new(mix_n.outputs["Color"], cr.inputs["Fac"])
        nt.links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])

        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.location = (60, -160)
        bmp.inputs["Strength"].default_value = 0.10
        bmp.inputs["Distance"].default_value = 0.005
        nt.links.new(n_fine.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
        mats_upd += 1

    # Quitar sombras proyectadas a TODA la demarcación vial plana
    paint_set = {"M3_Pintura_Blanca", "M3_Pintura_Amarilla"}
    shadow_off = 0
    for ob in bpy.data.objects:
        if ob.type != "MESH" or not ob.data or ob.hide_render:
            continue
        if not ob.name.startswith(("M3_Av_", "INTB_")):
            continue
        mnames = {m.name for m in ob.data.materials if m}
        if mnames and mnames.issubset(paint_set):
            if ob.visible_shadow:
                ob.visible_shadow = False
                shadow_off += 1
    print(f"[ROAD PAINT OK] mats_upgraded={mats_upd}, shadow_disabled_objs={shadow_off}")
    return {"mats_upgraded": mats_upd, "shadow_disabled_objs": shadow_off}


def _polish_y_intersection_markings(real_col: bpy.types.Collection) -> tuple[dict[str, Any], set[bpy.types.Object]]:
    """Reconstruye de forma profesional (norma INTT) toda la demarcación de la intersección Y."""
    mat_yel = bpy.data.materials.get("M3_Pintura_Amarilla")
    mat_wht = bpy.data.materials.get("M3_Pintura_Blanca")
    mat_curb = bpy.data.materials.get("M3_Concreto_Claro")
    if mat_yel is None or mat_wht is None:
        return {"y_inter_polished": False}, set()

    # 1) Eliminar los 2 muñones amarillos duplicados sobre la cebra
    removed_stubs = 0
    removed_stub_objs: set[bpy.types.Object] = set()
    for nm in ("M3_Av_RSO_DA_2_1", "M3_Av_RSO_DA_2_2"):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            removed_stub_objs.add(ob)
            for c in list(ob.users_collection):
                c.objects.unlink(ob)
            bpy.data.objects.remove(ob, do_unlink=True)
            removed_stubs += 1

    def _wpts(oname: str) -> list[Vector]:
        ob = bpy.data.objects.get(oname)
        if ob is None or ob.type != "MESH" or not ob.data:
            return []
        mw = ob.matrix_world
        return [mw @ v.co for v in ob.data.vertices]

    # 2) Elevar cebra y línea de pare del estacionamiento por encima de M3_Estacionamiento_Losa (Z=0.0)
    park_lifted = 0
    for pn in ("M3_Av_Cebra_Acceso", "M3_Av_Acceso_Linea_Pare"):
        po = bpy.data.objects.get(pn)
        if po is not None and po.type == "MESH" and po.data:
            mw = po.matrix_world
            inv = mw.inverted()
            for v in po.data.vertices:
                wp = mw @ v.co
                if wp.z > -0.02:
                    wp.z = 0.0042
                    v.co = inv @ wp
            po.visible_shadow = False
            po.data.update()
            park_lifted += 1

    # 3) Reconstruir cebra principal perpendicular (8 franjas) y ocultar cebra/pare torcidas originales
    old_cb_pts = [p for p in _wpts("M3_Av_Cebra_AvAerop") if p.z > -0.005]
    if old_cb_pts:
        c_cb = (
            sum(p.x for p in old_cb_pts) / len(old_cb_pts),
            sum(p.y for p in old_cb_pts) / len(old_cb_pts),
        )
    else:
        c_cb = (311.97, 212.20)

    for old_nm in ("M3_Av_Cebra_AvAerop", "M3_Av_Linea_Pare_AvAerop"):
        oo = bpy.data.objects.get(old_nm)
        if oo is not None:
            oo.hide_render = True
            oo.hide_viewport = True

    da4_s = _sample_stripe_y("M3_Av_Norte_DA_4_1", 220.5, half_band=4.2, z_min=-0.015)
    t_cb = (da4_s[2], da4_s[3]) if da4_s else (0.44, 0.898)
    tl = max(math.hypot(t_cb[0], t_cb[1]), 1e-6)
    t_cb = (t_cb[0] / tl, t_cb[1] / tl)
    r_cb = (t_cb[1], -t_cb[0])  # derecha (E-SE)

    bi4 = _sample_stripe_y("M3_Av_Norte_Borde_I_04", 217.0, half_band=3.5, z_min=-0.015)
    bd3 = _sample_stripe_y("M3_Av_Norte_Borde_D_03", 215.5, half_band=3.5, z_min=-0.015)
    s_left = ((bi4[0] - c_cb[0]) * r_cb[0] + (bi4[1] - c_cb[1]) * r_cb[1]) if bi4 else -4.35
    s_right = ((bd3[0] - c_cb[0]) * r_cb[0] + (bd3[1] - c_cb[1]) * r_cb[1]) if bd3 else 4.35
    if s_right - s_left < 6.5:
        s_left, s_right = -4.35, 4.35
    s_mid = 0.5 * (s_left + s_right)
    c_true = (c_cb[0] + r_cb[0] * s_mid, c_cb[1] + r_cb[1] * s_mid)
    w_cb = s_right - s_left
    hw_cb = w_cb * 0.5

    # 8 franjas estrictamente perpendiculares (0.52 m × 3.20 m)
    created = 0
    z_bot, z_top = -0.0090, -0.0018
    zebra_quads: list[list[tuple[float, float]]] = []
    n_bars = 8
    span_l = -hw_cb + 0.55
    span_r = hw_cb - 0.55
    bw_h = 0.26
    bl_h = 1.60
    for k in range(n_bars):
        u_lat = span_l + (span_r - span_l) * (k / float(n_bars - 1))
        bx = c_true[0] + r_cb[0] * u_lat
        by = c_true[1] + r_cb[1] * u_lat
        zebra_quads.append([
            (bx - r_cb[0] * bw_h - t_cb[0] * bl_h, by - r_cb[1] * bw_h - t_cb[1] * bl_h),
            (bx + r_cb[0] * bw_h - t_cb[0] * bl_h, by + r_cb[1] * bw_h - t_cb[1] * bl_h),
            (bx + r_cb[0] * bw_h + t_cb[0] * bl_h, by + r_cb[1] * bw_h + t_cb[1] * bl_h),
            (bx - r_cb[0] * bw_h + t_cb[0] * bl_h, by - r_cb[1] * bw_h + t_cb[1] * bl_h),
        ])
    _create_flat_quad_sheet("INTB_YInter_Cebra_Clean", real_col, zebra_quads, -0.0014, mat_wht)
    created += 1

    # Recortar DA_4, Borde_I_04 y Borde_D_03 dentro de la banda de la cebra (±2.10 m)
    trimmed_cb = 0
    for nm in ("M3_Av_Norte_DA_4_1", "M3_Av_Norte_DA_4_2", "M3_Av_Norte_Borde_I_04", "M3_Av_Norte_Borde_D_03"):
        trimmed_cb += _trim_mesh_by_proj(nm, c_true, t_cb, -2.10, 2.10)

    # Puentes cortos si DA_4 arranca muy al norte del borde de cebra
    for idx_d, (dnm, off_d) in enumerate((("M3_Av_Norte_DA_4_1", 0.14), ("M3_Av_Norte_DA_4_2", -0.14)), start=1):
        de = _endpoint_with_tangent(dnm, False, span_y=7.0, z_min=-0.015)
        if de:
            p_tgt = (c_true[0] + t_cb[0] * 2.12 + r_cb[0] * off_d, c_true[1] + t_cb[1] * 2.12 + r_cb[1] * off_d)
            d_gap = math.hypot(de[0][0] - p_tgt[0], de[0][1] - p_tgt[1])
            if 0.35 < d_gap < 8.0:
                if _create_flat_ribbon(f"INTB_YInter_DA4_Bridge_{idx_d}", real_col, [p_tgt, de[0]], 0.12, z_bot, -0.0020, mat_yel, cast_shadow=False):
                    created += 1

    # 2 barras de detención paralelas de medio carril (carril norte y carril sur, 0.45 m)
    nb_c = (c_true[0] - t_cb[0] * 3.15, c_true[1] - t_cb[1] * 3.15)
    nb0 = (nb_c[0] + r_cb[0] * 0.22, nb_c[1] + r_cb[1] * 0.22)
    nb1 = (nb_c[0] + r_cb[0] * (hw_cb - 0.08), nb_c[1] + r_cb[1] * (hw_cb - 0.08))
    if _create_flat_ribbon("INTB_YInter_StopBar_NB", real_col, [nb0, nb1], 0.45, z_bot, -0.0015, mat_wht, cast_shadow=False):
        created += 1

    sb_c = (c_true[0] + t_cb[0] * 3.15, c_true[1] + t_cb[1] * 3.15)
    sb0 = (sb_c[0] - r_cb[0] * (hw_cb - 0.08), sb_c[1] - r_cb[1] * (hw_cb - 0.08))
    sb1 = (sb_c[0] - r_cb[0] * 0.22, sb_c[1] - r_cb[1] * 0.22)
    if _create_flat_ribbon("INTB_YInter_StopBar_SB", real_col, [sb0, sb1], 0.45, z_bot, -0.0015, mat_wht, cast_shadow=False):
        created += 1

    # 4) Brocal este sin escalón (0.28 m exactos) + borde blanco este hasta sur de la cebra
    br0 = _endpoint_with_tangent("M3_Av_RSO_Brocal_D_01", True, span_y=7.0, z_min=-0.20)
    br1 = _endpoint_with_tangent("M3_Av_Norte_Brocal_D_03", False, span_y=7.0, z_min=-0.20)
    if br0 and br1 and mat_curb is not None:
        b_dist = math.hypot(br1[0][0] - br0[0][0], br1[0][1] - br0[0][1])
        if 0.4 < b_dist < 18.0:
            brocal_pts = _hermite_curve(br0[0], br0[1], br1[0], br1[1], steps=12, handle_frac=0.36)
            if _create_flat_ribbon("INTB_YInter_Brocal_E_Close", real_col, brocal_pts, 0.28, -0.160, 0.160, mat_curb, cast_shadow=True):
                created += 1

    ed0 = _endpoint_with_tangent("M3_Av_RSO_Borde_D_01", True, span_y=7.0, z_min=-0.015)
    p_ed_cb = (c_true[0] - t_cb[0] * 2.05 + r_cb[0] * hw_cb, c_true[1] - t_cb[1] * 2.05 + r_cb[1] * hw_cb)
    if ed0:
        edge_pts = _hermite_curve(ed0[0], ed0[1], p_ed_cb, t_cb, steps=12, handle_frac=0.36)
        if _create_flat_ribbon("INTB_YInter_Edge_E_Close", real_col, edge_pts, 0.16, z_bot, z_top, mat_wht, cast_shadow=False):
            created += 1

    # 5) Guía amarilla discontinua curva en la intersección (NO doble línea sólida prohibida)
    d3a = _endpoint_with_tangent("M3_Av_Norte_DA_3_1", True, span_y=7.0, z_min=-0.015)
    d3b = _endpoint_with_tangent("M3_Av_Norte_DA_3_2", True, span_y=7.0, z_min=-0.015)
    if d3a and d3b:
        p0 = (0.5 * (d3a[0][0] + d3b[0][0]), 0.5 * (d3a[0][1] + d3b[0][1]))
        t0x = 0.5 * (d3a[1][0] + d3b[1][0])
        t0y = 0.5 * (d3a[1][1] + d3b[1][1])
        l0 = max(math.hypot(t0x, t0y), 1e-6)
        t0 = (t0x / l0, t0y / l0)
        p1 = (c_true[0] - t_cb[0] * 3.70, c_true[1] - t_cb[1] * 3.70)
        guide_curve = _hermite_curve(p0, t0, p1, t_cb, steps=24, handle_frac=0.38)
        created += _create_dashed_curve(
            "INTB_YInter_Guide_Dash", real_col, guide_curve,
            dash_len=1.80, gap_len=2.10, width=0.16,
            z_bot=z_bot, z_top=-0.0020, mat=mat_yel,
        )

    # 6) Barra de detención sólida de carril completo en Ramal_SO (sin triángulos rotos)
    rso_end = _endpoint_with_tangent("M3_Av_RSO_DA_1_1", True, span_y=7.0, z_min=-0.015)
    rso_end2 = _endpoint_with_tangent("M3_Av_RSO_DA_1_2", True, span_y=7.0, z_min=-0.015)
    if rso_end and rso_end2:
        r_da = (0.5 * (rso_end[0][0] + rso_end2[0][0]), 0.5 * (rso_end[0][1] + rso_end2[0][1]))
        trx = 0.5 * (rso_end[1][0] + rso_end2[1][0])
        try_ = 0.5 * (rso_end[1][1] + rso_end2[1][1])
        rl = max(math.hypot(trx, try_), 1e-6)
        t_rso = (trx / rl, try_ / rl)
        r_n = (t_rso[1], -t_rso[0])

        bd_pts = [p for p in _wpts("M3_Av_RSO_Borde_D_01") if p.z > -0.015]
        matched = [p for p in bd_pts if abs((p.x - r_da[0]) * t_rso[0] + (p.y - r_da[1]) * t_rso[1]) < 2.0]
        if matched:
            s_edge = sum((p.x - r_da[0]) * r_n[0] + (p.y - r_da[1]) * r_n[1] for p in matched) / len(matched)
        else:
            s_edge = 4.25
        s_edge = max(3.6, min(5.4, s_edge))
        yb0 = (r_da[0] + r_n[0] * 0.22, r_da[1] + r_n[1] * 0.22)
        yb1 = (r_da[0] + r_n[0] * (s_edge - 0.08), r_da[1] + r_n[1] * (s_edge - 0.08))
        print(f"[Y-INTER RSO STOPBAR] da=({r_da[0]:.2f},{r_da[1]:.2f}) s_edge={s_edge:.2f}m -> ({yb0[0]:.2f},{yb0[1]:.2f})..({yb1[0]:.2f},{yb1[1]:.2f})")
        if _create_flat_ribbon("INTB_YInter_RSO_StopBar", real_col, [yb0, yb1], 0.45, z_bot, -0.0015, mat_wht, cast_shadow=False):
            created += 1

    # 7) Bordes blancos boca estacionamiento oeste + V-Gore pintado en la nariz de concreto
    if _create_flat_ribbon(
        "INTB_YInter_Edge_W_South", real_col,
        [(283.94, 182.45), (285.90, 187.50), (286.65, 191.80), (285.00, 194.80), (282.80, 196.10)],
        0.16, z_bot, z_top, mat_wht, cast_shadow=False,
    ):
        created += 1

    p_ew_cb = (c_true[0] - t_cb[0] * 2.05 - r_cb[0] * hw_cb, c_true[1] - t_cb[1] * 2.05 - r_cb[1] * hw_cb)
    if _create_flat_ribbon(
        "INTB_YInter_Edge_W_North", real_col,
        [(284.80, 204.60), (291.50, 203.90), (297.80, 205.50), (303.60, 208.30), p_ew_cb],
        0.16, z_bot, z_top, mat_wht, cast_shadow=False,
    ):
        created += 1

    if _create_flat_ribbon(
        "INTB_YInter_Nose_Gore_L", real_col,
        [(291.43, 181.68), (292.65, 184.50), (294.20, 187.40)],
        0.18, z_bot, z_top, mat_wht, cast_shadow=False,
    ):
        created += 1
    if _create_flat_ribbon(
        "INTB_YInter_Nose_Gore_R", real_col,
        [(295.35, 180.91), (294.85, 184.30), (294.20, 187.40)],
        0.18, z_bot, z_top, mat_wht, cast_shadow=False,
    ):
        created += 1
    # 2 chevrones blancos dentro del triángulo V (norte de punta de concreto Y=184.96)
    for ci, (c0, c1) in enumerate([
        ((293.10, 185.35), (294.63, 185.35)),
        ((293.65, 186.35), (294.42, 186.35)),
    ], start=1):
        if _create_flat_ribbon(f"INTB_YInter_Nose_Chev_{ci}", real_col, [c0, c1], 0.22, z_bot, z_top, mat_wht, cast_shadow=False):
            created += 1

    # 8) 4 flechas direccionales +Z centradas exactamente en cada carril
    arrow_specs = [
        ("INTB_YInter_Arrow_Norte_NB", "M3_Av_Norte_DA_4_1", "M3_Av_Norte_Borde_D_03", 228.5, +1.0, 1.00),
        ("INTB_YInter_Arrow_Norte_SB", "M3_Av_Norte_Borde_I_04", "M3_Av_Norte_DA_4_2", 236.5, -1.0, 1.00),
        ("INTB_YInter_Arrow_RSO_NB", "M3_Av_RSO_DA_1_1", "M3_Av_RSO_Borde_D_01", 174.5, +1.0, 0.95),
        ("INTB_YInter_Arrow_SW_NB", "M3_Av_Norte_DA_3_1", "M3_Av_Norte_Borde_D_02", 176.5, +1.0, 0.95),
    ]
    for aname, left_nm, right_nm, yt, sign_y, sc in arrow_specs:
        ls = _sample_stripe_y(left_nm, yt, half_band=3.5, z_min=-0.015)
        rs = _sample_stripe_y(right_nm, yt, half_band=3.5, z_min=-0.015)
        if not (ls and rs):
            print(f"[Y-INTER ARROW SKIP] {aname}: sin muestras en Y={yt}")
            continue
        ax_c = 0.5 * (ls[0] + rs[0])
        dx_lane = abs(rs[0] - ls[0])
        assert dx_lane >= 2.2, f"{aname} carril angosto: {dx_lane:.2f}"
        d_xy = (0.5 * (ls[2] + rs[2]) * sign_y, 0.5 * (ls[3] + rs[3]) * sign_y)
        _create_arrow_decal(aname, real_col, (ax_c, yt), d_xy, -0.0015, mat_wht, scale=sc)
        print(f"[Y-INTER ARROW OK] {aname}: center=({ax_c:.2f},{yt:.1f}) x=[{min(ls[0],rs[0]):.2f},{max(ls[0],rs[0]):.2f}] dx={dx_lane:.2f} dir=({d_xy[0]:.2f},{d_xy[1]:.2f})")
        created += 1

    return {
        "y_inter_polished": True,
        "stubs_removed": removed_stubs,
        "park_crosswalk_lifted": park_lifted,
        "cebra_faces_trimmed": trimmed_cb,
        "markings_created": created,
        "cebra_center": [round(c_true[0], 2), round(c_true[1], 2)],
        "cebra_width_m": round(w_cb, 2),
    }, removed_stub_objs


def _polish_distribuidor_and_north_split_markings(real_col: bpy.types.Collection) -> dict[str, Any]:
    """Corrige líneas del Distribuidor Oeste (vista 06) y bifurcación norte / Plaza JAA (vista 03)."""
    mat_yel = bpy.data.materials.get("M3_Pintura_Amarilla")
    mat_wht = bpy.data.materials.get("M3_Pintura_Blanca")
    if mat_yel is None or mat_wht is None:
        return {"dist_north_polished": False}

    created = 0
    hidden = 0
    z_bot, z_top = -0.0090, -0.0018

    # 1) Ocultar rayas colgantes WRet_Dash_1_01/02 fuera de la calzada recortada
    for dn in ("M3_Av_WRet_Dash_1_01", "M3_Av_WRet_Dash_1_02"):
        do = bpy.data.objects.get(dn)
        if do is not None:
            do.hide_render = True
            do.hide_viewport = True
            hidden += 1

    # 2) Cerrar brecha de 29 m DA_1 -> DA_2 (doble amarilla continua C1)
    da1a = _endpoint_with_tangent("M3_Av_Norte_DA_1_1", True, span_y=8.0, z_min=-0.015)
    da1b = _endpoint_with_tangent("M3_Av_Norte_DA_1_2", True, span_y=8.0, z_min=-0.015)
    da2a = _endpoint_with_tangent("M3_Av_Norte_DA_2_1", False, span_y=8.0, z_min=-0.015)
    da2b = _endpoint_with_tangent("M3_Av_Norte_DA_2_2", False, span_y=8.0, z_min=-0.015)
    if da1a and da1b and da2a and da2b:
        p0 = (0.5 * (da1a[0][0] + da1b[0][0]), 0.5 * (da1a[0][1] + da1b[0][1]))
        t0 = (0.5 * (da1a[1][0] + da1b[1][0]), 0.5 * (da1a[1][1] + da1b[1][1]))
        l0 = max(math.hypot(*t0), 1e-6); t0 = (t0[0] / l0, t0[1] / l0)
        p1 = (0.5 * (da2a[0][0] + da2b[0][0]), 0.5 * (da2a[0][1] + da2b[0][1]))
        t1 = (0.5 * (da2a[1][0] + da2b[1][0]), 0.5 * (da2a[1][1] + da2b[1][1]))
        l1 = max(math.hypot(*t1), 1e-6); t1 = (t1[0] / l1, t1[1] / l1)
        cur = _hermite_curve(p0, t0, p1, t1, steps=18, handle_frac=0.36)
        for li, off in enumerate((-0.14, 0.14), start=1):
            if _create_flat_ribbon(f"INTB_DistO_DA_South_{li}", real_col, _offset_polyline(cur, off), 0.12, z_bot, -0.0020, mat_yel, cast_shadow=False):
                created += 1

    # 3) Cerrar borde exterior oeste Borde_I_01 -> WRet_Borde_I_01
    bi1 = _endpoint_with_tangent("M3_Av_Norte_Borde_I_01", True, span_y=8.0, z_min=-0.015)
    wbi = _endpoint_with_tangent("M3_Av_WRet_Borde_I_01", False, span_y=8.0, z_min=-0.015)
    if bi1 and wbi:
        cur = _hermite_curve(bi1[0], bi1[1], wbi[0], wbi[1], steps=18, handle_frac=0.36)
        if _create_flat_ribbon("INTB_DistO_Edge_W_South", real_col, cur, 0.16, z_bot, z_top, mat_wht, cast_shadow=False):
            created += 1

    # 4) Eliminar cruce en "X" de Borde_I_02 y WRet_Borde_D_01 en Y < -39.5 y crear V-Gore limpio
    trimmed_x = 0
    trimmed_x += _trim_mesh_by_y("M3_Av_Norte_Borde_I_02", -200.0, -39.5)
    trimmed_x += _trim_mesh_by_y("M3_Av_WRet_Borde_D_01", -200.0, -39.5)
    ni2_lo = _endpoint_with_tangent("M3_Av_Norte_Borde_I_02", False, span_y=7.0, z_min=-0.015)
    wbd_lo = _endpoint_with_tangent("M3_Av_WRet_Borde_D_01", False, span_y=7.0, z_min=-0.015)
    isla_o = bpy.data.objects.get("M3_Isla_Distribuidor_Oeste_Base")
    if ni2_lo and wbd_lo:
        # Intersección exacta de los rayos hacia el sur (-t) para una V totalmente recta y tangente
        (x1, y1), (tx1, ty1) = wbd_lo[0], wbd_lo[1]
        (x2, y2), (tx2, ty2) = ni2_lo[0], ni2_lo[1]
        d1x, d1y = -tx1, -ty1
        d2x, d2y = -tx2, -ty2
        det = d1x * d2y - d1y * d2x
        apex = (0.5 * (x1 + x2), min(y1, y2) - 10.5)
        if abs(det) > 1e-4:
            s = ((x2 - x1) * d2y - (y2 - y1) * d2x) / det
            if 4.0 <= s <= 24.0:
                ax, ay = x1 + s * d1x, y1 + s * d1y
                if ay < min(y1, y2) - 2.0:
                    apex = (ax, ay)
        print(f"[DISTO GORE] wbd_lo={tuple(round(v,2) for v in wbd_lo[0])} ni2_lo={tuple(round(v,2) for v in ni2_lo[0])} apex={tuple(round(v,2) for v in apex)}")
        if _create_flat_ribbon("INTB_DistO_Gore_L", real_col, [apex, wbd_lo[0]], 0.18, z_bot, z_top, mat_wht, cast_shadow=False):
            created += 1
        if _create_flat_ribbon("INTB_DistO_Gore_R", real_col, [apex, ni2_lo[0]], 0.18, z_bot, z_top, mat_wht, cast_shadow=False):
            created += 1

    # 5) Empalme norte del Distribuidor Oeste (bordes + guía amarilla discontinua + pare RNW)
    bd1 = _endpoint_with_tangent("M3_Av_Norte_Borde_D_01", True, span_y=8.0, z_min=-0.015)
    bd2 = _endpoint_with_tangent("M3_Av_Norte_Borde_D_02", False, span_y=8.0, z_min=-0.015)
    if bd1 and bd2:
        cur = _hermite_curve(bd1[0], bd1[1], bd2[0], bd2[1], steps=12, handle_frac=0.35)
        if _create_flat_ribbon("INTB_DistO_Edge_E_North", real_col, cur, 0.16, z_bot, z_top, mat_wht, cast_shadow=False):
            created += 1

    ni2_hi = _endpoint_with_tangent("M3_Av_Norte_Borde_I_02", True, span_y=8.0, z_min=-0.015)
    rnw_i_hi = _endpoint_with_tangent_x("M3_Av_RNW_Borde_I_01", True, span_x=8.0, z_min=-0.015)
    if ni2_hi and rnw_i_hi:
        # rnw_i_hi apunta +X (W->E); desde ni2_hi (+Y) hacia rnw_i_hi usamos -rnw_t
        cur = _hermite_curve(ni2_hi[0], ni2_hi[1], rnw_i_hi[0], (-rnw_i_hi[1][0], -rnw_i_hi[1][1]), steps=10, handle_frac=0.32)
        if _create_flat_ribbon("INTB_DistO_Edge_I_Mid", real_col, cur, 0.16, z_bot, z_top, mat_wht, cast_shadow=False):
            created += 1

    rnw_d_hi = _endpoint_with_tangent_x("M3_Av_RNW_Borde_D_01", True, span_x=8.0, z_min=-0.015)
    ni3_lo = _endpoint_with_tangent("M3_Av_Norte_Borde_I_03", False, span_y=8.0, z_min=-0.015)
    if rnw_d_hi and ni3_lo:
        cur = _hermite_curve(rnw_d_hi[0], rnw_d_hi[1], ni3_lo[0], ni3_lo[1], steps=12, handle_frac=0.36)
        if _create_flat_ribbon("INTB_DistO_Edge_I_North", real_col, cur, 0.16, z_bot, z_top, mat_wht, cast_shadow=False):
            created += 1

    da2a_h = _endpoint_with_tangent("M3_Av_Norte_DA_2_1", True, span_y=8.0, z_min=-0.015)
    da2b_h = _endpoint_with_tangent("M3_Av_Norte_DA_2_2", True, span_y=8.0, z_min=-0.015)
    da3a_l = _endpoint_with_tangent("M3_Av_Norte_DA_3_1", False, span_y=8.0, z_min=-0.015)
    da3b_l = _endpoint_with_tangent("M3_Av_Norte_DA_3_2", False, span_y=8.0, z_min=-0.015)
    if da2a_h and da2b_h and da3a_l and da3b_l:
        p0 = (0.5 * (da2a_h[0][0] + da2b_h[0][0]), 0.5 * (da2a_h[0][1] + da2b_h[0][1]))
        t0 = (0.5 * (da2a_h[1][0] + da2b_h[1][0]), 0.5 * (da2a_h[1][1] + da2b_h[1][1]))
        l0 = max(math.hypot(*t0), 1e-6); t0 = (t0[0] / l0, t0[1] / l0)
        p1 = (0.5 * (da3a_l[0][0] + da3b_l[0][0]), 0.5 * (da3a_l[0][1] + da3b_l[0][1]))
        t1 = (0.5 * (da3a_l[1][0] + da3b_l[1][0]), 0.5 * (da3a_l[1][1] + da3b_l[1][1]))
        l1 = max(math.hypot(*t1), 1e-6); t1 = (t1[0] / l1, t1[1] / l1)
        g_cur = _hermite_curve(p0, t0, p1, t1, steps=16, handle_frac=0.36)
        created += _create_dashed_curve(
            "INTB_DistO_Guide_North", real_col, g_cur,
            dash_len=1.80, gap_len=2.10, width=0.16,
            z_bot=z_bot, z_top=-0.0020, mat=mat_yel,
        )

    if rnw_i_hi and rnw_d_hi:
        if _create_flat_ribbon("INTB_DistO_RNW_StopBar", real_col, [rnw_i_hi[0], rnw_d_hi[0]], 0.45, z_bot, -0.0015, mat_wht, cast_shadow=False):
            created += 1

    # 6) Bifurcación Norte (vista 03, Y=321..355): cerrar DA_4->DA_5 y Borde_D_03->SE_Borde_D_01
    da4a_h = _endpoint_with_tangent("M3_Av_Norte_DA_4_1", True, span_y=8.0, z_min=-0.015)
    da4b_h = _endpoint_with_tangent("M3_Av_Norte_DA_4_2", True, span_y=8.0, z_min=-0.015)
    da5a_l = _endpoint_with_tangent("M3_Av_Norte_DA_5_1", False, span_y=8.0, z_min=-0.015)
    da5b_l = _endpoint_with_tangent("M3_Av_Norte_DA_5_2", False, span_y=8.0, z_min=-0.015)
    if da4a_h and da4b_h and da5a_l and da5b_l:
        p0 = (0.5 * (da4a_h[0][0] + da4b_h[0][0]), 0.5 * (da4a_h[0][1] + da4b_h[0][1]))
        t0 = (0.5 * (da4a_h[1][0] + da4b_h[1][0]), 0.5 * (da4a_h[1][1] + da4b_h[1][1]))
        l0 = max(math.hypot(*t0), 1e-6); t0 = (t0[0] / l0, t0[1] / l0)
        p1 = (0.5 * (da5a_l[0][0] + da5b_l[0][0]), 0.5 * (da5a_l[0][1] + da5b_l[0][1]))
        t1 = (0.5 * (da5a_l[1][0] + da5b_l[1][0]), 0.5 * (da5a_l[1][1] + da5b_l[1][1]))
        l1 = max(math.hypot(*t1), 1e-6); t1 = (t1[0] / l1, t1[1] / l1)
        cur = _hermite_curve(p0, t0, p1, t1, steps=16, handle_frac=0.36)
        for li, off in enumerate((-0.14, 0.14), start=1):
            if _create_flat_ribbon(f"INTB_NorthSplit_DA_{li}", real_col, _offset_polyline(cur, off), 0.12, z_bot, -0.0020, mat_yel, cast_shadow=False):
                created += 1

    bd3_h = _endpoint_with_tangent("M3_Av_Norte_Borde_D_03", True, span_y=8.0, z_min=-0.015)
    sed1_l = _endpoint_with_tangent("M3_Av_SE_Borde_D_01", False, span_y=8.0, z_min=-0.015)
    if bd3_h and sed1_l:
        cur = _hermite_curve(bd3_h[0], bd3_h[1], sed1_l[0], sed1_l[1], steps=14, handle_frac=0.36)
        if _create_flat_ribbon("INTB_NorthSplit_Edge_E", real_col, cur, 0.16, z_bot, z_top, mat_wht, cast_shadow=False):
            created += 1

    print(f"[DIST+NORTH MARKINGS OK] hidden={hidden}, trimmed_x={trimmed_x}, created={created}")
    return {"dist_north_polished": True, "hidden": hidden, "trimmed_x": trimmed_x, "markings_created": created}


def _build_south_avenue_and_shoulders(real_col: bpy.types.Collection) -> dict[str, Any]:
    """Extiende Av. Aeropuerto hasta Y=-360 con hombrillos arenosos 2K desde Y=-55 cubriendo el camino satelital pálido."""
    mat_asp = bpy.data.materials.get("M3_Asfalto_Vial_PBR")
    mat_yel = bpy.data.materials.get("M3_Pintura_Amarilla")
    mat_wht = bpy.data.materials.get("M3_Pintura_Blanca")
    if mat_asp is None or mat_yel is None or mat_wht is None:
        return {"south_av_built": False}

    # Material arenoso PBR 2K World Space (Concrete034 + Ground037)
    conc = _acg_files("Concrete034")
    grnd = _acg_files("Ground037")
    mat_sh = bpy.data.materials.get("Mat_INTB_Hombrillo_Arenoso_2K") or bpy.data.materials.new("Mat_INTB_Hombrillo_Arenoso_2K")
    mat_sh.use_nodes = True
    nt = mat_sh.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    out_n.location = (820, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (520, 0)
    bsdf.inputs["Specular"].default_value = 0.25
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-960, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-760, 0)
    mp.inputs["Scale"].default_value = (0.20, 0.20, 0.20)
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.location = (-740, 380)
    ns.inputs["Scale"].default_value = 0.04
    ns.inputs["Detail"].default_value = 5.0
    ns.inputs["Roughness"].default_value = 0.62
    nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.location = (-480, 380)
    cr.color_ramp.elements[0].position = 0.30
    cr.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cr.color_ramp.elements[1].position = 0.72
    cr.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ns.outputs["Fac"], cr.inputs["Fac"])

    def _s_tex(path: Path, cs: str, y: float) -> bpy.types.Node:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.location = (-460, y)
        tn.image = _load_img(path, cs)
        tn.projection = "BOX"
        tn.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        return tn

    c_col = _s_tex(conc["color"], "sRGB", 180)
    g_col = _s_tex(grnd["color"], "sRGB", -60)
    c_rgh = _s_tex(conc["rough"], "Non-Color", -300)
    g_rgh = _s_tex(grnd["rough"], "Non-Color", -520)
    c_nor = _s_tex(conc["normal"], "Non-Color", -760)
    g_nor = _s_tex(grnd["normal"], "Non-Color", -980)

    mix_c = nt.nodes.new("ShaderNodeMixRGB")
    mix_c.location = (-100, 160)
    nt.links.new(cr.outputs["Color"], mix_c.inputs["Fac"])
    nt.links.new(c_col.outputs["Color"], mix_c.inputs["Color1"])
    nt.links.new(g_col.outputs["Color"], mix_c.inputs["Color2"])
    mix_t = nt.nodes.new("ShaderNodeMixRGB")
    mix_t.location = (160, 160)
    mix_t.blend_type = "MIX"
    mix_t.inputs["Fac"].default_value = 0.25
    mix_t.inputs["Color2"].default_value = (0.66, 0.62, 0.54, 1.0)
    nt.links.new(mix_c.outputs["Color"], mix_t.inputs["Color1"])
    nt.links.new(mix_t.outputs["Color"], bsdf.inputs["Base Color"])

    mix_r = nt.nodes.new("ShaderNodeMixRGB")
    mix_r.location = (-100, -340)
    nt.links.new(cr.outputs["Color"], mix_r.inputs["Fac"])
    nt.links.new(c_rgh.outputs["Color"], mix_r.inputs["Color1"])
    nt.links.new(g_rgh.outputs["Color"], mix_r.inputs["Color2"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.location = (160, -340)
    mr.clamp = True
    mr.inputs["To Min"].default_value = 0.84
    mr.inputs["To Max"].default_value = 0.96
    nt.links.new(mix_r.outputs["Color"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    mix_n = nt.nodes.new("ShaderNodeMixRGB")
    mix_n.location = (-100, -820)
    nt.links.new(cr.outputs["Color"], mix_n.inputs["Fac"])
    nt.links.new(c_nor.outputs["Color"], mix_n.inputs["Color1"])
    nt.links.new(g_nor.outputs["Color"], mix_n.inputs["Color2"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.location = (160, -820)
    nm.inputs["Strength"].default_value = 1.20
    nt.links.new(mix_n.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    # Extraer eje exacto post-TPS de Calzada_Norte (Y in [-197, -55]) y su borde sur real
    cn_pts: list[tuple[float, float]] = []
    cn = bpy.data.objects.get("M3_Av_Aeropuerto_Calzada_Norte")
    s_center = (210.94, -200.35)
    road_w = 9.12
    edge_off = 4.22
    t_back = (-0.625, 0.781)
    if cn is not None and cn.type == "MESH" and cn.data:
        mw = cn.matrix_world
        top_verts = [mw @ v.co for v in cn.data.vertices if (mw @ v.co).z > -0.02 and (mw @ v.co).y <= -50.0]
        for y_tgt in (-55.0, -70.0, -85.0, -100.0, -115.0, -130.0, -145.0, -160.0, -175.0, -190.0, -197.0):
            band = [p for p in top_verts if abs(p.y - y_tgt) < 3.5]
            if band:
                cn_pts.append((sum(p.x for p in band) / len(band), sum(p.y for p in band) / len(band)))
        bi = bpy.data.objects.get("M3_Av_Norte_Borde_I_01")
        bd = bpy.data.objects.get("M3_Av_Norte_Borde_D_01")
        if bi is not None and bd is not None:
            pi_s = min((bi.matrix_world @ v.co for v in bi.data.vertices if (bi.matrix_world @ v.co).z > -0.008), key=lambda p: p.y)
            pd_s = min((bd.matrix_world @ v.co for v in bd.data.vertices if (bd.matrix_world @ v.co).z > -0.008), key=lambda p: p.y)
            s_center = (0.5 * (pi_s.x + pd_s.x), 0.5 * (pi_s.y + pd_s.y))
            span = math.hypot(pd_s.x - pi_s.x, pd_s.y - pi_s.y)
            if 6.5 <= span <= 13.0:
                edge_off = span * 0.5
                road_w = span + 0.68
            pi_n = max((bi.matrix_world @ v.co for v in bi.data.vertices if (bi.matrix_world @ v.co).z > -0.008), key=lambda p: p.y)
            dv = Vector((pi_n.x - pi_s.x, pi_n.y - pi_s.y))
            if dv.length > 1e-3:
                dv.normalize()
                t_back = (dv.x, dv.y)
    if not cn_pts:
        cn_pts = [
            (130.0, -55.0), (127.5, -80.0), (133.3, -100.0), (142.6, -120.0),
            (154.4, -140.0), (169.0, -160.0), (186.7, -180.0), (201.5, -196.0),
        ]

    # Extensión sur continua desde el extremo exacto post-TPS de Calzada_Norte
    south_ext = [
        s_center,
        (218.5, -210.0),
        (226.0, -220.0),
        (235.5, -232.6),
        (248.0, -250.0),
        (269.5, -280.0),
        (291.5, -310.0),
        (314.0, -340.0),
        (329.0, -360.0),
    ]
    # Solapar 1.6 m dentro de Calzada_Norte (0.4 mm más abajo para 0 escalón y 0 Z-fighting)
    road_pts = [(s_center[0] + t_back[0] * 1.6, s_center[1] + t_back[1] * 1.6)] + south_ext
    sh_pts = cn_pts + south_ext

    _create_flat_ribbon("INTB_Av_Sur_Calzada", real_col, road_pts, road_w, -0.130, -0.0104, mat_asp)
    _create_flat_ribbon("INTB_Av_Sur_Hombrillo_Ampliado", real_col, sh_pts, 13.4, -0.130, -0.0340, mat_sh)

    # Demarcación vial continua empalmada al milímetro con DA_1 y Borde_I/D_01
    def _offset_line(pts: list[tuple[float, float]], off: float) -> list[tuple[float, float]]:
        out: list[tuple[float, float]] = []
        n = len(pts)
        for i, (x, y) in enumerate(pts):
            if i == 0:
                dx, dy = pts[1][0] - x, pts[1][1] - y
            elif i == n - 1:
                dx, dy = x - pts[i - 1][0], y - pts[i - 1][1]
            else:
                dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
            ln = max(math.hypot(dx, dy), 1e-6)
            nx, ny = -dy / ln, dx / ln
            out.append((x + nx * off, y + ny * off))
        return out

    stripes = 0
    for si, off in enumerate((-0.14, 0.14), start=1):
        if _create_flat_ribbon(f"INTB_Av_Sur_DA_{si}", real_col, _offset_line(south_ext, off), 0.14, -0.0100, -0.0020, mat_yel):
            stripes += 1
    for si, (lbl, off) in enumerate((("O", edge_off), ("E", -edge_off)), start=1):
        if _create_flat_ribbon(f"INTB_Av_Sur_Borde_{lbl}", real_col, _offset_line(south_ext, off), 0.16, -0.0100, -0.0020, mat_wht):
            stripes += 1

    return {"south_av_built": True, "s_center": [round(s_center[0], 2), round(s_center[1], 2)], "road_w": round(road_w, 2), "shoulder_pts": len(sh_pts), "stripes_created": stripes}


def _clean_parcela_cesped_seam() -> bool:
    """Elimina caras verticales y base de Parcela_Cesped_80x40 y cierra la brecha TPS con M3_Grama_Silvestre."""
    pc = bpy.data.objects.get("Parcela_Cesped_80x40")
    if pc is None or pc.type != "MESH" or not pc.data:
        return False
    mw = pc.matrix_world
    rot3 = mw.to_3x3()
    inv = mw.inverted()
    bm = bmesh.new()
    bm.from_mesh(pc.data)
    to_del = [f for f in bm.faces if (rot3 @ f.normal).normalized().z < 0.5]
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
    wpts = [mw @ v.co for v in bm.verts]
    if wpts:
        c_xy = Vector((
            sum(p.x for p in wpts) / len(wpts),
            sum(p.y for p in wpts) / len(wpts),
            0.0,
        ))
        u_road = Vector((0.976, -0.216, 0.0)).normalized()
        v_len = Vector((0.216, 0.976, 0.0)).normalized()
        for v in bm.verts:
            wp = mw @ v.co
            d = Vector((wp.x - c_xy.x, wp.y - c_xy.y, 0.0))
            if d.dot(u_road) > 0.0:
                wp += u_road * 1.80
            elif d.dot(u_road) < 0.0:
                wp -= u_road * 0.60
            if d.dot(v_len) > 0.0:
                wp += v_len * 1.20
            wp.z = 0.1405
            v.co = inv @ wp
    bm.to_mesh(pc.data)
    bm.free()
    pc.data.update()
    pc.visible_shadow = False
    pc.hide_render = False

    # Cerrar línea horizontal residual entre M3_Grama_Silvestre_Sur y M3_Grama_Silvestre_Este
    gs = bpy.data.objects.get("M3_Grama_Silvestre_Sur")
    if gs is not None and gs.type == "MESH" and gs.data:
        mw_s = gs.matrix_world
        inv_s = mw_s.inverted()
        moved_nw = 0
        for v in gs.data.vertices:
            wp = mw_s @ v.co
            if wp.x < 306.0 and wp.y > 340.0:
                wp.y = 344.35
                moved_nw += 1
            if wp.z > 0.05:
                wp.z = 0.1397
            v.co = inv_s @ wp
        gs.data.update()
        gs.visible_shadow = False
        print(f"[GRASS SEAM] M3_Grama_Silvestre_Sur NW ajustado ({moved_nw} verts -> y=344.35, z=0.1397)")

    return True


def _build_front_verges_and_seniat_markings(real_col: bpy.types.Collection) -> dict[str, Any]:
    """Cubre orillas borrosas en vista 04, añade marcas viales en estacionamiento SENIAT y suaviza su plataforma."""
    mat_grass = bpy.data.materials.get("M3_Grama_Silvestre")
    mat_wht = bpy.data.materials.get("M3_Pintura_Blanca")
    mat_curb = bpy.data.materials.get("Mat_INTB_Galpon_Muro_Concreto_2K")

    def _new_poly_slab(name: str, pts_xy: list[tuple[float, float]], z_bot: float, z_top: float, mat: bpy.types.Material) -> bpy.types.Object:
        bm = bmesh.new()
        vb = [bm.verts.new((x, y, z_bot)) for x, y in pts_xy]
        vt = [bm.verts.new((x, y, z_top)) for x, y in pts_xy]
        bm.faces.new(vt)
        bm.faces.new(list(reversed(vb)))
        n = len(pts_xy)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new([vb[i], vb[j], vt[j], vt[i]])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        ob.data.materials.append(mat)
        real_col.objects.link(ob)
        return ob

    verges = 0
    if mat_grass is not None:
        # Bajo Hombrillo (-0.036) y Calzada (-0.010), sobre z19 (-0.086) -> cero invasión vial
        _new_poly_slab(
            "INTB_Verge_Front_Oeste",
            [(256.0, 174.0), (291.0, 182.0), (297.0, 200.0), (288.0, 206.0), (253.0, 194.0)],
            -0.120, -0.0450, mat_grass,
        )
        _new_poly_slab(
            "INTB_Verge_Front_Norte",
            [(284.5, 204.0), (306.0, 214.0), (318.5, 245.0), (324.5, 257.5), (282.5, 265.0), (282.5, 224.0)],
            -0.120, -0.0450, mat_grass,
        )
        verges = 2
    if mat_curb is not None:
        _create_flat_ribbon(
            "INTB_Verge_Front_Bordillo",
            real_col,
            [(291.0, 211.0), (295.0, 204.0), (294.0, 193.0), (285.0, 182.0), (262.0, 176.0)],
            0.32, -0.100, -0.0280, mat_curb,
        )

    # Marcas de estacionamiento aduanaseniat alineadas con M4_Prop_suv_01..05 (sobre SVBC_Plataformas_Aprons Z=-0.047)
    seniat_lines = 0
    if mat_wht is not None:
        p1_o = bpy.data.objects.get("M4_Prop_suv_01")
        p5_o = bpy.data.objects.get("M4_Prop_suv_05")
        if p1_o is not None and p5_o is not None:
            p1 = Vector((p1_o.matrix_world.translation.x, p1_o.matrix_world.translation.y))
            p5 = Vector((p5_o.matrix_world.translation.x, p5_o.matrix_world.translation.y))
            u = (p5 - p1).normalized()
        else:
            p1 = Vector((195.5, -206.9))
            u = Vector((-0.605, 0.796))
        v = Vector((-u.y, u.x))
        # Asegurar que v apunte al SW (hacia adentro de la plataforma SENIAT)
        if v.x > 0:
            v = -v
        mid_row = 0.5 * (p1 + (Vector((p5_o.matrix_world.translation.x, p5_o.matrix_world.translation.y)) if p5_o else Vector((186.3, -194.8))))
        spacing = 3.78
        for k in range(6):
            s = (k - 2.5) * spacing
            c0 = mid_row + u * s - v * 2.3
            c1 = mid_row + u * s + v * 3.1
            _create_flat_ribbon(
                f"INTB_SENIAT_Stall_{k+1}", real_col, [(c0.x, c0.y), (c1.x, c1.y)], 0.14, -0.0465, -0.0415, mat_wht
            )
            seniat_lines += 1
        # Línea tope trasera (lado carretera) y bordillo bajo
        b0 = mid_row - u * (2.5 * spacing) - v * 2.4
        b1 = mid_row + u * (2.5 * spacing) - v * 2.4
        _create_flat_ribbon("INTB_SENIAT_BackLine", real_col, [(b0.x, b0.y), (b1.x, b1.y)], 0.15, -0.0465, -0.0415, mat_wht)
        seniat_lines += 1
        if mat_curb is not None:
            k0 = mid_row - u * (2.8 * spacing) - v * 2.85
            k1 = mid_row + u * (2.8 * spacing) - v * 2.85
            _create_flat_ribbon("INTB_SENIAT_Curb_NE", real_col, [(k0.x, k0.y), (k1.x, k1.y)], 0.28, -0.055, 0.08, mat_curb)
        # Paso peatonal SENIAT sobre el acceso oeste frente al edificio
        cw_c = mid_row + v * 8.6 + u * 2.0
        for ci in range(5):
            off = (ci - 2.0) * 0.72
            ca = cw_c + u * off - v * 1.4
            cb = cw_c + u * off + v * 1.4
            _create_flat_ribbon(
                f"INTB_SENIAT_Crosswalk_{ci+1}", real_col, [(ca.x, ca.y), (cb.x, cb.y)], 0.34, -0.0465, -0.0415, mat_wht
            )
            seniat_lines += 1

    # Variación macro sutil de polvo en Mat_Plataforma_Concreto_SVBC (preserva colorspaces PBR)
    mat_apron = bpy.data.materials.get("Mat_Plataforma_Concreto_SVBC")
    apron_varied = False
    if mat_apron is not None and mat_apron.use_nodes:
        nt = mat_apron.node_tree
        bsdf = get_bsdf(mat_apron)
        if bsdf is not None and nt.nodes.get("INTB_Apron_DustMix") is None:
            bc_in = bsdf.inputs["Base Color"]
            if bc_in.links:
                src_sock = bc_in.links[0].from_socket
                nt.links.remove(bc_in.links[0])
                geom = nt.nodes.new("ShaderNodeNewGeometry")
                geom.name = "INTB_Apron_Geom"
                geom.location = (-420, 420)
                ns = nt.nodes.new("ShaderNodeTexNoise")
                ns.name = "INTB_Apron_Noise"
                ns.location = (-220, 420)
                ns.inputs["Scale"].default_value = 0.035
                ns.inputs["Detail"].default_value = 4.0
                ns.inputs["Roughness"].default_value = 0.62
                nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
                mr = nt.nodes.new("ShaderNodeMapRange")
                mr.name = "INTB_Apron_DustFac"
                mr.location = (-20, 420)
                mr.clamp = True
                mr.inputs["From Min"].default_value = 0.25
                mr.inputs["From Max"].default_value = 0.78
                mr.inputs["To Min"].default_value = 0.08
                mr.inputs["To Max"].default_value = 0.22
                nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
                mx = nt.nodes.new("ShaderNodeMixRGB")
                mx.name = "INTB_Apron_DustMix"
                mx.location = (180, 260)
                mx.blend_type = "MIX"
                mx.inputs["Color2"].default_value = (0.58, 0.56, 0.52, 1.0)
                nt.links.new(mr.outputs["Result"], mx.inputs["Fac"])
                nt.links.new(src_sock, mx.inputs["Color1"])
                nt.links.new(mx.outputs["Color"], bc_in)
                apron_varied = True

    return {"verges_created": verges, "seniat_markings": seniat_lines, "apron_varied": apron_varied}


def _optimize_ram_for_t4() -> dict[str, Any]:
    """Reduce peso en memoria/VRAM para Tesla T4 preservando ortofotos 4K/satelital y calidad visual."""
    keep_exact = {
        "svbc_iuac_ortho_z18_4k.png",
        "svbc_iuac_ortho_z19_4k.png",
        "SVBC_ORTHOPHOTO_SAT.png",
    }
    cap_1024_names = {
        "tb_fine_wood_05_base",
        "tb_fine_wood_05_spec",
        "Bench_BaseColor",
        "Bench_Normal",
        "Bench_ORM",
        "Image_0",
        "Image_1",
        "Diffuse.png",
        "Normal.png",
        "Roughness.png",
    }

    import re
    import shutil

    tmp_dir = Path("/tmp/_intb_t4_imgs")
    tmp_dir.mkdir(parents=True, exist_ok=True)
    scaled_1k = 0
    scaled_2k = 0
    for im in bpy.data.images:
        if im.source != "FILE" or im.name in keep_exact:
            continue
        nl = im.name.lower()
        if any(k in nl for k in ("ortho_z18", "ortho_z19", "svbc_orthophoto_sat")):
            continue
        w, h = int(im.size[0]), int(im.size[1])
        m_dim = max(w, h)
        target = 1024 if (im.name in cap_1024_names or nl.startswith("corrugated-metal_")) else 2048
        if m_dim <= target:
            continue
        if im.packed_file is None and not im.has_data:
            continue
        try:
            cs = im.colorspace_settings.name
            _ = im.pixels[0]
            ratio = float(target) / float(m_dim)
            nw = max(1, int(round(w * ratio)))
            nh = max(1, int(round(h * ratio)))
            im.scale(nw, nh)
            is_png = (cs != "sRGB") or int(im.depth) >= 32 or nl.endswith(".png")
            ext = ".png" if is_png else ".jpg"
            safe_nm = re.sub(r"[^A-Za-z0-9._-]", "_", im.name)
            tmp_p = tmp_dir / f"{safe_nm}{ext}"
            old_fp = im.filepath
            old_ff = im.file_format
            im.file_format = "PNG" if is_png else "JPEG"
            im.filepath_raw = str(tmp_p)
            im.save()
            if im.packed_file is not None:
                im.unpack(method="REMOVE")
            im.filepath = str(tmp_p)
            im.reload()
            im.colorspace_settings.name = cs
            im.pack()
            im.file_format = old_ff
            im.filepath = old_fp
            tmp_p.unlink(missing_ok=True)
            if target == 1024:
                scaled_1k += 1
            else:
                scaled_2k += 1
            print(f"[T4 OPT IMG] {im.name}: {w}x{h} -> {nw}x{nh} ({cs}, packed={im.packed_file is not None})")
        except Exception as exc:
            print(f"[T4 OPT AVISO] {im.name}: {exc}")
    shutil.rmtree(tmp_dir, ignore_errors=True)

    # Decimación segura para mallas compartidas (multi-user) usando copia temporal evaluada
    decim_targets = [
        ("Mesh_M4_Shared_concrete_road_barrier", 0.15),
        ("RetopoFlow.006", 0.15),
        ("Mesh_M4_Shared_car_suv", 0.40),
        ("Mesh_M4_Shared_shade_a", 0.50),
        ("Plane.044", 0.50),
    ]
    decimated: list[str] = []
    scene = bpy.context.scene
    for mname, ratio in decim_targets:
        me = bpy.data.meshes.get(mname)
        if me is None or len(me.polygons) < 5000:
            continue
        pb = len(me.polygons)
        tmp_me = me.copy()
        tmp_obj = bpy.data.objects.new(f"_tmp_dec_{mname}", tmp_me)
        scene.collection.objects.link(tmp_obj)
        mod = tmp_obj.modifiers.new("T4_Dec", "DECIMATE")
        mod.ratio = ratio
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        ev = tmp_obj.evaluated_get(deps)
        eval_me = ev.to_mesh()
        bm = bmesh.new()
        bm.from_mesh(eval_me)
        bm.to_mesh(me)
        bm.free()
        me.update()
        pa = len(me.polygons)
        ev.to_mesh_clear()
        scene.collection.objects.unlink(tmp_obj)
        bpy.data.objects.remove(tmp_obj, do_unlink=True)
        bpy.data.meshes.remove(tmp_me, do_unlink=True)
        decimated.append(f"{mname}:{pb}->{pa}")
        print(f"[T4 OPT MESH] {mname}: {pb} -> {pa} polys")

    return {"imgs_capped_1k": scaled_1k, "imgs_capped_2k": scaled_2k, "meshes_decimated": decimated}


def _prune_east_zone_vegetation(
    m3_objs: list[bpy.types.Object],
    real_col: bpy.types.Collection | None = None,
) -> tuple[list[bpy.types.Object], list[str]]:
    """Poda árboles/arbustos M3/M4 que invadan galpones, Aerocentro, SENIAT-Este, estacionamientos o curva vial oeste."""
    boxes: list[tuple[str, float, float, float, float]] = [
        ("Zona4_Contenedores", 362.0, 495.5, 262.0, 405.0),
        ("Zona3_Drapcom", 364.0, 494.5, 213.0, 261.0),
        ("Aero_Oeste", 391.2, 527.3, 54.9, 114.6),
        ("Aero_FAHD_Cendy", 524.3, 625.5, 54.9, 114.6),
        ("Aero_Sur", 430.5, 625.5, -21.5, 35.5),
        ("Aero_Boulevard", 370.0, 625.0, 33.5, 56.5),
        ("Aero_Pergola", 554.5, 609.5, 119.5, 142.5),
        ("SENIAT_East", 165.0, 292.0, -168.0, -54.0),
        ("SENIAT_ARFF_Park", 82.0, 162.0, -190.0, -120.0),
    ]
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.data:
            continue
        is_galp = o.name.startswith("M3_Ctx_Galpon_") and o.name.endswith("_Techo")
        is_new_bldg = o.name.startswith(("INTB_Drapcom_Galponcito_", "INTB_Drapcom_Anexo_Sur", "INTB_Aero_Anexo_", "INTB_Aero_Portico_Techo"))
        if is_galp or is_new_bldg:
            pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
            boxes.append((
                o.name,
                min(p.x for p in pts) - 1.5, max(p.x for p in pts) + 1.5,
                min(p.y for p in pts) - 1.5, max(p.y for p in pts) + 1.5,
            ))

    # Reubicar palma M3_Arbol_Pradera_35 al centro de la isla del Distribuidor Oeste o instanciarla si M3 iter_24 la eliminó
    p35 = bpy.data.objects.get("M3_Arbol_Pradera_35")
    if p35 is not None:
        p35.location = Vector((119.5, -2.0, Z_ISLAND_TOP))
        print("[FIX WEST VEG] Reubicado M3_Arbol_Pradera_35 -> (119.5, -2.0, 0.16)")
    elif real_col is not None:
        palm_tpl = bpy.data.collections.get("_Tpl_palm_tree_a")
        if palm_tpl is not None and bpy.data.objects.get("INTB_Isla_Palma_01") is None:
            p35 = _spawn_instance("INTB_Isla_Palma_01", palm_tpl, real_col, (119.5, -2.0, Z_ISLAND_TOP), 25.0, (1.0, 1.0, 1.0))
            print("[FIX WEST VEG] Instanciado INTB_Isla_Palma_01 -> (119.5, -2.0, 0.16)")

    # Polígonos superiores del corredor vial oeste y extensión sur (X[115,255], Y[-270,40])
    west_road_polys: list[tuple[float, float, float, float, list[tuple[float, float]]]] = []
    for rname in ("M3_Av_Aeropuerto_Calzada_Norte", "M3_Av_Aeropuerto_Ramal_Oeste_Retorno", "INTB_Av_Sur_Calzada"):
        ro = bpy.data.objects.get(rname)
        if ro is None or ro.type != "MESH" or not ro.data:
            continue
        mw = ro.matrix_world
        vs = ro.data.vertices
        for poly in ro.data.polygons:
            wpts = [mw @ vs[vi].co for vi in poly.vertices]
            if len(wpts) < 3:
                continue
            nrm = (wpts[1] - wpts[0]).cross(wpts[2] - wpts[0])
            if nrm.z <= 0.2:
                continue
            pts2 = [(p.x, p.y) for p in wpts]
            px0, px1 = min(q[0] for q in pts2), max(q[0] for q in pts2)
            py0, py1 = min(q[1] for q in pts2), max(q[1] for q in pts2)
            if px1 >= 112.0 and px0 <= 265.0 and py1 >= -275.0 and py0 <= 45.0:
                west_road_polys.append((px0, px1, py0, py1, pts2))

    def _dist_seg(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            return math.hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

    def _in_poly(px: float, py: float, poly: list[tuple[float, float]]) -> bool:
        inside = False
        n = len(poly)
        j = n - 1
        for i in range(n):
            xi, yi = poly[i]
            xj, yj = poly[j]
            if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi + 1e-12) + xi):
                inside = not inside
            j = i
        return inside

    def _near_west_road(px: float, py: float, margin: float = 3.2) -> bool:
        if not (115.0 <= px <= 265.0 and -275.0 <= py <= 45.0):
            return False
        for px0, px1, py0, py1, poly in west_road_polys:
            if px < px0 - margin or px > px1 + margin or py < py0 - margin or py > py1 + margin:
                continue
            if _in_poly(px, py, poly):
                return True
            n = len(poly)
            if min(_dist_seg(px, py, poly[i][0], poly[i][1], poly[(i + 1) % n][0], poly[(i + 1) % n][1]) for i in range(n)) < margin:
                return True
        return False

    removed_names: list[str] = []
    removed_objs: set[bpy.types.Object] = set()
    for o in list(bpy.data.objects):
        if o == p35:
            continue
        if not any(k in o.name for k in ("M3_Arbol_", "M4_Veg_")):
            continue
        p = o.matrix_world.translation
        if any(x0 <= p.x <= x1 and y0 <= p.y <= y1 for _gn, x0, x1, y0, y1 in boxes) or _near_west_road(p.x, p.y, 3.2):
            removed_names.append(o.name)
            removed_objs.add(o)
            for c in list(o.users_collection):
                c.objects.unlink(o)
            bpy.data.objects.remove(o, do_unlink=True)
    return [o for o in m3_objs if o not in removed_objs], removed_names


def _road_hits_at(xy: tuple[float, float], road_meshes: list[bpy.types.Object]) -> list[str]:
    hits: list[str] = []
    px, py = xy
    for rm in road_meshes:
        inv = rm.matrix_world.inverted()
        orig = inv @ Vector((px, py, 5.0))
        d = (inv.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
        ok, _loc, _nrm, _fi = rm.ray_cast(orig, d, distance=10.0)
        if ok:
            hits.append(rm.name)
    return hits


def _east_edge_sample(
    oname: str,
    y_tgt: float,
    span_y: float = 5.0,
    z_min: float = -0.20,
) -> tuple[float, float, float, float] | None:
    """Devuelve (max_x, y_tgt, tx, ty) del borde este de un brocal o calzada en y_tgt."""
    ob = bpy.data.objects.get(oname)
    if ob is None or ob.type != "MESH" or not ob.data:
        return None
    mw = ob.matrix_world
    pts = [mw @ v.co for v in ob.data.vertices if (mw @ v.co).z > z_min and abs((mw @ v.co).y - y_tgt) <= span_y]
    if len(pts) < 2:
        return None
    lo = [p for p in pts if p.y <= y_tgt]
    hi = [p for p in pts if p.y >= y_tgt]
    max_x_pts = [p for p in pts if abs(p.y - y_tgt) <= 2.5] or pts
    ex = max(p.x for p in max_x_pts)
    if lo and hi:
        p0 = max(lo, key=lambda p: p.x)
        p1 = max(hi, key=lambda p: p.x)
        dx, dy = p1.x - p0.x, p1.y - p0.y
        if math.hypot(dx, dy) < 0.5:
            p0x = sum(p.x for p in lo) / len(lo)
            p0y = sum(p.y for p in lo) / len(lo)
            p1x = sum(p.x for p in hi) / len(hi)
            p1y = sum(p.y for p in hi) / len(hi)
            dx, dy = p1x - p0x, p1y - p0y
    else:
        p_lo = min(pts, key=lambda p: p.y)
        p_hi = max(pts, key=lambda p: p.y)
        dx, dy = p_hi.x - p_lo.x, p_hi.y - p_lo.y
    ln = max(math.hypot(dx, dy), 1e-6)
    tx, ty = dx / ln, dy / ln
    if ty < 0.0:
        tx, ty = -tx, -ty
    return (ex, y_tgt, tx, ty)


def _island_centroid_xy(oname: str, fallback: tuple[float, float]) -> tuple[float, float]:
    ob = bpy.data.objects.get(oname)
    if ob is None or ob.type != "MESH" or not ob.data:
        return fallback
    mw = ob.matrix_world
    top_pts = [mw @ v.co for v in ob.data.vertices if (mw @ v.co).z > 0.10]
    if not top_pts:
        top_pts = [mw @ v.co for v in ob.data.vertices]
    return (sum(p.x for p in top_pts) / len(top_pts), sum(p.y for p in top_pts) / len(top_pts))


def _place_road_signs(
    real_col: bpy.types.Collection,
    tpls: dict[str, bpy.types.Collection],
) -> dict[str, Any]:
    """Coloca señales 3D BlenderKit fuera del brocal/calzada post-TPS mirando al tráfico entrante."""
    road_meshes = [
        o for o in bpy.data.objects
        if o.type == "MESH" and o.data and not o.hide_render
        and o.name.startswith((
            "M3_Av_Aeropuerto_Calzada",
            "M3_Av_Aeropuerto_Ramal",
            "M3_Av_Aeropuerto_Acceso",
            "M3_Av_Hombrillo_",
            "M3_Av_Norte_Brocal_",
            "M3_Av_RSO_Brocal_",
            "INTB_Av_",
            "INTB_YInter_Brocal_",
        ))
    ]

    def _rot_for_speed(tx: float, ty: float) -> float:
        # _Tpl_INTB_BK_Sign_Speed: cara frontal "50" en -Y -> (sin(rz), -cos(rz)) = (-tx, -ty)
        return math.degrees(math.atan2(-tx, ty))

    def _rot_for_giveway(tx: float, ty: float) -> float:
        # _Tpl_INTB_BK_Sign_GiveWay: cara frontal en +X -> (cos(rz), sin(rz)) = (-tx, -ty)
        return math.degrees(math.atan2(-ty, -tx))

    def _push_clear(x: float, y: float, ox: float, oy: float) -> tuple[float, float, list[str]]:
        cx, cy = x, y
        hits = _road_hits_at((cx, cy), road_meshes)
        for _ in range(8):
            if not hits:
                break
            cx += ox * 0.8
            cy += oy * 0.8
            hits = _road_hits_at((cx, cy), road_meshes)
        return cx, cy, hits

    specs: list[tuple[str, str, float, float, float, float, float, float]] = []

    # 1-2) Islas (GiveWay)
    c1 = _island_centroid_xy("M3_Isla_Distribuidor_Oeste_Base", (118.0, -4.0))
    specs.append(("INTB_Sign_sign_giveway_01", "sign_giveway", c1[0] + 0.0, c1[1] + 10.0, Z_ISLAND_TOP, _rot_for_giveway(0.15, 0.99), 0.0, 0.0))
    c2 = _island_centroid_xy("M3_Isla_Gore_SE_Base", (373.5, 435.0))
    specs.append(("INTB_Sign_sign_giveway_02", "sign_giveway", c2[0], c2[1], Z_ISLAND_TOP, _rot_for_giveway(-0.55, -0.84), 0.0, 0.0))

    # 3) GiveWay junto a la nueva barra de ceda el paso en Ramal_SO (Y=179)
    rso_e = _east_edge_sample("M3_Av_RSO_Brocal_D_01", 179.0, span_y=5.0, z_min=-0.20)
    if rso_e:
        ex, ey, tx, ty = rso_e
        rx, ry = ty, -tx
        specs.append(("INTB_Sign_sign_giveway_03", "sign_giveway", ex + rx * 2.40, ey + ry * 2.40, Z_GROUND_Z18, _rot_for_giveway(tx, ty), rx, ry))

    # 4) Speed 50 frente a FoodKart (Y=229, fuera del brocal este Brocal_D_03)
    s4 = _east_edge_sample("M3_Av_Norte_Brocal_D_03", 229.0, span_y=5.0, z_min=-0.20)
    if s4:
        ex, ey, tx, ty = s4
        rx, ry = ty, -tx
        specs.append(("INTB_Sign_sign_speed_04", "sign_speed", ex + rx * 2.45, ey + ry * 2.45, Z_GROUND_Z18, _rot_for_speed(tx, ty), rx, ry))

    # 5) Speed 50 junto a Pradera (Y=315, fuera del brocal este Brocal_D_03)
    s5 = _east_edge_sample("M3_Av_Norte_Brocal_D_03", 315.0, span_y=5.0, z_min=-0.20)
    if s5:
        ex, ey, tx, ty = s5
        rx, ry = ty, -tx
        specs.append(("INTB_Sign_sign_speed_05", "sign_speed", ex + rx * 2.45, ey + ry * 2.45, Z_GROUND_Z18, _rot_for_speed(tx, ty), rx, ry))

    # 6) Speed 50 curva antes de Y_SO (Y=145, fuera del brocal este Brocal_D_02)
    s6 = _east_edge_sample("M3_Av_Norte_Brocal_D_02", 145.0, span_y=5.0, z_min=-0.20)
    if s6:
        ex, ey, tx, ty = s6
        rx, ry = ty, -tx
        specs.append(("INTB_Sign_sign_speed_06", "sign_speed", ex + rx * 2.45, ey + ry * 2.45, Z_GROUND_Z18, _rot_for_speed(tx, ty), rx, ry))

    # 7) Speed 50 curva este Distribuidor Oeste (Y=46, fuera de Calzada_Norte)
    s7 = _east_edge_sample("M3_Av_Aeropuerto_Calzada_Norte", 46.0, span_y=5.5, z_min=-0.025)
    if s7:
        ex, ey, tx, ty = s7
        rx, ry = ty, -tx
        specs.append(("INTB_Sign_sign_speed_07", "sign_speed", ex + rx * 2.85, ey + ry * 2.85, Z_GROUND_Z18, _rot_for_speed(tx, ty), rx, ry))

    placed: list[dict[str, Any]] = []
    total_hits = 0
    for sname, tkey, sx, sy, sz, rdeg, ox, oy in specs:
        if abs(ox) + abs(oy) > 0.1:
            fx, fy, hits = _push_clear(sx, sy, ox, oy)
        else:
            fx, fy, hits = sx, sy, _road_hits_at((sx, sy), road_meshes)
        _spawn_instance(sname, tpls[tkey], real_col, (fx, fy, sz), rdeg, (0.95, 0.95, 0.95))
        total_hits += len(hits)
        print(f"[SIGN CHECK] {sname}: ({fx:.2f},{fy:.2f},{sz:.3f}) rotZ={rdeg:.1f} road_hits={hits}")
        placed.append({"name": sname, "loc": [round(fx, 2), round(fy, 2), round(sz, 3)], "rot_z": round(rdeg, 1), "hits": hits})
    assert total_hits == 0, f"Señales sobre calzada/hombrillo/brocal: {placed}"
    print(f"[SIGN CHECK] OK — {len(placed)} señales, 0 road hits")
    return {"count": len(placed), "road_hits": total_hits, "signs": placed}


def _nudge_props_clear_of_roads(names: list[str]) -> list[str]:
    """Desplaza barreras/hidrantes fuera de la calzada/hombrillo/acceso si se solapan tras TPS."""
    road_meshes = [
        o for o in bpy.data.objects
        if o.type == "MESH" and o.data and not o.hide_render
        and o.name.startswith(("M3_Av_Aeropuerto_", "M3_Av_Hombrillo_", "INTB_Av_"))
    ]
    nudged: list[str] = []
    for nm in names:
        ob = bpy.data.objects.get(nm)
        if ob is None:
            continue
        p = ob.location
        hits = _road_hits_at((p.x, p.y), road_meshes)
        if not hits:
            continue
        # Empujar hacia afuera del eje vial según lado (oeste/este)
        ox, oy = (0.75, -0.66) if p.x > 200.0 or p.y < 100.0 else (-0.85, 0.52)
        if nm == "INTB_Hydrant_02":
            ox, oy = -0.95, 0.30
        nx, ny = p.x, p.y
        for _ in range(10):
            if not hits:
                break
            nx += ox * 0.85
            ny += oy * 0.85
            hits = _road_hits_at((nx, ny), road_meshes)
        ob.location = Vector((nx, ny, p.z))
        nudged.append(f"{nm}:({p.x:.1f},{p.y:.1f})->({nx:.1f},{ny:.1f})")
        print(f"[PROP CHECK] Nudged {nm} -> ({nx:.2f},{ny:.2f}) hits_after={hits}")
    return nudged


def enrich_int_b_realism(slot_m3: bpy.types.Collection, m3_objs: list[bpy.types.Object]) -> dict[str, Any]:
    real_col = make_col("INT_B_Realismo_BK_PBR", parent=slot_m3, link_to_scene=True)

    # 1) Arreglar techos negros de M4_Edif_* (materiales + Z-fighting coplanar en memoria)
    h1_roofs_fixed, coplanar_lifted = _fix_m4_edif_black_roofs()

    # 1a) Abrir HANAGARES_1 de lado y lado en memoria (no toca escena M4)
    h1_open_info = _open_hanagares1_sides()

    # 1b) Separar cotas Z viales + recortar cola sur Ramal_Oeste_Retorno + pulir toda la demarcación vial
    road_z_info = _stagger_road_z_layers()
    y_inter_info, removed_stub_objs = _polish_y_intersection_markings(real_col)
    if removed_stub_objs:
        m3_objs = [o for o in m3_objs if o not in removed_stub_objs]
    dist_north_info = _polish_distribuidor_and_north_split_markings(real_col)

    # 2) Materiales PBR 2K CC0 reales de ambientCG (coordenadas de mundo Position)
    mat_galp_roof = _make_box_pbr_material(
        "Mat_INTB_Galpon_Techo_Corrugado_2K",
        "CorrugatedSteel007A",
        scale=0.32,
        tint_rgb=(0.86, 0.88, 0.90),
        tint_fac=0.32,
        rough_bias=(0.35, 0.58),
        metallic_override=0.45,
        normal_strength=1.15,
        weathering_noise=0.25,
        weathering_scale=0.045,
    )
    mat_galp_wall = _make_box_pbr_material(
        "Mat_INTB_Galpon_Muro_Concreto_2K",
        "Concrete034",
        scale=0.20,
        tint_rgb=(0.82, 0.80, 0.76),
        tint_fac=0.45,
        rough_bias=(0.74, 0.92),
        metallic_override=0.0,
        normal_strength=0.80,
        weathering_noise=0.22,
        weathering_scale=0.06,
    )
    mat_galp_door = _make_box_pbr_material(
        "Mat_INTB_Galpon_Porton_Metal_2K",
        "CorrugatedSteel005",
        scale=0.35,
        tint_rgb=(0.32, 0.35, 0.39),
        tint_fac=0.55,
        rough_bias=(0.32, 0.56),
        metallic_override=0.72,
        normal_strength=0.95,
    )
    mat_meadow = _build_photoreal_coastal_meadow_material("M3_Grama_Silvestre", soil_thresh=0.52, dry_fac=0.45)
    _build_photoreal_coastal_meadow_material("M3_Cesped_Mediana", soil_thresh=0.58, dry_fac=0.35)
    _harmonize_grass_bermuda_ramp()
    asphalt_2k_ok = _upgrade_asphalt_2k()
    parcela_seam_cleaned = _clean_parcela_cesped_seam()
    south_av_info = _build_south_avenue_and_shoulders(real_col)
    verges_seniat_info = _build_front_verges_and_seniat_markings(real_col)
    road_paint_info = _upgrade_road_paint_materials()
    fk_upgraded = _upgrade_foodkart_corrugated()

    # Asignar materiales PBR 2K y ahuecar pretiles sólidos de los 8 galpones contexto este
    galp_roofs_upd = 0
    galp_walls_upd = 0
    galp_doors_upd = 0
    galp_pretiles_hollowed = 0
    for o in m3_objs:
        if o.type != "MESH" or not o.name.startswith("M3_Ctx_Galpon_"):
            continue
        if o.name.endswith("_Techo"):
            o.data.materials.clear()
            o.data.materials.append(mat_galp_roof)
            galp_roofs_upd += 1
        elif "_Porton_" in o.name:
            o.data.materials.clear()
            o.data.materials.append(mat_galp_door)
            galp_doors_upd += 1
        elif o.name.endswith("_Pretil"):
            if _hollow_galpon_pretil(o, 0.45):
                galp_pretiles_hollowed += 1
            o.data.materials.clear()
            o.data.materials.append(mat_galp_wall)
            galp_walls_upd += 1
        elif o.name.endswith("_Zocalo") or "_Banda_" in o.name:
            continue
        else:
            o.data.materials.clear()
            o.data.materials.append(mat_galp_wall)
            galp_walls_upd += 1
    _ = mat_meadow

    # 3) Importar plantillas reales (BlenderKit free + biblioteca local Poly Haven/BK)
    imgs_before = {im.name for im in bpy.data.images}
    tpl_specs: dict[str, tuple[str, Path, float | None]] = {
        "maersk_cont": ("_Tpl_INTB_BK_Maersk_Cont", MOD_M4 / "bk_cargo_container" / "bk_cargo_container.glb", None),
        "ship_cont": ("_Tpl_INTB_BK_Ship_Cont", MOD_INTB / "bk_shipping_container" / "bk_shipping_container.glb", None),
        "cont_40ft": ("_Tpl_INTB_BK_Cont_40ft", MOD_INTB / "bk_container_40ft" / "bk_container_40ft.glb", None),
        "cont_used": ("_Tpl_INTB_BK_Cont_Used", MOD_INTB / "bk_container_used" / "bk_container_used.glb", None),
        "guardhouse": ("_Tpl_INTB_BK_Guardhouse", MOD_INTB / "bk_guardhouse" / "bk_guardhouse.glb", None),
        "ibc_tote": ("_Tpl_INTB_BK_IBC_Tote", MOD_INTB / "bk_ibc_tote" / "bk_ibc_tote.glb", 0.18),
        "rooftop_ac": ("_Tpl_INTB_BK_Rooftop_AC", MOD_INTB / "bk_rooftop_ac" / "bk_rooftop_ac.glb", None),
        "rooftop_vent": ("_Tpl_INTB_BK_Rooftop_Vent", MOD_INTB / "bk_rooftop_vent" / "bk_rooftop_vent.glb", None),
        "box_truck": ("_Tpl_INTB_BK_Box_Truck", MOD_INTB / "bk_box_truck" / "bk_box_truck.glb", None),
        "sign_giveway": ("_Tpl_INTB_BK_Sign_GiveWay", MOD_INTB / "bk_traffic_sign_giveway" / "bk_traffic_sign_giveway.glb", None),
        "sign_speed": ("_Tpl_INTB_BK_Sign_Speed", MOD_INTB / "bk_road_sign_speed" / "bk_road_sign_speed.glb", None),
        "forklift": ("_Tpl_INTB_BK_Forklift", MOD_M4 / "bk_forklift" / "bk_forklift.glb", None),
        "pallet": ("_Tpl_INTB_BK_Pallet", MOD_M4 / "bk_eur_pallet" / "bk_eur_pallet.glb", None),
        "aircon": ("_Tpl_INTB_PH_Aircon", MOD_M4 / "exterior_aircon_unit" / "exterior_aircon_unit_1k.gltf", None),
        "power_box": ("_Tpl_INTB_PH_PowerBox", MOD_M4 / "power_box_01" / "power_box_01_1k.gltf", None),
        "barrier": ("_Tpl_INTB_PH_Barrier", MOD_M4 / "concrete_road_barrier" / "concrete_road_barrier_1k.gltf", None),
        "hydrant": ("_Tpl_INTB_PH_Hydrant", MOD_M4 / "fire_hydrant" / "fire_hydrant_1k.gltf", None),
        "shrub": ("_Tpl_INTB_PH_Shrub", MOD_F360 / "ph_shrub_02" / "shrub_02_2k.gltf", None),
        "grass_tuft": ("_Tpl_INTB_PH_Grass", MOD_F360 / "ph_grass_bermuda_01" / "grass_bermuda_01_2k.gltf", None),
    }
    tpls: dict[str, bpy.types.Collection] = {}
    dims: dict[str, tuple[float, float, float]] = {}
    for key, (tname, fpath, dec_r) in tpl_specs.items():
        c, d = _import_template_collection(tname, fpath, decimate_ratio=dec_r)
        tpls[key] = c
        dims[key] = d
        print(f"[REALISMO TPL] {key:14s} -> {tname} dim=({d[0]:.2f}x{d[1]:.2f}x{d[2]:.2f})")

    # Limpiar hidrante gemelo (_aged) y separar atlas lineales de Poly Haven
    _keep_single_hydrant(tpls["hydrant"])
    shrub_variants = _split_shrub_templates(tpls.pop("shrub"))
    grass_clump = _make_grass_clump_template(tpls.pop("grass_tuft"))
    m_gb = bpy.data.materials.get("grass_bermuda_01")
    if m_gb is not None:
        gb_assigned = 0
        for g_obj in grass_clump.objects:
            if g_obj.type == "MESH" and g_obj.data is not None:
                g_obj.data.materials.clear()
                g_obj.data.materials.append(m_gb)
                gb_assigned += 1
        print(f"[GRASS PRESERVED] grass_bermuda_01 (m3_iter_24) aplicado a {gb_assigned} briznas de {grass_clump.name}")
    tpls["grass_tuft"] = grass_clump
    for si, sc in enumerate(shrub_variants):
        tpls[f"shrub_{chr(97 + si)}"] = sc
    print(f"[REALISMO TPL] hydrant single ({len(tpls['hydrant'].objects)} objs) | shrub split -> {[c.name for c in shrub_variants]} | grass -> {grass_clump.name} ({len(grass_clump.objects)} briznas)")

    counts: dict[str, int] = {}

    def _bump(k: str) -> None:
        counts[k] = counts.get(k, 0) + 1

    # 4) Reemplazar cubos M3_Ctx_Maersk_Cont_* y elevar toda la Zona Industrial Este (Zonas 1..4)
    old_conts = sorted([o for o in m3_objs if o.name.startswith("M3_Ctx_Maersk_Cont_")], key=lambda x: x.name)
    for o in old_conts:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        bpy.data.objects.remove(o, do_unlink=True)
    m3_objs = [o for o in m3_objs if o not in set(old_conts)]

    east_counts = build_east_industrial_zone(real_col, tpls, dims)
    for ek, ev in east_counts.items():
        counts[ek] = counts.get(ek, 0) + ev

    # Podar árboles/arbustos M3/M4 que invadan galpones, galponcitos, Aerocentro o patios de contenedores
    m3_objs, galp_veg_removed = _prune_east_zone_vegetation(m3_objs, real_col=real_col)
    if galp_veg_removed:
        print(f"[FIX EAST VEG] Podados {len(galp_veg_removed)} árboles/arbustos en zona industrial este: {galp_veg_removed[:12]}")

    # 5) Camiones de reparto/carga reales + montacargas + pallets sobre patios de grava (Z=-0.076)
    z_yard = -0.076
    for idx, (cx, cy, rdeg) in enumerate([
        (434.0, 336.0, 82.0),   # Patio central Zona 4
        (382.0, 178.0, 90.0),   # Acceso oeste Drapcom (despejado de edificio)
        (428.0, 127.0, -5.0),   # Patio norte Aerocentro
    ], start=1):
        _spawn_instance(f"INTB_Truck_Real_{idx:02d}", tpls["box_truck"], real_col, (cx, cy, z_yard), rdeg, (1.0, 1.0, 1.0))
        _bump("box_trucks")

    for idx, (cx, cy, rdeg) in enumerate([
        (456.5, 344.0, 88.0),
        (457.5, 362.0, 95.0),
    ], start=1):
        _spawn_instance(f"INTB_Forklift_Real_{idx:02d}", tpls["forklift"], real_col, (cx, cy, z_yard), rdeg, (1.0, 1.0, 1.0))
        _bump("forklifts")

    for idx, (cx, cy, tier, rdeg) in enumerate([
        (452.0, 329.0, 0, 10.0), (452.0, 329.0, 1, 12.0),
        (452.0, 331.0, 0, 4.0),  (412.0, 198.0, 0, 0.0),
        (412.0, 198.0, 1, 2.0),  (414.2, 198.0, 0, 0.0),
    ], start=1):
        _spawn_instance(f"INTB_Pallet_Real_{idx:02d}", tpls["pallet"], real_col, (cx, cy, z_yard + tier * 0.145), rdeg, (1.0, 1.0, 1.0))
        _bump("pallets")

    # 6) Equipos reales BlenderKit de azotea (HVAC / extractores) sobre los galpones alineados
    #    (omite Hotel_Ctx_SO porque INTB_Aero_Oeste ya incluye HVAC/extractores por bahía)
    if CAL_JSON.is_file():
        cal = json.loads(CAL_JSON.read_text(encoding="utf-8"))
        for gk, info in sorted(cal.get("galpon_transforms", {}).items()):
            if gk == "Hotel_Ctx_SO":
                continue
            ro = bpy.data.objects.get(f"M3_Ctx_Galpon_{gk}_Techo")
            if ro is None:
                continue
            mw = ro.matrix_world
            roof_z = max((mw @ Vector(c)).z for c in ro.bound_box)
            dcx, dcy = info["dst_center"]
            dL, dW = info["dst_lw"]
            rot_deg = float(info["dst_rot_deg"])
            rad = math.radians(rot_deg)
            ca, sa = math.cos(rad), math.sin(rad)

            def _roof_hit_z(wx: float, wy: float) -> float:
                inv = mw.inverted()
                orig_l = inv @ Vector((wx, wy, roof_z + 10.0))
                dir_l = (inv.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
                ok, loc_l, _n, _fi = ro.ray_cast(orig_l, dir_l, distance=30.0)
                if ok:
                    return (mw @ loc_l).z - 0.02
                return roof_z

            n_pairs = 4 if dL >= 90.0 else (3 if dL >= 68.0 else 2)
            usable_u = max(8.0, dL - 12.0)
            v_off = max(3.5, min(9.0, dW * 0.24))
            for k in range(n_pairs):
                u = -usable_u * 0.5 + (usable_u * k / max(1, n_pairs - 1))
                # Alternar AC (lado +v) y Extractor Vent (lado -v)
                ax = dcx + u * ca - v_off * sa
                ay = dcy + u * sa + v_off * ca
                _spawn_instance(f"INTB_RoofAC_{gk}_{k+1:02d}", tpls["rooftop_ac"], real_col, (ax, ay, _roof_hit_z(ax, ay)), rot_deg, (2.2, 2.2, 2.2))
                _bump("rooftop_ac")

                vx = dcx + u * ca - (-v_off) * sa
                vy = dcy + u * sa + (-v_off) * ca
                _spawn_instance(f"INTB_RoofVent_{gk}_{k+1:02d}", tpls["rooftop_vent"], real_col, (vx, vy, _roof_hit_z(vx, vy)), rot_deg + 15.0 * k, (1.45, 1.45, 1.45))
                _bump("rooftop_vent")

    # Condensadoras Poly Haven sobre techos de FoodKart (M3_FK_Cont_*)
    for idx, cname in enumerate(("M3_FK_Cont_Este_01", "M3_FK_Cont_Este_02", "M3_FK_Cont_Norte_01", "M3_FK_Cont_Oeste_01"), start=1):
        fo = bpy.data.objects.get(cname)
        if fo is None:
            continue
        mw = fo.matrix_world
        pts = [mw @ Vector(c) for c in fo.bound_box]
        fx = sum(p.x for p in pts) / 8.0
        fy = sum(p.y for p in pts) / 8.0
        fz = max(p.z for p in pts)
        _spawn_instance(f"INTB_FK_Aircon_{idx:02d}", tpls["aircon"], real_col, (fx, fy, fz), 77.53, (0.85, 0.85, 0.85))
        _bump("aircon_units")

    # 7) Señales viales 3D BlenderKit calculadas dinámicamente fuera de brocal/calzada post-TPS
    road_signs_info = _place_road_signs(real_col, tpls)
    counts["traffic_signs"] = counts.get("traffic_signs", 0) + road_signs_info["count"]

    # 8) Barreras viales, cajas eléctricas e hidrantes reales Poly Haven (validados fuera de vía)
    prop_check_names: list[str] = []
    for idx, (bx, by, rdeg) in enumerate([
        (189.0, 62.5, 30.0), (190.6, 63.4, 30.0), (192.2, 64.3, 30.0),
        (268.5, 139.0, 48.0), (270.0, 140.4, 48.0), (271.5, 141.8, 48.0),
    ], start=1):
        nm = f"INTB_Barrier_{idx:02d}"
        _spawn_instance(nm, tpls["barrier"], real_col, (bx, by, Z_GROUND_Z18), rdeg, (1.0, 1.0, 1.0))
        prop_check_names.append(nm)
        _bump("barriers")

    for idx, (px, py, pz, rdeg) in enumerate([
        (278.5, 190.0, -0.045, 77.5), (295.0, 226.5, Z_MEADOW_TOP, 77.5), (388.0, 195.0, Z_GROUND_Z18, 0.0), (206.0, 49.0, Z_GROUND_Z18, 30.0),
    ], start=1):
        _spawn_instance(f"INTB_PowerBox_{idx:02d}", tpls["power_box"], real_col, (px, py, pz), rdeg, (1.1, 1.1, 1.1))
        _bump("power_boxes")

    for idx, (hx, hy, rdeg) in enumerate([
        (282.5, 188.0, 77.5), (286.0, 200.5, 77.5), (171.0, 42.0, 40.0),
    ], start=1):
        nm = f"INTB_Hydrant_{idx:02d}"
        _spawn_instance(nm, tpls["hydrant"], real_col, (hx, hy, Z_GROUND_Z18), rdeg, (1.0, 1.0, 1.0))
        prop_check_names.append(nm)
        _bump("hydrants")

    road_props_nudged = _nudge_props_clear_of_roads(prop_check_names)

    # 9) Arbustos individuales A-D y macollas circulares reales Poly Haven en islas y pradera
    shrub_spots = [
        # Isla Distribuidor Oeste (escala contenida para no invadir calzada)
        (114.5, -18.0, Z_ISLAND_TOP, 0.72, "shrub"),
        (117.5, -10.5, Z_ISLAND_TOP, 1.00, "grass_tuft"),
        (120.5, -2.5, Z_ISLAND_TOP, 0.75, "shrub"),
        (118.0, 6.0, Z_ISLAND_TOP, 1.05, "grass_tuft"),
        (115.5, 13.5, Z_ISLAND_TOP, 0.68, "shrub"),
        (122.0, 12.0, Z_ISLAND_TOP, 0.95, "grass_tuft"),
        # Isla Gore SE
        (373.5, 434.5, Z_ISLAND_TOP, 0.65, "shrub"),
        (375.5, 438.5, Z_ISLAND_TOP, 0.95, "grass_tuft"),
        # Borde este y sur de pradera M3_Grama_Silvestre
        (295.0, 275.0, Z_MEADOW_TOP, 0.92, "shrub"),
        (304.0, 282.0, Z_MEADOW_TOP, 1.15, "grass_tuft"),
        (312.0, 294.0, Z_MEADOW_TOP, 1.05, "shrub"),
        (316.0, 310.0, Z_MEADOW_TOP, 1.15, "grass_tuft"),
        (319.0, 328.0, Z_MEADOW_TOP, 0.95, "shrub"),
        (320.0, 348.0, Z_MEADOW_TOP, 1.20, "grass_tuft"),
        (317.0, 372.0, Z_MEADOW_TOP, 1.08, "shrub"),
        (312.0, 396.0, Z_MEADOW_TOP, 1.15, "grass_tuft"),
        (304.0, 422.0, Z_MEADOW_TOP, 1.00, "shrub"),
        (294.0, 448.0, Z_MEADOW_TOP, 1.20, "grass_tuft"),
        (285.0, 345.0, Z_MEADOW_TOP, 1.10, "grass_tuft"),
        (274.0, 360.0, Z_MEADOW_TOP, 0.98, "shrub"),
        (264.0, 374.0, Z_MEADOW_TOP, 1.10, "grass_tuft"),
        (256.0, 392.0, Z_MEADOW_TOP, 1.02, "shrub"),
        (252.0, 412.0, Z_MEADOW_TOP, 1.15, "grass_tuft"),
        (270.0, 278.0, Z_MEADOW_TOP, 0.92, "shrub"),
        (282.0, 276.0, Z_MEADOW_TOP, 1.10, "grass_tuft"),
    ]
    shrub_keys = [f"shrub_{chr(97 + i)}" for i in range(len(shrub_variants))]
    sh_i = 0
    for idx, (vx, vy, vz, sc, tkey) in enumerate(shrub_spots, start=1):
        actual_key = shrub_keys[sh_i % len(shrub_keys)] if tkey == "shrub" else tkey
        if tkey == "shrub":
            sh_i += 1
        _spawn_instance(f"INTB_Veg_{actual_key}_{idx:02d}", tpls[actual_key], real_col, (vx, vy, vz), (idx * 47.0) % 360.0, (sc, sc, sc))
        _bump("ph_veg_instanced")

    imgs_capped = _verify_new_images_2k(imgs_before)
    t4_opt_info = _optimize_ram_for_t4()

    summary = {
        "realism_upgrade_applied": True,
        "h1_black_roofs_fixed": h1_roofs_fixed,
        "h1_open_sides": h1_open_info,
        "m4_edif_coplanar_roofs_lifted": coplanar_lifted,
        "asphalt_2k_upgraded": asphalt_2k_ok,
        "parcela_cesped_seam_cleaned": parcela_seam_cleaned,
        "south_avenue": south_av_info,
        "front_verges_seniat": verges_seniat_info,
        "foodkart_mats_upgraded": fk_upgraded,
        "galpon_roofs_pbr_2k": galp_roofs_upd,
        "galpon_walls_pbr_2k": galp_walls_upd,
        "galpon_doors_pbr_2k": galp_doors_upd,
        "galpon_pretiles_hollowed": galp_pretiles_hollowed,
        "road_z_stagger": road_z_info,
        "y_intersection_markings": y_inter_info,
        "dist_north_markings": dist_north_info,
        "road_paint": road_paint_info,
        "road_signs": road_signs_info,
        "road_props_nudged": road_props_nudged,
        "east_veg_pruned_count": len(galp_veg_removed),
        "images_capped_to_2k": imgs_capped,
        "t4_optimization": t4_opt_info,
        "template_collections_created": sorted(c.name for c in tpls.values()),
        "instances_counts": counts,
        "total_real_instances": sum(counts.values()),
    }
    print(f"[REALISMO OK] {summary}")
    return summary
