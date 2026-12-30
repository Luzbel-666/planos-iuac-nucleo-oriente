#!/usr/bin/env python3
"""
scripts/realismo/mejorar_galpones_intermedios_l10_5.py

L10.5 (Parte 2) — Mejora arquitectonica 3D y recalibracion PBR AgX-safe de los
4 complejos industriales/galpones intermedios visibles en C2 (+0.00 MB VRAM,
0 imagenes nuevas, idempotente con prefijos `IUAC_L105_` y `L105_Galp_`):

  1. Complejo Aerocentro (`INTB_Aero_Oeste`, `FAHD_Cendy`, `Sur`, `Anexo_N1..N3`)
  2. Complejo Central `INTB_SENIATE_*` (`AnexoN`, `AlaNO`, `Nucleo`, `AlaE`)
  3. 6 Galpones `M3_Ctx_Galpon_*` (`Drapcom`, `Cendy_SE`, `FAHD_SE`, `BIMBO_NE`,
     `Inversiones4am_E`, `PDVSA_Gas_NE`; NO toca `Hotel_Ctx_SO_Techo`)
  4. 4 Galpones secundarios `INTB_Drapcom_*`

Compatible con Blender 3.6.23 LTS y 4.5.9 LTS (sin `denoiser="OPTIX"`,
sin `REALIZE_INSTANCES`, sin `use_auto_smooth`, sin rutas `blender.exe` fijas).

Uso:
  python scripts/realismo/mejorar_galpones_intermedios_l10_5.py \\
    --input escenas/trabajo/01_sandboxes/tmp_l10_5_gn_fixed.blend \\
    --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_5_GN_Y_GALPONES.blend \\
    --report-json "04_Trabajo en equipo/00_Integracion_Final/reporte_galpones_l10_5.json" \\
    --preview-dir renders/trabajo/00_realismo_qa/gn_y_galpones_l10_5_precheck_local
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import DEFAULT_PROTECTED_BLENDS, safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin, resolve_font  # noqa: E402
from iuac_core.sector_spec import LOCKED_MATERIALS  # noqa: E402

PREFIX = "IUAC_L105_"
OBJ_PREFIX = "L105_Galp_"
TARGET_COL_NAME = "INT_B_Realismo_BK_PBR"

IMMUTABLE_EXTRA_BLENDS = frozenset({
    "10_MAESTRO_REALISMO_L4.blend",
    "10_MAESTRO_REALISMO_L8_OPT.blend",
    "10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend",
    "10_MAESTRO_REALISMO_L10_DESUR_PLC.blend",
    "10_MAESTRO_REALISMO_L10_3_DESUR_PLC.blend",
    "10_MAESTRO_REALISMO_L10_4_CIUDAD_Y_ARBOLES.blend",
    "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend",
})

FACADE_COLS: tuple[str, ...] = (
    "01_Ext_Ala_Derecha_IUAC",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
)

M3_GALPON_KEYS: tuple[str, ...] = (
    "Drapcom",
    "Cendy_SE",
    "FAHD_SE",
    "BIMBO_NE",
    "Inversiones4am_E",
    "PDVSA_Gas_NE",
)

DRAPCOM_KEYS: tuple[str, ...] = (
    "Anexo_Sur",
    "Galponcito_Central",
    "Galponcito_SE",
    "Galponcito_SW",
)

SENIATE_KEYS: tuple[str, ...] = (
    "AnexoN",
    "AlaNO",
    "Nucleo",
    "AlaE",
)

PROTECTED_MAT_PREFIXES: tuple[str, ...] = ("Mat_ARFF_", "DESUR_")
PROTECTED_MAT_NAMES: frozenset[str] = frozenset({
    *LOCKED_MATERIALS,
    "Ext_Cesped_PBR",
    "Ext_Acera_Concreto_Losas_BAER_1022",
})


# ---------------------------------------------------------------------------
# Snapshots de integridad
# ---------------------------------------------------------------------------
def _facade_fingerprint(bpy: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    for cn in FACADE_COLS:
        col = bpy.data.collections.get(cn)
        if col is None:
            continue
        h = hashlib.md5()
        for o in sorted(col.objects, key=lambda x: x.name):
            if o.type == "MESH" and o.data is not None:
                h.update(f"{o.name}:{len(o.data.vertices)}:{len(o.data.polygons)};".encode("utf-8"))
        out[cn] = h.hexdigest()
    return out


def _mat_sig(mat: Any) -> str:
    if mat is None:
        return "MISSING"
    h = hashlib.md5()
    h.update(f"nodes={int(bool(mat.use_nodes))}".encode("utf-8"))
    if mat.use_nodes and mat.node_tree is not None:
        for nd in sorted(mat.node_tree.nodes, key=lambda x: x.name):
            im = getattr(nd, "image", None)
            h.update(f"|{nd.type}:{nd.name}:{im.name if im else ''}".encode("utf-8"))
    return h.hexdigest()


def _protected_mats_snapshot(bpy: Any) -> dict[str, str]:
    sigs: dict[str, str] = {}
    for mn in sorted(PROTECTED_MAT_NAMES):
        sigs[mn] = _mat_sig(bpy.data.materials.get(mn))
    for m in sorted(bpy.data.materials, key=lambda x: x.name):
        if m.name.startswith(PROTECTED_MAT_PREFIXES):
            sigs[m.name] = _mat_sig(m)
    return sigs


# ---------------------------------------------------------------------------
# Helpers de shader nodes (Blender 3.6 + 4.5 compatible)
# ---------------------------------------------------------------------------
def _get_bsdf(mat: Any) -> Any:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return None
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def _mix_rgba(nt: Any, blend_type: str, loc: tuple[float, float], name: str):
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = blend_type
        n.clamp_factor = True
        n.name = name
        n.location = loc
        return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
    except Exception:
        n = nt.nodes.new("ShaderNodeMixRGB")
        n.blend_type = blend_type
        n.use_clamp = True
        n.name = name
        n.location = loc
        return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]


def _mix_float(nt: Any, loc: tuple[float, float], name: str):
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "FLOAT"
        n.clamp_factor = True
        n.name = name
        n.location = loc
        return n, n.inputs[0], n.inputs[2], n.inputs[3], n.outputs[0]
    except Exception:
        n = nt.nodes.new("ShaderNodeMapRange")
        n.clamp = True
        n.name = name
        n.location = loc
        return n, n.inputs["Value"], n.inputs["To Min"], n.inputs["To Max"], n.outputs["Result"]


def _find_base_mix_rgb(nt: Any) -> Any:
    for nd in nt.nodes:
        if nd.type == "MIX_RGB" and nd.blend_type == "MIX":
            return nd
    return None


def _upstream_non_l105_socket(sock_in: Any, preferred_keys: tuple[Any, ...]) -> Any:
    """Camina hacia atras atravesando nodos IUAC_L105_ hasta hallar el socket original."""
    cur = sock_in
    visited: set[str] = set()
    while cur is not None and cur.is_linked:
        src_sock = cur.links[0].from_socket
        src_node = src_sock.node
        if not src_node.name.startswith(PREFIX):
            return src_sock
        if src_node.name in visited:
            return None
        visited.add(src_node.name)
        next_in = None
        for key in preferred_keys:
            if isinstance(key, int):
                cand = src_node.inputs[key] if key < len(src_node.inputs) else None
            else:
                cand = src_node.inputs.get(key)
            if cand is not None and cand.is_linked:
                next_in = cand
                break
        if next_in is None:
            return None
        cur = next_in
    return None


def _cleanup_l105_nodes(mat: Any) -> None:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return
    nt = mat.node_tree
    if not any(n.name.startswith(PREFIX) for n in nt.nodes):
        return
    bsdf = _get_bsdf(mat)
    if bsdf is not None:
        for tgt_name, keys in (
            ("Base Color", ("Color", 6, "Color1", "A")),
            ("Roughness", (2, "A", "To Min")),
            ("Normal", ("Normal",)),
        ):
            tgt = bsdf.inputs.get(tgt_name)
            if tgt is None or not tgt.is_linked:
                continue
            if tgt.links[0].from_node.name.startswith(PREFIX):
                orig = _upstream_non_l105_socket(tgt, keys)
                if orig is not None:
                    nt.links.new(orig, tgt)
    for nd in list(nt.nodes):
        if nd.name.startswith(PREFIX):
            nt.nodes.remove(nd)


def _set_spec(bsdf: Any, val: float) -> None:
    sp = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if sp is not None and not sp.is_linked:
        sp.default_value = float(val)


def _splice_color_mul(nt: Any, bsdf: Any, fac_val_or_sock: Any, color_or_sock: Any, loc: tuple[float, float], name: str, blend: str = "MULTIPLY") -> None:
    bc = bsdf.inputs["Base Color"]
    _, fac_in, c1_in, c2_in, out_s = _mix_rgba(nt, blend, loc, name)
    if isinstance(fac_val_or_sock, (int, float)):
        fac_in.default_value = float(fac_val_or_sock)
    else:
        nt.links.new(fac_val_or_sock, fac_in)
    if bc.is_linked:
        nt.links.new(bc.links[0].from_socket, c1_in)
    else:
        c1_in.default_value = tuple(bc.default_value)
    if isinstance(color_or_sock, tuple):
        c2_in.default_value = color_or_sock
    else:
        nt.links.new(color_or_sock, c2_in)
    nt.links.new(out_s, bc)


def _chain_bump(nt: Any, bsdf: Any, height_sock: Any, strength: float, distance: float, loc: tuple[float, float], name: str) -> None:
    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.name = name
    bmp.inputs["Strength"].default_value = float(strength)
    bmp.inputs["Distance"].default_value = float(distance)
    bmp.location = loc
    nt.links.new(height_sock, bmp.inputs["Height"])
    n_in = bsdf.inputs["Normal"]
    if n_in.is_linked:
        nt.links.new(n_in.links[0].from_socket, bmp.inputs["Normal"])
    nt.links.new(bmp.outputs["Normal"], n_in)


def _add_world_xy_plus_z_vec(nt: Any, geom_pos_sock: Any, loc: tuple[float, float], tag: str):
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.name = f"{PREFIX}{tag}_Sep"
    sep.location = (loc[0], loc[1])
    add_xy = nt.nodes.new("ShaderNodeMath")
    add_xy.name = f"{PREFIX}{tag}_AddXY"
    add_xy.operation = "ADD"
    add_xy.location = (loc[0] + 160, loc[1] + 60)
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    comb.name = f"{PREFIX}{tag}_Comb"
    comb.location = (loc[0] + 320, loc[1])
    nt.links.new(geom_pos_sock, sep.inputs["Vector"])
    nt.links.new(sep.outputs["X"], add_xy.inputs[0])
    nt.links.new(sep.outputs["Y"], add_xy.inputs[1])
    nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])
    return sep, comb


def _get_or_create_mat(bpy: Any, name: str) -> Any:
    assert name not in PROTECTED_MAT_NAMES and not name.startswith(PROTECTED_MAT_PREFIXES), (
        f"BLOQUEADO: intento tocar material protegido {name}"
    )
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.name = f"{PREFIX}Out"
    out.location = (420, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.name = f"{PREFIX}BSDF"
    bsdf.location = (100, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


# ---------------------------------------------------------------------------
# Parte A: Recalibracion PBR AgX-safe (+0.00 MB VRAM, 0 imagenes nuevas)
# ---------------------------------------------------------------------------
def _upgrade_materials(bpy: Any) -> dict[str, Any]:
    updated: list[str] = []
    created: list[str] = []

    # 1. Mat_INTB_Aerocentro_Blanco -> concreto/estuco calido envejecido + escurridos + base dust + juntas
    m_ab = bpy.data.materials.get("Mat_INTB_Aerocentro_Blanco")
    if m_ab and m_ab.use_nodes:
        _cleanup_l105_nodes(m_ab)
        nt = m_ab.node_tree
        bsdf = _get_bsdf(m_ab)
        mx = _find_base_mix_rgb(nt)
        if mx is not None:
            mx.inputs[0].default_value = 0.58
            mx.inputs[2].default_value = (0.36, 0.34, 0.30, 1.0)
        bx, by = bsdf.location.x, bsdf.location.y
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}AB_Geom"
        geom.location = (bx - 1350, by + 200)

        # Escurridos verticales
        mp_rain = nt.nodes.new("ShaderNodeMapping")
        mp_rain.name = f"{PREFIX}AB_RainMap"
        mp_rain.inputs["Scale"].default_value = (0.45, 0.45, 0.08)
        mp_rain.location = (bx - 1150, by + 320)
        nt.links.new(geom.outputs["Position"], mp_rain.inputs["Vector"])
        ns_rain = nt.nodes.new("ShaderNodeTexNoise")
        ns_rain.name = f"{PREFIX}AB_RainNoise"
        ns_rain.inputs["Scale"].default_value = 1.6
        ns_rain.inputs["Detail"].default_value = 5.0
        ns_rain.location = (bx - 960, by + 320)
        nt.links.new(mp_rain.outputs["Vector"], ns_rain.inputs["Vector"])
        mr_rain = nt.nodes.new("ShaderNodeMapRange")
        mr_rain.name = f"{PREFIX}AB_RainRng"
        mr_rain.clamp = True
        mr_rain.inputs["From Min"].default_value = 0.35
        mr_rain.inputs["From Max"].default_value = 0.75
        mr_rain.inputs["To Min"].default_value = 0.0
        mr_rain.inputs["To Max"].default_value = 0.22
        mr_rain.location = (bx - 760, by + 320)
        nt.links.new(ns_rain.outputs["Fac"], mr_rain.inputs["Value"])
        _splice_color_mul(nt, bsdf, mr_rain.outputs["Result"], (0.68, 0.64, 0.56, 1.0), (bx - 540, by + 280), f"{PREFIX}AB_RainMul")

        # Suciedad en base Z=0.0..1.25 m
        sep, comb = _add_world_xy_plus_z_vec(nt, geom.outputs["Position"], (bx - 1150, by - 220), "AB_W")
        mr_z = nt.nodes.new("ShaderNodeMapRange")
        mr_z.name = f"{PREFIX}AB_BaseZ"
        mr_z.clamp = True
        mr_z.inputs["From Min"].default_value = 0.0
        mr_z.inputs["From Max"].default_value = 1.25
        mr_z.inputs["To Min"].default_value = 1.0
        mr_z.inputs["To Max"].default_value = 0.0
        mr_z.location = (bx - 800, by + 40)
        nt.links.new(sep.outputs["Z"], mr_z.inputs["Value"])
        mul_d = nt.nodes.new("ShaderNodeMath")
        mul_d.name = f"{PREFIX}AB_DustMask"
        mul_d.operation = "MULTIPLY"
        mul_d.use_clamp = True
        mul_d.location = (bx - 620, by + 80)
        nt.links.new(mr_z.outputs["Result"], mul_d.inputs[0])
        nt.links.new(ns_rain.outputs["Fac"], mul_d.inputs[1])
        mr_df = nt.nodes.new("ShaderNodeMapRange")
        mr_df.name = f"{PREFIX}AB_DustFac"
        mr_df.clamp = True
        mr_df.inputs["To Min"].default_value = 0.0
        mr_df.inputs["To Max"].default_value = 0.28
        mr_df.location = (bx - 460, by + 80)
        nt.links.new(mul_d.outputs["Value"], mr_df.inputs["Value"])
        _splice_color_mul(nt, bsdf, mr_df.outputs["Result"], (0.65, 0.58, 0.48, 1.0), (bx - 280, by + 220), f"{PREFIX}AB_BaseMul")

        # Juntas de paneles prefabricados 6.0 x 2.4 m
        brk = nt.nodes.new("ShaderNodeTexBrick")
        brk.name = f"{PREFIX}AB_PanelBrick"
        brk.offset = 0.0
        brk.inputs["Scale"].default_value = 1.0
        brk.inputs["Brick Width"].default_value = 6.0
        brk.inputs["Row Height"].default_value = 2.4
        brk.inputs["Mortar Size"].default_value = 0.016
        brk.inputs["Mortar Smooth"].default_value = 0.2
        brk.location = (bx - 620, by - 260)
        nt.links.new(comb.outputs["Vector"], brk.inputs["Vector"])
        _chain_bump(nt, bsdf, brk.outputs["Fac"], 0.08, 0.015, (bx - 280, by - 260), f"{PREFIX}AB_PanelBump")
        updated.append(m_ab.name)

    # 2. Mat_INTB_Aerocentro_Cladding_Azul -> azul acero/pizarra industrial acanalado
    m_ac = bpy.data.materials.get("Mat_INTB_Aerocentro_Cladding_Azul")
    if m_ac and m_ac.use_nodes:
        _cleanup_l105_nodes(m_ac)
        nt = m_ac.node_tree
        bsdf = _get_bsdf(m_ac)
        mx = _find_base_mix_rgb(nt)
        if mx is not None:
            mx.inputs[0].default_value = 0.72
            mx.inputs[2].default_value = (0.11, 0.17, 0.24, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.55
        bx, by = bsdf.location.x, bsdf.location.y
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}AC_Geom"
        geom.location = (bx - 1250, by + 120)
        _, comb = _add_world_xy_plus_z_vec(nt, geom.outputs["Position"], (bx - 1080, by - 220), "AC_W")

        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.name = f"{PREFIX}AC_Wave"
        wv.wave_type = "BANDS"
        wv.bands_direction = "X"
        wv.inputs["Scale"].default_value = 2.2
        wv.inputs["Distortion"].default_value = 0.0
        wv.location = (bx - 640, by - 260)
        nt.links.new(comb.outputs["Vector"], wv.inputs["Vector"])
        _chain_bump(nt, bsdf, wv.outputs["Fac"], 0.22, 0.025, (bx - 300, by - 260), f"{PREFIX}AC_WaveBump")

        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.name = f"{PREFIX}AC_AO"
        ao.samples = 8
        ao.inputs["Distance"].default_value = 1.4
        ao.location = (bx - 660, by + 260)
        _splice_color_mul(nt, bsdf, 0.28, ao.outputs["Color"], (bx - 420, by + 260), f"{PREFIX}AC_AOMul")

        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.name = f"{PREFIX}AC_Noise"
        ns.inputs["Scale"].default_value = 0.08
        ns.inputs["Detail"].default_value = 5.0
        ns.location = (bx - 920, by + 60)
        nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])

        mr_v = nt.nodes.new("ShaderNodeMapRange")
        mr_v.name = f"{PREFIX}AC_WashRng"
        mr_v.clamp = True
        mr_v.inputs["To Min"].default_value = 0.88
        mr_v.inputs["To Max"].default_value = 1.05
        mr_v.location = (bx - 660, by + 80)
        nt.links.new(ns.outputs["Fac"], mr_v.inputs["Value"])
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.name = f"{PREFIX}AC_WashHSV"
        hsv.location = (bx - 220, by + 220)
        nt.links.new(mr_v.outputs["Result"], hsv.inputs["Value"])
        bc = bsdf.inputs["Base Color"]
        if bc.is_linked:
            nt.links.new(bc.links[0].from_socket, hsv.inputs["Color"])
        else:
            hsv.inputs["Color"].default_value = tuple(bc.default_value)
        nt.links.new(hsv.outputs["Color"], bc)

        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.name = f"{PREFIX}AC_RoughRng"
        mr_r.clamp = True
        mr_r.inputs["To Min"].default_value = 0.30
        mr_r.inputs["To Max"].default_value = 0.56
        mr_r.location = (bx - 520, by - 60)
        nt.links.new(ns.outputs["Fac"], mr_r.inputs["Value"])
        rg = bsdf.inputs["Roughness"]
        _, rf, r1, r2, rout = _mix_float(nt, (bx - 260, by - 60), f"{PREFIX}AC_RoughMix")
        rf.default_value = 0.65
        if rg.is_linked:
            nt.links.new(rg.links[0].from_socket, r1)
        else:
            r1.default_value = rg.default_value
        nt.links.new(mr_r.outputs["Result"], r2)
        nt.links.new(rout, rg)
        updated.append(m_ac.name)

    # 3. Mat_INTB_Aerocentro_Techo_2K -> aluzinc envejecido con variacion por nave + oxido + acanalado
    m_at = bpy.data.materials.get("Mat_INTB_Aerocentro_Techo_2K")
    if m_at and m_at.use_nodes:
        _cleanup_l105_nodes(m_at)
        nt = m_at.node_tree
        bsdf = _get_bsdf(m_at)
        mx = _find_base_mix_rgb(nt)
        if mx is not None:
            mx.inputs[0].default_value = 0.65
            mx.inputs[2].default_value = (0.22, 0.235, 0.25, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.58
        bx, by = bsdf.location.x, bsdf.location.y
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}AT_Geom"
        geom.location = (bx - 1350, by + 160)
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        oi.name = f"{PREFIX}AT_OI"
        oi.location = (bx - 1080, by + 360)

        mr_oi = nt.nodes.new("ShaderNodeMapRange")
        mr_oi.name = f"{PREFIX}AT_OIV"
        mr_oi.clamp = True
        mr_oi.inputs["To Min"].default_value = 0.84
        mr_oi.inputs["To Max"].default_value = 1.12
        mr_oi.location = (bx - 840, by + 360)
        nt.links.new(oi.outputs["Random"], mr_oi.inputs["Value"])
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.name = f"{PREFIX}AT_OIHSV"
        hsv.location = (bx - 560, by + 280)
        nt.links.new(mr_oi.outputs["Result"], hsv.inputs["Value"])
        bc = bsdf.inputs["Base Color"]
        if bc.is_linked:
            nt.links.new(bc.links[0].from_socket, hsv.inputs["Color"])
        else:
            hsv.inputs["Color"].default_value = tuple(bc.default_value)
        nt.links.new(hsv.outputs["Color"], bc)

        ns1 = nt.nodes.new("ShaderNodeTexNoise")
        ns1.name = f"{PREFIX}AT_RustN1"
        ns1.inputs["Scale"].default_value = 0.06
        ns1.inputs["Detail"].default_value = 6.0
        ns1.location = (bx - 1100, by + 120)
        nt.links.new(geom.outputs["Position"], ns1.inputs["Vector"])
        ns2 = nt.nodes.new("ShaderNodeTexNoise")
        ns2.name = f"{PREFIX}AT_RustN2"
        ns2.inputs["Scale"].default_value = 0.35
        ns2.inputs["Detail"].default_value = 5.0
        ns2.location = (bx - 1100, by - 40)
        nt.links.new(geom.outputs["Position"], ns2.inputs["Vector"])
        mul_r = nt.nodes.new("ShaderNodeMath")
        mul_r.name = f"{PREFIX}AT_RustMul"
        mul_r.operation = "MULTIPLY"
        mul_r.location = (bx - 860, by + 60)
        nt.links.new(ns1.outputs["Fac"], mul_r.inputs[0])
        nt.links.new(ns2.outputs["Fac"], mul_r.inputs[1])
        mr_rf = nt.nodes.new("ShaderNodeMapRange")
        mr_rf.name = f"{PREFIX}AT_RustFac"
        mr_rf.clamp = True
        mr_rf.inputs["From Min"].default_value = 0.22
        mr_rf.inputs["From Max"].default_value = 0.55
        mr_rf.inputs["To Min"].default_value = 0.0
        mr_rf.inputs["To Max"].default_value = 0.24
        mr_rf.location = (bx - 660, by + 60)
        nt.links.new(mul_r.outputs["Value"], mr_rf.inputs["Value"])
        _splice_color_mul(nt, bsdf, mr_rf.outputs["Result"], (0.22, 0.14, 0.08, 1.0), (bx - 280, by + 260), f"{PREFIX}AT_RustMix", blend="MIX")

        mr_rg = nt.nodes.new("ShaderNodeMapRange")
        mr_rg.name = f"{PREFIX}AT_RoughRng"
        mr_rg.clamp = True
        mr_rg.inputs["To Min"].default_value = 0.34
        mr_rg.inputs["To Max"].default_value = 0.72
        mr_rg.location = (bx - 560, by - 60)
        nt.links.new(ns1.outputs["Fac"], mr_rg.inputs["Value"])
        rg = bsdf.inputs["Roughness"]
        _, rf, r1, r2, rout = _mix_float(nt, (bx - 280, by - 60), f"{PREFIX}AT_RoughMix")
        rf.default_value = 0.70
        if rg.is_linked:
            nt.links.new(rg.links[0].from_socket, r1)
        else:
            r1.default_value = rg.default_value
        nt.links.new(mr_rg.outputs["Result"], r2)
        nt.links.new(rout, rg)

        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.name = f"{PREFIX}AT_Wave"
        wv.wave_type = "BANDS"
        wv.bands_direction = "X"
        wv.inputs["Scale"].default_value = 2.4
        wv.inputs["Distortion"].default_value = 0.0
        wv.location = (bx - 640, by - 260)
        nt.links.new(geom.outputs["Position"], wv.inputs["Vector"])
        _chain_bump(nt, bsdf, wv.outputs["Fac"], 0.24, 0.02, (bx - 280, by - 260), f"{PREFIX}AT_WaveBump")
        updated.append(m_at.name)

    # 4. Mat_INTB_Galpon_Muro_Concreto_2K -> paleta industrial venezolana por edificio + juntas prefabricadas
    m_gm = bpy.data.materials.get("Mat_INTB_Galpon_Muro_Concreto_2K")
    if m_gm and m_gm.use_nodes:
        _cleanup_l105_nodes(m_gm)
        nt = m_gm.node_tree
        bsdf = _get_bsdf(m_gm)
        mx = _find_base_mix_rgb(nt)
        if mx is not None:
            mx.inputs[0].default_value = 0.55
            mx.inputs[2].default_value = (0.30, 0.285, 0.255, 1.0)
        bx, by = bsdf.location.x, bsdf.location.y
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        oi.name = f"{PREFIX}GM_OI"
        oi.location = (bx - 960, by + 320)
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.name = f"{PREFIX}GM_Ramp"
        ramp.location = (bx - 720, by + 320)
        els = ramp.color_ramp.elements
        els[0].position = 0.0
        els[0].color = (0.36, 0.32, 0.26, 1.0)   # arena calida
        els[1].position = 1.0
        els[1].color = (0.24, 0.27, 0.30, 1.0)   # pizarra fria
        e1 = els.new(0.25)
        e1.color = (0.26, 0.26, 0.25, 1.0)       # cemento gris
        e2 = els.new(0.50)
        e2.color = (0.34, 0.26, 0.17, 1.0)       # ocre industrial
        e3 = els.new(0.75)
        e3.color = (0.32, 0.21, 0.16, 1.0)       # terracota apagada
        nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])
        _splice_color_mul(nt, bsdf, 0.45, ramp.outputs["Color"], (bx - 300, by + 280), f"{PREFIX}GM_ToneMix", blend="MIX")

        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}GM_Geom"
        geom.location = (bx - 1180, by - 260)
        _, comb = _add_world_xy_plus_z_vec(nt, geom.outputs["Position"], (bx - 1000, by - 260), "GM_W")
        brk = nt.nodes.new("ShaderNodeTexBrick")
        brk.name = f"{PREFIX}GM_Brick"
        brk.offset = 0.0
        brk.inputs["Scale"].default_value = 1.0
        brk.inputs["Brick Width"].default_value = 4.0
        brk.inputs["Row Height"].default_value = 2.5
        brk.inputs["Mortar Size"].default_value = 0.018
        brk.inputs["Mortar Smooth"].default_value = 0.2
        brk.location = (bx - 560, by - 260)
        nt.links.new(comb.outputs["Vector"], brk.inputs["Vector"])
        _chain_bump(nt, bsdf, brk.outputs["Fac"], 0.09, 0.015, (bx - 280, by - 260), f"{PREFIX}GM_Bump")
        updated.append(m_gm.name)

    # 5. Mat_INTB_Galpon_Techo_Corrugado_2K -> 4 tonos de techo industrial + Wave acanalado
    m_gt = bpy.data.materials.get("Mat_INTB_Galpon_Techo_Corrugado_2K")
    if m_gt and m_gt.use_nodes:
        _cleanup_l105_nodes(m_gt)
        nt = m_gt.node_tree
        bsdf = _get_bsdf(m_gt)
        mx = _find_base_mix_rgb(nt)
        if mx is not None:
            mx.inputs[0].default_value = 0.60
            mx.inputs[2].default_value = (0.18, 0.19, 0.20, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.55
        bx, by = bsdf.location.x, bsdf.location.y
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        oi.name = f"{PREFIX}GT_OI"
        oi.location = (bx - 960, by + 320)
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.name = f"{PREFIX}GT_Ramp"
        ramp.location = (bx - 720, by + 320)
        els = ramp.color_ramp.elements
        els[0].position = 0.0
        els[0].color = (0.21, 0.22, 0.23, 1.0)   # galvanizado gris
        els[1].position = 1.0
        els[1].color = (0.22, 0.08, 0.05, 1.0)   # oxido terracota
        e1 = els.new(0.33)
        e1.color = (0.22, 0.14, 0.09, 1.0)       # zinc oxidado
        e2 = els.new(0.66)
        e2.color = (0.09, 0.14, 0.12, 1.0)       # acerolit verde-pizarra
        nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])
        _splice_color_mul(nt, bsdf, 0.55, ramp.outputs["Color"], (bx - 280, by + 280), f"{PREFIX}GT_ToneMix", blend="MIX")

        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}GT_Geom"
        geom.location = (bx - 960, by - 260)
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.name = f"{PREFIX}GT_Wave"
        wv.wave_type = "BANDS"
        wv.bands_direction = "X"
        wv.inputs["Scale"].default_value = 2.4
        wv.inputs["Distortion"].default_value = 0.0
        wv.location = (bx - 620, by - 260)
        nt.links.new(geom.outputs["Position"], wv.inputs["Vector"])
        _chain_bump(nt, bsdf, wv.outputs["Fac"], 0.25, 0.02, (bx - 280, by - 260), f"{PREFIX}GT_WaveBump")
        updated.append(m_gt.name)

    # 6. Materiales auxiliares L105 (0 imagenes nuevas)
    # 6a. Mat_L105_Metal_Flashing_Oscuro
    m_fl = _get_or_create_mat(bpy, "Mat_L105_Metal_Flashing_Oscuro")
    nt = m_fl.node_tree
    bsdf = _get_bsdf(m_fl)
    bsdf.inputs["Metallic"].default_value = 0.72
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-780, 120)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 1.8
    ns.inputs["Detail"].default_value = 5.0
    ns.location = (-560, -60)
    nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["To Min"].default_value = 0.38
    mr.inputs["To Max"].default_value = 0.58
    mr.location = (-340, -60)
    nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.6
    ao.location = (-560, 220)
    _, af, a1, a2, aout = _mix_rgba(nt, "MULTIPLY", (-240, 220), f"{PREFIX}FL_AOMul")
    af.default_value = 0.30
    a1.default_value = (0.065, 0.072, 0.082, 1.0)
    nt.links.new(ao.outputs["Color"], a2)
    nt.links.new(aout, bsdf.inputs["Base Color"])
    bv = nt.nodes.new("ShaderNodeBevel")
    bv.samples = 4
    bv.inputs["Radius"].default_value = 0.015
    bv.location = (-240, -240)
    nt.links.new(bv.outputs["Normal"], bsdf.inputs["Normal"])
    created.append(m_fl.name)

    # 6b. Mat_L105_Techo_Elastomerico_Gris
    m_el = _get_or_create_mat(bpy, "Mat_L105_Techo_Elastomerico_Gris")
    nt = m_el.node_tree
    bsdf = _get_bsdf(m_el)
    bsdf.inputs["Metallic"].default_value = 0.0
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-960, 80)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 0.14
    ns.inputs["Detail"].default_value = 6.0
    ns.inputs["Roughness"].default_value = 0.68
    ns.location = (-700, 200)
    nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-460, 240)
    ramp.color_ramp.elements[0].color = (0.10, 0.105, 0.11, 1.0)
    ramp.color_ramp.elements[1].color = (0.21, 0.215, 0.22, 1.0)
    nt.links.new(ns.outputs["Fac"], ramp.inputs["Fac"])
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 1.0
    ao.location = (-460, 40)
    _, af, a1, a2, aout = _mix_rgba(nt, "MULTIPLY", (-200, 200), f"{PREFIX}EL_AOMul")
    af.default_value = 0.35
    nt.links.new(ramp.outputs["Color"], a1)
    nt.links.new(ao.outputs["Color"], a2)
    nt.links.new(aout, bsdf.inputs["Base Color"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["To Min"].default_value = 0.65
    mr.inputs["To Max"].default_value = 0.90
    mr.location = (-260, -80)
    nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    brk = nt.nodes.new("ShaderNodeTexBrick")
    brk.offset = 0.0
    brk.inputs["Scale"].default_value = 1.0
    brk.inputs["Brick Width"].default_value = 8.0
    brk.inputs["Row Height"].default_value = 1.0
    brk.inputs["Mortar Size"].default_value = 0.015
    brk.inputs["Mortar Smooth"].default_value = 0.3
    brk.location = (-560, -280)
    nt.links.new(geom.outputs["Position"], brk.inputs["Vector"])
    _chain_bump(nt, bsdf, brk.outputs["Fac"], 0.12, 0.01, (-220, -280), f"{PREFIX}EL_Bump")
    created.append(m_el.name)

    # 6c. Mat_L105_Tragaluz_Policarbonato
    m_tr = _get_or_create_mat(bpy, "Mat_L105_Tragaluz_Policarbonato")
    nt = m_tr.node_tree
    bsdf = _get_bsdf(m_tr)
    bsdf.inputs["Base Color"].default_value = (0.42, 0.48, 0.50, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.22
    tr_s = bsdf.inputs.get("Transmission Weight") or bsdf.inputs.get("Transmission")
    if tr_s is not None:
        tr_s.default_value = 0.25
    _set_spec(bsdf, 0.65)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-680, -220)
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "X"
    wv.inputs["Scale"].default_value = 6.0
    wv.location = (-460, -220)
    nt.links.new(geom.outputs["Position"], wv.inputs["Vector"])
    _chain_bump(nt, bsdf, wv.outputs["Fac"], 0.08, 0.01, (-220, -220), f"{PREFIX}TR_Bump")
    created.append(m_tr.name)

    # 6d. Mat_L105_SENIATE_Fachada_Arena (reutiliza Concrete034 existente -> 0 imgs nuevas)
    m_sa = _get_or_create_mat(bpy, "Mat_L105_SENIATE_Fachada_Arena")
    nt = m_sa.node_tree
    bsdf = _get_bsdf(m_sa)
    bsdf.inputs["Metallic"].default_value = 0.0
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1380, 100)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.20, 0.20, 0.20)
    mp.location = (-1180, 100)
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

    im_col = bpy.data.images.get("Concrete034_2K-JPG_Color.jpg")
    im_rgh = bpy.data.images.get("Concrete034_2K-JPG_Roughness.jpg")
    im_nor = bpy.data.images.get("Concrete034_2K-JPG_NormalGL.jpg")

    if im_col is not None:
        t_c = nt.nodes.new("ShaderNodeTexImage")
        t_c.image = im_col
        t_c.projection = "BOX"
        t_c.projection_blend = 0.2
        t_c.location = (-940, 320)
        nt.links.new(mp.outputs["Vector"], t_c.inputs["Vector"])
        _, f0, c1, c2, o0 = _mix_rgba(nt, "MIX", (-660, 300), f"{PREFIX}SA_Tint")
        f0.default_value = 0.55
        nt.links.new(t_c.outputs["Color"], c1)
        c2.default_value = (0.33, 0.29, 0.23, 1.0)
        nt.links.new(o0, bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (0.33, 0.29, 0.23, 1.0)

    if im_rgh is not None:
        t_r = nt.nodes.new("ShaderNodeTexImage")
        t_r.image = im_rgh
        t_r.projection = "BOX"
        t_r.projection_blend = 0.2
        t_r.location = (-940, -20)
        nt.links.new(mp.outputs["Vector"], t_r.inputs["Vector"])
        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.clamp = True
        mr_r.inputs["To Min"].default_value = 0.62
        mr_r.inputs["To Max"].default_value = 0.88
        mr_r.location = (-660, -20)
        nt.links.new(t_r.outputs["Color"], mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.78

    if im_nor is not None:
        t_n = nt.nodes.new("ShaderNodeTexImage")
        t_n.image = im_nor
        t_n.projection = "BOX"
        t_n.projection_blend = 0.2
        t_n.location = (-940, -340)
        nt.links.new(mp.outputs["Vector"], t_n.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 0.55
        nm.location = (-660, -340)
        nt.links.new(t_n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    # Escurridos verticales + AO + base dust Z=0..1.1 m
    mp_rn = nt.nodes.new("ShaderNodeMapping")
    mp_rn.inputs["Scale"].default_value = (0.45, 0.45, 0.09)
    mp_rn.location = (-1180, 440)
    nt.links.new(geom.outputs["Position"], mp_rn.inputs["Vector"])
    ns_rn = nt.nodes.new("ShaderNodeTexNoise")
    ns_rn.inputs["Scale"].default_value = 1.8
    ns_rn.inputs["Detail"].default_value = 5.0
    ns_rn.location = (-960, 480)
    nt.links.new(mp_rn.outputs["Vector"], ns_rn.inputs["Vector"])
    ao_sa = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao_sa.samples = 8
    ao_sa.inputs["Distance"].default_value = 1.1
    ao_sa.location = (-660, 480)
    _splice_color_mul(nt, bsdf, 0.28, ao_sa.outputs["Color"], (-440, 320), f"{PREFIX}SA_AOMul")
    sep_sa, comb_sa = _add_world_xy_plus_z_vec(nt, geom.outputs["Position"], (-1180, -600), "SA_W")
    mr_saz = nt.nodes.new("ShaderNodeMapRange")
    mr_saz.clamp = True
    mr_saz.inputs["From Min"].default_value = 0.0
    mr_saz.inputs["From Max"].default_value = 1.1
    mr_saz.inputs["To Min"].default_value = 0.30
    mr_saz.inputs["To Max"].default_value = 0.0
    mr_saz.location = (-660, 140)
    nt.links.new(sep_sa.outputs["Z"], mr_saz.inputs["Value"])
    mul_saz = nt.nodes.new("ShaderNodeMath")
    mul_saz.operation = "MULTIPLY"
    mul_saz.use_clamp = True
    mul_saz.location = (-440, 140)
    nt.links.new(mr_saz.outputs["Result"], mul_saz.inputs[0])
    nt.links.new(ns_rn.outputs["Fac"], mul_saz.inputs[1])
    _splice_color_mul(nt, bsdf, mul_saz.outputs["Value"], (0.60, 0.52, 0.42, 1.0), (-220, 260), f"{PREFIX}SA_DustMul")
    brk_sa = nt.nodes.new("ShaderNodeTexBrick")
    brk_sa.offset = 0.0
    brk_sa.inputs["Scale"].default_value = 1.0
    brk_sa.inputs["Brick Width"].default_value = 6.0
    brk_sa.inputs["Row Height"].default_value = 1.5
    brk_sa.inputs["Mortar Size"].default_value = 0.015
    brk_sa.inputs["Mortar Smooth"].default_value = 0.2
    brk_sa.location = (-660, -560)
    nt.links.new(comb_sa.outputs["Vector"], brk_sa.inputs["Vector"])
    _chain_bump(nt, bsdf, brk_sa.outputs["Fac"], 0.10, 0.015, (-240, -340), f"{PREFIX}SA_Bump")
    created.append(m_sa.name)

    # 6e. Mat_L105_SENIATE_Trim_Grafito
    m_sg = _get_or_create_mat(bpy, "Mat_L105_SENIATE_Trim_Grafito")
    nt = m_sg.node_tree
    bsdf = _get_bsdf(m_sg)
    bsdf.inputs["Metallic"].default_value = 0.25
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-780, 120)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 1.4
    ns.inputs["Detail"].default_value = 4.0
    ns.location = (-560, -60)
    nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["To Min"].default_value = 0.48
    mr.inputs["To Max"].default_value = 0.66
    mr.location = (-340, -60)
    nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.8
    ao.location = (-560, 220)
    _, af, a1, a2, aout = _mix_rgba(nt, "MULTIPLY", (-240, 220), f"{PREFIX}SG_AOMul")
    af.default_value = 0.28
    a1.default_value = (0.11, 0.13, 0.16, 1.0)
    nt.links.new(ao.outputs["Color"], a2)
    nt.links.new(aout, bsdf.inputs["Base Color"])
    bv = nt.nodes.new("ShaderNodeBevel")
    bv.samples = 4
    bv.inputs["Radius"].default_value = 0.015
    bv.location = (-240, -240)
    nt.links.new(bv.outputs["Normal"], bsdf.inputs["Normal"])
    created.append(m_sg.name)

    # 6f. Mat_L105_HVAC_Carcasa_Industrial & Mat_L105_Rejilla_Oscura
    m_hv = _get_or_create_mat(bpy, "Mat_L105_HVAC_Carcasa_Industrial")
    nt = m_hv.node_tree
    bsdf = _get_bsdf(m_hv)
    bsdf.inputs["Base Color"].default_value = (0.26, 0.27, 0.26, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.45
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-680, -60)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 2.0
    ns.location = (-460, -60)
    nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["To Min"].default_value = 0.45
    mr.inputs["To Max"].default_value = 0.68
    mr.location = (-260, -60)
    nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    created.append(m_hv.name)

    m_rj = _get_or_create_mat(bpy, "Mat_L105_Rejilla_Oscura")
    bsdf = _get_bsdf(m_rj)
    bsdf.inputs["Base Color"].default_value = (0.04, 0.045, 0.05, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.60
    bsdf.inputs["Roughness"].default_value = 0.50
    created.append(m_rj.name)

    return {"updated": updated, "created": created}


# ---------------------------------------------------------------------------
# Helpers BMesh
# ---------------------------------------------------------------------------
def _world_bbox(obj: Any) -> tuple[float, float, float, float, float, float]:
    from mathutils import Vector

    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def _bm_add_box(bm: Any, bmesh: Any, cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, mat_idx: int, matrix: Any | None = None) -> None:
    from mathutils import Matrix

    xf = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
    if matrix is not None:
        xf = matrix @ xf
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=xf)
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx
            f.smooth = False


def _bm_add_cyl(bm: Any, bmesh: Any, cx: float, cy: float, cz: float, radius: float, height: float, mat_idx: int, segs: int = 12, matrix: Any | None = None) -> None:
    from mathutils import Matrix

    xf = Matrix.Translation((cx, cy, cz))
    if matrix is not None:
        xf = matrix @ xf
    ret = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius, radius2=radius, depth=height, matrix=xf,
    )
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx
            f.smooth = abs(f.normal.z) < 0.7


def _bm_add_hvac(bm: Any, bmesh: Any, cx: float, cy: float, z_base: float, sx: float, sy: float, sz: float, m_body: int, m_grille: int, matrix: Any | None = None) -> None:
    _bm_add_box(bm, bmesh, cx, cy, z_base + sz * 0.5, sx, sy, sz, m_body, matrix=matrix)
    # Rejilla superior + marco ventilador
    _bm_add_box(bm, bmesh, cx, cy, z_base + sz + 0.04, sx * 0.72, sy * 0.72, 0.08, m_grille, matrix=matrix)
    # Rejilla lateral
    _bm_add_box(bm, bmesh, cx, cy + sy * 0.51, z_base + sz * 0.52, sx * 0.65, 0.06, sz * 0.52, m_grille, matrix=matrix)


def _bm_finalize_obj(bpy: Any, bmesh: Any, name: str, bm: Any, mats: list[Any], col: Any) -> Any:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def _assign_top_and_side_slots(obj: Any, mat_side: Any, mat_top: Any) -> None:
    me = obj.data
    me.materials.clear()
    me.materials.append(mat_side)
    me.materials.append(mat_top)
    rot_m = obj.matrix_world.to_3x3()
    for p in me.polygons:
        wn = (rot_m @ p.normal).normalized()
        p.material_index = 1 if wn.z > 0.7 else 0
    me.update()


def _cleanup_prev_l105_objects(bpy: Any) -> int:
    removed = 0
    for o in list(bpy.data.objects):
        if o.name.startswith(OBJ_PREFIX):
            bpy.data.objects.remove(o, do_unlink=True)
            removed += 1
    for me in list(bpy.data.meshes):
        if me.name.startswith(OBJ_PREFIX) and me.users == 0:
            bpy.data.meshes.remove(me)
    return removed


# ---------------------------------------------------------------------------
# Parte B: Geometria 3D en los 4 complejos
# ---------------------------------------------------------------------------
def _build_aerocentro_details(bpy: Any, bmesh: Any, col: Any) -> dict[str, int]:
    from mathutils import Matrix

    m_fl = bpy.data.materials["Mat_L105_Metal_Flashing_Oscuro"]
    m_tr = bpy.data.materials["Mat_L105_Tragaluz_Policarbonato"]
    m_el = bpy.data.materials["Mat_L105_Techo_Elastomerico_Gris"]
    m_bl = bpy.data.materials["Mat_INTB_Aerocentro_Blanco"]
    m_hv = bpy.data.materials["Mat_L105_HVAC_Carcasa_Industrial"]
    m_rj = bpy.data.materials["Mat_L105_Rejilla_Oscura"]
    m_po = bpy.data.materials["Mat_INTB_Galpon_Porton_Metal_2K"]
    m_vi = bpy.data.materials["Mat_INTB_Aerocentro_Vidrio"]

    bm = bmesh.new()
    # slots: 0=flashing, 1=tragaluz
    mats = [m_fl, m_tr]
    naves_count = 0
    gutters_count = 0
    copings_count = 0
    canopies_count = 0

    for wing in ("INTB_Aero_Oeste", "INTB_Aero_FAHD_Cendy", "INTB_Aero_Sur"):
        naves = sorted(
            [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(f"{wing}_Nave_")],
            key=lambda o: _world_bbox(o)[0],
        )
        prev_nave = None
        for nv in naves:
            x0, x1, y0, y1, z0, z1 = _world_bbox(nv)
            cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            span_x, span_y, dz = x1 - x0, y1 - y0, max(0.05, z1 - z0)
            hw = 0.5 * span_x
            # Cumbrera metalica oscura
            _bm_add_box(bm, bmesh, cx, cy, z1 + 0.04, 0.55, span_y, 0.12, 0)
            # 4 tragaluces translucidos (2 por faldon, inclinados con pendiente exacta)
            ang = math.atan2(dz, hw)
            sky_len = min(16.0, 0.30 * span_y)
            for sgn in (-1.0, 1.0):
                px = cx + sgn * 0.28 * span_x
                # Fraccion de bajada desde cumbrera hasta borde
                frac = abs(px - cx) / max(1e-4, hw)
                pz = z1 - dz * frac
                rot = Matrix.Rotation(sgn * ang, 4, "Y")
                for y_frac in (-0.23, 0.23):
                    py = cy + y_frac * span_y
                    xf = Matrix.Translation((px, py, pz + 0.045)) @ rot
                    _bm_add_box(bm, bmesh, 0.0, 0.0, 0.0, 1.35, sky_len, 0.05, 1, matrix=xf)
            if prev_nave is not None:
                px0, px1, py0, py1, pz0, _ = _world_bbox(prev_nave)
                gx = 0.5 * (px1 + x0)
                gy = 0.5 * (min(py0, y0) + max(py1, y1))
                _bm_add_box(bm, bmesh, gx, gy, min(pz0, z0) + 0.04, 0.45, span_y, 0.14, 0)
                gutters_count += 1
            prev_nave = nv
            naves_count += 1

        # Albardillas sobre PretilCont_* y Pretil_*
        for o in sorted(bpy.data.objects, key=lambda x: x.name):
            if o.type == "MESH" and (o.name.startswith(f"{wing}_PretilCont_") or o.name.startswith(f"{wing}_Pretil_")):
                x0, x1, y0, y1, _z0, z1 = _world_bbox(o)
                _bm_add_box(bm, bmesh, 0.5 * (x0 + x1), 0.5 * (y0 + y1), z1 + 0.05, (x1 - x0) + 0.16, (y1 - y0) + 0.16, 0.10, 0)
                copings_count += 1

        # Franja metalica separadora entre muro inf y cladding azul sup (Z=4.62..4.82)
        clad = bpy.data.objects.get(f"{wing}_Cladding_Sup")
        if clad is not None:
            x0, x1, y0, y1, _, _ = _world_bbox(clad)
            _bm_add_box(bm, bmesh, 0.5 * (x0 + x1), 0.5 * (y0 + y1), 4.72, (x1 - x0) + 0.10, (y1 - y0) + 0.14, 0.20, 0)
        flank = bpy.data.objects.get(f"{wing}_FlancoO_Sup")
        if flank is not None:
            x0, x1, y0, y1, _, _ = _world_bbox(flank)
            _bm_add_box(bm, bmesh, 0.5 * (x0 + x1), 0.5 * (y0 + y1), 4.72, (x1 - x0) + 0.14, (y1 - y0) + 0.10, 0.20, 0)

        # Aleros sobre portones (Z=4.08..4.28, proyeccion 1.4 m hacia afuera del cuerpo)
        body_ref = bpy.data.objects.get(f"{wing}_Cuerpo") or bpy.data.objects.get("M3_Ctx_Galpon_Hotel_Ctx_SO")
        b_cy = 0.5 * (_world_bbox(body_ref)[2] + _world_bbox(body_ref)[3]) if body_ref else 0.0
        for o in sorted(bpy.data.objects, key=lambda x: x.name):
            if o.type == "MESH" and o.name.startswith(f"{wing}_Porton_"):
                x0, x1, y0, y1, _, _ = _world_bbox(o)
                pcy = 0.5 * (y0 + y1)
                sgn_y = 1.0 if pcy >= b_cy else -1.0
                _bm_add_box(bm, bmesh, 0.5 * (x0 + x1), pcy + sgn_y * 0.72, 4.18, (x1 - x0) + 0.80, 1.40, 0.20, 0)
                canopies_count += 1

    _bm_finalize_obj(bpy, bmesh, f"{OBJ_PREFIX}Aerocentro_Detalles", bm, mats, col)

    # Anexos N1..N3
    bm_an = bmesh.new()
    # slots: 0=flashing, 1=porton, 2=vidrio, 3=hvac, 4=rejilla
    mats_an = [m_fl, m_po, m_vi, m_hv, m_rj]
    anexos_count = 0
    for nm in ("INTB_Aero_Anexo_N1", "INTB_Aero_Anexo_N2", "INTB_Aero_Anexo_N3"):
        ao = bpy.data.objects.get(nm)
        if ao is None:
            continue
        _assign_top_and_side_slots(ao, m_bl, m_el)
        x0, x1, y0, y1, z0, z1 = _world_bbox(ao)
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        sx, sy = x1 - x0, y1 - y0
        # Zocalo oscuro (0.65 m)
        _bm_add_box(bm_an, bmesh, cx, cy, z0 + 0.325, sx + 0.08, sy + 0.08, 0.65, 0)
        # Pretil perimetral (+0.55 m) con albardilla oscura
        pt = 0.35
        ph = 0.55
        _bm_add_box(bm_an, bmesh, cx, y0 + pt * 0.5, z1 + ph * 0.5, sx + 0.08, pt, ph, 0)
        _bm_add_box(bm_an, bmesh, cx, y1 - pt * 0.5, z1 + ph * 0.5, sx + 0.08, pt, ph, 0)
        _bm_add_box(bm_an, bmesh, x0 + pt * 0.5, cy, z1 + ph * 0.5, pt, sy + 0.08, ph, 0)
        _bm_add_box(bm_an, bmesh, x1 - pt * 0.5, cy, z1 + ph * 0.5, pt, sy + 0.08, ph, 0)
        # Porton y 2 ventanas oscuras en fachada sur (visible desde C2)
        _bm_add_box(bm_an, bmesh, cx - sx * 0.22, y0 - 0.06, z0 + 1.85, min(3.8, sx * 0.34), 0.14, 3.3, 1)
        _bm_add_box(bm_an, bmesh, cx + sx * 0.15, y0 - 0.06, z0 + 2.4, min(2.2, sx * 0.18), 0.12, 1.4, 2)
        _bm_add_box(bm_an, bmesh, cx + sx * 0.36, y0 - 0.06, z0 + 2.4, min(1.8, sx * 0.14), 0.12, 1.4, 2)
        # HVAC con rejilla en azotea
        _bm_add_hvac(bm_an, bmesh, cx, cy, z1 + 0.02, 2.2, 1.6, 1.1, 3, 4)
        anexos_count += 1

    _bm_finalize_obj(bpy, bmesh, f"{OBJ_PREFIX}Aero_Anexos_Detalles", bm_an, mats_an, col)
    return {"naves": naves_count, "gutters": gutters_count, "copings": copings_count, "canopies": canopies_count, "anexos": anexos_count}


def _build_seniate_details(bpy: Any, bmesh: Any, col: Any) -> dict[str, int]:
    from mathutils import Matrix

    m_sa = bpy.data.materials["Mat_L105_SENIATE_Fachada_Arena"]
    m_el = bpy.data.materials["Mat_L105_Techo_Elastomerico_Gris"]
    m_sg = bpy.data.materials["Mat_L105_SENIATE_Trim_Grafito"]
    m_fl = bpy.data.materials["Mat_L105_Metal_Flashing_Oscuro"]
    m_hv = bpy.data.materials["Mat_L105_HVAC_Carcasa_Industrial"]
    m_rj = bpy.data.materials["Mat_L105_Rejilla_Oscura"]

    bm = bmesh.new()
    # slots: 0=trim grafito, 1=flashing, 2=arena, 3=hvac, 4=rejilla
    mats = [m_sg, m_fl, m_sa, m_hv, m_rj]
    wings = 0
    copings = 0
    louvers = 0
    hvacs = 0

    for wk in SENIATE_KEYS:
        body = bpy.data.objects.get(f"INTB_SENIATE_{wk}_Cuerpo")
        if body is None:
            continue
        _assign_top_and_side_slots(body, m_sa, m_el)
        wings += 1
        mw = body.matrix_world
        dims_l = body.dimensions
        top_lz = max(v.co.z for v in body.data.vertices)
        # Quitar escala de mw para dimensionar detalles en metros exactos
        rot_tr = mw.to_translation()
        rot_m = mw.to_3x3().normalized().to_4x4()
        xf_wing = Matrix.Translation(rot_tr) @ rot_m

        # HVAC / chillers en azotea dentro del perimetro (sin pisar skylights centrales)
        if wk == "Nucleo":
            # Caseta tecnica desplazada al lado sur (local Y = -3.0 m) libre del Canopy norte
            _bm_add_box(bm, bmesh, 0.0, -3.0, top_lz + 1.10, 6.0, 4.8, 2.2, 2, matrix=xf_wing)
            _bm_add_box(bm, bmesh, 0.0, -3.0, top_lz + 2.26, 6.24, 5.04, 0.14, 0, matrix=xf_wing)
            _bm_add_box(bm, bmesh, 0.0, -5.44, top_lz + 1.15, 2.4, 0.10, 1.3, 4, matrix=xf_wing)
            _bm_add_hvac(bm, bmesh, 4.8, -3.2, top_lz + 0.02, 2.4, 1.7, 1.15, 3, 4, matrix=xf_wing)
            hvacs += 1
        else:
            sx, sy = float(dims_l.x), float(dims_l.y)
            n_units = 2 if sx < 35.0 else 3
            for idx in range(n_units):
                ux = -sx * 0.28 + (sx * 0.56 * idx / max(1, n_units - 1))
                uy = sy * 0.26 if idx % 2 == 0 else -sy * 0.26
                _bm_add_hvac(bm, bmesh, ux, uy, top_lz + 0.02, 2.8, 1.9, 1.25, 3, 4, matrix=xf_wing)
                hvacs += 1
            # Ducto longitudinal fino de techo
            _bm_add_box(bm, bmesh, 0.0, sy * 0.26, top_lz + 0.45, sx * 0.52, 0.55, 0.45, 3, matrix=xf_wing)

        # Pretiles -> grafito + albardilla oscura en marco local de cada pretil
        for suf in ("N", "S", "E", "O"):
            po = bpy.data.objects.get(f"INTB_SENIATE_{wk}_Pretil_{suf}")
            if po is None:
                continue
            po.data.materials.clear()
            po.data.materials.append(m_sg)
            pmw = Matrix.Translation(po.matrix_world.to_translation()) @ po.matrix_world.to_3x3().normalized().to_4x4()
            pl_max_z = max(v.co.z for v in po.data.vertices)
            _bm_add_box(bm, bmesh, 0.0, 0.0, pl_max_z + 0.05, po.dimensions.x + 0.14, po.dimensions.y + 0.14, 0.10, 1, matrix=pmw)
            copings += 1

        # Costillas -> flashing oscuro
        for o in bpy.data.objects:
            if o.type == "MESH" and o.name.startswith(f"INTB_SENIATE_{wk}_Rib_"):
                o.data.materials.clear()
                o.data.materials.append(m_fl)

        # Parasoles / brise-soleil horizontales sobre ventanas WinLow/WinHigh (Z >= 2.6 m)
        for o in bpy.data.objects:
            if o.type == "MESH" and (o.name.startswith(f"INTB_SENIATE_{wk}_WinLow_") or o.name.startswith(f"INTB_SENIATE_{wk}_WinHigh_")):
                _wx0, _wx1, _wy0, _wy1, _wz0, wz1 = _world_bbox(o)
                if wz1 < 2.6:
                    continue
                wmw = Matrix.Translation(o.matrix_world.to_translation()) @ o.matrix_world.to_3x3().normalized().to_4x4()
                # Proyectar hacia afuera del cuerpo
                w_local_in_body = xf_wing.inverted() @ o.matrix_world.to_translation()
                sgn_y = 1.0 if w_local_in_body.y >= 0.0 else -1.0
                wl_max_z = max(v.co.z for v in o.data.vertices)
                _bm_add_box(bm, bmesh, 0.0, sgn_y * 0.25, wl_max_z + 0.07, o.dimensions.x + 0.30, 0.50, 0.12, 0, matrix=wmw)
                louvers += 1

    _bm_finalize_obj(bpy, bmesh, f"{OBJ_PREFIX}SENIATE_Detalles", bm, mats, col)
    return {"wings": wings, "copings": copings, "louvers": louvers, "hvacs": hvacs}


def _rebuild_gable_roof_local(bm: Any, bmesh: Any, lx0: float, lx1: float, ly0: float, ly1: float, lz0: float, lz1: float, ridge_along_x: bool, ridge_h: float, n_bays: int = 1) -> list[tuple[Any, tuple[float, float, float]]]:
    """Construye techo a 2 aguas (n_bays=1) o doble nave (n_bays=2) en coords locales.

    Slots: 0=corrugado, 1=muro timpano, 2=flashing oscuro, 3=tragaluz policarbonato.
    Retorna pares (face, desired_normal_dir) para orientacion determinista posterior.
    """
    from mathutils import Matrix

    uv_layer = bm.loops.layers.uv.verify()
    expected_normals: list[tuple[Any, tuple[float, float, float]]] = []

    def _add_face(
        pts: list[tuple[float, float, float]],
        slot: int,
        desired_dir: tuple[float, float, float] | None = None,
    ) -> None:
        vs = [bm.verts.new(p) for p in pts]
        try:
            f = bm.faces.new(vs)
        except ValueError:
            return
        f.material_index = slot
        f.smooth = False
        if desired_dir is not None:
            expected_normals.append((f, desired_dir))
        for lp in f.loops:
            c = lp.vert.co
            lp[uv_layer].uv = (c.x * 0.15, c.y * 0.15 if abs(f.normal.z) > 0.3 else c.z * 0.15)

    # Fascia perimetral oscura
    cx, cy = 0.5 * (lx0 + lx1), 0.5 * (ly0 + ly1)
    sx, sy = lx1 - lx0, ly1 - ly0
    ft = 0.22
    fh = max(0.32, lz1 - lz0)
    _bm_add_box(bm, bmesh, cx, ly0 + ft * 0.5, lz0 + fh * 0.5, sx, ft, fh, 2)
    _bm_add_box(bm, bmesh, cx, ly1 - ft * 0.5, lz0 + fh * 0.5, sx, ft, fh, 2)
    _bm_add_box(bm, bmesh, lx0 + ft * 0.5, cy, lz0 + fh * 0.5, ft, sy, fh, 2)
    _bm_add_box(bm, bmesh, lx1 - ft * 0.5, cy, lz0 + fh * 0.5, ft, sy, fh, 2)

    # Base cerrada (-Z)
    _add_face([(lx0, ly0, lz0), (lx0, ly1, lz0), (lx1, ly1, lz0), (lx1, ly0, lz0)], 1, (0.0, 0.0, -1.0))

    if ridge_along_x:
        span_w = sy / n_bays
        for bi in range(n_bays):
            ya = ly0 + bi * span_w
            yb = ya + span_w
            ym = 0.5 * (ya + yb)
            z_eave = lz1
            z_top = lz1 + ridge_h
            # 2 faldones (+Z)
            _add_face([(lx0, ya, z_eave), (lx1, ya, z_eave), (lx1, ym, z_top), (lx0, ym, z_top)], 0, (0.0, 0.0, 1.0))
            _add_face([(lx0, ym, z_top), (lx1, ym, z_top), (lx1, yb, z_eave), (lx0, yb, z_eave)], 0, (0.0, 0.0, 1.0))
            # Timpanos cerrados triangulares (outward -X / +X)
            _add_face([(lx0, ya, z_eave), (lx0, ym, z_top), (lx0, yb, z_eave)], 1, (-1.0, 0.0, 0.0))
            _add_face([(lx1, yb, z_eave), (lx1, ym, z_top), (lx1, ya, z_eave)], 1, (1.0, 0.0, 0.0))
            # Cumbrera metalica oscura
            _bm_add_box(bm, bmesh, cx, ym, z_top + 0.04, sx + 0.08, 0.55, 0.14, 2)
            # Canaleta central en doble nave
            if bi > 0:
                _bm_add_box(bm, bmesh, cx, ya, z_eave + 0.05, sx + 0.06, 0.65, 0.16, 2)
            # 2 filas de tragaluces por faldon
            hw = 0.5 * span_w
            ang = math.atan2(ridge_h, hw)
            sky_len = min(14.0, sx * 0.28)
            for sgn in (-1.0, 1.0):
                py = ym + sgn * 0.28 * span_w
                pz = z_top - ridge_h * (abs(py - ym) / max(1e-4, hw))
                rot = Matrix.Rotation(-sgn * ang, 4, "X")
                for xf_pos in (-0.23, 0.23):
                    px = cx + xf_pos * sx
                    _bm_add_box(bm, bmesh, 0.0, 0.0, 0.0, sky_len, 1.35, 0.05, 3, matrix=Matrix.Translation((px, py, pz + 0.05)) @ rot)
    else:
        span_w = sx / n_bays
        for bi in range(n_bays):
            xa = lx0 + bi * span_w
            xb = xa + span_w
            xm = 0.5 * (xa + xb)
            z_eave = lz1
            z_top = lz1 + ridge_h
            _add_face([(xa, ly0, z_eave), (xm, ly0, z_top), (xm, ly1, z_top), (xa, ly1, z_eave)], 0, (0.0, 0.0, 1.0))
            _add_face([(xm, ly0, z_top), (xb, ly0, z_eave), (xb, ly1, z_eave), (xm, ly1, z_top)], 0, (0.0, 0.0, 1.0))
            _add_face([(xa, ly0, z_eave), (xb, ly0, z_eave), (xm, ly0, z_top)], 1, (0.0, -1.0, 0.0))
            _add_face([(xm, ly1, z_top), (xb, ly1, z_eave), (xa, ly1, z_eave)], 1, (0.0, 1.0, 0.0))
            _bm_add_box(bm, bmesh, xm, cy, z_top + 0.04, 0.55, sy + 0.08, 0.14, 2)
            if bi > 0:
                _bm_add_box(bm, bmesh, xa, cy, z_eave + 0.05, 0.65, sy + 0.06, 0.16, 2)
            hw = 0.5 * span_w
            ang = math.atan2(ridge_h, hw)
            sky_len = min(14.0, sy * 0.28)
            for sgn in (-1.0, 1.0):
                px = xm + sgn * 0.28 * span_w
                pz = z_top - ridge_h * (abs(px - xm) / max(1e-4, hw))
                rot = Matrix.Rotation(sgn * ang, 4, "Y")
                for yf_pos in (-0.23, 0.23):
                    py = cy + yf_pos * sy
                    _bm_add_box(bm, bmesh, 0.0, 0.0, 0.0, 1.35, sky_len, 0.05, 3, matrix=Matrix.Translation((px, py, pz + 0.05)) @ rot)
    return expected_normals


def _build_m3_and_drapcom_details(bpy: Any, bmesh: Any, col: Any) -> dict[str, int]:
    from mathutils import Matrix, Vector

    m_gt = bpy.data.materials["Mat_INTB_Galpon_Techo_Corrugado_2K"]
    m_gm = bpy.data.materials["Mat_INTB_Galpon_Muro_Concreto_2K"]
    m_fl = bpy.data.materials["Mat_L105_Metal_Flashing_Oscuro"]
    m_tr = bpy.data.materials["Mat_L105_Tragaluz_Policarbonato"]
    m_hv = bpy.data.materials["Mat_L105_HVAC_Carcasa_Industrial"]

    roofs_rebuilt = 0
    props_resnapped = 0
    canopies_m3 = 0
    pilasters_m3 = 0
    bm_m3 = bmesh.new()

    for gk in M3_GALPON_KEYS:
        body = bpy.data.objects.get(f"M3_Ctx_Galpon_{gk}")
        roof = bpy.data.objects.get(f"M3_Ctx_Galpon_{gk}_Techo")
        pretil = bpy.data.objects.get(f"M3_Ctx_Galpon_{gk}_Pretil")
        if body is None or roof is None:
            continue

        vs = [v.co for v in roof.data.vertices]
        lx0, lx1 = min(v.x for v in vs), max(v.x for v in vs)
        ly0, ly1 = min(v.y for v in vs), max(v.y for v in vs)
        lz0, lz1 = min(v.z for v in vs), max(v.z for v in vs)
        sc = roof.scale
        w_lx = (lx1 - lx0) * abs(sc.x)
        w_ly = (ly1 - ly0) * abs(sc.y)
        ridge_along_x = (w_lx >= w_ly)
        n_bays = 2 if gk == "PDVSA_Gas_NE" else 1
        ridge_h = 1.85 if n_bays == 2 else 1.95

        bm_r = bmesh.new()
        expected_normals = _rebuild_gable_roof_local(
            bm_r, bmesh, lx0, lx1, ly0, ly1, lz0, lz1, ridge_along_x, ridge_h, n_bays=n_bays
        )
        bmesh.ops.recalc_face_normals(bm_r, faces=bm_r.faces)
        bm_r.normal_update()
        for f, ddir in expected_normals:
            if f.is_valid and f.normal.dot(Vector(ddir)) < 0.0:
                f.normal_flip()
        # Cargar slots ANTES de to_mesh para no reiniciar material_index a 0
        roof.data.materials.clear()
        for m in (m_gt, m_gm, m_fl, m_tr):
            roof.data.materials.append(m)
        bm_r.to_mesh(roof.data)
        bm_r.free()
        roof.data.update()
        slots_used = {int(p.material_index) for p in roof.data.polygons}
        assert {0, 1, 2, 3}.issubset(slots_used), (
            f"ABORTADO: slots incompletos en {roof.name}: {sorted(slots_used)}"
        )
        inv_t = roof.matrix_world.to_3x3().inverted().transposed()
        bad_slopes = [
            (pi, round((inv_t @ p.normal).normalized().z, 4))
            for pi, p in enumerate(roof.data.polygons)
            if p.material_index == 0 and (inv_t @ p.normal).normalized().z <= 0.5
        ]
        assert not bad_slopes, (
            f"ABORTADO: faldones invertidos en {roof.name}: {bad_slopes}"
        )
        roofs_rebuilt += 1

        # Aplanar _Pretil como gotero/remate perimetral oscuro sin cortar el faldon
        if pretil is not None and pretil.type == "MESH":
            pvs = [v.co for v in pretil.data.vertices]
            z_pmax = max(v.z for v in pvs)
            z_pmin = min(v.z for v in pvs)
            if z_pmax > lz1 + 0.08:
                for v in pretil.data.vertices:
                    if v.co.z > (z_pmin + z_pmax) * 0.5:
                        v.co.z = lz1 + 0.08
                    else:
                        v.co.z = lz0
            pretil.data.materials.clear()
            pretil.data.materials.append(m_fl)
            pretil.data.update()

        # Re-snap de Empties HVAC / Extractores BlenderKit existentes sobre el nuevo techo inclinado
        bpy.context.view_layer.update()
        mw_r = roof.matrix_world
        inv_r = mw_r.inverted()
        z_max_w = max((mw_r @ Vector(c)).z for c in roof.bound_box)
        for o in bpy.data.objects:
            if o.name.startswith((f"INTB_RoofAC_{gk}_", f"INTB_RoofVent_{gk}_")):
                wx, wy = float(o.location.x), float(o.location.y)
                orig_l = inv_r @ Vector((wx, wy, z_max_w + 15.0))
                dir_l = (inv_r.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
                ok, loc_l, _n, _fi = roof.ray_cast(orig_l, dir_l, distance=40.0)
                if ok:
                    o.location.z = float((mw_r @ loc_l).z) - 0.03
                    props_resnapped += 1

        # Aleros sobre portones (Z=3.95..4.18 m, proyeccion 1.5 m)
        b_cx, b_cy = 0.5 * (_world_bbox(body)[0] + _world_bbox(body)[1]), 0.5 * (_world_bbox(body)[2] + _world_bbox(body)[3])
        mw_b = body.matrix_world
        rot_b = mw_b.to_3x3().normalized().to_4x4()
        inv_b = (Matrix.Translation(mw_b.to_translation()) @ rot_b).inverted()
        for di in (1, 2, 3):
            po = bpy.data.objects.get(f"M3_Ctx_Galpon_{gk}_Porton_{di}")
            if po is None:
                continue
            pmw_t = po.matrix_world.to_translation()
            px0, px1, py0, py1, _, _ = _world_bbox(po)
            pc = Vector((0.5 * (px0 + px1), 0.5 * (py0 + py1), 4.06))
            # Determinar eje outward perpendicular al plano largo del porton
            p_out = Vector((pc.x - b_cx, pc.y - b_cy, 0.0))
            p_local = inv_b.to_3x3() @ p_out
            xf_b = Matrix.Translation(mw_b.to_translation()) @ rot_b
            pc_l = inv_b @ pc
            pw = max(po.dimensions.x, po.dimensions.y)
            if abs(p_local.y) >= abs(p_local.x):
                sy_dir = 1.0 if p_local.y >= 0 else -1.0
                _bm_add_box(bm_m3, bmesh, pc_l.x, pc_l.y + sy_dir * 0.78, 4.06, pw + 0.80, 1.50, 0.22, 0, matrix=xf_b)
            else:
                sx_dir = 1.0 if p_local.x >= 0 else -1.0
                _bm_add_box(bm_m3, bmesh, pc_l.x + sx_dir * 0.78, pc_l.y, 4.06, 1.50, pw + 0.80, 0.22, 0, matrix=xf_b)
            canopies_m3 += 1

        # Pilastras estructurales cada ~12 m en caras largas del cuerpo
        bvs = [v.co for v in body.data.vertices]
        bx0, bx1 = min(v.x for v in bvs), max(v.x for v in bvs)
        by0, by1 = min(v.y for v in bvs), max(v.y for v in bvs)
        bz0, bz1 = min(v.z for v in bvs), max(v.z for v in bvs)
        bh = bz1 - bz0
        bcz = 0.5 * (bz0 + bz1)
        if ridge_along_x:
            n_pil = max(3, int(w_lx / 12.0) + 1)
            for k in range(n_pil):
                px = bx0 + (bx1 - bx0) * (k / max(1, n_pil - 1))
                dy_pil = 0.11 / max(0.2, abs(body.scale.y))
                for py in (by0 - dy_pil, by1 + dy_pil):
                    _bm_add_box(bm_m3, bmesh, px, py, bcz, 0.40 / max(0.2, abs(body.scale.x)), 0.22 / max(0.2, abs(body.scale.y)), bh, 0, matrix=mw_b)
                    pilasters_m3 += 1
        else:
            n_pil = max(3, int(w_ly / 12.0) + 1)
            for k in range(n_pil):
                py = by0 + (by1 - by0) * (k / max(1, n_pil - 1))
                dx_pil = 0.11 / max(0.2, abs(body.scale.x))
                for px in (bx0 - dx_pil, bx1 + dx_pil):
                    _bm_add_box(bm_m3, bmesh, px, py, bcz, 0.22 / max(0.2, abs(body.scale.x)), 0.40 / max(0.2, abs(body.scale.y)), bh, 0, matrix=mw_b)
                    pilasters_m3 += 1

    _bm_finalize_obj(bpy, bmesh, f"{OBJ_PREFIX}M3_Detalles", bm_m3, [m_fl], col)

    # 4 Galpones secundarios INTB_Drapcom_*
    bm_dr = bmesh.new()
    # slots: 0=flashing, 1=tragaluz, 2=extractor
    drap_count = 0
    for dk in DRAPCOM_KEYS:
        body = bpy.data.objects.get(f"INTB_Drapcom_{dk}_Cuerpo")
        roof = bpy.data.objects.get(f"INTB_Drapcom_{dk}_Techo")
        if body is None or roof is None:
            continue
        mw = roof.matrix_world
        xf_r = Matrix.Translation(mw.to_translation()) @ mw.to_3x3().normalized().to_4x4()
        rvs = [v.co for v in roof.data.vertices]
        rx0, rx1 = min(v.x for v in rvs), max(v.x for v in rvs)
        ry0, ry1 = min(v.y for v in rvs), max(v.y for v in rvs)
        rz0, rz1 = min(v.z for v in rvs), max(v.z for v in rvs)
        rsx, rsy, rdz = rx1 - rx0, ry1 - ry0, max(0.15, rz1 - rz0)
        rcx, rcy = 0.5 * (rx0 + rx1), 0.5 * (ry0 + ry1)
        # Cumbrera oscura a lo largo del eje X (Drapcom tiene dims X > Y)
        _bm_add_box(bm_dr, bmesh, rcx, rcy, rz1 + 0.04, rsx + 0.06, 0.42, 0.12, 0, matrix=xf_r)
        # 2 tragaluces por faldon
        hw = 0.5 * rsy
        ang = math.atan2(rdz, hw)
        for sgn in (-1.0, 1.0):
            py = rcy + sgn * 0.28 * rsy
            pz = rz1 - rdz * 0.56
            rot_x = Matrix.Rotation(-sgn * ang, 4, "X")
            for xf_pos in (-0.25, 0.25):
                px = rcx + xf_pos * rsx
                _bm_add_box(bm_dr, bmesh, 0.0, 0.0, 0.0, min(6.0, rsx * 0.26), 1.05, 0.05, 1, matrix=xf_r @ Matrix.Translation((px, py, pz + 0.05)) @ rot_x)
        # 2 extractores cilindricos en cumbrera
        for xf_pos in (-0.24, 0.24):
            _bm_add_cyl(bm_dr, bmesh, rcx + xf_pos * rsx, rcy, rz1 + 0.36, 0.36, 0.65, 2, segs=12, matrix=xf_r)
        # Aleros sobre portones Z=3.55..3.75 m
        for p_idx in ("N1", "N2"):
            po = bpy.data.objects.get(f"INTB_Drapcom_{dk}_Porton_{p_idx}")
            if po is None:
                continue
            pmw = Matrix.Translation(po.matrix_world.to_translation()) @ po.matrix_world.to_3x3().normalized().to_4x4()
            p_in_b = xf_r.inverted() @ po.matrix_world.to_translation()
            sgn_y = 1.0 if p_in_b.y >= rcy else -1.0
            _bm_add_box(bm_dr, bmesh, 0.0, sgn_y * 0.62, 1.92, max(3.6, po.dimensions.x) + 0.60, 1.20, 0.20, 0, matrix=pmw)
        drap_count += 1

    _bm_finalize_obj(bpy, bmesh, f"{OBJ_PREFIX}Drapcom_Detalles", bm_dr, [m_fl, m_tr, m_hv], col)
    return {
        "m3_roofs_rebuilt": roofs_rebuilt,
        "roof_props_resnapped": props_resnapped,
        "m3_canopies": canopies_m3,
        "m3_pilasters": pilasters_m3,
        "drapcom_buildings": drap_count,
    }


# ---------------------------------------------------------------------------
# Previews locales 0 CU + Contact sheet A/B
# ---------------------------------------------------------------------------
def _make_contact_sheet(preview_dir: Path) -> Path | None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None

    c2_old = REPO_ROOT / "renders" / "trabajo" / "00_realismo_qa" / "ciudad_ese_l10_4_precheck_local" / "preview_C2_full.png"
    c2_new = preview_dir / "preview_C2_full_l10_5.png"
    thumbs = [
        ("Aerocentro (naves + tragaluces + portones)", preview_dir / "preview_aerocentro_closeup.png"),
        ("SENIATE central (arena + grafito + HVAC)", preview_dir / "preview_seniate_closeup.png"),
        ("Galpones Este (2 aguas + doble nave + HVAC)", preview_dir / "preview_galpones_este_closeup.png"),
        ("GN fix: Parche Oeste (arbustos)", preview_dir / "preview_gn_parche_oeste.png"),
        ("GN fix: EstacNE (autos variados)", preview_dir / "preview_gn_estacne_autos.png"),
    ]
    if not c2_new.is_file():
        return None

    W = 1920
    pad = 16
    hdr_h = 44
    half_w = (W - 3 * pad) // 2
    half_h = int(half_w * 9 / 16)
    tw = (W - 4 * pad) // 3
    th = int(tw * 9 / 16)
    H = hdr_h + pad + (half_h + 28) + pad + 2 * (th + 28) + pad

    canvas = Image.new("RGB", (W, H), (18, 22, 28))
    draw = ImageDraw.Draw(canvas)
    font_p = resolve_font("arialbd.ttf")
    f_title = ImageFont.truetype(str(font_p), 22) if font_p else ImageFont.load_default()
    f_lbl = ImageFont.truetype(str(font_p), 15) if font_p else ImageFont.load_default()

    draw.text(
        (pad, 10),
        "L10.4 vs L10.5 — Galpones Intermedios + GN Globales | Precheck Local 0 CU (Blender 3.6.23 LTS, no AgX)",
        fill=(235, 240, 245), font=f_title,
    )

    y0 = hdr_h + pad
    if c2_old.is_file():
        im_o = Image.open(c2_old).convert("RGB").resize((half_w, half_h), Image.Resampling.LANCZOS)
        canvas.paste(im_o, (pad, y0 + 24))
        draw.text((pad, y0), "ANTES L10.4 (C2 full)", fill=(255, 190, 120), font=f_lbl)
    im_n = Image.open(c2_new).convert("RGB").resize((half_w, half_h), Image.Resampling.LANCZOS)
    canvas.paste(im_n, (pad * 2 + half_w, y0 + 24))
    draw.text((pad * 2 + half_w, y0), "DESPUES L10.5 (C2 full)", fill=(130, 235, 160), font=f_lbl)

    y1 = y0 + half_h + 28 + pad
    for idx, (label, p_img) in enumerate(thumbs):
        if not p_img.is_file():
            continue
        r, c = divmod(idx, 3)
        px = pad + c * (tw + pad)
        py = y1 + r * (th + 28 + pad // 2)
        im_t = Image.open(p_img).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        canvas.paste(im_t, (px, py + 24))
        draw.text((px, py), label, fill=(210, 225, 240), font=f_lbl)

    out_cs = preview_dir / "ab_l10_4_vs_l10_5_galpones_y_gn.png"
    canvas.save(out_cs, optimize=True)
    return out_cs


def _render_local_previews(bpy: Any, preview_dir: Path) -> list[dict[str, Any]]:
    from mathutils import Vector

    preview_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    vl = scene.view_layers.get("VL_Exterior_Aereo_50km")
    if vl is not None:
        for v_other in scene.view_layers:
            v_other.use = (v_other == vl)
        scene.render.use_single_layer = True
        if getattr(bpy.context, "window", None) is not None:
            bpy.context.window.view_layer = vl
        if scene.use_nodes and scene.node_tree is not None:
            for nd in scene.node_tree.nodes:
                if nd.type == "R_LAYERS":
                    nd.layer = vl.name

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.05
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transparent_max_bounces = 16
    scene.cycles.texture_limit_render = "512"
    scene.render.image_settings.file_format = "PNG"
    scene.render.use_persistent_data = True

    cam_data = bpy.data.cameras.new("_L105_Preview_Cam_Data")
    cam_obj = bpy.data.objects.new("_L105_Preview_Cam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    views = [
        ("preview_C2_full_l10_5.png", (-95.0, 48.0, 44.0), (75.0, -25.0, 6.0), 26.0, 1280, 720),
        ("preview_aerocentro_closeup.png", (290.0, -45.0, 58.0), (490.0, 52.0, 8.0), 32.0, 1280, 720),
        ("preview_seniate_closeup.png", (110.0, -30.0, 42.0), (220.0, -110.0, 6.0), 34.0, 1280, 720),
        ("preview_galpones_este_closeup.png", (340.0, 330.0, 68.0), (540.0, 470.0, 8.0), 28.0, 1280, 720),
        ("preview_gn_parche_oeste.png", (-45.0, 22.0, 18.0), (0.0, 72.0, 1.0), 32.0, 960, 540),
        ("preview_gn_estacne_autos.png", (320.0, -320.0, 36.0), (396.0, -376.0, 1.0), 32.0, 960, 540),
    ]
    out_info: list[dict[str, Any]] = []
    for fname, loc, tgt, lens, rx, ry in views:
        t0 = time.time()
        cam_obj.location = Vector(loc)
        cam_obj.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        cam_data.lens = float(lens)
        cam_data.clip_start = 0.5
        cam_data.clip_end = 80000.0
        scene.render.resolution_x = rx
        scene.render.resolution_y = ry
        scene.render.resolution_percentage = 100
        out_p = preview_dir / fname
        scene.render.filepath = str(out_p)
        bpy.ops.render.render(write_still=True, layer=vl.name if vl is not None else "")
        out_info.append({"file": str(out_p), "res": [rx, ry], "elapsed_s": round(time.time() - t0, 2)})
        print(f"[PREVIEW_L105] {fname} ({rx}x{ry}) {out_info[-1]['elapsed_s']}s", flush=True)
    return out_info


def _count_broken_gn_links(bpy: Any) -> list[str]:
    bad: list[str] = []
    used = {
        md.node_group.name: md.node_group
        for o in bpy.data.objects
        for md in o.modifiers
        if md.type == "NODES" and md.node_group is not None
    }
    for ng_name, ng in sorted(used.items()):
        for lk in ng.links:
            if not lk.from_socket.enabled or not lk.to_socket.enabled:
                bad.append(f"{ng_name}:{lk.from_node.name}->{lk.to_node.name}")
    return bad


# ---------------------------------------------------------------------------
# Worker Blender 3.6
# ---------------------------------------------------------------------------
def _run_worker(args: argparse.Namespace) -> int:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    t0 = time.time()
    in_p = Path(args.input).resolve()
    out_p = Path(args.output).resolve()
    rep_p = Path(args.report_json).resolve()
    if out_p.name in DEFAULT_PROTECTED_BLENDS or out_p.name in IMMUTABLE_EXTRA_BLENDS or out_p == in_p:
        raise PermissionError(f"BLOQUEADO: prohibido sobrescribir archivo protegido o entrada: {out_p}")
    if (bpy.app.version[0], bpy.app.version[1]) != (3, 6):
        raise RuntimeError(f"Se requiere Blender 3.6.x LTS, detectado {bpy.app.version_string}")

    bpy.ops.wm.open_mainfile(filepath=str(in_p))

    # Snapshots pre-edicion
    fp_pre = _facade_fingerprint(bpy)
    prot_mats_pre = _protected_mats_snapshot(bpy)
    imgs_pre = set(im.name for im in bpy.data.images)
    prot_objs = ("INT_FINAL_Edificio_IUAC_Root", "SVBC_Pistas_15_33_y_02_20")
    mw_pre = {
        nm: [float(bpy.data.objects[nm].matrix_world[r][c]) for r in range(4) for c in range(4)]
        for nm in prot_objs if nm in bpy.data.objects
    }
    m3_veh_pre = sorted(o.name for o in bpy.data.objects if o.name.startswith("M3_Vehiculo_Via_"))
    respaldo_col = bpy.data.collections.get("07_Respaldo_Interior_Temporal")
    respaldo_pre = len(respaldo_col.objects) if respaldo_col else 0
    twr_real = bpy.data.collections.get("M2_Sim_Estado_REAL")
    twr_sim = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
    twr_pre = (
        bool(twr_real.hide_render) if twr_real else None,
        bool(twr_sim.hide_render) if twr_sim else None,
    )

    col_target = bpy.data.collections.get(TARGET_COL_NAME)
    if col_target is None:
        raise RuntimeError(f"Coleccion destino no encontrada: {TARGET_COL_NAME}")

    removed_prev = _cleanup_prev_l105_objects(bpy)
    mat_stats = _upgrade_materials(bpy)
    aero_stats = _build_aerocentro_details(bpy, bmesh, col_target)
    seniate_stats = _build_seniate_details(bpy, bmesh, col_target)
    m3_stats = _build_m3_and_drapcom_details(bpy, bmesh, col_target)

    # Fix 3: reconstruir CiudadESE_Hero_Extruidos con teselacion 2D exacta (conservando colores L10.4)
    import numpy as np
    from realismo.mejorar_ciudad_ese_y_ent50k_l10_4 import _rebuild_hero_extruidos

    hero_mats = [
        bpy.data.materials["Mat_ESE_Hero_Muro_PBR"],
        bpy.data.materials["Mat_ESE_Hero_Techo_PBR"],
        bpy.data.materials["Mat_ESE_Alero_Sombra_PBR"],
    ]
    hero_fix_stats = _rebuild_hero_extruidos(bpy, bmesh, hero_mats, np.random.default_rng(20261239))
    hero_fix_stats.pop("flat_hero_polys", None)

    bpy.context.view_layer.update()

    # Aserciones post-edicion
    fp_post = _facade_fingerprint(bpy)
    prot_mats_post = _protected_mats_snapshot(bpy)
    imgs_new = sorted(set(im.name for im in bpy.data.images) - imgs_pre)
    max_mw_delta = 0.0
    for nm, m0 in mw_pre.items():
        m1 = [float(bpy.data.objects[nm].matrix_world[r][c]) for r in range(4) for c in range(4)]
        for a, b in zip(m0, m1):
            max_mw_delta = max(max_mw_delta, abs(a - b))
    m3_veh_post = sorted(o.name for o in bpy.data.objects if o.name.startswith("M3_Vehiculo_Via_"))
    respaldo_post = len(respaldo_col.objects) if respaldo_col else 0
    twr_post = (
        bool(twr_real.hide_render) if twr_real else None,
        bool(twr_sim.hide_render) if twr_sim else None,
    )
    subsurf_bad = [
        f"{o.name}:{md.name}={md.render_levels}"
        for o in bpy.data.objects if o.type == "MESH"
        for md in o.modifiers if md.type == "SUBSURF" and int(getattr(md, "render_levels", 0)) >= 2
    ]
    realize_bad = [
        ng.name for ng in bpy.data.node_groups
        if any(nd.type == "REALIZE_INSTANCES" for nd in ng.nodes)
    ]
    broken_gn = _count_broken_gn_links(bpy)

    assert fp_pre == fp_post, "ABORTADO: fachadas modificadas."
    assert prot_mats_pre == prot_mats_post, (
        f"ABORTADO: materiales protegidos modificados: "
        f"{[k for k in prot_mats_pre if prot_mats_pre.get(k) != prot_mats_post.get(k)]}"
    )
    assert max_mw_delta < 1e-6, f"ABORTADO: matrix_world protegida alterada ({max_mw_delta})."
    assert len(m3_veh_post) == len(m3_veh_pre) == 14, f"ABORTADO: M3_Vehiculo_Via_* = {len(m3_veh_post)}."
    assert respaldo_post == respaldo_pre == 143, f"ABORTADO: 07_Respaldo_Interior_Temporal = {respaldo_post}."
    assert twr_pre == twr_post, "ABORTADO: switch dual TWR alterado."
    assert len(imgs_new) == 0, f"ABORTADO: imagenes nuevas detectadas: {imgs_new}"
    assert not subsurf_bad, f"ABORTADO: SUBSURF >= 2 detectado: {subsurf_bad}"
    assert not realize_bad, f"ABORTADO: RealizeInstances detectado: {realize_bad}"
    assert not broken_gn, f"ABORTADO: enlaces GN rotos detectados: {broken_gn}"

    saved = safe_save_blend(bpy, out_p, compress=True, relative_remap=True)

    previews: list[dict[str, Any]] = []
    if args.preview_dir:
        previews = _render_local_previews(bpy, Path(args.preview_dir).resolve())

    report = {
        "schema_version": "1.0",
        "phase": "L10.5_GALPONES_INTERMEDIOS",
        "blender_version": bpy.app.version_string,
        "input_blend": str(in_p),
        "output_blend": str(saved),
        "output_mb": round(saved.stat().st_size / 1048576.0, 2),
        "removed_prev_l105_objs": removed_prev,
        "materials": mat_stats,
        "aerocentro": aero_stats,
        "seniate": seniate_stats,
        "m3_and_drapcom": m3_stats,
        "hero_extruidos_fix": hero_fix_stats,
        "integrity": {
            "facade_intact": True,
            "locked_mats_intact": True,
            "protected_mats_count": len(prot_mats_post),
            "max_protected_matrix_delta": max_mw_delta,
            "m3_vehiculos_count": len(m3_veh_post),
            "respaldo_count": respaldo_post,
            "twr_dual_preserved": True,
            "new_images_count": len(imgs_new),
            "subsurf_ge2_count": len(subsurf_bad),
            "realize_instances_count": len(realize_bad),
            "broken_gn_links": len(broken_gn),
        },
        "previews": previews,
        "elapsed_s": round(time.time() - t0, 2),
    }
    rep_p.parent.mkdir(parents=True, exist_ok=True)
    rep_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[L10_5_GALPONES_OK] out={saved.name} ({report['output_mb']} MB) | "
        f"m3_roofs={m3_stats['m3_roofs_rebuilt']} resnapped={m3_stats['roof_props_resnapped']} "
        f"aero_naves={aero_stats['naves']} seniate_wings={seniate_stats['wings']} "
        f"broken_gn={len(broken_gn)} new_imgs=0 | {report['elapsed_s']}s",
        flush=True,
    )
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="L10.5: Mejora 3D y PBR de galpones intermedios.")
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--report-json", required=True)
    ap.add_argument("--preview-dir", default="", help="Si se indica, renderiza 6 previews locales Cycles CPU 16 spp + contact sheet.")
    ap.add_argument("--blender", default="")
    ap.add_argument("--worker", action="store_true")
    return ap.parse_args(argv)


def main() -> int:
    args = parse_args(sys.argv)
    if args.worker:
        return _run_worker(args)
    blender_bin = resolve_blender_bin(args.blender or None, version="3.6")
    if not blender_bin.is_file():
        print(f"[ERROR] No se encontro Blender 3.6 en: {blender_bin}", file=sys.stderr)
        return 1
    cmd = [
        str(blender_bin), "-b", "--factory-startup",
        "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()),
        "--", "--worker",
        "--input", str(Path(args.input).resolve()),
        "--output", str(Path(args.output).resolve()),
        "--report-json", str(Path(args.report_json).resolve()),
    ]
    if args.preview_dir:
        cmd.extend(["--preview-dir", str(Path(args.preview_dir).resolve())])
    rc = subprocess.run(cmd).returncode
    if rc == 0 and args.preview_dir:
        cs = _make_contact_sheet(Path(args.preview_dir).resolve())
        if cs is not None:
            print(f"[CONTACT_SHEET_L105] {cs}", flush=True)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
