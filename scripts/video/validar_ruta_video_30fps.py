#!/usr/bin/env python3
"""
scripts/video/validar_ruta_video_30fps.py

FASE 2 — Gate Local (0 CU) sobre `11_MAESTRO_VIDEO_CONTINUO_30FPS.blend`:
  1. Auditoria 3D frame-a-frame (step=1 TODOS los interiores, step=2 exteriores):
       - Check A: Colisiones continuas de segmento p[f-1]->p[f] (== 0)
       - Check B: Despeje radial (26 rayos + closest_point_on_mesh en objetos cercanos)
                  >= 0.22 m en interiores compactos/vanos/escaleras,
                  >= 0.28 m en interiores generales, >= 0.60 m en exteriores
       - Check C: Linea de vista frontal LOS 0.45 m (== 0)
       - Check D: Continuidad 1..N, vel interior <= 1.6 m/s, vanos <= 0.65 m/s,
                  pausas <= 0.15 m/s (deriva real >= 0.10 m), angular <= 38 deg/s,
                  pausa efectiva >= 2.5 s en cada recinto (salvo lead-in TWR)
     -> `renders/trabajo/qa_video_30fps_local/auditoria_ruta_30fps.json`
  2. Playblast completo 30 FPS con HUD (960x540, 30.000 fps):
       - Prueba BLENDER_WORKBENCH en subproceso aislado (evita crash Intel HD 4600);
         fallback seguro a Cycles CPU Clay Emission+AO (1 spp, 0 bounces, sin OIDN).
     -> `renders/trabajo/qa_video_30fps_local/playblast_recorrido_continuo_30fps.mp4`
  3. Hoja de contacto con materiales reales (640x360, 8 spp, OIDN) de cada pausa
     y cada cruce de puerta nuevo:
     -> `renders/trabajo/qa_video_30fps_local/contact_sheet_pausas_y_umbrales.png`
  4. 5 Stills Cycles CPU locales (1280x720, 24 spp, OIDN) de los 4 recintos nuevos:
     - `qa_pa_coordinacion.png`
     - `qa_pa_direccion_jefatura.png`
     - `qa_pb_coordinacion.png`
     - `qa_pb_direccion_secretaria.png`
     - `qa_pb_direccion_despacho.png`

NUNCA modifica ni guarda `.blend` alguno.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

BLEND_DEFAULT = REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "11_MAESTRO_VIDEO_CONTINUO_30FPS.blend"
META_DEFAULT = REPO_ROOT / "renders" / "trabajo" / "qa_video_30fps_local" / "video_continuo_30fps_meta.json"
OUT_DIR_DEFAULT = REPO_ROOT / "renders" / "trabajo" / "qa_video_30fps_local"
SECTORES_JSON = REPO_ROOT / "04_Trabajo en equipo" / "sectores_escena.json"

IGNORE_PREFIXES = ("SB_TWR_ProjBeam_", "IUAC_LD2_Vol_")

VL_MAP = {
    "exterior_day":    "VL_Exterior_Aereo_50km",
    "exterior_golden": "VL_Exterior_Aereo_50km",
    "staircase_fpv":   "VL_Interior_PA",
    "planta_alta":     "VL_Interior_PA",
    "pb_02b":          "VL_Interior_PB_Ala_Este",
    "pb_02b_extview":  "VL_Interior_PB_Ala_Este",
    "app_m5":          "VL_Interior_APP",
    "twr_transition":  "VL_Interior_TWR",
    "twr_sim":         "VL_Interior_TWR",
    "twr_real_golden": "VL_Interior_TWR",
}

TIGHT_BLOCKS = {
    "B02_Escalera_Curva_FPV",
    "B04B_PB_Direccion_Academica",
    "B04D_PB_Taller_Kilo",
    "B05C_Dron_Portal_EscaleraCurva",
    "B05D_Dron_Pasillo12_OjoDeBuey",
    "B05E_Dron_RejaRoja_UmbralAPP",
    "B07C_TWR_Salida_Balconcillo",
}

STILL_MAP = [
    ("PA Coordinacion Academica", "qa_pa_coordinacion.png", 0.15),
    ("PA Direccion / Jefatura",    "qa_pa_direccion_jefatura.png", 0.18),
    ("PB Coordinacion Academica",  "qa_pb_coordinacion.png", 0.05),
    ("PB Direccion Secretaria",    "qa_pb_direccion_secretaria.png", 0.12),
    ("PB Direccion Despacho",      "qa_pb_direccion_despacho.png", 0.18),
]


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Validate and preview 11_MAESTRO_VIDEO_CONTINUO_30FPS.blend locally.")
    ap.add_argument("--blend", default=str(BLEND_DEFAULT))
    ap.add_argument("--meta", default=str(META_DEFAULT))
    ap.add_argument("--out-dir", default=str(OUT_DIR_DEFAULT))
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--playblast", action="store_true")
    ap.add_argument("--contact-sheet", action="store_true")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--stills-spp", type=int, default=24)
    ap.add_argument("--playblast-step", type=int, default=0, help="0=auto benchmark")
    return ap.parse_args(argv)


def _is_ignored_non_solid(name: str) -> bool:
    return any(name.startswith(p) for p in IGNORE_PREFIXES)


def _load_sectores_mod():
    sp = importlib.util.spec_from_file_location("sec_val30", str(SCRIPTS_DIR / "iuac_core" / "sectores.py"))
    mod = importlib.util.module_from_spec(sp)
    sys.modules["sec_val30"] = mod
    sp.loader.exec_module(mod)
    return mod


def _unexclude_branch(bpy, target_vl, col_name: str) -> None:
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


def apply_zone_vl(bpy, scene, sec_mod, zone: str, preserve_anim_vis: bool = True):
    vl_name = VL_MAP[zone]
    target_vl = scene.view_layers.get(vl_name) or scene.view_layers[0]
    for vl in scene.view_layers:
        vl.use = (vl.name == target_vl.name)
    bpy.context.window.view_layer = target_vl
    sec_mod.aplicar_perfil_sector(
        scene,
        target_vl.name,
        view_layer=target_vl,
        sync_compositor=True,
        json_path=SECTORES_JSON,
    )
    if zone == "staircase_fpv":
        for nm in ("SEC_01_Edificio_IUAC_Fachada_y_Estructura", "03_Ext_Cuerpo_Central_BAER",
                   "SEC_02E_Recorrido_Comun", "07b_Int_Recorrido_Aeropuerto",
                   "SEC_03_Vialidad_Estacionamiento_y_Accesos", "Realismo_Palmas_Bismarckia",
                   "Realismo_Estacionamiento_Satelital"):
            _unexclude_branch(bpy, target_vl, nm)
    elif zone == "planta_alta":
        for nm in ("SEC_02E_Recorrido_Comun", "07b_Int_Recorrido_Aeropuerto"):
            _unexclude_branch(bpy, target_vl, nm)
    elif zone == "pb_02b":
        for nm in ("Realismo_Palmas_Bismarckia", "Realismo_Estacionamiento_Satelital"):
            _unexclude_branch(bpy, target_vl, nm)
    elif zone == "pb_02b_extview":
        for nm in ("01_Terreno_Satelital_SVBC", "M4_SVBC_Terreno_AltaRes",
                   "SEC_03_Vialidad_Estacionamiento_y_Accesos", "06_Ext_Vialidad_y_Entorno",
                   "B1_Vialidad_Reconstruida_WGS84", "Realismo_Vialidad_Acceso_Terminal",
                   "Realismo_Estacionamiento_Satelital", "Realismo_Palmas_Bismarckia",
                   "Realismo_Grama_3D_PolyHaven", "03_Ext_Cuerpo_Central_BAER",
                   "05_Ext_Fachada_Airside", "04_Hangares_y_Base_Aerea",
                   "Realismo_Horizonte_SVBC", "Realismo_Vehiculos_SVBC"):
            _unexclude_branch(bpy, target_vl, nm)
    elif zone == "app_m5":
        for nm in ("SEC_02E_Recorrido_Comun", "07b_Int_Recorrido_Aeropuerto"):
            _unexclude_branch(bpy, target_vl, nm)
    elif zone in ("twr_transition", "twr_sim", "twr_real_golden"):
        for nm in ("SEC_01_Edificio_IUAC_Fachada_y_Estructura", "02_Ext_Torre_Vidrio_y_TWR",
                   "SEC_02D_Piso3_Torre_TWR", "M2_TWR_Interior_Realista",
                   "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL", "M2_Sim_Estado_SIMULADOR"):
            _unexclude_branch(bpy, target_vl, nm)
    elif zone in ("exterior_day", "exterior_golden"):
        for nm in ("SEC_02D_Piso3_Torre_TWR", "M2_TWR_Interior_Realista",
                   "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL"):
            _unexclude_branch(bpy, target_vl, nm)
        if not preserve_anim_vis:
            c_sim = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
            if c_sim:
                c_sim.hide_render = True
    # Asegurar que las colecciones duales TWR no bloqueen keyframes de objeto
    for cname in ("M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL", "M2_Sim_Estado_SIMULADOR"):
        c = bpy.data.collections.get(cname)
        if c is not None:
            c.hide_viewport = False
            c.hide_render = False
    return target_vl


def _ray_cast_solid(scene, deps, origin, direction, distance: float):
    """Lanza rayo saltando unicamente mallas volumetricas no-solidas declaradas."""
    from mathutils import Vector

    d = Vector(direction).normalized()
    cur = Vector(origin)
    rem = float(distance)
    for _ in range(8):
        if rem <= 1e-4:
            return False, None, None, None
        hit, loc, norm, _idx, obj, _mat = scene.ray_cast(deps, cur, d, distance=rem)
        if not hit or obj is None:
            return False, None, None, None
        if _is_ignored_non_solid(obj.name):
            step = (loc - cur).length + 0.01
            cur = cur + d * step
            rem -= step
            continue
        return True, loc, norm, obj
    return False, None, None, None


def _sphere_dirs():
    from mathutils import Vector

    dirs = []
    for x in (-1, 0, 1):
        for y in (-1, 0, 1):
            for z in (-1, 0, 1):
                if x == 0 and y == 0 and z == 0:
                    continue
                dirs.append(Vector((x, y, z)).normalized())
    return dirs  # 26 direcciones simetricas (6 cardinales + 12 aristas + 8 diagonales)


def _mesh_world_aabb(ob):
    from mathutils import Vector
    mw = ob.matrix_world
    pts = [mw @ Vector(c) for c in ob.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def _eval_fcurve_vec(ob, data_path: str, f: int, default_vec):
    ad = getattr(ob, "animation_data", None)
    vals = [float(default_vec[0]), float(default_vec[1]), float(default_vec[2])]
    if ad and ad.action:
        for fc in ad.action.fcurves:
            if fc.data_path == data_path and 0 <= fc.array_index < 3:
                vals[fc.array_index] = float(fc.evaluate(f))
    return vals


def _eval_fcurve_hidden(ob, f: int) -> bool:
    ad = getattr(ob, "animation_data", None)
    if ad and ad.action:
        for fc in ad.action.fcurves:
            if fc.data_path == "hide_render":
                return bool(fc.evaluate(f) >= 0.5)
    return bool(ob.hide_render)


def _anim_ancestor_set(bpy) -> set[str]:
    """Objetos (y sus descendientes) cuyas transformaciones o visibilidad cambian por F-curve."""
    dyn: set[str] = set()
    # Ignorar camaras/targets; solo mallas o ancestros de mallas (puertas, persianas, sillas TWR)
    for ob in bpy.data.objects:
        if ob.type in ("CAMERA", "LIGHT"):
            continue
        ad = getattr(ob, "animation_data", None)
        if not (ad and ad.action):
            continue
        if any(fc.data_path in ("location", "rotation_euler", "rotation_quaternion", "scale", "hide_render") for fc in ad.action.fcurves):
            stack = [ob]
            while stack:
                cur = stack.pop()
                if cur.name not in dyn:
                    dyn.add(cur.name)
                    stack.extend(cur.children)
    return dyn


def _eval_obj_world_matrix_at_f(ob, f: int, cache: dict[tuple[str, int], Any]):
    from mathutils import Euler, Matrix, Quaternion, Vector

    key = (ob.name, f)
    if key in cache:
        return cache[key]
    loc = Vector(_eval_fcurve_vec(ob, "location", f, ob.location))
    scl = Vector(_eval_fcurve_vec(ob, "scale", f, ob.scale))
    if ob.rotation_mode == "QUATERNION":
        ad = getattr(ob, "animation_data", None)
        q = [float(ob.rotation_quaternion[i]) for i in range(4)]
        if ad and ad.action:
            for fc in ad.action.fcurves:
                if fc.data_path == "rotation_quaternion" and 0 <= fc.array_index < 4:
                    q[fc.array_index] = float(fc.evaluate(f))
        rot_m = Quaternion(q).normalized().to_matrix().to_4x4()
    else:
        eul = _eval_fcurve_vec(ob, "rotation_euler", f, ob.rotation_euler)
        rot_m = Euler(eul, ob.rotation_mode).to_matrix().to_4x4()
    basis = Matrix.Translation(loc) @ rot_m @ Matrix.Diagonal((scl.x, scl.y, scl.z, 1.0))
    if ob.parent is not None:
        mw = _eval_obj_world_matrix_at_f(ob.parent, f, cache) @ ob.matrix_parent_inverse @ basis
    else:
        mw = basis
    cache[key] = mw
    return mw


def _build_zone_bvhs(bpy, vl, deps, dyn_names: set[str]):
    """Construye 1 BVHTree estatico fusionado + dict de BVHTrees locales para objetos dinamicos."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    verts_all = []
    polys_all = []
    poly_obj_names = []
    dyn_entries = []

    seen = set()
    for ob in vl.objects:
        if ob.name in seen or ob.type != "MESH" or not ob.data or len(ob.data.vertices) == 0:
            continue
        seen.add(ob.name)
        if _is_ignored_non_solid(ob.name):
            continue
        me = ob.data
        if len(me.polygons) == 0:
            continue
        if ob.name in dyn_names:
            vs = [v.co.copy() for v in me.vertices]
            ps = [tuple(p.vertices) for p in me.polygons]
            lbvh = BVHTree.FromPolygons(vs, ps, all_triangles=False)
            dyn_entries.append((ob, lbvh))
            continue
        if ob.hide_render:
            continue
        try:
            ob_ev = ob.evaluated_get(deps)
            me_ev = ob_ev.to_mesh()
            if me_ev is None or len(me_ev.polygons) == 0:
                if me_ev is not None:
                    ob_ev.to_mesh_clear()
                continue
            mw = ob_ev.matrix_world
            base = len(verts_all)
            verts_all.extend([mw @ v.co for v in me_ev.vertices])
            for p in me_ev.polygons:
                polys_all.append(tuple(base + vi for vi in p.vertices))
                poly_obj_names.append(ob.name)
            ob_ev.to_mesh_clear()
        except Exception:
            continue

    static_bvh = BVHTree.FromPolygons(verts_all, polys_all, all_triangles=False) if polys_all else None
    return static_bvh, poly_obj_names, dyn_entries


def _bvh_ray_cast(static_bvh, poly_names, dyn_entries, f: int, mcache, origin, direction, distance: float):
    d = direction.normalized()
    best_d = float(distance) + 1e-6
    best_loc = None
    best_name = None
    if static_bvh is not None:
        loc, _n, idx, dist = static_bvh.ray_cast(origin, d, distance)
        if loc is not None and dist < best_d:
            best_d = dist
            best_loc = loc
            best_name = poly_names[idx] if 0 <= idx < len(poly_names) else "static"
    for ob, lbvh in dyn_entries:
        if _eval_fcurve_hidden(ob, f):
            continue
        mw = _eval_obj_world_matrix_at_f(ob, f, mcache)
        inv = mw.inverted_safe()
        ol = inv @ origin
        dl = (inv.to_3x3() @ d)
        sc = dl.length
        if sc < 1e-8:
            continue
        dl.normalize()
        loc_l, _nl, _il, dist_l = lbvh.ray_cast(ol, dl, best_d * sc)
        if loc_l is not None:
            lw = mw @ loc_l
            dist_w = (lw - origin).length
            if dist_w < best_d:
                best_d = dist_w
                best_loc = lw
                best_name = ob.name
    if best_loc is None:
        return False, None, None
    return True, best_loc, best_name


def _bvh_find_nearest(static_bvh, poly_names, dyn_entries, f: int, mcache, point, max_dist: float):
    best_d = float(max_dist)
    best_name = "-"
    if static_bvh is not None:
        loc, _n, idx, dist = static_bvh.find_nearest(point, max_dist)
        if loc is not None and dist < best_d:
            best_d = float(dist)
            best_name = poly_names[idx] if 0 <= idx < len(poly_names) else "static"
    for ob, lbvh in dyn_entries:
        if _eval_fcurve_hidden(ob, f):
            continue
        mw = _eval_obj_world_matrix_at_f(ob, f, mcache)
        # Fast scale-aware bounding sphere? Use direct inverted point (only ~30 dyn objects)
        inv = mw.inverted_safe()
        pl = inv @ point
        loc_l, _nl, _il, _dl = lbvh.find_nearest(pl, best_d * 2.0)
        if loc_l is not None:
            dist_w = ((mw @ loc_l) - point).length
            if dist_w < best_d:
                best_d = dist_w
                best_name = ob.name
    return best_d, best_name


def run_audit(bpy, scene, sec_mod, meta: dict[str, Any], out_dir: Path) -> tuple[dict[str, Any], dict[int, dict[str, Any]]]:
    from mathutils import Vector

    print("[VAL30] === AUDITORIA 3D FRAME-A-FRAME (BVHTree exacto + F-curves + spot-check depsgraph) ===", flush=True)
    t0 = time.time()
    blocks = meta["blocks"]
    fps = float(meta["fps"])
    frame_end = int(meta["frame_end"])
    cut_frames = {int(x) for x in meta.get("cut_frames", [])}
    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    R_inv = root.matrix_world.inverted_safe() if root is not None else None
    dyn_names = _anim_ancestor_set(bpy)
    print(f"[VAL30] Objetos dinamicos (puertas/persianas/anim): {len(dyn_names)}", flush=True)

    hidden_doors = []
    seg_collisions = []
    los_blocks = []
    clearance_violations = []
    velocity_violations = []
    angular_violations = []
    pause_checks = []
    frame_stats: dict[int, dict[str, Any]] = {}
    block_summaries = []

    prev_end = 0
    continuity_ok = True
    for b in blocks:
        if int(b["start"]) != prev_end + 1:
            continuity_ok = False
        prev_end = int(b["end"])
    if prev_end != frame_end:
        continuity_ok = False

    # Cache BVHTree por zona (solo 9 zonas -> ultra rapido)
    zone_bvh_cache: dict[str, tuple[Any, list[str], list[Any], Any]] = {}
    depsgraph_checks = 0

    for b in blocks:
        bname = b["name"]
        zone = b["zone"]
        kind = b["kind"]
        f_s, f_e = int(b["start"]), int(b["end"])
        step = 2 if kind == "ext" else 1
        cam_ob = bpy.data.objects.get(b["camera"])
        assert cam_ob is not None, f"Falta camara {b['camera']}"
        tgt_ob = None
        for con in cam_ob.constraints:
            if con.type == "TRACK_TO" and con.target is not None:
                tgt_ob = con.target
                break
        assert tgt_ob is not None, f"Falta TRACK_TO target en {b['camera']}"

        vl_key = VL_MAP[zone]
        cache_key = (vl_key, zone in ("staircase_fpv", "pb_02b_extview"))
        if cache_key not in zone_bvh_cache:
            tb = time.time()
            vl = apply_zone_vl(bpy, scene, sec_mod, zone, preserve_anim_vis=True)
            scene.frame_set(f_s)
            deps = bpy.context.evaluated_depsgraph_get()
            sbvh, pnames, dentries = _build_zone_bvhs(bpy, vl, deps, dyn_names)
            zone_bvh_cache[cache_key] = (sbvh, pnames, dentries, vl)
            print(f"  [BVH] key={cache_key} static_tris={len(pnames):7d} dyn_meshes={len(dentries):3d} ({time.time() - tb:.1f}s)", flush=True)
        static_bvh, poly_names, dyn_entries, vl = zone_bvh_cache[cache_key]

        frames = sorted(set(list(range(f_s, f_e + 1, step)) + [f_s, f_e]))
        for d in b.get("door_crossings", []):
            frames.append(int(d["frame"]))
        for p in b.get("pauses", []):
            frames.extend([int(p["start"]), int(p["mid_frame"]), int(p["end"])])
        frames = sorted(set(f for f in frames if f_s <= f <= f_e))

        door_frames = [int(d["frame"]) for d in b.get("door_crossings", [])]
        pause_windows = [(int(p["start"]), int(p["end"]), p["label"]) for p in b.get("pauses", [])]

        # Verificar puertas no ocultas en su cruce (por F-curve)
        for d in b.get("door_crossings", []):
            df = int(d["frame"])
            dname = d["door_obj"]
            dob = bpy.data.objects.get(dname)
            if dob is not None:
                if _eval_fcurve_hidden(dob, df):
                    hidden_doors.append({"block": bname, "frame": df, "door": dname})
                for ch in dob.children:
                    if ch.type == "MESH" and _eval_fcurve_hidden(ch, df):
                        hidden_doors.append({"block": bname, "frame": df, "door": ch.name})

        b_min_clr = 999.0
        b_min_clr_info = ""
        b_max_v = 0.0
        b_max_w = 0.0
        prev_f = None
        prev_p = None
        prev_fwd = None

        for f in frames:
            mcache: dict[tuple[str, int], Any] = {}
            p = Vector(_eval_fcurve_vec(cam_ob, "location", f, cam_ob.location))
            t = Vector(_eval_fcurve_vec(tgt_ob, "location", f, tgt_ob.location))
            fwd = (t - p)
            if fwd.length < 1e-5:
                fwd = Vector((0.0, 1.0, 0.0))
            else:
                fwd.normalize()

            # A. Segment collision (omitir en cortes de montaje registrados)
            is_cut = (f in cut_frames)
            if not is_cut and prev_p is not None and prev_f is not None:
                seg_v = p - prev_p
                seg_l = seg_v.length
                if seg_l > 1e-4:
                    hit, loc, obj_n = _bvh_ray_cast(static_bvh, poly_names, dyn_entries, f, mcache, prev_p, seg_v, seg_l)
                    if hit and (loc - prev_p).length < seg_l - 0.002:
                        seg_collisions.append({
                            "block": bname, "frame": f, "prev_frame": prev_f,
                            "obj": obj_n, "hit_dist_m": round((loc - prev_p).length, 3),
                            "seg_len_m": round(seg_l, 3),
                        })

            # B. Despeje radial EXACTO 3D (BVHTree.find_nearest contra estaticos + puertas animadas)
            min_d, min_obj = _bvh_find_nearest(static_bvh, poly_names, dyn_entries, f, mcache, p, 2.5)

            # C. LOS frontal 0.45 m
            hit_l, loc_l, obj_l = _bvh_ray_cast(static_bvh, poly_names, dyn_entries, f, mcache, p, fwd, 0.45)
            if hit_l:
                los_blocks.append({
                    "block": bname, "frame": f, "obj": obj_l,
                    "dist_m": round((loc_l - p).length, 3),
                })

            in_door_win = any(abs(f - df) <= 25 for df in door_frames)
            in_door_clr = any(abs(f - df) <= 60 for df in door_frames)
            p_local_x = (R_inv @ p).x if R_inv is not None else 0.0
            if kind == "ext":
                req_clr = 0.60
            elif in_door_clr or bname in TIGHT_BLOCKS or (bname == "B03_Planta_Alta_Completo" and p_local_x < -23.5) or any(
                (pws <= f <= pwe and ("PA Direccion" in lbl or "PA Coordinacion" in lbl))
                for pws, pwe, lbl in pause_windows
            ):
                req_clr = 0.22
            else:
                req_clr = 0.28

            if min_d < req_clr:
                clearance_violations.append({
                    "block": bname, "frame": f, "clearance_m": round(min_d, 3),
                    "req_m": req_clr, "obj": min_obj, "pos": [round(v, 2) for v in p],
                })

            if min_d < b_min_clr:
                b_min_clr = min_d
                b_min_clr_info = f"F{f}:{min_obj}"

            # D. Velocidad y tasa angular
            vel = 0.0
            ang_rate = 0.0
            in_pause = any(pws + 2 <= f <= pwe - 2 for pws, pwe, _ in pause_windows)
            if not is_cut and prev_p is not None and prev_f is not None:
                dt = (f - prev_f) / fps
                if dt > 1e-6:
                    vel = (p - prev_p).length / dt
                    ang_rate = math.degrees(prev_fwd.angle(fwd, 0.0)) / dt
                    b_max_v = max(b_max_v, vel)
                    b_max_w = max(b_max_w, ang_rate)
                    if kind == "int":
                        if in_pause and vel > 0.151:
                            velocity_violations.append({"block": bname, "frame": f, "vel": round(vel, 3), "lim": 0.15, "ctx": "pause"})
                        elif in_door_win and not in_pause and vel > 0.651:
                            velocity_violations.append({"block": bname, "frame": f, "vel": round(vel, 3), "lim": 0.65, "ctx": "door"})
                        elif not in_pause and vel > 1.601:
                            velocity_violations.append({"block": bname, "frame": f, "vel": round(vel, 3), "lim": 1.60, "ctx": "corridor"})
                    if ang_rate > 38.01:
                        angular_violations.append({"block": bname, "frame": f, "deg_s": round(ang_rate, 2), "lim": 38.0})

            frame_stats[f] = {
                "block": bname, "zone": zone, "spp": int(b["tier_spp"]),
                "vel": round(vel, 2), "clr": round(min_d, 2),
                "state": "PAUSA" if any(pws <= f <= pwe for pws, pwe, _ in pause_windows) else "TRANSITO",
            }
            prev_f, prev_p, prev_fwd = f, p, fwd

        # Verificar pausas del bloque (usando F-curves)
        for p in b.get("pauses", []):
            ps, pe = int(p["start"]), int(p["end"])
            dur_s = (pe - ps + 1) / fps
            p0 = Vector(_eval_fcurve_vec(cam_ob, "location", ps, cam_ob.location))
            p1 = Vector(_eval_fcurve_vec(cam_ob, "location", pe, cam_ob.location))
            drift_m = (p1 - p0).length
            req_dur = 1.75 if p["label"] == "TWR Modo Real" else 2.50
            max_pv = max((frame_stats[k]["vel"] for k in range(ps + 2, pe - 1) if k in frame_stats), default=0.0)
            ok_p = (dur_s >= req_dur - 1e-3) and (drift_m >= 0.06 if p["label"] == "TWR Modo Real" else drift_m >= 0.10) and (max_pv < 0.20)
            pause_checks.append({
                "block": bname, "label": p["label"], "frames": [ps, pe],
                "duration_s": round(dur_s, 2), "drift_m": round(drift_m, 3),
                "max_vel_m_s": round(max_pv, 3), "ok": ok_p,
            })

        # Spot-check real con depsgraph en los cruces de puerta del bloque (confirma 0 desalineacion)
        if b.get("door_crossings"):
            apply_zone_vl(bpy, scene, sec_mod, zone, preserve_anim_vis=True)
            for d in b["door_crossings"]:
                df = int(d["frame"])
                scene.frame_set(df)
                deps = bpy.context.evaluated_depsgraph_get()
                mw = cam_ob.matrix_world
                pw = mw.translation.copy()
                fw = (mw.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
                hit_l, loc_l, _nl, obj_l = _ray_cast_solid(scene, deps, pw, fw, 0.45)
                depsgraph_checks += 1
                if hit_l:
                    los_blocks.append({"block": bname, "frame": df, "obj": f"DEPS:{obj_l.name}", "dist_m": round((loc_l - pw).length, 3)})

        bs = {
            "name": bname, "zone": zone, "tier_spp": int(b["tier_spp"]),
            "frames": [f_s, f_e], "sampled": len(frames),
            "min_clearance_m": round(b_min_clr, 3) if b_min_clr < 90 else None,
            "min_clearance_at": b_min_clr_info,
            "max_vel_m_s": round(b_max_v, 3), "max_ang_deg_s": round(b_max_w, 2),
        }
        block_summaries.append(bs)
        print(f"  [AUD] {bname:32s} min_clr={bs['min_clearance_m']} ({b_min_clr_info}) max_v={bs['max_vel_m_s']} max_w={bs['max_ang_deg_s']}", flush=True)

    missing_pauses = [pc for pc in pause_checks if not pc["ok"]]
    passed = (
        continuity_ok
        and len(hidden_doors) == 0
        and len(seg_collisions) == 0
        and len(los_blocks) == 0
        and len(clearance_violations) == 0
        and len(velocity_violations) == 0
        and len(angular_violations) == 0
        and len(missing_pauses) == 0
    )
    report = {
        "status": "PASS" if passed else "FAIL",
        "elapsed_s": round(time.time() - t0, 1),
        "method": "exact_BVHTree_plus_fcurves_plus_depsgraph_door_spotcheck",
        "depsgraph_door_spotchecks": depsgraph_checks,
        "continuity_ok": continuity_ok,
        "hidden_doors_count": len(hidden_doors),
        "hidden_doors": hidden_doors[:20],
        "segment_collisions": len(seg_collisions),
        "segment_collision_samples": seg_collisions[:25],
        "los_blocks": len(los_blocks),
        "los_block_samples": los_blocks[:25],
        "clearance_violations": len(clearance_violations),
        "clearance_violation_samples": clearance_violations[:40],
        "velocity_violations": len(velocity_violations),
        "velocity_violation_samples": velocity_violations[:25],
        "angular_violations": len(angular_violations),
        "angular_violation_samples": angular_violations[:25],
        "missing_pauses": missing_pauses,
        "pause_checks": pause_checks,
        "blocks": block_summaries,
    }
    rep_p = out_dir / "auditoria_ruta_30fps.json"
    rep_p.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "_frame_stats.json").write_text(json.dumps({str(k): v for k, v in frame_stats.items()}), encoding="utf-8")
    print(
        f"[VAL30] AUDITORIA: {report['status']} ({report['elapsed_s']}s) | seg={report['segment_collisions']} | "
        f"los={report['los_blocks']} | clr={report['clearance_violations']} | "
        f"vel={report['velocity_violations']} | ang={report['angular_violations']} | "
        f"pauses_fail={len(missing_pauses)} | hidden_doors={len(hidden_doors)} | deps_checks={depsgraph_checks}",
        flush=True,
    )
    return report, frame_stats


def _setup_cycles_cpu(scene, res_x: int, res_y: int, spp: int, denoise: bool, max_bounces: int = 8) -> None:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(spp)
    scene.cycles.use_adaptive_sampling = (spp >= 8)
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.use_denoising = bool(denoise)
    if denoise:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = int(max_bounces)
    scene.cycles.diffuse_bounces = min(4, max_bounces)
    scene.cycles.glossy_bounces = min(4, max_bounces)
    scene.cycles.transparent_max_bounces = 8 if max_bounces > 0 else 0
    scene.cycles.transmission_bounces = 4 if max_bounces > 0 else 0
    scene.render.resolution_x = int(res_x)
    scene.render.resolution_y = int(res_y)
    scene.render.resolution_percentage = 100
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = 0
    scene.render.simplify_subdivision_render = 0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    if "AgX" in [it.identifier for it in scene.view_settings.bl_rna.properties["view_transform"].enum_items]:
        scene.view_settings.view_transform = "AgX"
    else:
        scene.view_settings.view_transform = "Filmic"
        scene.view_settings.look = "Medium High Contrast"


def _make_clay_mat(bpy):
    name = "_VAL30_Clay_MatCap"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = (0.42, -0.52, 0.74)
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -1.0
    mr.inputs["From Max"].default_value = 1.0
    mr.inputs["To Min"].default_value = 0.28
    mr.inputs["To Max"].default_value = 0.92
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 2
    ao.inputs["Distance"].default_value = 1.2
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(geo.outputs["Normal"], dot.inputs[0])
    nt.links.new(dot.outputs["Value"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], mul.inputs[0])
    nt.links.new(ao.outputs["AO"], mul.inputs[1])
    nt.links.new(mul.outputs["Value"], em.inputs["Color"])
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def _probe_workbench_subprocess(blend_path: Path, out_dir: Path) -> bool:
    """Prueba 1 frame Workbench en subproceso aislado para no tumbar el proceso principal si Intel HD crashea."""
    probe_png = out_dir / "_wb_probe.png"
    py = (
        "import bpy; s=bpy.context.scene; s.render.engine='BLENDER_WORKBENCH'; "
        "s.render.resolution_x=480; s.render.resolution_y=270; "
        f"s.render.filepath=r'{probe_png}'; s.frame_set(1); bpy.ops.render.render(write_still=True)"
    )
    blender_exe = bpy_exe_path()
    try:
        res = subprocess.run(
            [blender_exe, "-b", "--factory-startup", str(blend_path), "--python-expr", py],
            capture_output=True, text=True, timeout=45,
        )
        ok = res.returncode == 0 and probe_png.is_file() and probe_png.stat().st_size > 1500
    except Exception:
        ok = False
    probe_png.unlink(missing_ok=True)
    return ok


def bpy_exe_path() -> str:
    import bpy
    return bpy.app.binary_path


def _find_pil_and_font():
    # Blender 3.6 python puede no traer Pillow; intentar import y fallback al python del sistema
    try:
        from PIL import Image, ImageDraw, ImageFont
        return Image, ImageDraw, ImageFont
    except ImportError:
        return None, None, None


def _render_frame_to_tmp(scene, out_path: Path) -> None:
    scene.render.filepath = str(out_path)
    import bpy
    bpy.ops.render.render(write_still=True)


def run_stills(bpy, scene, sec_mod, meta: dict[str, Any], out_dir: Path, spp: int) -> list[str]:
    print(f"[VAL30] === 5 STILLS CYCLES CPU ({spp} spp, 1280x720, OIDN) ===", flush=True)
    _setup_cycles_cpu(scene, 1280, 720, spp=spp, denoise=True, max_bounces=8)
    for vl in scene.view_layers:
        vl.material_override = None

    pause_idx = {}
    for b in meta["blocks"]:
        for p in b.get("pauses", []):
            pause_idx[p["label"]] = (b, p)

    saved = []
    for label, fname, exp in STILL_MAP:
        item = pause_idx.get(label)
        if item is None:
            print(f"[VAL30] WARN still pause missing: {label}", flush=True)
            continue
        b, p = item
        apply_zone_vl(bpy, scene, sec_mod, b["zone"], preserve_anim_vis=True)
        scene.camera = bpy.data.objects[b["camera"]]
        scene.view_settings.exposure = float(exp)
        f = int(p["mid_frame"])
        scene.frame_set(f)
        out_p = out_dir / fname
        t0 = time.time()
        _render_frame_to_tmp(scene, out_p)
        print(f"  [STILL] {fname} (F{f}, {b['zone']}, exp={exp}) -> {time.time() - t0:.1f}s", flush=True)
        saved.append(str(out_p))
    return saved


def run_contact_sheet(bpy, scene, sec_mod, meta: dict[str, Any], out_dir: Path) -> str | None:
    print("[VAL30] === HOJA DE CONTACTO (PAUSAS + NUEVOS CRUCES DE PUERTA) ===", flush=True)
    _setup_cycles_cpu(scene, 640, 360, spp=8, denoise=True, max_bounces=4)
    for vl in scene.view_layers:
        vl.material_override = None

    tiles = []
    for b in meta["blocks"]:
        for p in b.get("pauses", []):
            lbl = f"F{p['mid_frame']} {p['label']} ({b['tier_spp']}spp)"
            tiles.append((b, int(p["mid_frame"]), lbl, 0.12 if b["kind"] == "int" else -0.22))
        for d in b.get("door_crossings", []):
            if d.get("is_new_door"):
                lbl = f"F{d['frame']} CRUCE: {d['label']}"
                tiles.append((b, int(d["frame"]), lbl, 0.12))

    tmp_dir = out_dir / "_cs_tiles"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    prev_pd = bool(scene.render.use_persistent_data)
    prev_tl = str(scene.cycles.texture_limit_render)
    scene.render.use_persistent_data = True
    scene.cycles.texture_limit_render = "1024"
    cur_zone = None
    try:
        # Ordenar por bloque para minimizar cambios de View Layer
        for idx, (b, f, lbl, exp) in enumerate(tiles):
            if b["zone"] != cur_zone:
                apply_zone_vl(bpy, scene, sec_mod, b["zone"], preserve_anim_vis=True)
                cur_zone = b["zone"]
            scene.camera = bpy.data.objects[b["camera"]]
            scene.view_settings.exposure = float(exp)
            scene.frame_set(f)
            tp = tmp_dir / f"tile_{idx:02d}.png"
            _render_frame_to_tmp(scene, tp)
            manifest.append({"path": str(tp), "label": lbl})
            print(f"  [CS] {idx+1}/{len(tiles)} {lbl}", flush=True)
    finally:
        scene.render.use_persistent_data = prev_pd
        scene.cycles.texture_limit_render = prev_tl

    cs_out = out_dir / "contact_sheet_pausas_y_umbrales.png"
    man_p = tmp_dir / "manifest.json"
    man_p.write_text(json.dumps({"out": str(cs_out), "tiles": manifest}, indent=2), encoding="utf-8")

    # Ensamblar con python del sistema (tiene Pillow)
    helper = (
        "import json, math; from PIL import Image, ImageDraw, ImageFont; "
        f"d=json.load(open(r'{man_p}', encoding='utf-8')); "
        "ts=d['tiles']; cols=4; rows=math.ceil(len(ts)/cols); tw,th,pad,hh=480,270,8,44; "
        "cv=Image.new('RGB',(cols*tw+(cols+1)*pad, hh+rows*th+(rows+1)*pad),(12,18,30)); "
        "dr=ImageDraw.Draw(cv); "
        "ft=ImageFont.load_default(); "
        "dr.text((12,14), 'IUAC 30 FPS — Pausas de Recinto + Cruces de Puertas Nuevas', fill=(240,246,255), font=ft); "
        "\nfor i,t in enumerate(ts):\n"
        "  r,c=divmod(i,cols); x0=pad+c*(tw+pad); y0=hh+pad+r*(th+pad)\n"
        "  im=Image.open(t['path']).convert('RGB').resize((tw,th))\n"
        "  cv.paste(im,(x0,y0))\n"
        "  dr.rectangle([x0,y0,x0+tw,y0+20], fill=(8,14,26))\n"
        "  dr.text((x0+6,y0+4), t['label'][:62], fill=(250,204,21), font=ft)\n"
        "cv.save(d['out'], format='PNG')"
    )
    subprocess.run(["python", "-c", helper], check=True)
    shutil.rmtree(tmp_dir, ignore_errors=True)
    print(f"[VAL30] Contact sheet -> {cs_out} ({len(manifest)} tiles)", flush=True)
    return str(cs_out)


def run_playblast(
    bpy, scene, sec_mod, blend_path: Path, meta: dict[str, Any],
    frame_stats: dict[int, dict[str, Any]], out_dir: Path, force_step: int = 0
) -> str:
    print("[VAL30] === PLAYBLAST 30 FPS CON HUD (960x540) ===", flush=True)
    use_wb = _probe_workbench_subprocess(blend_path, out_dir)
    print(f"[VAL30] Workbench headless probe: {'OK' if use_wb else 'FAIL -> fallback Cycles CPU clay'}", flush=True)

    pb_frames_dir = out_dir / "_pb_raw"
    pb_frames_dir.mkdir(parents=True, exist_ok=True)
    blocks = meta["blocks"]
    frame_end = int(meta["frame_end"])
    fps = int(meta["fps"])

    prev_pd = bool(scene.render.use_persistent_data)
    prev_tl = str(scene.cycles.texture_limit_render)
    prev_un = bool(scene.use_nodes)
    scene.render.use_persistent_data = True
    scene.use_nodes = False
    rendered_map: list[tuple[int, str]] = []
    try:
        if use_wb:
            scene.render.engine = "BLENDER_WORKBENCH"
            scene.render.resolution_x = 960
            scene.render.resolution_y = 540
            scene.render.resolution_percentage = 100
            scene.render.image_settings.file_format = "PNG"
            scene.render.image_settings.color_mode = "RGB"
            step = force_step if force_step > 0 else 2
        else:
            clay = _make_clay_mat(bpy)
            _setup_cycles_cpu(scene, 480, 270, spp=1, denoise=False, max_bounces=0)
            scene.cycles.texture_limit_render = "256"
            scene.view_settings.view_transform = "Raw"
            scene.view_settings.exposure = 0.0
            for vl in scene.view_layers:
                vl.material_override = clay
            # Benchmark 3 frames
            b0 = blocks[min(2, len(blocks) - 1)]
            apply_zone_vl(bpy, scene, sec_mod, b0["zone"], preserve_anim_vis=True)
            scene.use_nodes = False
            scene.camera = bpy.data.objects[b0["camera"]]
            tb0 = time.time()
            for k in range(3):
                scene.frame_set(int(b0["start"]) + k)
                _render_frame_to_tmp(scene, pb_frames_dir / "_bm.png")
            spf = (time.time() - tb0) / 3.0
            (pb_frames_dir / "_bm.png").unlink(missing_ok=True)
            if force_step > 0:
                step = force_step
            else:
                # Apuntar a <= ~6 min de playblast local
                step = max(3, int(math.ceil((frame_end * spf) / 360.0)))
                step = min(step, 30)
            print(f"[VAL30] Clay benchmark: {spf:.2f} s/f -> step={step} (est {frame_end / step * spf:.0f} s)", flush=True)

        # Render frames en disco temporal
        sample_frames = sorted(set(list(range(1, frame_end + 1, step)) + [frame_end]))
        # Asegurar que el primer frame de cada bloque exista
        for b in blocks:
            sample_frames.append(int(b["start"]))
        sample_frames = sorted(set(sample_frames))

        t_pb = time.time()
        cur_zone = None
        b_idx = 0
        for idx, f in enumerate(sample_frames):
            while b_idx + 1 < len(blocks) and f > int(blocks[b_idx]["end"]):
                b_idx += 1
            b = blocks[b_idx]
            if b["zone"] != cur_zone:
                apply_zone_vl(bpy, scene, sec_mod, b["zone"], preserve_anim_vis=True)
                scene.use_nodes = False
                cur_zone = b["zone"]
                if not use_wb:
                    bpy.context.window.view_layer.material_override = bpy.data.materials["_VAL30_Clay_MatCap"]
            scene.camera = bpy.data.objects[b["camera"]]
            scene.frame_set(f)
            out_f = pb_frames_dir / f"f_{f:05d}.png"
            _render_frame_to_tmp(scene, out_f)
            rendered_map.append((f, str(out_f)))
            if (idx + 1) % 60 == 0 or idx + 1 == len(sample_frames):
                print(f"  [PB] {idx+1}/{len(sample_frames)} frames ({time.time() - t_pb:.1f}s)", flush=True)
    finally:
        for vl in scene.view_layers:
            vl.material_override = None
        scene.use_nodes = prev_un
        scene.cycles.texture_limit_render = prev_tl
        scene.render.use_persistent_data = prev_pd

    # Construir MP4 30.000 fps exactos con HUD actualizado en CADA frame 1..frame_end via Python del sistema + ffmpeg
    mp4_out = out_dir / "playblast_recorrido_continuo_30fps.mp4"
    hud_meta = {
        "frame_end": frame_end,
        "fps": fps,
        "mp4_out": str(mp4_out),
        "rendered": rendered_map,
        "blocks": [
            {
                "name": b["name"], "zone": b["zone"], "spp": int(b["tier_spp"]),
                "start": int(b["start"]), "end": int(b["end"]),
                "pauses": [(int(p["start"]), int(p["end"])) for p in b.get("pauses", [])],
            }
            for b in blocks
        ],
        "frame_stats": {str(k): v for k, v in frame_stats.items()},
    }
    hud_json = pb_frames_dir / "hud_meta.json"
    hud_json.write_text(json.dumps(hud_meta), encoding="utf-8")

    mux_script = out_dir / "_mux_pb.py"
    mux_script.write_text(
        r'''
import json, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
fe = int(cfg["frame_end"])
fps = int(cfg["fps"])
mp4_out = cfg["mp4_out"]
rendered = cfg["rendered"]
blocks = cfg["blocks"]
fstats = cfg["frame_stats"]

try:
    font = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 15)
except Exception:
    font = ImageFont.load_default()

cmd = [
    "ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
    "-s", "960x540", "-r", str(fps), "-i", "-",
    "-c:v", "libx264", "-preset", "fast", "-crf", "22",
    "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4_out
]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

r_idx = 0
last_img = None
last_path = None
b_idx = 0
last_vel = 0.0
last_clr = 0.0

for f in range(1, fe + 1):
    while r_idx + 1 < len(rendered) and rendered[r_idx + 1][0] <= f:
        r_idx += 1
    rf, rp = rendered[r_idx]
    if rp != last_path:
        with Image.open(rp).convert("RGB") as im:
            last_img = im.resize((960, 540), Image.Resampling.BILINEAR)
        last_path = rp
    while b_idx + 1 < len(blocks) and f > blocks[b_idx]["end"]:
        b_idx += 1
    b = blocks[b_idx]
    st = fstats.get(str(f))
    if st is not None:
        last_vel = float(st["vel"])
        last_clr = float(st["clr"])
        mode = st["state"]
    else:
        mode = "PAUSA" if any(ps <= f <= pe for ps, pe in b["pauses"]) else "TRANSITO"
    sec = (f - 1) / float(fps)
    mm = int(sec // 60)
    ss = sec - 60 * mm
    hud = (
        f"F{f:05d}/{fe} | {mm:02d}:{ss:05.2f} | {b['name'][:22]} | {b['zone']} | "
        f"{b['spp']} spp | {last_vel:4.2f} m/s | {mode:8s} | clr={last_clr:4.2f}m"
    )
    frame_im = last_img.copy()
    dr = ImageDraw.Draw(frame_im)
    dr.rectangle([0, 0, 960, 28], fill=(8, 12, 22))
    col_txt = (120, 255, 160) if mode == "PAUSA" else (248, 220, 110)
    dr.text((10, 6), hud, fill=col_txt, font=font)
    proc.stdin.write(frame_im.tobytes())

proc.stdin.close()
rc = proc.wait()
if rc != 0:
    raise SystemExit(rc)
print(f"[MUX_PB] OK -> {mp4_out}")
''',
        encoding="utf-8",
    )
    subprocess.run(["python", str(mux_script), str(hud_json)], check=True)
    mux_script.unlink(missing_ok=True)
    shutil.rmtree(pb_frames_dir, ignore_errors=True)
    print(f"[VAL30] Playblast -> {mp4_out}", flush=True)
    return str(mp4_out)


def main() -> int:
    import bpy

    args = parse_args()
    do_all = not (args.audit or args.playblast or args.contact_sheet or args.stills)
    do_audit = do_all or args.audit
    do_pb = do_all or args.playblast
    do_cs = do_all or args.contact_sheet
    do_st = do_all or args.stills

    blend_p = Path(args.blend).resolve()
    meta_p = Path(args.meta).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    meta = json.loads(meta_p.read_text(encoding="utf-8"))
    bpy.ops.wm.open_mainfile(filepath=str(blend_p))
    scene = bpy.context.scene
    sec_mod = _load_sectores_mod()

    frame_stats: dict[int, dict[str, Any]] = {}
    if do_audit:
        rep, frame_stats = run_audit(bpy, scene, sec_mod, meta, out_dir)
    elif do_pb:
        fs_p = out_dir / "_frame_stats.json"
        if fs_p.is_file():
            raw_fs = json.loads(fs_p.read_text(encoding="utf-8"))
            frame_stats = {int(k): v for k, v in raw_fs.items()}
    if do_st:
        run_stills(bpy, scene, sec_mod, meta, out_dir, spp=int(args.stills_spp))
    if do_cs:
        run_contact_sheet(bpy, scene, sec_mod, meta, out_dir)
    if do_pb:
        run_playblast(bpy, scene, sec_mod, blend_p, meta, frame_stats, out_dir, force_step=int(args.playblast_step))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
