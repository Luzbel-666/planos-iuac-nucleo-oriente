"""
scripts/realismo/sanear_entorno_p2_y_zona_tecnica.py

Correcciones geometricas e industriales idempotentes para la vista P2 (v7_2):
  1. Elimina el arbol `M4_Veg_shade_a_099` incrustado dentro de `SVBC_Anexo`
     y poda por BVH vertical todos los vertices de nubes GN de vegetacion
     cercana (`Veg_AnexoOeste_*`, `ParcheOeste_*`, `Vegetacion_*_Oeste`) que
     caigan sobre asfalto, acera, brocal o edificio (margen 0.45 m).
  2. Elimina los fragmentos huerfanos de brocal ("muritos raros en el
     asfalto") en `B3_SEG09C_CORR08_Via_SW_SENIAT_Brocales` (`Y > -88.5` y
     `X < 19.5`) sin tocar `B3_SEG09C_CORR08_Via_SW_SENIAT_Asfalto`.
  3. Levanta en 3D y cerca perimetralmente dos recintos tecnicos bajo la
     coleccion `Realismo_Zona_Tecnica_Subestacion` (hija unica de
     `SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves`):
       - Zona 1: Complejo Tecnico / Planta Electrica y Subestacion SVBC
         (terreno 3D con relieve, patios de concreto, losa tecnica elevada,
         equipos HVAC/transformadores/caseta, cerca malla ciclon con zocalo,
         brazos a 45 deg, 3 hilos de puas y porton interno SW).
       - Zona 2: Recinto Servicios Oeste / Pabellon Naranja (patio concreto 3D
         y cerca perimetral conectando con el porton vehicular de entrada).
       - Porton vehicular de portico sobre `CORR08` uniendo Zona 2 <-> Zona 1.

Compatible con Blender 3.6.23 LTS y 4.5.9 LTS.
"""
from __future__ import annotations

import math
from typing import Any

COL_NAME = "Realismo_Zona_Tecnica_Subestacion"
PARENT_SEC_NAME = "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves"

VEG_PRUNE_NAMES = (
    "Veg_AnexoOeste_Arbustos",
    "Veg_AnexoOeste_GramaVerde",
    "Veg_AnexoOeste_PastoSeco",
    "ParcheOeste_Arbustos",
    "ParcheOeste_GramaAlta",
    "ParcheOeste_GramaVerde",
    "Vegetacion_GramaVerde_3D_Oeste",
    "Vegetacion_PastoSeco_3D_Oeste",
    "Vegetacion_Transicion_Grama_Tierra",
    "Vegetacion_Transicion_Maleza_Tierra",
)

PAVE_TOKENS = (
    "asfalto",
    "acera",
    "brocal",
    "vialidad",
    "calzada",
    "hombrillo",
    "b1_",
    "b2_",
    "b3_",
    "anexo_plataforma",
    "anexo_muro",
    "anexo_patio",
    "anexo_bloque",
    "anexo_losa",
    "estac_",
)

ASPHALT_GUARD_NAMES = (
    "B3_SEG09C_CORR08_Via_SW_SENIAT_Asfalto",
    "Asfalto_Lotes_Oeste_y_Perimetral",
    "Asfalto_Explanada_Guardia_Oeste",
    "INTB_SENIAT_ARFF_Losa",
)

ZONE1_POLY: list[tuple[float, float]] = [
    (23.2, -85.8),
    (29.5, -80.0),
    (44.0, -76.5),
    (64.0, -73.0),
    (86.0, -70.0),
    (106.0, -68.5),
    (120.0, -75.0),
    (122.0, -96.0),
    (116.5, -114.5),
    (101.0, -127.0),
    (88.0, -138.0),
    (71.5, -143.0),
    (56.5, -129.0),
    (44.0, -112.5),
    (32.5, -97.5),
]

ZONE2_POLY: list[tuple[float, float]] = [
    (-3.5, -88.5),
    (12.2, -90.5),
    (24.5, -106.5),
    (35.5, -121.0),
    (44.0, -135.5),
    (22.0, -138.5),
    (-3.5, -124.0),
]


def _poly_signed_area(poly: list[tuple[float, float]]) -> float:
    n = len(poly)
    s = 0.0
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        s += x0 * y1 - x1 * y0
    return 0.5 * s


def _point_in_poly(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _centroid(poly: list[tuple[float, float]]) -> tuple[float, float]:
    n = float(len(poly))
    return (sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n)


def _pseudo_noise(x: float, y: float) -> float:
    return (
        0.50 * math.sin(x * 0.14 + y * 0.11)
        + 0.30 * math.cos(x * 0.29 - y * 0.23)
        + 0.20 * math.sin(x * 0.53 + y * 0.47)
    )


def _build_bvh_from_objects(objs: list[Any]) -> tuple[Any, int]:
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    verts: list[Any] = []
    polys: list[tuple[int, int, int]] = []
    v_off = 0
    for o in objs:
        if o is None or o.type != "MESH" or not o.data or len(o.data.vertices) == 0:
            continue
        mw = o.matrix_world
        me = o.data
        for v in me.vertices:
            verts.append(mw @ v.co)
        for p in me.polygons:
            vs = [v_off + vi for vi in p.vertices]
            if len(vs) == 3:
                polys.append((vs[0], vs[1], vs[2]))
            elif len(vs) > 3:
                for k in range(1, len(vs) - 1):
                    polys.append((vs[0], vs[k], vs[k + 1]))
        v_off += len(me.vertices)
    if not polys:
        return None, 0
    return BVHTree.FromPolygons(verts, polys), len(polys)


def _hits_bvh_xy(bvh: Any, x: float, y: float, radius: float = 0.0) -> bool:
    from mathutils import Vector

    if bvh is None:
        return False
    down = Vector((0.0, 0.0, -1.0))
    offsets = [(0.0, 0.0)]
    if radius > 0.0:
        offsets += [
            (radius, 0.0),
            (-radius, 0.0),
            (0.0, radius),
            (0.0, -radius),
            (radius * 0.707, radius * 0.707),
            (-radius * 0.707, radius * 0.707),
            (radius * 0.707, -radius * 0.707),
            (-radius * 0.707, -radius * 0.707),
        ]
    for dx, dy in offsets:
        loc, _norm, _idx, _dist = bvh.ray_cast(Vector((x + dx, y + dy, 10.0)), down, 15.0)
        if loc is not None:
            return True
    return False


def _retract_from_asphalt(
    pt: tuple[float, float],
    target_xy: tuple[float, float],
    asphalt_bvh: Any,
    min_clr: float = 0.65,
    step_m: float = 0.5,
    max_steps: int = 16,
) -> tuple[float, float]:
    px, py = pt
    if asphalt_bvh is None or not _hits_bvh_xy(asphalt_bvh, px, py, radius=min_clr):
        return (px, py)
    dx = target_xy[0] - px
    dy = target_xy[1] - py
    dist = math.hypot(dx, dy)
    if dist < 1e-3:
        return (px, py)
    ux, uy = dx / dist, dy / dist
    for step in range(1, max_steps + 1):
        cx = px + ux * (step * step_m)
        cy = py + uy * (step * step_m)
        if not _hits_bvh_xy(asphalt_bvh, cx, cy, radius=min_clr):
            return (round(cx, 3), round(cy, 3))
    return (px, py)


def _get_or_make_pbr(bpy: Any, name: str, rgba: tuple[float, float, float, float], rough: float, met: float) -> Any:
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = met
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _ensure_tech_collection(bpy: Any) -> Any:
    parent = bpy.data.collections.get(PARENT_SEC_NAME) or bpy.context.scene.collection
    col = bpy.data.collections.get(COL_NAME)
    if col is None:
        col = bpy.data.collections.new(COL_NAME)
    else:
        for o in list(col.objects):
            data = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if data is not None and data.users == 0 and isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
    if col.name not in parent.children:
        parent.children.link(col)
    # Desvincular de cualquier otro padre (incl. Scene Collection)
    candidates = [bpy.context.scene.collection] + list(bpy.data.collections)
    for par in candidates:
        if par != parent and par != col and col.name in par.children:
            par.children.unlink(col)
    col.hide_viewport = False
    col.hide_render = False
    return col


def _add_tube(bm: Any, p_a: tuple[float, float, float], p_b: tuple[float, float, float], radius: float, segs: int = 8) -> None:
    import bmesh
    from mathutils import Matrix, Vector

    va = Vector(p_a)
    vb = Vector(p_b)
    dv = vb - va
    length = dv.length
    if length < 1e-4:
        return
    mid = (va + vb) * 0.5
    rot = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized()).to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=length
    )
    bmesh.ops.transform(bm, matrix=Matrix.Translation(mid) @ rot, verts=ret["verts"])


def _add_box_seg(bm: Any, ax: float, ay: float, bx: float, by: float, hw: float, z0: float, z1: float) -> None:
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    if length < 1e-4:
        return
    nx, ny = -dy / length * hw, dx / length * hw
    pts = [
        (ax - nx, ay - ny, z0),
        (ax + nx, ay + ny, z0),
        (bx + nx, by + ny, z0),
        (bx - nx, by - ny, z0),
        (ax - nx, ay - ny, z1),
        (ax + nx, ay + ny, z1),
        (bx + nx, by + ny, z1),
        (bx - nx, by - ny, z1),
    ]
    vs = [bm.verts.new(p) for p in pts]
    for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([vs[k] for k in f])


def _add_axis_box(
    bm: Any,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat_idx: int = 0,
) -> None:
    pts = [
        (x0, y0, z0),
        (x1, y0, z0),
        (x1, y1, z0),
        (x0, y1, z0),
        (x0, y0, z1),
        (x1, y0, z1),
        (x1, y1, z1),
        (x0, y1, z1),
    ]
    vs = [bm.verts.new(p) for p in pts]
    for f_idx in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        f = bm.faces.new([vs[k] for k in f_idx])
        f.material_index = mat_idx


def _add_chainlink_panel(
    bm: Any,
    uv_layer: Any,
    ax: float,
    ay: float,
    bx: float,
    by: float,
    z0: float,
    z1: float,
    u_start: float,
) -> float:
    length = math.hypot(bx - ax, by - ay)
    if length < 1e-4:
        return u_start
    h = z1 - z0
    v0 = bm.verts.new((ax, ay, z0))
    v1 = bm.verts.new((bx, by, z0))
    v2 = bm.verts.new((bx, by, z1))
    v3 = bm.verts.new((ax, ay, z1))
    f = bm.faces.new((v0, v1, v2, v3))
    for lp, uv in zip(f.loops, ((u_start, 0.0), (u_start + length, 0.0), (u_start + length, h), (u_start, h))):
        lp[uv_layer].uv = uv
    return u_start + length


def _finalize_bm(bpy: Any, col: Any, bm: Any, name: str, mats: list[Any]) -> Any:
    bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        if m is not None:
            me.materials.append(m)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def _remove_anexo_tree_and_prune_veg(bpy: Any) -> dict[str, Any]:
    import bmesh
    from mathutils import Vector

    removed_tree = False
    t_obj = bpy.data.objects.get("M4_Veg_shade_a_099")
    if t_obj is not None:
        t_data = t_obj.data
        bpy.data.objects.remove(t_obj, do_unlink=True)
        if t_data is not None and t_data.users == 0 and isinstance(t_data, bpy.types.Mesh):
            bpy.data.meshes.remove(t_data)
        removed_tree = True

    pave_objs: list[Any] = []
    for o in bpy.data.objects:
        if o.hide_render or o.type != "MESH" or not o.data or len(o.data.vertices) == 0:
            continue
        nl = o.name.lower()
        if not any(tok in nl for tok in PAVE_TOKENS):
            continue
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        xs = [p.x for p in pts]
        ys = [p.y for p in pts]
        if max(xs) - min(xs) > 400.0 or max(ys) - min(ys) > 400.0:
            continue
        if max(xs) >= -95.0 and min(xs) <= 70.0 and max(ys) >= 15.0 and min(ys) <= 170.0:
            pave_objs.append(o)

    pave_bvh, pave_tris = _build_bvh_from_objects(pave_objs)
    pruned: dict[str, int] = {}
    for vname in VEG_PRUNE_NAMES:
        vo = bpy.data.objects.get(vname)
        if vo is None or vo.type != "MESH" or not vo.data or pave_bvh is None:
            continue
        mw = vo.matrix_world
        bm = bmesh.new()
        bm.from_mesh(vo.data)
        to_del = []
        for v in bm.verts:
            wp = mw @ v.co
            if -95.0 <= wp.x <= 70.0 and 15.0 <= wp.y <= 170.0:
                if _hits_bvh_xy(pave_bvh, wp.x, wp.y, radius=0.45):
                    to_del.append(v)
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="VERTS")
            bm.to_mesh(vo.data)
            vo.data.update()
        bm.free()
        pruned[vname] = len(to_del)

    return {
        "removed_M4_Veg_shade_a_099": removed_tree,
        "pave_bvh_objs": len(pave_objs),
        "pave_bvh_tris": pave_tris,
        "pruned_verts": pruned,
        "total_pruned": sum(pruned.values()),
    }


def _clean_corr08_orphan_curbs(bpy: Any) -> dict[str, Any]:
    import bmesh

    obj = bpy.data.objects.get("B3_SEG09C_CORR08_Via_SW_SENIAT_Brocales")
    if obj is None or obj.type != "MESH" or not obj.data:
        return {"found": False, "faces_removed": 0, "verts_removed": 0}
    mw = obj.matrix_world
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    del_faces = []
    for f in bm.faces:
        wc = mw @ f.calc_center_median()
        if wc.y > -88.5 and wc.x < 19.5:
            del_faces.append(f)
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    loose_verts = [v for v in bm.verts if len(v.link_faces) == 0]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
    if del_faces or loose_verts:
        bm.normal_update()
        bm.to_mesh(obj.data)
        obj.data.update()
    bm.free()
    return {
        "found": True,
        "faces_removed": len(del_faces),
        "verts_removed": len(loose_verts),
    }


def _build_fence_from_segments(
    bpy: Any,
    col: Any,
    prefix: str,
    segments: list[tuple[tuple[float, float], tuple[float, float]]],
    outward_sign: float,
    mats: dict[str, Any],
    post_spacing: float = 3.2,
    internal_gate: tuple[tuple[float, float], tuple[float, float]] | None = None,
) -> dict[str, Any]:
    import bmesh

    bm_steel = bmesh.new()
    bm_malla = bmesh.new()
    uv_malla = bm_malla.loops.layers.uv.new("UVMap")
    bm_curb = bmesh.new()
    bm_barb = bmesh.new()

    u_acc = 0.0
    posts_pts: list[tuple[float, float]] = []
    total_len = 0.0

    for (ax, ay), (bx, by) in segments:
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < 0.15:
            continue
        total_len += length
        ux, uy = dx / length, dy / length
        # CCW -> outward_sign=+1 -> (uy, -ux); CW -> outward_sign=-1 -> (-uy, ux)
        out_x = outward_sign * uy
        out_y = -outward_sign * ux

        n_sp = max(2, int(round(length / post_spacing)))
        for k in range(n_sp + 1):
            t = k / n_sp
            px, py = ax + dx * t, ay + dy * t
            _add_tube(bm_steel, (px, py, -0.10), (px, py, 2.40), 0.038 if (k == 0 or k == n_sp) else 0.030, segs=8)
            posts_pts.append((px, py))
            # Brazo a 45 deg hacia el exterior
            arm_len = 0.48
            arm_dx = out_x * arm_len * 0.7071
            arm_dy = out_y * arm_len * 0.7071
            arm_dz = arm_len * 0.7071
            _add_tube(bm_steel, (px, py, 2.38), (px + arm_dx, py + arm_dy, 2.38 + arm_dz), 0.020, segs=6)

        # Zocalo de concreto continuo
        _add_box_seg(bm_curb, ax, ay, bx, by, 0.095, -0.08, 0.18)
        # 3 largueros horizontales
        for rz in (0.30, 1.30, 2.34):
            _add_tube(bm_steel, (ax, ay, rz), (bx, by, rz), 0.022, segs=6)
        # Malla ciclon
        u_acc = _add_chainlink_panel(bm_malla, uv_malla, ax, ay, bx, by, 0.16, 2.34, u_acc)
        # 3 hilos de alambre de puas hasta Z=2.80
        for bf in (0.33, 0.67, 1.00):
            ox = out_x * 0.48 * 0.7071 * bf
            oy = out_y * 0.48 * 0.7071 * bf
            oz = 2.38 + 0.42 * bf
            _add_tube(bm_barb, (ax + ox, ay + oy, oz), (bx + ox, by + oy, oz), 0.008, segs=4)

    # Porton metalico galvanizado de doble hoja opcional (vano interno SW Zona 1)
    if internal_gate is not None:
        (gx0, gy0), (gx1, gy1) = internal_gate
        gdx, gdy = gx1 - gx0, gy1 - gy0
        gl = math.hypot(gdx, gdy)
        if gl > 0.5:
            _add_tube(bm_steel, (gx0, gy0, -0.10), (gx0, gy0, 2.52), 0.058, segs=10)
            _add_tube(bm_steel, (gx1, gy1, -0.10), (gx1, gy1, 2.52), 0.058, segs=10)
            mid_x, mid_y = 0.5 * (gx0 + gx1), 0.5 * (gy0 + gy1)
            for ha, hb in (((gx0, gy0), (mid_x, mid_y)), ((mid_x, mid_y), (gx1, gy1))):
                for zb in (0.20, 1.25, 2.30):
                    _add_tube(bm_steel, (ha[0], ha[1], zb), (hb[0], hb[1], zb), 0.028, segs=6)
                n_pk = max(4, int(round(math.hypot(hb[0] - ha[0], hb[1] - ha[1]) / 0.22)))
                for pk in range(n_pk + 1):
                    tt = pk / n_pk
                    px = ha[0] + (hb[0] - ha[0]) * tt
                    py = ha[1] + (hb[1] - ha[1]) * tt
                    _add_tube(bm_steel, (px, py, 0.20), (px, py, 2.30), 0.013, segs=5)

    _finalize_bm(bpy, col, bm_steel, f"{prefix}_Postes_Rieles", [mats["galv"]])
    _finalize_bm(bpy, col, bm_malla, f"{prefix}_Malla_Ciclon", [mats["malla"]])
    _finalize_bm(bpy, col, bm_curb, f"{prefix}_Zocalo_Concreto", [mats["curb"]])
    _finalize_bm(bpy, col, bm_barb, f"{prefix}_Alambre_Puas", [mats["barb"]])

    return {"length_m": round(total_len, 1), "posts": len(posts_pts), "posts_xy": posts_pts}


def _build_poly_surface(
    bpy: Any,
    col: Any,
    name: str,
    poly: list[tuple[float, float]],
    step_m: float,
    z_func: Any,
    z_skirt: float,
    uv_scale: float,
    mat: Any,
    asphalt_bvh: Any | None = None,
    clip_bbox: tuple[float, float, float, float] | None = None,
) -> int:
    import bmesh

    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    x0 = max(min(xs), clip_bbox[0]) if clip_bbox else min(xs)
    x1 = min(max(xs), clip_bbox[1]) if clip_bbox else max(xs)
    y0 = max(min(ys), clip_bbox[2]) if clip_bbox else min(ys)
    y1 = min(max(ys), clip_bbox[3]) if clip_bbox else max(ys)
    nx = max(1, int(math.ceil((x1 - x0) / step_m)))
    ny = max(1, int(math.ceil((y1 - y0) / step_m)))
    dx = (x1 - x0) / nx
    dy = (y1 - y0) / ny

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    v_cache: dict[tuple[int, int], Any] = {}
    faces_added = 0

    def get_v(ix: int, iy: int) -> Any:
        key = (ix, iy)
        if key not in v_cache:
            x = x0 + ix * dx
            y = y0 + iy * dy
            v_cache[key] = bm.verts.new((x, y, float(z_func(x, y))))
        return v_cache[key]

    edge_count: dict[tuple[int, int], tuple[Any, Any, int]] = {}
    for iy in range(ny):
        for ix in range(nx):
            cx = x0 + (ix + 0.5) * dx
            cy = y0 + (iy + 0.5) * dy
            if not _point_in_poly(cx, cy, poly):
                continue
            if asphalt_bvh is not None and _hits_bvh_xy(asphalt_bvh, cx, cy, radius=0.4):
                continue
            v00 = get_v(ix, iy)
            v10 = get_v(ix + 1, iy)
            v11 = get_v(ix + 1, iy + 1)
            v01 = get_v(ix, iy + 1)
            # Evitar pisar asfalto en esquinas
            f = bm.faces.new((v00, v10, v11, v01))
            for lp in f.loops:
                lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)
            faces_added += 1
            for ea, eb in ((v00, v10), (v10, v11), (v11, v01), (v01, v00)):
                k = (min(ea.index, eb.index), max(ea.index, eb.index))
                edge_count[k] = (ea, eb, edge_count[k][2] + 1) if k in edge_count else (ea, eb, 1)

    bm.verts.ensure_lookup_table()
    # Faldones perimetrales hasta z_skirt para cero huecos
    for f in list(bm.faces):
        for e in f.edges:
            if len(e.link_faces) == 1:
                va, vb = e.verts[0], e.verts[1]
                # Orientar segun la cara existente
                va_b = bm.verts.new((va.co.x, va.co.y, z_skirt))
                vb_b = bm.verts.new((vb.co.x, vb.co.y, z_skirt))
                sf = bm.faces.new((va, vb, vb_b, va_b))
                for lp in sf.loops:
                    lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _finalize_bm(bpy, col, bm, name, [mat])
    return faces_added


def _build_tech_zones_and_gates(bpy: Any) -> dict[str, Any]:
    import bmesh
    from mathutils import Vector

    col = _ensure_tech_collection(bpy)
    mats = {
        "galv": _get_or_make_pbr(bpy, "Mat_Cerca_Airside_Acero_Galv", (0.56, 0.58, 0.60, 1.0), 0.42, 0.78),
        "malla": _get_or_make_pbr(bpy, "Mat_Cerca_Airside_Malla_Ciclon", (0.16, 0.17, 0.18, 1.0), 0.52, 0.45),
        "curb": _get_or_make_pbr(bpy, "Mat_Cerca_Airside_Zocalo_Concreto", (0.34, 0.33, 0.31, 1.0), 0.88, 0.0),
        "barb": _get_or_make_pbr(bpy, "Mat_Cerca_Airside_Alambre_Puas", (0.30, 0.32, 0.34, 1.0), 0.35, 0.88),
        "gate_w": _get_or_make_pbr(bpy, "Mat_Porton_Airside_Blanco", (0.86, 0.87, 0.88, 1.0), 0.34, 0.22),
        "yellow": _get_or_make_pbr(bpy, "Amarillo_Brocal_Vial", (0.88, 0.64, 0.04, 1.0), 0.44, 0.04),
        "earth": _get_or_make_pbr(bpy, "Mat_Suelo_Terroso_PolyHaven_SVBC", (0.36, 0.27, 0.17, 1.0), 0.90, 0.0),
        "conc": _get_or_make_pbr(bpy, "Ext_Concreto_Patio_Terrazas_PBR", (0.48, 0.47, 0.44, 1.0), 0.78, 0.0),
        "hvac": _get_or_make_pbr(bpy, "Gris_Industrial_Azotea", (0.30, 0.32, 0.34, 1.0), 0.48, 0.45),
        "dark": _get_or_make_pbr(bpy, "Aluminio_Anodizado_Negro", (0.05, 0.05, 0.06, 1.0), 0.38, 0.82),
    }

    asphalt_objs = [bpy.data.objects.get(nm) for nm in ASPHALT_GUARD_NAMES]
    asphalt_objs = [o for o in asphalt_objs if o is not None and o.type == "MESH" and o.data]
    asphalt_bvh, asphalt_tris = _build_bvh_from_objects(asphalt_objs)

    c1 = _centroid(ZONE1_POLY)
    c2 = _centroid(ZONE2_POLY)
    z1_pts = [_retract_from_asphalt(p, c1, asphalt_bvh, min_clr=0.65) for p in ZONE1_POLY]
    z2_pts = [_retract_from_asphalt(p, c2, asphalt_bvh, min_clr=0.65) for p in ZONE2_POLY]

    # Comprobar orientacion para brazos de puas hacia el exterior
    out1 = 1.0 if _poly_signed_area(z1_pts) > 0.0 else -1.0
    out2 = 1.0 if _poly_signed_area(z2_pts) > 0.0 else -1.0

    # --- Zona 1: terreno 3D con relieve ---
    z1_soil_faces = _build_poly_surface(
        bpy,
        col,
        "ZonaTech_Z1_Terreno_3D",
        z1_pts,
        step_m=3.0,
        z_func=lambda x, y: 0.09 + 0.07 * _pseudo_noise(x, y),
        z_skirt=-0.08,
        uv_scale=0.18,
        mat=mats["earth"],
        asphalt_bvh=asphalt_bvh,
    )

    # --- Zona 1: patios de concreto + losa tecnica elevada ---
    z1_yard_faces = _build_poly_surface(
        bpy,
        col,
        "ZonaTech_Z1_Patios_Concreto",
        z1_pts,
        step_m=2.5,
        z_func=lambda _x, _y: 0.12,
        z_skirt=0.04,
        uv_scale=0.22,
        mat=mats["conc"],
        asphalt_bvh=asphalt_bvh,
        clip_bbox=(46.0, 96.0, -139.0, -90.0),
    )

    bm_pad = bmesh.new()
    # Losa tecnica elevada rectangular con borde chaflanado (X=[92,102], Y=[-92,-84])
    _add_axis_box(bm_pad, 92.0, 102.0, -92.0, -84.0, 0.04, 0.18, 0)
    _add_axis_box(bm_pad, 92.22, 101.78, -91.78, -84.22, 0.18, 0.24, 0)
    # Plintos de concreto para 3 transformadores (patio este libre fuera de Subestacion)
    tx_coords = ((89.5, -126.0), (91.5, -121.0), (93.5, -116.0))
    for tx, ty in tx_coords:
        _add_axis_box(bm_pad, tx - 1.3, tx + 1.3, ty - 1.3, ty + 1.3, 0.05, 0.25, 0)
    # Base caseta electrica auxiliar (42, -96)
    _add_axis_box(bm_pad, 40.2, 43.8, -97.6, -94.4, 0.04, 0.18, 0)
    _finalize_bm(bpy, col, bm_pad, "ZonaTech_Z1_Losa_Elevada", [mats["conc"]])

    # --- Zona 1: equipos industriales y remates de azotea ---
    bm_eq = bmesh.new()
    # Material indices: 0=hvac, 1=galv, 2=dark
    # Parapeto y equipos sobre M4_Edif_Tech_Planta_Nervada (X=[50.2,72.8], Y=[-116.1,-94.9], Z_top=4.53)
    _add_axis_box(bm_eq, 50.15, 72.85, -116.15, -115.80, 4.53, 4.86, 0)
    _add_axis_box(bm_eq, 50.15, 72.85, -95.20, -94.85, 4.53, 4.86, 0)
    _add_axis_box(bm_eq, 50.15, 50.50, -116.15, -94.85, 4.53, 4.86, 0)
    _add_axis_box(bm_eq, 72.50, 72.85, -116.15, -94.85, 4.53, 4.86, 0)
    for ry in (-112.0, -108.5, -105.0, -101.5, -98.0):
        _add_axis_box(bm_eq, 50.6, 72.4, ry - 0.14, ry + 0.14, 4.53, 4.72, 1)
    for hx, hy in ((55.5, -102.0), (60.5, -102.0), (65.5, -102.0), (60.5, -109.5)):
        _add_axis_box(bm_eq, hx - 1.15, hx + 1.15, hy - 0.90, hy + 0.90, 4.53, 5.22, 0)
        _add_axis_box(bm_eq, hx - 0.85, hx + 0.85, hy - 0.60, hy + 0.60, 5.22, 5.28, 2)
    # Ducto metalico enlazando HVAC
    _add_axis_box(bm_eq, 54.0, 67.0, -103.5, -102.9, 4.65, 5.02, 1)

    # 3 transformadores industriales con radiadores y aisladores
    for tx, ty in tx_coords:
        _add_axis_box(bm_eq, tx - 0.95, tx + 0.95, ty - 0.78, ty + 0.78, 0.25, 1.98, 0)
        for fi in (-0.70, -0.35, 0.0, 0.35, 0.70):
            _add_axis_box(bm_eq, tx + fi - 0.04, tx + fi + 0.04, ty - 1.02, ty + 1.02, 0.45, 1.72, 2)
        for bx_o in (-0.50, 0.0, 0.50):
            _add_tube(bm_eq, (tx + bx_o, ty, 1.98), (tx + bx_o, ty, 2.45), 0.08, segs=8)
    # Bandeja de cables elevando desde transformadores hacia Subestacion
    _add_axis_box(bm_eq, 85.8, 93.8, -116.3, -115.7, 0.95, 1.10, 1)
    # Caseta electrica auxiliar (42, -96, 3.2 x 2.8 x 2.6 m)
    _add_axis_box(bm_eq, 40.4, 43.6, -97.4, -94.6, 0.18, 2.68, 0)
    _add_axis_box(bm_eq, 40.25, 43.75, -97.55, -94.45, 2.68, 2.82, 1)
    _add_axis_box(bm_eq, 40.35, 41.35, -97.44, -97.38, 0.18, 2.18, 2)
    _finalize_bm(bpy, col, bm_eq, "ZonaTech_Z1_Equipos_3D", [mats["hvac"], mats["galv"], mats["dark"]])

    # --- Zona 1: cerca perimetral con vano interno de 5 m en tramo SW (idx 12: (56.5,-129) -> (44,-112.5)) ---
    z1_segs: list[tuple[tuple[float, float], tuple[float, float]]] = []
    internal_gate = None
    n1 = len(z1_pts)
    for i in range(n1):
        pa = z1_pts[i]
        pb = z1_pts[(i + 1) % n1]
        if i == 12:
            # Abrir vano vehicular interno de 5.0 m centrado en el segmento SW
            dx, dy = pb[0] - pa[0], pb[1] - pa[1]
            length = math.hypot(dx, dy)
            if length > 6.5:
                t0 = 0.5 - 2.5 / length
                t1 = 0.5 + 2.5 / length
                ga = (pa[0] + dx * t0, pa[1] + dy * t0)
                gb = (pa[0] + dx * t1, pa[1] + dy * t1)
                z1_segs.append((pa, ga))
                z1_segs.append((gb, pb))
                internal_gate = (ga, gb)
                continue
        z1_segs.append((pa, pb))

    z1_fence = _build_fence_from_segments(
        bpy, col, "ZonaTech_Z1_Cerca", z1_segs, out1, mats, post_spacing=3.2, internal_gate=internal_gate
    )

    # --- Zona 2: patio concreto 3D + cerca perimetral ---
    z2_yard_faces = _build_poly_surface(
        bpy,
        col,
        "ZonaTech_Z2_Patio_Concreto",
        z2_pts,
        step_m=2.5,
        z_func=lambda _x, _y: 0.09,
        z_skirt=-0.08,
        uv_scale=0.22,
        mat=mats["conc"],
        asphalt_bvh=asphalt_bvh,
    )
    z2_segs = [(z2_pts[i], z2_pts[(i + 1) % len(z2_pts)]) for i in range(len(z2_pts))]
    z2_fence = _build_fence_from_segments(bpy, col, "ZonaTech_Z2_Cerca", z2_segs, out2, mats, post_spacing=3.2)

    # --- Porton vehicular de portico sobre CORR08 conectando Zona 2 (12.2,-90.5) <-> Zona 1 (23.2,-85.8) ---
    gw_pt = z2_pts[1]  # cerca oeste (conectado a Zona 2)
    ge_pt = z1_pts[0]  # cerca este (conectado a Zona 1)
    gdx, gdy = ge_pt[0] - gw_pt[0], ge_pt[1] - gw_pt[1]
    g_len = math.hypot(gdx, gdy)
    bm_gw = bmesh.new()
    bm_gy = bmesh.new()
    # Dos columnas firmemente fuera del asfalto
    _add_tube(bm_gw, (gw_pt[0], gw_pt[1], -0.10), (gw_pt[0], gw_pt[1], 4.20), 0.075, segs=12)
    _add_tube(bm_gw, (ge_pt[0], ge_pt[1], -0.10), (ge_pt[0], ge_pt[1], 4.20), 0.075, segs=12)
    # Viga reticulada superior cruzando por alto (Z=3.95..4.18)
    _add_tube(bm_gw, (gw_pt[0], gw_pt[1], 3.95), (ge_pt[0], ge_pt[1], 3.95), 0.055, segs=8)
    _add_tube(bm_gw, (gw_pt[0], gw_pt[1], 4.18), (ge_pt[0], ge_pt[1], 4.18), 0.036, segs=8)
    n_truss = max(6, int(round(g_len / 1.1)))
    for k in range(1, n_truss):
        t = k / n_truss
        sx, sy = gw_pt[0] + gdx * t, gw_pt[1] + gdy * t
        _add_tube(bm_gw, (sx, sy, 3.95), (sx, sy, 4.18), 0.020, segs=6)

    # Hoja corrediza vehicular cerrada (98.5% desde poste este hasta receptor oeste)
    la_x, la_y = ge_pt[0] - gdx * 0.985, ge_pt[1] - gdy * 0.985
    mid_gx, mid_gy = 0.5 * (la_x + ge_pt[0]), 0.5 * (la_y + ge_pt[1])
    for zb in (0.18, 1.25, 2.35):
        _add_tube(bm_gw, (la_x, la_y, zb), (ge_pt[0], ge_pt[1], zb), 0.038, segs=8)
    _add_tube(bm_gw, (la_x, la_y, 0.18), (la_x, la_y, 2.35), 0.042, segs=8)
    _add_tube(bm_gw, (mid_gx, mid_gy, 0.18), (mid_gx, mid_gy, 2.35), 0.040, segs=8)
    n_pk = max(24, int(round(g_len * 0.985 / 0.22)))
    for k in range(1, n_pk):
        t = k / n_pk
        px = la_x + (ge_pt[0] - la_x) * t
        py = la_y + (ge_pt[1] - la_y) * t
        _add_tube(bm_gw, (px, py, 0.18), (px, py, 2.35), 0.015, segs=5)
    # Receptor de cierre en poste oeste
    _add_box_seg(bm_gw, gw_pt[0], gw_pt[1], la_x, la_y, 0.055, 0.18, 2.35)
    # Franja/base amarilla de seguridad continua
    _add_box_seg(bm_gy, la_x, la_y, ge_pt[0], ge_pt[1], 0.075, 0.14, 0.34)
    _add_box_seg(bm_gy, gw_pt[0], gw_pt[1], gw_pt[0] + gdx * 0.08, gw_pt[1] + gdy * 0.08, 0.12, -0.04, 0.18)
    _add_box_seg(bm_gy, ge_pt[0] - gdx * 0.08, ge_pt[1] - gdy * 0.08, ge_pt[0], ge_pt[1], 0.12, -0.04, 0.18)

    _finalize_bm(bpy, col, bm_gw, "ZonaTech_Porton_Entrada_Estructura", [mats["gate_w"]])
    _finalize_bm(bpy, col, bm_gy, "ZonaTech_Porton_Entrada_Amarillo", [mats["yellow"]])

    # Validar 0 postes sobre asfalto
    all_posts = z1_fence["posts_xy"] + z2_fence["posts_xy"] + [gw_pt, ge_pt]
    post_hits = sum(1 for (px, py) in all_posts if _hits_bvh_xy(asphalt_bvh, px, py, radius=0.05))

    return {
        "collection": COL_NAME,
        "parent": PARENT_SEC_NAME,
        "asphalt_bvh_tris": asphalt_tris,
        "z1_soil_faces": z1_soil_faces,
        "z1_yard_faces": z1_yard_faces,
        "z2_yard_faces": z2_yard_faces,
        "z1_fence_m": z1_fence["length_m"],
        "z2_fence_m": z2_fence["length_m"],
        "gate_west_xy": [round(gw_pt[0], 2), round(gw_pt[1], 2)],
        "gate_east_xy": [round(ge_pt[0], 2), round(ge_pt[1], 2)],
        "gate_span_m": round(g_len, 2),
        "total_posts": len(all_posts),
        "post_asphalt_hits": post_hits,
    }


def sanear_entorno_p2_y_zona_tecnica(bpy: Any) -> dict[str, Any]:
    res_veg = _remove_anexo_tree_and_prune_veg(bpy)
    res_curb = _clean_corr08_orphan_curbs(bpy)
    res_tech = _build_tech_zones_and_gates(bpy)
    print(
        f"[p2_env_tech] tree_del={res_veg['removed_M4_Veg_shade_a_099']} "
        f"veg_pruned={res_veg['total_pruned']} curb_faces_del={res_curb['faces_removed']} "
        f"z1_m={res_tech['z1_fence_m']} z2_m={res_tech['z2_fence_m']} "
        f"gate_span={res_tech['gate_span_m']}m post_asphalt_hits={res_tech['post_asphalt_hits']}",
        flush=True,
    )
    return {
        "vegetation_cleanup": res_veg,
        "corr08_curb_cleanup": res_curb,
        "tech_zones_and_gates": res_tech,
    }
