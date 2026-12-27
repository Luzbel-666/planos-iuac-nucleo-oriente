"""
scripts/realismo/sustituir_logo_iuac_hall_3d.py

Sustituye de forma 100% idempotente el logo plano `Mesh_5608` del Hall
Principal (PB Ala Este, muro Este `Mesh_679`, `AX=20.1590`) por una instancia
de colección del modelo 3D oficial empaquetado `_Tpl_logo_iuac_3d` (metal
cepillado PBR + separadores traseros de acero).

Uso:
  blender --background 10_MAESTRO_REALISMO_L4.blend --python-exit-code 1 \
    --python scripts/realismo/sustituir_logo_iuac_hall_3d.py -- \
    --output 10_MAESTRO_REALISMO_L4.blend \
    --report-json pb_logo_iuac_3d_report.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector

ANCHOR_NAME = "_Anchor_PB_Ala_Este_02B"
COL_PB_NAME = "PB_Ala_Este_02B_Integrada"
TPL_COL_NAME = "_Tpl_logo_iuac_3d"
FLAT_LOGO_NAME = "Mesh_5608"
NEW_INST_NAME = "PB_Hall_Logo_IUAC_3D"

WALL_X_FACE = 20.1590
SCALE = 0.98
TPL_REAR_Y = 0.0150
LOC_X = WALL_X_FACE - TPL_REAR_Y * SCALE  # 20.1443
LOC_Y = 12.250
LOC_Z = 2.130
ROT_Z = -math.pi * 0.5  # -90 deg: local -Y faces -X (Hall), local +Y rests on AX=20.1590


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True)
    ap.add_argument("--report-json", required=True)
    return ap.parse_args(argv)


def _col_is_linked_in_scene(col: bpy.types.Collection) -> bool:
    def walk(parent: bpy.types.Collection) -> bool:
        for ch in parent.children:
            if ch == col:
                return True
            if walk(ch):
                return True
        return False
    return walk(bpy.context.scene.collection)


def _remove_obj(name: str) -> bool:
    ob = bpy.data.objects.get(name)
    if ob is None:
        return False
    me = ob.data if ob.type == "MESH" else None
    bpy.data.objects.remove(ob, do_unlink=True)
    if me is not None and me.users == 0:
        bpy.data.meshes.remove(me)
    return True


def main() -> int:
    args = _parse_args()
    out_path = Path(args.output)
    report_path = Path(args.report_json)

    anchor = bpy.data.objects.get(ANCHOR_NAME)
    col_pb = bpy.data.collections.get(COL_PB_NAME)
    tpl_col = bpy.data.collections.get(TPL_COL_NAME)
    assert anchor is not None, f"Missing anchor {ANCHOR_NAME}"
    assert col_pb is not None, f"Missing collection {COL_PB_NAME}"
    assert tpl_col is not None, f"Missing template collection {TPL_COL_NAME}"
    assert not _col_is_linked_in_scene(tpl_col), f"Template {TPL_COL_NAME} must NOT be linked into scene hierarchy!"

    # 1. Remove flat legacy Mesh_5608 and any prior PB_Hall_Logo_IUAC_3D (idempotent)
    removed_flat = _remove_obj(FLAT_LOGO_NAME)
    removed_prev = _remove_obj(NEW_INST_NAME)

    # 2. Create collection instance empty parented to _Anchor_PB_Ala_Este_02B
    inst = bpy.data.objects.new(NEW_INST_NAME, None)
    inst.instance_type = "COLLECTION"
    inst.instance_collection = tpl_col
    col_pb.objects.link(inst)
    inst.parent = anchor
    inst.matrix_parent_inverse = Matrix.Identity(4)
    inst.location = (LOC_X, LOC_Y, LOC_Z)
    inst.rotation_euler = (0.0, 0.0, ROT_Z)
    inst.scale = (SCALE, SCALE, SCALE)

    bpy.context.view_layer.update()

    # 3. Compute exact instanced mesh bbox in _Anchor_PB_Ala_Este_02B local space
    inst_local_mat = Matrix.Translation((LOC_X, LOC_Y, LOC_Z)) @ Euler((0.0, 0.0, ROT_Z), "XYZ").to_matrix().to_4x4() @ Matrix.Scale(SCALE, 4)
    pts = []
    mesh_count = 0
    for ob in tpl_col.objects:
        if ob.type == "MESH" and ob.data and len(ob.data.vertices) > 0:
            mesh_count += 1
            m = inst_local_mat @ ob.matrix_world
            for v in ob.data.vertices:
                pts.append(m @ v.co)
    assert mesh_count > 0 and pts, "No mesh geometry inside template collection"

    bb = (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )

    # 4. Mandatory assertions
    assert bpy.data.objects.get(FLAT_LOGO_NAME) is None, f"{FLAT_LOGO_NAME} still exists!"
    assert inst.instance_collection is not None and inst.instance_collection.name == TPL_COL_NAME
    assert abs(bb[1] - WALL_X_FACE) <= 0.002, f"Logo rear standoffs not flush with wall AX={WALL_X_FACE}: max_x={bb[1]:.4f}"
    assert 20.090 <= bb[0] <= 20.105, f"Logo front protrusion unexpected: min_x={bb[0]:.4f}"
    assert bb[2] >= 11.150 and bb[3] <= 13.350, f"Logo Y out of range [11.15,13.35]: [{bb[2]:.4f},{bb[3]:.4f}]"
    assert bb[4] >= 1.400 and bb[5] <= 2.860, f"Logo Z out of range [1.40,2.86]: [{bb[4]:.4f},{bb[5]:.4f}]"

    neg_scales = [ob.name for ob in (inst,) if ob.scale.x < 0 or ob.scale.y < 0 or ob.scale.z < 0]
    unpacked = [im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None]
    assert len(neg_scales) == 0, f"Negative scales: {neg_scales}"
    assert len(unpacked) == 0, f"Unpacked images: {unpacked[:10]}"

    report = {
        "removed_flat_logo": removed_flat,
        "removed_prev_instance": removed_prev,
        "instance_name": inst.name,
        "template_collection": TPL_COL_NAME,
        "template_mesh_count": mesh_count,
        "location_anchor": [round(LOC_X, 4), round(LOC_Y, 4), round(LOC_Z, 4)],
        "rotation_deg": [0.0, 0.0, round(math.degrees(ROT_Z), 2)],
        "scale": [SCALE, SCALE, SCALE],
        "bbox_anchor": [round(v, 4) for v in bb],
        "width_m": round(bb[3] - bb[2], 4),
        "height_m": round(bb[5] - bb[4], 4),
        "relief_depth_m": round(bb[1] - bb[0], 4),
        "negative_scale_count": len(neg_scales),
        "unpacked_count": len(unpacked),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_path), compress=True)
    print(f"[LOGO_3D_OK] {json.dumps(report, ensure_ascii=False)}", flush=True)
    print(f"[LOGO_3D_SAVED] {out_path} ({out_path.stat().st_size} B)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
