#!/usr/bin/env python3
"""
scripts/realismo/recrear_v6_7_hiperrealista_t4.py

Recreación nativa hiperrealista en Blender 4.5.9 LTS + AgX + Cycles GPU (CUDA)
+ OPENIMAGEDENOISE GPU de la toma `v6_7` (Torre de Control TWR Real -> Salida
al Balconcillo al atardecer dorado), 100% EN MEMORIA (ESTRICTAMENTE SOLO LECTURA
sobre `10_MAESTRO_REALISMO_L4.blend`).

Diseñado para ejecutarse tanto directamente en Google Colab (orquestador ->
subproceso Blender 4.5.9 LTS) como dentro de Blender (`--in-blender`).

NUNCA sobrescribe ningún `.blend` maestro.
PROHIBIDO usar el denoiser por hardware de NVIDIA en Colab T4: usa siempre
`OPENIMAGEDENOISE` (`RGB_ALBEDO_NORMAL`, `ACCURATE`, GPU).

Uso típico en Colab vía `colab exec`:
  python recrear_v6_7_hiperrealista_t4.py --mode probe
  python recrear_v6_7_hiperrealista_t4.py --mode hero --sun-rot 255 --sun-elev 10.5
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
from pathlib import Path
from typing import Any

B45_DIR = Path("/content/blender45")
B45_BIN = B45_DIR / "blender"
B45_URL = "https://download.blender.org/release/Blender4.5/blender-4.5.9-linux-x64.tar.xz"
DRIVE_ROOT = Path("/content/drive/MyDrive/Planos IUAC")
DRIVE_BLEND_DEFAULT = DRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L4.blend"
LOCAL_BLEND_DEFAULT = Path("/content/10_MAESTRO_REALISMO_L4.blend")
OUT_DIR_DEFAULT = Path("/content/v6_7_l5_out")


# ---------------------------------------------------------------------------
# Helpers de entorno Colab / GPU / Blender 4.5.9 LTS
# ---------------------------------------------------------------------------
def check_gpu() -> dict[str, Any]:
    res = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader"],
        capture_output=True,
        text=True,
    )
    info = res.stdout.strip()
    print(f"[V67_L5] GPU: {info} {res.stderr.strip()}", flush=True)
    if res.returncode != 0 or not info:
        raise RuntimeError("No se detectó GPU NVIDIA — abortando (sin fallback CPU).")
    free = subprocess.run(["free", "-h"], capture_output=True, text=True)
    print(free.stdout.strip(), flush=True)
    return {"nvidia_smi": info}


def ensure_blender45() -> Path:
    if not B45_BIN.is_file():
        t0 = time.time()
        print("[V67_L5] Descargando Blender 4.5.9 LTS...", flush=True)
        tar_p = Path("/content/blender-4.5.9.tar.xz")
        subprocess.run(["wget", "-q", "-O", str(tar_p), B45_URL], check=True)
        B45_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-xf", str(tar_p), "-C", str(B45_DIR), "--strip-components=1"], check=True)
        tar_p.unlink(missing_ok=True)
        print(f"[V67_L5] Blender 4.5.9 LTS listo en {time.time() - t0:.1f}s", flush=True)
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
    print("[V67_L5] " + ver.stdout.splitlines()[0], flush=True)
    return B45_BIN


def sync_blend(blend_path: Path) -> Path:
    if blend_path.is_file() and blend_path.stat().st_size > 100_000_000:
        print(f"[V67_L5] Blend local presente: {blend_path} ({blend_path.stat().st_size / 1048576:.1f} MB)", flush=True)
        return blend_path
    if blend_path == LOCAL_BLEND_DEFAULT and DRIVE_BLEND_DEFAULT.is_file():
        t0 = time.time()
        print(f"[V67_L5] Copiando {DRIVE_BLEND_DEFAULT.name} a SSD local...", flush=True)
        shutil.copy2(DRIVE_BLEND_DEFAULT, LOCAL_BLEND_DEFAULT)
        print(
            f"[V67_L5] Copia lista en {time.time() - t0:.1f}s ({LOCAL_BLEND_DEFAULT.stat().st_size / 1048576:.1f} MB)",
            flush=True,
        )
        return LOCAL_BLEND_DEFAULT
    raise FileNotFoundError(f"No se encontró {blend_path} ni en Drive ({DRIVE_BLEND_DEFAULT}).")


def _host_ram_gib() -> float:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) / (1024.0 * 1024.0)
    except Exception:
        pass
    return 64.0


def _get_vram_used_mb() -> int:
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
        )
        return int(r.stdout.strip().splitlines()[0]) if r.returncode == 0 and r.stdout.strip() else -1
    except Exception:
        return -1


# ---------------------------------------------------------------------------
# Helpers multi-versión Blender (3.6.23 / 4.5.9) para nodos de shading/comp
# ---------------------------------------------------------------------------
def _get_bsdf(mat: Any) -> Any:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return None
    out = next(
        (n for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and getattr(n, "is_active_output", True)),
        None,
    )
    if out is None:
        out = next((n for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if out is not None and out.inputs["Surface"].is_linked:
        src = out.inputs["Surface"].links[0].from_node
        if src.type == "BSDF_PRINCIPLED":
            return src
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def _get_socket(node: Any, names: tuple[str, ...]) -> Any:
    for nm in names:
        s = node.inputs.get(nm)
        if s is not None:
            return s
    return None


def _set_bsdf(bsdf: Any, names: tuple[str, ...], val: Any, unlink: bool = False) -> bool:
    sock = _get_socket(bsdf, names)
    if sock is None:
        return False
    if unlink and sock.is_linked:
        nt = bsdf.id_data
        for lk in list(sock.links):
            nt.links.remove(lk)
    if sock.is_linked:
        return False
    try:
        sock.default_value = val
        return True
    except Exception:
        return False


def _set_comp_param(node: Any, prop_name: str, input_names: tuple[str, ...], val: Any) -> bool:
    for in_name in input_names:
        sock = node.inputs.get(in_name)
        if sock is not None:
            try:
                sock.default_value = val
                return True
            except Exception:
                pass
    if hasattr(node, prop_name):
        try:
            setattr(node, prop_name, val)
            return True
        except Exception:
            pass
    return False


def _mix_rgba(
    nt: Any,
    blend_type: str = "MIX",
    loc: tuple[float, float] = (0.0, 0.0),
    name: str = "L5_Mix",
    clamp: bool = True,
):
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = blend_type
        n.clamp_factor = True
        if hasattr(n, "clamp_result"):
            n.clamp_result = clamp
        n.name = name
        n.location = loc
        return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
    except Exception:
        n = nt.nodes.new("ShaderNodeMixRGB")
        n.blend_type = blend_type
        n.use_clamp = clamp
        n.name = name
        n.location = loc
        return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]


def _comp_mix_rgba(
    nt: Any,
    blend_type: str = "MIX",
    loc: tuple[float, float] = (0.0, 0.0),
    name: str = "L5_CompMix",
):
    try:
        n = nt.nodes.new("CompositorNodeMixRGB")
        n.blend_type = blend_type
        n.use_clamp = True
        n.name = name
        n.location = loc
        return n, n.inputs[0], n.inputs[1], n.inputs[2], n.outputs[0]
    except Exception:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = blend_type
        n.clamp_factor = True
        n.name = name
        n.location = loc
        return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]


def _splice_hsv(nt: Any, bsdf: Any, name: str, hue: float = 0.5, sat: float = 1.0, val: float = 1.0) -> None:
    if nt.nodes.get(name) is not None:
        h = nt.nodes[name]
        h.inputs["Hue"].default_value = hue
        h.inputs["Saturation"].default_value = sat
        h.inputs["Value"].default_value = val
        return
    bc_in = bsdf.inputs["Base Color"]
    src = bc_in.links[0].from_socket if bc_in.is_linked else None
    orig = tuple(bc_in.default_value)
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.name = name
    hsv.location = (bsdf.location.x - 220, bsdf.location.y + 240)
    hsv.inputs["Hue"].default_value = hue
    hsv.inputs["Saturation"].default_value = sat
    hsv.inputs["Value"].default_value = val
    if src is not None:
        nt.links.new(src, hsv.inputs["Color"])
    else:
        hsv.inputs["Color"].default_value = orig
    nt.links.new(hsv.outputs["Color"], bc_in)


def _splice_ao(nt: Any, bsdf: Any, name: str, dist: float = 0.40, fac: float = 0.26, samples: int = 8) -> None:
    if nt.nodes.get(f"{name}_Mul") is not None:
        return
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.name = name
    ao.samples = samples
    ao.inputs["Distance"].default_value = dist
    ao.location = (bsdf.location.x - 440, bsdf.location.y + 100)
    bc_in = bsdf.inputs["Base Color"]
    src = bc_in.links[0].from_socket if bc_in.is_linked else None
    orig = tuple(bc_in.default_value)
    _, mf, c1, c2, out = _mix_rgba(nt, "MULTIPLY", (bsdf.location.x - 160, bsdf.location.y + 160), f"{name}_Mul")
    mf.default_value = fac
    if src is not None:
        nt.links.new(src, c1)
    else:
        c1.default_value = orig
    nt.links.new(ao.outputs["Color"], c2)
    nt.links.new(out, bc_in)


def _chain_bump(
    nt: Any,
    bsdf: Any,
    height_sock: Any,
    name: str,
    strength: float,
    distance: float,
    loc: tuple[float, float],
) -> Any:
    if nt.nodes.get(name) is not None:
        b = nt.nodes[name]
        b.inputs["Strength"].default_value = strength
        b.inputs["Distance"].default_value = distance
        return b
    nm_in = bsdf.inputs["Normal"]
    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.name = name
    bmp.location = loc
    bmp.inputs["Strength"].default_value = strength
    bmp.inputs["Distance"].default_value = distance
    nt.links.new(height_sock, bmp.inputs["Height"])
    if nm_in.is_linked:
        prev_sock = nm_in.links[0].from_socket
        for lk in list(nm_in.links):
            nt.links.remove(lk)
        nt.links.new(prev_sock, bmp.inputs["Normal"])
    nt.links.new(bmp.outputs["Normal"], nm_in)
    return bmp


def _chain_bevel(nt: Any, bsdf: Any, name: str, radius: float = 0.005, samples: int = 4) -> None:
    if nt.nodes.get(name) is not None:
        return
    nm_in = bsdf.inputs["Normal"]
    bv = nt.nodes.new("ShaderNodeBevel")
    bv.name = name
    bv.samples = samples
    bv.inputs["Radius"].default_value = radius
    bv.location = (bsdf.location.x - 240, bsdf.location.y - 260)
    if nm_in.is_linked:
        prev_sock = nm_in.links[0].from_socket
        for lk in list(nm_in.links):
            nt.links.remove(lk)
        nt.links.new(prev_sock, bv.inputs["Normal"])
    nt.links.new(bv.outputs["Normal"], nm_in)


# ---------------------------------------------------------------------------
# Ejecución principal dentro de Blender 4.5.9 LTS (--in-blender)
# ---------------------------------------------------------------------------
def _run_in_blender(args: argparse.Namespace) -> int:
    import bmesh
    import bpy
    from mathutils import Euler, Matrix, Vector

    t_start = time.time()
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    report_path = Path(args.report).resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)

    res_x, res_y = [int(v) for v in args.res.lower().split("x")]
    spp = int(args.spp)
    scene = bpy.context.scene

    def mem_mb() -> tuple[float, float]:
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

    def trim_ram() -> None:
        gc.collect()
        try:
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except Exception:
            pass

    # --- 1. Activar View Layer VL_Interior_TWR y modo REAL (igual que v6_7) ---
    sectores_mod = None
    sectores_json = None
    for root_cand in (DRIVE_ROOT, Path("/content/iuac_repo"), Path("/content")):
        sec_cand = root_cand / "scripts" / "iuac_core" / "sectores.py"
        if sec_cand.is_file():
            try:
                sp = importlib.util.spec_from_file_location("iuac_core_sectores_l5", str(sec_cand))
                if sp and sp.loader:
                    _sec = importlib.util.module_from_spec(sp)
                    sys.modules["iuac_core_sectores_l5"] = _sec
                    sp.loader.exec_module(_sec)
                    sectores_mod = _sec
                    jc = root_cand / "04_Trabajo en equipo" / "sectores_escena.json"
                    sectores_json = jc if jc.is_file() else None
                    print(f"[V67_L5_BL] sectores.py cargado desde {sec_cand}", flush=True)
                    break
            except Exception as exc:
                print(f"[V67_L5_BL] WARN sectores.py: {exc}", flush=True)

    target_vl = scene.view_layers.get("VL_Interior_TWR") or scene.view_layers[0]
    for vl in scene.view_layers:
        vl.use = (vl.name == target_vl.name)
    try:
        bpy.context.window.view_layer = target_vl
    except Exception:
        pass

    if sectores_mod is not None and any(vl.name.startswith("VL_") for vl in scene.view_layers):
        try:
            sectores_mod.aplicar_perfil_sector(
                scene,
                target_vl.name,
                view_layer=target_vl,
                sync_compositor=True,
                json_path=sectores_json,
            )
        except Exception as exc:
            print(f"[V67_L5_BL] WARN aplicar_perfil_sector: {exc}", flush=True)
    else:
        def _fallback_walk(lc, parent_ex=False):
            nm = lc.collection.name
            if nm == "Scene Collection":
                for ch in lc.children:
                    _fallback_walk(ch, False)
                return
            nl = nm.lower()
            ex = parent_ex or any(
                k in nl
                for k in (
                    "pb_ala_este_02b", "m6_", "m1_pa_", "m5_", "m3_comedor",
                    "realismo_volumetria_hero", "sec_09_plantillas",
                )
            )
            lc.exclude = ex
            lc.collection.hide_render = ex
            for ch in lc.children:
                _fallback_walk(ch, lc.exclude)
        _fallback_walk(target_vl.layer_collection, False)

    # Forzar M2_Sim_Estado_REAL visible y M2_Sim_Estado_SIMULADOR excluido
    for cn in ("M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL"):
        c = bpy.data.collections.get(cn)
        if c is not None:
            c.hide_viewport = False
            c.hide_render = False
            for o in list(c.all_objects):
                o.hide_viewport = False
                o.hide_render = False
    sim_c = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
    if sim_c is not None:
        sim_c.hide_viewport = True
        sim_c.hide_render = True
        for o in list(sim_c.all_objects):
            o.hide_viewport = True
            o.hide_render = True

    def _sync_twr_lc(lc):
        cn = lc.collection.name
        if cn == "M2_Sim_Estado_REAL" or cn == "M2_Sim_Hardware_Fijo":
            lc.exclude = False
            lc.collection.hide_render = False
        elif cn == "M2_Sim_Estado_SIMULADOR":
            lc.exclude = True
            lc.collection.hide_render = True
        elif cn in ("Realismo_Volumetria_Hero", "SEC_09_Plantillas_Tecnicas_Ocultas"):
            lc.exclude = True
            lc.collection.hide_render = True
        for ch in lc.children:
            _sync_twr_lc(ch)

    _sync_twr_lc(target_vl.layer_collection)
    target_vl.update()

    # Ocultar explícitamente puerta hoja, blackouts y TODAS las cajas volumétricas hero
    hidden_objs: list[str] = []
    hide_tokens = ("twr_puerta_hoja", "m2_puerta_oeste_hoja", "m2_sim_blackout_", "iuac_ld2_vol_")
    for o in bpy.data.objects:
        if any(tok in o.name.lower() for tok in hide_tokens):
            o.hide_render = True
            o.hide_viewport = True
            hidden_objs.append(o.name)

    # Desactivar CloudGobo para atardecer limpio y direccional sobre balcón/pista
    cg = bpy.data.objects.get("IUAC_LD2_CloudGobo")
    if cg is not None:
        cg.hide_render = True
        hidden_objs.append(cg.name)

    print(f"[V67_L5_BL] VL={target_vl.name} | ocultados={len(hidden_objs)}", flush=True)

    # Pruning en memoria (igual que render_storyboard_l4_t4.py para RAM holgada en T4)
    def _collect_active_objs(vl):
        act = set()
        def _w(lc, pex=False):
            eff = pex or bool(lc.exclude)
            if not eff and not lc.collection.hide_render:
                for o in lc.collection.objects:
                    act.add(o)
            for ch in lc.children:
                _w(ch, eff)
        _w(vl.layer_collection, False)
        return act

    n_objs_before = len(bpy.data.objects)
    n_imgs_before = len(bpy.data.images)
    protected = _collect_active_objs(target_vl)
    for nm in ("INT_FINAL_Edificio_IUAC_Root", "Sol_SVBC_Barcelona"):
        oo = bpy.data.objects.get(nm)
        if oo is not None:
            protected.add(oo)
    for oo in bpy.data.objects:
        if oo.type == "CAMERA":
            protected.add(oo)

    tpl_cols = set()
    seen_cols = set()
    seen_objs = set()
    seen_ngs = set()

    def _scan_ng(nt):
        if nt is None or nt in seen_ngs:
            return
        seen_ngs.add(nt)
        for nd in nt.nodes:
            for attr in ("object", "collection"):
                ref = getattr(nd, attr, None)
                if isinstance(ref, bpy.types.Object):
                    protected.add(ref)
                elif isinstance(ref, bpy.types.Collection):
                    tpl_cols.add(ref)
            for inp in nd.inputs:
                dv = getattr(inp, "default_value", None)
                if isinstance(dv, bpy.types.Object):
                    protected.add(dv)
                elif isinstance(dv, bpy.types.Collection):
                    tpl_cols.add(dv)
            if nd.type == "GROUP" and getattr(nd, "node_tree", None) is not None:
                _scan_ng(nd.node_tree)

    changed = True
    while changed:
        changed = False
        for c in list(tpl_cols):
            if c in seen_cols:
                continue
            seen_cols.add(c)
            changed = True
            for ch in c.children:
                if ch not in tpl_cols:
                    tpl_cols.add(ch)
            for o in c.objects:
                if o not in protected:
                    protected.add(o)
        for o in list(protected):
            if o in seen_objs:
                continue
            seen_objs.add(o)
            changed = True
            if o.parent is not None and o.parent not in protected:
                protected.add(o.parent)
            if o.type == "EMPTY" and getattr(o, "instance_collection", None) is not None:
                ic = o.instance_collection
                if ic not in tpl_cols:
                    tpl_cols.add(ic)
            for mod in o.modifiers:
                if mod.type == "NODES":
                    for k in mod.keys():
                        val = mod[k]
                        if isinstance(val, bpy.types.Object) and val not in protected:
                            protected.add(val)
                        elif isinstance(val, bpy.types.Collection) and val not in tpl_cols:
                            tpl_cols.add(val)
                    _scan_ng(getattr(mod, "node_group", None))

    to_rm = [o for o in bpy.data.objects if o not in protected]
    if to_rm:
        if hasattr(bpy.data, "batch_remove"):
            bpy.data.batch_remove(to_rm)
        else:
            for o in to_rm:
                bpy.data.objects.remove(o, do_unlink=True)
    for _ in range(2):
        try:
            bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            pass
    trim_ram()
    rss_p, hwm_p = mem_mb()
    print(
        f"[V67_L5_BL] PRUNE: objs {n_objs_before}->{len(bpy.data.objects)} | "
        f"imgs {n_imgs_before}->{len(bpy.data.images)} | RAM={rss_p}/{hwm_p}MB",
        flush=True,
    )

    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None, "Falta INT_FINAL_Edificio_IUAC_Root"
    R = root.matrix_world.copy()
    R_inv = R.inverted_safe()

    def bw(x: float, y: float, z: float) -> Vector:
        return R @ Vector((x, y, z))

    # --- 2. Cámara exacta v6_7 ---
    cam_loc = bw(-1.85, 29.20, 14.82)
    cam_tgt = bw(-6.20, 29.05, 14.35)
    cam_name = "_SB_L5_CAM_v6_7"
    cd = bpy.data.cameras.get(cam_name) or bpy.data.cameras.new(cam_name)
    cd.lens = float(args.lens)
    cd.sensor_width = 36.0
    cd.clip_start = 0.08
    cd.clip_end = 60000.0
    cd.dof.use_dof = True
    cd.dof.aperture_blades = 9
    cd.dof.aperture_fstop = float(args.fstop)
    cd.dof.focus_distance = max(1.0, (cam_tgt - cam_loc).length)
    co = bpy.data.objects.get(cam_name) or bpy.data.objects.new(cam_name, cd)
    if cam_name not in scene.objects:
        scene.collection.objects.link(co)
    co.data = cd
    co.location = cam_loc
    co.rotation_euler = (cam_tgt - cam_loc).to_track_quat("-Z", "Y").to_euler()
    scene.camera = co
    fwd_w = (cam_tgt - cam_loc).normalized()
    print(
        f"[V67_L5_BL] CAM loc={[round(v, 2) for v in cam_loc]} fwd={[round(v, 3) for v in fwd_w]} "
        f"lens={cd.lens} f/{cd.dof.aperture_fstop} focus={cd.dof.focus_distance:.2f}m",
        flush=True,
    )

    # --- 3. Cielo Físico Nishita Golden Hour (sin HDRI capado, 0 MB VRAM) ---
    sun_old = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun_old is not None and sun_old.type == "LIGHT":
        sun_old.hide_render = True
        sun_old.hide_viewport = True

    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("World_L5_Nishita")
        scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()

    n_sky = wnt.nodes.new("ShaderNodeTexSky")
    n_sky.name = "L5_Nishita_Sky"
    n_sky.location = (-360, 0)
    n_sky.sky_type = "NISHITA"
    n_sky.sun_disc = True
    n_sky.sun_size = math.radians(float(args.sun_size))
    n_sky.sun_intensity = float(args.sun_intensity)
    n_sky.sun_elevation = math.radians(float(args.sun_elev))
    n_sky.sun_rotation = math.radians(float(args.sun_rot))
    n_sky.altitude = 15.0
    n_sky.air_density = float(args.air)
    n_sky.dust_density = float(args.dust)
    n_sky.ozone_density = float(args.ozone)

    n_bg = wnt.nodes.new("ShaderNodeBackground")
    n_bg.name = "L5_Nishita_BG"
    n_bg.location = (-40, 0)
    n_bg.inputs["Strength"].default_value = float(args.world_str)

    n_wout = wnt.nodes.new("ShaderNodeOutputWorld")
    n_wout.location = (220, 0)
    wnt.links.new(n_sky.outputs["Color"], n_bg.inputs["Color"])
    wnt.links.new(n_bg.outputs["Background"], n_wout.inputs["Surface"])

    # Mist físico: primeros 650 m completamente cristalinos, neblina dorada solo en cerros distantes
    target_vl.use_pass_mist = True
    world.mist_settings.use_mist = True if hasattr(world.mist_settings, "use_mist") else True
    world.mist_settings.start = float(args.mist_start)
    world.mist_settings.depth = float(args.mist_depth)
    world.mist_settings.falloff = "QUADRATIC"

    print(
        f"[V67_L5_BL] NISHITA elev={args.sun_elev}deg rot={args.sun_rot}deg "
        f"air={args.air} dust={args.dust} ozone={args.ozone} str={args.world_str} mist_max={args.mist_max}",
        flush=True,
    )

    # --- 4. Rebalancear luces interiores TWR + Light Portals en ventanas ---
    twr_light_cfg = {
        "M2_Luz_Techo_Norte": (float(args.twr_ceil_energy), (1.0, 0.93, 0.84)),
        "M2_Luz_Techo_Sur": (float(args.twr_ceil_energy) * 0.82, (1.0, 0.93, 0.84)),
        "M2_Luz_Consola_O": (float(args.twr_desk_energy), (0.95, 0.93, 0.90)),
        "M2_Luz_Consola_E": (float(args.twr_desk_energy), (0.95, 0.93, 0.90)),
    }
    lights_tuned: list[str] = []
    for lname, (en, col_rgb) in twr_light_cfg.items():
        lo = bpy.data.objects.get(lname)
        if lo is not None and lo.type == "LIGHT":
            lo.hide_render = False
            lo.data.energy = en
            lo.data.color = col_rgb
            if hasattr(lo, "visible_glossy"):
                lo.visible_glossy = False
            if hasattr(lo, "visible_transmission"):
                lo.visible_transmission = False
            lights_tuned.append(lname)

    led_mat = bpy.data.materials.get("LED_Techo_Cabina_TWR")
    if led_mat is not None:
        bs_led = _get_bsdf(led_mat)
        if bs_led is not None:
            _set_bsdf(bs_led, ("Emission Strength",), 0.25, unlink=True)
            _set_bsdf(bs_led, ("Emission Color", "Emission"), (1.0, 0.95, 0.88, 1.0), unlink=True)

    # Light Portals justo fuera de las ventanas Oeste, Sur y puerta Oeste (coordenadas locales TWR)
    portal_col = bpy.data.collections.new("L5_TWR_Portals")
    scene.collection.children.link(portal_col)
    portal_specs = [
        # (nombre, pos_local, tgt_local, sx, sy)
        ("L5_Portal_TWR_Oeste", (-5.40, 30.35, 14.95), (-3.00, 30.35, 14.80), 3.4, 1.65),
        ("L5_Portal_TWR_Sur", (-3.05, 28.05, 14.95), (-3.05, 30.50, 14.80), 3.8, 1.65),
        ("L5_Portal_TWR_Puerta", (-5.35, 28.80, 14.30), (-3.20, 29.00, 14.30), 1.15, 2.05),
    ]
    for pname, ploc, ptgt, sx, sy in portal_specs:
        ld = bpy.data.lights.new(pname, type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        if hasattr(ld, "is_portal"):
            ld.is_portal = True
        lo = bpy.data.objects.new(pname, ld)
        wloc = R @ Vector(ploc)
        wtgt = R @ Vector(ptgt)
        lo.location = wloc
        lo.rotation_euler = (wtgt - wloc).to_track_quat("-Z", "Y").to_euler()
        portal_col.objects.link(lo)

    # --- 5. Mejoras quirúrgicas de geometría y materiales PBR para v6_7 ---
    diag_geom: dict[str, Any] = {}

    # 5a. Parantes inclinados rojos: eliminar sombreado suave / arrugas diagonales
    # (solo flat shading + ShaderNodeBevel, sin modificador geométrico para no inflar BVH en T4)
    carp_obj = bpy.data.objects.get("TWR_Carpinteria_Roja")
    if carp_obj is not None and carp_obj.type == "MESH" and carp_obj.data is not None:
        me = carp_obj.data
        for poly in me.polygons:
            poly.use_smooth = False
        me.update()
        diag_geom["twr_carpinteria_polys"] = len(me.polygons)

    rojo_mat = bpy.data.materials.get("Rojo_Oxido_Metal_2026")
    bs_rojo = _get_bsdf(rojo_mat)
    if bs_rojo is not None:
        nt = rojo_mat.node_tree
        _splice_hsv(nt, bs_rojo, "L5_RojoOxido_HSV", hue=0.50, sat=0.78, val=0.68)
        _set_bsdf(bs_rojo, ("Metallic",), 0.22, unlink=True)
        _set_bsdf(bs_rojo, ("Specular IOR Level", "Specular"), 0.50)
        _set_bsdf(bs_rojo, ("Coat Weight", "Coat", "Clearcoat"), 0.14)
        _set_bsdf(bs_rojo, ("Coat Roughness", "Clearcoat Roughness"), 0.28)
        # Roughness orgánica 0.30-0.52 + micro-grano metálico + AO + Bevel shader
        rg_in = bs_rojo.inputs.get("Roughness")
        if rg_in is not None:
            for lk in list(rg_in.links):
                nt.links.remove(lk)
            geo = nt.nodes.new("ShaderNodeNewGeometry")
            geo.location = (bs_rojo.location.x - 860, bs_rojo.location.y - 160)
            ns = nt.nodes.new("ShaderNodeTexNoise")
            ns.inputs["Scale"].default_value = 90.0
            ns.inputs["Detail"].default_value = 6.0
            ns.inputs["Roughness"].default_value = 0.65
            ns.location = (bs_rojo.location.x - 640, bs_rojo.location.y - 160)
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.clamp = True
            mr.inputs["To Min"].default_value = 0.30
            mr.inputs["To Max"].default_value = 0.52
            mr.location = (bs_rojo.location.x - 420, bs_rojo.location.y - 120)
            nt.links.new(geo.outputs["Position"], ns.inputs["Vector"])
            nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], rg_in)
            _chain_bump(nt, bs_rojo, ns.outputs["Fac"], "L5_RojoOxido_Bump", 0.03, 0.002, (bs_rojo.location.x - 420, bs_rojo.location.y - 300))
        _splice_ao(nt, bs_rojo, "L5_RojoOxido_AO", dist=0.35, fac=0.28, samples=8)
        _chain_bevel(nt, bs_rojo, "L5_RojoOxido_Bevel", radius=0.005, samples=4)

    # 5b. Vidrio panorámico inclinado ultra-nítido (sin niebla ni arrugas)
    vid_mat = bpy.data.materials.get("Vidrio_ATC_Cabina_TWR")
    if vid_mat is not None:
        vid_mat.use_nodes = True
        nt = vid_mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (660, 0)
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.5
        lw.location = (-560, 220)
        pw = nt.nodes.new("ShaderNodeMath")
        pw.operation = "POWER"
        pw.inputs[1].default_value = 3.6
        pw.location = (-360, 220)
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.clamp = True
        mr.inputs["From Min"].default_value = 0.0
        mr.inputs["From Max"].default_value = 1.0
        mr.inputs["To Min"].default_value = 0.045
        mr.inputs["To Max"].default_value = 0.46
        mr.location = (-160, 220)
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        tr.inputs["Color"].default_value = (0.945, 0.970, 0.960, 1.0)
        tr.location = (-160, 20)
        gl = nt.nodes.new("ShaderNodeBsdfGlossy")
        gl.inputs["Color"].default_value = (0.97, 0.99, 1.0, 1.0)
        gl.inputs["Roughness"].default_value = 0.004
        gl.location = (-160, -140)
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        geo.location = (-720, -240)
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = 0.55
        ns.inputs["Detail"].default_value = 2.0
        ns.location = (-520, -240)
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.inputs["Strength"].default_value = 0.0015
        bmp.inputs["Distance"].default_value = 0.006
        bmp.location = (-340, -240)
        nt.links.new(geo.outputs["Position"], ns.inputs["Vector"])
        nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(bmp.outputs["Normal"], gl.inputs["Normal"])
        mx = nt.nodes.new("ShaderNodeMixShader")
        mx.location = (140, 80)
        lp = nt.nodes.new("ShaderNodeLightPath")
        lp.location = (140, 300)
        tr_sh = nt.nodes.new("ShaderNodeBsdfTransparent")
        tr_sh.inputs["Color"].default_value = (0.985, 0.995, 0.985, 1.0)
        tr_sh.location = (140, -120)
        mx_sh = nt.nodes.new("ShaderNodeMixShader")
        mx_sh.location = (400, 40)
        nt.links.new(lw.outputs["Facing"], pw.inputs[0])
        nt.links.new(pw.outputs["Value"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], mx.inputs["Fac"])
        nt.links.new(tr.outputs["BSDF"], mx.inputs[1])
        nt.links.new(gl.outputs["BSDF"], mx.inputs[2])
        nt.links.new(lp.outputs["Is Shadow Ray"], mx_sh.inputs["Fac"])
        nt.links.new(mx.outputs["Shader"], mx_sh.inputs[1])
        nt.links.new(tr_sh.outputs["BSDF"], mx_sh.inputs[2])
        nt.links.new(mx_sh.outputs["Shader"], out.inputs["Surface"])

    # 5c. Letrero EXIT verde esmerilado retroiluminado (acrílico traslúcido)
    exit_mat = bpy.data.materials.get("M2_Letrero_Salida_Emisivo")
    if exit_mat is not None and exit_mat.use_nodes and exit_mat.node_tree is not None:
        nt = exit_mat.node_tree
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        bs = _get_bsdf(exit_mat)
        if bs is not None and out is not None:
            _set_bsdf(bs, ("Roughness",), 0.14, unlink=True)
            _set_bsdf(bs, ("Coat Weight", "Coat", "Clearcoat"), 0.55)
            _set_bsdf(bs, ("Coat Roughness", "Clearcoat Roughness"), 0.05)
            _set_bsdf(bs, ("Emission Strength",), 2.10, unlink=True)
            em_col = _get_socket(bs, ("Emission Color", "Emission"))
            if em_col is not None and not em_col.is_linked:
                em_col.default_value = (0.24, 0.94, 0.48, 1.0)
            trl = nt.nodes.new("ShaderNodeBsdfTranslucent")
            trl.inputs["Color"].default_value = (0.30, 0.92, 0.52, 1.0)
            trl.location = (bs.location.x, bs.location.y - 260)
            mx_e = nt.nodes.new("ShaderNodeMixShader")
            mx_e.inputs["Fac"].default_value = 0.22
            mx_e.location = (out.location.x - 140, out.location.y)
            surf_in = out.inputs["Surface"]
            for lk in list(surf_in.links):
                nt.links.remove(lk)
            nt.links.new(bs.outputs["BSDF"], mx_e.inputs[1])
            nt.links.new(trl.outputs["BSDF"], mx_e.inputs[2])
            nt.links.new(mx_e.outputs["Shader"], surf_in)

    # 5d. Balcón / pasarela exterior de baldosas de arcilla terracota 0.33x0.33 m
    #     (aplica a Membrana_Azotea_Rojo_Terracota_PBR -> balcón + azoteas vecinas)
    roof_mat = bpy.data.materials.get("Membrana_Azotea_Rojo_Terracota_PBR")
    bs_rf = _get_bsdf(roof_mat)
    if bs_rf is not None:
        nt = roof_mat.node_tree
        bx, by = bs_rf.location.x, bs_rf.location.y
        tc_rf = nt.nodes.new("ShaderNodeTexCoord")
        tc_rf.object = root
        tc_rf.location = (bx - 1080, by - 560)
        brk = nt.nodes.new("ShaderNodeTexBrick")
        brk.name = "L5_Terracotta_Tiles"
        brk.offset = 0.0
        brk.inputs["Scale"].default_value = 3.0303  # 1/3.0303 = 0.33 m x 0.33 m
        brk.inputs["Brick Width"].default_value = 1.0
        brk.inputs["Row Height"].default_value = 1.0
        brk.inputs["Mortar Size"].default_value = 0.022
        brk.inputs["Mortar Smooth"].default_value = 0.18
        brk.inputs["Color1"].default_value = (0.44, 0.155, 0.088, 1.0)
        brk.inputs["Color2"].default_value = (0.31, 0.108, 0.064, 1.0)
        brk.inputs["Mortar"].default_value = (0.085, 0.060, 0.048, 1.0)
        brk.location = (bx - 820, by - 560)
        nt.links.new(tc_rf.outputs["Object"], brk.inputs["Vector"])

        # Ruido macro para manchas/intemperie realista entre baldosas
        ns_w = nt.nodes.new("ShaderNodeTexNoise")
        ns_w.inputs["Scale"].default_value = 0.42
        ns_w.inputs["Detail"].default_value = 6.0
        ns_w.inputs["Roughness"].default_value = 0.65
        ns_w.location = (bx - 820, by - 320)
        nt.links.new(tc_rf.outputs["Object"], ns_w.inputs["Vector"])

        # Mezclar albedo de baldosas con intemperie sutil y multiplicar por AO
        _, wf, wc1, wc2, w_out = _mix_rgba(nt, "MULTIPLY", (bx - 520, by + 260), "L5_Terracotta_Weather")
        wf.default_value = 0.45
        mr_w = nt.nodes.new("ShaderNodeMapRange")
        mr_w.clamp = True
        mr_w.inputs["From Min"].default_value = 0.25
        mr_w.inputs["From Max"].default_value = 0.78
        mr_w.inputs["To Min"].default_value = 0.68
        mr_w.inputs["To Max"].default_value = 1.12
        mr_w.location = (bx - 640, by - 300)
        nt.links.new(ns_w.outputs["Fac"], mr_w.inputs["Value"])
        nt.links.new(brk.outputs["Color"], wc1)
        nt.links.new(mr_w.outputs["Result"], wc2)

        bc_in = bs_rf.inputs["Base Color"]
        orig_rf = bc_in.links[0].from_socket if bc_in.is_linked else None
        if orig_rf is not None:
            _, bf, bc1, bc2, b_out = _mix_rgba(nt, "MIX", (bx - 280, by + 260), "L5_Terracotta_Blend")
            bf.default_value = 0.78
            nt.links.new(orig_rf, bc1)
            nt.links.new(w_out, bc2)
            nt.links.new(b_out, bc_in)
        else:
            nt.links.new(w_out, bc_in)

        _splice_ao(nt, bs_rf, "L5_Terracotta_AO", dist=0.60, fac=0.32, samples=8)

        # Roughness diferenciada: baldosa 0.38..0.56 vs junta mate 0.88
        rg_in = bs_rf.inputs.get("Roughness")
        if rg_in is not None:
            for lk in list(rg_in.links):
                nt.links.remove(lk)
            mr_tile = nt.nodes.new("ShaderNodeMapRange")
            mr_tile.clamp = True
            mr_tile.inputs["To Min"].default_value = 0.38
            mr_tile.inputs["To Max"].default_value = 0.56
            mr_tile.location = (bx - 520, by - 140)
            nt.links.new(ns_w.outputs["Fac"], mr_tile.inputs["Value"])
            mx_r = nt.nodes.new("ShaderNodeMix")
            mx_r.data_type = "FLOAT"
            mx_r.clamp_factor = True
            mx_r.inputs[3].default_value = 0.88  # junta mate
            mx_r.location = (bx - 280, by - 140)
            nt.links.new(brk.outputs["Fac"], mx_r.inputs[0])
            nt.links.new(mr_tile.outputs["Result"], mx_r.inputs[2])
            nt.links.new(mx_r.outputs[0], rg_in)

        _chain_bump(nt, bs_rf, brk.outputs["Fac"], "L5_Terracotta_GroutBump", 0.24, 0.006, (bx - 240, by - 440))
        _set_bsdf(bs_rf, ("Coat Weight", "Coat", "Clearcoat"), 0.08)
        _set_bsdf(bs_rf, ("Coat Roughness", "Clearcoat Roughness"), 0.36)

    # 5e. Piso interior porcelanato (Roughness diferenciada tile vs junta!)
    fl_mat = bpy.data.materials.get("M2_Piso_Ceramico_PBR")
    bs_fl = _get_bsdf(fl_mat)
    if bs_fl is not None:
        nt = fl_mat.node_tree
        bx, by = bs_fl.location.x, bs_fl.location.y
        _splice_hsv(nt, bs_fl, "L5_Floor_HSV", hue=0.50, sat=0.90, val=1.10)
        brk_fl = nt.nodes.get("IUAC_LD3_FloorBrick")
        if brk_fl is None:
            tc_fl = nt.nodes.new("ShaderNodeTexCoord")
            tc_fl.object = root
            tc_fl.location = (bx - 900, by - 420)
            brk_fl = nt.nodes.new("ShaderNodeTexBrick")
            brk_fl.name = "L5_Floor_Brick"
            brk_fl.offset = 0.0
            brk_fl.inputs["Scale"].default_value = 2.2222  # 0.45 m x 0.45 m
            brk_fl.inputs["Brick Width"].default_value = 1.0
            brk_fl.inputs["Row Height"].default_value = 1.0
            brk_fl.inputs["Mortar Size"].default_value = 0.010
            brk_fl.inputs["Mortar Smooth"].default_value = 0.2
            brk_fl.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
            brk_fl.inputs["Color2"].default_value = (0.97, 0.96, 0.94, 1.0)
            brk_fl.inputs["Mortar"].default_value = (0.45, 0.43, 0.40, 1.0)
            brk_fl.location = (bx - 640, by - 420)
            nt.links.new(tc_fl.outputs["Object"], brk_fl.inputs["Vector"])
        else:
            brk_fl.inputs["Scale"].default_value = 2.2222
            brk_fl.inputs["Mortar Size"].default_value = 0.010
            brk_fl.inputs["Mortar"].default_value = (0.45, 0.43, 0.40, 1.0)

        # Roughness diferenciada: cerámica 0.14-0.23 vs junta mate 0.85
        rg_in = bs_fl.inputs.get("Roughness")
        if rg_in is not None:
            for lk in list(rg_in.links):
                nt.links.remove(lk)
            geo_f = nt.nodes.new("ShaderNodeNewGeometry")
            geo_f.location = (bx - 880, by - 140)
            ns_f = nt.nodes.new("ShaderNodeTexNoise")
            ns_f.inputs["Scale"].default_value = 2.8
            ns_f.inputs["Detail"].default_value = 4.0
            ns_f.location = (bx - 660, by - 140)
            mr_f = nt.nodes.new("ShaderNodeMapRange")
            mr_f.clamp = True
            mr_f.inputs["To Min"].default_value = 0.14
            mr_f.inputs["To Max"].default_value = 0.23
            mr_f.location = (bx - 460, by - 140)
            nt.links.new(geo_f.outputs["Position"], ns_f.inputs["Vector"])
            nt.links.new(ns_f.outputs["Fac"], mr_f.inputs["Value"])
            mx_rf = nt.nodes.new("ShaderNodeMix")
            mx_rf.data_type = "FLOAT"
            mx_rf.clamp_factor = True
            mx_rf.inputs[3].default_value = 0.85
            mx_rf.location = (bx - 240, by - 140)
            nt.links.new(brk_fl.outputs["Fac"], mx_rf.inputs[0])
            nt.links.new(mr_f.outputs["Result"], mx_rf.inputs[2])
            nt.links.new(mx_rf.outputs[0], rg_in)

        _set_bsdf(bs_fl, ("Coat Weight", "Coat", "Clearcoat"), 0.26)
        _set_bsdf(bs_fl, ("Coat Roughness", "Clearcoat Roughness"), 0.06)
        _splice_ao(nt, bs_fl, "L5_Floor_AO", dist=0.45, fac=0.22, samples=8)

    # 5f. Antepechos blancos, plafón y repisa grafito (cubrir borde azul en ventana izq.)
    for wm in ("M2_Antepecho_Blanco_Satin", "Plafon_Blanco_Mate"):
        mat = bpy.data.materials.get(wm)
        bs = _get_bsdf(mat)
        if bs is None:
            continue
        nt = mat.node_tree
        _splice_hsv(nt, bs, f"L5_{wm}_HSV", sat=0.92, val=0.96)
        _set_bsdf(bs, ("Roughness",), 0.60)
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        geo.location = (bs.location.x - 760, bs.location.y - 320)
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = 260.0
        ns.inputs["Detail"].default_value = 5.0
        ns.location = (bs.location.x - 540, bs.location.y - 320)
        nt.links.new(geo.outputs["Position"], ns.inputs["Vector"])
        _chain_bump(nt, bs, ns.outputs["Fac"], f"L5_{wm}_Roller", 0.028, 0.002, (bs.location.x - 320, bs.location.y - 320))
        _splice_ao(nt, bs, f"L5_{wm}_AO", dist=0.42, fac=0.26, samples=8)
        _chain_bevel(nt, bs, f"L5_{wm}_Bevel", radius=0.005, samples=4)

    # Consola derecha y repisa grafito (elevar negros aplastados para que reciban luz rasante)
    for mn, bc_val, rmin, rmax, met in (
        ("M2_Consola_Cuerpo_GrisAzul", (0.032, 0.052, 0.080, 1.0), 0.34, 0.48, 0.12),
        ("M2_Consola_Encimera_Grafito", (0.042, 0.046, 0.052, 1.0), 0.26, 0.40, 0.06),
        ("M2_Goma_Negra_Mate", (0.028, 0.030, 0.033, 1.0), 0.58, 0.72, 0.0),
    ):
        mat = bpy.data.materials.get(mn)
        bs = _get_bsdf(mat)
        if bs is None:
            continue
        nt = mat.node_tree
        _set_bsdf(bs, ("Base Color",), bc_val, unlink=True)
        _set_bsdf(bs, ("Metallic",), met, unlink=True)
        rg_in = bs.inputs.get("Roughness")
        if rg_in is not None:
            for lk in list(rg_in.links):
                nt.links.remove(lk)
            geo = nt.nodes.new("ShaderNodeNewGeometry")
            geo.location = (bs.location.x - 760, bs.location.y - 160)
            ns = nt.nodes.new("ShaderNodeTexNoise")
            ns.inputs["Scale"].default_value = 6.0
            ns.inputs["Detail"].default_value = 5.0
            ns.location = (bs.location.x - 540, bs.location.y - 160)
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.clamp = True
            mr.inputs["To Min"].default_value = rmin
            mr.inputs["To Max"].default_value = rmax
            mr.location = (bs.location.x - 320, bs.location.y - 160)
            nt.links.new(geo.outputs["Position"], ns.inputs["Vector"])
            nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], rg_in)
        _splice_ao(nt, bs, f"L5_{mn}_AO", dist=0.35, fac=0.25, samples=8)
        _chain_bevel(nt, bs, f"L5_{mn}_Bevel", radius=0.004, samples=4)

    # Inspeccionar borde de TWR_Base_Sur / M2_Repisa_Antepecho_360 y crear tapajuntas grafito si hay franja azul expuesta
    rep_obj = bpy.data.objects.get("M2_Repisa_Antepecho_360")
    base_s = bpy.data.objects.get("TWR_Base_Sur")
    if rep_obj is not None and base_s is not None and rep_obj.type == "MESH" and base_s.type == "MESH":
        r_pts = [R_inv @ (rep_obj.matrix_world @ Vector(c)) for c in rep_obj.bound_box]
        b_pts = [R_inv @ (base_s.matrix_world @ Vector(c)) for c in base_s.bound_box]
        diag_geom["repisa_local_bbox"] = [
            round(min(p.x for p in r_pts), 3), round(max(p.x for p in r_pts), 3),
            round(min(p.y for p in r_pts), 3), round(max(p.y for p in r_pts), 3),
            round(min(p.z for p in r_pts), 3), round(max(p.z for p in r_pts), 3),
        ]
        diag_geom["twr_base_sur_local_bbox"] = [
            round(min(p.x for p in b_pts), 3), round(max(p.x for p in b_pts), 3),
            round(min(p.y for p in b_pts), 3), round(max(p.y for p in b_pts), 3),
            round(min(p.z for p in b_pts), 3), round(max(p.z for p in b_pts), 3),
        ]
        # Franja oscura delgada sobre la cara interior superior del muro base Sur (y ~ 28.15..28.50)
        enc_mat = bpy.data.materials.get("M2_Consola_Encimera_Grafito")
        if enc_mat is not None:
            bx0, bx1, by0, by1, bz0, bz1 = diag_geom["twr_base_sur_local_bbox"]
            rz1 = diag_geom["repisa_local_bbox"][5]
            if rz1 >= bz1 - 0.15:
                cap_y0 = by0 - 0.015
                cap_y1 = by1 + 0.085
                cap_z0 = min(bz1, rz1) - 0.055
                cap_z1 = max(bz1, rz1) + 0.008
                bm = bmesh.new()
                bmesh.ops.create_cube(
                    bm,
                    size=1.0,
                    matrix=Matrix.Translation((0.5 * (bx0 + bx1), 0.5 * (cap_y0 + cap_y1), 0.5 * (cap_z0 + cap_z1)))
                    @ Matrix.Diagonal((bx1 - bx0 + 0.02, cap_y1 - cap_y0, cap_z1 - cap_z0, 1.0)),
                )
                me_c = bpy.data.meshes.new("L5_SillCap_Sur_Mesh")
                me_c.materials.append(enc_mat)
                bm.to_mesh(me_c)
                bm.free()
                cap_o = bpy.data.objects.new("L5_SillCap_Sur", me_c)
                scene.collection.objects.link(cap_o)
                cap_o.parent = root
                cap_o.matrix_parent_inverse = Matrix.Identity(4)
                cap_o.matrix_basis = Matrix.Identity(4)
                bv = cap_o.modifiers.new("Bevel", "BEVEL")
                bv.width = 0.005
                bv.segments = 2
                diag_geom["sill_cap_sur_added"] = True

    # 5g. Cartelera corcho, aluminio cepillado, sillas plegables y papelera
    cork_mat = bpy.data.materials.get("M2_Corcho_Acustico_PBR")
    bs_ck = _get_bsdf(cork_mat)
    if bs_ck is not None:
        nt = cork_mat.node_tree
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        geo.location = (bs_ck.location.x - 760, bs_ck.location.y - 300)
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = 240.0
        ns.inputs["Detail"].default_value = 8.0
        ns.inputs["Roughness"].default_value = 0.72
        ns.location = (bs_ck.location.x - 540, bs_ck.location.y - 300)
        nt.links.new(geo.outputs["Position"], ns.inputs["Vector"])
        _chain_bump(nt, bs_ck, ns.outputs["Fac"], "L5_Cork_Bump", 0.14, 0.003, (bs_ck.location.x - 320, bs_ck.location.y - 300))

    for mn, rval, mval in (
        ("M2_Aluminio_Cepillado", 0.22, 0.92),
        ("M2_Aluminio_Anodizado_Oscuro", 0.30, 0.88),
        ("Aluminio_Anodizado_Negro", 0.30, 0.88),
        ("Aluminio_Asta_Plata", 0.22, 0.92),
    ):
        mat = bpy.data.materials.get(mn)
        bs = _get_bsdf(mat)
        if bs is not None:
            _set_bsdf(bs, ("Metallic",), mval, unlink=True)
            _set_bsdf(bs, ("Roughness",), rval, unlink=True)
            _chain_bevel(mat.node_tree, bs, f"L5_{mn}_Bev", radius=0.003, samples=4)

    for mn in ("M2_Asset_IntA_FoldingChair_M_Folding_Chair", "M2_Asset_Headset_BK_headset_black_mat"):
        mat = bpy.data.materials.get(mn)
        bs = _get_bsdf(mat)
        if bs is not None:
            nt = mat.node_tree
            _set_bsdf(bs, ("Coat Weight", "Coat", "Clearcoat"), 0.12)
            _set_bsdf(bs, ("Coat Roughness", "Clearcoat Roughness"), 0.28)
            geo = nt.nodes.new("ShaderNodeNewGeometry")
            geo.location = (bs.location.x - 760, bs.location.y - 320)
            ns = nt.nodes.new("ShaderNodeTexNoise")
            ns.inputs["Scale"].default_value = 220.0
            ns.inputs["Detail"].default_value = 5.0
            ns.location = (bs.location.x - 540, bs.location.y - 320)
            nt.links.new(geo.outputs["Position"], ns.inputs["Vector"])
            _chain_bump(nt, bs, ns.outputs["Fac"], f"L5_{mn}_Grain", 0.04, 0.002, (bs.location.x - 320, bs.location.y - 320))

    # --- 6. Compositor L5 limpio (ELIMINA el doble Mist azul-gris legado!) ---
    scene.use_nodes = True
    cnt = scene.node_tree
    cnt.nodes.clear()

    rl = cnt.nodes.new("CompositorNodeRLayers")
    rl.layer = target_vl.name
    rl.location = (-860, 0)

    # Niebla dorada sutil SOLO > mist_start (650 m), máscara inversa para jamás tocar cielo
    mr_dist = cnt.nodes.new("CompositorNodeMapRange")
    mr_dist.name = "L5_Mist_Mask"
    mr_dist.use_clamp = True
    mr_dist.inputs["From Min"].default_value = 0.0
    mr_dist.inputs["From Max"].default_value = 1.0
    mr_dist.inputs["To Min"].default_value = 0.0
    mr_dist.inputs["To Max"].default_value = float(args.mist_max)
    mr_dist.location = (-560, -240)
    cnt.links.new(rl.outputs["Mist"], mr_dist.inputs["Value"])

    sky_cut = cnt.nodes.new("CompositorNodeMapRange")
    sky_cut.name = "L5_Mist_SkyCut"
    sky_cut.use_clamp = True
    sky_cut.inputs["From Min"].default_value = 0.90
    sky_cut.inputs["From Max"].default_value = 0.998
    sky_cut.inputs["To Min"].default_value = 1.0
    sky_cut.inputs["To Max"].default_value = 0.0
    sky_cut.location = (-560, -440)
    cnt.links.new(rl.outputs["Mist"], sky_cut.inputs["Value"])

    mul_m = cnt.nodes.new("CompositorNodeMath")
    mul_m.operation = "MULTIPLY"
    mul_m.use_clamp = True
    mul_m.location = (-360, -300)
    cnt.links.new(mr_dist.outputs["Value"], mul_m.inputs[0])
    cnt.links.new(sky_cut.outputs["Value"], mul_m.inputs[1])

    mx_m, mf, mc1, mc2, mout = _comp_mix_rgba(cnt, "MIX", (-160, 0), "L5_GoldenMist_Mix")
    mc2.default_value = (1.0, 0.87, 0.70, 1.0)
    cnt.links.new(mul_m.outputs["Value"], mf)
    cnt.links.new(rl.outputs["Image"], mc1)

    gl = cnt.nodes.new("CompositorNodeGlare")
    gl.name = "L5_FogGlow"
    gl.location = (40, 0)
    if hasattr(gl, "glare_type"):
        gl.glare_type = "FOG_GLOW"
    _set_comp_param(gl, "threshold", ("Threshold",), 1.80)
    _set_comp_param(gl, "mix", ("Mix",), -0.86)
    _set_comp_param(gl, "size", ("Size",), 7)
    cnt.links.new(mout, gl.inputs["Image"])

    cb = cnt.nodes.new("CompositorNodeColorBalance")
    cb.name = "L5_ColorBalance"
    cb.correction_method = "LIFT_GAMMA_GAIN"
    cb.lift = (0.992, 0.996, 1.004)
    cb.gamma = (1.008, 1.002, 0.992)
    cb.gain = (1.032, 1.008, 0.972)
    cb.location = (260, 0)
    cnt.links.new(gl.outputs["Image"], cb.inputs["Image"])

    ld = cnt.nodes.new("CompositorNodeLensdist")
    ld.name = "L5_LensDist"
    ld.location = (480, 0)
    _set_comp_param(ld, "use_fit", ("Fit",), True)
    _set_comp_param(ld, "distort", ("Distortion", "Distort"), 0.002)
    _set_comp_param(ld, "dispersion", ("Dispersion",), 0.0003)
    cnt.links.new(cb.outputs["Image"], ld.inputs["Image"])

    em = cnt.nodes.new("CompositorNodeEllipseMask")
    em.width = 0.95
    em.height = 0.95
    em.location = (480, -240)
    bl = cnt.nodes.new("CompositorNodeBlur")
    bl.filter_type = "FAST_GAUSS"
    bl.use_relative = True
    bl.factor_x = 30.0
    bl.factor_y = 30.0
    bl.location = (660, -240)
    cnt.links.new(em.outputs["Mask"], bl.inputs["Image"])

    _, vf, vc1, vc2, vout = _comp_mix_rgba(cnt, "MULTIPLY", (700, 0), "L5_VigMix")
    vf.default_value = 0.035
    cnt.links.new(ld.outputs["Image"], vc1)
    cnt.links.new(bl.outputs["Image"], vc2)

    comp = cnt.nodes.new("CompositorNodeComposite")
    comp.location = (940, 0)
    cnt.links.new(vout, comp.inputs["Image"])

    # --- 7. Perfil Cycles L5 + AgX + OPENIMAGEDENOISE GPU ---
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = float(args.exposure)
    scene.view_settings.gamma = 1.0

    prefs = bpy.context.preferences.addons["cycles"].preferences
    backend_used = "CPU"
    gpus_used: list[str] = []
    host_ram = _host_ram_gib()
    req_backend = str(args.backend).upper()
    backends = ("CUDA",) if (req_backend == "CUDA" or (req_backend == "AUTO" and host_ram < 20.0)) else ("OPTIX", "CUDA")
    for backend in backends:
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
        except Exception as exc:
            print(f"[V67_L5_BL] Backend {backend} no disp: {exc}", flush=True)
    if backend_used == "CPU":
        raise RuntimeError("Sin backend GPU Cycles disponible — abortando (sin fallback CPU).")

    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"
    scene.cycles.samples = spp
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = float(args.adaptive)
    if hasattr(scene.cycles, "adaptive_min_samples"):
        scene.cycles.adaptive_min_samples = min(32, spp)
    scene.cycles.use_animated_seed = True
    if hasattr(scene.cycles, "pixel_filter_type"):
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    if hasattr(scene.cycles, "filter_width"):
        scene.cycles.filter_width = float(args.filter_width)

    # Denoiser obligatorio OPENIMAGEDENOISE GPU (RGB_ALBEDO_NORMAL, ACCURATE)
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    if hasattr(scene.cycles, "denoising_prefilter"):
        scene.cycles.denoising_prefilter = "ACCURATE"
    if hasattr(scene.cycles, "denoising_use_gpu"):
        scene.cycles.denoising_use_gpu = True

    scene.cycles.max_bounces = 12
    scene.cycles.diffuse_bounces = 6
    scene.cycles.glossy_bounces = 6
    scene.cycles.transmission_bounces = 8
    scene.cycles.transparent_max_bounces = 16
    if hasattr(scene.cycles, "volume_bounces"):
        scene.cycles.volume_bounces = 0
    if hasattr(scene.cycles, "use_light_tree"):
        scene.cycles.use_light_tree = bool(args.light_tree)
    scene.cycles.sample_clamp_direct = 0.0
    scene.cycles.sample_clamp_indirect = 10.0

    if hasattr(scene.cycles, "texture_limit_render"):
        scene.cycles.texture_limit_render = str(args.tex_limit)
    scene.cycles.use_auto_tile = True
    scene.cycles.tile_size = 1024

    scene.render.use_simplify = True
    scene.render.simplify_subdivision = int(args.subdiv)
    scene.render.simplify_subdivision_render = int(args.subdiv)
    scene.render.use_persistent_data = False
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.filepath = str(out_path)

    print(
        f"[V67_L5_BL] RENDER START | {res_x}x{res_y} @ {spp} spp (thr={args.adaptive}) | "
        f"tex={args.tex_limit} | subdiv={args.subdiv} | light_tree={bool(args.light_tree)} | backend={backend_used} {gpus_used} | "
        f"AgX/{scene.view_settings.look} exp={args.exposure}",
        flush=True,
    )
    t_r0 = time.time()
    bpy.ops.render.render(write_still=True)
    render_s = round(time.time() - t_r0, 2)

    # Métricas rápidas de verificación
    img_chk = bpy.data.images.load(str(out_path), check_existing=False)
    try:
        px = img_chk.pixels[:]
        n = len(px) // 4
        step = max(1, n // 8000)
        s = mx = 0.0
        mag = cnt_px = crush = 0
        for i in range(0, n, step):
            b = i * 4
            r, g, bl = px[b], px[b + 1], px[b + 2]
            lu = 0.2126 * r + 0.7152 * g + 0.0722 * bl
            s += lu
            mx = max(mx, r, g, bl)
            if lu < (12.0 / 255.0):
                crush += 1
            if r > 0.85 and g < 0.15 and bl > 0.85:
                mag += 1
            cnt_px += 1
        qa = {
            "mean_luma_01": round(s / max(1, cnt_px), 4),
            "mean_luma_255": round(255.0 * s / max(1, cnt_px), 2),
            "max_luma_01": round(mx, 4),
            "crush_pct": round(100.0 * crush / max(1, cnt_px), 2),
            "magenta_pct": round(100.0 * mag / max(1, cnt_px), 3),
        }
    finally:
        bpy.data.images.remove(img_chk)

    rss_e, hwm_e = mem_mb()
    vram_e = _get_vram_used_mb()
    report = {
        "blend": str(args.blend),
        "blender_version": bpy.app.version_string,
        "mode": args.mode,
        "out": str(out_path),
        "size_kb": round(out_path.stat().st_size / 1024.0, 1) if out_path.is_file() else 0.0,
        "res": f"{res_x}x{res_y}",
        "spp": spp,
        "adaptive_threshold": float(args.adaptive),
        "tex_limit": str(args.tex_limit),
        "subdiv": int(args.subdiv),
        "light_tree": bool(args.light_tree),
        "backend": backend_used,
        "denoiser": "OPENIMAGEDENOISE",
        "view_transform": scene.view_settings.view_transform,
        "look": scene.view_settings.look,
        "exposure": float(args.exposure),
        "nishita": {
            "sun_elev_deg": float(args.sun_elev),
            "sun_rot_deg": float(args.sun_rot),
            "sun_size_deg": float(args.sun_size),
            "sun_intensity": float(args.sun_intensity),
            "air_density": float(args.air),
            "dust_density": float(args.dust),
            "ozone_density": float(args.ozone),
            "world_strength": float(args.world_str),
        },
        "mist": {
            "start": float(args.mist_start),
            "depth": float(args.mist_depth),
            "max_fac": float(args.mist_max),
        },
        "lights_tuned": lights_tuned,
        "hidden_count": len(hidden_objs),
        "diag_geom": diag_geom,
        "render_seconds": render_s,
        "total_seconds": round(time.time() - t_start, 2),
        "ram_rss_mb": rss_e,
        "ram_peak_mb": hwm_e,
        "vram_used_mb": vram_e,
        "qa": qa,
    }
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[V67_L5_BL] DONE in {render_s:.1f}s | {report['size_kb']:.0f} KB | qa={qa} | RAM={rss_e}/{hwm_e}MB VRAM={vram_e}MB", flush=True)
    return 0


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Recreación nativa L5 de v6_7 (TWR Real -> Balcón) en Cycles + AgX.")
    ap.add_argument("--mode", default=os.environ.get("V67_MODE", "probe"), choices=["probe", "hero"])
    ap.add_argument("--blend", default=os.environ.get("V67_BLEND", str(LOCAL_BLEND_DEFAULT)))
    ap.add_argument("--out-dir", default=os.environ.get("V67_OUT_DIR", str(OUT_DIR_DEFAULT)))
    ap.add_argument("--out", default="")
    ap.add_argument("--report", default="")
    ap.add_argument("--res", default=os.environ.get("V67_RES", ""))
    ap.add_argument("--spp", type=int, default=int(os.environ.get("V67_SPP", "0")))
    ap.add_argument("--adaptive", type=float, default=float(os.environ.get("V67_ADAPTIVE", "0")))
    ap.add_argument("--tex-limit", default=os.environ.get("V67_TEX_LIMIT", "1024"))
    ap.add_argument("--subdiv", type=int, default=int(os.environ.get("V67_SUBDIV", "0")))
    ap.add_argument("--light-tree", action="store_true", default=os.environ.get("V67_LIGHT_TREE", "").lower() in ("1", "true", "yes"))
    ap.add_argument("--backend", default=os.environ.get("V67_BACKEND", "AUTO"), choices=["AUTO", "CUDA", "OPTIX"])
    ap.add_argument("--filter-width", type=float, default=float(os.environ.get("V67_FILTER", "1.15")))
    # Cámara y óptica
    ap.add_argument("--lens", type=float, default=float(os.environ.get("V67_LENS", "22.0")))
    ap.add_argument("--fstop", type=float, default=float(os.environ.get("V67_FSTOP", "4.5")))
    # Atmósfera y sol Nishita
    ap.add_argument("--sun-elev", type=float, default=float(os.environ.get("V67_SUN_ELEV", "10.5")))
    ap.add_argument("--sun-rot", type=float, default=float(os.environ.get("V67_SUN_ROT", "255.0")))
    ap.add_argument("--sun-size", type=float, default=float(os.environ.get("V67_SUN_SIZE", "0.75")))
    ap.add_argument("--sun-intensity", type=float, default=float(os.environ.get("V67_SUN_INT", "1.05")))
    ap.add_argument("--air", type=float, default=float(os.environ.get("V67_AIR", "1.35")))
    ap.add_argument("--dust", type=float, default=float(os.environ.get("V67_DUST", "1.95")))
    ap.add_argument("--ozone", type=float, default=float(os.environ.get("V67_OZONE", "1.50")))
    ap.add_argument("--world-str", type=float, default=float(os.environ.get("V67_WORLD_STR", "0.55")))
    ap.add_argument("--exposure", type=float, default=float(os.environ.get("V67_EXP", "0.15")))
    # Mist
    ap.add_argument("--mist-start", type=float, default=float(os.environ.get("V67_MIST_START", "650.0")))
    ap.add_argument("--mist-depth", type=float, default=float(os.environ.get("V67_MIST_DEPTH", "9500.0")))
    ap.add_argument("--mist-max", type=float, default=float(os.environ.get("V67_MIST_MAX", "0.10")))
    # Luces TWR
    ap.add_argument("--twr-ceil-energy", type=float, default=float(os.environ.get("V67_TWR_CEIL", "2.5")))
    ap.add_argument("--twr-desk-energy", type=float, default=float(os.environ.get("V67_TWR_DESK", "1.2")))
    ap.add_argument("--tag", default=os.environ.get("V67_TAG", ""))
    ap.add_argument("--in-blender", action="store_true")
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir)
    if args.mode == "probe":
        if not args.res:
            args.res = "960x540"
        if args.spp <= 0:
            args.spp = 48
        if args.adaptive <= 0.0:
            args.adaptive = 0.015
        suffix = f"_{args.tag}" if args.tag else ""
        if not args.out:
            args.out = str(out_dir / f"v6_7_l5_probe{suffix}.png")
        if not args.report:
            args.report = str(out_dir / f"report_probe{suffix}.json")
    else:
        if not args.res:
            args.res = "1920x1080"
        if args.spp <= 0:
            args.spp = 256
        if args.adaptive <= 0.0:
            args.adaptive = 0.008
        suffix = f"_{args.tag}" if args.tag else ""
        if not args.out:
            args.out = str(out_dir / f"v6_7_l5_hero_1080p{suffix}.png")
        if not args.report:
            args.report = str(out_dir / f"report_hero{suffix}.json")
    return args


def main() -> int:
    args = parse_args()
    if args.in_blender:
        return _run_in_blender(args)

    check_gpu()
    b45 = ensure_blender45()
    blend_p = sync_blend(Path(args.blend))

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    host_ram = _host_ram_gib()
    backend = args.backend
    if backend == "AUTO" and host_ram < 20.0:
        backend = "CUDA"

    cmd = [
        str(b45), "-b", "--factory-startup",
        str(blend_p),
        "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()),
        "--", "--in-blender",
        "--mode", args.mode,
        "--blend", str(blend_p),
        "--out-dir", str(out_dir),
        "--out", str(args.out),
        "--report", str(args.report),
        "--res", str(args.res),
        "--spp", str(args.spp),
        "--adaptive", str(args.adaptive),
        "--tex-limit", str(args.tex_limit),
        "--subdiv", str(args.subdiv),
        "--backend", str(backend),
        "--filter-width", str(args.filter_width),
        "--lens", str(args.lens),
        "--fstop", str(args.fstop),
        "--sun-elev", str(args.sun_elev),
        "--sun-rot", str(args.sun_rot),
        "--sun-size", str(args.sun_size),
        "--sun-intensity", str(args.sun_intensity),
        "--air", str(args.air),
        "--dust", str(args.dust),
        "--ozone", str(args.ozone),
        "--world-str", str(args.world_str),
        "--exposure", str(args.exposure),
        "--mist-start", str(args.mist_start),
        "--mist-depth", str(args.mist_depth),
        "--mist-max", str(args.mist_max),
        "--twr-ceil-energy", str(args.twr_ceil_energy),
        "--twr-desk-energy", str(args.twr_desk_energy),
    ]
    if args.light_tree:
        cmd.append("--light-tree")
    if args.tag:
        cmd.extend(["--tag", args.tag])

    print(f"[V67_L5] >>> Ejecutando Blender 4.5.9 ({args.mode}, {args.res} @ {args.spp} spp, tex={args.tex_limit}, backend={backend})", flush=True)
    rc = subprocess.call(cmd)
    if rc != 0:
        raise RuntimeError(f"Blender falló con código {rc}")

    # Respaldar también en Drive si está montado
    if DRIVE_ROOT.is_dir():
        d_out = DRIVE_ROOT / "renders" / "storyboard" / "l5_poc"
        d_out.mkdir(parents=True, exist_ok=True)
        for fp in (Path(args.out), Path(args.report)):
            if fp.is_file():
                shutil.copy2(fp, d_out / fp.name)
        print(f"[V67_L5] Respaldado en Drive -> {d_out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
