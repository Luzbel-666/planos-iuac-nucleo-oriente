"""
scripts/storyboard/render_storyboard_t4.py

Renderiza en Google Colab GPU T4 (Blender 4.5.9 LTS + AgX - Medium High Contrast
+ Cycles OPTIX/CUDA + OPENIMAGEDENOISE) las 26 tomas veridicas reales de
`09_MAESTRO_REALISMO.blend` (ESTRICTAMENTE SOLO LECTURA — jamas modifica ni
sobrescribe el .blend) para el Storyboard Tecnico HTML del IUAC.

Uso:
    colab exec -s storyboard_t4 --timeout 1200 -f scripts/storyboard/render_storyboard_t4.py

Variables de entorno opcionales:
    SB_ONLY="v3_4,v5_2"   -> Re-renderiza solo esas vinetas
    SB_SPP="40"           -> Muestras Cycles (default: 40)
    SB_RES="2560x1440"    -> Resolucion (default: 2560x1440, 2K 16:9)
    SB_FILTER_WIDTH="1.00"-> Pixel filter width Blackman-Harris (default: 1.00)
    SB_DOF="1"            -> Depth of Field fisico (default: 1)
    SB_NO_COPY="1"        -> No sobrescribe si ya existe PNG > 50 KB
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

B45_DIR = Path("/content/blender45")
B45_BIN = B45_DIR / "blender"
B45_URL = "https://download.blender.org/release/Blender4.5/blender-4.5.9-linux-x64.tar.xz"
DRIVE_ROOT = Path("/content/drive/MyDrive/Planos IUAC")
DRIVE_BLEND = DRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
LOCAL_BLEND = Path("/content/09_MAESTRO_REALISMO.blend")
ASSETS_DIR = Path("/content/storyboard_assets")
GOLDEN_HDRI = ASSETS_DIR / "qwantani_late_afternoon_puresky_2k.exr"
OUT_LOCAL = Path("/content/storyboard_raw")
OUT_DRIVE = DRIVE_ROOT / "renders" / "storyboard" / "raw"
UA = {"User-Agent": "Mozilla/5.0"}


def check_gpu() -> None:
    print("[SB_T4] Verificando GPU NVIDIA...", flush=True)
    res = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
        capture_output=True,
        text=True,
    )
    print(f"[SB_T4] GPU: {res.stdout.strip()} {res.stderr.strip()}", flush=True)
    if res.returncode != 0 or not res.stdout.strip():
        raise RuntimeError("No se detecto GPU NVIDIA en Colab — abortando (sin fallback CPU).")
    free = subprocess.run(["free", "-h"], capture_output=True, text=True)
    print(free.stdout.strip(), flush=True)


def ensure_pillow() -> None:
    try:
        import PIL  # noqa: F401
        print("[SB_T4] Pillow OK", flush=True)
    except ImportError:
        print("[SB_T4] Instalando Pillow...", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "Pillow"], check=True)


def ensure_blender45() -> None:
    if not B45_BIN.is_file():
        t0 = time.time()
        print("[SB_T4] Descargando e instalando Blender 4.5.9 LTS en /content/blender45 ...", flush=True)
        tar_p = Path("/content/blender-4.5.9.tar.xz")
        subprocess.run(["wget", "-q", "-O", str(tar_p), B45_URL], check=True)
        B45_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-xf", str(tar_p), "-C", str(B45_DIR), "--strip-components=1"], check=True)
        tar_p.unlink(missing_ok=True)
        print(f"[SB_T4] Blender 4.5.9 LTS listo en {time.time() - t0:.1f}s", flush=True)
    ver = subprocess.run([str(B45_BIN), "--version"], capture_output=True, text=True)
    if ver.returncode != 0:
        subprocess.run(["apt-get", "update", "-qq"], check=True)
        subprocess.run(
            [
                "apt-get", "install", "-y", "-qq",
                "libxrender1", "libxi6", "libxxf86vm1", "libxfixes3", "libgl1", "libegl1", "xvfb",
            ],
            check=True,
        )
        ver = subprocess.run([str(B45_BIN), "--version"], capture_output=True, text=True, check=True)
    print("[SB_T4] " + ver.stdout.splitlines()[0], flush=True)


def ensure_golden_hdri() -> None:
    if GOLDEN_HDRI.is_file() and GOLDEN_HDRI.stat().st_size > 100_000:
        print(f"[SB_T4] HDRI golden ya existe: {GOLDEN_HDRI.stat().st_size / 1024:.0f} KB", flush=True)
        return
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    print("[SB_T4] Descargando HDRI golden Poly Haven (qwantani_late_afternoon_puresky 2k)...", flush=True)
    req = urllib.request.Request("https://api.polyhaven.com/files/qwantani_late_afternoon_puresky", headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode("utf-8"))
    url = data["hdri"]["2k"]["exr"]["url"]
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
        GOLDEN_HDRI.write_bytes(r.read())
    print(f"[SB_T4] HDRI golden OK: {GOLDEN_HDRI.stat().st_size / 1024:.0f} KB", flush=True)


def sync_blend() -> None:
    if not DRIVE_BLEND.is_file():
        raise FileNotFoundError(f"No se encontro {DRIVE_BLEND}. Verifica drivemount.")
    if LOCAL_BLEND.is_file() and LOCAL_BLEND.stat().st_size == DRIVE_BLEND.stat().st_size:
        print(f"[SB_T4] Blend local ya actualizado: {LOCAL_BLEND.stat().st_size / 1048576:.1f} MB", flush=True)
        return
    t0 = time.time()
    print(f"[SB_T4] Copiando {DRIVE_BLEND.name} ({DRIVE_BLEND.stat().st_size / 1048576:.1f} MB) a SSD local...", flush=True)
    shutil.copy2(DRIVE_BLEND, LOCAL_BLEND)
    print(f"[SB_T4] Copia lista en {time.time() - t0:.1f}s", flush=True)


BLENDER_INNER = r'''
import ctypes
import gc
import json
import math
import os
import sys
import time
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

OUT_DIR = Path("/content/storyboard_raw")
OUT_DIR.mkdir(parents=True, exist_ok=True)
GOLDEN_HDRI_PATH = "/content/storyboard_assets/qwantani_late_afternoon_puresky_2k.exr"

ONLY_ENV = os.environ.get("SB_ONLY", "").strip()
ONLY_SET = {x.strip().lower() for x in ONLY_ENV.split(",") if x.strip()}
SKIP_EXISTING = os.environ.get("SB_SKIP_EXISTING", "0").strip() == "1"
SPP = int(os.environ.get("SB_SPP", "40") or "40")
RES_STR = os.environ.get("SB_RES", "2560x1440").strip().lower()
RES_X, RES_Y = [int(v) for v in RES_STR.split("x")]
FILTER_WIDTH = float(os.environ.get("SB_FILTER_WIDTH", "1.00") or "1.00")
DOF_ENABLED = os.environ.get("SB_DOF", "1").strip() != "0"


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


def setup_gpu_and_agx(scene):
    # Blender 4.5.9 LTS + AgX - Medium High Contrast
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    prefs = bpy.context.preferences.addons["cycles"].preferences
    backend_used = "CPU"
    gpus_used = []
    for backend in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            gpus = [d for d in prefs.devices if d.type == backend]
            if gpus:
                for d in prefs.devices:
                    d.use = (d.type == backend)
                    if d.use:
                        gpus_used.append(f"{d.name} ({d.type})")
                backend_used = backend
                break
        except Exception as e:
            print(f"[SB_BL] Backend {backend} no disp: {e}", flush=True)

    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU" if backend_used != "CPU" else "CPU"
    scene.cycles.samples = SPP
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.030
    if hasattr(scene.cycles, "adaptive_min_samples"):
        scene.cycles.adaptive_min_samples = min(16, SPP)
    scene.cycles.use_animated_seed = True
    if hasattr(scene.cycles, "pixel_filter_type"):
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    if hasattr(scene.cycles, "filter_width"):
        scene.cycles.filter_width = FILTER_WIDTH
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        if hasattr(scene.cycles, "denoising_prefilter"):
            scene.cycles.denoising_prefilter = "ACCURATE"
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = True
    except Exception as e:
        print(f"[SB_BL] WARN OIDN: {e}", flush=True)

    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 12
    if hasattr(scene.cycles, "volume_bounces"):
        scene.cycles.volume_bounces = 0
    if hasattr(scene.cycles, "use_light_tree"):
        scene.cycles.use_light_tree = True
    if hasattr(scene.cycles, "texture_limit_render"):
        scene.cycles.texture_limit_render = "1024"
    scene.cycles.use_auto_tile = True
    scene.cycles.tile_size = 512
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = 0
    scene.render.simplify_subdivision_render = 0
    scene.render.use_persistent_data = True
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    scene.render.resolution_x = RES_X
    scene.render.resolution_y = RES_Y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    if scene.view_layers:
        scene.view_layers[0].use_pass_mist = True
    print(
        f"[SB_BL] Blender={bpy.app.version_string} | CM={scene.view_settings.view_transform}/{scene.view_settings.look} | "
        f"Backend={backend_used} {gpus_used} | OIDN | {RES_X}x{RES_Y} | {SPP} spp | filter={FILTER_WIDTH} | dof={DOF_ENABLED}",
        flush=True,
    )
    return backend_used


def apply_zone_cycles_profile(scene, zone, sid=""):
    """Aplica presupuesto de rebotes, Light Tree, tile size, limite de texturas y grano por zona."""
    is_ext = zone in ("exterior_day", "exterior_golden")
    if is_ext:
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 3
        scene.cycles.glossy_bounces = 3
        scene.cycles.transmission_bounces = 4
        scene.cycles.transparent_max_bounces = 12
        if hasattr(scene.cycles, "volume_bounces"):
            scene.cycles.volume_bounces = 0
        if hasattr(scene.cycles, "use_light_tree"):
            scene.cycles.use_light_tree = False
        scene.cycles.tile_size = 1024
        if hasattr(scene.cycles, "texture_limit_render"):
            scene.cycles.texture_limit_render = "2048" if (sid == "v4_2" and RES_X < 2000) else "1024"
    else:
        scene.cycles.max_bounces = 8
        scene.cycles.diffuse_bounces = 5
        scene.cycles.glossy_bounces = 4
        scene.cycles.transmission_bounces = 6
        scene.cycles.transparent_max_bounces = 12
        if hasattr(scene.cycles, "volume_bounces"):
            scene.cycles.volume_bounces = 0
        if hasattr(scene.cycles, "use_light_tree"):
            # Benchmark Tesla T4 2026-12-26: lt=False + tile=1024 gano en ext (-12.8%) y pb_02b (-9.7%)
            scene.cycles.use_light_tree = (zone not in ("pb_02b",))
        scene.cycles.tile_size = 1024
        if hasattr(scene.cycles, "texture_limit_render"):
            # pb_02b tiene cientos de texturas 4K: 1024 evita OOM en Colab T4 (12.7 GB RAM)
            scene.cycles.texture_limit_render = "1024" if zone == "pb_02b" else "2048"

    if scene.use_nodes and scene.node_tree:
        gm = scene.node_tree.nodes.get("IUAC_LD2_GrainMix")
        if gm is not None:
            gm.mute = False
            gm.blend_type = "OVERLAY" if is_ext else "LINEAR_LIGHT"
            gm.inputs[0].default_value = 0.012 if is_ext else 0.016
    print(
        f"[SB_BL] Perfil Cycles ({zone}) | bounces={scene.cycles.max_bounces}/{scene.cycles.diffuse_bounces} "
        f"| light_tree={getattr(scene.cycles, 'use_light_tree', None)} | tile={scene.cycles.tile_size} | tex={getattr(scene.cycles, 'texture_limit_render', None)}",
        flush=True,
    )


def snapshot_layer_cols(scene):
    snap_ex = {}
    snap_hr = {}

    def walk(lc):
        snap_ex[lc.name] = bool(lc.exclude)
        snap_hr[lc.name] = bool(lc.collection.hide_render)
        for ch in lc.children:
            walk(ch)

    walk(scene.view_layers[0].layer_collection)
    return snap_ex, snap_hr


def set_zone_collections(scene, zone, snap_ex, snap_hr):
    """Excluye colecciones pesadas fuera de la zona activa para mantener RAM < 9 GB en T4."""
    def should_exclude(name, parent_ex):
        if parent_ex:
            return True
        nl = name.lower()
        if name == "Scene Collection":
            return False
        if zone in ("exterior_day", "exterior_golden"):
            if any(k in nl for k in ("m1_pa_", "m5_", "pb_ala_este_02b", "m6_", "m2_twr_interior", "07b_int_", "realismo_volumetria_hero")):
                return True
            return False
        if zone == "staircase_pa":
            if any(k in nl for k in (
                "m5_", "pb_ala_este_02b", "m6_", "m2_twr_interior", "entorno_50km",
                "grama_3d", "terreno_modulos", "pantano", "cerros", "hangar",
                "m4_", "m3_", "bismarckia", "cerca", "garita", "vias_acceso",
                "carport", "vehic", "auto", "estacionamiento", "deportiv",
                "horizonte", "conas", "postes", "flora", "arbol", "palma",
                "realismo_cloud_gobo",
            )):
                return True
            return False
        if zone == "pb_02b":
            if any(k in nl for k in (
                "m5_", "m1_pa_", "m2_twr_interior", "entorno_50km",
                "grama_3d", "terreno_modulos", "pantano", "cerros", "hangar",
                "m4_", "m3_", "bismarckia", "cerca", "garita", "vias_acceso",
                "carport", "vehic", "auto", "estacionamiento", "deportiv",
                "horizonte", "conas", "postes", "flora", "arbol", "palma",
                "realismo_cloud_gobo", "realismo_volumetria_hero",
            )):
                return True
            return False
        if zone == "app_m5":
            if any(k in nl for k in (
                "pb_ala_este_02b", "m6_", "m1_pa_", "m2_twr_interior", "entorno_50km",
                "grama_3d", "terreno_modulos", "pantano", "cerros", "hangar",
                "m4_", "m3_", "bismarckia", "cerca", "garita", "vias_acceso",
                "carport", "vehic", "auto", "estacionamiento", "deportiv",
                "horizonte", "conas", "postes", "flora", "arbol", "palma",
                "realismo_cloud_gobo",
            )):
                return True
            return False
        if zone == "twr_sim":
            if any(k in nl for k in (
                "pb_ala_este_02b", "m6_", "m1_pa_", "m5_", "entorno_50km",
                "grama_3d", "terreno_modulos", "pantano", "cerros", "m3_",
                "bismarckia", "cerca", "garita", "vias_acceso", "carport",
                "vehic", "auto", "estacionamiento", "deportiv", "conas",
                "realismo_cloud_gobo",
            )):
                return True
            return False
        if zone == "twr_real_golden":
            if any(k in nl for k in ("pb_ala_este_02b", "m6_", "m1_pa_", "m5_")):
                return True
            return False
        return False

    def walk(lc, parent_ex=False):
        name = lc.name
        if name == "Scene Collection":
            for ch in lc.children:
                walk(ch, False)
            return
        nl = name.lower()
        # Respetar estado oculto original salvo las colecciones clave que si queremos visibles en su zona
        base_ex = snap_ex.get(name, False)
        base_hr = snap_hr.get(name, False)
        force_keep = False
        if zone == "pb_02b" and "pb_ala_este_02b" in nl:
            force_keep = True
        if zone in ("twr_sim", "twr_real_golden") and any(k in nl for k in ("m2_twr", "m2_sim_")):
            force_keep = True
        if zone == "app_m5" and "m5_" in nl:
            force_keep = True
        if zone == "staircase_pa" and ("m1_pa_" in nl or "07b_int_" in nl):
            force_keep = True
        if zone in ("exterior_day", "exterior_golden") and "realismo_cloud_gobo" in nl:
            force_keep = True
        if zone in ("staircase_pa", "app_m5", "twr_sim", "twr_real_golden") and "realismo_volumetria_hero" in nl:
            force_keep = True
        if zone == "twr_real_golden" and "realismo_cloud_gobo" in nl:
            force_keep = True
        ex = should_exclude(name, parent_ex)
        if force_keep:
            eff_ex = False
            eff_hr = False
        else:
            eff_ex = base_ex or ex
            eff_hr = base_hr or ex
        lc.exclude = eff_ex
        lc.collection.hide_render = eff_hr
        for ch in lc.children:
            walk(ch, eff_ex)

    walk(scene.view_layers[0].layer_collection, False)
    bpy.context.view_layer.update()


def set_twr_mode(scene, sim_active: bool):
    col_fixed = bpy.data.collections.get("M2_Sim_Hardware_Fijo")
    col_real = bpy.data.collections.get("M2_Sim_Estado_REAL")
    col_sim = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
    if col_fixed:
        col_fixed.hide_viewport = False
        col_fixed.hide_render = False
    if col_real:
        col_real.hide_viewport = sim_active
        col_real.hide_render = sim_active
        for o in list(col_real.all_objects):
            if o is None:
                continue
            try:
                o.hide_viewport = sim_active
                o.hide_render = sim_active
            except Exception:
                pass
    if col_sim:
        col_sim.hide_viewport = not sim_active
        col_sim.hide_render = not sim_active
        for o in list(col_sim.all_objects):
            if o is None:
                continue
            try:
                o.hide_viewport = not sim_active
                o.hide_render = not sim_active
            except Exception:
                pass

    led_mat = bpy.data.materials.get("LED_Techo_Cabina_TWR")
    if led_mat and led_mat.use_nodes and led_mat.node_tree:
        bsdf = next((n for n in led_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and "Emission Strength" in bsdf.inputs and not bsdf.inputs["Emission Strength"].is_linked:
            bsdf.inputs["Emission Strength"].default_value = 0.15 if sim_active else 2.2

    targets = {
        "M2_Luz_Techo_Norte": (0.5, (0.55, 0.78, 1.0)) if sim_active else (18.0, (0.85, 0.92, 1.0)),
        "M2_Luz_Techo_Sur": (0.4, (0.55, 0.78, 1.0)) if sim_active else (14.0, (0.85, 0.92, 1.0)),
        "M2_Luz_Consola_O": (2.6, (0.50, 0.78, 1.0)) if sim_active else (6.5, (0.55, 0.80, 1.0)),
        "M2_Luz_Consola_E": (2.6, (0.50, 0.78, 1.0)) if sim_active else (6.5, (0.55, 0.80, 1.0)),
    }
    for lname, (en, col) in targets.items():
        lo = bpy.data.objects.get(lname)
        if lo and lo.type == "LIGHT":
            lo.hide_render = False
            lo.data.energy = en
            lo.data.color = col
    bpy.context.view_layer.update()


def world_env_snapshot(scene):
    world = scene.world
    info = {"nodes": [], "sun": None}
    if world and world.use_nodes and world.node_tree:
        for n in world.node_tree.nodes:
            if n.type == "TEX_ENVIRONMENT":
                info["nodes"].append((n, n.image))
            elif n.type == "BACKGROUND":
                info["bg"] = (n, float(n.inputs["Strength"].default_value))
            elif n.type == "MAPPING":
                info["mapping"] = (n, n.inputs["Rotation"].default_value[:])
    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun and sun.type == "LIGHT":
        info["sun"] = (
            sun,
            sun.rotation_euler.copy(),
            float(sun.data.energy),
            tuple(sun.data.color),
            float(getattr(sun.data, "angle", 0.01)),
        )
    return info


def apply_golden_world(scene, snap, active: bool, rot_z_deg: float = 0.0):
    if active and Path(GOLDEN_HDRI_PATH).is_file():
        img = bpy.data.images.load(GOLDEN_HDRI_PATH, check_existing=True)
        img.colorspace_settings.name = "Linear" if "Linear" in [i.identifier for i in img.colorspace_settings.bl_rna.properties["name"].enum_items] else "Non-Color"
        # En Blender 4.5 usar Linear Rec.709 si esta disponible
        for cs_name in ("Linear Rec.709", "Linear"):
            try:
                img.colorspace_settings.name = cs_name
                break
            except Exception:
                pass
        for n, _orig_img in snap["nodes"]:
            n.image = img
        if "bg" in snap:
            snap["bg"][0].inputs["Strength"].default_value = 1.25
        if "mapping" in snap:
            rx, ry, _rz = snap["mapping"][1]
            snap["mapping"][0].inputs["Rotation"].default_value = (rx, ry, math.radians(rot_z_deg))
        if snap["sun"]:
            sun, _orig_rot, _orig_e, _orig_c, _orig_a = snap["sun"]
            # Sol bajo (11 deg elevacion) viniendo desde el Oeste/NO iluminando Turimiquire (+X, -Y) con oro calido
            sun_dir_to_sky = Vector((-0.78, 0.35, 0.22)).normalized()
            sun.rotation_euler = (-sun_dir_to_sky).to_track_quat("-Z", "Y").to_euler()
            sun.data.energy = 3.6
            sun.data.color = (1.0, 0.72, 0.42)
            sun.data.angle = math.radians(1.8)
    else:
        for n, orig_img in snap["nodes"]:
            n.image = orig_img
        if "bg" in snap:
            snap["bg"][0].inputs["Strength"].default_value = snap["bg"][1]
        if "mapping" in snap:
            snap["mapping"][0].inputs["Rotation"].default_value = snap["mapping"][1]
        if snap["sun"]:
            sun, orig_rot, orig_e, orig_c, orig_a = snap["sun"]
            sun.rotation_euler = orig_rot
            sun.data.energy = orig_e
            sun.data.color = orig_c
            sun.data.angle = orig_a
    bpy.context.view_layer.update()


def make_cam(scene, name, loc, target, lens=24.0, clip_end=60000.0, fstop=None):
    cd = bpy.data.cameras.get(name) or bpy.data.cameras.new(name)
    cd.lens = float(lens)
    cd.sensor_width = 36.0
    cd.clip_start = 0.08
    cd.clip_end = clip_end
    if DOF_ENABLED and fstop is not None:
        cd.dof.use_dof = True
        cd.dof.aperture_blades = 9
        cd.dof.aperture_fstop = float(fstop)
        cd.dof.focus_distance = max(1.0, (Vector(target) - Vector(loc)).length)
    else:
        cd.dof.use_dof = False
    co = bpy.data.objects.get(name)
    if co is None:
        co = bpy.data.objects.new(name, cd)
        scene.collection.objects.link(co)
    co.data = cd
    co.location = Vector(loc)
    co.rotation_euler = (Vector(target) - co.location).to_track_quat("-Z", "Y").to_euler()
    return co


def add_temp_light(scene, name, loc, energy=80.0, radius=0.45, color=(1.0, 0.96, 0.90), ltype="AREA", size=1.1, spread_deg=105.0, target=None):
    eff_energy = float(energy) * (0.65 if ltype == "AREA" else 1.0)
    ld = bpy.data.lights.new(name, type=ltype)
    ld.energy = eff_energy
    ld.color = color
    if ltype == "POINT":
        ld.shadow_soft_size = radius
    elif ltype == "AREA":
        ld.shape = "SQUARE"
        ld.size = size
        if hasattr(ld, "spread"):
            ld.spread = math.radians(spread_deg)
    lo = bpy.data.objects.new(name, ld)
    lo.location = Vector(loc)
    if target is not None:
        lo.rotation_euler = (Vector(target) - lo.location).to_track_quat("-Z", "Y").to_euler()
    else:
        lo.rotation_euler = (0.0, 0.0, 0.0)
    scene.collection.objects.link(lo)
    return lo


def exact_world_bbox_b(obj, ri):
    if obj.type != "MESH" or not obj.data or len(obj.data.vertices) == 0:
        p = ri @ obj.matrix_world.translation
        return (p.x, p.x, p.y, p.y, p.z, p.z)
    pts = [ri @ (obj.matrix_world @ Vector(c)) for c in obj.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def detect_pb_02b_landmarks(root):
    """Inspecciona PB_Ala_Este_02B_Integrada dinamicamente en local-B."""
    ri = root.matrix_world.inverted()
    pb_col = bpy.data.collections.get("PB_Ala_Este_02B_Integrada")
    info = {
        "has_col": pb_col is not None,
        "laptop_clusters": {},
        "taller_objs": [],
        "door_objs": [],
        "recep_objs": [],
    }
    if pb_col is None:
        print("[SB_BL] WARN: No existe coleccion PB_Ala_Este_02B_Integrada; buscando M6_*", flush=True)
        objs = [o for o in bpy.data.objects if o.type == "MESH" and any("m6_" in c.name.lower() for c in o.users_collection)]
    else:
        objs = [o for o in pb_col.all_objects if o.type == "MESH" and not o.hide_render]

    laptop_pts = []
    engine_pts = []
    wb_pts = []
    for o in objs:
        nl = o.name.lower()
        if "laptop" in nl and "tpl_" not in nl:
            bb = exact_world_bbox_b(o, ri)
            cx, cy, cz = 0.5 * (bb[0] + bb[1]), 0.5 * (bb[2] + bb[3]), 0.5 * (bb[4] + bb[5])
            if 0.0 <= cx <= 35.0 and 0.0 <= cy <= 37.0 and 0.0 <= cz <= 3.6:
                laptop_pts.append((o.name, cx, cy, cz))
        if any(k in nl for k in ("rotary_engine", "turbina", "turbine", "engine_stand", "oscilloscope", "motor")):
            bb = exact_world_bbox_b(o, ri)
            cx, cy, cz = 0.5 * (bb[0] + bb[1]), 0.5 * (bb[2] + bb[3]), 0.5 * (bb[4] + bb[5])
            if 0.0 <= cx <= 35.0 and 0.0 <= cy <= 37.0 and 0.0 <= cz <= 3.6:
                engine_pts.append((o.name, cx, cy, cz, bb))
        if "workbench" in nl or "tool_cart" in nl or "herramienta" in nl:
            bb = exact_world_bbox_b(o, ri)
            cx, cy, cz = 0.5 * (bb[0] + bb[1]), 0.5 * (bb[2] + bb[3]), 0.5 * (bb[4] + bb[5])
            if 0.0 <= cx <= 35.0 and 0.0 <= cy <= 37.0 and 0.0 <= cz <= 3.6:
                wb_pts.append((o.name, cx, cy, cz))

    # Agrupar laptops por region (cuadrantes simples 4m)
    north_laps = [p for p in laptop_pts if p[2] > 18.0]
    south_laps = [p for p in laptop_pts if p[2] <= 18.0]
    print(f"[SB_BL] Landmarks 02B: objs={len(objs)} laptops_N={len(north_laps)} laptops_S={len(south_laps)} engines={len(engine_pts)} workbenches={len(wb_pts)}", flush=True)
    if north_laps:
        xs = [p[1] for p in north_laps]
        ys = [p[2] for p in north_laps]
        info["laptop_north"] = (min(xs), max(xs), min(ys), max(ys))
        print(f"[SB_BL]   Laptops Norte (Mike): X[{min(xs):.2f},{max(xs):.2f}] Y[{min(ys):.2f},{max(ys):.2f}]", flush=True)
    if south_laps:
        xs = [p[1] for p in south_laps]
        ys = [p[2] for p in south_laps]
        info["laptop_south"] = (min(xs), max(xs), min(ys), max(ys))
        print(f"[SB_BL]   Laptops Sur (India): X[{min(xs):.2f},{max(xs):.2f}] Y[{min(ys):.2f},{max(ys):.2f}]", flush=True)
    for nm, cx, cy, cz, bb in engine_pts[:10]:
        print(f"[SB_BL]   Engine/Osc: {nm} c=({cx:.2f},{cy:.2f},{cz:.2f})", flush=True)
    if engine_pts:
        # Elegir engine o workbench centrado cerca de Taller Kilo (X>18, Y in 14..24)
        kilo = [e for e in engine_pts if e[1] > 18.0 and 14.0 <= e[2] <= 24.0] or engine_pts
        xs = [e[1] for e in kilo]
        ys = [e[2] for e in kilo]
        info["kilo_center"] = (sum(xs) / len(xs), sum(ys) / len(ys))
    elif wb_pts:
        xs = [w[1] for w in wb_pts]
        ys = [w[2] for w in wb_pts]
        info["kilo_center"] = (sum(xs) / len(xs), sum(ys) / len(ys))
    return info


def check_ray_clear(scene, loc, tgt, max_block_dist=1.0):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    direction = Vector(tgt) - Vector(loc)
    dist = direction.length
    if dist < 1e-3:
        return True, None, 0.0
    hit, hit_loc, _normal, _idx, hit_obj, _mat = scene.ray_cast(depsgraph, Vector(loc), direction.normalized(), distance=dist)
    if hit and hit_obj is not None:
        hd = (hit_loc - Vector(loc)).length
        if hd < max_block_dist:
            return False, hit_obj.name, round(hd, 2)
    return True, (hit_obj.name if hit_obj else None), round((hit_loc - Vector(loc)).length, 2) if hit else round(dist, 2)


def check_brightness(png_path):
    img = bpy.data.images.load(str(png_path), check_existing=False)
    try:
        px = img.pixels[:]
        total_px = len(px) // 4
        if total_px <= 0:
            return 0.0, 0.0
        step = max(1, total_px // 2000)
        s = mx = 0.0
        cnt = 0
        for i in range(0, total_px, step):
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
    backend = setup_gpu_and_agx(scene)
    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None, "Falta INT_FINAL_Edificio_IUAC_Root"
    R = root.matrix_world.copy()
    print(f"[SB_BL] Root loc={tuple(round(v, 3) for v in R.translation)} rot_z_deg={round(math.degrees(root.rotation_euler.z), 2)}", flush=True)

    # Verificar direccion cardinal de ejes locales B en mundo W
    bx_w = (R.to_3x3() @ Vector((1, 0, 0))).normalized()
    by_w = (R.to_3x3() @ Vector((0, 1, 0))).normalized()
    print(f"[SB_BL] local-B +X in W = ({bx_w.x:.3f}, {bx_w.y:.3f}) | local-B +Y in W = ({by_w.x:.3f}, {by_w.y:.3f})", flush=True)

    def bw(x, y, z):
        return R @ Vector((x, y, z))

    snap_ex, snap_hr = snapshot_layer_cols(scene)
    world_snap = world_env_snapshot(scene)

    # Descubrir landmarks dinamicos en PB 02B mientras todo esta cargado
    pb_info = detect_pb_02b_landmarks(root)

    # Coordenadas exactas validadas por probe en PB_Ala_Este_02B_Integrada (offset +3.44, +0.44 + 1.0m Este)
    # Aula Mike (Computer Lab 1: 12 PCs + 12 laptops en X[26.44,29.64] Y[22.59,25.80], docente en (29.36,22.12))
    v5_2_cam = bw(26.15, 26.25, 1.68)
    v5_2_tgt = bw(29.55, 22.15, 1.12)
    # Aula India (Computer Lab 2: Laptops 01..04 en X=17.07 Y[1.74,4.89], puerta X=15.56 Y=6.55)
    v5_3_cam = bw(16.25, 5.80, 1.66)
    v5_3_tgt = bw(17.00, 1.50, 1.05)
    # Taller Kilo (Turbina en (28.26,19.07,0.88), puerta vidrio X=25.58 Y=17.52)
    v5_4_cam = bw(26.25, 18.25, 1.48)
    v5_4_tgt = bw(29.10, 19.85, 1.12)

    # Lista declarativa de las 26 tomas agrupadas por zona para minimizar reloads BVH / RAM en T4
    # (id, zone, loc, tgt, lens, exposure, hide_substrings, temp_lights, existing_cam, special)
    shots = [
        # --- ZONA 1: EXTERIOR DAY (0% MAR -> mirar SE / ESE / S / +X) ---
        ("v1_3", "exterior_day", Vector((-360.0, 260.0, 420.0)), Vector((65.0, -35.0, 4.0)), 26.0, 0.0, [], [], None, {}),
        ("v2_1", "exterior_day", Vector((-230.0, 110.0, 130.0)), Vector((75.0, -15.0, 4.0)), 26.0, 0.0, [], [], None, {}),
        ("v2_2", "exterior_day", Vector((-92.0, -38.0, 32.0)), Vector((18.0, 18.0, 4.0)), 32.0, 0.0, [], [], None, {}),
        ("v2_3", "exterior_day", Vector((125.0, 115.0, 36.0)), Vector((10.0, -38.0, 4.0)), 30.0, 0.0, [], [], None, {}),
        ("v2_4", "exterior_day", Vector((165.0, 240.0, 140.0)), Vector((-15.0, 10.0, 4.0)), 24.0, 0.0, [], [], None, {}),
        ("v4_2", "exterior_day", bw(3.0, 56.0, 2.4), bw(-3.0, 30.0, 14.2), 26.0, 0.0, [], [], None, {}),
        # v4_3: Conjunto integrado Ala Este 34v + Torre + plataforma mirando hacia el SUR/ESTE (+X,-Y en W)
        ("v4_3", "exterior_day", bw(-22.0, 74.0, 22.0), bw(16.0, 18.0, 4.5), 24.0, 0.0, [], [], None, {}),

        # --- ZONA 2: STAIRCASE & PLANTA ALTA ---
        ("v2_5", "staircase_pa", bw(-10.0, 0.5, 2.5), bw(-6.0, 5.0, 5.5), 24.0, 0.0, [], [], "Cam_M1_QA_04_Escalera_Curva_INT2_PA", {}),
        ("v3_1", "staircase_pa", bw(-7.20, 3.62, 6.00), bw(-27.70, 3.62, 5.70), 22.0, 0.0, [], [
            {"loc": bw(-11.0, 3.62, 6.90), "e": 45.0, "c": (1.0, 0.96, 0.90)},
            {"loc": bw(-19.0, 3.62, 6.90), "e": 45.0, "c": (1.0, 0.96, 0.90)},
        ], None, {}),
        ("v3_2", "staircase_pa", bw(-14.65, 0.85, 6.05), bw(-19.50, 0.20, 5.45), 18.0, 0.0, [], [
            {"loc": bw(-16.8, 0.5, 6.90), "e": 55.0, "c": (1.0, 0.97, 0.92)},
        ], None, {}),
        ("v3_3", "staircase_pa", bw(3.90, 6.60, 6.05), bw(-3.40, 6.60, 5.45), 20.0, 0.0, [], [
            {"loc": bw(0.5, 6.60, 6.90), "e": 65.0, "c": (1.0, 0.97, 0.92)},
        ], None, {}),

        # --- ZONA 3: PLANTA BAJA ALA ESTE (02B) ---
        ("v3_4", "pb_02b", bw(9.95, 15.95, 1.62), bw(24.50, 15.95, 1.50), 22.0, -0.15, [], [
            {"loc": bw(12.0, 16.0, 2.75), "e": 65.0, "c": (1.0, 0.97, 0.92)},
            {"loc": bw(21.0, 16.0, 2.75), "e": 75.0, "c": (1.0, 0.97, 0.92)},
        ], None, {}),
        ("v4_1", "pb_02b", bw(7.80, 1.15, 1.60), bw(6.45, 7.60, 1.42), 20.0, -0.15, [], [
            {"loc": bw(6.8, 2.8, 2.65), "e": 80.0, "c": (1.0, 0.97, 0.92)},
            {"loc": bw(6.2, 6.8, 2.65), "e": 65.0, "c": (1.0, 0.97, 0.92)},
        ], None, {}),
        ("v5_1", "pb_02b", bw(12.20, 15.95, 1.62), bw(26.50, 15.95, 1.50), 22.0, -0.10, [], [
            {"loc": bw(15.5, 16.0, 2.75), "e": 65.0, "c": (0.97, 0.98, 1.0)},
            {"loc": bw(22.5, 16.0, 2.75), "e": 70.0, "c": (0.97, 0.98, 1.0)},
        ], None, {}),
        ("v5_2", "pb_02b", v5_2_cam, v5_2_tgt, 17.5, 0.0, [], [
            {"loc": bw(27.94, 24.00, 2.70), "e": 80.0, "c": (0.96, 0.98, 1.0)},
        ], None, {}),
        ("v5_3", "pb_02b", v5_3_cam, v5_3_tgt, 16.5, 0.0, [], [
            {"loc": bw(16.44, 3.69, 2.70), "e": 75.0, "c": (0.96, 0.98, 1.0)},
        ], None, {}),
        ("v5_4", "pb_02b", v5_4_cam, v5_4_tgt, 18.0, 0.0, [], [
            {"loc": bw(27.94, 19.44, 2.70), "e": 85.0, "c": (1.0, 0.98, 0.94)},
        ], None, {}),

        # --- ZONA 4: SIMULADOR APP PISO 2 (M5) ---
        ("v5_5", "app_m5", bw(-1.60, 24.85, 9.48), bw(-2.55, 31.80, 9.15), 22.0, 0.05,
         ["Int6_Esc_Muro_S_O", "M5_Arq_PuertaSE_Hoja", "M5_Arq_PuertaSE_ZocaloInox", "M5_Arq_PuertaSE_Manilla", "M5_Arq_PuertaSE_Brazo", "M5_Arq_PuertaSE_Cierrapuertas"],
         [
             {"loc": bw(-1.60, 26.10, 10.40), "e": 110.0, "c": (1.0, 0.98, 0.96)},
             {"loc": bw(-2.85, 30.60, 10.40), "e": 75.0, "c": (0.22, 0.65, 1.0)},
         ], None, {"dim_m5_cool": True}),
        ("v6_1", "app_m5", bw(-0.90, 27.95, 9.65), bw(-3.80, 32.00, 9.10), 19.0, 0.05, [], [
            {"loc": bw(-3.10, 30.50, 10.40), "e": 38.0, "c": (0.30, 0.68, 1.0)},
        ], "CAM_M5_QA_01_General_Puerta_SE", {"dim_m5_cool": True}),
        ("v6_2", "app_m5", bw(-2.90, 30.85, 9.32), bw(-2.95, 32.30, 9.12), 34.0, 0.05, [], [
            {"loc": bw(-2.95, 31.30, 9.95), "e": 14.0, "c": (0.35, 0.72, 1.0)},
        ], "CAM_M5_QA_03_PrimerPlano_Radar_VCCS", {"dim_m5_cool": True}),

        # --- ZONA 5: TORRE TWR PISO 3 (M2) SIMULADOR 360 ---
        ("v6_3", "twr_sim", bw(-1.65, 29.05, 14.85), bw(-3.60, 32.10, 14.55), 18.0, 0.12, [], [], "CAM_M2_QA_08_Sim_Diagonal_Inmersion", {"twr_sim": True}),
        ("v6_4", "twr_sim", bw(-4.55, 28.75, 15.10), bw(-2.40, 32.00, 14.45), 17.0, 0.12, [], [], "CAM_M2_QA_07_Sim_Evaluadores_270", {"twr_sim": True}),

        # --- ZONA 6: TORRE TWR PISO 3 (M2) REAL + ATARDECER DORADO ---
        # Mirar por la puerta oeste / ventanal hacia pasarela roja y paisaje interior con luz dorada
        ("v6_5", "twr_real_golden", bw(-1.85, 29.20, 14.82), bw(-6.20, 29.05, 14.35), 22.0, 0.05,
         ["TWR_Puerta_Hoja", "M2_Puerta_Oeste_Hoja", "M2_Sim_Blackout_"], [], None, {"twr_sim": False, "golden_rot": 140.0}),

        # --- ZONA 7: EXTERIORES ATARDECER DORADO (0% MAR -> mirar E / ESE / SE!) ---
        ("v7_1", "exterior_golden", bw(-12.5, 36.5, 16.0), bw(-1.5, 28.0, 14.2), 24.0, 0.05, [], [], None, {"golden_rot": 110.0}),
        ("v7_2", "exterior_golden", Vector((-95.0, 48.0, 44.0)), Vector((75.0, -25.0, 6.0)), 26.0, 0.05, [], [], None, {"golden_rot": 120.0}),
        ("v7_3", "exterior_golden", Vector((-160.0, 65.0, 72.0)), Vector((240.0, -85.0, 46.0)), 24.0, 0.05, [], [], None, {"golden_rot": 125.0}),
    ]

    manifest = []
    current_zone = None
    m5_light_backups = []

    def set_m5_cool(active: bool):
        nonlocal m5_light_backups
        if active and not m5_light_backups:
            for lo in bpy.data.objects:
                if lo.type == "LIGHT" and ("m5_" in lo.name.lower() or "app_" in lo.name.lower()):
                    m5_light_backups.append((lo, float(lo.data.energy), tuple(lo.data.color)))
                    lo.data.energy = float(lo.data.energy) * 0.25
                    lo.data.color = (0.35, 0.70, 1.0)
        elif not active and m5_light_backups:
            for lo, oe, oc in m5_light_backups:
                try:
                    lo.data.energy = oe
                    lo.data.color = oc
                except Exception:
                    pass
            m5_light_backups = []

    for sid, zone, loc, tgt, lens, exp, hide_subs, tlights, existing_cam_name, special in shots:
        if ONLY_SET and sid.lower() not in ONLY_SET:
            continue
        out_p = OUT_DIR / f"{sid}_raw.png"
        if SKIP_EXISTING and out_p.is_file() and out_p.stat().st_size > 50_000:
            print(f"[SB_BL] SKIP {sid} (ya existe)", flush=True)
            manifest.append({"id": sid, "zone": zone, "file": out_p.name, "skipped": True})
            continue

        if zone != current_zone:
            set_m5_cool(False)
            scene.render.use_persistent_data = False
            set_zone_collections(scene, zone, snap_ex, snap_hr)
            if zone in ("twr_real_golden", "exterior_golden"):
                apply_golden_world(scene, world_snap, True, rot_z_deg=float(special.get("golden_rot", 120.0)))
            else:
                apply_golden_world(scene, world_snap, False)
            if zone == "twr_sim":
                set_twr_mode(scene, True)
            elif zone == "twr_real_golden":
                set_twr_mode(scene, False)
            apply_zone_cycles_profile(scene, zone, sid=sid)
            trim_ram()
            current_zone = zone
            rss, hwm = mem_mb()
            print(f"[SB_BL] === Zona -> {zone} | RAM RSS={rss} MB | Peak={hwm} MB ===", flush=True)
        else:
            scene.render.use_persistent_data = not (zone == "pb_02b" and RES_X >= 2000)
            if zone in ("exterior_day", "exterior_golden") and hasattr(scene.cycles, "texture_limit_render"):
                scene.cycles.texture_limit_render = "2048" if (sid == "v4_2" and RES_X < 2000) else "1024"
            if zone in ("twr_real_golden", "exterior_golden"):
                apply_golden_world(scene, world_snap, True, rot_z_deg=float(special.get("golden_rot", 120.0)))

        set_m5_cool(bool(special.get("dim_m5_cool", False)))

        # Ocultar hojas de puerta si corresponde (solo para este shot)
        hidden_prev = []
        if hide_subs:
            for o in bpy.data.objects:
                if any(sub.lower() in o.name.lower() for sub in hide_subs):
                    hidden_prev.append((o, bool(o.hide_render)))
                    o.hide_render = True

        # Luces temporales
        tmp_lights = []
        for idx, tl in enumerate(tlights):
            tmp_lights.append(add_temp_light(
                scene,
                f"_tmp_sb_{sid}_{idx}",
                tl["loc"],
                energy=tl.get("e", 65.0),
                color=tl.get("c", (1.0, 0.96, 0.90)),
            ))

        # Elegir camara existente (verificando que no sea None y que este vinculada) o crear una
        cam_used = None
        if existing_cam_name:
            cand = bpy.data.objects.get(existing_cam_name)
            if cand and cand.type == "CAMERA":
                if cand.name not in scene.objects:
                    try:
                        scene.collection.objects.link(cand)
                    except Exception:
                        pass
                cam_used = cand
        if cam_used is None:
            if sid == "v4_2":
                fstop_v = 5.0
            elif sid == "v6_2":
                fstop_v = 2.4
            elif zone in ("exterior_day", "exterior_golden"):
                fstop_v = 7.1
            else:
                fstop_v = 3.8
            cam_used = make_cam(scene, f"_SB_CAM_{sid}", loc, tgt, lens=lens, fstop=fstop_v)
        elif DOF_ENABLED and cam_used.data.type == "PERSP":
            cam_used.data.dof.use_dof = True
            cam_used.data.dof.aperture_blades = 9
            cam_used.data.dof.aperture_fstop = 2.4 if sid == "v6_2" else (3.8 if zone not in ("exterior_day", "exterior_golden") else 7.1)
            cam_used.data.dof.focus_distance = max(1.0, (Vector(tgt) - cam_used.matrix_world.translation).length)

        scene.camera = cam_used
        # Comprobar rayo despejado solo para camaras creadas manualmente en interiores
        cam_loc = cam_used.matrix_world.translation
        cam_fwd = cam_used.matrix_world.to_3x3() @ Vector((0, 0, -1))
        clear, hit_name, hit_dist = check_ray_clear(scene, cam_loc, cam_loc + cam_fwd * 4.0, max_block_dist=0.55)

        old_exp = scene.view_settings.exposure
        scene.view_settings.exposure = exp
        scene.render.filepath = str(out_p)
        t0 = time.time()
        try:
            bpy.ops.render.render(write_still=True)
            dt = round(time.time() - t0, 1)
            mv, mx = check_brightness(out_p)
            if mx < 0.02 and backend == "OPTIX":
                print(f"[SB_BL] WARN {sid} negro en OPTIX -> reintentando CUDA...", flush=True)
                prefs = bpy.context.preferences.addons["cycles"].preferences
                prefs.compute_device_type = "CUDA"
                prefs.get_devices()
                for d in prefs.devices:
                    d.use = (d.type == "CUDA")
                backend = "CUDA"
                scene.render.use_persistent_data = False
                t1 = time.time()
                bpy.ops.render.render(write_still=True)
                dt = round(time.time() - t1, 1)
                mv, mx = check_brightness(out_p)
            sz_kb = round(out_p.stat().st_size / 1024.0, 1) if out_p.is_file() else 0.0
            rss, hwm = mem_mb()
            print(
                f"[SB_DONE] {sid} ({cam_used.name}) -> {dt:.1f}s | {sz_kb:.0f} KB | "
                f"brillo mean={mv:.3f} max={mx:.3f} | clear={clear} ({hit_name}@{hit_dist}m) | RAM={rss}/{hwm}MB",
                flush=True,
            )
            manifest.append({
                "id": sid,
                "zone": zone,
                "file": out_p.name,
                "camera": cam_used.name,
                "loc_w": [round(float(v), 2) for v in cam_loc],
                "fwd_w": [round(float(v), 3) for v in cam_fwd],
                "lens": round(float(cam_used.data.lens), 1),
                "seconds": dt,
                "size_kb": sz_kb,
                "mean_brightness": mv,
                "max_brightness": mx,
                "ray_clear": clear,
                "ray_hit": hit_name,
                "ray_dist_m": hit_dist,
                "backend": backend,
            })
        finally:
            scene.view_settings.exposure = old_exp
            for lo in tmp_lights:
                ld = lo.data
                bpy.data.objects.remove(lo, do_unlink=True)
                bpy.data.lights.remove(ld)
            for o, old_hr in hidden_prev:
                o.hide_render = old_hr

    set_m5_cool(False)
    manifest_p = OUT_DIR / "render_manifest.json"
    # Fusionar con manifest previo si usamos SB_ONLY
    prev_map = {}
    if manifest_p.is_file():
        try:
            for item in json.loads(manifest_p.read_text(encoding="utf-8")).get("shots", []):
                prev_map[item["id"]] = item
        except Exception:
            pass
    for item in manifest:
        prev_map[item["id"]] = item
    merged = [prev_map[k] for k in sorted(prev_map.keys())]
    manifest_p.write_text(
        json.dumps(
            {
                "blender_version": bpy.app.version_string,
                "view_transform": scene.view_settings.view_transform,
                "look": scene.view_settings.look,
                "res": f"{RES_X}x{RES_Y}",
                "spp": SPP,
                "backend": backend,
                "count": len(merged),
                "shots": merged,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"[SB_BL] FINALIZADO. Total en manifest={len(merged)}. (Blend original NO fue guardado ni modificado.)", flush=True)


if __name__ == "__main__":
    main()
'''


def build_contact_sheet() -> None:
    from PIL import Image, ImageDraw, ImageFont

    ids = [
        "v1_3", "v2_1", "v2_2", "v2_3", "v2_4",
        "v2_5", "v3_1", "v3_2", "v3_3", "v3_4",
        "v4_1", "v4_2", "v4_3", "v5_1", "v5_2",
        "v5_3", "v5_4", "v5_5", "v6_1", "v6_2",
        "v6_3", "v6_4", "v6_5", "v7_1", "v7_2",
        "v7_3",
    ]
    cols, tw, th, pad, hh = 5, 384, 216, 10, 48
    rows = (len(ids) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * tw + (cols + 1) * pad, hh + rows * th + (rows + 1) * pad), (12, 18, 28))
    draw = ImageDraw.Draw(canvas)
    try:
        ft = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
        fl = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
    except Exception:
        ft = ImageFont.load_default()
        fl = ImageFont.load_default()

    draw.text((pad, 12), "IUAC SVBC Storyboard — 26 Renders Veridicos 3D (Colab T4 · Blender 4.5.9 + AgX)", fill=(240, 246, 255), font=ft)
    for i, sid in enumerate(ids):
        r, c = divmod(i, cols)
        x0 = pad + c * (tw + pad)
        y0 = hh + pad + r * (th + pad)
        p = OUT_LOCAL / f"{sid}_raw.png"
        if p.is_file() and p.stat().st_size > 0:
            with Image.open(p).convert("RGB") as im:
                im = im.resize((tw, th), Image.Resampling.LANCZOS)
                canvas.paste(im, (x0, y0))
        else:
            draw.rectangle([x0, y0, x0 + tw, y0 + th], fill=(70, 20, 20))
        draw.rectangle([x0, y0, x0 + 96, y0 + 24], fill=(10, 20, 38))
        draw.text((x0 + 8, y0 + 4), sid.upper().replace("_", "."), fill=(250, 204, 21), font=fl)

    out_cs = OUT_LOCAL / "contact_sheet_raw.png"
    canvas.save(out_cs, format="PNG")
    print(f"[SB_T4] Hoja de contacto guardada: {out_cs} ({out_cs.stat().st_size / 1024:.0f} KB)", flush=True)


def backup_to_drive() -> None:
    if not DRIVE_ROOT.is_dir():
        print("[SB_T4] WARN: Drive no montado, omitiendo backup.", flush=True)
        return
    OUT_DRIVE.mkdir(parents=True, exist_ok=True)
    cnt = 0
    for p in sorted(OUT_LOCAL.glob("*")):
        if p.is_file():
            shutil.copy2(p, OUT_DRIVE / p.name)
            cnt += 1
    print(f"[SB_T4] Respaldados {cnt} archivos en {OUT_DRIVE}", flush=True)


def run() -> None:
    check_gpu()
    ensure_pillow()
    ensure_blender45()
    ensure_golden_hdri()
    sync_blend()

    OUT_LOCAL.mkdir(parents=True, exist_ok=True)
    inner_p = Path("/content/sb_render_inner.py")
    inner_p.write_text(BLENDER_INNER, encoding="utf-8")

    t0 = time.time()
    cmd = [
        str(B45_BIN), "-b", "--factory-startup",
        str(LOCAL_BLEND),
        "--python-exit-code", "1",
        "--python", str(inner_p),
    ]
    print("[SB_T4] Lanzando Blender 4.5.9 LTS en modo solo lectura...", flush=True)
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    assert proc.stdout is not None
    tail = []
    for line in proc.stdout:
        s = line.rstrip("\r\n")
        tail.append(s)
        if len(tail) > 50:
            tail.pop(0)
        if any(k in s for k in ("[SB_BL]", "[SB_DONE]", "Saved:", "Error", "Traceback", "EXCEPTION", "WARN", "OOM", "Killed")):
            print(s, flush=True)
    rc = proc.wait()
    if rc != 0:
        print("=== TAIL ===\n" + "\n".join(tail), flush=True)
        raise RuntimeError(f"Blender fallo con codigo {rc}")
    print(f"[SB_T4] Renders completados en {time.time() - t0:.1f}s", flush=True)

    build_contact_sheet()
    backup_to_drive()
    print("[SB_T4] LISTO!", flush=True)


if __name__ == "__main__":
    run()
