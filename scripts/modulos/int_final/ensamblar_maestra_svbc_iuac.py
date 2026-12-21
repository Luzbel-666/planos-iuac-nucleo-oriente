"""
scripts/modulos/int_final/ensamblar_maestra_svbc_iuac.py

Pipeline 100% reproducible y no destructivo para construir la escena maestra
completa SVBC + IUAC (M1 2K + M2 TWR + M5 APP dentro de INT_B = M4 + M3)
en Blender 3.6.23 LTS estricto.

Etapas:
  - Etapa A (`--stage a`):
      Abre `escena_edificio_completo_m1.blend` (705.81 MB, solo lectura),
      aplica el ensamblaje M2 -> M1 (7 activos BlenderKit + precision fixes +
      toggle dual REAL/SIMULADOR 360°), integra M5 APP ocultando los 126 objetos
      de `excluded_objects_m5.json` + parche exterior de la ventana sellada en
      X=-6.00, soporta hook opcional `--m6-blend` para sustituir
      `M1_PB_Ala_Este_Integrada` por `M6_PB_RAO_Corregido`, deduplica imágenes
      por (SHA-256, colorspace), pack_all() + zstd y guarda
      `escenas/trabajo/00_integracion_final/escena_edificio_iuac_m1_m2.blend`.
  - Etapa B (`--stage b`):
      Abre `escena_mapa_svbc_m3_m4.blend` (INT_B, solo lectura), inserta INT_A
      en `00_Slot_Edificio_IUAC_M1_M2` bajo `INT_FINAL_Edificio_IUAC_Root` con la
      inversa exacta GPS/z19 de `empalme_maestro.json` (+100.217°, (-47.14, +16.39, +0.105)),
      agrega zócalo de apoyo `INT_FINAL_Zocalo_Fundacion`, realiza limpieza quirúrgica
      (oculta `Terminal_2`, `Ant_1`, postes dentro de huella, excluye horizonte/satélite/
      plataforma/vías externas de `06_Ext_Vialidad_y_Entorno`, elimina `Sun_SVBC_Key`,
      poda `M4_Veg_*` y props que colisionen con INT_A), crea 9 cámaras QA con
      `clip_end >= 2500 m`, deduplica por (SHA-256, colorspace), pack_all() + zstd y
      guarda `escenas/trabajo/00_integracion_final/escena_maestra_svbc_iuac_completa.blend`.
  - Etapa Linked (`--stage linked`):
      Crea `escenas/trabajo/00_integracion_final/escena_maestra_svbc_iuac_linked.blend`
      enlazando relativamente colecciones de INT_B e INT_A con la misma transformación
      y library overrides para ocultar `Terminal_2` y `Ant_1`/torres colisionantes.

Uso:
    blender -b --python-exit-code 1 --python scripts/modulos/int_final/ensamblar_maestra_svbc_iuac.py -- --stage a
    blender -b --python-exit-code 1 --python scripts/modulos/int_final/ensamblar_maestra_svbc_iuac.py -- --stage b
    blender -b --python-exit-code 1 --python scripts/modulos/int_final/ensamblar_maestra_svbc_iuac.py -- --stage linked
    python3 scripts/modulos/int_final/ensamblar_maestra_svbc_iuac.py --stage all
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parents[2]
sys.path.insert(0, str(SCRIPT_DIR.parent))

DEFAULT_M1_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M1_ensamblaje_edificio" / "escena_edificio_completo_m1.blend"
DEFAULT_M2_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M2_torre_control_twr" / "escena_twr_interior_m2.blend"
DEFAULT_M5_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M5_simulador_app_piso2" / "escena_app_simulador_m5.blend"
DEFAULT_M5_EXCL_JSON = PROJECT_ROOT / "escenas" / "trabajo" / "M5_simulador_app_piso2" / "excluded_objects_m5.json"
DEFAULT_INT_A_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_edificio_iuac_m1_m2.blend"
DEFAULT_INT_B_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_mapa_svbc_m3_m4.blend"
DEFAULT_OUT_COMPLETA = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_maestra_svbc_iuac_completa.blend"
DEFAULT_OUT_LINKED = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_maestra_svbc_iuac_linked.blend"
DEFAULT_INTA_MODELS_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "int_a_m1_m2"

# Transformación calibrada exacta Fachada_360/INT_A -> SVBC/INT_B (inversa de empalme_maestro.json + Z_cal)
DEFAULT_LOC_X = -47.14
DEFAULT_LOC_Y = 16.39
DEFAULT_LOC_Z = 0.105
DEFAULT_ROT_Z_DEG = 100.217

# Colecciones M2 / M5 / INT_FINAL
COL_M2_BASE_EXCLUDED = "M2_Base_Clonada_Fachada360_Piso3_TWR"
COL_M2_INT = "M2_TWR_Interior_Realista"
COL_M2_CAM = "M2_TWR_Iluminacion_y_Camaras"
COL_SIM_FIXED = "M2_Sim_Hardware_Fijo"
COL_SIM_REAL = "M2_Sim_Estado_REAL"
COL_SIM_ACTIVE = "M2_Sim_Estado_SIMULADOR"
LEGACY_TWR_FILL_LIGHT = "Fill_Cabina_TWR_Interior"

COL_M5_BASE_EXCLUDED = "M5_Base_Clonada_Piso2_APP"
COL_M5_ARQ = "M5_APP_Reforma_Arquitectonica"
COL_M5_INT = "M5_APP_Simulador_Interior"
COL_M5_CAM = "M5_APP_Iluminacion_y_Camaras"

COL_INTA_CAMS = "INT_A_QA_Camaras"
COL_INTA_360_CAMS = "INT_A_360_Auditoria_Camaras"
COL_SLOT_M1_M2 = "00_Slot_Edificio_IUAC_M1_M2"
COL_FINAL_CAMS = "INT_FINAL_Camaras_QA"
ROOT_EMPTY_NAME = "INT_FINAL_Edificio_IUAC_Root"

INTA_CAMERA_SPECS: list[tuple[str, tuple[float, float, float], tuple[float, float, float], float, bool]] = [
    ("CAM_INT_A_01_Ext_Edificio_M1_TWR_REAL", (18.5, 4.0, 20.0), (-3.0, 25.0, 11.5), 26.0, False),
    ("CAM_INT_A_02_Int_TWR_REAL_Vistas_M1", (-1.55, 29.05, 14.88), (-4.40, 32.80, 14.35), 20.0, False),
    ("CAM_INT_A_03_Int_TWR_Simulador_270", (-3.05, 28.58, 14.82), (-3.05, 32.15, 14.62), 16.5, True),
    ("CAM_INT_A_04_Ext_TWR_Simulador_Blackout", (-11.2, 40.5, 16.8), (-3.05, 29.8, 14.7), 30.0, True),
    ("CAM_INT_A_05_Empalme_Puerta_Pasarela_Esc", (-9.2, 22.8, 15.6), (-2.6, 28.5, 14.1), 24.0, False),
    ("CAM_INT_A_06_Ext_Airside_Norte_TWR_REAL", (5.2, 41.2, 16.8), (-3.05, 30.2, 14.6), 32.0, False),
]

# Prefijos de `06_Ext_Vialidad_y_Entorno` a excluir en Etapa B (planos de horizonte/satélite/apron,
# señalización duplicada de plataforma, vías externas que cruzan M3 y cajas de contexto lejano que duplican M4)
EXT06_EXCLUDE_PREFIXES = (
    "Entorno_Horizonte",
    "Entorno_Satelital",
    "Entorno_Plataforma",
    "Estac_Este_Plataforma",
    "Estac_Este_Brocal",
    "Estac_Este_Cerca",
    "Estac_Este_Muro",
    "Estac_Este_Patio",
    "Estac_Este_Via",
    "Airside_Aeronave",
    "Airside_LeadIn",
    "Airside_Linea",
    "Airside_StopBar",
    "Airside_Taxiway",
    "Asfalto_Av",
    "Asfalto_Avenida",
    "Asfalto_Ramal",
    "Asfalto_Salida",
    "Av_Aeropuerto",
    "Avenida_Isla",
    "Avenida_Linea",
    "Avenida_Palmera",
    "Isla_Triangulo",
    "Contexto_Hangar",
    "Contexto_Subestacion",
    "Contexto_Anexo",
    "Contexto_Casilla",
    "Contexto_Porton",
    "Contexto_Patio",
    "Contexto_Galpon",
    "Contexto_Estac_Oeste_Techo_02",
    "Contexto_GSE",
    "Contexto_Torre",
)

# Torres / postes FSX de INT_B que caen dentro de la huella de INT_A (edificio o estacionamiento)
INTB_TOWERS_TO_HIDE = (
    "Terminal_2",
    "Ant_1",
    "4ltclstr",
    "4ltclstr_01",
    "4ltclstr_03",
    "AM_US_Navy_Flag_01",
)

# Colecciones de INT_A a enlazar en Etapa B (excluye INT_A_360_Auditoria_Camaras por no ser necesaria en mapa)
INTA_COLS_FOR_FINAL = (
    "01_Ext_Ala_Derecha_IUAC",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
    "06_Ext_Vialidad_y_Entorno",
    "06b_Ext_Vehiculos_Estacionamiento",
    "07_Respaldo_Interior_Temporal",
    "07b_Int_Recorrido_Aeropuerto",
    "08_Iluminacion_y_Camaras_360",
    "M1_PB_Ala_Este_Integrada",
    "M6_PB_RAO_Corregido",
    "M1_PA_Planta_Alta_Integrada",
    "M1_Piso2_APP_Integrado",
    "M1_Empalmes_y_Huecos",
    "M2_TWR_Interior_Realista",
    "M2_TWR_Iluminacion_y_Camaras",
    "M5_APP_Reforma_Arquitectonica",
    "M5_APP_Simulador_Interior",
    "M5_APP_Iluminacion_y_Camaras",
    "INT_A_QA_Camaras",
)

# Colecciones limpias de INT_A para el archivo ligero enlazado (evita planos de horizonte y Sol duplicado)
INTA_COLS_FOR_LINKED = (
    "01_Ext_Ala_Derecha_IUAC",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
    "07_Respaldo_Interior_Temporal",
    "07b_Int_Recorrido_Aeropuerto",
    "M1_PB_Ala_Este_Integrada",
    "M6_PB_RAO_Corregido",
    "M1_PA_Planta_Alta_Integrada",
    "M1_Piso2_APP_Integrado",
    "M1_Empalmes_y_Huecos",
    "M2_TWR_Interior_Realista",
    "M5_APP_Reforma_Arquitectonica",
    "M5_APP_Simulador_Interior",
    "M5_APP_Iluminacion_y_Camaras",
)


def parse_args(argv: list[str], inside_blender: bool) -> argparse.Namespace:
    args_list = argv[argv.index("--") + 1 :] if (inside_blender and "--" in argv) else argv[1:]
    p = argparse.ArgumentParser(description="Ensamblaje maestro INT_FINAL (SVBC + IUAC).")
    p.add_argument("--stage", choices=["a", "b", "patch-b", "linked", "all"], default="all")
    p.add_argument("--m1-blend", default=str(DEFAULT_M1_BLEND))
    p.add_argument("--m2-blend", default=str(DEFAULT_M2_BLEND))
    p.add_argument("--m5-blend", default=str(DEFAULT_M5_BLEND))
    p.add_argument("--m5-excluded-json", default=str(DEFAULT_M5_EXCL_JSON))
    p.add_argument("--m6-blend", default="", help="Hook opcional para sustituir M1_PB_Ala_Este_Integrada por M6.")
    p.add_argument("--m6-col", default="M6_PB_RAO_Corregido")
    p.add_argument("--int-a-blend", default=str(DEFAULT_INT_A_BLEND))
    p.add_argument("--int-b-blend", default=str(DEFAULT_INT_B_BLEND))
    p.add_argument("--out-completa", default=str(DEFAULT_OUT_COMPLETA))
    p.add_argument("--out-linked", default=str(DEFAULT_OUT_LINKED))
    p.add_argument("--loc-x", type=float, default=DEFAULT_LOC_X)
    p.add_argument("--loc-y", type=float, default=DEFAULT_LOC_Y)
    p.add_argument("--loc-z", type=float, default=DEFAULT_LOC_Z)
    p.add_argument("--rot-z-deg", type=float, default=DEFAULT_ROT_Z_DEG)
    p.add_argument("--blender-bin", default="")
    return p.parse_args(args_list)


def _resolve_blender_bin(cli_bin: str) -> str:
    if cli_bin.strip():
        return cli_bin.strip()
    local_bin = Path.home() / ".local" / "bin" / "blender"
    if local_bin.is_file():
        return str(local_bin)
    found = shutil.which("blender")
    if found:
        return found
    raise FileNotFoundError("No se encontró el binario de Blender 3.6.23 LTS.")


def _vm_peak_mb() -> float:
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmPeak:"):
                return round(int(line.split()[1]) / 1024.0, 1)
    except Exception:
        pass
    return -1.0


def _load_m5_excluded_names(json_path: Path) -> list[str]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    names = set()
    for key in (
        "excluded_window_inexistente_in_fachada360",
        "excluded_int7_app_legacy_in_fachada360",
        "m1_objects_to_hide_in_int_a",
    ):
        names.update(data.get(key, []))
    return sorted(names)


# ---------------------------------------------------------------------------
# Helpers Blender (importados solo dentro de Blender 3.6.23 LTS)
# ---------------------------------------------------------------------------
def _world_bbox(obj: Any, depsgraph: Any = None) -> tuple[list[float], list[float]]:
    from mathutils import Vector

    target = obj.evaluated_get(depsgraph) if depsgraph is not None else obj
    corners = [target.matrix_world @ Vector(c) for c in target.bound_box]
    return [min(p[i] for p in corners) for i in range(3)], [max(p[i] for p in corners) for i in range(3)]


def _box_overlaps(a_min: list[float], a_max: list[float], b_min: list[float], b_max: list[float]) -> bool:
    return all(a_min[i] <= b_max[i] and a_max[i] >= b_min[i] for i in range(3))


def _iter_all_node_trees() -> list[Any]:
    import bpy

    trees: list[Any] = []
    for mat in bpy.data.materials:
        if mat.use_nodes and mat.node_tree is not None:
            trees.append(mat.node_tree)
    for wld in bpy.data.worlds:
        if wld.use_nodes and wld.node_tree is not None:
            trees.append(wld.node_tree)
    for ng in bpy.data.node_groups:
        trees.append(ng)
    return trees


def _remove_collection_tree(col_name: str) -> None:
    import bpy

    col = bpy.data.collections.get(col_name)
    if col is None:
        return
    for ch in list(col.children_recursive):
        for ob in list(ch.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.collections.remove(ch)
    for ob in list(col.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.collections.remove(col)


def _create_look_at_camera(
    col: Any,
    name: str,
    loc: tuple[float, float, float],
    target: tuple[float, float, float],
    lens: float,
    clip_end: float = 3000.0,
) -> Any:
    import bpy
    from mathutils import Vector

    cam_data = bpy.data.cameras.new(name)
    cam_data.type = "PERSP"
    cam_data.lens = float(lens)
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = float(clip_end)
    cam_obj = bpy.data.objects.new(name, cam_data)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(cam_obj)
    return cam_obj


def _create_ortho_camera(
    col: Any,
    name: str,
    loc: tuple[float, float, float],
    target: tuple[float, float, float],
    ortho_scale: float,
    clip_end: float = 4000.0,
) -> Any:
    import bpy
    from mathutils import Vector

    cam_data = bpy.data.cameras.new(name)
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = float(ortho_scale)
    cam_data.clip_start = 0.1
    cam_data.clip_end = float(clip_end)
    cam_obj = bpy.data.objects.new(name, cam_data)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(cam_obj)
    return cam_obj


def set_modo_simulador(scene: Any, activo: bool) -> None:
    """Alterna la Cabina Dual TWR integrada entre Modo REAL (False) y SIMULADOR 360° (True)."""
    import bpy
    from _common import get_bsdf

    activo = bool(activo)
    scene["twr_modo_simulador"] = activo

    col_fixed = bpy.data.collections.get(COL_SIM_FIXED)
    col_real = bpy.data.collections.get(COL_SIM_REAL)
    col_sim = bpy.data.collections.get(COL_SIM_ACTIVE)
    if col_fixed is not None:
        col_fixed.hide_viewport = False
        col_fixed.hide_render = False
    if col_real is not None:
        col_real.hide_viewport = activo
        col_real.hide_render = activo
    if col_sim is not None:
        col_sim.hide_viewport = not activo
        col_sim.hide_render = not activo

    led_mat = bpy.data.materials.get("LED_Techo_Cabina_TWR")
    if led_mat is not None:
        bsdf = get_bsdf(led_mat)
        if bsdf is not None and bsdf.inputs.get("Emission Strength") is not None:
            bsdf.inputs["Emission Strength"].default_value = 0.15 if activo else 4.2

    for lname, energy in (
        ("M2_Luz_Techo_Norte", 0.5 if activo else 42.0),
        ("M2_Luz_Techo_Sur", 0.4 if activo else 36.0),
        ("M2_Luz_Consola_O", 1.8 if activo else 6.0),
        ("M2_Luz_Consola_E", 1.8 if activo else 6.0),
    ):
        lobj = bpy.data.objects.get(lname)
        if lobj is not None and lobj.type == "LIGHT":
            lobj.data.energy = energy

    legacy_fill = bpy.data.objects.get(LEGACY_TWR_FILL_LIGHT)
    if legacy_fill is not None and legacy_fill.type == "LIGHT":
        legacy_fill.data.energy = 0.0
        legacy_fill.hide_render = True
        legacy_fill.hide_viewport = True


def _bm_add_box(bm: Any, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, mat_idx: int = 0, bevel: float = 0.0, bevel_segs: int = 2) -> None:
    import bmesh
    from mathutils import Matrix

    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    dx, dy, dz = max(1e-4, x1 - x0), max(1e-4, y1 - y0), max(1e-4, z1 - z0)
    m = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((dx, dy, dz, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    faces = list({f for v in ret["verts"] for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
    if bevel > 0.0:
        edges = list({e for f in faces for e in f.edges})
        b_ret = bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=bevel_segs, affect="EDGES", clamp_overlap=True)
        new_faces = set(b_ret.get("faces", [])) | {f for v in b_ret.get("verts", []) for f in v.link_faces}
        for f in new_faces:
            f.material_index = mat_idx


def _bm_assign_box_uvs(bm: Any, tile_m: float = 0.60) -> None:
    uv_layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        f.normal_update()
        n = f.normal
        for loop in f.loops:
            co = loop.vert.co
            if abs(n.z) > 0.7:
                loop[uv_layer].uv = (co.x / tile_m, co.y / tile_m)
            elif abs(n.x) > 0.7:
                loop[uv_layer].uv = (co.y / tile_m, co.z / tile_m)
            else:
                loop[uv_layer].uv = (co.x / tile_m, co.z / tile_m)


def _replace_mesh_from_bm(obj: Any, bm: Any) -> None:
    import bmesh

    assert obj.data.users == 1, f"No se muta malla compartida en {obj.name} (users={obj.data.users})"
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def _clamp_obj_world_bounds(obj: Any, x_min: float | None = None, x_max: float | None = None, y_min: float | None = None, y_max: float | None = None) -> int:
    assert obj.data.users == 1, f"No se muta malla compartida en {obj.name} (users={obj.data.users})"
    mw = obj.matrix_world.copy()
    mw_inv = mw.inverted()
    changed = 0
    for v in obj.data.vertices:
        p = mw @ v.co
        orig = p.copy()
        if x_min is not None and p.x < x_min:
            p.x = x_min
        if x_max is not None and p.x > x_max:
            p.x = x_max
        if y_min is not None and p.y < y_min:
            p.y = y_min
        if y_max is not None and p.y > y_max:
            p.y = y_max
        if p != orig:
            v.co = mw_inv @ p
            changed += 1
    if changed:
        obj.data.update()
    return changed


def _remap_duplicate_led_material() -> int:
    import bpy

    canonical = bpy.data.materials.get("LED_Techo_Cabina_TWR")
    if canonical is None:
        return 0
    dups = [m for m in bpy.data.materials if m.name.startswith("LED_Techo_Cabina_TWR.")]
    if not dups:
        return 0
    dup_set = set(dups)
    for ob in bpy.data.objects:
        if not getattr(ob, "material_slots", None):
            continue
        for sl in ob.material_slots:
            if sl.material in dup_set:
                sl.material = canonical
    for me in bpy.data.meshes:
        for i, mat in enumerate(me.materials):
            if mat in dup_set:
                me.materials[i] = canonical
    for m in dups:
        if m.users == 0:
            bpy.data.materials.remove(m)
    return len(dups)


def _apply_inta_precision_fixes() -> dict[str, Any]:
    """Precision fixes deterministas probados de INT_A sobre los objetos M2 importados."""
    import bmesh
    import bpy

    report: dict[str, Any] = {}
    proj_shifts = {
        "M2_Proyector_EB810E_Norte": (0.0, 0.045, 0.0),
        "M2_EB810E_Optica_Activa_Norte": (0.0, 0.045, 0.0),
        "M2_Proyector_EB810E_Oeste": (-0.008, 0.0, 0.0),
        "M2_EB810E_Optica_Activa_Oeste": (-0.008, 0.0, 0.0),
        "M2_Proyector_EB810E_Este": (0.008, 0.0, 0.0),
        "M2_EB810E_Optica_Activa_Este": (0.008, 0.0, 0.0),
    }
    for nm, (dx, dy, dz) in proj_shifts.items():
        ob = bpy.data.objects[nm]
        ob.location.x += dx
        ob.location.y += dy
        ob.location.z += dz
    report["fix1_projectors_shifted"] = len(proj_shifts)

    grilla = bpy.data.objects["M2_Plafon_Acustico_Grilla"]
    bm_g = bmesh.new()
    for gx in (-3.68, -2.42):
        _bm_add_box(bm_g, gx - 0.012, gx + 0.012, 28.47, 32.17, 15.866, 15.879, mat_idx=0)
    for gx in (-4.34, -3.05, -1.76):
        n_y0 = 31.855 if abs(gx - (-3.05)) < 1e-4 else 31.67
        for y0_s, y1_s in ((28.47, 29.03), (29.57, 31.13), (n_y0, 32.17)):
            _bm_add_box(bm_g, gx - 0.012, gx + 0.012, y0_s, y1_s, 15.866, 15.879, mat_idx=0)
    for gy in (29.02, 29.62, 30.32, 31.02, 31.68):
        _bm_add_box(bm_g, -4.92, -1.18, gy - 0.012, gy + 0.012, 15.866, 15.879, mat_idx=0)
    _bm_assign_box_uvs(bm_g, tile_m=0.60)
    _replace_mesh_from_bm(grilla, bm_g)

    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    ob_spk = bpy.data.objects["M2_Altavoz_VHF_Techo"]
    mn_s, mx_s = _world_bbox(ob_spk, deps)
    ob_spk.location.x += -3.365 - 0.5 * (mn_s[0] + mx_s[0])
    ob_spk.location.y += 30.670 - 0.5 * (mn_s[1] + mx_s[1])

    for nm in ("M2_Puente_Instrumentos_Techo", "M2_Techo_Monitor_Izq", "M2_Techo_Monitor_Der"):
        bpy.data.objects[nm].location.y += 0.008
    report["fix2_ceiling_grid_and_speaker"] = True

    for nm in ("M2_Monitor_Radar_Oeste", "M2_Monitor_ATM_Centro", "M2_Monitor_Meteo_Este"):
        bpy.data.objects[nm].location.z += 0.0045
    report["fix4_monitors_z_lift"] = 0.0045

    esq = bpy.data.objects["M2_Esquineros_Interior_360"]
    bm_e = bmesh.new()
    for x0, x1, y0, y1, z0, z1 in (
        (-5.028, -5.004, 28.431, 28.454, 13.311, 14.169),
        (-1.156, -1.132, 28.432, 28.456, 13.311, 14.169),
        (-1.156, -1.132, 32.194, 32.218, 13.311, 14.169),
        (-4.968, -4.944, 32.194, 32.218, 13.311, 14.169),
        (-5.028, -4.972, 29.192, 29.214, 13.311, 14.169),
    ):
        _bm_add_box(bm_e, x0, x1, y0, y1, z0, z1, mat_idx=0, bevel=0.003)
    _bm_assign_box_uvs(bm_e, tile_m=0.60)
    _replace_mesh_from_bm(esq, bm_e)
    report["fix5_corner_trims_trimmed"] = 5

    bpy.context.view_layer.update()
    sobrep = bpy.data.objects["M2_Sim_Blackout_Sobrepuerta"]
    bm_sp = bmesh.new()
    _bm_add_box(bm_sp, -4.987, -4.981, 28.4125, 29.2165, 15.172, 15.812, mat_idx=0)
    _bm_add_box(bm_sp, -5.134, -4.985, 28.4125, 29.2165, 15.172, 15.188, mat_idx=0)
    _bm_add_box(bm_sp, -5.122, -4.988, 28.4125, 28.4245, 14.203, 15.172, mat_idx=0)
    _bm_add_box(bm_sp, -5.122, -4.988, 29.2045, 29.2165, 14.203, 15.172, mat_idx=0)
    _bm_assign_box_uvs(bm_sp, tile_m=0.50)
    _replace_mesh_from_bm(sobrep, bm_sp)

    report["fix7_screen_clamped_verts"] = {
        "M2_Sim_Pantalla_Oeste": _clamp_obj_world_bounds(bpy.data.objects["M2_Sim_Pantalla_Oeste"], y_max=32.2275),
        "M2_Sim_Pantalla_Este": _clamp_obj_world_bounds(bpy.data.objects["M2_Sim_Pantalla_Este"], y_min=28.4125, y_max=32.2275),
        "M2_Sim_Blackout_Sur": _clamp_obj_world_bounds(bpy.data.objects["M2_Sim_Blackout_Sur"], x_min=-4.9775, x_max=-1.1225),
        "M2_Sim_Blackout_Sobrepuerta_rebuilt_boxes": 4,
    }
    return report


def _collect_tex_nodes_for_socket(sock: Any) -> list[Any]:
    seen_nodes: set[Any] = set()
    found: list[Any] = []
    stack = [lk.from_node for lk in sock.links]
    while stack:
        node = stack.pop()
        if node in seen_nodes:
            continue
        seen_nodes.add(node)
        if node.type == "TEX_IMAGE":
            found.append(node)
        elif node.type == "GROUP" and node.node_tree is not None:
            continue
        else:
            for inp in node.inputs:
                for lk in inp.links:
                    stack.append(lk.from_node)
    return found


def _socket_uses_channel_pack_ao(bsdf: Any, tex_node: Any) -> bool:
    bc = bsdf.inputs.get("Base Color")
    if bc is None or not bc.is_linked:
        return False
    cur_nodes = {lk.from_node for lk in bc.links}
    seen: set[Any] = set()
    while cur_nodes:
        n = cur_nodes.pop()
        if n in seen:
            continue
        seen.add(n)
        if n.type in ("SEPRGB", "SEPARATE_COLOR"):
            if tex_node in _collect_tex_nodes_for_socket(n.inputs[0]):
                return True
        if n == tex_node:
            return False
        for inp in n.inputs:
            for lk in inp.links:
                cur_nodes.add(lk.from_node)
    return False


def _sanitize_asset_materials(mesh: Any, asset_tag: str, max_tex_px: int = 1024) -> None:
    import bpy
    from _common import get_bsdf

    non_color_tokens = (
        "roughness", "_rough", "-rough", "metallic", "metalness", "_metal", "-metal",
        "normal", "_nor", "-nor", "_nrm", "-nrm", "bump", "height", "_orm", "-orm",
        "_arm", "-arm", "_ao", "-ao", "specular", "_spec", "-spec", "alpha",
    )
    for mat in mesh.materials:
        if mat is None:
            continue
        if not mat.name.startswith("M2_"):
            mat.name = f"M2_Asset_IntA_{asset_tag}_{mat.name}"
        if not mat.use_nodes or mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        bsdf = get_bsdf(mat)
        if bsdf is None:
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
            if out is None:
                out = nt.nodes.new("ShaderNodeOutputMaterial")
            nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        srgb_nodes: set[Any] = set()
        nc_nodes: set[Any] = set()
        for sock_name in ("Base Color", "Emission", "Emission Color"):
            sock = bsdf.inputs.get(sock_name)
            if sock is None or not sock.is_linked:
                continue
            for node in _collect_tex_nodes_for_socket(sock):
                if node.image is None:
                    continue
                nm_low = node.image.name.lower()
                if sock_name == "Base Color" and (
                    _socket_uses_channel_pack_ao(bsdf, node)
                    or any(tok in nm_low for tok in ("_arm", "_orm", "metal-", "ao_"))
                ):
                    nc_nodes.add(node)
                elif (
                    any(tok in nm_low for tok in non_color_tokens)
                    and "diff" not in nm_low
                    and "color" not in nm_low
                    and "clr" not in nm_low
                    and "base" not in nm_low
                ):
                    nc_nodes.add(node)
                else:
                    srgb_nodes.add(node)

        for sock_name in ("Roughness", "Metallic", "Normal", "Alpha", "Specular", "Specular Tint"):
            sock = bsdf.inputs.get(sock_name)
            if sock is None or not sock.is_linked:
                continue
            for node in _collect_tex_nodes_for_socket(sock):
                if node.image is None:
                    continue
                if sock_name == "Alpha" and node.outputs["Alpha"].is_linked and not node.outputs["Color"].is_linked:
                    continue
                if sock_name == "Alpha" and any(
                    lk.to_node == bsdf and lk.to_socket.name == "Alpha" for lk in node.outputs["Alpha"].links
                ):
                    continue
                nc_nodes.add(node)

        srgb_imgs = {n.image for n in srgb_nodes if n.image is not None}
        nc_clones: dict[Any, Any] = {}
        for node in sorted(nc_nodes, key=lambda n: n.name):
            if node in srgb_nodes or node.image is None:
                continue
            img = node.image
            if img in srgb_imgs:
                if img not in nc_clones:
                    cp = img.copy()
                    cp.name = f"{img.name}_NC"
                    cp.colorspace_settings.name = "Non-Color"
                    nc_clones[img] = cp
                node.image = nc_clones[img]
            else:
                img.colorspace_settings.name = "Non-Color"

        for node in srgb_nodes:
            if node.image is not None:
                node.image.colorspace_settings.name = "sRGB"

        for node in nt.nodes:
            if node.type != "TEX_IMAGE" or node.image is None:
                continue
            img = node.image
            if img.source == "FILE" and img.packed_file is None:
                fp = bpy.path.abspath(img.filepath)
                if fp and Path(fp).is_file():
                    img.pack()
            if img.size[0] > max_tex_px or img.size[1] > max_tex_px:
                w, h = img.size[0], img.size[1]
                s = max_tex_px / float(max(w, h))
                img.scale(max(1, round(w * s)), max(1, round(h * s)))


def _resolve_model_path(models_dir: Path, subdir: str, fname: str) -> Path:
    p1 = models_dir / subdir / fname
    if p1.is_file():
        return p1
    p2 = models_dir / fname
    if p2.is_file():
        return p2
    raise FileNotFoundError(f"Asset INT_A no encontrado: {p1} ni {p2}")


def _import_real_asset_mesh(
    asset_path: Path,
    mesh_name: str,
    asset_tag: str,
    pre_rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: float | None = None,
    target_height: float | None = None,
    target_width_y: float | None = None,
    target_width_x: float | None = None,
    auto_smooth_deg: float = 48.0,
) -> Any:
    import bmesh
    import bpy
    from mathutils import Euler, Matrix

    prev_objs = set(bpy.data.objects)
    prev_cols = set(bpy.data.collections)
    imported_meshes: list[Any] = []

    if asset_path.suffix.lower() == ".blend":
        with bpy.data.libraries.load(str(asset_path), link=False) as (df, dt):
            dt.objects = list(df.objects)
        for obj in dt.objects:
            if obj is None:
                continue
            bpy.context.scene.collection.objects.link(obj)
            if obj.type == "MESH":
                imported_meshes.append(obj)
    else:
        bpy.ops.import_scene.gltf(filepath=str(asset_path))
        for obj in list(bpy.data.objects):
            if obj not in prev_objs and obj.type == "MESH":
                imported_meshes.append(obj)

    assert imported_meshes, f"Sin mallas importadas de {asset_path}"
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()

    comb_bm = bmesh.new()
    comb_mats: list[Any] = []
    mat_map: dict[str, int] = {}

    for obj in imported_meshes:
        raw_polys = len(obj.data.polygons)
        for mod in list(obj.modifiers):
            if mod.type == "SUBSURF":
                if raw_polys >= 4000:
                    obj.modifiers.remove(mod)
                else:
                    mod.levels = min(mod.levels, 1)
                    mod.render_levels = min(mod.render_levels, 1)
        ev = obj.evaluated_get(depsgraph)
        me = ev.to_mesh()
        if len(me.polygons) == 0:
            ev.to_mesh_clear()
            continue

        slot_remap: dict[int, int] = {}
        for s_idx, slot in enumerate(obj.material_slots):
            m = slot.material
            if m is None:
                slot_remap[s_idx] = 0
                continue
            if m.name not in mat_map:
                mat_map[m.name] = len(comb_mats)
                comb_mats.append(m)
            slot_remap[s_idx] = mat_map[m.name]

        bm_part = bmesh.new()
        bm_part.from_mesh(me)
        bmesh.ops.transform(bm_part, matrix=obj.matrix_world, verts=bm_part.verts)
        for f in bm_part.faces:
            f.material_index = slot_remap.get(f.material_index, 0)
        tmp_me = bpy.data.meshes.new(f"_tmp_inta_{asset_tag}_{obj.name}")
        bm_part.to_mesh(tmp_me)
        bm_part.free()
        if tmp_me.uv_layers and "UVMap" not in tmp_me.uv_layers:
            tmp_me.uv_layers[0].name = "UVMap"
        comb_bm.from_mesh(tmp_me)
        bpy.data.meshes.remove(tmp_me)
        ev.to_mesh_clear()

    for obj in list(bpy.data.objects):
        if obj not in prev_objs:
            bpy.data.objects.remove(obj, do_unlink=True)
    for col in list(bpy.data.collections):
        if col not in prev_cols:
            bpy.data.collections.remove(col, do_unlink=True)

    if any(abs(a) > 1e-4 for a in pre_rot_deg):
        rmat = Euler(tuple(math.radians(a) for a in pre_rot_deg), "XYZ").to_matrix().to_4x4()
        bmesh.ops.transform(comb_bm, matrix=rmat, verts=comb_bm.verts)

    xs = [v.co.x for v in comb_bm.verts]
    ys = [v.co.y for v in comb_bm.verts]
    zs = [v.co.z for v in comb_bm.verts]
    cx, cy, min_z = 0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys)), min(zs)
    dx, dy, dz = max(1e-6, max(xs) - min(xs)), max(1e-6, max(ys) - min(ys)), max(1e-6, max(zs) - min_z)
    bmesh.ops.transform(comb_bm, matrix=Matrix.Translation((-cx, -cy, -min_z)), verts=comb_bm.verts)

    sf = 1.0
    if target_height is not None:
        sf = target_height / dz
    elif target_width_y is not None:
        sf = target_width_y / dy
    elif target_width_x is not None:
        sf = target_width_x / dx
    elif scale is not None:
        sf = scale
    if abs(sf - 1.0) > 1e-6:
        bmesh.ops.transform(comb_bm, matrix=Matrix.Scale(sf, 4), verts=comb_bm.verts)

    mesh = bpy.data.meshes.new(mesh_name)
    comb_bm.to_mesh(mesh)
    comb_bm.free()
    if "UVMap" in mesh.uv_layers:
        mesh.uv_layers["UVMap"].active = True
        mesh.uv_layers["UVMap"].active_render = True
    for m in comb_mats:
        mesh.materials.append(m)
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(auto_smooth_deg)
    mesh.update()
    _sanitize_asset_materials(mesh, asset_tag, max_tex_px=1024)
    return mesh


def _project_planar_uvs_yz(mesh: Any, mat_idx: int) -> None:
    uv_layer = mesh.uv_layers.get("UVMap") or mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
    polys = [p for p in mesh.polygons if p.material_index == mat_idx and abs(p.normal.x) > 0.7]
    assert polys, f"{mesh.name}: slot {mat_idx} sin caras |n.x|>0.7"
    ys = [mesh.vertices[vi].co.y for p in polys for vi in p.vertices]
    zs = [mesh.vertices[vi].co.z for p in polys for vi in p.vertices]
    ymin, ymax = min(ys), max(ys)
    zmin, zmax = min(zs), max(zs)
    dy = max(1e-6, ymax - ymin)
    dz = max(1e-6, zmax - zmin)
    for p in polys:
        facing_pos_x = p.normal.x > 0.0
        for li in p.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            u = (co.y - ymin) / dy if facing_pos_x else 1.0 - (co.y - ymin) / dy
            v = (co.z - zmin) / dz
            uv_layer.data[li].uv = (u, v)
    mesh.update()


def _extract_folding_chair_parts(glb_path: Path) -> tuple[Any, Any, Any]:
    import bmesh
    import bpy
    from mathutils import Matrix

    prev_objs = set(bpy.data.objects)
    prev_cols = set(bpy.data.collections)
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    chair_obj = next(o for o in bpy.data.objects if o not in prev_objs and o.type == "MESH")
    mat_chair = chair_obj.material_slots[0].material
    if not mat_chair.name.startswith("M2_"):
        mat_chair.name = f"M2_Asset_IntA_FoldingChair_{mat_chair.name}"

    bm_all = bmesh.new()
    bm_all.from_mesh(chair_obj.data)
    bmesh.ops.transform(bm_all, matrix=chair_obj.matrix_world, verts=bm_all.verts)
    bm_all.verts.ensure_lookup_table()
    bm_all.faces.ensure_lookup_table()

    for obj in list(bpy.data.objects):
        if obj not in prev_objs:
            bpy.data.objects.remove(obj, do_unlink=True)
    for col in list(bpy.data.collections):
        if col not in prev_cols:
            bpy.data.collections.remove(col, do_unlink=True)

    visited: set[int] = set()
    back_verts: set[Any] = set()
    seat_verts: set[Any] = set()
    for v in bm_all.verts:
        if v.index in visited:
            continue
        stack = [v]
        comp = []
        visited.add(v.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.link_edges:
                nb = e.other_vert(cur)
                if nb.index not in visited:
                    visited.add(nb.index)
                    stack.append(nb)
        xs = [c.co.x for c in comp]
        zs = [c.co.z for c in comp]
        if min(zs) >= 0.62:
            back_verts.update(comp)
        elif min(zs) >= 0.40 and max(zs) <= 0.49 and max(abs(x) for x in xs) <= 0.21:
            seat_verts.update(comp)

    assert back_verts and seat_verts, "No se pudieron separar respaldo y asiento de bk_folding_chair"

    def _subset_bm(keep_verts: set[Any]) -> Any:
        bm_sub = bmesh.new()
        uv_src = bm_all.loops.layers.uv.active
        uv_dst = bm_sub.loops.layers.uv.new("UVMap")
        vmap = {v.index: bm_sub.verts.new(v.co) for v in keep_verts}
        for f in bm_all.faces:
            if all(fv.index in vmap for fv in f.verts):
                try:
                    nf = bm_sub.faces.new([vmap[fv.index] for fv in f.verts])
                    nf.material_index = 0
                    if uv_src is not None:
                        for ls, ld in zip(f.loops, nf.loops):
                            ld[uv_dst].uv = ls[uv_src].uv
                except ValueError:
                    pass
        bmesh.ops.transform(bm_sub, matrix=Matrix.Rotation(math.pi, 4, "Z"), verts=bm_sub.verts)
        return bm_sub

    bm_back = _subset_bm(back_verts)
    bm_seat = _subset_bm(seat_verts)
    bm_all.free()
    return bm_back, bm_seat, mat_chair


def _build_real_eval_chair_mesh(mesh_name: str, bm_back_src: Any, bm_seat_src: Any, mat_chair: Any, deployed: bool) -> Any:
    import bmesh
    import bpy
    from mathutils import Euler, Matrix

    mat_alu_dark = bpy.data.materials["M2_Aluminio_Anodizado_Oscuro"]
    mat_alu_brush = bpy.data.materials["M2_Aluminio_Cepillado"]
    mat_rubber = bpy.data.materials["M2_Goma_Negra_Mate"]

    bm = bmesh.new()
    _bm_add_box(bm, -0.225, 0.225, 0.000, 0.012, 0.160, 0.340, mat_idx=1, bevel=0.004)
    for sx in (-0.19, 0.19):
        _bm_add_box(bm, sx - 0.016, sx + 0.016, 0.010, 0.038, 0.180, 0.870, mat_idx=1, bevel=0.003)
        _bm_add_box(bm, sx - 0.014, sx + 0.014, 0.038, 0.118, 0.415, 0.485, mat_idx=1, bevel=0.003)
        _bm_add_box(bm, sx - 0.018, sx + 0.018, 0.072, 0.104, 0.436, 0.464, mat_idx=2, bevel=0.003)
        for pz in (0.195, 0.305):
            _bm_add_box(bm, sx - 0.010, sx + 0.010, 0.011, 0.020, pz - 0.010, pz + 0.010, mat_idx=2, bevel=0.002)
        if deployed:
            _bm_add_box(bm, sx * 1.18 - 0.018, sx * 1.18 + 0.018, 0.06, 0.31, 0.61, 0.638, mat_idx=3, bevel=0.006)
            _bm_add_box(bm, sx * 1.18 - 0.011, sx * 1.18 + 0.011, 0.07, 0.092, 0.44, 0.612, mat_idx=1, bevel=0.002)
            _bm_add_box(bm, sx - 0.010, sx + 0.010, 0.035, 0.300, 0.410, 0.430, mat_idx=1, bevel=0.002)
        else:
            _bm_add_box(bm, sx * 1.18 - 0.016, sx * 1.18 + 0.016, 0.04, 0.072, 0.44, 0.66, mat_idx=3, bevel=0.005)
    _bm_assign_box_uvs(bm, tile_m=0.50)

    def _append_bm_with_xform(src: Any, xf: Any) -> None:
        cp = src.copy()
        bmesh.ops.transform(cp, matrix=xf, verts=cp.verts)
        for f in cp.faces:
            f.material_index = 0
        tmp = bpy.data.meshes.new("_tmp_chair_part")
        cp.to_mesh(tmp)
        cp.free()
        bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)

    bs = [v.co for v in bm_back_src.verts]
    _append_bm_with_xform(bm_back_src, Matrix.Translation((0.0, 0.025 - min(p.y for p in bs), 0.720 - min(p.z for p in bs))))

    ss = [v.co for v in bm_seat_src.verts]
    pivot_y, pivot_z = (0.068, 0.442) if deployed else (0.148, 0.442)
    xf_seat_base = Matrix.Translation((0.0, pivot_y - min(p.y for p in ss), pivot_z - min(p.z for p in ss)))
    if deployed:
        xf_seat = xf_seat_base
    else:
        rot_up = (
            Matrix.Translation((0.0, pivot_y, pivot_z))
            @ Euler((math.radians(84.0), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
            @ Matrix.Translation((0.0, -pivot_y, -pivot_z))
        )
        xf_seat = rot_up @ xf_seat_base
    _append_bm_with_xform(bm_seat_src, xf_seat)

    ymin_all = min(v.co.y for v in bm.verts)
    if abs(ymin_all) > 1e-5:
        bmesh.ops.transform(bm, matrix=Matrix.Translation((0.0, -ymin_all, 0.0)), verts=bm.verts)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(mesh_name)
    bm.to_mesh(mesh)
    bm.free()
    if "UVMap" in mesh.uv_layers:
        mesh.uv_layers["UVMap"].active = True
        mesh.uv_layers["UVMap"].active_render = True
    for m in (mat_chair, mat_alu_dark, mat_alu_brush, mat_rubber):
        mesh.materials.append(m)
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(42.0)
    mesh.update()
    _sanitize_asset_materials(mesh, "FoldingChair", max_tex_px=1024)
    return mesh


def _place_obj_mesh_bbox(
    obj_name: str,
    mesh: Any,
    *,
    x_min: float | None = None,
    x_max: float | None = None,
    x_center: float | None = None,
    y_min: float | None = None,
    y_max: float | None = None,
    y_center: float | None = None,
    z_min: float | None = None,
    z_max: float | None = None,
    z_center: float | None = None,
) -> tuple[list[float], list[float]]:
    import bpy
    from mathutils import Euler, Vector

    ob = bpy.data.objects[obj_name]
    ob.data = mesh
    ob.scale = Vector((1.0, 1.0, 1.0))
    ob.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
    vs = [v.co for v in mesh.vertices]
    mn = [min(p[i] for p in vs) for i in range(3)]
    mx = [max(p[i] for p in vs) for i in range(3)]

    def _solve(lo: float, hi: float, t_min: float | None, t_max: float | None, t_ctr: float | None) -> float:
        if t_min is not None:
            return t_min - lo
        if t_max is not None:
            return t_max - hi
        if t_ctr is not None:
            return t_ctr - 0.5 * (lo + hi)
        return 0.0

    lx = _solve(mn[0], mx[0], x_min, x_max, x_center)
    ly = _solve(mn[1], mx[1], y_min, y_max, y_center)
    lz = _solve(mn[2], mx[2], z_min, z_max, z_center)
    ob.location = Vector((lx, ly, lz))
    return [round(mn[i] + (lx, ly, lz)[i], 4) for i in range(3)], [round(mx[i] + (lx, ly, lz)[i], 4) for i in range(3)]


def _replace_procedural_props_with_real_assets(models_dir: Path = DEFAULT_INTA_MODELS_DIR) -> dict[str, Any]:
    import bmesh
    import bpy

    summary: dict[str, Any] = {}
    ac_mesh = _import_real_asset_mesh(_resolve_model_path(models_dir, "bk_ac_portable", "bk_ac_portable_b36.glb"), "M2_AC_Portable_BK_Mesh", "ACPortable", pre_rot_deg=(0.0, 0.0, -90.0), scale=1.0)
    summary["M2_Aire_Acondicionado_Consola"] = _place_obj_mesh_bbox("M2_Aire_Acondicionado_Consola", ac_mesh, x_max=-1.154, y_center=30.160, z_min=13.1905)

    elec_mesh = _import_real_asset_mesh(_resolve_model_path(models_dir, "bk_elec_panel", "bk_elec_panel_b36.glb"), "M2_Tablero_Electrico_BK_Mesh", "ElecPanel", pre_rot_deg=(90.0, 0.0, -90.0), target_height=0.780)
    summary["M2_Tablero_Electrico_TWR"] = _place_obj_mesh_bbox("M2_Tablero_Electrico_TWR", elec_mesh, x_max=-1.133, y_center=29.610, z_min=13.320)

    smoke_mesh = _import_real_asset_mesh(_resolve_model_path(models_dir, "bk_smoke_detector", "bk_smoke_detector_b36.glb"), "M2_Detector_Humo_BK_Mesh", "SmokeDet", pre_rot_deg=(180.0, 0.0, 0.0), target_height=0.068)
    summary["M2_Detector_Humo"] = _place_obj_mesh_bbox("M2_Detector_Humo", smoke_mesh, x_center=-2.735, y_center=30.670, z_max=15.878)

    hvac_mesh = _import_real_asset_mesh(_resolve_model_path(models_dir, "bk_hvac_vent", "bk_hvac_vent.blend"), "M2_Difusor_HVAC_BK_Mesh", "HVACVent", pre_rot_deg=(0.0, 0.0, 0.0), target_width_x=0.460)
    _place_obj_mesh_bbox("M2_Difusor_HVAC_1", hvac_mesh, x_center=-3.365, y_center=29.970, z_max=15.878)
    _place_obj_mesh_bbox("M2_Difusor_HVAC_2", hvac_mesh, x_center=-2.735, y_center=29.970, z_max=15.878)
    summary["M2_Difusor_HVAC_1_2"] = {"users": hvac_mesh.users}

    exit_mesh = _import_real_asset_mesh(_resolve_model_path(models_dir, "bk_exit_sign", "bk_exit_sign_b36.glb"), "M2_Letrero_Salida_BK_Mesh", "ExitSign", pre_rot_deg=(180.0, 0.0, 90.0), target_width_y=0.360)
    mat_salida = bpy.data.materials["M2_Letrero_Salida_Emisivo"]
    blade_slot = next((i for i, m in enumerate(exit_mesh.materials) if m is not None and "plane.002" in m.name.lower()), -1)
    assert blade_slot >= 0, f"No se encontró slot Plane.002 en bk_exit_sign: {[m.name for m in exit_mesh.materials]}"
    exit_mesh.materials[blade_slot] = mat_salida
    _project_planar_uvs_yz(exit_mesh, blade_slot)
    summary["M2_Letrero_Salida"] = _place_obj_mesh_bbox("M2_Letrero_Salida", exit_mesh, x_center=-4.890, y_center=28.780, z_max=15.878)

    hik_mesh = _import_real_asset_mesh(_resolve_model_path(models_dir, "bk_wall_panel_hik", "bk_wall_panel_hik_b36.glb"), "M2_Panel_Control_Dual_BK_Mesh", "HikPanel", pre_rot_deg=(90.0, 0.0, 90.0), target_width_y=0.210)
    touch_idx = len(hik_mesh.materials)
    hik_mesh.materials.append(bpy.data.materials["M2_Sim_Panel_Control_Touch"])
    vs_h = [v.co for v in hik_mesh.vertices]
    hx_max = max(p.x for p in vs_h)
    hy_ctr = 0.5 * (min(p.y for p in vs_h) + max(p.y for p in vs_h))
    hz_min, hz_max = min(p.z for p in vs_h), max(p.z for p in vs_h)
    hz_ctr = hz_min + 0.54 * (hz_max - hz_min)
    half_s = 0.056
    bm_h = bmesh.new()
    bm_h.from_mesh(hik_mesh)
    uv_h = bm_h.loops.layers.uv.get("UVMap") or bm_h.loops.layers.uv.new("UVMap")
    v0 = bm_h.verts.new((hx_max + 0.0008, hy_ctr - half_s, hz_ctr - half_s))
    v1 = bm_h.verts.new((hx_max + 0.0008, hy_ctr + half_s, hz_ctr - half_s))
    v2 = bm_h.verts.new((hx_max + 0.0008, hy_ctr + half_s, hz_ctr + half_s))
    v3 = bm_h.verts.new((hx_max + 0.0008, hy_ctr - half_s, hz_ctr + half_s))
    qf = bm_h.faces.new((v0, v1, v2, v3))
    qf.material_index = touch_idx
    for loop, uv_pt in zip(qf.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        loop[uv_h].uv = uv_pt
    bm_h.to_mesh(hik_mesh)
    bm_h.free()
    if "UVMap" in hik_mesh.uv_layers:
        hik_mesh.uv_layers["UVMap"].active = True
        hik_mesh.uv_layers["UVMap"].active_render = True
    hik_mesh.update()
    summary["M2_Sim_Panel_Control_Dual"] = _place_obj_mesh_bbox("M2_Sim_Panel_Control_Dual", hik_mesh, x_min=-4.968, y_center=29.355, z_center=13.790)

    bm_back, bm_seat, mat_chair = _extract_folding_chair_parts(_resolve_model_path(models_dir, "bk_folding_chair", "bk_folding_chair_b36.glb"))
    eval_dep_mesh = _build_real_eval_chair_mesh("M2_Silla_Evaluador_Desp_BK_Mesh", bm_back, bm_seat, mat_chair, deployed=True)
    eval_pleg_mesh = _build_real_eval_chair_mesh("M2_Silla_Evaluador_Pleg_BK_Mesh", bm_back, bm_seat, mat_chair, deployed=False)
    bm_back.free()
    bm_seat.free()
    for idx, ex in enumerate((-3.76, -3.22, -2.68), start=1):
        _place_obj_mesh_bbox(f"M2_Silla_Evaluador_Desp_{idx}", eval_dep_mesh, x_center=ex, y_min=28.4305, z_min=13.351)
        _place_obj_mesh_bbox(f"M2_Silla_Evaluador_Pleg_{idx}", eval_pleg_mesh, x_center=ex, y_min=28.4305, z_min=13.351)
    summary["M2_Silla_Evaluador"] = {"dep_users": eval_dep_mesh.users, "pleg_users": eval_pleg_mesh.users}
    return summary


def _fix_pbr_noncolor_sockets() -> tuple[int, int]:
    """Fuerza Non-Color en texturas conectadas a Roughness/Metallic/Normal (directo o vía NORMAL_MAP/BUMP)."""
    import bpy
    from _common import get_bsdf

    srgb_imgs: set[Any] = set()
    for mat in bpy.data.materials:
        if not mat.use_nodes or mat.node_tree is None:
            continue
        bsdf = get_bsdf(mat)
        if bsdf is None:
            continue
        for sock_nm in ("Base Color", "Emission", "Emission Color"):
            sock = bsdf.inputs.get(sock_nm)
            if sock is None or not sock.is_linked:
                continue
            for node in _collect_tex_nodes_for_socket(sock):
                if node.image is not None:
                    srgb_imgs.add(node.image)

    fixed_in_place = 0
    cloned_nc = 0
    nc_clones: dict[Any, Any] = {}
    touched_in_place: set[Any] = set()

    for mat in bpy.data.materials:
        if not mat.use_nodes or mat.node_tree is None:
            continue
        bsdf = get_bsdf(mat)
        if bsdf is None:
            continue
        for sock_nm in ("Roughness", "Metallic", "Normal"):
            sock = bsdf.inputs.get(sock_nm)
            if sock is None or not sock.is_linked:
                continue
            tex_nodes: list[Any] = []
            for lk in sock.links:
                fn = lk.from_node
                if fn.type == "TEX_IMAGE":
                    tex_nodes.append(fn)
                elif fn.type in ("NORMAL_MAP", "BUMP"):
                    for inp in fn.inputs:
                        for lk2 in inp.links:
                            if lk2.from_node.type == "TEX_IMAGE":
                                tex_nodes.append(lk2.from_node)
            for tnode in tex_nodes:
                img = tnode.image
                if img is None or img.colorspace_settings.name == "Non-Color":
                    continue
                if img in srgb_imgs:
                    if img not in nc_clones:
                        cp = img.copy()
                        cp.name = f"{img.name}_NC"
                        cp.colorspace_settings.name = "Non-Color"
                        nc_clones[img] = cp
                        cloned_nc += 1
                    tnode.image = nc_clones[img]
                else:
                    img.colorspace_settings.name = "Non-Color"
                    if img not in touched_in_place:
                        touched_in_place.add(img)
                        fixed_in_place += 1

    return fixed_in_place, cloned_nc


def deduplicate_images_sha256_colorspace() -> tuple[int, int]:
    import bpy

    try:
        bpy.ops.file.pack_all()
    except RuntimeError as exc:
        print(f"[AVISO] pack_all omitió archivo no crítico: {exc}", file=sys.stderr)

    imgs_sorted = sorted(
        list(bpy.data.images),
        key=lambda im: (1 if len(im.name) > 4 and im.name[-4] == "." and im.name[-3:].isdigit() else 0, im.name),
    )
    canonical_by_key: dict[tuple[str, str], Any] = {}
    remap: dict[Any, Any] = {}
    for img in imgs_sorted:
        if img.source != "FILE" or img.packed_file is None or not img.packed_file.data:
            continue
        digest = hashlib.sha256(img.packed_file.data).hexdigest()
        key = (digest, img.colorspace_settings.name)
        if key in canonical_by_key:
            remap[img] = canonical_by_key[key]
        else:
            canonical_by_key[key] = img
    if not remap:
        return 0, len(canonical_by_key)
    for nt in _iter_all_node_trees():
        for node in nt.nodes:
            if node.type in ("TEX_IMAGE", "TEX_ENVIRONMENT") and node.image in remap:
                node.image = remap[node.image]
    for tex in bpy.data.textures:
        if getattr(tex, "image", None) in remap:
            tex.image = remap[tex.image]
    removed = 0
    for dup, canon in remap.items():
        try:
            dup.user_remap(canon)
        except Exception:
            pass
        dup.use_fake_user = False
        if dup.users == 0:
            bpy.data.images.remove(dup)
            removed += 1
    return removed, len(canonical_by_key)


def _patch_west_app_window_exterior(col_m5_arq: Any) -> bool:
    """Sella por fuera el vano de Piso2_Ventanal_APP_Oeste en X=-6.00 (M5 interior llega hasta X=-5.80)."""
    import bmesh
    import bpy

    if bpy.data.objects.get("M5_Parche_Exterior_Ventana_Oeste") is not None:
        return False
    tn = bpy.data.objects.get("Torre_Antigua_Nucleo_Int")
    vw = bpy.data.objects.get("Piso2_Ventanal_APP_Oeste_Vidrio")
    if tn is None or vw is None:
        return False
    cs = [vw.matrix_world @ v for v in [__import__("mathutils").Vector(c) for c in vw.bound_box]]
    y0, y1 = min(p.y for p in cs), max(p.y for p in cs)
    z0, z1 = min(p.z for p in cs), max(p.z for p in cs)
    hits = 0
    for iy in range(5):
        for iz in range(5):
            yy = y0 + (y1 - y0) * (iy + 0.5) / 5.0
            zz = z0 + (z1 - z0) * (iz + 0.5) / 5.0
            from mathutils import Vector
            ok, *_ = tn.ray_cast(tn.matrix_world.inverted() @ Vector((-7.5, yy, zz)), Vector((1, 0, 0)), distance=2.5)
            if ok:
                hits += 1
    if hits >= 25:
        return False

    mat_ext = bpy.data.materials.get("Pared_Estuco_Azul_Aviacion") or (tn.data.materials[0] if tn.data.materials else None)
    bm = bmesh.new()
    # Sello exterior continuo a ras del muro X=-6.00, sin invadir X>-5.80 (M5)
    _bm_add_box(bm, -6.005, -5.815, 28.860, 32.640, 8.760, 10.190, mat_idx=0)
    _bm_assign_box_uvs(bm, tile_m=2.0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("M5_Parche_Exterior_Ventana_Oeste_Mesh")
    bm.to_mesh(me)
    bm.free()
    if mat_ext is not None:
        me.materials.append(mat_ext)
    ob = bpy.data.objects.new("M5_Parche_Exterior_Ventana_Oeste", me)
    col_m5_arq.objects.link(ob)
    print(f"[INT_FINAL Etapa A] Parche exterior M5 ventana Oeste creado (hits previos={hits}/25, mat={mat_ext.name if mat_ext else None}).")
    return True


def _apply_m6_hook_if_requested(m6_blend_str: str, m6_col_name: str, scene: Any) -> bool:
    import bpy

    if not m6_blend_str.strip():
        return False
    m6_path = Path(m6_blend_str).resolve()
    if not m6_path.is_file():
        raise FileNotFoundError(f"--m6-blend no encontrado: {m6_path}")
    print(f"[INT_FINAL Etapa A][M6 HOOK] Sustituyendo M1_PB_Ala_Este_Integrada por {m6_col_name} desde {m6_path}", flush=True)
    _remove_collection_tree("M1_PB_Ala_Este_Integrada")
    with bpy.data.libraries.load(str(m6_path), link=False) as (df, dt):
        assert m6_col_name in df.collections, f"Colección '{m6_col_name}' no existe en {m6_path}"
        dt.collections = [m6_col_name]
    col = dt.collections[0] if dt.collections else None
    assert col is not None and len(col.all_objects) > 0, f"Colección M6 '{m6_col_name}' vacía o no cargada desde {m6_path}"
    assert "M6_Base_Contexto_Fachada_PB" not in bpy.data.collections, "Se coló M6_Base_Contexto_Fachada_PB!"
    if col.name not in scene.collection.children:
        scene.collection.children.link(col)
    print(f"[INT_FINAL Etapa A][M6 HOOK] '{col.name}' anexada OK ({len(col.all_objects)} objetos; M6_Base_Contexto_Fachada_PB ausente).", flush=True)
    return True


# ---------------------------------------------------------------------------
# ETAPA A — INT_A = M1 (2K) + M2 (TWR) + M5 (APP)
# ---------------------------------------------------------------------------
def stage_a_build_int_a(args: argparse.Namespace) -> None:
    import bpy
    from _common import check_blender_36, make_col, pack_and_save

    ver = check_blender_36()
    m1_blend = Path(args.m1_blend).resolve()
    m2_blend = Path(args.m2_blend).resolve()
    m5_blend = Path(args.m5_blend).resolve()
    m5_excl_path = Path(args.m5_excluded_json).resolve()
    out_blend = Path(args.int_a_blend).resolve()

    for p in (m1_blend, m2_blend, m5_blend, m5_excl_path):
        assert p.is_file(), f"Entrada faltante Etapa A: {p}"
    assert out_blend not in (m1_blend, m2_blend, m5_blend), "ERROR: out_blend no puede sobrescribir entradas!"

    print(f"[INT_FINAL Etapa A] Blender {ver[0]}.{ver[1]}.{ver[2]} | M1={m1_blend.name} | M2={m2_blend.name} | M5={m5_blend.name}")
    bpy.ops.wm.open_mainfile(filepath=str(m1_blend), use_scripts=False)
    scene = bpy.context.scene
    deps = bpy.context.evaluated_depsgraph_get()

    # Pre-flight M1
    tmp_twr = sorted(o.name for o in bpy.data.objects if o.name.startswith("Tmp_TWR_"))
    assert len(tmp_twr) == 0, f"M1 contiene Tmp_TWR_*: {tmp_twr}"
    twr_base = sorted(o.name for o in bpy.data.objects if o.name.startswith(("TWR_", "Piso3_")))
    assert len(twr_base) == 41, f"Se esperaban 41 TWR_*/Piso3_*, hallados {len(twr_base)}"
    inner_min, inner_max = [-5.03, 28.37, 13.18], [-1.07, 32.28, 15.88]
    intrusions = [o.name for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith(("TWR_", "Piso3_")) and _box_overlaps(*_world_bbox(o, deps), inner_min, inner_max)]
    assert len(intrusions) == 0, f"Intrusiones M1 en cabina TWR: {intrusions}"

    # Idempotencia
    for cn in (COL_M2_INT, COL_M2_CAM, COL_M5_ARQ, COL_M5_INT, COL_M5_CAM, COL_INTA_CAMS):
        _remove_collection_tree(cn)

    # Desactivar bombilla heredada TWR (240 W)
    legacy_fill = bpy.data.objects.get(LEGACY_TWR_FILL_LIGHT)
    if legacy_fill is not None and legacy_fill.type == "LIGHT":
        legacy_fill.data.energy = 0.0
        legacy_fill.hide_render = True
        legacy_fill.hide_viewport = True

    # Append M2
    with bpy.data.libraries.load(str(m2_blend), link=False) as (df, dt):
        missing = [c for c in (COL_M2_INT, COL_M2_CAM) if c not in df.collections]
        assert not missing, f"Faltan colecciones en M2: {missing}"
        dt.collections = [COL_M2_INT, COL_M2_CAM]
    for cn in (COL_M2_INT, COL_M2_CAM):
        col = bpy.data.collections[cn]
        if col.name not in scene.collection.children:
            scene.collection.children.link(col)
    assert COL_M2_BASE_EXCLUDED not in bpy.data.collections, f"Se coló {COL_M2_BASE_EXCLUDED}!"

    _remap_duplicate_led_material()
    fix_rep = _apply_inta_precision_fixes()
    bk_rep = _replace_procedural_props_with_real_assets(DEFAULT_INTA_MODELS_DIR)
    print(f"[INT_FINAL Etapa A] M2 integrado OK | fixes={fix_rep['fix1_projectors_shifted']} | BK={list(bk_rep.keys())}")

    # Ocultar los 126 objetos de excluded_objects_m5.json
    excl_names = _load_m5_excluded_names(m5_excl_path)
    hidden_cnt = 0
    zeroed_lights = []
    for nm in excl_names:
        ob = bpy.data.objects.get(nm)
        if ob is None:
            continue
        ob.hide_viewport = True
        ob.hide_render = True
        hidden_cnt += 1
        if ob.type == "LIGHT":
            ob.data.energy = 0.0
            zeroed_lights.append(nm)
    print(f"[INT_FINAL Etapa A] M5 excluidos ocultos: {hidden_cnt}/{len(excl_names)} | luces a 0W: {zeroed_lights}")

    # Append M5 (sin M5_Base_Clonada_Piso2_APP)
    with bpy.data.libraries.load(str(m5_blend), link=False) as (df, dt):
        missing_m5 = [c for c in (COL_M5_ARQ, COL_M5_INT, COL_M5_CAM) if c not in df.collections]
        assert not missing_m5, f"Faltan colecciones en M5: {missing_m5}"
        dt.collections = [COL_M5_ARQ, COL_M5_INT, COL_M5_CAM]
    for cn in (COL_M5_ARQ, COL_M5_INT, COL_M5_CAM):
        col = bpy.data.collections[cn]
        if col.name not in scene.collection.children:
            scene.collection.children.link(col)
    assert COL_M5_BASE_EXCLUDED not in bpy.data.collections, f"Se coló {COL_M5_BASE_EXCLUDED}!"

    _patch_west_app_window_exterior(bpy.data.collections[COL_M5_ARQ])

    # Hook opcional M6
    _apply_m6_hook_if_requested(args.m6_blend, args.m6_col, scene)

    # Cámaras QA INT_A y clip_end >= 2500 m
    col_inta_cams = make_col(COL_INTA_CAMS)
    for cname, loc, target, lens, _modo in INTA_CAMERA_SPECS:
        _create_look_at_camera(col_inta_cams, cname, loc, target, lens, clip_end=2500.0)
    for ob in bpy.data.objects:
        if ob.type == "CAMERA" and ob.data.clip_end < 2500.0:
            ob.data.clip_end = 2500.0

    # Saneamiento Non-Color + Dedup SHA-256 + colorspace
    nc_fixed, nc_cloned = _fix_pbr_noncolor_sockets()
    rm_imgs, uniq_imgs = deduplicate_images_sha256_colorspace()
    print(f"[INT_FINAL Etapa A] PBR Non-Color: fixed={nc_fixed}, cloned={nc_cloned} | dedup={rm_imgs}, uniq={uniq_imgs}")
    set_modo_simulador(scene, False)

    scene.render.engine = "CYCLES"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.render.use_persistent_data = False
    scene.camera = bpy.data.objects[INTA_CAMERA_SPECS[0][0]]

    pack_and_save(out_blend, purge_orphans=True, compress=True)
    print(
        f"[INT_FINAL Etapa A] COMPLETADO | {out_blend.stat().st_size / (1024*1024):.2f} MB | "
        f"dedup={rm_imgs} uniq={uniq_imgs} | VmPeak={_vm_peak_mb():.1f} MB | "
        f"objs={len(bpy.data.objects)}, mats={len(bpy.data.materials)}, imgs={len(bpy.data.images)}"
    )


# ---------------------------------------------------------------------------
# ETAPA B — INT_FINAL Completa = INT_A dentro de INT_B
# ---------------------------------------------------------------------------
def _build_foundation_skirt(slot_col: Any, root_empty: Any) -> Any:
    """Agrega faldón/zócalo de concreto bajo el perímetro exterior (Z_loc=[-0.250, -0.002]) para cero huecos en Airside."""
    import bmesh
    import bpy

    existing = bpy.data.objects.get("INT_FINAL_Zocalo_Fundacion")
    if existing is not None:
        bpy.data.objects.remove(existing, do_unlink=True)
    mat = bpy.data.materials.get("Concreto_Pared_Base") or bpy.data.materials.new("INT_FINAL_Zocalo_Concreto")
    if mat.name == "INT_FINAL_Zocalo_Concreto":
        mat.use_nodes = True
        from _common import get_bsdf
        bsdf = get_bsdf(mat)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.34, 0.34, 0.33, 1.0)
            bsdf.inputs["Roughness"].default_value = 0.88
    bm = bmesh.new()
    # Inset 0.04 m respecto a fachadas para evitar z-fighting lateral y techo en -0.002 bajo pisos PB
    footprints = [
        (0.04, 29.19, 0.04, 45.55),     # Ala Derecha IUAC
        (-38.45, 0.04, 0.40, 45.55),    # Cuerpo Central BAER / Airside
        (-6.12, -0.02, -4.82, 0.40),    # Base Torre Cilíndrica
        (-54.98, -38.45, 0.40, 25.30),  # Ala Izquierda Guardia
    ]
    for x0, x1, y0, y1 in footprints:
        _bm_add_box(bm, x0, x1, y0, y1, -0.250, -0.002, mat_idx=0)
    _bm_assign_box_uvs(bm, tile_m=2.0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("INT_FINAL_Zocalo_Fundacion_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new("INT_FINAL_Zocalo_Fundacion", me)
    slot_col.objects.link(ob)
    ob.parent = root_empty
    from mathutils import Matrix
    ob.matrix_parent_inverse = Matrix.Identity(4)
    return ob


def _rebuild_airside_iuac_apron_satellite_faithful() -> dict[str, Any]:
    """Reconstruye plataforma, fillets y demarcación Airside IUAC fieles a la ortofoto satelital z19."""
    import bmesh
    import bpy
    from _common import get_bsdf, make_col
    from mathutils import Vector

    ox, oy = -174.187, -25.000
    unx, uny = -0.21709, 0.97615   # Norte a lo largo del rodaje paralelo (hdg = -12.538°)
    uex, uey = 0.97615, 0.21709    # Este perpendicular hacia fachada Airside IUAC

    def w2uv(wx: float, wy: float) -> tuple[float, float]:
        dx, dy = wx - ox, wy - oy
        return dx * uex + dy * uey, dx * unx + dy * uny

    def uv2w(u: float, v: float) -> tuple[float, float]:
        return ox + u * uex + v * unx, oy + u * uey + v * uny

    def arc_pts(cu: float, cv: float, r: float, a0_deg: float, a1_deg: float, steps: int = 16) -> list[tuple[float, float]]:
        return [
            (
                cu + r * math.cos(math.radians(a0_deg + (a1_deg - a0_deg) * i / steps)),
                cv + r * math.sin(math.radians(a0_deg + (a1_deg - a0_deg) * i / steps)),
            )
            for i in range(steps + 1)
        ]

    def _ensure_face_up(f: Any) -> None:
        f.normal_update()
        if f.normal.z < 0.0:
            f.normal_flip()

    def _add_ribbon_uv(bm: Any, uv_layer: Any, pts_uv: list[tuple[float, float]], width: float, z: float, mat_idx: int) -> None:
        if len(pts_uv) < 2:
            return
        pts_w = [uv2w(u, v) for u, v in pts_uv]
        # Filtrar puntos duplicados consecutivos
        clean_pts = [pts_w[0]]
        for pt in pts_w[1:]:
            if math.hypot(pt[0] - clean_pts[-1][0], pt[1] - clean_pts[-1][1]) > 1e-4:
                clean_pts.append(pt)
        if len(clean_pts) < 2:
            return
        half_w = 0.5 * width
        left_v = []
        right_v = []
        s_acc = [0.0]
        for i in range(1, len(clean_pts)):
            s_acc.append(s_acc[-1] + math.hypot(clean_pts[i][0] - clean_pts[i - 1][0], clean_pts[i][1] - clean_pts[i - 1][1]))
        n_pts = len(clean_pts)
        for i in range(n_pts):
            p = clean_pts[i]
            if i == 0:
                tx, ty = clean_pts[1][0] - p[0], clean_pts[1][1] - p[1]
                ln = max(1e-6, math.hypot(tx, ty))
                nx, ny = -ty / ln, tx / ln
                ox_m, oy_m = nx * half_w, ny * half_w
            elif i == n_pts - 1:
                tx, ty = p[0] - clean_pts[-2][0], p[1] - clean_pts[-2][1]
                ln = max(1e-6, math.hypot(tx, ty))
                nx, ny = -ty / ln, tx / ln
                ox_m, oy_m = nx * half_w, ny * half_w
            else:
                t1x, t1y = p[0] - clean_pts[i - 1][0], p[1] - clean_pts[i - 1][1]
                l1 = max(1e-6, math.hypot(t1x, t1y))
                t1x, t1y = t1x / l1, t1y / l1
                t2x, t2y = clean_pts[i + 1][0] - p[0], clean_pts[i + 1][1] - p[1]
                l2 = max(1e-6, math.hypot(t2x, t2y))
                t2x, t2y = t2x / l2, t2y / l2
                n1x, n1y = -t1y, t1x
                n2x, n2y = -t2y, t2x
                mx, my = n1x + n2x, n1y + n2y
                ml = math.hypot(mx, my)
                if ml < 1e-4:
                    ox_m, oy_m = n2x * half_w, n2y * half_w
                else:
                    mx, my = mx / ml, my / ml
                    dot = max(0.5, mx * n2x + my * n2y)
                    scale = min(2.0 * half_w, half_w / dot)
                    ox_m, oy_m = mx * scale, my * scale
            left_v.append(bm.verts.new((p[0] + ox_m, p[1] + oy_m, z)))
            right_v.append(bm.verts.new((p[0] - ox_m, p[1] - oy_m, z)))
        for i in range(n_pts - 1):
            try:
                f = bm.faces.new((right_v[i], left_v[i], left_v[i + 1], right_v[i + 1]))
                f.material_index = mat_idx
                _ensure_face_up(f)
                s0, s1 = s_acc[i] / 4.0, s_acc[i + 1] / 4.0
                for loop, uv in zip(f.loops, ((0.0, s0), (1.0, s0), (1.0, s1), (0.0, s1))):
                    loop[uv_layer].uv = uv
            except ValueError:
                pass

    # 1. Eliminar quirúrgicamente los 5 dedos falsos FSX en SVBC_Calles_de_Rodaje y SVBC_Lineas_Rodaje
    def _prune_fsx_fingers(obj_name: str, u_max_thr: float, u_ctr_thr: float) -> int:
        ob = bpy.data.objects.get(obj_name)
        if ob is None or ob.type != "MESH":
            return 0
        if ob.data.users > 1:
            ob.data = ob.data.copy()
        mw = ob.matrix_world
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        to_del = []
        for f in bm.faces:
            uvs = [w2uv((mw @ v.co).x, (mw @ v.co).y) for v in f.verts]
            u0, u1 = min(u for u, _ in uvs), max(u for u, _ in uvs)
            v0, v1 = min(v for _, v in uvs), max(v for _, v in uvs)
            uc, vc = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
            if u1 > u_max_thr and uc > u_ctr_thr and -85.0 <= vc <= 85.0:
                to_del.append(f)
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
            bm.to_mesh(ob.data)
            ob.data.update()
        bm.free()
        return len(to_del)

    rm_rodaje = _prune_fsx_fingers("SVBC_Calles_de_Rodaje", 16.0, 6.0)
    rm_lineas = _prune_fsx_fingers("SVBC_Lineas_Rodaje", 8.0, 3.0)

    pistas_col = bpy.data.collections.get("M4_SVBC_Pistas_PBR") or make_col("M4_SVBC_Pistas_PBR")

    # 2. Plataforma central más oscura / envejecida (fiel a satélite z19)
    old_apron = bpy.data.objects.get("INT_FINAL_Apron_Central_IUAC")
    if old_apron is not None:
        bpy.data.objects.remove(old_apron, do_unlink=True)
    mat_apron_w = bpy.data.materials.get("Mat_INT_FINAL_Apron_Central_Weathered")
    if mat_apron_w is None:
        base_apron = bpy.data.materials.get("Mat_Plataforma_Concreto_SVBC")
        assert base_apron is not None, "Falta Mat_Plataforma_Concreto_SVBC en INT_B"
        mat_apron_w = base_apron.copy()
        mat_apron_w.name = "Mat_INT_FINAL_Apron_Central_Weathered"
        mat_apron_w.use_nodes = True
        nt = mat_apron_w.node_tree
        bsdf = get_bsdf(mat_apron_w)
        if bsdf is not None:
            bc = bsdf.inputs.get("Base Color")
            if bc is not None:
                hsv = nt.nodes.new("ShaderNodeHueSaturation")
                hsv.inputs["Hue"].default_value = 0.5
                hsv.inputs["Saturation"].default_value = 0.82
                hsv.inputs["Value"].default_value = 0.52
                hsv.inputs["Fac"].default_value = 1.0
                if bc.is_linked:
                    src_sock = bc.links[0].from_socket
                    nt.links.new(src_sock, hsv.inputs["Color"])
                else:
                    hsv.inputs["Color"].default_value = tuple(bc.default_value)
                nt.links.new(hsv.outputs["Color"], bc)
            rg = bsdf.inputs.get("Roughness")
            if rg is not None and not rg.is_linked:
                rg.default_value = min(1.0, rg.default_value + 0.04)

    bm_ap = bmesh.new()
    uv_ap = bm_ap.loops.layers.uv.new("UVMap")
    ap_uvs = [(11.5, -90.5), (85.5, -90.5), (85.5, 85.5), (11.5, 85.5)]
    ap_vs = [bm_ap.verts.new((*uv2w(u, v), -0.0425)) for u, v in ap_uvs]
    f_ap = bm_ap.faces.new(ap_vs)
    f_ap.material_index = 0
    _ensure_face_up(f_ap)
    for loop, (u, v) in zip(f_ap.loops, ap_uvs):
        loop[uv_ap].uv = (u / 16.0, v / 16.0)
    me_ap = bpy.data.meshes.new("INT_FINAL_Apron_Central_IUAC_Mesh")
    bm_ap.to_mesh(me_ap)
    bm_ap.free()
    me_ap.materials.append(mat_apron_w)
    me_ap.update()
    ob_ap = bpy.data.objects.new("INT_FINAL_Apron_Central_IUAC", me_ap)
    ob_ap.visible_shadow = False
    pistas_col.objects.link(ob_ap)

    # 3. Fillets curvos NW y SW en la intersección del rodaje transversal (abanicos convexos de triángulos)
    old_fil = bpy.data.objects.get("INT_FINAL_Fillets_Rodaje_Oeste")
    if old_fil is not None:
        bpy.data.objects.remove(old_fil, do_unlink=True)
    mat_twy = bpy.data.materials.get("Mat_Rodaje_Asfalto_SVBC")
    assert mat_twy is not None, "Falta Mat_Rodaje_Asfalto_SVBC en INT_B"

    bm_fl = bmesh.new()
    uv_fl = bm_fl.loops.layers.uv.new("UVMap")

    def _add_convex_fan(corner_uv: tuple[float, float], rim_uv: list[tuple[float, float]], z: float) -> None:
        vc = bm_fl.verts.new((*uv2w(*corner_uv), z))
        vrim = [bm_fl.verts.new((*uv2w(u, v), z)) for u, v in rim_uv]
        for i in range(len(vrim) - 1):
            try:
                f = bm_fl.faces.new((vc, vrim[i], vrim[i + 1]))
                f.material_index = 0
                _ensure_face_up(f)
                for loop in f.loops:
                    co = loop.vert.co
                    loop[uv_fl].uv = (co.x / 16.0, co.y / 16.0)
            except ValueError:
                pass

    rim_nw = [(-37.5, 8.5)] + arc_pts(-37.5, 37.5, 27.0, 270.0, 360.0, 20) + [(-8.5, 37.5)]
    _add_convex_fan((-8.5, 8.5), rim_nw, -0.0325)
    rim_sw = [(-8.5, -39.0)] + arc_pts(-38.0, -39.0, 27.5, 0.0, 90.0, 20) + [(-38.0, -9.5)]
    _add_convex_fan((-8.5, -9.5), rim_sw, -0.0325)

    me_fl = bpy.data.meshes.new("INT_FINAL_Fillets_Rodaje_Oeste_Mesh")
    bm_fl.to_mesh(me_fl)
    bm_fl.free()
    me_fl.materials.append(mat_twy)
    me_fl.update()
    ob_fl = bpy.data.objects.new("INT_FINAL_Fillets_Rodaje_Oeste", me_fl)
    ob_fl.visible_shadow = False
    pistas_col.objects.link(ob_fl)

    # 4. Reconstruir M4_Plataforma_Demarcacion_IUAC fiel a las curvas reales de satélite z19
    old_dem = bpy.data.objects.get("M4_Plataforma_Demarcacion_IUAC")
    if old_dem is not None:
        bpy.data.objects.remove(old_dem, do_unlink=True)
    mat_y = bpy.data.materials.get("Mat_Linea_Amarilla_Rodaje")
    mat_w = bpy.data.materials.get("Mat_Demarcacion_Blanca_Pista")
    assert mat_y is not None and mat_w is not None, "Faltan Mat_Linea_Amarilla_Rodaje o Mat_Demarcacion_Blanca_Pista"

    bm_dm = bmesh.new()
    uv_dm = bm_dm.loops.layers.uv.new("UVMap")
    z_y = -0.0145
    z_w = -0.0140

    # Arcos guía curvos en la T del rodaje transversal
    _add_ribbon_uv(bm_dm, uv_dm, arc_pts(-29.0, 29.0, 29.0, 270.0, 360.0, 20), 0.32, z_y, 0)
    _add_ribbon_uv(bm_dm, uv_dm, arc_pts(-29.0, -29.0, 29.0, 0.0, 90.0, 20), 0.32, z_y, 0)

    # 4 posiciones reales curvas de doble carril (drive-through)
    u_out, u_in = 47.0, 67.0
    r_twy, r_bay = 16.0, 13.0
    v1, v2, v3, v4, v5 = 74.5, 39.0, 2.5, -66.5, -90.5
    for vc in (v1, v2, v3, v4):
        _add_ribbon_uv(bm_dm, uv_dm, arc_pts(r_twy, vc + r_twy, r_twy, 180.0, 270.0, 14) + [(u_in - r_bay, vc)], 0.28, z_y, 0)
        _add_ribbon_uv(bm_dm, uv_dm, arc_pts(r_twy, vc - r_twy, r_twy, 180.0, 90.0, 14), 0.28, z_y, 0)
    for vt, vb in ((v1, v2), (v2, v3), (v3, v4)):
        for ul in (u_out, u_in):
            bay_pts = (
                arc_pts(ul - r_bay, vt - r_bay, r_bay, 90.0, 0.0, 12)
                + [(ul, vb + r_bay)]
                + arc_pts(ul - r_bay, vb + r_bay, r_bay, 0.0, -90.0, 12)
            )
            _add_ribbon_uv(bm_dm, uv_dm, bay_pts, 0.28, z_y, 0)
    for ul in (u_out, u_in):
        _add_ribbon_uv(bm_dm, uv_dm, arc_pts(ul - r_bay, v4 - r_bay, r_bay, 90.0, 0.0, 12) + [(ul, v5)], 0.28, z_y, 0)

    # Líneas blancas de vía de servicio Airside + línea segmentada de margen de plataforma
    _add_ribbon_uv(bm_dm, uv_dm, [(75.8, -135.0), (75.8, 85.5)], 0.30, z_w, 1)
    _add_ribbon_uv(bm_dm, uv_dm, [(84.5, -135.0), (84.5, 85.5)], 0.22, z_w, 1)
    vd = -88.0
    while vd < 84.0:
        _add_ribbon_uv(bm_dm, uv_dm, [(12.8, vd), (12.8, min(84.0, vd + 3.0))], 0.24, z_w, 1)
        vd += 6.0

    me_dm = bpy.data.meshes.new("Mesh_M4_Demarcacion_Plataforma")
    bm_dm.to_mesh(me_dm)
    bm_dm.free()
    me_dm.materials.append(mat_y)
    me_dm.materials.append(mat_w)
    me_dm.update()
    ob_dm = bpy.data.objects.new("M4_Plataforma_Demarcacion_IUAC", me_dm)
    ob_dm.visible_shadow = False
    pistas_col.objects.link(ob_dm)

    # 5. Reposicionar balizas azules M4_Baliza_Twy_000..007 al borde Oeste del rodaje paralelo
    bal_vs = (-110.0, -86.0, -64.0, -44.0, 44.0, 66.0, 88.0, 110.0)
    bal_moved = 0
    for idx, bv in enumerate(bal_vs):
        bo = bpy.data.objects.get(f"M4_Baliza_Twy_{idx:03d}")
        if bo is None:
            continue
        bx, by = uv2w(-12.0, bv)
        bo.location = Vector((bx, by, -0.040))
        bo.hide_viewport = False
        bo.hide_render = False
        bal_moved += 1

    rep = {
        "removed_rodaje_faces": rm_rodaje,
        "removed_lineas_faces": rm_lineas,
        "apron_central_created": True,
        "fillets_created": 2,
        "demarcacion_polys": len(me_dm.polygons),
        "balizas_moved": bal_moved,
    }
    print(f"[INT_FINAL Airside IUAC] Reconstrucción satelital OK: {rep}", flush=True)
    return rep


def _local_point_inside_building_poly(lx: float, ly: float, margin: float = 2.0) -> bool:
    """Evalúa si un punto local Fachada_360 está dentro de la huella de edificios de INT_A (+margen)."""
    boxes = [
        (-56.0, 30.2, -0.5, 46.8),      # Edificio principal (Guardia + Central + Ala Este + Airside)
        (-7.5, 1.2, -6.2, 0.5),         # Torre cilíndrica
        (-28.0, -5.8, -21.0, 0.5),      # Marquesina BAER
        (-72.0, -57.5, 14.5, 46.8),     # Carport Oeste 01 + Pasillo Curvo
    ]
    return any((x0 - margin) <= lx <= (x1 + margin) and (y0 - margin) <= ly <= (y1 + margin) for x0, x1, y0, y1 in boxes)


def _svbc_to_f360_xy(sx: float, sy: float, tx: float, ty: float, rot_z_deg: float) -> tuple[float, float]:
    r = math.radians(-rot_z_deg)
    c, s = math.cos(r), math.sin(r)
    dx, dy = sx - tx, sy - ty
    return c * dx - s * dy, s * dx + c * dy


def _f360_to_svbc_xyz(lx: float, ly: float, lz: float, tx: float, ty: float, tz: float, rot_z_deg: float) -> tuple[float, float, float]:
    r = math.radians(rot_z_deg)
    c, s = math.cos(r), math.sin(r)
    return c * lx - s * ly + tx, s * lx + c * ly + ty, lz + tz


def _create_final_qa_cameras(root_empty: Any, tx: float, ty: float, tz: float, rot_z_deg: float) -> list[str]:
    import bpy
    from _common import make_col
    from mathutils import Vector

    _remove_collection_tree(COL_FINAL_CAMS)
    cam_col = make_col(COL_FINAL_CAMS)

    def l2s(p: tuple[float, float, float]) -> tuple[float, float, float]:
        return _f360_to_svbc_xyz(p[0], p[1], p[2], tx, ty, tz, rot_z_deg)

    # 1. Cenital satelital completa SVBC + Edificio IUAC + M3
    _create_ortho_camera(
        cam_col, "CAM_INT_FINAL_01_Cenital_Completa",
        (125.0, 245.0, 750.0), (125.0, 245.0, 0.0), ortho_scale=1220.0, clip_end=4000.0
    )
    # 2. Aérea 3/4 Fachada Principal IUAC integrada con Av. Aeropuerto y estacionamiento
    _create_look_at_camera(
        cam_col, "CAM_INT_FINAL_02_Aerea_Fachada_Principal_AvAero",
        (68.0, -78.0, 38.0), (-42.0, 12.0, 6.0), lens=26.0, clip_end=3500.0
    )
    # 3. Aérea 3/4 Lado Airside (Edificio + TWR + plataforma + aeronaves + HANAGARES_1/2)
    _create_look_at_camera(
        cam_col, "CAM_INT_FINAL_03_Aerea_Airside_TWR_Hangares",
        (-165.0, -85.0, 42.0), (-45.0, 22.0, 8.0), lens=26.0, clip_end=3500.0
    )
    # 4. Nivel peatonal empalme acera / Loggia Sur / Vano 0 contra calle de INT_B
    _create_look_at_camera(
        cam_col, "CAM_INT_FINAL_04_Peatonal_Loggia_Vano0",
        l2s((10.5, -13.5, 1.85)), l2s((8.0, 1.5, 2.0)), lens=24.0, clip_end=3000.0
    )
    # 5. Interior Cabina TWR MODO_REAL mirando hacia pistas reales 15/33, 02/20 y hangares
    _create_look_at_camera(
        cam_col, "CAM_INT_FINAL_05_TWR_REAL_Pistas_SVBC",
        l2s((-2.35, 29.35, 14.92)), l2s((-4.20, 34.00, 14.55)), lens=20.0, clip_end=4000.0
    )
    # 6. Interior Cabina TWR MODO_SIMULADOR 270° (copia exacta de CAM_INT_A_03 ya transformada)
    src_sim = bpy.data.objects.get("CAM_INT_A_03_Int_TWR_Simulador_270")
    if src_sim is not None:
        c6 = src_sim.data.copy()
        c6.name = "CAM_INT_FINAL_06_TWR_SIMULADOR_270"
        c6.clip_end = 3000.0
        o6 = bpy.data.objects.new(c6.name, c6)
        o6.matrix_world = src_sim.matrix_world.copy()
        cam_col.objects.link(o6)
    else:
        _create_look_at_camera(
            cam_col, "CAM_INT_FINAL_06_TWR_SIMULADOR_270",
            l2s((-3.05, 28.58, 14.82)), l2s((-3.05, 32.15, 14.62)), lens=16.5, clip_end=3000.0
        )
    # 7. Interior Simulador APP Piso 2 (M5) ya integrado en SVBC (copia de CAM_M5_QA_01 ya transformada)
    src_m5 = bpy.data.objects.get("CAM_M5_QA_01_General_Puerta_SE")
    if src_m5 is not None:
        c7 = src_m5.data.copy()
        c7.name = "CAM_INT_FINAL_07_APP_M5_Interior"
        c7.clip_end = 3000.0
        o7 = bpy.data.objects.new(c7.name, c7)
        o7.matrix_world = src_m5.matrix_world.copy()
        cam_col.objects.link(o7)
    else:
        _create_look_at_camera(
            cam_col, "CAM_INT_FINAL_07_APP_M5_Interior",
            l2s((-0.85, 27.95, 9.65)), l2s((-3.45, 32.35, 9.45)), lens=20.0, clip_end=3000.0
        )
    # 8. Transición Edificio IUAC -> HANAGARES_1 -> Macro-Zona Deportiva M3 y Comedor
    _create_look_at_camera(
        cam_col, "CAM_INT_FINAL_08_Transicion_IUAC_H1_M3",
        (65.0, -145.0, 95.0), (135.0, 175.0, 4.0), lens=24.0, clip_end=4000.0
    )
    # 9. Empalme base del edificio (Z) en esquina Airside (sin flotar ni hundirse)
    _create_look_at_camera(
        cam_col, "CAM_INT_FINAL_09_Base_Z_Esquina_Airside",
        l2s((40.0, 56.0, 2.2)), l2s((22.0, 42.0, 0.8)), lens=35.0, clip_end=3000.0
    )
    # 10. Interior Simulador APP M5 mirando muro Oeste sellado (sin filtración solar)
    src_m5_o = bpy.data.objects.get("CAM_M5_QA_05_Muro_Oeste_Ventana_Sellada")
    if src_m5_o is not None:
        c10 = src_m5_o.data.copy()
        c10.name = "CAM_INT_FINAL_10_APP_M5_Muro_Oeste"
        c10.clip_end = 3000.0
        o10 = bpy.data.objects.new(c10.name, c10)
        o10.matrix_world = src_m5_o.matrix_world.copy()
        cam_col.objects.link(o10)

    return [o.name for o in cam_col.objects if o.type == "CAMERA"]


def stage_b_build_maestra_completa(args: argparse.Namespace) -> None:
    import bpy
    from _common import check_blender_36, pack_and_save
    from mathutils import Euler, Matrix, Vector

    ver = check_blender_36()
    int_a_blend = Path(args.int_a_blend).resolve()
    int_b_blend = Path(args.int_b_blend).resolve()
    m5_excl_path = Path(args.m5_excluded_json).resolve()
    out_blend = Path(args.out_completa).resolve()

    for p in (int_a_blend, int_b_blend, m5_excl_path):
        assert p.is_file(), f"Entrada faltante Etapa B: {p}"
    assert out_blend not in (int_a_blend, int_b_blend), "ERROR: out_completa no puede sobrescribir entradas!"

    tx, ty, tz, rot_z_deg = float(args.loc_x), float(args.loc_y), float(args.loc_z), float(args.rot_z_deg)
    print(
        f"[INT_FINAL Etapa B] Blender {ver[0]}.{ver[1]}.{ver[2]} | "
        f"INT_B={int_b_blend.name} + INT_A={int_a_blend.name} | "
        f"loc=({tx}, {ty}, {tz}) rotZ={rot_z_deg}°"
    )

    bpy.ops.wm.open_mainfile(filepath=str(int_b_blend), use_scripts=False)
    scene = bpy.context.scene
    slot = bpy.data.collections.get(COL_SLOT_M1_M2)
    assert slot is not None, f"Falta colección slot {COL_SLOT_M1_M2} en INT_B"
    assert len(slot.all_objects) == 0, f"Slot {COL_SLOT_M1_M2} no está vacío ({len(slot.all_objects)} objs)!"
    orig_world = scene.world
    assert orig_world is not None and orig_world.name == "SVBC_Daylight_World", f"World inesperado en INT_B: {orig_world}"

    # Crear Empty maestro con transformación calibrada exacta
    root = bpy.data.objects.new(ROOT_EMPTY_NAME, None)
    root.empty_display_type = "ARROWS"
    root.empty_display_size = 5.0
    root.location = Vector((tx, ty, tz))
    root.rotation_euler = Euler((0.0, 0.0, math.radians(rot_z_deg)), "XYZ")
    root["empalme_maestro_nota"] = "Inversa exacta de sector_9_contexto_aeropuerto_svbc_360 (+100.217 deg, -47.14, +16.39) + Z_cal=+0.105"
    root["loc_x"] = tx
    root["loc_y"] = ty
    root["loc_z"] = tz
    root["rot_z_deg"] = rot_z_deg
    root["source_m1"] = str(Path(args.m1_blend).name)
    root["source_m2"] = str(Path(args.m2_blend).name)
    root["source_m5"] = str(Path(args.m5_blend).name)
    root["source_m6"] = str(Path(args.m6_blend).name) if args.m6_blend.strip() else ""
    root["source_int_b"] = str(int_b_blend.name)
    slot.objects.link(root)

    # Append colecciones seleccionadas de INT_A (sin _Tpl_* sueltas en escena)
    import time as _time
    _t0 = _time.time()
    target_cols = list(INTA_COLS_FOR_FINAL)
    if args.m6_blend.strip() and args.m6_col not in target_cols:
        target_cols.append(args.m6_col)
    print(f"[INT_FINAL Etapa B] Cargando INT_A (append)...", flush=True)
    with bpy.data.libraries.load(str(int_a_blend), link=False) as (df, dt):
        wanted_names = [c for c in target_cols if c in df.collections]
        missing = [c for c in target_cols if c not in df.collections]
        if missing:
            print(f"[INT_FINAL Etapa B][AVISO] Colecciones opcionales ausentes en INT_A: {missing}", flush=True)
        dt.collections = list(wanted_names)
    print(f"[INT_FINAL Etapa B] libraries.load completado en {_time.time() - _t0:.1f} s | objs={len(bpy.data.objects)}, imgs={len(bpy.data.images)}", flush=True)

    linked_inta_cols = []
    for col in dt.collections:
        if col is None:
            continue
        if col.name not in slot.children:
            slot.children.link(col)
        linked_inta_cols.append(col)

    # Emparentar ÚNICAMENTE objetos raíz de colecciones enlazadas (JAMÁS tocar _Tpl_*)
    _t1 = _time.time()
    seen_objs: set[Any] = set()
    parented = 0
    for col in linked_inta_cols:
        for ob in col.all_objects:
            if ob in seen_objs or ob is root:
                continue
            seen_objs.add(ob)
            if ob.parent is None:
                ob.parent = root
                ob.matrix_parent_inverse = Matrix.Identity(4)
                parented += 1
    bpy.context.view_layer.update()
    print(f"[INT_FINAL Etapa B] {len(linked_inta_cols)} colecciones anexadas en {COL_SLOT_M1_M2} | raíz emparentados={parented} ({_time.time() - _t1:.1f} s)", flush=True)

    # 1. Eliminar luces SUN importadas desde INT_A (dejar únicamente Sol_SVBC_Barcelona)
    suns_removed = []
    for ob in list(bpy.data.objects):
        if ob.type == "LIGHT" and ob.data.type == "SUN" and ob.name != "Sol_SVBC_Barcelona":
            suns_removed.append(ob.name)
            bpy.data.objects.remove(ob, do_unlink=True)
    scene.world = orig_world
    print(f"[INT_FINAL Etapa B] Luces SUN duplicadas eliminadas: {suns_removed}", flush=True)

    # 2. Excluir planos de suelo/horizonte/apron y contexto lejano de 06_Ext_Vialidad_y_Entorno
    col_ext06 = bpy.data.collections.get("06_Ext_Vialidad_y_Entorno")
    ext06_removed = 0
    if col_ext06 is not None:
        for ob in list(col_ext06.all_objects):
            if any(ob.name.startswith(pref) for pref in EXT06_EXCLUDE_PREFIXES):
                bpy.data.objects.remove(ob, do_unlink=True)
                ext06_removed += 1
    print(f"[INT_FINAL Etapa B] 06_Ext_Vialidad_y_Entorno limpiado: {ext06_removed} objetos duplicados/contexto eliminados", flush=True)

    # 3. Ocultar Terminal_2, Ant_1 y postes FSX dentro de la huella de INT_A
    hidden_intb = []
    for nm in INTB_TOWERS_TO_HIDE:
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            ob.hide_viewport = True
            ob.hide_render = True
            hidden_intb.append(nm)
    print(f"[INT_FINAL Etapa B] Objetos INT_B ocultos por solape: {hidden_intb}", flush=True)

    # 4. Podar vegetación y props de M4 que invadan el edificio INT_A (margen 2.0 m)
    pruned_m4 = []
    for col_nm in ("M4_SVBC_Vegetacion_Entorno_IUAC", "M4_SVBC_Detalles_Prioritarios"):
        c_m4 = bpy.data.collections.get(col_nm)
        if c_m4 is None:
            continue
        for ob in list(c_m4.all_objects):
            if ob.hide_render or ob.name.startswith("M4_Edif_"):
                continue
            if ob.type == "MESH" and ob.data.vertices:
                mn, mx = _world_bbox(ob)
                cx, cy = 0.5 * (mn[0] + mx[0]), 0.5 * (mn[1] + mx[1])
            else:
                cx, cy = ob.matrix_world.translation.x, ob.matrix_world.translation.y
            lx, ly = _svbc_to_f360_xy(cx, cy, tx, ty, rot_z_deg)
            if _local_point_inside_building_poly(lx, ly, margin=2.0):
                ob.hide_viewport = True
                ob.hide_render = True
                pruned_m4.append(ob.name)
    print(f"[INT_FINAL Etapa B] Vegetación/props M4 podados en huella INT_A: {len(pruned_m4)} -> {pruned_m4[:12]}", flush=True)

    # 5. Agregar zócalo de apoyo bajo muros exteriores Airside/Guardia/Este
    _build_foundation_skirt(slot, root)

    # 5b. Reconstruir plataforma, fillets y demarcación Airside IUAC fieles a satélite z19
    _rebuild_airside_iuac_apron_satellite_faithful()

    # 6. Verificar que M5 excluidos y Fill_Cabina_TWR_Interior siguen ocultos/apagados
    excl_names = _load_m5_excluded_names(m5_excl_path)
    rehidden = 0
    for nm in excl_names:
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            if not ob.hide_render or not ob.hide_viewport:
                ob.hide_render = True
                ob.hide_viewport = True
                rehidden += 1
            if ob.type == "LIGHT":
                ob.data.energy = 0.0
    print(f"[INT_FINAL Etapa B] M5 excluidos re-verificados (reactivated->rehidden={rehidden})", flush=True)

    # 7. Cámaras QA INT_FINAL + clip_end >= 2500 m en TODAS las cámaras
    bpy.context.view_layer.update()
    qa_cams = _create_final_qa_cameras(root, tx, ty, tz, rot_z_deg)
    for ob in bpy.data.objects:
        if ob.type == "CAMERA" and ob.data.clip_end < 2500.0:
            ob.data.clip_end = 2500.0

    # 8. Saneamiento Non-Color + Dedup SHA-256 + colorspace (sin WebP, sin mezclar sRGB/Non-Color)
    _t2 = _time.time()
    nc_fixed, nc_cloned = _fix_pbr_noncolor_sockets()
    rm_imgs, uniq_imgs = deduplicate_images_sha256_colorspace()
    print(
        f"[INT_FINAL Etapa B] PBR Non-Color: fixed={nc_fixed}, cloned={nc_cloned} | "
        f"Dedup completado en {_time.time() - _t2:.1f} s (dedup={rm_imgs}, uniq={uniq_imgs})",
        flush=True,
    )
    set_modo_simulador(scene, False)

    scene.render.engine = "CYCLES"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.render.use_persistent_data = False
    scene.camera = bpy.data.objects["CAM_INT_FINAL_01_Cenital_Completa"]

    _t3 = _time.time()
    pack_and_save(out_blend, purge_orphans=True, compress=True)
    print(
        f"[INT_FINAL Etapa B] COMPLETADO en {_time.time() - _t0:.1f} s (save={_time.time() - _t3:.1f} s) | "
        f"{out_blend.stat().st_size / (1024*1024):.2f} MB | "
        f"cams={qa_cams} | dedup={rm_imgs} uniq={uniq_imgs} | VmPeak={_vm_peak_mb():.1f} MB | "
        f"objs={len(bpy.data.objects)}, mats={len(bpy.data.materials)}, imgs={len(bpy.data.images)}",
        flush=True,
    )


def stage_patch_b(args: argparse.Namespace) -> None:
    """Reaplica zócalo profundo, cámaras QA, saneamiento Non-Color y dedup sobre escena_maestra_svbc_iuac_completa.blend."""
    import time as _time
    import bpy
    from _common import check_blender_36, pack_and_save

    ver = check_blender_36()
    out_blend = Path(args.out_completa).resolve()
    assert out_blend.is_file(), f"Falta {out_blend} para patch-b"
    tx, ty, tz, rot_z_deg = float(args.loc_x), float(args.loc_y), float(args.loc_z), float(args.rot_z_deg)

    _t0 = _time.time()
    print(f"[INT_FINAL patch-b] Blender {ver[0]}.{ver[1]}.{ver[2]} | Abriendo {out_blend.name}", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(out_blend), use_scripts=False)
    scene = bpy.context.scene
    slot = bpy.data.collections.get(COL_SLOT_M1_M2)
    root = bpy.data.objects.get(ROOT_EMPTY_NAME)
    assert slot is not None and root is not None, "Faltan 00_Slot_Edificio_IUAC_M1_M2 o INT_FINAL_Edificio_IUAC_Root"

    _build_foundation_skirt(slot, root)
    _rebuild_airside_iuac_apron_satellite_faithful()
    bpy.context.view_layer.update()
    qa_cams = _create_final_qa_cameras(root, tx, ty, tz, rot_z_deg)
    for ob in bpy.data.objects:
        if ob.type == "CAMERA" and ob.data.clip_end < 2500.0:
            ob.data.clip_end = 2500.0

    nc_fixed, nc_cloned = _fix_pbr_noncolor_sockets()
    rm_imgs, uniq_imgs = deduplicate_images_sha256_colorspace()
    set_modo_simulador(scene, False)

    scene.render.engine = "CYCLES"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.render.use_persistent_data = False
    scene.camera = bpy.data.objects["CAM_INT_FINAL_01_Cenital_Completa"]

    pack_and_save(out_blend, purge_orphans=True, compress=True)
    print(
        f"[INT_FINAL patch-b] COMPLETADO en {_time.time() - _t0:.1f} s | "
        f"{out_blend.stat().st_size / (1024*1024):.2f} MB | cams={len(qa_cams)} | "
        f"nc_fixed={nc_fixed}, nc_cloned={nc_cloned} | dedup={rm_imgs}, uniq={uniq_imgs} | "
        f"VmPeak={_vm_peak_mb():.1f} MB",
        flush=True,
    )


# ---------------------------------------------------------------------------
# ETAPA LINKED — Archivo ligero de viewport (colecciones enlazadas relativas)
# ---------------------------------------------------------------------------
def stage_linked_build_viewport(args: argparse.Namespace) -> None:
    import bpy
    from _common import check_blender_36, make_col
    from mathutils import Euler, Matrix, Vector

    ver = check_blender_36()
    int_a_blend = Path(args.int_a_blend).resolve()
    int_b_blend = Path(args.int_b_blend).resolve()
    out_completa = Path(args.out_completa).resolve()
    out_linked = Path(args.out_linked).resolve()
    tx, ty, tz, rot_z_deg = float(args.loc_x), float(args.loc_y), float(args.loc_z), float(args.rot_z_deg)

    for p in (int_a_blend, int_b_blend):
        assert p.is_file(), f"Entrada faltante Linked: {p}"

    print(f"[INT_FINAL Linked] Blender {ver[0]}.{ver[1]}.{ver[2]} | Generando {out_linked.name}")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    # Guardar primero una vez para que las rutas relativas `//` se resuelvan respecto a out_linked.parent
    out_linked.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_linked), compress=True)

    # Enlazar INT_B (mapa + World + colecciones, saltando slot vacío M1_M2)
    int_b_rel = f"//{int_b_blend.name}" if int_b_blend.parent == out_linked.parent else str(int_b_blend)
    with bpy.data.libraries.load(int_b_rel, link=True, relative=True) as (df, dt):
        int_b_cols = [
            "01_Terreno_Satelital_SVBC",
            "02_Pistas_Calles_Plataformas",
            "03_Edificios_Terminales_IUAC",
            "04_Hangares_y_Base_Aerea",
            "05_Torres_Antenas_Iluminacion",
            "06_Aeronaves_y_Vehiculos",
            "07_Vegetacion_y_Detalles",
            "M4_SVBC_Terreno_AltaRes",
            "M4_SVBC_Pistas_PBR",
            "M4_SVBC_Vegetacion_Entorno_IUAC",
            "M4_SVBC_Detalles_Prioritarios",
            "00_Slot_Macro_Zona_Deportiva_M3",
        ]
        dt.collections = [c for c in int_b_cols if c in df.collections]
        if "SVBC_Daylight_World" in df.worlds:
            dt.worlds = ["SVBC_Daylight_World"]
        if "Sol_SVBC_Barcelona" in df.objects:
            dt.objects = ["Sol_SVBC_Barcelona"]

    map_col = make_col("LINKED_Mapa_INT_B")
    for col in dt.collections:
        if col is None:
            continue
        inst = bpy.data.objects.new(f"INST_{col.name}", None)
        inst.instance_type = "COLLECTION"
        inst.instance_collection = col
        map_col.objects.link(inst)
        # Intentar library override en colecciones que contienen Terminal_2 o Ant_1/torres
        if col.name in ("03_Edificios_Terminales_IUAC", "05_Torres_Antenas_Iluminacion"):
            try:
                ov_col = col.override_hierarchy_create(scene, bpy.context.view_layer, reference=None)
                bpy.data.objects.remove(inst, do_unlink=True)
                if ov_col.name not in map_col.children:
                    map_col.children.link(ov_col)
                for ob in ov_col.all_objects:
                    if ob.name in INTB_TOWERS_TO_HIDE:
                        ob.hide_viewport = True
                        ob.hide_render = True
                        print(f"[INT_FINAL Linked] Override ocultando {ob.name} en {ov_col.name}")
            except Exception as exc:
                print(f"[INT_FINAL Linked][AVISO] override en {col.name} falló: {exc}", file=sys.stderr)

    if dt.worlds and dt.worlds[0] is not None:
        scene.world = dt.worlds[0]
    if dt.objects and dt.objects[0] is not None:
        scene.collection.objects.link(dt.objects[0])

    # Enlazar INT_A como instancias emparentadas a INT_FINAL_Edificio_IUAC_Root
    slot_col = make_col(COL_SLOT_M1_M2)
    root = bpy.data.objects.new(ROOT_EMPTY_NAME, None)
    root.empty_display_type = "ARROWS"
    root.empty_display_size = 5.0
    root.location = Vector((tx, ty, tz))
    root.rotation_euler = Euler((0.0, 0.0, math.radians(rot_z_deg)), "XYZ")
    slot_col.objects.link(root)

    int_a_rel = f"//{int_a_blend.name}" if int_a_blend.parent == out_linked.parent else str(int_a_blend)
    linked_target_cols = list(INTA_COLS_FOR_LINKED)
    if args.m6_blend.strip() and args.m6_col not in linked_target_cols:
        linked_target_cols.append(args.m6_col)
    with bpy.data.libraries.load(int_a_rel, link=True, relative=True) as (df, dt):
        dt.collections = [c for c in linked_target_cols if c in df.collections]

    for col in dt.collections:
        if col is None:
            continue
        inst = bpy.data.objects.new(f"INST_{col.name}", None)
        inst.instance_type = "COLLECTION"
        inst.instance_collection = col
        inst.parent = root
        inst.matrix_parent_inverse = Matrix.Identity(4)
        slot_col.objects.link(inst)

    # Crear cámaras QA locales directamente (sin añadir librería absoluta hacia out_completa)
    _create_final_qa_cameras(root, tx, ty, tz, rot_z_deg)
    if "CAM_INT_FINAL_01_Cenital_Completa" in bpy.data.objects:
        scene.camera = bpy.data.objects["CAM_INT_FINAL_01_Cenital_Completa"]

    scene.render.engine = "CYCLES"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium Contrast"

    bpy.ops.wm.save_as_mainfile(filepath=str(out_linked), compress=True)
    print(f"[INT_FINAL Linked] COMPLETADO | {out_linked.stat().st_size / (1024*1024):.2f} MB | libs={[l.filepath for l in bpy.data.libraries]}")


def run_all_subprocesses(args: argparse.Namespace) -> None:
    blender_bin = _resolve_blender_bin(args.blender_bin)
    script_self = str(Path(__file__).resolve())
    common_flags = [
        "--m1-blend", args.m1_blend,
        "--m2-blend", args.m2_blend,
        "--m5-blend", args.m5_blend,
        "--m5-excluded-json", args.m5_excluded_json,
        "--int-a-blend", args.int_a_blend,
        "--int-b-blend", args.int_b_blend,
        "--out-completa", args.out_completa,
        "--out-linked", args.out_linked,
        "--loc-x", str(args.loc_x),
        "--loc-y", str(args.loc_y),
        "--loc-z", str(args.loc_z),
        "--rot-z-deg", str(args.rot_z_deg),
    ]
    if args.m6_blend:
        common_flags.extend(["--m6-blend", args.m6_blend, "--m6-col", args.m6_col])
    for st in ("a", "b", "linked"):
        cmd = [blender_bin, "-b", "--python-exit-code", "1", "--python", script_self, "--", "--stage", st, *common_flags]
        print(f"\n[INT_FINAL ALL] >>> Ejecutando etapa '{st}'...")
        proc = subprocess.run(cmd, cwd=str(PROJECT_ROOT))
        if proc.returncode != 0:
            raise RuntimeError(f"Etapa '{st}' falló con exit={proc.returncode}")
    print("\n[INT_FINAL ALL] Todas las etapas completadas.")


def main() -> None:
    inside_blender = "bpy" in sys.modules or any(a.endswith("blender") for a in sys.argv[:1])
    try:
        import bpy  # noqa: F401
        inside_blender = True
    except ImportError:
        inside_blender = False

    args = parse_args(sys.argv, inside_blender=inside_blender)
    if args.stage == "all":
        if inside_blender:
            raise RuntimeError("Ejecuta `--stage all` con python3 (para lanzar subprocesos limpios), o usa --stage a|b|linked en Blender.")
        run_all_subprocesses(args)
        return
    if not inside_blender:
        raise RuntimeError(f"La etapa '{args.stage}' debe ejecutarse dentro de Blender 3.6.23 LTS.")
    if args.stage == "a":
        stage_a_build_int_a(args)
    elif args.stage == "b":
        stage_b_build_maestra_completa(args)
    elif args.stage == "patch-b":
        stage_patch_b(args)
    elif args.stage == "linked":
        stage_linked_build_viewport(args)


if __name__ == "__main__":
    main()
