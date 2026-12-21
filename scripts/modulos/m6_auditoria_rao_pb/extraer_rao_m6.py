"""
scripts/modulos/m6_auditoria_rao_pb/extraer_rao_m6.py

Extrae en solo lectura y de forma 100% aislada desde:
    escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend
hacia:
    escenas/trabajo/M6_auditoria_rao_pb/base_rao_pb_m6.blend

Conserva en origen exacto (0, 0, 0) únicamente:
  1. `M6_PB_RAO_Corregido` (copia exacta de `M1_PB_Ala_Este_Integrada` para
     reemplazo limpio plug-and-play dentro de INT_A).
  2. `M6_Base_Contexto_Fachada_PB` (envolvente/cascarón PB de Fachada 360 en
     Z <= 4.50 m: muros exteriores, ventanales, Vano 0, Loggia Sur, losa techo
     PB, referencias inmediatas; NO se re-importa en INT_A).

Calcula cierre transitivo completo de `parent`, `instance_collection`,
modificadores y constraints antes de eliminar colecciones no usadas para NO
perder plantillas de Collection Instances.

Uso:
    blender --factory-startup -b --python-exit-code 1 \
      --python scripts/modulos/m6_auditoria_rao_pb/extraer_rao_m6.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR.parent))
from _common import PROJECT_ROOT, check_blender_36, make_col, pack_and_save  # noqa: E402

SRC_M1_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M1_ensamblaje_edificio" / "escena_edificio_completo_m1.blend"
OUT_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M6_auditoria_rao_pb" / "base_rao_pb_m6.blend"
DEFAULT_INVENTORY_OUT = (
    PROJECT_ROOT / "escenas" / "trabajo" / "M6_auditoria_rao_pb" / "m6_base_inventory.json"
)

SRC_PB_COL = "M1_PB_Ala_Este_Integrada"
OUT_PB_COL = "M6_PB_RAO_Corregido"
OUT_CTX_COL = "M6_Base_Contexto_Fachada_PB"

EXCLUDED_CTX_COLS = {
    SRC_PB_COL,
    OUT_PB_COL,
    "M1_PA_Planta_Alta_Integrada",
    "M1_Piso2_APP_Integrado",
    "06b_Ext_Vehiculos_Estacionamiento",
    "04_Ext_Ala_Izquierda_Guardia",
    "03_Ext_Cuerpo_Central_BAER",
    "07_Respaldo_Interior_Temporal",
}

ALLOWED_CTX_COLS = {
    "01_Ext_Ala_Derecha_IUAC",
    "05_Ext_Fachada_Airside",
    "06_Ext_Vialidad_y_Entorno",
    "07b_Int_Recorrido_Aeropuerto",
    "M1_Empalmes_y_Huecos",
}

EXCLUDED_CTX_PREFIXES = (
    "PA_",
    "Piso2_",
    "Piso3_",
    "TWR_",
    "Int2_",
    "Int3",
    "Int4",
    "Int5",
    "Int6",
    "Int7",
    "Nave_Central_",
    "Guardia_",
    "BAER_",
    "Tmp_",
    "M1_Int3",
    "M1_Int4",
    "M1_P2_",
    "Cam_",
    "CAM_",
    "Entorno_",
    "Estac_",
    "Azotea_",
    "PatioAC_",
    "Torre_",
    "Broadleaf",
    "tree",
    "shrub",
    "IUAC_Barandal_Azotea",
    "IUAC_Frente_Pretil_",
    "Airside_Friso_",
    "Airside_Barandal_",
)


def parse_args(argv: list[str]) -> argparse.Namespace:
    args_list = argv[argv.index("--") + 1 :] if "--" in argv else []
    p = argparse.ArgumentParser(description="Extrae RAO PB + contexto Fachada PB desde M1.")
    p.add_argument("--src", default=str(SRC_M1_BLEND))
    p.add_argument("--out", default=str(OUT_BLEND))
    p.add_argument("--inventory", default=str(DEFAULT_INVENTORY_OUT))
    return p.parse_args(args_list)


def world_bbox(obj: bpy.types.Object) -> tuple[float, float, float, float, float, float] | None:
    if obj.type == "MESH" and obj.data is not None and len(obj.data.vertices) > 0:
        mw = obj.matrix_world
        pts = [mw @ v.co for v in obj.data.vertices]
        return (
            min(p.x for p in pts),
            max(p.x for p in pts),
            min(p.y for p in pts),
            max(p.y for p in pts),
            min(p.z for p in pts),
            max(p.z for p in pts),
        )
    if obj.bound_box and obj.type not in ("EMPTY", "LIGHT", "CAMERA"):
        pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        return (
            min(p.x for p in pts),
            max(p.x for p in pts),
            min(p.y for p in pts),
            max(p.y for p in pts),
            min(p.z for p in pts),
            max(p.z for p in pts),
        )
    if obj.type == "EMPTY" and obj.instance_collection is not None:
        mins: list[Vector] = []
        maxs: list[Vector] = []
        mw = obj.matrix_world
        stack: list[tuple[bpy.types.Collection, Any]] = [(obj.instance_collection, mw)]
        seen: set[int] = set()
        while stack:
            col, xform = stack.pop()
            key = (id(col), tuple(round(v, 4) for row in xform for v in row))
            if key in seen:
                continue
            seen.add(key)
            for child in col.objects:
                cmw = xform @ child.matrix_local
                if child.type == "MESH" and child.bound_box:
                    for c in child.bound_box:
                        p = cmw @ Vector(c)
                        mins.append(p)
                        maxs.append(p)
                elif child.type == "EMPTY" and child.instance_collection is not None:
                    stack.append((child.instance_collection, cmw))
            for sub in col.children:
                stack.append((sub, xform))
        if mins:
            return (
                min(p.x for p in mins),
                max(p.x for p in maxs),
                min(p.y for p in mins),
                max(p.y for p in maxs),
                min(p.z for p in mins),
                max(p.z for p in maxs),
            )
    t = obj.matrix_world.translation
    return (t.x, t.x, t.y, t.y, t.z, t.z)


def bbox_overlaps_pb_neighborhood(bb: tuple[float, float, float, float, float, float]) -> bool:
    return (
        bb[4] <= 4.50
        and bb[1] >= -8.0
        and bb[0] <= 35.0
        and bb[3] >= -8.0
        and bb[2] <= 42.0
    )


def should_include_context_obj(
    obj: bpy.types.Object,
    primary_col_name: str,
) -> tuple[bool, str]:
    if obj.type == "CAMERA":
        return False, "camera"
    if obj.name.startswith(EXCLUDED_CTX_PREFIXES):
        return False, "excluded_prefix"
    if obj.hide_viewport and obj.hide_render:
        return False, "hidden_both"
    if primary_col_name in EXCLUDED_CTX_COLS:
        return False, "excluded_col"
    if primary_col_name not in ALLOWED_CTX_COLS:
        return False, "other_col"

    # Explicit roof/envelope anchors of PB
    if obj.name in ("PB_Losa_Cubierta_Principal", "M1_Empalme_Vano0_Este"):
        return True, "explicit_pb_anchor"
    if obj.type == "LIGHT" and obj.data and obj.data.type == "SUN":
        return True, "sun_light"

    bb = world_bbox(obj)
    if bb is None:
        return False, "no_bbox"

    if primary_col_name == "01_Ext_Ala_Derecha_IUAC":
        if bb[4] < 4.20 and bb[5] <= 5.30:
            return True, "ala_derecha_pb"
        return False, "ala_derecha_high"

    if primary_col_name == "05_Ext_Fachada_Airside":
        if bb[4] < 3.70 and bb[5] <= 4.60 and bbox_overlaps_pb_neighborhood(bb):
            return True, "airside_pb"
        return False, "airside_high_or_far"

    if primary_col_name == "07b_Int_Recorrido_Aeropuerto":
        if obj.name.startswith("Int1_") and bb[5] <= 4.50:
            return True, "int1_pb"
        return False, "int_upper"

    if primary_col_name == "M1_Empalmes_y_Huecos":
        if obj.name.startswith("M1_Empalme_") and bb[5] <= 4.50:
            return True, "empalme_pb"
        return False, "empalme_high_or_cam"

    # 06_Ext_Vialidad_y_Entorno: only SUN lights or immediate sidewalk/floor slab near Loggia Sur
    if primary_col_name == "06_Ext_Vialidad_y_Entorno":
        if obj.type == "LIGHT":
            return False, "ctx_light_skip"
        dx = bb[1] - bb[0]
        if dx < 45.0 and bb[5] <= 0.30 and bbox_overlaps_pb_neighborhood(bb):
            return True, "sidewalk_pb"
        return False, "vialidad_far_or_large"

    return False, "outside_pb_neighborhood"


def collect_transitive_dependencies(
    roots: list[bpy.types.Object],
) -> tuple[set[bpy.types.Object], set[bpy.types.Collection]]:
    keep_objs: set[bpy.types.Object] = set()
    keep_cols: set[bpy.types.Collection] = set()
    obj_stack: list[bpy.types.Object] = list(roots)
    col_stack: list[bpy.types.Collection] = []

    while obj_stack or col_stack:
        while obj_stack:
            o = obj_stack.pop()
            if o is None or o in keep_objs:
                continue
            keep_objs.add(o)
            if o.parent is not None and o.parent not in keep_objs:
                obj_stack.append(o.parent)
            if o.instance_collection is not None and o.instance_collection not in keep_cols:
                col_stack.append(o.instance_collection)
            for mod in o.modifiers:
                for attr in ("object", "target", "start_cap", "end_cap", "offset_object", "origin"):
                    ref = getattr(mod, attr, None)
                    if isinstance(ref, bpy.types.Object) and ref not in keep_objs:
                        obj_stack.append(ref)
            for con in o.constraints:
                ref = getattr(con, "target", None)
                if isinstance(ref, bpy.types.Object) and ref not in keep_objs:
                    obj_stack.append(ref)
        while col_stack:
            c = col_stack.pop()
            if c is None or c in keep_cols:
                continue
            keep_cols.add(c)
            for co in c.objects:
                if co not in keep_objs:
                    obj_stack.append(co)
            for sub in c.children:
                if sub not in keep_cols:
                    col_stack.append(sub)

    return keep_objs, keep_cols


def build_inventory(
    col_pb: bpy.types.Collection,
    col_ctx: bpy.types.Collection,
) -> dict[str, Any]:
    pb_items: list[dict[str, Any]] = []
    for o in sorted(col_pb.objects, key=lambda x: x.name):
        bb = world_bbox(o)
        mats: list[str] = []
        imgs: list[str] = []
        if o.type == "MESH" and o.data is not None:
            seen_m: set[str] = set()
            seen_i: set[str] = set()
            for slot in o.material_slots:
                m = slot.material
                if m is None or m.name in seen_m:
                    continue
                seen_m.add(m.name)
                mats.append(m.name)
                if m.use_nodes and m.node_tree:
                    for n in m.node_tree.nodes:
                        if n.type == "TEX_IMAGE" and n.image is not None and n.image.name not in seen_i:
                            seen_i.add(n.image.name)
                            imgs.append(n.image.name)
        pb_items.append(
            {
                "name": o.name,
                "type": o.type,
                "m1_src_col": str(o.get("m1_src_col", "")),
                "parent": o.parent.name if o.parent else None,
                "instance_collection": o.instance_collection.name if o.instance_collection else None,
                "hide_viewport": bool(o.hide_viewport),
                "hide_render": bool(o.hide_render),
                "bbox": [round(v, 4) for v in bb] if bb else None,
                "materials": mats,
                "images": imgs,
            }
        )

    ctx_names = sorted(o.name for o in col_ctx.objects)
    tpl_cols = sorted(
        c.name for c in bpy.data.collections if c.name not in (OUT_PB_COL, OUT_CTX_COL)
    )
    return {
        "pb_count": len(pb_items),
        "ctx_count": len(ctx_names),
        "template_collections_count": len(tpl_cols),
        "template_collections": tpl_cols,
        "ctx_objects": ctx_names,
        "pb_objects": pb_items,
    }


def main() -> None:
    args = parse_args(sys.argv)
    ver = check_blender_36()
    print(f"[extraer_rao_m6] Blender {ver[0]}.{ver[1]}.{ver[2]}", flush=True)

    src_path = Path(args.src).resolve()
    out_path = Path(args.out).resolve()
    inv_path = Path(args.inventory).resolve()
    assert src_path.is_file(), f"No existe archivo fuente M1: {src_path}"

    bpy.ops.wm.open_mainfile(filepath=str(src_path), use_scripts=False)
    scene = bpy.context.scene

    src_pb = bpy.data.collections.get(SRC_PB_COL)
    if src_pb is None:
        raise RuntimeError(f"No existe la colección '{SRC_PB_COL}' en {src_path.name}")

    pb_objs = list(src_pb.all_objects)
    print(f"[extraer_rao_m6] Objetos en '{SRC_PB_COL}': {len(pb_objs)}", flush=True)
    if len(pb_objs) == 0:
        raise RuntimeError(f"'{SRC_PB_COL}' está vacía.")

    # Map each object to its primary scene collection name
    obj_primary_col: dict[bpy.types.Object, str] = {}
    for col in bpy.data.collections:
        if col.name in (OUT_PB_COL, OUT_CTX_COL):
            continue
        for o in col.objects:
            if o not in obj_primary_col:
                obj_primary_col[o] = col.name

    pb_obj_set = set(pb_objs)
    ctx_objs: list[bpy.types.Object] = []
    ctx_reasons: dict[str, int] = {}
    for o in list(scene.objects):
        if o in pb_obj_set:
            continue
        cname = obj_primary_col.get(o, "")
        keep, reason = should_include_context_obj(o, cname)
        if keep:
            ctx_objs.append(o)
            ctx_reasons[reason] = ctx_reasons.get(reason, 0) + 1

    print(f"[extraer_rao_m6] Objetos de contexto PB seleccionados: {len(ctx_objs)} | {ctx_reasons}", flush=True)

    # Create target collections at scene root (0,0,0)
    col_pb = make_col(OUT_PB_COL, link_to_scene=True)
    col_ctx = make_col(OUT_CTX_COL, link_to_scene=True)

    for o in pb_objs:
        if o.name not in col_pb.objects:
            col_pb.objects.link(o)

    for o in ctx_objs:
        if o.name not in col_ctx.objects:
            col_ctx.objects.link(o)

    # Compute transitive closure of parent/instance_collection/mod/constraint deps
    keep_objs, keep_tpl_cols = collect_transitive_dependencies(pb_objs + ctx_objs)
    keep_all_cols = keep_tpl_cols | {col_pb, col_ctx}
    print(
        f"[extraer_rao_m6] Cierre transitivo: {len(keep_objs)} objetos totales, "
        f"{len(keep_tpl_cols)} colecciones plantilla retenidas (desvinculadas).",
        flush=True,
    )

    # Ensure root scene.collection only has OUT_PB_COL and OUT_CTX_COL linked
    for ch in list(scene.collection.children):
        if ch.name not in (OUT_PB_COL, OUT_CTX_COL):
            scene.collection.children.unlink(ch)
    for so in list(scene.collection.objects):
        scene.collection.objects.unlink(so)

    # Unlink kept objects from obsolete collections so removal doesn't affect them
    for o in list(keep_objs):
        for c in list(o.users_collection):
            if c not in keep_all_cols:
                c.objects.unlink(o)

    # Remove unneeded objects
    removed_objs = 0
    for o in list(bpy.data.objects):
        if o not in keep_objs:
            bpy.data.objects.remove(o, do_unlink=True)
            removed_objs += 1

    # Remove unneeded collections
    removed_cols = 0
    for c in list(bpy.data.collections):
        if c not in keep_all_cols:
            bpy.data.collections.remove(c, do_unlink=True)
            removed_cols += 1

    # Ensure template collections are NOT linked to scene.collection directly
    for c in list(scene.collection.children):
        assert c.name in (OUT_PB_COL, OUT_CTX_COL), f"Colección inesperada en raíz: {c.name}"

    # Verify zero broken Collection Instances
    broken_instances = []
    for o in bpy.data.objects:
        if o.type == "EMPTY" and o.instance_type == "COLLECTION":
            if o.instance_collection is None or len(o.instance_collection.all_objects) == 0:
                broken_instances.append(o.name)
    assert not broken_instances, f"Instancias rotas tras extracción: {broken_instances[:10]}"

    # Preserve native render resolution 1920x1080 & Filmic
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Filmic"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"

    # Keep only active scene
    for sc in list(bpy.data.scenes):
        if sc != scene:
            bpy.data.scenes.remove(sc, do_unlink=True)

    # Purge orphans 3x
    for _ in range(3):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    print(
        f"[extraer_rao_m6] Limpieza: -{removed_objs} objs, -{removed_cols} cols | "
        f"PB={len(col_pb.objects)}, CTX={len(col_ctx.objects)}, TPL={len(bpy.data.collections)-2}, "
        f"IMGS={len(bpy.data.images)}",
        flush=True,
    )

    # Write inventory before saving
    inv_path.parent.mkdir(parents=True, exist_ok=True)
    inv_data = build_inventory(col_pb, col_ctx)
    inv_path.write_text(json.dumps(inv_data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[extraer_rao_m6] Inventario guardado: {inv_path}", flush=True)

    # Pack and save with zstd compression
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pack_and_save(out_path, purge_orphans=True, compress=True)

    size_bytes = out_path.stat().st_size
    size_mb = size_bytes / (1024 * 1024)
    print(
        f"[OK extraer_rao_m6] {out_path} -> {size_bytes:,} bytes ({size_mb:.2f} MiB)",
        flush=True,
    )


if __name__ == "__main__":
    main()
