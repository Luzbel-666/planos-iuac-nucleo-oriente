"""
scripts/modulos/m2_torre_control_twr/verificar_empalme_m2.py

Verifica de forma independiente que el entregable `escena_twr_interior_m2.blend`:
1. Cumple Blender 3.6.x LTS, Cycles nativo 1920x1080 (100%) y cámara activa QA_01.
2. Contiene estrictamente las 3 colecciones permitidas, 41 objetos base, 0 Tmp_TWR_*,
   y 0 objetos sueltos en la colección raíz.
3. Tiene 100% de las imágenes externas empaquetadas (incluyendo las 17 texturas m2_*.png).
4. Se importa limpiamente por `append` en una escena vacía (simulando integración M1 en (0,0,0))
   conservando objetos, materiales, texturas empaquetadas y envolvente espacial exacta.

Uso:
  blender -b --python-exit-code 1 --python scripts/modulos/m2_torre_control_twr/verificar_empalme_m2.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import check_blender_36, module_paths

COL_BASE_NAME = "M2_Base_Clonada_Fachada360_Piso3_TWR"
COL_INT_NAME = "M2_TWR_Interior_Realista"
COL_CAM_NAME = "M2_TWR_Iluminacion_y_Camaras"
COL_SIM_FIXED = "M2_Sim_Hardware_Fijo"
COL_SIM_REAL = "M2_Sim_Estado_REAL"
COL_SIM_ACTIVE = "M2_Sim_Estado_SIMULADOR"

EXPECTED_TEXTURES = [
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
    "m2_tablero_electrico_etiqueta.png",
    "m2_extintor_senal.png",
    "m2_techo_meteo_der.png",
    "m2_sim_panoramica_oeste.png",
    "m2_sim_panoramica_norte.png",
    "m2_sim_panoramica_este.png",
    "m2_panel_control_sim.png",
    "m2_cartelera_corcho_sur.png",
]


def collection_bbox(col: bpy.types.Collection) -> tuple[Vector, Vector]:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    for obj in col.all_objects:
        if obj.type != "MESH":
            continue
        ev = obj.evaluated_get(depsgraph)
        for corner in ev.bound_box:
            p = ev.matrix_world @ Vector(corner)
            xs.append(p.x)
            ys.append(p.y)
            zs.append(p.z)
    if not xs:
        raise RuntimeError(f"La colección '{col.name}' no contiene mallas.")
    return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))


def main() -> None:
    ver = check_blender_36()
    paths = module_paths("M2", ensure_dirs=False)
    blend_path = paths["blend_out"]
    if not blend_path.is_file():
        raise FileNotFoundError(f"No existe entregable M2: {blend_path}")

    print(f"=== VERIFICACIÓN DE EMPALME M2 (Blender {ver[0]}.{ver[1]}.{ver[2]}) ===")
    bpy.ops.wm.open_mainfile(filepath=str(blend_path), use_scripts=False)
    scene = bpy.context.scene

    errors: list[str] = []

    def check(label: str, ok: bool, detail: str) -> None:
        print(f"  [{'PASS' if ok else 'FAIL'}] {label}: {detail}")
        if not ok:
            errors.append(f"{label}: {detail}")

    # 1. Render settings nativos 1080p Cycles
    cam_name = scene.camera.name if scene.camera else None
    render_ok = (
        scene.render.engine == "CYCLES"
        and scene.render.resolution_x == 1920
        and scene.render.resolution_y == 1080
        and scene.render.resolution_percentage == 100
        and cam_name == "CAM_M2_QA_01_Puerta_Consola_N"
    )
    check(
        "cycles_native_1080p",
        render_ok,
        f"engine={scene.render.engine}, res={scene.render.resolution_x}x{scene.render.resolution_y}@{scene.render.resolution_percentage}%, cam={cam_name}",
    )

    # 2. Colecciones estrictas (3 raíz + 3 subcolecciones M2_Sim_*), conteos y modo por defecto REAL
    root_cols = sorted(c.name for c in scene.collection.children)
    allowed_root = sorted([COL_BASE_NAME, COL_INT_NAME, COL_CAM_NAME])
    col_base = bpy.data.collections.get(COL_BASE_NAME)
    col_int = bpy.data.collections.get(COL_INT_NAME)
    col_cam = bpy.data.collections.get(COL_CAM_NAME)
    sub_cols = sorted(c.name for c in col_int.children) if col_int else []
    allowed_sub = sorted([COL_SIM_FIXED, COL_SIM_REAL, COL_SIM_ACTIVE])
    all_cols = sorted(c.name for c in bpy.data.collections)
    stray = [o.name for o in scene.collection.objects]
    base_n = len(col_base.objects) if col_base else 0
    int_meshes = [o for o in col_int.all_objects if o.type == "MESH"] if col_int else []
    cam_n = len(col_cam.objects) if col_cam else 0
    tmp_n = sum(1 for o in bpy.data.objects if "Tmp_TWR" in o.name)
    modo_default = scene.get("twr_modo_simulador")
    check(
        "collections_and_counts",
        root_cols == allowed_root
        and sub_cols == allowed_sub
        and all_cols == sorted(allowed_root + allowed_sub)
        and not stray
        and base_n == 41
        and len(int_meshes) >= 35
        and tmp_n == 0
        and modo_default is False,
        f"root={root_cols}, sub={sub_cols}, stray={stray}, base={base_n}, int_meshes={len(int_meshes)}, cam_lights={cam_n}, tmp={tmp_n}, modo_sim={modo_default!r}",
    )

    # 3. Empaquetado 100% de imágenes externas (22/22 m2_*.png)
    file_imgs = [img for img in bpy.data.images if img.source == "FILE"]
    unpacked = [img.name for img in file_imgs if img.packed_file is None]
    missing_tex = [nm for nm in EXPECTED_TEXTURES if bpy.data.images.get(nm) is None]
    check(
        "images_100pct_packed",
        len(file_imgs) >= len(EXPECTED_TEXTURES) and not unpacked and not missing_tex,
        f"file_imgs={len(file_imgs)}, unpacked={unpacked}, missing_m2={missing_tex}",
    )

    expected_int_names = sorted(o.name for o in col_int.all_objects) if col_int else []
    expected_cam_names = sorted(o.name for o in col_cam.objects) if col_cam else []
    expected_m2_mats = sorted(m.name for m in bpy.data.materials if m.name.startswith("M2_"))

    # 4. Simulación limpia de append en M1 (escena vacía en (0,0,0))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with bpy.data.libraries.load(str(blend_path), link=False) as (data_from, data_to):
        target_cols = [c for c in (COL_INT_NAME, COL_CAM_NAME) if c in data_from.collections]
        data_to.collections = target_cols

    for col in data_to.collections:
        bpy.context.scene.collection.children.link(col)

    app_int = bpy.data.collections.get(COL_INT_NAME)
    app_cam = bpy.data.collections.get(COL_CAM_NAME)
    app_sub_cols = sorted(c.name for c in app_int.children) if app_int else []
    app_int_names = sorted(o.name for o in app_int.all_objects) if app_int else []
    app_cam_names = sorted(o.name for o in app_cam.objects) if app_cam else []
    app_m2_mats = sorted(m.name for m in bpy.data.materials if m.name.startswith("M2_"))
    app_unpacked = [img.name for img in bpy.data.images if img.source == "FILE" and img.packed_file is None]
    app_tex_ok = [nm for nm in EXPECTED_TEXTURES if bpy.data.images.get(nm) is not None and bpy.data.images[nm].size[0] > 0]

    check(
        "m1_append_integrity",
        app_sub_cols == allowed_sub
        and app_int_names == expected_int_names
        and app_cam_names == expected_cam_names
        and len(app_m2_mats) == len(expected_m2_mats)
        and not app_unpacked
        and len(app_tex_ok) == len(EXPECTED_TEXTURES),
        f"sub={app_sub_cols}, int={len(app_int_names)}/{len(expected_int_names)}, cam_lights={len(app_cam_names)}/{len(expected_cam_names)}, mats={len(app_m2_mats)}/{len(expected_m2_mats)}, packed_tex={len(app_tex_ok)}/{len(EXPECTED_TEXTURES)}, unpacked={app_unpacked}",
    )

    # 5. Envolvente espacial 1:1 tras append en (0,0,0)
    bmin, bmax = collection_bbox(app_int)
    bbox_ok = (
        bmin.x >= -5.55 and bmax.x <= -0.55
        and bmin.y >= 27.85 and bmax.y <= 32.80
        and bmin.z >= 13.18 and bmax.z <= 15.88
    )
    check(
        "m1_append_world_bbox",
        bbox_ok,
        f"X[{bmin.x:.3f}, {bmax.x:.3f}], Y[{bmin.y:.3f}, {bmax.y:.3f}], Z[{bmin.z:.3f}, {bmax.z:.3f}]",
    )

    print("=" * 72)
    if errors:
        raise RuntimeError(f"Verificación de empalme M2 falló: {errors}")
    print("[verificar_empalme_m2] PASS — Empalme M1, cabina dual y empaquetado 100% verificados.")


if __name__ == "__main__":
    main()
