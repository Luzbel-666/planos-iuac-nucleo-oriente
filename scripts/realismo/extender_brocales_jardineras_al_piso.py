"""Extiende hasta el piso (asfalto, L_Z=-0.140) los brocales amarillos de ambas jardineras
frontales del ala derecha (`Jardinera_Real_IUAC_Izq_Brocal_*` y
`Jardinera_Real_IUAC_Der_Franja_Brocal_*`), con separacion anti-Z-fighting de 5 mm frente
a las caras coplanares de `Acera_Frontal_IUAC`.

Garantias:
- Idempotente (seguro al re-ejecutar), Blender 3.6 LTS + 4.5 LTS.
- Conserva exactamente `v=24, p=26` y los vertices superiores (`L_Z = 0.23, 0.24`).
- No modifica `Acera_Frontal_IUAC`, `Amarillo_Brocal_Vial`, materiales bloqueados ni luces.
- Guardado atomico `.tmp.blend` -> `os.replace(..., compress=True)` (salvo `--dry-run`).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector

ROOT_OBJ_NAME = "INT_FINAL_Edificio_IUAC_Root"

CURB_NAMES: tuple[str, ...] = (
    "Jardinera_Real_IUAC_Izq_Brocal_S",
    "Jardinera_Real_IUAC_Izq_Brocal_O",
    "Jardinera_Real_IUAC_Izq_Brocal_E",
    "Jardinera_Real_IUAC_Izq_Brocal_N",
    "Jardinera_Real_IUAC_Der_Franja_Brocal_S",
    "Jardinera_Real_IUAC_Der_Franja_Brocal_O",
    "Jardinera_Real_IUAC_Der_Franja_Brocal_E",
    "Jardinera_Real_IUAC_Der_Franja_Brocal_N",
)

SOUTH_FLUSH_CURBS = {
    "Jardinera_Real_IUAC_Izq_Brocal_S",
    "Jardinera_Real_IUAC_Der_Franja_Brocal_S",
}

WEST_FLUSH_CURBS = {
    "Jardinera_Real_IUAC_Izq_Brocal_O",
    "Jardinera_Real_IUAC_Izq_Brocal_S",
    "Jardinera_Real_IUAC_Izq_Brocal_N",
}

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
    ap = argparse.ArgumentParser(description="Extiende brocales amarillos de jardineras frontales hasta el asfalto.")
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


def main() -> int:
    args = _parse_args()
    scene = bpy.context.scene
    blend_path = Path(bpy.data.filepath) if bpy.data.filepath else None

    root = bpy.data.objects.get(ROOT_OBJ_NAME)
    if root is None:
        raise RuntimeError(f"Falta objeto raiz: {ROOT_OBJ_NAME}")
    R = root.matrix_world.copy()
    Rinv = R.inverted()

    mats_before = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    lights_before = sum(1 for o in bpy.data.objects if o.type == "LIGHT" and not o.hide_render)

    curb_reports: dict[str, Any] = {}
    for nm in CURB_NAMES:
        ob = bpy.data.objects.get(nm)
        if ob is None or ob.type != "MESH" or ob.data is None:
            raise RuntimeError(f"Falta brocal requerido: {nm}")
        v0, p0 = len(ob.data.vertices), len(ob.data.polygons)
        mw = ob.matrix_world.copy()
        mwinv = mw.inverted()

        moved = 0
        for v in ob.data.vertices:
            p = Rinv @ (mw @ v.co)
            nx, ny, nz = p.x, p.y, p.z

            # Extension vertical idempotente hasta asfalto (-0.1450) con bisel de 1 cm (-0.1350)
            if p.z < -0.1400:
                nz = -0.1450
            elif -0.1400 <= p.z < -0.1000:
                nz = -0.1350
            elif p.z < 0.0050:
                nz = -0.1450
            elif 0.0050 <= p.z < 0.0500:
                nz = -0.1350

            # Separacion anti-Z-fighting 5 mm en cara Sur coplanar con Acera_Frontal_IUAC (L_Y=-2.0500)
            if nm in SOUTH_FLUSH_CURBS:
                if p.y < -2.0475:
                    ny = -2.0550
                elif -2.0475 <= p.y < -2.0200:
                    ny = -2.0450

            # Separacion anti-Z-fighting 5 mm en cara Oeste coplanar con Acera_Frontal_IUAC (L_X=3.6000)
            if nm in WEST_FLUSH_CURBS:
                if p.x < 3.6025:
                    nx = 3.5950
                elif 3.6025 <= p.x < 3.6300:
                    nx = 3.6050

            if abs(nx - p.x) > 1e-6 or abs(ny - p.y) > 1e-6 or abs(nz - p.z) > 1e-6:
                v.co = mwinv @ (R @ Vector((nx, ny, nz)))
                moved += 1

        ob.data.update()
        v1, p1 = len(ob.data.vertices), len(ob.data.polygons)
        if (v0, p0) != (v1, p1):
            raise RuntimeError(f"Conteo de topologia cambio en {nm}: {(v0, p0)} -> {(v1, p1)}")

        pts_l = [Rinv @ (mw @ v.co) for v in ob.data.vertices]
        lx = [round(p.x, 4) for p in pts_l]
        ly = [round(p.y, 4) for p in pts_l]
        lz = [round(p.z, 4) for p in pts_l]
        assert min(lz) == -0.145 and max(lz) == 0.24, f"{nm} L_Z inesperado: [{min(lz)}, {max(lz)}]"
        if nm in SOUTH_FLUSH_CURBS:
            assert min(ly) == -2.055, f"{nm} L_Y[0] inesperado: {min(ly)}"
        if nm in WEST_FLUSH_CURBS:
            assert min(lx) == 3.595, f"{nm} L_X[0] inesperado: {min(lx)}"

        curb_reports[nm] = {
            "verts": v1,
            "polys": p1,
            "moved_verts": moved,
            "L_X": [min(lx), max(lx)],
            "L_Y": [min(ly), max(ly)],
            "L_Z": [min(lz), max(lz)],
        }

    # Validacion de raycasts frontales y lateral Oeste a mitad de la antigua franja gris (L_Z=-0.07)
    vl = scene.view_layers.get("VL_Exterior_Aereo_50km")
    if vl is None:
        raise RuntimeError("Falta ViewLayer VL_Exterior_Aereo_50km")
    prev_vl = bpy.context.window.view_layer if bpy.context.window else None
    if bpy.context.window:
        bpy.context.window.view_layer = vl
    vl.update()
    deps = bpy.context.evaluated_depsgraph_get()

    ray_checks: dict[str, Any] = {}
    ray_failures: list[str] = []
    try:
        for xl in (4.0, 5.4, 7.0, 10.2, 12.0, 20.0, 30.0):
            ow = R @ Vector((xl, -3.0, -0.07))
            tw = R @ Vector((xl, -1.90, -0.07))
            ok, hit, _n, idx, obj, _m = scene.ray_cast(deps, ow, (tw - ow).normalized(), distance=2.0)
            mname = (
                obj.data.materials[obj.data.polygons[idx].material_index].name
                if (ok and obj.type == "MESH" and obj.data and obj.data.materials and idx < len(obj.data.polygons))
                else "NONE"
            )
            hl = Rinv @ hit if ok else None
            key = f"front_X={xl:.1f}"
            ray_checks[key] = {
                "obj": obj.name if ok else "MISS",
                "mat": mname,
                "local": [round(hl.x, 4), round(hl.y, 4), round(hl.z, 4)] if hl else None,
            }
            if not (ok and obj.name.startswith("Jardinera_Real_IUAC_") and "_Brocal_" in obj.name and mname == "Amarillo_Brocal_Vial"):
                ray_failures.append(f"{key} -> {ray_checks[key]}")

        # Raycast lateral Oeste
        ow = R @ Vector((3.50, -1.0, -0.07))
        tw = R @ Vector((3.70, -1.0, -0.07))
        ok, hit, _n, idx, obj, _m = scene.ray_cast(deps, ow, (tw - ow).normalized(), distance=0.5)
        mname = (
            obj.data.materials[obj.data.polygons[idx].material_index].name
            if (ok and obj.type == "MESH" and obj.data and obj.data.materials and idx < len(obj.data.polygons))
            else "NONE"
        )
        hl = Rinv @ hit if ok else None
        ray_checks["west_Y=-1.0"] = {
            "obj": obj.name if ok else "MISS",
            "mat": mname,
            "local": [round(hl.x, 4), round(hl.y, 4), round(hl.z, 4)] if hl else None,
        }
        if not (ok and obj.name == "Jardinera_Real_IUAC_Izq_Brocal_O" and mname == "Amarillo_Brocal_Vial"):
            ray_failures.append(f"west_Y=-1.0 -> {ray_checks['west_Y=-1.0']}")
    finally:
        if bpy.context.window and prev_vl is not None:
            bpy.context.window.view_layer = prev_vl

    mats_after = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = {nm: {"before": mats_before[nm], "after": mats_after[nm]} for nm in LOCKED_MATERIALS if mats_before[nm] != mats_after[nm]}
    unpacked_file_images = sorted(
        im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None
    )
    lights_after = sum(1 for o in bpy.data.objects if o.type == "LIGHT" and not o.hide_render)

    if ray_failures:
        raise RuntimeError(f"Fallaron raycasts de brocales amarillos: {ray_failures}")
    if locked_diffs:
        raise RuntimeError(f"Materiales bloqueados alterados: {list(locked_diffs.keys())}")
    if unpacked_file_images:
        raise RuntimeError(f"Imagenes FILE sin empaquetar: {unpacked_file_images}")
    if lights_after != lights_before:
        raise RuntimeError(f"Cantidad de luces cambio: {lights_before} -> {lights_after}")

    saved_bytes = 0
    if not args.dry_run and blend_path is not None:
        saved_bytes = _save_atomic(blend_path)

    report = {
        "blend": str(blend_path) if blend_path else "",
        "blender_version": bpy.app.version_string,
        "dry_run": args.dry_run,
        "curbs": curb_reports,
        "ray_checks": ray_checks,
        "lights_before": lights_before,
        "lights_after": lights_after,
        "locked_materials_diffs": locked_diffs,
        "unpacked_file_images": unpacked_file_images,
        "saved_bytes": saved_bytes,
    }
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("BROCALES_AL_PISO_REPORT=" + json.dumps(report, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
