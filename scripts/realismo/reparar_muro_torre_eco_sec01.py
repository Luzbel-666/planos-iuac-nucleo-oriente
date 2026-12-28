"""
Reparacion quirurgica idempotente en SEC_01 (10_MAESTRO_REALISMO_L4.blend):
- Sella cara exterior Oeste de Torre_Antigua_Nucleo_Int (dano Boolean EXACT).
- Sella junta exterior de 0.18 m entre PA_Airside_Aula_Eco y Torre_Antigua_Nucleo_Int.
- Baja zocalo base de PA_Airside_Aula_Eco hasta Z=3.75 m (losa cubierta principal).
- Restaura dintel azul sobre PA_Airside_Eco_Vent2 (Z[6.90, 7.95]).

Reglas:
- NO usa Boolean modifiers; solo cajas manifold limpias no solapadas.
- Vincula slots de materiales ANTES de bm.to_mesh(me).
- Todos los objetos son hijos de INT_FINAL_Edificio_IUAC_Root con transform identidad.
- Valida 23 raycasts (13 Oeste + 7 Norte + 3 despeje interior) antes de guardar atomicamente.
"""

from __future__ import annotations

import math
import os
import sys
import bpy
import bmesh
from mathutils import Matrix, Vector


ROOT_NAME = "INT_FINAL_Edificio_IUAC_Root"
COL_TORRE = "02_Ext_Torre_Vidrio_y_TWR"
COL_AIRSIDE = "05_Ext_Fachada_Airside"

TARGET_NAMES = (
    "Torre_Antigua_Muro_Oeste_Sello_L4",
    "PA_Eco_Torre_Sello_Junta_Ext",
    "PA_Airside_Aula_Eco_Zocalo_Base",
    "PA_Airside_Eco_Vent2_Dintel_Sello",
)

TILE_SIZE = 1.2


def get_material(name: str) -> bpy.types.Material:
    mat = bpy.data.materials.get(name)
    if mat is None:
        raise RuntimeError(f"Material requerido no encontrado: {name}")
    return mat


def get_collection(name: str) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        raise RuntimeError(f"Coleccion requerida no encontrada: {name}")
    return col


def remove_existing(name: str) -> None:
    obj = bpy.data.objects.get(name)
    if obj is None:
        return
    me = obj.data if obj.type == "MESH" else None
    bpy.data.objects.remove(obj, do_unlink=True)
    if me is not None and me.users == 0:
        bpy.data.meshes.remove(me)


def find_layer_collection(root_lc: bpy.types.LayerCollection, name: str) -> bpy.types.LayerCollection | None:
    if root_lc.name == name:
        return root_lc
    for ch in root_lc.children:
        found = find_layer_collection(ch, name)
        if found is not None:
            return found
    return None


def assign_box_uv(bm: bmesh.types.BMesh, uv_layer, tile_size: float = TILE_SIZE) -> None:
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if ax >= ay and ax >= az:
                u, v = co.y / tile_size, co.z / tile_size
            elif ay >= ax and ay >= az:
                u, v = co.x / tile_size, co.z / tile_size
            else:
                u, v = co.x / tile_size, co.y / tile_size
            loop[uv_layer].uv = (u, v)


def build_boxes_object(
    name: str,
    boxes: list[tuple[float, float, float, float, float, float]],
    materials: list[bpy.types.Material],
    mat_selector,
    col: bpy.types.Collection,
    root: bpy.types.Object,
) -> bpy.types.Object:
    remove_existing(name)

    bm = bmesh.new()
    for (x0, x1, y0, y1, z0, z1) in boxes:
        cx = 0.5 * (x0 + x1)
        cy = 0.5 * (y0 + y1)
        cz = 0.5 * (z0 + z1)
        dx = x1 - x0
        dy = y1 - y0
        dz = z1 - z0
        mat_xform = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((dx, dy, dz, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=mat_xform)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()

    uv_layer = bm.loops.layers.uv.new("UVMap")
    assign_box_uv(bm, uv_layer, TILE_SIZE)

    for f in bm.faces:
        f.material_index = int(mat_selector(f))
        f.smooth = False

    me = bpy.data.meshes.new(name)
    # Asignar slots de materiales ANTES de bm.to_mesh(me)
    for m in materials:
        me.materials.append(m)

    bm.to_mesh(me)
    bm.free()
    me.update()

    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    obj.parent = root
    obj.matrix_parent_inverse.identity()
    obj.location = (0.0, 0.0, 0.0)
    obj.rotation_euler = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)
    obj.hide_viewport = False
    obj.hide_render = False
    return obj


def _hit_material_name(hit_obj: bpy.types.Object | None, face_idx: int) -> str:
    if hit_obj is None or hit_obj.type != "MESH":
        return ""
    if face_idx < 0 or face_idx >= len(hit_obj.data.polygons):
        return ""
    mi = hit_obj.data.polygons[face_idx].material_index
    mats = hit_obj.data.materials
    if 0 <= mi < len(mats) and mats[mi] is not None:
        return mats[mi].name
    return ""


def run_raycasts(root: bpy.types.Object, new_names: set[str]) -> tuple[int, int, list[str]]:
    vl = bpy.context.view_layer
    lc_sec01 = find_layer_collection(vl.layer_collection, "SEC_01_Edificio_IUAC_Fachada_y_Estructura")
    lc_sec02 = find_layer_collection(vl.layer_collection, "SEC_02_Interiores_IUAC")
    lc_sec02b = find_layer_collection(vl.layer_collection, "SEC_02B_PA_Planta_Alta")
    lc_torre = find_layer_collection(vl.layer_collection, COL_TORRE)
    lc_airside = find_layer_collection(vl.layer_collection, COL_AIRSIDE)

    tracked = [lc for lc in (lc_sec01, lc_sec02, lc_sec02b, lc_torre, lc_airside) if lc is not None]
    saved_exclude = {lc.name: lc.exclude for lc in tracked}

    M = root.matrix_world
    Mi = M.inverted()
    scene = bpy.context.scene

    passed = 0
    total = 0
    failures: list[str] = []

    def cast_local(p0: tuple[float, float, float], p1: tuple[float, float, float]):
        w0 = M @ Vector(p0)
        w1 = M @ Vector(p1)
        vec = w1 - w0
        total_dist = vec.length
        direction = vec.normalized()
        deps = bpy.context.evaluated_depsgraph_get()
        cur_w = w0.copy()
        traveled = 0.0
        for _ in range(20):
            rem = total_dist - traveled
            if rem <= 1e-4:
                break
            hit, loc, norm, idx, obj, mat = scene.ray_cast(deps, cur_w, direction, distance=rem)
            if not hit:
                return False, None, None, ""
            if obj is not None and (obj.hide_render or obj.name.startswith("IUAC_LD2_")):
                step = (loc - cur_w).length + 0.005
                traveled += step
                cur_w = cur_w + direction * step
                continue
            local_hit = Mi @ loc
            mat_name = _hit_material_name(obj, idx)
            return True, local_hit, obj, mat_name
        return False, None, None, ""

    try:
        # 1) Modo exterior VL_Exterior_Aereo_50km (SEC_01 activo, SEC_02 excluido)
        if lc_sec01:
            lc_sec01.exclude = False
        if lc_torre:
            lc_torre.exclude = False
        if lc_airside:
            lc_airside.exclude = False
        if lc_sec02:
            lc_sec02.exclude = True
        vl.update()

        west_tests = []
        for y in (24.5, 26.5, 28.0, 30.0, 32.0):
            west_tests.append((y, 9.20, -9.0, -5.0))
            west_tests.append((y, 10.80, -9.0, -5.0))
        for y in (31.20, 32.50):
            west_tests.append((y, 5.60, -9.0, -5.0))
        west_tests.append((26.50, 5.60, -6.10, -5.50))

        for y, z, x0, x1 in west_tests:
            total += 1
            hit, lp, obj, mat_name = cast_local((x0, y, z), (x1, y, z))
            ok = hit and abs(lp.x - (-6.00)) <= 0.02 and mat_name == "Pared_Azul_Rustica_TWR"
            tag = "PASS" if ok else "FAIL"
            info = f"hit={obj.name if obj else None} x={lp.x:.3f} mat={mat_name}" if hit else "MISS"
            print(f"[WEST {tag}] Y={y:.2f} Z={z:.2f} X[{x0:.2f}->{x1:.2f}] -> {info}")
            if ok:
                passed += 1
            else:
                failures.append(f"WEST Y={y:.2f} Z={z:.2f}: {info}")

        north_tests = [
            ("DintelVent2", -11.0, 7.40),
            ("DintelVent2", -9.0, 7.40),
            ("DintelVent2", -7.5, 7.40),
            ("Junta018", -6.09, 5.80),
            ("Junta018", -6.09, 7.40),
            ("ZocaloBase", -15.0, 4.15),
            ("ZocaloBase", -9.0, 4.15),
        ]
        for label, x, z in north_tests:
            total += 1
            hit, lp, obj, mat_name = cast_local((x, 34.0, z), (x, 28.0, z))
            ok = hit and abs(lp.y - 30.60) <= 0.02 and mat_name == "Pared_Estuco_Azul_Aviacion"
            tag = "PASS" if ok else "FAIL"
            info = f"hit={obj.name if obj else None} y={lp.y:.3f} mat={mat_name}" if hit else "MISS"
            print(f"[NORTH {label} {tag}] X={x:.2f} Z={z:.2f} -> {info}")
            if ok:
                passed += 1
            else:
                failures.append(f"NORTH {label} X={x:.2f} Z={z:.2f}: {info}")

        # 2) Modo interior (SEC_01 + SEC_02B activos)
        if lc_sec02:
            lc_sec02.exclude = False
        if lc_sec02b:
            lc_sec02b.exclude = False
        vl.update()

        # Despeje puerta Eco -> Vestibulo Norte
        total += 1
        hit, lp, obj, mat_name = cast_local((-6.50, 27.85, 5.60), (-5.50, 27.85, 5.60))
        hit_nm = obj.name if obj else None
        ok = (not hit) or (hit_nm not in new_names)
        print(f"[INT PuertaEco {'PASS' if ok else 'FAIL'}] -> hit={hit_nm} loc={tuple(round(v,3) for v in lp) if lp else None}")
        if ok:
            passed += 1
        else:
            failures.append(f"INT PuertaEco bloqueado por {hit_nm} en {lp}")

        # Despeje paso INT-5B
        total += 1
        hit, lp, obj, mat_name = cast_local((-6.50, 24.50, 5.60), (-5.50, 24.50, 5.60))
        hit_nm = obj.name if obj else None
        ok = (not hit) or (hit_nm not in new_names)
        print(f"[INT Paso5B {'PASS' if ok else 'FAIL'}] -> hit={hit_nm} loc={tuple(round(v,3) for v in lp) if lp else None}")
        if ok:
            passed += 1
        else:
            failures.append(f"INT Paso5B bloqueado por {hit_nm} en {lp}")

        # Despeje ventana Vent2 -> debe impactar Eco_StripWin_Vidrio o PA_Airside_Eco_Vent2_Vidrio en Z=6.65
        total += 1
        hit, lp, obj, mat_name = cast_local((-9.50, 30.00, 6.65), (-9.50, 31.20, 6.65))
        hit_nm = obj.name if obj else None
        ok = hit and hit_nm in ("Eco_StripWin_Vidrio", "PA_Airside_Eco_Vent2_Vidrio")
        print(f"[INT Vent2 {'PASS' if ok else 'FAIL'}] -> hit={hit_nm} loc={tuple(round(v,3) for v in lp) if lp else None}")
        if ok:
            passed += 1
        else:
            failures.append(f"INT Vent2 esperaba Eco_StripWin_Vidrio/PA_Airside_Eco_Vent2_Vidrio, recibio {hit_nm} en {lp}")

        # Check #24: IUAC_LD2_Vol_APP estrictamente dentro del recinto Piso 2 APP (sin relieve exterior)
        total += 1
        vol_app = bpy.data.objects.get("IUAC_LD2_Vol_APP")
        if vol_app is not None and vol_app.type == "MESH" and vol_app.data and vol_app.data.vertices:
            vl.update()
            l2r_v = Mi @ vol_app.matrix_world
            pts_v = [l2r_v @ v.co for v in vol_app.data.vertices]
            vx0, vx1 = min(p.x for p in pts_v), max(p.x for p in pts_v)
            vy0, vy1 = min(p.y for p in pts_v), max(p.y for p in pts_v)
            ok_v = (vx0 >= -5.75 and vx1 <= -0.22 and vy0 >= 27.30 and vy1 <= 33.05)
            info_v = f"X[{vx0:.3f},{vx1:.3f}] Y[{vy0:.3f},{vy1:.3f}]"
        else:
            ok_v = False
            info_v = "MISSING"
        print(f"[VOL IUAC_LD2_Vol_APP {'PASS' if ok_v else 'FAIL'}] -> {info_v}")
        if ok_v:
            passed += 1
        else:
            failures.append(f"VOL IUAC_LD2_Vol_APP fuera de limites APP: {info_v}")

        # Check #25: Piso2_Mirador_Barandal tiene los 6 barrotes verticales intermedios en tramos rectos
        total += 1
        mr_ob = bpy.data.objects.get("Piso2_Mirador_Barandal")
        if mr_ob is not None and mr_ob.type == "MESH" and mr_ob.data and mr_ob.data.vertices:
            vl.update()
            l2r_m = Mi @ mr_ob.matrix_world
            m_pts = [l2r_m @ v.co for v in mr_ob.data.vertices]
            expected_posts = [
                (x, y) for x in (-5.75, -0.05) for y in (33.625, 33.900, 34.175)
            ]
            missing_posts = []
            for px, py in expected_posts:
                found_bot = any(abs(p.x - px) < 0.04 and abs(p.y - py) < 0.04 and abs(p.z - 8.040) < 0.04 for p in m_pts)
                found_top = any(abs(p.x - px) < 0.04 and abs(p.y - py) < 0.04 and abs(p.z - 9.020) < 0.04 for p in m_pts)
                if not (found_bot and found_top):
                    missing_posts.append((px, py))
            ok_m = len(missing_posts) == 0
            info_m = f"present={6 - len(missing_posts)}/6 missing={missing_posts}"
        else:
            ok_m = False
            info_m = "MISSING"
        print(f"[RAIL Piso2_Mirador_Barandal {'PASS' if ok_m else 'FAIL'}] -> {info_m}")
        if ok_m:
            passed += 1
        else:
            failures.append(f"RAIL Piso2_Mirador_Barandal incompleto: {info_m}")
    finally:
        for lc in tracked:
            lc.exclude = saved_exclude[lc.name]
        vl.update()

    return passed, total, failures


def main() -> None:
    blend_path = bpy.data.filepath
    if not blend_path:
        raise RuntimeError("Este script debe ejecutarse abriendo 10_MAESTRO_REALISMO_L4.blend")
    norm = blend_path.replace("\\", "/")
    if "09_MAESTRO_REALISMO.blend" in norm or "11_MAESTRO_STORYBOARD" in norm:
        raise RuntimeError(f"Archivo protegido, abortando: {blend_path}")

    root = bpy.data.objects.get(ROOT_NAME)
    if root is None:
        raise RuntimeError(f"No se encontro {ROOT_NAME}")

    col_torre = get_collection(COL_TORRE)
    col_airside = get_collection(COL_AIRSIDE)

    m_rustic = get_material("Pared_Azul_Rustica_TWR")
    m_plafon = get_material("Plafon_Blanco_Mate")
    m_blue = get_material("Pared_Estuco_Azul_Aviacion")
    m_roof = get_material("Membrana_Azotea_Rojo_Terracota_PBR")

    # 1. Torre_Antigua_Muro_Oeste_Sello_L4
    torre_boxes = [
        (-6.00, -5.82, 23.54, 28.90,  7.90, 11.46),
        (-6.00, -5.82, 28.90, 32.60,  7.90, 10.15),
        (-6.00, -5.82, 32.60, 33.14,  7.90, 11.46),
        (-6.00, -5.82, 33.14, 33.30,  7.90,  8.06),
        (-6.00, -5.82, 25.45, 27.25,  4.52,  7.90),
        (-6.00, -5.82, 27.25, 28.45,  4.52,  4.62),
        (-6.00, -5.82, 27.25, 28.45,  6.68,  7.90),
        (-6.00, -5.82, 28.45, 33.30,  4.52,  7.90),
    ]
    o1 = build_boxes_object(
        "Torre_Antigua_Muro_Oeste_Sello_L4",
        torre_boxes,
        [m_rustic, m_plafon],
        lambda f: 1 if f.normal.x > 0.7 else 0,
        col_torre,
        root,
    )

    # 2. PA_Eco_Torre_Sello_Junta_Ext
    junta_boxes = [
        (-6.185, -5.995, 25.60, 27.25, 3.90, 7.95),
        (-6.185, -5.995, 28.45, 30.60, 3.90, 7.95),
        (-6.185, -5.995, 27.25, 28.45, 3.90, 4.62),
        (-6.185, -5.995, 27.25, 28.45, 6.68, 7.95),
    ]
    o2 = build_boxes_object(
        "PA_Eco_Torre_Sello_Junta_Ext",
        junta_boxes,
        [m_blue, m_roof],
        lambda f: 1 if (f.normal.z > 0.7 and f.calc_center_median().z > 7.90) else 0,
        col_airside,
        root,
    )

    # 3. PA_Airside_Aula_Eco_Zocalo_Base
    zocalo_boxes = [
        (-20.18, -6.18, 25.60, 30.60, 3.75, 4.455),
    ]
    o3 = build_boxes_object(
        "PA_Airside_Aula_Eco_Zocalo_Base",
        zocalo_boxes,
        [m_blue],
        lambda f: 0,
        col_airside,
        root,
    )

    # 4. PA_Airside_Eco_Vent2_Dintel_Sello
    dintel_boxes = [
        (-12.37, -6.83, 30.52, 30.60, 6.90, 7.95),
        (-6.83,  -6.18, 30.575, 30.60, 4.45, 7.95),
    ]
    o4 = build_boxes_object(
        "PA_Airside_Eco_Vent2_Dintel_Sello",
        dintel_boxes,
        [m_blue, m_roof],
        lambda f: 1 if (f.normal.z > 0.7 and f.calc_center_median().z > 7.90) else 0,
        col_airside,
        root,
    )

    print("CREADOS 4 SELLOS SEC_01:")
    for o in (o1, o2, o3, o4):
        print(f"  - {o.name}: verts={len(o.data.vertices)}, polys={len(o.data.polygons)}, mats={[m.name for m in o.data.materials]}")

    # 5. Reubicar IUAC_LD2_Vol_APP estrictamente dentro del recinto APP (evita relieve volumetrico en muro Oeste)
    vol_app = bpy.data.objects.get("IUAC_LD2_Vol_APP")
    if vol_app is not None and vol_app.type == "MESH" and vol_app.data is not None:
        bpy.context.view_layer.update()
        saved_mats = [m for m in vol_app.data.materials]
        r_to_l = vol_app.matrix_world.inverted() @ root.matrix_world
        x0, x1, y0, y1, z0, z1 = -5.70, -0.26, 27.35, 33.00, 8.12, 11.28
        bm_v = bmesh.new()
        mat_xform = Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1))) @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1.0))
        bmesh.ops.create_cube(bm_v, size=1.0, matrix=mat_xform)
        bmesh.ops.transform(bm_v, matrix=r_to_l, verts=bm_v.verts)
        bmesh.ops.recalc_face_normals(bm_v, faces=bm_v.faces)
        vol_app.data.materials.clear()
        for m in saved_mats:
            if m is not None:
                vol_app.data.materials.append(m)
        bm_v.to_mesh(vol_app.data)
        bm_v.free()
        vol_app.data.update()
        print("REUBICADO IUAC_LD2_Vol_APP -> Local-B X[-5.70,-0.26] Y[27.35,33.00] Z[8.12,11.28] (normales hacia afuera)")

    # 6. Reconstruir Piso2_Mirador_Barandal con 3 barrotes verticales intermedios por lado recto (paso 0.275 m)
    mr_ob = bpy.data.objects.get("Piso2_Mirador_Barandal")
    if mr_ob is not None and mr_ob.type == "MESH" and mr_ob.data is not None:
        bpy.context.view_layer.update()
        saved_mr_mats = [m for m in mr_ob.data.materials]
        r_to_l_mr = mr_ob.matrix_world.inverted() @ root.matrix_world

        def _add_cyl_bm(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, rad: float, segs: int = 10) -> None:
            axis = p1 - p0
            length = axis.length
            if length < 1e-5:
                return
            z_dir = axis.normalized()
            up = Vector((0.0, 0.0, 1.0)) if abs(z_dir.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            x_dir = up.cross(z_dir).normalized()
            y_dir = z_dir.cross(x_dir).normalized()
            r0 = [bm.verts.new(p0 + rad * (math.cos(2.0 * math.pi * k / segs) * x_dir + math.sin(2.0 * math.pi * k / segs) * y_dir)) for k in range(segs)]
            r1 = [bm.verts.new(p1 + rad * (math.cos(2.0 * math.pi * k / segs) * x_dir + math.sin(2.0 * math.pi * k / segs) * y_dir)) for k in range(segs)]
            for k in range(segs):
                kn = (k + 1) % segs
                f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
                f.smooth = True
                f.material_index = 0
            f0 = bm.faces.new(r0[::-1])
            f0.smooth = False
            f0.material_index = 0
            f1 = bm.faces.new(r1)
            f1.smooth = False
            f1.material_index = 0

        mir_cx, mir_y_neck = -2.90, 34.45
        mir_rx, mir_ry = 2.95, 3.55
        pts_mir_r = [
            (-5.75, 33.35), (-5.75, 33.625), (-5.75, 33.900), (-5.75, 34.175), (-5.75, mir_y_neck),
        ]
        for i in range(1, 36):
            a = math.pi - math.pi * (i / 36.0)
            pts_mir_r.append((mir_cx + (mir_rx - 0.10) * math.cos(a), mir_y_neck + (mir_ry - 0.10) * math.sin(a)))
        pts_mir_r.extend([
            (-0.05, mir_y_neck), (-0.05, 34.175), (-0.05, 33.900), (-0.05, 33.625), (-0.05, 33.35),
        ])

        z_base_mr = 8.040
        h_mr = 0.980
        bm_mr = bmesh.new()
        for px, py in pts_mir_r:
            _add_cyl_bm(bm_mr, Vector((px, py, z_base_mr)), Vector((px, py, z_base_mr + h_mr)), 0.025, segs=10)
        for i in range(len(pts_mir_r) - 1):
            p0 = Vector((pts_mir_r[i][0], pts_mir_r[i][1], z_base_mr))
            p1 = Vector((pts_mir_r[i + 1][0], pts_mir_r[i + 1][1], z_base_mr))
            for frac in (0.33, 0.66, 1.00):
                dz = Vector((0.0, 0.0, h_mr * frac))
                _add_cyl_bm(bm_mr, p0 + dz, p1 + dz, 0.022, segs=10)

        bmesh.ops.transform(bm_mr, matrix=r_to_l_mr, verts=bm_mr.verts)
        bmesh.ops.recalc_face_normals(bm_mr, faces=bm_mr.faces)
        bm_mr.normal_update()
        uv_mr = bm_mr.loops.layers.uv.new("UVMap")
        assign_box_uv(bm_mr, uv_mr, TILE_SIZE)

        mr_ob.data.materials.clear()
        for m in saved_mr_mats:
            if m is not None:
                mr_ob.data.materials.append(m)
        bm_mr.to_mesh(mr_ob.data)
        bm_mr.free()
        mr_ob.data.update()
        print(f"RECONSTRUIDO Piso2_Mirador_Barandal: {len(pts_mir_r)} postes (paso recto 0.275 m), {len(pts_mir_r)-1} tramos x 3 rieles, polys={len(mr_ob.data.polygons)}")

    bpy.context.view_layer.update()
    passed, total, failures = run_raycasts(root, set(TARGET_NAMES))
    print(f"\nRESULTADO RAYCASTS: {passed}/{total} PASS")
    if failures:
        print("FALLOS:")
        for msg in failures:
            print("  *", msg)
        sys.exit(2)

    tmp_path = blend_path + ".tmp"
    print(f"Guardando atomicamente en {tmp_path} ...")
    bpy.ops.wm.save_as_mainfile(filepath=tmp_path, compress=True)
    os.replace(tmp_path, blend_path)
    sz = os.path.getsize(blend_path)
    print(f"GUARDADO EXITOSO: {blend_path} ({sz:,} bytes)")


if __name__ == "__main__":
    main()
