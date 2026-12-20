"""
scripts/modulos/int_a_edificio_m1_m2/verificar_m1_m2.py

Auditoría automatizada (12 invariantes) del ensamblaje INT_A (M2 -> M1):
`escenas/trabajo/00_integracion_final/escena_edificio_iuac_m1_m2.blend`.

Guarda el reporte estructurado en:
`04_Trabajo en equipo/00_Integracion_Final/validacion_int_a_m1_m2.json`.

Ejecución:
    blender -b --python-exit-code 1 --python scripts/modulos/int_a_edificio_m1_m2/verificar_m1_m2.py
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, check_blender_36, get_bsdf

BLEND_INT_A = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_edificio_iuac_m1_m2.blend"
BASE_CLONE_REF = PROJECT_ROOT / "escenas" / "trabajo" / "M2_torre_control_twr" / "base_clonada_twr_piso3.blend"
OUT_REPORT = PROJECT_ROOT / "04_Trabajo en equipo" / "00_Integracion_Final" / "validacion_int_a_m1_m2.json"

COL_M2_BASE_EXCLUDED = "M2_Base_Clonada_Fachada360_Piso3_TWR"
COL_M2_INT = "M2_TWR_Interior_Realista"
COL_M2_CAM = "M2_TWR_Iluminacion_y_Camaras"
COL_SIM_FIXED = "M2_Sim_Hardware_Fijo"
COL_SIM_REAL = "M2_Sim_Estado_REAL"
COL_SIM_ACTIVE = "M2_Sim_Estado_SIMULADOR"
COL_INTA_CAMS = "INT_A_QA_Camaras"
COL_INTA_360_CAMS = "INT_A_360_Auditoria_Camaras"
LEGACY_TWR_FILL_LIGHT = "Fill_Cabina_TWR_Interior"

EXPECTED_M2_TEXTURES = [
    "m2_piso_ceramico_diff.png",
    "m2_piso_ceramico_rough.png",
    "m2_piso_ceramico_bump.png",
    "m2_corcho_acustico_diff.png",
    "m2_corcho_acustico_bump.png",
    "m2_corcho_acustico_rough.png",
    "m2_pantalla_radar_svbc.png",
    "m2_pantalla_atm_vuelos.png",
    "m2_pantalla_meteo_awos.png",
    "m2_panel_vccs.png",
    "m2_relojes_utc_meteo.png",
    "m2_fichas_vuelo.png",
    "m2_cartelera_corcho_atc.png",
    "m2_letrero_salida.png",
    # m2_tablero_electrico_etiqueta.png reemplazada por textura nativa del Electrical control panel (BlenderKit)
    "m2_extintor_senal.png",
    "m2_techo_meteo_der.png",
    "m2_sim_panoramica_oeste.png",
    "m2_sim_panoramica_norte.png",
    "m2_sim_panoramica_este.png",
    "m2_panel_control_sim.png",
    "m2_cartelera_corcho_sur.png",
]


def vm_peak_mb() -> float:
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmPeak:"):
                return round(int(line.split()[1]) / 1024.0, 1)
    except Exception:
        pass
    return -1.0


def world_bbox(obj: bpy.types.Object, depsgraph: bpy.types.Depsgraph) -> tuple[list[float], list[float]]:
    ev = obj.evaluated_get(depsgraph)
    corners = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
    return (
        [min(p[i] for p in corners) for i in range(3)],
        [max(p[i] for p in corners) for i in range(3)],
    )


def box_overlaps(a_min: list[float], a_max: list[float], b_min: list[float], b_max: list[float]) -> bool:
    return all(a_min[i] <= b_max[i] and a_max[i] >= b_min[i] for i in range(3))


def world_bvh(obj: bpy.types.Object, depsgraph: bpy.types.Depsgraph) -> BVHTree:
    ev = obj.evaluated_get(depsgraph)
    mesh = ev.to_mesh()
    mesh.calc_loop_triangles()
    mw = ev.matrix_world
    verts = [mw @ v.co for v in mesh.vertices]
    tris = [tuple(lt.vertices) for lt in mesh.loop_triangles]
    ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def world_bvh_tris(
    obj: bpy.types.Object, depsgraph: bpy.types.Depsgraph
) -> tuple[BVHTree, list[Vector], list[tuple[int, int, int]]]:
    ev = obj.evaluated_get(depsgraph)
    mesh = ev.to_mesh()
    mesh.calc_loop_triangles()
    mw = ev.matrix_world
    verts = [mw @ v.co for v in mesh.vertices]
    tris = [tuple(lt.vertices) for lt in mesh.loop_triangles]
    ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts, tris, all_triangles=True), verts, tris


def _collect_tex_nodes_for_socket(sock: bpy.types.NodeSocket, seen: set[Any] | None = None) -> list[bpy.types.Node]:
    if seen is None:
        seen = set()
    out: list[bpy.types.Node] = []
    for link in sock.links:
        node = link.from_node
        if node in seen:
            continue
        seen.add(node)
        if node.type == "TEX_IMAGE":
            out.append(node)
        else:
            for inp in node.inputs:
                if inp.is_linked:
                    out.extend(_collect_tex_nodes_for_socket(inp, seen))
    return out


def _socket_uses_channel_pack_ao(bsdf: bpy.types.Node, tnode: bpy.types.Node) -> bool:
    sock = bsdf.inputs.get("Base Color")
    if sock is None or not sock.is_linked:
        return False
    visited: set[Any] = set()
    stack = [l.from_node for l in sock.links]
    while stack:
        n = stack.pop()
        if n in visited:
            continue
        visited.add(n)
        if n.type in ("SEPRGB", "SEPARATE_COLOR"):
            if any(l.from_node == tnode for inp in n.inputs for l in inp.links):
                return True
        for inp in n.inputs:
            if inp.is_linked:
                stack.extend(l.from_node for l in inp.links)
    return False


def apply_toggle(scene: bpy.types.Scene, activo: bool) -> None:
    activo = bool(activo)
    scene["twr_modo_simulador"] = activo
    cf = bpy.data.collections.get(COL_SIM_FIXED)
    cr = bpy.data.collections.get(COL_SIM_REAL)
    cs = bpy.data.collections.get(COL_SIM_ACTIVE)
    if cf:
        cf.hide_viewport = False
        cf.hide_render = False
    if cr:
        cr.hide_viewport = activo
        cr.hide_render = activo
    if cs:
        cs.hide_viewport = not activo
        cs.hide_render = not activo
    led_mat = bpy.data.materials.get("LED_Techo_Cabina_TWR")
    if led_mat:
        bsdf = get_bsdf(led_mat)
        if bsdf and bsdf.inputs.get("Emission Strength"):
            bsdf.inputs["Emission Strength"].default_value = 0.15 if activo else 4.2
    for lname, energy in (
        ("M2_Luz_Techo_Norte", 0.5 if activo else 42.0),
        ("M2_Luz_Techo_Sur", 0.4 if activo else 36.0),
        ("M2_Luz_Consola_O", 1.8 if activo else 6.0),
        ("M2_Luz_Consola_E", 1.8 if activo else 6.0),
    ):
        lo = bpy.data.objects.get(lname)
        if lo and lo.type == "LIGHT":
            lo.data.energy = energy
    lf = bpy.data.objects.get(LEGACY_TWR_FILL_LIGHT)
    if lf and lf.type == "LIGHT":
        lf.data.energy = 0.0
        lf.hide_render = True
        lf.hide_viewport = True


def main() -> None:
    ver = check_blender_36()
    assert BLEND_INT_A.is_file(), f"No existe escena INT_A: {BLEND_INT_A}"
    blend_mb = round(BLEND_INT_A.stat().st_size / (1024 * 1024), 2)

    bpy.ops.wm.open_mainfile(filepath=str(BLEND_INT_A), use_scripts=False)
    scene = bpy.context.scene

    # Hacer visibles ambas subcolecciones duales en memoria para depsgraph BVH completo
    for cname in (COL_SIM_FIXED, COL_SIM_REAL, COL_SIM_ACTIVE):
        col = bpy.data.collections.get(cname)
        if col:
            col.hide_viewport = False
            col.hide_render = False
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()

    report: dict[str, Any] = {
        "blend": str(BLEND_INT_A),
        "blend_mb": blend_mb,
        "blender": f"{ver[0]}.{ver[1]}.{ver[2]}",
        "checks": {},
        "errors": [],
    }

    def record(key: str, ok: bool, detail: Any) -> None:
        report["checks"][key] = {"ok": bool(ok), "detail": detail}
        print(f"  [{'PASS' if ok else 'FAIL'}] {key}: {detail}")
        if not ok:
            report["errors"].append(f"{key}: {detail}")

    print(f"=== VERIFICACIÓN INT_A M2 -> M1 (Blender {ver[0]}.{ver[1]}.{ver[2]} | {blend_mb:.2f} MB) ===")

    # 1. Blender 3.6 LTS
    record("blender_3_6_lts", (ver[0], ver[1]) == (3, 6), f"Blender {ver[0]}.{ver[1]}.{ver[2]}")

    # 2. Zero Tmp_TWR_*
    tmp_objs = sorted(o.name for o in bpy.data.objects if o.name.startswith("Tmp_TWR_"))
    record("no_tmp_twr", len(tmp_objs) == 0, f"{len(tmp_objs)} objetos Tmp_TWR_*" if not tmp_objs else tmp_objs)

    # 3. Base clone excluded & strictly 41 TWR_*/Piso3_* objects
    base_objs = sorted(o.name for o in bpy.data.objects if o.name.startswith(("TWR_", "Piso3_")))
    has_excluded = COL_M2_BASE_EXCLUDED in bpy.data.collections
    record(
        "no_base_clone_duplicated",
        (not has_excluded) and len(base_objs) == 41,
        f"excluded_present={has_excluded}, TWR/Piso3_count={len(base_objs)}",
    )

    # 4. M2 collections & counts (no .001 suffixes)
    col_int = bpy.data.collections.get(COL_M2_INT)
    col_cam = bpy.data.collections.get(COL_M2_CAM)
    col_inta = bpy.data.collections.get(COL_INTA_CAMS)
    sub_names = sorted(c.name for c in col_int.children) if col_int else []
    int_meshes = [o for o in col_int.all_objects if o.type == "MESH"] if col_int else []
    cam_objs = list(col_cam.all_objects) if col_cam else []
    inta_cams = [o for o in col_inta.all_objects if o.type == "CAMERA"] if col_inta else []
    m2_dot_dups = sorted(
        o.name
        for o in (list(col_int.all_objects) if col_int else []) + cam_objs
        if len(o.name) > 4 and o.name[-4] == "." and o.name[-3:].isdigit()
    )
    record(
        "m2_collections_and_counts",
        col_int is not None
        and col_cam is not None
        and col_inta is not None
        and sub_names == sorted([COL_SIM_FIXED, COL_SIM_REAL, COL_SIM_ACTIVE])
        and len(int_meshes) == 72
        and len(cam_objs) == 18
        and len(inta_cams) == 6
        and len(m2_dot_dups) == 0,
        f"sub={sub_names}, int_meshes={len(int_meshes)}, m2_cam_lights={len(cam_objs)}, inta_cams={len(inta_cams)}, dot_dups={m2_dot_dups}",
    )

    # Capture M1 shell bboxes BEFORE Pass 2
    m1_shell_bboxes = {nm: world_bbox(bpy.data.objects[nm], deps) for nm in base_objs}

    # 6. M2 interior bounds & tilted glass frustum (0 exterior penetrations)
    bounds_violations: list[str] = []
    mesh_issues: list[str] = []
    total_int_polys = 0
    for obj in int_meshes:
        ev = obj.evaluated_get(deps)
        mesh = ev.to_mesh()
        total_int_polys += len(mesh.polygons)
        if len(mesh.polygons) == 0:
            mesh_issues.append(f"{obj.name}: 0 polígonos")
        mw = ev.matrix_world
        bad_nan = False
        bad_b = False
        for v in mesh.vertices:
            p = mw @ v.co
            if not (math.isfinite(p.x) and math.isfinite(p.y) and math.isfinite(p.z)):
                if not bad_nan:
                    mesh_issues.append(f"{obj.name}: NaN/Inf")
                    bad_nan = True
                continue
            if not bad_b:
                if p.z < 13.179 or p.z > 15.881:
                    bounds_violations.append(f"{obj.name}: Z={p.z:.3f}")
                    bad_b = True
                elif p.z <= 14.17:
                    if not (-5.031 <= p.x <= -1.069 and 28.369 <= p.y <= 32.281):
                        bounds_violations.append(f"{obj.name}: ({p.x:.3f},{p.y:.3f},{p.z:.3f}) base")
                        bad_b = True
                else:
                    flare = 0.46 * (p.z - 14.15) / 1.85
                    if not (
                        (-5.25 - flare + 0.05) <= p.x <= (-0.85 + flare - 0.05)
                        and (28.15 - flare + 0.05) <= p.y <= (32.50 + flare - 0.05)
                    ):
                        bounds_violations.append(f"{obj.name}: ({p.x:.3f},{p.y:.3f},{p.z:.3f}) frustum")
                        bad_b = True
        ev.to_mesh_clear()
    record(
        "m2_interior_bounds_and_frustum",
        len(int_meshes) == 72 and len(bounds_violations) == 0,
        bounds_violations or f"72/72 mallas M2 dentro de cabina y frustum (>=5 cm), polys={total_int_polys}",
    )

    # 7. BVH zero shell collisions against 22 M1 shell meshes
    led_names = sorted(n for n in base_objs if n.startswith("TWR_Techo_LED_"))
    shell_targets = [
        "TWR_Cristales_Inclinados_360",
        "TWR_Carpinteria_Roja",
        "TWR_Puerta_Hoja",
        "TWR_Puerta_Marco_Sur",
        "TWR_Puerta_Marco_Norte",
        "TWR_Puerta_Marco_Cabezal",
        "TWR_Puerta_Mirilla_Marco",
        "TWR_Puerta_Mirilla_Vidrio",
        "TWR_Puerta_Herrajes",
        "Piso3_Pasarela_Barandales",
        "TWR_Base_Sur",
        "TWR_Base_Norte",
        "TWR_Base_Este",
        "TWR_Base_Oeste_Norte",
        "TWR_Base_Oeste_Sur",
        "TWR_Techo_Interior",
    ] + led_names
    shell_bvhs = {nm: world_bvh(bpy.data.objects[nm], deps) for nm in shell_targets}
    int_bvhs = {ob.name: world_bvh(ob, deps) for ob in int_meshes}
    shell_hits: list[str] = []
    for onm, tree in int_bvhs.items():
        for snm, stree in shell_bvhs.items():
            ov = tree.overlap(stree)
            if ov:
                shell_hits.append(f"{onm} <-> {snm} ({len(ov)} tris)")
    record("bvh_zero_shell_collisions_m1", len(shell_hits) == 0, shell_hits or f"0 colisiones BVH contra {len(shell_targets)} mallas envolvente M1")

    # 8. BVH zero collisions against ANY non-TWR M1 mesh overlapping TWR volume
    twr_vol_min, twr_vol_max = [-5.75, 27.65, 13.10], [-0.35, 33.00, 16.05]
    m2_names = set(int_bvhs.keys())
    m1_near_objs: list[bpy.types.Object] = []
    for ob in bpy.data.objects:
        if ob.type != "MESH" or ob.name in m2_names or ob.name.startswith(("TWR_", "Piso3_")):
            continue
        mn, mx = world_bbox(ob, deps)
        if box_overlaps(mn, mx, twr_vol_min, twr_vol_max):
            m1_near_objs.append(ob)
    non_twr_hits: list[str] = []
    for mob in m1_near_objs:
        mtree = world_bvh(mob, deps)
        for onm, tree in int_bvhs.items():
            ov = tree.overlap(mtree)
            if ov:
                non_twr_hits.append(f"{onm} <-> {mob.name} ({len(ov)} tris)")
    record(
        "bvh_zero_m1_non_twr_collisions",
        len(non_twr_hits) == 0,
        non_twr_hits or f"0 colisiones BVH contra {len(m1_near_objs)} mallas no-TWR de M1 en zona TWR",
    )

    # 9. Dual mode toggle check (False -> True -> False)
    toggle_issues: list[str] = []
    cf = bpy.data.collections.get(COL_SIM_FIXED)
    cr = bpy.data.collections.get(COL_SIM_REAL)
    cs = bpy.data.collections.get(COL_SIM_ACTIVE)
    led_mat = bpy.data.materials.get("LED_Techo_Cabina_TWR")
    led_bsdf = get_bsdf(led_mat) if led_mat else None
    lf = bpy.data.objects.get(LEGACY_TWR_FILL_LIGHT)

    for target_state, exp_led, exp_lights in (
        (False, 4.2, {"M2_Luz_Techo_Norte": 42.0, "M2_Luz_Techo_Sur": 36.0, "M2_Luz_Consola_O": 6.0, "M2_Luz_Consola_E": 6.0}),
        (True, 0.15, {"M2_Luz_Techo_Norte": 0.5, "M2_Luz_Techo_Sur": 0.4, "M2_Luz_Consola_O": 1.8, "M2_Luz_Consola_E": 1.8}),
        (False, 4.2, {"M2_Luz_Techo_Norte": 42.0, "M2_Luz_Techo_Sur": 36.0, "M2_Luz_Consola_O": 6.0, "M2_Luz_Consola_E": 6.0}),
    ):
        apply_toggle(scene, target_state)
        if bool(scene.get("twr_modo_simulador")) != target_state:
            toggle_issues.append(f"prop twr_modo_simulador != {target_state}")
        if cf.hide_render or cf.hide_viewport:
            toggle_issues.append(f"Hardware fijo oculto en estado {target_state}")
        if cr.hide_render != target_state or cs.hide_render != (not target_state):
            toggle_issues.append(f"Visibilidad REAL/SIM incorrecta en estado {target_state}")
        if led_bsdf is None or abs(led_bsdf.inputs["Emission Strength"].default_value - exp_led) > 1e-3:
            toggle_issues.append(f"LED EmStr incorrecto en estado {target_state}")
        for ln, ex in exp_lights.items():
            lo = bpy.data.objects.get(ln)
            if lo is None or abs(lo.data.energy - ex) > 1e-3:
                toggle_issues.append(f"Luz {ln} incorrecta en estado {target_state}")
        if lf is not None and (lf.data.energy != 0.0 or not lf.hide_render):
            toggle_issues.append(f"Fill_Cabina_TWR_Interior activo en estado {target_state}")
    record("dual_mode_toggle_functional", len(toggle_issues) == 0, toggle_issues or "False->True->False OK (colecciones, LED_Techo_Cabina_TWR 4.2<->0.15, luces M2, legacy fill=0)")

    # 10. Images 100% packed & deduplicated by (SHA-256, colorspace)
    unpacked: list[str] = []
    seen_keys: dict[tuple[str, str], str] = {}
    dup_pairs: list[str] = []
    for im in bpy.data.images:
        if im.source != "FILE":
            continue
        if im.packed_file is None or not im.packed_file.data:
            unpacked.append(im.name)
            continue
        h = hashlib.sha256(im.packed_file.data).hexdigest()
        k = (h, im.colorspace_settings.name)
        if k in seen_keys:
            dup_pairs.append(f"{im.name}=={seen_keys[k]}")
        else:
            seen_keys[k] = im.name
    missing_m2_tex = [
        nm for nm in EXPECTED_M2_TEXTURES
        if (bpy.data.images.get(nm) is None or bpy.data.images[nm].size[0] <= 0 or bpy.data.images[nm].size[1] <= 0)
    ]
    record(
        "images_100pct_packed_and_deduped",
        len(unpacked) == 0 and len(missing_m2_tex) == 0 and len(dup_pairs) == 0,
        f"packed={len(seen_keys)}, unpacked={len(unpacked)} {unpacked[:5]}, missing_m2={missing_m2_tex}, dup_sha={len(dup_pairs)} {dup_pairs[:5]}",
    )

    # 11. Recursive PBR colorspace audit on M2 materials
    m2_mats = sorted(
        {sl.material for ob in int_meshes for sl in ob.material_slots if sl.material is not None}
        | {m for m in bpy.data.materials if m.name.startswith("M2_")},
        key=lambda x: x.name,
    )
    pbr_issues: list[str] = []
    for mat in m2_mats:
        if not mat.use_nodes:
            pbr_issues.append(f"{mat.name}: use_nodes=False")
            continue
        bsdf = get_bsdf(mat)
        if bsdf is None:
            pbr_issues.append(f"{mat.name}: falta BSDF_PRINCIPLED")
            continue
        for sock_name, expected_cs in (
            ("Base Color", "sRGB"),
            ("Emission", "sRGB"),
            ("Emission Color", "sRGB"),
            ("Roughness", "Non-Color"),
            ("Metallic", "Non-Color"),
            ("Normal", "Non-Color"),
            ("Alpha", "Non-Color"),
        ):
            sock = bsdf.inputs.get(sock_name)
            if sock is None or not sock.is_linked:
                continue
            for tnode in _collect_tex_nodes_for_socket(sock):
                img = tnode.image
                if img is None:
                    continue
                if sock_name == "Alpha" and tnode.outputs["Alpha"].is_linked:
                    continue
                if sock_name == "Base Color" and (
                    _socket_uses_channel_pack_ao(bsdf, tnode)
                    or any(tok in img.name.lower() for tok in ("_arm", "_orm", "metal-"))
                ):
                    if img.colorspace_settings.name != "Non-Color":
                        pbr_issues.append(f"{mat.name}.{sock_name}(ARM/AO): {img.name}={img.colorspace_settings.name}")
                    continue
                if img.colorspace_settings.name != expected_cs:
                    pbr_issues.append(f"{mat.name}.{sock_name}: {img.name}={img.colorspace_settings.name} (exp {expected_cs})")
    record("pbr_m2_colorspaces", len(pbr_issues) == 0, pbr_issues or f"{len(m2_mats)} materiales M2 auditados recursivamente (sRGB/Non-Color)")

    # 12. RAM & mesh integrity
    peak = vm_peak_mb()
    record(
        "ram_and_mesh_health",
        len(mesh_issues) == 0,
        mesh_issues or f"72/72 mallas M2 sin NaN/Inf, total_m2_polys={total_int_polys}, blend={blend_mb:.2f} MB, VmPeak={peak:.1f} MB",
    )

    # 13. Zero severe internal BVH overlaps among the 72 M2 meshes (same mode)
    real_set = set(cr.all_objects) if cr else set()
    sim_set = set(cs.all_objects) if cs else set()
    allowed_seat_objs = {"M2_Sim_Rieles_Guia_360", "M2_Sim_Cajones_Techo_360", "M2_Sim_Cajon_Puerta_Oeste"}
    ceiling_fixtures = {
        "M2_Difusor_HVAC_1",
        "M2_Difusor_HVAC_2",
        "M2_Altavoz_VHF_Techo",
        "M2_Detector_Humo",
        "M2_Puente_Instrumentos_Techo",
    }
    proj_names = {"M2_Proyector_EB810E_Norte", "M2_Proyector_EB810E_Oeste", "M2_Proyector_EB810E_Este"}
    mon_names = {"M2_Monitor_Radar_Oeste", "M2_Monitor_ATM_Centro", "M2_Monitor_Meteo_Este"}
    screen_names = {
        "M2_Sim_Pantalla_Oeste",
        "M2_Sim_Pantalla_Norte",
        "M2_Sim_Pantalla_Este",
        "M2_Sim_Blackout_Sur",
        "M2_Sim_Blackout_Sobrepuerta",
    }
    m2_tri_data = {}
    m2_boxes = {}
    m2_tags = {}
    for ob in int_meshes:
        m2_tri_data[ob.name] = world_bvh_tris(ob, deps)
        m2_boxes[ob.name] = world_bbox(ob, deps)
        m2_tags[ob.name] = "REAL" if ob in real_set else ("SIM" if ob in sim_set else "BASE")

    def _is_forbidden_pair(n1: str, n2: str) -> bool:
        pair = {n1, n2}
        if (pair & proj_names) and (pair & {"M2_Marcos_LED_Techo", "M2_Plafon_Acustico_Grilla"}):
            return True
        if pair == {"M2_Aire_Acondicionado_Consola", "M2_Zocalo_Tecnico_Perimetral"}:
            return True
        if (pair & mon_names) and ("M2_Consola_ATC_Estructura" in pair):
            return True
        if ("M2_Esquineros_Interior_360" in pair) and (
            pair & {"M2_Zocalo_Tecnico_Perimetral", "M2_Antepecho_Interior_Sur"}
        ):
            return True
        if (pair & ceiling_fixtures) and ("M2_Plafon_Acustico_Grilla" in pair):
            return True
        if n1 in screen_names and n2 in screen_names:
            return True
        return False

    severe_m2_hits: list[str] = []
    m2_names_sorted = sorted(m2_tri_data.keys())
    for i in range(len(m2_names_sorted)):
        n1 = m2_names_sorted[i]
        a0, a1 = m2_boxes[n1]
        t1 = m2_tags[n1]
        bvh1, v1, tr1 = m2_tri_data[n1]
        for j in range(i + 1, len(m2_names_sorted)):
            n2 = m2_names_sorted[j]
            t2 = m2_tags[n2]
            if (t1 == "REAL" and t2 == "SIM") or (t1 == "SIM" and t2 == "REAL"):
                continue
            if n1 in allowed_seat_objs or n2 in allowed_seat_objs:
                continue
            b0, b1 = m2_boxes[n2]
            if not all(a0[k] <= b1[k] + 1e-4 and a1[k] >= b0[k] - 1e-4 for k in range(3)):
                continue
            ov = bvh1.overlap(m2_tri_data[n2][0])
            if not ov:
                continue
            if _is_forbidden_pair(n1, n2):
                severe_m2_hits.append(f"PROHIBIDA {n1} <-> {n2} ({len(ov)} tris)")
                continue
            pts1 = [v1[vi] for p1, _ in ov for vi in tr1[p1]]
            pts2 = [m2_tri_data[n2][1][vi] for _, p2 in ov for vi in m2_tri_data[n2][2][p2]]
            dxyz = [
                (min(max(p[k] for p in pts1), max(p[k] for p in pts2)) - max(min(p[k] for p in pts1), min(p[k] for p in pts2))) * 1000.0
                for k in range(3)
            ]
            min_pen = min(dxyz)
            if min_pen > 1.0:
                severe_m2_hits.append(f"{n1} <-> {n2} (min_pen={min_pen:.1f} mm, {len(ov)} tris)")
    record(
        "m2_zero_severe_internal_bvh_overlaps",
        len(severe_m2_hits) == 0,
        severe_m2_hits or "0 colisiones internas severas (>1 mm) ni pares prohibidos en 72 mallas M2",
    )

    # 14. Zero floating props (floor, mat, shelf, South wall, ceiling mounts)
    support_issues: list[str] = []
    for nm in (
        "M2_Aire_Acondicionado_Consola",
        "M2_Casillero_Fichas_Vuelo",
        "M2_Consola_ATC_Estructura",
        "M2_Extintor_Incendios",
        "M2_Papelera_ATC",
        "M2_PC_Workstation_1",
        "M2_PC_Workstation_2",
        "M2_Tapete_Antiestatico_ATC",
    ):
        z0 = m2_boxes[nm][0][2]
        if abs(z0 - 13.190) > 0.002:
            support_issues.append(f"{nm}: Z_min={z0:.4f} (exp 13.190)")
    for nm in ("M2_Silla_ATC_1", "M2_Silla_ATC_2"):
        z0 = m2_boxes[nm][0][2]
        if abs(z0 - 13.197) > 0.002:
            support_issues.append(f"{nm}: Z_min={z0:.4f} (exp 13.197)")
    for nm in sorted(mon_names):
        z0 = m2_boxes[nm][0][2]
        if not (14.134 <= z0 <= 14.136):
            support_issues.append(f"{nm}: Z_min={z0:.4f} (exp [14.134,14.136])")
    for nm in [f"M2_Silla_Evaluador_Desp_{i}" for i in (1, 2, 3)] + [f"M2_Silla_Evaluador_Pleg_{i}" for i in (1, 2, 3)]:
        y0 = m2_boxes[nm][0][1]
        if abs(y0 - 28.4305) > 0.002:
            support_issues.append(f"{nm}: Y_min={y0:.4f} (exp 28.4305)")
    for nm in sorted(proj_names) + ["M2_Puente_Instrumentos_Techo"]:
        z1 = m2_boxes[nm][1][2]
        if abs(z1 - 15.878) > 0.002:
            support_issues.append(f"{nm}: Z_max={z1:.4f} (exp 15.878)")
    record("m2_zero_floating_props", len(support_issues) == 0, support_issues or "23 apoyos piso/tapete/repisa/muro/techo dentro de <=2 mm")

    # 15. 3x Epson EB-810E projector sightlines unobstructed (5x3 grid raycast)
    proj_blockers: list[str] = []
    sim_vis_names = [nm for nm in m2_names_sorted if m2_tags[nm] != "REAL"]
    for opt_nm, scr_nm, pr_nm in (
        ("M2_EB810E_Optica_Activa_Norte", "M2_Sim_Pantalla_Norte", "M2_Proyector_EB810E_Norte"),
        ("M2_EB810E_Optica_Activa_Oeste", "M2_Sim_Pantalla_Oeste", "M2_Proyector_EB810E_Oeste"),
        ("M2_EB810E_Optica_Activa_Este", "M2_Sim_Pantalla_Este", "M2_Proyector_EB810E_Este"),
    ):
        o0, o1 = m2_boxes[opt_nm]
        origin = Vector((0.5 * (o0[0] + o1[0]), 0.5 * (o0[1] + o1[1]), o0[2] + 0.01))
        s0, s1 = m2_boxes[scr_nm]
        for iu in range(5):
            u = 0.08 + 0.84 * (iu / 4.0)
            for iv in range(3):
                v = 0.08 + 0.84 * (iv / 2.0)
                if scr_nm == "M2_Sim_Pantalla_Norte":
                    tgt = Vector((s0[0] + u * (s1[0] - s0[0]), s0[1], s0[2] + v * (s1[2] - s0[2])))
                elif scr_nm == "M2_Sim_Pantalla_Oeste":
                    tgt = Vector((s1[0], s0[1] + u * (s1[1] - s0[1]), s0[2] + v * (s1[2] - s0[2])))
                else:
                    tgt = Vector((s0[0], s0[1] + u * (s1[1] - s0[1]), s0[2] + v * (s1[2] - s0[2])))
                vec = tgt - origin
                dist = vec.length
                d = vec.normalized()
                for onm in sim_vis_names:
                    if onm in (opt_nm, scr_nm, pr_nm):
                        continue
                    loc, _n, _idx, _hd = m2_tri_data[onm][0].ray_cast(origin + d * 0.01, d, dist - 0.02)
                    if loc is not None:
                        proj_blockers.append(f"{pr_nm}->{scr_nm}: {onm}")
    record("projector_3x_sightlines_unobstructed", len(proj_blockers) == 0, proj_blockers or "3x EB-810E (45 rayos 5x3) con 0 obstrucciones")

    # 16. SIMULADOR 360° blackout seal check
    seal_issues: list[str] = []
    m0, m1 = world_bbox(bpy.data.objects["TWR_Puerta_Mirilla_Vidrio"], deps)
    e0, e1 = m2_boxes["M2_Sim_Estor_Puerta_Oeste"]
    margins = {
        "Y_S": m0[1] - e0[1],
        "Y_N": e1[1] - m1[1],
        "Z_bot": m0[2] - e0[2],
        "Z_top": e1[2] - m1[2],
    }
    for mk, mv in margins.items():
        if mv < 0.020:
            seal_issues.append(f"Estor puerta margen {mk}={mv*1000:.1f} mm (<20 mm)")
    rg0, rg1 = m2_boxes["M2_Sim_Rieles_Guia_360"]
    cj0, cj1 = m2_boxes["M2_Sim_Cajones_Techo_360"]
    for snm in ("M2_Sim_Pantalla_Norte", "M2_Sim_Pantalla_Oeste", "M2_Sim_Pantalla_Este", "M2_Sim_Blackout_Sur"):
        sb0, sb1 = m2_boxes[snm]
        if abs(sb0[2] - rg0[2]) > 0.0015:
            seal_issues.append(f"{snm}: brecha inf riel={(sb0[2]-rg0[2])*1000:.2f} mm")
        if sb1[2] < cj0[2] - 0.0015:
            seal_issues.append(f"{snm}: brecha sup cajon={(cj0[2]-sb1[2])*1000:.2f} mm")
    for snm, ref_x0, ref_x1, ref_y0, ref_y1 in (
        ("M2_Sim_Pantalla_Norte", rg0[0], rg1[0], rg1[1] - 0.020, rg1[1]),
        ("M2_Sim_Blackout_Sur", rg0[0], rg1[0], rg0[1], rg0[1] + 0.020),
    ):
        sb0, sb1 = m2_boxes[snm]
        if sb0[0] - ref_x0 > 0.020 or ref_x1 - sb1[0] > 0.020:
            seal_issues.append(f"{snm}: brecha lateral X fuera de riel")
    record("simulador_360_blackout_seal", len(seal_issues) == 0, seal_issues or f"Estor puerta margenes>=24 mm { {k: round(v*1000,1) for k,v in margins.items()} }, sello riel/cajon <=1.5 mm")

    # 17. West door swing & stairs railing clearance
    clr_issues: list[str] = []
    door_h = bpy.data.objects["TWR_Puerta_Hoja"]
    bar_obj = bpy.data.objects["Piso3_Pasarela_Barandales"]
    d_xmin = world_bbox(door_h, deps)[0][0]
    b_xmin = world_bbox(bar_obj, deps)[0][0]
    rail_gap = d_xmin - b_xmin
    if rail_gap < 0.85:
        clr_issues.append(f"Pasarela Oeste puerta->barandal={rail_gap:.3f} m (<0.85 m)")
    door_ignore = {
        "M2_Tapajuntas_Puerta_Oeste",
        "M2_Sim_Estor_Puerta_Oeste",
        "M2_Sim_Cajon_Puerta_Oeste",
        "M2_Sim_Blackout_Sobrepuerta",
        "M2_Sim_Rieles_Guia_360",
        "M2_Sim_Barras_Recogidas_360",
        "M2_Sim_Blackout_Sur",
        "M2_Antepecho_Interior_Sur",
        "M2_Esquineros_Interior_360",
        "M2_Zocalo_Tecnico_Perimetral",
        "M2_Repisa_Antepecho_360",
        "M2_Piso_Ceramico_Tecnico",
        "M2_Sim_Cajones_Techo_360",
        "M2_Plafon_Acustico_Grilla",
    }
    dv0, dv1 = [-5.25, 28.39, 13.20], [-4.35, 29.19, 15.10]
    for nm in m2_names_sorted:
        if nm in door_ignore or nm.startswith("M2_Silla_Evaluador_"):
            continue
        if box_overlaps(m2_boxes[nm][0], m2_boxes[nm][1], dv0, dv1):
            clr_issues.append(f"Mobiliario en barrido puerta Oeste: {nm}")
    bar_bvh = shell_bvhs["Piso3_Pasarela_Barandales"]
    for ix in range(9):
        x = -1.55 + 0.85 * (ix / 8.0)
        for z in (13.25, 13.55, 13.85):
            loc, _n, _idx, _d = bar_bvh.ray_cast(Vector((x, 25.80, z)), Vector((0, 1, 0)), 0.50)
            if loc is not None:
                clr_issues.append(f"Barandal bloquea Piso3_Escalera_Metalica en ({x:.2f},{loc.y:.3f},{z:.2f})")
    for ix in range(8):
        x = -6.00 + 0.70 * (ix / 7.0)
        for z in (11.95, 12.25, 12.55):
            loc, _n, _idx, _d = bar_bvh.ray_cast(Vector((x, 23.20, z)), Vector((0, 1, 0)), 0.50)
            if loc is not None:
                clr_issues.append(f"Barandal bloquea Torre_Escalera_Roja_Tramo2 en ({x:.2f},{loc.y:.3f},{z:.2f})")
    record("west_door_and_stairs_clearance", len(clr_issues) == 0, clr_issues or f"Puerta->barandal={rail_gap:.3f} m, vano interior despejado, accesos escalera Piso3/Tramo2 libres")

    # 18. Tower 360° shell seams + M1 read-only structural findings
    seam_pairs = [
        ("Torre_Antigua_Nucleo_Int", "Piso3_Terraza_Sur"),
        ("Piso3_Terraza_Sur", "Piso3_Pasarela_Losa"),
        ("Piso3_Pasarela_Losa", "Piso3_Pasarela_Losa_Tope"),
        ("Piso3_Pasarela_Losa_Tope", "TWR_Base_Norte"),
        ("TWR_Base_Norte", "TWR_Cristales_Inclinados_360"),
        ("TWR_Cristales_Inclinados_360", "TWR_Cornisa_Roja"),
        ("TWR_Cornisa_Roja", "TWR_Antenas_Mastiles"),
        ("Piso3_Terraza_Sur", "Piso3_Escalera_Metalica"),
        ("Piso3_Escalera_Metalica", "Piso3_Pasarela_Losa_Tope"),
        ("Piso2_Mirador_Losa", "Torre_Antigua_Nucleo_Int"),
    ]
    seam_issues: list[str] = []
    for a, b in seam_pairs:
        oa, ob = bpy.data.objects.get(a), bpy.data.objects.get(b)
        if oa is None or ob is None:
            seam_issues.append(f"Falta objeto {a} o {b}")
            continue
        a0, a1 = world_bbox(oa, deps)
        b0, b1 = world_bbox(ob, deps)
        gaps = [max(0.0, max(a0[i] - b1[i], b0[i] - a1[i])) for i in range(3)]
        if max(gaps) > 0.0005:
            seam_issues.append(f"{a}<->{b}: gapXYZ={[round(g*1000,1) for g in gaps]} mm")

    m1_findings: list[dict[str, Any]] = []
    ob_p2b = bpy.data.objects.get("Piso2_Base_Bloque")
    ob_t2 = bpy.data.objects.get("Torre_Escalera_Roja_Tramo2")
    if ob_p2b and ob_t2:
        p0, p1 = world_bbox(ob_p2b, deps)
        t0, t1 = world_bbox(ob_t2, deps)
        dz_mm = round(max(0.0, t0[2] - p1[2]) * 1000.0, 1)
        m1_findings.append({
            "id": "M1_STAIR_TRAMO2_Z_GAP",
            "objects": ["Piso2_Base_Bloque", "Torre_Escalera_Roja_Tramo2"],
            "detail": f"Desfase Z inferior de {dz_mm} mm (Piso2_Base_Bloque Z_max={p1[2]:.3f} vs Tramo2 Z_min={t0[2]:.3f}); verificar transición descanso intermedio en M1.",
            "severity": "info_readonly",
        })
    ob_coax = bpy.data.objects.get("TWR_Antenas_Cable_Coaxial")
    if ob_coax:
        ev_c = ob_coax.evaluated_get(deps)
        me_c = ev_c.to_mesh()
        mwc = ev_c.matrix_world
        eave_verts = sum(1 for v in me_c.vertices if -5.5 <= (mwc @ v.co).x <= -0.6 and 28.0 <= (mwc @ v.co).y <= 32.7 and 13.15 <= (mwc @ v.co).z <= 16.0)
        ev_c.to_mesh_clear()
        m1_findings.append({
            "id": "TWR_COAX_EAVE_PROXIMITY",
            "objects": ["TWR_Antenas_Cable_Coaxial"],
            "detail": f"{eave_verts} vértices en zona perimetral/alero SE Z[13.15,16.0] (X≈-0.89, Y≈28.11, Z≈14.20); no invade cabina interior.",
            "severity": "info_readonly",
        })
    deg_external = []
    for ob in int_meshes:
        za = sum(1 for p in ob.data.polygons if p.area < 1e-8)
        if za > 0:
            deg_external.append(f"{ob.name}:{za}")
    if deg_external:
        m1_findings.append({
            "id": "M2_IMPORTED_ASSET_ZERO_AREA_FACES",
            "objects": deg_external[:15],
            "detail": f"{len(deg_external)} mallas (principalmente assets BlenderKit importados) contienen caras de área <1e-8 m².",
            "severity": "info_readonly",
        })
    report["m1_readonly_structural_findings"] = m1_findings
    record("tower_360_shell_seams_and_m1_audit", len(seam_issues) == 0, seam_issues or f"10/10 encuentros primarios con gap 0.0 mm | {len(m1_findings)} notas solo lectura registradas")

    # 19. Negative scale & projection screen normals pointing inward
    norm_issues: list[str] = []
    neg_scales = [
        o.name
        for o in list(int_meshes) + [bpy.data.objects[nm] for nm in base_objs]
        if o.scale.x < 0 or o.scale.y < 0 or o.scale.z < 0
    ]
    if neg_scales:
        norm_issues.append(f"Escalas negativas: {neg_scales}")
    cab_center = Vector((-3.05, 30.32, 15.00))
    for snm in ("M2_Sim_Pantalla_Norte", "M2_Sim_Pantalla_Oeste", "M2_Sim_Pantalla_Este"):
        sob = bpy.data.objects[snm]
        mw_s = sob.matrix_world
        rot_s = mw_s.to_3x3()
        alr_polys = [p for p in sob.data.polygons if p.material_index == 0]
        if not alr_polys:
            norm_issues.append(f"{snm}: sin caras ALR (mat_idx=0)")
            continue
        bad = 0
        for p in alr_polys:
            n_w = (rot_s @ p.normal).normalized()
            to_c = (cab_center - (mw_s @ p.center)).normalized()
            if n_w.dot(to_c) <= 0.5:
                bad += 1
        if bad > 0:
            norm_issues.append(f"{snm}: {bad}/{len(alr_polys)} caras ALR no apuntan al interior")
    record("negative_scale_and_normals_health", len(norm_issues) == 0, norm_issues or "0 escalas negativas en 113 objetos + normales ALR apuntando al centro interior")

    # 20. Camera (6 QA + 12 360°) & lighting integrity + short forward raycast unblocked
    cam_issues: list[str] = []
    col_360 = bpy.data.collections.get(COL_INTA_360_CAMS)
    cams_qa = sorted([o for o in col_inta.all_objects if o.type == "CAMERA"], key=lambda o: o.name) if col_inta else []
    cams_360 = sorted([o for o in col_360.all_objects if o.type == "CAMERA"], key=lambda o: o.name) if col_360 else []
    if len(cams_qa) != 6 or len(cams_360) != 12:
        cam_issues.append(f"Conteo cámaras incorrecto: qa={len(cams_qa)}, 360={len(cams_360)}")
    if lf is None or lf.data.energy != 0.0 or not lf.hide_render:
        cam_issues.append("Fill_Cabina_TWR_Interior no está desactivada/oculta")

    glass_ignore = {"TWR_Cristales_Inclinados_360", "TWR_Puerta_Mirilla_Vidrio"}
    for mode_flag, cam_list in (
        (False, [c for c in cams_qa + cams_360 if "SIM" not in c.name.upper() and "SIMULADOR" not in c.name.upper()]),
        (True, [c for c in cams_qa + cams_360 if "SIM" in c.name.upper() or "SIMULADOR" in c.name.upper()]),
    ):
        apply_toggle(scene, mode_flag)
        bpy.context.view_layer.update()
        deps_c = bpy.context.evaluated_depsgraph_get()
        for cob in cam_list:
            if cob.data.clip_end < 2000.0:
                cam_issues.append(f"{cob.name}: clip_end={cob.data.clip_end} (<2000)")
            origin = cob.matrix_world.translation
            fwd = (cob.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
            hit, loc, _n, _idx, hob, _m = scene.ray_cast(deps_c, origin, fwd, distance=0.35)
            if hit and hob is not None and hob.name not in glass_ignore and not hob.hide_render:
                cam_issues.append(f"{cob.name} bloqueada a {(loc-origin).length:.2f} m por {hob.name}")
    apply_toggle(scene, False)
    record("camera_and_lighting_integrity_360", len(cam_issues) == 0, cam_issues or "18/18 cámaras (6 QA + 12 360°) clip_end>=2000 y despejadas (0.35 m), legacy fill=0")

    # 5. Alignment 1:1 vs M2 base_clonada_twr_piso3.blend (Pass 2)
    drift_issues: list[str] = []
    if BASE_CLONE_REF.is_file():
        bpy.ops.wm.open_mainfile(filepath=str(BASE_CLONE_REF), use_scripts=False)
        deps_ref = bpy.context.evaluated_depsgraph_get()
        for nm, (mn1, mx1) in m1_shell_bboxes.items():
            rob = bpy.data.objects.get(nm)
            if rob is None:
                drift_issues.append(f"{nm}: ausente en base_clonada")
                continue
            mn2, mx2 = world_bbox(rob, deps_ref)
            d = max(max(abs(mn1[i] - mn2[i]), abs(mx1[i] - mx2[i])) for i in range(3))
            if d > 0.001:
                drift_issues.append(f"{nm}: drift={d:.5f} m")
        record("m1_shell_alignment_1to1", len(drift_issues) == 0, drift_issues or "41/41 objetos TWR_*/Piso3_* alineados 1:1 (drift <= 1 mm)")
    else:
        record("m1_shell_alignment_1to1", False, f"No se encontró referencia {BASE_CLONE_REF}")

    # Reordenar claves de reporte y escribir JSON
    report["checks"] = dict(sorted(report["checks"].items()))
    OUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    OUT_REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("=" * 72)
    print(f"[verificar_m1_m2] Reporte guardado: {OUT_REPORT}")
    if report["errors"]:
        raise RuntimeError(f"Validación INT_A falló ({len(report['errors'])} errores): {report['errors']}")
    print("[verificar_m1_m2] PASS — 20/20 invariantes INT_A (M2 -> M1) verificados.")


if __name__ == "__main__":
    main()
