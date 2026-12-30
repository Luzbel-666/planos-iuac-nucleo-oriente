#!/usr/bin/env python3
"""
scripts/realismo/aplicar_hiperrealismo_l8_weathering_y_contexto.py

Capa idempotente de hiperrealismo L8 (0 MB texturas extra), compatible con
Blender 3.6.23 LTS y 4.5.9 LTS. Todos los nodos creados usan prefijo `IUAC_L8_`.

NUNCA modifica ninguno de los 9 LOCKED_MATERIALS, ni Ext_Cesped_PBR, ni
BAER_Losas_Brick_Map_1022 / Brick Texture de Ext_Acera_Concreto_Losas_BAER_1022.

Capas:
  1. Azotea Terracota (`Membrana_Azotea_Rojo_Terracota_PBR`): juntas de solape
     cada 1.00 m en World XY (TexBrick -> Bump 0.14, 0.008) + decoloracion solar
     (Noise 0.18 + AO 0.85, samples=8 -> Multiply 0.22 + Roughness 0.38..0.88).
  2. Edificios de contexto blancos (`Mat_Ent50k_*`, `Mat_AnexoSVBC_*`,
     `Mat_INTB_Galpon_*`): tonos urbanos venezolanos por Object Info Random,
     ventanas procedurales 3.2x2.8 m (~25% vidrio oscuro), techos con humedad/oxido
     y suciedad vertical en base Z=0.0..0.75 m.
  3. Micro-detalle procedural en Ortofoto y Terrenos (`Mat_M4_Terreno_IUAC_z19_PBR`,
     `Mat_Suelo_Terroso_PolyHaven_SVBC`, `M3_Grama_Silvestre`): Noise 1.8/14.0 +
     Voronoi 35.0 (+-10% Base Color, Roughness 0.68..0.96, Bump 0.18, 0.02).
  4. Vidrios arquitectonicos (7 mats): Bump <= 0.012, Noise Scale 0.45 Detail 1.5,
     y rama Light Path Is Shadow Ray -> Transparent BSDF blanco.
  5. ShaderNodeBevel selectivo (0.007 m, samples=4) en 9 materiales hero (si no
     tienen BEVEL previo).

Uso:
  blender -b --factory-startup <in.blend> --python-exit-code 1 \
    --python scripts/realismo/aplicar_hiperrealismo_l8_weathering_y_contexto.py -- \
    --output <out.blend> --report-json <json>
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import bpy

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import safe_save_blend  # noqa: E402

PREFIX = "IUAC_L8_"
LOCKED_MATERIALS = frozenset({
    "Pared_Estuco_Azul_Aviacion",
    "Int_Terrazzo_PB_Gris",
    "Int_Azul_Liso_PB",
    "Int_Techo_Blanco_Mate",
    "Int_Pared_Blanca_Satin",
    "Int_Zocalo_Gris_Medio",
    "Int_Terrazzo_Escalera_Claro",
    "Int_Gris_Tablero_Medio",
    "Int_Metal_Oscuro",
})
EXCLUDED_ALWAYS = frozenset({"Ext_Cesped_PBR"})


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


def _snapshot_mat_sig(mat: Any) -> dict[str, Any] | str:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return "MISSING"
    nt = mat.node_tree
    bsdf = _get_bsdf(mat)
    binfo: dict[str, Any] = {}
    if bsdf is not None:
        for sn in ("Base Color", "Roughness", "Metallic", "Clearcoat", "Coat Weight", "Normal"):
            s = bsdf.inputs.get(sn)
            if s is None:
                continue
            if s.is_linked:
                lk = s.links[0]
                binfo[sn] = f"LINK:{lk.from_node.name}({lk.from_node.type}).{lk.from_socket.name}"
            elif sn == "Base Color":
                binfo[sn] = [round(float(x), 4) for x in s.default_value]
            elif sn != "Normal":
                binfo[sn] = round(float(s.default_value), 4)
    return {
        "bsdf": binfo,
        "node_count": len(nt.nodes),
        "link_count": len(nt.links),
        "images": sorted(n.image.name for n in nt.nodes if n.type == "TEX_IMAGE" and n.image is not None),
    }


def _cleanup_l8_nodes(mat: Any) -> None:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return
    nt = mat.node_tree
    if not any(n.name.startswith(PREFIX) for n in nt.nodes):
        return
    # Re-enlazar pass-throughs IUAC_L8_ si existen
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and getattr(n, "is_active_output", True)), None)
    if out is not None and out.inputs["Surface"].is_linked:
        top = out.inputs["Surface"].links[0].from_node
        if top.name == f"{PREFIX}ShadowMix" and top.inputs[1].is_linked:
            nt.links.new(top.inputs[1].links[0].from_socket, out.inputs["Surface"])
    # Restaurar cadenas de bsdf si vienen de IUAC_L8_
    bsdf = _get_bsdf(mat)
    if bsdf is not None:
        for nm, sock_in_names, target_name in (
            (f"{PREFIX}Bevel", ("Normal",), "Normal"),
            (f"{PREFIX}RoofBump", ("Normal",), "Normal"),
            (f"{PREFIX}TerrBump", ("Normal",), "Normal"),
            (f"{PREFIX}RoofRoughMix", (2, "A", "To Min"), "Roughness"),
            (f"{PREFIX}TerrRoughMix", (2, "A", "To Min"), "Roughness"),
            (f"{PREFIX}CtxRoughMix", (2, "A", "To Min"), "Roughness"),
            (f"{PREFIX}RoofColorMul", (6, "Color1", "A"), "Base Color"),
            (f"{PREFIX}TerrColorMul", (6, "Color1", "A"), "Base Color"),
            (f"{PREFIX}CtxGrimeMul", (6, "Color1", "A"), "Base Color"),
        ):
            nd = nt.nodes.get(nm)
            if nd is None:
                continue
            tgt = bsdf.inputs.get(target_name)
            if tgt is None or not tgt.is_linked or tgt.links[0].from_node != nd:
                continue
            for key in sock_in_names:
                s = nd.inputs[key] if isinstance(key, int) and key < len(nd.inputs) else nd.inputs.get(str(key))
                if s is not None and s.is_linked:
                    nt.links.new(s.links[0].from_socket, tgt)
                    break
    for n in list(nt.nodes):
        if n.name.startswith(PREFIX):
            nt.nodes.remove(n)


def _upgrade_terracotta_roof(mat: Any) -> bool:
    bsdf = _get_bsdf(mat)
    if bsdf is None or mat.name in LOCKED_MATERIALS:
        return False
    nt = mat.node_tree
    _cleanup_l8_nodes(mat)
    bx, by = bsdf.location.x, bsdf.location.y

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = f"{PREFIX}RoofGeom"
    geom.location = (bx - 1150, by - 260)

    # Juntas de solape de manto asfaltico cada 1.00 m en World XY
    brk = nt.nodes.new("ShaderNodeTexBrick")
    brk.name = f"{PREFIX}RoofBrick"
    brk.offset = 0.0
    brk.inputs["Scale"].default_value = 1.0
    brk.inputs["Row Height"].default_value = 1.0
    brk.inputs["Brick Width"].default_value = 10.0
    brk.inputs["Mortar Size"].default_value = 0.012
    brk.inputs["Mortar Smooth"].default_value = 0.35
    brk.location = (bx - 820, by - 420)
    nt.links.new(geom.outputs["Position"], brk.inputs["Vector"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.name = f"{PREFIX}RoofBump"
    bmp.inputs["Strength"].default_value = 0.14
    bmp.inputs["Distance"].default_value = 0.008
    bmp.location = (bx - 420, by - 420)
    nt.links.new(brk.outputs["Fac"], bmp.inputs["Height"])
    if bsdf.inputs["Normal"].is_linked:
        nt.links.new(bsdf.inputs["Normal"].links[0].from_socket, bmp.inputs["Normal"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    # Decoloracion solar + polvo/agua seca
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.name = f"{PREFIX}RoofNoise"
    ns.inputs["Scale"].default_value = 0.18
    ns.inputs["Detail"].default_value = 6.0
    ns.inputs["Roughness"].default_value = 0.62
    ns.location = (bx - 820, by + 260)
    nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.name = f"{PREFIX}RoofAO"
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.85
    ao.location = (bx - 620, by + 120)

    _, cf, cc1, cc2, cout = _mix_rgba(nt, "MULTIPLY", (bx - 300, by + 260), f"{PREFIX}RoofColorMul")
    cf.default_value = 0.22
    bc_in = bsdf.inputs["Base Color"]
    if bc_in.is_linked:
        nt.links.new(bc_in.links[0].from_socket, cc1)
    else:
        cc1.default_value = tuple(bc_in.default_value)
    nt.links.new(ao.outputs["Color"], cc2)
    nt.links.new(cout, bc_in)

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.name = f"{PREFIX}RoofRoughRng"
    mr_r.clamp = True
    mr_r.inputs["To Min"].default_value = 0.38
    mr_r.inputs["To Max"].default_value = 0.88
    mr_r.location = (bx - 560, by - 140)
    nt.links.new(ns.outputs["Fac"], mr_r.inputs["Value"])
    rg_in = bsdf.inputs["Roughness"]
    if rg_in.is_linked:
        _, rf, r1, r2, rout = _mix_float(nt, (bx - 300, by - 140), f"{PREFIX}RoofRoughMix")
        rf.default_value = 0.45
        nt.links.new(rg_in.links[0].from_socket, r1)
        nt.links.new(mr_r.outputs["Result"], r2)
        nt.links.new(rout, rg_in)
    else:
        nt.links.new(mr_r.outputs["Result"], rg_in)
    return True


def _upgrade_context_buildings() -> list[str]:
    done: list[str] = []

    # 1. Mat_Ent50k_Pared_Casa: 5 tonos urbanos venezolanos + ventanas procedurales 3.2x2.8 m
    m_casa = bpy.data.materials.get("Mat_Ent50k_Pared_Casa")
    if m_casa and m_casa.use_nodes and m_casa.name not in LOCKED_MATERIALS:
        _cleanup_l8_nodes(m_casa)
        nt = m_casa.node_tree
        bsdf = _get_bsdf(m_casa)
        if bsdf is not None:
            bx, by = bsdf.location.x, bsdf.location.y
            oi = nt.nodes.new("ShaderNodeObjectInfo")
            oi.name = f"{PREFIX}CasaObjInfo"
            oi.location = (bx - 960, by + 300)
            ramp = nt.nodes.new("ShaderNodeValToRGB")
            ramp.name = f"{PREFIX}CasaToneRamp"
            ramp.location = (bx - 740, by + 300)
            els = ramp.color_ramp.elements
            els[0].position = 0.0
            els[0].color = (0.82, 0.79, 0.73, 1.0)  # blanco calido
            els[1].position = 1.0
            els[1].color = (0.64, 0.45, 0.36, 1.0)  # terracota desaturado
            e1 = els.new(0.25)
            e1.color = (0.78, 0.72, 0.60, 1.0)  # crema palido
            e2 = els.new(0.50)
            e2.color = (0.72, 0.62, 0.44, 1.0)  # ocre suave
            e3 = els.new(0.75)
            e3.color = (0.58, 0.59, 0.58, 1.0)  # gris cemento
            nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])

            geom = nt.nodes.new("ShaderNodeNewGeometry")
            geom.name = f"{PREFIX}CasaGeom"
            geom.location = (bx - 1160, by - 80)
            sep = nt.nodes.new("ShaderNodeSeparateXYZ")
            sep.name = f"{PREFIX}CasaSep"
            sep.location = (bx - 980, by - 80)
            comb = nt.nodes.new("ShaderNodeCombineXYZ")
            comb.name = f"{PREFIX}CasaComb"
            comb.location = (bx - 820, by - 80)
            add_xy = nt.nodes.new("ShaderNodeMath")
            add_xy.name = f"{PREFIX}CasaAddXY"
            add_xy.operation = "ADD"
            add_xy.location = (bx - 900, by + 60)
            nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])
            nt.links.new(sep.outputs["X"], add_xy.inputs[0])
            nt.links.new(sep.outputs["Y"], add_xy.inputs[1])
            nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
            nt.links.new(sep.outputs["Z"], comb.inputs["Y"])

            brk = nt.nodes.new("ShaderNodeTexBrick")
            brk.name = f"{PREFIX}CasaWinBrick"
            brk.offset = 0.0
            brk.inputs["Scale"].default_value = 1.0
            brk.inputs["Brick Width"].default_value = 3.2
            brk.inputs["Row Height"].default_value = 2.8
            brk.inputs["Mortar Size"].default_value = 0.38
            brk.inputs["Mortar Smooth"].default_value = 0.05
            brk.location = (bx - 640, by - 80)
            nt.links.new(comb.outputs["Vector"], brk.inputs["Vector"])

            # Solo ~25% de fachadas muestran vidrio oscuro reflectivo
            cmp_win = nt.nodes.new("ShaderNodeMath")
            cmp_win.name = f"{PREFIX}CasaWinGate"
            cmp_win.operation = "LESS_THAN"
            cmp_win.inputs[1].default_value = 0.25
            cmp_win.location = (bx - 640, by + 120)
            nt.links.new(oi.outputs["Random"], cmp_win.inputs[0])

            inv_brk = nt.nodes.new("ShaderNodeMath")
            inv_brk.name = f"{PREFIX}CasaWinInv"
            inv_brk.operation = "SUBTRACT"
            inv_brk.use_clamp = True
            inv_brk.inputs[0].default_value = 1.0
            inv_brk.location = (bx - 460, by - 40)
            nt.links.new(brk.outputs["Fac"], inv_brk.inputs[1])

            win_mask = nt.nodes.new("ShaderNodeMath")
            win_mask.name = f"{PREFIX}CasaWinMask"
            win_mask.operation = "MULTIPLY"
            win_mask.use_clamp = True
            win_mask.location = (bx - 320, by + 40)
            nt.links.new(inv_brk.outputs["Value"], win_mask.inputs[0])
            nt.links.new(cmp_win.outputs["Value"], win_mask.inputs[1])

            _, wf, wc1, wc2, wout = _mix_rgba(nt, "MIX", (bx - 160, by + 220), f"{PREFIX}CtxGrimeMul")
            nt.links.new(win_mask.outputs["Value"], wf)
            nt.links.new(ramp.outputs["Color"], wc1)
            wc2.default_value = (0.03, 0.04, 0.05, 1.0)
            nt.links.new(wout, bsdf.inputs["Base Color"])

            _, rf, r1, r2, rout = _mix_float(nt, (bx - 160, by - 40), f"{PREFIX}CtxRoughMix")
            nt.links.new(win_mask.outputs["Value"], rf)
            r1.default_value = 0.78
            r2.default_value = 0.08
            nt.links.new(rout, bsdf.inputs["Roughness"])

            spec_sock = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
            if spec_sock is not None and not spec_sock.is_linked:
                spec_sock.default_value = 0.60
            done.append(m_casa.name)

    # 2. Techos de contexto: manchas de humedad/grava/oxido (Roughness 0.55..0.90)
    for rname in ("Mat_Ent50k_Techo_Concreto", "Mat_Ent50k_Techo_Zinc", "Mat_AnexoSVBC_Techo_Blanco", "Mat_AnexoSVBC_Techo_Oscuro", "Mat_INTB_Galpon_Techo_Corrugado_2K"):
        mat = bpy.data.materials.get(rname)
        bsdf = _get_bsdf(mat)
        if bsdf is None or rname in LOCKED_MATERIALS:
            continue
        _cleanup_l8_nodes(mat)
        nt = mat.node_tree
        bx, by = bsdf.location.x, bsdf.location.y
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}TRoofGeom"
        geom.location = (bx - 960, by + 160)
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        oi.name = f"{PREFIX}TRoofOI"
        oi.location = (bx - 960, by + 340)
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.name = f"{PREFIX}TRoofNoise"
        ns.inputs["Scale"].default_value = 0.25
        ns.inputs["Detail"].default_value = 6.0
        ns.inputs["Roughness"].default_value = 0.68
        ns.location = (bx - 740, by + 160)
        nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])

        mr_c = nt.nodes.new("ShaderNodeMapRange")
        mr_c.name = f"{PREFIX}TRoofColRng"
        mr_c.clamp = True
        mr_c.inputs["To Min"].default_value = 0.68
        mr_c.inputs["To Max"].default_value = 1.06
        mr_c.location = (bx - 520, by + 240)
        nt.links.new(ns.outputs["Fac"], mr_c.inputs["Value"])

        _, cf, cc1, cc2, cout = _mix_rgba(nt, "MULTIPLY", (bx - 280, by + 240), f"{PREFIX}CtxGrimeMul")
        cf.default_value = 0.45
        bc_in = bsdf.inputs["Base Color"]
        if bc_in.is_linked:
            nt.links.new(bc_in.links[0].from_socket, cc1)
        else:
            cc1.default_value = tuple(bc_in.default_value)
        nt.links.new(mr_c.outputs["Result"], cc2)
        nt.links.new(cout, bc_in)

        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.name = f"{PREFIX}TRoofRoughRng"
        mr_r.clamp = True
        mr_r.inputs["To Min"].default_value = 0.55
        mr_r.inputs["To Max"].default_value = 0.90
        mr_r.location = (bx - 520, by - 100)
        nt.links.new(ns.outputs["Fac"], mr_r.inputs["Value"])
        rg_in = bsdf.inputs["Roughness"]
        if rg_in.is_linked:
            _, rf, r1, r2, rout = _mix_float(nt, (bx - 280, by - 100), f"{PREFIX}CtxRoughMix")
            rf.default_value = 0.50
            nt.links.new(rg_in.links[0].from_socket, r1)
            nt.links.new(mr_r.outputs["Result"], r2)
            nt.links.new(rout, rg_in)
        else:
            nt.links.new(mr_r.outputs["Result"], rg_in)
        done.append(rname)

    # 3. Suciedad vertical en base Z=0.0..0.75 m para muros anexos y galpones
    for wname in ("Mat_AnexoSVBC_Muro_Crema", "Mat_INTB_Galpon_Muro_Concreto_2K"):
        mat = bpy.data.materials.get(wname)
        bsdf = _get_bsdf(mat)
        if bsdf is None or wname in LOCKED_MATERIALS:
            continue
        _cleanup_l8_nodes(mat)
        nt = mat.node_tree
        bx, by = bsdf.location.x, bsdf.location.y
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}WallGeom"
        geom.location = (bx - 960, by + 260)
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep.name = f"{PREFIX}WallSepZ"
        sep.location = (bx - 760, by + 320)
        nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])
        mr_z = nt.nodes.new("ShaderNodeMapRange")
        mr_z.name = f"{PREFIX}WallZRng"
        mr_z.clamp = True
        mr_z.inputs["From Min"].default_value = 0.0
        mr_z.inputs["From Max"].default_value = 0.75
        mr_z.inputs["To Min"].default_value = 1.0
        mr_z.inputs["To Max"].default_value = 0.0
        mr_z.location = (bx - 560, by + 320)
        nt.links.new(sep.outputs["Z"], mr_z.inputs["Value"])
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.name = f"{PREFIX}WallNoise"
        ns.inputs["Scale"].default_value = 2.2
        ns.inputs["Detail"].default_value = 6.0
        ns.location = (bx - 760, by + 120)
        nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
        mul = nt.nodes.new("ShaderNodeMath")
        mul.name = f"{PREFIX}WallMask"
        mul.operation = "MULTIPLY"
        mul.use_clamp = True
        mul.location = (bx - 380, by + 260)
        nt.links.new(mr_z.outputs["Result"], mul.inputs[0])
        nt.links.new(ns.outputs["Fac"], mul.inputs[1])

        _, cf, cc1, cc2, cout = _mix_rgba(nt, "MULTIPLY", (bx - 180, by + 260), f"{PREFIX}CtxGrimeMul")
        nt.links.new(mul.outputs["Value"], cf)
        bc_in = bsdf.inputs["Base Color"]
        if bc_in.is_linked:
            nt.links.new(bc_in.links[0].from_socket, cc1)
        else:
            cc1.default_value = tuple(bc_in.default_value)
        cc2.default_value = (0.88, 0.86, 0.82, 1.0)
        nt.links.new(cout, bc_in)

        rg_in = bsdf.inputs["Roughness"]
        if rg_in.is_linked:
            _, rf, r1, r2, rout = _mix_float(nt, (bx - 180, by - 100), f"{PREFIX}CtxRoughMix")
            nt.links.new(mul.outputs["Value"], rf)
            nt.links.new(rg_in.links[0].from_socket, r1)
            r2.default_value = 0.92
            nt.links.new(rout, rg_in)
        done.append(wname)

    return done


def _upgrade_terrain_micro_detail() -> list[str]:
    done: list[str] = []
    for mn in ("Mat_M4_Terreno_IUAC_z19_PBR", "Mat_Suelo_Terroso_PolyHaven_SVBC", "M3_Grama_Silvestre"):
        if mn in LOCKED_MATERIALS or mn in EXCLUDED_ALWAYS:
            continue
        mat = bpy.data.materials.get(mn)
        bsdf = _get_bsdf(mat)
        if bsdf is None:
            continue
        _cleanup_l8_nodes(mat)
        nt = mat.node_tree
        bx, by = bsdf.location.x, bsdf.location.y

        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}TerrGeom"
        geom.location = (bx - 1160, by - 260)

        n1 = nt.nodes.new("ShaderNodeTexNoise")
        n1.name = f"{PREFIX}TerrNoise1"
        n1.inputs["Scale"].default_value = 1.8
        n1.inputs["Detail"].default_value = 5.0
        n1.location = (bx - 920, by - 160)
        nt.links.new(geom.outputs["Position"], n1.inputs["Vector"])

        n2 = nt.nodes.new("ShaderNodeTexNoise")
        n2.name = f"{PREFIX}TerrNoise2"
        n2.inputs["Scale"].default_value = 14.0
        n2.inputs["Detail"].default_value = 6.0
        n2.location = (bx - 920, by - 360)
        nt.links.new(geom.outputs["Position"], n2.inputs["Vector"])

        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.name = f"{PREFIX}TerrVoronoi"
        vor.inputs["Scale"].default_value = 35.0
        vor.location = (bx - 920, by - 560)
        nt.links.new(geom.outputs["Position"], vor.inputs["Vector"])

        add_m = nt.nodes.new("ShaderNodeMath")
        add_m.name = f"{PREFIX}TerrMixH"
        add_m.operation = "MULTIPLY_ADD"
        add_m.inputs[1].default_value = 0.5
        add_m.location = (bx - 680, by - 360)
        nt.links.new(n2.outputs["Fac"], add_m.inputs[0])
        nt.links.new(vor.outputs["Distance"], add_m.inputs[2])

        # Base Color +-10%
        mr_c = nt.nodes.new("ShaderNodeMapRange")
        mr_c.name = f"{PREFIX}TerrColRng"
        mr_c.clamp = True
        mr_c.inputs["To Min"].default_value = 0.90
        mr_c.inputs["To Max"].default_value = 1.10
        mr_c.location = (bx - 520, by + 220)
        nt.links.new(n1.outputs["Fac"], mr_c.inputs["Value"])
        _, cf, cc1, cc2, cout = _mix_rgba(nt, "MULTIPLY", (bx - 280, by + 220), f"{PREFIX}TerrColorMul")
        cf.default_value = 0.65
        bc_in = bsdf.inputs["Base Color"]
        if bc_in.is_linked:
            nt.links.new(bc_in.links[0].from_socket, cc1)
        else:
            cc1.default_value = tuple(bc_in.default_value)
        nt.links.new(mr_c.outputs["Result"], cc2)
        nt.links.new(cout, bc_in)

        # Roughness organico 0.68..0.96
        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.name = f"{PREFIX}TerrRoughRng"
        mr_r.clamp = True
        mr_r.inputs["To Min"].default_value = 0.68
        mr_r.inputs["To Max"].default_value = 0.96
        mr_r.location = (bx - 520, by - 120)
        nt.links.new(n1.outputs["Fac"], mr_r.inputs["Value"])
        rg_in = bsdf.inputs["Roughness"]
        if rg_in.is_linked:
            _, rf, r1, r2, rout = _mix_float(nt, (bx - 280, by - 120), f"{PREFIX}TerrRoughMix")
            rf.default_value = 0.40
            nt.links.new(rg_in.links[0].from_socket, r1)
            nt.links.new(mr_r.outputs["Result"], r2)
            nt.links.new(rout, rg_in)
        else:
            nt.links.new(mr_r.outputs["Result"], rg_in)

        # Bump fino 0.18 / 0.02
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.name = f"{PREFIX}TerrBump"
        bmp.inputs["Strength"].default_value = 0.18
        bmp.inputs["Distance"].default_value = 0.02
        bmp.location = (bx - 280, by - 400)
        nt.links.new(add_m.outputs["Value"], bmp.inputs["Height"])
        if bsdf.inputs["Normal"].is_linked:
            nt.links.new(bsdf.inputs["Normal"].links[0].from_socket, bmp.inputs["Normal"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
        done.append(mn)
    return done


def _upgrade_architectural_glass() -> list[str]:
    targets = (
        "Vidrio_Reflectivo_Azul_Oscuro",
        "Vidrio_Loggia_Oscuro_Reflectivo",
        "Mat_INTB_Aerocentro_Vidrio",
        "Vidrio_ATC_Cabina_TWR",
        "PB_Vidrio_Ahumado_Reflejante",
        "Mat_ARFF_Vidrio_Oscuro",
        "M4_SENIAT_Vidrio_Marquesina",
    )
    done: list[str] = []
    for gn in targets:
        mat = bpy.data.materials.get(gn)
        if mat is None or not mat.use_nodes or mat.node_tree is None:
            continue
        _cleanup_l8_nodes(mat)
        nt = mat.node_tree
        # Reducir ondulación Bump <= 0.012 y Noise Scale=0.45 Detail=1.5
        for nd in nt.nodes:
            if nd.type == "BUMP":
                cur = float(nd.inputs["Strength"].default_value)
                if cur > 0.012:
                    nd.inputs["Strength"].default_value = 0.012
                if nd.inputs["Height"].is_linked and nd.inputs["Height"].links[0].from_node.type == "TEX_NOISE":
                    ns = nd.inputs["Height"].links[0].from_node
                    ns.inputs["Scale"].default_value = 0.45
                    ns.inputs["Detail"].default_value = 1.5
        # Garantizar rama Light Path -> Is Shadow Ray -> Transparent BSDF blanco
        if not any(n.type == "LIGHT_PATH" for n in nt.nodes):
            out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and getattr(n, "is_active_output", True)), None)
            if out is None:
                out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
            if out is not None and out.inputs["Surface"].is_linked:
                orig_surf = out.inputs["Surface"].links[0].from_socket
                lp = nt.nodes.new("ShaderNodeLightPath")
                lp.name = f"{PREFIX}ShadowLP"
                lp.location = (out.location.x - 360, out.location.y + 220)
                tr = nt.nodes.new("ShaderNodeBsdfTransparent")
                tr.name = f"{PREFIX}ShadowTransp"
                tr.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
                tr.location = (out.location.x - 340, out.location.y - 120)
                mx = nt.nodes.new("ShaderNodeMixShader")
                mx.name = f"{PREFIX}ShadowMix"
                mx.location = (out.location.x - 140, out.location.y + 40)
                nt.links.new(lp.outputs["Is Shadow Ray"], mx.inputs["Fac"])
                nt.links.new(orig_surf, mx.inputs[1])
                nt.links.new(tr.outputs["BSDF"], mx.inputs[2])
                nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])
        done.append(gn)
    return done


def _apply_selective_bevels() -> list[str]:
    targets = (
        "Amarillo_Brocal_Vial",
        "Ext_Acera_Concreto_Losas",
        "Ext_Acera_Concreto_Losas_BAER_1022",
        "BAER_Concreto_Lavado_Calido",
        "Concreto_Alero_Gris_Claro",
        "Rojo_Institucional_BAER_TWR",
        "Comedor_Estuco_Blanco_Fachada",
        "RecP_Concreto_Panel",
        "PB_RecP_Estuco_Pedroso_Renovado",
    )
    done: list[str] = []
    for mn in targets:
        if mn in LOCKED_MATERIALS:
            continue
        mat = bpy.data.materials.get(mn)
        bsdf = _get_bsdf(mat)
        if bsdf is None:
            continue
        nt = mat.node_tree
        if any(n.type == "BEVEL" for n in nt.nodes):
            continue
        # Preservar intacto BAER_Losas_Brick_Map_1022 y Brick Texture; solo encadenar Bevel al socket Normal
        bev = nt.nodes.new("ShaderNodeBevel")
        bev.name = f"{PREFIX}Bevel"
        bev.samples = 4
        bev.inputs["Radius"].default_value = 0.007
        bev.location = (bsdf.location.x - 160, bsdf.location.y - 340)
        if bsdf.inputs["Normal"].is_linked:
            nt.links.new(bsdf.inputs["Normal"].links[0].from_socket, bev.inputs["Normal"])
        nt.links.new(bev.outputs["Normal"], bsdf.inputs["Normal"])
        done.append(mn)
    return done


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Hiperrealismo L8 weathering y contexto (0 MB texturas extra).")
    ap.add_argument("--output", default="", help="Salida opcional (si vacio, guarda atomico sobre filepath abierto si no protegido).")
    ap.add_argument("--report-json", default="")
    args = ap.parse_args(argv)

    t0 = time.time()
    in_path = Path(bpy.data.filepath).resolve() if bpy.data.filepath else None
    out_path = Path(args.output).resolve() if args.output else in_path
    if out_path is None:
        raise RuntimeError("Se requiere --output o un archivo .blend abierto.")

    locked_before = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    cesped_before = _snapshot_mat_sig(bpy.data.materials.get("Ext_Cesped_PBR"))

    roof_ok = _upgrade_terracotta_roof(bpy.data.materials.get("Membrana_Azotea_Rojo_Terracota_PBR"))
    ctx_done = _upgrade_context_buildings()
    terr_done = _upgrade_terrain_micro_detail()
    glass_done = _upgrade_architectural_glass()
    bevels_done = _apply_selective_bevels()

    locked_after = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = {nm: {"b": locked_before[nm], "a": locked_after[nm]} for nm in LOCKED_MATERIALS if locked_before[nm] != locked_after[nm]}
    assert not locked_diffs, f"LOCKED_MATERIALS_MUTATED: {json.dumps(locked_diffs)}"
    assert cesped_before == _snapshot_mat_sig(bpy.data.materials.get("Ext_Cesped_PBR")), "Ext_Cesped_PBR mutated!"

    baer_mat = bpy.data.materials.get("Ext_Acera_Concreto_Losas_BAER_1022")
    assert baer_mat and baer_mat.node_tree.nodes.get("BAER_Losas_Brick_Map_1022"), "BAER_Losas_Brick_Map_1022 lost!"

    saved = safe_save_blend(bpy, out_path, compress=True)
    rep = {
        "output_blend": str(saved),
        "blender_version": bpy.app.version_string,
        "elapsed_s": round(time.time() - t0, 2),
        "roof_upgraded": roof_ok,
        "context_buildings": ctx_done,
        "terrain_micro_detail": terr_done,
        "glass_upgraded": glass_done,
        "bevels_added": bevels_done,
        "locked_mats_intact": True,
        "ext_cesped_intact": True,
        "baer_1022_intact": True,
    }
    if args.report_json:
        rp = Path(args.report_json).resolve()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[L8_WEATHER] OK -> {saved.name} | roof={roof_ok} ctx={len(ctx_done)} "
        f"terr={len(terr_done)} glass={len(glass_done)} bevels={len(bevels_done)} | {rep['elapsed_s']}s",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
