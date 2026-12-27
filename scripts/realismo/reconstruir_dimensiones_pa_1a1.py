#!/usr/bin/env python3
"""
scripts/realismo/reconstruir_dimensiones_pa_1a1.py

Reconstrucción dimensional 1:1 de las aulas y salas de Planta Alta (Opción A)
sobre `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L4.blend` en
Blender 3.6.23 LTS, calibrada contra:
  - Banco de Fotos real (`06/07_aula_alfa`, `08_aula_bravo`, `09_pasillo_alfa_bravo`,
    `10/11_aula_charlie`, `14/15_aula_eco`, `03_jefatura_2`, `20_bano_2`)
  - Plano oficial `01_Entregables y Finales/Planos_IUAC_Planta_Alta_Recuperada.pdf`
  - Especificación exterior `especificacion_fachada_completa_iuac.json`

Cambios clave (todos en coords locales Fachada 360 respecto a INT_FINAL_Edificio_IUAC_Root):
  1. PA_Central (`PA1`: Alfa + Pasillo A/B + Bravo):
       - Frente Sur: Y = -1.70 -> -2.44 (al ras de Torre_Pilastra_01, -0.74 m)
       - Límite Oeste: X = -20.15 -> -21.25 (aprovecha hueco libre antes de Baño -21.35)
       - Elimina infill muerto `M1_Int3B_MuroS_Infill_PA1_O/E` (gana +0.50 m Norte)
       - Alfa: 5.80 x 4.78 m libre (5.00 m ejes), H = 2.68 m, Win1/Win2 = 2.05 x 1.34 m
       - Pasillo A/B: 2.10 x 4.78 m libre, H = 2.68 m, Win3 = 1.95 x 1.34 m
       - Bravo: 6.51 x 4.78 m libre (6.60 m ejes), H = 2.68 m, Win4/Win5 = 2.25 x 1.34 m
       - Cortinas textiles azul rey onduladas 3D + shader de tela translúcida
       - Puerta `AccesoAB` reubicada a X[-14.50, -13.50] en `Int3B_MuroS_*`
  2. PA2 (Baño PA + Jefatura):
       - Frente Sur: Y = +0.34/+0.52 -> -0.26 (retranqueo exacto 2.18 m vs PA_Central)
       - Baño: 1.90 x 2.70 m libre (2.80 m ejes), H = 2.95 m
       - Jefatura: 2.00 x 2.70 m libre (2.80 m ejes), H = 2.60 m
       - Base bajo PA2 + parapeto continuo recortado sin invadir interiores
  3. PA4 (Aula Charlie):
       - Muro Oeste: X = -3.81 -> -2.03 (6.40 m exactos)
       - Muro Norte: Y = 8.17 -> 8.54 (3.56 m libres), extiende cuerpo exterior a Y = 8.62
         y recorta borde Sur de `PA_Descanso1_*` de Y = 8.40 -> 8.62
       - Puerta `Int3A_Puerta_Sec_Derecha` reubicada a X[-1.95, -1.05]
  4. PA6 (Aula Eco):
       - Profundidad interior: 4.88 m libre (Y[25.66, 30.54]), H = 2.65 m (Z = 7.270)
       - Ventana alta Norte `Eco_StripWin` ampliada a 2.30 x 0.44 m (X[-10.00, -7.70])
  5. Idempotente, empaqueta imágenes (`pack_all`), valida colisiones/raycasts y guarda
     atómicamente con `compress=True`.

PROHIBIDO modificar `09_MAESTRO_REALISMO.blend`.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT_NAME = "INT_FINAL_Edificio_IUAC_Root"
PA_COL_NAME = "M1_PA_Planta_Alta_Integrada"
EMPALME_COL_NAME = "M1_Empalmes_y_Huecos"
EXT_BAER_COL_NAME = "03_Ext_Cuerpo_Central_BAER"
EXT_TORRE_COL_NAME = "02_Ext_Torre_Vidrio_y_TWR"
EXT_AIRSIDE_COL_NAME = "05_Ext_Fachada_Airside"
INT_REC_COL_NAME = "07b_Int_Recorrido_Aeropuerto"

# Constantes de elevación
Z_PA1_FLOOR = 4.462
Z_PA1_CEIL = 7.142  # H = 2.68 m
Z_PA1_WIN_BOT = 5.380  # +0.918 m sobre piso
Z_PA1_WIN_TOP = 6.720  # +2.258 m sobre piso (1.34 m alto, 0.42 m friso hasta techo)

Z_PA2_BANO_CEIL = 7.412  # H = 2.95 m
Z_PA2_JEF_CEIL = 7.062  # H = 2.60 m

Z_PA4_CEIL = 7.112  # H = 2.65 m

Z_PA6_FLOOR = 4.620
Z_PA6_CEIL = 7.270  # H = 2.65 m

# Constantes XY principales
Y_PA1_EXT_S = -2.44
Y_PA1_WALL_S_IN = -2.22  # muro exterior espesor 0.22 m -> Y[-2.44, -2.22]
Y_PA1_WALL_N_IN = 2.56   # cara interior muro Norte (compartido con Int3B Y[2.60, 2.69])
X_PA1_EXT_W = -21.25
X_PA1_EXT_E = -6.18
X_PA1_WALL_W_IN = -20.95  # muro exterior Oeste espesor 0.30 m
X_PA1_WALL_E_IN = -6.38   # muro exterior Este espesor 0.20 m

X_ALFA_W = -20.95
X_ALFA_E = -15.15          # 5.80 m libres exactos
X_PASAB_PART_W = -15.11    # espesor 0.08 -> [-15.15, -15.07]
X_PASAB_W = -15.07
X_PASAB_E = -12.97         # 2.10 m libres
X_PASAB_PART_E = -12.93    # espesor 0.08 -> [-12.97, -12.89]
X_BRAVO_W = -12.89
X_BRAVO_E = -6.38          # 6.51 m libres

Y_PA2_EXT_S = -0.35        # retranqueo exacto 2.09 m respecto a PA_Central (-2.44)
Y_PA2_IN_S = -0.14         # muro Sur espesor 0.21 m -> Y[-0.35, -0.14]
Y_PA2_IN_N = 2.56          # 2.70 m libres (2.80 m ejes)
X_JEF_IN_W = -26.36
X_JEF_IN_E = -23.85        # 2.51 m libres (Oficina de la Directora)
X_BANO_EXT_W = -26.50      # bloque unificado PA2: X[-26.50, -21.25]
X_BANO_W_OUT = -23.77      # tabique compartido [-23.85, -23.73] (0.12 m, pegados!)
X_BANO_IN_W = -23.73       # 2.32 m libres ([-23.73, -21.41])

X_CHARLIE_IN_W = -2.03
X_CHARLIE_IN_E = 4.37      # 6.40 m libres exactos
Y_CHARLIE_IN_S = 4.98
Y_CHARLIE_IN_N = 9.03      # 4.05 m libres (9 losas x 0.45 m exactas)
Y_CHARLIE_EXT_N = 9.11

X_ECO_IN_W = -20.07
X_ECO_IN_E = -6.29         # 13.78 m libres (1 cm dentro de cara interior PA_Airside_Aula_Eco)
Y_ECO_IN_S = 25.69
Y_ECO_IN_N = 30.51         # 4.82 m libres (1 cm dentro de cara interior PA_Airside_Aula_Eco)

# Ventanas exteriores PA_Central (5 vanos anchos alineados con Alfa / PasAB / Bravo)
PA1_WINS = [
    ("01", -20.10, -18.05),  # Alfa Win1 (2.05 m)
    ("02", -17.55, -15.50),  # Alfa Win2 (2.05 m) — pilar 0.50 m
    ("03", -15.00, -13.05),  # Pasillo AB Win3 (1.95 m)
    ("04", -12.60, -10.35),  # Bravo Win4 (2.25 m)
    ("05", -9.85, -7.60),    # Bravo Win5 (2.25 m) — pilar 0.50 m
]
PA1_PIERS = [
    (1, -21.25, -20.10),
    (2, -18.05, -17.55),
    (3, -15.50, -15.00),
    (4, -13.05, -12.60),
    (5, -10.35, -9.85),
    (6, -7.60, -6.18),
]


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Reconstruye aulas de Planta Alta a escala real 1:1.")
    ap.add_argument("--input", default="", help="Ruta .blend (si ya se abrió con blender -b, opcional).")
    ap.add_argument("--output", default="", help="Ruta .blend de salida (atomica).")
    ap.add_argument("--report-json", default="", help="Ruta JSON de reporte.")
    ap.add_argument("--no-save", action="store_true", help="No guarda el .blend (solo audita/prueba).")
    return ap.parse_args(argv)


def _get_col(name: str, parent: bpy.types.Collection | None = None) -> bpy.types.Collection:
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        target_parent = parent if parent is not None else bpy.context.scene.collection
        target_parent.children.link(c)
    return c


def _mat(name: str, fallback: str | None = None) -> bpy.types.Material:
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    if fallback:
        m2 = bpy.data.materials.get(fallback)
        if m2 is not None:
            return m2
    raise RuntimeError(f"Material requerido no encontrado: {name} (fallback={fallback})")


def _remove_obj(name_or_obj: str | bpy.types.Object) -> bool:
    ob = bpy.data.objects.get(name_or_obj) if isinstance(name_or_obj, str) else name_or_obj
    if ob is None:
        return False
    data = ob.data
    bpy.data.objects.remove(ob, do_unlink=True)
    if data is not None and data.users == 0:
        if isinstance(data, bpy.types.Mesh):
            bpy.data.meshes.remove(data)
        elif isinstance(data, bpy.types.Light):
            bpy.data.lights.remove(data)
    return True


def _link_parent(
    ob: bpy.types.Object,
    col: bpy.types.Collection,
    root: bpy.types.Object,
    wing: str | None = None,
    room: str | None = None,
    role: str | None = None,
    collision_group: str | None = None,
) -> bpy.types.Object:
    if ob.name not in col.objects:
        col.objects.link(ob)
    ob.parent = root
    ob.matrix_parent_inverse.identity()
    ob.location = (0.0, 0.0, 0.0)
    ob.rotation_euler = (0.0, 0.0, 0.0)
    ob.scale = (1.0, 1.0, 1.0)
    if wing is not None:
        ob["m1_wing"] = wing
    if room is not None:
        ob["m1_room"] = room
    if role is not None:
        ob["m1_role"] = role
    if collision_group is not None:
        ob["m1_collision_group"] = collision_group
    return ob


def _assign_box_uv(bm: bmesh.types.BMesh, uv_tile: float = 0.50) -> None:
    uv_layer = bm.loops.layers.uv.verify()
    inv = 1.0 / max(uv_tile, 1e-4)
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            co = lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (co.x * inv, co.y * inv)
            elif ax >= ay:
                lp[uv_layer].uv = (co.y * inv, co.z * inv)
            else:
                lp[uv_layer].uv = (co.x * inv, co.z * inv)


def _add_box(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    bounds: tuple[float, float, float, float, float, float],
    mat: bpy.types.Material,
    uv_tile: float = 0.50,
    wing: str | None = None,
    room: str | None = None,
    role: str | None = None,
    collision_group: str | None = None,
    top_mat: bpy.types.Material | None = None,
    replace: bool = True,
) -> bpy.types.Object:
    if replace:
        _remove_obj(name)
    x0, x1, y0, y1, z0, z1 = bounds
    sx, sy, sz = max(1e-4, x1 - x0), max(1e-4, y1 - y0), max(1e-4, z1 - z0)
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    bm = bmesh.new()
    m = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_box_uv(bm, uv_tile)
    if top_mat is not None:
        for f in bm.faces:
            f.material_index = 1 if f.normal.z > 0.7 else 0
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    if top_mat is not None:
        me.materials.append(top_mat)
    ob = bpy.data.objects.new(name, me)
    return _link_parent(ob, col, root, wing, room, role, collision_group)


def _add_hollow_parts(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    parts: list[tuple[float, float, float, float, float, float]],
    mat: bpy.types.Material,
    top_mat: bpy.types.Material | None = None,
    uv_tile: float = 1.0,
) -> bpy.types.Object:
    _remove_obj(name)
    bm = bmesh.new()
    for x0, x1, y0, y1, z0, z1 in parts:
        sx, sy, sz = max(1e-4, x1 - x0), max(1e-4, y1 - y0), max(1e-4, z1 - z0)
        cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
        m = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_box_uv(bm, uv_tile)
    if top_mat is not None:
        for f in bm.faces:
            f.material_index = 1 if f.normal.z > 0.7 else 0
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    if top_mat is not None:
        me.materials.append(top_mat)
    ob = bpy.data.objects.new(name, me)
    return _link_parent(ob, col, root)


def _add_cyl(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    radius: float,
    mat: bpy.types.Material,
    segs: int = 16,
    wing: str | None = None,
    room: str | None = None,
    role: str | None = None,
    collision_group: str | None = None,
) -> bpy.types.Object:
    _remove_obj(name)
    v0, v1 = Vector(p0), Vector(p1)
    dv = v1 - v0
    length = max(dv.length, 1e-4)
    mid = 0.5 * (v0 + v1)
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized())
    bm = bmesh.new()
    m = Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=length, matrix=m)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_box_uv(bm, 0.5)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    return _link_parent(ob, col, root, wing, room, role, collision_group)


def _add_wall_with_openings(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    prefix: str,
    axis: str,
    fixed_coord: float,
    thickness: float,
    s0: float,
    s1: float,
    z0: float,
    z1: float,
    openings: list[dict[str, Any]],
    mat_wall: bpy.types.Material,
    wing: str,
    room: str,
    baseboard_mat: bpy.types.Material | None = None,
    baseboard_side: int = 1,
    baseboard_h: float = 0.10,
    role: str = "lining_wall",
    uv_tile: float = 1.0,
) -> list[bpy.types.Object]:
    created: list[bpy.types.Object] = []
    half_t = 0.5 * thickness
    c0, c1 = fixed_coord - half_t, fixed_coord + half_t

    def _mk_b(a0: float, a1: float, b0: float, b1: float) -> tuple[float, float, float, float, float, float]:
        return (c0, c1, a0, a1, b0, b1) if axis == "X" else (a0, a1, c0, c1, b0, b1)

    ops = sorted(openings, key=lambda d: d["s0"])
    cur_s = s0
    for idx, op in enumerate(ops, start=1):
        os0, os1 = float(op["s0"]), float(op["s1"])
        oz0, oz1 = float(op["z0"]), float(op["z1"])
        tag = str(op.get("tag") or idx)
        if os0 - cur_s > 0.005:
            created.append(_add_box(col, root, f"{prefix}_Seg{idx}", _mk_b(cur_s, os0, z0, z1), mat_wall, uv_tile, wing, room, role))
            if baseboard_mat is not None:
                bc0 = c1 if baseboard_side > 0 else c0 - 0.015
                bc1 = c1 + 0.015 if baseboard_side > 0 else c0
                bb = (bc0, bc1, cur_s, os0, z0, z0 + baseboard_h) if axis == "X" else (cur_s, os0, bc0, bc1, z0, z0 + baseboard_h)
                created.append(_add_box(col, root, f"{prefix}_Rod_{idx}", bb, baseboard_mat, 0.5, wing, room, "baseboard"))
        if oz0 - z0 > 0.005:
            created.append(_add_box(col, root, f"{prefix}_Ante_{tag}", _mk_b(os0, os1, z0, oz0), mat_wall, uv_tile, wing, room, role))
            if baseboard_mat is not None and not op.get("skip_baseboard", False):
                bc0 = c1 if baseboard_side > 0 else c0 - 0.015
                bc1 = c1 + 0.015 if baseboard_side > 0 else c0
                bb = (bc0, bc1, os0, os1, z0, z0 + baseboard_h) if axis == "X" else (os0, os1, bc0, bc1, z0, z0 + baseboard_h)
                created.append(_add_box(col, root, f"{prefix}_Rod_Ante_{tag}", bb, baseboard_mat, 0.5, wing, room, "baseboard"))
        if z1 - oz1 > 0.005:
            created.append(_add_box(col, root, f"{prefix}_Dint_{tag}", _mk_b(os0, os1, oz1, z1), mat_wall, uv_tile, wing, room, role))
        cur_s = max(cur_s, os1)
    if s1 - cur_s > 0.005:
        created.append(_add_box(col, root, f"{prefix}_SegEnd", _mk_b(cur_s, s1, z0, z1), mat_wall, uv_tile, wing, room, role))
        if baseboard_mat is not None:
            bc0 = c1 if baseboard_side > 0 else c0 - 0.015
            bc1 = c1 + 0.015 if baseboard_side > 0 else c0
            bb = (bc0, bc1, cur_s, s1, z0, z0 + baseboard_h) if axis == "X" else (cur_s, s1, bc0, bc1, z0, z0 + baseboard_h)
            created.append(_add_box(col, root, f"{prefix}_Rod_End", bb, baseboard_mat, 0.5, wing, room, "baseboard"))
    return created


def _add_modular_ceiling(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    prefix: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z: float,
    mat_tile: bpy.types.Material,
    mat_grid: bpy.types.Material,
    wing: str,
    room: str,
    tile_x: float = 0.60,
    tile_y: float = 1.20,
    slab_thick: float = 0.04,
) -> list[bpy.types.Object]:
    created: list[bpy.types.Object] = []
    created.append(_add_box(col, root, f"{prefix}_Losa", (x0, x1, y0, y1, z, z + slab_thick), mat_tile, 0.60, wing, room, "ceiling"))
    _remove_obj(f"{prefix}_Grid")
    bm = bmesh.new()
    bar_w, bar_h, bar_zc = 0.024, 0.016, z - 0.004
    cross_h, cross_zc = 0.014, z - 0.003
    x = x0 + tile_x
    while x < x1 - 0.05:
        m = Matrix.Translation((x, 0.5 * (y0 + y1), bar_zc)) @ Matrix.Diagonal((bar_w, max(y1 - y0, 0.05), bar_h, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        x += tile_x
    y = y0 + tile_y
    while y < y1 - 0.05:
        m = Matrix.Translation((0.5 * (x0 + x1), y, cross_zc)) @ Matrix.Diagonal((max(x1 - x0, 0.05), bar_w, cross_h, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        y += tile_y
    if len(bm.verts) > 0:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.normal_update()
        _assign_box_uv(bm, 0.5)
        me = bpy.data.meshes.new(f"{prefix}_Grid_m")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat_grid)
        ob = bpy.data.objects.new(f"{prefix}_Grid", me)
        created.append(_link_parent(ob, col, root, wing, room, "ceiling"))
    else:
        bm.free()
    return created


def _add_ceiling_light(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    pos: tuple[float, float, float],
    style: str,
    sx: float,
    sy: float,
    energy: float,
    wing: str,
    room: str,
) -> None:
    mat_led = _mat("M1_PA_LED_Neutro")
    mat_housing = _mat("PA_PVC_Blanco")
    px, py, pz = pos
    if style == "square_surface":
        hx, hy = 0.5 * sx, 0.5 * sy
        _add_box(col, root, f"{name}_Carcasa", (px - hx - 0.015, px + hx + 0.015, py - hy - 0.015, py + hy + 0.015, pz - 0.028, pz), mat_housing, 0.5, wing, room, "light")
        _add_box(col, root, f"{name}_Difusor", (px - hx, px + hx, py - hy, py + hy, pz - 0.034, pz - 0.026), mat_led, 0.5, wing, room, "light")
    else:
        hx, hy = 0.5 * sx, 0.5 * sy
        _add_box(col, root, f"{name}_Carcasa", (px - hx - 0.015, px + hx + 0.015, py - hy - 0.015, py + hy + 0.015, pz - 0.028, pz), mat_housing, 0.5, wing, room, "light")
        _add_box(col, root, f"{name}_Difusor", (px - hx, px + hx, py - hy, py + hy, pz - 0.034, pz - 0.026), mat_led, 0.5, wing, room, "light")
    _remove_obj(f"{name}_Luz")
    ld = bpy.data.lights.new(f"{name}_Luz", type="AREA")
    ld.shape = "RECTANGLE"
    ld.size = max(sx, 0.25)
    ld.size_y = max(sy, 0.25)
    ld.energy = float(energy)
    ld.color = (0.98, 0.98, 1.0)
    lo = bpy.data.objects.new(f"{name}_Luz", ld)
    col.objects.link(lo)
    lo.parent = root
    lo.matrix_parent_inverse.identity()
    lo.location = (px, py, pz - 0.06)
    lo.rotation_euler = (0.0, 0.0, 0.0)
    lo["m1_wing"] = wing
    lo["m1_room"] = room
    lo["m1_role"] = "light"


def _add_draped_curtain(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    x0: float,
    x1: float,
    y_center: float,
    z0: float,
    z1: float,
    wing: str,
    room: str,
) -> None:
    """Cortina textil azul rey con pliegues orgánicos suaves multi-armónicos + barra aluminio."""
    _remove_obj(name)
    _remove_obj(f"{name}_Barra")
    mat_c = _mat("PA_Cortina_Azul_Rey")
    mat_bar = _mat("PA_Marco_Aluminio_Plata")
    w = max(x1 - x0, 0.30)
    n_u = max(48, int(w * 28))
    n_v = 8
    n_waves = max(8.0, round(w / 0.145))

    bm = bmesh.new()
    grid: list[list[bmesh.types.BMVert]] = []
    for iv in range(n_v + 1):
        tv = iv / n_v  # 0=bottom, 1=top
        vz = z0 + tv * (z1 - z0)
        # Fruncido más marcado arriba y caída más amplia/orgánica abajo
        amp = 0.026 + 0.011 * (1.0 - tv)
        row: list[bmesh.types.BMVert] = []
        for iu in range(n_u + 1):
            tu = iu / n_u
            vx = x0 + tu * w
            phase = tu * n_waves * 2.0 * math.pi
            # Ligerísima asimetría orgánica multi-armónica
            fold = (
                math.sin(phase + 0.18 * (1.0 - tv))
                + 0.22 * math.sin(2.0 * phase + 0.7)
                + 0.12 * math.sin(0.5 * phase - 0.35) * (1.0 - tv)
            )
            vy = y_center + amp * fold * 0.78
            # Pequeño levantamiento ondulado en el borde superior donde cuelgan los anillos
            vz_eff = vz + (0.006 * math.cos(phase) if iv == n_v else 0.0)
            row.append(bm.verts.new((vx, vy, vz_eff)))
        grid.append(row)

    for iv in range(n_v):
        for iu in range(n_u):
            bm.faces.new((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))

    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.005)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    uv_l = bm.loops.layers.uv.verify()
    for f in bm.faces:
        for lp in f.loops:
            lp[uv_l].uv = ((lp.vert.co.x - x0) / w, (lp.vert.co.z - z0) / max(z1 - z0, 1e-4))
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat_c)
    ob = bpy.data.objects.new(name, me)
    _link_parent(ob, col, root, wing, room, "fixture", name)

    _add_cyl(col, root, f"{name}_Barra", (x0 - 0.04, y_center, z1 + 0.022), (x1 + 0.04, y_center, z1 + 0.022), 0.012, mat_bar, 14, wing, room, "fixture", name)
    for bi, bx in enumerate((x0 + 0.03, x1 - 0.03), start=1):
        _add_box(col, root, f"{name}_Sop_{bi}", (bx - 0.012, bx + 0.012, y_center - 0.05, y_center + 0.01, z1 + 0.008, z1 + 0.036), mat_bar, 0.5, wing, room, "fixture", name)


def _add_framed_window_y(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    x0: float,
    x1: float,
    y_center: float,
    z0: float,
    z1: float,
    mat_frame: bpy.types.Material,
    mat_glass: bpy.types.Material,
) -> None:
    _remove_obj(f"{name}_Marco")
    _remove_obj(f"{name}_Vidrio")
    ft = 0.04
    fy0, fy1 = y_center - 0.045, y_center + 0.045
    bm = bmesh.new()
    bars = [
        (x0, x1, fy0, fy1, z0, z0 + ft),
        (x0, x1, fy0, fy1, z1 - ft, z1),
        (x0, x0 + ft, fy0, fy1, z0 + ft, z1 - ft),
        (x1 - ft, x1, fy0, fy1, z0 + ft, z1 - ft),
    ]
    # Parteluz vertical central como en fachada real
    xm = 0.5 * (x0 + x1)
    bars.append((xm - 0.018, xm + 0.018, fy0 + 0.01, fy1 - 0.01, z0 + ft, z1 - ft))
    for bx0, bx1, by0, by1, bz0, bz1 in bars:
        m = Matrix.Translation((0.5 * (bx0 + bx1), 0.5 * (by0 + by1), 0.5 * (bz0 + bz1))) @ Matrix.Diagonal((bx1 - bx0, by1 - by0, bz1 - bz0, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_box_uv(bm, 0.5)
    me = bpy.data.meshes.new(f"{name}_Marco_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_frame)
    _link_parent(bpy.data.objects.new(f"{name}_Marco", me), col, root)

    _add_box(col, root, f"{name}_Vidrio", (x0 + ft, x1 - ft, y_center - 0.008, y_center + 0.008, z0 + ft, z1 - ft), mat_glass, 1.0)


def _add_window_reveal_y(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    prefix: str,
    x0: float,
    x1: float,
    y_ext: float,
    y_in: float,
    z0: float,
    z1: float,
    mat_wall: bpy.types.Material,
    wing: str,
    room: str,
    deep_sill_in: float = 0.08,
) -> None:
    rt = 0.025
    # Repisa interior profunda (donde en la foto real apoyan mochilas y casco)
    _add_box(col, root, f"{prefix}_Sill", (x0, x1, y_ext, y_in + deep_sill_in, z0 - rt, z0), mat_wall, 0.5, wing, room, "lining_wall")
    _add_box(col, root, f"{prefix}_Head", (x0, x1, y_ext, y_in, z1, z1 + rt), mat_wall, 0.5, wing, room, "lining_wall")
    _add_box(col, root, f"{prefix}_JambO", (x0 - rt, x0, y_ext, y_in, z0 - rt, z1 + rt), mat_wall, 0.5, wing, room, "lining_wall")
    _add_box(col, root, f"{prefix}_JambE", (x1, x1 + rt, y_ext, y_in, z0 - rt, z1 + rt), mat_wall, 0.5, wing, room, "lining_wall")


def _translate_obj_local(ob: bpy.types.Object | None, root: bpy.types.Object, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> None:
    if ob is None:
        return
    R = root.matrix_world
    Ri = R.inverted()
    if ob.parent == root:
        if ob.type == "MESH" and ob.location.length < 1e-4 and ob.rotation_euler.to_matrix().to_3x3() == Matrix.Identity(3) and (ob.scale - Vector((1, 1, 1))).length < 1e-4:
            for v in ob.data.vertices:
                v.co.x += dx
                v.co.y += dy
                v.co.z += dz
            ob.data.update()
        else:
            p = Ri @ ob.matrix_world.translation
            ob.location = p + Vector((dx, dy, dz))
            bpy.context.view_layer.update()
    else:
        dw = R.to_3x3() @ Vector((dx, dy, dz))
        ob.location = ob.location + dw
        bpy.context.view_layer.update()


def _set_local_transform(ob: bpy.types.Object, root: bpy.types.Object, loc: tuple[float, float, float], rot_z: float | None = None) -> None:
    ob.parent = root
    ob.matrix_parent_inverse.identity()
    ob.location = Vector(loc)
    if rot_z is not None:
        ob.rotation_euler = (0.0, 0.0, rot_z)


def _clamp_obj_y_max_local(ob: bpy.types.Object | None, root: bpy.types.Object, y_lim: float, adjust_uv_x: bool = False) -> None:
    if ob is None or ob.type != "MESH" or ob.data is None:
        return
    R = root.matrix_world
    Ri = R.inverted()
    mw = ob.matrix_world
    mw_inv = mw.inverted()
    ys = [(Ri @ (mw @ v.co)).y for v in ob.data.vertices]
    y_min_orig, y_max_orig = min(ys), max(ys)
    if y_max_orig <= y_lim:
        return
    old_len = max(y_max_orig - y_min_orig, 1e-4)
    new_len = max(y_lim - y_min_orig, 1e-4)
    moved_idx: set[int] = set()
    for i, v in enumerate(ob.data.vertices):
        lp = Ri @ (mw @ v.co)
        if lp.y > y_lim:
            lp.y = y_lim
            v.co = mw_inv @ (R @ lp)
            moved_idx.add(i)
    if adjust_uv_x and moved_idx and ob.data.uv_layers:
        uvl = ob.data.uv_layers.active.data
        uvs_x = [uvl[lp].uv.x for lp in range(len(uvl))]
        if max(uvs_x) - min(uvs_x) > 0.1:
            # Preserva escala real de texto recortando levemente el extremo junto al muro
            ratio = new_len / old_len
            for poly in ob.data.polygons:
                for li in poly.loop_indices:
                    vi = ob.data.loops[li].vertex_index
                    if vi in moved_idx:
                        u = uvl[li].uv.x
                        if u > 0.5:
                            uvl[li].uv.x = ratio
                        else:
                            uvl[li].uv.x = 1.0 - ratio
    ob.data.update()


def _ensure_obj_in_active_view_layer(obj: bpy.types.Object) -> tuple[bool, bool, bool, list[tuple[bpy.types.LayerCollection, bool]]]:
    old_hv = bool(obj.hide_viewport)
    old_hs = bool(obj.hide_select)
    old_h = bool(obj.hide_get())
    saved_lcs: list[tuple[bpy.types.LayerCollection, bool]] = []

    def _walk(lc: bpy.types.LayerCollection, chain: list[bpy.types.LayerCollection]) -> bool:
        cur = chain + [lc]
        if obj.name in lc.collection.objects:
            for item in cur:
                if item.exclude:
                    saved_lcs.append((item, True))
                    item.exclude = False
            return True
        for ch in lc.children:
            if _walk(ch, cur):
                return True
        return False

    _walk(bpy.context.view_layer.layer_collection, [])
    obj.hide_viewport = False
    obj.hide_select = False
    obj.hide_set(False)
    bpy.context.view_layer.update()
    return old_hv, old_hs, old_h, saved_lcs


def _carve_box_exact(target: bpy.types.Object, root: bpy.types.Object, bounds: tuple[float, float, float, float, float, float]) -> None:
    if target is None or target.type != "MESH":
        return
    x0, x1, y0, y1, z0, z1 = bounds
    eps = 0.015
    if (x1 - x0) > 2.0 * eps + 0.005 and (y1 - y0) > 2.0 * eps + 0.005 and (z1 - z0) > 2.0 * eps + 0.005:
        Ri = root.matrix_world.inverted()
        bm_t = bmesh.new()
        bm_t.from_mesh(target.data)
        bmesh.ops.transform(bm_t, matrix=Ri @ target.matrix_world, verts=bm_t.verts)
        bm_p = bmesh.new()
        mp = Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1))) @ Matrix.Diagonal(
            (x1 - x0 - 2.0 * eps, y1 - y0 - 2.0 * eps, z1 - z0 - 2.0 * eps, 1.0)
        )
        bmesh.ops.create_cube(bm_p, size=1.0, matrix=mp)
        hits = BVHTree.FromBMesh(bm_t).overlap(BVHTree.FromBMesh(bm_p))
        bm_t.free()
        bm_p.free()
        if not hits:
            return
    bm = bmesh.new()
    m = Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1))) @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    me = bpy.data.meshes.new("_tmp_cutter_m")
    bm.to_mesh(me)
    bm.free()
    cutter = bpy.data.objects.new("_tmp_cutter", me)
    bpy.context.scene.collection.objects.link(cutter)
    cutter.parent = root
    cutter.matrix_parent_inverse.identity()
    old_hv, old_hs, old_h, saved_lcs = _ensure_obj_in_active_view_layer(target)
    try:
        bpy.ops.object.select_all(action="DESELECT")
        target.select_set(True)
        bpy.context.view_layer.objects.active = target
        mod = target.modifiers.new("_pa1a1_cut", "BOOLEAN")
        mod.operation = "DIFFERENCE"
        mod.solver = "EXACT"
        mod.object = cutter
        bpy.ops.object.modifier_apply(modifier=mod.name)
    finally:
        target.hide_viewport = old_hv
        target.hide_select = old_hs
        target.hide_set(old_h)
        for lc, ex in saved_lcs:
            lc.exclude = ex
        bpy.data.objects.remove(cutter, do_unlink=True)
        bpy.data.meshes.remove(me)


def _obj_local_bbox_center(ob: bpy.types.Object | None, root: bpy.types.Object) -> tuple[float, float, float] | None:
    if ob is None or ob.type != "MESH" or not ob.bound_box:
        return None
    Ri = root.matrix_world.inverted()
    pts = [Ri @ (ob.matrix_world @ Vector(c)) for c in ob.bound_box]
    return (
        0.5 * (min(p.x for p in pts) + max(p.x for p in pts)),
        0.5 * (min(p.y for p in pts) + max(p.y for p in pts)),
        0.5 * (min(p.z for p in pts) + max(p.z for p in pts)),
    )


def _fix_all_floor_tile_orientations(root: bpy.types.Object) -> list[str]:
    """Alinea todas las juntas procedurales Brick Texture al espacio local de INT_FINAL_Edificio_IUAC_Root."""
    floor_mats = (
        "PA_Piso_Ceramica_Aula_BK",
        "PA_Piso_Bano_Beige_BK",
        "Int_Terrazzo_PA_Crema",
        "Int_Terrazzo_PB_Gris",
        "Int_Terrazzo_Escalera_Claro",
        "Bano_Piso_Granito_Gris",
        "Bano_Piso_Granito_Gris.001",
        "Bano_Piso_Granito_Gris.002",
        "Comedor_Piso_Porcelanato_Marfil",
        "M2_Piso_Ceramico_PBR",
        "M5_Piso_Porcelanato_Gris",
    )
    fixed: list[str] = []
    for mn in floor_mats:
        mat = bpy.data.materials.get(mn)
        if mat is None or not mat.use_nodes or mat.node_tree is None:
            continue
        nt = mat.node_tree
        tc = nt.nodes.get("IUAC_RootLocalTC")
        if tc is None:
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.name = "IUAC_RootLocalTC"
            tc.location = (-1100, -420)
        tc.object = root
        vec_out = tc.outputs["Object"]

        # Rewire any NEW_GEOMETRY.Position feeding TEX_BRICK directly OR via SEPXYZ -> COMBXYZ -> TEX_BRICK
        changed = False
        for lk in list(nt.links):
            if lk.from_node.type != "NEW_GEOMETRY" or lk.from_socket.name != "Position":
                continue
            dst = lk.to_node
            feeds_brick = dst.type == "TEX_BRICK"
            if not feeds_brick and dst.type == "SEPXYZ":
                for l2 in nt.links:
                    if l2.from_node == dst and l2.to_node.type == "COMBXYZ":
                        if any(l3.from_node == l2.to_node and l3.to_node.type == "TEX_BRICK" for l3 in nt.links):
                            feeds_brick = True
                            break
            if feeds_brick:
                to_sock = lk.to_socket
                nt.links.remove(lk)
                nt.links.new(vec_out, to_sock)
                changed = True

        if mn == "PA_Piso_Ceramica_Aula_BK":
            b3 = nt.nodes.get("IUAC_LD3_FloorBrick")
            if b3 is not None and b3.type == "TEX_BRICK":
                b3.inputs["Scale"].default_value = 1.0
                b3.inputs["Brick Width"].default_value = 0.45
                b3.inputs["Row Height"].default_value = 0.45
                b3.inputs["Mortar Size"].default_value = 0.0045
                changed = True
        if changed:
            fixed.append(mn)
    return fixed


def _build_clean_pa_ceramic_floor_shader(root: bpy.types.Object) -> str:
    """Reconstruye PA_Piso_Ceramica_Aula_BK como cerámica esmaltada limpia 45x45 cm (crema-beige cálido)."""
    mat = _mat("PA_Piso_Ceramica_Aula_BK")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1120, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (800, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["IOR"].default_value = 1.50
    for sk in ("Specular IOR Level", "Specular"):
        if sk in bsdf.inputs:
            bsdf.inputs[sk].default_value = 0.50
            break
    for ck in ("Coat Roughness", "Clearcoat Roughness"):
        if ck in bsdf.inputs:
            bsdf.inputs[ck].default_value = 0.045
            break

    # Coordenadas locales del edificio -> juntas 45x45 cm 100% paralelas a las paredes
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.name = "IUAC_RootLocalTC"
    tc.object = root
    tc.location = (-1320, 0)
    P = tc.outputs["Object"]

    # Máscara cuadrada 45x45 cm (mantiene nombre IUAC_LD3_FloorBrick como marcador para lookdev v3)
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.name = "IUAC_LD3_FloorBrick"
    brick.location = (-980, -300)
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Brick Width"].default_value = 0.45
    brick.inputs["Row Height"].default_value = 0.45
    brick.inputs["Mortar Size"].default_value = 0.0038
    brick.inputs["Mortar Smooth"].default_value = 0.14
    brick.inputs["Bias"].default_value = 0.0
    brick.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
    brick.inputs["Color2"].default_value = (1.0, 1.0, 1.0, 1.0)
    brick.inputs["Mortar"].default_value = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(P, brick.inputs["Vector"])

    try:
        sep_mask = nt.nodes.new("ShaderNodeSeparateColor")
    except Exception:
        sep_mask = nt.nodes.new("ShaderNodeSeparateRGB")
    sep_mask.location = (-740, -300)
    nt.links.new(brick.outputs["Color"], sep_mask.inputs[0])
    tile_mask = sep_mask.outputs[0]  # 1.0 baldosa esmaltada, 0.0 fragua

    # Desplazamiento aleatorio por celda 45x45 cm + variación sutil ±3.5% de hornada
    v_scale = nt.nodes.new("ShaderNodeVectorMath")
    v_scale.operation = "SCALE"
    v_scale.location = (-1080, 220)
    v_scale.inputs["Scale"].default_value = 1.0 / 0.45
    nt.links.new(P, v_scale.inputs[0])

    v_floor = nt.nodes.new("ShaderNodeVectorMath")
    v_floor.operation = "FLOOR"
    v_floor.location = (-900, 220)
    nt.links.new(v_scale.outputs["Vector"], v_floor.inputs[0])

    wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "3D"
    wn.location = (-720, 220)
    nt.links.new(v_floor.outputs["Vector"], wn.inputs["Vector"])

    v_off = nt.nodes.new("ShaderNodeVectorMath")
    v_off.operation = "MULTIPLY"
    v_off.location = (-520, 260)
    v_off.inputs[1].default_value = (19.3, 13.7, 0.0)
    nt.links.new(wn.outputs["Color"], v_off.inputs[0])

    p_tile = nt.nodes.new("ShaderNodeVectorMath")
    p_tile.operation = "ADD"
    p_tile.location = (-340, 220)
    nt.links.new(P, p_tile.inputs[0])
    nt.links.new(v_off.outputs["Vector"], p_tile.inputs[1])

    tint_rng = nt.nodes.new("ShaderNodeMapRange")
    tint_rng.clamp = True
    tint_rng.location = (-340, 420)
    tint_rng.inputs["From Min"].default_value = 0.0
    tint_rng.inputs["From Max"].default_value = 1.0
    tint_rng.inputs["To Min"].default_value = 0.945
    tint_rng.inputs["To Max"].default_value = 1.055
    nt.links.new(wn.outputs["Value"], tint_rng.inputs["Value"])

    # Veteado suave crema-beige limpio dentro de cada baldosa (cero suciedad ni manchas oscuras)
    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.location = (-140, 320)
    n_macro.inputs["Scale"].default_value = 2.6
    n_macro.inputs["Detail"].default_value = 5.0
    n_macro.inputs["Roughness"].default_value = 0.52
    n_macro.inputs["Distortion"].default_value = 0.55
    nt.links.new(p_tile.outputs["Vector"], n_macro.inputs["Vector"])

    n_fine = nt.nodes.new("ShaderNodeTexNoise")
    n_fine.location = (-140, 80)
    n_fine.inputs["Scale"].default_value = 8.5
    n_fine.inputs["Detail"].default_value = 4.0
    n_fine.inputs["Roughness"].default_value = 0.55
    n_fine.inputs["Distortion"].default_value = 0.25
    nt.links.new(p_tile.outputs["Vector"], n_fine.inputs["Vector"])

    n_mix = nt.nodes.new("ShaderNodeMix")
    n_mix.data_type = "FLOAT"
    n_mix.clamp_factor = True
    n_mix.location = (60, 220)
    n_mix.inputs[0].default_value = 0.28
    nt.links.new(n_macro.outputs["Fac"], n_mix.inputs[2])
    nt.links.new(n_fine.outputs["Fac"], n_mix.inputs[3])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.name = "IUAC_PA_CleanCeramic_Ramp"
    ramp.location = (220, 320)
    ramp.color_ramp.interpolation = "B_SPLINE"
    ramp.color_ramp.elements[0].position = 0.18
    ramp.color_ramp.elements[0].color = (0.36, 0.285, 0.205, 1.0)
    ramp.color_ramp.elements[1].position = 0.50
    ramp.color_ramp.elements[1].color = (0.49, 0.405, 0.310, 1.0)
    e2 = ramp.color_ramp.elements.new(0.82)
    e2.color = (0.58, 0.495, 0.395, 1.0)
    nt.links.new(n_mix.outputs[0], ramp.inputs["Fac"])

    tile_hsv = nt.nodes.new("ShaderNodeHueSaturation")
    tile_hsv.location = (440, 340)
    tile_hsv.inputs["Hue"].default_value = 0.5
    tile_hsv.inputs["Saturation"].default_value = 1.0
    nt.links.new(tint_rng.outputs["Result"], tile_hsv.inputs["Value"])
    nt.links.new(ramp.outputs["Color"], tile_hsv.inputs["Color"])

    # Color base: fragua taupe limpia vs baldosa esmaltada crema-beige
    bc_mix = nt.nodes.new("ShaderNodeMix")
    bc_mix.data_type = "RGBA"
    bc_mix.blend_type = "MIX"
    bc_mix.clamp_factor = True
    bc_mix.location = (610, 220)
    bc_mix.inputs[6].default_value = (0.18, 0.15, 0.12, 1.0)
    nt.links.new(tile_mask, bc_mix.inputs[0])
    nt.links.new(tile_hsv.outputs["Color"], bc_mix.inputs[7])
    nt.links.new(bc_mix.outputs[2], bsdf.inputs["Base Color"])

    # Rugosidad y esmalte (baldosa lisa brillante, fragua mate)
    r_noise = nt.nodes.new("ShaderNodeTexNoise")
    r_noise.location = (-140, -160)
    r_noise.inputs["Scale"].default_value = 3.2
    r_noise.inputs["Detail"].default_value = 3.0
    r_noise.inputs["Roughness"].default_value = 0.45
    nt.links.new(p_tile.outputs["Vector"], r_noise.inputs["Vector"])

    r_rng = nt.nodes.new("ShaderNodeMapRange")
    r_rng.clamp = True
    r_rng.location = (80, -160)
    r_rng.inputs["From Min"].default_value = 0.25
    r_rng.inputs["From Max"].default_value = 0.75
    r_rng.inputs["To Min"].default_value = 0.14
    r_rng.inputs["To Max"].default_value = 0.22
    nt.links.new(r_noise.outputs["Fac"], r_rng.inputs["Value"])

    r_mix = nt.nodes.new("ShaderNodeMix")
    r_mix.data_type = "FLOAT"
    r_mix.clamp_factor = True
    r_mix.location = (340, -120)
    r_mix.inputs[2].default_value = 0.72
    nt.links.new(tile_mask, r_mix.inputs[0])
    nt.links.new(r_rng.outputs["Result"], r_mix.inputs[3])
    nt.links.new(r_mix.outputs[0], bsdf.inputs["Roughness"])

    coat_mul = nt.nodes.new("ShaderNodeMath")
    coat_mul.operation = "MULTIPLY"
    coat_mul.location = (340, 20)
    coat_mul.inputs[1].default_value = 0.45
    nt.links.new(tile_mask, coat_mul.inputs[0])
    for ck in ("Coat Weight", "Clearcoat"):
        if ck in bsdf.inputs:
            nt.links.new(coat_mul.outputs["Value"], bsdf.inputs[ck])
            break

    # Micro-ondulación sutil de esmalte + bisel fino de fragua (sin normales de piedra ni displacement)
    bump_glaze = nt.nodes.new("ShaderNodeBump")
    bump_glaze.location = (340, -320)
    bump_glaze.inputs["Strength"].default_value = 0.014
    bump_glaze.inputs["Distance"].default_value = 0.001
    nt.links.new(r_noise.outputs["Fac"], bump_glaze.inputs["Height"])

    bump_grout = nt.nodes.new("ShaderNodeBump")
    bump_grout.location = (560, -320)
    bump_grout.inputs["Strength"].default_value = 0.095
    bump_grout.inputs["Distance"].default_value = 0.002
    nt.links.new(tile_mask, bump_grout.inputs["Height"])
    nt.links.new(bump_glaze.outputs["Normal"], bump_grout.inputs["Normal"])
    nt.links.new(bump_grout.outputs["Normal"], bsdf.inputs["Normal"])

    return "PA_Piso_Ceramica_Aula_BK_CleanGlazed45cm"


def _tune_bano_materials() -> None:
    """Ajusta mármol gris-dorado y cerámica blanca 20x20 cm fiel a 20_bano_2.jpeg."""
    marmol = bpy.data.materials.get("PA_Marmol_Bano_Este_BK")
    if marmol and marmol.use_nodes and marmol.node_tree:
        nt = marmol.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            hsv = nt.nodes.get("IUAC_BanoMarmol_HSV")
            if hsv is None:
                bc = bsdf.inputs["Base Color"]
                src = bc.links[0].from_socket if bc.is_linked else None
                hsv = nt.nodes.new("ShaderNodeHueSaturation")
                hsv.name = "IUAC_BanoMarmol_HSV"
                hsv.location = (bsdf.location.x - 180, bsdf.location.y + 180)
                if src:
                    nt.links.new(src, hsv.inputs["Color"])
                else:
                    hsv.inputs["Color"].default_value = tuple(bc.default_value)
                nt.links.new(hsv.outputs["Color"], bc)
            hsv.inputs["Value"].default_value = 0.60
            hsv.inputs["Saturation"].default_value = 1.18
            bsdf.inputs["Roughness"].default_value = 0.25

    tile = bpy.data.materials.get("M1_PA_Wall_Bano_Tile_Z706")
    if tile and tile.use_nodes and tile.node_tree:
        nt = tile.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            hsv = nt.nodes.get("IUAC_BanoTile_HSV")
            if hsv is None:
                bc = bsdf.inputs["Base Color"]
                src = bc.links[0].from_socket if bc.is_linked else None
                hsv = nt.nodes.new("ShaderNodeHueSaturation")
                hsv.name = "IUAC_BanoTile_HSV"
                hsv.location = (bsdf.location.x - 180, bsdf.location.y + 180)
                if src:
                    nt.links.new(src, hsv.inputs["Color"])
                else:
                    hsv.inputs["Color"].default_value = tuple(bc.default_value)
                nt.links.new(hsv.outputs["Color"], bc)
            hsv.inputs["Value"].default_value = 1.08
            hsv.inputs["Saturation"].default_value = 0.25
            bsdf.inputs["Roughness"].default_value = 0.18
            if "Coat Weight" in bsdf.inputs:
                bsdf.inputs["Coat Weight"].default_value = 0.35
            elif "Clearcoat" in bsdf.inputs:
                bsdf.inputs["Clearcoat"].default_value = 0.35
        mp = next((n for n in nt.nodes if n.type == "MAPPING"), None)
        if mp:
            mp.inputs["Scale"].default_value = (1.0, 1.0, 1.0)


def _add_draped_light_curtain(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    x0: float,
    x1: float,
    y_center: float,
    z0: float,
    z1: float,
    mat_c: bpy.types.Material,
    wing: str,
    room: str,
) -> None:
    _remove_obj(name)
    _remove_obj(f"{name}_Barra")
    mat_bar = _mat("PA_Marco_Aluminio_Plata")
    w = max(x1 - x0, 0.30)
    n_u, n_v = max(36, int(w * 24)), 6
    n_waves = max(7.0, round(w / 0.16))
    bm = bmesh.new()
    grid = []
    for iv in range(n_v + 1):
        tv = iv / n_v
        vz = z0 + tv * (z1 - z0)
        amp = 0.018 + 0.008 * (1.0 - tv)
        row = []
        for iu in range(n_u + 1):
            tu = iu / n_u
            vx = x0 + tu * w
            ph = tu * n_waves * 2.0 * math.pi
            vy = y_center + amp * (math.sin(ph) + 0.2 * math.sin(2.0 * ph + 0.5)) * 0.8
            row.append(bm.verts.new((vx, vy, vz)))
        grid.append(row)
    for iv in range(n_v):
        for iu in range(n_u):
            bm.faces.new((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.004)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    uv_l = bm.loops.layers.uv.verify()
    for f in bm.faces:
        for lp in f.loops:
            lp[uv_l].uv = ((lp.vert.co.x - x0) / w, (lp.vert.co.z - z0) / max(z1 - z0, 1e-4))
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat_c)
    ob = bpy.data.objects.new(name, me)
    _link_parent(ob, col, root, wing, room, "fixture", name)
    _add_cyl(col, root, f"{name}_Barra", (x0 - 0.03, y_center, z1 + 0.018), (x1 + 0.03, y_center, z1 + 0.018), 0.010, mat_bar, 12, wing, room, "fixture", name)


def _reassign_shell_roof_blue_mats(obj: bpy.types.Object | None, root: bpy.types.Object) -> None:
    if obj is None or obj.type != "MESH" or obj.data is None:
        return
    mats = obj.data.materials
    idx_blue = next((i for i, m in enumerate(mats) if m and m.name == "Pared_Estuco_Azul_Aviacion"), None)
    idx_roof = next((i for i, m in enumerate(mats) if m and m.name == "Membrana_Azotea_Rojo_Terracota_PBR"), None)
    if idx_blue is None or idx_roof is None:
        return
    nrm_mat = root.matrix_world.inverted().to_3x3() @ obj.matrix_world.to_3x3()
    for poly in obj.data.polygons:
        n = (nrm_mat @ poly.normal).normalized()
        poly.material_index = idx_roof if n.z > 0.7 else idx_blue
    obj.data.update()


def _ensure_curtain_cloth_shader() -> None:
    curt = bpy.data.materials.get("PA_Cortina_Azul_Rey")
    if curt is None:
        return
    curt.use_nodes = True
    nt = curt.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (820, 0)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.name = "IUAC_LD3_ClothTC"
    tc.location = (-860, 40)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.name = "IUAC_LD3_ClothWeave"
    noise.inputs["Scale"].default_value = 180.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.65
    noise.location = (-600, -140)
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    # Ligera variación tonal natural por altura/pliegue en tela azul rey
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.name = "IUAC_LD3_ClothSep"
    sep.location = (-600, 160)
    nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.name = "IUAC_LD3_ClothVar"
    mr.clamp = True
    mr.inputs["To Min"].default_value = 0.86
    mr.inputs["To Max"].default_value = 1.08
    mr.location = (-380, 160)
    nt.links.new(noise.outputs["Fac"], mr.inputs["Value"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.name = "IUAC_LD3_ClothHSV"
    hsv.inputs["Color"].default_value = (0.018, 0.135, 0.62, 1.0)
    hsv.location = (-160, 180)
    nt.links.new(mr.outputs["Result"], hsv.inputs["Value"])

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.name = "IUAC_LD3_ClothBSDF"
    bsdf.location = (60, 200)
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.72
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.45
    elif "Sheen" in bsdf.inputs:
        bsdf.inputs["Sheen"].default_value = 0.45

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.name = "IUAC_LD3_ClothBump"
    bmp.inputs["Strength"].default_value = 0.045
    bmp.inputs["Distance"].default_value = 0.004
    bmp.location = (-180, -140)
    nt.links.new(noise.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    trl = nt.nodes.new("ShaderNodeBsdfTranslucent")
    trl.name = "IUAC_LD3_ClothTransluc"
    trl.inputs["Color"].default_value = (0.08, 0.34, 0.94, 1.0)
    trl.location = (60, -80)

    mx1 = nt.nodes.new("ShaderNodeMixShader")
    mx1.name = "IUAC_LD3_ClothMix"
    mx1.inputs["Fac"].default_value = 0.28
    mx1.location = (320, 80)
    nt.links.new(bsdf.outputs["BSDF"], mx1.inputs[1])
    nt.links.new(trl.outputs["BSDF"], mx1.inputs[2])

    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.name = "IUAC_LD3_ClothLP"
    lp.location = (320, 260)

    tr_s = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr_s.name = "IUAC_LD3_ClothShadowTr"
    tr_s.inputs["Color"].default_value = (0.58, 0.72, 0.92, 1.0)
    tr_s.location = (320, -140)

    mx_sh = nt.nodes.new("ShaderNodeMixShader")
    mx_sh.name = "IUAC_LD3_ClothShadowFac"
    mx_sh.inputs["Fac"].default_value = 0.55
    mx_sh.location = (480, -60)
    nt.links.new(mx1.outputs["Shader"], mx_sh.inputs[1])
    nt.links.new(tr_s.outputs["BSDF"], mx_sh.inputs[2])

    mx_out = nt.nodes.new("ShaderNodeMixShader")
    mx_out.name = "IUAC_LD3_ClothShadowMix"
    mx_out.location = (640, 40)
    nt.links.new(lp.outputs["Is Shadow Ray"], mx_out.inputs["Fac"])
    nt.links.new(mx1.outputs["Shader"], mx_out.inputs[1])
    nt.links.new(mx_sh.outputs["Shader"], mx_out.inputs[2])
    nt.links.new(mx_out.outputs["Shader"], out.inputs["Surface"])


def _build_exterior_pa1_pa2_pa4_pa6(root: bpy.types.Object) -> dict[str, Any]:
    col_baer = _get_col(EXT_BAER_COL_NAME)
    col_torre = _get_col(EXT_TORRE_COL_NAME)
    col_air = _get_col(EXT_AIRSIDE_COL_NAME)
    col_rec = _get_col(INT_REC_COL_NAME)
    col_emp = _get_col(EMPALME_COL_NAME)

    m_blue = _mat("Pared_Estuco_Azul_Aviacion")
    m_roof = _mat("Membrana_Azotea_Rojo_Terracota_PBR")
    m_entrec = _mat("Entrecalle_Gris_Claro_2026")
    m_blk = _mat("Aluminio_Anodizado_Negro")
    m_vazul = _mat("Vidrio_Reflectivo_Azul_Oscuro")
    m_gris_int = _mat("Int_Zocalo_Gris_Medio")
    m_wh_int = _mat("Int_Pared_Blanca_Satin")
    m_rod_int = _mat("Int_Rodapie_Negro")
    m_terrazzo = _mat("Int_Terrazzo_PA_Crema")
    m_techo_int = _mat("Int_Techo_Blanco_Mate")
    m_metal_osc = _mat("Int_Metal_Oscuro")

    Ri = root.matrix_world.inverted()

    # 1A. PA_Central envolvente exterior: X[-21.25, -6.18], Y[-2.44, 3.50]
    _add_hollow_parts(
        col_baer, root, "PA_Central_Base",
        [
            (X_PA1_EXT_W, X_PA1_EXT_E, Y_PA1_EXT_S, 3.50, 3.48, 4.38),
            (X_PA1_EXT_W, X_PA1_EXT_E, Y_PA1_EXT_S, Y_PA1_WALL_S_IN, 4.38, Z_PA1_WIN_BOT),
            (X_PA1_EXT_W, X_ALFA_W - 0.02, Y_PA1_EXT_S, 2.60, 4.38, Z_PA1_WIN_BOT),
            (X_BRAVO_E + 0.02, X_PA1_EXT_E, Y_PA1_EXT_S, 2.60, 4.38, Z_PA1_WIN_BOT),
        ],
        m_blue, uv_tile=1.5,
    )
    _add_hollow_parts(
        col_baer, root, "PA_Central_Superior",
        [
            (X_PA1_EXT_W, X_PA1_EXT_E, Y_PA1_EXT_S, 3.50, 8.14, 9.05),
            (X_PA1_EXT_W, X_PA1_EXT_E, Y_PA1_EXT_S, Y_PA1_WALL_S_IN, Z_PA1_WIN_TOP, 8.14),
            (X_PA1_EXT_W, X_ALFA_W - 0.02, Y_PA1_EXT_S, 2.60, Z_PA1_WIN_TOP, 8.14),
            (X_BRAVO_E + 0.02, X_PA1_EXT_E, Y_PA1_EXT_S, 2.60, Z_PA1_WIN_TOP, 8.14),
        ],
        m_blue, top_mat=m_roof, uv_tile=1.5,
    )
    # Laterales Oeste y Este a altura de ventana
    _add_box(col_baer, root, "PA_Central_Lat_Oeste", (X_PA1_EXT_W, X_ALFA_W - 0.02, Y_PA1_WALL_S_IN, 2.60, Z_PA1_WIN_BOT, Z_PA1_WIN_TOP), m_blue, 1.5)
    _add_box(col_baer, root, "PA_Central_Lat_Este", (X_BRAVO_E + 0.02, X_PA1_EXT_E, Y_PA1_WALL_S_IN, 2.60, Z_PA1_WIN_BOT, Z_PA1_WIN_TOP), m_blue, 1.5)

    # Ensanchar PA_Central_Transicion_Losa al Oeste (-20.15 -> -21.25)
    tr = bpy.data.objects.get("PA_Central_Transicion_Losa")
    if tr and tr.type == "MESH":
        for v in tr.data.vertices:
            lp = Ri @ (tr.matrix_world @ v.co)
            if abs(lp.x - (-20.15)) < 0.05:
                lp.x = X_PA1_EXT_W
                v.co = tr.matrix_world.inverted() @ (root.matrix_world @ lp)
        tr.data.update()

    # Pilares y 5 ventanas anchas
    for idx_p, px0, px1 in PA1_PIERS:
        _add_box(col_baer, root, f"PA_Central_Pilar_{idx_p}", (px0, px1, Y_PA1_EXT_S, Y_PA1_WALL_S_IN, Z_PA1_WIN_BOT, Z_PA1_WIN_TOP), m_blue, 1.5)
    for wid, wx0, wx1 in PA1_WINS:
        _add_framed_window_y(col_baer, root, f"PA_Central_Ventana_{wid}", wx0, wx1, -2.35, Z_PA1_WIN_BOT, Z_PA1_WIN_TOP, m_blk, m_vazul)

    # Ocultar fondos ciegos
    for nm in ["PA_Central_Trasero"] + [f"PA_Central_Vent_Fondo_{i}" for i in range(1, 6)]:
        o = bpy.data.objects.get(nm)
        if o:
            o.hide_render = True
            o.hide_viewport = True

    # Marco relieve azul alrededor de las 5 ventanas
    _add_box(col_baer, root, "PA_Central_Marco_Relieve_Sup", (-20.25, -7.45, Y_PA1_EXT_S - 0.10, Y_PA1_EXT_S, Z_PA1_WIN_TOP, Z_PA1_WIN_TOP + 0.14), m_blue, 1.5)
    _add_box(col_baer, root, "PA_Central_Marco_Relieve_Inf", (-20.25, -7.45, Y_PA1_EXT_S - 0.10, Y_PA1_EXT_S, Z_PA1_WIN_BOT - 0.14, Z_PA1_WIN_BOT), m_blue, 1.5)
    _add_box(col_baer, root, "PA_Central_Marco_Relieve_Izq", (-20.25, -20.10, Y_PA1_EXT_S - 0.10, Y_PA1_EXT_S, Z_PA1_WIN_BOT, Z_PA1_WIN_TOP), m_blue, 1.5)
    _add_box(col_baer, root, "PA_Central_Marco_Relieve_Der", (-7.60, -7.45, Y_PA1_EXT_S - 0.10, Y_PA1_EXT_S, Z_PA1_WIN_BOT, Z_PA1_WIN_TOP), m_blue, 1.5)

    # Entrecalles horizontales (5.35 / 7.35 / 8.25 m) + retorno Oeste hacia PA2 (-0.26)
    for tag, zc in (("535", 5.35), ("735", 7.35), ("825", 8.25)):
        _add_box(col_baer, root, f"PA_Central_Entrecalle_{tag}", (X_PA1_EXT_W, X_PA1_EXT_E, Y_PA1_EXT_S - 0.012, Y_PA1_EXT_S + 0.002, zc - 0.014, zc + 0.014), m_entrec, 1.0)
        _add_box(col_baer, root, f"PA_Central_Entrecalle_O_{tag}", (X_PA1_EXT_W - 0.012, X_PA1_EXT_W + 0.002, Y_PA1_EXT_S, Y_PA2_EXT_S, zc - 0.014, zc + 0.014), m_entrec, 1.0)

    # BAER marquesina y rótulos laterales recortados a Y <= -2.45 (con UV completo [0, 1] y recarga 4K)
    _clamp_obj_y_max_local(bpy.data.objects.get("BAER_Marquesina_Cuerpo"), root, -2.45, adjust_uv_x=False)
    _clamp_obj_y_max_local(bpy.data.objects.get("BAER_Portico_Techo_Trasero"), root, -2.44, adjust_uv_x=False)
    for lat_nm, y_left, y_right in (
        ("BAER_Rotulo_Lateral_Este_4K", -25.13, -2.45),
        ("BAER_Rotulo_Lateral_Oeste_4K", -2.45, -25.13),
    ):
        lat_ob = bpy.data.objects.get(lat_nm)
        if lat_ob and lat_ob.type == "MESH" and lat_ob.data:
            _clamp_obj_y_max_local(lat_ob, root, -2.45, adjust_uv_x=False)
            uv_l = lat_ob.data.uv_layers.active or lat_ob.data.uv_layers.new(name="UVMap")
            mw_lat = Ri @ lat_ob.matrix_world
            z_vals = [(mw_lat @ v.co).z for v in lat_ob.data.vertices]
            z0_l, z1_l = min(z_vals), max(z_vals)
            for poly in lat_ob.data.polygons:
                for li in poly.loop_indices:
                    co = mw_lat @ lat_ob.data.vertices[lat_ob.data.loops[li].vertex_index].co
                    u = (co.y - y_left) / (y_right - y_left)
                    v = (co.z - z0_l) / max(z1_l - z0_l, 1e-4)
                    uv_l.data[li].uv = (max(0.0, min(1.0, u)), max(0.0, min(1.0, v)))
            lat_ob.data.update()

    baer_lat_path = Path(__file__).resolve().parents[2] / "escenas" / "assets" / "textures" / "fachada" / "faldon_baer_lateral_4k.png"
    if baer_lat_path.is_file():
        baer_img = bpy.data.images.get("faldon_baer_lateral_4k.png")
        if baer_img is None:
            baer_img = bpy.data.images.load(str(baer_lat_path), check_existing=False)
        else:
            if baer_img.packed_file is not None:
                baer_img.unpack(method="REMOVE")
            baer_img.filepath = str(baer_lat_path)
            baer_img.reload()
        baer_img.colorspace_settings.name = "sRGB"
        baer_img.pack()
        for im in bpy.data.images:
            if im != baer_img and im.name.startswith("faldon_baer_lateral_4k"):
                if im.packed_file is not None:
                    im.unpack(method="REMOVE")
                im.filepath = str(baer_lat_path)
                im.reload()
                im.colorspace_settings.name = "sRGB"
                im.pack()
        mat_lat = bpy.data.materials.get("Faldon_BAER_Lateral_4K")
        if mat_lat and mat_lat.use_nodes and mat_lat.node_tree:
            for nd in mat_lat.node_tree.nodes:
                if nd.type == "TEX_IMAGE":
                    nd.image = baer_img

    # Desplazar HVAC frontal de PA_Central idempotentemente hacia Y[-3.84, -2.54]
    hvac_izq = bpy.data.objects.get("PA_Central_HVAC_PB_Izq")
    if hvac_izq:
        cur_ymax = max((Ri @ (hvac_izq.matrix_world @ v.co)).y for v in hvac_izq.data.vertices)
        if cur_ymax > -2.50:
            dy_hvac = -2.54 - cur_ymax
            for hnm in ("PA_Central_HVAC_PB_Izq", "PA_Central_HVAC_PB_Ducto", "PA_Central_HVAC_PB_Rejilla"):
                _translate_obj_local(bpy.data.objects.get(hnm), root, dy=dy_hvac)
    _add_box(col_baer, root, "PA_Central_HVAC_PB_Caja", (-21.05, -20.75, -2.56, -2.44, 4.55, 4.95), _mat("Gris_Industrial_Azotea"), 0.5)

    # Recortar barandal superior BAER donde penetra PA_Central
    baer_bar = bpy.data.objects.get("BAER_Barandal_Superior")
    if baer_bar and baer_bar.type == "MESH":
        _carve_box_exact(baer_bar, root, (-21.30, -6.15, -2.46, -1.70, 4.90, 5.45))

    # Conduits exteriores esquina Oeste de PA_Central
    for cnm in ("PA_Oeste_Conduit_Azul_01", "PA_Oeste_Conduit_Azul_02"):
        co = bpy.data.objects.get(cnm)
        if co:
            xs = [(Ri @ (co.matrix_world @ v.co)).x for v in co.data.vertices]
            ys = [(Ri @ (co.matrix_world @ v.co)).y for v in co.data.vertices]
            dx_c = -1.10 if max(xs) > -20.8 else 0.0
            dy_c = -0.60 if max(ys) > 0.0 else 0.0
            if dx_c or dy_c:
                _translate_obj_local(co, root, dx=dx_c, dy=dy_c)
    for cnm, cx, cz in (("PA_Oeste_Conduit_TramoY_01", -21.32, 4.67), ("PA_Oeste_Conduit_TramoY_02", -21.18, 4.76)):
        _add_cyl(col_baer, root, cnm, (cx, Y_PA1_EXT_S, cz), (cx, Y_PA2_EXT_S, cz), 0.036, m_blue, 10)

    # Ocultar solo fondo ciego obsoleto de PA_Ventana_Jefatura_2 (ventana visible en fachada Sur PA2)
    for nm in ("PA_Ventana_Jefatura_Fondo_2", "PA_Ventana_Jefatura_Repisa_2"):
        o = bpy.data.objects.get(nm)
        if o:
            o.hide_render = True
            o.hide_viewport = True

    # 1B. Muro Sur del Pasillo Principal (Int3B): eliminar infill muerto y mover AccesoAB a X[-14.50, -13.50]
    _remove_obj("M1_Int3B_MuroS_Infill_PA1_O")
    _remove_obj("M1_Int3B_MuroS_Infill_PA1_E")

    # Empujar vanos altos de Int3B para que jamás invadan PA1 (Y_max PA1 = 2.56)
    for i in range(1, 5):
        for pfx in ("Int3B_MuroS_VanoFondo_", "Int3B_MuroS_VanoHead_", "Int3B_MuroS_VanoSill_", "Int3B_MuroS_VanoJ_L_", "Int3B_MuroS_VanoJ_R_"):
            vo = bpy.data.objects.get(f"{pfx}{i}")
            if vo and vo.type == "MESH":
                for v in vo.data.vertices:
                    lp = Ri @ (vo.matrix_world @ v.co)
                    if lp.y < 2.57:
                        lp.y = 2.57
                        v.co = vo.matrix_world.inverted() @ (root.matrix_world @ lp)
                vo.data.update()

    # Reconstruir Int3B_MuroS_Gris, Blanco_Inf, Rodapie desde -21.48 con puerta en X[-14.50, -13.50]
    _add_hollow_parts(
        col_rec, root, "Int3B_MuroS_Gris",
        [
            (-21.48, -14.50, 2.60, 2.69, 4.45, 6.05),
            (-13.50, -6.00, 2.60, 2.69, 4.45, 6.05),
        ],
        m_gris_int, uv_tile=1.0,
    )
    _add_hollow_parts(
        col_rec, root, "Int3B_MuroS_Blanco_Inf",
        [
            (-21.48, -14.50, 2.60, 2.69, 6.05, 6.80),
            (-14.50, -13.50, 2.60, 2.69, 6.55, 6.80),
            (-13.50, -6.00, 2.60, 2.69, 6.05, 6.80),
        ],
        m_wh_int, uv_tile=1.0,
    )
    _add_hollow_parts(
        col_rec, root, "Int3B_MuroS_Rodapie",
        [
            (-21.48, -14.50, 2.69, 2.71, 4.46, 4.54),
            (-13.50, -6.00, 2.69, 2.71, 4.46, 4.54),
        ],
        m_rod_int, uv_tile=0.5,
    )
    for ms_nm in ("Int3B_MuroS_Blanco_Sup", "Int3B_MuroS_Pilar_Fin"):
        ms_ob = bpy.data.objects.get(ms_nm)
        if ms_ob and ms_ob.type == "MESH":
            mw_ms = ms_ob.matrix_world
            mwi_ms = mw_ms.inverted()
            changed_ms = False
            for v in ms_ob.data.vertices:
                lp = Ri @ (mw_ms @ v.co)
                if lp.x < -21.48:
                    lp.x = -21.48
                    v.co = mwi_ms @ (root.matrix_world @ lp)
                    changed_ms = True
            if changed_ms:
                ms_ob.data.update()
    # Garganta y umbral limpios de AccesoAB alineados a X[-14.50, -13.50], Y[2.56, 2.68]
    _add_box(col_emp, root, "M1_Int3B_AccesoAB_Throat_Piso", (-14.50, -13.50, 2.56, 2.68, 4.38, 4.462), m_terrazzo, 0.90)
    _add_box(col_emp, root, "M1_Empalme_INT3B_PA1_Puerta", (-14.50, -13.50, 2.54, 2.60, 4.38, 4.461), m_metal_osc, 0.5)
    _add_box(col_emp, root, "M1_Int3B_AccesoAB_Throat_L_Gris", (-14.56, -14.50, 2.56, 2.60, 4.456, 6.05), m_gris_int, 1.0)
    _add_box(col_emp, root, "M1_Int3B_AccesoAB_Throat_L_Blanco", (-14.56, -14.50, 2.56, 2.60, 6.05, 6.55), m_wh_int, 1.0)
    _add_box(col_emp, root, "M1_Int3B_AccesoAB_Throat_R_Gris", (-13.50, -13.44, 2.56, 2.60, 4.456, 6.05), m_gris_int, 1.0)
    _add_box(col_emp, root, "M1_Int3B_AccesoAB_Throat_R_Blanco", (-13.50, -13.44, 2.56, 2.60, 6.05, 6.55), m_wh_int, 1.0)
    _add_box(col_emp, root, "M1_Int3B_AccesoAB_Throat_Techo", (-14.56, -13.44, 2.56, 2.60, 6.51, 6.59), m_techo_int, 1.0)

    # 1C. PA2 Exterior unificado: Jefatura (2.51 m) + Baño PA (2.32 m) pegados en X[-26.50, -21.25]
    for dup_nm in ("PA2_Jef_ExtShell_Sur", "PA2_Jef_Entrecalle_535", "PA2_Jef_Entrecalle_735", "PA2_Base_Apron_Jef", "PA_Bloque_Oeste_Ent_LatO"):
        _remove_obj(dup_nm)

    _add_hollow_parts(
        col_baer, root, "PA_Bloque_Retranqueado_Base",
        [
            (X_BANO_EXT_W, X_PA1_EXT_W, Y_PA2_EXT_S, Y_PA2_IN_S, 4.45, 5.35),
            (X_BANO_EXT_W, -26.40, Y_PA2_IN_S, 2.62, 4.45, 5.35),
            (-21.35, X_PA1_EXT_W, Y_PA2_IN_S, 2.62, 4.45, 5.35),
        ],
        m_blue, uv_tile=1.5,
    )
    _add_hollow_parts(
        col_baer, root, "PA_Bloque_Retranqueado_Oeste",
        [
            (X_BANO_EXT_W, X_PA1_EXT_W, Y_PA2_EXT_S, Y_PA2_IN_S, 5.35, 6.44),
            (X_BANO_EXT_W, X_PA1_EXT_W, Y_PA2_EXT_S, Y_PA2_IN_S, 6.96, 8.25),
            (X_BANO_EXT_W, -25.15, Y_PA2_EXT_S, Y_PA2_IN_S, 6.44, 6.96),
            (-23.97, -23.57, Y_PA2_EXT_S, Y_PA2_IN_S, 6.44, 6.96),
            (-22.39, X_PA1_EXT_W, Y_PA2_EXT_S, Y_PA2_IN_S, 6.44, 6.96),
            (X_BANO_EXT_W, -26.40, Y_PA2_IN_S, 2.62, 5.35, 8.25),
            (-21.35, X_PA1_EXT_W, Y_PA2_IN_S, 2.62, 5.35, 8.25),
            (X_BANO_EXT_W, -23.80, Y_PA2_IN_S, 2.62, 7.12, 8.25),
            (-23.80, X_PA1_EXT_W, Y_PA2_IN_S, 2.62, 7.46, 8.25),
            (X_BANO_EXT_W, X_PA1_EXT_W, 2.62, 4.68, 8.14, 8.25),
        ],
        m_blue, top_mat=m_roof, uv_tile=1.5,
    )

    for enm, zc in (("PA_Bloque_Oeste_Entrecalle", 7.35), ("PA_Bloque_Oeste_Entrecalle_535", 5.35)):
        _add_box(col_baer, root, enm, (X_BANO_EXT_W, X_PA1_EXT_W, Y_PA2_EXT_S - 0.012, Y_PA2_EXT_S + 0.002, zc - 0.014, zc + 0.014), m_entrec, 1.0)

    # Dos ventanas exteriores gemelas en fachada Sur PA2: Jefatura [-25.15, -23.97] y Baño [-23.57, -22.39]
    _add_framed_window_y(col_baer, root, "PA_Ventana_Jefatura_2", -25.15, -23.97, -0.27, 6.44, 6.96, m_blk, m_vazul)
    _add_framed_window_y(col_baer, root, "PA_Ventana_Jefatura_1", -23.57, -22.39, -0.27, 6.44, 6.96, m_blk, m_vazul)
    for w_nm in ("PA_Ventana_Jefatura_2_Marco", "PA_Ventana_Jefatura_2_Vidrio", "PA_Ventana_Jefatura_1_Marco", "PA_Ventana_Jefatura_1_Vidrio"):
        wo = bpy.data.objects.get(w_nm)
        if wo:
            wo.hide_render = False
            wo.hide_viewport = False
    _add_box(col_baer, root, "PA_Ventana_Jefatura_Repisa_1", (-25.25, -22.29, -0.40, -0.26, 6.36, 6.44), m_blue, 1.5)

    # Jefatura + ducha ampliada Baño + despeje esquina SO curva del pasillo en PA_Bloque_Curvo_Oeste
    bco = bpy.data.objects.get("PA_Bloque_Curvo_Oeste")
    if bco and bco.type == "MESH":
        _carve_box_exact(bco, root, (-26.44, -23.80, -0.36, 2.64, 4.46, 7.12))
        _carve_box_exact(bco, root, (-23.80, -23.30, -0.36, 2.64, 4.46, 7.46))
        _carve_box_exact(bco, root, (-28.05, -26.48, 0.48, 4.68, 4.42, 8.20))
        _reassign_shell_roof_blue_mats(bco, root)

    # Remate curvo exterior azul del pasillo Oeste + puerta metálica gris angosta empotrada + puerta Baño NE 0.72 m
    _rebuild_west_corridor_curve_and_doors(root)

    # Recortar barandal rojo de terraza oeste y quitar muñón aislado en X > -24.32 (vía bmesh limpio)
    west_bar = bpy.data.objects.get("PA_Oeste_Barandal_Terraza_Rojo")
    if west_bar and west_bar.type == "MESH":
        _carve_box_exact(west_bar, root, (-26.52, -24.28, -0.38, 0.60, 5.20, 6.40))
        bm_wb = bmesh.new()
        bm_wb.from_mesh(west_bar.data)
        mw_wb = Ri @ west_bar.matrix_world
        dead_f = [f for f in bm_wb.faces if any((mw_wb @ v.co).x > -24.32 for v in f.verts)]
        if dead_f:
            bmesh.ops.delete(bm_wb, geom=dead_f, context="FACES")
            bm_wb.to_mesh(west_bar.data)
            west_bar.data.update()
        bm_wb.free()

    # Ocultar ventana de esquina obsoleta ahora dentro del módulo de ducha
    for nm in ("PA_Oeste_Esquina_Vent_Fondo", "PA_Oeste_Esquina_Vent_Reja_Marco", "PA_Oeste_Esquina_Vent_Reja_Vidrio"):
        o = bpy.data.objects.get(nm)
        if o:
            o.hide_render = True
            o.hide_viewport = True

    # Base sólida unificada bajo PA2 + parapeto continuo al Oeste de Jefatura
    _add_box(col_baer, root, "PA2_Base_Apron_Bano", (X_BANO_EXT_W, X_PA1_EXT_W, Y_PA2_EXT_S, 0.56, 3.48, 4.45), m_blue, 1.5)
    _add_hollow_parts(
        col_baer, root, "Guardia_Continuacion_Parapeto",
        [
            (-28.38, -26.50, 0.34, 0.55, 3.48, 5.35),
        ],
        m_blue, uv_tile=1.5,
    )
    _add_hollow_parts(
        col_baer, root, "Guardia_Continuacion_Entrecalle_402",
        [
            (-28.38, -26.50, 0.33, 0.34, 4.01, 4.03),
        ],
        m_entrec, uv_tile=1.0,
    )

    # 1D. PA4 Aula Charlie exterior: extender Norte a Y=9.11 (9 losas x 0.45 m) y reubicar puerta Int3A a X[-1.95, -1.05]
    ch_body = bpy.data.objects.get("PA_Este_Aula_Charlie_Cuerpo")
    if ch_body and ch_body.type == "MESH":
        y_max_cb = max((Ri @ (ch_body.matrix_world @ v.co)).y for v in ch_body.data.vertices)
        if abs(y_max_cb - Y_CHARLIE_EXT_N) > 0.01:
            for v in ch_body.data.vertices:
                lp = Ri @ (ch_body.matrix_world @ v.co)
                if lp.y > y_max_cb - 0.03:
                    lp.y = Y_CHARLIE_EXT_N
                    v.co = ch_body.matrix_world.inverted() @ (root.matrix_world @ lp)
                elif lp.y > 8.15:
                    lp.y = Y_CHARLIE_IN_N + 0.02
                    v.co = ch_body.matrix_world.inverted() @ (root.matrix_world @ lp)
            ch_body.data.update()
    for enm in ("PA_Charlie_Entrecalle_E_7.05", "PA_Charlie_Entrecalle_E_8.05"):
        eo = bpy.data.objects.get(enm)
        if eo and eo.type == "MESH":
            for v in eo.data.vertices:
                lp = Ri @ (eo.matrix_world @ v.co)
                if lp.y > 8.30:
                    lp.y = Y_CHARLIE_EXT_N
                    v.co = eo.matrix_world.inverted() @ (root.matrix_world @ lp)
            eo.data.update()
    # Recortar borde Sur solo de los tramos de terraza/parapeto que se solapan con Charlie en X
    for dnm in (
        "PA_Descanso1_Terraza_Roja", "PA_Descanso1_Murete_Este",
        "PA_Descanso1_Murete_Albardilla", "PA_Descanso1_Muro_Bajo", "PA_Descanso1_Muro_Alto",
    ):
        do = bpy.data.objects.get(dnm)
        if do and do.type == "MESH":
            target_y = Y_CHARLIE_EXT_N - 0.02 if "Albardilla" in dnm else Y_CHARLIE_EXT_N
            changed_d = False
            for v in do.data.vertices:
                lp = Ri @ (do.matrix_world @ v.co)
                if lp.y < target_y - 0.01:
                    lp.y = target_y
                    v.co = do.matrix_world.inverted() @ (root.matrix_world @ lp)
                    changed_d = True
            if changed_d:
                do.data.update()

    # Sellar hueco antiguo de Charlie entre X[-3.90, -2.06] y ajustar espinas/muretes Norte
    _add_box(col_torre, root, "PA4_Charlie_Cierre_Oeste_Ext", (-3.90, -2.06, 4.60, Y_CHARLIE_EXT_N, 4.45, 7.20), m_blue, 1.5)
    esp_ne = bpy.data.objects.get("PA_Espina_Este_Norte_Charlie")
    if esp_ne and esp_ne.type == "MESH":
        y_max_en = max((Ri @ (esp_ne.matrix_world @ v.co)).y for v in esp_ne.data.vertices)
        if abs(y_max_en - Y_CHARLIE_EXT_N) > 0.01:
            for v in esp_ne.data.vertices:
                lp = Ri @ (esp_ne.matrix_world @ v.co)
                if lp.y > y_max_en - 0.03:
                    lp.y = Y_CHARLIE_EXT_N
                    v.co = esp_ne.matrix_world.inverted() @ (root.matrix_world @ lp)
                elif lp.y > 8.15:
                    lp.y = Y_CHARLIE_IN_N + 0.02
                    v.co = esp_ne.matrix_world.inverted() @ (root.matrix_world @ lp)
            esp_ne.data.update()
    # Reconstruir PA_Espina_Central completa (restaura losa de azotea Z=9.20 sobre atrio Int2/Int3A)
    espina_boxes = [
        (-6.18, -0.28, 0.00, 8.40, 8.14, 9.20),   # losa/cuerpo superior azotea principal
        (-6.18, -5.98, 4.55, 8.40, 4.20, 8.14),   # muro oeste pasillo
        (-3.91, -3.88, 4.60, 8.40, 4.20, 8.14),   # muro este pasillo
        (-3.88, -0.28, 4.60, 8.40, 7.16, 8.14),   # plénum sobre Charlie (limpio sobre Z=7.11..7.15)
        (-3.88, -0.28, 4.60, 8.54, 4.20, 4.44),   # losa soporte piso bajo Charlie
        (-3.91, -0.28, 4.12, 4.60, 4.20, 4.38),
        (-3.91, -0.28, 0.55, 4.12, 4.27, 4.38),
        (-6.18, -5.84, 0.55, 8.40, 4.20, 4.38),
        (-5.84, -3.91, 4.12, 8.40, 4.20, 4.38),
        (-5.84, -3.91, 0.55, 4.12, 4.27, 4.38),
    ]
    _add_hollow_parts(col_torre, root, "PA_Espina_Central", espina_boxes, m_blue, top_mat=m_roof, uv_tile=1.5)
    _add_hollow_parts(
        col_torre, root, "PA4_Charlie_Norte_ExtCap",
        [
            (-2.12, 0.00, Y_CHARLIE_IN_N + 0.02, Y_CHARLIE_EXT_N, 3.75, 7.20),
            (-2.12, -2.05, 8.40, Y_CHARLIE_EXT_N, 3.75, 7.20),
            (-2.12, 0.00, 8.40, Y_CHARLIE_EXT_N, 3.75, 4.44),
        ],
        m_blue, uv_tile=1.5,
    )
    _add_box(col_torre, root, "PA4_Charlie_Norte_RoofCap", (-3.85, 0.00, 8.40, Y_CHARLIE_EXT_N, 7.20, 8.40), m_blue, 1.5, top_mat=m_roof)
    pat_sur = bpy.data.objects.get("PatioAC_Murete_Sur")
    if pat_sur and pat_sur.type == "MESH":
        min_y_ps = min((Ri @ (pat_sur.matrix_world @ v.co)).y for v in pat_sur.data.vertices)
        if min_y_ps < Y_CHARLIE_EXT_N - 0.01:
            dy_ps = Y_CHARLIE_EXT_N - min_y_ps
            for mnm in ("PatioAC_Murete_Sur", "PatioAC_Murete_Sur_Albardilla"):
                _translate_obj_local(bpy.data.objects.get(mnm), root, dy=dy_ps)

    # Reconstruir Int3A_MuroN_* con puerta a Charlie en X[-1.95, -1.05]
    _add_hollow_parts(
        col_rec, root, "Int3A_MuroN_Gris",
        [
            (-6.00, -5.50, 4.52, 4.60, 4.45, 5.95),
            (-4.00, -1.95, 4.52, 4.60, 4.45, 5.95),
            (-1.05, -0.28, 4.52, 4.60, 4.45, 5.95),
        ],
        m_gris_int, uv_tile=1.0,
    )
    _add_hollow_parts(
        col_rec, root, "Int3A_MuroN_Blanco",
        [
            (-6.00, -5.50, 4.52, 4.60, 5.95, 8.08),
            (-5.50, -4.00, 4.52, 4.60, 6.55, 8.08),
            (-4.00, -1.95, 4.52, 4.60, 5.95, 8.08),
            (-1.95, -1.05, 4.52, 4.60, 6.55, 8.08),
            (-1.05, -0.28, 4.52, 4.60, 5.95, 8.08),
        ],
        m_wh_int, uv_tile=1.0,
    )
    _add_hollow_parts(
        col_rec, root, "Int3A_MuroN_Rodapie",
        [
            (-6.00, -5.50, 4.50, 4.52, 4.46, 4.54),
            (-4.00, -1.95, 4.50, 4.52, 4.46, 4.54),
            (-1.05, -0.28, 4.50, 4.52, 4.46, 4.54),
        ],
        m_rod_int, uv_tile=0.5,
    )
    # Mover marco puerta secundaria Int3A de X[-3.40, -2.50] a X[-1.95, -1.05]
    ml = bpy.data.objects.get("Int3A_Puerta_Sec_Derecha_Marco_L")
    if ml:
        xs = [(Ri @ (ml.matrix_world @ v.co)).x for v in ml.data.vertices]
        if min(xs) < -2.5:
            for nm in ("Int3A_Puerta_Sec_Derecha_Marco_L", "Int3A_Puerta_Sec_Derecha_Marco_R", "Int3A_Puerta_Sec_Derecha_Marco_T"):
                _translate_obj_local(bpy.data.objects.get(nm), root, dx=1.45)

    # 1E. PA6 Eco: asegurar abertura exterior Norte detrás de StripWin ampliada (X[-10.00, -7.70], Z[6.44, 6.88])
    for vnm in ("PA_Airside_Eco_Vent2_Marco", "PA_Airside_Eco_Vent2_Vidrio"):
        vo = bpy.data.objects.get(vnm)
        if vo and vo.type == "MESH":
            for v in vo.data.vertices:
                lp = Ri @ (vo.matrix_world @ v.co)
                if 6.68 < lp.z < 6.80:
                    lp.z = 6.90
                    v.co = vo.matrix_world.inverted() @ (root.matrix_world @ lp)
            vo.data.update()
    eco_ext = bpy.data.objects.get("PA_Airside_Aula_Eco")
    if eco_ext and eco_ext.type == "MESH":
        # Elevar sofito interior del techo (7.16 -> 7.36) preservando cota exterior (7.95)
        for v in eco_ext.data.vertices:
            lp = Ri @ (eco_ext.matrix_world @ v.co)
            if abs(lp.z - 7.16) < 0.02:
                lp.z = 7.36
                v.co = eco_ext.matrix_world.inverted() @ (root.matrix_world @ lp)
        eco_ext.data.update()
        _carve_box_exact(eco_ext, root, (-10.04, -7.66, 30.44, 30.70, 6.42, 6.92))
        # Perforar paso físico real hacia Vestíbulo Norte en Y[27.25, 28.45], Z[4.62, 6.68]
        _carve_box_exact(eco_ext, root, (-6.32, -5.70, 27.25, 28.45, 4.62, 6.68))
        _reassign_shell_roof_blue_mats(eco_ext, root)

    torre_nuc = bpy.data.objects.get("Torre_Antigua_Nucleo_Int")
    if torre_nuc and torre_nuc.type == "MESH":
        _carve_box_exact(torre_nuc, root, (-6.32, -5.70, 27.25, 28.45, 4.62, 6.68))
        _reassign_shell_roof_blue_mats(torre_nuc, root)

    return {
        "pa_central_bounds_xy": [X_PA1_EXT_W, X_PA1_EXT_E, Y_PA1_EXT_S, 3.50],
        "pa2_ext_y_s": Y_PA2_EXT_S,
        "charlie_ext_y_n": Y_CHARLIE_EXT_N,
        "wins_m": [round(b - a, 2) for _, a, b in PA1_WINS],
    }


def _purge_room_arch(room_id: str, keep_prefixes: tuple[str, ...], keep_exact: set[str], delete_prefixes: tuple[str, ...]) -> int:
    pa_col = bpy.data.collections.get(PA_COL_NAME)
    if pa_col is None:
        return 0
    to_del = []
    for ob in list(pa_col.objects):
        if ob.get("m1_room") != room_id:
            continue
        if ob.name in keep_exact:
            continue
        if any(ob.name.startswith(p) for p in delete_prefixes):
            to_del.append(ob)
            continue
        if any(ob.name.startswith(p) for p in keep_prefixes):
            continue
    for ob in to_del:
        _remove_obj(ob)
    return len(to_del)


def _rebuild_alfa(col_pa: bpy.types.Collection, root: bpy.types.Object) -> dict[str, Any]:
    m_wall = _mat("Pared_Pintura_Blanca_Cepillada.001")
    m_bb = _mat("M1_PA_Baseboard_Black")
    m_floor = _mat("PA_Piso_Ceramica_Aula_BK")
    m_tile = _mat("PA_Techo_Modular_Acustico_BK")
    m_grid = _mat("M1_PA_Ceiling_Grid_White")
    m_metal = _mat("RecP_Metal_Negro_Mate.001")
    m_alu = _mat("PA_Marco_Aluminio_Plata")
    m_wb = _mat("PA_Pizarra_Acrilica_Blanca")
    m_wood = _mat("PA_Madera_Pupitre_Miel")
    m_pvc = _mat("PA_PVC_Blanco")

    purged = _purge_room_arch(
        "alfa",
        keep_prefixes=("PA1_Alfa_Pupitre_", "PA1_Alfa_SplitAC_1", "PA1_Alfa_TV_Pantalla", "PA1_Alfa_Papelera"),
        keep_exact={"PA1_Alfa_SplitAC_1", "PA1_Alfa_TV_Pantalla", "PA1_Alfa_Papelera"},
        delete_prefixes=(
            "Alfa_", "fl_pa1_alfa", "Techo_Alfa_", "Panel_L_Alfa_",
            "PA1_Alfa_Cortina_", "PA1_Alfa_Atril_", "PA1_Alfa_Pizarra_", "PA1_Alfa_SplitAC_Duct",
            "PA1_Alfa_Pupitre_17",
        ),
    )

    # Piso y cielorraso 0.60 (X) x 1.20 (Y)
    _add_box(col_pa, root, "fl_pa1_alfa", (X_ALFA_W - 0.04, X_ALFA_E + 0.02, Y_PA1_WALL_S_IN - 0.04, Y_PA1_WALL_N_IN + 0.04, 4.440, Z_PA1_FLOOR), m_floor, 0.45, "PA1", "alfa", "floor")
    _add_modular_ceiling(col_pa, root, "Techo_Alfa", X_ALFA_W - 0.02, X_ALFA_E + 0.02, Y_PA1_WALL_S_IN - 0.02, Y_PA1_WALL_N_IN + 0.02, Z_PA1_CEIL, m_tile, m_grid, "PA1", "alfa", tile_x=0.60, tile_y=1.20)
    for idx, lx in enumerate((-19.15, -16.75), start=1):
        _add_ceiling_light(col_pa, root, f"Panel_L_Alfa_{idx}", (lx, 0.17, Z_PA1_CEIL), "square_surface", 0.34, 0.34, 95.0, "PA1", "alfa")

    # Muros Oeste, Norte, Sur + derrames con repisa profunda
    _add_wall_with_openings(col_pa, root, "Alfa_Muro_Oeste", "X", X_ALFA_W - 0.04, 0.08, Y_PA1_WALL_S_IN - 0.04, Y_PA1_WALL_N_IN + 0.04, Z_PA1_FLOOR, Z_PA1_CEIL, [], m_wall, "PA1", "alfa", m_bb, 1)
    _add_wall_with_openings(col_pa, root, "Alfa_Muro_Norte", "Y", Y_PA1_WALL_N_IN + 0.03, 0.06, X_ALFA_W - 0.04, X_ALFA_E + 0.02, Z_PA1_FLOOR, Z_PA1_CEIL, [], m_wall, "PA1", "alfa", m_bb, -1)
    s_ops = [
        {"s0": -20.10, "s1": -18.05, "z0": Z_PA1_WIN_BOT, "z1": Z_PA1_WIN_TOP, "tag": "Win1"},
        {"s0": -17.55, "s1": -15.50, "z0": Z_PA1_WIN_BOT, "z1": Z_PA1_WIN_TOP, "tag": "Win2"},
    ]
    _add_wall_with_openings(col_pa, root, "Alfa_Muro_Sur", "Y", Y_PA1_WALL_S_IN + 0.02, 0.04, X_ALFA_W - 0.04, X_ALFA_E + 0.02, Z_PA1_FLOOR, Z_PA1_CEIL, s_ops, m_wall, "PA1", "alfa", m_bb, 1)
    _add_window_reveal_y(col_pa, root, "Alfa_Win1_Derrame", -20.10, -18.05, -2.35, Y_PA1_WALL_S_IN + 0.04, Z_PA1_WIN_BOT, Z_PA1_WIN_TOP, m_wall, "PA1", "alfa", deep_sill_in=0.08)
    _add_window_reveal_y(col_pa, root, "Alfa_Win2_Derrame", -17.55, -15.50, -2.35, Y_PA1_WALL_S_IN + 0.04, Z_PA1_WIN_BOT, Z_PA1_WIN_TOP, m_wall, "PA1", "alfa", deep_sill_in=0.08)

    # Cortinas textiles azul rey onduladas 3D (ajustadas dentro del vano sin penetrar derrames)
    _add_draped_curtain(col_pa, root, "PA1_Alfa_Cortina_Sur_1", -20.09, -18.06, -2.23, Z_PA1_WIN_BOT + 0.01, Z_PA1_WIN_TOP - 0.01, "PA1", "alfa")
    _add_draped_curtain(col_pa, root, "PA1_Alfa_Cortina_Sur_2", -17.54, -15.51, -2.23, Z_PA1_WIN_BOT + 0.01, Z_PA1_WIN_TOP - 0.01, "PA1", "alfa")

    # Split A/C sobre pilar central (-17.80), ~20 cm bajo techo + ducto
    ac = bpy.data.objects.get("PA1_Alfa_SplitAC_1")
    if ac:
        _set_local_transform(ac, root, (-17.80, -2.18, 6.79), 0.0)
    _add_box(col_pa, root, "PA1_Alfa_SplitAC_Duct", (-17.44, -17.40, -2.18, -2.14, 6.76, Z_PA1_CEIL), m_pvc, 0.5, "PA1", "alfa", "fixture", "PA1_Alfa_SplitAC_1")

    # Frente docente en muro Oeste (pizarra, borrador, TV, atril, papelera)
    _add_box(col_pa, root, "PA1_Alfa_Pizarra_Tablero", (X_ALFA_W, X_ALFA_W + 0.02, -0.82, 1.04, 5.52, 6.62), m_wb, 1.0, "PA1", "alfa", "fixture", "PA1_Alfa_Pizarra")
    _add_box(col_pa, root, "PA1_Alfa_Pizarra_FB", (X_ALFA_W, X_ALFA_W + 0.026, -0.85, 1.07, 5.49, 5.52), m_alu, 0.5, "PA1", "alfa", "fixture", "PA1_Alfa_Pizarra")
    _add_box(col_pa, root, "PA1_Alfa_Pizarra_FT", (X_ALFA_W, X_ALFA_W + 0.026, -0.85, 1.07, 6.62, 6.65), m_alu, 0.5, "PA1", "alfa", "fixture", "PA1_Alfa_Pizarra")
    _add_box(col_pa, root, "PA1_Alfa_Pizarra_FL", (X_ALFA_W, X_ALFA_W + 0.026, -0.85, -0.82, 5.52, 6.62), m_alu, 0.5, "PA1", "alfa", "fixture", "PA1_Alfa_Pizarra")
    _add_box(col_pa, root, "PA1_Alfa_Pizarra_FR", (X_ALFA_W, X_ALFA_W + 0.026, 1.04, 1.07, 5.52, 6.62), m_alu, 0.5, "PA1", "alfa", "fixture", "PA1_Alfa_Pizarra")
    _add_box(col_pa, root, "PA1_Alfa_Pizarra_Bandeja", (X_ALFA_W + 0.026, X_ALFA_W + 0.075, -0.15, 0.35, 5.50, 5.52), m_alu, 0.5, "PA1", "alfa", "fixture", "PA1_Alfa_Pizarra")
    _add_box(col_pa, root, "PA1_Alfa_Pizarra_Borrador", (X_ALFA_W + 0.032, X_ALFA_W + 0.068, 0.02, 0.14, 5.52, 5.552), m_metal, 0.5, "PA1", "alfa", "fixture", "PA1_Alfa_Pizarra")

    tv = bpy.data.objects.get("PA1_Alfa_TV_Pantalla")
    if tv:
        _set_local_transform(tv, root, (X_ALFA_W + 0.015, 1.84, 6.36), -0.5 * math.pi)
    pb = bpy.data.objects.get("PA1_Alfa_Papelera")
    if pb:
        _set_local_transform(pb, root, (-20.52, 2.30, Z_PA1_FLOOR), 0.0)

    # 16 pupitres ordenados en 4 filas uniformes (4x4, pasillos de 0.60 m entre filas)
    desk_slots = [
        # (x, y) — mirando -X (rot_z = +pi/2)
        (dx, dy)
        for dx in (-19.45, -18.50, -17.55, -16.60)
        for dy in (-1.62, -0.42, 0.78, 1.98)
    ]
    for i, (dx, dy) in enumerate(desk_slots, start=1):
        do = bpy.data.objects.get(f"PA1_Alfa_Pupitre_{i:02d}")
        if do:
            _set_local_transform(do, root, (dx, dy, Z_PA1_FLOOR), 0.5 * math.pi)
    d17 = bpy.data.objects.get("PA1_Alfa_Pupitre_17")
    if d17 is not None:
        bpy.data.objects.remove(d17, do_unlink=True)

    return {"purged": purged, "clear_m": [round(X_ALFA_E - X_ALFA_W, 2), round(Y_PA1_WALL_N_IN - Y_PA1_WALL_S_IN, 2), round(Z_PA1_CEIL - Z_PA1_FLOOR, 2)], "desks": 16}


def _rebuild_pasab(col_pa: bpy.types.Collection, root: bpy.types.Object) -> dict[str, Any]:
    m_wall = _mat("Pared_Pintura_Blanca_Cepillada.001")
    m_bb = _mat("M1_PA_Baseboard_Black")
    m_floor = _mat("PA_Piso_Ceramica_Aula_BK")
    m_tile = _mat("PA_Techo_Modular_Acustico_BK")
    m_grid = _mat("M1_PA_Ceiling_Grid_White")
    m_alu = _mat("PA_Marco_Aluminio_Plata")
    m_crema = _mat("M1_PA_Tabique_Crema")
    m_vid = _mat("Puerta_BK_Vidrio_Claro")
    m_pta_crema = _mat("M1_PA_Puerta_Crema")
    m_pta_marmol = _mat("Int_Puerta_Marmol_PA")

    purged = _purge_room_arch(
        "pasillo_ab",
        keep_prefixes=("PA1_PasAB_Dispensador_",),
        keep_exact={"PasAB_Puerta_Alfa_Hoja", "PasAB_Puerta_Alfa_Cartel", "PasAB_Puerta_Alfa_Manija_A", "PasAB_Puerta_Alfa_Manija_B",
                    "PasAB_Puerta_Bravo_Hoja", "PasAB_Puerta_Bravo_Cartel", "PasAB_Puerta_Bravo_Manija_A", "PasAB_Puerta_Bravo_Manija_B",
                    "PasAB_Puerta_AccesoAB_Hoja", "PasAB_Puerta_AccesoAB_Cartel", "PasAB_Puerta_AccesoAB_Manija_A", "PasAB_Puerta_AccesoAB_Manija_B"},
        delete_prefixes=(
            "PasAB_Piso", "Techo_PasAB_", "Panel_L_PasAB_", "PasAB_Muro_", "PasAB_Win3_",
            "PasAB_Tabique_", "PasAB_AccesoAB_Tapajunta_", "PA1_PasAB_Cortina_", "PA1_PasAB_WinSur_",
            "PasAB_Puerta_Alfa_Marco", "PasAB_Puerta_Bravo_Marco", "PasAB_Puerta_AccesoAB_Marco",
            "PasAB_Puerta_Alfa_Pomo", "PasAB_Puerta_Bravo_Pomo",
            "PA1_PasAB_Pizarra_Tripode", "PA1_PasAB_TripLeg_", "PA1_PasAB_Vent_", "PA1_PasAB_Cartelera_IUAC",
        ),
    )

    _add_box(col_pa, root, "PasAB_Piso", (X_PASAB_PART_W - 0.04, X_PASAB_PART_E + 0.04, Y_PA1_WALL_S_IN - 0.04, Y_PA1_WALL_N_IN + 0.04, 4.440, Z_PA1_FLOOR), m_floor, 0.45, "PA1", "pasillo_ab", "floor")
    _add_modular_ceiling(col_pa, root, "Techo_PasAB", X_PASAB_W, X_PASAB_E, Y_PA1_WALL_S_IN - 0.02, Y_PA1_WALL_N_IN + 0.02, Z_PA1_CEIL, m_tile, m_grid, "PA1", "pasillo_ab", tile_x=0.60, tile_y=1.20)
    for idx, ly in enumerate((-0.70, 1.05), start=1):
        _add_ceiling_light(col_pa, root, f"Panel_L_PasAB_{idx}", (-14.02, ly, Z_PA1_CEIL), "linear", 0.14, 1.20, 80.0, "PA1", "pasillo_ab")

    # Muro Norte con acceso en X[-14.50, -13.50]
    _add_wall_with_openings(
        col_pa, root, "PasAB_Muro_Norte", "Y", Y_PA1_WALL_N_IN + 0.03, 0.06,
        X_PASAB_PART_W - 0.04, X_PASAB_PART_E + 0.04, Z_PA1_FLOOR, Z_PA1_CEIL,
        [{"s0": -14.50, "s1": -13.50, "z0": Z_PA1_FLOOR, "z1": 6.55, "tag": "AccesoAB", "skip_baseboard": True}],
        m_wall, "PA1", "pasillo_ab", m_bb, -1,
    )
    _add_box(col_pa, root, "PasAB_AccesoAB_Tapajunta_O", (-14.53, -14.50, 2.54, 2.61, Z_PA1_FLOOR, 6.55), m_wall, 0.5, "PA1", "pasillo_ab", "door")
    _add_box(col_pa, root, "PasAB_AccesoAB_Tapajunta_E", (-13.50, -13.47, 2.54, 2.61, Z_PA1_FLOOR, 6.55), m_wall, 0.5, "PA1", "pasillo_ab", "door")
    _add_box(col_pa, root, "PasAB_AccesoAB_Tapajunta_T", (-14.50, -13.50, 2.54, 2.61, 6.53, 6.55), m_wall, 0.5, "PA1", "pasillo_ab", "door")

    # Muro Sur con Win3 [-15.00, -13.05]
    _add_wall_with_openings(
        col_pa, root, "PasAB_Muro_Sur", "Y", Y_PA1_WALL_S_IN + 0.02, 0.04,
        X_PASAB_PART_W - 0.04, X_PASAB_PART_E + 0.04, Z_PA1_FLOOR, Z_PA1_CEIL,
        [{"s0": -15.00, "s1": -13.05, "z0": Z_PA1_WIN_BOT, "z1": Z_PA1_WIN_TOP, "tag": "Win3"}],
        m_wall, "PA1", "pasillo_ab", m_bb, 1,
    )
    _add_window_reveal_y(col_pa, root, "PasAB_Win3_Derrame", -15.00, -13.05, -2.35, Y_PA1_WALL_S_IN + 0.04, Z_PA1_WIN_BOT, Z_PA1_WIN_TOP, m_wall, "PA1", "pasillo_ab", deep_sill_in=0.06)
    _add_draped_curtain(col_pa, root, "PA1_PasAB_Cortina_Sur", -14.99, -13.06, -2.23, Z_PA1_WIN_BOT + 0.01, Z_PA1_WIN_TOP - 0.01, "PA1", "pasillo_ab")

    # Tabique Oeste (Alfa) con puerta 2 losas (0.90 m) al ras del muro blanco Norte Y[1.62, 2.52] (06_aula_alfa_1.jpeg)
    xo = X_PASAB_PART_W
    _add_box(col_pa, root, "PasAB_Tabique_O_PanelInf_S", (xo - 0.03, xo + 0.03, Y_PA1_WALL_S_IN, 1.58, Z_PA1_FLOOR, 5.44), m_crema, 1.0, "PA1", "pasillo_ab", "lining_wall")
    _add_box(col_pa, root, "PasAB_Tabique_O_PanelSup", (xo - 0.03, xo + 0.03, Y_PA1_WALL_S_IN, Y_PA1_WALL_N_IN, 6.56, Z_PA1_CEIL), m_crema, 1.0, "PA1", "pasillo_ab", "lining_wall")
    _add_box(col_pa, root, "PasAB_Tabique_O_RailHdr", (xo - 0.04, xo + 0.04, Y_PA1_WALL_S_IN, Y_PA1_WALL_N_IN, 6.53, 6.56), m_alu, 0.5, "PA1", "pasillo_ab", "lining_wall")
    _add_box(col_pa, root, "PasAB_Tabique_O_RailTop", (xo - 0.04, xo + 0.04, Y_PA1_WALL_S_IN, Y_PA1_WALL_N_IN, Z_PA1_CEIL - 0.03, Z_PA1_CEIL), m_alu, 0.5, "PA1", "pasillo_ab", "lining_wall")
    _add_box(col_pa, root, "PasAB_Tabique_O_RailSil", (xo - 0.04, xo + 0.04, Y_PA1_WALL_S_IN, 1.58, 5.44, 5.48), m_alu, 0.5, "PA1", "pasillo_ab", "lining_wall")
    for idx_p, py in enumerate((-2.20, -0.93, 0.34, 1.58, 2.54), start=1):
        _add_box(col_pa, root, f"PasAB_Tabique_O_Post_P{idx_p}", (xo - 0.04, xo + 0.04, py - 0.02, py + 0.02, Z_PA1_FLOOR, Z_PA1_CEIL), m_alu, 0.5, "PA1", "pasillo_ab", "lining_wall")
    for idx_v, (vy0, vy1) in enumerate(((-2.18, -0.95), (-0.91, 0.32), (0.36, 1.56)), start=1):
        _add_box(col_pa, root, f"PasAB_Tabique_O_Vidrio_{idx_v}", (xo - 0.008, xo + 0.008, vy0, vy1, 5.48, 6.53), m_vid, 1.0, "PA1", "pasillo_ab", "glass")
    _add_box(col_pa, root, "PasAB_Tabique_O_Rod_Alfa_S", (xo - 0.048, xo - 0.03, Y_PA1_WALL_S_IN, 1.58, Z_PA1_FLOOR, Z_PA1_FLOOR + 0.10), m_bb, 0.5, "PA1", "pasillo_ab", "baseboard")
    _add_box(col_pa, root, "PasAB_Tabique_O_Rod_PasAB_S", (xo + 0.03, xo + 0.048, Y_PA1_WALL_S_IN, 1.58, Z_PA1_FLOOR, Z_PA1_FLOOR + 0.10), m_bb, 0.5, "PA1", "pasillo_ab", "baseboard")
    _add_box(col_pa, root, "PasAB_Puerta_Alfa_MarcoA", (xo - 0.055, xo + 0.055, 1.58, 1.62, Z_PA1_FLOOR, 6.53), m_alu, 0.5, "PA1", "pasillo_ab", "door")
    _add_box(col_pa, root, "PasAB_Puerta_Alfa_MarcoB", (xo - 0.055, xo + 0.055, 2.52, 2.56, Z_PA1_FLOOR, 6.53), m_alu, 0.5, "PA1", "pasillo_ab", "door")
    _add_box(col_pa, root, "PasAB_Puerta_Alfa_MarcoT", (xo - 0.055, xo + 0.055, 1.58, 2.56, 6.49, 6.53), m_alu, 0.5, "PA1", "pasillo_ab", "door")

    # Tabique Este (Bravo) con puerta 2 losas (0.90 m) en Y[-1.04, -0.14] (fiel a 09_pasillo_alfa_bravo.jpeg)
    xe = X_PASAB_PART_E
    _add_box(col_pa, root, "PasAB_Tabique_E_PanelInf_S", (xe - 0.03, xe + 0.03, Y_PA1_WALL_S_IN, -1.08, Z_PA1_FLOOR, 5.44), m_crema, 1.0, "PA1", "pasillo_ab", "lining_wall")
    _add_box(col_pa, root, "PasAB_Tabique_E_PanelInf_N", (xe - 0.03, xe + 0.03, -0.10, Y_PA1_WALL_N_IN, Z_PA1_FLOOR, 5.44), m_crema, 1.0, "PA1", "pasillo_ab", "lining_wall")
    _add_box(col_pa, root, "PasAB_Tabique_E_PanelSup", (xe - 0.03, xe + 0.03, Y_PA1_WALL_S_IN, Y_PA1_WALL_N_IN, 6.56, Z_PA1_CEIL), m_crema, 1.0, "PA1", "pasillo_ab", "lining_wall")
    _add_box(col_pa, root, "PasAB_Tabique_E_RailHdr", (xe - 0.04, xe + 0.04, Y_PA1_WALL_S_IN, Y_PA1_WALL_N_IN, 6.53, 6.56), m_alu, 0.5, "PA1", "pasillo_ab", "lining_wall")
    _add_box(col_pa, root, "PasAB_Tabique_E_RailTop", (xe - 0.04, xe + 0.04, Y_PA1_WALL_S_IN, Y_PA1_WALL_N_IN, Z_PA1_CEIL - 0.03, Z_PA1_CEIL), m_alu, 0.5, "PA1", "pasillo_ab", "lining_wall")
    _add_box(col_pa, root, "PasAB_Tabique_E_RailSilS", (xe - 0.04, xe + 0.04, Y_PA1_WALL_S_IN, -1.08, 5.44, 5.48), m_alu, 0.5, "PA1", "pasillo_ab", "lining_wall")
    _add_box(col_pa, root, "PasAB_Tabique_E_RailSilN", (xe - 0.04, xe + 0.04, -0.10, Y_PA1_WALL_N_IN, 5.44, 5.48), m_alu, 0.5, "PA1", "pasillo_ab", "lining_wall")
    for idx_p, py in enumerate((-2.20, -1.08, -0.10, 1.23, 2.54), start=1):
        _add_box(col_pa, root, f"PasAB_Tabique_E_Post_P{idx_p}", (xe - 0.04, xe + 0.04, py - 0.02, py + 0.02, Z_PA1_FLOOR, Z_PA1_CEIL), m_alu, 0.5, "PA1", "pasillo_ab", "lining_wall")
    for idx_v, (vy0, vy1) in enumerate(((-2.18, -1.10), (-0.08, 1.21), (1.25, 2.52)), start=1):
        _add_box(col_pa, root, f"PasAB_Tabique_E_Vidrio_{idx_v}", (xe - 0.008, xe + 0.008, vy0, vy1, 5.48, 6.53), m_vid, 1.0, "PA1", "pasillo_ab", "glass")
    _add_box(col_pa, root, "PasAB_Tabique_E_Rod_Bravo_S", (xe + 0.03, xe + 0.048, Y_PA1_WALL_S_IN, -1.08, Z_PA1_FLOOR, Z_PA1_FLOOR + 0.10), m_bb, 0.5, "PA1", "pasillo_ab", "baseboard")
    _add_box(col_pa, root, "PasAB_Tabique_E_Rod_Bravo_N", (xe + 0.03, xe + 0.048, -0.10, Y_PA1_WALL_N_IN, Z_PA1_FLOOR, Z_PA1_FLOOR + 0.10), m_bb, 0.5, "PA1", "pasillo_ab", "baseboard")
    _add_box(col_pa, root, "PasAB_Tabique_E_Rod_PasAB_S", (xe - 0.048, xe - 0.03, Y_PA1_WALL_S_IN, -1.08, Z_PA1_FLOOR, Z_PA1_FLOOR + 0.10), m_bb, 0.5, "PA1", "pasillo_ab", "baseboard")
    _add_box(col_pa, root, "PasAB_Tabique_E_Rod_PasAB_N", (xe - 0.048, xe - 0.03, -0.10, Y_PA1_WALL_N_IN, Z_PA1_FLOOR, Z_PA1_FLOOR + 0.10), m_bb, 0.5, "PA1", "pasillo_ab", "baseboard")
    _add_box(col_pa, root, "PasAB_Puerta_Bravo_MarcoA", (xe - 0.055, xe + 0.055, -1.08, -1.04, Z_PA1_FLOOR, 6.53), m_alu, 0.5, "PA1", "pasillo_ab", "door")
    _add_box(col_pa, root, "PasAB_Puerta_Bravo_MarcoB", (xe - 0.055, xe + 0.055, -0.14, -0.10, Z_PA1_FLOOR, 6.53), m_alu, 0.5, "PA1", "pasillo_ab", "door")
    _add_box(col_pa, root, "PasAB_Puerta_Bravo_MarcoT", (xe - 0.055, xe + 0.055, -1.08, -0.10, 6.49, 6.53), m_alu, 0.5, "PA1", "pasillo_ab", "door")

    # Marco puerta Norte AccesoAB
    _add_box(col_pa, root, "PasAB_Puerta_AccesoAB_MarcoA", (-14.47, -14.43, 2.52, 2.63, Z_PA1_FLOOR, 6.53), m_alu, 0.5, "PA1", "pasillo_ab", "door")
    _add_box(col_pa, root, "PasAB_Puerta_AccesoAB_MarcoB", (-13.57, -13.53, 2.52, 2.63, Z_PA1_FLOOR, 6.53), m_alu, 0.5, "PA1", "pasillo_ab", "door")
    _add_box(col_pa, root, "PasAB_Puerta_AccesoAB_MarcoT", (-14.47, -13.53, 2.52, 2.63, 6.49, 6.53), m_alu, 0.5, "PA1", "pasillo_ab", "door")

    # Material bronce oscuro para perillas redondas (fiel a 06_aula_alfa_1.jpeg)
    m_knob = bpy.data.materials.get("PA_Bronce_Perilla")
    if m_knob is None:
        m_knob = bpy.data.materials.new("PA_Bronce_Perilla")
        m_knob.use_nodes = True
        bsdf_k = next((n for n in m_knob.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf_k:
            bsdf_k.inputs["Base Color"].default_value = (0.26, 0.19, 0.10, 1.0)
            bsdf_k.inputs["Metallic"].default_value = 0.85
            bsdf_k.inputs["Roughness"].default_value = 0.35

    # Reconstruir hojas Alfa y Bravo cerradas al ras (0°), 0.90 m x 2.028 m + carteles centrados + perillas redondas
    _add_box(col_pa, root, "PasAB_Puerta_Alfa_Hoja", (xo - 0.021, xo + 0.021, 1.62, 2.52, 4.467, 6.495), m_pta_crema, 1.0, "PA1", "pasillo_ab", "door")
    c_alfa = bpy.data.objects.get("PasAB_Puerta_Alfa_Cartel")
    if c_alfa and c_alfa.type == "MESH":
        _set_local_transform(c_alfa, root, (xo, 2.52, 4.467), 0.0)
        ys_ca = [v.co.y for v in c_alfa.data.vertices]
        dy_ca = -0.45 - 0.5 * (min(ys_ca) + max(ys_ca))
        if abs(dy_ca) > 0.005:
            for v in c_alfa.data.vertices:
                v.co.y += dy_ca
            c_alfa.data.update()
    _add_cyl(col_pa, root, "PasAB_Puerta_Alfa_Pomo_Eje", (xo - 0.072, 1.71, 5.42), (xo + 0.072, 1.71, 5.42), 0.011, m_knob, 12, "PA1", "pasillo_ab", "door")
    _add_cyl(col_pa, root, "PasAB_Puerta_Alfa_Pomo_RoseE", (xo + 0.021, 1.71, 5.42), (xo + 0.032, 1.71, 5.42), 0.032, m_knob, 16, "PA1", "pasillo_ab", "door")
    _add_cyl(col_pa, root, "PasAB_Puerta_Alfa_Pomo_RoseO", (xo - 0.032, 1.71, 5.42), (xo - 0.021, 1.71, 5.42), 0.032, m_knob, 16, "PA1", "pasillo_ab", "door")
    _add_cyl(col_pa, root, "PasAB_Puerta_Alfa_Pomo_HeadE", (xo + 0.055, 1.71, 5.42), (xo + 0.080, 1.71, 5.42), 0.027, m_knob, 16, "PA1", "pasillo_ab", "door")
    _add_cyl(col_pa, root, "PasAB_Puerta_Alfa_Pomo_HeadO", (xo - 0.080, 1.71, 5.42), (xo - 0.055, 1.71, 5.42), 0.027, m_knob, 16, "PA1", "pasillo_ab", "door")

    _add_box(col_pa, root, "PasAB_Puerta_Bravo_Hoja", (xe - 0.021, xe + 0.021, -1.04, -0.14, 4.467, 6.495), m_pta_crema, 1.0, "PA1", "pasillo_ab", "door")
    c_bravo = bpy.data.objects.get("PasAB_Puerta_Bravo_Cartel")
    if c_bravo and c_bravo.type == "MESH":
        _set_local_transform(c_bravo, root, (xe, -1.04, 4.467), 0.0)
        ys_cb = [v.co.y for v in c_bravo.data.vertices]
        dy_cb = 0.45 - 0.5 * (min(ys_cb) + max(ys_cb))
        if abs(dy_cb) > 0.005:
            for v in c_bravo.data.vertices:
                v.co.y += dy_cb
            c_bravo.data.update()
    _add_cyl(col_pa, root, "PasAB_Puerta_Bravo_Pomo_Eje", (xe - 0.072, -0.23, 5.42), (xe + 0.072, -0.23, 5.42), 0.011, m_knob, 12, "PA1", "pasillo_ab", "door")
    _add_cyl(col_pa, root, "PasAB_Puerta_Bravo_Pomo_RoseE", (xe + 0.021, -0.23, 5.42), (xe + 0.032, -0.23, 5.42), 0.032, m_knob, 16, "PA1", "pasillo_ab", "door")
    _add_cyl(col_pa, root, "PasAB_Puerta_Bravo_Pomo_RoseO", (xe - 0.032, -0.23, 5.42), (xe - 0.021, -0.23, 5.42), 0.032, m_knob, 16, "PA1", "pasillo_ab", "door")
    _add_cyl(col_pa, root, "PasAB_Puerta_Bravo_Pomo_HeadE", (xe + 0.055, -0.23, 5.42), (xe + 0.080, -0.23, 5.42), 0.027, m_knob, 16, "PA1", "pasillo_ab", "door")
    _add_cyl(col_pa, root, "PasAB_Puerta_Bravo_Pomo_HeadO", (xe - 0.080, -0.23, 5.42), (xe - 0.055, -0.23, 5.42), 0.027, m_knob, 16, "PA1", "pasillo_ab", "door")

    # Reposicionar puerta Norte AccesoAB idempotentemente
    Ri = root.matrix_world.inverted()
    hoja_acc = bpy.data.objects.get("PasAB_Puerta_AccesoAB_Hoja")
    if hoja_acc:
        cur = Ri @ hoja_acc.matrix_world.translation
        dx, dy = -14.44 - cur.x, 2.58 - cur.y
        if abs(dx) > 0.005 or abs(dy) > 0.005:
            for suf in ("Hoja", "Cartel", "Manija_A", "Manija_B"):
                _translate_obj_local(bpy.data.objects.get(f"PasAB_Puerta_AccesoAB_{suf}"), root, dx=dx, dy=dy)

    # Dispensadores al lado Oeste (Alfa); cartelera, ventilador y pizarra trípode eliminados a petición del usuario
    for nm, loc in (
        ("PA1_PasAB_Dispensador_1", (-14.28, -1.90, Z_PA1_FLOOR)),
        ("PA1_PasAB_Dispensador_2", (-14.72, -1.90, Z_PA1_FLOOR)),
    ):
        o = bpy.data.objects.get(nm)
        if o:
            _set_local_transform(o, root, loc, 0.0)

    return {"purged": purged, "clear_m": [round(X_PASAB_E - X_PASAB_W, 2), round(Y_PA1_WALL_N_IN - Y_PA1_WALL_S_IN, 2), round(Z_PA1_CEIL - Z_PA1_FLOOR, 2)]}


def _rebuild_bravo(col_pa: bpy.types.Collection, root: bpy.types.Object) -> dict[str, Any]:
    m_wall = _mat("Pared_Pintura_Blanca_Cepillada.001")
    m_bb = _mat("M1_PA_Baseboard_Black")
    m_floor = _mat("PA_Piso_Ceramica_Aula_BK")
    m_tile = _mat("PA_Techo_Modular_Acustico_BK")
    m_grid = _mat("M1_PA_Ceiling_Grid_White")
    m_wood_b = _mat("PA_Madera_Cubiculo_Coord")
    m_wb = _mat("PA_Pizarra_Acrilica_Blanca")
    m_canal = _mat("M1_PA_Bravo_CanalPiso_Grey")

    purged = _purge_room_arch(
        "bravo",
        keep_prefixes=("Bravo_Pupitre_", "Bravo_SplitAC", "Bravo_Papelera_NO", "Bravo_Caja_Elec_N", "Bravo_Soporte_TV_"),
        keep_exact={"Bravo_SplitAC", "Bravo_Papelera_NO", "Bravo_Caja_Elec_N"},
        delete_prefixes=(
            "Bravo_Piso", "Bravo_Canal_Piso_", "Techo_Bravo_", "Panel_L_Bravo_",
            "Bravo_Muro_", "Bravo_Derrame_", "Bravo_Cortina_", "Bravo_Pizarra_",
            "Bravo_Pupitre_17", "Bravo_Pupitre_18",
        ),
    )

    _add_box(col_pa, root, "Bravo_Piso", (X_BRAVO_W - 0.04, X_BRAVO_E + 0.02, Y_PA1_WALL_S_IN - 0.04, Y_PA1_WALL_N_IN + 0.04, 4.440, Z_PA1_FLOOR), m_floor, 0.45, "PA1", "bravo", "floor")
    _add_box(col_pa, root, "Bravo_Canal_Piso_1", (-10.85, -10.79, 0.15, 2.38, 4.461, 4.465), m_canal, 0.5, "PA1", "bravo", "floor")
    _add_box(col_pa, root, "Bravo_Canal_Piso_2", (-9.95, -9.89, -2.08, 0.45, 4.461, 4.465), m_canal, 0.5, "PA1", "bravo", "floor")

    # Techo modular orientado como en foto real 08_aula_bravo_1.jpg (1.20 X x 0.60 Y!)
    _add_modular_ceiling(col_pa, root, "Techo_Bravo", X_BRAVO_W, X_BRAVO_E + 0.02, Y_PA1_WALL_S_IN - 0.02, Y_PA1_WALL_N_IN + 0.02, Z_PA1_CEIL, m_tile, m_grid, "PA1", "bravo", tile_x=1.20, tile_y=0.60)
    for idx, lx in enumerate((-10.80, -8.20), start=1):
        _add_ceiling_light(col_pa, root, f"Panel_L_Bravo_{idx}", (lx, 0.17, Z_PA1_CEIL), "linear", 0.14, 1.20, 95.0, "PA1", "bravo")

    _add_wall_with_openings(col_pa, root, "Bravo_Muro_Norte", "Y", Y_PA1_WALL_N_IN + 0.03, 0.06, X_BRAVO_W, X_BRAVO_E + 0.02, Z_PA1_FLOOR, Z_PA1_CEIL, [], m_wall, "PA1", "bravo", m_bb, -1)
    _add_wall_with_openings(col_pa, root, "Bravo_Muro_Este", "X", X_BRAVO_E + 0.04, 0.08, Y_PA1_WALL_S_IN - 0.04, Y_PA1_WALL_N_IN + 0.04, Z_PA1_FLOOR, Z_PA1_CEIL, [], m_wall, "PA1", "bravo", m_bb, -1)
    s_ops = [
        {"s0": -12.60, "s1": -10.35, "z0": Z_PA1_WIN_BOT, "z1": Z_PA1_WIN_TOP, "tag": "Win4"},
        {"s0": -9.85, "s1": -7.60, "z0": Z_PA1_WIN_BOT, "z1": Z_PA1_WIN_TOP, "tag": "Win5"},
    ]
    _add_wall_with_openings(col_pa, root, "Bravo_Muro_Sur", "Y", Y_PA1_WALL_S_IN + 0.02, 0.04, X_BRAVO_W, X_BRAVO_E + 0.02, Z_PA1_FLOOR, Z_PA1_CEIL, s_ops, m_wall, "PA1", "bravo", m_bb, 1)
    _add_window_reveal_y(col_pa, root, "Bravo_Derrame_Win4", -12.60, -10.35, -2.35, Y_PA1_WALL_S_IN + 0.04, Z_PA1_WIN_BOT, Z_PA1_WIN_TOP, m_wall, "PA1", "bravo", deep_sill_in=0.08)
    _add_window_reveal_y(col_pa, root, "Bravo_Derrame_Win5", -9.85, -7.60, -2.35, Y_PA1_WALL_S_IN + 0.04, Z_PA1_WIN_BOT, Z_PA1_WIN_TOP, m_wall, "PA1", "bravo", deep_sill_in=0.08)

    _add_draped_curtain(col_pa, root, "Bravo_Cortina_Sur_Win4", -12.59, -10.36, -2.23, Z_PA1_WIN_BOT + 0.01, Z_PA1_WIN_TOP - 0.01, "PA1", "bravo")
    _add_draped_curtain(col_pa, root, "Bravo_Cortina_Sur_Win5", -9.84, -7.61, -2.23, Z_PA1_WIN_BOT + 0.01, Z_PA1_WIN_TOP - 0.01, "PA1", "bravo")

    ac = bpy.data.objects.get("Bravo_SplitAC")
    if ac:
        _set_local_transform(ac, root, (-10.10, -2.18, 6.79), 0.0)
    pb = bpy.data.objects.get("Bravo_Papelera_NO")
    if pb:
        _set_local_transform(pb, root, (-12.55, 2.28, Z_PA1_FLOOR), 0.0)
    caja_b = bpy.data.objects.get("Bravo_Caja_Elec_N")
    if caja_b and max((root.matrix_world.inverted() @ (caja_b.matrix_world @ v.co)).y for v in caja_b.data.vertices) < 2.35:
        _translate_obj_local(caja_b, root, dx=-0.50, dy=0.46)
    sop_b = bpy.data.objects.get("Bravo_Soporte_TV_Base")
    if sop_b and max((root.matrix_world.inverted() @ (sop_b.matrix_world @ v.co)).y for v in sop_b.data.vertices) < 2.35:
        for snm in ("Bravo_Soporte_TV_Base", "Bravo_Soporte_TV_Brazo", "Bravo_Soporte_TV_Placa"):
            _translate_obj_local(bpy.data.objects.get(snm), root, dx=-0.30, dy=0.46)

    # Pizarra centrada en muro Este
    _add_box(col_pa, root, "Bravo_Pizarra_Tablero", (X_BRAVO_E - 0.02, X_BRAVO_E, -0.95, 1.35, 5.52, 6.64), m_wb, 1.0, "PA1", "bravo", "fixture", "Bravo_Pizarra")
    _add_box(col_pa, root, "Bravo_Pizarra_FB", (X_BRAVO_E - 0.025, X_BRAVO_E, -0.98, 1.38, 5.49, 5.52), m_wood_b, 0.5, "PA1", "bravo", "fixture", "Bravo_Pizarra")
    _add_box(col_pa, root, "Bravo_Pizarra_FT", (X_BRAVO_E - 0.025, X_BRAVO_E, -0.98, 1.38, 6.64, 6.67), m_wood_b, 0.5, "PA1", "bravo", "fixture", "Bravo_Pizarra")
    _add_box(col_pa, root, "Bravo_Pizarra_FL", (X_BRAVO_E - 0.025, X_BRAVO_E, -0.98, -0.95, 5.52, 6.64), m_wood_b, 0.5, "PA1", "bravo", "fixture", "Bravo_Pizarra")
    _add_box(col_pa, root, "Bravo_Pizarra_FR", (X_BRAVO_E - 0.025, X_BRAVO_E, 1.35, 1.38, 5.52, 6.64), m_wood_b, 0.5, "PA1", "bravo", "fixture", "Bravo_Pizarra")
    _add_box(col_pa, root, "Bravo_Pizarra_Bandeja", (X_BRAVO_E - 0.075, X_BRAVO_E - 0.025, -0.05, 0.45, 5.50, 5.52), m_wood_b, 0.5, "PA1", "bravo", "fixture", "Bravo_Pizarra")

    # 16 pupitres ordenados en 4 filas uniformes (4x4, pasillos de 0.60 m, espejo de Alfa)
    desk_slots = [
        # (x, y) — mirando +X (rot_z = -pi/2)
        (dx, dy)
        for dx in (-10.90, -9.90, -8.90, -7.90)
        for dy in (-1.62, -0.42, 0.78, 1.98)
    ]
    for i, (dx, dy) in enumerate(desk_slots, start=1):
        do = bpy.data.objects.get(f"Bravo_Pupitre_{i:02d}")
        if do:
            _set_local_transform(do, root, (dx, dy, Z_PA1_FLOOR), -0.5 * math.pi)
    for extra_nm in ("Bravo_Pupitre_17", "Bravo_Pupitre_18"):
        ex = bpy.data.objects.get(extra_nm)
        if ex is not None:
            bpy.data.objects.remove(ex, do_unlink=True)

    return {"purged": purged, "clear_m": [round(X_BRAVO_E - X_BRAVO_W, 2), round(Y_PA1_WALL_N_IN - Y_PA1_WALL_S_IN, 2), round(Z_PA1_CEIL - Z_PA1_FLOOR, 2)], "desks": 16}


def _rebuild_pa2_jef_bano(col_pa: bpy.types.Collection, root: bpy.types.Object) -> dict[str, Any]:
    m_wall = _mat("Pared_Pintura_Blanca_Cepillada.001")
    m_bb = _mat("M1_PA_Baseboard_Black")
    m_floor = _mat("PA_Piso_Ceramica_Aula_BK")
    m_floor_bano = _mat("PA_Piso_Bano_Beige_BK")
    m_strip = _mat("PA_Baldosa_Beige_Jef")
    m_tile = _mat("PA_Techo_Modular_Acustico_BK")
    m_grid = _mat("M1_PA_Ceiling_Grid_White")
    m_bano_wall = _mat("M1_PA_Wall_Bano_Tile_Z706")
    m_bano_ceil = _mat("RecP_Techo_Blanco_Mate.001")
    m_marmol = _mat("PA_Marmol_Bano_Este_BK")

    # ---- JEFATURA (Oficina de la Directora): X[-26.36,-23.85] (2.51m), Y[-0.14, 2.56] (2.70m), Z[4.462, 7.062] (2.60m) ----
    _purge_room_arch(
        "jefatura",
        keep_prefixes=("PA2_Jef_",),
        keep_exact=set(),
        delete_prefixes=(
            "fl_pa2_jefatura", "Techo_Jefatura_", "Panel_L_Jef_", "PA2_Jef_Franja_Piso_Este",
            "PA2_Jef_Muro_E_", "PA2_Jef_Muro_O_", "PA2_Jef_Muro_S_", "PA2_Jef_Muro_N_",
            "Jef_WinS_", "PA2_Tabique_Jef_Bano_Core",
        ),
    )
    _add_box(col_pa, root, "fl_pa2_jefatura", (-26.40, X_JEF_IN_E + 0.02, Y_PA2_IN_S - 0.04, 2.62, 4.440, Z_PA1_FLOOR), m_floor, 0.45, "PA2", "jefatura", "floor")
    _add_box(col_pa, root, "PA2_Jef_Franja_Piso_Este", (X_JEF_IN_E - 0.50, X_JEF_IN_E, Y_PA2_IN_S + 0.04, 2.56, 4.461, 4.464), m_strip, 0.45, "PA2", "jefatura", "floor")
    _add_modular_ceiling(col_pa, root, "Techo_Jefatura", -26.40, X_JEF_IN_E + 0.02, Y_PA2_IN_S - 0.02, 2.62, Z_PA2_JEF_CEIL, m_tile, m_grid, "PA2", "jefatura", tile_x=0.60, tile_y=1.20)
    _add_ceiling_light(col_pa, root, "Panel_L_Jef_1", (-25.10, 1.21, Z_PA2_JEF_CEIL), "square_surface", 0.30, 0.30, 65.0, "PA2", "jefatura")
    _add_wall_with_openings(col_pa, root, "PA2_Jef_Muro_O", "X", -26.38, 0.04, Y_PA2_IN_S, 2.60, Z_PA1_FLOOR, Z_PA2_JEF_CEIL, [], m_wall, "PA2", "jefatura", m_bb, 1)
    _add_wall_with_openings(col_pa, root, "PA2_Jef_Muro_E", "X", X_JEF_IN_E + 0.02, 0.04, Y_PA2_IN_S, 2.60, Z_PA1_FLOOR, Z_PA2_JEF_CEIL, [], m_wall, "PA2", "jefatura", m_bb, -1)
    # Núcleo compartido del tabique Jefatura <-> Baño ([-23.81, -23.77], cero espacio muerto)
    _add_box(col_pa, root, "PA2_Tabique_Jef_Bano_Core", (X_JEF_IN_E + 0.04, X_BANO_W_OUT, Y_PA2_IN_S, 2.60, 4.440, 7.460), m_wall, 1.0, "PA2", "jefatura", "lining_wall")
    js_ops = [{"s0": -25.15, "s1": -23.97, "z0": 6.44, "z1": 6.96, "tag": "WinS"}]
    _add_wall_with_openings(col_pa, root, "PA2_Jef_Muro_S", "Y", Y_PA2_IN_S + 0.02, 0.04, X_JEF_IN_W, X_JEF_IN_E, Z_PA1_FLOOR, Z_PA2_JEF_CEIL, js_ops, m_wall, "PA2", "jefatura", m_bb, 1)
    _add_window_reveal_y(col_pa, root, "Jef_WinS_Derrame", -25.15, -23.97, -0.27, Y_PA2_IN_S + 0.04, 6.44, 6.96, m_wall, "PA2", "jefatura", deep_sill_in=0.0)
    # Puerta de Dirección desplazada a la izquierda (Oeste): X[-25.85, -25.00]
    _add_wall_with_openings(col_pa, root, "PA2_Jef_Muro_N", "Y", 2.58, 0.04, X_JEF_IN_W, X_JEF_IN_E, Z_PA1_FLOOR, Z_PA2_JEF_CEIL, [{"s0": -25.85, "s1": -25.00, "z0": Z_PA1_FLOOR, "z1": 6.52, "tag": "Entry", "skip_baseboard": True}], m_wall, "PA2", "jefatura", m_bb, -1)

    Ri = root.matrix_world.inverted()
    # Trasladar idempotentemente puerta y garganta de Jefatura a X[-25.85, -25.00]
    ma_j = bpy.data.objects.get("PA2_Jef_Puerta_Entrada_MarcoA")
    if ma_j and ma_j.type == "MESH":
        min_x_ma = min((Ri @ (ma_j.matrix_world @ v.co)).x for v in ma_j.data.vertices)
        dx_door = -25.85 - min_x_ma
        if abs(dx_door) > 0.004:
            for ob in list(col_pa.objects):
                if ob.name.startswith(("PA2_Jef_Garganta_", "PA2_Jef_Puerta_Entrada_")):
                    _translate_obj_local(ob, root, dx=dx_door)

    # Reubicar reja exterior de Jefatura al Este de la nueva puerta: X[-25.00, -24.16], Y[2.66, 2.95]
    reja_j = bpy.data.objects.get("PA2_Jef_Reja_Entrada")
    if reja_j and reja_j.type == "MESH":
        pts_rj = [Ri @ (reja_j.matrix_world @ v.co) for v in reja_j.data.vertices]
        dx_rj = -25.00 - min(p.x for p in pts_rj)
        dy_rj = 2.66 - min(p.y for p in pts_rj)
        if abs(dx_rj) > 0.004 or abs(dy_rj) > 0.004:
            _translate_obj_local(reja_j, root, dx=dx_rj, dy=dy_rj)

    # Despejar mesa de Jefatura (bandeja, carpetas y lapicero)
    for clutter_nm in ("PA2_Jef_BandejaDoc", "PA2_Jef_Carpetas", "PA2_Jef_Lapicero"):
        _remove_obj(clutter_nm)

    # Reposicionar muebles idempotentemente hacia atrás (-Y) y derecha (+X), con holgura frente a puerta (Y=1.78)
    desk_top = bpy.data.objects.get("PA2_Jef_Desk_Top")
    desk_c = _obj_local_bbox_center(desk_top, root)
    if desk_c is not None:
        dx_dk = -25.10 - desk_c[0]
        dy_dk = 0.94 - desk_c[1]
        if abs(dx_dk) > 0.004 or abs(dy_dk) > 0.004:
            for ob in list(col_pa.objects):
                if ob.name.startswith(("PA2_Jef_Desk_", "PA2_Jef_Cable_Amarillo_")):
                    _translate_obj_local(ob, root, dx=dx_dk, dy=dy_dk)

    silla_exec = bpy.data.objects.get("PA2_Jef_SillaExec")
    if silla_exec:
        _set_local_transform(silla_exec, root, (-25.10, 0.34, Z_PA1_FLOOR), None)
        silla_exec.scale = (0.76, 0.76, 0.68)
    silla_vf = bpy.data.objects.get("PA2_Jef_SillaVis_Frente")
    if silla_vf:
        _set_local_transform(silla_vf, root, (-25.12, 1.48, Z_PA1_FLOOR), None)
    silla_ve = bpy.data.objects.get("PA2_Jef_SillaVis_Este")
    if silla_ve:
        cur_ve = Ri @ silla_ve.matrix_world.translation
        dx_ve, dy_ve = -24.22 - cur_ve.x, 0.56 - cur_ve.y
        _set_local_transform(silla_ve, root, (-24.22, 0.56, Z_PA1_FLOOR), None)
        if abs(dx_ve) > 0.004 or abs(dy_ve) > 0.004:
            _translate_obj_local(bpy.data.objects.get("PA2_Jef_Cartera"), root, dx=dx_ve, dy=dy_ve)

    piz_j = bpy.data.objects.get("PA2_Jef_Pizarra")
    piz_c = _obj_local_bbox_center(piz_j, root)
    if piz_c is not None and abs(-24.58 - piz_c[0]) > 0.004:
        dx_pz = -24.58 - piz_c[0]
        for ob in list(col_pa.objects):
            if ob.name.startswith("PA2_Jef_Pizarra"):
                _translate_obj_local(ob, root, dx=dx_pz)

    logos_j = bpy.data.objects.get("PA2_Jef_Logos_INAC_IUAC")
    if logos_j:
        _set_local_transform(logos_j, root, (-25.55, -0.09, 6.06), None)

    poster_j = bpy.data.objects.get("PA2_Jef_Poster_IUAC")
    poster_c = _obj_local_bbox_center(poster_j, root)
    if poster_c is not None and abs(-23.86 - poster_c[0]) > 0.004:
        dx_ps = -23.86 - poster_c[0]
        for ob in list(col_pa.objects):
            if ob.name.startswith("PA2_Jef_Poster_IUAC"):
                _translate_obj_local(ob, root, dx=dx_ps)

    # ---- BAÑO PA: X[-23.73,-21.41] (2.32 m libres, pegado a Jefatura), Y[-0.14, 2.56] (2.70 m), Z[4.462, 7.412] ----
    _tune_bano_materials()
    _purge_room_arch(
        "bano",
        keep_prefixes=("PA2_Bano_", "Bano_"),
        keep_exact=set(),
        delete_prefixes=(
            "PA2_Bano_Piso", "Techo_PA2_Bano", "Panel_L_Bano_",
            "PA2_Bano_Muro_Este_", "PA2_Bano_Muro_Oeste_", "PA2_Bano_Muro_Sur_",
            "PA2_Bano_Muro_Norte_", "PA2_Bano_Garganta_",
            "PA2_Bano_Zocalo_Marmol_Este", "PA2_Bano_Cenefa_Marmol_Este",
            "PA2_Bano_Ducha_", "PA2_Bano_Murete_NO_Ref",
            "Bano_WinS_", "PA2_Bano_Cortina_Sur",
        ),
    )
    _add_box(col_pa, root, "PA2_Bano_Piso", (X_BANO_W_OUT - 0.02, -21.33, Y_PA2_IN_S - 0.04, 2.62, 4.440, Z_PA1_FLOOR), m_floor_bano, 0.35, "PA2", "bano", "floor")
    _add_box(col_pa, root, "Techo_PA2_Bano", (X_BANO_W_OUT - 0.02, -21.33, Y_PA2_IN_S - 0.04, 2.62, Z_PA2_BANO_CEIL, Z_PA2_BANO_CEIL + 0.04), m_bano_ceil, 1.0, "PA2", "bano", "ceiling")
    _add_ceiling_light(col_pa, root, "Panel_L_Bano_1", (-22.57, 1.35, Z_PA2_BANO_CEIL), "square_surface", 0.56, 0.56, 65.0, "PA2", "bano")

    # Muros Oeste, Norte (puerta NE angosta 0.72 m en X[-22.24, -21.52], celosía Z[6.68, 7.20] fiel a foto 023), Este y Sur
    _add_box(col_pa, root, "PA2_Bano_Muro_Oeste_SegEnd_Dado", (X_BANO_W_OUT, X_BANO_IN_W, Y_PA2_IN_S, 2.60, Z_PA1_FLOOR, 7.062), m_bano_wall, 0.80, "PA2", "bano", "lining_wall")
    _add_box(col_pa, root, "PA2_Bano_Muro_Oeste_SegEnd_Sup", (X_BANO_W_OUT, X_BANO_IN_W, Y_PA2_IN_S, 2.60, 7.062, Z_PA2_BANO_CEIL), m_wall, 1.0, "PA2", "bano", "lining_wall")
    _add_box(col_pa, root, "PA2_Bano_Muro_Norte_Seg1_Dado", (X_BANO_IN_W, -22.24, 2.54, 2.60, Z_PA1_FLOOR, 7.062), m_bano_wall, 0.80, "PA2", "bano", "lining_wall")
    _add_box(col_pa, root, "PA2_Bano_Muro_Norte_Seg1_Sup", (X_BANO_IN_W, -22.24, 2.54, 2.60, 7.062, Z_PA2_BANO_CEIL), m_wall, 1.0, "PA2", "bano", "lining_wall")
    _add_box(col_pa, root, "PA2_Bano_Muro_Norte_Ante_Transom_Dado", (-22.24, -21.52, 2.54, 2.60, 6.46, 6.68), m_bano_wall, 0.80, "PA2", "bano", "lining_wall")
    _add_box(col_pa, root, "PA2_Bano_Muro_Norte_Dint_Transom", (-22.24, -21.52, 2.54, 2.60, 7.20, Z_PA2_BANO_CEIL), m_wall, 1.0, "PA2", "bano", "lining_wall")
    _add_box(col_pa, root, "PA2_Bano_Muro_Norte_SegEnd_Dado", (-21.52, -21.41, 2.54, 2.60, Z_PA1_FLOOR, 7.062), m_bano_wall, 0.80, "PA2", "bano", "lining_wall")
    _add_box(col_pa, root, "PA2_Bano_Muro_Norte_SegEnd_Sup", (-21.52, -21.41, 2.54, 2.60, 7.062, Z_PA2_BANO_CEIL), m_wall, 1.0, "PA2", "bano", "lining_wall")
    _add_box(col_pa, root, "PA2_Bano_Garganta_O", (-22.28, -22.24, 2.60, 2.66, Z_PA1_FLOOR, 6.50), m_wall, 1.0, "PA2", "bano", "lining_wall")
    _add_box(col_pa, root, "PA2_Bano_Garganta_E", (-21.52, -21.48, 2.60, 2.66, Z_PA1_FLOOR, 6.50), m_wall, 1.0, "PA2", "bano", "lining_wall")
    _add_box(col_pa, root, "PA2_Bano_Garganta_T", (-22.24, -21.52, 2.60, 2.66, 6.46, 6.50), m_wall, 1.0, "PA2", "bano", "lining_wall")
    _add_box(col_pa, root, "PA2_Bano_Muro_Este_SegEnd", (-21.41, -21.35, Y_PA2_IN_S, 2.60, Z_PA1_FLOOR, Z_PA2_BANO_CEIL), m_wall, 1.0, "PA2", "bano", "lining_wall")
    _add_box(col_pa, root, "PA2_Bano_Zocalo_Marmol_Este", (-21.425, -21.41, Y_PA2_IN_S + 0.04, 2.54, Z_PA1_FLOOR, 5.75), m_marmol, 1.0, "PA2", "bano", "lining_wall")

    bs_ops = [{"s0": -23.57, "s1": -22.39, "z0": 6.44, "z1": 6.96, "tag": "WinS"}]
    _add_wall_with_openings(col_pa, root, "PA2_Bano_Muro_Sur_Dado", "Y", Y_PA2_IN_S + 0.03, 0.06, X_BANO_IN_W, -21.41, Z_PA1_FLOOR, 7.062, bs_ops, m_bano_wall, "PA2", "bano", uv_tile=0.80)
    _add_wall_with_openings(col_pa, root, "PA2_Bano_Muro_Sur_Sup", "Y", Y_PA2_IN_S + 0.03, 0.06, X_BANO_IN_W, -21.41, 7.062, Z_PA2_BANO_CEIL, [], m_wall, "PA2", "bano")
    _add_window_reveal_y(col_pa, root, "Bano_WinS_Derrame", -23.57, -22.39, -0.27, Y_PA2_IN_S + 0.06, 6.44, 6.96, m_bano_wall, "PA2", "bano", deep_sill_in=0.0)
    m_cort_bano = _mat("M1_PA_Cortina_Bano", "PA_Cortina_Azul_Rey")
    _add_draped_light_curtain(col_pa, root, "PA2_Bano_Cortina_Sur", -23.55, -22.41, -0.06, 6.40, 6.98, m_cort_bano, "PA2", "bano")

    # Ducha Noroeste (X[-23.73, -22.35], Y[1.30, 2.56]) con pared alicatada al Este
    m_chrome = _mat("PA_Cromo_Satinado", "PA_Marco_Aluminio_Plata")
    _add_box(col_pa, root, "PA2_Bano_Ducha_Murete", (-22.45, -22.35, 1.30, 2.56, Z_PA1_FLOOR, 6.72), m_bano_wall, 0.80, "PA2", "bano", "lining_wall")
    _add_box(col_pa, root, "PA2_Bano_Ducha_Brocal", (X_BANO_IN_W, -22.35, 1.30, 1.38, Z_PA1_FLOOR, Z_PA1_FLOOR + 0.10), m_bano_wall, 0.80, "PA2", "bano", "fixture")
    _add_cyl(col_pa, root, "PA2_Bano_Ducha_Barra", (X_BANO_IN_W, 1.34, 6.52), (-22.45, 1.34, 6.52), 0.014, m_chrome, 12, "PA2", "bano", "fixture")
    _add_box(col_pa, root, "PA2_Bano_Ducha_Escudo", (X_BANO_IN_W, X_BANO_IN_W + 0.015, 1.93, 1.99, 6.48, 6.54), m_chrome, 0.5, "PA2", "bano", "fixture")
    _add_cyl(col_pa, root, "PA2_Bano_Ducha_Brazo", (X_BANO_IN_W, 1.96, 6.51), (-23.45, 1.96, 6.51), 0.013, m_chrome, 12, "PA2", "bano", "fixture")
    _add_cyl(col_pa, root, "PA2_Bano_Ducha_Regadera", (-23.45, 1.96, 6.51), (-23.45, 1.96, 6.44), 0.075, m_chrome, 16, "PA2", "bano", "fixture")
    _add_box(col_pa, root, "PA2_Bano_Ducha_Mezcladora", (X_BANO_IN_W, X_BANO_IN_W + 0.045, 1.84, 2.08, 5.52, 5.66), m_chrome, 0.5, "PA2", "bano", "fixture")
    _add_cyl(col_pa, root, "PA2_Bano_Ducha_Desague", (-23.09, 1.96, Z_PA1_FLOOR), (-23.09, 1.96, Z_PA1_FLOOR + 0.008), 0.055, m_chrome, 16, "PA2", "bano", "fixture")

    # Reposicionar sanitarios idempotentemente según foto real 20_bano_2.jpeg
    ur_c = _obj_local_bbox_center(bpy.data.objects.get("PA2_Bano_Urinario_Sur"), root)
    if ur_c:
        dux = -22.42 - ur_c[0]
        # Pegar atrás a Y=-0.07 (muro Sur interior en Y=-0.08)
        ur_obj = bpy.data.objects.get("PA2_Bano_Urinario_Sur")
        ur_miny = min((root.matrix_world.inverted() @ (ur_obj.matrix_world @ v.co)).y for v in ur_obj.data.vertices)
        duy = -0.07 - ur_miny
        if abs(dux) > 0.005 or abs(duy) > 0.005:
            for ob in col_pa.objects:
                if ob.name.startswith("PA2_Bano_Urin"):
                    _translate_obj_local(ob, root, dx=dux, dy=duy)
    # Centrar cartel Dañado exactamente sobre el urinario
    cart = bpy.data.objects.get("Bano_Cartel_Danado")
    if cart and cart.type == "MESH":
        cart_c = _obj_local_bbox_center(cart, root)
        cart_miny = min((root.matrix_world.inverted() @ (cart.matrix_world @ v.co)).y for v in cart.data.vertices)
        if cart_c:
            dcx = -22.42 - cart_c[0]
            dcy = -0.075 - cart_miny
            if abs(dcx) > 0.003 or abs(dcy) > 0.003:
                _translate_obj_local(cart, root, dx=dcx, dy=dcy)

    sink_c = _obj_local_bbox_center(bpy.data.objects.get("PA2_Bano_LavSusp_Oval_washbasin"), root)
    if sink_c and abs(sink_c[1] - 1.25) > 0.01:
        dsy = 1.25 - sink_c[1]
        for ob in col_pa.objects:
            if ob.name.startswith(("PA2_Bano_LavSusp_", "PA2_Bano_Lav_Sifon_", "PA2_Bano_Espejo_")):
                _translate_obj_local(ob, root, dy=dsy)

    pap_c = _obj_local_bbox_center(bpy.data.objects.get("PA2_Bano_Portapapel_Ceram"), root)
    if pap_c and abs(pap_c[1] - 0.76) > 0.01:
        dpy = 0.76 - pap_c[1]
        for ob in col_pa.objects:
            if ob.name.startswith("PA2_Bano_Portapapel_"):
                _translate_obj_local(ob, root, dy=dpy)

    wc_c = _obj_local_bbox_center(bpy.data.objects.get("PA2_Bano_WC_Real_toilet2"), root)
    if wc_c and abs(wc_c[1] - 0.32) > 0.01:
        dwy = 0.32 - wc_c[1]
        for ob in col_pa.objects:
            if ob.name.startswith("PA2_Bano_WC_"):
                _translate_obj_local(ob, root, dy=dwy)

    hn_c = _obj_local_bbox_center(bpy.data.objects.get("PA2_Bano_Hoja_Normas"), root)
    if hn_c and (abs(hn_c[1] - 0.34) > 0.01 or abs(hn_c[2] - 5.55) > 0.01):
        _translate_obj_local(bpy.data.objects.get("PA2_Bano_Hoja_Normas"), root, dy=0.34 - hn_c[1], dz=5.55 - hn_c[2])

    return {
        "jefatura_clear_m": [round(X_JEF_IN_E - X_JEF_IN_W, 2), round(2.56 - Y_PA2_IN_S, 2), round(Z_PA2_JEF_CEIL - Z_PA1_FLOOR, 2)],
        "bano_clear_m": [round(-21.41 - X_BANO_IN_W, 2), round(2.56 - Y_PA2_IN_S, 2), round(Z_PA2_BANO_CEIL - Z_PA1_FLOOR, 2)],
        "shared_wall_m": round(X_BANO_IN_W - X_JEF_IN_E, 3),
    }


def _rebuild_charlie(col_pa: bpy.types.Collection, root: bpy.types.Object) -> dict[str, Any]:
    m_wall = _mat("Pared_Pintura_Blanca_Cepillada.001")
    m_rod = _mat("M1_PA_Rodapie_Rojo_Charlie_Vivo")
    m_floor = _mat("PA_Piso_Ceramica_Aula_BK")
    m_tile = _mat("PA_Techo_Modular_Acustico_BK")
    m_grid = _mat("M1_PA_Ceiling_Grid_White")
    m_ceil_liso = _mat("RecP_Techo_Blanco_Mate.001")
    m_alu = _mat("PA_Marco_Aluminio_Plata")
    m_wb = _mat("PA_Pizarra_Acrilica_Blanca")
    m_pvc = _mat("PA_PVC_Blanco")

    purged = _purge_room_arch(
        "charlie",
        keep_prefixes=("PA4_Charlie_Pupitre_", "PA4_Charlie_EscDoc", "PA4_Charlie_SillaDocente", "PA4_Charlie_SplitAC_1", "PA4_Charlie_Papelera", "PA4_Charlie_Lapicero", "PA4_Charlie_TableroElec", "PA4_Charlie_Aviso_Voltaje", "PA4_Charlie_Puerta_"),
        keep_exact=set(),
        delete_prefixes=(
            "PA4_Charlie_Piso", "Techo_cl_PA4_Charlie", "Panel_L_PA4_Chr",
            "PA4_Charlie_Muro_", "PA4_Charlie_Garganta_", "PA4_Charlie_Pizarra_",
            "PA4_Charlie_VC_", "PA4_Charlie_VentCiega_",
        ),
    )

    _add_box(col_pa, root, "PA4_Charlie_Piso", (X_CHARLIE_IN_W - 0.04, X_CHARLIE_IN_E + 0.04, Y_CHARLIE_IN_S - 0.02, Y_CHARLIE_IN_N + 0.04, 4.440, Z_PA1_FLOOR), m_floor, 0.45, "PA4", "charlie", "floor")
    _add_box(col_pa, root, "PA4_Charlie_Piso_Garganta", (-2.05, -0.95, 4.54, Y_CHARLIE_IN_S, 4.440, Z_PA1_FLOOR), m_floor, 0.45, "PA4", "charlie", "floor")

    # Techo completamente liso blanco (sin cuadrícula) + 2 lámparas cuadradas donde iban las anteriores
    _add_box(col_pa, root, "Techo_cl_PA4_Charlie_Losa", (X_CHARLIE_IN_W - 0.02, X_CHARLIE_IN_E + 0.02, Y_CHARLIE_IN_S - 0.02, Y_CHARLIE_IN_N + 0.02, Z_PA4_CEIL, Z_PA4_CEIL + 0.04), m_ceil_liso, 1.0, "PA4", "charlie", "ceiling")
    _add_box(col_pa, root, "Techo_cl_PA4_Charlie_Garganta", (-2.05, -0.95, 4.54, Y_CHARLIE_IN_S, Z_PA4_CEIL, Z_PA4_CEIL + 0.04), m_ceil_liso, 1.0, "PA4", "charlie", "ceiling")
    for idx, lx in enumerate((-0.20, 2.40), start=1):
        _add_ceiling_light(col_pa, root, f"Panel_L_PA4_Chr{idx}", (lx, 7.005, Z_PA4_CEIL), "square_surface", 0.34, 0.34, 95.0, "PA4", "charlie")

    _add_wall_with_openings(col_pa, root, "PA4_Charlie_Muro_O", "X", X_CHARLIE_IN_W - 0.03, 0.06, Y_CHARLIE_IN_S, Y_CHARLIE_IN_N, Z_PA1_FLOOR, Z_PA4_CEIL, [], m_wall, "PA4", "charlie", m_rod, 1)
    _add_wall_with_openings(col_pa, root, "PA4_Charlie_Muro_E", "X", X_CHARLIE_IN_E + 0.03, 0.06, Y_CHARLIE_IN_S, Y_CHARLIE_IN_N, Z_PA1_FLOOR, Z_PA4_CEIL, [], m_wall, "PA4", "charlie", m_rod, -1)
    _add_wall_with_openings(col_pa, root, "PA4_Charlie_Muro_N", "Y", Y_CHARLIE_IN_N + 0.03, 0.06, X_CHARLIE_IN_W - 0.06, X_CHARLIE_IN_E + 0.06, Z_PA1_FLOOR, Z_PA4_CEIL, [], m_wall, "PA4", "charlie", m_rod, -1)
    _add_wall_with_openings(
        col_pa, root, "PA4_Charlie_Muro_S", "Y", Y_CHARLIE_IN_S - 0.012, 0.024,
        X_CHARLIE_IN_W - 0.06, X_CHARLIE_IN_E + 0.06, Z_PA1_FLOOR, Z_PA4_CEIL,
        [{"s0": -1.95, "s1": -1.05, "z0": Z_PA1_FLOOR, "z1": 6.55, "tag": "Entry", "skip_baseboard": True}],
        m_wall, "PA4", "charlie", m_rod, 1,
    )
    # Garganta puerta nueva X[-1.95, -1.05]
    _add_box(col_pa, root, "PA4_Charlie_Garganta_W", (-2.03, -1.95, 4.54, Y_CHARLIE_IN_S, Z_PA1_FLOOR, Z_PA4_CEIL), m_wall, 1.0, "PA4", "charlie", "lining_wall")
    _add_box(col_pa, root, "PA4_Charlie_Garganta_E", (-1.05, -0.97, 4.54, Y_CHARLIE_IN_S, Z_PA1_FLOOR, Z_PA4_CEIL), m_wall, 1.0, "PA4", "charlie", "lining_wall")
    _add_box(col_pa, root, "PA4_Charlie_Garganta_Dintel", (-2.03, -0.97, 4.54, Y_CHARLIE_IN_S, 6.55, Z_PA4_CEIL), m_wall, 1.0, "PA4", "charlie", "lining_wall")
    _add_box(col_pa, root, "PA4_Charlie_Garganta_Rod_W", (-1.95, -1.93, 4.66, Y_CHARLIE_IN_S + 0.02, Z_PA1_FLOOR, Z_PA1_FLOOR + 0.10), m_rod, 0.5, "PA4", "charlie", "baseboard")
    _add_box(col_pa, root, "PA4_Charlie_Garganta_Rod_E", (-1.07, -1.05, 4.66, Y_CHARLIE_IN_S + 0.02, Z_PA1_FLOOR, Z_PA1_FLOOR + 0.10), m_rod, 0.5, "PA4", "charlie", "baseboard")

    # Desplazar puerta y cartel idempotentemente (+1.45 m X)
    hoja = bpy.data.objects.get("PA4_Charlie_Puerta_Entrada_Hoja")
    if hoja and (root.matrix_world.inverted() @ hoja.matrix_world.translation).x < -2.60:
        for ob in col_pa.objects:
            if ob.name.startswith("PA4_Charlie_Puerta_") and ob.parent == root:
                _translate_obj_local(ob, root, dx=1.45)

    # 3 ventanas ciegas 2x2 en muro Sur
    for i, (vx0, vx1) in enumerate(((0.46, 1.34), (1.62, 2.50), (2.78, 3.66)), start=1):
        xm = 0.5 * (vx0 + vx1)
        _add_box(col_pa, root, f"PA4_Charlie_VentCiega_{i}", (vx0 + 0.01, vx1 - 0.01, Y_CHARLIE_IN_S, Y_CHARLIE_IN_S + 0.012, 5.71, 6.65), m_wall, 0.5, "PA4", "charlie", "fixture")
        _add_box(col_pa, root, f"PA4_Charlie_VC_{i}_B", (vx0, vx1, Y_CHARLIE_IN_S + 0.008, Y_CHARLIE_IN_S + 0.028, 5.70, 5.74), m_pvc, 0.5, "PA4", "charlie", "fixture")
        _add_box(col_pa, root, f"PA4_Charlie_VC_{i}_T", (vx0, vx1, Y_CHARLIE_IN_S + 0.008, Y_CHARLIE_IN_S + 0.028, 6.62, 6.66), m_pvc, 0.5, "PA4", "charlie", "fixture")
        _add_box(col_pa, root, f"PA4_Charlie_VC_{i}_L", (vx0, vx0 + 0.04, Y_CHARLIE_IN_S + 0.008, Y_CHARLIE_IN_S + 0.028, 5.74, 6.62), m_pvc, 0.5, "PA4", "charlie", "fixture")
        _add_box(col_pa, root, f"PA4_Charlie_VC_{i}_R", (vx1 - 0.04, vx1, Y_CHARLIE_IN_S + 0.008, Y_CHARLIE_IN_S + 0.028, 5.74, 6.62), m_pvc, 0.5, "PA4", "charlie", "fixture")
        _add_box(col_pa, root, f"PA4_Charlie_VC_{i}_MH", (vx0 + 0.04, vx1 - 0.04, Y_CHARLIE_IN_S + 0.010, Y_CHARLIE_IN_S + 0.024, 6.16, 6.20), m_pvc, 0.5, "PA4", "charlie", "fixture")
        _add_box(col_pa, root, f"PA4_Charlie_VC_{i}_MV", (xm - 0.02, xm + 0.02, Y_CHARLIE_IN_S + 0.010, Y_CHARLIE_IN_S + 0.024, 5.74, 6.62), m_pvc, 0.5, "PA4", "charlie", "fixture")

    # Pizarra Oeste + tablero eléctrico Sur + Split AC Este + escritorio docente
    _add_box(col_pa, root, "PA4_Charlie_Pizarra_Tablero", (X_CHARLIE_IN_W, X_CHARLIE_IN_W + 0.022, 6.10, 7.90, 5.52, 6.56), m_wb, 1.0, "PA4", "charlie", "fixture", "PA4_Charlie_Pizarra")
    _add_box(col_pa, root, "PA4_Charlie_Pizarra_FB", (X_CHARLIE_IN_W, X_CHARLIE_IN_W + 0.028, 6.07, 7.93, 5.49, 5.52), m_alu, 0.5, "PA4", "charlie", "fixture", "PA4_Charlie_Pizarra")
    _add_box(col_pa, root, "PA4_Charlie_Pizarra_FT", (X_CHARLIE_IN_W, X_CHARLIE_IN_W + 0.028, 6.07, 7.93, 6.56, 6.59), m_alu, 0.5, "PA4", "charlie", "fixture", "PA4_Charlie_Pizarra")
    _add_box(col_pa, root, "PA4_Charlie_Pizarra_FL", (X_CHARLIE_IN_W, X_CHARLIE_IN_W + 0.028, 6.07, 6.10, 5.52, 6.56), m_alu, 0.5, "PA4", "charlie", "fixture", "PA4_Charlie_Pizarra")
    _add_box(col_pa, root, "PA4_Charlie_Pizarra_FR", (X_CHARLIE_IN_W, X_CHARLIE_IN_W + 0.028, 7.90, 7.93, 5.52, 6.56), m_alu, 0.5, "PA4", "charlie", "fixture", "PA4_Charlie_Pizarra")
    _add_box(col_pa, root, "PA4_Charlie_Pizarra_Bandeja", (X_CHARLIE_IN_W + 0.028, X_CHARLIE_IN_W + 0.075, 6.75, 7.25, 5.50, 5.52), m_alu, 0.5, "PA4", "charlie", "fixture", "PA4_Charlie_Pizarra")

    # Tablero eléctrico empotrado al ras en muro Sur (11_aula_charlie_2.jpeg)
    for ob in list(col_pa.objects):
        if ob.name.startswith("PA4_Charlie_TableroElec"):
            _remove_obj(ob)
    av_c = _obj_local_bbox_center(bpy.data.objects.get("PA4_Charlie_Aviso_Voltaje"), root)
    if av_c and abs(av_c[0] - (-0.36)) > 0.01:
        _translate_obj_local(bpy.data.objects.get("PA4_Charlie_Aviso_Voltaje"), root, dx=-0.36 - av_c[0])
    m_seam = _mat("M1_PA_Bravo_CanalPiso_Grey")
    _add_box(col_pa, root, "PA4_Charlie_TableroElec_Marco", (-0.53, -0.19, Y_CHARLIE_IN_S, Y_CHARLIE_IN_S + 0.008, 5.78, 6.24), m_pvc, 0.5, "PA4", "charlie", "fixture", "PA4_Charlie_TableroElec")
    _add_box(col_pa, root, "PA4_Charlie_TableroElec_Junta", (-0.495, -0.225, Y_CHARLIE_IN_S + 0.005, Y_CHARLIE_IN_S + 0.009, 5.815, 6.205), m_seam, 0.5, "PA4", "charlie", "fixture", "PA4_Charlie_TableroElec")
    _add_box(col_pa, root, "PA4_Charlie_TableroElec", (-0.49, -0.23, Y_CHARLIE_IN_S + 0.006, Y_CHARLIE_IN_S + 0.011, 5.82, 6.20), m_pvc, 0.5, "PA4", "charlie", "fixture", "PA4_Charlie_TableroElec")
    _add_box(col_pa, root, "PA4_Charlie_TableroElec_Seguro", (-0.265, -0.245, Y_CHARLIE_IN_S + 0.011, Y_CHARLIE_IN_S + 0.018, 5.99, 6.03), m_alu, 0.5, "PA4", "charlie", "fixture", "PA4_Charlie_TableroElec")

    for nm, loc, rz in (
        ("PA4_Charlie_EscDoc", (-1.15, 8.41, Z_PA1_FLOOR), -0.5 * math.pi),
        ("PA4_Charlie_SillaDocente", (-1.68, 8.41, Z_PA1_FLOOR), -0.5 * math.pi),
        ("PA4_Charlie_Lapicero", (-1.17, 8.69, 5.21), 0.0),
        ("PA4_Charlie_Papelera", (-1.68, 8.83, Z_PA1_FLOOR), 0.0),
        ("PA4_Charlie_SplitAC_1", (X_CHARLIE_IN_E - 0.01, 7.005, 6.84), 0.5 * math.pi),
    ):
        o = bpy.data.objects.get(nm)
        if o:
            _set_local_transform(o, root, loc, rz)

    # 20 pupitres (5 filas x 2 cols por lado) en 9 losas (4.05 m), pasillo central 1.45 m (~3.2 losas)
    xs = (-0.25, 0.72, 1.69, 2.66, 3.63)
    ys = (8.65, 8.03, 5.98, 5.36)
    idx = 1
    for rx in xs:
        for ry in ys:
            do = bpy.data.objects.get(f"PA4_Charlie_Pupitre_{idx:02d}")
            if do:
                _set_local_transform(do, root, (rx, ry, Z_PA1_FLOOR), 0.5 * math.pi)
            idx += 1

    return {"purged": purged, "clear_m": [round(X_CHARLIE_IN_E - X_CHARLIE_IN_W, 2), round(Y_CHARLIE_IN_N - Y_CHARLIE_IN_S, 2), round(Z_PA4_CEIL - Z_PA1_FLOOR, 2)], "desks": 20}


def _rebuild_eco(col_pa: bpy.types.Collection, root: bpy.types.Object) -> dict[str, Any]:
    m_wall = _mat("Pared_Pintura_Blanca_Cepillada.001")
    m_bb = _mat("M1_PA_Baseboard_Black")
    m_floor = _mat("PA_Piso_Ceramica_Aula_BK")
    m_tile = _mat("PA_Techo_Modular_Acustico_BK")
    m_grid = _mat("M1_PA_Ceiling_Grid_White")
    m_alu = _mat("PA_Marco_Aluminio_Plata")
    m_vid_es = _mat("Puerta_BK_Vidrio_Esmerilado")
    m_mad_div = _mat("Puerta_BK_Madera_2K")
    m_nogal = _mat("PA_Puerta_Nogal_Oscuro_BK")

    purged = _purge_room_arch(
        "eco",
        keep_prefixes=("Eco_Pupitre_", "Eco_PA6_", "Eco_Meson_", "Eco_CajaElectrica_N", "Eco_Pizarra_", "Eco_Puerta"),
        keep_exact=set(),
        delete_prefixes=(
            "Eco_PA6_Piso", "Techo_PA6_Eco_", "Panel_L_PA6_Eco_",
            "Eco_Muro", "Eco_Rod_", "Eco_StripWin_", "Eco_PA6_DivMad_",
        ),
    )

    _add_box(col_pa, root, "Eco_PA6_Piso", (X_ECO_IN_W - 0.02, X_ECO_IN_E + 0.02, Y_ECO_IN_S - 0.02, Y_ECO_IN_N + 0.02, 4.60, Z_PA6_FLOOR), m_floor, 0.45, "PA6", "eco", "floor")
    _add_modular_ceiling(col_pa, root, "Techo_PA6_Eco", X_ECO_IN_W, X_ECO_IN_E, Y_ECO_IN_S, Y_ECO_IN_N, Z_PA6_CEIL, m_tile, m_grid, "PA6", "eco", tile_x=0.60, tile_y=1.20)
    for tag, lx, ly in (
        ("A1", -18.30, 27.00), ("A2", -18.30, 29.20), ("A3", -14.95, 27.00), ("A4", -14.95, 29.20),
        ("P1", -11.45, 27.00), ("P2", -11.45, 29.20), ("P3", -8.10, 27.00), ("P4", -8.10, 29.20),
    ):
        _add_ceiling_light(col_pa, root, f"Panel_L_PA6_Eco_{tag}", (lx, ly, Z_PA6_CEIL), "square_surface", 0.34, 0.34, 80.0, "PA6", "eco")

    # Muros perimetrales (espesor 0.06, cara interior 1 cm dentro de PA_Airside_Aula_Eco) con StripWin ampliada
    _add_wall_with_openings(col_pa, root, "Eco_MuroO", "X", X_ECO_IN_W - 0.03, 0.06, Y_ECO_IN_S, Y_ECO_IN_N, Z_PA6_FLOOR, Z_PA6_CEIL, [], m_wall, "PA6", "eco", m_bb, 1)
    _add_wall_with_openings(col_pa, root, "Eco_MuroS", "Y", Y_ECO_IN_S - 0.03, 0.06, X_ECO_IN_W - 0.03, X_ECO_IN_E + 0.03, Z_PA6_FLOOR, Z_PA6_CEIL, [], m_wall, "PA6", "eco", m_bb, 1)
    _add_wall_with_openings(col_pa, root, "Eco_MuroE", "X", X_ECO_IN_E + 0.03, 0.06, Y_ECO_IN_S, Y_ECO_IN_N, Z_PA6_FLOOR, Z_PA6_CEIL, [{"s0": 27.25, "s1": 28.45, "z0": Z_PA6_FLOOR, "z1": 6.68, "tag": "DoorE", "skip_baseboard": True}], m_wall, "PA6", "eco", m_bb, -1)
    _add_wall_with_openings(col_pa, root, "Eco_MuroN", "Y", Y_ECO_IN_N + 0.03, 0.06, X_ECO_IN_W - 0.03, X_ECO_IN_E + 0.03, Z_PA6_FLOOR, Z_PA6_CEIL, [{"s0": -10.00, "s1": -7.70, "z0": 6.44, "z1": 6.88, "tag": "StripWin"}], m_wall, "PA6", "eco", m_bb, -1)

    # Tabique divisorio madera laminada X = -13.22 + molduras nogal
    _add_wall_with_openings(col_pa, root, "Eco_MuroDiv", "X", -13.22, 0.10, Y_ECO_IN_S, Y_ECO_IN_N, Z_PA6_FLOOR, Z_PA6_CEIL, [{"s0": 25.92, "s1": 26.82, "z0": Z_PA6_FLOOR, "z1": 6.68, "tag": "DoorDiv", "skip_baseboard": True}], m_mad_div, "PA6", "eco")
    for sgn, tag in ((-1, "W"), (1, "E")):
        fx = -13.22 + sgn * 0.056
        _add_box(col_pa, root, f"Eco_PA6_DivMad_Corona{tag}", (fx - 0.006, fx + 0.006, Y_ECO_IN_S + 0.04, Y_ECO_IN_N - 0.04, Z_PA6_CEIL - 0.06, Z_PA6_CEIL), m_nogal, 0.5, "PA6", "eco", "lining_wall")
        _add_box(col_pa, root, f"Eco_PA6_DivMad_Zocalo{tag}", (fx - 0.006, fx + 0.006, 26.84, Y_ECO_IN_N - 0.04, Z_PA6_FLOOR, Z_PA6_FLOOR + 0.09), m_nogal, 0.5, "PA6", "eco", "baseboard")
        _add_box(col_pa, root, f"Eco_PA6_DivMad_Zocalo{tag}_S", (fx - 0.006, fx + 0.006, Y_ECO_IN_S + 0.04, 25.90, Z_PA6_FLOOR, Z_PA6_FLOOR + 0.09), m_nogal, 0.5, "PA6", "eco", "baseboard")
        for li, ly in enumerate((27.72, 28.62, 29.52), start=1):
            _add_box(col_pa, root, f"Eco_PA6_DivMad_Liston{tag}_{li}", (fx - 0.006, fx + 0.006, ly - 0.02, ly + 0.02, Z_PA6_FLOOR + 0.09, Z_PA6_CEIL - 0.06), m_nogal, 0.5, "PA6", "eco", "lining_wall")

    # StripWin ampliada 2.30 x 0.44 m
    sx0, sx1, sz0, sz1 = -10.00, -7.70, 6.44, 6.88
    _add_box(col_pa, root, "Eco_StripWin_Derrame_Inf", (sx0, sx1, Y_ECO_IN_N - 0.02, Y_ECO_IN_N + 0.08, sz0 - 0.02, sz0), m_wall, 0.5, "PA6", "eco", "lining_wall")
    _add_box(col_pa, root, "Eco_StripWin_Derrame_Sup", (sx0, sx1, Y_ECO_IN_N - 0.02, Y_ECO_IN_N + 0.08, sz1, sz1 + 0.02), m_wall, 0.5, "PA6", "eco", "lining_wall")
    _add_box(col_pa, root, "Eco_StripWin_Derrame_O", (sx0 - 0.02, sx0, Y_ECO_IN_N - 0.02, Y_ECO_IN_N + 0.08, sz0 - 0.02, sz1 + 0.02), m_wall, 0.5, "PA6", "eco", "lining_wall")
    _add_box(col_pa, root, "Eco_StripWin_Derrame_E", (sx1, sx1 + 0.02, Y_ECO_IN_N - 0.02, Y_ECO_IN_N + 0.08, sz0 - 0.02, sz1 + 0.02), m_wall, 0.5, "PA6", "eco", "lining_wall")
    _add_box(col_pa, root, "Eco_StripWin_Marco_Inf", (sx0, sx1, Y_ECO_IN_N, Y_ECO_IN_N + 0.08, sz0, sz0 + 0.03), m_alu, 0.5, "PA6", "eco", "fixture")
    _add_box(col_pa, root, "Eco_StripWin_Marco_Sup", (sx0, sx1, Y_ECO_IN_N, Y_ECO_IN_N + 0.08, sz1 - 0.03, sz1), m_alu, 0.5, "PA6", "eco", "fixture")
    _add_box(col_pa, root, "Eco_StripWin_Marco_O", (sx0, sx0 + 0.03, Y_ECO_IN_N, Y_ECO_IN_N + 0.08, sz0 + 0.03, sz1 - 0.03), m_alu, 0.5, "PA6", "eco", "fixture")
    _add_box(col_pa, root, "Eco_StripWin_Marco_E", (sx1 - 0.03, sx1, Y_ECO_IN_N, Y_ECO_IN_N + 0.08, sz0 + 0.03, sz1 - 0.03), m_alu, 0.5, "PA6", "eco", "fixture")
    _add_box(col_pa, root, "Eco_StripWin_Parteluz_1", (-9.25, -9.22, Y_ECO_IN_N + 0.01, Y_ECO_IN_N + 0.07, sz0 + 0.03, sz1 - 0.03), m_alu, 0.5, "PA6", "eco", "fixture")
    _add_box(col_pa, root, "Eco_StripWin_Parteluz_2", (-8.48, -8.45, Y_ECO_IN_N + 0.01, Y_ECO_IN_N + 0.07, sz0 + 0.03, sz1 - 0.03), m_alu, 0.5, "PA6", "eco", "fixture")
    _add_box(col_pa, root, "Eco_StripWin_Vidrio", (sx0 + 0.03, sx1 - 0.03, Y_ECO_IN_N + 0.03, Y_ECO_IN_N + 0.05, sz0 + 0.03, sz1 - 0.03), m_vid_es, 1.0, "PA6", "eco", "glass")

    # Ajustar Split AC, banner, caja eléctrica, mesón y gabinete amarillo a la nueva pared Norte (30.54) y Este (-6.26)
    ac_n = bpy.data.objects.get("Eco_PA6_SplitAC_N")
    if ac_n:
        _set_local_transform(ac_n, root, (-10.85, Y_ECO_IN_N - 0.02, 6.82), -math.pi)
    ac_a = bpy.data.objects.get("Eco_PA6_SplitAC_Anexo")
    if ac_a:
        _set_local_transform(ac_a, root, (-16.60, Y_ECO_IN_N - 0.02, 6.95), -math.pi)

    ban = bpy.data.objects.get("Eco_PA6_Banner_IUAC")
    if ban and min((root.matrix_world.inverted() @ (ban.matrix_world @ v.co)).y for v in ban.data.vertices) < 30.35:
        for ob in col_pa.objects:
            if ob.name.startswith("Eco_PA6_Banner_IUAC"):
                _translate_obj_local(ob, root, dx=-0.35, dy=0.10, dz=0.06)
            elif ob.name.startswith("Eco_PA6_Termostato_N"):
                _translate_obj_local(ob, root, dx=-0.35, dy=0.10, dz=0.12)
            elif ob.name.startswith(("Eco_Meson_", "Eco_PA6_GabAmarillo", "Eco_PA6_Rejilla_NE_")):
                _translate_obj_local(ob, root, dx=0.08, dy=0.12)
            elif ob.name.startswith("Eco_CajaElectrica_N"):
                _translate_obj_local(ob, root, dy=0.12)
            elif ob.name.startswith("Eco_Pizarra_"):
                _translate_obj_local(ob, root, dy=-0.08)

    # Reconstruir muro Oeste de Vestíbulo Norte + garganta continua + puerta doble unificada (madera -X / mármol +X)
    m_marmol_pta = _mat("Int_Puerta_Marmol_PA")
    m_chrome = _mat("PA_Cromo_Satinado", "PA_Marco_Aluminio_Plata")
    for ob in list(col_pa.objects):
        if ob.name.startswith(("VestN_MuroO_", "VestN_RodO_", "VestN_PuertaEco_", "Eco_PuertaEste_", "Eco_VestN_Garganta_")):
            _remove_obj(ob)

    _add_wall_with_openings(
        col_pa, root, "VestN_MuroO_Blanco", "X", -5.735, 0.05, 26.38, 31.42, Z_PA6_FLOOR, 7.04,
        [{"s0": 27.25, "s1": 28.45, "z0": Z_PA6_FLOOR, "z1": 6.68, "tag": "EcoDoor", "skip_baseboard": True}],
        m_wall, "PA6", "delta",
    )
    _add_box(col_pa, root, "VestN_RodO_Sur", (-5.71, -5.695, 26.42, 27.25, Z_PA6_FLOOR, Z_PA6_FLOOR + 0.10), m_bb, 0.5, "PA6", "delta", "baseboard")
    _add_box(col_pa, root, "VestN_RodO_Norte", (-5.71, -5.695, 28.45, 31.40, Z_PA6_FLOOR, Z_PA6_FLOOR + 0.10), m_bb, 0.5, "PA6", "delta", "baseboard")

    # Garganta estructural revocada en blanco (X[-6.29, -5.71], Y[27.25, 28.45], Z[4.62, 6.68])
    _add_box(col_pa, root, "Eco_VestN_Garganta_Piso", (-6.29, -5.71, 27.25, 28.45, 4.60, Z_PA6_FLOOR), m_floor, 0.45, "PA6", "eco", "floor")
    _add_box(col_pa, root, "Eco_VestN_Garganta_JambS", (-6.29, -5.71, 27.21, 27.25, Z_PA6_FLOOR, 6.72), m_wall, 1.0, "PA6", "eco", "lining_wall")
    _add_box(col_pa, root, "Eco_VestN_Garganta_JambN", (-6.29, -5.71, 28.45, 28.49, Z_PA6_FLOOR, 6.72), m_wall, 1.0, "PA6", "eco", "lining_wall")
    _add_box(col_pa, root, "Eco_VestN_Garganta_Dintel", (-6.29, -5.71, 27.25, 28.45, 6.68, 6.72), m_wall, 1.0, "PA6", "eco", "lining_wall")

    # Puerta doble unificada empotrada en X[-6.10, -6.04] (madera hacia Eco -X, mármol hacia VestN +X)
    _add_box(col_pa, root, "Eco_PuertaEste_Marco_S", (-6.12, -6.02, 27.25, 27.29, Z_PA6_FLOOR, 6.68), m_nogal, 0.5, "PA6", "eco", "door")
    _add_box(col_pa, root, "Eco_PuertaEste_Marco_N", (-6.12, -6.02, 28.41, 28.45, Z_PA6_FLOOR, 6.68), m_nogal, 0.5, "PA6", "eco", "door")
    _add_box(col_pa, root, "Eco_PuertaEste_Marco_Top", (-6.12, -6.02, 27.25, 28.45, 6.64, 6.68), m_nogal, 0.5, "PA6", "eco", "door")
    _add_box(col_pa, root, "Eco_PuertaEste_Umbral", (-6.12, -6.02, 27.25, 28.45, Z_PA6_FLOOR, Z_PA6_FLOOR + 0.025), m_nogal, 0.5, "PA6", "eco", "door")
    # Hojas madera (cara Eco -X)
    _add_box(col_pa, root, "Eco_PuertaEste_HojaEco_S", (-6.10, -6.07, 27.29, 27.84, Z_PA6_FLOOR + 0.025, 6.64), m_nogal, 1.0, "PA6", "eco", "door")
    _add_box(col_pa, root, "Eco_PuertaEste_HojaEco_N", (-6.10, -6.07, 27.86, 28.41, Z_PA6_FLOOR + 0.025, 6.64), m_nogal, 1.0, "PA6", "eco", "door")
    # Hojas mármol (cara VestN +X)
    _add_box(col_pa, root, "Eco_PuertaEste_HojaVest_S", (-6.07, -6.04, 27.29, 27.84, Z_PA6_FLOOR + 0.025, 6.64), m_marmol_pta, 1.0, "PA6", "eco", "door")
    _add_box(col_pa, root, "Eco_PuertaEste_HojaVest_N", (-6.07, -6.04, 27.86, 28.41, Z_PA6_FLOOR + 0.025, 6.64), m_marmol_pta, 1.0, "PA6", "eco", "door")
    _add_box(col_pa, root, "Eco_PuertaEste_Astragal", (-6.105, -6.035, 27.84, 27.86, Z_PA6_FLOOR + 0.025, 6.64), m_nogal, 0.5, "PA6", "eco", "door")
    _add_cyl(col_pa, root, "Eco_PuertaEste_Pomo_Eco", (-6.14, 27.76, 5.58), (-6.10, 27.76, 5.58), 0.026, m_chrome, 12, "PA6", "eco", "door")
    _add_cyl(col_pa, root, "Eco_PuertaEste_Pomo_Vest", (-6.04, 27.76, 5.58), (-6.00, 27.76, 5.58), 0.026, m_chrome, 12, "PA6", "eco", "door")

    # Escritorio y silla docente al Sur de la puerta (fiel a 15_aula_eco_2.jpg)
    esc_e = bpy.data.objects.get("Eco_PA6_EscritorioDocente")
    if esc_e:
        _set_local_transform(esc_e, root, (-6.85, 26.45, Z_PA6_FLOOR), None)
    sil_e = bpy.data.objects.get("Eco_PA6_SillaDocente")
    if sil_e:
        _set_local_transform(sil_e, root, (-6.85, 25.95, Z_PA6_FLOOR), None)
    lap_e = bpy.data.objects.get("Eco_PA6_Lapicero")
    if lap_e:
        _set_local_transform(lap_e, root, (-6.52, 26.62, Z_PA6_FLOOR + 0.760), 0.0)
    carp_e = bpy.data.objects.get("Eco_PA6_Carpeta_Doc")
    if carp_e:
        _set_local_transform(carp_e, root, (-6.98, 26.48, Z_PA6_FLOOR + 0.760), 0.20)

    # Eco Principal: 12 pupitres en 4 filas uniformes (4x3, pasillos de 0.50 m) mirando -Y (rot_z = pi)
    eco_p_slots = [
        (px, py)
        for px in (-12.20, -11.10, -10.00, -8.90)
        for py in (27.10, 28.05, 29.00)
    ]
    for i, (px, py) in enumerate(eco_p_slots, start=1):
        do = bpy.data.objects.get(f"Eco_Pupitre_P_{i:02d}")
        if do:
            _set_local_transform(do, root, (px, py, Z_PA6_FLOOR), math.pi)

    # Eco Anexo: 12 pupitres en 4 filas uniformes (4x3, pasillos de 0.70 m) mirando -Y (rot_z = pi)
    ic_wood = bpy.data.collections.get("PA_Tpl_Pupitre_wood")
    eco_a_slots = [
        (px, py)
        for px in (-18.60, -17.30, -16.00, -14.70)
        for py in (27.10, 28.05, 29.00)
    ]
    for i, (px, py) in enumerate(eco_a_slots, start=1):
        nm = f"Eco_Pupitre_A_{i:02d}"
        do = bpy.data.objects.get(nm)
        if do is None and ic_wood is not None:
            do = bpy.data.objects.new(nm, None)
            do.instance_type = "COLLECTION"
            do.instance_collection = ic_wood
            col_pa.objects.link(do)
            do["m1_wing"] = "PA6"
            do["m1_room"] = "eco"
            do["m1_role"] = "furniture"
            do["m1_collision_group"] = nm
        if do:
            _set_local_transform(do, root, (px, py, Z_PA6_FLOOR), math.pi)

    return {"purged": purged, "clear_m": [round(X_ECO_IN_E - X_ECO_IN_W, 2), round(Y_ECO_IN_N - Y_ECO_IN_S, 2), round(Z_PA6_CEIL - Z_PA6_FLOOR, 2)], "strip_win_m": [round(sx1 - sx0, 2), round(sz1 - sz0, 2)], "desks_principal": 12, "desks_anexo": 12}


def _reorder_delta_desks(col_pa: bpy.types.Collection, root: bpy.types.Object) -> dict[str, Any]:
    # Aula Delta X[-3.95,-0.44], Y[27.45,31.40]: 11 pupitres en 4 filas paralelas equidistantes (0.24 m entre filas)
    # Fila Oeste (-3.38) con 2 pupitres (Y=29.65, 30.60) para despejar el barrido interior de la puerta (Y[27.56, 28.44]).
    delta_slots = [
        (-2.54, 28.70), (-1.70, 28.70), (-0.86, 28.70),
        (-2.54, 29.65), (-1.70, 29.65), (-0.86, 29.65),
        (-2.54, 30.60), (-1.70, 30.60), (-0.86, 30.60),
        (-3.38, 29.65), (-3.38, 30.60),
    ]
    placed = 0
    for i, (dx, dy) in enumerate(delta_slots, start=1):
        do = bpy.data.objects.get(f"Delta_Pupitre_{i:02d}")
        if do:
            _set_local_transform(do, root, (dx, dy, Z_PA6_FLOOR), math.pi)
            placed += 1
    removed_carta = []
    for ob in list(bpy.data.objects):
        if ob.name.startswith("PA5B_Delta_Carta_"):
            removed_carta.append(ob.name)
            bpy.data.objects.remove(ob, do_unlink=True)
    return {"desks": placed, "rows": 4, "removed_carta": removed_carta}


def _build_nw_roof_parapet_and_railing(root: bpy.types.Object) -> dict[str, Any]:
    col_air = _get_col(EXT_AIRSIDE_COL_NAME)
    removed = []
    for ob in list(bpy.data.objects):
        if ob.name.startswith(("Airside_SW_Pretil_", "Airside_SW_Coping_", "Airside_SW_Corner_", "Airside_SW_Barandal_Azotea")):
            removed.append(ob.name)
            bpy.data.objects.remove(ob, do_unlink=True)

    m_blue = _mat("Pared_Estuco_Azul_Aviacion")
    m_coping = _mat("Concreto_Alero_Gris_Claro")
    m_rail = _mat("Rojo_Oxido_Metal_2026")

    pretils = [
        ("Airside_SW_Pretil_Lat1",  (-27.42, -27.08, 34.76, 45.25, 3.90, 4.38)),
        ("Airside_SW_Corner_1",     (-27.42, -27.08, 34.42, 34.76, 3.90, 4.38)),
        ("Airside_SW_Pretil_Muro1", (-40.92, -27.42, 34.42, 34.76, 4.05, 4.38)),
        ("Airside_SW_Pretil_Lat2",  (-40.92, -40.58, 32.23, 34.42, 4.05, 4.38)),
        ("Airside_SW_Corner_2",     (-40.92, -40.58, 31.89, 32.23, 3.75, 4.38)),
        ("Airside_SW_Pretil_Muro2", (-52.34, -40.92, 31.89, 32.23, 4.05, 4.38)),
        ("Airside_SW_Pretil_Lat3",  (-52.34, -52.00, 25.35, 31.89, 4.05, 4.38)),
    ]
    for nm, bb in pretils:
        _add_box(col_air, root, nm, bb, m_blue, 1.5)

    copings = [
        ("Airside_SW_Coping_Lat1",  (-27.44, -27.06, 34.40, 45.25, 4.38, 4.45)),
        ("Airside_SW_Coping_Muro1", (-40.94, -27.44, 34.40, 34.78, 4.38, 4.45)),
        ("Airside_SW_Coping_Lat2",  (-40.94, -40.56, 32.25, 34.40, 4.38, 4.45)),
        ("Airside_SW_Coping_Muro2", (-52.36, -40.56, 31.87, 32.25, 4.38, 4.45)),
        ("Airside_SW_Coping_Lat3",  (-52.36, -51.98, 25.35, 31.87, 4.38, 4.45)),
    ]
    for nm, bb in copings:
        _add_box(col_air, root, nm, bb, m_coping, 0.5)

    bm_rail = bmesh.new()

    def _add_bm_box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> None:
        vs = [
            bm_rail.verts.new((x0, y0, z0)), bm_rail.verts.new((x1, y0, z0)),
            bm_rail.verts.new((x1, y1, z0)), bm_rail.verts.new((x0, y1, z0)),
            bm_rail.verts.new((x0, y0, z1)), bm_rail.verts.new((x1, y0, z1)),
            bm_rail.verts.new((x1, y1, z1)), bm_rail.verts.new((x0, y1, z1)),
        ]
        for fv in (
            (vs[0], vs[3], vs[2], vs[1]), (vs[4], vs[5], vs[6], vs[7]),
            (vs[0], vs[1], vs[5], vs[4]), (vs[2], vs[3], vs[7], vs[6]),
            (vs[3], vs[0], vs[4], vs[7]), (vs[1], vs[2], vs[6], vs[5]),
        ):
            bm_rail.faces.new(fv)

    nw_chain = [
        (-27.25, 45.44),  # evita caras coplanares con Airside_Barandal_Azotea (Y=45.45..45.51)
        (-27.25, 34.59),
        (-40.75, 34.59),
        (-40.75, 32.06),
        (-52.17, 32.06),
        (-52.17, 25.35),
    ]
    post_count = 0
    for px, py in nw_chain:
        _add_bm_box(px - 0.02, px + 0.02, py - 0.02, py + 0.02, 4.45, 5.42)
        post_count += 1
    for i in range(len(nw_chain) - 1):
        ax, ay = nw_chain[i]
        bx, by = nw_chain[i + 1]
        seg_len = math.hypot(bx - ax, by - ay)
        n_div = max(1, int(round(seg_len / 2.0)))
        for k in range(1, n_div):
            t = k / float(n_div)
            px = ax + (bx - ax) * t
            py = ay + (by - ay) * t
            _add_bm_box(px - 0.02, px + 0.02, py - 0.02, py + 0.02, 4.45, 5.42)
            post_count += 1
        ry_hi = 45.45 if i == 0 else max(ay, by)
        for rz in (4.76, 5.08, 5.40):
            hz = 0.016
            if abs(ay - by) < 1e-4:
                _add_bm_box(min(ax, bx), max(ax, bx), ay - hz, ay + hz, rz - hz, rz + hz)
            else:
                _add_bm_box(ax - hz, ax + hz, min(ay, by), ry_hi, rz - hz, rz + hz)

    bmesh.ops.recalc_face_normals(bm_rail, faces=bm_rail.faces)
    uv_layer = bm_rail.loops.layers.uv.new("UVMap")
    for f in bm_rail.faces:
        n = f.normal
        anx, any_, anz = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            co = lp.vert.co
            if anz >= anx and anz >= any_:
                u, v = co.x, co.y
            elif anx >= any_:
                u, v = co.y, co.z
            else:
                u, v = co.x, co.z
            lp[uv_layer].uv = (u * 0.5, v * 0.5)

    me_rail = bpy.data.meshes.new("Airside_SW_Barandal_Azotea_m")
    bm_rail.to_mesh(me_rail)
    bm_rail.free()
    me_rail.materials.append(m_rail)
    ob_rail = bpy.data.objects.new("Airside_SW_Barandal_Azotea", me_rail)
    ob_rail.parent = root
    ob_rail.matrix_parent_inverse.identity()
    col_air.objects.link(ob_rail)

    return {"removed_prev": len(removed), "pretils": len(pretils), "copings": len(copings), "posts": post_count, "rail_verts": len(me_rail.vertices)}


def _calibrate_roof_membrane_shader() -> dict[str, Any]:
    """Calibra Membrana_Azotea_Rojo_Terracota_PBR a manto asfáltico terracota mate real (sin carmesí ni brillo plástico)."""
    mat = bpy.data.materials.get("Membrana_Azotea_Rojo_Terracota_PBR")
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return {"ok": False, "reason": "material_missing"}
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return {"ok": False, "reason": "bsdf_missing"}

    # Color terracota solarizado/terroso realista Iter 2 (ajustado tras medicion AgX T4 Iter 1: S=21..28%, V=64%, R/G=1.18..1.26)
    terracotta_lin = (0.185, 0.038, 0.028, 1.0)
    for m_nm, fac in (("Mix (Legacy)", 0.92), ("Mix (Legacy).004", 0.88)):
        mn = nt.nodes.get(m_nm)
        if mn is not None:
            mn.inputs["Fac"].default_value = fac
            mn.inputs["Color2"].default_value = terracotta_lin

    hsv2 = nt.nodes.get("IUAC_LD2_HSV")
    if hsv2 is not None:
        hsv2.inputs["Hue"].default_value = 0.500
        hsv2.inputs["Saturation"].default_value = 1.000
        hsv2.inputs["Value"].default_value = 1.000

    hsv3 = nt.nodes.get("IUAC_LD3_RoofHSV")
    if hsv3 is not None:
        hsv3.inputs["Hue"].default_value = 0.502
        hsv3.inputs["Saturation"].default_value = 0.980
        hsv3.inputs["Value"].default_value = 0.880

    pr = nt.nodes.get("IUAC_LD2_PatchRng")
    if pr is not None:
        pr.inputs["To Max"].default_value = 0.24
    pm = nt.nodes.get("IUAC_LD2_PatchMix")
    if pm is not None:
        if pm.bl_idname == "ShaderNodeMix":
            pm.inputs[7].default_value = (0.105, 0.024, 0.018, 1.0)
        else:
            pm.inputs["Color2"].default_value = (0.105, 0.024, 0.018, 1.0)

    # Mezcla sutil de polvo/salitre mineral blanquecino-grisáceo antes de IUAC_LD2_AOMul (idempotente)
    geom = nt.nodes.get("IUAC_LD2_Geom")
    ao_mul = nt.nodes.get("IUAC_LD2_AOMul")
    if geom is not None and ao_mul is not None:
        dust_ns = nt.nodes.get("IUAC_V13_RoofDustNoise")
        dust_rng = nt.nodes.get("IUAC_V13_RoofDustRng")
        dust_mix = nt.nodes.get("IUAC_V13_RoofDustMix")
        if dust_mix is None:
            bx, by = ao_mul.location.x, ao_mul.location.y
            dust_ns = nt.nodes.new("ShaderNodeTexNoise")
            dust_ns.name = "IUAC_V13_RoofDustNoise"
            dust_ns.location = (bx - 520, by + 260)
            dust_rng = nt.nodes.new("ShaderNodeMapRange")
            dust_rng.name = "IUAC_V13_RoofDustRng"
            dust_rng.clamp = True
            dust_rng.location = (bx - 300, by + 260)
            dust_mix = nt.nodes.new("ShaderNodeMix")
            dust_mix.name = "IUAC_V13_RoofDustMix"
            dust_mix.data_type = "RGBA"
            dust_mix.blend_type = "MIX"
            dust_mix.location = (bx - 110, by + 120)
            src_sock = ao_mul.inputs[6].links[0].from_socket if ao_mul.inputs[6].is_linked else None
            nt.links.new(geom.outputs["Position"], dust_ns.inputs["Vector"])
            nt.links.new(dust_ns.outputs["Fac"], dust_rng.inputs["Value"])
            nt.links.new(dust_rng.outputs["Result"], dust_mix.inputs[0])
            if src_sock is not None:
                nt.links.new(src_sock, dust_mix.inputs[6])
            nt.links.new(dust_mix.outputs[2], ao_mul.inputs[6])
        dust_ns.inputs["Scale"].default_value = 0.38
        dust_ns.inputs["Detail"].default_value = 8.0
        dust_ns.inputs["Roughness"].default_value = 0.68
        dust_rng.inputs["From Min"].default_value = 0.56
        dust_rng.inputs["From Max"].default_value = 0.76
        dust_rng.inputs["To Min"].default_value = 0.0
        dust_rng.inputs["To Max"].default_value = 0.06
        dust_mix.inputs[7].default_value = (0.18, 0.13, 0.11, 1.0)

    # Acabado mate-granular real (eliminar clearcoat y brillo plástico)
    for k in ("Coat Weight", "Coat", "Clearcoat"):
        if k in bsdf.inputs:
            bsdf.inputs[k].default_value = 0.0
            break
    for k in ("Specular IOR Level", "Specular"):
        if k in bsdf.inputs:
            bsdf.inputs[k].default_value = 0.16
            break

    mth = nt.nodes.get("Math")
    if mth is not None and mth.type == "MATH":
        mth.operation = "MULTIPLY_ADD"
        mth.inputs[1].default_value = 0.20
        mth.inputs[2].default_value = 0.74

    rr = nt.nodes.get("IUAC_LD2_RoughRng")
    if rr is not None:
        rr.inputs["To Min"].default_value = 0.76
        rr.inputs["To Max"].default_value = 0.92
    rb = nt.nodes.get("IUAC_LD2_RoughBlend")
    if rb is not None:
        rb.inputs[0].default_value = 0.72

    rw = nt.nodes.get("IUAC_LD2_RoofWave")
    if rw is not None:
        rw.inputs["Scale"].default_value = 1.0
    wb = nt.nodes.get("IUAC_LD2_WaveBump")
    if wb is not None:
        wb.inputs["Strength"].default_value = 0.16
        wb.inputs["Distance"].default_value = 0.015

    return {"ok": True, "iter": 2, "terracotta_lin": terracotta_lin[:3], "hsv3": (0.502, 0.980, 0.880), "rough_range": (0.76, 0.92)}


def _fix_se_alero_parapet_and_railing(root: bpy.types.Object) -> dict[str, Any]:
    """Reconstruye el alero gris SE con altura real de murito (Z=3.85..4.45) y valla roja continua (Z=4.45..5.42)."""
    Ri = root.matrix_world.inverted()
    col_iuac = _get_col("01_Ext_Ala_Derecha_IUAC")
    col_34v = _get_col("Fachada_Este_34v_Modificada")
    m_blue = _mat("Pared_Estuco_Azul_Aviacion")
    m_coping = _mat("Concreto_Alero_Gris_Claro")
    m_roof = _mat("Membrana_Azotea_Rojo_Terracota_PBR")
    m_rail = _mat("Rojo_Oxido_Metal_2026")

    # 1. Muros azules bajo el alero
    _add_box(col_iuac, root, "IUAC_Frente_Muro_EsquinaDer", (24.40, 30.35, 0.00, 0.35, 0.00, 3.85), m_blue, 1.5)
    _add_box(col_34v, root, "IUAC_34v_Muro_u0_u1_Alero", (30.05, 30.35, 0.35, 1.65, 0.00, 4.39), m_blue, 1.5)
    _add_box(col_34v, root, "IUAC_34v_Coping_u0_u1", (30.03, 30.37, 0.35, 6.47, 4.38, 4.45), m_coping, 0.5)

    # 2. Alero gris volado con altura real de murito (Z=3.85..4.45) enrasado a coping u0_u1
    _add_box(col_iuac, root, "IUAC_Alero_Gris_Volado", (24.40, 30.55, -0.58, 0.35, 3.85, 4.45), m_coping, 0.5)
    _add_hollow_parts(
        col_34v, root, "IUAC_SE_Alero_Zocalo_Rojo",
        [
            (24.40, 30.02, 0.35, 0.38, 3.89, 4.05),
            (30.02, 30.05, 0.35, 1.65, 3.89, 4.05),
        ],
        m_roof, uv_tile=0.15,
    )

    # 3. Limpiar tramos bajos obsoletos en IUAC_Barandal_Azotea (X > 24.38) y IUAC_34v_Barandal_Azotea (Y < 1.66)
    def _delete_faces_where(ob_name: str, pred) -> int:
        ob = bpy.data.objects.get(ob_name)
        if ob is None or ob.type != "MESH" or not ob.data:
            return 0
        if ob.data.users > 1:
            ob.data = ob.data.copy()
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        to_b = Ri @ ob.matrix_world
        del_f = [f for f in bm.faces if pred(to_b @ f.calc_center_median())]
        n_del = len(del_f)
        if del_f:
            bmesh.ops.delete(bm, geom=del_f, context="FACES")
            bm.to_mesh(ob.data)
            ob.data.update()
        bm.free()
        return n_del

    del_main = _delete_faces_where("IUAC_Barandal_Azotea", lambda c: c.x > 24.38)
    del_34v = _delete_faces_where("IUAC_34v_Barandal_Azotea", lambda c: c.y < 1.66)

    # 4. Crear barandilla continua limpia IUAC_SE_Alero_Barandal_Azotea a Z=4.45..5.42
    _remove_obj("IUAC_SE_Alero_Barandal_Azotea")
    bm_rail = bmesh.new()

    def _bm_box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> None:
        vs = [
            bm_rail.verts.new((x0, y0, z0)), bm_rail.verts.new((x1, y0, z0)),
            bm_rail.verts.new((x1, y1, z0)), bm_rail.verts.new((x0, y1, z0)),
            bm_rail.verts.new((x0, y0, z1)), bm_rail.verts.new((x1, y0, z1)),
            bm_rail.verts.new((x1, y1, z1)), bm_rail.verts.new((x0, y1, z1)),
        ]
        for fv in (
            (vs[0], vs[3], vs[2], vs[1]), (vs[4], vs[5], vs[6], vs[7]),
            (vs[0], vs[1], vs[5], vs[4]), (vs[2], vs[3], vs[7], vs[6]),
            (vs[3], vs[0], vs[4], vs[7]), (vs[1], vs[2], vs[6], vs[5]),
        ):
            bm_rail.faces.new(fv)

    se_chain = [
        (24.42, 0.15),
        (24.42, -0.45),
        (26.40, -0.45),
        (28.38, -0.45),
        (30.35, -0.45),
        (30.35, 0.35),
        (30.20, 0.35),
        (30.20, 1.68),
    ]
    for px, py in se_chain:
        _bm_box(px - 0.02, px + 0.02, py - 0.02, py + 0.02, 4.45, 5.42)
    for i in range(len(se_chain) - 1):
        ax, ay = se_chain[i]
        bx, by = se_chain[i + 1]
        for rz in (4.76, 5.08, 5.40):
            hz = 0.016
            if abs(ay - by) < 1e-4:
                _bm_box(min(ax, bx) - hz, max(ax, bx) + hz, ay - hz, ay + hz, rz - hz, rz + hz)
            else:
                _bm_box(ax - hz, ax + hz, min(ay, by) - hz, max(ay, by) + hz, rz - hz, rz + hz)

    bmesh.ops.recalc_face_normals(bm_rail, faces=bm_rail.faces)
    _assign_box_uv(bm_rail, uv_tile=0.50)
    me_rail = bpy.data.meshes.new("IUAC_SE_Alero_Barandal_Azotea_m")
    bm_rail.to_mesh(me_rail)
    bm_rail.free()
    me_rail.materials.append(m_rail)
    ob_rail = bpy.data.objects.new("IUAC_SE_Alero_Barandal_Azotea", me_rail)
    ob_rail.parent = root
    ob_rail.matrix_parent_inverse.identity()
    col_34v.objects.link(ob_rail)

    return {"del_main_faces": del_main, "del_34v_faces": del_34v, "se_rail_verts": len(me_rail.vertices), "se_posts": len(se_chain)}


def _add_tilted_slat(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    center: tuple[float, float, float],
    size: tuple[float, float, float],
    rot_x_deg: float,
    mat: bpy.types.Material,
    uv_tile: float = 0.5,
) -> bpy.types.Object:
    _remove_obj(name)
    bm = bmesh.new()
    m = (
        Matrix.Translation(center)
        @ Matrix.Rotation(math.radians(rot_x_deg), 4, "X")
        @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    )
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_box_uv(bm, uv_tile)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    return _link_parent(ob, col, root)


def _add_curved_wall_arc(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    cx: float,
    cy: float,
    r_in: float,
    r_out: float,
    a0_deg: float,
    a1_deg: float,
    z0: float,
    z1: float,
    segs: int,
    mat: bpy.types.Material,
    extra_boxes: list[tuple[float, float, float, float, float, float]] | None = None,
    uv_tile: float = 1.0,
) -> bpy.types.Object:
    _remove_obj(name)
    bm = bmesh.new()
    rings_in_b, rings_in_t, rings_out_b, rings_out_t = [], [], [], []
    for i in range(segs + 1):
        ang = math.radians(a0_deg + (a1_deg - a0_deg) * (i / segs))
        ca, sa = math.cos(ang), math.sin(ang)
        rings_in_b.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, z0)))
        rings_in_t.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, z1)))
        rings_out_b.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, z0)))
        rings_out_t.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, z1)))
    for i in range(segs):
        bm.faces.new((rings_out_b[i], rings_out_b[i + 1], rings_out_t[i + 1], rings_out_t[i]))
        bm.faces.new((rings_in_b[i + 1], rings_in_b[i], rings_in_t[i], rings_in_t[i + 1]))
        bm.faces.new((rings_in_t[i], rings_out_t[i], rings_out_t[i + 1], rings_in_t[i + 1]))
        bm.faces.new((rings_out_b[i], rings_in_b[i], rings_in_b[i + 1], rings_out_b[i + 1]))
    bm.faces.new((rings_in_b[0], rings_out_b[0], rings_out_t[0], rings_in_t[0]))
    bm.faces.new((rings_out_b[segs], rings_in_b[segs], rings_in_t[segs], rings_out_t[segs]))

    if extra_boxes:
        for bx0, bx1, by0, by1, bz0, bz1 in extra_boxes:
            m = Matrix.Translation((0.5 * (bx0 + bx1), 0.5 * (by0 + by1), 0.5 * (bz0 + bz1))) @ Matrix.Diagonal((bx1 - bx0, by1 - by0, bz1 - bz0, 1.0))
            bmesh.ops.create_cube(bm, size=1.0, matrix=m)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_box_uv(bm, uv_tile)
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = False
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    return _link_parent(ob, col, root)


def _add_curved_slab_corridor(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    cx: float,
    cy: float,
    r: float,
    x_e: float,
    y_s: float,
    y_n: float,
    z0: float,
    z1: float,
    segs: int,
    mat: bpy.types.Material,
    top_mat: bpy.types.Material | None = None,
    uv_tile: float = 0.90,
) -> bpy.types.Object:
    _remove_obj(name)
    pts_xy: list[tuple[float, float]] = [
        (x_e, y_s),
        (x_e, y_n),
        (cx - r, y_n),
    ]
    for i in range(segs + 1):
        ang = math.radians(180.0 + 90.0 * (i / segs))
        pts_xy.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    bm = bmesh.new()
    bot_v = [bm.verts.new((x, y, z0)) for x, y in pts_xy]
    top_v = [bm.verts.new((x, y, z1)) for x, y in pts_xy]
    bm.faces.new(list(reversed(bot_v)))
    bm.faces.new(top_v)
    n = len(pts_xy)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot_v[i], bot_v[j], top_v[j], top_v[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    _assign_box_uv(bm, uv_tile)
    if top_mat is not None:
        for f in bm.faces:
            f.material_index = 1 if f.normal.z > 0.7 else 0
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    if top_mat is not None:
        me.materials.append(top_mat)
    ob = bpy.data.objects.new(name, me)
    return _link_parent(ob, col, root)


def _build_seamless_west_curve_shell(
    col: bpy.types.Collection,
    root: bpy.types.Object,
    name: str,
    mat: bpy.types.Material,
    cx: float = -27.20,
    cy: float = 3.29,
    r_in: float = 0.60,
    r_out: float = 0.75,
    x_e: float = -26.48,
    y_door0: float = 3.76,
    y_door1: float = 4.48,
    y_n: float = 4.68,
    z0: float = 4.45,
    z_sill: float = 4.462,
    z_head: float = 6.48,
    z1: float = 8.15,
    segs: int = 24,
    uv_tile: float = 1.5,
) -> bpy.types.Object:
    """Construye el muro curvo exterior azul como una sola malla monolítica soldada (cero costuras)."""
    _remove_obj(name)

    # Perfil continuo 2D ordenado de Este -> arco 24 seg -> Oeste -> Norte (Y=4.68)
    out_pts: list[tuple[float, float]] = [(x_e, cy - r_out)]
    in_pts: list[tuple[float, float]] = [(x_e, cy - r_in)]
    for i in range(segs + 1):
        ang = math.radians(270.0 - 90.0 * (i / segs))  # 270 (-Y) -> 180 (-X)
        ca, sa = math.cos(ang), math.sin(ang)
        out_pts.append((cx + r_out * ca, cy + r_out * sa))
        in_pts.append((cx + r_in * ca, cy + r_in * sa))
    # Recta Oeste dividida exactamente en jambas de puerta Y=3.76 y Y=4.48 (sin T-junctions)
    idx_door_s = len(out_pts)
    out_pts.append((cx - r_out, y_door0))
    in_pts.append((cx - r_in, y_door0))
    idx_door_n = len(out_pts)
    out_pts.append((cx - r_out, y_door1))
    in_pts.append((cx - r_in, y_door1))
    out_pts.append((cx - r_out, y_n))
    in_pts.append((cx - r_in, y_n))

    n = len(out_pts)
    # Longitud de arco acumulada anclada en Y=4.68 para alinear estuco con PA_Bloque_Curvo_Oeste
    arc_out = [0.0] * n
    arc_in = [0.0] * n
    for i in range(1, n):
        arc_out[i] = arc_out[i - 1] + math.hypot(out_pts[i][0] - out_pts[i - 1][0], out_pts[i][1] - out_pts[i - 1][1])
        arc_in[i] = arc_in[i - 1] + math.hypot(in_pts[i][0] - in_pts[i - 1][0], in_pts[i][1] - in_pts[i - 1][1])
    tot_out = arc_out[-1]
    tot_in = arc_in[-1]
    # Coordenada UV U continua en sentido Y (matching box UV y/1.5 en la unión Y=4.68)
    u_out = [(y_n - (tot_out - s)) / uv_tile for s in arc_out]
    u_in = [(y_n - (tot_in - s)) / uv_tile for s in arc_in]

    z_levels = (z0, z_sill, z_head, z1)
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()

    vo = [[bm.verts.new((out_pts[i][0], out_pts[i][1], zl)) for zl in z_levels] for i in range(n)]
    vi = [[bm.verts.new((in_pts[i][0], in_pts[i][1], zl)) for zl in z_levels] for i in range(n)]

    def _uv_quad(verts, uvs):
        f = bm.faces.new(verts)
        for lp, uv in zip(f.loops, uvs):
            lp[uv_l].uv = uv
        return f

    for i in range(n - 1):
        is_door = (i == idx_door_s)
        for kz in range(3):
            if is_door and kz in (0, 1):
                continue
            za, zb = z_levels[kz], z_levels[kz + 1]
            va, vb = za / uv_tile, zb / uv_tile
            # Exterior face
            _uv_quad(
                (vo[i][kz], vo[i + 1][kz], vo[i + 1][kz + 1], vo[i][kz + 1]),
                ((u_out[i], va), (u_out[i + 1], va), (u_out[i + 1], vb), (u_out[i], vb)),
            )
            # Interior face
            _uv_quad(
                (vi[i + 1][kz], vi[i][kz], vi[i][kz + 1], vi[i + 1][kz + 1]),
                ((u_in[i + 1], va), (u_in[i], va), (u_in[i], vb), (u_in[i + 1], vb)),
            )
        # Top cap (Z=8.15)
        _uv_quad(
            (vi[i][3], vo[i][3], vo[i + 1][3], vi[i + 1][3]),
            ((in_pts[i][0] / uv_tile, in_pts[i][1] / uv_tile), (out_pts[i][0] / uv_tile, out_pts[i][1] / uv_tile),
             (out_pts[i + 1][0] / uv_tile, out_pts[i + 1][1] / uv_tile), (in_pts[i + 1][0] / uv_tile, in_pts[i + 1][1] / uv_tile)),
        )
        # Bottom cap (Z=4.45)
        _uv_quad(
            (vo[i][0], vi[i][0], vi[i + 1][0], vo[i + 1][0]),
            ((out_pts[i][0] / uv_tile, out_pts[i][1] / uv_tile), (in_pts[i][0] / uv_tile, in_pts[i][1] / uv_tile),
             (in_pts[i + 1][0] / uv_tile, in_pts[i + 1][1] / uv_tile), (out_pts[i + 1][0] / uv_tile, out_pts[i + 1][1] / uv_tile)),
        )

    # Doorway jambs & lintel reveal (connecting outer X=-27.95 to inner X=-27.80)
    for kz in (0, 1):
        za, zb = z_levels[kz], z_levels[kz + 1]
        va, vb = za / uv_tile, zb / uv_tile
        # South jamb (Y=3.76)
        _uv_quad(
            (vo[idx_door_s][kz], vi[idx_door_s][kz], vi[idx_door_s][kz + 1], vo[idx_door_s][kz + 1]),
            ((out_pts[idx_door_s][0] / uv_tile, va), (in_pts[idx_door_s][0] / uv_tile, va),
             (in_pts[idx_door_s][0] / uv_tile, vb), (out_pts[idx_door_s][0] / uv_tile, vb)),
        )
        # North jamb (Y=4.48)
        _uv_quad(
            (vi[idx_door_n][kz], vo[idx_door_n][kz], vo[idx_door_n][kz + 1], vi[idx_door_n][kz + 1]),
            ((in_pts[idx_door_n][0] / uv_tile, va), (out_pts[idx_door_n][0] / uv_tile, va),
             (out_pts[idx_door_n][0] / uv_tile, vb), (in_pts[idx_door_n][0] / uv_tile, vb)),
        )
    # Lintel underside (Z=6.48) — bottom cap at Z=4.45 already created in main loop
    _uv_quad(
        (vo[idx_door_s][2], vo[idx_door_n][2], vi[idx_door_n][2], vi[idx_door_s][2]),
        ((out_pts[idx_door_s][0] / uv_tile, out_pts[idx_door_s][1] / uv_tile),
         (out_pts[idx_door_n][0] / uv_tile, out_pts[idx_door_n][1] / uv_tile),
         (in_pts[idx_door_n][0] / uv_tile, in_pts[idx_door_n][1] / uv_tile),
         (in_pts[idx_door_s][0] / uv_tile, in_pts[idx_door_s][1] / uv_tile)),
    )
    # East end-cap at X=-26.48 (omit North end-cap at Y=4.68 where it joins PA_Bloque_Curvo_Oeste!)
    for kz in range(3):
        za, zb = z_levels[kz], z_levels[kz + 1]
        va, vb = za / uv_tile, zb / uv_tile
        _uv_quad(
            (vi[0][kz], vo[0][kz], vo[0][kz + 1], vi[0][kz + 1]),
            ((in_pts[0][1] / uv_tile, va), (out_pts[0][1] / uv_tile, va),
             (out_pts[0][1] / uv_tile, vb), (in_pts[0][1] / uv_tile, vb)),
        )

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()

    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    # Compatible Blender 3.6 & 4.5 (no deprecated use_auto_smooth)
    mod = ob.modifiers.new("EdgeSplit_SmoothCurve", "EDGE_SPLIT")
    mod.use_edge_angle = True
    mod.split_angle = math.radians(35.0)
    mod.use_edge_sharp = False
    return _link_parent(ob, col, root)


def _rebuild_west_corridor_curve_and_doors(root: bpy.types.Object) -> None:
    col_baer = _get_col(EXT_BAER_COL_NAME)
    col_rec = _get_col(INT_REC_COL_NAME)

    # 1. Eliminar cubos blancos flotantes sobre la barandilla roja de Guardia
    for ref_nm in ("Guardia_Reflector_1", "Guardia_Reflector_2"):
        _remove_obj(ref_nm)

    # 2. Alinear parapeto superior azul Guardia_Frente_Friso_Sup (Z > 4.45 -> Y <= 0.55)
    friso = bpy.data.objects.get("Guardia_Frente_Friso_Sup")
    if friso is not None and friso.type == "MESH" and friso.data:
        if friso.data.users > 1:
            friso.data = friso.data.copy()
        Ri_f = root.matrix_world.inverted()
        to_b = Ri_f @ friso.matrix_world
        from_b = friso.matrix_world.inverted() @ root.matrix_world
        bm_f = bmesh.new()
        bm_f.from_mesh(friso.data)
        bmesh.ops.transform(bm_f, matrix=to_b, verts=bm_f.verts)
        # Only bisect if vertices span across Z=4.45
        zs_f = [v.co.z for v in bm_f.verts]
        if min(zs_f) < 4.44 and max(zs_f) > 4.46:
            geom_all = list(bm_f.verts) + list(bm_f.edges) + list(bm_f.faces)
            bmesh.ops.bisect_plane(
                bm_f, geom=geom_all, dist=1e-4,
                plane_co=(0.0, 0.0, 4.45), plane_no=(0.0, 0.0, 1.0),
                clear_inner=False, clear_outer=False,
            )
        # Clamp upper parapet (z > 4.44) cleanly to y <= 0.55 matching Guardia_Continuacion_Parapeto
        for v in bm_f.verts:
            if v.co.z > 4.44 and v.co.y > 0.55:
                v.co.y = 0.55
        bmesh.ops.transform(bm_f, matrix=from_b, verts=bm_f.verts)
        bmesh.ops.recalc_face_normals(bm_f, faces=bm_f.faces)
        bm_f.to_mesh(friso.data)
        bm_f.free()
        friso.data.update()

    m_blue = _mat("Pared_Estuco_Azul_Aviacion")
    m_roof = _mat("Membrana_Azotea_Rojo_Terracota_PBR")
    m_gris_int = _mat("Int_Zocalo_Gris_Medio")
    m_wh_int = _mat("Int_Pared_Blanca_Satin")
    m_rod_int = _mat("Int_Rodapie_Negro")
    m_terrazzo = _mat("Int_Terrazzo_PA_Crema")
    m_techo_int = _mat("Int_Techo_Blanco_Mate")
    m_metal_osc = _mat("Int_Metal_Oscuro")
    m_inox = _mat("Int_Acero_Inox")
    m_bano_door = _mat("Int_Puerta_Gris_Claro")
    m_bano_frame = _mat("Int_Puerta_Gris_Oscuro")
    m_puerta_gris = bpy.data.materials.get("M1_Puerta_Ext_Gris")
    if m_puerta_gris is None:
        m_puerta_gris = bpy.data.materials.new("M1_Puerta_Ext_Gris")
        m_puerta_gris.use_nodes = True
    bsdf_pg = next((n for n in m_puerta_gris.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf_pg is not None:
        bsdf_pg.inputs["Base Color"].default_value = (0.34, 0.36, 0.38, 1.0)
        bsdf_pg.inputs["Metallic"].default_value = 0.35
        bsdf_pg.inputs["Roughness"].default_value = 0.45

    cx, cy = -27.20, 3.29
    r_in, r_out = 0.60, 0.75

    # Terraza roja unificada bajo la esquina SO despejada (cero costura azul ni triángulo oscuro)
    _remove_obj("PA_Oeste_Terraza_Esquina_Arco")
    _add_box(col_baer, root, "PA_Oeste_Terraza_Bajo_Curva", (-27.95, -26.50, 0.52, 3.29, 4.38, 4.455), m_blue, 1.5, top_mat=m_roof)
    # Remate de manto rojo tras adelgazar Guardia_Frente_Friso_Sup a Y=0.55
    _add_box(col_baer, root, "PA_Oeste_Terraza_Guardia_Fill", (-40.22, -28.38, 0.54, 1.10, 4.38, 4.455), m_blue, 1.5, top_mat=m_roof)

    # Muro exterior curvo azul monolítico soldado (24 segs, Z=4.45..8.15, cero costuras ni solapes!)
    _build_seamless_west_curve_shell(
        col_baer, root, "PA_Oeste_Curva_Ext_Azul", m_blue,
        cx=cx, cy=cy, r_in=r_in, r_out=r_out, x_e=-26.48,
        y_door0=3.76, y_door1=4.48, y_n=4.68,
        z0=4.45, z_sill=4.462, z_head=6.48, z1=8.15, segs=24, uv_tile=1.5,
    )
    # Techo separado remetido 2 cm dentro del perímetro exterior (elimina costura horizontal de cubierta)
    _add_curved_slab_corridor(
        col_baer, root, "Techo_PA_Oeste_Curva",
        cx, cy, r_out - 0.02, -26.50, 2.56, 4.66, 8.11, 8.152, 24, m_blue, top_mat=m_roof, uv_tile=1.5,
    )

    # Piso y techo del pasillo Int3B recortados exactamente a la curva interior
    _add_curved_slab_corridor(
        col_rec, root, "Int3B_Pasillo_Piso",
        cx, cy, r_in, -6.00, 2.68, 4.55, 4.38, 4.46, 16, m_terrazzo, uv_tile=0.90,
    )
    _add_curved_slab_corridor(
        col_rec, root, "Int3B_Pasillo_Techo",
        cx, cy, r_in, -6.00, 2.68, 4.55, 8.06, 8.14, 16, m_techo_int, uv_tile=1.0,
    )

    # Revestimiento interior curvo (1.5 cm dentro de R_in=0.60 m -> cero fuga azul)
    _add_curved_wall_arc(col_rec, root, "M1_Int3B_Corner_Fillet_SW_Gris", cx, cy, 0.585, 0.600, 180.0, 270.0, 4.45, 6.05, 16, m_gris_int, uv_tile=1.0)
    _add_curved_wall_arc(col_rec, root, "M1_Int3B_Corner_Fillet_SW_Blanco", cx, cy, 0.585, 0.600, 180.0, 270.0, 6.05, 8.08, 16, m_wh_int, uv_tile=1.0)
    _add_curved_wall_arc(col_rec, root, "M1_Int3B_Corner_Fillet_SW_Rodapie", cx, cy, 0.573, 0.585, 180.0, 270.0, 4.46, 4.54, 16, m_rod_int, uv_tile=0.5)

    # Muro Sur del pasillo Oeste — purgar en bpy.data.objects para eliminar restos en otras colecciones (ej. M1_Empalmes_y_Huecos)
    for ob in list(bpy.data.objects):
        if ob.name.startswith(("M1_Int3B_MuroS_", "M1_Int3B_MuroO_", "M1_Int3B_Puerta_Ext_Gris_", "Int3B_Puerta_Bano_", "Int3B_Bano_Celosia_")):
            _remove_obj(ob)

    _add_box(col_rec, root, "M1_Int3B_MuroS_West_Gris", (-27.20, -25.85, 2.60, 2.69, 4.45, 6.05), m_gris_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroS_West_Blanco", (-27.20, -25.85, 2.60, 2.69, 6.05, 8.08), m_wh_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroS_West_Rodapie", (-27.20, -25.85, 2.69, 2.71, 4.46, 4.54), m_rod_int, 0.5)
    _add_box(col_rec, root, "M1_Int3B_MuroS_JefHeader_Blanco", (-25.85, -25.00, 2.60, 2.69, 6.52, 8.08), m_wh_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroS_Mid_Gris", (-25.00, -22.24, 2.60, 2.69, 4.45, 6.05), m_gris_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroS_Mid_Blanco", (-25.00, -22.24, 2.60, 2.69, 6.05, 8.08), m_wh_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroS_Mid_Rodapie", (-25.00, -22.24, 2.69, 2.71, 4.46, 4.54), m_rod_int, 0.5)
    _add_box(col_rec, root, "M1_Int3B_MuroS_BanoSill_Blanco", (-22.24, -21.52, 2.60, 2.69, 6.50, 6.68), m_wh_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroS_BanoTransom_Blanco", (-22.24, -21.52, 2.60, 2.69, 7.20, 8.08), m_wh_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroS_BanoJoin_Gris", (-21.52, -21.48, 2.60, 2.69, 4.45, 6.05), m_gris_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroS_BanoJoin_Blanco", (-21.52, -21.48, 2.60, 2.69, 6.05, 8.08), m_wh_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroS_BanoJoin_Rodapie", (-21.52, -21.48, 2.69, 2.71, 4.46, 4.54), m_rod_int, 0.5)

    # Revestimiento interior muro Oeste (alrededor puerta metálica gris Y[3.76, 4.48])
    _add_box(col_rec, root, "M1_Int3B_MuroO_S_Gris", (-27.80, -27.785, 3.29, 3.76, 4.45, 6.05), m_gris_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroO_S_Blanco", (-27.80, -27.785, 3.29, 3.76, 6.05, 8.08), m_wh_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroO_S_Rodapie", (-27.785, -27.770, 3.29, 3.76, 4.46, 4.54), m_rod_int, 0.5)
    _add_box(col_rec, root, "M1_Int3B_MuroO_Dintel_Blanco", (-27.80, -27.785, 3.76, 4.48, 6.48, 8.08), m_wh_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroO_N_Gris", (-27.80, -27.785, 4.48, 4.55, 4.45, 6.05), m_gris_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroO_N_Blanco", (-27.80, -27.785, 4.48, 4.55, 6.05, 8.08), m_wh_int, 1.0)
    _add_box(col_rec, root, "M1_Int3B_MuroO_N_Rodapie", (-27.785, -27.770, 4.48, 4.55, 4.46, 4.54), m_rod_int, 0.5)

    # Centrar letrero SALIDA sobre nueva puerta Y[3.76, 4.48] (centro Y=4.12)
    ex_caja = _obj_local_bbox_center(bpy.data.objects.get("M1_Int3B_Exit_Sign_Caja"), root)
    if ex_caja is not None:
        dy_ex = 4.12 - ex_caja[1]
        dz_ex = 6.69 - ex_caja[2]
        if abs(dy_ex) > 0.005 or abs(dz_ex) > 0.005:
            _translate_obj_local(bpy.data.objects.get("M1_Int3B_Exit_Sign_Caja"), root, dy=dy_ex, dz=dz_ex)
            _translate_obj_local(bpy.data.objects.get("M1_Int3B_Exit_Sign_Cara"), root, dy=dy_ex, dz=dz_ex)

    # Puerta metálica gris angosta empotrada dentro del muro X[-27.95, -27.80], Y[3.76, 4.48]
    _add_box(col_rec, root, "M1_Int3B_Puerta_Ext_Gris_Marco_S", (-27.95, -27.80, 3.76, 3.80, 4.462, 6.48), m_metal_osc, 0.5)
    _add_box(col_rec, root, "M1_Int3B_Puerta_Ext_Gris_Marco_N", (-27.95, -27.80, 4.44, 4.48, 4.462, 6.48), m_metal_osc, 0.5)
    _add_box(col_rec, root, "M1_Int3B_Puerta_Ext_Gris_Marco_T", (-27.95, -27.80, 3.76, 4.48, 6.44, 6.48), m_metal_osc, 0.5)
    _add_box(col_rec, root, "M1_Int3B_Puerta_Ext_Gris_Umbral", (-27.95, -27.80, 3.76, 4.48, 4.455, 4.472), m_metal_osc, 0.5)
    _add_box(col_rec, root, "M1_Int3B_Puerta_Ext_Gris_Hoja", (-27.91, -27.85, 3.80, 4.44, 4.472, 6.44), m_puerta_gris, 1.0)
    _add_cyl(col_rec, root, "M1_Int3B_Puerta_Ext_Gris_Manilla_Int_Eje", (-27.85, 3.88, 5.45), (-27.815, 3.88, 5.45), 0.015, m_inox, 12)
    _add_box(col_rec, root, "M1_Int3B_Puerta_Ext_Gris_Manilla_Int", (-27.825, -27.812, 3.88, 3.98, 5.44, 5.46), m_inox, 0.5)
    _add_cyl(col_rec, root, "M1_Int3B_Puerta_Ext_Gris_Manilla_Ext_Eje", (-27.945, 3.88, 5.45), (-27.91, 3.88, 5.45), 0.015, m_inox, 12)
    _add_box(col_rec, root, "M1_Int3B_Puerta_Ext_Gris_Manilla_Ext", (-27.945, -27.932, 3.88, 3.98, 5.44, 5.46), m_inox, 0.5)

    # Puerta Baño NE angosta (0.72 m, X[-22.24, -21.52]) con rejillas detalladas (foto 023)
    _add_box(col_rec, root, "Int3B_Puerta_Bano_Marco_L", (-22.28, -22.24, 2.64, 2.72, 4.46, 6.50), m_bano_frame, 0.5)
    _add_box(col_rec, root, "Int3B_Puerta_Bano_Marco_R", (-21.52, -21.48, 2.64, 2.72, 4.46, 6.50), m_bano_frame, 0.5)
    _add_box(col_rec, root, "Int3B_Puerta_Bano_Marco_T", (-22.24, -21.52, 2.64, 2.72, 6.45, 6.50), m_bano_frame, 0.5)
    _add_box(col_rec, root, "Int3B_Puerta_Bano_Hoja", (-22.24, -21.52, 2.66, 2.70, 4.462, 6.45), m_bano_door, 1.0)

    # Rejilla inferior ventilación en la hoja (0.48 x 0.14 m, marco + fondo negro mate + 5 lamas 42° con ranuras nítidas)
    m_rej_dark = bpy.data.materials.get("Int_Rejilla_Sombra_Oscura")
    if m_rej_dark is None:
        m_rej_dark = bpy.data.materials.new("Int_Rejilla_Sombra_Oscura")
        m_rej_dark.use_nodes = True
    bsdf_rd = next((n for n in m_rej_dark.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf_rd is not None:
        bsdf_rd.inputs["Base Color"].default_value = (0.015, 0.015, 0.018, 1.0)
        bsdf_rd.inputs["Roughness"].default_value = 0.95
        if "Specular" in bsdf_rd.inputs:
            bsdf_rd.inputs["Specular"].default_value = 0.05
        elif "Specular IOR Level" in bsdf_rd.inputs:
            bsdf_rd.inputs["Specular IOR Level"].default_value = 0.05

    _add_hollow_parts(
        col_rec, root, "Int3B_Puerta_Bano_Rejilla_Marco",
        [
            (-22.12, -21.64, 2.652, 2.708, 4.62, 4.636),
            (-22.12, -21.64, 2.652, 2.708, 4.744, 4.76),
            (-22.12, -22.104, 2.652, 2.708, 4.636, 4.744),
            (-21.656, -21.64, 2.652, 2.708, 4.636, 4.744),
        ],
        m_bano_door, uv_tile=0.5,
    )
    _add_box(col_rec, root, "Int3B_Puerta_Bano_Rejilla_Fondo", (-22.104, -21.656, 2.658, 2.702, 4.636, 4.744), m_rej_dark, 0.5)
    for ri in range(5):
        rz_c = 4.648 + ri * ((4.732 - 4.648) / 4.0)
        _add_tilted_slat(col_rec, root, f"Int3B_Puerta_Bano_Rejilla_Lama_{ri}", (-21.88, 2.706, rz_c), (0.448, 0.016, 0.005), 42.0, m_bano_door, 0.5)
        _add_tilted_slat(col_rec, root, f"Int3B_Puerta_Bano_Rejilla_Lama_In_{ri}", (-21.88, 2.654, rz_c), (0.448, 0.016, 0.005), -42.0, m_bano_door, 0.5)

    # Centrar conduit Int3B_Bano_Conduit_T sobre la celosía (X=-21.88, Z_min>=7.28)
    cond_b = bpy.data.objects.get("Int3B_Bano_Conduit_T")
    if cond_b and cond_b.type == "MESH":
        Ri_c = root.matrix_world.inverted()
        pts_cb = [Ri_c @ (cond_b.matrix_world @ v.co) for v in cond_b.data.vertices]
        dc_x = -21.88 - 0.5 * (min(p.x for p in pts_cb) + max(p.x for p in pts_cb))
        dc_z = max(0.0, 7.28 - min(p.z for p in pts_cb))
        if abs(dc_x) > 0.005 or abs(dc_z) > 0.005:
            _translate_obj_local(cond_b, root, dx=dc_x, dz=dc_z)

    # Pomo redondo y placa en lado Oeste (derecha mirando hacia el Sur desde pasillo, fiel a foto 023)
    _add_box(col_rec, root, "Int3B_Puerta_Bano_Manilla_Placa", (-22.20, -22.13, 2.70, 2.712, 5.36, 5.56), m_inox, 0.5)
    _add_cyl(col_rec, root, "Int3B_Puerta_Bano_Manilla", (-22.165, 2.71, 5.46), (-22.165, 2.752, 5.46), 0.026, m_inox, 16)

    cart_b = bpy.data.objects.get("Int3B_Cartel_Bano")
    if cart_b and cart_b.type == "MESH":
        cb_c = _obj_local_bbox_center(cart_b, root)
        if cb_c is not None:
            dx_cb = -21.88 - cb_c[0]
            dy_cb = 2.706 - cb_c[1]
            if abs(dx_cb) > 0.004 or abs(dy_cb) > 0.004:
                _translate_obj_local(cart_b, root, dx=dx_cb, dy=dy_cb)

    # Rejilla superior celosía empotrada (Z[6.68, 7.20], derrames profundos + marco oscuro + 7 lamas inclinadas 35°)
    _add_box(col_rec, root, "Int3B_Bano_Celosia_Derr_B", (-22.29, -21.47, 2.56, 2.71, 6.64, 6.68), m_wh_int, 1.0)
    _add_box(col_rec, root, "Int3B_Bano_Celosia_Derr_T", (-22.29, -21.47, 2.56, 2.71, 7.20, 7.24), m_wh_int, 1.0)
    _add_box(col_rec, root, "Int3B_Bano_Celosia_Derr_L", (-22.29, -22.24, 2.56, 2.71, 6.68, 7.20), m_wh_int, 1.0)
    _add_box(col_rec, root, "Int3B_Bano_Celosia_Derr_R", (-21.52, -21.47, 2.56, 2.71, 6.68, 7.20), m_wh_int, 1.0)
    _add_hollow_parts(
        col_rec, root, "Int3B_Bano_Celosia_Marco",
        [
            (-22.24, -21.52, 2.61, 2.66, 6.68, 6.71),
            (-22.24, -21.52, 2.61, 2.66, 7.17, 7.20),
            (-22.24, -22.21, 2.61, 2.66, 6.71, 7.17),
            (-21.55, -21.52, 2.61, 2.66, 6.71, 7.17),
        ],
        m_metal_osc, uv_tile=0.5,
    )
    for li in range(7):
        lz_c = 6.72 + li * ((7.16 - 6.72) / 6.0)
        _add_tilted_slat(col_rec, root, f"Int3B_Bano_Celosia_Lama_{li}", (-21.88, 2.635, lz_c), (0.66, 0.048, 0.008), 35.0, m_bano_frame, 0.5)


def _run_assertions(root: bpy.types.Object) -> dict[str, Any]:
    bpy.context.view_layer.update()
    Ri = root.matrix_world.inverted()
    deps = bpy.context.evaluated_depsgraph_get()

    unpacked = [im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None]
    neg_scale = [o.name for o in bpy.data.objects if o.type == "MESH" and (o.scale.x < 0 or o.scale.y < 0 or o.scale.z < 0)]

    # Raycast desde arriba en cada sala comprobando altura de techo / piso (sin bloqueos raros)
    probes = [
        ("Alfa_Centro", -18.0, 0.2, 6.2),
        ("PasAB_Centro", -14.0, 0.2, 6.2),
        ("Bravo_Centro", -9.6, 0.2, 6.2),
        ("Jefatura_Centro", -25.10, 1.2, 6.2),
        ("Bano_Centro", -22.40, 1.2, 6.2),
        ("Bano_Ducha_Centro", -23.09, 1.96, 6.2),
        ("Charlie_Centro", 1.2, 7.00, 6.2),
        ("Eco_Este_Centro", -9.8, 28.0, 6.2),
        ("Eco_Oeste_Centro", -16.6, 28.0, 6.2),
    ]
    probe_hits = {}
    R = root.matrix_world
    for label, lx, ly, lz in probes:
        ok, loc_w, _, _, hit_obj, _ = bpy.context.scene.ray_cast(deps, R @ Vector((lx, ly, lz)), R.to_3x3() @ Vector((0, 0, -1)), distance=3.0)
        z_hit = round((Ri @ loc_w).z, 3) if ok else None
        probe_hits[label] = {"hit": hit_obj.name if hit_obj else None, "z": z_hit}

    # Verificar que no haya estuco azul visible en muros interiores mirando desde centro de cada sala
    blue_leaks = []
    for label, lx, ly, lz, dirs in [
        ("Alfa", -18.0, 0.2, 5.8, ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))),
        ("Bravo", -9.6, 0.2, 5.8, ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))),
        ("Charlie", 1.2, 7.00, 5.8, ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))),
        ("Eco", -9.8, 28.0, 5.8, ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))),
        ("Jefatura", -25.10, 1.2, 5.8, ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))),
        ("Jefatura_Left", -26.0, 1.2, 5.9, ((0, -1, 0),)),
        ("Bano", -22.40, 1.2, 5.8, ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))),
        ("Bano_Ducha", -23.09, 1.96, 5.8, ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))),
    ]:
        for d in dirs:
            ok, loc_w, _, fi, hit_obj, _ = bpy.context.scene.ray_cast(deps, R @ Vector((lx, ly, lz)), (R.to_3x3() @ Vector(d)).normalized(), distance=12.0)
            if ok and hit_obj and hit_obj.type == "MESH" and fi < len(hit_obj.data.polygons):
                mi = hit_obj.data.polygons[fi].material_index
                mat = hit_obj.data.materials[mi] if mi < len(hit_obj.data.materials) else None
                if mat and mat.name == "Pared_Estuco_Azul_Aviacion":
                    blue_leaks.append((label, d, hit_obj.name))

    # Raycast vertical hacia arriba en Eco_Este y Jefatura para verificar techos despejados
    eco_up_ok, eco_up_w, _, _, eco_up_obj, _ = bpy.context.scene.ray_cast(deps, R @ Vector((-9.8, 28.0, 5.8)), (R.to_3x3() @ Vector((0, 0, 1))).normalized(), distance=3.0)
    eco_ceil_hit = {
        "hit": eco_up_obj.name if eco_up_obj else None,
        "z": round((Ri @ eco_up_w).z, 3) if eco_up_ok else None,
    }
    jef_up_ok, jef_up_w, _, _, jef_up_obj, _ = bpy.context.scene.ray_cast(deps, R @ Vector((-25.10, 1.21, 5.8)), (R.to_3x3() @ Vector((0, 0, 1))).normalized(), distance=3.0)
    jef_ceil_hit = {
        "hit": jef_up_obj.name if jef_up_obj else None,
        "z": round((Ri @ jef_up_w).z, 3) if jef_up_ok else None,
    }
    jef_sight_ok, jef_sight_w, _, _, jef_sight_obj, _ = bpy.context.scene.ray_cast(
        deps,
        R @ Vector((-25.42, 2.40, 6.00)),
        (R @ Vector((-24.80, -0.10, 6.00)) - R @ Vector((-25.42, 2.40, 6.00))).normalized(),
        distance=4.0,
    )
    jef_sight_hit = {
        "hit": jef_sight_obj.name if jef_sight_obj else None,
        "local": [round(c, 3) for c in (Ri @ jef_sight_w)] if jef_sight_ok else None,
    }
    charlie_grid_exists = bpy.data.objects.get("Techo_cl_PA4_Charlie_Grid") is not None
    chr_up_ok, chr_up_w, _, _, chr_up_obj, _ = bpy.context.scene.ray_cast(deps, R @ Vector((1.2, 7.00, 5.8)), (R.to_3x3() @ Vector((0, 0, 1))).normalized(), distance=3.0)
    charlie_ceil_hit = {
        "hit": chr_up_obj.name if chr_up_obj else None,
        "z": round((Ri @ chr_up_w).z, 3) if chr_up_ok else None,
    }
    cart_c = _obj_local_bbox_center(bpy.data.objects.get("Bano_Cartel_Danado"), root)
    bano_danado_x = round(cart_c[0], 3) if cart_c else None

    bw_ok, bw_w, _, _, bw_obj, _ = bpy.context.scene.ray_cast(
        deps, R @ Vector((-22.98, 0.50, 6.70)), (R.to_3x3() @ Vector((0, -1, 0))).normalized(), distance=2.0
    )
    bano_win_hit = {
        "hit": bw_obj.name if bw_obj else None,
        "y": round((Ri @ bw_w).y, 3) if bw_ok else None,
    }
    jw_ok, jw_w, _, _, jw_obj, _ = bpy.context.scene.ray_cast(
        deps, R @ Vector((-24.85, 0.50, 6.70)), (R.to_3x3() @ Vector((0, -1, 0))).normalized(), distance=2.0
    )
    jef_win_hit = {
        "hit": jw_obj.name if jw_obj else None,
        "y": round((Ri @ jw_w).y, 3) if jw_ok else None,
    }

    mat_pa_floor = bpy.data.materials.get("PA_Piso_Ceramica_Aula_BK")
    clean_pa_floor_ok = False
    if mat_pa_floor and mat_pa_floor.use_nodes and mat_pa_floor.node_tree:
        nt_f = mat_pa_floor.node_tree
        has_ramp = nt_f.nodes.get("IUAC_PA_CleanCeramic_Ramp") is not None
        has_brick = nt_f.nodes.get("IUAC_LD3_FloorBrick") is not None
        has_old_tex = any(n.type == "TEX_IMAGE" and n.image and "floor_tiles_02" in n.image.name for n in nt_f.nodes)
        out_f = next((n for n in nt_f.nodes if n.type == "OUTPUT_MATERIAL"), None)
        has_disp = bool(out_f and out_f.inputs["Displacement"].is_linked)
        clean_pa_floor_ok = has_ramp and has_brick and (not has_old_tex) and (not has_disp)

    # Raycasts bidireccionales Eco <-> VestN por la nueva puerta en Y[27.25, 28.45]
    e2v_ok, e2v_w, _, _, e2v_obj, _ = bpy.context.scene.ray_cast(deps, R @ Vector((-6.60, 27.85, 5.5)), (R.to_3x3() @ Vector((1, 0, 0))).normalized(), distance=2.0)
    v2e_ok, v2e_w, _, _, v2e_obj, _ = bpy.context.scene.ray_cast(deps, R @ Vector((-5.20, 27.85, 5.5)), (R.to_3x3() @ Vector((-1, 0, 0))).normalized(), distance=2.0)
    eco_vestn_door = {
        "eco_to_vestn": {"hit": e2v_obj.name if e2v_obj else None, "x": round((Ri @ e2v_w).x, 3) if e2v_ok else None},
        "vestn_to_eco": {"hit": v2e_obj.name if v2e_obj else None, "x": round((Ri @ v2e_w).x, 3) if v2e_ok else None},
    }

    return {
        "unpacked_count": len(unpacked),
        "unpacked_sample": unpacked[:10],
        "negative_scale_count": len(neg_scale),
        "probe_hits": probe_hits,
        "eco_ceil_hit": eco_ceil_hit,
        "jef_ceil_hit": jef_ceil_hit,
        "jef_sight_hit": jef_sight_hit,
        "charlie_grid_exists": charlie_grid_exists,
        "charlie_ceil_hit": charlie_ceil_hit,
        "bano_danado_x": bano_danado_x,
        "bano_win_hit": bano_win_hit,
        "jef_win_hit": jef_win_hit,
        "clean_pa_floor_ok": clean_pa_floor_ok,
        "eco_vestn_door": eco_vestn_door,
        "blue_leaks": blue_leaks,
    }


def main() -> int:
    t0 = time.time()
    args = _parse_args()
    root = bpy.data.objects.get(ROOT_NAME)
    assert root is not None, f"Falta {ROOT_NAME}"
    col_pa = _get_col(PA_COL_NAME)

    report: dict[str, Any] = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "blender": bpy.app.version_string}
    report["exterior"] = _build_exterior_pa1_pa2_pa4_pa6(root)
    report["alfa"] = _rebuild_alfa(col_pa, root)
    report["pasab"] = _rebuild_pasab(col_pa, root)
    report["bravo"] = _rebuild_bravo(col_pa, root)
    report["pa2"] = _rebuild_pa2_jef_bano(col_pa, root)
    report["charlie"] = _rebuild_charlie(col_pa, root)
    report["eco"] = _rebuild_eco(col_pa, root)
    report["delta_desks"] = _reorder_delta_desks(col_pa, root)
    report["nw_roof_perim"] = _build_nw_roof_parapet_and_railing(root)
    report["se_alero_fix"] = _fix_se_alero_parapet_and_railing(root)
    report["roof_calibration"] = _calibrate_roof_membrane_shader()
    _ensure_curtain_cloth_shader()
    report["curtain_shader"] = "PA_Cortina_Azul_Rey_DrapedCloth"
    report["floor_tile_mats_aligned"] = _fix_all_floor_tile_orientations(root)
    report["clean_pa_floor_shader"] = _build_clean_pa_ceramic_floor_shader(root)
    report["assertions"] = _run_assertions(root)

    if not args.no_save:
        bpy.ops.file.pack_all()
        out_path = Path(args.output) if args.output else Path(bpy.data.filepath)
        tmp_path = out_path.with_suffix(".tmp.blend")
        if tmp_path.exists():
            tmp_path.unlink()
        bpy.ops.wm.save_as_mainfile(filepath=str(tmp_path), compress=True)
        os.replace(tmp_path, out_path)
        report["saved_to"] = str(out_path)
        report["saved_size_bytes"] = out_path.stat().st_size

    report["elapsed_s"] = round(time.time() - t0, 2)
    if args.report_json:
        rp = Path(args.report_json)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("[PA_1A1_DONE]", json.dumps(report, ensure_ascii=False), flush=True)
    assert report["assertions"]["unpacked_count"] == 0, f"Unpacked images: {report['assertions']['unpacked_sample']}"
    assert len(report["assertions"]["blue_leaks"]) == 0, f"Blue stucco leaks inside PA: {report['assertions']['blue_leaks']}"
    eco_cz = report["assertions"]["eco_ceil_hit"]["z"]
    assert eco_cz is not None and eco_cz >= 7.24, f"Eco ceiling blocked: {report['assertions']['eco_ceil_hit']}"
    jef_cz = report["assertions"]["jef_ceil_hit"]["z"]
    assert jef_cz is not None and jef_cz >= 7.02, f"Jefatura ceiling blocked: {report['assertions']['jef_ceil_hit']}"
    jef_sh = report["assertions"]["jef_sight_hit"]
    assert jef_sh["hit"] and jef_sh["hit"].startswith(("PA2_Jef_Muro_S", "PA2_Jef_Pizarra")), f"Jefatura sightline blocked: {jef_sh}"
    assert not report["assertions"]["charlie_grid_exists"], "Charlie ceiling grid must not exist"
    chr_ch = report["assertions"]["charlie_ceil_hit"]
    assert chr_ch["hit"] == "Techo_cl_PA4_Charlie_Losa" and (chr_ch["z"] or 0.0) >= 7.10, f"Charlie smooth ceiling mismatch: {chr_ch}"
    bdx = report["assertions"]["bano_danado_x"]
    assert bdx is not None and abs(bdx - (-22.42)) < 0.02, f"Bano Danado sign off-center: {bdx}"
    assert report["charlie"]["clear_m"][1] == 4.05, f"Charlie clear width mismatch: {report['charlie']['clear_m']}"
    assert 2.25 <= report["pa2"]["bano_clear_m"][0] <= 2.60, f"Bano clear width mismatch: {report['pa2']['bano_clear_m']}"
    assert 2.25 <= report["pa2"]["jefatura_clear_m"][0] <= 2.60, f"Jefatura clear width mismatch: {report['pa2']['jefatura_clear_m']}"
    assert report["pa2"]["shared_wall_m"] <= 0.15, f"Jefatura and Bano not attached: {report['pa2']}"
    for w_ext in ("PA_Ventana_Jefatura_1_Vidrio", "PA_Ventana_Jefatura_2_Vidrio"):
        wo = bpy.data.objects.get(w_ext)
        assert wo is not None and (not wo.hide_render), f"Missing or hidden PA2 exterior window: {w_ext}"
    esp = bpy.data.objects.get("PA_Espina_Central")
    assert esp is not None and esp.type == "MESH" and esp.data.vertices, "Missing PA_Espina_Central"
    esp_pts = [(root.matrix_world.inverted() @ (esp.matrix_world @ v.co)) for v in esp.data.vertices]
    assert min(p.x for p in esp_pts) <= -6.15 and max(p.x for p in esp_pts) >= -0.30, "PA_Espina_Central X span wrong"
    assert min(p.y for p in esp_pts) <= 0.02 and max(p.y for p in esp_pts) >= 8.38, "PA_Espina_Central Y span wrong"
    assert max(p.z for p in esp_pts) >= 9.18, "PA_Espina_Central Z roof slab missing"
    for dnm in ("PasAB_Puerta_Alfa_Hoja", "PasAB_Puerta_Bravo_Hoja"):
        dob = bpy.data.objects.get(dnm)
        assert dob is not None and dob.type == "MESH", f"Missing door leaf: {dnm}"
        ys_d = [(root.matrix_world.inverted() @ (dob.matrix_world @ Vector(c))).y for c in dob.bound_box]
        assert abs((max(ys_d) - min(ys_d)) - 0.90) < 0.02, f"Door {dnm} Y-span != 0.90 m: {max(ys_d)-min(ys_d):.3f}"
    removed_pasab = [
        o.name for o in bpy.data.objects
        if o.name.startswith(("PA1_PasAB_Cartelera_IUAC", "PA1_PasAB_Pizarra_Tripode", "PA1_PasAB_TripLeg_", "PA1_PasAB_Vent_"))
    ]
    assert not removed_pasab, f"Removed PasAB objects still exist: {removed_pasab}"
    removed_alfa_atril = [o.name for o in bpy.data.objects if o.name.startswith("PA1_Alfa_Atril_")]
    assert not removed_alfa_atril, f"Removed Alfa atril objects still exist: {removed_alfa_atril}"
    assert bpy.data.objects.get("PA1_Alfa_Pupitre_17") is None, "PA1_Alfa_Pupitre_17 must be removed"
    assert bpy.data.objects.get("Bravo_Pupitre_17") is None and bpy.data.objects.get("Bravo_Pupitre_18") is None, "Bravo_Pupitre_17/18 must be removed"
    assert all(bpy.data.objects.get(f"Eco_Pupitre_A_{i:02d}") is not None for i in range(1, 13)), "Eco_Pupitre_A_01..12 must all exist"
    assert report["delta_desks"]["desks"] == 11, f"Delta desks count mismatch: {report['delta_desks']}"
    assert not [o.name for o in bpy.data.objects if o.name.startswith("PA5B_Delta_Carta_")], "Delta carta/cartelera still exists"
    for rnm in ("Airside_SW_Barandal_Azotea", "IUAC_34v_Barandal_Azotea", "IUAC_SE_Alero_Barandal_Azotea"):
        rob = bpy.data.objects.get(rnm)
        assert rob is not None and rob.type == "MESH" and len(rob.data.vertices) > 100, f"Missing or tiny roof railing: {rnm}"
    for ep_nm in ("Eco_PA6_Lapicero", "Eco_PA6_Carpeta_Doc"):
        ep = bpy.data.objects.get(ep_nm)
        assert ep is not None and (root.matrix_world.inverted() @ ep.matrix_world.translation).y < 26.75, f"{ep_nm} still floating off desk"
    assert report["assertions"]["clean_pa_floor_ok"], "Clean PA ceramic floor shader check failed"
    bwh = report["assertions"]["bano_win_hit"]
    assert bwh["hit"] and bwh["hit"] in ("PA2_Bano_Cortina_Sur", "PA_Ventana_Jefatura_1_Vidrio"), f"Bano window blocked: {bwh}"
    jwh = report["assertions"]["jef_win_hit"]
    assert jwh["hit"] and jwh["hit"] == "PA_Ventana_Jefatura_2_Vidrio", f"Jefatura window blocked: {jwh}"
    e2v = report["assertions"]["eco_vestn_door"]["eco_to_vestn"]
    v2e = report["assertions"]["eco_vestn_door"]["vestn_to_eco"]
    assert e2v["hit"] and e2v["hit"].startswith("Eco_PuertaEste_") and abs((e2v["x"] or 0.0) - (-6.10)) < 0.05, f"Eco->VestN blocked: {e2v}"
    assert v2e["hit"] and v2e["hit"].startswith("Eco_PuertaEste_") and abs((v2e["x"] or 0.0) - (-6.04)) < 0.05, f"VestN->Eco blocked: {v2e}"
    for w_obj_nm in ("PA_Oeste_Curva_Ext_Azul", "Techo_PA_Oeste_Curva", "M1_Int3B_Puerta_Ext_Gris_Hoja", "Int3B_Puerta_Bano_Rejilla_Marco"):
        assert bpy.data.objects.get(w_obj_nm) is not None, f"Missing West curve/door/grille object: {w_obj_nm}"
    for li in range(7):
        assert bpy.data.objects.get(f"Int3B_Bano_Celosia_Lama_{li}") is not None, f"Missing celosia slat {li}"
    for ri in range(5):
        assert bpy.data.objects.get(f"Int3B_Puerta_Bano_Rejilla_Lama_{ri}") is not None, f"Missing lower door grille slat {ri}"
    assert bpy.data.objects.get("M1_Int3B_Puerta_Ext_Gris_Manilla") is None, "Legacy stray handle still exists"
    assert bpy.data.objects.get("PA_Oeste_Terraza_Esquina_Arco") is None, "Split terrace patch still exists"
    assert bpy.data.objects.get("Guardia_Reflector_2") is None and bpy.data.objects.get("Guardia_Reflector_1") is None, "Floating Guardia_Reflector cube still exists"
    friso_chk = bpy.data.objects.get("Guardia_Frente_Friso_Sup")
    if friso_chk and friso_chk.type == "MESH":
        Ri_chk = root.matrix_world.inverted()
        bad_fr = [round((Ri_chk @ (friso_chk.matrix_world @ v.co)).y, 3) for v in friso_chk.data.vertices if (Ri_chk @ (friso_chk.matrix_world @ v.co)).z > 4.50 and (Ri_chk @ (friso_chk.matrix_world @ v.co)).y > 0.56]
        assert not bad_fr, f"Guardia_Frente_Friso_Sup still projects inward above Z=4.50: {bad_fr[:8]}"
    dg = bpy.data.objects.get("M1_Int3B_Puerta_Ext_Gris_Hoja")
    dg_pts = [(root.matrix_world.inverted() @ (dg.matrix_world @ Vector(c))) for c in dg.bound_box]
    assert -27.951 <= min(p.x for p in dg_pts) and max(p.x for p in dg_pts) <= -27.799, f"Grey metal door not recessed in X[-27.95,-27.80]: {[min(p.x for p in dg_pts), max(p.x for p in dg_pts)]}"
    assert 3.759 <= min(p.y for p in dg_pts) and max(p.y for p in dg_pts) <= 4.481, f"Grey metal door outside Y[3.76,4.48]: {[min(p.y for p in dg_pts), max(p.y for p in dg_pts)]}"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
