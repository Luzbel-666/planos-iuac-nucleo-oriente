"""
scripts/modulos/int_a_edificio_m1_m2/ensamblar_m1_m2.py

Ensamblaje 100% reproducible e idempotente del Módulo M2 (Cabina Dual TWR 360°)
dentro del edificio completo M1 (escena_edificio_completo_m1.blend), en (0, 0, 0).

- NO modifica ni sobrescribe M1 ni M2 originales (entradas de solo lectura).
- NO importa M2_Base_Clonada_Fachada360_Piso3_TWR (M1 ya trae los 41 objetos base).
- Desactiva la bombilla heredada Fill_Cabina_TWR_Interior (240 W) para respetar
  la iluminación calibrada de M2 y el oscurecimiento total en MODO SIMULADOR 360°.
- Deduplica imágenes por (SHA-256, colorspace), purga huérfanos, pack_all() y
  guarda con compresión zstd sin degradar texturas ni geometría.

Ejecución:
    blender -b --python-exit-code 1 --python scripts/modulos/int_a_edificio_m1_m2/ensamblar_m1_m2.py
"""
from __future__ import annotations

import argparse
import hashlib
import math
import sys
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, check_blender_36, get_bsdf, make_col, pack_and_save

DEFAULT_M1_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M1_ensamblaje_edificio" / "escena_edificio_completo_m1.blend"
DEFAULT_M2_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M2_torre_control_twr" / "escena_twr_interior_m2.blend"
DEFAULT_OUT_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_edificio_iuac_m1_m2.blend"
DEFAULT_INTA_MODELS_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "int_a_m1_m2"

COL_M2_BASE_EXCLUDED = "M2_Base_Clonada_Fachada360_Piso3_TWR"
COL_M2_INT = "M2_TWR_Interior_Realista"
COL_M2_CAM = "M2_TWR_Iluminacion_y_Camaras"
COL_SIM_FIXED = "M2_Sim_Hardware_Fijo"
COL_SIM_REAL = "M2_Sim_Estado_REAL"
COL_SIM_ACTIVE = "M2_Sim_Estado_SIMULADOR"
COL_INTA_CAMS = "INT_A_QA_Camaras"
COL_INTA_360_CAMS = "INT_A_360_Auditoria_Camaras"

LEGACY_TWR_FILL_LIGHT = "Fill_Cabina_TWR_Interior"

INTA_CAMERA_SPECS: list[tuple[str, tuple[float, float, float], tuple[float, float, float], float, bool]] = [
    ("CAM_INT_A_01_Ext_Edificio_M1_TWR_REAL", (18.5, 4.0, 20.0), (-3.0, 25.0, 11.5), 26.0, False),
    ("CAM_INT_A_02_Int_TWR_REAL_Vistas_M1", (-1.55, 29.05, 14.88), (-4.40, 32.80, 14.35), 20.0, False),
    ("CAM_INT_A_03_Int_TWR_Simulador_270", (-3.05, 28.58, 14.82), (-3.05, 32.15, 14.62), 16.5, True),
    ("CAM_INT_A_04_Ext_TWR_Simulador_Blackout", (-11.2, 40.5, 16.8), (-3.05, 29.8, 14.7), 30.0, True),
    ("CAM_INT_A_05_Empalme_Puerta_Pasarela_Esc", (-9.2, 22.8, 15.6), (-2.6, 28.5, 14.1), 24.0, False),
    ("CAM_INT_A_06_Ext_Airside_Norte_TWR_REAL", (5.2, 41.2, 16.8), (-3.05, 30.2, 14.6), 32.0, False),
]

INTA_360_CAMERA_SPECS: list[tuple[str, tuple[float, float, float], tuple[float, float, float], float, bool]] = [
    # 8 vistas exteriores en órbita completa 360° (cada 45° alrededor de la Torre)
    ("CAM_360_01_Ext_N_000", (-3.05, 44.0, 16.5), (-3.05, 29.8, 13.0), 28.0, False),
    ("CAM_360_02_Ext_NE_045", (7.2, 39.8, 16.5), (-3.05, 29.8, 13.0), 28.0, False),
    ("CAM_360_03_Ext_E_090", (11.5, 29.5, 16.0), (-3.05, 29.0, 12.2), 28.0, False),
    ("CAM_360_04_Ext_SE_135", (7.2, 19.2, 16.0), (-3.05, 27.5, 11.8), 28.0, False),
    ("CAM_360_05_Ext_S_180", (-3.05, 14.5, 16.2), (-3.05, 26.5, 11.8), 28.0, False),
    ("CAM_360_06_Ext_SW_225", (-13.3, 19.2, 16.8), (-3.05, 27.8, 12.5), 28.0, False),
    ("CAM_360_07_Ext_W_270", (-17.5, 29.5, 16.8), (-3.05, 29.8, 13.2), 28.0, False),
    ("CAM_360_08_Ext_NW_315", (-13.3, 39.8, 16.5), (-3.05, 30.2, 13.2), 28.0, False),
    # 4 vistas interiores 360° (muros E, S/Puerta, techo completo y sello SIMULADOR Sur/Puerta)
    ("CAM_360_09_Int_Este_AC_Corcho", (-4.45, 30.80, 14.55), (-1.10, 29.70, 13.85), 18.0, False),
    ("CAM_360_10_Int_Sur_Evaluadores_Puerta", (-2.30, 31.30, 14.65), (-3.60, 28.40, 14.00), 17.0, False),
    ("CAM_360_11_Int_Techo_Proyectores", (-3.05, 28.60, 14.05), (-3.05, 31.15, 15.80), 16.0, False),
    ("CAM_360_12_Int_SIM_Sur_Puerta_Blackout", (-1.60, 31.35, 14.70), (-4.85, 28.70, 14.55), 17.0, True),
]


def parse_args(argv: list[str]) -> argparse.Namespace:
    args_list = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser(description="Ensamblar Torre M2 dentro del edificio completo M1 (INT_A).")
    parser.add_argument("--m1-blend", type=str, default=str(DEFAULT_M1_BLEND), help="Ruta al .blend base de M1 (solo lectura).")
    parser.add_argument("--m2-blend", type=str, default=str(DEFAULT_M2_BLEND), help="Ruta al .blend de M2 (solo lectura).")
    parser.add_argument("--out-blend", type=str, default=str(DEFAULT_OUT_BLEND), help="Ruta al .blend fusionado de salida.")
    return parser.parse_args(args_list)


def world_bbox(obj: bpy.types.Object, depsgraph: bpy.types.Depsgraph) -> tuple[list[float], list[float]]:
    ev = obj.evaluated_get(depsgraph)
    corners = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
    mn = [min(p[i] for p in corners) for i in range(3)]
    mx = [max(p[i] for p in corners) for i in range(3)]
    return mn, mx


def box_overlaps(a_min: list[float], a_max: list[float], b_min: list[float], b_max: list[float]) -> bool:
    return all(a_min[i] <= b_max[i] and a_max[i] >= b_min[i] for i in range(3))


def vm_peak_mb() -> float:
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmPeak:"):
                return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return -1.0


def set_modo_simulador(scene: bpy.types.Scene, activo: bool) -> None:
    """Alterna la Cabina Dual TWR integrada en M1 entre Modo REAL (False) y SIMULADOR 360° (True)."""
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
        if bsdf is not None:
            sock = bsdf.inputs.get("Emission Strength")
            if sock is not None:
                sock.default_value = 0.15 if activo else 4.2

    light_targets = {
        "M2_Luz_Techo_Norte": 0.5 if activo else 42.0,
        "M2_Luz_Techo_Sur": 0.4 if activo else 36.0,
        "M2_Luz_Consola_O": 1.8 if activo else 6.0,
        "M2_Luz_Consola_E": 1.8 if activo else 6.0,
    }
    for lname, energy in light_targets.items():
        lobj = bpy.data.objects.get(lname)
        if lobj is not None and lobj.type == "LIGHT":
            lobj.data.energy = energy

    # Luz heredada de M1 (240 W) permanentemente desactivada para no quemar REAL ni arruinar SIMULADOR
    legacy_fill = bpy.data.objects.get(LEGACY_TWR_FILL_LIGHT)
    if legacy_fill is not None and legacy_fill.type == "LIGHT":
        legacy_fill.data.energy = 0.0
        legacy_fill.hide_render = True
        legacy_fill.hide_viewport = True


def _remove_collection_tree(col_name: str) -> None:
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
    col: bpy.types.Collection,
    name: str,
    loc: tuple[float, float, float],
    target: tuple[float, float, float],
    lens: float,
) -> bpy.types.Object:
    cam_data = bpy.data.cameras.new(name)
    cam_data.type = "PERSP"
    cam_data.lens = float(lens)
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = 2000.0
    cam_obj = bpy.data.objects.new(name, cam_data)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(cam_obj)
    return cam_obj


def _remap_duplicate_led_material() -> int:
    """Remapea cualquier LED_Techo_Cabina_TWR.00x al material canónico de M1."""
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


def _iter_all_node_trees() -> list[bpy.types.NodeTree]:
    trees: list[bpy.types.NodeTree] = []
    for mat in bpy.data.materials:
        if mat.use_nodes and mat.node_tree is not None:
            trees.append(mat.node_tree)
    for wld in bpy.data.worlds:
        if wld.use_nodes and wld.node_tree is not None:
            trees.append(wld.node_tree)
    for ng in bpy.data.node_groups:
        trees.append(ng)
    return trees


def _bm_add_box(
    bm: bmesh.types.BMesh,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat_idx: int = 0,
    bevel: float = 0.0,
    bevel_segs: int = 2,
) -> None:
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    dx, dy, dz = max(1e-4, x1 - x0), max(1e-4, y1 - y0), max(1e-4, z1 - z0)
    m = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((dx, dy, dz, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    faces = list({f for v in ret["verts"] for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
    if bevel > 0.0:
        edges = list({e for f in faces for e in f.edges})
        b_ret = bmesh.ops.bevel(
            bm, geom=edges, offset=bevel, segments=bevel_segs, affect="EDGES", clamp_overlap=True
        )
        new_faces = set(b_ret.get("faces", [])) | {f for v in b_ret.get("verts", []) for f in v.link_faces}
        for f in new_faces:
            f.material_index = mat_idx


def _bm_assign_box_uvs(bm: bmesh.types.BMesh, tile_m: float = 0.60) -> None:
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


def _replace_mesh_from_bm(obj: bpy.types.Object, bm: bmesh.types.BMesh) -> None:
    assert obj.data.users == 1, f"No se muta malla compartida en {obj.name} (users={obj.data.users})"
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def _clamp_obj_world_bounds(
    obj: bpy.types.Object,
    x_min: float | None = None,
    x_max: float | None = None,
    y_min: float | None = None,
    y_max: float | None = None,
) -> int:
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


def _apply_inta_precision_fixes() -> dict[str, Any]:
    """
    Aplica correcciones geométricas deterministas sobre objetos M2 importados en memoria
    (sin modificar M1, M2 ni los 41 objetos base TWR_*/Piso3_*).
    Nota: A/C consola (fix3) y sillas de evaluadores (fix6) se posicionan directamente
    al reemplazar sus mallas por modelos reales de BlenderKit en _replace_procedural_props_with_real_assets().
    """
    report: dict[str, Any] = {}

    # Fix 1 — Proyectores EB-810E (despejar marcos LED y barras T-bar)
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

    # Fix 2 — Grilla de plafón acústico (dejar libre rosetón proyector Norte) + altavoz VHF centrado + puente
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
    mn_s, mx_s = world_bbox(ob_spk, deps)
    ob_spk.location.x += -3.365 - 0.5 * (mn_s[0] + mx_s[0])
    ob_spk.location.y += 30.670 - 0.5 * (mn_s[1] + mx_s[1])

    for nm in ("M2_Puente_Instrumentos_Techo", "M2_Techo_Monitor_Izq", "M2_Techo_Monitor_Der"):
        bpy.data.objects[nm].location.y += 0.008
    report["fix2_ceiling_grid_and_speaker"] = ["M2_Plafon_Acustico_Grilla", "M2_Altavoz_VHF_Techo"]

    # Fix 4 — 3 Monitores ATC (evitar hundimiento de 4 mm en repisa consola Z=14.134)
    mon_names = ("M2_Monitor_Radar_Oeste", "M2_Monitor_ATM_Centro", "M2_Monitor_Meteo_Este")
    for nm in mon_names:
        bpy.data.objects[nm].location.z += 0.0045
    report["fix4_monitors_z_lift"] = 0.0045

    # Fix 5 — Esquineros verticales (recortar sobre zócalo Z>=13.311 y fuera de antepecho Sur)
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

    # Fix 7 — Recortar esquinas de pantallas 360° (cero z-fighting, sello opaco dentro de rieles)
    bpy.context.view_layer.update()
    sobrep = bpy.data.objects["M2_Sim_Blackout_Sobrepuerta"]
    bm_sp = bmesh.new()
    _bm_add_box(bm_sp, -4.987, -4.981, 28.4125, 29.2165, 15.172, 15.812, mat_idx=0)  # Paño vertical sobre dintel
    _bm_add_box(bm_sp, -5.134, -4.985, 28.4125, 29.2165, 15.172, 15.188, mat_idx=0)  # Faldón horizontal superior
    _bm_add_box(bm_sp, -5.122, -4.988, 28.4125, 28.4245, 14.203, 15.172, mat_idx=0)  # Aleta lateral Sur (sólida 12 mm)
    _bm_add_box(bm_sp, -5.122, -4.988, 29.2045, 29.2165, 14.203, 15.172, mat_idx=0)  # Aleta lateral Norte (sólida 12 mm)
    _bm_assign_box_uvs(bm_sp, tile_m=0.50)
    _replace_mesh_from_bm(sobrep, bm_sp)

    clamp_counts = {
        "M2_Sim_Pantalla_Oeste": _clamp_obj_world_bounds(bpy.data.objects["M2_Sim_Pantalla_Oeste"], y_max=32.2275),
        "M2_Sim_Pantalla_Este": _clamp_obj_world_bounds(
            bpy.data.objects["M2_Sim_Pantalla_Este"], y_min=28.4125, y_max=32.2275
        ),
        "M2_Sim_Blackout_Sur": _clamp_obj_world_bounds(
            bpy.data.objects["M2_Sim_Blackout_Sur"], x_min=-4.9775, x_max=-1.1225
        ),
        "M2_Sim_Blackout_Sobrepuerta_rebuilt_boxes": 4,
    }
    report["fix7_screen_clamped_verts"] = clamp_counts
    return report


def _collect_tex_nodes_for_socket(sock: bpy.types.NodeSocket) -> list[bpy.types.Node]:
    seen_nodes: set[bpy.types.Node] = set()
    found: list[bpy.types.Node] = []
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


def _socket_uses_channel_pack_ao(bsdf: bpy.types.Node, tex_node: bpy.types.Node) -> bool:
    bc = bsdf.inputs.get("Base Color")
    if bc is None or not bc.is_linked:
        return False
    cur_nodes = {lk.from_node for lk in bc.links}
    seen: set[bpy.types.Node] = set()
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


def _sanitize_asset_materials(mesh: bpy.types.Mesh, asset_tag: str, max_tex_px: int = 1024) -> None:
    """
    Aplica reglas PBR estrictas de Blender 3.6.23 LTS sobre materiales importados:
    - Localiza Principled BSDF por n.type == 'BSDF_PRINCIPLED'
    - Separa copias de imagen cuando el mismo datablock alimenta sockets sRGB y Non-Color (ej. bk_hvac_vent)
    - Empaqueta todas las imágenes y limita a <= max_tex_px si alguna viniera mayor.
    """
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

        # Clasificar qué nodos TEX_IMAGE alimentan sRGB vs Non-Color
        srgb_nodes: set[bpy.types.Node] = set()
        nc_nodes: set[bpy.types.Node] = set()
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

        # Clonar imagen solo si otro nodo distinto comparte el mismo datablock entre sRGB y Non-Color.
        # Si el MISMO nodo alimenta Base Color (Color) y Alpha, conservar sRGB para no romper Base Color.
        srgb_imgs = {n.image for n in srgb_nodes if n.image is not None}
        nc_clones: dict[bpy.types.Image, bpy.types.Image] = {}
        for node in sorted(nc_nodes, key=lambda n: n.name):
            if node in srgb_nodes:
                continue
            img = node.image
            if img is None:
                continue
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

        # Redimensionar y empaquetar imágenes si hiciera falta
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
) -> bpy.types.Mesh:
    """Importa .glb/.blend en una escena temporal en memoria usando load/gltf, normaliza origen abajo-centro y sanitiza PBR."""
    assert asset_path.is_file(), f"Asset INT_A no encontrado: {asset_path}"
    prev_objs = set(bpy.data.objects)
    prev_cols = set(bpy.data.collections)
    imported_meshes: list[bpy.types.Object] = []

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
    comb_mats: list[bpy.types.Material] = []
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


def _project_planar_uvs_yz(mesh: bpy.types.Mesh, mat_idx: int) -> None:
    """Proyecta UVs derechos y sin espejo en [0,1]x[0,1] para caras |n.x|>0.7 (letrero SALIDA mirando +X/-X)."""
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


def _extract_folding_chair_parts(glb_path: Path) -> tuple[bmesh.types.BMesh, bmesh.types.BMesh, bpy.types.Material]:
    """Extrae islas reales de respaldo (5 islas) y asiento acolchado (10 islas) del Folding Chair de BlenderKit."""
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
    back_verts: set[bmesh.types.BMVert] = set()
    seat_verts: set[bmesh.types.BMVert] = set()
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

    def _subset_bm(keep_verts: set[bmesh.types.BMVert]) -> bmesh.types.BMesh:
        bm_sub = bmesh.new()
        uv_src = bm_all.loops.layers.uv.active
        uv_dst = bm_sub.loops.layers.uv.new("UVMap")
        vmap: dict[int, bmesh.types.BMVert] = {}
        for v in keep_verts:
            vmap[v.index] = bm_sub.verts.new(v.co)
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
        # Girar 180° en Z para que el frente (-Y) mire hacia +Y (Norte)
        bmesh.ops.transform(bm_sub, matrix=Matrix.Rotation(math.pi, 4, "Z"), verts=bm_sub.verts)
        return bm_sub

    bm_back = _subset_bm(back_verts)
    bm_seat = _subset_bm(seat_verts)
    bm_all.free()
    return bm_back, bm_seat, mat_chair


def _build_real_eval_chair_mesh(
    mesh_name: str,
    bm_back_src: bmesh.types.BMesh,
    bm_seat_src: bmesh.types.BMesh,
    mat_chair: bpy.types.Material,
    deployed: bool,
) -> bpy.types.Mesh:
    """
    Construye una silla abatible mural de evaluador combinando respaldo y asiento acolchados
    REALES del Folding Chair de BlenderKit sobre un soporte metálico robusto anclado al muro Sur (Y_min=0).
    """
    mat_alu_dark = bpy.data.materials["M2_Aluminio_Anodizado_Oscuro"]
    mat_alu_brush = bpy.data.materials["M2_Aluminio_Cepillado"]
    mat_rubber = bpy.data.materials["M2_Goma_Negra_Mate"]

    bm = bmesh.new()
    # Mats: 0=mat_chair (BK), 1=alu_oscuro, 2=alu_cepillado, 3=goma_negra
    # Placa mural trasera en Y[0.000, 0.012], Z[0.160, 0.880] (Z_world[13.351, 14.071])
    _bm_add_box(bm, -0.225, 0.225, 0.000, 0.012, 0.160, 0.340, mat_idx=1, bevel=0.004)
    for sx in (-0.19, 0.19):
        # 2 montantes verticales de acero desde la placa hasta el respaldo
        _bm_add_box(bm, sx - 0.016, sx + 0.016, 0.010, 0.038, 0.180, 0.870, mat_idx=1, bevel=0.003)
        # Escuadra / bisagra lateral en Z=0.450
        _bm_add_box(bm, sx - 0.014, sx + 0.014, 0.038, 0.118, 0.415, 0.485, mat_idx=1, bevel=0.003)
        _bm_add_box(bm, sx - 0.018, sx + 0.018, 0.072, 0.104, 0.436, 0.464, mat_idx=2, bevel=0.003)
        # Tornillos de anclaje visibles
        for pz in (0.195, 0.305):
            _bm_add_box(bm, sx - 0.010, sx + 0.010, 0.011, 0.020, pz - 0.010, pz + 0.010, mat_idx=2, bevel=0.002)
        if deployed:
            _bm_add_box(bm, sx * 1.18 - 0.018, sx * 1.18 + 0.018, 0.06, 0.31, 0.61, 0.638, mat_idx=3, bevel=0.006)
            _bm_add_box(bm, sx * 1.18 - 0.011, sx * 1.18 + 0.011, 0.07, 0.092, 0.44, 0.612, mat_idx=1, bevel=0.002)
            # Brazo diagonal de soporte bajo asiento desplegado
            _bm_add_box(bm, sx - 0.010, sx + 0.010, 0.035, 0.300, 0.410, 0.430, mat_idx=1, bevel=0.002)
        else:
            _bm_add_box(bm, sx * 1.18 - 0.016, sx * 1.18 + 0.016, 0.04, 0.072, 0.44, 0.66, mat_idx=3, bevel=0.005)
    _bm_assign_box_uvs(bm, tile_m=0.50)

    def _append_bm_with_xform(src: bmesh.types.BMesh, xf: Matrix) -> None:
        cp = src.copy()
        bmesh.ops.transform(cp, matrix=xf, verts=cp.verts)
        for f in cp.faces:
            f.material_index = 0
        tmp = bpy.data.meshes.new("_tmp_chair_part")
        cp.to_mesh(tmp)
        cp.free()
        bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)

    # Respaldo real BK (después de Rz(180°): Y[-0.239,-0.120], Z[0.650,0.835]) -> Y[0.025, 0.144], Z[0.720, 0.905]
    bs = [v.co for v in bm_back_src.verts]
    by_min = min(p.y for p in bs)
    bz_min = min(p.z for p in bs)
    xf_back = Matrix.Translation((0.0, 0.025 - by_min, 0.720 - bz_min))
    _append_bm_with_xform(bm_back_src, xf_back)

    # Asiento real BK (después de Rz(180°): Y[-0.179,0.245], Z[0.418,0.473])
    ss = [v.co for v in bm_seat_src.verts]
    sy_min = min(p.y for p in ss)
    sz_min = min(p.z for p in ss)
    pivot_y, pivot_z = (0.068, 0.442) if deployed else (0.148, 0.442)
    xf_seat_base = Matrix.Translation((0.0, pivot_y - sy_min, pivot_z - sz_min))
    if deployed:
        xf_seat = xf_seat_base
    else:
        # Plegado hacia arriba (+84° alrededor de X en borde trasero -> cara del cojín frente al respaldo sin intersecarlo)
        rot_up = (
            Matrix.Translation((0.0, pivot_y, pivot_z))
            @ Euler((math.radians(84.0), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
            @ Matrix.Translation((0.0, -pivot_y, -pivot_z))
        )
        xf_seat = rot_up @ xf_seat_base
    _append_bm_with_xform(bm_seat_src, xf_seat)

    # Garantizar Y_min exacto = 0.0 (anclado al ras del muro Sur sin flotar ni invadir)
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
    assert "Float2" not in mesh.uv_layers, f"Capa UV Float2 inesperada en {mesh.name}"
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
    mesh: bpy.types.Mesh,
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
    return [round(mn[0] + lx, 4), round(mn[1] + ly, 4), round(mn[2] + lz, 4)], [
        round(mx[0] + lx, 4),
        round(mx[1] + ly, 4),
        round(mx[2] + lz, 4),
    ]


def _replace_procedural_props_with_real_assets(models_dir: Path = DEFAULT_INTA_MODELS_DIR) -> dict[str, Any]:
    """
    Reemplaza los 7 grupos de props procedurales restantes (12 objetos) por modelos 3D reales
    gratuitos de BlenderKit descargados en `escenas/assets/models/int_a_m1_m2/`.
    Mantiene exactamente 72 mallas M2, mismas colecciones e instancing compartido.
    """
    summary: dict[str, Any] = {}

    # 1. A/C Consola (Portable Air Conditioner - White, frente -Y -> -X)
    ac_mesh = _import_real_asset_mesh(
        models_dir / "bk_ac_portable" / "bk_ac_portable_b36.glb",
        "M2_AC_Portable_BK_Mesh",
        "ACPortable",
        pre_rot_deg=(0.0, 0.0, -90.0),
        scale=1.0,
    )
    ac_bb = _place_obj_mesh_bbox(
        "M2_Aire_Acondicionado_Consola", ac_mesh, x_max=-1.154, y_center=30.160, z_min=13.1905
    )
    summary["M2_Aire_Acondicionado_Consola"] = {"polys": len(ac_mesh.polygons), "bbox": ac_bb}

    # 2. Tablero Eléctrico (Electrical control panel, parado con conduits abajo y frente -X)
    elec_mesh = _import_real_asset_mesh(
        models_dir / "bk_elec_panel" / "bk_elec_panel_b36.glb",
        "M2_Tablero_Electrico_BK_Mesh",
        "ElecPanel",
        pre_rot_deg=(90.0, 0.0, -90.0),
        target_height=0.780,
    )
    elec_bb = _place_obj_mesh_bbox(
        "M2_Tablero_Electrico_TWR", elec_mesh, x_max=-1.133, y_center=29.610, z_min=13.320
    )
    summary["M2_Tablero_Electrico_TWR"] = {"polys": len(elec_mesh.polygons), "bbox": elec_bb}

    # 3. Detector de Humo (Intelbras DFE 521, base plana arriba en Z=15.878)
    smoke_mesh = _import_real_asset_mesh(
        models_dir / "bk_smoke_detector" / "bk_smoke_detector_b36.glb",
        "M2_Detector_Humo_BK_Mesh",
        "SmokeDet",
        pre_rot_deg=(180.0, 0.0, 0.0),
        target_height=0.068,
    )
    smoke_bb = _place_obj_mesh_bbox(
        "M2_Detector_Humo", smoke_mesh, x_center=-2.735, y_center=30.670, z_max=15.878
    )
    summary["M2_Detector_Humo"] = {"polys": len(smoke_mesh.polygons), "bbox": smoke_bb}

    # 4. Dos Difusores HVAC de techo (HVAC Vent 3D Scanned, INSTANCIADOS users=2)
    hvac_mesh = _import_real_asset_mesh(
        models_dir / "bk_hvac_vent" / "bk_hvac_vent.blend",
        "M2_Difusor_HVAC_BK_Mesh",
        "HVACVent",
        pre_rot_deg=(0.0, 0.0, 0.0),
        target_width_x=0.460,
    )
    hvac1_bb = _place_obj_mesh_bbox("M2_Difusor_HVAC_1", hvac_mesh, x_center=-3.365, y_center=29.970, z_max=15.878)
    hvac2_bb = _place_obj_mesh_bbox("M2_Difusor_HVAC_2", hvac_mesh, x_center=-2.735, y_center=29.970, z_max=15.878)
    summary["M2_Difusor_HVAC_1_2"] = {"polys": len(hvac_mesh.polygons), "users": hvac_mesh.users, "bb1": hvac1_bb, "bb2": hvac2_bb}

    # 5. Letrero Luminoso SALIDA / EXIT (Exit sign PT/EN, con lámina acrílica remapeada a M2_Letrero_Salida_Emisivo)
    exit_mesh = _import_real_asset_mesh(
        models_dir / "bk_exit_sign" / "bk_exit_sign_b36.glb",
        "M2_Letrero_Salida_BK_Mesh",
        "ExitSign",
        pre_rot_deg=(180.0, 0.0, 90.0),
        target_width_y=0.360,
    )
    mat_salida = bpy.data.materials["M2_Letrero_Salida_Emisivo"]
    blade_slot = next(
        (i for i, m in enumerate(exit_mesh.materials) if m is not None and "plane.002" in m.name.lower()),
        -1,
    )
    assert blade_slot >= 0, f"No se encontró slot acrílico Plane.002 en bk_exit_sign: {[m.name for m in exit_mesh.materials]}"
    exit_mesh.materials[blade_slot] = mat_salida
    _project_planar_uvs_yz(exit_mesh, blade_slot)
    exit_bb = _place_obj_mesh_bbox("M2_Letrero_Salida", exit_mesh, x_center=-4.890, y_center=28.780, z_max=15.878)
    summary["M2_Letrero_Salida"] = {"polys": len(exit_mesh.polygons), "bbox": exit_bb}

    # 6. Panel táctil Dual-Mode (Intercom Hikvision DS-KH7300EY + LCD táctil cuadrado 1:1 superpuesto)
    hik_mesh = _import_real_asset_mesh(
        models_dir / "bk_wall_panel_hik" / "bk_wall_panel_hik_b36.glb",
        "M2_Panel_Control_Dual_BK_Mesh",
        "HikPanel",
        pre_rot_deg=(90.0, 0.0, 90.0),
        target_width_y=0.210,
    )
    mat_touch = bpy.data.materials["M2_Sim_Panel_Control_Touch"]
    touch_idx = len(hik_mesh.materials)
    hik_mesh.materials.append(mat_touch)
    vs_h = [v.co for v in hik_mesh.vertices]
    hx_max = max(p.x for p in vs_h)
    hy_ctr = 0.5 * (min(p.y for p in vs_h) + max(p.y for p in vs_h))
    hz_min, hz_max = min(p.z for p in vs_h), max(p.z for p in vs_h)
    hz_ctr = hz_min + 0.54 * (hz_max - hz_min)
    half_s = 0.056  # Cuadro 11.2x11.2 cm (1:1 exacto dentro del bisel de vidrio 21.0x15.3 cm)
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
    hik_bb = _place_obj_mesh_bbox("M2_Sim_Panel_Control_Dual", hik_mesh, x_min=-4.968, y_center=29.355, z_center=13.790)
    summary["M2_Sim_Panel_Control_Dual"] = {"polys": len(hik_mesh.polygons), "bbox": hik_bb}

    # 7. Seis sillas abatibles de evaluadores (respaldo y asiento REALES de Folding Chair BK, INSTANCIADAS 3+3)
    bm_back, bm_seat, mat_chair = _extract_folding_chair_parts(
        models_dir / "bk_folding_chair" / "bk_folding_chair_b36.glb"
    )
    eval_dep_mesh = _build_real_eval_chair_mesh("M2_Silla_Evaluador_Desp_BK_Mesh", bm_back, bm_seat, mat_chair, deployed=True)
    eval_pleg_mesh = _build_real_eval_chair_mesh("M2_Silla_Evaluador_Pleg_BK_Mesh", bm_back, bm_seat, mat_chair, deployed=False)
    bm_back.free()
    bm_seat.free()

    eval_xs = (-3.76, -3.22, -2.68)
    dep_bbs = []
    pleg_bbs = []
    for idx, ex in enumerate(eval_xs, start=1):
        dep_bbs.append(
            _place_obj_mesh_bbox(f"M2_Silla_Evaluador_Desp_{idx}", eval_dep_mesh, x_center=ex, y_min=28.4305, z_min=13.351)
        )
        pleg_bbs.append(
            _place_obj_mesh_bbox(f"M2_Silla_Evaluador_Pleg_{idx}", eval_pleg_mesh, x_center=ex, y_min=28.4305, z_min=13.351)
        )
    summary["M2_Silla_Evaluador_Desp"] = {"polys": len(eval_dep_mesh.polygons), "users": eval_dep_mesh.users, "bbox_1": dep_bbs[0]}
    summary["M2_Silla_Evaluador_Pleg"] = {"polys": len(eval_pleg_mesh.polygons), "users": eval_pleg_mesh.users, "bbox_1": pleg_bbs[0]}

    # Aserción de integridad UV en los 12 objetos actualizados (sin Float2 y todos los UVMAP válidos)
    replaced_names = (
        "M2_Aire_Acondicionado_Consola",
        "M2_Tablero_Electrico_TWR",
        "M2_Detector_Humo",
        "M2_Difusor_HVAC_1",
        "M2_Difusor_HVAC_2",
        "M2_Letrero_Salida",
        "M2_Sim_Panel_Control_Dual",
        "M2_Silla_Evaluador_Desp_1",
        "M2_Silla_Evaluador_Desp_2",
        "M2_Silla_Evaluador_Desp_3",
        "M2_Silla_Evaluador_Pleg_1",
        "M2_Silla_Evaluador_Pleg_2",
        "M2_Silla_Evaluador_Pleg_3",
    )
    uv_audit: dict[str, list[str]] = {}
    for nm in replaced_names:
        ob = bpy.data.objects[nm]
        layer_names = [u.name for u in ob.data.uv_layers]
        assert "Float2" not in layer_names, f"{nm}: capa UV 'Float2' no permitida ({layer_names})"
        for slot in ob.material_slots:
            mat = slot.material
            if mat is None or not mat.use_nodes or mat.node_tree is None:
                continue
            for node in mat.node_tree.nodes:
                if node.type == "UVMAP" and node.uv_map:
                    assert node.uv_map in layer_names, (
                        f"{nm} ({mat.name}): ShaderNodeUVMap referencia '{node.uv_map}' ausente en {layer_names}"
                    )
        uv_audit[nm] = layer_names
    summary["uv_audit"] = uv_audit

    return summary



def deduplicate_images_sha256_colorspace() -> tuple[int, int]:
    """
    Deduplica imágenes empaquetadas usando llave (SHA-256 bytes, colorspace_settings.name)
    para jamás mezclar un mapa sRGB con uno Non-Color. Conserva nombres canónicos sin sufijo .001.
    """
    try:
        bpy.ops.file.pack_all()
    except RuntimeError as exc:
        print(f"[AVISO] pack_all omitió algún archivo no crítico antes de dedup: {exc}", file=sys.stderr)

    # Priorizar nombres sin sufijo numérico .001 (p. ej. mantener activos de M1/canónicos)
    imgs_sorted = sorted(
        list(bpy.data.images),
        key=lambda im: (1 if len(im.name) > 4 and im.name[-4] == "." and im.name[-3:].isdigit() else 0, im.name),
    )

    canonical_by_key: dict[tuple[str, str], bpy.types.Image] = {}
    remap: dict[bpy.types.Image, bpy.types.Image] = {}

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

    removed = 0
    for dup in remap:
        if dup.users == 0:
            bpy.data.images.remove(dup)
            removed += 1
    return removed, len(canonical_by_key)


def main() -> None:
    ver = check_blender_36()
    args = parse_args(sys.argv)
    m1_blend = Path(args.m1_blend).resolve()
    m2_blend = Path(args.m2_blend).resolve()
    out_blend = Path(args.out_blend).resolve()

    assert m1_blend.is_file(), f"No existe M1 blend: {m1_blend}"
    assert m2_blend.is_file(), f"No existe M2 blend: {m2_blend}"

    print(f"[ensamblar_m1_m2] Blender {ver[0]}.{ver[1]}.{ver[2]}")
    print(f"[ensamblar_m1_m2] M1 (solo lectura): {m1_blend}")
    print(f"[ensamblar_m1_m2] M2 (solo lectura): {m2_blend}")
    print(f"[ensamblar_m1_m2] Salida fusionada:  {out_blend}")

    bpy.ops.wm.open_mainfile(filepath=str(m1_blend), use_scripts=False)
    scene = bpy.context.scene
    deps = bpy.context.evaluated_depsgraph_get()
    print(f"[ensamblar_m1_m2] M1 abierto | VmPeak={vm_peak_mb():.1f} MB | objs={len(bpy.data.objects)}")

    # Pre-flight M1: 0 Tmp_TWR_*, 41 TWR_*/Piso3_*, cabina interior despejada
    tmp_twr = sorted(o.name for o in bpy.data.objects if o.name.startswith("Tmp_TWR_"))
    assert len(tmp_twr) == 0, f"M1 aún contiene placeholders Tmp_TWR_*: {tmp_twr}"

    twr_base_objs = sorted(o.name for o in bpy.data.objects if o.name.startswith(("TWR_", "Piso3_")))
    assert len(twr_base_objs) == 41, f"Se esperaban 41 objetos TWR_*/Piso3_* en M1, encontrados {len(twr_base_objs)}"

    inner_min, inner_max = [-5.03, 28.37, 13.18], [-1.07, 32.28, 15.88]
    intrusions: list[str] = []
    for ob in bpy.data.objects:
        if ob.type != "MESH" or ob.name.startswith(("TWR_", "Piso3_")):
            continue
        mn, mx = world_bbox(ob, deps)
        if box_overlaps(mn, mx, inner_min, inner_max):
            intrusions.append(ob.name)
    assert len(intrusions) == 0, f"M1 tiene intrusiones no-TWR dentro de cabina Z>=13.18: {intrusions}"
    print("[ensamblar_m1_m2] Pre-flight M1 OK: 0 Tmp_TWR_*, 41 base TWR_*/Piso3_*, 0 intrusiones interiores.")

    # Idempotencia si se re-ejecuta sobre una escena ya fusionada
    for col_name in (COL_M2_INT, COL_M2_CAM, COL_INTA_CAMS, COL_INTA_360_CAMS):
        _remove_collection_tree(col_name)

    # Desactivar bombilla heredada de M1 en la cabina (240 W)
    legacy_fill = bpy.data.objects.get(LEGACY_TWR_FILL_LIGHT)
    if legacy_fill is not None and legacy_fill.type == "LIGHT":
        prev_e = legacy_fill.data.energy
        legacy_fill.data.energy = 0.0
        legacy_fill.hide_render = True
        legacy_fill.hide_viewport = True
        print(f"[ensamblar_m1_m2] Luz heredada '{LEGACY_TWR_FILL_LIGHT}' desactivada ({prev_e:.1f} W -> 0.0 W, hide_render=True).")

    # Append limpio SOLO interior y luces/cámaras de M2 (EXCLUIR M2_Base_Clonada_Fachada360_Piso3_TWR)
    with bpy.data.libraries.load(str(m2_blend), link=False) as (data_from, data_to):
        missing = [c for c in (COL_M2_INT, COL_M2_CAM) if c not in data_from.collections]
        assert not missing, f"Faltan colecciones en M2 blend: {missing}"
        data_to.collections = [COL_M2_INT, COL_M2_CAM]

    for col_name in (COL_M2_INT, COL_M2_CAM):
        col = bpy.data.collections.get(col_name)
        assert col is not None, f"Falló append de colección {col_name}"
        if col.name not in scene.collection.children:
            scene.collection.children.link(col)

    assert COL_M2_BASE_EXCLUDED not in bpy.data.collections, (
        f"ERROR: se coló la colección excluida {COL_M2_BASE_EXCLUDED}!"
    )
    twr_after = [o.name for o in bpy.data.objects if o.name.startswith(("TWR_", "Piso3_"))]
    assert len(twr_after) == 41, f"Conteo TWR_*/Piso3_* alterado tras append: {len(twr_after)}"

    # Remapear material LED duplicado al canónico de M1
    remapped_leds = _remap_duplicate_led_material()
    if remapped_leds:
        print(f"[ensamblar_m1_m2] LED_Techo_Cabina_TWR remapeado ({remapped_leds} duplicado/s eliminado/s).")

    # Aplicar correcciones geométricas de precisión sobre objetos M2 importados
    fix_report = _apply_inta_precision_fixes()
    print(f"[ensamblar_m1_m2] Correcciones de precisión aplicadas: {fix_report}")

    # Reemplazar los 7 grupos de props procedurales restantes (12 objetos) por modelos reales BlenderKit
    real_assets_report = _replace_procedural_props_with_real_assets(DEFAULT_INTA_MODELS_DIR)
    print(f"[ensamblar_m1_m2] Assets reales BlenderKit reemplazados (7 grupos / 12 objetos): {real_assets_report}")

    # Asegurar clip_end >= 2000 m en cámaras QA de M2 para no recortar el entorno M1
    col_m2_cam = bpy.data.collections[COL_M2_CAM]
    for ob in col_m2_cam.all_objects:
        if ob.type == "CAMERA" and ob.data.clip_end < 2000.0:
            ob.data.clip_end = 2000.0

    # Crear las 6 cámaras dedicadas de QA INT_A
    col_inta_cams = make_col(COL_INTA_CAMS)
    for cname, loc, target, lens, _modo in INTA_CAMERA_SPECS:
        _create_look_at_camera(col_inta_cams, cname, loc, target, lens)

    # Crear las 12 cámaras de auditoría 360° (8 exteriores + 4 interiores)
    col_360_cams = make_col(COL_INTA_360_CAMS)
    for cname, loc, target, lens, _modo in INTA_360_CAMERA_SPECS:
        _create_look_at_camera(col_360_cams, cname, loc, target, lens)

    # Deduplicar imágenes por (SHA-256, colorspace) sin degradar resolución
    removed_imgs, unique_packed = deduplicate_images_sha256_colorspace()
    print(f"[ensamblar_m1_m2] Dedup SHA-256+colorspace: {removed_imgs} duplicadas eliminadas | {unique_packed} empaquetadas únicas.")

    # Estado guardado por defecto: MODO REAL (cristales 360° despejados)
    set_modo_simulador(scene, False)

    # Preservar motor y color management de M1 en Full HD 1080p nativo Cycles
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.render.use_persistent_data = False
    scene.camera = bpy.data.objects[INTA_CAMERA_SPECS[0][0]]

    # Asegurar que las rutas de entrada M1 y M2 no sean iguales a out_blend
    assert out_blend not in (m1_blend, m2_blend), "ERROR: out_blend no puede sobrescribir M1 ni M2!"
    pack_and_save(out_blend, purge_orphans=True, compress=True)
    print(
        f"[ensamblar_m1_m2] COMPLETADO | VmPeak={vm_peak_mb():.1f} MB | "
        f"objs={len(bpy.data.objects)}, mats={len(bpy.data.materials)}, imgs={len(bpy.data.images)}"
    )


if __name__ == "__main__":
    main()
