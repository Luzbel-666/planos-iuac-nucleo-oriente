#!/usr/bin/env python3
"""
scripts/realismo/fase2_vialidad_ese_y_estacionamiento.py

Fase 2A — Vialidad 3D ESE (OSM Overpass + Troncal 9 doble calzada + trafico y
postes GN), estacionamiento publico diagonal NE de SVBC_Terminal (D09b),
neutralizacion de Mat_INTB_Patio_Grava_2K + contenedores/camiones (D10),
parche de lote baldio SE (D11), y mascara rasterizada mask_vialidad_ese.npz.

Uso:
  python scripts/realismo/fase2_vialidad_ese_y_estacionamiento.py \
    --blend escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend \
    --report-json renders/trabajo/00_realismo_qa/entorno_ese_l9/fase2a_vialidad_report.json
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.geo import enu_to_wgs84, wgs84_to_enu_2d  # noqa: E402
from iuac_core.mesh_ops import enforce_up_z_normals, safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin  # noqa: E402

CACHE_DIR = REPO_ROOT / "escenas" / "assets" / "entorno_50km"
OSM_CACHE = CACHE_DIR / "osm_ese_vialidad_cache.json"
MASK_OUT = CACHE_DIR / "mask_vialidad_ese.npz"

A1_BOUNDS = (150.0, 2150.0, -1450.0, 550.0)
A2_BOUNDS = (0.0, 8000.0, -5500.0, 2500.0)

OVERPASS_MIRRORS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
)


def _fetch_overpass(query: str) -> dict[str, Any]:
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    last_err: Exception | None = None
    for backoff in (0, 5, 15, 30):
        if backoff > 0:
            time.sleep(backoff)
        for url in OVERPASS_MIRRORS:
            try:
                req = urllib.request.Request(
                    url, data=data, headers={"User-Agent": "IUAC-SVBC-L9/2.0"}
                )
                with urllib.request.urlopen(req, timeout=90) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                    if "elements" in payload:
                        return payload
            except Exception as exc:
                last_err = exc
                print(f"[OSM] mirror {url} failed: {exc}", flush=True)
    raise RuntimeError(f"All Overpass mirrors failed: {last_err}")


def fetch_osm_highways() -> dict[str, Any]:
    if OSM_CACHE.is_file() and OSM_CACHE.stat().st_size > 10_000:
        return json.loads(OSM_CACHE.read_text(encoding="utf-8"))

    sw = enu_to_wgs84(A2_BOUNDS[0], A2_BOUNDS[2], 0.0)
    ne = enu_to_wgs84(A2_BOUNDS[1], A2_BOUNDS[3], 0.0)
    s, w, n, e = sw[0], sw[1], ne[0], ne[1]

    q = (
        f"[out:json][timeout:60];"
        f"("
        f'way["highway"~"^(motorway|trunk|primary|secondary|tertiary|residential|unclassified|service)$"]({s:.6f},{w:.6f},{n:.6f},{e:.6f});'
        f");"
        f"out body geom;"
    )
    print(f"[OSM] Querying highways bbox=({s:.4f},{w:.4f},{n:.4f},{e:.4f})...", flush=True)
    raw = _fetch_overpass(q)
    ways = []
    for el in raw.get("elements", []):
        if el.get("type") != "way" or "geometry" not in el:
            continue
        tags = el.get("tags", {})
        hw = tags.get("highway", "")
        pts = [list(wgs84_to_enu_2d(pt["lat"], pt["lon"])) for pt in el["geometry"]]
        if len(pts) < 2:
            continue
        # Filtrar: todas en A1, solo arterias principales fuera de A1
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        in_a1 = (
            max(xs) >= A1_BOUNDS[0] - 50 and min(xs) <= A1_BOUNDS[1] + 50
            and max(ys) >= A1_BOUNDS[2] - 50 and min(ys) <= A1_BOUNDS[3] + 50
        )
        is_major = hw in ("motorway", "trunk", "primary", "secondary", "tertiary")
        if in_a1 or is_major:
            ways.append({
                "id": el.get("id"),
                "highway": hw,
                "name": tags.get("name", ""),
                "ref": tags.get("ref", ""),
                "oneway": tags.get("oneway", ""),
                "pts": pts,
                "in_a1": bool(in_a1),
                "is_major": bool(is_major),
            })
    result = {"ways": ways, "a1_bounds": list(A1_BOUNDS), "a2_bounds": list(A2_BOUNDS)}
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    OSM_CACHE.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    print(f"[OSM] Cached {len(ways)} ways -> {OSM_CACHE}", flush=True)
    return result


def _road_width_m(w: dict[str, Any]) -> float:
    hw = w["highway"]
    nm = (w["name"] + " " + w["ref"]).lower()
    if any(k in nm for k in ("troncal 9", "t-9", "t9", "mesones", "argimiro")) and hw in ("motorway", "trunk", "primary"):
        return 18.0 if w["oneway"] != "yes" else 9.0
    return {
        "motorway": 12.0,
        "trunk": 10.5 if w["oneway"] == "yes" else 16.0,
        "primary": 9.5,
        "secondary": 9.0,
        "tertiary": 8.0,
        "residential": 6.8,
        "unclassified": 6.5,
        "service": 5.2,
    }.get(hw, 6.5)


def build_road_mask_npz(ways: list[dict[str, Any]]) -> dict[str, Any]:
    from PIL import Image, ImageDraw

    def raster(bounds: tuple[float, float, float, float], res_m: float, only_major: bool) -> np.ndarray:
        x0, x1, y0, y1 = bounds
        W = int(round((x1 - x0) / res_m))
        H = int(round((y1 - y0) / res_m))
        im = Image.new("L", (W, H), 0)
        dr = ImageDraw.Draw(im)
        for w in ways:
            if only_major and not w["is_major"]:
                continue
            rw = _road_width_m(w) + 8.0  # +4 m por lado
            wpx = max(2, int(math.ceil(rw / res_m)))
            coords = [((p[0] - x0) / res_m, (y1 - p[1]) / res_m) for p in w["pts"]]
            dr.line(coords, fill=255, width=wpx, joint="curve")
        return np.asarray(im, dtype=np.uint8) > 0

    m_a1 = raster(A1_BOUNDS, 0.5, only_major=False)
    m_a2 = raster(A2_BOUNDS, 2.0, only_major=True)
    np.savez_compressed(
        MASK_OUT,
        a1_mask=m_a1,
        a2_mask=m_a2,
        a1_bounds=np.array(A1_BOUNDS, dtype=np.float64),
        a2_bounds=np.array(A2_BOUNDS, dtype=np.float64),
        a1_res=np.float64(0.5),
        a2_res=np.float64(2.0),
    )
    return {
        "mask_file": str(MASK_OUT),
        "a1_road_pct": round(100.0 * float(m_a1.mean()), 2),
        "a2_road_pct": round(100.0 * float(m_a2.mean()), 2),
    }


def _run_blender_build(args: argparse.Namespace) -> int:
    import bpy
    import bmesh
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    t0 = time.time()
    blend_p = Path(args.blend).resolve()
    osm_data = json.loads(OSM_CACHE.read_text(encoding="utf-8"))
    ways: list[dict[str, Any]] = osm_data["ways"]

    def get_or_make_col(name: str, parent_name: str | None = None) -> Any:
        c = bpy.data.collections.get(name)
        if c is None:
            c = bpy.data.collections.new(name)
            par = bpy.data.collections.get(parent_name) if parent_name else bpy.context.scene.collection
            (par or bpy.context.scene.collection).children.link(c)
        return c

    def clear_col(col: Any) -> None:
        for o in list(col.objects):
            d = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if d and getattr(d, "users", 1) == 0 and isinstance(d, bpy.types.Mesh):
                bpy.data.meshes.remove(d)

    def ensure_simple_mat(name: str, color: tuple[float, float, float, float], rough: float = 0.78, metal: float = 0.0, spec: float = 0.25) -> Any:
        m = bpy.data.materials.get(name)
        if m is not None:
            return m
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        sp = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
        if sp:
            sp.default_value = spec
        return m

    col_via = get_or_make_col("Realismo_Vialidad_ESE", "SEC_03_Vialidad_Estacionamiento_y_Accesos")
    col_est = get_or_make_col("Realismo_Estacionamiento_NE_Terminal", "SEC_03_Vialidad_Estacionamiento_y_Accesos")
    clear_col(col_via)
    clear_col(col_est)

    mat_asph = bpy.data.materials.get("M3_Asfalto_Vial_PBR") or ensure_simple_mat("ESE_Asfalto_Fallback", (0.048, 0.048, 0.050, 1.0), 0.80)
    mat_curb = ensure_simple_mat("ESE_Brocal_Concreto", (0.34, 0.33, 0.30, 1.0), 0.85, 0.0, 0.18)
    mat_mark = ensure_simple_mat("ESE_Pintura_Vial_Blanca", (0.62, 0.61, 0.58, 1.0), 0.65, 0.0, 0.25)
    mat_med_grass = ensure_simple_mat("ESE_Isla_Verde_CESPED", (0.045, 0.088, 0.025, 1.0), 0.92, 0.0, 0.08)

    # Construir BVHTree de exclusion con vialidad/pistas existentes
    deps = bpy.context.evaluated_depsgraph_get()
    excl_prefixes = ("B3_SEG09C_", "M3_Av_", "INTB_Av_", "INTB_Aero_Bulevar_Piso", "Vialidad_Acceso_Terminal_Asfalto", "SVBC_Plataformas_Aprons", "SVBC_Calles_de_Rodaje", "SVBC_Pistas_")
    bm_excl = bmesh.new()
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render:
            continue
        if any(o.name.startswith(p) for p in excl_prefixes) and ("Asfalto" in o.name or "Piso" in o.name or "Plataformas" in o.name or "Rodaje" in o.name or "Pistas" in o.name):
            me_tmp = o.data.copy()
            me_tmp.transform(o.matrix_world)
            bm_excl.from_mesh(me_tmp)
            bpy.data.meshes.remove(me_tmp)
    bvh_excl = BVHTree.FromBMesh(bm_excl) if len(bm_excl.faces) > 0 else None
    bm_excl.free()

    def is_on_existing_road(x: float, y: float, nx: float, ny: float) -> bool:
        if bvh_excl is None:
            return False
        for off in (0.0, -0.4, 0.4):
            hit, *_ = bvh_excl.ray_cast(Vector((x + nx * off, y + ny * off, 6.0)), Vector((0.0, 0.0, -1.0)), 12.0)
            if hit is not None:
                return True
        return False

    # Helpers de malla ribbon con normales +Z garantizadas
    def add_strip_to_bm(bm: Any, p0: tuple[float, float], p1: tuple[float, float], half_w: float, z: float, offset_n: float = 0.0) -> None:
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        L = math.hypot(dx, dy)
        if L < 0.25:
            return
        nx, ny = -dy / L, dx / L
        cx0, cy0 = p0[0] + nx * offset_n, p0[1] + ny * offset_n
        cx1, cy1 = p1[0] + nx * offset_n, p1[1] + ny * offset_n
        v0 = bm.verts.new((cx0 + nx * half_w, cy0 + ny * half_w, z))
        v1 = bm.verts.new((cx0 - nx * half_w, cy0 - ny * half_w, z))
        v2 = bm.verts.new((cx1 - nx * half_w, cy1 - ny * half_w, z))
        v3 = bm.verts.new((cx1 + nx * half_w, cy1 + ny * half_w, z))
        try:
            bm.faces.new((v0, v1, v2, v3))
        except ValueError:
            pass

    def finalize_bm(bm: Any, name: str, mat: Any, col: Any) -> Any:
        enforce_up_z_normals(bm)
        me = bpy.data.meshes.new(f"{name}_Mesh")
        bm.to_mesh(me)
        bm.free()
        if len(me.polygons) == 0:
            bpy.data.meshes.remove(me)
            return None
        # Generar UV metrica planar XY (1 UV = 0.1m)
        uvl = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            for li in poly.loop_indices:
                v = me.vertices[me.loops[li].vertex_index].co
                uvl.data[li].uv = (v.x * 0.1, v.y * 0.1)
        me.update()
        o = bpy.data.objects.new(name, me)
        o.data.materials.append(mat)
        col.objects.link(o)
        return o

    # Construir mascaras rapidas de agua si ya existe osm_rio_neveri_cache.json
    bm_t9 = bmesh.new()
    bm_t9_curb = bmesh.new()
    bm_t9_mark = bmesh.new()
    bm_a1 = bmesh.new()
    bm_a2 = bmesh.new()

    t9_poles: list[tuple[float, float, float, float]] = []
    t9_cars: list[tuple[float, float, float, float, int]] = []
    rng = np.random.default_rng(20261230)

    kept_segs = 0
    skipped_segs = 0

    for w in ways:
        hw = w["highway"]
        nm = (w["name"] + " " + w["ref"]).lower()
        is_t9 = any(k in nm for k in ("troncal 9", "t-9", "t9", "mesones", "argimiro")) and hw in ("motorway", "trunk", "primary")
        is_rb = "betancourt" in nm or "romulo" in nm or "rómulo" in nm
        pts = w["pts"]
        rw = _road_width_m(w)

        # Subdividir en pasos <= 25 m
        acc_pole = 0.0
        acc_car = float(rng.uniform(8.0, 28.0))
        for i in range(len(pts) - 1):
            p0, p1 = pts[i], pts[i + 1]
            seg_len = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            if seg_len < 0.5:
                continue
            steps = max(1, int(math.ceil(seg_len / 20.0)))
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            tx, ty = dx / seg_len, dy / seg_len
            nx, ny = -ty, tx
            yaw = math.atan2(ty, tx)

            for s in range(steps):
                t0s, t1s = s / steps, (s + 1) / steps
                sp0 = (p0[0] + dx * t0s, p0[1] + dy * t0s)
                sp1 = (p0[0] + dx * t1s, p0[1] + dy * t1s)
                mx, my = 0.5 * (sp0[0] + sp1[0]), 0.5 * (sp0[1] + sp1[1])
                slen = math.hypot(sp1[0] - sp0[0], sp1[1] - sp0[1])
                if is_on_existing_road(mx, my, nx, ny):
                    skipped_segs += 1
                    continue
                kept_segs += 1

                if is_t9:
                    if w["oneway"] == "yes":
                        add_strip_to_bm(bm_t9, sp0, sp1, 3.8, -0.012, 0.0)
                        add_strip_to_bm(bm_t9_curb, sp0, sp1, 0.25, 0.06, 4.0)
                        if s % 2 == 0:
                            add_strip_to_bm(bm_t9_mark, sp0, sp1, 0.08, -0.004, 0.0)
                        acc_car += slen
                        if acc_car >= 42.0 and len(t9_cars) < 170 and A1_BOUNDS[0] - 400 <= mx <= A2_BOUNDS[1]:
                            acc_car = 0.0
                            lane_off = float(rng.choice([-1.8, 1.8]))
                            t9_cars.append((mx + nx * lane_off, my + ny * lane_off, -0.012, yaw, int(rng.integers(0, 4))))
                    else:
                        # Doble calzada 2x7.5 m + mediana 3.0 m
                        add_strip_to_bm(bm_t9, sp0, sp1, 3.75, -0.012, 5.25)
                        add_strip_to_bm(bm_t9, sp0, sp1, 3.75, -0.012, -5.25)
                        add_strip_to_bm(bm_t9_curb, sp0, sp1, 1.5, 0.12, 0.0)
                        if s % 2 == 0:
                            add_strip_to_bm(bm_t9_mark, sp0, sp1, 0.08, -0.004, 5.25)
                            add_strip_to_bm(bm_t9_mark, sp0, sp1, 0.08, -0.004, -5.25)
                        acc_pole += slen
                        if acc_pole >= 38.0 and mx <= 3600.0:
                            acc_pole = 0.0
                            t9_poles.append((mx, my, 0.12, yaw))
                        acc_car += slen
                        if acc_car >= 36.0 and len(t9_cars) < 170 and mx <= 4200.0:
                            acc_car = 0.0
                            side = 1.0 if rng.random() < 0.5 else -1.0
                            lane_off = side * float(rng.choice([3.6, 6.8]))
                            car_yaw = yaw if side > 0 else yaw + math.pi
                            t9_cars.append((mx + nx * lane_off, my + ny * lane_off, -0.012, car_yaw, int(rng.integers(0, 4))))
                elif w["in_a1"] and not (mx > A1_BOUNDS[1] + 80 or my > A1_BOUNDS[3] + 80 or my < A1_BOUNDS[2] - 80):
                    z_a1 = -0.015 if is_rb else -0.020
                    hw_m = 4.75 if is_rb else max(2.6, 0.5 * rw)
                    add_strip_to_bm(bm_a1, sp0, sp1, hw_m, z_a1, 0.0)
                else:
                    # Arteria macro A2 (C-2, C-3, Puente Ayala)
                    z_a2 = -0.045
                    # Elevar brevemente si cruza eje aproximado del Rio Neveri (en X=3000..7800)
                    add_strip_to_bm(bm_a2, sp0, sp1, max(4.0, 0.5 * rw), z_a2, 0.0)

    # Conector explicito CORR09 (X=729.9, Y=47.0) -> este para asegurar empalme cero hueco (D03)
    corr09 = bpy.data.objects.get("B3_SEG09C_CORR09_Galpones_Este_Asfalto")
    if corr09 is not None:
        add_strip_to_bm(bm_a1, (729.5, 47.0), (805.0, 47.0), 4.75, -0.015, 0.0)

    finalize_bm(bm_t9, "ESE_Via_Troncal9_Asfalto", mat_asph, col_via)
    finalize_bm(bm_t9_curb, "ESE_Via_Troncal9_Mediana_Brocales", mat_curb, col_via)
    finalize_bm(bm_t9_mark, "ESE_Via_Troncal9_Demarcacion", mat_mark, col_via)
    finalize_bm(bm_a1, "ESE_Via_RedLocal_A1_Asfalto", mat_asph, col_via)
    finalize_bm(bm_a2, "ESE_Via_Arterias_A2_Asfalto", mat_asph, col_via)

    # Helper para instanciar colecciones plantilla via GN sin Realize Instances
    def make_gn_multi_col(
        obj_name: str,
        pts_xyz: list[tuple[float, float, float]],
        rots_z: list[float],
        scales: list[tuple[float, float, float]],
        inst_idxs: list[int],
        tpl_col_names: list[str],
        target_col: Any,
    ) -> Any:
        valid_cols = [bpy.data.collections.get(cn) for cn in tpl_col_names]
        valid_cols = [c for c in valid_cols if c is not None and len(c.all_objects) > 0]
        if not valid_cols or len(pts_xyz) == 0:
            return None
        me = bpy.data.meshes.new(f"{obj_name}_Mesh")
        me.from_pydata(pts_xyz, [], [])
        n = len(pts_xyz)
        a_rz = me.attributes.new("rot_z", "FLOAT", "POINT")
        a_rz.data.foreach_set("value", np.array(rots_z, dtype=np.float32))
        a_rxyz = me.attributes.new("rot_xyz", "FLOAT_VECTOR", "POINT")
        rxyz = np.zeros((n, 3), dtype=np.float32)
        rxyz[:, 2] = np.array(rots_z, dtype=np.float32)
        a_rxyz.data.foreach_set("vector", rxyz.ravel())
        a_sc = me.attributes.new("scale_xyz", "FLOAT_VECTOR", "POINT")
        a_sc.data.foreach_set("vector", np.array(scales, dtype=np.float32).ravel())
        a_idx = me.attributes.new("inst_idx", "INT", "POINT")
        a_idx.data.foreach_set("value", np.array([i % len(valid_cols) for i in inst_idxs], dtype=np.int32))
        me.update()
        o = bpy.data.objects.new(obj_name, me)
        target_col.objects.link(o)

        mod = o.modifiers.new(f"GN_{obj_name}", "NODES")
        ng = bpy.data.node_groups.new(f"NG_{obj_name}", "GeometryNodeTree")
        mod.node_group = ng
        if hasattr(ng, "interface"):
            ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
            ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        else:
            ng.inputs.new("NodeSocketGeometry", "Geometry")
            ng.outputs.new("NodeSocketGeometry", "Geometry")

        gin = ng.nodes.new("NodeGroupInput")
        gout = ng.nodes.new("NodeGroupOutput")
        na_rot = ng.nodes.new("GeometryNodeInputNamedAttribute")
        na_rot.data_type = "FLOAT_VECTOR"
        na_rot.inputs["Name"].default_value = "rot_xyz"
        na_sc = ng.nodes.new("GeometryNodeInputNamedAttribute")
        na_sc.data_type = "FLOAT_VECTOR"
        na_sc.inputs["Name"].default_value = "scale_xyz"
        na_idx = ng.nodes.new("GeometryNodeInputNamedAttribute")
        na_idx.data_type = "INT"
        na_idx.inputs["Name"].default_value = "inst_idx"
        rot_out = na_rot.outputs["Attribute"] if "Attribute" in na_rot.outputs else na_rot.outputs[0]
        sc_out = na_sc.outputs["Attribute"] if "Attribute" in na_sc.outputs else na_sc.outputs[0]
        idx_out = na_idx.outputs["Attribute"] if "Attribute" in na_idx.outputs else na_idx.outputs[0]

        jg = ng.nodes.new("GeometryNodeJoinGeometry")
        for ci, c_tpl in enumerate(valid_cols):
            cinfo = ng.nodes.new("GeometryNodeCollectionInfo")
            cinfo.inputs["Collection"].default_value = c_tpl
            cinfo.inputs["Separate Children"].default_value = False
            cinfo.inputs["Reset Children"].default_value = False
            cmp_n = ng.nodes.new("FunctionNodeCompare")
            cmp_n.data_type = "INT"
            cmp_n.operation = "EQUAL"
            cmp_n.inputs[3].default_value = ci
            ng.links.new(idx_out, cmp_n.inputs[2])
            iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
            ng.links.new(gin.outputs["Geometry"], iop.inputs["Points"])
            ng.links.new(cmp_n.outputs["Result"], iop.inputs["Selection"])
            ng.links.new(cinfo.outputs["Instances"], iop.inputs["Instance"])
            ng.links.new(rot_out, iop.inputs["Rotation"])
            ng.links.new(sc_out, iop.inputs["Scale"])
            ng.links.new(iop.outputs["Instances"], jg.inputs["Geometry"])
        ng.links.new(jg.outputs["Geometry"], gout.inputs["Geometry"])
        return o

    # Postes & Flota Troncal 9 (NUNCA M3_Vehiculo_Via_*)
    pole_obj = make_gn_multi_col(
        "ESE_Postes_Troncal9_Pts",
        [(p[0], p[1], p[2]) for p in t9_poles],
        [p[3] for p in t9_poles],
        [(1.0, 1.0, 1.0)] * len(t9_poles),
        [0] * len(t9_poles),
        ["_Tpl_Poste_Y_Curva_SVBC"],
        col_via,
    )
    car_obj = make_gn_multi_col(
        "ESE_Flota_Troncal9_Pts",
        [(c[0], c[1], c[2]) for c in t9_cars],
        [c[3] for c in t9_cars],
        [(1.0, 1.0, 1.0)] * len(t9_cars),
        [c[4] for c in t9_cars],
        ["_Tpl_M3_auto_plata", "_Tpl_M3_suv_blanco", "_Tpl_sedan_plata", "_Tpl_INTB_BK_Box_Truck"],
        col_via,
    )

    # D09b: Estacionamiento publico diagonal NE de SVBC_Terminal (X~320..440, Y~-440..-310)
    z_base_ne = -0.008
    if bvh_excl is not None:
        h_ne, *_ = bvh_excl.ray_cast(Vector((392.0, -372.0, 6.0)), Vector((0.0, 0.0, -1.0)), 12.0)
        if h_ne is not None:
            z_base_ne = float(h_ne.z) + 0.012
    # Eje diagonal alineado ~-32 deg a SVBC_Terminal
    cx_p, cy_p = 398.0, -372.0
    ang_p = math.radians(-30.0)
    ca, sa = math.cos(ang_p), math.sin(ang_p)

    def to_p(u: float, v: float) -> tuple[float, float]:
        return (cx_p + u * ca - v * sa, cy_p + u * sa + v * ca)

    bm_isl = bmesh.new()
    bm_isl_curb = bmesh.new()
    bm_mark_p = bmesh.new()
    est_cars: list[tuple[float, float, float, float]] = []
    est_poles: list[tuple[float, float, float, float]] = []

    for r_idx, v_row in enumerate((-26.0, -4.0, 18.0)):
        # Isla verde central + brocal
        add_strip_to_bm(bm_isl_curb, to_p(-34.0, v_row), to_p(34.0, v_row), 1.6, z_base_ne + 0.14)
        add_strip_to_bm(bm_isl, to_p(-33.4, v_row), to_p(33.4, v_row), 1.25, z_base_ne + 0.148)
        for u_lp in (-22.0, 0.0, 22.0):
            if r_idx < 3 and len(est_poles) < 8:
                lp = to_p(u_lp, v_row)
                est_poles.append((lp[0], lp[1], z_base_ne + 0.14, ang_p))
        # Cajones diagonales 45 deg a ambos lados
        for side in (-1.0, 1.0):
            for k in range(18):
                u_st = -31.0 + k * 3.55
                sp_a = to_p(u_st, v_row + side * 1.8)
                sp_b = to_p(u_st + 2.2, v_row + side * 6.4)
                add_strip_to_bm(bm_mark_p, sp_a, sp_b, 0.06, z_base_ne + 0.006)
                if k < 17 and rng.random() < 0.70 and len(est_cars) < 88:
                    cp = to_p(u_st + 2.6, v_row + side * 4.1)
                    cyaw = ang_p + (math.radians(65.0) if side > 0 else math.radians(-115.0))
                    est_cars.append((cp[0], cp[1], z_base_ne + 0.005, cyaw))

    finalize_bm(bm_isl_curb, "ESE_EstacNE_Islas_Brocal", mat_curb, col_est)
    finalize_bm(bm_isl, "ESE_EstacNE_Islas_Cesped", mat_med_grass, col_est)
    finalize_bm(bm_mark_p, "ESE_EstacNE_Rayado_45deg", mat_mark, col_est)
    make_gn_multi_col(
        "ESE_EstacNE_Farolas_Pts",
        [(p[0], p[1], p[2]) for p in est_poles],
        [p[3] for p in est_poles],
        [(1.0, 1.0, 1.0)] * len(est_poles),
        [0] * len(est_poles),
        ["_Tpl_Poste_Latigo_Simple_SVBC"],
        col_est,
    )
    make_gn_multi_col(
        "ESE_EstacNE_Autos_Pts",
        [(c[0], c[1], c[2]) for c in est_cars],
        [c[3] for c in est_cars],
        [(1.0, 1.0, 1.0)] * len(est_cars),
        list(rng.integers(0, 3, size=len(est_cars))),
        ["_Tpl_M3_auto_plata", "_Tpl_M3_suv_blanco", "_Tpl_sedan_plata"],
        col_est,
    )

    # D10: Neutralizar Mat_INTB_Patio_Grava_2K sin tocar mapas Poly Haven 2K
    mat_patio = bpy.data.materials.get("Mat_INTB_Patio_Grava_2K")
    patio_ok = False
    if mat_patio and mat_patio.use_nodes:
        nt_p = mat_patio.node_tree
        hsv = nt_p.nodes.get("IUAC_DEP_HSV")
        if hsv:
            hsv.inputs["Saturation"].default_value = 0.35
            hsv.inputs["Value"].default_value = 0.72
            patio_ok = True
        tint = nt_p.nodes.get("IUAC_DEP_Tint")
        if tint:
            fac_s = tint.inputs.get("Fac") or tint.inputs[0]
            col_s = tint.inputs[7] if tint.bl_idname == "ShaderNodeMix" else tint.inputs["Color2"]
            fac_s.default_value = 0.35
            col_s.default_value = (0.72, 0.73, 0.74, 1.0)

    # Contenedores y camiones en patio logistico Aerocentro Z2 (X=388..488, Y=126..204)
    cont_pts = []
    cont_rots = []
    cont_idxs = []
    for i in range(18):
        col_i = i % 6
        row_i = i // 6
        px = 398.0 + col_i * 14.5 + float(rng.uniform(-0.4, 0.4))
        py = 138.0 + row_i * 22.0 + float(rng.uniform(-0.6, 0.6))
        cont_pts.append((px, py, -0.075))
        cont_rots.append(math.radians(0.0 if row_i < 2 else 90.0))
        cont_idxs.append(i % 6)
    make_gn_multi_col(
        "ESE_Aerocentro_Contenedores_Pts",
        cont_pts,
        cont_rots,
        [(1.0, 1.0, 1.0)] * len(cont_pts),
        cont_idxs,
        [
            "_Tpl_INTB_BK_Cont40_Blue",
            "_Tpl_INTB_BK_Cont40_Red",
            "_Tpl_INTB_BK_Cont40_Green",
            "_Tpl_INTB_BK_Cont40_White",
            "_Tpl_INTB_BK_Cont40_Beige",
            "_Tpl_INTB_BK_Cont40_Slate",
        ],
        col_via,
    )
    trk_pts = [(405.0 + k * 12.0, 198.0, -0.075) for k in range(7)]
    make_gn_multi_col(
        "ESE_Aerocentro_Camiones_Pts",
        trk_pts,
        [math.radians(90.0)] * len(trk_pts),
        [(1.0, 1.0, 1.0)] * len(trk_pts),
        [0] * len(trk_pts),
        ["_Tpl_INTB_BK_Box_Truck"],
        col_via,
    )

    # D11: Parche suave de tierra oscura lateritica en lote baldio SE del terminal (visible_shadow=False)
    bm_d11 = bmesh.new()
    v0 = bm_d11.verts.new((380.0, -300.0, -0.084))
    v1 = bm_d11.verts.new((560.0, -300.0, -0.084))
    v2 = bm_d11.verts.new((560.0, -140.0, -0.084))
    v3 = bm_d11.verts.new((380.0, -140.0, -0.084))
    bm_d11.faces.new((v0, v1, v2, v3))
    m_d11 = bpy.data.materials.get("Mat_ESE_LoteBaldio_SE") or bpy.data.materials.new("Mat_ESE_LoteBaldio_SE")
    m_d11.use_nodes = True
    nt11 = m_d11.node_tree
    nt11.nodes.clear()
    out11 = nt11.nodes.new("ShaderNodeOutputMaterial")
    b11 = nt11.nodes.new("ShaderNodeBsdfPrincipled")
    b11.inputs["Roughness"].default_value = 0.94
    sp11 = b11.inputs.get("Specular IOR Level") or b11.inputs.get("Specular")
    if sp11:
        sp11.default_value = 0.06
    g11 = nt11.nodes.new("ShaderNodeNewGeometry")
    ns11 = nt11.nodes.new("ShaderNodeTexNoise")
    ns11.inputs["Scale"].default_value = 0.04
    ns11.inputs["Detail"].default_value = 6.0
    cr11 = nt11.nodes.new("ShaderNodeValToRGB")
    cr11.color_ramp.elements[0].position = 0.25
    cr11.color_ramp.elements[0].color = (0.042, 0.036, 0.018, 1.0)
    cr11.color_ramp.elements[1].position = 0.78
    cr11.color_ramp.elements[1].color = (0.075, 0.068, 0.028, 1.0)
    nt11.links.new(g11.outputs["Position"], ns11.inputs["Vector"])
    nt11.links.new(ns11.outputs["Fac"], cr11.inputs["Fac"])
    nt11.links.new(cr11.outputs["Color"], b11.inputs["Base Color"])
    # Radial UV feather alpha
    tc11 = nt11.nodes.new("ShaderNodeTexCoord")
    sep11 = nt11.nodes.new("ShaderNodeSeparateXYZ")
    sub11 = nt11.nodes.new("ShaderNodeVectorMath")
    sub11.operation = "SUBTRACT"
    sub11.inputs[1].default_value = (470.0, -220.0, 0.0)
    ax11 = nt11.nodes.new("ShaderNodeMath"); ax11.operation = "ABSOLUTE"
    ay11 = nt11.nodes.new("ShaderNodeMath"); ay11.operation = "ABSOLUTE"
    mx11 = nt11.nodes.new("ShaderNodeMapRange"); mx11.clamp = True
    mx11.inputs["From Min"].default_value = 55.0; mx11.inputs["From Max"].default_value = 88.0
    mx11.inputs["To Min"].default_value = 0.65; mx11.inputs["To Max"].default_value = 0.0
    my11 = nt11.nodes.new("ShaderNodeMapRange"); my11.clamp = True
    my11.inputs["From Min"].default_value = 48.0; my11.inputs["From Max"].default_value = 78.0
    my11.inputs["To Min"].default_value = 1.0; my11.inputs["To Max"].default_value = 0.0
    mm11 = nt11.nodes.new("ShaderNodeMath"); mm11.operation = "MULTIPLY"
    tr11 = nt11.nodes.new("ShaderNodeBsdfTransparent")
    msh11 = nt11.nodes.new("ShaderNodeMixShader")
    nt11.links.new(g11.outputs["Position"], sub11.inputs[0])
    nt11.links.new(sub11.outputs["Vector"], sep11.inputs["Vector"])
    nt11.links.new(sep11.outputs["X"], ax11.inputs[0])
    nt11.links.new(sep11.outputs["Y"], ay11.inputs[0])
    nt11.links.new(ax11.outputs["Value"], mx11.inputs["Value"])
    nt11.links.new(ay11.outputs["Value"], my11.inputs["Value"])
    nt11.links.new(mx11.outputs["Result"], mm11.inputs[0])
    nt11.links.new(my11.outputs["Result"], mm11.inputs[1])
    nt11.links.new(mm11.outputs["Value"], msh11.inputs["Fac"])
    nt11.links.new(tr11.outputs["BSDF"], msh11.inputs[1])
    nt11.links.new(b11.outputs["BSDF"], msh11.inputs[2])
    nt11.links.new(msh11.outputs["Shader"], out11.inputs["Surface"])
    o_d11 = finalize_bm(bm_d11, "ESE_LoteBaldio_SE_Parche", m_d11, col_via)
    if o_d11:
        o_d11.visible_shadow = False

    # Verificar que Gate 6 siga intacto (M3_Vehiculo_Via_* == 14)
    n_m3_veh = sum(1 for o in bpy.data.objects if o.name.startswith("M3_Vehiculo_Via_"))

    safe_save_blend(
        bpy,
        blend_p,
        protected_paths=[
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend",
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L4.blend",
        ],
        compress=True,
    )

    rep_p = Path(args.report_json).resolve()
    prev = json.loads(rep_p.read_text(encoding="utf-8")) if rep_p.is_file() else {}
    prev["blender_build"] = {
        "kept_segs": kept_segs,
        "skipped_existing_segs": skipped_segs,
        "t9_poles": len(t9_poles),
        "t9_vehicles": len(t9_cars),
        "estac_ne_cars": len(est_cars),
        "estac_ne_poles": len(est_poles),
        "aerocentro_containers": len(cont_pts),
        "aerocentro_trucks": len(trk_pts),
        "patio_grava_neutralized": patio_ok,
        "m3_vehiculo_via_count": n_m3_veh,
        "elapsed_s": round(time.time() - t0, 2),
    }
    rep_p.write_text(json.dumps(prev, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[FASE2A_BL_OK] kept={kept_segs} t9_cars={len(t9_cars)} est_cars={len(est_cars)} m3_veh={n_m3_veh}", flush=True)
    return 0


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Fase 2A: vialidad ESE y estacionamiento NE")
    ap.add_argument("--blend", required=True)
    ap.add_argument("--report-json", required=True)
    ap.add_argument("--in-blender", action="store_true")
    return ap.parse_args(argv)


def main() -> int:
    args = _parse_args()
    if args.in_blender:
        return _run_blender_build(args)

    osm_data = fetch_osm_highways()
    mask_stats = build_road_mask_npz(osm_data["ways"])
    rep_p = Path(args.report_json).resolve()
    rep_p.parent.mkdir(parents=True, exist_ok=True)
    rep_p.write_text(
        json.dumps({"phase": "2A", "osm_ways": len(osm_data["ways"]), "mask": mask_stats}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    bl = resolve_blender_bin(version="3.6")
    cmd = [
        str(bl), "--factory-startup", "--background", str(Path(args.blend).resolve()),
        "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()),
        "--", "--in-blender", "--blend", str(Path(args.blend).resolve()),
        "--report-json", str(rep_p),
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    assert proc.stdout is not None
    for line in proc.stdout:
        print(line, end="", flush=True)
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"Blender Fase 2A fallo rc={rc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
