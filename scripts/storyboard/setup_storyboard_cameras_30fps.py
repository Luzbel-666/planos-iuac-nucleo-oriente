"""
scripts/storyboard/setup_storyboard_cameras_30fps.py

Construye el rig completo de camaras animadas del Storyboard IUAC a 30 FPS
(7 Tomas / 37 planos continuos / Frames 1..7620 = 4 min 14 s) sobre
`10_MAESTRO_REALISMO_L4.blend` (ESTRICTAMENTE SOLO LECTURA) y guarda el nuevo
archivo maestro animado en:
    11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend

Incluye:
  1. Coleccion dedicada `SB_Storyboard_Camaras_30fps` (sin tocar camaras QA ni
     colecciones existentes) + `timeline_markers` 1..7620.
  2. Transicion animada en Cabina de Torre de Control (M2):
       - Persianas blackout motorizadas bajando desde los cajones del techo
         (Z = 15.812 -> 14.203, F5550 -> F5665, a media altura en F5610).
       - Estor blackout de puerta Oeste bajando desde Z = 14.945.
       - 3 proyectores Epson EB-810E encendiendo haces volumetricos translucidos
         (`SB_TWR_ProjBeam_Norte/Oeste/Este`, F5670 -> F5820) y encendiendo
         progresivamente la proyeccion panoramica 270/360 en pantallas ALR.
       - Atenuacion coordinada de luces interiores LED y cambio de sillas
         plegables de evaluadores (plegadas <-> desplegadas).
  3. 8 NUEVAS tomas continuas de dron desde Taller Kilo hasta la entrada del
     Simulador de Aproximacion APP (`T5_5`..`T5_12`, 3 s c/u = 90 frames c/u):
       Kilo -> Pasillo Central PB -> Recepcion -> Portico/Hall Azul ->
       Escalera Curva -> Pasillo 12 -> Escalera Ojo de Buey (T1/T2) ->
       Tramo 3 / Reja Roja / Pasillo Piso 2 -> Umbral Simulador APP (`T5_13`).
  4. Auditoria BVH/ray-cast automatica (`storyboard_cameras_bvh_qa.json`) y
     manifiesto fuente unica (`storyboard_shots_meta.json`).

Uso (Blender 4.5.9 LTS headless):
  blender -b /content/10_MAESTRO_REALISMO_L4.blend --python-exit-code 1 \
      --python setup_storyboard_cameras_30fps.py -- \
      --output /content/11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend \
      --qa-json /content/storyboard_cameras_bvh_qa.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

COL_SB_ROOT = "SB_Storyboard_Camaras_30fps"
FPS = 30
FRAME_START = 1
FRAME_END = 7620
RES_X = 1280
RES_Y = 720


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Setup Storyboard IUAC 30fps animated cameras + TWR transition.")
    ap.add_argument("--output", required=True, help="Output .blend path (NEVER overwrite 10_MAESTRO_REALISMO_L4.blend).")
    ap.add_argument("--qa-json", default="/content/storyboard_cameras_bvh_qa.json")
    ap.add_argument("--meta-json", default="", help="Optional path for shots metadata JSON.")
    ap.add_argument("--bvh-step", type=int, default=15)
    return ap.parse_args(argv)


def _clear_old_sb_col(bpy, scene) -> None:
    old = bpy.data.collections.get(COL_SB_ROOT)
    if old is not None:
        objs = list(old.all_objects)
        for o in objs:
            bpy.data.objects.remove(o, do_unlink=True)
        def _del_tree(c):
            for ch in list(c.children):
                _del_tree(ch)
            bpy.data.collections.remove(c)
        _del_tree(old)
    scene.timeline_markers.clear()


def _make_sb_col(bpy, scene):
    parent = bpy.data.collections.get("SEC_08_Iluminacion_Global_y_Camaras") or scene.collection
    col = bpy.data.collections.new(COL_SB_ROOT)
    parent.children.link(col)
    return col


def _set_interp_on_obj(obj, data_path_substr: str, interp: str) -> None:
    ad = getattr(obj, "animation_data", None)
    if not ad or not ad.action:
        return
    for fc in ad.action.fcurves:
        if data_path_substr in fc.data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = interp


def _set_interp_on_data(datablock, data_path_substr: str, interp: str) -> None:
    ad = getattr(datablock, "animation_data", None)
    if not ad or not ad.action:
        return
    for fc in ad.action.fcurves:
        if data_path_substr in fc.data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = interp


def _key_visibility(obj, schedule: list[tuple[int, bool]]) -> None:
    """schedule: [(frame, hidden_bool), ...], sets CONSTANT keyframes on hide_viewport & hide_render."""
    for f, hidden in schedule:
        obj.hide_viewport = bool(hidden)
        obj.hide_render = bool(hidden)
        obj.keyframe_insert(data_path="hide_viewport", frame=int(f))
        obj.keyframe_insert(data_path="hide_render", frame=int(f))
    _set_interp_on_obj(obj, "hide_viewport", "CONSTANT")
    _set_interp_on_obj(obj, "hide_render", "CONSTANT")


def _make_nurbs_curve(bpy, name: str, pts, col):
    cd = bpy.data.curves.new(name=name, type="CURVE")
    cd.dimensions = "3D"
    cd.resolution_u = 24
    cd.use_path = True
    sp = cd.splines.new(type="NURBS")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (float(p.x), float(p.y), float(p.z), 1.0)
    sp.use_endpoint_u = True
    sp.order_u = min(4, len(pts))
    co = bpy.data.objects.new(name=name, object_data=cd)
    col.objects.link(co)
    return co


def _animate_follow_path(obj, curve_obj, f_start: int, f_end: int) -> None:
    con = obj.constraints.new(type="FOLLOW_PATH")
    con.target = curve_obj
    con.use_fixed_location = True
    con.use_curve_follow = False
    con.offset_factor = 0.0
    obj.location = (0.0, 0.0, 0.0)
    dp = f'constraints["{con.name}"].offset_factor'
    con.offset_factor = 0.0
    obj.keyframe_insert(data_path=dp, frame=int(f_start))
    con.offset_factor = 1.0
    obj.keyframe_insert(data_path=dp, frame=int(f_end))
    _set_interp_on_obj(obj, dp, "BEZIER")


def _animate_lens(cam_data, lens_keys: list[tuple[int, float]]) -> None:
    if len(lens_keys) == 1:
        cam_data.lens = float(lens_keys[0][1])
        return
    for f, lv in lens_keys:
        cam_data.lens = float(lv)
        cam_data.keyframe_insert(data_path="lens", frame=int(f))
    _set_interp_on_data(cam_data, "lens", "BEZIER")


def _find_door_center_local(objs, root_inv, exact_name: str, fallback_xyz: tuple[float, float, float]):
    from mathutils import Vector

    ob = objs.get(exact_name)
    if ob is None:
        return Vector(fallback_xyz), None
    pts = []
    stack = [ob]
    seen = set()
    while stack:
        cur = stack.pop()
        if cur.name in seen:
            continue
        seen.add(cur.name)
        if cur.type == "MESH" and cur.data and len(cur.data.vertices) > 0:
            mw = cur.matrix_world
            for c in cur.bound_box:
                pts.append(root_inv @ (mw @ Vector(c)))
        for ch in cur.children:
            stack.append(ch)
    if not pts:
        return root_inv @ ob.matrix_world.translation, ob.name
    cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
    cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
    cz = 0.5 * (min(p.z for p in pts) + max(p.z for p in pts))
    return Vector((cx, cy, cz)), ob.name


def _get_qa_cam_basis(objs, cam_name: str, fb_loc, fb_tgt, fb_lens: float):
    from mathutils import Vector

    ob = objs.get(cam_name)
    if ob is not None and ob.type == "CAMERA":
        mw = ob.matrix_world
        p0 = mw.translation.copy()
        rot3 = mw.to_3x3()
        fwd = (rot3 @ Vector((0.0, 0.0, -1.0))).normalized()
        right = (rot3 @ Vector((1.0, 0.0, 0.0))).normalized()
        up = (rot3 @ Vector((0.0, 1.0, 0.0))).normalized()
        lens = float(ob.data.lens)
        return p0, fwd, right, up, lens, cam_name
    p0 = Vector(fb_loc)
    fwd = (Vector(fb_tgt) - p0).normalized()
    right = fwd.cross(Vector((0.0, 0.0, 1.0))).normalized()
    up = right.cross(fwd).normalized()
    return p0, fwd, right, up, float(fb_lens), f"FALLBACK({cam_name})"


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


def _rebase_blind_to_pivot(bpy, ob, root_inv, pivot_obj, z_piv_local: float) -> bool:
    from mathutils import Matrix, Vector

    if ob is None or ob.type != "MESH" or ob.data is None:
        return False
    if ob.get("sb_blind_rebased"):
        return True
    if ob.data.users > 1:
        ob.data = ob.data.copy()
    mw = ob.matrix_world.copy()
    for v in ob.data.vertices:
        p_lb = root_inv @ (mw @ v.co)
        v.co = Vector((p_lb.x, p_lb.y, p_lb.z - z_piv_local))
    ob.data.update()
    ob.parent = pivot_obj
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.matrix_basis = Matrix.Identity(4)
    ob["sb_blind_rebased"] = True
    return True


def _setup_twr_blackout_and_projectors(bpy, sb_col, root, root_inv) -> dict[str, Any]:
    from mathutils import Matrix, Vector

    # Asegurar que las colecciones duales NO oculten objetos via coleccion (usamos keyframes de objeto)
    for cname in ("M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL", "M2_Sim_Estado_SIMULADOR"):
        c = bpy.data.collections.get(cname)
        if c is not None:
            c.hide_viewport = False
            c.hide_render = False

    def _make_pivot(name: str, z_local: float):
        pv = bpy.data.objects.get(name)
        if pv is not None:
            bpy.data.objects.remove(pv, do_unlink=True)
        pv = bpy.data.objects.new(name, None)
        pv.empty_display_type = "ARROWS"
        pv.empty_display_size = 0.25
        sb_col.objects.link(pv)
        pv.parent = root
        pv.matrix_parent_inverse = Matrix.Identity(4)
        pv.location = Vector((0.0, 0.0, z_local))
        pv.rotation_euler = (0.0, 0.0, 0.0)
        pv.scale = (1.0, 1.0, 1.0)
        return pv

    z_top = 15.812
    z_door_top = 14.945
    piv_top = _make_pivot("SB_TWR_BlindPivot_Top", z_top)
    piv_door = _make_pivot("SB_TWR_DoorBlindPivot", z_door_top)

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
        if ob is not None and _rebase_blind_to_pivot(bpy, ob, root_inv, piv_top, z_top):
            rebased.append(nm)
            _key_visibility(ob, [(1, True), (5550, False), (6241, True)])

    door_blind = bpy.data.objects.get("M2_Sim_Estor_Puerta_Oeste")
    if door_blind is not None and _rebase_blind_to_pivot(bpy, door_blind, root_inv, piv_door, z_door_top):
        rebased.append(door_blind.name)
        _key_visibility(door_blind, [(1, True), (5550, False), (6241, True)])

    # Animar descenso suave de persianas (Z_top=15.812 -> Z_sill=14.203)
    # F1..5549 recogidas, F5550 arranca bajada, F5610 media altura (52%), F5665 cerradas (100%), F6241 recogidas
    scale_keys = [
        (1, 0.01),
        (5549, 0.01),
        (5550, 0.02),
        (5610, 0.52),
        (5665, 1.00),
        (6240, 1.00),
        (6241, 0.01),
    ]
    for pv in (piv_top, piv_door):
        for f, sz in scale_keys:
            pv.scale = (1.0, 1.0, float(sz))
            pv.keyframe_insert(data_path="scale", index=2, frame=int(f))
        _set_interp_on_obj(pv, "scale", "BEZIER")

    # Conos de haz de proyeccion desde los 3 Epson EB-810E en el techo hacia cada pantalla ALR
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
        bo = _build_beam_pyramid(bpy, sb_col, root, bname, apex, corners, beam_mat)
        # Visibles durante el encendido de proyectores (T6_4: F5670..5820)
        _key_visibility(bo, [(1, True), (5670, False), (5821, True)])
        beams_created.append(bname)

    # Opticas laser activas en los 3 Epson (F5670..6240)
    opt_switched = 0
    opt_names = [o.name for o in list(bpy.data.objects) if o is not None and o.name.startswith("M2_EB810E_Optica_Activa_")]
    for nm in opt_names:
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            _key_visibility(ob, [(1, True), (5670, False), (6241, True)])
            opt_switched += 1

    # Sillas evaluadores + barras recogidas
    col_real = bpy.data.collections.get("M2_Sim_Estado_REAL")
    real_objs = []
    if col_real is not None:
        real_names = [o.name for o in list(col_real.objects) if o is not None]
        if not real_names:
            real_names = [o.name for o in list(col_real.all_objects) if o is not None]
        print(f"[SB_CAM] M2_Sim_Estado_REAL names={real_names}", flush=True)
        for nm in real_names:
            ob = bpy.data.objects.get(nm)
            if ob is None:
                print(f"[SB_CAM] WARN real obj missing: {nm}", flush=True)
                continue
            _key_visibility(ob, [(1, False), (5550, True), (6241, False)])
            real_objs.append(nm)
    desp_objs = []
    desp_names = [o.name for o in list(bpy.data.objects) if o is not None and o.name.startswith("M2_Silla_Evaluador_Desp_")]
    for nm in desp_names:
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            _key_visibility(ob, [(1, True), (5550, False), (6241, True)])
            desp_objs.append(nm)

    # Animar materiales de las 3 pantallas ALR:
    # Negro mate (0.0) mientras bajan las persianas (F5550..5669) -> encendido suave a proyeccion 1.65 (F5670..5730)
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
        # Insertar multiplicador Hue/Sat/Val en Base Color para oscurecer a negro antes de proyectar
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
            for f, v in ((1, 0.02), (5669, 0.02), (5670, 0.06), (5730, 1.0), (6240, 1.0), (6241, 0.02)):
                hsv.inputs["Value"].default_value = float(v)
                hsv.inputs["Value"].keyframe_insert(data_path="default_value", frame=int(f))
            _set_interp_on_data(nt, "SB_ScreenPowerHSV", "BEZIER")
        es = bsdf.inputs.get("Emission Strength")
        if es is not None and not es.is_linked:
            for f, v in ((1, 0.0), (5669, 0.0), (5670, 0.15), (5730, 1.65), (6240, 1.65), (6241, 0.0)):
                es.default_value = float(v)
                es.keyframe_insert(data_path="default_value", frame=int(f))
            _set_interp_on_data(nt, "Emission Strength", "BEZIER")
        scr_anim.append(mname)

    # Atenuar luces interiores TWR y LED de techo suavemente durante la bajada (F5550 -> F5670)
    led_mat = bpy.data.materials.get("LED_Techo_Cabina_TWR")
    if led_mat and led_mat.use_nodes and led_mat.node_tree:
        bsdf = next((n for n in led_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and "Emission Strength" in bsdf.inputs and not bsdf.inputs["Emission Strength"].is_linked:
            es = bsdf.inputs["Emission Strength"]
            for f, v in ((1, 2.2), (5549, 2.2), (5670, 0.15), (6240, 0.15), (6241, 2.2)):
                es.default_value = float(v)
                es.keyframe_insert(data_path="default_value", frame=int(f))
            _set_interp_on_data(led_mat.node_tree, "Emission Strength", "BEZIER")

    light_curves = {
        "M2_Luz_Techo_Norte": (18.0, 0.5, (0.85, 0.92, 1.0), (0.55, 0.78, 1.0)),
        "M2_Luz_Techo_Sur": (14.0, 0.4, (0.85, 0.92, 1.0), (0.55, 0.78, 1.0)),
        "M2_Luz_Consola_O": (6.5, 2.6, (0.55, 0.80, 1.0), (0.50, 0.78, 1.0)),
        "M2_Luz_Consola_E": (6.5, 2.6, (0.55, 0.80, 1.0), (0.50, 0.78, 1.0)),
    }
    lights_anim = []
    for lname, (e_real, e_sim, c_real, c_sim) in light_curves.items():
        lo = bpy.data.objects.get(lname)
        if lo is None or lo.type != "LIGHT":
            continue
        ld = lo.data
        for f, e, c in ((1, e_real, c_real), (5549, e_real, c_real), (5670, e_sim, c_sim), (6240, e_sim, c_sim), (6241, e_real, c_real)):
            ld.energy = float(e)
            ld.color = c
            ld.keyframe_insert(data_path="energy", frame=int(f))
            ld.keyframe_insert(data_path="color", frame=int(f))
        _set_interp_on_data(ld, "energy", "BEZIER")
        _set_interp_on_data(ld, "color", "BEZIER")
        lights_anim.append(lname)

    return {
        "rebased_blinds": rebased,
        "proj_beams": beams_created,
        "opticas_activas": opt_switched,
        "real_objs_switched": len(real_objs),
        "desp_objs_switched": len(desp_objs),
        "screen_mats_animated": scr_anim,
        "lights_animated": lights_anim,
    }


def _setup_door_openings(bpy) -> dict[str, Any]:
    """Oculta puntualmente (CONSTANT) solo las hojas/obstrucciones durante el paso exacto de camara."""
    rules: list[tuple[list[str], list[tuple[int, int]]]] = [
        # Salida Taller Kilo (T5_5: 4141..4230)
        (["Puerta_w_kilo_s_0"], [(4141, 4230)]),
        # Puerta doble principal hacia portico (T3_7: 2371..2520, T5_7: 4321..4410, T5_8: 4411..4500)
        (["IUAC_Puerta_Doble"], [(2371, 2520), (4321, 4500)]),
        # Puerta doble blanca Vestibulo PA -> Pasillo 12 (T5_9: 4501..4590, T5_10: 4591..4680)
        (["Int3A_Puerta_Doble_Blanca"], [(4501, 4680)]),
        # Puerta Aula Alfa (T3_2: 1741..1785) para evitar roce inicial
        (["PasAB_Puerta_Alfa_Hoja"], [(1741, 1785)]),
        # Umbral Simulador APP + Reja roja (T5_12..T5_13: 4771..5040)
        (
            [
                "IUAC_LD2_Vol_APP", "Int6_Esc_Muro_N_O",
                "M5_Arq_PuertaSE_Hoja", "M5_Arq_PuertaSE_ZocaloInox",
                "M5_Arq_PuertaSE_Manilla", "M5_Arq_PuertaSE_Brazo",
                "M5_Arq_PuertaSE_Cierrapuertas", "M5_Arq_SenalRestringida_",
            ],
            [(4771, 5040)],
        ),
        # Muro Norte interior escalera Ojo de Buey / reja roja para paso limpio (T5_12: 4771..4860; visible en F4815)
        (["Int6_Reja_Roja_Norte", "Int6_Reja_Cerradura_Laton"], [(4826, 4852)]),
        # Salida al balconcillo Torre Control (T6_7: 6241..6480)
        (["TWR_Puerta_Hoja", "M2_Puerta_Oeste_Hoja", "M2_Sim_Blackout_"], [(6241, 6480)]),
    ]
    matched: dict[str, list[tuple[int, int]]] = {}
    for subs, intervals in rules:
        low_subs = [s.lower() for s in subs]
        for ob in bpy.data.objects:
            if ob.name.startswith("M2_Sim_Pantalla_") or ob.name.startswith("M2_Sim_Blackout_Sur") or ob.name.startswith("M2_Sim_Blackout_Sobrepuerta"):
                continue
            if any(sub in ob.name.lower() for sub in low_subs):
                cur = matched.setdefault(ob.name, [])
                cur.extend(intervals)

    applied = []
    for name, ivs in matched.items():
        ob = bpy.data.objects.get(name)
        if ob is None:
            continue
        # Merge overlapping intervals
        ivs_sorted = sorted(ivs)
        merged = []
        for s, e in ivs_sorted:
            if merged and s <= merged[-1][1] + 1:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        sched: list[tuple[int, bool]] = [(1, False)]
        for s, e in merged:
            sched.append((s, True))
            sched.append((e + 1, False))
        # Deduplicate keeping last value per frame
        dedup = {}
        for f, h in sched:
            dedup[f] = h
        final_sched = sorted(dedup.items())
        _key_visibility(ob, final_sched)
        applied.append({"obj": name, "intervals": merged})
    return {"count": len(applied), "items": applied}


def main() -> int:
    import bpy
    from mathutils import Vector

    args = parse_args()
    t0 = time.time()
    scene = bpy.context.scene
    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None, "Falta INT_FINAL_Edificio_IUAC_Root en la escena."
    R = root.matrix_world.copy()
    R_inv = R.inverted_safe()

    def bw(x: float, y: float, z: float) -> Vector:
        return R @ Vector((x, y, z))

    _clear_old_sb_col(bpy, scene)
    sb_col = _make_sb_col(bpy, scene)

    scene.render.fps = FPS
    scene.render.fps_base = 1.0
    scene.frame_start = FRAME_START
    scene.frame_end = FRAME_END
    scene.render.resolution_x = RES_X
    scene.render.resolution_y = RES_Y
    scene.render.resolution_percentage = 100

    # Deteccion dinamica de puerta Taller Kilo + camaras QA existentes
    kilo_c, kilo_door_name = _find_door_center_local(bpy.data.objects, R_inv, "Puerta_w_kilo_s_0", (24.50, 17.45, 1.10))
    kilo_x = float(kilo_c.x)
    print(f"[SB_CAM] Puerta Kilo detectada: {kilo_door_name} local=({kilo_c.x:.2f}, {kilo_c.y:.2f}, {kilo_c.z:.2f})", flush=True)

    q61_p, q61_f, q61_r, q61_u, q61_l, q61_src = _get_qa_cam_basis(
        bpy.data.objects, "CAM_M5_QA_01_General_Puerta_SE", bw(-0.90, 27.95, 9.65), bw(-3.80, 32.00, 9.10), 19.0
    )
    q62_p, q62_f, q62_r, q62_u, q62_l, q62_src = _get_qa_cam_basis(
        bpy.data.objects, "CAM_M5_QA_03_PrimerPlano_Radar_VCCS", bw(-2.90, 30.85, 9.32), bw(-2.95, 32.30, 9.12), 34.0
    )
    q65_p, q65_f, q65_r, q65_u, q65_l, q65_src = _get_qa_cam_basis(
        bpy.data.objects, "CAM_M2_QA_08_Sim_Diagonal_Inmersion", bw(-1.65, 29.05, 14.85), bw(-3.60, 32.10, 14.55), 18.0
    )
    q66_p, q66_f, q66_r, q66_u, q66_l, q66_src = _get_qa_cam_basis(
        bpy.data.objects, "CAM_M2_QA_07_Sim_Evaluadores_270", bw(-4.55, 28.75, 15.10), bw(-2.40, 32.00, 14.45), 17.0
    )
    print(f"[SB_CAM] QA cams: 6.1={q61_src}, 6.2={q62_src}, 6.5={q65_src}, 6.6={q66_src}", flush=True)

    # 37 planos continuos (Frames 1..7620 @ 30 FPS = 254 s = 4 min 14 s)
    specs: list[dict[str, Any]] = [
        # --- TOMA 1 (1..300, 10 s) ---
        {
            "name": "T1_Apertura_Satelital", "start": 1, "end": 300, "zone": "exterior_day", "kind": "ext",
            "cam": [bw(15.0, -140.0, 1450.0), bw(15.0, -80.0, 980.0), bw(15.0, -45.0, 620.0), bw(-35.0, -36.0, 220.0), bw(-84.0, -25.0, 42.0)],
            "tgt": [bw(15.0, 50.0, 80.0), bw(15.0, 30.0, 0.0), bw(-4.0, 8.0, 5.0)],
            "lens": [(1, 28.0)], "probe_frame": 150,
        },
        # --- TOMA 2 (301..1620, 44 s) ---
        {
            "name": "T2A_Orbita_Exterior", "start": 301, "end": 1170, "zone": "exterior_day", "kind": "ext",
            "cam": [bw(-88.0, -24.0, 30.0), bw(-44.0, -78.0, 28.0), bw(58.0, -44.0, 26.0), bw(90.0, -10.0, 28.0), bw(52.0, -38.0, 16.0), bw(18.0, -28.0, 7.0), bw(4.5, -16.5, 2.3)],
            "tgt": [bw(-4.0, 8.0, 5.0), bw(4.0, 8.0, 5.0), bw(0.0, 8.0, 5.5), bw(-8.0, 12.0, 5.0), bw(2.0, 4.0, 4.5), bw(-1.8, -1.0, 2.6)],
            "lens": [(301, 28.0), (700, 28.0), (920, 26.0), (1170, 22.0)], "probe_frame": 520,
        },
        {
            "name": "T2B1_FPV_Portal", "start": 1171, "end": 1290, "zone": "staircase_fpv", "kind": "ext",
            "cam": [bw(4.5, -16.5, 2.3), bw(1.8, -10.0, 2.05), bw(-0.4, -4.5, 1.85)],
            "tgt": [bw(-1.8, -1.0, 2.6), bw(-2.2, 0.5, 2.2)],
            "lens": [(1171, 20.0)], "probe_frame": 1190,
        },
        {
            "name": "T2B2_FPV_Escalera1", "start": 1291, "end": 1410, "zone": "staircase_fpv", "kind": "int",
            "cam": [bw(-2.05, 1.35, 1.55), bw(-2.55, -0.10, 2.15), bw(-3.05, -1.55, 2.75)],
            "tgt": [bw(-3.15, -3.40, 2.85), bw(-4.20, -2.90, 3.60)],
            "lens": [(1291, 18.0)], "probe_frame": 1315,
        },
        {
            "name": "T2B3_FPV_Escalera2", "start": 1411, "end": 1530, "zone": "staircase_fpv", "kind": "int",
            "cam": [bw(-4.74, -2.05, 3.88), bw(-4.74, -0.30, 4.72), bw(-4.74, 1.35, 5.48)],
            "tgt": [bw(-4.74, 4.48, 5.75), bw(-4.74, 4.80, 5.85)],
            "lens": [(1411, 20.0)], "probe_frame": 1435,
        },
        {
            "name": "T2B4_Vestibulo_PA", "start": 1531, "end": 1620, "zone": "staircase_fpv", "kind": "int",
            "cam": [bw(-4.30, 1.85, 5.75), bw(-5.25, 2.75, 5.90), bw(-6.40, 3.55, 5.98)],
            "tgt": [bw(-0.28, 2.65, 5.65), bw(-4.00, 3.62, 5.80), bw(-16.00, 3.62, 5.75)],
            "lens": [(1531, 20.0)], "probe_frame": 1545,
        },
        # --- TOMA 3 (1621..2520, 30 s) ---
        {
            "name": "T3_1_PA_Pasillo", "start": 1621, "end": 1740, "zone": "planta_alta", "kind": "int",
            "cam": [bw(-7.20, 3.62, 6.00), bw(-11.00, 3.62, 6.00), bw(-14.80, 3.62, 6.00)],
            "tgt": [bw(-27.70, 3.62, 5.70)], "lens": [(1621, 22.0)], "probe_frame": 1650,
        },
        {
            "name": "T3_2_Aula_Alfa", "start": 1741, "end": 1860, "zone": "planta_alta", "kind": "int",
            "cam": [bw(-15.05, 1.88, 6.12), bw(-15.95, 1.42, 6.12)],
            "tgt": [bw(-20.90, -0.55, 5.55), bw(-21.15, 0.20, 5.60)], "lens": [(1741, 17.5)], "probe_frame": 1790,
        },
        {
            "name": "T3_3_Aula_Bravo", "start": 1861, "end": 1980, "zone": "planta_alta", "kind": "int",
            "cam": [bw(-12.30, -0.80, 6.05), bw(-11.45, -0.32, 6.05)],
            "tgt": [bw(-6.50, 0.55, 5.45), bw(-6.40, 1.20, 5.50)], "lens": [(1861, 17.5)], "probe_frame": 1910,
        },
        {
            "name": "T3_4_Aula_Charlie", "start": 1981, "end": 2130, "zone": "planta_alta", "kind": "int",
            "cam": [bw(-1.90, 6.85, 6.08), bw(-0.85, 7.12, 6.08)],
            "tgt": [bw(4.30, 7.00, 5.65), bw(4.30, 6.75, 5.65)], "lens": [(1981, 21.0)], "probe_frame": 2040,
        },
        {
            "name": "T3_5_Aula_Delta", "start": 2131, "end": 2250, "zone": "planta_alta", "kind": "int",
            "cam": [bw(-3.82, 31.30, 6.25), bw(-3.25, 30.25, 6.20)],
            "tgt": [bw(-1.60, 27.55, 5.55)], "lens": [(2131, 18.0)], "probe_frame": 2170,
        },
        {
            "name": "T3_6_Aula_Eco", "start": 2251, "end": 2370, "zone": "planta_alta", "kind": "int",
            "cam": [bw(-12.95, 25.95, 6.12), bw(-11.85, 26.85, 6.12)],
            "tgt": [bw(-8.40, 30.20, 5.85), bw(-7.65, 29.85, 5.80)], "lens": [(2251, 18.0)], "probe_frame": 2300,
        },
        {
            "name": "T3_7_Recepcion_PB", "start": 2371, "end": 2520, "zone": "pb_02b", "kind": "int",
            "cam": [bw(7.80, 1.15, 1.60), bw(7.20, 3.80, 1.60), bw(6.72, 6.75, 1.60)],
            "tgt": [bw(6.45, 7.60, 1.42), bw(6.25, 12.80, 1.46)], "lens": [(2371, 20.0)], "probe_frame": 2410,
        },
        # --- TOMA 4 (2521..3300, 26 s) ---
        {
            "name": "T4_1_Segunda_Entrada_PB", "start": 2521, "end": 2760, "zone": "pb_02b", "kind": "int",
            "cam": [bw(9.75, 15.95, 1.62), bw(12.20, 15.95, 1.62), bw(14.80, 15.95, 1.62)],
            "tgt": [bw(24.50, 15.95, 1.50)], "lens": [(2521, 22.0)], "probe_frame": 2560,
        },
        {
            "name": "T4_2_Torre_Control", "start": 2761, "end": 3030, "zone": "exterior_day", "kind": "ext",
            "cam": [bw(-7.5, 70.0, 10.0), bw(-5.5, 68.0, 13.0), bw(-1.5, 64.0, 17.5)],
            "tgt": [bw(-3.0, 28.0, 7.2), bw(-3.0, 28.0, 8.6), bw(-3.0, 28.0, 11.0)],
            "lens": [(2761, 28.0)], "probe_frame": 2895,
        },
        {
            "name": "T4_3_Conjunto_Integrado", "start": 3031, "end": 3300, "zone": "exterior_day", "kind": "ext",
            "cam": [bw(-28.0, 76.0, 21.0), bw(-22.0, 74.0, 22.0), bw(-12.0, 72.0, 23.5)],
            "tgt": [bw(12.0, 18.0, 4.5), bw(16.0, 18.0, 4.5), bw(20.0, 18.0, 4.5)],
            "lens": [(3031, 24.0)], "probe_frame": 3165,
        },
        # --- TOMA 5 (3301..5040, 58 s: incluye 8 NUEVAS tomas dron Taller -> Simulador APP) ---
        {
            "name": "T5_1_Hall_PB", "start": 3301, "end": 3480, "zone": "pb_02b", "kind": "int",
            "cam": [bw(13.20, 16.30, 1.62), bw(16.60, 16.30, 1.62), bw(20.00, 16.30, 1.62)],
            "tgt": [bw(26.50, 16.30, 1.50)], "lens": [(3301, 22.0)], "probe_frame": 3350,
        },
        {
            "name": "T5_2_Aula_Mike_IT1", "start": 3481, "end": 3690, "zone": "pb_02b", "kind": "int",
            "cam": [bw(25.95, 26.45, 1.68), bw(27.00, 25.35, 1.65)],
            "tgt": [bw(29.55, 22.15, 1.12), bw(29.35, 23.25, 1.25)], "lens": [(3481, 17.5)], "probe_frame": 3560,
        },
        {
            "name": "T5_3_Aula_India_IT2", "start": 3691, "end": 3900, "zone": "pb_02b", "kind": "int",
            "cam": [bw(16.18, 5.95, 1.66), bw(16.52, 4.70, 1.64)],
            "tgt": [bw(17.00, 1.50, 1.05), bw(16.35, 1.80, 1.15)], "lens": [(3691, 16.5)], "probe_frame": 3760,
        },
        {
            "name": "T5_4_Taller_Kilo", "start": 3901, "end": 4140, "zone": "pb_02b", "kind": "int",
            "cam": [bw(26.05, 18.10, 1.48), bw(26.85, 18.50, 1.45), bw(27.40, 18.95, 1.42)],
            "tgt": [bw(29.10, 19.85, 1.12), bw(28.90, 20.08, 1.08)], "lens": [(3901, 18.0)], "probe_frame": 3960,
        },
        # 8 NUEVAS TOMAS DRON CONTINUAS (Taller Kilo -> Entrada Simulador APP)
        {
            "name": "T5_5_Dron_Salida_Kilo", "start": 4141, "end": 4230, "zone": "pb_02b", "kind": "int",
            "cam": [bw(26.25, 18.25, 1.50), bw(kilo_x, 17.30, 1.62), bw(22.20, 16.05, 1.62)],
            "tgt": [bw(kilo_x, 16.05, 1.55), bw(14.00, 16.05, 1.55)],
            "lens": [(4141, 18.0)], "probe_frame": 4185, "still_name": "v5_5_dron_kilo",
        },
        {
            "name": "T5_6_Dron_Pasillo_PB_Oeste", "start": 4231, "end": 4320, "zone": "pb_02b", "kind": "int",
            "cam": [bw(21.50, 16.05, 1.62), bw(14.50, 16.00, 1.62), bw(8.40, 15.95, 1.62)],
            "tgt": [bw(6.00, 15.95, 1.55), bw(5.60, 11.00, 1.55)],
            "lens": [(4231, 20.0)], "probe_frame": 4275, "still_name": "v5_6_dron_pasillo_pb",
        },
        {
            "name": "T5_7_Dron_Recepcion_Salida", "start": 4321, "end": 4410, "zone": "pb_02b", "kind": "int",
            "cam": [bw(7.85, 11.80, 1.62), bw(8.10, 6.50, 1.62), bw(8.30, 1.15, 1.62)],
            "tgt": [bw(8.15, 3.80, 1.55), bw(8.30, -4.00, 1.62)],
            "lens": [(4321, 19.0)], "probe_frame": 4365, "still_name": "v5_7_dron_recepcion",
        },
        {
            "name": "T5_8_Dron_Portico_Hall_Azul", "start": 4411, "end": 4500, "zone": "staircase_fpv", "kind": "int",
            "cam": [bw(6.80, -1.80, 1.72), bw(2.80, 0.40, 1.72), bw(-1.20, 2.05, 1.70)],
            "tgt": [bw(0.50, 1.50, 1.75), bw(-3.40, 1.60, 1.75)],
            "lens": [(4411, 19.0)], "probe_frame": 4455, "still_name": "v5_8_dron_portal_azul",
        },
        {
            "name": "T5_9_Dron_Escalera_Curva_PA", "start": 4501, "end": 4590, "zone": "staircase_fpv", "kind": "int",
            "cam": [bw(-4.74, -1.80, 4.05), bw(-4.74, 1.20, 5.40), bw(-4.74, 4.20, 5.95)],
            "tgt": [bw(-4.74, 5.50, 5.90), bw(-4.95, 12.00, 5.90)],
            "lens": [(4501, 18.0)], "probe_frame": 4545, "still_name": "v5_9_dron_escalera_curva",
        },
        {
            "name": "T5_10_Dron_Pasillo_12_Norte", "start": 4591, "end": 4680, "zone": "planta_alta", "kind": "int",
            "cam": [bw(-4.98, 6.50, 5.95), bw(-4.98, 15.50, 5.95), bw(-4.98, 23.80, 5.95)],
            "tgt": [bw(-4.98, 21.50, 5.88), bw(-4.98, 26.30, 5.88)],
            "lens": [(4591, 20.0)], "probe_frame": 4635, "still_name": "v5_10_dron_pasillo12",
        },
        {
            "name": "T5_11_Dron_OjoDeBuey_T1_T2", "start": 4681, "end": 4770, "zone": "planta_alta", "kind": "int",
            "cam": [bw(-4.20, 25.45, 5.95), bw(-2.45, 25.45, 6.50), bw(-1.10, 25.10, 7.25), bw(-2.20, 24.10, 7.70)],
            "tgt": [bw(-0.65, 25.35, 6.95), bw(-0.90, 24.15, 7.35), bw(-3.45, 24.10, 8.05)],
            "lens": [(4681, 17.0)], "probe_frame": 4725, "still_name": "v5_11_dron_ojo_buey",
        },
        {
            "name": "T5_12_Dron_Reja_Roja_Piso2", "start": 4771, "end": 4860, "zone": "app_m5", "kind": "int",
            "cam": [bw(-2.80, 25.31, 8.35), bw(-0.85, 25.31, 9.38), bw(-0.72, 26.35, 9.38), bw(-1.55, 26.55, 9.38)],
            "tgt": [bw(-0.72, 25.95, 9.35), bw(-1.45, 26.85, 9.30), bw(-1.60, 31.00, 9.15)],
            "lens": [(4771, 17.5)], "probe_frame": 4815, "still_name": "v5_12_dron_reja_piso2",
        },
        {
            "name": "T5_13_Umbral_Simulador", "start": 4861, "end": 5040, "zone": "app_m5", "kind": "int",
            "cam": [bw(-1.60, 26.45, 9.38), bw(-1.60, 27.55, 9.40), bw(-1.60, 28.60, 9.42)],
            "tgt": [bw(-1.60, 31.80, 9.15)], "lens": [(4861, 18.0)], "probe_frame": 4910,
        },
        # --- TOMA 6 (5041..6480, 48 s: incluye transicion animada persianas/proyectores TWR) ---
        {
            "name": "T6_1_Sala_APP_Inmersion", "start": 5041, "end": 5280, "zone": "app_m5", "kind": "int",
            "cam": [q61_p, q61_p + q61_f * 0.75 - q61_r * 0.35],
            "tgt": [q61_p + q61_f * 4.5], "lens": [(5041, q61_l)], "probe_frame": 5100,
        },
        {
            "name": "T6_2_Detalle_Radar_APP", "start": 5281, "end": 5520, "zone": "app_m5", "kind": "int",
            "cam": [q62_p - q62_r * 0.30, q62_p + q62_r * 0.30],
            "tgt": [q62_p + q62_f * 1.45], "lens": [(5281, q62_l)], "probe_frame": 5400,
        },
        # 2 NUEVAS TOMAS DE TRANSICION EN TORRE DE CONTROL (REAL -> PERSIANAS BAJANDO -> PROYECTORES ACTIVOS)
        {
            "name": "T6_3_TWR_Persianas_Bajando", "start": 5521, "end": 5670, "zone": "twr_transition", "kind": "int",
            "cam": [bw(-1.55, 28.80, 14.78), bw(-2.25, 28.72, 14.80)],
            "tgt": [bw(-3.40, 32.10, 14.95)],
            "lens": [(5521, 17.0)], "probe_frame": 5610, "still_name": "v6_3_twr_persianas",
        },
        {
            "name": "T6_4_TWR_Proyectores_Activos", "start": 5671, "end": 5820, "zone": "twr_transition", "kind": "int",
            "cam": [bw(-2.25, 28.72, 14.80), bw(-3.05, 28.66, 14.78)],
            "tgt": [bw(-3.05, 32.10, 14.85)],
            "lens": [(5671, 17.0)], "probe_frame": 5735, "still_name": "v6_4_twr_proyectores",
        },
        {
            "name": "T6_5_TWR_Sim_Arc", "start": 5821, "end": 6030, "zone": "twr_sim", "kind": "int",
            "cam": [q65_p - q65_r * 0.45, q65_p, q65_p + q65_r * 0.45],
            "tgt": [q65_p + q65_f * 3.6], "lens": [(5821, q65_l)], "probe_frame": 5925,
        },
        {
            "name": "T6_6_TWR_Sim_General", "start": 6031, "end": 6240, "zone": "twr_sim", "kind": "int",
            "cam": [q66_p, q66_p - q66_f * 0.45 + q66_u * 0.18],
            "tgt": [q66_p + q66_f * 4.0], "lens": [(6031, q66_l)], "probe_frame": 6120,
        },
        {
            "name": "T6_7_Salida_Balconcillo", "start": 6241, "end": 6480, "zone": "twr_real_golden", "kind": "int",
            "cam": [bw(-1.85, 29.20, 14.82), bw(-3.65, 29.12, 14.75), bw(-5.15, 29.05, 14.70)],
            "tgt": [bw(-6.20, 29.05, 14.35), bw(-12.50, 29.05, 13.90)],
            "lens": [(6241, 22.0)], "probe_frame": 6280,
        },
        # --- TOMA 7 (6481..7620, 38 s) ---
        {
            "name": "T7_Cierre_Simetrico", "start": 6481, "end": 7620, "zone": "exterior_golden", "kind": "ext",
            "cam": [bw(-12.5, 36.5, 16.0), Vector((-95.0, 48.0, 44.0)), Vector((-160.0, 65.0, 72.0)), Vector((-190.0, 75.0, 82.0)), Vector((-210.0, 82.0, 110.0))],
            "tgt": [bw(-1.5, 28.0, 14.2), Vector((75.0, -25.0, 6.0)), Vector((240.0, -85.0, 46.0)), Vector((260.0, -95.0, 195.0)), Vector((260.0, -95.0, 265.0))],
            "lens": [(6481, 24.0), (6760, 26.0), (7050, 24.0), (7620, 24.0)], "probe_frame": 7050,
        },
    ]

    # Verificar continuidad exacta 1..7620 sin huecos ni solapes
    prev_end = 0
    for sp in specs:
        assert sp["start"] == prev_end + 1, f"Hueco/solape en {sp['name']}: {sp['start']} vs prev_end={prev_end}"
        prev_end = sp["end"]
    assert prev_end == FRAME_END, f"Fin={prev_end} != {FRAME_END}"

    created_meta = []
    cam_objs_by_name = {}
    for sp in specs:
        name = sp["name"]
        f_s, f_e = int(sp["start"]), int(sp["end"])
        cam_pts = sp["cam"]
        tgt_pts = sp["tgt"]

        cd = bpy.data.cameras.new(name=f"CAM_{name}")
        cd.sensor_width = 36.0
        cd.clip_start = 0.08
        cd.clip_end = 60000.0
        cd.lens = float(sp["lens"][0][1])
        co = bpy.data.objects.new(name=f"CAM_{name}", object_data=cd)
        sb_col.objects.link(co)

        if len(cam_pts) == 1:
            co.location = cam_pts[0]
        else:
            p_curve = _make_nurbs_curve(bpy, f"SB_PATH_{name}", cam_pts, sb_col)
            _animate_follow_path(co, p_curve, f_s, f_e)

        tgt = bpy.data.objects.new(name=f"SB_TGT_{name}", object_data=None)
        tgt.empty_display_size = 0.25
        sb_col.objects.link(tgt)
        if len(tgt_pts) == 1:
            tgt.location = tgt_pts[0]
        else:
            t_curve = _make_nurbs_curve(bpy, f"SB_TPATH_{name}", tgt_pts, sb_col)
            _animate_follow_path(tgt, t_curve, f_s, f_e)

        _animate_lens(cd, sp["lens"])
        trk = co.constraints.new(type="TRACK_TO")
        trk.target = tgt
        trk.track_axis = "TRACK_NEGATIVE_Z"
        trk.up_axis = "UP_Y"

        mk = scene.timeline_markers.new(name=name, frame=f_s)
        mk.camera = co

        cam_objs_by_name[name] = co
        created_meta.append({
            "name": name,
            "camera": co.name,
            "start": f_s,
            "end": f_e,
            "frames": f_e - f_s + 1,
            "duration_s": round((f_e - f_s + 1) / float(FPS), 2),
            "zone": sp["zone"],
            "kind": sp["kind"],
            "lens_start": float(sp["lens"][0][1]),
            "probe_frame": int(sp["probe_frame"]),
            "still_name": sp.get("still_name", ""),
        })

    scene.camera = cam_objs_by_name[specs[0]["name"]]

    # Configurar animacion de persianas blackout + proyectores Epson en TWR
    twr_info = _setup_twr_blackout_and_projectors(bpy, sb_col, root, R_inv)
    print(f"[SB_CAM] TWR Blackout+Projectors: {json.dumps(twr_info)}", flush=True)

    # Configurar apertura puntual de puertas/rejas atravesadas
    doors_info = _setup_door_openings(bpy)
    print(f"[SB_CAM] Doors keyframed: {doors_info['count']}", flush=True)

    # Auditoria rapida ray-cast / despeje frontal
    depsgraph = bpy.context.evaluated_depsgraph_get()
    qa_shots = []
    warnings = []
    step = max(5, int(args.bvh_step))
    for sp in specs:
        co = cam_objs_by_name[sp["name"]]
        frames = sorted(set(list(range(sp["start"], sp["end"] + 1, step)) + [sp["start"], sp["probe_frame"], sp["end"]]))
        min_hit = 999.0
        blocks = []
        for f in frames:
            scene.frame_set(f)
            depsgraph.update()
            p = co.matrix_world.translation
            fwd = (co.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
            hit, hloc, _n, _idx, hobj, _m = scene.ray_cast(depsgraph, p, fwd, distance=2.5)
            if hit and hobj is not None:
                hn = hobj.name
                hl = hn.lower()
                if any(k in hl for k in ("vidrio", "glass", "cristal", "projbeam", "beam")):
                    continue
                d = (hloc - p).length
                min_hit = min(min_hit, d)
                if d < 0.35:
                    blocks.append({"frame": int(f), "obj": hn, "dist_m": round(float(d), 3), "pos": [round(float(v), 2) for v in p]})
        if blocks:
            warnings.append({"shot": sp["name"], "zone": sp["zone"], "blocks": blocks[:6]})
        qa_shots.append({
            "name": sp["name"], "zone": sp["zone"], "frames": [sp["start"], sp["end"]],
            "samples": len(frames), "min_front_hit_m": round(float(min_hit), 3) if min_hit < 900 else None,
            "close_blocks": len(blocks),
        })
        print(f"  [QA] {sp['name']:30s} [{sp['start']:4d}..{sp['end']:4d}] min_front={qa_shots[-1]['min_front_hit_m']} close_blocks={len(blocks)}", flush=True)

    qa_p = Path(args.qa_json)
    qa_p.parent.mkdir(parents=True, exist_ok=True)
    qa_report = {
        "fps": FPS,
        "frame_start": FRAME_START,
        "frame_end": FRAME_END,
        "duration_s": round(FRAME_END / float(FPS), 2),
        "shots_count": len(created_meta),
        "kilo_door": kilo_door_name,
        "twr_transition": twr_info,
        "doors_keyframed": doors_info["count"],
        "warnings_count": len(warnings),
        "warnings": warnings,
        "shots": qa_shots,
    }
    qa_p.write_text(json.dumps(qa_report, indent=2, ensure_ascii=False), encoding="utf-8")

    meta_p = Path(args.meta_json) if args.meta_json else (qa_p.parent / "storyboard_shots_meta.json")
    meta_p.write_text(json.dumps({"fps": FPS, "frame_end": FRAME_END, "shots": created_meta}, indent=2, ensure_ascii=False), encoding="utf-8")

    # Reset frame to 1 before saving
    scene.frame_set(1)
    scene.camera = cam_objs_by_name[specs[0]["name"]]
    out_blend = Path(args.output).resolve()
    assert out_blend.name != "10_MAESTRO_REALISMO_L4.blend", "REHUSADO sobrescribir 10_MAESTRO_REALISMO_L4.blend!"
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    print(
        f"[SB_CAM] GUARDADO {out_blend} ({out_blend.stat().st_size / 1048576:.1f} MB) | "
        f"shots={len(created_meta)} | warnings={len(warnings)} | elapsed={time.time() - t0:.1f}s",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
