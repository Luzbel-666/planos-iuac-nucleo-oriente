"""
scripts/realismo/benchmark_y_qa_v2_t4.py

Corre DENTRO de la sesión Colab GPU T4 (`colab exec -s storyboard_t4 --timeout 900 -f ...`):
  1. Verifica GPU T4, Blender 4.5.9 LTS y `/content/09_MAESTRO_REALISMO.blend`.
  2. Aplica `/content/aplicar_lookdev_fotorrealista_v2.py` en Blender 4.5.9 LTS
     generando `/content/09_MAESTRO_REALISMO_v2_qa.blend` (no toca el original
     ni en Drive ni en `/content/09_MAESTRO_REALISMO.blend`).
  3. Ejecuta Benchmark A/B (`1280x720`, `32 spp`, `filter_width=1.00`):
     - Exterior (`v2_2`): `(light_tree=True/False) x (tile_size=512/1024)`
     - Interior (`v4_1` recepción PB): `(light_tree=True/False) x (tile_size=512/1024)`
  4. Renderiza 4 tomas QA 2K (`2560x1440`, `40 spp`, `filter_width=1.00`,
     `AgX - Medium High Contrast`, DoF físico, Area Lights con spread, Lookdev v2):
     - `qa_v2_01_ext_fachada_baer_2k.png`
     - `qa_v2_02_ext_aerea_golden_2k.png`
     - `qa_v2_03_int_pb_recepcion_2k.png`
     - `qa_v2_04_int_pb_auditorio_2k.png`
  5. Respalda todo en `/content/drive/MyDrive/Planos IUAC/renders/trabajo/00_realismo_qa/lookdev_v2_qa_2k/`.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

B45_DIR = Path("/content/blender45")
B45_BIN = B45_DIR / "blender"
B45_URL = "https://download.blender.org/release/Blender4.5/blender-4.5.9-linux-x64.tar.xz"
DRIVE_ROOT = Path("/content/drive/MyDrive/Planos IUAC")
DRIVE_BLEND = DRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
LOCAL_BLEND = Path("/content/09_MAESTRO_REALISMO.blend")
LOCAL_BLEND_V2 = Path("/content/09_MAESTRO_REALISMO_v2_qa.blend")
LOOKDEV_V2_PY = Path("/content/aplicar_lookdev_fotorrealista_v2.py")
GOLDEN_HDRI = Path("/content/storyboard_assets/qwantani_late_afternoon_puresky_2k.exr")
OUT_LOCAL = Path("/content/lookdev_v2_qa_2k")
OUT_DRIVE = DRIVE_ROOT / "renders" / "trabajo" / "00_realismo_qa" / "lookdev_v2_qa_2k"
UA = {"User-Agent": "Mozilla/5.0"}


def ensure_env() -> None:
    gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], capture_output=True, text=True)
    print(f"[QA_V2] GPU: {gpu.stdout.strip()}", flush=True)
    if gpu.returncode != 0 or not gpu.stdout.strip():
        raise RuntimeError("No hay GPU NVIDIA en la sesión Colab.")

    if not B45_BIN.is_file():
        print("[QA_V2] Instalando Blender 4.5.9 LTS...", flush=True)
        tar_p = Path("/content/blender-4.5.9.tar.xz")
        subprocess.run(["wget", "-q", "-O", str(tar_p), B45_URL], check=True)
        B45_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-xf", str(tar_p), "-C", str(B45_DIR), "--strip-components=1"], check=True)
        tar_p.unlink(missing_ok=True)
    ver = subprocess.run([str(B45_BIN), "--version"], capture_output=True, text=True, check=True)
    print(f"[QA_V2] {ver.stdout.splitlines()[0]}", flush=True)

    if not LOCAL_BLEND.is_file():
        if not DRIVE_BLEND.is_file():
            raise FileNotFoundError(f"No existe ni {LOCAL_BLEND} ni {DRIVE_BLEND}")
        print(f"[QA_V2] Copiando {DRIVE_BLEND.name} a /content/...", flush=True)
        shutil.copy2(DRIVE_BLEND, LOCAL_BLEND)
    print(f"[QA_V2] Blend base local: {LOCAL_BLEND.stat().st_size / 1048576:.1f} MB", flush=True)

    if not LOOKDEV_V2_PY.is_file():
        raise FileNotFoundError(f"Sube primero aplicar_lookdev_fotorrealista_v2.py a {LOOKDEV_V2_PY}")

    if not GOLDEN_HDRI.is_file() or GOLDEN_HDRI.stat().st_size < 100_000:
        GOLDEN_HDRI.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request("https://api.polyhaven.com/files/qwantani_late_afternoon_puresky", headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
        url = data["hdri"]["2k"]["exr"]["url"]
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
            GOLDEN_HDRI.write_bytes(r.read())
        print(f"[QA_V2] Golden HDRI listo ({GOLDEN_HDRI.stat().st_size // 1024} KB)", flush=True)


BLENDER_BENCH_AND_QA = r'''
import argparse
import ctypes
import gc
import json
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

OUT_DIR = Path("/content/lookdev_v2_qa_2k")
OUT_DIR.mkdir(parents=True, exist_ok=True)
GOLDEN_HDRI_PATH = "/content/storyboard_assets/qwantani_late_afternoon_puresky_2k.exr"

_argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
_ap = argparse.ArgumentParser()
_ap.add_argument("--phase", choices=["ext", "int"], required=True)
PHASE = _ap.parse_args(_argv).phase


def mem_mb():
    rss = hwm = -1.0
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                rss = round(int(line.split()[1]) / 1024.0, 1)
            elif line.startswith("VmHWM:"):
                hwm = round(int(line.split()[1]) / 1024.0, 1)
    except Exception:
        pass
    return rss, hwm


def trim_ram():
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass


def setup_gpu(scene):
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    prefs = bpy.context.preferences.addons["cycles"].preferences
    backend_used = "CPU"
    gpus = []
    for backend in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            found = [d for d in prefs.devices if d.type == backend]
            if found:
                for d in prefs.devices:
                    d.use = (d.type == backend)
                    if d.use:
                        gpus.append(d.name)
                backend_used = backend
                break
        except Exception:
            pass
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU" if backend_used != "CPU" else "CPU"
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.030
    if hasattr(scene.cycles, "adaptive_min_samples"):
        scene.cycles.adaptive_min_samples = 16
    scene.cycles.use_animated_seed = True
    if hasattr(scene.cycles, "pixel_filter_type"):
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    if hasattr(scene.cycles, "filter_width"):
        scene.cycles.filter_width = 1.00
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    if hasattr(scene.cycles, "denoising_prefilter"):
        scene.cycles.denoising_prefilter = "ACCURATE"
    if hasattr(scene.cycles, "denoising_use_gpu"):
        scene.cycles.denoising_use_gpu = True
    scene.cycles.use_auto_tile = True
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = 0
    scene.render.simplify_subdivision_render = 0
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    if scene.view_layers:
        scene.view_layers[0].use_pass_mist = True
    print(f"[QA_BL] Backend={backend_used} {gpus} | AgX={scene.view_settings.view_transform}/{scene.view_settings.look}", flush=True)
    return backend_used, gpus


def snapshot_cols(scene):
    ex, hr = {}, {}
    def walk(lc):
        ex[lc.name] = bool(lc.exclude)
        hr[lc.name] = bool(lc.collection.hide_render)
        for ch in lc.children:
            walk(ch)
    walk(scene.view_layers[0].layer_collection)
    return ex, hr


def set_zone(scene, zone, snap_ex, snap_hr):
    def should_ex(name, parent_ex):
        if parent_ex:
            return True
        nl = name.lower()
        if name == "Scene Collection":
            return False
        if zone in ("exterior_day", "exterior_golden"):
            return any(k in nl for k in ("m1_pa_", "m5_", "pb_ala_este_02b", "m6_", "m2_twr_interior", "07b_int_", "realismo_volumetria_hero"))
        if zone == "pb_02b":
            return any(k in nl for k in (
                "m5_", "m1_pa_", "m2_twr_interior", "entorno_50km",
                "grama_3d", "terreno_modulos", "pantano", "cerros", "hangar",
                "m4_", "m3_", "bismarckia", "cerca", "garita", "vias_acceso",
                "carport", "vehic", "auto", "estacionamiento", "deportiv",
                "horizonte", "conas", "postes", "flora", "arbol", "palma",
                "realismo_cloud_gobo", "realismo_volumetria_hero",
            ))
        return False

    def walk(lc, parent_ex=False):
        name = lc.name
        if name == "Scene Collection":
            for ch in lc.children:
                walk(ch, False)
            return
        nl = name.lower()
        force_keep = (zone == "pb_02b" and "pb_ala_este_02b" in nl) or (zone in ("exterior_day", "exterior_golden") and "realismo_cloud_gobo" in nl)
        ex = should_ex(name, parent_ex)
        lc.exclude = False if force_keep else (snap_ex.get(name, False) or ex)
        lc.collection.hide_render = False if force_keep else (snap_hr.get(name, False) or ex)
        for ch in lc.children:
            walk(ch, lc.exclude)

    walk(scene.view_layers[0].layer_collection, False)
    bpy.context.view_layer.update()


def world_snap(scene):
    info = {"nodes": [], "sun": None}
    w = scene.world
    if w and w.use_nodes and w.node_tree:
        for n in w.node_tree.nodes:
            if n.type == "TEX_ENVIRONMENT":
                info["nodes"].append((n, n.image))
            elif n.type == "BACKGROUND" and n.inputs["Color"].is_linked and n.inputs["Color"].links[0].from_node.type == "TEX_ENVIRONMENT":
                info["bg"] = (n, float(n.inputs["Strength"].default_value))
            elif n.type == "MAPPING":
                info["mapping"] = (n, n.inputs["Rotation"].default_value[:])
    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun and sun.type == "LIGHT":
        info["sun"] = (sun, sun.rotation_euler.copy(), float(sun.data.energy), tuple(sun.data.color), float(sun.data.angle))
    return info


def set_golden(snap, active, rot_z_deg=120.0):
    if active and Path(GOLDEN_HDRI_PATH).is_file():
        img = bpy.data.images.load(GOLDEN_HDRI_PATH, check_existing=True)
        for cs in ("Linear Rec.709", "Linear", "Non-Color"):
            try:
                img.colorspace_settings.name = cs
                break
            except Exception:
                pass
        for n, _ in snap["nodes"]:
            n.image = img
        if "bg" in snap:
            snap["bg"][0].inputs["Strength"].default_value = 0.90
        if "mapping" in snap:
            rx, ry, _ = snap["mapping"][1]
            snap["mapping"][0].inputs["Rotation"].default_value = (rx, ry, math.radians(rot_z_deg))
        if snap["sun"]:
            sun = snap["sun"][0]
            sun_dir_to_sky = Vector((-0.78, 0.35, 0.22)).normalized()
            sun.rotation_euler = (-sun_dir_to_sky).to_track_quat("-Z", "Y").to_euler()
            sun.data.energy = 4.2
            sun.data.color = (1.0, 0.72, 0.42)
            sun.data.angle = math.radians(1.6)
    else:
        for n, orig_img in snap["nodes"]:
            n.image = orig_img
        if "bg" in snap:
            snap["bg"][0].inputs["Strength"].default_value = snap["bg"][1]
        if "mapping" in snap:
            snap["mapping"][0].inputs["Rotation"].default_value = snap["mapping"][1]
        if snap["sun"]:
            sun, rot, e, c, a = snap["sun"]
            sun.rotation_euler = rot
            sun.data.energy = e
            sun.data.color = c
            sun.data.angle = a
    bpy.context.view_layer.update()


def make_cam(scene, name, loc, tgt, lens, fstop):
    cd = bpy.data.cameras.get(name) or bpy.data.cameras.new(name)
    cd.lens = float(lens)
    cd.sensor_width = 36.0
    cd.clip_start = 0.08
    cd.clip_end = 60000.0
    cd.dof.use_dof = True
    cd.dof.aperture_blades = 9
    cd.dof.aperture_fstop = float(fstop)
    cd.dof.focus_distance = max(1.0, (Vector(tgt) - Vector(loc)).length)
    co = bpy.data.objects.get(name)
    if co is None:
        co = bpy.data.objects.new(name, cd)
        scene.collection.objects.link(co)
    co.data = cd
    co.location = Vector(loc)
    co.rotation_euler = (Vector(tgt) - co.location).to_track_quat("-Z", "Y").to_euler()
    return co


def set_grain_for_zone(scene, is_ext):
    if scene.use_nodes and scene.node_tree:
        gm = scene.node_tree.nodes.get("IUAC_LD2_GrainMix")
        if gm is not None:
            gm.mute = False
            gm.blend_type = "OVERLAY" if is_ext else "LINEAR_LIGHT"
            gm.inputs[0].default_value = 0.012 if is_ext else 0.016


def stats_png(path):
    img = bpy.data.images.load(str(path), check_existing=False)
    try:
        px = img.pixels[:]
        n = len(px) // 4
        step = max(1, n // 2000)
        s = mx = 0.0
        cnt = 0
        for i in range(0, n, step):
            b = i * 4
            r, g, bl = px[b], px[b + 1], px[b + 2]
            s += (r + g + bl) / 3.0
            mx = max(mx, r, g, bl)
            cnt += 1
        return round(s / max(1, cnt), 4), round(mx, 4)
    finally:
        bpy.data.images.remove(img)


def main():
    scene = bpy.context.scene
    backend, gpus = setup_gpu(scene)
    root = bpy.data.objects["INT_FINAL_Edificio_IUAC_Root"]
    R = root.matrix_world.copy()
    ri = R.inverted()
    def bw(x, y, z):
        return R @ Vector((x, y, z))

    snap_ex, snap_hr = snapshot_cols(scene)
    ws = world_snap(scene)

    # Detectar centro exacto de sillas del Auditorio en local-B
    aud_pts = []
    for o in bpy.data.objects:
        if o.name.startswith("Auditorio_Silla_") and o.type == "MESH":
            aud_pts.append(ri @ o.matrix_world.translation)
    if aud_pts:
        ax0, ax1 = min(p.x for p in aud_pts), max(p.x for p in aud_pts)
        ay0, ay1 = min(p.y for p in aud_pts), max(p.y for p in aud_pts)
        az0 = min(p.z for p in aud_pts)
        print(f"[QA_BL] Auditorio_Silla_ count={len(aud_pts)} B X[{ax0:.2f},{ax1:.2f}] Y[{ay0:.2f},{ay1:.2f}] Z0={az0:.2f}", flush=True)
        aud_cam_b = (max(ax0 - 2.0, 2.6), 0.5 * (ay0 + ay1) + 0.15, az0 + 1.80)
        aud_tgt_b = (0.5 * (ax0 + ax1) + 1.8, 0.5 * (ay0 + ay1), az0 + 0.85)
    else:
        aud_cam_b = (3.60, 32.60, 1.82)
        aud_tgt_b = (14.00, 32.60, 1.35)

    # ----------------- 1. BENCHMARK A/B (1280x720, 32 spp) -----------------
    # Separado por subproceso (--phase ext / --phase int) para RAM limpia < 10 GB en T4
    bench_results = []
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.cycles.samples = 32
    scene.render.use_persistent_data = False

    if PHASE == "ext":
        bench_cases = [
            ("exterior_v2_2", "exterior_day", Vector((-92.0, -38.0, 32.0)), Vector((18.0, 18.0, 4.0)), 32.0, 7.1, 6, 3, 3, 4, "1024", True),
        ]
    else:
        bench_cases = [
            ("interior_pb_v4_1", "pb_02b", bw(7.80, 1.15, 1.60), bw(6.45, 7.60, 1.42), 20.0, 3.8, 8, 5, 4, 6, "1024", False),
        ]

    for label, zone, loc, tgt, lens, fstop, mb, db, gb, tb, texl, is_ext in bench_cases:
        set_zone(scene, zone, snap_ex, snap_hr)
        set_golden(ws, False)
        set_grain_for_zone(scene, is_ext)
        scene.cycles.max_bounces = mb
        scene.cycles.diffuse_bounces = db
        scene.cycles.glossy_bounces = gb
        scene.cycles.transmission_bounces = tb
        scene.cycles.transparent_max_bounces = 12
        scene.cycles.texture_limit_render = texl
        cam = make_cam(scene, f"_BENCH_{label}", loc, tgt, lens, fstop)
        scene.camera = cam
        trim_ram()
        for lt in (False, True):
            for ts in (512, 1024):
                scene.cycles.use_light_tree = lt
                scene.cycles.tile_size = ts
                out_p = OUT_DIR / f"_bench_{label}_lt{int(lt)}_t{ts}.png"
                scene.render.filepath = str(out_p)
                t0 = time.time()
                bpy.ops.render.render(write_still=True)
                dt = round(time.time() - t0, 2)
                rss, hwm = mem_mb()
                row = {"case": label, "zone": zone, "light_tree": lt, "tile_size": ts, "seconds": dt, "ram_rss_mb": rss, "ram_peak_mb": hwm}
                bench_results.append(row)
                print(f"[BENCH] {label} | lt={lt} | tile={ts} -> {dt:.2f}s | RAM={rss}/{hwm}MB", flush=True)
                out_p.unlink(missing_ok=True)

    # ----------------- 2. 4 RENDERS QA 2K (2560x1440, 40 spp) -----------------
    scene.render.resolution_x = 2560
    scene.render.resolution_y = 1440
    scene.cycles.samples = 40
    scene.cycles.filter_width = 1.00

    if PHASE == "ext":
        qa_shots = [
            ("qa_v2_01_ext_fachada_baer_2k.png", "exterior_day", False, bw(-1.5, -18.0, 2.8), bw(-3.0, 28.0, 13.8), 26.0, 5.0, "1024", 0.0),
            ("qa_v2_02_ext_aerea_golden_2k.png", "exterior_golden", True, Vector((-95.0, 48.0, 44.0)), Vector((75.0, -25.0, 6.0)), 26.0, 7.1, "1024", 0.05),
        ]
    else:
        qa_shots = [
            ("qa_v2_03_int_pb_recepcion_2k.png", "pb_02b", False, bw(7.80, 1.15, 1.60), bw(6.45, 7.60, 1.42), 20.0, 3.8, "1024", -0.10),
            ("qa_v2_04_int_pb_auditorio_2k.png", "pb_02b", False, bw(*aud_cam_b), bw(*aud_tgt_b), 20.0, 3.8, "1024", 0.0),
        ]
    qa_results = []
    cur_zone = None
    for fn, zone, use_gold, loc, tgt, lens, fstop, texl, exp in qa_shots:
        is_ext = zone in ("exterior_day", "exterior_golden")
        if zone != cur_zone:
            scene.render.use_persistent_data = False
            set_zone(scene, zone, snap_ex, snap_hr)
            trim_ram()
            cur_zone = zone
        else:
            scene.render.use_persistent_data = (zone != "pb_02b")
        set_golden(ws, use_gold, rot_z_deg=120.0)
        set_grain_for_zone(scene, is_ext)
        if is_ext:
            scene.cycles.max_bounces = 6
            scene.cycles.diffuse_bounces = 3
            scene.cycles.glossy_bounces = 3
            scene.cycles.transmission_bounces = 4
            scene.cycles.use_light_tree = False
            scene.cycles.tile_size = 1024
        else:
            scene.cycles.max_bounces = 8
            scene.cycles.diffuse_bounces = 5
            scene.cycles.glossy_bounces = 4
            scene.cycles.transmission_bounces = 6
            scene.cycles.use_light_tree = False
            scene.cycles.tile_size = 1024
        scene.cycles.transparent_max_bounces = 12
        scene.cycles.texture_limit_render = texl
        scene.view_settings.exposure = exp

        cam = make_cam(scene, f"_QA2K_{fn}", loc, tgt, lens, fstop)
        scene.camera = cam
        out_p = OUT_DIR / fn
        scene.render.filepath = str(out_p)
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        dt = round(time.time() - t0, 2)
        mv, mx = stats_png(out_p)
        sz_kb = round(out_p.stat().st_size / 1024.0, 1)
        rss, hwm = mem_mb()
        print(f"[QA2K_DONE] {fn} -> {dt:.1f}s | {sz_kb:.0f} KB | mean={mv} max={mx} | RAM={rss}/{hwm}MB", flush=True)
        qa_results.append({"file": fn, "zone": zone, "seconds": dt, "size_kb": sz_kb, "mean": mv, "max": mx, "tex_limit": texl, "fstop": fstop})

    report_p = OUT_DIR / f"benchmark_t4_{PHASE}.json"
    report = {
        "phase": PHASE,
        "blender_version": bpy.app.version_string,
        "backend": backend,
        "gpus": gpus,
        "benchmark_720p_32spp": bench_results,
        "qa_2k_40spp": qa_results,
    }
    report_p.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[QA_BL] PHASE {PHASE} SAVED -> {report_p.name}", flush=True)


if __name__ == "__main__":
    main()
'''


def main() -> None:
    ensure_env()
    OUT_LOCAL.mkdir(parents=True, exist_ok=True)

    # 1. Aplicar Lookdev v2 en Blender 4.5.9 LTS sobre copia local /content/09_MAESTRO_REALISMO_v2_qa.blend
    print("[QA_V2] Aplicando Lookdev v2 en Blender 4.5.9 LTS...", flush=True)
    proc = subprocess.Popen(
        [
            str(B45_BIN), "-b", "--factory-startup",
            "--python-exit-code", "1",
            "--python", str(LOOKDEV_V2_PY),
            "--", "--in-blender", "--blend", str(LOCAL_BLEND), "--out", str(LOCAL_BLEND_V2),
        ],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
    )
    assert proc.stdout is not None
    tail = []
    for line in proc.stdout:
        s = line.rstrip("\r\n")
        tail.append(s)
        if len(tail) > 40:
            tail.pop(0)
        if any(k in s for k in ("[lookdev_v2]", "Saved:", "Error", "Traceback", "AssertionError")):
            print(s, flush=True)
    rc = proc.wait()
    if rc != 0:
        print("=== TAIL ===\n" + "\n".join(tail), flush=True)
        raise RuntimeError(f"Lookdev v2 falló rc={rc}")

    # 2. Benchmark A/B + 4 renders QA 2K en 2 subprocesos limpios (ext, int)
    inner = Path("/content/bench_qa_v2_inner.py")
    inner.write_text(BLENDER_BENCH_AND_QA, encoding="utf-8")
    merged_bench = []
    merged_qa = []
    for phase in ("ext", "int"):
        print(f"[QA_V2] Lanzando subproceso limpio --phase {phase}...", flush=True)
        proc2 = subprocess.Popen(
            [
                str(B45_BIN), "-b", "--factory-startup",
                str(LOCAL_BLEND_V2),
                "--python-exit-code", "1",
                "--python", str(inner),
                "--", "--phase", phase,
            ],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
        )
        assert proc2.stdout is not None
        tail2 = []
        for line in proc2.stdout:
            s = line.rstrip("\r\n")
            tail2.append(s)
            if len(tail2) > 50:
                tail2.pop(0)
            if any(k in s for k in ("[QA_BL]", "[BENCH]", "[QA2K_DONE]", "Error", "Traceback", "OOM", "Killed")):
                print(s, flush=True)
        rc2 = proc2.wait()
        if rc2 != 0:
            print("=== TAIL ===\n" + "\n".join(tail2), flush=True)
            raise RuntimeError(f"Bench/QA phase={phase} falló rc={rc2}")
        rp = OUT_LOCAL / f"benchmark_t4_{phase}.json"
        if rp.is_file():
            data = json.loads(rp.read_text(encoding="utf-8"))
            merged_bench.extend(data.get("benchmark_720p_32spp", []))
            merged_qa.extend(data.get("qa_2k_40spp", []))

    (OUT_LOCAL / "benchmark_t4_results.json").write_text(
        json.dumps({"benchmark_720p_32spp": merged_bench, "qa_2k_40spp": merged_qa}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print("[QA_V2] Resumen combinado guardado -> benchmark_t4_results.json", flush=True)

    if DRIVE_ROOT.is_dir():
        OUT_DRIVE.mkdir(parents=True, exist_ok=True)
        for p in sorted(OUT_LOCAL.glob("*")):
            if p.is_file():
                shutil.copy2(p, OUT_DRIVE / p.name)
        print(f"[QA_V2] Respaldo en Drive OK -> {OUT_DRIVE}", flush=True)
    print("[QA_V2] LISTO!", flush=True)


if __name__ == "__main__":
    main()
