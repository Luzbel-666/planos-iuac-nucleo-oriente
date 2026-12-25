"""
scripts/realismo/colab_qa_t4_runner.py

Corre DENTRO de la VM Colab T4 mediante `colab exec -s qa_t4 -f scripts/realismo/colab_qa_t4_runner.py`:
  1. Instala rclone y Blender 3.6.23 Linux x64 en `/content/blender` (solo la 1.ª vez).
  2. Descarga `09_MAESTRO_REALISMO.blend` desde `gdrive_iuac:` vía `rclone copyto` (sin FUSE).
  3. Renderiza 3 vistas QA en GPU T4 (`OPTIX` con fallback automático `CUDA` + `OPENIMAGEDENOISE`,
     excluyendo interiores para mantenerse muy por debajo de los 12.7 GB RAM de la T4).
  4. Sube los PNGs a `gdrive_iuac:renders/trabajo/00_realismo_qa/`.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

BLENDER_DIR = Path("/content/blender")
BLENDER_BIN = BLENDER_DIR / "blender"
BLENDER_URL = "https://download.blender.org/release/Blender3.6/blender-3.6.23-linux-x64.tar.xz"
RCLONE_CONF = Path("/content/rclone.conf")
LOCAL_BLEND = Path("/content/09_MAESTRO_REALISMO.blend")
REMOTE_BLEND = "gdrive_iuac:escenas/trabajo/00_realismo/09_MAESTRO_REALISMO.blend"
REMOTE_QA_DIR = "gdrive_iuac:renders/trabajo/00_realismo_qa"
LOCAL_QA_DIR = Path("/content/qa_out")


def run(cmd: list[str], check: bool = True, stream_filter: bool = False) -> subprocess.CompletedProcess:
    print(f"[T4] $ {' '.join(cmd)}", flush=True)
    if not stream_filter:
        return subprocess.run(cmd, check=check)
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    assert proc.stdout is not None
    tail: list[str] = []
    for line in proc.stdout:
        s = line.rstrip("\r\n")
        tail.append(s)
        if len(tail) > 40:
            tail.pop(0)
        if any(k in s for k in ("[T4_BL]", "Saved:", "Error", "Traceback", "Exception")):
            print(s, flush=True)
    rc = proc.wait()
    if check and rc != 0:
        print("=== TAIL ===\n" + "\n".join(tail), flush=True)
        raise subprocess.CalledProcessError(rc, cmd)
    return subprocess.CompletedProcess(cmd, rc)


def ensure_tools() -> None:
    print("=== GPU & RAM ===", flush=True)
    run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], check=False)
    run(["free", "-h"], check=False)

    if shutil.which("rclone") is None:
        print("[T4] Instalando rclone...", flush=True)
        run(["apt-get", "update", "-qq"], check=False)
        run(["apt-get", "install", "-y", "-qq", "rclone"], check=False)
        if shutil.which("rclone") is None:
            run(["bash", "-lc", "curl -fsSL https://rclone.org/install.sh | bash"], check=True)

    if not BLENDER_BIN.is_file():
        print("[T4] Instalando Blender 3.6.23 Linux x64 en /content/blender ...", flush=True)
        tar_path = Path("/content/blender-3.6.23.tar.xz")
        run(["wget", "-q", "-O", str(tar_path), BLENDER_URL], check=True)
        BLENDER_DIR.mkdir(parents=True, exist_ok=True)
        run(["tar", "-xf", str(tar_path), "-C", str(BLENDER_DIR), "--strip-components=1"], check=True)
        tar_path.unlink(missing_ok=True)

    run([str(BLENDER_BIN), "--version"], check=True)


def sync_blend() -> None:
    drive_path = Path("/content/drive/MyDrive/Planos IUAC/escenas/trabajo/00_realismo/09_MAESTRO_REALISMO.blend")
    if drive_path.is_file():
        dst_ok = (
            LOCAL_BLEND.is_file()
            and LOCAL_BLEND.stat().st_size == drive_path.stat().st_size
            and LOCAL_BLEND.stat().st_mtime >= drive_path.stat().st_mtime
        )
        if dst_ok:
            print(f"[T4] Blend en /content/ ya actualizado: {LOCAL_BLEND.stat().st_size / 1048576:.1f} MB", flush=True)
            return
        t0 = time.time()
        print(f"[T4] Copiando desde Drive montado ({drive_path.stat().st_size / 1048576:.1f} MB) -> {LOCAL_BLEND}...", flush=True)
        shutil.copy2(drive_path, LOCAL_BLEND)
        print(f"[T4] Copia lista en {time.time() - t0:.1f}s", flush=True)
        return
    if LOCAL_BLEND.is_file() and LOCAL_BLEND.stat().st_size > 1024 * 1024:
        print(f"[T4] Blend ya presente en /content/: {LOCAL_BLEND.stat().st_size / 1048576:.1f} MB", flush=True)
        return
    if RCLONE_CONF.is_file():
        print(f"[T4] Sincronizando {REMOTE_BLEND} -> {LOCAL_BLEND} ...", flush=True)
        t0 = time.time()
        run(
            [
                "rclone", "copyto", REMOTE_BLEND, str(LOCAL_BLEND),
                "--config", str(RCLONE_CONF),
                "--checkers", "4", "--transfers", "4", "--retries", "6",
            ],
            check=True,
        )
        print(f"[T4] Blend listo: {LOCAL_BLEND.stat().st_size / 1048576:.1f} MB en {time.time() - t0:.1f}s", flush=True)
        return
    raise FileNotFoundError("No se encontró /content/09_MAESTRO_REALISMO.blend ni Drive montado ni rclone válido.")


BLENDER_RENDER_CODE = r'''
import bpy, mathutils, os, time
from pathlib import Path

out_dir = Path("/content/qa_out")
out_dir.mkdir(parents=True, exist_ok=True)
scene = bpy.context.scene

# Excluir interiores pesados para mantener RAM < 8 GB en T4 (12.7 GB)
def hide_col_recursive(lc):
    nm = lc.name.lower()
    if any(k in nm for k in ("m1_pa_", "m5_", "m6_", "m2_twr_interior", "07b_int_")):
        lc.exclude = True
        return
    for ch in lc.children:
        hide_col_recursive(ch)

for lc in scene.view_layers[0].layer_collection.children:
    hide_col_recursive(lc)

# Activar grama 3D y palmeras Bismarckia en render
gcol = bpy.data.collections.get("Realismo_Grama_3D_PolyHaven")
if gcol:
    for o in gcol.objects:
        o.hide_render = False
        for m in o.modifiers:
            if m.type == "NODES":
                m.show_render = True
bcol = bpy.data.collections.get("Realismo_Palmas_Bismarckia")
if bcol:
    bcol.hide_render = False
    for o in bcol.objects:
        o.hide_render = False

# Configurar Cycles GPU (OPTIX con fallback CUDA + OPENIMAGEDENOISE — nunca OPTIX denoiser en T4)
prefs = bpy.context.preferences.addons["cycles"].preferences
backend_used = "CPU"
for backend in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = backend
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == backend]
        if gpus:
            for d in prefs.devices:
                d.use = (d.type == backend)
            backend_used = backend
            break
    except Exception as e:
        print(f"[T4_BL] {backend} no disp: {e}")

scene.render.engine = "CYCLES"
scene.cycles.device = "GPU" if backend_used != "CPU" else "CPU"
scene.cycles.samples = 32
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.03
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
scene.cycles.use_light_tree = False
scene.cycles.texture_limit_render = "1024"
scene.cycles.transparent_max_bounces = 12
scene.render.use_simplify = True
scene.render.simplify_subdivision_render = 0
scene.render.use_persistent_data = True
scene.render.threads_mode = "FIXED"
scene.render.threads = 2
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
print(f"[T4_BL] Config OK: backend={backend_used} | denoiser=OPENIMAGEDENOISE | 1280x720 | 32 spp | tex=1024", flush=True)

def make_cam(name, loc, target, lens=32.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start = 0.1
    cd.clip_end = 3000.0
    co = bpy.data.objects.new(name, cd)
    scene.collection.objects.link(co)
    co.location = mathutils.Vector(loc)
    direction = mathutils.Vector(target) - co.location
    co.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return co

views = [
    ("01_qa_grama3d_cercana.png", (284.0, 278.0, 0.90), (275.0, 292.0, 0.25), 32.0),
    ("02_qa_grama3d_cancha_mediana.png", (232.0, 260.0, 18.0), (275.0, 315.0, 0.2), 28.0),
    ("03_qa_grama3d_mediana_avaero.png", (318.0, 455.0, 2.4), (327.0, 480.0, 0.35), 35.0),
    ("04_qa_bismarckia_estacionamiento.png", (2.0, -40.0, 3.2), (26.0, -25.0, 2.6), 28.0),
    ("05_qa_bismarckia_detalle.png", (14.0, -35.5, 2.2), (21.0, -26.5, 2.4), 35.0),
]

def check_brightness(png_path):
    img = bpy.data.images.load(str(png_path), check_existing=False)
    try:
        arr = list(img.pixels[:16000])
        px = arr[0::4]
        mean_v = sum(px) / max(1, len(px))
        max_v = max(px) if px else 0.0
        return mean_v, max_v
    finally:
        bpy.data.images.remove(img)

force_all = os.environ.get("QA_FORCE_ALL", "0") == "1"
for fn, loc, tgt, lens in views:
    out_p = out_dir / fn
    if (not force_all) and out_p.is_file() and out_p.stat().st_size > 500_000:
        print(f"[T4_BL] OMITIDO (ya existe): {fn} ({out_p.stat().st_size // 1024} KB)", flush=True)
        continue
    t0 = time.time()
    cam = make_cam("QA_T4_" + fn, loc, tgt, lens)
    scene.camera = cam
    scene.render.filepath = str(out_p)
    bpy.ops.render.render(write_still=True)
    mv, mx = check_brightness(out_p)
    print(f"[T4_BL] {fn} -> {time.time()-t0:.1f}s | mean={mv:.3f} max={mx:.3f} ({backend_used})", flush=True)
    if mx < 0.02 and backend_used == "OPTIX":
        print("[T4_BL] Frame negro en OPTIX, cambiando a CUDA...", flush=True)
        prefs.compute_device_type = "CUDA"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == "CUDA")
        backend_used = "CUDA"
        bpy.ops.render.render(write_still=True)
        mv, mx = check_brightness(out_p)
        print(f"[T4_BL] REINTENTO {fn} -> mean={mv:.3f} max={mx:.3f} (CUDA)", flush=True)
'''


def render_qa() -> None:
    LOCAL_QA_DIR.mkdir(parents=True, exist_ok=True)
    script_p = Path("/content/qa_render_t4_inner.py")
    script_p.write_text(BLENDER_RENDER_CODE, encoding="utf-8")
    t0 = time.time()
    run(
        [
            str(BLENDER_BIN), "-b", "--factory-startup",
            str(LOCAL_BLEND),
            "--python-exit-code", "1",
            "--python", str(script_p),
        ],
        check=True,
        stream_filter=True,
    )
    print(f"[T4] Renders terminados en {time.time() - t0:.1f}s.", flush=True)
    for p in sorted(LOCAL_QA_DIR.glob("*.png")):
        print(f"[T4]   OUT: {p} ({p.stat().st_size / 1024:.0f} KB)", flush=True)
    drive_qa = Path("/content/drive/MyDrive/Planos IUAC/renders/trabajo/00_realismo_qa")
    if Path("/content/drive/MyDrive/Planos IUAC").is_dir():
        drive_qa.mkdir(parents=True, exist_ok=True)
        for p in LOCAL_QA_DIR.glob("*.png"):
            shutil.copy2(p, drive_qa / p.name)
        print(f"[T4] Copiado también a {drive_qa}", flush=True)


if __name__ == "__main__":
    ensure_tools()
    sync_blend()
    render_qa()
