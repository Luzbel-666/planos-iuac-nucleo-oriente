#!/usr/bin/env python3
"""
scripts/realismo/mejorar_arboles_ese_instanciados_l10_4.py

L10.4 (complemento arbolado) — Reemplaza los arboles/clusters low-poly facetados
en el valle urbano y ribera del Rio Neveri (ESE) por 4 arquetipos frondosos
reales 100% instanciados (+0.00 MB VRAM, 0 imagenes nuevas), y corrige el bug
critico de socket `Named Attribute (VECTOR, enabled=False) -> Instance Index (INT)`
en los 6 instanciadores Geometry Nodes de ESE.

Compatible con Blender 3.6.23 LTS y 4.5.9 LTS (sin `denoiser="OPTIX"`,
sin `RealizeInstances`, sin `use_auto_smooth`, sin rutas `blender.exe` fijas).

Uso:
  python scripts/realismo/mejorar_arboles_ese_instanciados_l10_4.py \\
    --input escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_4_CIUDAD_ESE.blend \\
    --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_4_CIUDAD_Y_ARBOLES.blend \\
    --report-json "04_Trabajo en equipo/00_Integracion_Final/reporte_arboles_ese_l10_4.json" \\
    --preview-dir renders/trabajo/00_realismo_qa/ciudad_ese_l10_4_precheck_local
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
from iuac_core.sector_spec import LOCKED_MATERIALS  # noqa: E402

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

TPL_COL_NAME = "_Tpl_Arboles_Urbanos_ESE_Reales"
SEC09_NAME = "SEC_09_Plantillas_Tecnicas_Ocultas"

GN_FIX_TARGETS: tuple[str, ...] = (
    "BosqueUrbano_ESE_Satelital_Pts",
    "BosqueRioNeveri_Galeria_Pts",
    "BosqueTransicion_Neveri_M04_Pts",
    "BosqueCerros_DEM_Pts",
    "CiudadESE_Tejido_Pts",
    "CiudadESE_DetallesAzotea_Pts",
)

EXPECTED_TREE_NAMES: tuple[str, ...] = (
    "ESE_Tree_00_Mango_Frondoso",
    "ESE_Tree_01_Saman_CopaAncha",
    "ESE_Tree_02_Broadleaf_Frondoso",
    "ESE_Tree_03_Palma_Real_SVBC",
)

DATA_TYPE_TO_SOCKET_TYPE: dict[str, str] = {
    "INT": "INT",
    "FLOAT": "VALUE",
    "FLOAT_VECTOR": "VECTOR",
    "BOOLEAN": "BOOLEAN",
    "FLOAT_COLOR": "RGBA",
}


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
# Variacion cromatica foliar sin clonar imagenes (+0.00 MB VRAM)
# ---------------------------------------------------------------------------
def _make_hsv_varied_leaf_mat(
    bpy: Any,
    src_name: str,
    new_name: str,
    hue_range: tuple[float, float],
    sat_range: tuple[float, float],
    val_range: tuple[float, float],
) -> Any:
    src = bpy.data.materials.get(src_name)
    if src is None:
        raise RuntimeError(f"Material foliar fuente no encontrado: {src_name}")
    old = bpy.data.materials.get(new_name)
    if old is not None and old.users == 0:
        bpy.data.materials.remove(old)
    mat = bpy.data.materials.get(new_name)
    if mat is not None:
        bpy.data.materials.remove(mat)
    mat = src.copy()
    mat.name = new_name
    if not mat.use_nodes or mat.node_tree is None:
        return mat
    nt = mat.node_tree

    # Evitar duplicados si alguna vez ya existieran
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    oi.name = "IUAC_L104_TreeOI"
    oi.location = (-900, 320)

    def _mk_mr(to_min: float, to_max: float, y: float, nm: str) -> Any:
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.name = nm
        mr.clamp = True
        mr.inputs["From Min"].default_value = 0.0
        mr.inputs["From Max"].default_value = 1.0
        mr.inputs["To Min"].default_value = float(to_min)
        mr.inputs["To Max"].default_value = float(to_max)
        mr.location = (-680, y)
        nt.links.new(oi.outputs["Random"], mr.inputs["Value"])
        return mr

    mr_h = _mk_mr(hue_range[0], hue_range[1], 440, "IUAC_L104_TreeHue")
    mr_s = _mk_mr(sat_range[0], sat_range[1], 240, "IUAC_L104_TreeSat")
    mr_v = _mk_mr(val_range[0], val_range[1], 40, "IUAC_L104_TreeVal")

    def _splice_hsv(sock_in: Any, tag: str) -> None:
        if sock_in is None:
            return
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.name = f"IUAC_L104_TreeHSV_{tag}"
        hsv.location = (sock_in.node.location.x - 220, sock_in.node.location.y + 80)
        nt.links.new(mr_h.outputs["Result"], hsv.inputs["Hue"])
        nt.links.new(mr_s.outputs["Result"], hsv.inputs["Saturation"])
        nt.links.new(mr_v.outputs["Result"], hsv.inputs["Value"])
        if sock_in.is_linked:
            upstream = sock_in.links[0].from_socket
            nt.links.new(upstream, hsv.inputs["Color"])
        else:
            hsv.inputs["Color"].default_value = tuple(sock_in.default_value)
        nt.links.new(hsv.outputs["Color"], sock_in)

    for nd in list(nt.nodes):
        if nd.type == "BSDF_PRINCIPLED":
            _splice_hsv(nd.inputs.get("Base Color"), "BSDF")
        elif nd.type == "BSDF_TRANSLUCENT":
            _splice_hsv(nd.inputs.get("Color"), "TR")
    return mat


# ---------------------------------------------------------------------------
# Helpers BMesh UV-safe para armar los 4 arquetipos reales
# ---------------------------------------------------------------------------
def _decimate_mesh_copy(bpy: Any, src_obj: Any, ratio: float) -> Any:
    """Devuelve un Mesh nuevo decimado (ratio) sin tocar el objeto fuente."""
    me_dup = src_obj.data.copy()
    tmp_obj = bpy.data.objects.new("_L104_DecTmp", me_dup)
    bpy.context.scene.collection.objects.link(tmp_obj)
    md = tmp_obj.modifiers.new("Dec", "DECIMATE")
    md.decimate_type = "COLLAPSE"
    md.ratio = float(ratio)
    deps = bpy.context.evaluated_depsgraph_get()
    eval_obj = tmp_obj.evaluated_get(deps)
    me_out = bpy.data.meshes.new_from_object(eval_obj)
    bpy.data.objects.remove(tmp_obj, do_unlink=True)
    bpy.data.meshes.remove(me_dup)
    return me_out


def _append_mesh_to_bmesh(
    bm_dst: Any,
    bmesh: Any,
    src_me: Any,
    mat_map: list[int],
    *,
    matrix: Any | None = None,
    face_filter_mod: tuple[int, int] | None = None,
    uv_dst_layer: Any | None = None,
) -> Any:
    """Copia verts/faces/UVs/material_index desde src_me hacia bm_dst."""
    from mathutils import Matrix

    mat_xf = matrix if matrix is not None else Matrix.Identity(4)
    if uv_dst_layer is None:
        uv_dst_layer = bm_dst.loops.layers.uv.verify()

    bm_tmp = bmesh.new()
    bm_tmp.from_mesh(src_me)
    bm_tmp.transform(mat_xf)
    bm_tmp.faces.ensure_lookup_table()
    uv_src = bm_tmp.loops.layers.uv.active

    v_map: dict[int, Any] = {}
    for fi, f in enumerate(bm_tmp.faces):
        if face_filter_mod is not None:
            mod_n, keep_lt = face_filter_mod
            if (fi % mod_n) >= keep_lt:
                continue
        new_vs = []
        for v in f.verts:
            nv = v_map.get(v.index)
            if nv is None:
                nv = bm_dst.verts.new(v.co)
                v_map[v.index] = nv
            new_vs.append(nv)
        try:
            nf = bm_dst.faces.new(new_vs)
        except ValueError:
            continue
        mi = int(f.material_index)
        nf.material_index = mat_map[mi] if 0 <= mi < len(mat_map) else 0
        nf.smooth = bool(f.smooth)
        if uv_src is not None:
            for l_src, l_dst in zip(f.loops, nf.loops):
                l_dst[uv_dst_layer].uv = l_src[uv_src].uv.copy()
    bm_tmp.free()
    return uv_dst_layer


def _normalize_bmesh_and_make_obj(
    bpy: Any,
    bmesh: Any,
    bm: Any,
    name: str,
    mats: list[Any],
    col: Any,
    *,
    target_height_m: float,
    base_z_m: float,
    trunk_mat_idx: int | None = 0,
) -> Any:
    """Centra XY en la base del tronco, normaliza Z_min=base_z_m y escala a target_height_m."""
    bm.verts.ensure_lookup_table()
    if len(bm.verts) == 0:
        raise RuntimeError(f"Arquetipo vacio: {name}")

    zs = [v.co.z for v in bm.verts]
    z_min, z_max = min(zs), max(zs)
    h_cur = max(1e-4, z_max - z_min)

    # Centrar en base del tronco (verts en el 12% inferior de altura)
    z_cut = z_min + 0.12 * h_cur
    base_vs = [v.co for v in bm.verts if v.co.z <= z_cut]
    if trunk_mat_idx is not None:
        tr_vs = []
        for f in bm.faces:
            if f.material_index == trunk_mat_idx:
                for v in f.verts:
                    if v.co.z <= z_cut:
                        tr_vs.append(v.co)
        if tr_vs:
            base_vs = tr_vs
    cx = float(np.median([p.x for p in base_vs])) if base_vs else 0.0
    cy = float(np.median([p.y for p in base_vs])) if base_vs else 0.0
    sf = float(target_height_m) / h_cur

    for v in bm.verts:
        v.co.x = (v.co.x - cx) * sf
        v.co.y = (v.co.y - cy) * sf
        v.co.z = (v.co.z - z_min) * sf + float(base_z_m)

    bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    me.update()
    obj = bpy.data.objects.new(name, me)
    obj.location = (0.0, 0.0, 0.0)
    obj.rotation_euler = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)
    obj.hide_viewport = False
    obj.hide_render = False
    col.objects.link(obj)
    return obj


def _build_lush_tree_templates(bpy: Any, bmesh: Any) -> list[dict[str, Any]]:
    from mathutils import Matrix

    sec09 = bpy.data.collections.get(SEC09_NAME)
    if sec09 is None:
        raise RuntimeError(f"No existe la coleccion {SEC09_NAME}")

    col_tpl = bpy.data.collections.get(TPL_COL_NAME)
    if col_tpl is None:
        col_tpl = bpy.data.collections.new(TPL_COL_NAME)
        sec09.children.link(col_tpl)
    col_tpl.hide_viewport = True
    col_tpl.hide_render = True
    for o in list(col_tpl.objects):
        d = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if d is not None and getattr(d, "users", 1) == 0 and isinstance(d, bpy.types.Mesh):
            bpy.data.meshes.remove(d)

    o_mango_tr = bpy.data.objects.get("_Tpl_Mango_Tronco")
    o_mango_hj = bpy.data.objects.get("_Tpl_Mango_Hojas")
    o_broadleaf = bpy.data.objects.get("Broadleaf Dense Tree Adult")
    o_palm = bpy.data.objects.get("_Tpl_Date_Palm_SVBC_Mesh")
    for nm, ref in (
        ("_Tpl_Mango_Tronco", o_mango_tr),
        ("_Tpl_Mango_Hojas", o_mango_hj),
        ("Broadleaf Dense Tree Adult", o_broadleaf),
        ("_Tpl_Date_Palm_SVBC_Mesh", o_palm),
    ):
        if ref is None or ref.type != "MESH":
            raise RuntimeError(f"Plantilla arborea requerida no encontrada: {nm}")

    m_mango_tr = bpy.data.materials.get("Mat_Mango_Tree_Tronco")
    m_mango_hj = bpy.data.materials.get("Mat_Mango_Tree_Hojas")
    m_saman_hj = _make_hsv_varied_leaf_mat(
        bpy, "Mat_Mango_Tree_Hojas", "Mat_ESE_Tree_Saman_Hojas",
        hue_range=(0.48, 0.52), sat_range=(1.05, 1.20), val_range=(0.72, 1.02),
    )
    m_bl_bark = bpy.data.materials.get("M Broadleaf Dense Tree Bark.001")
    m_bl_hj = _make_hsv_varied_leaf_mat(
        bpy, "M Broadleaf Dense Tree Leaf.001", "Mat_ESE_Tree_Broadleaf_Hojas",
        hue_range=(0.48, 0.52), sat_range=(1.08, 1.28), val_range=(0.70, 1.04),
    )

    # Decimar tronco del Mango una sola vez (ratio=0.40 -> ~16k polys, conserva UVs)
    me_mango_tr_dec = _decimate_mesh_copy(bpy, o_mango_tr, 0.40)

    # 0) ESE_Tree_00_Mango_Frondoso (~9.5 m alto, base -0.15 m)
    bm0 = bmesh.new()
    uv0 = bm0.loops.layers.uv.verify()
    _append_mesh_to_bmesh(bm0, bmesh, me_mango_tr_dec, [0], uv_dst_layer=uv0)
    _append_mesh_to_bmesh(bm0, bmesh, o_mango_hj.data, [1], uv_dst_layer=uv0)
    o0 = _normalize_bmesh_and_make_obj(
        bpy, bmesh, bm0, EXPECTED_TREE_NAMES[0],
        [m_mango_tr, m_mango_hj], col_tpl,
        target_height_m=9.5, base_z_m=-0.15, trunk_mat_idx=0,
    )

    # 1) ESE_Tree_01_Saman_CopaAncha (~10.8 m alto, copa ~13.5 m, base -0.20 m)
    bm1 = bmesh.new()
    uv1 = bm1.loops.layers.uv.verify()
    m_tr_saman = Matrix.Diagonal((1.35, 1.30, 1.20, 1.0))
    m_hj_top = Matrix.Diagonal((1.45, 1.36, 1.04, 1.0))
    m_hj_side = (
        Matrix.Translation((1.6, -1.1, -0.45))
        @ Matrix.Rotation(math.radians(137.0), 4, "Z")
        @ Matrix.Diagonal((1.10, 1.02, 0.88, 1.0))
    )
    _append_mesh_to_bmesh(bm1, bmesh, me_mango_tr_dec, [0], matrix=m_tr_saman, uv_dst_layer=uv1)
    _append_mesh_to_bmesh(bm1, bmesh, o_mango_hj.data, [1], matrix=m_hj_top, uv_dst_layer=uv1)
    _append_mesh_to_bmesh(
        bm1, bmesh, o_mango_hj.data, [1], matrix=m_hj_side,
        face_filter_mod=(5, 2), uv_dst_layer=uv1,
    )
    o1 = _normalize_bmesh_and_make_obj(
        bpy, bmesh, bm1, EXPECTED_TREE_NAMES[1],
        [m_mango_tr, m_saman_hj], col_tpl,
        target_height_m=10.8, base_z_m=-0.20, trunk_mat_idx=0,
    )

    bpy.data.meshes.remove(me_mango_tr_dec)

    # 2) ESE_Tree_02_Broadleaf_Frondoso (~9.8 m alto, 16k polys, base -0.15 m)
    bm2 = bmesh.new()
    uv2 = bm2.loops.layers.uv.verify()
    bl_mats = [s.material for s in o_broadleaf.material_slots]
    bl_map = list(range(len(bl_mats)))
    bl_mats_out = [m_bl_hj if (m and "Leaf" in m.name) else (m_bl_bark if (m and "Bark" in m.name) else m) for m in bl_mats]
    _append_mesh_to_bmesh(bm2, bmesh, o_broadleaf.data, bl_map, uv_dst_layer=uv2)
    o2 = _normalize_bmesh_and_make_obj(
        bpy, bmesh, bm2, EXPECTED_TREE_NAMES[2],
        bl_mats_out, col_tpl,
        target_height_m=9.8, base_z_m=-0.15, trunk_mat_idx=0,
    )

    # 3) ESE_Tree_03_Palma_Real_SVBC (~10.5 m alto, 9.9k polys, base -0.15 m)
    bm3 = bmesh.new()
    uv3 = bm3.loops.layers.uv.verify()
    pl_mats = [s.material for s in o_palm.material_slots]
    pl_map = list(range(len(pl_mats)))
    _append_mesh_to_bmesh(bm3, bmesh, o_palm.data, pl_map, uv_dst_layer=uv3)
    o3 = _normalize_bmesh_and_make_obj(
        bpy, bmesh, bm3, EXPECTED_TREE_NAMES[3],
        pl_mats, col_tpl,
        target_height_m=10.5, base_z_m=-0.15, trunk_mat_idx=0,
    )

    sorted_names = tuple(sorted(o.name for o in col_tpl.objects))
    assert sorted_names == EXPECTED_TREE_NAMES, f"Orden inesperado en {TPL_COL_NAME}: {sorted_names}"

    return [
        {
            "name": o.name,
            "verts": len(o.data.vertices),
            "polys": len(o.data.polygons),
            "dims_m": [round(float(d), 2) for d in o.dimensions],
        }
        for o in (o0, o1, o2, o3)
    ]


# ---------------------------------------------------------------------------
# Fix de enlaces Named Attribute -> socket habilitado en Geometry Nodes
# ---------------------------------------------------------------------------
def _fix_gn_named_attr_links(ng: Any) -> int:
    fixed = 0
    for lk in list(ng.links):
        fn = lk.from_node
        if fn.type != "INPUT_ATTRIBUTE":
            continue
        if lk.from_socket.enabled:
            continue
        want_type = DATA_TYPE_TO_SOCKET_TYPE.get(getattr(fn, "data_type", ""), "")
        good_out = next(
            (o for o in fn.outputs if o.enabled and o.type == want_type),
            None,
        )
        if good_out is None:
            continue
        to_sock = lk.to_socket
        ng.links.remove(lk)
        ng.links.new(good_out, to_sock)
        fixed += 1
    return fixed


def _count_broken_gn_links(bpy: Any, obj_names: tuple[str, ...]) -> list[str]:
    bad: list[str] = []
    for nm in obj_names:
        o = bpy.data.objects.get(nm)
        if o is None:
            continue
        for md in o.modifiers:
            if md.type == "NODES" and md.node_group is not None:
                for lk in md.node_group.links:
                    if not lk.from_socket.enabled or not lk.to_socket.enabled:
                        bad.append(f"{nm}:{md.node_group.name}:{lk.from_node.name}->{lk.to_node.name}.{lk.to_socket.name}")
    return bad


def _update_point_cloud_trees(
    bpy: Any,
    obj_name: str,
    tpl_col: Any,
    probs: tuple[float, float, float, float],
    scale_range: tuple[float, float],
    rng: np.random.Generator,
) -> dict[str, Any]:
    o = bpy.data.objects.get(obj_name)
    if o is None or o.type != "MESH":
        return {"obj": obj_name, "missing": True}
    me = o.data
    n = len(me.vertices)
    if n == 0:
        return {"obj": obj_name, "count": 0}

    # Redirigir Collection Info -> _Tpl_Arboles_Urbanos_ESE_Reales
    redirected = 0
    for md in o.modifiers:
        if md.type == "NODES" and md.node_group is not None:
            for nd in md.node_group.nodes:
                if nd.type == "COLLECTION_INFO":
                    nd.inputs["Collection"].default_value = tpl_col
                    nd.inputs["Separate Children"].default_value = True
                    nd.inputs["Reset Children"].default_value = True
                    redirected += 1

    # Actualizar atributos inst_idx, scale_xyz, rot_xyz
    p_arr = np.array(probs, dtype=np.float64)
    p_arr /= p_arr.sum()
    idx_new = rng.choice(4, size=n, p=p_arr).astype(np.int32)
    base_s = rng.uniform(scale_range[0], scale_range[1], size=(n, 1)).astype(np.float32)
    axis_jit = rng.uniform(0.92, 1.08, size=(n, 3)).astype(np.float32)
    sc_new = base_s * axis_jit
    rot_new = np.empty((n, 3), dtype=np.float32)
    rot_new[:, 0] = rng.uniform(-0.06, 0.06, size=n).astype(np.float32)
    rot_new[:, 1] = rng.uniform(-0.06, 0.06, size=n).astype(np.float32)
    rot_new[:, 2] = rng.uniform(0.0, 2.0 * math.pi, size=n).astype(np.float32)

    me.attributes["inst_idx"].data.foreach_set("value", idx_new)
    me.attributes["scale_xyz"].data.foreach_set("vector", sc_new.ravel())
    me.attributes["rot_xyz"].data.foreach_set("vector", rot_new.ravel())
    me.update()

    u, c = np.unique(idx_new, return_counts=True)
    return {
        "obj": obj_name,
        "count": n,
        "redirected_collection_info": redirected,
        "idx_counts": {int(k): int(v) for k, v in zip(u, c)},
        "scale_range": list(scale_range),
    }


def _smooth_mountain_canopy_templates(bpy: Any) -> list[str]:
    col = bpy.data.collections.get("_Tpl_Bosque_Cerros_Inst")
    if col is None:
        return []
    smoothed: list[str] = []
    for o in sorted(col.objects, key=lambda x: x.name):
        if o.type != "MESH" or o.data is None:
            continue
        cnt = 0
        for p in o.data.polygons:
            if p.material_index == 0:
                p.use_smooth = True
                cnt += 1
        o.data.update()
        smoothed.append(f"{o.name}:{cnt}")
    return smoothed


# ---------------------------------------------------------------------------
# Previews locales opcionales (en memoria, sin modificar el .blend guardado)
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
    scene.cycles.transparent_max_bounces = 16
    scene.cycles.texture_limit_render = "512"
    scene.render.image_settings.file_format = "PNG"
    scene.render.use_persistent_data = True

    cam_data = bpy.data.cameras.new("_L104T_Preview_Cam_Data")
    cam_obj = bpy.data.objects.new("_L104T_Preview_Cam", cam_data)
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
        print(f"[PREVIEW_L104_TREES] {fname} ({rx}x{ry}) {out_info[-1]['elapsed_s']}s", flush=True)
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

    # 1A: 4 arquetipos reales frondosos (+0.00 MB VRAM)
    tree_stats = _build_lush_tree_templates(bpy, bmesh)
    col_tpl = bpy.data.collections[TPL_COL_NAME]

    # 1B.1 & 1B.2: Fix enlaces Named Attribute deshabilitados en los 6 GN ESE
    gn_fixed: dict[str, int] = {}
    for nm in GN_FIX_TARGETS:
        o = bpy.data.objects.get(nm)
        cnt_f = 0
        if o is not None:
            for md in o.modifiers:
                if md.type == "NODES" and md.node_group is not None:
                    cnt_f += _fix_gn_named_attr_links(md.node_group)
        gn_fixed[nm] = cnt_f

    # 1B.3: Redirigir y muestrear arbolado urbano y galeria ribera Neveri
    rng = np.random.default_rng(20261240)
    pc_stats = [
        _update_point_cloud_trees(
            bpy, "BosqueUrbano_ESE_Satelital_Pts", col_tpl,
            probs=(0.42, 0.28, 0.18, 0.12), scale_range=(0.72, 1.18), rng=rng,
        ),
        _update_point_cloud_trees(
            bpy, "BosqueRioNeveri_Galeria_Pts", col_tpl,
            probs=(0.44, 0.36, 0.15, 0.05), scale_range=(0.85, 1.35), rng=rng,
        ),
        _update_point_cloud_trees(
            bpy, "BosqueTransicion_Neveri_M04_Pts", col_tpl,
            probs=(0.44, 0.36, 0.15, 0.05), scale_range=(0.85, 1.35), rng=rng,
        ),
    ]

    # 1B.4: Smooth en caras de follaje de BosqueCerros_00..07 (cerros > 3 km)
    cerros_smoothed = _smooth_mountain_canopy_templates(bpy)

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
    broken_gn = _count_broken_gn_links(bpy, GN_FIX_TARGETS)

    assert fp_pre == fp_post, "ABORTADO: fachadas modificadas."
    assert locked_pre == locked_post, "ABORTADO: LOCKED_MATERIALS modificados."
    assert cesped_pre == cesped_post, "ABORTADO: Ext_Cesped_PBR modificado."
    assert baer_1022_pre == baer_1022_post, "ABORTADO: Ext_Acera_Concreto_Losas_BAER_1022 modificado."
    assert max_mw_delta < 1e-6, f"ABORTADO: matrix_world protegida alterada ({max_mw_delta})."
    assert len(m3_veh_post) == len(m3_veh_pre) == 14, f"ABORTADO: M3_Vehiculo_Via_* = {len(m3_veh_post)}."
    assert respaldo_post == respaldo_pre == 143, f"ABORTADO: 07_Respaldo_Interior_Temporal = {respaldo_post}."
    assert twr_pre == twr_post, "ABORTADO: switch dual TWR alterado."
    assert len(imgs_new) == 0, f"ABORTADO: imagenes nuevas detectadas: {imgs_new}"
    assert not subsurf_bad, f"ABORTADO: SUBSURF >= 2 detectado: {subsurf_bad}"
    assert not realize_bad, f"ABORTADO: RealizeInstances detectado: {realize_bad}"
    assert not broken_gn, f"ABORTADO: enlaces GN rotos persistentes: {broken_gn}"

    saved = safe_save_blend(bpy, out_p, compress=True, relative_remap=True)

    previews: list[dict[str, Any]] = []
    if args.preview_dir:
        previews = _render_local_previews(bpy, Path(args.preview_dir).resolve())

    report = {
        "schema_version": "1.0",
        "phase": "L10.4_ARBOLES_ESE_REALES",
        "blender_version": bpy.app.version_string,
        "input_blend": str(in_p),
        "output_blend": str(saved),
        "output_mb": round(saved.stat().st_size / 1048576.0, 2),
        "tpl_collection": TPL_COL_NAME,
        "archetypes": tree_stats,
        "gn_links_fixed": gn_fixed,
        "point_clouds_updated": pc_stats,
        "cerros_smoothed": cerros_smoothed,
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
            "broken_ese_gn_links": len(broken_gn),
        },
        "previews": previews,
        "elapsed_s": round(time.time() - t0, 2),
    }
    rep_p.parent.mkdir(parents=True, exist_ok=True)
    rep_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[L10_4_ARBOLES_OK] out={saved.name} ({report['output_mb']} MB) | "
        f"tpls={len(tree_stats)} gn_fixed={sum(gn_fixed.values())} broken={len(broken_gn)} | "
        f"new_imgs=0 | {report['elapsed_s']}s",
        flush=True,
    )
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="L10.4: Arboles frondosos reales instanciados y fix GN ESE.")
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--report-json", required=True)
    ap.add_argument("--preview-dir", default="", help="Si se indica, renderiza 3 vistas locales Cycles CPU 16 spp.")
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
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    raise SystemExit(main())
