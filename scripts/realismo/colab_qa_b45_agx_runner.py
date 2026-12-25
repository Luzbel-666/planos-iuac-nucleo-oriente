"""
scripts/realismo/colab_qa_b45_agx_runner.py

Corre DENTRO de la VM Colab T4 (`colab exec -s qa_t4 --timeout 360 -f ...`):
  1. Instala Blender 4.5.9 LTS en `/content/blender45/` (si no existe).
  2. Descarga assets Poly Haven 2K (HDRI hora dorada, asphalt_03, shrub_02/04)
     con el Python del sistema de Colab (certificados SSL válidos).
  3. Aplica `aplicar_lookdev_postes_y_correcciones.py` sobre
     `/content/09_MAESTRO_REALISMO.blend` con Blender 3.6.23.
  4. Abre en **Blender 4.5.9 LTS**, activa **`AgX - Medium High Contrast`**,
     guarda `/content/09_MAESTRO_REALISMO_B45_AGX.blend` (y lo respalda en Drive),
     y renderiza 6 vistas QA (`OPTIX` + `OPENIMAGEDENOISE`, `1280x720`, `32 spp`).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

B36_BIN = Path("/content/blender/blender")
B45_DIR = Path("/content/blender45")
B45_BIN = B45_DIR / "blender"
B45_URL = "https://download.blender.org/release/Blender4.5/blender-4.5.9-linux-x64.tar.xz"
ASSETS_DIR = Path("/content/ph_realismo")
LOCAL_BLEND_36 = Path("/content/09_MAESTRO_REALISMO.blend")
LOCAL_BLEND_45 = Path("/content/09_MAESTRO_REALISMO_B45_AGX.blend")
LOCAL_QA_DIR = Path("/content/qa_out")
UA = {"User-Agent": "Mozilla/5.0"}


def run_filtered(cmd: list[str], markers: tuple[str, ...]) -> None:
    print(f"[B45] $ {' '.join(cmd)}", flush=True)
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    assert proc.stdout is not None
    tail: list[str] = []
    for line in proc.stdout:
        s = line.rstrip("\r\n")
        tail.append(s)
        if len(tail) > 35:
            tail.pop(0)
        if any(m in s for m in markers):
            print(s, flush=True)
    rc = proc.wait()
    if rc != 0:
        print("=== TAIL ===\n" + "\n".join(tail), flush=True)
        raise RuntimeError(f"Command failed rc={rc}")


def ensure_blender45() -> None:
    if not B45_BIN.is_file():
        t0 = time.time()
        print("[B45] Descargando e instalando Blender 4.5.9 LTS en /content/blender45 ...", flush=True)
        tar_p = Path("/content/blender-4.5.9.tar.xz")
        subprocess.run(["wget", "-q", "-O", str(tar_p), B45_URL], check=True)
        B45_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-xf", str(tar_p), "-C", str(B45_DIR), "--strip-components=1"], check=True)
        tar_p.unlink(missing_ok=True)
        print(f"[B45] Blender 4.5.9 LTS listo en {time.time() - t0:.1f}s", flush=True)
    subprocess.run([str(B45_BIN), "--version"], check=True)


def download_polyhaven_assets() -> None:
    def fetch_json(url: str) -> dict:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))

    def dl(url: str, out_p: Path) -> None:
        out_p.parent.mkdir(parents=True, exist_ok=True)
        if out_p.is_file() and out_p.stat().st_size > 10_000:
            return
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
            out_p.write_bytes(r.read())
        print(f"[PH] DL {out_p.name} ({out_p.stat().st_size/1024:.1f} KB)", flush=True)

    hdri = fetch_json("https://api.polyhaven.com/files/qwantani_late_afternoon_puresky")
    dl(hdri["hdri"]["2k"]["exr"]["url"], ASSETS_DIR / "hdris" / "qwantani_late_afternoon_puresky_2k.exr")

    asph = fetch_json("https://api.polyhaven.com/files/asphalt_03")
    for k in ("Diffuse", "nor_gl", "Rough"):
        u = asph[k]["2k"]["jpg"]["url"]
        dl(u, ASSETS_DIR / "asphalt_03" / Path(u).name)

    for sm in ("shrub_02", "shrub_04"):
        sd = fetch_json(f"https://api.polyhaven.com/files/{sm}")
        b = sd["blend"]["2k"]["blend"]
        dl(b["url"], ASSETS_DIR / sm / Path(b["url"]).name)
        for rel, inc in b.get("include", {}).items():
            dl(inc["url"], ASSETS_DIR / sm / rel)
    print("[PH] Todos los assets 2K listos en /content/ph_realismo", flush=True)


B45_CONVERT_AND_RENDER_CODE = r'''
import bpy, mathutils, time
from pathlib import Path

scene = bpy.context.scene
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception as e:
    print(f"[B45_BL] WARN look: {e}", flush=True)
    scene.view_settings.look = "None"
scene.view_settings.exposure = 0.0
scene.view_settings.gamma = 1.0
print(f"[B45_BL] Color Mgmt: {scene.view_settings.view_transform} | {scene.view_settings.look}", flush=True)

# Verificar que compositor y mist pass sigan activos
scene.use_nodes = True
scene.view_layers[0].use_pass_mist = True
print(f"[B45_BL] Compositor nodes={len(scene.node_tree.nodes)} | mist={scene.view_layers[0].use_pass_mist}", flush=True)

# Guardar versión de producción Blender 4.5.9 LTS + AgX
out_b45 = "/content/09_MAESTRO_REALISMO_B45_AGX.blend"
bpy.ops.wm.save_as_mainfile(filepath=out_b45, compress=True)
print(f"[B45_BL] Saved B45 AgX blend: {out_b45} ({Path(out_b45).stat().st_size / 1048576:.1f} MB)", flush=True)

# Excluir interiores pesados para RAM segura (< 10 GB en T4)
def hide_col_recursive(lc):
    nm = lc.name.lower()
    if any(k in nm for k in ("m1_pa_", "m5_", "m6_", "m2_twr_interior", "07b_int_")):
        lc.exclude = True
        return
    for ch in lc.children:
        hide_col_recursive(ch)
for lc in scene.view_layers[0].layer_collection.children:
    hide_col_recursive(lc)

for cname in ("Realismo_Grama_3D_PolyHaven", "Realismo_Palmas_Bismarckia", "Realismo_Postes_Aeropuerto"):
    col = bpy.data.collections.get(cname)
    if col:
        col.hide_render = False
        for o in col.objects:
            o.hide_render = False
            for m in o.modifiers:
                if m.type == "NODES":
                    m.show_render = True

# Configurar Cycles GPU OPTIX (fallback CUDA) + OPENIMAGEDENOISE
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
        print(f"[B45_BL] {backend} no disp: {e}", flush=True)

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
print(f"[B45_BL] Render config: backend={backend_used} | OIDN | AgX | 1280x720 | 32 spp | tex=1024", flush=True)

def make_cam(name, loc, target, lens):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start = 0.1
    cd.clip_end = 3000.0
    co = bpy.data.objects.new(name, cd)
    scene.collection.objects.link(co)
    co.location = mathutils.Vector(loc)
    co.rotation_euler = (mathutils.Vector(target) - co.location).to_track_quat("-Z", "Y").to_euler()
    return co

views = [
    ("01_qa_grama3d_cercana.png", (284.0, 278.0, 0.90), (275.0, 292.0, 0.25), 32.0),
    ("02_qa_grama3d_cancha_mediana.png", (232.0, 260.0, 18.0), (275.0, 315.0, 0.2), 28.0),
    ("03_qa_grama3d_mediana_avaero.png", (318.0, 455.0, 2.4), (327.0, 480.0, 2.5), 35.0),
    ("04_qa_bismarckia_estacionamiento.png", (-8.0, 22.0, 3.5), (-27.0, 48.0, 2.5), 26.0),
    ("05_qa_bismarckia_detalle.png", (-14.0, 32.0, 2.2), (-25.5, 42.0, 2.4), 35.0),
    ("06_qa_aerea_aeropuerto_golden.png", (-65.0, -55.0, 32.0), (15.0, 45.0, 4.0), 26.0),
]

out_dir = Path("/content/qa_out")
out_dir.mkdir(parents=True, exist_ok=True)
for fn, loc, tgt, lens in views:
    t0 = time.time()
    scene.camera = make_cam("QA_B45_" + fn, loc, tgt, lens)
    scene.render.filepath = str(out_dir / fn)
    bpy.ops.render.render(write_still=True)
    sz = (out_dir / fn).stat().st_size // 1024
    print(f"[B45_BL] {fn} -> {time.time()-t0:.1f}s ({sz} KB)", flush=True)
'''


if __name__ == "__main__":
    ensure_blender45()
    download_polyhaven_assets()

    # Aplicar lookdev, postes "Y" curva y fix Bismarckia sobre /content/09_MAESTRO_REALISMO.blend
    run_filtered(
        [
            str(B36_BIN), "-b", "--factory-startup",
            "--python-exit-code", "1",
            "--python", "/content/aplicar_lookdev_postes_y_correcciones.py",
            "--",
            "--blender-worker",
            "--input", str(LOCAL_BLEND_36),
            "--output", str(LOCAL_BLEND_36),
            "--assets-dir", str(ASSETS_DIR),
        ],
        ("[bismarckia]", "[postes]", "[world]", "[sun]", "[comp]", "[asphalt]", "[ground]", "[gn]", "[foliage]", "[shrubs]", "[audit]", "[worker]", "Saved", "Error", "Traceback"),
    )

    # Abrir en Blender 4.5.9 LTS, activar AgX, guardar B45_AGX y renderizar las 6 vistas QA
    inner_p = Path("/content/b45_agx_render_inner.py")
    inner_p.write_text(B45_CONVERT_AND_RENDER_CODE, encoding="utf-8")
    run_filtered(
        [
            str(B45_BIN), "-b", "--factory-startup",
            str(LOCAL_BLEND_36),
            "--python-exit-code", "1",
            "--python", str(inner_p),
        ],
        ("[B45_BL]", "Saved:", "Error", "Traceback"),
    )

    # Respaldar blend B45_AGX y 6 renders a Google Drive montado
    drive_real = Path("/content/drive/MyDrive/Planos IUAC/escenas/trabajo/00_realismo")
    drive_qa = Path("/content/drive/MyDrive/Planos IUAC/renders/trabajo/00_realismo_qa")
    if Path("/content/drive/MyDrive/Planos IUAC").is_dir():
        drive_real.mkdir(parents=True, exist_ok=True)
        drive_qa.mkdir(parents=True, exist_ok=True)
        shutil.copy2(LOCAL_BLEND_45, drive_real / LOCAL_BLEND_45.name)
        for p in sorted(LOCAL_QA_DIR.glob("*.png")):
            shutil.copy2(p, drive_qa / p.name)
        print("[B45] Respaldado 09_MAESTRO_REALISMO_B45_AGX.blend y PNGs a Drive.", flush=True)
