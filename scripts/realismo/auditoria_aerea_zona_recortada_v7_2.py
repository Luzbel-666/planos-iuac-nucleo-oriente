#!/usr/bin/env python3
"""
scripts/realismo/auditoria_aerea_zona_recortada_v7_2.py

Auditoría aérea 3D y comparativa A/B 1:1 (Modelo vs. Google Satellite) para la
franja superior recortada de la toma `v7_2` (`C2_v7_2_aerea_golden_2k.png`).

Modos CLI:
  1. --mode blender-render --shot A1|A2|A3 --out-dir <dir> [--backend OPTIX|CUDA] [--tile-size N]
     Corre estrictamente en Blender >= 4.5.0 (4.5.9 LTS en Colab T4) con AgX,
     Cycles GPU (OPTIX/CUDA), OPENIMAGEDENOISE GPU, 128 spp y tex_limit=OFF.
     Solo lectura: nunca modifica ni guarda el archivo .blend.

  2. --mode build-ab --out-dir <dir> [--annotations-json <path>] [--skip-fetch]
     Descarga tiles Google Satellite (lyrs=s) y Hybrid (lyrs=y), reproyecta
     ENU -> WGS84 -> Web Mercator con precisión elipsoidal exacta (`iuac_core.geo`),
     y genera láminas A/B limpias, anotadas, split/zoom y visor HTML interactivo.
"""

from __future__ import annotations

import argparse
import base64
import concurrent.futures
import html
import io
import json
import math
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

# Garantizar importación de `scripts/iuac_core` tanto en el repo como en Colab
_THIS_FILE = Path(__file__).resolve()
for _cand_root in (
    _THIS_FILE.parents[2] if len(_THIS_FILE.parents) >= 3 else _THIS_FILE.parent,
    Path("/content/iuac_repo"),
    Path("/content"),
):
    if (_cand_root / "scripts" / "iuac_core" / "__init__.py").is_file():
        if str(_cand_root) not in sys.path:
            sys.path.insert(0, str(_cand_root))
        break
    if (_cand_root / "iuac_core" / "__init__.py").is_file():
        if str(_cand_root) not in sys.path:
            sys.path.insert(0, str(_cand_root))
        break

try:
    from scripts.iuac_core.geo import enu_to_wgs84, wgs84_to_enu_2d
    from scripts.iuac_core.paths import resolve_font
    from scripts.iuac_core.render_profile import apply_render_profile, verify_rendered_png
except ImportError:
    from iuac_core.geo import enu_to_wgs84, wgs84_to_enu_2d  # type: ignore[no-redef]
    from iuac_core.paths import resolve_font  # type: ignore[no-redef]
    from iuac_core.render_profile import apply_render_profile, verify_rendered_png  # type: ignore[no-redef]

# ---------------------------------------------------------------------------
# Constantes SSOT: cámara v7_2 y vistas de auditoría A1 / A2 / A3
# ---------------------------------------------------------------------------
V7_2_LOC: tuple[float, float, float] = (-95.0, 48.0, 44.0)
V7_2_TGT: tuple[float, float, float] = (75.0, -25.0, 6.0)
V7_2_LENS_MM: float = 26.0
V7_2_SENSOR_W_MM: float = 36.0
V7_2_ASPECT: float = 16.0 / 9.0
V7_2_CROP_U: tuple[float, float] = (0.0, 1.0)
V7_2_CROP_V: tuple[float, float] = (0.15, 0.3306)

SHOTS: dict[str, dict[str, Any]] = {
    "A1": {
        "file": "A1_modelo_cenital_2km.png",
        "kind": "ORTHO",
        "res": (2048, 2048),
        "bounds_enu": (150.0, 2150.0, -1450.0, 550.0),  # xmin, xmax, ymin, ymax
        "loc": (1150.0, -450.0, 1800.0),
        "ortho_scale": 2000.0,
        "clip_start": 1.0,
        "clip_end": 10000.0,
        "sun_elev_deg": 62.0,
        "sun_az_deg": 135.0,
        "sat_zoom": 17,
        "sat_file": "B1_satelite_google_2km_z17.png",
        "hyb_file": "B1_hybrid_ref_2km.png",
    },
    "A2": {
        "file": "A2_modelo_cenital_8km.png",
        "kind": "ORTHO",
        "res": (2048, 2048),
        "bounds_enu": (0.0, 8000.0, -5500.0, 2500.0),
        "loc": (4000.0, -1500.0, 4500.0),
        "ortho_scale": 8000.0,
        "clip_start": 10.0,
        "clip_end": 25000.0,
        "sun_elev_deg": 62.0,
        "sun_az_deg": 135.0,
        "sat_zoom": 15,
        "sat_file": "B2_satelite_google_8km_z15.png",
        "hyb_file": "B2_hybrid_ref_8km.png",
    },
    "A3": {
        "file": "A3_modelo_oblicua_aerea.png",
        "kind": "PERSP",
        "res": (1920, 1080),
        "loc": (180.0, -60.0, 260.0),
        "tgt": (1150.0, -475.0, 0.0),
        "lens_mm": 26.0,
        "sensor_w_mm": 36.0,
        "clip_start": 1.0,
        "clip_end": 45000.0,
        "sun_elev_deg": 38.0,
        "sun_az_deg": 120.0,
    },
}

UA_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; IUAC-SVBC-Audit/1.0)"}

EXCLUDED_VL_COLS = (
    "SEC_02_Interiores_IUAC",
    "SEC_04B_Comedor_Interior",
    "SEC_09_Plantillas_Tecnicas_Ocultas",
    "Realismo_Volumetria_Hero",
    "Realismo_Cloud_Gobo",
)
PRUNE_ONLY_COLS = ("SEC_02_Interiores_IUAC", "SEC_04B_Comedor_Interior")

SVBC_TERRENO_X_MAX = 2201.2
SVBC_TERRENO_BOUNDS = (-3217.4, 2201.2, -2818.4, 2565.1)

SEVERITY_COLORS: dict[str, tuple[int, int, int]] = {
    "CRITICA": (239, 68, 68),
    "ALTA": (249, 115, 22),
    "MEDIA": (250, 204, 21),
    "BAJA": (56, 189, 248),
}


# ---------------------------------------------------------------------------
# Utilidades comunes de geometría v7_2 y Web Mercator
# ---------------------------------------------------------------------------
def _v7_2_basis() -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
    def sub(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
        return (a[0] - b[0], a[1] - b[1], a[2] - b[2])

    def cross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
        return (
            a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0],
        )

    def norm(a: tuple[float, float, float]) -> tuple[float, float, float]:
        m = math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
        return (a[0] / m, a[1] / m, a[2] / m)

    fwd = norm(sub(V7_2_TGT, V7_2_LOC))
    right = norm(cross(fwd, (0.0, 0.0, 1.0)))
    up = norm(cross(right, fwd))
    return fwd, right, up


def v7_2_ray_dir(u: float, v: float) -> tuple[float, float, float]:
    fwd, right, up = _v7_2_basis()
    sensor_h = V7_2_SENSOR_W_MM / V7_2_ASPECT
    sx = (u - 0.5) * V7_2_SENSOR_W_MM
    sy = (0.5 - v) * sensor_h
    dx = fwd[0] * V7_2_LENS_MM + right[0] * sx + up[0] * sy
    dy = fwd[1] * V7_2_LENS_MM + right[1] * sx + up[1] * sy
    dz = fwd[2] * V7_2_LENS_MM + right[2] * sx + up[2] * sy
    m = math.sqrt(dx * dx + dy * dy + dz * dz)
    return (dx / m, dy / m, dz / m)


def v7_2_ground_hit(u: float, v: float, z: float = 0.0) -> tuple[float, float] | None:
    d = v7_2_ray_dir(u, v)
    if d[2] >= -1e-6:
        return None
    t = (z - V7_2_LOC[2]) / d[2]
    return (V7_2_LOC[0] + t * d[0], V7_2_LOC[1] + t * d[1])


def v7_2_frustum_wedge_enu(max_dist_m: float = 12000.0, samples: int = 32) -> list[tuple[float, float]]:
    """Polígono ENU aproximado de la zona recortada v7_2 (arco cercano v=0.3306 hasta max_dist_m)."""
    pts: list[tuple[float, float]] = []
    v_bot = V7_2_CROP_V[1]
    for i in range(samples + 1):
        u = V7_2_CROP_U[0] + (V7_2_CROP_U[1] - V7_2_CROP_U[0]) * (i / samples)
        hit = v7_2_ground_hit(u, v_bot, 0.0)
        if hit is not None:
            pts.append(hit)
    # Borde derecho hacia lejos (dirección horizontal del rayo u=1.0 en v_bot)
    d_right = v7_2_ray_dir(V7_2_CROP_U[1], v_bot)
    mr = math.hypot(d_right[0], d_right[1])
    pts.append((V7_2_LOC[0] + max_dist_m * d_right[0] / mr, V7_2_LOC[1] + max_dist_m * d_right[1] / mr))
    # Borde izquierdo hacia lejos
    d_left = v7_2_ray_dir(V7_2_CROP_U[0], v_bot)
    ml = math.hypot(d_left[0], d_left[1])
    pts.append((V7_2_LOC[0] + max_dist_m * d_left[0] / ml, V7_2_LOC[1] + max_dist_m * d_left[1] / ml))
    return pts


def _v7_2_az_limits() -> tuple[float, float]:
    """Ángulos polares ENU (radianes desde +E CCW) para los bordes izquierdo y derecho."""
    v_bot = V7_2_CROP_V[1]
    dl = v7_2_ray_dir(V7_2_CROP_U[0], v_bot)
    dr = v7_2_ray_dir(V7_2_CROP_U[1], v_bot)
    return math.atan2(dl[1], dl[0]), math.atan2(dr[1], dr[0])


def latlon_to_tile_f(lat_deg: float, lon_deg: float, zoom: int) -> tuple[float, float]:
    n = 2.0 ** zoom
    tx = (lon_deg + 180.0) / 360.0 * n
    lr = math.radians(max(-85.05112878, min(85.05112878, lat_deg)))
    ty = (1.0 - math.log(math.tan(lr) + 1.0 / math.cos(lr)) / math.pi) / 2.0 * n
    return tx, ty


# ---------------------------------------------------------------------------
# MODO 1: Render headless en Blender 4.5.9 LTS + AgX + Cycles GPU + OIDN
# ---------------------------------------------------------------------------
def _read_linux_proc_mem() -> dict[str, float]:
    out: dict[str, float] = {}
    status = Path("/proc/self/status")
    if not status.is_file():
        return out
    try:
        for line in status.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith(("VmHWM:", "VmRSS:")):
                parts = line.split()
                if len(parts) >= 2:
                    key = parts[0].rstrip(":")
                    out[key] = round(int(parts[1]) / 1024.0, 1)
    except OSError:
        pass
    return out


def _collect_col_tree_objs(col: Any, acc: set[Any]) -> None:
    for obj in col.objects:
        acc.add(obj)
    for child in col.children:
        _collect_col_tree_objs(child, acc)


def _find_layer_col(lc: Any, target_name: str) -> Any | None:
    if lc.collection.name == target_name:
        return lc
    for child in lc.children:
        found = _find_layer_col(child, target_name)
        if found is not None:
            return found
    return None


def _collect_gn_and_instance_refs(bpy: Any, root_objs: set[Any]) -> set[Any]:
    """Recoge cualquier objeto/colección referenciado por instancias o Geometry Nodes."""
    keep: set[Any] = set()
    visited_ng: set[Any] = set()
    visited_cols: set[Any] = set()
    stack_cols: list[Any] = []

    def walk_ng(ng: Any) -> None:
        if ng is None or ng in visited_ng:
            return
        visited_ng.add(ng)
        for node in getattr(ng, "nodes", ()):
            ntype = getattr(node, "type", "")
            if ntype == "OBJECT_INFO":
                ob = node.inputs["Object"].default_value if "Object" in node.inputs else None
                if ob is not None:
                    keep.add(ob)
            elif ntype == "COLLECTION_INFO":
                c = node.inputs["Collection"].default_value if "Collection" in node.inputs else None
                if c is not None and c not in visited_cols:
                    visited_cols.add(c)
                    stack_cols.append(c)
            elif ntype == "GROUP" and getattr(node, "node_tree", None) is not None:
                walk_ng(node.node_tree)

    for ob in root_objs:
        if getattr(ob, "instance_collection", None) is not None:
            ic = ob.instance_collection
            if ic not in visited_cols:
                visited_cols.add(ic)
                stack_cols.append(ic)
        for mod in getattr(ob, "modifiers", ()):
            if getattr(mod, "type", "") == "NODES" and getattr(mod, "node_group", None) is not None:
                walk_ng(mod.node_group)

    while stack_cols:
        col = stack_cols.pop()
        for ob in col.objects:
            keep.add(ob)
            if getattr(ob, "instance_collection", None) is not None:
                ic = ob.instance_collection
                if ic not in visited_cols:
                    visited_cols.add(ic)
                    stack_cols.append(ic)
            for mod in getattr(ob, "modifiers", ()):
                if getattr(mod, "type", "") == "NODES" and getattr(mod, "node_group", None) is not None:
                    walk_ng(mod.node_group)
        for child in col.children:
            if child not in visited_cols:
                visited_cols.add(child)
                stack_cols.append(child)
    return keep


def _safe_prune_interiors(bpy: Any, target_vl: Any) -> dict[str, int]:
    """Poda segura en memoria solo de SEC_02 y SEC_04B no referenciados externamente."""
    prune_candidates: set[Any] = set()
    for cname in PRUNE_ONLY_COLS:
        col = bpy.data.collections.get(cname)
        if col is not None:
            _collect_col_tree_objs(col, prune_candidates)

    if not prune_candidates:
        return {"candidates": 0, "pruned": 0, "kept_refs": 0}

    external_objs = {ob for ob in bpy.data.objects if ob not in prune_candidates}
    ext_refs = _collect_gn_and_instance_refs(bpy, external_objs)
    # Proteger padres de objetos externos
    protected: set[Any] = set(ext_refs)
    for ob in external_objs:
        p = ob.parent
        while p is not None:
            protected.add(p)
            p = p.parent
    protected.add(bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root"))
    protected.add(bpy.data.objects.get("Sol_SVBC_Barcelona"))
    protected.discard(None)

    to_remove = [ob for ob in prune_candidates if ob not in protected]
    removed = 0
    for ob in to_remove:
        try:
            bpy.data.objects.remove(ob, do_unlink=True)
            removed += 1
        except Exception:
            pass

    return {
        "candidates": len(prune_candidates),
        "pruned": removed,
        "kept_refs": len(prune_candidates & protected),
    }


def _disable_world_volume(world: Any) -> bool:
    if world is None or not world.use_nodes or world.node_tree is None:
        return False
    nt = world.node_tree
    removed = False
    for node in nt.nodes:
        if node.type == "OUTPUT_WORLD":
            vol_sock = node.inputs.get("Volume")
            if vol_sock is not None and vol_sock.is_linked:
                for lnk in list(vol_sock.links):
                    nt.links.remove(lnk)
                    removed = True
    return removed


def _aim_sun(sun_obj: Any, elev_deg: float, az_deg: float) -> None:
    """Orienta un objeto SUN desde dirección celeste `(elev_deg, az_deg)` (0°=N, 90°=E)."""
    from mathutils import Vector

    el = math.radians(elev_deg)
    az = math.radians(az_deg)
    sun_from = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
    ray_dir = (-sun_from).normalized()
    sun_obj.rotation_euler = ray_dir.to_track_quat("-Z", "Y").to_euler()


def _create_camera(bpy: Any, scene: Any, cfg: dict[str, Any], shot_id: str) -> Any:
    from mathutils import Vector

    cam_data = bpy.data.cameras.new(f"CAM_AUDIT_{shot_id}")
    cam_obj = bpy.data.objects.new(f"CAM_AUDIT_{shot_id}", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = Vector(cfg["loc"])
    cam_data.clip_start = float(cfg["clip_start"])
    cam_data.clip_end = float(cfg["clip_end"])

    if cfg["kind"] == "ORTHO":
        cam_data.type = "ORTHO"
        cam_data.ortho_scale = float(cfg["ortho_scale"])
        cam_obj.rotation_euler = (0.0, 0.0, 0.0)
    else:
        cam_data.type = "PERSP"
        cam_data.lens = float(cfg["lens_mm"])
        cam_data.sensor_width = float(cfg["sensor_w_mm"])
        cam_data.sensor_fit = "HORIZONTAL"
        direction = Vector(cfg["tgt"]) - Vector(cfg["loc"])
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    scene.camera = cam_obj
    return cam_obj


def run_blender_render(args: argparse.Namespace) -> int:
    import bpy

    app_ver = tuple(bpy.app.version)
    if app_ver < (4, 5, 0):
        raise RuntimeError(
            f"Regla inviolable: Blender >= 4.5.0 requerido para render con AgX (detectado {bpy.app.version_string})."
        )

    shot_id = args.shot.upper()
    if shot_id not in SHOTS:
        raise ValueError(f"Shot inválido {shot_id!r}. Válidos: {list(SHOTS.keys())}")
    cfg = SHOTS[shot_id]
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_png = out_dir / cfg["file"]
    out_meta = out_dir / f"render_meta_{shot_id}.json"

    t0 = time.perf_counter()
    scene = bpy.context.scene

    # Activar exclusivamente View Layer exterior sin interiores ni volumetría
    target_vl = scene.view_layers.get("VL_Exterior_Aereo_50km")
    if target_vl is None:
        raise RuntimeError("No existe el View Layer 'VL_Exterior_Aereo_50km' en el .blend.")
    for vl in scene.view_layers:
        vl.use = (vl == target_vl)
    assert sum(1 for vl in scene.view_layers if vl.use) == 1, "Debe haber exactamente 1 ViewLayer activo."
    bpy.context.window.view_layer = target_vl

    for cname in EXCLUDED_VL_COLS:
        lc = _find_layer_col(target_vl.layer_collection, cname)
        if lc is not None:
            lc.exclude = True
        col = bpy.data.collections.get(cname)
        if col is not None and cname in ("Realismo_Volumetria_Hero", "Realismo_Cloud_Gobo"):
            col.hide_render = True

    prune_stats = _safe_prune_interiors(bpy, target_vl)

    # Liberar datablocks huérfanos y memoria nativa tras podar interiores
    try:
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    except Exception:
        pass
    import ctypes
    import gc
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass

    # Desactivar Mist / compositor y volumen del World para nitidez de auditoría
    scene.use_nodes = False
    daylight_world = bpy.data.worlds.get("SVBC_Daylight_World")
    if daylight_world is not None:
        scene.world = daylight_world
    vol_removed = _disable_world_volume(scene.world)
    if scene.world is not None and hasattr(scene.world, "cycles"):
        if hasattr(scene.world.cycles, "sampling_method"):
            scene.world.cycles.sampling_method = "MANUAL"
        if hasattr(scene.world.cycles, "sample_map_resolution"):
            scene.world.cycles.sample_map_resolution = 2048

    sun_obj = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun_obj is not None and sun_obj.type == "LIGHT":
        _aim_sun(sun_obj, float(cfg["sun_elev_deg"]), float(cfg["sun_az_deg"]))

    # Asegurar cámara y render profile obligatorio
    _create_camera(bpy, scene, cfg, shot_id)
    res_x, res_y = cfg["res"]
    profile_info = apply_render_profile(
        bpy,
        scene,
        preset="HERO_4K_STILL",
        zone_type="exterior",
        samples=128,
        adaptive_threshold=0.01,
        adaptive_min_samples=32,
        res_x=res_x,
        res_y=res_y,
        res_percent=100,
        texture_limit="OFF",
        tile_size=args.tile_size if args.tile_size and args.tile_size > 0 else None,
        simplify_subdiv=0,
        view_transform="AgX",
        look="AgX - Medium High Contrast",
        exposure=0.0,
        gamma=1.0,
        preferred_backend=args.backend,
        require_b45_agx=True,
        require_gpu=True,
    )

    if scene.view_settings.view_transform != "AgX":
        raise RuntimeError(
            f"Abortando: view_transform={scene.view_settings.view_transform!r} (se exige 'AgX')."
        )

    # Salida PNG RGB 8-bit
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.filepath = str(out_png)
    scene.render.film_transparent = False
    scene.render.use_persistent_data = False

    # Contar imágenes faltantes en disco
    missing_imgs = [
        img.filepath
        for img in bpy.data.images
        if img.source == "FILE" and not img.packed_file and not os.path.isfile(bpy.path.abspath(img.filepath))
    ]

    print(
        f"[AUDIT_RENDER] shot={shot_id} res={res_x}x{res_y} blender={bpy.app.version_string} "
        f"backend={profile_info['backend']} denoiser={profile_info['denoiser']} "
        f"vt={profile_info['view_transform']} spp={profile_info['samples']} "
        f"prune={prune_stats} vol_removed={vol_removed} missing_imgs={len(missing_imgs)}",
        flush=True,
    )

    bpy.ops.render.render(write_still=True)

    elapsed = time.perf_counter() - t0
    mem = _read_linux_proc_mem()
    meta = {
        "shot": shot_id,
        "file": out_png.name,
        "path": str(out_png),
        "size_bytes": out_png.stat().st_size if out_png.is_file() else 0,
        "blender_version": bpy.app.version_string,
        "view_layer": target_vl.name,
        "res": [res_x, res_y],
        "camera": {
            "kind": cfg["kind"],
            "loc": list(cfg["loc"]),
            "tgt": list(cfg["tgt"]) if "tgt" in cfg else None,
            "ortho_scale": cfg.get("ortho_scale"),
            "bounds_enu": list(cfg["bounds_enu"]) if "bounds_enu" in cfg else None,
        },
        "sun": {"elev_deg": cfg["sun_elev_deg"], "az_deg": cfg["sun_az_deg"]},
        "world": scene.world.name if scene.world else None,
        "world_volume_removed": vol_removed,
        "compositor_use_nodes": scene.use_nodes,
        "prune_stats": prune_stats,
        "missing_images_count": len(missing_imgs),
        "missing_images_sample": missing_imgs[:10],
        "profile": profile_info,
        "proc_mem_mb": mem,
        "elapsed_s": round(elapsed, 2),
        "blend_saved": False,
    }
    out_meta.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[AUDIT_RENDER OK] {out_png.name} ({meta['size_bytes']/1024:.1f} KB) in {elapsed:.1f}s mem={mem}", flush=True)
    return 0


# ---------------------------------------------------------------------------
# MODO 2: Descarga satelital + Reproyección ENU exacta + Láminas A/B + HTML
# ---------------------------------------------------------------------------
def _fetch_tile(url: str, cache_path: Path, retries: int = 3) -> bytes:
    if cache_path.is_file() and cache_path.stat().st_size > 200:
        return cache_path.read_bytes()
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA_HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
                if len(data) < 200:
                    raise RuntimeError(f"Tile demasiado pequeño ({len(data)} bytes)")
                cache_path.write_bytes(data)
                return data
        except Exception as exc:
            last_err = exc
            time.sleep(0.6 * (attempt + 1))
    raise RuntimeError(f"Falló descarga de tile {url}: {last_err}")


def fetch_and_reproject_google_enu(
    bounds_enu: tuple[float, float, float, float],
    zoom: int,
    out_size: int,
    lyrs: str,
    out_path: Path,
    cache_dir: Path,
    *,
    skip_fetch: bool = False,
) -> Path:
    """Descarga mosaico Google (`s` o `y`) y lo reproyecta exactamente a una malla ENU."""
    import numpy as np
    from PIL import Image

    if skip_fetch and out_path.is_file() and out_path.stat().st_size > 10_000:
        print(f"[SAT] Reutilizando {out_path.name}", flush=True)
        return out_path

    xmin, xmax, ymin, ymax = bounds_enu
    # Determinar envolvente de tiles usando las 4 esquinas ENU exactas
    corners_ll = [
        enu_to_wgs84(xmin, ymin, 0.0),
        enu_to_wgs84(xmax, ymin, 0.0),
        enu_to_wgs84(xmin, ymax, 0.0),
        enu_to_wgs84(xmax, ymax, 0.0),
    ]
    tiles_f = [latlon_to_tile_f(lat, lon, zoom) for lat, lon, _h in corners_ll]
    tx0_f = min(t[0] for t in tiles_f)
    tx1_f = max(t[0] for t in tiles_f)
    ty0_f = min(t[1] for t in tiles_f)
    ty1_f = max(t[1] for t in tiles_f)

    ix0, ix1 = int(math.floor(tx0_f)), int(math.floor(tx1_f))
    iy0, iy1 = int(math.floor(ty0_f)), int(math.floor(ty1_f))
    ntx = ix1 - ix0 + 1
    nty = iy1 - iy0 + 1
    tasks = [(tx, ty) for ty in range(iy0, iy1 + 1) for tx in range(ix0, ix1 + 1)]
    print(f"[SAT] lyrs={lyrs} z={zoom} bounds={bounds_enu} tiles={len(tasks)} ({ntx}x{nty})", flush=True)

    sub_cache = cache_dir / f"google_{lyrs}_z{zoom}"
    mosaic = Image.new("RGB", (ntx * 256, nty * 256))

    def _job(pair: tuple[int, int]) -> tuple[int, int, bytes]:
        tx, ty = pair
        url = f"https://mt1.google.com/vt/lyrs={lyrs}&x={tx}&y={ty}&z={zoom}"
        cp = sub_cache / f"{tx}_{ty}.img"
        return tx, ty, _fetch_tile(url, cp)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for tx, ty, raw in ex.map(_job, tasks):
            with Image.open(io.BytesIO(raw)) as tile:
                mosaic.paste(tile.convert("RGB"), ((tx - ix0) * 256, (ty - iy0) * 256))

    mosaic_arr = np.asarray(mosaic, dtype=np.float32)
    mh, mw = mosaic_arr.shape[:2]

    # Rejilla geodésica 65x65 exacta ENU -> WGS84 -> píxel Mercator
    gn = 65
    gx = np.linspace(xmin, xmax, gn)
    gy = np.linspace(ymax, ymin, gn)  # fila 0 = Norte (ymax)
    src_px = np.empty((gn, gn), dtype=np.float64)
    src_py = np.empty((gn, gn), dtype=np.float64)
    for r_i, y_val in enumerate(gy):
        for c_i, x_val in enumerate(gx):
            lat, lon, _h = enu_to_wgs84(float(x_val), float(y_val), 0.0)
            tx_f, ty_f = latlon_to_tile_f(lat, lon, zoom)
            src_px[r_i, c_i] = (tx_f - ix0) * 256.0
            src_py[r_i, c_i] = (ty_f - iy0) * 256.0

    # Interpolación bilineal de la malla de control 65x65 a out_size x out_size
    u = (np.arange(out_size, dtype=np.float64) + 0.5) / out_size * (gn - 1)
    v = (np.arange(out_size, dtype=np.float64) + 0.5) / out_size * (gn - 1)
    u0 = np.clip(np.floor(u).astype(np.int32), 0, gn - 2)
    v0 = np.clip(np.floor(v).astype(np.int32), 0, gn - 2)
    fu = (u - u0)[None, :]
    fv = (v - v0)[:, None]

    map_x = (
        src_px[v0[:, None], u0[None, :]] * (1.0 - fu) * (1.0 - fv)
        + src_px[v0[:, None], u0[None, :] + 1] * fu * (1.0 - fv)
        + src_px[v0[:, None] + 1, u0[None, :]] * (1.0 - fu) * fv
        + src_px[v0[:, None] + 1, u0[None, :] + 1] * fu * fv
    )
    map_y = (
        src_py[v0[:, None], u0[None, :]] * (1.0 - fu) * (1.0 - fv)
        + src_py[v0[:, None], u0[None, :] + 1] * fu * (1.0 - fv)
        + src_py[v0[:, None] + 1, u0[None, :]] * (1.0 - fu) * fv
        + src_py[v0[:, None] + 1, u0[None, :] + 1] * fu * fv
    )

    # Muestreo bilineal en el mosaico
    mx = np.clip(map_x, 0.0, mw - 1.001)
    my = np.clip(map_y, 0.0, mh - 1.001)
    x0 = mx.astype(np.int32)
    y0 = my.astype(np.int32)
    fx = (mx - x0)[:, :, None]
    fy = (my - y0)[:, :, None]

    c00 = mosaic_arr[y0, x0]
    c10 = mosaic_arr[y0, x0 + 1]
    c01 = mosaic_arr[y0 + 1, x0]
    c11 = mosaic_arr[y0 + 1, x0 + 1]
    out_arr = (
        c00 * (1.0 - fx) * (1.0 - fy)
        + c10 * fx * (1.0 - fy)
        + c01 * (1.0 - fx) * fy
        + c11 * fx * fy
    )
    out_img = Image.fromarray(np.clip(np.rint(out_arr), 0, 255).astype(np.uint8), mode="RGB")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_img.save(out_path, format="PNG")
    print(f"[SAT OK] {out_path.name} ({out_size}x{out_size})", flush=True)
    return out_path


def _load_pil_font(size: int, bold: bool = True):
    from PIL import ImageFont

    prefs = ("arialbd.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf") if bold else (
        "arial.ttf", "LiberationSans-Regular.ttf", "DejaVuSans.ttf"
    )
    fp = resolve_font(prefs)
    if fp is not None:
        try:
            return ImageFont.truetype(str(fp), size)
        except Exception:
            pass
    return ImageFont.load_default()


def _enu_to_px(x: float, y: float, bounds: tuple[float, float, float, float], panel_size: int) -> tuple[float, float]:
    xmin, xmax, ymin, ymax = bounds
    px = (x - xmin) / (xmax - xmin) * panel_size
    py = (ymax - y) / (ymax - ymin) * panel_size
    return px, py


def _draw_dashed_line(draw: Any, p0: tuple[float, float], p1: tuple[float, float], fill: tuple[int, int, int, int], width: int = 3, dash: int = 16, gap: int = 10) -> None:
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return
    ux, uy = dx / dist, dy / dist
    pos = 0.0
    while pos < dist:
        end = min(dist, pos + dash)
        draw.line(
            [(p0[0] + ux * pos, p0[1] + uy * pos), (p0[0] + ux * end, p0[1] + uy * end)],
            fill=fill,
            width=width,
        )
        pos += dash + gap


def _draw_panel_overlays(
    img: Any,
    bounds: tuple[float, float, float, float],
    *,
    grid_step_m: float,
    arc_radii_m: list[float],
    scale_bar_m: float,
    show_svbc_border: bool = False,
    annotations: list[dict[str, Any]] | None = None,
    draw_labels: bool = True,
) -> Any:
    """Dibuja cuadrícula ENU, cuña frustum v7_2, arcos de distancia, Norte, escala y pines."""
    from PIL import Image, ImageDraw

    size = img.size[0]
    base = img.convert("RGBA")
    ov = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    f_small = _load_pil_font(max(13, int(size * 0.0115)), bold=True)
    f_tiny = _load_pil_font(max(11, int(size * 0.0095)), bold=False)

    xmin, xmax, ymin, ymax = bounds
    # Cuadrícula ENU sutil
    gx0 = math.ceil(xmin / grid_step_m) * grid_step_m
    gx = gx0
    while gx <= xmax:
        px, _ = _enu_to_px(gx, ymin, bounds, size)
        d.line([(px, 0), (px, size)], fill=(255, 255, 255, 48), width=1)
        d.text((px + 4, size - 22), f"X={int(gx)}", fill=(240, 248, 255, 195), font=f_tiny)
        gx += grid_step_m

    gy0 = math.ceil(ymin / grid_step_m) * grid_step_m
    gy = gy0
    while gy <= ymax:
        _, py = _enu_to_px(xmin, gy, bounds, size)
        d.line([(0, py), (size, py)], fill=(255, 255, 255, 48), width=1)
        d.text((6, py + 3), f"Y={int(gy)}", fill=(240, 248, 255, 195), font=f_tiny)
        gy += grid_step_m

    # Borde SVBC_Terreno_Satelital en vista macro 8km
    if show_svbc_border:
        bx, _ = _enu_to_px(SVBC_TERRENO_X_MAX, ymin, bounds, size)
        if 0 <= bx <= size:
            _draw_dashed_line(d, (bx, 0), (bx, size), (250, 204, 21, 210), width=3, dash=18, gap=10)
            d.rectangle([bx + 6, 62, bx + 286, 86], fill=(15, 23, 42, 205))
            d.text((bx + 12, 66), "Borde SVBC_Terreno_Satelital (X=2201 m)", fill=(250, 204, 21, 255), font=f_tiny)

    # Cuña exacta de la zona recortada v7_2
    wedge_enu = v7_2_frustum_wedge_enu(max_dist_m=15000.0, samples=32)
    wedge_px = [_enu_to_px(x, y, bounds, size) for x, y in wedge_enu]
    d.polygon(wedge_px, fill=(34, 211, 238, 22))
    for i in range(len(wedge_px)):
        p0 = wedge_px[i]
        p1 = wedge_px[(i + 1) % len(wedge_px)]
        _draw_dashed_line(d, p0, p1, (34, 211, 238, 225), width=3, dash=16, gap=9)

    # Arcos de distancia desde cámara v7_2 dentro de la cuña
    a_left, a_right = _v7_2_az_limits()
    a_lo, a_hi = min(a_left, a_right), max(a_left, a_right)
    cx_cam, cy_cam = V7_2_LOC[0], V7_2_LOC[1]
    for rad in arc_radii_m:
        arc_pts = []
        steps = 40
        for i in range(steps + 1):
            ang = a_lo + (a_hi - a_lo) * (i / steps)
            arc_pts.append(_enu_to_px(cx_cam + rad * math.cos(ang), cy_cam + rad * math.sin(ang), bounds, size))
        for i in range(len(arc_pts) - 1):
            if i % 2 == 0:
                d.line([arc_pts[i], arc_pts[i + 1]], fill=(103, 232, 249, 165), width=2)
        mid_ang = 0.5 * (a_lo + a_hi)
        lx, ly = _enu_to_px(cx_cam + rad * math.cos(mid_ang), cy_cam + rad * math.sin(mid_ang), bounds, size)
        if 10 < lx < size - 80 and 10 < ly < size - 30:
            lbl = f"{rad/1000:.0f} km" if rad >= 1000 and rad % 1000 == 0 else (f"{rad/1000:.1f} km" if rad >= 1000 else f"{int(rad)} m")
            d.rectangle([lx - 4, ly - 10, lx + 58, ly + 10], fill=(8, 20, 34, 185))
            d.text((lx + 2, ly - 8), lbl, fill=(165, 243, 252, 255), font=f_tiny)

    # Anotaciones / Pines de discrepancias (mismas coordenadas ENU en A y B)
    if annotations:
        used_boxes: list[tuple[float, float, float, float]] = []
        for idx, ann in enumerate(annotations):
            if "x" not in ann or "y" not in ann:
                continue
            ax, ay = float(ann["x"]), float(ann["y"])
            px, py = _enu_to_px(ax, ay, bounds, size)
            if not (-20 <= px <= size + 20 and -20 <= py <= size + 20):
                continue
            sev = str(ann.get("severity", "MEDIA")).upper()
            rgb = SEVERITY_COLORS.get(sev, (250, 204, 21))
            aid = str(ann.get("id", f"D{idx+1:02d}"))

            # Opcional: contorno/radio o rectángulo
            if "bbox_enu" in ann and len(ann["bbox_enu"]) == 4:
                bx0, bx1, by0, by1 = ann["bbox_enu"]
                p_tl = _enu_to_px(bx0, by1, bounds, size)
                p_br = _enu_to_px(bx1, by0, bounds, size)
                d.rectangle([p_tl, p_br], outline=(*rgb, 215), width=3)

            r_pin = max(13, int(size * 0.011))
            d.ellipse([px - r_pin - 2, py - r_pin - 2, px + r_pin + 2, py + r_pin + 2], fill=(10, 14, 24, 235))
            d.ellipse([px - r_pin, py - r_pin, px + r_pin, py + r_pin], fill=(*rgb, 245))
            tw = d.textlength(aid, font=f_tiny)
            d.text((px - tw * 0.5, py - 6), aid, fill=(10, 14, 24, 255), font=f_tiny)

            if draw_labels and ann.get("short_label"):
                txt = str(ann["short_label"])
                lw = d.textlength(txt, font=f_tiny) + 12
                lh = 20
                ox = float(ann.get("label_dx", 18))
                oy = float(ann.get("label_dy", -22))
                lx = max(6, min(size - lw - 6, px + ox))
                ly = max(56, min(size - lh - 46, py + oy))
                # Pequeño anti-colisión vertical
                for _ in range(8):
                    box = (lx, ly, lx + lw, ly + lh)
                    clash = any(not (box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3]) for b in used_boxes)
                    if not clash:
                        used_boxes.append(box)
                        break
                    ly = max(56, min(size - lh - 46, ly + (24 if ly < size * 0.7 else -24)))
                d.line([(px, py), (lx + lw * 0.5, ly + lh * 0.5)], fill=(*rgb, 180), width=2)
                d.rectangle([lx, ly, lx + lw, ly + lh], fill=(10, 16, 28, 222), outline=(*rgb, 200), width=1)
                d.text((lx + 6, ly + 3), txt, fill=(248, 250, 252, 255), font=f_tiny)

    # Flecha Norte (arriba a la derecha)
    nx, ny = size - 54, 70
    d.ellipse([nx - 28, ny - 28, nx + 28, ny + 28], fill=(10, 16, 28, 200), outline=(226, 232, 240, 200), width=2)
    d.polygon([(nx, ny - 20), (nx - 9, ny + 10), (nx, ny + 4), (nx + 9, ny + 10)], fill=(248, 250, 252, 245))
    d.text((nx - 5, ny + 8), "N", fill=(34, 211, 238, 255), font=f_small)

    # Barra de escala gráfica (abajo a la izquierda)
    px_per_m = size / (xmax - xmin)
    bar_px = scale_bar_m * px_per_m
    sx0, sy0 = 28, size - 52
    d.rectangle([sx0 - 10, sy0 - 24, sx0 + bar_px + 20, sy0 + 18], fill=(10, 16, 28, 210))
    d.line([(sx0, sy0), (sx0 + bar_px, sy0)], fill=(248, 250, 252, 255), width=4)
    d.line([(sx0, sy0 - 7), (sx0, sy0 + 7)], fill=(248, 250, 252, 255), width=3)
    d.line([(sx0 + bar_px, sy0 - 7), (sx0 + bar_px, sy0 + 7)], fill=(248, 250, 252, 255), width=3)
    slbl = f"{int(scale_bar_m/1000)} km" if scale_bar_m >= 1000 and scale_bar_m % 1000 == 0 else f"{int(scale_bar_m)} m"
    d.text((sx0, sy0 - 21), slbl, fill=(248, 250, 252, 255), font=f_tiny)

    return Image.alpha_composite(base, ov).convert("RGB")


def _compose_side_by_side(
    img_a: Any,
    img_b: Any,
    title: str,
    subtitle: str,
    label_a: str,
    label_b: str,
    out_path: Path,
    panel_px: int = 1600,
) -> None:
    from PIL import Image, ImageDraw

    pa = img_a.resize((panel_px, panel_px), Image.Resampling.LANCZOS)
    pb = img_b.resize((panel_px, panel_px), Image.Resampling.LANCZOS)
    pad, header_h, sub_h = 18, 86, 36
    w = panel_px * 2 + pad * 3
    h = header_h + sub_h + panel_px + pad
    canvas = Image.new("RGB", (w, h), (11, 17, 29))
    draw = ImageDraw.Draw(canvas)

    f_title = _load_pil_font(30, bold=True)
    f_sub = _load_pil_font(18, bold=False)
    f_lbl = _load_pil_font(22, bold=True)

    draw.text((pad, 14), title, fill=(248, 250, 252), font=f_title)
    draw.text((pad, 52), subtitle, fill=(148, 163, 184), font=f_sub)

    draw.rectangle([pad, header_h, pad + panel_px, header_h + sub_h], fill=(30, 41, 59))
    draw.text((pad + 14, header_h + 6), label_a, fill=(56, 189, 248), font=f_lbl)

    bx0 = pad * 2 + panel_px
    draw.rectangle([bx0, header_h, bx0 + panel_px, header_h + sub_h], fill=(30, 41, 59))
    draw.text((bx0 + 14, header_h + 6), label_b, fill=(74, 222, 128), font=f_lbl)

    canvas.paste(pa, (pad, header_h + sub_h))
    canvas.paste(pb, (bx0, header_h + sub_h))
    canvas.save(out_path, format="PNG")
    print(f"[AB OK] {out_path.name} ({canvas.size[0]}x{canvas.size[1]})", flush=True)


def _build_split_and_zooms(
    a1: Any,
    b1: Any,
    bounds: tuple[float, float, float, float],
    zoom_items: list[dict[str, Any]],
    out_path: Path,
) -> None:
    """Genera lámina superior de split-franjas alternadas (verificación alineación) + zooms A/B."""
    import numpy as np
    from PIL import Image, ImageDraw

    f_title = _load_pil_font(26, bold=True)
    f_sub = _load_pil_font(16, bold=False)
    f_lbl = _load_pil_font(16, bold=True)

    w_full = 2200
    strip_h = 820
    # Franja alternada sobre la banda central Y=[-750, 250] para verificar alineación
    a_arr = np.asarray(a1)
    b_arr = np.asarray(b1)
    sz = a_arr.shape[0]
    y_top_px = int((bounds[3] - 250.0) / (bounds[3] - bounds[2]) * sz)
    y_bot_px = int((bounds[3] - (-750.0)) / (bounds[3] - bounds[2]) * sz)
    x_l_px = 0
    x_r_px = sz
    a_crop = a_arr[max(0, y_top_px) : min(sz, y_bot_px), x_l_px:x_r_px]
    b_crop = b_arr[max(0, y_top_px) : min(sz, y_bot_px), x_l_px:x_r_px]
    n_stripes = 10
    stripe_w = a_crop.shape[1] // n_stripes
    mix = a_crop.copy()
    for si in range(n_stripes):
        if si % 2 == 1:
            xs = si * stripe_w
            xe = (si + 1) * stripe_w if si < n_stripes - 1 else a_crop.shape[1]
            mix[:, xs:xe] = b_crop[:, xs:xe]
    mix_im = Image.fromarray(mix).resize((w_full - 40, strip_h), Image.Resampling.LANCZOS)

    z_items = zoom_items[:6]
    cols = 3
    rows = max(1, (len(z_items) + cols - 1) // cols) if z_items else 0
    card_w = (w_full - 40 - (cols - 1) * 20) // cols
    pair_h = int(card_w * 0.48)
    card_h = pair_h + 62
    total_h = 90 + strip_h + 40 + (rows * (card_h + 18) + 30 if rows else 0)
    canvas = Image.new("RGB", (w_full, total_h), (11, 17, 29))
    draw = ImageDraw.Draw(canvas)

    draw.text((20, 14), "Verificación de Alineación Geodésica (Franjas Alternadas A/B) y Zooms de Discordancias", fill=(248, 250, 252), font=f_title)
    draw.text((20, 50), "Franjas impares = Modelo 3D (Blender 4.5.9 AgX) · Franjas pares = Google Satellite z=17 · Coordenadas ENU WGS84", fill=(148, 163, 184), font=f_sub)

    canvas.paste(mix_im, (20, 86))
    md = ImageDraw.Draw(canvas)
    sw_disp = (w_full - 40) / n_stripes
    for si in range(n_stripes):
        sx = 20 + si * sw_disp
        md.line([(sx, 86), (sx, 86 + strip_h)], fill=(34, 211, 238), width=2)
        tag = "A · 3D" if si % 2 == 0 else "B · SAT"
        col = (56, 189, 248) if si % 2 == 0 else (74, 222, 128)
        md.rectangle([sx + 4, 92, sx + 82, 114], fill=(10, 16, 28))
        md.text((sx + 10, 95), tag, fill=col, font=f_lbl)

    y_cur = 86 + strip_h + 26
    for idx, z in enumerate(z_items):
        r, c = divmod(idx, cols)
        cx0 = 20 + c * (card_w + 20)
        cy0 = y_cur + r * (card_h + 18)
        bx0, bx1, by0, by1 = z["bbox_enu"]
        p_tl = _enu_to_px(bx0, by1, bounds, sz)
        p_br = _enu_to_px(bx1, by0, bounds, sz)
        crop_box = (
            max(0, int(round(p_tl[0]))),
            max(0, int(round(p_tl[1]))),
            min(sz, max(int(round(p_tl[0])) + 8, int(round(p_br[0])))),
            min(sz, max(int(round(p_tl[1])) + 8, int(round(p_br[1])))),
        )
        half_w = (card_w - 6) // 2
        za = a1.crop(crop_box).resize((half_w, pair_h), Image.Resampling.LANCZOS)
        zb = b1.crop(crop_box).resize((half_w, pair_h), Image.Resampling.LANCZOS)
        draw.rectangle([cx0, cy0, cx0 + card_w, cy0 + card_h], fill=(22, 31, 48), outline=(71, 85, 105), width=2)
        sev = str(z.get("severity", "MEDIA")).upper()
        scol = SEVERITY_COLORS.get(sev, (250, 204, 21))
        draw.text((cx0 + 10, cy0 + 8), f"{z.get('id','Z')} · {z.get('title','')}", fill=scol, font=f_lbl)
        draw.text((cx0 + 10, cy0 + 30), str(z.get("subtitle", "")), fill=(203, 213, 225), font=f_sub)
        canvas.paste(za, (cx0 + 2, cy0 + 56))
        canvas.paste(zb, (cx0 + 4 + half_w, cy0 + 56))
        draw.rectangle([cx0 + 6, cy0 + 60, cx0 + 62, cy0 + 80], fill=(10, 16, 28))
        draw.text((cx0 + 12, cy0 + 62), "A: 3D", fill=(56, 189, 248), font=f_sub)
        draw.rectangle([cx0 + 8 + half_w, cy0 + 60, cx0 + 70 + half_w, cy0 + 80], fill=(10, 16, 28))
        draw.text((cx0 + 14 + half_w, cy0 + 62), "B: SAT", fill=(74, 222, 128), font=f_sub)

    canvas.save(out_path, format="PNG")
    print(f"[AB OK] {out_path.name} ({canvas.size[0]}x{canvas.size[1]})", flush=True)


def _img_to_data_uri(img: Any, max_dim: int = 1600, quality: int = 86) -> str:
    from PIL import Image

    im = img.copy()
    im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _build_frustum_svg(bounds: tuple[float, float, float, float], size: int = 1000, show_svbc_border: bool = False, items: list[dict[str, Any]] | None = None) -> str:
    wedge = v7_2_frustum_wedge_enu(max_dist_m=15000.0, samples=32)
    pts_str = " ".join(f"{_enu_to_px(x, y, bounds, size)[0]:.1f},{_enu_to_px(x, y, bounds, size)[1]:.1f}" for x, y in wedge)
    parts = [f'<polygon points="{pts_str}" fill="rgba(34,211,238,0.08)" stroke="#22d3ee" stroke-width="2.5" stroke-dasharray="10,6" />']
    if show_svbc_border:
        bx, _ = _enu_to_px(SVBC_TERRENO_X_MAX, bounds[2], bounds, size)
        parts.append(f'<line x1="{bx:.1f}" y1="0" x2="{bx:.1f}" y2="{size}" stroke="#facc15" stroke-width="2.5" stroke-dasharray="12,6" />')
    for it in items or []:
        if "x" not in it or "y" not in it:
            continue
        px, py = _enu_to_px(float(it["x"]), float(it["y"]), bounds, size)
        if not (0 <= px <= size and 0 <= py <= size):
            continue
        sev = str(it.get("severity", "MEDIA")).upper()
        rgb = SEVERITY_COLORS.get(sev, (250, 204, 21))
        col_hex = f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
        aid = html.escape(str(it.get("id", "")))
        lbl = html.escape(str(it.get("short_label", it.get("title", ""))))
        parts.append(
            f'<g><title>{aid}: {lbl}</title>'
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="12" fill="{col_hex}" stroke="#0b111d" stroke-width="2.5" />'
            f'<text x="{px:.1f}" y="{py+4:.1f}" font-size="9.5" font-weight="700" text-anchor="middle" fill="#0b111d">{aid}</text></g>'
        )
    return f'<svg viewBox="0 0 {size} {size}" class="overlay" preserveAspectRatio="none">{"".join(parts)}</svg>'


def _build_interactive_html(
    a1: Any,
    b1: Any,
    a2: Any,
    b2: Any,
    ann_data: dict[str, Any] | None,
    out_path: Path,
) -> None:
    u_a1 = _img_to_data_uri(a1, max_dim=1440, quality=86)
    u_b1 = _img_to_data_uri(b1, max_dim=1440, quality=86)
    u_a2 = _img_to_data_uri(a2, max_dim=1440, quality=86)
    u_b2 = _img_to_data_uri(b2, max_dim=1440, quality=86)

    items_2k = (ann_data or {}).get("discrepancies_2km", [])
    items_8k = (ann_data or {}).get("discrepancies_8km", [])
    all_rows = items_2k + items_8k

    svg_2k = _build_frustum_svg(SHOTS["A1"]["bounds_enu"], show_svbc_border=False, items=items_2k)
    svg_8k = _build_frustum_svg(SHOTS["A2"]["bounds_enu"], show_svbc_border=True, items=items_8k)

    rows_html = []
    for r in all_rows:
        sev = str(r.get("severity", "MEDIA")).upper()
        cls = sev.lower()
        ll = ""
        if "x" in r and "y" in r:
            lat, lon, _ = enu_to_wgs84(float(r["x"]), float(r["y"]), 0.0)
            ll = f"{lat:.5f}, {lon:.5f}"
        rows_html.append(
            f"<tr>"
            f"<td><strong>{html.escape(str(r.get('id','')))}</strong></td>"
            f"<td><span class='badge {cls}'>{html.escape(sev)}</span></td>"
            f"<td>{html.escape(str(r.get('category','')))}</td>"
            f"<td>{html.escape(str(r.get('u_range','')))}</td>"
            f"<td><code>({r.get('x','')}, {r.get('y','')})</code><br><small>{ll}</small></td>"
            f"<td>{html.escape(str(r.get('model_object','')))}</td>"
            f"<td>{html.escape(str(r.get('description','')))}</td>"
            f"<td>{html.escape(str(r.get('fix_recommendation','')))}</td>"
            f"</tr>"
        )

    doc = f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<title>Auditoría Aérea A/B — Zona Recortada v7_2 (IUAC / SVBC)</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ margin:0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background:#0b111d; color:#e2e8f0; }}
  header {{ padding:16px 24px; border-bottom:1px solid #1e293b; display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:12px; }}
  h1 {{ margin:0; font-size:20px; }}
  .sub {{ color:#94a3b8; font-size:13px; margin-top:4px; }}
  .controls {{ display:flex; gap:10px; align-items:center; flex-wrap:wrap; }}
  button {{ background:#1e293b; color:#e2e8f0; border:1px solid #334155; padding:8px 14px; border-radius:8px; cursor:pointer; font-weight:600; }}
  button.active {{ background:#0284c7; border-color:#38bdf8; color:#fff; }}
  label {{ font-size:13px; display:flex; align-items:center; gap:6px; cursor:pointer; }}
  main {{ padding:20px 24px 40px; max-width:1280px; margin:0 auto; }}
  .stage-wrap {{ position:relative; width:min(900px, 100%); aspect-ratio:1/1; margin:0 auto 14px; border:1px solid #334155; border-radius:10px; overflow:hidden; background:#000; user-select:none; }}
  .stage-wrap img {{ position:absolute; inset:0; width:100%; height:100%; object-fit:cover; pointer-events:none; }}
  .top-layer {{ position:absolute; inset:0; clip-path:inset(0 50% 0 0); pointer-events:none; }}
  .divider {{ position:absolute; top:0; bottom:0; left:50%; width:3px; background:#38bdf8; box-shadow:0 0 8px rgba(56,189,248,.9); pointer-events:none; }}
  .overlay {{ position:absolute; inset:0; width:100%; height:100%; pointer-events:none; }}
  .overlay.hidden {{ display:none; }}
  .lbl {{ position:absolute; top:12px; padding:5px 10px; border-radius:6px; background:rgba(11,17,29,.82); font-size:12px; font-weight:700; z-index:4; pointer-events:none; }}
  .lbl.a {{ left:12px; color:#38bdf8; }}
  .lbl.b {{ right:12px; color:#4ade80; }}
  .slider-bar {{ width:min(900px, 100%); margin:0 auto 24px; display:flex; align-items:center; gap:12px; }}
  input[type=range] {{ flex:1; }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; margin-top:16px; }}
  th, td {{ border:1px solid #1e293b; padding:8px 10px; vertical-align:top; text-align:left; }}
  th {{ background:#162033; color:#cbd5e1; position:sticky; top:0; }}
  tr:nth-child(even) {{ background:#0f172a; }}
  .badge {{ padding:2px 7px; border-radius:999px; font-size:11px; font-weight:700; color:#0b111d; display:inline-block; }}
  .badge.critica {{ background:#ef4444; }}
  .badge.alta {{ background:#f97316; }}
  .badge.media {{ background:#facc15; }}
  .badge.baja {{ background:#38bdf8; }}
  code {{ font-size:11.5px; color:#7dd3fc; }}
  small {{ color:#94a3b8; }}
</style>
</head>
<body>
<header>
  <div>
    <h1>Auditoría Aérea A/B 1:1 — Zona Recortada <code>v7_2</code> (IUAC / SVBC)</h1>
    <div class="sub">A: Modelo 3D (Blender 4.5.9 LTS + AgX + 128 spp + tex_limit=OFF) · B: Google Satellite reproyectado ENU WGS84</div>
  </div>
  <div class="controls">
    <button id="btn2k" class="active" onclick="setView('2k')">Vista 2 km (z=17)</button>
    <button id="btn8k" onclick="setView('8k')">Vista Macro 8 km (z=15)</button>
    <label><input type="checkbox" id="chkOv" checked onchange="toggleOv()" /> Mostrar frustum v7_2 y pines</label>
  </div>
</header>
<main>
  <div id="stage" class="stage-wrap">
    <img id="imgB" src="{u_b1}" alt="Satélite B" />
    <div id="topLayer" class="top-layer"><img id="imgA" src="{u_a1}" alt="Modelo A" /></div>
    <div id="ovWrap">{svg_2k}</div>
    <div id="divider" class="divider"></div>
    <div class="lbl a">A · MODELO 3D</div>
    <div class="lbl b">B · GOOGLE SATELLITE</div>
  </div>
  <div class="slider-bar">
    <span>100% Modelo A</span>
    <input id="rng" type="range" min="0" max="100" value="50" oninput="setSplit(this.value)" />
    <span>100% Satélite B</span>
  </div>
  <h2>Registro de Discordancias ({len(all_rows)})</h2>
  <table>
    <thead><tr><th>ID</th><th>Severidad</th><th>Categoría</th><th>Pos. u%</th><th>ENU (m) / WGS84</th><th>Objeto / Material</th><th>Discrepancia vs. Satélite</th><th>Solución Recomendada</th></tr></thead>
    <tbody>{"".join(rows_html) if rows_html else "<tr><td colspan='8'>Sin anotaciones JSON cargadas todavía.</td></tr>"}</tbody>
  </table>
</main>
<script>
const VIEWS = {{
  '2k': {{ a: {json.dumps(u_a1)}, b: {json.dumps(u_b1)}, svg: {json.dumps(svg_2k)} }},
  '8k': {{ a: {json.dumps(u_a2)}, b: {json.dumps(u_b2)}, svg: {json.dumps(svg_8k)} }}
}};
function setSplit(val) {{
  document.getElementById('topLayer').style.clipPath = `inset(0 ${{100 - val}}% 0 0)`;
  document.getElementById('divider').style.left = `${{val}}%`;
}}
function setView(k) {{
  document.getElementById('btn2k').classList.toggle('active', k === '2k');
  document.getElementById('btn8k').classList.toggle('active', k === '8k');
  document.getElementById('imgA').src = VIEWS[k].a;
  document.getElementById('imgB').src = VIEWS[k].b;
  document.getElementById('ovWrap').innerHTML = VIEWS[k].svg;
  toggleOv();
}}
function toggleOv() {{
  const show = document.getElementById('chkOv').checked;
  const svg = document.querySelector('#ovWrap svg');
  if (svg) svg.classList.toggle('hidden', !show);
}}
const st = document.getElementById('stage');
let dragging = false;
st.addEventListener('pointerdown', e => {{ dragging = true; upd(e); }});
window.addEventListener('pointerup', () => dragging = false);
window.addEventListener('pointermove', e => {{ if (dragging) upd(e); }});
function upd(e) {{
  const r = st.getBoundingClientRect();
  const pct = Math.max(0, Math.min(100, ((e.clientX - r.left) / r.width) * 100));
  document.getElementById('rng').value = pct;
  setSplit(pct);
}}
</script>
</body>
</html>
"""
    out_path.write_text(doc, encoding="utf-8")
    print(f"[HTML OK] {out_path.name} ({out_path.stat().st_size / (1024*1024):.2f} MB)", flush=True)


def run_build_ab(args: argparse.Namespace) -> int:
    from PIL import Image

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = out_dir / "_tile_cache"

    # 1. Descargar y reproyectar mosaicos satelitales exactos ENU
    c1 = SHOTS["A1"]
    c2 = SHOTS["A2"]
    b1_path = fetch_and_reproject_google_enu(c1["bounds_enu"], c1["sat_zoom"], c1["res"][0], "s", out_dir / c1["sat_file"], cache_dir, skip_fetch=args.skip_fetch)
    fetch_and_reproject_google_enu(c1["bounds_enu"], c1["sat_zoom"], c1["res"][0], "y", out_dir / c1["hyb_file"], cache_dir, skip_fetch=args.skip_fetch)
    b2_path = fetch_and_reproject_google_enu(c2["bounds_enu"], c2["sat_zoom"], c2["res"][0], "s", out_dir / c2["sat_file"], cache_dir, skip_fetch=args.skip_fetch)
    fetch_and_reproject_google_enu(c2["bounds_enu"], c2["sat_zoom"], c2["res"][0], "y", out_dir / c2["hyb_file"], cache_dir, skip_fetch=args.skip_fetch)

    a1_path = out_dir / c1["file"]
    a2_path = out_dir / c2["file"]
    a3_path = out_dir / SHOTS["A3"]["file"]

    if not a1_path.is_file() or not a2_path.is_file():
        raise FileNotFoundError(f"Faltan renders 3D requeridos: {a1_path} o {a2_path}")

    # Verificar calidad PNG de renders 3D
    checks = {}
    for p in (a1_path, a2_path, a3_path):
        if p.is_file():
            chk = verify_rendered_png(p)
            checks[p.name] = chk
            print(f"[PNG CHECK] {p.name}: ok={chk['ok']} luma={chk['mean_luma']} mag={chk['magenta_pct']}% code={chk['error_code']}", flush=True)
    (out_dir / "png_verify_report.json").write_text(json.dumps(checks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Cargar anotaciones si existen
    ann_data: dict[str, Any] | None = None
    if args.annotations_json:
        ap = Path(args.annotations_json)
        if ap.is_file():
            ann_data = json.loads(ap.read_text(encoding="utf-8"))
            print(f"[ANNOTATIONS] Cargado {ap.name}", flush=True)

    with Image.open(a1_path).convert("RGB") as im_a1, Image.open(b1_path).convert("RGB") as im_b1, \
         Image.open(a2_path).convert("RGB") as im_a2, Image.open(b2_path).convert("RGB") as im_b2:

        # 2. AB_01 limpio 2 km (con frustum + arcos + cuadrícula)
        a1_clean = _draw_panel_overlays(im_a1, c1["bounds_enu"], grid_step_m=250.0, arc_radii_m=[500.0, 1000.0, 1500.0, 2000.0], scale_bar_m=250.0)
        b1_clean = _draw_panel_overlays(im_b1, c1["bounds_enu"], grid_step_m=250.0, arc_radii_m=[500.0, 1000.0, 1500.0, 2000.0], scale_bar_m=250.0)
        _compose_side_by_side(
            a1_clean,
            b1_clean,
            "Comparativa A/B 1:1 — Zona Recortada v7_2 (2,000 m × 2,000 m · ~0.98 m/px)",
            "Cámara v7_2 loc=(-95, 48, 44) az=113.24° ESE · Caja ENU X=[150, 2150], Y=[-1450, 550] · Franja u∈[0,1], v∈[0.15, 0.3306]",
            "A · Modelo 3D (10_MAESTRO_T4_UNPACKED · Blender 4.5.9 AgX · 128 spp)",
            "B · Google Satellite (z=17 · reproyección exacta ENU WGS84)",
            out_dir / "AB_01_Zona_Recortada_2km_Limpio.png",
            panel_px=1600,
        )

        # 3. AB_02 anotado 2 km + AB_03 macro 8 km + AB_04 split/zooms
        items_2k = (ann_data or {}).get("discrepancies_2km", [])
        items_8k = (ann_data or {}).get("discrepancies_8km", [])
        zooms = (ann_data or {}).get("zoom_boxes", [])

        if ann_data is not None:
            a1_ann = _draw_panel_overlays(im_a1, c1["bounds_enu"], grid_step_m=250.0, arc_radii_m=[500.0, 1000.0, 1500.0, 2000.0], scale_bar_m=250.0, annotations=items_2k, draw_labels=True)
            b1_ann = _draw_panel_overlays(im_b1, c1["bounds_enu"], grid_step_m=250.0, arc_radii_m=[500.0, 1000.0, 1500.0, 2000.0], scale_bar_m=250.0, annotations=items_2k, draw_labels=True)
            _compose_side_by_side(
                a1_ann,
                b1_ann,
                "Comparativa A/B Anotada — Discordancias Zona Recortada v7_2 (2 km × 2 km)",
                "Pines rojos=CRÍTICA · naranja=ALTA · amarillo=MEDIA · cian=BAJA · Misma coordenada ENU en ambos paneles",
                "A · Modelo 3D (Discordancias Detectadas)",
                "B · Google Satellite z=17 (Realidad de Referencia)",
                out_dir / "AB_02_Zona_Recortada_2km_Anotado.png",
                panel_px=1600,
            )

        a2_ov = _draw_panel_overlays(im_a2, c2["bounds_enu"], grid_step_m=1000.0, arc_radii_m=[2000.0, 4000.0, 6000.0, 8000.0], scale_bar_m=1000.0, show_svbc_border=True, annotations=items_8k or None, draw_labels=True)
        b2_ov = _draw_panel_overlays(im_b2, c2["bounds_enu"], grid_step_m=1000.0, arc_radii_m=[2000.0, 4000.0, 6000.0, 8000.0], scale_bar_m=1000.0, show_svbc_border=True, annotations=items_8k or None, draw_labels=True)
        _compose_side_by_side(
            a2_ov,
            b2_ov,
            "Contexto Macro A/B — Horizonte y Entorno 8 km × 8 km (~3.91 m/px)",
            "Caja ENU X=[0, 8000], Y=[-5500, 2500] · Línea amarilla = borde SVBC_Terreno_Satelital (X=2201.2 m)",
            "A · Modelo 3D (Entorno 50 km + Cordillera + Bosques)",
            "B · Google Satellite (z=15 · reproyección exacta ENU WGS84)",
            out_dir / "AB_03_Contexto_Macro_8km_Anotado.png",
            panel_px=1600,
        )

        _build_split_and_zooms(im_a1, im_b1, c1["bounds_enu"], zooms, out_dir / "AB_04_Split_y_Zooms_Detalle.png")
        _build_interactive_html(im_a1, im_b1, im_a2, im_b2, ann_data, out_dir / "AB_Interactivo_Slider.html")

    # Exportar metadatos geodésicos útiles (esquinas WGS84 de A1 y A2 y cuña v7_2)
    meta_ab = {
        "v7_2_camera": {"loc": list(V7_2_LOC), "tgt": list(V7_2_TGT), "lens_mm": V7_2_LENS_MM, "crop_u": list(V7_2_CROP_U), "crop_v": list(V7_2_CROP_V)},
        "A1_bounds_enu": list(c1["bounds_enu"]),
        "A2_bounds_enu": list(c2["bounds_enu"]),
        "A1_origin_wgs84_sw": list(enu_to_wgs84(c1["bounds_enu"][0], c1["bounds_enu"][2], 0.0)[:2]),
        "A1_origin_wgs84_ne": list(enu_to_wgs84(c1["bounds_enu"][1], c1["bounds_enu"][3], 0.0)[:2]),
        "A2_origin_wgs84_sw": list(enu_to_wgs84(c2["bounds_enu"][0], c2["bounds_enu"][2], 0.0)[:2]),
        "A2_origin_wgs84_ne": list(enu_to_wgs84(c2["bounds_enu"][1], c2["bounds_enu"][3], 0.0)[:2]),
        "roundtrip_check_m": round(math.hypot(*[a - b for a, b in zip(wgs84_to_enu_2d(*enu_to_wgs84(1150.0, -450.0, 0.0)[:2]), (1150.0, -450.0))]), 6),
    }
    (out_dir / "geodesia_ab_meta.json").write_text(json.dumps(meta_ab, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="Auditoría aérea 3D y comparativa A/B satelital zona recortada v7_2")
    ap.add_argument("--mode", choices=("blender-render", "build-ab"), required=True)
    ap.add_argument("--shot", choices=("A1", "A2", "A3"), default="A1")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--backend", choices=("OPTIX", "CUDA"), default="OPTIX")
    ap.add_argument("--tile-size", type=int, default=0)
    ap.add_argument("--annotations-json", default="")
    ap.add_argument("--skip-fetch", action="store_true")
    return ap.parse_args(argv)


def main() -> int:
    args = parse_args()
    if args.mode == "blender-render":
        return run_blender_render(args)
    return run_build_ab(args)


if __name__ == "__main__":
    raise SystemExit(main())
