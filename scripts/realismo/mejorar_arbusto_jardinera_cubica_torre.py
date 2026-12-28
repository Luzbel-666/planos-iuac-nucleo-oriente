"""Coloca un arbusto frondoso real (`tree.002`, 17,230 polys / 12.51 m2) y un collar de
helecho tropical Poly Haven (`Mesh_M4_Shared_ph_fern`, 2,384 polys / 1.02 m2) en
`Jardinera_Cubica_Blanca_Torre`.

Arquitectura limpia (0 texturas nuevas, 0 mallas duplicadas, 0 cambio a `_Tpl_shrub_bush`,
0 luces extra, 0 cambios a materiales bloqueados):
- Crea/actualiza dos colecciones plantilla sin enlazar a `scene.collection`:
  - `_Tpl_Arbusto_Jardinera_Cubica` -> `_Tpl_Jardinera_Cubica_Bush_Mesh` (comparte `tree.002.data`)
  - `_Tpl_Helecho_Jardinera_Cubica` -> `_Tpl_Jardinera_Cubica_Fern_Mesh` (comparte `Mesh_M4_Shared_ph_fern`)
- Nunca desoculta `tree.002` dentro de `_Tpl_shrub_bush` (no altera otros arbustos del aeropuerto).
- Reutiliza `Jardinera_Cubica_Blanca_Arbusto` y `Jardinera_Cubica_Blanca_Arbusto_Base` en
  `01_Ext_Ala_Derecha_IUAC`, calculando `location` exacto en Local-B para centrar la copa
  en `(0.500, -0.700)` y asentar la base dentro de la tierra (`[0.420, 0.490]`).

Compatible con Blender 3.6 LTS + 4.5 LTS. Idempotente y con guardado atomico.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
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
PLANTER_NAME = "Jardinera_Cubica_Blanca_Torre"
SOIL_NAME = "Jardinera_Cubica_Blanca_Tierra"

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

SHRUB_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "Jardinera_Cubica_Blanca_Arbusto",
        "tpl_col": "_Tpl_Arbusto_Jardinera_Cubica",
        "tpl_obj": "_Tpl_Jardinera_Cubica_Bush_Mesh",
        "source_type": "OBJECT",
        "source_name": "tree.002",
        "scale": (0.50, 0.50, 0.78),
        "rot_z": 0.55,
        "target_xy": (0.500, -0.700),
        "target_min_z": 0.450,
    },
    {
        "name": "Jardinera_Cubica_Blanca_Arbusto_Base",
        "tpl_col": "_Tpl_Helecho_Jardinera_Cubica",
        "tpl_obj": "_Tpl_Jardinera_Cubica_Fern_Mesh",
        "source_type": "MESH",
        "source_name": "Mesh_M4_Shared_ph_fern",
        "scale": (0.72, 0.72, 0.90),
        "rot_z": 0.85,
        "target_xy": (0.500, -0.700),
        "target_min_z": 0.465,
    },
)


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Coloca arbusto frondoso + helecho en Jardinera_Cubica_Blanca_Torre.")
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


def _ensure_unlinked_template_col(col_name: str, obj_name: str, mesh_data: bpy.types.Mesh) -> tuple[bpy.types.Collection, bpy.types.Object]:
    col = bpy.data.collections.get(col_name)
    if col is None:
        col = bpy.data.collections.new(col_name)
    # Garantizar que NO este enlazada a scene.collection ni a otra coleccion
    for par in [bpy.context.scene.collection] + list(bpy.data.collections):
        if par != col and col.name in par.children:
            par.children.unlink(col)
    col.instance_offset = (0.0, 0.0, 0.0)
    col.hide_viewport = False
    col.hide_render = False

    ob = bpy.data.objects.get(obj_name)
    if ob is None:
        ob = bpy.data.objects.new(obj_name, mesh_data)
    elif ob.type != "MESH":
        raise RuntimeError(f"{obj_name} existe pero no es MESH ({ob.type})")
    else:
        ob.data = mesh_data

    ob.parent = None
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.location = (0.0, 0.0, 0.0)
    ob.rotation_mode = "XYZ"
    ob.rotation_euler = (0.0, 0.0, 0.0)
    ob.scale = (1.0, 1.0, 1.0)
    ob.hide_viewport = False
    ob.hide_render = False

    if ob.name not in col.objects:
        col.objects.link(ob)
    for c in list(ob.users_collection):
        if c != col:
            c.objects.unlink(ob)
    return col, ob


def _ensure_exclusive_collection(obj: bpy.types.Object, target_col: bpy.types.Collection) -> None:
    if obj.name not in target_col.objects:
        target_col.objects.link(obj)
    for col in list(obj.users_collection):
        if col != target_col:
            col.objects.unlink(obj)


def _compute_placement_from_mesh(mesh_data: bpy.types.Mesh, spec: dict[str, Any]) -> tuple[Vector, dict[str, Any]]:
    sx, sy, sz = spec["scale"]
    rot_m = Euler((0.0, 0.0, float(spec["rot_z"])), "XYZ").to_matrix()

    pts = []
    for v in mesh_data.vertices:
        q = rot_m @ Vector((v.co.x * sx, v.co.y * sy, v.co.z * sz))
        pts.append((q.x, q.y, q.z))
    arr = np.array(pts, dtype=np.float32)

    xs, ys, zs = arr[:, 0], arr[:, 1], arr[:, 2]
    cx_r = 0.5 * float(xs.min() + xs.max())
    cy_r = 0.5 * float(ys.min() + ys.max())
    min_z_r = float(zs.min())

    tx, ty = spec["target_xy"]
    tmin_z = float(spec["target_min_z"])
    loc = Vector((tx - cx_r, ty - cy_r, tmin_z - min_z_r))

    final_x = xs + loc.x
    final_y = ys + loc.y
    final_z = zs + loc.z
    area = float(sum(p.area for p in mesh_data.polygons)) * float(sx * sy)
    bounds = {
        "L_X": [round(float(final_x.min()), 4), round(float(final_x.max()), 4)],
        "L_Y": [round(float(final_y.min()), 4), round(float(final_y.max()), 4)],
        "L_Z": [round(float(final_z.min()), 4), round(float(final_z.max()), 4)],
        "p05_Z": round(float(np.percentile(final_z, 5)), 4),
        "p50_Z": round(float(np.percentile(final_z, 50)), 4),
        "center_XY": [
            round(0.5 * float(final_x.min() + final_x.max()), 4),
            round(0.5 * float(final_y.min() + final_y.max()), 4),
        ],
        "location_local": [round(loc.x, 4), round(loc.y, 4), round(loc.z, 4)],
        "polys": len(mesh_data.polygons),
        "approx_scaled_area_m2": round(area, 2),
    }
    return loc, bounds


def _save_atomic(path: Path) -> int:
    tmp = path.with_suffix(".tmp.blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp), compress=True)
    os.replace(str(tmp), str(path))
    return int(path.stat().st_size)


def main() -> int:
    args = _parse_args()
    scene = bpy.context.scene
    blend_path = Path(bpy.data.filepath) if bpy.data.filepath else None

    root = bpy.data.objects.get(ROOT_OBJ_NAME)
    ext_col = bpy.data.collections.get(EXT_COL_NAME)
    planter = bpy.data.objects.get(PLANTER_NAME)
    soil = bpy.data.objects.get(SOIL_NAME)
    for label, obj in (
        (ROOT_OBJ_NAME, root),
        (EXT_COL_NAME, ext_col),
        (PLANTER_NAME, planter),
        (SOIL_NAME, soil),
    ):
        if obj is None:
            raise RuntimeError(f"Falta elemento requerido: {label}")

    # Snapshot para asegurar que tree.002 en _Tpl_shrub_bush no cambia
    tree002 = bpy.data.objects.get("tree.002")
    tree002_hide_before = (bool(tree002.hide_viewport), bool(tree002.hide_render)) if tree002 else None

    mats_before = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    lights_before = sum(1 for o in bpy.data.objects if o.type == "LIGHT" and not o.hide_render)

    Rinv = root.matrix_world.inverted()
    soil_pts = [Rinv @ soil.matrix_world @ Vector(c) for c in soil.bound_box]
    soil_bounds = {
        "L_X": [round(min(p.x for p in soil_pts), 4), round(max(p.x for p in soil_pts), 4)],
        "L_Y": [round(min(p.y for p in soil_pts), 4), round(max(p.y for p in soil_pts), 4)],
        "L_Z": [round(min(p.z for p in soil_pts), 4), round(max(p.z for p in soil_pts), 4)],
    }

    placed: dict[str, Any] = {}
    for spec in SHRUB_SPECS:
        if spec["source_type"] == "OBJECT":
            src_obj = bpy.data.objects.get(spec["source_name"])
            if src_obj is None or src_obj.type != "MESH" or src_obj.data is None:
                raise RuntimeError(f"Objeto fuente faltante: {spec['source_name']}")
            mesh_data = src_obj.data
        else:
            mesh_data = bpy.data.meshes.get(spec["source_name"])
            if mesh_data is None:
                raise RuntimeError(f"Malla fuente faltante: {spec['source_name']}")

        tpl_col, tpl_obj = _ensure_unlinked_template_col(spec["tpl_col"], spec["tpl_obj"], mesh_data)
        loc, bounds = _compute_placement_from_mesh(mesh_data, spec)

        if not (soil_bounds["L_Z"][0] <= bounds["L_Z"][0] < soil_bounds["L_Z"][1]):
            raise RuntimeError(f"{spec['name']} min_z={bounds['L_Z'][0]} fuera de tierra {soil_bounds['L_Z']}")
        if bounds["L_X"][0] < 0.08:
            raise RuntimeError(f"{spec['name']} demasiado cerca de torre curva L_X[0]={bounds['L_X'][0]}")
        if bounds["L_Y"][1] > -0.15:
            raise RuntimeError(f"{spec['name']} demasiado cerca de pilar azul L_Y[1]={bounds['L_Y'][1]}")

        ob = bpy.data.objects.get(spec["name"])
        created = False
        if ob is None:
            ob = bpy.data.objects.new(spec["name"], None)
            created = True
        elif ob.type != "EMPTY":
            raise RuntimeError(f"{spec['name']} existe pero no es EMPTY ({ob.type})")

        ob.instance_type = "COLLECTION"
        ob.instance_collection = tpl_col
        ob.parent = root
        ob.matrix_parent_inverse = Matrix.Identity(4)
        ob.location = loc
        ob.rotation_mode = "XYZ"
        ob.rotation_euler = Euler((0.0, 0.0, float(spec["rot_z"])), "XYZ")
        ob.scale = Vector(spec["scale"])
        ob.hide_viewport = False
        ob.hide_render = False
        _ensure_exclusive_collection(ob, ext_col)

        placed[spec["name"]] = {
            "created": created,
            "tpl_col": tpl_col.name,
            "tpl_obj": tpl_obj.name,
            "shared_mesh": mesh_data.name,
            "scale": list(spec["scale"]),
            "rot_z": spec["rot_z"],
            "bounds": bounds,
            "cols": [c.name for c in ob.users_collection],
        }

    bpy.context.view_layer.update()

    # Validaciones estrictas
    tree002_hide_after = (bool(tree002.hide_viewport), bool(tree002.hide_render)) if tree002 else None
    if tree002_hide_before != tree002_hide_after:
        raise RuntimeError(f"tree.002 visibility alterada: {tree002_hide_before} -> {tree002_hide_after}")

    mats_after = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = {nm: {"before": mats_before[nm], "after": mats_after[nm]} for nm in LOCKED_MATERIALS if mats_before[nm] != mats_after[nm]}
    unpacked_file_images = sorted(
        im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None
    )
    lights_after = sum(1 for o in bpy.data.objects if o.type == "LIGHT" and not o.hide_render)

    sectores_mod = _load_sectores_mod()
    diag = sectores_mod.diagnosticar_sectores(scene, SECTORES_JSON)

    if locked_diffs:
        raise RuntimeError(f"Materiales bloqueados alterados: {list(locked_diffs.keys())}")
    if unpacked_file_images:
        raise RuntimeError(f"Imagenes FILE sin empaquetar: {unpacked_file_images}")
    if lights_after != lights_before:
        raise RuntimeError(f"Cantidad de luces cambio: {lights_before} -> {lights_after}")
    if diag["enlaces_duplicados"]:
        raise RuntimeError(f"enlaces_duplicados: {diag['enlaces_duplicados']}")
    own_tpls = {sp["tpl_col"] for sp in SHRUB_SPECS}
    own_unclassified = sorted(own_tpls.intersection(diag["colecciones_sin_clasificar_raiz"]))
    if own_unclassified:
        raise RuntimeError(f"Plantillas propias sin clasificar en raiz: {own_unclassified}")

    saved_bytes = 0
    if not args.dry_run and blend_path is not None:
        saved_bytes = _save_atomic(blend_path)

    report = {
        "blend": str(blend_path) if blend_path else "",
        "blender_version": bpy.app.version_string,
        "dry_run": args.dry_run,
        "soil_bounds": soil_bounds,
        "tree002_untouched_hide": tree002_hide_after,
        "placed": placed,
        "lights_before": lights_before,
        "lights_after": lights_after,
        "enlaces_duplicados": diag["enlaces_duplicados"],
        "colecciones_sin_clasificar_raiz": diag["colecciones_sin_clasificar_raiz"],
        "locked_materials_diffs": locked_diffs,
        "unpacked_file_images": unpacked_file_images,
        "saved_bytes": saved_bytes,
    }
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("ARBUSTO_JARDINERA_REPORT=" + json.dumps(report, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
