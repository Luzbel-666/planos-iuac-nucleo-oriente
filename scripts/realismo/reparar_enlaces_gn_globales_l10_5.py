#!/usr/bin/env python3
"""
scripts/realismo/reparar_enlaces_gn_globales_l10_5.py

L10.5 (Parte 1) — Reparacion global de enlaces Geometry Nodes rotos
(`GeometryNodeInputNamedAttribute` con socket de salida deshabilitado
`VECTOR (enabled=False)` conectado a entrada `INT (enabled=True)`).

Preserva intactos los nodos `Collection Info` con `col=None` (alfombras de
pasto retiradas por el usuario): NO re-asigna ninguna coleccion; unicamente
re-cablea el socket `Named Attribute` hacia el tipo habilitado correcto.

Compatible con Blender 3.6.23 LTS (edicion/guardado atomico), sin
`denoiser="OPTIX"`, sin `REALIZE_INSTANCES`, sin `use_auto_smooth`, sin
rutas `blender.exe` fijas.

Uso:
  python scripts/realismo/reparar_enlaces_gn_globales_l10_5.py \\
    --input escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_4_CIUDAD_Y_ARBOLES.blend \\
    --output escenas/trabajo/01_sandboxes/tmp_l10_5_gn_fixed.blend \\
    --report-json "04_Trabajo en equipo/00_Integracion_Final/reporte_gn_globales_l10_5.json"
"""

from __future__ import annotations

import argparse
import hashlib
import json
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
from iuac_core.paths import resolve_blender_bin  # noqa: E402
from iuac_core.sector_spec import LOCKED_MATERIALS  # noqa: E402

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

DATA_TYPE_TO_SOCKET_TYPE: dict[str, str] = {
    "INT": "INT",
    "FLOAT": "VALUE",
    "FLOAT_VECTOR": "VECTOR",
    "BOOLEAN": "BOOLEAN",
    "FLOAT_COLOR": "RGBA",
}


# ---------------------------------------------------------------------------
# Logica pura (testeable en pytest con stubs sin bpy)
# ---------------------------------------------------------------------------
def repair_node_group_named_attr_links(ng: Any) -> list[dict[str, Any]]:
    """Re-cablea enlaces de `GeometryNodeInputNamedAttribute` cuyo socket de salida
    este deshabilitado o no coincida con `node.data_type`.

    Idempotente: una segunda pasada sobre un node group reparado devuelve `[]`.
    """
    changes: list[dict[str, Any]] = []
    for lk in list(ng.links):
        from_node = lk.from_node
        if getattr(from_node, "bl_idname", "") != "GeometryNodeInputNamedAttribute":
            continue
        data_type = str(getattr(from_node, "data_type", "") or "")
        expected_type = DATA_TYPE_TO_SOCKET_TYPE.get(data_type, "")
        from_sock = lk.from_socket
        to_sock = lk.to_socket
        mismatch = bool(expected_type and getattr(from_sock, "type", "") != expected_type)
        if getattr(from_sock, "enabled", True) and not mismatch and getattr(to_sock, "enabled", True):
            continue

        good_out = None
        for s in from_node.outputs:
            if getattr(s, "enabled", False) and (not expected_type or getattr(s, "type", "") == expected_type):
                good_out = s
                break
        if good_out is None:
            for s in from_node.outputs:
                if getattr(s, "enabled", False) and getattr(s, "name", "") == "Attribute":
                    good_out = s
                    break
        if good_out is None:
            continue

        to_node = lk.to_node
        target_in = to_sock
        if not getattr(target_in, "enabled", True):
            for inp in to_node.inputs:
                if (
                    getattr(inp, "enabled", False)
                    and getattr(inp, "name", "") == getattr(to_sock, "name", "")
                    and getattr(inp, "type", "") == getattr(good_out, "type", "")
                ):
                    target_in = inp
                    break
            if not getattr(target_in, "enabled", True):
                continue

        attr_name = ""
        if len(getattr(from_node, "inputs", ())) > 0:
            attr_name = str(getattr(from_node.inputs[0], "default_value", ""))

        info = {
            "node_group": getattr(ng, "name", ""),
            "from_node": getattr(from_node, "name", ""),
            "attr_name": attr_name,
            "data_type": data_type,
            "old_from_type": getattr(from_sock, "type", ""),
            "old_from_enabled": bool(getattr(from_sock, "enabled", False)),
            "new_from_type": getattr(good_out, "type", ""),
            "to_node": getattr(to_node, "name", ""),
            "to_sock": getattr(target_in, "name", ""),
            "to_sock_type": getattr(target_in, "type", ""),
        }
        ng.links.remove(lk)
        ng.links.new(good_out, target_in)
        changes.append(info)
    return changes


def _node_group_has_active_collection_info(ng: Any) -> bool:
    """Devuelve True si algun nodo Collection Info tiene coleccion asignada o enlazada."""
    col_infos = [nd for nd in ng.nodes if getattr(nd, "bl_idname", "") == "GeometryNodeCollectionInfo"]
    if not col_infos:
        return True
    for nd in col_infos:
        inp = nd.inputs[0] if len(nd.inputs) > 0 else None
        if inp is None:
            continue
        if getattr(inp, "is_linked", False) or getattr(inp, "default_value", None) is not None:
            return True
    return False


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


def _find_disabled_links_on_used_ngs(bpy: Any) -> list[dict[str, Any]]:
    used: dict[str, Any] = {}
    for o in bpy.data.objects:
        for md in o.modifiers:
            if md.type == "NODES" and md.node_group is not None:
                used[md.node_group.name] = md.node_group
    bad: list[dict[str, Any]] = []
    for ng_name in sorted(used):
        ng = used[ng_name]
        for lk in ng.links:
            if not lk.from_socket.enabled or not lk.to_socket.enabled:
                bad.append({
                    "ng": ng_name,
                    "from": f"{lk.from_node.name}.{lk.from_socket.name}({lk.from_socket.type},en={lk.from_socket.enabled})",
                    "to": f"{lk.to_node.name}.{lk.to_socket.name}({lk.to_socket.type},en={lk.to_socket.enabled})",
                })
    return bad


# ---------------------------------------------------------------------------
# Worker Blender 3.6
# ---------------------------------------------------------------------------
def _run_worker(args: argparse.Namespace) -> int:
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

    # Snapshots pre-proceso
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

    # Mapeo ng.name -> objetos usuarios y snapshot de Collection Info None
    ng_to_objs: dict[str, list[str]] = {}
    for o in sorted(bpy.data.objects, key=lambda x: x.name):
        for md in o.modifiers:
            if md.type == "NODES" and md.node_group is not None:
                ng_to_objs.setdefault(md.node_group.name, [])
                if o.name not in ng_to_objs[md.node_group.name]:
                    ng_to_objs[md.node_group.name].append(o.name)

    none_col_before: set[tuple[str, str]] = set()
    for ng in bpy.data.node_groups:
        for nd in ng.nodes:
            if nd.bl_idname == "GeometryNodeCollectionInfo" and len(nd.inputs) > 0:
                if nd.inputs[0].default_value is None and not nd.inputs[0].is_linked:
                    none_col_before.add((ng.name, nd.name))

    # Reparacion global en TODOS los bpy.data.node_groups
    all_details: list[dict[str, Any]] = []
    repaired_ngs: list[str] = []
    active_repaired_objs: list[str] = []
    inactive_none_col_objs: list[str] = []

    for ng in sorted(bpy.data.node_groups, key=lambda x: x.name):
        changes = repair_node_group_named_attr_links(ng)
        if not changes:
            continue
        repaired_ngs.append(ng.name)
        users = ng_to_objs.get(ng.name, [])
        is_active = _node_group_has_active_collection_info(ng)
        for u_nm in users:
            if is_active:
                if u_nm not in active_repaired_objs:
                    active_repaired_objs.append(u_nm)
            else:
                if u_nm not in inactive_none_col_objs:
                    inactive_none_col_objs.append(u_nm)
        for ch in changes:
            ch["objects"] = list(users)
            ch["has_active_col"] = is_active
        all_details.extend(changes)

    # Verificar que ningun Collection Info que estaba en None fue alterado
    none_col_after: set[tuple[str, str]] = set()
    for ng in bpy.data.node_groups:
        for nd in ng.nodes:
            if nd.bl_idname == "GeometryNodeCollectionInfo" and len(nd.inputs) > 0:
                if nd.inputs[0].default_value is None and not nd.inputs[0].is_linked:
                    none_col_after.add((ng.name, nd.name))
    assert none_col_before == none_col_after, (
        f"ABORTADO: cambiaron Collection Info col=None: "
        f"diff={none_col_before.symmetric_difference(none_col_after)}"
    )

    bpy.context.view_layer.update()

    # Aserciones post-proceso
    broken_after = _find_disabled_links_on_used_ngs(bpy)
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

    assert not broken_after, f"ABORTADO: enlaces GN deshabilitados persistentes: {broken_after}"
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

    saved = safe_save_blend(bpy, out_p, compress=True, relative_remap=True)

    report = {
        "schema_version": "1.0",
        "phase": "L10.5_REPARACION_GN_GLOBAL",
        "blender_version": bpy.app.version_string,
        "input_blend": str(in_p),
        "output_blend": str(saved),
        "output_mb": round(saved.stat().st_size / 1048576.0, 2),
        "repaired_node_groups": len(repaired_ngs),
        "repaired_node_group_names": repaired_ngs,
        "repaired_links": len(all_details),
        "active_repaired_objects": sorted(active_repaired_objs),
        "inactive_none_col_objects": sorted(inactive_none_col_objs),
        "none_col_preserved_count": len(none_col_after),
        "broken_links_after": len(broken_after),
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
        "details": all_details,
        "elapsed_s": round(time.time() - t0, 2),
    }
    rep_p.parent.mkdir(parents=True, exist_ok=True)
    rep_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[L10_5_GN_GLOBAL_OK] out={saved.name} ({report['output_mb']} MB) | "
        f"repaired_ngs={len(repaired_ngs)} repaired_links={len(all_details)} "
        f"active_objs={len(active_repaired_objs)} inactive_none_col={len(inactive_none_col_objs)} "
        f"broken_after={len(broken_after)} new_imgs=0 | {report['elapsed_s']}s",
        flush=True,
    )
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="L10.5: Reparacion global de enlaces Named Attribute rotos en GN.")
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--report-json", required=True)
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
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    raise SystemExit(main())
