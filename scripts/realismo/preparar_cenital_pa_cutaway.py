#!/usr/bin/env python3
"""
scripts/realismo/preparar_cenital_pa_cutaway.py

Prepara en memoria (SOLO LECTURA sobre el .blend de entrada) dos archivos
.blend temporales de corte arquitectónico cenital de la Planta Alta IUAC
a partir de `10_MAESTRO_REALISMO_L4.blend`, ya podados para `VL_Interior_PA`
y listos para ser renderizados por los workers T4 en `_pool_t4/` usando el
shot existente `P7` (`cam_existing = "Cam_M1_QA_04_Escalera_Curva_INT2_PA"`).

Salidas:
  - <out_dir>/10_MAESTRO_PA_CENITAL_DETALLE.blend   (2400x2400, ortho_scale=43.0)
  - <out_dir>/10_MAESTRO_PA_CENITAL_TERMINAL.blend  (2560x1800, ortho_scale=116.0)

Uso:
  "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" \\
    --factory-startup -b "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L4.blend" \\
    --python-exit-code 1 --python "scripts/realismo/preparar_cenital_pa_cutaway.py" \\
    -- --out-dir "G:\\Mi unidad\\Planos IUAC\\renders\\trabajo\\_pool_t4\\_tmp_blends"
"""
from __future__ import annotations

import argparse
import gc
import importlib.util
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import bpy
from mathutils import Matrix, Vector

REPO_ROOT = Path(__file__).resolve().parents[2]
SECTORES_MOD_PATH = REPO_ROOT / "scripts" / "iuac_core" / "sectores.py"
SECTORES_JSON_PATH = REPO_ROOT / "04_Trabajo en equipo" / "sectores_escena.json"

TARGET_CAM_NAME = "Cam_M1_QA_04_Escalera_Curva_INT2_PA"
TEMP_ENV_COL_NAME = "_Temp_Entorno_Cenital_PA"

EXT_ENV_ALWAYS_INCLUDE_COLS = (
    "01_Terreno_Satelital_SVBC",
    "02_Pistas_Calles_Plataformas",
    "Realismo_Estacionamiento_Satelital",
)
EXT_ENV_BBOX_FILTER_COLS = (
    "06_Ext_Vialidad_y_Entorno",
    "06b_Ext_Vehiculos_Estacionamiento",
    "Realismo_Palmas_Bismarckia",
    "Realismo_Suelo_Terroso_Oeste",
    "Realismo_Mezcla_Verde_Parche_Oeste",
    "B1_Vialidad_Reconstruida_WGS84",
    "Realismo_Vialidad_Acceso_Terminal",
)
EXT_ENV_LOCAL_BOUNDS = (-80.0, 75.0, -55.0, 75.0)

KEEP_VISIBLE_NAMES = {
    "Nave_Central_Cubierta_Nervada_Losa",
}

EXACT_HIDE_NAMES = {
    # Caparazones exteriores PA (qa_render_m1.py + auditoría task-66.log)
    "PA_Central_Superior",
    "PA_Central_Entrecalle_735",
    "PA_Central_Entrecalle_825",
    "PA_Central_Entrecalle_O_735",
    "PA_Central_Entrecalle_O_825",
    "PA_Central_Transicion_Losa",
    "PA_Bloque_Retranqueado_Oeste",
    "PA_Bloque_Oeste_Entrecalle",
    "PA_Bloque_Oeste_Ent_LatO",
    "PA_Bloque_Curvo_Oeste",
    "PA_Bloque_GNB_Norte",
    "PA_Bloque_GNB_NW_Ventanas",
    "PA_Airside_Aula_Eco",
    "PA_Este_Aula_Charlie_Cuerpo",
    "PA_Charlie_Frente_Sup",
    "PA_Charlie_Transicion_Talud",
    "PA_Charlie_Entrecalle_7.05",
    "PA_Charlie_Entrecalle_8.05",
    "PA_Charlie_Entrecalle_E_7.05",
    "PA_Charlie_Entrecalle_E_8.05",
    "PA_Espina_Central",
    "PA_Espina_Este_Banda_Sup",
    "PA_Espina_Este_Norte_Charlie",
    "PA_Espina_Este_Sobre_Pretil",
    "PA_Espina_Este_Entrecalle_7.05",
    "PA_Espina_Este_Entrecalle_8.05",
    "Piso2_Base_Bloque",
    "Torre_Antigua_Nucleo_Int",
    "Torre_Antigua_Nucleo_Corb_N",
    "Torre_Antigua_Este_Corb_N",
    "Torre_Antigua_Este_OjosBuey_Muro",
    "Torre_Losa_Azotea",
    "Torre_Barandal_Circular",
    "Torre_Tambor_Superior_Curvo",
    "Torre_Tambor_Superior_Flanco_Der",
    "Torre_Tambor_Superior_Flanco_Izq",
    "Torre_Entrecalle_7.05",
    "Torre_Entrecalle_FlancoDer_7.05",
    "Torre_Entrecalle_FlancoDer_8.05",
    "Nave_Murete_Tuberia_Verde",
    "Torre_Escalera_Roja_Tramo2",
    "M1_Int3B_AccesoAB_Throat_Techo",
    "M1_Empalme_INT6_P2_Umbral",
    "Int2_Torre_Techo_Atrio",
    "Int2_Frenton_Techo_Atrio",
    "Int2_Domo_CCTV",
    "Int3A_Vestibulo_Techo",
    "Int3B_Pasillo_Techo",
    "Int3B_Remate_Techo",
    "Int3B_Conduit_Techo",
    "Int4_Galeria_Techo",
    "Int4_GNB_Corr_Techo",
    "Int5A_P12_Conduit_Techo",
    "Int5B_Banca_Techo",
    "Int5B_Banca_Conduit_Techo",
    "Int6_Esc_Techo",
    "PA_Area_Descanso_2_Cubierta",
    "PA_Descanso1_Cubierta",
    "PA_Galeria_Oeste_Cubierta",
}

HIDE_PREFIXES = (
    "Techo_",
    "Panel_L_",
    "VestN_Techo",
    "VestN_LED_",
    "Int2_LED_",
    "Int2_Conduits_",
    "Int3A_LED_",
    "Int3B_LED_",
    "Int4_LED_",
    "M1_Int4_Vestibulo_Techo",
    "M1_Int4_Vestibulo_Cubierta",
    "M1_Int4_Vestibulo_Fascia",
    "M1_Int4_Vestibulo_LED",
    "M1_Int3B_LED_",
    "Int5A_Pasillo12_Techo_",
    "Int5A_LED_",
    "Int5B_LED_",
    "Int6_LED_",
    "Int6_Lampara_",
    "Int7_",
    "PA_Oeste_Esquina_Vent_",
    "PA_Ventana_Jefatura_",
    "Piso2_",
    "Piso3_",
    "TWR_",
    "Torre_Este_",
    "Torre_OjosBuey_",
    "Nave_Central_Viga_Inv_",
    "Nave_Central_Tragaluces_",
    "Nave_Central_HVAC_",
    "Nave_Central_Murete_",
    "Nave_Central_Gabinete_",
)

SWEEP_COLLECTIONS = (
    "M1_PA_Planta_Alta_Integrada",
    "07b_Int_Recorrido_Aeropuerto",
    "M1_Empalmes_y_Huecos",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "05_Ext_Fachada_Airside",
)

RAYCAST_POINTS: list[tuple[str, float, float]] = [
    ("Escalera_Principal", -3.0, -2.0),
    ("Vestibulo_Este_Int3A", -3.0, 2.5),
    ("Pasillo_Principal_E", -10.0, 3.6),
    ("Pasillo_Principal_O", -20.0, 3.6),
    ("Aula_Alfa", -18.0, 0.2),
    ("Pasillo_AB", -14.0, 0.2),
    ("Aula_Bravo", -9.6, 0.2),
    ("Bano_PA", -22.3, 1.2),
    ("Jefatura", -25.4, 1.2),
    ("Coordinacion", -25.8, 6.5),
    ("Galeria_Oeste_Int4", -22.8, 11.5),
    ("Zona_Noroeste", -25.6, 16.8),
    ("Aula_Charlie", 1.2, 6.75),
    ("Pasillo12_Descanso1", -4.9, 14.0),
    ("Deposito_1", -1.8, 20.2),
    ("Deposito_2", -1.8, 22.3),
    ("Descanso_2_Int5B", -13.0, 24.5),
    ("Aula_Eco_Este", -10.0, 28.0),
    ("Aula_Eco_Oeste", -16.5, 28.0),
    ("Vestibulo_Norte", -4.9, 29.0),
    ("Aula_Delta", -2.2, 29.4),
]

PA_Z_CUT_MAX = 6.75


def _load_sectores_module():
    spec = importlib.util.spec_from_file_location("iuac_core_sectores_pa_cut", str(SECTORES_MOD_PATH))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"No se pudo cargar {SECTORES_MOD_PATH}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["iuac_core_sectores_pa_cut"] = mod
    spec.loader.exec_module(mod)
    return mod


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Prepara blends temporales cenitales PA (read-only sobre input).")
    p.add_argument("--out-dir", required=True, help="Directorio de salida para los 2 .blend temporales.")
    p.add_argument("--report-json", default="", help="Ruta opcional para guardar JSON de diagnóstico.")
    p.add_argument("--allow-extra-hide", action="store_true", help="Oculta automáticamente oclusores >= 6.75 en raycast.")
    return p.parse_args(argv)


def _local_bbox(obj: bpy.types.Object, Ri: Matrix) -> tuple[float, float, float, float, float, float]:
    mw = obj.matrix_world
    if obj.type == "MESH" and obj.bound_box:
        pts = [Ri @ (mw @ Vector(c)) for c in obj.bound_box]
    else:
        pts = [Ri @ mw.translation]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def _hide_obj(obj: bpy.types.Object) -> None:
    obj.hide_render = True
    obj.hide_viewport = True


def _link_exterior_context(Ri: Matrix) -> dict[str, Any]:
    sec01 = bpy.data.collections.get("SEC_01_Edificio_IUAC_Fachada_y_Estructura")
    if sec01 is None:
        raise RuntimeError("Falta SEC_01_Edificio_IUAC_Fachada_y_Estructura")

    env_col = bpy.data.collections.get(TEMP_ENV_COL_NAME)
    if env_col is None:
        env_col = bpy.data.collections.new(TEMP_ENV_COL_NAME)
    if env_col.name not in sec01.children:
        sec01.children.link(env_col)
    env_col.hide_viewport = False
    env_col.hide_render = False

    bx0, bx1, by0, by1 = EXT_ENV_LOCAL_BOUNDS
    linked_names: set[str] = set()
    by_source: dict[str, int] = {}

    for cn in EXT_ENV_ALWAYS_INCLUDE_COLS:
        col = bpy.data.collections.get(cn)
        if col is None:
            continue
        cnt = 0
        for o in list(col.all_objects):
            if o.name in linked_names:
                continue
            if o.hide_render:
                continue
            if o.type in ("MESH", "EMPTY") and o.name not in env_col.objects:
                env_col.objects.link(o)
                linked_names.add(o.name)
                cnt += 1
        by_source[cn] = cnt

    for cn in EXT_ENV_BBOX_FILTER_COLS:
        col = bpy.data.collections.get(cn)
        if col is None:
            continue
        cnt = 0
        for o in list(col.all_objects):
            if o.name in linked_names or o.hide_render:
                continue
            if o.type not in ("MESH", "EMPTY"):
                continue
            x0, x1, y0, y1, _z0, _z1 = _local_bbox(o, Ri)
            if x1 >= bx0 and x0 <= bx1 and y1 >= by0 and y0 <= by1:
                if o.name not in env_col.objects:
                    env_col.objects.link(o)
                linked_names.add(o.name)
                cnt += 1
        by_source[cn] = cnt

    print(f"[PA_CUT] Entorno inmediato vinculado en {TEMP_ENV_COL_NAME}: {len(linked_names)} objs -> {by_source}", flush=True)
    return {"total_linked": len(linked_names), "by_source": by_source}


def _configure_lighting_and_compositor(scene: bpy.types.Scene, R: Matrix) -> None:
    for cn in ("Realismo_Volumetria_Hero", "Realismo_Cloud_Gobo"):
        col = bpy.data.collections.get(cn)
        if col is None:
            continue
        col.hide_render = True
        col.hide_viewport = True
        for o in list(col.all_objects):
            _hide_obj(o)

    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun is None or sun.type != "LIGHT":
        raise RuntimeError("Falta Sol_SVBC_Barcelona")
    to_sky = (R.to_3x3() @ Vector((-0.30, -0.45, 0.84))).normalized()
    sun.rotation_euler = (-to_sky).to_track_quat("-Z", "Y").to_euler()
    sun.data.energy = 5.5
    sun.data.color = (1.0, 0.98, 0.94)
    if hasattr(sun.data, "angle"):
        sun.data.angle = math.radians(1.8)
    sun.hide_render = False
    sun.hide_viewport = False

    # Desactivar compositor para nitidez ortográfica pura (evita grano/mist/viñeta/glare)
    scene.use_nodes = False
    print("[PA_CUT] Sol configurado (elev ~57.1 deg SW local, E=5.5, ang=1.8 deg); volumetría/gobo ocultos; use_nodes=False.", flush=True)


def _hide_pa_occluders(Ri: Matrix) -> dict[str, Any]:
    hidden_exact: list[str] = []
    hidden_prefix: list[str] = []
    hidden_int6_high: list[str] = []
    hidden_sweep: list[str] = []
    hidden_lights: list[str] = []
    seen_hidden: set[str] = set()

    def mark_hide(o: bpy.types.Object, bucket: list[str]) -> None:
        if o.name in KEEP_VISIBLE_NAMES:
            return
        if not o.hide_render or not o.hide_viewport:
            _hide_obj(o)
        if o.name not in seen_hidden:
            seen_hidden.add(o.name)
            bucket.append(o.name)

    for o in list(bpy.data.objects):
        nm = o.name
        if nm in KEEP_VISIBLE_NAMES:
            continue
        if nm in EXACT_HIDE_NAMES:
            mark_hide(o, hidden_exact)
            continue
        if nm.startswith(HIDE_PREFIXES):
            mark_hide(o, hidden_prefix)
            continue
        if nm.startswith("Int6_") and o.type == "MESH":
            _x0, _x1, _y0, _y1, z0, _z1 = _local_bbox(o, Ri)
            if z0 >= 7.20:
                mark_hide(o, hidden_int6_high)

    # Barrido de seguridad por altura sobre footprint PA
    for cn in SWEEP_COLLECTIONS:
        col = bpy.data.collections.get(cn)
        if col is None:
            continue
        for o in list(col.all_objects):
            if o.name in KEEP_VISIBLE_NAMES or o.name in seen_hidden:
                continue
            x0, x1, y0, y1, z0, _z1 = _local_bbox(o, Ri)
            overlaps_pa = (x1 >= -28.5 and x0 <= 5.0 and y1 >= -5.0 and y0 <= 33.5)
            if not overlaps_pa:
                continue
            if o.type == "MESH":
                if z0 >= 6.85 or o.get("m1_role") == "ceiling":
                    mark_hide(o, hidden_sweep)
            elif o.type == "LIGHT":
                if z0 > 6.80:
                    mark_hide(o, hidden_lights)

    # Apagar explícitamente luces de techo PA (VestN_Light_*, Panel_L_*_Light*)
    for o in list(bpy.data.objects):
        if o.type == "LIGHT" and o.name.startswith(("VestN_Light_", "Panel_L_")):
            mark_hide(o, hidden_lights)

    print(
        f"[PA_CUT] Ocultados: exact={len(hidden_exact)} prefix={len(hidden_prefix)} "
        f"int6_high={len(hidden_int6_high)} sweep={len(hidden_sweep)} lights={len(hidden_lights)}",
        flush=True,
    )
    return {
        "hidden_exact_count": len(hidden_exact),
        "hidden_prefix_count": len(hidden_prefix),
        "hidden_int6_high_count": len(hidden_int6_high),
        "hidden_sweep_count": len(hidden_sweep),
        "hidden_lights_count": len(hidden_lights),
        "hidden_sweep_sample": sorted(hidden_sweep)[:60],
        "hidden_lights_sample": sorted(hidden_lights)[:40],
    }


def _collect_vl_active_objs(target_vl: bpy.types.ViewLayer) -> set[bpy.types.Object]:
    active_objs: set[bpy.types.Object] = set()

    def walk(lc: bpy.types.LayerCollection, parent_ex: bool = False) -> None:
        eff_ex = parent_ex or bool(lc.exclude)
        if not eff_ex and not lc.collection.hide_render:
            for o in lc.collection.objects:
                active_objs.add(o)
        for ch in lc.children:
            walk(ch, eff_ex)

    walk(target_vl.layer_collection, False)
    return active_objs


def _activate_vl_pa(scene: bpy.types.Scene, sectores_mod: Any) -> bpy.types.ViewLayer:
    target_vl = scene.view_layers.get("VL_Interior_PA")
    if target_vl is None:
        raise RuntimeError("Falta View Layer VL_Interior_PA en el .blend")
    for vl in scene.view_layers:
        vl.use = (vl.name == target_vl.name)
    if bpy.context.window is not None:
        bpy.context.window.view_layer = target_vl
    sectores_mod.aplicar_perfil_sector(
        scene,
        target_vl.name,
        view_layer=target_vl,
        sync_compositor=False,
        json_path=SECTORES_JSON_PATH,
    )

    # Garantizar que _Temp_Entorno_Cenital_PA no quede excluida en VL_Interior_PA
    # (NUNCA asignar lc.exclude = False en Scene Collection si ya es False, pues
    # en Blender 3.6 el setter de exclude limpia recursivamente todos los hijos!)
    def ensure_env_on(lc: bpy.types.LayerCollection) -> bool:
        is_target = (lc.collection.name == TEMP_ENV_COL_NAME)
        hit = is_target
        for ch in lc.children:
            if ensure_env_on(ch):
                hit = True
        if hit and lc.exclude:
            lc.exclude = False
        if is_target:
            lc.collection.hide_render = False
            lc.collection.hide_viewport = False
        return hit

    ensure_env_on(target_vl.layer_collection)
    target_vl.update()
    sec_state = [(ch.name, bool(ch.exclude)) for ch in target_vl.layer_collection.children]
    print(f"[PA_CUT] VL_Interior_PA SEC exclude state: {sec_state}", flush=True)
    return target_vl


def _raycast_audit(
    scene: bpy.types.Scene,
    R: Matrix,
    Ri: Matrix,
    *,
    allow_extra_hide: bool = False,
) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    blockers: list[dict[str, Any]] = []
    extra_hidden: list[str] = []

    for attempt in range(4):
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        results.clear()
        blockers.clear()
        direction = Vector((0.0, 0.0, -1.0))

        for label, lx, ly in RAYCAST_POINTS:
            origin = R @ Vector((lx, ly, 25.0))
            hit, loc, _norm, _idx, obj, _mw = scene.ray_cast(depsgraph, origin, direction, distance=50.0)
            if hit and obj is not None:
                lp = Ri @ loc
                hz = float(lp.z)
                oname = obj.name
                npolys = len(obj.data.polygons) if (obj.type == "MESH" and obj.data) else -1
                x0, x1, y0, y1, z0, z1 = _local_bbox(obj, Ri)
            else:
                hz = -999.0
                oname = "<MISS>"
                npolys = 0
                x0 = x1 = y0 = y1 = z0 = z1 = 0.0

            row = {
                "room": label,
                "local_xy": [lx, ly],
                "hit_obj": oname,
                "hit_z_local": round(hz, 3),
                "ok": (hz < PA_Z_CUT_MAX),
                "polys": npolys,
                "bbox_local_z": [round(z0, 2), round(z1, 2)],
                "bbox_local_xy": [round(x0, 2), round(x1, 2), round(y0, 2), round(y1, 2)],
            }
            results.append(row)
            if hz >= PA_Z_CUT_MAX:
                blockers.append(row)

        if not blockers or not allow_extra_hide or attempt == 3:
            break

        for b in blockers:
            bo = bpy.data.objects.get(b["hit_obj"])
            if bo is not None and bo.name not in KEEP_VISIBLE_NAMES:
                _hide_obj(bo)
                extra_hidden.append(bo.name)
                print(f"[PA_CUT][AUTO_HIDE] {bo.name} (bloqueaba {b['room']} a Z={b['hit_z_local']})", flush=True)

    print(f"=== AUDITORIA RAYCAST VERTICAL (21 puntos, max Z permitido < {PA_Z_CUT_MAX:.2f} m) ===", flush=True)
    for r in results:
        tag = "OK  " if r["ok"] else "FAIL"
        print(
            f"  [{tag}] {r['room']:22s} xy=({r['local_xy'][0]:6.1f},{r['local_xy'][1]:5.1f}) "
            f"-> z={r['hit_z_local']:6.2f}  obj={r['hit_obj']}  polys={r['polys']}  "
            f"z_span={r['bbox_local_z']}",
            flush=True,
        )

    return {
        "total_points": len(results),
        "ok_points": sum(1 for r in results if r["ok"]),
        "blockers": blockers,
        "extra_hidden": extra_hidden,
        "results": results,
    }


def _prune_excluded_in_memory(scene: bpy.types.Scene, target_vl: bpy.types.ViewLayer) -> dict[str, Any]:
    n_objs_before = len(bpy.data.objects)
    n_imgs_before = len(bpy.data.images)
    protected_objs = _collect_vl_active_objs(target_vl)

    for nm in ("INT_FINAL_Edificio_IUAC_Root", "Sol_SVBC_Barcelona"):
        o = bpy.data.objects.get(nm)
        if o is not None:
            protected_objs.add(o)
    for o in bpy.data.objects:
        if o.type == "CAMERA":
            protected_objs.add(o)

    template_cols: set[bpy.types.Collection] = set()
    seen_cols: set[bpy.types.Collection] = set()
    seen_objs: set[bpy.types.Object] = set()
    seen_ngs: set[bpy.types.NodeTree] = set()

    def _scan_node_tree(nt) -> None:
        if nt is None or nt in seen_ngs:
            return
        seen_ngs.add(nt)
        for node in nt.nodes:
            for attr in ("object", "collection"):
                ref = getattr(node, attr, None)
                if isinstance(ref, bpy.types.Object):
                    protected_objs.add(ref)
                elif isinstance(ref, bpy.types.Collection):
                    template_cols.add(ref)
            for inp in node.inputs:
                dv = getattr(inp, "default_value", None)
                if isinstance(dv, bpy.types.Object):
                    protected_objs.add(dv)
                elif isinstance(dv, bpy.types.Collection):
                    template_cols.add(dv)
            if node.type == "GROUP" and getattr(node, "node_tree", None) is not None:
                _scan_node_tree(node.node_tree)

    changed = True
    while changed:
        changed = False
        for c in list(template_cols):
            if c in seen_cols:
                continue
            seen_cols.add(c)
            changed = True
            for ch in c.children:
                if ch not in template_cols:
                    template_cols.add(ch)
            for o in c.objects:
                if o not in protected_objs:
                    protected_objs.add(o)
        for o in list(protected_objs):
            if o in seen_objs:
                continue
            seen_objs.add(o)
            changed = True
            if o.parent is not None and o.parent not in protected_objs:
                protected_objs.add(o.parent)
            if o.type == "EMPTY" and getattr(o, "instance_collection", None) is not None:
                ic = o.instance_collection
                if ic not in template_cols:
                    template_cols.add(ic)
            for mod in o.modifiers:
                if mod.type == "NODES":
                    for k in mod.keys():
                        val = mod[k]
                        if isinstance(val, bpy.types.Object) and val not in protected_objs:
                            protected_objs.add(val)
                        elif isinstance(val, bpy.types.Collection) and val not in template_cols:
                            template_cols.add(val)
                    _scan_node_tree(getattr(mod, "node_group", None))

    to_remove = [o for o in bpy.data.objects if o not in protected_objs]
    if to_remove:
        if hasattr(bpy.data, "batch_remove"):
            bpy.data.batch_remove(to_remove)
        else:
            for o in to_remove:
                bpy.data.objects.remove(o, do_unlink=True)

    for _ in range(3):
        try:
            bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            break
    gc.collect()

    stats = {
        "objs_before": n_objs_before,
        "objs_after": len(bpy.data.objects),
        "imgs_before": n_imgs_before,
        "imgs_after": len(bpy.data.images),
        "template_cols_kept": len(template_cols),
    }
    print(f"[PA_CUT] PRUNE: {stats}", flush=True)
    return stats


def _configure_camera(
    scene: bpy.types.Scene,
    cam: bpy.types.Object,
    R: Matrix,
    *,
    local_pos: tuple[float, float, float],
    ortho_scale: float,
    sensor_fit: str,
    res_x: int,
    res_y: int,
) -> None:
    if cam.animation_data is not None:
        cam.animation_data_clear()
    if cam.data.animation_data is not None:
        cam.data.animation_data_clear()
    for con in list(cam.constraints):
        cam.constraints.remove(con)
    cam.parent = None
    cam.matrix_parent_inverse.identity()
    cam.matrix_world = R @ Matrix.Translation(local_pos)
    cam.data.type = "ORTHO"
    cam.data.sensor_fit = sensor_fit
    cam.data.ortho_scale = float(ortho_scale)
    cam.data.shift_x = 0.0
    cam.data.shift_y = 0.0
    cam.data.clip_start = 0.5
    cam.data.clip_end = 500.0
    cam.data.dof.use_dof = False
    cam.hide_render = False
    cam.hide_viewport = False
    scene.camera = cam
    scene.render.resolution_x = int(res_x)
    scene.render.resolution_y = int(res_y)
    scene.render.resolution_percentage = 100
    bpy.context.view_layer.update()


def main() -> int:
    t0 = time.time()
    args = _parse_args()
    out_dir = Path(args.out_dir).resolve()
    in_path = Path(bpy.data.filepath).resolve() if bpy.data.filepath else None

    out_detalle = out_dir / "10_MAESTRO_PA_CENITAL_DETALLE.blend"
    out_terminal = out_dir / "10_MAESTRO_PA_CENITAL_TERMINAL.blend"
    if in_path is not None and in_path in (out_detalle.resolve(), out_terminal.resolve()):
        raise RuntimeError(f"Seguridad: prohibido sobrescribir el .blend de entrada ({in_path}).")

    scene = bpy.context.scene
    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    if root is None:
        raise RuntimeError("Falta INT_FINAL_Edificio_IUAC_Root")
    R = root.matrix_world.copy()
    Ri = R.inverted()
    print(
        f"[PA_CUT] Input={in_path} | Root loc={[round(v, 3) for v in root.location]} "
        f"rot_z_deg={math.degrees(root.rotation_euler.z):.3f} | scale={[round(v, 3) for v in root.scale]}",
        flush=True,
    )

    cam = bpy.data.objects.get(TARGET_CAM_NAME)
    if cam is None or cam.type != "CAMERA":
        raise RuntimeError(f"Falta cámara requerida {TARGET_CAM_NAME}")

    sectores_mod = _load_sectores_module()

    # 1. Contexto exterior inmediato dentro de SEC_01 (antes de activar VL_Interior_PA y podar)
    env_stats = _link_exterior_context(Ri)

    # 2. Iluminación cenital nítida y sin neblina/gobo/compositor
    _configure_lighting_and_compositor(scene, R)

    # 3. Ocultar techos, cubiertas, luminarias y pisos superiores
    hide_stats = _hide_pa_occluders(Ri)

    # 4. Activar VL_Interior_PA (manteniendo _Temp_Entorno_Cenital_PA activo)
    target_vl = _activate_vl_pa(scene, sectores_mod)

    # 5. Podar en memoria lo excluido (conservando plantillas de instancias y entorno cercano)
    prune_stats = _prune_excluded_in_memory(scene, target_vl)

    # Re-verificar VL_Interior_PA y visibilidad tras poda
    target_vl = _activate_vl_pa(scene, sectores_mod)

    # 6. Auditoría obligatoria de raycast vertical en los 21 puntos clave de Planta Alta
    ray_stats = _raycast_audit(scene, R, Ri, allow_extra_hide=args.allow_extra_hide)
    if ray_stats["blockers"]:
        print(
            f"[PA_CUT][ERROR] Hay {len(ray_stats['blockers'])} punto(s) ocluidos >= {PA_Z_CUT_MAX:.2f} m! "
            f"NO se guardarán los .blend.",
            flush=True,
        )
        if args.report_json:
            rp = Path(args.report_json).resolve()
            rp.parent.mkdir(parents=True, exist_ok=True)
            rp.write_text(json.dumps({"raycast": ray_stats, "hide": hide_stats, "env": env_stats}, indent=2, ensure_ascii=False), encoding="utf-8")
        return 2

    # 7. Guardar los 2 .blend temporales
    out_dir.mkdir(parents=True, exist_ok=True)

    _configure_camera(
        scene,
        cam,
        R,
        local_pos=(-11.7, 13.8, 80.0),
        ortho_scale=43.0,
        sensor_fit="AUTO",
        res_x=2400,
        res_y=2400,
    )
    bpy.ops.wm.save_as_mainfile(filepath=str(out_detalle), compress=True)
    det_mb = round(out_detalle.stat().st_size / (1024 * 1024), 2)
    print(f"[PA_CUT] Saved {out_detalle} ({det_mb} MiB)", flush=True)

    _configure_camera(
        scene,
        cam,
        R,
        local_pos=(-6.0, 12.0, 95.0),
        ortho_scale=116.0,
        sensor_fit="HORIZONTAL",
        res_x=2560,
        res_y=1800,
    )
    bpy.ops.wm.save_as_mainfile(filepath=str(out_terminal), compress=True)
    term_mb = round(out_terminal.stat().st_size / (1024 * 1024), 2)
    print(f"[PA_CUT] Saved {out_terminal} ({term_mb} MiB)", flush=True)

    summary = {
        "input_blend": str(in_path),
        "elapsed_s": round(time.time() - t0, 2),
        "env": env_stats,
        "hide": hide_stats,
        "prune": prune_stats,
        "raycast": {
            "total_points": ray_stats["total_points"],
            "ok_points": ray_stats["ok_points"],
            "blockers_count": len(ray_stats["blockers"]),
            "results": ray_stats["results"],
        },
        "outputs": {
            "detalle": {"path": str(out_detalle), "mib": det_mb},
            "terminal": {"path": str(out_terminal), "mib": term_mb},
        },
    }
    if args.report_json:
        rp = Path(args.report_json).resolve()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print(
        f"[PA_CUT_OK] 21/21 raycasts OK | detalle={det_mb} MiB | terminal={term_mb} MiB | "
        f"elapsed={summary['elapsed_s']}s",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
