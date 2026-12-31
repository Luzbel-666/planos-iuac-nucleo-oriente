#!/usr/bin/env python3
"""
scripts/realismo/precheck_visual_l10_6_local.py

Pre-check visual LOCAL (0 CU, Blender 3.6.23 LTS, Cycles CPU + OIDN CPU)
SOLO para auditoria rapida de los 25 ajustes + balance global en L10_6 antes
de sincronizar a Drive y lanzar las 6x Colab T4 (4K, Blender 4.5.9, AgX).

JAMAS genera entregables finales: guarda previews en
  renders/trabajo/qa_l10_6_local_precheck/
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

OUT_DIR_DEFAULT = REPO_ROOT / "renders" / "trabajo" / "qa_l10_6_local_precheck"
CURRENT_JSON = REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "releases" / "CURRENT.json"
GOLDEN_EXR = REPO_ROOT / "escenas" / "assets" / "textures_4k_hero" / "hdris" / "evening_road_01_puresky_4k_half16_zip.exr"

BATCHES: dict[str, dict[str, Any]] = {
    "exterior_day": {"shots": ["v1_5", "v2_2", "v2_4", "v2_5", "v4_3"]},
    "staircase_fpv": {"shots": ["v2_6", "v2_7", "v2_8", "v5_8", "v5_9"]},
    "planta_alta": {"shots": ["v3_1", "v3_2", "v3_3", "v3_4", "v3_6", "v5_10", "v5_11"]},
    "pb_02b": {"shots": ["v3_7", "v4_1", "v5_1", "v5_5", "v5_6"]},
    "pb_02b_extview": {"shots": ["v5_7"]},
    "app_m5": {"shots": ["v5_12", "v5_13", "v6_1", "mon2_back", "mon2_side", "mon2_top"]},
    "twr_transition": {"shots": ["v6_3", "v6_4"]},
    "twr_real_golden": {"shots": ["v6_7"]},
    "exterior_golden": {"shots": ["v7_1", "v7_2"]},
}


def _resolve_blend(arg: str) -> Path:
    if arg.lower() != "auto":
        return Path(arg).resolve()
    data = json.loads(CURRENT_JSON.read_text(encoding="utf-8"))
    return (REPO_ROOT / data["blend_rel"]).resolve()


def _run_in_blender(args: argparse.Namespace) -> int:
    import bpy
    from mathutils import Matrix, Vector

    fc_spec = importlib.util.spec_from_file_location("fc_chk", str(SCRIPTS_DIR / "iuac_core" / "frustum_culling.py"))
    fc_mod = importlib.util.module_from_spec(fc_spec)
    sys.modules["fc_chk"] = fc_mod
    fc_spec.loader.exec_module(fc_mod)

    sec_spec = importlib.util.spec_from_file_location("sec_chk", str(SCRIPTS_DIR / "iuac_core" / "sectores.py"))
    sec_mod = importlib.util.module_from_spec(sec_spec)
    sys.modules["sec_chk"] = sec_mod
    sec_spec.loader.exec_module(sec_mod)

    blend_p = _resolve_blend(args.blend)
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(blend_p))
    scene = bpy.context.scene

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(args.spp)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transparent_max_bounces = 12
    scene.render.resolution_x = int(args.res_x)
    scene.render.resolution_y = int(args.res_y)
    scene.render.resolution_percentage = 100
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = 0
    scene.render.simplify_subdivision_render = 0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    # En Blender 3.6 local usamos Filmic/AgX disponible solo para precheck de geometria/luz
    if "AgX" in [it.identifier for it in scene.view_settings.bl_rna.properties["view_transform"].enum_items]:
        scene.view_settings.view_transform = "AgX"
    else:
        scene.view_settings.view_transform = "Filmic"
        scene.view_settings.look = "Medium High Contrast"

    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    R = root.matrix_world.copy()
    R_inv = R.inverted_safe()

    def bw(x, y, z):
        return R @ Vector((x, y, z))

    def _unexclude_branch(target_vl, col_name: str):
        c = bpy.data.collections.get(col_name)
        if c is not None:
            c.hide_viewport = False
            c.hide_render = False
        on_path = set()

        def find_path(lc):
            hit = (lc.collection.name == col_name)
            for ch in lc.children:
                if find_path(ch):
                    hit = True
            if hit:
                on_path.add(lc.collection.name)
            return hit

        find_path(target_vl.layer_collection)
        if not on_path:
            return

        def apply_path(lc):
            cn = lc.collection.name
            if cn == col_name:
                lc.exclude = False
                lc.collection.hide_render = False
                return
            if cn in on_path:
                if lc.exclude:
                    lc.exclude = False
                    lc.collection.hide_render = False
                    for ch in lc.children:
                        if ch.collection.name not in on_path:
                            ch.exclude = True
                for ch in lc.children:
                    if ch.collection.name in on_path:
                        apply_path(ch)

        apply_path(target_vl.layer_collection)

    def make_cam(name, loc, tgt, lens=20.0):
        cd = bpy.data.cameras.get(name) or bpy.data.cameras.new(name)
        cd.lens = float(lens)
        cd.sensor_width = 36.0
        cd.clip_start = 0.08
        cd.clip_end = 60000.0
        co = bpy.data.objects.get(name) or bpy.data.objects.new(name, cd)
        if co.name not in scene.objects:
            scene.collection.objects.link(co)
        co.location = Vector(loc)
        co.rotation_euler = (Vector(tgt) - co.location).to_track_quat("-Z", "Y").to_euler()
        return co

    zone = args.zone
    vl_map = {
        "exterior_day": "VL_Exterior_Aereo_50km",
        "exterior_golden": "VL_Exterior_Aereo_50km",
        "staircase_fpv": "VL_Interior_PA",
        "planta_alta": "VL_Interior_PA",
        "pb_02b": "VL_Interior_PB_Ala_Este",
        "pb_02b_extview": "VL_Interior_PB_Ala_Este",
        "app_m5": "VL_Interior_APP",
        "twr_transition": "VL_Interior_TWR",
        "twr_real_golden": "VL_Interior_TWR",
    }
    target_vl = scene.view_layers.get(vl_map[zone]) or scene.view_layers[0]
    for vl in scene.view_layers:
        vl.use = (vl.name == target_vl.name)
    sec_mod.aplicar_perfil_sector(
        scene,
        target_vl.name,
        view_layer=target_vl,
        sync_compositor=True,
        json_path=REPO_ROOT / "04_Trabajo en equipo" / "sectores_escena.json",
    )

    if zone == "staircase_fpv":
        for nm in ("SEC_01_Edificio_IUAC_Fachada_y_Estructura", "03_Ext_Cuerpo_Central_BAER", "SEC_02E_Recorrido_Comun", "07b_Int_Recorrido_Aeropuerto", "SEC_03_Vialidad_Estacionamiento_y_Accesos", "Realismo_Palmas_Bismarckia", "Realismo_Estacionamiento_Satelital"):
            _unexclude_branch(target_vl, nm)
    elif zone == "planta_alta":
        for nm in ("SEC_02E_Recorrido_Comun", "07b_Int_Recorrido_Aeropuerto"):
            _unexclude_branch(target_vl, nm)
    elif zone == "pb_02b":
        _unexclude_branch(target_vl, "Realismo_Palmas_Bismarckia")
        _unexclude_branch(target_vl, "Realismo_Estacionamiento_Satelital")
    elif zone == "pb_02b_extview":
        for nm in ("01_Terreno_Satelital_SVBC", "M4_SVBC_Terreno_AltaRes", "SEC_03_Vialidad_Estacionamiento_y_Accesos", "06_Ext_Vialidad_y_Entorno", "B1_Vialidad_Reconstruida_WGS84", "Realismo_Vialidad_Acceso_Terminal", "Realismo_Estacionamiento_Satelital", "Realismo_Palmas_Bismarckia", "Realismo_Grama_3D_PolyHaven", "03_Ext_Cuerpo_Central_BAER", "05_Ext_Fachada_Airside", "04_Hangares_y_Base_Aerea", "Realismo_Horizonte_SVBC", "Realismo_Vehiculos_SVBC"):
            _unexclude_branch(target_vl, nm)
    elif zone == "app_m5":
        for nm in ("SEC_02E_Recorrido_Comun", "07b_Int_Recorrido_Aeropuerto"):
            _unexclude_branch(target_vl, nm)
    elif zone == "twr_transition":
        for nm in ("SEC_02D_Piso3_Torre_TWR", "M2_TWR_Interior_Realista", "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL", "M2_Sim_Estado_SIMULADOR"):
            _unexclude_branch(target_vl, nm)
    elif zone in ("exterior_day", "exterior_golden"):
        for nm in ("SEC_02D_Piso3_Torre_TWR", "M2_TWR_Interior_Realista", "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL"):
            _unexclude_branch(target_vl, nm)
        c_sim = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
        if c_sim:
            c_sim.hide_render = True
    elif zone == "twr_real_golden":
        for nm in ("SEC_01_Edificio_IUAC_Fachada_y_Estructura", "02_Ext_Torre_Vidrio_y_TWR", "SEC_02D_Piso3_Torre_TWR", "M2_TWR_Interior_Realista", "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL"):
            _unexclude_branch(target_vl, nm)
        c_sim = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
        if c_sim:
            c_sim.hide_viewport = True
            c_sim.hide_render = True
            for o in list(c_sim.all_objects):
                o.hide_viewport = True
                o.hide_render = True

    if zone == "exterior_golden" and GOLDEN_EXR.is_file():
        w = scene.world
        img = bpy.data.images.load(str(GOLDEN_EXR), check_existing=True)
        for n in w.node_tree.nodes:
            if n.type == "TEX_ENVIRONMENT":
                n.image = img
            elif n.type == "BACKGROUND":
                ci = n.inputs.get("Color")
                if ci and ci.is_linked and ci.links[0].from_node.type == "TEX_ENVIRONMENT":
                    n.inputs["Strength"].default_value = 0.72
                else:
                    n.inputs["Strength"].default_value = 1.55
            elif n.type == "MAPPING":
                rx, ry, _ = n.inputs["Rotation"].default_value[:]
                n.inputs["Rotation"].default_value = (rx, ry, math.radians(120.0))
        sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
        if sun and sun.type == "LIGHT":
            sun_dir_to_sky = Vector((-0.94, -0.14, 0.215)).normalized()
            sun.rotation_euler = (-sun_dir_to_sky).to_track_quat("-Z", "Y").to_euler()
            sun.data.energy = 5.8
            sun.data.color = (1.0, 0.74, 0.45)

    # Specs exactas de precheck
    specs: dict[str, dict[str, Any]] = {
        "v1_5": {"loc": bw(15.0, -45.0, 620.0), "tgt": bw(15.0, 30.0, 0.0), "lens": 28.0, "exp": -0.22},
        "v2_2": {"loc": bw(-44.0, -78.0, 28.0), "tgt": bw(4.0, 8.0, 5.0), "lens": 28.0, "exp": -0.22},
        "v2_4": {"loc": bw(90.0, -10.0, 28.0), "tgt": bw(-8.0, 12.0, 5.0), "lens": 26.0, "exp": -0.22},
        "v2_5": {"loc": bw(4.5, -16.5, 2.3), "tgt": bw(-1.8, -1.0, 2.6), "lens": 20.0, "exp": -0.22},
        "v4_3": {"loc": bw(-22.0, 74.0, 22.0), "tgt": bw(16.0, 18.0, 4.5), "lens": 24.0, "exp": -0.22},
        "v2_6": {"loc": bw(-2.05, 1.35, 1.55), "tgt": bw(-3.15, -3.40, 2.85), "lens": 18.0, "exp": 0.10},
        "v2_7": {"loc": bw(-4.74, -2.05, 3.88), "tgt": bw(-4.74, 4.48, 5.75), "lens": 20.0, "exp": 0.10},
        "v2_8": {"loc": bw(-4.30, 1.85, 5.75), "tgt": bw(-0.28, 2.65, 5.65), "lens": 20.0, "exp": 0.12},
        "v5_8": {"loc": bw(2.80, 0.40, 1.72), "tgt": bw(-1.45, 1.55, 1.75), "lens": 19.0, "exp": 0.22},
        "v5_9": {"loc": bw(-4.74, 1.20, 5.40), "tgt": bw(-4.85, 8.75, 5.90), "lens": 18.0, "exp": 0.08},
        "v3_1": {"loc": bw(-7.20, 3.62, 6.00), "tgt": bw(-27.70, 3.62, 5.70), "lens": 22.0, "exp": 0.15},
        "v3_2": {"loc": bw(-15.42, 1.72, 6.12), "tgt": bw(-20.90, -0.55, 5.55), "lens": 17.5, "exp": 0.15},
        "v3_3": {"loc": bw(-12.15, -0.68, 6.05), "tgt": bw(-6.50, 0.55, 5.45), "lens": 17.5, "exp": 0.15},
        "v3_4": {"loc": bw(-1.60, 7.00, 6.08), "tgt": bw(4.30, 7.00, 5.65), "lens": 21.0, "exp": 0.15},
        "v3_6": {"loc": bw(-12.85, 26.10, 6.12), "tgt": bw(-8.40, 30.20, 5.85), "lens": 18.0, "exp": 0.15},
        "v5_10": {"loc": bw(-4.98, 15.50, 5.95), "tgt": bw(-4.98, 23.90, 5.88), "lens": 20.0, "exp": 0.12},
        "v5_11": {"loc": bw(-1.85, 24.95, 6.85), "tgt": bw(-0.75, 24.65, 7.15), "lens": 17.0, "exp": 0.12},
        "v3_7": {"loc": bw(7.80, 1.15, 1.60), "tgt": bw(6.45, 7.60, 1.42), "lens": 20.0, "exp": -0.15},
        "v4_1": {"loc": bw(9.95, 15.95, 1.62), "tgt": bw(24.50, 15.95, 1.50), "lens": 22.0, "exp": -0.15},
        "v5_1": {"loc": bw(13.80, 16.30, 1.62), "tgt": bw(26.50, 16.30, 1.50), "lens": 22.0, "exp": -0.10},
        "v5_5": {"loc": bw(25.20, 17.15, 1.62), "tgt": bw(17.50, 16.05, 1.55), "lens": 18.0, "exp": -0.08},
        "v5_6": {"loc": bw(13.80, 16.15, 1.62), "tgt": bw(7.20, 15.85, 1.52), "lens": 20.0, "exp": -0.08},
        "v5_7": {"loc": bw(8.10, 6.50, 1.62), "tgt": bw(8.22, -0.10, 1.58), "lens": 19.0, "exp": -0.10},
        "v5_12": {"loc": bw(-1.35, 26.15, 9.36), "tgt": bw(-1.60, 29.80, 9.20), "lens": 17.5, "exp": 0.25, "hide": ["IUAC_LD2_Vol_APP", "Int6_Esc_Muro_N_O"]},
        "v5_13": {"loc": bw(-1.60, 26.72, 9.38), "tgt": bw(-1.60, 31.80, 9.15), "lens": 18.0, "exp": 0.20, "hide": ["IUAC_LD2_Vol_APP", "Int6_Esc_Muro_N_O"]},
        "v6_1": {"cam_existing": "CAM_M5_QA_01_General_Puerta_SE", "loc": bw(-0.90, 27.95, 9.65), "tgt": bw(-3.80, 32.00, 9.10), "lens": 19.0, "exp": 0.25, "close_hinges": ["Hinge_M5_PuertaD6"]},
        "mon2_back": {"loc": bw(-3.25, 29.65, 9.30), "tgt": bw(-3.22, 28.80, 9.14), "lens": 38.0, "exp": 0.55},
        "mon2_side": {"loc": bw(-2.15, 28.85, 9.25), "tgt": bw(-3.22, 28.82, 9.14), "lens": 38.0, "exp": 0.55},
        "mon2_top": {"loc": bw(-3.25, 28.82, 9.95), "tgt": bw(-3.22, 28.82, 9.10), "lens": 35.0, "exp": 0.55},
        "v6_3": {"loc": bw(-1.97, 28.75, 14.79), "tgt": bw(-3.40, 32.10, 14.95), "lens": 17.0, "exp": 0.15},
        "v6_4": {"loc": bw(-2.60, 28.69, 14.79), "tgt": bw(-3.05, 32.10, 14.85), "lens": 17.0, "exp": 0.15},
        "v6_7": {"loc": bw(-1.85, 29.20, 14.82), "tgt": bw(-6.20, 29.05, 14.35), "lens": 22.0, "exp": 0.15, "hide": ["M2_Sim_Blackout_", "IUAC_LD2_Vol_", "IUAC_LD2_CloudGobo"]},
        "v7_1": {"loc": bw(-12.5, 36.5, 16.0), "tgt": bw(-1.5, 28.0, 14.2), "lens": 24.0, "exp": -0.10},
        "v7_2": {"loc": Vector((-95.0, 48.0, 44.0)), "tgt": Vector((75.0, -25.0, 6.0)), "lens": 26.0, "exp": -0.18},
    }

    shot_ids = list(BATCHES[zone]["shots"])
    if args.shots:
        allow = {s.strip() for s in args.shots.split(",") if s.strip()}
        shot_ids = [s for s in shot_ids if s in allow]
    if not shot_ids:
        print(f"[PRECHK] ZONE={zone} sin tomas seleccionadas, saltando.", flush=True)
        return 0
    zone_cams = []
    for sid in shot_ids:
        sp = specs[sid]
        ce = bpy.data.objects.get(sp["cam_existing"]) if sp.get("cam_existing") else None
        if ce is None or ce.type != "CAMERA":
            ce = make_cam(f"_PRECHK_{sid}", sp["loc"], sp["tgt"], sp["lens"])
        zone_cams.append(ce)
    target_vl.update()
    # Testear nuestro frustum_culling.py real!
    fc_res = fc_mod.apply_safe_frustum_culling(bpy, scene, cameras=zone_cams, margin=0.30)
    print(f"[PRECHK] ZONE={zone} frustum_cull: in={fc_res['in_frustum_count']} keep={fc_res['reflection_shadow_keep_count']} pruned={fc_res['safe_pruned_count']}", flush=True)

    for sid, cam in zip(shot_ids, zone_cams):
        sp = specs[sid]
        saved_x = []
        if sp.get("open_door"):
            pref = sp["open_door"]
            hl = bpy.data.objects.get(f"{pref}_Hoja_L")
            hr = bpy.data.objects.get(f"{pref}_Hoja_R")
            t1 = bpy.data.objects.get(f"{pref}_Tirador_1")
            t2 = bpy.data.objects.get(f"{pref}_Tirador_2")
            if hl and hr:
                pl = [R_inv @ (hl.matrix_world @ Vector(c)) for c in hl.bound_box]
                pr = [R_inv @ (hr.matrix_world @ Vector(c)) for c in hr.bound_box]
                piv_l = Vector((min(p.x for p in pl), 0.5 * (min(p.y for p in pl) + max(p.y for p in pl)), 0.0))
                piv_r = Vector((max(p.x for p in pr), 0.5 * (min(p.y for p in pr) + max(p.y for p in pr)), 0.0))
                z_w = (R.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
                for objs, piv_loc, th in [((hl, t1), piv_l, math.radians(68.0)), ((hr, t2), piv_r, math.radians(-68.0))]:
                    pw = R @ piv_loc
                    rw = Matrix.Translation(pw) @ Matrix.Rotation(th, 4, z_w) @ Matrix.Translation(-pw)
                    for ob in objs:
                        if ob:
                            saved_x.append((ob, ob.matrix_world.copy()))
                            ob.matrix_world = rw @ ob.matrix_world
                target_vl.update()
        closed_hinge_rots = []
        for hn in sp.get("close_hinges", []):
            h = bpy.data.objects.get(hn)
            if h is not None:
                prev_z = float(h.rotation_euler.z)
                closed_deg = float(h.get("door_closed_rot_z_deg", 0.0))
                closed_hinge_rots.append((h, prev_z))
                h.rotation_euler.z = math.radians(closed_deg)
        if closed_hinge_rots:
            target_vl.update()
        hid = []
        for sub in sp.get("hide", []):
            for ob in bpy.data.objects:
                if sub.lower() in ob.name.lower():
                    hid.append((ob, ob.hide_viewport, ob.hide_render))
                    ob.hide_viewport = True
                    ob.hide_render = True
        extra_l = None
        if sid.startswith("mon2_"):
            ld = bpy.data.lights.new("_pre_mon_l", type="AREA")
            ld.energy = 85.0
            ld.size = 1.6
            extra_l = bpy.data.objects.new("_pre_mon_l", ld)
            extra_l.location = bw(-3.0, 29.3, 10.2)
            scene.collection.objects.link(extra_l)

        scene.camera = cam
        scene.view_settings.exposure = float(sp["exp"])
        out_p = out_dir / f"{sid}.png"
        scene.render.filepath = str(out_p)
        t0 = time.time()
        try:
            bpy.ops.render.render(write_still=True)
            print(f"[PRECHK_DONE] {sid} -> {out_p.name} ({time.time() - t0:.1f}s)", flush=True)
        finally:
            if extra_l:
                ld = extra_l.data
                bpy.data.objects.remove(extra_l, do_unlink=True)
                bpy.data.lights.remove(ld)
            for ob, hv, hr in hid:
                ob.hide_viewport = hv
                ob.hide_render = hr
            for h, prev_z in closed_hinge_rots:
                h.rotation_euler.z = prev_z
            if closed_hinge_rots:
                target_vl.update()
            for ob, mw in saved_x:
                ob.matrix_world = mw
            if saved_x:
                target_vl.update()
    return 0


def _compose_sheets(out_dir: Path) -> None:
    from PIL import Image, ImageDraw

    sheets = {
        "sheet_A_arquitectura_puertas.png": ["v5_10", "v5_9", "v2_6", "v2_7", "v5_11", "v5_6", "v5_7", "v5_8"],
        "sheet_B_objetos_oxido_monitor.png": ["v3_2", "v3_3", "v3_4", "v3_6", "v5_12", "v5_13", "v6_3", "v6_4", "v6_7", "v6_1", "mon2_back", "mon2_side", "mon2_top"],
        "sheet_C_exteriores_4k_cielo.png": ["v1_5", "v2_2", "v2_4", "v4_3", "v7_1", "v7_2"],
        "sheet_D_puertas_abiertas.png": ["v2_5", "v2_7", "v2_8", "v3_1", "v3_6", "v3_7", "v4_1", "v5_5", "v5_6", "v5_7", "v5_9", "v5_10", "v5_12", "v5_13", "v6_1", "v6_7"],
    }
    tw, th = 640, 360
    for sname, sids in sheets.items():
        cols = 4 if len(sids) == 16 else (3 if len(sids) > 8 else 2)
        rows = math.ceil(len(sids) / cols)
        canvas = Image.new("RGB", (cols * tw, rows * th), (18, 22, 28))
        draw = ImageDraw.Draw(canvas)
        for idx, sid in enumerate(sids):
            fp = out_dir / f"{sid}.png"
            x = (idx % cols) * tw
            y = (idx // cols) * th
            if fp.is_file():
                im = Image.open(fp).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
                canvas.paste(im, (x, y))
            draw.rectangle([x, y, x + 200, y + 28], fill=(10, 14, 22))
            draw.text((x + 8, y + 7), sid, fill=(255, 220, 90))
        dst = out_dir / sname
        canvas.save(dst, "PNG")
        print(f"[PRECHK] Contact sheet -> {dst}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default="auto")
    ap.add_argument("--out-dir", default=str(OUT_DIR_DEFAULT))
    ap.add_argument("--zones", default=",".join(BATCHES.keys()))
    ap.add_argument("--shots", default="")
    ap.add_argument("--res-x", type=int, default=640)
    ap.add_argument("--res-y", type=int, default=360)
    ap.add_argument("--spp", type=int, default=16)
    ap.add_argument("--zone", default="")
    ap.add_argument("--in-blender", action="store_true")
    ap.add_argument("--compose-only", action="store_true")
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    args = ap.parse_args(argv)

    if args.in_blender:
        return _run_in_blender(args)

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not args.compose_only:
        from iuac_core.paths import resolve_blender_bin

        blender_bin = str(resolve_blender_bin(version="3.6"))
        for z in [x.strip() for x in args.zones.split(",") if x.strip()]:
            if args.shots:
                allow = {s.strip() for s in args.shots.split(",") if s.strip()}
                if not any(s in allow for s in BATCHES[z]["shots"]):
                    continue
            cmd = [
                blender_bin, "--background", "--python-exit-code", "1",
                "--python", str(Path(__file__).resolve()), "--",
                "--in-blender", "--blend", args.blend, "--out-dir", str(out_dir),
                "--zone", z, "--res-x", str(args.res_x), "--res-y", str(args.res_y),
                "--spp", str(args.spp),
            ]
            if args.shots:
                cmd.extend(["--shots", args.shots])
            print(f"[PRECHK] === Zona {z} ===", flush=True)
            subprocess.run(cmd, check=True)
    _compose_sheets(out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
