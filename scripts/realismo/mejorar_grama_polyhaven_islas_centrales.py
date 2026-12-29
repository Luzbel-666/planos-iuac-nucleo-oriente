"""
scripts/realismo/mejorar_grama_polyhaven_islas_centrales.py

Elimina la losa/borde tipo "alfombra" de los 6 parterres centrales de la plaza
BAER (`Isla_Central_Cesped_NC/SC/NE/SE/NO/SO`), reemplaza el suelo plano por
tierra orgánica oscura 2K (`forrest_ground_01` + `brown_mud_dry`) a ras del
concreto (`Z = 0.140 m`, solo +2 mm sobre `Isla_Central_Relleno` = 0.138 m para
evitar Z-fighting sin escalón), e instala un mix fotorrealista oficial de
Poly Haven **70% `grass_medium_01` + 30% `grass_bermuda_01`** con canal Alpha
real, `Translucent BSDF` y espigas doradas `seedling_*`.

Cambios clave (`baer_grama_polyhaven_v8`):
  1. Rebaja la cara superior de `Isla_Central_Cesped_*` de `Z = 0.154 m` a
     `Z = 0.1400 m` (elimina el escalón vertical de 1.6 cm que parecía una
     alfombra plástica pegada encima de la acera).
  2. Convierte `Ext_Cesped_PBR` (usado únicamente por estos 11 parterres) en
     tierra/mantillo orgánico oscuro con relieve 2K (`forrest_ground_01` +
     `brown_mud_dry`), de modo que entre las briznas asome tierra real y nunca
     una lámina verde plana.
  3. Carga mallas oficiales de `grass_medium_01_2k.blend` (`LOD2`) y de
     `grass_bermuda_01_2k.blend` con sus 4 mapas 2K oficiales empaquetados y
     shader nativo Blender 3.6/4.x (`Principled + Translucent + Transparent`
     con recorte Alpha nítido `blend_method='CLIP'`).
  4. Construye 7 plantillas compuestas en
     `SEC_09_Plantillas_Tecnicas_Ocultas/_Tpl_BAER_Islas_Grass_Patches`:
       - 5 parches densos de `grass_medium_01` (~71%)
       - 2 parches densos de `grass_bermuda_01` (~29%, incl. `seedling_*`)
     Sembrados con `margin = 0.08 m` para que las briznas rompan orgánicamente
     el borde recto del concreto (cero franja pelada, cero efecto alfombra).

Compatible con Blender 3.6.23 LTS y Blender 4.x (save atómico, pack_all).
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
PH_BERMUDA_DIR = PH_ROOT / "grass_bermuda_01"
PH_BERMUDA_BLEND = PH_BERMUDA_DIR / "grass_bermuda_01_2k.blend"
PH_BERMUDA_TEX_DIR = PH_BERMUDA_DIR / "textures"
PH_MEDIUM_DIR = PH_ROOT / "grass_medium_01"
PH_MEDIUM_BLEND = PH_MEDIUM_DIR / "grass_medium_01_2k.blend"
PH_MEDIUM_TEX_DIR = PH_MEDIUM_DIR / "textures"
PH_MUD_DIR = PH_ROOT / "earth_ground" / "brown_mud_dry"
MASTER_BLEND = WORKSPACE / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L4.blend"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

SCRIPT_VERSION = "baer_grama_polyhaven_v9"
PATCH_COL_NAME = "_Tpl_BAER_Islas_Grass_Patches"
SCATTER_OBJ_NAME = "BAER_Grama3D_Islas_Centrales"
SCATTER_COL_NAME = "Realismo_Grama_3D_PolyHaven"
NG_NAME = "GN_BAER_Grama3D_Islas_Centrales"
BERMUDA_MAT_NAME = "Mat_BAER_Bermuda_01_Official"
MEDIUM_MAT_NAME = "Mat_BAER_Medium_01_Official"
TARGET_TOP_Z = 0.1400  # +2 mm sobre Isla_Central_Relleno (0.138 m): a ras, sin Z-fighting

TARGET_BEDS = [
    "Isla_Central_Cesped_NC",
    "Isla_Central_Cesped_SC",
    "Isla_Central_Cesped_NE",
    "Isla_Central_Cesped_SE",
    "Isla_Central_Cesped_NO",
    "Isla_Central_Cesped_SO",
]
EXTRA_BEDS = [
    "Isla_Divisoria_Der_Bismarckia_Relleno",
    "Isla_Divisoria_Oeste_Seg1_Relleno",
    "Isla_Divisoria_Oeste_Seg2_Relleno",
    "Isla_Jardin_Guardia_Relleno",
    "Isla_Jardin_Volado_Relleno",
]

BERMUDA_BASE_TUFTS = [
    "grass_bermuda_01_medium_a",
    "grass_bermuda_01_medium_b",
    "grass_bermuda_01_medium_c",
    "grass_bermuda_01_medium_d",
    "grass_bermuda_01_medium_e",
    "grass_bermuda_01_medium_f",
    "grass_bermuda_01_small_a",
    "grass_bermuda_01_small_b",
    "grass_bermuda_01_small_c",
    "grass_bermuda_01_small_d",
    "grass_bermuda_01_small_e",
    "grass_bermuda_01_small_f",
    "grass_bermuda_01_flattened_a",
]
BERMUDA_SINGLE_TUFTS = [
    "grass_bermuda_01_single_a",
    "grass_bermuda_01_single_b",
]
BERMUDA_SEEDLING_TUFTS = [
    "grass_bermuda_01_seedling_a",
    "grass_bermuda_01_seedling_b",
    "grass_bermuda_01_seedling_c",
    "grass_bermuda_01_seedling_d",
]

# Nombres candidatos de LOD2 en grass_medium_01_2k.blend (estáticos o geonodes)
MEDIUM_CLUMP_CANDIDATES = [
    "large_a_LOD2",
    "large_b_LOD2",
    "large_c_LOD2",
    "mid_a_LOD2",
    "mid_b_LOD2",
    "mid_c_LOD2",
    "small_a_LOD2",
    "small_b_LOD2",
    "tall_a_LOD2",
    "tall_b_LOD2",
    "tall_c_LOD2",
]
OBSOLETE_MATS = ["Mat_BAER_Grass_Medium_3D"]


def _spec_input(bsdf: Any) -> Any:
    return bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")


def _mix_rgba_inputs(node: Any) -> tuple[Any, Any]:
    rgba = [s for s in node.inputs if s.type == "RGBA"]
    return rgba[0], rgba[1]


def _mix_rgba_output(node: Any) -> Any:
    return [s for s in node.outputs if s.type == "RGBA"][0]


def _get_or_load_packed(bpy: Any, base_dir: Path | None, fname: str, colorspace: str) -> Any:
    im = bpy.data.images.get(fname)
    if im is not None and im.packed_file is not None:
        im.colorspace_settings.name = colorspace
        return im
    if base_dir is None:
        raise FileNotFoundError(f"Imagen empaquetada no encontrada en escena: {fname}")
    path = base_dir / fname
    if not path.is_file():
        raise FileNotFoundError(f"Falta mapa Poly Haven: {path}")
    if im is not None:
        bpy.data.images.remove(im, do_unlink=True)
    im = bpy.data.images.load(str(path), check_existing=False)
    im.name = fname
    im.colorspace_settings.name = colorspace
    im.pack()
    return im


def _flush_central_bed_heights(bpy: Any) -> dict[str, Any]:
    """Baja los vértices superiores de `Isla_Central_Cesped_*` de Z=0.154 m a
    Z=0.1400 m (+2 mm sobre `Isla_Central_Relleno` = 0.138 m) para quitar el
    escalón vertical tipo alfombra."""
    moved: dict[str, int] = {}
    for nm in TARGET_BEDS:
        obj = bpy.data.objects.get(nm)
        if obj is None or obj.type != "MESH":
            continue
        mw = obj.matrix_world
        mwi = mw.inverted()
        n = 0
        for v in obj.data.vertices:
            wv = mw @ v.co
            if wv.z > 0.1425:
                wv.z = TARGET_TOP_Z
                v.co = mwi @ wv
                n += 1
        if n > 0:
            obj.data.update()
        moved[nm] = n
    return {"target_top_z": TARGET_TOP_Z, "moved_verts": moved}


def _upgrade_ext_cesped_to_soil(bpy: Any) -> dict[str, Any]:
    """Convierte `Ext_Cesped_PBR` (solo usado por los 11 parterres con grama 3D)
    en tierra orgánica húmeda/oscura 2K (`forrest_ground_01` + `brown_mud_dry`)
    con relieve marcado, evitando cualquier look de alfombra plástica verde."""
    mat = bpy.data.materials.get("Ext_Cesped_PBR")
    if mat is None:
        raise RuntimeError("No se encontró material Ext_Cesped_PBR")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (860, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (540, 0)
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.18
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Usar mapas 2K ya empaquetados (forrest_ground_01) + brown_mud_dry
    im_fg_d = _get_or_load_packed(bpy, None, "forrest_ground_01_diff_2k.jpg", "sRGB")
    im_fg_a = _get_or_load_packed(bpy, None, "forrest_ground_01_ao_2k.jpg", "Non-Color")
    im_fg_r = _get_or_load_packed(bpy, None, "forrest_ground_01_rough_2k.jpg", "Non-Color")
    im_fg_n = _get_or_load_packed(bpy, None, "forrest_ground_01_nor_gl_2k.jpg", "Non-Color")
    im_md_d = _get_or_load_packed(bpy, PH_MUD_DIR, "brown_mud_dry_diff_2k.jpg", "sRGB")
    im_md_n = _get_or_load_packed(bpy, PH_MUD_DIR, "brown_mud_dry_nor_gl_2k.jpg", "Non-Color")

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1220, 0)

    mp1 = nt.nodes.new("ShaderNodeMapping")
    mp1.location = (-960, 180)
    mp1.inputs["Scale"].default_value = (0.85, 0.85, 0.85)
    mp1.inputs["Rotation"].default_value = (0.0, 0.0, -math.radians(10.22))
    nt.links.new(geom.outputs["Position"], mp1.inputs["Vector"])

    mp2 = nt.nodes.new("ShaderNodeMapping")
    mp2.location = (-960, -140)
    mp2.inputs["Scale"].default_value = (0.34, 0.34, 0.34)
    mp2.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(31.0))
    nt.links.new(geom.outputs["Position"], mp2.inputs["Vector"])

    def _img(im: Any, mp: Any, loc: tuple[int, int]) -> Any:
        n = nt.nodes.new("ShaderNodeTexImage")
        n.location = loc
        n.image = im
        nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])
        return n

    td1 = _img(im_fg_d, mp1, (-680, 320))
    td2 = _img(im_md_d, mp2, (-680, 80))
    tao = _img(im_fg_a, mp1, (-680, -160))
    tr = _img(im_fg_r, mp1, (-680, -400))
    tn1 = _img(im_fg_n, mp1, (-680, -640))
    tn2 = _img(im_md_n, mp2, (-680, -880))

    ns_at = nt.nodes.new("ShaderNodeTexNoise")
    ns_at.location = (-680, 560)
    ns_at.inputs["Scale"].default_value = 0.28
    ns_at.inputs["Detail"].default_value = 4.5
    ns_at.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], ns_at.inputs["Vector"])

    mx_d = nt.nodes.new("ShaderNodeMix")
    mx_d.data_type = "RGBA"
    mx_d.location = (-360, 240)
    nt.links.new(ns_at.outputs["Fac"], mx_d.inputs["Factor"])
    a, b = _mix_rgba_inputs(mx_d)
    nt.links.new(td1.outputs["Color"], a)
    nt.links.new(td2.outputs["Color"], b)

    mx_ao = nt.nodes.new("ShaderNodeMix")
    mx_ao.data_type = "RGBA"
    mx_ao.blend_type = "MULTIPLY"
    mx_ao.location = (-160, 240)
    mx_ao.inputs["Factor"].default_value = 0.78
    aa, ba = _mix_rgba_inputs(mx_ao)
    nt.links.new(_mix_rgba_output(mx_d), aa)
    nt.links.new(tao.outputs["Color"], ba)

    # Tierra orgánica oscura húmeda en sombra entre briznas (sin tono polvoriento)
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.location = (80, 240)
    hsv.inputs["Hue"].default_value = 0.545
    hsv.inputs["Saturation"].default_value = 0.96
    hsv.inputs["Value"].default_value = 0.12
    nt.links.new(_mix_rgba_output(mx_ao), hsv.inputs["Color"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

    mrr = nt.nodes.new("ShaderNodeMapRange")
    mrr.location = (120, -220)
    mrr.clamp = True
    mrr.inputs["To Min"].default_value = 0.84
    mrr.inputs["To Max"].default_value = 0.98
    nt.links.new(tr.outputs["Color"], mrr.inputs["Value"])
    nt.links.new(mrr.outputs["Result"], bsdf.inputs["Roughness"])

    mx_n = nt.nodes.new("ShaderNodeMix")
    mx_n.data_type = "RGBA"
    mx_n.location = (-200, -640)
    mx_n.inputs["Factor"].default_value = 0.42
    an, bn = _mix_rgba_inputs(mx_n)
    nt.links.new(tn1.outputs["Color"], an)
    nt.links.new(tn2.outputs["Color"], bn)

    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.location = (40, -600)
    nm.inputs["Strength"].default_value = 1.85
    nt.links.new(_mix_rgba_output(mx_n), nm.inputs["Color"])

    ns_b = nt.nodes.new("ShaderNodeTexNoise")
    ns_b.location = (-200, -880)
    ns_b.inputs["Scale"].default_value = 42.0
    ns_b.inputs["Detail"].default_value = 6.5
    nt.links.new(geom.outputs["Position"], ns_b.inputs["Vector"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (280, -600)
    bmp.inputs["Strength"].default_value = 0.42
    bmp.inputs["Distance"].default_value = 0.014
    nt.links.new(ns_b.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(nm.outputs["Normal"], bmp.inputs["Normal"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    return {"material": mat.name, "maps": ["forrest_ground_01_*", "brown_mud_dry_*"]}


def _build_official_grass_material(
    bpy: Any,
    mat_name: str,
    tex_dir: Path,
    prefix: str,
    hsv_sat: float,
    hsv_val: float,
    tr_val: float,
    tr_fac: float,
    hue: float = 0.498,
) -> Any:
    """Construye un shader nativo Blender 3.6/4.x replicando el `NodeGroup`
    oficial de Poly Haven (Rico Cilliers): Principled + Translucent BSDF +
    Transparent BSDF controlado por el mapa `alpha_2k.png`."""
    old_mat = bpy.data.materials.get(mat_name)
    if old_mat is not None:
        bpy.data.materials.remove(old_mat, do_unlink=True)

    mat = bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    mat.blend_method = "CLIP"
    if hasattr(mat, "shadow_method"):
        mat.shadow_method = "CLIP"
    if hasattr(mat, "alpha_threshold"):
        mat.alpha_threshold = 0.45
    mat.use_backface_culling = False

    nt = mat.node_tree
    nt.nodes.clear()

    im_d = _get_or_load_packed(bpy, tex_dir, f"{prefix}_diff_2k.jpg", "sRGB")
    im_a = _get_or_load_packed(bpy, tex_dir, f"{prefix}_alpha_2k.png", "Non-Color")
    im_r = _get_or_load_packed(bpy, tex_dir, f"{prefix}_rough_2k.exr", "Non-Color")
    im_n = _get_or_load_packed(bpy, tex_dir, f"{prefix}_nor_gl_2k.exr", "Non-Color")

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1160, 0)

    def _img(im: Any, loc: tuple[int, int]) -> Any:
        n = nt.nodes.new("ShaderNodeTexImage")
        n.location = loc
        n.image = im
        n.extension = "CLIP"
        nt.links.new(tc.outputs["UV"], n.inputs["Vector"])
        return n

    td = _img(im_d, (-860, 320))
    tr = _img(im_r, (-860, 20))
    tn = _img(im_n, (-860, -280))
    ta = _img(im_a, (-860, -580))

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-860, 620)
    ns_var = nt.nodes.new("ShaderNodeTexNoise")
    ns_var.location = (-600, 620)
    ns_var.inputs["Scale"].default_value = 0.55
    ns_var.inputs["Detail"].default_value = 3.0
    ns_var.inputs["Roughness"].default_value = 0.50
    nt.links.new(geom.outputs["Position"], ns_var.inputs["Vector"])

    ramp_var = nt.nodes.new("ShaderNodeValToRGB")
    ramp_var.location = (-360, 620)
    ramp_var.color_ramp.elements[0].position = 0.25
    ramp_var.color_ramp.elements[0].color = (0.76, 0.88, 0.66, 1.0)
    ramp_var.color_ramp.elements[1].position = 0.78
    ramp_var.color_ramp.elements[1].color = (1.16, 1.12, 0.84, 1.0)
    nt.links.new(ns_var.outputs["Fac"], ramp_var.inputs["Fac"])

    hsv_d = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_d.location = (-500, 320)
    hsv_d.inputs["Hue"].default_value = hue
    hsv_d.inputs["Saturation"].default_value = hsv_sat
    hsv_d.inputs["Value"].default_value = hsv_val
    nt.links.new(td.outputs["Color"], hsv_d.inputs["Color"])

    mx_col = nt.nodes.new("ShaderNodeMix")
    mx_col.data_type = "RGBA"
    mx_col.blend_type = "MULTIPLY"
    mx_col.location = (-160, 340)
    mx_col.inputs["Factor"].default_value = 0.44
    ac, bc = _mix_rgba_inputs(mx_col)
    nt.links.new(hsv_d.outputs["Color"], ac)
    nt.links.new(ramp_var.outputs["Color"], bc)

    hsv_tr = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_tr.location = (-160, 120)
    hsv_tr.inputs["Hue"].default_value = hue - 0.003
    hsv_tr.inputs["Saturation"].default_value = hsv_sat + 0.06
    hsv_tr.inputs["Value"].default_value = tr_val
    nt.links.new(_mix_rgba_output(mx_col), hsv_tr.inputs["Color"])

    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.location = (-440, -240)
    nm.inputs["Strength"].default_value = 1.0
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, 260)
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.44
    nt.links.new(_mix_rgba_output(mx_col), bsdf.inputs["Base Color"])
    nt.links.new(tr.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    translucent = nt.nodes.new("ShaderNodeBsdfTranslucent")
    translucent.location = (180, -80)
    nt.links.new(hsv_tr.outputs["Color"], translucent.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], translucent.inputs["Normal"])

    mx_grass = nt.nodes.new("ShaderNodeMixShader")
    mx_grass.location = (520, 120)
    mx_grass.inputs["Fac"].default_value = tr_fac
    nt.links.new(bsdf.outputs["BSDF"], mx_grass.inputs[1])
    nt.links.new(translucent.outputs["BSDF"], mx_grass.inputs[2])

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (520, -120)
    transp.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)

    mx_alpha = nt.nodes.new("ShaderNodeMixShader")
    mx_alpha.location = (760, 0)
    nt.links.new(ta.outputs["Color"], mx_alpha.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mx_alpha.inputs[1])
    nt.links.new(mx_grass.outputs["Shader"], mx_alpha.inputs[2])

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (980, 0)
    nt.links.new(mx_alpha.outputs["Shader"], out.inputs["Surface"])

    return mat


def _append_mesh_transformed(bm_out: Any, uv_out: Any, bmesh_mod: Any, src_me: Any, mat_xf: Any) -> None:
    bm_tmp = bmesh_mod.new()
    bm_tmp.from_mesh(src_me)
    uv_tmp = bm_tmp.loops.layers.uv.active
    bmesh_mod.ops.transform(bm_tmp, matrix=mat_xf, verts=bm_tmp.verts)
    v_map: dict[Any, Any] = {}
    for v in bm_tmp.verts:
        v_map[v] = bm_out.verts.new(v.co)
    for f in bm_tmp.faces:
        try:
            nf = bm_out.faces.new([v_map[v] for v in f.verts])
        except ValueError:
            continue
        nf.material_index = 0
        nf.smooth = f.smooth
        if uv_tmp is not None:
            for nl, ol in zip(nf.loops, f.loops):
                nl[uv_out].uv = ol[uv_tmp].uv
    bm_tmp.free()


def _cleanup_temp_imports(bpy: Any, temp_objs: list[Any], keep_mats: set[str]) -> None:
    for o in temp_objs:
        me_tmp = o.data if o.type == "MESH" else None
        if o.name in bpy.data.objects:
            bpy.data.objects.remove(o, do_unlink=True)
        if me_tmp is not None and me_tmp.name in bpy.data.meshes and me_tmp.users == 0:
            bpy.data.meshes.remove(me_tmp, do_unlink=True)
    for m in list(bpy.data.materials):
        if (m.name.startswith("grass_bermuda_01") or m.name.startswith("grass_medium_01")) and m.name not in keep_mats and m.users == 0:
            bpy.data.materials.remove(m, do_unlink=True)
    for im in list(bpy.data.images):
        if im.name in (
            "grass_bermuda_01_diff.png",
            "grass_bermuda_01_rough.png",
            "grass_bermuda_01_nor_gl.png",
            "grass_bermuda_01_alpha.png",
            "grass_medium_01_diff.png",
            "grass_medium_01_dry_diff.png",
            "grass_medium_01_rough.png",
            "grass_medium_01_nor_gl.png",
            "grass_medium_01_alpha.png",
        ):
            if im.packed_file is None or im.users == 0:
                bpy.data.images.remove(im, do_unlink=True)


def _load_objects_by_name(bpy: Any, blend_path: Path, wanted: list[str]) -> tuple[dict[str, Any], list[Any]]:
    with bpy.data.libraries.load(str(blend_path), link=False) as (data_from, data_to):
        avail = set(data_from.objects)
        missing = [n for n in wanted if n not in avail]
        if missing:
            raise RuntimeError(f"Faltan objetos en {blend_path}: {missing}")
        data_to.objects = list(wanted)
    pairs = [(orig, o) for orig, o in zip(wanted, data_to.objects) if o is not None]
    meshes = {orig: o.data for orig, o in pairs if o.type == "MESH"}
    return meshes, [o for _, o in pairs]


def _resolve_medium_names(bpy: Any) -> list[str]:
    with bpy.data.libraries.load(str(PH_MEDIUM_BLEND), link=False) as (data_from, _):
        avail = set(data_from.objects)
    resolved: list[str] = []
    for suf in MEDIUM_CLUMP_CANDIDATES:
        for cand in (f"grass_medium_01_{suf}", f"grass_medium_01_geonodes_{suf}"):
            if cand in avail:
                resolved.append(cand)
                break
    if len(resolved) < 5:
        raise RuntimeError(f"Muy pocas variantes LOD2 en grass_medium_01_2k.blend: {resolved}")
    return resolved


def _build_mixed_patch_collection(bpy: Any, bmesh_mod: Any, mathutils_mod: Any) -> tuple[Any, dict[str, Any]]:
    """Crea 7 plantillas ligeras en `SEC_09_Plantillas_Tecnicas_Ocultas`:
      - 5 parches `grass_medium_01` (~71%)
      - 2 parches `grass_bermuda_01` (~29%, con `seedling_*` doradas)
    """
    for p in (PH_BERMUDA_BLEND, PH_MEDIUM_BLEND):
        if not p.is_file():
            raise FileNotFoundError(f"Falta asset Poly Haven: {p}")

    mat_bermuda = _build_official_grass_material(
        bpy, BERMUDA_MAT_NAME, PH_BERMUDA_TEX_DIR, "grass_bermuda_01",
        hsv_sat=1.22, hsv_val=1.06, tr_val=1.48, tr_fac=0.35, hue=0.502,
    )
    mat_medium = _build_official_grass_material(
        bpy, MEDIUM_MAT_NAME, PH_MEDIUM_TEX_DIR, "grass_medium_01",
        hsv_sat=1.20, hsv_val=1.04, tr_val=1.46, tr_fac=0.34, hue=0.506,
    )
    keep_mats = {BERMUDA_MAT_NAME, MEDIUM_MAT_NAME}

    for old_mn in OBSOLETE_MATS:
        om = bpy.data.materials.get(old_mn)
        if om is not None:
            bpy.data.materials.remove(om, do_unlink=True)

    sec09 = bpy.data.collections.get("SEC_09_Plantillas_Tecnicas_Ocultas") or bpy.context.scene.collection
    patch_col = bpy.data.collections.get(PATCH_COL_NAME)
    if patch_col is not None:
        for o in list(patch_col.objects):
            old_me = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if old_me is not None and old_me.users == 0:
                bpy.data.meshes.remove(old_me, do_unlink=True)
    else:
        patch_col = bpy.data.collections.new(PATCH_COL_NAME)

    if patch_col.name not in [ch.name for ch in sec09.children]:
        for col in list(bpy.data.collections):
            if patch_col.name in [ch.name for ch in col.children]:
                col.children.unlink(patch_col)
        if patch_col.name in [ch.name for ch in bpy.context.scene.collection.children]:
            bpy.context.scene.collection.children.unlink(patch_col)
        sec09.children.link(patch_col)
    patch_col.hide_render = False
    patch_col.hide_viewport = False

    Matrix = mathutils_mod.Matrix
    Euler = mathutils_mod.Euler
    Vector = mathutils_mod.Vector

    rng = random.Random(2026122908)
    patch_stats: list[dict[str, Any]] = []

    def _save_patch(pname: str, bm_out: Any, mat: Any, species: str, items: int) -> None:
        old_me = bpy.data.meshes.get(pname + "_Mesh")
        if old_me is not None:
            bpy.data.meshes.remove(old_me, do_unlink=True)
        me = bpy.data.meshes.new(pname + "_Mesh")
        bm_out.to_mesh(me)
        bm_out.free()
        me.materials.append(mat)
        me.update()
        ob = bpy.data.objects.new(pname, me)
        ob.location = (0.0, 0.0, 0.0)
        ob.hide_render = False
        ob.hide_viewport = False
        patch_col.objects.link(ob)
        patch_stats.append({
            "name": pname,
            "species": species,
            "items": items,
            "verts": len(me.vertices),
            "polys": len(me.polygons),
            "dims": [round(float(d), 3) for d in ob.dimensions],
        })

    # 1) 5 parches densos de `grass_medium_01` (espesura exuberante ~0.34 m)
    med_names = _resolve_medium_names(bpy)
    med_large = [n for n in med_names if "large_" in n]
    med_mid = [n for n in med_names if "mid_" in n]
    med_small = [n for n in med_names if "small_" in n]
    med_tall = [n for n in med_names if "tall_" in n]

    med_meshes, med_temps = _load_objects_by_name(bpy, PH_MEDIUM_BLEND, med_names)
    try:
        for pid in range(5):
            bm_out = bmesh_mod.new()
            uv_out = bm_out.loops.layers.uv.new("UVMap")
            plan: list[tuple[str, float, float, float, float]] = []
            # Base central robusta (`large` o `mid`) + anillo de relleno (`small` + `mid`) + 1 mechón alto ocasional
            center_pool = med_large if (pid < 3 and med_large) else (med_mid or med_large)
            plan.append((rng.choice(center_pool), 0.0, 0.0, rng.uniform(0.95, 1.15), rng.uniform(0.76, 0.94)))
            ring_pool = (med_small + med_mid) or med_names
            for i in range(4):
                ang = i * (math.tau / 4.0) + rng.uniform(-0.35, 0.35)
                r = rng.uniform(0.08, 0.14)
                plan.append((rng.choice(ring_pool), r * math.cos(ang), r * math.sin(ang), rng.uniform(0.85, 1.10), rng.uniform(0.68, 0.92)))
            if pid % 2 == 0 and med_tall:
                ang = rng.uniform(0.0, math.tau)
                r = rng.uniform(0.02, 0.10)
                plan.append((rng.choice(med_tall), r * math.cos(ang), r * math.sin(ang), rng.uniform(0.78, 0.98), rng.uniform(0.56, 0.72)))

            for cname, tx, ty, sc_xy, sc_z in plan:
                mat_xf = (
                    Matrix.Translation(Vector((tx, ty, -0.006)))
                    @ Euler((rng.uniform(-0.08, 0.08), rng.uniform(-0.08, 0.08), rng.uniform(0.0, math.tau)), "XYZ").to_matrix().to_4x4()
                    @ Matrix.Diagonal((sc_xy, sc_xy, sc_z, 1.0))
                )
                _append_mesh_transformed(bm_out, uv_out, bmesh_mod, med_meshes[cname], mat_xf)

            _save_patch(f"BAER_Mix_Medium_{pid:02d}", bm_out, mat_medium, "grass_medium_01", len(plan))
    finally:
        _cleanup_temp_imports(bpy, med_temps, keep_mats)

    # 2) 2 parches muy densos de `grass_bermuda_01` (con espigas doradas `seedling_*`)
    berm_names = BERMUDA_BASE_TUFTS + BERMUDA_SINGLE_TUFTS + BERMUDA_SEEDLING_TUFTS
    berm_meshes, berm_temps = _load_objects_by_name(bpy, PH_BERMUDA_BLEND, berm_names)
    try:
        for pid in range(2):
            bm_out = bmesh_mod.new()
            uv_out = bm_out.loops.layers.uv.new("UVMap")
            plan_b: list[tuple[str, float, float, float, float]] = []
            for _ in range(74):
                r = 0.175 * math.sqrt(rng.random())
                ang = rng.uniform(0.0, math.tau)
                plan_b.append((rng.choice(BERMUDA_BASE_TUFTS), r * math.cos(ang), r * math.sin(ang), rng.uniform(1.05, 1.38), rng.uniform(0.95, 1.32)))
            for _ in range(10):
                r = 0.165 * math.sqrt(rng.random())
                ang = rng.uniform(0.0, math.tau)
                plan_b.append((rng.choice(BERMUDA_SINGLE_TUFTS), r * math.cos(ang), r * math.sin(ang), rng.uniform(1.00, 1.25), rng.uniform(0.75, 1.02)))
            for _ in range(4):
                r = 0.155 * math.sqrt(rng.random())
                ang = rng.uniform(0.0, math.tau)
                plan_b.append((rng.choice(BERMUDA_SEEDLING_TUFTS), r * math.cos(ang), r * math.sin(ang), rng.uniform(1.00, 1.25), rng.uniform(0.78, 1.04)))

            for cname, tx, ty, sc_xy, sc_z in plan_b:
                mat_xf = (
                    Matrix.Translation(Vector((tx, ty, -0.006)))
                    @ Euler((rng.uniform(-0.18, 0.18), rng.uniform(-0.18, 0.18), rng.uniform(0.0, math.tau)), "XYZ").to_matrix().to_4x4()
                    @ Matrix.Diagonal((sc_xy, sc_xy, sc_z, 1.0))
                )
                _append_mesh_transformed(bm_out, uv_out, bmesh_mod, berm_meshes[cname], mat_xf)

            _save_patch(f"BAER_Mix_Bermuda_{pid:02d}", bm_out, mat_bermuda, "grass_bermuda_01", len(plan_b))
    finally:
        _cleanup_temp_imports(bpy, berm_temps, keep_mats)

    return patch_col, {
        "materials": [BERMUDA_MAT_NAME, MEDIUM_MAT_NAME],
        "mix_ratio": "5 medium (71%) / 2 bermuda (29%)",
        "medium_sources": med_names,
        "patches": patch_stats,
    }


def _point_in_poly_2d(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    px, py = poly[-1]
    for qx, qy in poly:
        if ((qy > y) != (py > y)) and (x < (px - qx) * (y - qy) / (py - qy + 1e-12) + qx):
            inside = not inside
        px, py = qx, qy
    return inside


def _dist_to_poly_edges(x: float, y: float, poly: list[tuple[float, float]]) -> float:
    best = 1e9
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / l2))
        d = math.hypot(x - (ax + t * dx), y - (ay + t * dy))
        if d < best:
            best = d
    return best


def _build_scatter_object(bpy: Any, patch_col: Any) -> dict[str, Any]:
    rng = random.Random(2026122908)
    pts: list[tuple[float, float, float]] = []
    rots_z: list[float] = []
    tilts_x: list[float] = []
    tilts_y: list[float] = []
    scales_xy: list[float] = []
    scales_z: list[float] = []
    per_bed: dict[str, int] = {}

    for nm in TARGET_BEDS + EXTRA_BEDS:
        obj = bpy.data.objects.get(nm)
        if obj is None or obj.type != "MESH":
            continue
        mw = obj.matrix_world
        nmat = mw.to_3x3()
        top_faces = [p for p in obj.data.polygons if (nmat @ p.normal).z > 0.85]
        cnt = 0
        # Malla tupida + jitter acotado => cobertura verde frondosa sin calvas ni alfombra elevada
        step = 0.185 if nm in TARGET_BEDS else 0.28
        margin = 0.085 if nm in TARGET_BEDS else 0.14
        for p in top_faces:
            wverts = [mw @ obj.data.vertices[vi].co for vi in p.vertices]
            poly2d = [(v.x, v.y) for v in wverts]
            z_top = sum(v.z for v in wverts) / len(wverts)
            x0, x1 = min(a for a, _ in poly2d), max(a for a, _ in poly2d)
            y0, y1 = min(b for _, b in poly2d), max(b for _, b in poly2d)
            nx = max(1, int((x1 - x0) / step))
            ny = max(1, int((y1 - y0) / step))
            for ix in range(nx):
                for iy in range(ny):
                    jx = x0 + (ix + rng.uniform(0.18, 0.82)) * (x1 - x0) / nx
                    jy = y0 + (iy + rng.uniform(0.18, 0.82)) * (y1 - y0) / ny
                    if not _point_in_poly_2d(jx, jy, poly2d):
                        continue
                    edist = _dist_to_poly_edges(jx, jy, poly2d)
                    if edist < margin:
                        continue
                    pts.append((jx, jy, z_top - 0.005))
                    rots_z.append(rng.uniform(0.0, math.tau))
                    tilts_x.append(rng.uniform(-0.07, 0.07))
                    tilts_y.append(rng.uniform(-0.07, 0.07))
                    # Borde sutilmente más bajo para transición orgánica contra el concreto
                    edge_fac = 0.86 if edist < 0.19 else 1.0
                    scales_xy.append(rng.uniform(1.06, 1.26) * (0.94 if edist < 0.16 else 1.0))
                    scales_z.append(rng.uniform(0.84, 1.16) * edge_fac)
                    cnt += 1
        per_bed[nm] = cnt

    old_o = bpy.data.objects.get(SCATTER_OBJ_NAME)
    if old_o is not None:
        bpy.data.objects.remove(old_o, do_unlink=True)
    old_me = bpy.data.meshes.get(SCATTER_OBJ_NAME + "_Mesh")
    if old_me is not None:
        bpy.data.meshes.remove(old_me, do_unlink=True)

    me = bpy.data.meshes.new(SCATTER_OBJ_NAME + "_Mesh")
    me.from_pydata(pts, [], [])
    for aname, vals in (
        ("grama_rot_z", rots_z),
        ("grama_tilt_x", tilts_x),
        ("grama_tilt_y", tilts_y),
        ("grama_scale_xy", scales_xy),
        ("grama_scale_z", scales_z),
    ):
        attr = me.attributes.new(name=aname, type="FLOAT", domain="POINT")
        attr.data.foreach_set("value", vals)
    me.update()

    ob = bpy.data.objects.new(SCATTER_OBJ_NAME, me)
    ob.hide_viewport = False
    ob.hide_render = False
    col = bpy.data.collections.get(SCATTER_COL_NAME) or bpy.context.scene.collection
    col.objects.link(ob)

    old_ng = bpy.data.node_groups.get(NG_NAME)
    if old_ng is not None:
        bpy.data.node_groups.remove(old_ng, do_unlink=True)
    ng = bpy.data.node_groups.new(NG_NAME, "GeometryNodeTree")
    ng.inputs.new("NodeSocketGeometry", "Geometry")
    ng.outputs.new("NodeSocketGeometry", "Geometry")

    n_in = ng.nodes.new("NodeGroupInput")
    n_in.location = (-520, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (460, 0)
    n_col = ng.nodes.new("GeometryNodeCollectionInfo")
    n_col.location = (-300, -180)
    n_col.transform_space = "RELATIVE"
    n_col.inputs["Separate Children"].default_value = True
    n_col.inputs["Reset Children"].default_value = True
    n_col.inputs["Collection"].default_value = patch_col

    n_rz = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_rz.data_type = "FLOAT"
    n_rz.inputs["Name"].default_value = "grama_rot_z"
    n_tx = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_tx.data_type = "FLOAT"
    n_tx.inputs["Name"].default_value = "grama_tilt_x"
    n_ty = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_ty.data_type = "FLOAT"
    n_ty.inputs["Name"].default_value = "grama_tilt_y"
    n_sxy = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_sxy.data_type = "FLOAT"
    n_sxy.inputs["Name"].default_value = "grama_scale_xy"
    n_sz = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_sz.data_type = "FLOAT"
    n_sz.inputs["Name"].default_value = "grama_scale_z"

    def _float_out(node: Any) -> Any:
        return [s for s in node.outputs if s.name == "Attribute" and s.type == "VALUE"][0]

    n_rot = ng.nodes.new("ShaderNodeCombineXYZ")
    n_scl = ng.nodes.new("ShaderNodeCombineXYZ")
    ng.links.new(_float_out(n_tx), n_rot.inputs["X"])
    ng.links.new(_float_out(n_ty), n_rot.inputs["Y"])
    ng.links.new(_float_out(n_rz), n_rot.inputs["Z"])
    ng.links.new(_float_out(n_sxy), n_scl.inputs["X"])
    ng.links.new(_float_out(n_sxy), n_scl.inputs["Y"])
    ng.links.new(_float_out(n_sz), n_scl.inputs["Z"])

    n_inst = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_inst.location = (180, 0)
    n_inst.inputs["Pick Instance"].default_value = True
    ng.links.new(n_in.outputs["Geometry"], n_inst.inputs["Points"])
    ng.links.new(n_col.outputs["Instances"], n_inst.inputs["Instance"])
    ng.links.new(n_rot.outputs["Vector"], n_inst.inputs["Rotation"])
    ng.links.new(n_scl.outputs["Vector"], n_inst.inputs["Scale"])
    ng.links.new(n_inst.outputs["Instances"], n_out.inputs["Geometry"])

    md = ob.modifiers.new("GN_Grama_BAER", "NODES")
    md.node_group = ng
    md.show_viewport = True
    md.show_render = True

    deps = bpy.context.evaluated_depsgraph_get()
    ev_cnt = 0
    sample_scale = [0.0, 0.0, 0.0]
    for ii in deps.object_instances:
        if ii.parent and ii.parent.original == ob:
            if ev_cnt == 0:
                sample_scale = [round(v, 3) for v in ii.matrix_world.to_scale()]
            ev_cnt += 1
    if ev_cnt == 0 or max(sample_scale) < 0.1:
        raise RuntimeError(f"Instancias inválidas: count={ev_cnt}, sample_scale={sample_scale}")

    return {"total_instances": len(pts), "evaluated_instances": ev_cnt, "sample_scale": sample_scale, "per_bed": per_bed}


def run_in_blender(args: argparse.Namespace) -> None:
    import bpy
    import bmesh
    import mathutils

    sig = hashlib.sha256(SCRIPT_VERSION.encode("utf-8")).hexdigest()[:16]
    existing = bpy.context.scene.get("realismo_baer_grama_ph_sig", "")
    already = (
        existing == sig
        and bpy.data.objects.get(SCATTER_OBJ_NAME) is not None
        and bpy.data.collections.get(PATCH_COL_NAME) is not None
        and bpy.data.materials.get(BERMUDA_MAT_NAME) is not None
        and bpy.data.materials.get(MEDIUM_MAT_NAME) is not None
    )

    report: dict[str, Any] = {
        "blend": bpy.data.filepath,
        "script_version": SCRIPT_VERSION,
        "sig": sig,
        "already_applied": already,
        "changed": False,
        "dry_run": args.dry_run,
    }

    if args.dry_run:
        report["changed"] = not already
        _write_report(args.report, report)
        print(json.dumps(report, indent=2), flush=True)
        return

    if already and not args.force:
        _write_report(args.report, report)
        print(json.dumps(report, indent=2), flush=True)
        return

    report["flushed_beds"] = _flush_central_bed_heights(bpy)
    report["soil_material"] = _upgrade_ext_cesped_to_soil(bpy)
    patch_col, patch_info = _build_mixed_patch_collection(bpy, bmesh, mathutils)
    report["grass_mix"] = patch_info
    report["scatter"] = _build_scatter_object(bpy, patch_col)

    if bpy.context.scene.cycles.transparent_max_bounces < 24:
        bpy.context.scene.cycles.transparent_max_bounces = 24
    report["transparent_max_bounces"] = int(bpy.context.scene.cycles.transparent_max_bounces)

    bpy.ops.file.pack_all()
    unpacked = [im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None]
    report["unpacked_file_images"] = unpacked
    if unpacked:
        raise RuntimeError(f"Imágenes FILE sin empaquetar: {unpacked}")

    bpy.context.scene["realismo_baer_grama_ph_sig"] = sig
    report["changed"] = True

    blend_path = Path(bpy.data.filepath)
    tmp_path = blend_path.with_suffix(".baer_grama.tmp.blend")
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

    cmd = [args.blender, "--background", "--python-exit-code", "1", args.blend, "--python", __file__, "--"]
    if args.dry_run:
        cmd.append("--dry-run")
    if args.force:
        cmd.append("--force")
    if args.report:
        cmd.extend(["--report", args.report])
    raise SystemExit(subprocess.call(cmd))


if __name__ == "__main__":
    main()
