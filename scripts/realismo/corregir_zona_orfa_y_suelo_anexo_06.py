"""
scripts/realismo/corregir_zona_orfa_y_suelo_anexo_06.py

Corrige de forma 100% idempotente las 2 anotaciones satelitales sobre
`06_qa_aerea_aeropuerto_golden.png`:

  Zona A — `M3_Ctx_Galpon_Orfa_SO` atravesado en Av. Aeropuerto + maleza en vía:
    - Reubica y reescala en espacio mundo (coordenadas normalizadas su/sv para
      evitar el origen desplazado en (510.27, 249.44)) el galpón y sus 8 partes
      hermanas (_Banda_N/O, _Porton_1..3, _Pretil, _Techo, _Zocalo) + 4 props de
      techo (`INTB_RoofAC_Orfa_SO_01/02`, `INTB_RoofVent_Orfa_SO_01/02`) a su
      huella real en la mitad SE del recinto amurallado (221.0, 47.5), 58×19.5 m,
      25.0°, totalmente despejado de `M3_Av_Aeropuerto_Calzada_Norte` y del Hub.
    - Reubica `INTB_PowerBox_04` al exterior del muro SO del galpón y
      `INTB_Barrier_01..03` junto al acceso del estacionamiento del recinto.
    - Construye `Realismo_Compuesto_Orfa_SO` (patio asfaltado NW, muro perimetral
      bajo de concreto con portón abierto NW y rayado blanco de puestos).
    - Poda cualquier punto de `Veg_EsteTec_Carpet/Grama/Shrubs` que caiga sobre
      la calzada/hombrillos/brocales de Av. Aeropuerto o dentro del patio Orfa.

  Zona B — Isla ficticia, parche beige y borde oeste de `Realismo_Edif_Anexo_SVBC`:
    - Oculta `Isla_PrimerPlano_Der_Brocal`, `Isla_PrimerPlano_Der_Relleno` y
      `Cesped_3D_Borde_05..07`, y poda los puntos de `Realismo_Grama3D_Islas_Fachada`
      que quedaban flotando sobre la isla eliminada.
    - Reforma `Patio_Asfalto_Oeste_Subestacion` con borde diagonal real
      `x_curb(y) = 4.40 - 0.228*(y - 28.0)` desde Y=23.0 hasta Y=72.0 (Z=-0.0365).
    - Crea en `Realismo_Borde_Oeste_Anexo_SVBC`: brocal diagonal enlazado a
      `Acera_Norte_Acceso_Brocal`, acera peatonal oeste pegada a
      `SVBC_Anexo_Muro_Oeste`, y `Suelo_Franja_Oeste_Anexo_SVBC` continuo con
      `Mat_Suelo_Terroso_PolyHaven_SVBC` y atributos `grass_patch`/`marsh_blend`/
      `edge_alpha` fundidos al terreno/pantano norte (elimina el parche beige).
    - Asienta `SVBC_Anexo_Palma_Frente_1/2` sobre la franja verde (Z=+0.01),
      puebla vegetación 3D instanciada (0 RAM extra) y poda los puntos de
      `Vegetacion_*` / `ParcheOeste_*` que invadan el asfalto al oeste del brocal.

Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS. No modifica fachadas del
aeropuerto ni `Membrana_Azotea_Rojo_Terracota_PBR`.
"""
from __future__ import annotations

import math
import random
from typing import Any, Callable

from mathutils import Vector

# --- Parámetros Zona A (Orfa_SO) ---
ORFA_PARTS = (
    "M3_Ctx_Galpon_Orfa_SO",
    "M3_Ctx_Galpon_Orfa_SO_Banda_N",
    "M3_Ctx_Galpon_Orfa_SO_Banda_O",
    "M3_Ctx_Galpon_Orfa_SO_Porton_1",
    "M3_Ctx_Galpon_Orfa_SO_Porton_2",
    "M3_Ctx_Galpon_Orfa_SO_Porton_3",
    "M3_Ctx_Galpon_Orfa_SO_Pretil",
    "M3_Ctx_Galpon_Orfa_SO_Techo",
    "M3_Ctx_Galpon_Orfa_SO_Zocalo",
)
ORFA_ROOF_PROPS = (
    "INTB_RoofAC_Orfa_SO_01",
    "INTB_RoofAC_Orfa_SO_02",
    "INTB_RoofVent_Orfa_SO_01",
    "INTB_RoofVent_Orfa_SO_02",
)
ORFA_TGT_CENTER = (221.0, 47.5)
ORFA_TGT_LEN = 58.0
ORFA_TGT_DEPTH = 19.5
ORFA_TGT_ANGLE = math.radians(25.0)
ORFA_PATIO_POLY = [
    (175.0, 14.0),
    (255.0, 50.0),
    (245.5, 96.5),
    (205.0, 69.0),
    (197.0, 54.0),
    (171.5, 35.0),
]

# --- Parámetros Zona B (Oeste Anexo SVBC) ---
def _x_curb(y: float) -> float:
    return 4.40 - 0.228 * (y - 28.0)


def _x_wall(y: float) -> float:
    return 12.43 - 0.18373 * (y - 29.03)


def _smoothstep(e0: float, e1: float, x: float) -> float:
    if abs(e1 - e0) < 1e-9:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _hash2(ix: int, iy: int) -> float:
    n = math.sin(ix * 127.1 + iy * 311.7) * 43758.5453123
    return n - math.floor(n)


def _vnoise(x: float, y: float) -> float:
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2(ix, iy)
    b = _hash2(ix + 1, iy)
    c = _hash2(ix, iy + 1)
    d = _hash2(ix + 1, iy + 1)
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy


def _fbm(x: float, y: float, octaves: int = 4) -> float:
    val = 0.0
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for _ in range(octaves):
        val += amp * _vnoise(x * freq, y * freq)
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return val / max(1e-6, norm)


def _point_in_poly_2d(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / max(1e-12, (yj - yi)) + xi):
            inside = not inside
        j = i
    return inside


def _ensure_col(bpy: Any, name: str, clear: bool = True) -> Any:
    col = bpy.data.collections.get(name)
    if col is not None and clear:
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


def _ensure_gn_io(ng: Any, name: str, socket_type: str, in_out: str) -> None:
    if hasattr(ng, "interface"):
        for it in ng.interface.items_tree:
            if it.item_type == "SOCKET" and it.in_out == in_out and it.name == name:
                return
        ng.interface.new_socket(name=name, in_out=in_out, socket_type=socket_type)
    else:
        col = ng.inputs if in_out == "INPUT" else ng.outputs
        if name not in col:
            col.new(socket_type, name)


def _make_gn_instance_tree(bpy: Any, col_tpl_name: str, ng_name: str) -> Any:
    old = bpy.data.node_groups.get(ng_name)
    if old is not None:
        bpy.data.node_groups.remove(old)
    ng = bpy.data.node_groups.new(ng_name, "GeometryNodeTree")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "INPUT")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "OUTPUT")

    n_in = ng.nodes.new("NodeGroupInput")
    n_in.location = (-520, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (420, 0)

    n_ci = ng.nodes.new("GeometryNodeCollectionInfo")
    n_ci.location = (-320, -220)
    n_ci.inputs["Collection"].default_value = bpy.data.collections[col_tpl_name]
    n_ci.inputs["Separate Children"].default_value = True
    n_ci.inputs["Reset Children"].default_value = True

    n_rot = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_rot.data_type = "FLOAT_VECTOR"
    n_rot.inputs["Name"].default_value = "inst_rot"
    n_rot.location = (-320, 120)

    n_scl = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_scl.data_type = "FLOAT_VECTOR"
    n_scl.inputs["Name"].default_value = "inst_scale"
    n_scl.location = (-320, 260)

    n_idx = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_idx.data_type = "INT"
    n_idx.inputs["Name"].default_value = "inst_idx"
    n_idx.location = (-320, -20)

    n_iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_iop.location = (80, 0)
    n_iop.inputs["Pick Instance"].default_value = True
    ng.links.new(n_in.outputs["Geometry"], n_iop.inputs["Points"])
    ng.links.new(n_ci.outputs["Instances"], n_iop.inputs["Instance"])
    ng.links.new(n_idx.outputs["Attribute"], n_iop.inputs["Instance Index"])
    ng.links.new(n_rot.outputs["Attribute"], n_iop.inputs["Rotation"])
    ng.links.new(n_scl.outputs["Attribute"], n_iop.inputs["Scale"])
    ng.links.new(n_iop.outputs["Instances"], n_out.inputs["Geometry"])
    return ng


def _build_pc(
    bpy: Any,
    col: Any,
    name: str,
    pts: list[tuple[float, float, float, float, float, float, int]],
    ng: Any,
) -> Any:
    me = bpy.data.meshes.new(name + "_Mesh")
    me.from_pydata([(p[0], p[1], p[2]) for p in pts], [], [])
    a_rot = me.attributes.new("inst_rot", "FLOAT_VECTOR", "POINT")
    a_rot.data.foreach_set("vector", [v for p in pts for v in (0.0, 0.0, p[3])])
    a_scl = me.attributes.new("inst_scale", "FLOAT_VECTOR", "POINT")
    a_scl.data.foreach_set("vector", [v for p in pts for v in (p[4], p[4], p[5])])
    a_idx = me.attributes.new("inst_idx", "INT", "POINT")
    a_idx.data.foreach_set("value", [int(p[6]) for p in pts])
    me.update()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    md = o.modifiers.new("GN_AnexoOeste", "NODES")
    md.node_group = ng
    md.show_viewport = False
    md.show_render = True
    return o


def _filter_pointcloud_mesh(bpy: Any, obj: Any, keep_fn: Callable[[Vector], bool]) -> int:
    """Filtra vértices de una malla de puntos GN conservando TODOS sus atributos POINT."""
    if obj is None or obj.type != "MESH" or obj.data is None:
        return 0
    me = obj.data
    n = len(me.vertices)
    if n == 0 or len(me.polygons) > 0:
        return 0

    mw = obj.matrix_world
    keep_idx: list[int] = []
    for i, v in enumerate(me.vertices):
        if keep_fn(mw @ v.co):
            keep_idx.append(i)

    removed = n - len(keep_idx)
    if removed == 0:
        return 0

    # Extraer coordenadas locales y todos los atributos POINT (excepto position)
    coords = [tuple(me.vertices[i].co) for i in keep_idx]
    saved_attrs: list[tuple[str, str, str, list[Any]]] = []
    for attr in me.attributes:
        if attr.domain != "POINT" or attr.name.startswith(".") or attr.name == "position":
            continue
        dt = attr.data_type
        if dt in ("FLOAT", "INT", "INT8", "BOOLEAN"):
            vals = [attr.data[i].value for i in keep_idx]
            saved_attrs.append((attr.name, dt, "value", vals))
        elif dt == "FLOAT_VECTOR":
            flat: list[float] = []
            for i in keep_idx:
                vec = attr.data[i].vector
                flat.extend((float(vec[0]), float(vec[1]), float(vec[2])))
            saved_attrs.append((attr.name, dt, "vector", flat))
        elif dt == "FLOAT2":
            flat2: list[float] = []
            for i in keep_idx:
                vec = attr.data[i].vector
                flat2.extend((float(vec[0]), float(vec[1])))
            saved_attrs.append((attr.name, dt, "vector", flat2))
        elif dt in ("FLOAT_COLOR", "BYTE_COLOR"):
            flat4: list[float] = []
            for i in keep_idx:
                c = attr.data[i].color
                flat4.extend((float(c[0]), float(c[1]), float(c[2]), float(c[3])))
            saved_attrs.append((attr.name, dt, "color", flat4))

    mats = list(me.materials)
    me_name = me.name
    old_me = me
    new_me = bpy.data.meshes.new(me_name + "_tmp")
    new_me.from_pydata(coords, [], [])
    for m in mats:
        new_me.materials.append(m)
    for name, dt, prop, data_vals in saved_attrs:
        na = new_me.attributes.new(name, dt, "POINT")
        if data_vals:
            na.data.foreach_set(prop, data_vals)
    new_me.update()
    obj.data = new_me
    if old_me.users == 0:
        bpy.data.meshes.remove(old_me)
    new_me.name = me_name
    return removed


def _ray_hits_any(objs: list[tuple[Any, Any, tuple[float, float, float, float]]], x: float, y: float, z_top: float = 12.0, z_min: float = -0.50) -> tuple[bool, float]:
    ow = Vector((x, y, z_top))
    dw = Vector((0.0, 0.0, -1.0))
    dist = z_top - z_min
    best_z = -1e9
    hit_any = False
    for o, inv, (bx0, bx1, by0, by1) in objs:
        if x < bx0 or x > bx1 or y < by0 or y > by1:
            continue
        ol = inv @ ow
        dl = inv.to_3x3() @ dw
        dlen = dl.length
        if dlen < 1e-9:
            continue
        ok, loc_l, _, _ = o.ray_cast(ol, dl / dlen, distance=dist * dlen)
        if ok:
            zw = (o.matrix_world @ loc_l).z
            if zw >= z_min and zw > best_z:
                best_z = zw
                hit_any = True
    return hit_any, best_z


def _bbox_xy(obj: Any) -> tuple[float, float, float, float]:
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return min(p.x for p in pts), max(p.x for p in pts), min(p.y for p in pts), max(p.y for p in pts)


def _create_world_uv_prism(
    bpy: Any,
    bmesh: Any,
    col: Any,
    name: str,
    poly_xy: list[tuple[float, float]],
    z_bot: float,
    z_top: float,
    mat: Any,
    uv_scale: float = 0.25,
) -> Any:
    bm = bmesh.new()
    top_v = [bm.verts.new((x, y, z_top)) for x, y in poly_xy]
    bot_v = [bm.verts.new((x, y, z_bot)) for x, y in poly_xy]
    f_top = bm.faces.new(top_v)
    f_bot = bm.faces.new(list(reversed(bot_v)))
    n = len(poly_xy)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new([bot_v[i], bot_v[j], top_v[j], top_v[i]])
    bmesh.ops.triangulate(bm, faces=[f_top, f_bot], quad_method="BEAUTY", ngon_method="EAR_CLIP")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        nrm = f.normal
        for lp in f.loops:
            co = lp.vert.co
            if abs(nrm.z) >= 0.5:
                lp[uv_layer].uv = (co.x * uv_scale, co.y * uv_scale)
            else:
                lp[uv_layer].uv = ((co.x + co.y) * uv_scale, co.z * uv_scale)
    bm.normal_update()
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    if mat is not None:
        o.data.materials.append(mat)
    col.objects.link(o)
    return o


def _create_curb_strip(
    bpy: Any,
    bmesh: Any,
    col: Any,
    name: str,
    pts_xyz_top: list[tuple[float, float, float]],
    half_w: float,
    z_bot: float,
    mat: Any,
    uv_scale: float = 0.5,
) -> Any:
    bm = bmesh.new()
    rings = []
    m = len(pts_xyz_top)
    for i, (x, y, zt) in enumerate(pts_xyz_top):
        if i == 0:
            tx, ty = pts_xyz_top[1][0] - x, pts_xyz_top[1][1] - y
        elif i == m - 1:
            tx, ty = x - pts_xyz_top[i - 1][0], y - pts_xyz_top[i - 1][1]
        else:
            tx = pts_xyz_top[i + 1][0] - pts_xyz_top[i - 1][0]
            ty = pts_xyz_top[i + 1][1] - pts_xyz_top[i - 1][1]
        tl = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / tl * half_w, tx / tl * half_w
        rings.append((
            bm.verts.new((x - nx, y - ny, z_bot)),
            bm.verts.new((x + nx, y + ny, z_bot)),
            bm.verts.new((x + nx, y + ny, zt)),
            bm.verts.new((x - nx, y - ny, zt)),
        ))
    for i in range(m - 1):
        a0, a1, a2, a3 = rings[i]
        b0, b1, b2, b3 = rings[i + 1]
        bm.faces.new([a3, a2, b2, b3])  # top
        bm.faces.new([a0, b0, b1, a1])  # bot
        bm.faces.new([a1, b1, b2, a2])  # right
        bm.faces.new([b0, a0, a3, b3])  # left
    # caps
    a0, a1, a2, a3 = rings[0]
    bm.faces.new([a0, a1, a2, a3])
    b0, b1, b2, b3 = rings[-1]
    bm.faces.new([b3, b2, b1, b0])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for lp in f.loops:
            co = lp.vert.co
            lp[uv_layer].uv = ((co.x + co.y) * uv_scale, co.z * uv_scale)
    bm.normal_update()
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    if mat is not None:
        o.data.materials.append(mat)
    col.objects.link(o)
    return o


# ==============================================================================
# ZONA A: M3_Ctx_Galpon_Orfa_SO + Recinto real + Poda de maleza en Av. Aeropuerto
# ==============================================================================
def _measure_orfa_frame(obj: Any) -> tuple[Vector, Vector, Vector, float, float, float]:
    """Calcula (center_xy, u_len, v_depth, L, D, angle_rad) desde los 4 extremos del cuerpo."""
    mw = obj.matrix_world
    xy = sorted(set((round((mw @ v.co).x, 3), round((mw @ v.co).y, 3)) for v in obj.data.vertices))
    assert len(xy) >= 4, f"M3_Ctx_Galpon_Orfa_SO sin 4 esquinas: {xy}"
    pts = [Vector((p[0], p[1], 0.0)) for p in xy]
    c = sum(pts, Vector((0.0, 0.0, 0.0))) / len(pts)
    # Buscar las dos direcciones ortogonales más largas usando pares de esquinas
    best_u = None
    best_len = -1.0
    # Agrupar las 4 esquinas extremas por covarianza XY (PCA 2D simple)
    sxx = sum((p.x - c.x) ** 2 for p in pts)
    syy = sum((p.y - c.y) ** 2 for p in pts)
    sxy = sum((p.x - c.x) * (p.y - c.y) for p in pts)
    ang = 0.5 * math.atan2(2.0 * sxy, sxx - syy)
    u = Vector((math.cos(ang), math.sin(ang), 0.0))
    if u.x < 0.0:
        u = -u
        ang = math.atan2(u.y, u.x)
    v = Vector((-u.y, u.x, 0.0))
    us = [(p - c).dot(u) for p in pts]
    vs = [(p - c).dot(v) for p in pts]
    u_min, u_max = min(us), max(us)
    v_min, v_max = min(vs), max(vs)
    L = u_max - u_min
    D = v_max - v_min
    c_box = c + u * (0.5 * (u_min + u_max)) + v * (0.5 * (v_min + v_max))
    _ = best_u, best_len
    return c_box, u, v, L, D, ang


def _fix_zone_a_orfa_and_road(bpy: Any, bmesh: Any) -> dict[str, Any]:
    main_g = bpy.data.objects.get("M3_Ctx_Galpon_Orfa_SO")
    assert main_g is not None and main_g.type == "MESH", "Falta M3_Ctx_Galpon_Orfa_SO"

    c0, u0, v0, L0, D0, ang0 = _measure_orfa_frame(main_g)
    ct = Vector((ORFA_TGT_CENTER[0], ORFA_TGT_CENTER[1], 0.0))
    ut = Vector((math.cos(ORFA_TGT_ANGLE), math.sin(ORFA_TGT_ANGLE), 0.0))
    vt = Vector((-ut.y, ut.x, 0.0))

    shift_m = (ct - c0).length
    already_aligned = (
        shift_m < 0.05
        and abs(L0 - ORFA_TGT_LEN) < 0.05
        and abs(D0 - ORFA_TGT_DEPTH) < 0.05
        and abs(ang0 - ORFA_TGT_ANGLE) < 1e-3
    )

    parts_moved = 0
    props_moved = 0
    if not already_aligned:
        d_ang = ORFA_TGT_ANGLE - ang0

        def map_xy(px: float, py: float) -> tuple[float, float]:
            d = Vector((px - c0.x, py - c0.y, 0.0))
            su = d.dot(u0) / max(1e-6, L0)
            sv = d.dot(v0) / max(1e-6, D0)
            nw = ct + ut * (su * ORFA_TGT_LEN) + vt * (sv * ORFA_TGT_DEPTH)
            return nw.x, nw.y

        for pname in ORFA_PARTS:
            o = bpy.data.objects.get(pname)
            if o is None or o.type != "MESH" or o.data is None:
                continue
            mw = o.matrix_world
            mwi = mw.inverted()
            for vert in o.data.vertices:
                pw = mw @ vert.co
                nx, ny = map_xy(pw.x, pw.y)
                vert.co = mwi @ Vector((nx, ny, pw.z))
            o.data.update()
            parts_moved += 1

        for rname in ORFA_ROOF_PROPS:
            ro = bpy.data.objects.get(rname)
            if ro is None:
                continue
            nx, ny = map_xy(ro.location.x, ro.location.y)
            ro.location.x = nx
            ro.location.y = ny
            ro.rotation_euler.z += d_ang
            props_moved += 1

    # Reubicar PowerBox_04 y Barrier_01..03 (valores fijos -> idempotente)
    pbox = bpy.data.objects.get("INTB_PowerBox_04")
    if pbox is not None:
        pbox.location = Vector((195.5, 34.5, -0.09))
        pbox.rotation_euler.z = ORFA_TGT_ANGLE

    barrier_pos = [
        ("INTB_Barrier_01", (201.0, 62.5, -0.04)),
        ("INTB_Barrier_02", (202.7, 63.3, -0.04)),
        ("INTB_Barrier_03", (204.4, 64.1, -0.04)),
    ]
    for bname, bxyz in barrier_pos:
        bo = bpy.data.objects.get(bname)
        if bo is not None:
            bo.location = Vector(bxyz)
            bo.rotation_euler.z = ORFA_TGT_ANGLE

    bpy.context.view_layer.update()
    c_after, u_after, v_after, L_after, D_after, ang_after = _measure_orfa_frame(main_g)
    corners_after = []
    for su in (-0.5, 0.5):
        for sv in (-0.5, 0.5):
            pt = c_after + u_after * (su * L_after) + v_after * (sv * D_after)
            corners_after.append((round(pt.x, 2), round(pt.y, 2)))

    # Verificar colisión del galpón y del patio con mallas viales
    road_names = (
        "M3_Av_Aeropuerto_Calzada_Norte",
        "M3_Av_Aeropuerto_Ramal_Terminal_NW",
        "M3_Av_Interseccion_TermNW_Hub",
        "M3_Av_Hombrillo_Calzada_Norte",
        "M3_Av_Hombrillo_Ramal_Terminal_NW",
        "M3_Av_Norte_Brocal_D_01",
        "M3_Av_Norte_Brocal_D_02",
        "M3_Av_Norte_Brocal_I_02",
        "M3_Av_Norte_Brocal_I_03",
        "M3_Av_RNW_Brocal_D_01",
        "M3_Av_RNW_Brocal_I_01",
    )
    road_objs = []
    for rn in road_names:
        ro = bpy.data.objects.get(rn)
        if ro is not None and ro.type == "MESH" and not ro.hide_render:
            road_objs.append((ro, ro.matrix_world.inverted(), _bbox_xy(ro)))

    orfa_road_hits = 0
    for su in (-0.5, -0.25, 0.0, 0.25, 0.5):
        for sv in (-0.5, 0.0, 0.5):
            pt = c_after + u_after * (su * L_after) + v_after * (sv * D_after)
            hit, _ = _ray_hits_any(road_objs, pt.x, pt.y)
            if hit:
                orfa_road_hits += 1

    # Construir recinto real `Realismo_Compuesto_Orfa_SO`
    col_orfa = _ensure_col(bpy, "Realismo_Compuesto_Orfa_SO", clear=True)
    mat_asf = bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR") or bpy.data.materials.get("M3_Asfalto_Vial_PBR")
    mat_wall = bpy.data.materials.get("Mat_INTB_Galpon_Muro_Concreto_2K") or bpy.data.materials.get("M3_Concreto_Claro")
    mat_paint = bpy.data.materials.get("M3_Pintura_Blanca") or bpy.data.materials.get("Pintura_Blanca_Vial")

    _create_world_uv_prism(
        bpy, bmesh, col_orfa, "Orfa_SO_Patio_Asfalto",
        ORFA_PATIO_POLY, z_bot=-0.16, z_top=-0.04, mat=mat_asf, uv_scale=0.25,
    )

    # Muro perimetral bajo (deja abierto el frente NW de acceso: (197.0, 54.0) -> (205.0, 69.0))
    wall_chains = [
        [(197.0, 54.0, 2.02), (171.5, 35.0, 2.02), (175.0, 14.0, 2.02), (255.0, 50.0, 2.02), (245.5, 96.5, 2.02), (205.0, 69.0, 2.02)],
    ]
    for idx, ch in enumerate(wall_chains):
        _create_curb_strip(
            bpy, bmesh, col_orfa, f"Orfa_SO_Muro_Perimetral_{idx:02d}",
            ch, half_w=0.14, z_bot=-0.12, mat=mat_wall, uv_scale=0.35,
        )

    # Rayado blanco de puestos perpendiculares frente a la fachada NW del galpón
    bm_st = bmesh.new()
    v_start = ORFA_TGT_DEPTH * 0.5 + 1.0
    v_end = ORFA_TGT_DEPTH * 0.5 + 6.0
    half_lw = 0.065
    stalls_u = [-16.0 + 2.6 * k for k in range(12)]  # 11 puestos de 2.6 m
    for u_pos in stalls_u:
        p0 = ct + ut * u_pos + vt * v_start
        p1 = ct + ut * u_pos + vt * v_end
        f = bm_st.faces.new([
            bm_st.verts.new((p0.x - ut.x * half_lw, p0.y - ut.y * half_lw, -0.027)),
            bm_st.verts.new((p0.x + ut.x * half_lw, p0.y + ut.y * half_lw, -0.027)),
            bm_st.verts.new((p1.x + ut.x * half_lw, p1.y + ut.y * half_lw, -0.027)),
            bm_st.verts.new((p1.x - ut.x * half_lw, p1.y - ut.y * half_lw, -0.027)),
        ])
        f.normal_update()
        if f.normal.z < 0.0:
            f.normal_flip()
    bm_st.normal_update()
    me_st = bpy.data.meshes.new("Orfa_SO_Rayado_Estac_Mesh")
    bm_st.to_mesh(me_st)
    bm_st.free()
    o_st = bpy.data.objects.new("Orfa_SO_Rayado_Estac", me_st)
    if mat_paint is not None:
        o_st.data.materials.append(mat_paint)
    col_orfa.objects.link(o_st)

    # Verificar cuántos vértices del patio tocan vía (solo logging QA)
    patio_road_hits = 0
    for px, py in ORFA_PATIO_POLY:
        hit, _ = _ray_hits_any(road_objs, px, py)
        if hit:
            patio_road_hits += 1

    # Podar maleza sobre Av. Aeropuerto y dentro del patio Orfa_SO
    road_veg_removed: dict[str, int] = {}
    offsets = ((0.0, 0.0), (1.4, 0.0), (-1.4, 0.0), (0.0, 1.4), (0.0, -1.4))

    def _keep_road_clear(p: Vector) -> bool:
        if 128.0 <= p.x <= 258.0 and 15.0 <= p.y <= 115.0:
            if _point_in_poly_2d(p.x, p.y, ORFA_PATIO_POLY):
                return False
            for ox, oy in offsets:
                hit, _ = _ray_hits_any(road_objs, p.x + ox, p.y + oy, z_top=8.0, z_min=-0.35)
                if hit:
                    return False
        return True

    for vname in ("Veg_EsteTec_Carpet", "Veg_EsteTec_Grama", "Veg_EsteTec_Shrubs"):
        vo = bpy.data.objects.get(vname)
        if vo is not None:
            road_veg_removed[vname] = _filter_pointcloud_mesh(bpy, vo, _keep_road_clear)

    return {
        "already_aligned": already_aligned,
        "orfa_center_shift_m": round(shift_m, 4),
        "orfa_parts_moved": parts_moved,
        "orfa_props_moved": props_moved,
        "orfa_corners_after": corners_after,
        "orfa_angle_deg": round(math.degrees(ang_after), 2),
        "orfa_road_hits": orfa_road_hits,
        "patio_road_hits": patio_road_hits,
        "road_veg_removed": road_veg_removed,
    }


# ==============================================================================
# ZONA B: Eliminar isla ficticia, borde diagonal real, franja verde orgánica
# ==============================================================================
def _build_anexo_west_strip(bpy: Any, bmesh: Any, col: Any, y_join: float) -> tuple[Any, int]:
    """Construye Suelo_Franja_Oeste_Anexo_SVBC con Mat_Suelo_Terroso_PolyHaven_SVBC."""
    earth_src = bpy.data.objects.get("Suelo_Terroso_Hangares_Oeste")
    earth_inv = earth_src.matrix_world.inverted() if (earth_src is not None and earth_src.type == "MESH") else None
    earth_box = _bbox_xy(earth_src) if earth_src is not None else (0.0, 0.0, 0.0, 0.0)

    def sample_earth_z(x: float, y: float) -> float:
        if earth_src is None or earth_inv is None:
            return -0.025
        hit, zw = _ray_hits_any([(earth_src, earth_inv, earth_box)], x, y, z_top=6.0, z_min=-0.40)
        return zw if hit else -0.025

    palms = [(8.07, 38.39), (9.02, 33.18)]

    y0, y1 = 26.55, 69.50
    ny = int(math.ceil((y1 - y0) / 0.60))
    nx = 15  # paso ~0.50–0.65 m trasversal

    bm = bmesh.new()
    grid_verts = []
    meta = []  # (x, y, gp, mb, ea)
    for iy in range(ny + 1):
        ty = iy / ny
        y = y0 + (y1 - y0) * ty
        # Borde izquierdo sigue el brocal diagonal (y la curva SO abajo)
        if y < 28.0:
            t_sw = (y - 26.55) / (28.0 - 26.55)
            xl = 5.45 + (4.45 - 5.45) * t_sw
        else:
            xl = _x_curb(y) + 0.08
        # Borde derecho: pegado al borde oeste de la acera hasta Y=57.9, luego se abre a X=14.5
        if y <= 57.9:
            xr = _x_wall(y) - 1.38
        else:
            xr = _x_wall(57.9) - 1.38 + (10.50 - (_x_wall(57.9) - 1.38)) * _smoothstep(57.9, 59.5, y)
            if y > 63.0:
                # Estrechar suavemente al norte donde Suelo_Terroso_Hangares_Oeste ya cubre bien
                xr = xr + ((_x_curb(y) + 3.20) - xr) * _smoothstep(63.0, 69.5, y)
        if xr < xl + 0.4:
            xr = xl + 0.4

        row = []
        for ix in range(nx + 1):
            tx = ix / nx
            x = xl + (xr - xl) * tx
            # Altura orgánica que cubre 100% asfalto/ortofoto en Y=26.6..46.5 y baja suave al terreno norte
            z_base = 0.046 + 0.018 * (_fbm(x * 0.28 + 1.3, y * 0.28 - 0.7, 3) - 0.5)
            t_north = _smoothstep(46.2, 57.2, y)
            z_earth = sample_earth_z(x, y) - 0.004
            # Mantener borde derecho bajo la acera sin escalón
            z = z_base * (1.0 - t_north) + z_earth * t_north
            # Evitar que Suelo_Terroso_Hangares_Oeste se hunda debajo de la franja en el primer metro tras el brocal
            if 46.0 <= y <= 69.5 and x <= _x_curb(y) + 1.6:
                z = max(z, -0.022 + 0.008 * _fbm(x * 0.35, y * 0.35, 2))
            # Curvar levemente contra el brocal en el primer metro
            if y < 28.2:
                z = min(z, 0.055)
            # Atenuar borde norte extremo (Y=66..69.5) bajo el suelo existente
            t_fade = _smoothstep(66.0, 69.5, y)
            z -= 0.012 * t_fade

            n_m = _fbm(x * 0.18 + 4.1, y * 0.18 - 1.9, 4)
            n_f = _fbm(x * 0.45 - 2.3, y * 0.45 + 3.1, 2)
            gp = 0.68 + 0.24 * n_m + 0.08 * (n_f - 0.5)
            # Leve tierra natural alrededor de los troncos de palma
            for px, py in palms:
                d_p = math.hypot(x - px, y - py)
                if d_p < 1.35:
                    gp -= 0.42 * (1.0 - _smoothstep(0.25, 1.35, d_p))
            gp = max(0.22, min(0.95, gp))

            mb = 0.15 + 0.33 * _smoothstep(43.5, 58.0, y) * (0.65 + 0.35 * n_m)
            mb = max(0.08, min(0.58, mb))

            ea = 1.0
            if y > 62.5:
                ea *= (1.0 - _smoothstep(62.5, 69.5, y))
            if y > 57.9 and x > 8.2:
                ea *= (1.0 - _smoothstep(8.2, 10.5, x))
            if ix == 0 and y <= 67.0:
                ea = 1.0

            v = bm.verts.new((x, y, z))
            row.append(v)
            meta.append((x, y, gp, mb, ea))
        grid_verts.append(row)

    for iy in range(ny):
        for ix in range(nx):
            v00 = grid_verts[iy][ix]
            v10 = grid_verts[iy][ix + 1]
            v11 = grid_verts[iy + 1][ix + 1]
            v01 = grid_verts[iy + 1][ix]
            bm.faces.new([v00, v10, v11, v01])

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for lp in f.loops:
            lp[uv_layer].uv = (lp.vert.co.x * 0.25, lp.vert.co.y * 0.25)
    bm.normal_update()

    me = bpy.data.meshes.new("Suelo_Franja_Oeste_Anexo_SVBC_Mesh")
    bm.to_mesh(me)
    bm.free()

    a_gp = me.attributes.new("grass_patch", "FLOAT", "POINT")
    a_gp.data.foreach_set("value", [m[2] for m in meta])
    a_mb = me.attributes.new("marsh_blend", "FLOAT", "POINT")
    a_mb.data.foreach_set("value", [m[3] for m in meta])
    a_ea = me.attributes.new("edge_alpha", "FLOAT", "POINT")
    a_ea.data.foreach_set("value", [m[4] for m in meta])
    me.update()

    o = bpy.data.objects.new("Suelo_Franja_Oeste_Anexo_SVBC", me)
    mat_earth = bpy.data.materials.get("Mat_Suelo_Terroso_PolyHaven_SVBC") or bpy.data.materials.get("Ext_Cesped_PBR")
    if mat_earth is not None:
        o.data.materials.append(mat_earth)
    col.objects.link(o)
    _ = y_join
    return o, len(meta)


def _fix_zone_b_anexo_west(bpy: Any, bmesh: Any) -> dict[str, Any]:
    # B1 — Ocultar isla ficticia y bordes de césped asociados
    hide_names = (
        "Isla_PrimerPlano_Der_Brocal",
        "Isla_PrimerPlano_Der_Relleno",
        "Cesped_3D_Borde_05",
        "Cesped_3D_Borde_06",
        "Cesped_3D_Borde_07",
    )
    isla_hidden = 0
    for hn in hide_names:
        ho = bpy.data.objects.get(hn)
        if ho is not None:
            ho.hide_viewport = True
            ho.hide_render = True
            isla_hidden += 1

    grama3d = bpy.data.objects.get("Realismo_Grama3D_Islas_Fachada")
    isla_grama3d_removed = _filter_pointcloud_mesh(
        bpy,
        grama3d,
        lambda p: not (-5.0 <= p.x <= 3.5 and 26.5 <= p.y <= 44.0),
    )

    # Medir dinámicamente el borde sur de `Acera_Norte_Acceso_Brocal` cerca de X=11.5
    y_join = 26.35
    ac_brocal = bpy.data.objects.get("Acera_Norte_Acceso_Brocal")
    if ac_brocal is not None and ac_brocal.type == "MESH":
        mw = ac_brocal.matrix_world
        ys_near = [(mw @ v.co).y for v in ac_brocal.data.vertices if 11.3 <= (mw @ v.co).x <= 12.2]
        if ys_near:
            y_join = min(ys_near) + 0.14

    # B2 — Reformar `Patio_Asfalto_Oeste_Subestacion` con borde diagonal real Y=[23.0..72.0]
    patio = bpy.data.objects.get("Patio_Asfalto_Oeste_Subestacion")
    mat_asf = bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR")
    if patio is None:
        col_v = _ensure_col(bpy, "Realismo_Vialidad_Acceso_Terminal", clear=False)
        me_tmp = bpy.data.meshes.new("Patio_Asfalto_Oeste_Subestacion_Mesh")
        patio = bpy.data.objects.new("Patio_Asfalto_Oeste_Subestacion", me_tmp)
        if mat_asf is not None:
            patio.data.materials.append(mat_asf)
        col_v.objects.link(patio)

    # Polígono limpio del asfalto desde Y=23.0 hasta Y=72.0 (Z_top=-0.0350, nivelado con Explanada)
    ys_patio = [23.0, 26.8, 27.4, 29.0, 35.0, 42.0, 50.0, 58.0, 65.0, 72.0]
    left_pts = [(max(-14.2, _x_curb(y) - 10.5), y) for y in ys_patio]
    right_pts = []
    for y in reversed(ys_patio):
        if y < 26.9:
            right_pts.append((12.0, y))
        else:
            right_pts.append((_x_curb(y) + 0.15, y))
    patio_poly = left_pts + right_pts

    bm_p = bmesh.new()
    top_v = [bm_p.verts.new((x, y, -0.0350)) for x, y in patio_poly]
    bot_v = [bm_p.verts.new((x, y, -0.14)) for x, y in patio_poly]
    f_top = bm_p.faces.new(top_v)
    f_bot = bm_p.faces.new(list(reversed(bot_v)))
    np_v = len(patio_poly)
    for i in range(np_v):
        j = (i + 1) % np_v
        bm_p.faces.new([bot_v[i], bot_v[j], top_v[j], top_v[i]])
    bmesh.ops.triangulate(bm_p, faces=[f_top, f_bot], quad_method="BEAUTY", ngon_method="EAR_CLIP")
    bmesh.ops.recalc_face_normals(bm_p, faces=bm_p.faces)
    if bm_p.calc_volume() < 0.0:
        bmesh.ops.reverse_faces(bm_p, faces=bm_p.faces)
    uv_l = bm_p.loops.layers.uv.new("UVMap")
    for f in bm_p.faces:
        for lp in f.loops:
            lp[uv_l].uv = (lp.vert.co.x * 0.25, lp.vert.co.y * 0.25)
    bm_p.normal_update()
    patio_mats = list(patio.data.materials)
    patio.data.clear_geometry()
    bm_p.to_mesh(patio.data)
    bm_p.free()
    patio.matrix_world.identity()
    if not patio_mats and mat_asf is not None:
        patio.data.materials.append(mat_asf)
    patio.data.update()

    # B3 — Colección `Realismo_Borde_Oeste_Anexo_SVBC`: brocal diagonal + acera oeste + franja verde
    col_b = _ensure_col(bpy, "Realismo_Borde_Oeste_Anexo_SVBC", clear=True)
    mat_conc = bpy.data.materials.get("Ext_Acera_Concreto_Losas") or bpy.data.materials.get("M3_Concreto_Claro")

    # Brocal diagonal con curva SO enlazando Acera_Norte_Acceso_Brocal -> x_curb(y) hasta Y=70.0
    curb_pts: list[tuple[float, float, float]] = [
        (11.55, y_join, 0.11),
        (8.50, y_join + 0.10, 0.11),
        (5.50, 26.55, 0.11),
        (4.45, 27.05, 0.11),
        (4.15, 27.85, 0.11),
        (4.18, 28.95, 0.11),
    ]
    for y_step in range(30, 71, 2):
        y = float(y_step)
        zt = 0.11 - 0.09 * _smoothstep(64.0, 70.0, y)
        curb_pts.append((_x_curb(y), y, zt))
    _create_curb_strip(bpy, bmesh, col_b, "Brocal_Oeste_Anexo_SVBC", curb_pts, half_w=0.14, z_bot=-0.08, mat=mat_conc, uv_scale=0.5)

    # Acera peatonal oeste pegada a `SVBC_Anexo_Muro_Oeste` (+17 mm sobre SVBC_Anexo_Plataforma_Base +0.068)
    acera_poly = [
        (_x_wall(26.8) - 1.50, 26.8),
        (_x_wall(26.8) + 0.15, 26.8),
        (_x_wall(57.9) + 0.15, 57.9),
        (_x_wall(57.9) - 1.50, 57.9),
    ]
    _create_world_uv_prism(bpy, bmesh, col_b, "Acera_Oeste_Anexo_SVBC", acera_poly, z_bot=-0.04, z_top=0.085, mat=mat_conc, uv_scale=0.35)

    # B3b — Hundir vértices de `Suelo_Terroso_Hangares_Oeste` dentro del corredor asfaltado
    #       al oeste del brocal diagonal (elimina la cuña dentada sobre el asfalto en 06c_qa).
    earth_obj = bpy.data.objects.get("Suelo_Terroso_Hangares_Oeste")
    earth_verts_lowered = 0
    if earth_obj is not None and earth_obj.type == "MESH" and earth_obj.data is not None:
        eme = earth_obj.data
        emw = earth_obj.matrix_world
        emwi = emw.inverted()
        a_ea_e = eme.attributes.get("edge_alpha")
        for idx, v in enumerate(eme.vertices):
            wp = emw @ v.co
            if 45.0 <= wp.y <= 73.0 and (_x_curb(wp.y) - 11.2 <= wp.x <= _x_curb(wp.y) + 0.06):
                if wp.z > -0.135:
                    v.co = emwi @ Vector((wp.x, wp.y, -0.14))
                    earth_verts_lowered += 1
                if a_ea_e is not None and a_ea_e.data[idx].value > 0.0:
                    a_ea_e.data[idx].value = 0.0
        if earth_verts_lowered > 0:
            eme.update()

    # B4 — Suelo verde/tierra continuo (elimina el parche beige rectangular)
    strip_obj, strip_verts = _build_anexo_west_strip(bpy, bmesh, col_b, y_join)

    # Asentar las 2 palmas reales sobre la franja verde
    for pname in ("SVBC_Anexo_Palma_Frente_1", "SVBC_Anexo_Palma_Frente_2"):
        po = bpy.data.objects.get(pname)
        if po is not None:
            po.location.z = 0.01

    bpy.context.view_layer.update()

    # B5 — Vegetación 3D instanciada en la franja verde (0 RAM extra) + poda oeste del brocal
    strip_inv = strip_obj.matrix_world.inverted()
    strip_box = _bbox_xy(strip_obj)

    def _sample_strip_z(x: float, y: float) -> tuple[bool, float]:
        return _ray_hits_any([(strip_obj, strip_inv, strip_box)], x, y, z_top=4.0, z_min=-0.30)

    rng = random.Random(20261225)
    tpl_specs = [
        ("Veg_AnexoOeste_GramaVerde", "_Tpl_PH_Carpet_IslasVerde", 520, (0.55, 0.95), (0.45, 0.90), 0.12),
        ("Veg_AnexoOeste_PastoSeco", "_Tpl_PH_Carpet_PastoSeco", 380, (0.50, 0.92), (0.40, 0.85), 0.12),
        ("Veg_AnexoOeste_Arbustos", "_Tpl_Marsh_grass_medium_02", 160, (0.75, 1.35), (0.70, 1.30), 0.25),
    ]
    # Fallback si alguna colección plantilla no existe
    if "_Tpl_Marsh_Matorral_Denso" in bpy.data.collections and "_Tpl_Marsh_grass_medium_02" not in bpy.data.collections:
        tpl_specs[2] = ("Veg_AnexoOeste_Arbustos", "_Tpl_Marsh_Matorral_Denso", 110, (0.65, 1.15), (0.65, 1.15), 0.25)

    palms_xy = [(8.07, 38.39), (9.02, 33.18)]
    veg_counts: dict[str, int] = {}
    for pc_name, tpl_col_name, target_n, s_xy_rng, s_z_rng, palm_clr in tpl_specs:
        tpl_col = bpy.data.collections.get(tpl_col_name)
        if tpl_col is None or len(tpl_col.objects) == 0:
            veg_counts[pc_name] = 0
            continue
        n_tpl = len(tpl_col.objects)
        pts = []
        tries = 0
        while len(pts) < target_n and tries < target_n * 18:
            tries += 1
            y = rng.uniform(27.3, 57.5)
            xl = _x_curb(y) + 0.45
            xr = _x_wall(y) - 1.80
            if xr <= xl + 0.1:
                continue
            x = rng.uniform(xl, xr)
            # Evitar brocal SO cerca de la curva
            if y < 28.8 and x < 4.55:
                continue
            # Mantener claro sutil pegado al tronco de las palmas
            if any(math.hypot(x - px, y - py) < (0.45 + palm_clr) for px, py in palms_xy):
                continue
            # Distribución más orgánica por fBM
            if _fbm(x * 0.25 + 2.0, y * 0.25 - 1.1, 3) < 0.22 and rng.random() < 0.65:
                continue
            ok, zs = _sample_strip_z(x, y)
            if not ok:
                continue
            s_xy = rng.uniform(*s_xy_rng)
            s_z = rng.uniform(*s_z_rng)
            pts.append((x, y, zs - 0.015, rng.uniform(0.0, math.tau), s_xy, s_z, rng.randrange(n_tpl)))
        if pts:
            ng = _make_gn_instance_tree(bpy, tpl_col_name, "GN_" + pc_name)
            _build_pc(bpy, col_b, pc_name, pts, ng)
        veg_counts[pc_name] = len(pts)

    # Podar puntos de vegetación norte que invadan el asfalto al oeste del nuevo brocal
    prune_names = (
        "Vegetacion_GramaVerde_3D_Oeste",
        "Vegetacion_PastoSeco_3D_Oeste",
        "Vegetacion_Transicion_Grama_Tierra",
        "Vegetacion_Transicion_Maleza_Tierra",
        "ParcheOeste_GramaVerde",
        "ParcheOeste_PastoSeco",
        "ParcheOeste_GramaAlta",
        "ParcheOeste_Arbustos",
    )
    west_asphalt_veg_pruned: dict[str, int] = {}

    def _keep_east_of_curb(p: Vector) -> bool:
        if 44.0 <= p.y <= 72.0 and (_x_curb(p.y) - 10.6 <= p.x < _x_curb(p.y) + 0.35):
            return False
        return True

    for pn in prune_names:
        po = bpy.data.objects.get(pn)
        if po is not None:
            west_asphalt_veg_pruned[pn] = _filter_pointcloud_mesh(bpy, po, _keep_east_of_curb)

    return {
        "isla_hidden": isla_hidden,
        "isla_grama3d_removed": isla_grama3d_removed,
        "y_join_acera": round(y_join, 3),
        "earth_verts_lowered": earth_verts_lowered,
        "anexo_strip_verts": strip_verts,
        "anexo_veg_counts": veg_counts,
        "west_asphalt_veg_pruned": west_asphalt_veg_pruned,
    }


def corregir_zona_orfa_y_suelo_anexo_06(bpy: Any) -> dict[str, Any]:
    import bmesh

    bpy.context.view_layer.update()
    res_a = _fix_zone_a_orfa_and_road(bpy, bmesh)
    res_b = _fix_zone_b_anexo_west(bpy, bmesh)
    bpy.context.view_layer.update()
    print(f"[zona_orfa_anexo_06] A={res_a}", flush=True)
    print(f"[zona_orfa_anexo_06] B={res_b}", flush=True)
    return {"zone_a": res_a, "zone_b": res_b}
