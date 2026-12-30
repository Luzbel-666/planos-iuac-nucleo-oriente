#!/usr/bin/env python3
"""
scripts/realismo/organizar_sectores_y_viewlayers_maestro.py

Organiza de forma idempotente la escena maestra SVBC + IUAC (Blender 3.6.23 LTS)
en los 9 macro-sectores oficiales (SEC_01..SEC_09), des-duplica enlaces de
colecciones (ej. INT_B_Realismo_BK_PBR), organiza camaras en Cams_QA_Ext /
Cams_QA_Int / Cams_Video sin borrar ninguna, crea/actualiza los 7 View Layers
nativos declarados en `04_Trabajo en equipo/sectores_escena.json`, y sanea por
BVH vertical (margen 3.0 m) los arboles/palmeras de Horizonte_Bosque_Perimetral
y Horizonte_Palmas_Perimetral sobre plataformas, rodajes, pistas, terminal y vias.

Regla de oro: NO renombra ninguna coleccion ni objeto interno existente y NO
altera `matrix_world` ni `hide_render` de ningun objeto.

Uso:
  blender --background --factory-startup <in.blend> --python-exit-code 1 \
    --python scripts/realismo/organizar_sectores_y_viewlayers_maestro.py -- \
    --output <out.blend> --report-json <reporte.json>
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Vector

REPO_ROOT = Path(__file__).resolve().parents[2]
SECTORES_MOD_PATH = REPO_ROOT / "scripts" / "iuac_core" / "sectores.py"

FACADE_COLS = (
    "01_Ext_Ala_Derecha_IUAC",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
)

INT_CAM_TOKENS = (
    "_int_", "int_", "recep", "pasillo", "auditor", "bano", "cocina",
    "comedor_int", "twr_real", "twr_sim", "cabina_twr", "aula", "delta",
    "eco_", "kilo", "coordinacion", "jefatura", "direccion", "cuartico",
    "app_", "simulador", "vestibulo", "cutaway", "hallpb", "salon",
)
VIDEO_CAM_TOKENS = ("v1_s", "v2_c", "cam_video", "video_")


def _load_sectores_module():
    spec = importlib.util.spec_from_file_location("iuac_core_sectores", str(SECTORES_MOD_PATH))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"No se pudo cargar {SECTORES_MOD_PATH}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["iuac_core_sectores"] = mod
    spec.loader.exec_module(mod)
    return mod


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(
        description="Organiza sectores SEC_01..SEC_09, View Layers y saneamiento airside en maestro SVBC+IUAC."
    )
    p.add_argument("--input", default="", help="Ruta informativa al .blend de entrada (normalmente pasado a blender -b).")
    p.add_argument("--output", required=True, help="Ruta de salida .blend (por defecto prohibido sobrescribir --input).")
    p.add_argument("--report-json", default="", help="Ruta al JSON de reporte y verificacion (opcional: deriva de --output).")
    p.add_argument("--sectores-json", default="", help="Ruta opcional a sectores_escena.json.")
    p.add_argument("--margin-m", type=float, default=3.0, help="Margen lateral BVH en metros para filtrar arboles horizonte.")
    p.add_argument("--allow-overwrite", action="store_true", help="Permite sobrescribir el mismo archivo de entrada.")
    return p.parse_args(argv)


def _facade_fingerprint() -> dict[str, str]:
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


def _snapshot_objects(scene: bpy.types.Scene) -> dict[str, tuple[list[float], bool]]:
    snap: dict[str, tuple[list[float], bool]] = {}
    for o in scene.objects:
        mw_flat = [float(o.matrix_world[r][c]) for r in range(4) for c in range(4)]
        snap[o.name] = (mw_flat, bool(o.hide_render))
    return snap


def _max_matrix_delta(
    before: dict[str, tuple[list[float], bool]],
    after: dict[str, tuple[list[float], bool]],
) -> tuple[float, list[str], list[str]]:
    max_d = 0.0
    hr_changed: list[str] = []
    missing = sorted(set(before.keys()) - set(after.keys()))
    for name, (m0, hr0) in before.items():
        if name not in after:
            continue
        m1, hr1 = after[name]
        for a, b in zip(m0, m1):
            d = abs(a - b)
            if d > max_d:
                max_d = d
        if hr0 != hr1:
            hr_changed.append(name)
    return max_d, hr_changed, missing


def _ensure_child_col(parent: bpy.types.Collection, name: str) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    if col.name not in parent.children:
        parent.children.link(col)
    return col


def _unlink_col_from_all_parents(target: bpy.types.Collection, keep_parent: bpy.types.Collection) -> int:
    removed = 0
    scene_root = bpy.context.scene.collection
    candidates = [scene_root] + list(bpy.data.collections)
    for par in candidates:
        if par == keep_parent or par == target:
            continue
        if target.name in par.children:
            par.children.unlink(target)
            removed += 1
    return removed


def _move_col_under(col_name: str, new_parent: bpy.types.Collection) -> bool:
    col = bpy.data.collections.get(col_name)
    if col is None or col == new_parent:
        return False
    # Evitar ciclos y reportes falsos de movimiento cuando ya esta unicamente bajo new_parent
    if col.name in {c.name for c in new_parent.children}:
        removed = _unlink_col_from_all_parents(col, new_parent)
        return removed > 0
    if col.name not in new_parent.children:
        new_parent.children.link(col)
    _unlink_col_from_all_parents(col, new_parent)
    return True


def _organize_collections(scene: bpy.types.Scene, cfg: dict[str, Any]) -> dict[str, Any]:
    root = scene.collection
    moved: list[tuple[str, str]] = []
    created_secs: list[str] = []

    # Registrar colecciones doblemente enlazadas antes de reorganizar (ej. INT_B_Realismo_BK_PBR)
    all_parents_pre = [root] + list(bpy.data.collections)
    duplicates_before: dict[str, list[str]] = {}
    for col in list(bpy.data.collections):
        parents = sorted(p.name for p in all_parents_pre if col.name in p.children)
        if len(parents) > 1:
            duplicates_before[col.name] = parents

    # Guardar lista de colecciones antes de modificar enlaces
    sectores_cfg = cfg.get("sectores", {})
    for sec_name, sec_spec in sectores_cfg.items():
        if bpy.data.collections.get(sec_name) is None:
            created_secs.append(sec_name)
        sec_col = _ensure_child_col(root, sec_name)
        _unlink_col_from_all_parents(sec_col, root)

        for cn in sec_spec.get("colecciones", []):
            if bpy.data.collections.get(cn) is None and cn in ("Cams_QA_Ext", "Cams_QA_Int", "Cams_Video"):
                _ensure_child_col(sec_col, cn)
                created_secs.append(cn)
                continue
            if _move_col_under(cn, sec_col):
                moved.append((cn, sec_name))

        for sub_name, sub_spec in sec_spec.get("subsectores", {}).items():
            if bpy.data.collections.get(sub_name) is None:
                created_secs.append(sub_name)
            sub_col = _ensure_child_col(sec_col, sub_name)
            _unlink_col_from_all_parents(sub_col, sec_col)
            for cn in sub_spec.get("colecciones", []):
                if _move_col_under(cn, sub_col):
                    moved.append((cn, sub_name))

        if sec_spec.get("force_hide_viewport"):
            sec_col.hide_viewport = True
            for ch in sec_col.children_recursive:
                ch.hide_viewport = True
        if sec_spec.get("force_hide_render"):
            sec_col.hide_render = True
            for ch in sec_col.children_recursive:
                ch.hide_render = True

    # Garantizar des-duplicacion de cualquier coleccion doblemente enlazada (ej. INT_B_Realismo_BK_PBR)
    unlinked_dups: list[tuple[str, str]] = []
    expected_parent: dict[str, bpy.types.Collection] = {}
    for sec_name, sec_spec in sectores_cfg.items():
        sc_col = bpy.data.collections.get(sec_name)
        if sc_col is None:
            continue
        expected_parent[sec_name] = root
        for cn in sec_spec.get("colecciones", []):
            if bpy.data.collections.get(cn) is not None:
                expected_parent[cn] = sc_col
        for sub_name, sub_spec in sec_spec.get("subsectores", {}).items():
            sub_col = bpy.data.collections.get(sub_name)
            if sub_col is not None:
                expected_parent[sub_name] = sc_col
                for cn in sub_spec.get("colecciones", []):
                    if bpy.data.collections.get(cn) is not None:
                        expected_parent[cn] = sub_col

    all_parents = [root] + list(bpy.data.collections)
    for col in list(bpy.data.collections):
        parents = [p for p in all_parents if col.name in p.children]
        if len(parents) > 1:
            keep = expected_parent.get(col.name, parents[0])
            for p in parents:
                if p != keep:
                    p.children.unlink(col)
                    unlinked_dups.append((col.name, p.name))

    # Preservar subcolecciones internas esperadas (ej. Fachada_Este_34v_Modificada, PB_02B_Techos_LED, M2_Sim_Estado_*)
    preserved_checks: dict[str, bool] = {}
    for sec_spec in sectores_cfg.values():
        for ch_name, par_name in sec_spec.get("subcolecciones_preservadas", {}).items():
            par = bpy.data.collections.get(par_name)
            preserved_checks[f"{par_name}->{ch_name}"] = bool(par and ch_name in par.children)
        for sub_spec in sec_spec.get("subsectores", {}).values():
            for ch_name, par_name in sub_spec.get("subcolecciones_preservadas", {}).items():
                par = bpy.data.collections.get(par_name)
                preserved_checks[f"{par_name}->{ch_name}"] = bool(par and ch_name in par.children)

    return {
        "created_collections": sorted(set(created_secs)),
        "duplicates_before": duplicates_before,
        "moved_count": len(moved),
        "unlinked_duplicates": unlinked_dups,
        "preserved_subcollections": preserved_checks,
    }


def _classify_camera(cam_name: str) -> str:
    low = cam_name.lower()
    if any(tok in low for tok in VIDEO_CAM_TOKENS):
        return "Cams_Video"
    if any(tok in low for tok in INT_CAM_TOKENS):
        return "Cams_QA_Int"
    return "Cams_QA_Ext"


def _organize_cameras_in_sec08(cfg: dict[str, Any]) -> dict[str, Any]:
    sec08 = bpy.data.collections.get("SEC_08_Iluminacion_Global_y_Camaras")
    if sec08 is None:
        return {"skipped": True}
    cam_cols = {
        nm: _ensure_child_col(sec08, nm)
        for nm in ("Cams_QA_Ext", "Cams_QA_Int", "Cams_Video")
    }
    source_col_names = (
        "00_Camaras_y_Referencia",
        "08_Iluminacion_y_Camaras_360",
        "INT_A_QA_Camaras",
        "INT_B_Camaras_QA",
        "INT_FINAL_Camaras_QA",
        "M4_SVBC_Camaras_QA",
    )
    moved_counts: Counter[str] = Counter()
    already_counts: Counter[str] = Counter()

    for cn in source_col_names:
        col = bpy.data.collections.get(cn)
        if col is None:
            continue
        for ob in list(col.objects):
            if ob.type != "CAMERA":
                continue
            target_name = _classify_camera(ob.name)
            target_col = cam_cols[target_name]
            if ob.name not in target_col.objects:
                target_col.objects.link(ob)
            if ob.name in col.objects:
                col.objects.unlink(ob)
            moved_counts[target_name] += 1

    for nm, col in cam_cols.items():
        already_counts[nm] = sum(1 for ob in col.objects if ob.type == "CAMERA")

    return {
        "moved_this_run": dict(moved_counts),
        "totals_in_cam_subcols": dict(already_counts),
    }


def _configure_view_layers(
    scene: bpy.types.Scene,
    sectores_mod: Any,
    cfg: dict[str, Any],
    json_path: Path | None,
) -> dict[str, Any]:
    vl_defs = cfg.get("view_layers", {})
    created: list[str] = []
    applied: dict[str, Any] = {}

    for vl_name in vl_defs.keys():
        vl = scene.view_layers.get(vl_name)
        if vl is None:
            vl = scene.view_layers.new(name=vl_name)
            created.append(vl_name)
        res = sectores_mod.aplicar_perfil_sector(
            scene,
            vl_name,
            view_layer=vl,
            sync_compositor=False,
            json_path=json_path,
        )
        applied[vl_name] = res

    # Garantizar ViewLayer maestro activo y nodo R_LAYERS alineado al guardar
    if "ViewLayer" in scene.view_layers:
        if bpy.context.window is not None:
            bpy.context.window.view_layer = scene.view_layers["ViewLayer"]
        if scene.use_nodes and scene.node_tree:
            for node in scene.node_tree.nodes:
                if node.type == "R_LAYERS":
                    node.layer = "ViewLayer"

    return {"created_view_layers": created, "applied": applied}


def _sanitize_horizon_trees(sectores_mod: Any, margin_m: float) -> dict[str, Any]:
    bvhs = sectores_mod.construir_bvhs_exclusion_airside_y_vialidad(bpy)
    result: dict[str, Any] = {
        "margin_m": margin_m,
        "exclusion_meshes_count": len(bvhs),
        "exclusion_meshes_sample": sorted(bvhs.keys())[:25],
        "objects": {},
    }

    for hname in ("Horizonte_Bosque_Perimetral", "Horizonte_Palmas_Perimetral"):
        obj = bpy.data.objects.get(hname)
        if obj is None or obj.type != "MESH" or obj.data is None:
            result["objects"][hname] = {"found": False}
            continue
        mw = obj.matrix_world
        pts_before = len(obj.data.vertices)
        hits_before: Counter[str] = Counter()
        bad_indices: set[int] = set()

        for vi, v in enumerate(obj.data.vertices):
            p = mw @ v.co
            if -1600.0 <= p.x <= 1600.0 and -1600.0 <= p.y <= 1600.0:
                hit = sectores_mod.detectar_colision_airside_xy(p.x, p.y, bvhs, margin_m=margin_m)
                if hit is not None:
                    bad_indices.add(vi)
                    hits_before[hit] += 1

        if bad_indices:
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            bm.verts.ensure_lookup_table()
            to_del = [bm.verts[i] for i in sorted(bad_indices) if i < len(bm.verts)]
            bmesh.ops.delete(bm, geom=to_del, context="VERTS")
            bm.to_mesh(obj.data)
            bm.free()
            obj.data.update()

        # Re-verificacion exacta post-filtrado (0 m y margin_m)
        hits_after_0m = 0
        hits_after_margin = 0
        for v in obj.data.vertices:
            p = mw @ v.co
            if -1600.0 <= p.x <= 1600.0 and -1600.0 <= p.y <= 1600.0:
                if sectores_mod.detectar_colision_airside_xy(p.x, p.y, bvhs, margin_m=0.0) is not None:
                    hits_after_0m += 1
                if sectores_mod.detectar_colision_airside_xy(p.x, p.y, bvhs, margin_m=margin_m) is not None:
                    hits_after_margin += 1

        result["objects"][hname] = {
            "found": True,
            "pts_before": pts_before,
            "pts_removed": len(bad_indices),
            "pts_after": len(obj.data.vertices),
            "hits_removed_by_surface": dict(hits_before),
            "hits_after_0m": hits_after_0m,
            "hits_after_margin": hits_after_margin,
        }

    return result


def _collect_gn_refs(scene: bpy.types.Scene) -> list[dict[str, str]]:
    refs: list[dict[str, str]] = []
    for o in scene.objects:
        for m in o.modifiers:
            if m.type == "NODES" and m.node_group:
                for n in m.node_group.nodes:
                    if n.type == "COLLECTION_INFO" and n.inputs["Collection"].default_value:
                        refs.append({
                            "obj": o.name,
                            "mod": m.name,
                            "col": n.inputs["Collection"].default_value.name,
                        })
    refs.sort(key=lambda r: (r["obj"], r["mod"], r["col"]))
    return refs


def main() -> int:
    t0 = time.time()
    args = _parse_args()
    out_path = Path(args.output).resolve()
    rep_path = Path(args.report_json).resolve() if str(args.report_json).strip() else out_path.with_name(f"{out_path.stem}_sectores_report.json")
    in_path = Path(bpy.data.filepath).resolve() if bpy.data.filepath else None

    if in_path is not None and out_path == in_path and not args.allow_overwrite:
        raise RuntimeError(
            f"Seguridad: prohibido sobrescribir el archivo de entrada ({in_path}). Usa otro --output."
        )

    sectores_mod = _load_sectores_module()
    json_path = Path(args.sectores_json).resolve() if args.sectores_json else None
    cfg = sectores_mod.obtener_sectores(json_path)

    scene = bpy.context.scene
    bpy.context.view_layer.update()

    # Snapshots pre-proceso
    fp_before = _facade_fingerprint()
    obj_snap_before = _snapshot_objects(scene)
    gn_refs_before = _collect_gn_refs(scene)
    cams_before = sum(1 for o in scene.objects if o.type == "CAMERA")
    twr_real = bpy.data.collections.get("M2_Sim_Estado_REAL")
    twr_sim = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
    twr_before = {
        "REAL_hide_render": bool(twr_real.hide_render) if twr_real else None,
        "REAL_hide_viewport": bool(twr_real.hide_viewport) if twr_real else None,
        "SIM_hide_render": bool(twr_sim.hide_render) if twr_sim else None,
        "SIM_hide_viewport": bool(twr_sim.hide_viewport) if twr_sim else None,
    }

    # 1. Organizacion en 9 macro-sectores SEC_01..SEC_09 + des-duplicacion
    org_stats = _organize_collections(scene, cfg)

    # 2. Organizacion de camaras dentro de SEC_08 sin borrar ninguna
    cam_stats = _organize_cameras_in_sec08(cfg)

    # 3. Saneamiento BVH de arboles/palmeras de Horizonte sobre plataformas/rodajes/pistas/terminal/vias
    horiz_stats = _sanitize_horizon_trees(sectores_mod, margin_m=args.margin_m)

    # 4. Configuracion de los 7 View Layers nativos + ViewLayer maestro
    vl_stats = _configure_view_layers(scene, sectores_mod, cfg, json_path)

    bpy.context.view_layer.update()

    # Verificaciones post-proceso
    fp_after = _facade_fingerprint()
    facade_intact = (fp_before == fp_after)
    obj_snap_after = _snapshot_objects(scene)
    max_mat_delta, hr_changed, missing_objs = _max_matrix_delta(obj_snap_before, obj_snap_after)
    gn_refs_after = _collect_gn_refs(scene)
    cams_after = sum(1 for o in scene.objects if o.type == "CAMERA")
    twr_after = {
        "REAL_hide_render": bool(twr_real.hide_render) if twr_real else None,
        "REAL_hide_viewport": bool(twr_real.hide_viewport) if twr_real else None,
        "SIM_hide_render": bool(twr_sim.hide_render) if twr_sim else None,
        "SIM_hide_viewport": bool(twr_sim.hide_viewport) if twr_sim else None,
    }
    unpacked_imgs = [
        im.name for im in bpy.data.images
        if im.name not in ("Render Result", "Viewer Node") and im.source == "FILE" and not im.packed_file
    ]
    diag = sectores_mod.diagnosticar_sectores(scene, json_path)

    # Aserciones de integridad
    assert facade_intact, f"FACADE CHANGED: before={fp_before} after={fp_after}"
    assert max_mat_delta < 1e-6, f"Matrix world changed! max_delta={max_mat_delta}"
    assert not hr_changed, f"hide_render changed on objects: {hr_changed[:20]}"
    assert not missing_objs, f"Objects lost: {missing_objs[:20]}"
    assert cams_before == cams_after, f"Camera count changed: {cams_before} -> {cams_after}"
    assert twr_before == twr_after, f"TWR dual state changed: {twr_before} -> {twr_after}"
    assert gn_refs_before == gn_refs_after, "Geometry Nodes CollectionInfo references changed!"
    assert not diag["enlaces_duplicados"], f"Duplicate collection links remain: {diag['enlaces_duplicados']}"
    assert not diag["colecciones_sin_clasificar_raiz"], f"Unclassified root collections: {diag['colecciones_sin_clasificar_raiz']}"
    assert diag["todos_sectores_presentes"], f"Missing sectors: {diag['sectores_presentes']}"
    assert diag["todos_vl_iuac_root_activo"], f"INT_FINAL_Edificio_IUAC_Root excluded in some VL: {diag['view_layers']}"
    assert diag["todos_vl_sol_activo"], f"Sol_SVBC_Barcelona excluded in some VL: {diag['view_layers']}"
    for hn, hst in horiz_stats["objects"].items():
        if hst.get("found"):
            assert hst["hits_after_0m"] == 0, f"{hn} still has {hst['hits_after_0m']} hits at 0 m"
            assert hst["hits_after_margin"] == 0, f"{hn} still has {hst['hits_after_margin']} hits at {args.margin_m} m"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    rep_path.parent.mkdir(parents=True, exist_ok=True)
    mesh_ops_path = REPO_ROOT / "scripts" / "iuac_core" / "mesh_ops.py"
    spec_mo = importlib.util.spec_from_file_location("iuac_core_mesh_ops_sec", str(mesh_ops_path))
    if spec_mo is not None and spec_mo.loader is not None:
        mo_mod = importlib.util.module_from_spec(spec_mo)
        spec_mo.loader.exec_module(mo_mod)
        mo_mod.safe_save_blend(bpy, out_path, compress=True, allow_protected_name=bool(args.allow_overwrite))
    else:
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(out_path), compress=True)
    out_bytes = out_path.stat().st_size

    report = {
        "worker_id": "Worker_C",
        "blender_version": bpy.app.version_string,
        "input_blend": str(in_path) if in_path else args.input,
        "output_blend": str(out_path),
        "output_bytes": out_bytes,
        "output_mib": round(out_bytes / (1024 * 1024), 2),
        "elapsed_s": round(time.time() - t0, 2),
        "integrity": {
            "facade_intact": facade_intact,
            "max_matrix_world_delta": max_mat_delta,
            "hide_render_changed_count": len(hr_changed),
            "missing_objects_count": len(missing_objs),
            "cameras_before": cams_before,
            "cameras_after": cams_after,
            "twr_dual_preserved": (twr_before == twr_after),
            "twr_dual_state": twr_after,
            "gn_refs_count": len(gn_refs_after),
            "gn_refs_intact": (gn_refs_before == gn_refs_after),
            "unpacked_images_count": len(unpacked_imgs),
        },
        "organizacion": org_stats,
        "camaras": cam_stats,
        "saneamiento_horizonte": horiz_stats,
        "view_layers_config": {
            "created": vl_stats["created_view_layers"],
            "total": len(scene.view_layers),
            "names": [vl.name for vl in scene.view_layers],
        },
        "diagnostico": diag,
    }
    rep_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    h_bosque = horiz_stats["objects"].get("Horizonte_Bosque_Perimetral", {})
    h_palmas = horiz_stats["objects"].get("Horizonte_Palmas_Perimetral", {})
    print(
        f"[SECTORES_OK] out={out_path.name} ({report['output_mib']} MiB) | "
        f"secs=9/9 | vls={len(scene.view_layers)} | dups=0 | unclass=0 | "
        f"bosque_rm={h_bosque.get('pts_removed', 0)}/{h_bosque.get('pts_before', 0)} | "
        f"palmas_rm={h_palmas.get('pts_removed', 0)}/{h_palmas.get('pts_before', 0)} | "
        f"max_mat_d={max_mat_delta:.2e} | facade_intact={facade_intact} | elapsed={report['elapsed_s']}s",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
