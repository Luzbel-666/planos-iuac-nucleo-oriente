#!/usr/bin/env python3
"""
scripts/realismo/limpiar_vialidad_y_vegetacion_c2_lote4_l8.py

Lote 4 de correcciones visuales sobre `C2_v7_2_aerea_golden_2k.png`
(100% local en Blender 3.6.23 LTS, 0 imagenes nuevas, +0.00 MB en interiores):
  1. Elimina definitivamente la esfera de vista previa `grass_medium_02_geometry_nodes`
     (material `grass_medium_02_sphere.001`) de la coleccion plantilla
     `_Tpl_Marsh_grass_medium_02`, eliminando los "arbustos redondos falsos" en
     todos los scatters GN que instancian esa coleccion (pantano, terreno oeste,
     parche oeste y borde de `Realismo_Edif_Anexo_SVBC`).
  2. Oculta `SVBC_Anexo_Palma_Frente_1` y `SVBC_Anexo_Palma_Frente_2` y poda los
     puntos de `Veg_AnexoOeste_Arbustos`, `Veg_AnexoOeste_GramaVerde` y
     `Veg_AnexoOeste_PastoSeco` en `X in [6.5, 11.2], Y in [31.5, 39.8]` (frente
     al muro Oeste de `Realismo_Edif_Anexo_SVBC`).
  3. Sella el hueco de grava/ortofoto en la interseccion Oeste y flancos de
     `B1_RNW_Isleta_Central` creando `M3_Av_Sello_Asfalto_Mediana_RNW` en
     `M3_Macro_Terreno_y_Vialidad` con `M3_Asfalto_Vial_PBR`, tira continua de
     quads cerrados en `Z in [-0.140, -0.0305]` (>= 11.5 mm de separacion con
     `-0.019` y `-0.042`, 0.0 m2 de solape con `M3_Av_Aeropuerto_Ramal_Oeste_Retorno`).

Uso:
  python scripts/realismo/limpiar_vialidad_y_vegetacion_c2_lote4_l8.py \\
    --input escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \\
    --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \\
    --report-json "04_Trabajo en equipo/00_Integracion_Final/reporte_c2_lote4_l8.json"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin  # noqa: E402

LOCKED_MATERIALS = (
    "Pared_Estuco_Azul_Aviacion",
    "Int_Terrazzo_PB_Gris",
    "Int_Azul_Liso_PB",
    "Int_Techo_Blanco_Mate",
    "Int_Pared_Blanca_Satin",
    "Int_Zocalo_Gris_Medio",
    "Int_Terrazzo_Escalera_Claro",
    "Int_Gris_Tablero_Medio",
    "Int_Metal_Oscuro",
)

FACADE_COLLECTIONS = (
    "01_Ext_Ala_Derecha_IUAC",
    "Fachada_Este_34v_Modificada",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
)

PREVIEW_SPHERE_NAME = "grass_medium_02_geometry_nodes"
GRASS_TPL_COL = "_Tpl_Marsh_grass_medium_02"
PALMS_TO_HIDE = ("SVBC_Anexo_Palma_Frente_1", "SVBC_Anexo_Palma_Frente_2")
ANEXO_VEG_PCS = (
    "Veg_AnexoOeste_Arbustos",
    "Veg_AnexoOeste_GramaVerde",
    "Veg_AnexoOeste_PastoSeco",
)
SEAL_OBJ_NAME = "M3_Av_Sello_Asfalto_Mediana_RNW"
SEAL_COL_NAME = "M3_Macro_Terreno_y_Vialidad"


def _snapshot_mat_sig(mat: Any) -> str:
    if mat is None or not mat.use_nodes or not mat.node_tree:
        return "MISSING"
    nt = mat.node_tree
    nodes = sorted(
        (n.name, n.bl_idname, getattr(getattr(n, "image", None), "name", None))
        for n in nt.nodes
    )
    links = sorted(
        (lk.from_node.name, lk.from_socket.name, lk.to_node.name, lk.to_socket.name)
        for lk in nt.links
    )
    return json.dumps({"nodes": nodes, "links": links}, sort_keys=True)


def _mat_matrix_flat(obj: Any) -> list[float] | None:
    if obj is None:
        return None
    return [float(v) for row in obj.matrix_world for v in row]


def _facade_fingerprint(bpy_mod: Any) -> str:
    h = hashlib.md5()
    seen: set[str] = set()
    for col_name in FACADE_COLLECTIONS:
        col = bpy_mod.data.collections.get(col_name)
        if col is None:
            continue
        for o in sorted(col.all_objects, key=lambda obj: obj.name):
            if o.name in seen:
                continue
            seen.add(o.name)
            row: dict[str, Any] = {
                "name": o.name,
                "hide_render": bool(o.hide_render),
                "mw": [round(float(v), 5) for r in o.matrix_world for v in r],
            }
            if o.type == "MESH" and o.data is not None:
                row["n_verts"] = len(o.data.vertices)
                row["n_polys"] = len(o.data.polygons)
                row["mats"] = [m.name if m else None for m in o.data.materials]
            h.update(json.dumps(row, sort_keys=True).encode("utf-8"))
    return h.hexdigest()


def _build_rnw_seal_mesh(bpy_mod: Any, bmesh_mod: Any, mu: Any) -> tuple[Any, list[list[float]], int]:
    isleta = bpy_mod.data.objects.get("B1_RNW_Isleta_Central")
    assert isleta is not None and isleta.type == "MESH", "Falta B1_RNW_Isleta_Central"
    road_col = bpy_mod.data.collections.get(SEAL_COL_NAME)
    assert road_col is not None, f"Falta coleccion {SEAL_COL_NAME}"
    mat_asp = bpy_mod.data.materials.get("M3_Asfalto_Vial_PBR")
    assert mat_asp is not None, "Falta material M3_Asfalto_Vial_PBR"

    # Idempotencia: eliminar sello previo si existe
    old = bpy_mod.data.objects.get(SEAL_OBJ_NAME)
    if old is not None:
        old_me = old.data if old.type == "MESH" else None
        bpy_mod.data.objects.remove(old, do_unlink=True)
        if old_me is not None and old_me.users == 0:
            bpy_mod.data.meshes.remove(old_me, do_unlink=True)

    # Extraer vertices de la tapa superior de B1_RNW_Isleta_Central en mundo
    mw_i = isleta.matrix_world
    rot_i = mw_i.to_3x3()
    top_pts: list[tuple[float, float]] = []
    for p in isleta.data.polygons:
        wn = (rot_i @ p.normal).normalized()
        if wn.z > 0.8:
            c = mw_i @ p.center
            if c.z > 0.10:
                for vi in p.vertices:
                    v = mw_i @ isleta.data.vertices[vi].co
                    if v.z > 0.10:
                        top_pts.append((float(v.x), float(v.y)))
    assert len(top_pts) >= 8, f"Muy pocos vertices superiores en B1_RNW_Isleta_Central: {len(top_pts)}"

    xs = [p[0] for p in top_pts]
    x_min, x_max = min(xs), max(xs)
    n_bins = 16
    bin_w = (x_max - x_min) / n_bins
    stations: list[tuple[float, float]] = []
    for b in range(n_bins):
        lo = x_min + b * bin_w
        hi = x_max + 1e-6 if b == n_bins - 1 else (lo + bin_w)
        pts_b = [p for p in top_pts if lo <= p[0] < hi]
        if pts_b:
            cx = sum(p[0] for p in pts_b) / len(pts_b)
            cy = sum(p[1] for p in pts_b) / len(pts_b)
            stations.append((cx, cy))
    stations.sort(key=lambda p: p[0])
    assert len(stations) >= 4, f"Insuficientes estaciones de eje RNW: {len(stations)}"

    # Extension hacia el Oeste siguiendo la tangente inicial del bulevar hasta X=84.4
    p0 = mu.Vector((stations[0][0], stations[0][1]))
    p1 = mu.Vector((stations[min(2, len(stations) - 1)][0], stations[min(2, len(stations) - 1)][1]))
    t_vec = (p1 - p0)
    slope_yx = (t_vec.y / t_vec.x) if abs(t_vec.x) > 1e-5 else 0.35
    x_west_mid = 0.5 * (84.4 + p0.x)
    st_w1 = (x_west_mid, p0.y + slope_yx * (x_west_mid - p0.x))
    st_w0 = (84.4, p0.y + slope_yx * (84.4 - p0.x))
    stations = [st_w0, st_w1] + stations

    # Construir cinta continua cerrada de quads contiguos (0 auto-solapes)
    half_w = 2.60
    z_bot, z_top = -0.140, -0.0305
    left_pts: list[tuple[float, float]] = []
    right_pts: list[tuple[float, float]] = []
    n_st = len(stations)
    for i in range(n_st):
        pa = mu.Vector(stations[max(0, i - 1)])
        pb = mu.Vector(stations[min(n_st - 1, i + 1)])
        tang = pb - pa
        if tang.length < 1e-6:
            tang = mu.Vector((1.0, 0.0))
        tang.normalize()
        # Normal izquierda (+Y aprox)
        nrm = mu.Vector((-tang.y, tang.x))
        c = mu.Vector(stations[i])
        pl = c + nrm * half_w
        pr = c - nrm * half_w
        # Garantizar 0.0 m2 de solape con M3_Av_Aeropuerto_Ramal_Oeste_Retorno (Y <= 31.54 en X >= 89.5)
        if pr.x >= 89.5 and pr.y < 31.75:
            pr.y = 31.75
        if pl.x >= 89.5 and pl.y < 31.75:
            pl.y = 31.75
        left_pts.append((float(pl.x), float(pl.y)))
        right_pts.append((float(pr.x), float(pr.y)))

    bm = bmesh_mod.new()
    rings = []
    for (lx, ly), (rx, ry) in zip(left_pts, right_pts):
        v_lb = bm.verts.new((lx, ly, z_bot))
        v_rb = bm.verts.new((rx, ry, z_bot))
        v_rt = bm.verts.new((rx, ry, z_top))
        v_lt = bm.verts.new((lx, ly, z_top))
        rings.append((v_lb, v_rb, v_rt, v_lt))

    for i in range(len(rings) - 1):
        a_lb, a_rb, a_rt, a_lt = rings[i]
        b_lb, b_rb, b_rt, b_lt = rings[i + 1]
        bm.faces.new((a_rt, b_rt, b_lt, a_lt))  # tapa superior (+Z)
        bm.faces.new((a_lb, b_lb, b_rb, a_rb))  # base inferior (-Z)
        bm.faces.new((a_rb, b_rb, b_rt, a_rt))  # costado derecho
        bm.faces.new((a_lt, b_lt, b_lb, a_lb))  # costado izquierdo

    # Tapas extremas Oeste y Este
    s_lb, s_rb, s_rt, s_lt = rings[0]
    bm.faces.new((s_lb, s_rb, s_rt, s_lt))
    e_lb, e_rb, e_rt, e_lt = rings[-1]
    bm.faces.new((e_rb, e_lb, e_lt, e_rt))

    bmesh_mod.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()

    # Proyeccion UV en metros reales (tile_size = 3.0 m)
    uv_layer = bm.loops.layers.uv.verify()
    inv_t = 1.0 / 3.0
    for f in bm.faces:
        ax, ay, az = abs(f.normal.x), abs(f.normal.y), abs(f.normal.z)
        for lp in f.loops:
            co = lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (co.x * inv_t, co.y * inv_t)
            elif ax >= ay:
                lp[uv_layer].uv = (co.y * inv_t, co.z * inv_t)
            else:
                lp[uv_layer].uv = (co.x * inv_t, co.z * inv_t)

    me = bpy_mod.data.meshes.new(f"{SEAL_OBJ_NAME}_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_asp)

    obj = bpy_mod.data.objects.new(SEAL_OBJ_NAME, me)
    road_col.objects.link(obj)

    bad_top = sum(1 for p in me.polygons if p.center.z > -0.08 and p.normal.z < -0.5)
    assert bad_top == 0, f"{SEAL_OBJ_NAME}: {bad_top} caras superiores invertidas!"
    return obj, [[round(x, 2), round(y, 2)] for x, y in stations], bad_top


def _run_in_blender(args: argparse.Namespace) -> int:
    import bmesh
    import bpy
    import mathutils

    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None, "Falta INT_FINAL_Edificio_IUAC_Root"
    pistas = bpy.data.objects.get("SVBC_Pistas_15_33_y_02_20")
    assert pistas is not None, "Falta SVBC_Pistas_15_33_y_02_20"

    # Snapshots pre-edicion
    locked_before = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    mw_iuac_before = _mat_matrix_flat(root)
    mw_pistas_before = _mat_matrix_flat(pistas)
    facade_before = _facade_fingerprint(bpy)
    img_count_before = len(bpy.data.images)

    # 1. Eliminar esfera preview grass_medium_02_geometry_nodes de _Tpl_Marsh_grass_medium_02
    tpl_col = bpy.data.collections.get(GRASS_TPL_COL)
    assert tpl_col is not None, f"Falta coleccion plantilla {GRASS_TPL_COL}"
    sphere_removed = False
    sphere_obj = bpy.data.objects.get(PREVIEW_SPHERE_NAME)
    if sphere_obj is not None:
        sp_me = sphere_obj.data if sphere_obj.type == "MESH" else None
        for col_u in list(sphere_obj.users_collection):
            col_u.objects.unlink(sphere_obj)
        bpy.data.objects.remove(sphere_obj, do_unlink=True)
        if sp_me is not None and sp_me.users == 0:
            bpy.data.meshes.remove(sp_me, do_unlink=True)
        sphere_removed = True

    remaining_tpl = [o.name for o in tpl_col.all_objects]
    assert PREVIEW_SPHERE_NAME not in remaining_tpl, f"{PREVIEW_SPHERE_NAME} sigue en {GRASS_TPL_COL}"
    assert len(remaining_tpl) >= 6, f"Pocas plantillas restantes en {GRASS_TPL_COL}: {remaining_tpl}"
    for o in tpl_col.all_objects:
        mats = [m.name.lower() for m in o.data.materials if m] if o.type == "MESH" and o.data else []
        assert "sphere" not in o.name.lower() and not any("sphere" in m for m in mats), (
            f"Quedo objeto sphere en {GRASS_TPL_COL}: {o.name} ({mats})"
        )

    # 2. Ocultar las 2 palmas frente al muro Oeste de SVBC_Anexo y podar puntos de vegetacion
    hidden_palms: list[str] = []
    for nm in PALMS_TO_HIDE:
        po = bpy.data.objects.get(nm)
        assert po is not None, f"Falta palma esperada: {nm}"
        po.hide_render = True
        po.hide_viewport = True
        hidden_palms.append(nm)

    pruned_veg: dict[str, dict[str, int]] = {}
    for pc_name in ANEXO_VEG_PCS:
        pc_obj = bpy.data.objects.get(pc_name)
        if pc_obj is None or pc_obj.type != "MESH" or pc_obj.data is None:
            pruned_veg[pc_name] = {"before": 0, "removed": 0, "after": 0}
            continue
        me = pc_obj.data
        mw = pc_obj.matrix_world
        before_n = len(me.vertices)
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        to_del = []
        for v in bm.verts:
            p = mw @ v.co
            if 6.5 <= p.x <= 11.2 and 31.5 <= p.y <= 39.8:
                to_del.append(v)
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="VERTS")
            bm.to_mesh(me)
            me.update()
        bm.free()
        after_n = len(me.vertices)
        pruned_veg[pc_name] = {"before": before_n, "removed": len(to_del), "after": after_n}

    # 3. Crear cinta continua de sellado de asfalto M3_Av_Sello_Asfalto_Mediana_RNW
    seal_obj, stations, bad_top = _build_rnw_seal_mesh(bpy, bmesh, mathutils)

    # Asercion raycast vertical en VL_Exterior_Aereo_50km sobre X in [85..95], Y in [32..36]
    scene = bpy.context.scene
    vl = scene.view_layers.get("VL_Exterior_Aereo_50km")
    if vl is not None:
        bpy.context.window.view_layer = vl
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()

    exposed_hits: list[dict[str, Any]] = []
    grid_rows: list[str] = []
    for y in range(32, 37):
        row = []
        for x in range(85, 96):
            ok, hl, _hn, _fi, hit_obj, _mat = scene.ray_cast(
                depsgraph,
                mathutils.Vector((float(x), float(y), 2.0)),
                mathutils.Vector((0.0, 0.0, -1.0)),
            )
            nm = hit_obj.name if (ok and hit_obj) else "NONE"
            if nm in ("M3_Av_Hombrillo_Ramal_Terminal_NW", "M4_Terreno_Ortofoto_IUAC_z19"):
                exposed_hits.append({"x": x, "y": y, "obj": nm, "z": round(float(hl.z), 4)})
            if nm == SEAL_OBJ_NAME:
                tag = "SEL"
            elif nm == "Vialidad_Acceso_Terminal_Asfalto":
                tag = "ACC"
            elif nm == "M3_Av_Aeropuerto_Ramal_Terminal_NW":
                tag = "RNW"
            elif nm == "M3_Av_Interseccion_TermNW_Hub":
                tag = "HUB"
            elif nm == "B1_RNW_Isleta_Central":
                tag = "ISL"
            elif nm == "M3_Av_Hombrillo_Ramal_Terminal_NW":
                tag = "HOM"
            elif nm == "M4_Terreno_Ortofoto_IUAC_z19":
                tag = "ORT"
            else:
                tag = nm[:3]
            row.append(f"{tag}({hl.z:.3f})" if ok else "NON")
        grid_rows.append(f"Y={y}: " + " ".join(row))

    assert not exposed_hits, f"EXPOSED_HOM_OR_ORT: {exposed_hits} | grid={grid_rows}"

    # 4. Aserciones globales de integridad
    locked_after = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = [nm for nm in LOCKED_MATERIALS if locked_before[nm] != locked_after[nm]]
    assert not locked_diffs, f"LOCKED_MATERIALS_MODIFIED: {locked_diffs}"

    d_iuac = max((abs(a - b) for a, b in zip(mw_iuac_before or [], _mat_matrix_flat(root) or [])), default=0.0)
    d_pistas = max((abs(a - b) for a, b in zip(mw_pistas_before or [], _mat_matrix_flat(pistas) or [])), default=0.0)
    assert max(d_iuac, d_pistas) < 1e-6, f"ANCHOR_MOVED: iuac={d_iuac} pistas={d_pistas}"

    facade_after = _facade_fingerprint(bpy)
    assert facade_before == facade_after, f"FACADE_MODIFIED: {facade_before} != {facade_after}"

    for nm in PALMS_TO_HIDE:
        po = bpy.data.objects.get(nm)
        assert po is not None and po.hide_render is True and po.hide_viewport is True, f"PALM_NOT_HIDDEN: {nm}"

    img_count_after = len(bpy.data.images)
    assert img_count_after <= img_count_before, f"NEW_IMAGES_ADDED: {img_count_before} -> {img_count_after}"

    unpacked = [
        im.name for im in bpy.data.images
        if im.name not in ("Render Result", "Viewer Node") and im.source == "FILE" and im.packed_file is None
    ]
    assert not unpacked, f"UNPACKED_IMAGES: {unpacked[:10]}"

    baer_mat = bpy.data.materials.get("Ext_Acera_Concreto_Losas_BAER_1022")
    assert baer_mat and baer_mat.use_nodes and baer_mat.node_tree.nodes.get("BAER_Losas_Brick_Map_1022"), (
        "Falta BAER_Losas_Brick_Map_1022"
    )
    isla_z = {
        o.name: round(max((o.matrix_world @ mathutils.Vector(c)).z for c in o.bound_box), 4)
        for o in bpy.data.objects
        if o.name.startswith("Isla_Central_Cesped") and o.type == "MESH"
    }
    assert all(abs(z - 0.1400) < 0.005 for z in isla_z.values()), f"ISLA_Z_BAD: {isla_z}"

    out_path = Path(args.output).resolve()
    saved = safe_save_blend(bpy, out_path, compress=True)

    report = {
        "status": "PASS",
        "blend_output": str(saved),
        "blend_size_mb": round(saved.stat().st_size / 1048576.0, 2),
        "preview_sphere_removed": sphere_removed,
        "grass_tpl_remaining_count": len(remaining_tpl),
        "grass_tpl_remaining": remaining_tpl,
        "hidden_palms": hidden_palms,
        "pruned_anexo_oeste_veg": pruned_veg,
        "seal_object": seal_obj.name,
        "seal_collection": SEAL_COL_NAME,
        "seal_stations_count": len(stations),
        "seal_bad_top_normals": bad_top,
        "exposed_hom_or_ort_count": len(exposed_hits),
        "raycast_grid_X85_95_Y32_36": grid_rows,
        "images_before": img_count_before,
        "images_after": img_count_after,
        "facades_intact": True,
        "locked_materials_intact": True,
        "anchor_max_delta": max(d_iuac, d_pistas),
        "unpacked_images": 0,
        "isla_central_cesped_z": isla_z,
    }
    if args.report_json:
        rp = Path(args.report_json).resolve()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(
        f"[C2_LOTE4] OK saved={saved.name} ({report['blend_size_mb']:.2f} MB) | "
        f"sphere_removed={sphere_removed} tpl_rem={len(remaining_tpl)} "
        f"exposed_hom_ort={len(exposed_hits)} pruned={ {k: v['removed'] for k, v in pruned_veg.items()} }",
        flush=True,
    )
    return 0


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Lote 4 C2: vialidad RNW, esfera Poly Haven y palmas Anexo (Blender 3.6.23 LTS)")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--report-json", default="")
    p.add_argument("--blender-bin", default="")
    p.add_argument("--in-blender", action="store_true")
    return p.parse_args(argv)


def main() -> int:
    args = _parse_args()
    if args.in_blender:
        return _run_in_blender(args)

    blender_bin = resolve_blender_bin(args.blender_bin or None, version="3.6")
    if not blender_bin.is_file():
        raise FileNotFoundError(f"Blender 3.6 no encontrado en: {blender_bin}")
    cmd = [
        str(blender_bin),
        "-b",
        "--factory-startup",
        str(Path(args.input).resolve()),
        "--python-exit-code",
        "1",
        "--python",
        str(Path(__file__).resolve()),
        "--",
        "--in-blender",
        "--input",
        str(Path(args.input).resolve()),
        "--output",
        str(Path(args.output).resolve()),
    ]
    if args.report_json:
        cmd.extend(["--report-json", str(Path(args.report_json).resolve())])
    res = subprocess.run(cmd)
    return int(res.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
