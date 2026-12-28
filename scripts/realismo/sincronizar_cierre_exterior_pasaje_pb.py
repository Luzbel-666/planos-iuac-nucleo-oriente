"""Sincroniza el cierre ligero del pasaje frontal, hall PB y envolvente de recepcion
en los View Layers exteriores (`VL_Exterior_Aereo_50km` y `VL_Exterior_Cercano_Fachada`).

Arquitectura (cero duplicados de malla, cero luces, cero LEDs emisivos):
- Enlaza (`col.objects.link(obj)`) los mismos datablocks `bpy.types.Object` existentes
  dentro de `07_Respaldo_Interior_Temporal` (hija de `SEC_01_Edificio_IUAC_Fachada_y_Estructura`),
  manteniendo intacto su enlace original en `07b_Int_Recorrido_Aeropuerto` /
  `PB_Ala_Este_02B_Integrada` y preservando los 3 objetos `Tmp_Respaldo_*`.
- Compatible con Blender 3.6 LTS + 4.5 LTS. Idempotente y con guardado atomico.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector

REPO_ROOT = Path(__file__).resolve().parents[2]
SECTORES_PY = REPO_ROOT / "scripts" / "iuac_core" / "sectores.py"
SECTORES_JSON = REPO_ROOT / "04_Trabajo en equipo" / "sectores_escena.json"

ROOT_OBJ_NAME = "INT_FINAL_Edificio_IUAC_Root"
RESPALDO_COL_NAME = "07_Respaldo_Interior_Temporal"
SEC01_NAME = "SEC_01_Edificio_IUAC_Fachada_y_Estructura"
EXTERIOR_VLS = ("VL_Exterior_Aereo_50km", "VL_Exterior_Cercano_Fachada")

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

FORBIDDEN_HIT_PREFIXES = (
    "Airside_",
    "B_Aerea2",
    "INT_FINAL_Zocalo_Fundacion",
    "PB_Fundacion_Este_Modificada_34v",
)

EXCLUDED_EXPLICIT = {
    "RecP_Mostrador_LED",
    "PB_RecP_Downlights_Techo",
}

RECEPTION_AND_PORTAL0_MESHES: tuple[str, ...] = (
    # Envolvente ligera de Recepcion (0 luces, 0 LEDs emisivos)
    "PB_RecP_Muro_Norte",
    "PB_RecP_Muro_Este",
    "RecP_Muro_Concreto_Fondo",
    "PB_RecP_Techo_Alto",
    "PB_RecP_Faja_Sur_Sup",
    "PB_RecP_Antepecho_Int_E",
    "PB_RecP_Antepecho_Int_O",
    "PB_RecP_Antepecho_Repisa_E",
    "PB_RecP_Antepecho_Repisa_O",
    "PB_RecP_Jamba_Sur_E",
    "PB_RecP_Jamba_Sur_O",
    "PB_RecP_Entrecalles_Este",
    "PB_RecP_Entrecalles_Norte",
    "PB_RecP_Rodapie_Este",
    "PB_RecP_Rodapie_Norte",
    "PB_RecP_Rodapie_Sur_E",
    "PB_RecP_Rodapie_Sur_O",
    "PB_RecP_Portal_Marco_Blanco",
    "PB_RecP_Portal_Zocalo_Negro",
    "PB_RecP_Gabinete_Incendio",
    # Mostrador de recepcion (sin RecP_Mostrador_LED)
    "RecP_Mostrador_Cuerpo",
    "RecP_Mostrador_Tope_Roble",
    "RecP_Mostrador_Costado_Der",
    "RecP_Mostrador_Costado_Izq",
    "RecP_Mostrador_Zocalo",
    # Piso y muros estructurales adyacentes
    "Mesh_5",
    "Mesh_128",
    "Mesh_130",
    "Mesh_132",
    "Mesh_456",
    "Mesh_1080",
    # Cierre tras vano de Portal 0 y fondo norte del corredor
    "PB_PP_Zona1_Muros_CEMA",
    "PB_PP_Portico_1",
    "PB_PP_Piso_1x1m",
    "PB_PP_Zona2_Cuerpo",
    "PB_PP_Techo_Z1",
    "PB_PP_Techo_Z2",
    "PB_PP_Portico_2",
    "PB_PP_Zona3_INAC_Fondo",
    "Mesh_265",
)

STRAIGHT_XS = (-4.0, -2.5, -1.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.5, 6.0, 8.2, 9.2, 10.5, 12.0)
V25_XS = (-4.0, -2.5, -1.5, 1.2, 2.2, 3.1, 4.5, 6.0, 8.2, 9.2, 10.5, 12.0)


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Enlaza cierre ligero de pasaje PB y recepcion en 07_Respaldo_Interior_Temporal.")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", type=str, default="")
    return ap.parse_args(argv)


def _load_sectores_mod():
    spec = importlib.util.spec_from_file_location("iuac_core_sectores", str(SECTORES_PY))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"No se pudo cargar {SECTORES_PY}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["iuac_core_sectores"] = mod
    spec.loader.exec_module(mod)
    return mod


def _snapshot_mat_sig(mat: bpy.types.Material | None) -> dict[str, Any] | str:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return "MISSING_OR_NO_NODES"
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    binfo: dict[str, Any] = {}
    if bsdf:
        for sn in ("Base Color", "Roughness", "Metallic", "Clearcoat", "Coat Weight", "Normal"):
            s = bsdf.inputs.get(sn)
            if s is None:
                continue
            if s.is_linked:
                lk = s.links[0]
                binfo[sn] = f"LINK:{lk.from_node.name}({lk.from_node.type}).{lk.from_socket.name}"
            elif sn == "Base Color":
                binfo[sn] = [round(float(x), 4) for x in s.default_value]
            elif sn != "Normal":
                binfo[sn] = round(float(s.default_value), 4)
    return {"bsdf": binfo, "node_count": len(nt.nodes), "link_count": len(nt.links)}


def _collect_targets() -> tuple[list[bpy.types.Object], list[str]]:
    seen: set[str] = set()
    targets: list[bpy.types.Object] = []
    missing_explicit: list[str] = []

    for o in sorted(bpy.data.objects, key=lambda x: x.name):
        if o.name.startswith("PB_HallEsc_") and o.type == "MESH" and not o.hide_render:
            if o.name not in EXCLUDED_EXPLICIT and o.name not in seen:
                targets.append(o)
                seen.add(o.name)

    for nm in RECEPTION_AND_PORTAL0_MESHES:
        if nm in EXCLUDED_EXPLICIT:
            continue
        o = bpy.data.objects.get(nm)
        if o is None:
            missing_explicit.append(nm)
            continue
        if o.type != "MESH":
            raise RuntimeError(f"Objeto objetivo no es MESH: {nm} ({o.type})")
        if o.hide_render:
            continue
        if nm not in seen:
            targets.append(o)
            seen.add(nm)

    return targets, missing_explicit


def _is_passthrough_mat(mname: str) -> bool:
    low = mname.lower()
    return any(k in low for k in ("vidrio", "glass", "cristal", "decal", "logo"))


def _trace_ray(
    scene: bpy.types.Scene,
    deps: bpy.types.Depsgraph,
    Rinv,
    ow: Vector,
    tw: Vector,
    max_hops: int = 8,
) -> dict[str, Any]:
    d = (tw - ow).normalized()
    cur = ow.copy()
    hits: list[dict[str, Any]] = []
    final_obj = "SKY"
    final_dist = None
    for _ in range(max_hops):
        ok, hit, _n, idx, obj, _m = scene.ray_cast(deps, cur, d)
        if not ok:
            final_obj = "SKY"
            final_dist = None
            break
        dist = round((hit - ow).length, 2)
        hl = Rinv @ hit
        mname = "NONE"
        if obj.type == "MESH" and obj.data and obj.data.materials and idx < len(obj.data.polygons):
            slot = obj.data.polygons[idx].material_index
            if slot < len(obj.data.materials) and obj.data.materials[slot]:
                mname = obj.data.materials[slot].name
        hits.append({
            "obj": obj.name,
            "mat": mname,
            "dist_m": dist,
            "local": [round(hl.x, 2), round(hl.y, 2), round(hl.z, 2)],
        })
        final_obj = obj.name
        final_dist = dist
        if not _is_passthrough_mat(mname):
            break
        cur = hit + d * 0.05
    return {"final_obj": final_obj, "final_dist_m": final_dist, "hits": hits}


def _is_forbidden_hit(obj_name: str) -> bool:
    if obj_name == "SKY":
        return True
    return any(obj_name.startswith(pref) for pref in FORBIDDEN_HIT_PREFIXES)


def _run_ray_suite(scene: bpy.types.Scene, vl: bpy.types.ViewLayer, R, Rinv) -> dict[str, Any]:
    prev_vl = bpy.context.window.view_layer if bpy.context.window else None
    if bpy.context.window:
        bpy.context.window.view_layer = vl
    vl.update()
    deps = bpy.context.evaluated_depsgraph_get()
    try:
        straight: dict[str, Any] = {}
        v25: dict[str, Any] = {}
        bad: list[dict[str, Any]] = []

        for x in STRAIGHT_XS:
            res = _trace_ray(scene, deps, Rinv, R @ Vector((x, -10.0, 1.6)), R @ Vector((x, 0.5, 1.6)))
            key = f"X={x:.1f}"
            straight[key] = res
            if _is_forbidden_hit(res["final_obj"]):
                bad.append({"group": "straight", "key": key, "final_obj": res["final_obj"], "hits": res["hits"]})

        ow_v25 = R @ Vector((4.5, -16.5, 2.3))
        for x in V25_XS:
            res = _trace_ray(scene, deps, Rinv, ow_v25, R @ Vector((x, 0.5, 1.6)))
            key = f"X={x:.1f}"
            v25[key] = res
            if _is_forbidden_hit(res["final_obj"]):
                bad.append({"group": "v25", "key": key, "final_obj": res["final_obj"], "hits": res["hits"]})

        diag01 = _trace_ray(scene, deps, Rinv, Vector((-43.8, 19.2, 1.75)), Vector((-56.0, 16.5, 1.55)))
        diag02 = _trace_ray(scene, deps, Rinv, Vector((-48.5, 18.0, 1.65)), Vector((-62.0, 14.5, 1.50)))
        for label, dr in (("Diag_01", diag01), ("Diag_02", diag02)):
            if _is_forbidden_hit(dr["final_obj"]):
                bad.append({"group": "diag", "key": label, "final_obj": dr["final_obj"], "hits": dr["hits"]})

        return {
            "straight": straight,
            "v25": v25,
            "Diag_01": diag01,
            "Diag_02": diag02,
            "forbidden_hits": bad,
        }
    finally:
        if bpy.context.window and prev_vl is not None:
            bpy.context.window.view_layer = prev_vl


def _save_atomic(path: Path) -> int:
    tmp = path.with_suffix(".tmp.blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp), compress=True)
    os.replace(str(tmp), str(path))
    return int(path.stat().st_size)


def main() -> int:
    args = _parse_args()
    scene = bpy.context.scene
    blend_path = Path(bpy.data.filepath) if bpy.data.filepath else None

    root = bpy.data.objects.get(ROOT_OBJ_NAME)
    if root is None:
        raise RuntimeError(f"Falta objeto raiz: {ROOT_OBJ_NAME}")
    R = root.matrix_world.copy()
    Rinv = R.inverted()

    col_respaldo = bpy.data.collections.get(RESPALDO_COL_NAME)
    if col_respaldo is None:
        raise RuntimeError(f"Falta coleccion: {RESPALDO_COL_NAME}")
    col_sec01 = bpy.data.collections.get(SEC01_NAME)
    if col_sec01 is None or col_respaldo.name not in col_sec01.children:
        raise RuntimeError(f"{RESPALDO_COL_NAME} no esta bajo {SEC01_NAME}")

    tmp_respaldo_before = sorted(o.name for o in col_respaldo.objects if o.name.startswith("Tmp_Respaldo_"))
    mats_before = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}

    sectores_mod = _load_sectores_mod()
    diag_before = sectores_mod.diagnosticar_sectores(scene, SECTORES_JSON)
    lights_before = {
        vln: diag_before["view_layers"][vln]["luces_visibles_activas"]
        for vln in EXTERIOR_VLS
        if vln in diag_before["view_layers"]
    }

    targets, missing_explicit = _collect_targets()
    if missing_explicit:
        raise RuntimeError(f"Mallas explicitas faltantes: {missing_explicit}")

    rays_before: dict[str, Any] = {}
    for vln in EXTERIOR_VLS:
        vl = scene.view_layers.get(vln)
        if vl is None:
            raise RuntimeError(f"Falta ViewLayer: {vln}")
        rays_before[vln] = _run_ray_suite(scene, vl, R, Rinv)

    # Enlazar objetos sin duplicar ni desenlazar de su coleccion original
    existing_names = {o.name for o in col_respaldo.objects}
    newly_linked: list[str] = []
    already_linked: list[str] = []
    for o in targets:
        if o.type == "LIGHT":
            raise RuntimeError(f"Prohibido enlazar LIGHT en {RESPALDO_COL_NAME}: {o.name}")
        if o.name in EXCLUDED_EXPLICIT:
            raise RuntimeError(f"Prohibido enlazar objeto excluido: {o.name}")
        if o.name in existing_names:
            already_linked.append(o.name)
            continue
        col_respaldo.objects.link(o)
        newly_linked.append(o.name)

    # Conteo de geometria y validacion de 0 luces
    respaldo_objs = list(col_respaldo.objects)
    respaldo_lights = [o.name for o in respaldo_objs if o.type == "LIGHT"]
    linked_targets_meshes = [o for o in targets if o.type == "MESH" and o.data is not None]
    total_verts = sum(len(o.data.vertices) for o in linked_targets_meshes)
    total_polys = sum(len(o.data.polygons) for o in linked_targets_meshes)

    tmp_respaldo_after = sorted(o.name for o in col_respaldo.objects if o.name.startswith("Tmp_Respaldo_"))

    rays_after: dict[str, Any] = {}
    failures: list[str] = []
    for vln in EXTERIOR_VLS:
        vl = scene.view_layers[vln]
        res = _run_ray_suite(scene, vl, R, Rinv)
        rays_after[vln] = res
        d1 = res["Diag_01"]
        d2 = res["Diag_02"]
        if d1["final_obj"] != "PB_HallEsc_Pasaje_Muro_N":
            failures.append(f"{vln} Diag_01 hit {d1['final_obj']} @ {d1['final_dist_m']}m (esperado PB_HallEsc_Pasaje_Muro_N)")
        if d2["final_obj"] != "PB_HallEsc_Pasaje_Muro_N":
            failures.append(f"{vln} Diag_02 hit {d2['final_obj']} @ {d2['final_dist_m']}m (esperado PB_HallEsc_Pasaje_Muro_N)")
        if res["forbidden_hits"]:
            failures.append(f"{vln} forbidden_hits={len(res['forbidden_hits'])}")

    diag_after = sectores_mod.diagnosticar_sectores(scene, SECTORES_JSON)
    lights_after = {
        vln: diag_after["view_layers"][vln]["luces_visibles_activas"]
        for vln in EXTERIOR_VLS
        if vln in diag_after["view_layers"]
    }

    mats_after = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = {nm: {"before": mats_before[nm], "after": mats_after[nm]} for nm in LOCKED_MATERIALS if mats_before[nm] != mats_after[nm]}
    unpacked_file_images = sorted(
        im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None
    )

    if respaldo_lights:
        failures.append(f"Luces en {RESPALDO_COL_NAME}: {respaldo_lights}")
    if tmp_respaldo_before != tmp_respaldo_after:
        failures.append(f"Tmp_Respaldo_* alterados: {tmp_respaldo_before} -> {tmp_respaldo_after}")
    if locked_diffs:
        failures.append(f"Materiales bloqueados modificados: {list(locked_diffs.keys())}")
    if unpacked_file_images:
        failures.append(f"Imagenes FILE sin empaquetar: {unpacked_file_images}")
    if diag_after["enlaces_duplicados"]:
        failures.append(f"enlaces_duplicados: {diag_after['enlaces_duplicados']}")
    if not diag_after["todos_vl_iuac_root_activo"]:
        failures.append("todos_vl_iuac_root_activo=False")
    if not diag_after["todos_vl_sol_activo"]:
        failures.append("todos_vl_sol_activo=False")
    for vln in EXTERIOR_VLS:
        if lights_after[vln] != lights_before[vln]:
            failures.append(f"Luces activas cambiaron en {vln}: {lights_before[vln]} -> {lights_after[vln]}")

    saved_bytes = 0
    if not args.dry_run and not failures and blend_path is not None:
        saved_bytes = _save_atomic(blend_path)

    report = {
        "blend": str(blend_path) if blend_path else "",
        "blender_version": bpy.app.version_string,
        "dry_run": args.dry_run,
        "respaldo_collection": RESPALDO_COL_NAME,
        "tmp_respaldo_preserved": tmp_respaldo_after,
        "targets_count": len(targets),
        "newly_linked_count": len(newly_linked),
        "already_linked_count": len(already_linked),
        "linked_mesh_verts": total_verts,
        "linked_mesh_polys": total_polys,
        "respaldo_total_objs": len(respaldo_objs),
        "respaldo_lights": respaldo_lights,
        "lights_before": lights_before,
        "lights_after": lights_after,
        "enlaces_duplicados": diag_after["enlaces_duplicados"],
        "todos_sectores_presentes": diag_after["todos_sectores_presentes"],
        "todos_vl_iuac_root_activo": diag_after["todos_vl_iuac_root_activo"],
        "todos_vl_sol_activo": diag_after["todos_vl_sol_activo"],
        "locked_materials_diffs": locked_diffs,
        "unpacked_file_images": unpacked_file_images,
        "rays_before_summary": {
            vln: {
                "forbidden_count": len(r["forbidden_hits"]),
                "Diag_01": r["Diag_01"]["final_obj"],
                "Diag_02": r["Diag_02"]["final_obj"],
            }
            for vln, r in rays_before.items()
        },
        "rays_after": rays_after,
        "failures": failures,
        "saved_bytes": saved_bytes,
    }

    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("PASAJE_EXT_SYNC_REPORT=" + json.dumps({
        k: v for k, v in report.items() if k != "rays_after"
    }, ensure_ascii=False), flush=True)
    for vln, res in rays_after.items():
        print(f"  [{vln}] Diag_01={res['Diag_01']['final_obj']}@{res['Diag_01']['final_dist_m']}m Diag_02={res['Diag_02']['final_obj']}@{res['Diag_02']['final_dist_m']}m forbidden={len(res['forbidden_hits'])}", flush=True)
        for bad in res["forbidden_hits"]:
            print(f"    FORBIDDEN {bad['group']} {bad['key']}: {bad['final_obj']} hits={bad['hits']}", flush=True)

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
