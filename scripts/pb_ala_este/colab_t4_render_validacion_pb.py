"""
Corre DENTRO de la VM Google Colab T4 mediante:
    colab exec -s val_pb_t4 --timeout 900 -f colab_t4_render_validacion_pb.py

Pipeline efimero de 2 subprocesos para evitar OOM en Colab 12.67 GiB RAM (sin swap):
  - Subproceso A: abre /content/escena_fachada_360.blend (read-only), elimina
    colecciones de respaldo/techos/muros viejos/arboles Este, elimina modificadores
    NODES "Smooth by Angle" y capa SUBSURF, aplica la fachada Este/NE modificada
    en memoria, purga huerfanos y guarda /tmp/fachada_mod_slim.blend (libera heap).
  - Subproceso B: abre /tmp/fachada_mod_slim.blend, anexa /content/escena_ala_este_planta_baja.blend
    (solo colecciones activas, sin plantillas *_Tpl_*), verifica aserciones de sillas
    del Auditorio, y renderiza 3 vistas en Blender 4.5.9 LTS + AgX - Medium High Contrast
    + Cycles GPU (OPTIX, fallback CUDA, CERO CPU) + OpenImageDenoise (RGB_ALBEDO_NORMAL),
    sin loop im.scale().
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

B45_DIR = Path("/content/blender45")
B45_BIN = B45_DIR / "blender"
B45_URL = "https://download.blender.org/release/Blender4.5/blender-4.5.9-linux-x64.tar.xz"
FACHADA_BLEND = Path("/content/escena_fachada_360.blend")
PB_BLEND = Path("/content/escena_ala_este_planta_baja.blend")
SLIM_BLEND = Path("/tmp/fachada_mod_slim.blend")
TEX_CACHE = Path("/tmp/tex_cache")
OUT_DIR = Path("/content/val_renders")


def ensure_pillow() -> None:
    try:
        import PIL  # noqa: F401
        print("[T4_VAL] Pillow OK", flush=True)
    except ImportError:
        print("[T4_VAL] Installing Pillow...", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "Pillow"], check=True)


SHRINK_SCRIPT = r'''
import json
import sys
from pathlib import Path
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
manifest = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
resized = 0
skipped = 0
errors = 0
bytes_before = 0
bytes_after = 0
for item in manifest:
    p = Path(item["path"])
    max_dim = int(item["max_dim"])
    if not p.is_file():
        continue
    sz0 = p.stat().st_size
    bytes_before += sz0
    if p.suffix.lower() in (".exr", ".hdr"):
        bytes_after += sz0
        skipped += 1
        continue
    try:
        with Image.open(p) as im:
            w, h = im.size
            if max(w, h) <= max_dim:
                bytes_after += sz0
                skipped += 1
                continue
            scale = max_dim / float(max(w, h))
            nw, nh = max(16, int(round(w * scale))), max(16, int(round(h * scale)))
            fmt = im.format
            mode = im.mode
            if mode not in ("RGB", "RGBA", "L", "LA"):
                im = im.convert("RGBA" if "A" in mode else "RGB")
            im_r = im.resize((nw, nh), Image.Resampling.LANCZOS)
            ext = p.suffix.lower()
            if ext in (".jpg", ".jpeg"):
                if im_r.mode not in ("RGB", "L"):
                    im_r = im_r.convert("RGB")
                im_r.save(p, format="JPEG", quality=88, optimize=True)
            elif ext == ".png":
                im_r.save(p, format="PNG")
            elif ext == ".webp":
                im_r.save(p, format="WEBP", quality=88)
            else:
                im_r.save(p, format=fmt or "PNG")
            resized += 1
            bytes_after += p.stat().st_size
    except Exception:
        errors += 1
        bytes_after += sz0
print(f"[SHRINK] total={len(manifest)} resized={resized} skipped={skipped} errors={errors} {(bytes_before-bytes_after)/1e6:.2f}MB saved ({bytes_before/1e6:.1f}->{bytes_after/1e6:.1f}MB)", flush=True)
'''


def check_gpu() -> None:
    print("[T4_VAL] Checking GPU via nvidia-smi...", flush=True)
    res = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], capture_output=True, text=True)
    print(f"[T4_VAL] nvidia-smi rc={res.returncode}: {res.stdout.strip()} {res.stderr.strip()}", flush=True)
    if res.returncode != 0 or not res.stdout.strip():
        raise RuntimeError("No NVIDIA GPU detected in Colab session — aborting (no CPU fallback).")


def ensure_blender45() -> None:
    if not B45_BIN.is_file():
        t0 = time.time()
        print("[T4_VAL] Descargando e instalando Blender 4.5.9 LTS...", flush=True)
        tar_p = Path("/content/blender-4.5.9.tar.xz")
        subprocess.run(["wget", "-q", "-O", str(tar_p), B45_URL], check=True)
        B45_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-xf", str(tar_p), "-C", str(B45_DIR), "--strip-components=1"], check=True)
        tar_p.unlink(missing_ok=True)
        print(f"[T4_VAL] Blender 4.5.9 LTS listo en {time.time() - t0:.1f}s", flush=True)
    ver = subprocess.run([str(B45_BIN), "--version"], capture_output=True, text=True, check=True)
    print("[T4_VAL] " + ver.stdout.splitlines()[0], flush=True)


STAGE1_SCRIPT = r'''
import gc
import math
from collections import Counter

import bpy
from mathutils import Vector

SLIM_BLEND = "/tmp/fachada_mod_slim.blend"

EAST_NE_MOD = [
    (30.15, 0.00),
    (30.15, 6.49),
    (33.94, 6.49),
    (33.94, 10.51),
    (30.90, 10.51),
    (30.90, 19.36),
    (33.49, 19.36),
    (33.49, 27.25),
    (42.31, 27.25),
    (42.31, 35.78),
    (20.65, 35.78),
    (20.65, 45.60),
]


def mem_stat():
    rss = 0.0
    avail = 0.0
    total = 0.0
    try:
        with open("/proc/self/status") as f:
            for l in f:
                if l.startswith("VmRSS:"):
                    rss = int(l.split()[1]) / (1024.0 * 1024.0)
                    break
        with open("/proc/meminfo") as f:
            for l in f:
                if l.startswith("MemAvailable:"):
                    avail = int(l.split()[1]) / (1024.0 * 1024.0)
                elif l.startswith("MemTotal:"):
                    total = int(l.split()[1]) / (1024.0 * 1024.0)
    except Exception:
        pass
    return f"RSS={rss:.2f}GB Avail={avail:.2f}GB/{total:.2f}GB"


def world_bbox(o):
    mw = o.matrix_world
    pts = [mw @ Vector(c) for c in o.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def collect_col_objs(col):
    seen = set()
    res = []
    stack = [col]
    while stack:
        c = stack.pop()
        for o in list(c.objects):
            if o.name not in seen:
                seen.add(o.name)
                res.append(o)
        stack.extend(list(c.children))
    return res


def remove_tree_data(o, to_remove):
    if o in to_remove:
        return
    to_remove.add(o)
    for ch in list(o.children):
        remove_tree_data(ch, to_remove)


def purge_orphans():
    for _ in range(3):
        try:
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            break
    gc.collect()


def build_wall_segment(name, p0, p1, z0, z1, thick, mat, target_col):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    ang = math.atan2(dy, dx)
    cx, cy, cz = (p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5, (z0 + z1) * 0.5
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(cx, cy, cz))
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = (length, thick, z1 - z0)
    ob.rotation_euler = (0.0, 0.0, ang)
    if mat:
        ob.data.materials.append(mat)
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    target_col.objects.link(ob)
    return ob


print(f"[T4_VAL][S1] START {mem_stat()}", flush=True)

# 0. Capturar material azul de fachada antes de borrar nada
mat_blue = None
ref_wall = bpy.data.objects.get("IUAC_Frente_Muro_EsquinaDer") or bpy.data.objects.get("IUAC_Este_Tramo0")
if ref_wall and ref_wall.data and ref_wall.data.materials:
    mat_blue = ref_wall.data.materials[0]

# 1. Eliminar colecciones temporales interiores de fachada
del_fachada = set()
for col_nm in ("07_Respaldo_Interior_Temporal", "07b_Int_Recorrido_Aeropuerto"):
    col = bpy.data.collections.get(col_nm)
    if col:
        for o in collect_col_objs(col):
            remove_tree_data(o, del_fachada)
        try:
            bpy.data.collections.remove(col)
        except Exception:
            pass

# 2. Marcar muros Este antiguos, anexos y arboles Este
old_east_hide = (
    "IUAC_Este_Saliente1", "IUAC_Este_Saliente2", "IUAC_Este_Tramo0",
    "IUAC_Este_Tramo_Airside", "IUAC_Este_Saliente_Ventana",
    "IUAC_Este_Entrecalle_1.40_N", "IUAC_Este_Entrecalle_1.40_S",
    "IUAC_Este_Entrecalle_2.85_N", "IUAC_Este_Entrecalle_2.85_S",
    "IUAC_Este_Alero_Gris",
    "IUAC_Anexo_Bano_Norte", "IUAC_Enlace_Bano_Norte",
    "IUAC_Barandal_Azotea",
    "Azotea_Muro_Div_Botagua", "Azotea_Muro_Div_Zocalo", "Azotea_Muro_Divisorio_Airside",
    "Azotea_Tanque_Agua_Negro_NE", "Azotea_Tanque_Agua_Negro_NE_Tapa",
    "Entorno_Arbol_01", "Entorno_Arbol_02", "Entorno_Arbol_03",
    "Entorno_Arbol_Copa_Densa_01", "Entorno_Arbol_Copa_Densa_02", "Entorno_Arbol_Copa_Densa_03",
)
for nm in old_east_hide:
    o = bpy.data.objects.get(nm)
    if o:
        remove_tree_data(o, del_fachada)
for o in list(bpy.data.objects):
    if o.name.startswith(("IUAC_Este_Coping_", "Bano_Norte_Vent_")):
        remove_tree_data(o, del_fachada)

# Destapar PB Ala Este (roofs)
hidden_roofs = []
keep_prefixes = (
    "IUAC_Frente_", "IUAC_Puerta", "IUAC_Ventanal", "IUAC_Pretil",
    "IUAC_Este_Ventana", "IUAC_Este_Visera", "IUAC_Reflectores",
    "Jardinera_Real_IUAC", "Airside_Pilar", "Airside_Porton",
    "Airside_Friso", "Airside_Entrecalle", "Airside_Barandal",
)
for col_name in ("01_Ext_Ala_Derecha_IUAC", "05_Ext_Fachada_Airside"):
    col = bpy.data.collections.get(col_name)
    if not col:
        continue
    for o in collect_col_objs(col):
        if o.type != "MESH" or not o.data or o.hide_render:
            continue
        if o.name.startswith(keep_prefixes):
            continue
        x0, x1, y0, y1, z0, z1 = world_bbox(o)
        hide_it = (
            (x1 > 0.2 and y0 > 0.30 and y1 < 45.20 and z0 >= 3.20)
            or ((x1 - x0) > 8.0 and (y1 - y0) > 8.0 and z0 >= 3.00 and x1 > 1.0)
            or o.name.startswith(("Azotea_Este_", "Airside_Norte_Zocalo"))
        )
        if hide_it:
            remove_tree_data(o, del_fachada)
            hidden_roofs.append(o.name)

for o in list(del_fachada):
    if o.name in bpy.data.objects:
        bpy.data.objects.remove(o, do_unlink=True)

# 3. Reducir huella de modificadores (NODES Smooth by Angle + SUBSURF)
nodes_names = Counter()
removed_sba = 0
removed_subsurf = 0
clamped_subsurf = 0
for o in bpy.data.objects:
    if o.type != "MESH" or not o.data:
        continue
    base_p = len(o.data.polygons)
    for md in list(o.modifiers):
        if md.type == "NODES":
            ng_name = md.node_group.name if md.node_group else ""
            nodes_names[f"{md.name}|{ng_name}"] += 1
            if md.name.startswith(("Smooth by Angle", "Auto Smooth")) or "Smooth by Angle" in ng_name or "Auto Smooth" in ng_name:
                o.modifiers.remove(md)
                removed_sba += 1
        elif md.type == "SUBSURF":
            if base_p >= 2000:
                o.modifiers.remove(md)
                removed_subsurf += 1
            else:
                if md.levels > 1 or md.render_levels > 1:
                    md.levels = min(md.levels, 1)
                    md.render_levels = min(md.render_levels, 1)
                    clamped_subsurf += 1
print(f"[T4_VAL][S1] Top NODES mods: {nodes_names.most_common(5)}", flush=True)
print(f"[T4_VAL][S1] Removed {len(del_fachada)} objs ({len(hidden_roofs)} roofs), {removed_sba} SmoothByAngle, {removed_subsurf} heavy SUBSURF, clamped {clamped_subsurf} SUBSURF", flush=True)

# 4. Ajustes geometricos temporales de fachada Este/NE
for nm in ("IUAC_Este_Ventana_Aluminio_Marco", "IUAC_Este_Ventana_Aluminio_Vidrio", "IUAC_Este_Visera_Gris"):
    o = bpy.data.objects.get(nm)
    if o:
        x0, x1, _, _, _, _ = world_bbox(o)
        if "Visera" in nm:
            o.matrix_world.translation.x += (30.15 - x0)
        else:
            o.matrix_world.translation.x += (30.15 - (x0 + x1) * 0.5)

esq = bpy.data.objects.get("IUAC_Frente_Muro_EsquinaDer")
if esq and esq.type == "MESH":
    mw = esq.matrix_world.copy()
    mw_inv = mw.inverted()
    for v in esq.data.vertices:
        p = mw @ v.co
        if p.x > 28.0:
            p.x = 30.15
            v.co = mw_inv @ p
    esq.data.update()

for nm in ("Airside_Pilar_Final", "Airside_Porton_Embarque_05_Marco", "Airside_Porton_Embarque_05_Vidrio"):
    o = bpy.data.objects.get(nm)
    if o and o.type == "MESH":
        x0, x1, _, _, _, _ = world_bbox(o)
        if x1 > 20.70:
            if nm == "Airside_Pilar_Final":
                mw = o.matrix_world.copy()
                mw_inv = mw.inverted()
                for v in o.data.vertices:
                    p = mw @ v.co
                    if p.x > 20.65:
                        p.x = 20.65
                        v.co = mw_inv @ p
                o.data.update()
            else:
                o.matrix_world.translation.x -= 4.50

mod_col = bpy.data.collections.new("_TEMP_Fachada_Este_Modificada")
bpy.context.scene.collection.children.link(mod_col)
for i in range(len(EAST_NE_MOD) - 1):
    build_wall_segment(f"MOD_Este_Seg_{i:02d}", EAST_NE_MOD[i], EAST_NE_MOD[i + 1], 0.00, 3.90, 0.30, mat_blue, mod_col)

purge_orphans()
print(f"[T4_VAL][S1] Saving slim blend {SLIM_BLEND} | objs={len(bpy.data.objects)} imgs={len(bpy.data.images)} | {mem_stat()}", flush=True)
bpy.ops.wm.save_as_mainfile(filepath=SLIM_BLEND, compress=False)
print(f"[T4_VAL][S1] DONE {mem_stat()}", flush=True)
'''


STAGE2_SCRIPT = r'''
import gc
import time
from pathlib import Path

import bpy
from mathutils import Vector

PB_BLEND = Path("/content/escena_ala_este_planta_baja.blend")
OUT_DIR = Path("/content/val_renders")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def mem_stat():
    rss = 0.0
    avail = 0.0
    total = 0.0
    try:
        with open("/proc/self/status") as f:
            for l in f:
                if l.startswith("VmRSS:"):
                    rss = int(l.split()[1]) / (1024.0 * 1024.0)
                    break
        with open("/proc/meminfo") as f:
            for l in f:
                if l.startswith("MemAvailable:"):
                    avail = int(l.split()[1]) / (1024.0 * 1024.0)
                elif l.startswith("MemTotal:"):
                    total = int(l.split()[1]) / (1024.0 * 1024.0)
    except Exception:
        pass
    return f"RSS={rss:.2f}GB Avail={avail:.2f}GB/{total:.2f}GB"


def look_at(cam_obj, target):
    direction = Vector(target) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def remove_tree_data(o, to_remove):
    if o in to_remove:
        return
    to_remove.add(o)
    for ch in list(o.children):
        remove_tree_data(ch, to_remove)


def purge_orphans():
    for _ in range(3):
        try:
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            break
    gc.collect()


print(f"[T4_VAL][S2] STAGE2 OPEN {mem_stat()}", flush=True)

# 1. Append de escena_ala_este_planta_baja.blend via scene layer_collection (sin plantillas *_Tpl_*)
with bpy.data.libraries.load(str(PB_BLEND), link=False) as (data_from, data_to):
    data_to.scenes = [data_from.scenes[0]]
pb_scene = data_to.scenes[0]
assert pb_scene is not None, "Failed to load scene from PB_BLEND"

active_objs = set()
def walk_active(lc):
    if lc.exclude or lc.collection.hide_render:
        return
    for o in lc.collection.objects:
        active_objs.add(o)
    for ch in lc.children:
        walk_active(ch)
walk_active(pb_scene.view_layers[0].layer_collection)

template_objs = set()
def add_col_objs_rec(col):
    for o in col.objects:
        template_objs.add(o)
    for ch in col.children:
        add_col_objs_rec(ch)

for col in bpy.data.collections:
    if "Tpl" in col.name or "Template" in col.name:
        add_col_objs_rec(col)
for o in list(active_objs):
    if o.instance_collection is not None:
        add_col_objs_rec(o.instance_collection)

pb_col = bpy.data.collections.new("_TEMP_PB_Ala_Este_Modificada")
bpy.context.scene.collection.children.link(pb_col)
linked_objs = [o for o in active_objs if o not in template_objs]
for o in linked_objs:
    if o.name not in pb_col.objects:
        pb_col.objects.link(o)

anchor = bpy.data.objects.new("_TEMP_PB_Anchor", None)
anchor.location = (3.44, 0.44, 0.00)
pb_col.objects.link(anchor)
for o in linked_objs:
    if o.parent is None and o.type != "CAMERA":
        o.parent = anchor

del_pb = set()
for o in active_objs:
    if o.name in ("Mesh_0", "02_Techos_LED"):
        remove_tree_data(o, del_pb)
    elif o.type == "LIGHT":
        remove_tree_data(o, del_pb)
    elif o.parent and o.parent.name == "02_Techos_LED":
        remove_tree_data(o, del_pb)
for o in list(del_pb):
    if o.name in bpy.data.objects:
        bpy.data.objects.remove(o, do_unlink=True)

bpy.data.scenes.remove(pb_scene)

# Eliminar tambien modificadores NODES Auto Smooth / Smooth by Angle y cap SUBSURF en objetos anexados
removed_sba_pb = 0
removed_sub_pb = 0
clamped_sub_pb = 0
for o in bpy.data.objects:
    if o.type != "MESH" or not o.data:
        continue
    base_p = len(o.data.polygons)
    for md in list(o.modifiers):
        if md.type == "NODES":
            ng_name = md.node_group.name if md.node_group else ""
            if md.name.startswith(("Smooth by Angle", "Auto Smooth")) or "Smooth by Angle" in ng_name or "Auto Smooth" in ng_name:
                o.modifiers.remove(md)
                removed_sba_pb += 1
        elif md.type == "SUBSURF":
            if base_p >= 2000:
                o.modifiers.remove(md)
                removed_sub_pb += 1
            elif md.levels > 1 or md.render_levels > 1:
                md.levels = min(md.levels, 1)
                md.render_levels = min(md.render_levels, 1)
                clamped_sub_pb += 1

# Liberar colecciones no referenciadas por escena ni instance_collection
used_cols = set()
def mark_col(c):
    if c in used_cols:
        return
    used_cols.add(c)
    for ch in c.children:
        mark_col(ch)
    for ob in c.objects:
        if ob.instance_collection:
            mark_col(ob.instance_collection)
mark_col(bpy.context.scene.collection)
removed_cols = 0
for c in list(bpy.data.collections):
    if c not in used_cols:
        bpy.data.collections.remove(c)
        removed_cols += 1

purge_orphans()
bpy.context.view_layer.update()

# 2. Aserciones anti doble-desplazamiento en sillas del Auditorio
n3 = bpy.data.objects.get("Auditorio_Silla_F01_N3")
assert n3 is not None, "Missing Auditorio_Silla_F01_N3 after append"
n3_y = n3.matrix_world.translation.y
print(f"[T4_VAL] CHECK Auditorio_Silla_F01_N3 world.y = {n3_y:.3f} (esperado [34.50, 34.75])", flush=True)
assert 34.50 <= n3_y <= 34.75, f"Auditorio_Silla_F01_N3 world.y={n3_y:.3f} fuera de [34.50, 34.75]"
tpl_chair_col = bpy.data.collections.get("Coord_Tpl_chair_visitor_alt")
assert tpl_chair_col is not None, "Missing Coord_Tpl_chair_visitor_alt"
bad_parents = [(o.name, o.parent.name) for o in tpl_chair_col.objects if o.parent == anchor or (o.name == "Coord_Silla_Visita_Estud_Root" and o.parent is not None)]
print(f"[T4_VAL] CHECK Coord_Tpl_chair_visitor_alt bad_parents={bad_parents}", flush=True)
assert not bad_parents, f"Template objects in Coord_Tpl_chair_visitor_alt incorrectly parented: {bad_parents}"

print(f"[T4_VAL][S2] Appended {len(linked_objs)} active objs (rm_pb={len(del_pb)}, rm_cols={removed_cols}, rm_sba={removed_sba_pb}, rm_sub={removed_sub_pb}, clamp_sub={clamped_sub_pb}) | imgs={len(bpy.data.images)} | {mem_stat()}", flush=True)

# 2b. Reducir pico ImBuf 4K: memory_cache_limit=256, dedup SHA-256 sin decodificar, export+PIL shrink fuera de Blender
import hashlib
import json
import os
import shutil
import subprocess

bpy.context.preferences.system.memory_cache_limit = 256

imgs_before_dedup = len(bpy.data.images)
sha_to_canon = {}
remap_img = {}
for im in list(bpy.data.images):
    if not im.packed_file:
        continue
    h = hashlib.sha256(im.packed_file.data).hexdigest()
    if h in sha_to_canon:
        remap_img[im] = sha_to_canon[h]
    else:
        sha_to_canon[h] = im
if remap_img:
    for mat in bpy.data.materials:
        if mat.use_nodes and mat.node_tree:
            for n in mat.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image in remap_img:
                    n.image = remap_img[n.image]
    for im in list(remap_img.keys()):
        if im.users == 0:
            bpy.data.images.remove(im)
purge_orphans()
print(f"[T4_VAL][S2] Dedup imgs SHA-256: {imgs_before_dedup} -> {len(bpy.data.images)} (remapped={len(remap_img)}) | {mem_stat()}", flush=True)

tex_dir = Path("/tmp/tex_cache")
if tex_dir.exists():
    shutil.rmtree(tex_dir, ignore_errors=True)
tex_dir.mkdir(parents=True, exist_ok=True)

hi_kw = ("ortofoto", "faldon", "valla", "fascia", "iuac", "inac", "baer", "senal", "logo", "pizarra", "cartel")
fmt_ext = {
    "PNG": ".png", "JPEG": ".jpg", "JPEG2000": ".jp2", "WEBP": ".webp",
    "TIFF": ".tif", "BMP": ".bmp", "TARGA": ".tga", "TARGA_RAW": ".tga",
    "OPEN_EXR": ".exr", "OPEN_EXR_MULTILAYER": ".exr", "HDR": ".hdr",
}

def guess_ext(raw: bytes, im) -> str:
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if raw[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return ".webp"
    if raw[:4] == b"v/1\x01":
        return ".exr"
    if raw[:10] in (b"#?RADIANCE", b"#?RGBE\nFOR"):
        return ".hdr"
    if raw[:2] == b"BM":
        return ".bmp"
    if raw[:4] in (b"II*\x00", b"MM\x00*"):
        return ".tif"
    suf = Path(im.filepath or im.name).suffix.lower()
    if suf in (".png", ".jpg", ".jpeg", ".webp", ".exr", ".hdr", ".bmp", ".tif", ".tiff", ".tga"):
        return suf
    return fmt_ext.get(getattr(im, "file_format", "PNG"), ".png")

manifest = []
exported = 0
for idx, im in enumerate(list(bpy.data.images)):
    if not im.packed_file:
        continue
    raw = bytes(im.packed_file.data)
    ext = guess_ext(raw, im)
    disk_p = tex_dir / f"img_{idx:04d}{ext}"
    disk_p.write_bytes(raw)
    cs = im.colorspace_settings.name
    am = im.alpha_mode
    im.unpack(method="REMOVE")
    im.source = "FILE"
    im.filepath = str(disk_p)
    im.colorspace_settings.name = cs
    im.alpha_mode = am
    nm_l = (im.name + " " + (im.filepath or "")).lower()
    max_dim = 1024 if any(k in nm_l for k in hi_kw) else 512
    manifest.append({"path": str(disk_p), "max_dim": max_dim})
    exported += 1

manifest_p = tex_dir / "manifest.json"
manifest_p.write_text(json.dumps(manifest), encoding="utf-8")
gc.collect()
colab_py = os.environ["COLAB_PYTHON"]
res = subprocess.run([colab_py, "/tmp/shrink_tex.py", str(manifest_p)], capture_output=True, text=True)
print(res.stdout.strip(), flush=True)
if res.returncode != 0:
    print(res.stderr.strip(), flush=True)
    raise RuntimeError(f"shrink_tex.py failed rc={res.returncode}")
print(f"[T4_VAL][S2] Exported+shrank {exported} packed imgs externally | {mem_stat()}", flush=True)

# 3. Configurar Blender 4.5.9 LTS + AgX + Cycles GPU OPTIX/CUDA + OIDN (CERO loop im.scale!)
sc = bpy.context.scene
sc.view_settings.view_transform = "AgX"
try:
    sc.view_settings.look = "AgX - Medium High Contrast"
except Exception as exc:
    print(f"[T4_VAL] WARN look: {exc}", flush=True)
    sc.view_settings.look = "None"
sc.view_settings.exposure = -0.25
sc.view_settings.gamma = 1.0

prefs = bpy.context.preferences.addons["cycles"].preferences
backend_used = None
gpu_names = []
for backend in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = backend
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == backend]
        if gpus:
            for d in prefs.devices:
                d.use = (d.type == backend)
            backend_used = backend
            gpu_names = [d.name for d in gpus]
            break
    except Exception as exc:
        print(f"[T4_VAL] {backend} unavailable: {exc}", flush=True)

if not backend_used:
    raise RuntimeError("No GPU Cycles backend (OPTIX/CUDA) available — aborting (no CPU fallback).")

sc.render.engine = "CYCLES"
sc.cycles.device = "GPU"
sc.cycles.samples = 48
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.025
sc.cycles.use_denoising = True
sc.cycles.denoiser = "OPENIMAGEDENOISE"
sc.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
sc.render.use_simplify = True
sc.render.simplify_subdivision_render = 1
sc.cycles.texture_limit_render = "1024"
sc.cycles.max_bounces = 6
sc.cycles.diffuse_bounces = 3
sc.cycles.glossy_bounces = 2
sc.cycles.transmission_bounces = 4
sc.cycles.transparent_max_bounces = 8
sc.cycles.use_light_tree = True
sc.render.use_persistent_data = False
sc.cycles.use_auto_tile = True
sc.cycles.tile_size = 512
sc.cycles.debug_use_spatial_splits = False
if hasattr(sc.cycles, "debug_use_compact_bvh"):
    sc.cycles.debug_use_compact_bvh = True
sc.render.resolution_x = 1920
sc.render.resolution_y = 1350
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = "PNG"
print(f"[QA_VERIFY] Blender=4.5.9 LTS | CM={sc.view_settings.view_transform}/{sc.view_settings.look} | Backend={backend_used} {gpu_names} | Denoiser=OPENIMAGEDENOISE (RGB_ALBEDO_NORMAL) | Samples=48 | use_simplify={sc.render.use_simplify} | TexLimit={sc.cycles.texture_limit_render} | LightTree={sc.cycles.use_light_tree} | MaxBounces={sc.cycles.max_bounces} | Res=1920x1350 | Tile=512", flush=True)

# 4. Renderizar 3 vistas
cam_data = bpy.data.cameras.new("_TEMP_VAL_CAM")
cam_obj = bpy.data.objects.new("_TEMP_VAL_CAM", cam_data)
sc.collection.objects.link(cam_obj)
sc.camera = cam_obj

views = [
    ("01_cenital_completo_fachada_modificada.png", "ORTHO", (-6.0, 12.0, 90.0), None, 114.0),
    ("02_cenital_zoom_ala_este_modificada.png", "ORTHO", (19.0, 18.8, 90.0), None, 54.0),
    ("03_aerea_oblicua_fachada_y_este.png", "PERSP", (50.0, -34.0, 34.0), (10.0, 14.5, 1.5), 34.0),
]
for fname, ctype, loc, tgt, param in views:
    t0 = time.time()
    cam_data.type = ctype
    cam_obj.location = loc
    if ctype == "ORTHO":
        cam_data.ortho_scale = param
        cam_obj.rotation_euler = (0.0, 0.0, 0.0)
    else:
        cam_data.lens = param
        look_at(cam_obj, tgt)
    cam_data.clip_start = 0.2
    cam_data.clip_end = 500.0
    out_p = OUT_DIR / fname
    sc.render.filepath = str(out_p)
    bpy.ops.render.render(write_still=True)
    print(f"[T4_VAL] OK {fname} -> {time.time() - t0:.1f}s ({out_p.stat().st_size // 1024} KB) | {mem_stat()}", flush=True)

print("[T4_VAL] DONE — escena_fachada_360.blend NOT modified.", flush=True)
'''


def run_blender_stage(label: str, cmd: list[str], env: dict[str, str] | None = None) -> None:
    print(f"[T4_VAL] === {label} === $ {' '.join(cmd)}", flush=True)
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, env=env)
    assert proc.stdout is not None
    tail: list[str] = []
    last_progress_t = 0.0
    for line in proc.stdout:
        s = line.rstrip("\r\n")
        tail.append(s)
        if len(tail) > 40:
            tail.pop(0)
        now = time.time()
        if any(m in s for m in ("[T4_VAL]", "[QA_VERIFY]", "[SHRINK]", "Saved:", "Error", "ERROR", "Traceback", "RuntimeError", "Exception")):
            print(s, flush=True)
        elif ("Mem:" in s or "Sample " in s or "Denoising" in s or "Updating" in s or "Syncing" in s) and (now - last_progress_t >= 5.0):
            print(f"[PROG] {s[:180]}", flush=True)
            last_progress_t = now
    rc = proc.wait()
    if rc != 0:
        print(f"=== TAIL {label} ===\n" + "\n".join(tail), flush=True)
        raise RuntimeError(f"Blender 4.5 {label} failed rc={rc}")


if __name__ == "__main__":
    assert FACHADA_BLEND.is_file(), f"Missing {FACHADA_BLEND}"
    assert PB_BLEND.is_file(), f"Missing {PB_BLEND}"
    check_gpu()
    ensure_pillow()
    ensure_blender45()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    s1_p = Path("/tmp/stage1_slim_fachada.py")
    s2_p = Path("/tmp/stage2_append_and_render.py")
    sh_p = Path("/tmp/shrink_tex.py")
    s1_p.write_text(STAGE1_SCRIPT, encoding="utf-8")
    s2_p.write_text(STAGE2_SCRIPT, encoding="utf-8")
    sh_p.write_text(SHRINK_SCRIPT, encoding="utf-8")
    s2_env = os.environ.copy()
    s2_env["COLAB_PYTHON"] = sys.executable
    try:
        run_blender_stage("STAGE1_SLIM", [
            str(B45_BIN), "-b", "--factory-startup",
            str(FACHADA_BLEND),
            "--python-exit-code", "1",
            "--python", str(s1_p),
        ])
        assert SLIM_BLEND.is_file(), f"Missing slim blend {SLIM_BLEND}"
        print(f"[T4_VAL] Slim blend size: {SLIM_BLEND.stat().st_size / 1e6:.1f} MB", flush=True)
        run_blender_stage("STAGE2_RENDER", [
            str(B45_BIN), "-b", "--factory-startup",
            str(SLIM_BLEND),
            "--python-exit-code", "1",
            "--python", str(s2_p),
        ], env=s2_env)
    finally:
        SLIM_BLEND.unlink(missing_ok=True)
        shutil.rmtree(TEX_CACHE, ignore_errors=True)
        print("[T4_VAL] Cleaned up /tmp/fachada_mod_slim.blend & /tmp/tex_cache", flush=True)
