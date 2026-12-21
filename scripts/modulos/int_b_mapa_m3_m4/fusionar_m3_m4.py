"""
scripts/modulos/int_b_mapa_m3_m4/fusionar_m3_m4.py

Misión INT_B: Fusión reproducible y no destructiva de M3
(`escena_macro_zona_deportiva_m3.blend`) dentro de M4
(`escena_aeropuerto_svbc_m4.blend`), generando:
    escenas/trabajo/00_integracion_final/escena_mapa_svbc_m3_m4.blend

Reglas aplicadas:
- Entradas M3, M4 y bases originales 100% SOLO LECTURA.
- Slot `00_Slot_Edificio_IUAC_M1_M2` (y `Terminal_2`) 100% intactos y libres.
- Gana M3 en Macro-Zona Deportiva, Comedor, Estacionamiento, FoodKart, Galería,
  Galpones este, Plaza JAA y red vial Av. Aeropuerto (se elimina vegetación y
  props M4 dentro de su huella real + margen).
- Gana M4 en Hangares (`HANAGARES_1/2`), plataformas, pistas, balizas ICAO,
  `aduanaseniat`, 18 aeronaves civiles y 39 GSE (excluyendo duplicados M3).
- Transformación exacta M3->SVBC: (285.67, 362.56, +0.140 m), rot_z=+77.53°,
  aplicada SOLO a objetos raíz (`parent is None`) para evitar doble transform.
- Faldones inferiores de praderas/patio M3 bajados a Z=-0.130 m (< z16=-0.100 m).
- Recorte limpio de ramal Terminal NW (`X>=88 m` RNW) y exclusión del muñón
  cortado `Ramal_Oeste_Parqueo` (`WPark`) + disco sobredimensionado
  `M3_Av_Interseccion_Oeste_Hub` (el lazo `Ramal_Oeste_Retorno` nace limpio
  dentro de `Calzada_Norte` sin brechas ni panqueque octagonal).
- Cero degradación de texturas, deduplicación SHA-256, `pack_all()`, `zstd`.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, check_blender_36, load_empalme, make_col
from enriquecer_realismo_int_b import enrich_int_b_realism

M4_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M4_ecosistema_svbc" / "escena_aeropuerto_svbc_m4.blend"
M3_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M3_macro_zona_deportiva" / "escena_macro_zona_deportiva_m3.blend"
INTB_VIALIDAD_BASE_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "int_b_m3_m4" / "int_b_vialidad_y_contexto_base.blend"
M3_JSON_REPO = PROJECT_ROOT / "04_Trabajo en equipo" / "M3_Macro_Zona_Deportiva_Comedor" / "analisis_espacial_m3.json"
M3_JSON_TMP = Path("/tmp/analisis_espacial_m3.json")
CAL_JSON = PROJECT_ROOT / "04_Trabajo en equipo" / "00_Integracion_Final" / "calibracion_satelital_int_b.json"
OUT_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_mapa_svbc_m3_m4.blend"
OUT_STATS = Path("/tmp/int_b_build_stats.json")

DELTA_Z_M3_TO_SVBC = 0.140
SKIRT_TARGET_Z = -0.130
CLIP_RNW_X_MIN = 88.0
CLIP_WPARK_X_MIN = 92.0
VEG_PRUNE_MARGIN = 2.5
PROP_PRUNE_MARGIN = 2.0

M3_COLS_APPEND = [
    "M3_Macro_Terreno_y_Vialidad",
    "M3_Estacionamiento_y_Pista_Ovalo",
    "M3_Area_Deportiva_Integrada",
    "M3_Comedor_Integrado",
    "M3_Camaras_QA",
]

EXCLUDED_M3_PREFIXES = (
    "M3_Ctx_Hangar_",
    "M3_Ctx_Plataforma_",
    "M3_Ctx_Patio_Maersk_Piso",
    "M3_Terreno_Contexto_Extendido",
    "M3_Terreno_Ortofoto_Calibrada",
    "CAM_M3_",
    "M3_Av_Aeropuerto_Ramal_Oeste_Parqueo",
    "M3_Av_Hombrillo_Ramal_Oeste_Parqueo",
    "M3_Av_WPark_",
    "M3_Av_Interseccion_Oeste_Hub",
)

FOOTPRINT_PREFIXES = (
    "M3_Av_",
    "M3_Isla_",
    "M3_Ctx_PlazaJAA_Base",
    "M3_Estacionamiento_Losa",
    "M3_Plaza_Transicion",
    "M3_FoodKart_Piso",
    "Parcela_Cesped_80x40",
    "Base_Cimentacion_Comedor",
    "M3_Grama_Silvestre_",
    "M3_Ctx_Galpon_",
    "M3_Ctx_Patio_Maersk_Piso",
    "M3_Local_",
)

SCATTER_M3_PREFIXES = (
    "M3_Arbol_Pradera",
    "M3_Arbusto_",
    "M3_Grama_Mata",
    "M3_Av_Luminaria",
    "M3_Vehiculo_Via",
)


def _is_excluded_m3(name: str) -> bool:
    return any(name.startswith(p) for p in EXCLUDED_M3_PREFIXES)


def _is_clipped_rnw(name: str) -> bool:
    return name in ("M3_Av_Aeropuerto_Ramal_Terminal_NW", "M3_Av_Hombrillo_Ramal_Terminal_NW") or name.startswith("M3_Av_RNW_")


def _is_clipped_wpark(name: str) -> bool:
    return name in ("M3_Av_Aeropuerto_Ramal_Oeste_Parqueo", "M3_Av_Hombrillo_Ramal_Oeste_Parqueo") or name.startswith("M3_Av_WPark_")


def _latlon_to_xy(lat: float, lon: float, olat: float, olon: float) -> tuple[float, float]:
    r_lat = math.radians(olat)
    m_per_deg_lat = 111132.92 - 559.82 * math.cos(2 * r_lat) + 1.175 * math.cos(4 * r_lat)
    m_per_deg_lon = 111412.84 * math.cos(r_lat) - 93.5 * math.cos(3 * r_lat)
    return ((lon - olon) * m_per_deg_lon, (lat - olat) * m_per_deg_lat)


def _pip(x: float, y: float, poly: list[tuple[float, float]] | list[list[float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _dist_seg(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _dist_poly(px: float, py: float, poly: list[tuple[float, float]] | list[list[float]]) -> float:
    if _pip(px, py, poly):
        return 0.0
    n = len(poly)
    return min(_dist_seg(px, py, poly[i][0], poly[i][1], poly[(i + 1) % n][0], poly[(i + 1) % n][1]) for i in range(n))


def _load_m3_json() -> dict[str, Any]:
    p = M3_JSON_REPO if M3_JSON_REPO.is_file() else M3_JSON_TMP
    if not p.is_file():
        raise FileNotFoundError(f"Falta analisis_espacial_m3.json en {M3_JSON_REPO} o {M3_JSON_TMP}")
    return json.loads(p.read_text(encoding="utf-8"))


def _remove_obj(obj: bpy.types.Object) -> None:
    for col in list(obj.users_collection):
        col.objects.unlink(obj)
    bpy.data.objects.remove(obj, do_unlink=True)


def _clear_collection_recursive(col: bpy.types.Collection) -> None:
    for ch in list(col.children):
        _clear_collection_recursive(ch)
        col.children.unlink(ch)
        if ch.users == 0:
            bpy.data.collections.remove(ch)
    for o in list(col.objects):
        _remove_obj(o)


def _clip_mesh_x_min(obj: bpy.types.Object, x_min: float) -> tuple[bool, int, int]:
    """Recorta en espacio mundo conservando X >= x_min con `bmesh.ops.bisect_plane`.

    Devuelve (eliminado, verts_antes, verts_despues).
    """
    if obj.type != "MESH" or obj.data is None or len(obj.data.vertices) == 0:
        return False, 0, 0
    mw = obj.matrix_world
    mw_inv = mw.inverted()
    v_before = len(obj.data.vertices)

    # Chequeo rápido AABB mundo
    wxs = [(mw @ Vector(c)).x for c in obj.bound_box]
    if min(wxs) >= x_min - 1e-4:
        return False, v_before, v_before
    if max(wxs) <= x_min + 1e-4:
        _remove_obj(obj)
        return True, v_before, 0

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    uv_layer = bm.loops.layers.uv.active
    plane_co = mw_inv @ Vector((x_min, 0.0, 0.0))
    plane_no = (mw_inv.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
    res = bmesh.ops.bisect_plane(
        bm,
        geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
        plane_co=plane_co,
        plane_no=plane_no,
        clear_inner=True,
        clear_outer=False,
        dist=1e-4,
    )
    # Rellenar el contorno de corte si forma lazos cerrados (evita cara abierta en el borde)
    cut_edges = [g for g in res.get("geom_cut", []) if isinstance(g, bmesh.types.BMEdge) and g.is_valid]
    if cut_edges:
        fill_res = bmesh.ops.contextual_create(bm, geom=cut_edges)
        if uv_layer is not None:
            for gf in fill_res.get("faces", []):
                if isinstance(gf, bmesh.types.BMFace) and gf.is_valid:
                    for lp in gf.loops:
                        wp = mw @ lp.vert.co
                        lp[uv_layer].uv = (wp.y * 0.2, wp.z * 0.2)

    bm.normal_update()
    v_after = len(bm.verts)
    if v_after == 0 or len(bm.faces) == 0:
        bm.free()
        _remove_obj(obj)
        return True, v_before, 0

    bm.to_mesh(obj.data)
    obj.data.update()
    bm.free()
    return False, v_before, v_after


def _clamp_skirt_z(obj: bpy.types.Object, threshold_z: float = -0.05, target_z: float = SKIRT_TARGET_Z) -> int:
    """Baja los vértices de faldón inferior (z_world < threshold_z) a target_z."""
    if obj.type != "MESH" or obj.data is None:
        return 0
    mw = obj.matrix_world
    mw_inv = mw.inverted()
    moved = 0
    for v in obj.data.vertices:
        wp = mw @ v.co
        if wp.z < threshold_z:
            wp.z = target_z
            v.co = mw_inv @ wp
            moved += 1
    if moved > 0:
        obj.data.update()
    return moved


def _deduplicate_images_sha256() -> int:
    """Deduplica imágenes idénticas por SHA-256 + colorspace sin degradar resolución."""
    by_sig: dict[str, bpy.types.Image] = {}
    remap: dict[bpy.types.Image, bpy.types.Image] = {}

    # Priorizar imágenes ya existentes/empaquetadas sin sufijo .001
    imgs_sorted = sorted(bpy.data.images, key=lambda im: (len(im.name), im.name))
    for im in imgs_sorted:
        if im.packed_file is None:
            continue
        sig = hashlib.sha256(bytes(im.packed_file.data)).hexdigest() + "|" + im.colorspace_settings.name
        if sig in by_sig:
            remap[im] = by_sig[sig]
        else:
            by_sig[sig] = im

    if not remap:
        return 0

    for mat in bpy.data.materials:
        if not mat or not mat.use_nodes or mat.node_tree is None:
            continue
        for node in mat.node_tree.nodes:
            if node.type == "TEX_IMAGE" and node.image in remap:
                node.image = remap[node.image]
    for world in bpy.data.worlds:
        if not world or not world.use_nodes or world.node_tree is None:
            continue
        for node in world.node_tree.nodes:
            if node.type == "TEX_ENVIRONMENT" and node.image in remap:
                node.image = remap[node.image]
    for ng in bpy.data.node_groups:
        for node in ng.nodes:
            if node.type in ("TEX_IMAGE", "TEX_ENVIRONMENT") and getattr(node, "image", None) in remap:
                node.image = remap[node.image]

    removed = 0
    for old_im in list(remap.keys()):
        if old_im.users == 0:
            bpy.data.images.remove(old_im)
            removed += 1
    return removed


def _create_aimed_camera(
    name: str,
    col: bpy.types.Collection,
    loc: tuple[float, float, float],
    target: tuple[float, float, float],
    *,
    lens: float = 32.0,
    ortho_scale: float | None = None,
    clip_end: float = 4000.0,
) -> bpy.types.Object:
    cd = bpy.data.cameras.new(name)
    cd.clip_start = 0.2
    cd.clip_end = clip_end
    if ortho_scale is not None:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho_scale
    else:
        cd.type = "PERSP"
        cd.lens = lens
    co = bpy.data.objects.new(name, cd)
    co.location = Vector(loc)
    direction = Vector(target) - co.location
    co.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(co)
    return co


def _eval_tps_pts(
    pts: np.ndarray,
    src: np.ndarray,
    weights: np.ndarray,
    affine: np.ndarray,
) -> np.ndarray:
    p = np.asarray(pts, dtype=np.float64)
    diff = p[:, None, :] - src[None, :, :]
    r2 = np.sum(diff * diff, axis=2)
    phi = 0.5 * r2 * np.log(r2 + 1e-12)
    return phi @ weights + affine[0] + p @ affine[1:3]


def _tps_local_rot_deg(
    x: float,
    y: float,
    src: np.ndarray,
    weights: np.ndarray,
    affine: np.ndarray,
    eps: float = 0.25,
) -> float:
    probes = np.array([[x + eps, y], [x - eps, y], [x, y + eps], [x, y - eps]], dtype=np.float64)
    out = _eval_tps_pts(probes, src, weights, affine)
    dx = (out[0] - out[1]) / (2.0 * eps)
    dy = (out[2] - out[3]) / (2.0 * eps)
    return float(math.degrees(math.atan2(dx[1] - dy[0], dx[0] + dy[1])))


def _apply_satellite_calibration(m3_objs: list[bpy.types.Object]) -> dict[str, Any]:
    if not CAL_JSON.is_file():
        print(f"[INT_B AVISO] No existe {CAL_JSON}; se omite alineación satelital TPS.")
        return {"satellite_calibration_applied": False}

    cal = json.loads(CAL_JSON.read_text(encoding="utf-8"))
    src = np.asarray(cal["tps"]["src"], dtype=np.float64)
    weights = np.asarray(cal["tps"]["weights"], dtype=np.float64)
    affine = np.asarray(cal["tps"]["affine"], dtype=np.float64)

    rigid_prefixes = (
        "M3_Av_Luminaria",
        "M3_Vehiculo_Via",
        "M3_Arbol_Pradera",
        "M3_Arbusto_",
        "M3_Grama_Mata",
    )
    warp_mesh_prefixes = (
        "M3_Av_",
        "M3_Isla_",
        "M3_Ctx_PlazaJAA_",
        "M3_Cerca_Blanca",
        "M3_Grama_Silvestre_",
    )

    galpon_mats: dict[str, Matrix] = {
        gk: Matrix(info["matrix_4x4"])
        for gk, info in cal.get("galpon_transforms", {}).items()
    }
    maersk_info = cal.get("maersk_transform", {})
    maersk_piso_mat = Matrix(maersk_info["piso_matrix_4x4"]) if "piso_matrix_4x4" in maersk_info else None
    cont_dx, cont_dy = maersk_info.get("containers_delta_xy", [0.0, 0.0])

    warped_meshes = 0
    rigid_props = 0
    galpon_objs_aligned = 0
    maersk_aligned = False
    maersk_conts_moved = 0

    for o in m3_objs:
        nm = o.name

        # 1) Galpones contexto este (8 grupos x 9 objetos c/u)
        matched_gk = None
        if nm.startswith("M3_Ctx_Galpon_"):
            for gk in galpon_mats:
                pref = f"M3_Ctx_Galpon_{gk}"
                if nm == pref or nm.startswith(pref + "_"):
                    matched_gk = gk
                    break
        if matched_gk is not None:
            o.matrix_world = galpon_mats[matched_gk] @ o.matrix_world
            galpon_objs_aligned += 1
            continue

        # 2) Patio Maersk y contenedores
        if nm == "M3_Ctx_Patio_Maersk_Piso" and maersk_piso_mat is not None:
            o.matrix_world = maersk_piso_mat @ o.matrix_world
            maersk_aligned = True
            continue
        if nm.startswith("M3_Ctx_Maersk_Cont_"):
            o.matrix_world = Matrix.Translation((float(cont_dx), float(cont_dy), 0.0)) @ o.matrix_world
            maersk_conts_moved += 1
            continue

        # 3) Props rígidos (revisar ANTES de warp_mesh_prefixes por M3_Av_Luminaria)
        if any(nm.startswith(p) for p in rigid_prefixes):
            pos = o.matrix_world.translation
            new_xy = _eval_tps_pts(np.array([[pos.x, pos.y]]), src, weights, affine)[0]
            drot = math.radians(_tps_local_rot_deg(float(pos.x), float(pos.y), src, weights, affine))
            t_back = Matrix.Translation((-pos.x, -pos.y, -pos.z))
            t_new = Matrix.Translation((float(new_xy[0]), float(new_xy[1]), float(pos.z)))
            o.matrix_world = t_new @ Matrix.Rotation(drot, 4, "Z") @ t_back @ o.matrix_world
            rigid_props += 1
            continue

        # 4) Mallas viales, islas, Plaza JAA, cerca blanca y praderas (warp XY suave, Z intacto)
        if o.type == "MESH" and o.data is not None and len(o.data.vertices) > 0 and any(nm.startswith(p) for p in warp_mesh_prefixes):
            if o.data.users > 1:
                o.data = o.data.copy()
            mw = o.matrix_world.copy()
            mw_inv = mw.inverted()
            n_v = len(o.data.vertices)
            coords = np.empty(n_v * 3, dtype=np.float64)
            o.data.vertices.foreach_get("co", coords)
            coords = coords.reshape((n_v, 3))
            mw_np = np.array(mw, dtype=np.float64)
            mwi_np = np.array(mw_inv, dtype=np.float64)
            hom = np.hstack([coords, np.ones((n_v, 1), dtype=np.float64)])
            wpts = (mw_np @ hom.T).T
            new_xy = _eval_tps_pts(wpts[:, :2], src, weights, affine)
            wpts[:, :2] = new_xy
            lpts = (mwi_np @ wpts.T).T[:, :3]
            o.data.vertices.foreach_set("co", lpts.ravel())
            o.data.update()
            warped_meshes += 1

    bpy.context.view_layer.update()
    info = {
        "satellite_calibration_applied": True,
        "cal_passes": int(cal.get("passes_completed", 0)),
        "tps_warped_meshes": warped_meshes,
        "tps_rigid_props": rigid_props,
        "galpon_groups_aligned": len(galpon_mats),
        "galpon_objs_aligned": galpon_objs_aligned,
        "maersk_aligned": maersk_aligned,
        "maersk_containers_moved": maersk_conts_moved,
        "min_jacobian_det": cal.get("min_jacobian_det"),
        "max_jacobian_det": cal.get("max_jacobian_det"),
    }
    print(f"[INT_B] Calibración satelital 20x aplicada: {info}")
    return info


def main() -> None:
    check_blender_36()
    empalme = load_empalme()
    m3_data = _load_m3_json()
    svbc_x = float(m3_data["svbc_x_m"])
    svbc_y = float(m3_data["svbc_y_m"])
    rot_z_deg = float(m3_data["rot_z_deg"])
    m_xf = Matrix.Translation((svbc_x, svbc_y, DELTA_Z_M3_TO_SVBC)) @ Matrix.Rotation(math.radians(rot_z_deg), 4, "Z")

    print(f"[INT_B] Abriendo base maestra M4 (solo lectura): {M4_BLEND}")
    bpy.ops.wm.open_mainfile(filepath=str(M4_BLEND))
    scene = bpy.context.scene

    # Guardar referencia del World y Sol de M4
    m4_world = scene.world
    m4_world_name = m4_world.name if m4_world else ""

    slot_m1m2 = bpy.data.collections.get("00_Slot_Edificio_IUAC_M1_M2")
    if slot_m1m2 is None or len(slot_m1m2.objects) != 0:
        raise RuntimeError("00_Slot_Edificio_IUAC_M1_M2 debe existir y estar completamente vacío (0 objetos).")

    slot_m3 = make_col("00_Slot_Macro_Zona_Deportiva_M3")
    _clear_collection_recursive(slot_m3)

    # Limpiar cámaras INT_B previas si existieran
    if "INT_B_Camaras_QA" in bpy.data.collections:
        old_cc = bpy.data.collections["INT_B_Camaras_QA"]
        _clear_collection_recursive(old_cc)
        if old_cc.name in scene.collection.children:
            scene.collection.children.unlink(old_cc)
        bpy.data.collections.remove(old_cc)

    # Append colecciones de M3 (link=False para mantener M3 100% intacto)
    print(f"[INT_B] Anexando colecciones M3 desde: {M3_BLEND}")
    cols_before = set(bpy.data.collections)
    with bpy.data.libraries.load(str(M3_BLEND), link=False) as (data_from, data_to):
        avail = set(data_from.collections)
        missing = [c for c in M3_COLS_APPEND if c not in avail]
        if missing:
            raise RuntimeError(f"Colecciones faltantes en M3: {missing}")
        data_to.collections = list(M3_COLS_APPEND)

    appended_cols = [c for c in data_to.collections if c is not None]
    new_template_cols = [c for c in bpy.data.collections if c not in cols_before and c not in appended_cols]

    # Verificar que NINGUNA colección plantilla quede ligada a scene.collection
    for tc in new_template_cols:
        if tc.name in scene.collection.children:
            scene.collection.children.unlink(tc)

    # Separar luces M3_Fill_* a subcolección M3_Iluminacion_Cancha y descartar CAM_M3_*
    m3_lights_col = make_col("M3_Iluminacion_Cancha", parent=slot_m3, link_to_scene=True)
    m3_content_cols: list[bpy.types.Collection] = []
    excluded_removed: list[str] = []
    lights_moved = 0

    for col in appended_cols:
        if col.name == "M3_Camaras_QA":
            for o in list(col.objects):
                if o.type == "LIGHT" and o.name.startswith("M3_Fill_"):
                    col.objects.unlink(o)
                    m3_lights_col.objects.link(o)
                    lights_moved += 1
                else:
                    excluded_removed.append(o.name)
                    _remove_obj(o)
            if col.name in scene.collection.children:
                scene.collection.children.unlink(col)
            bpy.data.collections.remove(col)
            continue

        # Vincular bajo 00_Slot_Macro_Zona_Deportiva_M3 (no directamente a scene.collection)
        if col.name in scene.collection.children:
            scene.collection.children.unlink(col)
        if col.name not in slot_m3.children:
            slot_m3.children.link(col)
        m3_content_cols.append(col)

        for o in list(col.objects):
            if _is_excluded_m3(o.name):
                excluded_removed.append(o.name)
                _remove_obj(o)

    # Detectar si M3 es la versión limpia (m3_iter_23+): reemplaza vías 2D planas con el paquete base 3D de INT_B
    vial_base_info: dict[str, Any] = {"vial_base_appended": False}
    m3_vial_col = bpy.data.collections.get("M3_Macro_Terreno_y_Vialidad")
    m3_da4 = bpy.data.objects.get("M3_Av_Norte_DA_4_1")
    m3_calz = bpy.data.objects.get("M3_Av_Aeropuerto_Calzada_Norte")
    m3_uses_flat_road = bool(
        m3_calz is not None
        and m3_calz.type == "MESH"
        and m3_calz.data
        and any(m and m.name == "M3_Asfalto_Vial_Plano" for m in m3_calz.data.materials)
    )
    if m3_vial_col is not None and (m3_da4 is None or m3_uses_flat_road):
        if not INTB_VIALIDAD_BASE_BLEND.is_file():
            raise FileNotFoundError(
                f"M3 es versión limpia (m3_iter_23+) pero falta el paquete base de vialidad INT_B: {INTB_VIALIDAD_BASE_BLEND}"
            )
        flat_removed: list[str] = []
        for o in list(m3_vial_col.objects):
            if o.name.startswith(("M3_Av_Aeropuerto_", "M3_Av_Interseccion_")):
                flat_removed.append(o.name)
                _remove_obj(o)
        flat_mat = bpy.data.materials.get("M3_Asfalto_Vial_Plano")
        if flat_mat is not None and flat_mat.users == 0:
            bpy.data.materials.remove(flat_mat)

        print(f"[INT_B] M3 limpio detectado (flat_removed={len(flat_removed)}). Anexando {INTB_VIALIDAD_BASE_BLEND}")
        cols_v_before = set(bpy.data.collections)
        objs_v_before = set(bpy.data.objects)
        mats_v_before = set(bpy.data.materials)
        with bpy.data.libraries.load(str(INTB_VIALIDAD_BASE_BLEND), link=False) as (data_from, data_to):
            if "INTB_Base_Vialidad_y_Contexto" not in set(data_from.collections):
                raise RuntimeError(f"Falta colección INTB_Base_Vialidad_y_Contexto en {INTB_VIALIDAD_BASE_BLEND}")
            data_to.collections = ["INTB_Base_Vialidad_y_Contexto"]

        vial_col = data_to.collections[0]
        vial_col_name = vial_col.name
        vial_objs = list(vial_col.objects)
        for o in vial_objs:
            if o.name not in m3_vial_col.objects:
                m3_vial_col.objects.link(o)
            if o.name in vial_col.objects:
                vial_col.objects.unlink(o)
        if vial_col_name in scene.collection.children:
            scene.collection.children.unlink(vial_col)
        vial_new_col_names = [c.name for c in bpy.data.collections if c not in cols_v_before and c != vial_col]
        bpy.data.collections.remove(vial_col)

        for vcn in vial_new_col_names:
            vc = bpy.data.collections.get(vcn)
            if vc is not None and vcn in scene.collection.children:
                scene.collection.children.unlink(vc)

        # Deduplicar colecciones plantilla .001 reutilizando las base de m3_iter_24
        dup_tpl_names: set[str] = set()
        tpl_dedup_count = 0
        for o in vial_objs:
            if o.instance_type == "COLLECTION" and o.instance_collection is not None:
                ic = o.instance_collection
                base_name = re.sub(r"\.\d{3}$", "", ic.name)
                if base_name != ic.name:
                    base_tc = bpy.data.collections.get(base_name)
                    if base_tc is not None and base_tc != ic:
                        o.instance_collection = base_tc
                        dup_tpl_names.add(ic.name)
                        tpl_dedup_count += 1
        for dtn in dup_tpl_names:
            dtc = bpy.data.collections.get(dtn)
            if dtc is not None and dtc.users == 0:
                for dobj in list(dtc.objects):
                    if len(dobj.users_collection) == 1 and dobj.users_collection[0] == dtc:
                        bpy.data.objects.remove(dobj, do_unlink=True)
                    else:
                        dtc.objects.unlink(dobj)
                bpy.data.collections.remove(dtc)

        kept_vial_tpls = [
            bpy.data.collections[cn]
            for cn in vial_new_col_names
            if cn in bpy.data.collections and cn not in dup_tpl_names
        ]
        for tc in kept_vial_tpls:
            if tc.name in scene.collection.children:
                scene.collection.children.unlink(tc)
            new_template_cols.append(tc)

        # Deduplicar materiales .001 priorizando los materiales de m3_iter_24
        check_mat_objs = set(o for o in bpy.data.objects if o not in objs_v_before)
        for tc in kept_vial_tpls:
            check_mat_objs.update(tc.all_objects)
        mat_dedup_slots = 0
        for mo in check_mat_objs:
            if mo.type != "MESH" or mo.data is None:
                continue
            for ms in mo.material_slots:
                m = ms.material
                if m is None:
                    continue
                base_mn = re.sub(r"\.\d{3}$", "", m.name)
                if base_mn != m.name:
                    base_m = bpy.data.materials.get(base_mn)
                    if base_m is not None and base_m != m:
                        ms.material = base_m
                        mat_dedup_slots += 1
        mats_removed = 0
        for nm_m in list(bpy.data.materials):
            if nm_m not in mats_v_before and nm_m.users == 0:
                bpy.data.materials.remove(nm_m)
                mats_removed += 1

        vial_base_info = {
            "vial_base_appended": True,
            "m3_clean_flat_roads_removed": len(flat_removed),
            "vial_base_objs_appended": len(vial_objs),
            "vial_base_tpl_dedup_reassigned": tpl_dedup_count,
            "vial_base_tpl_kept": len(kept_vial_tpls),
            "vial_base_mat_dedup_slots": mat_dedup_slots,
            "vial_base_mats_removed": mats_removed,
        }
        print(f"[INT_B] Base vialidad/contexto fusionada: {vial_base_info}")

    # Reunir TODOS los objetos M3 dentro de 00_Slot_Macro_Zona_Deportiva_M3
    m3_objs: list[bpy.types.Object] = []
    seen_objs: set[str] = set()
    for col in m3_content_cols + [m3_lights_col]:
        for o in col.objects:
            if o.name not in seen_objs:
                seen_objs.add(o.name)
                m3_objs.append(o)

    # Aplicar transformación M3->SVBC SOLO a objetos raíz (parent is None)
    roots_xf = 0
    for o in m3_objs:
        if o.parent is None:
            o.matrix_world = m_xf @ o.matrix_world
            roots_xf += 1
    bpy.context.view_layer.update()

    # Verificar anclas M3->SVBC
    anchor_checks: dict[str, list[float]] = {}
    for aname in ("M3_Anchor_Area_Deportiva", "M3_Anchor_Comedor", "Cancha_Losa_FIBA", "M3_Estacionamiento_Losa"):
        ao = bpy.data.objects.get(aname)
        if ao is not None:
            pos = ao.matrix_world.translation
            anchor_checks[aname] = [round(pos.x, 3), round(pos.y, 3), round(pos.z, 3)]
    print(f"[INT_B] Raíces M3 transformadas={roots_xf} | Anclas={anchor_checks}")

    # Bajar faldones inferiores de praderas y patio Maersk bajo M4 z16 (-0.100 m) -> -0.130 m
    skirts_clamped: dict[str, int] = {}
    for o in m3_objs:
        if o.type == "MESH" and (o.name.startswith("M3_Grama_Silvestre_") or o.name == "M3_Ctx_Patio_Maersk_Piso"):
            n_mv = _clamp_skirt_z(o, threshold_z=-0.05, target_z=SKIRT_TARGET_Z)
            if n_mv > 0:
                skirts_clamped[o.name] = n_mv

    # Aplicar calibración satelital 20x (TPS vial + 8 galpones este + Patio Maersk)
    cal_info = _apply_satellite_calibration(m3_objs)

    # Recortar ramales muertos oeste para proteger Terminal_2 / slot M1+M2
    clip_report: list[dict[str, Any]] = []
    removed_names: set[str] = set()
    for o in list(m3_objs):
        oname = o.name
        if oname in removed_names or o.type != "MESH":
            continue
        if _is_clipped_rnw(oname):
            deleted, vb, va = _clip_mesh_x_min(o, CLIP_RNW_X_MIN)
            if vb != va or deleted:
                clip_report.append({"obj": oname, "clip_x": CLIP_RNW_X_MIN, "deleted": deleted, "verts": f"{vb}->{va}"})
            if deleted:
                removed_names.add(oname)
        elif _is_clipped_wpark(oname):
            deleted, vb, va = _clip_mesh_x_min(o, CLIP_WPARK_X_MIN)
            if vb != va or deleted:
                clip_report.append({"obj": oname, "clip_x": CLIP_WPARK_X_MIN, "deleted": deleted, "verts": f"{vb}->{va}"})
            if deleted:
                removed_names.add(oname)
    m3_objs = [bpy.data.objects[nm] for nm in sorted(seen_objs - removed_names) if nm in bpy.data.objects]
    bpy.context.view_layer.update()
    print(f"[INT_B] Recortes oeste aplicados: {len(clip_report)} -> {clip_report[:6]}")

    # Eliminar en memoria (sin tocar M4 original) los 112 polígonos del bloque FSX gris
    # de locales comerciales en HANAGARES_1 (U>=155 m, separado por brecha vacía U[148..155] m
    # de las bahías reales U<=147.1 m) para que ganen el Comedor y Galería Comercial de M3.
    h1_strip_faces_removed = 0
    h1_obj = bpy.data.objects.get("HANAGARES_1")
    if h1_obj is not None and h1_obj.type == "MESH" and h1_obj.data:
        ang_h1 = math.radians(-12.80)
        u_h1 = Vector((math.cos(ang_h1), math.sin(ang_h1), 0.0))
        mw_h1 = h1_obj.matrix_world
        bm_h1 = bmesh.new()
        bm_h1.from_mesh(h1_obj.data)
        to_del_h1 = [
            f for f in bm_h1.faces
            if all((mw_h1 @ v.co).dot(u_h1) >= 155.0 for v in f.verts)
        ]
        if to_del_h1:
            h1_strip_faces_removed = len(to_del_h1)
            bmesh.ops.delete(bm_h1, geom=to_del_h1, context="FACES")
            bm_h1.to_mesh(h1_obj.data)
            h1_obj.data.update()
        bm_h1.free()
        print(f"[INT_B] Bloque FSX placeholder en HANAGARES_1 (U>=155m) eliminado en memoria: {h1_strip_faces_removed} caras")

    # Construir huella 2D exacta de TODOS los objetos M3 conservados (post-recorte)
    m3_fp_polys: list[tuple[str, float, float, float, float, list[tuple[float, float]]]] = []
    for o in m3_objs:
        if o.type != "MESH" or o.data is None:
            continue
        if not any(o.name.startswith(p) for p in FOOTPRINT_PREFIXES):
            continue
        mw = o.matrix_world
        vs = o.data.vertices
        for poly in o.data.polygons:
            wpts = [mw @ vs[vi].co for vi in poly.vertices]
            if len(wpts) < 3:
                continue
            nrm = (wpts[1] - wpts[0]).cross(wpts[2] - wpts[0])
            if nrm.z <= 0.0:
                continue
            pts2 = [(p.x, p.y) for p in wpts]
            xs = [p[0] for p in pts2]
            ys = [p[1] for p in pts2]
            m3_fp_polys.append((o.name, min(xs), max(xs), min(ys), max(ys), pts2))

    # Añadir polígono reserva_para_m4 de analisis_espacial_m3.json
    res_poly = m3_data.get("reserva_para_m4", {}).get("poligono_svbc_m", [])
    if res_poly:
        pts_r = [(float(p[0]), float(p[1])) for p in res_poly]
        xs = [p[0] for p in pts_r]
        ys = [p[1] for p in pts_r]
        m3_fp_polys.append(("reserva_para_m4", min(xs), max(xs), min(ys), max(ys), pts_r))

    def _hit_m3_fp(x: float, y: float, margin: float) -> str | None:
        for nm, x0, x1, y0, y1, poly in m3_fp_polys:
            if x < x0 - margin or x > x1 + margin or y < y0 - margin or y > y1 + margin:
                continue
            if _dist_poly(x, y, poly) <= margin:
                return nm
        return None

    # Podar vegetación M4 (< 2.5 m) y props M4 (< 2.0 m) dentro de la huella de M3 (GANA M3)
    m4_veg_removed: list[str] = []
    v_col = bpy.data.collections.get("M4_SVBC_Vegetacion_Entorno_IUAC")
    if v_col:
        for o in list(v_col.objects):
            x, y = float(o.matrix_world.translation.x), float(o.matrix_world.translation.y)
            if _hit_m3_fp(x, y, VEG_PRUNE_MARGIN) is not None:
                m4_veg_removed.append(o.name)
                _remove_obj(o)

    m4_prop_removed: list[str] = []
    d_col = bpy.data.collections.get("M4_SVBC_Detalles_Prioritarios")
    if d_col:
        for o in list(d_col.objects):
            if not o.name.startswith("M4_Prop_"):
                continue
            x, y = float(o.matrix_world.translation.x), float(o.matrix_world.translation.y)
            if _hit_m3_fp(x, y, PROP_PRUNE_MARGIN) is not None:
                m4_prop_removed.append(o.name)
                _remove_obj(o)

    # Podar scatter M3 suelto dentro de zonas protegidas de M4 (Terminal_2, HANAGARES_1/2, aduanaseniat, M4_Edif, pistas, aviones)
    def _build_xy_grid(obj_name: str, min_z: float | None = None) -> list[tuple[float, float]]:
        out: list[tuple[float, float]] = []
        ob = bpy.data.objects.get(obj_name)
        if ob and ob.type == "MESH" and ob.data:
            mw_o = ob.matrix_world
            seen: set[tuple[int, int]] = set()
            for v in ob.data.vertices:
                wp = mw_o @ v.co
                if min_z is not None and wp.z <= min_z:
                    continue
                cell = (int(math.floor(wp.x)), int(math.floor(wp.y)))
                if cell not in seen:
                    seen.add(cell)
                    out.append((float(wp.x), float(wp.y)))
        return out

    h1_grid = _build_xy_grid("HANAGARES_1", min_z=0.3)
    h2_grid = _build_xy_grid("HANAGARES_2", min_z=0.3)

    svbc_cfg = empalme["sistema_coordenadas_mapa_svbc"]
    olat, olon = float(svbc_cfg["origen"]["lat"]), float(svbc_cfg["origen"]["lon"])
    rwy_defs = []
    for rw in svbc_cfg["pistas"]:
        cx, cy = _latlon_to_xy(float(rw["lat"]), float(rw["lon"]), olat, olon)
        rad = math.radians(float(rw["hdg_deg"]))
        rwy_defs.append((cx, cy, math.sin(rad), math.cos(rad), float(rw["length_m"]) * 0.5 + 30.0, 26.0))

    protected_boxes: list[tuple[float, float, float, float, str]] = [
        (-116.0, 88.0, -110.0, 75.0, "Terminal_2_slot"),
    ]
    ad = bpy.data.objects.get("aduanaseniat")
    if ad and ad.type == "MESH":
        pts = [ad.matrix_world @ Vector(c) for c in ad.bound_box]
        protected_boxes.append((min(p.x for p in pts) - 2, max(p.x for p in pts) + 2, min(p.y for p in pts) - 2, max(p.y for p in pts) + 2, "aduanaseniat"))
    if d_col:
        for o in d_col.objects:
            if o.type == "MESH" and (o.name.startswith("M4_Edif_") or o.name.startswith("M4_Aircraft_")):
                pad = 1.5 if o.name.startswith("M4_Edif_") else 2.0
                pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
                protected_boxes.append((min(p.x for p in pts) - pad, max(p.x for p in pts) + pad, min(p.y for p in pts) - pad, max(p.y for p in pts) + pad, o.name))

    m3_scatter_removed: list[str] = []
    for o in list(m3_objs):
        oname = o.name
        if oname in removed_names or o.parent is not None:
            continue
        if not any(oname.startswith(p) for p in SCATTER_M3_PREFIXES):
            continue
        x, y = float(o.matrix_world.translation.x), float(o.matrix_world.translation.y)
        bad = False
        for x0, x1, y0, y1, _lbl in protected_boxes:
            if x0 <= x <= x1 and y0 <= y <= y1:
                bad = True
                break
        if not bad:
            for cx, cy, fx, fy, hl, hw in rwy_defs:
                dx, dy = x - cx, y - cy
                if abs(dx * fx + dy * fy) <= hl and abs(dx * fy - dy * fx) <= hw:
                    bad = True
                    break
        if not bad and h1_grid and any(math.hypot(x - hx, y - hy) < 2.2 for hx, hy in h1_grid):
            bad = True
        if not bad and h2_grid and any(math.hypot(x - hx, y - hy) < 2.2 for hx, hy in h2_grid):
            bad = True
        if bad:
            m3_scatter_removed.append(oname)
            removed_names.add(oname)
            _remove_obj(o)

    # Upgrade de fotorrealismo con modelos reales BlenderKit/Poly Haven y PBR 2K ambientCG
    m3_objs_active = [bpy.data.objects[nm] for nm in sorted(seen_objs - removed_names) if nm in bpy.data.objects]
    realism_info = enrich_int_b_realism(slot_m3, m3_objs_active)

    # Asegurar que el World/Sol de M4 sigan activos
    if m4_world_name and m4_world_name in bpy.data.worlds:
        scene.world = bpy.data.worlds[m4_world_name]
    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium Contrast"
    scene.view_settings.exposure = 0.0

    # Crear 6 cámaras QA dedicadas en INT_B_Camaras_QA
    cam_col = make_col("INT_B_Camaras_QA")
    cam_specs = [
        ("Cam_INTB_01_Cenital_Satelital_M3_M4", (245.0, 215.0, 520.0), (245.0, 215.0, 0.0), {"ortho_scale": 680.0}),
        ("Cam_INTB_02_Empalme_AvAeropuerto_H1", (278.0, 82.0, 46.0), (232.0, 240.0, 3.5), {"lens": 30.0}),
        ("Cam_INTB_03_MacroZona_Deportiva_y_SVBC", (405.0, 428.0, 62.0), (235.0, 248.0, 4.0), {"lens": 28.0}),
        ("Cam_INTB_04_Corredor_AvAeropuerto_NivelBajo", (302.0, 148.0, 10.5), (276.0, 265.0, 2.5), {"lens": 28.0}),
        ("Cam_INTB_05_Terminal2_SENIAT_H2_Integridad", (285.0, -300.0, 58.0), (75.0, -108.0, 5.0), {"lens": 30.0}),
        ("Cam_INTB_06_Distribuidor_Oeste_Empalme_T2", (196.0, -142.0, 34.0), (118.0, -16.0, 1.5), {"lens": 30.0}),
        ("Cam_INTB_07_Zona_Este_Aerocentro_Drapcom", (318.0, -2.0, 34.0), (475.0, 88.0, 6.0), {"lens": 28.0}),
        ("Cam_INTB_08_Zona_Este_Contenedores_Galponcitos", (345.0, 225.0, 42.0), (460.0, 325.0, 4.0), {"lens": 32.0}),
    ]
    created_cams: list[str] = []
    for cname, cloc, ctgt, ckw in cam_specs:
        co = _create_aimed_camera(cname, cam_col, cloc, ctgt, **ckw)
        created_cams.append(co.name)
    scene.camera = bpy.data.objects[created_cams[0]]

    # Higiene RAM sin degradar texturas ni geometría
    subsurf_capped = 0
    for o in bpy.data.objects:
        for mod in o.modifiers:
            if mod.type == "SUBSURF":
                if mod.levels > 1:
                    mod.levels = 1
                    subsurf_capped += 1
                if mod.render_levels > 1:
                    mod.render_levels = 1
                    subsurf_capped += 1

    # Empaquetar primero para poder calcular SHA-256 real sobre todas las texturas (M3 + M4)
    try:
        bpy.ops.file.pack_all()
    except RuntimeError as exc:
        print(f"[AVISO] pack_all omitió archivo no crítico: {exc}", file=sys.stderr)

    dedup_removed = _deduplicate_images_sha256()

    new_template_col_names = [c.name for c in new_template_cols]

    # Purgar huérfanos conservando colecciones plantilla referenciadas por instance_collection
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    # Doble verificación: ninguna colección plantilla ligada a scene.collection
    tpl_leaked = [c.name for c in scene.collection.children if "Tpl_" in c.name]

    broken_imgs = [
        im.name
        for im in bpy.data.images
        if im.source == "FILE" and im.packed_file is None and not im.has_data
    ]

    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND.resolve()), compress=True)
    size_bytes = OUT_BLEND.stat().st_size
    size_mb = size_bytes / (1024 * 1024)

    stats = {
        "blend_out": str(OUT_BLEND),
        "blend_size_bytes": size_bytes,
        "blend_size_mb": round(size_mb, 2),
        "blender_version": list(bpy.app.version),
        "transform_m3_to_svbc": {"x": svbc_x, "y": svbc_y, "delta_z": DELTA_Z_M3_TO_SVBC, "rot_z_deg": rot_z_deg},
        "anchor_checks": anchor_checks,
        "slot_m1_m2_objects": len(slot_m1m2.objects),
        "m3_kept_objects": len(list(slot_m3.all_objects)),
        "m3_excluded_removed_count": len(excluded_removed),
        "m3_fill_lights_moved": lights_moved,
        "m3_template_collections_preserved": sum(1 for nm in new_template_col_names if nm in bpy.data.collections),
        "m3_template_collections_leaked_to_scene": tpl_leaked,
        **vial_base_info,
        "skirts_clamped": skirts_clamped,
        **cal_info,
        "west_stub_clips": clip_report,
        "h1_fsx_strip_faces_removed": h1_strip_faces_removed,
        "m4_veg_removed_count": len(m4_veg_removed),
        "m4_veg_removed": m4_veg_removed,
        "m4_prop_removed_count": len(m4_prop_removed),
        "m4_prop_removed": m4_prop_removed,
        "m3_scatter_removed_count": len(m3_scatter_removed),
        "m3_scatter_removed": m3_scatter_removed,
        "subsurf_capped": subsurf_capped,
        "images_deduplicated_sha256": dedup_removed,
        "images_total": len(bpy.data.images),
        "images_packed": sum(1 for im in bpy.data.images if im.packed_file is not None),
        "images_broken": broken_imgs,
        "qa_cameras": created_cams,
        **realism_info,
    }
    OUT_STATS.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[INT_B OK] Guardado: {OUT_BLEND} ({size_mb:.2f} MB) | stats={OUT_STATS}")
    print(
        f"[INT_B OK] M3_kept={stats['m3_kept_objects']} excl={stats['m3_excluded_removed_count']} "
        f"M4_veg_rm={stats['m4_veg_removed_count']} M4_prop_rm={stats['m4_prop_removed_count']} "
        f"M3_sc_rm={stats['m3_scatter_removed_count']} imgs={stats['images_packed']}/{stats['images_total']} "
        f"dedup={dedup_removed} broken={len(broken_imgs)} tpl_leaked={tpl_leaked}"
    )


if __name__ == "__main__":
    main()
