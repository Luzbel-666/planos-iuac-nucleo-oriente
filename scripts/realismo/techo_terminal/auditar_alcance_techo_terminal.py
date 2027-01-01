#!/usr/bin/env python3
"""
scripts/realismo/techo_terminal/auditar_alcance_techo_terminal.py

FASE 0 — Auditoria de solo lectura del alcance exacto de la cubierta superior
del edificio terminal IUAC/BAER que usa `Membrana_Azotea_Rojo_Terracota_PBR`.

Verifica mediante raycast cenital denso (+Z, 50 m hacia cielo abierto real,
ignorando volumenes atmosfericos transparentes) que cada cara candidata sea
efectivamente parte de la superficie visible del techo (y no un forjado interior
tapado por una losa superior).

Genera:
  - renders/trabajo/techo_terminal/00_alcance/alcance_techo_terminal.json
  - renders/trabajo/techo_terminal/00_alcance/mapa_alcance_cenital.png

JAMAS guarda cambios en el archivo .blend.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

TARGET_MAT = "Membrana_Azotea_Rojo_Terracota_PBR"
ALLOWED_COLS = {
    "01_Ext_Ala_Derecha_IUAC",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
    "Fachada_Este_34v_Modificada",
}
EXCLUDED_EXACT = {
    "IUAC_34v_Pretil_Zocalo_Rojo",
    "IUAC_Pretil_Zocalo_Rojo",
    "IUAC_SE_Alero_Zocalo_Rojo",
    "TWR_Cornisa_Roja",
    "TWR_Puerta_Umbral",
    "Torre_Antigua_Nucleo_Int",
    "BAER_Marquesina_Cuerpo",
    "BAER_Portico_Techo_Trasero",
    "Central_PB_Alero_Izq",
    "Contexto_Garita_Oeste_Techo_Top",
    "PB_HallAvion_Claraboya_Ext_Marco",
}
USER_APPROVED_EXTRA = {
    "TWR_Cornisa_Roja",
    "Nave_Central_Viga_Inv_01",
    "Nave_Central_Viga_Inv_02",
    "Nave_Central_Viga_Inv_03",
    "Nave_Central_Viga_Inv_04",
    "Nave_Central_Viga_Inv_05",
    "PB_Azotea_Frontal_Zocalo_Sur",
    "Azotea_Este_Zocalo_Oeste_01",
    "Azotea_Este_Zocalo_Oeste_02",
    "Azotea_Este_Zocalo_Centro_02",
    "Azotea_Este_Zocalo_Centro_03",
    "Azotea_Este_Zocalo_L_1",
    "Azotea_Este_Zocalo_L_2",
    "Airside_Norte_Zocalo_Este",
    "M1_Int4_Vestibulo_Cubierta_N",
    "M1_Int4_Vestibulo_Cubierta_O",
    "Central_PB_Alero_Izq",
    "BAER_Portico_Techo_Trasero",
    "BAER_Marquesina_Cuerpo",
}
SLOPED_ROOF_NZ_MIN = {
    "PA_Charlie_Transicion_Talud": 0.70,
    "Nave_Central_Viga_Inv_01": 0.55,
    "Nave_Central_Viga_Inv_02": 0.55,
    "Nave_Central_Viga_Inv_03": 0.55,
    "Nave_Central_Viga_Inv_04": 0.55,
    "Nave_Central_Viga_Inv_05": 0.55,
}
IGNORE_RAY_PREFIXES = ("IUAC_LD2_Vol_", "IUAC_LD2_CloudGobo")


def _exclude_reason(name: str, cols: set[str]) -> str | None:
    if name in USER_APPROVED_EXTRA:
        return None
    if not (cols & ALLOWED_COLS):
        return f"outside_allowed_cols:{sorted(cols)}"
    if name in EXCLUDED_EXACT:
        return "excluded_exact"
    if "Zocalo" in name:
        return "excluded_zocalo"
    if name.startswith("Nave_Central_Viga_Inv_"):
        return "excluded_nave_viga_inv"
    if name.startswith("Nave_Central_Tragaluces_Pilastras_Este"):
        return "excluded_nave_pilastras"
    if name.startswith("Torre_Antigua_") and "Corb" in name:
        return "excluded_torre_antigua_corb"
    if name.startswith("M1_Int4_Vestibulo_Cubierta_"):
        return "excluded_m1_int4_vestibulo"
    if name.startswith("Azotea_") and ("Tacos" in name or ("HVAC_" in name and "Base" in name)):
        return "excluded_azotea_soporte_hvac"
    return None


def _point_in_poly_xy(px: float, py: float, poly_xy: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly_xy)
    j = n - 1
    for i in range(n):
        xi, yi = poly_xy[i]
        xj, yj = poly_xy[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) + 1e-18) + xi):
            inside = not inside
        j = i
    return inside


def _sample_poly_world(wvs: list[Any], step_m: float = 1.0, max_pts: int = 160) -> list[Any]:
    from mathutils import Vector

    ctr = sum(wvs, Vector((0.0, 0.0, 0.0))) / len(wvs)
    pts = [ctr]
    for v in wvs[:8]:
        pts.append(ctr.lerp(v, 0.5))
        pts.append(ctr.lerp(v, 0.85))
    xs = [v.x for v in wvs]
    ys = [v.y for v in wvs]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    dx, dy = x1 - x0, y1 - y0
    if dx > 0.6 and dy > 0.6:
        # Adaptar paso para grandes losas (ej. PB_Losa_Cubierta_Principal) sin exceder max_pts
        est = (dx / step_m) * (dy / step_m)
        eff_step = step_m if est <= max_pts else math.sqrt((dx * dy) / max_pts)
        nx = max(2, int(dx / eff_step))
        ny = max(2, int(dy / eff_step))
        poly_xy = [(v.x, v.y) for v in wvs]
        # Plano de interpolacion Z (promedio si horizontal)
        z_avg = ctr.z
        for ix in range(nx):
            fx = x0 + (ix + 0.5) * dx / nx
            for iy in range(ny):
                fy = y0 + (iy + 0.5) * dy / ny
                if _point_in_poly_xy(fx, fy, poly_xy):
                    pts.append(Vector((fx, fy, z_avg)))
    return pts


def _raycast_sky_clear(bpy: Any, scene: Any, deps: Any, origin_w: Any, max_dist: float) -> tuple[bool, str | None]:
    from mathutils import Vector

    cur = origin_w + Vector((0.0, 0.0, 0.03))
    rem = max_dist
    up = Vector((0.0, 0.0, 1.0))
    for _ in range(8):
        if rem <= 0.05:
            return True, None
        hit, loc, _nrm, _idx, hob, _hmw = scene.ray_cast(deps, cur, up, distance=rem)
        if not hit or hob is None:
            return True, None
        if any(hob.name.startswith(p) for p in IGNORE_RAY_PREFIXES):
            step = max(0.05, (loc.z - cur.z) + 0.05)
            cur = cur + Vector((0.0, 0.0, step))
            rem -= step
            continue
        return False, hob.name
    return True, None


def _run(out_dir: Path) -> int:
    import bpy
    from mathutils import Vector

    out_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None, "Falta INT_FINAL_Edificio_IUAC_Root"
    R = root.matrix_world.copy()
    R_inv = R.inverted_safe()

    # Activar view layer exterior sin alterar nada en disco
    sec_spec = importlib.util.spec_from_file_location("sec_f0", str(SCRIPTS_DIR / "iuac_core" / "sectores.py"))
    sec_mod = importlib.util.module_from_spec(sec_spec)
    sys.modules["sec_f0"] = sec_mod
    sec_spec.loader.exec_module(sec_mod)

    vl = scene.view_layers.get("VL_Exterior_Aereo_50km") or scene.view_layers[0]
    for v in scene.view_layers:
        v.use = (v.name == vl.name)
    sec_mod.aplicar_perfil_sector(
        scene,
        vl.name,
        view_layer=vl,
        sync_compositor=True,
        json_path=REPO_ROOT / "04_Trabajo en equipo" / "sectores_escena.json",
    )
    scene.use_nodes = False
    vl.update()
    deps = bpy.context.evaluated_depsgraph_get()

    all_users: list[dict[str, Any]] = []
    selected_objs: dict[str, dict[str, Any]] = {}
    excluded_objs: list[dict[str, Any]] = []
    mixed_audit: list[dict[str, Any]] = []
    bb_pts_w: list[Vector] = []
    total_selected_area = 0.0

    for ob in sorted(bpy.data.objects, key=lambda o: o.name):
        if ob.type != "MESH" or ob.data is None:
            continue
        slots = [i for i, s in enumerate(ob.material_slots) if s.material and s.material.name == TARGET_MAT]
        if not slots:
            continue
        cols = {c.name for c in ob.users_collection}
        mw = ob.matrix_world
        rot = mw.to_3x3()

        up_area_all = 0.0
        vert_area_all = 0.0
        up_polys: list[tuple[int, float, list[Vector]]] = []
        for p in ob.data.polygons:
            if p.material_index not in slots:
                continue
            wn = rot @ p.normal
            if wn.length < 1e-9:
                continue
            nz = wn.normalized().z
            wvs = [mw @ ob.data.vertices[vi].co for vi in p.vertices]
            area = 0.0
            for k in range(1, len(wvs) - 1):
                area += 0.5 * (wvs[k] - wvs[0]).cross(wvs[k + 1] - wvs[0]).length
            if nz >= SLOPED_ROOF_NZ_MIN.get(ob.name, 0.90):
                up_area_all += area
                up_polys.append((p.index, area, wvs))
            elif abs(nz) < 0.25:
                vert_area_all += area

        user_rec = {
            "name": ob.name,
            "collections": sorted(cols),
            "hide_render": bool(ob.hide_render),
            "slots": slots,
            "up_faces_count": len(up_polys),
            "up_area_m2": round(up_area_all, 3),
            "vert_area_m2": round(vert_area_all, 3),
        }
        all_users.append(user_rec)

        reason = _exclude_reason(ob.name, cols)
        if ob.hide_render:
            reason = reason or "hidden_in_render"
        if reason is not None:
            excluded_objs.append({**user_rec, "reason": reason})
            continue
        if not up_polys:
            excluded_objs.append({**user_rec, "reason": "no_upward_faces_nz_ge_090"})
            continue

        chosen_faces: list[int] = []
        chosen_area = 0.0
        chosen_zs: list[float] = []
        face_details: list[dict[str, Any]] = []
        for p_idx, area, wvs in up_polys:
            pts = _sample_poly_world(wvs, step_m=1.0, max_pts=160)
            clear_50 = 0
            clear_2 = 0
            blockers_50: set[str] = set()
            for pt in pts:
                ok50, bl50 = _raycast_sky_clear(bpy, scene, deps, pt, 50.0)
                ok2, _ = _raycast_sky_clear(bpy, scene, deps, pt, 2.0)
                if ok50:
                    clear_50 += 1
                elif bl50:
                    blockers_50.add(bl50)
                if ok2:
                    clear_2 += 1
            ratio_50 = clear_50 / len(pts)
            exposed_area = area * ratio_50
            keep = (ratio_50 >= 0.10) or (exposed_area >= 0.50)
            det = {
                "object": ob.name,
                "face_index": p_idx,
                "area_m2": round(area, 3),
                "wz_mean": round(sum(v.z for v in wvs) / len(wvs), 3),
                "samples": len(pts),
                "clear_50m": clear_50,
                "clear_2m": clear_2,
                "sky_visible_ratio": round(ratio_50, 4),
                "exposed_area_m2": round(exposed_area, 3),
                "blockers_50m": sorted(blockers_50)[:6],
                "included": keep,
            }
            face_details.append(det)
            if 0.0 < ratio_50 < 0.85:
                mixed_audit.append(det)
            if keep:
                chosen_faces.append(p_idx)
                chosen_area += area
                chosen_zs.extend(v.z for v in wvs)
                bb_pts_w.extend(wvs)

        if chosen_faces:
            selected_objs[ob.name] = {
                "collection": sorted(cols)[0],
                "collections": sorted(cols),
                "face_indices": sorted(chosen_faces),
                "face_count": len(chosen_faces),
                "total_up_faces_in_obj": len(up_polys),
                "area_m2": round(chosen_area, 3),
                "wz_range": [round(min(chosen_zs), 3), round(max(chosen_zs), 3)],
                "faces_detail": face_details,
            }
            total_selected_area += chosen_area
        else:
            excluded_objs.append({**user_rec, "reason": "occluded_by_upper_structure_50m", "faces_detail": face_details})

    # Escribir JSON de alcance
    payload = {
        "schema_version": "1.0.0",
        "source_material": TARGET_MAT,
        "target_material": "Membrana_Techo_Terminal_Real_L10_7",
        "nz_world_min": 0.90,
        "sloped_roof_nz_min": SLOPED_ROOF_NZ_MIN,
        "sky_ray_distance_m": 50.0,
        "total_users_scanned": len(all_users),
        "selected_objects_count": len(selected_objs),
        "selected_faces_count": sum(v["face_count"] for v in selected_objs.values()),
        "total_area_m2": round(total_selected_area, 3),
        "objects": selected_objs,
        "excluded_objects": excluded_objs,
        "mixed_faces_audit": mixed_audit,
        "all_users": all_users,
    }
    json_path = out_dir / "alcance_techo_terminal.json"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Render ortografico cenital en memoria con caras seleccionadas en verde neon emisivo
    mat_green = bpy.data.materials.new("_TMP_SCOPE_GREEN")
    mat_green.use_nodes = True
    nt = mat_green.node_tree
    nt.nodes.clear()
    out_nd = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.05, 1.0, 0.15, 1.0)
    em.inputs["Strength"].default_value = 3.5
    nt.links.new(em.outputs["Emission"], out_nd.inputs["Surface"])

    for oname, info in selected_objs.items():
        ob = bpy.data.objects.get(oname)
        if ob is None:
            continue
        if ob.data.users > 1:
            ob.data = ob.data.copy()
        ob.data.materials.append(mat_green)
        g_idx = len(ob.data.materials) - 1
        fset = set(info["face_indices"])
        for p in ob.data.polygons:
            if p.index in fset:
                p.material_index = g_idx
        ob.data.update()

    # Encuadrar camara ortografica alineada al eje del edificio
    l_pts = [R_inv @ p for p in bb_pts_w]
    lx0, lx1 = min(p.x for p in l_pts), max(p.x for p in l_pts)
    ly0, ly1 = min(p.y for p in l_pts), max(p.y for p in l_pts)
    cx_l, cy_l = 0.5 * (lx0 + lx1), 0.5 * (ly0 + ly1)
    span_x = (lx1 - lx0) + 18.0
    span_y = (ly1 - ly0) + 14.0
    ortho_scale = max(span_x, span_y * (16.0 / 9.0))

    cd = bpy.data.cameras.new("_TMP_SCOPE_CAM")
    cd.type = "ORTHO"
    cd.ortho_scale = ortho_scale
    cd.clip_start = 0.5
    cd.clip_end = 500.0
    co = bpy.data.objects.new("_TMP_SCOPE_CAM", cd)
    scene.collection.objects.link(co)
    co.location = R @ Vector((cx_l, cy_l, 80.0))
    # Rotar para alinear la camara al edificio (-Y abajo en pantalla, +X derecha)
    rot_m = R.to_3x3()
    co.rotation_euler = rot_m.to_euler()

    scene.camera = co
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = -0.35
    map_path = out_dir / "mapa_alcance_cenital.png"
    scene.render.filepath = str(map_path)
    bpy.ops.render.render(write_still=True)

    print(
        f"[FASE0] OK users={len(all_users)} selected_objs={len(selected_objs)} "
        f"selected_faces={payload['selected_faces_count']} area={payload['total_area_m2']}m2 "
        f"mixed={len(mixed_audit)} -> {json_path.name}, {map_path.name}",
        flush=True,
    )
    return 0


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(REPO_ROOT / "renders" / "trabajo" / "techo_terminal" / "00_alcance"))
    args = ap.parse_args(argv)
    return _run(Path(args.out_dir).resolve())


if __name__ == "__main__":
    raise SystemExit(main())
