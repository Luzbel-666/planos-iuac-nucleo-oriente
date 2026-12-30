#!/usr/bin/env python3
"""
scripts/realismo/fase3_construir_ciudad_ese_instanciada.py

Fase 3B — Ciudad ESE Hibrida de 3 Capas (anti-deformacion, < 50 MB RAM,
0 texturas de imagen, 0 Realize Instances):
  - Capa A: CiudadESE_Hero_Extruidos (~150-240 poligonos reales ML/OSM en A1)
  - Capa B: CiudadESE_Tejido_Pts (10 arquetipos a escala metrica real 00..09
            + compensacion TexCoord.Object * INSTANCER('scale_xyz'))
  - Capa C: CiudadESE_DetallesAzotea_Pts (tanques azul/negro, A/C, extractores 1:1)

Uso:
  blender --factory-startup --background <blend> --python-exit-code 1 \
    --python scripts/realismo/fase3_construir_ciudad_ese_instanciada.py -- \
    --blend escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend \
    --report-json renders/trabajo/00_realismo_qa/entorno_ese_l9/fase3b_ciudad_report.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import safe_save_blend  # noqa: E402
from realismo.fase1_saneamiento_ese_y_fsx import filter_point_cloud_preserve_attrs  # noqa: E402

CACHE_DIR = REPO_ROOT / "escenas" / "assets" / "entorno_50km"
IN_NPZ = CACHE_DIR / "ciudad_ese_instancias_v9.npz"
HERO_JSON = CACHE_DIR / "ciudad_ese_hero_polys.json"


def _set_spec(bsdf: Any, val: float) -> None:
    sock = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if sock is not None:
        sock.default_value = val


def _mix_rgba(nt: Any, blend_type: str = "MIX") -> tuple[Any, Any, Any, Any, Any]:
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = blend_type
        return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
    except Exception:
        n = nt.nodes.new("ShaderNodeMixRGB")
        n.blend_type = blend_type
        return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]


def _add_metric_object_coords(nt: Any, use_instancer: bool) -> Any:
    tc = nt.nodes.new("ShaderNodeTexCoord")
    if not use_instancer:
        return tc.outputs["Object"]
    sc = nt.nodes.new("ShaderNodeAttribute")
    sc.attribute_type = "INSTANCER"
    sc.attribute_name = "scale_xyz"
    vm = nt.nodes.new("ShaderNodeVectorMath")
    vm.operation = "MULTIPLY"
    nt.links.new(tc.outputs["Object"], vm.inputs[0])
    nt.links.new(sc.outputs["Vector"], vm.inputs[1])
    return vm.outputs["Vector"]


def _build_wall_mat(bpy: Any, name: str, use_instancer: bool) -> Any:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.78
    _set_spec(bsdf, 0.22)

    coords = _add_metric_object_coords(nt, use_instancer)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(coords, sep.inputs["Vector"])

    # Proyeccion vertical fachada X+Y vs Z para patron de ventanas metrico (1.2x1.1 m, piso 3.0 m)
    add_xy = nt.nodes.new("ShaderNodeMath")
    add_xy.operation = "ADD"
    nt.links.new(sep.outputs["X"], add_xy.inputs[0])
    nt.links.new(sep.outputs["Y"], add_xy.inputs[1])
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])

    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Brick Width"].default_value = 2.8
    brick.inputs["Row Height"].default_value = 3.2
    brick.inputs["Mortar Size"].default_value = 1.75
    brick.inputs["Mortar Smooth"].default_value = 0.05
    brick.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
    brick.inputs["Color2"].default_value = (1.0, 1.0, 1.0, 1.0)
    brick.inputs["Mortar"].default_value = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(comb.outputs["Vector"], brick.inputs["Vector"])

    # En TexBrick: Fac=1.0 es mortero (muro) y Fac=0.0 es ladrillo (ventana ~1.05x1.45 m)
    win_inv = nt.nodes.new("ShaderNodeMath")
    win_inv.operation = "SUBTRACT"
    win_inv.use_clamp = True
    win_inv.inputs[0].default_value = 1.0
    nt.links.new(brick.outputs["Fac"], win_inv.inputs[1])

    # Ocultar ventanas en zocalo/planta baja (Z < 1.1 m)
    mr_wz = nt.nodes.new("ShaderNodeMapRange")
    mr_wz.clamp = True
    mr_wz.inputs["From Min"].default_value = 0.9
    mr_wz.inputs["From Max"].default_value = 1.2
    mr_wz.inputs["To Min"].default_value = 0.0
    mr_wz.inputs["To Max"].default_value = 1.0
    nt.links.new(sep.outputs["Z"], mr_wz.inputs["Value"])

    # Romper monotonia en galpones/medianeras (~55% panos lisos sin ventanas)
    ns_win = nt.nodes.new("ShaderNodeTexNoise")
    ns_win.inputs["Scale"].default_value = 0.14
    ns_win.inputs["Detail"].default_value = 1.5
    nt.links.new(coords, ns_win.inputs["Vector"])
    mr_wn = nt.nodes.new("ShaderNodeMapRange")
    mr_wn.clamp = True
    mr_wn.inputs["From Min"].default_value = 0.44
    mr_wn.inputs["From Max"].default_value = 0.52
    mr_wn.inputs["To Min"].default_value = 0.0
    mr_wn.inputs["To Max"].default_value = 1.0
    nt.links.new(ns_win.outputs["Fac"], mr_wn.inputs["Value"])

    win_mz = nt.nodes.new("ShaderNodeMath")
    win_mz.operation = "MULTIPLY"
    win_mz.use_clamp = True
    nt.links.new(win_inv.outputs["Value"], win_mz.inputs[0])
    nt.links.new(mr_wz.outputs["Result"], win_mz.inputs[1])

    win_mask = nt.nodes.new("ShaderNodeMath")
    win_mask.operation = "MULTIPLY"
    win_mask.use_clamp = True
    nt.links.new(win_mz.outputs["Value"], win_mask.inputs[0])
    nt.links.new(mr_wn.outputs["Result"], win_mask.inputs[1])

    attr_w = nt.nodes.new("ShaderNodeAttribute")
    attr_w.attribute_type = "INSTANCER" if use_instancer else "GEOMETRY"
    attr_w.attribute_name = "wall_tint"

    # Variacion sutil en base (suciedad Z < 1.2 m)
    mr_z = nt.nodes.new("ShaderNodeMapRange")
    mr_z.clamp = True
    mr_z.inputs["From Min"].default_value = 0.0
    mr_z.inputs["From Max"].default_value = 1.2
    mr_z.inputs["To Min"].default_value = 0.68
    mr_z.inputs["To Max"].default_value = 1.0
    nt.links.new(sep.outputs["Z"], mr_z.inputs["Value"])

    _, dfac, dc1, dc2, dcol = _mix_rgba(nt, "MULTIPLY")
    dfac.default_value = 1.0
    nt.links.new(attr_w.outputs["Color"], dc1)
    nt.links.new(mr_z.outputs["Result"], dc2)

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 4
    ao.only_local = True
    ao.inputs["Distance"].default_value = 4.0
    mr_ao = nt.nodes.new("ShaderNodeMapRange")
    mr_ao.clamp = True
    mr_ao.inputs["From Min"].default_value = 0.15
    mr_ao.inputs["From Max"].default_value = 0.95
    mr_ao.inputs["To Min"].default_value = 0.58
    mr_ao.inputs["To Max"].default_value = 1.0
    nt.links.new(ao.outputs["AO"], mr_ao.inputs["Value"])

    _, afac, ac1, ac2, acol = _mix_rgba(nt, "MULTIPLY")
    afac.default_value = 0.72
    nt.links.new(dcol, ac1)
    nt.links.new(mr_ao.outputs["Result"], ac2)

    # Mezcla fachadas claras hacia ventanas discretas oscuras
    _, wfac, wc1, wc2, wcol = _mix_rgba(nt, "MIX")
    nt.links.new(win_mask.outputs["Value"], wfac)
    nt.links.new(acol, wc1)
    wc2.default_value = (0.045, 0.062, 0.078, 1.0)
    nt.links.new(wcol, bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.clamp = True
    mr_r.inputs["From Min"].default_value = 0.0
    mr_r.inputs["From Max"].default_value = 1.0
    mr_r.inputs["To Min"].default_value = 0.82
    mr_r.inputs["To Max"].default_value = 0.14
    nt.links.new(win_mask.outputs["Value"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def _build_roof_mat(bpy: Any, name: str, use_instancer: bool) -> Any:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    _set_spec(bsdf, 0.25)

    coords = _add_metric_object_coords(nt, use_instancer)
    attr_r = nt.nodes.new("ShaderNodeAttribute")
    attr_r.attribute_type = "INSTANCER" if use_instancer else "GEOMETRY"
    attr_r.attribute_name = "roof_tint"

    # Canal de zinc metrico (Wave pitch 0.25 m -> Scale ~ 2.0)
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "X"
    wave.inputs["Scale"].default_value = 2.0
    wave.inputs["Distortion"].default_value = 0.25
    nt.links.new(coords, wave.inputs["Vector"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = 0.04
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Suciedad macro + AO rapido
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 0.14
    ns.inputs["Detail"].default_value = 5.0
    nt.links.new(coords, ns.inputs["Vector"])
    mr_n = nt.nodes.new("ShaderNodeMapRange")
    mr_n.clamp = True
    mr_n.inputs["From Min"].default_value = 0.25
    mr_n.inputs["From Max"].default_value = 0.78
    mr_n.inputs["To Min"].default_value = 0.78
    mr_n.inputs["To Max"].default_value = 1.05
    nt.links.new(ns.outputs["Fac"], mr_n.inputs["Value"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 4
    ao.only_local = True
    ao.inputs["Distance"].default_value = 4.0
    mr_ao = nt.nodes.new("ShaderNodeMapRange")
    mr_ao.clamp = True
    mr_ao.inputs["From Min"].default_value = 0.15
    mr_ao.inputs["From Max"].default_value = 0.95
    mr_ao.inputs["To Min"].default_value = 0.60
    mr_ao.inputs["To Max"].default_value = 1.0
    nt.links.new(ao.outputs["AO"], mr_ao.inputs["Value"])

    _, f1, c1, c2, o1 = _mix_rgba(nt, "MULTIPLY")
    f1.default_value = 0.55
    nt.links.new(attr_r.outputs["Color"], c1)
    nt.links.new(mr_n.outputs["Result"], c2)

    _, f2, d1, d2, o2 = _mix_rgba(nt, "MULTIPLY")
    f2.default_value = 0.68
    nt.links.new(o1, d1)
    nt.links.new(mr_ao.outputs["Result"], d2)
    nt.links.new(o2, bsdf.inputs["Base Color"])

    if use_instancer:
        attr_m = nt.nodes.new("ShaderNodeAttribute")
        attr_m.attribute_type = "INSTANCER"
        attr_m.attribute_name = "roof_metal"
        nt.links.new(attr_m.outputs["Fac"], bsdf.inputs["Metallic"])
        mr_rg = nt.nodes.new("ShaderNodeMapRange")
        mr_rg.clamp = True
        mr_rg.inputs["From Min"].default_value = 0.0
        mr_rg.inputs["From Max"].default_value = 1.0
        mr_rg.inputs["To Min"].default_value = 0.85
        mr_rg.inputs["To Max"].default_value = 0.44
        nt.links.new(attr_m.outputs["Fac"], mr_rg.inputs["Value"])
        nt.links.new(mr_rg.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Metallic"].default_value = 0.35
        bsdf.inputs["Roughness"].default_value = 0.64

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def _build_archetype_mesh(bpy: Any, name: str, w: float, l: float, h: float, style: str, mat_w: Any, mat_r: Any, col: Any) -> Any:
    """w = eje X, l = eje Y, h = altura Z, faldon basal -0.5 m."""
    import bmesh

    bm = bmesh.new()
    hx, hy = 0.5 * w, 0.5 * l
    z0 = -0.5
    # Base y cornisa
    b0 = bm.verts.new((-hx, -hy, z0))
    b1 = bm.verts.new((hx, -hy, z0))
    b2 = bm.verts.new((hx, hy, z0))
    b3 = bm.verts.new((-hx, hy, z0))
    t0 = bm.verts.new((-hx, -hy, h))
    t1 = bm.verts.new((hx, -hy, h))
    t2 = bm.verts.new((hx, hy, h))
    t3 = bm.verts.new((-hx, hy, h))
    walls = [
        bm.faces.new((b0, b1, t1, t0)),
        bm.faces.new((b1, b2, t2, t1)),
        bm.faces.new((b2, b3, t3, t2)),
        bm.faces.new((b3, b0, t0, t3)),
    ]
    for f in walls:
        f.material_index = 0

    roofs = []
    if style == "gable":
        ov = 0.35
        rh = h + min(1.8, 0.16 * l)
        e0 = bm.verts.new((-hx - ov, -hy - ov, h))
        e1 = bm.verts.new((hx + ov, -hy - ov, h))
        e2 = bm.verts.new((hx + ov, hy + ov, h))
        e3 = bm.verts.new((-hx - ov, hy + ov, h))
        r0 = bm.verts.new((-hx - ov, 0.0, rh))
        r1 = bm.verts.new((hx + ov, 0.0, rh))
        roofs.extend([
            bm.faces.new((e0, e1, r1, r0)),
            bm.faces.new((r0, r1, e2, e3)),
        ])
        # Hastiales
        g0 = bm.faces.new((t0, t3, r0))
        g1 = bm.faces.new((t2, t1, r1))
        g0.material_index = 0
        g1.material_index = 0
    elif style == "hip":
        ov = 0.35
        rh = h + min(1.6, 0.18 * min(w, l))
        e0 = bm.verts.new((-hx - ov, -hy - ov, h))
        e1 = bm.verts.new((hx + ov, -hy - ov, h))
        e2 = bm.verts.new((hx + ov, hy + ov, h))
        e3 = bm.verts.new((-hx - ov, hy + ov, h))
        rx = max(0.4, hx - hy * 0.45)
        r0 = bm.verts.new((-rx, 0.0, rh))
        r1 = bm.verts.new((rx, 0.0, rh))
        roofs.extend([
            bm.faces.new((e0, e1, r1, r0)),
            bm.faces.new((e2, e3, r0, r1)),
            bm.faces.new((e3, e0, r0)),
            bm.faces.new((e1, e2, r1)),
        ])
    elif style == "parapet":
        ph = 0.45
        pt = 0.25
        # Losa hundida + parapeto
        i0 = bm.verts.new((-hx + pt, -hy + pt, h))
        i1 = bm.verts.new((hx - pt, -hy + pt, h))
        i2 = bm.verts.new((hx - pt, hy - pt, h))
        i3 = bm.verts.new((-hx + pt, hy - pt, h))
        p0 = bm.verts.new((-hx, -hy, h + ph))
        p1 = bm.verts.new((hx, -hy, h + ph))
        p2 = bm.verts.new((hx, hy, h + ph))
        p3 = bm.verts.new((-hx, hy, h + ph))
        roofs.append(bm.faces.new((i0, i1, i2, i3)))
        pwalls = [
            bm.faces.new((t0, t1, p1, p0)), bm.faces.new((t1, t2, p2, p1)),
            bm.faces.new((t2, t3, p3, p2)), bm.faces.new((t3, t0, p0, p3)),
            bm.faces.new((p0, p1, i1, i0)), bm.faces.new((p1, p2, i2, i1)),
            bm.faces.new((p2, p3, i3, i2)), bm.faces.new((p3, p0, i0, i3)),
        ]
        for f in pwalls:
            f.material_index = 0
    else:
        roofs.append(bm.faces.new((t0, t1, t2, t3)))

    for f in roofs:
        f.material_index = 1

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_w)
    me.materials.append(mat_r)
    me.update()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    return o


def _build_rooftop_templates(bpy: Any, col: Any) -> None:
    import bmesh

    def simple_mat(nm: str, col_rgba: tuple[float, float, float, float], rough: float, metal: float) -> Any:
        m = bpy.data.materials.get(nm) or bpy.data.materials.new(nm)
        m.use_nodes = True
        b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Base Color"].default_value = col_rgba
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        return m

    m_blue = simple_mat("ESE_Roof_TankBlue", (0.025, 0.11, 0.30, 1.0), 0.42, 0.0)
    m_blk = simple_mat("ESE_Roof_TankBlack", (0.022, 0.022, 0.024, 1.0), 0.50, 0.0)
    m_hvac = simple_mat("ESE_Roof_HVAC", (0.36, 0.37, 0.38, 1.0), 0.48, 0.55)
    m_alu = simple_mat("ESE_Roof_Alu", (0.52, 0.53, 0.55, 1.0), 0.32, 0.85)

    for nm, mat, r, h in (
        ("ESE_Roof_00_TanqueAzul", m_blue, 0.52, 1.25),
        ("ESE_Roof_01_TanqueNegro", m_blk, 0.52, 1.20),
        ("ESE_Roof_03_ExtractorEolico", m_alu, 0.40, 0.65),
    ):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10, radius1=r, radius2=r * 0.96, depth=h)
        for v in bm.verts:
            v.co.z += 0.5 * h
        me = bpy.data.meshes.new(f"{nm}_Mesh")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat)
        me.update()
        o = bpy.data.objects.new(nm, me)
        col.objects.link(o)

    bm_ac = bmesh.new()
    bmesh.ops.create_cube(bm_ac, size=1.0)
    for v in bm_ac.verts:
        v.co.x *= 1.4
        v.co.y *= 1.0
        v.co.z = (v.co.z + 0.5) * 0.85
    me_ac = bpy.data.meshes.new("ESE_Roof_02_HVAC_Caja_Mesh")
    bm_ac.to_mesh(me_ac)
    bm_ac.free()
    me_ac.materials.append(m_hvac)
    me_ac.update()
    o_ac = bpy.data.objects.new("ESE_Roof_02_HVAC_Caja", me_ac)
    col.objects.link(o_ac)


def _make_gn_collection_instancer(
    bpy: Any,
    obj: Any,
    tpl_col: Any,
    *,
    has_idx: bool,
    has_rot_z: bool,
    has_scale: bool,
) -> None:
    mod = obj.modifiers.new(f"GN_{obj.name}", "NODES")
    mod.show_viewport = False
    mod.show_render = True
    ng = bpy.data.node_groups.new(f"NG_{obj.name}", "GeometryNodeTree")
    mod.node_group = ng
    if hasattr(ng, "interface"):
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    else:
        ng.inputs.new("NodeSocketGeometry", "Geometry")
        ng.outputs.new("NodeSocketGeometry", "Geometry")
    gin = ng.nodes.new("NodeGroupInput")
    gout = ng.nodes.new("NodeGroupOutput")
    cinfo = ng.nodes.new("GeometryNodeCollectionInfo")
    cinfo.inputs["Collection"].default_value = tpl_col
    cinfo.inputs["Separate Children"].default_value = True
    cinfo.inputs["Reset Children"].default_value = True
    iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    iop.inputs["Pick Instance"].default_value = True
    ng.links.new(gin.outputs["Geometry"], iop.inputs["Points"])
    ng.links.new(cinfo.outputs["Instances"], iop.inputs["Instance"])

    if has_idx:
        na_i = ng.nodes.new("GeometryNodeInputNamedAttribute")
        na_i.data_type = "INT"
        na_i.inputs["Name"].default_value = "inst_idx"
        ng.links.new(na_i.outputs["Attribute"] if "Attribute" in na_i.outputs else na_i.outputs[0], iop.inputs["Instance Index"])
    if has_rot_z:
        na_r = ng.nodes.new("GeometryNodeInputNamedAttribute")
        na_r.data_type = "FLOAT_VECTOR"
        na_r.inputs["Name"].default_value = "rot_xyz"
        ng.links.new(na_r.outputs["Attribute"] if "Attribute" in na_r.outputs else na_r.outputs[0], iop.inputs["Rotation"])
    if has_scale:
        na_s = ng.nodes.new("GeometryNodeInputNamedAttribute")
        na_s.data_type = "FLOAT_VECTOR"
        na_s.inputs["Name"].default_value = "scale_xyz"
        ng.links.new(na_s.outputs["Attribute"] if "Attribute" in na_s.outputs else na_s.outputs[0], iop.inputs["Scale"])
    ng.links.new(iop.outputs["Instances"], gout.inputs["Geometry"])


def main() -> int:
    import bpy
    import bmesh

    t0 = time.time()
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", required=True)
    ap.add_argument("--report-json", required=True)
    args = ap.parse_args(argv)
    blend_p = Path(args.blend).resolve()

    # 1. Podar Ent50k_Edificaciones_Pts duplicados en X=[150,8000], Y=[-5500,2500]
    old_ent = bpy.data.objects.get("Ent50k_Edificaciones_Pts")
    ent_prune = {"before": 0, "after": 0}
    if old_ent is not None and old_ent.type == "MESH":
        n = len(old_ent.data.vertices)
        co = np.empty(n * 3, dtype=np.float32)
        old_ent.data.vertices.foreach_get("co", co)
        xyz = co.reshape(n, 3)
        in_ese = (xyz[:, 0] >= 150.0) & (xyz[:, 0] <= 8000.0) & (xyz[:, 1] >= -5500.0) & (xyz[:, 1] <= 2500.0)
        b0, b1 = filter_point_cloud_preserve_attrs(bpy, old_ent, ~in_ese)
        ent_prune = {"before": b0, "after": b1, "removed": b0 - b1}

    def get_col(nm: str, parent: str, hide: bool = False) -> Any:
        c = bpy.data.collections.get(nm)
        if c is None:
            c = bpy.data.collections.new(nm)
            par = bpy.data.collections.get(parent) or bpy.context.scene.collection
            par.children.link(c)
        c.hide_viewport = hide
        c.hide_render = hide
        for o in list(c.objects):
            d = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if d and getattr(d, "users", 1) == 0 and isinstance(d, bpy.types.Mesh):
                bpy.data.meshes.remove(d)
        return c

    col_city = get_col("Realismo_Ciudad_ESE_Instanciada", "SEC_07_Entorno_50km_y_Horizonte", False)
    col_tpl_b = get_col("_Tpl_Ciudad_ESE_Inst", "SEC_09_Plantillas_Tecnicas_Ocultas", True)
    col_tpl_r = get_col("_Tpl_DetallesAzotea_ESE_Inst", "SEC_09_Plantillas_Tecnicas_Ocultas", True)

    mat_w_inst = _build_wall_mat(bpy, "Mat_ESE_Muro_Urbano_PBR", use_instancer=True)
    mat_r_inst = _build_roof_mat(bpy, "Mat_ESE_Techo_Satelital_PBR", use_instancer=True)
    mat_w_hero = _build_wall_mat(bpy, "Mat_ESE_Hero_Muro_PBR", use_instancer=False)
    mat_r_hero = _build_roof_mat(bpy, "Mat_ESE_Hero_Techo_PBR", use_instancer=False)

    # 2. Capa A: Hero Extruidos 1:1 en 1 sola malla
    hero_list = json.loads(HERO_JSON.read_text(encoding="utf-8"))
    bm_h = bmesh.new()
    face_roof_col: list[tuple[float, float, float, float]] = []
    face_wall_col: list[tuple[float, float, float, float]] = []
    for rec in hero_list:
        poly = rec["poly"]
        if len(poly) < 3:
            continue
        h = float(rec["h_m"])
        r_rgb = (*rec["roof_rgb"], 1.0)
        w_rgb = (*rec["wall_rgb"], 1.0)
        bot = [bm_h.verts.new((float(p[0]), float(p[1]), -0.5)) for p in poly]
        top = [bm_h.verts.new((float(p[0]), float(p[1]), h)) for p in poly]
        m = len(poly)
        for i in range(m):
            j = (i + 1) % m
            try:
                fw = bm_h.faces.new((bot[i], bot[j], top[j], top[i]))
                fw.material_index = 0
                face_wall_col.append(w_rgb)
                face_roof_col.append(r_rgb)
            except ValueError:
                pass
        try:
            fr = bm_h.faces.new(top)
            fr.material_index = 1
            face_wall_col.append(w_rgb)
            face_roof_col.append(r_rgb)
        except ValueError:
            pass
    bmesh.ops.recalc_face_normals(bm_h, faces=bm_h.faces)
    me_h = bpy.data.meshes.new("CiudadESE_Hero_Extruidos_Mesh")
    bm_h.to_mesh(me_h)
    bm_h.free()
    # Asignar atributos de color por esquina (CORNER) para lectura exacta en ShaderNodeAttribute
    n_loops = len(me_h.loops)
    w_arr = np.ones((n_loops, 4), dtype=np.float32)
    r_arr = np.ones((n_loops, 4), dtype=np.float32)
    for pi, p in enumerate(me_h.polygons):
        if pi < len(face_wall_col):
            w_arr[list(p.loop_indices)] = face_wall_col[pi]
            r_arr[list(p.loop_indices)] = face_roof_col[pi]
    aw = me_h.attributes.new("wall_tint", "FLOAT_COLOR", "CORNER")
    aw.data.foreach_set("color", w_arr.ravel())
    ar = me_h.attributes.new("roof_tint", "FLOAT_COLOR", "CORNER")
    ar.data.foreach_set("color", r_arr.ravel())
    me_h.materials.append(mat_w_hero)
    me_h.materials.append(mat_r_hero)
    me_h.update()
    o_hero = bpy.data.objects.new("CiudadESE_Hero_Extruidos", me_h)
    col_city.objects.link(o_hero)

    # 3. Capa B: 10 arquetipos metrica real (00..09 alfabetico)
    npz = np.load(IN_NPZ)
    bd = npz["base_dims"]
    archetype_specs = [
        ("ESE_Bld_00_Casa_Zinc_1P", "gable"),
        ("ESE_Bld_01_Casa_Teja_1P", "hip"),
        ("ESE_Bld_02_Casa_Platabanda_1P", "parapet"),
        ("ESE_Bld_03_Casa_Platabanda_2P", "parapet"),
        ("ESE_Bld_04_Casa_Alargada_1P", "gable"),
        ("ESE_Bld_05_Townhouse_2P", "parapet"),
        ("ESE_Bld_06_Bloque_Res_4P", "parapet"),
        ("ESE_Bld_07_Comercial_Cuadro", "parapet"),
        ("ESE_Bld_08_Galpon_Modulo", "gable"),
        ("ESE_Bld_09_Barrio_Far", "flat"),
    ]
    for i, (nm, sty) in enumerate(archetype_specs):
        _build_archetype_mesh(bpy, nm, float(bd[i, 0]), float(bd[i, 1]), float(bd[i, 2]), sty, mat_w_inst, mat_r_inst, col_tpl_b)

    pos = npz["pos"]
    rot_z = npz["rot_z"]
    sc = npz["scale_xyz"]
    idx = npz["inst_idx"]
    rtint = npz["roof_tint"]
    wtint = npz["wall_tint"]
    rmet = npz["roof_metal"]

    me_pts = bpy.data.meshes.new("CiudadESE_Tejido_Pts_Mesh")
    me_pts.from_pydata(pos.tolist(), [], [])
    n_p = len(pos)
    rxyz = np.zeros((n_p, 3), dtype=np.float32)
    rxyz[:, 2] = rot_z
    me_pts.attributes.new("rot_z", "FLOAT", "POINT").data.foreach_set("value", rot_z.astype(np.float32))
    me_pts.attributes.new("rot_xyz", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", rxyz.ravel())
    me_pts.attributes.new("scale_xyz", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", sc.astype(np.float32).ravel())
    me_pts.attributes.new("inst_idx", "INT", "POINT").data.foreach_set("value", idx.astype(np.int32))
    me_pts.attributes.new("roof_tint", "FLOAT_COLOR", "POINT").data.foreach_set("color", rtint.astype(np.float32).ravel())
    me_pts.attributes.new("wall_tint", "FLOAT_COLOR", "POINT").data.foreach_set("color", wtint.astype(np.float32).ravel())
    me_pts.attributes.new("roof_metal", "FLOAT", "POINT").data.foreach_set("value", rmet.astype(np.float32))
    me_pts.update()
    o_pts = bpy.data.objects.new("CiudadESE_Tejido_Pts", me_pts)
    col_city.objects.link(o_pts)
    _make_gn_collection_instancer(bpy, o_pts, col_tpl_b, has_idx=True, has_rot_z=True, has_scale=True)

    # 4. Capa C: Detalles de azotea 1:1 en A1
    _build_rooftop_templates(bpy, col_tpl_r)
    rpts = npz["rooftop_pts"]
    if len(rpts) > 0:
        rng = np.random.default_rng(20261232)
        me_r = bpy.data.meshes.new("CiudadESE_DetallesAzotea_Pts_Mesh")
        me_r.from_pydata(rpts.tolist(), [], [])
        nr = len(rpts)
        r_idx = rng.integers(0, 4, size=nr, dtype=np.int32)
        r_rot = np.zeros((nr, 3), dtype=np.float32)
        r_rot[:, 2] = rng.uniform(0.0, 2.0 * math.pi, size=nr).astype(np.float32)
        r_sc = np.full((nr, 3), 1.0, dtype=np.float32)
        me_r.attributes.new("inst_idx", "INT", "POINT").data.foreach_set("value", r_idx)
        me_r.attributes.new("rot_xyz", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", r_rot.ravel())
        me_r.attributes.new("scale_xyz", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", r_sc.ravel())
        me_r.update()
        o_rf = bpy.data.objects.new("CiudadESE_DetallesAzotea_Pts", me_r)
        col_city.objects.link(o_rf)
        _make_gn_collection_instancer(bpy, o_rf, col_tpl_r, has_idx=True, has_rot_z=True, has_scale=True)

    safe_save_blend(
        bpy,
        blend_p,
        protected_paths=[
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend",
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L4.blend",
        ],
        compress=True,
    )
    rep = {
        "phase": "3B",
        "ent50k_edif_pruned": ent_prune,
        "hero_capa_a_count": len(hero_list),
        "hero_tris": len(me_h.polygons) * 2,
        "tejido_capa_b_count": n_p,
        "rooftop_capa_c_count": int(len(rpts)),
        "blend_mb": round(blend_p.stat().st_size / 1048576.0, 2),
        "elapsed_s": round(time.time() - t0, 2),
    }
    rp = Path(args.report_json).resolve()
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[FASE3B_OK] hero={len(hero_list)} tejido={n_p} rooftop={len(rpts)} blend={rep['blend_mb']} MiB", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
