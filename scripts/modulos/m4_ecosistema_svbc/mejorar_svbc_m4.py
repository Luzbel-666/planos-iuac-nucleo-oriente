"""
scripts/modulos/m4_ecosistema_svbc/mejorar_svbc_m4.py

Mejora visual no destructiva del mapa maestro `escenas/escena_aeropuerto_svbc.blend`
para el módulo M4 (Planos IUAC — Núcleo Oriente / SVBC) usando Blender 3.6.23 LTS.

Reglas estrictas respetadas:
  - NO modifica ni sobrescribe `escenas/escena_aeropuerto_svbc.blend`.
  - NO re-ejecuta `scripts/construir_aeropuerto_svbc_blender.py`.
  - NO cambia el origen (0, 0, 0) (`ORIGEN_IUAC_TERMINAL2`) ni la rotación de la escena.
  - Mantiene `Terminal_2` intacto (solo prepara colecciones slot vacías para M1+M2 y M3).
  - Usa `scripts/modulos/_common.py` (`check_blender_36`, `get_bsdf`, `make_col`, `pack_and_save`).
  - PBR Blender 3.6: sRGB en Base Color, Non-Color en Roughness/Metallic/AO/Normal.

Salida:
  `escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend`
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (
    PROJECT_ROOT,
    check_blender_36,
    get_bsdf,
    load_empalme,
    make_col,
    module_paths,
    pack_and_save,
)
from detalle_hangares_seniat_m4 import (
    populate_hangar_aircraft_and_gse,
    upgrade_aduanaseniat_architecture,
    upgrade_hanagares1_architecture,
    upgrade_hanagares2_architecture,
)

BLEND_IN = PROJECT_ROOT / "escenas" / "escena_aeropuerto_svbc.blend"
CONV_TEX_DIR = PROJECT_ROOT / "assets" / "aeropuerto_svbc_fsx" / "converted" / "textures"
PBR_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "pbr_fachada"
M4_PBR_2K_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "m4_svbc" / "pbr_2k"
HDRI_PATH = PROJECT_ROOT / "escenas" / "assets" / "hdri" / "kloofendal_48d_partly_cloudy_puresky_2k.exr"
MOD_AD_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "area_deportiva"
MOD_F360_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "fachada_360"
MOD_M4_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "m4_svbc"
M3_ANALISIS_JSON = (
    PROJECT_ROOT
    / "04_Trabajo en equipo"
    / "M3_Macro_Zona_Deportiva_Comedor"
    / "analisis_espacial_m3.json"
)
M3_TMP_JSON = Path("/tmp/analisis_espacial_m3.json")
STATS_OUT = Path("/tmp/m4_build_stats.json")

_WGS84_A = 6378137.0
_WGS84_E2 = 0.00669437999014

# Cobertura exacta de la ortofoto z=18 (debe coincidir con generar_assets_m4.py)
Z_GROUND_BASE = -0.100
Z_GROUND_Z18 = -0.092
Z_GROUND_Z19 = -0.086

# Cache global de imágenes
_IMG_CACHE: dict[tuple[str, str], bpy.types.Image] = {}


def _resolve_m3_json() -> Path | None:
    if M3_ANALISIS_JSON.is_file():
        return M3_ANALISIS_JSON
    if M3_TMP_JSON.is_file():
        return M3_TMP_JSON
    return None


def latlon_to_xy(lat: float, lon: float, origin_lat: float, origin_lon: float) -> tuple[float, float]:
    phi0 = math.radians(origin_lat)
    s = math.sin(phi0)
    r_n = _WGS84_A / math.sqrt(1.0 - _WGS84_E2 * s * s)
    r_m = _WGS84_A * (1.0 - _WGS84_E2) / ((1.0 - _WGS84_E2 * s * s) ** 1.5)
    x = math.radians(lon - origin_lon) * r_n * math.cos(phi0)
    y = math.radians(lat - origin_lat) * r_m
    return x, y


def find_pbr_map(slug: str, map_key: str) -> Path | None:
    """Resuelve mapas PBR tanto de `m4_svbc/pbr_2k/` (Poly Haven + ambientCG) como de `pbr_fachada/`."""
    aliases = {
        "diff": ("_diff_", "_color.", "albedo", "diffuse"),
        "rough": ("_rough_", "_roughness.", "rough"),
        "nor_gl": ("_nor_gl_", "_normalgl.", "nor_gl", "normal"),
        "ao": ("_ao_", "_ambientocclusion.", "_ao."),
    }
    tokens = aliases.get(map_key.lower(), (map_key.lower(),))
    for base in (M4_PBR_2K_DIR, PBR_DIR):
        folder = base / slug
        if not folder.is_dir():
            continue
        files = [p for p in sorted(folder.iterdir()) if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png")]
        for tok in tokens:
            for p in files:
                if tok in p.name.lower():
                    return p
    return None


def cap_image_resolution(img: bpy.types.Image, max_dim: int) -> bool:
    """Reduce en memoria imágenes que excedan `max_dim` (respetando 1K props / 2K superficies)."""
    if img is None or img.type != "IMAGE":
        return False
    w, h = img.size[0], img.size[1]
    if w <= 0 or h <= 0 or max(w, h) <= max_dim:
        return False
    scale = max_dim / float(max(w, h))
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    # Empaquetar antes de escalar si aún es externa para evitar modificar archivos fuente
    was_packed = img.packed_file is not None
    try:
        img.scale(nw, nh)
        if not was_packed:
            img.pack()
        else:
            img.pack()
        return True
    except Exception:
        return False


def deduplicate_images_sha256() -> int:
    """Deduplica imágenes idénticas por SHA-256 remapeando nodos TEX_IMAGE antes de guardar."""
    seen: dict[str, bpy.types.Image] = {}
    remaps: dict[bpy.types.Image, bpy.types.Image] = {}
    for img in list(bpy.data.images):
        if img.type != "IMAGE" or img.size[0] == 0:
            continue
        payload: bytes | None = None
        if img.packed_file is not None:
            payload = bytes(img.packed_file.data)
        else:
            fp = Path(bpy.path.abspath(img.filepath)) if img.filepath else None
            if fp and fp.is_file():
                payload = fp.read_bytes()
        if not payload:
            continue
        digest = hashlib.sha256(payload).hexdigest() + "|" + img.colorspace_settings.name
        if digest in seen:
            remaps[img] = seen[digest]
        else:
            seen[digest] = img

    if not remaps:
        return 0
    for mat in bpy.data.materials:
        if mat.use_nodes and mat.node_tree:
            for n in mat.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image in remaps:
                    n.image = remaps[n.image]
    if bpy.context.scene.world and bpy.context.scene.world.use_nodes:
        for n in bpy.context.scene.world.node_tree.nodes:
            if n.type == "TEX_ENVIRONMENT" and n.image in remaps:
                n.image = remaps[n.image]
    removed = 0
    for dup in remaps:
        if dup.users == 0:
            bpy.data.images.remove(dup)
            removed += 1
    return removed


def cap_all_subsurf_modifiers(max_render_levels: int = 1) -> int:
    """Garantiza que ningún modificador SUBSURF en toda la escena supere `max_render_levels`."""
    adjusted = 0
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        for md in o.modifiers:
            if md.type == "SUBSURF":
                if md.render_levels > max_render_levels:
                    md.render_levels = max_render_levels
                    adjusted += 1
                if md.levels > max_render_levels:
                    md.levels = max_render_levels
    return adjusted


def load_image_cached(path: Path, colorspace: str = "sRGB", max_dim: int | None = None) -> bpy.types.Image:
    key = (str(path.resolve()), colorspace)
    if key in _IMG_CACHE and _IMG_CACHE[key].name in bpy.data.images:
        return _IMG_CACHE[key]
    img = bpy.data.images.load(str(path.resolve()), check_existing=False)
    img.colorspace_settings.name = colorspace
    if max_dim is not None:
        cap_image_resolution(img, max_dim)
    _IMG_CACHE[key] = img
    return img


def normalize_and_reload_images() -> dict:
    """Normaliza rutas Windows (`\\`) -> Linux (`/`) y resuelve contra converted/textures/."""
    lookup_name: dict[str, Path] = {}
    lookup_stem: dict[str, Path] = {}
    if CONV_TEX_DIR.is_dir():
        for p in CONV_TEX_DIR.iterdir():
            if p.is_file():
                lookup_name[p.name.upper()] = p
                lookup_stem[p.stem.upper()] = p

    resolved = 0
    already_ok = 0
    unresolved: list[str] = []

    for img in bpy.data.images:
        if img.type != "IMAGE":
            continue
        if img.packed_file is not None:
            already_ok += 1
            continue
        raw_fp = (img.filepath or "").replace("\\", "/")
        cand = Path(bpy.path.abspath(raw_fp)) if raw_fp else None
        if cand is not None and cand.is_file():
            img.filepath = str(cand.resolve())
            try:
                img.reload()
            except Exception:
                pass
            if img.size[0] > 0:
                already_ok += 1
                continue

        # Resolver por nombre o stem en converted/textures/
        base_name = Path(raw_fp).name if raw_fp else img.name
        stem = Path(base_name).stem.upper()
        hit = lookup_name.get(base_name.upper()) or lookup_stem.get(stem) or lookup_stem.get(Path(img.name).stem.upper())
        if hit is not None:
            img.filepath = str(hit.resolve())
            img.colorspace_settings.name = "sRGB"
            try:
                img.reload()
            except Exception:
                pass
            if img.size[0] > 0:
                resolved += 1
                continue
        unresolved.append(f"{img.name} ({raw_fp})")

    return {"resolved": resolved, "already_ok": already_ok, "unresolved": unresolved}


def setup_m4_collections_and_slots(empalme: dict) -> dict[str, bpy.types.Collection]:
    m4_cfg = empalme["modulos"]["M4"]
    cols: dict[str, bpy.types.Collection] = {}
    for cname in m4_cfg["colecciones_propias"]:
        cols[cname] = make_col(cname)

    # Slots vacíos reservados para integración final
    slot_m12 = make_col("00_Slot_Edificio_IUAC_M1_M2")
    tr = empalme["transformacion_edificio_a_svbc"]
    slot_m12["rotacion_z_deg"] = float(tr["rotacion_z_deg"])
    slot_m12["traslacion_svbc_m"] = json.dumps(tr["traslacion_svbc_m"])
    slot_m12["objeto_fsx_a_ocultar"] = "Terminal_2"
    slot_m12["nota"] = "Slot vacio reservado para M1+M2. Terminal_2 permanece intacto en M4."
    cols["00_Slot_Edificio_IUAC_M1_M2"] = slot_m12

    slot_m3 = make_col("00_Slot_Macro_Zona_Deportiva_M3")
    slot_m3["pendiente_analisis"] = "04_Trabajo en equipo/M3_Macro_Zona_Deportiva_Comedor/analisis_espacial_m3.json"
    slot_m3["nota"] = "Slot vacio reservado para la Macro-Zona Deportiva + Comedor (M3)."
    cols["00_Slot_Macro_Zona_Deportiva_M3"] = slot_m3

    return cols


def clear_collection_objects(col: bpy.types.Collection) -> None:
    """Permite re-ejecución limpia sobre el mismo script si se abre una base ya tocada."""
    for o in list(col.objects):
        bpy.data.objects.remove(o, do_unlink=True)


def add_oriented_rect_uv(
    bm: bmesh.types.BMesh,
    uv_layer,
    cx: float,
    cy: float,
    z: float,
    length: float,
    width: float,
    hdg_deg: float,
    uv_rect: tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]] = (
        (0.0, 0.0),
        (1.0, 0.0),
        (1.0, 1.0),
        (0.0, 1.0),
    ),
    mat_idx: int = 0,
) -> None:
    rad = math.radians(hdg_deg)
    fx, fy = math.sin(rad), math.cos(rad)
    rx, ry = math.cos(rad), -math.sin(rad)
    hl, hw = length * 0.5, width * 0.5
    pts = [
        (cx - fx * hl - rx * hw, cy - fy * hl - ry * hw, z),  # atrás-izq
        (cx - fx * hl + rx * hw, cy - fy * hl + ry * hw, z),  # atrás-der
        (cx + fx * hl + rx * hw, cy + fy * hl + ry * hw, z),  # adelante-der
        (cx + fx * hl - rx * hw, cy + fy * hl - ry * hw, z),  # adelante-izq
    ]
    bvs = [bm.verts.new(p) for p in pts]
    f = bm.faces.new(bvs)
    f.material_index = mat_idx
    for loop, uv in zip(f.loops, uv_rect):
        loop[uv_layer].uv = uv


def make_tex_node(nt, path: Path, colorspace: str, mapping_out, loc: tuple[float, float], box: bool = True):
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = load_image_cached(path, colorspace=colorspace)
    tn.location = loc
    if box:
        tn.projection = "BOX"
        tn.projection_blend = 0.25
    nt.links.new(mapping_out, tn.inputs["Vector"])
    return tn


def set_bsdf_specular(bsdf, val: float) -> None:
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = val


def rebuild_asphalt_pbr_mat(
    mat_name: str,
    primary_slug: str,
    secondary_slug: str,
    scale_a: float,
    scale_b: float,
    val_mult: float,
    sat_mult: float,
    rough_mult: float,
    rough_add: float,
    normal_strength: float,
    wear_fac: float,
    tint_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> bpy.types.Material:
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (860, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (560, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1380, 0)

    mp1 = nt.nodes.new("ShaderNodeMapping")
    mp1.location = (-1140, 260)
    mp1.inputs["Scale"].default_value = (scale_a, scale_a, 1.0)
    nt.links.new(tc.outputs["UV"], mp1.inputs["Vector"])

    mp2 = nt.nodes.new("ShaderNodeMapping")
    mp2.location = (-1140, -180)
    mp2.inputs["Scale"].default_value = (scale_b, scale_b, 1.0)
    mp2.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(37.0))
    nt.links.new(tc.outputs["UV"], mp2.inputs["Vector"])

    d1 = make_tex_node(nt, find_pbr_map(primary_slug, "diff"), "sRGB", mp1.outputs["Vector"], (-820, 460), box=False)
    r1 = make_tex_node(nt, find_pbr_map(primary_slug, "rough"), "Non-Color", mp1.outputs["Vector"], (-820, 200), box=False)
    n1 = make_tex_node(nt, find_pbr_map(primary_slug, "nor_gl"), "Non-Color", mp1.outputs["Vector"], (-820, -60), box=False)
    ao1 = make_tex_node(nt, find_pbr_map(primary_slug, "ao"), "Non-Color", mp1.outputs["Vector"], (-820, -320), box=False)

    d2 = make_tex_node(nt, find_pbr_map(secondary_slug, "diff"), "sRGB", mp2.outputs["Vector"], (-820, -580), box=False)
    r2 = make_tex_node(nt, find_pbr_map(secondary_slug, "rough"), "Non-Color", mp2.outputs["Vector"], (-820, -840), box=False)
    n2 = make_tex_node(nt, find_pbr_map(secondary_slug, "nor_gl"), "Non-Color", mp2.outputs["Vector"], (-820, -1100), box=False)

    # Ruido macro anti-tiling (parches de ~28 m en coords Object)
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.location = (-820, 740)
    n_mac.inputs["Scale"].default_value = 0.036
    n_mac.inputs["Detail"].default_value = 6.0
    n_mac.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], n_mac.inputs["Vector"])

    ramp_m = nt.nodes.new("ShaderNodeValToRGB")
    ramp_m.location = (-560, 740)
    ramp_m.color_ramp.elements[0].position = 0.28
    ramp_m.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_m.color_ramp.elements[1].position = 0.72
    ramp_m.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(n_mac.outputs["Fac"], ramp_m.inputs["Fac"])

    # Mezcla difusa
    mx_d = nt.nodes.new("ShaderNodeMixRGB")
    mx_d.location = (-440, 360)
    nt.links.new(ramp_m.outputs["Color"], mx_d.inputs["Fac"])
    nt.links.new(d1.outputs["Color"], mx_d.inputs["Color1"])
    nt.links.new(d2.outputs["Color"], mx_d.inputs["Color2"])

    mx_ao = nt.nodes.new("ShaderNodeMixRGB")
    mx_ao.blend_type = "MULTIPLY"
    mx_ao.inputs["Fac"].default_value = 0.65
    mx_ao.location = (-240, 360)
    nt.links.new(mx_d.outputs["Color"], mx_ao.inputs["Color1"])
    nt.links.new(ao1.outputs["Color"], mx_ao.inputs["Color2"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.location = (-40, 360)
    hsv.inputs["Saturation"].default_value = sat_mult
    hsv.inputs["Value"].default_value = val_mult
    nt.links.new(mx_ao.outputs["Color"], hsv.inputs["Color"])

    mx_tint = nt.nodes.new("ShaderNodeMixRGB")
    mx_tint.blend_type = "MULTIPLY"
    mx_tint.inputs["Fac"].default_value = 1.0
    mx_tint.inputs["Color2"].default_value = (tint_rgb[0], tint_rgb[1], tint_rgb[2], 1.0)
    mx_tint.location = (130, 360)
    nt.links.new(hsv.outputs["Color"], mx_tint.inputs["Color1"])

    # Variación macro amplia para romper repetición aérea
    n_var = nt.nodes.new("ShaderNodeTexNoise")
    n_var.location = (-440, 60)
    n_var.inputs["Scale"].default_value = 0.012
    n_var.inputs["Detail"].default_value = 5.0
    n_var.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Object"], n_var.inputs["Vector"])

    r_var = nt.nodes.new("ShaderNodeValToRGB")
    r_var.location = (-200, 60)
    r_var.color_ramp.elements[0].position = 0.25
    r_var.color_ramp.elements[0].color = (0.64, 0.64, 0.66, 1.0)
    r_var.color_ramp.elements[1].position = 0.78
    r_var.color_ramp.elements[1].color = (1.22, 1.20, 1.16, 1.0)
    nt.links.new(n_var.outputs["Fac"], r_var.inputs["Fac"])

    mx_v = nt.nodes.new("ShaderNodeMixRGB")
    mx_v.blend_type = "MULTIPLY"
    mx_v.inputs["Fac"].default_value = wear_fac
    mx_v.location = (220, 260)
    nt.links.new(mx_tint.outputs["Color"], mx_v.inputs["Color1"])
    nt.links.new(r_var.outputs["Color"], mx_v.inputs["Color2"])

    # Capa intermedia visible a media altura (parches de desgaste + micro-juntas Voronoi)
    n_mid = nt.nodes.new("ShaderNodeTexNoise")
    n_mid.location = (-440, 620)
    n_mid.inputs["Scale"].default_value = 0.09
    n_mid.inputs["Detail"].default_value = 6.0
    n_mid.inputs["Roughness"].default_value = 0.68
    nt.links.new(tc.outputs["Object"], n_mid.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 0.14
    vor.location = (-440, 460)
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

    r_vor = nt.nodes.new("ShaderNodeValToRGB")
    r_vor.location = (-160, 460)
    r_vor.color_ramp.elements[0].position = 0.00
    r_vor.color_ramp.elements[0].color = (0.58, 0.58, 0.60, 1.0)
    r_vor.color_ramp.elements[1].position = 0.045
    r_vor.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(vor.outputs["Distance"], r_vor.inputs["Fac"])

    r_mid = nt.nodes.new("ShaderNodeValToRGB")
    r_mid.location = (-160, 640)
    r_mid.color_ramp.elements[0].position = 0.30
    r_mid.color_ramp.elements[0].color = (0.76, 0.76, 0.78, 1.0)
    r_mid.color_ramp.elements[1].position = 0.74
    r_mid.color_ramp.elements[1].color = (1.14, 1.13, 1.10, 1.0)
    nt.links.new(n_mid.outputs["Fac"], r_mid.inputs["Fac"])

    mx_mid = nt.nodes.new("ShaderNodeMixRGB")
    mx_mid.blend_type = "MULTIPLY"
    mx_mid.inputs["Fac"].default_value = 0.48
    mx_mid.location = (360, 260)
    nt.links.new(mx_v.outputs["Color"], mx_mid.inputs["Color1"])
    nt.links.new(r_mid.outputs["Color"], mx_mid.inputs["Color2"])

    mx_crk = nt.nodes.new("ShaderNodeMixRGB")
    mx_crk.blend_type = "MULTIPLY"
    mx_crk.inputs["Fac"].default_value = 0.42
    mx_crk.location = (440, 260)
    nt.links.new(mx_mid.outputs["Color"], mx_crk.inputs["Color1"])
    nt.links.new(r_vor.outputs["Color"], mx_crk.inputs["Color2"])
    nt.links.new(mx_crk.outputs["Color"], bsdf.inputs["Base Color"])

    # Roughness modulada también por parches intermedios
    mx_r = nt.nodes.new("ShaderNodeMixRGB")
    mx_r.location = (-120, -180)
    nt.links.new(ramp_m.outputs["Color"], mx_r.inputs["Fac"])
    nt.links.new(r1.outputs["Color"], mx_r.inputs["Color1"])
    nt.links.new(r2.outputs["Color"], mx_r.inputs["Color2"])

    mx_rmid = nt.nodes.new("ShaderNodeMixRGB")
    mx_rmid.blend_type = "OVERLAY"
    mx_rmid.inputs["Fac"].default_value = 0.30
    mx_rmid.location = (30, -180)
    nt.links.new(mx_r.outputs["Color"], mx_rmid.inputs["Color1"])
    nt.links.new(n_mid.outputs["Fac"], mx_rmid.inputs["Color2"])

    m_r = nt.nodes.new("ShaderNodeMath")
    m_r.operation = "MULTIPLY_ADD"
    m_r.use_clamp = True
    m_r.inputs[1].default_value = rough_mult
    m_r.inputs[2].default_value = rough_add
    m_r.location = (220, -160)
    nt.links.new(mx_rmid.outputs["Color"], m_r.inputs[0])
    nt.links.new(m_r.outputs["Value"], bsdf.inputs["Roughness"])
    set_bsdf_specular(bsdf, 0.36)

    # Normal Map tangente (UV FLAT) + Bump de agregado fino y AO para nitidez rasante
    mx_n = nt.nodes.new("ShaderNodeMixRGB")
    mx_n.location = (-220, -460)
    nt.links.new(ramp_m.outputs["Color"], mx_n.inputs["Fac"])
    nt.links.new(n1.outputs["Color"], mx_n.inputs["Color1"])
    nt.links.new(n2.outputs["Color"], mx_n.inputs["Color2"])

    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = normal_strength
    nm.location = (20, -440)
    nt.links.new(mx_n.outputs["Color"], nm.inputs["Color"])

    n_agg = nt.nodes.new("ShaderNodeTexNoise")
    n_agg.location = (-520, -720)
    n_agg.inputs["Scale"].default_value = 2.5
    n_agg.inputs["Detail"].default_value = 8.0
    n_agg.inputs["Roughness"].default_value = 0.72
    nt.links.new(tc.outputs["Object"], n_agg.inputs["Vector"])

    n_patch = nt.nodes.new("ShaderNodeTexNoise")
    n_patch.location = (-520, -940)
    n_patch.inputs["Scale"].default_value = 0.35
    n_patch.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], n_patch.inputs["Vector"])

    mx_b = nt.nodes.new("ShaderNodeMixRGB")
    mx_b.blend_type = "OVERLAY"
    mx_b.inputs["Fac"].default_value = 0.50
    mx_b.location = (-240, -760)
    nt.links.new(n_agg.outputs["Fac"], mx_b.inputs["Color1"])
    nt.links.new(n_patch.outputs["Fac"], mx_b.inputs["Color2"])

    mx_bao = nt.nodes.new("ShaderNodeMixRGB")
    mx_bao.blend_type = "MULTIPLY"
    mx_bao.inputs["Fac"].default_value = 0.55
    mx_bao.location = (-20, -720)
    nt.links.new(mx_b.outputs["Color"], mx_bao.inputs["Color1"])
    nt.links.new(ao1.outputs["Color"], mx_bao.inputs["Color2"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.45
    bump.inputs["Distance"].default_value = 0.02
    bump.location = (280, -440)
    nt.links.new(mx_bao.outputs["Color"], bump.inputs["Height"])
    nt.links.new(nm.outputs["Normal"], bump.inputs["Normal"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def rebuild_concrete_apron_pbr_mat(mat_name: str = "Mat_Plataforma_Concreto_SVBC") -> bpy.types.Material:
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (860, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (560, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1380, 0)

    mp1 = nt.nodes.new("ShaderNodeMapping")
    mp1.location = (-1140, 260)
    mp1.inputs["Scale"].default_value = (3.0, 3.0, 1.0)
    nt.links.new(tc.outputs["UV"], mp1.inputs["Vector"])

    mp2 = nt.nodes.new("ShaderNodeMapping")
    mp2.location = (-1140, -240)
    mp2.inputs["Scale"].default_value = (1.4, 1.4, 1.0)
    mp2.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(23.0))
    nt.links.new(tc.outputs["UV"], mp2.inputs["Vector"])

    d1 = make_tex_node(nt, find_pbr_map("concrete_pavement", "diff"), "sRGB", mp1.outputs["Vector"], (-840, 440), box=False)
    r1 = make_tex_node(nt, find_pbr_map("concrete_pavement", "rough"), "Non-Color", mp1.outputs["Vector"], (-840, 180), box=False)
    n1 = make_tex_node(nt, find_pbr_map("concrete_pavement", "nor_gl"), "Non-Color", mp1.outputs["Vector"], (-840, -80), box=False)
    ao1 = make_tex_node(nt, find_pbr_map("concrete_pavement", "ao"), "Non-Color", mp1.outputs["Vector"], (-840, -340), box=False)

    d2 = make_tex_node(nt, find_pbr_map("Concrete044D", "diff"), "sRGB", mp2.outputs["Vector"], (-840, -600), box=False)
    r2 = make_tex_node(nt, find_pbr_map("Concrete044D", "rough"), "Non-Color", mp2.outputs["Vector"], (-840, -860), box=False)
    n2 = make_tex_node(nt, find_pbr_map("Concrete044D", "nor_gl"), "Non-Color", mp2.outputs["Vector"], (-840, -1120), box=False)

    # Ruido macro de desgaste y manchas de aceite/combustible en plataforma
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.location = (-840, 720)
    n_mac.inputs["Scale"].default_value = 0.036
    n_mac.inputs["Detail"].default_value = 5.0
    n_mac.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], n_mac.inputs["Vector"])

    ramp_m = nt.nodes.new("ShaderNodeValToRGB")
    ramp_m.location = (-580, 720)
    ramp_m.color_ramp.elements[0].position = 0.30
    ramp_m.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_m.color_ramp.elements[1].position = 0.72
    ramp_m.color_ramp.elements[1].color = (0.58, 0.58, 0.58, 1.0)
    nt.links.new(n_mac.outputs["Fac"], ramp_m.inputs["Fac"])

    mx_d = nt.nodes.new("ShaderNodeMixRGB")
    mx_d.location = (-440, 360)
    nt.links.new(ramp_m.outputs["Color"], mx_d.inputs["Fac"])
    nt.links.new(d1.outputs["Color"], mx_d.inputs["Color1"])
    nt.links.new(d2.outputs["Color"], mx_d.inputs["Color2"])

    mx_ao = nt.nodes.new("ShaderNodeMixRGB")
    mx_ao.blend_type = "MULTIPLY"
    mx_ao.inputs["Fac"].default_value = 0.58
    mx_ao.location = (-240, 360)
    nt.links.new(mx_d.outputs["Color"], mx_ao.inputs["Color1"])
    nt.links.new(ao1.outputs["Color"], mx_ao.inputs["Color2"])

    # Juntas sutiles de losas de concreto aeronáutico 6x6 m (priorizando textura 2K real)
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.location = (-440, 80)
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 0.1666  # 1 / 6 m
    brick.inputs["Mortar Size"].default_value = 0.012
    brick.inputs["Mortar Smooth"].default_value = 0.30
    brick.inputs["Brick Width"].default_value = 1.0
    brick.inputs["Row Height"].default_value = 1.0
    brick.inputs["Color1"].default_value = (0.96, 0.95, 0.92, 1.0)
    brick.inputs["Color2"].default_value = (0.87, 0.86, 0.83, 1.0)
    brick.inputs["Mortar"].default_value = (0.36, 0.35, 0.34, 1.0)
    nt.links.new(tc.outputs["Object"], brick.inputs["Vector"])

    mx_slab = nt.nodes.new("ShaderNodeMixRGB")
    mx_slab.blend_type = "MULTIPLY"
    mx_slab.inputs["Fac"].default_value = 0.42
    mx_slab.location = (0, 300)
    nt.links.new(mx_ao.outputs["Color"], mx_slab.inputs["Color1"])
    nt.links.new(brick.outputs["Color"], mx_slab.inputs["Color2"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.location = (220, 300)
    hsv.inputs["Saturation"].default_value = 0.78
    hsv.inputs["Value"].default_value = 0.80
    nt.links.new(mx_slab.outputs["Color"], hsv.inputs["Color"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

    # Roughness
    mx_r = nt.nodes.new("ShaderNodeMixRGB")
    mx_r.location = (-120, -180)
    nt.links.new(ramp_m.outputs["Color"], mx_r.inputs["Fac"])
    nt.links.new(r1.outputs["Color"], mx_r.inputs["Color1"])
    nt.links.new(r2.outputs["Color"], mx_r.inputs["Color2"])

    m_r = nt.nodes.new("ShaderNodeMath")
    m_r.operation = "MULTIPLY_ADD"
    m_r.use_clamp = True
    m_r.inputs[1].default_value = 0.55
    m_r.inputs[2].default_value = 0.38
    m_r.location = (180, -180)
    nt.links.new(mx_r.outputs["Color"], m_r.inputs[0])
    nt.links.new(m_r.outputs["Value"], bsdf.inputs["Roughness"])
    set_bsdf_specular(bsdf, 0.30)

    # Normal tangente combinada (2K real) + bump sutil de juntas de losa
    mx_n = nt.nodes.new("ShaderNodeMixRGB")
    mx_n.location = (-280, -480)
    nt.links.new(ramp_m.outputs["Color"], mx_n.inputs["Fac"])
    nt.links.new(n1.outputs["Color"], mx_n.inputs["Color1"])
    nt.links.new(n2.outputs["Color"], mx_n.inputs["Color2"])

    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 1.05
    nm.location = (-60, -440)
    nt.links.new(mx_n.outputs["Color"], nm.inputs["Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.28
    bump.inputs["Distance"].default_value = 0.015
    bump.location = (220, -420)
    nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(nm.outputs["Normal"], bump.inputs["Normal"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def enhance_marking_mat(mat_name: str, base_rgb: tuple[float, float, float], rough_base: float) -> None:
    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        return
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-820, 0)
    n_wear = nt.nodes.new("ShaderNodeTexNoise")
    n_wear.inputs["Scale"].default_value = 0.45
    n_wear.inputs["Detail"].default_value = 6.0
    n_wear.location = (-560, 220)
    nt.links.new(tc.outputs["Object"], n_wear.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-300, 220)
    ramp.color_ramp.elements[0].position = 0.20
    ramp.color_ramp.elements[0].color = (base_rgb[0] * 0.72, base_rgb[1] * 0.72, base_rgb[2] * 0.72, 1.0)
    ramp.color_ramp.elements[1].position = 0.80
    ramp.color_ramp.elements[1].color = (base_rgb[0], base_rgb[1], base_rgb[2], 1.0)
    nt.links.new(n_wear.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.2
    mr.inputs["From Max"].default_value = 0.8
    mr.inputs["To Min"].default_value = max(0.45, rough_base - 0.10)
    mr.inputs["To Max"].default_value = min(0.95, rough_base + 0.12)
    mr.location = (-80, -40)
    nt.links.new(n_wear.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    set_bsdf_specular(bsdf, 0.22)

    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.35, 0.35, 0.35)
    mp.location = (-560, -240)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    n_tex = make_tex_node(nt, find_pbr_map("Asphalt033", "nor_gl"), "Non-Color", mp.outputs["Vector"], (-300, -260))
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 0.38
    nm.location = (-20, -260)
    nt.links.new(n_tex.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])


def enhance_terrain(cols: dict[str, bpy.types.Collection], paths: dict[str, Path]) -> dict:
    # 1. Micro-detalle en el terreno base z=16 (sin cambiar su ortofoto sRGB)
    base_mat = bpy.data.materials.get("Mat_SVBC_Ortofoto_Satelital")
    if base_mat and base_mat.use_nodes:
        nt = base_mat.node_tree
        bsdf = get_bsdf(base_mat)
        if bsdf is not None:
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.location = (-960, -280)
            mp = nt.nodes.new("ShaderNodeMapping")
            mp.inputs["Scale"].default_value = (0.04, 0.04, 0.04)
            mp.location = (-720, -280)
            nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

            # Grano sutil de terreno real para evitar apariencia pixelada a rasante (z=16 lejano)
            mp_d = nt.nodes.new("ShaderNodeMapping")
            mp_d.inputs["Scale"].default_value = (0.16, 0.16, 0.16)
            mp_d.location = (-720, 60)
            nt.links.new(tc.outputs["Object"], mp_d.inputs["Vector"])
            gr_d = make_tex_node(nt, find_pbr_map("coast_sand_rocks_02", "diff"), "sRGB", mp_d.outputs["Vector"], (-440, 120))
            bc_in = bsdf.inputs["Base Color"]
            if bc_in.is_linked:
                src_sock = bc_in.links[0].from_socket
                mx_d = nt.nodes.new("ShaderNodeMixRGB")
                mx_d.blend_type = "MULTIPLY"
                mx_d.inputs["Fac"].default_value = 0.22
                mx_d.location = (-120, 160)
                nt.links.new(src_sock, mx_d.inputs["Color1"])
                nt.links.new(gr_d.outputs["Color"], mx_d.inputs["Color2"])
                nt.links.new(mx_d.outputs["Color"], bc_in)

            gr_r = make_tex_node(nt, find_pbr_map("coast_sand_rocks_02", "rough"), "Non-Color", mp.outputs["Vector"], (-440, -200))
            gr_n = make_tex_node(nt, find_pbr_map("coast_sand_rocks_02", "nor_gl"), "Non-Color", mp.outputs["Vector"], (-440, -460))
            m_r = nt.nodes.new("ShaderNodeMath")
            m_r.operation = "MULTIPLY_ADD"
            m_r.use_clamp = True
            m_r.inputs[1].default_value = 0.25
            m_r.inputs[2].default_value = 0.72
            m_r.location = (-120, -200)
            nt.links.new(gr_r.outputs["Color"], m_r.inputs[0])
            nt.links.new(m_r.outputs["Value"], bsdf.inputs["Roughness"])
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nm.inputs["Strength"].default_value = 0.30
            nm.location = (-120, -440)
            nt.links.new(gr_n.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
            set_bsdf_specular(bsdf, 0.08)

    t_col = cols["M4_SVBC_Terreno_AltaRes"]
    clear_collection_objects(t_col)

    def _build_ortho_overlay(
        tex_name: str,
        bounds_name: str,
        mat_name: str,
        mesh_name: str,
        obj_name: str,
        z_height: float,
        pbr_scale: float,
        norm_strength: float,
    ) -> dict:
        tex_dir = paths["textures_dir"]
        ortho_path = tex_dir / tex_name
        bounds_path = tex_dir / bounds_name
        if not ortho_path.is_file() or not bounds_path.is_file():
            raise FileNotFoundError(f"Falta ortofoto o metadata ({tex_name}) en {tex_dir}. Ejecuta generar_assets_m4.py primero.")
        meta = json.loads(bounds_path.read_text(encoding="utf-8"))
        x0, x1 = float(meta["x_min_m"]), float(meta["x_max_m"])
        y0, y1 = float(meta["y_min_m"]), float(meta["y_max_m"])

        mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
        mat.use_nodes = True
        mat.blend_method = "BLEND"
        if hasattr(mat, "shadow_method"):
            mat.shadow_method = "NONE"
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (620, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (300, 0)
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-980, 0)

        img_node = nt.nodes.new("ShaderNodeTexImage")
        img_node.image = load_image_cached(ortho_path, colorspace="sRGB")
        img_node.extension = "CLIP"
        img_node.location = (-460, 260)
        nt.links.new(tc.outputs["UV"], img_node.inputs["Vector"])
        nt.links.new(img_node.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(img_node.outputs["Alpha"], bsdf.inputs["Alpha"])

        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (pbr_scale, pbr_scale, pbr_scale)
        mp.location = (-720, -240)
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        gr_r = make_tex_node(nt, find_pbr_map("aerial_grass_rock", "rough"), "Non-Color", mp.outputs["Vector"], (-460, -140))
        gr_n = make_tex_node(nt, find_pbr_map("aerial_grass_rock", "nor_gl"), "Non-Color", mp.outputs["Vector"], (-460, -400))

        m_r = nt.nodes.new("ShaderNodeMath")
        m_r.operation = "MULTIPLY_ADD"
        m_r.use_clamp = True
        m_r.inputs[1].default_value = 0.28
        m_r.inputs[2].default_value = 0.68
        m_r.location = (-60, -140)
        nt.links.new(gr_r.outputs["Color"], m_r.inputs[0])
        nt.links.new(m_r.outputs["Value"], bsdf.inputs["Roughness"])
        set_bsdf_specular(bsdf, 0.10)

        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = norm_strength
        nm.location = (-60, -380)
        nt.links.new(gr_n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

        mesh = bpy.data.meshes.new(mesh_name)
        verts = [(x0, y0, z_height), (x1, y0, z_height), (x1, y1, z_height), (x0, y1, z_height)]
        mesh.from_pydata(verts, [], [(0, 1, 2, 3)])
        mesh.materials.append(mat)
        uvl = mesh.uv_layers.new(name="UVMap")
        for i, uv in enumerate([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
            uvl.data[i].uv = uv
        mesh.update()
        obj = bpy.data.objects.new(obj_name, mesh)
        obj.visible_shadow = False
        t_col.objects.link(obj)
        return meta

    meta_z18 = _build_ortho_overlay(
        "svbc_iuac_ortho_z18_4k.png",
        "svbc_iuac_ortho_z18_bounds.json",
        "Mat_M4_Terreno_IUAC_z18_PBR",
        "Mesh_M4_Terreno_IUAC_z18",
        "M4_Terreno_Ortofoto_IUAC_z18",
        Z_GROUND_Z18,
        pbr_scale=0.08,
        norm_strength=0.35,
    )
    meta_z19 = _build_ortho_overlay(
        "svbc_iuac_ortho_z19_4k.png",
        "svbc_iuac_ortho_z19_bounds.json",
        "Mat_M4_Terreno_IUAC_z19_PBR",
        "Mesh_M4_Terreno_IUAC_z19",
        "M4_Terreno_Ortofoto_IUAC_z19",
        Z_GROUND_Z19,
        pbr_scale=0.14,
        norm_strength=0.40,
    )
    return {"z18": meta_z18, "z19": meta_z19}


def make_alpha_decal_mat(mat_name: str, img_path: Path, roughness: float = 0.85, alpha_scale: float = 1.0) -> bpy.types.Material:
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    mat.blend_method = "BLEND"
    if hasattr(mat, "shadow_method"):
        mat.shadow_method = "NONE"
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (440, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (140, 0)
    bsdf.inputs["Roughness"].default_value = roughness
    set_bsdf_specular(bsdf, 0.14)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = load_image_cached(img_path, colorspace="sRGB")
    tn.extension = "CLIP"
    tn.location = (-360, 80)
    nt.links.new(tn.outputs["Color"], bsdf.inputs["Base Color"])
    if abs(alpha_scale - 1.0) < 1e-4:
        nt.links.new(tn.outputs["Alpha"], bsdf.inputs["Alpha"])
    else:
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.use_clamp = True
        mul.inputs[1].default_value = alpha_scale
        mul.location = (-80, -80)
        nt.links.new(tn.outputs["Alpha"], mul.inputs[0])
        nt.links.new(mul.outputs["Value"], bsdf.inputs["Alpha"])
    return mat


def enhance_runways_and_pavements(empalme: dict, cols: dict[str, bpy.types.Collection], paths: dict[str, Path]) -> dict:
    # 1. Reconstruir materiales PBR maestros de pistas, rodajes, plataformas y demarcación
    rebuild_asphalt_pbr_mat(
        "Mat_Pista_Asfalto_SVBC",
        primary_slug="Asphalt033",
        secondary_slug="aerial_asphalt_01",
        scale_a=4.5,
        scale_b=1.4,
        val_mult=0.52,
        sat_mult=0.82,
        rough_mult=0.75,
        rough_add=0.16,
        normal_strength=1.20,
        wear_fac=0.58,
        tint_rgb=(0.90, 0.90, 0.93),
    )
    rebuild_asphalt_pbr_mat(
        "Mat_Rodaje_Asfalto_SVBC",
        primary_slug="Road013A",
        secondary_slug="aerial_asphalt_01",
        scale_a=4.2,
        scale_b=1.6,
        val_mult=0.52,
        sat_mult=0.80,
        rough_mult=0.70,
        rough_add=0.20,
        normal_strength=1.10,
        wear_fac=0.56,
        tint_rgb=(0.94, 0.93, 0.90),
    )
    rebuild_concrete_apron_pbr_mat("Mat_Plataforma_Concreto_SVBC")
    enhance_marking_mat("Mat_Demarcacion_Blanca_Pista", (0.86, 0.85, 0.82), 0.72)
    enhance_marking_mat("Mat_Linea_Amarilla_Rodaje", (0.90, 0.69, 0.08), 0.68)

    mat_shoulder = rebuild_asphalt_pbr_mat(
        "Mat_M4_Hombro_Bitumen_PBR",
        primary_slug="asphalt_pit_lane",
        secondary_slug="Asphalt033",
        scale_a=3.8,
        scale_b=1.6,
        val_mult=0.40,
        sat_mult=0.78,
        rough_mult=0.70,
        rough_add=0.24,
        normal_strength=1.15,
        wear_fac=0.54,
        tint_rgb=(0.94, 0.91, 0.88),
    )
    mat_white = bpy.data.materials.get("Mat_Demarcacion_Blanca_Pista")
    mat_yellow = bpy.data.materials.get("Mat_Linea_Amarilla_Rodaje")
    mat_dark = bpy.data.materials.get("Mat_M4_HoldShort_Negro") or bpy.data.materials.new("Mat_M4_HoldShort_Negro")
    mat_dark.use_nodes = True
    bsdf_d = get_bsdf(mat_dark)
    bsdf_d.inputs["Base Color"].default_value = (0.04, 0.04, 0.045, 1.0)
    bsdf_d.inputs["Roughness"].default_value = 0.85

    tex_dir = paths["textures_dir"]
    mat_skid = make_alpha_decal_mat("Mat_M4_Touchdown_Caucho", tex_dir / "touchdown_skid_marks.png", roughness=0.88, alpha_scale=0.95)

    p_col = cols["M4_SVBC_Pistas_PBR"]
    clear_collection_objects(p_col)

    svbc_cfg = empalme["sistema_coordenadas_mapa_svbc"]
    origin_lat = float(svbc_cfg["origen"]["lat"])
    origin_lon = float(svbc_cfg["origen"]["lon"])
    runways = svbc_cfg["pistas"]

    # Hombros laterales de pista
    bm_sh = bmesh.new()
    uv_sh = bm_sh.loops.layers.uv.new("UVMap")
    # Calcomanías de huellas de caucho (touchdown)
    bm_sk = bmesh.new()
    uv_sk = bm_sk.loops.layers.uv.new("UVMap")
    # Barras adicionales TDZ blancas
    bm_tdz = bmesh.new()
    uv_tdz = bm_tdz.loops.layers.uv.new("UVMap")

    num_objs = 0
    for ri, rw in enumerate(runways):
        cx, cy = latlon_to_xy(float(rw["lat"]), float(rw["lon"]), origin_lat, origin_lon)
        length = float(rw["length_m"])
        width = float(rw["width_m"])
        hdg = float(rw["hdg_deg"])
        rad = math.radians(hdg)
        fx, fy = math.sin(rad), math.cos(rad)
        rx, ry = math.cos(rad), -math.sin(rad)

        z_sh = -0.008 + ri * 0.003
        z_sk = 0.009 + ri * 0.004
        z_tdz = 0.017 + ri * 0.004
        z_num = 0.0185 + ri * 0.004

        sh_w = 4.5
        for side in (-1.0, 1.0):
            sx = cx + rx * side * (width * 0.5 + sh_w * 0.5 - 0.15)
            sy = cy + ry * side * (width * 0.5 + sh_w * 0.5 - 0.15)
            add_oriented_rect_uv(bm_sh, uv_sh, sx, sy, z_sh, length + 24.0, sh_w, hdg)

        # Dos extremos (ej: 15/33 -> inicio=-1 es 15, fin=+1 es 33)
        id_a, id_b = rw["identificador"].split("/")
        for end_sign, num_str in ((-1.0, id_a), (1.0, id_b)):
            # Huellas de caucho: desde 140 m hasta 660 m del umbral (520 m largo, 24 m ancho)
            sk_dist = length * 0.5 - 400.0
            sk_cx = cx + fx * end_sign * sk_dist
            sk_cy = cy + fy * end_sign * sk_dist
            # Orientación heading apuntando hacia el centro desde el umbral
            sk_hdg = hdg if end_sign < 0 else (hdg + 180.0) % 360.0
            add_oriented_rect_uv(bm_sk, uv_sk, sk_cx, sk_cy, z_sk, 520.0, 24.0, sk_hdg)

            # Barras TDZ (omitiendo 300 m donde ya están aiming points)
            for td_offset, bars_per_side in ((150.0, 3), (450.0, 2), (600.0, 2), (750.0, 1)):
                td_dist = length * 0.5 - td_offset
                for side in (-1.0, 1.0):
                    for bi in range(bars_per_side):
                        lat = side * (7.2 + bi * 2.8)
                        bx = cx + fx * end_sign * td_dist + rx * lat
                        by = cy + fy * end_sign * td_dist + ry * lat
                        add_oriented_rect_uv(bm_tdz, uv_tdz, bx, by, z_tdz, 22.0, 1.5, hdg)

            # Número designador ICAO a 66 m del umbral (proporción ICAO estilizada 16 x 9 m)
            num_dist = length * 0.5 - 66.0
            nx = cx + fx * end_sign * num_dist
            ny = cy + fy * end_sign * num_dist
            num_path = tex_dir / f"rwy_num_{num_str}.png"
            if num_path.is_file():
                mat_num = make_alpha_decal_mat(f"Mat_M4_RwyNum_{num_str}", num_path, roughness=0.78, alpha_scale=0.95)
                bm_n = bmesh.new()
                uv_n = bm_n.loops.layers.uv.new("UVMap")
                add_oriented_rect_uv(bm_n, uv_n, nx, ny, z_num, 16.0, 9.0, sk_hdg)
                mn = bpy.data.meshes.new(f"Mesh_M4_RwyNum_{num_str}")
                bm_n.to_mesh(mn)
                bm_n.free()
                mn.materials.append(mat_num)
                mn.update()
                on = bpy.data.objects.new(f"M4_Pista_Numero_{num_str}", mn)
                on.visible_shadow = False
                p_col.objects.link(on)
                num_objs += 1

    def _finish_bm(bm: bmesh.types.BMesh, mname: str, oname: str, mat: bpy.types.Material, metric_uv_div: float | None = None) -> None:
        m = bpy.data.meshes.new(mname)
        bm.to_mesh(m)
        bm.free()
        m.materials.append(mat)
        if metric_uv_div is not None:
            uvl = m.uv_layers.get("UVMap") or m.uv_layers.new(name="UVMap")
            for li, loop in enumerate(m.loops):
                co = m.vertices[loop.vertex_index].co
                uvl.data[li].uv = (co.x / metric_uv_div, co.y / metric_uv_div)
        m.update()
        o = bpy.data.objects.new(oname, m)
        o.visible_shadow = False
        p_col.objects.link(o)

    _finish_bm(bm_sh, "Mesh_M4_Hombros_Pistas", "M4_Pistas_Hombros_Bitumen", mat_shoulder, metric_uv_div=20.0)
    _finish_bm(bm_sk, "Mesh_M4_Touchdown_Marks", "M4_Pistas_Huellas_Caucho", mat_skid)
    _finish_bm(bm_tdz, "Mesh_M4_TDZ_Bars", "M4_Pistas_Barras_TDZ", mat_white)

    # Demarcación de seguridad / posiciones de plataforma frente a Terminal_2 (sin tapar Terminal_2)
    bm_apr = bmesh.new()
    uv_apr = bm_apr.loops.layers.uv.new("UVMap")
    z_apr_line = -0.014
    # Línea guía longitudinal de plataforma aviación general al oeste de Terminal_2
    add_oriented_rect_uv(bm_apr, uv_apr, -108.0, -30.0, z_apr_line, 155.0, 0.36, 12.47, mat_idx=0)
    # 3 marcas de estacionamiento (lead-in) y T de parada frente a plataforma Terminal_2
    for py_off in (-72.0, -28.0, 16.0):
        bx = -108.0 + math.sin(math.radians(12.47)) * py_off
        by = -30.0 + math.cos(math.radians(12.47)) * py_off
        add_oriented_rect_uv(bm_apr, uv_apr, bx - 14.0, by - 3.0, z_apr_line, 0.30, 26.0, 12.47, mat_idx=0)
        add_oriented_rect_uv(bm_apr, uv_apr, bx - 2.0, by - 0.5, z_apr_line, 4.2, 0.35, 12.47, mat_idx=0)
    # Barra de punto de espera (Hold-Short) amarilla/negra junto a acceso hacia pista 02/20
    # Posicionada en la unión de calle de rodaje oeste (-145, -18) verificada fuera de pistas
    hs_x, hs_y, hs_hdg = -148.0, -24.0, 102.47
    for k, off in enumerate((-0.75, -0.25, 0.25, 0.75)):
        ox = hs_x + math.cos(math.radians(hs_hdg)) * off
        oy = hs_y - math.sin(math.radians(hs_hdg)) * off
        add_oriented_rect_uv(bm_apr, uv_apr, ox, oy, -0.012, 22.0, 0.22, hs_hdg, mat_idx=0 if k in (0, 2) else 1)

    m_apr = bpy.data.meshes.new("Mesh_M4_Demarcacion_Plataforma")
    bm_apr.to_mesh(m_apr)
    bm_apr.free()
    m_apr.materials.append(mat_yellow)
    m_apr.materials.append(mat_dark)
    m_apr.update()
    o_apr = bpy.data.objects.new("M4_Plataforma_Demarcacion_IUAC", m_apr)
    o_apr.visible_shadow = False
    p_col.objects.link(o_apr)

    return {"runway_numbers_created": num_objs, "shoulders": 4, "touchdown_zones": 4}


def _inject_pbr_detail_preserving_albedo(
    mat: bpy.types.Material,
    pbr_slug: str,
    tile_scale: float,
    metallic: float,
    rough_mult: float,
    rough_add: float,
    normal_strength: float,
    ao_fac: float = 0.28,
    specular: float = 0.35,
) -> bool:
    """Preserva la textura Base Color original (sRGB) e inyecta Roughness/AO/Normal Non-Color."""
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    if bsdf is None:
        return False

    bc_in = bsdf.inputs["Base Color"]
    ao_p = find_pbr_map(pbr_slug, "ao")
    r_p = find_pbr_map(pbr_slug, "rough")
    n_p = find_pbr_map(pbr_slug, "nor_gl")
    if not (r_p and n_p):
        return False

    # Evitar duplicar si se re-ejecuta
    if mat.get("m4_pbr_enhanced"):
        return False

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1040, -280)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (tile_scale, tile_scale, tile_scale)
    mp.location = (-820, -280)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    # AO sutil multiplicado sobre Base Color existente
    if ao_p and bc_in.is_linked and ao_fac > 0.0:
        src_sock = bc_in.links[0].from_socket
        ao_n = make_tex_node(nt, ao_p, "Non-Color", mp.outputs["Vector"], (-560, 40))
        mx_ao = nt.nodes.new("ShaderNodeMixRGB")
        mx_ao.blend_type = "MULTIPLY"
        mx_ao.inputs["Fac"].default_value = ao_fac
        mx_ao.location = (-180, 180)
        nt.links.new(src_sock, mx_ao.inputs["Color1"])
        nt.links.new(ao_n.outputs["Color"], mx_ao.inputs["Color2"])
        nt.links.new(mx_ao.outputs["Color"], bc_in)

    r_n = make_tex_node(nt, r_p, "Non-Color", mp.outputs["Vector"], (-560, -220))
    mr = nt.nodes.new("ShaderNodeMath")
    mr.operation = "MULTIPLY_ADD"
    mr.use_clamp = True
    mr.inputs[1].default_value = rough_mult
    mr.inputs[2].default_value = rough_add
    mr.location = (-200, -220)
    nt.links.new(r_n.outputs["Color"], mr.inputs[0])
    nt.links.new(mr.outputs["Value"], bsdf.inputs["Roughness"])

    n_n = make_tex_node(nt, n_p, "Non-Color", mp.outputs["Vector"], (-560, -480))
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = normal_strength
    nm.location = (-200, -480)
    nt.links.new(n_n.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = metallic
    set_bsdf_specular(bsdf, specular)
    mat["m4_pbr_enhanced"] = True
    return True


def fix_missing_dds_and_enhance_buildings() -> dict:
    """Corrige los 7 materiales de texturas DDS faltantes y enriquece HANAGARES_1/2, aduanaseniat, SVBC_Terminal y torres."""
    # 1. Reparación explícita de las 7 texturas DDS faltantes conocidas (y cualquier TEX_IMAGE roto)
    fixed_mats: list[str] = []
    dds_specs = [
        ("ANT_1_TEXTURE0", (0.58, 0.60, 0.63, 1.0), 0.72, 0.42, "OPAQUE", 1.0),
        ("MI8_EVU_BMP", (0.28, 0.30, 0.25, 1.0), 0.15, 0.68, "OPAQUE", 1.0),
        ("MI8_EVU_PLYWOOD", (0.46, 0.36, 0.24, 1.0), 0.0, 0.82, "OPAQUE", 1.0),
        ("ESDG_MAT25_SHADOW", (0.04, 0.04, 0.04, 1.0), 0.0, 0.95, "BLEND", 0.0),
        ("_MPAN", (0.14, 0.15, 0.16, 1.0), 0.30, 0.58, "OPAQUE", 1.0),
        ("BODEN", (0.20, 0.20, 0.19, 1.0), 0.10, 0.78, "OPAQUE", 1.0),
    ]

    for mat in bpy.data.materials:
        if not mat.use_nodes or mat.node_tree is None:
            continue
        mu = mat.name.upper()
        matched_spec = None
        for key, col, met, rough, blend, alpha in dds_specs:
            if key in mu:
                matched_spec = (key, col, met, rough, blend, alpha)
                break

        has_broken_img = False
        for n in mat.node_tree.nodes:
            if n.type == "TEX_IMAGE" and (n.image is None or n.image.size[0] == 0):
                has_broken_img = True
                break

        if matched_spec is not None or has_broken_img:
            bsdf = get_bsdf(mat)
            if bsdf is None:
                continue
            # Desconectar nodos de imagen rotos si los hay
            for n in list(mat.node_tree.nodes):
                if n.type == "TEX_IMAGE" and (n.image is None or n.image.size[0] == 0):
                    mat.node_tree.nodes.remove(n)
            if matched_spec is not None:
                _, col, met, rough, blend, alpha = matched_spec
                if not bsdf.inputs["Base Color"].is_linked:
                    bsdf.inputs["Base Color"].default_value = col
                bsdf.inputs["Metallic"].default_value = met
                bsdf.inputs["Roughness"].default_value = rough
                bsdf.inputs["Alpha"].default_value = alpha
                mat.blend_method = blend
                if blend == "BLEND" and hasattr(mat, "shadow_method"):
                    mat.shadow_method = "NONE"
            else:
                if not bsdf.inputs["Base Color"].is_linked:
                    bsdf.inputs["Base Color"].default_value = (0.45, 0.45, 0.47, 1.0)
                bsdf.inputs["Roughness"].default_value = 0.75
            fixed_mats.append(mat.name)

    # 2. Enriquecer materiales de HANAGARES_1, HANAGARES_2, aduanaseniat, SVBC_Terminal, LightTower, 4ltclstr
    #    (NO tocar Terminal_2!)
    target_objects = ["HANAGARES_1", "HANAGARES_2", "aduanaseniat", "SVBC_Terminal", "LightTower", "4ltclstr"]
    seen_mats: set[str] = set()
    enhanced_count = 0

    for oname in target_objects:
        obj = bpy.data.objects.get(oname)
        if obj is None or obj.type != "MESH" or obj.data is None:
            continue
        for mat in obj.data.materials:
            if mat is None or mat.name in seen_mats:
                continue
            seen_mats.add(mat.name)
            mu = mat.name.upper()
            bsdf = get_bsdf(mat)
            if bsdf is None or mat.blend_method == "BLEND":
                continue

            if any(k in mu for k in ("GLASS", "WNDSHLD", "TRANSLUCENT")):
                bsdf.inputs["Roughness"].default_value = 0.12
                set_bsdf_specular(bsdf, 0.65)
                enhanced_count += 1
            elif any(k in mu for k in ("TECHO", "FLATROOF", "METAL_SEAMED", "METAL_CORROGATED")):
                if _inject_pbr_detail_preserving_albedo(mat, "corrugated_iron", 0.35, 0.48, 0.42, 0.34, 0.70, 0.25, 0.50):
                    enhanced_count += 1
            elif any(k in mu for k in ("STEEL", "ALUMINUM", "METAL_EMBOSSED", "DOORS")):
                if _inject_pbr_detail_preserving_albedo(mat, "metal_plate", 0.45, 0.62, 0.36, 0.28, 0.50, 0.22, 0.55):
                    enhanced_count += 1
            elif any(k in mu for k in ("LOGOAVIOR", "ISCAR", "ADUANASENIAT")):
                if mu == "ADUANASENIAT_MAT01_ADUANASENIAT1":
                    # Sustituir césped verde neón artificial por pradera tropical PBR natural
                    nt = mat.node_tree
                    nt.nodes.clear()
                    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
                    out_n.location = (620, 0)
                    b_n = nt.nodes.new("ShaderNodeBsdfPrincipled")
                    b_n.location = (320, 0)
                    nt.links.new(b_n.outputs["BSDF"], out_n.inputs["Surface"])

                    tc_n = nt.nodes.new("ShaderNodeTexCoord")
                    tc_n.location = (-900, 0)
                    mp_n = nt.nodes.new("ShaderNodeMapping")
                    mp_n.inputs["Scale"].default_value = (0.32, 0.32, 0.32)
                    mp_n.location = (-680, 0)
                    nt.links.new(tc_n.outputs["Object"], mp_n.inputs["Vector"])

                    g_diff = make_tex_node(nt, find_pbr_map("aerial_grass_rock", "diff"), "sRGB", mp_n.outputs["Vector"], (-420, 300))
                    g_sand = make_tex_node(nt, find_pbr_map("coast_sand_rocks_02", "diff"), "sRGB", mp_n.outputs["Vector"], (-420, 60))
                    g_ao = make_tex_node(nt, find_pbr_map("aerial_grass_rock", "ao"), "Non-Color", mp_n.outputs["Vector"], (-420, -140))
                    g_r = make_tex_node(nt, find_pbr_map("aerial_grass_rock", "rough"), "Non-Color", mp_n.outputs["Vector"], (-420, -340))
                    g_nm = make_tex_node(nt, find_pbr_map("aerial_grass_rock", "nor_gl"), "Non-Color", mp_n.outputs["Vector"], (-420, -540))

                    n_gs = nt.nodes.new("ShaderNodeTexNoise")
                    n_gs.inputs["Scale"].default_value = 0.08
                    n_gs.inputs["Detail"].default_value = 5.0
                    n_gs.location = (-420, 500)
                    nt.links.new(tc_n.outputs["Object"], n_gs.inputs["Vector"])

                    mx_gs = nt.nodes.new("ShaderNodeMixRGB")
                    mx_gs.location = (-220, 260)
                    nt.links.new(n_gs.outputs["Fac"], mx_gs.inputs["Fac"])
                    nt.links.new(g_diff.outputs["Color"], mx_gs.inputs["Color1"])
                    nt.links.new(g_sand.outputs["Color"], mx_gs.inputs["Color2"])

                    mx_ao = nt.nodes.new("ShaderNodeMixRGB")
                    mx_ao.blend_type = "MULTIPLY"
                    mx_ao.inputs["Fac"].default_value = 0.45
                    mx_ao.location = (-40, 200)
                    nt.links.new(mx_gs.outputs["Color"], mx_ao.inputs["Color1"])
                    nt.links.new(g_ao.outputs["Color"], mx_ao.inputs["Color2"])

                    hsv_g = nt.nodes.new("ShaderNodeHueSaturation")
                    hsv_g.inputs["Saturation"].default_value = 0.88
                    hsv_g.inputs["Value"].default_value = 0.72
                    hsv_g.location = (60, 200)
                    nt.links.new(mx_ao.outputs["Color"], hsv_g.inputs["Color"])
                    nt.links.new(hsv_g.outputs["Color"], b_n.inputs["Base Color"])

                    mr_g = nt.nodes.new("ShaderNodeMath")
                    mr_g.operation = "MULTIPLY_ADD"
                    mr_g.use_clamp = True
                    mr_g.inputs[1].default_value = 0.30
                    mr_g.inputs[2].default_value = 0.66
                    mr_g.location = (40, -180)
                    nt.links.new(g_r.outputs["Color"], mr_g.inputs[0])
                    nt.links.new(mr_g.outputs["Value"], b_n.inputs["Roughness"])
                    set_bsdf_specular(b_n, 0.14)

                    nm_g = nt.nodes.new("ShaderNodeNormalMap")
                    nm_g.inputs["Strength"].default_value = 0.70
                    nm_g.location = (40, -420)
                    nt.links.new(g_nm.outputs["Color"], nm_g.inputs["Color"])
                    nt.links.new(nm_g.outputs["Normal"], b_n.inputs["Normal"])
                    mat["m4_pbr_enhanced"] = True
                    enhanced_count += 1
                elif _inject_pbr_detail_preserving_albedo(mat, "painted_concrete", 0.40, 0.05, 0.30, 0.58, 0.32, 0.16, 0.30):
                    enhanced_count += 1
            elif any(k in mu for k in ("PARED", "CONCRETE", "BUILDINGS", "BRICK", "VIGA", "COL_", "BLANCO")):
                if _inject_pbr_detail_preserving_albedo(mat, "painted_plaster_wall", 0.30, 0.0, 0.35, 0.58, 0.45, 0.24, 0.22):
                    enhanced_count += 1
            elif "ASPHALT" in mu:
                if _inject_pbr_detail_preserving_albedo(mat, "Asphalt033", 0.25, 0.0, 0.40, 0.55, 0.65, 0.25, 0.28):
                    enhanced_count += 1
            elif "LIGHTS1" in mu:
                # Preservar franjas rojo/blanco pintadas (sin emisión que queme la torre)
                bsdf.inputs["Metallic"].default_value = 0.12
                bsdf.inputs["Roughness"].default_value = 0.45
                if "Emission Strength" in bsdf.inputs:
                    bsdf.inputs["Emission Strength"].default_value = 0.0
                set_bsdf_specular(bsdf, 0.38)
                enhanced_count += 1
            elif oname in ("LightTower", "4ltclstr") and not bsdf.inputs["Base Color"].is_linked:
                bsdf.inputs["Metallic"].default_value = 0.55
                bsdf.inputs["Roughness"].default_value = 0.42
                enhanced_count += 1

    return {"fixed_dds_materials": fixed_mats, "enhanced_building_materials": enhanced_count}


# ==============================================================================
# VEGETACIÓN 3D TROPICAL INSTANCIADA (PATRÓN DE area_deportiva)
# ==============================================================================

def _enforce_material_pbr_36(mat: bpy.types.Material, max_img_dim: int, before_imgs: set[bpy.types.Image]) -> None:
    if mat is None:
        return
    mat.use_backface_culling = False
    if mat.animation_data:
        mat.animation_data_clear()
    if not mat.use_nodes or mat.node_tree is None:
        return
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    # Garantizar sRGB en Base Color y Non-Color en Metallic/Roughness/Normal/ARM
    for n in nt.nodes:
        if n.type != "TEX_IMAGE" or n.image is None:
            continue
        if n.image not in before_imgs:
            cap_image_resolution(n.image, max_img_dim)
        # Determinar colorspace según destino o nombre
        outs = [lk.to_socket.name.lower() for lk in n.outputs[0].links] if n.outputs else []
        to_types = [lk.to_node.type for lk in n.outputs[0].links] if n.outputs else []
        nm = n.image.name.lower()
        is_color = (
            "base color" in outs
            or any(k in nm for k in ("_diff", "_color", "albedo", "diffuse"))
        ) and not any(k in nm for k in ("_arm", "_rough", "_nor", "_metal", "_ao"))
        is_data = (
            any(k in outs for k in ("roughness", "metallic", "normal", "alpha"))
            or "NORMAL_MAP" in to_types
            or "SEPXYZ" in to_types
            or "SEPARATE_COLOR" in to_types
            or any(k in nm for k in ("_arm", "_rough", "_nor", "_metal", "_ao", "normal"))
        )
        try:
            if is_data and not is_color:
                n.image.colorspace_settings.name = "Non-Color"
            elif is_color:
                n.image.colorspace_settings.name = "sRGB"
        except Exception:
            pass

    if bsdf and "Alpha" in bsdf.inputs and bsdf.inputs["Alpha"].is_linked:
        mat.blend_method = "HASHED"
        if hasattr(mat, "shadow_method"):
            mat.shadow_method = "HASHED"


def _load_shared_mesh_asset(
    key: str,
    path: Path,
    fmt: str,
    *,
    base_center_z_band: float | None = None,
    keep_only: tuple[str, ...] = (),
    exclude_substrs: tuple[str, ...] = (),
    max_img_dim: int = 1024,
    remove_subsurf: bool = True,
    target_height_m: float | None = None,
    target_length_m: float | None = None,
) -> tuple[bpy.types.Mesh, Vector]:
    """
    Carga un modelo (.blend/.glb/.gltf), descarta variantes extra/macetas/subsurf excesivo,
    limita texturas nuevas a `max_img_dim`, valida PBR Blender 3.6 y devuelve UNA única malla
    compartida (`bpy.types.Mesh`) con origen en centro XY (o banda base) y `min_z = 0.0`.
    """
    if not path.is_file():
        raise FileNotFoundError(f"Falta plantilla 3D: {path}")

    ap = str(path.resolve())
    before_objs = set(bpy.data.objects)
    before_imgs = set(bpy.data.images)
    exclude = (
        "boolean",
        "pared_blanca",
        "backdrop",
        "studio",
        "pot",
        "maceta",
        "vase",
        "planter",
        "floor",
        "ground",
        "camera",
        "light",
    ) + tuple(s.lower() for s in exclude_substrs)
    keep_low = tuple(s.lower() for s in keep_only)

    raw_objs: list[bpy.types.Object] = []
    if fmt == "blend":
        with bpy.data.libraries.load(ap, link=False) as (df, dt):
            dt.objects = list(df.objects)
        raw_objs = [o for o in dt.objects if o is not None]
    else:
        bpy.ops.import_scene.gltf(filepath=ap)
        raw_objs = [o for o in bpy.data.objects if o not in before_objs]

    # Link temporal en escena para calcular matrices mundiales reales y aplicar transformaciones
    tmp_col = bpy.data.collections.new(f"_TmpJoin_{key}")
    bpy.context.scene.collection.children.link(tmp_col)

    for o in raw_objs:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        tmp_col.objects.link(o)
    bpy.context.view_layer.update()

    keep_meshes: list[bpy.types.Object] = []
    drop_objs: list[bpy.types.Object] = []
    for o in raw_objs:
        nl = o.name.lower()
        if o.type != "MESH" or o.data is None or len(o.data.vertices) == 0:
            drop_objs.append(o)
            continue
        if keep_low:
            if not any(nl == k or nl.startswith(k) for k in keep_low):
                drop_objs.append(o)
                continue
        elif any(s in nl for s in exclude):
            drop_objs.append(o)
            continue
        keep_meshes.append(o)

    if not keep_meshes:
        bpy.context.scene.collection.children.unlink(tmp_col)
        bpy.data.collections.remove(tmp_col)
        for o in raw_objs:
            bpy.data.objects.remove(o, do_unlink=True)
        raise RuntimeError(f"Asset {key} ({path.name}) sin mallas válidas tras filtrado")

    # 1) Preparar mallas y hornear modificadores (MIRROR/SOLIDIFY/ARRAY) MIENTRAS los empties/mirror_object siguen vivos
    for o in keep_meshes:
        o.hide_viewport = False
        o.hide_render = False
        if o.animation_data:
            o.animation_data_clear()
        if o.data.users > 1:
            o.data = o.data.copy()
        for md in list(o.modifiers):
            if md.type == "SUBSURF" and remove_subsurf:
                o.modifiers.remove(md)
            elif md.type == "SUBSURF" and md.render_levels > 1:
                md.render_levels = 1
                md.levels = min(md.levels, 1)
        for m in o.data.materials:
            _enforce_material_pbr_36(m, max_img_dim=max_img_dim, before_imgs=before_imgs)

    bpy.context.view_layer.update()
    if any(len(o.modifiers) > 0 for o in keep_meshes):
        deps = bpy.context.evaluated_depsgraph_get()
        for o in keep_meshes:
            if len(o.modifiers) > 0:
                eo = o.evaluated_get(deps)
                baked = bpy.data.meshes.new_from_object(eo, preserve_all_data_layers=True, depsgraph=deps)
                o.modifiers.clear()
                o.data = baked
        bpy.context.view_layer.update()

    # 2) Desemparentar conservando transformaciones mundiales y limpiar drop_objs (incl. empties)
    world_mats = {o: o.matrix_world.copy() for o in keep_meshes}
    for o in keep_meshes:
        o.parent = None
        o.matrix_world = world_mats[o]
        o.lock_location = (False, False, False)
        o.lock_rotation = (False, False, False)
        o.lock_scale = (False, False, False)

    for o in drop_objs:
        bpy.data.objects.remove(o, do_unlink=True)

    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    for o in keep_meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = keep_meshes[0]
    if len(keep_meshes) > 1:
        bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    mesh = joined.data
    mesh.name = f"Mesh_M4_Shared_{key}"
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(35.0)

    # Normalizar vértices: centrar XY (o banda base para árboles) y apoyar exactamente min_z = 0.0
    mw = joined.matrix_world
    pts = [mw @ v.co for v in mesh.vertices]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))

    if base_center_z_band is not None:
        base_pts = [p for p in pts if p.z <= mn.z + base_center_z_band]
        if base_pts:
            ax = 0.5 * (min(p.x for p in base_pts) + max(p.x for p in base_pts))
            ay = 0.5 * (min(p.y for p in base_pts) + max(p.y for p in base_pts))
        else:
            ax, ay = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y)
    else:
        ax, ay = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y)

    scale_f = 1.0
    sz = mx - mn
    if target_height_m is not None and sz.z > 1e-4:
        scale_f = target_height_m / sz.z
    elif target_length_m is not None and max(sz.x, sz.y) > 1e-4:
        scale_f = target_length_m / max(sz.x, sz.y)

    # Reescribir coordenadas en local space limpio (transformaciones ya aplicadas + offset + escala)
    offset = Vector((-ax, -ay, -mn.z))
    for v in mesh.vertices:
        v.co = (mw @ v.co + offset) * scale_f
    mesh.update()
    final_sz = Vector((sz.x * scale_f, sz.y * scale_f, sz.z * scale_f))

    # Limpiar objeto y colección temporal (conservamos el mesh datablock)
    bpy.data.objects.remove(joined, do_unlink=True)
    bpy.context.scene.collection.children.unlink(tmp_col)
    bpy.data.collections.remove(tmp_col)

    # Limpiar cualquier imagen nueva no usada en este momento que exceda max_img_dim
    for img in list(bpy.data.images):
        if img not in before_imgs and img.type == "IMAGE":
            cap_image_resolution(img, max_img_dim)

    return mesh, final_sz


def _spawn_shared_instance(
    name: str,
    shared_mesh: bpy.types.Mesh,
    target_col: bpy.types.Collection,
    pos: tuple[float, float, float],
    rot_z_deg: float,
    scale: float = 1.0,
) -> bpy.types.Object:
    inst = bpy.data.objects.new(name, shared_mesh)
    inst.location = pos
    inst.rotation_euler = (0.0, 0.0, math.radians(rot_z_deg))
    inst.scale = (scale, scale, scale)
    target_col.objects.link(inst)
    return inst


def _point_in_tri(px: float, py: float, ax: float, ay: float, bx: float, by: float, cx: float, cy: float) -> bool:
    d1 = (px - bx) * (ay - by) - (ax - bx) * (py - by)
    d2 = (px - cx) * (by - cy) - (bx - cx) * (py - cy)
    d3 = (px - ax) * (cy - ay) - (cx - ax) * (py - ay)
    has_neg = (d1 < 0) or (d2 < 0) or (d3 < 0)
    has_pos = (d1 > 0) or (d2 > 0) or (d3 > 0)
    return not (has_neg and has_pos)


def _dist_to_seg(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-6:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _point_in_poly(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1):
            inside = not inside
    return inside


def _raycast_ground_z(x: float, y: float, fallback_z: float) -> float:
    """Raycast vertical sobre terreno/pavimentos/losa aduanaseniat ignorando techos > 0.65 m."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    # Solo considerar capas de suelo/plataforma (evita posar sobre techos o árboles)
    best_z: float | None = None
    origin = Vector((x, y, 2.0))
    direction = Vector((0.0, 0.0, -1.0))
    for _ in range(6):
        hit, loc, _norm, _idx, obj, _mat = bpy.context.scene.ray_cast(depsgraph, origin, direction, distance=5.0)
        if not hit:
            break
        if obj and (
            obj.name.startswith("M4_Veg_")
            or obj.name.startswith("M4_Prop_")
            or obj.name.startswith("M4_RoofProp_")
            or obj.name.startswith("M4_Edif_")
            or obj.name.startswith("M4_Baliza_")
            or obj.name.startswith("M4_Pista_")
        ):
            origin = Vector((x, y, loc.z - 0.01))
            continue
        if loc.z <= 0.60:
            if best_z is None or loc.z > best_z:
                best_z = float(loc.z)
            break
        origin = Vector((x, y, loc.z - 0.05))
    return best_z if best_z is not None else fallback_z


# Especificaciones fotogramétricas verificadas (svbc_iuac_ortho_z19_4k.png + holguras panther/T2/M1+M2/M3/H1)
M4_ELEVATED_SPECS: list[dict] = [
    # --- Zona A (Imagen 0: Cuartel/Estación de Bomberos ARFF) ---
    {"id": "A1a", "name": "M4_Edif_ARFF_Bahia_Camiones", "cx": -56.8, "cy": -134.0, "sx": 8.5,  "sy": 38.5, "h": 6.0, "rot": 12.0,  "kind": "arff_bay",     "roof": "white"},
    {"id": "A1b", "name": "M4_Edif_ARFF_Admin",          "cx": -43.8, "cy": -118.8, "sx": 14.2, "sy": 16.0, "h": 5.0, "rot": 12.0,  "kind": "flat_parapet", "roof": "white", "roof_acs": [(0.0, -3.8), (0.0, 0.0), (0.0, 3.8)]},
    {"id": "A1c", "name": "M4_Edif_ARFF_Nave_Naranja",   "cx": -38.0, "cy": -144.8, "sx": 18.2, "sy": 17.5, "h": 5.0, "ridge_h": 1.5, "rot": 11.0, "kind": "gabled", "roof": "orange"},
    {"id": "A1d", "name": "M4_Edif_ARFF_Cobertizo_Norte","cx": -54.5, "cy": -98.0,  "sx": 28.0, "sy": 6.5,  "h": 3.9, "rot": 11.0,  "kind": "canopy",       "roof": "orange"},
    {"id": "A2",  "name": "M4_Edif_ARFF_Gazebo_Octagonal","cx": -19.8,"cy": -148.2, "sx": 8.0,  "sy": 8.0,  "h": 3.8, "rot": 0.0,   "kind": "gazebo_oct",   "roof": "orange"},
    {"id": "A3",  "name": "M4_Edif_ARFF_Deposito_Medio", "cx": -22.8, "cy": -134.8, "sx": 8.0,  "sy": 6.8,  "h": 3.5, "rot": 11.0,  "kind": "flat_parapet", "roof": "dark"},
    {"id": "A4",  "name": "M4_Edif_ARFF_Taller_Norte",   "cx": -8.5,  "cy": -107.0, "sx": 11.0, "sy": 7.8,  "h": 3.8, "rot": 34.0,  "kind": "flat_parapet", "roof": "dark"},
    # --- Zona A (Imagen 0: Complejo Técnico / Planta Eléctrica Sur; B2 rotado a +52° para alinear con el recinto real) ---
    {"id": "B1",  "name": "M4_Edif_Tech_Planta_Nervada", "cx": 61.5,  "cy": -105.5, "sx": 19.5, "sy": 11.5, "h": 4.6, "rot": -38.0, "kind": "ribbed_tech",  "roof": "white"},
    {"id": "B1b", "name": "M4_Edif_Tech_Anexo_Rojo",     "cx": 65.5,  "cy": -93.6,  "sx": 5.8,  "sy": 4.4,  "h": 3.6, "ridge_h": 0.9, "rot": -38.0, "kind": "gabled", "roof": "orange"},
    {"id": "B2",  "name": "M4_Edif_Tech_Subestacion",    "cx": 73.2,  "cy": -125.5, "sx": 25.5, "sy": 12.5, "h": 4.0, "rot": 52.0,  "kind": "substation",   "roof": "white"},
    {"id": "B3",  "name": "M4_Edif_Tech_Pabellon_Naranja","cx": 31.8, "cy": -131.5, "sx": 10.5, "sy": 8.5,  "h": 4.2, "ridge_h": 1.2, "rot": -38.0, "kind": "gabled", "roof": "orange"},
    {"id": "B4",  "name": "M4_Edif_Tech_Servicios_Oeste","cx": 11.0,  "cy": -111.5, "sx": 12.0, "sy": 7.5,  "h": 3.4, "rot": -38.0, "kind": "flat_parapet", "roof": "white"},
    # --- Zona B (Imagen 2: Corredor Sur HANAGARES_1) ---
    {"id": "H1_C1","name": "M4_Edif_H1_Caseta_Oeste",    "cx": 69.8,  "cy": 80.2,   "sx": 7.2,  "sy": 5.2,  "h": 3.2, "rot": 9.0,   "kind": "flat_parapet", "roof": "white", "roof_acs": [(1.5, 0.0)]},
    {"id": "H1_M1","name": "M4_Edif_H1_Modulo_Tecnico_1","cx": 138.0, "cy": 74.5,   "sx": 11.5, "sy": 9.5,  "h": 3.6, "rot": 9.0,   "kind": "flat_parapet", "roof": "white", "roof_acs": [(-2.0, 1.5), (1.8, 1.5)]},
    {"id": "H1_M2","name": "M4_Edif_H1_Modulo_Tecnico_2","cx": 155.5, "cy": 77.5,   "sx": 15.5, "sy": 9.5,  "h": 3.4, "rot": 9.0,   "kind": "flat_parapet", "roof": "white"},
    {"id": "H1_AS","name": "M4_Edif_H1_Anexo_SO",        "cx": 49.5,  "cy": 55.5,   "sx": 17.0, "sy": 14.5, "h": 4.5, "rot": 10.0,  "kind": "flat_parapet", "roof": "white"},
]


def _elevated_aabb_list(pad: float = 2.5) -> list[tuple[float, float, float, float, str]]:
    boxes: list[tuple[float, float, float, float, str]] = []
    for sp in M4_ELEVATED_SPECS:
        rad = math.radians(float(sp["rot"]))
        c, s = abs(math.cos(rad)), abs(math.sin(rad))
        hx = 0.5 * (float(sp["sx"]) * c + float(sp["sy"]) * s) + pad
        hy = 0.5 * (float(sp["sx"]) * s + float(sp["sy"]) * c) + pad
        boxes.append((sp["cx"] - hx, sp["cx"] + hx, sp["cy"] - hy, sp["cy"] + hy, sp["name"]))
    return boxes


def _build_m4_arch_materials() -> dict[str, bpy.types.Material]:
    """Materiales arquitectónicos PBR 3.6 reutilizando mapas 2K Concrete044D ya presentes (0 imágenes nuevas)."""
    c_dir = M4_PBR_2K_DIR / "Concrete044D"
    img_col = load_image_cached(c_dir / "Concrete044D_2K-JPG_Color.jpg", colorspace="sRGB") if (c_dir / "Concrete044D_2K-JPG_Color.jpg").is_file() else None
    img_rgh = load_image_cached(c_dir / "Concrete044D_2K-JPG_Roughness.jpg", colorspace="Non-Color") if (c_dir / "Concrete044D_2K-JPG_Roughness.jpg").is_file() else None
    img_nor = load_image_cached(c_dir / "Concrete044D_2K-JPG_NormalGL.jpg", colorspace="Non-Color") if (c_dir / "Concrete044D_2K-JPG_NormalGL.jpg").is_file() else None

    def make_concrete_mat(name: str, tint: tuple[float, float, float], rough_bias: float, nor_str: float, scale: float) -> bpy.types.Material:
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (560, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (260, 0)
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["Roughness"].default_value = rough_bias
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-780, 0)
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (scale, scale, scale)
        mp.location = (-580, 0)
        nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

        if img_col is not None:
            tcol = nt.nodes.new("ShaderNodeTexImage")
            tcol.image = img_col
            tcol.location = (-340, 220)
            nt.links.new(mp.outputs["Vector"], tcol.inputs["Vector"])
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs[0].default_value = 1.0
            mix.inputs[7].default_value = (tint[0], tint[1], tint[2], 1.0)
            mix.location = (-40, 220)
            nt.links.new(tcol.outputs["Color"], mix.inputs[6])
            nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
        else:
            bsdf.inputs["Base Color"].default_value = (tint[0], tint[1], tint[2], 1.0)

        if img_rgh is not None:
            trgh = nt.nodes.new("ShaderNodeTexImage")
            trgh.image = img_rgh
            trgh.location = (-340, -40)
            nt.links.new(mp.outputs["Vector"], trgh.inputs["Vector"])
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = max(0.30, rough_bias - 0.16)
            mr.inputs["To Max"].default_value = min(0.95, rough_bias + 0.16)
            mr.location = (-40, -40)
            nt.links.new(trgh.outputs["Color"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

        if img_nor is not None:
            tnor = nt.nodes.new("ShaderNodeTexImage")
            tnor.image = img_nor
            tnor.location = (-340, -300)
            nt.links.new(mp.outputs["Vector"], tnor.inputs["Vector"])
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nm.inputs["Strength"].default_value = nor_str
            nm.location = (-40, -300)
            nt.links.new(tnor.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        return mat

    def make_metal_mat(name: str, color: tuple[float, float, float], metallic: float, rough: float, wave_scale: float = 0.0, bump_str: float = 0.18) -> bpy.types.Material:
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (520, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (220, 0)
        bsdf.inputs["Base Color"].default_value = (color[0], color[1], color[2], 1.0)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = rough
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        if wave_scale > 0.0:
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.location = (-560, -180)
            wv = nt.nodes.new("ShaderNodeTexWave")
            wv.wave_type = "BANDS"
            wv.bands_direction = "X"
            wv.inputs["Scale"].default_value = wave_scale
            wv.inputs["Distortion"].default_value = 0.0
            wv.location = (-320, -180)
            nt.links.new(tc.outputs["UV"], wv.inputs["Vector"])
            bmp = nt.nodes.new("ShaderNodeBump")
            bmp.inputs["Strength"].default_value = bump_str
            bmp.inputs["Distance"].default_value = 0.03
            bmp.location = (-60, -180)
            nt.links.new(wv.outputs["Fac"], bmp.inputs["Height"])
            nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
        return mat

    return {
        "wall": make_concrete_mat("Mat_M4_Edif_Muro_Concreto", (0.86, 0.83, 0.78), 0.72, 0.35, 0.22),
        "plinth": make_concrete_mat("Mat_M4_Edif_Zocalo_Oscuro", (0.30, 0.31, 0.33), 0.82, 0.40, 0.30),
        "roof_white": make_concrete_mat("Mat_M4_Edif_Techo_Losa_Blanca", (0.80, 0.80, 0.78), 0.78, 0.28, 0.18),
        "roof_orange": make_metal_mat("Mat_M4_Edif_Techo_Naranja_Metal", (0.64, 0.23, 0.08), 0.25, 0.50, wave_scale=18.0, bump_str=0.28),
        "roof_dark": make_metal_mat("Mat_M4_Edif_Techo_Gris_Metal", (0.16, 0.17, 0.19), 0.35, 0.55, wave_scale=16.0, bump_str=0.24),
        "glass": make_metal_mat("Mat_M4_Edif_Vidrio_Oscuro", (0.04, 0.06, 0.09), 0.15, 0.08, wave_scale=0.0),
        "door": make_metal_mat("Mat_M4_Edif_Porton_Metal", (0.28, 0.30, 0.32), 0.65, 0.42, wave_scale=24.0, bump_str=0.16),
        "arff_red": make_metal_mat("Mat_M4_Edif_Franja_ARFF", (0.66, 0.07, 0.06), 0.15, 0.42, wave_scale=0.0),
    }


def _bm_add_box(bm: bmesh.types.BMesh, center: tuple[float, float, float], size: tuple[float, float, float], mat_idx: int) -> None:
    mat = Matrix.Translation(center) @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    for v in res["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx


def _apply_box_uv_bm(bm: bmesh.types.BMesh, scale: float = 0.25) -> None:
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


def _build_m4_arch_building(spec: dict, mats: dict[str, bpy.types.Material], target_col: bpy.types.Collection) -> bpy.types.Object:
    mat_list = [
        mats["wall"],        # 0
        mats["plinth"],      # 1
        mats["roof_white"],  # 2
        mats["roof_orange"], # 3
        mats["roof_dark"],   # 4
        mats["glass"],       # 5
        mats["door"],        # 6
        mats["arff_red"],    # 7
    ]
    roof_key = spec.get("roof", "white")
    roof_idx = {"white": 2, "orange": 3, "dark": 4}.get(roof_key, 2)
    sx, sy, h = float(spec["sx"]), float(spec["sy"]), float(spec["h"])
    kind = spec["kind"]
    plinth_h = min(0.65, h * 0.20)
    bm = bmesh.new()

    if kind in ("flat_parapet", "arff_bay"):
        # Zócalo + cuerpo principal
        _bm_add_box(bm, (0.0, 0.0, plinth_h * 0.5), (sx + 0.12, sy + 0.12, plinth_h), 1)
        body_h = h - plinth_h - 0.45
        _bm_add_box(bm, (0.0, 0.0, plinth_h + body_h * 0.5), (sx, sy, body_h), 0)
        # Losa cubierta rehundida + pretil perimetral
        roof_z = h - 0.45
        _bm_add_box(bm, (0.0, 0.0, roof_z - 0.10), (sx - 0.40, sy - 0.40, 0.20), roof_idx)
        pt = 0.35
        ph = 0.48
        _bm_add_box(bm, (0.0, sy * 0.5 - pt * 0.5, roof_z + ph * 0.5), (sx + 0.08, pt, ph), 2)
        _bm_add_box(bm, (0.0, -sy * 0.5 + pt * 0.5, roof_z + ph * 0.5), (sx + 0.08, pt, ph), 2)
        _bm_add_box(bm, (sx * 0.5 - pt * 0.5, 0.0, roof_z + ph * 0.5), (pt, sy + 0.08, ph), 2)
        _bm_add_box(bm, (-sx * 0.5 + pt * 0.5, 0.0, roof_z + ph * 0.5), (pt, sy + 0.08, ph), 2)

        if kind == "arff_bay":
            # Visera voladiza oeste (0.90 m, >= 1.6 m libre frente a panther), franja roja ARFF y 4 portones enrollables
            _bm_add_box(bm, (-sx * 0.5 - 0.14, 0.0, h - 0.85), (0.28, sy + 0.20, 0.55), 7)
            _bm_add_box(bm, (-sx * 0.5 - 0.45, 0.0, h - 1.22), (0.90, sy - 0.8, 0.18), 2)
            for yi in range(4):
                py = -sy * 0.34 + yi * (sy * 0.68 / 3.0)
                _bm_add_box(bm, (-sx * 0.5 - 0.08, py, 2.25), (0.16, 4.6, 4.3), 6)
                _bm_add_box(bm, (-sx * 0.5 - 0.18, py, 4.52), (0.18, 5.1, 0.24), 7)
            # Ventanas altas en lado este
            n_win = max(2, int(sy // 7.0))
            for wi in range(n_win):
                wy = -sy * 0.38 + wi * (sy * 0.76 / max(1, n_win - 1))
                _bm_add_box(bm, (sx * 0.5 + 0.04, wy, h * 0.62), (0.10, 3.0, 1.15), 5)
        else:
            # Franjas de ventanas perimetrales y portón de servicio
            for side_y in (-1.0, 1.0):
                nw = max(2, int(sx // 4.8))
                for wi in range(nw):
                    wx = -sx * 0.36 + wi * (sx * 0.72 / max(1, nw - 1))
                    _bm_add_box(bm, (wx, side_y * (sy * 0.5 + 0.04), min(2.2, h * 0.58)), (2.2, 0.10, 1.15), 5)
            _bm_add_box(bm, (sx * 0.5 + 0.05, 0.0, min(1.35, h * 0.42)), (0.12, min(3.0, sy * 0.32), min(2.6, h * 0.72)), 6)

    elif kind == "gabled":
        _bm_add_box(bm, (0.0, 0.0, plinth_h * 0.5), (sx + 0.12, sy + 0.12, plinth_h), 1)
        wall_h = h - plinth_h
        _bm_add_box(bm, (0.0, 0.0, plinth_h + wall_h * 0.5), (sx, sy, wall_h), 0)
        # Hastiales triangulares + cubierta a dos aguas con alero 0.55 m
        ridge_h = float(spec.get("ridge_h", 1.3))
        eave = 0.55
        hw, hl = sx * 0.5 + eave, sy * 0.5 + eave
        thick = 0.18
        for side in (-1.0, 1.0):
            # Panel inclinado
            p0 = bm.verts.new((-hw, 0.0, h + ridge_h))
            p1 = bm.verts.new((hw, 0.0, h + ridge_h))
            p2 = bm.verts.new((hw, side * hl, h - 0.05))
            p3 = bm.verts.new((-hw, side * hl, h - 0.05))
            p0b = bm.verts.new((-hw, 0.0, h + ridge_h - thick))
            p1b = bm.verts.new((hw, 0.0, h + ridge_h - thick))
            p2b = bm.verts.new((hw, side * hl, h - 0.05 - thick))
            p3b = bm.verts.new((-hw, side * hl, h - 0.05 - thick))
            faces = [
                (p0, p1, p2, p3) if side < 0 else (p3, p2, p1, p0),
                (p3b, p2b, p1b, p0b) if side < 0 else (p0b, p1b, p2b, p3b),
                (p0, p3, p3b, p0b), (p1, p1b, p2b, p2), (p2, p2b, p3b, p3), (p0, p0b, p1b, p1),
            ]
            for fv in faces:
                f = bm.faces.new(fv)
                f.material_index = roof_idx
        # Hastiales en -X / +X
        for sx_s in (-1.0, 1.0):
            gx = sx_s * (sx * 0.5)
            gv = [bm.verts.new((gx, -sy * 0.5, h)), bm.verts.new((gx, sy * 0.5, h)), bm.verts.new((gx, 0.0, h + ridge_h - 0.08))]
            fg = bm.faces.new(gv if sx_s > 0 else list(reversed(gv)))
            fg.material_index = 0
        # Cumbrera + ventanas + portón
        _bm_add_box(bm, (0.0, 0.0, h + ridge_h + 0.05), (sx + eave * 2.02, 0.34, 0.16), roof_idx)
        nw = max(2, int(sx // 5.5))
        for side_y in (-1.0, 1.0):
            for wi in range(nw):
                wx = -sx * 0.34 + wi * (sx * 0.68 / max(1, nw - 1))
                _bm_add_box(bm, (wx, side_y * (sy * 0.5 + 0.04), h * 0.55), (2.2, 0.10, 1.15), 5)
        _bm_add_box(bm, (-sx * 0.5 - 0.05, 0.0, min(1.8, h * 0.45)), (0.12, min(4.2, sy * 0.42), min(3.2, h * 0.68)), 6)

    elif kind == "ribbed_tech":
        # Replica planta técnica con 7 vigas blancas estructurales sobre bahías oscuras
        _bm_add_box(bm, (0.0, 0.0, plinth_h * 0.5), (sx + 0.12, sy + 0.12, plinth_h), 1)
        _bm_add_box(bm, (0.0, 0.0, plinth_h + (h - plinth_h - 0.9) * 0.5), (sx, sy, h - plinth_h - 0.9), 0)
        _bm_add_box(bm, (0.0, 0.0, h - 0.92), (sx - 0.5, sy - 0.5, 0.25), 4)
        pt = 0.45
        _bm_add_box(bm, (0.0, sy * 0.5 - pt * 0.5, h - 0.45), (sx + 0.08, pt, 0.90), 2)
        _bm_add_box(bm, (0.0, -sy * 0.5 + pt * 0.5, h - 0.45), (sx + 0.08, pt, 0.90), 2)
        _bm_add_box(bm, (sx * 0.5 - pt * 0.5, 0.0, h - 0.45), (pt, sy + 0.08, 0.90), 2)
        _bm_add_box(bm, (-sx * 0.5 + pt * 0.5, 0.0, h - 0.45), (pt, sy + 0.08, 0.90), 2)
        for ri in range(7):
            rx = -sx * 0.42 + ri * (sx * 0.84 / 6.0)
            _bm_add_box(bm, (rx, 0.0, h - 0.42), (0.65, sy - 0.4, 0.88), 2)
        for wi in range(4):
            wx = -sx * 0.36 + wi * (sx * 0.72 / 3.0)
            _bm_add_box(bm, (wx, -sy * 0.5 - 0.04, 1.9), (2.4, 0.12, 1.6), 6)

    elif kind == "substation":
        # Losa base + muro perimetral 2.6 m + 2 casetas + 3 transformadores con aletas
        _bm_add_box(bm, (0.0, 0.0, 0.15), (sx, sy, 0.30), 1)
        wt, wh = 0.32, 2.6
        _bm_add_box(bm, (0.0, sy * 0.5 - wt * 0.5, wh * 0.5), (sx, wt, wh), 0)
        _bm_add_box(bm, (0.0, -sy * 0.5 + wt * 0.5, wh * 0.5), (sx, wt, wh), 0)
        _bm_add_box(bm, (sx * 0.5 - wt * 0.5, 0.0, wh * 0.5), (wt, sy, wh), 0)
        _bm_add_box(bm, (-sx * 0.5 + wt * 0.5, 0.0, wh * 0.5), (wt, sy, wh), 0)
        _bm_add_box(bm, (-sx * 0.28, sy * 0.14, 2.0), (5.8, 4.6, 4.0), 0)
        _bm_add_box(bm, (-sx * 0.28, sy * 0.14, 4.05), (6.1, 4.9, 0.22), 2)
        _bm_add_box(bm, (sx * 0.28, -sy * 0.16, 1.9), (5.2, 4.2, 3.8), 0)
        _bm_add_box(bm, (sx * 0.28, -sy * 0.16, 3.85), (5.5, 4.5, 0.22), 2)
        for ti in range(3):
            tx = -2.2 + ti * 3.0
            _bm_add_box(bm, (tx, -0.5, 1.45), (1.8, 2.6, 2.6), 6)
            _bm_add_box(bm, (tx, -0.5, 2.95), (0.35, 0.35, 0.6), 2)

    elif kind == "canopy":
        # Losa + columnas metálicas + cubierta inclinada abierta terracota
        _bm_add_box(bm, (0.0, 0.0, 0.10), (sx, sy, 0.20), 1)
        for cx_i in (-0.44, -0.15, 0.15, 0.44):
            for cy_i in (-0.38, 0.38):
                _bm_add_box(bm, (cx_i * sx, cy_i * sy, h * 0.5), (0.24, 0.24, h), 6)
        v0 = bm.verts.new((-sx * 0.52, -sy * 0.54, h - 0.15))
        v1 = bm.verts.new((sx * 0.52, -sy * 0.54, h - 0.15))
        v2 = bm.verts.new((sx * 0.52, sy * 0.54, h + 0.55))
        v3 = bm.verts.new((-sx * 0.52, sy * 0.54, h + 0.55))
        v0b = bm.verts.new((-sx * 0.52, -sy * 0.54, h - 0.32))
        v1b = bm.verts.new((sx * 0.52, -sy * 0.54, h - 0.32))
        v2b = bm.verts.new((sx * 0.52, sy * 0.54, h + 0.38))
        v3b = bm.verts.new((-sx * 0.52, sy * 0.54, h + 0.38))
        for fv in ((v0, v1, v2, v3), (v3b, v2b, v1b, v0b), (v0, v0b, v1b, v1), (v2, v3, v3b, v2b), (v1, v1b, v2b, v2), (v3, v0, v0b, v3b)):
            bm.faces.new(fv).material_index = roof_idx

    elif kind == "gazebo_oct":
        rad = sx * 0.5
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8, radius1=rad, radius2=rad, depth=0.28, matrix=Matrix.Translation((0.0, 0.0, 0.14)))
        for f in bm.faces:
            f.material_index = 1
        for k in range(8):
            ang = math.radians(k * 45.0 + 22.5)
            _bm_add_box(bm, (math.cos(ang) * rad * 0.80, math.sin(ang) * rad * 0.80, 1.35), (0.22, 0.22, 2.5), 0)
        res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8, radius1=rad * 1.12, radius2=0.18, depth=h - 2.35, matrix=Matrix.Translation((0.0, 0.0, 2.55 + (h - 2.35) * 0.5)))
        for v in res["verts"]:
            for f in v.link_faces:
                f.material_index = roof_idx

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _apply_box_uv_bm(bm, scale=0.22)

    mesh = bpy.data.meshes.new(f"Mesh_{spec['name']}")
    bm.to_mesh(mesh)
    bm.free()
    for m in mat_list:
        mesh.materials.append(m)
    mesh.update()

    obj = bpy.data.objects.new(spec["name"], mesh)
    obj.location = (float(spec["cx"]), float(spec["cy"]), Z_GROUND_Z19)
    obj.rotation_euler = (0.0, 0.0, math.radians(float(spec["rot"])))
    target_col.objects.link(obj)
    return obj


def build_m4_elevated_structures(cols: dict[str, bpy.types.Collection], ac_mesh: bpy.types.Mesh | None = None) -> dict:
    """Eleva en 3D las 16 edificaciones identificadas en Zona A (Imagen 0) y Zona B (Imagen 2)."""
    d_col = cols["M4_SVBC_Detalles_Prioritarios"]
    mats = _build_m4_arch_materials()
    created: list[str] = []
    roof_acs = 0
    for sp in M4_ELEVATED_SPECS:
        _build_m4_arch_building(sp, mats, d_col)
        created.append(sp["name"])
        if ac_mesh is not None and sp.get("roof_acs"):
            rad = math.radians(float(sp["rot"]))
            c, s = math.cos(rad), math.sin(rad)
            z_roof = Z_GROUND_Z19 + float(sp["h"]) - 0.45
            for lx, ly in sp["roof_acs"]:
                wx = float(sp["cx"]) + lx * c - ly * s
                wy = float(sp["cy"]) + lx * s + ly * c
                roof_acs += 1
                _spawn_shared_instance(
                    f"M4_RoofProp_ac_{roof_acs:02d}",
                    ac_mesh,
                    d_col,
                    (wx, wy, z_roof),
                    float(sp["rot"]),
                    1.0,
                )
    return {"elevated_buildings": len(created), "rooftop_ac_units": roof_acs, "names": created}


def _build_clearance_checker(empalme: dict):
    svbc_cfg = empalme["sistema_coordenadas_mapa_svbc"]
    origin_lat = float(svbc_cfg["origen"]["lat"])
    origin_lon = float(svbc_cfg["origen"]["lon"])

    # 1. Pistas (franja de seguridad desde el eje)
    rwy_defs = []
    for rw in svbc_cfg["pistas"]:
        cx, cy = latlon_to_xy(float(rw["lat"]), float(rw["lon"]), origin_lat, origin_lon)
        rad = math.radians(float(rw["hdg_deg"]))
        rwy_defs.append((cx, cy, math.sin(rad), math.cos(rad), float(rw["length_m"]) * 0.5 + 30.0, 44.0))

    # 2. Triángulos reales de plataformas y calles de rodaje
    pavement_tris: list[tuple[float, float, float, float, float, float, float, float, float, float]] = []
    for oname in ("SVBC_Plataformas_Aprons", "SVBC_Calles_de_Rodaje"):
        obj = bpy.data.objects.get(oname)
        if obj is None or obj.type != "MESH" or obj.data is None:
            continue
        mw = obj.matrix_world
        mesh = obj.data
        mesh.calc_loop_triangles()
        verts_xy = [(mw @ v.co).xy for v in mesh.vertices]
        for tri in mesh.loop_triangles:
            a, b, c = verts_xy[tri.vertices[0]], verts_xy[tri.vertices[1]], verts_xy[tri.vertices[2]]
            mnx = min(a[0], b[0], c[0])
            mxx = max(a[0], b[0], c[0])
            mny = min(a[1], b[1], c[1])
            mxy = max(a[1], b[1], c[1])
            if mxx < -400 or mnx > 520 or mxy < -650 or mny > 580:
                continue
            pavement_tris.append((a[0], a[1], b[0], b[1], c[0], c[1], mnx, mxx, mny, mxy))

    # 3. Cajas de exclusión: Terminal_2 (2 cajas fieles), edificios M4 elevados, aeronaves y reserva M3
    excl_boxes: list[tuple[float, float, float, float, str]] = [
        (-116.0, 112.0, -108.0, 44.0, "Terminal_2_M1M2_Core"),
        (-116.0, 10.0, 40.0, 82.0, "Terminal_2_Ala_Norte"),
    ]
    edif_veg_boxes = _elevated_aabb_list(pad=4.2)
    edif_prop_boxes = _elevated_aabb_list(pad=1.8)
    for cname in ("03_Edificios_Terminales_IUAC", "04_Hangares_y_Base_Aerea", "06_Aeronaves_y_Vehiculos"):
        col = bpy.data.collections.get(cname)
        if col is None:
            continue
        pad = 13.0 if cname == "06_Aeronaves_y_Vehiculos" else 6.5
        for o in col.objects:
            if o.type != "MESH":
                continue
            pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
            mnx, mxx = min(p.x for p in pts), max(p.x for p in pts)
            mny, mxy = min(p.y for p in pts), max(p.y for p in pts)
            if mxx < -380 or mnx > 520 or mxy < -640 or mny > 560:
                continue
            if o.name == "Terminal_2":
                continue
            excl_boxes.append((mnx - pad, mxx + pad, mny - pad, mxy + pad, o.name))

    # Reserva despejada para M3 (coordenadas SVBC reales; fallback a /tmp/analisis_espacial_m3.json)
    m3_poly: list[tuple[float, float]] | None = None
    m3_path = _resolve_m3_json()
    if m3_path is not None:
        try:
            m3_data = json.loads(m3_path.read_text(encoding="utf-8"))
            raw_poly = (
                m3_data.get("reserva_para_m4", {}).get("poligono_svbc_m")
                or m3_data.get("poligono_macro_svbc_m")
            )
            if raw_poly:
                m3_poly = [(float(p[0]), float(p[1])) for p in raw_poly]
        except Exception:
            m3_poly = None
    if m3_poly is None:
        excl_boxes.append((235.0, 460.0, 105.0, 500.0, "M3_reserva_ovalo_este"))
        excl_boxes.append((55.0, 240.0, -115.0, 65.0, "M3_reserva_estacionamiento_t2"))

    # Grillas XY de geometría real de HANAGARES_2 y HANAGARES_1 (sus AABB gigantes envuelven zonas verdes libres)
    def _build_obj_xy_grid(obj_name: str, min_z: float | None = None) -> list[tuple[float, float]]:
        out: list[tuple[float, float]] = []
        obj = bpy.data.objects.get(obj_name)
        if obj and obj.type == "MESH" and obj.data:
            mw_o = obj.matrix_world
            seen: set[tuple[int, int]] = set()
            for v in obj.data.vertices:
                wp = mw_o @ v.co
                if min_z is not None and wp.z <= min_z:
                    continue
                cell = (int(math.floor(wp.x)), int(math.floor(wp.y)))
                if cell not in seen:
                    seen.add(cell)
                    out.append((float(wp.x), float(wp.y)))
        return out

    h2_pts = _build_obj_xy_grid("HANAGARES_2", min_z=None)
    h1_pts = _build_obj_xy_grid("HANAGARES_1", min_z=0.3)

    def is_clear(x: float, y: float, pav_margin: float = 10.0, box_pad: float = 0.0) -> bool:
        for cx, cy, fx, fy, hl, hw in rwy_defs:
            dx, dy = x - cx, y - cy
            along = abs(dx * fx + dy * fy)
            across = abs(dx * fy - dy * fx)
            if along <= hl and across <= hw + pav_margin * 0.3:
                return False
        for mnx, mxx, mny, mxy, lbl in excl_boxes + edif_veg_boxes:
            if lbl in ("HANAGARES_2", "HANAGARES_1"):
                continue
            if (mnx - box_pad) <= x <= (mxx + box_pad) and (mny - box_pad) <= y <= (mxy + box_pad):
                return False
        if h2_pts and any(math.hypot(x - hx, y - hy) < 10.0 + box_pad for hx, hy in h2_pts):
            return False
        if h1_pts and any(math.hypot(x - hx, y - hy) < 4.5 + box_pad for hx, hy in h1_pts):
            return False
        if m3_poly is not None:
            if _point_in_poly(x, y, m3_poly):
                return False
            n_m3 = len(m3_poly)
            for i_m3 in range(n_m3):
                ax, ay = m3_poly[i_m3]
                bx, by = m3_poly[(i_m3 + 1) % n_m3]
                if _dist_to_seg(x, y, ax, ay, bx, by) < 5.0 + box_pad:
                    return False
        for ax, ay, bx, by, cx, cy, mnx, mxx, mny, mxy in pavement_tris:
            if x < mnx - pav_margin or x > mxx + pav_margin or y < mny - pav_margin or y > mxy + pav_margin:
                continue
            if _point_in_tri(x, y, ax, ay, bx, by, cx, cy):
                return False
            if (
                _dist_to_seg(x, y, ax, ay, bx, by) < pav_margin
                or _dist_to_seg(x, y, bx, by, cx, cy) < pav_margin
                or _dist_to_seg(x, y, cx, cy, ax, ay) < pav_margin
            ):
                return False
        return True

    def is_clear_prop(
        x: float,
        y: float,
        pav_margin: float = 2.0,
        allow_aduana_pad: bool = False,
        allow_aduana_parking: bool = False,
    ) -> bool:
        """Chequeo estricto para props lado tierra usando geometría real de HANAGARES_1/2 y M4_Edif_*."""
        for cx, cy, fx, fy, hl, hw in rwy_defs:
            dx, dy = x - cx, y - cy
            if abs(dx * fx + dy * fy) <= hl and abs(dx * fy - dy * fx) <= hw + 1.5:
                return False
        if m3_poly is not None:
            if _point_in_poly(x, y, m3_poly):
                return False
            n_m3 = len(m3_poly)
            for i_m3 in range(n_m3):
                ax, ay = m3_poly[i_m3]
                bx, by = m3_poly[(i_m3 + 1) % n_m3]
                if _dist_to_seg(x, y, ax, ay, bx, by) < 5.0:
                    return False
        # Cuerpo concreto real de aduanaseniat (X[185.1,210.9], Y[-245.9,-220.8])
        if allow_aduana_pad and (184.5 <= x <= 211.5 and -246.5 <= y <= -220.2):
            return False
        if h2_pts and any(math.hypot(x - hx, y - hy) < 2.5 for hx, hy in h2_pts):
            return False
        if h1_pts and any(math.hypot(x - hx, y - hy) < 2.5 for hx, hy in h1_pts):
            return False
        for mnx, mxx, mny, mxy, lbl in excl_boxes + edif_prop_boxes:
            if lbl in ("HANAGARES_2", "HANAGARES_1"):
                continue
            if (allow_aduana_pad or allow_aduana_parking) and lbl == "aduanaseniat":
                continue
            if mnx <= x <= mxx and mny <= y <= mxy:
                return False
        if allow_aduana_parking:
            return True
        for ax, ay, bx, by, cx, cy, mnx, mxx, mny, mxy in pavement_tris:
            if x < mnx - pav_margin or x > mxx + pav_margin or y < mny - pav_margin or y > mxy + pav_margin:
                continue
            if _point_in_tri(x, y, ax, ay, bx, by, cx, cy):
                return False
            if pav_margin > 0.0 and (
                _dist_to_seg(x, y, ax, ay, bx, by) < pav_margin
                or _dist_to_seg(x, y, bx, by, cx, cy) < pav_margin
                or _dist_to_seg(x, y, cx, cy, ax, ay) < pav_margin
            ):
                return False
        return True

    return is_clear, is_clear_prop, len(pavement_tris), (m3_poly is not None)


def _load_collection_asset(
    key: str,
    path: Path,
    *,
    base_center_z_band: float | None = None,
    exclude_substrs: tuple[str, ...] = (),
    max_img_dim: int = 1024,
) -> tuple[bpy.types.Collection, Vector, Vector]:
    """Carga un .blend preservando su instancing interno y capas UV sin join()."""
    cname = f"_Tpl_M4_{key}"
    old = bpy.data.collections.get(cname)
    if old is not None:
        bpy.data.collections.remove(old)
    tpl_col = bpy.data.collections.new(cname)
    before_imgs = set(bpy.data.images)
    exclude = ("boolean", "pared_blanca", "backdrop", "studio", "pot", "maceta", "vase", "planter", "camera", "light") + tuple(
        s.lower() for s in exclude_substrs
    )
    with bpy.data.libraries.load(str(path.resolve()), link=False) as (df, dt):
        dt.objects = list(df.objects)

    raw_objs = [o for o in dt.objects if o is not None]
    for o in raw_objs:
        tpl_col.objects.link(o)
    bpy.context.scene.collection.children.link(tpl_col)
    bpy.context.view_layer.update()

    kept: list[bpy.types.Object] = []
    drop: list[bpy.types.Object] = []
    for o in raw_objs:
        if o.type != "MESH" or any(s in o.name.lower() for s in exclude):
            drop.append(o)
            continue
        wm = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = wm
        o.lock_location = (False, False, False)
        o.lock_rotation = (False, False, False)
        o.lock_scale = (False, False, False)
        if o.animation_data:
            o.animation_data_clear()
        for md in list(o.modifiers):
            if md.type == "SUBSURF":
                o.modifiers.remove(md)
        if o.data:
            for m in o.data.materials:
                _enforce_material_pbr_36(m, max_img_dim=max_img_dim, before_imgs=before_imgs)
        kept.append(o)

    for o in drop:
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.view_layer.update()

    if base_center_z_band is not None:
        pts = [o.matrix_world @ v.co for o in kept if o.data and o.data.vertices for v in o.data.vertices]
    else:
        pts = [o.matrix_world @ Vector(c) for o in kept if o.data and o.data.vertices for c in o.bound_box]
    bpy.context.scene.collection.children.unlink(tpl_col)
    if not pts:
        raise RuntimeError(f"Colección plantilla {key} sin vértices")
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    if base_center_z_band is not None:
        base_pts = [p for p in pts if p.z <= mn.z + base_center_z_band]
        if base_pts:
            ax = 0.5 * (min(p.x for p in base_pts) + max(p.x for p in base_pts))
            ay = 0.5 * (min(p.y for p in base_pts) + max(p.y for p in base_pts))
            anchor = Vector((ax, ay, mn.z))
        else:
            anchor = Vector((0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), mn.z))
    else:
        anchor = Vector((0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), mn.z))
    return tpl_col, (mx - mn), anchor


def _spawn_collection_instance(
    name: str,
    tpl: tuple[bpy.types.Collection, Vector, Vector],
    target_col: bpy.types.Collection,
    pos: tuple[float, float, float],
    rot_z_deg: float,
    scale: float,
) -> bpy.types.Object:
    tpl_col, _sz, anchor = tpl
    inst = bpy.data.objects.new(name, None)
    inst.instance_type = "COLLECTION"
    inst.instance_collection = tpl_col
    target_col.objects.link(inst)
    rot_m = Euler((0.0, 0.0, math.radians(rot_z_deg)), "XYZ").to_matrix().to_4x4()
    scale_m = Matrix.Diagonal((scale, scale, scale, 1.0))
    loc = Vector(pos) - (rot_m @ scale_m) @ anchor
    inst.matrix_world = Matrix.Translation(loc) @ rot_m @ scale_m
    return inst


def populate_vegetation_3d(empalme: dict, cols: dict[str, bpy.types.Collection]) -> dict:
    v_col = cols["M4_SVBC_Vegetacion_Entorno_IUAC"]
    clear_collection_objects(v_col)

    hidden_grass = 0
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("Grass"):
            c = o.matrix_world.translation
            if -350.0 <= c.x <= 450.0 and -560.0 <= c.y <= 480.0:
                o.hide_render = True
                o.hide_viewport = True
                hidden_grass += 1

    # Plantillas 3D reales con INSTANCING OBLIGATORIO (<= 1024px)
    # palm_a, areca y livistona preservan sus capas UV y sub-mallas internas compartidas vía collection instance
    tpls_mesh = {
        "shade_a": _load_shared_mesh_asset("shade_a", MOD_AD_DIR / "shade_tree_a_png.glb", "glb", base_center_z_band=0.55, max_img_dim=1024),
        "shrub": _load_shared_mesh_asset("shrub", MOD_AD_DIR / "shrub_bush.blend", "blend", max_img_dim=1024),
        "ph_shrub": _load_shared_mesh_asset("ph_shrub", MOD_F360_DIR / "ph_shrub_02" / "shrub_02_2k.gltf", "gltf", keep_only=("shrub_02_c",), max_img_dim=1024),
        "ph_grass": _load_shared_mesh_asset("ph_grass", MOD_F360_DIR / "ph_grass_bermuda_01" / "grass_bermuda_01_2k.gltf", "gltf", keep_only=("grass_bermuda_01_seedling_d",), max_img_dim=1024),
        "ph_fern": _load_shared_mesh_asset("ph_fern", MOD_F360_DIR / "ph_fern_02" / "fern_02_2k.gltf", "gltf", keep_only=("fern_02_b",), max_img_dim=1024),
        "ph_calathea": _load_shared_mesh_asset("ph_calathea", MOD_F360_DIR / "ph_calathea_orbifolia_01" / "calathea_orbifolia_01_2k.gltf", "gltf", keep_only=("calathea_orbifolia_01_a",), max_img_dim=1024),
        "ph_stone": _load_shared_mesh_asset("ph_stone", MOD_F360_DIR / "ph_stone_01" / "stone_01_2k.gltf", "gltf", max_img_dim=1024),
        "shrub_03": _load_shared_mesh_asset("shrub_03", MOD_M4_DIR / "shrub_03" / "shrub_03_1k.gltf", "gltf", keep_only=("shrub_03_a",), max_img_dim=1024),
        "grass_med": _load_shared_mesh_asset("grass_med", MOD_M4_DIR / "grass_medium_01" / "grass_medium_01_1k.gltf", "gltf", keep_only=("grass_medium_01_mid_a",), max_img_dim=1024),
    }
    tpls_col = {
        "palm_a": _load_collection_asset("palm_a", MOD_AD_DIR / "palm_tree_a.blend", base_center_z_band=0.60, max_img_dim=1024),
        "areca": _load_collection_asset("areca", MOD_F360_DIR / "areca_palm_225.blend", exclude_substrs=("cylinder", "cube"), max_img_dim=1024),
        "livistona": _load_collection_asset("livistona", MOD_F360_DIR / "livistona_160.blend", exclude_substrs=("cylinder", "cube"), max_img_dim=1024),
    }
    tpl_heights = {k: max(0.05, float(v[1].z)) for k, v in tpls_mesh.items()}
    for k, v in tpls_col.items():
        tpl_heights[k] = max(0.25, float(v[1].z))

    is_clear, _is_clear_prop, n_tris, used_m3_json = _build_clearance_checker(empalme)
    rng = random.Random(202604)

    counts = {k: 0 for k in tpl_heights}
    placed_xy: list[tuple[float, float, float]] = []

    def try_place(
        kind: str,
        x: float,
        y: float,
        target_h: float,
        min_sep: float,
        pav_margin: float,
        allow_sightline: bool = False,
    ) -> bool:
        if not allow_sightline and kind in ("shade_a", "palm_a") and (186.0 <= x <= 228.0 and -284.0 <= y <= -246.0):
            return False
        if not allow_sightline and (
            (158.0 <= x <= 196.0 and -236.0 <= y <= -192.0)
            or (10.0 <= x <= 185.0 and 165.0 <= y <= 202.0)
            or (114.0 <= x <= 140.0 and -256.0 <= y <= -224.0)
        ):
            return False
        eff_margin = (pav_margin + 2.5) if kind in tpls_col else pav_margin
        box_pad = 2.5 if kind in tpls_col else 0.0
        if not is_clear(x, y, pav_margin=eff_margin, box_pad=box_pad):
            return False
        for px, py, pr in placed_xy:
            if math.hypot(x - px, y - py) < max(min_sep, pr) * 0.68:
                return False
        sc = target_h / tpl_heights[kind]
        idx = counts[kind] + 1
        counts[kind] = idx
        fallback_z = Z_GROUND_Z19 if (-240.0 <= x <= 380.0 and -440.0 <= y <= 420.0) else Z_GROUND_Z18
        z_ground = _raycast_ground_z(x, y, fallback_z)
        if kind in tpls_col:
            _spawn_collection_instance(
                f"M4_Veg_{kind}_{idx:03d}",
                tpls_col[kind],
                v_col,
                pos=(x, y, z_ground),
                rot_z_deg=rng.uniform(0.0, 360.0),
                scale=sc,
            )
        else:
            _spawn_shared_instance(
                f"M4_Veg_{kind}_{idx:03d}",
                tpls_mesh[kind][0],
                v_col,
                pos=(x, y, z_ground),
                rot_z_deg=rng.uniform(0.0, 360.0),
                scale=sc,
            )
        placed_xy.append((x, y, min_sep))
        return True

    zones = [
        {"box": (-45.0, 185.0, -142.0, -118.0), "trees": 24, "palms": 22, "shrubs": 28, "grass": 18, "under": 10},
        {"box": (-85.0, -6.0, -405.0, -148.0), "trees": 18, "palms": 14, "shrubs": 16, "grass": 12, "under": 6},
        {"box": (222.0, 375.0, -345.0, -120.0), "trees": 30, "palms": 26, "shrubs": 28, "grass": 18, "under": 14},
        {"box": (-105.0, -22.0, 96.0, 440.0), "trees": 22, "palms": 18, "shrubs": 20, "grass": 14, "under": 8},
        {"box": (-25.0, 225.0, 38.0, 56.0), "trees": 10, "palms": 12, "shrubs": 14, "grass": 8, "under": 6},
        {"box": (225.0, 415.0, -520.0, -350.0), "trees": 16, "palms": 14, "shrubs": 14, "grass": 8, "under": 6},
        {"box": (30.0, 225.0, 438.0, 495.0), "trees": 12, "palms": 10, "shrubs": 10, "grass": 6, "under": 4},
        {"box": (145.0, 228.0, -355.0, -255.0), "trees": 14, "palms": 14, "shrubs": 24, "grass": 22, "under": 28},
    ]

    for z_idx, zc in enumerate(zones):
        x0, x1, y0, y1 = zc["box"]
        tree_target = sum(z["trees"] for z in zones[: z_idx + 1])
        for _ in range(zc["trees"] * 12):
            if counts["shade_a"] >= tree_target:
                break
            try_place("shade_a", rng.uniform(x0, x1), rng.uniform(y0, y1), target_h=rng.uniform(7.5, 13.8), min_sep=11.0, pav_margin=11.0)

        palm_target = sum(z["palms"] for z in zones[: z_idx + 1])
        for _ in range(zc["palms"] * 12):
            if (counts["palm_a"] + counts["areca"] + counts["livistona"]) >= palm_target:
                break
            r = rng.random()
            if r < 0.62:
                kind, h, sep = "palm_a", rng.uniform(8.8, 14.5), 7.2
            elif r < 0.82:
                kind, h, sep = "areca", rng.uniform(2.8, 4.8), 4.0
            else:
                kind, h, sep = "livistona", rng.uniform(2.4, 3.9), 3.8
            try_place(kind, rng.uniform(x0, x1), rng.uniform(y0, y1), target_h=h, min_sep=sep, pav_margin=9.5)

        shrub_target = sum(z["shrubs"] for z in zones[: z_idx + 1])
        for _ in range(zc["shrubs"] * 10):
            if (counts["shrub"] + counts["ph_shrub"] + counts["shrub_03"]) >= shrub_target:
                break
            rv = rng.random()
            if rv < 0.42:
                kind, h = "shrub", rng.uniform(1.1, 2.2)
            elif rv < 0.72:
                kind, h = "ph_shrub", rng.uniform(0.9, 1.8)
            else:
                kind, h = "shrub_03", rng.uniform(0.9, 1.6)
            try_place(kind, rng.uniform(x0, x1), rng.uniform(y0, y1), target_h=h, min_sep=3.2, pav_margin=7.5)

        grass_target = sum(z["grass"] for z in zones[: z_idx + 1])
        for _ in range(zc["grass"] * 8):
            if (counts["ph_grass"] + counts["grass_med"]) >= grass_target:
                break
            kind = "ph_grass" if rng.random() < 0.50 else "grass_med"
            h = rng.uniform(0.35, 0.72) if kind == "ph_grass" else rng.uniform(0.45, 0.80)
            try_place(kind, rng.uniform(x0, x1), rng.uniform(y0, y1), target_h=h, min_sep=2.2, pav_margin=4.8)

        under_target = sum(z["under"] for z in zones[: z_idx + 1])
        for _ in range(zc["under"] * 10):
            if (counts["ph_fern"] + counts["ph_calathea"] + counts["ph_stone"]) >= under_target:
                break
            rv = rng.random()
            if rv < 0.40:
                kind, h, sep = "ph_fern", rng.uniform(0.55, 1.05), 2.0
            elif rv < 0.74:
                kind, h, sep = "ph_calathea", rng.uniform(0.55, 0.95), 2.0
            else:
                kind, h, sep = "ph_stone", rng.uniform(0.38, 0.75), 1.8
            try_place(kind, rng.uniform(x0, x1), rng.uniform(y0, y1), target_h=h, min_sep=sep, pav_margin=5.5)

    # Acentuar acceso vial Este junto a aduanaseniat con hilera limpia de palmas reales
    for py in range(-325, -155, 22):
        try_place("palm_a", 236.0, float(py), target_h=rng.uniform(10.5, 13.5), min_sep=6.0, pav_margin=7.5)

    # Jardín tropical 3D curado en el primer plano y flancos de Cam_M4_06 (SE de aduanaseniat, altura baja en eje central)
    curated_garden = [
        # 2 palmeras marco lateral fuera del eje central
        ("palm_a", 182.0, -262.0, 8.6, 4.5, 4.0, True),
        ("palm_a", 229.5, -263.0, 8.4, 4.5, 4.0, True),
        # Flancos medios areca (2.0-2.4 m)
        ("areca", 191.5, -262.5, 2.3, 2.2, 3.5, True),
        ("areca", 219.5, -258.5, 2.1, 2.2, 3.5, True),
        ("areca", 221.0, -266.0, 2.2, 2.2, 3.5, True),
        # Livistona baja/media (1.3-1.6 m)
        ("livistona", 195.5, -265.0, 1.5, 2.0, 3.5, True),
        ("livistona", 215.0, -262.0, 1.4, 2.0, 3.5, True),
        ("livistona", 204.5, -268.5, 1.45, 2.0, 3.5, True),
        # 8 arbustos densos en 2 islas orgánicas (0.85-1.25 m)
        ("shrub_03", 197.5, -261.5, 1.05, 1.8, 3.5, True),
        ("ph_shrub", 201.5, -264.0, 1.15, 1.8, 3.5, True),
        ("shrub_03", 207.5, -266.5, 0.95, 1.8, 3.5, True),
        ("ph_shrub", 212.0, -264.5, 1.10, 1.8, 3.5, True),
        ("shrub_03", 217.0, -262.5, 1.00, 1.8, 3.5, True),
        ("ph_shrub", 194.0, -268.0, 1.20, 1.8, 3.5, True),
        ("shrub_03", 211.5, -269.5, 0.90, 1.8, 3.5, True),
        ("ph_shrub", 218.5, -269.0, 0.95, 1.8, 3.5, True),
        # 18 sotobosque tropical y rocas naturales (0.45-0.85 m) rodeando las islas
        ("ph_fern", 199.2, -262.8, 0.72, 1.5, 3.2, True),
        ("ph_calathea", 203.2, -262.6, 0.68, 1.5, 3.2, True),
        ("grass_med", 196.2, -259.6, 0.58, 1.4, 3.2, True),
        ("ph_stone", 200.5, -260.4, 0.48, 1.4, 3.2, True),
        ("ph_fern", 205.8, -265.2, 0.75, 1.5, 3.2, True),
        ("ph_calathea", 209.4, -265.0, 0.70, 1.5, 3.2, True),
        ("grass_med", 213.8, -266.8, 0.60, 1.4, 3.2, True),
        ("ph_stone", 208.8, -268.8, 0.52, 1.4, 3.2, True),
        ("ph_fern", 215.8, -260.2, 0.74, 1.5, 3.2, True),
        ("ph_calathea", 219.2, -264.6, 0.66, 1.5, 3.2, True),
        ("grass_med", 216.2, -267.8, 0.62, 1.4, 3.2, True),
        ("ph_stone", 214.0, -269.8, 0.46, 1.4, 3.2, True),
        ("ph_fern", 193.5, -265.2, 0.76, 1.5, 3.2, True),
        ("ph_calathea", 198.2, -267.6, 0.72, 1.5, 3.2, True),
        ("grass_med", 202.0, -270.2, 0.56, 1.4, 3.2, True),
        ("ph_stone", 196.8, -270.4, 0.50, 1.4, 3.2, True),
        ("grass_med", 206.4, -271.2, 0.60, 1.4, 3.2, True),
        ("ph_fern", 220.4, -271.0, 0.70, 1.5, 3.2, True),
    ]
    garden_placed = 0
    for kind, gx, gy, gh, gsep, gmarg, gallow in curated_garden:
        if try_place(kind, gx, gy, target_h=gh, min_sep=gsep, pav_margin=gmarg, allow_sightline=gallow):
            garden_placed += 1

    # Imagen 0: hilera real de 5 palmas al sur de la Nave Naranja ARFF + 3 árboles en patio libre (0 sobre tejados)
    arff_veg_placed = 0
    for px in (-42.0, -32.0, -23.0, -14.0, -5.0):
        if try_place("palm_a", px, -158.0, target_h=rng.uniform(9.0, 11.2), min_sep=5.0, pav_margin=4.0, allow_sightline=True):
            arff_veg_placed += 1
    for kind, tx, ty, th, tsep in (
        ("shade_a", -26.0, -118.0, 7.8, 5.5),
        ("shade_a", -14.0, -126.0, 7.2, 5.5),
        ("shade_a", 2.0, -124.0, 7.6, 5.5),
    ):
        if try_place(kind, tx, ty, target_h=th, min_sep=tsep, pav_margin=4.0, allow_sightline=True):
            arff_veg_placed += 1

    # Imagen 2: Corredor Verde 3D HANAGARES_1 Sur (X[58,172], Y[74,96]) + vía curva sur + triángulo verde Este (Y<=145, >14m de M3)
    h1_belt_placed = 0
    h1_curated = [
        # Palmas reales a lo largo de la vía curva sur
        ("palm_a", 75.0, 56.0, 9.8, 4.5, 4.0),
        ("palm_a", 94.0, 59.0, 10.6, 4.5, 4.0),
        ("palm_a", 114.0, 62.0, 10.2, 4.5, 4.0),
        ("palm_a", 136.0, 65.0, 9.6, 4.5, 4.0),
        # Árboles de sombra medios en la franja verde (sin invadir acera ni módulos técnicos)
        ("shade_a", 63.0, 92.0, 6.2, 5.2, 3.8),
        ("shade_a", 84.0, 91.5, 6.8, 5.2, 3.8),
        ("shade_a", 104.0, 89.5, 6.4, 5.2, 3.8),
        ("shade_a", 126.0, 86.0, 6.0, 5.2, 3.8),
        ("shade_a", 169.0, 89.0, 6.6, 5.2, 3.8),
        # Arecas y livistonas acentuando la franja frente a HANAGARES_1
        ("areca", 70.0, 90.0, 2.8, 2.6, 3.0),
        ("areca", 95.0, 88.0, 3.0, 2.6, 3.0),
        ("areca", 118.0, 87.5, 2.7, 2.6, 3.0),
        ("livistona", 148.0, 88.5, 2.4, 2.4, 3.0),
        ("livistona", 161.0, 89.0, 2.2, 2.4, 3.0),
    ]
    for kind, hx, hy, hh, hsep, hmarg in h1_curated:
        if try_place(kind, hx, hy, target_h=hh, min_sep=hsep, pav_margin=hmarg, allow_sightline=True):
            h1_belt_placed += 1

    # Sotobosque y arbustos densos en la franja verde sur de HANAGARES_1 (X[58,172], Y[78,96])
    for _ in range(280):
        if h1_belt_placed >= 58:
            break
        rv = rng.random()
        if rv < 0.28:
            kind, hh, hsep = "shrub", rng.uniform(1.0, 1.85), 2.5
        elif rv < 0.50:
            kind, hh, hsep = "shrub_03", rng.uniform(0.9, 1.5), 2.2
        elif rv < 0.68:
            kind, hh, hsep = "ph_shrub", rng.uniform(0.85, 1.45), 2.2
        elif rv < 0.80:
            kind, hh, hsep = "ph_fern", rng.uniform(0.55, 0.95), 1.7
        elif rv < 0.90:
            kind, hh, hsep = "ph_calathea", rng.uniform(0.55, 0.90), 1.7
        elif rv < 0.96:
            kind, hh, hsep = "grass_med", rng.uniform(0.45, 0.78), 1.5
        else:
            kind, hh, hsep = "ph_stone", rng.uniform(0.38, 0.68), 1.5
        if try_place(kind, rng.uniform(58.0, 174.0), rng.uniform(76.0, 96.5), target_h=hh, min_sep=hsep, pav_margin=2.8, allow_sightline=True):
            h1_belt_placed += 1

    # Triángulo verde Este junto a HANAGARES_1 (X[182,218], Y[95,145], estrictamente al sur de M3)
    h1_east_placed = 0
    for _ in range(140):
        if h1_east_placed >= 22:
            break
        rv = rng.random()
        if rv < 0.22:
            kind, hh, hsep = "shade_a", rng.uniform(6.2, 8.8), 6.2
        elif rv < 0.40:
            kind, hh, hsep = "palm_a", rng.uniform(8.8, 12.2), 5.5
        elif rv < 0.65:
            kind, hh, hsep = "shrub_03", rng.uniform(1.0, 1.7), 2.6
        elif rv < 0.85:
            kind, hh, hsep = "ph_shrub", rng.uniform(0.9, 1.6), 2.4
        else:
            kind, hh, hsep = "grass_med", rng.uniform(0.45, 0.80), 1.8
        if try_place(kind, rng.uniform(182.0, 218.0), rng.uniform(95.0, 145.0), target_h=hh, min_sep=hsep, pav_margin=3.5, allow_sightline=True):
            h1_east_placed += 1

    return {
        "hidden_billboard_grass": hidden_grass,
        "pavement_tris_checked": n_tris,
        "used_m3_json": used_m3_json,
        "curated_garden_placed": garden_placed,
        "arff_veg_placed": arff_veg_placed,
        "h1_south_belt_placed": h1_belt_placed,
        "h1_east_triangle_placed": h1_east_placed,
        "counts_by_species": counts,
        "total_instances": sum(counts.values()),
    }


def _build_detailed_icao_light_mesh(name: str, mat_base: bpy.types.Material, mat_metal: bpy.types.Material, mat_lens: bpy.types.Material) -> bpy.types.Mesh:
    """Luminaria aeronáutica detallada (base frangible + mástil metálico + collar + cúpula óptica)."""
    bm = bmesh.new()
    # Base amarilla frangible (mat 0)
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10, radius1=0.20, radius2=0.14, depth=0.10, matrix=Matrix.Translation((0.0, 0.0, 0.05)))
    # Fuste metálico fino (mat 1)
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10, radius1=0.055, radius2=0.045, depth=0.24, matrix=Matrix.Translation((0.0, 0.0, 0.22)))
    # Collar soporte oscuro/metal (mat 1)
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.095, radius2=0.090, depth=0.06, matrix=Matrix.Translation((0.0, 0.0, 0.37)))
    # Lente / cúpula óptica emisora (mat 2)
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.088, radius2=0.068, depth=0.16, matrix=Matrix.Translation((0.0, 0.0, 0.48)))
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=6, radius=0.068, matrix=Matrix.Translation((0.0, 0.0, 0.56)))

    for f in bm.faces:
        zc = f.calc_center_median().z
        if zc < 0.105:
            f.material_index = 0
        elif zc < 0.405:
            f.material_index = 1
        else:
            f.material_index = 2

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat_base)
    mesh.materials.append(mat_metal)
    mesh.materials.append(mat_lens)
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(35.0)
    mesh.update()
    return mesh


def add_priority_details(empalme: dict, cols: dict[str, bpy.types.Collection]) -> dict:
    """Añade balizas aeronáuticas ICAO detalladas + props 3D reales instanciados alrededor de IUAC/aduanaseniat."""
    d_col = cols["M4_SVBC_Detalles_Prioritarios"]
    clear_collection_objects(d_col)

    svbc_cfg = empalme["sistema_coordenadas_mapa_svbc"]
    origin_lat = float(svbc_cfg["origen"]["lat"])
    origin_lon = float(svbc_cfg["origen"]["lon"])

    def _make_lens_mat(name: str, rgb: tuple[float, float, float], emit_strength: float) -> bpy.types.Material:
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        mat.use_nodes = True
        b = get_bsdf(mat)
        b.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
        b.inputs["Roughness"].default_value = 0.12
        if "Emission" in b.inputs:
            b.inputs["Emission"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
        if "Emission Strength" in b.inputs:
            b.inputs["Emission Strength"].default_value = emit_strength
        return mat

    mat_base = bpy.data.materials.get("Mat_M4_Baliza_Base") or bpy.data.materials.new("Mat_M4_Baliza_Base")
    mat_base.use_nodes = True
    b0 = get_bsdf(mat_base)
    b0.inputs["Base Color"].default_value = (0.85, 0.65, 0.08, 1.0)
    b0.inputs["Roughness"].default_value = 0.48

    mat_metal = bpy.data.materials.get("Mat_M4_Baliza_Metal") or bpy.data.materials.new("Mat_M4_Baliza_Metal")
    mat_metal.use_nodes = True
    bm_s = get_bsdf(mat_metal)
    bm_s.inputs["Base Color"].default_value = (0.20, 0.22, 0.24, 1.0)
    bm_s.inputs["Metallic"].default_value = 0.78
    bm_s.inputs["Roughness"].default_value = 0.36

    mat_lens_w = _make_lens_mat("Mat_M4_Baliza_Blanca", (1.0, 0.96, 0.86), 2.2)
    mat_lens_a = _make_lens_mat("Mat_M4_Baliza_Ambar", (1.0, 0.62, 0.10), 2.5)
    mat_lens_g = _make_lens_mat("Mat_M4_Baliza_Verde", (0.14, 0.96, 0.34), 2.8)
    mat_lens_b = _make_lens_mat("Mat_M4_Baliza_Azul", (0.14, 0.48, 1.0), 2.4)

    mesh_bal_w = _build_detailed_icao_light_mesh("Mesh_M4_Baliza_Borde_Pista_Blanca", mat_base, mat_metal, mat_lens_w)
    mesh_bal_a = _build_detailed_icao_light_mesh("Mesh_M4_Baliza_Borde_Pista_Ambar", mat_base, mat_metal, mat_lens_a)
    mesh_bal_g = _build_detailed_icao_light_mesh("Mesh_M4_Baliza_Umbral_Verde", mat_base, mat_metal, mat_lens_g)
    mesh_twy_bal = _build_detailed_icao_light_mesh("Mesh_M4_Baliza_Borde_Rodaje", mat_base, mat_metal, mat_lens_b)

    bal_w_count = 0
    bal_a_count = 0
    thr_g_count = 0
    for ri, rw in enumerate(svbc_cfg["pistas"]):
        cx, cy = latlon_to_xy(float(rw["lat"]), float(rw["lon"]), origin_lat, origin_lon)
        length = float(rw["length_m"])
        width = float(rw["width_m"])
        rad = math.radians(float(rw["hdg_deg"]))
        fx, fy = math.sin(rad), math.cos(rad)
        rx, ry = math.cos(rad), -math.sin(rad)
        z_b = 0.0 + ri * 0.004
        half_l = length * 0.5
        d = -half_l + 20.0
        idx = 0
        while d <= half_l - 20.0:
            is_amber = (half_l - abs(d)) <= 600.0
            m_use = mesh_bal_a if is_amber else mesh_bal_w
            for side in (-1.0, 1.0):
                px = cx + fx * d + rx * side * (width * 0.5 + 1.8)
                py = cy + fy * d + ry * side * (width * 0.5 + 1.8)
                _spawn_shared_instance(
                    f"M4_Baliza_Rwy{ri}_{idx:03d}_{'A' if is_amber else 'W'}_{'R' if side > 0 else 'L'}",
                    m_use,
                    d_col,
                    (px, py, z_b),
                    0.0,
                )
                if is_amber:
                    bal_a_count += 1
                else:
                    bal_w_count += 1
            d += 60.0
            idx += 1

        for end_sign, tag in ((-1.0, "A"), (1.0, "B")):
            td = end_sign * (half_l - 2.0)
            for ti in range(8):
                lat = -width * 0.45 + ti * (width * 0.90 / 7.0)
                px = cx + fx * td + rx * lat
                py = cy + fy * td + ry * lat
                _spawn_shared_instance(
                    f"M4_Baliza_Umbral_Rwy{ri}_{tag}_{ti:02d}",
                    mesh_bal_g,
                    d_col,
                    (px, py, z_b),
                    0.0,
                )
                thr_g_count += 1

    twy_bal = 0
    for d in range(-70, 71, 20):
        bx = -152.0 + math.sin(math.radians(12.47)) * d - math.cos(math.radians(12.47)) * 20.5
        by = -24.0 + math.cos(math.radians(12.47)) * d + math.sin(math.radians(12.47)) * 20.5
        _spawn_shared_instance(f"M4_Baliza_Twy_{twy_bal:03d}", mesh_twy_bal, d_col, (bx, by, -0.04), 0.0)
        twy_bal += 1

    # --- Props 3D reales CC0 / Drive con instancing compartido (<= 1024px) ---
    _is_clear, is_clear_prop, _n_tris, _used_m3 = _build_clearance_checker(empalme)
    prop_meshes = {
        "lamp": _load_shared_mesh_asset("ph_street_lamp_01", MOD_F360_DIR / "ph_street_lamp_01" / "street_lamp_01_2k.gltf", "gltf", max_img_dim=1024, target_height_m=5.8),
        "suv": _load_shared_mesh_asset("car_suv", MOD_F360_DIR / "car_suv.blend", "blend", max_img_dim=1024, remove_subsurf=True, target_length_m=4.5),
        "barrier": _load_shared_mesh_asset("concrete_road_barrier", MOD_M4_DIR / "concrete_road_barrier" / "concrete_road_barrier_1k.gltf", "gltf", max_img_dim=1024, target_length_m=2.2),
        "bench": _load_shared_mesh_asset("painted_wooden_bench", MOD_M4_DIR / "painted_wooden_bench" / "painted_wooden_bench_1k.gltf", "gltf", max_img_dim=1024, target_length_m=1.65),
        "trash": _load_shared_mesh_asset("metal_trash_can", MOD_M4_DIR / "metal_trash_can" / "metal_trash_can_1k.gltf", "gltf", exclude_substrs=("rust",), max_img_dim=1024, target_height_m=0.92),
        "hydrant": _load_shared_mesh_asset("fire_hydrant", MOD_M4_DIR / "fire_hydrant" / "fire_hydrant_1k.gltf", "gltf", exclude_substrs=("aged",), max_img_dim=1024, target_height_m=0.85),
        "power_box": _load_shared_mesh_asset("power_box_01", MOD_M4_DIR / "power_box_01" / "power_box_01_1k.gltf", "gltf", max_img_dim=1024, target_height_m=1.05),
        "ac_unit": _load_shared_mesh_asset("exterior_aircon_unit", MOD_M4_DIR / "exterior_aircon_unit" / "exterior_aircon_unit_1k.gltf", "gltf", exclude_substrs=("rusted",), max_img_dim=1024, target_height_m=1.05),
    }

    # --- Elevar las 16 edificaciones 3D PBR (Imagen 0 ARFF/Técnico + Imagen 2 HANAGARES_1 Sur) ---
    elev_stats = build_m4_elevated_structures(cols, ac_mesh=prop_meshes["ac_unit"][0])
    print(f"[M4] Edificaciones 3D elevadas: {elev_stats['elevated_buildings']} (+{elev_stats['rooftop_ac_units']} HVAC azotea)")

    # --- Variación realista de pintura automotriz en SUVs (1 sola malla compartida, 0 RAM extra) ---
    car_mat = bpy.data.materials.get("carPaint_color")
    if car_mat is not None and car_mat.use_nodes:
        nt_c = car_mat.node_tree
        nt_c.nodes.clear()
        n_obj = nt_c.nodes.new("ShaderNodeObjectInfo")
        n_obj.location = (-680, 0)
        n_ramp = nt_c.nodes.new("ShaderNodeValToRGB")
        n_ramp.location = (-400, 0)
        n_ramp.color_ramp.interpolation = "CONSTANT"
        car_colors = [
            (0.00, (0.82, 0.82, 0.80, 1.0)),  # Blanco perla
            (0.14, (0.58, 0.60, 0.63, 1.0)),  # Plata metálico
            (0.28, (0.14, 0.15, 0.17, 1.0)),  # Grafito
            (0.43, (0.04, 0.08, 0.22, 1.0)),  # Azul marino
            (0.57, (0.02, 0.02, 0.025, 1.0)), # Negro obsidiana
            (0.71, (0.28, 0.04, 0.05, 1.0)),  # Vinotinto metálico
            (0.86, (0.56, 0.50, 0.40, 1.0)),  # Beige champán
        ]
        cr = n_ramp.color_ramp
        while len(cr.elements) > 2:
            cr.elements.remove(cr.elements[-1])
        cr.elements[0].position, cr.elements[0].color = car_colors[0]
        cr.elements[1].position, cr.elements[1].color = car_colors[1]
        for pos, rgba in car_colors[2:]:
            el = cr.elements.new(pos)
            el.color = rgba
        n_bsdf = nt_c.nodes.new("ShaderNodeBsdfPrincipled")
        n_bsdf.location = (0, 0)
        n_bsdf.inputs["Metallic"].default_value = 0.65
        n_bsdf.inputs["Roughness"].default_value = 0.18
        if "Clearcoat" in n_bsdf.inputs:
            n_bsdf.inputs["Clearcoat"].default_value = 1.0
        if "Clearcoat Roughness" in n_bsdf.inputs:
            n_bsdf.inputs["Clearcoat Roughness"].default_value = 0.04
        n_out = nt_c.nodes.new("ShaderNodeOutputMaterial")
        n_out.location = (320, 0)
        nt_c.links.new(n_obj.outputs["Random"], n_ramp.inputs["Fac"])
        nt_c.links.new(n_ramp.outputs["Color"], n_bsdf.inputs["Base Color"])
        nt_c.links.new(n_bsdf.outputs["BSDF"], n_out.inputs["Surface"])

    prop_counts: dict[str, int] = {k: 0 for k in prop_meshes}
    skipped_props: list[str] = []

    def place_prop(
        kind: str,
        x: float,
        y: float,
        rot_z_deg: float,
        pav_margin: float = 2.0,
        allow_aduana_pad: bool = False,
        allow_aduana_parking: bool = False,
    ) -> bool:
        if not is_clear_prop(x, y, pav_margin=pav_margin, allow_aduana_pad=allow_aduana_pad, allow_aduana_parking=allow_aduana_parking):
            skipped_props.append(f"{kind}@({x:.1f},{y:.1f})")
            return False
        z_g = _raycast_ground_z(x, y, Z_GROUND_Z19)
        idx = prop_counts[kind] + 1
        prop_counts[kind] = idx
        _spawn_shared_instance(
            f"M4_Prop_{kind}_{idx:02d}",
            prop_meshes[kind][0],
            d_col,
            (x, y, z_g),
            rot_z_deg,
            1.0,
        )
        return True

    # 1. Luminarias viales (corredor Este junto a aduanaseniat, borde vial sur HANAGARES_2 y corredor HANAGARES_1 Sur)
    for ly in (-312.0, -288.0, -264.0, -240.0, -216.0, -192.0, -168.0, -144.0):
        place_prop("lamp", 227.0, ly, 180.0, pav_margin=1.5)
    for lx in (176.0, 198.0, 218.0):
        place_prop("lamp", lx, -258.5, 90.0, pav_margin=1.5)
    for ly in (-112.0, -88.0):
        place_prop("lamp", 122.0, ly, 180.0, pav_margin=2.0)
    # Imagen 2: 4 luminarias 3D reales reemplazando postes blancos planos frente a HANAGARES_1 Sur
    for lx, ly in ((78.0, 86.0), (108.0, 84.0), (136.0, 86.0), (166.0, 86.0)):
        place_prop("lamp", lx, ly, 90.0, pav_margin=1.5)

    # Marco geométrico real de la terraza de aduanaseniat (rotada -52.75°)
    W = Vector((174.47, -226.67))
    S = Vector((194.52, -253.04))
    E = Vector((221.46, -232.56))
    N = Vector((201.41, -206.18))
    t_se = (E - S).normalized()
    n_se = Vector((t_se.y, -t_se.x))
    ang_se = math.degrees(math.atan2(t_se.y, t_se.x))
    t_ne = (N - E).normalized()
    n_ne = Vector((t_ne.y, -t_ne.x))
    t_sw = (S - W).normalized()
    n_sw = Vector((t_sw.y, -t_sw.x))
    ang_sw = math.degrees(math.atan2(t_sw.y, t_sw.x))

    # 2. Imagen 1: 7 SUVs alineados a la vía diagonal (-52.75°), avenida central y zanja 100% despejadas
    #    - 5 en batería en los puestos pintados del estacionamiento asfaltado NO (SVBC_Plataformas_Aprons, Z=-0.047)
    for idx_u, u in enumerate((3.0, 6.8, 10.6, 14.4, 18.2)):
        sp = N + t_ne * u - n_ne * 5.2
        srot = -52.76 if idx_u % 2 == 0 else 127.24
        place_prop("suv", sp.x, sp.y, srot, pav_margin=0.0, allow_aduana_parking=True)
    #    - 2 en paralelo en la dársena pavimentada NE entre brocal y calzada diagonal (Z=-0.086)
    for u in (10.0, 17.5):
        sp = E + t_ne * u + n_ne * 2.4
        place_prop("suv", sp.x, sp.y, 37.24, pav_margin=1.0, allow_aduana_pad=True)

    # 3. Barreras New Jersey de concreto (5 paralelas al borde SW + 5 al borde del jardín, fuera del cruce diagonal)
    for u in (20.0, 22.8, 25.6, 28.4, 31.2):
        bp = W + t_sw * u + n_sw * 3.8
        place_prop("barrier", bp.x, bp.y, ang_sw, pav_margin=1.0, allow_aduana_pad=True)
    for by in (-259.0, -256.0, -253.0, -250.0, -247.0):
        place_prop("barrier", 221.5, by, 90.0, pav_margin=1.0, allow_aduana_pad=True)

    # 4. 4 bancas + 4 papeleras simétricas y paralelas al muro frontal SE (Z=-0.086 parejo, eje central libre)
    for u in (4.0, 9.5, 21.5, 27.5):
        bp = S + t_se * u + n_se * 3.0
        tp = S + t_se * (u + 1.55) + n_se * 3.0
        place_prop("bench", bp.x, bp.y, ang_se, pav_margin=0.8, allow_aduana_pad=True)
        place_prop("trash", tp.x, tp.y, ang_se, pav_margin=0.8, allow_aduana_pad=True)

    # Imagen 2: bancas + papeleras frente al edificio auxiliar sur de HANAGARES_1
    for bx, by in ((86.0, 82.0), (100.0, 82.5)):
        place_prop("bench", bx, by, 9.0, pav_margin=0.8)
        place_prop("trash", bx + 1.5, by + 0.2, 9.0, pav_margin=0.8)

    # 5. Hidrantes contra incendios y gabinetes eléctricos (aduanaseniat + HANAGARES_1 Sur)
    for hp in (
        S + t_se * 1.2 + n_se * 3.5,
        S + t_se * 32.5 + n_se * 3.5,
        Vector((224.5, -208.0)),
        Vector((224.5, -280.0)),
        Vector((66.5, 83.5)),
        Vector((164.5, 84.5)),
    ):
        place_prop("hydrant", hp.x, hp.y, 0.0, pav_margin=1.0, allow_aduana_pad=True)
    pbox_se = S + t_se * 35.0 + n_se * 3.0
    for px, py, prot in (
        (pbox_se.x, pbox_se.y, ang_se),
        (224.2, -250.0, 0.0),
        (131.5, 76.5, 9.0),
        (147.0, 77.5, 9.0),
    ):
        place_prop("power_box", px, py, prot, pav_margin=0.8, allow_aduana_pad=True)

    # 6. Condensadoras HVAC exteriores alineadas al muro NE sobre la losa plana de concreto (Z=0.020)
    for u in (3.8, 5.6, 7.4, 9.2):
        ap = E + t_ne * u - n_ne * 4.5
        place_prop("ac_unit", ap.x, ap.y, ang_se - 90.0, pav_margin=0.5, allow_aduana_pad=True)

    return {
        "runway_edge_lights": bal_w_count + bal_a_count,
        "runway_edge_white": bal_w_count,
        "runway_edge_amber": bal_a_count,
        "runway_threshold_green": thr_g_count,
        "taxi_edge_lights": twy_bal,
        "elevated_buildings": elev_stats["elevated_buildings"],
        "rooftop_ac_units": elev_stats["rooftop_ac_units"],
        "real_props_placed": prop_counts,
        "real_props_total": sum(prop_counts.values()),
        "real_props_skipped": skipped_props,
    }


def refine_world_lighting() -> bool:
    if not HDRI_PATH.is_file():
        return False
    scene = bpy.context.scene
    world = scene.world or bpy.data.worlds.new("SVBC_Daylight_World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-860, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(-120.0))
    mp.location = (-640, 0)
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])

    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = load_image_cached(HDRI_PATH, colorspace="Linear")
    env.location = (-380, 0)
    nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])

    # LightPath: luz indirecta moderada (0.55) y cielo visible luminoso Caribe (1.15)
    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.location = (-120, 260)

    bg_ind = nt.nodes.new("ShaderNodeBackground")
    bg_ind.inputs["Strength"].default_value = 0.55
    bg_ind.location = (-80, 40)
    nt.links.new(env.outputs["Color"], bg_ind.inputs["Color"])

    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.inputs["Strength"].default_value = 1.15
    bg_cam.location = (-80, -140)
    nt.links.new(env.outputs["Color"], bg_cam.inputs["Color"])

    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.location = (190, 60)
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg_ind.outputs["Background"], mix.inputs[1])
    nt.links.new(bg_cam.outputs["Background"], mix.inputs[2])

    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (420, 60)
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])

    # Equilibrar Sol_SVBC_Barcelona con cielo soleado Caribe
    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun and sun.type == "LIGHT":
        sun.data.energy = 3.6
        sun.data.angle = math.radians(0.8)

    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium Contrast"
    scene.view_settings.exposure = 0.0
    return True


def setup_qa_cameras(empalme: dict, cols: dict[str, bpy.types.Collection]) -> list[str]:
    cam_col = cols["M4_SVBC_Camaras_QA"]
    clear_collection_objects(cam_col)

    svbc_cfg = empalme["sistema_coordenadas_mapa_svbc"]
    origin_lat = float(svbc_cfg["origen"]["lat"])
    origin_lon = float(svbc_cfg["origen"]["lon"])
    r0 = svbc_cfg["pistas"][1]  # Pista 02/20 (mas cercana al lado IUAC)
    rx, ry = latlon_to_xy(float(r0["lat"]), float(r0["lon"]), origin_lat, origin_lon)
    r_hdg = math.radians(float(r0["hdg_deg"]))
    rfx, rfy = math.sin(r_hdg), math.cos(r_hdg)
    # Posición rasante sobre umbral/inicio touchdown 02 mirando hacia el norte-noreste (Terminal_2/pista)
    sk_cam_x = rx - rfx * (float(r0["length_m"]) * 0.5 - 30.0) - 9.0
    sk_cam_y = ry - rfy * (float(r0["length_m"]) * 0.5 - 30.0) - 4.0
    sk_tgt_x = rx - rfx * (float(r0["length_m"]) * 0.5 - 380.0)
    sk_tgt_y = ry - rfy * (float(r0["length_m"]) * 0.5 - 380.0)

    specs = [
        ("Cam_M4_01_Aerea_General", (980.0, -1450.0, 920.0), (-260.0, -100.0, 0.0), 30.0),
        ("Cam_M4_02_Terminal2_IUAC_Plataforma", (-165.0, -165.0, 52.0), (45.0, -55.0, 6.0), 34.0),
        ("Cam_M4_03_Hangares1_Entorno_Norte", (-175.0, 45.0, 92.0), (145.0, 255.0, 6.0), 32.0),
        ("Cam_M4_04_Hangares2_AduanaSENIAT", (335.0, -370.0, 54.0), (138.0, -245.0, 6.0), 35.0),
        ("Cam_M4_05_Rasante_Pista_Taxiway_PBR", (sk_cam_x, sk_cam_y, 7.5), (sk_tgt_x, sk_tgt_y, 0.5), 35.0),
        ("Cam_M4_06_Vegetacion_3D_Perimetral_IUAC", (224.0, -278.0, 6.8), (196.0, -236.0, 2.8), 32.0),
        ("Cam_M4_07_Interseccion_Pistas_HoldShort", (-195.0, -42.0, 11.0), (-55.0, -22.0, 4.0), 32.0),
        ("Cam_M4_08_SENIAT_Fachada_Frontal", (163.0, -197.0, 6.2), (195.0, -228.5, 4.8), 35.0),
        ("Cam_M4_09_Hangares1_Interior_Aeronaves", (11.0, 172.0, 5.0), (110.0, 196.0, 3.8), 28.0),
    ]

    names: list[str] = []
    for name, loc, target, lens in specs:
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        cd.clip_start = 0.5
        cd.clip_end = 15000.0
        co = bpy.data.objects.new(name, cd)
        co.location = loc
        direction = Vector(target) - Vector(loc)
        co.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        cam_col.objects.link(co)
        names.append(name)

    bpy.context.scene.camera = bpy.data.objects["Cam_M4_01_Aerea_General"]
    return names


def main() -> None:
    ver = check_blender_36()
    empalme = load_empalme()
    paths = module_paths("M4", ensure_dirs=True)

    print(f"[M4] Blender {ver[0]}.{ver[1]}.{ver[2]} | Abriendo base solo-lectura: {BLEND_IN}")
    bpy.ops.wm.open_mainfile(filepath=str(BLEND_IN.resolve()))
    scene = bpy.context.scene

    # Validación inicial del origen y Terminal_2
    eo = bpy.data.objects.get("ORIGEN_IUAC_TERMINAL2")
    assert eo is not None, "Falta ORIGEN_IUAC_TERMINAL2 en la escena base."
    assert eo.location.length < 1e-4, f"ORIGEN_IUAC_TERMINAL2 desplazado: {tuple(eo.location)}"
    assert "Terminal_2" in bpy.data.objects, "Falta Terminal_2 en la escena base."

    img_stats = normalize_and_reload_images()
    print(f"[M4] Imágenes base: ok={img_stats['already_ok']}, resueltas={img_stats['resolved']}, faltantes={len(img_stats['unresolved'])}")

    cols = setup_m4_collections_and_slots(empalme)
    ortho_meta = enhance_terrain(cols, paths)
    print(f"[M4] Terreno multi-res listo: z18={ortho_meta['z18']['width_px']}px ({ortho_meta['z18']['m_per_px_x']} m/px) | z19={ortho_meta['z19']['width_px']}px ({ortho_meta['z19']['m_per_px_x']} m/px)")

    rwy_stats = enhance_runways_and_pavements(empalme, cols, paths)
    print(f"[M4] Pistas/plataformas PBR + detalles aeronáuticos: {rwy_stats}")

    mat_stats = fix_missing_dds_and_enhance_buildings()
    print(f"[M4] Materiales DDS reparados={len(mat_stats['fixed_dds_materials'])}, edificios/torres PBR={mat_stats['enhanced_building_materials']}")

    veg_stats = populate_vegetation_3d(empalme, cols)
    print(f"[M4] Vegetación 3D instanciada: {veg_stats['total_instances']} instancias | Grass ocultos={veg_stats['hidden_billboard_grass']} | {veg_stats['counts_by_species']}")

    det_stats = add_priority_details(empalme, cols)
    print(f"[M4] Detalles prioritarios: {det_stats}")

    ac_mesh = next(
        (o.data for o in cols["M4_SVBC_Detalles_Prioritarios"].objects if o.name.startswith("M4_Prop_ac_unit_") and o.data),
        None,
    )
    seniat_stats = upgrade_aduanaseniat_architecture(cols, paths, find_pbr_map, ac_mesh=ac_mesh)
    print(f"[M4] SENIAT remodelado 3D: {seniat_stats}")
    h1_stats = upgrade_hanagares1_architecture(cols, paths, find_pbr_map)
    print(f"[M4] HANAGARES_1 remodelado 3D: {h1_stats}")
    h2_stats = upgrade_hanagares2_architecture(cols, paths, find_pbr_map)
    print(f"[M4] HANAGARES_2 remodelado 3D: {h2_stats}")
    ac_gse_stats = populate_hangar_aircraft_and_gse(cols, paths, _load_shared_mesh_asset)
    print(f"[M4] Flota civil + GSE en hangares: {ac_gse_stats}")

    hdri_ok = refine_world_lighting()
    cam_names = setup_qa_cameras(empalme, cols)
    print(f"[M4] HDRI aplicado={hdri_ok} | Cámaras QA={len(cam_names)}")

    # Invariantes finales
    assert bpy.data.objects["ORIGEN_IUAC_TERMINAL2"].location.length < 1e-4
    t2 = bpy.data.objects["Terminal_2"]
    assert not t2.hide_render and not t2.hide_viewport

    scene.render.engine = "CYCLES"
    scene.cycles.transparent_max_bounces = 16

    subsurf_capped = cap_all_subsurf_modifiers(1)
    try:
        bpy.ops.file.pack_all()
    except RuntimeError as exc:
        print(f"[AVISO] pack_all previo a dedup omitió archivo no crítico: {exc}", file=sys.stderr)
    dedup_removed = deduplicate_images_sha256()
    print(f"[M4] Higiene RAM: subsurf_capped={subsurf_capped}, imgs_dedup_sha256={dedup_removed}")

    out_blend = pack_and_save(paths["blend_out"], purge_orphans=True, compress=True)

    # Métricas post-guardado
    unique_meshes = {o.data for o in bpy.data.objects if o.type == "MESH" and o.data is not None}
    unique_verts = sum(len(m.vertices) for m in unique_meshes)
    unique_polys = sum(len(m.polygons) for m in unique_meshes)
    inst_verts = sum(len(o.data.vertices) for o in bpy.data.objects if o.type == "MESH" and o.data is not None)
    inst_polys = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH" and o.data is not None)
    broken_after = [img.name for img in bpy.data.images if img.type == "IMAGE" and img.size[0] == 0]
    packed_count = sum(1 for img in bpy.data.images if img.type == "IMAGE" and img.packed_file is not None)

    stats = {
        "blend_out": str(out_blend),
        "blend_size_mb": round(out_blend.stat().st_size / (1024 * 1024), 2),
        "blender_version": list(bpy.app.version),
        "origin_location": [round(float(x), 5) for x in eo.location],
        "terminal_2_intact": True,
        "subsurf_capped": subsurf_capped,
        "images_deduplicated_sha256": dedup_removed,
        "images_total": len(bpy.data.images),
        "images_packed": packed_count,
        "images_broken_after": broken_after,
        "unique_meshes": len(unique_meshes),
        "unique_verts": unique_verts,
        "unique_polys": unique_polys,
        "direct_mesh_verts_instanced": inst_verts,
        "direct_mesh_polys_instanced": inst_polys,
        "image_normalize_stats": img_stats,
        "ortho_z18": ortho_meta,
        "runway_details": rwy_stats,
        "material_repairs": mat_stats,
        "vegetation_3d": veg_stats,
        "priority_details": det_stats,
        "seniat_upgrade": seniat_stats,
        "hanagares1_upgrade": h1_stats,
        "hanagares2_upgrade": h2_stats,
        "aircraft_and_gse": ac_gse_stats,
        "hdri_applied": hdri_ok,
        "qa_cameras": cam_names,
    }
    STATS_OUT.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[M4] Métricas guardadas en {STATS_OUT}")
    print(f"[M4] Imágenes rotas tras empaquetado: {len(broken_after)}")


if __name__ == "__main__":
    main()
