"""
scripts/modulos/m5_simulador_app_piso2/extraer_base_app_m5.py

Extrae en solo lectura desde `escenas/escena_fachada_360.blend` únicamente la
envolvente arquitectónica de Piso 2 / Sala APP / Pasillo P2 / Mirador (sin
modificar la escena maestra ni ningún otro módulo) y genera una base ligera:

    escenas/trabajo/M5_simulador_app_piso2/base_clonada_app_piso2.blend  (< 80 MB, zstd)

Corrección arquitectónica obligatoria:
- En `Planos_IUAC_Piso2.pdf` la Sala APP (Zona 8) NO tiene ventana exterior.
- Este script EXCLUYE explícitamente la ventana inventada de Fachada 360:
  (`Piso2_Ventanal_APP_Oeste_Marco`, `Piso2_Ventanal_APP_Oeste_Vidrio`,
   `Int7_APP_Luz_VentOeste`) y TODOS los muebles/revestimientos antiguos de
  `Int7_APP_*` (excepto `Int7_APP_Piso` e `Int7_APP_Losa_Sup` como referencia),
  documentando la lista exacta en `excluded_objects_m5.json` para INT_A.

Uso:
  /home/antigravity/tools/blender-3.6.23-linux-x64/blender --factory-startup -b \
      --python-exit-code 1 --python scripts/modulos/m5_simulador_app_piso2/extraer_base_app_m5.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, check_blender_36, make_col, pack_and_save

SRC_FACHADA_BLEND = PROJECT_ROOT / "escenas" / "escena_fachada_360.blend"
WORK_DIR = PROJECT_ROOT / "escenas" / "trabajo" / "M5_simulador_app_piso2"
OUT_BLEND = WORK_DIR / "base_clonada_app_piso2.blend"
OUT_EXCLUDED_JSON = WORK_DIR / "excluded_objects_m5.json"

COL_BASE = "M5_Base_Clonada_Piso2_APP"
COL_ARQ = "M5_APP_Reforma_Arquitectonica"
COL_INT = "M5_APP_Simulador_Interior"
COL_CAM = "M5_APP_Iluminacion_y_Camaras"

KEEP_FROM_TORRE = {
    "Torre_Antigua_Nucleo_Int",
    "Torre_Antigua_Nucleo_Corb_N",
    "Torre_Antigua_Este_OjosBuey_Muro",
    "Torre_Antigua_Este_Corb_N",
    "Torre_OjosBuey_Parteluz_T",
    "Torre_OjosBuey_Vidrios",
    "Torre_Este_Relieve_Fondo",
    "Torre_Este_Relieve_Dintel",
    "Torre_Este_Relieve_Repisa",
    "Torre_Este_Relieve_Pilastra_1",
    "Torre_Este_Relieve_Pilastra_2",
    "Torre_Este_Relieve_Pilastra_3",
    "Torre_Este_Relieve_Pilastra_4",
    "Torre_Este_Pilastra_Ductos",
    "Torre_Este_Tuberias_Azules",
    "Torre_Este_Tuberia_Roja",
    "Torre_Este_Entrecalle_6.20",
    "Torre_Este_Entrecalle_8.65",
    "Torre_Este_Entrecalle_10.95",
    "Piso2_Mirador_Losa",
    "Piso2_Mirador_Entrecalle_6.20",
    "Piso2_Mirador_Barandal",
    "Piso2_Puerta_Mirador_D6_MarcoL",
    "Piso2_Puerta_Mirador_D6_MarcoR",
    "Piso2_Puerta_Mirador_D6_MarcoT",
    "Piso2_Base_Bloque",
    "Piso2_Jaula_Seguridad_Roja",
    "Piso2_Puerta_Interior_Plataforma",
}

KEEP_FROM_INT = {
    "Int7_PasilloP2_Piso",
    "Int7_PasilloP2_MuroN",
    "Int7_PasilloP2_MuroE",
    "Int7_PasilloP2_MuroO",
    "Int7_PasilloP2_Rodapie_N",
    "Int7_PasilloP2_Cielo_L",
    "Int7_PasilloP2_Cielo_R",
    "Int7_PasilloP2_Tubo_Oxido",
    "Int7_PasilloP2_Luz",
    "Int7_Puerta_Bano_P2_Hoja",
    "Int7_Puerta_Bano_P2_Manilla",
    "Int7_Puerta_Bano_P2_Manilla_Placa",
    "Int7_Puerta_Bano_P2_Marco_L",
    "Int7_Puerta_Bano_P2_Marco_R",
    "Int7_Puerta_Bano_P2_Marco_T",
    "Int7_APP_Piso",
    "Int7_APP_Losa_Sup",
}

WINDOW_OBJECTS_INEXISTENTES = [
    "Piso2_Ventanal_APP_Oeste_Marco",
    "Piso2_Ventanal_APP_Oeste_Vidrio",
    "Int7_APP_Luz_VentOeste",
]

# Documentados para ocultar también al integrar en INT_A (provenientes de M1)
M1_OBJECTS_TO_HIDE_IN_INTA = [
    "M1_P2_APP_Bastidor_Este_Poste_SO",
    "M1_P2_APP_Bastidor_Este_Poste_SE",
    "M1_P2_APP_Bastidor_Este_Poste_NO",
    "M1_P2_APP_Bastidor_Este_Poste_NE",
    "M1_P2_APP_Bastidor_Este_Estante_1",
    "M1_P2_APP_Bastidor_Este_Estante_2",
    "M1_P2_APP_Bastidor_Este_Estante_3",
    "M1_P2_APP_Bastidor_Este_Tope_Tras",
    "M1_P2_APP_Bastidor_Este_Tope_Frente",
    "M1_P2_APP_Bastidor_Este_Tope_O",
    "M1_P2_APP_Bastidor_Este_Tope_E",
    "M1_P2_APP_Silla_Cajas_Base",
    "M1_P2_APP_Silla_Cajas_Caja_1",
    "M1_P2_APP_Silla_Cajas_Caja_2",
    "M1_P2_APP_Luz_Fill",
]

APP_VOL_MIN = Vector((-5.80, 27.25, 8.06))
APP_VOL_MAX = Vector((-0.18, 33.10, 11.40))


def world_bbox(obj: bpy.types.Object) -> tuple[Vector, Vector]:
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
    return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))


def main() -> None:
    ver = check_blender_36()
    print(f"[extraer_base_app_m5] Blender {ver[0]}.{ver[1]}.{ver[2]}")
    if not SRC_FACHADA_BLEND.is_file():
        raise FileNotFoundError(f"No existe escena fuente: {SRC_FACHADA_BLEND}")

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(SRC_FACHADA_BLEND), use_scripts=False)
    scene = bpy.context.scene

    col_torre = bpy.data.collections.get("02_Ext_Torre_Vidrio_y_TWR")
    col_int_src = bpy.data.collections.get("07b_Int_Recorrido_Aeropuerto")
    if col_torre is None or col_int_src is None:
        raise RuntimeError("Faltan colecciones fuente esperadas en escena_fachada_360.blend")

    torre_names = {o.name for o in col_torre.objects}
    int_names = {o.name for o in col_int_src.objects}

    missing_torre = sorted(KEEP_FROM_TORRE - torre_names)
    missing_int = sorted(KEEP_FROM_INT - int_names)
    if missing_torre or missing_int:
        raise RuntimeError(
            f"Faltan objetos requeridos: torre={missing_torre}, int={missing_int}"
        )

    keep_names = KEEP_FROM_TORRE | KEEP_FROM_INT
    excluded_int7_app = sorted(
        o.name
        for o in col_int_src.objects
        if o.name.startswith("Int7_APP_") and o.name not in KEEP_FROM_INT
    )
    excluded_window_present = sorted(
        nm for nm in WINDOW_OBJECTS_INEXISTENTES if bpy.data.objects.get(nm) is not None
    )

    # Confirmar cero intersecciones con ventana prohibida o muebles antiguos
    assert not (keep_names & set(WINDOW_OBJECTS_INEXISTENTES))
    assert not (keep_names & set(excluded_int7_app))

    # Guardar metadata de exclusión para INT_A / reporte_m5.md
    excluded_report = {
        "source_blend": str(SRC_FACHADA_BLEND.relative_to(PROJECT_ROOT)),
        "app_volume_m": {
            "x": [APP_VOL_MIN.x, APP_VOL_MAX.x],
            "y": [APP_VOL_MIN.y, APP_VOL_MAX.y],
            "z": [APP_VOL_MIN.z, APP_VOL_MAX.z],
        },
        "kept_from_02_Ext_Torre_Vidrio_y_TWR": sorted(KEEP_FROM_TORRE),
        "kept_from_07b_Int_Recorrido_Aeropuerto": sorted(KEEP_FROM_INT),
        "excluded_window_inexistente_in_fachada360": excluded_window_present,
        "excluded_int7_app_legacy_in_fachada360": excluded_int7_app,
        "m1_objects_to_hide_in_int_a": M1_OBJECTS_TO_HIDE_IN_INTA,
    }

    # Crear colecciones limpias M5
    col_base = make_col(COL_BASE)
    make_col(COL_ARQ)
    make_col(COL_INT)
    make_col(COL_CAM)

    kept_objs = [bpy.data.objects[nm] for nm in sorted(keep_names)]
    for obj in kept_objs:
        if obj.name not in col_base.objects:
            col_base.objects.link(obj)

    # Desvincular y eliminar todo lo demás
    for obj in list(bpy.data.objects):
        if obj.name not in keep_names:
            bpy.data.objects.remove(obj, do_unlink=True)

    keep_cols = {COL_BASE, COL_ARQ, COL_INT, COL_CAM}
    for col in list(bpy.data.collections):
        if col.name not in keep_cols:
            bpy.data.collections.remove(col)

    # Garantizar ningún objeto fuera de col_base
    for obj in list(scene.collection.objects):
        scene.collection.objects.unlink(obj)

    # Purgar drivers rotos (warnings heredados de vehículos) y huérfanos
    for _ in range(4):
        bpy.ops.outliner.orphans_purge(
            do_local_ids=True, do_linked_ids=True, do_recursive=True
        )

    # Ajustar escenas/renders base a Cycles CPU nativo 1920x1080
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.render.use_persistent_data = False
    scene.render.image_settings.file_format = "PNG"

    # Auditoría dimensional del volumen base APP
    piso_mn, piso_mx = world_bbox(bpy.data.objects["Int7_APP_Piso"])
    losa_mn, losa_mx = world_bbox(bpy.data.objects["Int7_APP_Losa_Sup"])
    mir_mn, mir_mx = world_bbox(bpy.data.objects["Piso2_Mirador_Losa"])
    d6l_mn, d6l_mx = world_bbox(bpy.data.objects["Piso2_Puerta_Mirador_D6_MarcoL"])
    d6r_mn, d6r_mx = world_bbox(bpy.data.objects["Piso2_Puerta_Mirador_D6_MarcoR"])

    print("\n=== AUDITORÍA BASE CLONADA PISO 2 / SALA APP (M5) ===")
    print(f"  Objetos en {COL_BASE}: {len(col_base.objects)}")
    print(f"  Ventana inexistente excluida: {excluded_window_present}")
    print(f"  Int7_APP_* excluidos (incl. ventana/corcho/casillero): {len(excluded_int7_app)}")
    print(
        f"  Int7_APP_Piso bbox:     X[{piso_mn.x:.2f},{piso_mx.x:.2f}] "
        f"Y[{piso_mn.y:.2f},{piso_mx.y:.2f}] Z[{piso_mn.z:.3f},{piso_mx.z:.3f}]"
    )
    print(
        f"  Int7_APP_Losa_Sup bbox: X[{losa_mn.x:.2f},{losa_mx.x:.2f}] "
        f"Y[{losa_mn.y:.2f},{losa_mx.y:.2f}] Z[{losa_mn.z:.3f},{losa_mx.z:.3f}]"
    )
    print(
        f"  Mirador_Losa bbox:      X[{mir_mn.x:.2f},{mir_mx.x:.2f}] "
        f"Y[{mir_mn.y:.2f},{mir_mx.y:.2f}] Z[{mir_mn.z:.2f},{mir_mx.z:.2f}]"
    )
    print(
        f"  Vano D6 Mirador X:      [{d6l_mx.x:.2f}, {d6r_mn.x:.2f}] "
        f"(ancho={d6r_mn.x - d6l_mx.x:.2f} m)"
    )

    # Purga extra y verificación de imágenes no usadas o WebP
    for img in list(bpy.data.images):
        if img.users == 0 and img.name != "Render Result":
            bpy.data.images.remove(img)
    webp_imgs = [
        img.name
        for img in bpy.data.images
        if img.filepath.lower().endswith(".webp") or img.name.lower().endswith(".webp")
    ]
    print(f"  Imágenes empaquetadas/activas: {len([i for i in bpy.data.images if i.source == 'FILE'])} | WebP: {webp_imgs}")

    out_path = pack_and_save(OUT_BLEND, purge_orphans=True, compress=True)
    size_mb = out_path.stat().st_size / (1024 * 1024)
    excluded_report["base_blend_size_mb"] = round(size_mb, 2)
    excluded_report["base_object_count"] = len(col_base.objects)
    OUT_EXCLUDED_JSON.write_text(
        json.dumps(excluded_report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"[OK] Reporte exclusiones guardado: {OUT_EXCLUDED_JSON}")
    print(f"[OK] Tamaño base_clonada_app_piso2.blend: {size_mb:.2f} MB (límite < 80 MB)")
    if size_mb >= 80.0:
        raise RuntimeError(f"base_clonada_app_piso2.blend excede 80 MB: {size_mb:.2f} MB")
    print("=" * 68)


if __name__ == "__main__":
    main()
