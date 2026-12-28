#!/usr/bin/env python3
"""
scripts/realismo/reconstruir_banos_norte_pb_este.py

Reconstruye de forma 100% idempotente los Baños Norte de PB Ala Este
(`PB_Ala_Este_02B_Integrada` -> subcoleccion `PB_Bano_Norte_Original`) fiel al
croquis confirmado por el usuario (`media_1798368611520_ffc1fc1e.png`), a las
fotos reales `71–74.png` y a la renovación aprobada (techo modular sano + LEDs
y mobiliario 100% basado en Collection Instances):
  - Pasillo de acceso (`71.png`) en borde OESTE (`X[19.00, 20.12]`, `Y[28.52, 31.15]`):
    paredes blancas hasta Z=2.52 m + cornisa + plenum superior blanco/gris (CERO verde)
    + cielo raso modular blanco con rejilla T y panel LED empotrado 60x60.
  - Vestibulo distribuidor (`X[19.00, 20.12]`, `Y[31.15, 32.65]`):
    marco negro Sur (`Y=31.15`), marco negro Norte (`Y=32.65` -> Baño Oeste `74.png`),
    marco negro Este (`X=20.18`, `Y[31.30, 32.20]` -> Baño Este `72–73.png`).
  - Mampara divisoria blanca CURVA (separa Baño Oeste y Baño Este):
    recta Este (`Y=32.65..32.79`, `X[20.12, 22.12]`) + curva suave 90° Norte
    (`R_out=0.48 m, R_in=0.34 m`, 24 segs, `EDGE_SPLIT 35°`) + recta Norte
    (`X=22.46..22.60`, `Y[33.13, 35.56]`), altura Z=0..2.465 m al ras del cielo raso.
  - Baño Oeste (`74.png`, `X[19.00, 22.46]`, `Y[32.79, 35.56]`):
    pared Norte 3 bandas lisa (nichos reparados), lado izquierdo despejado con tomas
    tapadas (`X=20.05`) y drenaje de piso, cubículo derecho WC con instancia
    `Comedor_Tpl_WC_BK`, portapapel `Comedor_Tpl_PaperHolder_BK` y puerta de madera
    instanciada `_Tpl_BN_Puerta_Cubiculo`.
  - Baño Este (`72.png` y `73.png`, pasillo `X[20.24, 25.36], Y[31.15, 32.65]` +
    zona cubículos `X[22.60, 25.36], Y[32.65, 35.56]`):
    pared Sur mosaico blanco 4x4 cm + mesón terminado en piedra crema con 2 calados
    reales + 2 instancias `Bano_Hombre_Tpl_Lavamanos_BK` + 2 `Serv_Tpl_soap_dispenser`
    + espejo panorámico; al Norte, cubículo izquierdo WC (`Comedor_Tpl_WC_BK` + puerta
    instanciada + portapapel) y cubículo derecho Ducha (brocal, drenaje, barra cromada,
    cortina recogida e instancia `_Tpl_BN_Ducha_Regadera`); cielo raso modular completo
    blanco (`0.60x0.60 m`) + instancias `_Tpl_BN_Panel_LED_60x60`.

Preserva intactos `IUAC_34v_*`, `Mesh_811`, `Mesh_5645`, `Mesh_27/1160/1161`,
`Puerta_w_lima_e_km_0`, `Mesh_830/831` (y elimina `Puerta_w_corr_w_0` + `Mesh_793/794/795`,
sellando su vano en Hall Norte). Reubica limpiamente
`Senal_bano_norte_mixto_*` junto a la nueva entrada Oeste (`X≈20.42, Y=28.36`).
Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT_NAME = "INT_FINAL_Edificio_IUAC_Root"
PB_COL_NAME = "PB_Ala_Este_02B_Integrada"
PB_CEIL_COL_NAME = "PB_02B_Techos_LED"
TARGET_COL_NAME = "PB_Bano_Norte_Original"


def _parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    p = argparse.ArgumentParser()
    p.add_argument("--output", default="", help="Guardar .blend aqui (vacio = no guarda)")
    p.add_argument("--report-json", default="", help="Guardar JSON de auditoria aqui")
    return p.parse_args(argv)


def _bsdf_input(bsdf: Any, *names: str) -> Any:
    for nm in names:
        s = bsdf.inputs.get(nm)
        if s is not None:
            return s
    return None


def _mix_rgba(nt: bpy.types.NodeTree, blend_type: str = "MIX", loc: tuple[float, float] = (0.0, 0.0)):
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
        n.location = loc
        return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]


def _mix_float(nt: bpy.types.NodeTree, loc: tuple[float, float] = (0.0, 0.0)):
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


def _new_mat_base(name: str) -> tuple[bpy.types.Material, bpy.types.NodeTree, bpy.types.Node]:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1080, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (760, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat, nt, bsdf


def _root_local_tc(nt: bpy.types.NodeTree, root: bpy.types.Object, loc: tuple[float, float] = (-1240, 0)):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.name = "IUAC_RootLocalTC"
    tc.object = root
    tc.location = loc
    return tc.outputs["Object"]


def _build_polyhaven_pbr_mat(
    name: str,
    tex_dir: Path,
    prefix: str,
    rough_min: float,
    rough_max: float,
    ao_fac: float,
    normal_str: float,
    spec_level: float = 0.48,
) -> bpy.types.Material | None:
    """Construye un material PBR 2K de Poly Haven empacado en el .blend (Diffuse*AO, Rough, Normal GL)."""
    paths = {
        "diff": tex_dir / f"{prefix}_diff_2k.jpg",
        "rough": tex_dir / f"{prefix}_rough_2k.jpg",
        "nor_gl": tex_dir / f"{prefix}_nor_gl_2k.jpg",
        "ao": tex_dir / f"{prefix}_ao_2k.jpg",
    }
    if not all(p.is_file() for p in paths.values()):
        return None

    m, nt, bsdf = _new_mat_base(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1080, 0)

    def _load_tex(key: str, colorspace: str, loc: tuple[float, float]):
        fp = paths[key]
        im = bpy.data.images.get(fp.name)
        if im is not None and im.packed_file is not None:
            try:
                im.colorspace_settings.name = colorspace
            except Exception:
                pass
        elif im is None or Path(bpy.path.abspath(im.filepath)).resolve() != fp.resolve():
            im = bpy.data.images.load(str(fp), check_existing=True)
            try:
                im.colorspace_settings.name = colorspace
            except Exception:
                pass
            if im.packed_file is None:
                im.pack()
        else:
            try:
                im.colorspace_settings.name = colorspace
            except Exception:
                pass
            if im.packed_file is None:
                im.pack()
        tx = nt.nodes.new("ShaderNodeTexImage")
        tx.image = im
        tx.location = loc
        nt.links.new(tc.outputs["UV"], tx.inputs["Vector"])
        return tx

    tx_d = _load_tex("diff", "sRGB", (-720, 260))
    tx_ao = _load_tex("ao", "Non-Color", (-720, 20))
    tx_r = _load_tex("rough", "Non-Color", (-720, -220))
    tx_n = _load_tex("nor_gl", "Non-Color", (-720, -460))

    _, m_fac, m_c1, m_c2, m_out = _mix_rgba(nt, "MULTIPLY", (-240, 200))
    m_fac.default_value = ao_fac
    nt.links.new(tx_d.outputs["Color"], m_c1)
    nt.links.new(tx_ao.outputs["Color"], m_c2)
    nt.links.new(m_out, bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.clamp = True
    mr_r.location = (-180, -180)
    mr_r.inputs["To Min"].default_value = rough_min
    mr_r.inputs["To Max"].default_value = rough_max
    nt.links.new(tx_r.outputs["Color"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (180, -340)
    nmap.inputs["Strength"].default_value = normal_str
    nt.links.new(tx_n.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    sp = _bsdf_input(bsdf, "Specular IOR Level", "Specular")
    if sp is not None:
        sp.default_value = spec_level
    return m


def _build_materials(root: bpy.types.Object) -> dict[str, bpy.types.Material]:
    mats: dict[str, bpy.types.Material] = {}

    # 1. Piso granito/terrazzo gris vertido 0.80 x 0.80 m con juntas oscuras finas (71-74.png)
    m, nt, bsdf = _new_mat_base("BN_Orig_Piso_Terrazzo")
    P = _root_local_tc(nt, root)
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.location = (-900, -280)
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Brick Width"].default_value = 0.80
    brick.inputs["Row Height"].default_value = 0.80
    brick.inputs["Mortar Size"].default_value = 0.0032
    brick.inputs["Mortar Smooth"].default_value = 0.15
    brick.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
    brick.inputs["Color2"].default_value = (1.0, 1.0, 1.0, 1.0)
    brick.inputs["Mortar"].default_value = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(P, brick.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.location = (-900, 180)
    vor.inputs["Scale"].default_value = 135.0
    nt.links.new(P, vor.inputs["Vector"])

    ns_macro = nt.nodes.new("ShaderNodeTexNoise")
    ns_macro.location = (-900, -40)
    ns_macro.inputs["Scale"].default_value = 1.85
    ns_macro.inputs["Detail"].default_value = 6.0
    ns_macro.inputs["Roughness"].default_value = 0.62
    nt.links.new(P, ns_macro.inputs["Vector"])

    cr_agg = nt.nodes.new("ShaderNodeValToRGB")
    cr_agg.location = (-560, 200)
    cr_agg.color_ramp.elements[0].position = 0.14
    cr_agg.color_ramp.elements[0].color = (0.26, 0.26, 0.245, 1.0)
    cr_agg.color_ramp.elements[1].position = 0.80
    cr_agg.color_ramp.elements[1].color = (0.49, 0.485, 0.455, 1.0)
    nt.links.new(vor.outputs["Distance"], cr_agg.inputs["Fac"])

    cr_wear = nt.nodes.new("ShaderNodeValToRGB")
    cr_wear.location = (-560, -40)
    cr_wear.color_ramp.elements[0].position = 0.22
    cr_wear.color_ramp.elements[0].color = (0.38, 0.37, 0.345, 1.0)
    cr_wear.color_ramp.elements[1].position = 0.78
    cr_wear.color_ramp.elements[1].color = (0.50, 0.49, 0.455, 1.0)
    nt.links.new(ns_macro.outputs["Fac"], cr_wear.inputs["Fac"])

    _, mf1, mc1, mc2, mo1 = _mix_rgba(nt, "MIX", (-200, 120))
    mf1.default_value = 0.48
    nt.links.new(cr_agg.outputs["Color"], mc1)
    nt.links.new(cr_wear.outputs["Color"], mc2)

    _, mf2, mc21, mc22, mo2 = _mix_rgba(nt, "MIX", (220, 120))
    mc21.default_value = (0.045, 0.045, 0.045, 1.0)
    nt.links.new(brick.outputs["Color"], mf2)
    nt.links.new(mo1, mc22)
    nt.links.new(mo2, bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.clamp = True
    mr_r.location = (180, -80)
    mr_r.inputs["To Min"].default_value = 0.30
    mr_r.inputs["To Max"].default_value = 0.44
    nt.links.new(ns_macro.outputs["Fac"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (440, -240)
    bmp.inputs["Strength"].default_value = 0.14
    bmp.inputs["Distance"].default_value = 0.003
    nt.links.new(brick.outputs["Color"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    mats["floor"] = m

    # 2. Pared blanca mate con sutil textura institucional (71.png, mampara curva, paredes blancas)
    m, nt, bsdf = _new_mat_base("BN_Orig_Pared_Blanca")
    P = _root_local_tc(nt, root)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.location = (-600, 120)
    ns.inputs["Scale"].default_value = 2.4
    ns.inputs["Detail"].default_value = 6.0
    ns.inputs["Roughness"].default_value = 0.60
    nt.links.new(P, ns.inputs["Vector"])

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.location = (-280, 120)
    cr.color_ramp.elements[0].position = 0.20
    cr.color_ramp.elements[0].color = (0.58, 0.59, 0.58, 1.0)
    cr.color_ramp.elements[1].position = 0.80
    cr.color_ramp.elements[1].color = (0.72, 0.725, 0.715, 1.0)
    nt.links.new(ns.outputs["Fac"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.clamp = True
    mr_r.location = (180, -80)
    mr_r.inputs["To Min"].default_value = 0.68
    mr_r.inputs["To Max"].default_value = 0.86
    nt.links.new(ns.outputs["Fac"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (420, -240)
    bmp.inputs["Strength"].default_value = 0.08
    bmp.inputs["Distance"].default_value = 0.004
    nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    mats["white_wall"] = m

    # 2b. Revoque gris-blanco para plenum superior del pasillo (71.png, sin fugas verdes!)
    m, nt, bsdf = _new_mat_base("BN_Orig_Plenum_Gris")
    P = _root_local_tc(nt, root)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.location = (-560, 100)
    ns.inputs["Scale"].default_value = 3.2
    ns.inputs["Detail"].default_value = 5.0
    nt.links.new(P, ns.inputs["Vector"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.location = (-260, 100)
    cr.color_ramp.elements[0].position = 0.2
    cr.color_ramp.elements[0].color = (0.34, 0.34, 0.33, 1.0)
    cr.color_ramp.elements[1].position = 0.8
    cr.color_ramp.elements[1].color = (0.48, 0.48, 0.47, 1.0)
    nt.links.new(ns.outputs["Fac"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.90
    mats["plenum_grey"] = m

    # 3. Muro 3 bandas (azul marino Z[0,0.95], crema Z[0.95,2.45], verde bosque Z[2.45,3.16]) sobre mosaico 4x4 cm
    m, nt, bsdf = _new_mat_base("BN_Orig_Muro_3Bandas")
    P = _root_local_tc(nt, root, (-1480, 0))
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-1220, 0)
    nt.links.new(P, sep.inputs["Vector"])

    add_xy = nt.nodes.new("ShaderNodeMath")
    add_xy.operation = "ADD"
    add_xy.location = (-1000, -180)
    nt.links.new(sep.outputs["X"], add_xy.inputs[0])
    nt.links.new(sep.outputs["Y"], add_xy.inputs[1])

    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    comb.location = (-800, -180)
    nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])

    mos = nt.nodes.new("ShaderNodeTexBrick")
    mos.location = (-580, -240)
    mos.offset = 0.0
    mos.inputs["Scale"].default_value = 25.0
    mos.inputs["Brick Width"].default_value = 1.0
    mos.inputs["Row Height"].default_value = 1.0
    mos.inputs["Mortar Size"].default_value = 0.055
    mos.inputs["Mortar Smooth"].default_value = 0.12
    mos.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
    mos.inputs["Color2"].default_value = (0.96, 0.96, 0.96, 1.0)
    mos.inputs["Mortar"].default_value = (0.80, 0.80, 0.80, 1.0)
    nt.links.new(comb.outputs["Vector"], mos.inputs["Vector"])

    ns_wall = nt.nodes.new("ShaderNodeTexNoise")
    ns_wall.location = (-580, 280)
    ns_wall.inputs["Scale"].default_value = 1.9
    ns_wall.inputs["Detail"].default_value = 5.0
    ns_wall.inputs["Roughness"].default_value = 0.65
    nt.links.new(P, ns_wall.inputs["Vector"])

    mr_mid = nt.nodes.new("ShaderNodeMapRange")
    mr_mid.clamp = True
    mr_mid.location = (-780, 120)
    mr_mid.inputs["From Min"].default_value = 0.946
    mr_mid.inputs["From Max"].default_value = 0.954
    nt.links.new(sep.outputs["Z"], mr_mid.inputs["Value"])

    mr_top = nt.nodes.new("ShaderNodeMapRange")
    mr_top.clamp = True
    mr_top.location = (-780, 320)
    mr_top.inputs["From Min"].default_value = 2.446
    mr_top.inputs["From Max"].default_value = 2.454
    nt.links.new(sep.outputs["Z"], mr_top.inputs["Value"])

    _, f_nc, c_navy, c_cream, o_nc = _mix_rgba(nt, "MIX", (-240, 100))
    c_navy.default_value = (0.004, 0.015, 0.065, 1.0)
    c_cream.default_value = (0.64, 0.60, 0.46, 1.0)
    nt.links.new(mr_mid.outputs["Result"], f_nc)

    inv_top = nt.nodes.new("ShaderNodeMath")
    inv_top.operation = "SUBTRACT"
    inv_top.location = (-240, -140)
    inv_top.inputs[0].default_value = 1.0
    nt.links.new(mr_top.outputs["Result"], inv_top.inputs[1])

    _, f_mos, c_m1, c_m2, o_mos = _mix_rgba(nt, "MULTIPLY", (20, 80))
    nt.links.new(inv_top.outputs["Value"], f_mos)
    nt.links.new(o_nc, c_m1)
    nt.links.new(mos.outputs["Color"], c_m2)

    _, f_gr, c_g1, c_g2, o_gr = _mix_rgba(nt, "MIX", (280, 140))
    c_g2.default_value = (0.032, 0.082, 0.038, 1.0)
    nt.links.new(mr_top.outputs["Result"], f_gr)
    nt.links.new(o_mos, c_g1)

    rng_v = nt.nodes.new("ShaderNodeMapRange")
    rng_v.clamp = True
    rng_v.location = (20, 320)
    rng_v.inputs["To Min"].default_value = 0.88
    rng_v.inputs["To Max"].default_value = 1.08
    nt.links.new(ns_wall.outputs["Fac"], rng_v.inputs["Value"])

    _, f_tv, c_tv1, c_tv2, o_tv = _mix_rgba(nt, "MULTIPLY", (520, 140))
    f_tv.default_value = 0.55
    nt.links.new(o_gr, c_tv1)
    nt.links.new(rng_v.outputs["Result"], c_tv2)
    nt.links.new(o_tv, bsdf.inputs["Base Color"])

    _, rf1, r_navy, r_cream, ro1 = _mix_float(nt, (20, -120))
    r_navy.default_value = 0.28
    r_cream.default_value = 0.34
    nt.links.new(mr_mid.outputs["Result"], rf1)

    _, rf2, r_lo, r_gr, ro2 = _mix_float(nt, (280, -120))
    r_gr.default_value = 0.82
    nt.links.new(mr_top.outputs["Result"], rf2)
    nt.links.new(ro1, r_lo)
    nt.links.new(ro2, bsdf.inputs["Roughness"])

    mul_mb = nt.nodes.new("ShaderNodeMath")
    mul_mb.operation = "MULTIPLY"
    mul_mb.location = (20, -320)
    mul_mb.inputs[1].default_value = 0.14
    nt.links.new(inv_top.outputs["Value"], mul_mb.inputs[0])

    bmp_m = nt.nodes.new("ShaderNodeBump")
    bmp_m.location = (280, -320)
    bmp_m.inputs["Distance"].default_value = 0.0025
    nt.links.new(mul_mb.outputs["Value"], bmp_m.inputs["Strength"])
    nt.links.new(mos.outputs["Fac"], bmp_m.inputs["Height"])

    bmp_p = nt.nodes.new("ShaderNodeBump")
    bmp_p.location = (520, -320)
    bmp_p.inputs["Strength"].default_value = 0.09
    bmp_p.inputs["Distance"].default_value = 0.004
    nt.links.new(ns_wall.outputs["Fac"], bmp_p.inputs["Height"])
    nt.links.new(bmp_m.outputs["Normal"], bmp_p.inputs["Normal"])
    nt.links.new(bmp_p.outputs["Normal"], bsdf.inputs["Normal"])
    mats["wall_3band"] = m

    # 4. Mosaico blanco esmaltado 4x4 cm (pared del meson de lavamanos en 72.png)
    m, nt, bsdf = _new_mat_base("BN_Orig_Mosaico_Blanco_4cm")
    P = _root_local_tc(nt, root)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-980, 0)
    nt.links.new(P, sep.inputs["Vector"])
    add_xy = nt.nodes.new("ShaderNodeMath")
    add_xy.operation = "ADD"
    add_xy.location = (-780, 0)
    nt.links.new(sep.outputs["X"], add_xy.inputs[0])
    nt.links.new(sep.outputs["Y"], add_xy.inputs[1])
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    comb.location = (-580, 0)
    nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])

    mos = nt.nodes.new("ShaderNodeTexBrick")
    mos.location = (-320, 40)
    mos.offset = 0.0
    mos.inputs["Scale"].default_value = 25.0
    mos.inputs["Brick Width"].default_value = 1.0
    mos.inputs["Row Height"].default_value = 1.0
    mos.inputs["Mortar Size"].default_value = 0.06
    mos.inputs["Mortar Smooth"].default_value = 0.14
    mos.inputs["Color1"].default_value = (0.76, 0.77, 0.76, 1.0)
    mos.inputs["Color2"].default_value = (0.71, 0.72, 0.71, 1.0)
    mos.inputs["Mortar"].default_value = (0.45, 0.45, 0.43, 1.0)
    nt.links.new(comb.outputs["Vector"], mos.inputs["Vector"])
    nt.links.new(mos.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.24
    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (340, -220)
    bmp.inputs["Strength"].default_value = 0.20
    bmp.inputs["Distance"].default_value = 0.0025
    nt.links.new(mos.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    mats["mosaic_white"] = m

    # 5. Losa superior de tabelon (arcilla rojiza oscura acanalada en plenum 71-74.png)
    m, nt, bsdf = _new_mat_base("BN_Orig_Losa_Tabelon")
    P = _root_local_tc(nt, root)
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.location = (-600, 80)
    wv.wave_type = "BANDS"
    wv.bands_direction = "X"
    wv.inputs["Scale"].default_value = 4.2
    wv.inputs["Distortion"].default_value = 0.4
    nt.links.new(P, wv.inputs["Vector"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.location = (-260, 80)
    cr.color_ramp.elements[0].position = 0.2
    cr.color_ramp.elements[0].color = (0.045, 0.022, 0.015, 1.0)
    cr.color_ramp.elements[1].position = 0.85
    cr.color_ramp.elements[1].color = (0.125, 0.052, 0.032, 1.0)
    nt.links.new(wv.outputs["Fac"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.92
    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (340, -220)
    bmp.inputs["Strength"].default_value = 0.35
    bmp.inputs["Distance"].default_value = 0.02
    nt.links.new(wv.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    mats["deck"] = m

    def _simple(name: str, rgba: tuple[float, float, float, float], rough: float, met: float = 0.0, spec: float = 0.35) -> bpy.types.Material:
        sm, _snt, sbsdf = _new_mat_base(name)
        sbsdf.inputs["Base Color"].default_value = rgba
        sbsdf.inputs["Roughness"].default_value = rough
        sbsdf.inputs["Metallic"].default_value = met
        sp = _bsdf_input(sbsdf, "Specular IOR Level", "Specular")
        if sp is not None:
            sp.default_value = spec
        return sm

    mats["black_frame"] = _simple("BN_Orig_Marco_Negro", (0.022, 0.024, 0.026, 1.0), 0.36, 0.72)
    mats["tgrid"] = _simple("BN_Orig_Rejilla_T_Blanca", (0.76, 0.77, 0.78, 1.0), 0.32, 0.25)
    mats["galv"] = _simple("BN_Orig_Perfil_Galvanizado", (0.58, 0.60, 0.63, 1.0), 0.34, 0.88)
    mats["ceil_tile"] = _simple("BN_Orig_Plafon_Blanco", (0.78, 0.78, 0.76, 1.0), 0.82, 0.0, 0.15)
    mats["cement"] = _simple("BN_Orig_Concreto_Crudo", (0.34, 0.33, 0.30, 1.0), 0.88, 0.0, 0.14)
    mats["pvc_blue"] = _simple("BN_Orig_PVC_Azul", (0.14, 0.30, 0.56, 1.0), 0.36, 0.0, 0.48)
    mats["pvc_white"] = _simple("BN_Orig_PVC_Blanco", (0.74, 0.74, 0.72, 1.0), 0.38, 0.0, 0.45)
    mats["drain_dark"] = _simple("BN_Orig_Drenaje_Oscuro", (0.03, 0.03, 0.03, 1.0), 0.75, 0.15, 0.20)
    mats["drain_rim"] = _simple("BN_Orig_Drenaje_Metal", (0.28, 0.24, 0.19, 1.0), 0.48, 0.70)
    mats["niche_bg"] = _simple("BN_Orig_Nicho_Ladrillo", (0.16, 0.10, 0.07, 1.0), 0.94, 0.0, 0.10)
    mats["pipe_copper"] = _simple("BN_Orig_Tuberia_Cobre", (0.48, 0.28, 0.18, 1.0), 0.42, 0.85)
    mats["porcelain"] = _simple("BN_Orig_Porcelana", (0.85, 0.85, 0.83, 1.0), 0.18, 0.0, 0.52)
    mats["alum_win"] = _simple("BN_Orig_Ventana_Aluminio", (0.08, 0.085, 0.09, 1.0), 0.30, 0.80)
    mats["win_glass"] = _simple("BN_Orig_Ventana_Vidrio", (0.72, 0.82, 0.88, 1.0), 0.10, 0.0, 0.55)
    bsdf_g = next(n for n in mats["win_glass"].node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf_g.inputs["Alpha"].default_value = 0.28
    tk = _bsdf_input(bsdf_g, "Transmission Weight", "Transmission")
    if tk is not None:
        tk.default_value = 0.60
    mats["green_frieze"] = _simple("BN_Orig_Friso_Verde", (0.032, 0.082, 0.038, 1.0), 0.84, 0.0, 0.12)

    # Reutilizar materiales existentes de escena cuando estén presentes (con fallback limpio)
    mats["ceil_tile"] = bpy.data.materials.get("PA_Techo_Modular_Acustico_BK") or mats["ceil_tile"]
    mats["tgrid"] = bpy.data.materials.get("M1_PA_Ceiling_Grid_White") or mats["tgrid"]

    m_led = bpy.data.materials.get("Material_57")
    if m_led is None:
        m_led, _lnt, lbsdf = _new_mat_base("BN_Renov_LED_Emit")
        lbsdf.inputs["Base Color"].default_value = (1.0, 0.96, 0.90, 1.0)
        lbsdf.inputs["Roughness"].default_value = 0.20
        em_col = _bsdf_input(lbsdf, "Emission Color", "Emission")
        if em_col is not None:
            em_col.default_value = (1.0, 0.96, 0.90, 1.0)
        em_str = _bsdf_input(lbsdf, "Emission Strength")
        if em_str is not None:
            em_str.default_value = 4.5
    mats["led_emit"] = m_led

    mats["wood_door"] = bpy.data.materials.get("Puerta_BK_Madera_2K.002") or _simple(
        "BN_Renov_Madera_Puerta", (0.34, 0.20, 0.10, 1.0), 0.42, 0.0, 0.35
    )
    mats["chrome"] = bpy.data.materials.get("PA_Cromo_Satinado") or _simple(
        "BN_Renov_Cromo", (0.85, 0.86, 0.88, 1.0), 0.14, 0.96, 0.55
    )
    mats["mirror"] = bpy.data.materials.get("M1_PA_Espejo_Bano_Crisp") or _simple(
        "BN_Renov_Espejo", (0.96, 0.97, 0.98, 1.0), 0.02, 1.0, 0.80
    )

    # Piedra crema/beige pulida para mesón de lavamanos terminado
    m_st, st_nt, st_bsdf = _new_mat_base("BN_Renov_Meson_Granito")
    P_st = _root_local_tc(st_nt, root)
    ns_st = st_nt.nodes.new("ShaderNodeTexNoise")
    ns_st.location = (-560, 100)
    ns_st.inputs["Scale"].default_value = 18.0
    ns_st.inputs["Detail"].default_value = 7.0
    ns_st.inputs["Roughness"].default_value = 0.65
    st_nt.links.new(P_st, ns_st.inputs["Vector"])
    cr_st = st_nt.nodes.new("ShaderNodeValToRGB")
    cr_st.location = (-240, 100)
    cr_st.color_ramp.elements[0].position = 0.22
    cr_st.color_ramp.elements[0].color = (0.64, 0.60, 0.52, 1.0)
    cr_st.color_ramp.elements[1].position = 0.78
    cr_st.color_ramp.elements[1].color = (0.76, 0.72, 0.64, 1.0)
    st_nt.links.new(ns_st.outputs["Fac"], cr_st.inputs["Fac"])
    st_nt.links.new(cr_st.outputs["Color"], st_bsdf.inputs["Base Color"])
    st_bsdf.inputs["Roughness"].default_value = 0.22
    sp_st = _bsdf_input(st_bsdf, "Specular IOR Level", "Specular")
    if sp_st is not None:
        sp_st.default_value = 0.52
    mats["counter_stone"] = m_st

    # Cortina de ducha blanca mate impermeable (con sutil textura de onda)
    m_sc, sc_nt, sc_bsdf = _new_mat_base("BN_Renov_Cortina_Ducha")
    P_sc = _root_local_tc(sc_nt, root)
    wv_sc = sc_nt.nodes.new("ShaderNodeTexWave")
    wv_sc.location = (-520, -120)
    wv_sc.wave_type = "BANDS"
    wv_sc.bands_direction = "X"
    wv_sc.inputs["Scale"].default_value = 26.0
    wv_sc.inputs["Distortion"].default_value = 0.8
    sc_nt.links.new(P_sc, wv_sc.inputs["Vector"])
    sc_bsdf.inputs["Base Color"].default_value = (0.84, 0.85, 0.83, 1.0)
    sc_bsdf.inputs["Roughness"].default_value = 0.62
    bmp_sc = sc_nt.nodes.new("ShaderNodeBump")
    bmp_sc.location = (280, -180)
    bmp_sc.inputs["Strength"].default_value = 0.12
    bmp_sc.inputs["Distance"].default_value = 0.004
    sc_nt.links.new(wv_sc.outputs["Fac"], bmp_sc.inputs["Height"])
    sc_nt.links.new(bmp_sc.outputs["Normal"], sc_bsdf.inputs["Normal"])
    mats["shower_curtain"] = m_sc

    mats["nozzle_dark"] = _simple("BN_Renov_Nozzle_Dark", (0.06, 0.06, 0.07, 1.0), 0.55, 0.10, 0.30)

    # Texturas PBR auténticas de los demás baños de PB Ala Este (con fallback si faltara alguna)
    mats["floor"] = bpy.data.materials.get("Bano_Piso_Granito_Gris.002") or mats["floor"]
    mats["wall_3band"] = bpy.data.materials.get("Bano_Pared_Azulejo_Franjas.001") or mats["wall_3band"]
    mats["mosaic_white"] = bpy.data.materials.get("Bano_Pared_Mosaico_Crema.001") or mats["mosaic_white"]
    mats["white_wall"] = bpy.data.materials.get("Pared_Pintura_Blanca_Cepillada.002") or mats["white_wall"]
    mats["counter_stone"] = bpy.data.materials.get("Material_71") or mats["counter_stone"]
    mats["counter_base"] = bpy.data.materials.get("Material_61") or mats["wood_door"]
    mats["baseboard"] = bpy.data.materials.get("Material_40") or mats["black_frame"]
    mats["black_frame"] = bpy.data.materials.get("Puerta_BK_Grafito_Mate") or mats["black_frame"]

    # Mesón de lavamanos: tope usa Material_71 (idéntico a los demás baños PB Ala Este);
    # gabinete y 4 puertas empotradas usan chapa de roble Poly Haven 2K (oak_veneer_01)
    old_ph_m = bpy.data.materials.get("BN_PH_Marmol_Meson")
    if old_ph_m is not None and old_ph_m.users == 0:
        bpy.data.materials.remove(old_ph_m)
    for mp in ("diff", "rough", "nor_gl", "ao"):
        im_old = bpy.data.images.get(f"marble_01_{mp}_2k.jpg")
        if im_old is not None and im_old.users == 0:
            bpy.data.images.remove(im_old)

    ph_dir = Path(__file__).resolve().parents[2] / "assets" / "texturas" / "polyhaven_bn"
    ph_oak = _build_polyhaven_pbr_mat(
        "BN_PH_Madera_Gabinete", ph_dir, "oak_veneer_01", rough_min=0.28, rough_max=0.46, ao_fac=0.45, normal_str=0.35, spec_level=0.42
    )
    if ph_oak is not None:
        mats["counter_base"] = ph_oak
    return mats


def _assign_box_uv(bm: bmesh.types.BMesh, uv_tile: float = 1.0, v_tile: float | None = None) -> None:
    vt = uv_tile if v_tile is None else v_tile
    uv_l = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            p = lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_l].uv = (p.x / uv_tile, p.y / uv_tile)
            elif ax >= ay:
                lp[uv_l].uv = (p.y / uv_tile, p.z / vt)
            else:
                lp[uv_l].uv = (p.x / uv_tile, p.z / vt)


def _link_parent(ob: bpy.types.Object, col: bpy.types.Collection, root: bpy.types.Object) -> bpy.types.Object:
    ob.parent = root
    ob.matrix_parent_inverse.identity()
    ob["pb_bn_orig"] = True
    col.objects.link(ob)
    return ob


def _add_box(col: bpy.types.Collection, root: bpy.types.Object, name: str, bounds: tuple[float, float, float, float, float, float], mat: bpy.types.Material, uv_tile: float = 1.0, v_tile: float | None = None) -> bpy.types.Object:
    x0, x1, y0, y1, z0, z1 = bounds
    bm = bmesh.new()
    m = Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1))) @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_box_uv(bm, uv_tile, v_tile)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    return _link_parent(ob, col, root)


def _add_cyl(col: bpy.types.Collection, root: bpy.types.Object, name: str, p0: tuple[float, float, float], p1: tuple[float, float, float], radius: float, mat: bpy.types.Material, segs: int = 16) -> bpy.types.Object:
    v0, v1 = Vector(p0), Vector(p1)
    diff = v1 - v0
    length = max(diff.length, 1e-5)
    mid = 0.5 * (v0 + v1)
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(diff.normalized())
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=length, matrix=Matrix.Translation(mid) @ quat.to_matrix().to_4x4())
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    return _link_parent(ob, col, root)


def _add_doorframe(col: bpy.types.Collection, root: bpy.types.Object, name: str, axis: str, pos: float, a0: float, a1: float, t: float, h: float, mat: bpy.types.Material) -> None:
    fw = 0.045
    if axis == "Y":
        _add_box(col, root, f"{name}_L", (a0, a0 + fw, pos - 0.5 * t, pos + 0.5 * t, 0.0, h), mat, 0.5)
        _add_box(col, root, f"{name}_R", (a1 - fw, a1, pos - 0.5 * t, pos + 0.5 * t, 0.0, h), mat, 0.5)
        _add_box(col, root, f"{name}_T", (a0, a1, pos - 0.5 * t, pos + 0.5 * t, h - fw, h), mat, 0.5)
    else:
        _add_box(col, root, f"{name}_L", (pos - 0.5 * t, pos + 0.5 * t, a0, a0 + fw, 0.0, h), mat, 0.5)
        _add_box(col, root, f"{name}_R", (pos - 0.5 * t, pos + 0.5 * t, a1 - fw, a1, 0.0, h), mat, 0.5)
        _add_box(col, root, f"{name}_T", (pos - 0.5 * t, pos + 0.5 * t, a0, a1, h - fw, h), mat, 0.5)


def _build_croquis_curved_divider(col: bpy.types.Collection, root: bpy.types.Object, mat_wall: bpy.types.Material) -> bpy.types.Object:
    """
    Mampara divisoria blanca CURVA del croquis (extendida +0.76 m al Este -> Baño Este = 2.00 m = 2.5 losas):
      - Recta Este: X[20.12, 22.88], Y_out=32.65 (hacia Baño Este) / Y_in=32.79 (hacia Baño Oeste)
      - Curva suave 90° hacia el Norte: centro (22.88, 33.13), R_out=0.48, R_in=0.34, 270° -> 360° (24 segs)
      - Recta Norte: X_out=23.36 / X_in=23.22, Y[33.13, 35.56] hasta pared Norte
      - Altura Z[0.00, 2.845] al ras del cielo raso modular nuevo (sin remate crudo).
    """
    cx, cy = 22.88, 33.13
    r_out, r_in = 0.48, 0.34
    z0, z1 = 0.0, 2.845
    segs = 24

    outer_xy: list[tuple[float, float]] = [(20.12, 32.65)]
    inner_xy: list[tuple[float, float]] = [(20.12, 32.79)]
    for i in range(segs + 1):
        ang = math.radians(270.0 + 90.0 * (i / segs))
        ca, sa = math.cos(ang), math.sin(ang)
        outer_xy.append((cx + r_out * ca, cy + r_out * sa))
        inner_xy.append((cx + r_in * ca, cy + r_in * sa))
    outer_xy.append((23.36, 35.56))
    inner_xy.append((23.22, 35.56))

    bm = bmesh.new()
    ob_v = [bm.verts.new((x, y, z0)) for x, y in outer_xy]
    ot_v = [bm.verts.new((x, y, z1)) for x, y in outer_xy]
    ib_v = [bm.verts.new((x, y, z0)) for x, y in inner_xy]
    it_v = [bm.verts.new((x, y, z1)) for x, y in inner_xy]

    n = len(outer_xy)
    for i in range(n - 1):
        bm.faces.new((ob_v[i], ob_v[i + 1], ot_v[i + 1], ot_v[i])).material_index = 0
        bm.faces.new((ib_v[i + 1], ib_v[i], it_v[i], it_v[i + 1])).material_index = 0
        bm.faces.new((it_v[i], ot_v[i], ot_v[i + 1], it_v[i + 1])).material_index = 0
        bm.faces.new((ob_v[i], ib_v[i], ib_v[i + 1], ob_v[i + 1])).material_index = 0
    bm.faces.new((ib_v[0], ob_v[0], ot_v[0], it_v[0])).material_index = 0
    bm.faces.new((ob_v[-1], ib_v[-1], it_v[-1], ot_v[-1])).material_index = 0

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_box_uv(bm, 1.0)

    me = bpy.data.meshes.new("BN_Mampara_Curva_Central_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_wall)
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new("BN_Mampara_Curva_Central", me)
    mod = ob.modifiers.new("EdgeSplit_Curva", "EDGE_SPLIT")
    mod.use_edge_angle = True
    mod.split_angle = math.radians(35.0)
    mod.use_edge_sharp = False
    return _link_parent(ob, col, root)


def _unlink_col_everywhere(col: bpy.types.Collection) -> None:
    for parent in list(bpy.data.collections):
        if col.name in parent.children:
            parent.children.unlink(col)
    for sc in bpy.data.scenes:
        if col.name in sc.collection.children:
            sc.collection.children.unlink(col)


def _recreate_tpl_collection(name: str) -> bpy.types.Collection:
    old = bpy.data.collections.get(name)
    if old is not None:
        _unlink_col_everywhere(old)
        for ob in list(old.objects):
            data = ob.data
            bpy.data.objects.remove(ob, do_unlink=True)
            if data is not None and data.users == 0 and isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
        bpy.data.collections.remove(old)
    c = bpy.data.collections.new(name)
    c.hide_viewport = False
    c.hide_render = False
    c.use_fake_user = False
    return c


def _add_tpl_box(
    tpl_col: bpy.types.Collection,
    name: str,
    bounds: tuple[float, float, float, float, float, float],
    mat: bpy.types.Material,
    uv_tile: float = 1.0,
) -> bpy.types.Object:
    x0, x1, y0, y1, z0, z1 = bounds
    bm = bmesh.new()
    m = Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1))) @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_box_uv(bm, uv_tile)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob.hide_viewport = False
    ob.hide_render = False
    tpl_col.objects.link(ob)
    return ob


def _add_tpl_cyl(
    tpl_col: bpy.types.Collection,
    name: str,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    r1: float,
    mat: bpy.types.Material,
    r2: float | None = None,
    segs: int = 16,
) -> bpy.types.Object:
    rad2 = r1 if r2 is None else r2
    v0, v1 = Vector(p0), Vector(p1)
    diff = v1 - v0
    length = max(diff.length, 1e-5)
    mid = 0.5 * (v0 + v1)
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(diff.normalized())
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r1,
        radius2=rad2,
        depth=length,
        matrix=Matrix.Translation(mid) @ quat.to_matrix().to_4x4(),
    )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob.hide_viewport = False
    ob.hide_render = False
    tpl_col.objects.link(ob)
    return ob


def _place_collection_instance(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    tpl_col: bpy.types.Collection,
    loc_l: tuple[float, float, float],
    rot_z: float = 0.0,
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> bpy.types.Object:
    ob = bpy.data.objects.new(name, None)
    ob.instance_type = "COLLECTION"
    ob.instance_collection = tpl_col
    ob.empty_display_size = 0.25
    ob.parent = root
    ob.matrix_parent_inverse.identity()
    ob.location = loc_l
    ob.rotation_euler = (0.0, 0.0, rot_z)
    ob.scale = scale
    ob["pb_bn_orig"] = True
    col.objects.link(ob)
    return ob


def _build_entrance_door_tpl(
    name: str,
    leaf_w: float,
    inward_sign: int,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Collection:
    """Crea una plantilla de puerta de entrada arquitectónica de altura completa (sin escala negativa)."""
    col = _recreate_tpl_collection(name)

    def _box(obj_name: str, bounds: tuple[float, float, float, float, float, float], mat: bpy.types.Material, uv_tile: float = 1.0) -> bpy.types.Object:
        x0, x1, y0, y1, z0, z1 = bounds
        bm = bmesh.new()
        m = Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1))) @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.normal_update()
        _assign_box_uv(bm, uv_tile)
        me = bpy.data.meshes.new(f"{obj_name}_m")
        me.materials.append(mat)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(obj_name, me)
        ob.hide_viewport = False
        ob.hide_render = False
        col.objects.link(ob)
        return ob

    def _cyl(
        obj_name: str,
        p0: tuple[float, float, float],
        p1: tuple[float, float, float],
        r1: float,
        mat: bpy.types.Material,
        segs: int = 14,
    ) -> bpy.types.Object:
        v0, v1 = Vector(p0), Vector(p1)
        diff = v1 - v0
        length = max(diff.length, 1e-5)
        mid = 0.5 * (v0 + v1)
        quat = Vector((0.0, 0.0, 1.0)).rotation_difference(diff.normalized())
        bm = bmesh.new()
        bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            cap_tris=False,
            segments=segs,
            radius1=r1,
            radius2=r1,
            depth=length,
            matrix=Matrix.Translation(mid) @ quat.to_matrix().to_4x4(),
        )
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.normal_update()
        me = bpy.data.meshes.new(f"{obj_name}_m")
        me.materials.append(mat)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        ob = bpy.data.objects.new(obj_name, me)
        ob.hide_viewport = False
        ob.hide_render = False
        col.objects.link(ob)
        return ob

    tag = "Oeste" if "Oeste" in name else "Este"
    y0, y1 = (-0.042, 0.0) if inward_sign > 0 else (0.0, 0.042)
    y_in = y1 if inward_sign > 0 else y0

    # Hoja principal de madera (42 mm espesor, 4 mm holgura lateral, 8 mm piso, 5 mm dintel 2.075)
    _box(f"Tpl_BN_Ent_{tag}_Hoja", (0.004, 0.004 + leaf_w, y0, y1, 0.008, 2.070), mats["wood_door"], 1.0)

    # Zócalos protectores inferiores de acero inoxidable (2 mm proud en ambas caras)
    _box(f"Tpl_BN_Ent_{tag}_Kick_N", (0.014, leaf_w - 0.006, y0 - 0.002, y0, 0.016, 0.216), mats["chrome"], 0.5)
    _box(f"Tpl_BN_Ent_{tag}_Kick_P", (0.014, leaf_w - 0.006, y1, y1 + 0.002, 0.016, 0.216), mats["chrome"], 0.5)

    # 3 bisagras tubulares inox en el borde de giro (x=0.0)
    hy = y_in + 0.006 * inward_sign
    for hi, hz in enumerate((0.28, 1.04, 1.80)):
        _cyl(f"Tpl_BN_Ent_{tag}_Bisagra_{hi}", (0.0, hy, hz - 0.045), (0.0, hy, hz + 0.045), 0.008, mats["chrome"], segs=12)

    # Escudos, cilindro cerradura y manillas de palanca en ambas caras
    hx = leaf_w - 0.068
    _box(f"Tpl_BN_Ent_{tag}_Escudo_N", (hx - 0.022, hx + 0.022, y0 - 0.007, y0, 0.915, 1.075), mats["chrome"], 0.5)
    _box(f"Tpl_BN_Ent_{tag}_Escudo_P", (hx - 0.022, hx + 0.022, y1, y1 + 0.007, 0.915, 1.075), mats["chrome"], 0.5)
    _cyl(f"Tpl_BN_Ent_{tag}_Eje", (hx, y0 - 0.046, 1.00), (hx, y1 + 0.046, 1.00), 0.009, mats["chrome"], segs=12)
    _cyl(f"Tpl_BN_Ent_{tag}_Manilla_N", (hx, y0 - 0.044, 1.00), (hx - 0.110, y0 - 0.044, 1.00), 0.0095, mats["chrome"], segs=12)
    _cyl(f"Tpl_BN_Ent_{tag}_Manilla_P", (hx, y1 + 0.044, 1.00), (hx - 0.110, y1 + 0.044, 1.00), 0.0095, mats["chrome"], segs=12)
    _cyl(f"Tpl_BN_Ent_{tag}_Cerradura", (hx, y0 - 0.010, 0.945), (hx, y1 + 0.010, 0.945), 0.011, mats["chrome"], segs=12)

    # Cierrapuertas hidráulico superior en la cara interior
    cy0, cy1 = (y_in, y_in + 0.040) if inward_sign > 0 else (y_in - 0.040, y_in)
    _box(f"Tpl_BN_Ent_{tag}_Closer_Cuerpo", (0.08, 0.27, cy0, cy1, 1.965, 2.015), mats["chrome"], 0.5)
    arm_y = y_in + 0.028 * inward_sign
    _cyl(f"Tpl_BN_Ent_{tag}_Closer_Brazo", (0.24, arm_y, 2.012), (0.24, arm_y, 2.062), 0.006, mats["chrome"], segs=10)
    _cyl(f"Tpl_BN_Ent_{tag}_Closer_Link", (0.14, arm_y, 2.012), (0.24, arm_y, 2.058), 0.0055, mats["chrome"], segs=10)

    return col


def _build_bn_templates(mats: dict[str, bpy.types.Material]) -> dict[str, bpy.types.Collection]:
    """Crea plantillas ligeras NO enlazadas a Scene Collection para instanciar en Baños Norte."""
    tpls: dict[str, bpy.types.Collection] = {}

    # 1. Panel LED empotrado 60x60 cm (holgura 3 mm dentro de celda libre 0.576 m)
    c_led = _recreate_tpl_collection("_Tpl_BN_Panel_LED_60x60")
    _add_tpl_box(c_led, "Tpl_BN_LED_Marco", (-0.285, 0.285, -0.285, 0.285, -0.011, 0.003), mats["tgrid"], 0.6)
    _add_tpl_box(c_led, "Tpl_BN_LED_Difusor", (-0.262, 0.262, -0.262, 0.262, -0.013, -0.003), mats["led_emit"], 0.6)
    tpls["led_panel"] = c_led

    # 2. Puerta de madera de cubículo WC (pivote bisagra en (0,0,0), vano libre 0.73 m, hoja 0.715 m Z[0.18, 1.88])
    c_door = _recreate_tpl_collection("_Tpl_BN_Puerta_Cubiculo")
    _add_tpl_box(c_door, "Tpl_BN_Pta_Hoja", (0.008, 0.723, -0.018, 0.018, 0.18, 1.88), mats["wood_door"], 1.0)
    _add_tpl_box(c_door, "Tpl_BN_Pta_Canto_Bis", (0.005, 0.011, -0.020, 0.020, 0.18, 1.88), mats["chrome"], 0.5)
    _add_tpl_box(c_door, "Tpl_BN_Pta_Canto_Cer", (0.720, 0.726, -0.020, 0.020, 0.18, 1.88), mats["chrome"], 0.5)
    for hi, hz in enumerate((0.36, 1.03, 1.70)):
        _add_tpl_cyl(c_door, f"Tpl_BN_Pta_Bisagra_{hi}", (0.004, -0.016, hz - 0.04), (0.004, -0.016, hz + 0.04), 0.009, mats["chrome"], segs=12)
    # Cerradura + manillas ambas caras + perilla de privacidad interior (+Y)
    _add_tpl_box(c_door, "Tpl_BN_Pta_Escudo_Ext", (0.630, 0.670, -0.026, -0.018, 0.94, 1.06), mats["chrome"], 0.5)
    _add_tpl_box(c_door, "Tpl_BN_Pta_Escudo_Int", (0.630, 0.670, 0.018, 0.026, 0.94, 1.06), mats["chrome"], 0.5)
    _add_tpl_cyl(c_door, "Tpl_BN_Pta_Eje", (0.650, -0.048, 1.00), (0.650, 0.048, 1.00), 0.009, mats["chrome"], segs=12)
    _add_tpl_cyl(c_door, "Tpl_BN_Pta_Manilla_Ext", (0.650, -0.046, 1.00), (0.555, -0.046, 1.00), 0.009, mats["chrome"], segs=12)
    _add_tpl_cyl(c_door, "Tpl_BN_Pta_Manilla_Int", (0.650, 0.046, 1.00), (0.555, 0.046, 1.00), 0.009, mats["chrome"], segs=12)
    _add_tpl_cyl(c_door, "Tpl_BN_Pta_Seguro_Int", (0.650, 0.026, 0.96), (0.650, 0.042, 0.96), 0.014, mats["chrome"], segs=12)
    tpls["cubicle_door"] = c_door

    # 3. Conjunto regadera / mezcladora / jabonera (origen en pared trasera Y=0.0, proyecta hacia -Y)
    c_sh = _recreate_tpl_collection("_Tpl_BN_Ducha_Regadera")
    _add_tpl_cyl(c_sh, "Tpl_BN_Ducha_Escudo", (0.0, 0.0, 2.08), (0.0, -0.016, 2.08), 0.034, mats["chrome"], segs=20)
    _add_tpl_cyl(c_sh, "Tpl_BN_Ducha_Brazo", (0.0, 0.0, 2.08), (0.0, -0.28, 2.04), 0.011, mats["chrome"], segs=14)
    _add_tpl_cyl(c_sh, "Tpl_BN_Ducha_Codo", (0.0, -0.28, 2.04), (0.0, -0.28, 1.98), 0.011, mats["chrome"], segs=14)
    _add_tpl_cyl(c_sh, "Tpl_BN_Ducha_Campana", (0.0, -0.28, 1.98), (0.0, -0.28, 1.93), 0.022, mats["chrome"], r2=0.078, segs=24)
    _add_tpl_cyl(c_sh, "Tpl_BN_Ducha_Boquillas", (0.0, -0.28, 1.932), (0.0, -0.28, 1.928), 0.070, mats["nozzle_dark"], segs=24)
    _add_tpl_box(c_sh, "Tpl_BN_Ducha_PlacaMezcl", (-0.095, 0.095, -0.022, 0.0, 1.06, 1.18), mats["chrome"], 0.5)
    _add_tpl_cyl(c_sh, "Tpl_BN_Ducha_Vastago", (0.0, -0.022, 1.12), (0.0, -0.075, 1.12), 0.018, mats["chrome"], segs=16)
    _add_tpl_cyl(c_sh, "Tpl_BN_Ducha_Palanca", (0.0, -0.075, 1.12), (0.0, -0.085, 1.04), 0.009, mats["chrome"], segs=12)
    for ki, kx in enumerate((-0.065, 0.065)):
        _add_tpl_cyl(c_sh, f"Tpl_BN_Ducha_Perilla_{ki}", (kx, -0.022, 1.12), (kx, -0.056, 1.12), 0.016, mats["chrome"], segs=14)
    _add_tpl_box(c_sh, "Tpl_BN_Ducha_Jabonera", (-0.36, -0.18, -0.11, 0.0, 1.24, 1.265), mats["chrome"], 0.5)
    tpls["shower"] = c_sh

    # 4. Puerta empotrada Shaker para gabinete bajo lavamanos (0.479 x 0.617 m, frente +Y)
    c_cab = _recreate_tpl_collection("_Tpl_BN_Puerta_Gabinete")
    _add_tpl_box(c_cab, "Tpl_BN_Gab_Montante_Izq", (0.0, 0.045, 0.0, 0.020, 0.0, 0.617), mats["counter_base"], 0.80)
    _add_tpl_box(c_cab, "Tpl_BN_Gab_Montante_Der", (0.434, 0.479, 0.0, 0.020, 0.0, 0.617), mats["counter_base"], 0.80)
    _add_tpl_box(c_cab, "Tpl_BN_Gab_Trav_Inf", (0.045, 0.434, 0.0, 0.020, 0.0, 0.045), mats["counter_base"], 0.80)
    _add_tpl_box(c_cab, "Tpl_BN_Gab_Trav_Sup", (0.045, 0.434, 0.0, 0.020, 0.555, 0.617), mats["counter_base"], 0.80)
    _add_tpl_box(c_cab, "Tpl_BN_Gab_Panel", (0.045, 0.434, 0.0, 0.012, 0.045, 0.555), mats["counter_base"], 0.80)
    _add_tpl_cyl(c_cab, "Tpl_BN_Gab_Tir_Sop_L", (0.180, 0.020, 0.586), (0.180, 0.046, 0.586), 0.006, mats["chrome"], segs=12)
    _add_tpl_cyl(c_cab, "Tpl_BN_Gab_Tir_Sop_R", (0.299, 0.020, 0.586), (0.299, 0.046, 0.586), 0.006, mats["chrome"], segs=12)
    _add_tpl_cyl(c_cab, "Tpl_BN_Gab_Tir_Barra", (0.165, 0.046, 0.586), (0.314, 0.046, 0.586), 0.007, mats["chrome"], segs=14)
    tpls["cabinet_door"] = c_cab

    # 5 y 6. Puertas de entrada principales de altura completa (Oeste y Este, sin escala negativa)
    tpls["entrance_door_west"] = _build_entrance_door_tpl("_Tpl_BN_Puerta_Entrada_Oeste", 0.782, +1, mats)
    tpls["entrance_door_east"] = _build_entrance_door_tpl("_Tpl_BN_Puerta_Entrada_Este", 0.802, +1, mats)

    return tpls


def _build_tgrid_mesh(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    xs: list[float],
    ys: list[float],
    x_span: tuple[float, float],
    y_span: tuple[float, float],
    z0: float,
    z1: float,
    mat: bpy.types.Material,
    skip_rect: tuple[float, float, float, float] | None = None,
) -> bpy.types.Object:
    """Construye una rejilla T modular 0.60x0.60 m en un solo mesh ligero."""
    bm = bmesh.new()
    hw = 0.012

    def _add_seg(ax0: float, ax1: float, ay0: float, ay1: float, az0: float, az1: float) -> None:
        if ax1 - ax0 <= 1e-4 or ay1 - ay0 <= 1e-4:
            return
        m = Matrix.Translation((0.5 * (ax0 + ax1), 0.5 * (ay0 + ay1), 0.5 * (az0 + az1))) @ Matrix.Diagonal((ax1 - ax0, ay1 - ay0, az1 - az0, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)

    # Perfiles X continuos; perfiles Y partidos en tramos estrictamente NO solapados (cero puntos negros en cruces +)
    x_bars = sorted(x for x in xs if x_span[0] < x < x_span[1])
    x_bars_set = set(x_bars)
    for gx in x_bars:
        _add_seg(gx - hw, gx + hw, y_span[0], y_span[1], z0, z1)

    stops = [x_span[0]] + x_bars + [x_span[1]]
    for gy in ys:
        for i in range(len(stops) - 1):
            xa, xb = stops[i], stops[i + 1]
            seg_x0 = xa + hw + 0.0003 if xa in x_bars_set else xa
            seg_x1 = xb - hw - 0.0003 if xb in x_bars_set else xb
            _add_seg(seg_x0, seg_x1, gy - hw, gy + hw, z0, z1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_box_uv(bm, 0.60)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    return _link_parent(ob, col, root)


def _add_pleated_curtain(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    x0: float,
    x1: float,
    y_center: float,
    amp_y: float,
    z0: float,
    z1: float,
    mat: bpy.types.Material,
    pleats: int = 5,
) -> bpy.types.Object:
    """Cortina de ducha recogida hacia un lado con 5 pliegues verticales en un solo mesh."""
    bm = bmesh.new()
    steps = pleats * 4
    thick = 0.008
    bot_f, bot_b, top_f, top_b = [], [], [], []
    for i in range(steps + 1):
        t = i / steps
        x = x0 + (x1 - x0) * t
        dy = amp_y * math.sin(t * pleats * 2.0 * math.pi)
        bot_f.append(bm.verts.new((x, y_center + dy + 0.5 * thick, z0)))
        bot_b.append(bm.verts.new((x, y_center + dy - 0.5 * thick, z0)))
        top_f.append(bm.verts.new((x, y_center + dy + 0.5 * thick, z1)))
        top_b.append(bm.verts.new((x, y_center + dy - 0.5 * thick, z1)))
    for i in range(steps):
        bm.faces.new((bot_f[i], bot_f[i + 1], top_f[i + 1], top_f[i]))
        bm.faces.new((bot_b[i + 1], bot_b[i], top_b[i], top_b[i + 1]))
        bm.faces.new((top_f[i], top_f[i + 1], top_b[i + 1], top_b[i]))
        bm.faces.new((bot_b[i], bot_b[i + 1], bot_f[i + 1], bot_f[i]))
    bm.faces.new((bot_b[0], bot_f[0], top_f[0], top_b[0]))
    bm.faces.new((bot_f[-1], bot_b[-1], top_b[-1], top_f[-1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_box_uv(bm, 0.50)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    return _link_parent(ob, col, root)


def _add_sink_counter_with_cutouts(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    mats: dict[str, bpy.types.Material],
) -> None:
    """
    Mesón de lavamanos terminado (tope Material_71 continuo sin costuras idéntico a PB Ala Este
    + gabinete de roble Poly Haven oak_veneer_01 con almacenamiento real):
      - Tope X[23.26, 25.36], Y[31.15, 31.72], Z[0.815, 0.865] en una sola malla manifold con 2 CALADOS
        (`X[23.62, 24.06]` y `X[24.58, 25.02]`, `Y[31.28, 31.60]`).
      - Zócalo trasero Material_71 Z[0.865, 0.945].
      - Zócalo remetido oscuro Z[0.000, 0.090] (`6.5 cm` atrás del frente 31.680).
      - Marco frontal + interior hueco con repisa media y divisor central para 4 puertas empotradas.
    """
    x0, x1 = 23.26, 25.36
    y0, y1 = 31.15, 31.72
    zt0, zt1 = 0.815, 0.865

    # Tope superior manifold continuo (rejilla 6x4 omitiendo celdas de los 2 calados (1,1) y (3,1))
    xs = [23.26, 23.62, 24.06, 24.58, 25.02, 25.36]
    ys = [31.15, 31.28, 31.60, 31.72]
    occ = {(ix, iy) for ix in range(5) for iy in range(3) if (ix, iy) not in ((1, 1), (3, 1))}
    bm = bmesh.new()
    vb = {(ix, iy): bm.verts.new((xs[ix], ys[iy], zt0)) for ix in range(6) for iy in range(4)}
    vt = {(ix, iy): bm.verts.new((xs[ix], ys[iy], zt1)) for ix in range(6) for iy in range(4)}
    for ix, iy in occ:
        bm.faces.new((vt[(ix, iy)], vt[(ix + 1, iy)], vt[(ix + 1, iy + 1)], vt[(ix, iy + 1)]))
        bm.faces.new((vb[(ix, iy)], vb[(ix, iy + 1)], vb[(ix + 1, iy + 1)], vb[(ix + 1, iy)]))
        if (ix, iy - 1) not in occ:
            bm.faces.new((vb[(ix, iy)], vb[(ix + 1, iy)], vt[(ix + 1, iy)], vt[(ix, iy)]))
        if (ix, iy + 1) not in occ:
            bm.faces.new((vb[(ix + 1, iy + 1)], vb[(ix, iy + 1)], vt[(ix, iy + 1)], vt[(ix + 1, iy + 1)]))
        if (ix - 1, iy) not in occ:
            bm.faces.new((vb[(ix, iy + 1)], vb[(ix, iy)], vt[(ix, iy)], vt[(ix, iy + 1)]))
        if (ix + 1, iy) not in occ:
            bm.faces.new((vb[(ix + 1, iy)], vb[(ix + 1, iy + 1)], vt[(ix + 1, iy + 1)], vt[(ix + 1, iy)]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_box_uv(bm, 1.0)
    me_top = bpy.data.meshes.new(f"{name}_Tope_m")
    bm.to_mesh(me_top)
    bm.free()
    me_top.materials.append(mats["counter_stone"])
    ob_top = bpy.data.objects.new(f"{name}_Tope", me_top)
    _link_parent(ob_top, col, root)

    # Zócalo trasero contra pared mosaico (Material_71)
    _add_box(col, root, f"{name}_Zocalo", (x0, x1, y0, y0 + 0.032, zt1, 0.945), mats["counter_stone"], 1.0)

    # Zócalo remetido oscuro (6.5 cm bajo cara frontal 31.680)
    _add_box(col, root, f"{name}_Zocalo_Frente", (23.30, 25.36, 31.585, 31.615, 0.000, 0.090), mats["baseboard"], 1.0)
    _add_box(col, root, f"{name}_Zocalo_Izq", (23.30, 23.33, 31.15, 31.585, 0.000, 0.090), mats["baseboard"], 1.0)

    # Estructura y marco frontal del gabinete (roble Poly Haven) -> 2 vanos de 0.97 m
    _add_box(col, root, f"{name}_Costado_Izq", (23.28, 23.32, 31.15, 31.68, 0.090, 0.815), mats["counter_base"], 0.80)
    _add_box(col, root, f"{name}_Costado_Der", (25.32, 25.36, 31.15, 31.68, 0.090, 0.815), mats["counter_base"], 0.80)
    _add_box(col, root, f"{name}_Parante_Central", (24.29, 24.35, 31.645, 31.680, 0.090, 0.815), mats["counter_base"], 0.80)
    _add_box(col, root, f"{name}_Faja_Sup", (23.32, 25.32, 31.645, 31.680, 0.755, 0.815), mats["counter_base"], 0.80)
    _add_box(col, root, f"{name}_Faja_Inf", (23.32, 25.32, 31.645, 31.680, 0.090, 0.130), mats["counter_base"], 0.80)

    # Interior hueco real de almacenamiento bajo las pozas
    _add_box(col, root, f"{name}_Int_Piso", (23.32, 25.32, 31.16, 31.645, 0.090, 0.112), mats["counter_base"], 0.80)
    _add_box(col, root, f"{name}_Int_Repisa", (23.32, 25.32, 31.16, 31.54, 0.420, 0.440), mats["counter_base"], 0.80)
    _add_box(col, root, f"{name}_Int_Fondo", (23.32, 25.32, 31.155, 31.175, 0.112, 0.755), mats["counter_base"], 0.80)
    _add_box(col, root, f"{name}_Int_Divisor", (24.30, 24.34, 31.175, 31.645, 0.112, 0.755), mats["counter_base"], 0.80)


def _add_floor_drain(col: bpy.types.Collection, root: bpy.types.Object, name: str, cx: float, cy: float, mats: dict[str, bpy.types.Material]) -> None:
    _add_cyl(col, root, f"{name}_Rim", (cx, cy, 0.001), (cx, cy, 0.008), 0.068, mats["drain_rim"], 20)
    _add_cyl(col, root, f"{name}_Hole", (cx, cy, 0.004), (cx, cy, 0.010), 0.048, mats["drain_dark"], 20)


def _relocate_senal_bano_mixto(root: bpy.types.Object, target_x: float = 20.42) -> float:
    """Reubica idempotentemente Senal_bano_norte_mixto_* junto a la entrada Oeste del croquis."""
    Ri = root.matrix_world.inverted()
    R3 = root.matrix_world.to_3x3()
    placa = bpy.data.objects.get("Senal_bano_norte_mixto_Placa")
    if placa is None or placa.type != "MESH" or not placa.bound_box:
        return 0.0
    pts = [Ri @ (placa.matrix_world @ Vector(c)) for c in placa.bound_box]
    cur_x = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
    dx = target_x - cur_x
    if abs(dx) < 0.005:
        return 0.0
    dw = R3 @ Vector((dx, 0.0, 0.0))
    for ob in bpy.data.objects:
        if ob.name.startswith("Senal_bano_norte_mixto_"):
            if ob.parent is not None:
                dp = ob.parent.matrix_world.inverted().to_3x3() @ dw
                ob.location = ob.location + dp
            else:
                ob.location = ob.location + dw
            ob.update_tag(refresh={"OBJECT"})
    return round(dx, 3)


def _cleanup_old_bano_norte(root: bpy.types.Object) -> dict[str, int]:
    """Elimina unicamente el interior antiguo inventado de Baño Norte (preserva 34v, Auditorio y Hall Norte)."""
    Ri = root.matrix_world.inverted()
    pb_col = bpy.data.collections.get(PB_COL_NAME)
    ceil_col = bpy.data.collections.get(PB_CEIL_COL_NAME)
    if pb_col is None:
        raise RuntimeError(f"Falta coleccion {PB_COL_NAME}")

    allowed_objs = set(pb_col.objects)
    if ceil_col is not None:
        allowed_objs |= set(ceil_col.objects)

    preserve_exact = {
        "Mesh_811", "Mesh_5645", "Mesh_27", "Mesh_1160", "Mesh_1161",
        "Mesh_830", "Mesh_831", "Mesh_765", "Mesh_766", "Mesh_767", "Mesh_768", "Mesh_769",
        "Mesh_788", "Mesh_788_top", "Mesh_789", "Mesh_789_top", "Mesh_790", "Mesh_791", "Mesh_792",
        "Mesh_803", "Mesh_804",
    }
    preserve_prefixes = (
        "IUAC_", "Senal_bano_norte_mixto_", "Puerta_w_lima_e_km_",
        "BN_Orig_", "BN_Este_", "BN_Oeste_", "BN_Pasillo_", "BN_Vest_", "BN_Drenaje_", "BN_Luz_",
        "BN_Mampara_", "BN_Sellado_", "BN_Sur_", "BN_Norte_", "BN_Oeste_",
    )

    explicit_del_names = {
        "Mesh_793", "Mesh_794", "Mesh_795",
        "Mesh_809", "Mesh_810",
        "Mesh_812", "Mesh_813", "Mesh_814", "Mesh_815", "Mesh_816", "Mesh_817", "Mesh_818",
        "Mesh_823", "Mesh_824", "Mesh_825", "Mesh_826", "Mesh_827", "Mesh_828", "Mesh_829",
        "Mesh_833", "Mesh_834",
        "Mesh_836", "Mesh_837", "Mesh_838", "Mesh_839", "Mesh_840", "Mesh_841", "Mesh_842", "Mesh_843",
        "Mesh_883", "Mesh_885", "Mesh_885_close",
        "Mesh_1157", "Mesh_1158", "Mesh_1159", "Mesh_26",
    }
    explicit_del_names |= {f"Mesh_{i}" for i in range(887, 907)}
    explicit_del_names |= {f"Mesh_{i}" for i in range(929, 932)}
    explicit_del_names |= {f"Mesh_{i}" for i in range(937, 963)}
    explicit_del_names |= {f"Mesh_{i}" for i in range(5547, 5565)}
    explicit_del_names |= {f"Mesh_{i}" for i in range(5583, 5600)}

    explicit_del_prefixes = (
        "Bano_Inodoro_002_", "Bano_Inodoro_003_", "Bano_Inodoro_004_",
        "Bano_Lav004_", "Bano_Lavamanos_004",
        "Puerta_w_bd_", "Puerta_w_corr_w_", "Luz_Banos_N",
    )

    removed = 0
    for ob in list(allowed_objs):
        if ob.name not in bpy.data.objects:
            continue
        if ob.name in preserve_exact or ob.name.startswith(preserve_prefixes):
            continue
        if ob.name in explicit_del_names or ob.name.startswith(explicit_del_prefixes):
            data = ob.data
            bpy.data.objects.remove(ob, do_unlink=True)
            if data is not None and data.users == 0 and isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
            removed += 1
            continue
        if ob.type == "EMPTY" and ob.instance_collection is not None:
            p = Ri @ ob.matrix_world.translation
            if 18.96 <= p.x <= 25.42 and 28.50 <= p.y <= 35.65 and -0.10 <= p.z <= 3.25:
                bpy.data.objects.remove(ob, do_unlink=True)
                removed += 1
                continue
        if ob.type == "MESH" and ob.data and ob.bound_box:
            pts = [Ri @ (ob.matrix_world @ Vector(c)) for c in ob.bound_box]
            x0, x1 = min(p.x for p in pts), max(p.x for p in pts)
            y0, y1 = min(p.y for p in pts), max(p.y for p in pts)
            z0, z1 = min(p.z for p in pts), max(p.z for p in pts)
            if (x1 - x0) < 7.0 and (y1 - y0) < 8.0 and x0 >= 18.96 and x1 <= 25.42 and y0 >= 28.50 and y1 <= 35.65 and z0 >= -0.05 and z1 <= 3.25:
                data = ob.data
                bpy.data.objects.remove(ob, do_unlink=True)
                if data is not None and data.users == 0 and isinstance(data, bpy.types.Mesh):
                    bpy.data.meshes.remove(data)
                removed += 1

    trimmed_rod = 0
    rod = bpy.data.objects.get("Rodapies_Faltantes_Globales")
    if rod is not None and rod.type == "MESH" and rod.data:
        if rod.data.users > 1:
            rod.data = rod.data.copy()
        bm = bmesh.new()
        bm.from_mesh(rod.data)
        to_b = Ri @ rod.matrix_world

        def _in_bn_rod(v_co: Vector) -> bool:
            c = to_b @ v_co
            return 18.92 <= c.x <= 25.44 and 28.44 <= c.y <= 35.75 and -0.05 <= c.z <= 1.20

        del_f = [f for f in bm.faces if any(_in_bn_rod(v.co) for v in f.verts)]
        if del_f:
            bmesh.ops.delete(bm, geom=del_f, context="FACES")
            bm.to_mesh(rod.data)
            rod.data.update()
            trimmed_rod = len(del_f)
        bm.free()

    return {"removed_old_objs": removed, "trimmed_rodapies_faces": trimmed_rod}


def _recreate_target_col() -> bpy.types.Collection:
    old = bpy.data.collections.get(TARGET_COL_NAME)
    if old is not None:
        for ob in list(old.objects):
            data = ob.data
            bpy.data.objects.remove(ob, do_unlink=True)
            if data is not None and data.users == 0:
                if isinstance(data, bpy.types.Mesh):
                    bpy.data.meshes.remove(data)
                elif isinstance(data, bpy.types.Light):
                    bpy.data.lights.remove(data)
        bpy.data.collections.remove(old)
    pb_col = bpy.data.collections[PB_COL_NAME]
    col = bpy.data.collections.new(TARGET_COL_NAME)
    pb_col.children.link(col)
    col.hide_viewport = False
    col.hide_render = False
    return col


def _add_area_light(col: bpy.types.Collection, root: bpy.types.Object, name: str, loc_l: tuple[float, float, float], energy: float, size_x: float, size_y: float, color: tuple[float, float, float] = (1.0, 0.97, 0.93)) -> bpy.types.Object:
    ld = bpy.data.lights.new(f"{name}_data", type="AREA")
    ld.shape = "RECTANGLE"
    ld.size = size_x
    ld.size_y = size_y
    ld.energy = energy
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    ob.parent = root
    ob.matrix_parent_inverse.identity()
    ob.location = loc_l
    ob.rotation_euler = (0.0, 0.0, 0.0)
    ob["pb_bn_orig"] = True
    col.objects.link(ob)
    return ob


def _build_bano_norte_croquis(col: bpy.types.Collection, root: bpy.types.Object, mats: dict[str, bpy.types.Material], tpls: dict[str, bpy.types.Collection]) -> dict[str, Any]:
    # 1. Piso granito gris PB (Bano_Piso_Granito_Gris.002) + losa superior (bloqueador de luz sobre plenum)
    _add_box(col, root, "BN_Orig_Piso", (18.96, 25.44, 28.44, 35.72, -0.10, 0.004), mats["floor"], 1.05)
    _add_box(col, root, "BN_Orig_Losa_Techo", (18.96, 25.48, 28.40, 35.74, 3.15, 3.22), mats["deck"], 1.0)

    # 2. Perimetro estructural y sellado de bahia SE no usada (X[20.24, 25.50], Y[28.38, 31.15])
    # Sellado al ras del vano eliminado Puerta INAC (Puerta_w_corr_w_0 / Mesh_793..795 en Y[27.44, 28.28])
    _add_box(col, root, "BN_Sellado_Puerta_INAC_Muro", (18.865, 19.015, 27.440, 28.280, 0.0, 2.150), mats["white_wall"], 1.0)
    _add_box(col, root, "BN_Sellado_Puerta_INAC_Zocalo", (18.859, 19.021, 27.440, 28.280, 0.0, 0.090), mats["baseboard"], 1.0)
    _add_box(col, root, "BN_Oeste_Muro_CorrLow", (18.87, 19.00, 28.44, 32.72, 0.0, 2.86), mats["white_wall"], 1.0)
    _add_box(col, root, "BN_Oeste_Muro_CorrPlenum", (18.87, 19.00, 28.44, 32.72, 2.86, 3.16), mats["plenum_grey"], 1.0)
    _add_box(col, root, "BN_Oeste_Muro_Bano", (18.87, 19.00, 32.72, 35.72, 0.0, 3.16), mats["white_wall"], 1.0)
    # Zócalos grafito PB (Material_40) en paredes blancas (continuos tras eliminar puertas Y=28.45 e Y=31.15)
    _add_box(col, root, "BN_Pasillo_Zocalo_O", (19.00, 19.012, 28.44, 32.65, 0.0, 0.09), mats["baseboard"], 1.0)
    _add_box(col, root, "BN_Pasillo_Zocalo_E", (20.108, 20.12, 28.38, 31.30, 0.0, 0.09), mats["baseboard"], 1.0)
    _add_box(col, root, "BN_Oeste_Zocalo_O", (19.00, 19.012, 32.79, 35.56, 0.0, 0.09), mats["baseboard"], 1.0)

    _add_box(col, root, "BN_Este_Muro_SE", (25.36, 25.50, 28.44, 31.15, 0.0, 3.16), mats["white_wall"], 1.0)
    _add_box(col, root, "BN_Este_Muro_Bano", (25.36, 25.50, 31.15, 35.72, 0.0, 3.16), mats["wall_3band"], 1.60, 3.20)

    # South wall bordering Hall Norte (Y=28.38..28.52): paso completamente ABIERTO en X[19.00, 20.12] sin puerta ni marco
    # Faja superior sella el desnivel entre techo Hall Norte (3.06 m) y cielo raso pasillo (2.84 m)
    _add_box(col, root, "BN_Sur_Pas_Faja_Techo", (19.00, 20.12, 28.38, 28.52, 2.840, 3.16), mats["white_wall"], 1.0)
    _add_box(col, root, "BN_Sur_HallNorte_Sellado", (20.24, 25.50, 28.38, 28.52, 0.0, 3.16), mats["white_wall"], 1.0)
    _add_box(col, root, "BN_Sur_HallNorte_Zocalo", (20.12, 25.36, 28.368, 28.380, 0.0, 0.09), mats["baseboard"], 1.0)
    _add_box(col, root, "BN_Sellado_SE_Oeste", (20.18, 20.24, 28.52, 31.01, 0.0, 3.16), mats["white_wall"], 1.0)

    # North wall (Y=35.56..35.74) con Bano_Pared_Azulejo_Franjas.001 (UV exacto U=x/1.60, V=z/3.20)
    # Ventana desplazada a X[21.82, 24.76] (1.40 m en Baño Oeste + 1.40 m en Baño Este, divisor central X[23.22, 23.36])
    _add_box(col, root, "BN_Norte_W_Solid", (19.00, 21.82, 35.56, 35.74, 0.0, 3.16), mats["wall_3band"], 1.60, 3.20)
    _add_box(col, root, "BN_Norte_Antepecho", (21.82, 24.76, 35.56, 35.74, 0.0, 2.08), mats["wall_3band"], 1.60, 3.20)
    _add_box(col, root, "BN_Norte_Dintel", (21.82, 24.76, 35.56, 35.74, 2.72, 3.16), mats["wall_3band"], 1.60, 3.20)
    _add_box(col, root, "BN_Norte_Ventana_Divisor", (23.22, 23.36, 35.56, 35.98, 2.08, 2.72), mats["alum_win"], 0.5)
    _add_box(col, root, "BN_Norte_Ventana_Glass_W", (21.86, 23.22, 35.68, 35.70, 2.12, 2.68), mats["win_glass"], 1.0)
    _add_box(col, root, "BN_Norte_Ventana_Glass_E", (23.36, 24.72, 35.68, 35.70, 2.12, 2.68), mats["win_glass"], 1.0)
    for mx in (21.82, 22.52, 24.02, 24.72):
        _add_box(col, root, f"BN_Norte_Ventana_M_{int(mx*100)}", (mx, mx + 0.04, 35.62, 35.72, 2.08, 2.72), mats["alum_win"], 0.5)
    _add_box(col, root, "BN_Norte_Ventana_Bot", (21.82, 24.76, 35.62, 35.72, 2.08, 2.12), mats["alum_win"], 0.5)
    _add_box(col, root, "BN_Norte_Ventana_Top", (21.82, 24.76, 35.62, 35.72, 2.68, 2.72), mats["alum_win"], 0.5)
    _add_box(col, root, "BN_Norte_E_Solid", (24.76, 25.36, 35.56, 35.74, 0.0, 3.16), mats["wall_3band"], 1.60, 3.20)

    # 3. Pasillo de acceso (71.png) + Vestibulo distribuidor (abierto en Y=28.45 e Y=31.15, cielo raso Z=2.84 m)
    _add_box(col, root, "BN_Pasillo_MuroE_Low", (20.12, 20.24, 28.38, 31.30, 0.0, 2.86), mats["white_wall"], 1.0)
    _add_box(col, root, "BN_Pasillo_MuroE_Plenum", (20.12, 20.24, 28.38, 31.30, 2.86, 3.16), mats["plenum_grey"], 1.0)

    _add_box(col, root, "BN_Vest_Jamba_NL", (19.00, 19.12, 32.65, 32.79, 0.0, 2.12), mats["white_wall"], 1.0)
    _add_box(col, root, "BN_Vest_Jamba_NR", (20.00, 20.12, 32.65, 32.79, 0.0, 2.12), mats["white_wall"], 1.0)
    _add_box(col, root, "BN_Vest_Dintel_N", (19.00, 20.12, 32.65, 32.79, 2.12, 2.845), mats["white_wall"], 1.0)
    _add_box(col, root, "BN_Vest_Plenum_N", (19.00, 20.12, 32.65, 32.79, 2.845, 3.16), mats["plenum_grey"], 1.0)
    _add_doorframe(col, root, "BN_Vest_Marco_Norte", "Y", 32.72, 19.12, 20.00, 0.16, 2.12, mats["black_frame"])
    _add_box(col, root, "BN_Vest_Marco_Norte_Tope_L", (19.165, 19.177, 32.736, 32.752, 0.0, 2.075), mats["black_frame"], 0.5)
    _add_box(col, root, "BN_Vest_Marco_Norte_Tope_R", (19.943, 19.955, 32.736, 32.752, 0.0, 2.075), mats["black_frame"], 0.5)
    _add_box(col, root, "BN_Vest_Marco_Norte_Tope_T", (19.165, 19.955, 32.736, 32.752, 2.063, 2.075), mats["black_frame"], 0.5)

    _add_box(col, root, "BN_Vest_Jamba_EN", (20.12, 20.24, 32.20, 32.65, 0.0, 2.845), mats["white_wall"], 1.0)
    _add_box(col, root, "BN_Vest_Dintel_E", (20.12, 20.24, 31.30, 32.20, 2.12, 2.845), mats["white_wall"], 1.0)
    _add_box(col, root, "BN_Vest_Plenum_E", (20.12, 20.24, 31.30, 32.65, 2.845, 3.16), mats["plenum_grey"], 1.0)
    _add_doorframe(col, root, "BN_Vest_Marco_Este", "X", 20.18, 31.30, 32.20, 0.16, 2.12, mats["black_frame"])
    _add_box(col, root, "BN_Vest_Marco_Este_Tope_L", (20.196, 20.212, 31.345, 31.357, 0.0, 2.075), mats["black_frame"], 0.5)
    _add_box(col, root, "BN_Vest_Marco_Este_Tope_R", (20.196, 20.212, 32.143, 32.155, 0.0, 2.075), mats["black_frame"], 0.5)
    _add_box(col, root, "BN_Vest_Marco_Este_Tope_T", (20.196, 20.212, 31.345, 32.155, 2.063, 2.075), mats["black_frame"], 0.5)

    # 4. Mampara divisoria central CURVA blanca al ras del cielo raso (Z=2.845)
    _build_croquis_curved_divider(col, root, mats["white_wall"])

    # 5. Baño Oeste (X[19.00, 23.22] = 4.22 m, Y[32.79, 35.56]): DUCHA izq (3.16 m) + WC angosto der (0.94 m)
    _add_box(col, root, "BN_Oeste_Tabique_WC", (22.16, 22.28, 34.26, 35.56, 0.0, 1.90), mats["wall_3band"], 1.60, 3.20)
    # Jambas delgadas grafito PB -> vano libre X[22.385, 23.115] = 0.73 m
    _add_box(col, root, "BN_Oeste_WC_Jamba_L", (22.28, 22.385, 34.26, 34.33, 0.0, 1.90), mats["baseboard"], 0.5)
    _add_box(col, root, "BN_Oeste_WC_Jamba_R", (23.115, 23.22, 34.26, 34.33, 0.0, 1.90), mats["baseboard"], 0.5)
    # Ducha Oeste izquierda (X[19.00, 22.16]): brocal, drenaje, barra anclada Z=1.84 + soporte techo y cortina recogida Oeste
    _add_box(col, root, "BN_Oeste_Ducha_Brocal", (19.00, 22.16, 34.26, 34.34, 0.0, 0.08), mats["wall_3band"], 1.60, 3.20)
    _add_floor_drain(col, root, "BN_Drenaje_Oeste_Ducha", 20.55, 34.90, mats)
    _add_cyl(col, root, "BN_Oeste_Ducha_Barra", (19.00, 34.30, 1.84), (22.16, 34.30, 1.84), 0.013, mats["chrome"], 14)
    _add_cyl(col, root, "BN_Oeste_Ducha_Barra_Soporte", (20.58, 34.30, 1.84), (20.58, 34.30, 2.842), 0.008, mats["chrome"], 12)
    _add_pleated_curtain(col, root, "BN_Oeste_Ducha_Cortina", 19.02, 19.34, 34.30, 0.022, 0.10, 1.82, mats["shower_curtain"], pleats=5)

    # 6. Baño Este: Pasillo X[20.24, 25.36], Y[31.15, 32.65] + zona cubículos X[23.36, 25.36] = 2.00 m (2.5 losas)
    # DOS cubículos EXACTAMENTE IGUALES: DUCHA izq (0.94 m) + WC der (0.94 m)
    _add_box(col, root, "BN_Este_MuroS_Mos", (20.24, 25.36, 31.01, 31.15, 0.0, 2.845), mats["mosaic_white"], 1.60, 3.20)
    _add_box(col, root, "BN_Este_MuroS_Verde", (20.24, 25.36, 31.01, 31.15, 2.845, 3.16), mats["green_frieze"], 1.0)
    _add_box(col, root, "BN_Este_Pilastra_Lav", (23.14, 23.26, 31.15, 31.25, 0.0, 2.845), mats["white_wall"], 1.0)

    # Mesón (Material_71 tope + Material_61 base madera) con 2 calados reales + espejo panorámico Sur
    _add_sink_counter_with_cutouts(col, root, "BN_Este_Meson_Lavamanos", mats)
    _add_box(col, root, "BN_Este_Espejo_Vidrio", (23.36, 25.28, 31.166, 31.178, 1.06, 1.88), mats["mirror"], 1.0)
    _add_box(col, root, "BN_Este_Espejo_Marco_L", (23.338, 23.360, 31.158, 31.182, 1.038, 1.902), mats["chrome"], 0.5)
    _add_box(col, root, "BN_Este_Espejo_Marco_R", (25.280, 25.302, 31.158, 31.182, 1.038, 1.902), mats["chrome"], 0.5)
    _add_box(col, root, "BN_Este_Espejo_Marco_T", (23.360, 25.280, 31.158, 31.182, 1.880, 1.902), mats["chrome"], 0.5)
    _add_box(col, root, "BN_Este_Espejo_Marco_B", (23.360, 25.280, 31.158, 31.182, 1.038, 1.060), mats["chrome"], 0.5)

    # Tabique central centrado en X[23.36, 25.36] (ducha X[23.36, 24.30]=0.94 m, WC X[24.42, 25.36]=0.94 m) + pilastra esbelta
    _add_box(col, root, "BN_Este_Tabique_WC", (24.30, 24.42, 34.26, 35.56, 0.0, 1.90), mats["wall_3band"], 1.60, 3.20)
    _add_box(col, root, "BN_Este_Pilastra_Ducto", (25.20, 25.36, 34.26, 34.52, 0.0, 2.18), mats["wall_3band"], 1.60, 3.20)
    # Jambas delgadas grafito PB -> vano libre X[24.445, 25.175] = 0.73 m
    _add_box(col, root, "BN_Este_WC_Jamba_L", (24.42, 24.445, 34.26, 34.33, 0.0, 1.90), mats["baseboard"], 0.5)
    _add_box(col, root, "BN_Este_WC_Jamba_R", (25.175, 25.20, 34.26, 34.33, 0.0, 1.90), mats["baseboard"], 0.5)

    # Ducha Baño Este izquierda (X[23.36, 24.30] = 0.94 m): brocal, drenaje, barra anclada Z=1.84 y cortina recogida
    _add_box(col, root, "BN_Este_Ducha_Brocal", (23.36, 24.30, 34.26, 34.34, 0.0, 0.08), mats["wall_3band"], 1.60, 3.20)
    _add_floor_drain(col, root, "BN_Drenaje_Este_Ducha", 23.83, 34.95, mats)
    _add_cyl(col, root, "BN_Este_Ducha_Barra", (23.36, 34.30, 1.84), (24.30, 34.30, 1.84), 0.013, mats["chrome"], 14)
    _add_pleated_curtain(col, root, "BN_Este_Ducha_Cortina", 23.38, 23.62, 34.30, 0.022, 0.10, 1.82, mats["shower_curtain"], pleats=5)

    # 7. Cielo raso modular limpio y completo a Z=2.840 m (12 cm sobre ventana Norte Z=2.72 m) + rejilla T sin solapes
    _add_box(col, root, "BN_Techo_Base_Pasillo", (19.00, 20.12, 28.45, 31.15, 2.840, 2.865), mats["ceil_tile"], 0.60)
    _add_box(col, root, "BN_Techo_Base_Banos", (19.00, 25.36, 31.15, 35.56, 2.840, 2.865), mats["ceil_tile"], 0.60)
    _build_tgrid_mesh(
        col, root, "BN_Techo_Rejilla_T_Pasillo",
        xs=[19.26, 19.86],
        ys=[28.54, 29.14, 29.74, 30.34, 30.94],
        x_span=(19.00, 20.12), y_span=(28.45, 31.15),
        z0=2.832, z1=2.842, mat=mats["tgrid"],
    )
    _build_tgrid_mesh(
        col, root, "BN_Techo_Rejilla_T_Banos",
        xs=[19.26, 19.86, 20.46, 21.06, 21.66, 22.26, 22.86, 23.46, 24.06, 24.66, 25.26],
        ys=[31.17, 31.77, 32.37, 32.97, 33.57, 34.17, 34.77, 35.37],
        x_span=(19.00, 25.36), y_span=(31.15, 35.56),
        z0=2.832, z1=2.842, mat=mats["tgrid"],
    )

    # 8. Instancias de colecciones (19 Collection Instances -> cero duplicación de mallas/RAM!)
    tpl_lav = bpy.data.collections.get("Bano_Hombre_Tpl_Lavamanos_BK")
    tpl_wc = bpy.data.collections.get("Comedor_Tpl_WC_BK")
    tpl_paper = bpy.data.collections.get("Comedor_Tpl_PaperHolder_BK")
    tpl_soap = bpy.data.collections.get("Serv_Tpl_soap_dispenser")
    assert tpl_lav is not None, "Falta coleccion plantilla Bano_Hombre_Tpl_Lavamanos_BK"
    assert tpl_wc is not None, "Falta coleccion plantilla Comedor_Tpl_WC_BK"
    assert tpl_paper is not None, "Falta coleccion plantilla Comedor_Tpl_PaperHolder_BK"
    assert tpl_soap is not None, "Falta coleccion plantilla Serv_Tpl_soap_dispenser"

    inst_specs = [
        # 7 paneles LED 60x60 cm centrados exactos en celdas de la rejilla T (Z=2.840)
        ("BN_LED_Inst_01", tpls["led_panel"], (19.56, 30.04, 2.840), 0.0),
        ("BN_LED_Inst_02", tpls["led_panel"], (19.56, 32.07, 2.840), 0.0),
        ("BN_LED_Inst_03", tpls["led_panel"], (20.16, 33.87, 2.840), 0.0),
        ("BN_LED_Inst_04", tpls["led_panel"], (21.96, 33.87, 2.840), 0.0),
        ("BN_LED_Inst_05", tpls["led_panel"], (21.36, 32.07, 2.840), 0.0),
        ("BN_LED_Inst_06", tpls["led_panel"], (24.36, 32.07, 2.840), 0.0),
        ("BN_LED_Inst_07", tpls["led_panel"], (24.36, 33.87, 2.840), 0.0),
        # 2 lavamanos empotrados en mesón Sur Baño Este (grifería contra pared Sur, mirando +Y)
        ("BN_Este_Lavamanos_Inst_1", tpl_lav, (23.84, 31.44, 0.860), math.pi * 0.5),
        ("BN_Este_Lavamanos_Inst_2", tpl_lav, (24.80, 31.44, 0.860), math.pi * 0.5),
        # 2 dispensadores de jabón sobre el mesón
        ("BN_Este_Jabon_Inst_1", tpl_soap, (23.48, 31.30, 0.865), 0.0),
        ("BN_Este_Jabon_Inst_2", tpl_soap, (24.32, 31.30, 0.865), 0.0),
        # 4 puertas empotradas Shaker del gabinete bajo lavamanos (remetidas 12 mm, holgura 4 mm)
        ("BN_Este_Gab_Puerta_Inst_1", tpls["cabinet_door"], (23.324, 31.648, 0.134), 0.0),
        ("BN_Este_Gab_Puerta_Inst_2", tpls["cabinet_door"], (23.807, 31.648, 0.134), 0.0),
        ("BN_Este_Gab_Puerta_Inst_3", tpls["cabinet_door"], (24.354, 31.648, 0.134), 0.0),
        ("BN_Este_Gab_Puerta_Inst_4", tpls["cabinet_door"], (24.837, 31.648, 0.134), 0.0),
        # Baño Oeste izq (3.16 m): DUCHA (instancia #1)
        ("BN_Oeste_Ducha_Inst_1", tpls["shower"], (20.55, 35.55, 0.0), 0.0),
        # Baño Oeste der (angosto 0.94 m): WC + portapapel + puerta madera abierta hacia afuera (-105°)
        ("BN_Oeste_WC_Inst_1", tpl_wc, (22.75, 35.53, 0.004), math.pi * 0.5),
        ("BN_Oeste_Papel_Inst_1", tpl_paper, (22.282, 34.95, 0.72), math.pi * 0.5),
        ("BN_Oeste_Puerta_WC_Inst", tpls["cubicle_door"], (23.115, 34.28, 0.0), math.radians(-105.0)),
        # Baño Este izq (0.94 m): DUCHA (instancia #2)
        ("BN_Este_Ducha_Inst_1", tpls["shower"], (23.83, 35.55, 0.0), 0.0),
        # Baño Este der (0.94 m, IGUAL): WC + portapapel + puerta madera abierta hacia afuera (-105°)
        ("BN_Este_WC_Inst_1", tpl_wc, (24.89, 35.53, 0.004), math.pi * 0.5),
        ("BN_Este_Papel_Inst_1", tpl_paper, (24.422, 34.95, 0.72), math.pi * 0.5),
        ("BN_Este_Puerta_WC_Inst", tpls["cubicle_door"], (25.175, 34.28, 0.0), math.radians(-105.0)),
        # 2 puertas principales de entrada en vestíbulo (entreabiertas hacia adentro, sin bloquear paso)
        ("BN_Vest_Puerta_Norte_Inst", tpls["entrance_door_west"], (19.165, 32.796, 0.0), math.radians(70.0)),
        ("BN_Vest_Puerta_Este_Inst", tpls["entrance_door_east"], (20.256, 32.155, 0.0), math.radians(-5.0)),
    ]
    for nm, tcol, loc_l, rz in inst_specs:
        _place_collection_instance(col, root, nm, tcol, loc_l, rot_z=rz)

    # 9. Drenajes circulares de piso secos (BN_Drenaje_Este_1 eliminado a pedido del usuario)
    _add_floor_drain(col, root, "BN_Drenaje_Este_2", 23.62, 32.85, mats)
    _add_floor_drain(col, root, "BN_Drenaje_Oeste_1", 20.55, 33.65, mats)

    # 10. Iluminacion interior equilibrada bajo cielo raso Z=2.84 m (evita sobreexposición PBR)
    _add_area_light(col, root, "BN_Luz_Pasillo_S", (19.56, 30.04, 2.78), 50.0, 0.55, 0.55)
    _add_area_light(col, root, "BN_Luz_Vestibulo", (19.56, 32.07, 2.78), 45.0, 0.55, 0.55)
    _add_area_light(col, root, "BN_Luz_Oeste_Main", (21.10, 34.15, 2.78), 90.0, 2.20, 1.40)
    _add_area_light(col, root, "BN_Luz_Este_Aisle", (22.90, 32.07, 2.78), 95.0, 2.60, 0.70)
    _add_area_light(col, root, "BN_Luz_Este_Stalls", (24.36, 33.87, 2.78), 90.0, 1.40, 1.40)

    return {"objects_created": len(col.objects), "instances_created": len(inst_specs)}


def _run_assertions(root: bpy.types.Object) -> dict[str, Any]:
    bpy.context.view_layer.update()
    R = root.matrix_world
    Ri = R.inverted()

    unpacked = [im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None]
    marco_inf = bpy.data.objects.get("IUAC_34v_BN_Marco_Inf")
    assert marco_inf is not None, "Exterior IUAC_34v_BN_Marco_Inf missing"
    assert bpy.data.objects.get("IUAC_34v_Muro_u9_u10_Antepecho") is not None, "Exterior IUAC_34v_Muro_u9_u10_Antepecho missing"
    assert bpy.data.objects.get("Mesh_811") is not None, "Auditorio wall Mesh_811 missing"
    assert bpy.data.objects.get("Mesh_27") is not None, "Hall Norte floor Mesh_27 missing"
    assert bpy.data.objects.get("Puerta_w_corr_w_0") is None, "Puerta_w_corr_w_0 should have been removed"
    assert bpy.data.objects.get("Mesh_793") is None, "Mesh_793 should have been removed"
    assert bpy.data.objects.get("BN_Pasillo_Marco_Sur_L") is None, "BN_Pasillo_Marco_Sur_L should not exist"
    assert bpy.data.objects.get("BN_Vest_Marco_Sur_L") is None, "BN_Vest_Marco_Sur_L should not exist"
    assert bpy.data.objects.get("BN_Drenaje_Este_1_Rim") is None, "BN_Drenaje_Este_1_Rim should not exist"
    m_pts = [Ri @ (marco_inf.matrix_world @ Vector(c)) for c in marco_inf.bound_box]
    mx0, mx1 = min(p.x for p in m_pts), max(p.x for p in m_pts)
    assert abs(mx0 - 21.82) <= 0.01 and abs(mx1 - 24.76) <= 0.01, (
        f"IUAC_34v_BN_Marco_Inf X bounds mismatch: [{mx0:.3f}, {mx1:.3f}]"
    )

    pb_col = bpy.data.collections.get(PB_COL_NAME)
    stray_inst = [
        o.name for o in (pb_col.all_objects if pb_col else [])
        if o.type == "EMPTY" and o.instance_collection is not None and not o.name.startswith("BN_")
        and (lambda p: 18.96 <= p.x <= 25.42 and 28.50 <= p.y <= 35.65 and -0.10 <= p.z <= 3.25)(Ri @ o.matrix_world.translation)
    ]
    assert not stray_inst, f"Stray EMPTY instances left inside Baño Norte: {stray_inst}"

    bn_col = bpy.data.collections.get(TARGET_COL_NAME)
    bn_insts = [
        o for o in (bn_col.objects if bn_col else [])
        if o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection is not None
    ]
    assert len(bn_insts) == 25, f"Expected 25 Baño Norte Collection Instances, got {len(bn_insts)}"
    neg_scale = [
        o.name for o in (bn_col.objects if bn_col else [])
        if o.scale.x < 0 or o.scale.y < 0 or o.scale.z < 0
    ]
    assert not neg_scale, f"Negative scale found in PB_Bano_Norte_Original: {neg_scale}"

    scene_linked = set()

    def _collect_linked(cc: bpy.types.Collection) -> None:
        for ch in cc.children:
            scene_linked.add(ch.name)
            _collect_linked(ch)

    _collect_linked(bpy.context.scene.collection)
    tpl_names = (
        "_Tpl_BN_Panel_LED_60x60",
        "_Tpl_BN_Puerta_Cubiculo",
        "_Tpl_BN_Ducha_Regadera",
        "_Tpl_BN_Puerta_Gabinete",
        "_Tpl_BN_Puerta_Entrada_Oeste",
        "_Tpl_BN_Puerta_Entrada_Este",
    )
    bad_linked = [tn for tn in tpl_names if tn in scene_linked or bpy.data.collections.get(tn) is None]
    assert not bad_linked, f"Template collections missing or wrongly linked to scene: {bad_linked}"
    tpl_unlinked = True

    saved_lc: list[tuple[bpy.types.LayerCollection, bool]] = []

    def _enable_pb(lc: bpy.types.LayerCollection, chain: list[bpy.types.LayerCollection]) -> bool:
        cur = chain + [lc]
        if lc.collection.name in (PB_COL_NAME, TARGET_COL_NAME):
            for item in cur:
                if item.exclude:
                    saved_lc.append((item, True))
                    item.exclude = False
            return True
        found = False
        for ch in lc.children:
            if _enable_pb(ch, cur):
                found = True
        return found

    _enable_pb(bpy.context.view_layer.layer_collection, [])
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()

    def _clear_ray(p0: tuple[float, float, float], p1: tuple[float, float, float]) -> dict[str, Any]:
        v0 = R @ Vector(p0)
        v1 = R @ Vector(p1)
        d = v1 - v0
        dist = d.length
        ok, loc_w, _, _, hit_ob, _ = bpy.context.scene.ray_cast(deps, v0, d.normalized(), distance=dist)
        return {
            "clear": not ok,
            "hit": hit_ob.name if ok and hit_ob else None,
            "hit_local": [round(c, 3) for c in (Ri @ loc_w)] if ok else None,
        }

    try:
        checks = {
            "hall_to_corr": _clear_ray((19.56, 27.80, 1.2), (19.56, 30.00, 1.2)),
            "corr_to_vest": _clear_ray((19.56, 30.00, 1.2), (19.56, 31.85, 1.2)),
            "vest_to_west": _clear_ray((19.56, 31.85, 1.2), (19.56, 33.75, 1.2)),
            "west_to_stall_entry": _clear_ray((19.56, 33.75, 1.2), (22.70, 33.75, 1.2)),
            "west_into_stall": _clear_ray((22.70, 33.75, 1.2), (22.70, 34.80, 1.2)),
            "vest_to_east_aisle": _clear_ray((19.56, 31.85, 1.2), (23.75, 32.00, 1.2)),
            "east_aisle_to_shower": _clear_ray((23.75, 32.00, 1.2), (23.83, 34.80, 1.2)),
            "east_into_wc": _clear_ray((24.75, 33.40, 1.2), (24.75, 34.80, 1.2)),
            "window_west_ext_clear": _clear_ray((22.55, 35.80, 2.40), (22.55, 36.50, 2.40)),
            "window_east_ext_clear": _clear_ray((24.10, 35.80, 2.40), (24.10, 36.50, 2.40)),
        }
    finally:
        for item, ex in saved_lc:
            item.exclude = ex

    return {
        "unpacked_count": len(unpacked),
        "unpacked_sample": unpacked[:10],
        "bn_instances": len(bn_insts),
        "tpl_unlinked": tpl_unlinked,
        "negative_scale_count": len(neg_scale),
        "ext_window_x_bounds": [round(mx0, 3), round(mx1, 3)],
        "raycasts": checks,
    }


def _sync_exterior_north_window(root: bpy.types.Object, win_x0: float = 21.82, win_x1: float = 24.76) -> dict[str, Any]:
    """Desplaza in-place los 8 boxes exteriores IUAC_34v_* de la ventana Norte para alinearlos con la mampara curva."""
    hole_x0 = win_x0 + 0.02
    hole_x1 = win_x1 - 0.02
    specs = [
        ("IUAC_34v_Muro_u9_u10_Izq", (20.50, hole_x0, 35.75, 36.05, 0.00, 4.39), 1.0),
        ("IUAC_34v_Muro_u9_u10_Antepecho", (hole_x0, hole_x1, 35.75, 36.05, 0.00, 2.10), 1.0),
        ("IUAC_34v_Muro_u9_u10_Dintel", (hole_x0, hole_x1, 35.75, 36.05, 2.70, 4.39), 1.0),
        ("IUAC_34v_Muro_u9_u10_Der", (hole_x1, 42.46, 35.75, 36.05, 0.00, 4.39), 1.0),
        ("IUAC_34v_BN_Marco_Inf", (win_x0, win_x1, 35.98, 36.07, 2.08, 2.13), 0.5),
        ("IUAC_34v_BN_Marco_Sup", (win_x0, win_x1, 35.98, 36.07, 2.67, 2.72), 0.5),
        ("IUAC_34v_BN_Marco_Izq", (win_x0, win_x0 + 0.05, 35.98, 36.07, 2.13, 2.67), 0.5),
        ("IUAC_34v_BN_Marco_Der", (win_x1 - 0.05, win_x1, 35.98, 36.07, 2.13, 2.67), 0.5),
    ]
    updated: list[str] = []
    for nm, (x0, x1, y0, y1, z0, z1), uv_tile in specs:
        ob = bpy.data.objects.get(nm)
        if ob is None or ob.type != "MESH" or ob.data is None:
            raise RuntimeError(f"Exterior window object missing or invalid: {nm}")
        if ob.parent != root:
            raise RuntimeError(f"Unexpected parent on {nm}: {ob.parent.name if ob.parent else None}")
        if any(abs(s - 1.0) > 1e-4 for s in ob.scale) or ob.location.length > 1e-4:
            raise RuntimeError(f"Unexpected non-unit transform on {nm}: loc={tuple(ob.location)} scale={tuple(ob.scale)}")
        if ob.data.users > 1:
            ob.data = ob.data.copy()
        old_mats = list(ob.data.materials)
        bm = bmesh.new()
        mat_x = Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1))) @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=mat_x)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.normal_update()
        _assign_box_uv(bm, uv_tile)
        bm.to_mesh(ob.data)
        bm.free()
        if len(ob.data.materials) == 0 and old_mats:
            for mt in old_mats:
                ob.data.materials.append(mt)
        ob.data.update()
        ob.update_tag(refresh={"DATA"})
        updated.append(nm)
    bpy.context.view_layer.update()
    return {"win_x": [win_x0, win_x1], "hole_x": [hole_x0, hole_x1], "updated": updated}


def main() -> int:
    t0 = time.time()
    args = _parse_args(sys.argv)
    root = bpy.data.objects.get(ROOT_NAME)
    assert root is not None, f"Falta {ROOT_NAME}"

    report: dict[str, Any] = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "blender": bpy.app.version_string,
        "layout": "croquis_usuario_v5_mampara_extendida_cubiculos_iguales_ventana_desplazada",
    }
    report["cleanup"] = _cleanup_old_bano_norte(root)
    report["senal_shifted_dx_m"] = _relocate_senal_bano_mixto(root, target_x=20.42)
    report["ext_window_sync"] = _sync_exterior_north_window(root, win_x0=21.82, win_x1=24.76)
    col = _recreate_target_col()
    mats = _build_materials(root)
    tpls = _build_bn_templates(mats)
    report["build"] = _build_bano_norte_croquis(col, root, mats, tpls)
    report["assertions"] = _run_assertions(root)

    if args.output:
        for im in list(bpy.data.images):
            if im.users == 0 and im.name.startswith("oak_veneer_01_") and ".00" in im.name:
                bpy.data.images.remove(im)
        bpy.ops.file.pack_all()
        out_p = Path(args.output).resolve()
        tmp_p = out_p.with_suffix(".tmp.blend")
        if tmp_p.exists():
            tmp_p.unlink()
        bpy.ops.wm.save_as_mainfile(filepath=str(tmp_p), compress=True)
        os.replace(tmp_p, out_p)
        report["saved_to"] = str(out_p)
        report["saved_size_bytes"] = out_p.stat().st_size

    report["elapsed_s"] = round(time.time() - t0, 2)
    if args.report_json:
        rp = Path(args.report_json)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("[PB_BANO_NORTE_DONE]", json.dumps(report, ensure_ascii=False), flush=True)
    assert report["assertions"]["unpacked_count"] == 0, f"Unpacked images: {report['assertions']['unpacked_sample']}"
    blocked = {k: v for k, v in report["assertions"]["raycasts"].items() if not v["clear"]}
    assert not blocked, f"Blocked Baño Norte raycasts: {blocked}"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
