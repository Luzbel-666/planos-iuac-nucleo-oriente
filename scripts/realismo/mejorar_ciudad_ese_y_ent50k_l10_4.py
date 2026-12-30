#!/usr/bin/env python3
"""
scripts/realismo/mejorar_ciudad_ese_y_ent50k_l10_4.py

L10.4 — Mejora arquitectonica y cromatica de Ciudad ESE y Entorno 50 km
(+0.00 MB VRAM, 0 texturas nuevas, compatible Blender 3.6.23 LTS y 4.5.9 LTS).

Que corrige:
  1. Reconstruye los 10 arquetipos en `_Tpl_Ciudad_ESE_Inst` (`ESE_Bld_00..09`)
     conservando su orden alfabetico exacto (`inst_idx` intacto): convierte las
     cajas planas `02`, `03`, `05`, `09` en casas con techo a 2/4 aguas, aleros
     oscuros salientes, cumbreras visibles y cornisas intermedias; mejora `00`,
     `01`, `04`, `06`, `07`, `08`.
  2. Reconstruye `CiudadESE_Hero_Extruidos` (240 edificios cercanos desde
     `escenas/assets/entorno_50km/ciudad_ese_hero_polys.json`) con techos a 2 aguas
     reales en quads convexos y cornisas/monitores en poligonos complejos.
  3. Recolorea `CiudadESE_Tejido_Pts` (25,830 instancias) con paleta urbana
     venezolana no-blanca calibrada para `AgX` (teja, cemento envejecido, zinc
     oscuro, ocre, arcilla, verde salvia, azul pizarra; cero blancos nucleares).
     Filtra `CiudadESE_DetallesAzotea_Pts` para quitar tanques sobre cumbreras.
  4. Corrige el bug `Mortar Size=1.75` (0% ventanas) en `Mat_ESE_Muro_Urbano_PBR`
     y `Mat_ESE_Hero_Muro_PBR` (`Brick Width=2.6`, `Row Height=3.0`,
     `Mortar Size=0.72` -> ventanas reales `1.16 x 1.56 m`), agrega `Bump` de
     estuco y tejas solapadas + `Mat_ESE_Alero_Sombra_PBR`, y alinea los
     materiales/arquetipo `Ent50k` (`Ent50k_Bld_2_Urbana2P` con techo 4 aguas).

Uso:
  python scripts/realismo/mejorar_ciudad_ese_y_ent50k_l10_4.py \\
    --input escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_3_DESUR_PLC.blend \\
    --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_4_CIUDAD_ESE.blend \\
    --report-json "04_Trabajo en equipo/00_Integracion_Final/reporte_ciudad_ese_l10_4.json"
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

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import DEFAULT_PROTECTED_BLENDS, safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin  # noqa: E402
from iuac_core.sector_spec import LOCKED_MATERIALS, point_in_poly_2d, poly_area_signed_2d  # noqa: E402

HERO_JSON = REPO_ROOT / "escenas" / "assets" / "entorno_50km" / "ciudad_ese_hero_polys.json"

IMMUTABLE_EXTRA_BLENDS = frozenset({
    "10_MAESTRO_REALISMO_L4.blend",
    "10_MAESTRO_REALISMO_L8_OPT.blend",
    "10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend",
    "10_MAESTRO_REALISMO_L10_DESUR_PLC.blend",
    "10_MAESTRO_REALISMO_L10_3_DESUR_PLC.blend",
    "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend",
})

FACADE_COLS: tuple[str, ...] = (
    "01_Ext_Ala_Derecha_IUAC",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
)

EXPECTED_ARCHETYPES: tuple[str, ...] = (
    "ESE_Bld_00_Casa_Zinc_1P",
    "ESE_Bld_01_Casa_Teja_1P",
    "ESE_Bld_02_Casa_Platabanda_1P",
    "ESE_Bld_03_Casa_Platabanda_2P",
    "ESE_Bld_04_Casa_Alargada_1P",
    "ESE_Bld_05_Townhouse_2P",
    "ESE_Bld_06_Bloque_Res_4P",
    "ESE_Bld_07_Comercial_Cuadro",
    "ESE_Bld_08_Galpon_Modulo",
    "ESE_Bld_09_Barrio_Far",
)

# ---------------------------------------------------------------------------
# Paleta venezolana no-blanca calibrada para AgX (RGB lineal)
# ---------------------------------------------------------------------------
WALL_GROUPS: list[tuple[float, list[tuple[float, float, float]]]] = [
    (0.20, [(0.19, 0.185, 0.175), (0.24, 0.235, 0.225), (0.15, 0.15, 0.145)]),     # cemento/friso gris
    (0.22, [(0.30, 0.22, 0.12), (0.27, 0.195, 0.115), (0.31, 0.25, 0.165)]),       # ocre/arena tostada
    (0.18, [(0.25, 0.11, 0.065), (0.21, 0.092, 0.056), (0.28, 0.14, 0.08)]),       # terracota/arcilla
    (0.16, [(0.29, 0.255, 0.195), (0.25, 0.225, 0.18)]),                           # piedra/beige envejecido
    (0.24, [(0.16, 0.22, 0.165), (0.15, 0.19, 0.24), (0.28, 0.175, 0.12), (0.22, 0.20, 0.18)]),  # salvia/pizarra/siena/topo
]

ROOF_TEJA: list[tuple[tuple[float, float, float], float]] = [
    ((0.27, 0.082, 0.032), 0.00),
    ((0.21, 0.058, 0.025), 0.00),
    ((0.25, 0.105, 0.045), 0.02),
    ((0.18, 0.042, 0.028), 0.05),
]
ROOF_CEMENTO: list[tuple[tuple[float, float, float], float]] = [
    ((0.11, 0.11, 0.105), 0.00),
    ((0.155, 0.15, 0.14), 0.00),
    ((0.195, 0.19, 0.18), 0.00),
]
ROOF_ACEROLIT: list[tuple[tuple[float, float, float], float]] = [
    ((0.048, 0.10, 0.068), 0.25),
    ((0.055, 0.082, 0.115), 0.25),
]
ROOF_ZINC: list[tuple[tuple[float, float, float], float]] = [
    ((0.14, 0.15, 0.165), 0.50),
    ((0.19, 0.195, 0.20), 0.60),
    ((0.18, 0.095, 0.048), 0.35),
]
ROOF_IND_CEMENTO: list[tuple[tuple[float, float, float], float]] = [
    ((0.09, 0.09, 0.088), 0.00),
    ((0.13, 0.13, 0.125), 0.02),
    ((0.17, 0.165, 0.16), 0.05),
]
ROOF_IND_ACEROLIT_ROJO: list[tuple[tuple[float, float, float], float]] = [
    ((0.19, 0.048, 0.032), 0.25),
]
ROOF_IND_GALV: list[tuple[tuple[float, float, float], float]] = [
    ((0.17, 0.175, 0.18), 0.55),
    ((0.22, 0.22, 0.225), 0.55),
]
ROOF_IND_AZUL_VERDE: list[tuple[tuple[float, float, float], float]] = [
    ((0.06, 0.09, 0.13), 0.30),
    ((0.055, 0.105, 0.075), 0.30),
]


def _pick_wall_colors(rng: np.random.Generator, count: int) -> np.ndarray:
    """Genera (count, 4) RGBA lineal acotado en [0.02, 0.35] (cero blancos)."""
    probs = np.array([g[0] for g in WALL_GROUPS], dtype=np.float64)
    probs /= probs.sum()
    g_idx = rng.choice(len(WALL_GROUPS), size=count, p=probs)
    out = np.ones((count, 4), dtype=np.float32)
    for gi, (_, colors) in enumerate(WALL_GROUPS):
        mask = g_idx == gi
        n = int(mask.sum())
        if n == 0:
            continue
        pal = np.array(colors, dtype=np.float32)
        pick = rng.integers(0, len(pal), size=n)
        jitter = rng.uniform(0.90, 1.10, size=(n, 1)).astype(np.float32)
        rgb = np.clip(pal[pick] * jitter, 0.02, 0.35)
        out[mask, :3] = rgb
    return out


def _sample_roof_pool(rng: np.random.Generator, specs: list[tuple[float, list[tuple[tuple[float, float, float], float]]]], count: int) -> tuple[np.ndarray, np.ndarray]:
    rgb_out = np.ones((count, 4), dtype=np.float32)
    met_out = np.zeros(count, dtype=np.float32)
    if count == 0:
        return rgb_out, met_out
    probs = np.array([s[0] for s in specs], dtype=np.float64)
    probs /= probs.sum()
    s_idx = rng.choice(len(specs), size=count, p=probs)
    for si, (_, items) in enumerate(specs):
        mask = s_idx == si
        n = int(mask.sum())
        if n == 0:
            continue
        cols = np.array([it[0] for it in items], dtype=np.float32)
        mets = np.array([it[1] for it in items], dtype=np.float32)
        pick = rng.integers(0, len(items), size=n)
        jitter = rng.uniform(0.90, 1.10, size=(n, 1)).astype(np.float32)
        rgb_out[mask, :3] = np.clip(cols[pick] * jitter, 0.02, 0.29)
        met_out[mask] = mets[pick]
    return rgb_out, met_out


def _pick_roof_by_idx(rng: np.random.Generator, inst_idx: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    n = len(inst_idx)
    rt = np.ones((n, 4), dtype=np.float32)
    rm = np.zeros(n, dtype=np.float32)

    specs_teja_dom = [(0.62, ROOF_TEJA), (0.28, ROOF_CEMENTO), (0.10, ROOF_ACEROLIT)]
    specs_zinc_mix = [(0.35, ROOF_TEJA), (0.25, ROOF_CEMENTO), (0.30, ROOF_ZINC), (0.10, ROOF_ACEROLIT)]
    specs_platabanda = [(0.45, ROOF_TEJA), (0.43, ROOF_CEMENTO), (0.12, ROOF_ACEROLIT)]
    specs_ind = [(0.36, ROOF_IND_CEMENTO), (0.24, ROOF_IND_ACEROLIT_ROJO), (0.24, ROOF_IND_GALV), (0.16, ROOF_IND_AZUL_VERDE)]

    for mask, specs in (
        (np.isin(inst_idx, [1, 3, 5]), specs_teja_dom),
        (inst_idx == 2, specs_platabanda),
        (np.isin(inst_idx, [0, 4, 9]), specs_zinc_mix),
        (np.isin(inst_idx, [6, 7, 8]), specs_ind),
    ):
        cnt = int(mask.sum())
        if cnt == 0:
            continue
        r_c, m_c = _sample_roof_pool(rng, specs, cnt)
        rt[mask] = r_c
        rm[mask] = m_c

    other = ~np.isin(inst_idx, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9])
    if other.any():
        r_c, m_c = _sample_roof_pool(rng, specs_zinc_mix, int(other.sum()))
        rt[other] = r_c
        rm[other] = m_c
    return rt, rm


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


def _locked_mat_signatures(bpy: Any) -> dict[str, str]:
    sigs: dict[str, str] = {}
    for mn in LOCKED_MATERIALS:
        m = bpy.data.materials.get(mn)
        if m is None:
            sigs[mn] = "MISSING"
            continue
        h = hashlib.md5()
        h.update(f"nodes={int(bool(m.use_nodes))}".encode("utf-8"))
        if m.use_nodes and m.node_tree is not None:
            for nd in sorted(m.node_tree.nodes, key=lambda x: x.name):
                im = getattr(nd, "image", None)
                h.update(f"|{nd.type}:{nd.name}:{im.name if im else ''}".encode("utf-8"))
        sigs[mn] = h.hexdigest()
    return sigs


def _snapshot_single_mat(bpy: Any, name: str) -> str:
    m = bpy.data.materials.get(name)
    if m is None:
        return "MISSING"
    h = hashlib.md5()
    if m.use_nodes and m.node_tree is not None:
        for nd in sorted(m.node_tree.nodes, key=lambda x: x.name):
            im = getattr(nd, "image", None)
            h.update(f"|{nd.type}:{nd.name}:{im.name if im else ''}".encode("utf-8"))
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Helpers de shaders compatibles Blender 3.6 y 4.5.9
# ---------------------------------------------------------------------------
def _set_spec(bsdf: Any, val: float) -> None:
    sock = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if sock is not None:
        sock.default_value = val


def _mix_rgba(nt: Any, blend_type: str = "MIX", loc: tuple[float, float] = (0, 0)):
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = blend_type
        n.clamp_factor = True
        n.location = loc
        return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
    except Exception:
        n = nt.nodes.new("ShaderNodeMixRGB")
        n.blend_type = blend_type
        n.use_clamp = True
        n.location = loc
        return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]


def _mix_float(nt: Any, loc: tuple[float, float] = (0, 0)):
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "FLOAT"
        n.clamp_factor = True
        n.location = loc
        return n, n.inputs[0], n.inputs[2], n.inputs[3], n.outputs[0]
    except Exception:
        n = nt.nodes.new("ShaderNodeMapRange")
        n.clamp = True
        n.location = loc
        return n, n.inputs["Value"], n.inputs["To Min"], n.inputs["To Max"], n.outputs["Result"]


def _add_metric_object_coords(nt: Any, use_instancer: bool) -> Any:
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1650, -100)
    if not use_instancer:
        return tc.outputs["Object"]
    sc = nt.nodes.new("ShaderNodeAttribute")
    sc.attribute_type = "INSTANCER"
    sc.attribute_name = "scale_xyz"
    sc.location = (-1650, -280)
    vm = nt.nodes.new("ShaderNodeVectorMath")
    vm.operation = "MULTIPLY"
    vm.location = (-1440, -140)
    nt.links.new(tc.outputs["Object"], vm.inputs[0])
    nt.links.new(sc.outputs["Vector"], vm.inputs[1])
    return vm.outputs["Vector"]


def _build_wall_mat(
    bpy: Any,
    name: str,
    *,
    use_instancer: bool,
    palette_stops: list[tuple[float, tuple[float, float, float, float]]] | None = None,
    win_noise_lo: float = 0.44,
    win_noise_hi: float = 0.54,
) -> Any:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (420, 0)
    _set_spec(bsdf, 0.65)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    coords = _add_metric_object_coords(nt, use_instancer)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-1240, -120)
    nt.links.new(coords, sep.inputs["Vector"])

    # Color base: atributo wall_tint (ESE) o Object Info Random ramp (Ent50k)
    if palette_stops is not None:
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        oi.location = (-1240, 420)
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (-980, 420)
        cr = ramp.color_ramp
        cr.interpolation = "LINEAR"
        while len(cr.elements) > 2:
            cr.elements.remove(cr.elements[-1])
        cr.elements[0].position = palette_stops[0][0]
        cr.elements[0].color = palette_stops[0][1]
        cr.elements[1].position = palette_stops[-1][0]
        cr.elements[1].color = palette_stops[-1][1]
        for pos, rgba in palette_stops[1:-1]:
            el = cr.elements.new(pos)
            el.color = rgba
        nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])
        base_col_sock = ramp.outputs["Color"]
    else:
        attr_w = nt.nodes.new("ShaderNodeAttribute")
        attr_w.attribute_type = "INSTANCER" if use_instancer else "GEOMETRY"
        attr_w.attribute_name = "wall_tint"
        attr_w.location = (-980, 420)
        base_col_sock = attr_w.outputs["Color"]

    # Macro mancha estuco/cemento (Scale=0.35, Detail=5 -> 0.76..1.06)
    ns_macro = nt.nodes.new("ShaderNodeTexNoise")
    ns_macro.inputs["Scale"].default_value = 0.35
    ns_macro.inputs["Detail"].default_value = 5.0
    ns_macro.location = (-1040, 200)
    nt.links.new(coords, ns_macro.inputs["Vector"])
    mr_mac = nt.nodes.new("ShaderNodeMapRange")
    mr_mac.clamp = True
    mr_mac.inputs["From Min"].default_value = 0.25
    mr_mac.inputs["From Max"].default_value = 0.78
    mr_mac.inputs["To Min"].default_value = 0.76
    mr_mac.inputs["To Max"].default_value = 1.06
    mr_mac.location = (-800, 200)
    nt.links.new(ns_macro.outputs["Fac"], mr_mac.inputs["Value"])

    # Suciedad basal (Z=0.0..1.4 m -> 0.64..1.0)
    mr_z = nt.nodes.new("ShaderNodeMapRange")
    mr_z.clamp = True
    mr_z.inputs["From Min"].default_value = 0.0
    mr_z.inputs["From Max"].default_value = 1.4
    mr_z.inputs["To Min"].default_value = 0.64
    mr_z.inputs["To Max"].default_value = 1.0
    mr_z.location = (-800, 20)
    nt.links.new(sep.outputs["Z"], mr_z.inputs["Value"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 4
    ao.only_local = True
    ao.inputs["Distance"].default_value = 3.8
    ao.location = (-800, 580)
    mr_ao = nt.nodes.new("ShaderNodeMapRange")
    mr_ao.clamp = True
    mr_ao.inputs["From Min"].default_value = 0.12
    mr_ao.inputs["From Max"].default_value = 0.96
    mr_ao.inputs["To Min"].default_value = 0.52
    mr_ao.inputs["To Max"].default_value = 1.0
    mr_ao.location = (-600, 580)
    nt.links.new(ao.outputs["AO"], mr_ao.inputs["Value"])

    _, mf1, mc1, mc2, mo1 = _mix_rgba(nt, "MULTIPLY", (-560, 360))
    mf1.default_value = 0.85
    nt.links.new(base_col_sock, mc1)
    nt.links.new(mr_mac.outputs["Result"], mc2)

    _, mf2, dc1, dc2, mo2 = _mix_rgba(nt, "MULTIPLY", (-380, 340))
    mf2.default_value = 1.0
    nt.links.new(mo1, dc1)
    nt.links.new(mr_z.outputs["Result"], dc2)

    _, mf3, ac1, ac2, wall_col = _mix_rgba(nt, "MULTIPLY", (-200, 340))
    mf3.default_value = 0.80
    nt.links.new(mo2, ac1)
    nt.links.new(mr_ao.outputs["Result"], ac2)

    # Patron de ventanas CORREGIDO: Brick Width=2.9, Row Height=3.0, Mortar Size=0.72 -> ventanas discretas
    add_xy = nt.nodes.new("ShaderNodeMath")
    add_xy.operation = "ADD"
    add_xy.location = (-1040, -140)
    nt.links.new(sep.outputs["X"], add_xy.inputs[0])
    nt.links.new(sep.outputs["Y"], add_xy.inputs[1])

    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    comb.location = (-880, -140)
    nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])

    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Brick Width"].default_value = 2.9
    brick.inputs["Row Height"].default_value = 3.0
    brick.inputs["Mortar Size"].default_value = 0.72
    brick.inputs["Mortar Smooth"].default_value = 0.03
    brick.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
    brick.inputs["Color2"].default_value = (1.0, 1.0, 1.0, 1.0)
    brick.inputs["Mortar"].default_value = (0.0, 0.0, 0.0, 1.0)
    brick.location = (-680, -180)
    nt.links.new(comb.outputs["Vector"], brick.inputs["Vector"])

    # Fac=1.0 es mortero (muro), Fac=0.0 es ladrillo (ventana)
    win_inv = nt.nodes.new("ShaderNodeMath")
    win_inv.operation = "SUBTRACT"
    win_inv.use_clamp = True
    win_inv.inputs[0].default_value = 1.0
    win_inv.location = (-460, -140)
    nt.links.new(brick.outputs["Fac"], win_inv.inputs[1])

    # Sin ventanas en zocalo < 0.95 m
    mr_wz = nt.nodes.new("ShaderNodeMapRange")
    mr_wz.clamp = True
    mr_wz.inputs["From Min"].default_value = 0.85
    mr_wz.inputs["From Max"].default_value = 1.05
    mr_wz.inputs["To Min"].default_value = 0.0
    mr_wz.inputs["To Max"].default_value = 1.0
    mr_wz.location = (-680, -400)
    nt.links.new(sep.outputs["Z"], mr_wz.inputs["Value"])

    # ~50% de panos muestran ventanas reales (deja medianeras/galpones limpios)
    ns_win = nt.nodes.new("ShaderNodeTexNoise")
    ns_win.inputs["Scale"].default_value = 0.10
    ns_win.inputs["Detail"].default_value = 1.5
    ns_win.location = (-1040, -380)
    nt.links.new(coords, ns_win.inputs["Vector"])
    mr_wn = nt.nodes.new("ShaderNodeMapRange")
    mr_wn.clamp = True
    mr_wn.inputs["From Min"].default_value = win_noise_lo
    mr_wn.inputs["From Max"].default_value = win_noise_hi
    mr_wn.inputs["To Min"].default_value = 0.0
    mr_wn.inputs["To Max"].default_value = 1.0
    mr_wn.location = (-840, -380)
    nt.links.new(ns_win.outputs["Fac"], mr_wn.inputs["Value"])

    win_mz = nt.nodes.new("ShaderNodeMath")
    win_mz.operation = "MULTIPLY"
    win_mz.use_clamp = True
    win_mz.location = (-300, -220)
    nt.links.new(win_inv.outputs["Value"], win_mz.inputs[0])
    nt.links.new(mr_wz.outputs["Result"], win_mz.inputs[1])

    win_mask = nt.nodes.new("ShaderNodeMath")
    win_mask.operation = "MULTIPLY"
    win_mask.use_clamp = True
    win_mask.location = (-140, -220)
    nt.links.new(win_mz.outputs["Value"], win_mask.inputs[0])
    nt.links.new(mr_wn.outputs["Result"], win_mask.inputs[1])

    # Color final muro vs vidrio oscuro reflectivo
    _, wf, wc1, wc2, wout = _mix_rgba(nt, "MIX", (120, 220))
    nt.links.new(win_mask.outputs["Value"], wf)
    nt.links.new(wall_col, wc1)
    wc2.default_value = (0.022, 0.034, 0.048, 1.0)
    nt.links.new(wout, bsdf.inputs["Base Color"])

    # Roughness muro organico 0.76..0.94 vs vidrio 0.12
    mr_wall_rg = nt.nodes.new("ShaderNodeMapRange")
    mr_wall_rg.clamp = True
    mr_wall_rg.inputs["From Min"].default_value = 0.25
    mr_wall_rg.inputs["From Max"].default_value = 0.78
    mr_wall_rg.inputs["To Min"].default_value = 0.76
    mr_wall_rg.inputs["To Max"].default_value = 0.94
    mr_wall_rg.location = (-140, -20)
    nt.links.new(ns_macro.outputs["Fac"], mr_wall_rg.inputs["Value"])

    _, rf, r1, r2, rout = _mix_float(nt, (120, -20))
    nt.links.new(win_mask.outputs["Value"], rf)
    nt.links.new(mr_wall_rg.outputs["Result"], r1)
    r2.default_value = 0.12
    nt.links.new(rout, bsdf.inputs["Roughness"])

    # Bump estuco fino (Scale=4.5, Detail=6, Strength=0.18, Distance=0.025) + hundido ventana (Strength=0.32)
    ns_fine = nt.nodes.new("ShaderNodeTexNoise")
    ns_fine.inputs["Scale"].default_value = 4.5
    ns_fine.inputs["Detail"].default_value = 6.0
    ns_fine.location = (-460, -520)
    nt.links.new(coords, ns_fine.inputs["Vector"])

    bmp_stucco = nt.nodes.new("ShaderNodeBump")
    bmp_stucco.inputs["Strength"].default_value = 0.18
    bmp_stucco.inputs["Distance"].default_value = 0.025
    bmp_stucco.location = (-80, -480)
    nt.links.new(ns_fine.outputs["Fac"], bmp_stucco.inputs["Height"])

    win_depth = nt.nodes.new("ShaderNodeMath")
    win_depth.operation = "SUBTRACT"
    win_depth.inputs[0].default_value = 1.0
    win_depth.location = (-80, -340)
    nt.links.new(win_mask.outputs["Value"], win_depth.inputs[1])

    bmp_win = nt.nodes.new("ShaderNodeBump")
    bmp_win.inputs["Strength"].default_value = 0.32
    bmp_win.inputs["Distance"].default_value = 0.08
    bmp_win.location = (160, -420)
    nt.links.new(win_depth.outputs["Value"], bmp_win.inputs["Height"])
    nt.links.new(bmp_stucco.outputs["Normal"], bmp_win.inputs["Normal"])
    nt.links.new(bmp_win.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _build_roof_mat(
    bpy: Any,
    name: str,
    *,
    use_instancer: bool,
    palette_stops: list[tuple[float, tuple[float, float, float, float]]] | None = None,
    fixed_metal: float | None = None,
    fixed_rough: float | None = None,
) -> Any:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (820, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (480, 0)
    _set_spec(bsdf, 0.30)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    coords = _add_metric_object_coords(nt, use_instancer)

    if palette_stops is not None:
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        oi.location = (-1240, 420)
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (-980, 420)
        cr = ramp.color_ramp
        cr.interpolation = "LINEAR"
        while len(cr.elements) > 2:
            cr.elements.remove(cr.elements[-1])
        cr.elements[0].position = palette_stops[0][0]
        cr.elements[0].color = palette_stops[0][1]
        cr.elements[1].position = palette_stops[-1][0]
        cr.elements[1].color = palette_stops[-1][1]
        for pos, rgba in palette_stops[1:-1]:
            el = cr.elements.new(pos)
            el.color = rgba
        nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])
        base_col_sock = ramp.outputs["Color"]
    else:
        attr_r = nt.nodes.new("ShaderNodeAttribute")
        attr_r.attribute_type = "INSTANCER" if use_instancer else "GEOMETRY"
        attr_r.attribute_name = "roof_tint"
        attr_r.location = (-980, 420)
        base_col_sock = attr_r.outputs["Color"]

    if fixed_metal is not None:
        met_node = nt.nodes.new("ShaderNodeValue")
        met_node.outputs[0].default_value = float(fixed_metal)
        met_node.location = (-980, -40)
        met_sock = met_node.outputs[0]
    else:
        attr_m = nt.nodes.new("ShaderNodeAttribute")
        attr_m.attribute_type = "INSTANCER" if use_instancer else "GEOMETRY"
        attr_m.attribute_name = "roof_metal"
        attr_m.location = (-980, -40)
        met_sock = attr_m.outputs["Fac"]

    # non_metal = 1.0 - roof_metal
    non_met = nt.nodes.new("ShaderNodeMath")
    non_met.operation = "SUBTRACT"
    non_met.use_clamp = True
    non_met.inputs[0].default_value = 1.0
    non_met.location = (-740, -40)
    nt.links.new(met_sock, non_met.inputs[1])

    # Canal corrugado procedural (Wave BANDS X Scale=2.8, Distortion=0.15)
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "X"
    wave.inputs["Scale"].default_value = 2.8
    wave.inputs["Distortion"].default_value = 0.15
    wave.location = (-1040, -320)
    nt.links.new(coords, wave.inputs["Vector"])

    # Tejas solapadas (Brick 0.35 x 0.45 m, Mortar Size=0.025, Mortar Smooth=0.08)
    brk = nt.nodes.new("ShaderNodeTexBrick")
    brk.offset = 0.5
    brk.inputs["Scale"].default_value = 1.0
    brk.inputs["Brick Width"].default_value = 0.35
    brk.inputs["Row Height"].default_value = 0.45
    brk.inputs["Mortar Size"].default_value = 0.025
    brk.inputs["Mortar Smooth"].default_value = 0.08
    brk.inputs["Color1"].default_value = (0.72, 0.72, 0.72, 1.0)
    brk.inputs["Color2"].default_value = (1.00, 1.00, 1.00, 1.0)
    brk.inputs["Mortar"].default_value = (0.42, 0.42, 0.42, 1.0)
    brk.location = (-1040, -560)
    nt.links.new(coords, brk.inputs["Vector"])

    mr_tile_var = nt.nodes.new("ShaderNodeMapRange")
    mr_tile_var.clamp = True
    mr_tile_var.inputs["From Min"].default_value = 0.42
    mr_tile_var.inputs["From Max"].default_value = 1.00
    mr_tile_var.inputs["To Min"].default_value = 0.78
    mr_tile_var.inputs["To Max"].default_value = 1.14
    mr_tile_var.location = (-740, -540)
    nt.links.new(brk.outputs["Color"], mr_tile_var.inputs["Value"])

    # Macro intemperismo tropical (Noise Scale=0.20, Detail=6, Roughness=0.68 -> 0.60..1.08)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 0.20
    ns.inputs["Detail"].default_value = 6.0
    ns.inputs["Roughness"].default_value = 0.68
    ns.location = (-1040, 160)
    nt.links.new(coords, ns.inputs["Vector"])
    mr_n = nt.nodes.new("ShaderNodeMapRange")
    mr_n.clamp = True
    mr_n.inputs["From Min"].default_value = 0.25
    mr_n.inputs["From Max"].default_value = 0.78
    mr_n.inputs["To Min"].default_value = 0.60
    mr_n.inputs["To Max"].default_value = 1.08
    mr_n.location = (-780, 160)
    nt.links.new(ns.outputs["Fac"], mr_n.inputs["Value"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 4
    ao.only_local = True
    ao.inputs["Distance"].default_value = 3.2
    ao.location = (-780, 560)
    mr_ao = nt.nodes.new("ShaderNodeMapRange")
    mr_ao.clamp = True
    mr_ao.inputs["From Min"].default_value = 0.12
    mr_ao.inputs["From Max"].default_value = 0.96
    mr_ao.inputs["To Min"].default_value = 0.55
    mr_ao.inputs["To Max"].default_value = 1.0
    mr_ao.location = (-560, 560)
    nt.links.new(ao.outputs["AO"], mr_ao.inputs["Value"])

    # Aplicar variacion teja-a-teja ponderada por (1 - roof_metal)
    _, tf, tc1, tc2, to1 = _mix_rgba(nt, "MULTIPLY", (-460, 320))
    nt.links.new(non_met.outputs["Value"], tf)
    nt.links.new(base_col_sock, tc1)
    nt.links.new(mr_tile_var.outputs["Result"], tc2)

    _, nf, nc1, nc2, no1 = _mix_rgba(nt, "MULTIPLY", (-240, 320))
    nf.default_value = 0.85
    nt.links.new(to1, nc1)
    nt.links.new(mr_n.outputs["Result"], nc2)

    _, af, ac1, ac2, ao1 = _mix_rgba(nt, "MULTIPLY", (-20, 320))
    af.default_value = 0.78
    nt.links.new(no1, ac1)
    nt.links.new(mr_ao.outputs["Result"], ac2)
    nt.links.new(ao1, bsdf.inputs["Base Color"])

    # Metallic y Roughness (0.88 teja/cemento -> 0.48 zinc envejecido, modulado por noise)
    nt.links.new(met_sock, bsdf.inputs["Metallic"])
    if fixed_rough is not None:
        mr_rg_n = nt.nodes.new("ShaderNodeMapRange")
        mr_rg_n.clamp = True
        mr_rg_n.inputs["From Min"].default_value = 0.25
        mr_rg_n.inputs["From Max"].default_value = 0.78
        mr_rg_n.inputs["To Min"].default_value = max(0.32, fixed_rough - 0.12)
        mr_rg_n.inputs["To Max"].default_value = min(0.95, fixed_rough + 0.10)
        mr_rg_n.location = (180, -40)
        nt.links.new(ns.outputs["Fac"], mr_rg_n.inputs["Value"])
        nt.links.new(mr_rg_n.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        mr_rg = nt.nodes.new("ShaderNodeMapRange")
        mr_rg.clamp = True
        mr_rg.inputs["From Min"].default_value = 0.0
        mr_rg.inputs["From Max"].default_value = 1.0
        mr_rg.inputs["To Min"].default_value = 0.88
        mr_rg.inputs["To Max"].default_value = 0.48
        mr_rg.location = (-180, -60)
        nt.links.new(met_sock, mr_rg.inputs["Value"])

        mr_rns = nt.nodes.new("ShaderNodeMapRange")
        mr_rns.clamp = True
        mr_rns.inputs["From Min"].default_value = 0.25
        mr_rns.inputs["From Max"].default_value = 0.78
        mr_rns.inputs["To Min"].default_value = -0.08
        mr_rns.inputs["To Max"].default_value = 0.10
        mr_rns.location = (-180, -220)
        nt.links.new(ns.outputs["Fac"], mr_rns.inputs["Value"])

        rg_add = nt.nodes.new("ShaderNodeMath")
        rg_add.operation = "ADD"
        rg_add.use_clamp = True
        rg_add.location = (180, -80)
        nt.links.new(mr_rg.outputs["Result"], rg_add.inputs[0])
        nt.links.new(mr_rns.outputs["Result"], rg_add.inputs[1])
        nt.links.new(rg_add.outputs["Value"], bsdf.inputs["Roughness"])

    # Relieve combinado: Wave corrugado + teja solapada * (1 - roof_metal) -> Bump 0.44 / 0.05
    tile_h = nt.nodes.new("ShaderNodeMath")
    tile_h.operation = "MULTIPLY"
    tile_h.location = (-440, -480)
    nt.links.new(brk.outputs["Fac"], tile_h.inputs[0])
    nt.links.new(non_met.outputs["Value"], tile_h.inputs[1])

    h_mix = nt.nodes.new("ShaderNodeMath")
    h_mix.operation = "ADD"
    h_mix.location = (-180, -400)
    nt.links.new(wave.outputs["Fac"], h_mix.inputs[0])
    nt.links.new(tile_h.outputs["Value"], h_mix.inputs[1])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = 0.44
    bmp.inputs["Distance"].default_value = 0.05
    bmp.location = (180, -380)
    nt.links.new(h_mix.outputs["Value"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _build_eave_mat(bpy: Any, name: str = "Mat_ESE_Alero_Sombra_PBR") -> Any:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    bsdf.inputs["Roughness"].default_value = 0.88
    _set_spec(bsdf, 0.20)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-660, 0)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 3.2
    ns.inputs["Detail"].default_value = 5.0
    ns.location = (-460, 0)
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["From Min"].default_value = 0.25
    mr.inputs["From Max"].default_value = 0.78
    mr.inputs["To Min"].default_value = 0.75
    mr.inputs["To Max"].default_value = 1.15
    mr.location = (-260, 120)
    nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])

    _, mf, c1, c2, mout = _mix_rgba(nt, "MULTIPLY", (-40, 120))
    mf.default_value = 1.0
    c1.default_value = (0.085, 0.078, 0.070, 1.0)
    nt.links.new(mr.outputs["Result"], c2)
    nt.links.new(mout, bsdf.inputs["Base Color"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = 0.18
    bmp.inputs["Distance"].default_value = 0.025
    bmp.location = (-40, -140)
    nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


# ---------------------------------------------------------------------------
# Constructores BMesh para techos solidos con alero oscuro
# ---------------------------------------------------------------------------
def _add_box_mat(bm: Any, bmesh: Any, x0: float, y0: float, z0: float, x1: float, y1: float, z1: float, mat_idx: int) -> None:
    from mathutils import Matrix

    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    sx, sy, sz = max(1e-3, abs(x1 - x0)), max(1e-3, abs(y1 - y0)), max(1e-3, abs(z1 - z0))
    m = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    vset = set(res["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx


def _add_walls_prism(bm: Any, hx: float, hy: float, z0: float, z1: float, mat_wall: int = 0) -> None:
    b = [bm.verts.new((-hx, -hy, z0)), bm.verts.new((hx, -hy, z0)), bm.verts.new((hx, hy, z0)), bm.verts.new((-hx, hy, z0))]
    t = [bm.verts.new((-hx, -hy, z1)), bm.verts.new((hx, -hy, z1)), bm.verts.new((hx, hy, z1)), bm.verts.new((-hx, hy, z1))]
    for i in range(4):
        j = (i + 1) % 4
        f = bm.faces.new((b[i], b[j], t[j], t[i]))
        f.material_index = mat_wall
    f_top = bm.faces.new(t)
    f_top.material_index = mat_wall


def _add_gable_roof_solid(
    bm: Any,
    bmesh: Any,
    hx: float,
    hy: float,
    h_wall: float,
    ridge_h: float,
    ov: float,
    drop: float,
    thick: float,
    *,
    mat_wall: int = 0,
    mat_roof: int = 1,
    mat_eave: int = 2,
) -> None:
    """Techo solido a 2 aguas con cumbrera en eje X, alero saliente y cenefa oscura."""
    z_r_bot = h_wall + ridge_h - thick
    z_r_top = h_wall + ridge_h
    z_e_bot = h_wall - drop - thick
    z_e_top = h_wall - drop

    # Hastiales triangulares de muro (cerrados contra la cara interior de la cubierta)
    for sx in (-1.0, 1.0):
        x = sx * hx
        v0 = bm.verts.new((x, -hy, h_wall))
        v1 = bm.verts.new((x, hy, h_wall))
        v2 = bm.verts.new((x, 0.0, z_r_bot + 0.04))
        f = bm.faces.new((v0, v1, v2) if sx > 0 else (v1, v0, v2))
        f.material_index = mat_wall

    # Losas inclinadas (faldones sur y norte) con espesor y cenefa oscura
    rx = hx + ov
    ry = hy + ov
    for sy in (-1.0, 1.0):
        y_e = sy * ry
        pt_t = [
            bm.verts.new((-rx, y_e, z_e_top)),
            bm.verts.new((rx, y_e, z_e_top)),
            bm.verts.new((rx, 0.0, z_r_top)),
            bm.verts.new((-rx, 0.0, z_r_top)),
        ]
        pt_b = [
            bm.verts.new((-rx, y_e, z_e_bot)),
            bm.verts.new((rx, y_e, z_e_bot)),
            bm.verts.new((rx, 0.0, z_r_bot)),
            bm.verts.new((-rx, 0.0, z_r_bot)),
        ]
        ft = bm.faces.new(pt_t if sy < 0 else list(reversed(pt_t)))
        fb = bm.faces.new(list(reversed(pt_b)) if sy < 0 else pt_b)
        ft.material_index = mat_roof
        fb.material_index = mat_eave
        for i in range(4):
            j = (i + 1) % 4
            fe = bm.faces.new((pt_b[i], pt_b[j], pt_t[j], pt_t[i]))
            fe.material_index = mat_eave

    # Cumbrera visible (remate superior)
    _add_box_mat(bm, bmesh, -rx - 0.02, -0.14, z_r_top - 0.02, rx + 0.02, 0.14, z_r_top + 0.12, mat_roof)


def _add_hip_roof_solid(
    bm: Any,
    bmesh: Any,
    hx: float,
    hy: float,
    h_wall: float,
    ridge_h: float,
    ov: float,
    drop: float,
    thick: float,
    *,
    mat_roof: int = 1,
    mat_eave: int = 2,
) -> None:
    """Techo solido a 4 aguas con alero oscuro, sofito y cumbrera visible."""
    rx = hx + ov
    ry = hy + ov
    z_e_bot = h_wall - drop - thick
    z_e_top = h_wall - drop
    z_r_top = h_wall + ridge_h

    # Faldon/cenefa horizontal de alero (sobresale de las paredes)
    _add_box_mat(bm, bmesh, -rx, -ry, z_e_bot, rx, ry, z_e_top, mat_eave)

    e = [
        bm.verts.new((-rx, -ry, z_e_top)),
        bm.verts.new((rx, -ry, z_e_top)),
        bm.verts.new((rx, ry, z_e_top)),
        bm.verts.new((-rx, ry, z_e_top)),
    ]
    if rx >= ry:
        rl = max(0.35, rx - ry * 0.55)
        r0 = bm.verts.new((-rl, 0.0, z_r_top))
        r1 = bm.verts.new((rl, 0.0, z_r_top))
        faces = [
            bm.faces.new((e[0], e[1], r1, r0)),
            bm.faces.new((e[2], e[3], r0, r1)),
            bm.faces.new((e[3], e[0], r0)),
            bm.faces.new((e[1], e[2], r1)),
        ]
        _add_box_mat(bm, bmesh, -rl - 0.05, -0.14, z_r_top - 0.04, rl + 0.05, 0.14, z_r_top + 0.10, mat_roof)
    else:
        rl = max(0.35, ry - rx * 0.55)
        r0 = bm.verts.new((0.0, -rl, z_r_top))
        r1 = bm.verts.new((0.0, rl, z_r_top))
        faces = [
            bm.faces.new((e[1], e[2], r1, r0)),
            bm.faces.new((e[3], e[0], r0, r1)),
            bm.faces.new((e[0], e[1], r0)),
            bm.faces.new((e[2], e[3], r1)),
        ]
        _add_box_mat(bm, bmesh, -0.14, -rl - 0.05, z_r_top - 0.04, 0.14, rl + 0.05, z_r_top + 0.10, mat_roof)
    for f in faces:
        f.material_index = mat_roof


def _replace_obj_mesh(bpy: Any, bmesh: Any, obj: Any, bm: Any, mats: list[Any]) -> None:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    old_me = obj.data
    me = bpy.data.meshes.new(f"{obj.name}_L104_Tmp")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = False
    me.update()
    base_name = old_me.name if old_me is not None else f"{obj.name}_Mesh"
    obj.data = me
    if old_me is not None and old_me.users == 0:
        bpy.data.meshes.remove(old_me)
    me.name = base_name


def _rebuild_archetypes_ese(bpy: Any, bmesh: Any, mats: list[Any]) -> list[dict[str, Any]]:
    col_tpl = bpy.data.collections.get("_Tpl_Ciudad_ESE_Inst")
    if col_tpl is None:
        raise RuntimeError("No existe la coleccion _Tpl_Ciudad_ESE_Inst")
    sorted_names = tuple(sorted(o.name for o in col_tpl.objects))
    assert sorted_names == EXPECTED_ARCHETYPES, f"Orden inesperado en _Tpl_Ciudad_ESE_Inst: {sorted_names}"

    stats: list[dict[str, Any]] = []
    specs = {
        "ESE_Bld_00_Casa_Zinc_1P": (8.5, 7.0, 3.4, "gable00"),
        "ESE_Bld_01_Casa_Teja_1P": (9.0, 8.0, 3.6, "hip01"),
        "ESE_Bld_02_Casa_Platabanda_1P": (9.5, 8.5, 3.5, "hip02"),
        "ESE_Bld_03_Casa_Platabanda_2P": (9.5, 8.5, 6.5, "hip03"),
        "ESE_Bld_04_Casa_Alargada_1P": (12.5, 6.5, 3.5, "gable04"),
        "ESE_Bld_05_Townhouse_2P": (12.0, 6.5, 6.4, "hip05"),
        "ESE_Bld_06_Bloque_Res_4P": (22.0, 12.0, 13.5, "block06"),
        "ESE_Bld_07_Comercial_Cuadro": (20.0, 18.0, 7.2, "hip07"),
        "ESE_Bld_08_Galpon_Modulo": (26.7, 15.7, 8.0, "galpon08"),
        "ESE_Bld_09_Barrio_Far": (9.5, 8.0, 3.8, "gable09"),
    }

    for nm in EXPECTED_ARCHETYPES:
        o = bpy.data.objects[nm]
        w, l, h, kind = specs[nm]
        hx, hy = 0.5 * w, 0.5 * l
        bm = bmesh.new()
        _add_walls_prism(bm, hx, hy, -0.5, h, mat_wall=0)

        if kind == "gable00":
            _add_gable_roof_solid(bm, bmesh, hx, hy, h, 2.15, 0.50, 0.22, 0.14)
            # Pequeno porche delantero 2.6 x 1.2 m
            _add_box_mat(bm, bmesh, -1.3, hy, h - 0.85, 1.3, hy + 1.2, h - 0.70, 1)
            _add_box_mat(bm, bmesh, -1.3, hy, h - 0.90, 1.3, hy + 1.2, h - 0.85, 2)
            for px in (-1.15, 1.15):
                _add_box_mat(bm, bmesh, px - 0.09, hy + 1.02, -0.2, px + 0.09, hy + 1.2, h - 0.85, 2)
        elif kind == "hip01":
            _add_hip_roof_solid(bm, bmesh, hx, hy, h, 2.45, 0.55, 0.25, 0.16)
        elif kind == "hip02":
            _add_hip_roof_solid(bm, bmesh, hx, hy, h, 2.20, 0.48, 0.20, 0.15)
        elif kind == "hip03":
            _add_hip_roof_solid(bm, bmesh, hx, hy, h, 2.40, 0.55, 0.24, 0.16)
            _add_box_mat(bm, bmesh, -hx - 0.18, -hy - 0.18, 3.21, hx + 0.18, hy + 0.18, 3.39, 2)
        elif kind == "gable04":
            _add_gable_roof_solid(bm, bmesh, hx, hy, h, 2.10, 0.50, 0.22, 0.14)
            # Porche lateral ligero
            _add_box_mat(bm, bmesh, -2.2, hy, h - 0.85, 2.2, hy + 1.15, h - 0.70, 1)
            _add_box_mat(bm, bmesh, -2.2, hy, h - 0.90, 2.2, hy + 1.15, h - 0.85, 2)
            for px in (-2.05, 0.0, 2.05):
                _add_box_mat(bm, bmesh, px - 0.08, hy + 0.99, -0.2, px + 0.08, hy + 1.15, h - 0.85, 2)
        elif kind == "hip05":
            _add_hip_roof_solid(bm, bmesh, hx, hy, h, 2.25, 0.50, 0.22, 0.15)
            _add_box_mat(bm, bmesh, -hx - 0.18, -hy - 0.18, 3.11, hx + 0.18, hy + 0.18, 3.29, 2)
        elif kind == "block06":
            # Franjas de losa cada 3.2 m (mat_idx=2)
            for zl in (3.2, 6.4, 9.6):
                _add_box_mat(bm, bmesh, -hx - 0.18, -hy - 0.18, zl - 0.09, hx + 0.18, hy + 0.18, zl + 0.09, 2)
            # Cornisa superior saliente (ov=0.45 m, mat_idx=2) + parapeto con albardilla oscura (mat_idx=1)
            _add_box_mat(bm, bmesh, -hx - 0.45, -hy - 0.45, h - 0.25, hx + 0.45, hy + 0.45, h + 0.10, 2)
            _add_box_mat(bm, bmesh, -hx - 0.15, -hy - 0.15, h + 0.10, hx + 0.15, hy + 0.15, h + 0.65, 0)
            _add_box_mat(bm, bmesh, -hx - 0.25, -hy - 0.25, h + 0.65, hx + 0.25, hy + 0.25, h + 0.80, 1)
            # Losa cubierta interna + caseta ascensor/escalera con techo inclinado (6.0 x 5.0 x 2.8 m)
            _add_box_mat(bm, bmesh, -hx + 0.20, -hy + 0.20, h + 0.05, hx - 0.20, hy - 0.20, h + 0.25, 1)
            _add_walls_prism(bm, 3.0, 2.5, h + 0.10, h + 2.80, mat_wall=0)
            _add_gable_roof_solid(bm, bmesh, 3.0, 2.5, h + 2.80, 0.95, 0.35, 0.12, 0.12)
        elif kind == "hip07":
            _add_hip_roof_solid(bm, bmesh, hx, hy, h, 2.30, 0.55, 0.22, 0.18)
        elif kind == "galpon08":
            _add_gable_roof_solid(bm, bmesh, hx, hy, h, 2.90, 0.55, 0.20, 0.16)
            # Monitor de ventilacion en cumbrera (16.0 x 2.4 x 0.85 m)
            z_mon_b = h + 2.72
            _add_box_mat(bm, bmesh, -8.0, -1.0, z_mon_b, 8.0, 1.0, z_mon_b + 0.65, 2)
            _add_gable_roof_solid(bm, bmesh, 8.0, 1.2, z_mon_b + 0.65, 0.55, 0.25, 0.08, 0.10, mat_wall=2, mat_roof=1, mat_eave=2)
        elif kind == "gable09":
            _add_gable_roof_solid(bm, bmesh, hx, hy, h, 1.90, 0.42, 0.18, 0.13)

        _replace_obj_mesh(bpy, bmesh, o, bm, mats)
        stats.append({"name": nm, "verts": len(o.data.vertices), "polys": len(o.data.polygons)})
    return stats


def _is_convex_ccw_quad(pts: list[tuple[float, float]]) -> bool:
    if len(pts) != 4:
        return False
    for i in range(4):
        ax, ay = pts[i]
        bx, by = pts[(i + 1) % 4]
        cx, cy = pts[(i + 2) % 4]
        cross = (bx - ax) * (cy - by) - (by - ay) * (cx - bx)
        if cross <= 1e-4:
            return False
    return True


def _rebuild_hero_extruidos(bpy: Any, bmesh: Any, mats: list[Any], rng: np.random.Generator) -> dict[str, Any]:
    from mathutils import Vector
    from mathutils.geometry import tessellate_polygon

    hero_list = json.loads(HERO_JSON.read_text(encoding="utf-8"))
    o_hero = bpy.data.objects.get("CiudadESE_Hero_Extruidos")
    if o_hero is None:
        raise RuntimeError("No existe CiudadESE_Hero_Extruidos")

    bm = bmesh.new()
    face_wall_col: list[tuple[float, float, float, float]] = []
    face_roof_col: list[tuple[float, float, float, float]] = []
    face_met_val: list[float] = []

    def _add_face(verts: list[Any], mat_idx: int, wc: tuple[float, float, float, float], rc: tuple[float, float, float, float], rm: float) -> Any:
        try:
            f = bm.faces.new(verts)
        except ValueError:
            return None
        f.material_index = mat_idx
        f._l104_wc = wc  # type: ignore[attr-defined]
        return f

    # Usar diccionario por indice de cara temporal mediante CustomData no; asignar en orden de face_data map
    # Mejor: guardar en lista paralela usando un layer int `l104_rec`
    rec_layer = bm.faces.layers.int.new("l104_rec")
    rec_wc: list[tuple[float, float, float, float]] = []
    rec_rc: list[tuple[float, float, float, float]] = []
    rec_rm: list[float] = []

    def _nf(verts: list[Any], mat_idx: int, ri: int) -> Any:
        try:
            f = bm.faces.new(verts)
        except ValueError:
            return None
        f.material_index = mat_idx
        f[rec_layer] = ri
        return f

    n_quads = 0
    n_complex = 0
    n_monitors = 0
    flat_hero_polys: list[list[tuple[float, float]]] = []

    for rec in hero_list:
        pts_in = [(float(p[0]), float(p[1])) for p in rec["poly"]]
        pts_raw: list[tuple[float, float]] = []
        for p in pts_in:
            if not pts_raw or math.hypot(p[0] - pts_raw[-1][0], p[1] - pts_raw[-1][1]) > 1e-3:
                pts_raw.append(p)
        if len(pts_raw) >= 2 and math.hypot(pts_raw[0][0] - pts_raw[-1][0], pts_raw[0][1] - pts_raw[-1][1]) <= 1e-3:
            pts_raw.pop()
        if len(pts_raw) < 3:
            continue
        if poly_area_signed_2d(pts_raw) < 0.0:
            pts_raw.reverse()
        h = float(rec["h_m"])

        # Asignar colores calibrados no-blancos por edificio
        wc = tuple(float(v) for v in _pick_wall_colors(rng, 1)[0])
        is_ind = h >= 8.2 or float(rec.get("l", 0.0)) >= 32.0
        if is_ind:
            r_specs = [(0.36, ROOF_IND_CEMENTO), (0.26, ROOF_IND_ACEROLIT_ROJO), (0.22, ROOF_IND_GALV), (0.16, ROOF_IND_AZUL_VERDE)]
        else:
            r_specs = [(0.55, ROOF_TEJA), (0.27, ROOF_CEMENTO), (0.10, ROOF_ZINC), (0.08, ROOF_ACEROLIT)]
        r_arr, m_arr = _sample_roof_pool(rng, r_specs, 1)
        rc = tuple(float(v) for v in r_arr[0])
        rm = float(m_arr[0])
        ri = len(rec_wc)
        rec_wc.append(wc)
        rec_rc.append(rc)
        rec_rm.append(rm)

        m = len(pts_raw)
        bot = [bm.verts.new((x, y, -0.5)) for x, y in pts_raw]
        top = [bm.verts.new((x, y, h)) for x, y in pts_raw]
        for i in range(m):
            j = (i + 1) % m
            _nf([bot[i], bot[j], top[j], top[i]], 0, ri)

        if m == 4 and _is_convex_ccw_quad(pts_raw):
            n_quads += 1
            lens = [math.hypot(pts_raw[(i + 1) % 4][0] - pts_raw[i][0], pts_raw[(i + 1) % 4][1] - pts_raw[i][1]) for i in range(4)]
            # Par de lados largos: (0, 2) o (1, 3)
            if (lens[0] + lens[2]) >= (lens[1] + lens[3]):
                l_idx0, l_idx1 = 0, 2
                s_idx0, s_idx1 = 1, 3
                short_span = 0.5 * (lens[1] + lens[3])
            else:
                l_idx0, l_idx1 = 1, 3
                s_idx0, s_idx1 = 0, 2
                short_span = 0.5 * (lens[0] + lens[2])

            ridge_h = min(2.8, max(1.5, 0.22 * short_span))
            # Puntos medios de los 2 lados cortos definen el eje de cumbrera
            m0 = (0.5 * (pts_raw[s_idx0][0] + pts_raw[(s_idx0 + 1) % 4][0]), 0.5 * (pts_raw[s_idx0][1] + pts_raw[(s_idx0 + 1) % 4][1]))
            m1 = (0.5 * (pts_raw[s_idx1][0] + pts_raw[(s_idx1 + 1) % 4][0]), 0.5 * (pts_raw[s_idx1][1] + pts_raw[(s_idx1 + 1) % 4][1]))
            dx_r, dy_r = m1[0] - m0[0], m1[1] - m0[1]
            ln_r = max(1e-4, math.hypot(dx_r, dy_r))
            ux, uy = dx_r / ln_r, dy_r / ln_r
            vx, vy = -uy, ux  # perpendicular al eje de cumbrera

            # Tapa superior del prisma (cierre bajo cubierta con 2 triangulos deterministicos)
            _nf([top[0], top[1], top[2]], 0, ri)
            _nf([top[0], top[2], top[3]], 0, ri)

            # Hastiales triangulares sobre ambos lados cortos
            r0_v = bm.verts.new((m0[0], m0[1], h + ridge_h - 0.14))
            r1_v = bm.verts.new((m1[0], m1[1], h + ridge_h - 0.14))
            _nf([top[s_idx0], top[(s_idx0 + 1) % 4], r0_v], 0, ri)
            _nf([top[s_idx1], top[(s_idx1 + 1) % 4], r1_v], 0, ri)

            # Losa de techo a 2 aguas con alero 0.40 m y caida -0.18 m (thickness=0.16 m)
            ov, drop, thick = 0.40, 0.18, 0.16
            # Extremos de cumbrera extendidos ov
            rm0_e = (m0[0] - ux * ov, m0[1] - uy * ov)
            rm1_e = (m1[0] + ux * ov, m1[1] + uy * ov)
            # Esquinas del quad en orden consistente respecto a (m0 -> m1):
            # Lado largo 0: pts[l_idx0] -> pts[l_idx0+1] ; lado largo 1: pts[l_idx1] -> pts[l_idx1+1]
            for s_side in (l_idx0, l_idx1):
                pa = pts_raw[s_side]
                pb = pts_raw[(s_side + 1) % 4]
                # Asegurar que pa esta cerca de m0 y pb cerca de m1
                if math.hypot(pa[0] - m0[0], pa[1] - m0[1]) > math.hypot(pb[0] - m0[0], pb[1] - m0[1]):
                    pa, pb = pb, pa
                # Normal exterior perpendicular al eje de cumbrera
                mid_s = (0.5 * (pa[0] + pb[0]), 0.5 * (pa[1] + pb[1]))
                side_sign = 1.0 if ((mid_s[0] - m0[0]) * vx + (mid_s[1] - m0[1]) * vy) >= 0.0 else -1.0
                ea = (pa[0] - ux * ov + side_sign * vx * ov, pa[1] - uy * ov + side_sign * vy * ov)
                eb = (pb[0] + ux * ov + side_sign * vx * ov, pb[1] + uy * ov + side_sign * vy * ov)

                vt = [
                    bm.verts.new((ea[0], ea[1], h - drop)),
                    bm.verts.new((eb[0], eb[1], h - drop)),
                    bm.verts.new((rm1_e[0], rm1_e[1], h + ridge_h)),
                    bm.verts.new((rm0_e[0], rm0_e[1], h + ridge_h)),
                ]
                vb = [
                    bm.verts.new((ea[0], ea[1], h - drop - thick)),
                    bm.verts.new((eb[0], eb[1], h - drop - thick)),
                    bm.verts.new((rm1_e[0], rm1_e[1], h + ridge_h - thick)),
                    bm.verts.new((rm0_e[0], rm0_e[1], h + ridge_h - thick)),
                ]
                if side_sign < 0:
                    _nf(vt, 1, ri)
                    _nf(list(reversed(vb)), 2, ri)
                else:
                    _nf(list(reversed(vt)), 1, ri)
                    _nf(vb, 2, ri)
                for k in range(4):
                    kn = (k + 1) % 4
                    _nf([vb[k], vb[kn], vt[kn], vt[k]], 2, ri)
            _ = face_wall_col, face_roof_col, face_met_val
        else:
            n_complex += 1
            flat_hero_polys.append(pts_raw)
            # Cornisa/parapeto oscuro saliente por segmento (sin auto-intersecciones en esquinas agudas)
            for i in range(m):
                j = (i + 1) % m
                ax, ay = pts_raw[i]
                bx, by = pts_raw[j]
                edx, edy = bx - ax, by - ay
                eln = max(1e-4, math.hypot(edx, edy))
                nx_out, ny_out = edy / eln, -edx / eln  # CCW outward normal
                off = 0.22
                c0 = (ax + nx_out * off, ay + ny_out * off)
                c1 = (bx + nx_out * off, by + ny_out * off)
                cb = [
                    bm.verts.new((ax, ay, h - 0.10)), bm.verts.new((bx, by, h - 0.10)),
                    bm.verts.new((c1[0], c1[1], h - 0.10)), bm.verts.new((c0[0], c0[1], h - 0.10)),
                ]
                ct = [
                    bm.verts.new((ax, ay, h + 0.45)), bm.verts.new((bx, by, h + 0.45)),
                    bm.verts.new((c1[0], c1[1], h + 0.45)), bm.verts.new((c0[0], c0[1], h + 0.45)),
                ]
                _nf(ct, 2, ri)
                _nf(list(reversed(cb)), 2, ri)
                for k in range(4):
                    kn = (k + 1) % 4
                    _nf([cb[k], cb[kn], ct[kn], ct[k]], 2, ri)

            # Losa cubierta triangulada por teselacion 2D exacta (evita puentes en patios concavos)
            tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in pts_raw]])
            outside_cnt = 0
            for a, b, c in tris:
                pa, pb, pc = pts_raw[a], pts_raw[b], pts_raw[c]
                cross = (pb[0] - pa[0]) * (pc[1] - pa[1]) - (pb[1] - pa[1]) * (pc[0] - pa[0])
                if abs(cross) < 1e-6:
                    continue
                tri_verts = [top[a], top[b], top[c]] if cross > 0.0 else [top[a], top[c], top[b]]
                cx_t = (pa[0] + pb[0] + pc[0]) / 3.0
                cy_t = (pa[1] + pb[1] + pc[1]) / 3.0
                if not point_in_poly_2d(cx_t, cy_t, pts_raw):
                    outside_cnt += 1
                _nf(tri_verts, 1, ri)
            assert outside_cnt == 0, f"Triangulos fuera del poligono hero: {outside_cnt}"

            # Volumen superior tipo cubierta/monitor inclinado si h <= 10.5 y centroide dentro
            cx = sum(p[0] for p in pts_raw) / m
            cy = sum(p[1] for p in pts_raw) / m
            if h <= 10.5 and point_in_poly_2d(cx, cy, pts_raw):
                # Calcular OBB ligero del poligono y comprobar que sus 4 esquinas estan dentro
                arr = np.array(pts_raw, dtype=np.float64)
                centered = arr - np.array([cx, cy])
                cov = np.cov(centered.T)
                evals, evecs = np.linalg.eigh(cov)
                maj = evecs[:, np.argmax(evals)]
                mnr = np.array([-maj[1], maj[0]])
                u_p = centered @ maj
                v_p = centered @ mnr
                hl = max(2.2, 0.28 * float(u_p.max() - u_p.min()))
                hw = max(1.8, 0.28 * float(v_p.max() - v_p.min()))
                corners = [
                    (cx + sx * hl * maj[0] + sy * hw * mnr[0], cy + sx * hl * maj[1] + sy * hw * mnr[1])
                    for sx, sy in ((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0))
                ]
                if all(point_in_poly_2d(qx, qy, pts_raw) for qx, qy in corners):
                    n_monitors += 1
                    mb = [bm.verts.new((qx, qy, h)) for qx, qy in corners]
                    mt = [bm.verts.new((qx, qy, h + 1.15)) for qx, qy in corners]
                    for k in range(4):
                        kn = (k + 1) % 4
                        _nf([mb[k], mb[kn], mt[kn], mt[k]], 2, ri)
                    r_end0 = bm.verts.new((cx - hl * maj[0], cy - hl * maj[1], h + 1.85))
                    r_end1 = bm.verts.new((cx + hl * maj[0], cy + hl * maj[1], h + 1.85))
                    _nf([mt[0], mt[1], r_end1, r_end0], 1, ri)
                    _nf([mt[2], mt[3], r_end0, r_end1], 1, ri)
                    _nf([mt[3], mt[0], r_end0], 2, ri)
                    _nf([mt[1], mt[2], r_end1], 2, ri)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    # Asegurar que las caras de cubierta apunten hacia +Z si alguna quedo invertida
    for f in bm.faces:
        if f.material_index == 1 and f.normal.z < -0.1:
            f.normal_flip()

    bm.faces.ensure_lookup_table()
    old_me = o_hero.data
    me = bpy.data.meshes.new("CiudadESE_Hero_Extruidos_L104_Tmp")
    bm.to_mesh(me)
    bm.free()

    # Copiar colores CORNER desde layer int `l104_rec`
    rec_attr = me.attributes.get("l104_rec")
    n_loops = len(me.loops)
    w_arr = np.ones((n_loops, 4), dtype=np.float32)
    r_arr = np.ones((n_loops, 4), dtype=np.float32)
    m_arr_l = np.zeros(n_loops, dtype=np.float32)
    if rec_attr is not None:
        rec_ids = np.empty(len(me.polygons), dtype=np.int32)
        rec_attr.data.foreach_get("value", rec_ids)
        rec_wc_np = np.array(rec_wc, dtype=np.float32)
        rec_rc_np = np.array(rec_rc, dtype=np.float32)
        rec_rm_np = np.array(rec_rm, dtype=np.float32)
        for pi, p in enumerate(me.polygons):
            ri_p = int(rec_ids[pi])
            if 0 <= ri_p < len(rec_wc):
                ls = p.loop_start
                lt = ls + p.loop_total
                w_arr[ls:lt] = rec_wc_np[ri_p]
                r_arr[ls:lt] = rec_rc_np[ri_p]
                m_arr_l[ls:lt] = rec_rm_np[ri_p]
        me.attributes.remove(rec_attr)

    me.attributes.new("wall_tint", "FLOAT_COLOR", "CORNER").data.foreach_set("color", w_arr.ravel())
    me.attributes.new("roof_tint", "FLOAT_COLOR", "CORNER").data.foreach_set("color", r_arr.ravel())
    me.attributes.new("roof_metal", "FLOAT", "CORNER").data.foreach_set("value", m_arr_l)
    for m_mat in mats:
        me.materials.append(m_mat)
    for p in me.polygons:
        p.use_smooth = False
    me.update()

    base_name = old_me.name if old_me is not None else "CiudadESE_Hero_Extruidos_Mesh"
    o_hero.data = me
    if old_me is not None and old_me.users == 0:
        bpy.data.meshes.remove(old_me)
    me.name = base_name

    return {
        "hero_count": len(hero_list),
        "quads_gable": n_quads,
        "complex_cornice": n_complex,
        "complex_monitors": n_monitors,
        "verts": len(me.vertices),
        "polys": len(me.polygons),
        "wall_max_lin": round(float(w_arr[:, :3].max()), 4),
        "roof_max_lin": round(float(r_arr[:, :3].max()), 4),
        "flat_hero_polys": flat_hero_polys,
    }


def _recolor_tejido_and_filter_rooftops(
    bpy: Any,
    flat_hero_polys: list[list[tuple[float, float]]],
    rng: np.random.Generator,
) -> dict[str, Any]:
    o_pts = bpy.data.objects.get("CiudadESE_Tejido_Pts")
    if o_pts is None or o_pts.type != "MESH":
        raise RuntimeError("No existe CiudadESE_Tejido_Pts")
    me = o_pts.data
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    xyz = co.reshape(n, 3)

    idx = np.empty(n, dtype=np.int32)
    me.attributes["inst_idx"].data.foreach_get("value", idx)

    wt_new = _pick_wall_colors(rng, n)
    rt_new, rm_new = _pick_roof_by_idx(rng, idx)

    me.attributes["wall_tint"].data.foreach_set("color", wt_new.ravel())
    me.attributes["roof_tint"].data.foreach_set("color", rt_new.ravel())
    me.attributes["roof_metal"].data.foreach_set("value", rm_new)
    me.update()

    # Filtrar CiudadESE_DetallesAzotea_Pts sobre casas inclinadas (idx in {0,1,2,3,4,5,9})
    rooftop_stats = {"before": 0, "after": 0, "removed": 0}
    o_rf = bpy.data.objects.get("CiudadESE_DetallesAzotea_Pts")
    if o_rf is not None and o_rf.type == "MESH" and len(o_rf.data.vertices) > 0:
        mr = o_rf.data
        nr = len(mr.vertices)
        rooftop_stats["before"] = nr
        rco = np.empty(nr * 3, dtype=np.float32)
        mr.vertices.foreach_get("co", rco)
        rxyz = rco.reshape(nr, 3)

        pitched_mask = np.isin(idx, [0, 1, 2, 3, 4, 5, 9])
        flat_mask = np.isin(idx, [6, 7, 8])
        pxy_pitched = xyz[pitched_mask, :2]
        pxy_flat = xyz[flat_mask, :2]

        # Grid espacial 12 m para consulta rapida
        def _build_grid(pts2: np.ndarray, cell: float = 12.0) -> dict[tuple[int, int], list[tuple[float, float]]]:
            g: dict[tuple[int, int], list[tuple[float, float]]] = {}
            for p in pts2:
                k = (int(math.floor(float(p[0]) / cell)), int(math.floor(float(p[1]) / cell)))
                g.setdefault(k, []).append((float(p[0]), float(p[1])))
            return g

        def _has_near(grid: dict[tuple[int, int], list[tuple[float, float]]], x: float, y: float, r: float, cell: float = 12.0) -> bool:
            gx, gy = int(math.floor(x / cell)), int(math.floor(y / cell))
            r2 = r * r
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for qx, qy in grid.get((gx + dx, gy + dy), ()):
                        if (qx - x) ** 2 + (qy - y) ** 2 <= r2:
                            return True
            return False

        g_pitched = _build_grid(pxy_pitched)
        g_flat = _build_grid(pxy_flat)
        hero_bboxes = [
            (min(p[0] for p in hp), max(p[0] for p in hp), min(p[1] for p in hp), max(p[1] for p in hp), hp)
            for hp in flat_hero_polys
        ]

        keep_idx: list[int] = []
        for i in range(nr):
            rx, ry = float(rxyz[i, 0]), float(rxyz[i, 1])
            near_pitched = _has_near(g_pitched, rx, ry, 6.0)
            if not near_pitched:
                keep_idx.append(i)
                continue
            on_flat_block = _has_near(g_flat, rx, ry, 10.0)
            on_flat_hero = any(
                x0 <= rx <= x1 and y0 <= ry <= y1 and point_in_poly_2d(rx, ry, hp)
                for x0, x1, y0, y1, hp in hero_bboxes
            )
            if on_flat_block or on_flat_hero:
                keep_idx.append(i)

        removed = nr - len(keep_idx)
        rooftop_stats["after"] = len(keep_idx)
        rooftop_stats["removed"] = removed
        if removed > 0:
            saved_attrs: list[tuple[str, str, str, list[Any]]] = []
            for attr in mr.attributes:
                if attr.domain != "POINT" or attr.name.startswith(".") or attr.name == "position":
                    continue
                dt = attr.data_type
                if dt in ("FLOAT", "INT", "INT8", "BOOLEAN"):
                    saved_attrs.append((attr.name, dt, "value", [attr.data[i].value for i in keep_idx]))
                elif dt == "FLOAT_VECTOR":
                    saved_attrs.append((attr.name, dt, "vector", [c for i in keep_idx for c in tuple(attr.data[i].vector)]))
                elif dt == "FLOAT2":
                    saved_attrs.append((attr.name, dt, "vector", [c for i in keep_idx for c in tuple(attr.data[i].vector)[:2]]))
                elif dt in ("FLOAT_COLOR", "BYTE_COLOR"):
                    saved_attrs.append((attr.name, dt, "color", [c for i in keep_idx for c in tuple(attr.data[i].color)]))
            coords_keep = [tuple(rxyz[i]) for i in keep_idx]
            old_mr = mr
            me_name = mr.name
            new_mr = bpy.data.meshes.new(f"{me_name}_L104_Tmp")
            new_mr.from_pydata(coords_keep, [], [])
            for aname, dt, prop, vals in saved_attrs:
                na = new_mr.attributes.new(aname, dt, "POINT")
                if vals:
                    na.data.foreach_set(prop, vals)
            new_mr.update()
            o_rf.data = new_mr
            if old_mr.users == 0:
                bpy.data.meshes.remove(old_mr)
            new_mr.name = me_name

    return {
        "tejido_count": n,
        "wall_median_lin": [round(float(v), 4) for v in np.median(wt_new[:, :3], axis=0)],
        "wall_max_lin": round(float(wt_new[:, :3].max()), 4),
        "roof_median_lin": [round(float(v), 4) for v in np.median(rt_new[:, :3], axis=0)],
        "roof_max_lin": round(float(rt_new[:, :3].max()), 4),
        "rooftop_details": rooftop_stats,
    }


def _upgrade_ent50k(bpy: Any, bmesh: Any) -> dict[str, Any]:
    mats_done: list[str] = []
    # Paredes Ent50k alineadas a paleta no-blanca [0.15..0.32] + ventanas Mortar Size=0.72
    ent_wall_palettes = {
        "Mat_Ent50k_Pared_Casa": [
            (0.00, (0.155, 0.150, 0.145, 1.0)),
            (0.28, (0.270, 0.200, 0.120, 1.0)),
            (0.54, (0.240, 0.110, 0.065, 1.0)),
            (0.76, (0.210, 0.200, 0.180, 1.0)),
            (1.00, (0.300, 0.255, 0.185, 1.0)),
        ],
        "Mat_Ent50k_Pared_Urbana2P": [
            (0.00, (0.180, 0.175, 0.165, 1.0)),
            (0.32, (0.285, 0.220, 0.135, 1.0)),
            (0.60, (0.160, 0.200, 0.230, 1.0)),
            (0.82, (0.260, 0.155, 0.105, 1.0)),
            (1.00, (0.310, 0.270, 0.210, 1.0)),
        ],
        "Mat_Ent50k_Pared_Apto": [
            (0.00, (0.195, 0.190, 0.180, 1.0)),
            (0.35, (0.295, 0.245, 0.180, 1.0)),
            (0.68, (0.230, 0.210, 0.185, 1.0)),
            (1.00, (0.260, 0.145, 0.095, 1.0)),
        ],
    }
    for mn, stops in ent_wall_palettes.items():
        if mn in bpy.data.materials and mn not in LOCKED_MATERIALS:
            _build_wall_mat(bpy, mn, use_instancer=False, palette_stops=stops, win_noise_lo=0.44, win_noise_hi=0.54)
            mats_done.append(mn)

    ent_roof_specs = {
        "Mat_Ent50k_Techo_Terracota": (
            [
                (0.00, (0.18, 0.050, 0.025, 1.0)),
                (0.50, (0.24, 0.075, 0.035, 1.0)),
                (1.00, (0.28, 0.090, 0.042, 1.0)),
            ],
            0.00,
            0.86,
        ),
        "Mat_Ent50k_Techo_Concreto": (
            [
                (0.00, (0.10, 0.10, 0.095, 1.0)),
                (0.50, (0.14, 0.138, 0.13, 1.0)),
                (1.00, (0.18, 0.175, 0.165, 1.0)),
            ],
            0.00,
            0.90,
        ),
        "Mat_Ent50k_Techo_Zinc": (
            [
                (0.00, (0.13, 0.135, 0.145, 1.0)),
                (0.55, (0.18, 0.185, 0.195, 1.0)),
                (1.00, (0.22, 0.14, 0.095, 1.0)),
            ],
            0.52,
            0.54,
        ),
    }
    for mn, (stops, met, rg) in ent_roof_specs.items():
        if mn in bpy.data.materials and mn not in LOCKED_MATERIALS:
            _build_roof_mat(bpy, mn, use_instancer=False, palette_stops=stops, fixed_metal=met, fixed_rough=rg)
            mats_done.append(mn)

    # Reconstruir Ent50k_Bld_2_Urbana2P con techo a 4 aguas (+2.2 m, ov=0.50 m)
    rebuilt_arch = False
    o_u2 = bpy.data.objects.get("Ent50k_Bld_2_Urbana2P")
    if o_u2 is not None and o_u2.type == "MESH":
        mw = bpy.data.materials.get("Mat_Ent50k_Pared_Urbana2P")
        mr = bpy.data.materials.get("Mat_Ent50k_Techo_Terracota") or bpy.data.materials.get("Mat_Ent50k_Techo_Concreto")
        me_eave = bpy.data.materials.get("Mat_ESE_Alero_Sombra_PBR")
        bm = bmesh.new()
        _add_walls_prism(bm, 5.5, 4.5, -2.5, 6.2, mat_wall=0)
        _add_box_mat(bm, bmesh, -5.68, -4.68, 3.05, 5.68, 4.68, 3.22, 2)
        _add_hip_roof_solid(bm, bmesh, 5.5, 4.5, 6.2, 2.20, 0.50, 0.22, 0.16, mat_roof=1, mat_eave=2)
        _replace_obj_mesh(bpy, bmesh, o_u2, bm, [mw, mr, me_eave])
        rebuilt_arch = True

    return {"mats_updated": mats_done, "rebuilt_ent50k_bld_2": rebuilt_arch}


# ---------------------------------------------------------------------------
# Previews locales opcionales (en memoria, sin ensuciar el .blend guardado)
# ---------------------------------------------------------------------------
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
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.texture_limit_render = "512"
    scene.render.image_settings.file_format = "PNG"
    scene.render.use_persistent_data = True

    cam_data = bpy.data.cameras.new("_L104_Preview_Cam_Data")
    cam_obj = bpy.data.objects.new("_L104_Preview_Cam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    views = [
        ("preview_C2_full.png", (-95.0, 48.0, 44.0), (75.0, -25.0, 6.0), 26.0, 1280, 720),
        ("preview_C2_band_zoom.png", (-95.0, 48.0, 44.0), (900.0, -340.0, 12.0), 75.0, 1600, 520),
        ("preview_C2_closeup_barrio.png", (420.0, -100.0, 58.0), (780.0, -320.0, 6.0), 35.0, 1280, 720),
    ]
    out_info: list[dict[str, Any]] = []
    for fname, loc, tgt, lens, rx, ry in views:
        t0 = time.time()
        cam_obj.location = Vector(loc)
        direction = Vector(tgt) - Vector(loc)
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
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
        print(f"[PREVIEW_L104] {fname} ({rx}x{ry}) {out_info[-1]['elapsed_s']}s", flush=True)
    return out_info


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
    locked_pre = _locked_mat_signatures(bpy)
    cesped_pre = _snapshot_single_mat(bpy, "Ext_Cesped_PBR")
    baer_1022_pre = _snapshot_single_mat(bpy, "Ext_Acera_Concreto_Losas_BAER_1022")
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

    rng = np.random.default_rng(20261239)

    # 1D: Shaders ESE (+0.00 MB VRAM)
    mat_w_inst = _build_wall_mat(bpy, "Mat_ESE_Muro_Urbano_PBR", use_instancer=True)
    mat_r_inst = _build_roof_mat(bpy, "Mat_ESE_Techo_Satelital_PBR", use_instancer=True)
    mat_w_hero = _build_wall_mat(bpy, "Mat_ESE_Hero_Muro_PBR", use_instancer=False)
    mat_r_hero = _build_roof_mat(bpy, "Mat_ESE_Hero_Techo_PBR", use_instancer=False)
    mat_eave = _build_eave_mat(bpy, "Mat_ESE_Alero_Sombra_PBR")

    # 1A: 10 arquetipos _Tpl_Ciudad_ESE_Inst
    arch_stats = _rebuild_archetypes_ese(bpy, bmesh, [mat_w_inst, mat_r_inst, mat_eave])

    # 1B: Hero extruidos
    hero_stats = _rebuild_hero_extruidos(bpy, bmesh, [mat_w_hero, mat_r_hero, mat_eave], rng)
    flat_hero_polys = hero_stats.pop("flat_hero_polys")

    # 1C: Recolor Tejido_Pts + filtro DetallesAzotea_Pts
    tejido_stats = _recolor_tejido_and_filter_rooftops(bpy, flat_hero_polys, rng)

    # 1D.4: Ent50k coherencia
    ent50k_stats = _upgrade_ent50k(bpy, bmesh)

    # Purgar solo datablocks huerfanos de mallas reemplazadas (sin tocar imagenes ni materiales locked)
    bpy.context.view_layer.update()

    # Snapshots y aserciones post-edicion
    fp_post = _facade_fingerprint(bpy)
    locked_post = _locked_mat_signatures(bpy)
    cesped_post = _snapshot_single_mat(bpy, "Ext_Cesped_PBR")
    baer_1022_post = _snapshot_single_mat(bpy, "Ext_Acera_Concreto_Losas_BAER_1022")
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

    assert fp_pre == fp_post, "ABORTADO: fachadas modificadas."
    assert locked_pre == locked_post, "ABORTADO: LOCKED_MATERIALS modificados."
    assert cesped_pre == cesped_post, "ABORTADO: Ext_Cesped_PBR modificado."
    assert baer_1022_pre == baer_1022_post, "ABORTADO: Ext_Acera_Concreto_Losas_BAER_1022 modificado."
    assert max_mw_delta < 1e-6, f"ABORTADO: matrix_world protegida alterada ({max_mw_delta})."
    assert len(m3_veh_post) == len(m3_veh_pre) == 14, f"ABORTADO: M3_Vehiculo_Via_* = {len(m3_veh_post)} (esperado 14)."
    assert respaldo_post == respaldo_pre == 143, f"ABORTADO: 07_Respaldo_Interior_Temporal = {respaldo_post}."
    assert twr_pre == twr_post, "ABORTADO: switch dual TWR alterado."
    assert len(imgs_new) == 0, f"ABORTADO: imagenes nuevas detectadas: {imgs_new}"
    assert not subsurf_bad, f"ABORTADO: SUBSURF >= 2 detectado: {subsurf_bad}"
    assert not realize_bad, f"ABORTADO: RealizeInstances detectado: {realize_bad}"

    rel_remap = not bool(args.no_relative_remap)
    saved = safe_save_blend(bpy, out_p, compress=True, relative_remap=rel_remap)

    previews: list[dict[str, Any]] = []
    if args.preview_dir:
        previews = _render_local_previews(bpy, Path(args.preview_dir).resolve())

    report = {
        "schema_version": "1.0",
        "phase": "L10.4_CIUDAD_ESE_ENT50K",
        "blender_version": bpy.app.version_string,
        "input_blend": str(in_p),
        "output_blend": str(saved),
        "output_mb": round(saved.stat().st_size / 1048576.0, 2),
        "relative_remap": rel_remap,
        "archetypes_rebuilt": arch_stats,
        "hero_extruidos": hero_stats,
        "tejido_pts": tejido_stats,
        "ent50k": ent50k_stats,
        "integrity": {
            "facade_intact": True,
            "locked_mats_intact": True,
            "cesped_intact": True,
            "baer_1022_intact": True,
            "max_protected_matrix_delta": max_mw_delta,
            "m3_vehiculos_count": len(m3_veh_post),
            "respaldo_count": respaldo_post,
            "twr_dual_preserved": True,
            "new_images_count": len(imgs_new),
            "subsurf_ge2_count": len(subsurf_bad),
            "realize_instances_count": len(realize_bad),
        },
        "previews": previews,
        "elapsed_s": round(time.time() - t0, 2),
    }
    rep_p.parent.mkdir(parents=True, exist_ok=True)
    rep_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[L10_4_CIUDAD_ESE_OK] out={saved.name} ({report['output_mb']} MB) | "
        f"arch={len(arch_stats)} hero={hero_stats['hero_count']} "
        f"(quads={hero_stats['quads_gable']}, complex={hero_stats['complex_cornice']}, mon={hero_stats['complex_monitors']}) | "
        f"tejido={tejido_stats['tejido_count']} rf_rm={tejido_stats['rooftop_details']['removed']} | "
        f"new_imgs=0 | {report['elapsed_s']}s",
        flush=True,
    )
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="L10.4: Upgrade arquitectonico y cromatico de Ciudad ESE y Ent50k.")
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--report-json", required=True)
    ap.add_argument("--relative-remap", dest="no_relative_remap", action="store_false", help="Mantiene relative_remap=True (default).")
    ap.add_argument("--no-relative-remap", dest="no_relative_remap", action="store_true", help="Desactiva relative_remap (para previews desempaquetados).")
    ap.add_argument("--preview-dir", default="", help="Si se indica, renderiza 3 vistas locales Cycles CPU 24 spp.")
    ap.add_argument("--blender", default="")
    ap.add_argument("--worker", action="store_true")
    ap.set_defaults(no_relative_remap=False)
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
    if args.no_relative_remap:
        cmd.append("--no-relative-remap")
    if args.preview_dir:
        cmd.extend(["--preview-dir", str(Path(args.preview_dir).resolve())])
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    raise SystemExit(main())
