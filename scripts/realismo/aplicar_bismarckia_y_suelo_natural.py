"""
scripts/realismo/aplicar_bismarckia_y_suelo_natural.py

Aplica en `09_MAESTRO_REALISMO.blend` (non-destructive, Blender 3.6.23 LTS):
  Parte A — Mezcla natural seco/verde sincronizada en World Space:
    - Suelo `M3_Grama_Silvestre` (cancha y lotes abiertos): Poly Haven `grass_ground`
      2K con doble escala anti-tiling + mezcla orgánica hacia verde oliva costero
      apagado usando ruido mundial (`Scale=0.042`).
    - Suelo `M3_Cesped_Mediana` (medianas Av. Aeropuerto): mismo sistema, con
      sesgo más verde (~65-70% verde).
    - Material 3D `grass_medium_01.002`: conecta el mismo ruido mundial (+ micro
      ruido) al socket `Dead Amount` del grupo `grass_medium_01` para mezclar
      briznas secas (`grass_medium_01_dry_diff.png.001` ya empaquetado) y verdes.
    - Geometry Nodes `GN_IUAC_Grama3D_Hero` y `GN_IUAC_Grama3D_Pradera`: raleo
      orgánico sincronizado que deja respirar la textura `grass_ground` en los
      claros secos (excluyendo medianas `Y > 400.0`).
  Parte B — Reemplazo no destructivo de las 13 palmeras `Bismarckia nobilis`:
    - Importa `Bismarckia nobilis.glb` (Archmodels 85 real, 43,941 polys,
      `AM85_050_color.jpg` empaquetada), normaliza pivote en base de tronco
      (`min_z = 0.0`) y altura `4.80 m` en plantilla `_Tpl_Bismarckia_Nobilis_Real`.
    - Oculta los viejos `*_Copa` y `*_Tronco_PBR` procedurales y coloca 13
      instancias de colección en `Realismo_Palmas_Bismarckia`.

Ejecución local (Windows, guardado atómico en %TEMP%):
  python scripts/realismo/aplicar_bismarckia_y_suelo_natural.py

Ejecución directa en VM (Colab T4 / Linux):
  blender -b --factory-startup --python-exit-code 1 \
    --python aplicar_bismarckia_y_suelo_natural.py -- \
    --blender-worker --input /content/09_MAESTRO_REALISMO.blend \
    --output /content/09_MAESTRO_REALISMO.blend \
    --bismarckia-dir /content/bismarckia_real \
    --grass-ground-dir /content/grass_ground
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
MASTER_REALISMO = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
DEFAULT_BISMARCKIA_DIR = GDRIVE_ROOT / "escenas" / "assets" / "models" / "bismarckia_real"
DEFAULT_GRASS_GROUND_DIR = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo" / "grass_ground"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

TARGET_PALM_HEIGHT = 4.80

# Exact 13 Bismarckia parking/frontage slots in 06_Ext_Vialidad_y_Entorno
# (copa_name, tronco_name_or_None, fixed_scale_or_None, fallback_ground_z)
BISMARCKIA_SLOTS: list[tuple[str, str | None, float | None, float]] = [
    ("Entorno_Palma_Bismarckia_Der1_Copa", "Entorno_Palma_Bismarckia_Der1_Tronco_PBR", None, 0.14),
    ("Entorno_Palma_Bismarckia_Der2_Copa", "Entorno_Palma_Bismarckia_Der2_Tronco_PBR", None, 0.14),
    ("Entorno_Palma_Bismarckia_Der3_Copa", "Entorno_Palma_Bismarckia_Der3_Tronco_PBR", None, 0.14),
    ("Entorno_Palma_Bismarckia_Der4_Copa", "Entorno_Palma_Bismarckia_Der4_Tronco_PBR", None, 0.14),
    ("Entorno_Palma_Bismarckia_Der5_Copa", "Entorno_Palma_Bismarckia_Der5_Tronco_PBR", None, 0.14),
    ("Entorno_Palma_Bismarckia_Der6_Copa", "Entorno_Palma_Bismarckia_Der6_Tronco_PBR", None, 0.14),
    ("Entorno_Palma_Bismarckia_Der7_Copa", "Entorno_Palma_Bismarckia_Der7_Tronco_PBR", None, 0.14),
    ("Entorno_Palma_Bismarckia_Der8_Copa", "Entorno_Palma_Bismarckia_Der8_Tronco_PBR", None, 0.14),
    ("Entorno_Palma_Bismarckia_Izq_Copa", "Entorno_Palma_Bismarckia_Izq_Tronco_PBR", None, 0.14),
    ("Entorno_Palma_IslaCentral_Copa", "Entorno_Palma_IslaCentral_Tronco_PBR", 0.62, 0.14),
    ("Entorno_Palma_IslaCentral_Brote_Copa", None, 0.36, 0.14),
    ("Jardin_Guardia_Palma_Bismarckia_Copa", "Jardin_Guardia_Palma_Bismarckia_Tronco_PBR", None, 0.14),
    ("Jardin_Guardia_Palma_Bismarckia_Sur_Copa", "Jardin_Guardia_Palma_Bismarckia_Sur_Tronco_PBR", None, 0.14),
]

MACRO_NOISE_SCALE = 0.042
MACRO_NOISE_DETAIL = 5.0
MACRO_NOISE_ROUGH = 0.60


def ensure_grass_ground_maps(gg_dir: Path) -> dict[str, Path]:
    """Garantiza que existan los 4 mapas 2K JPG de Poly Haven `grass_ground`."""
    gg_dir.mkdir(parents=True, exist_ok=True)
    expected = {
        "Diffuse": "grass_ground_diff_2k.jpg",
        "nor_gl": "grass_ground_nor_gl_2k.jpg",
        "Rough": "grass_ground_rough_2k.jpg",
        "AO": "grass_ground_ao_2k.jpg",
    }
    missing = [k for k, fn in expected.items() if not (gg_dir / fn).is_file()]
    if missing:
        print(f"[gg] Descargando mapas faltantes de Poly Haven grass_ground: {missing}", flush=True)
        req = urllib.request.Request(
            "https://api.polyhaven.com/files/grass_ground",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for key in missing:
            entry = data.get(key, {}).get("2k", {}).get("jpg")
            if not entry:
                raise RuntimeError(f"Poly Haven no devolvió 2k jpg para {key} en grass_ground.")
            out_p = gg_dir / expected[key]
            r = urllib.request.Request(entry["url"], headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(r, timeout=90) as resp:
                out_p.write_bytes(resp.read())
            print(f"[gg]   {key}: {out_p.name} ({out_p.stat().st_size / 1024:.1f} KB)", flush=True)
    return {k: gg_dir / fn for k, fn in expected.items()}


def _get_bsdf(mat: Any) -> Any:
    if not mat.use_nodes or mat.node_tree is None:
        return None
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    return None


def _load_image_cached(bpy: Any, path: Path, colorspace: str) -> Any:
    existing = bpy.data.images.get(path.name)
    if existing is not None:
        try:
            existing.colorspace_settings.name = colorspace
        except Exception:
            pass
        return existing
    img = bpy.data.images.load(str(path), check_existing=True)
    img.name = path.name
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    return img


def _build_ground_blend_material(
    bpy: Any,
    mat_name: str,
    gg_imgs: dict[str, Any],
    ramp_green_pos: float,
    ramp_dry_pos: float,
    green_tint_fac: float,
) -> bool:
    """Reconstruye `M3_Grama_Silvestre` / `M3_Cesped_Mediana` con `grass_ground` + verde oliva."""
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    bsdf = _get_bsdf(mat)
    if bsdf is None:
        return False

    # Limpiar nodos IUAC_Grama_* y antiguos Texture nodes desconectados de nuestra capa
    for n in list(nt.nodes):
        if n.name.startswith("IUAC_Grama_"):
            nt.nodes.remove(n)

    # Desconectar entradas que vamos a controlar en Principled BSDF
    for sock_name in ("Base Color", "Roughness", "Normal"):
        inp = bsdf.inputs.get(sock_name)
        if inp is not None:
            for lk in list(inp.links):
                nt.links.remove(lk)

    bx, by = bsdf.location.x, bsdf.location.y

    # 1. Coordenadas en World Space
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "IUAC_Grama_Geom"
    geom.location = (bx - 1650, by)

    # Doble escala anti-tiling para que no se note repetición desde dron
    map_a = nt.nodes.new("ShaderNodeMapping")
    map_a.name = "IUAC_Grama_MapA"
    map_a.location = (bx - 1400, by + 260)
    map_a.inputs["Scale"].default_value = (0.28, 0.28, 0.28)
    nt.links.new(geom.outputs["Position"], map_a.inputs["Vector"])

    map_b = nt.nodes.new("ShaderNodeMapping")
    map_b.name = "IUAC_Grama_MapB"
    map_b.location = (bx - 1400, by - 40)
    map_b.inputs["Scale"].default_value = (0.11, 0.11, 0.11)
    map_b.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(37.0))
    nt.links.new(geom.outputs["Position"], map_b.inputs["Vector"])

    noise_tile = nt.nodes.new("ShaderNodeTexNoise")
    noise_tile.name = "IUAC_Grama_TileNoise"
    noise_tile.location = (bx - 1150, by - 360)
    noise_tile.inputs["Scale"].default_value = 0.06
    noise_tile.inputs["Detail"].default_value = 3.0
    nt.links.new(geom.outputs["Position"], noise_tile.inputs["Vector"])

    def _tex_pair(label: str, img: Any, y_off: float) -> Any:
        ta = nt.nodes.new("ShaderNodeTexImage")
        ta.name = f"IUAC_Grama_{label}_A"
        ta.location = (bx - 1150, by + y_off + 120)
        ta.image = img
        ta.extension = "REPEAT"
        nt.links.new(map_a.outputs["Vector"], ta.inputs["Vector"])

        tb = nt.nodes.new("ShaderNodeTexImage")
        tb.name = f"IUAC_Grama_{label}_B"
        tb.location = (bx - 1150, by + y_off - 120)
        tb.image = img
        tb.extension = "REPEAT"
        nt.links.new(map_b.outputs["Vector"], tb.inputs["Vector"])

        mx = nt.nodes.new("ShaderNodeMixRGB")
        mx.name = f"IUAC_Grama_{label}_Mix"
        mx.blend_type = "MIX"
        mx.location = (bx - 880, by + y_off)
        nt.links.new(noise_tile.outputs["Fac"], mx.inputs["Fac"])
        nt.links.new(ta.outputs["Color"], mx.inputs["Color1"])
        nt.links.new(tb.outputs["Color"], mx.inputs["Color2"])
        return mx.outputs["Color"]

    col_diff = _tex_pair("Diff", gg_imgs["Diffuse"], 360)
    col_ao = _tex_pair("AO", gg_imgs["AO"], 80)
    col_rough = _tex_pair("Rough", gg_imgs["Rough"], -200)
    col_nor = _tex_pair("Nor", gg_imgs["nor_gl"], -480)

    # 2. Variante seca (grass_ground directo + AO sutil + leve ajuste de valor)
    ao_mix = nt.nodes.new("ShaderNodeMixRGB")
    ao_mix.name = "IUAC_Grama_Dry_AO"
    ao_mix.blend_type = "MULTIPLY"
    ao_mix.inputs["Fac"].default_value = 0.40
    ao_mix.location = (bx - 650, by + 300)
    nt.links.new(col_diff, ao_mix.inputs["Color1"])
    nt.links.new(col_ao, ao_mix.inputs["Color2"])

    dry_hsv = nt.nodes.new("ShaderNodeHueSaturation")
    dry_hsv.name = "IUAC_Grama_Dry_HSV"
    dry_hsv.location = (bx - 460, by + 300)
    dry_hsv.inputs["Hue"].default_value = 0.50
    dry_hsv.inputs["Saturation"].default_value = 0.95
    dry_hsv.inputs["Value"].default_value = 0.88
    nt.links.new(ao_mix.outputs["Color"], dry_hsv.inputs["Color"])

    # 3. Variante verde costero apagado (derivada de grass_ground para mantener su micro-textura)
    green_hsv = nt.nodes.new("ShaderNodeHueSaturation")
    green_hsv.name = "IUAC_Grama_Green_HSV"
    green_hsv.location = (bx - 650, by + 60)
    green_hsv.inputs["Hue"].default_value = 0.535
    green_hsv.inputs["Saturation"].default_value = 1.15
    green_hsv.inputs["Value"].default_value = 0.72
    nt.links.new(ao_mix.outputs["Color"], green_hsv.inputs["Color"])

    green_mix = nt.nodes.new("ShaderNodeMixRGB")
    green_mix.name = "IUAC_Grama_Green_Tint"
    green_mix.blend_type = "MIX"
    green_mix.inputs["Fac"].default_value = green_tint_fac
    green_mix.inputs["Color2"].default_value = (0.055, 0.088, 0.024, 1.0)
    green_mix.location = (bx - 460, by + 60)
    nt.links.new(green_hsv.outputs["Color"], green_mix.inputs["Color1"])

    # 4. Máscara macro mundial SINCRONIZADA con las briznas 3D y el raleo en Geometry Nodes
    noise_macro = nt.nodes.new("ShaderNodeTexNoise")
    noise_macro.name = "IUAC_Grama_Macro_Noise"
    noise_macro.location = (bx - 880, by + 560)
    noise_macro.inputs["Scale"].default_value = MACRO_NOISE_SCALE
    noise_macro.inputs["Detail"].default_value = MACRO_NOISE_DETAIL
    noise_macro.inputs["Roughness"].default_value = MACRO_NOISE_ROUGH
    nt.links.new(geom.outputs["Position"], noise_macro.inputs["Vector"])

    ramp_macro = nt.nodes.new("ShaderNodeValToRGB")
    ramp_macro.name = "IUAC_Grama_Macro_Ramp"
    ramp_macro.location = (bx - 620, by + 560)
    ramp_macro.color_ramp.elements[0].position = ramp_green_pos
    ramp_macro.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)  # 0 = verde
    ramp_macro.color_ramp.elements[1].position = ramp_dry_pos
    ramp_macro.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)  # 1 = seco grass_ground
    nt.links.new(noise_macro.outputs["Fac"], ramp_macro.inputs["Fac"])

    final_col = nt.nodes.new("ShaderNodeMixRGB")
    final_col.name = "IUAC_Grama_Final_Mix"
    final_col.blend_type = "MIX"
    final_col.location = (bx - 220, by + 220)
    nt.links.new(ramp_macro.outputs["Color"], final_col.inputs["Fac"])
    nt.links.new(green_mix.outputs["Color"], final_col.inputs["Color1"])
    nt.links.new(dry_hsv.outputs["Color"], final_col.inputs["Color2"])
    nt.links.new(final_col.outputs["Color"], bsdf.inputs["Base Color"])

    # 5. Roughness y Normal Map
    mr_rough = nt.nodes.new("ShaderNodeMapRange")
    mr_rough.name = "IUAC_Grama_Rough_Range"
    mr_rough.location = (bx - 280, by - 140)
    mr_rough.inputs["From Min"].default_value = 0.0
    mr_rough.inputs["From Max"].default_value = 1.0
    mr_rough.inputs["To Min"].default_value = 0.78
    mr_rough.inputs["To Max"].default_value = 0.95
    nt.links.new(col_rough, mr_rough.inputs["Value"])
    nt.links.new(mr_rough.outputs["Result"], bsdf.inputs["Roughness"])

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.name = "IUAC_Grama_NormalMap"
    nmap.location = (bx - 280, by - 360)
    nmap.inputs["Strength"].default_value = 0.85
    nt.links.new(col_nor, nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    spec_inp = bsdf.inputs.get("Specular")
    if spec_inp is not None and not spec_inp.is_linked:
        spec_inp.default_value = 0.20

    return True


def _setup_grass_3d_dry_mix(bpy: Any) -> bool:
    """Conecta ruido mundial + micro ruido al input `Dead Amount` de `grass_medium_01.002`."""
    mat = bpy.data.materials.get("grass_medium_01.002")
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    grp_node = None
    for n in nt.nodes:
        if n.type == "GROUP" and n.node_tree and "grass_medium_01" in n.node_tree.name.lower():
            grp_node = n
            break
    if grp_node is None:
        return False

    for n in list(nt.nodes):
        if n.name.startswith("IUAC_GramaDry_"):
            nt.nodes.remove(n)

    dead_inp = grp_node.inputs.get("Dead Amount")
    if dead_inp is None:
        return False
    for lk in list(dead_inp.links):
        nt.links.remove(lk)

    gx, gy = grp_node.location.x, grp_node.location.y

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "IUAC_GramaDry_Geom"
    geom.location = (gx - 900, gy - 260)

    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.name = "IUAC_GramaDry_MacroNoise"
    n_macro.location = (gx - 680, gy - 200)
    n_macro.inputs["Scale"].default_value = MACRO_NOISE_SCALE
    n_macro.inputs["Detail"].default_value = MACRO_NOISE_DETAIL
    n_macro.inputs["Roughness"].default_value = MACRO_NOISE_ROUGH
    nt.links.new(geom.outputs["Position"], n_macro.inputs["Vector"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.name = "IUAC_GramaDry_MapRange"
    mr.clamp = True
    mr.location = (gx - 460, gy - 200)
    mr.inputs["From Min"].default_value = 0.34
    mr.inputs["From Max"].default_value = 0.64
    mr.inputs["To Min"].default_value = 0.18
    mr.inputs["To Max"].default_value = 0.92
    nt.links.new(n_macro.outputs["Fac"], mr.inputs["Value"])

    n_micro = nt.nodes.new("ShaderNodeTexNoise")
    n_micro.name = "IUAC_GramaDry_MicroNoise"
    n_micro.location = (gx - 680, gy - 440)
    n_micro.inputs["Scale"].default_value = 0.35
    n_micro.inputs["Detail"].default_value = 3.0
    nt.links.new(geom.outputs["Position"], n_micro.inputs["Vector"])

    mix_f = nt.nodes.new("ShaderNodeMix")
    mix_f.name = "IUAC_GramaDry_Mix"
    mix_f.data_type = "FLOAT"
    mix_f.clamp_factor = True
    mix_f.inputs["Factor"].default_value = 0.22
    mix_f.location = (gx - 240, gy - 240)
    nt.links.new(mr.outputs["Result"], mix_f.inputs["A"])
    nt.links.new(n_micro.outputs["Fac"], mix_f.inputs["B"])
    nt.links.new(mix_f.outputs["Result"], dead_inp)

    for sock_nm, val in (("Value", 1.06), ("Saturation", 0.88), ("Translucency", 0.28)):
        inp = grp_node.inputs.get(sock_nm)
        if inp is not None and not inp.is_linked:
            inp.default_value = val

    print("[grass_3d] Conectado Dead Amount sincronizado en grass_medium_01.002", flush=True)
    return True


def _rebuild_gn_node_group_with_dry_clearings(bpy: Any, ng_name: str, col: Any) -> Any:
    """Reconstruye GN de grama 3D añadiendo raleo natural sincronizado (excluye Y > 400)."""
    ng = bpy.data.node_groups.get(ng_name)
    if ng is not None:
        bpy.data.node_groups.remove(ng, do_unlink=True)
    ng = bpy.data.node_groups.new(name=ng_name, type="GeometryNodeTree")
    ng.inputs.new("NodeSocketGeometry", "Geometry")
    ng.outputs.new("NodeSocketGeometry", "Geometry")

    def _active_out(node: Any) -> Any:
        return next(o for o in node.outputs if o.enabled)

    n_in = ng.nodes.new("NodeGroupInput")
    n_in.location = (-860, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (620, 0)

    n_col = ng.nodes.new("GeometryNodeCollectionInfo")
    n_col.location = (-560, -180)
    n_col.transform_space = "RELATIVE"
    n_col.inputs["Collection"].default_value = col
    n_col.inputs["Separate Children"].default_value = True
    n_col.inputs["Reset Children"].default_value = True

    n_rz = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_rz.data_type = "FLOAT"
    n_rz.inputs["Name"].default_value = "grama_rot_z"
    n_rz.location = (-820, -400)
    n_tx = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_tx.data_type = "FLOAT"
    n_tx.inputs["Name"].default_value = "grama_tilt_x"
    n_tx.location = (-820, -560)
    n_ty = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_ty.data_type = "FLOAT"
    n_ty.inputs["Name"].default_value = "grama_tilt_y"
    n_ty.location = (-820, -720)

    n_rot = ng.nodes.new("ShaderNodeCombineXYZ")
    n_rot.location = (-560, -500)
    ng.links.new(_active_out(n_tx), n_rot.inputs["X"])
    ng.links.new(_active_out(n_ty), n_rot.inputs["Y"])
    ng.links.new(_active_out(n_rz), n_rot.inputs["Z"])

    # Máscara mundial sincronizada con suelo base y Dead Amount
    n_pos = ng.nodes.new("GeometryNodeInputPosition")
    n_pos.location = (-1120, 260)

    n_noise = ng.nodes.new("ShaderNodeTexNoise")
    n_noise.location = (-880, 260)
    n_noise.inputs["Scale"].default_value = MACRO_NOISE_SCALE
    n_noise.inputs["Detail"].default_value = MACRO_NOISE_DETAIL
    n_noise.inputs["Roughness"].default_value = MACRO_NOISE_ROUGH
    ng.links.new(n_pos.outputs["Position"], n_noise.inputs["Vector"])

    # Selección: mantener puntos si noise <= 0.62 O si Y > 400.0 (medianas Av. Aeropuerto)
    n_lt = ng.nodes.new("FunctionNodeCompare")
    n_lt.data_type = "FLOAT"
    n_lt.operation = "LESS_EQUAL"
    n_lt.location = (-580, 320)
    n_lt.inputs["B"].default_value = 0.62
    ng.links.new(n_noise.outputs["Fac"], n_lt.inputs["A"])

    n_sep = ng.nodes.new("ShaderNodeSeparateXYZ")
    n_sep.location = (-880, 480)
    ng.links.new(n_pos.outputs["Position"], n_sep.inputs["Vector"])

    n_gt_med = ng.nodes.new("FunctionNodeCompare")
    n_gt_med.data_type = "FLOAT"
    n_gt_med.operation = "GREATER_THAN"
    n_gt_med.location = (-580, 480)
    n_gt_med.inputs["B"].default_value = 400.0
    ng.links.new(n_sep.outputs["Y"], n_gt_med.inputs["A"])

    n_sel_or = ng.nodes.new("FunctionNodeBooleanMath")
    n_sel_or.operation = "OR"
    n_sel_or.location = (-300, 380)
    ng.links.new(n_lt.outputs["Result"], n_sel_or.inputs[0])
    ng.links.new(n_gt_med.outputs["Result"], n_sel_or.inputs[1])

    # Factor de altura según humedad/verdor: verde (<=0.38)->1.05, trans (0.60)->0.45
    n_mr = ng.nodes.new("ShaderNodeMapRange")
    n_mr.clamp = True
    n_mr.location = (-580, 100)
    n_mr.inputs["From Min"].default_value = 0.38
    n_mr.inputs["From Max"].default_value = 0.60
    n_mr.inputs["To Min"].default_value = 1.05
    n_mr.inputs["To Max"].default_value = 0.45
    ng.links.new(n_noise.outputs["Fac"], n_mr.inputs["Value"])

    # En medianas (Y > 400), mantener factor >= 0.85
    n_sw_med = ng.nodes.new("GeometryNodeSwitch")
    n_sw_med.input_type = "FLOAT"
    n_sw_med.location = (-300, 140)
    n_sw_med.inputs["True"].default_value = 0.96
    ng.links.new(n_gt_med.outputs["Result"], n_sw_med.inputs["Switch"])
    ng.links.new(n_mr.outputs["Result"], n_sw_med.inputs["False"])

    n_sc_attr = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_sc_attr.data_type = "FLOAT"
    n_sc_attr.inputs["Name"].default_value = "grama_scale"
    n_sc_attr.location = (-820, -900)

    n_mul = ng.nodes.new("ShaderNodeMath")
    n_mul.operation = "MULTIPLY"
    n_mul.location = (-300, -760)
    ng.links.new(_active_out(n_sc_attr), n_mul.inputs[0])
    ng.links.new(n_sw_med.outputs["Output"], n_mul.inputs[1])

    n_sc = ng.nodes.new("ShaderNodeCombineXYZ")
    n_sc.location = (-80, -760)
    ng.links.new(n_mul.outputs["Value"], n_sc.inputs["X"])
    ng.links.new(n_mul.outputs["Value"], n_sc.inputs["Y"])
    ng.links.new(n_mul.outputs["Value"], n_sc.inputs["Z"])

    n_inst = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_inst.location = (220, 0)
    n_inst.inputs["Pick Instance"].default_value = True

    ng.links.new(n_in.outputs["Geometry"], n_inst.inputs["Points"])
    ng.links.new(n_sel_or.outputs["Boolean"], n_inst.inputs["Selection"])
    ng.links.new(n_col.outputs["Instances"], n_inst.inputs["Instance"])
    ng.links.new(n_rot.outputs["Vector"], n_inst.inputs["Rotation"])
    ng.links.new(n_sc.outputs["Vector"], n_inst.inputs["Scale"])
    ng.links.new(n_inst.outputs["Instances"], n_out.inputs["Geometry"])
    return ng


def _build_bismarckia_template(bpy: Any, bmesh: Any, bismarckia_dir: Path) -> Any:
    """Importa `Bismarckia nobilis.glb` (fallback `.fbx`), normaliza a Z=0 y 4.80 m."""
    from mathutils import Matrix, Vector  # type: ignore

    glb_p = bismarckia_dir / "Bismarckia nobilis.glb"
    fbx_p = bismarckia_dir / "Bismarckia nobilis.fbx"
    tex_p = bismarckia_dir / "textures" / "AM85_050_color.jpg"
    if not tex_p.is_file():
        tex_alt = bismarckia_dir / "AM85_050_color.jpg"
        if tex_alt.is_file():
            tex_p = tex_alt

    objs_before = set(bpy.data.objects)
    if glb_p.is_file():
        print(f"[bismarckia] Importando GLB: {glb_p}", flush=True)
        bpy.ops.import_scene.gltf(filepath=str(glb_p))
    elif fbx_p.is_file():
        print(f"[bismarckia] Importando FBX (fallback): {fbx_p}", flush=True)
        bpy.ops.import_scene.fbx(filepath=str(fbx_p))
    else:
        raise FileNotFoundError(f"No se encontró Bismarckia nobilis.glb ni .fbx en {bismarckia_dir}")

    new_objs = [o for o in bpy.data.objects if o not in objs_before]
    mesh_objs = [o for o in new_objs if o.type == "MESH" and o.data and len(o.data.vertices) > 0]
    if not mesh_objs:
        raise RuntimeError("El modelo Bismarckia nobilis importado no contiene mallas.")

    # Combinar en una sola malla limpia en espacio mundial
    bpy.ops.object.select_all(action="DESELECT")
    for o in mesh_objs:
        o.hide_viewport = False
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = mesh_objs[0]
    if len(mesh_objs) > 1:
        bpy.ops.object.join()
    palm = bpy.context.view_layer.objects.active
    palm.name = "Tpl_Bismarckia_Nobilis_Real_Mesh"

    # Hornear transformaciones en la geometría y desvincular padres/empties sobrantes
    mw = palm.matrix_world.copy()
    palm.parent = None
    palm.matrix_world = Matrix.Identity(4)
    bm = bmesh.new()
    bm.from_mesh(palm.data)
    bm.transform(mw)

    zs = [v.co.z for v in bm.verts]
    z_min, z_max = min(zs), max(zs)
    height_raw = max(1e-4, z_max - z_min)
    # Centro XY tomado del 10% inferior (base del tronco)
    base_cut = z_min + 0.10 * height_raw
    base_pts = [v.co for v in bm.verts if v.co.z <= base_cut]
    if not base_pts:
        base_pts = [v.co for v in bm.verts]
    cx = sum(p.x for p in base_pts) / len(base_pts)
    cy = sum(p.y for p in base_pts) / len(base_pts)
    scale_f = TARGET_PALM_HEIGHT / height_raw

    norm_xf = Matrix.Diagonal((scale_f, scale_f, scale_f, 1.0)) @ Matrix.Translation((-cx, -cy, -z_min))
    bm.transform(norm_xf)
    bm.to_mesh(palm.data)
    bm.free()
    palm.data.update()

    # Borrar empties sobrantes de la importación (ej. scene_root)
    for o in new_objs:
        if o != palm and o.name in bpy.data.objects:
            bpy.data.objects.remove(o, do_unlink=True)

    # Estadísticas UV
    if palm.data.uv_layers:
        uvd = palm.data.uv_layers.active.data
        us = [d.uv[0] for d in uvd]
        vs = [d.uv[1] for d in uvd]
        print(
            f"[bismarckia] Normalizada: v={len(palm.data.vertices)} p={len(palm.data.polygons)} "
            f"dims=({palm.dimensions.x:.2f},{palm.dimensions.y:.2f},{palm.dimensions.z:.2f}) "
            f"uv=({min(us):.3f}..{max(us):.3f}, {min(vs):.3f}..{max(vs):.3f})",
            flush=True,
        )

    # Enriquecer material PBR (sin alterar el hermoso tono azul-plateado original de AM85_050_color.jpg)
    for ms in palm.material_slots:
        mat = ms.material
        if mat is None:
            continue
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = _get_bsdf(mat)
        if bsdf is None:
            continue
        tex_node = None
        for n in nt.nodes:
            if n.type == "TEX_IMAGE":
                tex_node = n
                break
        if tex_node is None and tex_p.is_file():
            tex_node = nt.nodes.new("ShaderNodeTexImage")
            tex_node.location = (bsdf.location.x - 420, bsdf.location.y + 120)
            tex_node.image = _load_image_cached(bpy, tex_p, "sRGB")
            nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
        elif tex_node is not None and tex_node.image is not None:
            try:
                tex_node.image.colorspace_settings.name = "sRGB"
            except Exception:
                pass
            if not bsdf.inputs["Base Color"].is_linked:
                nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])

        # Bump suave desde luminancia de AM85_050_color.jpg
        if tex_node is not None and not bsdf.inputs["Normal"].is_linked:
            bump = nt.nodes.new("ShaderNodeBump")
            bump.name = "IUAC_Bismarckia_Bump"
            bump.location = (bsdf.location.x - 210, bsdf.location.y - 220)
            bump.inputs["Strength"].default_value = 0.25
            bump.inputs["Distance"].default_value = 0.015
            nt.links.new(tex_node.outputs["Color"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

        r_inp = bsdf.inputs.get("Roughness")
        if r_inp is not None and not r_inp.is_linked:
            r_inp.default_value = 0.52
        sp_inp = bsdf.inputs.get("Specular")
        if sp_inp is not None and not sp_inp.is_linked:
            sp_inp.default_value = 0.35

    # Mover a colección plantilla no enlazada a scene.collection
    old_col = bpy.data.collections.get("_Tpl_Bismarckia_Nobilis_Real")
    if old_col is not None:
        for o in list(old_col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old_col)
    tpl_col = bpy.data.collections.new("_Tpl_Bismarckia_Nobilis_Real")
    tpl_col.use_fake_user = True
    for c in list(palm.users_collection):
        c.objects.unlink(palm)
    tpl_col.objects.link(palm)
    return tpl_col


def _place_bismarckia_instances(bpy: Any, tpl_col: Any) -> int:
    """Oculta las 13 palmeras procedurales y coloca instancias de `_Tpl_Bismarckia_Nobilis_Real`."""
    old_col = bpy.data.collections.get("Realismo_Palmas_Bismarckia")
    if old_col is not None:
        for o in list(old_col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old_col)

    out_col = bpy.data.collections.new("Realismo_Palmas_Bismarckia")
    bpy.context.scene.collection.children.link(out_col)

    rng = random.Random(2026)
    placed = 0
    for idx, (copa_nm, tronco_nm, fixed_sc, fallback_z) in enumerate(BISMARCKIA_SLOTS, start=1):
        copa = bpy.data.objects.get(copa_nm)
        if copa is None:
            print(f"[bismarckia] WARN: no se encontró {copa_nm}", flush=True)
            continue
        x, y = copa.location.x, copa.location.y
        ground_z = fallback_z
        tronco_h = max(0.2, copa.location.z - fallback_z)

        if tronco_nm:
            tronco = bpy.data.objects.get(tronco_nm)
            if tronco is not None and tronco.type == "MESH" and len(tronco.data.vertices) > 0:
                zs = [(tronco.matrix_world @ v.co).z for v in tronco.data.vertices]
                ground_z = min(zs)
                tronco_h = max(0.2, max(zs) - ground_z)
                tronco.hide_render = True
                tronco.hide_viewport = True

        copa.hide_render = True
        copa.hide_viewport = True

        if fixed_sc is not None:
            sc = fixed_sc
        else:
            raw_sc = (tronco_h + 2.35) / TARGET_PALM_HEIGHT
            sc = max(0.90, min(1.15, raw_sc)) * rng.uniform(0.96, 1.04)

        inst = bpy.data.objects.new(f"Realismo_Bismarckia_{idx:02d}", None)
        inst.instance_type = "COLLECTION"
        inst.instance_collection = tpl_col
        inst.location = (x, y, ground_z)
        inst.rotation_euler = (0.0, 0.0, rng.uniform(0.0, 2.0 * math.pi))
        inst.scale = (sc, sc, sc)
        inst.hide_render = False
        inst.hide_viewport = False
        out_col.objects.link(inst)
        placed += 1
        print(
            f"[bismarckia] #{idx:02d} {copa_nm} -> ({x:.2f}, {y:.2f}, z={ground_z:.3f}) "
            f"sc={sc:.2f} (~{sc*TARGET_PALM_HEIGHT:.2f}m)",
            flush=True,
        )
    return placed


def run_blender_worker(args: argparse.Namespace) -> int:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()
    bismarckia_dir = Path(args.bismarckia_dir).resolve()
    gg_dir = Path(args.grass_ground_dir).resolve()

    gg_paths = ensure_grass_ground_maps(gg_dir)

    print(f"[worker] Abriendo {in_blend} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    size_before_mb = round(in_blend.stat().st_size / (1024 * 1024), 2)

    # --- Parte A: Suelo natural seco/verde sincronizado ---
    gg_imgs = {
        "Diffuse": _load_image_cached(bpy, gg_paths["Diffuse"], "sRGB"),
        "nor_gl": _load_image_cached(bpy, gg_paths["nor_gl"], "Non-Color"),
        "Rough": _load_image_cached(bpy, gg_paths["Rough"], "Non-Color"),
        "AO": _load_image_cached(bpy, gg_paths["AO"], "Non-Color"),
    }

    ok_silv = _build_ground_blend_material(
        bpy, "M3_Grama_Silvestre", gg_imgs,
        ramp_green_pos=0.36, ramp_dry_pos=0.62, green_tint_fac=0.55,
    )
    ok_med = _build_ground_blend_material(
        bpy, "M3_Cesped_Mediana", gg_imgs,
        ramp_green_pos=0.48, ramp_dry_pos=0.78, green_tint_fac=0.62,
    )
    print(f"[ground] M3_Grama_Silvestre={ok_silv} | M3_Cesped_Mediana={ok_med}", flush=True)

    ok_dry3d = _setup_grass_3d_dry_mix(bpy)
    print(f"[ground] grass_medium_01.002 Dead Amount sync={ok_dry3d}", flush=True)

    # Actualizar GN_IUAC_Grama3D_Hero / Pradera con raleo orgánico
    col_cp_hero = bpy.data.collections.get("_Tpl_PH_Carpet_Hero")
    col_cp_prad = bpy.data.collections.get("_Tpl_PH_Carpet_Pradera")
    if col_cp_hero:
        ng_hero = _rebuild_gn_node_group_with_dry_clearings(bpy, "GN_IUAC_Grama3D_Hero", col_cp_hero)
        o_hero = bpy.data.objects.get("Realismo_Grama3D_Puntos_Hero")
        if o_hero and o_hero.modifiers.get("GN_Grama3D"):
            mod = o_hero.modifiers["GN_Grama3D"]
            mod.node_group = ng_hero
            mod.show_viewport = False
            mod.show_render = True
            print("[gn] GN_IUAC_Grama3D_Hero actualizado con raleo seco.", flush=True)
    if col_cp_prad:
        ng_prad = _rebuild_gn_node_group_with_dry_clearings(bpy, "GN_IUAC_Grama3D_Pradera", col_cp_prad)
        o_prad = bpy.data.objects.get("Realismo_Grama3D_Puntos_Pradera")
        if o_prad and o_prad.modifiers.get("GN_Grama3D"):
            mod = o_prad.modifiers["GN_Grama3D"]
            mod.node_group = ng_prad
            mod.show_viewport = False
            mod.show_render = True
            print("[gn] GN_IUAC_Grama3D_Pradera actualizado con raleo seco.", flush=True)

    # --- Parte B: Reemplazar las 13 palmeras Bismarckia nobilis ---
    tpl_col = _build_bismarckia_template(bpy, bmesh, bismarckia_dir)
    n_placed = _place_bismarckia_instances(bpy, tpl_col)
    print(f"[bismarckia] Instancias colocadas: {n_placed}/{len(BISMARCKIA_SLOTS)}", flush=True)

    # Empaquetar todas las imágenes nuevas
    try:
        bpy.ops.file.pack_all()
    except Exception as exc:
        print(f"[pack] WARN: {exc}", flush=True)

    unpacked = [
        img.name for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None and img.users > 0
    ]
    webp_imgs = [
        img.name for img in bpy.data.images
        if img.name.lower().endswith(".webp") or (img.filepath and img.filepath.lower().endswith(".webp"))
    ]
    print(f"[audit] unpacked={len(unpacked)} ({unpacked[:5]}) | webp={len(webp_imgs)}", flush=True)

    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    size_after_mb = round(out_blend.stat().st_size / (1024 * 1024), 2)
    print(f"[worker] LISTO | {size_before_mb:.1f} -> {size_after_mb:.1f} MB | {time.time() - t0:.1f}s", flush=True)
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_blend = Path(args.input).resolve() if args.input else MASTER_REALISMO
    bismarckia_dir = Path(args.bismarckia_dir).resolve() if args.bismarckia_dir else DEFAULT_BISMARCKIA_DIR
    gg_dir = Path(args.grass_ground_dir).resolve() if args.grass_ground_dir else DEFAULT_GRASS_GROUND_DIR

    ensure_grass_ground_maps(gg_dir)

    with tempfile.TemporaryDirectory(prefix="iuac_bism_gg_") as tmp_dir:
        tmp_out = Path(tmp_dir) / in_blend.name
        cmd = [
            str(DEFAULT_BLENDER),
            "-b",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(Path(__file__).resolve()),
            "--",
            "--blender-worker",
            "--input",
            str(in_blend),
            "--output",
            str(tmp_out),
            "--bismarckia-dir",
            str(bismarckia_dir),
            "--grass-ground-dir",
            str(gg_dir),
        ]
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file():
            print(f"[ERROR] rc={proc.returncode}", file=sys.stderr)
            return 1
        part = in_blend.with_name(f"{in_blend.name}.part")
        part.unlink(missing_ok=True)
        shutil.copy2(tmp_out, part)
        os.replace(str(part), str(in_blend))
        print(f"[controller] Guardado -> {in_blend} ({in_blend.stat().st_size / 1048576:.1f} MB)")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--blender-worker", action="store_true")
    p.add_argument("--input", default="")
    p.add_argument("--output", default="")
    p.add_argument("--bismarckia-dir", default=str(DEFAULT_BISMARCKIA_DIR))
    p.add_argument("--grass-ground-dir", default=str(DEFAULT_GRASS_GROUND_DIR))
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller(a))
