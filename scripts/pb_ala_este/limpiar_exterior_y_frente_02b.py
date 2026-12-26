#!/usr/bin/env python3
"""
scripts/pb_ala_este/limpiar_exterior_y_frente_02b.py

Deja el modulo aislado 02B (escenas/escena_ala_este_planta_baja.blend) 100% SOLO INTERIOR:
- Elimina pergola/reja de concreto, jardinera, tierra, arbustos, arboles y luz exterior (RecP_Ext_*, RecP_Luz_Exterior_Jardin).
- Elimina piso exterior, acera, rampa y bordillos amarillos (Mesh_0..4).
- Elimina todo el arbol 03_Fachada_Ext (marquesina, columnas, cartel y matas exteriores).
- Elimina puertas dobles frontales de Recepcion (Puerta_w_rec_s_0/* y Puerta_w_rec_s_1/*).
- Elimina muro frontal, ventanales, vidrios, marcos, parteluces y estuco frontal de Recepcion
  (Mesh_65..101, Mesh_105..107, RecP_Ventana_Parteluz_*, RecP_Estuco_Izq_*).
- Elimina todas las pieles azules exteriores perimetrales (Pared_Pintura_Azul_Cepillada externas).
- Ajusta bordes Sur interiores (Mesh_456, Mesh_457 -> y>=0.05; Mesh_57 -> y>=0.08) para evitar colision con fachada real.
- Repara referencias de imagen muertas 0x0 sin empaquetar, purga huerfanos y guarda con compress=True.
- Copia localmente a escenas/trabajo/00_realismo/02B_PB_Ala_Este_Modificada_Optimizada.blend (SIN subir a Drive).
"""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

import bpy
from mathutils import Vector

PROJECT_ROOT = Path(os.environ.get("IUAC_PROJECT_ROOT") or Path(__file__).resolve().parents[2])
SRC_02B = PROJECT_ROOT / "escenas" / "escena_ala_este_planta_baja.blend"
DST_02B = PROJECT_ROOT / "escenas" / "trabajo" / "00_realismo" / "02B_PB_Ala_Este_Modificada_Optimizada.blend"

EXT_BLUE_SKINS = {
    "Mesh_458", "Mesh_58", "Mesh_61", "Mesh_64", "Mesh_207", "Mesh_467",
    "Mesh_652", "Mesh_655", "Mesh_660", "Mesh_682", "Bano_Hombre_Fachada_Norte_Ext",
    "Mesh_713", "Mesh_756", "Mesh_805", "Mesh_808", "Mesh_819", "Mesh_820",
    "Mesh_821", "Mesh_822", "Mesh_832", "Mesh_835", "Mesh_851", "Mesh_854",
}

FRONT_REC_MESHES = (
    {f"Mesh_{i}" for i in range(65, 102)}
    | {"Mesh_105", "Mesh_106", "Mesh_107"}
)

EXT_FLOOR_RAMP = {"Mesh_0", "Mesh_1", "Mesh_2", "Mesh_3", "Mesh_4"}

EXACT_DELETE = EXT_FLOOR_RAMP | FRONT_REC_MESHES | EXT_BLUE_SKINS | {"RecP_Luz_Exterior_Jardin"}


def collect_descendants(root_obj: bpy.types.Object) -> set[bpy.types.Object]:
    found = set()
    stack = [root_obj]
    while stack:
        cur = stack.pop()
        if cur in found:
            continue
        found.add(cur)
        stack.extend(list(cur.children))
    return found


def clamp_min_y_local(obj: bpy.types.Object | None, min_y: float) -> int:
    if obj is None or obj.type != "MESH" or not obj.data or not obj.data.vertices:
        return 0
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    mw = obj.matrix_world
    mwi = mw.inverted()
    changed = 0
    for v in obj.data.vertices:
        pw = mw @ v.co
        if pw.y < min_y - 1e-5:
            pw.y = min_y
            v.co = mwi @ pw
            changed += 1
    if changed:
        obj.data.update()
        obj.update_tag(refresh={"DATA", "OBJECT"})
    return changed


def world_bbox(obj: bpy.types.Object) -> tuple[float, float, float, float, float, float]:
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def walk_active_objs() -> set[bpy.types.Object]:
    active = set()
    def walk_lc(lc):
        if lc.exclude or lc.collection.hide_render:
            return
        for o in lc.collection.objects:
            active.add(o)
        for ch in lc.children:
            walk_lc(ch)
    walk_lc(bpy.context.view_layer.layer_collection)

    tpl = set()
    def add_col_rec(col):
        for o in col.objects:
            tpl.add(o)
        for ch in col.children:
            add_col_rec(ch)

    for col in bpy.data.collections:
        if "Tpl" in col.name or "Template" in col.name:
            add_col_rec(col)
    for o in list(active):
        if o.instance_collection is not None:
            add_col_rec(o.instance_collection)
    return active - tpl


def main() -> None:
    assert SRC_02B.is_file(), f"Missing {SRC_02B}"
    size_before = SRC_02B.stat().st_size / 1e6

    bpy.ops.wm.open_mainfile(filepath=str(SRC_02B))
    bpy.context.view_layer.update()

    objs_before = len(bpy.data.objects)
    to_delete: set[bpy.types.Object] = set()

    # 1. Arboles completos a eliminar
    for root_name in ("03_Fachada_Ext", "Puerta_w_rec_s_0", "Puerta_w_rec_s_1"):
        r = bpy.data.objects.get(root_name)
        if r is not None:
            to_delete |= collect_descendants(r)

    # 2. Prefijos y nombres exactos
    for o in list(bpy.data.objects):
        if o.name in EXACT_DELETE:
            to_delete.add(o)
        elif o.name.startswith(("RecP_Ext_", "Puerta_w_rec_s_", "RecP_Estuco_Izq_", "RecP_Ventana_Parteluz_")):
            to_delete.add(o)

    rm_names = sorted(o.name for o in to_delete)
    rm_count = len(to_delete)
    if to_delete:
        bpy.data.batch_remove(ids=list(to_delete))

    bpy.context.view_layer.update()

    # 3. Ajuste milimetrico anti-colision en bordes Sur interiores
    clamp_stats = {
        "Mesh_456": clamp_min_y_local(bpy.data.objects.get("Mesh_456"), 0.05),
        "Mesh_457": clamp_min_y_local(bpy.data.objects.get("Mesh_457"), 0.05),
        "Mesh_465": clamp_min_y_local(bpy.data.objects.get("Mesh_465"), 0.05),
        "Mesh_57": clamp_min_y_local(bpy.data.objects.get("Mesh_57"), 0.08),
    }

    # 4. Reparar referencias de imagen sin empaquetar (0x0 muertas o existentes en disco)
    packed_imgs = [im for im in bpy.data.images if im.packed_file]
    fixed_unpacked = []
    for im in list(bpy.data.images):
        if im.source != "FILE" or im.packed_file:
            continue
        abs_fp = Path(bpy.path.abspath(im.filepath)) if im.filepath else None
        if abs_fp and abs_fp.is_file():
            im.pack()
            fixed_unpacked.append((im.name, "packed"))
            continue
        base = re.sub(r"\.\d+$", "", im.name)
        prefix = re.sub(r"\d+$", "", base.split("_")[0].lower())
        cand = next((p for p in packed_imgs if re.sub(r"\.\d+$", "", p.name).lower() == base.lower()), None)
        if cand is None and prefix:
            cand = next((p for p in packed_imgs if p.name.lower().startswith(prefix)), None)
        if cand is not None:
            for mat in bpy.data.materials:
                if mat.use_nodes and mat.node_tree:
                    for n in mat.node_tree.nodes:
                        if n.type == "TEX_IMAGE" and n.image == im:
                            n.image = cand
            fixed_unpacked.append((im.name, f"remapped->{cand.name}"))
            bpy.data.images.remove(im)
        elif im.size[0] == 0 and im.size[1] == 0:
            for mat in bpy.data.materials:
                if mat.use_nodes and mat.node_tree:
                    for n in mat.node_tree.nodes:
                        if n.type == "TEX_IMAGE" and n.image == im:
                            n.image = None
            fixed_unpacked.append((im.name, "unlinked_dead_0x0"))
            bpy.data.images.remove(im)

    # 5. Purgar huerfanos x3
    for _ in range(3):
        try:
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            break

    bpy.context.view_layer.update()

    # 6. Aserciones obligatorias
    forbidden_prefixes = ("RecP_Ext_", "Puerta_w_rec_s_", "RecP_Estuco_Izq_", "RecP_Ventana_Parteluz_")
    leftover_forbidden = [
        o.name for o in bpy.data.objects
        if o.name in EXACT_DELETE or o.name == "03_Fachada_Ext" or o.name.startswith(forbidden_prefixes)
    ]
    print(f"[CHECK] leftover_forbidden = {len(leftover_forbidden)} {leftover_forbidden[:10]}", flush=True)
    assert not leftover_forbidden, f"Forbidden objects remain: {leftover_forbidden}"

    active = walk_active_objs()
    neg_y = []
    for o in active:
        if o.type != "MESH" or not o.data or not o.data.vertices:
            continue
        bb = world_bbox(o)
        if bb[2] < -0.02:
            neg_y.append((o.name, round(bb[2], 3), round(bb[3], 3), o.parent.name if o.parent else None))
    neg_y.sort(key=lambda t: t[1])
    print(f"[CHECK] active meshes with ymin < -0.02: {len(neg_y)} {neg_y[:20]}", flush=True)
    assert not neg_y, f"Active meshes remain at y < -0.02: {neg_y[:20]}"

    n3 = bpy.data.objects.get("Auditorio_Silla_F01_N3")
    assert n3 is not None, "Missing Auditorio_Silla_F01_N3"
    n3_y = n3.matrix_world.translation.y
    print(f"[CHECK] Auditorio_Silla_F01_N3 y = {n3_y:.3f}", flush=True)
    assert 34.0 <= n3_y <= 34.4, f"Unexpected Auditorio_Silla_F01_N3 y={n3_y:.3f}"

    unpacked = [im.name for im in bpy.data.images if im.source == "FILE" and not im.packed_file]
    print(f"[CHECK] unpacked images = {len(unpacked)} {unpacked[:10]}", flush=True)
    assert not unpacked, f"Unpacked images remain: {unpacked[:10]}"

    # Comprobar Ficus interior y mostrador intactos
    for req in ("RecP_Planta_Ficus", "RecP_Mostrador_Tope_Roble", "RecP_Muro_Concreto_Fondo", "02_Techos_LED", "Logo_IUAC_Root", "Logo_INAC_Root"):
        assert bpy.data.objects.get(req) is not None, f"Missing required interior object: {req}"

    bpy.ops.wm.save_as_mainfile(filepath=str(SRC_02B), compress=True)
    size_after = SRC_02B.stat().st_size / 1e6

    DST_02B.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SRC_02B, DST_02B)

    summary = {
        "size_mb_before": round(size_before, 2),
        "size_mb_after": round(size_after, 2),
        "objs_before": objs_before,
        "objs_after": len(bpy.data.objects),
        "removed_count": rm_count,
        "removed_sample": rm_names[:15],
        "clamp_stats": clamp_stats,
        "fixed_unpacked": fixed_unpacked,
        "auditorio_n3_y": round(n3_y, 3),
        "images_total": len(bpy.data.images),
        "copied_to": str(DST_02B),
    }
    print("[CLEAN_02B_DONE]", json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
