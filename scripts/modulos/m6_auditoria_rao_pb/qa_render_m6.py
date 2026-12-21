"""
scripts/modulos/m6_auditoria_rao_pb/qa_render_m6.py

Renderizado QA rápido en Cycles CPU local (OBLIGATORIO: 854x480, 18 spp,
noise_threshold=0.06, OPENIMAGEDENOISE, use_persistent_data=False, 1 cámara
por subproceso de Blender) SIN modificar la resolución nativa 1920x1080 del
archivo .blend.

Uso como orquestador (Python estándar):
    python3 scripts/modulos/m6_auditoria_rao_pb/qa_render_m6.py \
      --blend escenas/trabajo/M6_auditoria_rao_pb/escena_rao_pb_m6.blend \
      --out-dir renders/trabajo/M6_qa \
      --views all

Uso interno por cámara (invocado automáticamente por el orquestador):
    blender --factory-startup -b <blend> --python-exit-code 1 \
      --python qa_render_m6.py -- --worker --view 1 --out-dir ...
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

# Each entry: (idx, cam_name, filename, mode, loc, target, lens_mm)
# mode: "none" | "cutaway_pb" | "ext_facade"
QA_VIEWS: list[
    tuple[int, str, str, str, tuple[float, float, float], tuple[float, float, float], float]
] = [
    (0, "Cam_M6_00_Cenital_Corte_PB", "m6_00_cenital_corte_pb.png", "cutaway_pb",
     (13.5, -13.0, 36.0), (13.5, 18.0, 0.5), 26.0),
    (1, "Cam_M6_01_Recepcion_Principal", "m6_01_recepcion_principal.png", "none",
     (7.90, 1.45, 1.60), (4.10, 2.55, 1.32), 16.0),
    (2, "Cam_M6_02_Primer_Pasillo_Vestibulo", "m6_02_primer_pasillo_vestibulo.png", "none",
     (4.60, 6.20, 1.65), (4.55, 19.50, 1.45), 18.0),
    (3, "Cam_M6_03_Aula_Foxtrot", "m6_03_aula_foxtrot.png", "none",
     (2.55, 12.25, 1.72), (-1.10, 17.60, 1.25), 17.0),
    (4, "Cam_M6_04_Segunda_Entrada", "m6_04_segunda_entrada.png", "none",
     (4.90, 16.00, 1.65), (10.50, 16.00, 1.45), 18.0),
    (5, "Cam_M6_05_Coordinacion_Academica", "m6_05_coordinacion_academica.png", "none",
     (11.75, 22.80, 1.75), (11.75, 18.20, 1.15), 16.0),
    (6, "Cam_M6_06_Segundo_Pasillo_Central", "m6_06_segundo_pasillo_central.png", "none",
     (8.60, 15.80, 1.65), (23.50, 15.80, 1.45), 20.0),
    (7, "Cam_M6_07_Seccion_Media_Hall_Sur", "m6_07_seccion_media_hall_sur.png", "none",
     (18.60, 13.00, 1.75), (14.20, 7.20, 1.60), 16.0),
    (8, "Cam_M6_08_Direccion_Secretaria", "m6_08_direccion_secretaria.png", "none",
     (8.45, 7.45, 1.65), (11.20, 9.90, 1.30), 17.0),
    (9, "Cam_M6_09_Oficina_Jefatura", "m6_09_oficina_jefatura.png", "none",
     (10.38, 6.20, 1.72), (10.38, 0.85, 1.25), 16.0),
    (10, "Cam_M6_10_Aula_Golf", "m6_10_aula_golf.png", "none",
     (14.80, 12.75, 1.85), (8.40, 12.75, 1.35), 18.0),
    (11, "Cam_M6_11_Aula_India_Simulador", "m6_11_aula_india_simulador.png", "none",
     (12.90, 5.95, 1.75), (13.15, 0.55, 1.20), 16.0),
    (12, "Cam_M6_12_Aula_Hotel_Avion", "m6_12_aula_hotel_avion.png", "none",
     (19.15, 4.90, 1.80), (14.40, 2.50, 1.30), 16.5),
    (13, "Cam_M6_13_Aula_November", "m6_13_aula_november.png", "none",
     (25.80, 5.20, 1.80), (20.45, 2.40, 1.20), 16.5),
    (14, "Cam_M6_14_Aula_Juliett_Este", "m6_14_aula_juliett_este.png", "none",
     (23.55, 7.15, 1.78), (28.80, 8.75, 1.35), 17.0),
    (15, "Cam_M6_15_Cafetin", "m6_15_cafetin.png", "none",
     (0.55, 21.15, 1.65), (-2.30, 23.40, 1.25), 16.0),
    (16, "Cam_M6_16_Patio_Licencias_INAC", "m6_16_patio_licencias_inac.png", "none",
     (5.60, 20.60, 1.65), (5.60, 24.80, 1.40), 18.0),
    (17, "Cam_M6_17_Banos_Damas_Caballeros", "m6_17_banos_damas_caballeros.png", "none",
     (23.70, 13.85, 1.65), (24.55, 10.65, 1.15), 16.0),
    (18, "Cam_M6_18_Banos_Norte", "m6_18_banos_norte.png", "none",
     (19.45, 28.65, 1.65), (18.45, 34.10, 1.20), 16.0),
    (19, "Cam_M6_19_Cuarto_Servicio", "m6_19_cuarto_servicio.png", "none",
     (24.64, 14.95, 1.52), (25.60, 15.90, 1.08), 16.0),
    (20, "Cam_M6_20_Taller_Kilo", "m6_20_taller_kilo.png", "none",
     (21.55, 17.90, 1.75), (25.20, 20.00, 1.25), 17.0),
    (21, "Cam_M6_21_Aula_Lima", "m6_21_aula_lima.png", "none",
     (18.75, 18.10, 1.70), (18.75, 25.10, 1.35), 17.0),
    (22, "Cam_M6_22_Aula_Mike_Comp", "m6_22_aula_mike_comp.png", "none",
     (25.45, 25.80, 1.75), (21.40, 22.10, 1.25), 16.0),
    (23, "Cam_M6_23_Auditorio", "m6_23_auditorio.png", "none",
     (-1.80, 33.00, 2.20), (16.00, 33.00, 1.40), 18.0),
    (24, "Cam_M6_24_Encuentro_Loggia_Vano0", "m6_24_encuentro_fachada_loggia_vano0.png", "ext_facade",
     (6.50, -9.80, 2.15), (6.50, 1.80, 1.65), 26.0),
]

VIEW_BY_ID = {v[0]: v for v in QA_VIEWS}


def _parse_views_spec(spec: str) -> list[int]:
    if spec.strip().lower() in ("all", ""):
        return [v[0] for v in QA_VIEWS]
    out: list[int] = []
    for tok in spec.split(","):
        tok = tok.strip()
        if not tok:
            continue
        if "-" in tok:
            a, b = tok.split("-", 1)
            for i in range(int(a), int(b) + 1):
                if i in VIEW_BY_ID and i not in out:
                    out.append(i)
        else:
            idx = int(tok)
            if idx not in VIEW_BY_ID:
                raise ValueError(f"Vista desconocida: {idx} (válidas 0..24)")
            if idx not in out:
                out.append(idx)
    return out


ROOM_CULL_XY: dict[int, tuple[float, float, float, float]] = {
    1: (2.8, 9.5, -0.5, 5.2),      # Recepción Principal
    2: (-3.5, 8.8, 4.0, 29.5),     # Primer Pasillo / Vestíbulo + CMA
    3: (-3.5, 5.5, 11.0, 19.5),    # Aula Foxtrot
    4: (3.0, 26.5, 13.5, 18.0),    # Segunda Entrada
    5: (7.5, 16.2, 16.8, 24.2),    # Coordinación Académica
    6: (7.0, 26.5, 13.8, 17.8),    # Segundo Pasillo Central
    7: (11.2, 23.2, 5.8, 15.2),    # Sección Media / Hall Sur
    8: (7.0, 12.6, 6.2, 11.8),     # Secretaría Dirección
    9: (7.0, 12.6, -0.2, 8.0),     # Oficina Jefatura
    10: (7.5, 16.0, 10.5, 15.0),   # Aula Golf
    11: (11.5, 14.6, -0.2, 7.2),   # Aula India / Simulador
    12: (13.4, 20.6, -0.2, 7.5),   # Aula Hotel / Avión Charly
    13: (19.4, 27.2, -0.2, 7.2),   # Aula November / Aula N
    14: (21.8, 30.2, 5.8, 10.6),   # Aula Juliett Este
    15: (-3.5, 5.0, 19.0, 26.0),   # Cafetín
    16: (0.5, 9.5, 19.5, 29.5),    # Patio Cafetería / Licencias INAC
    17: (18.8, 26.5, 9.5, 15.2),   # Baños Damas y Caballeros
    18: (16.5, 21.0, 26.5, 35.6),  # Baños y Duchas Norte
    19: (23.6, 26.6, 14.0, 17.0),  # Cuarto de Servicio
    20: (20.4, 26.6, 16.8, 21.2),  # Taller Kilo
    21: (15.8, 21.6, 17.0, 26.0),  # Aula Lima
    22: (20.4, 26.6, 20.0, 27.0),  # Aula Mike / Computación
    23: (-3.5, 17.5, 28.5, 37.5),  # Auditorio
}

# Views that legitimately see exterior Context (windows/loggia/facade)
KEEP_CTX_VIEWS = {0, 1, 9, 11, 12, 13, 18, 24}

STRUCT_PREFIXES = (
    "Mesh_",
    "Pared",
    "Piso",
    "Muro",
    "Rodapie",
    "Rod_",
    "Puerta",
    "Panel",
    "Techo",
    "Recorrido",
)


def _fast_world_bbox(obj: Any, Vector_cls: Any) -> tuple[float, float, float, float, float, float]:
    if obj.type == "MESH" and obj.bound_box:
        pts = [obj.matrix_world @ Vector_cls(c) for c in obj.bound_box]
        return (
            min(p.x for p in pts), max(p.x for p in pts),
            min(p.y for p in pts), max(p.y for p in pts),
            min(p.z for p in pts), max(p.z for p in pts),
        )
    p = obj.matrix_world.translation
    return (p.x - 0.8, p.x + 0.8, p.y - 0.8, p.y + 0.8, p.z - 0.8, p.z + 0.8)


def _run_blender_worker(args: argparse.Namespace) -> int:
    import bpy
    from mathutils import Vector

    idx = int(args.view)
    _, cam_name, fname, mode, loc, target, lens_mm = VIEW_BY_ID[idx]
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / fname

    scene = bpy.context.scene
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "NONE"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == "CPU")

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.render.threads_mode = "AUTO"
    scene.render.resolution_x = int(args.width)
    scene.render.resolution_y = int(args.height)
    scene.render.resolution_percentage = 100
    scene.render.use_persistent_data = False
    scene.cycles.samples = int(args.samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = float(args.noise_threshold)
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO"
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.sample_clamp_direct = 15.0
    scene.cycles.sample_clamp_indirect = 10.0
    if hasattr(scene.cycles, "texture_limit_render"):
        scene.cycles.texture_limit_render = "1024"
    elif hasattr(scene.render, "simplify_texture_limit"):
        scene.render.use_simplify = True
        scene.render.simplify_texture_limit = "1024"
    if hasattr(scene.cycles, "use_auto_tile"):
        scene.cycles.use_auto_tile = True
    if hasattr(scene.cycles, "tile_size"):
        scene.cycles.tile_size = 512

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Filmic"

    # Temporary in-memory cutaway & room culling (never saved back to .blend)
    pb_ceilings = {
        f"Mesh_{i}" for i in (1008, 1016, 1027, 1036, 1045, 1080, 1089, 1102, 1113, 1122, 1162, 1164)
    }
    ctx_col = bpy.data.collections.get("M6_Base_Contexto_Fachada_PB")
    pb_col = bpy.data.collections.get("M6_PB_RAO_Corregido")
    culled_cnt = 0

    if mode == "cutaway_pb":
        for o in list(bpy.data.objects):
            if not hasattr(o, "hide_render"):
                continue
            if (
                o.name in pb_ceilings
                or o.name.startswith((
                    "PB_Losa_Cubierta_",
                    "PB_Azotea_",
                    "Azotea_",
                    "Techo_cl_",
                    "RecP_Plafon",
                    "IUAC_Loggia_Plafon",
                    "IUAC_Pasaje_Plafon_Fondo",
                    "IUAC_Frente_Pretil_",
                    "IUAC_Frente_Friso_",
                    "IUAC_Friso_Entrecalle_",
                    "IUAC_Pretil_Coping",
                    "IUAC_Pretil_Zocalo_Rojo",
                    "IUAC_Pasaje_Tuberias_Techo",
                    "IUAC_Bajante_Pluvial_Azul",
                    "IUAC_Barandal_Azotea",
                    "Torre_",
                    "Int2_",
                    "Int1_",
                    "Airside_Friso_",
                    "Airside_Barandal_",
                ))
                or (o.type == "MESH" and o.parent and o.parent.name == "02_Techos_LED")
            ):
                o.hide_render = True
                culled_cnt += 1
        if ctx_col is not None:
            for o in list(ctx_col.objects):
                if not isinstance(o, bpy.types.Object) or o.hide_render:
                    continue
                if o.type == "LIGHT" and o.data and o.data.type == "SUN":
                    continue
                if _fast_world_bbox(o, Vector)[0] > 29.25:
                    o.hide_render = True
                    culled_cnt += 1
        if pb_col is not None:
            for o in list(pb_col.objects):
                if not hasattr(o, "type") or not hasattr(o, "hide_render"):
                    continue
                if o.type == "EMPTY" and o.instance_collection is not None:
                    cn = o.instance_collection.name
                    if any(k in cn for k in ("pcb_board", "multimeter", "dial_caliper", "wrench", "oscilloscope", "soldering", "coffee_mug", "Portalapices", "Lapicero", "Folder", "Carpetas", "Bandeja", "book_pack", "thermos", "towel", "sprayer", "freshener", "binder")):
                        o.hide_render = True
                        culled_cnt += 1
    elif idx in ROOM_CULL_XY:
        x0, x1, y0, y1 = ROOM_CULL_XY[idx]
        if idx not in KEEP_CTX_VIEWS and ctx_col is not None:
            for o in list(ctx_col.objects):
                if not isinstance(o, bpy.types.Object):
                    continue
                if o.type == "LIGHT" and o.data and o.data.type == "SUN":
                    continue
                if o.name in ("PB_Losa_Cubierta_Principal",):
                    continue
                o.hide_render = True
                culled_cnt += 1
        if pb_col is not None:
            for o in list(pb_col.objects):
                if not isinstance(o, bpy.types.Object) or o.hide_render:
                    continue
                if o.type == "LIGHT":
                    t = o.matrix_world.translation
                    if t.x < x0 - 3.5 or t.x > x1 + 3.5 or t.y < y0 - 3.5 or t.y > y1 + 3.5:
                        o.hide_render = True
                        culled_cnt += 1
                    continue
                bb = _fast_world_bbox(o, Vector)
                is_long_struct = (
                    o.name.startswith(STRUCT_PREFIXES)
                    and o.type == "MESH"
                    and ((bb[1] - bb[0]) >= 4.5 or (bb[3] - bb[2]) >= 4.5)
                )
                if is_long_struct:
                    continue
                if bb[1] < x0 or bb[0] > x1 or bb[3] < y0 or bb[2] > y1:
                    o.hide_render = True
                    culled_cnt += 1
        if idx in KEEP_CTX_VIEWS and idx not in (0, 24) and ctx_col is not None:
            mx0, mx1, my0, my1 = (x0 - 11.0, x1 + 11.0, y0 - 18.0, y1 + 8.0) if idx == 1 else (x0 - 10.0, x1 + 10.0, y0 - 10.0, y1 + 10.0)
            for o in list(ctx_col.objects):
                if not isinstance(o, bpy.types.Object):
                    continue
                if o.type == "LIGHT" and o.data and o.data.type == "SUN":
                    continue
                if o.name in ("PB_Losa_Cubierta_Principal",):
                    continue
                bb = _fast_world_bbox(o, Vector)
                if bb[1] < mx0 or bb[0] > mx1 or bb[3] < my0 or bb[2] > my1:
                    o.hide_render = True
                    culled_cnt += 1

    print(f"[M6 QA WORKER] culled={culled_cnt} objs in memory", flush=True)

    # Create temporary camera
    cam_data = bpy.data.cameras.new(cam_name)
    cam_data.lens = float(lens_mm)
    cam_data.clip_start = 0.08
    cam_data.clip_end = 500.0
    cam_obj = bpy.data.objects.new(cam_name, cam_data)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    bpy.context.view_layer.update()

    # Check line-of-sight clearance (ignoring glass/transparent objects)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    ray_dir = direction.normalized()
    origin = Vector(loc)
    first_opaque = 40.0
    hit_name = "SKY"
    cur_origin = origin.copy()
    rem = 40.0
    for _ in range(10):
        hit, hit_loc, _norm, _fidx, hit_obj, _mat = scene.ray_cast(
            depsgraph, cur_origin, ray_dir, distance=rem
        )
        if not hit or hit_obj is None:
            break
        n_low = hit_obj.name.lower()
        is_glass = any(k in n_low for k in ("vidrio", "glass", "cristal", "ventanal", "luz_", "led"))
        if not is_glass and hit_obj.type == "MESH" and hit_obj.data:
            for slot in hit_obj.material_slots:
                m = slot.material
                if m and any(k in m.name.lower() for k in ("vidrio", "glass", "cristal", "transl")):
                    is_glass = True
                    break
        dist = (hit_loc - origin).length
        if is_glass:
            rem = max(0.01, rem - (hit_loc - cur_origin).length - 0.03)
            cur_origin = hit_loc + ray_dir * 0.03
            continue
        first_opaque = dist
        hit_name = hit_obj.name
        break

    print(
        f"[M6 QA WORKER] v{idx:02d} {cam_name} -> {fname} | "
        f"{args.width}x{args.height} @ {args.samples}s nt={args.noise_threshold} | "
        f"LOS={first_opaque:.2f}m ({hit_name})",
        flush=True,
    )

    scene.render.filepath = str(png_path)
    t0 = time.monotonic()
    bpy.ops.render.render(write_still=True)
    dt = round(time.monotonic() - t0, 2)
    sz = png_path.stat().st_size if png_path.is_file() else 0
    print(f"[M6 QA WORKER] DONE v{idx:02d} in {dt:.1f}s ({sz / 1024:.1f} KB)", flush=True)
    return 0


def _run_orchestrator(args: argparse.Namespace) -> int:
    blend_path = Path(args.blend).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not blend_path.is_file():
        print(f"[ERROR] No existe blend: {blend_path}", file=sys.stderr)
        return 2

    views = _parse_views_spec(args.views)
    summary_path = out_dir / "qa_render_summary.json"
    existing: dict[str, dict[str, Any]] = {}
    if summary_path.is_file():
        try:
            old = json.loads(summary_path.read_text(encoding="utf-8"))
            for item in old.get("timings", []):
                if isinstance(item, dict) and item.get("file"):
                    existing[str(item["file"])] = item
        except Exception:
            existing = {}

    script_path = Path(__file__).resolve()
    repo_root = script_path.parents[3]
    blender_bin = args.blender_bin
    if not Path(blender_bin).is_file():
        cand = Path.home() / ".local" / "bin" / "blender"
        if cand.is_file():
            blender_bin = str(cand)

    print(
        f"[M6 QA] {len(views)} vista(s) | blend={blend_path.name} | "
        f"{args.width}x{args.height} @ {args.samples} spp (nt={args.noise_threshold}) | "
        f"out={out_dir}",
        flush=True,
    )
    t_batch0 = time.monotonic()

    for pos, idx in enumerate(views, start=1):
        _, cam_name, fname, *_ = VIEW_BY_ID[idx]
        png_path = out_dir / fname
        if args.skip_existing and png_path.is_file() and png_path.stat().st_size > 0:
            sz = png_path.stat().st_size
            print(f"[M6 QA] ({pos}/{len(views)}) SKIP v{idx:02d} -> {fname} ({sz / 1024:.1f} KB)", flush=True)
            existing[fname] = {
                "view_id": idx,
                "camera": cam_name,
                "file": fname,
                "skipped": True,
                "seconds": 0.0,
                "size_bytes": sz,
            }
            continue

        cmd = [
            blender_bin,
            "--factory-startup",
            "-b",
            str(blend_path),
            "--python-exit-code",
            "1",
            "--python",
            str(script_path),
            "--",
            "--worker",
            "--view",
            str(idx),
            "--out-dir",
            str(out_dir),
            "--width",
            str(args.width),
            "--height",
            str(args.height),
            "--samples",
            str(args.samples),
            "--noise-threshold",
            str(args.noise_threshold),
        ]
        t0 = time.monotonic()
        proc = subprocess.run(cmd, cwd=str(repo_root), capture_output=True, text=True, check=False)
        dt = round(time.monotonic() - t0, 2)
        los_line = ""
        for line in proc.stdout.splitlines():
            if "[M6 QA WORKER]" in line:
                los_line = line
                print(f"  {line}", flush=True)
        if proc.returncode != 0 or not png_path.is_file() or png_path.stat().st_size == 0:
            print(f"[M6 QA] ERROR v{idx:02d} ({fname}) rc={proc.returncode} ({dt:.1f}s)", flush=True)
            print(proc.stdout[-1500:], file=sys.stderr)
            print(proc.stderr[-1500:], file=sys.stderr)
            return proc.returncode or 2
        sz = png_path.stat().st_size
        print(f"[M6 QA] ({pos}/{len(views)}) OK v{idx:02d} -> {fname} ({dt:.1f}s, {sz / 1024:.1f} KB)", flush=True)
        existing[fname] = {
            "view_id": idx,
            "camera": cam_name,
            "file": fname,
            "skipped": False,
            "seconds": dt,
            "size_bytes": sz,
            "worker_log": los_line,
        }

    timings_list = [existing[k] for k in sorted(existing.keys())]
    summary = {
        "mode": "CPU_LOCAL_SUBPROCESS",
        "module": "M6",
        "backend": "CPU",
        "use_persistent_data": False,
        "blend_filepath": str(blend_path),
        "out_dir": str(out_dir),
        "resolution_x": int(args.width),
        "resolution_y": int(args.height),
        "samples": int(args.samples),
        "noise_threshold": float(args.noise_threshold),
        "camera_count": len(timings_list),
        "total_seconds": round(time.monotonic() - t_batch0, 2),
        "rendered_files": sorted(existing.keys()),
        "timings": timings_list,
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[M6 QA] Batch finished in {summary['total_seconds']:.1f}s -> {summary_path}", flush=True)
    return 0


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="QA Cycles CPU local 480p (1 cámara por subproceso) M6.")
    p.add_argument("--worker", action="store_true")
    p.add_argument("--view", type=int, default=0)
    p.add_argument("--views", default="all")
    p.add_argument(
        "--blend",
        default="escenas/trabajo/M6_auditoria_rao_pb/escena_rao_pb_m6.blend",
    )
    p.add_argument("--out-dir", default="renders/trabajo/M6_qa")
    p.add_argument("--width", type=int, default=854)
    p.add_argument("--height", type=int, default=480)
    p.add_argument("--samples", type=int, default=18)
    p.add_argument("--noise-threshold", type=float, default=0.06)
    p.add_argument("--skip-existing", action="store_true")
    p.add_argument("--blender-bin", default="blender")
    args = p.parse_args(argv)
    if args.worker:
        return _run_blender_worker(args)
    return _run_orchestrator(args)


if __name__ == "__main__":
    raise SystemExit(main())
