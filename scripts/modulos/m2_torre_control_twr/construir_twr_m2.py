"""
scripts/modulos/m2_torre_control_twr/construir_twr_m2.py

Construye el interior fotorrealista de la Cabina de la Torre de Control (TWR - Piso 3)
sobre el clon exacto `base_clonada_twr_piso3.blend` en coordenadas 1:1 de Fachada 360.

Colecciones resultantes (estrictamente separadas para append limpio en M1):
  - M2_Base_Clonada_Fachada360_Piso3_TWR  (41 objetos base intactos, 0 Tmp_TWR_*)
  - M2_TWR_Interior_Realista              (arquitectura interior, consola ATC, sillas, equipos)
  - M2_TWR_Iluminacion_y_Camaras          (4 cámaras base + 8 cámaras QA + iluminación interior)

Uso (headless, sin renderizar en CPU dentro de la VM):
  blender -b --python-exit-code 1 --python scripts/modulos/m2_torre_control_twr/construir_twr_m2.py
Opciones opcionales:
  --skip-renders   (compatibilidad no-op; por defecto no renderiza)
  --render-qa      (opt-in solo para máquinas con GPU / Colab A100; recomendado usar qa_render_m2.py)
  --render-only    (abrir .blend existente y renderizar con configure_cycles_auto())
  --samples 64
  --res-x 1920
  --res-y 1080
  --only-cam <nombre_archivo_sin_png_o_parcial>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import (
    check_blender_36,
    configure_cycles_auto,
    get_bsdf,
    load_empalme,
    make_col,
    module_paths,
    pack_and_save,
)

COL_BASE_NAME = "M2_Base_Clonada_Fachada360_Piso3_TWR"
COL_INT_NAME = "M2_TWR_Interior_Realista"
COL_CAM_NAME = "M2_TWR_Iluminacion_y_Camaras"
COL_SIM_FIXED = "M2_Sim_Hardware_Fijo"
COL_SIM_REAL = "M2_Sim_Estado_REAL"
COL_SIM_ACTIVE = "M2_Sim_Estado_SIMULADOR"

VALIDATION_JSON = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "2430558d-28ce-4256-bb05-f3a45428e38a/scratch/m2_inspect/m2_validation_report.json"
)

BASE_AUDIT_JSON = VALIDATION_JSON.parent / "base_audit.json"

QA_SPECS: list[tuple[str, tuple[float, float, float], tuple[float, float, float], float, float | None, str, bool]] = [
    ("CAM_M2_QA_01_Puerta_Consola_N", (-4.72, 28.72, 14.68), (-2.35, 31.65, 14.22), 19.0, None, "01_real_puerta_consola_proyectores.png", False),
    ("CAM_M2_QA_02_Cenital_Sin_Techo", (-3.05, 30.32, 22.00), (-3.05, 30.32, 13.18), 35.0, 8.4, "02_real_cenital_planta_sin_techo.png", False),
    ("CAM_M2_QA_03_Detalle_Consola", (-3.45, 30.08, 14.48), (-2.85, 31.55, 14.08), 23.0, None, "03_real_detalle_consola_sillas_bk.png", False),
    ("CAM_M2_QA_04_Muro_Sur_Equipos", (-1.42, 31.18, 14.70), (-3.60, 28.55, 13.86), 18.0, None, "04_real_muro_sur_sillas_plegadas.png", False),
    ("CAM_M2_QA_05_Pasarela_Barandal", (-5.85, 26.35, 14.55), (-3.40, 30.75, 14.28), 22.0, None, "05_real_pasarela_barandal_no.png", False),
    ("CAM_M2_QA_06_Exterior_Cristales_N", (1.20, 38.20, 15.20), (-3.05, 30.80, 14.55), 34.0, None, "06_real_exterior_cristales_cero_invasiones.png", False),
    ("CAM_M2_QA_07_Sim_Evaluadores_270", (-3.05, 28.66, 14.70), (-3.05, 31.85, 14.52), 17.0, None, "07_sim_vista_evaluadores_270.png", True),
    ("CAM_M2_QA_08_Sim_Diagonal_Inmersion", (-1.38, 28.98, 14.66), (-4.25, 31.65, 14.55), 17.0, None, "08_sim_diagonal_inmersion_270.png", True),
    ("CAM_M2_QA_09_Sim_Detalle_Proyectores_Sillas", (-4.42, 31.48, 14.78), (-2.38, 29.05, 14.58), 15.0, None, "09_sim_detalle_proyectores_sillas_eval.png", True),
    ("CAM_M2_QA_10_Sim_Exterior_Blackout_360", (-11.80, 21.60, 15.65), (-3.05, 29.85, 14.45), 32.0, None, "10_sim_exterior_blackout_360.png", True),
]

EXPECTED_TEXTURES = [
    "m2_piso_ceramico_diff.png",
    "m2_piso_ceramico_rough.png",
    "m2_piso_ceramico_bump.png",
    "m2_corcho_acustico_diff.png",
    "m2_corcho_acustico_bump.png",
    "m2_corcho_acustico_rough.png",
    "m2_pantalla_radar_svbc.png",
    "m2_pantalla_atm_vuelos.png",
    "m2_pantalla_meteo_awos.png",
    "m2_panel_vccs.png",
    "m2_relojes_utc_meteo.png",
    "m2_fichas_vuelo.png",
    "m2_cartelera_corcho_atc.png",
    "m2_letrero_salida.png",
    "m2_tablero_electrico_etiqueta.png",
    "m2_extintor_senal.png",
    "m2_techo_meteo_der.png",
    "m2_sim_panoramica_oeste.png",
    "m2_sim_panoramica_norte.png",
    "m2_sim_panoramica_este.png",
    "m2_panel_control_sim.png",
    "m2_cartelera_corcho_sur.png",
]


def parse_args(argv: list[str]) -> argparse.Namespace:
    args_list = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser(description="Construir interior realista Cabina TWR (M2).")
    parser.add_argument("--skip-renders", action="store_true", help="No-op de compatibilidad (por defecto ya no renderiza).")
    parser.add_argument("--render-qa", action="store_true", help="Renderizar vistas QA tras guardar (solo usar en GPU / Colab A100).")
    parser.add_argument("--render-only", action="store_true", help="Abrir el .blend existente y solo renderizar QA (solo usar en GPU / Colab A100).")
    parser.add_argument("--samples", type=int, default=64, help="Muestras Cycles para QA (GPU/Colab).")
    parser.add_argument("--res-x", type=int, default=1920, help="Ancho render QA.")
    parser.add_argument("--res-y", type=int, default=1080, help="Alto render QA.")
    parser.add_argument("--only-cam", type=str, default="", help="Substrings separados por coma para filtrar renders QA.")
    return parser.parse_args(args_list)


def ensure_textures(tex_dir: Path) -> None:
    missing = [name for name in EXPECTED_TEXTURES if not (tex_dir / name).is_file()]
    if not missing:
        return
    gen_script = Path(__file__).resolve().parent / "generar_texturas_twr_m2.py"
    print(f"[construir_twr_m2] Faltan {len(missing)} texturas; ejecutando {gen_script.name}...")
    subprocess.run(["python3", str(gen_script)], check=True)
    still_missing = [name for name in EXPECTED_TEXTURES if not (tex_dir / name).is_file()]
    if still_missing:
        raise FileNotFoundError(f"Faltan texturas tras generar: {still_missing}")


# ==============================================================================
# UTILIDADES PBR (COMPATIBLE BLENDER 3.6.23 LTS)
# ==============================================================================
def set_sock(bsdf: Any, names: tuple[str, ...], value: Any) -> None:
    for nm in names:
        sock = bsdf.inputs.get(nm)
        if sock is not None:
            sock.default_value = value
            return


def get_sock(bsdf: Any, names: tuple[str, ...]) -> Any:
    for nm in names:
        sock = bsdf.inputs.get(nm)
        if sock is not None:
            return sock
    return None


def load_image(path: Path, colorspace: str) -> bpy.types.Image:
    existing = bpy.data.images.get(path.name)
    if existing is not None:
        img = existing
    else:
        img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def _attach_ao_multiply(nt: bpy.types.NodeTree, base_input: Any, color_or_socket: Any, ao_factor: float, distance: float = 0.25) -> None:
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.location = (-340, 320)
    ao.samples = 8
    ao.inputs["Distance"].default_value = distance
    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.location = (-80, 220)
    mix.blend_type = "MULTIPLY"
    mix.inputs["Fac"].default_value = ao_factor
    if isinstance(color_or_socket, tuple):
        mix.inputs["Color1"].default_value = color_or_socket
    else:
        nt.links.new(color_or_socket, mix.inputs["Color1"])
    nt.links.new(ao.outputs["AO"], mix.inputs["Color2"])
    nt.links.new(mix.outputs["Color"], base_input)


def make_simple_pbr(
    name: str,
    color: tuple[float, float, float],
    roughness: float = 0.5,
    metallic: float = 0.0,
    specular: float = 0.5,
    clearcoat: float = 0.0,
    bump_scale: float | None = None,
    bump_strength: float = 0.04,
    bump_detail: float = 4.0,
    alpha: float = 1.0,
    ao_factor: float = 0.0,
    rough_var: float = 0.0,
    emission: tuple[float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (440, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    rgba = (color[0], color[1], color[2], 1.0)
    if ao_factor > 0.0:
        _attach_ao_multiply(nt, bsdf.inputs["Base Color"], rgba, ao_factor, distance=0.25)
    else:
        set_sock(bsdf, ("Base Color",), rgba)

    if rough_var > 0.0:
        tc_r = nt.nodes.new("ShaderNodeTexCoord")
        tc_r.location = (-580, -20)
        n_r = nt.nodes.new("ShaderNodeTexNoise")
        n_r.location = (-380, -20)
        n_r.inputs["Scale"].default_value = 42.0
        n_r.inputs["Detail"].default_value = 5.0
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (-160, -20)
        mr.inputs["To Min"].default_value = max(0.05, roughness - rough_var)
        mr.inputs["To Max"].default_value = min(0.98, roughness + rough_var)
        nt.links.new(tc_r.outputs["Object"], n_r.inputs["Vector"])
        nt.links.new(n_r.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        set_sock(bsdf, ("Roughness",), roughness)

    set_sock(bsdf, ("Metallic",), metallic)
    set_sock(bsdf, ("Specular", "Specular IOR Level"), specular)
    set_sock(bsdf, ("Clearcoat", "Coat Weight"), clearcoat)
    set_sock(bsdf, ("Alpha",), alpha)
    if emission is not None and emission_strength > 0.0:
        set_sock(bsdf, ("Emission", "Emission Color"), (emission[0], emission[1], emission[2], 1.0))
        set_sock(bsdf, ("Emission Strength",), emission_strength)

    if alpha < 0.999:
        mat.blend_method = "BLEND"
        mat.shadow_method = "HASHED"

    if bump_scale is not None:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-560, -240)
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.location = (-360, -240)
        noise.inputs["Scale"].default_value = bump_scale
        noise.inputs["Detail"].default_value = bump_detail
        noise.inputs["Roughness"].default_value = 0.65
        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (-140, -240)
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = 0.008
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_textured_pbr(
    name: str,
    diff_path: Path,
    rough_path: Path | None = None,
    bump_path: Path | None = None,
    metallic: float = 0.0,
    rough_fallback: float = 0.55,
    bump_strength: float = 0.14,
    bump_distance: float = 0.006,
    use_uv: bool = True,
    tile_scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    ao_factor: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (560, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-780, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-580, 0)
    mp.inputs["Scale"].default_value = tile_scale
    nt.links.new(tc.outputs["UV" if use_uv else "Object"], mp.inputs["Vector"])

    tex_d = nt.nodes.new("ShaderNodeTexImage")
    tex_d.location = (-340, 160)
    tex_d.image = load_image(diff_path, "sRGB")
    nt.links.new(mp.outputs["Vector"], tex_d.inputs["Vector"])
    if ao_factor > 0.0:
        _attach_ao_multiply(nt, bsdf.inputs["Base Color"], tex_d.outputs["Color"], ao_factor, distance=0.25)
    else:
        nt.links.new(tex_d.outputs["Color"], bsdf.inputs["Base Color"])
    set_sock(bsdf, ("Metallic",), metallic)

    if rough_path is not None:
        tex_r = nt.nodes.new("ShaderNodeTexImage")
        tex_r.location = (-280, -40)
        tex_r.image = load_image(rough_path, "Non-Color")
        nt.links.new(mp.outputs["Vector"], tex_r.inputs["Vector"])
        nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])
    else:
        set_sock(bsdf, ("Roughness",), rough_fallback)

    if bump_path is not None:
        tex_b = nt.nodes.new("ShaderNodeTexImage")
        tex_b.location = (-280, -320)
        tex_b.image = load_image(bump_path, "Non-Color")
        nt.links.new(mp.outputs["Vector"], tex_b.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (-20, -240)
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = bump_distance
        nt.links.new(tex_b.outputs["Color"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_emissive_screen_mat(
    name: str,
    img_path: Path,
    emission_strength: float = 1.5,
    roughness: float = 0.16,
    specular: float = 0.55,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (460, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (140, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-220, 80)
    tex.image = load_image(img_path, "sRGB")
    tex.extension = "CLIP"

    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    em_sock = get_sock(bsdf, ("Emission", "Emission Color"))
    if em_sock is not None:
        nt.links.new(tex.outputs["Color"], em_sock)
    set_sock(bsdf, ("Emission Strength",), emission_strength)
    set_sock(bsdf, ("Roughness",), roughness)
    set_sock(bsdf, ("Specular", "Specular IOR Level"), specular)
    return mat


def make_cc0_pbr(
    name: str,
    base_color: tuple[float, float, float] | None = None,
    diff_path: Path | None = None,
    diff_blend_to_base: float = 0.0,
    diff_sat: float = 1.0,
    diff_val: float = 1.0,
    rough_path: Path | None = None,
    rough_range: tuple[float, float] = (0.3, 0.7),
    rough_fallback: float = 0.5,
    metal_path: Path | None = None,
    metallic: float = 0.0,
    normal_path: Path | None = None,
    normal_strength: float = 0.25,
    uv_scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    ao_factor: float = 0.0,
    specular: float = 0.5,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    set_sock(bsdf, ("Specular", "Specular IOR Level"), specular)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-920, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-720, 0)
    mp.inputs["Scale"].default_value = uv_scale
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    # Base Color (textura sRGB opcional multiplicada/mezclada por tinte + AO opcional)
    color_source: Any = None
    if diff_path is not None and diff_path.is_file():
        tex_d = nt.nodes.new("ShaderNodeTexImage")
        tex_d.location = (-460, 220)
        tex_d.image = load_image(diff_path, "sRGB")
        nt.links.new(mp.outputs["Vector"], tex_d.inputs["Vector"])
        if base_color is not None and diff_blend_to_base > 0.0:
            hsv = nt.nodes.new("ShaderNodeHueSaturation")
            hsv.location = (-260, 260)
            hsv.inputs["Saturation"].default_value = diff_sat
            hsv.inputs["Value"].default_value = diff_val
            nt.links.new(tex_d.outputs["Color"], hsv.inputs["Color"])
            mix_b = nt.nodes.new("ShaderNodeMixRGB")
            mix_b.location = (-80, 260)
            mix_b.blend_type = "MIX"
            mix_b.inputs["Fac"].default_value = diff_blend_to_base
            mix_b.inputs["Color2"].default_value = (base_color[0], base_color[1], base_color[2], 1.0)
            nt.links.new(hsv.outputs["Color"], mix_b.inputs["Color1"])
            color_source = mix_b.outputs["Color"]
        elif base_color is not None:
            tint = nt.nodes.new("ShaderNodeMixRGB")
            tint.location = (-200, 240)
            tint.blend_type = "MULTIPLY"
            tint.inputs["Fac"].default_value = 1.0
            tint.inputs["Color2"].default_value = (base_color[0], base_color[1], base_color[2], 1.0)
            nt.links.new(tex_d.outputs["Color"], tint.inputs["Color1"])
            color_source = tint.outputs["Color"]
        else:
            color_source = tex_d.outputs["Color"]
    elif base_color is not None:
        color_source = (base_color[0], base_color[1], base_color[2], 1.0)
    else:
        color_source = (0.5, 0.5, 0.5, 1.0)

    if ao_factor > 0.0:
        _attach_ao_multiply(nt, bsdf.inputs["Base Color"], color_source, ao_factor, distance=0.25)
    elif isinstance(color_source, tuple):
        set_sock(bsdf, ("Base Color",), color_source)
    else:
        nt.links.new(color_source, bsdf.inputs["Base Color"])

    # Metallic (Non-Color opcional o escalar)
    if metal_path is not None and metal_path.is_file():
        tex_m = nt.nodes.new("ShaderNodeTexImage")
        tex_m.location = (-460, -20)
        tex_m.image = load_image(metal_path, "Non-Color")
        nt.links.new(mp.outputs["Vector"], tex_m.inputs["Vector"])
        nt.links.new(tex_m.outputs["Color"], bsdf.inputs["Metallic"])
    else:
        set_sock(bsdf, ("Metallic",), metallic)

    # Roughness (Non-Color mapeado con MapRange)
    if rough_path is not None and rough_path.is_file():
        tex_r = nt.nodes.new("ShaderNodeTexImage")
        tex_r.location = (-460, -240)
        tex_r.image = load_image(rough_path, "Non-Color")
        nt.links.new(mp.outputs["Vector"], tex_r.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (-140, -200)
        mr.inputs["To Min"].default_value = rough_range[0]
        mr.inputs["To Max"].default_value = rough_range[1]
        nt.links.new(tex_r.outputs["Color"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        set_sock(bsdf, ("Roughness",), rough_fallback)

    # NormalGL (Non-Color -> ShaderNodeNormalMap)
    if normal_path is not None and normal_path.is_file():
        tex_n = nt.nodes.new("ShaderNodeTexImage")
        tex_n.location = (-460, -480)
        tex_n.image = load_image(normal_path, "Non-Color")
        nt.links.new(mp.outputs["Vector"], tex_n.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (-120, -460)
        nm.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def build_materials(tex_dir: Path) -> dict[str, bpy.types.Material]:
    pbr = tex_dir / "pbr_cc0"
    w95 = pbr / "Wood095"
    wp2 = pbr / "white_plaster_02"
    m49 = pbr / "Metal049A"
    m46 = pbr / "Metal046B"
    p12 = pbr / "Plastic012A"
    return {
        "piso_ceramico": make_textured_pbr(
            "M2_Piso_Ceramico_PBR",
            tex_dir / "m2_piso_ceramico_diff.png",
            tex_dir / "m2_piso_ceramico_rough.png",
            tex_dir / "m2_piso_ceramico_bump.png",
            bump_strength=0.14,
            bump_distance=0.005,
            ao_factor=0.14,
        ),
        "tapete": make_cc0_pbr(
            "M2_Tapete_Antiestatico",
            base_color=(0.045, 0.048, 0.052),
            rough_path=p12 / "Plastic012A_1K-JPG_Roughness.jpg",
            rough_range=(0.66, 0.84),
            metallic=0.0,
            normal_path=p12 / "Plastic012A_1K-JPG_NormalGL.jpg",
            normal_strength=0.35,
            specular=0.35,
        ),
        "antepecho": make_cc0_pbr(
            "M2_Antepecho_Blanco_Satin",
            base_color=(0.80, 0.81, 0.83),
            diff_path=wp2 / "white_plaster_02_diff_2k.jpg",
            diff_sat=0.08,
            diff_val=1.95,
            diff_blend_to_base=0.78,
            rough_path=wp2 / "white_plaster_02_rough_2k.jpg",
            rough_range=(0.46, 0.66),
            normal_path=wp2 / "white_plaster_02_nor_gl_2k.jpg",
            normal_strength=0.18,
            ao_factor=0.14,
            specular=0.45,
        ),
        "corcho": make_textured_pbr(
            "M2_Corcho_Acustico_PBR",
            tex_dir / "m2_corcho_acustico_diff.png",
            tex_dir / "m2_corcho_acustico_rough.png",
            tex_dir / "m2_corcho_acustico_bump.png",
            bump_strength=0.30,
            bump_distance=0.008,
        ),
        "alu_oscuro": make_cc0_pbr(
            "M2_Aluminio_Anodizado_Oscuro",
            base_color=(0.030, 0.036, 0.044),
            rough_path=m46 / "Metal046B_1K-JPG_Roughness.jpg",
            rough_range=(0.24, 0.40),
            metallic=0.88,
            normal_path=m46 / "Metal046B_1K-JPG_NormalGL.jpg",
            normal_strength=0.18,
        ),
        "alu_cepillado": make_cc0_pbr(
            "M2_Aluminio_Cepillado",
            diff_path=m49 / "Metal049A_1K-JPG_Color.jpg",
            metal_path=m49 / "Metal049A_1K-JPG_Metalness.jpg",
            rough_path=m49 / "Metal049A_1K-JPG_Roughness.jpg",
            rough_range=(0.20, 0.36),
            normal_path=m49 / "Metal049A_1K-JPG_NormalGL.jpg",
            normal_strength=0.20,
        ),
        "cromo": make_simple_pbr(
            "M2_Acero_Cromado", (0.76, 0.79, 0.82), roughness=0.12, metallic=0.96
        ),
        "consola_cuerpo": make_cc0_pbr(
            "M2_Consola_Cuerpo_GrisAzul",
            base_color=(0.068, 0.095, 0.128),
            rough_path=m46 / "Metal046B_1K-JPG_Roughness.jpg",
            rough_range=(0.34, 0.50),
            metallic=0.28,
            normal_path=m46 / "Metal046B_1K-JPG_NormalGL.jpg",
            normal_strength=0.20,
            ao_factor=0.16,
        ),
        "consola_top": make_cc0_pbr(
            "M2_Consola_Encimera_Grafito",
            base_color=(0.042, 0.048, 0.056),
            rough_path=p12 / "Plastic012A_1K-JPG_Roughness.jpg",
            rough_range=(0.38, 0.54),
            metallic=0.05,
            normal_path=p12 / "Plastic012A_1K-JPG_NormalGL.jpg",
            normal_strength=0.24,
            ao_factor=0.12,
        ),
        "consola_borde": make_simple_pbr(
            "M2_Consola_Borde_Ergonomico", (0.024, 0.028, 0.032), roughness=0.68, metallic=0.0, rough_var=0.04
        ),
        "madera_crema": make_cc0_pbr(
            "M2_Madera_Crema_Casillero",
            base_color=(0.92, 0.84, 0.72),
            diff_path=w95 / "Wood095_2K-JPG_Color.jpg",
            rough_path=w95 / "Wood095_2K-JPG_Roughness.jpg",
            rough_range=(0.36, 0.64),
            normal_path=w95 / "Wood095_2K-JPG_NormalGL.jpg",
            normal_strength=0.45,
            uv_scale=(0.85, 1.70, 1.0),
            ao_factor=0.18,
        ),
        "gaveta_oscura": make_cc0_pbr(
            "M2_Gaveta_Oscura_Casillero",
            base_color=(0.070, 0.080, 0.092),
            rough_path=m46 / "Metal046B_1K-JPG_Roughness.jpg",
            rough_range=(0.38, 0.56),
            metallic=0.42,
            normal_path=m46 / "Metal046B_1K-JPG_NormalGL.jpg",
            normal_strength=0.22,
        ),
        "tablero_beige": make_cc0_pbr(
            "M2_Tablero_Beige_Industrial",
            base_color=(0.45, 0.42, 0.36),
            rough_path=m46 / "Metal046B_1K-JPG_Roughness.jpg",
            rough_range=(0.30, 0.46),
            metallic=0.22,
            normal_path=m46 / "Metal046B_1K-JPG_NormalGL.jpg",
            normal_strength=0.24,
            ao_factor=0.15,
        ),
        "hvac_blanco": make_simple_pbr(
            "M2_HVAC_Blanco_Comercial", (0.72, 0.75, 0.78), roughness=0.34, metallic=0.05, rough_var=0.04
        ),
        "extintor_rojo": make_simple_pbr(
            "M2_Extintor_Rojo_Gloss", (0.48, 0.018, 0.018), roughness=0.18, metallic=0.18, clearcoat=0.6
        ),
        "goma_negra": make_simple_pbr(
            "M2_Goma_Negra_Mate", (0.020, 0.022, 0.024), roughness=0.78, metallic=0.0, rough_var=0.05
        ),
        "parasol": make_simple_pbr(
            "M2_Parasol_Antirreflejo", (0.022, 0.026, 0.030), roughness=0.36, metallic=0.25, alpha=0.58
        ),
        "led_verde": make_simple_pbr("M2_LED_Verde", (0.10, 0.92, 0.35), roughness=0.2),
        "led_ambar": make_simple_pbr("M2_LED_Ambar", (0.98, 0.65, 0.10), roughness=0.2),
        "led_rojo": make_simple_pbr("M2_LED_Rojo", (0.95, 0.12, 0.10), roughness=0.2),
        "pluma_roja": make_simple_pbr("M2_Pluma_Roja", (0.62, 0.05, 0.05), roughness=0.25),
        "pluma_azul": make_simple_pbr("M2_Pluma_Azul", (0.05, 0.18, 0.58), roughness=0.25),
        "papel_blanco": make_simple_pbr("M2_Papel_Blanco", (0.86, 0.85, 0.80), roughness=0.82),
        "lente_aldis": make_simple_pbr(
            "M2_Lente_Aldis_Emisivo", (0.78, 0.84, 0.90), roughness=0.04, metallic=0.15, clearcoat=1.0, emission=(0.75, 0.86, 0.95), emission_strength=0.14
        ),
        "scr_radar": make_emissive_screen_mat("M2_Pantalla_Radar_SVBC", tex_dir / "m2_pantalla_radar_svbc.png", 1.55, 0.15),
        "scr_atm": make_emissive_screen_mat("M2_Pantalla_ATM_Vuelos", tex_dir / "m2_pantalla_atm_vuelos.png", 1.45, 0.15),
        "scr_meteo": make_emissive_screen_mat("M2_Pantalla_Meteo_AWOS", tex_dir / "m2_pantalla_meteo_awos.png", 1.50, 0.15),
        "scr_vccs": make_emissive_screen_mat("M2_Panel_VCCS_Touch", tex_dir / "m2_panel_vccs.png", 1.35, 0.16),
        "scr_relojes": make_emissive_screen_mat("M2_Relojes_UTC_Meteo", tex_dir / "m2_relojes_utc_meteo.png", 1.75, 0.14, specular=0.60),
        "scr_techo_meteo": make_emissive_screen_mat("M2_Pantalla_Techo_AWOS", tex_dir / "m2_techo_meteo_der.png", 1.75, 0.14, specular=0.60),
        "scr_salida": make_emissive_screen_mat("M2_Letrero_Salida_Emisivo", tex_dir / "m2_letrero_salida.png", 2.40, 0.25),
        "cartelera": make_textured_pbr("M2_Cartelera_Corcho_ATC", tex_dir / "m2_cartelera_corcho_atc.png", rough_fallback=0.86),
        "cartelera_sim": make_textured_pbr("M2_Cartelera_Corcho_Sim", tex_dir / "m2_cartelera_corcho_sur.png", rough_fallback=0.86),
        "fichas": make_textured_pbr("M2_Fichas_Vuelo_Papel", tex_dir / "m2_fichas_vuelo.png", rough_fallback=0.78),
        "etiqueta_elec": make_textured_pbr("M2_Tablero_Etiqueta", tex_dir / "m2_tablero_electrico_etiqueta.png", rough_fallback=0.52),
        "senal_ext": make_textured_pbr("M2_Extintor_Senal", tex_dir / "m2_extintor_senal.png", rough_fallback=0.45),
        # Sistema dual MODO REAL <-> MODO SIMULADOR 360° (ALR frontal + blackout 100% opaco)
        "sim_proj_w": make_emissive_screen_mat("M2_Sim_Pantalla_Oeste_ALR", tex_dir / "m2_sim_panoramica_oeste.png", 1.35, 0.68, specular=0.20),
        "sim_proj_n": make_emissive_screen_mat("M2_Sim_Pantalla_Norte_ALR", tex_dir / "m2_sim_panoramica_norte.png", 1.35, 0.68, specular=0.20),
        "sim_proj_e": make_emissive_screen_mat("M2_Sim_Pantalla_Este_ALR", tex_dir / "m2_sim_panoramica_este.png", 1.35, 0.68, specular=0.20),
        "sim_blackout_ext": make_simple_pbr("M2_Sim_Blackout_Exterior", (0.010, 0.011, 0.013), roughness=0.88, specular=0.16, bump_scale=180.0, bump_strength=0.03),
        "sim_blackout_int": make_simple_pbr("M2_Sim_Blackout_Interior", (0.010, 0.011, 0.013), roughness=0.88, specular=0.16, bump_scale=180.0, bump_strength=0.03),
        "sim_panel_ctrl": make_emissive_screen_mat("M2_Sim_Panel_Control_Touch", tex_dir / "m2_panel_control_sim.png", 1.35, 0.16, specular=0.55),
        # Proyectores Epson EB-810E (tiro ultracorto 0.16:1)
        "eb810e_chasis": make_simple_pbr("M2_EB810E_Chasis_Blanco", (0.78, 0.80, 0.82), roughness=0.30, metallic=0.06, clearcoat=0.15),
        "eb810e_optica_off": make_simple_pbr("M2_EB810E_Optica_Oscura", (0.018, 0.024, 0.036), roughness=0.08, metallic=0.25, clearcoat=0.90),
        "eb810e_laser_on": make_simple_pbr("M2_EB810E_Laser_Activo", (0.72, 0.88, 1.0), roughness=0.05, metallic=0.10, emission=(0.78, 0.90, 1.0), emission_strength=3.6),
        # Sillas replegables murales para evaluadores
        "eval_tapiz": make_cc0_pbr(
            "M2_Silla_Eval_Tapiz_Oscuro",
            base_color=(0.048, 0.056, 0.072),
            rough_path=p12 / "Plastic012A_1K-JPG_Roughness.jpg",
            rough_range=(0.72, 0.88),
            normal_path=p12 / "Plastic012A_1K-JPG_NormalGL.jpg",
            normal_strength=0.28,
            ao_factor=0.16,
        ),
    }


def boost_led_materials(mats: dict[str, bpy.types.Material]) -> None:
    for key, col, strength in (
        ("led_verde", (0.12, 0.96, 0.38, 1.0), 3.8),
        ("led_ambar", (1.0, 0.68, 0.12, 1.0), 3.4),
        ("led_rojo", (0.98, 0.12, 0.10, 1.0), 3.5),
    ):
        bsdf = get_bsdf(mats[key])
        if bsdf:
            em = get_sock(bsdf, ("Emission", "Emission Color"))
            if em is not None:
                em.default_value = col
            set_sock(bsdf, ("Emission Strength",), strength)


# ==============================================================================
# UTILIDADES GEOMÉTRICAS BMESH
# ==============================================================================
def finish_obj(
    bm: bmesh.types.BMesh,
    name: str,
    col: bpy.types.Collection,
    mats_list: list[bpy.types.Material],
    smooth: bool = False,
    auto_smooth_deg: float = 35.0,
    recalc_normals: bool = True,
) -> bpy.types.Object:
    if recalc_normals:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for m in mats_list:
        mesh.materials.append(m)
    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = math.radians(auto_smooth_deg)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def bm_add_box(
    bm: bmesh.types.BMesh,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat_idx: int = 0,
    bevel: float = 0.0,
    bevel_segs: int = 2,
    matrix: Matrix | None = None,
) -> list[bmesh.types.BMFace]:
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    dx, dy, dz = max(1e-4, x1 - x0), max(1e-4, y1 - y0), max(1e-4, z1 - z0)
    m = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((dx, dy, dz, 1.0))
    if matrix is not None:
        m = matrix @ m
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    verts = ret["verts"]
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
    if bevel > 0.0:
        edges = list({e for f in faces for e in f.edges})
        b_ret = bmesh.ops.bevel(
            bm, geom=edges, offset=bevel, segments=bevel_segs, affect="EDGES", clamp_overlap=True
        )
        new_faces = set(b_ret.get("faces", [])) | {f for v in b_ret.get("verts", []) for f in v.link_faces}
        faces = [f for f in (set(faces) | new_faces) if f.is_valid]
        for f in faces:
            f.material_index = mat_idx
    return [f for f in faces if f.is_valid]


def bm_add_cyl(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    r0: float,
    r1: float | None = None,
    segs: int = 16,
    mat_idx: int = 0,
    cap_ends: bool = True,
) -> None:
    if r1 is None:
        r1 = r0
    vec = p1 - p0
    length = vec.length
    if length < 1e-5:
        return
    z_axis = vec.normalized()
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(z_axis)
    mid = 0.5 * (p0 + p1)
    m = Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=segs,
        radius1=r0,
        radius2=r1,
        depth=length,
        matrix=m,
    )
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx


def bm_add_loft_profiles(
    bm: bmesh.types.BMesh,
    rings: list[list[Vector]],
    mat_idx: int = 0,
    seg_mat_idxs: list[int] | None = None,
    cap_start: bool = True,
    cap_end: bool = True,
    matrix: Matrix | None = None,
) -> None:
    n_r = len(rings)
    if n_r < 2:
        return
    n_p = len(rings[0])
    v_rings: list[list[bmesh.types.BMVert]] = []
    for ring in rings:
        if matrix is not None:
            v_rings.append([bm.verts.new(matrix @ p) for p in ring])
        else:
            v_rings.append([bm.verts.new(p) for p in ring])
    for i in range(n_r - 1):
        r0, r1 = v_rings[i], v_rings[i + 1]
        m_i = seg_mat_idxs[i] if seg_mat_idxs is not None else mat_idx
        for j in range(n_p):
            jn = (j + 1) % n_p
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.material_index = m_i
    if cap_start:
        f0 = bm.faces.new(list(reversed(v_rings[0])))
        f0.material_index = seg_mat_idxs[0] if seg_mat_idxs is not None else mat_idx
    if cap_end:
        f1 = bm.faces.new(v_rings[-1])
        f1.material_index = seg_mat_idxs[-1] if seg_mat_idxs is not None else mat_idx


def bm_add_uv_quad(
    bm: bmesh.types.BMesh,
    uv_layer: Any,
    bl: Vector,
    br: Vector,
    tr: Vector,
    tl: Vector,
    mat_idx: int,
    uv_coords: tuple[tuple[float, float], ...] = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
) -> bmesh.types.BMFace:
    verts = [bm.verts.new(p) for p in (bl, br, tr, tl)]
    f = bm.faces.new(verts)
    f.material_index = mat_idx
    for loop, uv in zip(f.loops, uv_coords):
        loop[uv_layer].uv = uv
    return f


def bm_add_box_world_uv(
    bm: bmesh.types.BMesh,
    uv_layer: Any,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    tile_m: float,
    mat_idx: int = 0,
) -> None:
    faces = bm_add_box(bm, x0, x1, y0, y1, z0, z1, mat_idx=mat_idx)
    for f in faces:
        f.normal_update()
        n = f.normal
        for loop in f.loops:
            co = loop.vert.co
            if abs(n.z) > 0.7:
                loop[uv_layer].uv = (co.x / tile_m, co.y / tile_m)
            elif abs(n.x) > 0.7:
                loop[uv_layer].uv = (co.y / tile_m, co.z / tile_m)
            else:
                loop[uv_layer].uv = (co.x / tile_m, co.z / tile_m)


def bm_assign_world_box_uvs(
    bm: bmesh.types.BMesh,
    tile_m: float = 1.0,
    skip_mat_idxs: tuple[int, ...] = (),
) -> None:
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        if f.material_index in skip_mat_idxs:
            continue
        f.normal_update()
        n = f.normal
        for loop in f.loops:
            co = loop.vert.co
            if abs(n.z) > 0.7:
                loop[uv_layer].uv = (co.x / tile_m, co.y / tile_m)
            elif abs(n.x) > 0.7:
                loop[uv_layer].uv = (co.y / tile_m, co.z / tile_m)
            else:
                loop[uv_layer].uv = (co.x / tile_m, co.z / tile_m)


# ==============================================================================
# IMPORTACIÓN, SANITIZACIÓN, REESCALADO Y DEDUPLICACIÓN DE ASSETS 3D REALES
# ==============================================================================
def _image_raw_bytes(img: bpy.types.Image) -> bytes | None:
    if img.packed_file is not None:
        return bytes(img.packed_file.data)
    fp = bpy.path.abspath(img.filepath)
    if fp and Path(fp).is_file():
        return Path(fp).read_bytes()
    return None


def _socket_uses_channel_pack_ao(bsdf: bpy.types.Node, tex_node: bpy.types.Node) -> bool:
    """Detecta mapas glTF ARM/ORM (Non-Color) conectados a Base Color vía Multiply AO."""
    nt = bsdf.id_data
    base_sock = bsdf.inputs.get("Base Color")
    if base_sock is None or not base_sock.is_linked:
        return False
    # BFS hacia atrás desde tex_node siguiendo salidas -> entradas de Mix MULTIPLY Color2
    visited = set()
    stack = [tex_node]
    reached_base = False
    has_separate = False
    while stack:
        cur = stack.pop()
        if cur in visited:
            continue
        visited.add(cur)
        if cur.type in ("SEPRGB", "SEPARATE_COLOR"):
            has_separate = True
        for out_s in cur.outputs:
            for lk in out_s.links:
                to_n = lk.to_node
                to_s = lk.to_socket
                if to_n == bsdf and to_s.name == "Base Color":
                    reached_base = True
                elif to_n.type in ("MIX_RGB", "MIX") and getattr(to_n, "blend_type", "") == "MULTIPLY":
                    # Solo rama AO (Color2 / B)
                    if to_s.name in ("Color2", "B"):
                        stack.append(to_n)
                elif to_n.type in ("SEPRGB", "SEPARATE_COLOR", "MATH", "MAP_RANGE"):
                    stack.append(to_n)
    return reached_base and has_separate


def _collect_tex_nodes_for_socket(socket: Any, visited: set[Any] | None = None) -> list[bpy.types.Node]:
    if visited is None:
        visited = set()
    nodes: list[bpy.types.Node] = []
    if socket is None or not socket.is_linked:
        return nodes
    for link in socket.links:
        node = link.from_node
        if node in visited:
            continue
        visited.add(node)
        if node.type == "TEX_IMAGE":
            nodes.append(node)
            continue
        for inp in node.inputs:
            if inp.is_linked and inp.name not in ("Vector",):
                nodes.extend(_collect_tex_nodes_for_socket(inp, visited))
    return nodes


def downscale_image_if_needed(img: bpy.types.Image, max_px: int, cache_dir: Path) -> None:
    w, h = img.size[0], img.size[1]
    if w <= 0 or h <= 0 or max(w, h) <= max_px:
        return
    raw = _image_raw_bytes(img)
    if not raw:
        return

    orig_cs = img.colorspace_settings.name
    cache_dir.mkdir(parents=True, exist_ok=True)
    safe_stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in Path(img.name).stem)
    tmp_in = cache_dir / f"_{safe_stem}_src.bin"
    out_path = cache_dir / f"{safe_stem}_{max_px}.jpg"
    tmp_in.write_bytes(raw)
    try:
        py_code = (
            "import sys; from PIL import Image; "
            "src, dst, mpx = sys.argv[1], sys.argv[2], int(sys.argv[3]); "
            "im = Image.open(src); "
            "im = im.convert('RGB') if im.mode not in ('RGB', 'L') else im; "
            "w, h = im.size; s = mpx / float(max(w, h)); "
            "im = im.resize((max(1, round(w*s)), max(1, round(h*s))), Image.LANCZOS); "
            "im.save(dst, 'JPEG', quality=92, optimize=True)"
        )
        subprocess.run(["python3", "-c", py_code, str(tmp_in), str(out_path), str(max_px)], check=True)
    finally:
        tmp_in.unlink(missing_ok=True)

    img.filepath = str(out_path)
    img.filepath_raw = str(out_path)
    if img.packed_file is not None:
        img.unpack(method="REMOVE")
    img.filepath = str(out_path)
    img.filepath_raw = str(out_path)
    img.reload()
    img.colorspace_settings.name = orig_cs
    img.pack()
    print(f"  [tex-resize] {img.name}: {w}x{h} -> {img.size[0]}x{img.size[1]} ({orig_cs})")


def localize_extinguisher_texture(src_path: Path, out_path: Path) -> Path:
    """Reemplaza el texto coreano de la textura CC0 por rotulación técnica SVBC/IUAC en español (vía python3/PIL)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    py_code = r"""
import sys
from PIL import Image, ImageDraw, ImageFont
src, dst = sys.argv[1], sys.argv[2]
im = Image.open(src).convert("RGB")
draw = ImageDraw.Draw(im)
try:
    font_lg = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 40)
    font_md = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
    font_sm = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 11)
    font_xs = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 9)
except OSError:
    font_lg = font_md = font_sm = font_xs = ImageFont.load_default()
draw.rectangle((12, 18, 322, 118), fill=(116, 26, 21))
draw.line((18, 22, 316, 22), fill=(212, 206, 200), width=3)
draw.line((18, 112, 316, 112), fill=(212, 206, 200), width=3)
draw.text((167, 67), "EXTINTOR", fill=(230, 226, 220), font=font_lg, anchor="mm")
draw.rectangle((192, 598, 434, 689), fill=(238, 238, 235), outline=(140, 140, 138), width=2)
draw.rectangle((194, 600, 432, 622), fill=(176, 28, 24))
draw.text((313, 611), "EXTINTOR CO2 / ABC  ·  4.5 kg", fill=(250, 250, 248), font=font_xs, anchor="mm")
draw.rectangle((194, 623, 308, 666), fill=(24, 62, 128))
draw.text((251, 637), "IUAC - TWR", fill=(245, 248, 255), font=font_md, anchor="mm")
draw.text((251, 654), "SVBC · PISO 3", fill=(210, 224, 244), font=font_sm, anchor="mm")
draw.text((370, 634), "CLASE A · B · C", fill=(32, 34, 38), font=font_xs, anchor="mm")
draw.text((370, 647), "1. Quitar pasador", fill=(55, 58, 64), font=font_sm, anchor="mm")
draw.text((370, 659), "2. Presionar gatillo", fill=(55, 58, 64), font=font_sm, anchor="mm")
draw.rectangle((194, 669, 432, 687), fill=(224, 224, 218))
draw.text((313, 678), "INSPECCIÓN VIGENTE · USO AERONÁUTICO", fill=(40, 44, 50), font=font_xs, anchor="mm")
im.save(dst, "JPEG", quality=93, optimize=True)
"""
    subprocess.run(["python3", "-c", py_code, str(src_path), str(out_path)], check=True)
    return out_path


def sanitize_asset_materials(
    mesh: bpy.types.Mesh,
    asset_tag: str,
    max_tex_px: int,
    resized_dir: Path,
) -> None:
    non_color_tokens = ("rough", "metal", "nor", "normal", "bump", "height", "alpha", "orm", "arm", "ao")
    for idx, mat in enumerate(mesh.materials):
        if mat is None:
            continue
        if not mat.name.startswith("M2_Asset_"):
            mat.name = f"M2_Asset_{asset_tag}_{mat.name}"
        if not mat.use_nodes or mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        bsdf = get_bsdf(mat)
        if bsdf is None:
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
            if out is None:
                out = nt.nodes.new("ShaderNodeOutputMaterial")
            nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        for sock_name, expected_cs in (
            ("Roughness", "Non-Color"),
            ("Metallic", "Non-Color"),
            ("Normal", "Non-Color"),
            ("Alpha", "Non-Color"),
        ):
            sock = bsdf.inputs.get(sock_name)
            if sock is None or not sock.is_linked:
                continue
            for node in _collect_tex_nodes_for_socket(sock):
                if node.image is None:
                    continue
                if sock_name == "Alpha" and node.outputs["Alpha"].is_linked and not node.outputs["Color"].is_linked:
                    continue
                if sock_name == "Alpha" and any(lk.to_node == bsdf and lk.to_socket.name == "Alpha" for lk in node.outputs["Alpha"].links):
                    continue
                node.image.colorspace_settings.name = expected_cs

        for sock_name in ("Base Color", "Emission", "Emission Color"):
            sock = bsdf.inputs.get(sock_name)
            if sock is None or not sock.is_linked:
                continue
            for node in _collect_tex_nodes_for_socket(sock):
                if node.image is None:
                    continue
                nm_low = node.image.name.lower()
                if sock_name == "Base Color" and (
                    _socket_uses_channel_pack_ao(bsdf, node)
                    or any(tok in nm_low for tok in ("_arm", "_orm", "metal-", "ao_"))
                ):
                    node.image.colorspace_settings.name = "Non-Color"
                elif any(tok in nm_low for tok in non_color_tokens) and "diff" not in nm_low and "color" not in nm_low and "clr" not in nm_low:
                    node.image.colorspace_settings.name = "Non-Color"
                else:
                    node.image.colorspace_settings.name = "sRGB"

        # Redimensionar y empaquetar imágenes externas que excedan max_tex_px
        for node in nt.nodes:
            if node.type == "TEX_IMAGE" and node.image is not None:
                downscale_image_if_needed(node.image, max_tex_px, resized_dir)
                if node.image.source == "FILE" and node.image.packed_file is None:
                    fp = bpy.path.abspath(node.image.filepath)
                    if fp and Path(fp).is_file():
                        node.image.pack()


def import_real_asset_mesh(
    asset_path: Path,
    mesh_name: str,
    asset_tag: str,
    resized_dir: Path,
    include_objects: list[str] | None = None,
    exclude_objects: list[str] | None = None,
    pre_rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: float | None = None,
    target_height: float | None = None,
    max_tex_px: int = 1024,
    auto_smooth_deg: float = 48.0,
) -> bpy.types.Mesh:
    """Importa un modelo real (.blend/.gltf/.glb), recorta SUBSURF<=1, normaliza origen abajo-centro y sanitiza PBR."""
    assert asset_path.is_file(), f"Asset 3D no encontrado: {asset_path}"
    ext = asset_path.suffix.lower()
    prev_objs = set(bpy.data.objects)
    prev_cols = set(bpy.data.collections)
    imported_meshes: list[bpy.types.Object] = []

    inc_set = {s.strip() for s in include_objects} if include_objects is not None else None
    exc_set = {s.strip() for s in exclude_objects} if exclude_objects is not None else set()

    def _keep_obj(name: str) -> bool:
        nm_s = name.strip()
        if nm_s in exc_set or name in exc_set:
            return False
        if inc_set is not None:
            return (name in inc_set) or (nm_s in inc_set)
        return True

    if ext == ".blend":
        with bpy.data.libraries.load(str(asset_path), link=False) as (df, dt):
            if inc_set is not None or exc_set:
                wanted = [nm for nm in df.objects if _keep_obj(nm)]
                assert wanted, f"{asset_path.name} sin objetos tras filtrar include/exclude; disponibles: {list(df.objects)}"
                dt.objects = wanted
            else:
                dt.objects = list(df.objects)
        for obj in dt.objects:
            if obj is None:
                continue
            bpy.context.scene.collection.objects.link(obj)
            if obj.type == "MESH" and _keep_obj(obj.name):
                imported_meshes.append(obj)
    elif ext in (".gltf", ".glb"):
        bpy.ops.import_scene.gltf(filepath=str(asset_path))
        new_objs = [o for o in bpy.data.objects if o not in prev_objs]
        for obj in new_objs:
            if obj.type == "MESH" and _keep_obj(obj.name):
                imported_meshes.append(obj)
    else:
        raise ValueError(f"Extensión de asset no soportada: {asset_path}")

    assert imported_meshes, f"No se importaron mallas válidas de {asset_path}"

    # Eliminar SUBSURF excesivo (quitar en mallas ya densas >=4000 polys; si no <=1)
    for obj in imported_meshes:
        raw_polys = len(obj.data.polygons)
        if any(m.type == "WEIGHTED_NORMAL" for m in obj.modifiers):
            obj.data.use_auto_smooth = True
        for mod in list(obj.modifiers):
            if mod.type == "SUBSURF":
                if raw_polys >= 4000:
                    print(f"  [subsurf-drop] {asset_tag}/{obj.name} ({raw_polys} raw polys): SUBSURF eliminado")
                    obj.modifiers.remove(mod)
                else:
                    mod.levels = min(mod.levels, 1)
                    mod.render_levels = min(mod.render_levels, 1)

    # Combinar todas las partes evaluadas en un solo BMesh preservando materiales y UVs
    depsgraph = bpy.context.evaluated_depsgraph_get()
    comb_bm = bmesh.new()
    comb_mats: list[bpy.types.Material] = []
    mat_map: dict[str, int] = {}

    for obj in imported_meshes:
        ev = obj.evaluated_get(depsgraph)
        me = ev.to_mesh()
        if len(me.polygons) == 0:
            ev.to_mesh_clear()
            continue
        # Mapear slots de materiales al mesh combinado
        slot_remap: dict[int, int] = {}
        for s_idx, slot in enumerate(obj.material_slots):
            m = slot.material
            if m is None:
                slot_remap[s_idx] = 0
                continue
            if m.name not in mat_map:
                mat_map[m.name] = len(comb_mats)
                comb_mats.append(m)
            slot_remap[s_idx] = mat_map[m.name]

        bm_part = bmesh.new()
        bm_part.from_mesh(me)
        bmesh.ops.transform(bm_part, matrix=obj.matrix_world, verts=bm_part.verts)
        for f in bm_part.faces:
            f.material_index = slot_remap.get(f.material_index, 0)
        tmp_me = bpy.data.meshes.new(f"_tmp_{asset_tag}_{obj.name}")
        bm_part.to_mesh(tmp_me)
        bm_part.free()
        if tmp_me.uv_layers:
            tmp_me.uv_layers[0].name = "UVMap"
        comb_bm.from_mesh(tmp_me)
        bpy.data.meshes.remove(tmp_me)
        ev.to_mesh_clear()

    # Limpiar objetos y colecciones temporales creados durante la importación
    for obj in list(bpy.data.objects):
        if obj not in prev_objs:
            bpy.data.objects.remove(obj, do_unlink=True)
    for col in list(bpy.data.collections):
        if col not in prev_cols:
            bpy.data.collections.remove(col, do_unlink=True)

    # Pre-rotación opcional (ej. acostar carpeta o girar extintor)
    if any(abs(a) > 1e-4 for a in pre_rot_deg):
        rmat = Euler(tuple(math.radians(a) for a in pre_rot_deg), "XYZ").to_matrix().to_4x4()
        bmesh.ops.transform(comb_bm, matrix=rmat, verts=comb_bm.verts)

    # Normalizar origen al centro de la base (min_z -> 0, center_xy -> 0)
    xs = [v.co.x for v in comb_bm.verts]
    ys = [v.co.y for v in comb_bm.verts]
    zs = [v.co.z for v in comb_bm.verts]
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    min_z = min(zs)
    dz = max(1e-6, max(zs) - min_z)
    bmesh.ops.transform(comb_bm, matrix=Matrix.Translation((-cx, -cy, -min_z)), verts=comb_bm.verts)

    sf = 1.0
    if target_height is not None:
        sf = target_height / dz
    elif scale is not None:
        sf = scale
    if abs(sf - 1.0) > 1e-6:
        bmesh.ops.transform(comb_bm, matrix=Matrix.Scale(sf, 4), verts=comb_bm.verts)

    mesh = bpy.data.meshes.new(mesh_name)
    comb_bm.to_mesh(mesh)
    comb_bm.free()
    for m in comb_mats:
        mesh.materials.append(m)
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(auto_smooth_deg)
    mesh.update()

    sanitize_asset_materials(mesh, asset_tag, max_tex_px, resized_dir)
    n_verts = len(mesh.vertices)
    n_polys = len(mesh.polygons)
    vcos = [v.co for v in mesh.vertices]
    dims = [max(p[i] for p in vcos) - min(p[i] for p in vcos) for i in range(3)]
    print(f"[asset] {mesh_name} <- {asset_path.name}: {n_polys} polys, {n_verts} verts, dims={[round(d, 3) for d in dims]} m")
    return mesh


def _project_planar_screen_uvs(mesh: bpy.types.Mesh, mat_name_substr: str, normal_axis: str = "-Y") -> int:
    """Proyecta UVs derechos [0,1]x[0,1] sobre el slot LCD que contiene `mat_name_substr`."""
    needle = mat_name_substr.lower()
    scr_slot = next(
        (i for i, m in enumerate(mesh.materials) if m is not None and needle in m.name.lower()),
        -1,
    )
    assert scr_slot >= 0, f"{mesh.name}: no se encontró material con '{mat_name_substr}'; slots={[m.name if m else None for m in mesh.materials]}"
    uv_layer = mesh.uv_layers.get("UVMap") or mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
    polys = [p for p in mesh.polygons if p.material_index == scr_slot]
    assert polys, f"{mesh.name}: slot LCD {scr_slot} no tiene polígonos"
    xs = [mesh.vertices[vi].co.x for p in polys for vi in p.vertices]
    zs = [mesh.vertices[vi].co.z for p in polys for vi in p.vertices]
    xmin, xmax = min(xs), max(xs)
    zmin, zmax = min(zs), max(zs)
    dx = max(1e-6, xmax - xmin)
    dz = max(1e-6, zmax - zmin)
    for p in polys:
        for li in p.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            u = (co.x - xmin) / dx
            if normal_axis == "+Y":
                u = 1.0 - u
            v = (co.z - zmin) / dz
            uv_layer.data[li].uv = (u, v)
    mesh.update()
    return scr_slot


def place_asset_instance(
    col: bpy.types.Collection,
    name: str,
    mesh: bpy.types.Mesh,
    location: tuple[float, float, float],
    yaw_deg: float = 0.0,
    rot_deg: tuple[float, float, float] | None = None,
) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(location)
    if rot_deg is not None:
        obj.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")
    else:
        obj.rotation_euler = Euler((0.0, 0.0, math.radians(yaw_deg)), "XYZ")
    col.objects.link(obj)
    return obj


def deduplicate_images_sha256() -> int:
    """Deduplica imágenes idénticas por (SHA-256, colorspace) y purga datablocks huérfanos."""
    seen: dict[tuple[str, str], bpy.types.Image] = {}
    remaps: dict[bpy.types.Image, bpy.types.Image] = {}
    for img in list(bpy.data.images):
        if img.type in ("RENDER_RESULT", "COMPOSITING") or img.name in ("Render Result", "Viewer Node"):
            continue
        raw = _image_raw_bytes(img)
        if not raw:
            continue
        key = (hashlib.sha256(raw).hexdigest(), img.colorspace_settings.name)
        if key in seen:
            remaps[img] = seen[key]
        else:
            seen[key] = img

    if remaps:
        for mat in bpy.data.materials:
            if not mat.use_nodes or mat.node_tree is None:
                continue
            for node in mat.node_tree.nodes:
                if node.type == "TEX_IMAGE" and node.image in remaps:
                    node.image = remaps[node.image]
        for dup in remaps:
            bpy.data.images.remove(dup, do_unlink=True)

    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    print(f"[dedup] Imágenes deduplicadas por SHA-256: {len(remaps)} eliminadas | únicas={len(seen)}")
    return len(remaps)


def add_framed_board(
    col: bpy.types.Collection,
    name: str,
    center: Vector,
    width: float,
    height: float,
    thickness: float,
    normal_dir: str,
    mat_face: bpy.types.Material,
    mat_frame: bpy.types.Material,
    frame_w: float = 0.025,
    frame_d: float = 0.022,
    uv_coords: tuple[tuple[float, float], ...] = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
    mat_back: bpy.types.Material | None = None,
) -> bpy.types.Object:
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    hw, hh = 0.5 * width, 0.5 * height
    back_idx = 2 if mat_back is not None else 0

    if normal_dir == "+X":
        # Backing face at center.x, protruding toward +X
        x0, x1 = center.x, center.x + thickness
        bm_add_box(bm, x0, x1, center.y - hw, center.y + hw, center.z - hh, center.z + hh, mat_idx=back_idx, bevel=0.002)
        xf = center.x + frame_d
        bm_add_box(bm, x0, xf, center.y - hw, center.y + hw, center.z + hh - frame_w, center.z + hh, mat_idx=0, bevel=0.003)
        bm_add_box(bm, x0, xf, center.y - hw, center.y + hw, center.z - hh, center.z - hh + frame_w, mat_idx=0, bevel=0.003)
        bm_add_box(bm, x0, xf, center.y - hw, center.y - hw + frame_w, center.z - hh + frame_w, center.z + hh - frame_w, mat_idx=0, bevel=0.003)
        bm_add_box(bm, x0, xf, center.y + hw - frame_w, center.y + hw, center.z - hh + frame_w, center.z + hh - frame_w, mat_idx=0, bevel=0.003)
        xq = x1 + 0.002
        bm_add_uv_quad(
            bm, uv,
            Vector((xq, center.y - (hw - frame_w), center.z - (hh - frame_w))),
            Vector((xq, center.y + (hw - frame_w), center.z - (hh - frame_w))),
            Vector((xq, center.y + (hw - frame_w), center.z + (hh - frame_w))),
            Vector((xq, center.y - (hw - frame_w), center.z + (hh - frame_w))),
            mat_idx=1, uv_coords=uv_coords,
        )
    elif normal_dir == "-X":
        x0, x1 = center.x - thickness, center.x
        bm_add_box(bm, x0, x1, center.y - hw, center.y + hw, center.z - hh, center.z + hh, mat_idx=back_idx, bevel=0.002)
        xf = center.x - frame_d
        bm_add_box(bm, xf, x1, center.y - hw, center.y + hw, center.z + hh - frame_w, center.z + hh, mat_idx=0, bevel=0.003)
        bm_add_box(bm, xf, x1, center.y - hw, center.y + hw, center.z - hh, center.z - hh + frame_w, mat_idx=0, bevel=0.003)
        bm_add_box(bm, xf, x1, center.y - hw, center.y - hw + frame_w, center.z - hh + frame_w, center.z + hh - frame_w, mat_idx=0, bevel=0.003)
        bm_add_box(bm, xf, x1, center.y + hw - frame_w, center.y + hw, center.z - hh + frame_w, center.z + hh - frame_w, mat_idx=0, bevel=0.003)
        xq = x0 - 0.002
        bm_add_uv_quad(
            bm, uv,
            Vector((xq, center.y + (hw - frame_w), center.z - (hh - frame_w))),
            Vector((xq, center.y - (hw - frame_w), center.z - (hh - frame_w))),
            Vector((xq, center.y - (hw - frame_w), center.z + (hh - frame_w))),
            Vector((xq, center.y + (hw - frame_w), center.z + (hh - frame_w))),
            mat_idx=1, uv_coords=uv_coords,
        )
    elif normal_dir == "+Y":
        y0, y1 = center.y, center.y + thickness
        bm_add_box(bm, center.x - hw, center.x + hw, y0, y1, center.z - hh, center.z + hh, mat_idx=back_idx, bevel=0.002)
        yf = center.y + frame_d
        bm_add_box(bm, center.x - hw, center.x + hw, y0, yf, center.z + hh - frame_w, center.z + hh, mat_idx=0, bevel=0.003)
        bm_add_box(bm, center.x - hw, center.x + hw, y0, yf, center.z - hh, center.z - hh + frame_w, mat_idx=0, bevel=0.003)
        bm_add_box(bm, center.x - hw, center.x - hw + frame_w, y0, yf, center.z - hh + frame_w, center.z + hh - frame_w, mat_idx=0, bevel=0.003)
        bm_add_box(bm, center.x + hw - frame_w, center.x + hw, y0, yf, center.z - hh + frame_w, center.z + hh - frame_w, mat_idx=0, bevel=0.003)
        yq = y1 + 0.002
        bm_add_uv_quad(
            bm, uv,
            Vector((center.x + (hw - frame_w), yq, center.z - (hh - frame_w))),
            Vector((center.x - (hw - frame_w), yq, center.z - (hh - frame_w))),
            Vector((center.x - (hw - frame_w), yq, center.z + (hh - frame_w))),
            Vector((center.x + (hw - frame_w), yq, center.z + (hh - frame_w))),
            mat_idx=1, uv_coords=uv_coords,
        )
    else:
        raise ValueError(f"normal_dir no soportado: {normal_dir}")

    bm_assign_world_box_uvs(bm, tile_m=0.60, skip_mat_idxs=(1,))
    mats_out = [mat_frame, mat_face] + ([mat_back] if mat_back is not None else [])
    return finish_obj(bm, name, col, mats_out, smooth=False)


# ==============================================================================
# CONSTRUCCIÓN POR BLOQUES ARQUITECTÓNICOS Y DE MOBILIARIO
# ==============================================================================
def build_shell_finishes(col: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> None:
    # 1. Piso cerámico técnico 40x40 cm (Z = 13.181..13.190) — 1.60 m por hoja 4x4
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    bm_add_box_world_uv(bm, uv, -4.968, -1.132, 28.432, 32.218, 13.181, 13.190, tile_m=1.60, mat_idx=0)
    bm_add_box_world_uv(bm, uv, -5.028, -4.968, 28.432, 29.208, 13.181, 13.190, tile_m=1.60, mat_idx=0)
    finish_obj(bm, "M2_Piso_Ceramico_Tecnico", col, [mats["piso_ceramico"]], smooth=False)

    # 2. Tapete antiestático ergonómico ampliado bajo estaciones ATC
    bm = bmesh.new()
    bm_add_box(bm, -4.22, -1.88, 30.22, 31.24, 13.190, 13.197, mat_idx=0, bevel=0.005, bevel_segs=2)
    bm_assign_world_box_uvs(bm, tile_m=0.50)
    finish_obj(bm, "M2_Tapete_Antiestatico_ATC", col, [mats["tapete"]], smooth=False)

    # 3. Antepecho interior Sur (cubre estuco azul expuesto hasta borde de puerta Oeste)
    bm = bmesh.new()
    bm_add_box(bm, -5.028, -1.132, 28.372, 28.430, 13.182, 14.168, mat_idx=0, bevel=0.003)
    bm_assign_world_box_uvs(bm, tile_m=1.60)
    finish_obj(bm, "M2_Antepecho_Interior_Sur", col, [mats["antepecho"]], smooth=False)

    # 3b. Esquineros verticales anodizados 360° (sellan juntas interiores sin tocar TWR_Base_*)
    bm = bmesh.new()
    bm_add_box(bm, -5.028, -5.004, 28.372, 28.454, 13.191, 14.169, mat_idx=0, bevel=0.003)  # Remate SO junto a puerta
    bm_add_box(bm, -1.156, -1.132, 28.432, 28.456, 13.191, 14.169, mat_idx=0, bevel=0.003)  # SE
    bm_add_box(bm, -1.156, -1.132, 32.194, 32.218, 13.191, 14.169, mat_idx=0, bevel=0.003)  # NE
    bm_add_box(bm, -4.968, -4.944, 32.194, 32.218, 13.191, 14.169, mat_idx=0, bevel=0.003)  # NO
    bm_add_box(bm, -5.028, -4.972, 29.192, 29.214, 13.191, 14.169, mat_idx=0, bevel=0.003)  # Jamba Norte puerta O
    bm_assign_world_box_uvs(bm, tile_m=0.60)
    finish_obj(bm, "M2_Esquineros_Interior_360", col, [mats["alu_oscuro"]], smooth=False)

    # 3c. Tapajuntas / perfil de transición en aluminio cepillado bajo puerta Oeste (2 mm libre de remate SO)
    bm = bmesh.new()
    bm_add_box(bm, -5.026, -4.985, 28.456, 29.185, 13.1905, 13.1955, mat_idx=0, bevel=0.0015)
    bm_assign_world_box_uvs(bm, tile_m=0.60)
    finish_obj(bm, "M2_Tapajuntas_Puerta_Oeste", col, [mats["alu_cepillado"]], smooth=False)

    # 4. Zócalo técnico adelgazado (~2.0-2.2 cm) para permitir consola a 4 cm de paredes
    bm = bmesh.new()
    bm_add_box(bm, -4.968, -1.132, 32.198, 32.218, 13.190, 13.310, mat_idx=0, bevel=0.003)  # Norte (2.0 cm)
    bm_add_box(bm, -1.152, -1.132, 28.432, 32.198, 13.190, 13.310, mat_idx=0, bevel=0.003)  # Este (2.0 cm)
    bm_add_box(bm, -4.968, -1.152, 28.432, 28.454, 13.190, 13.310, mat_idx=0, bevel=0.003)  # Sur (2.2 cm)
    bm_add_box(bm, -4.968, -4.948, 29.210, 32.198, 13.190, 13.310, mat_idx=0, bevel=0.003)  # Oeste-Norte (2.0 cm)
    # Placas de tomacorriente / RJ45 (6 mm, fuera de consola y sillas evaluadoras)
    outlets = [
        (-4.948, -4.942, 29.55, 29.66, 13.215, 13.285),
        (-4.948, -4.942, 30.25, 30.36, 13.215, 13.285),
        (-1.158, -1.152, 29.10, 29.21, 13.215, 13.285),
        (-2.42, -2.31, 28.454, 28.460, 13.215, 13.285),
    ]
    for x0, x1, y0, y1, z0, z1 in outlets:
        bm_add_box(bm, x0, x1, y0, y1, z0, z1, mat_idx=1, bevel=0.002)
    bm_assign_world_box_uvs(bm, tile_m=0.60)
    finish_obj(bm, "M2_Zocalo_Tecnico_Perimetral", col, [mats["alu_oscuro"], mats["hvac_blanco"]], smooth=False)

    # 5. Repisa perimetral interior de antepecho 360° (asiento limpio para pantallas verticales 270°/blackout Sur)
    bm = bmesh.new()
    bm_add_box(bm, -5.028, -1.072, 32.200, 32.278, 14.171, 14.201, mat_idx=0, bevel=0.005)  # Norte
    bm_add_box(bm, -1.150, -1.072, 28.372, 32.200, 14.171, 14.201, mat_idx=0, bevel=0.005)  # Este
    bm_add_box(bm, -5.028, -1.150, 28.372, 28.450, 14.171, 14.201, mat_idx=0, bevel=0.005)  # Sur
    bm_add_box(bm, -5.028, -4.950, 29.210, 32.200, 14.171, 14.201, mat_idx=0, bevel=0.005)  # Oeste-Norte
    bm_assign_world_box_uvs(bm, tile_m=0.80)
    finish_obj(bm, "M2_Repisa_Antepecho_360", col, [mats["consola_top"]], smooth=False)

    # 6. Carteleras operativas pobladas (con respaldo real en corcho acústico PBR)
    add_framed_board(
        col, "M2_Cartelera_Corcho_Oeste",
        Vector((-4.968, 29.96, 13.73)), width=0.88, height=0.62, thickness=0.014,
        normal_dir="+X", mat_face=mats["cartelera"], mat_frame=mats["alu_cepillado"],
        mat_back=mats["corcho"],
    )
    add_framed_board(
        col, "M2_Panel_Corcho_Este",
        Vector((-1.132, 29.06, 13.73)), width=0.50, height=0.62, thickness=0.014,
        normal_dir="-X", mat_face=mats["cartelera_sim"], mat_frame=mats["alu_cepillado"],
        mat_back=mats["corcho"],
    )

    # 7. Grilla de plafón acústico y marcos LED (sin cruzar los paneles TWR_Techo_LED_* ni cajones perimetrales)
    bm = bmesh.new()
    for gx in (-3.68, -2.42):
        bm_add_box(bm, gx - 0.012, gx + 0.012, 28.47, 32.17, 15.866, 15.879, mat_idx=0)
    for gx in (-4.34, -3.05, -1.76):
        for y0_s, y1_s in ((28.47, 29.03), (29.57, 31.13), (31.67, 32.17)):
            bm_add_box(bm, gx - 0.012, gx + 0.012, y0_s, y1_s, 15.866, 15.879, mat_idx=0)
    for gy in (29.02, 29.62, 30.32, 31.02, 31.68):
        bm_add_box(bm, -4.92, -1.18, gy - 0.012, gy + 0.012, 15.866, 15.879, mat_idx=0)
    bm_assign_world_box_uvs(bm, tile_m=0.60)
    finish_obj(bm, "M2_Plafon_Acustico_Grilla", col, [mats["alu_cepillado"]], smooth=False)

    bm = bmesh.new()
    for lx_p in (-4.30, -3.05, -1.80):
        for ly_p in (29.30, 31.40):
            bw = 0.022
            x0, x1 = lx_p - 0.382, lx_p + 0.382
            y0, y1 = ly_p - 0.242, ly_p + 0.242
            bm_add_box(bm, x0 - bw, x1 + bw, y0 - bw, y0, 15.864, 15.879, mat_idx=0, bevel=0.002)
            bm_add_box(bm, x0 - bw, x1 + bw, y1, y1 + bw, 15.864, 15.879, mat_idx=0, bevel=0.002)
            bm_add_box(bm, x0 - bw, x0, y0, y1, 15.864, 15.879, mat_idx=0, bevel=0.002)
            bm_add_box(bm, x1, x1 + bw, y0, y1, 15.864, 15.879, mat_idx=0, bevel=0.002)
    bm_assign_world_box_uvs(bm, tile_m=0.60)
    finish_obj(bm, "M2_Marcos_LED_Techo", col, [mats["alu_cepillado"]], smooth=False)

    # 8. Dos difusores HVAC de 4 vías en plafón
    for idx, cx in enumerate((-3.70, -2.40), start=1):
        cy = 30.35
        bm = bmesh.new()
        bm_add_box(bm, cx - 0.24, cx + 0.24, cy - 0.24, cy + 0.24, 15.860, 15.879, mat_idx=0, bevel=0.004)
        for s in (0.19, 0.14, 0.09, 0.045):
            z0 = 15.845 + (0.19 - s) * 0.05
            bm_add_box(bm, cx - s, cx + s, cy - s, cy + s, z0, z0 + 0.014, mat_idx=1, bevel=0.002)
        bm_assign_world_box_uvs(bm, tile_m=0.50)
        finish_obj(bm, f"M2_Difusor_HVAC_{idx}", col, [mats["hvac_blanco"], mats["alu_oscuro"]], smooth=False)

    # 9. Detector de humo y altavoz VHF empotrado en techo (reubicado al Sur del HUD)
    bm = bmesh.new()
    bm_add_cyl(bm, Vector((-3.05, 29.85, 15.846)), Vector((-3.05, 29.85, 15.879)), 0.068, 0.075, segs=24, mat_idx=0)
    bm_add_cyl(bm, Vector((-3.05, 29.85, 15.834)), Vector((-3.05, 29.85, 15.846)), 0.046, 0.058, segs=24, mat_idx=0)
    bm_add_cyl(bm, Vector((-3.025, 29.85, 15.830)), Vector((-3.025, 29.85, 15.836)), 0.006, 0.006, segs=12, mat_idx=1)
    finish_obj(bm, "M2_Detector_Humo", col, [mats["hvac_blanco"], mats["led_rojo"]], smooth=True)

    bm = bmesh.new()
    bm_add_cyl(bm, Vector((-3.05, 30.45, 15.862)), Vector((-3.05, 30.45, 15.879)), 0.125, 0.130, segs=28, mat_idx=0)
    bm_add_cyl(bm, Vector((-3.05, 30.45, 15.856)), Vector((-3.05, 30.45, 15.862)), 0.102, 0.106, segs=28, mat_idx=1)
    bm_assign_world_box_uvs(bm, tile_m=0.50)
    finish_obj(bm, "M2_Altavoz_VHF_Techo", col, [mats["hvac_blanco"], mats["alu_oscuro"]], smooth=True)

    # 10. Letrero luminoso suspendido SALIDA / EXIT sobre acceso Oeste (desplazado 5 cm hacia adentro, libre de cajón/blackout)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    bm_add_box(bm, -4.91, -4.87, 28.58, 28.98, 15.52, 15.68, mat_idx=0, bevel=0.006)
    for ry in (28.64, 28.92):
        bm_add_cyl(bm, Vector((-4.89, ry, 15.68)), Vector((-4.89, ry, 15.878)), 0.006, 0.006, segs=10, mat_idx=0)
    bm_add_uv_quad(
        bm, uv,
        Vector((-4.868, 28.60, 15.535)),
        Vector((-4.868, 28.96, 15.535)),
        Vector((-4.868, 28.96, 15.665)),
        Vector((-4.868, 28.60, 15.665)),
        mat_idx=1,
    )
    bm_add_uv_quad(
        bm, uv,
        Vector((-4.912, 28.96, 15.535)),
        Vector((-4.912, 28.60, 15.535)),
        Vector((-4.912, 28.60, 15.665)),
        Vector((-4.912, 28.96, 15.665)),
        mat_idx=1,
    )
    bm_assign_world_box_uvs(bm, tile_m=0.50, skip_mat_idxs=(1,))
    finish_obj(bm, "M2_Letrero_Salida", col, [mats["alu_oscuro"], mats["scr_salida"]], smooth=False)


def _append_yeti_capsule_grille(mic_mesh: bpy.types.Mesh, mat_grille: bpy.types.Material, mat_chrome: bpy.types.Material) -> None:
    """Agrega cápsula perforada oscura ligera (~600 polis) alrededor de `Insides` del Yeti (reemplaza Mic Grid 3.66M)."""
    hi_pts = [v.co for v in mic_mesh.vertices if v.co.z >= 0.180]
    if hi_pts:
        cx = sum(p.x for p in hi_pts) / len(hi_pts)
        cy = sum(p.y for p in hi_pts) / len(hi_pts)
        z_bot = min(p.z for p in hi_pts)
        z_top = max(p.z for p in hi_pts) + 0.0025
        rad = max(math.hypot(p.x - cx, p.y - cy) for p in hi_pts) + 0.0022
    else:
        cx, cy, z_bot, z_top, rad = 0.0, 0.0, 0.183, 0.231, 0.0272

    bm = bmesh.new()
    bm.from_mesh(mic_mesh)
    g_idx = len(mic_mesh.materials)
    mic_mesh.materials.append(mat_grille)
    c_idx = len(mic_mesh.materials)
    mic_mesh.materials.append(mat_chrome)

    dome_h = rad
    cyl_top = max(z_bot + 0.006, z_top - dome_h)
    bm_add_cyl(bm, Vector((cx, cy, z_bot)), Vector((cx, cy, cyl_top)), rad, rad, segs=24, mat_idx=g_idx)
    # Rounded dome cap
    n_rings, n_seg = 6, 24
    rings: list[list[bmesh.types.BMVert]] = []
    for ri in range(n_rings + 1):
        ph = (math.pi * 0.5) * (ri / n_rings)
        rr = max(0.0008, rad * math.cos(ph))
        zz = cyl_top + dome_h * math.sin(ph)
        rings.append([bm.verts.new((cx + rr * math.cos(2 * math.pi * si / n_seg), cy + rr * math.sin(2 * math.pi * si / n_seg), zz)) for si in range(n_seg)])
    for ri in range(n_rings):
        for si in range(n_seg):
            sn = (si + 1) % n_seg
            f = bm.faces.new((rings[ri][si], rings[ri][sn], rings[ri + 1][sn], rings[ri + 1][si]))
            f.material_index = g_idx
            f.smooth = True
    # Equatorial chrome accent ring + bottom collar
    z_eq = 0.5 * (z_bot + z_top) - 0.004
    bm_add_cyl(bm, Vector((cx, cy, z_eq - 0.0022)), Vector((cx, cy, z_eq + 0.0022)), rad + 0.0014, rad + 0.0014, segs=24, mat_idx=c_idx)
    bm_add_cyl(bm, Vector((cx, cy, z_bot - 0.003)), Vector((cx, cy, z_bot + 0.003)), rad + 0.0012, rad + 0.0012, segs=24, mat_idx=c_idx)

    bm.to_mesh(mic_mesh)
    bm.free()
    mic_mesh.update()


def _build_ipad_vccs_mesh(models_dir: Path, resized_dir: Path, mat_scr: bpy.types.Material) -> bpy.types.Mesh:
    """Importa `bk_ipad_stand` y agrega pantalla LCD táctil SVBC VCCS a ras del bisel frontal inclinado."""
    glb = models_dir / "bk_ipad_stand" / "bk_ipad_stand_b36.glb"
    mesh = import_real_asset_mesh(glb, "M2_Panel_VCCS_Mesh", "VCCS_iPad_BK", resized_dir, target_height=0.210, max_tex_px=1024)
    # Localizar plano frontal inclinado (normal ~ (0, -0.707, +0.707), cara del iPad 'Cube')
    n_target = Vector((0.0, -0.7071, 0.7071))
    front_pts: list[Vector] = []
    for poly in mesh.polygons:
        if poly.normal.dot(n_target) > 0.85 and poly.center.z > 0.04:
            for vi in poly.vertices:
                front_pts.append(mesh.vertices[vi].co.copy())
    assert front_pts, "No se encontró cara frontal inclinada en bk_ipad_stand"
    # Base ortonormal sobre el plano del vidrio (u=X, v=up-slope, n=outward)
    u_ax = Vector((1.0, 0.0, 0.0))
    v_ax = Vector((0.0, 0.7071, 0.7071))
    us = [p.dot(u_ax) for p in front_pts]
    vs = [p.dot(v_ax) for p in front_pts]
    ns = [p.dot(n_target) for p in front_pts]
    # Quedarse con el plano exterior del vidrio (top 15% en n)
    n_max = max(ns)
    plane_pts = [p for p, nv in zip(front_pts, ns) if nv >= n_max - 0.008]
    u0, u1 = min(p.dot(u_ax) for p in plane_pts), max(p.dot(u_ax) for p in plane_pts)
    v0, v1 = min(p.dot(v_ax) for p in plane_pts), max(p.dot(v_ax) for p in plane_pts)
    mu = 0.075 * (u1 - u0)
    mv = 0.085 * (v1 - v0)
    n_off = n_max + 0.0018

    def _pt(uu: float, vv: float) -> Vector:
        return u_ax * uu + v_ax * vv + n_target * n_off

    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    scr_idx = len(mesh.materials)
    mesh.materials.append(mat_scr)
    bm_add_uv_quad(bm, uv, _pt(u0 + mu, v0 + mv), _pt(u1 - mu, v0 + mv), _pt(u1 - mu, v1 - mv), _pt(u0 + mu, v1 - mv), mat_idx=scr_idx)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    return mesh


def build_atc_console_and_gear(
    col: bpy.types.Collection,
    models_dir: Path,
    tex_dir: Path,
    mats: dict[str, bpy.types.Material],
) -> None:
    resized_dir = tex_dir / "pbr_cc0" / "resized"
    z0 = 13.190
    z_top = 13.940
    z_slb = z_top - 0.036

    # 1. Consola ATC en U pegada a muros interiores (4.0 cm holgura técnica N/O/E -> X[-4.93, -1.17], Y[30.52, 32.18])
    bm = bmesh.new()
    # Indices: 0=cuerpo, 1=top, 2=borde, 3=alu_cep, 4=alu_osc, 5=led_v, 6=led_a
    bm_add_box(bm, -4.89, -4.31, 30.56, 32.14, z0, z0 + 0.09, mat_idx=4)  # Oeste
    bm_add_box(bm, -1.79, -1.21, 30.56, 32.14, z0, z0 + 0.09, mat_idx=4)  # Este
    bm_add_box(bm, -3.20, -2.90, 31.46, 32.14, z0, z0 + 0.09, mat_idx=4)  # Rack central

    # Pedestal Oeste (ala + esquina) con 3 gavetas frontales mirando al Este (+X)
    bm_add_box(bm, -4.91, -4.29, 30.54, 32.16, z0 + 0.09, z_slb, mat_idx=0, bevel=0.006)
    for k in range(3):
        dz0 = z0 + 0.13 + k * 0.19
        bm_add_box(bm, -4.29, -4.27, 30.61, 31.21, dz0, dz0 + 0.17, mat_idx=4, bevel=0.003)
        bm_add_box(bm, -4.27, -4.252, 30.83, 30.99, dz0 + 0.11, dz0 + 0.128, mat_idx=3, bevel=0.002)

    # Pedestal Este (ala + esquina) con puerta de bahía técnica y rejillas de ventilación
    bm_add_box(bm, -1.81, -1.19, 30.54, 32.16, z0 + 0.09, z_slb, mat_idx=0, bevel=0.006)
    bm_add_box(bm, -1.83, -1.81, 30.61, 31.21, z0 + 0.13, z_slb - 0.04, mat_idx=4, bevel=0.003)
    bm_add_box(bm, -1.848, -1.83, 31.08, 31.10, z0 + 0.36, z0 + 0.50, mat_idx=3, bevel=0.002)
    for lv in range(5):
        lz = z0 + 0.18 + lv * 0.025
        bm_add_box(bm, -1.835, -1.826, 30.68, 30.98, lz, lz + 0.010, mat_idx=3)

    # Faldón trasero continuo Norte (bajo encimera) dejando 2 huecos amplios de rodillas
    bm_add_box(bm, -4.29, -1.81, 31.96, 32.16, z0 + 0.09, z_slb, mat_idx=0, bevel=0.004)
    # Rack 19" central entre las dos estaciones (X[-3.20, -2.90], Y[31.42, 31.98])
    bm_add_box(bm, -3.20, -2.90, 31.42, 31.98, z0 + 0.09, z_slb, mat_idx=4, bevel=0.005)
    for idx_u, uz in enumerate((13.34, 13.48, 13.62, 13.75)):
        bm_add_box(bm, -3.18, -2.92, 31.405, 31.422, uz, uz + 0.10, mat_idx=0, bevel=0.002)
        bm_add_box(bm, -3.15, -2.97, 31.398, 31.406, uz + 0.025, uz + 0.075, mat_idx=4)
        bm_add_box(bm, -2.95, -2.936, 31.396, 31.406, uz + 0.06, uz + 0.074, mat_idx=5 if idx_u % 2 == 0 else 6)

    # Encimera en U (HPL grafito antirreflejo)
    bm_add_box(bm, -4.930, -1.170, 31.26, 32.180, z_slb, z_top, mat_idx=1, bevel=0.006)  # Norte
    bm_add_box(bm, -4.930, -4.270, 30.52, 31.26, z_slb, z_top, mat_idx=1, bevel=0.006)   # Ala O
    bm_add_box(bm, -1.830, -1.170, 30.52, 31.26, z_slb, z_top, mat_idx=1, bevel=0.006)   # Ala E

    # Borde ergonómico acolchado frontal (apoyamuñecas)
    bm_add_box(bm, -4.270, -1.830, 31.242, 31.278, z_slb + 0.002, z_top + 0.005, mat_idx=2, bevel=0.007)
    bm_add_box(bm, -4.288, -4.252, 30.52, 31.26, z_slb + 0.002, z_top + 0.005, mat_idx=2, bevel=0.007)
    bm_add_box(bm, -1.848, -1.812, 30.52, 31.26, z_slb + 0.002, z_top + 0.005, mat_idx=2, bevel=0.007)

    # Torretín técnico trasero elevado (Y[31.86, 32.180], Z[13.94, 14.13] — bajo el antepecho 14.15!)
    bm_add_box(bm, -4.91, -1.19, 31.86, 32.180, z_top, 14.13, mat_idx=0, bevel=0.008)
    bm_add_box(bm, -4.89, -1.21, 31.86, 31.90, 14.11, 14.134, mat_idx=3, bevel=0.002)
    # Tapas pasacables cepilladas detrás de cada base Dell (Y=32.11, Z=14.13)
    for gx in (-4.28, -3.05, -1.82):
        bm_add_cyl(bm, Vector((gx, 32.11, 14.130)), Vector((gx, 32.11, 14.134)), 0.022, 0.022, segs=18, mat_idx=4)

    bm_assign_world_box_uvs(bm, tile_m=0.80)
    finish_obj(
        bm, "M2_Consola_ATC_Estructura", col,
        [mats["consola_cuerpo"], mats["consola_top"], mats["consola_borde"], mats["alu_cepillado"], mats["alu_oscuro"], mats["led_verde"], mats["led_ambar"]],
        smooth=False,
    )

    # 2. Tres monitores REALES Dell 24" S2421HN (BlenderKit, INSTANCIADOS, con capturas SVBC en el LCD)
    dell_desk_mesh = import_real_asset_mesh(
        models_dir / "bk_dell_monitor" / "bk_dell_monitor_b36.glb",
        "M2_Dell24_Escritorio_Mesh",
        "Dell24_Desk",
        resized_dir,
        include_objects=["Bezel", "Housing", "Logo ", "screen", "Power jack", "p2 jack", "Stand", "base", "base.002", "Cylinder.001", "suport"],
        target_height=0.450,
        max_tex_px=1024,
    )
    scr_slot = _project_planar_screen_uvs(dell_desk_mesh, "screen", normal_axis="-Y")
    dell_desk_mesh.materials[scr_slot] = mats["scr_atm"]

    for name, mx, my, mz, yaw_deg, scr_mat in (
        ("M2_Monitor_Radar_Oeste", -4.28, 32.015, 14.130, 14.0, mats["scr_radar"]),
        ("M2_Monitor_ATM_Centro", -3.05, 32.015, 14.130, 0.0, mats["scr_atm"]),
        ("M2_Monitor_Meteo_Este", -1.82, 32.015, 14.130, -14.0, mats["scr_meteo"]),
    ):
        mobj = place_asset_instance(col, name, dell_desk_mesh, (mx, my, mz), yaw_deg=yaw_deg)
        mobj.material_slots[scr_slot].link = "OBJECT"
        mobj.material_slots[scr_slot].material = scr_mat

    # 3. Bahía central de fichas de vuelo (Flight Progress Strips)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    xf_bay = Matrix.Translation((-3.05, 31.68, 14.00)) @ Euler((math.radians(19.0), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
    bm_add_box(bm, -0.60, 0.60, -0.17, 0.17, -0.025, 0.012, mat_idx=0, bevel=0.004, matrix=xf_bay)
    for rx in (-0.59, -0.20, 0.20, 0.59):
        bm_add_box(bm, rx - 0.008, rx + 0.008, -0.165, 0.165, 0.010, 0.028, mat_idx=1, bevel=0.002, matrix=xf_bay)
    for col_i, cx in enumerate((-0.395, 0.0, 0.395)):
        for r_i in range(5):
            ry = -0.125 + r_i * 0.062
            bm_add_box(bm, cx - 0.180, cx + 0.180, ry - 0.026, ry + 0.026, 0.012, 0.019, mat_idx=1, bevel=0.001, matrix=xf_bay)
            strip_row = (col_i + r_i) % 4
            v0, v1 = strip_row * 0.25 + 0.01, (strip_row + 1) * 0.25 - 0.01
            bm_add_uv_quad(
                bm, uv,
                xf_bay @ Vector((cx - 0.172, ry - 0.021, 0.020)),
                xf_bay @ Vector((cx + 0.172, ry - 0.021, 0.020)),
                xf_bay @ Vector((cx + 0.172, ry + 0.021, 0.020)),
                xf_bay @ Vector((cx - 0.172, ry + 0.021, 0.020)),
                mat_idx=2,
                uv_coords=((0.0, v0), (1.0, v0), (1.0, v1), (0.0, v1)),
            )
    for my0, my1, m_idx in ((31.43, 31.458, 3), (31.398, 31.420, 4)):
        p_tail = Vector((-3.135, my0, 13.948))
        p_mid = Vector((-3.025, my0 + 0.78 * (my1 - my0), 13.948))
        p_tip = Vector((-2.990, my1, 13.948))
        bm_add_cyl(bm, p_tail, p_mid, 0.0068, 0.0062, segs=14, mat_idx=m_idx)
        bm_add_cyl(bm, p_mid, p_tip, 0.0065, 0.0022, segs=14, mat_idx=1)
        bm_add_box(bm, -3.058, -3.026, my0 + 0.015, my0 + 0.022, 13.954, 13.958, mat_idx=1, bevel=0.001)
    bm_assign_world_box_uvs(bm, tile_m=0.50, skip_mat_idxs=(2,))
    finish_obj(bm, "M2_Bahia_Fichas_Vuelo", col, [mats["alu_oscuro"], mats["alu_cepillado"], mats["fichas"], mats["pluma_roja"], mats["pluma_azul"]], smooth=False)

    # 4. Dos consolas táctiles VCCS REALES sobre iPad + soporte metálico (BlenderKit, INSTANCIADAS)
    vccs_mesh = _build_ipad_vccs_mesh(models_dir, resized_dir, mats["scr_vccs"])
    place_asset_instance(col, "M2_Panel_VCCS_Oeste", vccs_mesh, (-4.60, 31.04, 13.940), yaw_deg=78.0)
    place_asset_instance(col, "M2_Panel_VCCS_Este", vccs_mesh, (-1.50, 31.04, 13.940), yaw_deg=-78.0)

    # 5. Dos juegos REALES de Teclado y Ratón negros (BlenderKit, INSTANCIADOS)
    kbm_mesh = import_real_asset_mesh(
        models_dir / "bk_kb_mouse" / "bk_kb_mouse_b36.glb",
        "M2_Teclado_Raton_Mesh",
        "KB_Mouse_BK",
        resized_dir,
        target_height=0.028,
        max_tex_px=1024,
    )
    place_asset_instance(col, "M2_Teclado_Raton_1", kbm_mesh, (-3.90, 31.40, 13.940), yaw_deg=0.0)
    place_asset_instance(col, "M2_Teclado_Raton_2", kbm_mesh, (-2.20, 31.40, 13.940), yaw_deg=0.0)

    # 6. Dos micrófonos REALES condensador negro mate (Blue Yeti BlenderKit sin Mic Grid 3.66M + cápsula ligera, INSTANCIADOS)
    mic_mesh = import_real_asset_mesh(
        models_dir / "bk_mic_yeti" / "bk_mic_yeti_b36.glb",
        "M2_Microfono_ATC_Mesh",
        "Mic_Yeti_BK",
        resized_dir,
        exclude_objects=["Mic Grid"],
        target_height=0.230,
        max_tex_px=1024,
    )
    for mat in mic_mesh.materials:
        if mat is None or not mat.use_nodes:
            continue
        ml = mat.name.lower()
        bsdf = get_bsdf(mat)
        if bsdf is None:
            continue
        if "metal parts" in ml or "plastic parts" in ml:
            set_sock(bsdf, ("Base Color",), (0.028, 0.031, 0.036, 1.0))
            set_sock(bsdf, ("Metallic",), 0.60 if "metal parts" in ml else 0.05)
            set_sock(bsdf, ("Roughness",), 0.34 if "metal parts" in ml else 0.42)
        elif "indicator" in ml:
            set_sock(bsdf, ("Base Color",), (0.85, 0.06, 0.05, 1.0))
            set_sock(bsdf, ("Emission", "Emission Color"), (0.95, 0.08, 0.06, 1.0))
            set_sock(bsdf, ("Emission Strength",), 1.6)
        elif "logo" in ml:
            set_sock(bsdf, ("Base Color",), (0.78, 0.80, 0.84, 1.0))
            set_sock(bsdf, ("Metallic",), 0.85)
            set_sock(bsdf, ("Roughness",), 0.25)
    _append_yeti_capsule_grille(mic_mesh, mats["eb810e_chasis"] if False else make_simple_pbr("M2_Mic_Grille_Mesh_Osc", (0.055, 0.060, 0.068), roughness=0.38, metallic=0.82, bump_scale=420.0, bump_strength=0.32), mats["cromo"])
    place_asset_instance(col, "M2_Microfono_ATC_1", mic_mesh, (-4.26, 31.64, 13.940), yaw_deg=-16.0)
    place_asset_instance(col, "M2_Microfono_ATC_2", mic_mesh, (-1.84, 31.64, 13.940), yaw_deg=16.0)

    # 7. Dos headsets REALES sobre soporte metálico negro (BlenderKit, INSTANCIADOS)
    hs_mesh = import_real_asset_mesh(
        models_dir / "bk_headset_stand" / "bk_headset_stand_b36.glb",
        "M2_Headset_ATC_Mesh",
        "Headset_BK",
        resized_dir,
        target_height=0.250,
        max_tex_px=1024,
    )
    place_asset_instance(col, "M2_Headset_ATC_1", hs_mesh, (-4.52, 30.67, 13.940), yaw_deg=68.0)
    place_asset_instance(col, "M2_Headset_ATC_2", hs_mesh, (-1.62, 30.67, 13.940), yaw_deg=-68.0)

    # 8. Teléfono VoIP de coordinación REAL Yealink T58 Pro (BlenderKit)
    phone_mesh = import_real_asset_mesh(
        models_dir / "bk_yealink_phone" / "bk_yealink_phone_b36.glb",
        "M2_Telefono_ATC_VoIP_Mesh",
        "Yealink_BK",
        resized_dir,
        target_height=0.165,
        max_tex_px=1024,
    )
    place_asset_instance(col, "M2_Telefono_ATC_VoIP", phone_mesh, (-1.42, 31.46, 13.940), yaw_deg=-68.0)

    # 9. Dos torres PC corporativas REALES bajo consola (BlenderKit filtrando USBs internos de 839k polis, INSTANCIADAS)
    pc_mesh = import_real_asset_mesh(
        models_dir / "bk_pc_office" / "bk_pc_office_b36.glb",
        "M2_PC_Workstation_Mesh",
        "PC_Office_BK",
        resized_dir,
        include_objects=[
            "Main chassis", "front", "side panel", "side panel 2", "Feet",
            "Case buttons", "logo", "fan grill", "backplate ", "psu",
            "psu fan housing", "IO_Shield", "screws",
        ],
        pre_rot_deg=(0.0, 0.0, -90.0),
        target_height=0.400,
        max_tex_px=1024,
    )
    place_asset_instance(col, "M2_PC_Workstation_1", pc_mesh, (-4.15, 31.72, 13.191), yaw_deg=0.0)
    place_asset_instance(col, "M2_PC_Workstation_2", pc_mesh, (-1.95, 31.72, 13.191), yaw_deg=0.0)

    # 10. Periféricos complementarios reales: 2 pedales PTT de piso, lámpara Aldis en esquina SE y cables traseros Dell
    bm_p = bmesh.new()
    for kx in (-3.72, -2.38):
        bm_add_box(bm_p, kx - 0.09, kx + 0.09, 31.56, 31.76, 13.197, 13.218, mat_idx=0, bevel=0.004)
        xf_pd = Matrix.Translation((kx, 31.66, 13.238)) @ Euler((math.radians(18.0), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
        bm_add_box(bm_p, -0.065, 0.065, -0.085, 0.085, -0.008, 0.012, mat_idx=2, bevel=0.003, matrix=xf_pd)

    # Lámpara Aldis de señales en esquina SE de la encimera (libre de headset y VCCS)
    ax, ay = -1.26, 30.63
    bm_add_cyl(bm_p, Vector((ax, ay, z_top + 0.14)), Vector((ax - 0.10, ay + 0.12, z_top + 0.14)), 0.044, 0.064, segs=22, mat_idx=0)
    bm_add_cyl(bm_p, Vector((ax - 0.10, ay + 0.12, z_top + 0.14)), Vector((ax - 0.108, ay + 0.13, z_top + 0.14)), 0.060, 0.060, segs=22, mat_idx=4)
    bm_add_cyl(bm_p, Vector((ax - 0.105, ay + 0.126, z_top + 0.14)), Vector((ax - 0.111, ay + 0.133, z_top + 0.14)), 0.052, 0.052, segs=22, mat_idx=6)
    bm_add_box(bm_p, ax - 0.04, ax + 0.03, ay - 0.025, ay + 0.025, z_top + 0.015, z_top + 0.102, mat_idx=2, bevel=0.005)
    bm_add_box(bm_p, ax - 0.065, ax - 0.040, ay - 0.008, ay + 0.010, z_top + 0.062, z_top + 0.095, mat_idx=1, bevel=0.002)
    bm_add_box(bm_p, ax - 0.06, ax + 0.05, ay - 0.05, ay + 0.05, z_top, z_top + 0.015, mat_idx=1, bevel=0.003)
    bm_add_box(bm_p, ax - 0.08, ax - 0.02, ay + 0.04, ay + 0.06, z_top + 0.190, z_top + 0.208, mat_idx=0, bevel=0.002)
    bm_add_cyl(bm_p, Vector((ax - 0.01, ay + 0.045, z_top + 0.15)), Vector((ax - 0.01, ay + 0.065, z_top + 0.15)), 0.012, 0.012, segs=14, mat_idx=5)

    # Cables de alimentación/HDMI traseros de los 3 Dell bajando hacia pasacables Y=32.11
    for gx in (-4.28, -3.05, -1.82):
        c_pts = [
            Vector((gx, 32.045, 14.31)),
            Vector((gx, 32.092, 14.25)),
            Vector((gx, 32.106, 14.19)),
            Vector((gx, 32.110, 14.132)),
        ]
        for a, b in zip(c_pts, c_pts[1:]):
            bm_add_cyl(bm_p, a, b, 0.0046, 0.0046, segs=10, mat_idx=2)

    bm_assign_world_box_uvs(bm_p, tile_m=0.40)
    finish_obj(
        bm_p, "M2_Perifericos_Consola", col,
        [mats["alu_oscuro"], mats["alu_cepillado"], mats["goma_negra"], mats["led_verde"], mats["cromo"], mats["extintor_rojo"], mats["lente_aldis"]],
        smooth=True,
    )

    # 11. Dos monitores REALES Dell 24" colgados del techo (sin base, INSTANCIADOS, 16:9 sin estiramiento)
    dell_ceil_mesh = import_real_asset_mesh(
        models_dir / "bk_dell_monitor" / "bk_dell_monitor_b36.glb",
        "M2_Dell24_Techo_Mesh",
        "Dell24_Ceil",
        resized_dir,
        include_objects=["Bezel", "Housing", "Logo ", "screen", "Power jack", "p2 jack"],
        target_height=0.310,
        max_tex_px=1024,
    )
    c_slot = _project_planar_screen_uvs(dell_ceil_mesh, "screen", normal_axis="-Y")
    dell_ceil_mesh.materials[c_slot] = mats["scr_relojes"]

    for cname, cx, cmat in (
        ("M2_Techo_Monitor_Izq", -3.33, mats["scr_relojes"]),
        ("M2_Techo_Monitor_Der", -2.77, mats["scr_techo_meteo"]),
    ):
        cobj = place_asset_instance(col, cname, dell_ceil_mesh, (cx, 31.02, 15.44), rot_deg=(10.0, 0.0, 0.0))
        cobj.material_slots[c_slot].link = "OBJECT"
        cobj.material_slots[c_slot].material = cmat

    # Soporte metálico dual-tubo VESA industrial estrictamente detrás de los 2 monitores (Y >= 31.032 -> cero BVH)
    bm = bmesh.new()
    # Travesaño horizontal de acero oscuro (detrás de ambos centros Dell)
    bm_add_box(bm, -3.50, -2.60, 31.046, 31.078, 15.58, 15.63, mat_idx=0, bevel=0.004)
    for tx in (-3.33, -2.77):
        # Placa VESA 100x100 + pernos cromados detrás del monitor (Y[31.034, 31.046])
        bm_add_box(bm, tx - 0.062, tx + 0.062, 31.034, 31.046, 15.545, 15.665, mat_idx=0, bevel=0.003)
        for bx in (-0.048, 0.048):
            for bz in (15.558, 15.652):
                bm_add_cyl(bm, Vector((tx + bx, 31.046, bz)), Vector((tx + bx, 31.052, bz)), 0.0045, 0.0045, segs=8, mat_idx=1)
        # Collarín + tubo vertical de techo + roseta apernada contra Z=15.878
        bm_add_box(bm, tx - 0.028, tx + 0.028, 31.046, 31.096, 15.575, 15.636, mat_idx=0, bevel=0.003)
        bm_add_cyl(bm, Vector((tx, 31.072, 15.630)), Vector((tx, 31.072, 15.862)), 0.017, 0.017, segs=18, mat_idx=0)
        bm_add_cyl(bm, Vector((tx, 31.072, 15.862)), Vector((tx, 31.072, 15.878)), 0.044, 0.044, segs=20, mat_idx=0)
        # Bucle de cable HDMI/alimentación hacia tubo vertical
        for a, b in (
            (Vector((tx + 0.032, 31.038, 15.54)), Vector((tx + 0.036, 31.066, 15.57))),
            (Vector((tx + 0.036, 31.066, 15.57)), Vector((tx + 0.022, 31.072, 15.625))),
        ):
            bm_add_cyl(bm, a, b, 0.0045, 0.0045, segs=10, mat_idx=2)
    bm_assign_world_box_uvs(bm, tile_m=0.50)
    finish_obj(bm, "M2_Puente_Instrumentos_Techo", col, [mats["alu_oscuro"], mats["alu_cepillado"], mats["goma_negra"]], smooth=False)


def make_child_col(parent: bpy.types.Collection, name: str) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    if col.name not in parent.children:
        parent.children.link(col)
    if col.name in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.unlink(col)
    return col


def append_drafting_footring_to_chair(chair_mesh: bpy.types.Mesh, mat_chrome: bpy.types.Material) -> None:
    """Agrega aro reposapiés cromado de torre ATC (5 radios + collarín) al mesh instanciado de la silla."""
    piston_pts = [v.co for v in chair_mesh.vertices if 0.24 <= v.co.z <= 0.35]
    if piston_pts:
        px = sum(p.x for p in piston_pts) / len(piston_pts)
        py = sum(p.y for p in piston_pts) / len(piston_pts)
    else:
        px, py = 0.0, 0.0

    bm = bmesh.new()
    bm.from_mesh(chair_mesh)
    chrome_idx = len(chair_mesh.materials)
    chair_mesh.materials.append(mat_chrome)

    z_ring = 0.220
    R = 0.215
    r_tube = 0.010
    n_major = 48
    n_minor = 12
    # Torus aro exterior cromado
    rings: list[list[bmesh.types.BMVert]] = []
    for i in range(n_major):
        th = 2.0 * math.pi * i / n_major
        ct, st = math.cos(th), math.sin(th)
        ring: list[bmesh.types.BMVert] = []
        for j in range(n_minor):
            ph = 2.0 * math.pi * j / n_minor
            rr = R + r_tube * math.cos(ph)
            zz = z_ring + r_tube * math.sin(ph)
            ring.append(bm.verts.new((px + rr * ct, py + rr * st, zz)))
        rings.append(ring)
    for i in range(n_major):
        inext = (i + 1) % n_major
        for j in range(n_minor):
            jnext = (j + 1) % n_minor
            f = bm.faces.new((rings[i][j], rings[inext][j], rings[inext][jnext], rings[i][jnext]))
            f.material_index = chrome_idx
            f.smooth = True

    # Collarín central en pistón + 5 radios cromados
    bm_add_cyl(bm, Vector((px, py, z_ring - 0.015)), Vector((px, py, z_ring + 0.015)), 0.026, 0.026, segs=20, mat_idx=chrome_idx)
    for k in range(5):
        ang = 2.0 * math.pi * k / 5.0
        p0 = Vector((px + 0.022 * math.cos(ang), py + 0.022 * math.sin(ang), z_ring))
        p1 = Vector((px + (R - 0.004) * math.cos(ang), py + (R - 0.004) * math.sin(ang), z_ring))
        bm_add_cyl(bm, p0, p1, 0.007, 0.007, segs=12, mat_idx=chrome_idx)

    bm.to_mesh(chair_mesh)
    bm.free()
    chair_mesh.update()
    print(f"[asset] Footring cromado agregado a {chair_mesh.name} en eje ({px:.3f}, {py:.3f}), Z={z_ring:.3f}")


def build_real_props(
    col: bpy.types.Collection,
    models_dir: Path,
    tex_dir: Path,
    mats: dict[str, bpy.types.Material],
) -> None:
    resized_dir = tex_dir / "pbr_cc0" / "resized"

    # 1. Dos sillas ergonómicas ATC de BlenderKit (Modern Chair, is_free:true, respaldo alto + cabecero + footring cromado, INSTANCIADAS)
    chair_mesh = import_real_asset_mesh(
        models_dir / "bk_atc_chair" / "bk_atc_chair_b36.glb",
        "M2_Silla_ATC_Mesh",
        "Silla_ATC_BK",
        resized_dir,
        pre_rot_deg=(0.0, 0.0, 180.0),
        target_height=1.20,
        max_tex_px=1024,
    )
    append_drafting_footring_to_chair(chair_mesh, mats["cromo"])
    place_asset_instance(col, "M2_Silla_ATC_1", chair_mesh, (-3.70, 30.78, 13.1975), yaw_deg=8.0)
    place_asset_instance(col, "M2_Silla_ATC_2", chair_mesh, (-2.40, 30.78, 13.1975), yaw_deg=-10.0)

    # 2. Papelera metálica de oficina real (fuera del barrido de la puerta Oeste)
    bin_mesh = import_real_asset_mesh(
        models_dir / "trash_bin_office.blend",
        "M2_Papelera_ATC_Mesh",
        "Papelera",
        resized_dir,
        target_height=0.34,
        max_tex_px=1024,
    )
    place_asset_instance(col, "M2_Papelera_ATC", bin_mesh, (-4.72, 30.26, 13.191), yaw_deg=20.0)

    # 3. Extintor real CC0 (Poly Haven 1K glTF) localizado SVBC / IUAC en español, junto a casillero SE
    ext_mesh = import_real_asset_mesh(
        models_dir / "ph_korean_fire_extinguisher_01" / "korean_fire_extinguisher_01_1k.gltf",
        "M2_Extintor_Incendios_Mesh",
        "Extintor",
        resized_dir,
        pre_rot_deg=(0.0, 0.0, 180.0),
        target_height=0.62,
        max_tex_px=1024,
    )
    src_ext_diff = models_dir / "ph_korean_fire_extinguisher_01" / "textures" / "korean_fire_extinguisher_01_body_diff_1k.jpg"
    loc_ext_diff = localize_extinguisher_texture(src_ext_diff, resized_dir / "korean_ext_body_diff_es_1k.jpg")
    for mat in ext_mesh.materials:
        if mat is not None and "body" in mat.name.lower() and mat.use_nodes:
            bsdf = get_bsdf(mat)
            if bsdf is not None:
                for node in _collect_tex_nodes_for_socket(bsdf.inputs.get("Base Color")):
                    if node.image is not None and "diff" in node.image.name.lower():
                        es_img = load_image(loc_ext_diff, "sRGB")
                        es_img.pack()
                        node.image = es_img
    place_asset_instance(col, "M2_Extintor_Incendios", ext_mesh, (-2.22, 28.645, 13.191), yaw_deg=0.0)

    # 4. Carpeta Manual AIP / Cartas SVBC (ala Oeste)
    folder_mesh = import_real_asset_mesh(
        models_dir / "folder_documents.glb",
        "M2_Carpeta_AIP_SVBC_Mesh",
        "Carpeta_AIP",
        resized_dir,
        pre_rot_deg=(0.0, 90.0, 0.0),
        scale=0.86,
        max_tex_px=1024,
    )
    place_asset_instance(col, "M2_Carpeta_AIP_SVBC", folder_mesh, (-4.68, 31.44, 13.9405), yaw_deg=10.0)

    # 5. Portapapeles operativo ATC (Poly Haven 1K glTF)
    clip_mesh = import_real_asset_mesh(
        models_dir / "ph_clipboard" / "clipboard_1k.gltf",
        "M2_Portapapeles_ATC_Mesh",
        "Portapapeles",
        resized_dir,
        scale=0.84,
        max_tex_px=1024,
    )
    place_asset_instance(col, "M2_Portapapeles_ATC", clip_mesh, (-4.64, 31.72, 13.9405), yaw_deg=-68.0)

    # 6. Binoculares aeronáuticos reales (Poly Haven 1K glTF)
    bino_mesh = import_real_asset_mesh(
        models_dir / "ph_binoculars" / "binoculars_1k.gltf",
        "M2_Binoculares_ATC_Mesh",
        "Binoculares",
        resized_dir,
        scale=0.95,
        max_tex_px=1024,
    )
    place_asset_instance(col, "M2_Binoculares_ATC", bino_mesh, (-1.58, 31.70, 13.9405), yaw_deg=160.0)

    # 7. Libro de Novedades TWR cerrado sobre casillero SE compacto
    book_mesh = import_real_asset_mesh(
        models_dir / "ph_binder_notebook" / "binder_notebook_1k.gltf",
        "M2_Libro_Novedades_TWR_Mesh",
        "Libro_Novedades",
        resized_dir,
        include_objects=["binder_notebook_closed"],
        scale=1.30,
        max_tex_px=1024,
    )
    place_asset_instance(col, "M2_Libro_Novedades_TWR", book_mesh, (-1.38, 28.63, 14.1105), yaw_deg=14.0)

    # 8. Taza de cerámica real (BlenderKit .blend compatible 3.6.23)
    mug_mesh = import_real_asset_mesh(
        models_dir / "bk_coffee_mug" / "bk_coffee_mug.blend",
        "M2_Taza_Cafe_IUAC_Mesh",
        "Taza_Cafe",
        resized_dir,
        include_objects=["Mug"],
        target_height=0.098,
        max_tex_px=1024,
    )
    for mat in mug_mesh.materials:
        if mat is not None and mat.use_nodes:
            bsdf = get_bsdf(mat)
            if bsdf is not None:
                base_sock = bsdf.inputs.get("Base Color")
                if base_sock is not None:
                    for lk in list(base_sock.links):
                        mat.node_tree.links.remove(lk)
                    base_sock.default_value = (0.86, 0.87, 0.89, 1.0)
                set_sock(bsdf, ("Roughness",), 0.12)
                set_sock(bsdf, ("Clearcoat", "Coat Weight"), 0.80)
    place_asset_instance(col, "M2_Taza_Cafe_IUAC", mug_mesh, (-4.36, 31.32, 13.9405), yaw_deg=-28.0)


def build_auxiliary_equipment(col: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> None:
    # 1. Casillero de fichas de vuelo 4x5 compacto en esquina SE (libera pared Sur para evaluadores)
    bm = bmesh.new()
    x0, x1 = -2.00, -1.18
    y0, y1 = 28.46, 28.78
    z0, z1 = 13.19, 14.11
    t = 0.022
    bm_add_box(bm, x0, x1, y0, y0 + 0.020, z0, z1, mat_idx=0)
    bm_add_box(bm, x0, x0 + t, y0, y1, z0, z1, mat_idx=0, bevel=0.003)
    bm_add_box(bm, x1 - t, x1, y0, y1, z0, z1, mat_idx=0, bevel=0.003)
    bm_add_box(bm, x0, x1, y0, y1, z0, z0 + 0.045, mat_idx=0, bevel=0.003)
    bm_add_box(bm, x0, x1, y0, y1, z1 - t, z1, mat_idx=0, bevel=0.003)

    cols_n, rows_n = 4, 5
    iw = (x1 - x0 - 2 * t) / cols_n
    ih = (z1 - z0 - 0.045 - t) / rows_n
    for c in range(1, cols_n):
        cx = x0 + t + c * iw
        bm_add_box(bm, cx - 0.009, cx + 0.009, y0 + 0.02, y1 - 0.008, z0 + 0.045, z1 - t, mat_idx=0)
    for r in range(1, rows_n):
        rz = z0 + 0.045 + r * ih
        bm_add_box(bm, x0 + t, x1 - t, y0 + 0.02, y1 - 0.008, rz - 0.009, rz + 0.009, mat_idx=0)

    closed_pattern = {
        (0, 0), (1, 0), (2, 0), (3, 0),
        (0, 1), (2, 1), (3, 1),
        (0, 2), (1, 2), (3, 2),
        (1, 3), (2, 3), (3, 3),
        (0, 4), (2, 4),
    }
    for c in range(cols_n):
        for r in range(rows_n):
            gx0 = x0 + t + c * iw + 0.012
            gx1 = x0 + t + (c + 1) * iw - 0.012
            gz0 = z0 + 0.045 + r * ih + 0.012
            gz1 = z0 + 0.045 + (r + 1) * ih - 0.012
            if (c, r) in closed_pattern:
                bm_add_box(bm, gx0, gx1, y1 - 0.022, y1 - 0.002, gz0, gz1, mat_idx=1, bevel=0.002)
                gxm = 0.5 * (gx0 + gx1)
                gzm = 0.5 * (gz0 + gz1)
                bm_add_box(bm, gxm - 0.030, gxm + 0.030, y1 - 0.002, y1 + 0.014, gzm - 0.016, gzm - 0.004, mat_idx=2, bevel=0.002)
                bm_add_box(bm, gxm - 0.028, gxm + 0.028, y1 - 0.002, y1 + 0.004, gzm + 0.012, gzm + 0.042, mat_idx=2, bevel=0.001)
                bm_add_box(bm, gxm - 0.022, gxm + 0.022, y1 + 0.003, y1 + 0.006, gzm + 0.016, gzm + 0.038, mat_idx=4)
            else:
                bm_add_box(bm, gx0 + 0.015, gx1 - 0.020, y0 + 0.06, y1 - 0.07, gz0, gz0 + 0.018, mat_idx=4)

    # Intercomunicador vintage arriba a la izquierda del casillero SE
    bm_add_box(bm, -1.92, -1.66, 28.54, 28.72, z1, z1 + 0.068, mat_idx=3, bevel=0.006)
    for k_g in range(5):
        gz_i = z1 + 0.016 + k_g * 0.009
        bm_add_box(bm, -1.89, -1.77, 28.720, 28.726, gz_i, gz_i + 0.004, mat_idx=2)
    for kx_i in (-1.73, -1.69):
        bm_add_cyl(bm, Vector((kx_i, 28.720, z1 + 0.028)), Vector((kx_i, 28.738, z1 + 0.028)), 0.011, 0.009, segs=14, mat_idx=2)
    bm_add_cyl(bm, Vector((-1.69, 28.720, z1 + 0.052)), Vector((-1.69, 28.728, z1 + 0.052)), 0.005, 0.005, segs=10, mat_idx=5)

    bm_assign_world_box_uvs(bm, tile_m=0.85)
    finish_obj(
        bm, "M2_Casillero_Fichas_Vuelo", col,
        [mats["madera_crema"], mats["gaveta_oscura"], mats["cromo"], mats["alu_oscuro"], mats["papel_blanco"], mats["led_rojo"]],
        smooth=False,
    )

    # 2. Tablero eléctrico UPS-1 reubicado en pared Este mirando hacia -X (Y[29.37, 29.85])
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    # Mats: 0=tablero_beige, 1=alu_cepillado, 2=etiqueta_elec, 3=led_verde, 4=led_ambar, 5=alu_oscuro
    bm_add_box(bm, -1.265, -1.135, 29.37, 29.85, 13.38, 14.08, mat_idx=0, bevel=0.008)
    bm_add_box(bm, -1.278, -1.265, 29.385, 29.605, 13.40, 14.06, mat_idx=0, bevel=0.004)
    bm_add_box(bm, -1.278, -1.265, 29.615, 29.835, 13.40, 14.06, mat_idx=0, bevel=0.004)
    for hy_t in (29.378, 29.842):
        for hz_t in (13.52, 13.94):
            bm_add_cyl(bm, Vector((-1.272, hy_t, hz_t - 0.032)), Vector((-1.272, hy_t, hz_t + 0.032)), 0.009, 0.009, segs=12, mat_idx=1)
    # Manilla vertical + cerradura en cara -X
    bm_add_box(bm, -1.306, -1.296, 29.575, 29.587, 13.700, 13.790, mat_idx=1, bevel=0.002)
    bm_add_box(bm, -1.298, -1.278, 29.575, 29.587, 13.706, 13.718, mat_idx=1, bevel=0.001)
    bm_add_box(bm, -1.298, -1.278, 29.575, 29.587, 13.772, 13.784, mat_idx=1, bevel=0.001)
    bm_add_cyl(bm, Vector((-1.278, 29.640, 13.745)), Vector((-1.289, 29.640, 13.745)), 0.013, 0.013, segs=16, mat_idx=1)
    bm_add_cyl(bm, Vector((-1.287, 29.640, 13.745)), Vector((-1.293, 29.640, 13.745)), 0.008, 0.008, segs=12, mat_idx=5)
    # LEDs piloto verde/ámbar
    bm_add_cyl(bm, Vector((-1.278, 29.780, 14.00)), Vector((-1.290, 29.780, 14.00)), 0.009, 0.009, segs=12, mat_idx=3)
    bm_add_cyl(bm, Vector((-1.278, 29.740, 14.00)), Vector((-1.290, 29.740, 14.00)), 0.009, 0.009, segs=12, mat_idx=4)
    # Etiqueta PELIGRO 220V mirando a -X (izquierda=+Y, derecha=-Y)
    bm_add_uv_quad(
        bm, uv,
        Vector((-1.280, 29.805, 13.68)),
        Vector((-1.280, 29.655, 13.68)),
        Vector((-1.280, 29.655, 13.86)),
        Vector((-1.280, 29.805, 13.86)),
        mat_idx=2,
    )
    # 3 tubos conduit EMT al zócalo Este (X=-1.168)
    for cy_t in (29.46, 29.61, 29.76):
        bm_add_cyl(bm, Vector((-1.168, cy_t, 13.308)), Vector((-1.168, cy_t, 13.384)), 0.013, 0.013, segs=14, mat_idx=1)
        bm_add_cyl(bm, Vector((-1.168, cy_t, 13.372)), Vector((-1.168, cy_t, 13.384)), 0.019, 0.019, segs=14, mat_idx=1)
        bm_add_box(bm, -1.178, -1.135, cy_t - 0.022, cy_t + 0.022, 13.338, 13.348, mat_idx=5, bevel=0.0015)
    bm_assign_world_box_uvs(bm, tile_m=0.65, skip_mat_idxs=(2,))
    finish_obj(bm, "M2_Tablero_Electrico_TWR", col, [mats["tablero_beige"], mats["alu_cepillado"], mats["etiqueta_elec"], mats["led_verde"], mats["led_ambar"], mats["alu_oscuro"]], smooth=False)

    # 3. Unidad de aire acondicionado fan-coil compacta en pared Este (al Sur de la consola Este Y=30.52)
    bm = bmesh.new()
    bm_add_box(bm, -1.365, -1.140, 29.92, 30.46, 13.21, 13.94, mat_idx=0, bevel=0.012)
    bm_add_box(bm, -1.372, -1.362, 29.97, 30.41, 13.30, 13.64, mat_idx=1, bevel=0.002)
    for k in range(7):
        lz = 13.33 + k * 0.044
        bm_add_box(bm, -1.378, -1.366, 29.98, 30.40, lz, lz + 0.016, mat_idx=0)
    bm_add_box(bm, -1.325, -1.175, 29.97, 30.41, 13.936, 13.952, mat_idx=1, bevel=0.003)
    for l_i in range(3):
        lx_d = -1.302 + l_i * 0.048
        bm_add_box(bm, lx_d - 0.006, lx_d + 0.006, 29.99, 30.39, 13.946, 13.960, mat_idx=0)
    bm_add_box(bm, -1.372, -1.362, 30.28, 30.39, 13.78, 13.84, mat_idx=1)
    bm_add_box(bm, -1.374, -1.370, 30.30, 30.37, 13.798, 13.822, mat_idx=2)
    # Termostato mural compacto al Sur del A/C
    bm_add_box(bm, -1.162, -1.132, 29.865, 29.915, 13.78, 13.92, mat_idx=0, bevel=0.005)
    bm_add_box(bm, -1.165, -1.160, 29.874, 29.906, 13.84, 13.89, mat_idx=2)
    bm_assign_world_box_uvs(bm, tile_m=0.60)
    finish_obj(bm, "M2_Aire_Acondicionado_Consola", col, [mats["hvac_blanco"], mats["alu_oscuro"], mats["led_verde"]], smooth=False)

    # 4. Placa mural EXTINTOR CO2 reubicada junto al casillero SE (ex = -2.22)
    ex = -2.22
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    bm_add_box(bm, ex - 0.11, ex + 0.11, 28.435, 28.445, 13.86, 14.08, mat_idx=0, bevel=0.002)
    bm_add_uv_quad(
        bm, uv,
        Vector((ex + 0.105, 28.447, 13.865)),
        Vector((ex - 0.105, 28.447, 13.865)),
        Vector((ex - 0.105, 28.447, 14.075)),
        Vector((ex + 0.105, 28.447, 14.075)),
        mat_idx=1,
    )
    finish_obj(bm, "M2_Senal_Extintor", col, [mats["papel_blanco"], mats["senal_ext"]], smooth=False)


# ==============================================================================
# CABINA DUAL TWR — SIMULADOR 360° (3× EPSON EB-810E + BLACKOUT + SILLAS EVAL)
# ==============================================================================
def _build_epson_eb810e_mesh(mats: dict[str, bpy.types.Material]) -> bpy.types.Mesh:
    """Epson EB-810E UST (0.695 x 0.341 x 0.156 m) fotorrealista con bahía I/O trasera y soporte spider 4 brazos."""
    bm = bmesh.new()
    # Mats: 0=chasis blanco, 1=alu_oscuro, 2=optica_off, 3=alu_cepillado, 4=led_verde, 5=goma_negra
    hw, hd, h = 0.3475, 0.1705, 0.156
    # Chasis principal biselado + franja perimetral media de aluminio cepillado
    bm_add_box(bm, -hw, hw, -hd, hd, 0.0, h, mat_idx=0, bevel=0.012, bevel_segs=3)
    bm_add_box(bm, -hw - 0.002, hw + 0.002, -hd - 0.001, hd + 0.001, 0.068, 0.075, mat_idx=3, bevel=0.001)
    # Tapa superior / cara inferior visible desde cabina + nervaduras sutiles + tornillos
    bm_add_box(bm, -hw + 0.02, hw - 0.02, -hd + 0.02, hd - 0.02, -0.004, 0.004, mat_idx=0, bevel=0.003)
    for rx in (-0.28, 0.28):
        for ry in (-0.12, 0.12):
            bm_add_cyl(bm, Vector((rx, ry, -0.006)), Vector((rx, ry, -0.003)), 0.005, 0.005, segs=10, mat_idx=1)
    # Bisel óptico inferior-frontal UST (visible desde cabina bajo montaje invertido)
    bm_add_box(bm, -0.105, 0.105, hd - 0.095, hd - 0.015, -0.009, -0.004, mat_idx=1, bevel=0.002)
    # Cavidad óptica escalonada UST (0.16:1) en cara frontal +Y
    bm_add_box(bm, -0.115, 0.115, hd - 0.055, hd + 0.002, 0.036, 0.132, mat_idx=1, bevel=0.004)
    bm_add_box(bm, -0.095, 0.095, hd - 0.042, hd - 0.028, 0.048, 0.122, mat_idx=2, bevel=0.003)
    bm_add_cyl(bm, Vector((-0.072, hd - 0.030, 0.085)), Vector((0.072, hd - 0.030, 0.085)), 0.028, 0.028, segs=18, mat_idx=2)
    # Rejillas laterales de ventilación (izquierda/derecha)
    for sx in (-1.0, 1.0):
        x0, x1 = (hw - 0.002, hw + 0.005) if sx > 0 else (-hw - 0.005, -hw + 0.002)
        for k in range(7):
            yk = -0.12 + k * 0.038
            bm_add_box(bm, x0, x1, yk - 0.010, yk + 0.010, 0.030, 0.126, mat_idx=1)
    # Franja frontal oscura + LEDs de estado verdes
    bm_add_box(bm, -0.30, -0.14, hd - 0.002, hd + 0.004, 0.042, 0.072, mat_idx=1, bevel=0.002)
    for lx in (-0.275, -0.250):
        bm_add_cyl(bm, Vector((lx, hd + 0.002, 0.057)), Vector((lx, hd + 0.007, 0.057)), 0.005, 0.005, segs=10, mat_idx=4)

    # Cara trasera -Y fotorrealista: bahía I/O empotrada, rejillas y cable umbilical
    bm_add_box(bm, -0.20, 0.08, -hd - 0.004, -hd + 0.012, 0.028, 0.098, mat_idx=1, bevel=0.003)
    for px, pw, pz, ph in (
        (-0.178, 0.022, 0.054, 0.010),  # HDMI 1
        (-0.148, 0.022, 0.054, 0.010),  # HDMI 2
        (-0.114, 0.020, 0.052, 0.018),  # HDBaseT/RJ45
        (-0.084, 0.018, 0.052, 0.018),  # LAN
        (-0.050, 0.026, 0.054, 0.014),  # RS-232
        (-0.014, 0.018, 0.054, 0.010),  # USB-A
        (0.026, 0.032, 0.048, 0.024),   # IEC AC inlet
    ):
        bm_add_box(bm, px - 0.5 * pw, px + 0.5 * pw, -hd - 0.008, -hd - 0.002, pz - 0.5 * ph, pz + 0.5 * ph, mat_idx=3, bevel=0.001)
    for k in range(6):
        xk = 0.12 + k * 0.028
        bm_add_box(bm, xk - 0.007, xk + 0.007, -hd - 0.004, -hd + 0.002, 0.028, 0.128, mat_idx=1)
    bm_add_cyl(bm, Vector((-0.26, -hd - 0.001, 0.056)), Vector((-0.26, -hd - 0.006, 0.056)), 0.0045, 0.0045, segs=10, mat_idx=4)
    c_umb = [
        Vector((-0.148, -hd - 0.008, 0.054)),
        Vector((-0.148, -hd - 0.040, 0.082)),
        Vector((-0.105, -hd - 0.038, 0.168)),
        Vector((-0.032, -0.024, 0.205)),
    ]
    for a, b in zip(c_umb, c_umb[1:]):
        bm_add_cyl(bm, a, b, 0.006, 0.006, segs=10, mat_idx=5)

    # Soporte industrial spider de 4 brazos con pernos cromados + rótula tilt/roll + escudete blanco techo (Z=0.234)
    bm_add_box(bm, -0.068, 0.068, -0.052, 0.052, h + 0.016, h + 0.030, mat_idx=1, bevel=0.003)
    for sx, sy in ((-1.0, -1.0), (1.0, -1.0), (-1.0, 1.0), (1.0, 1.0)):
        p_arm0 = Vector((sx * 0.045, sy * 0.032, h + 0.023))
        p_arm1 = Vector((sx * 0.145, sy * 0.095, h + 0.008))
        bm_add_cyl(bm, p_arm0, p_arm1, 0.008, 0.007, segs=10, mat_idx=1)
        bm_add_cyl(bm, Vector((p_arm1.x, p_arm1.y, h)), Vector((p_arm1.x, p_arm1.y, h + 0.018)), 0.006, 0.006, segs=10, mat_idx=3)
    bm_add_cyl(bm, Vector((0.0, 0.0, h + 0.030)), Vector((0.0, 0.0, h + 0.048)), 0.030, 0.028, segs=18, mat_idx=3)
    bm_add_cyl(bm, Vector((0.0, 0.0, h + 0.048)), Vector((0.0, 0.0, 0.220)), 0.022, 0.022, segs=18, mat_idx=1)
    bm_add_cyl(bm, Vector((0.0, 0.0, 0.220)), Vector((0.0, 0.0, 0.234)), 0.072, 0.072, segs=24, mat_idx=0)

    bm_assign_world_box_uvs(bm, tile_m=0.50)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("M2_Proyector_EB810E_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for m in (mats["eb810e_chasis"], mats["alu_oscuro"], mats["eb810e_optica_off"], mats["alu_cepillado"], mats["led_verde"], mats["goma_negra"]):
        mesh.materials.append(m)
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(38.0)
    mesh.update()
    return mesh


def _build_eb810e_laser_mesh(mats: dict[str, bpy.types.Material]) -> bpy.types.Mesh:
    """Elemento óptico láser sutil activo en Modo Simulador (1 mm delante/abajo de los biseles EB-810E, cero solapamiento)."""
    bm = bmesh.new()
    hd = 0.1705
    bm_add_box(bm, -0.078, 0.078, hd + 0.003, hd + 0.009, 0.054, 0.116, mat_idx=0, bevel=0.003)
    bm_add_box(bm, -0.078, 0.078, hd - 0.078, hd - 0.032, -0.014, -0.010, mat_idx=0, bevel=0.0015)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("M2_EB810E_Optica_Activa_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mats["eb810e_laser_on"])
    mesh.update()
    return mesh


def _build_eval_chair_mesh(name: str, deployed: bool, mats: dict[str, bpy.types.Material]) -> bpy.types.Mesh:
    """Silla replegable de pared para evaluadores (anclada sobre zócalo Z_local>=0.14; mirando +Y)."""
    bm = bmesh.new()
    # Mats: 0=alu_oscuro, 1=alu_cepillado, 2=eval_tapiz, 3=goma_negra
    # Placa mural pesada apernada (X[-0.22, 0.22], Y[0.0, 0.018], Z[0.15, 0.80])
    bm_add_box(bm, -0.18, 0.18, 0.0, 0.018, 0.16, 0.78, mat_idx=0, bevel=0.004)
    # 4 pernos de anclaje cromados
    for bx in (-0.145, 0.145):
        for bz in (0.20, 0.74):
            bm_add_cyl(bm, Vector((bx, 0.018, bz)), Vector((bx, 0.028, bz)), 0.009, 0.009, segs=12, mat_idx=1)
    # Ménsulas laterales + eje/bisagra CNC de aluminio cepillado
    for sx in (-0.19, 0.19):
        bm_add_box(bm, sx - 0.016, sx + 0.016, 0.018, 0.105, 0.34, 0.48, mat_idx=0, bevel=0.004)
    bm_add_cyl(bm, Vector((-0.215, 0.088, 0.425)), Vector((0.215, 0.088, 0.425)), 0.013, 0.013, segs=16, mat_idx=1)
    # Respaldo ergonómico tapizado con carcasa trasera oscura
    xf_bk = Matrix.Translation((0.0, 0.056, 0.72)) @ Euler((math.radians(-6.0), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
    bm_add_box(bm, -0.22, 0.22, -0.028, -0.008, -0.22, 0.22, mat_idx=0, bevel=0.012, matrix=xf_bk)
    bm_add_box(bm, -0.21, 0.21, -0.008, 0.032, -0.21, 0.21, mat_idx=2, bevel=0.016, matrix=xf_bk)

    if deployed:
        # Asiento ergonómico horizontal desplegado (Z=0.45 m -> mundo 13.64 m, max_Y=0.48 m)
        bm_add_box(bm, -0.22, 0.22, 0.08, 0.46, 0.405, 0.422, mat_idx=0, bevel=0.008)
        bm_add_box(bm, -0.215, 0.215, 0.075, 0.478, 0.422, 0.468, mat_idx=2, bevel=0.018)
        # Brazos de soporte inferiores diagonales + apoyabrazos abatibles laterales
        for sx in (-0.19, 0.19):
            bm_add_cyl(bm, Vector((sx, 0.030, 0.22)), Vector((sx, 0.34, 0.405)), 0.012, 0.012, segs=12, mat_idx=1)
            bm_add_box(bm, sx * 1.18 - 0.018, sx * 1.18 + 0.018, 0.06, 0.31, 0.61, 0.638, mat_idx=3, bevel=0.006)
            bm_add_cyl(bm, Vector((sx * 1.18, 0.08, 0.43)), Vector((sx * 1.18, 0.08, 0.615)), 0.011, 0.011, segs=10, mat_idx=0)
    else:
        # Asiento abatido verticalmente contra respaldo (86°, prof. máx <= 0.17 m desde pared Sur!)
        xf_st = Matrix.Translation((0.0, 0.132, 0.615)) @ Euler((math.radians(-86.0), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
        bm_add_box(bm, -0.22, 0.22, -0.19, 0.19, -0.012, 0.006, mat_idx=0, bevel=0.008, matrix=xf_st)
        bm_add_box(bm, -0.215, 0.215, -0.19, 0.19, 0.006, 0.038, mat_idx=2, bevel=0.014, matrix=xf_st)
        # Apoyabrazos plegados hacia abajo a los costados
        for sx in (-0.19, 0.19):
            bm_add_box(bm, sx * 1.18 - 0.016, sx * 1.18 + 0.016, 0.04, 0.072, 0.44, 0.66, mat_idx=3, bevel=0.005)

    bm_assign_world_box_uvs(bm, tile_m=0.50)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for m in (mats["alu_oscuro"], mats["alu_cepillado"], mats["eval_tapiz"], mats["goma_negra"]):
        mesh.materials.append(m)
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(40.0)
    mesh.update()
    return mesh


def build_simulator_system(
    col_fixed: bpy.types.Collection,
    col_real: bpy.types.Collection,
    col_sim: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    # --- A. HARDWARE FIJO SIEMPRE VISIBLE (M2_Sim_Hardware_Fijo) ---
    # 1. 4 cajones motorizados perimetrales verticales en techo (Z[15.812, 15.878])
    bm = bmesh.new()
    bm_add_box(bm, -5.023, -1.077, 32.197, 32.273, 15.812, 15.878, mat_idx=0, bevel=0.005)  # Norte
    bm_add_box(bm, -5.023, -1.077, 28.367, 28.443, 15.812, 15.878, mat_idx=0, bevel=0.005)  # Sur
    bm_add_box(bm, -1.153, -1.077, 28.443, 32.197, 15.812, 15.878, mat_idx=0, bevel=0.005)  # Este
    bm_add_box(bm, -5.023, -4.947, 28.443, 32.197, 15.812, 15.878, mat_idx=0, bevel=0.005)  # Oeste
    # Ranuras inferiores oscuras por donde desciende la tela a plomo (90°)
    bm_add_box(bm, -4.985, -1.115, 32.226, 32.244, 15.810, 15.814, mat_idx=1)
    bm_add_box(bm, -4.985, -1.115, 28.396, 28.414, 15.810, 15.814, mat_idx=1)
    bm_add_box(bm, -1.124, -1.106, 28.405, 32.235, 15.810, 15.814, mat_idx=1)
    bm_add_box(bm, -4.994, -4.976, 28.405, 32.235, 15.810, 15.814, mat_idx=1)
    bm_assign_world_box_uvs(bm, tile_m=0.60)
    finish_obj(bm, "M2_Sim_Cajones_Techo_360", col_fixed, [mats["alu_oscuro"], mats["goma_negra"]], smooth=False)

    # 2. 5 rieles guía verticales delgados (2.2 x 2.2 cm, Z[14.203, 15.812])
    bm = bmesh.new()
    for gx, gy in (
        (-4.985, 32.235),  # NO
        (-1.115, 32.235),  # NE
        (-1.115, 28.405),  # SE
        (-4.985, 28.405),  # SO
        (-4.985, 29.220),  # Jamba Norte puerta O
    ):
        bm_add_box(bm, gx - 0.011, gx + 0.011, gy - 0.011, gy + 0.011, 14.203, 15.812, mat_idx=0, bevel=0.002)
    bm_assign_world_box_uvs(bm, tile_m=0.50)
    finish_obj(bm, "M2_Sim_Rieles_Guia_360", col_fixed, [mats["alu_oscuro"]], smooth=False)

    # 3. Mini cajón y guías blackout dedicados sobre mirilla de puerta Oeste (libre de herrajes X<=-5.121)
    bm = bmesh.new()
    bm_add_box(bm, -5.118, -5.090, 28.565, 29.015, 14.945, 14.980, mat_idx=0, bevel=0.003)
    bm_add_box(bm, -5.118, -5.106, 28.565, 28.582, 14.190, 14.945, mat_idx=0, bevel=0.002)
    bm_add_box(bm, -5.118, -5.106, 28.998, 29.015, 14.190, 14.945, mat_idx=0, bevel=0.002)
    bm_assign_world_box_uvs(bm, tile_m=0.40)
    finish_obj(bm, "M2_Sim_Cajon_Puerta_Oeste", col_fixed, [mats["alu_oscuro"]], smooth=False)

    # 4. Panel mural AV táctil ("MODO REAL / MODO SIMULADOR") junto a puerta Oeste
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    bm_add_box(bm, -4.968, -4.942, 29.24, 29.44, 13.66, 13.92, mat_idx=0, bevel=0.005)
    bm_add_uv_quad(
        bm, uv,
        Vector((-4.940, 29.254, 13.676)),
        Vector((-4.940, 29.426, 13.676)),
        Vector((-4.940, 29.426, 13.904)),
        Vector((-4.940, 29.254, 13.904)),
        mat_idx=1,
    )
    bm_assign_world_box_uvs(bm, tile_m=0.40, skip_mat_idxs=(1,))
    finish_obj(bm, "M2_Sim_Panel_Control_Dual", col_fixed, [mats["alu_oscuro"], mats["sim_panel_ctrl"]], smooth=False)

    # 5. Tres proyectores Epson EB-810E (INSTANCIADOS, > 2.40 m libres bajo chasis -> Z=15.644 -> 2.454 m)
    proj_mesh = _build_epson_eb810e_mesh(mats)
    proj_poses = [
        ("Norte", (-3.050, 31.725, 15.644), 0.0),
        ("Oeste", (-4.420, 30.730, 15.644), 90.0),
        ("Este", (-1.680, 30.730, 15.644), -90.0),
    ]
    for tag, loc, yaw in proj_poses:
        place_asset_instance(col_fixed, f"M2_Proyector_EB810E_{tag}", proj_mesh, loc, yaw_deg=yaw)

    # --- B. ESTADO MODO REAL (M2_Sim_Estado_REAL) ---
    # 1. Barras inferiores recogidas discretamente bajo ranura de cajones (cristales 360° 100% despejados)
    bm = bmesh.new()
    bm_add_box(bm, -4.972, -1.128, 32.228, 32.242, 15.796, 15.812, mat_idx=0, bevel=0.002)
    bm_add_box(bm, -4.972, -1.128, 28.398, 28.412, 15.796, 15.812, mat_idx=0, bevel=0.002)
    bm_add_box(bm, -1.122, -1.108, 28.418, 32.222, 15.796, 15.812, mat_idx=0, bevel=0.002)
    bm_add_box(bm, -4.992, -4.978, 28.418, 32.222, 15.796, 15.812, mat_idx=0, bevel=0.002)
    bm_add_box(bm, -5.116, -5.106, 28.584, 28.996, 14.934, 14.945, mat_idx=0, bevel=0.002)
    bm_assign_world_box_uvs(bm, tile_m=0.50)
    finish_obj(bm, "M2_Sim_Barras_Recogidas_360", col_real, [mats["alu_cepillado"]], smooth=False)

    # 2. Tres sillas replegables evaluadores PLEGADAS (INSTANCIADAS en pared Sur)
    eval_folded_mesh = _build_eval_chair_mesh("M2_Silla_Evaluador_Plegada_Mesh", False, mats)
    eval_xs = (-3.76, -3.22, -2.68)
    for idx, ex in enumerate(eval_xs, start=1):
        place_asset_instance(col_real, f"M2_Silla_Evaluador_Pleg_{idx}", eval_folded_mesh, (ex, 28.434, 13.191), yaw_deg=0.0)

    # --- C. ESTADO MODO SIMULADOR 360° (M2_Sim_Estado_SIMULADOR) ---
    # 1. Tres pantallas frontales verticales de proyección 270° (cara interior ALR panorámica + exterior blackout)
    def _build_proj_screen(name: str, p_bl: Vector, p_br: Vector, p_tr: Vector, p_tl: Vector, normal_in: Vector, mat_alr: bpy.types.Material) -> None:
        bm_s = bmesh.new()
        uv_s = bm_s.loops.layers.uv.new("UVMap")
        off_out = -normal_in * 0.006
        # Cara interior proyectada (normal mirando adentro)
        bm_add_uv_quad(bm_s, uv_s, p_bl, p_br, p_tr, p_tl, mat_idx=0)
        # Cara exterior 100% blackout negro opaco (winding invertido)
        bm_add_uv_quad(bm_s, uv_s, p_br + off_out, p_bl + off_out, p_tl + off_out, p_tr + off_out, mat_idx=1)
        # Barra inferior de peso y sello anti-luz sobre repisa Z=14.201
        xs = [p.x for p in (p_bl, p_br, p_bl + off_out, p_br + off_out)]
        ys = [p.y for p in (p_bl, p_br, p_bl + off_out, p_br + off_out)]
        bm_add_box(bm_s, min(xs) - 0.003, max(xs) + 0.003, min(ys) - 0.003, max(ys) + 0.003, 14.203, 14.228, mat_idx=2, bevel=0.002)
        finish_obj(bm_s, name, col_sim, [mat_alr, mats["sim_blackout_ext"], mats["alu_oscuro"]], smooth=False, recalc_normals=False)

    # Oeste (X=-4.981, mirando +X; u=0 Sur -> u=1 NO)
    _build_proj_screen(
        "M2_Sim_Pantalla_Oeste",
        Vector((-4.981, 29.220, 14.203)), Vector((-4.981, 32.235, 14.203)),
        Vector((-4.981, 32.235, 15.812)), Vector((-4.981, 29.220, 15.812)),
        Vector((1.0, 0.0, 0.0)), mats["sim_proj_w"],
    )
    # Norte (Y=32.231, mirando -Y; u=0 NO -> u=1 NE)
    _build_proj_screen(
        "M2_Sim_Pantalla_Norte",
        Vector((-4.985, 32.231, 14.203)), Vector((-1.115, 32.231, 14.203)),
        Vector((-1.115, 32.231, 15.812)), Vector((-4.985, 32.231, 15.812)),
        Vector((0.0, -1.0, 0.0)), mats["sim_proj_n"],
    )
    # Este (X=-1.119, mirando -X; u=0 NE -> u=1 Sur)
    _build_proj_screen(
        "M2_Sim_Pantalla_Este",
        Vector((-1.119, 32.235, 14.203)), Vector((-1.119, 28.405, 14.203)),
        Vector((-1.119, 28.405, 15.812)), Vector((-1.119, 32.235, 15.812)),
        Vector((-1.0, 0.0, 0.0)), mats["sim_proj_e"],
    )

    # 2. Persiana blackout Sur 100% opaca (ambas caras negro mate)
    bm_bo = bmesh.new()
    bm_add_box(bm_bo, -4.985, -1.115, 28.403, 28.409, 14.203, 15.812, mat_idx=0)
    bm_add_box(bm_bo, -4.985, -1.115, 28.400, 28.412, 14.203, 14.228, mat_idx=1, bevel=0.002)
    bm_assign_world_box_uvs(bm_bo, tile_m=0.60)
    finish_obj(bm_bo, "M2_Sim_Blackout_Sur", col_sim, [mats["sim_blackout_int"], mats["alu_oscuro"]], smooth=False)

    # 3. Estor blackout dedicado sobre mirilla de puerta Oeste (cero colisión con hoja/marco/herrajes)
    bm_ed = bmesh.new()
    bm_add_box(bm_ed, -5.116, -5.108, 28.578, 29.002, 14.190, 14.945, mat_idx=0)
    bm_add_box(bm_ed, -5.118, -5.106, 28.578, 29.002, 14.190, 14.212, mat_idx=1, bevel=0.002)
    bm_assign_world_box_uvs(bm_ed, tile_m=0.40)
    finish_obj(bm_ed, "M2_Sim_Estor_Puerta_Oeste", col_sim, [mats["sim_blackout_int"], mats["alu_oscuro"]], smooth=False)

    # 4. Blackout sobrepuerta Oeste + faldón superior y aletas laterales anti-filtración de luz
    bm_sp = bmesh.new()
    bm_add_box(bm_sp, -4.987, -4.981, 28.405, 29.220, 15.172, 15.812, mat_idx=0)  # Paño vertical sobre dintel
    bm_add_box(bm_sp, -5.134, -4.985, 28.405, 29.220, 15.172, 15.188, mat_idx=0)  # Faldón horizontal superior
    bm_add_box(bm_sp, -5.122, -4.988, 28.395, 28.407, 14.203, 15.172, mat_idx=0)  # Aleta lateral Sur (sobre repisa)
    bm_add_box(bm_sp, -5.122, -4.988, 29.212, 29.224, 14.203, 15.172, mat_idx=0)  # Aleta lateral Norte (sobre repisa)
    bm_assign_world_box_uvs(bm_sp, tile_m=0.50)
    finish_obj(bm_sp, "M2_Sim_Blackout_Sobrepuerta", col_sim, [mats["sim_blackout_int"]], smooth=False)

    # 5. Tres ópticas láser sutiles encendidas (INSTANCIADAS)
    laser_mesh = _build_eb810e_laser_mesh(mats)
    for tag, loc, yaw in proj_poses:
        place_asset_instance(col_sim, f"M2_EB810E_Optica_Activa_{tag}", laser_mesh, loc, yaw_deg=yaw)

    # 6. Tres sillas replegables evaluadores DESPLEGADAS (INSTANCIADAS en pared Sur)
    eval_dep_mesh = _build_eval_chair_mesh("M2_Silla_Evaluador_Desplegada_Mesh", True, mats)
    for idx, ex in enumerate(eval_xs, start=1):
        place_asset_instance(col_sim, f"M2_Silla_Evaluador_Desp_{idx}", eval_dep_mesh, (ex, 28.434, 13.191), yaw_deg=0.0)


def set_modo_simulador(scene: bpy.types.Scene, activo: bool) -> None:
    """Alterna la Cabina Dual TWR entre Modo REAL (False) y Modo SIMULADOR 360° (True)."""
    activo = bool(activo)
    scene["twr_modo_simulador"] = activo

    col_fixed = bpy.data.collections.get(COL_SIM_FIXED)
    col_real = bpy.data.collections.get(COL_SIM_REAL)
    col_sim = bpy.data.collections.get(COL_SIM_ACTIVE)
    if col_fixed is not None:
        col_fixed.hide_viewport = False
        col_fixed.hide_render = False
    if col_real is not None:
        col_real.hide_viewport = activo
        col_real.hide_render = activo
    if col_sim is not None:
        col_sim.hide_viewport = not activo
        col_sim.hide_render = not activo

    led_mat = bpy.data.materials.get("LED_Techo_Cabina_TWR")
    if led_mat is not None and led_mat.use_nodes and led_mat.node_tree is not None:
        bsdf = get_bsdf(led_mat)
        if bsdf is not None:
            set_sock(bsdf, ("Emission Strength",), 0.15 if activo else 4.2)

    light_targets = {
        "M2_Luz_Techo_Norte": 0.5 if activo else 42.0,
        "M2_Luz_Techo_Sur": 0.4 if activo else 36.0,
        "M2_Luz_Consola_O": 1.8 if activo else 6.0,
        "M2_Luz_Consola_E": 1.8 if activo else 6.0,
    }
    for lname, energy in light_targets.items():
        lobj = bpy.data.objects.get(lname)
        if lobj is not None and lobj.type == "LIGHT":
            lobj.data.energy = energy

    scene.view_settings.exposure = 0.12 if activo else 0.0


# ==============================================================================
# ILUMINACIÓN Y CÁMARAS QA
# ==============================================================================
def add_camera(
    col: bpy.types.Collection,
    name: str,
    loc: tuple[float, float, float],
    target: tuple[float, float, float],
    lens: float = 24.0,
    ortho_scale: float | None = None,
) -> bpy.types.Object:
    old = bpy.data.objects.get(name)
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    cd = bpy.data.cameras.new(name)
    cd.clip_start = 0.05
    cd.clip_end = 500.0
    if ortho_scale is not None:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho_scale
    else:
        cd.type = "PERSP"
        cd.lens = lens
    co = bpy.data.objects.new(name, cd)
    co.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    if abs(direction.x) < 1e-4 and abs(direction.y) < 1e-4:
        co.rotation_euler = (0.0, 0.0, 0.0)
    else:
        co.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(co)
    return co


def add_area_light(
    col: bpy.types.Collection,
    name: str,
    loc: tuple[float, float, float],
    target: tuple[float, float, float],
    energy: float,
    color: tuple[float, float, float],
    size_x: float,
    size_y: float,
    spread_deg: float = 115.0,
) -> bpy.types.Object:
    old = bpy.data.objects.get(name)
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    ld = bpy.data.lights.new(name, type="AREA")
    ld.shape = "RECTANGLE"
    ld.size = size_x
    ld.size_y = size_y
    ld.energy = energy
    ld.color = color
    ld.spread = math.radians(spread_deg)
    lo = bpy.data.objects.new(name, ld)
    lo.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    if abs(direction.x) < 1e-4 and abs(direction.y) < 1e-4:
        lo.rotation_euler = (0.0, 0.0, 0.0)
    else:
        lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(lo)
    return lo


def build_lighting_and_cameras(col_cam: bpy.types.Collection) -> list[tuple[str, str, bool]]:
    add_area_light(col_cam, "M2_Luz_Techo_Norte", (-3.05, 31.35, 15.80), (-3.05, 31.35, 13.19), 42.0, (1.0, 0.98, 0.94), 1.8, 0.75, 115.0)
    add_area_light(col_cam, "M2_Luz_Techo_Sur", (-3.05, 29.40, 15.80), (-3.05, 29.40, 13.19), 36.0, (1.0, 0.98, 0.95), 1.8, 0.75, 115.0)
    add_area_light(col_cam, "M2_Luz_Consola_O", (-3.65, 31.35, 13.90), (-3.65, 31.35, 13.20), 6.0, (1.0, 0.88, 0.72), 0.7, 0.35, 120.0)
    add_area_light(col_cam, "M2_Luz_Consola_E", (-2.45, 31.35, 13.90), (-2.45, 31.35, 13.20), 6.0, (1.0, 0.88, 0.72), 0.7, 0.35, 120.0)

    out: list[tuple[str, str, bool]] = []
    for cname, loc, tgt, lens, ortho, fname, modo_sim in QA_SPECS:
        add_camera(col_cam, cname, loc, tgt, lens=lens, ortho_scale=ortho)
        out.append((cname, fname, modo_sim))
    bpy.context.scene.camera = bpy.data.objects["CAM_M2_QA_01_Puerta_Consola_N"]
    return out


# ==============================================================================
# VALIDACIÓN AUTOMÁTICA (14 INVARIANTES: COLISIONES, INMUTABILIDAD, DUAL, PBR)
# ==============================================================================
def world_bbox(obj: bpy.types.Object, depsgraph: bpy.types.Depsgraph | None = None) -> tuple[list[float], list[float]]:
    if obj.type == "MESH":
        ev = obj.evaluated_get(depsgraph) if depsgraph is not None else obj
        pts = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
    else:
        pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box] if obj.bound_box else [obj.matrix_world.translation]
    bmin = [min(p[i] for p in pts) for i in range(3)]
    bmax = [max(p[i] for p in pts) for i in range(3)]
    return bmin, bmax


def world_bvh(obj: bpy.types.Object, depsgraph: bpy.types.Depsgraph) -> BVHTree:
    eval_obj = obj.evaluated_get(depsgraph)
    mesh = eval_obj.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.transform(bm, matrix=eval_obj.matrix_world, verts=bm.verts)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    eval_obj.to_mesh_clear()
    return tree


def _collect_upstream_tex_images(socket: Any, visited: set[Any] | None = None) -> list[bpy.types.Image]:
    if visited is None:
        visited = set()
    imgs: list[bpy.types.Image] = []
    if socket is None or not socket.is_linked:
        return imgs
    for link in socket.links:
        node = link.from_node
        if node in visited:
            continue
        visited.add(node)
        if node.type == "TEX_IMAGE":
            if node.image is not None:
                imgs.append(node.image)
            continue
        for inp in node.inputs:
            if inp.is_linked and inp.name not in ("Vector",):
                imgs.extend(_collect_upstream_tex_images(inp, visited))
    return imgs


def validate_scene(
    col_base: bpy.types.Collection,
    col_int: bpy.types.Collection,
    base_snapshot: dict[str, tuple[list[float], list[float]]],
) -> dict[str, Any]:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    report: dict[str, Any] = {"checks": {}, "errors": []}

    def record(key: str, ok: bool, detail: Any) -> None:
        report["checks"][key] = {"status": "PASS" if ok else "FAIL", "detail": detail}
        tag = "[PASS]" if ok else "[FAIL]"
        print(f"  {tag} {key}: {detail}")
        if not ok:
            report["errors"].append(f"{key}: {detail}")

    print("\n=== VALIDACIÓN AUTOMÁTICA MÓDULO M2 (14 INVARIANTES · CABINA DUAL) ===")

    # 1. Blender 3.6.x LTS exact check
    ver = bpy.app.version
    record("blender_3_6_lts", ver[:2] == (3, 6), f"Blender {ver[0]}.{ver[1]}.{ver[2]}")

    # 2. 41 base objects + immutability vs snapshot & base_audit.json
    base_cnt = len(col_base.objects)
    immut_issues: list[str] = []
    audit_map: dict[str, tuple[list[float], list[float]]] = {}
    if BASE_AUDIT_JSON.is_file():
        audit_data = json.loads(BASE_AUDIT_JSON.read_text(encoding="utf-8"))
        for entry in audit_data.get("mesh_objects", []):
            if COL_BASE_NAME in entry.get("collections", []):
                audit_map[entry["name"]] = (entry["bbox_min"], entry["bbox_max"])
    for obj in col_base.objects:
        cur_min, cur_max = world_bbox(obj, depsgraph)
        snap = base_snapshot.get(obj.name)
        if snap is None:
            immut_issues.append(f"{obj.name}: ausente en snapshot inicial")
        else:
            max_d = max(
                max(abs(cur_min[i] - snap[0][i]) for i in range(3)),
                max(abs(cur_max[i] - snap[1][i]) for i in range(3)),
            )
            if max_d > 0.001:
                immut_issues.append(f"{obj.name}: drift vs snapshot = {max_d:.4f} m")
        if obj.name in audit_map:
            ref_min, ref_max = audit_map[obj.name]
            max_da = max(
                max(abs(cur_min[i] - ref_min[i]) for i in range(3)),
                max(abs(cur_max[i] - ref_max[i]) for i in range(3)),
            )
            if max_da > 0.001:
                immut_issues.append(f"{obj.name}: drift vs base_audit = {max_da:.4f} m")
    record(
        "base_objects_41_immutable",
        base_cnt == 41 and len(immut_issues) == 0,
        immut_issues or f"41 objetos base intactos (drift <= 0.001 m vs snapshot y base_audit={len(audit_map)})",
    )

    # 3. Zero Tmp_TWR_* objects anywhere
    tmp_cnt = sum(1 for o in bpy.data.objects if "Tmp_TWR" in o.name)
    record("no_tmp_twr", tmp_cnt == 0, f"{tmp_cnt} objetos Tmp_TWR_*")

    # 4. Strictly 3 root collections + 3 child M2_Sim_* collections inside col_int + 0 stray objects
    root_cols = sorted(c.name for c in bpy.context.scene.collection.children)
    allowed_root = sorted([COL_BASE_NAME, COL_INT_NAME, COL_CAM_NAME])
    sub_cols = sorted(c.name for c in col_int.children)
    allowed_sub = sorted([COL_SIM_FIXED, COL_SIM_REAL, COL_SIM_ACTIVE])
    all_cols = sorted(c.name for c in bpy.data.collections)
    stray_objs = [o.name for o in bpy.context.scene.collection.objects]
    record(
        "strict_three_collections",
        root_cols == allowed_root
        and sub_cols == allowed_sub
        and all_cols == sorted(allowed_root + allowed_sub)
        and len(stray_objs) == 0,
        f"root={root_cols}, sub={sub_cols}, stray_root_objects={stray_objs}",
    )

    # 5 & 6 & 7 & 11. Interior count (>=35 via all_objects), bounds/frustum, console Y<=32.20, West door clearance, NaN/Inf
    int_objs = [o for o in col_int.all_objects if o.type == "MESH"]
    bounds_violations: list[str] = []
    console_max_y = -999.0
    console_prefixes = (
        "M2_Consola_", "M2_Monitor_", "M2_Bahia_Fichas_", "M2_Panel_VCCS_",
        "M2_Perifericos_", "M2_Carpeta_AIP_", "M2_Portapapeles_", "M2_Binoculares_", "M2_Taza_Cafe_",
        "M2_Teclado_Raton_", "M2_Microfono_ATC_", "M2_Headset_ATC_", "M2_Telefono_ATC_", "M2_PC_Workstation_",
    )
    door_hits: list[str] = []
    mesh_issues: list[str] = []
    total_int_polys = 0

    for obj in int_objs:
        ev = obj.evaluated_get(depsgraph)
        mesh = ev.to_mesh()
        total_int_polys += len(mesh.polygons)
        if len(mesh.polygons) == 0:
            mesh_issues.append(f"{obj.name}: 0 polígonos")
        mw = ev.matrix_world
        obj_max_y = -999.0
        bad_nan = False
        bad_bound = False
        bad_door = False
        for v in mesh.vertices:
            p = mw @ v.co
            if not (math.isfinite(p.x) and math.isfinite(p.y) and math.isfinite(p.z)):
                if not bad_nan:
                    mesh_issues.append(f"{obj.name}: vértice NaN/Inf")
                    bad_nan = True
                continue
            obj_max_y = max(obj_max_y, p.y)
            if not bad_bound:
                if p.z < 13.179 or p.z > 15.881:
                    bounds_violations.append(f"{obj.name}: Z={p.z:.3f} fuera [13.18, 15.88]")
                    bad_bound = True
                elif p.z <= 14.17:
                    if not (-5.031 <= p.x <= -1.069 and 28.369 <= p.y <= 32.281):
                        bounds_violations.append(f"{obj.name}: ({p.x:.3f},{p.y:.3f},{p.z:.3f}) fuera caja base")
                        bad_bound = True
                else:
                    flare = 0.46 * (p.z - 14.15) / 1.85
                    x_min = -5.25 - flare + 0.05
                    x_max = -0.85 + flare - 0.05
                    y_min = 28.15 - flare + 0.05
                    y_max = 32.50 + flare - 0.05
                    if not (x_min <= p.x <= x_max and y_min <= p.y <= y_max):
                        bounds_violations.append(f"{obj.name}: ({p.x:.3f},{p.y:.3f},{p.z:.3f}) cerca/fuera cristal")
                        bad_bound = True
            if not bad_door and obj.name not in (
                "M2_Piso_Ceramico_Tecnico", "M2_Tapete_Antiestatico_ATC", "M2_Zocalo_Tecnico_Perimetral",
                "M2_Antepecho_Interior_Sur", "M2_Repisa_Antepecho_360", "M2_Letrero_Salida",
                "M2_Plafon_Acustico_Grilla", "M2_Marcos_LED_Techo",
                "M2_Esquineros_Interior_360", "M2_Tapajuntas_Puerta_Oeste",
            ):
                if -4.92 <= p.x <= -4.05 and 28.44 <= p.y <= 29.75 and 13.20 <= p.z <= 15.30:
                    door_hits.append(f"{obj.name}@({p.x:.2f},{p.y:.2f},{p.z:.2f})")
                    bad_door = True
        if obj.name.startswith(console_prefixes):
            console_max_y = max(console_max_y, obj_max_y)
        ev.to_mesh_clear()

    record(
        "interior_bounds_and_frustum",
        len(int_objs) >= 35 and len(bounds_violations) == 0,
        bounds_violations or f"{len(int_objs)} objetos (>=35) dentro de volumen libre y frustum (>=5 cm)",
    )
    record("console_max_y_le_32_20", console_max_y <= 32.20, f"max_Y consola/pantallas/VCCS/periféricos = {console_max_y:.4f} m (límite 32.20 m)")
    record("west_door_clearance", len(door_hits) == 0, door_hits or "Acceso Oeste X[-4.92,-4.05], Y[28.44,29.75], Z[13.20,15.30] 100% despejado")

    # 8. 0 BVH overlaps between ANY interior mesh and ALL shell meshes (incl. door hardware & ceiling LEDs)
    led_names = sorted(o.name for o in col_base.objects if o.name.startswith("TWR_Techo_LED_"))
    shell_targets = [
        "TWR_Cristales_Inclinados_360",
        "TWR_Carpinteria_Roja",
        "TWR_Puerta_Hoja",
        "TWR_Puerta_Marco_Sur",
        "TWR_Puerta_Marco_Norte",
        "TWR_Puerta_Marco_Cabezal",
        "TWR_Puerta_Mirilla_Marco",
        "TWR_Puerta_Mirilla_Vidrio",
        "TWR_Puerta_Herrajes",
        "Piso3_Pasarela_Barandales",
        "TWR_Base_Sur",
        "TWR_Base_Norte",
        "TWR_Base_Este",
        "TWR_Base_Oeste_Norte",
        "TWR_Base_Oeste_Sur",
        "TWR_Techo_Interior",
    ] + led_names
    shell_bvhs = {nm: world_bvh(bpy.data.objects[nm], depsgraph) for nm in shell_targets}
    int_bvhs = {obj.name: world_bvh(obj, depsgraph) for obj in int_objs}
    shell_bvh_hits: list[str] = []
    for onm, tree in int_bvhs.items():
        for snm, stree in shell_bvhs.items():
            ov = tree.overlap(stree)
            if ov:
                shell_bvh_hits.append(f"{onm} <-> {snm} ({len(ov)} tris)")
    record("bvh_zero_shell_collisions", len(shell_bvh_hits) == 0, shell_bvh_hits or f"0 colisiones BVH contra {len(shell_targets)} mallas de envolvente")

    # 9. 0 BVH pairwise overlaps between interior props & dual-mode hardware
    prop_pairs = [
        # Consola y entorno
        ("M2_Consola_ATC_Estructura", "M2_Zocalo_Tecnico_Perimetral"),
        ("M2_Consola_ATC_Estructura", "M2_Repisa_Antepecho_360"),
        ("M2_Consola_ATC_Estructura", "M2_Esquineros_Interior_360"),
        ("M2_Consola_ATC_Estructura", "M2_Aire_Acondicionado_Consola"),
        ("M2_Consola_ATC_Estructura", "M2_Sim_Pantalla_Norte"),
        ("M2_Consola_ATC_Estructura", "M2_Sim_Pantalla_Oeste"),
        ("M2_Consola_ATC_Estructura", "M2_Sim_Pantalla_Este"),
        # Sillas ATC BlenderKit
        ("M2_Silla_ATC_1", "M2_Consola_ATC_Estructura"),
        ("M2_Silla_ATC_2", "M2_Consola_ATC_Estructura"),
        ("M2_Silla_ATC_1", "M2_Silla_ATC_2"),
        ("M2_Silla_ATC_1", "M2_Tapete_Antiestatico_ATC"),
        ("M2_Silla_ATC_2", "M2_Tapete_Antiestatico_ATC"),
        ("M2_Silla_ATC_1", "M2_Silla_Evaluador_Desp_1"),
        ("M2_Silla_ATC_1", "M2_Silla_Evaluador_Desp_2"),
        ("M2_Silla_ATC_2", "M2_Silla_Evaluador_Desp_3"),
        # Consola periféricos y props
        ("M2_Panel_VCCS_Oeste", "M2_Perifericos_Consola"),
        ("M2_Panel_VCCS_Este", "M2_Perifericos_Consola"),
        ("M2_Bahia_Fichas_Vuelo", "M2_Perifericos_Consola"),
        ("M2_Teclado_Raton_1", "M2_Bahia_Fichas_Vuelo"),
        ("M2_Teclado_Raton_2", "M2_Bahia_Fichas_Vuelo"),
        ("M2_Microfono_ATC_1", "M2_Monitor_Radar_Oeste"),
        ("M2_Microfono_ATC_1", "M2_Monitor_ATM_Centro"),
        ("M2_Microfono_ATC_1", "M2_Carpeta_AIP_SVBC"),
        ("M2_Microfono_ATC_2", "M2_Monitor_Meteo_Este"),
        ("M2_Microfono_ATC_2", "M2_Monitor_ATM_Centro"),
        ("M2_Microfono_ATC_2", "M2_Binoculares_ATC"),
        ("M2_Headset_ATC_1", "M2_Panel_VCCS_Oeste"),
        ("M2_Headset_ATC_2", "M2_Perifericos_Consola"),
        ("M2_Headset_ATC_2", "M2_Panel_VCCS_Este"),
        ("M2_Telefono_ATC_VoIP", "M2_Panel_VCCS_Este"),
        ("M2_Telefono_ATC_VoIP", "M2_Binoculares_ATC"),
        ("M2_PC_Workstation_1", "M2_Consola_ATC_Estructura"),
        ("M2_PC_Workstation_1", "M2_Silla_ATC_1"),
        ("M2_PC_Workstation_2", "M2_Consola_ATC_Estructura"),
        ("M2_PC_Workstation_2", "M2_Silla_ATC_2"),
        ("M2_Techo_Monitor_Izq", "M2_Puente_Instrumentos_Techo"),
        ("M2_Techo_Monitor_Der", "M2_Puente_Instrumentos_Techo"),
        ("M2_Techo_Monitor_Izq", "M2_Techo_Monitor_Der"),
        ("M2_Carpeta_AIP_SVBC", "M2_Portapapeles_ATC"),
        ("M2_Carpeta_AIP_SVBC", "M2_Panel_VCCS_Oeste"),
        ("M2_Carpeta_AIP_SVBC", "M2_Consola_ATC_Estructura"),
        ("M2_Portapapeles_ATC", "M2_Consola_ATC_Estructura"),
        ("M2_Portapapeles_ATC", "M2_Monitor_Radar_Oeste"),
        ("M2_Portapapeles_ATC", "M2_Perifericos_Consola"),
        ("M2_Binoculares_ATC", "M2_Consola_ATC_Estructura"),
        ("M2_Binoculares_ATC", "M2_Perifericos_Consola"),
        ("M2_Binoculares_ATC", "M2_Monitor_Meteo_Este"),
        ("M2_Taza_Cafe_IUAC", "M2_Carpeta_AIP_SVBC"),
        ("M2_Taza_Cafe_IUAC", "M2_Perifericos_Consola"),
        ("M2_Taza_Cafe_IUAC", "M2_Consola_ATC_Estructura"),
        # Muros Sur y Este reorganizados
        ("M2_Casillero_Fichas_Vuelo", "M2_Extintor_Incendios"),
        ("M2_Libro_Novedades_TWR", "M2_Casillero_Fichas_Vuelo"),
        ("M2_Extintor_Incendios", "M2_Antepecho_Interior_Sur"),
        ("M2_Extintor_Incendios", "M2_Zocalo_Tecnico_Perimetral"),
        ("M2_Extintor_Incendios", "M2_Senal_Extintor"),
        ("M2_Tablero_Electrico_TWR", "M2_Aire_Acondicionado_Consola"),
        ("M2_Tablero_Electrico_TWR", "M2_Panel_Corcho_Este"),
        ("M2_Panel_Corcho_Este", "M2_Casillero_Fichas_Vuelo"),
        ("M2_Sim_Panel_Control_Dual", "M2_Cartelera_Corcho_Oeste"),
        ("M2_Papelera_ATC", "M2_Consola_ATC_Estructura"),
        ("M2_Papelera_ATC", "M2_Cartelera_Corcho_Oeste"),
        # Sillas evaluadores plegadas/desplegadas
        ("M2_Silla_Evaluador_Pleg_1", "M2_Zocalo_Tecnico_Perimetral"),
        ("M2_Silla_Evaluador_Pleg_2", "M2_Zocalo_Tecnico_Perimetral"),
        ("M2_Silla_Evaluador_Pleg_3", "M2_Zocalo_Tecnico_Perimetral"),
        ("M2_Silla_Evaluador_Desp_1", "M2_Zocalo_Tecnico_Perimetral"),
        ("M2_Silla_Evaluador_Desp_2", "M2_Zocalo_Tecnico_Perimetral"),
        ("M2_Silla_Evaluador_Desp_3", "M2_Zocalo_Tecnico_Perimetral"),
        ("M2_Silla_Evaluador_Desp_3", "M2_Extintor_Incendios"),
        ("M2_Silla_Evaluador_Pleg_1", "M2_Antepecho_Interior_Sur"),
        ("M2_Silla_Evaluador_Desp_1", "M2_Antepecho_Interior_Sur"),
        # Techo: proyectores EB-810E, HUD, difusores, cajones, pantallas
        ("M2_Proyector_EB810E_Norte", "M2_Puente_Instrumentos_Techo"),
        ("M2_Proyector_EB810E_Norte", "M2_Sim_Pantalla_Norte"),
        ("M2_Proyector_EB810E_Norte", "M2_Sim_Cajones_Techo_360"),
        ("M2_Proyector_EB810E_Oeste", "M2_Difusor_HVAC_1"),
        ("M2_Proyector_EB810E_Oeste", "M2_Puente_Instrumentos_Techo"),
        ("M2_Proyector_EB810E_Oeste", "M2_Sim_Pantalla_Oeste"),
        ("M2_Proyector_EB810E_Oeste", "M2_Sim_Cajones_Techo_360"),
        ("M2_Proyector_EB810E_Este", "M2_Difusor_HVAC_2"),
        ("M2_Proyector_EB810E_Este", "M2_Puente_Instrumentos_Techo"),
        ("M2_Proyector_EB810E_Este", "M2_Sim_Pantalla_Este"),
        ("M2_Proyector_EB810E_Este", "M2_Sim_Cajones_Techo_360"),
        ("M2_Proyector_EB810E_Norte", "M2_EB810E_Optica_Activa_Norte"),
        ("M2_Proyector_EB810E_Oeste", "M2_EB810E_Optica_Activa_Oeste"),
        ("M2_Proyector_EB810E_Este", "M2_EB810E_Optica_Activa_Este"),
        ("M2_Plafon_Acustico_Grilla", "M2_Sim_Cajones_Techo_360"),
        ("M2_Altavoz_VHF_Techo", "M2_Puente_Instrumentos_Techo"),
        ("M2_Letrero_Salida", "M2_Sim_Blackout_Sobrepuerta"),
    ]
    prop_bvh_hits: list[str] = []
    for a, b in prop_pairs:
        if a not in int_bvhs or b not in int_bvhs:
            prop_bvh_hits.append(f"Falta objeto par ({a}, {b})")
            continue
        ov = int_bvhs[a].overlap(int_bvhs[b])
        if ov:
            prop_bvh_hits.append(f"{a} <-> {b} ({len(ov)} tris)")
    record("bvh_zero_prop_collisions", len(prop_bvh_hits) == 0, prop_bvh_hits or f"0 colisiones BVH en {len(prop_pairs)} pares críticos")

    # 10. Recursive upstream PBR colorspace audit on ALL materials used in M2_TWR_Interior_Realista
    pbr_issues: list[str] = []
    used_mats = sorted(
        {m for obj in int_objs for m in obj.data.materials if m is not None}
        | {m for m in bpy.data.materials if m.name.startswith("M2_")},
        key=lambda x: x.name,
    )
    for mat in used_mats:
        if not mat.use_nodes:
            pbr_issues.append(f"{mat.name}: use_nodes=False")
            continue
        bsdf = get_bsdf(mat)
        if bsdf is None:
            pbr_issues.append(f"{mat.name}: falta BSDF_PRINCIPLED")
            continue
        for sock_name, expected_cs in (
            ("Base Color", "sRGB"),
            ("Emission", "sRGB"),
            ("Emission Color", "sRGB"),
            ("Roughness", "Non-Color"),
            ("Metallic", "Non-Color"),
            ("Normal", "Non-Color"),
            ("Alpha", "Non-Color"),
        ):
            sock = bsdf.inputs.get(sock_name)
            if sock is None or not sock.is_linked:
                continue
            for tnode in _collect_tex_nodes_for_socket(sock):
                img = tnode.image
                if img is None:
                    continue
                if sock_name == "Alpha" and tnode.outputs["Alpha"].is_linked:
                    continue
                if sock_name == "Base Color" and (
                    _socket_uses_channel_pack_ao(bsdf, tnode)
                    or any(tok in img.name.lower() for tok in ("_arm", "_orm", "metal-"))
                ):
                    if img.colorspace_settings.name != "Non-Color":
                        pbr_issues.append(
                            f"{mat.name}.{sock_name}(AO/ARM): {img.name} usa {img.colorspace_settings.name} (esperado Non-Color)"
                        )
                    continue
                if img.colorspace_settings.name != expected_cs:
                    pbr_issues.append(
                        f"{mat.name}.{sock_name}: {img.name} usa {img.colorspace_settings.name} (esperado {expected_cs})"
                    )
    record(
        "pbr_colorspaces_blender36_recursive",
        len(pbr_issues) == 0,
        pbr_issues or f"{len(used_mats)} materiales M2 auditados recursivamente (sRGB/Non-Color + ARM/AO + BSDF_PRINCIPLED)",
    )

    # 11. Zero NaN/Inf vertices & >0 polygons on every interior mesh
    record("mesh_integrity_no_nan", len(mesh_issues) == 0, mesh_issues or f"{len(int_objs)} mallas sin NaN/Inf y con polígonos > 0")

    # 12. All 22 m2_*.png images loaded with valid non-zero dimensions
    tex_issues: list[str] = []
    for fname in EXPECTED_TEXTURES:
        img = bpy.data.images.get(fname)
        if img is None:
            tex_issues.append(f"{fname}: no cargada en bpy.data.images")
        elif img.size[0] <= 0 or img.size[1] <= 0:
            tex_issues.append(f"{fname}: dimensión inválida {list(img.size)}")
    record("textures_loaded_22", len(tex_issues) == 0, tex_issues or f"{len(EXPECTED_TEXTURES)}/22 texturas m2_*.png válidas y cargadas")

    # 13. RAM hygiene: 12 instanced groups, zero SUBSURF > 1, textures <= 2048px
    ram_issues: list[str] = []
    instanced_groups = [
        ("sillas_atc", ["M2_Silla_ATC_1", "M2_Silla_ATC_2"]),
        ("proyectores_eb810e", ["M2_Proyector_EB810E_Norte", "M2_Proyector_EB810E_Oeste", "M2_Proyector_EB810E_Este"]),
        ("opticas_laser", ["M2_EB810E_Optica_Activa_Norte", "M2_EB810E_Optica_Activa_Oeste", "M2_EB810E_Optica_Activa_Este"]),
        ("sillas_eval_pleg", ["M2_Silla_Evaluador_Pleg_1", "M2_Silla_Evaluador_Pleg_2", "M2_Silla_Evaluador_Pleg_3"]),
        ("sillas_eval_desp", ["M2_Silla_Evaluador_Desp_1", "M2_Silla_Evaluador_Desp_2", "M2_Silla_Evaluador_Desp_3"]),
        ("dell_desk", ["M2_Monitor_Radar_Oeste", "M2_Monitor_ATM_Centro", "M2_Monitor_Meteo_Este"]),
        ("dell_ceil", ["M2_Techo_Monitor_Izq", "M2_Techo_Monitor_Der"]),
        ("kb_mouse", ["M2_Teclado_Raton_1", "M2_Teclado_Raton_2"]),
        ("mics_yeti", ["M2_Microfono_ATC_1", "M2_Microfono_ATC_2"]),
        ("headsets", ["M2_Headset_ATC_1", "M2_Headset_ATC_2"]),
        ("vccs_ipads", ["M2_Panel_VCCS_Oeste", "M2_Panel_VCCS_Este"]),
        ("pc_towers", ["M2_PC_Workstation_1", "M2_PC_Workstation_2"]),
    ]
    for gtag, names in instanced_groups:
        objs = [bpy.data.objects.get(n) for n in names]
        if any(o is None for o in objs):
            ram_issues.append(f"Grupo {gtag}: faltan objetos {names}")
        elif len({o.data for o in objs}) != 1:
            ram_issues.append(f"Grupo {gtag}: no comparte un único mesh datablock")
    for obj in int_objs:
        for mod in obj.modifiers:
            if mod.type == "SUBSURF" and (mod.levels > 1 or mod.render_levels > 1):
                ram_issues.append(f"{obj.name}: SUBSURF ({mod.levels}/{mod.render_levels}) > 1")
    int_imgs: set[bpy.types.Image] = set()
    for mat in used_mats:
        if mat.use_nodes and mat.node_tree:
            for node in mat.node_tree.nodes:
                if node.type == "TEX_IMAGE" and node.image is not None:
                    int_imgs.add(node.image)
    for img in int_imgs:
        if max(img.size[0], img.size[1]) > 2048:
            ram_issues.append(f"Imagen > 2048px: {img.name} {list(img.size)}")
    record(
        "ram_instancing_subsurf_tex_cap",
        len(ram_issues) == 0,
        ram_issues or f"Instancing OK ({len(instanced_groups)}/{len(instanced_groups)} grupos compartidos), 0 SUBSURF>1, {len(int_imgs)} imgs <=2048px, total_int_polys={total_int_polys}",
    )

    # 14. Flush support contact (min_Z ±4 mm) + EB-810E headroom (> 2.40 m clear -> Z_bottom >= 15.59)
    support_targets = {
        "M2_Silla_ATC_1": 13.197,
        "M2_Silla_ATC_2": 13.197,
        "M2_PC_Workstation_1": 13.191,
        "M2_PC_Workstation_2": 13.191,
        "M2_Papelera_ATC": 13.191,
        "M2_Extintor_Incendios": 13.191,
        "M2_Monitor_Radar_Oeste": 14.130,
        "M2_Monitor_ATM_Centro": 14.130,
        "M2_Monitor_Meteo_Este": 14.130,
        "M2_Teclado_Raton_1": 13.940,
        "M2_Teclado_Raton_2": 13.940,
        "M2_Microfono_ATC_1": 13.940,
        "M2_Microfono_ATC_2": 13.940,
        "M2_Headset_ATC_1": 13.940,
        "M2_Headset_ATC_2": 13.940,
        "M2_Panel_VCCS_Oeste": 13.940,
        "M2_Panel_VCCS_Este": 13.940,
        "M2_Telefono_ATC_VoIP": 13.940,
        "M2_Carpeta_AIP_SVBC": 13.940,
        "M2_Portapapeles_ATC": 13.940,
        "M2_Binoculares_ATC": 13.940,
        "M2_Taza_Cafe_IUAC": 13.940,
        "M2_Libro_Novedades_TWR": 14.110,
    }
    contact_issues: list[str] = []
    for onm, target_z in support_targets.items():
        obj = bpy.data.objects.get(onm)
        if obj is None:
            contact_issues.append(f"{onm}: ausente")
            continue
        bmin, _ = world_bbox(obj, depsgraph)
        if abs(bmin[2] - target_z) > 0.004:
            contact_issues.append(f"{onm}: min_Z={bmin[2]:.4f} (esperado {target_z:.4f} ±0.004)")
    for tag in ("Norte", "Oeste", "Este"):
        pobj = bpy.data.objects.get(f"M2_Proyector_EB810E_{tag}")
        if pobj is None:
            contact_issues.append(f"M2_Proyector_EB810E_{tag}: ausente")
        else:
            bmin, _ = world_bbox(pobj, depsgraph)
            if bmin[2] < 15.59:
                contact_issues.append(f"M2_Proyector_EB810E_{tag}: min_Z={bmin[2]:.3f} (headroom < 2.40 m)")
    record(
        "props_flush_support_contact",
        len(contact_issues) == 0,
        contact_issues or f"{len(support_targets)}/{len(support_targets)} props al ras (±4 mm) + 3/3 EB-810E headroom > 2.40 m",
    )

    print("=" * 72)

    VALIDATION_JSON.parent.mkdir(parents=True, exist_ok=True)
    VALIDATION_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    if report["errors"]:
        raise RuntimeError(f"Validación M2 falló ({len(report['errors'])} errores): {report['errors']}")
    return report


def render_qa_views(
    qa_specs: list[tuple[str, str, bool]],
    out_dir: Path,
    res_x: int,
    res_y: int,
    samples: int,
    only_cam: str,
) -> None:
    scene = bpy.context.scene
    configure_cycles_auto(
        scene,
        samples=max(8, samples),
        noise_threshold=0.03,
        res_x=res_x,
        res_y=res_y,
        res_percent=100,
        use_persistent_data=True,
    )
    scene.render.image_settings.file_format = "PNG"

    roof_hide_names = [
        o.name for o in bpy.data.objects
        if o.name.startswith((
            "TWR_Techo_", "TWR_Cornisa_", "TWR_Antenas_", "TWR_Balizas_", "TWR_Escalera_Marinera",
            "M2_Plafon_", "M2_Marcos_LED_", "M2_Difusor_HVAC_", "M2_Detector_Humo",
            "M2_Altavoz_VHF_", "M2_Letrero_Salida", "M2_Parasoles_", "M2_Puente_Instrumentos_",
            "M2_Techo_Monitor_",
            "M2_Sim_Cajones_", "M2_Sim_Barras_Recogidas_", "M2_Proyector_EB810E_", "M2_EB810E_Optica_", "M2_Sim_Blackout_Sobrepuerta",
        ))
    ]

    orig_modo = bool(scene.get("twr_modo_simulador", False))
    filters = [tok.strip().lower() for tok in only_cam.split(",") if tok.strip()]
    try:
        for cam_name, fname, modo_sim in qa_specs:
            if filters and not any(tok in fname.lower() or tok in cam_name.lower() for tok in filters):
                continue
            set_modo_simulador(scene, modo_sim)
            cam_obj = bpy.data.objects[cam_name]
            scene.camera = cam_obj
            out_png = out_dir / fname
            scene.render.filepath = str(out_png)

            hidden_prev: dict[str, bool] = {}
            try:
                if "cenital" in fname:
                    for nm in roof_hide_names:
                        ob = bpy.data.objects.get(nm)
                        if ob is not None:
                            hidden_prev[nm] = ob.hide_render
                            ob.hide_render = True

                print(f"[construir_twr_m2] Renderizando [{'SIM' if modo_sim else 'REAL'}] {cam_name} -> {out_png.name} ({res_x}x{res_y}, {samples} spp)...")
                bpy.ops.render.render(write_still=True)
            finally:
                for nm, prev in hidden_prev.items():
                    ob = bpy.data.objects.get(nm)
                    if ob is not None:
                        ob.hide_render = prev

            assert out_png.is_file() and out_png.stat().st_size > 0, f"Falló render: {out_png}"
            print(f"  [OK] {out_png.name} ({out_png.stat().st_size / 1024:.1f} KB)")
    finally:
        set_modo_simulador(scene, orig_modo)


def main() -> None:
    args = parse_args(sys.argv)
    ver = check_blender_36()
    print(f"[construir_twr_m2] Blender {ver[0]}.{ver[1]}.{ver[2]}")

    paths = module_paths("M2", ensure_dirs=True)

    if args.render_only:
        assert paths["blend_out"].is_file(), f"No existe .blend para render-only: {paths['blend_out']}"
        bpy.ops.wm.open_mainfile(filepath=str(paths["blend_out"]), use_scripts=False)
        qa_specs = [(cname, fname, modo_sim) for cname, *_rest, fname, modo_sim in QA_SPECS]
        render_qa_views(qa_specs, paths["renders_qa_dir"], args.res_x, args.res_y, args.samples, args.only_cam)
        print("[construir_twr_m2] RENDER-ONLY FINALIZADO EXITOSAMENTE.")
        return

    ensure_textures(paths["textures_dir"])

    base_blend = paths["blend_out"].parent / "base_clonada_twr_piso3.blend"
    assert base_blend.is_file(), f"No se encontró el clon base: {base_blend}"

    bpy.ops.wm.open_mainfile(filepath=str(base_blend), use_scripts=False)
    scene = bpy.context.scene
    scene.view_settings.view_transform = "Filmic"
    try:
        scene.view_settings.look = "Medium High Contrast"
    except TypeError:
        pass
    scene.view_settings.exposure = 0.0

    col_base = bpy.data.collections.get(COL_BASE_NAME)
    assert col_base is not None and len(col_base.objects) == 41, (
        f"Colección base inválida '{COL_BASE_NAME}'"
    )
    deps_init = bpy.context.evaluated_depsgraph_get()
    base_snapshot = {o.name: world_bbox(o, deps_init) for o in col_base.objects}

    col_int = make_col(COL_INT_NAME)
    col_cam = make_col(COL_CAM_NAME)
    col_fixed = make_child_col(col_int, COL_SIM_FIXED)
    col_real = make_child_col(col_int, COL_SIM_REAL)
    col_sim = make_child_col(col_int, COL_SIM_ACTIVE)

    # Limpiar solo contenido previo de M2_TWR_Interior_Realista y sus subcolecciones (idempotente)
    for obj in list(col_int.all_objects):
        bpy.data.objects.remove(obj, do_unlink=True)

    mats = build_materials(paths["textures_dir"])
    boost_led_materials(mats)

    models_dir = Path(__file__).resolve().parents[3] / "escenas" / "assets" / "models" / "m2_twr"
    build_shell_finishes(col_int, mats)
    build_atc_console_and_gear(col_int, models_dir, paths["textures_dir"], mats)
    build_auxiliary_equipment(col_int, mats)
    build_real_props(col_int, models_dir, paths["textures_dir"], mats)
    build_simulator_system(col_fixed, col_real, col_sim, mats)

    qa_specs = build_lighting_and_cameras(col_cam)

    # Deduplicar imágenes idénticas por SHA-256 y purgar huérfanos antes de validar
    deduplicate_images_sha256()

    # Validar 14 invariantes con ambas colecciones duales visibles para depsgraph (matrices mundo exactas)
    bpy.context.view_layer.update()
    validate_scene(col_base, col_int, base_snapshot)

    # Estado guardado por defecto: MODO REAL (cristales 360° despejados para empalme M1)
    set_modo_simulador(scene, False)

    # Dejar escena guardada en Full HD 1080p nativo Cycles (Colab GPU activa OPTIX/CUDA)
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.cycles.samples = 64
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.camera = bpy.data.objects["CAM_M2_QA_01_Puerta_Consola_N"]

    pack_and_save(paths["blend_out"], purge_orphans=True, compress=True)

    if args.render_qa:
        render_qa_views(qa_specs, paths["renders_qa_dir"], args.res_x, args.res_y, args.samples, args.only_cam)
    else:
        print(
            "[construir_twr_m2] Render QA omitido por defecto (no usar Cycles CPU en VM). "
            "Ejecuta la Celda 5/6 de Colab GPU con qa_render_m2.py o usa --render-qa en GPU."
        )
    print("[construir_twr_m2] FINALIZADO EXITOSAMENTE.")


if __name__ == "__main__":
    main()
