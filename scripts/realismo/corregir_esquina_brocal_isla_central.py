#!/usr/bin/env python3
"""
scripts/realismo/corregir_esquina_brocal_isla_central.py

Corrige de forma idempotente el quiebre/muesca concava en la esquina NE de
`Isla_Central_Brocal` y `Isla_Central_Relleno` frente a `BAER_Columna_02` y
`Isla_Central_Cesped_NE` (reportado por el usuario en `C2_v7_2_aerea_golden_2k.png`).

Coordenadas locales de `INT_FINAL_Edificio_IUAC_Root`:
  - `Isla_Central_Brocal`:
      (-6.200, -26.800) -> (-5.580, -26.150)  (alinea v[41]->v[42]->v[43]->v[44])
      (-5.750, -23.700) -> (-5.760, -23.850)  (chaflan convexo hacia v[45])
  - `Isla_Central_Relleno`:
      (-6.439, -27.020) -> (-5.860, -26.200)  (mantiene ~0.28 m de brocal uniforme)
      (-6.020, -23.930) -> (-6.040, -24.080)

Uso:
  python scripts/realismo/corregir_esquina_brocal_isla_central.py \\
    --input escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \\
    --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin  # noqa: E402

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

# Mapa (objeto -> lista de ((old_x, old_y), (new_x, new_y))) en coords locales de INT_FINAL_Edificio_IUAC_Root
FIX_TARGETS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "Isla_Central_Brocal": [
        ((-6.200, -26.800), (-5.580, -26.150)),
        ((-5.750, -23.700), (-5.760, -23.850)),
    ],
    "Isla_Central_Relleno": [
        ((-6.439, -27.020), (-5.860, -26.200)),
        ((-6.020, -23.930), (-6.040, -24.080)),
    ],
}
TOL_2D_M = 0.08


def _snapshot_mat_sig(mat: Any) -> str:
    if mat is None or not mat.use_nodes or not mat.node_tree:
        return "MISSING"
    nt = mat.node_tree
    nodes = sorted(
        (n.name, n.bl_idname, getattr(getattr(n, "image", None), "name", None))
        for n in nt.nodes
    )
    links = sorted(
        (lk.from_node.name, lk.from_socket.name, lk.to_node.name, lk.to_socket.name)
        for lk in nt.links
    )
    return json.dumps({"nodes": nodes, "links": links}, sort_keys=True)


def _mat_matrix_flat(obj: Any) -> list[float] | None:
    if obj is None:
        return None
    return [float(v) for row in obj.matrix_world for v in row]


def _run_in_blender(args: argparse.Namespace) -> int:
    import bmesh
    import bpy
    from mathutils import Vector

    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None, "Falta INT_FINAL_Edificio_IUAC_Root"
    pistas = bpy.data.objects.get("SVBC_Pistas_15_33_y_02_20")
    assert pistas is not None, "Falta SVBC_Pistas_15_33_y_02_20"

    locked_before = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    mw_iuac_before = _mat_matrix_flat(root)
    mw_pistas_before = _mat_matrix_flat(pistas)

    root_mw = root.matrix_world.copy()
    root_mwi = root_mw.inverted()
    out_path = Path(args.output).resolve()

    summary: dict[str, Any] = {}
    for obj_name, pairs in FIX_TARGETS.items():
        obj = bpy.data.objects.get(obj_name)
        assert obj is not None and obj.type == "MESH", f"Falta malla: {obj_name}"
        mw = obj.matrix_world.copy()
        mwi = mw.inverted()
        me = obj.data

        obj_log: list[dict[str, Any]] = []
        for (old_x, old_y), (new_x, new_y) in pairs:
            # Idempotencia: detectar si ya fue movido previamente a (new_x, new_y)
            already = [
                v for v in me.vertices
                if math.hypot((root_mwi @ (mw @ v.co)).x - new_x, (root_mwi @ (mw @ v.co)).y - new_y) < 0.02
            ]
            matched = [
                v for v in me.vertices
                if math.hypot((root_mwi @ (mw @ v.co)).x - old_x, (root_mwi @ (mw @ v.co)).y - old_y) < TOL_2D_M
            ]
            if len(already) == 2 and len(matched) == 0:
                obj_log.append({"old": [old_x, old_y], "new": [new_x, new_y], "status": "already_fixed", "count": 2})
                continue
            assert len(matched) == 2, (
                f"{obj_name}: se esperaban exactamente 2 vertices cerca de ({old_x}, {old_y}) "
                f"(tol={TOL_2D_M} m), encontrados={len(matched)} (already={len(already)})"
            )
            for v in matched:
                pl = root_mwi @ (mw @ v.co)
                # Preservar Z local exacta para muros perfectamente verticales a plomo
                v.co = mwi @ (root_mw @ Vector((new_x, new_y, pl.z)))
            obj_log.append({"old": [old_x, old_y], "new": [new_x, new_y], "status": "moved", "count": len(matched)})

        # Recalcular normales externas y verificar 0 caras superiores mirando a -Z
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.normal_update()
        bad_top = 0
        rot_3x3 = mw.to_3x3()
        for f in bm.faces:
            cz = (mw @ f.calc_center_median()).z
            wnz = (rot_3x3 @ f.normal).normalized().z
            if cz > 0.08 and wnz < -0.25:
                bad_top += 1
        assert bad_top == 0, f"{obj_name}: {bad_top} caras superiores con normal -Z!"
        bm.to_mesh(me)
        bm.free()
        me.update()
        summary[obj_name] = {"edits": obj_log, "bad_top_normals": bad_top}

    # Aserciones de integridad globales
    locked_after = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = [nm for nm in LOCKED_MATERIALS if locked_before[nm] != locked_after[nm]]
    assert not locked_diffs, f"LOCKED_MATERIALS_MODIFIED: {locked_diffs}"

    d_iuac = max((abs(a - b) for a, b in zip(mw_iuac_before or [], _mat_matrix_flat(root) or [])), default=0.0)
    d_pistas = max((abs(a - b) for a, b in zip(mw_pistas_before or [], _mat_matrix_flat(pistas) or [])), default=0.0)
    assert max(d_iuac, d_pistas) < 1e-6, f"ANCHOR_MOVED: iuac={d_iuac} pistas={d_pistas}"

    baer_mat = bpy.data.materials.get("Ext_Acera_Concreto_Losas_BAER_1022")
    assert baer_mat and baer_mat.use_nodes and baer_mat.node_tree.nodes.get("BAER_Losas_Brick_Map_1022"), (
        "Falta BAER_Losas_Brick_Map_1022"
    )
    isla_z = {
        o.name: round(max((o.matrix_world @ Vector(c)).z for c in o.bound_box), 4)
        for o in bpy.data.objects
        if o.name.startswith("Isla_Central_Cesped") and o.type == "MESH"
    }
    assert all(abs(z - 0.1400) < 0.005 for z in isla_z.values()), f"ISLA_Z_BAD: {isla_z}"

    unpacked = [
        im.name for im in bpy.data.images
        if im.name not in ("Render Result", "Viewer Node") and im.source == "FILE" and im.packed_file is None
    ]
    assert not unpacked, f"UNPACKED_IMAGES: {unpacked[:10]}"

    saved = safe_save_blend(bpy, out_path, compress=True)
    print(
        f"[FIX_BROCAL_NE] OK saved={saved.name} ({saved.stat().st_size / 1048576.0:.2f} MB) | "
        f"{json.dumps(summary, ensure_ascii=False)}",
        flush=True,
    )
    return 0


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Corrige esquina NE de Isla_Central_Brocal/Relleno (Blender 3.6.23 LTS)")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--blender-bin", default="")
    p.add_argument("--in-blender", action="store_true")
    return p.parse_args(argv)


def main() -> int:
    args = _parse_args()
    if args.in_blender:
        return _run_in_blender(args)

    blender_bin = resolve_blender_bin(args.blender_bin or None, version="3.6")
    if not blender_bin.is_file():
        raise FileNotFoundError(f"Blender 3.6 no encontrado en: {blender_bin}")
    cmd = [
        str(blender_bin),
        "-b",
        "--factory-startup",
        str(Path(args.input).resolve()),
        "--python-exit-code",
        "1",
        "--python",
        str(Path(__file__).resolve()),
        "--",
        "--in-blender",
        "--input",
        str(Path(args.input).resolve()),
        "--output",
        str(Path(args.output).resolve()),
    ]
    res = subprocess.run(cmd)
    return int(res.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
