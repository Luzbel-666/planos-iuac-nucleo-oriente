"""
scripts/realismo/corregir_rampa_hall_pb_este.py

Corrige de forma 100% idempotente la rampa de discapacitados y los escalones
largos en el Hall Principal de PB Ala Este (`PB_Ala_Este_02B_Integrada` ->
`Pisos_Gradas_Rampa`) dentro de `10_MAESTRO_REALISMO_L4.blend`:

  - Elimina el barandal inexistente (`Mesh_51`..`Mesh_55`, confirmado en fotos
    reales `76.png` y `34.png`).
  - Estrecha la rampa (`Mesh_48`) a ancho libre exacto 1.20 m pegada al muro
    Este: `X[22.401, 23.690]` (cara interior muro Este `X=23.599` -> 1.198 m),
    manteniendo pendiente `Y[12.940..14.940]`, `Z=0.240 -> 0.002`.
  - Ajusta bandas de remate `Mesh_49` y `Mesh_50` a `X[22.430, 23.570]`.
  - Ensancha los escalones largos `Mesh_45`, `Mesh_46`, `Mesh_47` hasta
    `X[18.940, 22.400]` (cubriendo todo el ancho restante hasta muro Oeste).
  - Crea/actualiza el rellano superior `PB_Hall_Piso_Rampa_Infill` en
    `X[21.440, 22.400]`, `Y[12.940, 13.940]`, `Z[0.000, 0.240]`.

Uso:
  blender --background 10_MAESTRO_REALISMO_L4.blend --python-exit-code 1 \
    --python scripts/realismo/corregir_rampa_hall_pb_este.py -- \
    --output 10_MAESTRO_REALISMO_L4.blend \
    --report-json pb_hall_rampa_report.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT_NAME = "INT_FINAL_Edificio_IUAC_Root"
PGR_NAME = "Pisos_Gradas_Rampa"
COL_PB_NAME = "PB_Ala_Este_02B_Integrada"
MAT_FLOOR_NAME = "Bano_Piso_Granito_Gris.002"
MAT_STRIP_NAME = "Material_40"

RAILING_NAMES = ("Mesh_51", "Mesh_52", "Mesh_53", "Mesh_54", "Mesh_55")
INFILL_NAME = "PB_Hall_Piso_Rampa_Infill"

X_WALL_W_STRUCT = 18.940
X_WALL_W_FACE = 19.015
X_SPLIT = 22.400
X_RAMP_MIN = 22.401  # 1 mm gap prevents coplanar Z-fighting with steps/infill
X_WALL_E_FACE = 23.599
X_WALL_E_STRUCT = 23.690

UV_OX = 3.44
UV_OY = 0.44
UV_SCALE = 1.05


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


def _ensure_child_obj(name: str, col: bpy.types.Collection, parent: bpy.types.Object) -> bpy.types.Object:
    ob = bpy.data.objects.get(name)
    if ob is None:
        me = bpy.data.meshes.new(name + "_Mesh")
        ob = bpy.data.objects.new(name, me)
        col.objects.link(ob)
    elif ob.name not in col.objects:
        col.objects.link(ob)
    ob.parent = parent
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.location = (0.0, 0.0, 0.0)
    ob.rotation_euler = (0.0, 0.0, 0.0)
    ob.scale = (1.0, 1.0, 1.0)
    return ob


def _assign_uvs_and_finalize(
    ob: bpy.types.Object,
    bm: bmesh.types.BMesh,
    to_pgr: Matrix,
    mat: bpy.types.Material,
    uv_world: bool,
) -> None:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.verify()

    # Compute UVs in building-local space BEFORE transforming verts into pgr space
    for f in bm.faces:
        n = f.normal
        if uv_world:
            if abs(n.z) > 0.5:
                for lp in f.loops:
                    co = lp.vert.co
                    lp[uv_layer].uv = ((co.x - UV_OX) / UV_SCALE, (co.y - UV_OY) / UV_SCALE)
            elif abs(n.x) > 0.5:
                for lp in f.loops:
                    co = lp.vert.co
                    lp[uv_layer].uv = ((co.y - UV_OY) / UV_SCALE, co.z / UV_SCALE)
            else:
                for lp in f.loops:
                    co = lp.vert.co
                    lp[uv_layer].uv = ((co.x - UV_OX) / UV_SCALE, co.z / UV_SCALE)
        else:
            # Simple [0..1] planar UVs per face for flat trim strips
            coords = [lp.vert.co for lp in f.loops]
            xs = [c.x for c in coords]
            ys = [c.y for c in coords]
            zs = [c.z for c in coords]
            dx = max(xs) - min(xs)
            dy = max(ys) - min(ys)
            dz = max(zs) - min(zs)
            for lp in f.loops:
                c = lp.vert.co
                if abs(n.z) > 0.5:
                    u = (c.x - min(xs)) / dx if dx > 1e-6 else 0.0
                    v = (c.y - min(ys)) / dy if dy > 1e-6 else 0.0
                elif abs(n.x) > 0.5:
                    u = (c.y - min(ys)) / dy if dy > 1e-6 else 0.0
                    v = (c.z - min(zs)) / dz if dz > 1e-6 else 0.0
                else:
                    u = (c.x - min(xs)) / dx if dx > 1e-6 else 0.0
                    v = (c.z - min(zs)) / dz if dz > 1e-6 else 0.0
                lp[uv_layer].uv = (u, v)

    bmesh.ops.transform(bm, matrix=to_pgr, verts=bm.verts)
    bm.to_mesh(ob.data)
    bm.free()

    ob.data.materials.clear()
    ob.data.materials.append(mat)
    ob.data.update()


def _write_box(
    ob: bpy.types.Object,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    to_pgr: Matrix,
    mat: bpy.types.Material,
    uv_world: bool = True,
) -> None:
    bm = bmesh.new()
    v000 = bm.verts.new((x0, y0, z0))
    v100 = bm.verts.new((x1, y0, z0))
    v110 = bm.verts.new((x1, y1, z0))
    v010 = bm.verts.new((x0, y1, z0))
    v001 = bm.verts.new((x0, y0, z1))
    v101 = bm.verts.new((x1, y0, z1))
    v111 = bm.verts.new((x1, y1, z1))
    v011 = bm.verts.new((x0, y1, z1))
    bm.faces.new((v000, v010, v110, v100))  # bottom (-Z)
    bm.faces.new((v001, v101, v111, v011))  # top (+Z)
    bm.faces.new((v000, v100, v101, v001))  # south (-Y)
    bm.faces.new((v010, v011, v111, v110))  # north (+Y)
    bm.faces.new((v000, v001, v011, v010))  # west (-X)
    bm.faces.new((v100, v110, v111, v101))  # east (+X)
    _assign_uvs_and_finalize(ob, bm, to_pgr, mat, uv_world=uv_world)


def _write_ramp(
    ob: bpy.types.Object,
    x0: float,
    x1: float,
    y_top: float,
    y_bot: float,
    z_base: float,
    z_top: float,
    z_toe: float,
    to_pgr: Matrix,
    mat: bpy.types.Material,
) -> None:
    bm = bmesh.new()
    # At y_top (12.940): z in [z_base, z_top]. At y_bot (14.940): z in [z_base, z_toe].
    v000 = bm.verts.new((x0, y_top, z_base))
    v100 = bm.verts.new((x1, y_top, z_base))
    v110 = bm.verts.new((x1, y_bot, z_base))
    v010 = bm.verts.new((x0, y_bot, z_base))
    v001 = bm.verts.new((x0, y_top, z_top))
    v101 = bm.verts.new((x1, y_top, z_top))
    v111 = bm.verts.new((x1, y_bot, z_toe))
    v011 = bm.verts.new((x0, y_bot, z_toe))
    bm.faces.new((v000, v010, v110, v100))  # bottom (-Z)
    bm.faces.new((v001, v101, v111, v011))  # sloped top (+Z/+Y)
    bm.faces.new((v000, v100, v101, v001))  # south tall face (-Y)
    bm.faces.new((v010, v011, v111, v110))  # north toe face (+Y)
    bm.faces.new((v000, v001, v011, v010))  # west triangle/quad (-X)
    bm.faces.new((v100, v110, v111, v101))  # east triangle/quad (+X)
    _assign_uvs_and_finalize(ob, bm, to_pgr, mat, uv_world=True)


def _bldg_bbox(ob: bpy.types.Object, Ri: Matrix) -> tuple[float, float, float, float, float, float]:
    pts = [Ri @ (ob.matrix_world @ v.co) for v in ob.data.vertices]
    return (
        min(p.x for p in pts),
        max(p.x for p in pts),
        min(p.y for p in pts),
        max(p.y for p in pts),
        min(p.z for p in pts),
        max(p.z for p in pts),
    )


def _check_box(name: str, got: tuple[float, ...], exp: tuple[float, ...], tol: float = 0.005) -> None:
    for lbl, g, e in zip(("x0", "x1", "y0", "y1", "z0", "z1"), got, exp):
        assert abs(g - e) <= tol, f"{name} {lbl} mismatch: got={g:.4f} exp={e:.4f} (tol={tol})"


def main() -> int:
    args = _parse_args()
    out_path = Path(args.output)
    report_path = Path(args.report_json)

    root = bpy.data.objects.get(ROOT_NAME)
    pgr = bpy.data.objects.get(PGR_NAME)
    col_pb = bpy.data.collections.get(COL_PB_NAME)
    mat_floor = bpy.data.materials.get(MAT_FLOOR_NAME)
    mat_strip = bpy.data.materials.get(MAT_STRIP_NAME)
    assert all(x is not None for x in (root, pgr, col_pb, mat_floor, mat_strip)), "Missing required scene objects/materials"

    R = root.matrix_world.copy()
    Ri = R.inverted()
    M_pgr_inv = pgr.matrix_world.inverted()
    to_pgr = M_pgr_inv @ R

    # 1. Remove nonexistent railing (Mesh_51..Mesh_55)
    removed_railings = []
    for rn in RAILING_NAMES:
        ob = bpy.data.objects.get(rn)
        if ob is not None:
            me = ob.data
            bpy.data.objects.remove(ob, do_unlink=True)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)
            removed_railings.append(rn)

    # 2. Rebuild long steps (Mesh_45, Mesh_46, Mesh_47) spanning X[18.940, 22.400]
    m45 = _ensure_child_obj("Mesh_45", col_pb, pgr)
    m46 = _ensure_child_obj("Mesh_46", col_pb, pgr)
    m47 = _ensure_child_obj("Mesh_47", col_pb, pgr)
    _write_box(m45, X_WALL_W_STRUCT, X_SPLIT, 14.540, 14.840, 0.000, 0.080, to_pgr, mat_floor, uv_world=True)
    _write_box(m46, X_WALL_W_STRUCT, X_SPLIT, 14.240, 14.540, 0.000, 0.160, to_pgr, mat_floor, uv_world=True)
    _write_box(m47, X_WALL_W_STRUCT, X_SPLIT, 13.940, 14.240, 0.000, 0.240, to_pgr, mat_floor, uv_world=True)

    # 3. Rebuild ramp (Mesh_48) narrowed to 1.20 m clear width along East wall X[22.401, 23.690]
    m48 = _ensure_child_obj("Mesh_48", col_pb, pgr)
    _write_ramp(m48, X_RAMP_MIN, X_WALL_E_STRUCT, 12.940, 14.940, 0.000, 0.240, 0.002, to_pgr, mat_floor)

    # 4. Narrow ramp trim strips (Mesh_49 bottom, Mesh_50 top) centered inside 1.20 m ramp
    m49 = _ensure_child_obj("Mesh_49", col_pb, pgr)
    m50 = _ensure_child_obj("Mesh_50", col_pb, pgr)
    _write_box(m49, 22.430, 23.570, 14.875, 14.925, 0.003, 0.007, to_pgr, mat_strip, uv_world=False)
    _write_box(m50, 22.430, 23.570, 12.955, 13.005, 0.236, 0.240, to_pgr, mat_strip, uv_world=False)

    # 5. Create/update upper landing infill behind widened steps X[21.440, 22.400], Y[12.940, 13.940]
    infill = _ensure_child_obj(INFILL_NAME, col_pb, pgr)
    _write_box(infill, 21.440, X_SPLIT, 12.940, 13.940, 0.000, 0.240, to_pgr, mat_floor, uv_world=True)

    bpy.context.view_layer.update()

    # 6. Mandatory assertions
    for rn in RAILING_NAMES:
        assert bpy.data.objects.get(rn) is None, f"Railing object still exists: {rn}"

    touched = (m45, m46, m47, m48, m49, m50, infill)
    bboxes = {o.name: _bldg_bbox(o, Ri) for o in touched}
    _check_box("Mesh_45", bboxes["Mesh_45"], (18.940, 22.400, 14.540, 14.840, 0.000, 0.080))
    _check_box("Mesh_46", bboxes["Mesh_46"], (18.940, 22.400, 14.240, 14.540, 0.000, 0.160))
    _check_box("Mesh_47", bboxes["Mesh_47"], (18.940, 22.400, 13.940, 14.240, 0.000, 0.240))
    _check_box("Mesh_48", bboxes["Mesh_48"], (22.401, 23.690, 12.940, 14.940, 0.000, 0.240))
    _check_box("Mesh_49", bboxes["Mesh_49"], (22.430, 23.570, 14.875, 14.925, 0.003, 0.007))
    _check_box("Mesh_50", bboxes["Mesh_50"], (22.430, 23.570, 12.955, 13.005, 0.236, 0.240))
    _check_box(INFILL_NAME, bboxes[INFILL_NAME], (21.440, 22.400, 12.940, 13.940, 0.000, 0.240))

    neg_scales = [o.name for o in touched if o.scale.x < 0 or o.scale.y < 0 or o.scale.z < 0]
    unpacked = [im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None]
    assert len(neg_scales) == 0, f"Negative scales: {neg_scales}"
    assert len(unpacked) == 0, f"Unpacked images: {unpacked[:10]}"

    ramp_clear_w = round(X_WALL_E_FACE - bboxes["Mesh_48"][0], 4)
    steps_clear_w = round(bboxes["Mesh_47"][1] - X_WALL_W_FACE, 4)

    report = {
        "removed_railings": removed_railings,
        "x_split": X_SPLIT,
        "ramp_clear_width_m": ramp_clear_w,
        "steps_clear_width_m": steps_clear_w,
        "bboxes_local": {k: [round(v, 4) for v in bb] for k, bb in bboxes.items()},
        "negative_scale_count": len(neg_scales),
        "unpacked_count": len(unpacked),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_path), compress=True)
    print(f"[RAMPA_OK] {json.dumps(report, ensure_ascii=False)}", flush=True)
    print(f"[RAMPA_SAVED] {out_path} ({out_path.stat().st_size} B)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
