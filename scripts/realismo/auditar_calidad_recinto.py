#!/usr/bin/env python3
"""
scripts/realismo/auditar_calidad_recinto.py

Gate 3B — Auditor preventivo geometrico/visual de un recinto (Blender 3.6.23 LTS,
solo lectura, < 15 s). Evalua 6 guardias automaticos:
  1. UV_ASPECT_RATIO_GUARD      (stretch <= 1.08 en texturas legibles)
  2. ANTI_PLACEHOLDER_GUARD     (cero cajas/esferas primitivas en veh/hvac/veg)
  3. GROUND_GAP_AND_INTRUSION_GUARD (<= 2.0% ortofoto/hombrillo expuesto + 0 vias externas sobre patio)
  4. VIAL_CLEARANCE_AND_NORMALS_GUARD (0.0 m2 -Z en horizontales, 0 BVH colisiones con vias publicas)
  5. VRAM_AND_SUBSURF_DELTA_GUARD (0 SUBSURF>=2, 0 EXR32 real por magic header, 0 PNG16, 0 WebP, 0 M3_Vehiculo_Via nuevo)
  6. INSTANCE_VISIBILITY_GUARD  (todo Empty.instance_collection del recinto emite >=1 instancia en depsgraph)

Tambien expone funciones puras (`compute_uv_stretch_from_metrics`, `is_placeholder_mesh_metrics`)
para pruebas unitarias en `pytest` sin requerir Blender.

Uso:
  blender -b --factory-startup <sandbox_o_maestro.blend> --python-exit-code 1 \\
    --python scripts/realismo/auditar_calidad_recinto.py -- \\
    --spec "04_Trabajo en equipo/spec_desur_plc_czgnb52.json" \\
    --out-json renders/trabajo/00_realismo_qa/desur_plc_precheck_local/gate3b_calidad_recinto.json \\
    --strict
"""

from __future__ import annotations

import argparse
import json
import math
import re
import struct
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.sector_spec import load_normalized_spec, point_in_poly_2d, poly_bbox_xy  # noqa: E402

READABLE_EXACT_TOKENS = {"sat", "ppi", "tma", "aip"}
READABLE_SUBSTRINGS = (
    "radar", "simulador", "proyeccion", "mural", "mapa", "logo", "iuac", "inac",
    "pizarra", "cartel", "senal", "letrero", "bandera", "seniat", "vccs", "awos",
    "pantalla", "screen", "satel", "faldon", "cancha_fiba", "cebra", "cema", "czgnb", "cz52",
)
HERO_PLACEHOLDER_TOKENS = (
    "veh", "camion", "truck", "auto", "car", "patrulla", "apc",
    "hvac", "chiller", "ac_unit", "aire",
    "arbol", "tree", "palma", "palm", "arbusto", "shrub", "bush", "chimenea",
)
HORIZONTAL_TOKENS = ("acera", "brocal", "patio", "losa", "isla", "rayado", "rampa", "verge")


def compute_uv_stretch_from_metrics(
    w_m: float,
    h_m: float,
    du: float,
    dv: float,
    img_w: int,
    img_h: int,
) -> float:
    """Calcula el factor de estiramiento >= 1.0 a partir de medidas 3D/UV/imagen."""
    if w_m <= 1e-6 or h_m <= 1e-6 or du <= 1e-6 or dv <= 1e-6 or img_w <= 0 or img_h <= 0:
        return 1.0
    px_per_m_u = (du * float(img_w)) / w_m
    px_per_m_v = (dv * float(img_h)) / h_m
    return max(px_per_m_u / px_per_m_v, px_per_m_v / px_per_m_u)


def is_placeholder_mesh_metrics(
    name: str,
    poly_count: int,
    mesh_volume: float,
    bbox_volume: float,
    *,
    is_instance_empty: bool = False,
    min_polys: int = 40,
) -> bool:
    """Detecta placeholders primitivos (cajas/esferas) en categorias hero."""
    low = str(name).lower()
    if not any(tok in low for tok in HERO_PLACEHOLDER_TOKENS):
        return False
    if is_instance_empty:
        return False
    if poly_count < min_polys:
        return True
    if poly_count <= 12 and bbox_volume > 1e-6 and (mesh_volume / bbox_volume) > 0.88:
        return True
    return False


def _is_readable_name(name: str, fp: str, extra_files: set[str]) -> bool:
    base_fp = fp.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if base_fp in extra_files or name.lower() in extra_files:
        return True
    txt = f"{name} {base_fp}".lower()
    tokens = {t for t in re.split(r"[^a-z0-9]+", txt) if t}
    return bool(tokens & READABLE_EXACT_TOKENS) or any(s in txt for s in READABLE_SUBSTRINGS)


def _sniff_image_format_and_depth(raw: bytes) -> dict[str, Any]:
    """Lee formato binario real, canales y bit-depth desde cabecera magica (sin confiar en nombre)."""
    if raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        return {"fmt": "WEBP", "bit_depth": 8, "is_float32": False, "w": 0, "h": 0}
    if raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) >= 26:
        w, h, bd, _ct = struct.unpack(">IIBB", raw[16:26])
        return {"fmt": "PNG", "bit_depth": int(bd), "is_float32": False, "w": int(w), "h": int(h)}
    if raw.startswith(b"\xff\xd8\xff"):
        return {"fmt": "JPEG", "bit_depth": 8, "is_float32": False, "w": 0, "h": 0}
    if raw.startswith(b"v/1\x01"):
        # Cabecera OpenEXR: comprobar pixel types (FLOAT=2)
        pos = 8
        n = len(raw)
        is_f32 = False
        while pos < n:
            end = raw.find(b"\x00", pos)
            if end < 0 or end == pos:
                break
            an = raw[pos:end].decode("ascii", errors="ignore")
            pos = end + 1
            et = raw.find(b"\x00", pos)
            if et < 0:
                break
            at = raw[pos:et].decode("ascii", errors="ignore")
            pos = et + 1
            if pos + 4 > n:
                break
            asz = struct.unpack("<I", raw[pos : pos + 4])[0]
            pos += 4
            val = raw[pos : pos + asz]
            pos += asz
            if an == "channels" and at == "chlist":
                cp = 0
                while cp < len(val):
                    ce = val.find(b"\x00", cp)
                    if ce < 0 or ce == cp:
                        break
                    cp = ce + 1
                    if cp + 16 > len(val):
                        break
                    pt = struct.unpack("<I", val[cp : cp + 4])[0]
                    if pt == 2:
                        is_f32 = True
                    cp += 16
                break
        return {"fmt": "EXR", "bit_depth": 32 if is_f32 else 16, "is_float32": is_f32, "w": 0, "h": 0}
    return {"fmt": "OTHER", "bit_depth": 8, "is_float32": False, "w": 0, "h": 0}


def _collect_mat_images(mat: Any) -> list[Any]:
    imgs: list[Any] = []
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return imgs
    seen: set[int] = set()

    def _walk(nt: Any) -> None:
        if nt is None or nt.as_pointer() in seen:
            return
        seen.add(nt.as_pointer())
        for nd in nt.nodes:
            if nd.type == "TEX_IMAGE" and getattr(nd, "image", None) is not None:
                imgs.append(nd.image)
            elif nd.type == "GROUP" and getattr(nd, "node_tree", None) is not None:
                _walk(nd.node_tree)

    _walk(mat.node_tree)
    return imgs


def _run_blender_audit(spec_path: Path, out_json: Path, strict: bool, max_stretch: float) -> int:
    import bmesh  # type: ignore
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore
    from mathutils.bvhtree import BVHTree  # type: ignore

    nspec = load_normalized_spec(spec_path)
    col_name = nspec["collection_name"]
    col = bpy.data.collections.get(col_name)
    if col is None:
        raise RuntimeError(f"Coleccion '{col_name}' no encontrada en la escena.")
    col_objs = list(col.all_objects)
    col_obj_set = set(col_objs)
    extra_tex_files = {
        Path(tx["archivo"]).name.lower() for tx in nspec["texturas_2d_nuevas"] if tx.get("archivo")
    }
    poly = nspec["poligono_enu_m"]
    franja = nspec["franja_acera_cobertura_enu"]
    patio_z = float(nspec["patio_z_m"])

    # Evaluar depsgraph sobre VL exterior si existe
    scene = bpy.context.scene
    vl_ext = scene.view_layers.get("VL_Exterior_Aereo_50km")
    if vl_ext is not None:
        bpy.context.window.view_layer = vl_ext
    deps = bpy.context.evaluated_depsgraph_get()

    # 1. UV_ASPECT_RATIO_GUARD
    uv_offenders: list[dict[str, Any]] = []
    uv_checked = 0
    for o in col_objs:
        if o.type != "MESH" or o.hide_render or o.data is None or not o.data.uv_layers:
            continue
        uv_layer = o.data.uv_layers.active.data
        mw = o.matrix_world
        mat_readable: dict[int, Any] = {}
        for idx_m, sl in enumerate(o.material_slots):
            for im in _collect_mat_images(sl.material):
                if _is_readable_name(im.name, im.filepath or "", extra_tex_files):
                    iw, ih = int(im.size[0]), int(im.size[1])
                    if iw > 0 and ih > 0:
                        mat_readable[idx_m] = (im, iw, ih)
                        break
        if not mat_readable:
            continue
        for p in o.data.polygons:
            if p.material_index not in mat_readable:
                continue
            im, iw, ih = mat_readable[p.material_index]
            pts3 = [mw @ o.data.vertices[vi].co for vi in p.vertices]
            uvs = [uv_layer[li].uv for li in p.loop_indices]
            if len(pts3) < 3:
                continue
            # Estimar span U/V sobre aristas del poligono
            best_w = best_h = best_du = best_dv = 0.0
            for k in range(len(pts3)):
                kn = (k + 1) % len(pts3)
                d3 = (pts3[kn] - pts3[k]).length
                du_e = abs(uvs[kn].x - uvs[k].x)
                dv_e = abs(uvs[kn].y - uvs[k].y)
                if du_e > 0.05 and dv_e < du_e * 0.25 and d3 > best_w:
                    best_w, best_du = d3, du_e
                elif dv_e > 0.05 and du_e < dv_e * 0.25 and d3 > best_h:
                    best_h, best_dv = d3, dv_e
            if best_w > 0.05 and best_h > 0.05 and best_du > 0.01 and best_dv > 0.01:
                uv_checked += 1
                st = compute_uv_stretch_from_metrics(best_w, best_h, best_du, best_dv, iw, ih)
                is_cloth_flag = any(tok in o.name.lower() for tok in ("bandera", "flag"))
                eff_max_stretch = max(max_stretch, 1.15) if is_cloth_flag else max_stretch
                if st > eff_max_stretch:
                    uv_offenders.append(
                        {
                            "obj": o.name,
                            "img": im.name,
                            "img_px": [iw, ih],
                            "quad_m": [round(best_w, 2), round(best_h, 2)],
                            "stretch": round(st, 3),
                        }
                    )

    # 2. ANTI_PLACEHOLDER_GUARD
    ph_offenders: list[dict[str, Any]] = []
    for o in col_objs:
        if o.hide_render:
            continue
        is_ic = o.type == "EMPTY" and getattr(o, "instance_collection", None) is not None
        if o.type != "MESH" and not is_ic:
            continue
        # Excluir objetos que solo son soportes o acoples de nombre
        if any(skip in o.name.lower() for skip in ("rayado", "brocal", "acera", "muro", "patio", "jardinera", "churuata", "astabandera")):
            continue
        if is_ic:
            continue
        me = o.data
        polys = len(me.polygons) if me else 0
        # Estimacion rapida volumen
        cs = [o.matrix_world @ Vector(c) for c in o.bound_box]
        dx = max(p.x for p in cs) - min(p.x for p in cs)
        dy = max(p.y for p in cs) - min(p.y for p in cs)
        dz = max(p.z for p in cs) - min(p.z for p in cs)
        bb_vol = max(0.0, dx * dy * dz)
        mesh_vol = 0.0
        if polys <= 12 and me is not None:
            bm_v = bmesh.new()
            bm_v.from_mesh(me)
            try:
                mesh_vol = abs(float(bm_v.calc_volume()))
            except Exception:
                mesh_vol = bb_vol
            bm_v.free()
        if is_placeholder_mesh_metrics(o.name, polys, mesh_vol, bb_vol, is_instance_empty=False):
            ph_offenders.append({"obj": o.name, "polys": polys, "bbox_m": [round(dx, 2), round(dy, 2), round(dz, 2)]})

    # 3. GROUND_GAP_AND_INTRUSION_GUARD (grid 0.50 m)
    exposed_pts = 0
    total_pts = 0
    intrusion_hits: list[dict[str, Any]] = []
    exposed_sample: list[dict[str, Any]] = []
    if len(poly) >= 3:
        x0, x1, y0, y1 = poly_bbox_xy(poly + franja, pad_m=0.0)
        step = 0.50
        y = y0 + step * 0.5
        while y < y1:
            x = x0 + step * 0.5
            while x < x1:
                in_main = point_in_poly_2d(x, y, poly)
                in_franja = bool(franja) and point_in_poly_2d(x, y, franja)
                if in_main or in_franja:
                    total_pts += 1
                    hit, loc, _nrm, _idx, obj, _mat = scene.ray_cast(deps, Vector((x, y, 5.0)), Vector((0.0, 0.0, -1.0)), distance=10.0)
                    if hit and obj is not None:
                        nm = obj.name
                        if nm.startswith(("M4_Terreno_Ortofoto_", "M3_Av_Hombrillo_")):
                            exposed_pts += 1
                            if len(exposed_sample) < 10:
                                exposed_sample.append({"xy": [round(x, 1), round(y, 1)], "hit": nm, "z": round(loc.z, 3)})
                        elif in_main and obj not in col_obj_set and nm.startswith(("ESE_Via_", "M3_Av_")) and loc.z > patio_z + 0.004:
                            if len(intrusion_hits) < 15:
                                intrusion_hits.append({"xy": [round(x, 1), round(y, 1)], "hit": nm, "z": round(loc.z, 3), "patio_z": patio_z})
                x += step
            y += step
    exposed_pct = (exposed_pts / max(1, total_pts)) * 100.0

    # 4. VIAL_CLEARANCE_AND_NORMALS_GUARD
    neg_z_m2 = 0.0
    neg_z_objs: list[str] = []
    for o in col_objs:
        if o.type != "MESH" or o.hide_render or o.data is None:
            continue
        low = o.name.lower()
        if any(ex in low for ex in ("churuata", "techo", "roof", "canopy", "toldo", "garita", "kiosco")):
            continue
        if not any(tok in low for tok in HORIZONTAL_TOKENS):
            continue
        mw = o.matrix_world
        rot3 = mw.to_3x3()
        max_z = max((mw @ Vector(c)).z for c in o.bound_box)
        min_z = min((mw @ Vector(c)).z for c in o.bound_box)
        z_mid = 0.5 * (max_z + min_z)
        obj_bad = 0.0
        for p in o.data.polygons:
            c_w = mw @ p.center
            n_w = (rot3 @ p.normal).normalized()
            if c_w.z >= z_mid and n_w.z < -0.5:
                obj_bad += float(p.area)
        if obj_bad > 0.01:
            neg_z_m2 += obj_bad
            neg_z_objs.append(f"{o.name}:{obj_bad:.2f}m2")

    # Colision BVH contra calzadas publicas y rampas protegidas
    road_objs = [
        o for o in bpy.data.objects
        if o.type == "MESH" and not o.hide_render and o not in col_obj_set
        and o.name.startswith(("M3_Av_Aeropuerto_Calzada_", "B1_Orfa_SO_Rampa_"))
    ]
    bvh_hits: list[str] = []
    road_bvhs: list[tuple[str, Any]] = []
    for ro in road_objs:
        bm_r = bmesh.new()
        bm_r.from_mesh(ro.data)
        bm_r.transform(ro.matrix_world)
        road_bvhs.append((ro.name, BVHTree.FromBMesh(bm_r)))
        bm_r.free()
    for o in col_objs:
        if o.type != "MESH" or o.hide_render or o.data is None:
            continue
        if o.name.startswith(("DESUR_Acera_", "DESUR_Bahia_", "DESUR_Asfalto_", "DESUR_Isla_", "DESUR_Verge_", "DESUR_Brocal_", "DESUR_Muro_", "DESUR_Porton_")):
            continue
        bm_o = bmesh.new()
        bm_o.from_mesh(o.data)
        bm_o.transform(o.matrix_world)
        bvh_o = BVHTree.FromBMesh(bm_o)
        bm_o.free()
        for rn, rbvh in road_bvhs:
            if o.name.startswith("DESUR_Patio_") and rn.startswith("B1_Orfa_SO_Rampa_"):
                continue
            ov = bvh_o.overlap(rbvh)
            if ov:
                bvh_hits.append(f"{o.name} x {rn} ({len(ov)} tris)")

    # 5. VRAM_AND_SUBSURF_DELTA_GUARD (inspeccion binaria real de magic headers!)
    bad_subsurf: list[str] = []
    exr32_imgs: list[str] = []
    png16_imgs: list[str] = []
    webp_imgs: list[str] = []
    small_prop_hi: list[str] = []
    m3_veh_in_col = [o.name for o in col_objs if o.name.startswith("M3_Vehiculo_Via_")]
    checked_imgs: set[str] = set()
    img_max_diag: dict[str, float] = {}
    est_col_vram_mb = 0.0
    col_tris = 0

    for o in col_objs:
        if o.type != "MESH" or o.data is None:
            continue
        col_tris += len(o.data.polygons)
        for md in o.modifiers:
            if md.type == "SUBSURF" and getattr(md, "render_levels", 0) >= 2:
                bad_subsurf.append(f"{o.name}:{md.name}={md.render_levels}")
        cs = [o.matrix_world @ Vector(c) for c in o.bound_box]
        diag = (Vector((max(p.x for p in cs), max(p.y for p in cs), max(p.z for p in cs))) - Vector((min(p.x for p in cs), min(p.y for p in cs), min(p.z for p in cs)))).length
        for sl in o.material_slots:
            for im in _collect_mat_images(sl.material):
                img_max_diag[im.name] = max(img_max_diag.get(im.name, 0.0), diag)
                if im.name in checked_imgs:
                    continue
                checked_imgs.add(im.name)
                raw: bytes | None = None
                if im.packed_file is not None:
                    raw = bytes(im.packed_file.data[:2048])
                elif im.source == "FILE" and im.filepath:
                    ap = Path(bpy.path.abspath(im.filepath))
                    if ap.is_file():
                        raw = ap.read_bytes()[:2048]
                if raw:
                    hdr = _sniff_image_format_and_depth(raw)
                    if hdr["fmt"] == "WEBP":
                        webp_imgs.append(im.name)
                    elif hdr["fmt"] == "EXR" and hdr["is_float32"]:
                        exr32_imgs.append(im.name)
                    elif hdr["fmt"] == "PNG" and hdr["bit_depth"] == 16:
                        png16_imgs.append(im.name)
                iw, ih = int(im.size[0]), int(im.size[1])
                est_col_vram_mb += (iw * ih * 4.0) / 1048576.0

    for im_name, diag in img_max_diag.items():
        im = bpy.data.images.get(im_name)
        if im is None:
            continue
        if diag < 1.5 and max(int(im.size[0]), int(im.size[1])) >= 2048 and not _is_readable_name(im.name, im.filepath or "", extra_tex_files):
            small_prop_hi.append(f"{im.name} ({im.size[0]}x{im.size[1]}, diag={diag:.2f}m)")

    # Tambien verificar que el archivo NO tenga EXR 32-bit real global (ej. asphalt_02_disp_4k)
    global_exr32: list[str] = []
    for im in bpy.data.images:
        if im.name in ("Render Result", "Viewer Node") or im.type == "RENDER_RESULT":
            continue
        raw_g: bytes | None = None
        if im.packed_file is not None:
            raw_g = bytes(im.packed_file.data[:2048])
        elif im.source == "FILE" and im.filepath:
            ap = Path(bpy.path.abspath(im.filepath))
            if ap.is_file():
                raw_g = ap.read_bytes()[:2048]
        if raw_g:
            hg = _sniff_image_format_and_depth(raw_g)
            if hg["fmt"] == "EXR" and hg["is_float32"]:
                global_exr32.append(im.name)

    # 6. INSTANCE_VISIBILITY_GUARD
    ic_empties = [
        o for o in col_objs
        if o.type == "EMPTY" and not o.hide_render and getattr(o, "instance_collection", None) is not None
    ]
    emitted_counts: dict[str, int] = {o.name: 0 for o in ic_empties}
    if ic_empties:
        ic_names = set(emitted_counts.keys())
        for inst in deps.object_instances:
            if inst.is_instance and inst.parent is not None and inst.parent.name in ic_names:
                emitted_counts[inst.parent.name] += 1
    invisible_empties = [nm for nm, cnt in emitted_counts.items() if cnt == 0]

    guards = {
        "UV_ASPECT_RATIO_GUARD": len(uv_offenders) == 0,
        "ANTI_PLACEHOLDER_GUARD": len(ph_offenders) == 0,
        "GROUND_GAP_AND_INTRUSION_GUARD": (exposed_pct <= 2.0 and len(intrusion_hits) == 0),
        "VIAL_CLEARANCE_AND_NORMALS_GUARD": (neg_z_m2 == 0.0 and len(bvh_hits) == 0),
        "VRAM_AND_SUBSURF_DELTA_GUARD": (
            len(bad_subsurf) == 0
            and len(exr32_imgs) == 0
            and len(global_exr32) == 0
            and len(png16_imgs) == 0
            and len(webp_imgs) == 0
            and len(small_prop_hi) == 0
            and len(m3_veh_in_col) == 0
        ),
        "INSTANCE_VISIBILITY_GUARD": len(invisible_empties) == 0,
    }
    verdict = "PASS" if all(guards.values()) else "FAIL"
    rep = {
        "gate": "GATE_3B_CALIDAD_RECINTO",
        "recinto_id": nspec["recinto_id"],
        "collection_name": col_name,
        "blender_version": bpy.app.version_string,
        "verdict": verdict,
        "guards": guards,
        "details": {
            "uv_checked_polys": uv_checked,
            "uv_offenders": uv_offenders[:20],
            "placeholder_offenders": ph_offenders[:20],
            "ground_grid_points": total_pts,
            "exposed_ortho_or_hombrillo_pct": round(exposed_pct, 2),
            "exposed_sample": exposed_sample,
            "external_road_intrusions": intrusion_hits,
            "neg_z_m2": round(neg_z_m2, 3),
            "neg_z_objs": neg_z_objs,
            "bvh_road_collisions": bvh_hits[:20],
            "bad_subsurf": bad_subsurf,
            "exr32_in_col": exr32_imgs,
            "global_exr32": global_exr32,
            "png16_in_col": png16_imgs,
            "webp_in_col": webp_imgs,
            "small_prop_hi_res": small_prop_hi,
            "m3_veh_in_col": m3_veh_in_col,
            "col_tris": col_tris,
            "col_est_vram_mb": round(est_col_vram_mb, 2),
            "ic_empties_checked": len(ic_empties),
            "invisible_empties": invisible_empties,
        },
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[GATE3B] {col_name} verdict={verdict} | guards={guards} | "
        f"exposed={exposed_pct:.2f}% intrusions={len(intrusion_hits)} "
        f"invisible_ic={len(invisible_empties)} uv_bad={len(uv_offenders)} ph_bad={len(ph_offenders)}",
        flush=True,
    )
    if strict and verdict != "PASS":
        return 1
    return 0


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Gate 3B: auditor preventivo de calidad de recinto.")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--max-stretch", type=float, default=1.08)
    args = ap.parse_args(argv)
    return _run_blender_audit(Path(args.spec).resolve(), Path(args.out_json).resolve(), bool(args.strict), float(args.max_stretch))


if __name__ == "__main__":
    raise SystemExit(main())
