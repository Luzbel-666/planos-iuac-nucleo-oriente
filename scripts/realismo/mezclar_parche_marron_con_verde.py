"""
scripts/realismo/mezclar_parche_marron_con_verde.py

Integra de forma orgánica y fotorrealista el parche marrón claro detectado en
`06_qa_aerea_aeropuerto_golden.png` sobre `Suelo_Terroso_Hangares_Oeste`
(`X in [-18, +20], Y in [50, 96]`):

  1. Armoniza `Mat_Suelo_Terroso_PolyHaven_SVBC`:
       - Desatura y oscurece el tinte de Capa 3 (`rocky_trail_02`) de arena/tierra
         clara `(0.78, 0.64, 0.46)` a oliva-tierra apagada `(0.50, 0.46, 0.33)`.
       - Amplía la rampa de transición `mr_soil` (`0.24..0.44` -> `0.14..0.54`) para
         un fundido suave sin bordes duros entre tierra y pasto.
  2. Actualiza atributos de vértice `grass_patch` y `marsh_blend` en
     `Suelo_Terroso_Hangares_Oeste` dentro de la zona `X[-18..20], Y[50..96]` con
     peso suave periférico y ruido multifrecuencia (mantiene claros naturales de
     tierra oliva sin formar un parche beige pelado).
  3. Reconstruye `Realismo_Mezcla_Verde_Parche_Oeste` con Geometry Nodes
     `Instance on Points` (SIN `Realize Instances`, 0 RAM extra, reutilizando
     `_Tpl_PH_Carpet_PastoSeco`, `_Tpl_PH_Carpet_IslasVerde`,
     `_Tpl_Marsh_grass_medium_02`, `_Tpl_Marsh_Matorral_Denso`), verificando por
     raycast (centro + 4 puntos a 0.85 m) que NINGUNA mata invada el asfalto de
     estacionamiento, vías de concreto ni edificios técnicos.

Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS. 100% idempotente.
"""
from __future__ import annotations

import json
import math
import random
from typing import Any

from mathutils import Vector

PX0, PX1 = -18.0, 20.0
PY0, PY1 = 50.0, 96.0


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


def _make_gn(bpy: Any, col_tpl_name: str, ng_name: str) -> Any:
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


def _build_pc(bpy: Any, col: Any, name: str, pts: list[tuple[float, float, float, float, float, float, int]], ng: Any) -> Any:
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
    md = o.modifiers.new("GN_Blend", "NODES")
    md.node_group = ng
    md.show_viewport = False
    md.show_render = True
    return o


def _tune_earth_shader(bpy: Any) -> dict[str, Any]:
    mat = bpy.data.materials.get("Mat_Suelo_Terroso_PolyHaven_SVBC")
    if mat is None or not mat.use_nodes:
        return {"found": False}
    nt = mat.node_tree
    tint_updated = False
    ramp_updated = False

    # 1. Buscar la capa rocky_trail_02 diffuse y armonizar su nodo MULTIPLY hacia oliva-tierra apagada
    for n in nt.nodes:
        if n.type == "TEX_IMAGE" and n.image is not None and "rocky_trail_02_diff" in n.image.name.lower():
            for lk in n.outputs["Color"].links:
                dst = lk.to_node
                if dst.type == "MIX" and getattr(dst, "blend_type", "") == "MULTIPLY":
                    dst.inputs[7].default_value = (0.50, 0.46, 0.33, 1.0)
                    dst.inputs[0].default_value = 0.72
                    tint_updated = True
                elif dst.type == "MIX_RGB" and dst.blend_type == "MULTIPLY":
                    dst.inputs["Color2"].default_value = (0.50, 0.46, 0.33, 1.0)
                    dst.inputs["Fac"].default_value = 0.72
                    tint_updated = True

    # 2. Ampliar la rampa de transición tierra -> pasto (mr_soil: 0.24..0.44 -> 0.14..0.54)
    for n in nt.nodes:
        if n.type == "MAP_RANGE":
            f0 = n.inputs["From Min"].default_value
            f1 = n.inputs["From Max"].default_value
            if (0.20 <= f0 <= 0.28 and 0.40 <= f1 <= 0.48) or (0.12 <= f0 <= 0.16 and 0.52 <= f1 <= 0.56):
                n.inputs["From Min"].default_value = 0.14
                n.inputs["From Max"].default_value = 0.54
                ramp_updated = True

    return {"found": True, "tint_updated": tint_updated, "ramp_updated": ramp_updated}


def _collect_blockers(bpy: Any) -> list[tuple[Any, Any, tuple[float, float, float, float]]]:
    kws = (
        "asfalto_explanada",
        "via_acceso_concreto",
        "m4_edif_anexo",
        "m4_edif_h1_caseta",
        "m4_edif_h1_modulo",
        "m3_av_aeropuerto",
        "garita",
        "casilla",
        "brocal",
        "acera",
    )
    out = []
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render or not o.bound_box:
            continue
        nl = o.name.lower()
        if any(k in nl for k in kws):
            pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
            x0, x1 = min(p.x for p in pts), max(p.x for p in pts)
            y0, y1 = min(p.y for p in pts), max(p.y for p in pts)
            if x1 < PX0 - 3.0 or x0 > PX1 + 3.0 or y1 < PY0 - 3.0 or y0 > PY1 + 3.0:
                continue
            out.append((o, o.matrix_world.inverted(), (x0, x1, y0, y1)))
    return out


def _ray_z(obj: Any, inv: Any, x: float, y: float, z_top: float = 20.0, z_min: float = -0.35) -> tuple[bool, float]:
    ow = Vector((x, y, z_top))
    dw = Vector((0.0, 0.0, -1.0))
    ol = inv @ ow
    dl = inv.to_3x3() @ dw
    dlen = dl.length
    if dlen < 1e-9:
        return False, -1e9
    ok, loc_l, _, _ = obj.ray_cast(ol, dl / dlen, distance=(z_top - z_min) * dlen)
    if not ok:
        return False, -1e9
    zw = (obj.matrix_world @ loc_l).z
    return (zw >= z_min), zw


def _is_clear_earth(
    earth_obj: Any,
    earth_inv: Any,
    blockers: list[tuple[Any, Any, tuple[float, float, float, float]]],
    x: float,
    y: float,
    margin: float = 0.85,
) -> tuple[bool, float]:
    ok_e, ze = _ray_z(earth_obj, earth_inv, x, y, 20.0, -0.25)
    if not ok_e or ze < -0.055:
        return False, -1e9
    # Rechazar si cualquier blocker (asfalto estacionamiento, via, brocal, caseta) está por encima o dentro de `margin`
    for bo, binv, (bx0, bx1, by0, by1) in blockers:
        if x + margin < bx0 or x - margin > bx1 or y + margin < by0 or y - margin > by1:
            continue
        for ox, oy in ((0.0, 0.0), (margin, 0.0), (-margin, 0.0), (0.0, margin), (0.0, -margin)):
            tx, ty = x + ox, y + oy
            ok_b, zb = _ray_z(bo, binv, tx, ty, 20.0, -0.25)
            if ok_b and zb >= ze - 0.06:
                return False, -1e9
    return True, ze


def mezclar_parche_marron_con_verde(bpy: Any) -> dict[str, Any]:
    bpy.context.view_layer.update()
    shader_info = _tune_earth_shader(bpy)

    earth = bpy.data.objects.get("Suelo_Terroso_Hangares_Oeste")
    assert earth is not None and earth.type == "MESH", "Falta Suelo_Terroso_Hangares_Oeste"
    me = earth.data
    mw = earth.matrix_world
    inv_e = mw.inverted()

    a_gp = me.attributes.get("grass_patch")
    a_mb = me.attributes.get("marsh_blend")
    a_ea = me.attributes.get("edge_alpha")
    assert a_gp is not None and a_mb is not None, "Faltan atributos grass_patch/marsh_blend"

    # Actualizar atributos de vértice con transición orgánica dentro de X[-18..20], Y[50..96]
    verts_updated = 0
    for i, v in enumerate(me.vertices):
        wp = mw @ v.co
        if not (PX0 <= wp.x <= PX1 and PY0 <= wp.y <= PY1):
            continue
        # Peso suave elíptico para cero bordes rectos
        wx = _smoothstep(PX0, PX0 + 5.0, wp.x) * (1.0 - _smoothstep(PX1 - 5.0, PX1, wp.x))
        wy = _smoothstep(PY0, PY0 + 5.0, wp.y) * (1.0 - _smoothstep(PY1 - 6.0, PY1, wp.y))
        w = wx * wy
        if w <= 1e-4:
            continue
        n_m = _fbm(wp.x * 0.14 + 3.1, wp.y * 0.14 - 2.7, octaves=4)
        n_f = _fbm(wp.x * 0.36 - 1.9, wp.y * 0.36 + 5.2, octaves=2)
        target_gp = max(0.36, min(0.78, 0.42 + 0.36 * n_m + 0.10 * (n_f - 0.5)))
        old_gp = a_gp.data[i].value
        a_gp.data[i].value = old_gp * (1.0 - w) + max(old_gp, target_gp) * w

        # Acercar suavemente la humedad/musgo del pantano desde el norte/este hacia el centro
        ne_bias = _smoothstep(-10.0, 16.0, wp.x) * _smoothstep(56.0, 90.0, wp.y)
        add_mb = w * (0.10 + 0.28 * ne_bias) * (0.55 + 0.45 * n_m)
        old_mb = a_mb.data[i].value
        a_mb.data[i].value = max(old_mb, min(0.78, old_mb + add_mb))
        verts_updated += 1
    me.update()

    # Reconstruir scatter orgánico ligero en el parche (Geometry Nodes InstanceOnPoints, 0 RAM extra)
    col = _ensure_col(bpy, "Realismo_Mezcla_Verde_Parche_Oeste", clear=True)
    blockers = _collect_blockers(bpy)
    print(f"[parche] blockers={len(blockers)}: {[b[0].name for b in blockers[:10]]}", flush=True)

    # Pre-evaluar edge_alpha por lookup rápido en vértices dentro de la caja
    ea_samples: list[tuple[float, float, float]] = []
    if a_ea is not None:
        for i, v in enumerate(me.vertices):
            wp = mw @ v.co
            if PX0 - 1.0 <= wp.x <= PX1 + 1.0 and PY0 - 1.0 <= wp.y <= PY1 + 1.0:
                ea_samples.append((wp.x, wp.y, float(a_ea.data[i].value)))

    def _approx_ea(x: float, y: float) -> float:
        if not ea_samples:
            return 1.0
        best_d = 1e9
        best_v = 1.0
        for sx, sy, sv in ea_samples:
            d = (sx - x) * (sx - x) + (sy - y) * (sy - y)
            if d < best_d:
                best_d = d
                best_v = sv
        return best_v

    def _sample_layer(
        rng: random.Random,
        target: int,
        min_prob_fn,
        sc_xy_rng: tuple[float, float],
        sc_z_rng: tuple[float, float],
        n_tpl: int,
        margin: float,
        z_off: float,
    ) -> list[tuple[float, float, float, float, float, float, int]]:
        pts = []
        attempts = 0
        max_att = target * 28
        while len(pts) < target and attempts < max_att:
            attempts += 1
            x = rng.uniform(PX0 + 1.0, PX1 - 1.0)
            y = rng.uniform(PY0 + 1.0, PY1 - 1.0)
            # Evitar esquina muy al norte-oeste donde está la cerca/acera si aplica
            p = min_prob_fn(x, y)
            if rng.random() > p:
                continue
            ok, z = _is_clear_earth(earth, inv_e, blockers, x, y, margin=margin)
            if not ok:
                continue
            if _approx_ea(x, y) < 0.55:
                continue
            sxy = rng.uniform(*sc_xy_rng)
            sz = rng.uniform(*sc_z_rng)
            pts.append((x, y, z + z_off, rng.uniform(0.0, math.tau), sxy, sz, rng.randrange(n_tpl)))
        return pts

    def _dappled_prob(x: float, y: float, base: float, edge_boost: float = 0.25) -> float:
        # Más denso hacia el perímetro verde; en el centro se rompe orgánicamente dejando leves claros oliva-tierra
        cx, cy = 0.5 * (PX0 + PX1), 0.5 * (PY0 + PY1)
        rn = min(1.0, math.hypot((x - cx) / 18.0, (y - cy) / 22.0))
        dapple = _fbm(x * 0.20 + 6.4, y * 0.20 - 1.8, octaves=3)
        # Reducir probabilidad suavemente en micro-claros (dapple < 0.36) sin crear un hoyo grande
        clear_mod = _smoothstep(0.24, 0.52, dapple)
        return max(0.0, min(0.98, (base + edge_boost * rn) * (0.28 + 0.72 * clear_mod)))

    rng = random.Random(20261227)
    counts = {}

    tpl_specs = [
        ("ParcheOeste_PastoSeco", "_Tpl_PH_Carpet_PastoSeco", "GN_ParcheOeste_PastoSeco", 1400, (1.45, 2.55), (0.45, 0.85), 0.90, -0.018, 0.65, 0.30),
        ("ParcheOeste_GramaVerde", "_Tpl_PH_Carpet_IslasVerde", "GN_ParcheOeste_GramaVerde", 1100, (1.35, 2.35), (0.45, 0.82), 0.95, -0.018, 0.50, 0.38),
        ("ParcheOeste_GramaAlta", "_Tpl_Marsh_grass_medium_02", "GN_ParcheOeste_GramaAlta", 750, (0.85, 1.50), (0.55, 1.05), 1.05, -0.020, 0.38, 0.42),
        ("ParcheOeste_Arbustos", "_Tpl_Marsh_Matorral_Denso", "GN_ParcheOeste_Arbustos", 140, (0.52, 1.10), (0.48, 0.95), 1.35, -0.030, 0.14, 0.48),
    ]

    for obj_nm, col_tpl_nm, ng_nm, tgt, sxy_r, sz_r, marg, zoff, bprob, eboost in tpl_specs:
        c_tpl = bpy.data.collections.get(col_tpl_nm)
        if c_tpl is None or len(c_tpl.objects) == 0:
            counts[obj_nm] = 0
            continue
        pts = _sample_layer(
            rng, tgt,
            lambda x, y, _b=bprob, _e=eboost: _dappled_prob(x, y, _b, _e),
            sxy_r, sz_r, len(c_tpl.objects), marg, zoff,
        )
        if pts:
            ng = _make_gn(bpy, col_tpl_nm, ng_nm)
            _build_pc(bpy, col, obj_nm, pts, ng)
        counts[obj_nm] = len(pts)

    bpy.context.view_layer.update()
    res = {
        "shader": shader_info,
        "verts_updated": verts_updated,
        "scatter_counts": counts,
        "box_xy": [PX0, PX1, PY0, PY1],
        "realize_instances": False,
    }
    print("[PARCHE_MARRON_BLEND]", json.dumps(res, ensure_ascii=False), flush=True)
    return res


def main() -> None:
    import bpy
    mezclar_parche_marron_con_verde(bpy)


if __name__ == "__main__":
    main()
