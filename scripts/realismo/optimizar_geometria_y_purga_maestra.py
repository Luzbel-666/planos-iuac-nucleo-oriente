#!/usr/bin/env python3
"""
scripts/realismo/optimizar_geometria_y_purga_maestra.py

Optimización masiva de geometría (50M+ -> <16M polígonos efectivos), normalización
de escalas negativas, limpieza de mallas de 0 vértices y purga segura de objetos
obsoletos (`hide_viewport=True` AND `hide_render=True`) en `09_MAESTRO_REALISMO.blend`.

Compatible con Blender 3.6.23 LTS, 100 % idempotente y nunca sobrescribe `--input`.

Uso directo en Blender 3.6.23 LTS:
    blender -b --factory-startup --python-exit-code 1 \\
      --python scripts/realismo/optimizar_geometria_y_purga_maestra.py -- \\
      --input <in.blend> --output <out.blend> [--report-json <report.json>]

Uso desde Python del sistema:
    python3 scripts/realismo/optimizar_geometria_y_purga_maestra.py \\
      --input <in.blend> --output <out.blend> [--report-json <report.json>]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Constantes de protección (INVIOLABLES)
# ---------------------------------------------------------------------------
FACADE_COLS: tuple[str, ...] = (
    "01_Ext_Ala_Derecha_IUAC",
    "Fachada_Este_34v_Modificada",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
)

PROTECTED_EXACT_COLS: set[str] = set(FACADE_COLS) | {
    "M2_Sim_Estado_REAL",
    "M2_Sim_Estado_SIMULADOR",
    "M2_Sim_Hardware_Fijo",
    "SVBC_Pistas_15_33_y_02_20",
    "B1_Vialidad_Reconstruida_WGS84",
    "Realismo_Vialidad_Bloque3_SEG09C",
    "Realismo_Vias_Acceso_Hangares_Oeste",
    "Realismo_Vialidad_Acceso_Terminal",
    "Realismo_Palmas_Bismarckia",
    "03_Edificios_Terminales_IUAC",
}

PROTECTED_OBJ_EXACT: set[str] = {
    "SVBC_Pistas_15_33_y_02_20",
    "INT_FINAL_Edificio_IUAC_Root",
    "M4_Terreno_Ortofoto_IUAC_z18",
    "M4_Terreno_Ortofoto_IUAC_z19",
    "Terminal_2",
    "SVBC_Terminal",
    "SVBC_Calles_de_Rodaje",
    "SVBC_Lineas_Rodaje",
    "SVBC_Plataformas_Aprons",
    "INT_FINAL_Apron_Central_IUAC",
}

PROTECTED_OBJ_PREFIXES: tuple[str, ...] = (
    "B1_",
    "B2_",
    "B3_",
    "SEG-03",
    "M3_Av_",
    "INTB_Av_",
    "INTB_Aero_",
    "Vialidad_",
    "Via_",
    "Barrera_",
    "M3_Vehiculo_Via_",
    "IUAC_34v_",
    "Isleta_Central_",
    "M2_Sim_",
)


def _resolve_default_blender() -> str:
    env_b = os.environ.get("BLENDER_36_EXE", "").strip()
    if env_b and Path(env_b).is_file():
        return env_b
    for cand in (
        shutil.which("blender"),
        "/home/antigravity/tools/blender-3.6.23/blender",
        str(Path.home() / "tools" / "blender-3.6.23" / "blender"),
        str(Path.home() / ".local" / "bin" / "blender"),
        r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe",
    ):
        if cand and Path(cand).is_file():
            return str(cand)
    return "/home/antigravity/tools/blender-3.6.23/blender"


# ---------------------------------------------------------------------------
# Controller (si se ejecuta desde Python fuera de Blender)
# ---------------------------------------------------------------------------
def _parse_args(argv: list[str]) -> argparse.Namespace:
    args_list = argv[argv.index("--") + 1 :] if "--" in argv else argv[1:]
    p = argparse.ArgumentParser(
        description="Optimización masiva de geometría (<16M) y purga segura IUAC v2."
    )
    p.add_argument("--input", default="", help="Archivo .blend de entrada (solo lectura).")
    p.add_argument("--output", required=True, help="Archivo .blend de salida.")
    p.add_argument("--report-json", default="", help="Ruta JSON de reporte detallado.")
    p.add_argument(
        "--target-effective-polys",
        type=int,
        default=15_500_000,
        help="Tope máximo de polígonos efectivos visibles en escena (default: 15,500,000).",
    )
    p.add_argument("--blender", default="", help="Ruta opcional al ejecutable Blender 3.6.23.")
    return p.parse_args(args_list)


def _run_controller(args: argparse.Namespace) -> int:
    if not args.input:
        raise RuntimeError("Cuando se invoca fuera de Blender se requiere --input.")
    in_path = Path(args.input).resolve()
    out_path = Path(args.output).resolve()
    if not in_path.is_file():
        raise FileNotFoundError(f"No existe --input: {in_path}")
    if in_path == out_path:
        raise RuntimeError("Seguridad: --output no puede ser igual a --input.")

    blender_exe = args.blender or _resolve_default_blender()
    if not Path(blender_exe).is_file():
        raise FileNotFoundError(f"No se encontró Blender 3.6.23 en: {blender_exe}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        blender_exe,
        "-b",
        "--factory-startup",
        "--python-exit-code",
        "1",
        "--python",
        str(Path(__file__).resolve()),
        "--",
        "--input",
        str(in_path),
        "--output",
        str(out_path),
        "--target-effective-polys",
        str(args.target_effective_polys),
    ]
    if args.report_json:
        cmd.extend(["--report-json", str(Path(args.report_json).resolve())])
    proc = subprocess.run(cmd)
    return proc.returncode


# ---------------------------------------------------------------------------
# Worker Blender 3.6.23 LTS
# ---------------------------------------------------------------------------
def _facade_fingerprint(bpy: Any) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for cn in FACADE_COLS:
        col = bpy.data.collections.get(cn)
        if col is None:
            out[cn] = None
            continue
        h = hashlib.md5()
        for o in sorted(col.all_objects, key=lambda x: x.name):
            if o.type == "MESH" and o.data is not None:
                h.update(f"{o.name}:{len(o.data.vertices)}:{len(o.data.polygons)};".encode("utf-8"))
        out[cn] = h.hexdigest()
    return out


def _col_effective_polys(col: Any, cache: dict[str, int] | None = None) -> int:
    if cache is not None and col.name in cache:
        return cache[col.name]
    tot = 0
    for o in col.all_objects:
        if o.hide_render:
            continue
        if o.type == "MESH" and o.data is not None:
            tot += len(o.data.polygons)
        elif o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection is not None:
            tot += _col_effective_polys(o.instance_collection, cache)
    if cache is not None:
        cache[col.name] = tot
    return tot


def compute_effective_polys(bpy: Any, scene: Any = None) -> dict[str, int]:
    sc = scene or bpy.context.scene
    col_cache: dict[str, int] = {}
    direct_all = 0
    inst_all = 0
    direct_vis = 0
    inst_vis = 0
    for o in sc.objects:
        if o.type == "MESH" and o.data is not None:
            np = len(o.data.polygons)
            direct_all += np
            if not o.hide_render:
                direct_vis += np
        elif o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection is not None:
            cp = _col_effective_polys(o.instance_collection, col_cache)
            inst_all += cp
            if not o.hide_render:
                inst_vis += cp
    return {
        "direct_all": direct_all,
        "instanced_all": inst_all,
        "total_all": direct_all + inst_all,
        "direct_visible": direct_vis,
        "instanced_visible": inst_vis,
        "total_visible": direct_vis + inst_vis,
    }


def _exact_world_matrix(obj: Any) -> Any:
    from mathutils import Matrix  # type: ignore

    chain = []
    cur = obj
    while cur is not None:
        chain.append(cur)
        cur = cur.parent
    mat = Matrix.Identity(4)
    for node in reversed(chain):
        mat = mat @ node.matrix_parent_inverse @ node.matrix_basis
    return mat


def _world_bbox_pts(obj: Any) -> tuple[float, float, float, float, float, float] | None:
    from mathutils import Vector  # type: ignore

    if not obj.bound_box:
        return None
    mw = obj.matrix_world
    pts = [mw @ Vector(c) for c in obj.bound_box]
    return (
        min(p.x for p in pts),
        max(p.x for p in pts),
        min(p.y for p in pts),
        max(p.y for p in pts),
        min(p.z for p in pts),
        max(p.z for p in pts),
    )


def _collection_world_bbox(col: Any) -> tuple[float, float, float, float, float, float] | None:
    from mathutils import Vector  # type: ignore

    pts = []
    for o in col.all_objects:
        if o.type == "MESH" and o.data and len(o.data.vertices) > 0 and not o.hide_render and o.bound_box:
            mw = o.matrix_world
            for c in o.bound_box:
                pts.append(mw @ Vector(c))
    if not pts:
        return None
    return (
        min(p.x for p in pts),
        max(p.x for p in pts),
        min(p.y for p in pts),
        max(p.y for p in pts),
        min(p.z for p in pts),
        max(p.z for p in pts),
    )


def _collection_unique_polys(col: Any) -> int:
    seen: set[str] = set()
    tot = 0
    for o in col.all_objects:
        if o.type == "MESH" and o.data is not None and o.data.name not in seen:
            seen.add(o.data.name)
            tot += len(o.data.polygons)
    return tot


def _collection_total_polys(col: Any) -> int:
    return sum(
        len(o.data.polygons)
        for o in col.all_objects
        if o.type == "MESH" and o.data is not None and not o.hide_render
    )


def _swap_mesh_preserving_object_slots(bpy: Any, old_mesh: Any, new_mesh: Any) -> int:
    """Reemplaza `old_mesh` por `new_mesh` en todos sus usuarios, preservando slots LINK='OBJECT'."""
    users = [o for o in bpy.data.objects if o.type == "MESH" and o.data == old_mesh]
    swapped = 0
    for o in users:
        obj_slots = [
            (idx, slot.link, slot.material)
            for idx, slot in enumerate(o.material_slots)
            if slot.link == "OBJECT"
        ]
        o.data = new_mesh
        for idx, link_mode, mat in obj_slots:
            if idx < len(o.material_slots):
                o.material_slots[idx].link = link_mode
                o.material_slots[idx].material = mat
        swapped += 1
    old_name = old_mesh.name
    if old_mesh.users == 0:
        bpy.data.meshes.remove(old_mesh)
    new_mesh.name = old_name
    return swapped


def _mesh_local_bbox_fast(mesh: Any) -> tuple[float, float, float, float, float, float] | None:
    if mesh is None or len(mesh.vertices) == 0:
        return None
    try:
        import numpy as np  # type: ignore

        n = len(mesh.vertices)
        buf = np.empty(n * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", buf)
        pts = buf.reshape((n, 3))
        mn = pts.min(axis=0)
        mx = pts.max(axis=0)
        return (
            float(mn[0]),
            float(mx[0]),
            float(mn[1]),
            float(mx[1]),
            float(mn[2]),
            float(mx[2]),
        )
    except Exception:
        xs = [v.co.x for v in mesh.vertices]
        ys = [v.co.y for v in mesh.vertices]
        zs = [v.co.z for v in mesh.vertices]
        return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def _mesh_bbox_expansion_m(
    src_bb: tuple[float, float, float, float, float, float] | None,
    dst_bb: tuple[float, float, float, float, float, float] | None,
) -> float:
    if src_bb is None or dst_bb is None:
        return 0.0
    return max(
        src_bb[0] - dst_bb[0],
        dst_bb[1] - src_bb[1],
        src_bb[2] - dst_bb[2],
        dst_bb[3] - src_bb[3],
        src_bb[4] - dst_bb[4],
        dst_bb[5] - src_bb[5],
    )


def _clamp_mesh_vertices_to_bbox(
    mesh: Any,
    ref_bb: tuple[float, float, float, float, float, float],
    margin: float = 0.005,
) -> int:
    if mesh is None or len(mesh.vertices) == 0:
        return 0
    lo_x, hi_x = ref_bb[0] - margin, ref_bb[1] + margin
    lo_y, hi_y = ref_bb[2] - margin, ref_bb[3] + margin
    lo_z, hi_z = ref_bb[4] - margin, ref_bb[5] + margin
    try:
        import numpy as np  # type: ignore

        n = len(mesh.vertices)
        buf = np.empty(n * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", buf)
        pts = buf.reshape((n, 3))
        lo = np.array([lo_x, lo_y, lo_z], dtype=np.float32)
        hi = np.array([hi_x, hi_y, hi_z], dtype=np.float32)
        mask = (pts < lo) | (pts > hi)
        changed = int(mask.any(axis=1).sum())
        if changed > 0:
            np.clip(pts, lo, hi, out=pts)
            mesh.vertices.foreach_set("co", pts.ravel())
            mesh.update()
        return changed
    except Exception:
        changed = 0
        for v in mesh.vertices:
            nx = min(max(v.co.x, lo_x), hi_x)
            ny = min(max(v.co.y, lo_y), hi_y)
            nz = min(max(v.co.z, lo_z), hi_z)
            if nx != v.co.x or ny != v.co.y or nz != v.co.z:
                v.co.x, v.co.y, v.co.z = nx, ny, nz
                changed += 1
        if changed > 0:
            mesh.update()
        return changed


def _weld_mesh_vertices(bpy: Any, mesh_name: str, dist: float = 0.0005) -> dict[str, Any]:
    import bmesh  # type: ignore

    mesh = bpy.data.meshes.get(mesh_name)
    if mesh is None:
        return {"target": mesh_name, "status": "missing"}
    if mesh.get("iuac_opt_v2_done"):
        return {
            "target": mesh_name,
            "status": "skipped_idempotent",
            "polys_before": len(mesh.polygons),
            "polys_after": len(mesh.polygons),
        }
    p_before = len(mesh.polygons)
    v_before = len(mesh.vertices)
    bb_before = _mesh_local_bbox_fast(mesh)

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=float(dist))
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    bb_after = _mesh_local_bbox_fast(mesh)
    delta = 0.0
    if bb_before and bb_after:
        delta = round(max(abs(a - b) for a, b in zip(bb_before, bb_after)), 6)
    mesh["iuac_opt_v2_done"] = True
    return {
        "target": mesh_name,
        "status": "welded",
        "verts_before": v_before,
        "verts_after": len(mesh.vertices),
        "polys_before": p_before,
        "polys_after": len(mesh.polygons),
        "bbox_max_delta_m": delta,
    }


def _eval_decimate_candidate(
    bpy: Any,
    src_mesh: Any,
    sc: Any,
    *,
    decimate_type: str = "COLLAPSE",
    ratio: float = 0.5,
    delimit: set[str] = frozenset(),
    angle_limit_rad: float = 0.0,
) -> Any:
    tmp_obj = bpy.data.objects.new("_iuac_tmp_dec_obj", src_mesh)
    sc.collection.objects.link(tmp_obj)
    try:
        mod = tmp_obj.modifiers.new(name="IUAC_Decimate", type="DECIMATE")
        mod.decimate_type = decimate_type
        if decimate_type == "COLLAPSE":
            mod.ratio = max(0.008, min(0.98, float(ratio)))
            mod.delimit = set(delimit)
            mod.use_collapse_triangulate = False
        elif decimate_type == "DISSOLVE":
            mod.angle_limit = float(angle_limit_rad)
            mod.delimit = set(delimit)
        deps = bpy.context.evaluated_depsgraph_get()
        ev = tmp_obj.evaluated_get(deps)
        new_mesh = bpy.data.meshes.new_from_object(
            ev, preserve_all_data_layers=True, depsgraph=deps
        )
        new_mesh.use_auto_smooth = getattr(src_mesh, "use_auto_smooth", False)
        new_mesh.auto_smooth_angle = getattr(src_mesh, "auto_smooth_angle", math.radians(35.0))
        return new_mesh
    finally:
        if tmp_obj.name in sc.collection.objects:
            sc.collection.objects.unlink(tmp_obj)
        bpy.data.objects.remove(tmp_obj)


def _run_single_decimate(
    bpy: Any,
    src_mesh: Any,
    ratio: float,
    delimit: set[str],
    tmp_sc: Any = None,
) -> Any:
    sc = tmp_sc or bpy.context.scene
    src_bb = _mesh_local_bbox_fast(src_mesh)
    new_mesh = _eval_decimate_candidate(
        bpy, src_mesh, sc, decimate_type="COLLAPSE", ratio=ratio, delimit=delimit
    )
    if src_bb is None or len(new_mesh.vertices) == 0:
        return new_mesh

    exp = _mesh_bbox_expansion_m(src_bb, _mesh_local_bbox_fast(new_mesh))
    if exp > 0.10:
        ratio_safe = min(0.95, max(float(ratio) * 1.8, 0.20))
        if ratio_safe > float(ratio) + 1e-4:
            cand_safe = _eval_decimate_candidate(
                bpy, src_mesh, sc, decimate_type="COLLAPSE", ratio=ratio_safe, delimit=delimit
            )
            exp2 = _mesh_bbox_expansion_m(src_bb, _mesh_local_bbox_fast(cand_safe))
            if exp2 <= 0.015:
                bpy.data.meshes.remove(new_mesh)
                return cand_safe
            if ratio_safe >= 0.85:
                bpy.data.meshes.remove(new_mesh)
                bpy.data.meshes.remove(cand_safe)
                return src_mesh.copy()
            bpy.data.meshes.remove(new_mesh)
            new_mesh = cand_safe
        elif ratio_safe >= 0.85:
            bpy.data.meshes.remove(new_mesh)
            return src_mesh.copy()

        _clamp_mesh_vertices_to_bbox(new_mesh, src_bb, margin=0.005)
    elif exp > 0.015:
        _clamp_mesh_vertices_to_bbox(new_mesh, src_bb, margin=0.005)
    return new_mesh


def _decimate_mesh_to_target(
    bpy: Any,
    mesh_name: str,
    target_polys: int,
    *,
    allow_fallback_mat_only: bool = True,
    force: bool = False,
    tmp_sc: Any = None,
    skip_uv_first: bool = False,
) -> dict[str, Any]:
    mesh = bpy.data.meshes.get(mesh_name)
    if mesh is None:
        return {"target": mesh_name, "status": "missing"}
    p_before = len(mesh.polygons)
    if not force and (mesh.get("iuac_opt_v2_done") or p_before <= int(target_polys * 1.05)):
        return {
            "target": mesh_name,
            "status": "skipped_idempotent",
            "polys_before": p_before,
            "polys_after": p_before,
        }
    if mesh.shape_keys is not None or p_before < 20:
        return {
            "target": mesh_name,
            "status": "skipped_ineligible",
            "polys_before": p_before,
            "polys_after": p_before,
        }

    target = max(12, int(target_polys))
    ratio = max(0.01, min(0.95, target / float(p_before)))

    if skip_uv_first:
        best_mesh = _run_single_decimate(bpy, mesh, ratio, {"MATERIAL"}, tmp_sc=tmp_sc)
        best_p = len(best_mesh.polygons)
        used_mode = "MATERIAL"
        if best_p > int(target * 1.15) and best_p >= 12:
            ratio2 = max(0.008, min(0.95, ratio * (target / float(best_p)) * 0.96))
            cand2 = _run_single_decimate(bpy, mesh, ratio2, {"MATERIAL"}, tmp_sc=tmp_sc)
            c2_p = len(cand2.polygons)
            if 4 <= c2_p < best_p:
                bpy.data.meshes.remove(best_mesh)
                best_mesh, best_p = cand2, c2_p
            else:
                bpy.data.meshes.remove(cand2)
    else:
        best_mesh = _run_single_decimate(bpy, mesh, ratio, {"UV", "MATERIAL"}, tmp_sc=tmp_sc)
        best_p = len(best_mesh.polygons)
        used_mode = "UV+MATERIAL"

        # Paso 2 con delimit UV+MATERIAL si quedó muy por encima del presupuesto
        if best_p > int(target * 1.12) and best_p >= 12:
            ratio2 = max(0.008, min(0.95, ratio * (target / float(best_p)) * 0.96))
            cand2 = _run_single_decimate(bpy, mesh, ratio2, {"UV", "MATERIAL"}, tmp_sc=tmp_sc)
            c2_p = len(cand2.polygons)
            if 4 <= c2_p < best_p:
                bpy.data.meshes.remove(best_mesh)
                best_mesh, best_p = cand2, c2_p
            else:
                bpy.data.meshes.remove(cand2)

        # Si las islas UV impiden bajar al presupuesto objetivo y se permite delimit MATERIAL:
        if best_p > int(target * 1.15) and allow_fallback_mat_only:
            ratio_m = max(0.008, min(0.95, target / float(p_before)))
            cand_m = _run_single_decimate(bpy, mesh, ratio_m, {"MATERIAL"}, tmp_sc=tmp_sc)
            cm_p = len(cand_m.polygons)
            if cm_p > int(target * 1.12) and cm_p >= 12:
                ratio_m2 = max(0.008, min(0.95, ratio_m * (target / float(cm_p)) * 0.96))
                cand_m2 = _run_single_decimate(bpy, mesh, ratio_m2, {"MATERIAL"}, tmp_sc=tmp_sc)
                cm2_p = len(cand_m2.polygons)
                if 4 <= cm2_p < cm_p:
                    bpy.data.meshes.remove(cand_m)
                    cand_m, cm_p = cand_m2, cm2_p
                else:
                    bpy.data.meshes.remove(cand_m2)
            if 4 <= cm_p < best_p:
                bpy.data.meshes.remove(best_mesh)
                best_mesh, best_p = cand_m, cm_p
                used_mode = "MATERIAL"
            else:
                bpy.data.meshes.remove(cand_m)

    if best_p < 4 or best_p >= p_before:
        bpy.data.meshes.remove(best_mesh)
        mesh["iuac_opt_v2_done"] = True
        return {
            "target": mesh_name,
            "status": "kept_unchanged",
            "polys_before": p_before,
            "polys_after": p_before,
        }

    swapped = _swap_mesh_preserving_object_slots(bpy, mesh, best_mesh)
    best_mesh["iuac_opt_v2_done"] = True
    return {
        "target": mesh_name,
        "status": "decimated",
        "mode": used_mode,
        "polys_before": p_before,
        "polys_after": best_p,
        "users_swapped": swapped,
    }


def _consolidate_collection(
    bpy: Any,
    col_name: str,
    consolidated_obj_name: str,
    target_polys: int,
    *,
    allow_fallback_mat_only: bool = True,
    post_join_weld_dist: float = 0.0,
    planar_dissolve_deg: float = 0.0,
    tmp_sc: Any = None,
) -> dict[str, Any]:
    col = bpy.data.collections.get(col_name)
    if col is None:
        return {"collection": col_name, "status": "missing"}

    polys_before = _collection_total_polys(col)
    neg_before = sum(1 for o in col.all_objects if any(s < 0 for s in o.scale))
    objs_before = len(list(col.all_objects))

    if col.get("iuac_opt_v2_done") or (
        objs_before <= 4 and polys_before <= int(target_polys * 1.05) and neg_before == 0
    ):
        return {
            "collection": col_name,
            "status": "skipped_idempotent",
            "objs_before": objs_before,
            "objs_after": objs_before,
            "polys_before": polys_before,
            "polys_after": polys_before,
            "neg_scale_before": neg_before,
            "neg_scale_after": neg_before,
        }

    bbox_before = _collection_world_bbox(col)

    sc = tmp_sc or bpy.context.scene
    temp_linked = False
    if col.name not in sc.collection.children:
        sc.collection.children.link(col)
        temp_linked = True

    old_objs = list(col.all_objects)
    for o in old_objs:
        if not o.hide_render:
            o.hide_viewport = False
        # Evitar explosión de RAM al evaluar Subsurf dentro de plantillas de autos/props
        for mod in o.modifiers:
            if mod.type == "SUBSURF":
                mod.levels = 0
                mod.render_levels = 0

    sc.view_layers[0].update()
    deps = bpy.context.evaluated_depsgraph_get()

    baked_objs: list[Any] = []
    created_mesh_names: set[str] = set()
    parts_baked = 0

    for idx, o in enumerate(old_objs):
        if o.hide_render or o.type not in ("MESH", "CURVE"):
            continue
        try:
            ev = o.evaluated_get(deps)
            eval_me = bpy.data.meshes.new_from_object(
                ev, preserve_all_data_layers=True, depsgraph=deps
            )
        except Exception:
            continue
        if eval_me is None or len(eval_me.polygons) == 0:
            if eval_me is not None:
                bpy.data.meshes.remove(eval_me)
            continue

        # Copiar slots Link='OBJECT' directamente a la malla evaluada antes del join()
        while len(eval_me.materials) < len(o.material_slots):
            eval_me.materials.append(None)
        for si, sl in enumerate(o.material_slots):
            if sl.link == "OBJECT" and sl.material is not None:
                eval_me.materials[si] = sl.material

        # Normalizar nombre de capa UV activa a "UVMap" para evitar múltiples capas tras join()
        if len(eval_me.uv_layers) == 1:
            if eval_me.uv_layers[0].name != "UVMap":
                eval_me.uv_layers[0].name = "UVMap"
        elif len(eval_me.uv_layers) > 1 and "UVMap" not in eval_me.uv_layers:
            if eval_me.uv_layers.active is not None:
                eval_me.uv_layers.active.name = "UVMap"

        mw = o.matrix_world.copy()
        eval_me.transform(mw)
        if mw.determinant() < 0.0:
            eval_me.flip_normals()

        created_mesh_names.add(eval_me.name)
        bo = bpy.data.objects.new(f"_bk_{idx:04d}", eval_me)
        sc.collection.objects.link(bo)
        baked_objs.append(bo)
        parts_baked += 1

    if not baked_objs:
        if temp_linked and col.name in sc.collection.children:
            sc.collection.children.unlink(col)
        return {
            "collection": col_name,
            "status": "empty_no_geometry",
            "objs_before": objs_before,
            "polys_before": polys_before,
        }

    total_baked_polys = sum(len(bo.data.polygons) for bo in baked_objs)

    # Pre-decimar partes pesadas (>200 polis) en C antes de join() con piso seguro >=0.12
    if total_baked_polys > int(target_polys * 1.4):
        part_ratio = max(0.12, min(0.85, (target_polys * 1.15) / float(total_baked_polys)))
        for bo in baked_objs:
            cur_p = len(bo.data.polygons)
            if cur_p > 200:
                old_me = bo.data
                dec_me = _run_single_decimate(bpy, old_me, part_ratio, {"MATERIAL"}, tmp_sc=sc)
                if 4 <= len(dec_me.polygons) < cur_p:
                    created_mesh_names.add(dec_me.name)
                    bo.data = dec_me
                    if old_me.users == 0:
                        bpy.data.meshes.remove(old_me)
                else:
                    bpy.data.meshes.remove(dec_me)

    sc.view_layers[0].update()
    if len(baked_objs) > 1:
        with bpy.context.temp_override(
            scene=sc,
            view_layer=sc.view_layers[0],
            active_object=baked_objs[0],
            selected_objects=baked_objs,
            selected_editable_objects=baked_objs,
        ):
            bpy.ops.object.join()

    new_obj = baked_objs[0]
    if new_obj.name in sc.collection.objects:
        sc.collection.objects.unlink(new_obj)

    to_rm = [o for o in old_objs if o != new_obj]
    if to_rm:
        bpy.data.batch_remove(ids=to_rm)

    new_obj.name = consolidated_obj_name
    col.objects.link(new_obj)
    new_obj.data.name = consolidated_obj_name + "_Mesh"
    new_obj.data.use_auto_smooth = True
    new_obj.data.auto_smooth_angle = math.radians(35.0)

    # Limpiar mallas temporales sin usuarios producidas durante join()
    cleanup_meshes = []
    for mn in created_mesh_names:
        mm = bpy.data.meshes.get(mn)
        if mm is not None and mm != new_obj.data and mm.users == 0:
            cleanup_meshes.append(mm)
    if cleanup_meshes:
        bpy.data.batch_remove(ids=cleanup_meshes)

    if post_join_weld_dist > 0.0 and len(new_obj.data.vertices) > 0:
        import bmesh  # type: ignore

        bm = bmesh.new()
        bm.from_mesh(new_obj.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=float(post_join_weld_dist))
        bm.normal_update()
        bm.to_mesh(new_obj.data)
        bm.free()
        new_obj.data.update()

    if planar_dissolve_deg > 0.0 and len(new_obj.data.polygons) > target_polys:
        pre_bb = _mesh_local_bbox_fast(new_obj.data)
        diss_me = _eval_decimate_candidate(
            bpy,
            new_obj.data,
            sc,
            decimate_type="DISSOLVE",
            angle_limit_rad=math.radians(float(planar_dissolve_deg)),
            delimit={"MATERIAL"},
        )
        if (
            4 <= len(diss_me.polygons) < len(new_obj.data.polygons)
            and _mesh_bbox_expansion_m(pre_bb, _mesh_local_bbox_fast(diss_me)) <= 0.015
        ):
            _swap_mesh_preserving_object_slots(bpy, new_obj.data, diss_me)
        else:
            bpy.data.meshes.remove(diss_me)

    sc.view_layers[0].update()
    bbox_after_merge = _collection_world_bbox(col)
    polys_merged = len(new_obj.data.polygons)
    me_out_name = new_obj.data.name

    # Decimar malla consolidada final si supera target_polys
    if polys_merged > int(target_polys * 1.05):
        dec_res = _decimate_mesh_to_target(
            bpy,
            me_out_name,
            target_polys,
            allow_fallback_mat_only=allow_fallback_mat_only,
            force=True,
            tmp_sc=sc,
            skip_uv_first=True,
        )
    else:
        dec_res = {
            "polys_before": polys_merged,
            "polys_after": polys_merged,
            "mode": "PRE_DECIMATE_JOIN",
        }

    # Si las costuras de material impiden alcanzar target_polys, aplicar colapso sin delimit
    cur_me = bpy.data.meshes.get(me_out_name)
    if cur_me is not None and len(cur_me.polygons) > int(target_polys * 1.15):
        p_mid = len(cur_me.polygons)
        r_free = max(0.01, min(0.95, target_polys / float(p_mid)))
        free_me = _run_single_decimate(bpy, cur_me, r_free, set(), tmp_sc=sc)
        if 4 <= len(free_me.polygons) < p_mid:
            _swap_mesh_preserving_object_slots(bpy, cur_me, free_me)
            free_me["iuac_opt_v2_done"] = True
            dec_res["polys_after"] = len(free_me.polygons)
            dec_res["mode"] = f"{dec_res.get('mode', 'MATERIAL')}+FREE_FALLBACK"
        else:
            bpy.data.meshes.remove(free_me)

    # Segundo pase weld+collapse si aún excede target con tolerancia
    cur_me = bpy.data.meshes.get(me_out_name)
    if post_join_weld_dist > 0.0 and cur_me is not None and len(cur_me.polygons) > max(target_polys + 1_200, int(target_polys * 1.12)):
        import bmesh  # type: ignore

        bm2 = bmesh.new()
        bm2.from_mesh(cur_me)
        bmesh.ops.remove_doubles(bm2, verts=bm2.verts, dist=max(float(post_join_weld_dist) * 2.5, 0.005))
        bm2.normal_update()
        bm2.to_mesh(cur_me)
        bm2.free()
        cur_me.update()
        p_w2 = len(cur_me.polygons)
        if p_w2 > int(target_polys * 1.05):
            r2 = max(0.01, min(0.95, target_polys / float(p_w2)))
            w2_me = _run_single_decimate(bpy, cur_me, r2, set(), tmp_sc=sc)
            if 4 <= len(w2_me.polygons) < p_w2:
                _swap_mesh_preserving_object_slots(bpy, cur_me, w2_me)
                cur_me = w2_me
        cur_me["iuac_opt_v2_done"] = True
        dec_res["polys_after"] = len(cur_me.polygons)
        dec_res["mode"] = f"{dec_res.get('mode', 'FREE')}+WELD2"

    sc.view_layers[0].update()
    bbox_after_dec = _collection_world_bbox(col)

    if temp_linked and col.name in sc.collection.children:
        sc.collection.children.unlink(col)

    col["iuac_opt_v2_done"] = True
    new_obj["iuac_opt_v2_done"] = True
    if new_obj.data is not None:
        new_obj.data["iuac_opt_v2_done"] = True

    bbox_delta = None
    if bbox_before and bbox_after_dec:
        bbox_delta = round(max(abs(a - b) for a, b in zip(bbox_before, bbox_after_dec)), 4)

    return {
        "collection": col_name,
        "status": "consolidated_and_decimated",
        "parts_baked": parts_baked,
        "objs_before": objs_before,
        "objs_after": len(list(col.all_objects)),
        "polys_before": polys_before,
        "polys_baked_raw": total_baked_polys,
        "polys_merged": dec_res.get("polys_before", polys_merged),
        "polys_after": dec_res.get("polys_after", len(new_obj.data.polygons) if new_obj.data else 0),
        "neg_scale_before": neg_before,
        "neg_scale_after": 0,
        "bbox_before": bbox_before,
        "bbox_after_merge": bbox_after_merge,
        "bbox_after": bbox_after_dec,
        "bbox_max_delta_m": bbox_delta,
        "decimate_mode": dec_res.get("mode", "NONE"),
    }


def _optimize_sedan_plata(
    bpy: Any,
    tmp_sc: Any = None,
) -> dict[str, Any]:
    """Optimización especializada para `_Tpl_sedan_plata` preservando silueta exterior limpia."""
    import bmesh  # type: ignore

    col_name = "_Tpl_sedan_plata"
    col = bpy.data.collections.get(col_name)
    if col is None:
        return {"collection": col_name, "status": "missing"}

    polys_before = _collection_total_polys(col)
    neg_before = sum(1 for o in col.all_objects if any(s < 0.0 for s in o.scale))
    objs_before = len(list(col.all_objects))

    if col.get("iuac_opt_v2_done") or (
        objs_before <= 4 and polys_before <= 28_000 and neg_before == 0
    ):
        return {
            "collection": col_name,
            "status": "skipped_idempotent",
            "objs_before": objs_before,
            "objs_after": objs_before,
            "polys_before": polys_before,
            "polys_after": polys_before,
            "neg_scale_before": neg_before,
            "neg_scale_after": neg_before,
        }

    bbox_before = _collection_world_bbox(col)
    sc = tmp_sc or bpy.context.scene
    temp_linked = False
    if col.name not in sc.collection.children:
        sc.collection.children.link(col)
        temp_linked = True

    def _primary_mat(o: Any) -> str:
        for sl in o.material_slots:
            if sl.material is not None:
                return sl.material.name
        if o.data is not None:
            for m in o.data.materials:
                if m is not None:
                    return m.name
        return ""

    def _all_mats_lower(o: Any) -> set[str]:
        out = set()
        for sl in o.material_slots:
            if sl.material is not None:
                out.add(sl.material.name.lower())
        if o.data is not None:
            for m in o.data.materials:
                if m is not None:
                    out.add(m.name.lower())
        return out

    old_objs = list(col.all_objects)
    discarded_fasteners = 0
    group_a_objs: list[Any] = []
    group_b_objs: list[Any] = []

    for o in old_objs:
        if o.hide_render or o.type not in ("MESH", "CURVE"):
            continue
        nl = o.name.lower()
        pm = _primary_mat(o).lower()

        if (
            "sedan_plata_nut" in nl
            or nl == "sedan_plata_bolt"
            or "sedan_plata_bolt." in nl
            or "sedan_plata_line fluid link" in nl
            or "sedan_plata_welds" in nl
            or "sedan_plata_bottom valve" in nl
            or ("sedan_plata_brake disc hub" in nl and pm == "bronze")
        ):
            discarded_fasteners += 1
            continue

        o.hide_viewport = False
        is_interior_or_brake = (
            "low poly top" in nl
            or "generic car seat" in nl
            or "seat bottom" in nl
            or "brake disc" in nl
            or "brake pads" in nl
            or "caliper" in nl
            or nl.startswith("sedan_plata_metal")
            or pm in ("top seat material", "vinyl piping", "burlington leather", "calipers", "metal.004", "metal.005", "metal.006", "bronze")
            or pm.startswith("1 car paint.000")
            or pm.startswith("1 car paint.011")
        )
        if is_interior_or_brake:
            for mod in o.modifiers:
                if mod.type == "SUBSURF":
                    mod.levels = 0
                    mod.render_levels = 0
            group_b_objs.append(o)
        else:
            for mod in o.modifiers:
                if mod.type == "SUBSURF":
                    tgt_lv = min(int(mod.render_levels), 1)
                    mod.levels = tgt_lv
                    mod.render_levels = tgt_lv
            group_a_objs.append(o)

    sc.view_layers[0].update()
    deps = bpy.context.evaluated_depsgraph_get()
    created_mesh_names: set[str] = set()

    def _bake_one(o: Any, tag: str, idx: int) -> Any | None:
        try:
            ev = o.evaluated_get(deps)
            eval_me = bpy.data.meshes.new_from_object(
                ev, preserve_all_data_layers=True, depsgraph=deps
            )
        except Exception:
            return None
        if eval_me is None or len(eval_me.polygons) == 0:
            if eval_me is not None:
                bpy.data.meshes.remove(eval_me)
            return None

        while len(eval_me.materials) < len(o.material_slots):
            eval_me.materials.append(None)
        for si, sl in enumerate(o.material_slots):
            if sl.link == "OBJECT" and sl.material is not None:
                eval_me.materials[si] = sl.material

        if len(eval_me.uv_layers) == 1:
            if eval_me.uv_layers[0].name != "UVMap":
                eval_me.uv_layers[0].name = "UVMap"
        elif len(eval_me.uv_layers) > 1 and "UVMap" not in eval_me.uv_layers:
            if eval_me.uv_layers.active is not None:
                eval_me.uv_layers.active.name = "UVMap"

        created_mesh_names.add(eval_me.name)
        bo = bpy.data.objects.new(f"_sp_{tag}_{idx:04d}", eval_me)
        sc.collection.objects.link(bo)

        if getattr(eval_me, "has_custom_normals", False):
            sc.view_layers[0].update()
            try:
                with bpy.context.temp_override(
                    scene=sc,
                    view_layer=sc.view_layers[0],
                    active_object=bo,
                    object=bo,
                    selected_objects=[bo],
                ):
                    bpy.ops.mesh.customdata_custom_splitnormals_clear()
            except Exception:
                pass

        mw = o.matrix_world.copy()
        eval_me.transform(mw)
        if mw.determinant() < 0.0:
            eval_me.flip_normals()
        return bo

    def _weld_local(me: Any, dist: float) -> None:
        if dist <= 0.0 or len(me.vertices) == 0:
            return
        bm_w = bmesh.new()
        bm_w.from_mesh(me)
        bmesh.ops.remove_doubles(bm_w, verts=bm_w.verts, dist=float(dist))
        bm_w.normal_update()
        bm_w.to_mesh(me)
        bm_w.free()
        me.update()

    ext_baked: list[Any] = []
    ext_raw_polys = 0
    for idx, o in enumerate(group_a_objs):
        bo = _bake_one(o, "ext", idx)
        if bo is None:
            continue
        cur_p = len(bo.data.polygons)
        ext_raw_polys += cur_p
        nl = o.name.lower()
        mats_l = _all_mats_lower(o)
        pm = _primary_mat(o).lower()

        is_body_or_glass = (
            pm.startswith(("car paint.001", "car paint.002", "glass.002"))
            and "diffuser" not in nl
            and "lip" not in nl
            and "grille" not in nl
        )
        part_target: int | None = None
        weld_d = 0.0
        allow_free = False
        if is_body_or_glass:
            if cur_p > 250:
                part_target = max(180, int(round(cur_p * 0.25)))
        else:
            if "pilotsport" in nl or "sidewall-8k_material" in mats_l:
                part_target = 800
                weld_d = 0.0005
            elif "honeycomb mesh front" in nl:
                part_target = 500
                weld_d = 0.008
                allow_free = True
            elif ("sedan_plata_rim" in nl or "rim paint" in mats_l) and cur_p > 350:
                part_target = 450
                weld_d = 0.0015
            elif "windshield wiper" in nl and cur_p > 200:
                part_target = 220
                weld_d = 0.001
            elif cur_p > 250:
                part_target = max(120, int(round(cur_p * 0.18)))
                weld_d = 0.001

        if weld_d > 0.0:
            _weld_local(bo.data, weld_d)
            cur_p = len(bo.data.polygons)

        if part_target is not None and cur_p > int(part_target * 1.08):
            old_me = bo.data
            ratio = max(0.02, min(0.95, part_target / float(cur_p)))
            dec_me = _run_single_decimate(bpy, old_me, ratio, {"MATERIAL"}, tmp_sc=sc)
            if len(dec_me.polygons) > int(part_target * 1.35) and len(dec_me.polygons) >= 40:
                r2 = max(0.02, min(0.95, ratio * (part_target / float(len(dec_me.polygons))) * 0.92))
                del_set = set() if allow_free else {"MATERIAL"}
                cand2 = _run_single_decimate(bpy, old_me, r2, del_set, tmp_sc=sc)
                if 4 <= len(cand2.polygons) < len(dec_me.polygons):
                    bpy.data.meshes.remove(dec_me)
                    dec_me = cand2
                else:
                    bpy.data.meshes.remove(cand2)
            if 4 <= len(dec_me.polygons) < cur_p:
                created_mesh_names.add(dec_me.name)
                bo.data = dec_me
                if old_me.users == 0:
                    bpy.data.meshes.remove(old_me)
            else:
                bpy.data.meshes.remove(dec_me)

        ext_baked.append(bo)

    int_baked: list[Any] = []
    int_raw_polys = 0
    for idx, o in enumerate(group_b_objs):
        bo = _bake_one(o, "int", idx)
        if bo is None:
            continue
        cur_p = len(bo.data.polygons)
        int_raw_polys += cur_p
        if cur_p > 250:
            old_me = bo.data
            ratio = max(0.03, min(0.85, 2_000.0 / max(10_000.0, float(cur_p * 8))))
            dec_me = _run_single_decimate(bpy, old_me, ratio, {"MATERIAL"}, tmp_sc=sc)
            if 4 <= len(dec_me.polygons) < cur_p:
                created_mesh_names.add(dec_me.name)
                bo.data = dec_me
                if old_me.users == 0:
                    bpy.data.meshes.remove(old_me)
            else:
                bpy.data.meshes.remove(dec_me)
        int_baked.append(bo)

    def _join_list(objs_list: list[Any], obj_name: str, mesh_name: str) -> Any | None:
        if not objs_list:
            return None
        sc.view_layers[0].update()
        if len(objs_list) > 1:
            with bpy.context.temp_override(
                scene=sc,
                view_layer=sc.view_layers[0],
                active_object=objs_list[0],
                selected_objects=objs_list,
                selected_editable_objects=objs_list,
            ):
                bpy.ops.object.join()
        res_obj = objs_list[0]
        if res_obj.name in sc.collection.objects:
            sc.collection.objects.unlink(res_obj)
        res_obj.name = obj_name
        col.objects.link(res_obj)
        res_obj.data.name = mesh_name
        res_obj.data.use_auto_smooth = True
        res_obj.data.auto_smooth_angle = math.radians(35.0)
        return res_obj

    ext_obj = _join_list(ext_baked, "Sedan_Plata_Exterior", "Sedan_Plata_Exterior_Mesh")
    int_obj = _join_list(int_baked, "Sedan_Plata_Interior_Brakes", "Sedan_Plata_Interior_Brakes_Mesh")

    # Ajuste fino suave sin FREE_FALLBACK si ext_obj excediera 23,500 polis
    if ext_obj is not None and len(ext_obj.data.polygons) > 23_500:
        cur_p = len(ext_obj.data.polygons)
        safe_r = max(0.75, min(0.95, 22_000.0 / float(cur_p)))
        me_trim = _run_single_decimate(bpy, ext_obj.data, safe_r, {"MATERIAL"}, tmp_sc=sc)
        if 4 <= len(me_trim.polygons) < cur_p:
            _swap_mesh_preserving_object_slots(bpy, ext_obj.data, me_trim)
            ext_obj.data.name = "Sedan_Plata_Exterior_Mesh"
            ext_obj.data.use_auto_smooth = True
            ext_obj.data.auto_smooth_angle = math.radians(35.0)
        else:
            bpy.data.meshes.remove(me_trim)

    # Soldar + decimar interior/frenos hacia ~2,200 polis
    if int_obj is not None and len(int_obj.data.vertices) > 0:
        bm_i = bmesh.new()
        bm_i.from_mesh(int_obj.data)
        bmesh.ops.remove_doubles(bm_i, verts=bm_i.verts, dist=0.006)
        bm_i.normal_update()
        bm_i.to_mesh(int_obj.data)
        bm_i.free()
        int_obj.data.update()
        if len(int_obj.data.polygons) > 2_500:
            _decimate_mesh_to_target(
                bpy,
                int_obj.data.name,
                2_200,
                allow_fallback_mat_only=True,
                force=True,
                tmp_sc=sc,
                skip_uv_first=True,
            )
        if len(int_obj.data.polygons) > 2_500:
            cur_ip = len(int_obj.data.polygons)
            ri_free = max(0.02, min(0.95, 2_000.0 / float(cur_ip)))
            free_int = _run_single_decimate(bpy, int_obj.data, ri_free, set(), tmp_sc=sc)
            if 4 <= len(free_int.polygons) < cur_ip:
                _swap_mesh_preserving_object_slots(bpy, int_obj.data, free_int)
                int_obj.data.name = "Sedan_Plata_Interior_Brakes_Mesh"
                int_obj.data.use_auto_smooth = True
                int_obj.data.auto_smooth_angle = math.radians(35.0)
            else:
                bpy.data.meshes.remove(free_int)

    keep_objs = {x for x in (ext_obj, int_obj) if x is not None}
    to_rm = [o for o in old_objs if o not in keep_objs]
    if to_rm:
        bpy.data.batch_remove(ids=to_rm)

    keep_meshes = {x.data for x in keep_objs if x.data is not None}
    cleanup_meshes = []
    for mn in created_mesh_names:
        mm = bpy.data.meshes.get(mn)
        if mm is not None and mm not in keep_meshes and mm.users == 0:
            cleanup_meshes.append(mm)
    if cleanup_meshes:
        bpy.data.batch_remove(ids=cleanup_meshes)

    sc.view_layers[0].update()
    bbox_after = _collection_world_bbox(col)
    if temp_linked and col.name in sc.collection.children:
        sc.collection.children.unlink(col)

    col["iuac_opt_v2_done"] = True
    for x in keep_objs:
        x["iuac_opt_v2_done"] = True
        if x.data is not None:
            x.data["iuac_opt_v2_done"] = True

    ext_polys = len(ext_obj.data.polygons) if ext_obj and ext_obj.data else 0
    int_polys = len(int_obj.data.polygons) if int_obj and int_obj.data else 0
    bbox_delta = None
    if bbox_before and bbox_after:
        bbox_delta = round(max(abs(a - b) for a, b in zip(bbox_before, bbox_after)), 4)

    return {
        "collection": col_name,
        "status": "optimized_exterior_preserved",
        "discarded_fasteners": discarded_fasteners,
        "objs_before": objs_before,
        "objs_after": len(list(col.all_objects)),
        "polys_before": polys_before,
        "ext_baked_raw": ext_raw_polys,
        "int_baked_raw": int_raw_polys,
        "ext_polys": ext_polys,
        "int_polys": int_polys,
        "polys_after": ext_polys + int_polys,
        "neg_scale_before": neg_before,
        "neg_scale_after": 0,
        "bbox_before": bbox_before,
        "bbox_after": bbox_after,
        "bbox_max_delta_m": bbox_delta,
    }


def _extract_ficus_submesh(bpy: Any, src_mesh: Any, stem_slots: set[int], *, want_stem: bool, tag: str) -> Any:
    import bmesh  # type: ignore

    bm = bmesh.new()
    bm.from_mesh(src_mesh)
    del_faces = [
        f for f in bm.faces if ((f.material_index in stem_slots) != want_stem)
    ]
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    iso_verts = [v for v in bm.verts if not v.link_faces]
    if iso_verts:
        bmesh.ops.delete(bm, geom=iso_verts, context="VERTS")
    bm.normal_update()

    sub = bpy.data.meshes.new(f"_{src_mesh.name}_{tag}")
    for m in src_mesh.materials:
        sub.materials.append(m)
    bm.to_mesh(sub)
    bm.free()
    sub.use_auto_smooth = getattr(src_mesh, "use_auto_smooth", False)
    sub.auto_smooth_angle = getattr(src_mesh, "auto_smooth_angle", math.radians(35.0))
    return sub


def _merge_two_meshes(bpy: Any, mesh_a: Any, mesh_b: Any, name: str, ref_materials: list[Any], tmp_sc: Any = None) -> Any:
    sc = tmp_sc or bpy.context.scene
    objs = []
    for i, me in enumerate((mesh_a, mesh_b)):
        if me is None or len(me.polygons) == 0:
            continue
        if len(me.uv_layers) == 1 and me.uv_layers[0].name != "UVMap":
            me.uv_layers[0].name = "UVMap"
        elif len(me.uv_layers) > 1 and "UVMap" not in me.uv_layers and me.uv_layers.active is not None:
            me.uv_layers.active.name = "UVMap"
        ob = bpy.data.objects.new(f"_fm_{i}", me)
        sc.collection.objects.link(ob)
        objs.append(ob)

    if not objs:
        merged = bpy.data.meshes.new(name)
        for mat in ref_materials:
            merged.materials.append(mat)
        return merged

    if len(objs) == 1:
        merged = objs[0].data.copy()
        merged.name = name
        if objs[0].name in sc.collection.objects:
            sc.collection.objects.unlink(objs[0])
        bpy.data.objects.remove(objs[0])
        return merged

    sc.view_layers[0].update()
    with bpy.context.temp_override(
        scene=sc,
        view_layer=sc.view_layers[0],
        active_object=objs[0],
        selected_objects=objs,
        selected_editable_objects=objs,
    ):
        bpy.ops.object.join()

    joined = objs[0]
    merged = joined.data
    merged.name = name
    if joined.name in sc.collection.objects:
        sc.collection.objects.unlink(joined)
    bpy.data.objects.remove(joined)
    merged.use_auto_smooth = getattr(mesh_a, "use_auto_smooth", False)
    merged.auto_smooth_angle = getattr(mesh_a, "auto_smooth_angle", math.radians(35.0))
    return merged


def _split_decimate_mixed_ficus_mesh(
    bpy: Any, mesh_name: str, target_stem: int, target_leaf: int, tmp_sc: Any = None
) -> None:
    orig_mesh = bpy.data.meshes.get(mesh_name)
    if orig_mesh is None:
        return
    stem_slots = {i for i, m in enumerate(orig_mesh.materials) if m and "STONKA" in m.name}
    stem_sub = _extract_ficus_submesh(bpy, orig_mesh, stem_slots, want_stem=True, tag="stem")
    leaf_sub = _extract_ficus_submesh(bpy, orig_mesh, stem_slots, want_stem=False, tag="leaf")

    stem_sub_name = stem_sub.name
    leaf_sub_name = leaf_sub.name
    if len(stem_sub.polygons) > target_stem and len(stem_sub.polygons) >= 20:
        _decimate_mesh_to_target(
            bpy, stem_sub_name, max(16, target_stem), allow_fallback_mat_only=True, force=True, tmp_sc=tmp_sc, skip_uv_first=True
        )
    if len(leaf_sub.polygons) > target_leaf and len(leaf_sub.polygons) >= 20:
        _decimate_mesh_to_target(
            bpy, leaf_sub_name, max(16, target_leaf), allow_fallback_mat_only=True, force=True, tmp_sc=tmp_sc
        )

    stem_final = bpy.data.meshes.get(stem_sub_name)
    leaf_final = bpy.data.meshes.get(leaf_sub_name)
    orig_mesh = bpy.data.meshes.get(mesh_name)
    if orig_mesh is None or stem_final is None or leaf_final is None:
        for tmp in (stem_final, leaf_final):
            if tmp is not None and tmp.users == 0:
                bpy.data.meshes.remove(tmp)
        return

    ref_mats = list(orig_mesh.materials)
    merged = _merge_two_meshes(bpy, stem_final, leaf_final, f"_{mesh_name}_merged", ref_mats, tmp_sc=tmp_sc)
    _swap_mesh_preserving_object_slots(bpy, orig_mesh, merged)
    merged["iuac_opt_v2_done"] = True

    for tmp in (stem_final, leaf_final):
        if tmp is not None and tmp != merged and tmp.users == 0:
            bpy.data.meshes.remove(tmp)


def _optimize_ficus_collection(bpy: Any, target_total_polys: int = 33_000, *, tmp_sc: Any = None) -> dict[str, Any]:
    """Optimiza Comedor_Tpl_Planta_Ficus: colapsa tallos 20087_STONKA (89% del peso) preservando hojas frondosas."""
    col = bpy.data.collections.get("Comedor_Tpl_Planta_Ficus")
    if col is None:
        return {"collection": "Comedor_Tpl_Planta_Ficus", "status": "missing"}
    polys_before = _collection_total_polys(col)
    if col.get("iuac_opt_v2_done") or polys_before <= int(target_total_polys * 1.06):
        return {
            "collection": "Comedor_Tpl_Planta_Ficus",
            "status": "skipped_idempotent",
            "polys_before": polys_before,
            "polys_after": polys_before,
        }

    sc = tmp_sc or bpy.context.scene
    temp_linked = False
    if col.name not in sc.collection.children:
        sc.collection.children.link(col)
        temp_linked = True

    # Evaluar SUBSURF/DISPLACE activos en Plane.11183 / RecP_Maceta_Tierra dentro de tmp_sc
    sc.view_layers[0].update()
    deps = bpy.context.evaluated_depsgraph_get()
    for o in list(col.all_objects):
        if o.type == "MESH" and o.data and len(o.modifiers) > 0:
            try:
                ev = o.evaluated_get(deps)
                baked = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=deps)
                old_m = o.data
                o.modifiers.clear()
                if old_m.users > 1:
                    obj_slots = [
                        (idx, slot.link, slot.material)
                        for idx, slot in enumerate(o.material_slots)
                        if slot.link == "OBJECT"
                    ]
                    o.data = baked
                    for idx, link_mode, mat in obj_slots:
                        if idx < len(o.material_slots):
                            o.material_slots[idx].link = link_mode
                            o.material_slots[idx].material = mat
                else:
                    _swap_mesh_preserving_object_slots(bpy, old_m, baked)
            except Exception:
                pass

    if temp_linked and col.name in sc.collection.children:
        sc.collection.children.unlink(col)

    # Clasificar caras por material en cada malla única ponderando multiplicidad de instancias internas
    mesh_mult: Counter[str] = Counter()
    for o in col.all_objects:
        if o.type == "MESH" and o.data is not None and not o.hide_render:
            mesh_mult[o.data.name] += 1

    mesh_info: list[tuple[str, int, int, int, bool, int]] = []  # (name, n_stem, n_leaf, n_pot, is_pot, mult)
    seen: set[str] = set()
    total_stem_faces = 0
    total_leaf_faces = 0
    total_pot_faces = 0

    for o in col.all_objects:
        if o.type != "MESH" or o.data is None or o.hide_render:
            continue
        m = o.data
        if m.name in seen:
            continue
        seen.add(m.name)
        mult = max(1, mesh_mult[m.name])
        stem_slots = {i for i, mat in enumerate(m.materials) if mat and "STONKA" in mat.name}
        pot_slots = {i for i, mat in enumerate(m.materials) if mat and "Maceta" in mat.name}
        n_stem = sum(1 for p in m.polygons if p.material_index in stem_slots)
        n_pot_slot = sum(1 for p in m.polygons if p.material_index in pot_slots)
        is_pot = (n_stem == 0) and (n_pot_slot > 0 or "Tierra" in o.name or "Maceta" in o.name)
        if is_pot:
            n_pot = len(m.polygons)
            n_leaf = 0
            total_pot_faces += n_pot * mult
        else:
            n_pot = 0
            n_leaf = max(0, len(m.polygons) - n_stem)
            total_stem_faces += n_stem * mult
            total_leaf_faces += n_leaf * mult
        mesh_info.append((m.name, n_stem, n_leaf, n_pot, is_pot, mult))

    stem_budget = 11_000
    leaf_budget = 19_000
    pot_budget = 2_200

    for mname, n_stem, n_leaf, n_pot, is_pot, mult in mesh_info:
        if is_pot:
            if total_pot_faces > pot_budget and n_pot >= 40:
                t_pot = max(24, int(round(pot_budget * (n_pot / float(total_pot_faces)))))
                _decimate_mesh_to_target(bpy, mname, t_pot, allow_fallback_mat_only=True, force=True, tmp_sc=tmp_sc)
        elif n_stem > 0 and n_leaf > 0:
            t_stem = max(12, int(round(stem_budget * (n_stem / float(max(1, total_stem_faces))))))
            t_leaf = max(12, int(round(leaf_budget * (n_leaf / float(max(1, total_leaf_faces))))))
            _split_decimate_mixed_ficus_mesh(bpy, mname, t_stem, t_leaf, tmp_sc=tmp_sc)
        elif n_stem > 0:
            if total_stem_faces > stem_budget and n_stem >= 30:
                t_stem = max(12, int(round(stem_budget * (n_stem / float(total_stem_faces)))))
                _decimate_mesh_to_target(bpy, mname, t_stem, allow_fallback_mat_only=True, force=True, tmp_sc=tmp_sc, skip_uv_first=True)
        elif n_leaf > 0:
            if total_leaf_faces > leaf_budget and n_leaf >= 30:
                t_leaf = max(12, int(round(leaf_budget * (n_leaf / float(total_leaf_faces)))))
                _decimate_mesh_to_target(bpy, mname, t_leaf, allow_fallback_mat_only=True, force=True, tmp_sc=tmp_sc)

    polys_after = _collection_total_polys(col)
    mesh_names = [x[0] for x in mesh_info]
    # Ajuste fino si la suma supera 34,800 (resolviendo siempre por nombre fresco y ordenando por impacto efectivo)
    for _pass in range(2):
        if polys_after <= 34_800:
            break
        ranked = []
        for mn in mesh_names:
            mm = bpy.data.meshes.get(mn)
            if mm is not None and len(mm.polygons) > 120:
                ranked.append((len(mm.polygons) * max(1, mesh_mult[mn]), len(mm.polygons), mn))
        ranked.sort(key=lambda x: -x[0])
        for _, cur_p, mn in ranked:
            if polys_after <= 34_000:
                break
            mm = bpy.data.meshes.get(mn)
            if mm is None:
                continue
            cur_p = len(mm.polygons)
            if cur_p > 120:
                _decimate_mesh_to_target(bpy, mn, max(24, int(cur_p * 0.70)), allow_fallback_mat_only=True, force=True, tmp_sc=tmp_sc)
                polys_after = _collection_total_polys(col)

    for mn in mesh_names:
        mm = bpy.data.meshes.get(mn)
        if mm is not None:
            mm["iuac_opt_v2_done"] = True
    col["iuac_opt_v2_done"] = True
    return {
        "collection": "Comedor_Tpl_Planta_Ficus",
        "status": "optimized",
        "polys_before": polys_before,
        "polys_after": _collection_total_polys(col),
        "breakdown_before": {"stems": total_stem_faces, "leaves": total_leaf_faces, "pot": total_pot_faces},
    }


def _optimize_collection_to_budget(
    bpy: Any,
    col_name: str,
    target_total_polys: int,
    *,
    min_per_mesh: int = 80,
    tmp_sc: Any = None,
) -> dict[str, Any]:
    col = bpy.data.collections.get(col_name)
    if col is None:
        return {"collection": col_name, "status": "missing"}
    polys_before = _collection_total_polys(col)
    if col.get("iuac_opt_v2_done") or polys_before <= int(target_total_polys * 1.05):
        return {
            "collection": col_name,
            "status": "skipped_idempotent",
            "polys_before": polys_before,
            "polys_after": polys_before,
        }

    mesh_mult: Counter[str] = Counter()
    mesh_names: list[str] = []
    seen: set[str] = set()
    for o in col.all_objects:
        if o.type == "MESH" and o.data is not None and not o.hide_render:
            mesh_mult[o.data.name] += 1
            if o.data.name not in seen:
                seen.add(o.data.name)
                mesh_names.append(o.data.name)

    mesh_polys = []
    pre_locked_names: set[str] = set()
    for mn in mesh_names:
        mm = bpy.data.meshes.get(mn)
        if mm is not None:
            if mm.get("iuac_opt_v2_done"):
                pre_locked_names.add(mn)
            mesh_polys.append((mn, len(mm.polygons), max(1, mesh_mult[mn])))

    fixed = sum(
        mp * mult for mn, mp, mult in mesh_polys if mp < min_per_mesh or mn in pre_locked_names
    )
    reducible = sum(
        mp * mult for mn, mp, mult in mesh_polys if mp >= min_per_mesh and mn not in pre_locked_names
    )
    avail = max(min_per_mesh, target_total_polys - fixed)
    if reducible > 0:
        for mn, mp, _mult in mesh_polys:
            if mp < min_per_mesh or mn in pre_locked_names:
                continue
            m_target = max(min_per_mesh, int(round(avail * (mp / float(reducible)))))
            _decimate_mesh_to_target(bpy, mn, m_target, allow_fallback_mat_only=True, force=True, tmp_sc=tmp_sc)

    polys_after = _collection_total_polys(col)
    # Trim fino si todavía pasa del target por redondeo o duplicación por instancia
    for _pass in range(2):
        if polys_after <= target_total_polys:
            break
        factor = (target_total_polys * 0.94) / max(1.0, float(polys_after))
        cur_pairs = []
        trim_min_src = max(min_per_mesh * 3, 500)
        trim_floor = max(min_per_mesh, 250)
        for mn in mesh_names:
            if mn in pre_locked_names:
                continue
            mm = bpy.data.meshes.get(mn)
            if mm is not None and len(mm.polygons) >= trim_min_src:
                cur_pairs.append((len(mm.polygons) * max(1, mesh_mult[mn]), len(mm.polygons), mn))
        cur_pairs.sort(key=lambda x: -x[0])
        for _, cur_p, mn in cur_pairs:
            _decimate_mesh_to_target(
                bpy,
                mn,
                max(trim_floor, int(cur_p * factor)),
                allow_fallback_mat_only=True,
                force=True,
                tmp_sc=tmp_sc,
            )
        polys_after = _collection_total_polys(col)

    for mn in mesh_names:
        mm = bpy.data.meshes.get(mn)
        if mm is not None:
            mm["iuac_opt_v2_done"] = True
    col["iuac_opt_v2_done"] = True
    return {
        "collection": col_name,
        "status": "optimized",
        "polys_before": polys_before,
        "polys_after": polys_after,
    }


def _normalize_negative_scales(bpy: Any) -> dict[str, Any]:
    import bmesh  # type: ignore
    from mathutils import Matrix  # type: ignore

    targets = [o for o in list(bpy.data.objects) if any(s < 0.0 for s in o.scale)]
    if not targets:
        return {"count_before": 0, "fixed": 0, "max_bbox_delta_m": 0.0, "remaining": 0}

    bpy.context.view_layer.update()
    fixed = 0
    max_delta = 0.0
    details = []

    for o in targets:
        if any(s >= 0.0 for s in o.scale) and not any(s < 0.0 for s in o.scale):
            continue
        if o.type != "MESH" or o.data is None:
            o.scale = (abs(o.scale.x), abs(o.scale.y), abs(o.scale.z))
            fixed += 1
            continue

        # Preservar transformaciones exactas de hijos en mundo
        children_mw = [(ch, ch.matrix_world.copy()) for ch in o.children]
        bb_before = _world_bbox_pts(o)

        if o.data.users > 1:
            o.data = o.data.copy()

        sx, sy, sz = float(o.scale.x), float(o.scale.y), float(o.scale.z)
        sign_mat = Matrix.Diagonal((
            -1.0 if sx < 0.0 else 1.0,
            -1.0 if sy < 0.0 else 1.0,
            -1.0 if sz < 0.0 else 1.0,
            1.0,
        ))
        det = sign_mat.determinant()

        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.transform(bm, matrix=sign_mat, verts=bm.verts)
        if det < 0.0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.normal_update()
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()

        o.scale = (abs(sx), abs(sy), abs(sz))
        bpy.context.view_layer.update()

        for ch, ch_mw in children_mw:
            ch.matrix_world = ch_mw
        bpy.context.view_layer.update()

        bb_after = _world_bbox_pts(o)
        delta = 0.0
        if bb_before and bb_after:
            delta = max(abs(a - b) for a, b in zip(bb_before, bb_after))
            max_delta = max(max_delta, delta)
            if delta >= 1e-3:
                raise RuntimeError(f"Negative scale fix desplazó bbox > 1 mm en {o.name}: delta={delta:.5f}")
        fixed += 1
        details.append({"name": o.name, "delta_m": round(delta, 6)})

    remaining = sum(1 for o in bpy.data.objects if any(s < 0.0 for s in o.scale))
    return {
        "count_before": len(targets),
        "fixed": fixed,
        "max_bbox_delta_m": round(max_delta, 6),
        "remaining": remaining,
        "sample": details[:10],
    }


def _collect_protected_and_referenced_objects(bpy: Any) -> set[str]:
    """Construye lista blanca estricta de objetos que JAMÁS deben purgarse."""
    protected: set[str] = set(PROTECTED_OBJ_EXACT)

    # 1. Objetos en colecciones protegidas o _Tpl_* / *Tpl*
    for col in bpy.data.collections:
        is_prot_col = (
            col.name in PROTECTED_EXACT_COLS
            or col.name.startswith(("_Tpl_", "B1_", "B2_", "B3_", "Realismo_Vialidad_", "Realismo_Vias_", "M2_Sim_"))
            or "_Tpl_" in col.name
            or col.name.startswith("Tpl_")
        )
        if is_prot_col:
            for o in col.all_objects:
                protected.add(o.name)

    # 2. Instancias de colección & objetos referenciados por modificadores / NODES / constraints / DOF / shaders / drivers
    ref_cols: set[Any] = set()
    for o in bpy.data.objects:
        if any(o.name.startswith(pfx) for pfx in PROTECTED_OBJ_PREFIXES):
            protected.add(o.name)
        if o.type == "MESH" and o.data is not None and len(o.data.polygons) == 0 and len(o.data.vertices) > 0:
            protected.add(o.name)
        if o.instance_type == "COLLECTION" and o.instance_collection is not None:
            ref_cols.add(o.instance_collection)
        for mod in o.modifiers:
            if mod.type == "NODES":
                protected.add(o.name)
                if mod.node_group is not None:
                    for _, v in mod.items():
                        if isinstance(v, bpy.types.Collection):
                            ref_cols.add(v)
                        elif isinstance(v, bpy.types.Object):
                            protected.add(v.name)
                    for nd in mod.node_group.nodes:
                        for inp in nd.inputs:
                            dv = getattr(inp, "default_value", None)
                            if isinstance(dv, bpy.types.Collection):
                                ref_cols.add(dv)
                            elif isinstance(dv, bpy.types.Object):
                                protected.add(dv.name)
            for attr in ("object", "target", "start_cap", "end_cap", "offset_object", "mirror_object", "origin"):
                v = getattr(mod, attr, None)
                if isinstance(v, bpy.types.Object):
                    protected.add(v.name)
        for con in o.constraints:
            v = getattr(con, "target", None)
            if isinstance(v, bpy.types.Object):
                protected.add(v.name)
        if o.animation_data and o.animation_data.drivers:
            for drv in o.animation_data.drivers:
                for var in drv.driver.variables:
                    for tgt in var.targets:
                        if isinstance(tgt.id, bpy.types.Object):
                            protected.add(tgt.id.name)

    for c in ref_cols:
        for o in c.all_objects:
            protected.add(o.name)

    for cam in bpy.data.cameras:
        if getattr(cam, "dof", None) and cam.dof.focus_object is not None:
            protected.add(cam.dof.focus_object.name)

    for mat in bpy.data.materials:
        if mat.use_nodes and mat.node_tree:
            for nd in mat.node_tree.nodes:
                ob_ref = getattr(nd, "object", None)
                if isinstance(ob_ref, bpy.types.Object):
                    protected.add(ob_ref.name)

    return protected


def _purge_obsolete_double_hidden(bpy: Any) -> dict[str, Any]:
    sc = bpy.context.scene
    protected = _collect_protected_and_referenced_objects(bpy)

    # Identificar ancestros de cualquier objeto visible (no debe borrarse padre de hijo visible)
    ancestors_of_kept: set[str] = set()
    for o in sc.objects:
        if not (o.hide_viewport and o.hide_render):
            cur = o.parent
            while cur is not None:
                ancestors_of_kept.add(cur.name)
                cur = cur.parent

    candidates = [
        o
        for o in list(sc.objects)
        if o.hide_viewport
        and o.hide_render
        and o.name not in protected
        and o.name not in ancestors_of_kept
    ]

    by_col: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "polys": 0, "sample": []})
    to_remove: list[Any] = []
    purged_total = 0
    purged_polys = 0

    for o in candidates:
        # Doble verificación: ningún hijo visible
        if any(not (ch.hide_viewport and ch.hide_render) for ch in o.children_recursive):
            continue
        op = len(o.data.polygons) if (o.type == "MESH" and o.data is not None) else 0
        cols = [c.name for c in o.users_collection] or ["<Scene Collection>"]
        primary_col = cols[0]
        rec = by_col[primary_col]
        rec["count"] += 1
        rec["polys"] += op
        if len(rec["sample"]) < 8:
            rec["sample"].append(o.name)
        to_remove.append(o)
        purged_total += 1
        purged_polys += op

    if to_remove:
        bpy.data.batch_remove(ids=to_remove)

    return {
        "purged_objects": purged_total,
        "purged_polys": purged_polys,
        "by_collection": dict(sorted(by_col.items(), key=lambda kv: -kv[1]["count"])),
    }


def _cleanup_empty_zero_vertex_meshes(bpy: Any) -> dict[str, Any]:
    """Elimina SOLO mallas con 0 vértices y 0 polígonos (JAMÁS nubes de puntos Geometry Nodes)."""
    removed_objs = []
    removed_meshes = []
    objs_to_rm = []

    strict_prot: set[str] = set(PROTECTED_OBJ_EXACT)
    for fc in FACADE_COLS:
        col = bpy.data.collections.get(fc)
        if col is not None:
            for o in col.all_objects:
                strict_prot.add(o.name)
    for o in bpy.data.objects:
        if any(o.name.startswith(pfx) for pfx in PROTECTED_OBJ_PREFIXES):
            strict_prot.add(o.name)
        for mod in o.modifiers:
            if mod.type == "NODES" and mod.node_group is not None:
                for _, v in mod.items():
                    if isinstance(v, bpy.types.Object):
                        strict_prot.add(v.name)
                for nd in mod.node_group.nodes:
                    for inp in nd.inputs:
                        dv = getattr(inp, "default_value", None)
                        if isinstance(dv, bpy.types.Object):
                            strict_prot.add(dv.name)
            for attr in ("object", "target", "start_cap", "end_cap", "offset_object", "mirror_object", "origin"):
                v = getattr(mod, attr, None)
                if isinstance(v, bpy.types.Object):
                    strict_prot.add(v.name)
        for con in o.constraints:
            v = getattr(con, "target", None)
            if isinstance(v, bpy.types.Object):
                strict_prot.add(v.name)

    for o in list(bpy.data.objects):
        if o.type != "MESH" or o.data is None:
            continue
        if len(o.data.vertices) == 0 and len(o.data.polygons) == 0:
            if (
                o.name in strict_prot
                or o.instance_type == "COLLECTION"
                or len(o.modifiers) > 0
                or len(o.children) > 0
                or len(o.constraints) > 0
            ):
                continue
            removed_objs.append(o.name)
            objs_to_rm.append(o)

    if objs_to_rm:
        bpy.data.batch_remove(ids=objs_to_rm)

    meshes_to_rm = []
    for m in list(bpy.data.meshes):
        if len(m.vertices) == 0 and len(m.polygons) == 0 and m.users == 0:
            removed_meshes.append(m.name)
            meshes_to_rm.append(m)

    if meshes_to_rm:
        bpy.data.batch_remove(ids=meshes_to_rm)

    return {
        "removed_empty_objects": removed_objs,
        "removed_empty_meshes": removed_meshes,
        "gn_point_clouds_preserved": sum(
            1 for m in bpy.data.meshes if len(m.polygons) == 0 and len(m.vertices) > 0
        ),
    }


def _is_protected_for_adaptive(bpy: Any, mesh: Any, users: list[Any]) -> bool:
    for o in users:
        if any(o.name.startswith(pfx) for pfx in PROTECTED_OBJ_PREFIXES):
            return True
        if o.name in PROTECTED_OBJ_EXACT:
            return True
        if any(k in o.name for k in ("Date_Palm", "Terminal", "Pista", "Rodaje", "Apron", "M5_", "M2_", "PA_", "PB_")):
            if "_Tpl_" not in o.name and "Shared" not in o.name:
                return True
        for c in o.users_collection:
            if c.name in PROTECTED_EXACT_COLS or "Date_Palm" in c.name or "Terminal" in c.name:
                return True
    if any(k in mesh.name for k in ("Date_Palm", "SVBC_Terminal", "Pista", "Rodaje")):
        return True
    return False


def _enforce_effective_poly_budget(
    bpy: Any,
    max_effective_polys: int,
    *,
    orig_scene: Any = None,
    tmp_sc: Any = None,
) -> dict[str, Any]:
    """Si aún supera el presupuesto, optimiza suavemente mallas repetidas/pesadas no protegidas."""
    sc_ref = orig_scene or bpy.context.scene
    cur = compute_effective_polys(bpy, scene=sc_ref)["total_visible"]
    adaptive_log = []
    if cur <= max_effective_polys:
        return {"triggered": False, "total_visible": cur, "actions": []}

    # Calcular impacto efectivo (directo visible + por instancia visible) de mallas decimables no tocadas aún
    col_inst_count: Counter[str] = Counter()
    for o in sc_ref.objects:
        if not o.hide_render and o.type == "EMPTY" and o.instance_collection is not None:
            col_inst_count[o.instance_collection.name] += 1

    mesh_to_objs: dict[str, list[Any]] = defaultdict(list)
    for o in bpy.data.objects:
        if o.type == "MESH" and o.data is not None and not o.hide_render:
            mesh_to_objs[o.data.name].append(o)

    candidates = []
    sc_set = set(sc_ref.objects)
    for m in bpy.data.meshes:
        if m.get("iuac_opt_v2_done") or len(m.polygons) < 4_500 or m.shape_keys is not None:
            continue
        users = mesh_to_objs.get(m.name, [])
        if not users or _is_protected_for_adaptive(bpy, m, users):
            continue
        # Excluir mallas de arquitectura estructural (solo props/vegetación/entorno/vehículos/aviones)
        is_prop_candidate = (
            m.name.startswith(("Mesh_M4_Shared", "M4_Shared", "Plane.", "Sphere.", "Cylinder.", "Mesh."))
            or any(
                c.name.startswith("_Tpl_") or "_Tpl_" in c.name or c.name == "Realismo_Horizonte_SVBC"
                for u in users
                for c in u.users_collection
            )
        )
        if not is_prop_candidate:
            continue
        eff = 0
        for u in users:
            if u in sc_set:
                eff += len(m.polygons)
            else:
                for uc in u.users_collection:
                    eff += len(m.polygons) * col_inst_count.get(uc.name, 0)
        if eff >= 40_000:
            candidates.append((eff, m.name))

    candidates.sort(key=lambda x: -x[0])
    for eff, mname in candidates:
        if compute_effective_polys(bpy, scene=sc_ref)["total_visible"] <= max_effective_polys:
            break
        m = bpy.data.meshes.get(mname)
        if m is None:
            continue
        p0 = len(m.polygons)
        target_p = max(1_800, min(8_500, int(p0 * 0.30)))
        res = _decimate_mesh_to_target(bpy, mname, target_p, allow_fallback_mat_only=True, tmp_sc=tmp_sc)
        adaptive_log.append(res)

    return {
        "triggered": True,
        "total_visible": compute_effective_polys(bpy, scene=sc_ref)["total_visible"],
        "actions": adaptive_log,
    }


def run_blender_worker(args: argparse.Namespace) -> int:
    import bpy  # type: ignore

    t0 = time.time()
    out_blend = Path(args.output).resolve()

    if args.input:
        in_blend = Path(args.input).resolve()
        if not in_blend.is_file():
            raise FileNotFoundError(f"No existe --input: {in_blend}")
        if in_blend == out_blend:
            raise RuntimeError("Seguridad: --output no puede ser igual a --input.")
        print(f"[opt_v2] Abriendo {in_blend} ...", flush=True)
        bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    else:
        in_blend = Path(bpy.data.filepath).resolve() if bpy.data.filepath else Path("")
        if in_blend == out_blend:
            raise RuntimeError("Seguridad: --output no puede sobrescribir la escena abierta.")

    input_size_mb = round(in_blend.stat().st_size / 1048576.0, 2) if in_blend.is_file() else 0.0
    fp_before = _facade_fingerprint(bpy)
    eff_before = compute_effective_polys(bpy)
    neg_before_all = sum(1 for o in bpy.data.objects if any(s < 0.0 for s in o.scale))
    neg_before_scene = sum(1 for o in bpy.context.scene.objects if any(s < 0.0 for s in o.scale))
    zero_before = sum(1 for m in bpy.data.meshes if len(m.polygons) == 0 and len(m.vertices) == 0)
    objects_before = len(bpy.data.objects)
    meshes_before = len(bpy.data.meshes)

    print(
        f"[opt_v2] ANTES: eff_vis={eff_before['total_visible']:,} (direct={eff_before['direct_visible']:,}, "
        f"inst={eff_before['instanced_visible']:,}) | eff_all={eff_before['total_all']:,} | neg={neg_before_all}",
        flush=True,
    )

    actions: dict[str, Any] = {}
    orig_scene = bpy.context.window.scene if bpy.context.window else bpy.context.scene
    tmp_sc = bpy.data.scenes.new("_iuac_opt_tmp_scene")

    try:
        if bpy.context.window:
            bpy.context.window.scene = tmp_sc

        # 1. Consolidación y optimización de colecciones multi-objeto pesadas
        actions["sedan_plata"] = _optimize_sedan_plata(bpy, tmp_sc=tmp_sc)
        print(f"[opt_v2] [+{time.time() - t0:.1f}s] sedan_plata: {actions['sedan_plata'].get('status')} polys={actions['sedan_plata'].get('polys_before')}->{actions['sedan_plata'].get('polys_after')}", flush=True)

        actions["rotary_engine_stand"] = _consolidate_collection(
            bpy, "Taller_Tpl_rotary_engine_stand", "Taller_Rotary_Engine_Consolidated", 31_000, allow_fallback_mat_only=True, tmp_sc=tmp_sc
        )
        print(f"[opt_v2] [+{time.time() - t0:.1f}s] rotary_engine_stand: {actions['rotary_engine_stand'].get('status')} polys={actions['rotary_engine_stand'].get('polys_before')}->{actions['rotary_engine_stand'].get('polys_after')}", flush=True)

        actions["maersk_cont"] = _consolidate_collection(
            bpy,
            "_Tpl_INTB_BK_Maersk_Cont",
            "Maersk_Cont_Consolidated",
            13_500,
            allow_fallback_mat_only=True,
            post_join_weld_dist=0.002,
            planar_dissolve_deg=6.0,
            tmp_sc=tmp_sc,
        )
        print(f"[opt_v2] [+{time.time() - t0:.1f}s] maersk_cont: {actions['maersk_cont'].get('status')} polys={actions['maersk_cont'].get('polys_before')}->{actions['maersk_cont'].get('polys_after')}", flush=True)

        # 2. Optimización especial de Comedor_Tpl_Planta_Ficus (colapsar tallos STONKA 89%, preservar hojas)
        actions["ficus"] = _optimize_ficus_collection(bpy, target_total_polys=33_000, tmp_sc=tmp_sc)
        print(f"[opt_v2] [+{time.time() - t0:.1f}s] ficus: {actions['ficus'].get('status')} polys={actions['ficus'].get('polys_before')}->{actions['ficus'].get('polys_after')}", flush=True)

        # 2b. Soldado seguro de llantas SUV (`Circle.002_baked`) preservando `wheel_z` exacto (`-0.0114 m` local)
        actions["suv_tires_weld"] = _weld_mesh_vertices(bpy, "Circle.002_baked", dist=0.0005)
        print(f"[opt_v2] [+{time.time() - t0:.1f}s] suv_tires_weld: {actions['suv_tires_weld'].get('status')} polys={actions['suv_tires_weld'].get('polys_before')}->{actions['suv_tires_weld'].get('polys_after')}", flush=True)

        # 3. Colecciones plantilla objetivo restantes
        actions["collections"] = []
        for cname, tgt_p, min_p in (
            ("_Tpl_INTB_BK_Rooftop_AC", 5_200, 30),
            ("_Tpl_INTB_BK_Rooftop_Vent", 2_000, 80),
            ("_Tpl_M3_suv_blanco", 15_500, 100),
            ("_Tpl_M3_auto_plata", 10_500, 100),
            ("PA_Tpl_Libros_BK", 7_000, 200),
            # Vegetación arbustiva densa y props repetidos pesados
            ("_Tpl_shrub_bush.001", 4_200, 120),
            ("_Tpl_shrub_bush", 3_800, 120),
            ("_Tpl_shrub_bush_red", 3_800, 120),
            ("_Tpl_Bismarckia_Nobilis_Real", 13_500, 400),
            ("Comedor_Tpl_Mesa_BK", 4_200, 80),
            ("_Tpl_INTB_BK_IBC_Tote", 3_800, 60),
            ("PA_Tpl_Split_AC", 3_800, 80),
            ("Silla_Docente_Aula.002", 3_200, 150),
            # Props de fondo adicionales seguros
            ("_Tpl_M3_bk_solar_street_light", 1_800, 60),
            ("_Tpl_INTB_BK_Ship_Cont", 12_000, 80),
            ("_Tpl_M3_bench", 4_000, 80),
            ("Taller_Tpl_metal_shelf", 7_500, 80),
            ("PA_Tpl_Lapicero_BK", 2_500, 60),
            ("_Tpl_INTB_PH_Hydrant", 4_000, 80),
            ("Taller_Tpl_multimeter", 12_000, 80),
            ("_Tpl_M3_ac_unit", 2_600, 60),
            ("_Tpl_INTB_BK_Forklift", 15_000, 100),
            ("Taller_Tpl_oscilloscope_rigol", 12_000, 80),
        ):
            res_c = _optimize_collection_to_budget(bpy, cname, tgt_p, min_per_mesh=min_p, tmp_sc=tmp_sc)
            actions["collections"].append(res_c)
        print(f"[opt_v2] [+{time.time() - t0:.1f}s] collections ({len(actions['collections'])}) listas", flush=True)

        # 4. Mallas compartidas y directas objetivo (re-instanciando Plane.044 si coincide con shade_a)
        def _mesh_local_bbox(m: Any) -> tuple[float, float, float, float, float, float] | None:
            if m is None or len(m.vertices) == 0:
                return None
            xs = [v.co.x for v in m.vertices]
            ys = [v.co.y for v in m.vertices]
            zs = [v.co.z for v in m.vertices]
            return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))

        shade_pre = bpy.data.meshes.get("Mesh_M4_Shared_shade_a")
        p44_pre = bpy.data.meshes.get("Plane.044")
        shade_pre_bbox = _mesh_local_bbox(shade_pre)
        p44_pre_bbox = _mesh_local_bbox(p44_pre)
        p44_mats_before = len(p44_pre.materials) if p44_pre is not None else 0

        actions["meshes"] = []
        for mname, tgt_p in (
            ("CargoContainer40ft", 2_400),
            ("Mesh_M4_Shared_shade_a", 16_000),
        ):
            res_m = _decimate_mesh_to_target(bpy, mname, tgt_p, allow_fallback_mat_only=True, tmp_sc=tmp_sc)
            actions["meshes"].append(res_m)

        # Re-instanciar Plane.044 -> Mesh_M4_Shared_shade_a si coincide en bbox/materiales
        p44_cur = bpy.data.meshes.get("Plane.044")
        shade_cur = bpy.data.meshes.get("Mesh_M4_Shared_shade_a")
        if p44_cur is None:
            actions["meshes"].append({"target": "Plane.044", "status": "already_reinstanced_or_missing"})
        elif (
            shade_cur is not None
            and shade_pre_bbox is not None
            and p44_pre_bbox is not None
            and p44_mats_before == len(shade_cur.materials)
            and max(abs(a - b) for a, b in zip(shade_pre_bbox, p44_pre_bbox)) <= 0.02
        ):
            p44_polys_before = len(p44_cur.polygons)
            reinst_users = _swap_mesh_preserving_object_slots(bpy, p44_cur, shade_cur)
            shade_cur.name = "Mesh_M4_Shared_shade_a"
            actions["meshes"].append({
                "target": "Plane.044",
                "status": "reinstanced_to_Mesh_M4_Shared_shade_a",
                "polys_before": p44_polys_before,
                "polys_after": len(shade_cur.polygons),
                "users_swapped": reinst_users,
                "bbox_delta_m": round(max(abs(a - b) for a, b in zip(shade_pre_bbox, p44_pre_bbox)), 6),
            })
        else:
            actions["meshes"].append(
                _decimate_mesh_to_target(bpy, "Plane.044", 16_000, allow_fallback_mat_only=True, tmp_sc=tmp_sc)
            )

        for mname, tgt_p in (
            ("M4_SharedAC_cessna172", 17_500),
            ("Mesh_M4_Shared_ph_stone", 2_400),
            ("Mesh_M4_Shared_shrub", 4_200),
            ("Mesh_M4_Shared_ph_shrub", 2_400),
            # Secundarios seguros de alto impacto en escena:
            ("Mountain Valley Terrain.002", 8_000),
            ("Sea_to_Sky_Jul_11_23_2_Sec_1.002", 8_000),
            ("Plane.091", 8_000),
            ("BG.Hill.002", 8_000),
            ("M4_SharedAC_citation2", 13_500),
            ("M4_SharedAC_citationx", 14_000),
            ("Mesh_M4_Shared_ph_street_lamp_01", 4_000),
            ("Mesh_M4_Shared_car_suv", 12_500),
            ("Mesh_M4_Shared_fire_hydrant", 3_800),
            ("Mesh_M4_Shared_exterior_aircon_unit", 2_600),
            ("Mesh_M4_Shared_concrete_road_barrier", 1_400),
            ("Mesh_M4_Shared_ph_calathea", 2_200),
            ("Mesh_LightTower", 4_500),
            ("_Tpl_Flat_Latch_item_0069365", 1_000),
        ):
            res_m = _decimate_mesh_to_target(bpy, mname, tgt_p, allow_fallback_mat_only=True, tmp_sc=tmp_sc)
            actions["meshes"].append(res_m)
        print(f"[opt_v2] [+{time.time() - t0:.1f}s] meshes+Plane.044 ({len(actions['meshes'])}) listas", flush=True)

        # 8 (anticipado en tmp_sc). Chequeo adaptativo de presupuesto (<15.5M efectivos visibles)
        actions["adaptive_budget"] = _enforce_effective_poly_budget(
            bpy, args.target_effective_polys, orig_scene=orig_scene, tmp_sc=tmp_sc
        )
        print(f"[opt_v2] [+{time.time() - t0:.1f}s] adaptive_budget: triggered={actions['adaptive_budget'].get('triggered')} eff_vis={actions['adaptive_budget'].get('total_visible'):,}", flush=True)
    finally:
        if bpy.context.window:
            bpy.context.window.scene = orig_scene
        for child_col in list(tmp_sc.collection.children):
            tmp_sc.collection.children.unlink(child_col)
        for o in list(tmp_sc.objects):
            if o.name in tmp_sc.collection.objects:
                tmp_sc.collection.objects.unlink(o)
        if tmp_sc.name in bpy.data.scenes:
            bpy.data.scenes.remove(tmp_sc)

    # 5. Normalización de escalas negativas (30 señaléticas Comedor + verificación global)
    actions["negative_scales"] = _normalize_negative_scales(bpy)
    print(f"[opt_v2] [+{time.time() - t0:.1f}s] negative_scales: fixed={actions['negative_scales'].get('fixed')}", flush=True)

    # 6. Limpieza segura de objetos doble-ocultos (hide_viewport AND hide_render)
    actions["hidden_purge"] = _purge_obsolete_double_hidden(bpy)
    print(f"[opt_v2] [+{time.time() - t0:.1f}s] hidden_purge: purged={actions['hidden_purge'].get('purged_objects')}", flush=True)

    # 7. Limpieza de mallas vacías (0 vértices y 0 polígonos) preservando nubes GN
    actions["zero_vertex_cleanup"] = _cleanup_empty_zero_vertex_meshes(bpy)
    print(f"[opt_v2] [+{time.time() - t0:.1f}s] zero_vertex_cleanup: objs={len(actions['zero_vertex_cleanup'].get('removed_empty_objects', []))} meshes={len(actions['zero_vertex_cleanup'].get('removed_empty_meshes', []))}", flush=True)

    # 9. Purga recursiva de huérfanos (x4)
    for _ in range(4):
        try:
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            break

    bpy.context.view_layer.update()

    # Validaciones INVIOLABLES antes de guardar
    fp_after = _facade_fingerprint(bpy)
    if fp_before != fp_after:
        raise RuntimeError(
            f"ABORTADO: cambió _facade_fingerprint()! before={fp_before} after={fp_after}"
        )

    neg_after_all = sum(1 for o in bpy.data.objects if any(s < 0.0 for s in o.scale))
    if neg_after_all != 0:
        bad = [o.name for o in bpy.data.objects if any(s < 0.0 for s in o.scale)][:10]
        raise RuntimeError(f"ABORTADO: persisten {neg_after_all} objetos con escala negativa: {bad}")

    eff_after = compute_effective_polys(bpy)
    if eff_after["total_visible"] >= 16_000_000:
        raise RuntimeError(
            f"ABORTADO: polígonos efectivos ({eff_after['total_visible']:,}) >= 16,000,000"
        )

    # Guardar atómicamente con compress=True
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    part_path = out_blend.with_name(f"{out_blend.name}.part.blend")
    if part_path.exists():
        part_path.unlink()
    bpy.ops.wm.save_as_mainfile(filepath=str(part_path), compress=True)
    os.replace(str(part_path), str(out_blend))
    output_size_mb = round(out_blend.stat().st_size / 1048576.0, 2)

    report = {
        "script": "optimizar_geometria_y_purga_maestra.py",
        "blender_version": bpy.app.version_string,
        "input_blend": str(in_blend),
        "output_blend": str(out_blend),
        "elapsed_s": round(time.time() - t0, 2),
        "facade_fingerprint_before": fp_before,
        "facade_fingerprint_after": fp_after,
        "facade_fingerprint_match": (fp_before == fp_after),
        "before": {
            "file_size_mb": input_size_mb,
            "effective_polys": eff_before,
            "negative_scale_all": neg_before_all,
            "negative_scale_scene": neg_before_scene,
            "zero_vertex_meshes": zero_before,
            "objects_total": objects_before,
            "meshes_total": meshes_before,
        },
        "after": {
            "file_size_mb": output_size_mb,
            "effective_polys": eff_after,
            "negative_scale_all": neg_after_all,
            "negative_scale_scene": sum(1 for o in bpy.context.scene.objects if any(s < 0.0 for s in o.scale)),
            "zero_vertex_meshes": sum(1 for m in bpy.data.meshes if len(m.polygons) == 0 and len(m.vertices) == 0),
            "objects_total": len(bpy.data.objects),
            "meshes_total": len(bpy.data.meshes),
        },
        "actions": actions,
    }

    if args.report_json:
        rp = Path(args.report_json).resolve()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    red_pct = (1.0 - eff_after["total_visible"] / max(1, eff_before["total_visible"])) * 100.0
    print(
        f"[opt_v2] OK | eff_vis: {eff_before['total_visible']:,} -> {eff_after['total_visible']:,} (-{red_pct:.1f}%) | "
        f"disk: {input_size_mb:.1f} -> {output_size_mb:.1f} MB | purged_hid={actions['hidden_purge']['purged_objects']} | "
        f"neg_after={neg_after_all} | facade_match={fp_before == fp_after} | {report['elapsed_s']:.1f}s",
        flush=True,
    )
    return 0


def main() -> int:
    parsed = _parse_args(sys.argv)
    if "bpy" in sys.modules:
        return run_blender_worker(parsed)
    return _run_controller(parsed)


if __name__ == "__main__":
    raise SystemExit(main())
