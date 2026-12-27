"""
scripts/realismo/aplicar_lookdev_fotorrealista_v2.py

Pase global idempotente y no destructivo de Lookdev Fotorrealista v2
(integrando "TriForce of 3D Realism" de Kaizen + "Cycles Speed & Sharpness"
de BadgerBricks), estrictamente compatible con Blender 3.6.23 LTS y
Blender 4.5.9 LTS.

Todos los nodos/objetos/colecciones nuevos usan prefijo `IUAC_LD2_`,
`Realismo_Cloud_Gobo` o `Realismo_Volumetria_Hero` para re-ejecución 100% limpia
sin tocar ni romper los nodos previos `IUAC_LD_` (v1).

Mejoras aplicadas:
  1. Materiales v2 (Pilar 1A):
     - Azotea roja (`Membrana_Azotea_Rojo_Terracota_PBR`): solapes de manto
       asfáltico (`TexWave`), manchas de impermeabilizante/agua seca, AO, Bevel
       y desaturación solar leve.
     - Vidrios exteriores omitidos en v1 (`Vidrio_Reflectivo_Azul_Oscuro`,
       `Mat_INTB_Aerocentro_Vidrio`): Fresnel `IOR=1.52`, `Roughness=0.028` y
       micro-ondulación float.
     - Interiores (`PB_Ala_Este_02B_Integrada`, `M1_PA_Planta_Alta_Integrada`,
       `07b_Int_Recorrido_Aeropuerto`, `M3_Comedor_Integrado`, `M5_APP_*`,
       `M2_TWR_*`, `INT_B_Realismo_BK_PBR`): Bevel fino (`0.004-0.006 m`),
       AO corto (`0.40-0.55 m`), Roughness orgánica (pisos con reflejo roto
       `0.12-0.34`) y variación `Object Info -> Random` (`0.93-1.07`) en madera,
       plásticos, telas, sillas y pinturas de autos.
     - Contact Grime (suciedad por proximidad en Z `0.05..0.55 m`) en muros
       exteriores, brocales y fachadas de hangares/galpones.
  2. Micro-desorden procedural anti-clonación (Pilar 1B):
     - Jitter determinista (`random.Random(20261226)`) sobre raíces de sillas
       del Auditorio, sillas de oficina/comedor, autos estacionados y mesas
       picnic (marcado con `iuac_ld_v2_jittered=True` para idempotencia).
  3. Iluminación jerárquica y atmósfera (Pilar 2):
     - `Area Lights` interiores con `spread = 105°` y contraste escenario/sala
       en Auditorio (`Luz_Auditorio_E` cálida 195W vs `Luz_Auditorio_W` neutra 110W).
     - `Light Portals` adicionales en PB Recepción Sur, PA Pasillo Principal y
       Comedor Este.
     - Cielo caribeño recalibrado: relleno difuso HDRI `1.05 -> 0.72` para mayor
       punch solar y horizonte menos saturado (bruma húmeda costera real).
     - `Realismo_Cloud_Gobo`: plano invisible a cámara/reflejos a `Z=420 m` que
       proyecta sombras suaves de nubes sobre vistas aéreas y pistas.
     - `Realismo_Volumetria_Hero`: 3 cajas `Volume Scatter` locales (TWR, APP y
       Escalera curva) con densidad muy baja (`0.0022`), `Anisotropy=0.82` y
       `visible_shadow=False`.
  4. Óptica, Cycles sharpness y Compositor v2 (Pilar 3):
     - `BLACKMAN_HARRIS` con `filter_width = 1.05`, `use_animated_seed = True`
       y `adaptive_min_samples = 16`.
     - `Glare` (`FOG_GLOW`, `threshold=1.45`, `mix=-0.88`, `size=8`),
       `Lens Distortion` (`Distort=0.004`, `Dispersion=0.0005`, `Fit=True`),
       y grano fino de sensor (`IUAC_LD2_GrainMix`, `LINEAR_LIGHT`, `Fac=0.015`)
       justo antes de la viñeta (muteable en 1 línea para flujos RIFE).
     - Depth of Field físico (`aperture_blades=9`, `f/5.0`) en cámaras QA
       perspectiva sin DoF previo.
"""
from __future__ import annotations

import argparse
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

_SCRIPT_PARENTS = Path(__file__).resolve().parents
PROJECT_ROOT = _SCRIPT_PARENTS[2] if len(_SCRIPT_PARENTS) > 2 else _SCRIPT_PARENTS[-1]
GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
DEFAULT_LOCAL_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
DEFAULT_GDRIVE_BLEND = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

INTERIOR_COL_KEYWORDS = (
    "pb_ala_este_02b",
    "m1_pa_planta_alta",
    "07b_int_recorrido",
    "m3_comedor_integrado",
    "m5_app_",
    "m2_twr_",
)
EXT_AND_INT_COL_KEYWORDS = INTERIOR_COL_KEYWORDS + (
    "int_b_realismo_bk_pbr",
    "01_ext_",
    "02_ext_",
    "03_ext_",
    "04_ext_",
    "05_ext_",
)

SKIP_MAT_KEYWORDS = (
    "glass", "vidrio", "cristal", "mirror", "espejo", "water", "agua",
    "pantalla", "screen", "radar", "tv_", "monitor", "display", "led",
    "emiss", "luz_", "lamp", "logo", "cartel", "senal", "letrero",
    "afiche", "pizarra", "mapa", "bandera", "cartelera", "aviso",
    "corcho", "foliage", "leaf", "hoja", "grass", "grama", "palm",
    "bismarckia", "bark", "tree", "shrub", "fern", "moss", "sky",
    "cloud", "gobo", "volume", "volum", "light", "baliza", "dome",
    "decal", "texto", "text_", "poster", "mural", "cuadro", "escudo",
    "mat_sat", "ortho", "satel", "asfalto", "pista", "rodaje",
    "20087_", "pine", "neon", "glow", "indicador",
)


# ---------------------------------------------------------------------------
# Helpers defensivos multi-versión (Blender 3.6.23 LTS / Blender 4.5.9 LTS)
# ---------------------------------------------------------------------------
def _mix_node(
    nt: Any,
    data_type: str,
    blend_type: str = "MIX",
    loc: tuple[float, float] = (0.0, 0.0),
    name: str = "IUAC_LD2_Mix",
):
    if data_type == "RGBA":
        try:
            n = nt.nodes.new("ShaderNodeMix")
            n.data_type = "RGBA"
            n.blend_type = blend_type
            n.name = name
            n.location = loc
            return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
        except Exception:
            n = nt.nodes.new("ShaderNodeMixRGB")
            n.blend_type = blend_type
            n.name = name
            n.location = loc
            return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "FLOAT"
        n.name = name
        n.location = loc
        return n, n.inputs[0], n.inputs[2], n.inputs[3], n.outputs[0]
    except Exception:
        n = nt.nodes.new("ShaderNodeMapRange")
        n.name = name
        n.location = loc
        return n, n.inputs["Value"], n.inputs["To Min"], n.inputs["To Max"], n.outputs["Result"]


def _set_comp_param(node: Any, prop_name: str, input_names: tuple[str, ...], val: Any) -> bool:
    """Blender 4.5 convirtió algunas propiedades de compositor en sockets."""
    for in_name in input_names:
        sock = node.inputs.get(in_name)
        if sock is not None:
            try:
                sock.default_value = val
                return True
            except Exception:
                pass
    if hasattr(node, prop_name):
        try:
            setattr(node, prop_name, val)
            return True
        except Exception:
            pass
    return False


def _has_ld(nt: Any) -> bool:
    return any(n.name.startswith(("IUAC_LD_", "IUAC_LD2_")) for n in nt.nodes)


def _has_ld2(nt: Any) -> bool:
    return any(n.name.startswith("IUAC_LD2_") for n in nt.nodes)


def _get_bsdf(mat: Any) -> Any:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return None
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def _is_emissive_bsdf(bsdf: Any) -> bool:
    es = bsdf.inputs.get("Emission Strength")
    if es is None:
        return False
    if es.is_linked:
        return True
    if float(es.default_value) <= 0.05:
        return False
    ec = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
    if ec is None:
        return False
    if ec.is_linked:
        return True
    return max(float(ec.default_value[0]), float(ec.default_value[1]), float(ec.default_value[2])) > 0.05


def _is_transmissive_bsdf(bsdf: Any) -> bool:
    for k in ("Transmission Weight", "Transmission"):
        tr = bsdf.inputs.get(k)
        if tr is not None and not tr.is_linked and float(tr.default_value) > 0.15:
            return True
    al = bsdf.inputs.get("Alpha")
    if al is not None and not al.is_linked and float(al.default_value) < 0.90:
        return True
    return False


def _should_skip_mat_name(name: str) -> bool:
    nl = name.lower()
    return any(k in nl for k in SKIP_MAT_KEYWORDS)


def _cleanup_ld2_in_material_tree(nt: Any) -> None:
    """Restaura conexiones puente si el material tenía nodos IUAC_LD2_ previos."""
    if nt is None or not _has_ld2(nt):
        return
    # Re-conectar enlaces previos desde los nodos de entrada antes de borrar
    bridges = [
        ("IUAC_LD2_GrimeMul", 6, "Base Color"),
        ("IUAC_LD2_HSV", "Color", "Base Color"),
        ("IUAC_LD2_AOMul", 6, "Base Color"),
        ("IUAC_LD2_RoughBlend", 2, "Roughness"),
        ("IUAC_LD2_Bevel", "Normal", "Normal"),
        ("IUAC_LD2_GlassBump", "Normal", "Normal"),
        ("IUAC_LD2_WaveBump", "Normal", "Normal"),
    ]
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is not None:
        # GrimeMul puenteaba directamente hacia Base Color (después de v1)
        gm = nt.nodes.get("IUAC_LD2_GrimeMul")
        if gm is not None:
            src_sock = None
            inp = gm.inputs[6] if len(gm.inputs) > 6 else gm.inputs.get("Color1")
            if inp is not None and inp.is_linked:
                src_sock = inp.links[0].from_socket
            if src_sock is not None:
                # Si la entrada Base Color venía de algún nodo IUAC_LD2_, restaurar
                bc_in = bsdf.inputs["Base Color"]
                if bc_in.is_linked and bc_in.links[0].from_node.name.startswith("IUAC_LD2_"):
                    nt.links.new(src_sock, bc_in)
        else:
            # Materiales que sólo tienen IUAC_LD2_ (sin v1)
            for node_nm, inp_key, bsdf_key in bridges:
                nd = nt.nodes.get(node_nm)
                if nd is None:
                    continue
                target_in = bsdf.inputs.get(bsdf_key)
                if target_in is None or not target_in.is_linked:
                    continue
                if not target_in.links[0].from_node.name.startswith("IUAC_LD2_"):
                    continue
                inp = nd.inputs[inp_key] if isinstance(inp_key, int) and inp_key < len(nd.inputs) else nd.inputs.get(str(inp_key))
                if inp is None and isinstance(inp_key, int):
                    inp = nd.inputs.get("Color1") or nd.inputs.get("A")
                if inp is not None and inp.is_linked and not inp.links[0].from_node.name.startswith("IUAC_LD2_"):
                    nt.links.new(inp.links[0].from_socket, target_in)

    for n in list(nt.nodes):
        if n.name.startswith("IUAC_LD2_"):
            nt.nodes.remove(n)


def _remove_collection_recursive(bpy: Any, col_name: str) -> None:
    col = bpy.data.collections.get(col_name)
    if col is None:
        return
    for ch in list(col.children_recursive):
        for o in list(ch.objects):
            d = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if d is not None and d.users == 0 and isinstance(d, bpy.types.Mesh):
                bpy.data.meshes.remove(d)
        if ch.name in bpy.data.collections:
            bpy.data.collections.remove(ch)
    for o in list(col.objects):
        d = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if d is not None and d.users == 0:
            if isinstance(d, bpy.types.Mesh):
                bpy.data.meshes.remove(d)
            elif isinstance(d, bpy.types.Light):
                bpy.data.lights.remove(d)
    bpy.data.collections.remove(col)


def _inject_v2_pbr_detail(
    mat: Any,
    *,
    bevel_radius: float = 0.006,
    ao_dist: float = 0.55,
    ao_strength: float = 0.20,
    rough_min: float = 0.48,
    rough_max: float = 0.78,
    rough_scale: float = 1.6,
    rough_blend: float = 0.45,
    sat_mult: float = 1.0,
    val_mult: float = 1.0,
    use_obj_random: bool = False,
    rand_min: float = 0.93,
    rand_max: float = 1.07,
    roof_waves: bool = False,
    force_skip_ld_check: bool = False,
) -> bool:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    bsdf = _get_bsdf(mat)
    if bsdf is None or _is_emissive_bsdf(bsdf) or _is_transmissive_bsdf(bsdf):
        return False
    if not force_skip_ld_check and _has_ld(nt):
        return False
    if force_skip_ld_check and _has_ld2(nt):
        _cleanup_ld2_in_material_tree(nt)
        bsdf = _get_bsdf(mat)
        if bsdf is None:
            return False

    bx, by = bsdf.location.x, bsdf.location.y

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "IUAC_LD2_Geom"
    geom.location = (bx - 1080, by - 220)

    # 1. Color chain: existing -> optional HSV -> optional Object Info Random -> AO -> Base Color
    bc_in = bsdf.inputs["Base Color"]
    orig_bc = bc_in.links[0].from_socket if bc_in.is_linked else None
    orig_bc_val = tuple(bc_in.default_value)
    cur_col = orig_bc

    if abs(sat_mult - 1.0) > 1e-3 or abs(val_mult - 1.0) > 1e-3:
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.name = "IUAC_LD2_HSV"
        hsv.location = (bx - 680, by + 320)
        hsv.inputs["Saturation"].default_value = sat_mult
        hsv.inputs["Value"].default_value = val_mult
        if cur_col is not None:
            nt.links.new(cur_col, hsv.inputs["Color"])
        else:
            hsv.inputs["Color"].default_value = orig_bc_val
        cur_col = hsv.outputs["Color"]

    if use_obj_random:
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        oi.name = "IUAC_LD2_ObjInfo"
        oi.location = (bx - 920, by + 480)

        mr_rnd = nt.nodes.new("ShaderNodeMapRange")
        mr_rnd.name = "IUAC_LD2_RndVal"
        mr_rnd.clamp = True
        mr_rnd.location = (bx - 700, by + 480)
        mr_rnd.inputs["To Min"].default_value = rand_min
        mr_rnd.inputs["To Max"].default_value = rand_max
        nt.links.new(oi.outputs["Random"], mr_rnd.inputs["Value"])

        hsv_r = nt.nodes.new("ShaderNodeHueSaturation")
        hsv_r.name = "IUAC_LD2_RndHSV"
        hsv_r.location = (bx - 480, by + 420)
        nt.links.new(mr_rnd.outputs["Result"], hsv_r.inputs["Value"])
        if cur_col is not None:
            nt.links.new(cur_col, hsv_r.inputs["Color"])
        else:
            hsv_r.inputs["Color"].default_value = orig_bc_val
        cur_col = hsv_r.outputs["Color"]

    # Roof repair patches & bitumen variation
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.name = "IUAC_LD2_Noise"
    ns.location = (bx - 720, by - 80)
    ns.inputs["Scale"].default_value = rough_scale
    ns.inputs["Detail"].default_value = 6.0
    ns.inputs["Roughness"].default_value = 0.62
    nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])

    if roof_waves:
        mr_patch = nt.nodes.new("ShaderNodeMapRange")
        mr_patch.name = "IUAC_LD2_PatchRng"
        mr_patch.clamp = True
        mr_patch.location = (bx - 480, by + 180)
        mr_patch.inputs["From Min"].default_value = 0.45
        mr_patch.inputs["From Max"].default_value = 0.72
        mr_patch.inputs["To Min"].default_value = 0.0
        mr_patch.inputs["To Max"].default_value = 0.24
        nt.links.new(ns.outputs["Fac"], mr_patch.inputs["Value"])

        _, pf, pc1, pc2, p_out = _mix_node(nt, "RGBA", "MIX", (bx - 280, by + 340), "IUAC_LD2_PatchMix")
        pc2.default_value = (0.20, 0.19, 0.18, 1.0)  # parches grises de impermeabilizante
        nt.links.new(mr_patch.outputs["Result"], pf)
        if cur_col is not None:
            nt.links.new(cur_col, pc1)
        else:
            pc1.default_value = orig_bc_val
        cur_col = p_out

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.name = "IUAC_LD2_AO"
    ao.samples = 8
    ao.location = (bx - 520, by + 80)
    ao.inputs["Distance"].default_value = ao_dist

    _, ao_f, ao_c1, ao_c2, ao_out = _mix_node(nt, "RGBA", "MULTIPLY", (bx - 160, by + 260), "IUAC_LD2_AOMul")
    ao_f.default_value = ao_strength
    if cur_col is not None:
        nt.links.new(cur_col, ao_c1)
    else:
        ao_c1.default_value = orig_bc_val
    nt.links.new(ao.outputs["Color"], ao_c2)
    nt.links.new(ao_out, bc_in)

    # 2. Roughness orgánica
    rg_in = bsdf.inputs["Roughness"]
    mr_rg = nt.nodes.new("ShaderNodeMapRange")
    mr_rg.name = "IUAC_LD2_RoughRng"
    mr_rg.clamp = True
    mr_rg.location = (bx - 420, by - 120)
    mr_rg.inputs["To Min"].default_value = rough_min
    mr_rg.inputs["To Max"].default_value = rough_max
    nt.links.new(ns.outputs["Fac"], mr_rg.inputs["Value"])

    if rg_in.is_linked:
        orig_rg = rg_in.links[0].from_socket
        _, rf, r1, r2, r_out = _mix_node(nt, "FLOAT", "MIX", (bx - 180, by - 120), "IUAC_LD2_RoughBlend")
        rf.default_value = rough_blend
        nt.links.new(orig_rg, r1)
        nt.links.new(mr_rg.outputs["Result"], r2)
        nt.links.new(r_out, rg_in)
    else:
        nt.links.new(mr_rg.outputs["Result"], rg_in)

    # 3. Normal chain: optional roof wave overlaps -> Bevel
    nm_in = bsdf.inputs["Normal"]
    cur_nm = nm_in.links[0].from_socket if nm_in.is_linked else None

    if roof_waves:
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.name = "IUAC_LD2_RoofWave"
        wv.location = (bx - 620, by - 360)
        wv.wave_type = "BANDS"
        wv.bands_direction = "X"
        wv.wave_profile = "SAW"
        wv.inputs["Scale"].default_value = 0.85
        wv.inputs["Distortion"].default_value = 0.35
        wv.inputs["Detail"].default_value = 2.0
        nt.links.new(geom.outputs["Position"], wv.inputs["Vector"])

        wbmp = nt.nodes.new("ShaderNodeBump")
        wbmp.name = "IUAC_LD2_WaveBump"
        wbmp.location = (bx - 380, by - 360)
        wbmp.inputs["Strength"].default_value = 0.06
        wbmp.inputs["Distance"].default_value = 0.02
        nt.links.new(wv.outputs["Fac"], wbmp.inputs["Height"])
        if cur_nm is not None:
            nt.links.new(cur_nm, wbmp.inputs["Normal"])
        cur_nm = wbmp.outputs["Normal"]

    if bevel_radius > 1e-4:
        bev = nt.nodes.new("ShaderNodeBevel")
        bev.name = "IUAC_LD2_Bevel"
        bev.samples = 4
        bev.location = (bx - 180, by - 360)
        bev.inputs["Radius"].default_value = bevel_radius
        if cur_nm is not None:
            nt.links.new(cur_nm, bev.inputs["Normal"])
        nt.links.new(bev.outputs["Normal"], nm_in)
    elif cur_nm is not None and cur_nm != (nm_in.links[0].from_socket if nm_in.is_linked else None):
        nt.links.new(cur_nm, nm_in)

    return True


def _inject_float_glass(mat: Any, roughness: float = 0.028) -> bool:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    if _has_ld(nt):
        return False
    bsdf = _get_bsdf(mat)
    if bsdf is None:
        return False
    bx, by = bsdf.location.x, bsdf.location.y
    if "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = 1.52
    if not bsdf.inputs["Roughness"].is_linked:
        bsdf.inputs["Roughness"].default_value = roughness

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "IUAC_LD2_GlassGeom"
    geom.location = (bx - 640, by - 320)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.name = "IUAC_LD2_GlassWave"
    ns.location = (bx - 420, by - 320)
    ns.inputs["Scale"].default_value = 0.55
    ns.inputs["Detail"].default_value = 2.0
    nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.name = "IUAC_LD2_GlassBump"
    bmp.location = (bx - 200, by - 320)
    bmp.inputs["Strength"].default_value = 0.005
    bmp.inputs["Distance"].default_value = 0.012
    nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
    if bsdf.inputs["Normal"].is_linked:
        nt.links.new(bsdf.inputs["Normal"].links[0].from_socket, bmp.inputs["Normal"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return True


def _inject_contact_grime(mat: Any, z_min: float = 0.05, z_max: float = 0.55, dark_min: float = 0.80) -> bool:
    """Añade suciedad sutil por proximidad al suelo (Z=0.05..0.55 m) modulada con ruido."""
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    if nt.nodes.get("IUAC_LD2_GrimeMul") is not None:
        return False
    bsdf = _get_bsdf(mat)
    if bsdf is None or _is_emissive_bsdf(bsdf):
        return False
    bx, by = bsdf.location.x, bsdf.location.y

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "IUAC_LD2_GrimeGeom"
    geom.location = (bx - 760, by + 620)

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.name = "IUAC_LD2_GrimeSepZ"
    sep.location = (bx - 560, by + 620)
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])

    mr_z = nt.nodes.new("ShaderNodeMapRange")
    mr_z.name = "IUAC_LD2_GrimeRangeZ"
    mr_z.clamp = True
    mr_z.location = (bx - 380, by + 620)
    mr_z.inputs["From Min"].default_value = z_min
    mr_z.inputs["From Max"].default_value = z_max
    mr_z.inputs["To Min"].default_value = 1.0
    mr_z.inputs["To Max"].default_value = 0.0
    nt.links.new(sep.outputs["Z"], mr_z.inputs["Value"])

    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.name = "IUAC_LD2_GrimeNoise"
    ns.location = (bx - 560, by + 460)
    ns.inputs["Scale"].default_value = 2.4
    ns.inputs["Detail"].default_value = 7.0
    ns.inputs["Roughness"].default_value = 0.70
    nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])

    mul_m = nt.nodes.new("ShaderNodeMath")
    mul_m.name = "IUAC_LD2_GrimeMask"
    mul_m.operation = "MULTIPLY"
    mul_m.use_clamp = True
    mul_m.location = (bx - 200, by + 560)
    nt.links.new(mr_z.outputs["Result"], mul_m.inputs[0])
    nt.links.new(ns.outputs["Fac"], mul_m.inputs[1])

    bc_in = bsdf.inputs["Base Color"]
    orig_bc = bc_in.links[0].from_socket if bc_in.is_linked else None
    orig_val = tuple(bc_in.default_value)

    _, gf, gc1, gc2, g_out = _mix_node(nt, "RGBA", "MULTIPLY", (bx - 20, by + 480), "IUAC_LD2_GrimeMul")
    gc2.default_value = (dark_min, dark_min * 0.96, dark_min * 0.88, 1.0)
    nt.links.new(mul_m.outputs["Value"], gf)
    if orig_bc is not None:
        nt.links.new(orig_bc, gc1)
    else:
        gc1.default_value = orig_val
    nt.links.new(g_out, bc_in)
    return True


def _collect_mats_by_collection(bpy: Any, keywords: tuple[str, ...]) -> set[str]:
    found: set[str] = set()
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.hide_render:
            continue
        cnames = " ".join(c.name.lower() for c in obj.users_collection)
        if not any(k in cnames for k in keywords):
            continue
        for sl in obj.material_slots:
            if sl.material is not None:
                found.add(sl.material.name)
    return found


def upgrade_materials_v2(bpy: Any) -> dict[str, int]:
    stats = {"roof": 0, "glass": 0, "walls": 0, "floors": 0, "wood_metal": 0, "grime": 0}

    # 1. Azotea roja terracota (omitida en v1)
    roof_mat = bpy.data.materials.get("Membrana_Azotea_Rojo_Terracota_PBR")
    if _inject_v2_pbr_detail(
        roof_mat,
        bevel_radius=0.014,
        ao_dist=1.5,
        ao_strength=0.28,
        rough_min=0.42,
        rough_max=0.86,
        rough_scale=0.45,
        rough_blend=0.55,
        sat_mult=0.90,
        val_mult=0.92,
        roof_waves=True,
    ):
        stats["roof"] += 1
    elif roof_mat is not None:
        nt_r = roof_mat.node_tree if roof_mat.use_nodes else None
        bs_r = _get_bsdf(roof_mat)
        print(f"[lookdev_v2] INFO roof skipped: has_ld={_has_ld(nt_r) if nt_r else None} emis={_is_emissive_bsdf(bs_r) if bs_r else None} trans={_is_transmissive_bsdf(bs_r) if bs_r else None}", flush=True)

    # 2. Vidrios reflectivos omitidos en v1
    for gm in ("Vidrio_Reflectivo_Azul_Oscuro", "Mat_INTB_Aerocentro_Vidrio"):
        if _inject_float_glass(bpy.data.materials.get(gm), roughness=0.028):
            stats["glass"] += 1

    # 3. Materiales explícitos de interiores/contexto + detección segura por colección
    explicit_walls = {
        "Pared_Pintura_Blanca_Cepillada",
        "Pared_Pintura_Blanca_Cepillada.001",
        "Pared_Pintura_Blanca_Cepillada.002",
        "Int_Pared_Blanca_Satin",
        "Pared_Pintura_Azul_Cepillada",
        "Mat_INTB_Aerocentro_Blanco",
        "Mat_INTB_Galpon_Muro_Concreto_2K",
        "M3_Concreto_Pretil",
        "Entrecalle_Gris_Claro_2026",
    }
    explicit_floors = {
        "Bano_Piso_Granito_Gris",
        "Bano_Piso_Granito_Gris.001",
        "Bano_Piso_Granito_Gris.002",
    }
    explicit_wood_metal = {
        "Polished Oak Wood",
        "Puerta_BK_Madera_2K",
        "Puerta_BK_Madera_2K.001",
        "Puerta_BK_Madera_2K.002",
        "M5_Acero_Cepillado_Inox",
        "M5_Acero_Grafito_Consola",
        "Rojo_Oxido_Metal_2026",
        "Aluminio_Anodizado_Negro",
        "PA_Marco_Aluminio_Plata",
        "RecP_Metal_Negro_Mate",
        "RecP_Metal_Negro_Mate.001",
        "Plastico_Negro",
        "Int_Zocalo_Gris_Medio",
        "M1_PA_Baseboard_Black",
        "M3_Metal_Valla_Negro",
        "M3_Metal_Cerca_Galv",
        "Mat_INTB_Galpon_Porton_Metal_2K",
        "Mat_INTB_Acero_Estructura",
        "Puerta_BK_Marco_Aluminio_Negro",
        "M3_Aluminio_Negro",
        "M3_Aluminio_Plata",
        "Int_Tuberia_Blanca_EMT",
        "Int_Metal_Oscuro",
        "Brushed Aluminum.001",
        "Metal Semirough 01",
        "Metal Semirough 01.001",
    }

    int_mats = _collect_mats_by_collection(bpy, INTERIOR_COL_KEYWORDS)
    arch_mats = _collect_mats_by_collection(bpy, EXT_AND_INT_COL_KEYWORDS)

    for mname in sorted(explicit_floors | int_mats):
        if mname not in explicit_floors:
            nl = mname.lower()
            if not any(k in nl for k in ("piso", "granito", "ceramica", "porcelanato", "terrazzo", "marmol", "floor", "tile")):
                continue
        if _should_skip_mat_name(mname) and mname not in explicit_floors:
            continue
        if _inject_v2_pbr_detail(
            bpy.data.materials.get(mname),
            bevel_radius=0.004,
            ao_dist=0.45,
            ao_strength=0.18,
            rough_min=0.12,
            rough_max=0.34,
            rough_scale=1.6,
            rough_blend=0.45,
        ):
            stats["floors"] += 1

    for mname in sorted(explicit_walls | int_mats):
        if mname not in explicit_walls:
            nl = mname.lower()
            if not any(k in nl for k in ("pared", "muro", "estuco", "wall", "plaster", "yeso", "techo", "cielo", "zocalo", "concreto", "ceiling")):
                continue
        if _should_skip_mat_name(mname) and mname not in explicit_walls:
            continue
        if _inject_v2_pbr_detail(
            bpy.data.materials.get(mname),
            bevel_radius=0.006,
            ao_dist=0.55,
            ao_strength=0.22,
            rough_min=0.52,
            rough_max=0.76,
            rough_scale=1.2,
            rough_blend=0.40,
        ):
            stats["walls"] += 1

    rand_re = re.compile(r"(silla|butaca|tapiz|tela|madera|wood|fabric|oak|plastic|car paint)", re.I)
    for mname in sorted(explicit_wood_metal | arch_mats):
        if mname not in explicit_wood_metal:
            nl = mname.lower()
            if not any(k in nl for k in ("madera", "wood", "silla", "butaca", "tapiz", "tela", "fabric", "metal", "acero", "alumin", "car paint")):
                continue
        if _should_skip_mat_name(mname) and mname not in explicit_wood_metal:
            continue
        use_rnd = bool(rand_re.search(mname))
        is_metal = any(k in mname.lower() for k in ("metal", "acero", "alumin", "inox", "chrome", "nickel"))
        if _inject_v2_pbr_detail(
            bpy.data.materials.get(mname),
            bevel_radius=0.005,
            ao_dist=0.40,
            ao_strength=0.18,
            rough_min=0.18 if is_metal else 0.34,
            rough_max=0.46 if is_metal else 0.68,
            rough_scale=2.2,
            rough_blend=0.35,
            use_obj_random=use_rnd,
            rand_min=0.93,
            rand_max=1.07,
        ):
            stats["wood_metal"] += 1

    # Variación Random en pinturas de vehículos (aunque tengan nombres variados)
    for mat in bpy.data.materials:
        if "car paint" in mat.name.lower() and not _has_ld(mat.node_tree if mat.use_nodes else None):
            if _inject_v2_pbr_detail(
                mat, bevel_radius=0.0, ao_dist=0.45, ao_strength=0.14,
                rough_min=0.08, rough_max=0.18, rough_blend=0.25,
                use_obj_random=True, rand_min=0.93, rand_max=1.07,
            ):
                stats["wood_metal"] += 1

    # 4. Exterior Contact Grime (Z 0.05..0.55 m) — capa limpia tras nodos v1
    grime_targets = (
        "Pared_Estuco_Azul_Aviacion",
        "Mat_AnexoSVBC_Muro_Crema",
        "Comedor_Estuco_Blanco_Fachada",
        "M4_H1_Fascia_Blanca",
        "M4_H1_Oficina_Azul",
        "Amarillo_Brocal_Vial",
        "Mat_Banqueta_Cemento_Azul_BAER",
        "Mat_INTB_Galpon_Muro_Concreto_2K",
    )
    for gm in grime_targets:
        if _inject_contact_grime(bpy.data.materials.get(gm), z_min=0.05, z_max=0.55, dark_min=0.80):
            stats["grime"] += 1

    print(f"[lookdev_v2] Materiales actualizados: {stats}", flush=True)
    return stats


# ---------------------------------------------------------------------------
# Pilar 1B: Micro-desorden procedural anti-clonación (idempotente)
# ---------------------------------------------------------------------------
def _is_safe_jitter_root(obj: Any) -> bool:
    p = obj.parent
    if p is None:
        return True
    pn = p.name.lower()
    if p.type == "EMPTY" and any(k in pn for k in ("root", "anchor", "estac_", "auditorio", "comedor", "caney", "pb_")):
        return True
    return False


def apply_micro_disorder(bpy: Any) -> dict[str, int]:
    rng = random.Random(20261226)
    counts = {"auditorio_sillas": 0, "office_comedor_sillas": 0, "vehiculos": 0, "mesas_picnic": 0}

    for obj in bpy.data.objects:
        if obj.get("iuac_ld_v2_jittered"):
            continue
        if not _is_safe_jitter_root(obj):
            continue
        # Saltar si tiene animación (no alterar keyframes)
        if obj.animation_data and obj.animation_data.action:
            continue

        nm = obj.name
        nml = nm.lower()

        if nm.startswith("Auditorio_Silla_"):
            obj.rotation_euler.z += math.radians(rng.uniform(-3.0, 3.0))
            obj.location.x += rng.uniform(-0.018, 0.018)
            obj.location.y += rng.uniform(-0.018, 0.018)
            obj["iuac_ld_v2_jittered"] = True
            counts["auditorio_sillas"] += 1
        elif (
            nm.startswith("M1BK_bk_office_swivel_chair_")
            or nm.startswith("Ergonomic Executive Office Chair")
            or nm.startswith("Comedor_Silla_")
        ):
            obj.rotation_euler.z += math.radians(rng.uniform(-6.0, 6.0))
            obj.location.x += rng.uniform(-0.025, 0.025)
            obj.location.y += rng.uniform(-0.025, 0.025)
            obj["iuac_ld_v2_jittered"] = True
            counts["office_comedor_sillas"] += 1
        elif nm.startswith("Estac_Vehiculo_") and (obj.type == "EMPTY" or obj.parent is None or "root" in (obj.parent.name.lower() if obj.parent else "")):
            obj.rotation_euler.z += math.radians(rng.uniform(-1.6, 1.6))
            obj.location.x += rng.uniform(-0.04, 0.04)
            obj.location.y += rng.uniform(-0.04, 0.04)
            obj["iuac_ld_v2_jittered"] = True
            counts["vehiculos"] += 1
        elif nm.startswith("Caney_Mesa_Picnic_"):
            obj.rotation_euler.z += math.radians(rng.uniform(-1.5, 1.5))
            obj.location.x += rng.uniform(-0.02, 0.02)
            obj.location.y += rng.uniform(-0.02, 0.02)
            obj["iuac_ld_v2_jittered"] = True
            counts["mesas_picnic"] += 1

    print(f"[lookdev_v2] Micro-desorden aplicado: {counts}", flush=True)
    return counts


# ---------------------------------------------------------------------------
# Pilar 2: Iluminación jerárquica, cielo costero, Cloud Gobo y Volumetría
# ---------------------------------------------------------------------------
def upgrade_lighting_and_atmosphere_v2(bpy: Any) -> dict[str, Any]:
    from mathutils import Euler, Matrix, Vector

    sc = bpy.context.scene
    res: dict[str, Any] = {
        "area_spread": 0,
        "portals": 0,
        "hdri_strength": None,
        "sky_ramp_updated": False,
        "cloud_gobo": False,
        "volumetrics": 0,
    }

    # 1. Area Lights interiores con spread controlado (105°) + jerarquía en Auditorio
    for o in bpy.data.objects:
        if o.type != "LIGHT" or o.data.type != "AREA":
            continue
        if getattr(o.data, "is_portal", False):
            continue
        cnames = " ".join(c.name.lower() for c in o.users_collection)
        is_int = (
            o.name.startswith(("Luz_", "Int", "Bano_", "M2_Luz_Techo", "M5_"))
            or any(k in cnames for k in INTERIOR_COL_KEYWORDS)
        )
        if not is_int:
            continue
        if hasattr(o.data, "spread"):
            o.data.spread = math.radians(105.0)
            res["area_spread"] += 1

    aud_e = bpy.data.objects.get("Luz_Auditorio_E")
    if aud_e and aud_e.type == "LIGHT" and aud_e.data.type == "AREA":
        aud_e.data.energy = 195.0
        aud_e.data.color = (1.0, 0.96, 0.90)
        if hasattr(aud_e.data, "spread"):
            aud_e.data.spread = math.radians(95.0)
    aud_w = bpy.data.objects.get("Luz_Auditorio_W")
    if aud_w and aud_w.type == "LIGHT" and aud_w.data.type == "AREA":
        aud_w.data.energy = 110.0
        aud_w.data.color = (0.94, 0.96, 1.0)
        if hasattr(aud_w.data, "spread"):
            aud_w.data.spread = math.radians(100.0)

    # 2. Light Portals completos (preservando los 3 previos + 3 nuevos en PB/PA/Comedor)
    _remove_collection_recursive(bpy, "Realismo_Light_Portals")
    col_p = bpy.data.collections.new("Realismo_Light_Portals")
    sc.collection.children.link(col_p)

    root_b = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    mat_b = root_b.matrix_world.copy() if root_b is not None else Matrix.Identity(4)
    root_c = bpy.data.objects.get("M3_Anchor_Comedor")
    mat_c = root_c.matrix_world.copy() if root_c is not None else Matrix.Identity(4)

    world_portals = [
        ("Portal_PB_Acceso_Este", (-43.8, 12.5, 2.2), (90.0, 0.0, -79.8), 6.0, 2.8),
        ("Portal_PA_Mirador_Este", (-44.2, 13.5, 6.2), (90.0, 0.0, -79.8), 5.5, 2.6),
        ("Portal_PB_Ventanal_Norte", (-52.0, 32.0, 2.2), (90.0, 0.0, -79.8), 10.0, 2.6),
    ]
    local_portals = [
        ("Portal_PB_Recepcion_Sur", mat_b, (8.15, 0.25, 1.85), (90.0, 0.0, 0.0), 4.8, 2.5),
        ("Portal_PA_Pasillo_Principal", mat_b, (-12.5, 1.25, 5.95), (90.0, 0.0, 0.0), 8.5, 2.1),
        ("Portal_Comedor_Acceso_Este", mat_c, (15.6, 5.0, 1.85), (90.0, 0.0, 90.0), 4.2, 2.4),
    ]
    for pname, loc, rot_deg, sx, sy in world_portals:
        ld = bpy.data.lights.new(pname, type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        if hasattr(ld, "is_portal"):
            ld.is_portal = True
        lo = bpy.data.objects.new(pname, ld)
        lo.location = Vector(loc)
        lo.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")
        col_p.objects.link(lo)
        res["portals"] += 1

    for pname, xform, lloc, lrot_deg, sx, sy in local_portals:
        ld = bpy.data.lights.new(pname, type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        if hasattr(ld, "is_portal"):
            ld.is_portal = True
        lo = bpy.data.objects.new(pname, ld)
        rot_m = Euler(tuple(math.radians(a) for a in lrot_deg), "XYZ").to_matrix().to_4x4()
        mw = xform @ Matrix.Translation(Vector(lloc)) @ rot_m
        lo.matrix_world = mw
        col_p.objects.link(lo)
        res["portals"] += 1

    # 3. Cielo costero real + mayor contraste Sol vs HDRI
    if sc.world and sc.world.use_nodes and sc.world.node_tree:
        wnt = sc.world.node_tree
        for n in wnt.nodes:
            if n.type == "BACKGROUND":
                col_in = n.inputs.get("Color")
                if col_in and col_in.is_linked and col_in.links[0].from_node.type == "TEX_ENVIRONMENT":
                    n.inputs["Strength"].default_value = 0.72
                    res["hdri_strength"] = 0.72
            elif n.type == "VALTORGB":
                fac_in = n.inputs.get("Fac")
                if fac_in and fac_in.is_linked and fac_in.links[0].from_node.type == "SEPXYZ":
                    els = n.color_ramp.elements
                    while len(els) > 2:
                        els.remove(els[1])
                    els[0].position = 0.00
                    els[0].color = (0.34, 0.56, 0.88, 1.0)
                    els[1].position = 0.55
                    els[1].color = (0.04, 0.19, 0.68, 1.0)
                    em = els.new(0.18)
                    em.color = (0.11, 0.34, 0.82, 1.0)
                    res["sky_ramp_updated"] = True

    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun and sun.type == "LIGHT" and sun.data.type == "SUN":
        sun.data.energy = 6.0
        sun.data.angle = math.radians(0.85)
        sun.data.color = (1.0, 0.965, 0.905)

    # 4. Cloud Gobo (plano invisible a cámara/reflejos a Z=420 m con sombras de nubes suaves)
    _remove_collection_recursive(bpy, "Realismo_Cloud_Gobo")
    col_g = bpy.data.collections.new("Realismo_Cloud_Gobo")
    sc.collection.children.link(col_g)

    g_mesh = bpy.data.meshes.new("IUAC_LD2_CloudGobo_Mesh")
    hs = 800.0
    g_mesh.from_pydata(
        [(-hs, -hs, 0.0), (hs, -hs, 0.0), (hs, hs, 0.0), (-hs, hs, 0.0)],
        [],
        [(0, 1, 2, 3)],
    )
    g_mesh.update()
    g_obj = bpy.data.objects.new("IUAC_LD2_CloudGobo", g_mesh)
    g_obj.location = (0.0, 0.0, 420.0)
    for flag in ("visible_camera", "visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter"):
        if hasattr(g_obj, flag):
            setattr(g_obj, flag, False)
    if hasattr(g_obj, "visible_shadow"):
        g_obj.visible_shadow = True

    g_mat = bpy.data.materials.get("IUAC_LD2_CloudGobo_Mat") or bpy.data.materials.new("IUAC_LD2_CloudGobo_Mat")
    g_mat.use_nodes = True
    gnt = g_mat.node_tree
    gnt.nodes.clear()
    g_out = gnt.nodes.new("ShaderNodeOutputMaterial")
    g_out.location = (420, 0)
    g_mix = gnt.nodes.new("ShaderNodeMixShader")
    g_mix.location = (200, 0)
    g_tr = gnt.nodes.new("ShaderNodeBsdfTransparent")
    g_tr.location = (-60, 100)
    g_df = gnt.nodes.new("ShaderNodeBsdfDiffuse")
    g_df.location = (-60, -60)
    g_df.inputs["Color"].default_value = (0.12, 0.12, 0.12, 1.0)
    g_geo = gnt.nodes.new("ShaderNodeNewGeometry")
    g_geo.location = (-620, 220)
    g_ns = gnt.nodes.new("ShaderNodeTexNoise")
    g_ns.location = (-400, 220)
    g_ns.inputs["Scale"].default_value = 0.0042
    g_ns.inputs["Detail"].default_value = 4.0
    g_ns.inputs["Roughness"].default_value = 0.55
    g_mr = gnt.nodes.new("ShaderNodeMapRange")
    g_mr.clamp = True
    g_mr.location = (-160, 220)
    g_mr.inputs["From Min"].default_value = 0.48
    g_mr.inputs["From Max"].default_value = 0.72
    g_mr.inputs["To Min"].default_value = 0.0
    g_mr.inputs["To Max"].default_value = 0.34
    gnt.links.new(g_geo.outputs["Position"], g_ns.inputs["Vector"])
    gnt.links.new(g_ns.outputs["Fac"], g_mr.inputs["Value"])
    gnt.links.new(g_mr.outputs["Result"], g_mix.inputs["Fac"])
    gnt.links.new(g_tr.outputs["BSDF"], g_mix.inputs[1])
    gnt.links.new(g_df.outputs["BSDF"], g_mix.inputs[2])
    gnt.links.new(g_mix.outputs["Shader"], g_out.inputs["Surface"])
    g_obj.data.materials.append(g_mat)
    col_g.objects.link(g_obj)
    res["cloud_gobo"] = True

    # 5. Volumetría hero local (3 cajas muy ligeras, sin sombras propias)
    _remove_collection_recursive(bpy, "Realismo_Volumetria_Hero")
    col_v = bpy.data.collections.new("Realismo_Volumetria_Hero")
    sc.collection.children.link(col_v)

    v_mat = bpy.data.materials.get("IUAC_LD2_HeroVolume_Mat") or bpy.data.materials.new("IUAC_LD2_HeroVolume_Mat")
    v_mat.use_nodes = True
    vnt = v_mat.node_tree
    vnt.nodes.clear()
    v_out = vnt.nodes.new("ShaderNodeOutputMaterial")
    v_out.location = (260, 0)
    v_sc = vnt.nodes.new("ShaderNodeVolumeScatter")
    v_sc.location = (0, 0)
    v_sc.inputs["Color"].default_value = (0.94, 0.97, 1.0, 1.0)
    v_sc.inputs["Density"].default_value = 0.0022
    v_sc.inputs["Anisotropy"].default_value = 0.82
    vnt.links.new(v_sc.outputs["Volume"], v_out.inputs["Volume"])

    vol_specs = [
        ("IUAC_LD2_Vol_TWR", (-3.0, 30.5, 14.9), (6.5, 6.5, 3.2)),
        ("IUAC_LD2_Vol_APP", (-3.0, 29.8, 9.8), (6.8, 6.8, 3.0)),
        ("IUAC_LD2_Vol_Escalera", (-8.0, 3.5, 4.2), (9.0, 8.0, 7.2)),
    ]
    for vname, center_b, dims in vol_specs:
        sx, sy, sz = dims[0] * 0.5, dims[1] * 0.5, dims[2] * 0.5
        verts = [
            (-sx, -sy, -sz), (sx, -sy, -sz), (sx, sy, -sz), (-sx, sy, -sz),
            (-sx, -sy, sz), (sx, -sy, sz), (sx, sy, sz), (-sx, sy, sz),
        ]
        faces = [
            (0, 1, 2, 3), (4, 5, 6, 7),
            (0, 1, 5, 4), (2, 3, 7, 6),
            (0, 3, 7, 4), (1, 2, 6, 5),
        ]
        vm = bpy.data.meshes.new(vname + "_Mesh")
        vm.from_pydata(verts, [], faces)
        vm.update()
        vm.materials.append(v_mat)
        vo = bpy.data.objects.new(vname, vm)
        vo.matrix_world = mat_b @ Matrix.Translation(Vector(center_b))
        if hasattr(vo, "visible_shadow"):
            vo.visible_shadow = False
        col_v.objects.link(vo)
        res["volumetrics"] += 1

    print(f"[lookdev_v2] Iluminación/Atmósfera: {res}", flush=True)
    return res


# ---------------------------------------------------------------------------
# Pilar 3: Compositor v2 (Fog Glow, Distort, Grano), Cycles Sharpness y DoF
# ---------------------------------------------------------------------------
def upgrade_compositor_and_cycles_v2(bpy: Any) -> dict[str, Any]:
    sc = bpy.context.scene
    res = {
        "filter_width": 1.05,
        "grain_added": False,
        "glare_tuned": False,
        "distort_tuned": False,
        "dof_cams": 0,
    }

    # Sincronizar también en local con benchmark ganador T4 (tile=1024, light_tree=False en ext/pb)
    sc.cycles.use_auto_tile = True
    sc.cycles.tile_size = 1024
    if hasattr(sc.cycles, "pixel_filter_type"):
        sc.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    if hasattr(sc.cycles, "filter_width"):
        sc.cycles.filter_width = 1.05
    sc.cycles.use_animated_seed = True
    if hasattr(sc.cycles, "adaptive_min_samples"):
        sc.cycles.adaptive_min_samples = 16

    # 2. Compositor v2
    sc.use_nodes = True
    nt = sc.node_tree
    if nt is not None:
        # Helper para sockets Compatibles Blender 3.6 (CompositorNodeMixRGB) y 4.5 (ShaderNodeMix)
        def _mix_io(node):
            if node.bl_idname == "ShaderNodeMix":
                return node.inputs[0], node.inputs[6], node.inputs[7], node.outputs[2]
            return node.inputs[0], node.inputs[1], node.inputs[2], node.outputs[0]

        # Limpiar grano previo restaurando el enlace de entrada
        old_gm = nt.nodes.get("IUAC_LD2_GrainMix")
        if old_gm is not None:
            _, og_a, _, og_out = _mix_io(old_gm)
            src_before = og_a.links[0].from_socket if og_a.is_linked else None
            if src_before is not None:
                for lk in list(og_out.links):
                    nt.links.new(src_before, lk.to_socket)
        # Re-check: cleanup IUAC_LD2_ nodes safely
        for n in list(nt.nodes):
            if n.name.startswith("IUAC_LD2_"):
                nt.nodes.remove(n)

        gl = next((n for n in nt.nodes if n.type == "GLARE"), None)
        if gl is not None:
            if hasattr(gl, "glare_type"):
                try:
                    gl.glare_type = "FOG_GLOW"
                except Exception:
                    pass
            _set_comp_param(gl, "threshold", ("Threshold",), 1.45)
            _set_comp_param(gl, "mix", ("Mix",), -0.88)
            _set_comp_param(gl, "size", ("Size",), 8)
            res["glare_tuned"] = True

        ld = next((n for n in nt.nodes if n.type == "LENSDIST"), None)
        if ld is not None:
            _set_comp_param(ld, "use_fit", ("Fit",), True)
            _set_comp_param(ld, "distort", ("Distortion", "Distort"), 0.004)
            _set_comp_param(ld, "dispersion", ("Dispersion",), 0.0005)
            res["distort_tuned"] = True

        # Insertar grano fino de sensor justo antes de IUAC_LD_VigMix o Composite
        comp = next((n for n in nt.nodes if n.type == "COMPOSITE"), None)
        vig = nt.nodes.get("IUAC_LD_VigMix")
        target_node = vig if vig is not None else comp
        if target_node is not None:
            if target_node == vig:
                _, tgt_in, _, _ = _mix_io(vig)
            else:
                tgt_in = target_node.inputs["Image"]
            src_sock = tgt_in.links[0].from_socket if tgt_in.is_linked else None
            if src_sock is not None:
                tex = bpy.data.textures.get("IUAC_LD2_SensorGrainTex")
                if tex is None:
                    tex = bpy.data.textures.new("IUAC_LD2_SensorGrainTex", type="NOISE")
                tx, ty = target_node.location.x, target_node.location.y

                tn = nt.nodes.new("CompositorNodeTexture")
                tn.name = "IUAC_LD2_GrainTexNode"
                tn.texture = tex
                tn.location = (tx - 340, ty - 180)

                gm, g_fac, g_a, g_b, g_out = _mix_node(nt, "RGBA", "LINEAR_LIGHT", (tx - 160, ty), "IUAC_LD2_GrainMix")
                g_fac.default_value = 0.015
                nt.links.new(src_sock, g_a)
                nt.links.new(tn.outputs["Color"], g_b)
                nt.links.new(g_out, tgt_in)
                res["grain_added"] = True

        if comp is not None:
            assert comp.inputs["Image"].is_linked, "ERROR: Composite.Image quedó desconectado!"

    # 3. DoF físico (9 aspas, f/5.0) en cámaras QA perspectiva sin DoF previo
    for o in bpy.data.objects:
        if o.type != "CAMERA" or o.data.type != "PERSP":
            continue
        if "qa" not in o.name.lower() and "cam_" not in o.name.lower():
            continue
        if o.data.dof.use_dof:
            continue
        o.data.dof.use_dof = True
        o.data.dof.aperture_blades = 9
        o.data.dof.aperture_fstop = 5.0
        # Distancia segura según altura/ubicación
        dist = float(o.data.dof.focus_distance)
        if dist < 2.5 or dist > 120.0:
            dist = 18.0 if o.matrix_world.translation.z > 10.0 else 10.0
        o.data.dof.focus_distance = max(3.0, min(120.0, dist))
        res["dof_cams"] += 1

    print(f"[lookdev_v2] Compositor/Cycles/DoF: {res}", flush=True)
    return res


def run_in_blender(blend_path: Path, out_path: Path | None = None, no_save: bool = False) -> int:
    import bpy

    t0 = time.time()
    print(f"[lookdev_v2] Blender {bpy.app.version_string} | Abriendo {blend_path} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    mb_before = blend_path.stat().st_size / 1048576.0

    st_mat = upgrade_materials_v2(bpy)
    st_jit = apply_micro_disorder(bpy)
    st_lit = upgrade_lighting_and_atmosphere_v2(bpy)
    st_cmp = upgrade_compositor_and_cycles_v2(bpy)

    bpy.ops.file.pack_all()
    unpacked = [i.name for i in bpy.data.images if i.source == "FILE" and i.packed_file is None]
    webp = [i.name for i in bpy.data.images if ".webp" in (i.filepath or "").lower() or ".webp" in i.name.lower()]

    if no_save:
        print(f"[lookdev_v2] NO-SAVE OK | unpacked={len(unpacked)} | webp={len(webp)} | {time.time()-t0:.1f}s", flush=True)
        return 0

    dest = out_path if out_path is not None else blend_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="lookdev_v2_", suffix=".blend")
    os.close(fd)
    try:
        bpy.ops.wm.save_as_mainfile(filepath=tmp_name, compress=True)
        part = dest.with_name(f"{dest.name}.part")
        part.unlink(missing_ok=True)
        shutil.copy2(tmp_name, str(part))
        os.replace(str(part), str(dest))
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)

    mb_after = dest.stat().st_size / 1048576.0
    print(
        f"[lookdev_v2] LISTO | {mb_before:.1f} -> {mb_after:.1f} MB | unpacked={len(unpacked)} | "
        f"webp={len(webp)} | {time.time()-t0:.1f}s\n"
        f"  mats={st_mat}\n  jitter={st_jit}\n  light={st_lit}\n  comp={st_cmp}",
        flush=True,
    )
    return 0


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Lookdev Fotorrealista v2 para Planos IUAC.")
    ap.add_argument("--blend", default=str(DEFAULT_LOCAL_BLEND))
    ap.add_argument("--out", default="")
    ap.add_argument("--blender", default=str(DEFAULT_BLENDER))
    ap.add_argument("--in-blender", action="store_true")
    ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--sync-gdrive", action="store_true")
    args = ap.parse_args(argv)

    blend_p = Path(args.blend).resolve()
    out_p = Path(args.out).resolve() if args.out else None

    if args.in_blender:
        return run_in_blender(blend_p, out_p, args.no_save)

    cmd = [
        args.blender, "-b", "--factory-startup",
        "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()),
        "--", "--in-blender", "--blend", str(blend_p),
    ]
    if out_p is not None:
        cmd += ["--out", str(out_p)]
    if args.no_save:
        cmd += ["--no-save"]

    rc = subprocess.call(cmd)
    if rc != 0:
        return rc

    if args.sync_gdrive and not args.no_save:
        src = out_p if out_p is not None else blend_p
        dst = DEFAULT_GDRIVE_BLEND
        if dst.parent.is_dir():
            part = dst.with_name(f"{dst.name}.part")
            part.unlink(missing_ok=True)
            shutil.copy2(str(src), str(part))
            os.replace(str(part), str(dst))
            print(f"[lookdev_v2] Sincronizado atómicamente -> {dst} ({dst.stat().st_size/1048576:.1f} MB)", flush=True)
        else:
            print(f"[lookdev_v2] WARN: no existe carpeta GDrive {dst.parent}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
