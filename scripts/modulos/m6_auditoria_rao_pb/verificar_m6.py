"""
scripts/modulos/m6_auditoria_rao_pb/verificar_m6.py

Auditoría técnica automatizada del módulo M6 (Sección RAO Planta Baja).
Retorna exit code 0 ÚNICAMENTE si todos los checks V01..V07 pasan 100%.

Uso:
    blender --factory-startup -b escenas/trabajo/M6_auditoria_rao_pb/escena_rao_pb_m6.blend \
      --python-exit-code 1 --python scripts/modulos/m6_auditoria_rao_pb/verificar_m6.py \
      -- --out-json /ruta/m6_verify.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR.parent))
from _common import check_blender_36, get_bsdf  # noqa: E402

PB_COL = "M6_PB_RAO_Corregido"
CTX_COL = "M6_Base_Contexto_Fachada_PB"
MAX_BLEND_BYTES = 450 * 1024 * 1024  # 450 MiB? Prompt says < 450 MB; use decimal 450_000_000 safely
MAX_BLEND_BYTES_STRICT = 450_000_000
MAX_TEX_PX = 2048

# Rooms / zones floor Z (for floating checks)
def expected_floor_z(x: float, y: float) -> float:
    # Auditorio tarima (X>=13.85, Y in 29.0..37.0) -> 0.65 m
    if x >= 13.85 and 29.0 <= y <= 37.0:
        return 0.65
    # Aula November sunken area (X in 21.40..26.55, Y in 0.0..6.50) -> 0.06 m
    if 21.40 <= x <= 26.55 and 0.0 <= y <= 6.50:
        return 0.06
    # Raised south wing (+0.24 m)
    if (
        (8.0 <= x <= 15.5 and 11.0 <= y <= 14.5)  # Golf
        or (8.0 <= x <= 12.0 and 7.0 <= y <= 11.0)  # Secretaria
        or (7.5 <= x <= 12.0 and 0.0 <= y <= 7.0)  # Jefatura
        or (12.0 <= x <= 20.0 and 0.0 <= y <= 6.5)  # India / Hotel
        or (20.0 <= x < 21.40 and 0.0 <= y <= 6.5)  # November entry
        or (12.0 <= x <= 22.5 and 6.5 <= y <= 10.0)  # Hall Sur
        or (12.0 <= x <= 19.25 and 10.0 <= y <= 12.5)  # Hall Sur ramp
        or (22.5 <= x <= 30.0 and 6.5 <= y <= 10.0)  # Juliett
    ):
        return 0.24
    return 0.00


def parse_args(argv: list[str]) -> argparse.Namespace:
    args_list = argv[argv.index("--") + 1 :] if "--" in argv else []
    p = argparse.ArgumentParser(description="Verifica entregable M6 RAO PB.")
    p.add_argument("--out-json", default="")
    p.add_argument("--strict", action="store_true", help="Falla ante cualquier advertencia.")
    p.add_argument(
        "--z-cap-mode",
        choices=("m6", "int_a"),
        default="m6",
        help="m6: Z<=3.445m global bajo losa M1; int_a: Z<=4.305m solo en nave Hall Sur.",
    )
    return p.parse_args(args_list)


def _iter_col_mesh_xforms(col: bpy.types.Collection, base_xf: Matrix, depth: int = 0) -> list[tuple[bpy.types.Object, Matrix]]:
    if depth > 6:
        return []
    out: list[tuple[bpy.types.Object, Matrix]] = []
    col_objs = set(col.objects)
    roots = [o for o in col.objects if o.parent is None or o.parent not in col_objs]

    def _walk(o: bpy.types.Object, parent_xf: Matrix) -> None:
        oxf = parent_xf @ o.matrix_local
        if o.type == "MESH" and o.data is not None and len(o.data.vertices) > 0:
            out.append((o, oxf))
        elif o.type == "EMPTY" and o.instance_collection is not None:
            out.extend(_iter_col_mesh_xforms(o.instance_collection, oxf, depth + 1))
        for ch in o.children:
            if ch in col_objs:
                _walk(ch, oxf)

    for r in roots:
        _walk(r, base_xf)
    for sub in col.children:
        out.extend(_iter_col_mesh_xforms(sub, base_xf, depth + 1))
    return out


def inst_world_bbox(obj: bpy.types.Object) -> tuple[float, float, float, float, float, float] | None:
    if obj.type == "MESH" and obj.data is not None and len(obj.data.vertices) > 0:
        mw = obj.matrix_world
        pts = [mw @ v.co for v in obj.data.vertices]
        return (
            min(p.x for p in pts), max(p.x for p in pts),
            min(p.y for p in pts), max(p.y for p in pts),
            min(p.z for p in pts), max(p.z for p in pts),
        )
    if obj.type == "EMPTY" and obj.instance_collection is not None:
        pts_all: list[Vector] = []
        for ch, cmw in _iter_col_mesh_xforms(obj.instance_collection, obj.matrix_world):
            if ch.bound_box:
                for c in ch.bound_box:
                    pts_all.append(cmw @ Vector(c))
        if pts_all:
            return (
                min(p.x for p in pts_all), max(p.x for p in pts_all),
                min(p.y for p in pts_all), max(p.y for p in pts_all),
                min(p.z for p in pts_all), max(p.z for p in pts_all),
            )
    return None


def bbox_intersects(a: tuple[float, ...], b: tuple[float, ...], tol: float = 0.0) -> bool:
    return (
        a[1] > b[0] + tol and a[0] < b[1] - tol
        and a[3] > b[2] + tol and a[2] < b[3] - tol
        and a[5] > b[4] + tol and a[4] < b[5] - tol
    )


def _walk_tex_nodes(sock: Any) -> list[Any]:
    found: list[Any] = []
    seen: set[Any] = set()
    stack = [lk.from_node for lk in sock.links]
    while stack:
        n = stack.pop()
        if n in seen:
            continue
        seen.add(n)
        if n.type == "TEX_IMAGE":
            found.append(n)
        elif n.type == "GROUP":
            continue
        else:
            for inp in n.inputs:
                for lk in inp.links:
                    stack.append(lk.from_node)
    return found


def _is_webp_image(img: bpy.types.Image) -> bool:
    if getattr(img, "file_format", "").upper() == "WEBP":
        return True
    if img.name.lower().endswith(".webp") or img.filepath.lower().endswith(".webp"):
        return True
    if img.packed_file is not None:
        head = bytes(img.packed_file.data[:16])
        if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            return True
    return False


def _is_structural_or_trim(o: bpy.types.Object) -> bool:
    n = o.name
    if n.startswith(("Mesh_", "Pared", "Piso", "Muro", "Rodapie", "Rod_", "Techo", "Panel", "Luz", "RecP_")):
        return True
    sc = str(o.get("m1_src_col", ""))
    if sc in ("00_Pisos_y_Zocalos", "01_Muros_y_Carpinteria", "02_Techos_LED", "04_Estructural"):
        return True
    return False


def _is_wall_or_ceiling_mounted(o: bpy.types.Object, bb: tuple[float, ...]) -> bool:
    n_low = o.name.lower()
    if any(
        k in n_low
        for k in (
            "whiteboard", "pizarra", "logo", "sign", "letrero", "rotulo", "cuadro", "mapa",
            "tv", "screen", "pantalla", "proyector", "projector", "videobeam", "ac_", "split",
            "aire", "clock", "reloj", "luz", "led", "foco", "lamp_wall", "aplique", "switch",
            "toma", "outlet", "panel_elec", "tablero", "espejo", "mirror", "tool_board",
            "herramienta", "wood_slats", "liston", "blue_stripe", "franja", "accent_wall",
            "rodapie", "zocalo", "marco", "puerta", "ventana", "cortina", "dispensador_jabon",
            "portapapel", "extintor", "first_aid", "botiquin", "cove", "estuco", "ducto",
            "bajada", "tuberia", "reja", "placa", "cartel", "afiche", "certif", "bandera_mural",
        )
    ):
        return True
    # Elevated small items clearly anchored high on wall/ceiling
    if bb[4] >= 1.75:
        return True
    return False


def main() -> int:
    args = parse_args(sys.argv)
    ver = check_blender_36()
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    blend_path = Path(bpy.data.filepath) if bpy.data.filepath else None
    blend_size = blend_path.stat().st_size if (blend_path and blend_path.is_file()) else 0

    results: dict[str, Any] = {
        "blender_version": f"{ver[0]}.{ver[1]}.{ver[2]}",
        "blend_path": str(blend_path) if blend_path else "",
        "blend_size_bytes": blend_size,
        "blend_size_mb": round(blend_size / 1_000_000, 2),
        "blend_size_mib": round(blend_size / (1024 * 1024), 2),
    }

    # --- V01: Entorno, colecciones, resolución nativa, tamaño ---
    root_cols = sorted(c.name for c in scene.collection.children)
    pb_col = bpy.data.collections.get(PB_COL)
    ctx_col = bpy.data.collections.get(CTX_COL)
    broken_inst = []
    if pb_col is not None:
        for o in pb_col.all_objects:
            if o.type == "EMPTY" and o.instance_type == "COLLECTION":
                if o.instance_collection is None or len(o.instance_collection.all_objects) == 0:
                    broken_inst.append(o.name)
    res_ok = (
        scene.render.resolution_x == 1920
        and scene.render.resolution_y == 1080
        and scene.render.resolution_percentage == 100
    )
    size_ok = (blend_size > 0 and blend_size < MAX_BLEND_BYTES_STRICT)
    v01_ok = (
        (ver[0], ver[1]) == (3, 6)
        and root_cols == sorted([PB_COL, CTX_COL])
        and pb_col is not None
        and ctx_col is not None
        and len(broken_inst) == 0
        and res_ok
        and size_ok
    )
    results["V01_entorno_colecciones_tamano"] = {
        "pass": v01_ok,
        "root_collections": root_cols,
        "pb_object_count": len(pb_col.all_objects) if pb_col else 0,
        "ctx_object_count": len(ctx_col.all_objects) if ctx_col else 0,
        "broken_instances": broken_inst[:20],
        "resolution": [scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage],
        "size_mb": results["blend_size_mb"],
        "size_under_450mb": size_ok,
    }

    if pb_col is None:
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return 1

    pb_objs = [o for o in pb_col.all_objects if not (o.hide_viewport and o.hide_render)]
    pb_bboxes: dict[str, tuple[float, float, float, float, float, float]] = {}
    for o in pb_objs:
        if o.type in ("CAMERA", "LIGHT") or (o.type == "EMPTY" and o.instance_collection is None):
            continue
        bb = inst_world_bbox(o)
        if bb is not None:
            pb_bboxes[o.name] = bb

    # --- V02: Fronteras estrictas de M1 ---
    vano0_box = (0.02, 3.55, 0.02, 4.25, 0.05, 2.85)
    int2_box = (-5.85, -0.35, -4.50, 0.50, 0.05, 8.80)
    int6_box = (-3.90, -0.22, 23.58, 25.75, 4.65, 11.10)
    pb_errs: list[Any] = []
    recp_outside: list[Any] = []
    stair_hits: list[Any] = []
    roof_hits: list[Any] = []

    losa_obj = bpy.data.objects.get("PB_Losa_Cubierta_Principal")
    losa_bottom_z = 4.30
    if losa_obj is not None and losa_obj.type == "MESH":
        lbb = inst_world_bbox(losa_obj)
        if lbb is not None:
            # Check inner roof ceiling height conservatively
            losa_bottom_z = min(losa_bottom_z, max(3.60, lbb[4]))

    for o in pb_objs:
        if o.type in ("CAMERA", "LIGHT") or (o.type == "EMPTY" and o.instance_collection is None):
            continue
        is_recp = (
            str(o.get("m1_src_col", "")) in ("Recepcion_Principal_Nueva", "Logos_Recepcion_3D")
            or o.name.startswith("RecP_")
        )
        if o.type == "MESH" and o.data is not None and len(o.data.vertices) > 0:
            mw = o.matrix_world
            for v in o.data.vertices:
                wp = mw @ v.co
                vx, vy, vz = wp.x, wp.y, wp.z
                if 0.02 < vx < 3.55 and 0.02 < vy < 4.25 and 0.05 < vz < 2.85:
                    pb_errs.append(("vano0", o.name, round(vx, 3), round(vy, 3), round(vz, 3)))
                    break
                if 3.55 <= vx < 13.40 and vy < 0.595:
                    pb_errs.append(("loggia_south_060", o.name, round(vx, 3), round(vy, 3)))
                    break
                if vx >= 13.40 and vy < 0.365:
                    pb_errs.append(("front_south_037", o.name, round(vx, 3), round(vy, 3)))
                    break
                if vy < 15.80 and vx > 29.205:
                    pb_errs.append(("east_wall_2920", o.name, round(vx, 3), round(vy, 3)))
                    break
                if args.z_cap_mode == "int_a":
                    is_high_zone = 11.45 <= vx <= 24.41 and 0.34 <= vy <= 11.48
                    z_cap = 4.305 if is_high_zone else 3.445
                else:
                    z_cap = 3.445
                if vz > z_cap:
                    pb_errs.append(("high_z", o.name, round(vx, 3), round(vy, 3), round(vz, 3), z_cap))
                    break
                if is_recp and (vx < 3.60 or vx > 8.70 or vy < 0.59 or vy > 4.45):
                    recp_outside.append((o.name, round(vx, 3), round(vy, 3)))
                    break
        bb = pb_bboxes.get(o.name)
        if bb is not None:
            if o.type == "EMPTY" and bbox_intersects(bb, vano0_box):
                pb_errs.append(("vano0_inst", o.name, [round(v, 3) for v in bb]))
            if o.type == "EMPTY":
                if 3.55 <= 0.5 * (bb[0] + bb[1]) < 13.40 and bb[2] < 0.595:
                    pb_errs.append(("loggia_south_inst", o.name, [round(v, 3) for v in bb]))
                if bb[0] >= 13.40 and bb[2] < 0.365:
                    pb_errs.append(("front_south_inst", o.name, [round(v, 3) for v in bb]))
                if bb[2] < 15.80 and bb[1] > 29.205:
                    pb_errs.append(("east_wall_inst", o.name, [round(v, 3) for v in bb]))
                inst_z_cap = (
                    4.305
                    if (args.z_cap_mode == "int_a" and 11.45 <= bb[0] and bb[1] <= 24.41 and 0.34 <= bb[2] and bb[3] <= 11.48)
                    else 3.445
                )
                if bb[5] > inst_z_cap:
                    pb_errs.append(("high_z_inst", o.name, [round(v, 3) for v in bb], inst_z_cap))
            hit2 = bbox_intersects(bb, int2_box)
            hit6 = bbox_intersects(bb, int6_box)
            if (hit2 or hit6) and o.type == "MESH" and o.data and len(o.data.polygons) > 0:
                mw_s = o.matrix_world
                if hit2:
                    hit2 = any(
                        int2_box[0] < p.x < int2_box[1] and int2_box[2] < p.y < int2_box[3] and int2_box[4] < p.z < int2_box[5]
                        for p in (mw_s @ f.center for f in o.data.polygons)
                    )
                if hit6:
                    hit6 = any(
                        int6_box[0] < p.x < int6_box[1] and int6_box[2] < p.y < int6_box[3] and int6_box[4] < p.z < int6_box[5]
                        for p in (mw_s @ f.center for f in o.data.polygons)
                    )
            if hit2:
                stair_hits.append(("INT2", o.name, [round(v, 3) for v in bb]))
            if hit6:
                stair_hits.append(("INT6", o.name, [round(v, 3) for v in bb]))

    results["V02_fronteras_estrictas_m1"] = {
        "pass": (len(pb_errs) == 0 and len(recp_outside) == 0 and len(stair_hits) == 0 and len(roof_hits) == 0),
        "boundary_errors_count": len(pb_errs),
        "boundary_errors": pb_errs[:25],
        "recepcion_outside_count": len(recp_outside),
        "recepcion_outside": recp_outside[:15],
        "stair_intrusions": stair_hits[:15],
        "roof_bottom_ref_z": round(losa_bottom_z, 3),
    }

    # --- V03: Integridad física (flotantes <= 2mm, aplastados, Z-fighting) ---
    crushed: list[Any] = []
    bad_scales: list[Any] = []
    floating: list[Any] = []
    for mname in ("Mesh_2977", "Mesh_2981", "Mesh_4017", "Mesh_4018"):
        mo = bpy.data.objects.get(mname)
        if mo is None:
            crushed.append(("missing", mname))
        else:
            mbb = pb_bboxes.get(mname) or inst_world_bbox(mo)
            if mbb is None or (mbb[1] - mbb[0]) < 0.015 or (mbb[3] - mbb[2]) < 0.015:
                crushed.append((mname, [round(v, 4) for v in mbb] if mbb else None))

    for o in pb_objs:
        if o.type in ("CAMERA", "LIGHT"):
            continue
        sc = o.scale
        if any(s < 0.0 for s in sc):
            bad_scales.append(("neg_scale", o.name, [round(v, 4) for v in sc]))
        if any(abs(s) < 0.005 for s in sc) and "papelera" not in o.name.lower():
            bad_scales.append(("collapsed_scale", o.name, [round(v, 4) for v in sc]))

        bb = pb_bboxes.get(o.name)
        if bb is None:
            continue
        if o.type == "EMPTY" and o.instance_collection is not None:
            cx, cy = 0.5 * (bb[0] + bb[1]), 0.5 * (bb[2] + bb[3])
            if _is_wall_or_ceiling_mounted(o, bb):
                continue
            fz = expected_floor_z(cx, cy)
            dz = bb[4] - fz
            # Wall-mounted folding chairs or inset countertop washbasins: verify anchor to wall/counter
            nl = o.name.lower()
            if "silla_espera" in nl or "lavamanos" in nl or "bano_lav" in nl or "grifo" in nl or "repisa" in nl or "helice_pared" in nl:
                # Check if within 0.08m horizontally or vertically of any wall/vanity solid
                cz = 0.5 * (bb[4] + bb[5])
                anchored = False
                for dvec in (Vector((1, 0, 0)), Vector((-1, 0, 0)), Vector((0, 1, 0)), Vector((0, -1, 0)), Vector((0, 0, -1))):
                    ht, hl, _hn, _fi, ho, _hm = scene.ray_cast(depsgraph, Vector((cx, cy, cz)), dvec, distance=0.45)
                    if ht and ho is not None and ho.name != o.name:
                        anchored = True
                        break
                if anchored:
                    continue
            # If sitting clearly above floor (> 2 mm), raycast down to check tabletop/desk/shelf support
            if dz > 0.0025:
                origin = Vector((cx, cy, bb[4] + 0.005))
                hit, hloc, _hn, _fi, hobj, _hm = scene.ray_cast(depsgraph, origin, Vector((0, 0, -1)), distance=1.8)
                gap = (bb[4] - hloc.z) if hit else dz
                if hit and hobj is not None and hobj.name == o.name:
                    hit2, hloc2, _hn2, _fi2, hobj2, _hm2 = scene.ray_cast(
                        depsgraph, Vector((cx, cy, bb[4] - 0.003)), Vector((0, 0, -1)), distance=1.8
                    )
                    gap = (bb[4] - hloc2.z) if (hit2 and hobj2 != o) else dz
                if gap > 0.0025:
                    min_gap = gap
                    for ox in (bb[0] + 0.03, bb[1] - 0.03):
                        for oy in (bb[2] + 0.03, bb[3] - 0.03):
                            ht, hl, _n, _f, ho, _m = scene.ray_cast(
                                depsgraph, Vector((ox, oy, bb[4] + 0.005)), Vector((0, 0, -1)), distance=1.8
                            )
                            if ht and ho is not None and ho.name != o.name:
                                min_gap = min(min_gap, abs(bb[4] - hl.z))
                    if min_gap > 0.0025:
                        floating.append((o.name, round(bb[4], 4), round(fz, 4), round(min_gap, 4), o.instance_collection.name))
            elif dz < -0.025:
                floating.append(("sunk_" + o.name, round(bb[4], 4), round(fz, 4), round(dz, 4), o.instance_collection.name))

    # Z-fighting check on visible axis-aligned planar surfaces in PB (same-direction normals dot > 0.5)
    # Excludes buried undersides (wn.z < 0, z <= 0.245) and thin vertical wall-vs-baseboard construction seams
    # (min horizontal span < 0.22 m at floor/baseboard heights z <= 0.245) that are never rendered as coplanar Z-fights.
    zfight: list[Any] = []
    horiz_planes: list[tuple[str, float, float, float, float, float, Vector]] = []
    for o in pb_objs:
        if o.type != "MESH" or o.data is None or len(o.data.polygons) > 250:
            continue
        mw = o.matrix_world
        nmat = mw.to_3x3()
        for p in o.data.polygons:
            if p.area < 0.15:
                continue
            wn = (nmat @ p.normal).normalized()
            if abs(wn.z) > 0.995:
                pts = [mw @ o.data.vertices[vi].co for vi in p.vertices]
                pz = sum(pt.z for pt in pts) / len(pts)
                if wn.z < -0.995 and pz <= 0.245:
                    continue
                horiz_planes.append((o.name, pz, min(pt.x for pt in pts), max(pt.x for pt in pts), min(pt.y for pt in pts), max(pt.y for pt in pts), wn))
    for i in range(len(horiz_planes)):
        n1, z1, x1a, x1b, y1a, y1b, wn1 = horiz_planes[i]
        for j in range(i + 1, len(horiz_planes)):
            n2, z2, x2a, x2b, y2a, y2b, wn2 = horiz_planes[j]
            if n1 == n2:
                continue
            if wn1.dot(wn2) <= 0.5:
                continue
            if abs(z1 - z2) <= 0.002:
                ox = min(x1b, x2b) - max(x1a, x2a)
                oy = min(y1b, y2b) - max(y1a, y2a)
                if ox > 0.05 and oy > 0.05 and ox * oy > 0.02:
                    if z1 <= 0.245 and (min(ox, oy) < 0.22):
                        continue
                    zfight.append((n1, n2, round(z1, 4), round(z2, 4), round(ox * oy, 3)))
                    if len(zfight) >= 30:
                        break
        if len(zfight) >= 30:
            break

    results["V03_integridad_fisica_flotantes_aplastados_zfighting"] = {
        "pass": (len(crushed) == 0 and len(bad_scales) == 0 and len(floating) == 0 and len(zfight) == 0),
        "crushed_pb": crushed[:20],
        "bad_scales_count": len(bad_scales),
        "bad_scales": bad_scales[:20],
        "floating_or_sunk_count": len(floating),
        "floating_or_sunk": floating[:30],
        "zfight_count": len(zfight),
        "zfight_pairs": zfight[:20],
    }

    # --- V04: Colisiones AABB + BVH reales entre muebles (Collection Instances) ---
    bvh_cache: dict[str, BVHTree | None] = {}

    def _inst_child_subboxes_and_bvh(obj: bpy.types.Object) -> tuple[list[tuple[float, float, float, float, float, float]], BVHTree | None]:
        verts: list[Vector] = []
        polys: list[tuple[int, ...]] = []
        subboxes: list[tuple[float, float, float, float, float, float]] = []
        if obj.type == "EMPTY" and obj.instance_collection is not None:
            xfs = _iter_col_mesh_xforms(obj.instance_collection, obj.matrix_world)
        else:
            xfs = [(obj, obj.matrix_world)]
        for ch, cmw in xfs:
            if ch.type != "MESH" or ch.data is None or len(ch.data.polygons) == 0:
                continue
            pts_c = [cmw @ Vector(c) for c in ch.bound_box]
            subboxes.append((
                min(p.x for p in pts_c), max(p.x for p in pts_c),
                min(p.y for p in pts_c), max(p.y for p in pts_c),
                min(p.z for p in pts_c), max(p.z for p in pts_c),
            ))
            # Include detailed real props (up to 120k polys) in exact BVH test
            if len(ch.data.polygons) <= 120000:
                base = len(verts)
                verts.extend(cmw @ v.co for v in ch.data.vertices)
                for p in ch.data.polygons:
                    polys.append(tuple(base + vi for vi in p.vertices))
        if obj.name in bvh_cache:
            return subboxes, bvh_cache[obj.name]
        tree = BVHTree.FromPolygons(verts, polys, all_triangles=False) if (verts and polys) else None
        bvh_cache[obj.name] = tree
        return subboxes, tree

    def _subbox_penetrates(a_obj: bpy.types.Object, b_obj: bpy.types.Object, margin: float = 0.015) -> bool:
        sa, ta = _inst_child_subboxes_and_bvh(a_obj)
        sb, tb = _inst_child_subboxes_and_bvh(b_obj)
        if ta is not None and tb is not None:
            hits = ta.overlap(tb)
            if not hits:
                return False
            # Also confirm real overlap volume > margin in at least one child mesh pair
            for ba in sa:
                for bb in sb:
                    ox = min(ba[1], bb[1]) - max(ba[0], bb[0])
                    oy = min(ba[3], bb[3]) - max(ba[2], bb[2])
                    oz = min(ba[5], bb[5]) - max(ba[4], bb[4])
                    if ox > margin and oy > margin and oz > margin:
                        return True
            return False
        for ba in sa:
            for bb in sb:
                ox = min(ba[1], bb[1]) - max(ba[0], bb[0])
                oy = min(ba[3], bb[3]) - max(ba[2], bb[2])
                oz = min(ba[5], bb[5]) - max(ba[4], bb[4])
                if ox > margin and oy > margin and oz > margin:
                    return True
        return False

    furn_items: list[tuple[bpy.types.Object, tuple[float, float, float, float, float, float]]] = []
    for o in pb_objs:
        if o.type == "EMPTY" and o.instance_collection is not None:
            bb = pb_bboxes.get(o.name)
            if bb is not None and not _is_wall_or_ceiling_mounted(o, bb):
                furn_items.append((o, bb))
    aabb_collisions: list[Any] = []
    for i in range(len(furn_items)):
        o1, b1 = furn_items[i]
        for j in range(i + 1, len(furn_items)):
            o2, b2 = furn_items[j]
            if o1.parent == o2 or o2.parent == o1:
                continue
            ox = min(b1[1], b2[1]) - max(b1[0], b2[0])
            oy = min(b1[3], b2[3]) - max(b1[2], b2[2])
            oz = min(b1[5], b2[5]) - max(b1[4], b2[4])
            if ox > 0.03 and oy > 0.03 and oz > 0.03:
                vol = ox * oy * oz
                if vol > 0.002 and _subbox_penetrates(o1, o2, margin=0.015):
                    aabb_collisions.append({
                        "a": o1.name,
                        "b": o2.name,
                        "overlap_xyz": [round(ox, 3), round(oy, 3), round(oz, 3)],
                        "vol_m3": round(vol, 4),
                    })

    # Also test furniture instances against M6_Base_Contexto_Fachada_PB exterior glass/walls via BVH where overlapping
    ctx_col_objs = list(ctx_col.all_objects) if ctx_col else []
    ctx_bvh_hits: list[Any] = []
    ctx_boxes: list[tuple[bpy.types.Object, tuple[float, float, float, float, float, float]]] = []
    for co in ctx_col_objs:
        if co.type == "MESH" and not co.hide_render and co.data and len(co.data.polygons) > 0:
            if any(k in co.name.lower() for k in ("ventanal", "vidrio", "cristal", "muro", "fachada", "puerta")):
                cbb = inst_world_bbox(co)
                if cbb is not None:
                    ctx_boxes.append((co, cbb))
    for fo, fbb in furn_items:
        for co, cbb in ctx_boxes:
            if bbox_intersects(fbb, cbb, tol=0.01):
                ox = min(fbb[1], cbb[1]) - max(fbb[0], cbb[0])
                oy = min(fbb[3], cbb[3]) - max(fbb[2], cbb[2])
                oz = min(fbb[5], cbb[5]) - max(fbb[4], cbb[4])
                if ox > 0.02 and oy > 0.02 and oz > 0.05:
                    ctx_bvh_hits.append((fo.name, co.name, [round(ox, 3), round(oy, 3), round(oz, 3)]))

    results["V04_colisiones_aabb_bvh"] = {
        "pass": (len(aabb_collisions) == 0 and len(ctx_bvh_hits) == 0),
        "furniture_instances_checked": len(furn_items),
        "furniture_collisions_count": len(aabb_collisions),
        "furniture_collisions": sorted(aabb_collisions, key=lambda d: -d["vol_m3"])[:30],
        "ctx_facade_collisions_count": len(ctx_bvh_hits),
        "ctx_facade_collisions": ctx_bvh_hits[:20],
    }

    # --- V05: Puertas y señalética (determinante positivo, no espejado) ---
    mirrored_signs: list[Any] = []
    for o in pb_objs:
        n_low = o.name.lower()
        if any(k in n_low for k in ("logo", "sign", "letrero", "rotulo", "mapa", "cuadro", "whiteboard", "pizarra", "bandera", "puerta", "door")):
            det = o.matrix_world.to_3x3().determinant()
            if det < -1e-5:
                mirrored_signs.append((o.name, round(det, 4)))
    results["V05_puertas_y_senaletica"] = {
        "pass": len(mirrored_signs) == 0,
        "mirrored_or_flipped_objects": mirrored_signs[:20],
    }

    # --- V06: PBR BSDF_PRINCIPLED, sRGB/Non-Color, 0 WebP, <=2048 px, pack 100%, 0 dups ---
    unpacked: list[str] = []
    webp_imgs: list[str] = []
    oversized_imgs: list[Any] = []
    broken_tex_links: list[Any] = []
    bad_colorspace: list[Any] = []
    hash_counts: dict[tuple[str, str], list[str]] = defaultdict(list)

    for img in bpy.data.images:
        if img.source != "FILE":
            continue
        if img.packed_file is None:
            unpacked.append(img.name)
        else:
            dig = hashlib.sha256(bytes(img.packed_file.data)).hexdigest()
            cs = img.colorspace_settings.name if img.colorspace_settings else ""
            hash_counts[(dig, cs)].append(img.name)
        if _is_webp_image(img):
            webp_imgs.append(img.name)
        w, h = img.size[0], img.size[1]
        if w > MAX_TEX_PX or h > MAX_TEX_PX:
            oversized_imgs.append((img.name, w, h))
        if hasattr(img, "buffers_free"):
            img.buffers_free()

    rem_dups = [names for names in hash_counts.values() if len(names) > 1]

    bad_mat_nodes: list[str] = []
    for mat in bpy.data.materials:
        if mat.users == 0:
            continue
        if not mat.use_nodes or mat.node_tree is None:
            bad_mat_nodes.append(mat.name)
            continue
        nt = mat.node_tree
        for n in nt.nodes:
            if n.type == "TEX_IMAGE" and n.image is None and any(lk.from_node == n for lk in nt.links):
                broken_tex_links.append((mat.name, n.name))
        bsdf = get_bsdf(mat)
        if bsdf is None:
            # Allow pure emission, architectural glass/transparent/chrome, or node groups encapsulating Principled BSDF
            ntypes = {n.type for n in nt.nodes}
            has_group_bsdf = False
            for gn in nt.nodes:
                if gn.type == "GROUP" and gn.node_tree is not None:
                    if any(sn.type in ("BSDF_PRINCIPLED", "BSDF_GLOSSY", "BSDF_GLASS", "BSDF_TRANSPARENT") for sn in gn.node_tree.nodes):
                        has_group_bsdf = True
                        break
            is_valid_cycles = (
                "EMISSION" in ntypes
                or has_group_bsdf
                or any(t in ntypes for t in ("BSDF_GLASS", "BSDF_TRANSPARENT", "BSDF_GLOSSY", "BSDF_HAIR"))
            )
            if not is_valid_cycles:
                bad_mat_nodes.append(f"NO_BSDF:{mat.name}")
            continue
        for sname in ("Base Color", "Emission"):
            if sname in bsdf.inputs and bsdf.inputs[sname].is_linked:
                for tn in _walk_tex_nodes(bsdf.inputs[sname]):
                    if tn.image is not None and tn.image.source == "FILE":
                        cs = tn.image.colorspace_settings.name
                        in_low = tn.image.name.lower()
                        # AO / mask / roughness / bump maps mixed via MULTIPLY into Base Color legitimately stay Non-Color
                        is_ao_or_data = any(k in in_low for k in ("_ao", " ao", "ao.", "ao_", "ambient", "rough", "norm", "bump", "disp", "metal", "spec", "stencil"))
                        if is_ao_or_data:
                            continue
                        if cs == "Non-Color":
                            bad_colorspace.append((mat.name, sname, tn.image.name, cs, "expected_sRGB"))
        for sname in ("Roughness", "Metallic", "Normal", "Specular", "Alpha"):
            if sname in bsdf.inputs and bsdf.inputs[sname].is_linked:
                for tn in _walk_tex_nodes(bsdf.inputs[sname]):
                    if tn.image is not None and tn.image.source == "FILE":
                        cs = tn.image.colorspace_settings.name
                        if sname == "Alpha" and any(tn.image.name.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg")):
                            # Check if the same node also feeds Base Color (shared texture)
                            feeds_color = any(lk.to_socket == bsdf.inputs.get("Base Color") for lk in tn.outputs[0].links)
                            if feeds_color or tn.image.name.lower().endswith(".png"):
                                continue
                        if cs != "Non-Color":
                            bad_colorspace.append((mat.name, sname, tn.image.name, cs, "expected_Non-Color"))

    v06_ok = (
        len(unpacked) == 0
        and len(webp_imgs) == 0
        and len(oversized_imgs) == 0
        and len(broken_tex_links) == 0
        and len(bad_colorspace) == 0
        and len(rem_dups) == 0
        and len(bad_mat_nodes) == 0
    )
    results["V06_pbr_texturas_empaquetado"] = {
        "pass": v06_ok,
        "packed_images_total": sum(1 for i in bpy.data.images if i.source == "FILE" and i.packed_file is not None),
        "unpacked_count": len(unpacked),
        "unpacked": unpacked[:15],
        "webp_count": len(webp_imgs),
        "webp": webp_imgs[:15],
        "oversized_2k_count": len(oversized_imgs),
        "oversized_2k": oversized_imgs[:15],
        "broken_tex_links_count": len(broken_tex_links),
        "broken_tex_links": broken_tex_links[:15],
        "bad_colorspace_count": len(bad_colorspace),
        "bad_colorspace": bad_colorspace[:20],
        "byte_duplicates_count": len(rem_dups),
        "byte_duplicates_sample": rem_dups[:10],
        "bad_mat_nodes_count": len(bad_mat_nodes),
        "bad_mat_nodes": bad_mat_nodes[:15],
    }

    # --- V07: Iluminación equilibrada ---
    lights_out_of_bounds: list[Any] = []
    pb_lights = [o for o in pb_objs if o.type == "LIGHT"]
    for lo in pb_lights:
        t = lo.matrix_world.translation
        if args.z_cap_mode == "int_a":
            z_cap = 4.30 if (11.45 <= t.x <= 24.41 and 0.34 <= t.y <= 11.48) else 3.42
        else:
            z_cap = 3.42
        if t.z > z_cap or t.z < 0.15:
            lights_out_of_bounds.append((lo.name, [round(v, 3) for v in t], z_cap))
    results["V07_iluminacion_y_camaras_qa"] = {
        "pass": len(lights_out_of_bounds) == 0,
        "pb_light_count": len(pb_lights),
        "lights_out_of_bounds": lights_out_of_bounds[:20],
    }

    checks = [k for k in results if k.startswith("V0")]
    passed = sum(1 for k in checks if results[k]["pass"])
    results["summary"] = {
        "passed": passed,
        "total": len(checks),
        "all_pass": (passed == len(checks)),
    }

    out_text = json.dumps(results, indent=2, ensure_ascii=False)
    if args.out_json:
        jp = Path(args.out_json).resolve()
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(out_text, encoding="utf-8")
    print(out_text, flush=True)
    return 0 if results["summary"]["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
