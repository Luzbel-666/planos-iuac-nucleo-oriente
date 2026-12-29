"""
scripts/realismo/mejorar_zona_oeste_arff_y_cerca.py

Reconstrucción realista e idempotente de la zona Oeste / Complejo ARFF (Bomberos)
contigua al Ala Oeste del terminal IUAC (SVBC), según el trazado en rojo marcado
por el usuario en `media_1798507537430_0cdd8834.jpg`:

  1. Cerca perimetral galvanizada auténtica SVBC (zócalo de concreto + postes cada
     ~3.0 m + 3 largueros + malla ciclón romboidal CLIP + brazos a 45° + 3 hilos de
     alambre de púas en el perímetro de seguridad) siguiendo exactamente la traza roja:
       - V0 -> V1: mejora y reemplaza `Estac_Oeste_Cerca_Apron_N` en v = -90.49
         desde (-83.53, -46.67) hasta (-72.82, -106.10), despejando 0.80 m al norte
         de `Contexto_Estac_Oeste_Techo_01` / `Contexto_Pasillo_Curvo` y 3.24 m al
         este del camión `panther` (coincide con foto real `014__VID08_00m00s06`).
       - V1 -> V2 -> V6: tramo principal N-S en u = -91.50 (borde oeste exacto de
         `Asfalto_Explanada_Guardia_Oeste`, 1.02 m libre al oeste de `Cobertizo_Norte`),
         con portón vehicular corredizo/doble hoja de 5.8 m al sur del cobertizo y
         bolardos de seguridad amarillo/negro.
       - V2 -> V3 -> V4 -> V5: bahía escalonada que empalma al milímetro con el
         extremo oeste existente de `Estac_Oeste_Cerca_GSE_Sur` (-17.41, -75.29).
       - V6 -> V7 -> V8 -> V9: cierre sur-oeste que rodea la extensión del borde
         este de `ZonaTech_Z2` y empalma con `ZonaTech_Z2_Cerca` (12.20, -90.50).
     (Se ignora el punto rojo aislado sobre el asfalto.)

  2. Suelo compuesto esculpido 3D con mapas Poly Haven 2K CC0 empaquetados:
       - Reemplaza visualmente la ortofoto borrosa `M4_Terreno_Ortofoto_IUAC_z19`
         dentro del recinto ARFF (recortado limpiamente entre la carretera curva SW,
         el borde sur de la plataforma y u = -91.50, Z ∈ [-0.070, -0.044], >=16 mm
         sobre z19 -0.086 para cero Z-fighting / GATE_3 PASS).
       - Mezcla dual-scale World-space de `sandy_gravel_02` + `sparse_grass` +
         `dry_ground_rocks` + AO de contacto + caminerías/losas de concreto
         `concrete_pavement_03` conectando los edificios, plataforma de la bahía de
         camiones y losa octagonal elevada bajo el gazebo.

  3. Detalle arquitectónico y PBR Poly Haven 2K CC0 en los 7 edificios
     `M4_Edif_ARFF_*` (y acabado concreto claro limpio en `M4_Edif_Tech_Servicios_Oeste`,
     usando suite dedicada `Mat_ARFF_*` para no alterar H1/ZonaTech):
       - `concrete_wall_008` estuco claro arenoso envejecido (elimina el marrón
         oscuro fangoso), `box_profile_metal_sheet` terracota-naranja realista
         (elimina el plástico durazno plano), `corrugated_iron` acero galvanizado,
         `painted_metal_shutter` portones enrollables, vidrio reflectivo oscuro.
       - Marcos de aluminio extruido, parteluces, alféizares y dinteles en todas las
         ventanas (sin calcomanías negras flotantes); cajones de enrollar, marquesinas
         metálicas, bolardos amarillo/negro en las 4 bahías de camiones; remates de
         parapeto, caballetes, canaletas y bajantes pluviales; estructura vista,
         arriostramientos, correas y pináculo del gazebo octagonal; turbinas/ductos
         de techo (preservando `M4_RoofProp_ac_01..03`).

  4. Vegetación instanciada (cero bloat de RAM, shared mesh datablocks):
       - ~220 matas de `grass_medium_01` en parches orgánicos de `sparse_grass`.
       - ~65 arbustos/helechos/calatheas (`_Tpl_Jardinera_Cubica_Bush_Mesh`,
         `_Tpl_Jardinera_Cubica_Fern_Mesh`, `shrub_02`, `shrub_03`,
         `calathea_orbifolia_01`) abrazando bases de muros, gazebo y esquinas de cerca.
       - 4 palmas `_Tpl_Date_Palm_SVBC_Mesh` con rotación/escala variada en el borde SW.

Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS (save atómico, pack_all).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import subprocess
import sys
from pathlib import Path
from typing import Any

WORKSPACE = Path(r"c:\Users\javie\OneDrive\Escritorio\Javier\IUAC\Planos IUAC")
GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
PH_ROOT = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo"
PH_ARFF = PH_ROOT / "arff_west"
MASTER_BLEND = WORKSPACE / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L4.blend"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

SCRIPT_VERSION = "arff_west_v2_20261228"
COL_NAME = "Realismo_Zona_Oeste_ARFF"
PARENT_COL_NAME = "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves"

# Sistema de coordenadas alineado a la grilla del aeropuerto SVBC (10.22° CCW)
#   u = -x*sin(T) + y*cos(T)  -> aumenta hacia el ESTE (terminal / +Y)
#   v =  x*cos(T) + y*sin(T)  -> aumenta hacia el SUR (estacionamiento / +X)
TH_RAD = math.radians(10.22)
COS_T = math.cos(TH_RAD)
SIN_T = math.sin(TH_RAD)


def uv_to_world(u: float, v: float) -> tuple[float, float]:
    return (-u * SIN_T + v * COS_T, u * COS_T + v * SIN_T)


def world_to_uv(wx: float, wy: float) -> tuple[float, float]:
    return (-wx * SIN_T + wy * COS_T, wx * COS_T + wy * SIN_T)


def rot2d(lx: float, ly: float, deg: float) -> tuple[float, float]:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (lx * c - ly * s, lx * s + ly * c)


# Vértices exactos de la cerca perimetral roja (validados en UV aeropuerto -> World XY)
V0_APRON_E = (-83.53, -46.67)     # u=-31.11, v=-90.49 (extremo E de Estac_Oeste_Cerca_Apron_N)
V1_NW_CORNER = uv_to_world(-91.50, -90.49)   # (-72.82, -106.10)  3.24 m libre de panther!
V_GATE_N = uv_to_world(-91.50, -55.80)       # inicio portón vehicular de servicio ARFF (5.8 m)
V_GATE_S = uv_to_world(-91.50, -50.00)       # fin portón vehicular
V2_BAY_NW = uv_to_world(-91.50, -34.90)      # (-18.11, -96.24)
V3_BAY_NE = uv_to_world(-79.45, -34.90)      # (-20.25, -84.38)
V4_BAY_SE = uv_to_world(-79.45, -30.50)      # (-15.92, -83.60)
V5_BAY_E_GSE = (-17.41, -75.29)              # extremo W exacto de Estac_Oeste_Cerca_GSE_Sur!
V6_BOT_W = uv_to_world(-91.50, -19.29)       # (-2.75, -93.47)
V7_BOT_NE = uv_to_world(-83.40, -19.29)      # (-4.19, -85.50)
V8_BOT_SE = uv_to_world(-83.40, -8.88)       # (6.06, -83.65)
V9_BOT_Z2 = (12.20, -90.50)                  # esquina / portón W exacto de ZonaTech_Z2_Cerca!

# Alturas estándar SVBC (idénticas a construir_cerca_perimetral_hangares.py)
RAIL_Z = (0.365, 1.350, 2.445)
POST_TOP_Z = 2.520
MESH_BOT_Z = 0.080
MESH_TOP_Z = 2.445
ARM_LEN = 0.46
BARB_FRACS = (0.33, 0.67, 1.00)

ARFF_BUILDINGS = [
    "M4_Edif_ARFF_Admin",
    "M4_Edif_ARFF_Bahia_Camiones",
    "M4_Edif_ARFF_Cobertizo_Norte",
    "M4_Edif_ARFF_Deposito_Medio",
    "M4_Edif_ARFF_Gazebo_Octagonal",
    "M4_Edif_ARFF_Nave_Naranja",
    "M4_Edif_ARFF_Taller_Norte",
]

# Borde este exacto (max u) de B3_SEG09C_CORR08_Via_SW_SENIAT_Asfalto para recorte limpio
SW_ROAD_EAST_PROFILE = [
    (-90.0, -145.05),
    (-85.0, -146.99),
    (-80.0, -149.44),
    (-75.0, -153.35),
    (-70.0, -155.96),
    (-65.0, -158.67),
    (-60.0, -159.59),
    (-55.0, -160.51),
    (-50.0, -160.73),
    (-45.0, -160.05),
    (-40.0, -158.49),
    (-35.0, -156.13),
    (-30.0, -152.63),
    (-25.0, -150.28),
    (-20.0, -146.61),
    (-15.0, -145.22),
]


def interp_road_east_u(v: float) -> float:
    if v <= SW_ROAD_EAST_PROFILE[0][0]:
        return SW_ROAD_EAST_PROFILE[0][1]
    if v >= SW_ROAD_EAST_PROFILE[-1][0]:
        return SW_ROAD_EAST_PROFILE[-1][1]
    for (v0, u0), (v1, u1) in zip(SW_ROAD_EAST_PROFILE[:-1], SW_ROAD_EAST_PROFILE[1:]):
        if v0 <= v <= v1:
            t = (v - v0) / (v1 - v0)
            return u0 + t * (u1 - u0)
    return -148.0


def _ensure_collection(bpy: Any, name: str, parent_name: str, clear_existing: bool = True) -> Any:
    parent = bpy.data.collections.get(parent_name) or bpy.context.scene.collection
    col = bpy.data.collections.get(name)
    if col is not None and clear_existing:
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    if col is None:
        col = bpy.data.collections.new(name)
    if col.name not in [c.name for c in parent.children]:
        for c in list(bpy.data.collections):
            if col.name in [ch.name for ch in c.children]:
                c.children.unlink(col)
        if col.name in [ch.name for ch in bpy.context.scene.collection.children]:
            bpy.context.scene.collection.children.unlink(col)
        parent.children.link(col)
    col.hide_viewport = False
    col.hide_render = False
    return col


def _link_obj(col: Any, obj: Any) -> None:
    if obj.name not in col.objects:
        col.objects.link(obj)


def _spec_input(bsdf: Any) -> Any:
    return bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")


def _mix_rgba_inputs(node: Any) -> tuple[Any, Any]:
    rgba_in = [s for s in node.inputs if s.type == "RGBA"]
    return rgba_in[0], rgba_in[1]


def _mix_rgba_output(node: Any) -> Any:
    return [s for s in node.outputs if s.type == "RGBA"][0]


def _load_packed_image(bpy: Any, path: Path, colorspace: str) -> Any:
    if not path.is_file():
        raise FileNotFoundError(f"Falta textura Poly Haven 2K: {path}")
    img_name = path.name
    old = bpy.data.images.get(img_name)
    if old is not None:
        # Si ya está empaquetada con el mismo nombre, reutilizar
        if old.packed_file is not None and old.filepath.endswith(img_name):
            old.colorspace_settings.name = colorspace
            return old
        bpy.data.images.remove(old, do_unlink=True)
    im = bpy.data.images.load(str(path), check_existing=False)
    im.name = img_name
    im.colorspace_settings.name = colorspace
    im.pack()
    return im


def _new_material(bpy: Any, name: str) -> tuple[Any, Any, Any, Any]:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (820, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (500, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat, nt, bsdf, out


def _make_simple_mat(
    bpy: Any,
    name: str,
    rgba: tuple[float, float, float, float],
    rough: float = 0.5,
    met: float = 0.0,
    spec: float = 0.5,
) -> Any:
    mat, _, bsdf, _ = _new_material(bpy, name)
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = met
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = spec
    return mat


def _build_box_mapped_ph_mat(
    bpy: Any,
    name: str,
    pack_dir: Path,
    prefix: str,
    scale: float,
    tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
    tint_strength: float = 0.45,
    val_mult: float = 1.0,
    sat_mult: float = 1.0,
    metallic_val: float | None = None,
    use_metal_map: bool = False,
    rough_range: tuple[float, float] = (0.35, 0.85),
    normal_strength: float = 0.9,
    ao_strength: float = 0.35,
    spec_val: float = 0.45,
    base_dirt_z: float | None = None,
) -> Any:
    """Material PBR box-projected 2K Poly Haven (sin necesidad de UVs perfectas en cajas)."""
    mat, nt, bsdf, _ = _new_material(bpy, name)
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = spec_val

    diff_p = pack_dir / f"{prefix}_diffuse_2k.jpg"
    if not diff_p.is_file():
        diff_p = pack_dir / f"{prefix}_diff_2k.jpg"
    nor_p = pack_dir / f"{prefix}_nor_gl_2k.jpg"
    rough_p = pack_dir / f"{prefix}_rough_2k.jpg"
    ao_p = pack_dir / f"{prefix}_ao_2k.jpg"
    met_p = pack_dir / f"{prefix}_metal_2k.jpg"

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-960, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-740, 0)
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    def _tex(path: Path, cs: str, loc: tuple[int, int]) -> Any:
        n = nt.nodes.new("ShaderNodeTexImage")
        n.location = loc
        n.image = _load_packed_image(bpy, path, cs)
        n.projection = "BOX"
        n.projection_blend = 0.22
        nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])
        return n

    tex_d = _tex(diff_p, "sRGB", (-480, 280))
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.location = (-200, 280)
    hsv.inputs["Saturation"].default_value = sat_mult
    hsv.inputs["Value"].default_value = val_mult
    nt.links.new(tex_d.outputs["Color"], hsv.inputs["Color"])

    cur_col = hsv.outputs["Color"]
    if tint_strength > 0.0:
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        mx.blend_type = "MULTIPLY"
        mx.location = (0, 280)
        mx.inputs["Factor"].default_value = tint_strength
        a_in, b_in = _mix_rgba_inputs(mx)
        nt.links.new(cur_col, a_in)
        b_in.default_value = (tint[0], tint[1], tint[2], 1.0)
        cur_col = _mix_rgba_output(mx)

    if ao_p.is_file() and ao_strength > 0.0:
        tex_ao = _tex(ao_p, "Non-Color", (-480, 40))
        mx_ao = nt.nodes.new("ShaderNodeMix")
        mx_ao.data_type = "RGBA"
        mx_ao.blend_type = "MULTIPLY"
        mx_ao.location = (180, 260)
        mx_ao.inputs["Factor"].default_value = ao_strength
        a_in, b_in = _mix_rgba_inputs(mx_ao)
        nt.links.new(cur_col, a_in)
        nt.links.new(tex_ao.outputs["Color"], b_in)
        cur_col = _mix_rgba_output(mx_ao)

    # Suciedad/humedad sutil cerca del suelo (contacto fotorrealista con zócalo)
    if base_dirt_z is not None:
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.location = (-480, 520)
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep.location = (-280, 520)
        nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])
        mrz = nt.nodes.new("ShaderNodeMapRange")
        mrz.location = (-80, 520)
        mrz.clamp = True
        mrz.inputs["From Min"].default_value = -0.05
        mrz.inputs["From Max"].default_value = base_dirt_z
        mrz.inputs["To Min"].default_value = 0.28
        mrz.inputs["To Max"].default_value = 0.0
        nt.links.new(sep.outputs["Z"], mrz.inputs["Value"])
        mxd = nt.nodes.new("ShaderNodeMix")
        mxd.data_type = "RGBA"
        mxd.blend_type = "MULTIPLY"
        mxd.location = (300, 320)
        nt.links.new(mrz.outputs["Result"], mxd.inputs["Factor"])
        a_in, b_in = _mix_rgba_inputs(mxd)
        nt.links.new(cur_col, a_in)
        b_in.default_value = (0.56, 0.51, 0.43, 1.0)
        cur_col = _mix_rgba_output(mxd)

    # AO geométrico real de Cycles (distancia corta para grietas/marcos)
    ao_node = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao_node.location = (180, 500)
    ao_node.samples = 1
    ao_node.inputs["Distance"].default_value = 0.9
    mx_gao = nt.nodes.new("ShaderNodeMix")
    mx_gao.data_type = "RGBA"
    mx_gao.blend_type = "MULTIPLY"
    mx_gao.location = (340, 220)
    mx_gao.inputs["Factor"].default_value = 0.26
    a_in, b_in = _mix_rgba_inputs(mx_gao)
    nt.links.new(cur_col, a_in)
    nt.links.new(ao_node.outputs["AO"], b_in)
    nt.links.new(_mix_rgba_output(mx_gao), bsdf.inputs["Base Color"])

    if rough_p.is_file():
        tex_r = _tex(rough_p, "Non-Color", (-480, -200))
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (-140, -200)
        mr.clamp = True
        mr.inputs["To Min"].default_value = rough_range[0]
        mr.inputs["To Max"].default_value = rough_range[1]
        nt.links.new(tex_r.outputs["Color"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.5 * (rough_range[0] + rough_range[1])

    if use_metal_map and met_p.is_file():
        tex_m = _tex(met_p, "Non-Color", (-480, -440))
        mrm = nt.nodes.new("ShaderNodeMapRange")
        mrm.location = (-140, -440)
        mrm.clamp = True
        mrm.inputs["To Min"].default_value = 0.08 if metallic_val is None else metallic_val * 0.45
        mrm.inputs["To Max"].default_value = 0.72 if metallic_val is None else metallic_val
        nt.links.new(tex_m.outputs["Color"], mrm.inputs["Value"])
        nt.links.new(mrm.outputs["Result"], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Metallic"].default_value = metallic_val or 0.0

    if nor_p.is_file():
        tex_n = _tex(nor_p, "Non-Color", (-480, -680))
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (80, -680)
        nm.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _build_arff_ground_shader(bpy: Any) -> Any:
    """Shader multi-capa World-space Poly Haven 2K CC0 (sandy_gravel_02 + sparse_grass + dry_ground_rocks)."""
    mat, nt, bsdf, _ = _new_material(bpy, "Mat_ARFF_Suelo_Compuesto_PH2K")
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.30

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1450, 0)

    def _dual_scale_layer(pack: str, s1: float, s2: float, y_off: int) -> tuple[Any, Any, Any]:
        pdir = PH_ARFF / pack
        mp1 = nt.nodes.new("ShaderNodeMapping")
        mp1.location = (-1160, y_off + 90)
        mp1.inputs["Scale"].default_value = (s1, s1, s1)
        nt.links.new(geom.outputs["Position"], mp1.inputs["Vector"])

        mp2 = nt.nodes.new("ShaderNodeMapping")
        mp2.location = (-1160, y_off - 90)
        mp2.inputs["Scale"].default_value = (s2, s2, s2)
        mp2.inputs["Rotation"].default_value = (0.0, 0.0, 0.61)
        nt.links.new(geom.outputs["Position"], mp2.inputs["Vector"])

        td1 = nt.nodes.new("ShaderNodeTexImage")
        td1.location = (-900, y_off + 120)
        td1.image = _load_packed_image(bpy, pdir / f"{pack}_diffuse_2k.jpg", "sRGB")
        nt.links.new(mp1.outputs["Vector"], td1.inputs["Vector"])

        td2 = nt.nodes.new("ShaderNodeTexImage")
        td2.location = (-900, y_off - 120)
        td2.image = _load_packed_image(bpy, pdir / f"{pack}_diffuse_2k.jpg", "sRGB")
        nt.links.new(mp2.outputs["Vector"], td2.inputs["Vector"])

        # Blend anti-tiling
        ns_at = nt.nodes.new("ShaderNodeTexNoise")
        ns_at.location = (-900, y_off - 320)
        ns_at.inputs["Scale"].default_value = 0.09
        ns_at.inputs["Detail"].default_value = 3.0
        nt.links.new(geom.outputs["Position"], ns_at.inputs["Vector"])

        mxd = nt.nodes.new("ShaderNodeMix")
        mxd.data_type = "RGBA"
        mxd.location = (-600, y_off + 60)
        nt.links.new(ns_at.outputs["Fac"], mxd.inputs["Factor"])
        a_in, b_in = _mix_rgba_inputs(mxd)
        nt.links.new(td1.outputs["Color"], a_in)
        nt.links.new(td2.outputs["Color"], b_in)

        tr = nt.nodes.new("ShaderNodeTexImage")
        tr.location = (-900, y_off - 540)
        tr.image = _load_packed_image(bpy, pdir / f"{pack}_rough_2k.jpg", "Non-Color")
        nt.links.new(mp1.outputs["Vector"], tr.inputs["Vector"])

        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.location = (-900, y_off - 760)
        tn.image = _load_packed_image(bpy, pdir / f"{pack}_nor_gl_2k.jpg", "Non-Color")
        nt.links.new(mp1.outputs["Vector"], tn.inputs["Vector"])

        return _mix_rgba_output(mxd), tr.outputs["Color"], tn.outputs["Color"]

    sg_c, sg_r, sg_n = _dual_scale_layer("sandy_gravel_02", 0.24, 0.068, 700)
    gr_c, gr_r, gr_n = _dual_scale_layer("sparse_grass", 0.28, 0.085, -180)
    rk_c, rk_r, rk_n = _dual_scale_layer("dry_ground_rocks", 0.26, 0.072, -1060)

    # Máscara orgánica de grama (parches ricos de oliva tropical en ~45% del recinto y bordes)
    ns_g = nt.nodes.new("ShaderNodeTexNoise")
    ns_g.location = (-560, 220)
    ns_g.inputs["Scale"].default_value = 0.058
    ns_g.inputs["Detail"].default_value = 7.0
    ns_g.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], ns_g.inputs["Vector"])

    # Sesgo suave hacia el SW (más verde hacia Gazebo/carretera, manteniendo parches en todo el patio)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-780, 340)
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])
    mr_y = nt.nodes.new("ShaderNodeMapRange")
    mr_y.location = (-580, 380)
    mr_y.clamp = True
    mr_y.inputs["From Min"].default_value = -156.0
    mr_y.inputs["From Max"].default_value = -102.0
    mr_y.inputs["To Min"].default_value = 0.24
    mr_y.inputs["To Max"].default_value = 0.02
    nt.links.new(sep.outputs["Y"], mr_y.inputs["Value"])

    add_g = nt.nodes.new("ShaderNodeMath")
    add_g.operation = "ADD"
    add_g.location = (-360, 260)
    nt.links.new(ns_g.outputs["Fac"], add_g.inputs[0])
    nt.links.new(mr_y.outputs["Result"], add_g.inputs[1])

    mr_gm = nt.nodes.new("ShaderNodeMapRange")
    mr_gm.location = (-180, 260)
    mr_gm.clamp = True
    mr_gm.inputs["From Min"].default_value = 0.40
    mr_gm.inputs["From Max"].default_value = 0.60
    mr_gm.inputs["To Min"].default_value = 0.0
    mr_gm.inputs["To Max"].default_value = 1.0
    nt.links.new(add_g.outputs["Value"], mr_gm.inputs["Value"])

    # Máscara de roca/tierra compactada seca
    ns_rk = nt.nodes.new("ShaderNodeTexNoise")
    ns_rk.location = (-360, -260)
    ns_rk.inputs["Scale"].default_value = 0.11
    ns_rk.inputs["Detail"].default_value = 5.0
    nt.links.new(geom.outputs["Position"], ns_rk.inputs["Vector"])
    mr_rk = nt.nodes.new("ShaderNodeMapRange")
    mr_rk.location = (-180, -260)
    mr_rk.clamp = True
    mr_rk.inputs["From Min"].default_value = 0.48
    mr_rk.inputs["From Max"].default_value = 0.72
    nt.links.new(ns_rk.outputs["Fac"], mr_rk.inputs["Value"])

    # Blend colores: sandy_gravel -> sparse_grass -> dry_ground_rocks
    mx1 = nt.nodes.new("ShaderNodeMix")
    mx1.data_type = "RGBA"
    mx1.location = (20, 260)
    nt.links.new(mr_gm.outputs["Result"], mx1.inputs["Factor"])
    a1, b1 = _mix_rgba_inputs(mx1)
    nt.links.new(sg_c, a1)
    nt.links.new(gr_c, b1)

    mx2 = nt.nodes.new("ShaderNodeMix")
    mx2.data_type = "RGBA"
    mx2.location = (200, 220)
    nt.links.new(mr_rk.outputs["Result"], mx2.inputs["Factor"])
    a2, b2 = _mix_rgba_inputs(mx2)
    nt.links.new(_mix_rgba_output(mx1), a2)
    nt.links.new(rk_c, b2)

    # Tinte cálido-terroso realista (evita arena pálida plástica) + AO de contacto
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.location = (360, 220)
    hsv.inputs["Saturation"].default_value = 0.96
    hsv.inputs["Value"].default_value = 0.68
    nt.links.new(_mix_rgba_output(mx2), hsv.inputs["Color"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.location = (200, 440)
    ao.samples = 1
    ao.inputs["Distance"].default_value = 2.0
    mx_ao = nt.nodes.new("ShaderNodeMix")
    mx_ao.data_type = "RGBA"
    mx_ao.blend_type = "MULTIPLY"
    mx_ao.location = (380, 400)
    mx_ao.inputs["Factor"].default_value = 0.42
    aa, ba = _mix_rgba_inputs(mx_ao)
    nt.links.new(hsv.outputs["Color"], aa)
    nt.links.new(ao.outputs["AO"], ba)
    nt.links.new(_mix_rgba_output(mx_ao), bsdf.inputs["Base Color"])

    # Roughness
    mr1 = nt.nodes.new("ShaderNodeMix")
    mr1.data_type = "FLOAT"
    mr1.location = (20, -120)
    nt.links.new(mr_gm.outputs["Result"], mr1.inputs["Factor"])
    nt.links.new(sg_r, mr1.inputs["A"])
    nt.links.new(gr_r, mr1.inputs["B"])

    mr2 = nt.nodes.new("ShaderNodeMix")
    mr2.data_type = "FLOAT"
    mr2.location = (200, -120)
    nt.links.new(mr_rk.outputs["Result"], mr2.inputs["Factor"])
    nt.links.new(mr1.outputs["Result"], mr2.inputs["A"])
    nt.links.new(rk_r, mr2.inputs["B"])

    rmap = nt.nodes.new("ShaderNodeMapRange")
    rmap.location = (360, -120)
    rmap.clamp = True
    rmap.inputs["To Min"].default_value = 0.78
    rmap.inputs["To Max"].default_value = 0.96
    nt.links.new(mr2.outputs["Result"], rmap.inputs["Value"])
    nt.links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])

    # Normal blend
    mn1 = nt.nodes.new("ShaderNodeMix")
    mn1.data_type = "RGBA"
    mn1.location = (20, -380)
    nt.links.new(mr_gm.outputs["Result"], mn1.inputs["Factor"])
    an1, bn1 = _mix_rgba_inputs(mn1)
    nt.links.new(sg_n, an1)
    nt.links.new(gr_n, bn1)

    mn2 = nt.nodes.new("ShaderNodeMix")
    mn2.data_type = "RGBA"
    mn2.location = (200, -380)
    nt.links.new(mr_rk.outputs["Result"], mn2.inputs["Factor"])
    an2, bn2 = _mix_rgba_inputs(mn2)
    nt.links.new(_mix_rgba_output(mn1), an2)
    nt.links.new(rk_n, bn2)

    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.location = (360, -380)
    nm.inputs["Strength"].default_value = 1.05
    nt.links.new(_mix_rgba_output(mn2), nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _build_arff_materials(bpy: Any) -> dict[str, Any]:
    """Crea la suite dedicada Mat_ARFF_* con mapas Poly Haven 2K CC0 empaquetados."""
    mats: dict[str, Any] = {}

    mats["Muro_Concreto"] = _build_box_mapped_ph_mat(
        bpy, "Mat_ARFF_Muro_Concreto",
        PH_ARFF / "concrete_wall_008", "concrete_wall_008",
        scale=0.34, tint=(0.95, 0.92, 0.86), tint_strength=0.35,
        val_mult=1.38, sat_mult=0.52, metallic_val=0.0,
        rough_range=(0.78, 0.94), normal_strength=0.72, ao_strength=0.38,
        spec_val=0.28, base_dirt_z=0.95,
    )
    mats["Zocalo_Oscuro"] = _build_box_mapped_ph_mat(
        bpy, "Mat_ARFF_Zocalo_Oscuro",
        PH_ARFF / "concrete_wall_008", "concrete_wall_008",
        scale=0.42, tint=(0.24, 0.26, 0.29), tint_strength=0.82,
        val_mult=0.68, sat_mult=0.55, metallic_val=0.0,
        rough_range=(0.78, 0.94), normal_strength=0.80, ao_strength=0.45,
        spec_val=0.28, base_dirt_z=0.55,
    )
    mats["Techo_Losa_Blanca"] = _build_box_mapped_ph_mat(
        bpy, "Mat_ARFF_Techo_Losa_Blanca",
        PH_ARFF / "concrete_wall_008", "concrete_wall_008",
        scale=0.26, tint=(0.76, 0.75, 0.72), tint_strength=0.50,
        val_mult=1.08, sat_mult=0.52, metallic_val=0.0,
        rough_range=(0.74, 0.92), normal_strength=0.78, ao_strength=0.35,
        spec_val=0.32,
    )
    mats["Techo_Naranja_Metal"] = _build_box_mapped_ph_mat(
        bpy, "Mat_ARFF_Techo_Naranja_Metal",
        PH_ARFF / "box_profile_metal_sheet", "box_profile_metal_sheet",
        scale=0.52, tint=(0.92, 0.36, 0.10), tint_strength=0.92,
        val_mult=1.65, sat_mult=0.12, metallic_val=0.28, use_metal_map=False,
        rough_range=(0.40, 0.62), normal_strength=1.25, ao_strength=0.18,
        spec_val=0.48,
    )
    mats["Techo_Gris_Metal"] = _build_box_mapped_ph_mat(
        bpy, "Mat_ARFF_Techo_Gris_Metal",
        PH_ARFF / "corrugated_iron", "corrugated_iron",
        scale=0.50, tint=(0.62, 0.65, 0.68), tint_strength=0.55,
        val_mult=0.94, sat_mult=0.55, metallic_val=0.62, use_metal_map=True,
        rough_range=(0.32, 0.56), normal_strength=1.10, ao_strength=0.20,
        spec_val=0.60,
    )
    mats["Porton_Metal"] = _build_box_mapped_ph_mat(
        bpy, "Mat_ARFF_Porton_Metal",
        PH_ARFF / "painted_metal_shutter", "painted_metal_shutter",
        scale=0.58, tint=(0.72, 0.75, 0.78), tint_strength=0.50,
        val_mult=0.98, sat_mult=0.45, metallic_val=0.36,
        rough_range=(0.36, 0.58), normal_strength=1.15, ao_strength=0.20,
        spec_val=0.52,
    )
    # Franja institucional roja ARFF (bomberos) satinada con ligera textura de estuco
    mat_fr, nt_fr, bsdf_fr, _ = _new_material(bpy, "Mat_ARFF_Franja_Roja")
    bsdf_fr.inputs["Base Color"].default_value = (0.56, 0.055, 0.045, 1.0)
    bsdf_fr.inputs["Roughness"].default_value = 0.42
    bsdf_fr.inputs["Metallic"].default_value = 0.06
    sp = _spec_input(bsdf_fr)
    if sp is not None:
        sp.default_value = 0.55
    ns = nt_fr.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 22.0
    ns.inputs["Detail"].default_value = 5.0
    bm = nt_fr.nodes.new("ShaderNodeBump")
    bm.inputs["Strength"].default_value = 0.06
    bm.inputs["Distance"].default_value = 0.008
    nt_fr.links.new(ns.outputs["Fac"], bm.inputs["Height"])
    nt_fr.links.new(bm.outputs["Normal"], bsdf_fr.inputs["Normal"])
    mats["Franja_ARFF"] = mat_fr

    # Vidrio arquitectónico reflectivo azul-gris oscuro (no espejo beige plano!)
    mat_gl, nt_gl, bsdf_gl, _ = _new_material(bpy, "Mat_ARFF_Vidrio_Oscuro")
    bsdf_gl.inputs["Base Color"].default_value = (0.012, 0.025, 0.044, 1.0)
    bsdf_gl.inputs["Roughness"].default_value = 0.055
    bsdf_gl.inputs["Metallic"].default_value = 0.08
    sp = _spec_input(bsdf_gl)
    if sp is not None:
        sp.default_value = 0.45
    if "Coat Weight" in bsdf_gl.inputs:
        bsdf_gl.inputs["Coat Weight"].default_value = 0.0
    elif "Clearcoat" in bsdf_gl.inputs:
        bsdf_gl.inputs["Clearcoat"].default_value = 0.0
    geom = nt_gl.nodes.new("ShaderNodeNewGeometry")
    ns_gl = nt_gl.nodes.new("ShaderNodeTexNoise")
    ns_gl.inputs["Scale"].default_value = 0.85
    ns_gl.inputs["Detail"].default_value = 2.0
    nt_gl.links.new(geom.outputs["Position"], ns_gl.inputs["Vector"])
    bm_gl = nt_gl.nodes.new("ShaderNodeBump")
    bm_gl.inputs["Strength"].default_value = 0.022
    bm_gl.inputs["Distance"].default_value = 0.01
    nt_gl.links.new(ns_gl.outputs["Fac"], bm_gl.inputs["Height"])
    nt_gl.links.new(bm_gl.outputs["Normal"], bsdf_gl.inputs["Normal"])
    mats["Vidrio_Oscuro"] = mat_gl

    # Materiales auxiliares arquitectónicos
    mats["Aluminio_Oscuro"] = _make_simple_mat(
        bpy, "Mat_ARFF_Aluminio_Oscuro", (0.10, 0.11, 0.125, 1.0), rough=0.32, met=0.78, spec=0.65
    )
    mats["Acero_Galv"] = _make_simple_mat(
        bpy, "Mat_ARFF_Acero_Galvanizado", (0.50, 0.52, 0.55, 1.0), rough=0.36, met=0.76, spec=0.62
    )
    mats["Bolardo_Amarillo"] = _make_simple_mat(
        bpy, "Mat_ARFF_Bolardo_Amarillo", (0.86, 0.62, 0.03, 1.0), rough=0.36, met=0.05, spec=0.52
    )
    mats["Bolardo_Negro"] = _make_simple_mat(
        bpy, "Mat_ARFF_Bolardo_Negro", (0.04, 0.042, 0.045, 1.0), rough=0.45, met=0.10, spec=0.45
    )
    mats["Luz_LED"] = _make_simple_mat(
        bpy, "Mat_ARFF_Luz_LED_Blanco", (0.90, 0.93, 0.96, 1.0), rough=0.22, met=0.05, spec=0.6
    )

    # Concreto de caminerías y plataformas (Poly Haven 2K concrete_pavement_03)
    mats["Concreto_Losa"] = _build_box_mapped_ph_mat(
        bpy, "Mat_ARFF_Concreto_Losa_PH2K",
        PH_ROOT / "concrete_pavement_03", "concrete_pavement_03",
        scale=0.30, tint=(0.90, 0.88, 0.84), tint_strength=0.35,
        val_mult=1.02, sat_mult=0.78, metallic_val=0.0,
        rough_range=(0.74, 0.93), normal_strength=0.95, ao_strength=0.38,
        spec_val=0.32,
    )
    mats["Suelo_Compuesto"] = _build_arff_ground_shader(bpy)

    # Reutilizar materiales auténticos de cerca perimetral SVBC
    for k, mn, fallback in [
        ("Cerca_Galv", "Mat_Cerca_Airside_Acero_Galv", ((0.56, 0.58, 0.60, 1.0), 0.36, 0.78)),
        ("Cerca_Zocalo", "Mat_Cerca_Airside_Zocalo_Concreto", ((0.38, 0.37, 0.34, 1.0), 0.88, 0.0)),
        ("Cerca_Puas", "Mat_Cerca_Airside_Alambre_Puas", ((0.30, 0.32, 0.34, 1.0), 0.35, 0.88)),
    ]:
        m = bpy.data.materials.get(mn)
        if m is None:
            m = _make_simple_mat(bpy, mn, fallback[0], fallback[1], fallback[2])
        mats[k] = m

    m_malla = bpy.data.materials.get("Mat_Cerca_Airside_Malla_Ciclon")
    if m_malla is None:
        m_malla = _make_chainlink_mat(bpy)
    elif hasattr(m_malla, "blend_method"):
        m_malla.blend_method = "CLIP"
    mats["Cerca_Malla"] = m_malla
    return mats


def _make_chainlink_mat(bpy: Any) -> Any:
    mat, nt, bsdf, _ = _new_material(bpy, "Mat_Cerca_Airside_Malla_Ciclon")
    bsdf.inputs["Base Color"].default_value = (0.18, 0.19, 0.20, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.52
    bsdf.inputs["Roughness"].default_value = 0.48
    uv = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(45.0))
    mp.inputs["Scale"].default_value = (9.5, 9.5, 1.0)
    nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])
    brk = nt.nodes.new("ShaderNodeTexBrick")
    brk.offset = 0.0
    brk.inputs["Scale"].default_value = 1.0
    brk.inputs["Brick Width"].default_value = 0.85
    brk.inputs["Row Height"].default_value = 0.85
    brk.inputs["Mortar Size"].default_value = 0.048
    brk.inputs["Mortar Smooth"].default_value = 0.01
    brk.inputs["Color1"].default_value = (0.0, 0.0, 0.0, 1.0)
    brk.inputs["Color2"].default_value = (0.0, 0.0, 0.0, 1.0)
    brk.inputs["Mortar"].default_value = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(mp.outputs["Vector"], brk.inputs["Vector"])
    nt.links.new(brk.outputs["Fac"], bsdf.inputs["Alpha"])
    if hasattr(mat, "blend_method"):
        mat.blend_method = "CLIP"
    return mat


def _bm_to_obj(bpy: Any, col: Any, name: str, bm: Any, mat: Any) -> Any:
    import bmesh

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    obj.data.materials.append(mat)
    _link_obj(col, obj)
    return obj


def _add_tube(bm: Any, p_a: tuple[float, float, float], p_b: tuple[float, float, float], radius: float, segs: int = 8) -> None:
    import bmesh
    from mathutils import Matrix, Vector

    va, vb = Vector(p_a), Vector(p_b)
    dv = vb - va
    L = dv.length
    if L < 1e-4:
        return
    mid = (va + vb) * 0.5
    rot = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized()).to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=L
    )
    bmesh.ops.transform(bm, matrix=Matrix.Translation(mid) @ rot, verts=ret["verts"])


def _add_box_seg(bm: Any, ax: float, ay: float, bx: float, by: float, hw: float, z0: float, z1: float) -> None:
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy)
    if L < 1e-4:
        return
    nx, ny = -dy / L * hw, dx / L * hw
    pts = [
        (ax - nx, ay - ny, z0), (ax + nx, ay + ny, z0), (bx + nx, by + ny, z0), (bx - nx, by - ny, z0),
        (ax - nx, ay - ny, z1), (ax + nx, ay + ny, z1), (bx + nx, by + ny, z1), (bx - nx, by - ny, z1),
    ]
    vs = [bm.verts.new(p) for p in pts]
    for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([vs[k] for k in f])


def _add_local_box(bm: Any, cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, mat_xf: Any | None = None) -> None:
    import bmesh
    from mathutils import Matrix

    ret = bmesh.ops.create_cube(bm, size=1.0)
    m = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
    if mat_xf is not None:
        m = mat_xf @ m
    bmesh.ops.transform(bm, matrix=m, verts=ret["verts"])


def _add_chainlink_panel(bm: Any, uv_layer: Any, ax: float, ay: float, bx: float, by: float, z0: float, z1: float, u_start: float) -> float:
    L = math.hypot(bx - ax, by - ay)
    if L < 1e-4:
        return u_start
    h = z1 - z0
    v0 = bm.verts.new((ax, ay, z0))
    v1 = bm.verts.new((bx, by, z0))
    v2 = bm.verts.new((bx, by, z1))
    v3 = bm.verts.new((ax, ay, z1))
    f = bm.faces.new((v0, v1, v2, v3))
    for loop, uv in zip(f.loops, ((u_start, 0.0), (u_start + L, 0.0), (u_start + L, h), (u_start, h))):
        loop[uv_layer].uv = uv
    return u_start + L


def _ground_z_approx(wx: float, wy: float) -> float:
    """Altura base del suelo en el área de la cerca (-0.035 en asfalto/apron, -0.055 en compound)."""
    u, v = world_to_uv(wx, wy)
    if u < -91.52 and v > -86.5:
        return -0.058
    return -0.036


def _build_perimeter_fence(bpy: Any, col: Any, mats: dict[str, Any]) -> dict[str, Any]:
    """Construye la cerca perimetral exacta marcada en rojo y oculta el duplicado del apron."""
    import bmesh

    # Desactivar en render la cerca vieja Estac_Oeste_Cerca_Apron_N (reemplazada limpiamente en V0->V1)
    hidden_old = []
    for old_nm in ("Estac_Oeste_Cerca_Apron_N_Postes_Rieles", "Estac_Oeste_Cerca_Apron_N_Malla_Ciclon"):
        o = bpy.data.objects.get(old_nm)
        if o is not None:
            o.hide_render = True
            o.hide_viewport = True
            hidden_old.append(old_nm)

    bm_steel = bmesh.new()
    bm_malla = bmesh.new()
    uv_malla = bm_malla.loops.layers.uv.new("UVMap")
    bm_curb = bmesh.new()
    bm_barb = bmesh.new()
    bm_bol_y = bmesh.new()
    bm_bol_k = bmesh.new()

    u_acc = 0.0
    total_posts = 0
    total_len = 0.0

    def add_seg(
        pa: tuple[float, float],
        pb: tuple[float, float],
        barb_side: float = 1.0,
        with_barb: bool = True,
        spacing: float = 3.05,
        skip_start: bool = False,
        skip_end: bool = False,
        rail_z: tuple[float, ...] = RAIL_Z,
        post_top: float = POST_TOP_Z,
        mesh_top: float = MESH_TOP_Z,
    ) -> None:
        nonlocal u_acc, total_posts, total_len
        ax, ay = pa
        bx, by = pb
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        if L < 0.05:
            return
        total_len += L
        ux, uy = dx / L, dy / L
        # normal derecha (+1) o izquierda (-1)
        nx, ny = (uy * barb_side, -ux * barb_side)
        n_sp = max(2, int(round(L / spacing)))
        prev = None
        for k in range(n_sp + 1):
            t = k / n_sp
            px, py = ax + dx * t, ay + dy * t
            gz = _ground_z_approx(px, py)
            skip_p = (skip_start and k == 0) or (skip_end and k == n_sp)
            if not skip_p:
                is_corner = (k == 0 or k == n_sp)
                rad = 0.050 if is_corner else 0.036
                _add_tube(bm_steel, (px, py, gz - 0.22), (px, py, post_top), rad, segs=10)
                # Remate/tapa galvanizada superior
                _add_tube(bm_steel, (px, py, post_top), (px, py, post_top + 0.035), rad * 1.18, segs=10)
                # Dado de concreto en cada poste
                _add_box_seg(bm_curb, px - ux * 0.11, py - uy * 0.11, px + ux * 0.11, py + uy * 0.11, 0.11, gz - 0.20, gz + 0.11)
                total_posts += 1
            if prev is not None:
                p_ax, p_ay, p_gz = prev
                z_top = max(p_gz, gz) + 0.095
                z_bot = min(p_gz, gz) - 0.22
                _add_box_seg(bm_curb, p_ax, p_ay, px, py, 0.09, z_bot, z_top)
            prev = (px, py, gz)

        for rz in rail_z:
            _add_tube(bm_steel, (ax, ay, rz), (bx, by, rz), 0.025, segs=8)
        u_acc = _add_chainlink_panel(bm_malla, uv_malla, ax, ay, bx, by, MESH_BOT_Z, mesh_top, u_acc)

        if with_barb:
            arm_dx = nx * (ARM_LEN * 0.7071)
            arm_dy = ny * (ARM_LEN * 0.7071)
            arm_dz = ARM_LEN * 0.7071
            for k in range(n_sp + 1):
                t = k / n_sp
                px, py = ax + dx * t, ay + dy * t
                _add_tube(bm_steel, (px, py, post_top - 0.04), (px + arm_dx, py + arm_dy, post_top + arm_dz), 0.022, segs=6)
            for bf in BARB_FRACS:
                ox, oy, oz = arm_dx * bf, arm_dy * bf, post_top + arm_dz * bf
                _add_tube(bm_barb, (ax + ox, ay + oy, oz), (bx + ox, by + oy, oz), 0.0085, segs=4)

    # 1. Tramo superior Apron Norte (V0 -> V1, 60.4 m; brazos hacia el sur/estacionamiento = lado izquierdo = -1)
    add_seg(V0_APRON_E, V1_NW_CORNER, barb_side=-1.0, with_barb=True, spacing=3.05)

    # 2. Tramo principal vertical ARFF (V1 -> V_GATE_N, portón vehicular, V_GATE_S -> V2 -> V6)
    #    Vector va de Norte(-X) a Sur(+X); lado este (estacionamiento/público) = izquierda (-1)!
    add_seg(V1_NW_CORNER, V_GATE_N, barb_side=-1.0, with_barb=True, spacing=3.05, skip_start=True)
    add_seg(V_GATE_S, V2_BAY_NW, barb_side=-1.0, with_barb=True, spacing=3.05)
    add_seg(V2_BAY_NW, V6_BOT_W, barb_side=-1.0, with_barb=True, spacing=3.05, skip_start=True)

    # 3. Portón vehicular doble hoja ARFF (V_GATE_N -> V_GATE_S, 5.8 m, marco + riostras + malla + bolardos)
    gx0, gy0 = V_GATE_N
    gx1, gy1 = V_GATE_S
    gdx, gdy = gx1 - gx0, gy1 - gy0
    gL = math.hypot(gdx, gdy)
    gux, guy = gdx / gL, gdy / gL
    gnx, gny = -guy, gux  # normal hacia el este (asfalto)
    gz0 = -0.04
    for px, py in ((gx0, gy0), (gx1, gy1)):
        _add_tube(bm_steel, (px, py, gz0 - 0.25), (px, py, 2.75), 0.072, segs=12)
        _add_tube(bm_steel, (px, py, 2.75), (px, py, 2.81), 0.088, segs=12)
        _add_box_seg(bm_curb, px - gux * 0.16, py - guy * 0.16, px + gux * 0.16, py + guy * 0.16, 0.16, gz0 - 0.20, 0.16)
        # Bolardos de protección amarillo/negro en lado del asfalto
        bx, by = px + gnx * 0.55 - (gux * 0.25 if (px, py) == (gx0, gy0) else -gux * 0.25), py + gny * 0.55 - (guy * 0.25 if (px, py) == (gx0, gy0) else -guy * 0.25)
        _add_tube(bm_bol_y, (bx, by, gz0), (bx, by, 0.65), 0.085, segs=10)
        _add_tube(bm_bol_k, (bx, by, 0.65), (bx, by, 0.80), 0.086, segs=10)
        _add_tube(bm_bol_y, (bx, by, 0.80), (bx, by, 0.96), 0.085, segs=10)
    # 2 hojas cerradas con ligero resalte y crucetas
    gmid = (0.5 * (gx0 + gx1), 0.5 * (gy0 + gy1))
    for p_a, p_b in (((gx0 + gux * 0.12, gy0 + guy * 0.12), (gmid[0] - gux * 0.04, gmid[1] - guy * 0.04)),
                     ((gmid[0] + gux * 0.04, gmid[1] + guy * 0.04), (gx1 - gux * 0.12, gy1 - guy * 0.12))):
        ax, ay = p_a; bx, by = p_b
        for rz in (0.20, 1.32, 2.46):
            _add_tube(bm_steel, (ax, ay, rz), (bx, by, rz), 0.032, segs=8)
        _add_tube(bm_steel, (ax, ay, 0.20), (ax, ay, 2.46), 0.032, segs=8)
        _add_tube(bm_steel, (bx, by, 0.20), (bx, by, 2.46), 0.032, segs=8)
        _add_tube(bm_steel, (ax, ay, 0.20), (bx, by, 2.46), 0.022, segs=6)
        _add_tube(bm_steel, (ax, ay, 2.46), (bx, by, 0.20), 0.022, segs=6)
        u_acc = _add_chainlink_panel(bm_malla, uv_malla, ax, ay, bx, by, 0.20, 2.46, u_acc)
    # Dintel metálico sutil superior del portón
    _add_tube(bm_steel, (gx0, gy0, 2.66), (gx1, gy1, 2.66), 0.038, segs=8)

    # 4. Bahía escalonada intermedia (V2 -> V3 -> V4 -> V5 empalma con Estac_Oeste_Cerca_GSE_Sur)
    #    Altura y estilo coherente con cerca interna (h=2.0 m sin púas? No, con corona ligera SVBC h=2.45 m!)
    add_seg(V2_BAY_NW, V3_BAY_NE, barb_side=1.0, with_barb=True, spacing=3.0, skip_start=True)
    add_seg(V3_BAY_NE, V4_BAY_SE, barb_side=1.0, with_barb=True, spacing=2.2, skip_start=True)
    add_seg(V4_BAY_SE, V5_BAY_E_GSE, barb_side=1.0, with_barb=True, spacing=2.8, skip_start=True)

    # 5. Cierre sur-oeste (V6 -> V7 -> V8 -> V9 empalma con ZonaTech_Z2_Cerca)
    add_seg(V6_BOT_W, V7_BOT_NE, barb_side=-1.0, with_barb=True, spacing=2.7, skip_start=True)
    add_seg(V7_BOT_NE, V8_BOT_SE, barb_side=-1.0, with_barb=True, spacing=2.6, skip_start=True)
    add_seg(V8_BOT_SE, V9_BOT_Z2, barb_side=-1.0, with_barb=True, spacing=2.9, skip_start=True)

    _bm_to_obj(bpy, col, "ARFF_Cerca_Postes_Rieles", bm_steel, mats["Cerca_Galv"])
    _bm_to_obj(bpy, col, "ARFF_Cerca_Malla_Ciclon", bm_malla, mats["Cerca_Malla"])
    _bm_to_obj(bpy, col, "ARFF_Cerca_Zocalo_Concreto", bm_curb, mats["Cerca_Zocalo"])
    _bm_to_obj(bpy, col, "ARFF_Cerca_Alambre_Puas", bm_barb, mats["Cerca_Puas"])
    _bm_to_obj(bpy, col, "ARFF_Porton_Bolardos_Amarillo", bm_bol_y, mats["Bolardo_Amarillo"])
    _bm_to_obj(bpy, col, "ARFF_Porton_Bolardos_Negro", bm_bol_k, mats["Bolardo_Negro"])

    return {
        "total_length_m": round(total_len, 2),
        "total_posts": total_posts,
        "hidden_replaced": hidden_old,
    }


def _build_compound_ground_and_pads(bpy: Any, col: Any, mats: dict[str, Any]) -> dict[str, Any]:
    """Construye el terreno multi-capa Poly Haven 2K y las caminerías/plataformas de concreto."""
    import bmesh

    # 1. Malla del terreno compuesto ARFF (recortada exactamente entre la vía curva SW y u=-91.50!)
    bm_g = bmesh.new()
    v_rows = 46
    u_cols = 42
    v_min, v_max = -86.60, -18.60  # al sur del apron (-87) y al norte del borde Z2

    grid_verts = []
    for ir in range(v_rows + 1):
        tv = ir / v_rows
        vv = v_min + tv * (v_max - v_min)
        u_west = interp_road_east_u(vv) + 0.25  # despeja borde este exacto de la carretera SW
        # Borde este: se detiene en u=-91.50 (borde exacto de la cerca / asfalto!)
        u_east = -91.56
        # Si estamos al sur de v=-24.5 cerca de ZonaTech_Z2, respetar el patio de concreto Z2
        if vv > -25.0:
            u_east = min(u_east, -91.56)
        row = []
        for ic in range(u_cols + 1):
            tu = ic / u_cols
            uu = u_west + tu * (u_east - u_west)
            wx, wy = uv_to_world(uu, vv)
            # Micro-relieve suave (+16..34 mm sobre z19 -0.086 m -> GATE_3 limpio!)
            und = 0.008 * math.sin(wx * 0.21 + wy * 0.17) + 0.005 * math.cos(wx * 0.43 - wy * 0.31)
            edge_t = min(tu, 1.0 - tu, tv, 1.0 - tv)
            taper = min(1.0, edge_t / 0.06)
            wz = -0.068 + (0.015 + und) * taper
            row.append(bm_g.verts.new((wx, wy, wz)))
        grid_verts.append(row)

    for ir in range(v_rows):
        for ic in range(u_cols):
            bm_g.faces.new((
                grid_verts[ir][ic],
                grid_verts[ir][ic + 1],
                grid_verts[ir + 1][ic + 1],
                grid_verts[ir + 1][ic],
            ))
    _bm_to_obj(bpy, col, "ARFF_Suelo_Compuesto_PH2K", bm_g, mats["Suelo_Compuesto"])

    # Pequeño parche de grava/concreto limpio en el recodo inferior V6-V7-V8-V9 (donde z19 asomaba blanco!)
    bm_rec = bmesh.new()
    # Polígono en UV aeropuerto que rellena el lado tierra fuera del asfalto y dentro de V6->V7->V8->V9
    rec_uv = [(-91.52, -19.20), (-83.50, -19.20), (-83.50, -8.95), (-91.15, -4.20), (-91.52, -4.20)]
    vs_r = [bm_rec.verts.new((*uv_to_world(u, v), -0.056)) for u, v in rec_uv]
    bm_rec.faces.new(vs_r)
    _bm_to_obj(bpy, col, "ARFF_Suelo_Recodo_Sur_PH2K", bm_rec, mats["Suelo_Compuesto"])

    # 2. Plataformas, aceras y caminerías de concreto (concrete_pavement_03 2K!)
    bm_c = bmesh.new()
    bm_curb = bmesh.new()

    def add_uv_pad(u0: float, u1: float, v0: float, v1: float, z_top: float = -0.022, z_bot: float = -0.095, curb: bool = True) -> None:
        corners = [uv_to_world(u0, v0), uv_to_world(u1, v0), uv_to_world(u1, v1), uv_to_world(u0, v1)]
        vb = [bm_c.verts.new((x, y, z_bot)) for x, y in corners]
        vt = [bm_c.verts.new((x, y, z_top)) for x, y in corners]
        bm_c.faces.new((vt[0], vt[1], vt[2], vt[3]))
        bm_c.faces.new((vb[3], vb[2], vb[1], vb[0]))
        for k in range(4):
            kn = (k + 1) % 4
            bm_c.faces.new((vb[k], vb[kn], vt[kn], vt[k]))
        if curb:
            for k in range(4):
                kn = (k + 1) % 4
                _add_box_seg(bm_curb, corners[k][0], corners[k][1], corners[kn][0], corners[kn][1], 0.08, z_bot, z_top + 0.028)

    # Plataforma operacional de las 4 bahías de camiones (frente norte hacia el apron)
    add_uv_pad(-143.0, -100.5, -88.2, -84.2, z_top=-0.026, z_bot=-0.095, curb=False)
    # Acceso / patio de maniobra desde el portón vehicular (v=-55.8..-50.0) hasta Admin
    add_uv_pad(-101.0, -91.58, -56.4, -49.6, z_top=-0.026, z_bot=-0.095, curb=True)
    # Caminería principal este-oeste entre Bahía de Camiones / Admin y portón
    add_uv_pad(-145.6, -100.4, -75.0, -72.6, z_top=-0.022, z_bot=-0.095, curb=True)
    # Caminería sur-norte desde Admin hacia Deposito_Medio y Gazebo (ligeramente distinta en Z para 0 coplanar!)
    add_uv_pad(-119.5, -116.8, -72.58, -50.2, z_top=-0.020, z_bot=-0.095, curb=True)
    # Acceso frente a puerta este de Admin (+X -> hacia v=-56.7!) y unión hacia Taller_Norte
    add_uv_pad(-112.0, -106.0, -56.8, -50.2, z_top=-0.021, z_bot=-0.095, curb=True)
    # Caminería hacia puerta oeste de Nave_Naranja y Gazebo (sin solape coplanar con la N-S!)
    add_uv_pad(-132.4, -119.52, -53.2, -50.4, z_top=-0.023, z_bot=-0.095, curb=True)
    add_uv_pad(-139.2, -132.42, -50.4, -47.2, z_top=-0.024, z_bot=-0.095, curb=True)
    # Sendero Deposito_Medio -> Taller_Norte
    add_uv_pad(-126.0, -108.5, -42.4, -40.0, z_top=-0.022, z_bot=-0.095, curb=True)
    # Patio frontal de Bahia_Camiones / conexión oeste alrededor de Admin
    add_uv_pad(-126.6, -119.52, -72.58, -68.0, z_top=-0.025, z_bot=-0.095, curb=False)

    # Losa / acera perimetral (collar 0.35 m) pegada al zócalo de cada edificio cerrado
    for bnm in (
        "M4_Edif_ARFF_Admin",
        "M4_Edif_ARFF_Bahia_Camiones",
        "M4_Edif_ARFF_Deposito_Medio",
        "M4_Edif_ARFF_Nave_Naranja",
        "M4_Edif_ARFF_Taller_Norte",
    ):
        o = bpy.data.objects.get(bnm)
        if not o:
            continue
        me = o.data
        xs = [v.co.x for v in me.vertices if v.co.z < 1.0]
        ys = [v.co.y for v in me.vertices if v.co.z < 1.0]
        if not xs:
            continue
        lx0, lx1 = min(xs) - 0.38, max(xs) + 0.38
        ly0, ly1 = min(ys) - 0.38, max(ys) + 0.38
        from mathutils import Vector

        mw = o.matrix_world
        cs = [
            mw @ Vector((lx0, ly0, 0.0)),
            mw @ Vector((lx1, ly0, 0.0)),
            mw @ Vector((lx1, ly1, 0.0)),
            mw @ Vector((lx0, ly1, 0.0)),
        ]
        vb = [bm_c.verts.new((c.x, c.y, -0.095)) for c in cs]
        vt = [bm_c.verts.new((c.x, c.y, -0.015)) for c in cs]
        bm_c.faces.new((vt[0], vt[1], vt[2], vt[3]))
        for k in range(4):
            kn = (k + 1) % 4
            bm_c.faces.new((vb[k], vb[kn], vt[kn], vt[k]))

    # Losa octagonal elevada del Gazebo_Octagonal
    gaz = bpy.data.objects.get("M4_Edif_ARFF_Gazebo_Octagonal")
    if gaz:
        gx, gy = gaz.location.x, gaz.location.y
        r_out = 4.38
        vb, vt = [], []
        for k in range(8):
            ang = math.radians(22.5 + 45.0 * k)
            px, py = gx + r_out * math.cos(ang), gy + r_out * math.sin(ang)
            vb.append(bm_c.verts.new((px, py, -0.095)))
            vt.append(bm_c.verts.new((px, py, 0.06)))
        bm_c.faces.new(vt)
        bm_c.faces.new(list(reversed(vb)))
        for k in range(8):
            kn = (k + 1) % 8
            bm_c.faces.new((vb[k], vb[kn], vt[kn], vt[k]))

    _bm_to_obj(bpy, col, "ARFF_Caminerias_y_Losas_Concreto", bm_c, mats["Concreto_Losa"])
    _bm_to_obj(bpy, col, "ARFF_Caminerias_Brocales", bm_curb, mats["Cerca_Zocalo"])
    return {"ground_grid": [v_rows, u_cols], "pads_ok": True}


def _upgrade_buildings(bpy: Any, col: Any, mats: dict[str, Any]) -> dict[str, Any]:
    """Asigna Mat_ARFF_* a los 7 edificios ARFF (+ fachada limpia a Tech_Servicios_Oeste) y añade detalle 3D real."""
    import bmesh
    from mathutils import Matrix, Vector

    slot_map = {
        "Mat_M4_Edif_Muro_Concreto": mats["Muro_Concreto"],
        "Mat_M4_Edif_Zocalo_Oscuro": mats["Zocalo_Oscuro"],
        "Mat_M4_Edif_Techo_Losa_Blanca": mats["Techo_Losa_Blanca"],
        "Mat_M4_Edif_Techo_Naranja_Metal": mats["Techo_Naranja_Metal"],
        "Mat_M4_Edif_Techo_Gris_Metal": mats["Techo_Gris_Metal"],
        "Mat_M4_Edif_Vidrio_Oscuro": mats["Vidrio_Oscuro"],
        "Mat_M4_Edif_Porton_Metal": mats["Porton_Metal"],
        "Mat_M4_Edif_Franja_ARFF": mats["Franja_ARFF"],
    }

    reassigned = 0
    for nm in ARFF_BUILDINGS + ["M4_Edif_Tech_Servicios_Oeste"]:
        o = bpy.data.objects.get(nm)
        if not o or o.type != "MESH":
            continue
        for i, m in enumerate(o.data.materials):
            if m and m.name in slot_map:
                o.data.materials[i] = slot_map[m.name]
                reassigned += 1

    # Meshes de detalle arquitectónico 3D en espacio mundial
    bm_alu = bmesh.new()
    bm_galv = bmesh.new()
    bm_red = bmesh.new()
    bm_bol_y = bmesh.new()
    bm_bol_k = bmesh.new()
    bm_led = bmesh.new()
    bm_conc = bmesh.new()
    bm_roof_o = bmesh.new()

    win_count = 0
    door_count = 0

    def extract_mat_islands(obj: Any, target_mat_names: set[str]) -> list[tuple[Vector, Vector, Vector]]:
        """Agrupa polígonos del mismo material en cajas locales (center, size, outward_normal)."""
        me = obj.data
        mat_names = [m.name if m else "" for m in me.materials]
        faces = [p for p in me.polygons if mat_names[p.material_index] in target_mat_names]
        # Cada caja de ventana/portón tiene 6 caras -> agrupar por cercanía de centro < 2.6 m
        # Usar BFS por vértices compartidos!
        v_to_f: dict[int, list[int]] = {}
        for idx, p in enumerate(faces):
            for vi in p.vertices:
                v_to_f.setdefault(vi, []).append(idx)
        seen = set()
        boxes = []
        for idx in range(len(faces)):
            if idx in seen:
                continue
            stack = [idx]
            comp = []
            seen.add(idx)
            while stack:
                ci = stack.pop()
                comp.append(faces[ci])
                for vi in faces[ci].vertices:
                    for ni in v_to_f.get(vi, []):
                        if ni not in seen:
                            seen.add(ni)
                            stack.append(ni)
            pts = [me.vertices[vi].co for p in comp for vi in p.vertices]
            mn = Vector((min(v.x for v in pts), min(v.y for v in pts), min(v.z for v in pts)))
            mx = Vector((max(v.x for v in pts), max(v.y for v in pts), max(v.z for v in pts)))
            c = (mn + mx) * 0.5
            sz = mx - mn
            # Detectar cara exterior (eje más delgado = normal de pared!)
            if sz.x < sz.y:
                sgn = 1.0 if c.x > 0 else -1.0
                n = Vector((sgn, 0.0, 0.0))
            else:
                sgn = 1.0 if c.y > 0 else -1.0
                n = Vector((0.0, sgn, 0.0))
            boxes.append((c, sz, n))
        return boxes

    def add_window_frame(obj: Any, c: Vector, sz: Vector, n: Vector) -> None:
        nonlocal win_count
        mw = obj.matrix_world
        # Ancho a lo largo de la pared, alto en Z
        is_x = abs(n.x) > 0.5
        w = sz.y if is_x else sz.x
        h = sz.z
        if w < 0.35 or h < 0.35:
            return
        t_fr = 0.075
        d_fr = max(sz.x if is_x else sz.y, 0.14) + 0.045
        # Marcos perimetrales aluminio oscuro
        if is_x:
            _add_local_box(bm_alu, c.x, c.y, c.z + h * 0.5 + 0.02, d_fr, w + 0.10, t_fr, mw)  # dintel
            _add_local_box(bm_alu, c.x, c.y, c.z - h * 0.5 - 0.02, d_fr, w + 0.10, t_fr, mw)  # base
            _add_local_box(bm_alu, c.x, c.y - w * 0.5 - 0.02, c.z, d_fr, t_fr, h + 0.06, mw)
            _add_local_box(bm_alu, c.x, c.y + w * 0.5 + 0.02, c.z, d_fr, t_fr, h + 0.06, mw)
            # Parteluces verticales + travesaño horizontal
            n_mull = max(1, int(round(w / 1.0)) - 1)
            for k in range(1, n_mull + 1):
                yy = c.y - w * 0.5 + k * w / (n_mull + 1)
                _add_local_box(bm_alu, c.x + n.x * 0.03, yy, c.z, 0.08, 0.045, h, mw)
            # Alféizar proyectante de concreto claro
            _add_local_box(bm_conc, c.x + n.x * 0.075, c.y, c.z - h * 0.5 - 0.065, 0.22, w + 0.18, 0.07, mw)
            # Visera/gotero metálico superior
            _add_local_box(bm_galv, c.x + n.x * 0.08, c.y, c.z + h * 0.5 + 0.07, 0.20, w + 0.16, 0.045, mw)
        else:
            _add_local_box(bm_alu, c.x, c.y, c.z + h * 0.5 + 0.02, w + 0.10, d_fr, t_fr, mw)
            _add_local_box(bm_alu, c.x, c.y, c.z - h * 0.5 - 0.02, w + 0.10, d_fr, t_fr, mw)
            _add_local_box(bm_alu, c.x - w * 0.5 - 0.02, c.y, c.z, t_fr, d_fr, h + 0.06, mw)
            _add_local_box(bm_alu, c.x + w * 0.5 + 0.02, c.y, c.z, t_fr, d_fr, h + 0.06, mw)
            n_mull = max(1, int(round(w / 1.0)) - 1)
            for k in range(1, n_mull + 1):
                xx = c.x - w * 0.5 + k * w / (n_mull + 1)
                _add_local_box(bm_alu, xx, c.y + n.y * 0.03, c.z, 0.045, 0.08, h, mw)
            _add_local_box(bm_conc, c.x, c.y + n.y * 0.075, c.z - h * 0.5 - 0.065, w + 0.18, 0.22, 0.07, mw)
            _add_local_box(bm_galv, c.x, c.y + n.y * 0.08, c.z + h * 0.5 + 0.07, w + 0.16, 0.20, 0.045, mw)
        win_count += 1

    def add_door_frame(obj: Any, c: Vector, sz: Vector, n: Vector, is_bay: bool = False) -> None:
        nonlocal door_count
        mw = obj.matrix_world
        is_x = abs(n.x) > 0.5
        w = sz.y if is_x else sz.x
        h = sz.z
        if w < 0.8 or h < 1.5:
            return
        if is_x:
            # Jambas pesadas de acero
            _add_local_box(bm_alu, c.x + n.x * 0.05, c.y - w * 0.5 - 0.06, c.z, 0.24, 0.12, h + 0.12, mw)
            _add_local_box(bm_alu, c.x + n.x * 0.05, c.y + w * 0.5 + 0.06, c.z, 0.24, 0.12, h + 0.12, mw)
            # Cajón enrollable superior (tambor de santamaría)
            _add_local_box(bm_galv, c.x + n.x * 0.12, c.y, c.z + h * 0.5 + 0.14, 0.34, w + 0.24, 0.28, mw)
            if is_bay:
                # Luminaria industrial exterior LED centrada sobre bahía
                _add_local_box(bm_alu, c.x + n.x * 0.32, c.y, c.z + h * 0.5 + 0.42, 0.32, 0.90, 0.08, mw)
                _add_local_box(bm_led, c.x + n.x * 0.34, c.y, c.z + h * 0.5 + 0.37, 0.24, 0.78, 0.03, mw)
                # Bolardos amarillo/negro protegiendo jambas de la bahía de camiones!
                for sy_sgn in (-1.0, 1.0):
                    by = c.y + sy_sgn * (w * 0.5 + 0.28)
                    bx = c.x + n.x * 0.58
                    _add_local_box(bm_bol_y, bx, by, 0.42, 0.16, 0.16, 0.68, mw)
                    _add_local_box(bm_bol_k, bx, by, 0.84, 0.165, 0.165, 0.16, mw)
                    _add_local_box(bm_bol_y, bx, by, 1.00, 0.16, 0.16, 0.16, mw)
            else:
                # Marquesina ligera / alero sobre puerta de servicio
                _add_local_box(bm_red, c.x + n.x * 0.52, c.y, c.z + h * 0.5 + 0.34, 0.95, w + 0.60, 0.08, mw)
                _add_local_box(bm_alu, c.x + n.x * 0.95, c.y, c.z + h * 0.5 + 0.34, 0.08, w + 0.62, 0.11, mw)
                _add_local_box(bm_conc, c.x + n.x * 0.42, c.y, 0.08, 0.88, w + 0.40, 0.14, mw)
        door_count += 1

    def add_parapet_and_downspouts(obj: Any, lx0: float, lx1: float, ly0: float, ly1: float, z_top: float, z_bot: float = 0.08) -> None:
        mw = obj.matrix_world
        t = 0.22
        h = 0.085
        _add_local_box(bm_galv, lx0, 0.5 * (ly0 + ly1), z_top, t, (ly1 - ly0) + t, h, mw)
        _add_local_box(bm_galv, lx1, 0.5 * (ly0 + ly1), z_top, t, (ly1 - ly0) + t, h, mw)
        _add_local_box(bm_galv, 0.5 * (lx0 + lx1), ly0, z_top, (lx1 - lx0) + t, t, h, mw)
        _add_local_box(bm_galv, 0.5 * (lx0 + lx1), ly1, z_top, (lx1 - lx0) + t, t, h, mw)
        # 4 bajantes pluviales en esquinas
        for sx in (lx0 - 0.08, lx1 + 0.08):
            for sy in (ly0 - 0.08, ly1 + 0.08):
                p_top = mw @ Vector((sx, sy, z_top - 0.15))
                p_bot = mw @ Vector((sx, sy, z_bot))
                _add_tube(bm_galv, (p_bot.x, p_bot.y, p_bot.z), (p_top.x, p_top.y, p_top.z), 0.048, segs=8)

    def add_turbine_vent(obj: Any, lx: float, ly: float, lz_base: float) -> None:
        mw = obj.matrix_world
        base = mw @ Vector((lx, ly, lz_base))
        _add_tube(bm_galv, (base.x, base.y, base.z), (base.x, base.y, base.z + 0.42), 0.22, segs=12)
        _add_tube(bm_galv, (base.x, base.y, base.z + 0.42), (base.x, base.y, base.z + 0.50), 0.30, segs=14)
        _add_tube(bm_alu, (base.x, base.y, base.z + 0.50), (base.x, base.y, base.z + 0.72), 0.32, segs=14)
        _add_tube(bm_galv, (base.x, base.y, base.z + 0.72), (base.x, base.y, base.z + 0.80), 0.24, segs=14)

    # Detalle automático por edificio
    for bnm in ARFF_BUILDINGS + ["M4_Edif_Tech_Servicios_Oeste"]:
        o = bpy.data.objects.get(bnm)
        if not o:
            continue
        # Ventanas
        for c, sz, n in extract_mat_islands(o, {"Mat_ARFF_Vidrio_Oscuro"}):
            add_window_frame(o, c, sz, n)
        # Portones (excepto pilares del Cobertizo_Norte que también usan Porton_Metal!)
        if bnm != "M4_Edif_ARFF_Cobertizo_Norte":
            for c, sz, n in extract_mat_islands(o, {"Mat_ARFF_Porton_Metal"}):
                add_door_frame(o, c, sz, n, is_bay=(bnm == "M4_Edif_ARFF_Bahia_Camiones"))

    # Detalles específicos por tipología de edificio
    # A. Admin: parapeto + bajantes + 2 turbinas (preservando M4_RoofProp_ac_01..03!)
    adm = bpy.data.objects.get("M4_Edif_ARFF_Admin")
    if adm:
        add_parapet_and_downspouts(adm, -7.12, 7.12, -8.02, 8.02, 5.05)
        add_turbine_vent(adm, -3.5, -4.2, 4.55)
        add_turbine_vent(adm, 3.5, 4.2, 4.55)
        # Escotilla de mantenimiento de techo
        _add_local_box(bm_galv, -3.8, 3.8, 4.72, 1.15, 1.15, 0.34, adm.matrix_world)

    # B. Bahia_Camiones: parapeto + canaleta frontal + 4 turbinas alineadas con bahías + puerta peatonal sur
    bah = bpy.data.objects.get("M4_Edif_ARFF_Bahia_Camiones")
    if bah:
        add_parapet_and_downspouts(bah, -4.28, 4.28, -19.28, 19.28, 6.05)
        for ly in (-13.09, -4.36, 4.36, 13.09):
            add_turbine_vent(bah, 0.0, ly, 5.55)
        # Remate metálico en franja roja frontal (alineado a la cara del pretil!)
        _add_local_box(bm_alu, -4.53, 0.0, 5.45, 0.08, 38.74, 0.06, bah.matrix_world)
        # Puerta peatonal sur (+X) hacia la caminería de Admin + marquesina
        _add_local_box(bm_alu, 4.28, 0.0, 1.18, 0.14, 1.25, 2.26, bah.matrix_world)
        _add_local_box(bm_galv, 4.32, 0.0, 1.18, 0.08, 1.08, 2.12, bah.matrix_world)
        _add_local_box(bm_red, 4.72, 0.0, 2.52, 0.96, 1.85, 0.09, bah.matrix_world)

    # C. Cobertizo_Norte: fascia perimetral oscura + correas bajo cubierta + arriostramientos
    cob = bpy.data.objects.get("M4_Edif_ARFF_Cobertizo_Norte")
    if cob:
        mw = cob.matrix_world
        # Fascia metálica perimetral
        _add_local_box(bm_alu, 0.0, -3.52, 4.02, 29.22, 0.10, 0.24, mw)
        _add_local_box(bm_alu, 0.0, 3.52, 4.02, 29.22, 0.10, 0.24, mw)
        _add_local_box(bm_alu, -14.58, 0.0, 4.02, 0.10, 7.12, 0.24, mw)
        _add_local_box(bm_alu, 14.58, 0.0, 4.02, 0.10, 7.12, 0.24, mw)
        # Costillas/correas transversales sobre techo (legible desde aire!)
        for lx in (-12.5, -8.3, -4.1, 0.0, 4.1, 8.3, 12.5):
            _add_local_box(bm_galv, lx, 0.0, 4.465, 0.12, 7.05, 0.055, mw)
            _add_local_box(bm_alu, lx, 0.0, 3.56, 0.16, 6.20, 0.16, mw)
        # Vigas longitudinales y canaleta
        _add_local_box(bm_alu, 0.0, -2.56, 3.56, 26.2, 0.18, 0.22, mw)
        _add_local_box(bm_alu, 0.0, 2.56, 3.56, 26.2, 0.18, 0.22, mw)

    # D. Nave_Naranja: cumbrera galvanizada en EJE X (ly=0!) + canaletas laterales + costillas metálicas
    nav = bpy.data.objects.get("M4_Edif_ARFF_Nave_Naranja")
    if nav:
        mw = nav.matrix_world
        # Caballete central galvanizado corriendo a lo largo de X (ly=0, z=6.63!)
        _add_local_box(bm_galv, 0.0, 0.0, 6.66, 19.34, 0.42, 0.14, mw)
        # Remates de borde en aleros longitudinales (ly = ±9.30!)
        _add_local_box(bm_alu, 0.0, -9.31, 4.82, 19.36, 0.12, 0.22, mw)
        _add_local_box(bm_alu, 0.0, 9.31, 4.82, 19.36, 0.12, 0.22, mw)
        for sx in (-7.5, -5.0, -2.5, 0.0, 2.5, 5.0, 7.5):
            # Costillas ligeras sobre cada faldón (pendiente hacia ±Y!)
            p_l0 = mw @ Vector((sx, -9.22, 4.84))
            p_r0 = mw @ Vector((sx, 0.0, 6.64))
            p_r1 = mw @ Vector((sx, 9.22, 4.84))
            _add_tube(bm_roof_o, (p_l0.x, p_l0.y, p_l0.z), (p_r0.x, p_r0.y, p_r0.z), 0.032, segs=4)
            _add_tube(bm_roof_o, (p_r0.x, p_r0.y, p_r0.z), (p_r1.x, p_r1.y, p_r1.z), 0.032, segs=4)
        # Bajantes pluviales en las 4 esquinas
        for sx in (-9.18, 9.18):
            for sy in (-8.80, 8.80):
                pt = mw @ Vector((sx, sy, 4.78))
                pb = mw @ Vector((sx, sy, 0.08))
                _add_tube(bm_galv, (pb.x, pb.y, pb.z), (pt.x, pt.y, pt.z), 0.052, segs=8)
        # 2 turbinas junto a la cumbrera
        add_turbine_vent(nav, -4.2, -1.8, 6.20)
        add_turbine_vent(nav, 4.2, 1.8, 6.20)

    # E. Deposito_Medio, Taller_Norte, Tech_Servicios_Oeste: parapetos + bajantes + ventilación
    for nm, lx0, lx1, ly0, ly1, zt, zb in [
        ("M4_Edif_ARFF_Deposito_Medio", -4.02, 4.02, -3.42, 3.42, 3.55, 3.09),
        ("M4_Edif_ARFF_Taller_Norte", -5.52, 5.52, -3.92, 3.92, 3.85, 3.39),
        ("M4_Edif_Tech_Servicios_Oeste", -6.02, 6.02, -3.77, 3.77, 3.45, 2.95),
    ]:
        ob = bpy.data.objects.get(nm)
        if ob:
            add_parapet_and_downspouts(ob, lx0, lx1, ly0, ly1, zt, 0.08)
            add_turbine_vent(ob, 0.0, 0.0, zb)

    # F. Gazebo_Octagonal: 8 pilares octogonales, limatesas metálicas, fascia y pináculo superior
    gaz = bpy.data.objects.get("M4_Edif_ARFF_Gazebo_Octagonal")
    if gaz:
        gx, gy, gz0 = gaz.location.x, gaz.location.y, 0.06
        apex = (gx, gy, 3.98)
        for k in range(8):
            ang = math.radians(22.5 + 45.0 * k)
            ca, sa = math.cos(ang), math.sin(ang)
            ang_n = math.radians(22.5 + 45.0 * ((k + 1) % 8))
            cn, sn = math.cos(ang_n), math.sin(ang_n)
            # Pilar esquina
            px, py = gx + 3.06 * ca, gy + 3.06 * sa
            _add_tube(bm_alu, (px, py, gz0), (px, py, 2.52), 0.075, segs=8)
            _add_tube(bm_galv, (px, py, gz0), (px, py, gz0 + 0.06), 0.14, segs=8)
            # Limatesa de techo desde alero hasta el ápice
            ex, ey = gx + 4.46 * ca, gy + 4.46 * sa
            enx, eny = gx + 4.46 * cn, gy + 4.46 * sn
            _add_tube(bm_galv, (ex, ey, 2.50), apex, 0.036, segs=6)
            # Fascia de alero octagonal
            _add_tube(bm_alu, (ex, ey, 2.50), (enx, eny, 2.50), 0.042, segs=6)
            # Banca baja en 6 de los 8 lados (dejando 2 lados de entrada libres!)
            if k not in (0, 7):
                b0 = (gx + 2.75 * ca, gy + 2.75 * sa, gz0 + 0.44)
                b1 = (gx + 2.75 * cn, gy + 2.75 * sn, gz0 + 0.44)
                _add_box_seg(bm_conc, b0[0], b0[1], b1[0], b1[1], 0.22, gz0, gz0 + 0.45)
        # Pináculo metálico central
        _add_tube(bm_galv, (gx, gy, 3.88), (gx, gy, 4.38), 0.055, segs=10)
        _add_tube(bm_alu, (gx, gy, 4.32), (gx, gy, 4.48), 0.095, segs=12)

    _bm_to_obj(bpy, col, "ARFF_Detalles_Aluminio_Oscuro", bm_alu, mats["Aluminio_Oscuro"])
    _bm_to_obj(bpy, col, "ARFF_Detalles_Acero_Galv", bm_galv, mats["Acero_Galv"])
    _bm_to_obj(bpy, col, "ARFF_Detalles_Marquesinas_Rojas", bm_red, mats["Franja_ARFF"])
    _bm_to_obj(bpy, col, "ARFF_Detalles_Bolardos_Amarillo", bm_bol_y, mats["Bolardo_Amarillo"])
    _bm_to_obj(bpy, col, "ARFF_Detalles_Bolardos_Negro", bm_bol_k, mats["Bolardo_Negro"])
    _bm_to_obj(bpy, col, "ARFF_Detalles_Luminarias_LED", bm_led, mats["Luz_LED"])
    _bm_to_obj(bpy, col, "ARFF_Detalles_Alfeizares_Concreto", bm_conc, mats["Concreto_Losa"])
    _bm_to_obj(bpy, col, "ARFF_Detalles_Costillas_Naranja", bm_roof_o, mats["Techo_Naranja_Metal"])

    return {"mat_slots_reassigned": reassigned, "windows_framed": win_count, "doors_framed": door_count}


def _scatter_vegetation(bpy: Any, col: Any) -> dict[str, Any]:
    """Dispersa instancias (shared mesh datablock -> ~0 RAM extra!) de grama, arbustos y palmas."""
    rng = random.Random(20261228)

    tpl_names = {
        "bush": "_Tpl_Jardinera_Cubica_Bush_Mesh",
        "fern": "_Tpl_Jardinera_Cubica_Fern_Mesh",
        "shrub2": "M4_Veg_ph_shrub_007",
        "shrub3": "M4_Veg_shrub_03_002",
        "grass": "M4_Veg_grass_med_002",
        "calathea": "M4_Veg_ph_calathea_002",
        "palm": "_Tpl_Date_Palm_SVBC_Mesh",
    }
    meshes = {}
    for k, nm in tpl_names.items():
        o = bpy.data.objects.get(nm)
        if o is not None and o.type == "MESH":
            meshes[k] = o.data

    # Recopilar cajas de exclusión de edificios y árboles existentes
    bldg_uv_boxes = []
    for nm in ARFF_BUILDINGS + ["M4_Edif_Tech_Servicios_Oeste"]:
        o = bpy.data.objects.get(bnm := nm)
        if not o:
            continue
        pts = [world_to_uv((o.matrix_world @ v.co).x, (o.matrix_world @ v.co).y) for v in o.data.vertices]
        bldg_uv_boxes.append((
            min(a for a, b in pts) - 0.55,
            max(a for a, b in pts) + 0.55,
            min(b for a, b in pts) - 0.55,
            max(b for a, b in pts) + 0.55,
        ))
    # Plataformas/caminerías en UV aeropuerto
    pad_uv_boxes = [
        (-143.5, -100.0, -88.5, -83.8),
        (-101.5, -91.0, -56.8, -49.2),
        (-146.0, -100.0, -75.4, -72.2),
        (-120.0, -116.4, -73.2, -49.8),
        (-112.4, -105.6, -57.2, -49.8),
        (-132.8, -116.4, -53.6, -50.0),
        (-139.6, -131.6, -50.8, -46.8),
        (-126.4, -108.1, -42.8, -39.6),
        (-127.0, -117.0, -73.2, -67.6),
    ]
    existing_trees = []
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("M4_Veg_shade_"):
            p = o.matrix_world.translation
            existing_trees.append((p.x, p.y))

    def is_blocked(wx: float, wy: float, pad_margin: float = 0.0) -> bool:
        u, v = world_to_uv(wx, wy)
        if u > -92.4 or v < -85.8 or v > -19.8:
            return True
        if u < interp_road_east_u(v) + 1.2:
            return True
        for u0, u1, v0, v1 in bldg_uv_boxes:
            if (u0 - pad_margin) <= u <= (u1 + pad_margin) and (v0 - pad_margin) <= v <= (v1 + pad_margin):
                return True
        for u0, u1, v0, v1 in pad_uv_boxes:
            if (u0 - pad_margin) <= u <= (u1 + pad_margin) and (v0 - pad_margin) <= v <= (v1 + pad_margin):
                return True
        for tx, ty in existing_trees:
            if math.hypot(wx - tx, wy - ty) < 1.35:
                return True
        # Zona de la cerca Z2 (evitar montar plantas sobre ZonaTech_Z2_Cerca)
        if u > -104.0 and v > -26.5:
            return True
        return False

    def spawn_inst(key: str, idx: int, wx: float, wy: float, wz: float, sc: float, yaw: float | None = None) -> None:
        if key not in meshes:
            return
        o = bpy.data.objects.new(f"ARFF_Veg_{key}_{idx:03d}", meshes[key])
        o.location = (wx, wy, wz)
        o.rotation_euler = (
            rng.uniform(-0.04, 0.04),
            rng.uniform(-0.04, 0.04),
            rng.uniform(0.0, math.tau) if yaw is None else yaw,
        )
        o.scale = (sc, sc, sc * rng.uniform(0.88, 1.14))
        _link_obj(col, o)

    counts = {"grass": 0, "shrub": 0, "palm": 0}

    # 1. Arbustos / helechos abrazando bases de edificios y alrededor del Gazebo
    shrub_anchors_uv = [
        # Alrededor del Gazebo_Octagonal (-142.34, -45.78, r=4.48)
        (-147.8, -48.5, "bush", 1.15), (-148.2, -43.5, "fern", 1.05),
        (-145.6, -40.2, "calathea", 1.10), (-141.0, -39.6, "shrub2", 0.58),
        (-137.0, -41.5, "bush", 1.08), (-137.4, -45.0, "fern", 0.95),
        (-147.2, -52.2, "shrub3", 0.85),
        # Base sur / oeste de Nave_Naranja
        (-146.5, -56.0, "bush", 1.20), (-146.8, -60.0, "shrub2", 0.65),
        (-146.4, -64.5, "fern", 1.05), (-146.5, -69.0, "bush", 1.12),
        # Base de Deposito_Medio
        (-133.2, -44.2, "bush", 0.95), (-133.2, -48.0, "fern", 0.92),
        (-124.0, -46.2, "calathea", 1.05), (-124.0, -49.5, "bush", 0.98),
        # Base de Admin (lado sur v=-55..-57 y lado oeste u=-118.8)
        (-116.2, -55.4, "bush", 1.05), (-113.8, -55.4, "fern", 0.95),
        (-103.8, -55.4, "bush", 1.05), (-101.5, -55.4, "calathea", 1.00),
        (-100.0, -60.5, "shrub3", 0.88), (-100.0, -64.5, "bush", 1.10),
        (-100.0, -68.5, "fern", 0.98),
        # Base de Taller_Norte
        (-96.8, -28.0, "bush", 1.05), (-96.8, -32.0, "fern", 1.00),
        (-104.0, -35.2, "calathea", 1.05), (-108.5, -35.2, "bush", 1.08),
        # Esquinas interiores junto a la cerca principal u = -91.50
        (-93.8, -46.0, "bush", 1.20), (-93.6, -42.5, "shrub2", 0.68),
        (-94.0, -38.5, "fern", 1.10), (-94.2, -62.0, "bush", 1.18),
        (-94.0, -66.5, "shrub3", 0.90), (-94.0, -70.5, "fern", 1.08),
        (-94.0, -79.5, "bush", 1.15), (-94.2, -83.5, "shrub2", 0.62),
        # Borde sur-oeste (pradera hacia la carretera curva)
        (-149.0, -35.0, "shrub2", 0.72), (-145.0, -32.0, "bush", 1.25),
        (-141.0, -29.0, "shrub3", 0.95), (-137.0, -27.0, "bush", 1.18),
        (-132.5, -24.5, "shrub2", 0.68), (-152.5, -42.0, "bush", 1.22),
        (-154.0, -50.0, "shrub2", 0.75), (-153.5, -58.0, "bush", 1.18),
        (-151.0, -66.0, "shrub3", 0.92), (-148.0, -76.0, "bush", 1.10),
    ]
    for idx, (u, v, kind, sc) in enumerate(shrub_anchors_uv):
        wx, wy = uv_to_world(u, v)
        if not is_blocked(wx, wy, pad_margin=0.0):
            spawn_inst(kind, idx, wx, wy, -0.068, sc * 1.28)
            counts["shrub"] += 1
            # Acompañar arbustos grandes con 2 helechos/calatheas bajas en la base para volumen frondoso
            if kind in ("bush", "shrub2"):
                for sub_i in range(2):
                    wx2 = wx + rng.uniform(-1.05, 1.05)
                    wy2 = wy + rng.uniform(-1.05, 1.05)
                    if not is_blocked(wx2, wy2):
                        spawn_inst("fern" if (idx + sub_i) % 2 == 0 else "calathea", 200 + idx * 2 + sub_i, wx2, wy2, -0.068, rng.uniform(0.95, 1.32))
                        counts["shrub"] += 1

    # 2. ~380 matas instanciadas de grama tropical agrupadas orgánicamente (escala 1.15..2.05)
    attempts = 0
    while counts["grass"] < 380 and attempts < 2400:
        attempts += 1
        vv = rng.uniform(-84.5, -21.5)
        u_w = interp_road_east_u(vv) + 1.5
        uu = rng.uniform(u_w, -92.8)
        wx, wy = uv_to_world(uu, vv)
        if is_blocked(wx, wy, pad_margin=0.10):
            continue
        prob = 0.85 if vv > -58.0 or uu < -142.0 or uu > -97.5 else 0.50
        if rng.random() > prob:
            continue
        clump_n = rng.randint(2, 4)
        for _ in range(clump_n):
            if counts["grass"] >= 380:
                break
            jx = wx + rng.uniform(-1.1, 1.1)
            jy = wy + rng.uniform(-1.1, 1.1)
            if is_blocked(jx, jy, pad_margin=0.05):
                continue
            sc = rng.uniform(1.12, 2.08)
            spawn_inst("grass", counts["grass"], jx, jy, -0.072, sc)
            counts["grass"] += 1

    # 3. 4 Palmas (Date Palm SVBC) con rotación/escala variada en el borde SW
    palm_uvs = [
        (-152.0, -39.0, 0.95),
        (-150.5, -55.5, 1.08),
        (-144.5, -34.0, 0.88),
        (-134.0, -25.5, 0.98),
    ]
    for idx, (u, v, sc) in enumerate(palm_uvs):
        wx, wy = uv_to_world(u, v)
        if not is_blocked(wx, wy, pad_margin=0.0):
            spawn_inst("palm", idx, wx, wy, -0.10, sc, yaw=rng.uniform(0.0, math.tau))
            counts["palm"] += 1

    return counts


def _compute_signature() -> str:
    h = hashlib.sha256()
    h.update(SCRIPT_VERSION.encode("utf-8"))
    for p in (V0_APRON_E, V1_NW_CORNER, V2_BAY_NW, V3_BAY_NE, V4_BAY_SE, V5_BAY_E_GSE, V6_BOT_W, V7_BOT_NE, V8_BOT_SE, V9_BOT_Z2):
        h.update(f"{p[0]:.3f},{p[1]:.3f};".encode("utf-8"))
    return h.hexdigest()[:16]


def run_in_blender(args: argparse.Namespace) -> None:
    import bpy

    sig = _compute_signature()
    existing_sig = bpy.context.scene.get("realismo_arff_west_v1_sig", "")
    col_exists = bpy.data.collections.get(COL_NAME) is not None
    already_applied = (existing_sig == sig) and col_exists and len(bpy.data.collections[COL_NAME].objects) >= 20

    report: dict[str, Any] = {
        "blend": bpy.data.filepath,
        "script_version": SCRIPT_VERSION,
        "sig": sig,
        "already_applied": already_applied,
        "changed": False,
        "dry_run": args.dry_run,
        "planned_fence_pts": {
            "V0_ApronN_E": [round(x, 2) for x in V0_APRON_E],
            "V1_NW_Corner": [round(x, 2) for x in V1_NW_CORNER],
            "V_GATE_N": [round(x, 2) for x in V_GATE_N],
            "V_GATE_S": [round(x, 2) for x in V_GATE_S],
            "V2_BAY_NW": [round(x, 2) for x in V2_BAY_NW],
            "V3_BAY_NE": [round(x, 2) for x in V3_BAY_NE],
            "V4_BAY_SE": [round(x, 2) for x in V4_BAY_SE],
            "V5_BAY_E_GSE": [round(x, 2) for x in V5_BAY_E_GSE],
            "V6_BOT_W": [round(x, 2) for x in V6_BOT_W],
            "V7_BOT_NE": [round(x, 2) for x in V7_BOT_NE],
            "V8_BOT_SE": [round(x, 2) for x in V8_BOT_SE],
            "V9_BOT_Z2": [round(x, 2) for x in V9_BOT_Z2],
        },
    }

    if args.dry_run:
        report["changed"] = not already_applied
        report["unpacked_file_images"] = [
            im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None
        ]
        _write_report(args.report, report)
        print(json.dumps(report, indent=2), flush=True)
        return

    if already_applied and not args.force:
        report["unpacked_file_images"] = [
            im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None
        ]
        _write_report(args.report, report)
        print(json.dumps(report, indent=2), flush=True)
        return

    col = _ensure_collection(bpy, COL_NAME, PARENT_COL_NAME, clear_existing=True)
    mats = _build_arff_materials(bpy)
    report["fence"] = _build_perimeter_fence(bpy, col, mats)
    report["ground"] = _build_compound_ground_and_pads(bpy, col, mats)
    report["buildings"] = _upgrade_buildings(bpy, col, mats)
    report["vegetation"] = _scatter_vegetation(bpy, col)

    # Empaquetar absolutamente todas las texturas Poly Haven 2K dentro del .blend
    bpy.ops.file.pack_all()
    unpacked = [im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None]
    report["unpacked_file_images"] = unpacked
    if unpacked:
        raise RuntimeError(f"Quedaron imágenes FILE sin empaquetar: {unpacked}")

    # Asegurar visibilidad en VL_Exterior_Aereo_50km
    vl = bpy.context.scene.view_layers.get("VL_Exterior_Aereo_50km")
    if vl is not None:
        def _unexclude(lc: Any) -> None:
            if lc.name == COL_NAME:
                lc.exclude = False
            for ch in lc.children:
                _unexclude(ch)
        _unexclude(vl.layer_collection)

    bpy.context.scene["realismo_arff_west_v1_sig"] = sig
    report["collection_objects"] = len(col.objects)
    report["changed"] = True

    blend_path = Path(bpy.data.filepath)
    tmp_path = blend_path.with_suffix(".arff_west.tmp.blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp_path), compress=True)
    os.replace(tmp_path, blend_path)
    report["saved_bytes"] = blend_path.stat().st_size

    _write_report(args.report, report)
    print(json.dumps(report, indent=2), flush=True)


def _write_report(path_str: str | None, data: dict[str, Any]) -> None:
    if not path_str:
        return
    rp = Path(path_str)
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    if "--" in sys.argv:
        argv = sys.argv[sys.argv.index("--") + 1 :]
        ap = argparse.ArgumentParser()
        ap.add_argument("--dry-run", action="store_true")
        ap.add_argument("--force", action="store_true")
        ap.add_argument("--report", type=str, default=None)
        args = ap.parse_args(argv)
        run_in_blender(args)
        return

    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", type=str, default=str(MASTER_BLEND))
    ap.add_argument("--blender", type=str, default=str(DEFAULT_BLENDER))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--report", type=str, default=None)
    args = ap.parse_args()

    cmd = [args.blender, "--background", args.blend, "--python", __file__, "--"]
    if args.dry_run:
        cmd.append("--dry-run")
    if args.force:
        cmd.append("--force")
    if args.report:
        cmd.extend(["--report", args.report])
    raise SystemExit(subprocess.call(cmd))


if __name__ == "__main__":
    main()
