"""
scripts/modulos/m1_ensamblaje_edificio/auditar_m1.py

Auditoría geométrica headless (Blender 3.6.23 LTS) para el Módulo M1:
  - fachada360   -> escenas/escena_fachada_360.blend
  - pb_ala_este  -> escenas/escena_ala_este_planta_baja.blend
  - planta_alta  -> escenas/planta_alta_colab.blend

Calcula bounding boxes mundiales reales (incluyendo Collection Instances sin
doble conteo de colecciones plantilla ocultas), verifica texturas empaquetadas,
audita fronteras de colisión/intrusión y clasifica zonas arquitectónicas.

Uso:
    blender --factory-startup -b "escenas/escena_fachada_360.blend" --python-exit-code 1 \
      --python "scripts/modulos/m1_ensamblaje_edificio/auditar_m1.py" -- \
      --role fachada360 --out /tmp/audit_fachada360.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, check_blender_36, load_empalme, module_paths

GEOM_TYPES = {"MESH", "CURVE", "FONT", "SURFACE"}


def parse_args(argv: list[str]) -> argparse.Namespace:
    script_args = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser(description="Auditoría geométrica headless M1 (Blender 3.6.23).")
    parser.add_argument(
        "--role",
        required=True,
        choices=("fachada360", "pb_ala_este", "planta_alta"),
        help="Rol de la escena .blend abierta.",
    )
    parser.add_argument(
        "--out",
        required=True,
        help="Ruta del archivo JSON de salida.",
    )
    return parser.parse_args(script_args)


def _merge_bbox(b1: list[float] | None, b2: list[float] | None) -> list[float] | None:
    if b1 is None:
        return list(b2) if b2 is not None else None
    if b2 is None:
        return list(b1)
    return [
        min(b1[0], b2[0]),
        max(b1[1], b2[1]),
        min(b1[2], b2[2]),
        max(b1[3], b2[3]),
        min(b1[4], b2[4]),
        max(b1[5], b2[5]),
    ]


def _round_bbox(bb: list[float] | None, digits: int = 4) -> list[float] | None:
    if bb is None:
        return None
    return [round(float(v), digits) for v in bb]


def _bboxes_intersect(a: list[float], b: list[float], eps: float = 0.001) -> bool:
    return (
        a[1] > b[0] + eps
        and a[0] < b[1] - eps
        and a[3] > b[2] + eps
        and a[2] < b[3] - eps
        and a[5] > b[4] + eps
        and a[4] < b[5] - eps
    )


def _geom_bbox_with_matrix(obj: bpy.types.Object, mat: Matrix) -> list[float] | None:
    if obj.type == "MESH":
        if obj.data is None or len(obj.data.vertices) == 0:
            return None
    elif obj.type in ("CURVE", "SURFACE"):
        if obj.data is None or len(obj.data.splines) == 0:
            return None
    elif obj.type == "FONT":
        if obj.data is None or not obj.data.body:
            return None
    else:
        return None

    pts = [mat @ Vector(c) for c in obj.bound_box]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    return [min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)]


def object_world_bbox(
    obj: bpy.types.Object,
    parent_mat: Matrix | None = None,
    _depth: int = 0,
) -> list[float] | None:
    """
    Calcula bbox mundial exacto [x0, x1, y0, y1, z0, z1] para geometría directa
    y recursivamente para Collection Instances (`EMPTY` con `instance_collection`).
    """
    if _depth > 8:
        return None
    mat = obj.matrix_world if parent_mat is None else (parent_mat @ obj.matrix_world)

    if obj.type in GEOM_TYPES:
        return _geom_bbox_with_matrix(obj, mat)

    if obj.type == "EMPTY" and obj.instance_type == "COLLECTION" and obj.instance_collection is not None:
        inst_col = obj.instance_collection
        offset = getattr(inst_col, "instance_offset", Vector((0.0, 0.0, 0.0)))
        base_mat = mat @ Matrix.Translation(-Vector(offset))
        agg: list[float] | None = None
        for sub in inst_col.all_objects:
            if sub.type in GEOM_TYPES:
                sub_bb = _geom_bbox_with_matrix(sub, base_mat @ sub.matrix_world)
                agg = _merge_bbox(agg, sub_bb)
            elif sub.type == "EMPTY" and sub.instance_type == "COLLECTION" and sub.instance_collection is not None:
                sub_bb = object_world_bbox(sub, parent_mat=base_mat, _depth=_depth + 1)
                agg = _merge_bbox(agg, sub_bb)
        return agg

    return None


def is_collection_linked_to_scene(col: bpy.types.Collection, scene_col: bpy.types.Collection) -> bool:
    if col == scene_col:
        return True
    stack = list(scene_col.children)
    visited = set()
    while stack:
        cur = stack.pop()
        if cur.name in visited:
            continue
        visited.add(cur.name)
        if cur == col:
            return True
        stack.extend(cur.children)
    return False


def build_collection_tree_stats(scene: bpy.types.Scene) -> list[dict[str, Any]]:
    scene_col = scene.collection
    parent_map: dict[str, list[str]] = defaultdict(list)
    for col in bpy.data.collections:
        for ch in col.children:
            parent_map[ch.name].append(col.name)
    for ch in scene_col.children:
        parent_map[ch.name].append("Scene Collection")

    view_layer = bpy.context.view_layer

    def find_layer_col(lc: bpy.types.LayerCollection, name: str) -> bpy.types.LayerCollection | None:
        if lc.collection.name == name:
            return lc
        for child in lc.children:
            found = find_layer_col(child, name)
            if found is not None:
                return found
        return None

    stats: list[dict[str, Any]] = []
    for col in sorted(bpy.data.collections, key=lambda c: c.name):
        lc = find_layer_col(view_layer.layer_collection, col.name)
        linked = is_collection_linked_to_scene(col, scene_col)
        agg_bb: list[float] | None = None
        root_count = 0
        inst_count = 0
        type_counts: dict[str, int] = defaultdict(int)

        for obj in col.objects:
            type_counts[obj.type] += 1
            if obj.parent is None:
                root_count += 1
            if obj.type == "EMPTY" and obj.instance_type == "COLLECTION" and obj.instance_collection is not None:
                inst_count += 1
            bb = object_world_bbox(obj)
            agg_bb = _merge_bbox(agg_bb, bb)

        stats.append(
            {
                "name": col.name,
                "parents": sorted(set(parent_map.get(col.name, []))),
                "linked_to_scene": linked,
                "hide_viewport": bool(col.hide_viewport),
                "hide_render": bool(col.hide_render),
                "layer_exclude": bool(lc.exclude) if lc is not None else None,
                "layer_hide_viewport": bool(lc.hide_viewport) if lc is not None else None,
                "obj_count": len(col.objects),
                "all_obj_count": len(col.all_objects),
                "root_obj_count": root_count,
                "instance_empty_count": inst_count,
                "type_counts": dict(sorted(type_counts.items())),
                "bbox": _round_bbox(agg_bb),
            }
        )
    return stats


def collect_common_info(scene: bpy.types.Scene, blend_path: str) -> dict[str, Any]:
    missing_images: list[dict[str, Any]] = []
    packed_count = 0
    for img in bpy.data.images:
        if img.source in ("GENERATED", "VIEWER"):
            continue
        if img.packed_file is not None:
            packed_count += 1
            continue
        if not img.filepath:
            continue
        abs_p = Path(bpy.path.abspath(img.filepath))
        if not abs_p.is_file():
            missing_images.append(
                {
                    "name": img.name,
                    "filepath": img.filepath,
                    "resolved": str(abs_p),
                    "users": img.users,
                }
            )

    lights = [o for o in scene.objects if o.type == "LIGHT"]
    sun_lights = [o.name for o in lights if o.data and o.data.type == "SUN"]
    world = scene.world
    world_info: dict[str, Any] = {"name": world.name if world else None, "has_nodes": False, "env_images": []}
    if world and world.use_nodes and world.node_tree:
        world_info["has_nodes"] = True
        for n in world.node_tree.nodes:
            if n.type == "TEX_ENVIRONMENT" and n.image is not None:
                world_info["env_images"].append(
                    {
                        "image_name": n.image.name,
                        "filepath": n.image.filepath,
                        "packed": n.image.packed_file is not None,
                    }
                )

    return {
        "blender_version": ".".join(str(v) for v in bpy.app.version),
        "blend_path": blend_path,
        "total_objects": len(bpy.data.objects),
        "scene_objects": len(scene.objects),
        "total_collections": len(bpy.data.collections),
        "packed_images_count": packed_count,
        "missing_external_images": missing_images,
        "world": world_info,
        "lights_count": len(lights),
        "sun_lights": sun_lights,
        "collections": build_collection_tree_stats(scene),
    }


def _name_prefix(name: str) -> str:
    parts = name.split("_")
    if len(parts) >= 2:
        return f"{parts[0]}_{parts[1]}"
    return parts[0]


def audit_fachada360(scene: bpy.types.Scene) -> dict[str, Any]:
    tmp_col = bpy.data.collections.get("07_Respaldo_Interior_Temporal")
    tmp_objects = []
    if tmp_col is not None:
        for o in sorted(tmp_col.objects, key=lambda x: x.name):
            tmp_objects.append(
                {
                    "name": o.name,
                    "type": o.type,
                    "hide_viewport": o.hide_viewport,
                    "hide_render": o.hide_render,
                    "bbox": _round_bbox(object_world_bbox(o)),
                }
            )

    int_col = bpy.data.collections.get("07b_Int_Recorrido_Aeropuerto")
    int_groups: dict[str, dict[str, Any]] = {}
    int_prefixes = ("Int1_", "Int2_", "Int3A_", "Int3B_", "Int4_", "Int5A_", "Int5B_", "Int6_", "Int7_")
    int7_objects: list[dict[str, Any]] = []

    if int_col is not None:
        grouped_objs: dict[str, list[bpy.types.Object]] = defaultdict(list)
        for o in int_col.objects:
            matched = "other"
            for pref in int_prefixes:
                if o.name.startswith(pref):
                    matched = pref.rstrip("_")
                    break
            grouped_objs[matched].append(o)
            if matched == "Int7":
                int7_objects.append(
                    {
                        "name": o.name,
                        "type": o.type,
                        "bbox": _round_bbox(object_world_bbox(o)),
                    }
                )
        for grp, objs in sorted(grouped_objs.items()):
            agg = None
            for o in objs:
                agg = _merge_bbox(agg, object_world_bbox(o))
            int_groups[grp] = {
                "count": len(objs),
                "bbox": _round_bbox(agg),
                "sample_names": [o.name for o in sorted(objs, key=lambda x: x.name)[:12]],
            }

    shell_prefixes = (
        "PA_",
        "Piso2_",
        "Torre_Antigua_",
        "Piso3_",
        "TWR_",
        "PB_Losa_",
        "PB_Azotea_",
        "IUAC_Este_",
        "IUAC_Frente_",
        "IUAC_Pasaje_",
        "IUAC_Ventanal_",
        "IUAC_Puerta_",
        "IUAC_Loggia_",
        "Nave_Central",
        "Torre_",
    )
    shell_objects: list[dict[str, Any]] = []
    for o in sorted(scene.objects, key=lambda x: x.name):
        if o.name.startswith(shell_prefixes):
            col_names = [c.name for c in o.users_collection]
            shell_objects.append(
                {
                    "name": o.name,
                    "type": o.type,
                    "collections": col_names,
                    "bbox": _round_bbox(object_world_bbox(o)),
                }
            )

    # Verificar objetos dentro de la caja interior TWR (M2 frontera)
    twr_interior_box = [-5.03, -1.07, 28.37, 32.28, 13.18, 15.88]
    twr_intrusions: list[dict[str, Any]] = []
    for o in sorted(scene.objects, key=lambda x: x.name):
        if o.type in ("LIGHT", "CAMERA"):
            continue
        bb = object_world_bbox(o)
        if bb is None:
            continue
        if _bboxes_intersect(bb, twr_interior_box, eps=0.002):
            twr_intrusions.append(
                {
                    "name": o.name,
                    "type": o.type,
                    "collections": [c.name for c in o.users_collection],
                    "bbox": _round_bbox(bb),
                }
            )

    cam_col = bpy.data.collections.get("08_Iluminacion_y_Camaras_360")
    cameras_08 = (
        sorted(o.name for o in cam_col.objects if o.type == "CAMERA") if cam_col is not None else []
    )
    all_cameras = sorted(o.name for o in scene.objects if o.type == "CAMERA")

    return {
        "tmp_respaldo_objects": tmp_objects,
        "int_recorrido_groups": int_groups,
        "int7_objects": sorted(int7_objects, key=lambda d: d["name"]),
        "shell_objects": shell_objects,
        "twr_interior_box_m": twr_interior_box,
        "twr_interior_intersecting_objects": twr_intrusions,
        "cameras_08": cameras_08,
        "all_cameras_count": len(all_cameras),
    }


def audit_pb_ala_este(scene: bpy.types.Scene) -> dict[str, Any]:
    skip_cols = {"03_Fachada_Exterior", "07_Camaras_y_Luces"}
    violations: dict[str, list[dict[str, Any]]] = defaultdict(list)

    root_objs = [o for o in scene.objects if o.parent is None]
    inst_objs = [
        o for o in scene.objects
        if o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection is not None
    ]

    for o in sorted(scene.objects, key=lambda x: x.name):
        col_names = [c.name for c in o.users_collection]
        if any(c in skip_cols for c in col_names):
            continue
        if o.type in ("LIGHT", "CAMERA"):
            continue
        bb = object_world_bbox(o)
        if bb is None:
            continue
        x0, x1, y0, y1, z0, z1 = bb
        entry = {
            "name": o.name,
            "type": o.type,
            "collections": col_names,
            "bbox": _round_bbox(bb),
        }

        if x1 > 29.22 and y0 < 15.80:
            violations["protrudes_east_south_zone"].append(entry)
        if x1 > 28.92 and y1 > 27.91:
            violations["protrudes_east_airside"].append(entry)
        if x1 > 29.54:
            violations["protrudes_east_anywhere"].append(entry)
        if y0 < 0.35:
            violations["protrudes_south_loggia"].append(entry)
        if x0 < 3.55 and y0 < 4.30:
            violations["intrudes_pasaje_vano0"].append(entry)
        if x0 < 0.00 and y0 < 4.50:
            violations["intrudes_hall_torre"].append(entry)
        if x0 < 0.00:
            violations["intrudes_west_x_lt_0"].append(entry)
        if y1 > 33.30 or (x0 < 0.20 and y1 > 19.20):
            violations["intrudes_north_or_torre_antigua"].append(entry)
        if z1 > 3.45:
            violations["high_z_above_345"].append(entry)

    # Resumir por prefijo cuando una lista es grande (> 60) para lectura compacta
    summarized: dict[str, Any] = {}
    for vkey, items in sorted(violations.items()):
        by_pref: dict[str, dict[str, Any]] = {}
        for it in items:
            pref = _name_prefix(it["name"])
            if pref not in by_pref:
                by_pref[pref] = {
                    "count": 0,
                    "collections": set(),
                    "union_bbox": None,
                    "samples": [],
                }
            grp = by_pref[pref]
            grp["count"] += 1
            grp["collections"].update(it["collections"])
            grp["union_bbox"] = _merge_bbox(grp["union_bbox"], it["bbox"])
            if len(grp["samples"]) < 5:
                grp["samples"].append(it["name"])

        pref_summary = {
            k: {
                "count": v["count"],
                "collections": sorted(v["collections"]),
                "union_bbox": _round_bbox(v["union_bbox"]),
                "samples": v["samples"],
            }
            for k, v in sorted(by_pref.items())
        }
        summarized[vkey] = {
            "total_count": len(items),
            "grouped_by_prefix": pref_summary,
            "items": items if len(items) <= 80 else items[:40],
            "truncated": len(items) > 80,
        }

    return {
        "root_objects_count": len(root_objs),
        "child_objects_count": len(scene.objects) - len(root_objs),
        "collection_instance_empties_count": len(inst_objs),
        "violations": summarized,
    }


def _classify_pa_zone(name: str, bb: list[float]) -> str:
    cx = 0.5 * (bb[0] + bb[1])
    cy = 0.5 * (bb[2] + bb[3])

    if name.startswith("EscPrinc_") or (-0.25 <= cx <= 3.25 and cy < -3.0):
        return "Escalera_Principal"
    if -14.15 <= cx <= -0.05 and -8.25 <= cy < -3.0:
        return "Aulas_Alfa_AB_Bravo"
    if -20.25 <= cx < -14.10 and -6.05 <= cy < -3.0:
        return "Jefatura_Bano"
    if -20.25 <= cx <= 4.85 and -3.15 <= cy <= 0.15:
        return "Pasillo_Principal"
    if -20.25 <= cx < -13.95 and 0.0 < cy <= 13.25:
        return "Coordinacion_PasilloOeste"
    if 2.90 <= cx <= 9.60 and -0.15 <= cy <= 3.75:
        return "Aula_Charlie"
    if -0.20 <= cx <= 3.05 and 0.0 < cy <= 19.05:
        return "Pasillo_12"
    if 3.0 <= cx <= 9.60 and 3.60 < cy <= 10.15:
        return "Descanso_1_Tecnica"
    if 2.90 <= cx <= 7.50 and 10.0 < cy <= 15.65:
        return "Depositos_1_2"
    if 2.85 <= cx <= 6.85 and 15.55 < cy <= 19.05:
        return "Escalera_Torre"
    if -0.20 <= cx <= 3.15 and 19.0 < cy <= 23.30:
        return "Vestibulo_Norte"
    if 3.0 <= cx <= 6.85 and 19.0 < cy <= 23.30:
        return "Aula_Delta"
    if -14.20 <= cx < 0.0 and 17.75 <= cy <= 23.30:
        return "Aula_Eco"
    if -14.20 <= cx < 0.0 and 15.80 <= cy < 17.95:
        return "Descanso_2"
    return "Patio_Central_Clausurada_NW"


def audit_planta_alta(scene: bpy.types.Scene) -> dict[str, Any]:
    ignore_cols = {"PA_Camaras", "PA_Cubierta_Exterior", "PA_Iluminacion_Cycles"}
    all_scene_objs = list(scene.objects)
    root_objs = [o for o in all_scene_objs if o.parent is None]
    inst_objs = [
        o for o in all_scene_objs
        if o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection is not None
    ]

    tpl_collections = sorted(
        c.name for c in bpy.data.collections
        if c.name.startswith("PA_Tpl_") or not is_collection_linked_to_scene(c, scene.collection)
    )

    zones: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"count": 0, "bbox": None, "collections": set(), "structural_ids": [], "sample_objs": []}
    )
    all_visible_bbox: list[float] | None = None
    unplaced_or_zero: list[str] = []

    for o in sorted(all_scene_objs, key=lambda x: x.name):
        col_names = [c.name for c in o.users_collection]
        if any(c in ignore_cols or c.startswith("PA_Tpl_") for c in col_names):
            continue
        if o.type in ("LIGHT", "CAMERA"):
            continue
        if o.hide_viewport or o.hide_render:
            continue
        bb = object_world_bbox(o)
        if bb is None:
            unplaced_or_zero.append(o.name)
            continue

        all_visible_bbox = _merge_bbox(all_visible_bbox, bb)
        zname = _classify_pa_zone(o.name, bb)
        z = zones[zname]
        z["count"] += 1
        z["bbox"] = _merge_bbox(z["bbox"], bb)
        z["collections"].update(col_names)
        if any(c in ("PA_Pisos_Losas", "PA_Muros_Columnas", "PA_Techos_Luminarias", "PA_Escaleras_Barandas") for c in col_names):
            if len(z["structural_ids"]) < 35:
                z["structural_ids"].append(o.name)
        elif len(z["sample_objs"]) < 10:
            z["sample_objs"].append(o.name)

    zone_report = {}
    for zname, info in sorted(zones.items()):
        zone_report[zname] = {
            "count": info["count"],
            "bbox": _round_bbox(info["bbox"]),
            "collections": sorted(info["collections"]),
            "structural_ids": info["structural_ids"],
            "sample_objs": info["sample_objs"],
        }

    # También inspeccionar PA_Entorno_Terminal_Base u objetos entorno en PA
    entorno_objs = [
        {"name": o.name, "collections": [c.name for c in o.users_collection], "bbox": _round_bbox(object_world_bbox(o))}
        for o in sorted(all_scene_objs, key=lambda x: x.name)
        if "Entorno" in o.name or "Terminal_Base" in o.name
    ]

    return {
        "root_objects_count": len(root_objs),
        "child_objects_count": len(all_scene_objs) - len(root_objs),
        "collection_instance_empties_count": len(inst_objs),
        "template_or_unlinked_collections": tpl_collections,
        "all_visible_non_roof_bbox": _round_bbox(all_visible_bbox),
        "entorno_objects": entorno_objs,
        "unplaced_or_empty_objects": unplaced_or_zero[:30],
        "zones": zone_report,
    }


def main() -> None:
    args = parse_args(sys.argv)
    check_blender_36()
    _ = load_empalme()
    _ = module_paths("M1", ensure_dirs=False)

    bpy.context.view_layer.update()
    scene = bpy.context.scene
    blend_path = str(Path(bpy.data.filepath).resolve()) if bpy.data.filepath else "<unsaved>"

    report: dict[str, Any] = {
        "role": args.role,
        "project_root": str(PROJECT_ROOT),
        "common": collect_common_info(scene, blend_path),
    }

    if args.role == "fachada360":
        report["details"] = audit_fachada360(scene)
    elif args.role == "pb_ala_este":
        report["details"] = audit_pb_ala_este(scene)
    elif args.role == "planta_alta":
        report["details"] = audit_planta_alta(scene)

    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] Auditoría '{args.role}' escrita en: {out_path}")


if __name__ == "__main__":
    main()
