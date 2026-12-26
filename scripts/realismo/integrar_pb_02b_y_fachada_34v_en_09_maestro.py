#!/usr/bin/env python3
"""
scripts/realismo/integrar_pb_02b_y_fachada_34v_en_09_maestro.py

Modifica de forma arquitectonica y definitiva la fachada Este/NE (perimetro calibrado
34v u0..u11 sobre Google Satellite z=20) y sus cubiertas/azoteas en coordenadas locales
"B" de INT_FINAL_Edificio_IUAC_Root dentro de la copia LOCAL de 09_MAESTRO_REALISMO.blend
(Blender 3.6.23 LTS), e integra el modulo aislado aprobado:
    escenas/trabajo/00_realismo/02B_PB_Ala_Este_Modificada_Optimizada.blend
en (+3.44, +0.44, 0.00).

Preserva 100% intactos: PA (M1_PA_*), APP (M5_*), TWR (M2_*), Torre Semicilindrica,
BAER, Guardia, Zona Deportiva/Comedor (M3_*), SVBC (M4_*) y Realismo_*.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

PROJECT_ROOT = Path(os.environ.get("IUAC_PROJECT_ROOT") or Path(__file__).resolve().parents[2])
MAESTRO_PATH = PROJECT_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
PB_02B_PATH = PROJECT_ROOT / "escenas" / "trabajo" / "00_realismo" / "02B_PB_Ala_Este_Modificada_Optimizada.blend"

# Perimetro calibrado Este/NE en local-B (Origen = esquina SO Torre/IUAC)
EAST_NE_MOD = [
    (30.15,  0.00),  # u0
    (30.15,  6.49),  # u1
    (33.94,  6.49),  # u2
    (33.94, 10.51),  # u3
    (30.90, 10.51),  # u4
    (30.90, 19.36),  # u5
    (33.49, 19.36),  # u6
    (33.49, 27.25),  # u7
    (42.31, 27.25),  # u8
    (42.31, 35.78),  # u9
    (20.65, 35.78),  # u10
    (20.65, 45.60),  # u11
]

# 5 bandas rectangulares ortogonales exactas remetidas 0.10 m dentro del muro (100% quads, CERO franja roja exterior)
EAST_SLAB_RECTS = [
    (20.65, 30.25,  0.35,  6.59),  # u0..u1
    (20.65, 33.99,  6.59, 10.56),  # u2..u3
    (20.65, 31.00, 10.56, 19.31),  # u4..u5
    (20.65, 33.54, 19.31, 27.20),  # u6..u7
    (20.65, 42.36, 27.20, 35.95),  # u8..u9
]

# Eje central del murito para la barandilla roja perimetral u0..u11 (dividida a tope en muro azul Y=28.40..28.72)
RAIL_34V_CHAINS = [
    [
        (30.20,  1.68), (30.20,  6.64), (33.94,  6.64), (33.94, 10.51),
        (30.95, 10.51), (30.95, 19.36), (33.49, 19.36), (33.49, 27.25),
        (42.31, 27.25), (42.31, 28.38),
    ],
    [
        (42.31, 28.74), (42.31, 35.90), (20.65, 35.90), (20.65, 45.48),
    ],
]

# Poligono interior+pared para recorte de barandal (margen 0.05 m)
EAST_RAIL_KEEP_POLY = [
    (-60.00, -5.00),
    (30.40, -5.00),
    (30.40,  6.54),
    (34.14,  6.54),
    (34.14, 10.71),
    (31.15, 10.71),
    (31.15, 19.16),
    (33.69, 19.16),
    (33.69, 27.05),
    (42.51, 27.05),
    (42.51, 36.10),
    (20.85, 36.10),
    (20.85, 46.00),
    (-60.00, 46.00),
]

# ---------------------------------------------------------------------------
# UTILIDADES GEOMETRICAS EN LOCAL-B
# ---------------------------------------------------------------------------
def ensure_unique_mesh(obj: bpy.types.Object) -> None:
    if obj.type == "MESH" and obj.data and obj.data.users > 1:
        obj.data = obj.data.copy()


def point_in_poly(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def exact_world_matrix(obj: bpy.types.Object):
    from mathutils import Matrix
    chain = []
    cur = obj
    while cur is not None:
        chain.append(cur)
        cur = cur.parent
    m = Matrix.Identity(4)
    for node in reversed(chain):
        m = m @ node.matrix_parent_inverse @ node.matrix_basis
    return m


def b_bbox(obj: bpy.types.Object, ri) -> tuple[float, float, float, float, float, float]:
    mw = exact_world_matrix(obj)
    if obj.type != "MESH" or not obj.data or len(obj.data.vertices) == 0:
        p = ri @ mw.translation
        return p.x, p.x, p.y, p.y, p.z, p.z
    pts = [ri @ (mw @ Vector(c)) for c in obj.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def shift_obj_b(obj: bpy.types.Object | None, root: bpy.types.Object, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> bool:
    if obj is None:
        return False
    dw = root.matrix_world.to_3x3() @ Vector((dx, dy, dz))
    if obj.parent is not None:
        dp = obj.parent.matrix_world.inverted().to_3x3() @ dw
        obj.location = obj.location + dp
    else:
        obj.location = obj.location + dw
    obj.update_tag(refresh={"OBJECT"})
    return True


def edit_verts_b(obj: bpy.types.Object | None, root: bpy.types.Object, fn) -> int:
    if obj is None or obj.type != "MESH" or not obj.data or not obj.data.vertices:
        return 0
    ensure_unique_mesh(obj)
    mw = obj.matrix_world
    mwi = mw.inverted()
    rmw = root.matrix_world
    ri = rmw.inverted()
    changed = 0
    for v in obj.data.vertices:
        p = ri @ (mw @ v.co)
        np = fn(p.copy())
        if (np - p).length > 1e-5:
            v.co = mwi @ (rmw @ np)
            changed += 1
    if changed:
        obj.data.update()
        obj.update_tag(refresh={"DATA", "OBJECT"})
    return changed


def apply_box_uv_metric(bm: bmesh.types.BMesh, scale: float = 1.0) -> None:
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u, v)


def make_box_b(
    name: str,
    x0: float, x1: float,
    y0: float, y1: float,
    z0: float, z1: float,
    mat: bpy.types.Material | None,
    col: bpy.types.Collection,
    root: bpy.types.Object,
    uv_scale: float = 0.25,
) -> bpy.types.Object:
    bm = bmesh.new()
    vs = [
        bm.verts.new((x0, y0, z0)), bm.verts.new((x1, y0, z0)),
        bm.verts.new((x1, y1, z0)), bm.verts.new((x0, y1, z0)),
        bm.verts.new((x0, y0, z1)), bm.verts.new((x1, y0, z1)),
        bm.verts.new((x1, y1, z1)), bm.verts.new((x0, y1, z1)),
    ]
    faces = [
        (vs[0], vs[3], vs[2], vs[1]),  # -Z
        (vs[4], vs[5], vs[6], vs[7]),  # +Z
        (vs[0], vs[1], vs[5], vs[4]),  # -Y
        (vs[2], vs[3], vs[7], vs[6]),  # +Y
        (vs[3], vs[0], vs[4], vs[7]),  # -X
        (vs[1], vs[2], vs[6], vs[5]),  # +X
    ]
    for fv in faces:
        bm.faces.new(fv)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uv_metric(bm, scale=uv_scale)
    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me)
    bm.free()
    if mat is not None:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob.parent = root
    ob.matrix_parent_inverse.identity()
    col.objects.link(ob)
    return ob


def make_rect_union_slab_b(
    name: str,
    rects: list[tuple[float, float, float, float]],
    z0: float,
    z1: float,
    mat: bpy.types.Material | None,
    col: bpy.types.Collection,
    root: bpy.types.Object,
    uv_scale: float = 0.12,
) -> bpy.types.Object:
    bm = bmesh.new()
    for x0, x1, y0, y1 in rects:
        vs = [
            bm.verts.new((x0, y0, z0)), bm.verts.new((x1, y0, z0)),
            bm.verts.new((x1, y1, z0)), bm.verts.new((x0, y1, z0)),
            bm.verts.new((x0, y0, z1)), bm.verts.new((x1, y0, z1)),
            bm.verts.new((x1, y1, z1)), bm.verts.new((x0, y1, z1)),
        ]
        for fv in (
            (vs[0], vs[3], vs[2], vs[1]),  # -Z
            (vs[4], vs[5], vs[6], vs[7]),  # +Z
            (vs[0], vs[1], vs[5], vs[4]),  # -Y
            (vs[2], vs[3], vs[7], vs[6]),  # +Y
            (vs[3], vs[0], vs[4], vs[7]),  # -X
            (vs[1], vs[2], vs[6], vs[5]),  # +X
        ):
            bm.faces.new(fv)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uv_metric(bm, scale=uv_scale)
    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me)
    bm.free()
    if mat is not None:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob.parent = root
    ob.matrix_parent_inverse.identity()
    col.objects.link(ob)
    return ob


def remove_obj(obj: bpy.types.Object | None) -> bool:
    if obj is None or obj.name not in bpy.data.objects:
        return False
    bpy.data.objects.remove(obj, do_unlink=True)
    return True


def remove_collection_recursive(col_name: str) -> int:
    col = bpy.data.collections.get(col_name)
    if col is None:
        return 0
    seen_objs = set()
    to_rm_cols = []
    stack = [col]
    while stack:
        c = stack.pop()
        to_rm_cols.append(c)
        for o in list(c.objects):
            seen_objs.add(o)
        stack.extend(list(c.children))
    if hasattr(bpy.data, "batch_remove"):
        bpy.data.batch_remove(ids=list(seen_objs))
        bpy.data.batch_remove(ids=to_rm_cols)
    else:
        for o in list(seen_objs):
            if o.name in bpy.data.objects:
                bpy.data.objects.remove(o, do_unlink=True)
        for c in reversed(to_rm_cols):
            if c.name in bpy.data.collections:
                bpy.data.collections.remove(c, do_unlink=True)
    return len(seen_objs)


def first_mat(obj_name: str, fallback: bpy.types.Material | None = None) -> bpy.types.Material | None:
    o = bpy.data.objects.get(obj_name)
    if o and o.type == "MESH" and o.data and o.data.materials:
        for m in o.data.materials:
            if m is not None:
                return m
    return fallback


def collect_col_objs(col: bpy.types.Collection) -> list[bpy.types.Object]:
    seen = set()
    res = []
    stack = [col]
    while stack:
        c = stack.pop()
        for o in list(c.objects):
            if o.name not in seen:
                seen.add(o.name)
                res.append(o)
        stack.extend(list(c.children))
    return res


def purge_orphans() -> None:
    for _ in range(3):
        try:
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            break


def main() -> None:
    assert MAESTRO_PATH.is_file(), f"Missing {MAESTRO_PATH}"
    assert PB_02B_PATH.is_file(), f"Missing {PB_02B_PATH}"
    size_before = MAESTRO_PATH.stat().st_size / 1e6

    bpy.ops.wm.open_mainfile(filepath=str(MAESTRO_PATH))
    bpy.context.view_layer.update()

    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None, "Missing INT_FINAL_Edificio_IUAC_Root"
    ri = root.matrix_world.inverted()
    col_ext_e = bpy.data.collections["01_Ext_Ala_Derecha_IUAC"]
    col_air = bpy.data.collections["05_Ext_Fachada_Airside"]
    col_slot = bpy.data.collections["00_Slot_Edificio_IUAC_M1_M2"]

    # -----------------------------------------------------------------------
    # A. LIMPIEZA PB LEGADA
    # -----------------------------------------------------------------------
    rm_m6 = remove_collection_recursive("M6_PB_RAO_Corregido")
    rm_prev_02b = remove_collection_recursive("PB_Ala_Este_02B_Integrada")
    rm_prev_34v = remove_collection_recursive("Fachada_Este_34v_Modificada")
    rm_empalmes = 0
    for nm in ("M1_Empalme_Vano0_Este", "M1_Empalme_Loggia_Zocalo_S"):
        if remove_obj(bpy.data.objects.get(nm)):
            rm_empalmes += 1
    print(f"[INT_09] A) Removed legacy M6={rm_m6}, prev_02B={rm_prev_02b}, prev_34v={rm_prev_34v}, empalmes={rm_empalmes}", flush=True)

    # -----------------------------------------------------------------------
    # B. CAPTURA MATERIALES NATIVOS + MODIFICACION FACHADA ESTE/NE 34v
    # -----------------------------------------------------------------------
    mat_blue = first_mat("IUAC_Frente_Muro_EsquinaDer") or first_mat("IUAC_Este_Tramo0")
    mat_entrecalle = first_mat("IUAC_EsquinaDer_Entrecalle_1.40")
    mat_coping = first_mat("IUAC_Este_Coping_T0")
    mat_azotea = (
        bpy.data.materials.get("Membrana_Azotea_Rojo_Terracota_PBR")
        or first_mat("PB_Losa_Cubierta_Principal")
    )
    assert mat_azotea is not None and "Terracota" in mat_azotea.name, f"Wrong roof mat: {mat_azotea}"
    mat_fund = first_mat("INT_FINAL_Zocalo_Fundacion")
    mat_alum = first_mat("Bano_Norte_Vent_Aseo_Marco") or first_mat("IUAC_Este_Ventana_Aluminio_Marco")
    mat_glass = first_mat("Bano_Norte_Vent_Aseo_Vidrio") or first_mat("IUAC_Este_Ventana_Aluminio_Vidrio")
    assert mat_blue is not None, "Missing blue facade material"

    # B2. Esquina SE Landside (31.60 -> 30.35 para enrasar cara exterior u0..u1 sin Z-fighting)
    edit_verts_b(bpy.data.objects.get("IUAC_Frente_Muro_EsquinaDer"), root,
                 lambda p: Vector((30.35 if p.x > 28.0 else p.x, p.y, p.z)))
    for nm in ("IUAC_EsquinaDer_Entrecalle_1.40", "IUAC_EsquinaDer_Entrecalle_2.85"):
        edit_verts_b(bpy.data.objects.get(nm), root,
                     lambda p: Vector((30.365 if p.x > 28.0 else p.x, p.y, p.z)))
    edit_verts_b(bpy.data.objects.get("IUAC_Alero_Gris_Volado"), root,
                 lambda p: Vector((p.x - 1.96 if p.x > 28.0 else p.x, p.y, p.z)))
    edit_verts_b(bpy.data.objects.get("IUAC_Pasaje_Muro_Este"), root,
                 lambda p: Vector((3.515 if p.x > 3.515 else p.x, p.y, p.z)))
    # Limpiar posibles logos legados duplicados (.002) fuera de M6 en zona Recepcion
    rm_legacy_logos = 0
    for o in list(bpy.data.objects):
        if o.name.startswith(("IUAC_Arco_", "IUAC_Estrella_", "IUAC_Letra_", "IUAC_Separadores_Traseros")) and o.name.endswith(".002"):
            bb = b_bbox(o, ri)
            if 3.4 <= bb[0] and bb[1] <= 4.1 and 0.9 <= bb[2] and bb[3] <= 2.6:
                if remove_obj(o):
                    rm_legacy_logos += 1
    if rm_legacy_logos:
        print(f"[INT_09] Removed legacy .002 logo duplicates in Reception: {rm_legacy_logos}", flush=True)
    shift_obj_b(bpy.data.objects.get("Jardinera_Real_IUAC_Der_Franja_Brocal_E"), root, dx=-1.45)
    for nm in ("Jardinera_Real_IUAC_Der_Franja_Brocal_N", "Jardinera_Real_IUAC_Der_Franja_Brocal_S"):
        edit_verts_b(bpy.data.objects.get(nm), root,
                     lambda p: Vector((30.31 if p.x > 29.0 else p.x, p.y, p.z)))
    edit_verts_b(bpy.data.objects.get("Jardinera_Real_IUAC_Der_Franja_Tierra"), root,
                 lambda p: Vector((30.17 if p.x > 29.0 else p.x, p.y, p.z)))

    # B3. Ventana Este + Visera sobre u0..u1 (dx=-1.60 -> Saliente en X[30.30, 30.84])
    for nm in ("IUAC_Este_Saliente_Ventana", "IUAC_Este_Ventana_Aluminio_Marco", "IUAC_Este_Ventana_Aluminio_Vidrio", "IUAC_Este_Visera_Gris"):
        shift_obj_b(bpy.data.objects.get(nm), root, dx=-1.60)

    # B4. Eliminar muros, copings y anexos Este/NE sustituidos
    rm_old_ext = 0
    old_exact = (
        "IUAC_Reflectores_LED", "IUAC_Reflectores_Soportes",
        "IUAC_Este_Tramo0", "IUAC_Este_Tramo_Airside",
        "IUAC_Este_Saliente1", "IUAC_Este_Saliente2",
        "IUAC_Este_Entrecalle_1.40_N", "IUAC_Este_Entrecalle_1.40_S",
        "IUAC_Este_Entrecalle_2.85_N", "IUAC_Este_Entrecalle_2.85_S",
        "IUAC_Este_Alero_Gris",
        "IUAC_Anexo_Bano_Norte", "IUAC_Enlace_Bano_Norte",
    )
    for nm in old_exact:
        if remove_obj(bpy.data.objects.get(nm)):
            rm_old_ext += 1
    for o in list(bpy.data.objects):
        if o.name.startswith(("IUAC_Este_Coping_", "Bano_Norte_Vent_Aseo_", "Bano_Norte_Vent_Duchas_")):
            if remove_obj(o):
                rm_old_ext += 1

    # B5. Construir envolvente arquitectonica u0..u11 en 01_Ext_Ala_Derecha_IUAC (cajas axis-aligned con esquinas solapadas limpias!)
    # Tramos exactos (x0, x1, y0, y1, ext_face_axis):
    # u0..u1: X[30.05, 30.35], Y[0.00, 6.79]   (exterior +X=30.35, libre de Aula November 30.01)
    # u1..u2: X[30.05, 34.09], Y[6.49, 6.79]   (exterior -Y=6.49)
    # u2..u3: X[33.79, 34.09], Y[6.49, 10.66]  (exterior +X=34.09, libre de Aula Juliett 33.53)
    # u3..u4: X[30.80, 34.09], Y[10.36, 10.66] (exterior +Y=10.66)
    # u4..u5: X[30.80, 31.10], Y[10.36, 19.51] (exterior +X=31.10, libre de Banos/Serv/Kilo 30.77)
    # u5..u6: X[30.80, 33.64], Y[19.21, 19.51] (exterior -Y=19.21)
    # u6..u7: X[33.34, 33.64], Y[19.21, 27.40] (exterior +X=33.64)
    # u7..u8: X[33.34, 42.46], Y[27.10, 27.40] (exterior -Y=27.10)
    # u8..u9: X[42.16, 42.46], Y[27.10, 36.05] (exterior +X=42.46)
    # u9..u10: Y[35.75, 36.05], X[20.50, 42.46] con VANO REAL de Bano Norte X[20.74, 23.64], Z[2.10, 2.70] + 2 ventanales NE!
    # u10..u11: X[20.50, 20.80], Y[35.75, 45.60] (exterior +X=20.80)
    col_34v = bpy.data.collections.new("Fachada_Este_34v_Modificada")
    col_ext_e.children.link(col_34v)

    def wall_box(nm, x0, x1, y0, y1, z0=0.0, z1=4.39, mat=mat_blue, uv=0.25):
        return make_box_b(nm, x0, x1, y0, y1, z0, z1, mat, col_34v, root, uv_scale=uv)

    # Tramos estrictamente no solapados (0.000 m solape en esquinas), altura 4.39 m (enrase con Airside Z=4.45 con coping)
    wall_box("IUAC_34v_Muro_u0_u1_Alero", 30.05, 30.35, 0.35, 1.65, 0.00, 3.45)
    segs = [
        ("IUAC_34v_Muro_u0_u1",   30.05, 30.35,  1.65,  6.49),
        ("IUAC_34v_Muro_u1_u2",   30.05, 34.09,  6.49,  6.79),
        ("IUAC_34v_Muro_u2_u3",   33.79, 34.09,  6.79, 10.36),
        ("IUAC_34v_Muro_u3_u4",   30.80, 34.09, 10.36, 10.66),
        ("IUAC_34v_Muro_u4_u5",   30.80, 31.10, 10.66, 19.21),
        ("IUAC_34v_Muro_u5_u6",   30.80, 33.64, 19.21, 19.51),
        ("IUAC_34v_Muro_u6_u7",   33.34, 33.64, 19.51, 27.10),
        ("IUAC_34v_Muro_u7_u8",   33.34, 42.46, 27.10, 27.40),
        ("IUAC_34v_Muro_u8_u9",   42.16, 42.46, 27.40, 35.75),
        ("IUAC_34v_Muro_u10_u11", 20.50, 20.80, 36.05, 45.60),
    ]
    for nm, x0, x1, y0, y1 in segs:
        wall_box(nm, x0, x1, y0, y1, 0.00, 4.39)
    # Remate exterior del muro azul divisorio hasta la cara u8..u9 (Z=4.39..5.80, sin solape con Muro_u8_u9)
    wall_box("IUAC_34v_Muro_Div_Remate_E", 42.16, 42.46, 28.40, 28.72, 4.39, 5.80)

    # Tramo u9..u10 (Y[35.75, 36.05]) con abertura real para ventana Bano Norte X[20.74, 23.64], Z[2.10, 2.70]
    wall_box("IUAC_34v_Muro_u9_u10_Izq",       20.50, 20.74, 35.75, 36.05, 0.00, 4.39)
    wall_box("IUAC_34v_Muro_u9_u10_Antepecho", 20.74, 23.64, 35.75, 36.05, 0.00, 2.10)
    wall_box("IUAC_34v_Muro_u9_u10_Dintel",    20.74, 23.64, 35.75, 36.05, 2.70, 4.39)
    wall_box("IUAC_34v_Muro_u9_u10_Der",       23.64, 42.46, 35.75, 36.05, 0.00, 4.39)

    # Marco perimetral aluminio exterior ventana Bano Norte (sin vidrio extra para dejar pasar luz limpia al de 02B)
    wall_box("IUAC_34v_BN_Marco_Inf", 20.72, 23.66, 35.98, 36.07, 2.08, 2.13, mat_alum, 0.5)
    wall_box("IUAC_34v_BN_Marco_Sup", 20.72, 23.66, 35.98, 36.07, 2.67, 2.72, mat_alum, 0.5)
    wall_box("IUAC_34v_BN_Marco_Izq", 20.72, 20.77, 35.98, 36.07, 2.13, 2.67, mat_alum, 0.5)
    wall_box("IUAC_34v_BN_Marco_Der", 23.61, 23.66, 35.98, 36.07, 2.13, 2.67, mat_alum, 0.5)

    # 2 ventanales altos estilizados en sector NE (X[34.80,37.80] y X[38.80,41.60], Z[2.35,2.85])
    for idx, (vx0, vx1) in enumerate(((34.80, 37.80), (38.80, 41.60)), start=1):
        wall_box(f"IUAC_34v_NE_Vent{idx}_Inf", vx0, vx1, 36.04, 36.11, 2.33, 2.38, mat_alum, 0.5)
        wall_box(f"IUAC_34v_NE_Vent{idx}_Sup", vx0, vx1, 36.04, 36.11, 2.82, 2.87, mat_alum, 0.5)
        wall_box(f"IUAC_34v_NE_Vent{idx}_Izq", vx0, vx0 + 0.05, 36.04, 36.11, 2.38, 2.82, mat_alum, 0.5)
        wall_box(f"IUAC_34v_NE_Vent{idx}_Der", vx1 - 0.05, vx1, 36.04, 36.11, 2.38, 2.82, mat_alum, 0.5)
        wall_box(f"IUAC_34v_NE_Vent{idx}_Vid", vx0 + 0.05, vx1 - 0.05, 36.055, 36.075, 2.38, 2.82, mat_glass, 0.5)

    # B5b. Entrecalles blancas exactas a tope en TODAS las esquinas (especialmente u10!)
    entrecalles = [
        ("u0_u1_S",  30.35, 30.365,  0.00,  3.19),
        ("u0_u1_N",  30.35, 30.365,  6.21,  6.49),
        ("u1_u2",    30.365, 34.105,  6.475, 6.49),
        ("u2_u3",    34.09, 34.105,  6.49, 10.675),
        ("u3_u4",    31.115, 34.09, 10.66, 10.675),
        ("u4_u5",    31.10, 31.115, 10.66, 19.21),
        ("u5_u6",    31.115, 33.655, 19.195, 19.21),
        ("u6_u7",    33.64, 33.655, 19.21, 27.10),
        ("u7_u8",    33.655, 42.475, 27.085, 27.10),
        ("u8_u9",    42.46, 42.475, 27.10, 36.065),
        ("u9_u10_E", 20.815, 42.46, 36.05, 36.065),
        ("u10_u11",  20.80, 20.815, 36.05, 45.60),
    ]
    for tag, x0, x1, y0, y1 in entrecalles:
        for ztag, z0, z1 in (("140", 1.38, 1.42), ("285", 2.83, 2.87)):
            # En u9..u10 respetar las ventanas NE en Z=2.85 (pero uniendo desde 20.815 en esquina u10!)
            if tag == "u9_u10_E" and ztag == "285":
                wall_box(f"IUAC_34v_EC_{tag}_{ztag}_A", 20.815, 34.80, y0, y1, z0, z1, mat_entrecalle, 0.5)
                wall_box(f"IUAC_34v_EC_{tag}_{ztag}_B", 37.80, 38.80, y0, y1, z0, z1, mat_entrecalle, 0.5)
                wall_box(f"IUAC_34v_EC_{tag}_{ztag}_C", 41.60, 42.46, y0, y1, z0, z1, mat_entrecalle, 0.5)
            else:
                wall_box(f"IUAC_34v_EC_{tag}_{ztag}", x0, x1, y0, y1, z0, z1, mat_entrecalle, 0.5)

    # Pretil / Coping superior estrictamente a tope (0.000 m solape, Z=4.38..4.45 -> enrase Airside Z=4.45)
    copings = [
        ("u0_u1",   30.03, 30.37,  1.65,  6.47),
        ("u1_u2",   30.03, 34.11,  6.47,  6.81),
        ("u2_u3",   33.77, 34.11,  6.81, 10.34),
        ("u3_u4",   30.78, 34.11, 10.34, 10.68),
        ("u4_u5",   30.78, 31.12, 10.68, 19.19),
        ("u5_u6",   30.78, 33.66, 19.19, 19.53),
        ("u6_u7",   33.32, 33.66, 19.53, 27.08),
        ("u7_u8",   33.32, 42.48, 27.08, 27.42),
        ("u8_u9_S", 42.14, 42.48, 27.42, 28.40),
        ("u8_u9_N", 42.14, 42.48, 28.72, 35.73),
        ("u9_u10",  20.48, 42.48, 35.73, 36.07),
        ("u10_u11", 20.48, 20.82, 36.07, 45.60),
    ]
    for tag, x0, x1, y0, y1 in copings:
        wall_box(f"IUAC_34v_Coping_{tag}", x0, x1, y0, y1, 4.38, 4.45, mat_coping, 0.5)

    # Rodapie interior rojo terracota del murito (Z=3.89..4.05, espesor 0.03 m sin solapes) + ambas caras muro azul extendido
    zocalo_rects = [
        (30.02, 30.05,  1.65,  6.82),
        (30.05, 33.76,  6.79,  6.82),
        (33.76, 33.79,  6.79, 10.33),
        (30.77, 33.79, 10.33, 10.36),
        (30.77, 30.80, 10.36, 19.54),
        (30.80, 33.31, 19.51, 19.54),
        (33.31, 33.34, 19.51, 27.07),
        (33.34, 42.13, 27.07, 27.10),
        (42.13, 42.16, 27.07, 28.40),
        (42.13, 42.16, 28.72, 35.72),
        (24.72, 42.13, 28.37, 28.40),
        (20.50, 42.13, 28.72, 28.75),
        (20.47, 42.16, 35.72, 35.75),
        (20.47, 20.50, 35.75, 45.45),
    ]
    make_rect_union_slab_b("IUAC_34v_Pretil_Zocalo_Rojo", zocalo_rects, 3.89, 4.05, mat_azotea, col_34v, root, uv_scale=0.15)

    # Barandilla metalica perimetral roja sobre el murito u0..u11 (Z=4.45..5.42, barrotes 4.76/5.08/5.40)
    # + remate lateral Este del alero gris SE (X=30.35, Y=-0.45..1.65)
    mat_rail = bpy.data.materials.get("Rojo_Oxido_Metal_2026") or first_mat("Airside_Barandal_Azotea")
    bm_rail = bmesh.new()
    def _add_bm_box(x0, x1, y0, y1, z0, z1):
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

    placed_posts = []
    for chain in RAIL_34V_CHAINS:
        for px, py in chain:
            _add_bm_box(px - 0.02, px + 0.02, py - 0.02, py + 0.02, 4.45, 5.42)
            placed_posts.append((px, py))
        for i in range(len(chain) - 1):
            ax, ay = chain[i]
            bx, by = chain[i + 1]
            seg_len = math.hypot(bx - ax, by - ay)
            n_div = max(1, int(round(seg_len / 2.0)))
            for k in range(1, n_div):
                t = k / float(n_div)
                px = ax + (bx - ax) * t
                py = ay + (by - ay) * t
                _add_bm_box(px - 0.02, px + 0.02, py - 0.02, py + 0.02, 4.45, 5.42)
                placed_posts.append((px, py))
            for rz in (4.76, 5.08, 5.40):
                hz = 0.016
                if abs(ay - by) < 1e-4:
                    _add_bm_box(min(ax, bx), max(ax, bx), ay - hz, ay + hz, rz - hz, rz + hz)
                else:
                    _add_bm_box(ax - hz, ax + hz, min(ay, by), max(ay, by), rz - hz, rz + hz)

    # Cierre lateral Este sobre IUAC_Alero_Gris_Volado (coincide con cotas de IUAC_Barandal_Azotea)
    for px, py in ((30.35, -0.45), (30.35, 1.63)):
        _add_bm_box(px - 0.02, px + 0.02, py - 0.02, py + 0.02, 3.90, 4.86)
        placed_posts.append((px, py))
    for rz in (4.15, 4.38, 4.61, 4.84):
        hz = 0.016
        _add_bm_box(30.35 - hz, 30.35 + hz, -0.45, 1.65, rz - hz, rz + hz)

    # Retorno izquierdo del barandal del alero SE empotrado en cara +X=24.40 de IUAC_Frente_Muro_Der
    _add_bm_box(24.40, 24.44, 0.14, 0.18, 3.90, 4.86)
    placed_posts.append((24.42, 0.16))
    for rz in (4.15, 4.38, 4.61, 4.84):
        hz = 0.016
        _add_bm_box(24.42 - hz, 24.42 + hz, -0.45, 0.16, rz - hz, rz + hz)
    bmesh.ops.recalc_face_normals(bm_rail, faces=bm_rail.faces)
    apply_box_uv_metric(bm_rail, scale=0.5)
    me_rail = bpy.data.meshes.new("IUAC_34v_Barandal_Azotea_m")
    bm_rail.to_mesh(me_rail)
    bm_rail.free()
    if mat_rail is not None:
        me_rail.materials.append(mat_rail)
    ob_rail = bpy.data.objects.new("IUAC_34v_Barandal_Azotea", me_rail)
    ob_rail.parent = root
    ob_rail.matrix_parent_inverse.identity()
    col_34v.objects.link(ob_rail)
    print(f"[INT_09] Built IUAC_34v_Barandal_Azotea posts={len(placed_posts)} mat={mat_rail.name if mat_rail else None}", flush=True)

    # B6. Fachada Airside Norte recortada a X = 20.65..20.80
    for nm in ("Airside_Friso_Superior", "Airside_Entrecalle", "Airside_Barandal_Azotea"):
        edit_verts_b(bpy.data.objects.get(nm), root,
                     lambda p: Vector((20.80 if p.x > 20.80 else p.x, p.y, p.z)))
    for nm in ("Airside_Porton_Embarque_05_Marco", "Airside_Porton_Embarque_05_Vidrio"):
        def _remap_porton(p: Vector) -> Vector:
            t = max(0.0, min(1.0, (p.x - 18.00) / 6.00))
            return Vector((18.00 + t * 2.20, p.y, p.z))
        edit_verts_b(bpy.data.objects.get(nm), root, _remap_porton)
    def _remap_pilar_final(p: Vector) -> Vector:
        t = max(0.0, min(1.0, (p.x - 24.00) / (31.59 - 24.00)))
        return Vector((20.20 + t * 0.60, p.y, p.z))
    edit_verts_b(bpy.data.objects.get("Airside_Pilar_Final"), root, _remap_pilar_final)

    # B7. Cubiertas / Azoteas estancas + Fundacion
    for nm in ("PB_Losa_Cubierta_Principal", "PB_Azotea_Airside_Norte", "PB_Azotea_Este_Baja_y_EsquinaDer", "INT_FINAL_Zocalo_Fundacion"):
        edit_verts_b(bpy.data.objects.get(nm), root,
                     lambda p: Vector((20.65 if p.x > 20.65 else p.x, p.y, p.z)))
    for nm in ("PB_Azotea_EsquinaDer_Frontal", "PB_Azotea_NE_Plataforma", "PB_Azotea_NE_Chaflan"):
        remove_obj(bpy.data.objects.get(nm))

    make_rect_union_slab_b("PB_Azotea_Este_Modificada_34v", EAST_SLAB_RECTS, 3.45, 3.89, mat_azotea, col_air, root, uv_scale=0.12)
    make_rect_union_slab_b("PB_Fundacion_Este_Modificada_34v", EAST_SLAB_RECTS, -0.25, -0.02, mat_fund, col_slot, root, uv_scale=0.12)

    bpy.context.view_layer.update()
    tank = bpy.data.objects.get("Azotea_Tanque_Agua_Negro_NE")
    if tank is not None:
        dz_tank = 3.89 - b_bbox(tank, ri)[4]
        for nm in ("Azotea_Tanque_Agua_Negro_NE", "Azotea_Tanque_Agua_Negro_NE_Tapa"):
            shift_obj_b(bpy.data.objects.get(nm), root, dz=dz_tank)
        print(f"[INT_09] Seated Azotea_Tanque_Agua_Negro_NE dz={dz_tank:.3f} -> zmin=3.89", flush=True)

    # IUAC_Barandal_Azotea: eliminar caras cuyo centro cae fuera de EAST_RAIL_KEEP_POLY
    bar = bpy.data.objects.get("IUAC_Barandal_Azotea")
    del_bar_faces = 0
    if bar and bar.type == "MESH" and bar.data:
        ensure_unique_mesh(bar)
        bm = bmesh.new()
        bm.from_mesh(bar.data)
        to_b = ri @ bar.matrix_world
        del_f = []
        for f in bm.faces:
            fc = to_b @ f.calc_center_median()
            if (not point_in_poly(fc.x, fc.y, EAST_RAIL_KEEP_POLY)) or (fc.x > 29.0 and fc.y > 1.70):
                del_f.append(f)
        if del_f:
            del_bar_faces = len(del_f)
            bmesh.ops.delete(bm, geom=del_f, context="FACES")
            bm.to_mesh(bar.data)
            bar.data.update()
        bm.free()
        edit_verts_b(bar, root, lambda p: Vector((30.35 if p.x > 30.35 else p.x, p.y, p.z)))

    # Extender muro azul divisorio hasta cara interior de u8..u9 (X=42.16) y botagua hasta borde exterior (X=42.46)
    mdiv_obj = bpy.data.objects.get("Azotea_Muro_Divisorio_Airside")
    if mdiv_obj and mdiv_obj.type == "MESH" and mdiv_obj.data:
        ensure_unique_mesh(mdiv_obj)
        edit_verts_b(
            mdiv_obj,
            root,
            lambda p: Vector((42.16 if p.x > 20.0 else p.x, p.y, 3.89 if p.z < 4.0 else p.z)),
        )
        bm_md = bmesh.new()
        bm_md.from_mesh(mdiv_obj.data)
        bm_md.normal_update()
        uv_layer = bm_md.loops.layers.uv.verify()
        to_b_md = ri @ mdiv_obj.matrix_world
        for f in bm_md.faces:
            n_b = (to_b_md.to_3x3() @ f.normal).normalized()
            ax, ay, az = abs(n_b.x), abs(n_b.y), abs(n_b.z)
            for loop in f.loops:
                co = to_b_md @ loop.vert.co
                if az >= ax and az >= ay:
                    u, v = co.x * 0.25, co.y * 0.25
                elif ax >= ay:
                    u, v = co.y * 0.25, co.z * 0.25
                else:
                    u, v = co.x * 0.25, co.z * 0.25
                loop[uv_layer].uv = (u, v)
        bm_md.to_mesh(mdiv_obj.data)
        bm_md.free()
        mdiv_obj.data.update()
        mdiv_obj.update_tag(refresh={"DATA", "OBJECT"})
    edit_verts_b(bpy.data.objects.get("Azotea_Muro_Div_Botagua"), root,
                 lambda p: Vector((42.46 if p.x > 20.0 else p.x, 28.40 if p.y > 28.40 else p.y, p.z)))
    edit_verts_b(bpy.data.objects.get("Azotea_Muro_Div_Zocalo"), root,
                 lambda p: Vector((24.40 if p.x > 20.0 else p.x, p.y, p.z)))

    # Asentar equipos flotantes NE y zocalo Este en losa Z=3.89 (antigua PB_Azotea_NE_Plataforma removida)
    caja_ne = bpy.data.objects.get("Azotea_NE_Caja_Negra_Cables")
    if caja_ne is not None:
        dz_caja = 3.89 - b_bbox(caja_ne, ri)[4]
        shift_obj_b(caja_ne, root, dz=dz_caja)
        print(f"[INT_09] Seated Azotea_NE_Caja_Negra_Cables dz={dz_caja:.3f} -> zmin=3.89", flush=True)
    mastil_ne = bpy.data.objects.get("Azotea_NE_DirecTV_Mastil")
    plato_ne = bpy.data.objects.get("Azotea_NE_DirecTV_Plato")
    if mastil_ne is not None:
        dz_dtv = 3.89 - b_bbox(mastil_ne, ri)[4]
        shift_obj_b(mastil_ne, root, dz=dz_dtv)
        if plato_ne is not None and plato_ne.parent != mastil_ne:
            shift_obj_b(plato_ne, root, dz=dz_dtv)
        print(f"[INT_09] Seated Azotea_NE_DirecTV_Mastil+Plato dz={dz_dtv:.3f} -> zmin=3.89", flush=True)
    edit_verts_b(bpy.data.objects.get("Azotea_Este_Semimuro_Zocalo_Rojo"), root,
                 lambda p: Vector((p.x, p.y, p.z - 0.31 if p.x >= 24.71 else p.z)))

    # B7b. Acera frontal comenzando exactamente donde comienza el muro amarillo (Y=-2.05, X=3.60)
    edit_verts_b(bpy.data.objects.get("Acera_Frontal_IUAC"), root,
                 lambda p: Vector((3.60 if p.x < 3.60 else p.x, -2.05 if p.y < -2.05 else p.y, p.z)))
    edit_verts_b(bpy.data.objects.get("Acera_Frontal_IUAC_Brocal_Der"), root,
                 lambda p: Vector((30.31 if p.x < 30.31 else p.x, p.y + 1.15, p.z)))
    for nm in ("Jardinera_Cubica_Blanca_Torre", "Jardinera_Cubica_Blanca_Tierra"):
        shift_obj_b(bpy.data.objects.get(nm), root, dz=-0.14)
    # Plantas/arbustos dentro de la jardinera blanca cubica junto a la torre
    for o in bpy.data.objects:
        if o.type == "MESH" and o.data and o.data.vertices and not o.name.startswith("Jardinera_Cubica_Blanca"):
            if o.name in ("Torre_Zocalo_Lavado_Curvo", "Torre_Zocalo_Lavado_FlancoDer", "IUAC_Pasaje_Piso"):
                continue
            bb_p = b_bbox(o, ri)
            cx_p, cy_p = 0.5 * (bb_p[0] + bb_p[1]), 0.5 * (bb_p[2] + bb_p[3])
            if 0.15 <= cx_p <= 0.85 and -1.05 <= cy_p <= -0.35 and 0.45 <= bb_p[4] <= 0.85:
                shift_obj_b(o, root, dz=-0.14)
    for nm in ("Torre_Zocalo_Lavado_Curvo", "Torre_Zocalo_Lavado_FlancoDer"):
        edit_verts_b(bpy.data.objects.get(nm), root,
                     lambda p: Vector((p.x, p.y, -0.14 if p.z < 0.02 else p.z)))
    edit_verts_b(bpy.data.objects.get("IUAC_Pasaje_Piso"), root,
                 lambda p: Vector((p.x, p.y, -0.14 if p.z < -0.02 else p.z)))
    for i in range(1, 10):
        edit_verts_b(bpy.data.objects.get(f"Estac_Linea_IUAC_{i:03d}"), root,
                     lambda p: Vector((p.x, -2.20 if p.y > -4.0 else p.y, p.z)))

    # B8. Arboles exteriores Este (+3.50 m para despejar completamente u2..u3 y u6..u7)
    for nm in (
        "Entorno_Arbol_01", "Entorno_Arbol_02", "Entorno_Arbol_03",
        "Entorno_Arbol_Copa_Densa_01", "Entorno_Arbol_Copa_Densa_02", "Entorno_Arbol_Copa_Densa_03",
    ):
        shift_obj_b(bpy.data.objects.get(nm), root, dx=3.50)

    print(f"[INT_09] B) Facade 34v built, rm_old_ext={rm_old_ext}, del_bar_faces={del_bar_faces}", flush=True)

    # -----------------------------------------------------------------------
    # C. ANEXAR E INTEGRAR MODULO AISLADO 02B EN (+3.44, +0.44, 0.00)
    # -----------------------------------------------------------------------
    with bpy.data.libraries.load(str(PB_02B_PATH), link=False) as (data_from, data_to):
        data_to.scenes = [data_from.scenes[0]]
    pb_scene = data_to.scenes[0]
    assert pb_scene is not None, "Failed to load scene from 02B"

    active_objs = set()
    def walk_active(lc):
        if lc.exclude or lc.collection.hide_render:
            return
        for o in lc.collection.objects:
            active_objs.add(o)
        for ch in lc.children:
            walk_active(ch)
    walk_active(pb_scene.view_layers[0].layer_collection)

    template_objs = set()
    def add_col_objs_rec(col):
        for o in col.objects:
            template_objs.add(o)
        for ch in col.children:
            add_col_objs_rec(ch)

    for col in bpy.data.collections:
        if "Tpl" in col.name or "Template" in col.name:
            add_col_objs_rec(col)
    for o in list(active_objs):
        if o.instance_collection is not None:
            add_col_objs_rec(o.instance_collection)

    pb_col = bpy.data.collections.new("PB_Ala_Este_02B_Integrada")
    col_slot.children.link(pb_col)
    pb_ceil_col = bpy.data.collections.new("PB_02B_Techos_LED")
    pb_col.children.link(pb_ceil_col)

    tled_root = next((o for o in active_objs if o.name == "02_Techos_LED"), None)
    tled_tree = set()
    if tled_root is not None:
        q = [tled_root]
        while q:
            cur = q.pop()
            tled_tree.add(cur)
            q.extend(list(cur.children))

    linked_objs = []
    skipped_aux = 0
    for o in active_objs:
        if o in template_objs:
            continue
        if o.type == "CAMERA":
            skipped_aux += 1
            continue
        if o.name in ("Recorrido_IUAC_Path", "Camara_Objetivo"):
            skipped_aux += 1
            continue
        if o.type == "LIGHT" and o.data and o.data.type == "SUN":
            skipped_aux += 1
            continue
        linked_objs.append(o)
    print(f"[INT_09] C) Linking {len(linked_objs)} interior-only objects from 02B (skipped_aux={skipped_aux})", flush=True)

    for o in linked_objs:
        target = pb_ceil_col if o in tled_tree else pb_col
        if o.name not in target.objects:
            target.objects.link(o)

    anchor = bpy.data.objects.new("_Anchor_PB_Ala_Este_02B", None)
    anchor.parent = root
    anchor.matrix_parent_inverse.identity()
    anchor.location = (3.44, 0.44, 0.00)
    pb_col.objects.link(anchor)

    parented_roots = 0
    for o in linked_objs:
        if o.parent is None:
            o.parent = anchor
            o.matrix_parent_inverse.identity()
            parented_roots += 1
    for o in linked_objs:
        o.update_tag(refresh={"OBJECT"})

    bpy.context.view_layer.update()
    bpy.context.evaluated_depsgraph_get().update()

    # C5. Limpieza puntual sobre copia anexada (NO toca el archivo aislado 02B!)
    rm_02b_overlap = 0
    dup_front = {"Mesh_0", "Mesh_458"} | {f"Mesh_{i}" for i in range(80, 108)}
    for o in list(linked_objs):
        if o.name in dup_front and o.name in bpy.data.objects:
            remove_obj(o)
            rm_02b_overlap += 1

    # Recortar tira interior Mesh_4054 de 02B para no sobresalir por esquina exterior u2..u3 (X=34.09)
    m4054 = bpy.data.objects.get("Mesh_4054")
    if m4054 is not None:
        edit_verts_b(m4054, root, lambda p: Vector((33.75 if p.x > 33.75 else p.x, p.y, p.z)))

    # Bajar techo y LEDs de Hall Central (Mesh_1089..1101) dz = -0.82 m (Z 4.26 -> 3.44)
    shifted_hall_ceil = 0
    for i in range(1089, 1102):
        o = bpy.data.objects.get(f"Mesh_{i}")
        if o and o in tled_tree:
            shift_obj_b(o, root, dz=-0.82)
            shifted_hall_ceil += 1

    bpy.context.view_layer.update()

    # Clamping pb.z <= 3.44 en todo Paredes_Puertas_Ventanas y toda malla de PB_Ala_Este_02B_Integrada
    clamped_z_objs = 0
    clamped_z_verts = 0
    pb_all = collect_col_objs(pb_col)
    for o in pb_all:
        if o.type != "MESH" or not o.data or not o.data.vertices:
            continue
        bb = b_bbox(o, ri)
        if bb[5] > 3.4401:
            n = edit_verts_b(o, root, lambda p: Vector((p.x, p.y, 3.44 if p.z > 3.44 else p.z)))
            if n:
                clamped_z_objs += 1
                clamped_z_verts += n

    # Asegurar techos y luces interiores visibles
    for o in pb_all:
        if o in tled_tree or o.type == "LIGHT":
            o.hide_viewport = False
            o.hide_render = False

    bpy.data.scenes.remove(pb_scene)

    # Limpiar colecciones no referenciadas por escena ni instance_collection
    used_cols = set()
    def mark_col(c):
        if c in used_cols:
            return
        used_cols.add(c)
        for ch in c.children:
            mark_col(ch)
        for ob in c.objects:
            if ob.instance_collection:
                mark_col(ob.instance_collection)
    mark_col(bpy.context.scene.collection)
    rm_unused_cols = 0
    for c in list(bpy.data.collections):
        if c not in used_cols:
            bpy.data.collections.remove(c)
            rm_unused_cols += 1

    # Deduplicar imagenes empaquetadas por SHA-256 (sin decodificar pixeles)
    sha_map = {}
    remap_im = {}
    for im in list(bpy.data.images):
        if not im.packed_file:
            continue
        h = hashlib.sha256(im.packed_file.data).hexdigest()
        if h in sha_map:
            remap_im[im] = sha_map[h]
        else:
            sha_map[h] = im
    if remap_im:
        for mat in bpy.data.materials:
            if mat.use_nodes and mat.node_tree:
                for n in mat.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image in remap_im:
                        n.image = remap_im[n.image]
        for im in list(remap_im.keys()):
            if im.users == 0:
                bpy.data.images.remove(im)

    # Resolver imagenes sin empaquetar (pack si existen en disco, o remapear a homóloga empaquetada si son refs muertas 0x0)
    import re
    packed_imgs = [im for im in bpy.data.images if im.packed_file]
    fixed_unpacked = []
    for im in list(bpy.data.images):
        if im.source != "FILE" or im.packed_file:
            continue
        abs_fp = Path(bpy.path.abspath(im.filepath)) if im.filepath else None
        if abs_fp and abs_fp.is_file():
            im.pack()
            fixed_unpacked.append((im.name, "packed"))
            continue
        base = re.sub(r"\.\d+$", "", im.name)
        prefix = re.sub(r"\d+$", "", base.split("_")[0].lower())
        cand = next((p for p in packed_imgs if re.sub(r"\.\d+$", "", p.name).lower() == base.lower()), None)
        if cand is None and prefix:
            cand = next((p for p in packed_imgs if p.name.lower().startswith(prefix)), None)
        if cand is not None:
            for mat in bpy.data.materials:
                if mat.use_nodes and mat.node_tree:
                    for n in mat.node_tree.nodes:
                        if n.type == "TEX_IMAGE" and n.image == im:
                            n.image = cand
            fixed_unpacked.append((im.name, f"remapped->{cand.name}"))
            bpy.data.images.remove(im)
        elif im.size[0] == 0 and im.size[1] == 0:
            for mat in bpy.data.materials:
                if mat.use_nodes and mat.node_tree:
                    for n in mat.node_tree.nodes:
                        if n.type == "TEX_IMAGE" and n.image == im:
                            n.image = None
            fixed_unpacked.append((im.name, "unlinked_dead_0x0"))
            bpy.data.images.remove(im)
    if fixed_unpacked:
        print(f"[INT_09] Fixed unpacked images: {fixed_unpacked}", flush=True)

    purge_orphans()
    bpy.context.view_layer.update()

    # -----------------------------------------------------------------------
    # D. ASERCIONES OBLIGATORIAS
    # -----------------------------------------------------------------------
    n3 = bpy.data.objects.get("Auditorio_Silla_F01_N3")
    assert n3 is not None, "Missing Auditorio_Silla_F01_N3"
    n3_b = ri @ n3.matrix_world.translation
    print(f"[CHECK] Auditorio_Silla_F01_N3 local-B = ({n3_b.x:.3f}, {n3_b.y:.3f}, {n3_b.z:.3f})", flush=True)
    assert 34.50 <= n3_b.y <= 34.75, f"Auditorio_Silla_F01_N3 B.y={n3_b.y:.3f} fuera de [34.50, 34.75]"

    tpl_ch = bpy.data.collections.get("Coord_Tpl_chair_visitor_alt")
    assert tpl_ch is not None, "Missing Coord_Tpl_chair_visitor_alt"
    bad_p = [(o.name, o.parent.name) for o in tpl_ch.objects if o.parent == anchor or (o.name == "Coord_Silla_Visita_Estud_Root" and o.parent is not None)]
    print(f"[CHECK] Coord_Tpl_chair_visitor_alt bad_parents={bad_p}", flush=True)
    assert not bad_p, f"Bad template parents: {bad_p}"

    max_pb_z = max(b_bbox(o, ri)[5] for o in collect_col_objs(pb_col) if o.type == "MESH" and o.data and len(o.data.vertices) > 0)
    print(f"[CHECK] max pb.z in PB_Ala_Este_02B_Integrada = {max_pb_z:.3f} (<= 3.45)", flush=True)
    assert max_pb_z <= 3.45, f"PB roof piercing! max_pb_z={max_pb_z:.3f}"

    front_bleed = []
    stale_mw_cnt = 0
    for o in collect_col_objs(pb_col):
        if o.type != "MESH" or not o.data or not len(o.data.vertices):
            continue
        mw_ex = exact_world_matrix(o)
        if (mw_ex.translation - o.matrix_world.translation).length > 0.05:
            stale_mw_cnt += 1
        bb = b_bbox(o, ri)
        if bb[2] < 0.40:
            top = o
            while top.parent is not None:
                top = top.parent
            front_bleed.append((o.name, round(bb[2], 3), round(bb[3], 3), top.name))
    print(f"[CHECK] 02B stale_mw_cnt={stale_mw_cnt} | meshes with exact B.ymin < 0.40: {len(front_bleed)} {front_bleed[:10]}", flush=True)
    assert not front_bleed, f"Exterior/front bleed from 02B detected: {front_bleed[:10]}"

    bad_ext_names = [o.name for o in bpy.data.objects if o.name.startswith(("RecP_Ext_", "Puerta_w_rec_s_"))]
    print(f"[CHECK] RecP_Ext_/Puerta_w_rec_s_ remaining: {len(bad_ext_names)}", flush=True)
    assert not bad_ext_names, f"Forbidden exterior/door objects remain: {bad_ext_names[:10]}"

    az_obj = bpy.data.objects.get("PB_Azotea_Este_Modificada_34v")
    az_mats = [m.name for m in az_obj.data.materials if m] if az_obj and az_obj.data else []
    print(f"[CHECK] PB_Azotea_Este_Modificada_34v mats = {az_mats}", flush=True)
    assert "Membrana_Azotea_Rojo_Terracota_PBR" in az_mats, f"Wrong roof mat on 34v: {az_mats}"

    zf_obj = bpy.data.objects.get("INT_FINAL_Zocalo_Fundacion")
    zf_xmax = b_bbox(zf_obj, ri)[1] if zf_obj else -999.0
    print(f"[CHECK] INT_FINAL_Zocalo_Fundacion B.xmax = {zf_xmax:.3f} (<= 20.66)", flush=True)
    assert zf_xmax <= 20.66, f"Foundation protrudes past 20.65: {zf_xmax:.3f}"

    for slab_nm in ("PB_Azotea_Este_Modificada_34v", "PB_Fundacion_Este_Modificada_34v"):
        sl = bpy.data.objects.get(slab_nm)
        assert sl is not None, f"Missing {slab_nm}"
        bad_faces = []
        mw_sl = exact_world_matrix(sl)
        for fi, f in enumerate(sl.data.polygons):
            c = ri @ (mw_sl @ f.center)
            if (c.x > 30.26 and c.y < 6.58) or (c.x > 31.01 and 10.57 < c.y < 19.30) or (c.x > 33.55 and 10.57 < c.y < 27.19):
                bad_faces.append((fi, round(c.x, 2), round(c.y, 2)))
        print(f"[CHECK] {slab_nm} notch_bad_faces = {len(bad_faces)} (quads={len(sl.data.polygons)})", flush=True)
        assert not bad_faces, f"{slab_nm} has faces in exterior notches: {bad_faces[:10]}"

    bar_chk = bpy.data.objects.get("IUAC_Barandal_Azotea")
    bad_bar = []
    if bar_chk and bar_chk.data:
        mw_b = exact_world_matrix(bar_chk)
        for fi, f in enumerate(bar_chk.data.polygons):
            c = ri @ (mw_b @ f.center)
            if c.x > 29.0 and c.y > 1.70:
                bad_bar.append((fi, round(c.x, 2), round(c.y, 2)))
    print(f"[CHECK] IUAC_Barandal_Azotea orphan_se_faces = {len(bad_bar)}", flush=True)
    assert not bad_bar, f"Orphan rail faces remain in SE notch: {bad_bar[:10]}"

    # Verificar CERO solape 3D entre copings y entre muros 34v
    def _check_no_overlap(prefix: str) -> None:
        items = [(o.name, b_bbox(o, ri)) for o in bpy.data.objects if o.name.startswith(prefix) and o.type == "MESH"]
        overlaps = []
        for i in range(len(items)):
            n1, a = items[i]
            for j in range(i + 1, len(items)):
                n2, b = items[j]
                ox = min(a[1], b[1]) - max(a[0], b[0])
                oy = min(a[3], b[3]) - max(a[2], b[2])
                oz = min(a[5], b[5]) - max(a[4], b[4])
                if ox > 1e-4 and oy > 1e-4 and oz > 1e-4:
                    overlaps.append((n1, n2, round(ox, 4), round(oy, 4), round(oz, 4)))
        print(f"[CHECK] {prefix} count={len(items)} 3D_overlaps={len(overlaps)} {overlaps[:5]}", flush=True)
        assert not overlaps, f"3D overlaps in {prefix}: {overlaps[:10]}"

    _check_no_overlap("IUAC_34v_Coping_")
    _check_no_overlap("IUAC_34v_Muro_")

    r34 = bpy.data.objects.get("IUAC_34v_Barandal_Azotea")
    assert r34 is not None and r34.data and any(m and m.name == "Rojo_Oxido_Metal_2026" for m in r34.data.materials), "Missing IUAC_34v_Barandal_Azotea with Rojo_Oxido_Metal_2026"

    mdiv = bpy.data.objects.get("Azotea_Muro_Divisorio_Airside")
    mdiv_xmax = b_bbox(mdiv, ri)[1] if mdiv else -999.0
    print(f"[CHECK] Azotea_Muro_Divisorio_Airside B.xmax = {mdiv_xmax:.3f} (expected 42.16)", flush=True)
    assert 42.15 <= mdiv_xmax <= 42.17, f"Azotea_Muro_Divisorio_Airside xmax={mdiv_xmax:.3f} != 42.16"

    mrem = bpy.data.objects.get("IUAC_34v_Muro_Div_Remate_E")
    assert mrem is not None, "Missing IUAC_34v_Muro_Div_Remate_E"
    mrem_bb = b_bbox(mrem, ri)
    print(f"[CHECK] IUAC_34v_Muro_Div_Remate_E X[{mrem_bb[0]:.3f},{mrem_bb[1]:.3f}] Z[{mrem_bb[4]:.3f},{mrem_bb[5]:.3f}]", flush=True)
    assert 42.45 <= mrem_bb[1] <= 42.47 and 4.38 <= mrem_bb[4] <= 4.40 and 5.79 <= mrem_bb[5] <= 5.81, f"Bad Muro_Div_Remate_E bbox: {mrem_bb}"

    bot = bpy.data.objects.get("Azotea_Muro_Div_Botagua")
    bot_xmax = b_bbox(bot, ri)[1] if bot else -999.0
    print(f"[CHECK] Azotea_Muro_Div_Botagua B.xmax = {bot_xmax:.3f} (expected 42.46)", flush=True)
    assert 42.45 <= bot_xmax <= 42.47, f"Azotea_Muro_Div_Botagua xmax={bot_xmax:.3f} != 42.46"

    bar_xmax = b_bbox(bar_chk, ri)[1] if bar_chk else -999.0
    print(f"[CHECK] IUAC_Barandal_Azotea B.xmax = {bar_xmax:.3f} (<= 30.36)", flush=True)
    assert bar_xmax <= 30.36, f"IUAC_Barandal_Azotea protrudes past alero: {bar_xmax:.3f}"

    for eq_nm in ("Azotea_NE_Caja_Negra_Cables", "Azotea_NE_DirecTV_Mastil"):
        eq_o = bpy.data.objects.get(eq_nm)
        assert eq_o is not None, f"Missing {eq_nm}"
        eq_zmin = b_bbox(eq_o, ri)[4]
        print(f"[CHECK] {eq_nm} B.zmin = {eq_zmin:.3f} (expected 3.89)", flush=True)
        assert abs(eq_zmin - 3.89) <= 0.01, f"{eq_nm} floating! zmin={eq_zmin:.3f}"

    assert bpy.data.objects.get("IUAC_Reflectores_LED") is None and bpy.data.objects.get("IUAC_Reflectores_Soportes") is None, "SE alero floodlights still present"
    alero_muro = bpy.data.objects.get("IUAC_34v_Muro_u0_u1_Alero")
    assert alero_muro is not None and b_bbox(alero_muro, ri)[5] <= 3.451, f"IUAC_34v_Muro_u0_u1_Alero zmax={b_bbox(alero_muro, ri)[5] if alero_muro else None}"
    m4054_chk = bpy.data.objects.get("Mesh_4054")
    if m4054_chk is not None:
        m4054_xmax = b_bbox(m4054_chk, ri)[1]
        print(f"[CHECK] Mesh_4054 B.xmax = {m4054_xmax:.3f} (<= 33.76)", flush=True)
        assert m4054_xmax <= 33.76, f"Mesh_4054 protrudes past u2..u3: {m4054_xmax:.3f}"

    ac_obj = bpy.data.objects.get("Acera_Frontal_IUAC")
    ac_bb = b_bbox(ac_obj, ri)
    print(f"[CHECK] Acera_Frontal_IUAC X[{ac_bb[0]:.2f},{ac_bb[1]:.2f}] Y[{ac_bb[2]:.2f},{ac_bb[3]:.2f}]", flush=True)
    assert abs(ac_bb[0] - 3.60) < 0.02 and abs(ac_bb[2] - (-2.05)) < 0.02, f"Unexpected Acera_Frontal_IUAC bbox: {ac_bb}"

    for vcol in ("B1_Vialidad_Reconstruida_WGS84", "Realismo_Vialidad_Bloque3_SEG09C", "Realismo_Vias_Acceso_Hangares_Oeste"):
        assert bpy.data.collections.get(vcol) is not None, f"Missing Vialidad collection {vcol}"

    # Defaults seguros de render para evitar 4096 spp accidentales en CPU
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 64
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.02
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"

    unpacked = [im.name for im in bpy.data.images if im.source == "FILE" and not im.packed_file]
    print(f"[CHECK] unpacked images = {len(unpacked)} {unpacked[:5]}", flush=True)
    assert len(unpacked) == 0, f"Unpacked images remain: {unpacked[:10]}"

    for req_col in (
        "M1_PA_Planta_Alta_Integrada", "M5_APP_Simulador_Interior",
        "M2_TWR_Interior_Realista", "02_Ext_Torre_Vidrio_y_TWR",
        "03_Ext_Cuerpo_Central_BAER", "04_Ext_Ala_Izquierda_Guardia",
    ):
        assert bpy.data.collections.get(req_col) is not None, f"Missing protected collection {req_col}"

    bpy.ops.wm.save_as_mainfile(filepath=str(MAESTRO_PATH), compress=True)
    size_after = MAESTRO_PATH.stat().st_size / 1e6
    summary = {
        "size_mb_before": round(size_before, 2),
        "size_mb_after": round(size_after, 2),
        "objs_total": len(bpy.data.objects),
        "meshes_total": len(bpy.data.meshes),
        "images_total": len(bpy.data.images),
        "linked_02b_objs": len(linked_objs),
        "parented_roots": parented_roots,
        "rm_02b_overlap": rm_02b_overlap,
        "shifted_hall_ceil": shifted_hall_ceil,
        "clamped_z_objs": clamped_z_objs,
        "clamped_z_verts": clamped_z_verts,
        "rm_unused_cols": rm_unused_cols,
        "dedup_imgs": len(remap_im),
        "max_pb_z": round(max_pb_z, 3),
        "auditorio_n3_b": [round(n3_b.x, 3), round(n3_b.y, 3), round(n3_b.z, 3)],
        "bano_norte_ext_wall_y": [35.75, 36.05],
        "azotea_34v_z": [3.45, 3.89],
        "azotea_34v_mats": az_mats,
        "zocalo_fundacion_xmax": round(zf_xmax, 3),
        "front_bleed_02b": len(front_bleed),
        "skipped_aux_02b": skipped_aux,
    }
    print("[INT_09_DONE]", json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
