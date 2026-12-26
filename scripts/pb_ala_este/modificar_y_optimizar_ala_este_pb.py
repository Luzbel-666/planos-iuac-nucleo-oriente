"""
Aplica las modificaciones geometricas validadas (extension +1.00 m bloque Este,
Auditorio Y<=34.75, Bano Norte 6.50x7.30 m, reubicacion puerta Este INAC, rodapies)
y optimizacion profunda (Auto Smooth, cap SUBSURF, instanciado seguro de mallas,
decimado de props pesados, deduplicacion SHA-256 y reescalado de texturas 4K)
sobre escenas/escena_ala_este_planta_baja.blend (Blender 3.6 LTS).
"""
from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from collections import defaultdict
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector

BLEND_PATH = Path(r"c:\Users\javie\OneDrive\Escritorio\Javier\IUAC\Planos IUAC\escenas\escena_ala_este_planta_baja.blend")


# ---------------------------------------------------------------------------
# UTILIDADES
# ---------------------------------------------------------------------------
def world_bbox_tree(root: bpy.types.Object) -> tuple[float, float, float, float, float, float]:
    objs = [root]
    q = [root]
    while q:
        cur = q.pop()
        for ch in cur.children:
            objs.append(ch)
            q.append(ch)
    xs, ys, zs = [], [], []
    for o in objs:
        if o.type == "MESH" and o.data and len(o.data.vertices) > 0:
            mw = o.matrix_world
            for c in o.bound_box:
                p = mw @ Vector(c)
                xs.append(p.x)
                ys.append(p.y)
                zs.append(p.z)
        else:
            p = o.matrix_world.translation
            xs.append(p.x)
            ys.append(p.y)
            zs.append(p.z)
    return min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)


def world_bbox_obj(obj: bpy.types.Object) -> tuple[float, float, float, float, float, float]:
    mw = obj.matrix_world
    pts = [mw @ Vector(c) for c in obj.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def ensure_single_user(obj: bpy.types.Object) -> None:
    if obj.type == "MESH" and obj.data and obj.data.users > 1:
        obj.data = obj.data.copy()


def edit_verts_world(obj: bpy.types.Object, fn) -> int:
    if not obj or obj.type != "MESH" or not obj.data:
        return 0
    ensure_single_user(obj)
    mw = obj.matrix_world.copy()
    mw_inv = mw.inverted()
    changed = 0
    for v in obj.data.vertices:
        pw = mw @ v.co
        nw = fn(pw.copy())
        if (nw - pw).length > 1e-6:
            v.co = mw_inv @ nw
            changed += 1
    if changed:
        obj.data.update()
    return changed


def shift_obj_world(obj: bpy.types.Object, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> None:
    if not obj:
        return
    obj.matrix_world.translation.x += dx
    obj.matrix_world.translation.y += dy
    obj.matrix_world.translation.z += dz


def delete_tree(obj: bpy.types.Object | None) -> int:
    if not obj:
        return 0
    to_del = []
    q = [obj]
    while q:
        cur = q.pop()
        to_del.append(cur)
        for ch in cur.children:
            q.append(ch)
    for o in reversed(to_del):
        bpy.data.objects.remove(o, do_unlink=True)
    return len(to_del)


def duplicate_obj(src: bpy.types.Object, new_name: str) -> bpy.types.Object:
    cp = src.copy()
    cp.name = new_name
    if src.data:
        cp.data = src.data.copy()
    for col in src.users_collection:
        col.objects.link(cp)
    cp.parent = src.parent
    cp.matrix_parent_inverse = src.matrix_parent_inverse.copy()
    cp.matrix_basis = src.matrix_basis.copy()
    return cp


def has_ancestor_in(obj: bpy.types.Object, names: set[str]) -> bool:
    cur = obj
    while cur:
        if cur.name in names:
            return True
        cur = cur.parent
    return False


def in_collection_prefix(obj: bpy.types.Object, prefixes: tuple[str, ...]) -> bool:
    for c in obj.users_collection:
        if c.name.startswith(prefixes):
            return True
    return False


# ---------------------------------------------------------------------------
# FASE A: MODIFICACIONES GEOMETRICAS (coordenadas RAW Blender)
# ---------------------------------------------------------------------------
def phase_a_geometry() -> dict[str, int]:
    bpy.context.view_layer.update()
    stats = defaultdict(int)
    ppv = bpy.data.objects["Paredes_Puertas_Ventanas"]
    pgr = bpy.data.objects["Pisos_Gradas_Rampa"]
    tled = bpy.data.objects["02_Techos_LED"]
    mobg = bpy.data.objects["04_Mobiliario_Guia"]

    # --- A1. Bloque Este +1.00 m ---
    skip_ppv = {
        "Rodapies_Faltantes_Globales", "Muros_Zocalo_Nivel_Infill",
        "Mesh_650", "Mesh_651", "Mesh_652",
        "Mesh_803", "Mesh_804", "Mesh_805",
        "Mesh_830", "Mesh_831", "Mesh_832",
    }
    for ch in list(ppv.children):
        if ch.name in skip_ppv:
            continue
        x0, x1, y0, y1, _, _ = world_bbox_tree(ch)
        cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
        in_banos = (19.15 <= cx <= 26.40 and 9.90 <= cy <= 14.62 and x0 >= 19.10 and y1 <= 14.65)
        in_serv = ((24.20 <= cx <= 26.25 and 14.52 <= cy <= 17.48) or ch.name == "Puerta_w_serv_w_0")
        in_lkm = (16.35 <= cx <= 26.25 and 17.40 <= cy <= 26.55 and x0 >= 16.30 and y1 <= 26.62)
        if in_banos or in_serv or in_lkm:
            shift_obj_world(ch, dx=1.00)
            stats["A1_ppv_shifted"] += 1

    # Mesh_650..652 (muro Norte Aula Juliett): clamp izquierdo -> 27.33
    for nm in ("Mesh_650", "Mesh_651", "Mesh_652"):
        o = bpy.data.objects.get(nm)
        if o:
            edit_verts_world(o, lambda p: Vector((27.33 if p.x < 27.33 else p.x, p.y, p.z)))
            stats["A1_juliett_clamped"] += 1

    # Pisos_Gradas_Rampa
    for nm in ("Mesh_18", "Mesh_19", "Mesh_20", "Mesh_21", "Mesh_24", "Mesh_25"):
        o = bpy.data.objects.get(nm)
        if o:
            shift_obj_world(o, dx=1.00)
            stats["A1_floor_shifted"] += 1
    for nm in ("Mesh_15", "Mesh_16", "Mesh_17", "Mesh_22", "Mesh_23", "Mesh_38", "Mesh_48", "Mesh_49", "Mesh_50"):
        o = bpy.data.objects.get(nm)
        if o:
            x0, x1, _, _, _, _ = world_bbox_obj(o)
            xm = (x0 + x1) * 0.5
            edit_verts_world(o, lambda p, m=xm: Vector((p.x + 1.00 if p.x > m else p.x, p.y, p.z)))
            stats["A1_floor_stretched"] += 1

    # 02_Techos_LED
    skip_tled_shift = {
        "Mesh_1089", "Mesh_1090", "Mesh_1091", "Mesh_1092", "Mesh_1093", "Mesh_1094",
        "Mesh_1095", "Mesh_1096", "Mesh_1097", "Mesh_1098", "Mesh_1099", "Mesh_1100", "Mesh_1101",
        "Mesh_1122", "Mesh_1123", "Mesh_1124", "Mesh_1125", "Mesh_1126", "Mesh_1127", "Mesh_1128",
        "Mesh_1056", "Mesh_1057", "Mesh_1058", "Mesh_1059",
    }
    stretch_tled_pasillo = {"Mesh_1056", "Mesh_1057", "Mesh_1058"}
    for ch in list(tled.children):
        if ch.name in stretch_tled_pasillo:
            edit_verts_world(ch, lambda p: Vector((p.x + 1.00 if p.x > 20.0 else p.x, p.y, p.z)))
            stats["A1_ceil_stretched"] += 1
            continue
        if ch.name in skip_tled_shift or ch.name.startswith(("Mesh_1157", "Mesh_1158", "Mesh_1159", "Mesh_1160", "Mesh_1161", "Mesh_1164", "Mesh_1165", "Mesh_1166", "Mesh_1167", "Mesh_1168", "Mesh_1169", "Mesh_117", "Mesh_118", "Mesh_1190", "Mesh_1191")):
            continue
        x0, x1, y0, y1, _, _ = world_bbox_tree(ch)
        if ch.name == "Mesh_1060" or (x0 >= 16.40 and y0 >= 9.95 and y1 <= 26.55 and x1 <= 26.30):
            shift_obj_world(ch, dx=1.00)
            stats["A1_ceil_shifted"] += 1
        elif 15.30 <= x0 <= 15.70 and 16.30 <= x1 <= 16.70 and y0 >= 17.40 and y1 <= 26.60:
            edit_verts_world(ch, lambda p: Vector((p.x + 1.00 if p.x > 16.0 else p.x, p.y, p.z)))
            stats["A1_ceil_stretched"] += 1

    # Mobiliario, luces, senalizacion y VideoBeams (direct children de 04_Mobiliario_Guia + roots)
    root_skip = {"01_Estructura", "02_Techos_LED", "04_Mobiliario_Guia", "Mesh_0"}
    candidates = list(mobg.children) + [
        o for o in bpy.data.objects
        if o.parent is None and o.name not in root_skip and o.type != "CAMERA"
        and not in_collection_prefix(o, ("Coord_Tpl_", "Serv_Tpl_", "Taller_Tpl_", "Template_", "Tpl_", "Bano_Hombre_Tpl_", "RecepDir_Tpl_", "RecP_Tpl_"))
    ]
    for o in candidates:
        x0, x1, y0, y1, _, _ = world_bbox_tree(o)
        cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
        if (
            (19.00 <= cx <= 26.50 and 9.90 <= cy <= 14.65)
            or (24.30 <= cx <= 26.30 and 14.50 <= cy <= 17.50)
            or (16.30 <= cx <= 26.30 and 17.35 <= cy <= 26.60)
        ):
            shift_obj_world(o, dx=1.00)
            stats["A1_props_shifted"] += 1

    bpy.context.view_layer.update()

    # --- A2. Auditorio (X_esc in [-3.00, 15.50], Y_esc in [29.00, 34.75]) ---
    for nm in ("Mesh_849", "Mesh_850", "Mesh_851"):
        o = bpy.data.objects.get(nm)
        if o:
            edit_verts_world(o, lambda p: Vector((p.x, min(p.y, 34.82), p.z)))
    for nm in ("Mesh_852", "Mesh_853", "Mesh_854"):
        o = bpy.data.objects.get(nm)
        if o:
            shift_obj_world(o, dy=-2.25)
            bpy.context.view_layer.update()
            edit_verts_world(o, lambda p: Vector((min(p.x, 15.43), p.y, p.z)))
    for nm in ("Mesh_855", "Mesh_856", "Mesh_857", "Mesh_881", "Mesh_882"):
        stats["A2_deleted"] += delete_tree(bpy.data.objects.get(nm))
    for nm in ("Mesh_31", "Mesh_1164"):
        o = bpy.data.objects.get(nm)
        if o:
            edit_verts_world(o, lambda p: Vector((min(p.x, 15.50), min(p.y, 34.75), p.z)))

    # LED coves Auditorio
    o = bpy.data.objects.get("Mesh_1165")
    if o:
        edit_verts_world(o, lambda p: Vector((min(p.x, 15.36), p.y, p.z)))
    o = bpy.data.objects.get("Mesh_1166")
    if o:
        shift_obj_world(o, dy=-2.25)
        bpy.context.view_layer.update()
        edit_verts_world(o, lambda p: Vector((min(p.x, 15.36), p.y, p.z)))
    o = bpy.data.objects.get("Mesh_1167")
    if o:
        edit_verts_world(o, lambda p: Vector((p.x, min(p.y, 34.61), p.z)))
    o = bpy.data.objects.get("Mesh_1168")
    if o:
        shift_obj_world(o, dx=-1.50)
        bpy.context.view_layer.update()
        edit_verts_world(o, lambda p: Vector((p.x, min(p.y, 34.61), p.z)))

    for nm in ("Mesh_1187", "Mesh_1188", "Mesh_1189"):
        stats["A2_deleted"] += delete_tree(bpy.data.objects.get(nm))
    for i in range(1169, 1187):
        o = bpy.data.objects.get(f"Mesh_{i}")
        if not o:
            continue
        _, _, y0, y1, _, _ = world_bbox_obj(o)
        cy = (y0 + y1) * 0.5
        if cy < 31.5:
            new_cy = 30.10
        elif cy < 34.5:
            new_cy = 31.88
        else:
            new_cy = 33.65
        shift_obj_world(o, dy=(new_cy - cy))

    for nm, nx, ny in (("Luz_Auditorio_W", 3.20, 31.88), ("Luz_Auditorio_E", 10.50, 31.88)):
        o = bpy.data.objects.get(nm)
        if o:
            o.matrix_world.translation.x = nx
            o.matrix_world.translation.y = ny

    # Tarima + escalones + podio + accent wall
    def remap_y(val: float, y0_old: float, y1_old: float, y0_new: float, y1_new: float) -> float:
        t = (val - y0_old) / (y1_old - y0_old)
        t = max(0.0, min(1.0, t))
        return y0_new + t * (y1_new - y0_new)

    tar1 = bpy.data.objects.get("Mobiliario_tarima_001")
    if tar1:
        shift_obj_world(tar1, dx=-1.50)
        bpy.context.view_layer.update()
        q = [tar1]
        while q:
            cur = q.pop()
            if cur.type == "MESH" and cur.data:
                edit_verts_world(cur, lambda p: Vector((p.x, remap_y(p.y, 29.08, 36.92, 29.08, 34.67), p.z)))
            q.extend(cur.children)
    for nm in ("Mobiliario_tarima_002", "Mobiliario_tarima_003", "Mobiliario_tarima_004", "Mobiliario_tarima_005", "Mobiliario_podium_001"):
        shift_obj_world(bpy.data.objects.get(nm), dx=-1.50)
    aw = bpy.data.objects.get("Mobiliario_accent_wall_002")
    if aw:
        shift_obj_world(aw, dx=-1.50)
        bpy.context.view_layer.update()
        q = [aw]
        while q:
            cur = q.pop()
            if cur.type == "MESH" and cur.data:
                edit_verts_world(cur, lambda p: Vector((p.x, remap_y(p.y, 30.20, 35.80, 29.60, 34.15), p.z)))
            q.extend(cur.children)

    # Sillas de Auditorio: borrar fila >35.00 (20 sillas) y remapear las 8 filas restantes
    col_s = bpy.data.collections.get("Auditorio_Sillas_Estudiantes")
    if col_s:
        row_map = [
            (30.22, 29.95), (30.76, 30.49), (31.30, 31.03), (31.84, 31.57),
            (32.38, 32.57), (33.62, 33.11), (34.16, 33.65), (34.70, 34.19),
        ]
        chair_roots = [o for o in list(col_s.objects) if o.parent is None or o.parent not in col_s.objects]
        for ch in chair_roots:
            ly = ch.matrix_world.translation.y
            if ly > 35.00:
                stats["A2_chairs_deleted"] += delete_tree(ch)
            else:
                nearest_old, target_new = min(row_map, key=lambda pair: abs(ly - pair[0]))
                shift_obj_world(ch, dx=-0.40, dy=(target_new - ly))
                stats["A2_chairs_moved"] += 1

    bpy.context.view_layer.update()

    # --- A3. Puerta Este INAC (X=15.50) ---
    for nm in ("Mesh_788", "Mesh_789"):
        o = bpy.data.objects.get(nm)
        if o:
            dup = duplicate_obj(o, f"{nm}_top")
            bpy.context.view_layer.update()
            edit_verts_world(o, lambda p: Vector((p.x, min(p.y, 27.00), p.z)))
            edit_verts_world(dup, lambda p: Vector((p.x, max(p.y, 27.84), p.z)))
            stats["A3_inac_split"] += 1
    for nm in ("Mesh_790", "Mesh_791", "Mesh_792", "Mesh_793", "Mesh_794", "Mesh_795", "Puerta_w_corr_w_0"):
        shift_obj_world(bpy.data.objects.get(nm), dy=-1.08)

    bpy.context.view_layer.update()

    # --- A4. Bano Norte (X_esc in [15.50, 22.00], Y_esc in [28.00, 35.30]) ---
    for nm in ("Mesh_809", "Mesh_810", "Mesh_811"):
        o = bpy.data.objects.get(nm)
        if o:
            shift_obj_world(o, dx=-1.50)
            bpy.context.view_layer.update()
            edit_verts_world(o, lambda p: Vector((p.x, 35.30 if p.y > 34.90 else p.y, p.z)))
    for nm in ("Mesh_833", "Mesh_834", "Mesh_835"):
        o = bpy.data.objects.get(nm)
        if o:
            shift_obj_world(o, dx=1.50)
            bpy.context.view_layer.update()
            edit_verts_world(o, lambda p: Vector((p.x, 35.30 if p.y > 34.90 else p.y, p.z)))
    for nm in ("Mesh_830", "Mesh_831", "Mesh_832"):
        shift_obj_world(bpy.data.objects.get(nm), dx=1.50)
    for nm in ("Mesh_803", "Mesh_804", "Mesh_805"):
        o = bpy.data.objects.get(nm)
        if o:
            def _fix_803(p: Vector) -> Vector:
                nx = p.x
                if nx < 21.0:
                    nx = 22.07
                elif nx > 25.0:
                    nx += 1.00
                return Vector((nx, p.y, p.z))
            edit_verts_world(o, _fix_803)
    for nm in ("Mesh_801", "Mesh_802"):
        stats["A4_deleted"] += delete_tree(bpy.data.objects.get(nm))
    for nm in ("Mesh_836", "Mesh_837"):
        o = bpy.data.objects.get(nm)
        if o:
            edit_verts_world(o, lambda p: Vector((15.57 if p.x < 17.20 else p.x, p.y, p.z)))
    for nm in ("Mesh_839", "Mesh_840"):
        o = bpy.data.objects.get(nm)
        if o:
            edit_verts_world(o, lambda p: Vector((21.93 if p.x > 20.30 else p.x, p.y, p.z)))

    # Muro Norte + Ventana Bano Norte (Mesh_812..829)
    for i in range(812, 830):
        o = bpy.data.objects.get(f"Mesh_{i}")
        if not o:
            continue
        shift_obj_world(o, dy=0.22)
        bpy.context.view_layer.update()
        if i in (812, 813, 819):
            edit_verts_world(o, lambda p: Vector((15.57 if p.x < 17.15 else p.x, p.y, p.z)))
        elif i in (817, 818, 822):
            edit_verts_world(o, lambda p: Vector((21.93 if p.x > 20.35 else p.x, p.y, p.z)))

    # Cubiculos WC + Cambiador (dx=-1.50) y 3 Duchas (dx=-1.50, dy=+0.22)
    skip_bn_int = {f"Mesh_{i}" for i in range(809, 836)} | {"Rodapies_Faltantes_Globales", "Muros_Zocalo_Nivel_Infill", "Mesh_852", "Mesh_853", "Mesh_854"}
    for ch in list(ppv.children):
        if ch.name in skip_bn_int:
            continue
        if ch.name in ("Puerta_w_bd_wc_front_0", "Puerta_w_bd_wc_front_1", "Puerta_w_bd_wc_front_2", "Puerta_w_bd_camb_e_0"):
            shift_obj_world(ch, dx=-1.50)
            stats["A4_wc_moved"] += 1
            continue
        if ch.name in ("Puerta_w_bd_sh_front_0", "Puerta_w_bd_sh_front_1", "Puerta_w_bd_sh_front_2"):
            shift_obj_world(ch, dx=-1.50, dy=0.22)
            stats["A4_sh_moved"] += 1
            continue
        if ch.name.startswith("Mesh_"):
            x0, x1, y0, y1, _, _ = world_bbox_tree(ch)
            cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            if 17.0 <= cx <= 18.6 and 28.05 <= cy <= 33.40:
                shift_obj_world(ch, dx=-1.50)
                stats["A4_wc_moved"] += 1
            elif 17.0 <= cx <= 20.45 and 33.45 <= cy <= 34.95:
                shift_obj_world(ch, dx=-1.50, dy=0.22)
                stats["A4_sh_moved"] += 1

    bpy.context.view_layer.update()
    m885 = bpy.data.objects.get("Mesh_885")
    if m885:
        m885_c = duplicate_obj(m885, "Mesh_885_close")
        shift_obj_world(m885_c, dx=1.14)  # cierra ducha #3 en X=18.97
        stats["A4_sh_close"] += 1

    # Mobiliario interno Bano Norte (solo roots o hijos directos de 04_Mobiliario_Guia)
    bn_wc_names = {"Mobiliario_bench_simple_001"}
    bn_sh_names = {"Bano_Ducha_001", "Bano_Ducha_002", "Bano_Ducha_003"}
    bn_east_names = {"Bano_Lav004_Real_01", "Bano_Lav004_Real_02", "Bano_Lavamanos_004", "Mobiliario_bench_simple_002"}
    for o in list(bpy.data.objects):
        if o.parent is not None and o.parent != mobg:
            continue
        if o.name in bn_wc_names or o.name.startswith(("Bano_Inodoro_002", "Bano_Inodoro_003", "Bano_Inodoro_004")):
            shift_obj_world(o, dx=-1.50)
            stats["A4_bn_mob"] += 1
        elif o.name in bn_sh_names:
            shift_obj_world(o, dx=-1.50, dy=0.22)
            stats["A4_bn_mob"] += 1
        elif o.name in bn_east_names:
            shift_obj_world(o, dx=1.50)
            stats["A4_bn_mob"] += 1

    # Pisos y techos Bano Norte / Hall Norte
    for nm in ("Mesh_30", "Mesh_1190"):
        stats["A4_deleted"] += delete_tree(bpy.data.objects.get(nm))
    for nm in ("Mesh_26", "Mesh_1157"):
        o = bpy.data.objects.get(nm)
        if o:
            edit_verts_world(o, lambda p: Vector((
                15.50 if p.x < 18.0 else (22.00 if p.x > 19.5 else p.x),
                35.30 if p.y > 34.0 else p.y,
                p.z,
            )))
    for nm in ("Mesh_27", "Mesh_1160"):
        o = bpy.data.objects.get(nm)
        if o:
            edit_verts_world(o, lambda p: Vector((
                15.50 if p.x < 18.0 else (22.00 if p.x > 19.5 else p.x),
                p.y,
                p.z,
            )))
    # Luces/paneles y senal Bano Norte
    for nm, nx, ny in (("Luz_Banos_N", 18.75, 31.65), ("Mesh_1158", 18.75, 29.75), ("Mesh_1159", 18.75, 33.25), ("Mesh_1161", 18.75, 27.25)):
        o = bpy.data.objects.get(nm)
        if o:
            x0, x1, y0, y1, _, _ = world_bbox_tree(o)
            shift_obj_world(o, dx=nx - (x0 + x1) * 0.5, dy=ny - (y0 + y1) * 0.5)

    # --- A5. Rodapies_Faltantes_Globales ---
    rod = bpy.data.objects.get("Rodapies_Faltantes_Globales")
    if rod and rod.type == "MESH":
        ensure_single_user(rod)
        mw = rod.matrix_world.copy()
        mw_inv = mw.inverted()
        bm = bmesh.new()
        bm.from_mesh(rod.data)
        del_faces = []
        for f in bm.faces:
            fc = mw @ f.calc_center_median()
            if fc.x > 15.45 and fc.y > 34.80:
                del_faces.append(f)
        if del_faces:
            bmesh.ops.delete(bm, geom=del_faces, context="FACES")
            stats["A5_rod_faces_del"] = len(del_faces)
        for v in bm.verts:
            p = mw @ v.co
            dx = dy = 0.0
            if (19.10 <= p.x <= 26.45 and 9.90 <= p.y <= 14.65) or (24.20 <= p.x <= 26.30 and 14.50 <= p.y <= 17.50) or (16.30 <= p.x <= 26.30 and 17.40 <= p.y <= 26.60):
                dx = 1.00
            elif p.y > 36.50 and p.x <= 15.50:
                dy = -2.25
            elif 16.85 <= p.x <= 17.20 and 27.90 <= p.y <= 35.10:
                dx = -1.50
            elif 20.30 <= p.x <= 20.65 and 26.40 <= p.y <= 35.10:
                dx = 1.50
            if dx or dy:
                v.co = mw_inv @ Vector((p.x + dx, p.y + dy, p.z))
        bm.to_mesh(rod.data)
        bm.free()
        rod.data.update()

    bpy.context.view_layer.update()
    return dict(stats)


# ---------------------------------------------------------------------------
# FASE B: OPTIMIZACION (Auto Smooth, Subsurf, Instancing, Decimate, Texturas)
# ---------------------------------------------------------------------------
def phase_b_optimize() -> dict[str, object]:
    report: dict[str, object] = {}

    # B0. Metricas iniciales
    uniq_polys_before = sum(len(m.polygons) for m in bpy.data.meshes)
    uniq_meshes_before = len(bpy.data.meshes)
    packed_mb_before = sum(len(im.packed_file.data) for im in bpy.data.images if im.packed_file) / 1e6

    # B1. Auto Smooth fix
    auto_fixed = 0
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.data:
            continue
        if any(md.type in ("WEIGHTED_NORMAL", "BEVEL") for md in o.modifiers):
            if not o.data.use_auto_smooth:
                o.data.use_auto_smooth = True
                auto_fixed += 1
    report["auto_smooth_fixed"] = auto_fixed

    # B2. Cap SUBSURF
    subsurf_removed = 0
    subsurf_clamped = 0
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.data:
            continue
        base_p = len(o.data.polygons)
        for md in list(o.modifiers):
            if md.type == "SUBSURF":
                if base_p >= 2000:
                    o.modifiers.remove(md)
                    subsurf_removed += 1
                else:
                    if md.levels > 1 or md.render_levels > 1:
                        md.levels = min(md.levels, 1)
                        md.render_levels = min(md.render_levels, 1)
                        subsurf_clamped += 1
    report["subsurf_removed"] = subsurf_removed
    report["subsurf_clamped"] = subsurf_clamped

    # B3. Safe Mesh Instancing (omite 01_Estructura y 02_Techos_LED)
    mesh_users = defaultdict(list)
    for o in bpy.data.objects:
        if o.type == "MESH" and o.data:
            mesh_users[o.data].append(o)

    sig_to_canon: dict[tuple, bpy.types.Mesh] = {}
    instanced_links = 0
    for m, users in mesh_users.items():
        if len(m.vertices) == 0:
            continue
        if any(has_ancestor_in(u, {"01_Estructura", "02_Techos_LED"}) for u in users):
            continue
        # Usar solo usuarios elegibles y si todos tienen el mismo numero de vertices/materiales
        vs = m.vertices
        n_v = len(vs)
        xs = [v.co.x for v in vs]
        ys = [v.co.y for v in vs]
        zs = [v.co.z for v in vs]
        bmin = (round(min(xs), 3), round(min(ys), 3), round(min(zs), 3))
        bmax = (round(max(xs), 3), round(max(ys), 3), round(max(zs), 3))
        cent = (round(sum(xs) / n_v, 3), round(sum(ys) / n_v, 3), round(sum(zs) / n_v, 3))
        step = max(1, n_v // 8)
        sample = tuple((round(vs[i].co.x, 3), round(vs[i].co.y, 3), round(vs[i].co.z, 3)) for i in range(0, n_v, step)[:8])
        mat_sig = tuple(mat.name if mat else "" for mat in m.materials)
        sig = (n_v, len(m.polygons), bmin, bmax, cent, mat_sig, len(m.uv_layers), sample)
        if sig in sig_to_canon:
            canon = sig_to_canon[sig]
            if m != canon:
                for u in users:
                    u.data = canon
                    instanced_links += 1
        else:
            sig_to_canon[sig] = m
    report["instanced_links"] = instanced_links

    # B4. Decimate ultra-heavy non-structural props
    mesh_users = defaultdict(list)
    for o in bpy.data.objects:
        if o.type == "MESH" and o.data:
            mesh_users[o.data].append(o)

    small_kw = ("book", "mug", "cup", "saucer", "nut", "bolt", "caliper", "firstaid", "paper", "towel", "crate", "pot", "lamp", "honeycomb", "planter", "tree")
    decimated_count = 0
    decimated_saved = 0
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for m, users in list(mesh_users.items()):
        pcount = len(m.polygons)
        if pcount <= 4000:
            continue
        if any(has_ancestor_in(u, {"01_Estructura", "02_Techos_LED"}) for u in users):
            continue
        if any(in_collection_prefix(u, ("Logos_Recepcion_3D", "Senalizacion_Arquitectonica")) for u in users):
            continue
        if any(md.type in ("NODES", "ARMATURE") for u in users for md in u.modifiers):
            continue
        combined_name = (m.name + " " + " ".join(u.name for u in users[:3])).lower()
        is_small = any(k in combined_name for k in small_kw)
        if m.name == "tree.001":
            target = 20000
        elif m.name == "Mesh_Mobiliario_planter":
            target = 10000
        elif m.name in ("Plane.524", "Plane.526"):
            target = 2500
        elif pcount > 12000:
            target = 7000
        elif is_small:
            target = 1500
        else:
            continue
        if pcount <= target * 1.15:
            continue
        ratio = max(0.03, min(0.90, target / float(pcount)))
        # Crear objeto temporal sin modificadores para decimar limpiamente la malla base
        tmp_obj = bpy.data.objects.new("_tmp_dec", m.copy())
        bpy.context.scene.collection.objects.link(tmp_obj)
        md = tmp_obj.modifiers.new(name="_dec", type="DECIMATE")
        md.decimate_type = "COLLAPSE"
        md.ratio = ratio
        md.use_collapse_triangulate = False
        depsgraph.update()
        eval_obj = tmp_obj.evaluated_get(depsgraph)
        new_mesh = bpy.data.meshes.new_from_object(eval_obj)
        new_mesh.name = m.name + "_opt"
        # Asegurar materiales identicos
        if len(new_mesh.polygons) > 10 and len(new_mesh.polygons) < pcount:
            for u in users:
                u.data = new_mesh
            decimated_count += 1
            decimated_saved += (pcount - len(new_mesh.polygons))
        else:
            bpy.data.meshes.remove(new_mesh)
        bpy.data.objects.remove(tmp_obj, do_unlink=True)
    report["decimated_meshes"] = decimated_count
    report["decimated_polys_saved"] = decimated_saved

    # B5. Deduplicar SHA-256 y reescalar texturas empaquetadas >= target_max
    sha_to_canon: dict[str, bpy.types.Image] = {}
    remap_img: dict[bpy.types.Image, bpy.types.Image] = {}
    for im in list(bpy.data.images):
        if not im.packed_file:
            continue
        h = hashlib.sha256(im.packed_file.data).hexdigest()
        if h in sha_to_canon:
            remap_img[im] = sha_to_canon[h]
        else:
            sha_to_canon[h] = im
    if remap_img:
        for mat in bpy.data.materials:
            if mat.use_nodes and mat.node_tree:
                for n in mat.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image in remap_img:
                        n.image = remap_img[n.image]
    report["dedup_images"] = len(remap_img)

    # Reescalado con Blender nativo img.scale() -> guarda PNG/JPEG en temp y re-empaqueta
    signage_kw = ("iuac", "inac", "baer", "senal", "logo", "cartel", "mapa", "pizarra", "letrero", "bandera", "escudo", "poster", "cuadro", "pantalla")
    small_tex_kw = (
        "coffee", "mug", "cup", "saucer", "book", "stubbs", "stieglitz", "keyboard",
        "circuit_board", "pcb", "firstaid", "bottle", "spray", "soap", "towel", "trash",
        "bin", "folder", "notebook", "mouse", "caliper", "multimeter", "oscilloscope",
        "tool", "wrench", "plier", "broom", "mop", "pail", "sponge", "paper",
    )
    used_imgs = set()
    for mat in bpy.data.materials:
        if mat.use_nodes and mat.node_tree:
            for n in mat.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image:
                    used_imgs.add(n.image)

    tmp_dir = Path(tempfile.mkdtemp(prefix="iuac_tex_opt_"))
    resized_count = 0
    saved_bytes = 0
    orig_quality = bpy.context.scene.render.image_settings.quality
    bpy.context.scene.render.image_settings.quality = 88
    try:
        for im in used_imgs:
            if not im.packed_file:
                continue
            w, h = im.size[0], im.size[1]
            if w <= 0 or h <= 0:
                continue
            nm = im.name.lower()
            if any(k in nm for k in signage_kw):
                t_max = 2048
            elif any(k in nm for k in small_tex_kw):
                t_max = 512
            else:
                t_max = 1024
            old_bytes = len(im.packed_file.data)
            if max(w, h) <= t_max and old_bytes < 4_000_000:
                continue
            scale = min(1.0, t_max / float(max(w, h)))
            nw, nh = max(64, int(round(w * scale))), max(64, int(round(h * scale)))
            cs_name = im.colorspace_settings.name
            is_noncolor = (cs_name.lower() != "srgb") or any(k in nm for k in ("nor", "normal", "rough", "metal", "ao", "alpha", "disp", "height", "bump"))
            # Comprobar alpha real
            has_alpha = False
            if not is_noncolor and im.channels >= 4:
                px_arr = np.empty(w * h * 4, dtype=np.float32)
                im.pixels.foreach_get(px_arr)
                if float(px_arr[3::4].min()) < 0.99:
                    has_alpha = True
            fmt = "PNG" if (is_noncolor or has_alpha) else "JPEG"
            ext = ".png" if fmt == "PNG" else ".jpg"
            # Solo reemplazar si efectivamente baja tamano
            tmp_path = tmp_dir / f"{resized_count:04d}{ext}"
            orig_fp = im.filepath
            orig_fmt = im.file_format
            im_copy = im.copy()
            im_copy.colorspace_settings.name = cs_name
            if (nw, nh) != (w, h):
                im_copy.scale(nw, nh)
            im_copy.file_format = fmt
            im_copy.filepath_raw = str(tmp_path)
            im_copy.save()
            bpy.data.images.remove(im_copy)
            if tmp_path.exists():
                new_bytes = tmp_path.stat().st_size
                if new_bytes < old_bytes * 0.95:
                    im.unpack(method="REMOVE")
                    im.filepath = str(tmp_path)
                    im.reload()
                    im.colorspace_settings.name = cs_name
                    im.pack()
                    im.filepath = orig_fp
                    im.file_format = orig_fmt
                    resized_count += 1
                    saved_bytes += (old_bytes - new_bytes)
    finally:
        bpy.context.scene.render.image_settings.quality = orig_quality
        shutil.rmtree(tmp_dir, ignore_errors=True)

    report["resized_images"] = resized_count
    report["tex_saved_mb"] = round(saved_bytes / 1e6, 2)

    # B6. Purga huerfanos
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    bpy.context.view_layer.update()

    report["uniq_meshes_before"] = uniq_meshes_before
    report["uniq_meshes_after"] = len(bpy.data.meshes)
    report["uniq_polys_before"] = uniq_polys_before
    report["uniq_polys_after"] = sum(len(m.polygons) for m in bpy.data.meshes)
    report["packed_mb_before"] = round(packed_mb_before, 2)
    report["packed_mb_after"] = round(sum(len(im.packed_file.data) for im in bpy.data.images if im.packed_file) / 1e6, 2)
    return report


def verify_and_print(geo_stats: dict, opt_report: dict) -> None:
    ppv = bpy.data.objects["Paredes_Puertas_Ventanas"]
    max_y = max(world_bbox_obj(o)[3] for o in ppv.children if o.type == "MESH" and o.name not in ("Rodapies_Faltantes_Globales", "Muros_Zocalo_Nivel_Infill"))
    max_x = max(world_bbox_obj(o)[1] for o in ppv.children if o.type == "MESH" and o.name not in ("Rodapies_Faltantes_Globales", "Muros_Zocalo_Nivel_Infill"))
    col_s = bpy.data.collections.get("Auditorio_Sillas_Estudiantes")
    chairs = [o for o in col_s.objects if o.parent is None or o.parent not in col_s.objects] if col_s else []
    max_chair_y = max(o.matrix_world.translation.y for o in chairs) if chairs else 0.0
    print("=== GEO STATS ===")
    for k, v in sorted(geo_stats.items()):
        print(f"  {k}: {v}")
    print(f"  CHECK max_Y_wall={max_y:.2f} (<=35.34), max_X_wall={max_x:.2f} (<=30.10), chairs={len(chairs)} (80), max_chair_Y={max_chair_y:.2f} (<=34.50)")
    print("=== OPT REPORT ===")
    for k, v in opt_report.items():
        print(f"  {k}: {v}")
    assert max_y <= 35.35, f"Muro excede Y=35.35: {max_y}"
    assert max_x <= 30.20, f"Muro excede X=30.20: {max_x}"
    assert len(chairs) == 80, f"Sillas Auditorio esperadas 80, hay {len(chairs)}"
    assert max_chair_y <= 34.50, f"Silla excede Y=34.50: {max_chair_y}"


def main() -> None:
    size_before = BLEND_PATH.stat().st_size / 1e6
    geo_stats = phase_a_geometry()
    opt_report = phase_b_optimize()
    verify_and_print(geo_stats, opt_report)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH), compress=True)
    size_after = BLEND_PATH.stat().st_size / 1e6
    print(f"=== FILE SIZE: {size_before:.2f} MB -> {size_after:.2f} MB (saved {size_before - size_after:.2f} MB) ===")


if __name__ == "__main__":
    main()
