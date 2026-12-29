"""Elimina exclusivamente los 7 topes de rueda de concreto (`Estac_Topes_Rueda_Concreto`)
ubicados en los puestos de estacionamiento justo frente a la entrada de PB Ala Este
(`L_Y = [-4.23, -4.07]`, `L_X` alineados con `Estac_Linea_IUAC_001..009`), conservando
intactos los 28 topes del estacionamiento sur (`L_Y ≈ -22.65` y `-30.35`).

Garantias:
- Idempotente (si ya solo quedan los 28 topes sur, no altera la malla).
- No modifica materiales bloqueados, luces ni imagenes empaquetadas.
- Guardado atomico `.tmp.blend` -> `os.replace(..., compress=True)` (salvo `--dry-run`).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import deque
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Vector

ROOT_OBJ_NAME = "INT_FINAL_Edificio_IUAC_Root"
TOPES_OBJ_NAME = "Estac_Topes_Rueda_Concreto"
FRONT_ROW_Y_THRESHOLD = -10.0
EXPECTED_SOUTH_ISLANDS = 28

FRONT_STOP_CENTERS_X: tuple[float, ...] = (3.60, 13.60, 16.40, 19.20, 22.00, 24.80, 27.60)
FRONT_STOP_CENTER_Y = -4.15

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


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(
        description="Quita los 7 topes de estacionamiento frente a la entrada de PB Ala Este."
    )
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", type=str, default="")
    return ap.parse_args(argv)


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


def _save_atomic(path: Path) -> int:
    tmp = path.with_suffix(".tmp.blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp), compress=True)
    os.replace(str(tmp), str(path))
    return int(path.stat().st_size)


def _find_islands(bm: bmesh.types.BMesh) -> list[list[bmesh.types.BMVert]]:
    visited: set[int] = set()
    islands: list[list[bmesh.types.BMVert]] = []
    bm.verts.ensure_lookup_table()
    for v in bm.verts:
        if v.index in visited:
            continue
        comp: list[bmesh.types.BMVert] = []
        q = deque([v])
        visited.add(v.index)
        while q:
            cur = q.popleft()
            comp.append(cur)
            for e in cur.link_edges:
                oth = e.other_vert(cur)
                if oth.index not in visited:
                    visited.add(oth.index)
                    q.append(oth)
        islands.append(comp)
    return islands


def main() -> int:
    args = _parse_args()
    scene = bpy.context.scene
    blend_path = Path(bpy.data.filepath) if bpy.data.filepath else None

    root = bpy.data.objects.get(ROOT_OBJ_NAME)
    ob = bpy.data.objects.get(TOPES_OBJ_NAME)
    if root is None or ob is None or ob.type != "MESH" or ob.data is None:
        raise RuntimeError(f"Faltan objetos requeridos: {ROOT_OBJ_NAME} / {TOPES_OBJ_NAME}")

    R = root.matrix_world.copy()
    Rinv = R.inverted()
    to_b = Rinv @ ob.matrix_world

    mats_before = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    lights_before = sum(1 for o in bpy.data.objects if o.type == "LIGHT" and not o.hide_render)

    bm = bmesh.new()
    bm.from_mesh(ob.data)
    islands = _find_islands(bm)

    removed_info: list[dict[str, Any]] = []
    to_delete: list[bmesh.types.BMVert] = []
    kept_count = 0
    for comp in islands:
        pts = [to_b @ v.co for v in comp]
        xs = [p.x for p in pts]
        ys = [p.y for p in pts]
        zs = [p.z for p in pts]
        if max(ys) > FRONT_ROW_Y_THRESHOLD:
            removed_info.append({
                "L_X": [round(min(xs), 3), round(max(xs), 3)],
                "L_Y": [round(min(ys), 3), round(max(ys), 3)],
                "L_Z": [round(min(zs), 3), round(max(zs), 3)],
            })
            to_delete.extend(comp)
        else:
            kept_count += 1

    if kept_count != EXPECTED_SOUTH_ISLANDS:
        bm.free()
        raise RuntimeError(
            f"Cantidad inesperada de topes sur conservados: {kept_count} (esperado {EXPECTED_SOUTH_ISLANDS})"
        )

    changed = bool(to_delete)
    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="VERTS")
        bm.normal_update()
        bm.to_mesh(ob.data)
        ob.data.update()
    bm.free()

    # Verificar raycasts en los 7 antiguos centros (desde L_Z = 0.05 hacia abajo para evitar techos de autos)
    vl = scene.view_layers.get("VL_Exterior_Aereo_50km")
    if vl is not None and bpy.context.window is not None:
        bpy.context.window.view_layer = vl
        vl.update()
    deps = bpy.context.evaluated_depsgraph_get()
    ray_hits: dict[str, str] = {}
    bad_hits: list[str] = []
    for xl in FRONT_STOP_CENTERS_X:
        ok, loc, _n, _idx, hit_ob, _m = scene.ray_cast(
            deps, R @ Vector((xl, FRONT_STOP_CENTER_Y, 0.05)), Vector((0, 0, -1)), distance=0.50
        )
        hl = Rinv @ loc if ok else Vector((0, 0, -99))
        desc = f"{hit_ob.name if ok else 'MISS'}@{hl.z:.3f}"
        ray_hits[f"X={xl:.2f}"] = desc
        if ok and hit_ob.name == TOPES_OBJ_NAME:
            bad_hits.append(f"X={xl:.2f} -> {desc}")

    if bad_hits:
        raise RuntimeError(f"Aun impacta {TOPES_OBJ_NAME} en fila frontal: {bad_hits}")

    mats_after = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = [nm for nm in LOCKED_MATERIALS if mats_before[nm] != mats_after[nm]]
    if locked_diffs:
        raise RuntimeError(f"Materiales bloqueados alterados: {locked_diffs}")

    unpacked = sorted(im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None)
    if unpacked:
        raise RuntimeError(f"Imagenes FILE sin empaquetar: {unpacked}")

    lights_after = sum(1 for o in bpy.data.objects if o.type == "LIGHT" and not o.hide_render)
    if lights_after != lights_before:
        raise RuntimeError(f"Cantidad de luces cambio: {lights_before} -> {lights_after}")

    saved_bytes = 0
    if not args.dry_run and changed and blend_path is not None:
        saved_bytes = _save_atomic(blend_path)

    report = {
        "status": "OK",
        "dry_run": bool(args.dry_run),
        "changed": changed,
        "saved_bytes": saved_bytes,
        "removed_front_count": len(removed_info),
        "kept_south_count": kept_count,
        "verts_after": len(ob.data.vertices),
        "polys_after": len(ob.data.polygons),
        "removed_islands": sorted(removed_info, key=lambda d: d["L_X"][0]),
        "ray_hits_at_z005": ray_hits,
        "lights_renderable": lights_after,
        "locked_material_diffs": locked_diffs,
        "unpacked_file_images": unpacked,
    }
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("TOPES_PB_ESTE_REPORT=" + json.dumps(report, indent=2, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
