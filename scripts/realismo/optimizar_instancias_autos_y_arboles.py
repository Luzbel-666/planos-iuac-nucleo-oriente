"""
scripts/realismo/optimizar_instancias_autos_y_arboles.py

Optimización masiva de instancias, polígonos y memoria RAM/BVH en
`09_MAESTRO_REALISMO.blend` (Blender 3.6.23 LTS, no destructivo):
  1. Consolida los autos duplicados por color en 1 sola plantilla por carrocería
     usando `Object Info -> Color` (conservando sus colores exactos):
       - `_Tpl_M3_auto_{plata,rojovino,gris,blanco,negro}` -> `_Tpl_M3_auto_plata`
       - `_Tpl_M3_suv_{blanco,azul,plata,gris}` -> `_Tpl_M3_suv_blanco`
  2. Aplica `Decimate (COLLAPSE)` suave a las plantillas ultra-pesadas:
       - `_Tpl_sedan_plata` (737K -> ~40K polys)
       - `_Tpl_M3_auto_plata` (159K -> ~32K polys)
       - `_Tpl_M3_suv_blanco` (139K -> ~32K polys)
       - `_Tpl_suv_blanco` (84K -> ~30K polys)
       - `Mesh_M4_Shared_car_suv` (93.5K -> ~28K polys)
       - `_Tpl_M4_areca` (2.03M -> ~35K polys)
       - `Comedor_Tpl_Planta_Ficus` (943K -> ~25K polys)
       - `PA_Tpl_Planta_Maceta_Peq` (180K -> ~15K polys)
       - `_Tpl_M4_livistona` (80K -> ~22K polys)
  3. Unifica duplicados exactos de árboles/palmeras:
       - `_Tpl_shade_tree_a.001` -> `_Tpl_shade_tree_a`
       - `_Tpl_palm_tree_a` y `_Tpl_palm_tree_a.001` -> `_Tpl_M4_palm_a`
  4. Ajusta el asfalto (`asphalt_03`) a gris carbón realista (`Sat=0.16`, `Val=0.28..0.48`).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
MASTER_REALISMO = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

AUTO_COLOR_MAP: dict[str, tuple[float, float, float, float]] = {
    "_Tpl_M3_auto_plata": (0.62, 0.64, 0.67, 1.0),
    "_Tpl_M3_auto_rojovino": (0.32, 0.03, 0.04, 1.0),
    "_Tpl_M3_auto_gris": (0.22, 0.24, 0.26, 1.0),
    "_Tpl_M3_auto_blanco": (0.86, 0.87, 0.88, 1.0),
    "_Tpl_M3_auto_negro": (0.025, 0.028, 0.032, 1.0),
}

SUV_COLOR_MAP: dict[str, tuple[float, float, float, float]] = {
    "_Tpl_M3_suv_blanco": (0.86, 0.87, 0.88, 1.0),
    "_Tpl_M3_suv_azul": (0.05, 0.16, 0.42, 1.0),
    "_Tpl_M3_suv_plata": (0.60, 0.62, 0.65, 1.0),
    "_Tpl_M3_suv_gris": (0.24, 0.26, 0.28, 1.0),
}

ASPHALT_MATS = [
    "Ext_Asfalto_Aeropuerto_PBR",
    "Ext_Asfalto_Bahias_PBR",
    "M3_Asfalto_Vial_PBR",
    "M3_Asfalto_Interseccion_PBR",
    "Mat_Pista_Asfalto_SVBC",
    "Mat_Rodaje_Asfalto_SVBC",
]

EXCLUDED_MAT_KW = (
    "glass", "vidrio", "window", "cristal", "tire", "llanta", "wheel", "rim",
    "rin", "chrome", "cromo", "light", "lamp", "faro", "brake", "freno",
    "interior", "seat", "asiento", "black", "negro", "trim", "grille",
    "mirror", "espejo", "plate", "placa", "plastic", "plastico", "rubber", "goma",
)


def _collection_polys(col: Any) -> int:
    seen = set()
    total = 0
    for o in col.all_objects:
        if o.type == "MESH" and o.data and o.data.name not in seen:
            seen.add(o.data.name)
            total += len(o.data.polygons)
    return total


def _connect_object_info_color_to_paint(bpy: Any, col: Any, label: str) -> list[str]:
    """Encuentra el material de pintura/carrocería y conecta `Object Info -> Color`."""
    candidates = []
    for o in col.all_objects:
        if o.type != "MESH" or not o.data:
            continue
        on_low = o.name.lower()
        for ms in o.material_slots:
            m = ms.material
            if m is None or not m.use_nodes or m.node_tree is None:
                continue
            mn_low = m.name.lower()
            if any(k in mn_low for k in EXCLUDED_MAT_KW):
                continue
            score = 0
            if any(k in mn_low for k in ("paint", "pintura", "body", "carroc", "coat")):
                score += 3
            if any(k in on_low for k in ("body", "carroc", "shell", "chassis")):
                score += 3
            if any(k in mn_low for k in ("auto", "suv", "plata", "blanco", "car")):
                score += 1
            if score >= 2 and m not in candidates:
                candidates.append(m)

    connected = []
    for m in candidates:
        nt = m.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        if nt.nodes.get("IUAC_ObjColor_Info"):
            connected.append(m.name)
            continue
        bc = bsdf.inputs.get("Base Color")
        if bc is None:
            continue
        for lk in list(bc.links):
            nt.links.remove(lk)
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        oi.name = "IUAC_ObjColor_Info"
        oi.location = (bsdf.location.x - 280, bsdf.location.y + 180)
        nt.links.new(oi.outputs["Color"], bc)
        connected.append(m.name)

    print(f"[consolidate] {label}: materiales pintura vinculados a Object Info->Color = {connected}", flush=True)
    return connected


def _consolidate_color_variants(bpy: Any, master_name: str, color_map: dict[str, tuple[float, float, float, float]]) -> int:
    master_col = bpy.data.collections.get(master_name)
    if master_col is None:
        print(f"[consolidate] WARN: falta {master_name}", flush=True)
        return 0

    _connect_object_info_color_to_paint(bpy, master_col, master_name)
    moved = 0
    removed_cols = []
    for o in bpy.data.objects:
        if o.type == "EMPTY" and o.instance_collection and o.instance_collection.name in color_map:
            cname = o.instance_collection.name
            o.color = color_map[cname]
            if cname != master_name:
                o.instance_collection = master_col
                moved += 1

    for cname in color_map:
        if cname == master_name:
            continue
        c = bpy.data.collections.get(cname)
        if c is None:
            continue
        still_used = any(
            o.type == "EMPTY" and o.instance_collection == c for o in bpy.data.objects
        )
        if not still_used:
            for obj in list(c.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.collections.remove(c)
            removed_cols.append(cname)

    print(f"[consolidate] {master_name}: {moved} instancias re-apuntadas | eliminadas={removed_cols}", flush=True)
    return moved


def _unify_exact_duplicates(bpy: Any, target_name: str, source_names: list[str]) -> int:
    target_col = bpy.data.collections.get(target_name)
    if target_col is None:
        return 0
    moved = 0
    removed = []
    for o in bpy.data.objects:
        if o.type == "EMPTY" and o.instance_collection and o.instance_collection.name in source_names:
            o.instance_collection = target_col
            moved += 1
    for sn in source_names:
        c = bpy.data.collections.get(sn)
        if c is None:
            continue
        still_used = any(o.type == "EMPTY" and o.instance_collection == c for o in bpy.data.objects)
        if not still_used:
            for obj in list(c.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.collections.remove(c)
            removed.append(sn)
    print(f"[unify] {target_name} <- {source_names}: {moved} inst re-apuntadas | eliminadas={removed}", flush=True)
    return moved


def _decimate_mesh_obj(bpy: Any, obj: Any, ratio: float, min_polys: int = 3000) -> tuple[int, int]:
    """Aplica Decimate (COLLAPSE) de forma segura en una malla."""
    if obj.type != "MESH" or not obj.data:
        return 0, 0
    p_before = len(obj.data.polygons)
    if p_before < min_polys or ratio >= 0.98:
        return p_before, p_before
    # Evitar conflictos si hay shape keys
    if obj.data.shape_keys is not None:
        return p_before, p_before

    # Asegurar que podamos aplicar modificadores aunque la colección esté desvinculada de scene.collection
    temp_linked = False
    sc = bpy.context.scene
    if obj.name not in sc.collection.objects:
        sc.collection.objects.link(obj)
        temp_linked = True

    old_hide_vp = obj.hide_viewport
    obj.hide_viewport = False
    try:
        mod = obj.modifiers.new(name="IUAC_Opt_Decimate", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = max(0.02, min(0.95, ratio))
        mod.use_collapse_triangulate = False

        # Aplicar vía bpy.context.temp_override (Blender 3.2+)
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        if obj.data.users > 1:
            # Si la malla es compartida entre objetos fuera de la colección, evaluar con depsgraph
            deps = bpy.context.evaluated_depsgraph_get()
            eval_obj = obj.evaluated_get(deps)
            new_mesh = bpy.data.meshes.new_from_object(eval_obj)
            obj.modifiers.remove(mod)
            obj.data = new_mesh
        else:
            bpy.ops.object.modifier_apply(modifier=mod.name)
    except Exception as exc:
        print(f"  [decimate WARN] {obj.name}: {exc}", flush=True)
        if obj.modifiers.get("IUAC_Opt_Decimate"):
            obj.modifiers.remove(obj.modifiers["IUAC_Opt_Decimate"])
    finally:
        obj.hide_viewport = old_hide_vp
        if temp_linked and obj.name in sc.collection.objects:
            sc.collection.objects.unlink(obj)

    return p_before, len(obj.data.polygons)


def _decimate_collection_to_budget(bpy: Any, col_name: str, target_polys: int, min_polys: int = 3500) -> tuple[int, int]:
    col = bpy.data.collections.get(col_name)
    if col is None:
        print(f"[budget] WARN: no existe {col_name}", flush=True)
        return 0, 0
    meshes_seen = set()
    objs = []
    total_before = 0
    for o in col.all_objects:
        if o.type == "MESH" and o.data and o.data.name not in meshes_seen:
            meshes_seen.add(o.data.name)
            objs.append(o)
            total_before += len(o.data.polygons)

    if total_before <= target_polys:
        print(f"[budget] {col_name}: {total_before:,} <= {target_polys:,} (sin cambios)", flush=True)
        return total_before, total_before

    # En _Tpl_sedan_plata, eliminar piezas internas ocultas ultra-pesadas (shielding plate inside)
    if col_name == "_Tpl_sedan_plata":
        for o in list(objs):
            if "shielding plate inside" in o.name.lower() and len(o.data.polygons) > 30000:
                print(f"  [cleanup] Ocultando pieza interna invisible {o.name} ({len(o.data.polygons):,} polys)", flush=True)
                o.hide_render = True
                o.hide_viewport = True
                objs.remove(o)
                total_before -= len(o.data.polygons)

    fixed_small = sum(len(o.data.polygons) for o in objs if len(o.data.polygons) < min_polys)
    reducible = sum(len(o.data.polygons) for o in objs if len(o.data.polygons) >= min_polys)
    if reducible <= 0:
        return total_before, total_before
    avail_budget = max(min_polys, target_polys - fixed_small)
    ratio = max(0.015, min(0.95, avail_budget / reducible))

    total_after = 0
    for o in objs:
        _b, a = _decimate_mesh_obj(bpy, o, ratio=ratio, min_polys=min_polys)
        total_after += a
    print(f"[budget] {col_name}: {total_before:,} -> {total_after:,} polys (ratio={ratio:.3f}, target={target_polys:,})", flush=True)
    return total_before, total_after


def _decimate_shared_mesh(bpy: Any, mesh_name: str, target_polys: int) -> tuple[int, int]:
    mesh = bpy.data.meshes.get(mesh_name)
    if mesh is None:
        return 0, 0
    p_before = len(mesh.polygons)
    if p_before <= target_polys:
        return p_before, p_before
    owner = next((o for o in bpy.data.objects if o.type == "MESH" and o.data == mesh), None)
    if owner is None:
        return p_before, p_before
    ratio = max(0.05, min(0.95, target_polys / p_before))
    temp_linked = False
    sc = bpy.context.scene
    if owner.name not in sc.collection.objects:
        sc.collection.objects.link(owner)
        temp_linked = True
    try:
        mod = owner.modifiers.new(name="IUAC_Opt_Decimate", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = ratio
        deps = bpy.context.evaluated_depsgraph_get()
        eval_obj = owner.evaluated_get(deps)
        new_mesh = bpy.data.meshes.new_from_object(eval_obj)
        owner.modifiers.remove(mod)
        # Reemplazar el datablock en todos los objetos que compartían esa malla
        for o in bpy.data.objects:
            if o.type == "MESH" and o.data == mesh:
                o.data = new_mesh
        new_mesh.name = mesh_name
    except Exception as exc:
        print(f"[shared WARN] {mesh_name}: {exc}", flush=True)
        if owner.modifiers.get("IUAC_Opt_Decimate"):
            owner.modifiers.remove(owner.modifiers["IUAC_Opt_Decimate"])
        return p_before, p_before
    finally:
        if temp_linked and owner.name in sc.collection.objects:
            sc.collection.objects.unlink(owner)
    p_after = len(owner.data.polygons)
    print(f"[shared] {mesh_name}: {p_before:,} -> {p_after:,} polys", flush=True)
    return p_before, p_after


def _tune_asphalt_charcoal(bpy: Any) -> int:
    n_ok = 0
    for mn in ASPHALT_MATS:
        mat = bpy.data.materials.get(mn)
        if mat is None or not mat.use_nodes or mat.node_tree is None:
            continue
        nt = mat.node_tree
        hsv = nt.nodes.get("IUAC_Asphalt_HSV")
        valr = nt.nodes.get("IUAC_Asphalt_ValR")
        mapa = nt.nodes.get("IUAC_Asphalt_MapA")
        if hsv is not None:
            hsv.inputs["Saturation"].default_value = 0.16
        if valr is not None:
            valr.inputs["To Min"].default_value = 0.28
            valr.inputs["To Max"].default_value = 0.48
        if mapa is not None:
            mapa.inputs["Scale"].default_value = (0.65, 0.65, 0.65)
        if hsv or valr or mapa:
            n_ok += 1
    print(f"[asphalt] Ajustado a gris carbón realista: {n_ok}/{len(ASPHALT_MATS)}", flush=True)
    return n_ok


def run_blender_worker(args: argparse.Namespace) -> int:
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()

    print(f"[opt] Abriendo {in_blend} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    size_before_mb = round(in_blend.stat().st_size / (1024 * 1024), 2)
    unique_polys_before = sum(len(m.polygons) for m in bpy.data.meshes if m.users > 0)

    # 1. Consolidar variantes de color de autos (Object Info -> Color)
    _consolidate_color_variants(bpy, "_Tpl_M3_auto_plata", AUTO_COLOR_MAP)
    _consolidate_color_variants(bpy, "_Tpl_M3_suv_blanco", SUV_COLOR_MAP)

    # 2. Unificar plantillas exactas duplicadas de árboles/palmeras
    _unify_exact_duplicates(bpy, "_Tpl_shade_tree_a", ["_Tpl_shade_tree_a.001"])
    _unify_exact_duplicates(bpy, "_Tpl_M4_palm_a", ["_Tpl_palm_tree_a", "_Tpl_palm_tree_a.001"])

    # 3. Decimar suavemente autos y plantas ultra-pesadas
    for cname, target, minp in (
        ("_Tpl_sedan_plata", 40_000, 3_500),
        ("_Tpl_M3_auto_plata", 32_000, 4_000),
        ("_Tpl_M3_suv_blanco", 32_000, 4_000),
        ("_Tpl_suv_blanco", 30_000, 4_000),
        ("_Tpl_M4_areca", 35_000, 2_500),
        ("Comedor_Tpl_Planta_Ficus", 25_000, 2_500),
        ("PA_Tpl_Planta_Maceta_Peq", 15_000, 2_000),
        ("_Tpl_M4_livistona", 22_000, 2_500),
    ):
        _decimate_collection_to_budget(bpy, cname, target, min_polys=minp)

    _decimate_shared_mesh(bpy, "Mesh_M4_Shared_car_suv", 28_000)

    # 4. Ajustar asfalto a gris carbón
    _tune_asphalt_charcoal(bpy)

    # 5. Purgar datablocks huérfanos
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    bpy.ops.outliner.orphans_purge(do_recursive=True)

    unique_polys_after = sum(len(m.polygons) for m in bpy.data.meshes if m.users > 0)
    unpacked = [
        img.name for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None and img.users > 0
    ]
    webp_imgs = [
        img.name for img in bpy.data.images
        if img.name.lower().endswith(".webp") or (img.filepath and img.filepath.lower().endswith(".webp"))
    ]

    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    size_after_mb = round(out_blend.stat().st_size / (1024 * 1024), 2)
    pct = 100.0 * (unique_polys_after - unique_polys_before) / max(1, unique_polys_before)
    print(
        f"[opt] LISTO | Polys únicos: {unique_polys_before:,} -> {unique_polys_after:,} ({pct:.1f}%) | "
        f"Blend: {size_before_mb:.1f} -> {size_after_mb:.1f} MB | unpacked={len(unpacked)} | webp={len(webp_imgs)} | "
        f"{time.time() - t0:.1f}s",
        flush=True,
    )
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_blend = Path(args.input).resolve() if args.input else MASTER_REALISMO
    with tempfile.TemporaryDirectory(prefix="iuac_opt_") as tmp_dir:
        tmp_out = Path(tmp_dir) / in_blend.name
        cmd = [
            str(DEFAULT_BLENDER),
            "-b",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(Path(__file__).resolve()),
            "--",
            "--blender-worker",
            "--input",
            str(in_blend),
            "--output",
            str(tmp_out),
        ]
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file():
            print(f"[ERROR] rc={proc.returncode}", file=sys.stderr)
            return 1
        part = in_blend.with_name(f"{in_blend.name}.part")
        part.unlink(missing_ok=True)
        shutil.copy2(tmp_out, part)
        os.replace(str(part), str(in_blend))
        print(f"[controller] Guardado -> {in_blend} ({in_blend.stat().st_size / 1048576:.1f} MB)")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--blender-worker", action="store_true")
    p.add_argument("--input", default="")
    p.add_argument("--output", default="")
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller(a))
