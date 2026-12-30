#!/usr/bin/env python3
"""
scripts/realismo/fase4_bosque_cerros_y_vegetacion_instanciada.py

Fase 4B — Densificacion masiva 100% instanciada (CERO Realize Instances,
CERO Random Walk SSS -> Mix Shader Principled + Translucent 0.10):
  - _Tpl_Bosque_Cerros_Inst (8 arquetipos: 0..3 Familia A, 4..7 Familia B clusters)
  - BosqueCerros_DEM_Pts (80k-120k instancias estratificadas sobre Cordillera_DEM_Real_ESE_24km)
  - BosqueRioNeveri_Galeria_Pts (4k-7k instancias en margenes 0-55 m de mask_rio_neveri.npz)
  - BosqueUrbano_ESE_Satelital_Pts (6k-12k instancias ExG/HSV desde B1/B2 sin colision)
  - Extension organica de transicion desde BosqueNorte_Gigante_Pts hacia Neveri (M04)
  - Poda de viejos puntos oliva Ent50k_Bosque_Lejano_Pts sobre arco ESE cubierto

Uso:
  blender --factory-startup --background <blend> --python-exit-code 1 \
    --python scripts/realismo/fase4_bosque_cerros_y_vegetacion_instanciada.py -- \
    --blend escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend \
    --report-json renders/trabajo/00_realismo_qa/entorno_ese_l9/fase4b_bosques_report.json
"""
from __future__ import annotations

import argparse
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

from iuac_core.mesh_ops import safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin  # noqa: E402
from realismo.fase1_saneamiento_ese_y_fsx import filter_point_cloud_preserve_attrs  # noqa: E402

CACHE_DIR = REPO_ROOT / "escenas" / "assets" / "entorno_50km"
URBAN_CANOPY_NPZ = CACHE_DIR / "urban_canopy_masks_v9.npz"
QA_V72_DIR = REPO_ROOT / "renders" / "trabajo" / "00_realismo_qa" / "auditoria_zona_recortada_v7_2"
B1_SAT = QA_V72_DIR / "B1_satelite_google_2km_z17.png"
B2_SAT = QA_V72_DIR / "B2_satelite_google_8km_z15.png"

A1_BOUNDS = (150.0, 2150.0, -1450.0, 550.0)
A2_BOUNDS = (0.0, 8000.0, -5500.0, 2500.0)
V7_2_LOC = (-95.0, 48.0, 44.0)


def _mix_rgba(nt: Any, blend: str = "MIX") -> tuple[Any, Any, Any, Any, Any]:
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = blend
        return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
    except Exception:
        n = nt.nodes.new("ShaderNodeMixRGB")
        n.blend_type = blend
        return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]


def _build_mat_bosque_cerros_tropical(bpy: Any, name: str = "Mat_BosqueCerros_Tropical_PBR") -> Any:
    """Verde selva natural (mediodia y sol dorado), ruptura foliar 3D, CERO brillo plastico/SSS."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.94
    spec = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if spec:
        spec.default_value = 0.02

    oi = nt.nodes.new("ShaderNodeObjectInfo")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position, cr.elements[0].color = 0.15, (0.009, 0.024, 0.008, 1.0)
    cr.elements[1].position, cr.elements[1].color = 0.95, (0.044, 0.080, 0.025, 1.0)
    cr.elements.new(0.45).color = (0.018, 0.044, 0.013, 1.0)
    cr.elements.new(0.75).color = (0.030, 0.064, 0.019, 1.0)
    nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])

    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_type = "INSTANCER"
    attr.attribute_name = "canopy_tint"
    _, mf, mc1, mc2, mc_out = _mix_rgba(nt, "MIX")
    mf.default_value = 0.35
    nt.links.new(ramp.outputs["Color"], mc1)
    nt.links.new(attr.outputs["Color"], mc2)

    geom = nt.nodes.new("ShaderNodeNewGeometry")

    # Ruptura foliar 3D en espacio mundo (Noise + Voronoi -> moteado color y bump fuerte)
    ns_leaf = nt.nodes.new("ShaderNodeTexNoise")
    ns_leaf.inputs["Scale"].default_value = 0.45
    ns_leaf.inputs["Detail"].default_value = 8.0
    ns_leaf.inputs["Roughness"].default_value = 0.75
    nt.links.new(geom.outputs["Position"], ns_leaf.inputs["Vector"])

    vor_leaf = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_leaf.feature = "F1"
    vor_leaf.inputs["Scale"].default_value = 1.6
    vor_leaf.inputs["Randomness"].default_value = 0.95
    nt.links.new(geom.outputs["Position"], vor_leaf.inputs["Vector"])

    mr_mot = nt.nodes.new("ShaderNodeMapRange")
    mr_mot.clamp = True
    mr_mot.inputs["From Min"].default_value = 0.25
    mr_mot.inputs["From Max"].default_value = 0.78
    mr_mot.inputs["To Min"].default_value = 0.62
    mr_mot.inputs["To Max"].default_value = 1.18
    nt.links.new(ns_leaf.outputs["Fac"], mr_mot.inputs["Value"])

    _, nf, nc1, nc2, nc_out = _mix_rgba(nt, "MULTIPLY")
    nf.default_value = 0.70
    nt.links.new(mc_out, nc1)
    nt.links.new(mr_mot.outputs["Result"], nc2)

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["From Min"].default_value = -0.45
    mr.inputs["From Max"].default_value = 0.95
    mr.inputs["To Min"].default_value = 0.48
    mr.inputs["To Max"].default_value = 1.16
    nt.links.new(geom.outputs["Normal"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])

    _, af, ac1, ac2, ac_out = _mix_rgba(nt, "MULTIPLY")
    af.default_value = 0.85
    nt.links.new(nc_out, ac1)
    nt.links.new(mr.outputs["Result"], ac2)
    nt.links.new(ac_out, bsdf.inputs["Base Color"])

    # Bump organico de hojas (Noise + Voronoi)
    try:
        bmix = nt.nodes.new("ShaderNodeMix")
        bmix.data_type = "FLOAT"
        bmix.inputs[0].default_value = 0.45
        nt.links.new(ns_leaf.outputs["Fac"], bmix.inputs[2])
        nt.links.new(vor_leaf.outputs["Distance"], bmix.inputs[3])
        h_sock = bmix.outputs[0]
    except Exception:
        bmix = nt.nodes.new("ShaderNodeMath")
        bmix.operation = "ADD"
        nt.links.new(ns_leaf.outputs["Fac"], bmix.inputs[0])
        nt.links.new(vor_leaf.outputs["Distance"], bmix.inputs[1])
        h_sock = bmix.outputs["Value"]

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.92
    bump.inputs["Distance"].default_value = 0.85
    nt.links.new(h_sock, bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(ac_out, trans.inputs["Color"])
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.inputs["Fac"].default_value = 0.10
    nt.links.new(bsdf.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(trans.outputs["BSDF"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def _build_canopy_archetypes(bpy: Any, col_tpl: Any, mat_leaf: Any) -> list[Any]:
    import bmesh
    from mathutils import Matrix, Vector

    rng = np.random.default_rng(20261233)
    m_trunk = bpy.data.materials.get("ESE_Tronco_Oscuro") or bpy.data.materials.new("ESE_Tronco_Oscuro")
    m_trunk.use_nodes = True
    bt = next(n for n in m_trunk.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bt.inputs["Base Color"].default_value = (0.045, 0.028, 0.016, 1.0)
    bt.inputs["Roughness"].default_value = 0.92

    objs: list[Any] = []
    # Familia A (0..3): arboles urbanos/ribera 7.0-10.3 m diam, H 6.5-10.1 m, 16-20 racimos facetados
    for i in range(4):
        bm = bmesh.new()
        n_lobes = 16 + (i % 3) * 2
        diam = 7.0 + i * 1.1
        h = 6.5 + i * 1.2
        # Tronco corto enterrado -1.5 m
        trunk_h = h * 0.50 + 1.5
        bmesh.ops.create_cone(
            bm, cap_ends=True, segments=5, radius1=0.38, radius2=0.19, depth=trunk_h,
            matrix=Matrix.Translation((0.0, 0.0, 0.5 * (h * 0.50 - 1.5))),
        )
        for f in bm.faces:
            f.material_index = 1
        n_tr_f = len(bm.faces)
        for li in range(n_lobes):
            if li < 3:
                ang = 2.0 * math.pi * li / 3.0 + float(rng.uniform(-0.4, 0.4))
                rad = diam * float(rng.uniform(0.05, 0.16))
                cz = h * float(rng.uniform(0.76, 0.92))
            else:
                ang = 2.0 * math.pi * (li - 3) / max(1, n_lobes - 3) + float(rng.uniform(-0.45, 0.45))
                ring_f = 0.42 if (li % 2 == 0) else 0.28
                rad = diam * float(rng.uniform(ring_f - 0.10, ring_f + 0.08))
                cz = h * float(rng.uniform(0.50, 0.80))
            cx, cy = math.cos(ang) * rad, math.sin(ang) * rad
            lr = float(rng.uniform(1.1, 2.1))
            center = Vector((cx, cy, cz))
            res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=lr, matrix=Matrix.Translation(center))
            for v in res["verts"]:
                d = v.co - center
                d.z *= float(rng.uniform(0.55, 0.78))  # copa sombrilla achatada en Z
                d.x *= float(rng.uniform(0.65, 1.35))
                d.y *= float(rng.uniform(0.65, 1.35))
                v.co = center + d
        for f in list(bm.faces)[n_tr_f:]:
            f.material_index = 0
            f.smooth = False
        me = bpy.data.meshes.new(f"BosqueCerros_{i:02d}_FamA_Mesh")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat_leaf)
        me.materials.append(m_trunk)
        me.update()
        o = bpy.data.objects.new(f"BosqueCerros_{i:02d}_FamA", me)
        col_tpl.objects.link(o)
        objs.append(o)

    # Familia B (4..7): clusters de montana > 3 km, 10-14 racimos irregulares facetados
    for i in range(4):
        bm = bmesh.new()
        n_lobes = 10 + (i % 3) * 2
        diam = 26.0 + i * 5.0
        h = 13.0 + i * 2.5
        for li in range(n_lobes):
            ang = 2.0 * math.pi * li / n_lobes + float(rng.uniform(-0.5, 0.5))
            rad = diam * float(rng.uniform(0.14, 0.40)) if li > 1 else diam * float(rng.uniform(0.0, 0.12))
            cx, cy = math.cos(ang) * rad, math.sin(ang) * rad
            cz = h * float(rng.uniform(0.32, 0.76)) - 2.0
            lr = diam * float(rng.uniform(0.14, 0.24))
            center = Vector((cx, cy, cz))
            res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=lr, matrix=Matrix.Translation(center))
            for v in res["verts"]:
                d = v.co - center
                d.z *= float(rng.uniform(0.50, 0.74))
                d.x *= float(rng.uniform(0.68, 1.32))
                d.y *= float(rng.uniform(0.68, 1.32))
                v.co = center + d
        for f in bm.faces:
            f.material_index = 0
            f.smooth = False
        me = bpy.data.meshes.new(f"BosqueCerros_{i+4:02d}_FamB_Mesh")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat_leaf)
        me.update()
        o = bpy.data.objects.new(f"BosqueCerros_{i+4:02d}_FamB", me)
        col_tpl.objects.link(o)
        objs.append(o)
    return objs


def _make_pt_cloud_gn(
    bpy: Any,
    name: str,
    pos: np.ndarray,
    rot_xyz: np.ndarray,
    scale_xyz: np.ndarray,
    inst_idx: np.ndarray,
    tint: np.ndarray,
    target_col: Any,
    tpl_col: Any,
) -> Any:
    if len(pos) == 0:
        return None
    me = bpy.data.meshes.new(f"{name}_Mesh")
    me.from_pydata(pos.tolist(), [], [])
    me.attributes.new("rot_xyz", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", rot_xyz.astype(np.float32).ravel())
    me.attributes.new("scale_xyz", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", scale_xyz.astype(np.float32).ravel())
    me.attributes.new("inst_idx", "INT", "POINT").data.foreach_set("value", inst_idx.astype(np.int32))
    me.attributes.new("canopy_tint", "FLOAT_COLOR", "POINT").data.foreach_set("color", tint.astype(np.float32).ravel())
    me.update()
    o = bpy.data.objects.new(name, me)
    target_col.objects.link(o)

    mod = o.modifiers.new(f"GN_{name}", "NODES")
    mod.show_viewport = False
    mod.show_render = True
    ng = bpy.data.node_groups.new(f"NG_{name}", "GeometryNodeTree")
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
    for nm_a, dt, sock in (("inst_idx", "INT", "Instance Index"), ("rot_xyz", "FLOAT_VECTOR", "Rotation"), ("scale_xyz", "FLOAT_VECTOR", "Scale")):
        na = ng.nodes.new("GeometryNodeInputNamedAttribute")
        na.data_type = dt
        na.inputs["Name"].default_value = nm_a
        ng.links.new(na.outputs["Attribute"] if "Attribute" in na.outputs else na.outputs[0], iop.inputs[sock])
    ng.links.new(iop.outputs["Instances"], gout.inputs["Geometry"])
    return o


def _hex_grid(x0: float, x1: float, y0: float, y1: float, spacing: float, jitter: float, rng: np.random.Generator) -> np.ndarray:
    dy = spacing * 0.8660254
    ys = np.arange(y0, y1, dy, dtype=np.float32)
    xs_base = np.arange(x0, x1, spacing, dtype=np.float32)
    out = []
    for ri, yv in enumerate(ys):
        off = 0.5 * spacing if (ri % 2 == 1) else 0.0
        xs = xs_base + off
        pts = np.column_stack([xs, np.full_like(xs, yv)])
        out.append(pts)
    arr = np.vstack(out)
    arr += rng.uniform(-jitter, jitter, size=arr.shape).astype(np.float32)
    return arr


def _sample_canopy_tint(rng: np.random.Generator, n: int) -> np.ndarray:
    # Paleta verde selva tropical natural (sincronizada con Mat_Cordillera_Real_SVBC)
    base = np.array([
        [0.009, 0.024, 0.008, 1.0],
        [0.018, 0.044, 0.013, 1.0],
        [0.030, 0.064, 0.019, 1.0],
        [0.044, 0.080, 0.025, 1.0],
    ], dtype=np.float32)
    idx = rng.integers(0, 4, size=n)
    cols = base[idx].copy()
    mul = rng.uniform(0.84, 1.18, size=(n, 1)).astype(np.float32)
    cols[:, :3] *= mul
    return cols


def _detect_green_canopy_mask(arr_u8: np.ndarray) -> np.ndarray:
    rgb = arr_u8.astype(np.float32) / 255.0
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    exg = 2.0 * g - r - b
    g_r = g - r
    b_g = b - g
    return (lum >= 0.05) & (lum <= 0.36) & (g_r >= 0.010) & (exg >= 0.035) & (b_g <= 0.018)


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", required=True)
    ap.add_argument("--report-json", required=True)
    ap.add_argument("--in-blender", action="store_true")
    args = ap.parse_args(argv)
    if not args.in_blender:
        from PIL import Image

        b1_arr = np.asarray(Image.open(B1_SAT).convert("RGB"), dtype=np.uint8)
        b2_arr = np.asarray(Image.open(B2_SAT).convert("RGB"), dtype=np.uint8)
        g1 = _detect_green_canopy_mask(b1_arr)
        g2 = _detect_green_canopy_mask(b2_arr)
        np.savez_compressed(URBAN_CANOPY_NPZ, g1_mask=g1, g2_mask=g2)
        print(f"[FASE4B_PREP] g1={100*g1.mean():.1f}% g2={100*g2.mean():.1f}% -> {URBAN_CANOPY_NPZ}", flush=True)
        bl = resolve_blender_bin(version="3.6")
        cmd = [
            str(bl), "--factory-startup", "--background", str(Path(args.blend).resolve()),
            "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--in-blender", "--blend", str(Path(args.blend).resolve()),
            "--report-json", str(Path(args.report_json).resolve()),
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        assert proc.stdout is not None
        for line in proc.stdout:
            print(line, end="", flush=True)
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"Blender Fase 4B fallo rc={rc}")
        return 0

    import bpy
    import bmesh
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    t0 = time.time()
    blend_p = Path(args.blend).resolve()
    rng = np.random.default_rng(20261234)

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

    col_tpl = get_col("_Tpl_Bosque_Cerros_Inst", "SEC_09_Plantillas_Tecnicas_Ocultas", True)
    col_cerros = get_col("Realismo_Bosque_Cerros_ESE", "SEC_07_Entorno_50km_y_Horizonte", False)
    col_urb = get_col("Realismo_Vegetacion_Urbana_ESE", "SEC_06_Vegetacion_y_Suelos_Cercanos", False)

    mat_leaf = _build_mat_bosque_cerros_tropical(bpy)
    _build_canopy_archetypes(bpy, col_tpl, mat_leaf)

    # 1. Podar viejos puntos oliva Ent50k_Bosque_Lejano_Pts sobre arco ESE DEM
    old_far = bpy.data.objects.get("Ent50k_Bosque_Lejano_Pts")
    far_prune = {"before": 0, "after": 0}
    if old_far is not None and old_far.type == "MESH":
        n = len(old_far.data.vertices)
        co = np.empty(n * 3, dtype=np.float32)
        old_far.data.vertices.foreach_get("co", co)
        xyz = co.reshape(n, 3)
        in_dem = (xyz[:, 0] >= 1500.0) & (xyz[:, 0] <= 24000.0) & (xyz[:, 1] >= -16000.0) & (xyz[:, 1] <= 14000.0)
        b0, b1 = filter_point_cloud_preserve_attrs(bpy, old_far, ~in_dem)
        far_prune = {"before": b0, "after": b1, "removed": b0 - b1}

    # 2. Poblar Cordillera_DEM_Real_ESE_24km con 1 BVHTree vivo (80k-120k inst.)
    dem_obj = bpy.data.objects.get("Cordillera_DEM_Real_ESE_24km")
    if dem_obj is None:
        raise RuntimeError("Falta Cordillera_DEM_Real_ESE_24km (ejecutar Fase 4A primero).")
    bm_dem = bmesh.new()
    bm_dem.from_mesh(dem_obj.data)
    bvh_dem = BVHTree.FromBMesh(bm_dem)
    bm_dem.free()

    # Grilla estratificada: densa 3-8.5km (esp 28m/38m), media 8.5-15km (52m), lejana 15-23km (72m)
    # Ajustada para caer justo en 80k-115k arboles visibles en T4 sin OOM
    g_near = _hex_grid(1800.0, 9200.0, -9000.0, 4500.0, 34.0, 11.0, rng)
    g_mid = _hex_grid(1800.0, 16000.0, -13500.0, 10000.0, 56.0, 18.0, rng)
    g_far = _hex_grid(1800.0, 23800.0, -15800.0, 13800.0, 82.0, 26.0, rng)

    cam_v = Vector(V7_2_LOC)
    pos_list: list[list[float]] = []
    idx_list: list[int] = []
    sc_list: list[list[float]] = []
    rot_list: list[list[float]] = []

    def try_grid(pts_xy: np.ndarray, is_near: bool, cap: int) -> None:
        for px, py in pts_xy:
            if len(pos_list) >= cap:
                break
            hit, norm, _, _ = bvh_dem.ray_cast(Vector((float(px), float(py), 1500.0)), Vector((0.0, 0.0, -1.0)), 2000.0)
            if hit is None or hit.z <= 14.0 or norm.z < 0.42:
                continue
            dist = math.hypot(hit.x - cam_v.x, hit.y - cam_v.y)
            to_cam = (cam_v - hit).normalized()
            facing = float(norm.dot(to_cam))
            # Priorizar laderas hacia v7_2 y crestas/A2; reducir en caras ocultas > 10 km
            if dist > 10000.0 and facing < -0.15 and rng.random() > 0.35:
                continue
            z_pt = float(hit.z) - (2.5 + 3.5 * (1.0 - float(norm.z)))
            pos_list.append([float(hit.x), float(hit.y), z_pt])
            if is_near and dist < 7000.0:
                aidx = int(rng.integers(0, 6))  # mezcla Familia A y B
            else:
                aidx = int(rng.integers(4, 8))  # clusters B eficientes
            idx_list.append(aidx)
            sxy = float(rng.uniform(0.95, 1.55)) if aidx >= 4 else float(rng.uniform(0.85, 1.40))
            sz = float(rng.uniform(0.80, 1.45))
            sc_list.append([sxy, sxy * float(rng.uniform(0.90, 1.10)), sz])
            rot_list.append([
                float(rng.uniform(-0.24, 0.24)),
                float(rng.uniform(-0.24, 0.24)),
                float(rng.uniform(0.0, 2.0 * math.pi)),
            ])

    # Filtrar g_near/g_mid/g_far sin solape radial
    dn = np.hypot(g_near[:, 0] - V7_2_LOC[0], g_near[:, 1] - V7_2_LOC[1])
    dm = np.hypot(g_mid[:, 0] - V7_2_LOC[0], g_mid[:, 1] - V7_2_LOC[1])
    df = np.hypot(g_far[:, 0] - V7_2_LOC[0], g_far[:, 1] - V7_2_LOC[1])
    try_grid(g_near[dn <= 9000.0], True, 58000)
    try_grid(g_mid[(dm > 9000.0) & (dm <= 15500.0)], False, 92000)
    try_grid(g_far[df > 15500.0], False, 118000)

    c_pos = np.array(pos_list, dtype=np.float32) if pos_list else np.zeros((0, 3), dtype=np.float32)
    c_rot = np.array(rot_list, dtype=np.float32) if rot_list else np.zeros((0, 3), dtype=np.float32)
    c_sc = np.array(sc_list, dtype=np.float32) if sc_list else np.zeros((0, 3), dtype=np.float32)
    c_idx = np.array(idx_list, dtype=np.int32) if idx_list else np.zeros((0,), dtype=np.int32)
    c_tint = _sample_canopy_tint(rng, len(c_pos))
    _make_pt_cloud_gn(bpy, "BosqueCerros_DEM_Pts", c_pos, c_rot, c_sc, c_idx, c_tint, col_cerros, col_tpl)

    # 3. Bosque de galeria del Rio Neveri (0-55 m ribera, 0 en agua)
    m_riv = np.load(CACHE_DIR / "mask_rio_neveri.npz")
    water_m = m_riv["water_mask"]
    rip_m = m_riv["riparian_mask"]
    r_res = float(m_riv["res_m"])
    g_rip = _hex_grid(A2_BOUNDS[0], A2_BOUNDS[1], A2_BOUNDS[2], A2_BOUNDS[3], 14.5, 4.5, rng)
    r_pos, r_idx, r_sc, r_rot = [], [], [], []
    for px, py in g_rip:
        if len(r_pos) >= 6500:
            break
        ix = int(round((px - A2_BOUNDS[0]) / r_res))
        iy = int(round((A2_BOUNDS[3] - py) / r_res))
        if 0 <= iy < rip_m.shape[0] and 0 <= ix < rip_m.shape[1]:
            if rip_m[iy, ix] and not water_m[iy, ix]:
                r_pos.append([float(px), float(py), 0.0])
                r_idx.append(int(rng.integers(0, 4)))
                s = float(rng.uniform(0.75, 1.30))
                r_sc.append([s, s, float(rng.uniform(0.75, 1.25))])
                r_rot.append([float(rng.uniform(-0.1, 0.1)), float(rng.uniform(-0.1, 0.1)), float(rng.uniform(0.0, 2.0 * math.pi))])
    _make_pt_cloud_gn(
        bpy, "BosqueRioNeveri_Galeria_Pts",
        np.array(r_pos, dtype=np.float32), np.array(r_rot, dtype=np.float32),
        np.array(r_sc, dtype=np.float32), np.array(r_idx, dtype=np.int32),
        _sample_canopy_tint(rng, len(r_pos)), col_cerros, col_tpl,
    )

    # 4. Arbolado urbano satelital ESE (B1 + B2, excl. edificios/vias/agua/terminal/aerocentro)
    m_road = np.load(CACHE_DIR / "mask_vialidad_ese.npz")
    rm_a1, rm_a2 = m_road["a1_mask"], m_road["a2_mask"]
    city_npz = np.load(CACHE_DIR / "ciudad_ese_instancias_v9.npz")
    b_pos = city_npz["pos"][:, :2]
    # Grilla espacial rapida de ocupacion urbana (4 m)
    occ = set()
    for bx, by in b_pos:
        gx, gy = int(bx // 8.0), int(by // 8.0)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                occ.add((gx + dx, gy + dy))

    cmasks = np.load(URBAN_CANOPY_NPZ)
    g1_mask = cmasks["g1_mask"]
    g2_mask = cmasks["g2_mask"]

    u_pos, u_idx, u_sc, u_rot = [], [], [], []
    # A1 denso
    g_u1 = _hex_grid(A1_BOUNDS[0], A1_BOUNDS[1], A1_BOUNDS[2], A1_BOUNDS[3], 16.0, 5.0, rng)
    for px, py in g_u1:
        if len(u_pos) >= 5500:
            break
        if px < 430.0:
            continue
        if 245 <= px <= 450 and -552 <= py <= -254:
            continue
        if 376 <= px <= 626 and -22 <= py <= 215:
            continue
        if (int(px // 8.0), int(py // 8.0)) in occ:
            continue
        rx = int(round((px - A1_BOUNDS[0]) / 0.5))
        ry = int(round((A1_BOUNDS[3] - py) / 0.5))
        if 0 <= ry < rm_a1.shape[0] and 0 <= rx < rm_a1.shape[1] and rm_a1[ry, rx]:
            continue
        mx = int(round((px - A1_BOUNDS[0]) / (A1_BOUNDS[1] - A1_BOUNDS[0]) * (g1_mask.shape[1] - 1)))
        my = int(round((A1_BOUNDS[3] - py) / (A1_BOUNDS[3] - A1_BOUNDS[2]) * (g1_mask.shape[0] - 1)))
        is_d11 = (385 <= px <= 555 and -295 <= py <= -145 and rng.random() < 0.35)
        if is_d11 or (0 <= my < g1_mask.shape[0] and 0 <= mx < g1_mask.shape[1] and g1_mask[my, mx]):
            u_pos.append([float(px), float(py), -0.05])
            u_idx.append(int(rng.integers(0, 4)))
            s = float(rng.uniform(0.50, 0.75)) if is_d11 else float(rng.uniform(0.55, 0.88))
            u_sc.append([s, s, s * float(rng.uniform(0.85, 1.15))])
            u_rot.append([float(rng.uniform(-0.08, 0.08)), float(rng.uniform(-0.08, 0.08)), float(rng.uniform(0.0, 2.0 * math.pi))])

    # A2 medio (fuera de A1)
    g_u2 = _hex_grid(A2_BOUNDS[0], A2_BOUNDS[1], A2_BOUNDS[2], A2_BOUNDS[3], 34.0, 10.0, rng)
    for px, py in g_u2:
        if len(u_pos) >= 11500:
            break
        if A1_BOUNDS[0] <= px <= A1_BOUNDS[1] and A1_BOUNDS[2] <= py <= A1_BOUNDS[3]:
            continue
        if (int(px // 8.0), int(py // 8.0)) in occ:
            continue
        wx = int(round((px - A2_BOUNDS[0]) / r_res))
        wy = int(round((A2_BOUNDS[3] - py) / r_res))
        if 0 <= wy < water_m.shape[0] and 0 <= wx < water_m.shape[1] and water_m[wy, wx]:
            continue
        rx = int(round((px - A2_BOUNDS[0]) / 2.0))
        ry = int(round((A2_BOUNDS[3] - py) / 2.0))
        if 0 <= ry < rm_a2.shape[0] and 0 <= rx < rm_a2.shape[1] and rm_a2[ry, rx]:
            continue
        mx = int(round((px - A2_BOUNDS[0]) / (A2_BOUNDS[1] - A2_BOUNDS[0]) * (g2_mask.shape[1] - 1)))
        my = int(round((A2_BOUNDS[3] - py) / (A2_BOUNDS[3] - A2_BOUNDS[2]) * (g2_mask.shape[0] - 1)))
        if 0 <= my < g2_mask.shape[0] and 0 <= mx < g2_mask.shape[1] and g2_mask[my, mx]:
            # Evitar duplicar arboles en zonas montanosas donde ya hay BosqueCerros_DEM
            if px > 2400 and py < -3400:
                continue
            u_pos.append([float(px), float(py), -0.05])
            u_idx.append(int(rng.integers(0, 4)))
            s = float(rng.uniform(0.75, 1.20))
            u_sc.append([s, s, s * float(rng.uniform(0.85, 1.15))])
            u_rot.append([float(rng.uniform(-0.08, 0.08)), float(rng.uniform(-0.08, 0.08)), float(rng.uniform(0.0, 2.0 * math.pi))])

    _make_pt_cloud_gn(
        bpy, "BosqueUrbano_ESE_Satelital_Pts",
        np.array(u_pos, dtype=np.float32), np.array(u_rot, dtype=np.float32),
        np.array(u_sc, dtype=np.float32), np.array(u_idx, dtype=np.int32),
        _sample_canopy_tint(rng, len(u_pos)), col_urb, col_tpl,
    )

    # M04: transicion organica entre BosqueNorte_Gigante y galeria Neveri
    g_m04 = _hex_grid(3200.0, 4600.0, 200.0, 1400.0, 32.0, 10.0, rng)
    m4_pos, m4_idx, m4_sc, m4_rot = [], [], [], []
    for px, py in g_m04:
        if rng.random() > 0.45:
            continue
        wx = int(round((px - A2_BOUNDS[0]) / r_res))
        wy = int(round((A2_BOUNDS[3] - py) / r_res))
        if 0 <= wy < water_m.shape[0] and 0 <= wx < water_m.shape[1] and water_m[wy, wx]:
            continue
        if (int(px // 8.0), int(py // 8.0)) in occ:
            continue
        m4_pos.append([float(px), float(py), -0.05])
        m4_idx.append(int(rng.integers(0, 4)))
        s = float(rng.uniform(0.80, 1.25))
        m4_sc.append([s, s, s])
        m4_rot.append([0.0, 0.0, float(rng.uniform(0.0, 2.0 * math.pi))])
    if m4_pos:
        _make_pt_cloud_gn(
            bpy, "BosqueTransicion_Neveri_M04_Pts",
            np.array(m4_pos, dtype=np.float32), np.array(m4_rot, dtype=np.float32),
            np.array(m4_sc, dtype=np.float32), np.array(m4_idx, dtype=np.int32),
            _sample_canopy_tint(rng, len(m4_pos)), col_cerros, col_tpl,
        )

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
        "phase": "4B",
        "ent50k_far_pruned": far_prune,
        "bosque_cerros_count": int(len(c_pos)),
        "rio_neveri_galeria_count": int(len(r_pos)),
        "bosque_urbano_ese_count": int(len(u_pos)),
        "m04_transicion_count": int(len(m4_pos)),
        "sss_used": False,
        "realize_instances_used": False,
        "blend_mb": round(blend_p.stat().st_size / 1048576.0, 2),
        "elapsed_s": round(time.time() - t0, 2),
    }
    rp = Path(args.report_json).resolve()
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[FASE4B_OK] cerros={len(c_pos)} neveri={len(r_pos)} urbano={len(u_pos)} m04={len(m4_pos)} blend={rep['blend_mb']} MiB", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
