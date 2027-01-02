#!/usr/bin/env python3
"""
scripts/video/construir_recorrido_continuo_30fps.py

FASE 0 + FASE 1 — Construye `11_MAESTRO_VIDEO_CONTINUO_30FPS.blend`
(ESTRICTAMENTE separado y de solo lectura respecto a los maestros protegidos)
y exporta `renders/trabajo/qa_video_30fps_local/video_continuo_30fps_meta.json`.

Caracteristicas:
  - Fuente (solo lectura): `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_6_SB2_POLISH.blend`
  - Destino (separado): `escenas/trabajo/00_realismo/11_MAESTRO_VIDEO_CONTINUO_30FPS.blend`
  - FPS: 30 exactos, 1280x720, duracion objetivo 8,550..9,900 frames (4m45s..5m30s)
  - CERO hojas de puerta ocultas con `hide_render`: todas las puertas atravesadas
    rotan sobre su `EMPTY` de bisagra (incl. creacion de `Hinge_PA2_Jef` y conversion
    `QUATERNION -> XYZ` preservando orientacion en puertas PB).
  - Transicion TWR (persianas blackout motorizadas + 3 proyectores Epson EB-810E
    con haces volumetricos + rampa ALR + luces) remapeada a B07A/B07B/B07C.
  - Trayectoria continua por longitud de arco con esquinas suavizadas (sin overshoot
    hacia muros), ease-in/ease-out quintico C2 (0.8 s) y pausas reales (2.5-4.0 s)
    con micro-deriva suave (0.16-0.32 m, nunca fotogramas congelados) + paneo.
  - Bloques 100% mono-zona y mono-tier (`dark_interior: bool`) para Cola T4
    (`256 spp / chunk=20` general, `512 spp / chunk=10` interiores oscuros).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import safe_save_blend

SRC_BLEND_DEFAULT = REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L10_6_SB2_POLISH.blend"
OUT_BLEND_DEFAULT = REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "11_MAESTRO_VIDEO_CONTINUO_30FPS.blend"
META_JSON_DEFAULT = REPO_ROOT / "renders" / "trabajo" / "qa_video_30fps_local" / "video_continuo_30fps_meta.json"

PROTECTED_PATHS = (
    REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend",
    REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L10_5_GN_Y_GALPONES.blend",
    REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L10_6_SB2_POLISH.blend",
    REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "releases" / "CURRENT.json",
)

COL_VID_ROOT = "VIDEO_Continuo_30fps_Camaras"
FPS = 30
RES_X = 1280
RES_Y = 720
EASE_FRAMES = 24  # 0.8 s ease-in / ease-out around pauses

# Bloque -> (zone, kind, dark_interior, tier_spp, chunk_frames)
BLOCK_META: dict[str, dict[str, Any]] = {
    "B01_Exterior_Day":               {"zone": "exterior_day",    "kind": "ext", "dark_interior": False, "tier_spp": 256, "chunk_frames": 20},
    "B02_Escalera_Curva_FPV":         {"zone": "staircase_fpv",   "kind": "int", "dark_interior": False, "tier_spp": 256, "chunk_frames": 20},
    "B03_Planta_Alta_Completo":       {"zone": "planta_alta",     "kind": "int", "dark_interior": False, "tier_spp": 256, "chunk_frames": 20},
    "B04A_PB_Recepcion_y_Coord":      {"zone": "pb_02b",          "kind": "int", "dark_interior": False, "tier_spp": 256, "chunk_frames": 20},
    "B04B_PB_Direccion_Academica":    {"zone": "pb_02b",          "kind": "int", "dark_interior": True,  "tier_spp": 512, "chunk_frames": 10},
    "B04C_PB_India_y_Mike":           {"zone": "pb_02b",          "kind": "int", "dark_interior": False, "tier_spp": 256, "chunk_frames": 20},
    "B04D_PB_Taller_Kilo":            {"zone": "pb_02b",          "kind": "int", "dark_interior": True,  "tier_spp": 512, "chunk_frames": 10},
    "B05A_Dron_Kilo_PasilloPB":       {"zone": "pb_02b",          "kind": "int", "dark_interior": False, "tier_spp": 256, "chunk_frames": 20},
    "B05B_Dron_Recepcion_Portico":    {"zone": "pb_02b_extview",  "kind": "int", "dark_interior": False, "tier_spp": 256, "chunk_frames": 20},
    "B05C_Dron_Portal_EscaleraCurva": {"zone": "staircase_fpv",   "kind": "int", "dark_interior": False, "tier_spp": 256, "chunk_frames": 20},
    "B05D_Dron_Pasillo12_OjoDeBuey":  {"zone": "planta_alta",     "kind": "int", "dark_interior": False, "tier_spp": 256, "chunk_frames": 20},
    "B05E_Dron_RejaRoja_UmbralAPP":   {"zone": "app_m5",          "kind": "int", "dark_interior": True,  "tier_spp": 512, "chunk_frames": 10},
    "B06_Simulador_APP":              {"zone": "app_m5",          "kind": "int", "dark_interior": True,  "tier_spp": 512, "chunk_frames": 10},
    "B07A_TWR_Transicion":            {"zone": "twr_transition",  "kind": "int", "dark_interior": True,  "tier_spp": 512, "chunk_frames": 10},
    "B07B_TWR_Simulador_360":         {"zone": "twr_sim",         "kind": "int", "dark_interior": True,  "tier_spp": 512, "chunk_frames": 10},
    "B07C_TWR_Salida_Balconcillo":    {"zone": "twr_real_golden", "kind": "int", "dark_interior": True,  "tier_spp": 512, "chunk_frames": 10},
    "B08_Cierre_Aereo_Golden":        {"zone": "exterior_golden", "kind": "ext", "dark_interior": False, "tier_spp": 256, "chunk_frames": 20},
}


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Build 11_MAESTRO_VIDEO_CONTINUO_30FPS.blend + meta JSON.")
    ap.add_argument("--input", default=str(SRC_BLEND_DEFAULT))
    ap.add_argument("--output", default=str(OUT_BLEND_DEFAULT))
    ap.add_argument("--meta-json", default=str(META_JSON_DEFAULT))
    return ap.parse_args(argv)


def _clear_old_video_col(bpy, scene) -> None:
    old = bpy.data.collections.get(COL_VID_ROOT)
    if old is not None:
        for o in list(old.all_objects):
            bpy.data.objects.remove(o, do_unlink=True)
        def _del(c):
            for ch in list(c.children):
                _del(ch)
            bpy.data.collections.remove(c)
        _del(old)
    scene.timeline_markers.clear()


def _make_video_col(bpy, scene):
    parent = bpy.data.collections.get("SEC_08_Iluminacion_Global_y_Camaras") or scene.collection
    col = bpy.data.collections.new(COL_VID_ROOT)
    parent.children.link(col)
    return col


def _set_interp_obj(obj, data_path_substr: str, interp: str, handle: str | None = None) -> None:
    ad = getattr(obj, "animation_data", None)
    if not ad or not ad.action:
        return
    for fc in ad.action.fcurves:
        if data_path_substr in fc.data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = interp
                if handle is not None and interp == "BEZIER":
                    kp.handle_left_type = handle
                    kp.handle_right_type = handle


def _set_interp_data(db, data_path_substr: str, interp: str) -> None:
    ad = getattr(db, "animation_data", None)
    if not ad or not ad.action:
        return
    for fc in ad.action.fcurves:
        if data_path_substr in fc.data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = interp


def _key_visibility(obj, schedule: list[tuple[int, bool]]) -> None:
    dedup = {}
    for f, h in schedule:
        dedup[int(f)] = bool(h)
    for f, hidden in sorted(dedup.items()):
        obj.hide_viewport = hidden
        obj.hide_render = hidden
        obj.keyframe_insert(data_path="hide_viewport", frame=f)
        obj.keyframe_insert(data_path="hide_render", frame=f)
    _set_interp_obj(obj, "hide_viewport", "CONSTANT")
    _set_interp_obj(obj, "hide_render", "CONSTANT")


def ensure_xyz_euler(ob) -> float:
    """Convierte rotation_mode QUATERNION/etc. a XYZ preservando rotacion actual; devuelve rz_deg."""
    if ob.rotation_mode != "XYZ":
        if ob.rotation_mode == "QUATERNION":
            eul = ob.rotation_quaternion.to_euler("XYZ")
        else:
            eul = ob.rotation_euler.to_matrix().to_euler("XYZ")
        ob.rotation_mode = "XYZ"
        ob.rotation_euler = eul
    return math.degrees(ob.rotation_euler.z)


def _clear_rot_z_anim(ob) -> None:
    ad = getattr(ob, "animation_data", None)
    if not ad or not ad.action:
        return
    for fc in list(ad.action.fcurves):
        if fc.data_path == "rotation_euler" and fc.array_index == 2:
            ad.action.fcurves.remove(fc)


def _key_door_rz(ob, keys_deg: list[tuple[int, float]]) -> None:
    ensure_xyz_euler(ob)
    _clear_rot_z_anim(ob)
    for f, deg in sorted(keys_deg, key=lambda x: x[0]):
        ob.rotation_euler.z = math.radians(float(deg))
        ob.keyframe_insert(data_path="rotation_euler", index=2, frame=int(f))
    _set_interp_obj(ob, "rotation_euler", "BEZIER", "AUTO_CLAMPED")


def _box_in_root(ob, R_inv):
    from mathutils import Vector
    pts = [R_inv @ (ob.matrix_world @ Vector(c)) for c in ob.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def _ensure_hinge_pasab_acceso(bpy, root) -> dict[str, Any]:
    """Crea Hinge_PasAB_AccesoAB para poder cerrar suavemente la hoja tras entrar a PasAB y despejar Aula Alfa."""
    from mathutils import Matrix, Vector

    hoja = bpy.data.objects.get("PasAB_Puerta_AccesoAB_Hoja")
    if hoja is None:
        return {"created": False, "error": "missing_PasAB_Puerta_AccesoAB_Hoja"}
    hinge = bpy.data.objects.get("Hinge_PasAB_AccesoAB")
    child_names = [
        "PasAB_Puerta_AccesoAB_Hoja",
        "PasAB_Puerta_AccesoAB_Cartel",
        "PasAB_Puerta_AccesoAB_Manija_A",
        "PasAB_Puerta_AccesoAB_Manija_B",
    ]
    if hinge is None:
        col = hoja.users_collection[0] if hoja.users_collection else bpy.data.collections.get("M1_PA_Planta_Alta_Integrada")
        hinge = bpy.data.objects.new("Hinge_PasAB_AccesoAB", None)
        hinge.empty_display_type = "ARROWS"
        hinge.empty_display_size = 0.25
        col.objects.link(hinge)
        hinge.parent = root
        hinge.matrix_parent_inverse = Matrix.Identity(4)
        hinge.location = Vector((-14.430, 2.580, 4.467))
        hinge.rotation_mode = "XYZ"
        hinge.rotation_euler = (0.0, 0.0, 0.0)
        hinge.scale = (1.0, 1.0, 1.0)
        bpy.context.view_layer.update()
        parented = []
        max_drift = 0.0
        for nm in child_names:
            ch = bpy.data.objects.get(nm)
            if ch is None:
                continue
            mw_before = ch.matrix_world.copy()
            ch.parent = hinge
            ch.matrix_parent_inverse = hinge.matrix_world.inverted_safe() @ mw_before
            ch.matrix_basis = Matrix.Identity(4)
            bpy.context.view_layer.update()
            max_drift = max(max_drift, (ch.matrix_world.translation - mw_before.translation).length)
            parented.append(nm)
        hinge["iuac_door_rig"] = True
        hinge["door_id"] = "pasab_acceso_ab"
        hinge["door_closed_rot_z_deg"] = 82.0
        hinge["door_open_rot_z_deg"] = 0.0
        return {"created": True, "hinge": hinge.name, "children": parented, "max_drift_mm": round(max_drift * 1000.0, 4)}
    ensure_xyz_euler(hinge)
    return {"created": False, "hinge": hinge.name, "children": [c.name for c in hinge.children]}


def _ensure_hinge_pa2_jef(bpy, root, R, R_inv) -> dict[str, Any]:
    """Crea Hinge_PA2_Jef (si no existe) emparentando hoja y herrajes sin deriva."""
    from mathutils import Matrix, Vector

    hoja = bpy.data.objects.get("PA2_Jef_Puerta_Entrada_Hoja")
    if hoja is None:
        return {"created": False, "error": "missing_PA2_Jef_Puerta_Entrada_Hoja"}

    hinge = bpy.data.objects.get("Hinge_PA2_Jef")
    child_names = [
        "PA2_Jef_Puerta_Entrada_Hoja",
        "PA2_Jef_Puerta_Entrada_Manija_A",
        "PA2_Jef_Puerta_Entrada_Manija_B",
        "PA2_Jef_Puerta_Entrada_Rejilla",
    ]
    if hinge is None:
        col = hoja.users_collection[0] if hoja.users_collection else bpy.data.collections.get("M1_PA_Planta_Alta_Integrada")
        hinge = bpy.data.objects.new("Hinge_PA2_Jef", None)
        hinge.empty_display_type = "ARROWS"
        hinge.empty_display_size = 0.25
        col.objects.link(hinge)
        hinge.parent = root
        hinge.matrix_parent_inverse = Matrix.Identity(4)
        hinge.location = Vector((-25.020, 2.560, 4.467))
        hinge.rotation_mode = "XYZ"
        hinge.rotation_euler = (0.0, 0.0, 0.0)
        hinge.scale = (1.0, 1.0, 1.0)
        bpy.context.view_layer.update()

        max_drift = 0.0
        parented = []
        for nm in child_names:
            ch = bpy.data.objects.get(nm)
            if ch is None:
                continue
            mw_before = ch.matrix_world.copy()
            ch.parent = hinge
            ch.matrix_parent_inverse = hinge.matrix_world.inverted_safe() @ mw_before
            ch.matrix_basis = Matrix.Identity(4)
            bpy.context.view_layer.update()
            drift = (ch.matrix_world.translation - mw_before.translation).length
            max_drift = max(max_drift, drift)
            parented.append(nm)
        hinge["iuac_door_rig"] = True
        hinge["door_id"] = "pa2_jef_entrada"
        hinge["door_closed_rot_z_deg"] = -76.0
        hinge["door_open_rot_z_deg"] = 12.0
        hinge["door_swing_dir"] = 1
        return {"created": True, "hinge": hinge.name, "children": parented, "max_drift_mm": round(max_drift * 1000.0, 4)}

    ensure_xyz_euler(hinge)
    return {"created": False, "hinge": hinge.name, "children": [c.name for c in hinge.children]}


def _pick_cub1_open_angle(bpy, R_inv) -> tuple[float, tuple[float, ...]]:
    """Prueba in-memory angulos para Puerta_w_cub1_e_0 (puerta privada PB Coord) evitando invadir X>=14.55."""
    ob = bpy.data.objects.get("Puerta_w_cub1_e_0")
    if ob is None:
        return 90.0, ()
    ensure_xyz_euler(ob)
    orig = ob.rotation_euler.z
    leaf = bpy.data.objects.get("Puerta_w_cub1_e_0_Vidrio")
    if leaf is None:
        return math.degrees(orig), ()

    best_ang = math.degrees(orig)
    best_score = -999.0
    best_box = ()
    for deg in (0.0, 90.0, 100.0, 110.0, -90.0, -100.0, 165.0, -165.0, 49.7):
        ob.rotation_euler.z = math.radians(deg)
        bpy.context.view_layer.update()
        b = _box_in_root(leaf, R_inv)
        x0, x1, y0, y1, _z0, _z1 = b
        # Preferimos que abra dentro de Coord_Priv (X <= 14.05) o pegada al tabique (X <= 14.20)
        # y despeje ampliamente el pasillo central (X >= 14.45) y el vano Y in [21.1, 21.8]
        invades_aisle = max(0.0, x1 - 14.15)
        y_clear = 0.0 if (y1 < 21.18 or y0 > 21.68) else (min(y1, 21.68) - max(y0, 21.18))
        into_priv = 1.0 if x0 < 13.85 else 0.0
        score = into_priv * 2.0 - invades_aisle * 10.0 - y_clear * 3.0
        if score > best_score:
            best_score = score
            best_ang = deg
            best_box = tuple(round(v, 3) for v in b)
    ob.rotation_euler.z = orig
    bpy.context.view_layer.update()
    return best_ang, best_box


def _ensure_proj_beam_mat(bpy):
    name = "SB_Mat_ProjBeam"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.location = (200, 0)
    mix.inputs["Fac"].default_value = 0.14
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.location = (-80, 100)
    em = nt.nodes.new("ShaderNodeEmission")
    em.location = (-80, -80)
    em.inputs["Color"].default_value = (0.55, 0.85, 1.0, 1.0)
    em.inputs["Strength"].default_value = 1.15
    nt.links.new(tr.outputs["BSDF"], mix.inputs[1])
    nt.links.new(em.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    mat.diffuse_color = (0.55, 0.86, 1.0, 0.18)
    try:
        mat.blend_method = "BLEND"
    except Exception:
        pass
    return mat


def _build_beam_pyramid(bpy, col, root, name: str, apex_local, corners_local, mat):
    import bmesh
    from mathutils import Matrix

    bm = bmesh.new()
    va = bm.verts.new(apex_local)
    vcs = [bm.verts.new(c) for c in corners_local]
    for i in range(4):
        bm.faces.new((va, vcs[i], vcs[(i + 1) % 4]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.parent = root
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.matrix_basis = Matrix.Identity(4)
    ob.visible_shadow = False
    return ob


def _rebase_blind_to_pivot(bpy, ob, root_inv, pivot_obj, z_piv_local: float, root=None) -> bool:
    from mathutils import Matrix, Vector

    if ob is None or ob.type != "MESH" or ob.data is None:
        return False
    if ob.get("sb_blind_rebased"):
        ob.parent = pivot_obj
        ob.matrix_parent_inverse = Matrix.Identity(4)
        ob.matrix_basis = Matrix.Identity(4)
        return True
    if ob.data.users > 1:
        ob.data = ob.data.copy()
    use_parent_local = (root is not None and ob.parent == root)
    mpi = ob.matrix_parent_inverse.copy() if use_parent_local else None
    mb = ob.matrix_basis.copy() if use_parent_local else None
    mw = None if use_parent_local else ob.matrix_world.copy()
    for v in ob.data.vertices:
        p_lb = (mpi @ (mb @ v.co)) if use_parent_local else (root_inv @ (mw @ v.co))
        v.co = Vector((p_lb.x, p_lb.y, p_lb.z - z_piv_local))
    ob.data.update()
    ob.parent = pivot_obj
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.matrix_basis = Matrix.Identity(4)
    ob["sb_blind_rebased"] = True
    if root is not None and len(ob.data.vertices) > 0:
        ref = bpy.data.objects.get("TWR_Cristales_Inclinados_360")
        if ref is not None and ref.type == "MESH" and len(ref.data.vertices) > 0:
            avg_v = sum((v.co.copy() for v in ob.data.vertices), Vector()) / len(ob.data.vertices)
            cur_w = root.matrix_world @ Vector((avg_v.x, avg_v.y, avg_v.z + z_piv_local))
            ref_avg = sum((v.co.copy() for v in ref.data.vertices), Vector()) / len(ref.data.vertices)
            ref_w = root.matrix_world @ ref_avg
            dist = (cur_w - ref_w).length
            assert dist < 8.0, f"Blind {ob.name} mal posicionado tras rebase: dist={dist:.2f}m"
    return True


def _unexclude_collection_branch(layer_col, target_name: str) -> bool:
    hit = (layer_col.collection.name == target_name)
    for ch in layer_col.children:
        if _unexclude_collection_branch(ch, target_name):
            hit = True
    if hit:
        layer_col.exclude = False
        layer_col.collection.hide_viewport = False
        layer_col.collection.hide_render = False
    return hit


def _setup_twr_blackout_and_projectors(
    bpy, vid_col, root, root_inv, f_trans_s: int, f_trans_e: int, f_sim_e: int
) -> dict[str, Any]:
    """Remapea dinamicamente persianas blackout + proyectores Epson + ALR + luces a B07A/B07B/B07C."""
    from mathutils import Matrix, Vector

    # Timings relativos dentro de B07A (12 s = 360 f):
    #   [f_trans_s .. +60]   (2.0 s) Modo Real
    #   [+60 .. +195]        (4.5 s) Persianas bajando (50% en +127, 100% en +195)
    #   [+196 .. f_trans_e]  (5.5 s) Proyectores Epson + haces volumetricos + rampa ALR
    #   [f_trans_e+1 .. f_sim_e]     Simulador 360 oscuro activo
    #   [f_sim_e+1 ..]               Modo Real restaurado, persianas recogidas, salida balconcillo
    f_blinds_s = f_trans_s + 60
    f_blinds_mid = f_trans_s + 127
    f_blinds_end = f_trans_s + 195
    f_proj_on = f_blinds_end + 1
    f_scr_full = min(f_trans_e - 30, f_proj_on + 90)
    f_restore = f_sim_e + 1

    for cname in ("M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL", "M2_Sim_Estado_SIMULADOR"):
        c = bpy.data.collections.get(cname)
        if c is not None:
            c.hide_viewport = False
            c.hide_render = False
    _unexclude_collection_branch(bpy.context.view_layer.layer_collection, "M2_Sim_Estado_SIMULADOR")
    bpy.context.view_layer.update()

    def _make_pivot(name: str, z_local: float):
        pv = bpy.data.objects.get(name)
        if pv is not None:
            bpy.data.objects.remove(pv, do_unlink=True)
        pv = bpy.data.objects.new(name, None)
        pv.empty_display_type = "ARROWS"
        pv.empty_display_size = 0.25
        vid_col.objects.link(pv)
        pv.parent = root
        pv.matrix_parent_inverse = Matrix.Identity(4)
        pv.location = Vector((0.0, 0.0, z_local))
        pv.rotation_euler = (0.0, 0.0, 0.0)
        pv.scale = (1.0, 1.0, 1.0)
        return pv

    piv_top = _make_pivot("SB_TWR_BlindPivot_Top", 15.812)
    piv_door = _make_pivot("SB_TWR_DoorBlindPivot", 14.945)

    curtain_names = [
        "M2_Sim_Pantalla_Oeste",
        "M2_Sim_Pantalla_Norte",
        "M2_Sim_Pantalla_Este",
        "M2_Sim_Blackout_Sur",
        "M2_Sim_Blackout_Sobrepuerta",
    ]
    rebased = []
    for nm in curtain_names:
        ob = bpy.data.objects.get(nm)
        if ob is not None and _rebase_blind_to_pivot(bpy, ob, root_inv, piv_top, 15.812, root=root):
            rebased.append(nm)
            _key_visibility(ob, [(1, True), (f_blinds_s, False), (f_restore, True)])

    door_blind = bpy.data.objects.get("M2_Sim_Estor_Puerta_Oeste")
    if door_blind is not None and _rebase_blind_to_pivot(bpy, door_blind, root_inv, piv_door, 14.945, root=root):
        rebased.append(door_blind.name)
        _key_visibility(door_blind, [(1, True), (f_blinds_s, False), (f_restore, True)])

    scale_keys = [
        (1, 0.01),
        (f_blinds_s - 1, 0.01),
        (f_blinds_s, 0.02),
        (f_blinds_mid, 0.52),
        (f_blinds_end, 1.00),
        (f_sim_e, 1.00),
        (f_restore, 0.01),
    ]
    for pv in (piv_top, piv_door):
        for f, sz in scale_keys:
            pv.scale = (1.0, 1.0, float(sz))
            pv.keyframe_insert(data_path="scale", index=2, frame=int(f))
        _set_interp_obj(pv, "scale", "BEZIER", "AUTO_CLAMPED")

    beam_mat = _ensure_proj_beam_mat(bpy)
    beam_defs = [
        (
            "SB_TWR_ProjBeam_Norte",
            Vector((-3.050, 31.725, 15.635)),
            [Vector((-4.980, 32.228, 14.208)), Vector((-1.120, 32.228, 14.208)),
             Vector((-1.120, 32.228, 15.808)), Vector((-4.980, 32.228, 15.808))],
        ),
        (
            "SB_TWR_ProjBeam_Oeste",
            Vector((-4.420, 30.730, 15.635)),
            [Vector((-4.978, 29.224, 14.208)), Vector((-4.978, 32.230, 14.208)),
             Vector((-4.978, 32.230, 15.808)), Vector((-4.978, 29.224, 15.808))],
        ),
        (
            "SB_TWR_ProjBeam_Este",
            Vector((-1.680, 30.730, 15.635)),
            [Vector((-1.122, 32.230, 14.208)), Vector((-1.122, 28.410, 14.208)),
             Vector((-1.122, 28.410, 15.808)), Vector((-1.122, 32.230, 15.808))],
        ),
    ]
    beams_created = []
    for bname, apex, corners in beam_defs:
        bo = _build_beam_pyramid(bpy, vid_col, root, bname, apex, corners, beam_mat)
        _key_visibility(bo, [(1, True), (f_proj_on, False), (f_trans_e + 1, True)])
        beams_created.append(bname)

    opt_switched = 0
    for ob in list(bpy.data.objects):
        if ob is not None and ob.name.startswith("M2_EB810E_Optica_Activa_"):
            _key_visibility(ob, [(1, True), (f_proj_on, False), (f_restore, True)])
            opt_switched += 1

    col_real = bpy.data.collections.get("M2_Sim_Estado_REAL")
    real_objs = []
    if col_real is not None:
        r_names = [o.name for o in list(col_real.objects) if o is not None] or [o.name for o in list(col_real.all_objects) if o is not None]
        for nm in r_names:
            ob = bpy.data.objects.get(nm)
            if ob is not None:
                _key_visibility(ob, [(1, False), (f_blinds_s, True), (f_restore, False)])
                real_objs.append(nm)
    desp_objs = []
    for ob in list(bpy.data.objects):
        if ob is not None and ob.name.startswith("M2_Silla_Evaluador_Desp_"):
            _key_visibility(ob, [(1, True), (f_blinds_s, False), (f_restore, True)])
            desp_objs.append(ob.name)

    scr_mats = ("M2_Sim_Pantalla_Oeste_ALR", "M2_Sim_Pantalla_Norte_ALR", "M2_Sim_Pantalla_Este_ALR")
    scr_anim = []
    for mname in scr_mats:
        mat = bpy.data.materials.get(mname)
        if mat is None or not mat.use_nodes or mat.node_tree is None:
            continue
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        bc_in = bsdf.inputs.get("Base Color")
        hsv = nt.nodes.get("SB_ScreenPowerHSV")
        if bc_in is not None and bc_in.is_linked and hsv is None:
            src_sock = bc_in.links[0].from_socket
            hsv = nt.nodes.new("ShaderNodeHueSaturation")
            hsv.name = "SB_ScreenPowerHSV"
            hsv.location = (bsdf.location.x - 180, bsdf.location.y + 120)
            nt.links.new(src_sock, hsv.inputs["Color"])
            nt.links.new(hsv.outputs["Color"], bc_in)
        if hsv is not None:
            for f, v in ((1, 0.02), (f_blinds_end, 0.02), (f_proj_on, 0.06), (f_scr_full, 1.0), (f_sim_e, 1.0), (f_restore, 0.02)):
                hsv.inputs["Value"].default_value = float(v)
                hsv.inputs["Value"].keyframe_insert(data_path="default_value", frame=int(f))
            _set_interp_data(nt, "SB_ScreenPowerHSV", "BEZIER")
        es = bsdf.inputs.get("Emission Strength")
        if es is not None and not es.is_linked:
            for f, v in ((1, 0.0), (f_blinds_end, 0.0), (f_proj_on, 0.15), (f_scr_full, 1.65), (f_sim_e, 1.65), (f_restore, 0.0)):
                es.default_value = float(v)
                es.keyframe_insert(data_path="default_value", frame=int(f))
            _set_interp_data(nt, "Emission Strength", "BEZIER")
        scr_anim.append(mname)

    led_mat = bpy.data.materials.get("LED_Techo_Cabina_TWR")
    if led_mat and led_mat.use_nodes and led_mat.node_tree:
        bsdf = next((n for n in led_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and "Emission Strength" in bsdf.inputs and not bsdf.inputs["Emission Strength"].is_linked:
            es = bsdf.inputs["Emission Strength"]
            for f, v in ((1, 2.2), (f_blinds_s - 1, 2.2), (f_proj_on, 0.15), (f_sim_e, 0.15), (f_restore, 2.2)):
                es.default_value = float(v)
                es.keyframe_insert(data_path="default_value", frame=int(f))
            _set_interp_data(led_mat.node_tree, "Emission Strength", "BEZIER")

    light_curves = {
        "M2_Luz_Techo_Norte": (18.0, 0.5, (0.85, 0.92, 1.0), (0.55, 0.78, 1.0)),
        "M2_Luz_Techo_Sur":   (14.0, 0.4, (0.85, 0.92, 1.0), (0.55, 0.78, 1.0)),
        "M2_Luz_Consola_O":   (6.5,  2.6, (0.55, 0.80, 1.0), (0.50, 0.78, 1.0)),
        "M2_Luz_Consola_E":   (6.5,  2.6, (0.55, 0.80, 1.0), (0.50, 0.78, 1.0)),
    }
    lights_anim = []
    for lname, (e_real, e_sim, c_real, c_sim) in light_curves.items():
        lo = bpy.data.objects.get(lname)
        if lo is None or lo.type != "LIGHT":
            continue
        ld = lo.data
        for f, e, c in (
            (1, e_real, c_real),
            (f_blinds_s - 1, e_real, c_real),
            (f_proj_on, e_sim, c_sim),
            (f_sim_e, e_sim, c_sim),
            (f_restore, e_real, c_real),
        ):
            ld.energy = float(e)
            ld.color = c
            ld.keyframe_insert(data_path="energy", frame=int(f))
            ld.keyframe_insert(data_path="color", frame=int(f))
        _set_interp_data(ld, "energy", "BEZIER")
        _set_interp_data(ld, "color", "BEZIER")
        lights_anim.append(lname)

    return {
        "frames": {
            "trans_start": f_trans_s,
            "blinds_start": f_blinds_s,
            "blinds_mid": f_blinds_mid,
            "blinds_closed": f_blinds_end,
            "projectors_on": f_proj_on,
            "screens_full": f_scr_full,
            "sim_end": f_sim_e,
            "real_restored": f_restore,
        },
        "rebased_blinds": rebased,
        "proj_beams": beams_created,
        "opticas_activas": opt_switched,
        "real_objs_switched": len(real_objs),
        "desp_objs_switched": len(desp_objs),
        "screen_mats_animated": scr_anim,
        "lights_animated": lights_anim,
    }


# ---------------------------------------------------------------------------
# Generador matematico de trayectoria continua por longitud de arco
# ---------------------------------------------------------------------------
def _quintic_smooth(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _ease_profile_u(k: int, n_seg: int, ease_in_f: int, ease_out_f: int) -> float:
    """Devuelve fraccion de arco u in [0,1] con rampas suaves (pendiente 0 en pausas)."""
    if n_seg <= 1:
        return 1.0
    t = k / float(n_seg)
    ei = min(0.45, ease_in_f / float(n_seg))
    eo = min(0.45, ease_out_f / float(n_seg))
    if ei <= 1e-6 and eo <= 1e-6:
        return t
    # Velocidad trapezoidal con rampas cosenoidales (integral exacta = 1)
    def _raw_v(x: float) -> float:
        v = 1.0
        if ei > 1e-6 and x < ei:
            v *= 0.5 * (1.0 - math.cos(math.pi * x / ei))
        if eo > 1e-6 and x > 1.0 - eo:
            v *= 0.5 * (1.0 - math.cos(math.pi * (1.0 - x) / eo))
        return v

    # Integracion numerica determinista en 1 pass (cacheado en caller)
    return _raw_v(t)


def _build_ease_lut(n_seg: int, ease_in_f: int, ease_out_f: int) -> list[float]:
    if n_seg <= 0:
        return [0.0]
    ei_eff = min(20, int(n_seg * 0.25)) if ease_in_f > 0 else 0
    eo_eff = min(20, int(n_seg * 0.25)) if ease_out_f > 0 else 0
    ei = ei_eff / float(n_seg)
    eo = eo_eff / float(n_seg)
    vs = []
    for k in range(n_seg + 1):
        x = k / float(n_seg)
        v = 1.0
        if ei > 1e-6 and x < ei:
            v *= 0.20 + 0.80 * 0.5 * (1.0 - math.cos(math.pi * x / ei))
        if eo > 1e-6 and x > 1.0 - eo:
            v *= 0.20 + 0.80 * 0.5 * (1.0 - math.cos(math.pi * (1.0 - x) / eo))
        vs.append(v)
    acc = [0.0]
    for k in range(n_seg):
        acc.append(acc[-1] + 0.5 * (vs[k] + vs[k + 1]))
    tot = acc[-1] if acc[-1] > 1e-9 else 1.0
    return [a / tot for a in acc]


def _build_filleted_polyline(points: list[tuple[Any, float]], samples_per_corner: int = 8):
    """
    Construye una polilinea C1 suave con redondeo cuadratico de esquina (`fillet_r`)
    solo donde se pide (0.0 en vanos de puerta -> CERO overshoot hacia muros).
    points: [(Vector_pos, fillet_r), ...]
    """
    from mathutils import Vector

    n = len(points)
    if n <= 1:
        return [points[0][0].copy()] if n == 1 else []
    out: list[Vector] = [points[0][0].copy()]
    for i in range(1, n - 1):
        p_prev = points[i - 1][0]
        p_cur = points[i][0]
        p_next = points[i + 1][0]
        r = float(points[i][1])
        v1 = p_cur - p_prev
        v2 = p_next - p_cur
        l1, l2 = v1.length, v2.length
        if r <= 1e-4 or l1 < 1e-4 or l2 < 1e-4:
            out.append(p_cur.copy())
            continue
        r_eff = min(r, 0.36 * l1, 0.36 * l2)
        a = p_cur - v1.normalized() * r_eff
        b = p_cur + v2.normalized() * r_eff
        for s in range(samples_per_corner + 1):
            t = s / float(samples_per_corner)
            mt = 1.0 - t
            pt = (mt * mt) * a + (2.0 * mt * t) * p_cur + (t * t) * b
            if (pt - out[-1]).length > 1e-4:
                out.append(pt)
    if (points[-1][0] - out[-1]).length > 1e-4:
        out.append(points[-1][0].copy())
    return out


def _sample_polyline_at_s(poly: list[Any], cum: list[float], s: float):
    if s <= 0.0:
        return poly[0].copy()
    if s >= cum[-1]:
        return poly[-1].copy()
    lo, hi = 0, len(cum) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if cum[mid] <= s:
            lo = mid
        else:
            hi = mid
    seg = cum[hi] - cum[lo]
    if seg <= 1e-9:
        return poly[lo].copy()
    t = (s - cum[lo]) / seg
    return poly[lo].lerp(poly[hi], t)


def _polyline_cum(poly: list[Any]) -> list[float]:
    cum = [0.0]
    for i in range(1, len(poly)):
        cum.append(cum[-1] + (poly[i] - poly[i - 1]).length)
    return cum


def _dir_angle_deg(p0, t0, p1, t1) -> float:
    d0 = t0 - p0
    d1 = t1 - p1
    if d0.length < 1e-5 or d1.length < 1e-5:
        return 0.0
    ang = d0.normalized().angle(d1.normalized(), 0.0)
    return math.degrees(ang)


def _wp(
    block: str,
    pos: tuple[float, float, float],
    tgt: tuple[float, float, float],
    lens: float = 20.0,
    max_v: float = 1.45,
    fillet: float = 0.0,
    hold_s: float = 0.0,
    drift: tuple[float, float, float] = (0.0, 0.0, 0.0),
    pan_tgt: tuple[float, float, float] | None = None,
    label: str = "",
    is_new_room: bool = False,
    door: dict[str, Any] | None = None,
    frame_space: str = "B",
    fixed_transit_s: float | None = None,
    jump_here: bool = False,
) -> dict[str, Any]:
    return {
        "block": block,
        "pos": pos,
        "tgt": tgt,
        "lens": float(lens),
        "max_v": float(max_v),
        "fillet": float(fillet),
        "hold_s": float(hold_s),
        "drift": drift,
        "pan_tgt": pan_tgt,
        "label": label,
        "is_new_room": bool(is_new_room),
        "door": door,
        "space": frame_space,
        "fixed_transit_s": fixed_transit_s,
        "jump_here": bool(jump_here),
    }


def _slerp_dir(v0, v1, t: float):
    from mathutils import Vector

    a = v0.normalized()
    b = v1.normalized()
    dot = max(-1.0, min(1.0, a.dot(b)))
    if dot > 0.9999:
        return a.lerp(b, t).normalized()
    if dot < -0.9999:
        # 180 deg flip: pick orthogonal axis safely
        up = Vector((0.0, 0.0, 1.0))
        axis = a.cross(up)
        if axis.length < 1e-4:
            axis = a.cross(Vector((1.0, 0.0, 0.0)))
        axis.normalize()
        ang = math.pi * t
        return (a * math.cos(ang) + axis * math.sin(ang)).normalized()
    theta = math.acos(dot)
    sin_t = math.sin(theta)
    w0 = math.sin((1.0 - t) * theta) / sin_t
    w1 = math.sin(t * theta) / sin_t
    return (a * w0 + b * w1).normalized()


def build_route_chains() -> list[list[dict[str, Any]]]:
    """
    Opcion A optimizada y auditada contra BVHTree exacto (8,550..9,900 frames @ 30 FPS):
      - 100% entrada continua real por todas las puertas (0 hojas ocultas).
      - Todos los ejes de vano/escalera ajustados a las cotas exactas medidas.
      - Slerp de vector de mirada (angular <= 35 deg/s) y micro-derivas <= 0.15 m/s en pausas.
      - Cortes limpios (`jump_here=True`) en `cut_frames`.
    """
    # =========================================================================
    # CADENA 1: B01 (Exterior) -> B02 (Escalera Curva) -> B03 (Planta Alta)
    # =========================================================================
    c1: list[dict[str, Any]] = [
        # --- B01_Exterior_Day (256 spp) ---
        _wp("B01_Exterior_Day", (15.0, -45.0, 620.0), (15.0, 30.0, 0.0), 28.0, 10.0, 0.0,
            hold_s=2.6, drift=(-0.08, -0.06, -0.14), pan_tgt=(10.0, 26.0, 4.0), label="Vista Aerea SVBC"),
        _wp("B01_Exterior_Day", (-44.0, -78.0, 28.0), (4.0, 8.0, 5.0), 28.0, 220.0, 14.0,
            hold_s=2.6, drift=(0.14, -0.05, -0.04), pan_tgt=(6.0, 9.0, 5.0), label="Fachada Principal", fixed_transit_s=3.5),
        _wp("B01_Exterior_Day", (90.0, -10.0, 28.0), (-8.0, 12.0, 5.0), 26.0, 95.0, 12.0,
            hold_s=2.6, drift=(-0.08, -0.12, -0.04), pan_tgt=(4.0, 8.0, 4.0), label="Fachada Este y Cobertizo SE", fixed_transit_s=3.5),
        _wp("B01_Exterior_Day", (4.5, -16.5, 2.30), (-1.8, -1.0, 2.60), 20.0, 55.0, 6.0,
            hold_s=2.5, drift=(-0.12, 0.12, -0.02), pan_tgt=(-1.2, 0.5, 2.25), label="Portico Principal", fixed_transit_s=2.4),
        _wp("B01_Exterior_Day", (2.10, -2.50, 1.80), (1.50, 1.65, 1.70), 19.0, 14.0, 0.0, fixed_transit_s=2.0),

        # --- B02_Escalera_Curva_FPV (256 spp, entra por X>=1.50, Y=1.65 despejando Pilar S y Torre_Vidrio!) ---
        _wp("B02_Escalera_Curva_FPV", (1.50, 1.65, 1.65), (-1.65, 1.65, 1.65), 18.5, 1.50, 0.30),
        _wp("B02_Escalera_Curva_FPV", (-1.65, 1.65, 1.65), (-1.65, -0.80, 2.40), 18.0, 1.48, 0.25),
        _wp("B02_Escalera_Curva_FPV", (-1.65, -0.80, 2.45), (-1.65, -2.50, 3.45), 18.0, 1.40, 0.15),
        _wp("B02_Escalera_Curva_FPV", (-1.65, -2.65, 3.62), (-2.95, -2.85, 3.75), 18.0, 1.30, 0.15),
        _wp("B02_Escalera_Curva_FPV", (-3.15, -2.85, 3.85), (-4.74, -2.05, 4.25), 18.5, 1.30, 0.15),
        _wp("B02_Escalera_Curva_FPV", (-4.74, -2.05, 4.30), (-4.74, 1.00, 5.65), 19.0, 1.30, 0.15),
        _wp("B02_Escalera_Curva_FPV", (-4.74, 1.35, 5.95), (-4.74, 3.62, 6.00), 20.0, 1.40, 0.15),
        _wp("B02_Escalera_Curva_FPV", (-4.74, 3.62, 6.00), (-8.50, 3.62, 5.90), 20.0, 1.35, 0.15),
        _wp("B02_Escalera_Curva_FPV", (-6.80, 3.62, 6.00), (-13.95, 3.62, 5.90), 20.5, 1.40, 0.0),

        # --- B03_Planta_Alta_Completo (256 spp) ---
        # Secuencia 3A continua: Int3B -> PasAB (X=-13.95) -> Bravo -> Alfa (cierra Hinge_PasAB_AccesoAB)
        _wp("B03_Planta_Alta_Completo", (-13.95, 3.62, 6.00), (-13.95, -0.50, 5.90), 19.0, 1.54, 0.25),
        _wp("B03_Planta_Alta_Completo", (-13.95, -0.50, 6.05), (-11.00, -0.45, 5.70), 17.5, 1.45, 0.0),
        _wp("B03_Planta_Alta_Completo", (-12.50, -0.50, 6.05), (-6.50, 0.55, 5.45), 17.5, 0.52, 0.0,
            door={"label": "Puerta Aula Bravo", "door_obj": "Hinge_PasAB_Bravo", "is_new_door": False}),
        _wp("B03_Planta_Alta_Completo", (-11.65, -0.45, 6.05), (-6.50, 0.55, 5.45), 17.5, 0.52, 0.0,
            hold_s=2.5, drift=(0.14, 0.08, 0.0), pan_tgt=(-6.40, 1.45, 5.55), label="PA Aula Bravo"),
        _wp("B03_Planta_Alta_Completo", (-13.95, -0.55, 6.05), (-11.50, 0.30, 5.75), 18.0, 0.62, 0.0),
        _wp("B03_Planta_Alta_Completo", (-13.95, 2.02, 6.08), (-16.20, 1.85, 5.75), 17.5, 1.25, 0.0),
        _wp("B03_Planta_Alta_Completo", (-15.05, 2.02, 6.10), (-20.80, -0.40, 5.55), 17.5, 0.52, 0.0,
            door={"label": "Puerta Aula Alfa", "door_obj": "Hinge_PasAB_Alfa", "is_new_door": False}),
        _wp("B03_Planta_Alta_Completo", (-15.95, 1.45, 6.12), (-20.90, -0.55, 5.55), 17.5, 0.52, 0.0,
            hold_s=2.5, drift=(-0.15, -0.06, 0.0), pan_tgt=(-21.15, 0.55, 5.65), label="PA Aula Alfa"),
        # Corte limpio a PA3_Coord / PA2_Jef (elimina 11 m vacios de Int3B Oeste)
        _wp("B03_Planta_Alta_Completo", (-24.64, 3.80, 5.95), (-24.64, 5.80, 5.95), 18.0, 1.0, 0.0, jump_here=True),
        # ★ NUEVO — PA Coordinacion Academica (centro vano X=-24.64)
        _wp("B03_Planta_Alta_Completo", (-24.64, 4.71, 5.95), (-25.80, 6.80, 5.80), 17.0, 0.52, 0.0,
            door={"label": "Puerta PA Coordinacion", "door_obj": "Hinge_PA3_Coord", "is_new_door": True}),
        _wp("B03_Planta_Alta_Completo", (-25.62, 6.20, 6.02), (-27.45, 6.35, 5.72), 16.0, 0.52, 0.0,
            hold_s=3.2, drift=(0.14, 0.14, 0.0), pan_tgt=(-24.20, 7.35, 5.65),
            label="PA Coordinacion Academica", is_new_room=True),
        _wp("B03_Planta_Alta_Completo", (-24.64, 4.71, 5.95), (-25.10, 6.40, 5.85), 17.5, 0.52, 0.0),
        # Rodear en angulo recto dentro de Int3B para despejar PA2_Jef_Reja_Entrada (X=[-25.0,-24.17])
        _wp("B03_Planta_Alta_Completo", (-24.64, 3.62, 5.95), (-25.43, 3.62, 5.92), 17.0, 0.52, 0.0),
        _wp("B03_Planta_Alta_Completo", (-25.43, 3.62, 5.92), (-25.43, 2.20, 5.90), 17.0, 0.65, 0.0),
        # ★ NUEVO — PA Direccion / Jefatura Academica (centro vano X=-25.43)
        _wp("B03_Planta_Alta_Completo", (-25.43, 2.56, 5.92), (-25.25, 0.60, 5.55), 15.5, 0.50, 0.0,
            door={"label": "Puerta PA Direccion / Jefatura", "door_obj": "Hinge_PA2_Jef", "is_new_door": True}),
        _wp("B03_Planta_Alta_Completo", (-25.48, 1.94, 5.92), (-25.25, 0.35, 5.48), 15.5, 0.50, 0.0,
            hold_s=3.2, drift=(-0.15, -0.05, 0.0), pan_tgt=(-24.15, 0.72, 5.75),
            label="PA Direccion / Jefatura", is_new_room=True),
        # Secuencia 3B (corte limpio elimina retorno vacio de Int3B)
        _wp("B03_Planta_Alta_Completo", (-1.45, 4.30, 6.04), (-1.20, 6.80, 5.85), 19.5, 1.0, 0.0, jump_here=True),
        _wp("B03_Planta_Alta_Completo", (-1.45, 4.65, 6.05), (1.20, 6.85, 5.72), 19.5, 0.52, 0.0,
            door={"label": "Puerta Aula Charlie", "door_obj": "PA4_Charlie_Puerta_Entrada_Hoja", "is_new_door": False}),
        _wp("B03_Planta_Alta_Completo", (-1.10, 6.95, 6.08), (4.30, 7.00, 5.65), 20.0, 0.52, 0.0,
            hold_s=2.5, drift=(0.15, 0.05, 0.0), pan_tgt=(4.30, 6.45, 5.65), label="PA Aula Charlie"),
        # Corte limpio a Vestibulo Norte -> Aula Delta (esquiva Delta_WinO_Vidrio X=-3.94!) -> Aula Eco
        _wp("B03_Planta_Alta_Completo", (-4.98, 27.60, 6.02), (-2.60, 28.20, 5.85), 18.0, 1.0, 0.0, jump_here=True),
        _wp("B03_Planta_Alta_Completo", (-3.95, 28.12, 6.10), (-1.90, 28.10, 5.75), 18.0, 0.52, 0.0,
            door={"label": "Puerta Aula Delta", "door_obj": "Delta_Puerta_Hoja", "is_new_door": False}),
        _wp("B03_Planta_Alta_Completo", (-2.95, 28.25, 6.15), (-1.60, 27.70, 5.65), 18.0, 0.52, 0.0),
        _wp("B03_Planta_Alta_Completo", (-3.05, 29.35, 6.20), (-1.60, 27.55, 5.55), 18.0, 1.15, 0.0,
            hold_s=2.5, drift=(-0.14, 0.09, 0.0), pan_tgt=(-1.20, 28.05, 5.65), label="PA Aula Delta"),
        _wp("B03_Planta_Alta_Completo", (-3.05, 28.19, 6.10), (-4.98, 28.00, 6.02), 18.2, 1.10, 0.0),
        _wp("B03_Planta_Alta_Completo", (-3.95, 28.19, 6.10), (-6.80, 27.85, 5.95), 18.5, 0.62, 0.0,
            door={"label": "Salida Aula Delta", "door_obj": "Delta_Puerta_Hoja", "is_new_door": False}),
        _wp("B03_Planta_Alta_Completo", (-4.98, 28.00, 6.02), (-6.80, 27.85, 5.95), 18.5, 1.15, 0.0),
        _wp("B03_Planta_Alta_Completo", (-6.07, 27.85, 6.05), (-10.80, 27.30, 5.85), 18.0, 0.52, 0.0,
            door={"label": "Puerta Aula Eco", "door_obj": "Hinge_Eco_Este", "is_new_door": False}),
        _wp("B03_Planta_Alta_Completo", (-7.40, 27.55, 6.08), (-10.80, 27.80, 5.85), 18.0, 0.52, 0.0),
        _wp("B03_Planta_Alta_Completo", (-10.85, 27.10, 6.12), (-8.40, 30.20, 5.85), 18.0, 1.35, 0.0,
            hold_s=2.5, drift=(-0.15, -0.06, 0.0), pan_tgt=(-7.45, 29.75, 5.80), label="PA Aula Eco"),
    ]

    # =========================================================================
    # CADENA 2: B04A..B04D (PB 02B) -> B05A..B05E (Dron Tecnico) -> B06 (APP)
    # =========================================================================
    c2: list[dict[str, Any]] = [
        # --- B04A_PB_Recepcion_y_Coord (256 spp, inicia dentro de Recepcion Y=1.25) ---
        _wp("B04A_PB_Recepcion_y_Coord", (8.60, 1.25, 1.62), (8.20, 5.80, 1.48), 20.0, 1.0, 0.0, jump_here=True),
        _wp("B04A_PB_Recepcion_y_Coord", (8.10, 5.10, 1.62), (6.55, 8.80, 1.48), 20.0, 1.48, 0.0),
        _wp("B04A_PB_Recepcion_y_Coord", (6.55, 7.60, 1.62), (6.10, 14.50, 1.48), 20.0, 1.25, 0.0,
            hold_s=2.5, drift=(-0.10, 0.14, 0.0), pan_tgt=(5.20, 14.80, 1.50), label="PB Recepcion Principal"),
        _wp("B04A_PB_Recepcion_y_Coord", (10.60, 15.95, 1.62), (16.50, 15.95, 1.55), 21.0, 1.0, 0.0, jump_here=True),
        _wp("B04A_PB_Recepcion_y_Coord", (11.75, 15.95, 1.62), (20.50, 15.95, 1.52), 21.5, 0.54, 0.0,
            door={"label": "Segunda Entrada PB", "door_obj": "Hinge_PB_SegundaEnt", "is_new_door": False}),
        _wp("B04A_PB_Recepcion_y_Coord", (14.40, 16.05, 1.62), (16.08, 17.86, 1.52), 20.0, 0.56, 0.0,
            hold_s=2.5, drift=(0.15, 0.02, 0.0), pan_tgt=(15.40, 18.50, 1.50), label="PB Pasillo Central"),
        _wp("B04A_PB_Recepcion_y_Coord", (15.12, 16.60, 1.62), (15.12, 20.80, 1.48), 19.0, 0.90, 0.0),
        _wp("B04A_PB_Recepcion_y_Coord", (15.12, 17.94, 1.62), (15.12, 22.00, 1.38), 18.0, 0.52, 0.0,
            door={"label": "Puerta PB Coordinacion", "door_obj": "Puerta_w_coord_s_0", "is_new_door": True}),
        _wp("B04A_PB_Recepcion_y_Coord", (15.10, 21.10, 1.62), (13.30, 22.35, 1.25), 17.0, 0.55, 0.0,
            hold_s=3.2, drift=(0.03, 0.16, 0.0), pan_tgt=(17.60, 22.25, 1.25),
            label="PB Coordinacion Academica", is_new_room=True),
        # Corredor Sur en angulo recto (esquiva esquina Mesh_384_East y Puerta_w_golf_e_0!)
        _wp("B04A_PB_Recepcion_y_Coord", (20.80, 14.80, 1.62), (20.80, 11.20, 1.72), 20.0, 1.0, 0.0, jump_here=True),
        _wp("B04A_PB_Recepcion_y_Coord", (20.80, 13.80, 1.86), (20.80, 11.08, 1.82), 20.0, 1.35, 0.0),
        _wp("B04A_PB_Recepcion_y_Coord", (20.80, 11.08, 1.86), (17.20, 11.08, 1.80), 20.0, 1.40, 0.0),
        _wp("B04A_PB_Recepcion_y_Coord", (17.20, 11.08, 1.86), (15.52, 10.09, 1.76), 19.5, 1.40, 0.0),

        # --- B04B_PB_Direccion_Academica (dark_interior=True -> 512 spp) ---
        _wp("B04B_PB_Direccion_Academica", (16.40, 11.08, 1.86), (14.20, 10.65, 1.72), 18.5, 0.65, 0.0),
        _wp("B04B_PB_Direccion_Academica", (15.44, 11.08, 1.86), (13.30, 10.65, 1.48), 17.5, 0.50, 0.0,
            door={"label": "Puerta PB Direccion Secretaria", "door_obj": "Puerta_w_sec_e_0", "is_new_door": True}),
        # Avanzar recto a X=14.35, Y=11.08 antes de girar para despejar hoja abierta Puerta_w_sec_e_0
        _wp("B04B_PB_Direccion_Academica", (14.35, 11.08, 1.86), (12.60, 10.20, 1.32), 17.0, 0.52, 0.0),
        _wp("B04B_PB_Direccion_Academica", (14.35, 10.60, 1.86), (12.55, 10.05, 1.25), 17.0, 0.52, 0.0,
            hold_s=2.6, drift=(-0.15, -0.09, 0.0), pan_tgt=(12.60, 8.60, 1.25),
            label="PB Direccion Secretaria", is_new_room=True),
        _wp("B04B_PB_Direccion_Academica", (13.25, 9.60, 1.86), (12.95, 7.20, 1.50), 17.5, 0.72, 0.0),
        _wp("B04B_PB_Direccion_Academica", (13.00, 8.60, 1.86), (12.95, 6.20, 1.48), 17.5, 0.68, 0.0),
        _wp("B04B_PB_Direccion_Academica", (12.95, 7.44, 1.86), (13.60, 4.40, 1.42), 17.0, 0.50, 0.0,
            door={"label": "Puerta Despacho Direccion PB", "door_obj": "Puerta_w_sec_jef_0", "is_new_door": True}),
        _wp("B04B_PB_Direccion_Academica", (13.85, 4.75, 1.86), (13.82, 2.05, 1.25), 17.0, 0.52, 0.0,
            hold_s=3.2, drift=(0.04, -0.16, 0.0), pan_tgt=(13.72, 0.65, 1.72),
            label="PB Direccion Despacho", is_new_room=True),

        # --- B04C_PB_India_y_Mike (256 spp, centro India X=16.05, Mike Y=26.28) ---
        _wp("B04C_PB_India_y_Mike", (16.05, 8.30, 1.86), (16.15, 4.80, 1.38), 17.0, 1.0, 0.0, jump_here=True),
        _wp("B04C_PB_India_y_Mike", (16.05, 6.94, 1.86), (16.40, 3.00, 1.18), 16.5, 0.52, 0.0,
            door={"label": "Puerta Aula India", "door_obj": "Puerta_w_india_n_0", "is_new_door": False}),
        _wp("B04C_PB_India_y_Mike", (16.45, 4.85, 1.68), (17.00, 1.50, 1.05), 16.5, 0.52, 0.0,
            hold_s=2.5, drift=(-0.12, -0.12, 0.0), pan_tgt=(16.15, 1.80, 1.15), label="PB Aula India (IT2)"),
        _wp("B04C_PB_India_y_Mike", (24.40, 26.32, 1.62), (26.80, 26.32, 1.50), 17.5, 1.0, 0.0, jump_here=True),
        _wp("B04C_PB_India_y_Mike", (25.44, 26.32, 1.62), (27.40, 26.15, 1.42), 17.5, 0.52, 0.0,
            door={"label": "Puerta Lima->Mike", "door_obj": "Puerta_w_lima_e_km_0", "is_new_door": False}),
        _wp("B04C_PB_India_y_Mike", (26.85, 25.45, 1.65), (29.55, 22.15, 1.12), 17.5, 0.52, 0.0,
            hold_s=2.5, drift=(0.14, -0.11, 0.0), pan_tgt=(29.35, 23.35, 1.25), label="PB Aula Mike (IT1)"),
        _wp("B04C_PB_India_y_Mike", (27.00, 16.30, 1.62), (27.50, 18.60, 1.42), 18.5, 1.0, 0.0, jump_here=True),

        # --- B04D_PB_Taller_Kilo (dark_interior=True -> 512 spp) ---
        _wp("B04D_PB_Taller_Kilo", (27.00, 17.94, 1.55), (28.60, 19.60, 1.22), 18.0, 0.52, 0.0,
            door={"label": "Puerta Taller Kilo", "door_obj": "Puerta_w_kilo_s_0", "is_new_door": False}),
        _wp("B04D_PB_Taller_Kilo", (27.45, 19.00, 1.48), (29.10, 19.85, 1.12), 18.0, 0.52, 0.0,
            hold_s=2.8, drift=(0.12, 0.11, 0.0), pan_tgt=(28.70, 20.30, 1.08), label="PB Taller Kilo"),
        _wp("B04D_PB_Taller_Kilo", (27.00, 18.20, 1.55), (28.50, 19.60, 1.30), 18.5, 0.58, 0.0),

        # --- B05A_Dron_Kilo_PasilloPB (256 spp) ---
        _wp("B05A_Dron_Kilo_PasilloPB", (27.00, 16.05, 1.62), (18.00, 16.00, 1.55), 19.5, 1.48, 0.0),
        _wp("B05A_Dron_Kilo_PasilloPB", (18.50, 16.00, 1.62), (10.00, 15.95, 1.55), 20.0, 1.55, 0.0),

        # --- B05B_Dron_Recepcion_Portico (pb_02b_extview, 256 spp, centro hoja izq X=8.25 despeja Marco y Perfil 8.56) ---
        _wp("B05B_Dron_Recepcion_Portico", (8.25, 2.80, 1.62), (8.25, -1.00, 1.62), 19.0, 1.0, 0.0, jump_here=True),
        _wp("B05B_Dron_Recepcion_Portico", (8.25, 0.44, 1.65), (8.25, -3.50, 1.65), 19.0, 0.54, 0.0,
            door={"label": "Puerta Principal PB", "door_obj": "Hinge_IUAC_Entrada", "is_new_door": False}),
        _wp("B05B_Dron_Recepcion_Portico", (8.25, -1.65, 1.70), (5.50, -1.80, 1.72), 19.0, 0.55, 0.0),
        _wp("B05B_Dron_Recepcion_Portico", (6.80, -1.80, 1.72), (1.50, 0.90, 1.72), 19.0, 1.42, 0.0),

        # --- B05C_Dron_Portal_EscaleraCurva (staircase_fpv, 256 spp) ---
        _wp("B05C_Dron_Portal_EscaleraCurva", (2.00, -1.40, 1.72), (1.50, 1.65, 1.70), 18.5, 1.50, 0.20),
        _wp("B05C_Dron_Portal_EscaleraCurva", (-4.74, -1.60, 4.55), (-4.74, 2.20, 5.85), 18.0, 1.0, 0.0, jump_here=True),
        _wp("B05C_Dron_Portal_EscaleraCurva", (-4.74, 4.20, 6.00), (-4.95, 12.00, 5.90), 19.0, 1.48, 0.20),

        # --- B05D_Dron_Pasillo12_OjoDeBuey (planta_alta, 256 spp, vuelo helicoidal real por Tramo 1 -> Descanso E -> Tramo 2 -> Descanso O -> Tramo 3 -> P2) ---
        _wp("B05D_Dron_Pasillo12_OjoDeBuey", (-4.98, 23.60, 5.85), (-4.60, 25.30, 5.80), 18.5, 1.0, 0.0, jump_here=True),
        _wp("B05D_Dron_Pasillo12_OjoDeBuey", (-4.55, 25.30, 5.75), (-1.20, 25.30, 6.35), 17.5, 1.48, 0.20),
        _wp("B05D_Dron_Pasillo12_OjoDeBuey", (-3.45, 25.30, 5.65), (-1.00, 25.30, 6.65), 17.0, 1.45, 0.15),
        _wp("B05D_Dron_Pasillo12_OjoDeBuey", (-2.20, 25.30, 6.26), (-0.72, 24.90, 6.80), 17.0, 1.45, 0.15),
        # Descanso E (piso 5.82, sofito Descanso P2 7.88 -> centro Z=6.85)
        _wp("B05D_Dron_Pasillo12_OjoDeBuey", (-0.72, 25.30, 6.85), (-0.72, 24.06, 6.85), 17.0, 1.25, 0.20),
        _wp("B05D_Dron_Pasillo12_OjoDeBuey", (-0.72, 24.06, 6.85), (-2.20, 24.06, 7.50), 17.0, 1.25, 0.20),
        # Tramo 2 (sube Oeste por Y=24.06 despejando Muro_S=23.58 y Parapeto_T2=24.54)
        _wp("B05D_Dron_Pasillo12_OjoDeBuey", (-1.55, 24.06, 7.15), (-3.47, 24.06, 8.15), 17.0, 1.45, 0.15),
        # Descanso O (X=[-3.89,-3.05], piso 6.85, techo 11.18 -> centro X=-3.47)
        _wp("B05D_Dron_Pasillo12_OjoDeBuey", (-3.47, 24.06, 8.15), (-3.47, 25.30, 8.35), 17.0, 1.25, 0.20),
        _wp("B05D_Dron_Pasillo12_OjoDeBuey", (-3.47, 25.30, 8.35), (-1.20, 25.30, 9.20), 17.0, 1.25, 0.20),

        # --- B05E_Dron_RejaRoja_UmbralAPP (dark_interior=True -> 512 spp, Tramo 3 -> P2 -> Reja Roja X=-0.72) ---
        _wp("B05E_Dron_RejaRoja_UmbralAPP", (-1.25, 25.30, 9.20), (-0.72, 25.30, 9.38), 17.5, 1.25, 0.15),
        _wp("B05E_Dron_RejaRoja_UmbralAPP", (-0.72, 25.30, 9.38), (-0.72, 26.60, 9.38), 17.5, 0.85, 0.0),
        _wp("B05E_Dron_RejaRoja_UmbralAPP", (-0.72, 25.82, 9.38), (-0.72, 27.20, 9.38), 17.5, 0.50, 0.0,
            door={"label": "Reja Roja Piso 2", "door_obj": "Hinge_Int6_Reja_Roja", "is_new_door": False}),
        _wp("B05E_Dron_RejaRoja_UmbralAPP", (-0.72, 26.35, 9.38), (-1.55, 27.25, 9.35), 17.5, 0.54, 0.0),
        _wp("B05E_Dron_RejaRoja_UmbralAPP", (-1.55, 26.55, 9.38), (-1.60, 29.80, 9.20), 18.0, 0.52, 0.0),
        _wp("B05E_Dron_RejaRoja_UmbralAPP", (-1.60, 27.29, 9.38), (-1.60, 31.80, 9.15), 18.0, 0.50, 0.0,
            door={"label": "Puerta SE Simulador APP", "door_obj": "Hinge_M5_PuertaSE", "is_new_door": False}),
        _wp("B05E_Dron_RejaRoja_UmbralAPP", (-1.20, 28.20, 9.55), (-3.50, 32.00, 9.12), 18.5, 0.52, 0.0),

        # --- B06_Simulador_APP (dark_interior=True -> 512 spp) ---
        _wp("B06_Simulador_APP", (-0.90, 27.95, 9.65), (-3.80, 32.00, 9.10), 19.0, 0.72, 0.0,
            hold_s=3.4, drift=(-0.16, 0.14, 0.0), pan_tgt=(-3.10, 32.10, 9.12), label="Piso 2 Simulador APP"),
        _wp("B06_Simulador_APP", (-2.95, 30.85, 9.32), (-2.95, 32.30, 9.12), 34.0, 1.25, 0.20,
            hold_s=2.8, drift=(0.16, 0.0, 0.0), pan_tgt=(-2.85, 32.30, 9.12), label="Detalle Radar / VCCS APP"),
    ]

    # =========================================================================
    # CADENA 3: B07A (TWR Transicion) -> B07B (TWR Sim) -> B07C (Salida) -> B08 (Golden)
    # =========================================================================
    c3: list[dict[str, Any]] = [
        # --- B07A_TWR_Transicion (dark_interior=True -> 512 spp, 12 s = 360 f) ---
        _wp("B07A_TWR_Transicion", (-1.55, 28.80, 14.78), (-3.40, 32.10, 14.95), 17.0, 0.5, 0.0,
            hold_s=1.8, drift=(-0.08, -0.02, 0.0), pan_tgt=(-3.40, 32.10, 14.95), label="TWR Modo Real", jump_here=True),
        _wp("B07A_TWR_Transicion", (-2.25, 28.72, 14.80), (-3.40, 32.10, 14.95), 17.0, 0.2, 0.0,
            fixed_transit_s=4.5, hold_s=0.0, label=""),
        _wp("B07A_TWR_Transicion", (-3.05, 28.66, 14.78), (-3.05, 32.10, 14.85), 17.0, 0.2, 0.0,
            fixed_transit_s=5.7, hold_s=0.0, label=""),

        # --- B07B_TWR_Simulador_360 (dark_interior=True -> 512 spp) ---
        _wp("B07B_TWR_Simulador_360", (-1.65, 29.05, 14.85), (-3.60, 32.10, 14.55), 18.0, 0.72, 0.0,
            hold_s=3.8, drift=(-0.18, -0.06, 0.0), pan_tgt=(-3.20, 32.15, 14.55), label="TWR Simulador 360"),
        _wp("B07B_TWR_Simulador_360", (-4.40, 28.78, 15.05), (-2.40, 32.00, 14.45), 17.0, 1.00, 0.15,
            hold_s=2.8, drift=(0.14, 0.12, 0.02), pan_tgt=(-2.15, 31.80, 14.45), label="TWR Puesto Evaluadores"),

        # --- B07C_TWR_Salida_Balconcillo (dark_interior=True -> 512 spp, centro puerta Y=28.82!) ---
        _wp("B07C_TWR_Salida_Balconcillo", (-2.85, 28.85, 14.72), (-6.20, 28.82, 14.35), 20.0, 1.05, 0.0),
        _wp("B07C_TWR_Salida_Balconcillo", (-5.17, 28.82, 14.66), (-10.50, 28.82, 14.00), 21.0, 0.54, 0.0,
            door={"label": "Puerta Balconcillo TWR", "door_obj": "Hinge_TWR_Puerta", "is_new_door": False}),
        _wp("B07C_TWR_Salida_Balconcillo", (-6.05, 28.82, 14.72), (-14.50, 32.00, 13.50), 22.0, 0.58, 0.0,
            hold_s=2.5, drift=(-0.12, 0.10, 0.0), pan_tgt=(-18.00, 35.00, 12.80), label="Balconcillo TWR"),

        # --- B08_Cierre_Aereo_Golden (256 spp, slerp suave sin flip) ---
        _wp("B08_Cierre_Aereo_Golden", (-12.5, 36.5, 16.50), (-22.0, 42.0, 12.5), 24.0, 12.0, 0.0),
        _wp("B08_Cierre_Aereo_Golden", (-95.0, 48.0, 44.0), (18.0, 16.0, 6.0), 26.0, 32.0, 10.0,
            hold_s=2.8, drift=(-0.14, 0.08, 0.06), pan_tgt=(12.0, 18.0, 5.0), label="Panoramica Terminal SVBC"),
        _wp("B08_Cierre_Aereo_Golden", (-185.0, 74.0, 88.0), (15.0, 20.0, 6.0), 24.0, 34.0, 10.0,
            hold_s=2.8, drift=(-0.14, 0.06, 0.08), pan_tgt=(10.0, 22.0, 5.0), label="Cierre Simetrico SVBC"),
    ]
    return [c1, c2, c3]


def compile_frames(chains: list[list[dict[str, Any]]], R) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[int]]:
    """Convierte las cadenas de waypoints en muestras exactas por frame (1..N) + tabla de bloques + cut_frames."""
    from mathutils import Vector

    def to_w(pt, space):
        v = Vector(pt)
        return (R @ v) if space == "B" else v

    def dir_w(dv, space):
        v = Vector(dv)
        return (R.to_3x3() @ v) if space == "B" else v

    samples: list[dict[str, Any]] = []
    pauses: list[dict[str, Any]] = []
    door_crossings: list[dict[str, Any]] = []
    cut_frames: list[int] = []

    frame_idx = 0
    for chain in chains:
        n = len(chain)
        i = 0
        # Agrupar nodos de la cadena en tramos entre holds (para permitir fillets sin overshoot)
        while i < n:
            w = chain[i]
            p_w = to_w(w["pos"], w["space"])
            t_w = to_w(w["tgt"], w["space"])

            if i == 0 or w["jump_here"]:
                # Primer frame de una cadena o salto de corte
                frame_idx += 1
                if frame_idx > 1:
                    cut_frames.append(frame_idx)
                samples.append({
                    "frame": frame_idx,
                    "block": w["block"],
                    "pos": p_w,
                    "tgt": t_w,
                    "lens": w["lens"],
                    "state": "HOLD" if w["hold_s"] > 0 else "TRANSIT",
                    "label": w["label"],
                    "is_door": False,
                })
                if w["hold_s"] > 0:
                    nh = max(1, int(round(w["hold_s"] * FPS)))
                    d_w = dir_w(w["drift"], w["space"])
                    pt_end = to_w(w["pan_tgt"], w["space"]) if w["pan_tgt"] else t_w
                    f_hs = frame_idx
                    for k in range(1, nh):
                        u = _quintic_smooth(k / float(max(1, nh - 1)))
                        frame_idx += 1
                        samples.append({
                            "frame": frame_idx,
                            "block": w["block"],
                            "pos": p_w + d_w * u,
                            "tgt": t_w.lerp(pt_end, u),
                            "lens": w["lens"],
                            "state": "HOLD",
                            "label": w["label"],
                            "is_door": False,
                        })
                    pauses.append({
                        "block": w["block"],
                        "label": w["label"],
                        "start": f_hs,
                        "end": frame_idx,
                        "mid_frame": (f_hs + frame_idx) // 2,
                        "duration_s": round((frame_idx - f_hs + 1) / float(FPS), 2),
                        "is_new_room": w["is_new_room"],
                    })
                i += 1
                continue

            # Transito desde estado actual (`samples[-1]`) hasta waypoint `i`
            prev_s = samples[-1]
            prev_pos = prev_s["pos"].copy()
            prev_tgt = prev_s["tgt"].copy()
            prev_lens = prev_s["lens"]
            prev_was_hold = (prev_s["state"] == "HOLD")

            # Armar secuencia hasta el proximo nodo con hold / fixed_transit / fin / cambio de bloque
            # Avanzar 1 a 1 solo si fillet==0, o agrupar nodos consecutivos del mismo bloque con fillet>0
            seg_nodes = [w]
            while (
                w["hold_s"] <= 0.0
                and w["fixed_transit_s"] is None
                and w["door"] is None
                and i + 1 < n
                and not chain[i + 1]["jump_here"]
                and chain[i + 1]["block"] == w["block"]
                and w["fillet"] > 0.0
            ):
                i += 1
                w = chain[i]
                seg_nodes.append(w)
                if w["hold_s"] > 0.0 or w["fixed_transit_s"] is not None or w["door"] is not None:
                    break

            pts_for_fillet = [(prev_pos, 0.0)]
            for sn in seg_nodes:
                pts_for_fillet.append((to_w(sn["pos"], sn["space"]), sn["fillet"]))
            poly = _build_filleted_polyline(pts_for_fillet, samples_per_corner=8)
            cum = _polyline_cum(poly)
            arc_len = cum[-1]

            end_pos = to_w(seg_nodes[-1]["pos"], seg_nodes[-1]["space"])
            end_tgt = to_w(seg_nodes[-1]["tgt"], seg_nodes[-1]["space"])
            end_lens = seg_nodes[-1]["lens"]
            end_block = seg_nodes[-1]["block"]
            is_ext = (BLOCK_META[end_block]["kind"] == "ext")
            prev_had_door = (
                bool(prev_s.get("is_door", False))
                and prev_s["block"] == end_block
                and arc_len <= 2.2
            )
            has_door = any(sn["door"] is not None for sn in seg_nodes) or prev_had_door

            # Velocidad maxima efectiva del tramo
            max_v = min(sn["max_v"] for sn in seg_nodes)
            if not is_ext:
                max_v = min(max_v, 0.52 if has_door else 1.50)

            ang_deg = _dir_angle_deg(prev_pos, prev_tgt, end_pos, end_tgt)
            max_ang_rate = 30.0  # <= 38 deg/s hard limit

            if seg_nodes[-1]["fixed_transit_s"] is not None:
                n_seg = max(2, int(round(seg_nodes[-1]["fixed_transit_s"] * FPS)))
            else:
                ei_f = EASE_FRAMES if prev_was_hold else 0
                eo_f = EASE_FRAMES if seg_nodes[-1]["hold_s"] > 0 else 0
                t_dist = arc_len / max(max_v, 0.10)
                t_ang = ang_deg / max_ang_rate
                n_seg = max(4, int(math.ceil(max(t_dist, t_ang) * FPS)))
                for _ in range(15):
                    lut = _build_ease_lut(n_seg, ei_f, eo_f)
                    max_du = max(lut[k + 1] - lut[k] for k in range(n_seg))
                    peak_v = max_du * arc_len * FPS
                    peak_w = max_du * ang_deg * FPS
                    v_lim = 0.58 if (has_door and not is_ext) else (1.56 if not is_ext else max_v * 1.45)
                    w_lim = 33.5
                    if peak_v <= v_lim and peak_w <= w_lim:
                        break
                    scale = max(peak_v / max(v_lim, 1e-4), peak_w / max(w_lim, 1e-4), 1.05)
                    n_seg = int(math.ceil(n_seg * scale))

            ei_f = EASE_FRAMES if prev_was_hold else 0
            eo_f = EASE_FRAMES if seg_nodes[-1]["hold_s"] > 0 else 0
            lut = _build_ease_lut(n_seg, ei_f, eo_f)

            # Acomodar targets mediante slerp de la direccion de mira (cero picos angulares!)
            d0 = prev_tgt - prev_pos
            l0 = d0.length if d0.length > 1e-4 else 4.0
            d1 = end_tgt - end_pos
            l1 = d1.length if d1.length > 1e-4 else 4.0
            if d0.length < 1e-5:
                d0 = Vector((0.0, 1.0, 0.0))
            if d1.length < 1e-5:
                d1 = Vector((0.0, 1.0, 0.0))

            for k in range(1, n_seg + 1):
                u = lut[k]
                frame_idx += 1
                pos_k = _sample_polyline_at_s(poly, cum, u * arc_len)
                fwd_k = _slerp_dir(d0, d1, u)
                tgt_k = pos_k + fwd_k * (l0 + (l1 - l0) * u)
                lens_k = prev_lens + (end_lens - prev_lens) * u
                samples.append({
                    "frame": frame_idx,
                    "block": end_block,
                    "pos": pos_k,
                    "tgt": tgt_k,
                    "lens": lens_k,
                    "state": "TRANSIT",
                    "label": "",
                    "is_door": has_door,
                })

            if seg_nodes[-1]["door"] is not None:
                dinfo = dict(seg_nodes[-1]["door"])
                dinfo["frame"] = frame_idx
                dinfo["block"] = end_block
                door_crossings.append(dinfo)

            # Hold real al final del tramo (con micro-deriva, NUNCA congelado, angular <= 32 deg/s)
            w_end = seg_nodes[-1]
            if w_end["hold_s"] > 0.0:
                nh = max(1, int(round(w_end["hold_s"] * FPS)))
                d_w = dir_w(w_end["drift"], w_end["space"])
                pt_end = to_w(w_end["pan_tgt"], w_end["space"]) if w_end["pan_tgt"] else end_tgt
                f_hs = frame_idx
                p_hold0 = end_pos.copy()
                t_hold0 = end_tgt.copy()
                d_h0 = t_hold0 - p_hold0
                l_h0 = d_h0.length if d_h0.length > 1e-4 else 4.0
                d_h1 = pt_end - (p_hold0 + d_w)
                l_h1 = d_h1.length if d_h1.length > 1e-4 else l_h0
                if d_h0.length < 1e-5:
                    d_h0 = Vector((0.0, 1.0, 0.0))
                if d_h1.length < 1e-5:
                    d_h1 = d_h0.copy()
                ang_h = math.degrees(d_h0.normalized().angle(d_h1.normalized(), 0.0))
                max_pan_deg = 32.0 * float(w_end["hold_s"]) / 1.875
                pan_frac = min(1.0, max_pan_deg / max(ang_h, 1e-5))
                samples[-1]["state"] = "HOLD"
                samples[-1]["label"] = w_end["label"]
                for k in range(1, nh):
                    u = _quintic_smooth(k / float(max(1, nh - 1)))
                    frame_idx += 1
                    pos_h = p_hold0 + d_w * u
                    fwd_h = _slerp_dir(d_h0, d_h1, u * pan_frac)
                    tgt_h = pos_h + fwd_h * (l_h0 + (l_h1 - l_h0) * (u * pan_frac))
                    samples.append({
                        "frame": frame_idx,
                        "block": end_block,
                        "pos": pos_h,
                        "tgt": tgt_h,
                        "lens": end_lens,
                        "state": "HOLD",
                        "label": w_end["label"],
                        "is_door": False,
                    })
                pauses.append({
                    "block": end_block,
                    "label": w_end["label"],
                    "start": f_hs,
                    "end": frame_idx,
                    "mid_frame": (f_hs + frame_idx) // 2,
                    "duration_s": round((frame_idx - f_hs + 1) / float(FPS), 2),
                    "is_new_room": w_end["is_new_room"],
                })
            i += 1

    # Particionar en bloques contiguos 1..N
    blocks: list[dict[str, Any]] = []
    cur_name = None
    b_start = 1
    for s in samples:
        if s["block"] != cur_name:
            if cur_name is not None:
                bm = BLOCK_META[cur_name]
                blocks.append({
                    "name": cur_name,
                    "camera": f"CAM_{cur_name}",
                    "start": b_start,
                    "end": s["frame"] - 1,
                    "frames": s["frame"] - b_start,
                    "duration_s": round((s["frame"] - b_start) / float(FPS), 2),
                    **bm,
                })
            cur_name = s["block"]
            b_start = s["frame"]
    if cur_name is not None:
        bm = BLOCK_META[cur_name]
        blocks.append({
            "name": cur_name,
            "camera": f"CAM_{cur_name}",
            "start": b_start,
            "end": samples[-1]["frame"],
            "frames": samples[-1]["frame"] - b_start + 1,
            "duration_s": round((samples[-1]["frame"] - b_start + 1) / float(FPS), 2),
            **bm,
        })

    # Asociar pauses y door_crossings a cada bloque
    for b in blocks:
        b["pauses"] = [p for p in pauses if b["start"] <= p["start"] <= b["end"]]
        b["door_crossings"] = [d for d in door_crossings if b["start"] <= d["frame"] <= b["end"]]

    return samples, blocks, cut_frames


def _door_frame_lookup(blocks: list[dict[str, Any]], door_obj_name: str) -> int | None:
    for b in blocks:
        for d in b["door_crossings"]:
            if d["door_obj"] == door_obj_name:
                return int(d["frame"])
    return None


def main() -> int:
    import bpy
    from mathutils import Vector

    args = parse_args()
    t0 = time.time()

    in_path = Path(args.input).resolve()
    out_path = Path(args.output).resolve()
    meta_path = Path(args.meta_json).resolve()

    if out_path in {p.resolve() for p in PROTECTED_PATHS}:
        raise PermissionError(f"REHUSADO sobrescribir archivo protegido: {out_path}")

    print(f"[VID30] Abriendo (solo lectura): {in_path}", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(in_path))
    scene = bpy.context.scene
    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None, "Falta INT_FINAL_Edificio_IUAC_Root."
    R = root.matrix_world.copy()
    R_inv = R.inverted_safe()

    _clear_old_video_col(bpy, scene)
    vid_col = _make_video_col(bpy, scene)

    # FASE 0: Rigging de puertas (CERO hide_render en puertas)
    pa2_info = _ensure_hinge_pa2_jef(bpy, root, R, R_inv)
    pasab_info = _ensure_hinge_pasab_acceso(bpy, root)
    cub1_open_deg, cub1_box = _pick_cub1_open_angle(bpy, R_inv)
    print(f"[VID30] Hinge_PA2_Jef: {pa2_info}", flush=True)
    print(f"[VID30] Hinge_PasAB_AccesoAB: {pasab_info}", flush=True)
    print(f"[VID30] Puerta_w_cub1_e_0 best_open_deg={cub1_open_deg} box={cub1_box}", flush=True)

    # FASE 1: Compilar trayectoria continua y bloques
    chains = build_route_chains()
    samples, blocks, cut_frames = compile_frames(chains, R)
    total_frames = samples[-1]["frame"]
    print(f"[VID30] Trayectoria compilada: {total_frames} frames ({total_frames / FPS:.2f} s) | {len(blocks)} bloques | cuts={cut_frames}", flush=True)

    # Verificar continuidad 1..N sin huecos ni solapes
    prev_end = 0
    for b in blocks:
        assert b["start"] == prev_end + 1, f"Hueco/solape en {b['name']}: {b['start']} vs {prev_end}"
        prev_end = b["end"]
    assert prev_end == total_frames

    # Crear camaras + targets + keyframes por frame
    cam_by_block = {}
    samples_by_block: dict[str, list[dict[str, Any]]] = {}
    for s in samples:
        samples_by_block.setdefault(s["block"], []).append(s)

    for b in blocks:
        bname = b["name"]
        cd = bpy.data.cameras.new(name=f"CAM_{bname}")
        cd.sensor_width = 36.0
        cd.clip_start = 0.08
        cd.clip_end = 60000.0
        co = bpy.data.objects.new(name=f"CAM_{bname}", object_data=cd)
        vid_col.objects.link(co)

        tgt = bpy.data.objects.new(name=f"TGT_{bname}", object_data=None)
        tgt.empty_display_size = 0.25
        vid_col.objects.link(tgt)

        bs = samples_by_block[bname]
        cd.lens = bs[0]["lens"]
        for s in bs:
            f = int(s["frame"])
            co.location = s["pos"]
            tgt.location = s["tgt"]
            cd.lens = float(s["lens"])
            co.keyframe_insert(data_path="location", frame=f)
            tgt.keyframe_insert(data_path="location", frame=f)
            cd.keyframe_insert(data_path="lens", frame=f)
        _set_interp_obj(co, "location", "LINEAR")
        _set_interp_obj(tgt, "location", "LINEAR")
        _set_interp_data(cd, "lens", "LINEAR")

        trk = co.constraints.new(type="TRACK_TO")
        trk.target = tgt
        trk.track_axis = "TRACK_NEGATIVE_Z"
        trk.up_axis = "UP_Y"

        mk = scene.timeline_markers.new(name=bname, frame=int(b["start"]))
        mk.camera = co
        cam_by_block[bname] = co

    # Configurar animacion de puertas (BEZIER suave, 0 hide_render)
    b07a = next(b for b in blocks if b["name"] == "B07A_TWR_Transicion")
    b07b = next(b for b in blocks if b["name"] == "B07B_TWR_Simulador_360")
    b07c = next(b for b in blocks if b["name"] == "B07C_TWR_Salida_Balconcillo")

    f_pa3 = _door_frame_lookup(blocks, "Hinge_PA3_Coord")
    f_pa2 = _door_frame_lookup(blocks, "Hinge_PA2_Jef")
    f_pbc = _door_frame_lookup(blocks, "Puerta_w_coord_s_0")
    f_pbd_e = _door_frame_lookup(blocks, "Puerta_w_sec_e_0")
    f_pbd_j = _door_frame_lookup(blocks, "Puerta_w_sec_jef_0")
    f_reja = _door_frame_lookup(blocks, "Hinge_Int6_Reja_Roja")
    f_twr_exit = _door_frame_lookup(blocks, "Hinge_TWR_Puerta")

    doors_rigged: list[dict[str, Any]] = []

    def _anim_door(name: str, keys: list[tuple[int, float]], note: str):
        ob = bpy.data.objects.get(name)
        if ob is None:
            doors_rigged.append({"door": name, "ok": False, "note": "missing"})
            return
        _key_door_rz(ob, keys)
        doors_rigged.append({"door": name, "ok": True, "keys": keys, "note": note})

    # Puertas criticas animadas en BEZIER
    if f_pa3:
        _anim_door("Hinge_PA3_Coord", [(1, -68.0), (f_pa3 - 65, -68.0), (f_pa3 - 15, -84.0), (total_frames, -84.0)], "abre antes de entrada PA Coord")
    if f_pa2:
        _anim_door("Hinge_PA2_Jef", [(1, -18.0), (f_pa2 - 65, -18.0), (f_pa2 - 15, 12.0), (total_frames, 12.0)], "abre a +12 deg contra muro Este (ya modelada abierta ~76 deg)")
    if f_pbc:
        _anim_door("Puerta_w_coord_s_0", [(1, 104.1), (f_pbc - 55, 104.1), (f_pbc - 12, 90.0), (total_frames, 90.0)], "alinea perpendicular jamba Este")
    _anim_door("Puerta_w_cub1_e_0", [(1, cub1_open_deg), (total_frames, cub1_open_deg)], "abierta para ver oficina privada Coord_Priv")
    if f_pbd_e:
        _anim_door("Puerta_w_sec_e_0", [(1, 165.0), (f_pbd_e - 60, 165.0), (f_pbd_e - 12, 178.0), (total_frames, 178.0)], "puerta Secretaria PB abierta")
    if f_pbd_j:
        _anim_door("Puerta_w_sec_jef_0", [(1, -18.0), (f_pbd_j - 55, -18.0), (f_pbd_j - 12, -88.0), (total_frames, -88.0)], "puerta Despacho PB abierta contra muro Oeste")
    # Puerta de bano Este del despacho (QUATERNION -> XYZ, se mantiene fuera del paso)
    j1 = bpy.data.objects.get("Puerta_w_sec_jef_1")
    if j1 is not None:
        rz_j1 = ensure_xyz_euler(j1)
        _anim_door("Puerta_w_sec_jef_1", [(1, rz_j1), (total_frames, rz_j1)], "puerta bano Este despacho, XYZ limpio")
    f_alfa = _door_frame_lookup(blocks, "Hinge_PasAB_Alfa")
    f_bravo = _door_frame_lookup(blocks, "Hinge_PasAB_Bravo")
    if f_bravo and f_alfa:
        _anim_door("Hinge_PasAB_AccesoAB", [(1, 0.0), (f_bravo, 0.0), (f_alfa - 20, 82.0), (total_frames, 82.0)], "cierra suave tras entrar a PasAB para despejar Aula Alfa")
    if f_reja:
        _anim_door("Hinge_Int6_Reja_Roja", [(1, 52.0), (f_reja - 140, 52.0), (f_reja - 65, -88.0), (total_frames, -88.0)], "reja roja abierta -88 deg antes de llegar a P2 dejando 0.90 m libre")

    # M5 APP: SE abierta, D6 cerrada (preserva penumbra azul)
    _anim_door("Hinge_M5_PuertaSE", [(1, -84.0), (total_frames, -84.0)], "abierta para acceso APP")
    _anim_door("Hinge_M5_PuertaD6", [(1, 0.0), (total_frames, 0.0)], "cerrada durante APP")

    # TWR: cerrada durante B07A/B07B blackout/sim -> abre 0->95 deg al salir a Balconcillo
    twr_open_s = int(b07c["start"])
    twr_open_e = max(twr_open_s + 45, (f_twr_exit - 12) if f_twr_exit else twr_open_s + 45)
    _anim_door(
        "Hinge_TWR_Puerta",
        [(1, 0.0), (twr_open_s - 1, 0.0), (twr_open_s, 0.0), (twr_open_e, 95.0), (total_frames, 95.0)],
        "cerrada en blackout/sim, abre antes de salida Balconcillo",
    )

    # Resto de puertas existentes: mantener en su apertura actual (0 hide_render)
    for nm in (
        "Hinge_IUAC_Entrada_L", "Hinge_IUAC_Entrada_R",
        "Hinge_PB_SegundaEnt_S", "Hinge_PB_SegundaEnt_N",
        "Hinge_PasAB_Alfa", "Hinge_PasAB_Bravo",
        "Hinge_Int3A_Doble_L", "Hinge_Int3A_Doble_R",
        "Hinge_Int5A_Marmol_L", "Hinge_Int5A_Marmol_R",
        "Hinge_Eco_Este_N", "Hinge_Eco_Este_S",
        "Puerta_w_india_n_0", "Puerta_w_lima_s_0",
        "Puerta_w_lima_e_km_0", "Puerta_w_kilo_s_0", "Puerta_w_golf_e_0",
    ):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            rz = ensure_xyz_euler(ob)
            doors_rigged.append({"door": nm, "ok": True, "parked_deg": round(rz, 1), "note": "estacionada abierta"})

    # Transicion TWR (persianas + proyectores Epson + ALR + luces)
    twr_info = _setup_twr_blackout_and_projectors(
        bpy, vid_col, root, R_inv,
        f_trans_s=int(b07a["start"]),
        f_trans_e=int(b07a["end"]),
        f_sim_e=int(b07b["end"]),
    )
    print(f"[VID30] TWR transition remapeada: {twr_info['frames']}", flush=True)

    # Configuracion global de escena
    scene.render.fps = FPS
    scene.render.fps_base = 1.0
    scene.frame_start = 1
    scene.frame_end = int(total_frames)
    scene.render.resolution_x = RES_X
    scene.render.resolution_y = RES_Y
    scene.render.resolution_percentage = 100
    scene.frame_set(1)
    scene.camera = cam_by_block[blocks[0]["name"]]

    # Resumen de chunks para Cola Dinamica 29x T4
    c_256 = sum(math.ceil(b["frames"] / b["chunk_frames"]) for b in blocks if not b["dark_interior"])
    c_512 = sum(math.ceil(b["frames"] / b["chunk_frames"]) for b in blocks if b["dark_interior"])
    f_256 = sum(b["frames"] for b in blocks if not b["dark_interior"])
    f_512 = sum(b["frames"] for b in blocks if b["dark_interior"])
    total_chunks = c_256 + c_512
    # Estimacion conservadora: ~24 min/job 256 spp (20f), ~26 min/job 512 spp (10f) en 1x T4
    gpu_hours = (c_256 * 24.0 + c_512 * 26.0) / 60.0
    eta_29_h = gpu_hours / 29.0

    meta = {
        "schema_version": "1.0.0",
        "fps": FPS,
        "res_x": RES_X,
        "res_y": RES_Y,
        "frame_start": 1,
        "frame_end": int(total_frames),
        "duration_s": round(total_frames / float(FPS), 2),
        "source_blend": str(in_path),
        "output_blend": str(out_path),
        "cut_frames": cut_frames,
        "pa2_jef_hinge": pa2_info,
        "cub1_open_deg": cub1_open_deg,
        "doors_rigged": doors_rigged,
        "twr_transition": twr_info,
        "blocks": blocks,
        "pool_t4_estimate": {
            "active_t4_assumed": 29,
            "frames_256_spp": f_256,
            "frames_512_spp": f_512,
            "chunks_256_spp_20f": c_256,
            "chunks_512_spp_10f": c_512,
            "total_chunks": total_chunks,
            "est_gpu_hours": round(gpu_hours, 2),
            "est_wall_hours_29_t4": round(eta_29_h, 2),
        },
    }
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    # Guardado atomico seguro
    saved = safe_save_blend(
        bpy,
        out_path,
        protected_paths=PROTECTED_PATHS,
        compress=True,
        allow_protected_name=False,
        relative_remap=True,
    )
    print(f"[VID30] GUARDADO {saved} ({saved.stat().st_size / 1048576:.1f} MB) in {time.time() - t0:.1f}s", flush=True)
    print(f"[VID30] META -> {meta_path}", flush=True)
    print(f"[VID30] ESTIMATE 29xT4: {c_256} (256spp/20f) + {c_512} (512spp/10f) = {total_chunks} chunks | {gpu_hours:.1f} GPU-h | {eta_29_h:.2f} h wall", flush=True)
    for b in blocks:
        tier = "512spp/10f" if b["dark_interior"] else "256spp/20f"
        print(f"  {b['name']:32s} [{b['start']:5d}..{b['end']:5d}] {b['frames']:4d}f ({b['duration_s']:5.1f}s) zone={b['zone']:16s} {tier} pauses={len(b['pauses'])} doors={len(b['door_crossings'])}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
