"""
scripts/storyboard/render_playblast_30fps_t4.py

Orquestador + worker headless para Colab GPU Tesla T4 (Blender 4.5.9 LTS):
  1. Construye `/content/11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend` a partir de
     `/content/10_MAESTRO_REALISMO_L4.blend` (ESTRICTAMENTE SOLO LECTURA) usando
     `setup_storyboard_cameras_30fps.py` si aun no existe.
  2. Modos:
       --mode probe      -> Benchmark 5 frames (Workbench EGL vs Xvfb vs Cycles CUDA Clay)
                            + 1 frame clave por cada uno de los 37 planos en
                            `/content/playblast_out/playblast_probe_sheet.png`.
       --mode playblast  -> TODOS los 7,620 frames (1..7620) @ 30 FPS EXACTOS,
                            1280x720 SIN TEXTURAS (todas las imagenes purgadas en memoria),
                            con HUD burn-in (Frame/Timecode/Toma/Camara/Lente),
                            concatenados en H.264 yuv420p (`+faststart`):
                            `/content/playblast_out/01_PLAYBLAST_Storyboard_IUAC_30fps.mp4`
                            + hoja de contacto de 20 frames extraidos del MP4.
       --mode stills10   -> Los 10 nuevos fotogramas clave en Cycles GPU T4 real
                            (1280x720 @ 48 spp, AgX, CUDA, OIDN GPU):
                            v5_5..v5_12 (8 tomas dron Taller -> APP) +
                            v6_3_twr_persianas (F5610) + v6_4_twr_proyectores (F5735).

NUNCA guarda ni modifica `.blend` durante probe/playblast/stills10.
"""
from __future__ import annotations

import argparse
import ctypes
import gc
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

B45_DIR = Path("/content/blender45")
B45_BIN = B45_DIR / "blender"
B45_URL = "https://download.blender.org/release/Blender4.5/blender-4.5.9-linux-x64.tar.xz"
SRC_BLEND_DEFAULT = Path("/content/10_MAESTRO_REALISMO_L4.blend")
ANIM_BLEND_DEFAULT = Path("/content/11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend")
SETUP_SCRIPT_DEFAULT = Path("/content/setup_storyboard_cameras_30fps.py")
META_JSON_DEFAULT = Path("/content/storyboard_shots_meta.json")
QA_JSON_DEFAULT = Path("/content/storyboard_cameras_bvh_qa.json")
OUT_ROOT_DEFAULT = Path("/content/playblast_out")
ASSETS_DIR = Path("/content/l4_assets")
GOLDEN_HDRI_4K = ASSETS_DIR / "qwantani_late_afternoon_puresky_4k.exr"
UA = {"User-Agent": "Mozilla/5.0"}

FPS = 30
RES_X = 1280
RES_Y = 720


def ensure_deps() -> None:
    res = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader"],
        capture_output=True, text=True,
    )
    print(f"[PB_T4] GPU: {res.stdout.strip()} {res.stderr.strip()}", flush=True)
    if res.returncode != 0 or not res.stdout.strip():
        raise RuntimeError("No se detecto GPU NVIDIA en Colab.")
    print(subprocess.run(["free", "-h"], capture_output=True, text=True).stdout.strip(), flush=True)

    need_apt = False
    for bin_name in ("ffmpeg", "ffprobe", "xvfb-run"):
        if shutil.which(bin_name) is None:
            need_apt = True
            break
    if need_apt:
        print("[PB_T4] Instalando dependencias de sistema (xvfb, libgl/egl, ffmpeg)...", flush=True)
        subprocess.run(["apt-get", "update", "-qq"], check=True)
        subprocess.run(
            [
                "apt-get", "install", "-y", "-qq",
                "libxrender1", "libxi6", "libxxf86vm1", "libxfixes3",
                "libgl1", "libegl1", "libgles2", "xvfb", "ffmpeg",
            ],
            check=True,
        )

    if not B45_BIN.is_file():
        t0 = time.time()
        print("[PB_T4] Descargando Blender 4.5.9 LTS...", flush=True)
        tar_p = Path("/content/blender-4.5.9.tar.xz")
        subprocess.run(["wget", "-q", "-O", str(tar_p), B45_URL], check=True)
        B45_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-xf", str(tar_p), "-C", str(B45_DIR), "--strip-components=1"], check=True)
        tar_p.unlink(missing_ok=True)
        print(f"[PB_T4] Blender 4.5.9 listo en {time.time() - t0:.1f}s", flush=True)
    ver = subprocess.run([str(B45_BIN), "--version"], capture_output=True, text=True, check=True)
    print("[PB_T4] " + ver.stdout.splitlines()[0], flush=True)


def ensure_golden_hdri() -> Path:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    if GOLDEN_HDRI_4K.is_file() and GOLDEN_HDRI_4K.stat().st_size > 1_000_000:
        return GOLDEN_HDRI_4K
    try:
        req = urllib.request.Request("https://api.polyhaven.com/files/qwantani_late_afternoon_puresky", headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
        url = data["hdri"]["4k"]["exr"]["url"]
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
            GOLDEN_HDRI_4K.write_bytes(r.read())
    except Exception as exc:
        print(f"[PB_T4] WARN Golden HDRI: {exc}", flush=True)
    return GOLDEN_HDRI_4K


def ensure_animated_blend(src_blend: Path, anim_blend: Path, setup_script: Path, qa_json: Path, meta_json: Path) -> None:
    if anim_blend.is_file() and meta_json.is_file() and anim_blend.stat().st_size > 100_000_000:
        print(f"[PB_T4] Blend animado presente: {anim_blend} ({anim_blend.stat().st_size / 1048576:.1f} MB)", flush=True)
        return
    if not src_blend.is_file():
        raise FileNotFoundError(f"Falta blend fuente: {src_blend}")
    cmd = [
        str(B45_BIN), "-b", "--factory-startup", str(src_blend),
        "--python-exit-code", "1",
        "--python", str(setup_script),
        "--",
        "--output", str(anim_blend),
        "--qa-json", str(qa_json),
        "--meta-json", str(meta_json),
    ]
    print("[PB_T4] Construyendo 11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend...", flush=True)
    subprocess.run(cmd, check=True)


def _make_contact_sheet(img_items: list[tuple[str, Path]], out_path: Path, title: str, cols: int = 5) -> Path | None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "Pillow"], check=True)
        from PIL import Image, ImageDraw, ImageFont

    valid = [(lbl, p) for lbl, p in img_items if p.is_file() and p.stat().st_size > 2_000]
    if not valid:
        return None
    tw, th, pad, hh = 384, 216, 10, 48
    rows = math.ceil(len(valid) / cols)
    canvas = Image.new("RGB", (cols * tw + (cols + 1) * pad, hh + rows * th + (rows + 1) * pad), (10, 15, 26))
    draw = ImageDraw.Draw(canvas)
    try:
        ft = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
        fl = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 13)
    except Exception:
        ft = ImageFont.load_default()
        fl = ImageFont.load_default()
    draw.text((pad, 13), title, fill=(240, 246, 255), font=ft)
    for i, (lbl, p) in enumerate(valid):
        r, c = divmod(i, cols)
        x0 = pad + c * (tw + pad)
        y0 = hh + pad + r * (th + pad)
        with Image.open(p).convert("RGB") as im:
            im = im.resize((tw, th), Image.Resampling.LANCZOS)
            canvas.paste(im, (x0, y0))
        draw.rectangle([x0, y0, x0 + min(tw, 210), y0 + 22], fill=(8, 16, 32))
        draw.text((x0 + 6, y0 + 4), lbl[:28], fill=(250, 204, 21), font=fl)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    print(f"[PB_T4] Contact sheet -> {out_path} ({len(valid)} tiles)", flush=True)
    return out_path


# ---------------------------------------------------------------------------
# Worker ejecutado DENTRO de Blender 4.5.9 LTS (--in-blender)
# ---------------------------------------------------------------------------
def _run_in_blender(args: argparse.Namespace) -> int:
    import bpy
    from mathutils import Vector

    scene = bpy.context.scene
    zone = str(args.zone).strip().lower()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    # Cargar sectores.py opcional
    sectores_mod = None
    sectores_json = None
    for rc in (Path("/content/iuac_repo"), Path("/content")):
        sc = rc / "scripts" / "iuac_core" / "sectores.py"
        if sc.is_file():
            try:
                sp = importlib.util.spec_from_file_location("iuac_core_sectores_pb", str(sc))
                if sp and sp.loader:
                    m = importlib.util.module_from_spec(sp)
                    sys.modules["iuac_core_sectores_pb"] = m
                    sp.loader.exec_module(m)
                    sectores_mod = m
                    jc = rc / "04_Trabajo en equipo" / "sectores_escena.json"
                    sectores_json = jc if jc.is_file() else None
                    break
            except Exception as exc:
                print(f"[PB_BL] WARN sectores.py: {exc}", flush=True)

    def trim_ram():
        gc.collect()
        try:
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except Exception:
            pass

    def _sync_comp(vl_name: str):
        if getattr(scene, "use_nodes", False) and getattr(scene, "node_tree", None):
            for nd in scene.node_tree.nodes:
                if nd.type == "R_LAYERS" and nd.layer != vl_name:
                    nd.layer = vl_name

    def _unexclude_branch(target_vl, col_name: str):
        c = bpy.data.collections.get(col_name)
        if c is not None:
            c.hide_viewport = False
            c.hide_render = False
        on_path = set()

        def find_p(lc):
            hit = (lc.collection.name == col_name)
            for ch in lc.children:
                if find_p(ch):
                    hit = True
            if hit:
                on_path.add(lc.collection.name)
            return hit

        find_p(target_vl.layer_collection)
        if not on_path:
            return

        def app_p(lc):
            cn = lc.collection.name
            if cn == col_name:
                lc.exclude = False
                lc.collection.hide_render = False
                return
            if cn in on_path:
                if lc.exclude:
                    lc.exclude = False
                    lc.collection.hide_render = False
                    for ch in lc.children:
                        if ch.collection.name not in on_path:
                            ch.exclude = True
                for ch in lc.children:
                    if ch.collection.name in on_path:
                        app_p(ch)

        app_p(target_vl.layer_collection)
        target_vl.update()

    def set_zone(z: str):
        vl_map = {
            "exterior_day": "VL_Exterior_Aereo_50km",
            "exterior_golden": "VL_Exterior_Aereo_50km",
            "staircase_fpv": "VL_Interior_PA",
            "planta_alta": "VL_Interior_PA",
            "pb_02b": "VL_Interior_PB_Ala_Este",
            "app_m5": "VL_Interior_APP",
            "twr_sim": "VL_Interior_TWR",
            "twr_real_golden": "VL_Interior_TWR",
            "twr_transition": "VL_Interior_TWR",
        }
        desired = vl_map.get(z, "ViewLayer")
        tvl = scene.view_layers.get(desired) or scene.view_layers[0]
        for vl in scene.view_layers:
            vl.use = (vl.name == tvl.name)
        try:
            bpy.context.window.view_layer = tvl
        except Exception:
            pass
        if sectores_mod is not None and any(vl.name.startswith("VL_") for vl in scene.view_layers):
            try:
                sectores_mod.aplicar_perfil_sector(scene, tvl.name, view_layer=tvl, sync_compositor=True, json_path=sectores_json)
            except Exception as exc:
                print(f"[PB_BL] WARN aplicar_perfil_sector: {exc}", flush=True)
        _sync_comp(tvl.name)

        # Ajustes de visibilidad necesarios por zona SIN destruir los keyframes TWR
        if z in ("exterior_day", "exterior_golden"):
            # En exteriores no mostrar cortinas internas de simulador
            _unexclude_branch(tvl, "SEC_02D_Piso3_Torre_TWR")
            for nm in ("M2_TWR_Interior_Realista", "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL"):
                _unexclude_branch(tvl, nm)
            def _ex_sim(lc):
                if lc.collection.name == "M2_Sim_Estado_SIMULADOR":
                    lc.exclude = True
                    lc.collection.hide_render = True
                    return
                for ch in lc.children:
                    _ex_sim(ch)
            _ex_sim(tvl.layer_collection)
        elif z in ("twr_sim", "twr_real_golden", "twr_transition"):
            for nm in ("SEC_02D_Piso3_Torre_TWR", "M2_TWR_Interior_Realista", "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL", "M2_Sim_Estado_SIMULADOR"):
                _unexclude_branch(tvl, nm)
        elif z == "staircase_fpv":
            _unexclude_branch(tvl, "SEC_01_Edificio_IUAC_Fachada_y_Estructura")
            _unexclude_branch(tvl, "SEC_02E_Recorrido_Comun")
            _unexclude_branch(tvl, "07b_Int_Recorrido_Aeropuerto")
            _unexclude_branch(tvl, "SEC_03_Vialidad_Estacionamiento_y_Accesos")
            _unexclude_branch(tvl, "Realismo_Palmas_Bismarckia")
            _unexclude_branch(tvl, "Realismo_Estacionamiento_Satelital")
        elif z == "planta_alta":
            _unexclude_branch(tvl, "SEC_02E_Recorrido_Comun")
            _unexclude_branch(tvl, "07b_Int_Recorrido_Aeropuerto")
        elif z == "app_m5":
            _unexclude_branch(tvl, "SEC_02E_Recorrido_Comun")
            _unexclude_branch(tvl, "07b_Int_Recorrido_Aeropuerto")

        # Siempre mantener SB_Storyboard_Camaras_30fps activa
        _unexclude_branch(tvl, "SB_Storyboard_Camaras_30fps")

        # Excluir plantillas ocultas
        def _ex_tpl(lc):
            if lc.collection.name == "SEC_09_Plantillas_Tecnicas_Ocultas":
                lc.exclude = True
                lc.collection.hide_render = True
                return
            for ch in lc.children:
                _ex_tpl(ch)
        _ex_tpl(tvl.layer_collection)
        tvl.update()
        return tvl

    def prune_excluded_in_memory(tvl):
        protected = set()
        def walk(lc, pex=False):
            eff = pex or bool(lc.exclude)
            if not eff and not lc.collection.hide_render:
                for o in lc.collection.objects:
                    protected.add(o)
            for ch in lc.children:
                walk(ch, eff)
        walk(tvl.layer_collection, False)
        for nm in ("INT_FINAL_Edificio_IUAC_Root", "Sol_SVBC_Barcelona", "SB_TWR_BlindPivot_Top", "SB_TWR_DoorBlindPivot"):
            o = bpy.data.objects.get(nm)
            if o is not None:
                protected.add(o)
        for o in bpy.data.objects:
            if o.type == "CAMERA" or o.name.startswith("SB_"):
                protected.add(o)
        # Mantener padres, instancias y deps de Geometry Nodes
        template_cols = set()
        seen_cols = set()
        seen_objs = set()
        seen_ngs = set()
        def _scan_nt(nt):
            if nt is None or nt in seen_ngs:
                return
            seen_ngs.add(nt)
            for nd in nt.nodes:
                for attr in ("object", "collection"):
                    ref = getattr(nd, attr, None)
                    if isinstance(ref, bpy.types.Object):
                        protected.add(ref)
                    elif isinstance(ref, bpy.types.Collection):
                        template_cols.add(ref)
                for inp in nd.inputs:
                    dv = getattr(inp, "default_value", None)
                    if isinstance(dv, bpy.types.Object):
                        protected.add(dv)
                    elif isinstance(dv, bpy.types.Collection):
                        template_cols.add(dv)
                if nd.type == "GROUP" and getattr(nd, "node_tree", None) is not None:
                    _scan_nt(nd.node_tree)
        changed = True
        while changed:
            changed = False
            for c in list(template_cols):
                if c in seen_cols:
                    continue
                seen_cols.add(c); changed = True
                for ch in c.children:
                    template_cols.add(ch)
                for o in c.objects:
                    protected.add(o)
            for o in list(protected):
                if o in seen_objs:
                    continue
                seen_objs.add(o); changed = True
                if o.parent is not None:
                    protected.add(o.parent)
                if o.type == "EMPTY" and getattr(o, "instance_collection", None) is not None:
                    template_cols.add(o.instance_collection)
                for mod in o.modifiers:
                    if mod.type == "NODES":
                        for k in mod.keys():
                            val = mod[k]
                            if isinstance(val, bpy.types.Object):
                                protected.add(val)
                            elif isinstance(val, bpy.types.Collection):
                                template_cols.add(val)
                        _scan_nt(getattr(mod, "node_group", None))
        n_before = len(bpy.data.objects)
        rem = [o for o in bpy.data.objects if o not in protected]
        if rem:
            bpy.data.batch_remove(rem)
        for _ in range(2):
            try:
                bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
            except Exception:
                pass
        trim_ram()
        print(f"[PB_BL] PRUNE zone={zone}: objs={n_before}->{len(bpy.data.objects)} imgs={len(bpy.data.images)}", flush=True)

    def strip_textures_and_apply_clay(engine_mode: str):
        # Purga TOTAL de texturas/imagenes en memoria (Playblast 100% sin texturas!)
        if len(bpy.data.images) > 0:
            bpy.data.batch_remove(list(bpy.data.images))

        # Ocultar proxies volumetricos/cloud-gobo opacos en Playblast (no son muros reales)
        for ob in bpy.data.objects:
            if ob.name == "IUAC_LD2_CloudGobo" or ob.name.startswith("IUAC_LD2_Vol_"):
                ob.hide_render = True
                ob.hide_viewport = True

        for mat in bpy.data.materials:
            ml = mat.name.lower()
            is_beam = "sb_mat_projbeam" in ml
            is_glass = any(k in ml for k in ("vidrio", "glass", "cristal", "ventan", "mirilla")) and not is_beam
            is_blackout = any(k in ml for k in ("blackout",))
            is_sim_scr = "m2_sim_pantalla_" in ml and "_alr" in ml
            is_m5_scr = "m5_scr_" in ml
            is_wall = ("pared" in ml) or ("muro" in ml)
            is_red = (not is_wall) and (not is_blackout) and (not is_sim_scr) and any(k in ml for k in ("reja", "rojo", "roja", "marquesina", "terracota", "teja"))
            is_blue = (not is_wall) and (not is_glass) and (not is_sim_scr) and any(k in ml for k in ("azul", "blue"))

            if is_beam:
                mat.diffuse_color = (0.25, 0.85, 1.0, 0.28)
                if hasattr(mat, "show_transparent_back"):
                    mat.show_transparent_back = False
                try:
                    mat.blend_method = "BLEND"
                except Exception:
                    pass
                continue

            if is_sim_scr:
                # Negro mate mientras baja la persiana -> azul claro luminoso al encender proyectores!
                mat.diffuse_color = (0.04, 0.045, 0.055, 1.0)
                for f, col in (
                    (1, (0.04, 0.045, 0.055, 1.0)),
                    (5669, (0.04, 0.045, 0.055, 1.0)),
                    (5670, (0.18, 0.30, 0.42, 1.0)),
                    (5730, (0.76, 0.90, 1.0, 1.0)),
                    (6240, (0.76, 0.90, 1.0, 1.0)),
                    (6241, (0.04, 0.045, 0.055, 1.0)),
                ):
                    mat.diffuse_color = col
                    mat.keyframe_insert(data_path="diffuse_color", frame=f)
                if engine_mode == "CYCLES_CLAY":
                    mat.use_nodes = True
                    nt = mat.node_tree; nt.nodes.clear()
                    out = nt.nodes.new("ShaderNodeOutputMaterial")
                    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
                    bsdf.inputs["Roughness"].default_value = 0.5
                    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
                    es = bsdf.inputs.get("Emission Strength")
                    ec = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
                    if ec is not None:
                        ec.default_value = (0.72, 0.88, 1.0, 1.0)
                    for f, c, e in (
                        (1, (0.04, 0.045, 0.055, 1.0), 0.0),
                        (5669, (0.04, 0.045, 0.055, 1.0), 0.0),
                        (5730, (0.74, 0.88, 1.0, 1.0), 1.4),
                        (6240, (0.74, 0.88, 1.0, 1.0), 1.4),
                        (6241, (0.04, 0.045, 0.055, 1.0), 0.0),
                    ):
                        bsdf.inputs["Base Color"].default_value = c
                        bsdf.inputs["Base Color"].keyframe_insert(data_path="default_value", frame=f)
                        if es is not None:
                            es.default_value = e
                            es.keyframe_insert(data_path="default_value", frame=f)
                continue

            if is_blackout:
                rgba = (0.035, 0.04, 0.05, 1.0)
            elif is_glass:
                rgba = (0.60, 0.80, 0.90, 0.14)
            elif is_m5_scr:
                rgba = (0.14, 0.28, 0.42, 1.0)
            elif is_red:
                rgba = (0.72, 0.36, 0.36, 1.0)
            elif is_blue:
                rgba = (0.50, 0.62, 0.78, 1.0)
            else:
                rgba = (0.76, 0.78, 0.82, 1.0)

            mat.diffuse_color = rgba
            if is_glass:
                if hasattr(mat, "show_transparent_back"):
                    mat.show_transparent_back = False
                try:
                    mat.blend_method = "BLEND"
                except Exception:
                    pass

            if engine_mode == "CYCLES_CLAY":
                mat.use_nodes = True
                nt = mat.node_tree; nt.nodes.clear()
                out = nt.nodes.new("ShaderNodeOutputMaterial")
                if is_glass:
                    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
                    tr.inputs["Color"].default_value = (0.85, 0.93, 0.98, 1.0)
                    nt.links.new(tr.outputs["BSDF"], out.inputs["Surface"])
                else:
                    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
                    bsdf.inputs["Base Color"].default_value = rgba
                    bsdf.inputs["Roughness"].default_value = 0.72 if not is_blackout else 0.92
                    if is_m5_scr:
                        ec = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
                        if ec is not None:
                            ec.default_value = (0.18, 0.42, 0.68, 1.0)
                        if "Emission Strength" in bsdf.inputs:
                            bsdf.inputs["Emission Strength"].default_value = 0.8
                    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        trim_ram()

    def configure_hud_and_format(is_still: bool = False):
        scene.render.resolution_x = RES_X
        scene.render.resolution_y = RES_Y
        scene.render.resolution_percentage = 100
        scene.render.fps = FPS
        scene.render.fps_base = 1.0
        if is_still:
            scene.render.use_stamp = False
            scene.render.image_settings.file_format = "PNG"
            scene.render.image_settings.color_mode = "RGB"
        else:
            scene.render.image_settings.file_format = "JPEG"
            scene.render.image_settings.color_mode = "RGB"
            scene.render.image_settings.quality = 92
            scene.render.use_stamp = True
            scene.render.use_stamp_frame = True
            scene.render.use_stamp_time = True
            scene.render.use_stamp_marker = True
            scene.render.use_stamp_camera = True
            scene.render.use_stamp_lens = True
            scene.render.use_stamp_date = False
            scene.render.use_stamp_filename = False
            scene.render.use_stamp_scene = False
            scene.render.use_stamp_memory = False
            scene.render.use_stamp_render_time = False
            scene.render.stamp_font_size = 18
            scene.render.stamp_foreground = (1.0, 0.95, 0.75, 1.0)
            scene.render.stamp_background = (0.04, 0.06, 0.12, 0.72)

    def configure_workbench():
        scene.use_nodes = False
        scene.render.use_compositing = False
        scene.render.use_sequencer = False
        scene.render.use_simplify = True
        scene.render.simplify_subdivision = 0
        scene.render.simplify_subdivision_render = 0
        scene.render.engine = "BLENDER_WORKBENCH"
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        scene.view_settings.exposure = 0.0
        sh = scene.display.shading
        sh.light = "STUDIO"
        sh.studio_light = "Default"
        sh.color_type = "MATERIAL"
        sh.show_cavity = True
        sh.cavity_type = "SCREEN"
        sh.cavity_ridge_factor = 0.6
        sh.cavity_valley_factor = 0.8
        sh.show_shadows = False
        sh.show_object_outline = False
        try:
            scene.display.render_aa = "FXAA"
        except Exception:
            pass

    def configure_cycles_gpu(samples: int, max_bounces: int, tex_lim: str = "1024", is_clay: bool = False):
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "CUDA"
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == "CUDA"]
        if not gpus:
            raise RuntimeError("Sin GPU CUDA disponible.")
        for d in prefs.devices:
            d.use = (d.type == "CUDA")
        scene.render.engine = "CYCLES"
        scene.cycles.device = "GPU"
        scene.cycles.samples = int(samples)
        scene.cycles.use_adaptive_sampling = not is_clay
        if not is_clay:
            scene.cycles.adaptive_threshold = 0.02
        scene.cycles.max_bounces = int(max_bounces)
        scene.cycles.diffuse_bounces = 1 if is_clay else 5
        scene.cycles.glossy_bounces = 0 if is_clay else 5
        scene.cycles.transmission_bounces = 2 if is_clay else 8
        scene.cycles.transparent_max_bounces = 6 if is_clay else 12
        if hasattr(scene.cycles, "volume_bounces"):
            scene.cycles.volume_bounces = 0
        if hasattr(scene.cycles, "use_light_tree"):
            scene.cycles.use_light_tree = False
        if hasattr(scene.cycles, "texture_limit_render"):
            scene.cycles.texture_limit_render = tex_lim
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        if hasattr(scene.cycles, "denoising_prefilter"):
            scene.cycles.denoising_prefilter = "FAST" if is_clay else "ACCURATE"
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = True
        scene.render.use_simplify = True
        scene.render.simplify_subdivision = 0
        scene.render.simplify_subdivision_render = 0
        scene.render.use_persistent_data = True if is_clay else False
        if is_clay:
            scene.view_settings.view_transform = "Standard"
            scene.view_settings.look = "None"
            scene.view_settings.exposure = 0.2
            # World neutro luminoso para playblast clay en exteriores/interiores
            if scene.world and scene.world.use_nodes and scene.world.node_tree:
                nt = scene.world.node_tree
                nt.nodes.clear()
                wo = nt.nodes.new("ShaderNodeOutputWorld")
                bg = nt.nodes.new("ShaderNodeBackground")
                bg.inputs["Color"].default_value = (0.72, 0.78, 0.86, 1.0)
                bg.inputs["Strength"].default_value = 0.9 if zone in ("exterior_day", "exterior_golden") else 0.45
                nt.links.new(bg.outputs["Background"], wo.inputs["Surface"])
        else:
            scene.view_settings.view_transform = "AgX"
            try:
                scene.view_settings.look = "AgX - Medium High Contrast"
            except Exception:
                scene.view_settings.look = "None"
            scene.view_settings.exposure = 0.0
            scene.view_settings.gamma = 1.0

    def sync_cam_at_frame(f: int, forced_cam_name: str = ""):
        scene.frame_set(f)
        if forced_cam_name:
            co = bpy.data.objects.get(forced_cam_name)
            if co is not None:
                scene.camera = co
                return
        ms = [m for m in scene.timeline_markers if m.camera is not None and m.frame <= f]
        if ms:
            scene.camera = max(ms, key=lambda m: m.frame).camera

    tvl = set_zone(zone)
    prune_excluded_in_memory(tvl)

    if args.task == "bench":
        eng = str(args.engine).upper()
        strip_textures_and_apply_clay(eng)
        if eng == "WORKBENCH":
            configure_workbench()
        else:
            configure_cycles_gpu(samples=8, max_bounces=2, is_clay=True)
        configure_hud_and_format(is_still=False)
        test_frames = [int(x) for x in args.frames.split(",") if x.strip()]
        is_contig = len(test_frames) >= 2 and test_frames == list(range(test_frames[0], test_frames[0] + len(test_frames)))
        t0 = time.time()
        if eng == "WORKBENCH" and is_contig:
            sync_cam_at_frame(test_frames[0], args.camera)
            scene.frame_start = test_frames[0]
            scene.frame_end = test_frames[-1]
            scene.render.use_file_extension = True
            scene.render.filepath = str(out_dir / f"bench_{eng.lower()}_#####")
            bpy.ops.render.render(animation=True)
        else:
            for f in test_frames:
                sync_cam_at_frame(f, args.camera)
                fp = out_dir / f"bench_{eng.lower()}_{f:04d}.jpg"
                scene.render.filepath = str(fp)
                bpy.ops.render.render(write_still=True)
        dt = time.time() - t0
        avg = dt / max(1, len(test_frames))
        print(f"[BENCH] engine={eng} frames={len(test_frames)} total={dt:.2f}s avg={avg:.3f}s/f", flush=True)
        (out_dir / f"bench_{eng.lower()}.json").write_text(json.dumps({"engine": eng, "frames": len(test_frames), "total_s": round(dt, 3), "avg_s": round(avg, 4)}), encoding="utf-8")
        return 0

    if args.task == "probe_frames":
        eng = str(args.engine).upper()
        strip_textures_and_apply_clay(eng)
        if eng == "WORKBENCH":
            configure_workbench()
        else:
            configure_cycles_gpu(samples=8, max_bounces=2, is_clay=True)
        configure_hud_and_format(is_still=False)
        items = json.loads(args.items_json)
        for it in items:
            f = int(it["frame"])
            sync_cam_at_frame(f, it["camera"])
            fp = out_dir / f"{it['name']}.jpg"
            scene.render.filepath = str(fp)
            bpy.ops.render.render(write_still=True)
            print(f"[PROBE] {it['name']} F{f:04d} -> {fp.stat().st_size//1024}KB", flush=True)
        return 0

    if args.task == "zone_segments":
        eng = str(args.engine).upper()
        strip_textures_and_apply_clay(eng)
        if eng == "WORKBENCH":
            configure_workbench()
        else:
            configure_cycles_gpu(samples=8, max_bounces=2, is_clay=True)
        configure_hud_and_format(is_still=False)
        scene.render.use_file_extension = True
        items = json.loads(args.items_json)
        for it in items:
            f_s, f_e = int(it["start"]), int(it["end"])
            n_f = f_e - f_s + 1
            frames_dir = Path(it["frames_dir"])
            frames_dir.mkdir(parents=True, exist_ok=True)
            co = bpy.data.objects.get(it["camera"])
            if co is not None:
                scene.camera = co
            scene.frame_start = f_s
            scene.frame_end = f_e
            scene.render.filepath = str(frames_dir / "f_#####")
            t0 = time.time()
            bpy.ops.render.render(animation=True)
            dt = time.time() - t0
            print(f"[ZONE_SEG] {it['name']} {n_f}f in {dt:.1f}s ({dt/max(1,n_f):.3f}s/f)", flush=True)
        return 0

    if args.task == "segment":
        eng = str(args.engine).upper()
        strip_textures_and_apply_clay(eng)
        if eng == "WORKBENCH":
            configure_workbench()
        else:
            configure_cycles_gpu(samples=8, max_bounces=2, is_clay=True)
        configure_hud_and_format(is_still=False)
        f_s, f_e = int(args.frame_start), int(args.frame_end)
        cam_name = args.camera
        frames_dir = out_dir / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        count = 0
        for f in range(f_s, f_e + 1):
            fp = frames_dir / f"f_{f:05d}.jpg"
            if fp.is_file() and fp.stat().st_size > 2_000:
                continue
            sync_cam_at_frame(f, cam_name)
            scene.render.filepath = str(fp)
            bpy.ops.render.render(write_still=True)
            count += 1
            if count == 1 or count % 60 == 0 or f == f_e:
                el = time.time() - t0
                print(f"[SEG] {args.seg_name} F{f:04d}/{f_e} (+{count} new) {el:.1f}s ({el/max(1,count):.3f}s/f)", flush=True)
        return 0

    if args.task == "stills10":
        # 1024 evita OOM en Colab 12 GB RAM (pb_02b tiene 1484 imagenes) y supera 1280x720 util
        tex_lim = "1024"
        configure_cycles_gpu(samples=int(args.spp), max_bounces=10, tex_lim=tex_lim, is_clay=False)
        configure_hud_and_format(is_still=True)
        items = json.loads(args.items_json)
        for it in items:
            f = int(it["frame"])
            sync_cam_at_frame(f, it["camera"])
            fp = out_dir / f"{it['still_name']}.png"
            # Exposicion ligeramente compensada por zona
            scene.view_settings.exposure = 0.12 if zone in ("planta_alta", "app_m5", "twr_transition") else (-0.08 if zone == "pb_02b" else 0.05)
            scene.render.filepath = str(fp)
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            print(f"[STILL10] {it['still_name']} F{f:04d} ({zone}) -> {time.time()-t0:.1f}s | {fp.stat().st_size//1024}KB", flush=True)
        return 0

    raise ValueError(f"Task desconocido: {args.task}")


def _ensure_nvidia_egl_icd() -> str | None:
    import glob
    icd_path = Path("/tmp/10_nvidia_egl.json")
    candidates = ["/usr/lib64-nvidia/libEGL_nvidia.so.0"]
    for pat in ("/usr/lib64-nvidia/libEGL_nvidia.so*", "/usr/lib/**/libEGL_nvidia.so*"):
        candidates.extend(sorted(glob.glob(pat, recursive=True)))
    so_path = next((c for c in candidates if os.path.isfile(c)), None)
    if not so_path:
        return None
    icd_path.write_text(
        json.dumps({"file_format_version": "1.0.0", "ICD": {"library_path": so_path}}) + "\n",
        encoding="utf-8",
    )
    return str(icd_path)


def _run_blender_cmd(blend_p: Path, extra_args: list[str], use_xvfb: bool = False, use_nv_egl: bool = False, timeout_s: int | None = None) -> int:
    env = os.environ.copy()
    if use_nv_egl:
        icd = _ensure_nvidia_egl_icd()
        if not icd:
            print("[PB_T4] WARN: libEGL_nvidia.so not found", flush=True)
            return 2
        env.pop("DISPLAY", None)
        env["__EGL_VENDOR_LIBRARY_FILENAMES"] = icd
        use_xvfb = False
    cmd = ([
        "xvfb-run", "-a", "-s", "-screen 0 1280x720x24",
    ] if use_xvfb else []) + [
        str(B45_BIN), "-b", "--factory-startup", str(blend_p),
        "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()),
        "--", "--in-blender",
        *extra_args,
    ]
    if timeout_s is not None:
        try:
            res = subprocess.run(cmd, env=env, timeout=timeout_s)
            return int(res.returncode)
        except subprocess.TimeoutExpired:
            print(f"[PB_T4] TIMEOUT after {timeout_s}s: {extra_args}", flush=True)
            return 124
    return subprocess.call(cmd, env=env)


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Playblast 30fps untextured + 10 new stills runner on Colab T4.")
    ap.add_argument("--mode", choices=["probe", "playblast", "stills10"], default="probe")
    ap.add_argument("--src-blend", default=str(SRC_BLEND_DEFAULT))
    ap.add_argument("--anim-blend", default=str(ANIM_BLEND_DEFAULT))
    ap.add_argument("--setup-script", default=str(SETUP_SCRIPT_DEFAULT))
    ap.add_argument("--meta-json", default=str(META_JSON_DEFAULT))
    ap.add_argument("--qa-json", default=str(QA_JSON_DEFAULT))
    ap.add_argument("--out-dir", default=str(OUT_ROOT_DEFAULT))
    ap.add_argument("--engine", default="AUTO", choices=["AUTO", "WORKBENCH", "CYCLES_CLAY"])
    ap.add_argument("--use-xvfb", action="store_true")
    ap.add_argument("--spp", type=int, default=48)
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--only-shots", default="")
    # Worker flags
    ap.add_argument("--in-blender", action="store_true")
    ap.add_argument("--task", default="")
    ap.add_argument("--zone", default="")
    ap.add_argument("--camera", default="")
    ap.add_argument("--seg-name", default="")
    ap.add_argument("--frames", default="")
    ap.add_argument("--frame-start", type=int, default=1)
    ap.add_argument("--frame-end", type=int, default=1)
    ap.add_argument("--items-json", default="[]")
    return ap.parse_args(argv)


def _select_playblast_engine(anim_blend: Path, out_dir: Path, forced: str) -> tuple[str, bool, bool]:
    if forced == "WORKBENCH":
        if _ensure_nvidia_egl_icd():
            return "WORKBENCH", False, True
        return "WORKBENCH", True, False
    if forced == "CYCLES_CLAY":
        return "CYCLES_CLAY", False, False
    bench_dir = out_dir / "bench"
    bench_dir.mkdir(parents=True, exist_ok=True)
    # 1) Priorizar Workbench con NVIDIA EGL nativo (Tesla T4) en 10 frames consecutivos (animation=True)
    # 2) Fallback a Cycles CUDA Clay si EGL falla
    for label, eng, xvfb, nv_egl in (("WB_NVIDIA_EGL", "WORKBENCH", False, True), ("CYCLES_CLAY", "CYCLES_CLAY", False, False)):
        rc = _run_blender_cmd(
            anim_blend,
            ["--task", "bench", "--zone", "exterior_day", "--engine", eng, "--frames", "120,121,122,123,124,125,126,127,128,129", "--out-dir", str(bench_dir)],
            use_xvfb=xvfb,
            use_nv_egl=nv_egl,
            timeout_s=150,
        )
        jp = bench_dir / f"bench_{eng.lower()}.json"
        if rc == 0 and jp.is_file():
            data = json.loads(jp.read_text(encoding="utf-8"))
            avg = float(data["avg_s"])
            print(f"[PB_T4] Benchmark {label}: avg={avg:.3f}s/f", flush=True)
            if eng == "WORKBENCH" and avg <= 1.2:
                return eng, xvfb, nv_egl
            if eng == "CYCLES_CLAY":
                return eng, False, False
    return "CYCLES_CLAY", False, False


def main() -> int:
    args = parse_args()
    if args.in_blender:
        return _run_in_blender(args)

    ensure_deps()
    ensure_golden_hdri()
    src_b, anim_b = Path(args.src_blend), Path(args.anim_blend)
    meta_p, qa_p = Path(args.meta_json), Path(args.qa_json)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ensure_animated_blend(src_b, anim_b, Path(args.setup_script), qa_p, meta_p)
    meta = json.loads(meta_p.read_text(encoding="utf-8"))
    shots = meta["shots"]

    if args.mode == "probe":
        eng, xvfb, nv_egl = _select_playblast_engine(anim_b, out_dir, args.engine)
        (out_dir / "selected_engine.json").write_text(
            json.dumps({"engine": eng, "use_xvfb": xvfb, "use_nv_egl": nv_egl}),
            encoding="utf-8",
        )
        pdir = out_dir / "probe_frames"
        pdir.mkdir(parents=True, exist_ok=True)
        by_zone: dict[str, list[dict[str, Any]]] = {}
        for sh in shots:
            by_zone.setdefault(sh["zone"], []).append({
                "name": sh["name"], "camera": sh["camera"], "frame": sh["probe_frame"],
            })
        for z, items in by_zone.items():
            rc = _run_blender_cmd(
                anim_b,
                ["--task", "probe_frames", "--zone", z, "--engine", eng, "--items-json", json.dumps(items), "--out-dir", str(pdir)],
                use_xvfb=xvfb,
                use_nv_egl=nv_egl,
                timeout_s=240,
            )
            if rc != 0:
                raise RuntimeError(f"Probe fallo en zona {z} rc={rc}")
        tiles = [(f"F{sh['probe_frame']:04d} {sh['name']}", pdir / f"{sh['name']}.jpg") for sh in shots]
        _make_contact_sheet(tiles, out_dir / "playblast_probe_sheet.png", f"IUAC 30fps Playblast Probe ({eng} nv_egl={nv_egl}, 37 planos)", cols=5)
        return 0

    if args.mode == "playblast":
        sel_p = out_dir / "selected_engine.json"
        if args.engine != "AUTO":
            eng, xvfb, nv_egl = _select_playblast_engine(anim_b, out_dir, args.engine)
        elif sel_p.is_file():
            sel = json.loads(sel_p.read_text(encoding="utf-8"))
            eng, xvfb, nv_egl = sel["engine"], bool(sel.get("use_xvfb", False)), bool(sel.get("use_nv_egl", False))
        else:
            eng, xvfb, nv_egl = _select_playblast_engine(anim_b, out_dir, "AUTO")
        print(f"[PB_T4] PLAYBLAST ENGINE={eng} xvfb={xvfb} nv_egl={nv_egl}", flush=True)

        segs_dir = out_dir / "segments"
        segs_dir.mkdir(parents=True, exist_ok=True)
        only = {s.strip() for s in args.only_shots.split(",") if s.strip()} if args.only_shots else None
        seg_mp4s: list[Path] = []
        by_zone: dict[str, list[dict[str, Any]]] = {}
        for idx, sh in enumerate(shots, start=1):
            if only and sh["name"] not in only:
                continue
            seg_mp4 = segs_dir / f"{idx:02d}_{sh['name']}.mp4"
            seg_mp4s.append(seg_mp4)
            if args.skip_existing and seg_mp4.is_file() and seg_mp4.stat().st_size > 20_000:
                print(f"[PB_T4] SKIP segment {seg_mp4.name}", flush=True)
                continue
            work_dir = segs_dir / f"tmp_{idx:02d}_{sh['name']}"
            by_zone.setdefault(sh["zone"], []).append({
                "idx": idx,
                "name": sh["name"],
                "camera": sh["camera"],
                "start": int(sh["start"]),
                "end": int(sh["end"]),
                "frames_dir": str(work_dir / "frames"),
                "work_dir": str(work_dir),
                "seg_mp4": str(seg_mp4),
            })

        for z in sorted(by_zone.keys()):
            items = by_zone[z]
            total_f = sum(it["end"] - it["start"] + 1 for it in items)
            print(f"[PB_T4] === ZONE {z}: {len(items)} planos, {total_f} frames ===", flush=True)
            t_z = time.time()
            rc = _run_blender_cmd(
                anim_b,
                [
                    "--task", "zone_segments", "--zone", z, "--engine", eng,
                    "--items-json", json.dumps(items),
                    "--out-dir", str(segs_dir),
                ],
                use_xvfb=xvfb,
                use_nv_egl=nv_egl,
            )
            if rc != 0:
                raise RuntimeError(f"Zona {z} fallo rc={rc}")
            for it in items:
                f_s, f_e = int(it["start"]), int(it["end"])
                n_f = f_e - f_s + 1
                work_dir = Path(it["work_dir"])
                seg_mp4 = Path(it["seg_mp4"])
                cmd_ff = [
                    "ffmpeg", "-y", "-framerate", str(FPS),
                    "-start_number", str(f_s),
                    "-i", str(work_dir / "frames" / "f_%05d.jpg"),
                    "-frames:v", str(n_f),
                    "-r", str(FPS),
                    "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart",
                    str(seg_mp4),
                ]
                subprocess.run(cmd_ff, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                shutil.rmtree(work_dir, ignore_errors=True)
                print(f"[PB_T4] SEGMENT MP4 OK -> {seg_mp4.name} ({seg_mp4.stat().st_size / 1048576:.2f} MB)", flush=True)
            print(f"[PB_T4] === ZONE {z} DONE in {time.time() - t_z:.1f}s ===", flush=True)

        # Concatenar los 37 segmentos en un solo MP4 30 FPS
        concat_txt = out_dir / "concat_segments.txt"
        concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_mp4s) + "\n", encoding="utf-8")
        final_mp4 = out_dir / "01_PLAYBLAST_Storyboard_IUAC_30fps.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", "-movflags", "+faststart", str(final_mp4)],
            check=True,
        )
        print(f"[PB_T4] FINAL MP4 -> {final_mp4} ({final_mp4.stat().st_size / 1048576:.2f} MB)", flush=True)

        # Extraer 20 fotogramas distribuidos para contact sheet de verificacion
        ext_dir = out_dir / "final_sheet_frames"
        ext_dir.mkdir(parents=True, exist_ok=True)
        probe = json.loads(subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate,nb_frames,duration", "-of", "json", str(final_mp4)],
            text=True,
        ))
        print("[PB_T4] FFPROBE:", json.dumps(probe, indent=2), flush=True)
        dur = float(probe["streams"][0].get("duration", 254.0))
        items = []
        for k in range(20):
            ts = min(dur - 0.1, max(0.0, (k / 19.0) * (dur - 0.2)))
            fp = ext_dir / f"s_{k:02d}.jpg"
            subprocess.run(["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(final_mp4), "-frames:v", "1", "-q:v", "3", str(fp)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            items.append((f"{ts:.1f}s (F{int(round(ts*FPS))+1})", fp))
        _make_contact_sheet(items, out_dir / "playblast_final_sheet.png", f"IUAC Storyboard Playblast 30 FPS — {dur:.1f}s ({eng})", cols=5)
        return 0

    if args.mode == "stills10":
        sdir = out_dir / "stills10"
        sdir.mkdir(parents=True, exist_ok=True)
        by_zone: dict[str, list[dict[str, Any]]] = {}
        all_stills = []
        for sh in shots:
            sn = sh.get("still_name", "")
            if not sn:
                continue
            item = {"still_name": sn, "camera": sh["camera"], "frame": sh["probe_frame"]}
            by_zone.setdefault(sh["zone"], []).append(item)
            all_stills.append((sn, sdir / f"{sn}.png"))
        for z, items in by_zone.items():
            rc = _run_blender_cmd(
                anim_b,
                ["--task", "stills10", "--zone", z, "--spp", str(args.spp), "--items-json", json.dumps(items), "--out-dir", str(sdir)],
                use_xvfb=False,
            )
            if rc != 0:
                raise RuntimeError(f"stills10 fallo en zona {z} rc={rc}")
        _make_contact_sheet(all_stills, sdir / "contact_sheet_stills10.png", "10 Nuevas Tomas L4 Cycles T4 (8 Dron Taller->APP + 2 TWR)", cols=5)
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
