"""
scripts/modulos/int_b_mapa_m3_m4/extraer_base_vialidad_int_b.py

Extrae de forma NO destructiva (solo lectura sobre `m3_iter_20`) los 595 objetos
de vialidad 3D, islas, cerca blanca, plaza JAA, galpones este y vehículos en vía
que M3 cedió a INT_B a partir de `m3_iter_23`, guardándolos empaquetados en:
    escenas/assets/models/int_b_m3_m4/int_b_vialidad_y_contexto_base.blend

Uso:
    $HOME/.local/bin/blender -b --python scripts/modulos/int_b_mapa_m3_m4/extraer_base_vialidad_int_b.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, check_blender_36

M3_SRC_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M3_macro_zona_deportiva" / "escena_macro_zona_deportiva_m3.blend"
OUT_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "int_b_m3_m4" / "int_b_vialidad_y_contexto_base.blend"
EXPECTED_M3_ITER20_BYTES = 348878152
EXPECTED_COUNT = 595

KEEP_PREFIXES = (
    "M3_Av_",
    "M3_Isla_",
    "M3_Cerca_Blanca_",
    "M3_Ctx_Galpon_",
    "M3_Ctx_PlazaJAA_",
    "M3_Vehiculo_Via_",
)

EXCLUDED_PREFIXES = (
    "M3_Ctx_Hangar_",
    "M3_Ctx_Plataforma_",
    "M3_Ctx_Patio_Maersk_Piso",
    "M3_Ctx_Maersk_Cont_",
    "M3_Terreno_Contexto_Extendido",
    "M3_Terreno_Ortofoto_Calibrada",
    "CAM_M3_",
    "M3_Av_Aeropuerto_Ramal_Oeste_Parqueo",
    "M3_Av_Hombrillo_Ramal_Oeste_Parqueo",
    "M3_Av_WPark_",
    "M3_Av_Interseccion_Oeste_Hub",
)


def main() -> None:
    check_blender_36()
    if not M3_SRC_BLEND.is_file():
        raise FileNotFoundError(f"No existe {M3_SRC_BLEND}")
    src_bytes = M3_SRC_BLEND.stat().st_size
    if src_bytes != EXPECTED_M3_ITER20_BYTES:
        raise RuntimeError(
            f"Tamaño inesperado de {M3_SRC_BLEND}: {src_bytes} B "
            f"(se esperaba m3_iter_20 = {EXPECTED_M3_ITER20_BYTES} B). "
            "No sobrescribas M3 local antes de ejecutar este extractor."
        )

    print(f"[EXTRACT INT_B] Abriendo m3_iter_20 (solo lectura): {M3_SRC_BLEND} ({src_bytes} B)")
    bpy.ops.wm.open_mainfile(filepath=str(M3_SRC_BLEND))
    scene = bpy.context.scene

    src_col = bpy.data.collections.get("M3_Macro_Terreno_y_Vialidad")
    if src_col is None:
        raise RuntimeError("Falta colección M3_Macro_Terreno_y_Vialidad en m3_iter_20.")

    kept_objs = []
    for obj in sorted(src_col.objects, key=lambda o: o.name):
        nm = obj.name
        if any(nm.startswith(p) for p in EXCLUDED_PREFIXES):
            continue
        if any(nm.startswith(p) for p in KEEP_PREFIXES):
            kept_objs.append(obj)

    print(f"[EXTRACT INT_B] Objetos seleccionados: {len(kept_objs)} (esperados {EXPECTED_COUNT})")
    if len(kept_objs) != EXPECTED_COUNT:
        raise RuntimeError(f"Conteo inesperado: {len(kept_objs)} != {EXPECTED_COUNT}")

    kept_set = set(kept_objs)
    non_root_outside = []
    for obj in kept_objs:
        if obj.parent is not None and obj.parent not in kept_set:
            non_root_outside.append(f"{obj.name}->{obj.parent.name}")
    if non_root_outside:
        raise RuntimeError(f"Objetos con padre fuera de selección: {non_root_outside[:10]}")

    # Verificar que no existan padres fuera de M3_Macro_Terreno_y_Vialidad
    non_root_count = sum(1 for o in kept_objs if o.parent is not None)
    print(f"[EXTRACT INT_B] Raíces={len(kept_objs) - non_root_count}, hijos_internos={non_root_count}")

    # Identificar colecciones plantilla referenciadas (recursivamente)
    ref_tpls: set[bpy.types.Collection] = set()

    def _collect_tpls(col: bpy.types.Collection) -> None:
        if col in ref_tpls:
            return
        ref_tpls.add(col)
        for o in col.all_objects:
            if o.instance_type == "COLLECTION" and o.instance_collection is not None:
                _collect_tpls(o.instance_collection)

    for obj in kept_objs:
        if obj.instance_type == "COLLECTION" and obj.instance_collection is not None:
            _collect_tpls(obj.instance_collection)

    ref_tpl_objs: set[bpy.types.Object] = set()
    for tc in ref_tpls:
        ref_tpl_objs.update(tc.all_objects)

    print(f"[EXTRACT INT_B] Plantillas referenciadas ({len(ref_tpls)}): {sorted(c.name for c in ref_tpls)}")

    # Crear colección destino y vincular objetos conservados
    dst_col = bpy.data.collections.new("INTB_Base_Vialidad_y_Contexto")
    scene.collection.children.link(dst_col)
    for obj in kept_objs:
        if obj.name not in dst_col.objects:
            dst_col.objects.link(obj)
        for c in list(obj.users_collection):
            if c != dst_col:
                c.objects.unlink(obj)

    # Desvincular todas las demás colecciones de scene.collection
    for c in list(scene.collection.children):
        if c != dst_col:
            scene.collection.children.unlink(c)

    # Eliminar colecciones no requeridas
    keep_cols = {dst_col} | ref_tpls
    for c in list(bpy.data.collections):
        if c not in keep_cols:
            c.use_fake_user = False
            bpy.data.collections.remove(c, do_unlink=True)

    # Eliminar objetos no requeridos
    keep_all_objs = kept_set | ref_tpl_objs
    removed_objs = 0
    for o in list(bpy.data.objects):
        if o not in keep_all_objs:
            o.use_fake_user = False
            bpy.data.objects.remove(o, do_unlink=True)
            removed_objs += 1

    # Verificar que ninguna plantilla quede ligada a scene.collection
    for tc in ref_tpls:
        if tc.name in scene.collection.children:
            scene.collection.children.unlink(tc)
        tc.use_fake_user = False

    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    try:
        bpy.ops.file.pack_all()
    except RuntimeError as exc:
        print(f"[EXTRACT INT_B AVISO] pack_all: {exc}", file=sys.stderr)

    # Verificación final antes de guardar
    final_objs = list(dst_col.objects)
    tpl_leaks = [c.name for c in scene.collection.children if "Tpl_" in c.name]
    if len(final_objs) != EXPECTED_COUNT or tpl_leaks:
        raise RuntimeError(f"Verificación fallida: objs={len(final_objs)}, tpl_leaks={tpl_leaks}")

    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND.resolve()), compress=True)
    size_mb = OUT_BLEND.stat().st_size / (1024 * 1024)
    print(
        f"[EXTRACT INT_B OK] Guardado: {OUT_BLEND} ({size_mb:.2f} MB) | "
        f"objs={len(final_objs)} | tpls={len(ref_tpls)} | removed_objs={removed_objs} | "
        f"tpl_leaks={tpl_leaks} | imgs={len(bpy.data.images)}"
    )


if __name__ == "__main__":
    main()
