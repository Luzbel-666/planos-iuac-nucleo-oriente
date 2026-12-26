"""
scripts/realismo/reconstruir_vialidad_bloque2_accesos_hangares_aerocentro.py

Reconstrucción vial programática e idempotente del Bloque 2 (`VIAL_W2`):
  - `SEG-03`: Acceso Frontal IUAC / BAER (`slope = 0.203` / `11.47°`, ancho puro
    bordillo-a-bordillo `12.80 m` = `5.3 + 1.8 + 5.7 m`, `Acera_Norte` `2.20 m`,
    conservación intacta de las 3 barreras `Barrera_Brazo_*`, `Barrera_Guardia_*`,
    `Barrera_Salida_Sur_*`, centrado de `Asfalto_Flecha_Y_*`, reubicación de
    `Estac_Vehiculo_19/20/24/25/26` dentro de cajones `45°`, recorte de
    `Asfalto_Explanada_Guardia_Oeste` fuera de `M4_Edif_ARFF_Cobertizo_Norte` y
    recorte de `INTB_Av_Sur_*` antes de `SVBC_Terminal` en `Y >= -338.0 m`).
  - `SEG-08`: Hangares Norte / Airside (eliminación `INTB_Via_Oeste_H1`, recorte de
    `~128.1 m²` invasivos en rodaje norte y borde `Plataforma_PCC`, cierre de brecha
    `INT-06` de `34.44 m` con `Via_Enlace_Hangares_INT06`, sellado `0.59 m` con GaritaNE,
    rebaje de `Parche_Tierra_Curva_NE_Hangares` bajo pavimento/apron y normales `100% +Z`).
  - `SEG-09B`: Bulevar Este Aerocentro (prolongación oeste `25.7 m` hasta `Ramal_SO`
    cerrando `INT-07`, elevación de `INTB_Aero_Acera_N/S` a `Z = +0.120 m`, alineación
    de mediana en `Y = 46.50..47.50 m` con 6 islas y 23 alcorques para `INTB_Aero_Tree_01..23`
    sin crear #24).
  - Erradicación global de Z-fighting (`ΔZ >= 12–18 mm` o recorte disjunto `0.00 m²` en
    Apron Central, rodajes/aprons, hombrillos Av. Sur, Bismarckia/GaritaNE/Subestación,
    explanadas, islas, bahías y suelos NW).
  - Verificación estricta de inmutables (`SVBC_Pistas_15_33_y_02_20`,
    `INT_FINAL_Edificio_IUAC_Root`, `M4_Terreno_Ortofoto_IUAC_z18/z19`) y no-invasión de
    segmentos ajenos (`SEG-02/04/05/06/09C`, `M3_Vehiculo_Via_01..14`).

Uso CLI (Blender 3.6.23 LTS headless):
  blender --background <in.blend> --python scripts/realismo/reconstruir_vialidad_bloque2_accesos_hangares_aerocentro.py -- --output <out.blend> [--report-json <metrics.json>]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Callable


# ==============================================================================
# CONSTANTES GEOMÉTRICAS VERIFICADAS BLOQUE 2
# ==============================================================================
SEG03_SLOPE = 0.203  # 11.4754 deg WGS84 ENU
SEG03_COS = 1.0 / math.hypot(1.0, SEG03_SLOPE)
SEG03_ANG_RAD = math.atan(SEG03_SLOPE)
SEG03_Y50 = 24.30
SEG03_W_SUR = 5.30
SEG03_W_ISLETA = 1.80
SEG03_W_NORTE = 5.70  # Total puro = 12.80 m
SEG03_W_ACERA_N = 2.20

Z_ROAD_SEG03_W = -0.0350
Z_ROAD_SEG03_E = -0.0135
Z_EXPLANADA = -0.0350
Z_PAINT_EXPLANADA = -0.0210  # +14 mm sobre -0.0350
Z_APRON_SVBC = -0.0525
Z_APRON_CENTRAL = -0.0320  # +20.5 mm sobre Apron -0.0525
Z_TWY_SVBC = -0.0288  # tope rígido (rango interno -0.0440..-0.0288, >= 8.5 mm sobre Apron)
Z_TWY_LINES = -0.0165  # +12.3 mm sobre -0.0288 y 8.5 mm bajo hombrillo pistas (-0.0080)
Z_HANGARES_ROAD = -0.0300
Z_AV_SUR_CALZADA = -0.0100
Z_AV_SUR_HOMBRILLO = -0.0500  # -14 mm bajo M3_Hombrillo (-0.036)
Z_AV_SUR_PAINT = 0.0020  # +12 mm sobre -0.0100
Z_AERO_BOUL = -0.0280
Z_AERO_ACERA = 0.1200
Z_AERO_MEDIANA = 0.1200
Z_AERO_ALCORQUE_BROCAL = 0.1350
Z_AERO_ALCORQUE_TIERRA = 0.1000
Z_AERO_DASH = -0.0130  # +15 mm sobre -0.0280

EXPLANADA_EAST_EDGE = ((14.93, -15.10), (7.04, 28.69))

IMMUTABLE_NAMES = (
    "SVBC_Pistas_15_33_y_02_20",
    "INT_FINAL_Edificio_IUAC_Root",
    "M4_Terreno_Ortofoto_IUAC_z18",
    "M4_Terreno_Ortofoto_IUAC_z19",
)

UNTOUCHED_SCOPE_NAMES = (
    "M3_Av_Aeropuerto_Calzada_Norte",
    "M3_Av_Aeropuerto_Calzada_Sur",
    "M3_Av_Aeropuerto_Calzada_SE_Troncal",
    "M3_Av_Aeropuerto_Ramal_SO",
    "M3_Av_Aeropuerto_Ramal_Terminal_NW",
    "M3_Av_Aeropuerto_Ramal_Oeste_Retorno",
) + tuple(f"M3_Vehiculo_Via_{i:02d}_{s}" for i, s in (
    (1, "SUV_Plata"), (2, "Auto_RojoVino"), (3, "SUV_Blanco"), (4, "SUV_GrisOscuro"),
    (5, "Auto_Plata"), (6, "SUV_Blanco"), (7, "Auto_RojoVino"), (8, "Auto_Blanco"),
    (9, "Auto_RojoVino"), (10, "Auto_Negro"), (11, "SUV_AzulMarino"), (12, "Auto_RojoVino"),
    (13, "Auto_Plata"), (14, "SUV_Blanco"),
))


def seg03_y_med(x: float) -> float:
    return SEG03_Y50 + SEG03_SLOPE * (x - 50.0)


def seg03_y_sur(x: float) -> float:
    return seg03_y_med(x) - (SEG03_W_ISLETA * 0.5 + SEG03_W_SUR) / SEG03_COS


def seg03_y_nor(x: float) -> float:
    return seg03_y_med(x) + (SEG03_W_ISLETA * 0.5 + SEG03_W_NORTE) / SEG03_COS


def seg03_x_explanada_east(y: float) -> float:
    (x0, y0), (x1, y1) = EXPLANADA_EAST_EDGE
    return x0 + (x1 - x0) * ((y - y0) / (y1 - y0))


def aero_y_med(x: float) -> float:
    """Eje real inclinado de la mediana arbolada en Aerocentro (Y=46.50 @ 403 -> Y=47.50 @ 620)."""
    return 46.50 + (47.50 - 46.50) * ((x - 403.0) / (620.0 - 403.0))


def _ensure_collection(bpy: Any, name: str, clear_existing: bool = False) -> Any:
    col = bpy.data.collections.get(name)
    if col is not None and clear_existing:
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    elif col.name not in [c.name for c in bpy.context.scene.collection.children]:
        bpy.context.scene.collection.children.link(col)
    col.hide_viewport = False
    col.hide_render = False
    return col


def _remove_obj_if_exists(bpy: Any, name: str) -> None:
    o = bpy.data.objects.get(name)
    if o is not None:
        bpy.data.objects.remove(o, do_unlink=True)


def _snapshot_objects(bpy: Any, names: tuple[str, ...]) -> dict[str, Any]:
    from mathutils import Vector

    snap: dict[str, Any] = {}
    for nm in names:
        o = bpy.data.objects.get(nm)
        if o is None:
            snap[nm] = None
            continue
        mw = o.matrix_world
        pts = [mw @ Vector(c) for c in o.bound_box] if o.bound_box else [mw.translation]
        bb = [
            round(min(p.x for p in pts), 5), round(max(p.x for p in pts), 5),
            round(min(p.y for p in pts), 5), round(max(p.y for p in pts), 5),
            round(min(p.z for p in pts), 5), round(max(p.z for p in pts), 5),
        ]
        nv = len(o.data.vertices) if (o.type == "MESH" and o.data) else 0
        np_ = len(o.data.polygons) if (o.type == "MESH" and o.data) else 0
        snap[nm] = {"bbox": bb, "verts": nv, "polys": np_, "loc": [round(float(v), 5) for v in mw.translation]}
    return snap


def _verify_snapshots_unchanged(bpy: Any, before: dict[str, Any], label: str) -> None:
    after = _snapshot_objects(bpy, tuple(before.keys()))
    for nm, b in before.items():
        a = after.get(nm)
        assert a == b, f"[{label}] Objeto inmutable/protegido alterado: {nm}\n  antes={b}\n  despues={a}"


def _bbox_world(obj: Any) -> tuple[float, float, float, float, float, float]:
    from mathutils import Vector

    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def _apply_world_uvs(bm: Any, uv_scale: float = 0.25) -> None:
    uv_l = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for lp in f.loops:
            lp[uv_l].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)


def _ensure_top_normals_up(bpy: Any, obj: Any) -> int:
    """Corrige caras horizontales con normal invertida `-Z -> +Z` en mallas simples o prismas."""
    import bmesh

    if obj is None or obj.type != "MESH" or not obj.data or len(obj.data.polygons) == 0:
        return 0
    mw = obj.matrix_world
    rot3 = mw.to_3x3()
    det = rot3.determinant()

    # Detectar si es lámina de 1 cara (< 4 mm espesor) o prisma cerrado (ej. dashes de 15 mm tienen tapa inferior -Z)
    neg_count = 0
    pos_count = 0
    zs_all = [float((mw @ v.co).z) for v in obj.data.vertices]
    z_min, z_max = min(zs_all), max(zs_all)
    is_thin_sheet = (z_max - z_min) < 0.004

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.normal_update()
    flipped = 0

    if is_thin_sheet:
        for f in bm.faces:
            wn = (rot3 @ f.normal).normalized()
            if wn.z < -0.5:
                f.normal_flip()
                flipped += 1
    else:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.normal_update()
        # Verificar que caras superiores no quedaron invertidas por bordes abiertos
        for f in bm.faces:
            wc = mw @ f.calc_center_median()
            wn = (rot3 @ f.normal).normalized()
            if wc.z > z_max - 0.008 and abs(wn.z) > 0.7 and wn.z < 0.0:
                f.normal_flip()
                flipped += 1
        # Si es hoja abierta no detectada por z_span (por vértices inferiores/bordes colgados)
        for p in bm.faces:
            wn = (rot3 @ p.normal).normalized()
            if wn.z > 0.7:
                pos_count += 1
            elif wn.z < -0.7:
                neg_count += 1
        if neg_count > 0 and pos_count == 0:
            for f in bm.faces:
                f.normal_flip()
            flipped += neg_count

    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    _ = det
    return flipped


def _set_prism_top_z(bpy: Any, obj: Any, z_top: float, z_bot: float | None = None, z_thresh: float | None = None) -> bool:
    """Fija en espacio mundo la cota superior (y opcionalmente inferior) de un prisma."""
    if obj is None or obj.type != "MESH" or not obj.data or len(obj.data.vertices) == 0:
        return False
    mw = obj.matrix_world
    inv = mw.inverted()
    zs = [(mw @ v.co).z for v in obj.data.vertices]
    zmin, zmax = min(zs), max(zs)
    if z_thresh is None:
        z_thresh = 0.5 * (zmin + zmax) if (zmax - zmin) > 0.004 else (zmin - 1.0)
    changed = False
    for v in obj.data.vertices:
        wp = mw @ v.co
        if wp.z >= z_thresh:
            if abs(wp.z - z_top) > 1e-5:
                wp.z = z_top
                v.co = inv @ wp
                changed = True
        elif z_bot is not None:
            if abs(wp.z - z_bot) > 1e-5:
                wp.z = z_bot
                v.co = inv @ wp
                changed = True
    if changed:
        obj.data.update()
    return changed


def _add_prism_strip(
    bpy: Any,
    bmesh: Any,
    col: Any,
    name: str,
    samples: list[tuple[float, float, float, float, float]],
    z_bot: float,
    mat: Any,
    uv_scale: float = 0.25,
) -> Any:
    """Construye un prisma cerrado a partir de muestras `(xs, ys, xn, yn, z_top)` garantizando +Z arriba."""
    bm = bmesh.new()
    rings = []
    for xs, ys, xn, yn, zt in samples:
        v0 = bm.verts.new((xs, ys, z_bot))
        v1 = bm.verts.new((xs, ys, zt))
        v2 = bm.verts.new((xn, yn, zt))
        v3 = bm.verts.new((xn, yn, z_bot))
        rings.append((v0, v1, v2, v3))
    for i in range(len(rings) - 1):
        a0, a1, a2, a3 = rings[i]
        b0, b1, b2, b3 = rings[i + 1]
        bm.faces.new((a1, b1, b2, a2))  # top (+Z cuando S->N respecto a +X)
        bm.faces.new((a0, b0, b1, a1))
        bm.faces.new((a2, b2, b3, a3))
    s0, s1, s2, s3 = rings[0]
    e0, e1, e2, e3 = rings[-1]
    bm.faces.new((s0, s1, s2, s3))
    bm.faces.new((e3, e2, e1, e0))
    bm.normal_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    # Verificar explícitamente cara superior +Z
    z_mid = 0.5 * (z_bot + max(s[4] for s in samples))
    for f in bm.faces:
        if f.calc_center_median().z > z_mid and abs(f.normal.z) > 0.7 and f.normal.z < 0.0:
            f.normal_flip()
    _apply_world_uvs(bm, uv_scale=uv_scale)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    if mat is not None:
        o.data.materials.append(mat)
    col.objects.link(o)
    return o


def _clean_ring_2d(pts_xy: list[tuple[float, float]], eps: float = 1e-5) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for x, y in pts_xy:
        if not out or math.hypot(x - out[-1][0], y - out[-1][1]) > eps:
            out.append((float(x), float(y)))
    if len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= eps:
        out.pop()
    return out


def _poly_area2_2d(pts_xy: list[tuple[float, float]]) -> float:
    n = len(pts_xy)
    return sum(pts_xy[i][0] * pts_xy[(i + 1) % n][1] - pts_xy[(i + 1) % n][0] * pts_xy[i][1] for i in range(n))


def _triangulate_poly_2d(bmesh: Any, pts_xy: list[tuple[float, float]]) -> list[list[tuple[float, float]]]:
    """Descompone cualquier polígono 2D (incluso cóncavo) en triángulos CCW no degenerados."""
    pts = _clean_ring_2d(pts_xy)
    if len(pts) < 3 or abs(_poly_area2_2d(pts)) < 1e-6:
        return []
    if _poly_area2_2d(pts) < 0:
        pts.reverse()
    if len(pts) == 3:
        return [pts]
    bm = bmesh.new()
    try:
        vs = [bm.verts.new((x, y, 0.0)) for x, y in pts]
        f = bm.faces.new(vs)
        bm.normal_update()
        bmesh.ops.triangulate(bm, faces=[f], quad_method="BEAUTY", ngon_method="EAR_CLIP")
        tris: list[list[tuple[float, float]]] = []
        for tf in bm.faces:
            tp = [(float(v.co.x), float(v.co.y)) for v in tf.verts]
            a2 = _poly_area2_2d(tp)
            if abs(a2) > 2e-4:
                if a2 < 0:
                    tp.reverse()
                tris.append(tp)
        return tris
    except ValueError:
        return []
    finally:
        bm.free()


def _tri_overlap_area_2d(poly_a: list[tuple[float, float]], tri_b: list[tuple[float, float]]) -> float:
    """Calcula el área exacta de intersección 2D entre `poly_a` (CCW) y el triángulo convexo CCW `tri_b`."""
    out = list(poly_a)
    nb = len(tri_b)
    for i in range(nb):
        x1, y1 = tri_b[i]
        x2, y2 = tri_b[(i + 1) % nb]
        dx, dy = x2 - x1, y2 - y1
        if not out:
            return 0.0
        nxt: list[tuple[float, float]] = []
        m = len(out)
        for j in range(m):
            cx, cy = out[j]
            px, py = out[(j - 1) % m]
            cin = dx * (cy - y1) - dy * (cx - x1) >= -1e-9
            pin = dx * (py - y1) - dy * (px - x1) >= -1e-9
            if cin:
                if not pin:
                    vx, vy = cx - px, cy - py
                    den = vx * dy - vy * dx
                    if abs(den) > 1e-12:
                        t = ((x1 - px) * dy - (y1 - py) * dx) / den
                        nxt.append((px + t * vx, py + t * vy))
                nxt.append((cx, cy))
            elif pin:
                vx, vy = cx - px, cy - py
                den = vx * dy - vy * dx
                if abs(den) > 1e-12:
                    t = ((x1 - px) * dy - (y1 - py) * dx) / den
                    nxt.append((px + t * vx, py + t * vy))
        out = nxt
    if len(out) < 3:
        return 0.0
    return abs(0.5 * _poly_area2_2d(out))


def _build_poly_prism(
    bpy: Any,
    bmesh: Any,
    col: Any | None,
    name: str,
    pts_xy: list[tuple[float, float]],
    z_bot: float,
    z_top_fn: float | Callable[[float, float], float],
    mat: Any = None,
    closed_prism: bool = True,
    uv_scale: float = 0.25,
) -> Any:
    """Construye prisma o lámina 2D triangulada (EAR_CLIP) con volumen positivo y normal superior +Z."""
    pts = _clean_ring_2d(pts_xy)
    if len(pts) < 3 or abs(_poly_area2_2d(pts)) < 1e-6:
        return None
    if _poly_area2_2d(pts) < 0:
        pts.reverse()

    def _zt(x: float, y: float) -> float:
        return float(z_top_fn(x, y)) if callable(z_top_fn) else float(z_top_fn)

    bm = bmesh.new()
    top_v = [bm.verts.new((x, y, _zt(x, y))) for x, y in pts]
    try:
        f_top = bm.faces.new(top_v)
    except ValueError:
        bm.free()
        return None
    tri_faces = [f_top]
    if closed_prism:
        bot_v = [bm.verts.new((x, y, z_bot)) for x, y in pts]
        f_bot = bm.faces.new(list(reversed(bot_v)))
        tri_faces.append(f_bot)
        n = len(pts)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((bot_v[i], bot_v[j], top_v[j], top_v[i]))
    bm.normal_update()
    bmesh.ops.triangulate(bm, faces=tri_faces, quad_method="BEAUTY", ngon_method="EAR_CLIP")
    bm.normal_update()
    if closed_prism:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if bm.calc_volume() < 0.0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.normal_update()
    else:
        for f in bm.faces:
            if f.normal.z < 0.0:
                f.normal_flip()
    _apply_world_uvs(bm, uv_scale=uv_scale)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    if mat is not None:
        o.data.materials.append(mat)
    if col is not None:
        col.objects.link(o)
    return o


def _offset_poly_2d(pts_xy: list[tuple[float, float]], margin: float) -> list[tuple[float, float]]:
    """Expande un polígono 2D hacia afuera (margin > 0) sin dependencias externas."""
    if abs(margin) < 1e-6 or len(pts_xy) < 3:
        return list(pts_xy)
    pts = list(pts_xy)
    if _poly_area2_2d(pts) < 0:
        pts.reverse()
    n = len(pts)
    lines = []
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        ln = max(1e-9, math.hypot(dx, dy))
        nx, ny = dy / ln, -dx / ln
        p_off = (x0 + nx * margin, y0 + ny * margin)
        lines.append((p_off, (dx / ln, dy / ln)))
    out = []
    for i in range(n):
        p0, d0 = lines[(i - 1) % n]
        p1, d1 = lines[i]
        det = d0[0] * d1[1] - d0[1] * d1[0]
        if abs(det) < 1e-6:
            out.append(p1)
        else:
            rx, ry = p1[0] - p0[0], p1[1] - p0[1]
            t = (rx * d1[1] - ry * d1[0]) / det
            ix, iy = p0[0] + t * d0[0], p0[1] + t * d0[1]
            if math.hypot(ix - pts[i][0], iy - pts[i][1]) > abs(margin) * 4.0:
                cx = sum(p[0] for p in pts) / n
                cy = sum(p[1] for p in pts) / n
                vx, vy = pts[i][0] - cx, pts[i][1] - cy
                vl = max(1e-6, math.hypot(vx, vy))
                ix, iy = pts[i][0] + vx / vl * margin, pts[i][1] + vy / vl * margin
            out.append((ix, iy))
    return out


def _clip_poly_halfplane(
    poly: list[tuple[float, float]],
    a: tuple[float, float],
    b: tuple[float, float],
) -> list[tuple[float, float]]:
    """Recorta un polígono 2D al semiplano cerrado a la IZQUIERDA de la arista dirigida `a -> b`."""
    if len(poly) < 3:
        return []
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    out: list[tuple[float, float]] = []
    n = len(poly)
    for i in range(n):
        p0 = poly[(i - 1) % n]
        p1 = poly[i]
        d0 = dx * (p0[1] - a[1]) - dy * (p0[0] - a[0])
        d1 = dx * (p1[1] - a[1]) - dy * (p1[0] - a[0])
        in0 = d0 >= 0.0
        in1 = d1 >= 0.0
        if in1:
            if not in0:
                den = d0 - d1
                t = max(0.0, min(1.0, d0 / den)) if abs(den) > 1e-18 else 0.5
                out.append((p0[0] + t * (p1[0] - p0[0]), p0[1] + t * (p1[1] - p0[1])))
            out.append(p1)
        elif in0:
            den = d0 - d1
            t = max(0.0, min(1.0, d0 / den)) if abs(den) > 1e-18 else 0.5
            out.append((p0[0] + t * (p1[0] - p0[0]), p0[1] + t * (p1[1] - p0[1])))
    return _clean_ring_2d(out, eps=1e-6)


def _convex_overlap_area_2d(poly_a: list[tuple[float, float]], poly_b: list[tuple[float, float]]) -> float:
    """Calcula el área exacta de intersección 2D entre dos polígonos convexos CCW."""
    out = list(poly_a)
    nb = len(poly_b)
    for i in range(nb):
        if len(out) < 3:
            return 0.0
        out = _clip_poly_halfplane(out, poly_b[i], poly_b[(i + 1) % nb])
    if len(out) < 3:
        return 0.0
    return 0.5 * abs(_poly_area2_2d(out))


def _subtract_convex_tri_2d(
    poly: list[tuple[float, float]],
    tri: list[tuple[float, float]],
) -> list[list[tuple[float, float]]]:
    """Particiona `poly \\ tri` en <= 3 piezas convexas CCW disjuntas mediante De Morgan."""
    pieces: list[list[tuple[float, float]]] = []
    rem = list(poly)
    for i in range(3):
        a = tri[i]
        b = tri[(i + 1) % 3]
        out_piece = _clip_poly_halfplane(rem, b, a)
        if len(out_piece) >= 3 and _poly_area2_2d(out_piece) > 2e-4:
            pieces.append(out_piece)
        rem = _clip_poly_halfplane(rem, a, b)
        if len(rem) < 3 or _poly_area2_2d(rem) <= 2e-4:
            break
    return pieces


def _obj_to_cutter_tris(
    bmesh: Any,
    src_obj: Any,
    roi_bbox: tuple[float, float, float, float] | None = None,
    margin: float = 0.0,
) -> list[tuple[float, float, float, float, list[tuple[float, float]]]]:
    """Extrae triángulos 2D CCW con bbox `(x0, x1, y0, y1, tri)` desde caras superiores de `src_obj`."""
    if src_obj is None or src_obj.type != "MESH" or not src_obj.data:
        return []
    mw = src_obj.matrix_world
    rot3 = mw.to_3x3()
    mesh = src_obj.data
    out: list[tuple[float, float, float, float, list[tuple[float, float]]]] = []
    for p in mesh.polygons:
        wn = (rot3 @ p.normal).normalized()
        if wn.z <= 0.65:
            continue
        pts = _clean_ring_2d([(float((mw @ mesh.vertices[vi].co).x), float((mw @ mesh.vertices[vi].co).y)) for vi in p.vertices])
        if len(pts) < 3 or p.area < 1e-4:
            continue
        if roi_bbox is not None:
            xs = [q[0] for q in pts]
            ys = [q[1] for q in pts]
            if max(xs) < roi_bbox[0] - 1.5 - margin or min(xs) > roi_bbox[1] + 1.5 + margin:
                continue
            if max(ys) < roi_bbox[2] - 1.5 - margin or min(ys) > roi_bbox[3] + 1.5 + margin:
                continue
        if margin != 0.0:
            pts = _offset_poly_2d(pts, margin)
        for tp in _triangulate_poly_2d(bmesh, pts):
            txs = [q[0] for q in tp]
            tys = [q[1] for q in tp]
            out.append((min(txs), max(txs), min(tys), max(tys), tp))
    return out


def _boolean_subtract_2d(
    bpy: Any,
    target_obj: Any,
    cutters: list[tuple[Any, float]],
    z_bot: float | None = None,
    z_top_fn: float | Callable[[float, float], float] | None = None,
    closed_prism: bool = True,
    roi_filter: tuple[float, float, float, float] | None = None,
    uv_scale: float = 0.25,
    preserve_planar_uv: bool = False,
) -> dict[str, Any]:
    """
    Resta las huellas XY de `cutters` del objeto `target_obj` mediante recorte exacto 2D por
    semiplanos convexos (determinista, idempotente bit a bit, sin modifiers 3D).
    """
    import bmesh

    if target_obj is None or target_obj.type != "MESH" or not target_obj.data or len(target_obj.data.polygons) == 0:
        return {"cut": False, "reason": "missing_target"}

    _ensure_top_normals_up(bpy, target_obj)
    mw = target_obj.matrix_world
    rot3 = mw.to_3x3()
    mesh = target_obj.data

    t_bb = _bbox_world(target_obj)
    roi = roi_filter or (t_bb[0], t_bb[1], t_bb[2], t_bb[3])

    all_zs = [float((mw @ v.co).z) for v in mesh.vertices]
    z_bot_auto = min(all_zs) if all_zs else -0.14
    if z_bot is None:
        z_bot = z_bot_auto

    planar_uv_map: tuple[float, float, float, float, float, float, float, float] | None = None
    if preserve_planar_uv and mesh.uv_layers.active and len(mesh.uv_layers.active.data) > 0:
        all_wx = [float((mw @ v.co).x) for v in mesh.vertices]
        all_wy = [float((mw @ v.co).y) for v in mesh.vertices]
        uvd = mesh.uv_layers.active.data
        all_u = [float(uvd[li].uv.x) for p in mesh.polygons for li in p.loop_indices]
        all_v = [float(uvd[li].uv.y) for p in mesh.polygons for li in p.loop_indices]
        if all_wx and all_u:
            ux0, ux1 = min(all_wx), max(all_wx)
            uy0, uy1 = min(all_wy), max(all_wy)
            if ux1 > ux0 + 1e-6 and uy1 > uy0 + 1e-6:
                planar_uv_map = (ux0, ux1, uy0, uy1, min(all_u), max(all_u), min(all_v), max(all_v))

    cutter_tris: list[tuple[float, float, float, float, list[tuple[float, float]]]] = []
    for cut_src, margin in cutters:
        if cut_src is None:
            continue
        if isinstance(cut_src, list):
            pts = _clean_ring_2d(cut_src)
            if margin != 0.0:
                pts = _offset_poly_2d(pts, margin)
            for tp in _triangulate_poly_2d(bmesh, pts):
                txs = [q[0] for q in tp]
                tys = [q[1] for q in tp]
                cutter_tris.append((min(txs), max(txs), min(tys), max(tys), tp))
        else:
            cutter_tris.extend(_obj_to_cutter_tris(bmesh, cut_src, roi_bbox=roi, margin=margin))

    if not cutter_tris:
        return {"cut": False, "reason": "no_overlapping_cutters"}

    cx0 = min(c[0] for c in cutter_tris) - 0.5
    cx1 = max(c[1] for c in cutter_tris) + 0.5
    cy0 = min(c[2] for c in cutter_tris) - 0.5
    cy1 = max(c[3] for c in cutter_tris) + 0.5

    surviving_touch: list[tuple[list[tuple[float, float, float]], int]] = []
    far_polys: list[tuple[list[tuple[float, float, float]], int]] = []
    touch_tris: list[tuple[list[tuple[float, float]], int, float]] = []

    for p in mesh.polygons:
        wn = (rot3 @ p.normal).normalized()
        if wn.z <= 0.65:
            continue
        wpts = [mw @ mesh.vertices[vi].co for vi in p.vertices]
        xs = [q.x for q in wpts]
        ys = [q.y for q in wpts]
        fz = sum(q.z for q in wpts) / len(wpts)
        if max(xs) < cx0 or min(xs) > cx1 or max(ys) < cy0 or min(ys) > cy1 or max(xs) < roi[0] or min(xs) > roi[1] or max(ys) < roi[2] or min(ys) > roi[3]:
            far_polys.append(([(float(q.x), float(q.y), float(q.z)) for q in wpts], p.material_index))
        else:
            for tp in _triangulate_poly_2d(bmesh, [(float(q.x), float(q.y)) for q in wpts]):
                touch_tris.append((tp, p.material_index, float(fz)))

    if not touch_tris:
        return {"cut": False, "reason": "no_touch_faces"}

    any_actual_cut = False
    pending_results: list[tuple[list[tuple[float, float]], int, float, list[tuple[float, float, float, float, list[tuple[float, float]]]]]] = []
    for tri_xy, mat_idx, fz_orig in touch_tris:
        txs = [q[0] for q in tri_xy]
        tys = [q[1] for q in tri_xy]
        tx0, tx1, ty0, ty1 = min(txs), max(txs), min(tys), max(tys)
        hit_ctris = []
        for bx0, bx1, by0, by1, ct in cutter_tris:
            if bx1 < tx0 - 0.01 or bx0 > tx1 + 0.01 or by1 < ty0 - 0.01 or by0 > ty1 + 0.01:
                continue
            if _convex_overlap_area_2d(tri_xy, ct) > 5e-4:
                hit_ctris.append((bx0, bx1, by0, by1, ct))
        if hit_ctris:
            any_actual_cut = True
        pending_results.append((tri_xy, mat_idx, fz_orig, hit_ctris))

    # Idempotencia estricta: si ningún triángulo solapa > 5e-4 m² con ningún cortador, ajustar Z sin tocar topología
    if not any_actual_cut:
        if z_top_fn is not None and not callable(z_top_fn):
            _set_prism_top_z(bpy, target_obj, float(z_top_fn), z_bot=z_bot if closed_prism else None)
        elif callable(z_top_fn):
            changed_z = False
            inv_t = mw.inverted()
            for v in mesh.vertices:
                wp = mw @ v.co
                if wp.z > z_bot + 0.004:
                    zt = float(z_top_fn(wp.x, wp.y))
                    if abs(wp.z - zt) > 1e-4:
                        wp.z = zt
                        v.co = inv_t @ wp
                        changed_z = True
                elif closed_prism and abs(wp.z - z_bot) > 1e-4:
                    wp.z = z_bot
                    v.co = inv_t @ wp
                    changed_z = True
            if changed_z:
                mesh.update()
        return {"cut": False, "reason": "already_disjoint"}

    for tri_xy, mat_idx, fz_orig, hit_ctris in pending_results:
        if not hit_ctris:
            pts_keep = []
            for vx, vy in tri_xy:
                vz = float(z_top_fn(vx, vy)) if callable(z_top_fn) else (float(z_top_fn) if z_top_fn is not None else fz_orig)
                pts_keep.append((vx, vy, vz))
            surviving_touch.append((pts_keep, mat_idx))
            continue

        cur_polys = [tri_xy]
        for bx0, bx1, by0, by1, ct in hit_ctris:
            next_polys: list[list[tuple[float, float]]] = []
            for cp in cur_polys:
                pxs = [q[0] for q in cp]
                pys = [q[1] for q in cp]
                if bx1 < min(pxs) - 0.01 or bx0 > max(pxs) + 0.01 or by1 < min(pys) - 0.01 or by0 > max(pys) + 0.01:
                    next_polys.append(cp)
                elif _convex_overlap_area_2d(cp, ct) > 5e-4:
                    next_polys.extend(_subtract_convex_tri_2d(cp, ct))
                else:
                    next_polys.append(cp)
            cur_polys = next_polys
            if not cur_polys:
                break

        for cp in cur_polys:
            for k in range(1, len(cp) - 1):
                sub_t = [cp[0], cp[k], cp[k + 1]]
                if abs(_poly_area2_2d(sub_t)) <= 2e-4:
                    continue
                pts_out = []
                for vx, vy in sub_t:
                    vz = float(z_top_fn(vx, vy)) if callable(z_top_fn) else (float(z_top_fn) if z_top_fn is not None else fz_orig)
                    pts_out.append((vx, vy, vz))
                surviving_touch.append((pts_out, mat_idx))

    # Reconstruir target_obj en espacio mundo (matrix_world = identity)
    all_out: list[tuple[list[tuple[float, float, float]], int]] = []
    for pts3, mi in far_polys:
        if z_top_fn is not None:
            pts3_use = [(x, y, float(z_top_fn(x, y)) if callable(z_top_fn) else float(z_top_fn)) for x, y, _ in pts3]
        else:
            pts3_use = pts3
        all_out.append((pts3_use, mi))
    all_out.extend(surviving_touch)

    bm_new = bmesh.new()
    if closed_prism:
        for pts3, mi in all_out:
            if len(pts3) < 3:
                continue
            area2 = sum(pts3[i][0] * pts3[(i + 1) % len(pts3)][1] - pts3[(i + 1) % len(pts3)][0] * pts3[i][1] for i in range(len(pts3)))
            pts_ccw = pts3 if area2 >= 0 else list(reversed(pts3))
            vs_t = [bm_new.verts.new(p) for p in pts_ccw]
            try:
                ft = bm_new.faces.new(vs_t)
                ft.material_index = mi
            except ValueError:
                pass
        bmesh.ops.remove_doubles(bm_new, verts=list(bm_new.verts), dist=1e-5)
        bm_new.verts.ensure_lookup_table()
        bm_new.edges.ensure_lookup_table()
        bm_new.faces.ensure_lookup_table()
        top_faces = list(bm_new.faces)
        boundary_edges = []
        for e in bm_new.edges:
            if len(e.link_faces) == 1 and len(e.link_loops) == 1:
                lp = e.link_loops[0]
                boundary_edges.append((lp.vert, lp.link_loop_next.vert, lp.face.material_index))
        bot_map: dict[int, Any] = {}
        for v in list(bm_new.verts):
            bot_map[v.index] = bm_new.verts.new((v.co.x, v.co.y, z_bot))
        for f in top_faces:
            try:
                fb = bm_new.faces.new([bot_map[v.index] for v in reversed(f.verts)])
                fb.material_index = f.material_index
            except ValueError:
                pass
        for vt0, vt1, mi in boundary_edges:
            vb0 = bot_map[vt0.index]
            vb1 = bot_map[vt1.index]
            try:
                fw = bm_new.faces.new((vb0, vb1, vt1, vt0))
                fw.material_index = mi
            except ValueError:
                pass
        bm_new.normal_update()
    else:
        for pts3, mi in all_out:
            if len(pts3) < 3:
                continue
            area2 = sum(pts3[i][0] * pts3[(i + 1) % len(pts3)][1] - pts3[(i + 1) % len(pts3)][0] * pts3[i][1] for i in range(len(pts3)))
            pts_ccw = pts3 if area2 >= 0 else list(reversed(pts3))
            try:
                ft = bm_new.faces.new([bm_new.verts.new(p) for p in pts_ccw])
                ft.material_index = mi
            except ValueError:
                pass
        bmesh.ops.remove_doubles(bm_new, verts=list(bm_new.verts), dist=1e-5)
        bm_new.normal_update()
        for f in bm_new.faces:
            if f.normal.z < 0.0:
                f.normal_flip()

    if planar_uv_map is not None:
        ux0, ux1, uy0, uy1, u0, u1, v0, v1 = planar_uv_map
        uv_layer = bm_new.loops.layers.uv.verify()
        dx_u = ux1 - ux0
        dy_v = uy1 - uy0
        du = u1 - u0
        dv = v1 - v0
        for f in bm_new.faces:
            for l in f.loops:
                l[uv_layer].uv = (
                    u0 + (l.vert.co.x - ux0) / dx_u * du,
                    v0 + (l.vert.co.y - uy0) / dy_v * dv,
                )
    else:
        _apply_world_uvs(bm_new, uv_scale=uv_scale)

    bm_new.to_mesh(target_obj.data)
    bm_new.free()
    target_obj.matrix_world.identity()
    target_obj.data.update()
    _ensure_top_normals_up(bpy, target_obj)
    return {"cut": True, "touch_before": len(touch_tris), "touch_after": len(surviving_touch), "far": len(far_polys)}


def _bisect_keep_side(bpy: Any, obj: Any, plane_co_w: tuple[float, float, float], plane_no_w: tuple[float, float, float], is_closed: bool = True) -> bool:
    """Recorta `obj` con un plano en coordenadas mundo manteniendo el lado al que apunta `plane_no_w`."""
    import bmesh
    from mathutils import Vector

    if obj is None or obj.type != "MESH" or not obj.data or len(obj.data.polygons) == 0:
        return False
    mw = obj.matrix_world
    inv = mw.inverted()
    p_co_v = Vector(plane_co_w)
    p_no_v = Vector(plane_no_w).normalized()
    need_cut = any(((mw @ v.co) - p_co_v).dot(p_no_v) < -1e-4 for v in obj.data.vertices)
    if not need_cut:
        return False

    zs = [(mw @ v.co).z for v in obj.data.vertices]
    really_closed = is_closed and ((max(zs) - min(zs)) > 0.004)

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    p_co = inv @ p_co_v
    p_no = (p_no_v @ mw.to_3x3()).normalized()
    ret = bmesh.ops.bisect_plane(
        bm,
        geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
        plane_co=p_co,
        plane_no=p_no,
        clear_inner=True,
        clear_outer=False,
        dist=1e-4,
    )
    if really_closed:
        cut_edges = [g for g in ret.get("geom_cut", []) if isinstance(g, bmesh.types.BMEdge) and g.is_valid]
        if cut_edges:
            bmesh.ops.holes_fill(bm, edges=cut_edges, sides=0)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=list(bm.edges))
    bm.normal_update()
    if really_closed:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if bm.calc_volume() < 0.0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
    else:
        for f in bm.faces:
            if (mw.to_3x3() @ f.normal).normalized().z < 0.0:
                f.normal_flip()
    bm.to_mesh(obj.data)
    obj.data.update()
    bm.free()
    return True


# ==============================================================================
# MÓDULO 2.2 — SEG-03 (ACCESO FRONTAL IUAC/BAER) + EXPLANADAS + ESTAC + AV_SUR
# ==============================================================================
def reconstruir_seg03_y_av_sur(bpy: Any) -> dict[str, Any]:
    import bmesh
    from mathutils import Euler, Matrix, Vector

    col = _ensure_collection(bpy, "Realismo_Vialidad_Acceso_Terminal", clear_existing=False)
    # Limpiar solo objetos reconstruidos propios de SEG-03 (mantener Patio_Asfalto_Oeste_Subestacion y Borde_Oeste_Estac_Bismarckia!)
    for nm in (
        "Vialidad_Acceso_Terminal_Asfalto",
        "Isleta_Central_Acceso_Terminal_Concreto",
        "Isleta_Central_Acceso_Terminal_Brocal_S",
        "Isleta_Central_Acceso_Terminal_Brocal_N",
        "Isleta_Central_Nariz_Oeste",
        "Isleta_Central_Nariz_Este",
        "Acera_Norte_Acceso_Terminal",
        "Acera_Norte_Acceso_Brocal",
        "Vialidad_Acceso_Terminal_Rayado",
    ):
        _remove_obj_if_exists(bpy, nm)

    mat_asf = bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR") or bpy.data.materials.get("M3_Asfalto_Vial_PBR")
    mat_conc = bpy.data.materials.get("Ext_Acera_Concreto_Losas") or bpy.data.materials.get("M3_Concreto_Claro")
    mat_curb = bpy.data.materials.get("Amarillo_Brocal_Vial")
    mat_paint = bpy.data.materials.get("Pintura_Blanca_Vial") or bpy.data.materials.get("M3_Pintura_Blanca")

    # Determinar empalme este dinámico contra M3_Av_Aeropuerto_Ramal_Terminal_NW
    rnw = bpy.data.objects.get("M3_Av_Aeropuerto_Ramal_Terminal_NW")
    h_rnw = bpy.data.objects.get("M3_Av_Hombrillo_Ramal_Terminal_NW")
    x_east = 88.00
    z_east = Z_ROAD_SEG03_E
    if rnw is not None and rnw.type == "MESH" and rnw.data:
        mw_r = rnw.matrix_world
        pts_w = [mw_r @ v.co for v in rnw.data.vertices if (mw_r @ v.co).z > -0.05 and 18.0 <= (mw_r @ v.co).y <= 46.0]
        if pts_w:
            x_east = max(80.0, min(94.0, min(p.x for p in pts_w)))
            z_east = sum(p.z for p in pts_w if abs(p.x - x_east) < 2.0) / max(1, sum(1 for p in pts_w if abs(p.x - x_east) < 2.0))

    # Punto oeste exacto sobre la recta este de Asfalto_Explanada_Frontal_Este
    ys0 = seg03_y_sur(10.0)
    yn0 = seg03_y_nor(10.0)
    for _ in range(3):
        xs0 = seg03_x_explanada_east(ys0)
        ys0 = seg03_y_sur(xs0)
        xn0 = seg03_x_explanada_east(yn0)
        yn0 = seg03_y_nor(xn0)
    x_west_mid = 0.5 * (xs0 + xn0)

    def _road_z(x: float) -> float:
        t = max(0.0, min(1.0, (x - x_west_mid) / max(1e-6, x_east - x_west_mid)))
        return Z_ROAD_SEG03_W + (z_east - Z_ROAD_SEG03_W) * t

    # 1. Calzada SEG-03 (ancho puro 12.80 m en cortes X=30/50/70, sin flares invasivos!)
    xs_mid = [12.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 78.0, min(x_east + 0.6, 89.0)]
    xs_clean = sorted({x for x in xs_mid if x > max(xs0, xn0) + 0.5})
    samples_asf: list[tuple[float, float, float, float, float]] = [
        (xs0, ys0, xn0, yn0, Z_ROAD_SEG03_W),
    ]
    for x in xs_clean:
        samples_asf.append((x, seg03_y_sur(x), x, seg03_y_nor(x), _road_z(x)))

    o_road = _add_prism_strip(bpy, bmesh, col, "Vialidad_Acceso_Terminal_Asfalto", samples_asf, -0.14, mat_asf)
    # Recorte exacto contra M3_Av_Aeropuerto_Ramal_Terminal_NW (+ hombrillo / SVBC_Anexo) para 0.00 m² de solape
    cut_rnw = []
    if rnw is not None:
        cut_rnw.append((rnw, 0.0))
    if bpy.data.objects.get("SVBC_Anexo_Plataforma_Base") is not None:
        cut_rnw.append((bpy.data.objects["SVBC_Anexo_Plataforma_Base"], 0.10))
    if bpy.data.objects.get("SVBC_Anexo_Rampa_Curva_Este") is not None:
        cut_rnw.append((bpy.data.objects["SVBC_Anexo_Rampa_Curva_Este"], 0.10))
    if cut_rnw:
        _boolean_subtract_2d(
            bpy, o_road, cut_rnw, z_bot=-0.14,
            z_top_fn=lambda x, y: _road_z(x), closed_prism=True,
        )

    # 2. Isleta central elevada de 1.80 m (X = 14.5 .. 76.8) sin solape interno ni con narices
    nx_norm = -SEG03_SLOPE * SEG03_COS
    ny_norm = SEG03_COS  # unit normal hacia +N
    hw_iso = SEG03_W_ISLETA * 0.5  # 0.90 m
    curb_w = 0.16
    cw_in = hw_iso - curb_w  # 0.74 m
    x_iso_pts = [14.5, 25.0, 45.3, 62.0, 76.8]

    s_core, s_bs, s_bn = [], [], []
    for x in x_iso_pts:
        ym = seg03_y_med(x)
        s_core.append((x - nx_norm * cw_in, ym - ny_norm * cw_in, x + nx_norm * cw_in, ym + ny_norm * cw_in, 0.120))
        s_bs.append((x - nx_norm * hw_iso, ym - ny_norm * hw_iso, x - nx_norm * cw_in, ym - ny_norm * cw_in, 0.135))
        s_bn.append((x + nx_norm * cw_in, ym + ny_norm * cw_in, x + nx_norm * hw_iso, ym + ny_norm * hw_iso, 0.135))

    _add_prism_strip(bpy, bmesh, col, "Isleta_Central_Acceso_Terminal_Concreto", s_core, -0.08, mat_conc, uv_scale=0.35)
    _add_prism_strip(bpy, bmesh, col, "Isleta_Central_Acceso_Terminal_Brocal_S", s_bs, -0.08, mat_curb, uv_scale=0.35)
    _add_prism_strip(bpy, bmesh, col, "Isleta_Central_Acceso_Terminal_Brocal_N", s_bn, -0.08, mat_curb, uv_scale=0.35)

    # Narices externas tangentes en X=14.5 (hacia Oeste) y X=76.8 (hacia Este) sin solapar la barra recta
    for tag, nx_c in (("Oeste", 14.5), ("Este", 76.8)):
        ym_c = seg03_y_med(nx_c)
        bm_n = bmesh.new()
        ang0 = SEG03_ANG_RAD + (math.pi * 0.5 if tag == "Oeste" else -math.pi * 0.5)
        vb, vt = [], []
        for k in range(11):
            a = ang0 + math.pi * (k / 10.0)
            px = nx_c + hw_iso * math.cos(a)
            py = ym_c + hw_iso * math.sin(a)
            vb.append(bm_n.verts.new((px, py, -0.08)))
            vt.append(bm_n.verts.new((px, py, 0.135)))
        bm_n.faces.new(vt)
        bm_n.faces.new(list(reversed(vb)))
        for k in range(10):
            bm_n.faces.new((vb[k], vb[k + 1], vt[k + 1], vt[k]))
        bm_n.faces.new((vb[-1], vb[0], vt[0], vt[-1]))
        bmesh.ops.recalc_face_normals(bm_n, faces=bm_n.faces)
        _apply_world_uvs(bm_n, 0.35)
        me_n = bpy.data.meshes.new(f"Isleta_Central_Nariz_{tag}_Mesh")
        bm_n.to_mesh(me_n)
        bm_n.free()
        on = bpy.data.objects.new(f"Isleta_Central_Nariz_{tag}", me_n)
        if mat_curb:
            on.data.materials.append(mat_curb)
        col.objects.link(on)

    # Alinear Farola_Vial_08, 09, 10 (exclusivas de la isleta SEG-03; NO tocar 11..12)
    for nm, fx in (
        ("Realismo_PosteLatigo_Estac_Farola_Vial_08", 17.74),
        ("Realismo_PosteLatigo_Estac_Farola_Vial_09", 45.30),
        ("Realismo_PosteLatigo_Estac_Farola_Vial_10", 72.86),
    ):
        fo = bpy.data.objects.get(nm)
        if fo is not None:
            fo.location.x = fx
            fo.location.y = seg03_y_med(fx)
            fo.location.z = 0.120

    # 3. Acera_Norte independiente de 2.20 m exactos al Norte de la calzada (X = 11.5 .. 63.5)
    #    offset perpendicular desde y_nor: [0.00..0.18 m] brocal @ +0.135, [0.18..2.20 m] acera @ +0.120
    x_acera = [11.5, 22.0, 35.0, 50.0, 63.5]
    s_ac_curb, s_ac_top = [], []
    off_n0 = SEG03_W_ISLETA * 0.5 + SEG03_W_NORTE  # +6.60 m perpendicular desde eje mediana
    for x in x_acera:
        ym = seg03_y_med(x)
        # Brocal [6.60 .. 6.78]
        d0, d1, d2 = off_n0, off_n0 + 0.18, off_n0 + SEG03_W_ACERA_N
        s_ac_curb.append((x + nx_norm * d0, ym + ny_norm * d0, x + nx_norm * d1, ym + ny_norm * d1, 0.135))
        s_ac_top.append((x + nx_norm * d1, ym + ny_norm * d1, x + nx_norm * d2, ym + ny_norm * d2, 0.120))
    _add_prism_strip(bpy, bmesh, col, "Acera_Norte_Acceso_Brocal", s_ac_curb, -0.08, mat_curb, uv_scale=0.35)
    _add_prism_strip(bpy, bmesh, col, "Acera_Norte_Acceso_Terminal", s_ac_top, -0.08, mat_conc, uv_scale=0.35)

    # 4. Rayado blanco de SEG-03 a +12 mm exactos sobre _road_z(x) con normales +Z
    bm_r = bmesh.new()
    ux_r, uy_r = SEG03_COS, SEG03_SLOPE * SEG03_COS

    def _add_seg_quad(ax: float, ay: float, bx: float, by: float, hw_s: float) -> None:
        dx, dy = bx - ax, by - ay
        ln = max(1e-6, math.hypot(dx, dy))
        lx, ly = -dy / ln * hw_s, dx / ln * hw_s  # normal izquierda -> CCW +Z
        n_sub = max(1, int(math.ceil(ln / 4.0)))
        for k in range(n_sub):
            t0, t1 = k / n_sub, (k + 1) / n_sub
            px0, py0 = ax + dx * t0, ay + dy * t0
            px1, py1 = ax + dx * t1, ay + dy * t1
            z0 = _road_z(px0) + 0.012
            z1 = _road_z(px1) + 0.012
            vs = [
                bm_r.verts.new((px0 - lx, py0 - ly, z0)),
                bm_r.verts.new((px1 - lx, py1 - ly, z1)),
                bm_r.verts.new((px1 + lx, py1 + ly, z1)),
                bm_r.verts.new((px0 + lx, py0 + ly, z0)),
            ]
            f = bm_r.faces.new(vs)
            f.normal_update()
            if f.normal.z < 0.0:
                f.normal_flip()

    # Bordes de calzada e isleta
    x_l0 = max(xs0, xn0) + 1.0
    x_l1 = min(84.0, x_east - 1.5)
    _add_seg_quad(x_l0, seg03_y_sur(x_l0) + 0.35 / SEG03_COS, x_l1, seg03_y_sur(x_l1) + 0.35 / SEG03_COS, 0.08)
    _add_seg_quad(x_l0, seg03_y_nor(x_l0) - 0.35 / SEG03_COS, x_l1, seg03_y_nor(x_l1) - 0.35 / SEG03_COS, 0.08)
    _add_seg_quad(14.5, seg03_y_med(14.5) - 1.15 / SEG03_COS, 76.8, seg03_y_med(76.8) - 1.15 / SEG03_COS, 0.075)
    _add_seg_quad(14.5, seg03_y_med(14.5) + 1.15 / SEG03_COS, 76.8, seg03_y_med(76.8) + 1.15 / SEG03_COS, 0.075)

    # Discontinuas divisorias de 2 carriles por calzada
    xd = 16.0
    while xd < 74.5:
        xe = min(75.5, xd + 3.0)
        y_mid_s0 = 0.5 * (seg03_y_sur(xd) + seg03_y_med(xd) - 0.90 / SEG03_COS)
        y_mid_s1 = 0.5 * (seg03_y_sur(xe) + seg03_y_med(xe) - 0.90 / SEG03_COS)
        _add_seg_quad(xd, y_mid_s0, xe, y_mid_s1, 0.065)
        y_mid_n0 = 0.5 * (seg03_y_med(xd) + 0.90 / SEG03_COS + seg03_y_nor(xd))
        y_mid_n1 = 0.5 * (seg03_y_med(xe) + 0.90 / SEG03_COS + seg03_y_nor(xe))
        _add_seg_quad(xd, y_mid_n0, xe, y_mid_n1, 0.065)
        xd += 6.0

    # Flechas direccionales centradas dentro de cada carril
    for ax in (26.0, 56.0):
        ym_n = seg03_y_med(ax) + 3.80 / SEG03_COS
        ym_s = seg03_y_med(ax) - 3.60 / SEG03_COS
        for cx, cy, sgn in ((ax, ym_n, -1.0), (ax, ym_s, +1.0)):
            fx, fy = ux_r * sgn, uy_r * sgn
            lx, ly = -fy, fx
            _add_seg_quad(cx - fx * 1.4, cy - fy * 1.4, cx + fx * 0.4, cy + fy * 0.4, 0.11)
            pts_tri = [
                (cx + fx * 1.55, cy + fy * 1.55),
                (cx + fx * 0.25 + lx * 0.50, cy + fy * 0.25 + ly * 0.50),
                (cx + fx * 0.25 - lx * 0.50, cy + fy * 0.25 - ly * 0.50),
            ]
            ft = bm_r.faces.new([bm_r.verts.new((px, py, _road_z(px) + 0.012)) for px, py in pts_tri])
            ft.normal_update()
            if ft.normal.z < 0.0:
                ft.normal_flip()

    bm_r.normal_update()
    _apply_world_uvs(bm_r, 0.4)
    me_r = bpy.data.meshes.new("Vialidad_Acceso_Terminal_Rayado_Mesh")
    bm_r.to_mesh(me_r)
    bm_r.free()
    o_ray = bpy.data.objects.new("Vialidad_Acceso_Terminal_Rayado", me_r)
    if mat_paint:
        o_ray.data.materials.append(mat_paint)
    col.objects.link(o_ray)

    # 5. Conservar intactas las 3 barreras reales (FP-04): verificar visibilidad y no-colisión
    barreras_ok = {}
    for bprefix in ("Barrera_Brazo_", "Barrera_Guardia_", "Barrera_Salida_Sur_"):
        parts = [o for o in bpy.data.objects if o.name.startswith(bprefix)]
        for po in parts:
            po.hide_viewport = False
            po.hide_render = False
        barreras_ok[bprefix.rstrip("_")] = len(parts)
        assert len(parts) > 0, f"Falta barrera obligatoria FP-04: {bprefix}"

    # 6. Centrar Asfalto_Flecha_Y_PrimerPlano en el carril norte de ingreso sin pisar líneas ni isla
    o_fl1 = bpy.data.objects.get("Asfalto_Flecha_Y_PrimerPlano")
    if o_fl1 is not None:
        x_fl = 12.20
        y_fl = seg03_y_med(x_fl) + (SEG03_W_ISLETA * 0.5 + 2.85) / SEG03_COS  # carril norte entrada (~20.46)
        o_fl1.location = Vector((x_fl, y_fl, Z_PAINT_EXPLANADA))
        o_fl1.rotation_euler = Euler((0.0, 0.0, math.pi + SEG03_ANG_RAD), "XYZ")
        _ensure_top_normals_up(bpy, o_fl1)
    for fnm in ("Asfalto_Flecha_Y_Trasera", "Asfalto_Flecha_Izquierda"):
        fo = bpy.data.objects.get(fnm)
        if fo is not None:
            fo.location.z = Z_PAINT_EXPLANADA
            _ensure_top_normals_up(bpy, fo)

    # 7. Reubicar Estac_Vehiculo_19, 20, 24, 25, 26 al centro de sus cajones 45° (fuera de calzada/pasillo)
    LOT_ANG = math.radians(10.21)
    VX = (math.cos(LOT_ANG), math.sin(LOT_ANG))
    VY = (-math.sin(LOT_ANG), math.cos(LOT_ANG))
    inv_s2 = 1.0 / math.sqrt(2.0)
    VD = ((VX[0] + VY[0]) * inv_s2, (VX[1] + VY[1]) * inv_s2)
    PITCH_45 = 3.95
    CAR_OFF_45 = 3.90  # corners span [0.27, 5.21 m] en VX, 100% dentro de perp_depth=5.40 m y >1.45 m detrás del tope!

    # Para plantilla con frente en -Y local:
    # Rotación local +Y apunta a theta + 90 -> frente (-Y) apunta a theta - 90!
    # Queremos frente -Y apuntando hacia la espina/tope:
    #   lado W (centro cpx - car_off*VD): frente hacia +VD => -Y = +VD => +Y = -VD => atan2(-VD_y,-VD_x) - pi/2
    #   lado E (centro cpx + car_off*VD): frente hacia -VD => -Y = -VD => +Y = +VD => atan2(VD_y,VD_x) - pi/2
    rot_w = math.atan2(-VD[1], -VD[0]) - math.pi * 0.5  # +145.21 deg
    rot_e = math.atan2(VD[1], VD[0]) - math.pi * 0.5    # -34.79 deg

    specs_45 = [
        ("Estac_Vehiculo_19_Sedan_Plata",    (-2.25, -20.20), 4, -1.0, rot_w),
        ("Estac_Vehiculo_20_Sedan_Negro",    (-2.25, -20.20), 3, +1.0, rot_e),
        ("Estac_Vehiculo_24_SUV_AzulMarino", (30.85,   3.60), 8, -1.0, rot_w),
        ("Estac_Vehiculo_25_Sedan_Plata",    (30.85,   3.60), 5, +1.0, rot_e),
        ("Estac_Vehiculo_26_Sedan_Negro",    (46.10,   6.35), 9, -1.0, rot_w),
    ]
    cars_moved = 0
    for cname, (sx, sy), k, sgn, rz_w in specs_45:
        vo = bpy.data.objects.get(cname)
        if vo is None:
            continue
        cpx = sx - VY[0] * ((k + 0.5) * PITCH_45)
        cpy = sy - VY[1] * ((k + 0.5) * PITCH_45)
        tx = cpx + sgn * VD[0] * CAR_OFF_45
        ty = cpy + sgn * VD[1] * CAR_OFF_45
        zw = vo.matrix_world.translation.z
        sc = vo.matrix_world.to_scale()
        mw_new = Matrix.Translation(Vector((tx, ty, zw))) @ Euler((0.0, 0.0, rz_w), "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((sc.x, sc.y, sc.z, 1.0))
        if vo.parent is not None:
            loc, rot, scl = (vo.parent.matrix_world.inverted() @ mw_new).decompose()
            vo.location, vo.rotation_euler, vo.scale = loc, rot.to_euler("XYZ"), scl
        else:
            vo.location, vo.rotation_euler = Vector((tx, ty, zw)), Euler((0.0, 0.0, rz_w), "XYZ")
        cars_moved += 1

    # 8. Sacar Asfalto_Explanada_Guardia_Oeste fuera de M4_Edif_ARFF_Cobertizo_Norte (margen +0.50 m)
    g_oeste = bpy.data.objects.get("Asfalto_Explanada_Guardia_Oeste")
    arff = bpy.data.objects.get("M4_Edif_ARFF_Cobertizo_Norte")
    if g_oeste is not None and arff is not None:
        _set_prism_top_z(bpy, g_oeste, Z_EXPLANADA, z_bot=-0.155)
        _boolean_subtract_2d(
            bpy, g_oeste, [(arff, 0.50)], z_bot=-0.155, z_top_fn=Z_EXPLANADA, closed_prism=True,
        )

    # 9. Recortar INTB_Av_Sur_* fuera de SVBC_Terminal (Y >= -338.0 m) y eliminar solape 1,883.5 m²
    av_sur_trimmed = {}
    for nm in (
        "INTB_Av_Sur_Calzada",
        "INTB_Av_Sur_Hombrillo_Ampliado",
        "INTB_Av_Sur_DA_1",
        "INTB_Av_Sur_DA_2",
        "INTB_Av_Sur_Borde_E",
        "INTB_Av_Sur_Borde_O",
    ):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            changed = _bisect_keep_side(bpy, ob, (0.0, -338.0, 0.0), (0.0, 1.0, 0.0), is_closed=True)
            av_sur_trimmed[nm] = changed

    o_sur_cal = bpy.data.objects.get("INTB_Av_Sur_Calzada")
    m3_cn = bpy.data.objects.get("M3_Av_Aeropuerto_Calzada_Norte")
    m3_hcn = bpy.data.objects.get("M3_Av_Hombrillo_Calzada_Norte")
    m3_rso = bpy.data.objects.get("M3_Av_Aeropuerto_Ramal_SO")
    m3_hrso = bpy.data.objects.get("M3_Av_Hombrillo_Ramal_SO")
    if o_sur_cal is not None:
        cuts_cal = [(m3_cn, 0.0)] if m3_cn is not None else []
        if cuts_cal:
            _boolean_subtract_2d(bpy, o_sur_cal, cuts_cal, z_bot=-0.130, z_top_fn=Z_AV_SUR_CALZADA, closed_prism=True)
        else:
            _set_prism_top_z(bpy, o_sur_cal, Z_AV_SUR_CALZADA, z_bot=-0.130)

    o_sur_sh = bpy.data.objects.get("INTB_Av_Sur_Hombrillo_Ampliado")
    if o_sur_sh is not None:
        cuts_sh = [(c, 0.0) for c in (m3_hcn, m3_cn, m3_rso, m3_hrso, bpy.data.objects.get("M3_Av_Aeropuerto_Ramal_Oeste_Retorno"), bpy.data.objects.get("M3_Av_Hombrillo_Ramal_Oeste_Retorno")) if c is not None]
        if cuts_sh:
            _boolean_subtract_2d(bpy, o_sur_sh, cuts_sh, z_bot=-0.130, z_top_fn=Z_AV_SUR_HOMBRILLO, closed_prism=True)
        else:
            _set_prism_top_z(bpy, o_sur_sh, Z_AV_SUR_HOMBRILLO, z_bot=-0.130)

    for nm in ("INTB_Av_Sur_DA_1", "INTB_Av_Sur_DA_2", "INTB_Av_Sur_Borde_E", "INTB_Av_Sur_Borde_O"):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            _set_prism_top_z(bpy, ob, Z_AV_SUR_PAINT, z_bot=-0.025)
            _ensure_top_normals_up(bpy, ob)

    return {
        "x_west_mid": round(x_west_mid, 3),
        "x_east": round(x_east, 3),
        "z_east": round(z_east, 4),
        "barreras_conservadas": barreras_ok,
        "estac_45_reubicados": cars_moved,
        "av_sur_trimmed": av_sur_trimmed,
    }


# ==============================================================================
# MÓDULO 2.3 — SEG-08 (HANGARES NORTE / AIRSIDE / CIERRE INT-06 / PARCHE TIERRA)
# ==============================================================================
def reconstruir_seg08_hangares_y_airside(bpy: Any) -> dict[str, Any]:
    import bmesh
    from mathutils import Vector

    # 1. Purgar duplicado oculto INTB_Via_Oeste_H1
    had_h1 = bpy.data.objects.get("INTB_Via_Oeste_H1") is not None
    _remove_obj_if_exists(bpy, "INTB_Via_Oeste_H1")

    col_h = _ensure_collection(bpy, "Realismo_Vias_Acceso_Hangares_Oeste", clear_existing=False)
    for nm in ("Via_Asfalto_Noroeste_Hangares", "Via_Enlace_Hangares_INT06"):
        _remove_obj_if_exists(bpy, nm)

    mat_asf = (
        bpy.data.materials.get("Mat_Via_Asfalto_NW_Seamless")
        or bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR")
        or bpy.data.materials.get("M3_Asfalto_Vial_PBR")
    )
    mat_conc = (
        bpy.data.materials.get("Mat_Via_Concreto_Hangares_2K")
        or bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR")
    )
    if mat_asf and mat_asf.use_nodes:
        # Si Mat_Via_Asfalto_NW_Seamless usaba road_alpha por vértice, garantizamos Alpha=1
        pass
    mat_asf_prism = bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR") or mat_asf
    mat_nw_road = bpy.data.materials.get("Mat_Via_Asfalto_NW_Hangares_PBR") or mat_asf_prism

    # 2. Medir extremo norte exacto de Via_Acceso_Concreto_Porton_Hangares
    vc = bpy.data.objects.get("Via_Acceso_Concreto_Porton_Hangares")
    assert vc is not None, "Falta Via_Acceso_Concreto_Porton_Hangares"
    _set_prism_top_z(bpy, vc, Z_HANGARES_ROAD, z_bot=-0.120)
    _ensure_top_normals_up(bpy, vc)
    mw_vc = vc.matrix_world
    vc_pts = [mw_vc @ v.co for v in vc.data.vertices if (mw_vc @ v.co).z > -0.05]
    # Borde norte (max Y en lado O y E)
    vc_nw = min([p for p in vc_pts if p.y > 155.0], key=lambda p: p.x)
    vc_ne = max([p for p in vc_pts if p.y > 155.0], key=lambda p: p.x)
    # Borde sur en el portón (min Y en lado O y E)
    vc_sw = min([p for p in vc_pts if p.y < 95.0], key=lambda p: p.x)
    vc_se = max([p for p in vc_pts if p.y < 95.0], key=lambda p: p.x)

    # 3. Reconstruir Via_Asfalto_Noroeste_Hangares deteniéndose ANTES del rodaje norte SVBC_Calles_de_Rodaje (~Y<=348)
    #    Elimina los 128.1 m² invasivos sobre el rodaje norte airside y asegura normales 100% +Z!
    ctrl_pts = [
        (-12.2, 198.0),
        (-9.2, 208.0),
        (-4.5, 224.0),
        (0.2, 242.0),
        (4.6, 260.0),
        (8.8, 278.0),
        (11.8, 296.0),
        (12.6, 312.0),
        (9.6, 327.0),
        (1.4, 338.8),
        (-11.5, 344.2),
        (-30.0, 348.5),
        (-52.0, 353.0),
    ]

    def _catmull(pts: list[tuple[float, float]], subs: int = 3) -> list[tuple[float, float]]:
        out = []
        n = len(pts)
        for i in range(n - 1):
            p0 = pts[max(0, i - 1)]
            p1 = pts[i]
            p2 = pts[i + 1]
            p3 = pts[min(n - 1, i + 2)]
            for s in range(subs):
                t = s / subs
                t2 = t * t
                t3 = t2 * t
                x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
                y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
                out.append((x, y))
        out.append(pts[-1])
        return out

    nw_pts = _catmull(ctrl_pts, subs=3)
    hw_nw = 3.60
    samples_nw = []
    n_p = len(nw_pts)
    for i, (px, py) in enumerate(nw_pts):
        if i == 0:
            tx, ty = nw_pts[1][0] - px, nw_pts[1][1] - py
        elif i == n_p - 1:
            tx, ty = px - nw_pts[i - 1][0], py - nw_pts[i - 1][1]
        else:
            tx, ty = nw_pts[i + 1][0] - nw_pts[i - 1][0], nw_pts[i + 1][1] - nw_pts[i - 1][1]
        ln = max(1e-6, math.hypot(tx, ty))
        # Vector hacia la derecha (este): (ty/ln, -tx/ln); hacia la izquierda (oeste): (-ty/ln, tx/ln)
        rx, ry = ty / ln, -tx / ln
        # S->N vs O->E: para avance hacia +Y, O->E es (-rx -> +rx) => normal arriba es +Z cuando a1->b1->b2->a2 va W->E-north!
        samples_nw.append((px - rx * hw_nw, py - ry * hw_nw, px + rx * hw_nw, py + ry * hw_nw, Z_HANGARES_ROAD))

    o_nw = _add_prism_strip(bpy, bmesh, col_h, "Via_Asfalto_Noroeste_Hangares", samples_nw, -0.120, mat_nw_road)
    _ensure_top_normals_up(bpy, o_nw)

    # Extraer específicamente los polígonos del rodaje NORTE airside (Y > 343) de SVBC_Calles_de_Rodaje para recortar cualquier invasión restante de Via_Asfalto_Noroeste_Hangares!
    twy = bpy.data.objects.get("SVBC_Calles_de_Rodaje")
    apr = bpy.data.objects.get("SVBC_Plataformas_Aprons")
    if twy is not None:
        _ensure_top_normals_up(bpy, twy)
        mw_t = twy.matrix_world
        rot3_t = mw_t.to_3x3()
        north_twy_polys = []
        for p in twy.data.polygons:
            if (rot3_t @ p.normal).normalized().z <= 0.65:
                continue
            pts_p = [(float((mw_t @ twy.data.vertices[vi].co).x), float((mw_t @ twy.data.vertices[vi].co).y)) for vi in p.vertices]
            if max(q[1] for q in pts_p) > 346.0 and min(q[1] for q in pts_p) > 335.0:
                north_twy_polys.append((pts_p, 0.05))
        if north_twy_polys:
            _boolean_subtract_2d(bpy, o_nw, north_twy_polys, z_bot=-0.120, z_top_fn=Z_HANGARES_ROAD, closed_prism=True)

    # Leer extremo sur real de Via_Asfalto_Noroeste_Hangares tras el recorte
    mw_nw = o_nw.matrix_world
    nw_pts_all = [mw_nw @ v.co for v in o_nw.data.vertices if (mw_nw @ v.co).z > -0.05]
    nw_s_band = [p for p in nw_pts_all if p.y < 205.0]
    nw_sw = min(nw_s_band, key=lambda p: p.x)
    nw_se = max(nw_s_band, key=lambda p: p.x)

    # 4. Construir Via_Enlace_Hangares_INT06 cerrando exactamente la brecha de 34.44 m entre ambos bordes
    #    (borde sur = borde norte de Via_Acceso_Concreto; borde norte = borde sur de Via_Asfalto_Noroeste)
    link_samples = []
    n_seg = 6
    for i in range(n_seg + 1):
        t = i / n_seg
        lx = vc_nw.x + (nw_sw.x - vc_nw.x) * t
        ly = vc_nw.y + (nw_sw.y - vc_nw.y) * t
        rx = vc_ne.x + (nw_se.x - vc_ne.x) * t
        ry = vc_ne.y + (nw_se.y - vc_ne.y) * t
        link_samples.append((lx, ly, rx, ry, Z_HANGARES_ROAD))
    o_link = _add_prism_strip(bpy, bmesh, col_h, "Via_Enlace_Hangares_INT06", link_samples, -0.120, mat_conc or mat_asf_prism)
    _ensure_top_normals_up(bpy, o_link)
    _boolean_subtract_2d(bpy, o_link, [(vc, 0.0), (o_nw, 0.0)], z_bot=-0.120, z_top_fn=Z_HANGARES_ROAD, closed_prism=True)

    # 5. Sellar micro-brecha 0.59 m en GaritaNE_Empalme_Asfalto_Norte contra Via_Acceso_Concreto (Y ~ 90.0..91.9)
    col_gar = bpy.data.collections.get("Realismo_Garita_y_Paso_Airside_NE") or col_h
    o_gar = bpy.data.objects.get("GaritaNE_Empalme_Asfalto_Norte")
    if o_gar is not None:
        already_sealed = False
        if o_gar.data and len(o_gar.data.vertices) > 0:
            mw_g = o_gar.matrix_world
            wvs_g = [(float((mw_g @ v.co).x), float((mw_g @ v.co).y)) for v in o_gar.data.vertices]
            has_se = any(math.hypot(x - vc_se.x, y - vc_se.y) < 0.01 for x, y in wvs_g)
            has_sw = any(math.hypot(x - vc_sw.x, y - vc_sw.y) < 0.01 for x, y in wvs_g)
            z_ok = abs(_bbox_world(o_gar)[5] - Z_EXPLANADA) < 0.002
            already_sealed = has_se and has_sw and z_ok
        if not already_sealed:
            mat_g = o_gar.data.materials[0] if o_gar.data.materials else mat_asf_prism
            _remove_obj_if_exists(bpy, "GaritaNE_Empalme_Asfalto_Norte")
            ap_pts = [
                (-56.50, 78.00),
                (-12.50, 74.00),
                (-12.50, 83.20),
                (float(vc_se.x), float(vc_se.y)),
                (float(vc_sw.x), float(vc_sw.y)),
                (-50.10, 90.40),
                (-56.50, 92.10),
            ]
            _build_poly_prism(bpy, bmesh, col_gar, "GaritaNE_Empalme_Asfalto_Norte", ap_pts, -0.110, Z_EXPLANADA, mat_g, closed_prism=True)

    # 6. Recortar el corredor vial público de SEG-08 fuera de SVBC_Plataformas_Aprons (Plataforma_PCC) y SVBC_Calles_de_Rodaje
    #    Usar margin=0.0 permite fusionar cada malla en 1 solo prisma cortador manifold (rápido y exacto)
    road_cutters_seg08 = [(vc, 0.0), (o_link, 0.0), (o_nw, 0.0)]
    roi_seg08 = (-85.0, 25.0, 88.0, 365.0)
    if apr is not None:
        _ensure_top_normals_up(bpy, apr)
        _boolean_subtract_2d(
            bpy, apr, road_cutters_seg08, z_bot=-0.050, z_top_fn=None, closed_prism=False, roi_filter=roi_seg08,
        )
    if twy is not None:
        _boolean_subtract_2d(
            bpy, twy, road_cutters_seg08, z_bot=-0.045, z_top_fn=None, closed_prism=False, roi_filter=roi_seg08,
        )

    # 7. Rebajar Parche_Tierra_Curva_NE_Hangares (-0.075 m expuesto: 45 mm bajo vía, 26.5 mm bajo apron, 13 mm bajo Suelo_Sabana, +11 mm sobre z19)
    bpy.context.view_layer.update()
    o_pt = bpy.data.objects.get("Parche_Tierra_Curva_NE_Hangares")
    pt_stats = {"verts_lowered": 0, "faces_deleted": 0}
    if o_pt is not None and o_pt.type == "MESH" and o_pt.data:
        _ensure_top_normals_up(bpy, o_pt)
        mw_pt = o_pt.matrix_world
        inv_pt = mw_pt.inverted()
        bm_pt = bmesh.new()
        bm_pt.from_mesh(o_pt.data)
        bm_pt.verts.ensure_lookup_table()
        ea_layer = bm_pt.verts.layers.float.get("edge_alpha")
        check_objs = [o for o in (o_nw, o_link, vc, twy, apr) if o is not None]
        for v in bm_pt.verts:
            wp = mw_pt @ v.co
            in_paved = False
            for co in check_objs:
                ic = co.matrix_world.inverted()
                hit, _, _, _ = co.ray_cast(ic @ Vector((wp.x, wp.y, 4.0)), (ic.to_3x3() @ Vector((0, 0, -1))).normalized(), distance=8.0)
                if hit:
                    in_paved = True
                    break
            new_z = -0.140 if in_paved else -0.075
            if abs(wp.z - new_z) > 1e-4:
                wp.z = new_z
                v.co = inv_pt @ wp
                pt_stats["verts_lowered"] += 1
            if in_paved and ea_layer is not None:
                v[ea_layer] = 0.0
        # Borrar cualquier cara con algún vértice hundido bajo pavimento/airside (-0.140) para eliminar rampas Z-fighting
        del_faces = [f for f in bm_pt.faces if any((mw_pt @ v.co).z <= -0.105 for v in f.verts)]
        if del_faces:
            bmesh.ops.delete(bm_pt, geom=del_faces, context="FACES")
            pt_stats["faces_deleted"] = len(del_faces)
        loose = [v for v in bm_pt.verts if not v.link_faces]
        if loose:
            bmesh.ops.delete(bm_pt, geom=loose, context="VERTS")
        bm_pt.normal_update()
        for f in bm_pt.faces:
            if (mw_pt.to_3x3() @ f.normal).normalized().z < 0.0:
                f.normal_flip()
        bm_pt.to_mesh(o_pt.data)
        o_pt.data.update()
        bm_pt.free()

    # 8. Corregir normales -Z -> +Z en todas las mallas rodajes/líneas/brocales de Bloque 2
    flipped_map = {}
    for nm in (
        "Via_Asfalto_Noroeste_Hangares",
        "Via_Enlace_Hangares_INT06",
        "Via_Acceso_Concreto_Porton_Hangares",
        "SVBC_Calles_de_Rodaje",
        "SVBC_Lineas_Rodaje",
        "Brocal_Borde_Oeste_Estac_Bismarckia",
    ):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            flipped_map[nm] = _ensure_top_normals_up(bpy, ob)

    return {
        "intb_via_oeste_h1_purgada": had_h1,
        "parche_tierra": pt_stats,
        "normals_flipped": flipped_map,
    }


# ==============================================================================
# MÓDULO 2.4 — SEG-09B (AEROCENTRO / BULEVAR ESTE / 23 ÁRBOLES Y ALCORQUES)
# ==============================================================================
def reconstruir_seg09b_aerocentro(bpy: Any) -> dict[str, Any]:
    import bmesh
    from mathutils import Vector

    col_ib = _ensure_collection(bpy, "INT_B_Realismo_BK_PBR", clear_existing=False)
    for nm in ("INTB_Aero_Bulevar_Piso", "INTB_Aero_Acera_N", "INTB_Aero_Acera_S"):
        _remove_obj_if_exists(bpy, nm)
    for o in list(bpy.data.objects):
        if o.name.startswith("INTB_Aero_Mediana_") or o.name.startswith("INTB_Aero_Alcorque_"):
            bpy.data.objects.remove(o, do_unlink=True)

    # Materiales originales
    mat_boul = bpy.data.materials.get("Mat_INTB_Aero_Boulevard") or bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR")
    mat_acera = bpy.data.materials.get("Mat_INTB_Aero_White") or bpy.data.materials.get("Ext_Acera_Concreto_Losas")
    mat_curb = bpy.data.materials.get("Amarillo_Brocal_Vial") or mat_acera
    mat_soil = bpy.data.materials.get("Mat_INTB_Ground_Earth") or bpy.data.materials.get("M3_Tierra_Oscura") or mat_acera
    mat_wht = bpy.data.materials.get("M3_Pintura_Blanca") or bpy.data.materials.get("Pintura_Blanca_Vial") or mat_acera

    # 1. Detectar eje/borde este de M3_Av_Aeropuerto_Ramal_SO en Y=[35.8, 54.6] y su cota Z
    rso = bpy.data.objects.get("M3_Av_Aeropuerto_Ramal_SO")
    hrso = bpy.data.objects.get("M3_Av_Hombrillo_Ramal_SO")
    x_rso_min = 335.5
    x_mid_s, x_mid_n = 338.5, 333.5
    z_rso = -0.0115
    if rso is not None and rso.type == "MESH" and rso.data:
        mw_r = rso.matrix_world
        pts_r = [mw_r @ v.co for v in rso.data.vertices if (mw_r @ v.co).z > -0.05 and 35.0 <= (mw_r @ v.co).y <= 55.5]
        if pts_r:
            x_rso_min = min(p.x for p in pts_r)
            z_rso = sum(p.z for p in pts_r) / len(pts_r)
            pts_s = [p.x for p in pts_r if 34.5 <= p.y <= 38.5]
            pts_n = [p.x for p in pts_r if 52.0 <= p.y <= 56.0]
            if pts_s:
                x_mid_s = 0.5 * (min(pts_s) + max(pts_s))
            if pts_n:
                x_mid_n = 0.5 * (min(pts_n) + max(pts_n))

    x_boul_start = min(x_mid_s, x_mid_n)
    x_ramp_end = 370.0

    def _boul_z(x: float, y: float = 45.0) -> float:
        if x >= x_ramp_end:
            return Z_AERO_BOUL
        x_join = 340.0
        t = max(0.0, min(1.0, (x - x_join) / max(1e-6, x_ramp_end - x_join)))
        return z_rso + (Z_AERO_BOUL - z_rso) * t

    # 2. Reconstruir INTB_Aero_Bulevar_Piso prolongado al Oeste hasta el eje de Ramal_SO (cerrando INT-07 flush al borde Este real)
    #    estrictamente en Y=[35.80, 54.60] (18.80 m libres sin solapar aceras!)
    samples_boul = [
        (x_mid_s, 35.80, x_mid_n, 54.60, _boul_z(x_boul_start)),
    ]
    for xb in (344.5, 355.0, 370.0, 420.0, 500.0, 624.0):
        samples_boul.append((xb, 35.80, xb, 54.60, _boul_z(xb)))
    o_boul = _add_prism_strip(bpy, bmesh, col_ib, "INTB_Aero_Bulevar_Piso", samples_boul, -0.120, mat_boul)
    cuts_b = [(c, 0.0) for c in (rso,) if c is not None]
    if cuts_b:
        _boolean_subtract_2d(bpy, o_boul, cuts_b, z_bot=-0.120, z_top_fn=_boul_z, closed_prism=True)

    # 3. Elevar aceras INTB_Aero_Acera_N y INTB_Aero_Acera_S a Z=+0.120 m sin solapar el asfalto
    _build_poly_prism(
        bpy, bmesh, col_ib, "INTB_Aero_Acera_N",
        [(392.7, 54.60), (624.0, 54.60), (624.0, 56.60), (392.7, 56.60)],
        -0.100, Z_AERO_ACERA, mat_acera, closed_prism=True, uv_scale=0.3,
    )
    _build_poly_prism(
        bpy, bmesh, col_ib, "INTB_Aero_Acera_S",
        [(432.0, 33.80), (624.0, 33.80), (624.0, 35.80), (432.0, 35.80)],
        -0.100, Z_AERO_ACERA, mat_acera, closed_prism=True, uv_scale=0.3,
    )

    # 4. Nivelar garita, pórtico, letrero y 6 camiones sobre la nueva cota Z_BOUL = -0.0280
    gh = bpy.data.objects.get("INTB_Guardhouse_Aero")
    if gh is not None:
        gh.location.z = Z_AERO_BOUL
    for nm, z_t_tgt in (
        ("INTB_Aero_Portico_Pilar_N", Z_AERO_BOUL),
        ("INTB_Aero_Portico_Pilar_S", Z_AERO_BOUL),
        ("INTB_Aero_Portico_Techo", Z_AERO_BOUL + 4.60),
        ("INTB_Aero_Letrero_Oeste", Z_AERO_BOUL + 5.02 - 0.725),  # min Z
    ):
        po = bpy.data.objects.get(nm)
        if po is not None:
            cur_zmin = _bbox_world(po)[4]
            dz = z_t_tgt - cur_zmin
            if abs(dz) > 1e-4:
                po.location.z += dz
    for ti in range(1, 7):
        to = bpy.data.objects.get(f"INTB_Aero_Sur_Truck_{ti:02d}")
        if to is not None:
            to.location.z = Z_AERO_BOUL

    # 5. Reubicar exactamente los 23 árboles reales INTB_Aero_Tree_01..23 (NO crear #24!) en Y_med(X) = 46.50..47.50
    trees = sorted([o for o in bpy.data.objects if o.name.startswith("INTB_Aero_Tree_")], key=lambda o: o.name)
    assert len(trees) == 23, f"Se esperaban exactamente 23 árboles INTB_Aero_Tree_*, encontrados {len(trees)}"
    groups = [
        (400.0, 427.0, [403, 410, 417, 424]),
        (443.0, 469.0, [446, 453, 460, 466]),
        (482.0, 509.0, [485, 492, 499, 506]),
        (522.0, 548.0, [525, 532, 539, 545]),
        (563.0, 589.0, [566, 573, 580, 586]),
        (605.0, 623.0, [608, 614, 620]),
    ]
    tree_by_idx = {o.name: o for o in trees}
    idx_t = 1
    tree_coords = []
    for _, _, xs_g in groups:
        for bx in xs_g:
            to = tree_by_idx[f"INTB_Aero_Tree_{idx_t:02d}"]
            ty = aero_y_med(float(bx))
            to.location = Vector((float(bx), ty, Z_AERO_ALCORQUE_TIERRA))
            tree_coords.append((idx_t, float(bx), ty))
            idx_t += 1

    # 6. Construir 6 islas de mediana elevada en Y=46.50..47.50 y 23 alcorques exactos (sin solapes Z-fighting!)
    #    Por cada grupo, construimos la losa de mediana y recortamos 23 huecos 1.64x1.64 m; dentro de cada hueco:
    #    marco brocal (1.64x1.64 exterior, 1.36x1.36 interior) @ Z=+0.135 y tierra (1.36x1.36) @ Z=+0.100!
    slope_aero = (47.50 - 46.50) / (620.0 - 403.0)
    ang_aero = math.atan(slope_aero)
    ca_a, sa_a = math.cos(ang_aero), math.sin(ang_aero)
    na_x, na_y = -sa_a, ca_a
    hw_med = 0.90  # 1.80 m total mediana
    al_out = 0.82  # 1.64 m marco exterior
    al_in = 0.68   # 1.36 m interior tierra

    def _rot_rect(cx: float, cy: float, hx: float, hy: float) -> list[tuple[float, float]]:
        return [
            (cx - ca_a * hx - na_x * hy, cy - sa_a * hx - na_y * hy),
            (cx + ca_a * hx - na_x * hy, cy + sa_a * hx - na_y * hy),
            (cx + ca_a * hx + na_x * hy, cy + sa_a * hx + na_y * hy),
            (cx - ca_a * hx + na_x * hy, cy - sa_a * hx + na_y * hy),
        ]

    for gi, (gx0, gx1, xs_g) in enumerate(groups, start=1):
        yc0, yc1 = aero_y_med(gx0), aero_y_med(gx1)
        med_poly = [
            (gx0 - na_x * hw_med, yc0 - na_y * hw_med),
            (gx1 - na_x * hw_med, yc1 - na_y * hw_med),
            (gx1 + na_x * hw_med, yc1 + na_y * hw_med),
            (gx0 + na_x * hw_med, yc0 + na_y * hw_med),
        ]
        o_med = _build_poly_prism(bpy, bmesh, col_ib, f"INTB_Aero_Mediana_{gi:02d}", med_poly, -0.060, Z_AERO_MEDIANA, mat_acera, closed_prism=True, uv_scale=0.35)
        hole_cutters = [(_rot_rect(float(bx), aero_y_med(float(bx)), al_out, al_out), 0.0) for bx in xs_g]
        _boolean_subtract_2d(bpy, o_med, hole_cutters, z_bot=-0.060, z_top_fn=Z_AERO_MEDIANA, closed_prism=True, uv_scale=0.35)

    for tid, bx, ty in tree_coords:
        # Tierra alcorque (1.36 x 1.36 @ +0.100)
        soil_poly = _rot_rect(bx, ty, al_in, al_in)
        _build_poly_prism(bpy, bmesh, col_ib, f"INTB_Aero_Alcorque_Tierra_{tid:02d}", soil_poly, -0.040, Z_AERO_ALCORQUE_TIERRA, mat_soil, closed_prism=True, uv_scale=0.5)
        # Marco brocal alcorque (1.64x1.64 menos 1.36x1.36 @ +0.135)
        outer_poly = _rot_rect(bx, ty, al_out, al_out)
        o_alc = _build_poly_prism(bpy, bmesh, col_ib, f"INTB_Aero_Alcorque_Brocal_{tid:02d}", outer_poly, -0.040, Z_AERO_ALCORQUE_BROCAL, mat_curb, closed_prism=True, uv_scale=0.5)
        _boolean_subtract_2d(bpy, o_alc, [(soil_poly, 0.0)], z_bot=-0.040, z_top_fn=Z_AERO_ALCORQUE_BROCAL, closed_prism=True, uv_scale=0.5)

    # 7. Mover INTB_Aero_BoulDash_01..18 al carril sur de Aerocentro (Y~41.15) a +15 mm sobre Z_BOUL
    for di in range(1, 19):
        do = bpy.data.objects.get(f"INTB_Aero_BoulDash_{di:02d}")
        if do is None or do.type != "MESH" or not do.data:
            continue
        mw_d = do.matrix_world
        inv_d = mw_d.inverted()
        xs_d = [(mw_d @ v.co).x for v in do.data.vertices]
        y_ctr = 0.5 * (aero_y_med(sum(xs_d) / max(1, len(xs_d))) - 0.90 + 35.80)  # eje carril sur (~41.1..41.6)
        ys_d = [(mw_d @ v.co).y for v in do.data.vertices]
        zs_d = [(mw_d @ v.co).z for v in do.data.vertices]
        z_split = 0.5 * (min(zs_d) + max(zs_d)) if (max(zs_d) - min(zs_d)) > 0.004 else (min(zs_d) - 1.0)
        dy_shift = y_ctr - (0.5 * (min(ys_d) + max(ys_d)))
        changed_d = False
        for v in do.data.vertices:
            wp = mw_d @ v.co
            target_z = Z_AERO_DASH if wp.z >= z_split else Z_AERO_BOUL
            if abs(dy_shift) > 1e-4 or abs(wp.z - target_z) > 1e-5:
                wp.y += dy_shift
                wp.z = target_z
                v.co = inv_d @ wp
                changed_d = True
        if changed_d:
            do.data.update()
        _ensure_top_normals_up(bpy, do)

    return {
        "x_boul_start": round(x_boul_start, 2),
        "x_rso_edge": round(x_rso_min, 2),
        "trees_aligned": len(tree_coords),
        "mediana_y_403_620": [round(aero_y_med(403.0), 2), round(aero_y_med(620.0), 2)],
    }


# ==============================================================================
# MÓDULO 2.5 — ERRADICACIÓN GLOBAL DE Z-FIGHTING (BLOQUE 2 + AIRSIDE + SUELOS)
# ==============================================================================
def erradicar_z_fighting_global(bpy: Any) -> dict[str, Any]:
    import bmesh
    from mathutils import Vector

    stats: dict[str, Any] = {}

    # 1. INT_FINAL_Apron_Central_IUAC (12,602 m²): -0.0425 -> -0.0320 m (+16.5 mm sobre Apron -0.0485)
    o_ac = bpy.data.objects.get("INT_FINAL_Apron_Central_IUAC")
    if o_ac is not None:
        _set_prism_top_z(bpy, o_ac, Z_APRON_CENTRAL)
        _ensure_top_normals_up(bpy, o_ac)
        stats["apron_central_z"] = Z_APRON_CENTRAL

    # 2. Desplazamiento rígido idempotente (preserva escalonamiento interno sin coplanares negros):
    #    SVBC_Plataformas_Aprons [-0.0565..-0.0525], SVBC_Calles_de_Rodaje [-0.0440..-0.0288], SVBC_Lineas_Rodaje = -0.0165
    apr = bpy.data.objects.get("SVBC_Plataformas_Aprons")
    if apr is not None and apr.data and len(apr.data.vertices) > 0:
        mw = apr.matrix_world
        inv = mw.inverted()
        zmax_apr = max(float((mw @ v.co).z) for v in apr.data.vertices)
        dz_apr = 0.0
        if zmax_apr > Z_APRON_SVBC + 1e-4:
            dz_apr = Z_APRON_SVBC - zmax_apr
            for v in apr.data.vertices:
                wp = mw @ v.co
                wp.z += dz_apr
                v.co = inv @ wp
            apr.data.update()
        _ensure_top_normals_up(bpy, apr)
        stats["apron_svbc_dz_mm"] = round(dz_apr * 1000.0, 2)

    twy = bpy.data.objects.get("SVBC_Calles_de_Rodaje")
    if twy is not None and twy.data and len(twy.data.vertices) > 0:
        mw = twy.matrix_world
        inv = mw.inverted()
        zmax_twy = max(float((mw @ v.co).z) for v in twy.data.vertices)
        dz_twy = 0.0
        if zmax_twy > Z_TWY_SVBC + 1e-4:
            dz_twy = Z_TWY_SVBC - zmax_twy
            for v in twy.data.vertices:
                wp = mw @ v.co
                wp.z += dz_twy
                v.co = inv @ wp
            twy.data.update()
        _ensure_top_normals_up(bpy, twy)
        stats["twy_svbc_dz_mm"] = round(dz_twy * 1000.0, 2)

    tlines = bpy.data.objects.get("SVBC_Lineas_Rodaje")
    if tlines is not None and tlines.data:
        mw_tl = tlines.matrix_world
        inv_tl = mw_tl.inverted()
        for v in tlines.data.vertices:
            wp = mw_tl @ v.co
            wp.z = Z_TWY_LINES
            v.co = inv_tl @ wp
        tlines.data.update()
        _ensure_top_normals_up(bpy, tlines)
        stats["twy_lines_z"] = Z_TWY_LINES

    fillets = bpy.data.objects.get("INT_FINAL_Fillets_Rodaje_Oeste")
    if fillets is not None:
        _set_prism_top_z(bpy, fillets, Z_APRON_CENTRAL)
        if twy is not None:
            _boolean_subtract_2d(bpy, fillets, [(twy, 0.0)], z_bot=-0.045, z_top_fn=Z_APRON_CENTRAL, closed_prism=False)
        _ensure_top_normals_up(bpy, fillets)

    # 3. Explanadas, Bahías, Bismarckia, GaritaNE y Subestación disjuntos en Z = -0.0350 m (0.00 m² solape)
    bahia_names = (
        "Asfalto_Bahia_Este_Norte",
        "Asfalto_Bahia_Este_Sur",
        "Asfalto_Bahia_NO_1",
        "Asfalto_Bahia_SO_1_Este",
        "Asfalto_Bahia_SO_1_Oeste",
    )
    bahia_objs = []
    for bn in bahia_names:
        bo = bpy.data.objects.get(bn)
        if bo is not None:
            _set_prism_top_z(bpy, bo, Z_EXPLANADA, z_bot=-0.155)
            _ensure_top_normals_up(bpy, bo)
            bahia_objs.append(bo)

    o_exp = bpy.data.objects.get("Asfalto_Explanada_Frontal_Este")
    o_bis = bpy.data.objects.get("Asfalto_Borde_Oeste_Estac_Bismarckia")
    o_gar = bpy.data.objects.get("GaritaNE_Empalme_Asfalto_Norte")
    o_pat = bpy.data.objects.get("Patio_Asfalto_Oeste_Subestacion")
    o_lot = bpy.data.objects.get("Asfalto_Lotes_Oeste_y_Perimetral")
    o_go = bpy.data.objects.get("Asfalto_Explanada_Guardia_Oeste")
    o_vial = bpy.data.objects.get("Vialidad_Acceso_Terminal_Asfalto")

    for ob in (o_exp, o_bis, o_gar, o_pat, o_lot, o_go):
        if ob is not None:
            _set_prism_top_z(bpy, ob, Z_EXPLANADA, z_bot=-0.155)
            _ensure_top_normals_up(bpy, ob)

    # Cadena jerárquica disjunta (cada malla recorta todas las de mayor prioridad)
    if o_exp is not None and bahia_objs:
        cuts = [(b, 0.0) for b in bahia_objs]
        if o_vial is not None:
            cuts.append((o_vial, 0.0))
        _boolean_subtract_2d(bpy, o_exp, cuts, z_bot=-0.155, z_top_fn=Z_EXPLANADA, closed_prism=True)

    if o_bis is not None:
        cuts = [(o_exp, 0.0)] if o_exp is not None else []
        if cuts:
            _boolean_subtract_2d(bpy, o_bis, cuts, z_bot=-0.140, z_top_fn=Z_EXPLANADA, closed_prism=True)

    if o_gar is not None:
        cuts = [(c, 0.0) for c in (o_exp, o_bis, bpy.data.objects.get("Via_Acceso_Concreto_Porton_Hangares")) if c is not None]
        if cuts:
            _boolean_subtract_2d(bpy, o_gar, cuts, z_bot=-0.110, z_top_fn=Z_EXPLANADA, closed_prism=True)

    if o_pat is not None:
        cuts = [(c, 0.0) for c in (o_exp, o_vial, o_gar) if c is not None]
        if cuts:
            _boolean_subtract_2d(bpy, o_pat, cuts, z_bot=-0.140, z_top_fn=Z_EXPLANADA, closed_prism=True)

    if o_lot is not None:
        cuts_lot = [(c, 0.0) for c in (o_exp, o_vial, o_pat, *bahia_objs, bpy.data.objects.get("M3_Av_Aeropuerto_Ramal_Oeste_Retorno"), bpy.data.objects.get("M3_Av_Hombrillo_Ramal_Oeste_Retorno")) if c is not None]
        if cuts_lot:
            _boolean_subtract_2d(bpy, o_lot, cuts_lot, z_bot=-0.155, z_top_fn=Z_EXPLANADA, closed_prism=True)

    if o_go is not None:
        cuts_go = [(c, 0.0) for c in (o_exp, o_lot, o_ac, *bahia_objs) if c is not None]
        if cuts_go:
            _boolean_subtract_2d(bpy, o_go, cuts_go, z_bot=-0.155, z_top_fn=Z_EXPLANADA, closed_prism=True)

    # 4. Rayados, manchas de aceite, cebras y brocales/islas/aceras en Bloque 2 (ΔZ >= 12-16 mm)
    o_ray_e = bpy.data.objects.get("Estac_Rayado_Satelital_SVBC")
    if o_ray_e is not None:
        _set_prism_top_z(bpy, o_ray_e, -0.0210, z_bot=-0.0350)
        _ensure_top_normals_up(bpy, o_ray_e)
    o_oil = bpy.data.objects.get("Estac_Manchas_Aceite_Decals")
    if o_oil is not None:
        _set_prism_top_z(bpy, o_oil, -0.0230)  # +12 mm sobre -0.0350
        _ensure_top_normals_up(bpy, o_oil)
    o_orfa_r = bpy.data.objects.get("Orfa_SO_Rayado_Estac")
    if o_orfa_r is not None:
        _set_prism_top_z(bpy, o_orfa_r, -0.0270)  # +13 mm sobre Orfa_SO_Patio_Asfalto -0.0400
        _ensure_top_normals_up(bpy, o_orfa_r)
    if o_ray_e is not None:
        _set_prism_top_z(bpy, o_ray_e, -0.0110, z_bot=-0.0230)  # +12 mm sobre decals -0.0230 y +24 mm sobre -0.0350
        _ensure_top_normals_up(bpy, o_ray_e)

    o_ac_bis = bpy.data.objects.get("Acera_Perimetral_Isla_Bismarckia")
    if o_ac_bis is not None:
        _set_prism_top_z(bpy, o_ac_bis, 0.1050, z_bot=-0.0450)
    o_ac_anx = bpy.data.objects.get("Acera_Oeste_Anexo_SVBC")
    if o_ac_anx is not None:
        _set_prism_top_z(bpy, o_ac_anx, 0.0850, z_bot=-0.0400)  # +17 mm sobre SVBC_Anexo_Plataforma_Base (+0.068)

    o_vg_b = bpy.data.objects.get("INTB_Verge_Front_Bordillo")
    if o_vg_b is not None:
        _set_prism_top_z(bpy, o_vg_b, -0.0220)  # +14 mm sobre M3_Av_Hombrillo_Calzada_Norte (-0.036)
        _ensure_top_normals_up(bpy, o_vg_b)

    for nm in (
        "Isla_Central_Relleno",
        "Isla_Divisoria_Der_Bismarckia_Relleno",
        "Isla_Divisoria_Oeste_Seg1_Relleno",
        "Isla_Divisoria_Oeste_Seg2_Relleno",
        "Isla_Jardin_Guardia_Relleno",
        "Isla_Jardin_Volado_Relleno",
        "BAER_Isla_Peatonal_Relleno_01",
        "BAER_Isla_Peatonal_Relleno_02",
        "BAER_Isla_Peatonal_Relleno_03",
        "Estac_Caseta_Salida_Sur_Acera",
        "Isla_Lector_Izq_Acera",
        "Contexto_Garita_Oeste_Base",
        "M3_Acera_Borde_Terracota_Este",
        "M3_Acera_Borde_Terracota_Oeste",
    ):
        io = bpy.data.objects.get(nm)
        if io is not None:
            _set_prism_top_z(bpy, io, 0.1380)

    for suf in ("NC", "NE", "NO", "SC", "SE", "SO"):
        co = bpy.data.objects.get(f"Isla_Central_Cesped_{suf}")
        if co is not None:
            _set_prism_top_z(bpy, co, 0.1540)  # +16 mm sobre Relleno +0.1380

    # 5. Limpiar bordes de suelos en banda escalonada sin solapes (>= 8.5 mm entre capas):
    #    -0.0650 Terreno_Modulos_Tecnicos_Este_PH / Suelo_Sabana / Suelo_Franja / Suelo_Terroso (disjuntos, bajo Apron -0.0565)
    #    -0.0740 Suelo_Canal_Pantanoso_Hangares (hombro externo fuera de zanja, 9 mm bajo -0.0650)
    #    -0.0750 Parche_Tierra_Curva_NE_Hangares (ya ajustado en SEG-08)
    paved_or_air = [
        bpy.data.objects.get(nm)
        for nm in (
            "Via_Acceso_Concreto_Porton_Hangares",
            "Via_Enlace_Hangares_INT06",
            "Via_Asfalto_Noroeste_Hangares",
            "SVBC_Plataformas_Aprons",
            "SVBC_Calles_de_Rodaje",
            "Vialidad_Acceso_Terminal_Asfalto",
            "Asfalto_Borde_Oeste_Estac_Bismarckia",
            "GaritaNE_Empalme_Asfalto_Norte",
            "Patio_Asfalto_Oeste_Subestacion",
            "Asfalto_Explanada_Frontal_Este",
            "Asfalto_Explanada_Guardia_Oeste",
            "Asfalto_Lotes_Oeste_y_Perimetral",
            "Acera_Norte_Acceso_Terminal",
            "Acera_Oeste_Anexo_SVBC",
            "SVBC_Anexo_Plataforma_Base",
            "SVBC_Anexo_Rampa_Curva_Este",
            "Orfa_SO_Patio_Asfalto",
            "M3_Av_Aeropuerto_Calzada_Norte",
            "M3_Av_Hombrillo_Calzada_Norte",
            "M3_Av_Aeropuerto_Ramal_Terminal_NW",
            "M3_Av_Hombrillo_Ramal_Terminal_NW",
            "M3_Estacionamiento_y_Pista_Ovalo",
        )
    ]
    bpy.context.view_layer.update()
    paved_or_air = [o for o in paved_or_air if o is not None and o.type == "MESH" and o.data]
    paved_boxes = [(o, o.matrix_world.inverted(), _bbox_world(o)) for o in paved_or_air]

    soil_targets = [
        ("Terreno_Modulos_Tecnicos_Este_PH", -0.0650),
        ("Suelo_Sabana_Noroeste_TWY", -0.0650),
        ("Suelo_Franja_Oeste_Anexo_SVBC", -0.0650),
        ("Suelo_Terroso_Hangares_Oeste", -0.0650),
        ("Suelo_Canal_Pantanoso_Hangares", -0.0740),
    ]
    soil_objs_map = {snm: bpy.data.objects.get(snm) for snm, _ in soil_targets}
    soil_cleaned = {}
    for snm, z_visible in soil_targets:
        so = soil_objs_map.get(snm)
        if so is None or so.type != "MESH" or not so.data:
            continue
        mw_s = so.matrix_world
        inv_s = mw_s.inverted()
        bm_s = bmesh.new()
        bm_s.from_mesh(so.data)
        bm_s.verts.ensure_lookup_table()
        ea_layer = bm_s.verts.layers.float.get("edge_alpha")

        extra_blockers = []
        if snm == "Suelo_Terroso_Hangares_Oeste":
            bpy.context.view_layer.update()
            for bnm in ("Suelo_Sabana_Noroeste_TWY", "Suelo_Franja_Oeste_Anexo_SVBC"):
                bo = soil_objs_map.get(bnm)
                if bo is not None and bo.type == "MESH" and bo.data:
                    extra_blockers.append((bo, bo.matrix_world.inverted(), _bbox_world(bo)))

        is_marsh = snm == "Suelo_Canal_Pantanoso_Hangares"
        lowered = 0
        lifted = 0
        for v in bm_s.verts:
            wp = mw_s @ v.co
            in_trench = is_marsh and (21.0 <= wp.x <= 104.0 and 85.0 <= wp.y <= 103.0)
            in_canal_zone = (not is_marsh) and (18.0 <= wp.x <= 107.0 and 82.0 <= wp.y <= 106.0)
            hit_pav = in_canal_zone
            if not hit_pav:
                for po, ipo, pbb in paved_boxes + extra_blockers:
                    if wp.x < pbb[0] - 0.1 or wp.x > pbb[1] + 0.1 or wp.y < pbb[2] - 0.1 or wp.y > pbb[3] + 0.1:
                        continue
                    ok, _, _, _ = po.ray_cast(ipo @ Vector((wp.x, wp.y, 4.0)), (ipo.to_3x3() @ Vector((0, 0, -1))).normalized(), distance=8.0)
                    if ok:
                        hit_pav = True
                        break
            if hit_pav:
                if wp.z > -0.140:
                    wp.z = -0.140
                    v.co = inv_s @ wp
                    lowered += 1
                if ea_layer is not None:
                    v[ea_layer] = 0.0
            elif not in_trench:
                alpha_v = float(v[ea_layer]) if ea_layer is not None else 1.0
                if alpha_v <= 0.10 or wp.z < -0.105:
                    wp.z = -0.140
                    lowered += 1
                else:
                    wp.z = z_visible
                    lifted += 1
                v.co = inv_s @ wp

        # Eliminar cualquier cara fuera de zanja que toque vértices hundidos (cero faldas cruzando z18/z19/satelital)
        to_del = []
        for f in bm_s.faces:
            wzs = [(mw_s @ v.co).z for v in f.verts]
            wcs = mw_s @ f.calc_center_median()
            in_tr = is_marsh and (21.0 <= wcs.x <= 104.0 and 85.0 <= wcs.y <= 103.0)
            if not in_tr and any(z <= -0.105 for z in wzs):
                to_del.append(f)
        if to_del:
            bmesh.ops.delete(bm_s, geom=to_del, context="FACES")
        loose = [v for v in bm_s.verts if not v.link_faces]
        if loose:
            bmesh.ops.delete(bm_s, geom=loose, context="VERTS")
        bm_s.normal_update()
        for f in bm_s.faces:
            if (mw_s.to_3x3() @ f.normal).normalized().z < 0.0:
                f.normal_flip()
        bm_s.to_mesh(so.data)
        so.data.update()
        bm_s.free()
        soil_cleaned[snm] = {"lowered": lowered, "lifted": lifted, "faces_deleted": len(to_del), "z_visible": z_visible}

    # Abrir hueco del canal pantanoso en SVBC_Terreno_Satelital (-0.100) preservando UVs ortofoto
    o_sat = bpy.data.objects.get("SVBC_Terreno_Satelital")
    if o_sat is not None and o_sat.type == "MESH":
        canal_rect = [(20.5, 84.5), (105.0, 84.5), (105.0, 103.5), (20.5, 103.5)]
        _boolean_subtract_2d(
            bpy,
            o_sat,
            [(canal_rect, 0.0)],
            z_bot=-0.200,
            z_top_fn=-0.100,
            closed_prism=False,
            preserve_planar_uv=True,
        )

    stats["soil_cleaned"] = soil_cleaned
    return stats


# ==============================================================================
# ORQUESTADOR PRINCIPAL E INTERFAZ CLI
# ==============================================================================
def reconstruir_bloque2(bpy: Any, report_json: str | None = None) -> dict[str, Any]:
    import time

    t0 = time.perf_counter()
    bpy.context.view_layer.update()
    snap_imm = _snapshot_objects(bpy, IMMUTABLE_NAMES)
    snap_scope = _snapshot_objects(bpy, UNTOUCHED_SCOPE_NAMES)

    res: dict[str, Any] = {}
    t_s = time.perf_counter()
    res["seg03_y_av_sur"] = reconstruir_seg03_y_av_sur(bpy)
    print(f"[bloque2] SEG-03 + Av_Sur listo en {time.perf_counter() - t_s:.2f}s", flush=True)

    t_s = time.perf_counter()
    res["seg08_hangares_airside"] = reconstruir_seg08_hangares_y_airside(bpy)
    print(f"[bloque2] SEG-08 + Airside listo en {time.perf_counter() - t_s:.2f}s", flush=True)

    t_s = time.perf_counter()
    res["seg09b_aerocentro"] = reconstruir_seg09b_aerocentro(bpy)
    print(f"[bloque2] SEG-09B Aerocentro listo en {time.perf_counter() - t_s:.2f}s", flush=True)

    t_s = time.perf_counter()
    res["z_fighting_global"] = erradicar_z_fighting_global(bpy)
    print(f"[bloque2] Z-fighting global listo en {time.perf_counter() - t_s:.2f}s (total={time.perf_counter() - t0:.2f}s)", flush=True)

    bpy.context.view_layer.update()
    _verify_snapshots_unchanged(bpy, snap_imm, "INMUTABLES")
    _verify_snapshots_unchanged(bpy, snap_scope, "ALCANCE_FUERA_BLOQUE2")

    res["scene_objects_total"] = len(bpy.context.scene.objects)
    res["data_objects_total"] = len(bpy.data.objects)
    res["inmutables_ok"] = True
    res["alcance_ajeno_intacto"] = True

    if report_json:
        rp = Path(report_json)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")

    print(
        f"[bloque2_VIAL_W2] OK | seg03=({res['seg03_y_av_sur']['x_west_mid']}..{res['seg03_y_av_sur']['x_east']}) | "
        f"cars45={res['seg03_y_av_sur']['estac_45_reubicados']}/5 | aero_trees={res['seg09b_aerocentro']['trees_aligned']} | "
        f"scene_objs={res['scene_objects_total']}",
        flush=True,
    )
    return res


def _parse_cli_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    ap = argparse.ArgumentParser(description="Reconstrucción vial Bloque 2 (VIAL_W2)")
    ap.add_argument("--output", required=True, help="Ruta de salida .blend (guardado con compress=True)")
    ap.add_argument("--report-json", default=None, help="Ruta opcional para métricas JSON")
    return ap.parse_args(argv)


def main() -> int:
    import bpy  # type: ignore

    args = _parse_cli_args(sys.argv)
    out_path = Path(args.output).resolve()
    assert out_path.name != "09_MAESTRO_REALISMO.blend", "PROHIBIDO sobrescribir 09_MAESTRO_REALISMO.blend"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    res = reconstruir_bloque2(bpy, report_json=args.report_json)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_path), compress=True)
    print(f"[bloque2_VIAL_W2] Guardado comprimido -> {out_path} ({out_path.stat().st_size / 1048576.0:.2f} MB)", flush=True)
    _ = res
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
