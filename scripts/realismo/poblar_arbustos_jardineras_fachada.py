"""Reemplaza los arbustos ralos (`_Tpl_shrub_bush.001` / `shrub_04_d_LOD0`, 0.34 m2) y
los acentos oscuros en ambas jardineras amarillas frontales de la fachada
(`Jardinera_Real_IUAC_Izq` y `Jardinera_Real_IUAC_Der_Franja`) por composiciones densas,
escalonadas y realistas IDENTICAS a las del matero cubico de la torre:
- `_Tpl_Arbusto_Jardinera_Cubica` (malla compartida `tree.002`, 17,230 polys, 12.51 m2)
- `_Tpl_Helecho_Jardinera_Cubica` (malla compartida `Mesh_M4_Shared_ph_fern`, 2,384 polys)

Garantias estrictas:
- 0 texturas nuevas, 0 mallas duplicadas, 0 luces extra, 0 cambios a materiales bloqueados.
- No altera `_Tpl_shrub_bush.001`, `_Tpl_shrub_bush_red` ni `tree.002` (otros arbustos intactos).
- Verificacion matematica por vertice (tras escala y rotacion XYZ) para que NINGUNA hoja
  sobresalga fuera de los brocales amarillos (`L_X` y `L_Y` contenidos con holgura) y toda
  base quede enterrada en la tierra (`L_Z_min < 0.200`).
- Determinista e idempotente (`random.Random(20261228)`). Blender 3.6 LTS + 4.5 LTS.
- Guardado atomico `.tmp.blend` -> `os.replace(..., compress=True)` (salvo `--dry-run`).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import random
import sys
from pathlib import Path
from typing import Any

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

REPO_ROOT = Path(__file__).resolve().parents[2]
SECTORES_PY = REPO_ROOT / "scripts" / "iuac_core" / "sectores.py"
SECTORES_JSON = REPO_ROOT / "04_Trabajo en equipo" / "sectores_escena.json"

ROOT_OBJ_NAME = "INT_FINAL_Edificio_IUAC_Root"
EXT_COL_NAME = "01_Ext_Ala_Derecha_IUAC"

BUSH_TPL_COL = "_Tpl_Arbusto_Jardinera_Cubica"
BUSH_TPL_OBJ = "_Tpl_Jardinera_Cubica_Bush_Mesh"
FERN_TPL_COL = "_Tpl_Helecho_Jardinera_Cubica"
FERN_TPL_OBJ = "_Tpl_Jardinera_Cubica_Fern_Mesh"

RNG_SEED = 20261228

LOCKED_MATERIALS = (
    "Pared_Estuco_Azul_Aviacion",
    "Int_Terrazzo_PB_Gris",
    "Int_Azul_Liso_PB",
    "Int_Techo_Blanco_Mate",
    "Int_Pared_Blanca_Satin",
    "Int_Zocalo_Gris_Medio",
    "Int_Terrazzo_Escalera_Claro",
    "Int_Gris_Tablero_Medio",
    "Int_Metal_Oscuro",
)

# Cajas de contencion estricta dentro de los brocales amarillos (12 cm dentro de la cara exterior)
PLANTER_SPECS: tuple[dict[str, Any], ...] = (
    {
        "prefix": "Jardinera_Real_IUAC_Izq",
        "soil_obj": "Jardinera_Real_IUAC_Izq_Tierra",
        "soil_top_z": 0.200,
        "clamp_x": (3.720, 7.080),
        "clamp_y": (-1.930, -0.160),
        "back_count": 4,
        "back_x_span": (4.180, 6.620),
        "front_count": 4,
        "front_x_span": (4.150, 6.650),
        "fern_count": 3,
        "fern_x_span": (4.480, 6.320),
    },
    {
        "prefix": "Jardinera_Real_IUAC_Der_Franja",
        "soil_obj": "Jardinera_Real_IUAC_Der_Franja_Tierra",
        "soil_top_z": 0.200,
        "clamp_x": (10.120, 30.190),
        "clamp_y": (-1.930, -0.160),
        "back_count": 24,
        "back_x_span": (10.600, 29.680),
        "front_count": 23,
        "front_x_span": (10.920, 29.320),
        "fern_count": 14,
        "fern_x_span": (11.150, 29.150),
    },
)


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(
        description="Puebla ambas jardineras amarillas de la fachada con arbustos frondosos y helechos del matero."
    )
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", type=str, default="")
    return ap.parse_args(argv)


def _load_sectores_mod():
    spec = importlib.util.spec_from_file_location("iuac_core_sectores", str(SECTORES_PY))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"No se pudo cargar {SECTORES_PY}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["iuac_core_sectores"] = mod
    spec.loader.exec_module(mod)
    return mod


def _snapshot_mat_sig(mat: bpy.types.Material | None) -> dict[str, Any] | str:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return "MISSING_OR_NO_NODES"
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    binfo: dict[str, Any] = {}
    if bsdf:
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
    return {"bsdf": binfo, "node_count": len(nt.nodes), "link_count": len(nt.links)}


def _ensure_exclusive_collection(obj: bpy.types.Object, target_col: bpy.types.Collection) -> None:
    if obj.name not in target_col.objects:
        target_col.objects.link(obj)
    for col in list(obj.users_collection):
        if col != target_col:
            col.objects.unlink(obj)


def _save_atomic(path: Path) -> int:
    tmp = path.with_suffix(".tmp.blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp), compress=True)
    os.replace(str(tmp), str(path))
    return int(path.stat().st_size)


def _linspace(a: float, b: float, n: int) -> list[float]:
    if n <= 1:
        return [0.5 * (a + b)]
    step = (b - a) / float(n - 1)
    return [a + i * step for i in range(n)]


def _mesh_local_verts(mesh_data: bpy.types.Mesh) -> np.ndarray:
    arr = np.empty((len(mesh_data.vertices), 3), dtype=np.float32)
    mesh_data.vertices.foreach_get("co", arr.ravel())
    return arr


def _compute_clamped_transform(
    raw_verts: np.ndarray,
    target_xy: tuple[float, float],
    target_min_z: float,
    scale_xyz: tuple[float, float, float],
    rot_xyz: tuple[float, float, float],
    clamp_x: tuple[float, float],
    clamp_y: tuple[float, float],
) -> tuple[Vector, Vector, dict[str, Any]]:
    sx, sy, sz = scale_xyz
    rot_m = np.array(Euler(rot_xyz, "XYZ").to_matrix(), dtype=np.float32)

    scaled = raw_verts * np.array([sx, sy, sz], dtype=np.float32)
    rotated = scaled @ rot_m.T
    mn = rotated.min(axis=0)
    mx = rotated.max(axis=0)
    span_x = float(mx[0] - mn[0])
    span_y = float(mx[1] - mn[1])
    avail_x = clamp_x[1] - clamp_x[0]
    avail_y = clamp_y[1] - clamp_y[0]

    # Si un ejemplar llegara a exceder la caja disponible, reducir XY proporcionalmente
    shrink = min(1.0, (avail_x - 0.02) / max(span_x, 1e-4), (avail_y - 0.02) / max(span_y, 1e-4))
    if shrink < 1.0:
        sx *= shrink
        sy *= shrink
        scaled = raw_verts * np.array([sx, sy, sz], dtype=np.float32)
        rotated = scaled @ rot_m.T
        mn = rotated.min(axis=0)
        mx = rotated.max(axis=0)

    cx_r = 0.5 * float(mn[0] + mx[0])
    cy_r = 0.5 * float(mn[1] + mx[1])
    tx, ty = target_xy

    # Asegurar contencion estricta por vertice dentro de clamp_x y clamp_y
    half_x = 0.5 * float(mx[0] - mn[0])
    half_y = 0.5 * float(mx[1] - mn[1])
    tx = max(clamp_x[0] + half_x, min(clamp_x[1] - half_x, tx))
    ty = max(clamp_y[0] + half_y, min(clamp_y[1] - half_y, ty))

    loc = Vector((tx - cx_r, ty - cy_r, target_min_z - float(mn[2])))
    final_mn = mn + np.array([loc.x, loc.y, loc.z], dtype=np.float32)
    final_mx = mx + np.array([loc.x, loc.y, loc.z], dtype=np.float32)

    eps = 1e-3
    if (
        final_mn[0] < clamp_x[0] - eps
        or final_mx[0] > clamp_x[1] + eps
        or final_mn[1] < clamp_y[0] - eps
        or final_mx[1] > clamp_y[1] + eps
    ):
        raise RuntimeError(
            f"Vertice fuera de brocal: X=[{final_mn[0]:.4f},{final_mx[0]:.4f}] vs {clamp_x}, "
            f"Y=[{final_mn[1]:.4f},{final_mx[1]:.4f}] vs {clamp_y}"
        )

    bounds = {
        "L_X": [round(float(final_mn[0]), 4), round(float(final_mx[0]), 4)],
        "L_Y": [round(float(final_mn[1]), 4), round(float(final_mx[1]), 4)],
        "L_Z": [round(float(final_mn[2]), 4), round(float(final_mx[2]), 4)],
    }
    return loc, Vector((sx, sy, sz)), bounds


def _place_instance(
    name: str,
    tpl_col: bpy.types.Collection,
    ext_col: bpy.types.Collection,
    root: bpy.types.Object,
    loc: Vector,
    rot_xyz: tuple[float, float, float],
    scale_vec: Vector,
) -> tuple[bpy.types.Object, bool, bool]:
    ob = bpy.data.objects.get(name)
    created = False
    changed = False
    if ob is None:
        ob = bpy.data.objects.new(name, None)
        created = True
        changed = True
    elif ob.type != "EMPTY":
        raise RuntimeError(f"{name} existe pero no es EMPTY ({ob.type})")

    if (
        ob.instance_type != "COLLECTION"
        or ob.instance_collection != tpl_col
        or ob.parent != root
        or (ob.location - loc).length > 1e-4
        or max(abs(a - b) for a, b in zip(ob.rotation_euler, rot_xyz)) > 1e-4
        or (ob.scale - scale_vec).length > 1e-4
        or ob.hide_viewport
        or ob.hide_render
    ):
        changed = True

    ob.instance_type = "COLLECTION"
    ob.instance_collection = tpl_col
    ob.parent = root
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.location = loc
    ob.rotation_mode = "XYZ"
    ob.rotation_euler = Euler(rot_xyz, "XYZ")
    ob.scale = scale_vec
    ob.hide_viewport = False
    ob.hide_render = False
    _ensure_exclusive_collection(ob, ext_col)
    return ob, created, changed


def main() -> int:
    args = _parse_args()
    scene = bpy.context.scene
    blend_path = Path(bpy.data.filepath) if bpy.data.filepath else None

    root = bpy.data.objects.get(ROOT_OBJ_NAME)
    ext_col = bpy.data.collections.get(EXT_COL_NAME)
    bush_tpl_col = bpy.data.collections.get(BUSH_TPL_COL)
    bush_tpl_obj = bpy.data.objects.get(BUSH_TPL_OBJ)
    fern_tpl_col = bpy.data.collections.get(FERN_TPL_COL)
    fern_tpl_obj = bpy.data.objects.get(FERN_TPL_OBJ)
    for label, obj in (
        (ROOT_OBJ_NAME, root),
        (EXT_COL_NAME, ext_col),
        (BUSH_TPL_COL, bush_tpl_col),
        (BUSH_TPL_OBJ, bush_tpl_obj),
        (FERN_TPL_COL, fern_tpl_col),
        (FERN_TPL_OBJ, fern_tpl_obj),
    ):
        if obj is None:
            raise RuntimeError(f"Falta elemento requerido: {label}")

    # Snapshot para asegurar que no tocamos plantillas ajenas
    untouched_check_names = ("tree.002", "tree.001", "shrub_04_d_LOD0", "shrub_bush_red_tree.002")
    untouched_before = {
        nm: (bool(bpy.data.objects[nm].hide_viewport), bool(bpy.data.objects[nm].hide_render))
        for nm in untouched_check_names
        if nm in bpy.data.objects
    }

    mats_before = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    lights_before = sum(1 for o in bpy.data.objects if o.type == "LIGHT" and not o.hide_render)

    bush_verts = _mesh_local_verts(bush_tpl_obj.data)
    fern_verts = _mesh_local_verts(fern_tpl_obj.data)

    rng = random.Random(RNG_SEED)
    total_placed = 0
    total_created = 0
    total_changed = 0
    planter_reports: dict[str, Any] = {}

    for pspec in PLANTER_SPECS:
        prefix = pspec["prefix"]
        soil_ob = bpy.data.objects.get(pspec["soil_obj"])
        if soil_ob is None:
            raise RuntimeError(f"Falta malla de tierra: {pspec['soil_obj']}")
        soil_top_z = float(pspec["soil_top_z"])
        clamp_x = pspec["clamp_x"]
        clamp_y = pspec["clamp_y"]

        items_summary: list[dict[str, Any]] = []
        p_xmin, p_xmax = 999.0, -999.0
        p_ymin, p_ymax = 999.0, -999.0
        p_zmin, p_zmax = 999.0, -999.0

        def _register(kind: str, nm: str, tpl_c: bpy.types.Collection, verts: np.ndarray,
                      tx: float, ty: float, min_z: float,
                      scale_xyz: tuple[float, float, float], rot_xyz: tuple[float, float, float]) -> None:
            nonlocal total_placed, total_created, total_changed
            nonlocal p_xmin, p_xmax, p_ymin, p_ymax, p_zmin, p_zmax
            loc, sc_vec, bounds = _compute_clamped_transform(
                verts, (tx, ty), min_z, scale_xyz, rot_xyz, clamp_x, clamp_y
            )
            _, created, changed = _place_instance(nm, tpl_c, ext_col, root, loc, rot_xyz, sc_vec)
            total_placed += 1
            total_created += int(created)
            total_changed += int(changed)
            p_xmin = min(p_xmin, bounds["L_X"][0])
            p_xmax = max(p_xmax, bounds["L_X"][1])
            p_ymin = min(p_ymin, bounds["L_Y"][0])
            p_ymax = max(p_ymax, bounds["L_Y"][1])
            p_zmin = min(p_zmin, bounds["L_Z"][0])
            p_zmax = max(p_zmax, bounds["L_Z"][1])
            items_summary.append({
                "name": nm,
                "kind": kind,
                "created": created,
                "changed": changed,
                "bounds": bounds,
            })

        # Fila trasera: arbustos verdes frondosos mas altos
        for idx, bx in enumerate(_linspace(pspec["back_x_span"][0], pspec["back_x_span"][1], pspec["back_count"]), 1):
            tx = bx + rng.uniform(-0.06, 0.06)
            ty = -0.62 + rng.uniform(-0.07, 0.07)
            sxy = rng.uniform(0.54, 0.63)
            sx = sxy * rng.uniform(0.95, 1.05)
            sy = sxy * rng.uniform(0.95, 1.05)
            sz = rng.uniform(0.76, 0.96)
            rot = (rng.uniform(-0.07, 0.07), rng.uniform(-0.07, 0.07), rng.uniform(0.0, 6.283185))
            _register(
                "bush_back",
                f"{prefix}_Arbusto_Fondo_{idx:02d}",
                bush_tpl_col,
                bush_verts,
                tx,
                ty,
                soil_top_z - 0.045,
                (sx, sy, sz),
                rot,
            )

        # Fila delantera: arbustos verdes frondosos escalonados ligeramente mas bajos
        for idx, fx in enumerate(_linspace(pspec["front_x_span"][0], pspec["front_x_span"][1], pspec["front_count"]), 1):
            tx = fx + rng.uniform(-0.07, 0.07)
            ty = -1.42 + rng.uniform(-0.07, 0.07)
            sxy = rng.uniform(0.47, 0.56)
            sx = sxy * rng.uniform(0.94, 1.06)
            sy = sxy * rng.uniform(0.94, 1.06)
            sz = rng.uniform(0.60, 0.78)
            rot = (rng.uniform(-0.07, 0.07), rng.uniform(-0.07, 0.07), rng.uniform(0.0, 6.283185))
            _register(
                "bush_front",
                f"{prefix}_Arbusto_Frente_{idx:02d}",
                bush_tpl_col,
                bush_verts,
                tx,
                ty,
                soil_top_z - 0.040,
                (sx, sy, sz),
                rot,
            )

        # Acentos bajos de helecho tropical (identicos al collar del matero)
        for idx, hx in enumerate(_linspace(pspec["fern_x_span"][0], pspec["fern_x_span"][1], pspec["fern_count"]), 1):
            tx = hx + rng.uniform(-0.09, 0.09)
            ty = -1.48 + rng.uniform(-0.10, 0.12)
            sxy = rng.uniform(0.62, 0.76)
            sx = sxy * rng.uniform(0.95, 1.05)
            sy = sxy * rng.uniform(0.95, 1.05)
            sz = rng.uniform(0.72, 0.90)
            rot = (rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05), rng.uniform(0.0, 6.283185))
            _register(
                "fern",
                f"{prefix}_Helecho_{idx:02d}",
                fern_tpl_col,
                fern_verts,
                tx,
                ty,
                soil_top_z - 0.025,
                (sx, sy, sz),
                rot,
            )

        planter_reports[prefix] = {
            "count": len(items_summary),
            "back_count": pspec["back_count"],
            "front_count": pspec["front_count"],
            "fern_count": pspec["fern_count"],
            "clamp_x": list(clamp_x),
            "clamp_y": list(clamp_y),
            "actual_bounds_L_X": [round(p_xmin, 4), round(p_xmax, 4)],
            "actual_bounds_L_Y": [round(p_ymin, 4), round(p_ymax, 4)],
            "actual_bounds_L_Z": [round(p_zmin, 4), round(p_zmax, 4)],
            "all_embedded_below_soil": p_zmin < soil_top_z,
        }

    bpy.context.view_layer.update()

    # Validaciones estrictas finales
    untouched_after = {
        nm: (bool(bpy.data.objects[nm].hide_viewport), bool(bpy.data.objects[nm].hide_render))
        for nm in untouched_check_names
        if nm in bpy.data.objects
    }
    if untouched_before != untouched_after:
        raise RuntimeError(f"Visibilidad de plantillas ajenas alterada: {untouched_before} -> {untouched_after}")

    # Confirmar cero instancias viejas ralas en ambas jardineras
    leftover_old = [
        o.name
        for o in bpy.data.objects
        if o.name.startswith(("Jardinera_Real_IUAC_Izq_Arbusto", "Jardinera_Real_IUAC_Der_Franja_Arbusto"))
        and o.instance_collection not in (bush_tpl_col, fern_tpl_col)
    ]
    if leftover_old:
        raise RuntimeError(f"Quedaron instancias viejas en jardineras: {leftover_old}")

    mats_after = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = {
        nm: {"before": mats_before[nm], "after": mats_after[nm]}
        for nm in LOCKED_MATERIALS
        if mats_before[nm] != mats_after[nm]
    }
    if locked_diffs:
        raise RuntimeError(f"Materiales bloqueados alterados: {list(locked_diffs.keys())}")

    unpacked = sorted(im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None)
    if unpacked:
        raise RuntimeError(f"Imagenes FILE sin empaquetar: {unpacked}")

    lights_after = sum(1 for o in bpy.data.objects if o.type == "LIGHT" and not o.hide_render)
    if lights_after != lights_before:
        raise RuntimeError(f"Cantidad de luces cambio: {lights_before} -> {lights_after}")

    sectores_mod = _load_sectores_mod()
    diag = sectores_mod.diagnosticar_sectores(scene, SECTORES_JSON)
    if diag["enlaces_duplicados"]:
        raise RuntimeError(f"enlaces_duplicados: {diag['enlaces_duplicados']}")
    own_unclassified = sorted({BUSH_TPL_COL, FERN_TPL_COL}.intersection(diag["colecciones_sin_clasificar_raiz"]))
    if own_unclassified:
        raise RuntimeError(f"Plantillas propias sin clasificar en raiz: {own_unclassified}")

    saved_bytes = 0
    if not args.dry_run and blend_path is not None:
        saved_bytes = _save_atomic(blend_path)

    report = {
        "status": "OK",
        "dry_run": bool(args.dry_run),
        "blend": str(blend_path) if blend_path else "",
        "saved_bytes": saved_bytes,
        "total_placed": total_placed,
        "total_created": total_created,
        "total_changed": total_changed,
        "planters": planter_reports,
        "leftover_old": leftover_old,
        "lights_renderable": lights_after,
        "locked_materials_diffs": locked_diffs,
        "unpacked_file_images": unpacked,
        "enlaces_duplicados": diag["enlaces_duplicados"],
    }
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("ARBUSTOS_FACHADA_REPORT=" + json.dumps(report, indent=2, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
