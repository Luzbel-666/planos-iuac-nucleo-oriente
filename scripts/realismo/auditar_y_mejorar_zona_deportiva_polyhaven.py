"""
scripts/realismo/auditar_y_mejorar_zona_deportiva_polyhaven.py

Auditoría y mejora fotorrealista 100% idempotente de la Zona Deportiva
(`M3_Area_Deportiva_Integrada`) y sus alrededores (`M3_Estacionamiento_y_Pista_Ovalo`,
`M3_Comedor_Integrado`, galería comercial `M3_Local_*` / `M3_Galeria_Trasera_*`,
FoodKart `M3_FK_*`, pradera `Parcela_Cesped_80x40` / `M3_Grama_Silvestre_*`,
`M3_Cobertizo_Blanco_Norte`, cercas perimetrales, hombrillos de Av. Aeropuerto y
vegetación 3D instanciada) sobre `09_MAESTRO_REALISMO.blend`.

Características clave:
  - Texturas reales Poly Haven 2K JPG (`Diffuse`, `nor_gl`, `Rough`, `AO`),
    `sRGB` en albedo, `Non-Color` en datos, `0` WebP, todas empaquetadas (`pack()`).
  - Micro-biseles (`ShaderNodeBevel`), oclusión ambiental (`ShaderNodeAmbientOcclusion`),
    anti-tiling en espacio mundo con doble escala rotada y suciedad vertical sutil.
  - Preserva 100% el rayado reglamentario de `Mat_Cancha_FIBA_4K`.
  - No modifica `01_Ext_* .. 05_Ext_*` ni `Membrana_Azotea_Rojo_Terracota_PBR`.
  - Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS.

Uso directo o como Módulo 8 en `patch_y_render_qa_overnight.py`.
"""
from __future__ import annotations

import json
import math
import os
import random
import urllib.request
from pathlib import Path
from typing import Any, Callable

from mathutils import Vector

DEFAULT_ASSETS_ROOT = Path(r"G:\Mi unidad\Planos IUAC\escenas\assets\polyhaven_realismo")

ZONA_DEP_PACKS = (
    "concrete_wall_008",
    "gravel_concrete_02",
    "concrete_tiles_02",
    "herringbone_pavement",
    "white_stucco_02",
    "painted_plaster_wall",
    "corrugated_iron_02",
    "metal_plate",
    "wood_planks",
    "sandy_gravel_02",
    "scuffed_cement",
    "garage_floor",
)

# ==============================================================================
# HELPERS MATEMÁTICOS Y DE COMPATIBILIDAD BLENDER 3.6 / 4.5
# ==============================================================================

def _smoothstep(e0: float, e1: float, x: float) -> float:
    if abs(e1 - e0) < 1e-9:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _hash2(ix: int, iy: int) -> float:
    n = math.sin(ix * 127.1 + iy * 311.7) * 43758.5453123
    return n - math.floor(n)


def _vnoise(x: float, y: float) -> float:
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2(ix, iy)
    b = _hash2(ix + 1, iy)
    c = _hash2(ix, iy + 1)
    d = _hash2(ix + 1, iy + 1)
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy


def _fbm(x: float, y: float, octaves: int = 4) -> float:
    val = 0.0
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for _ in range(octaves):
        val += amp * _vnoise(x * freq, y * freq)
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return val / max(1e-6, norm)


def _get_bsdf(nt: Any) -> Any:
    for n in nt.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    n = nt.nodes.new("ShaderNodeBsdfPrincipled")
    n.location = (600, 0)
    return n


def _set_spec(bsdf: Any, val: float) -> None:
    s = bsdf.inputs.get("Specular IOR Level")
    if s is None:
        s = bsdf.inputs.get("Specular")
    if s is not None:
        s.default_value = float(val)


def _mix_rgba(nt: Any, blend_type: str = "MIX", fac: float = 0.5, loc: tuple[float, float] = (0, 0), name: str = "IUAC_DEP_Mix"):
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


def _mix_float(nt: Any, fac: float = 0.5, loc: tuple[float, float] = (0, 0), name: str = "IUAC_DEP_MixF"):
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "FLOAT"
        n.clamp_factor = True
        n.name = name
        n.location = loc
        n.inputs[0].default_value = float(fac)
        return n, n.inputs[0], n.inputs[2], n.inputs[3], n.outputs[0]
    except Exception:
        # Fallback matemático (a*(1-f)+b*f) con MapRange innecesario -> solo Blender >=3.4 tiene ShaderNodeMix
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.name = name
        mr.location = loc
        mr.inputs["Value"].default_value = float(fac)
        return mr, mr.inputs["Value"], mr.inputs["To Min"], mr.inputs["To Max"], mr.outputs["Result"]


def _clear_mat_tree(mat: Any) -> tuple[Any, Any, Any]:
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.name = "IUAC_DEP_Output"
    out.location = (1100, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.name = "IUAC_DEP_BSDF"
    bsdf.location = (760, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return nt, bsdf, out


# ==============================================================================
# GESTIÓN Y CACHÉ DE IMÁGENES POLY HAVEN 2K (0 WEBP, <=2048px, PACKED)
# ==============================================================================

def _ensure_ph_pack_downloaded(asset_id: str, dest_root: Path) -> Path:
    adir = dest_root / asset_id
    adir.mkdir(parents=True, exist_ok=True)
    keymap = {"Diffuse": "diff", "nor_gl": "nor_gl", "Rough": "rough", "AO": "ao"}
    if all((adir / f"{asset_id}_{s}_2k.jpg").is_file() and (adir / f"{asset_id}_{s}_2k.jpg").stat().st_size > 10000 for s in keymap.values()):
        return adir
    req = urllib.request.Request(f"https://api.polyhaven.com/files/{asset_id}", headers={"User-Agent": "Mozilla/5.0"})
    data = json.loads(urllib.request.urlopen(req, timeout=25).read().decode("utf-8"))
    for api_k, suffix in keymap.items():
        out_f = adir / f"{asset_id}_{suffix}_2k.jpg"
        if out_f.is_file() and out_f.stat().st_size > 10000:
            continue
        url = data[api_k]["2k"]["jpg"]["url"]
        r2 = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        blob = urllib.request.urlopen(r2, timeout=45).read()
        tmp = out_f.with_suffix(".jpg.part")
        tmp.write_bytes(blob)
        tmp.replace(out_f)
    return adir


def _load_img(bpy: Any, path: Path, is_color: bool) -> Any:
    """Carga idempotente de imagen <=2K JPG/PNG con colorspace correcto y empaquetada."""
    fname = path.name
    img = bpy.data.images.get(fname)
    if img is None:
        norm_target = os.path.normcase(os.path.abspath(str(path)))
        for cand in bpy.data.images:
            if cand.filepath:
                try:
                    cp = bpy.path.abspath(cand.filepath)
                    if os.path.normcase(os.path.abspath(cp)) == norm_target:
                        img = cand
                        break
                except Exception:
                    pass
    if img is None:
        if not path.is_file():
            raise FileNotFoundError(f"Falta textura Poly Haven requerida: {path}")
        img = bpy.data.images.load(str(path), check_existing=True)
        img.name = fname
    cs = "sRGB" if is_color else "Non-Color"
    if img.colorspace_settings.name != cs:
        img.colorspace_settings.name = cs
    if img.packed_file is None and path.is_file():
        img.pack()
    return img


def _resolve_pack(bpy: Any, assets_root: Path) -> dict[str, dict[str, Any]]:
    """Resuelve los mapas Poly Haven 2K (descargando solo si faltan en disco o en el .blend)."""
    zd_root = assets_root / "zona_deportiva"
    packs: dict[str, dict[str, Any]] = {}

    def _try_load(pack_name: str, diff: Path, nor: Path | None, rough: Path | None, ao: Path | None = None, download_id: str | None = None):
        if download_id and not diff.is_file() and bpy.data.images.get(diff.name) is None:
            _ensure_ph_pack_downloaded(download_id, zd_root)
        d = {
            "diff": _load_img(bpy, diff, True),
            "nor": _load_img(bpy, nor, False) if nor else None,
            "rough": _load_img(bpy, rough, False) if rough else None,
            "ao": _load_img(bpy, ao, False) if ao and (ao.is_file() or bpy.data.images.get(ao.name) is not None) else None,
        }
        packs[pack_name] = d

    # 10 packs nuevos en zona_deportiva/
    for aid in ZONA_DEP_PACKS:
        ad = zd_root / aid
        _try_load(
            aid,
            ad / f"{aid}_diff_2k.jpg",
            ad / f"{aid}_nor_gl_2k.jpg",
            ad / f"{aid}_rough_2k.jpg",
            ad / f"{aid}_ao_2k.jpg",
            download_id=aid,
        )

    # Reutilizar caché existente local o ya empaquetado en el .blend
    _try_load(
        "concrete_pavement_03",
        assets_root / "concrete_pavement_03" / "concrete_pavement_03_diff_2k.jpg",
        assets_root / "concrete_pavement_03" / "concrete_pavement_03_nor_gl_2k.jpg",
        assets_root / "concrete_pavement_03" / "concrete_pavement_03_rough_2k.jpg",
        assets_root / "concrete_pavement_03" / "concrete_pavement_03_ao_2k.jpg",
    )
    _try_load(
        "grass_ground",
        assets_root / "grass_ground" / "grass_ground_diff_2k.jpg",
        assets_root / "grass_ground" / "grass_ground_nor_gl_2k.jpg",
        assets_root / "grass_ground" / "grass_ground_rough_2k.jpg",
        assets_root / "grass_ground" / "grass_ground_ao_2k.jpg",
    )
    _try_load(
        "grass_dirt_grass_path_3",
        assets_root / "marsh_ground" / "grass_dirt_grass_path_3_diff_2k.jpg",
        assets_root / "marsh_ground" / "grass_dirt_grass_path_3_nor_2k.jpg",
        assets_root / "marsh_ground" / "grass_dirt_grass_path_3_rough_2k.jpg",
    )
    _try_load(
        "leaves_brown_mud_leaves_01",
        assets_root / "marsh_ground" / "leaves_brown_mud_leaves_01_diff_2k.jpg",
        assets_root / "marsh_ground" / "leaves_brown_mud_leaves_01_nor_2k.jpg",
        assets_root / "marsh_ground" / "leaves_brown_mud_leaves_01_rough_2k.jpg",
    )
    _try_load(
        "brown_mud_dry",
        assets_root / "earth_ground" / "brown_mud_dry" / "brown_mud_dry_diff_2k.jpg",
        assets_root / "earth_ground" / "brown_mud_dry" / "brown_mud_dry_nor_gl_2k.jpg",
        assets_root / "earth_ground" / "brown_mud_dry" / "brown_mud_dry_rough_2k.jpg",
    )
    _try_load(
        "rocky_trail_02",
        assets_root / "earth_ground" / "rocky_trail_02" / "rocky_trail_02_diff_2k.jpg",
        assets_root / "earth_ground" / "rocky_trail_02" / "rocky_trail_02_nor_gl_2k.jpg",
        assets_root / "earth_ground" / "rocky_trail_02" / "rocky_trail_02_rough_2k.jpg",
    )
    _try_load(
        "gravelly_sand",
        assets_root / "earth_ground" / "gravelly_sand" / "gravelly_sand_diff_2k.jpg",
        assets_root / "earth_ground" / "gravelly_sand" / "gravelly_sand_nor_gl_2k.jpg",
        assets_root / "earth_ground" / "gravelly_sand" / "gravelly_sand_rough_2k.jpg",
    )
    _try_load(
        "asphalt_03",
        assets_root / "asphalt_03" / "asphalt_03_diff_2k.jpg",
        assets_root / "asphalt_03" / "asphalt_03_nor_gl_2k.jpg",
        assets_root / "asphalt_03" / "asphalt_03_rough_2k.jpg",
    )

    # concrete_floor_worn_001 ya está empaquetada dentro del .blend
    cfw_d = bpy.data.images.get("concrete_floor_worn_001_diff_2k.jpg")
    cfw_n = bpy.data.images.get("concrete_floor_worn_001_nor_gl_2k.jpg")
    cfw_r = bpy.data.images.get("concrete_floor_worn_001_rough_2k.jpg")
    if cfw_d and cfw_n and cfw_r:
        cfw_d.colorspace_settings.name = "sRGB"
        cfw_n.colorspace_settings.name = "Non-Color"
        cfw_r.colorspace_settings.name = "Non-Color"
        packs["concrete_floor_worn_001"] = {"diff": cfw_d, "nor": cfw_n, "rough": cfw_r, "ao": None}
    else:
        packs["concrete_floor_worn_001"] = packs["concrete_pavement_03"]

    return packs


# ==============================================================================
# CONSTRUCTORES DE SHADERS PBR 2K (BOX / UV, ANTI-TILING, AO, BEVEL)
# ==============================================================================

def _build_pbr_mat(
    mat: Any,
    pack: dict[str, Any],
    *,
    coord: str = "WORLD",          # "WORLD" | "UV"
    projection: str = "BOX",       # "BOX" | "FLAT"
    scale: tuple[float, float, float] = (0.35, 0.35, 0.35),
    rot_z_deg: float = 0.0,
    tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
    tint_fac: float = 0.85,
    sat: float = 1.0,
    val: float = 1.0,
    metallic: float = 0.0,
    spec: float = 0.5,
    rough_min: float = 0.55,
    rough_max: float = 0.85,
    nor_strength: float = 0.75,
    ao_tex_fac: float = 0.35,
    ao_dist: float = 1.0,
    ao_fac: float = 0.25,
    bevel_rad: float = 0.012,
    dirt_z: float = 0.0,
    dirt_color: tuple[float, float, float] = (0.34, 0.29, 0.23),
    dirt_fac: float = 0.22,
    rain_streaks: float = 0.0,
    anti_tile: bool = False,
    secondary_pack: dict[str, Any] | None = None,
    secondary_fac: float = 0.28,
    joint_grid: dict[str, Any] | None = None,
) -> None:
    nt, bsdf, _ = _clear_mat_tree(mat)
    bsdf.inputs["Metallic"].default_value = float(metallic)
    _set_spec(bsdf, spec)

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1350, 80)
    if coord == "UV":
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-1350, 260)
        base_vec = tc.outputs["UV"]
        proj = "FLAT"
    else:
        base_vec = geom.outputs["Position"]
        proj = projection

    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-1120, 220)
    mp.inputs["Scale"].default_value = scale
    mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot_z_deg))
    nt.links.new(base_vec, mp.inputs["Vector"])

    def _tex_node(img: Any, loc: tuple[float, float], vec_out: Any, p: str = proj):
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = img
        tn.projection = p
        if p == "BOX":
            tn.projection_blend = 0.22
        tn.location = loc
        nt.links.new(vec_out, tn.inputs["Vector"])
        return tn

    t_diff = _tex_node(pack["diff"], (-820, 420), mp.outputs["Vector"])
    t_rough = _tex_node(pack["rough"], (-820, -40), mp.outputs["Vector"]) if pack["rough"] else None
    t_nor = _tex_node(pack["nor"], (-820, -340), mp.outputs["Vector"]) if pack["nor"] else None
    t_ao = _tex_node(pack["ao"], (-820, 180), mp.outputs["Vector"]) if pack["ao"] else None

    diff_out = t_diff.outputs["Color"]
    rough_out = t_rough.outputs["Color"] if t_rough else None
    nor_out = t_nor.outputs["Color"] if t_nor else None
    ao_tex_out = t_ao.outputs["Color"] if t_ao else None

    if anti_tile:
        mp2 = nt.nodes.new("ShaderNodeMapping")
        mp2.location = (-1120, -140)
        mp2.inputs["Scale"].default_value = (scale[0] * 0.43, scale[1] * 0.43, scale[2] * 0.43)
        mp2.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot_z_deg + 37.0))
        nt.links.new(base_vec, mp2.inputs["Vector"])

        pk2 = secondary_pack if secondary_pack is not None else pack
        n_mask = nt.nodes.new("ShaderNodeTexNoise")
        n_mask.location = (-1120, -480)
        n_mask.inputs["Scale"].default_value = 0.09
        n_mask.inputs["Detail"].default_value = 4.0
        n_mask.inputs["Roughness"].default_value = 0.58
        nt.links.new(geom.outputs["Position"], n_mask.inputs["Vector"])

        mr_m = nt.nodes.new("ShaderNodeMapRange")
        mr_m.location = (-900, -540)
        mr_m.clamp = True
        mr_m.inputs["From Min"].default_value = 0.34
        mr_m.inputs["From Max"].default_value = 0.66
        mr_m.inputs["To Min"].default_value = 0.0
        mr_m.inputs["To Max"].default_value = float(secondary_fac if secondary_pack is not None else 0.48)
        nt.links.new(n_mask.outputs["Fac"], mr_m.inputs["Value"])

        t_d2 = _tex_node(pk2["diff"], (-560, 520), mp2.outputs["Vector"])
        _, f_d, a_d, b_d, out_d = _mix_rgba(nt, "MIX", 0.35, (-300, 420), "IUAC_DEP_AT_Diff")
        nt.links.new(mr_m.outputs["Result"], f_d)
        nt.links.new(diff_out, a_d)
        nt.links.new(t_d2.outputs["Color"], b_d)
        diff_out = out_d

        if pk2["rough"] and rough_out is not None:
            t_r2 = _tex_node(pk2["rough"], (-560, -120), mp2.outputs["Vector"])
            _, f_r, a_r, b_r, out_r = _mix_rgba(nt, "MIX", 0.35, (-300, -40), "IUAC_DEP_AT_Rough")
            nt.links.new(mr_m.outputs["Result"], f_r)
            nt.links.new(rough_out, a_r)
            nt.links.new(t_r2.outputs["Color"], b_r)
            rough_out = out_r

        if pk2["nor"] and nor_out is not None:
            t_n2 = _tex_node(pk2["nor"], (-560, -400), mp2.outputs["Vector"])
            _, f_n, a_n, b_n, out_n = _mix_rgba(nt, "MIX", 0.35, (-300, -340), "IUAC_DEP_AT_Nor")
            nt.links.new(mr_m.outputs["Result"], f_n)
            nt.links.new(nor_out, a_n)
            nt.links.new(t_n2.outputs["Color"], b_n)
            nor_out = out_n

    # AO propio de la textura
    if ao_tex_out is not None and ao_tex_fac > 0.0:
        _, _, a_ao, b_ao, out_ao = _mix_rgba(nt, "MULTIPLY", ao_tex_fac, (-100, 320), "IUAC_DEP_TexAO")
        nt.links.new(diff_out, a_ao)
        nt.links.new(ao_tex_out, b_ao)
        diff_out = out_ao

    # HSV + tinte arquitectónico
    if abs(sat - 1.0) > 1e-3 or abs(val - 1.0) > 1e-3:
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.name = "IUAC_DEP_HSV"
        hsv.location = (60, 320)
        hsv.inputs["Saturation"].default_value = float(sat)
        hsv.inputs["Value"].default_value = float(val)
        nt.links.new(diff_out, hsv.inputs["Color"])
        diff_out = hsv.outputs["Color"]

    if tint_fac > 0.0 and any(abs(c - 1.0) > 1e-3 for c in tint):
        _, _, a_t, b_t, out_t = _mix_rgba(nt, "MULTIPLY", tint_fac, (200, 320), "IUAC_DEP_Tint")
        b_t.default_value = (tint[0], tint[1], tint[2], 1.0)
        nt.links.new(diff_out, a_t)
        diff_out = out_t

    # Escurrimientos verticales sutiles de lluvia (solo fachadas exteriores)
    if rain_streaks > 0.0:
        mp_st = nt.nodes.new("ShaderNodeMapping")
        mp_st.location = (-360, 660)
        mp_st.inputs["Scale"].default_value = (1.35, 1.35, 0.14)
        nt.links.new(geom.outputs["Position"], mp_st.inputs["Vector"])
        ns_st = nt.nodes.new("ShaderNodeTexNoise")
        ns_st.location = (-160, 660)
        ns_st.inputs["Scale"].default_value = 0.85
        ns_st.inputs["Detail"].default_value = 5.0
        ns_st.inputs["Roughness"].default_value = 0.65
        nt.links.new(mp_st.outputs["Vector"], ns_st.inputs["Vector"])
        mr_st = nt.nodes.new("ShaderNodeMapRange")
        mr_st.location = (20, 660)
        mr_st.clamp = True
        mr_st.inputs["From Min"].default_value = 0.50
        mr_st.inputs["From Max"].default_value = 0.78
        mr_st.inputs["To Min"].default_value = 0.0
        mr_st.inputs["To Max"].default_value = float(rain_streaks)
        nt.links.new(ns_st.outputs["Fac"], mr_st.inputs["Value"])
        _, f_st, a_st, b_st, out_st = _mix_rgba(nt, "MULTIPLY", rain_streaks, (240, 560), "IUAC_DEP_Rain")
        b_st.default_value = (0.48, 0.46, 0.42, 1.0)
        nt.links.new(mr_st.outputs["Result"], f_st)
        nt.links.new(diff_out, a_st)
        diff_out = out_st

    # Juntas de dilatación limpias (p. ej. losas de hormigón ~4.2x4.2 m en estacionamiento)
    bump_from_joint = None
    if joint_grid is not None:
        mp_j = nt.nodes.new("ShaderNodeMapping")
        mp_j.location = (-560, 760)
        mp_j.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(joint_grid.get("rot_deg", 12.8)))
        nt.links.new(geom.outputs["Position"], mp_j.inputs["Vector"])

        br = nt.nodes.new("ShaderNodeTexBrick")
        br.name = "IUAC_DEP_SlabJoints"
        br.location = (-340, 760)
        br.offset = 0.0
        br.inputs["Scale"].default_value = float(joint_grid.get("scale", 1.0 / 4.2))
        br.inputs["Mortar Size"].default_value = float(joint_grid.get("mortar", 0.008))
        br.inputs["Mortar Smooth"].default_value = 0.25
        br.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
        br.inputs["Color2"].default_value = (0.955, 0.945, 0.925, 1.0)
        br.inputs["Mortar"].default_value = (0.38, 0.36, 0.33, 1.0)
        br.inputs["Brick Width"].default_value = float(joint_grid.get("w", 1.0))
        br.inputs["Row Height"].default_value = float(joint_grid.get("h", 1.0))
        nt.links.new(mp_j.outputs["Vector"], br.inputs["Vector"])

        _, _, a_j, b_j, out_j = _mix_rgba(nt, "MULTIPLY", 0.85, (340, 480), "IUAC_DEP_JointMul")
        nt.links.new(diff_out, a_j)
        nt.links.new(br.outputs["Color"], b_j)
        diff_out = out_j

        # Bump suave hacia abajo en las ranuras de dilatación
        inv_j = nt.nodes.new("ShaderNodeMath")
        inv_j.operation = "SUBTRACT"
        inv_j.location = (-100, 820)
        inv_j.inputs[0].default_value = 1.0
        nt.links.new(br.outputs["Fac"], inv_j.inputs[1])
        bump_from_joint = inv_j.outputs["Value"]

    # Desgaste/polvo sutil cerca del suelo por Z
    if dirt_z > 0.0:
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep.location = (80, 120)
        nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])
        mr_z = nt.nodes.new("ShaderNodeMapRange")
        mr_z.location = (240, 120)
        mr_z.clamp = True
        mr_z.inputs["From Min"].default_value = 0.08
        mr_z.inputs["From Max"].default_value = float(dirt_z)
        mr_z.inputs["To Min"].default_value = float(dirt_fac)
        mr_z.inputs["To Max"].default_value = 0.0
        nt.links.new(sep.outputs["Z"], mr_z.inputs["Value"])
        _, f_dz, a_dz, b_dz, out_dz = _mix_rgba(nt, "MIX", dirt_fac, (390, 260), "IUAC_DEP_DirtZ")
        b_dz.default_value = (dirt_color[0], dirt_color[1], dirt_color[2], 1.0)
        nt.links.new(mr_z.outputs["Result"], f_dz)
        nt.links.new(diff_out, a_dz)
        diff_out = out_dz

    # Ambient Occlusion de geometría
    if ao_fac > 0.0:
        ao_n = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao_n.name = "IUAC_DEP_AO"
        ao_n.samples = 4
        ao_n.inputs["Distance"].default_value = float(ao_dist)
        ao_n.location = (360, 420)
        _, _, a_ao2, b_ao2, out_ao2 = _mix_rgba(nt, "MULTIPLY", ao_fac, (540, 320), "IUAC_DEP_AOMul")
        nt.links.new(diff_out, a_ao2)
        nt.links.new(ao_n.outputs["AO"], b_ao2)
        diff_out = out_ao2

    nt.links.new(diff_out, bsdf.inputs["Base Color"])

    # Roughness mapeado estrictamente
    if rough_out is not None:
        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.name = "IUAC_DEP_RoughMap"
        mr_r.location = (420, -40)
        mr_r.clamp = True
        mr_r.inputs["From Min"].default_value = 0.0
        mr_r.inputs["From Max"].default_value = 1.0
        mr_r.inputs["To Min"].default_value = float(rough_min)
        mr_r.inputs["To Max"].default_value = float(rough_max)
        nt.links.new(rough_out, mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.5 * (rough_min + rough_max)

    # Normal -> Bump(junta opcional) -> Bevel -> BSDF
    cur_nor = None
    if nor_out is not None and nor_strength > 0.0:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.name = "IUAC_DEP_NormalMap"
        nm.location = (220, -320)
        nm.inputs["Strength"].default_value = float(nor_strength)
        nt.links.new(nor_out, nm.inputs["Color"])
        cur_nor = nm.outputs["Normal"]

    if bump_from_joint is not None:
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.name = "IUAC_DEP_JointBump"
        bmp.location = (400, -300)
        bmp.inputs["Strength"].default_value = 0.42
        bmp.inputs["Distance"].default_value = 0.012
        nt.links.new(bump_from_joint, bmp.inputs["Height"])
        if cur_nor is not None:
            nt.links.new(cur_nor, bmp.inputs["Normal"])
        cur_nor = bmp.outputs["Normal"]

    if bevel_rad > 0.0:
        bv = nt.nodes.new("ShaderNodeBevel")
        bv.name = "IUAC_DEP_Bevel"
        bv.samples = 4
        bv.inputs["Radius"].default_value = float(bevel_rad)
        bv.location = (560, -280)
        if cur_nor is not None:
            nt.links.new(cur_nor, bv.inputs["Normal"])
        cur_nor = bv.outputs["Normal"]

    if cur_nor is not None:
        nt.links.new(cur_nor, bsdf.inputs["Normal"])


def _build_flat_accent_mat(
    mat: Any,
    color: tuple[float, float, float],
    rough_min: float,
    rough_max: float,
    metallic: float,
    bevel_rad: float,
    metal_pack: dict[str, Any] | None = None,
    nor_strength: float = 0.14,
    ao_dist: float = 0.45,
    ao_fac: float = 0.25,
    spec: float = 0.5,
) -> None:
    nt, bsdf, _ = _clear_mat_tree(mat)
    bsdf.inputs["Metallic"].default_value = float(metallic)
    _set_spec(bsdf, spec)

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-780, 0)
    ao_n = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao_n.name = "IUAC_DEP_AO"
    ao_n.samples = 4
    ao_n.inputs["Distance"].default_value = float(ao_dist)
    ao_n.location = (100, 260)

    _, _, a_c, b_c, out_c = _mix_rgba(nt, "MULTIPLY", ao_fac, (360, 220), "IUAC_DEP_AOMul")
    a_c.default_value = (color[0], color[1], color[2], 1.0)
    nt.links.new(ao_n.outputs["AO"], b_c)
    nt.links.new(out_c, bsdf.inputs["Base Color"])

    cur_nor = None
    if metal_pack is not None:
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-560, -80)
        mp.inputs["Scale"].default_value = (0.9, 0.9, 0.9)
        nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])
        tr = nt.nodes.new("ShaderNodeTexImage")
        tr.image = metal_pack["rough"]
        tr.projection = "BOX"
        tr.projection_blend = 0.2
        tr.location = (-320, -40)
        nt.links.new(mp.outputs["Vector"], tr.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (120, -40)
        mr.clamp = True
        mr.inputs["To Min"].default_value = float(rough_min)
        mr.inputs["To Max"].default_value = float(rough_max)
        nt.links.new(tr.outputs["Color"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = metal_pack["nor"]
        tn.projection = "BOX"
        tn.projection_blend = 0.2
        tn.location = (-320, -320)
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (120, -300)
        nm.inputs["Strength"].default_value = float(nor_strength)
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        cur_nor = nm.outputs["Normal"]
    else:
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.location = (-320, -120)
        ns.inputs["Scale"].default_value = 38.0
        ns.inputs["Detail"].default_value = 6.0
        ns.inputs["Roughness"].default_value = 0.65
        nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (120, -40)
        mr.clamp = True
        mr.inputs["To Min"].default_value = float(rough_min)
        mr.inputs["To Max"].default_value = float(rough_max)
        nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.location = (120, -300)
        bmp.inputs["Strength"].default_value = float(nor_strength)
        bmp.inputs["Distance"].default_value = 0.002
        nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
        cur_nor = bmp.outputs["Normal"]

    bv = nt.nodes.new("ShaderNodeBevel")
    bv.name = "IUAC_DEP_Bevel"
    bv.samples = 4
    bv.inputs["Radius"].default_value = float(bevel_rad)
    bv.location = (440, -240)
    nt.links.new(cur_nor, bv.inputs["Normal"])
    nt.links.new(bv.outputs["Normal"], bsdf.inputs["Normal"])


def _build_prairie_3layer_mat(mat: Any, packs: dict[str, dict[str, Any]]) -> None:
    """Pradera tropical realista de 3 capas (pasto seco/oliva + tierra seca + arena/grava), 0 tiling."""
    nt, bsdf, _ = _clear_mat_tree(mat)
    bsdf.inputs["Metallic"].default_value = 0.0
    _set_spec(bsdf, 0.28)

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1650, 0)

    def _dual_sample(pk: dict[str, Any], s_a: float, s_b: float, rot_b: float, y_off: float, tag: str):
        ma = nt.nodes.new("ShaderNodeMapping")
        ma.location = (-1350, y_off + 90)
        ma.inputs["Scale"].default_value = (s_a, s_a, s_a)
        nt.links.new(geom.outputs["Position"], ma.inputs["Vector"])

        mb = nt.nodes.new("ShaderNodeMapping")
        mb.location = (-1350, y_off - 120)
        mb.inputs["Scale"].default_value = (s_b, s_b, s_b)
        mb.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot_b))
        nt.links.new(geom.outputs["Position"], mb.inputs["Vector"])

        nm_t = nt.nodes.new("ShaderNodeTexNoise")
        nm_t.location = (-1140, y_off - 240)
        nm_t.inputs["Scale"].default_value = 0.14
        nm_t.inputs["Detail"].default_value = 3.0
        nt.links.new(geom.outputs["Position"], nm_t.inputs["Vector"])

        da = nt.nodes.new("ShaderNodeTexImage")
        da.image = pk["diff"]
        da.projection = "FLAT"
        da.location = (-980, y_off + 120)
        nt.links.new(ma.outputs["Vector"], da.inputs["Vector"])

        db = nt.nodes.new("ShaderNodeTexImage")
        db.image = pk["diff"]
        db.projection = "FLAT"
        db.location = (-980, y_off - 60)
        nt.links.new(mb.outputs["Vector"], db.inputs["Vector"])

        _, fm_d, ad, bd, out_d = _mix_rgba(nt, "MIX", 0.5, (-680, y_off + 90), f"IUAC_DEP_{tag}_D")
        nt.links.new(nm_t.outputs["Fac"], fm_d)
        nt.links.new(da.outputs["Color"], ad)
        nt.links.new(db.outputs["Color"], bd)

        ra = nt.nodes.new("ShaderNodeTexImage")
        ra.image = pk["rough"]
        ra.location = (-980, y_off - 240)
        nt.links.new(ma.outputs["Vector"], ra.inputs["Vector"])
        rb = nt.nodes.new("ShaderNodeTexImage")
        rb.image = pk["rough"]
        rb.location = (-980, y_off - 400)
        nt.links.new(mb.outputs["Vector"], rb.inputs["Vector"])
        _, fm_r, ar, br, out_r = _mix_rgba(nt, "MIX", 0.5, (-680, y_off - 220), f"IUAC_DEP_{tag}_R")
        nt.links.new(nm_t.outputs["Fac"], fm_r)
        nt.links.new(ra.outputs["Color"], ar)
        nt.links.new(rb.outputs["Color"], br)

        na = nt.nodes.new("ShaderNodeTexImage")
        na.image = pk["nor"]
        na.location = (-980, y_off - 560)
        nt.links.new(ma.outputs["Vector"], na.inputs["Vector"])
        nb = nt.nodes.new("ShaderNodeTexImage")
        nb.image = pk["nor"]
        nb.location = (-980, y_off - 720)
        nt.links.new(mb.outputs["Vector"], nb.inputs["Vector"])
        _, fm_n, an, bn, out_n = _mix_rgba(nt, "MIX", 0.5, (-680, y_off - 420), f"IUAC_DEP_{tag}_N")
        nt.links.new(nm_t.outputs["Fac"], fm_n)
        nt.links.new(na.outputs["Color"], an)
        nt.links.new(nb.outputs["Color"], bn)

        return out_d, out_r, out_n

    # Capa 1: pasto tropical seco/oliva (grass_ground + grass_dirt_grass_path_3)
    g1_d, g1_r, g1_n = _dual_sample(packs["grass_ground"], 0.24, 0.095, 37.0, 900.0, "G1")
    g2_d, g2_r, g2_n = _dual_sample(packs["grass_dirt_grass_path_3"], 0.22, 0.088, 61.0, 100.0, "G2")

    n_gmix = nt.nodes.new("ShaderNodeTexNoise")
    n_gmix.location = (-560, 1100)
    n_gmix.inputs["Scale"].default_value = 0.065
    n_gmix.inputs["Detail"].default_value = 5.0
    n_gmix.inputs["Roughness"].default_value = 0.62
    nt.links.new(geom.outputs["Position"], n_gmix.inputs["Vector"])
    mr_g = nt.nodes.new("ShaderNodeMapRange")
    mr_g.location = (-360, 1100)
    mr_g.clamp = True
    mr_g.inputs["From Min"].default_value = 0.30
    mr_g.inputs["From Max"].default_value = 0.72
    nt.links.new(n_gmix.outputs["Fac"], mr_g.inputs["Value"])

    _, fg_d, ag_d, bg_d, c1_d_raw = _mix_rgba(nt, "MIX", 0.45, (-340, 820), "IUAC_DEP_L1_D")
    nt.links.new(mr_g.outputs["Result"], fg_d)
    nt.links.new(g1_d, ag_d)
    nt.links.new(g2_d, bg_d)
    # Tono verde-oliva soleado/seco costero (NO verde pantano oscuro!)
    hsv_g = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_g.location = (-140, 820)
    hsv_g.inputs["Hue"].default_value = 0.49
    hsv_g.inputs["Saturation"].default_value = 0.88
    hsv_g.inputs["Value"].default_value = 0.92
    nt.links.new(c1_d_raw, hsv_g.inputs["Color"])
    _, _, at_g, bt_g, c1_d = _mix_rgba(nt, "MULTIPLY", 0.38, (40, 820), "IUAC_DEP_L1_Tint")
    bt_g.default_value = (0.76, 0.78, 0.56, 1.0)
    nt.links.new(hsv_g.outputs["Color"], at_g)

    _, fg_r, ag_r, bg_r, c1_r = _mix_rgba(nt, "MIX", 0.45, (-340, 620), "IUAC_DEP_L1_R")
    nt.links.new(mr_g.outputs["Result"], fg_r)
    nt.links.new(g1_r, ag_r)
    nt.links.new(g2_r, bg_r)

    _, fg_n, ag_n, bg_n, c1_n = _mix_rgba(nt, "MIX", 0.45, (-340, 460), "IUAC_DEP_L1_N")
    nt.links.new(mr_g.outputs["Result"], fg_n)
    nt.links.new(g1_n, ag_n)
    nt.links.new(g2_n, bg_n)

    # Capa 2: tierra marrón seca compactada (brown_mud_dry)
    c2_d_raw, c2_r, c2_n = _dual_sample(packs["brown_mud_dry"], 0.21, 0.085, 43.0, -700.0, "L2")
    _, _, a_l2t, b_l2t, c2_d = _mix_rgba(nt, "MULTIPLY", 0.42, (-340, -680), "IUAC_DEP_L2_Tint")
    b_l2t.default_value = (0.82, 0.74, 0.62, 1.0)
    nt.links.new(c2_d_raw, a_l2t)

    # Capa 3: claros arenosos/grava seca (sandy_gravel_02)
    c3_d_raw, c3_r, c3_n = _dual_sample(packs["sandy_gravel_02"], 0.26, 0.11, 29.0, -1500.0, "L3")
    _, _, a_l3t, b_l3t, c3_d = _mix_rgba(nt, "MULTIPLY", 0.35, (-340, -1480), "IUAC_DEP_L3_Tint")
    b_l3t.default_value = (0.86, 0.80, 0.68, 1.0)
    nt.links.new(c3_d_raw, a_l3t)

    # Máscara macro + media + fina para transición tierra (~32%) y claros arenosos (~20%)
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.location = (-360, -100)
    n_mac.inputs["Scale"].default_value = 0.032  # ~31 m macro patches
    n_mac.inputs["Detail"].default_value = 5.0
    n_mac.inputs["Roughness"].default_value = 0.60
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    n_med = nt.nodes.new("ShaderNodeTexNoise")
    n_med.location = (-360, -300)
    n_med.inputs["Scale"].default_value = 0.125  # ~8 m
    n_med.inputs["Detail"].default_value = 6.0
    n_med.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_med.inputs["Vector"])

    _, _, am_n, bm_n, m_blend = _mix_float(nt, 0.38, (-120, -160), "IUAC_DEP_MacroMed")
    nt.links.new(n_mac.outputs["Fac"], am_n)
    nt.links.new(n_med.outputs["Fac"], bm_n)

    mr_soil = nt.nodes.new("ShaderNodeMapRange")
    mr_soil.location = (60, -120)
    mr_soil.clamp = True
    mr_soil.inputs["From Min"].default_value = 0.44
    mr_soil.inputs["From Max"].default_value = 0.66
    nt.links.new(m_blend, mr_soil.inputs["Value"])

    n_sand = nt.nodes.new("ShaderNodeTexNoise")
    n_sand.location = (-140, -360)
    n_sand.inputs["Scale"].default_value = 0.075
    n_sand.inputs["Detail"].default_value = 4.0
    nt.links.new(geom.outputs["Position"], n_sand.inputs["Vector"])

    mr_sand = nt.nodes.new("ShaderNodeMapRange")
    mr_sand.location = (60, -360)
    mr_sand.clamp = True
    mr_sand.inputs["From Min"].default_value = 0.56
    mr_sand.inputs["From Max"].default_value = 0.78
    mr_sand.inputs["To Min"].default_value = 0.0
    mr_sand.inputs["To Max"].default_value = 0.82
    nt.links.new(n_sand.outputs["Fac"], mr_sand.inputs["Value"])

    # Mezcla 1->2->3 para Diffuse, Roughness y Normal
    def _mix_3(a, b, c, y, tag):
        _, f1, i1, i2, o1 = _mix_rgba(nt, "MIX", 0.5, (280, y), f"IUAC_DEP_{tag}_12")
        nt.links.new(mr_soil.outputs["Result"], f1)
        nt.links.new(a, i1)
        nt.links.new(b, i2)
        _, f2, j1, j2, o2 = _mix_rgba(nt, "MIX", 0.5, (460, y), f"IUAC_DEP_{tag}_123")
        nt.links.new(mr_sand.outputs["Result"], f2)
        nt.links.new(o1, j1)
        nt.links.new(c, j2)
        return o2

    d_final = _mix_3(c1_d, c2_d, c3_d, 260.0, "F_D")
    r_final = _mix_3(c1_r, c2_r, c3_r, -60.0, "F_R")
    n_final = _mix_3(c1_n, c2_n, c3_n, -340.0, "F_N")

    # AO suave de contacto contra muros, bordillos y gradas
    ao_n = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao_n.name = "IUAC_DEP_AO"
    ao_n.samples = 4
    ao_n.inputs["Distance"].default_value = 1.2
    ao_n.location = (440, 460)
    _, _, a_ao, b_ao, out_ao = _mix_rgba(nt, "MULTIPLY", 0.22, (600, 260), "IUAC_DEP_AOMul")
    nt.links.new(d_final, a_ao)
    nt.links.new(ao_n.outputs["AO"], b_ao)
    nt.links.new(out_ao, bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.location = (600, -40)
    mr_r.clamp = True
    mr_r.inputs["To Min"].default_value = 0.78
    mr_r.inputs["To Max"].default_value = 0.96
    nt.links.new(r_final, mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.location = (600, -320)
    nm.inputs["Strength"].default_value = 0.95
    nt.links.new(n_final, nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])


def _enhance_cancha_fiba_nondestructive(mat: Any, asphalt_pack: dict[str, Any]) -> None:
    """Conserva 100% cancha_fiba_color/roughness/bump y añade AO + micro-grano acrílico."""
    if not mat or not mat.use_nodes:
        return
    nt = mat.node_tree
    bsdf = _get_bsdf(nt)

    # Restaurar enlaces base si ya existían nodos IUAC_DEP_ (idempotencia)
    old_ao = nt.nodes.get("IUAC_DEP_FIBA_AOMul")
    if old_ao is not None:
        in_sock = old_ao.inputs[6] if old_ao.type == "MIX" else old_ao.inputs["Color1"]
        if in_sock.is_linked:
            nt.links.new(in_sock.links[0].from_socket, bsdf.inputs["Base Color"])
    old_rm = nt.nodes.get("IUAC_DEP_FIBA_RoughMix")
    if old_rm is not None:
        in_r = old_rm.inputs[0] if old_rm.type == "MATH" else (old_rm.inputs[2] if old_rm.type == "MIX" else old_rm.inputs[0])
        if in_r.is_linked:
            nt.links.new(in_r.links[0].from_socket, bsdf.inputs["Roughness"])
    old_nm = nt.nodes.get("IUAC_DEP_FIBA_MicroBmp")
    if old_nm is not None and old_nm.inputs["Normal"].is_linked:
        nt.links.new(old_nm.inputs["Normal"].links[0].from_socket, bsdf.inputs["Normal"])
    for n in list(nt.nodes):
        if n.name.startswith("IUAC_DEP_"):
            nt.nodes.remove(n)

    # 1. AO en Base Color (14%)
    if bsdf.inputs["Base Color"].is_linked:
        src_bc = bsdf.inputs["Base Color"].links[0].from_socket
        ao_n = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao_n.name = "IUAC_DEP_FIBA_AO"
        ao_n.samples = 4
        ao_n.inputs["Distance"].default_value = 0.85
        ao_n.location = (bsdf.location.x - 360, bsdf.location.y + 260)
        _, _, a_c, b_c, out_c = _mix_rgba(nt, "MULTIPLY", 0.14, (bsdf.location.x - 180, bsdf.location.y + 200), "IUAC_DEP_FIBA_AOMul")
        nt.links.new(src_bc, a_c)
        nt.links.new(ao_n.outputs["AO"], b_c)
        nt.links.new(out_c, bsdf.inputs["Base Color"])

    # 2. Micro-variación rugosidad ±0.04
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "IUAC_DEP_FIBA_Geom"
    geom.location = (bsdf.location.x - 760, bsdf.location.y - 260)
    if bsdf.inputs["Roughness"].is_linked:
        src_r = bsdf.inputs["Roughness"].links[0].from_socket
        ns_r = nt.nodes.new("ShaderNodeTexNoise")
        ns_r.name = "IUAC_DEP_FIBA_RNoise"
        ns_r.location = (bsdf.location.x - 520, bsdf.location.y - 80)
        ns_r.inputs["Scale"].default_value = 0.65
        ns_r.inputs["Detail"].default_value = 4.0
        nt.links.new(geom.outputs["Position"], ns_r.inputs["Vector"])
        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.name = "IUAC_DEP_FIBA_RRange"
        mr_r.location = (bsdf.location.x - 340, bsdf.location.y - 80)
        mr_r.inputs["To Min"].default_value = -0.04
        mr_r.inputs["To Max"].default_value = 0.04
        nt.links.new(ns_r.outputs["Fac"], mr_r.inputs["Value"])
        m_add = nt.nodes.new("ShaderNodeMath")
        m_add.name = "IUAC_DEP_FIBA_RoughMix"
        m_add.operation = "ADD"
        m_add.use_clamp = True
        m_add.location = (bsdf.location.x - 160, bsdf.location.y - 80)
        nt.links.new(src_r, m_add.inputs[0])
        nt.links.new(mr_r.outputs["Result"], m_add.inputs[1])
        # Guardar compatibilidad para restore en próxima pasada: reconectar directamente sin destruir src_r
        nt.links.new(m_add.outputs["Value"], bsdf.inputs["Roughness"])

    # 3. Micro-grano acrílico muy sutil (asphalt_03_nor_gl_2k)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.name = "IUAC_DEP_FIBA_Map"
    mp.location = (bsdf.location.x - 600, bsdf.location.y - 340)
    mp.inputs["Scale"].default_value = (2.2, 2.2, 2.2)
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.name = "IUAC_DEP_FIBA_MicroImg"
    tn.image = asphalt_pack["nor"]
    tn.projection = "FLAT"
    tn.location = (bsdf.location.x - 420, bsdf.location.y - 360)
    nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])

    # Convertir micro-grano en Normal Map suave mezclado al 10%
    if bsdf.inputs["Normal"].is_linked:
        src_n = bsdf.inputs["Normal"].links[0].from_socket
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.name = "IUAC_DEP_FIBA_MicroNor"
        nm.location = (bsdf.location.x - 240, bsdf.location.y - 380)
        nm.inputs["Strength"].default_value = 0.10
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        # Usar Bump encadenado con src_n? Mejor mezclar vectores de normal o encadenar Bump sobre el output de normal
        # Para preservar limpia la cadena en 3.6/4.5, usamos Bump muy fino usando canal rojo de asphalt_03_nor_gl
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.name = "IUAC_DEP_FIBA_MicroBmp"
        bmp.location = (bsdf.location.x - 140, bsdf.location.y - 260)
        bmp.inputs["Strength"].default_value = 0.10
        bmp.inputs["Distance"].default_value = 0.002
        nt.links.new(tn.outputs["Color"], bmp.inputs["Height"])
        nt.links.new(src_n, bmp.inputs["Normal"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])


def _build_water_mat(mat: Any) -> None:
    nt, bsdf, _ = _clear_mat_tree(mat)
    bsdf.inputs["Base Color"].default_value = (0.018, 0.058, 0.065, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.04
    bsdf.inputs["Metallic"].default_value = 0.0
    if "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = 1.333
    _set_spec(bsdf, 0.65)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-600, -180)
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.location = (-360, -100)
    n1.inputs["Scale"].default_value = 2.8
    n1.inputs["Detail"].default_value = 4.0
    nt.links.new(geom.outputs["Position"], n1.inputs["Vector"])
    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.location = (-360, -300)
    n2.inputs["Scale"].default_value = 11.0
    n2.inputs["Detail"].default_value = 3.0
    nt.links.new(geom.outputs["Position"], n2.inputs["Vector"])
    _, _, a_w, b_w, o_w = _mix_float(nt, 0.35, (-120, -200), "IUAC_DEP_WaterMix")
    nt.links.new(n1.outputs["Fac"], a_w)
    nt.links.new(n2.outputs["Fac"], b_w)
    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (180, -200)
    bmp.inputs["Strength"].default_value = 0.05
    bmp.inputs["Distance"].default_value = 0.015
    nt.links.new(o_w, bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])


# ==============================================================================
# CORRECCIONES GEOMÉTRICAS Y VEGETACIÓN 3D (0 RAM EXTRA)
# ==============================================================================

def _ensure_gn_io(ng: Any, name: str, socket_type: str, in_out: str) -> None:
    if hasattr(ng, "interface"):
        for it in ng.interface.items_tree:
            if it.item_type == "SOCKET" and it.in_out == in_out and it.name == name:
                return
        ng.interface.new_socket(name=name, in_out=in_out, socket_type=socket_type)
    else:
        col = ng.inputs if in_out == "INPUT" else ng.outputs
        if name not in col:
            col.new(socket_type, name)


def _make_gn_instance_tree(bpy: Any, col_tpl_name: str, ng_name: str) -> Any:
    old = bpy.data.node_groups.get(ng_name)
    if old is not None:
        bpy.data.node_groups.remove(old)
    ng = bpy.data.node_groups.new(ng_name, "GeometryNodeTree")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "INPUT")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "OUTPUT")

    n_in = ng.nodes.new("NodeGroupInput")
    n_in.location = (-520, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (420, 0)

    n_ci = ng.nodes.new("GeometryNodeCollectionInfo")
    n_ci.location = (-320, -220)
    n_ci.inputs["Collection"].default_value = bpy.data.collections[col_tpl_name]
    n_ci.inputs["Separate Children"].default_value = True
    n_ci.inputs["Reset Children"].default_value = True

    n_rot = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_rot.data_type = "FLOAT_VECTOR"
    n_rot.inputs["Name"].default_value = "inst_rot"
    n_rot.location = (-320, 120)

    n_scl = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_scl.data_type = "FLOAT_VECTOR"
    n_scl.inputs["Name"].default_value = "inst_scale"
    n_scl.location = (-320, 260)

    n_idx = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_idx.data_type = "INT"
    n_idx.inputs["Name"].default_value = "inst_idx"
    n_idx.location = (-320, -20)

    n_iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_iop.location = (80, 0)
    n_iop.inputs["Pick Instance"].default_value = True
    ng.links.new(n_in.outputs["Geometry"], n_iop.inputs["Points"])
    ng.links.new(n_ci.outputs["Instances"], n_iop.inputs["Instance"])
    ng.links.new(n_idx.outputs["Attribute"], n_iop.inputs["Instance Index"])
    ng.links.new(n_rot.outputs["Attribute"], n_iop.inputs["Rotation"])
    ng.links.new(n_scl.outputs["Attribute"], n_iop.inputs["Scale"])
    ng.links.new(n_iop.outputs["Instances"], n_out.inputs["Geometry"])
    return ng


def _build_pc(bpy: Any, col: Any, name: str, pts: list[tuple[float, float, float, float, float, float, int]], ng: Any) -> Any:
    me = bpy.data.meshes.new(name + "_Mesh")
    me.from_pydata([(p[0], p[1], p[2]) for p in pts], [], [])
    a_rot = me.attributes.new("inst_rot", "FLOAT_VECTOR", "POINT")
    a_rot.data.foreach_set("vector", [v for p in pts for v in (0.0, 0.0, p[3])])
    a_scl = me.attributes.new("inst_scale", "FLOAT_VECTOR", "POINT")
    a_scl.data.foreach_set("vector", [v for p in pts for v in (p[4], p[4], p[5])])
    a_idx = me.attributes.new("inst_idx", "INT", "POINT")
    a_idx.data.foreach_set("value", [int(p[6]) for p in pts])
    me.update()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    md = o.modifiers.new("GN_DepVeg3D", "NODES")
    md.node_group = ng
    md.show_viewport = False
    md.show_render = True
    return o


def _filter_pointcloud_mesh(bpy: Any, obj: Any, keep_fn: Callable[[Vector], bool]) -> int:
    """Filtra vértices de una nube GN conservando TODOS los atributos POINT."""
    if obj is None or obj.type != "MESH" or obj.data is None:
        return 0
    me = obj.data
    n = len(me.vertices)
    if n == 0 or len(me.polygons) > 0:
        return 0
    mw = obj.matrix_world
    keep_idx = [i for i, v in enumerate(me.vertices) if keep_fn(mw @ v.co)]
    removed = n - len(keep_idx)
    if removed == 0:
        return 0

    coords = [tuple(me.vertices[i].co) for i in keep_idx]
    saved_attrs: list[tuple[str, str, list[Any]]] = []
    skip_names = {"position", ".select_vert", ".corner_vert", ".corner_edge", ".edge_verts"}
    for attr in me.attributes:
        if attr.domain != "POINT" or attr.name in skip_names:
            continue
        dt = attr.data_type
        if dt == "FLOAT":
            vals = [attr.data[i].value for i in keep_idx]
        elif dt == "INT":
            vals = [attr.data[i].value for i in keep_idx]
        elif dt == "BOOLEAN":
            vals = [bool(attr.data[i].value) for i in keep_idx]
        elif dt == "FLOAT_VECTOR":
            vals = [v for i in keep_idx for v in tuple(attr.data[i].vector)]
        else:
            continue
        saved_attrs.append((attr.name, dt, vals))

    # Reemplazar malla preservando el objeto y modificadores
    new_me = bpy.data.meshes.new(me.name + "_tmp")
    new_me.from_pydata(coords, [], [])
    for aname, dt, vals in saved_attrs:
        na = new_me.attributes.new(aname, dt, "POINT")
        if dt in ("FLOAT", "INT", "BOOLEAN"):
            na.data.foreach_set("value", vals)
        elif dt == "FLOAT_VECTOR":
            na.data.foreach_set("vector", vals)
    new_me.update()
    old_name = me.name
    obj.data = new_me
    bpy.data.meshes.remove(me)
    new_me.name = old_name
    return removed


ARTEFACTOS_BLANCOS_AV_AEROPUERTO = (
    "M3_Ctx_PlazaJAA_Monumento",
    "INTB_Dock_Cendy_SE_1",
    "INTB_Dock_Cendy_SE_2",
    "INTB_Dock_Cendy_SE_3",
    "INTB_DockCanopy_Cendy_SE_1",
    "INTB_DockCanopy_Cendy_SE_2",
    "INTB_DockCanopy_Cendy_SE_3",
    "INTB_DockLight_Cendy_SE_1",
    "INTB_DockLight_Cendy_SE_2",
    "INTB_DockLight_Cendy_SE_3",
    "INTB_DockLight_Cendy_SE_4",
)


def ocultar_artefactos_blancos_av_aeropuerto(bpy: Any) -> list[str]:
    """Oculta de forma idempotente el cubo blanco M3_Ctx_PlazaJAA_Monumento y los
    10 objetos huérfanos INTB_Dock*_Cendy_SE_* desplazados sobre Av. Aeropuerto."""
    hidden: list[str] = []
    for name in ARTEFACTOS_BLANCOS_AV_AEROPUERTO:
        o = bpy.data.objects.get(name)
        if o is not None and (not o.hide_viewport or not o.hide_render):
            o.hide_viewport = True
            o.hide_render = True
            hidden.append(name)
    return hidden


def _apply_geometry_and_veg(bpy: Any) -> dict[str, Any]:
    report: dict[str, Any] = {}

    # 0. Ocultar el relieve elevado `M3_Sendero_Peatonal_Conexion` que sobresalía 15.3 cm sobre `M3_Estacionamiento_Losa`
    # bloqueando los puestos M3_Est_Linea_022..032 (en fotos reales toda la losa de concreto es continua plana).
    sendero = bpy.data.objects.get("M3_Sendero_Peatonal_Conexion")
    sendero_hidden = False
    if sendero is not None:
        if not sendero.hide_viewport or not sendero.hide_render:
            sendero.hide_viewport = True
            sendero.hide_render = True
            sendero_hidden = True
    report["sendero_estac_hidden"] = sendero_hidden

    # 0b. Ocultar el bloque negro M3_Estacionamiento_Jardinera_Negra y su grama superior
    jard_hidden = []
    for jn in ("M3_Estacionamiento_Jardinera_Negra", "M3_Estacionamiento_Jardinera_Grama"):
        jo = bpy.data.objects.get(jn)
        if jo is not None and (not jo.hide_viewport or not jo.hide_render):
            jo.hide_viewport = True
            jo.hide_render = True
            jard_hidden.append(jn)
    report["jardinera_negra_hidden"] = jard_hidden

    # 0c. Retirar vallas publicitarias ("FOOD KART BARCELONA", "Servicios Aeroportuarios", "HINORIENTE, C.A.")
    # y bandas amarillas corporativas, dejando fachadas genéricas neutras (sin tocar IUAC COMEDOR).
    hide_sign_names = (
        "M3_FoodKart_Letrero_Acceso",
        "M3_FoodKart_Arco_Poste_N",
        "M3_FoodKart_Arco_Poste_S",
        "M3_FoodKart_Arco_Viga",
        "M3_FoodKart_Letrero_Norte",
        "M3_FoodKart_Letrero_Oeste",
        "M3_Local_Servicios_Aeroportuarios_Letrero",
        "M3_Local_Servicios_Aeroportuarios_Letrero_Caja",
        "M3_Local_HINORIENTE_CA_Letrero",
        "M3_Local_HINORIENTE_CA_Letrero_Caja",
        "M3_Local_HINORIENTE_CA_Banda_Bot",
        "M3_Local_HINORIENTE_CA_Banda_Sup",
        "Vecino_Sur_Franja_Bot",
        "Vecino_Sur_Franja_Top",
    )
    signs_hidden = 0
    for sn in hide_sign_names:
        so = bpy.data.objects.get(sn)
        if so is not None and (not so.hide_viewport or not so.hide_render):
            so.hide_viewport = True
            so.hide_render = True
            signs_hidden += 1

    mat_gal = bpy.data.materials.get("M3_Friso_Galeria")
    mat_pretil = bpy.data.materials.get("M3_Concreto_Pretil")
    reassigned = 0
    if mat_gal is not None:
        for gn in (
            "M3_Local_Servicios_Aeroportuarios_Cuerpo",
            "M3_Local_Servicios_Aeroportuarios_Parapeto",
            "M3_Local_Servicios_Aeroportuarios_Pil_E",
            "M3_Local_Servicios_Aeroportuarios_Pil_O",
            "M3_Local_HINORIENTE_CA_Cuerpo",
            "M3_Local_HINORIENTE_CA_Parapeto",
            "M3_Local_HINORIENTE_CA_Pil_E",
            "M3_Local_HINORIENTE_CA_Pil_O",
            "Vecino_Sur_Fachada_Sup",
            "M3_Galeria_Trasera_Vecino_Sur",
        ):
            go = bpy.data.objects.get(gn)
            if go is not None and go.type == "MESH" and go.data is not None:
                if len(go.data.materials) == 0:
                    go.data.materials.append(mat_gal)
                    reassigned += 1
                elif go.data.materials[0] != mat_gal:
                    go.data.materials[0] = mat_gal
                    reassigned += 1
    if mat_pretil is not None:
        ro = bpy.data.objects.get("M3_Local_Servicios_Aeroportuarios_Remate_Sup")
        if ro is not None and ro.type == "MESH" and ro.data is not None:
            if len(ro.data.materials) == 0:
                ro.data.materials.append(mat_pretil)
                reassigned += 1
            elif ro.data.materials[0] != mat_pretil:
                ro.data.materials[0] = mat_pretil
                reassigned += 1
    report["vallas_y_locales_genericos"] = {
        "hidden": signs_hidden,
        "reassigned": reassigned,
    }

    # 0d. Ocultar cubo blanco M3_Ctx_PlazaJAA_Monumento y andenes huérfanos INTB_Dock*_Cendy_SE_* en Av. Aeropuerto
    report["artefactos_blancos_av_hidden"] = ocultar_artefactos_blancos_av_aeropuerto(bpy)

    # 1. Evitar Z-fighting coplanar de Parcela_Cesped_80x40 (0.1405 -> 0.1415)
    parcela = bpy.data.objects.get("Parcela_Cesped_80x40")
    parcela_fixed = 0
    if parcela is not None and parcela.type == "MESH":
        mi = parcela.matrix_world.inverted()
        for v in parcela.data.vertices:
            wv = parcela.matrix_world @ v.co
            if abs(wv.z - 0.1415) > 1e-4:
                wv.z = 0.1415
                v.co = mi @ wv
                parcela_fixed += 1
        if parcela_fixed > 0:
            parcela.data.update()
    report["parcela_z_verts_fixed"] = parcela_fixed

    # 2. Suavizar borde sur recto Y=335.8 de Realismo_Grama3D_Puntos_Pradera y elevar Z < 0.136 -> 0.1385
    prad = bpy.data.objects.get("Realismo_Grama3D_Puntos_Pradera")
    prad_z_fixed = 0
    prad_pruned = 0
    if prad is not None and prad.type == "MESH":
        mi = prad.matrix_world.inverted()
        for v in prad.data.vertices:
            wv = prad.matrix_world @ v.co
            if 220.0 <= wv.x <= 360.0 and 334.0 <= wv.y <= 430.0 and wv.z < 0.136:
                wv.z = 0.1385
                v.co = mi @ wv
                prad_z_fixed += 1
        if prad_z_fixed > 0:
            prad.data.update()

        def _keep_prad(wv: Vector) -> bool:
            if 335.8 <= wv.y <= 362.0 and 220.0 <= wv.x <= 360.0:
                t = _smoothstep(335.8, 362.0, wv.y)
                n = _fbm(wv.x * 0.11 + 3.1, wv.y * 0.11 + 7.4, 3)
                p_keep = min(1.0, 0.06 + 0.94 * t)
                h = _hash2(int(round(wv.x * 100.0)), int(round(wv.y * 100.0)))
                return (h * 0.68 + n * 0.32) <= p_keep
            return True

        # Idempotente: marcar con custom property para que pasada 2 dé 0 deltas
        if not prad.get("iuac_dep_prad_feathered", False):
            edge_cnt = sum(1 for v in prad.data.vertices if 335.8 <= (prad.matrix_world @ v.co).y <= 355.0 and 220.0 <= (prad.matrix_world @ v.co).x <= 360.0)
            if edge_cnt > 120:
                prad_pruned = _filter_pointcloud_mesh(bpy, prad, _keep_prad)
            prad["iuac_dep_prad_feathered"] = True
    report["pradera_z_fixed"] = prad_z_fixed
    report["pradera_edge_pruned"] = prad_pruned

    # 2b. Reducir especularidad azulada y subir rugosidad en materiales de _Tpl_PH_Grama_Pradera / Carpet_Pradera
    prad_mats_softened = 0
    seen_trees: set[str] = set()

    def _soften_tree(nt: Any) -> int:
        cnt = 0
        if nt is None or nt.name in seen_trees:
            return 0
        seen_trees.add(nt.name)
        for n in list(nt.nodes):
            if n.type == "GROUP" and getattr(n, "node_tree", None) is not None:
                cnt += _soften_tree(n.node_tree)
            elif n.type == "BSDF_PRINCIPLED":
                _set_spec(n, 0.15)
                r_in = n.inputs["Roughness"]
                if r_in.is_linked:
                    src = r_in.links[0].from_socket
                    if src.node.name != "IUAC_DEP_PradRoughClamp":
                        mr = nt.nodes.new("ShaderNodeMapRange")
                        mr.name = "IUAC_DEP_PradRoughClamp"
                        mr.clamp = True
                        mr.location = (n.location.x - 190, n.location.y - 80)
                        mr.inputs["From Min"].default_value = 0.0
                        mr.inputs["From Max"].default_value = 1.0
                        mr.inputs["To Min"].default_value = 0.78
                        mr.inputs["To Max"].default_value = 0.96
                        nt.links.new(src, mr.inputs["Value"])
                        nt.links.new(mr.outputs["Result"], r_in)
                        cnt += 1
                else:
                    if r_in.default_value < 0.78:
                        r_in.default_value = 0.82
                        cnt += 1
        return cnt

    for cn in ("_Tpl_PH_Grama_Pradera", "_Tpl_PH_Carpet_Pradera"):
        col_t = bpy.data.collections.get(cn)
        if col_t is None:
            continue
        for ob in col_t.objects:
            if ob.type == "MESH" and ob.data is not None:
                for slot in ob.material_slots:
                    if slot.material and slot.material.use_nodes:
                        prad_mats_softened += _soften_tree(slot.material.node_tree)
    report["pradera_mats_softened"] = prad_mats_softened

    # 3. Construir acelerador local AABB + ray_cast solo sobre mallas que solapen X[218..348], Y[254..370]
    # (100x más rápido que scene.ray_cast global sobre 14,426 objetos + 50km)
    scene = bpy.context.scene
    col_name = "Realismo_Deportiva_Vegetacion_3D"
    col_prev = bpy.data.collections.get(col_name)
    if col_prev is not None:
        for o in list(col_prev.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        col_veg = col_prev
    else:
        col_veg = bpy.data.collections.new(col_name)
        scene.collection.children.link(col_veg)
    if col_veg.name not in [c.name for c in scene.collection.children]:
        scene.collection.children.link(col_veg)
    col_veg.hide_viewport = False
    col_veg.hide_render = False

    allowed_ground = {
        "Parcela_Cesped_80x40",
        "M3_Grama_Silvestre_Norte",
        "M3_Grama_Silvestre_Sur",
        "M3_Grama_Silvestre_Este",
        "M3_Grama_Silvestre_Oeste",
    }

    local_targets: list[tuple[str, Any, Any, float, float, float, float, float, float]] = []
    skip_prefixes = ("Realismo_Grama3D_", "DepVeg_", "Ent50k_", "Horizonte_", "M4_Terreno_", "SVBC_Terreno_")
    for o in bpy.data.objects:
        if o.type != "MESH" or o.data is None or len(o.data.polygons) == 0:
            continue
        if o.hide_render or o.name.startswith(skip_prefixes):
            continue
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        x0 = min(p.x for p in pts)
        x1 = max(p.x for p in pts)
        y0 = min(p.y for p in pts)
        y1 = max(p.y for p in pts)
        z0 = min(p.z for p in pts)
        z1 = max(p.z for p in pts)
        if x1 < 218.0 or x0 > 350.0 or y1 < 254.0 or y0 > 370.0:
            continue
        if z0 > 2.4 or z1 < 0.05:
            continue
        local_targets.append((o.name, o, o.matrix_world.inverted(), x0, x1, y0, y1, z0, z1))

    # También cachear bounding boxes de losas/obstáculos NO permitidos para rechazo rápido
    def _local_top_hit(x: float, y: float, z_top: float, z_min: float = -0.5) -> tuple[bool, float, str]:
        best_z = -1e9
        best_name = ""
        d_world = Vector((0.0, 0.0, -1.0))
        for nm, o, mw_inv, x0, x1, y0, y1, z0, z1 in local_targets:
            if x < x0 or x > x1 or y < y0 or y > y1:
                continue
            if z1 <= best_z or z0 > z_top or z1 < z_min:
                continue
            o_loc = mw_inv @ Vector((x, y, z_top))
            d_loc = (mw_inv.to_3x3() @ d_world).normalized()
            hit, loc_l, _nrm, _fi = o.ray_cast(o_loc, d_loc, distance=z_top - z_min + 1.0)
            if hit:
                hit_z = (o.matrix_world @ loc_l).z
                if z_min <= hit_z <= z_top and hit_z > best_z:
                    best_z = hit_z
                    best_name = nm
        return (best_name != "", best_z, best_name)

    def _ground_hit_ok(x: float, y: float, r: float) -> tuple[bool, float]:
        offsets = ((0.0, 0.0), (r, 0.0), (-r, 0.0), (0.0, r), (0.0, -r))
        z0 = 0.1415
        for i, (dx, dy) in enumerate(offsets):
            ok, hz, nm = _local_top_hit(x + dx, y + dy, 2.4, 0.06)
            if not ok or nm not in allowed_ground:
                return False, z0
            if hz > 0.155 or hz < 0.08:
                return False, z0
            if i == 0:
                z0 = float(hz)
        return True, z0

    # 4. Podar invasores en Realismo_Grama3D_Puntos_Hero sobre losas/caminos/cancha/alcorques/FoodKart
    hero_pruned = 0
    hero = bpy.data.objects.get("Realismo_Grama3D_Puntos_Hero")
    if hero is not None and hero.type == "MESH":
        def _keep_hero(wv: Vector) -> bool:
            if 240.0 <= wv.x <= 315.0 and 262.0 <= wv.y <= 356.0:
                offsets = ((0.0, 0.0), (0.45, 0.0), (-0.45, 0.0), (0.0, 0.45), (0.0, -0.45))
                for dx, dy in offsets:
                    ok, hz, nm = _local_top_hit(wv.x + dx, wv.y + dy, 2.2, 0.06)
                    if ok and nm not in allowed_ground and not nm.startswith("M3_Grama_"):
                        return False
            return True

        hero_pruned = _filter_pointcloud_mesh(bpy, hero, _keep_hero)
    report["hero_invaders_pruned"] = hero_pruned
    report["local_raycast_targets"] = len(local_targets)

    # 5. Sembrar vegetación 3D instanciada (0 RAM extra) alrededor de Zona Deportiva
    rng = random.Random(20261225)
    tpl_seco = "_Tpl_PH_Carpet_PastoSeco"
    tpl_verde = "_Tpl_Marsh_grass_medium_02"
    tpl_arb = "_Tpl_Marsh_Matorral_Denso"

    pts_seco: list[tuple[float, float, float, float, float, float, int]] = []
    pts_verde: list[tuple[float, float, float, float, float, float, int]] = []
    pts_arb: list[tuple[float, float, float, float, float, float, int]] = []

    if bpy.data.collections.get(tpl_seco) is not None:
        n_s = len(bpy.data.collections[tpl_seco].objects)
        # Malla con jitter denso para fundir Y<335.8 con Y>=335.8 y llenar claros
        for _ in range(1600):
            x = rng.uniform(222.0, 344.0)
            y = rng.uniform(258.0, 365.0)
            density = _fbm(x * 0.09 + 1.3, y * 0.09 + 5.7, 3)
            if density < 0.34:
                continue
            ok, z0 = _ground_hit_ok(x, y, 0.80)
            if not ok:
                continue
            pts_seco.append((x, y, z0 - 0.015, rng.uniform(0.0, math.tau), rng.uniform(0.85, 1.45), rng.uniform(0.75, 1.35), rng.randrange(max(1, n_s))))
        ng_s = _make_gn_instance_tree(bpy, tpl_seco, "GN_DepVeg_PastoSeco")
        _build_pc(bpy, col_veg, "DepVeg_PastoSeco_Pts", pts_seco, ng_s)

    if bpy.data.collections.get(tpl_verde) is not None:
        n_v = len(bpy.data.collections[tpl_verde].objects)
        for _ in range(950):
            x = rng.uniform(224.0, 342.0)
            y = rng.uniform(260.0, 362.0)
            density = _fbm(x * 0.12 + 11.2, y * 0.12 + 2.4, 3)
            if density < 0.48:
                continue
            ok, z0 = _ground_hit_ok(x, y, 0.80)
            if not ok:
                continue
            pts_verde.append((x, y, z0 - 0.01, rng.uniform(0.0, math.tau), rng.uniform(0.65, 1.15), rng.uniform(0.55, 1.05), rng.randrange(max(1, n_v))))
        ng_v = _make_gn_instance_tree(bpy, tpl_verde, "GN_DepVeg_BrotesVerdes")
        _build_pc(bpy, col_veg, "DepVeg_BrotesVerdes_Pts", pts_verde, ng_v)

    if bpy.data.collections.get(tpl_arb) is not None:
        n_a = len(bpy.data.collections[tpl_arb].objects)
        for _ in range(280):
            x = rng.uniform(222.0, 343.0)
            y = rng.uniform(262.0, 364.0)
            # Evitar arbustos justo pegados al frente inmediato de la cancha (solo bordes y pradera)
            if 252.0 <= x <= 296.0 and 272.0 <= y <= 328.0:
                continue
            density = _fbm(x * 0.15 + 21.0, y * 0.15 + 9.0, 3)
            if density < 0.56:
                continue
            ok, z0 = _ground_hit_ok(x, y, 0.95)
            if not ok:
                continue
            pts_arb.append((x, y, z0 - 0.02, rng.uniform(0.0, math.tau), rng.uniform(0.45, 0.85), rng.uniform(0.40, 0.78), rng.randrange(max(1, n_a))))
        ng_a = _make_gn_instance_tree(bpy, tpl_arb, "GN_DepVeg_ArbustosBajos")
        _build_pc(bpy, col_veg, "DepVeg_ArbustosBajos_Pts", pts_arb, ng_a)

    report["veg_pts_seco"] = len(pts_seco)
    report["veg_pts_verde"] = len(pts_verde)
    report["veg_pts_arb"] = len(pts_arb)
    return report


# ==============================================================================
# PUNTO DE ENTRADA PRINCIPAL
# ==============================================================================

def auditar_y_mejorar_zona_deportiva_polyhaven(bpy: Any, assets_root: str | Path | None = None) -> dict[str, Any]:
    root = Path(assets_root) if assets_root else DEFAULT_ASSETS_ROOT
    packs = _resolve_pack(bpy, root)

    upgraded: list[str] = []

    def _mat(name: str, create: bool = False) -> Any:
        m = bpy.data.materials.get(name)
        if m is None and create:
            m = bpy.data.materials.new(name)
        return m

    # ------------------------------------------------------------------
    # 2.2 Terreno circundante y pradera tropical
    # ------------------------------------------------------------------
    m_grama = _mat("M3_Grama_Silvestre")
    if m_grama:
        _build_prairie_3layer_mat(m_grama, packs)
        upgraded.append(m_grama.name)

    m_cuidado = _mat("M3_Cesped_Cuidado_PolyHaven", create=True)
    _build_pbr_mat(
        m_cuidado, packs["grass_ground"],
        coord="WORLD", projection="FLAT", scale=(0.28, 0.28, 0.28),
        tint=(0.78, 0.86, 0.64), tint_fac=0.35, sat=0.92, val=0.88,
        spec=0.28, rough_min=0.78, rough_max=0.95, nor_strength=0.90,
        ao_tex_fac=0.35, ao_dist=1.0, ao_fac=0.20, bevel_rad=0.0,
        anti_tile=True, secondary_pack=packs["grass_dirt_grass_path_3"], secondary_fac=0.18,
    )
    upgraded.append(m_cuidado.name)

    for oname in ("M3_FoodKart_Patio_Cesped", "Rotonda_Jardinera_Central", "M3_Estacionamiento_Jardinera_Grama", "M3_Ctx_PlazaJAA_Base"):
        ob = bpy.data.objects.get(oname)
        if ob and ob.type == "MESH" and len(ob.data.materials) > 0:
            ob.data.materials[0] = m_cuidado
        elif ob and ob.type == "MESH":
            ob.data.materials.append(m_cuidado)

    m_mediana = _mat("M3_Cesped_Mediana")
    if m_mediana:
        _build_pbr_mat(
            m_mediana, packs["grass_ground"],
            coord="WORLD", projection="FLAT", scale=(0.28, 0.28, 0.28),
            tint=(0.78, 0.86, 0.64), tint_fac=0.35, sat=0.92, val=0.88,
            spec=0.28, rough_min=0.78, rough_max=0.95, nor_strength=0.90,
            ao_tex_fac=0.35, ao_dist=1.0, ao_fac=0.20, bevel_rad=0.0,
            anti_tile=True, secondary_pack=packs["grass_dirt_grass_path_3"], secondary_fac=0.18,
        )
        upgraded.append(m_mediana.name)

    for gname in ("M3_Hombrillo_Grava", "Mat_INTB_Patio_Grava_2K"):
        mg = _mat(gname)
        if mg:
            _build_pbr_mat(
                mg, packs["sandy_gravel_02"],
                coord="WORLD", projection="FLAT", scale=(0.28, 0.28, 0.28),
                tint=(0.88, 0.83, 0.74), tint_fac=0.35, sat=0.88, val=0.88,
                spec=0.26, rough_min=0.82, rough_max=0.96, nor_strength=0.95,
                ao_tex_fac=0.38, ao_dist=0.9, ao_fac=0.22, bevel_rad=0.0,
                anti_tile=True, secondary_pack=packs["rocky_trail_02"], secondary_fac=0.34,
            )
            upgraded.append(gname)

    m_agua = _mat("M3_PlazaJAA_Agua")
    if m_agua:
        _build_water_mat(m_agua)
        upgraded.append(m_agua.name)

    # ------------------------------------------------------------------
    # 2.3 Materiales dentro de M3_Area_Deportiva_Integrada
    # ------------------------------------------------------------------
    if _mat("Dep_Concreto_Armado"):
        _build_pbr_mat(
            _mat("Dep_Concreto_Armado"), packs["concrete_wall_008"],
            coord="WORLD", projection="BOX", scale=(0.32, 0.32, 0.32),
            tint=(0.92, 0.91, 0.88), tint_fac=0.55, sat=0.72, val=0.98,
            spec=0.40, rough_min=0.62, rough_max=0.85, nor_strength=0.75,
            ao_tex_fac=0.32, ao_dist=1.0, ao_fac=0.28, bevel_rad=0.015,
            dirt_z=0.45, dirt_fac=0.20,
        )
        upgraded.append("Dep_Concreto_Armado")

    if _mat("Dep_Concreto_Bordillo"):
        _build_pbr_mat(
            _mat("Dep_Concreto_Bordillo"), packs["gravel_concrete_02"],
            coord="WORLD", projection="BOX", scale=(0.48, 0.48, 0.48),
            tint=(0.90, 0.88, 0.84), tint_fac=0.45, sat=0.75, val=0.95,
            spec=0.35, rough_min=0.72, rough_max=0.92, nor_strength=0.85,
            ao_tex_fac=0.35, ao_dist=0.65, ao_fac=0.25, bevel_rad=0.012,
        )
        upgraded.append("Dep_Concreto_Bordillo")

    if _mat("Dep_Piso_Caney"):
        _build_pbr_mat(
            _mat("Dep_Piso_Caney"), packs["concrete_tiles_02"],
            coord="WORLD", projection="BOX", scale=(0.45, 0.45, 0.45), rot_z_deg=-12.8,
            tint=(0.94, 0.92, 0.89), tint_fac=0.45, sat=0.75, val=0.98,
            spec=0.44, rough_min=0.55, rough_max=0.78, nor_strength=0.70,
            ao_tex_fac=0.32, ao_dist=0.85, ao_fac=0.24, bevel_rad=0.010,
        )
        upgraded.append("Dep_Piso_Caney")

    if _mat("Dep_Pavimento_Plaza"):
        _build_pbr_mat(
            _mat("Dep_Pavimento_Plaza"), packs["concrete_tiles_02"],
            coord="WORLD", projection="BOX", scale=(0.36, 0.36, 0.36), rot_z_deg=-12.8,
            tint=(0.95, 0.94, 0.91), tint_fac=0.48, sat=0.68, val=1.02,
            metallic=0.0, spec=0.40, rough_min=0.62, rough_max=0.86, nor_strength=0.75,
            ao_tex_fac=0.32, ao_dist=1.1, ao_fac=0.26, bevel_rad=0.012,
            anti_tile=True, secondary_pack=packs["concrete_pavement_03"], secondary_fac=0.26,
        )
        upgraded.append("Dep_Pavimento_Plaza")

    if _mat("Dep_Adoquin_Espiga"):
        _build_pbr_mat(
            _mat("Dep_Adoquin_Espiga"), packs["herringbone_pavement"],
            coord="UV", projection="FLAT", scale=(0.38, 0.38, 1.0),
            tint=(0.98, 0.94, 0.88), tint_fac=0.30, sat=0.78, val=1.22,
            spec=0.38, rough_min=0.66, rough_max=0.88, nor_strength=1.25,
            ao_tex_fac=0.50, ao_dist=0.60, ao_fac=0.25, bevel_rad=0.008,
        )
        upgraded.append("Dep_Adoquin_Espiga")

    if _mat("Dep_Estuco_Blanco"):
        _build_pbr_mat(
            _mat("Dep_Estuco_Blanco"), packs["white_stucco_02"],
            coord="WORLD", projection="BOX", scale=(0.42, 0.42, 0.42),
            tint=(0.95, 0.94, 0.91), tint_fac=0.55, sat=0.75, val=0.96,
            spec=0.34, rough_min=0.68, rough_max=0.88, nor_strength=0.65,
            ao_tex_fac=0.28, ao_dist=1.2, ao_fac=0.28, bevel_rad=0.014,
            dirt_z=0.50, dirt_fac=0.20,
        )
        upgraded.append("Dep_Estuco_Blanco")

    if _mat("Dep_Tierra_Jardinera"):
        _build_pbr_mat(
            _mat("Dep_Tierra_Jardinera"), packs["brown_mud_dry"],
            coord="WORLD", projection="BOX", scale=(0.65, 0.65, 0.65),
            tint=(0.78, 0.70, 0.60), tint_fac=0.35, sat=0.90, val=0.75,
            spec=0.22, rough_min=0.85, rough_max=0.98, nor_strength=1.0,
            ao_tex_fac=0.0, ao_dist=0.45, ao_fac=0.30, bevel_rad=0.0,
            anti_tile=True, secondary_pack=packs["leaves_brown_mud_leaves_01"], secondary_fac=0.42,
        )
        upgraded.append("Dep_Tierra_Jardinera")

    if _mat("Dep_Cubierta_Azul_IUAC"):
        _build_pbr_mat(
            _mat("Dep_Cubierta_Azul_IUAC"), packs["corrugated_iron_02"],
            coord="UV", projection="FLAT", scale=(0.35, 0.35, 1.0),
            tint=(0.085, 0.175, 0.30), tint_fac=0.92, sat=0.22, val=1.45,
            metallic=0.42, spec=0.52, rough_min=0.30, rough_max=0.52, nor_strength=1.40,
            ao_tex_fac=0.52, ao_dist=0.8, ao_fac=0.22, bevel_rad=0.006,
        )
        upgraded.append("Dep_Cubierta_Azul_IUAC")

    if _mat("Dep_Cubierta_Intrados_Claro"):
        _build_pbr_mat(
            _mat("Dep_Cubierta_Intrados_Claro"), packs["corrugated_iron_02"],
            coord="UV", projection="FLAT", scale=(0.35, 0.35, 1.0),
            tint=(0.95, 0.96, 0.98), tint_fac=0.30, sat=0.12, val=1.75,
            metallic=0.12, spec=0.46, rough_min=0.42, rough_max=0.58, nor_strength=0.40,
            ao_tex_fac=0.15, ao_dist=0.9, ao_fac=0.18, bevel_rad=0.006,
        )
        upgraded.append("Dep_Cubierta_Intrados_Claro")

    if _mat("Dep_Acero_HSS"):
        _build_pbr_mat(
            _mat("Dep_Acero_HSS"), packs["metal_plate"],
            coord="WORLD", projection="BOX", scale=(0.65, 0.65, 0.65),
            tint=(0.055, 0.064, 0.078), tint_fac=0.90, sat=0.65, val=0.85,
            metallic=0.72, spec=0.55, rough_min=0.28, rough_max=0.46, nor_strength=0.35,
            ao_tex_fac=0.32, ao_dist=0.6, ao_fac=0.25, bevel_rad=0.008,
        )
        upgraded.append("Dep_Acero_HSS")

    if _mat("Dep_Madera_Caney"):
        _build_pbr_mat(
            _mat("Dep_Madera_Caney"), packs["wood_planks"],
            coord="UV", projection="FLAT", scale=(0.85, 0.85, 1.0),
            tint=(0.76, 0.50, 0.30), tint_fac=0.48, sat=0.95, val=0.88,
            metallic=0.0, spec=0.38, rough_min=0.52, rough_max=0.74, nor_strength=0.75,
            ao_tex_fac=0.36, ao_dist=0.6, ao_fac=0.25, bevel_rad=0.008,
        )
        upgraded.append("Dep_Madera_Caney")

    if _mat("Dep_Acero_Inox"):
        _build_flat_accent_mat(
            _mat("Dep_Acero_Inox"), (0.82, 0.84, 0.86),
            rough_min=0.16, rough_max=0.28, metallic=0.92, bevel_rad=0.004,
            metal_pack=packs["metal_plate"], nor_strength=0.18, ao_dist=0.35, ao_fac=0.22, spec=0.60,
        )
        upgraded.append("Dep_Acero_Inox")

    # Acentos institucionales y equipamiento deportivo
    flat_specs = [
        ("Dep_IUAC_Azul_Marino", (0.035, 0.11, 0.22), 0.34, 0.48, 0.18, 0.008, True),
        ("Dep_Pintura_Blanca", (0.90, 0.91, 0.92), 0.28, 0.44, 0.08, 0.005, True),
        ("Dep_IUAC_Rojo", (0.64, 0.06, 0.075), 0.28, 0.42, 0.08, 0.005, True),
        ("Dep_Aro_Naranja", (0.82, 0.21, 0.03), 0.24, 0.38, 0.65, 0.005, True),
        ("Dep_Acolchado_Azul", (0.04, 0.13, 0.26), 0.46, 0.62, 0.0, 0.008, False),
        ("M3_Voleibol_Antena_Roja", (0.62, 0.03, 0.028), 0.32, 0.46, 0.0, 0.004, False),
        ("M3_Voleibol_Banda_Blanca", (0.84, 0.84, 0.81), 0.66, 0.82, 0.0, 0.004, False),
        ("M3_Voleibol_Protector_Azul", (0.035, 0.115, 0.34), 0.42, 0.58, 0.0, 0.007, False),
    ]
    for mn, col_rgb, r0, r1, met, bev, use_m in flat_specs:
        mm = _mat(mn)
        if mm:
            _build_flat_accent_mat(
                mm, col_rgb, r0, r1, met, bev,
                metal_pack=packs["metal_plate"] if use_m else None,
                nor_strength=0.14 if use_m else 0.10,
            )
            upgraded.append(mn)

    m_fiba = _mat("Mat_Cancha_FIBA_4K")
    if m_fiba:
        _enhance_cancha_fiba_nondestructive(m_fiba, packs["asphalt_03"])
        upgraded.append("Mat_Cancha_FIBA_4K")

    # ------------------------------------------------------------------
    # 2.4 Alrededores: estacionamiento, galería, comedor, FoodKart, cercas
    # ------------------------------------------------------------------
    if _mat("M3_Concreto_Estacionamiento"):
        # Hormigón vaciado monolítico cálido (sin cuadrículas internas) con desgaste orgánico y juntas ~4.2x4.2 m (IMG_5860/5862/5864)
        _build_pbr_mat(
            _mat("M3_Concreto_Estacionamiento"), packs["scuffed_cement"],
            coord="WORLD", projection="FLAT", scale=(0.26, 0.26, 0.26), rot_z_deg=12.8,
            tint=(1.02, 0.95, 0.83), tint_fac=0.45, sat=0.88, val=1.10,
            spec=0.38, rough_min=0.64, rough_max=0.90, nor_strength=0.72,
            ao_tex_fac=0.28, ao_dist=1.3, ao_fac=0.25, bevel_rad=0.014,
            anti_tile=True, secondary_pack=packs["garage_floor"], secondary_fac=0.36,
            joint_grid={"rot_deg": 12.8, "scale": 1.0 / 4.2, "mortar": 0.006, "w": 1.0, "h": 1.0},
        )
        upgraded.append("M3_Concreto_Estacionamiento")

    for cn in ("M3_Concreto_Claro", "Comedor_Acera_Concreto"):
        mc = _mat(cn)
        if mc:
            _build_pbr_mat(
                mc, packs["scuffed_cement"],
                coord="WORLD", projection="BOX", scale=(0.32, 0.32, 0.32), rot_z_deg=12.8,
                tint=(1.00, 0.95, 0.86), tint_fac=0.42, sat=0.82, val=1.06,
                spec=0.38, rough_min=0.64, rough_max=0.88, nor_strength=0.70,
                ao_tex_fac=0.28, ao_dist=1.0, ao_fac=0.26, bevel_rad=0.014,
                anti_tile=True, secondary_pack=packs["garage_floor"], secondary_fac=0.28,
            )
            upgraded.append(cn)

    # M3_Sendero_Adoquin: añadir Bevel + AO + ligera variación de polvo preservando concrete_pavers 2K
    m_send = _mat("M3_Sendero_Adoquin")
    if m_send and m_send.use_nodes:
        nt_s = m_send.node_tree
        bs_s = _get_bsdf(nt_s)
        if not nt_s.nodes.get("IUAC_DEP_Bevel"):
            bv = nt_s.nodes.new("ShaderNodeBevel")
            bv.name = "IUAC_DEP_Bevel"
            bv.samples = 4
            bv.inputs["Radius"].default_value = 0.010
            bv.location = (bs_s.location.x - 180, bs_s.location.y - 260)
            if bs_s.inputs["Normal"].is_linked:
                nt_s.links.new(bs_s.inputs["Normal"].links[0].from_socket, bv.inputs["Normal"])
            nt_s.links.new(bv.outputs["Normal"], bs_s.inputs["Normal"])
        if not nt_s.nodes.get("IUAC_DEP_AOMul") and bs_s.inputs["Base Color"].is_linked:
            src_bc = bs_s.inputs["Base Color"].links[0].from_socket
            ao_s = nt_s.nodes.new("ShaderNodeAmbientOcclusion")
            ao_s.name = "IUAC_DEP_AO"
            ao_s.samples = 4
            ao_s.inputs["Distance"].default_value = 0.70
            ao_s.location = (bs_s.location.x - 360, bs_s.location.y + 240)
            _, _, a_s, b_s, o_s = _mix_rgba(nt_s, "MULTIPLY", 0.25, (bs_s.location.x - 180, bs_s.location.y + 200), "IUAC_DEP_AOMul")
            nt_s.links.new(src_bc, a_s)
            nt_s.links.new(ao_s.outputs["AO"], b_s)
            nt_s.links.new(o_s, bs_s.inputs["Base Color"])
        upgraded.append("M3_Sendero_Adoquin")

    # Galería comercial & Comedor (reemplaza 1K y planos)
    for wn, tint_c, val_c, sat_c in (
        ("M3_Friso_Galeria", (0.86, 0.84, 0.80), 0.96, 0.75),
        ("M3_Concreto_Pretil", (0.72, 0.73, 0.74), 0.82, 0.65),
    ):
        mw = _mat(wn)
        if mw:
            _build_pbr_mat(
                mw, packs["concrete_wall_008"],
                coord="WORLD", projection="BOX", scale=(0.32, 0.32, 0.32),
                tint=tint_c, tint_fac=0.52, sat=sat_c, val=val_c,
                spec=0.35, rough_min=0.70, rough_max=0.92, nor_strength=0.82,
                ao_tex_fac=0.35, ao_dist=1.3, ao_fac=0.28, bevel_rad=0.015,
                dirt_z=0.55, dirt_fac=0.22, rain_streaks=0.26,
            )
            upgraded.append(wn)

    for stn in ("M3_Friso_Blanco", "Comedor_Estuco_Blanco_Fachada"):
        mst = _mat(stn)
        if mst:
            _build_pbr_mat(
                mst, packs["white_stucco_02"],
                coord="WORLD", projection="BOX", scale=(0.38, 0.38, 0.38),
                tint=(0.95, 0.94, 0.91), tint_fac=0.45, sat=0.72, val=0.96,
                spec=0.34, rough_min=0.68, rough_max=0.88, nor_strength=0.65,
                ao_tex_fac=0.28, ao_dist=1.2, ao_fac=0.28, bevel_rad=0.015,
                dirt_z=0.50, dirt_fac=0.18, rain_streaks=0.16,
            )
            upgraded.append(stn)

    plaster_specs = [
        ("M3_Friso_Carbon", (0.24, 0.26, 0.29), 0.72, 0.90),
        ("M3_Friso_Crema_Cafe", (0.94, 0.82, 0.58), 0.98, 0.90),
        ("M3_Friso_Azul_Servicios", (0.14, 0.28, 0.54), 0.85, 0.92),
        ("Comedor_Vecino_Amarillo", (0.76, 0.53, 0.05), 0.92, 0.88),
        ("Comedor_Vecino_Claro", (0.74, 0.74, 0.72), 0.95, 0.45),
        ("Comedor_Vecino_Oscuro", (0.06, 0.065, 0.072), 0.75, 0.40),
    ]
    for pn, ptint, pval, psat in plaster_specs:
        mp = _mat(pn)
        if mp:
            _build_pbr_mat(
                mp, packs["painted_plaster_wall"],
                coord="WORLD", projection="BOX", scale=(0.34, 0.34, 0.34),
                tint=ptint, tint_fac=0.82, sat=psat, val=pval,
                spec=0.36, rough_min=0.64, rough_max=0.86, nor_strength=0.68,
                ao_tex_fac=0.32, ao_dist=1.1, ao_fac=0.28, bevel_rad=0.014,
                dirt_z=0.48, dirt_fac=0.18, rain_streaks=0.20,
            )
            upgraded.append(pn)

    # Techos, aleros y contenedores FoodKart (2K corrugated_iron_02; sat_base baja + val alta para no oscurecer con el diff gris!)
    corr_specs = [
        ("M3_Cobertizo_Blanco", (0.94, 0.95, 0.97), 1.70, 0.14, 0.42, 0.34, 0.54, 0.95, "UV"),
        ("M3_Alero_Terracota", (0.50, 0.15, 0.088), 1.55, 0.25, 0.18, 0.46, 0.70, 0.85, "WORLD"),
        ("Comedor_Alero_Terracota", (0.46, 0.13, 0.082), 1.55, 0.25, 0.16, 0.46, 0.70, 0.82, "WORLD"),
        ("Comedor_Alero_Inferior", (0.30, 0.09, 0.065), 1.45, 0.25, 0.14, 0.50, 0.74, 0.65, "WORLD"),
        ("M3_FK_Cont_AzulCielo", (0.30, 0.58, 0.78), 1.78, 0.18, 0.35, 0.34, 0.54, 1.05, "UV"),
        ("M3_FK_Cont_Carbon", (0.16, 0.17, 0.19), 1.65, 0.18, 0.38, 0.34, 0.54, 1.05, "UV"),
        ("M3_FK_Cont_Cian", (0.19, 0.62, 0.78), 1.78, 0.18, 0.35, 0.34, 0.54, 1.05, "UV"),
        ("M3_FK_Cont_Coral", (0.86, 0.34, 0.30), 1.78, 0.18, 0.34, 0.34, 0.54, 1.05, "UV"),
        ("M3_FK_Cont_Menta", (0.28, 0.74, 0.56), 1.78, 0.18, 0.34, 0.34, 0.54, 1.05, "UV"),
        ("M3_FK_Cont_Mostaza", (0.90, 0.66, 0.14), 1.82, 0.18, 0.34, 0.34, 0.54, 1.05, "UV"),
        ("M3_FK_Muro_Oxido", (0.40, 0.19, 0.11), 1.45, 0.35, 0.44, 0.46, 0.72, 1.00, "UV"),
    ]
    for cname, ctint, cval, csat, cmet, r0, r1, nstr, crd in corr_specs:
        mc = _mat(cname)
        if mc:
            _build_pbr_mat(
                mc, packs["corrugated_iron_02"],
                coord=crd, projection="BOX" if crd == "WORLD" else "FLAT",
                scale=(0.55, 0.55, 0.55) if crd == "WORLD" else (0.48, 0.48, 1.0),
                tint=ctint, tint_fac=0.88, sat=csat, val=cval,
                metallic=cmet, spec=0.50, rough_min=r0, rough_max=r1, nor_strength=nstr,
                ao_tex_fac=0.22, ao_dist=0.8, ao_fac=0.22, bevel_rad=0.008,
            )
            upgraded.append(cname)

    # Cercas y zócalos perimetrales
    if _mat("Mat_Cerca_Airside_Zocalo_Concreto"):
        _build_pbr_mat(
            _mat("Mat_Cerca_Airside_Zocalo_Concreto"), packs["concrete_wall_008"],
            coord="WORLD", projection="BOX", scale=(0.45, 0.45, 0.45),
            tint=(0.76, 0.74, 0.70), tint_fac=0.45, sat=0.72, val=0.84,
            spec=0.34, rough_min=0.74, rough_max=0.94, nor_strength=0.85,
            ao_tex_fac=0.38, ao_dist=0.8, ao_fac=0.28, bevel_rad=0.012,
        )
        upgraded.append("Mat_Cerca_Airside_Zocalo_Concreto")

    if _mat("M3_Metal_Valla_Negro"):
        _build_pbr_mat(
            _mat("M3_Metal_Valla_Negro"), packs["metal_plate"],
            coord="WORLD", projection="BOX", scale=(0.70, 0.70, 0.70),
            tint=(0.06, 0.065, 0.072), tint_fac=0.90, sat=0.55, val=0.85,
            metallic=0.72, spec=0.52, rough_min=0.30, rough_max=0.48, nor_strength=0.32,
            ao_tex_fac=0.30, ao_dist=0.40, ao_fac=0.24, bevel_rad=0.005,
        )
        upgraded.append("M3_Metal_Valla_Negro")

    if _mat("M3_Metal_Cerca_Galv"):
        _build_pbr_mat(
            _mat("M3_Metal_Cerca_Galv"), packs["metal_plate"],
            coord="WORLD", projection="BOX", scale=(0.70, 0.70, 0.70),
            tint=(0.64, 0.67, 0.70), tint_fac=0.78, sat=0.35, val=0.92,
            metallic=0.82, spec=0.58, rough_min=0.28, rough_max=0.46, nor_strength=0.30,
            ao_tex_fac=0.28, ao_dist=0.40, ao_fac=0.24, bevel_rad=0.005,
        )
        upgraded.append("M3_Metal_Cerca_Galv")

    # ------------------------------------------------------------------
    # 2.1 Geometría + vegetación 3D instanciada
    # ------------------------------------------------------------------
    geo_report = _apply_geometry_and_veg(bpy)

    # Empaquetar cualquier imagen nueva cargada
    for img in bpy.data.images:
        if img.packed_file is None and img.filepath:
            try:
                fp = bpy.path.abspath(img.filepath)
                if os.path.isfile(fp):
                    img.pack()
            except Exception:
                pass

    return {
        "upgraded_materials_count": len(upgraded),
        "upgraded_materials": upgraded,
        "geo_and_veg": geo_report,
    }
