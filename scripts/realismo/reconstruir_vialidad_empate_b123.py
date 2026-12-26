"""
scripts/realismo/reconstruir_vialidad_empate_b123.py

Script de empate e integración entre Bloques 1, 2 y 3 (VIAL_W1) para alcanzar
8/8 GATES PASS en `validar_gate_vialidad_svbc.py` SIN modificar el validador.

Ejecución en Blender 3.6.23 LTS (idempotente, nunca sobrescribe el maestro):
  blender --background <tmp_v123.blend> --python-exit-code 1 \
    --python scripts/realismo/reconstruir_vialidad_empate_b123.py -- \
    --output <tmp_v123_empate.blend> [--report-json <empate.json>]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any, Sequence

import bmesh  # type: ignore
import bpy  # type: ignore
from mathutils import Matrix, Vector  # type: ignore
from mathutils.geometry import tessellate_polygon  # type: ignore

# Reutilizar utilidades/OSM exactas de Bloque 1 si está en el repo; fallback embebido.
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

ORIGIN_LAT = 10.107926
ORIGIN_LON = -64.685611
WGS84_A = 6378137.0
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = 2.0 * WGS84_F - WGS84_F * WGS84_F


def _ll_to_ecef(lat_deg: float, lon_deg: float) -> tuple[float, float, float]:
    lr, lo = math.radians(lat_deg), math.radians(lon_deg)
    sl, cl = math.sin(lr), math.cos(lr)
    n_val = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sl * sl)
    return (n_val * cl * math.cos(lo), n_val * cl * math.sin(lo), n_val * (1.0 - WGS84_E2) * sl)


_OX, _OY, _OZ = _ll_to_ecef(ORIGIN_LAT, ORIGIN_LON)
_SL0, _CL0 = math.sin(math.radians(ORIGIN_LAT)), math.cos(math.radians(ORIGIN_LAT))
_SO0, _CO0 = math.sin(math.radians(ORIGIN_LON)), math.cos(math.radians(ORIGIN_LON))


def latlon_to_enu(lat_deg: float, lon_deg: float) -> tuple[float, float]:
    x, y, z = _ll_to_ecef(lat_deg, lon_deg)
    dx, dy, dz = x - _OX, y - _OY, z - _OZ
    return (-_SO0 * dx + _CO0 * dy, -_SL0 * _CO0 * dx - _SL0 * _SO0 * dy + _CL0 * dz)


# Coordenadas WGS84 (lat, lon) de los ways clave de empate (idénticas a Bloque 1 / validador)
OSM_WAYS_EMPATE: dict[int, list[tuple[float, float]]] = {
    124804654: [(10.1115698, -64.6820632), (10.1114041, -64.6821916), (10.111293, -64.6822633), (10.1111846, -64.6823138), (10.1111153, -64.6823445), (10.111063, -64.6823677), (10.1108602, -64.6824347), (10.1107146, -64.6824828), (10.1105543, -64.6825235), (10.1104131, -64.682566), (10.1102651, -64.6826084), (10.1100165, -64.6827112), (10.1098069, -64.6828155), (10.1096649, -64.6828921), (10.1095613, -64.6829641), (10.1093957, -64.6830827), (10.1092703, -64.6831853), (10.1091536, -64.6832844), (10.1089985, -64.6834472), (10.108779, -64.6837056), (10.1086491, -64.683882), (10.1085773, -64.6839471), (10.108509, -64.683997), (10.1084059, -64.6840745), (10.1083034, -64.6841503), (10.1082057, -64.6842123), (10.1080812, -64.684282), (10.1080048, -64.6843136), (10.1079408, -64.6843351), (10.1078617, -64.6843536), (10.1077694, -64.6843678), (10.1076893, -64.6843766), (10.1076126, -64.684382), (10.1075255, -64.684382), (10.1074523, -64.6843802), (10.1072815, -64.6843678), (10.1072033, -64.6843609), (10.1071433, -64.6843524), (10.1070841, -64.6843381), (10.1070288, -64.684323), (10.1069325, -64.6842727), (10.1068116, -64.6842095), (10.1066843, -64.6841287), (10.1063507, -64.6838874), (10.1059124, -64.6835513), (10.1049079, -64.6827695), (10.1048227, -64.6826927), (10.1047995, -64.6826776), (10.10449, -64.6824304), (10.1043483, -64.6823243), (10.1041578, -64.6821781)],
    412117873: [(10.108509, -64.683997), (10.1085804, -64.6838548), (10.1086907, -64.6837179), (10.108794, -64.6835773), (10.1088956, -64.6834528), (10.1089937, -64.6833461), (10.1090724, -64.6832714), (10.109181, -64.6831701), (10.1092721, -64.6830954), (10.1093543, -64.6830242), (10.1094384, -64.6829584), (10.1095202, -64.6828989), (10.1096137, -64.6828381)],
    412115266: [(10.1096137, -64.6828381), (10.1098113, -64.6827361), (10.1099869, -64.6826489), (10.1101143, -64.6825902), (10.1102456, -64.6825387), (10.1103874, -64.6824978), (10.110538, -64.6824568), (10.1107323, -64.6824053), (10.1109498, -64.6823335), (10.111051, -64.6822914), (10.1111613, -64.682247), (10.1112594, -64.6822043), (10.1113732, -64.6821349), (10.111528, -64.6820161)],
    674809080: [(10.1119741, -64.6824507), (10.1116969, -64.6824319), (10.1112599, -64.6824118), (10.1110869, -64.6824064), (10.1108602, -64.6824347)],
    129833498: [(10.1195273, -64.6834226), (10.1192664, -64.6833912), (10.1187781, -64.6833319), (10.1183662, -64.6832809), (10.1182473, -64.6832729), (10.117033, -64.6831262), (10.1169086, -64.6831093), (10.1156653, -64.6829589), (10.1140701, -64.6827472), (10.1123016, -64.6825017), (10.1119741, -64.6824507)],
    129833474: [(10.1119635, -64.6823101), (10.1120785, -64.6823755), (10.1122831, -64.6824386), (10.1141177, -64.682699), (10.1146716, -64.6827657), (10.1151972, -64.6828292), (10.1156147, -64.6828799), (10.1159527, -64.6829269), (10.1167475, -64.6830288), (10.1170354, -64.683069), (10.1170714, -64.6830738), (10.1173945, -64.6831173), (10.1180308, -64.683179), (10.1183371, -64.6832166), (10.1184173, -64.6832269), (10.119048, -64.683308), (10.1191707, -64.6833237), (10.1192093, -64.6833287), (10.1195278, -64.6833677)],
    965211705: [(10.1157264, -64.6775011), (10.1156167, -64.6775993), (10.1154996, -64.6777343), (10.1146441, -64.6786791), (10.1143329, -64.6790227), (10.1143048, -64.679054), (10.1141193, -64.6792638), (10.1135702, -64.6798847), (10.1130583, -64.6804635), (10.1118274, -64.6818386), (10.1116915, -64.681966), (10.1116302, -64.682015), (10.1115698, -64.6820632)],
    965211706: [(10.111528, -64.6820161), (10.1115862, -64.681966), (10.1116481, -64.6819126), (10.1117689, -64.6817846), (10.1124763, -64.6809789), (10.1130152, -64.6803887), (10.1135123, -64.6798309), (10.1142552, -64.6789993), (10.1145412, -64.6786727), (10.1154056, -64.677717), (10.1155528, -64.6775518), (10.1156721, -64.6774259)],
    118845963: [(10.1080516, -64.6855735), (10.1080529, -64.6855132), (10.108109, -64.685204), (10.10818, -64.6848676), (10.1081925, -64.6848082), (10.1082041, -64.6847534), (10.108245, -64.6846193), (10.1083757, -64.6842773), (10.108509, -64.683997)],
    118845987: [(10.1086491, -64.683882), (10.1085407, -64.6840896), (10.1083757, -64.6844611), (10.1082912, -64.6847226), (10.1082682, -64.6848263), (10.1082252, -64.6850203), (10.1081272, -64.68552), (10.1080516, -64.6855735)],
}


def resample_polyline(pts: Sequence[tuple[float, float]], step: float = 2.5) -> list[tuple[float, float]]:
    out = [pts[0]]
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        d = math.hypot(bx - ax, by - ay)
        if d < 1e-6:
            continue
        n = max(1, int(math.ceil(d / step)))
        for k in range(1, n + 1):
            t = k / n
            out.append((ax + (bx - ax) * t, ay + (by - ay) * t))
    return out


def clip_by_y(pts: Sequence[tuple[float, float]], y0: float, y1: float) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        in_a = y0 <= ay <= y1
        in_b = y0 <= by <= y1
        if in_a and (not out or math.hypot(out[-1][0] - ax, out[-1][1] - ay) > 1e-5):
            out.append((ax, ay))
        if in_a != in_b:
            for yc in (y0, y1):
                if (ay < yc < by) or (by < yc < ay):
                    t = (yc - ay) / (by - ay)
                    ix, iy = ax + (bx - ax) * t, yc
                    if not out or math.hypot(out[-1][0] - ix, out[-1][1] - iy) > 1e-5:
                        out.append((ix, iy))
        if in_b and (not out or math.hypot(out[-1][0] - bx, out[-1][1] - by) > 1e-5):
            out.append((bx, by))
    return out


def clip_by_x(pts: Sequence[tuple[float, float]], x0: float, x1: float) -> list[tuple[float, float]]:
    sw = [(y, x) for x, y in pts]
    return [(y, x) for x, y in clip_by_y(sw, x0, x1)]


def extend_ends(pts: Sequence[tuple[float, float]], d_start: float = 0.0, d_end: float = 0.0) -> list[tuple[float, float]]:
    out = list(pts)
    if d_start > 0.0 and len(out) >= 2:
        dx, dy = out[0][0] - out[1][0], out[0][1] - out[1][1]
        ln = math.hypot(dx, dy) or 1.0
        out[0] = (out[0][0] + dx / ln * d_start, out[0][1] + dy / ln * d_start)
    if d_end > 0.0 and len(out) >= 2:
        dx, dy = out[-1][0] - out[-2][0], out[-1][1] - out[-2][1]
        ln = math.hypot(dx, dy) or 1.0
        out[-1] = (out[-1][0] + dx / ln * d_end, out[-1][1] + dy / ln * d_end)
    return out


def interp_x_at_y(pts: Sequence[tuple[float, float]], y: float) -> float | None:
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        if (ay <= y <= by) or (by <= y <= ay):
            if abs(by - ay) < 1e-9:
                return 0.5 * (ax + bx)
            return ax + (bx - ax) * (y - ay) / (by - ay)
    return None


def interp_y_at_x(pts: Sequence[tuple[float, float]], x: float) -> float | None:
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        if (ax <= x <= bx) or (bx <= x <= ax):
            if abs(bx - ax) < 1e-9:
                return 0.5 * (ay + by)
            return ay + (by - ay) * (x - ax) / (bx - ax)
    return None


def build_ribbon_prism(
    bm: bmesh.types.BMesh,
    pts: Sequence[tuple[float, float]],
    half_w: float,
    z_bot: float,
    z_top: float,
    uv_layer: Any,
    uv_scale: float = 4.0,
) -> None:
    """Construye un prisma cerrado CCW desde +Z a lo largo de una polilínea."""
    if len(pts) < 2:
        return
    left_pts, right_pts = [], []
    n = len(pts)
    for i, (px, py) in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - px, pts[1][1] - py
        elif i == n - 1:
            dx, dy = px - pts[-2][0], py - pts[-2][1]
        else:
            dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln, dx / ln
        left_pts.append((px + nx * half_w, py + ny * half_w))
        right_pts.append((px - nx * half_w, py - ny * half_w))

    tl = [bm.verts.new((x, y, z_top)) for x, y in left_pts]
    tr = [bm.verts.new((x, y, z_top)) for x, y in right_pts]
    bl = [bm.verts.new((x, y, z_bot)) for x, y in left_pts]
    br = [bm.verts.new((x, y, z_bot)) for x, y in right_pts]

    created = []
    for i in range(n - 1):
        created.append(bm.faces.new([tr[i], tr[i + 1], tl[i + 1], tl[i]]))
        created.append(bm.faces.new([bl[i], bl[i + 1], br[i + 1], br[i]]))
        created.append(bm.faces.new([bl[i], tl[i], tl[i + 1], bl[i + 1]]))
        created.append(bm.faces.new([br[i], br[i + 1], tr[i + 1], tr[i]]))
    created.append(bm.faces.new([bl[0], br[0], tr[0], tl[0]]))
    created.append(bm.faces.new([br[-1], bl[-1], tl[-1], tr[-1]]))

    for f in created:
        for lp in f.loops:
            co = lp.vert.co
            lp[uv_layer].uv = (co.x / uv_scale, co.y / uv_scale)


def build_poly_prism(
    bm: bmesh.types.BMesh,
    poly_2d: Sequence[tuple[float, float]],
    z_bot: float,
    z_top: float,
    uv_layer: Any,
    uv_scale: float = 4.0,
) -> None:
    pts = list(poly_2d)
    if len(pts) < 3:
        return
    area2 = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    if area2 < 0.0:
        pts.reverse()
    bt = [bm.verts.new((x, y, z_bot)) for x, y in pts]
    tp = [bm.verts.new((x, y, z_top)) for x, y in pts]
    tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in pts]])
    created = []
    for i0, i1, i2 in tris:
        ft = bm.faces.new([tp[i0], tp[i1], tp[i2]])
        ft.normal_update()
        if ft.normal.z < 0:
            ft.normal_flip()
        fb = bm.faces.new([bt[i2], bt[i1], bt[i0]])
        fb.normal_update()
        if fb.normal.z > 0:
            fb.normal_flip()
        created.extend([ft, fb])
    m = len(pts)
    for i in range(m):
        j = (i + 1) % m
        created.append(bm.faces.new([bt[i], bt[j], tp[j], tp[i]]))
    for f in created:
        for lp in f.loops:
            co = lp.vert.co
            lp[uv_layer].uv = (co.x / uv_scale, co.y / uv_scale)


def _world_bbox_2d(obj: bpy.types.Object) -> tuple[float, float, float, float]:
    mw = obj.matrix_world
    pts = [mw @ Vector(c) for c in obj.bound_box]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    return (min(xs), max(xs), min(ys), max(ys))


def _bbox_overlap_2d(a: tuple[float, float, float, float], b: tuple[float, float, float, float], pad: float = 0.05) -> bool:
    return not (a[1] + pad < b[0] or b[1] + pad < a[0] or a[3] + pad < b[2] or b[3] + pad < a[2])


def _make_xy_column_cutter(src_obj: bpy.types.Object, z_lo: float = -0.60, z_hi: float = 0.60, expand_xy: float = 0.0) -> bpy.types.Object | None:
    """Crea un sólido columna vertical watertight [z_lo, z_hi] a partir de caras superiores de src_obj."""
    mw = src_obj.matrix_world
    rot_m = mw.to_3x3()
    wv = [mw @ v.co for v in src_obj.data.vertices]
    polys = []
    for p in src_obj.data.polygons:
        if len(p.vertices) < 3:
            continue
        wn = rot_m @ p.normal
        if wn.length > 1e-9:
            wn.normalize()
        if wn.z > 0.5:
            pts2 = [(wv[vi].x, wv[vi].y) for vi in p.vertices]
            # asegurar área positiva
            a2 = sum(pts2[i][0] * pts2[(i + 1) % len(pts2)][1] - pts2[(i + 1) % len(pts2)][0] * pts2[i][1] for i in range(len(pts2)))
            if abs(a2) > 1e-4:
                if a2 < 0:
                    pts2.reverse()
                if expand_xy > 0.0 and abs(a2) > 0.01:
                    pts2 = _inset_poly(pts2, -expand_xy)
                polys.append(pts2)
    if not polys:
        return None
    bm = bmesh.new()
    for pts2 in polys:
        bt = [bm.verts.new((x, y, z_lo)) for x, y in pts2]
        tp = [bm.verts.new((x, y, z_hi)) for x, y in pts2]
        tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in pts2]])
        for i0, i1, i2 in tris:
            try:
                ft = bm.faces.new([tp[i0], tp[i1], tp[i2]])
                ft.normal_update()
                if ft.normal.z < 0:
                    ft.normal_flip()
                fb = bm.faces.new([bt[i2], bt[i1], bt[i0]])
                fb.normal_update()
                if fb.normal.z > 0:
                    fb.normal_flip()
            except ValueError:
                pass
        m = len(pts2)
        for i in range(m):
            j = (i + 1) % m
            try:
                bm.faces.new([bt[i], bt[j], tp[j], tp[i]])
            except ValueError:
                pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"_tmp_cut_{src_obj.name}")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(f"_tmp_cut_{src_obj.name}", me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _make_boxes_cutter(name: str, boxes_xy: Sequence[tuple[float, float, float, float]], z_lo: float = -0.50, z_hi: float = 0.50) -> bpy.types.Object:
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    for x0, x1, y0, y1 in boxes_xy:
        build_poly_prism(bm, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z_lo, z_hi, uv)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _apply_boolean_diff(target: bpy.types.Object, cutter: bpy.types.Object, solver: str = "EXACT") -> tuple[bool, int, int]:
    """Aplica BOOLEAN DIFFERENCE headless vía evaluated depsgraph."""
    p_before = len(target.data.polygons)
    mod = target.modifiers.new(name="_b_empate_diff", type="BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = solver
    mod.object = cutter
    if solver == "EXACT":
        mod.use_self = True
        mod.use_hole_tolerant = True
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    eval_obj = target.evaluated_get(dg)
    new_me = bpy.data.meshes.new_from_object(eval_obj, preserve_all_data_layers=True, depsgraph=dg)
    p_after = len(new_me.polygons)
    target.modifiers.remove(mod)
    if p_after == 0 and p_before > 0:
        bpy.data.meshes.remove(new_me)
        return False, p_before, p_after
    old_me = target.data
    new_me.name = old_me.name + "_emp"
    # Preservar materiales si new_me los perdió
    if len(new_me.materials) == 0 and len(old_me.materials) > 0:
        for m in old_me.materials:
            new_me.materials.append(m)
    target.data = new_me
    if old_me.users == 0:
        bpy.data.meshes.remove(old_me)
    return True, p_before, p_after


def _bool_diff_xy(target: bpy.types.Object, cutters: Sequence[bpy.types.Object], expand_xy: float = 0.0) -> list[dict[str, Any]]:
    logs = []
    if target is None or target.type != "MESH" or target.hide_render:
        return logs
    tb = _world_bbox_2d(target)
    for c in cutters:
        if c is None or c == target or c.type != "MESH" or c.hide_render:
            continue
        cb = _world_bbox_2d(c)
        if not _bbox_overlap_2d(tb, cb, pad=max(0.05, expand_xy + 0.05)):
            continue
        cut_col = _make_xy_column_cutter(c, expand_xy=expand_xy)
        if cut_col is None:
            continue
        ok, pb, pa = _apply_boolean_diff(target, cut_col, solver="EXACT")
        solver_used = "EXACT"
        if not ok:
            ok, pb, pa = _apply_boolean_diff(target, cut_col, solver="FAST")
            solver_used = "FAST"
        cut_me = cut_col.data
        bpy.data.objects.remove(cut_col, do_unlink=True)
        bpy.data.meshes.remove(cut_me)
        logs.append({"target": target.name, "cutter": c.name, "ok": ok, "solver": solver_used, "polys_before": pb, "polys_after": pa})
        tb = _world_bbox_2d(target)
    return logs


def _shift_mesh_top_z(obj: bpy.types.Object, z_top_new: float, z_bot_min: float | None = None, z_threshold: float | None = None) -> int:
    """Reasigna Z de vértices superiores (en espacio mundo) al valor z_top_new."""
    if obj is None or obj.type != "MESH":
        return 0
    mw = obj.matrix_world
    mwi = mw.inverted()
    zs = [(mw @ v.co).z for v in obj.data.vertices]
    if not zs:
        return 0
    z_min, z_max = min(zs), max(zs)
    thr = z_threshold if z_threshold is not None else (z_min + 0.5 * (z_max - z_min))
    changed = 0
    for v in obj.data.vertices:
        wp = mw @ v.co
        if wp.z >= thr:
            wp.z = z_top_new
            v.co = mwi @ wp
            changed += 1
        elif z_bot_min is not None and wp.z < z_bot_min:
            wp.z = z_bot_min
            v.co = mwi @ wp
    if changed:
        obj.data.update()
    return changed


def _shift_entire_mesh_z(obj: bpy.types.Object, dz: float) -> int:
    if obj is None or obj.type != "MESH":
        return 0
    mw = obj.matrix_world
    mwi = mw.inverted()
    for v in obj.data.vertices:
        wp = mw @ v.co
        wp.z += dz
        v.co = mwi @ wp
    obj.data.update()
    return len(obj.data.vertices)


def _merge_obj_into(dst: bpy.types.Object, src: bpy.types.Object, delete_src: bool = True) -> dict[str, Any]:
    """Fusiona geometría (en espacio mundo) y materiales de src dentro de dst."""
    bm = bmesh.new()
    bm.from_mesh(dst.data)
    uv_dst = bm.loops.layers.uv.active or bm.loops.layers.uv.new("UVMap")
    # Llevar dst verts a espacio mundo
    mw_dst = dst.matrix_world
    mwi_dst = mw_dst.inverted()

    src_mat_map: dict[int, int] = {}
    for si, mat in enumerate(src.data.materials):
        if mat is None:
            src_mat_map[si] = 0
            continue
        found = -1
        for di, dm in enumerate(dst.data.materials):
            if dm == mat:
                found = di
                break
        if found < 0:
            dst.data.materials.append(mat)
            found = len(dst.data.materials) - 1
        src_mat_map[si] = found

    bm_s = bmesh.new()
    bm_s.from_mesh(src.data)
    uv_src = bm_s.loops.layers.uv.active
    mw_src = src.matrix_world
    vmap = {}
    for v in bm_s.verts:
        co_local = mwi_dst @ (mw_src @ v.co)
        vmap[v.index] = bm.verts.new(co_local)
    for f in bm_s.faces:
        try:
            nf = bm.faces.new([vmap[v.index] for v in f.verts])
        except ValueError:
            continue
        nf.material_index = src_mat_map.get(f.material_index, 0)
        nf.smooth = f.smooth
        if uv_src is not None:
            for l_dst, l_src in zip(nf.loops, f.loops):
                l_dst[uv_dst].uv = l_src[uv_src].uv
    n_src_faces = len(bm_s.faces)
    bm_s.free()
    bm.normal_update()
    bm.to_mesh(dst.data)
    bm.free()
    dst.data.update()
    src_name = src.name
    if delete_src:
        src_me = src.data
        bpy.data.objects.remove(src, do_unlink=True)
        if src_me.users == 0:
            bpy.data.meshes.remove(src_me)
    return {"dst": dst.name, "src": src_name, "merged_faces": n_src_faces, "deleted_src": delete_src}


def _replace_mesh_from_bmesh(obj: bpy.types.Object, bm: bmesh.types.BMesh, mat: bpy.types.Material | None = None) -> None:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # Asegurar normales +Z en caras superiores horizontales
    zs = [v.co.z for v in bm.verts]
    z_min, z_max = (min(zs), max(zs)) if zs else (0.0, 0.0)
    z_mid = 0.5 * (z_min + z_max)
    for f in bm.faces:
        f.normal_update()
        if abs(f.normal.z) > 0.5:
            cz = f.calc_center_median().z
            if cz > z_mid and f.normal.z < 0:
                f.normal_flip()
            elif cz < z_mid and f.normal.z > 0:
                f.normal_flip()
    me_new = bpy.data.meshes.new(obj.name + "_emp_me")
    bm.to_mesh(me_new)
    bm.free()
    if mat is not None:
        me_new.materials.append(mat)
    else:
        for m in obj.data.materials:
            me_new.materials.append(m)
    old_me = obj.data
    obj.matrix_world = Matrix.Identity(4)
    obj.data = me_new
    if old_me.users == 0:
        bpy.data.meshes.remove(old_me)


def _fix_neg_z_normals_all() -> list[dict[str, Any]]:
    """Invierte a +Z toda cara superior / lámina con normal < -0.5 en mallas viales, brocales, aceras y rodajes."""
    fixed = []
    # Incluir explícitamente las 7 mallas de Gate 2 + todas las viales/curb/sidewalk/rodaje
    explicit_names = {
        "Via_Asfalto_Noroeste_Hangares",
        "Via_Acceso_Concreto_Porton_Hangares",
        "SVBC_Lineas_Rodaje",
        "SVBC_Calles_de_Rodaje",
        "Brocal_Borde_Oeste_Estac_Bismarckia",
        "M3_Relleno_Borde_FoodKart_Deportiva",
        "Estac_NO_Brocal_Empalme_MiniPlaza",
        "Asfalto_Linea_Borde_Der",
        "M3_Av_Cebra_Acceso",
        "M3_Av_Acceso_Linea_Pare",
        "M3_Av_Aeropuerto_Acceso_Estacionamiento",
        "Vialidad_Acceso_Terminal_Asfalto",
        "Asfalto_Explanada_Frontal_Este",
        "INTB_Aero_Bulevar_Piso",
        "INTB_Aero_Acera_N",
        "INTB_Aero_Acera_S",
    }
    for obj in sorted(bpy.data.objects, key=lambda o: o.name):
        if obj.type != "MESH" or obj.data is None or obj.hide_render:
            continue
        nm = obj.name
        is_target = (
            nm in explicit_names
            or nm.startswith(("B3_SEG09C_", "M3_Av_", "INTB_Av_", "INTB_Aero_Bulevar", "INTB_Aero_Acera", "INTB_Verge_Front", "Exterior_Acera_Junta_", "B1_"))
            or ("brocal" in nm.lower() and "alcorque" not in nm.lower())
            or ("acera" in nm.lower())
        )
        if not is_target:
            continue
        mw = obj.matrix_world
        rot_m = mw.to_3x3()
        pts = [mw @ Vector(c) for c in obj.bound_box]
        zs = [p.z for p in pts]
        z_min, z_max = min(zs), max(zs)
        dz = z_max - z_min
        is_sheet = dz < 0.005

        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.normal_update()
        flipped = 0
        for f in bm.faces:
            wn = rot_m @ f.normal
            if wn.length > 1e-9:
                wn.normalize()
            if wn.z >= -0.5:
                continue
            if is_sheet:
                f.normal_flip()
                flipped += 1
            else:
                cz = (mw @ f.calc_center_median()).z
                if cz > (z_min + 0.65 * dz):
                    f.normal_flip()
                    flipped += 1
        if flipped > 0:
            bm.normal_update()
            bm.to_mesh(obj.data)
            obj.data.update()
            fixed.append({"name": nm, "flipped_faces": flipped, "is_sheet": is_sheet})
        bm.free()
    return fixed


def _build_dashed_line_bm(pts: Sequence[tuple[float, float]], half_w: float, dash_len: float, gap_len: float, z: float) -> bmesh.types.BMesh:
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    cum = [0.0]
    for i in range(len(pts) - 1):
        cum.append(cum[-1] + math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]))
    tot = cum[-1]

    def sample(s: float) -> tuple[float, float, float, float]:
        s = max(0.0, min(tot, s))
        for i in range(len(pts) - 1):
            if cum[i] <= s <= cum[i + 1]:
                seg = max(1e-9, cum[i + 1] - cum[i])
                t = (s - cum[i]) / seg
                ax, ay = pts[i]
                bx, by = pts[i + 1]
                dx, dy = bx - ax, by - ay
                ln = math.hypot(dx, dy) or 1.0
                return ax + dx * t, ay + dy * t, dx / ln, dy / ln
        ax, ay = pts[-2]
        bx, by = pts[-1]
        dx, dy = bx - ax, by - ay
        ln = math.hypot(dx, dy) or 1.0
        return bx, by, dx / ln, dy / ln

    s0 = 0.0
    period = dash_len + gap_len
    while s0 < tot - 0.5:
        s1 = min(tot, s0 + dash_len)
        x0, y0, tx0, ty0 = sample(s0)
        x1, y1, tx1, ty1 = sample(s1)
        nx0, ny0 = -ty0, tx0
        nx1, ny1 = -ty1, tx1
        v = [
            bm.verts.new((x0 - nx0 * half_w, y0 - ny0 * half_w, z)),
            bm.verts.new((x1 - nx1 * half_w, y1 - ny1 * half_w, z)),
            bm.verts.new((x1 + nx1 * half_w, y1 + ny1 * half_w, z)),
            bm.verts.new((x0 + nx0 * half_w, y0 + ny0 * half_w, z)),
        ]
        f = bm.faces.new(v)
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x / 2.0, lp.vert.co.y / 2.0)
        s0 += period
    return bm


def _rounded_median_poly(pts: Sequence[tuple[float, float]], half_w: float, cap_segs: int = 8) -> list[tuple[float, float]]:
    left, right = [], []
    n = len(pts)
    for i, (px, py) in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - px, pts[1][1] - py
        elif i == n - 1:
            dx, dy = px - pts[-2][0], py - pts[-2][1]
        else:
            dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln, dx / ln
        left.append((px + nx * half_w, py + ny * half_w))
        right.append((px - nx * half_w, py - ny * half_w))
    # Cap at end
    p1 = pts[-1]
    dx1, dy1 = p1[0] - pts[-2][0], p1[1] - pts[-2][1]
    ang1 = math.atan2(dy1, dx1)
    cap_end = [(p1[0] + half_w * math.cos(ang1 + math.pi * (0.5 - k / cap_segs)), p1[1] + half_w * math.sin(ang1 + math.pi * (0.5 - k / cap_segs))) for k in range(1, cap_segs)]
    # Cap at start
    p0 = pts[0]
    dx0, dy0 = pts[1][0] - p0[0], pts[1][1] - p0[1]
    ang0 = math.atan2(-dy0, -dx0)
    cap_start = [(p0[0] + half_w * math.cos(ang0 + math.pi * (0.5 - k / cap_segs)), p0[1] + half_w * math.sin(ang0 + math.pi * (0.5 - k / cap_segs))) for k in range(1, cap_segs)]
    return left + cap_end + list(reversed(right)) + cap_start


def _inset_poly(poly: Sequence[tuple[float, float]], d: float) -> list[tuple[float, float]]:
    n = len(poly)
    out = []
    for i in range(n):
        p_prev = poly[(i - 1) % n]
        p_curr = poly[i]
        p_next = poly[(i + 1) % n]
        e1x, e1y = p_curr[0] - p_prev[0], p_curr[1] - p_prev[1]
        e2x, e2y = p_next[0] - p_curr[0], p_next[1] - p_curr[1]
        l1 = math.hypot(e1x, e1y) or 1.0
        l2 = math.hypot(e2x, e2y) or 1.0
        n1x, n1y = -e1y / l1, e1x / l1
        n2x, n2y = -e2y / l2, e2x / l2
        bx, by = n1x + n2x, n1y + n2y
        bl = math.hypot(bx, by)
        if bl < 1e-6:
            out.append((p_curr[0] + n1x * d, p_curr[1] + n1y * d))
        else:
            bx /= bl
            by /= bl
            dot = max(0.35, bx * n1x + by * n1y)
            out.append((p_curr[0] + bx * (d / dot), p_curr[1] + by * (d / dot)))
    return out


def _rebuild_empate(report: dict[str, Any]) -> None:
    ways = {wid: latlon_to_enu_list(coords) for wid, coords in OSM_WAYS_EMPATE.items()}
    mat_road = bpy.data.materials.get("M3_Asfalto_Vial_PBR")
    mat_sh = bpy.data.materials.get("M3_Hombrillo_Grava") or mat_road
    mat_curb = bpy.data.materials.get("M3_Concreto_Claro")
    mat_grass = bpy.data.materials.get("M3_Cesped_Mediana") or bpy.data.materials.get("M3_Cesped_Cuidado_PolyHaven")
    mat_w = bpy.data.materials.get("M3_Pintura_Blanca")

    w124 = resample_polyline(ways[124804654], 2.5)
    w412_73 = resample_polyline(ways[412117873], 2.5)
    w412_66 = resample_polyline(ways[412115266], 2.5)
    w674_80 = resample_polyline(ways[674809080], 2.0)
    w129_98 = resample_polyline(ways[129833498], 2.5)
    w129_74 = resample_polyline(ways[129833474], 2.5)
    w965_05 = resample_polyline(ways[965211705], 2.5)
    w965_06 = resample_polyline(ways[965211706], 2.5)
    w118_63 = resample_polyline(ways[118845963], 2.0)
    w118_87 = resample_polyline(ways[118845987], 2.0)

    # ------------------------------------------------------------------
    # 1) GATE 1 — SEG-01: INTB_Av_Sur_Calzada exacto sobre OSM 124804654 (-345..-202)
    # ------------------------------------------------------------------
    av_sur_pts = clip_by_y(w124, -345.0, -202.0)
    if av_sur_pts[0][1] > av_sur_pts[-1][1]:
        av_sur_pts.reverse()
    o_av_sur = bpy.data.objects.get("INTB_Av_Sur_Calzada")
    if o_av_sur is not None:
        bm = bmesh.new()
        uv = bm.loops.layers.uv.new("UVMap")
        build_ribbon_prism(bm, av_sur_pts, 4.60, -0.160, -0.010, uv)
        _replace_mesh_from_bmesh(o_av_sur, bm, mat_road)
        report["seg01_av_sur"] = {"pts": len(av_sur_pts), "y_range": [-345.0, -202.0], "half_w": 4.60}

    # Recortar Calzada_Norte debajo de Y = -202.0 (evitar solape con INTB_Av_Sur_Calzada)
    o_cn = bpy.data.objects.get("M3_Av_Aeropuerto_Calzada_Norte")
    if o_cn is not None:
        cutter_south = _make_boxes_cutter("_cut_cn_south", [(100.0, 420.0, -400.0, -202.0)], -0.6, 0.6)
        _apply_boolean_diff(o_cn, cutter_south, solver="EXACT")
        cm = cutter_south.data
        bpy.data.objects.remove(cutter_south, do_unlink=True)
        bpy.data.meshes.remove(cm)

    # ------------------------------------------------------------------
    # 2) GATE 1 — SEG-06B: Extender SE_Troncal hasta X=730 (Y~708) y 4 m SW en Plaza JAA
    # ------------------------------------------------------------------
    se_nw = extend_ends(clip_by_x(w965_05, 388.0, 730.0), d_start=0.0, d_end=0.0)
    se_se = extend_ends(clip_by_x(w965_06, 393.0, 730.0), d_start=0.0, d_end=0.0)
    if se_nw[0][0] > se_nw[-1][0]:
        se_nw.reverse()
    if se_se[0][0] > se_se[-1][0]:
        se_se.reverse()
    se_nw = extend_ends(se_nw, d_start=4.0, d_end=3.0)
    se_se = extend_ends(se_se, d_start=4.0, d_end=3.0)

    o_se = bpy.data.objects.get("M3_Av_Aeropuerto_Calzada_SE_Troncal")
    if o_se is not None:
        bm = bmesh.new()
        uv = bm.loops.layers.uv.new("UVMap")
        build_ribbon_prism(bm, se_nw, 3.80, -0.160, -0.010, uv)
        build_ribbon_prism(bm, se_se, 3.80, -0.160, -0.010, uv)
        _replace_mesh_from_bmesh(o_se, bm, mat_road)
        report["seg06b_se_troncal"] = {"x_max": 730.0, "half_w": 3.80}

    o_se_sh = bpy.data.objects.get("M3_Av_Hombrillo_Calzada_SE_Troncal")
    if o_se_sh is not None:
        bm = bmesh.new()
        uv = bm.loops.layers.uv.new("UVMap")
        build_ribbon_prism(bm, se_nw, 4.90, -0.160, -0.042, uv)
        build_ribbon_prism(bm, se_se, 4.90, -0.160, -0.042, uv)
        _replace_mesh_from_bmesh(o_se_sh, bm, mat_sh)

    # Extender mediana y dashes de SE_Troncal hasta X=724
    se_mid = []
    for x in range(425, 726, 12):
        yn = interp_y_at_x(se_nw, float(x))
        ys = interp_y_at_x(se_se, float(x))
        if yn is not None and ys is not None:
            se_mid.append((float(x), 0.5 * (yn + ys)))
    if len(se_mid) >= 2:
        se_poly = _rounded_median_poly(se_mid, 0.95)
        o_sb = bpy.data.objects.get("M3_Av_Aeropuerto_Isla_Central_SE_Brocal")
        if o_sb is not None:
            bm = bmesh.new()
            uv = bm.loops.layers.uv.new("UVMap")
            build_poly_prism(bm, se_poly, -0.160, 0.140, uv, 3.0)
            _replace_mesh_from_bmesh(o_sb, bm, mat_curb)
        o_sc = bpy.data.objects.get("M3_Av_Aeropuerto_Isla_Central_SE_Cesped")
        if o_sc is not None:
            bm = bmesh.new()
            uv = bm.loops.layers.uv.new("UVMap")
            build_poly_prism(bm, _inset_poly(se_poly, 0.20), 0.130, 0.160, uv, 4.0)
            _replace_mesh_from_bmesh(o_sc, bm, mat_grass)
    for nm, pts in (("B1_Dash_SE_NW", se_nw), ("B1_Dash_SE_SE", se_se)):
        od = bpy.data.objects.get(nm)
        if od is not None:
            bm = _build_dashed_line_bm(pts, 0.075, 3.0, 4.5, 0.000)
            _replace_mesh_from_bmesh(od, bm, mat_w)

    # ------------------------------------------------------------------
    # 3) GATE 1 — SEG-04: Unificar Ramal_Terminal_NW doble + sub-base enterrada X=3.5..84.4
    # ------------------------------------------------------------------
    o_rnw_s = bpy.data.objects.get("M3_Av_Aeropuerto_Ramal_Terminal_NW")
    o_rnw_n = bpy.data.objects.get("B1_Ramal_Terminal_NW_Norte")
    rnw_info: dict[str, Any] = {}
    if o_rnw_s is not None:
        if o_rnw_n is not None:
            rnw_info["merged_norte"] = _merge_obj_into(o_rnw_s, o_rnw_n, delete_src=True)
        # Bajar superficie X>=84.4 a Z_top = -0.019 (9 mm bajo Calzada_Norte y SEG-03)
        _shift_mesh_top_z(o_rnw_s, -0.019, z_bot_min=-0.160)
        # Añadir sub-base enterrada X=3.0..85.2 (Z_top = -0.070, 13.5 mm bajo Aprons -0.0565, 16 mm sobre z19 -0.086)
        s_bur = clip_by_x(w118_63, 3.0, 85.2)
        n_bur = clip_by_x(w118_87, 3.0, 85.2)
        if s_bur[0][0] > s_bur[-1][0]:
            s_bur.reverse()
        if n_bur[0][0] > n_bur[-1][0]:
            n_bur.reverse()
        s_bur = extend_ends(s_bur, d_start=2.5, d_end=0.5)
        n_bur = extend_ends(n_bur, d_start=2.5, d_end=0.5)
        mw_r = o_rnw_s.matrix_world
        bm = bmesh.new()
        bm.from_mesh(o_rnw_s.data)
        if mw_r != Matrix.Identity(4):
            bmesh.ops.transform(bm, matrix=mw_r, verts=bm.verts)
        uv = bm.loops.layers.uv.active or bm.loops.layers.uv.new("UVMap")
        build_ribbon_prism(bm, s_bur, 4.10, -0.150, -0.070, uv)
        build_ribbon_prism(bm, n_bur, 4.10, -0.150, -0.070, uv)
        # Cubrir los 2 nodos terminales este (176.90, 64.48) y (189.50, 79.98) en Z=-0.019
        for ex, ey in ((176.90, 64.48), (189.50, 79.98)):
            disc = [(ex + 2.8 * math.cos(2.0 * math.pi * k / 16), ey + 2.8 * math.sin(2.0 * math.pi * k / 16)) for k in range(16)]
            build_poly_prism(bm, disc, -0.160, -0.019, uv)
        _replace_mesh_from_bmesh(o_rnw_s, bm, mat_road)
        rnw_info["buried_subbase_x"] = [3.0, 85.2]
        rnw_info["buried_z_top"] = -0.070
        rnw_info["east_z_top"] = -0.019
    report["seg04_ramal_nw"] = rnw_info

    # ------------------------------------------------------------------
    # 4) GATE 1 — SEG-05 / SEG-06: Flare Plaza JAA sur (Y=336..357) + ext. norte 674809080
    # ------------------------------------------------------------------
    o_cs = bpy.data.objects.get("M3_Av_Aeropuerto_Calzada_Sur")
    seg05_e_raw = w412_73 + w412_66[1:]
    if o_cs is not None:
        # Polígono de transición Y=336..358 cubriendo de oeste 674809080 a este 412115266 (>15 m total)
        flare_rows_y = [336.0, 342.0, 348.0, 353.0, 358.0]
        w_edge = []
        e_edge = []
        for fy in flare_rows_y:
            xw = interp_x_at_y(w674_80, fy) or interp_x_at_y(w124, fy) or 351.0
            xe = interp_x_at_y(seg05_e_raw, fy) or 362.0
            w_edge.append((xw - 3.60, fy))
            e_edge.append((xe + 3.60, fy))
        flare_poly = w_edge + list(reversed(e_edge))
        bm = bmesh.new()
        bm.from_mesh(o_cs.data)
        bmesh.ops.transform(bm, matrix=o_cs.matrix_world, verts=bm.verts)
        uv = bm.loops.layers.uv.active or bm.loops.layers.uv.new("UVMap")
        build_poly_prism(bm, flare_poly, -0.160, -0.010, uv)
        _replace_mesh_from_bmesh(o_cs, bm, mat_road)
        report["seg05_seg06_flare"] = {"y_range": [336.0, 358.0], "verts": len(flare_poly)}

    # Extender extremo norte de 674809080 (346.38, 447.75) +3.0 m en Calzada_Norte
    if o_cn is not None:
        l80 = list(w674_80)
        if l80[0][1] > l80[-1][1]:
            l80.reverse()
        l80_ext = extend_ends(l80, d_start=0.0, d_end=3.5)
        bm = bmesh.new()
        bm.from_mesh(o_cn.data)
        bmesh.ops.transform(bm, matrix=o_cn.matrix_world, verts=bm.verts)
        uv = bm.loops.layers.uv.active or bm.loops.layers.uv.new("UVMap")
        build_ribbon_prism(bm, l80_ext[-3:], 3.60, -0.160, -0.010, uv)
        _replace_mesh_from_bmesh(o_cn, bm, mat_road)

    # Recortar medianas SEG-05 de Calzada_Norte y Calzada_Sur para que Y=68..76 muestre doble calzada dividida
    med1 = bpy.data.objects.get("B1_SEG05_Mediana_Sur_68_180")
    med2 = bpy.data.objects.get("B1_SEG05_Mediana_Norte_228_340")
    meds = [m for m in (med1, med2) if m is not None]
    bool_logs = []
    if meds:
        if o_cn is not None:
            bool_logs.extend(_bool_diff_xy(o_cn, meds))
        if o_cs is not None:
            bool_logs.extend(_bool_diff_xy(o_cs, meds))

    # ------------------------------------------------------------------
    # 5) GATE 4 — INT-06 + GATE 5 — recorte airside sobre Via_Asfalto_Noroeste_Hangares
    # ------------------------------------------------------------------
    o_enlace = bpy.data.objects.get("Via_Enlace_Hangares_INT06")
    o_via_nw = bpy.data.objects.get("Via_Asfalto_Noroeste_Hangares")
    o_porton = bpy.data.objects.get("Via_Acceso_Concreto_Porton_Hangares")
    int06_info: dict[str, Any] = {}
    if o_enlace is not None and o_via_nw is not None:
        cutters_h = [x for x in (o_porton, o_via_nw) if x is not None]
        bool_logs.extend(_bool_diff_xy(o_enlace, cutters_h))
        int06_info = _merge_obj_into(o_via_nw, o_enlace, delete_src=True)
    if o_via_nw is not None:
        air_objs = [
            bpy.data.objects.get(n)
            for n in ("INT_FINAL_Apron_Central_IUAC", "SVBC_Calles_de_Rodaje", "SVBC_Lineas_Rodaje", "M4_H1_Apron_Markings")
        ]
        air_objs = [x for x in air_objs if x is not None and not x.hide_render]
        bool_logs.extend(_bool_diff_xy(o_via_nw, air_objs, expand_xy=0.25))
        # Seguridad final contra aristas/slivers de 1 cm tocando SVBC_Calles_de_Rodaje (manteniendo malla cerrada)
        from mathutils.bvhtree import BVHTree  # type: ignore
        o_twy = bpy.data.objects.get("SVBC_Calles_de_Rodaje")
        if o_twy is not None and not o_twy.hide_render:
            for _iter in range(3):
                mw_n = o_via_nw.matrix_world
                mw_t = o_twy.matrix_world
                vn = [mw_n @ v.co for v in o_via_nw.data.vertices]
                pn = [list(p.vertices) for p in o_via_nw.data.polygons if len(p.vertices) >= 3]
                vt = [mw_t @ v.co for v in o_twy.data.vertices]
                pt = [list(p.vertices) for p in o_twy.data.polygons if len(p.vertices) >= 3 and max((mw_t @ o_twy.data.vertices[vi].co).z for vi in p.vertices) <= 0.5]
                ov = BVHTree.FromPolygons(vn, pn).overlap(BVHTree.FromPolygons(vt, pt))
                if not ov:
                    break
                mwi_n = mw_n.inverted()
                touched_vi = set()
                for fi, _fj in ov:
                    for vi in pn[fi]:
                        touched_vi.add(vi)
                for vi in touched_vi:
                    wp = mw_n @ o_via_nw.data.vertices[vi].co
                    wp.x += 0.25
                    o_via_nw.data.vertices[vi].co = mwi_n @ wp
                o_via_nw.data.update()
    report["int06_merge"] = int06_info

    # ------------------------------------------------------------------
    # 6) GATE 5 + GATE 1 SEG-09B — INTB_Aero_Bulevar_Piso: desplazar -1.0 m X los 23 árboles/alcorques (idempotente) y abrir alcorques reales 1.30x1.30 m
    # ------------------------------------------------------------------
    o_boul = bpy.data.objects.get("INTB_Aero_Bulevar_Piso")
    o_t01 = bpy.data.objects.get("INTB_Aero_Tree_01")
    shifted_aero = 0
    if o_t01 is not None and o_t01.matrix_world.translation.x > 402.5:
        for o in sorted(bpy.data.objects, key=lambda x: x.name):
            if o.name.startswith(("INTB_Aero_Tree_", "INTB_Aero_Alcorque_Brocal_", "INTB_Aero_Alcorque_Tierra_")) and not o.hide_render:
                if o.type == "MESH" and o.location.length < 1e-3:
                    mw = o.matrix_world
                    mwi = mw.inverted()
                    for v in o.data.vertices:
                        wp = mw @ v.co
                        wp.x -= 1.0
                        v.co = mwi @ wp
                    o.data.update()
                else:
                    o.location.x = float(o.location.x) - 1.0
                shifted_aero += 1
        bpy.context.view_layer.update()
    tree_boxes = []
    for o in sorted(bpy.data.objects, key=lambda x: x.name):
        if o.name.startswith("INTB_Aero_Tree_") and not o.hide_render:
            wt = o.matrix_world.translation
            tree_boxes.append((wt.x - 0.65, wt.x + 0.65, wt.y - 0.65, wt.y + 0.65))
    if o_boul is not None and tree_boxes:
        t_cut = _make_boxes_cutter("_cut_aero_alcorques", tree_boxes, -0.50, 0.50)
        ok, pb, pa = _apply_boolean_diff(o_boul, t_cut, solver="EXACT")
        cm = t_cut.data
        bpy.data.objects.remove(t_cut, do_unlink=True)
        bpy.data.meshes.remove(cm)
        report["gate5_alcorques"] = {"shifted_objs": shifted_aero, "cut_boxes": len(tree_boxes), "half_size_m": 0.65, "ok": ok, "polys_before": pb, "polys_after": pa}

    # ------------------------------------------------------------------
    # 7) GATE 3 — Separación Z (>= 8 mm) + sustracción booleana exacta en solapes
    # ------------------------------------------------------------------
    z_adjusts = {}
    o_wret = bpy.data.objects.get("M3_Av_Aeropuerto_Ramal_Oeste_Retorno")
    o_rso = bpy.data.objects.get("M3_Av_Aeropuerto_Ramal_SO")
    o_rdist = bpy.data.objects.get("M3_Av_Aeropuerto_Ramal_Distribuidor")
    o_acc_est = bpy.data.objects.get("M3_Av_Aeropuerto_Acceso_Estacionamiento")
    o_b3_c08 = bpy.data.objects.get("B3_SEG09C_CORR08_Via_SW_SENIAT_Asfalto")
    o_b3_c06 = bpy.data.objects.get("B3_SEG09C_CORR06_Loop_Terminal_Asfalto")

    if o_wret is not None:
        z_adjusts["Ramal_Oeste_Retorno_top"] = (-0.028, _shift_mesh_top_z(o_wret, -0.028, z_bot_min=-0.160))
    if o_rso is not None:
        z_adjusts["Ramal_SO_top"] = (-0.019, _shift_mesh_top_z(o_rso, -0.019, z_bot_min=-0.160))
        for v_pref in ("M3_Vehiculo_Via_13", "M3_Vehiculo_Via_14"):
            for vo in bpy.data.objects:
                if vo.name.startswith(v_pref):
                    vo.location.z = float(vo.location.z) - 0.009
                    z_adjusts[vo.name + "_dz"] = -0.009

    sh_names = [
        "M3_Av_Hombrillo_Calzada_Norte",
        "M3_Av_Hombrillo_Calzada_Sur",
        "M3_Av_Hombrillo_Calzada_SE_Troncal",
        "M3_Av_Hombrillo_Ramal_Distribuidor",
        "M3_Av_Hombrillo_Ramal_SO",
        "M3_Av_Hombrillo_Ramal_Terminal_NW",
        "M3_Av_Hombrillo_Ramal_Oeste_Retorno",
    ]
    for snm in sh_names:
        so = bpy.data.objects.get(snm)
        if so is not None:
            _shift_mesh_top_z(so, -0.042, z_bot_min=-0.160)

    for nm, dz in (
        ("M3_Av_Acceso_Brocal_E_Franja", +0.004),
        ("M3_Av_Acceso_Brocal_O_Franja", +0.004),
        ("M3_Av_Cebra_Acceso", +0.006),
        ("M3_Av_Acceso_Linea_Pare", +0.006),
        ("Asfalto_Linea_Borde_Der", +0.004),
    ):
        oo = bpy.data.objects.get(nm)
        if oo is not None:
            _shift_entire_mesh_z(oo, dz)
            z_adjusts[nm + "_dz"] = dz
    o_vb = bpy.data.objects.get("INTB_Verge_Front_Bordillo")
    if o_vb is not None:
        _shift_mesh_top_z(o_vb, -0.026, z_bot_min=-0.100)
        z_adjusts["INTB_Verge_Front_Bordillo_top"] = -0.026
    for vnm in ("INTB_Verge_Front_Norte", "INTB_Verge_Front_Oeste"):
        vo = bpy.data.objects.get(vnm)
        if vo is not None:
            _shift_mesh_top_z(vo, -0.054, z_bot_min=-0.120)
            z_adjusts[vnm + "_top"] = -0.054

    # Sustracciones booleanas en calzadas coplanares (prioridad limpia, 0 Z-fighting)
    if o_cs is not None and o_cn is not None:
        bool_logs.extend(_bool_diff_xy(o_cs, [o_cn]))
    if o_se is not None and o_cs is not None:
        bool_logs.extend(_bool_diff_xy(o_se, [o_cn, o_cs]))
    if o_rdist is not None:
        bool_logs.extend(_bool_diff_xy(o_rdist, [o_cn, o_cs, o_se]))
    if o_b3_c08 is not None and o_cn is not None:
        bool_logs.extend(_bool_diff_xy(o_b3_c08, [o_cn]))
    if o_av_sur is not None and o_cn is not None:
        bool_logs.extend(_bool_diff_xy(o_av_sur, [o_cn]))
    if o_b3_c06 is not None and o_av_sur is not None:
        bool_logs.extend(_bool_diff_xy(o_b3_c06, [o_av_sur]))

    all_roads = [o for o in (o_cn, o_cs, o_se, o_rdist, o_rso, o_rnw_s, o_wret, o_av_sur) if o is not None]
    for inm in ("M3_Av_Interseccion_Y_SO", "M3_Av_Interseccion_PlazaJAA", "M3_Av_Interseccion_PlazaJAA_Oeste", "M3_Av_Interseccion_TermNW_Hub"):
        io = bpy.data.objects.get(inm)
        if io is not None:
            _shift_mesh_top_z(io, -0.010, z_bot_min=-0.160)
            bool_logs.extend(_bool_diff_xy(io, all_roads))

    o_yso = bpy.data.objects.get("M3_Av_Interseccion_Y_SO")
    if o_acc_est is not None:
        bool_logs.extend(_bool_diff_xy(o_acc_est, [o_cn, o_cs, o_yso]))

    sh_objs = [bpy.data.objects.get(n) for n in sh_names]
    for idx in range(1, len(sh_objs)):
        if sh_objs[idx] is not None:
            priors = [x for x in sh_objs[:idx] if x is not None]
            bool_logs.extend(_bool_diff_xy(sh_objs[idx], priors))

    for nariz_nm, body_nm in (
        ("M3_Av_Aeropuerto_Isla_Central_SE_Nariz_Brocal", "M3_Av_Aeropuerto_Isla_Central_SE_Brocal"),
        ("M3_Av_Aeropuerto_Isla_Central_Nariz_Brocal", "M3_Av_Aeropuerto_Isla_Central_Brocal"),
        ("M3_Av_Aeropuerto_Isla_Central_SE_Nariz_Cesped", "M3_Av_Aeropuerto_Isla_Central_SE_Cesped"),
        ("M3_Av_Aeropuerto_Isla_Central_Nariz_Cesped", "M3_Av_Aeropuerto_Isla_Central_Cesped"),
    ):
        no = bpy.data.objects.get(nariz_nm)
        bo = bpy.data.objects.get(body_nm)
        if no is not None and bo is not None:
            bool_logs.extend(_bool_diff_xy(no, [bo]))

    # INTB_Verge_Front_Oeste vs Norte
    o_vn = bpy.data.objects.get("INTB_Verge_Front_Norte")
    o_vo = bpy.data.objects.get("INTB_Verge_Front_Oeste")
    if o_vn is not None and o_vo is not None:
        bool_logs.extend(_bool_diff_xy(o_vo, [o_vn]))

    report["z_adjusts"] = z_adjusts
    report["boolean_ops_count"] = len(bool_logs)
    report["boolean_ops_failed"] = [b for b in bool_logs if not b["ok"]]

    # ------------------------------------------------------------------
    # 8) GATE 2 — Recalcular normales -Z -> +Z como paso final
    # ------------------------------------------------------------------
    report["normals_fixed"] = _fix_neg_z_normals_all()


def latlon_to_enu_list(coords: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    return [latlon_to_enu(lat, lon) for lat, lon in coords]


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Empate vial B1+B2+B3 (VIAL_W1) para 8/8 Gates PASS")
    p.add_argument("--output", required=True)
    p.add_argument("--report-json", default="")
    return p.parse_args(argv)


def main() -> None:
    t0 = time.time()
    args = _parse_args()
    out_path = os.path.abspath(args.output)
    report: dict[str, Any] = {
        "worker_id": "VIAL_W1",
        "script": "reconstruir_vialidad_empate_b123.py",
        "output_blend": out_path,
    }
    _rebuild_empate(report)
    bpy.context.view_layer.update()
    report["elapsed_s"] = round(time.time() - t0, 2)
    report["total_scene_objects"] = len(bpy.context.scene.objects)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out_path, compress=True)
    fsize = os.path.getsize(out_path)
    report["output_bytes"] = fsize

    if args.report_json:
        rp = os.path.abspath(args.report_json)
        os.makedirs(os.path.dirname(rp), exist_ok=True)
        Path(rp).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(
        f"[EMPATE_B123_OK] saved={out_path} bytes={fsize} "
        f"bool_ops={report['boolean_ops_count']} bool_fail={len(report['boolean_ops_failed'])} "
        f"normals_fixed={len(report['normals_fixed'])} elapsed={report['elapsed_s']}s",
        flush=True,
    )


if __name__ == "__main__":
    main()
