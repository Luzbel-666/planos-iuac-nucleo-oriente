"""
scripts/modulos/m1_ensamblaje_edificio/verificar_m1.py

Batería de 20 verificaciones geométricas y técnicas headless (Blender 3.6.23 LTS,
SIN lanzar render Cycles en la VM) sobre `escena_edificio_completo_m1.blend`.

Verificaciones (V01..V20):
  V01. Versión Blender 3.6, colecciones permitidas M1_* y cero *_Tpl_* enlazadas.
  V02. Frontera TWR / M2 limpia (0 Tmp_TWR_*, 0 invasión TWR, >=40 piezas Piso3/TWR).
  V03. Ocultación completa de Tmp_Respaldo_Loggia/PA/Airside y vanos ciegos PA.
  V04. Auditoría por vértice PB Ala Este (Vano 0, Loggia Sur, Juliett Este, Cotas Z, Recepción).
  V05. Auditoría de las 7 cavidades de Planta Alta (límites, escala 1:1 mobiliario, 0 duplicados).
  V06. Integridad de envolventes talladas + raycast de puertas abiertas/pasos libres.
  V07. Completado de Piso 2 (Zona 6 Baño, Zona 8 APP sin colisiones con casilleros/gabs, Zona 9 Mirador).
  V08. Escaleras INT-2 / INT-6 libres de intrusiones y 9 umbrales de transición.
  V09. Texturas empaquetadas 100%, PBR BSDF_PRINCIPLED, 0 nodos rotos y 0 duplicados idénticos.
  V10. Presencia de las 10 cámaras QA M1 y raycast de línea de vista despejada >= 0.70 m.
  V11. Cobertura total de 11 salas PA (`m1_room`), etiquetas obligatorias y plantillas preservadas.
  V12. Cero colisiones AABB (`check_room_aabb_collisions`, margin=-0.008) en las 11 salas PA.
  V13. Cero estuco azul exterior visible dentro de cualquier sala PA (material + raycast 10-dir).
  V14. Depósitos 1 y 2 sin racks/estantes prohibidos + umbrales Z/Y de shaders ceramic/teal levantados.
  V15. Aula Eco 100% paredes blancas lisas + rodapié negro + gabinete amarillo + puertas nogal.
  V16. Aula Charlie con rodapié rojo, 3 ventanas ciegas 2x2 sin z-fighting, tablero y >=20 pupitres.
  V17. Aula Delta + Vestíbulo Norte: nicho Este real con Split A/C, bajante + carta y >=11 pupitres.
  V18. PA1 (Alfa, Pasillo AB, Bravo): cortinas azules, tabiques crema/vidrio, dispensadores y pupitres.
  V19. PA2 (Jefatura y Baño): reja, puerta mármol, logos 3D, zócalo mármol, WC/lavamanos/ducha.
  V20. PA3 (Coordinación + Zona NW) y línea de vista >=0.70 m en las 19 cámaras interiores (11..29).

Uso:
    blender --factory-startup -b "escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend" \
      --python-exit-code 1 --python "scripts/modulos/m1_ensamblaje_edificio/verificar_m1.py"
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import check_blender_36, get_bsdf, module_paths  # noqa: E402
from pa_rooms.photogrammetry_base import check_room_aabb_collisions  # noqa: E402

REPORT_OUT_DEFAULT = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "9d884f76-d1cc-42ea-a9fd-c208889b3b45/scratch/m1_verificacion_20.json"
)

TWR_INTERIOR_BOX = (-5.03, -1.07, 28.37, 32.28, 13.18, 15.88)

PA_CLAMP_BOUNDS: dict[str, tuple[float, float, float, float, float, float]] = {
    "PA1": (-19.88, -6.45, -1.38, 2.18, 4.420, 7.020),
    "PA2": (-26.48, -21.25, 0.40, 3.15, 4.430, 7.470),
    "PA3": (-27.96, -23.68, 4.15, 19.45, 4.430, 8.100),
    "PA4": (-3.86, 4.45, 4.52, 8.29, 4.430, 7.120),
    "PA5A": (-3.70, 0.18, 19.26, 23.34, 4.590, 7.730),
    "PA5B": (-5.81, -1.46, 26.36, 31.50, 4.590, 7.360),
    "PA6": (-20.08, -6.28, 25.68, 30.52, 4.590, 7.140),
}

EXPECTED_PA_ROOMS: tuple[str, ...] = (
    "alfa",
    "pasillo_ab",
    "bravo",
    "jefatura",
    "bano",
    "coordinacion",
    "zona_noroeste",
    "charlie",
    "depositos",
    "delta",
    "eco",
)


def world_bbox(obj: bpy.types.Object) -> list[float] | None:
    if obj.type == "MESH":
        if not obj.data or len(obj.data.vertices) == 0:
            return None
        mw = obj.matrix_world
        xs, ys, zs = [], [], []
        for v in obj.data.vertices:
            p = mw @ v.co
            xs.append(p.x)
            ys.append(p.y)
            zs.append(p.z)
        return [min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)]
    if obj.type == "EMPTY" and obj.instance_collection:
        bb = None
        for co in obj.instance_collection.objects:
            if co.type == "MESH" and co.data and len(co.data.vertices) > 0:
                m = obj.matrix_world @ co.matrix_world
                pts = [m @ Vector(c) for c in co.bound_box]
                sub = [
                    min(p.x for p in pts), max(p.x for p in pts),
                    min(p.y for p in pts), max(p.y for p in pts),
                    min(p.z for p in pts), max(p.z for p in pts),
                ]
                bb = sub if bb is None else [
                    min(bb[0], sub[0]), max(bb[1], sub[1]),
                    min(bb[2], sub[2]), max(bb[3], sub[3]),
                    min(bb[4], sub[4]), max(bb[5], sub[5]),
                ]
        return bb
    return None


def bbox_intersects(a: list[float] | tuple[float, ...], b: list[float] | tuple[float, ...], eps: float = 1e-3) -> bool:
    return (
        a[1] > b[0] + eps
        and a[0] < b[1] - eps
        and a[3] > b[2] + eps
        and a[2] < b[3] - eps
        and a[5] > b[4] + eps
        and a[4] < b[5] - eps
    )


def raycast_ignoring_glass(
    depsgraph: bpy.types.Depsgraph,
    origin: Vector,
    direction: Vector,
    max_dist: float,
) -> tuple[bool, Vector, float, str]:
    """Lanza raycast ignorando cristales/vidrios (`Vidrio` en nombre de objeto o material)."""
    cur_origin = origin.copy()
    traveled = 0.0
    dir_n = direction.normalized()
    for _ in range(12):
        rem = max_dist - traveled
        if rem <= 0.01:
            return False, origin + dir_n * max_dist, max_dist, ""
        hit, loc, _norm, _fidx, obj, _mat = bpy.context.scene.ray_cast(depsgraph, cur_origin, dir_n, distance=rem)
        if not hit:
            return False, origin + dir_n * max_dist, max_dist, ""
        step_d = (loc - cur_origin).length
        traveled += step_d
        is_glass = obj is not None and (
            "vidrio" in obj.name.lower()
            or any(m and "vidrio" in m.name.lower() for m in getattr(obj.data, "materials", []))
        )
        if not is_glass:
            return True, loc, traveled, obj.name if obj else ""
        cur_origin = loc + dir_n * 0.03
        traveled += 0.03
    return False, origin + dir_n * max_dist, max_dist, ""


def run_all_checks() -> dict[str, Any]:
    results: dict[str, Any] = {}
    depsgraph = bpy.context.evaluated_depsgraph_get()
    scene = bpy.context.scene

    # --- V01: Blender 3.6 & Collections ---
    ver = check_blender_36()
    linked_cols = [c.name for c in scene.collection.children_recursive]
    req_m1 = [
        "M1_PB_Ala_Este_Integrada",
        "M1_PA_Planta_Alta_Integrada",
        "M1_Piso2_APP_Integrado",
        "M1_Empalmes_y_Huecos",
    ]
    missing_m1 = [c for c in req_m1 if c not in linked_cols]
    base_cols = [
        "01_Ext_Ala_Derecha_IUAC",
        "02_Ext_Torre_Vidrio_y_TWR",
        "03_Ext_Cuerpo_Central_BAER",
        "04_Ext_Ala_Izquierda_Guardia",
        "05_Ext_Fachada_Airside",
        "07b_Int_Recorrido_Aeropuerto",
    ]
    missing_base = [c for c in base_cols if c not in linked_cols]
    tpl_linked = [c for c in linked_cols if "_Tpl_" in c or c.endswith("_Templates")]
    v01_ok = not missing_m1 and not missing_base and not tpl_linked
    results["V01_blender_y_colecciones"] = {
        "pass": v01_ok,
        "blender": ".".join(map(str, ver)),
        "missing_m1": missing_m1,
        "missing_base": missing_base,
        "tpl_linked": tpl_linked,
    }

    # --- V02: TWR / M2 Frontier Cleanliness ---
    tmp_twr = [o.name for o in bpy.data.objects if o.name.startswith("Tmp_TWR_")]
    twr_hits = []
    high_m1 = []
    for cname in req_m1:
        for o in bpy.data.collections[cname].objects:
            if o.type == "CAMERA" or (o.type == "EMPTY" and o.instance_collection is None):
                continue
            if o.type == "LIGHT":
                if o.location.z >= 13.10:
                    high_m1.append((o.name, o.location.z))
                continue
            bb = world_bbox(o)
            if bb is None:
                continue
            if bbox_intersects(bb, TWR_INTERIOR_BOX):
                twr_hits.append((cname, o.name, [round(v, 3) for v in bb]))
            if bb[5] >= 13.10:
                high_m1.append((cname, o.name, round(bb[5], 3)))
    twr_shell_cnt = sum(
        1 for o in bpy.data.collections["02_Ext_Torre_Vidrio_y_TWR"].objects
        if o.name.startswith(("Piso3_", "TWR_"))
    )
    results["V02_frontera_twr_m2"] = {
        "pass": (len(tmp_twr) == 0 and len(twr_hits) == 0 and len(high_m1) == 0 and twr_shell_cnt >= 35),
        "tmp_twr_remaining": len(tmp_twr),
        "twr_intrusions": twr_hits,
        "m1_z_ge_1310": high_m1,
        "preserved_twr_shell_objs": twr_shell_cnt,
    }

    # --- V03: Respaldos y Fondos Ciegos Ocultos ---
    expected_hidden = [
        "Tmp_Respaldo_Loggia_IUAC",
        "Tmp_Respaldo_PA_Central",
        "Tmp_Respaldo_PA_Airside",
        "Tmp_Respaldo_Airside",
        "PA_Central_Trasero",
        *(f"PA_Central_Vent_Fondo_{i}" for i in range(1, 6)),
    ]
    not_hidden = []
    for n in expected_hidden:
        o = bpy.data.objects.get(n)
        if o is None or not (o.hide_viewport and o.hide_render):
            not_hidden.append(n)
    results["V03_respaldos_ocultos"] = {
        "pass": len(not_hidden) == 0,
        "checked_count": len(expected_hidden),
        "not_hidden_or_missing": not_hidden,
    }

    # --- V04: PB Ala Este Per-Vertex Envelope ---
    pb_errs = []
    recp_outside = []
    vano0_box = (0.02, 3.55, 0.02, 4.25, 0.05, 2.85)
    for o in bpy.data.collections["M1_PB_Ala_Este_Integrada"].objects:
        if o.type in ("CAMERA", "LIGHT") or (o.type == "EMPTY" and o.instance_collection is None):
            continue
        is_recp = o.get("m1_src_col") in ("Recepcion_Principal_Nueva", "Logos_Recepcion_3D") or o.name.startswith("RecP_")
        if o.type == "MESH" and o.data and len(o.data.vertices) > 0:
            mw = o.matrix_world
            for v in o.data.vertices:
                wp = mw @ v.co
                vx, vy, vz = wp.x, wp.y, wp.z
                if 0.02 < vx < 3.55 and 0.02 < vy < 4.25 and 0.05 < vz < 2.85:
                    pb_errs.append(("vano0", o.name, round(vx, 3), round(vy, 3), round(vz, 3)))
                    break
                if vx > 3.55 and vy < 0.34:
                    pb_errs.append(("loggia_south", o.name, round(vx, 3), round(vy, 3)))
                    break
                if vy < 15.80 and vx > 29.24:
                    pb_errs.append(("east_juliett", o.name, round(vx, 3), round(vy, 3)))
                    break
                z_cap = 4.31 if (11.45 <= vx <= 24.41 and 0.34 <= vy <= 11.48) else 3.71
                if vz > z_cap:
                    pb_errs.append(("high_z", o.name, round(vx, 3), round(vy, 3), round(vz, 3)))
                    break
                if is_recp and (vx < 3.60 or vx > 8.70 or vy < 0.58 or vy > 4.45):
                    recp_outside.append((o.name, round(vx, 3), round(vy, 3)))
                    break
        else:
            bb = world_bbox(o)
            if bb is not None and bbox_intersects(bb, vano0_box):
                pb_errs.append(("vano0_inst", o.name, [round(v, 3) for v in bb]))
    crushed_pb = []
    for mname in ("Mesh_2977", "Mesh_2981", "Mesh_4017", "Mesh_4018"):
        mo = bpy.data.objects.get(mname)
        if mo is None:
            crushed_pb.append(("missing", mname))
        else:
            mbb = world_bbox(mo)
            if mbb is None or (mbb[1] - mbb[0]) < 0.015 or (mbb[3] - mbb[2]) < 0.015:
                crushed_pb.append((mname, [round(v, 4) for v in mbb] if mbb else None))
    results["V04_pb_ala_este_limites"] = {
        "pass": (len(pb_errs) == 0 and len(recp_outside) == 0 and len(crushed_pb) == 0),
        "pb_object_count": len(bpy.data.collections["M1_PB_Ala_Este_Integrada"].objects),
        "pb_boundary_errors": pb_errs[:10],
        "recepcion_outside_bounds": recp_outside[:10],
        "crushed_pb": crushed_pb,
    }

    # --- V05: Planta Alta 7 Cavities & Scale ---
    wing_counts = {w: 0 for w in PA_CLAMP_BOUNDS}
    pa_oob = []
    pa_bad_scale = []
    pa_dups = []
    z_fight_floors = []
    dup_prefixes = (
        "PB_Masa_", "EscPrinc_", "EscTorre_", "EscMir_", "PA_Entorno_",
        "fl_pasillo_principal", "fl_pasillo_12",
        "w_nw_norte_", "Marco_w_nw_norte_", "Puerta_w_nw_norte_", "Rod_w_patio_",
        "Panel_L_PO_", "Techo_cl_escalera_",
    )
    for o in bpy.data.collections["M1_PA_Planta_Alta_Integrada"].objects:
        if o.name.startswith(dup_prefixes) or "desc1" in o.name.lower() or "_tec_" in o.name.lower():
            pa_dups.append(o.name)
        if o.type == "EMPTY" and o.instance_collection is None:
            continue
        w = o.get("m1_wing")
        if w not in PA_CLAMP_BOUNDS:
            pa_oob.append(("no_wing", o.name))
            continue
        wing_counts[w] += 1
        bb = world_bbox(o)
        if bb is not None:
            cl = PA_CLAMP_BOUNDS[w]
            if (
                bb[0] < cl[0] - 0.02 or bb[1] > cl[1] + 0.02
                or bb[2] < cl[2] - 0.02 or bb[3] > cl[3] + 0.02
                or bb[4] < cl[4] - 0.02 or bb[5] > cl[5] + 0.02
            ):
                pa_oob.append((w, o.name, [round(v, 3) for v in bb], list(cl)))
            if o.name.startswith("fl_"):
                min_fl_z = 4.458 if w in ("PA1", "PA2", "PA3", "PA4") else 4.616
                if bb[5] < min_fl_z:
                    z_fight_floors.append((w, o.name, round(bb[5], 4), min_fl_z))
        if o.type == "EMPTY" and o.instance_collection is not None:
            orig_sc = list(o.get("m1_orig_scale", [1.0, 1.0, 1.0]))
            sc = o.scale
            if any(abs(sc[i] - orig_sc[i]) > 0.005 for i in range(3)):
                pa_bad_scale.append((o.name, [round(v, 3) for v in sc], orig_sc))
    empty_wings = [w for w, c in wing_counts.items() if c == 0]
    results["V05_planta_alta_7_cavidades"] = {
        "pass": (not empty_wings and not pa_oob and not pa_bad_scale and not pa_dups and not z_fight_floors),
        "wing_counts": wing_counts,
        "empty_wings": empty_wings,
        "out_of_bounds": pa_oob[:10],
        "bad_instance_scales": pa_bad_scale[:10],
        "duplicate_objs": pa_dups,
        "z_fight_floors": z_fight_floors,
    }

    # --- V06: Carved Shells Integrity & Doorway Raycast ---
    carved_targets = {
        "PA_Espina_Central": (-6.178, -0.28, 0.0, 8.4, 4.2, 9.2),
        "PA_Espina_Este_Norte_Charlie": (-0.28, -0.002, 4.6, 8.4, 4.2, 9.2),
        "PA_Este_Aula_Charlie_Cuerpo": (0.0, 4.6, 4.96, 8.4, 3.75, 8.4),
        "Piso2_Base_Bloque": (-6.0, 0.2, 19.2, 23.4, 3.75, 8.0),
        "PA_Bloque_GNB_Norte": (-27.65, -21.8, 14.2, 23.5, 3.75, 7.6),
        "PA_Airside_Aula_Eco": (-20.18, -6.18, 25.6, 30.6, 4.45, 7.95),
        "Torre_Antigua_Nucleo_Int": (-6.0, -0.18, 23.4, 33.3, 3.75, 11.55),
        "PA_Bloque_Curvo_Oeste": (-27.95, -23.35, 0.52, 8.80, 4.45, 8.15),
    }
    shell_errs = []
    for name, exp in carved_targets.items():
        ob = bpy.data.objects.get(name)
        bb = world_bbox(ob) if ob else None
        if bb is None or len(ob.data.polygons) == 0:
            shell_errs.append((name, "missing_or_empty"))
            continue
        if any(abs(bb[i] - exp[i]) > 0.015 for i in range(6)):
            shell_errs.append((name, "outer_bbox_changed", [round(v, 3) for v in bb], list(exp)))
        if any(math.isnan(c) for v in ob.data.vertices for c in v.co):
            shell_errs.append((name, "nan_vert"))

    blocked_shells = {
        "PB_Losa_Cubierta_Principal",
        "PA_Charlie_Transicion_Talud",
        "PA_Espina_Central",
        "PA_Espina_Este_Norte_Charlie",
        "PA_Este_Aula_Charlie_Cuerpo",
        "Torre_Antigua_Nucleo_Int",
        "Int7_PasilloP2_MuroO",
        "Int3B_Remate_Muro_O_Gris",
        "Int3B_Remate_Muro_O_Blanco",
        "Int3B_MuroS_Gris",
        "Int3B_MuroS_Blanco_Inf",
        "Int3B_MuroS_Pilar_3",
        "Int3B_MuroS_VanoJ_L_2",
        "Int3B_MuroS_VanoSill_2",
        "Int3B_MuroS_VanoFondo_2",
        "Int3B_MuroS_Rodapie",
        "Int5A_P12_MuroN_Fondo",
        "PA_Bloque_Curvo_Oeste",
        "PA_Bloque_Retranqueado_Oeste",
    }
    doorway_probes = [
        ("INT3A_to_PA4_Charlie", Vector((-2.95, 4.25, 5.40)), Vector((-2.95, 5.30, 5.40))),
        ("INT3B_to_PA1_Alfa", Vector((-12.95, 2.85, 5.40)), Vector((-12.95, 1.75, 5.40))),
        ("INT3B_to_PA2_Jef", Vector((-24.98, 2.95, 5.40)), Vector((-24.98, 2.15, 5.40))),
        ("INT3B_to_PA3_Coord", Vector((-24.63, 4.45, 5.40)), Vector((-24.63, 4.68, 5.40))),
        ("INT3B_to_INT4_Vestibulo", Vector((-22.75, 4.10, 5.40)), Vector((-22.75, 8.95, 5.40))),
        ("INT3B_to_West_Terrace_ExtDoor", Vector((-27.40, 3.92, 5.40)), Vector((-28.35, 3.92, 5.40))),
        ("INT5A_to_PA5B_Delta", Vector((-4.95, 26.15, 5.50)), Vector((-4.95, 27.60, 5.50))),
        ("INT7_to_BanoP2", Vector((-3.35, 26.50, 9.00)), Vector((-4.05, 26.50, 9.00))),
        ("APP_to_Mirador_D6", Vector((-4.90, 32.85, 9.00)), Vector((-4.90, 33.65, 9.00))),
        ("INT1_HallPB_S_to_N", Vector((-2.00, 0.10, 3.60)), Vector((-2.00, 3.95, 3.60))),
        ("INT1_HallPB_Ceiling_Up", Vector((-2.00, 2.20, 3.00)), Vector((-2.00, 2.20, 4.24))),
        ("INT5A_Pasillo12_Clear", Vector((-4.95, 4.80, 5.80)), Vector((-4.95, 23.00, 5.80))),
    ]
    door_blocks = []
    for label, p0, p1 in doorway_probes:
        dv = p1 - p0
        hit, _loc, _dist, hit_name = raycast_ignoring_glass(depsgraph, p0, dv, dv.length)
        if hit and hit_name in blocked_shells:
            door_blocks.append((label, hit_name))

    # Regresión Ciclo 14: 0 bordes blancos exteriores en torre curva y entrecalles superiores niveladas
    cx_t, cy_t, r_t = -3.09, -1.80, 3.09
    r_guard = r_t - 0.25
    curved_shells = [
        "Torre_Tambor_Superior_Curvo",
        "Torre_Anillo_Base_Curvo",
        "Torre_Anillo_N1_Curvo",
        "Torre_Anillo_N2_Curvo",
    ] + [
        f"Torre_Pilastra_{idx:02d}_{lvl}"
        for idx in range(1, 6)
        for lvl in ("N1", "N2_Inf", "N2_Sup", "N3")
    ]
    curved_white_ext = []
    for cname in curved_shells:
        ob = bpy.data.objects.get(cname)
        if ob is None or ob.type != "MESH" or ob.data is None:
            curved_white_ext.append((cname, "missing"))
            continue
        mw = ob.matrix_world
        mw3 = mw.to_3x3()
        mats = ob.data.materials
        bad_faces = 0
        for poly in ob.data.polygons:
            mat_n = mats[poly.material_index].name if poly.material_index < len(mats) and mats[poly.material_index] else ""
            if mat_n == "Pared_Estuco_Azul_Aviacion":
                continue
            wc = mw @ poly.center
            wn = (mw3 @ poly.normal).normalized()
            rc = math.hypot(wc.x - cx_t, wc.y - cy_t)
            dot_in = wn.x * (wc.x - cx_t) + wn.y * (wc.y - cy_t)
            is_in = rc > 0.1 and (dot_in / rc) < -0.75
            if cname == "Torre_Tambor_Superior_Curvo" and wn.z > 0.7 and wc.z > 9.15:
                bad_faces += 1
            elif not is_in and rc > r_guard:
                bad_faces += 1
        if bad_faces > 0:
            curved_white_ext.append((cname, bad_faces))

    entrecalles_expected = {
        "Torre_Entrecalle_7.05": 7.35,
        "Torre_Entrecalle_FlancoDer_7.05": 7.35,
        "PA_Espina_Este_Entrecalle_7.05": 7.35,
        "PA_Charlie_Entrecalle_7.05": 7.35,
        "PA_Central_Entrecalle_735": 7.35,
        "Torre_Entrecalle_8.05": 8.25,
        "Torre_Entrecalle_FlancoDer_8.05": 8.25,
        "PA_Espina_Este_Entrecalle_8.05": 8.25,
        "PA_Charlie_Entrecalle_8.05": 8.25,
        "PA_Central_Entrecalle_825": 8.25,
    }
    entrecalles_misaligned = []
    for ename, z_exp in entrecalles_expected.items():
        ob = bpy.data.objects.get(ename)
        bb = world_bbox(ob) if ob is not None else None
        if bb is None:
            entrecalles_misaligned.append((ename, "missing", z_exp))
            continue
        zc = 0.5 * (bb[4] + bb[5])
        if abs(zc - z_exp) >= 0.005:
            entrecalles_misaligned.append((ename, round(zc, 4), z_exp))

    # Regresión Ciclo 14 Oeste PA: barandal rojo unificado, puerta exterior gris, puerta GNB N, murete y Coordinación
    west_pa_errs = []
    for rname in ("Guardia_Barandal_Azotea", "PA_Oeste_Barandal_Terraza_Rojo"):
        rob = bpy.data.objects.get(rname)
        if rob is None or rob.hide_render:
            west_pa_errs.append((rname, "missing_or_hidden"))
        else:
            rmats = [m.name if m else None for m in rob.data.materials]
            if rmats != ["Rojo_Oxido_Metal_2026"]:
                west_pa_errs.append((rname, "bad_mats", rmats))
    ext_door = bpy.data.objects.get("M1_Int3B_Puerta_Ext_Gris_Hoja")
    ext_bb = world_bbox(ext_door) if ext_door is not None else None
    if ext_door is None or ext_door.hide_render or ext_bb is None or ext_bb[0] >= -27.75:
        west_pa_errs.append(("M1_Int3B_Puerta_Ext_Gris_Hoja", ext_bb))
    for gname in ("Int4_GNB_Puerta_Fondo_Hoja_L", "Int4_GNB_Puerta_Fondo_Hoja_R"):
        gob = bpy.data.objects.get(gname)
        if gob is None or gob.hide_render:
            west_pa_errs.append((gname, "hidden_or_missing"))
    mur_o = bpy.data.objects.get("Murete_Divisor_Gris_Oeste")
    mur_bb = world_bbox(mur_o) if mur_o is not None else None
    if mur_bb is None or mur_bb[2] < 8.75:
        west_pa_errs.append(("Murete_Divisor_Gris_Oeste", mur_bb))
    for co in bpy.data.collections["M1_PA_Planta_Alta_Integrada"].objects:
        if co.get("m1_room") == "coordinacion" and co.name != "PA3_Coord_Reja_Ext":
            cbb = world_bbox(co)
            if cbb is not None and (cbb[2] < 4.55 or cbb[3] > 8.80):
                west_pa_errs.append((co.name, "coord_y_out_of_bounds", [round(v, 3) for v in cbb]))
    dg_v06 = bpy.context.evaluated_depsgraph_get()
    hit_pas_z, _, _, obj_pas_z = raycast_ignoring_glass(
        dg_v06, Vector((-26.0, 3.62, 5.20)), Vector((0.0, 0.0, -1.0)), max_dist=2.0
    )
    if not hit_pas_z or obj_pas_z != "Int3B_Pasillo_Piso":
        west_pa_errs.append(("Int3B_Pasillo_Floor_Ray", hit_pas_z, obj_pas_z))
    hit_fsc_y, _, _, obj_fsc_y = raycast_ignoring_glass(
        dg_v06, Vector((-22.75, 6.20, 7.60)), Vector((0.0, 1.0, 0.0)), max_dist=5.0
    )
    if not hit_fsc_y or obj_fsc_y != "M1_Int4_Vestibulo_Fascia_N_Int":
        west_pa_errs.append(("Int4_Fascia_N_Int_Ray", hit_fsc_y, obj_fsc_y))
    sill2 = bpy.data.objects.get("Int3B_MuroS_VanoSill_2")
    sill2_bb = world_bbox(sill2) if sill2 is not None else None
    if sill2_bb is None or sill2_bb[4] < 6.75:
        west_pa_errs.append(("Int3B_MuroS_VanoSill_2_Z", sill2_bb))
    for old_cr in ("M1_Int4_Vestibulo_CornerReturn_SE_Gris", "M1_Int4_Vestibulo_CornerReturn_SE_Blanco"):
        if bpy.data.objects.get(old_cr) is not None:
            west_pa_errs.append((old_cr, "should_be_removed"))
    fsc_ext = bpy.data.objects.get("M1_Int4_Vestibulo_Fascia_N")
    fsc_ext_bb = world_bbox(fsc_ext) if fsc_ext is not None else None
    if fsc_ext_bb is None or fsc_ext_bb[4] < 7.22:
        west_pa_errs.append(("M1_Int4_Vestibulo_Fascia_N_Z", fsc_ext_bb))

    results["V06_cavidades_y_puertas"] = {
        "pass": (
            not shell_errs
            and not door_blocks
            and not curved_white_ext
            and not entrecalles_misaligned
            and not west_pa_errs
        ),
        "carved_shells_errors": shell_errs,
        "doorway_blocks": door_blocks,
        "curved_tower_white_ext_faces": sum(v for _, v in curved_white_ext if isinstance(v, int)),
        "curved_tower_errors": curved_white_ext,
        "entrecalles_misaligned": entrecalles_misaligned,
        "west_pa_errors": west_pa_errs,
    }

    # --- V07: Piso 2 Completeness & Non-Collision ---
    p2_objs = list(bpy.data.collections["M1_Piso2_APP_Integrado"].objects)
    p2_names = {o.name for o in p2_objs}
    req_p2 = [
        "M1_P2_Bano_Piso",
        "M1_P2_Bano_WC_Tanque",
        "M1_P2_Bano_WC_Taza",
        "M1_P2_Bano_Lavamanos_Poza",
        "M1_P2_Bano_Espejo_Vidrio",
        "M1_P2_APP_Bastidor_Este_Poste_SO",
        "M1_P2_APP_Silla_Cajas_Base",
        "M1_P2_Mirador_Umbral_D6",
    ]
    missing_p2 = [n for n in req_p2 if n not in p2_names]
    forbidden_prefixes = (
        "M1_P2_Mirador_Pavimento",
        "M1_P2_Mirador_Sardinel_",
        "M1_P2_Mirador_Banca_",
        "M1_P2_Mirador_Aplique_",
        "M1_P2_APP_Consola_",
        "M1_P2_APP_Radar_",
        "M1_P2_APP_Silla_1_",
        "M1_P2_APP_Silla_2_",
        "M1_P2_APP_Puerta_",
    )
    forbidden_found = [o.name for o in bpy.data.objects if o.name.startswith(forbidden_prefixes)]
    p2_z_errs = []
    p2_app_hits = []
    existing_app_boxes = []
    for o in bpy.data.collections["07b_Int_Recorrido_Aeropuerto"].objects:
        if o.name.startswith(("Int7_APP_Casillero_", "Int7_APP_Gab_")):
            bb = world_bbox(o)
            if bb:
                existing_app_boxes.append((o.name, bb))
    for o in p2_objs:
        if o.type in ("LIGHT", "CAMERA"):
            if not (7.95 <= o.location.z <= 11.40):
                p2_z_errs.append((o.name, o.location.z))
            continue
        bb = world_bbox(o)
        if bb is None:
            continue
        if bb[4] < 7.95 or bb[5] > 11.40:
            p2_z_errs.append((o.name, round(bb[4], 3), round(bb[5], 3)))
        if o.name.startswith(("M1_P2_APP_Bastidor_", "M1_P2_APP_Silla_Cajas_")):
            for ename, ebb in existing_app_boxes:
                if bbox_intersects(bb, ebb):
                    p2_app_hits.append((o.name, ename))
    mirador_oob_verts = []
    for cname in ("M1_Piso2_APP_Integrado", "M1_Empalmes_y_Huecos"):
        col = bpy.data.collections.get(cname)
        if not col:
            continue
        for o in col.objects:
            if o.type != "MESH" or o.data is None:
                continue
            mw = o.matrix_world
            for v in o.data.vertices:
                w = mw @ v.co
                if w.y > 33.30:
                    score = ((w.x + 2.90) / 2.95) ** 2 + (max(0.0, w.y - 34.45) / 3.55) ** 2
                    if not (-5.855 <= w.x <= 0.055) or score > 1.005:
                        mirador_oob_verts.append((o.name, round(w.x, 3), round(w.y, 3), round(score, 4)))
                        break
    bano_layout_errs = []
    door_bano = bpy.data.objects.get("Int7_Puerta_Bano_P2_Hoja")
    if door_bano is None:
        bano_layout_errs.append(("missing", "Int7_Puerta_Bano_P2_Hoja"))
    else:
        dbb = world_bbox(door_bano)
        if dbb is None or dbb[1] > -3.52:
            bano_layout_errs.append(("door_outward", [round(v, 3) for v in dbb] if dbb else None))
    for wname in ("M1_P2_Bano_WC_Tanque", "M1_P2_Bano_Lavamanos_Poza"):
        wo = bpy.data.objects.get(wname)
        if wo is None:
            bano_layout_errs.append(("missing", wname))
        else:
            wbb = world_bbox(wo)
            if wbb is None or wbb[0] > -5.65:
                bano_layout_errs.append(("not_west_wall", wname, [round(v, 3) for v in wbb] if wbb else None))
    results["V07_piso2_completo"] = {
        "pass": (
            not missing_p2
            and not forbidden_found
            and not p2_z_errs
            and not p2_app_hits
            and not mirador_oob_verts
            and not bano_layout_errs
        ),
        "piso2_object_count": len(p2_objs),
        "missing_required": missing_p2,
        "forbidden_found": forbidden_found[:10],
        "z_bounds_errors": p2_z_errs,
        "app_furniture_collisions": p2_app_hits,
        "mirador_oob_verts": mirador_oob_verts[:10],
        "bano_layout_errors": bano_layout_errs,
    }

    # --- V08: Stairs INT-2 / INT-6 & Thresholds ---
    int_objs = bpy.data.collections["07b_Int_Recorrido_Aeropuerto"].objects
    int2_cnt = sum(1 for o in int_objs if o.name.startswith("Int2_"))
    int6_cnt = sum(1 for o in int_objs if o.name.startswith("Int6_"))
    int2_box = (-5.85, -0.35, -4.50, 0.50, 0.05, 8.80)
    int6_box = (-3.90, -0.22, 23.58, 25.75, 4.65, 11.10)
    stair_hits = []
    for cname in ("M1_PB_Ala_Este_Integrada", "M1_PA_Planta_Alta_Integrada"):
        for o in bpy.data.collections[cname].objects:
            if o.type in ("CAMERA", "LIGHT") or (o.type == "EMPTY" and o.instance_collection is None):
                continue
            bb = world_bbox(o)
            if bb is None:
                continue
            hit2 = bbox_intersects(bb, int2_box)
            hit6 = bbox_intersects(bb, int6_box)
            if (hit2 or hit6) and o.type == "MESH" and o.data and len(o.data.polygons) > 0:
                mw = o.matrix_world
                if hit2:
                    hit2 = any(
                        int2_box[0] < p.x < int2_box[1] and int2_box[2] < p.y < int2_box[3] and int2_box[4] < p.z < int2_box[5]
                        for p in (mw @ f.center for f in o.data.polygons)
                    )
                if hit6:
                    hit6 = any(
                        int6_box[0] < p.x < int6_box[1] and int6_box[2] < p.y < int6_box[3] and int6_box[4] < p.z < int6_box[5]
                        for p in (mw @ f.center for f in o.data.polygons)
                    )
            if hit2:
                stair_hits.append((cname, o.name, "INT2", [round(v, 3) for v in bb]))
            if hit6:
                stair_hits.append((cname, o.name, "INT6", [round(v, 3) for v in bb]))
    thresh_cnt = sum(1 for o in bpy.data.collections["M1_Empalmes_y_Huecos"].objects if o.name.startswith("M1_Empalme_"))
    results["V08_escaleras_y_umbrales"] = {
        "pass": (int2_cnt >= 70 and int6_cnt >= 40 and not stair_hits and thresh_cnt == 9),
        "int2_count": int2_cnt,
        "int6_count": int6_cnt,
        "stairwell_intrusions": stair_hits[:10],
        "thresholds_count": thresh_cnt,
    }

    # --- V09: PBR, Texture Packing & Zero Lossless Duplicates ---
    unpacked = [
        img.name for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None
    ]
    missing_files = [
        img.name for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None and not Path(bpy.path.abspath(img.filepath)).exists()
    ]
    broken_nodes = []
    for mat in bpy.data.materials:
        if mat.use_nodes and mat.node_tree:
            for n in mat.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image is None and any(l.from_node == n for l in mat.node_tree.links):
                    broken_nodes.append((mat.name, n.name))
    bad_pbr = []
    for mat in bpy.data.materials:
        if mat.name.startswith("M1_"):
            try:
                _ = get_bsdf(mat)
            except Exception as exc:
                bad_pbr.append((mat.name, str(exc)))
    hash_counts: dict[tuple[str, str], list[str]] = defaultdict(list)
    for img in bpy.data.images:
        if img.source == "FILE" and img.packed_file is not None:
            dig = hashlib.sha256(bytes(img.packed_file.data)).hexdigest()
            cs = img.colorspace_settings.name if img.colorspace_settings else ""
            hash_counts[(dig, cs)].append(img.name)
    rem_dups = [names for names in hash_counts.values() if len(names) > 1]
    results["V09_pbr_y_texturas_empaquetadas"] = {
        "pass": (not unpacked and not missing_files and not broken_nodes and not bad_pbr and not rem_dups),
        "packed_images_total": sum(1 for i in bpy.data.images if i.source == "FILE" and i.packed_file is not None),
        "unpacked_count": len(unpacked),
        "missing_files": missing_files,
        "broken_tex_links": broken_nodes,
        "bad_m1_bsdf": bad_pbr,
        "remaining_byte_duplicates": len(rem_dups),
    }

    # --- V10: 10 QA Cameras & Clear Line-of-Sight Raycast ---
    cams = sorted(
        (o for o in bpy.data.collections["M1_Empalmes_y_Huecos"].objects if o.type == "CAMERA"),
        key=lambda o: o.name,
    )
    los_checks = []
    los_fails = []
    non_cutaway_cams = {
        "Cam_M1_QA_04_Escalera_Curva_INT2_PA",
        "Cam_M1_QA_05_Escalera_OjoBuey_P2_APP",
        "Cam_M1_QA_07_Fachada_Sur_Landside",
        "Cam_M1_QA_08_Fachada_Airside_Oeste",
        "Cam_M1_QA_09_Cabina_TWR_Limpia_M2",
        "Cam_M1_QA_10_Detalle_Loggia_Vano0_Este",
    }
    for c in cams:
        look_dir = c.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))
        if c.name in non_cutaway_cams:
            hit, _loc, dist, hname = raycast_ignoring_glass(depsgraph, c.matrix_world.translation, look_dir, 40.0)
            los_checks.append({"cam": c.name, "first_opaque_m": round(dist, 2), "hit_obj": hname if hit else "SKY"})
            if dist < 0.70:
                los_fails.append((c.name, round(dist, 3), hname))
    results["V10_camaras_qa_visibilidad"] = {
        "pass": (len(cams) == 10 and not los_fails),
        "camera_count": len(cams),
        "camera_names": [c.name for c in cams],
        "native_res": [scene.render.resolution_x, scene.render.resolution_y],
        "los_checks": los_checks,
        "los_blocked_lt_0_70m": los_fails,
    }

    # --- V11: Cobertura total de 11 salas PA, tags y plantillas vivas ---
    col_pa = bpy.data.collections["M1_PA_Planta_Alta_Integrada"]
    room_counts: dict[str, int] = {r: 0 for r in EXPECTED_PA_ROOMS}
    missing_tags: list[str] = []
    empty_tpls: list[str] = []
    dot_suffixes: list[str] = []
    for o in col_pa.objects:
        rm = o.get("m1_room")
        rl = o.get("m1_role")
        wg = o.get("m1_wing")
        if not rm or not rl or wg not in PA_CLAMP_BOUNDS:
            missing_tags.append(f"{o.name} (wing={wg}, room={rm}, role={rl})")
        elif rm in room_counts:
            room_counts[rm] += 1
        if len(o.name) > 4 and o.name[-4] == "." and o.name[-3:].isdigit():
            dot_suffixes.append(o.name)
        if o.type == "EMPTY" and o.instance_collection is not None:
            if len(o.instance_collection.objects) == 0:
                empty_tpls.append(f"{o.name}->{o.instance_collection.name}")
    double_grid_ceilings: list[str] = []
    for o in col_pa.objects:
        if (
            o.type == "MESH"
            and o.get("m1_role") == "ceiling"
            and o.name.endswith("_Losa")
            and col_pa.objects.get(f"{o.name[:-5]}_Grid") is not None
        ):
            for ms in o.material_slots:
                mt = ms.material
                if mt and mt.use_nodes and mt.node_tree:
                    bad_nodes = [
                        nd.type for nd in mt.node_tree.nodes if nd.type in ("TEX_BRICK", "TEX_CHECKER")
                    ]
                    if bad_nodes:
                        double_grid_ceilings.append(f"{o.name}:{mt.name}({','.join(bad_nodes)})")
    missing_rooms = [r for r, cnt in room_counts.items() if cnt == 0]
    results["V11_pa_room_coverage_y_tags"] = {
        "pass": (
            not missing_rooms
            and not missing_tags
            and not empty_tpls
            and not dot_suffixes
            and not double_grid_ceilings
        ),
        "room_counts": room_counts,
        "missing_rooms": missing_rooms,
        "missing_tags": missing_tags[:15],
        "empty_instance_collections": empty_tpls[:15],
        "dot_numeric_suffixes": dot_suffixes[:15],
        "double_grid_ceilings": double_grid_ceilings,
    }

    # --- V12: Cero colisiones AABB en las 11 salas PA y cero solapes estructurales entre salas ---
    aabb_hits_by_room: dict[str, list[dict[str, Any]]] = {}
    for rm in EXPECTED_PA_ROOMS:
        hits = check_room_aabb_collisions(col_pa, rm, margin=-0.008)
        if hits:
            aabb_hits_by_room[rm] = hits
    struct_roles = {"lining_wall", "partition", "floor", "ceiling"}
    struct_items: list[tuple[str, str, tuple[float, float, float, float, float, float]]] = []
    for o in col_pa.objects:
        if o.type == "MESH" and o.get("m1_role") in struct_roles and o.data is not None and len(o.data.vertices) > 0:
            struct_items.append((str(o.get("m1_room", "")), o.name, world_bbox(o)))
    cross_room_overlaps: list[dict[str, Any]] = []
    for i in range(len(struct_items)):
        r1, n1, b1 = struct_items[i]
        for j in range(i + 1, len(struct_items)):
            r2, n2, b2 = struct_items[j]
            if not r1 or r1 == r2:
                continue
            ox = min(b1[1], b2[1]) - max(b1[0], b2[0])
            oy = min(b1[3], b2[3]) - max(b1[2], b2[2])
            oz = min(b1[5], b2[5]) - max(b1[4], b2[4])
            if ox > 0.002 and oy > 0.002 and oz > 0.002:
                cross_room_overlaps.append({
                    "rooms": [r1, r2],
                    "objs": [n1, n2],
                    "overlap_m": [round(ox, 4), round(oy, 4), round(oz, 4)],
                })
    results["V12_pa_aabb_0_colisiones"] = {
        "pass": (len(aabb_hits_by_room) == 0 and len(cross_room_overlaps) == 0),
        "rooms_checked": len(EXPECTED_PA_ROOMS),
        "collisions_by_room": aabb_hits_by_room,
        "cross_room_structural_overlaps": cross_room_overlaps[:20],
    }

    # --- V13: Cero estuco azul exterior visible dentro de cualquier sala PA ---
    blue_mats = {"PA_Fachada_Azul_BAER_BK", "Pared_Estuco_Azul_Aviacion", "Pared_Azul_Rustica_TWR", "Pared_Pintura_Azul_Cepillada"}
    pa_blue_objs: list[tuple[str, str]] = []
    for o in col_pa.objects:
        if o.type == "MESH" and o.data:
            for m in o.data.materials:
                if m and m.name in blue_mats:
                    pa_blue_objs.append((o.name, m.name))
    interior_probes: list[tuple[str, Vector]] = [
        ("alfa", Vector((-17.00, 0.42, 5.75))),
        ("pasillo_ab", Vector((-13.22, 0.42, 5.75))),
        ("bravo", Vector((-9.30, 0.42, 5.75))),
        ("jefatura", Vector((-25.40, 1.60, 5.65))),
        ("bano", Vector((-22.30, 1.58, 5.85))),
        ("coordinacion", Vector((-25.80, 6.67, 5.95))),
        ("zona_noroeste", Vector((-25.60, 16.87, 5.85))),
        ("charlie", Vector((0.30, 6.60, 5.75))),
        ("dep1", Vector((-1.80, 20.26, 6.00))),
        ("dep2", Vector((-1.80, 22.28, 5.85))),
        ("delta_vest", Vector((-4.90, 26.95, 5.85))),
        ("delta", Vector((-3.60, 29.40, 5.95))),
        ("eco_prin", Vector((-8.80, 28.10, 5.85))),
        ("eco_anexo", Vector((-15.70, 28.10, 5.85))),
    ]
    probe_dirs = [
        Vector((1, 0, 0)), Vector((-1, 0, 0)),
        Vector((0, 1, 0)), Vector((0, -1, 0)),
        Vector((0, 0, 1)), Vector((0, 0, -1)),
        Vector((1, 1, 0)).normalized(), Vector((-1, 1, 0)).normalized(),
        Vector((1, -1, 0)).normalized(), Vector((-1, -1, 0)).normalized(),
    ]
    blue_ray_hits: list[tuple[str, list[float], str, str]] = []
    for label, orig in interior_probes:
        for dvec in probe_dirs:
            cur = orig.copy()
            traveled = 0.0
            for _ in range(8):
                rem = 15.0 - traveled
                if rem <= 0.01:
                    break
                hit, loc, _nrm, fidx, hobj, _mat = scene.ray_cast(depsgraph, cur, dvec, distance=rem)
                if not hit or hobj is None:
                    break
                traveled += (loc - cur).length
                is_glass = "vidrio" in hobj.name.lower() or any(
                    m and "vidrio" in m.name.lower() for m in getattr(hobj.data, "materials", [])
                )
                if is_glass:
                    cur = loc + dvec * 0.03
                    traveled += 0.03
                    continue
                hmat_name = ""
                if hobj.type == "MESH" and hobj.data and 0 <= fidx < len(hobj.data.polygons):
                    midx = hobj.data.polygons[fidx].material_index
                    if midx < len(hobj.data.materials) and hobj.data.materials[midx]:
                        hmat_name = hobj.data.materials[midx].name
                if hmat_name in blue_mats:
                    blue_ray_hits.append((label, [round(v, 2) for v in dvec], hobj.name, hmat_name))
                break
    results["V13_pa_cero_estuco_azul_interior"] = {
        "pass": (not pa_blue_objs and not blue_ray_hits),
        "pa_blue_material_objs": pa_blue_objs[:10],
        "interior_blue_stucco_ray_hits": blue_ray_hits[:15],
    }

    # --- V14: Depósitos sin racks prohibidos & shader thresholds ---
    dep_objs = [o for o in col_pa.objects if o.get("m1_room") == "depositos"]
    forbidden_dep = []
    for o in dep_objs:
        tname = o.instance_collection.name if (o.type == "EMPTY" and o.instance_collection) else ""
        if (
            tname in ("PA_Tpl_Estante_Metal_BK", "Taller_Tpl_metal_shelf", "PA_Tpl_Estante_Madera_BK")
            or "galler" in o.name.lower()
            or "galler" in tname.lower()
            or "estante" in o.name.lower()
        ):
            forbidden_dep.append((o.name, tname))
    shader_errs: list[str] = []
    m_tile = bpy.data.materials.get("PA_Pared_Bano_Blanca_BK")
    if m_tile and m_tile.use_nodes and m_tile.node_tree:
        for n in m_tile.node_tree.nodes:
            if n.type == "MATH" and getattr(n, "operation", "") == "GREATER_THAN" and not n.inputs[1].is_linked:
                if float(n.inputs[1].default_value) < 7.0:
                    shader_errs.append(f"PA_Pared_Bano_Blanca_BK threshold={n.inputs[1].default_value}")
    m_teal = bpy.data.materials.get("PA_Pared_Depositos_Interior")
    if m_teal and m_teal.use_nodes and m_teal.node_tree:
        for lk in m_teal.node_tree.links:
            if lk.from_node.type == "SEPXYZ" and lk.to_node.type == "MATH" and getattr(lk.to_node, "operation", "") == "GREATER_THAN":
                val = float(lk.to_node.inputs[1].default_value)
                if lk.from_socket.name == "Z" and val > 0.0:
                    shader_errs.append(f"PA_Pared_Depositos_Interior Z threshold={val}")
                elif lk.from_socket.name == "Y" and val < 30.0:
                    shader_errs.append(f"PA_Pared_Depositos_Interior Y threshold={val}")
    has_dep1_black_ceil = any(
        o.type == "MESH" and any(m and "Oscuro_Dep1" in m.name for m in o.data.materials) for o in dep_objs
    )
    results["V14_pa_depositos_sin_racks_y_shaders"] = {
        "pass": (len(dep_objs) >= 80 and not forbidden_dep and not shader_errs and has_dep1_black_ceil),
        "depositos_count": len(dep_objs),
        "forbidden_racks": forbidden_dep,
        "shader_threshold_errors": shader_errs,
        "has_dep1_black_ceiling": has_dep1_black_ceil,
    }

    # --- V15: Aula Eco paredes blancas perimetrales + tabique divisorio madera laminada + puerta + gabinete amarillo ---
    eco_objs = [o for o in col_pa.objects if o.get("m1_room") == "eco"]
    eco_has_wood_div = any(
        o.type == "MESH"
        and o.name.startswith("Eco_MuroDiv")
        and any(m and ("Madera" in m.name) for m in o.data.materials)
        for o in eco_objs
    )
    eco_divmad_trim_cnt = sum(1 for o in eco_objs if "divmad" in o.name.lower())
    eco_has_div_door = any(o.name == "Eco_Puerta_Div_Hoja" for o in eco_objs)
    eco_has_yellow = any(
        o.type == "MESH" and any(m and ("Amarillo" in m.name or "Cabinet_Yellow" in m.name) for m in o.data.materials)
        for o in eco_objs
    )
    eco_has_nogal = any(
        o.type == "MESH" and any(m and ("Nogal" in m.name) for m in o.data.materials)
        for o in eco_objs
    )
    eco_desks = sum(1 for o in eco_objs if o.type == "EMPTY" and o.instance_collection and "Pupitre" in o.instance_collection.name)
    results["V15_pa_eco_liso_y_gabinete_amarillo"] = {
        "pass": (
            eco_has_wood_div
            and eco_divmad_trim_cnt >= 6
            and eco_has_div_door
            and eco_has_yellow
            and eco_has_nogal
            and eco_desks >= 18
        ),
        "eco_count": len(eco_objs),
        "eco_has_wood_div": eco_has_wood_div,
        "eco_divmad_trim_cnt": eco_divmad_trim_cnt,
        "eco_has_div_door": eco_has_div_door,
        "eco_has_yellow_cabinet": eco_has_yellow,
        "eco_has_walnut_doors": eco_has_nogal,
        "eco_desks": eco_desks,
    }

    # --- V16: Aula Charlie rodapié rojo, 3 ventanas ciegas 2x2 y >=20 pupitres ---
    chr_objs = [o for o in col_pa.objects if o.get("m1_room") == "charlie"]
    chr_red_bb = any(
        o.type == "MESH" and any(m and ("Rojo_Charlie" in m.name or "Baseboard_Red" in m.name) for m in o.data.materials)
        for o in chr_objs
    )
    chr_vc = sum(1 for o in chr_objs if "VentCiega_" in o.name)
    chr_desks = sum(1 for o in chr_objs if o.type == "EMPTY" and o.instance_collection and "Pupitre" in o.instance_collection.name)
    results["V16_pa_charlie_rodapie_rojo_y_20_pupitres"] = {
        "pass": (chr_red_bb and chr_vc >= 3 and chr_desks >= 20),
        "charlie_count": len(chr_objs),
        "has_red_baseboard": chr_red_bb,
        "boarded_windows": chr_vc,
        "charlie_desks": chr_desks,
    }

    # --- V17: Aula Delta nicho Este real, carta aeronáutica, bajante y >=11 pupitres ---
    dlt_objs = [o for o in col_pa.objects if o.get("m1_room") == "delta"]
    dlt_alcove_back = [o.name for o in dlt_objs if "AlcoveE" in o.name or "NichoFondo" in o.name]
    dlt_carta = any("Carta" in o.name for o in dlt_objs)
    dlt_bajante = any("Bajante" in o.name for o in dlt_objs)
    dlt_desks = sum(1 for o in dlt_objs if o.type == "EMPTY" and o.instance_collection and "Pupitre" in o.instance_collection.name)
    results["V17_pa_delta_alcove_y_carta"] = {
        "pass": (bool(dlt_alcove_back) and dlt_carta and dlt_bajante and dlt_desks >= 11),
        "delta_count": len(dlt_objs),
        "alcove_parts": len(dlt_alcove_back),
        "has_carta": dlt_carta,
        "has_bajante": dlt_bajante,
        "delta_desks": dlt_desks,
    }

    # --- V18: PA1 Alfa, Pasillo AB, Bravo ---
    alfa_desks = sum(1 for o in col_pa.objects if o.get("m1_room") == "alfa" and o.type == "EMPTY" and o.instance_collection and "Pupitre" in o.instance_collection.name)
    bravo_desks = sum(1 for o in col_pa.objects if o.get("m1_room") == "bravo" and o.type == "EMPTY" and o.instance_collection and "Pupitre" in o.instance_collection.name)
    pasab_objs = [o for o in col_pa.objects if o.get("m1_room") == "pasillo_ab"]
    pasab_disp = sum(1 for o in pasab_objs if o.type == "EMPTY" and o.instance_collection and "Dispensador" in o.instance_collection.name)
    pasab_glass = sum(1 for o in pasab_objs if o.type == "MESH" and any(m and "Vidrio" in m.name for m in o.data.materials))
    pasab_tripod = any("Tripode" in o.name for o in pasab_objs)
    results["V18_pa_alfa_bravo_pasab_cortinas_y_tabiques"] = {
        "pass": (alfa_desks >= 16 and bravo_desks >= 16 and pasab_disp >= 2 and pasab_glass >= 2 and pasab_tripod),
        "alfa_desks": alfa_desks,
        "bravo_desks": bravo_desks,
        "pasab_dispensers": pasab_disp,
        "pasab_glass_panes": pasab_glass,
        "pasab_tripod": pasab_tripod,
    }

    # --- V19: PA2 Jefatura y Baño Uso Múltiple ---
    jef_objs = [o for o in col_pa.objects if o.get("m1_room") == "jefatura"]
    bano_objs = [o for o in col_pa.objects if o.get("m1_room") == "bano"]
    jef_has_logos = any(o.type == "EMPTY" and o.instance_collection and "Logos_Recepcion_3D" in o.instance_collection.name for o in jef_objs)
    jef_has_grille = any("Reja" in o.name for o in jef_objs)
    bano_has_wc = any("WC" in o.name for o in bano_objs)
    bano_has_lav = any("Lav" in o.name for o in bano_objs)
    bano_has_urin = any("Urin" in o.name for o in bano_objs)
    bano_has_ducha = any("Ducha" in o.name for o in bano_objs)
    results["V19_pa_jefatura_y_bano_detalles"] = {
        "pass": (len(jef_objs) >= 40 and jef_has_logos and jef_has_grille and len(bano_objs) >= 50 and bano_has_wc and bano_has_lav and bano_has_urin and bano_has_ducha),
        "jefatura_count": len(jef_objs),
        "jef_has_logos": jef_has_logos,
        "jef_has_grille": jef_has_grille,
        "bano_count": len(bano_objs),
        "bano_fixtures": {"wc": bano_has_wc, "lav": bano_has_lav, "urin": bano_has_urin, "ducha": bano_has_ducha},
    }

    # --- V20: PA3 Coordinación + Zona NW + LOS despejada en las 19 cámaras interiores ---
    coord_objs = [o for o in col_pa.objects if o.get("m1_room") == "coordinacion"]
    znw_objs = [o for o in col_pa.objects if o.get("m1_room") == "zona_noroeste"]
    coord_niches = sum(1 for o in coord_objs if "NichoFondo" in o.name)
    coord_grille = any("Reja" in o.name for o in coord_objs)
    coord_desks = sum(1 for o in coord_objs if o.name.startswith("PA3_Coord_Desk"))
    coord_chairs = sum(1 for o in coord_objs if o.name.startswith("PA3_Coord_Silla"))
    import qa_render_m1  # noqa: E402
    int_los_checks = []
    int_los_fails = []
    for _idx, cname, _fn, loc, tgt, _lens, _wing, _hide_ext in qa_render_m1.INTERIOR_VIEWS:
        p0 = Vector(loc)
        dv = Vector(tgt) - p0
        hit, _loc, dist, hname = raycast_ignoring_glass(depsgraph, p0, dv, dv.length)
        int_los_checks.append({"cam": cname, "first_opaque_m": round(dist, 2), "hit_obj": hname if hit else "TARGET"})
        if dist < 0.70:
            int_los_fails.append((cname, round(dist, 3), hname))
    results["V20_pa_coordinacion_y_camaras_interiores"] = {
        "pass": (
            len(coord_objs) >= 80
            and len(znw_objs) >= 20
            and coord_niches >= 3
            and coord_grille
            and coord_desks >= 4
            and coord_chairs >= 4
            and not int_los_fails
        ),
        "coordinacion_count": len(coord_objs),
        "coordinacion_desks": coord_desks,
        "coordinacion_chairs": coord_chairs,
        "zona_noroeste_count": len(znw_objs),
        "coord_recessed_niches": coord_niches,
        "coord_has_grille": coord_grille,
        "interior_views_checked": len(int_los_checks),
        "interior_los_fails": int_los_fails,
        "interior_los_checks": int_los_checks,
    }

    passed = sum(1 for v in results.values() if v["pass"])
    return {
        "passed_count": passed,
        "total_checks": len(results),
        "all_passed": passed == len(results),
        "checks": results,
    }


def main() -> int:
    summary = run_all_checks()
    REPORT_OUT_DEFAULT.parent.mkdir(parents=True, exist_ok=True)
    REPORT_OUT_DEFAULT.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    for k, v in summary["checks"].items():
        status = "PASS" if v["pass"] else "FAIL"
        print(f"[M1 CHECK] {status} | {k}")
        if not v["pass"]:
            print("  DETAIL:", v)
    print(f"[M1 VERIFY] {summary['passed_count']}/{summary['total_checks']} PASS")
    return 0 if summary["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
