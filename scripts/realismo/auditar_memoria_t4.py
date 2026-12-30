#!/usr/bin/env python3
"""
scripts/realismo/auditar_memoria_t4.py

Auditoria estatica de solo lectura de memoria VRAM/Host RAM, sectores,
View Layers, formatos binarios (sin decodificar todas las imagenes en RAM),
EXRs, PNG 16-bit, props pequenos >= 2048 px y SUBSURF >= 2 para Gate 3.

Compatible con `.blend` empaquetado (`10_MAESTRO_REALISMO_L8_OPT.blend`) y
desempaquetado (`render_pkg_t4/10_MAESTRO_T4_UNPACKED.blend`).

Uso:
  blender -b --factory-startup <archivo.blend> --python-exit-code 1 \
    --python scripts/realismo/auditar_memoria_t4.py -- \
    --out-json <reporte.json> [--enforce-gate3] [--expect-unpacked]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector

REPO_ROOT = Path(__file__).resolve().parents[2]
SECTORES_JSON = REPO_ROOT / "04_Trabajo en equipo" / "sectores_escena.json"

READABLE_EXACT_TOKENS = {"sat", "ppi", "tma", "aip"}
READABLE_SUBSTRINGS = (
    "radar", "simulador", "proyeccion", "mural", "mapa", "logo", "iuac", "inac",
    "pizarra", "cartel", "senal", "letrero", "bandera", "seniat", "vccs", "awos",
    "pantalla", "screen", "satel", "faldon", "cancha_fiba", "cebra", "cema",
)
NORMAL_OR_ORM_RE = re.compile(
    r"(?:^|[_\-\s.])(nor(?:m(?:al)?)?(?:_?gl|_?dx)?|nrm\d*|orm|arm)(?:[_\-\s.]|$|\d)|roughn.*metal|metal.*roughn",
    re.I,
)
SEC05_NAME = "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves"
SEC09_NAME = "SEC_09_Plantillas_Tecnicas_Ocultas"
RESPALDO_NAME = "07_Respaldo_Interior_Temporal"
FACADE_COLS = (
    "01_Ext_Ala_Derecha_IUAC",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
)


def _is_readable(name: str, fp: str) -> bool:
    txt = f"{name} {fp.replace(chr(92), '/').rsplit('/', 1)[-1]}".lower()
    tokens = {t for t in re.split(r"[^a-z0-9]+", txt) if t}
    return bool(tokens & READABLE_EXACT_TOKENS) or any(s in txt for s in READABLE_SUBSTRINGS)


def _read_jpeg_info(data: bytes) -> tuple[int, int, int]:
    """Devuelve (w, h, num_components) leyendo marcadores SOF JPEG."""
    i = 2
    n = len(data)
    while i + 9 < n:
        if data[i] != 0xFF:
            i += 1
            continue
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = data[i]
        i += 1
        if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
            continue
        if i + 2 > n:
            break
        seg_len = struct.unpack(">H", data[i : i + 2])[0]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB):
            if i + 8 <= n:
                _prec, h, w, comps = struct.unpack(">BHHB", data[i + 2 : i + 8])
                return int(w), int(h), int(comps)
            break
        i += max(2, seg_len)
    return 0, 0, 3


def _read_exr_info(data: bytes) -> dict[str, Any]:
    """Lee dataWindow, pixel types por canal y compresion desde cabecera OpenEXR."""
    info: dict[str, Any] = {
        "w": 0, "h": 0, "channels": [], "pixel_types": [], "is_float32": False,
        "compression": -1, "compression_name": "UNKNOWN",
    }
    comp_map = {
        0: "NONE", 1: "RLE", 2: "ZIPS", 3: "ZIP", 4: "PIZ",
        5: "PXR24", 6: "B44", 7: "B44A", 8: "DWAA", 9: "DWAB",
    }
    pos = 8
    n = len(data)
    while pos < n:
        end = data.find(b"\x00", pos)
        if end < 0 or end == pos:
            break
        attr_name = data[pos:end].decode("ascii", errors="ignore")
        pos = end + 1
        end_t = data.find(b"\x00", pos)
        if end_t < 0:
            break
        attr_type = data[pos:end_t].decode("ascii", errors="ignore")
        pos = end_t + 1
        if pos + 4 > n:
            break
        attr_size = struct.unpack("<I", data[pos : pos + 4])[0]
        pos += 4
        val = data[pos : pos + attr_size]
        pos += attr_size
        if attr_name == "dataWindow" and attr_type == "box2i" and len(val) == 16:
            x0, y0, x1, y1 = struct.unpack("<iiii", val)
            info["w"] = int(x1 - x0 + 1)
            info["h"] = int(y1 - y0 + 1)
        elif attr_name == "compression" and len(val) >= 1:
            cid = int(val[0])
            info["compression"] = cid
            info["compression_name"] = comp_map.get(cid, f"CODE_{cid}")
        elif attr_name == "channels" and attr_type == "chlist":
            cp = 0
            while cp < len(val):
                ce = val.find(b"\x00", cp)
                if ce < 0 or ce == cp:
                    break
                cname = val[cp:ce].decode("ascii", errors="ignore")
                cp = ce + 1
                if cp + 16 > len(val):
                    break
                ptype = struct.unpack("<i", val[cp : cp + 4])[0]  # 0=UINT, 1=HALF, 2=FLOAT
                cp += 16
                info["channels"].append(cname)
                info["pixel_types"].append(ptype)
                if ptype == 2:
                    info["is_float32"] = True
    return info


def _parse_image_header(im: bpy.types.Image, resolve_disk: bool = True) -> dict[str, Any]:
    raw = b""
    disk_bytes = 0
    missing = False
    is_packed = bool(im.packed_file is not None)
    if is_packed:
        pf = im.packed_file
        disk_bytes = len(pf.data)
        raw = bytes(pf.data[: min(disk_bytes, 65536)])
    elif im.source == "FILE" and resolve_disk:
        abs_p = Path(bpy.path.abspath(im.filepath))
        if abs_p.is_file():
            disk_bytes = abs_p.stat().st_size
            with abs_p.open("rb") as fh:
                raw = fh.read(65536)
        else:
            missing = True

    fmt = "OTHER"
    w = h = 0
    comps = 4
    bit_depth = 8
    is_float32 = False
    exr_comp = ""
    if raw.startswith(b"\x89PNG") and len(raw) >= 26:
        fmt = "PNG"
        w, h, bit_depth, color_type = struct.unpack(">IIBB", raw[16:26])
        comps = {0: 1, 2: 3, 3: 3, 4: 2, 6: 4}.get(color_type, 4)
    elif raw.startswith(b"\xff\xd8\xff"):
        fmt = "JPEG"
        w, h, comps = _read_jpeg_info(raw)
        bit_depth = 8
    elif raw.startswith(b"v/1\x01"):
        fmt = "EXR"
        ei = _read_exr_info(raw)
        w, h = ei["w"], ei["h"]
        comps = max(1, len(ei["channels"]))
        bit_depth = 32 if ei["is_float32"] else 16
        is_float32 = bool(ei["is_float32"])
        exr_comp = ei["compression_name"]
    elif len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        fmt = "WEBP"
    elif raw.startswith(b"II*\x00") or raw.startswith(b"MM\x00*"):
        fmt = "TIFF"
    elif raw.startswith(b"#?RADIANCE") or raw.startswith(b"#?RGBE"):
        fmt = "HDR"

    if w <= 0 or h <= 0:
        try:
            sw, sh = im.size[0], im.size[1]
            if sw > 0 and sh > 0:
                w, h = int(sw), int(sh)
        except Exception:
            pass

    # Estimacion real de VRAM Cycles: 1 B/px para L 8-bit, 2 B/px para L 16-bit, 4 B/px para RGB/RGBA 8-bit,
    # 8 B/px para RGBA 16-bit o EXR half16, 16 B/px para EXR float32
    if fmt == "EXR":
        bpp = 16 if is_float32 else 8
    elif fmt == "HDR":
        bpp = 16
    elif comps == 1:
        bpp = 2 if bit_depth >= 16 else 1
    else:
        bpp = 8 if bit_depth >= 16 else 4
    vram_mb = (w * h * bpp) / 1048576.0 if (w > 0 and h > 0) else 0.0

    return {
        "name": im.name,
        "filepath": im.filepath,
        "colorspace": im.colorspace_settings.name,
        "packed": is_packed,
        "missing": missing,
        "disk_mb": round(disk_bytes / 1048576.0, 3),
        "fmt": fmt,
        "w": w,
        "h": h,
        "comps": comps,
        "bit_depth": bit_depth,
        "is_float32": is_float32,
        "exr_compression": exr_comp,
        "real_vram_mb": round(vram_mb, 3),
    }


def _collect_node_tree_images_and_info(
    nt: Any,
    imgs: set[str],
    norm_imgs: set[str],
    alpha_imgs: set[str],
    visited: set[int],
    sep_color_imgs: set[str] | None = None,
) -> None:
    if nt is None:
        return
    pt = nt.as_pointer()
    if pt in visited:
        return
    visited.add(pt)
    for nd in nt.nodes:
        if nd.type == "TEX_IMAGE" and getattr(nd, "image", None) is not None:
            nm = nd.image.name
            imgs.add(nm)
            col_out = nd.outputs.get("Color")
            if col_out is not None and col_out.is_linked:
                for lk in col_out.links:
                    if lk.to_node.type == "NORMAL_MAP":
                        norm_imgs.add(nm)
                    elif sep_color_imgs is not None and lk.to_node.type in ("SEPARATE_COLOR", "SEPRGB", "SEPXYZ"):
                        sep_color_imgs.add(nm)
            a_out = nd.outputs.get("Alpha")
            if a_out is not None and a_out.is_linked:
                alpha_imgs.add(nm)
        elif nd.type == "TEX_ENVIRONMENT" and getattr(nd, "image", None) is not None:
            imgs.add(nd.image.name)
        elif nd.type == "GROUP" and getattr(nd, "node_tree", None) is not None:
            _collect_node_tree_images_and_info(nd.node_tree, imgs, norm_imgs, alpha_imgs, visited, sep_color_imgs)


def _expand_reachable_objects(seed_objs: set[Any]) -> set[Any]:
    reach = set(seed_objs)
    seen_objs: set[Any] = set()
    seen_cols: set[Any] = set()
    seen_ngs: set[Any] = set()
    tpl_cols: set[Any] = set()

    def _scan_ng(nt: Any) -> None:
        if nt is None or nt in seen_ngs:
            return
        seen_ngs.add(nt)
        for nd in nt.nodes:
            for attr in ("object", "collection"):
                ref = getattr(nd, attr, None)
                if isinstance(ref, bpy.types.Object):
                    reach.add(ref)
                elif isinstance(ref, bpy.types.Collection):
                    tpl_cols.add(ref)
            for inp in nd.inputs:
                dv = getattr(inp, "default_value", None)
                if isinstance(dv, bpy.types.Object):
                    reach.add(dv)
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
                if o not in reach:
                    reach.add(o)
        for o in list(reach):
            if o in seen_objs:
                continue
            seen_objs.add(o)
            changed = True
            if o.parent is not None and o.parent not in reach:
                reach.add(o.parent)
            if o.type == "EMPTY" and getattr(o, "instance_collection", None) is not None:
                ic = o.instance_collection
                if ic not in tpl_cols:
                    tpl_cols.add(ic)
            for mod in o.modifiers:
                if mod.type == "NODES":
                    for k in mod.keys():
                        val = mod[k]
                        if isinstance(val, bpy.types.Object) and val not in reach:
                            reach.add(val)
                        elif isinstance(val, bpy.types.Collection) and val not in tpl_cols:
                            tpl_cols.add(val)
                    _scan_ng(getattr(mod, "node_group", None))
    return reach


def _collect_lc_states(lc: Any, parent_ex: bool, out: dict[str, dict[str, Any]]) -> None:
    eff = parent_ex or bool(lc.exclude)
    out[lc.collection.name] = {"exclude": bool(lc.exclude), "effective_exclude": eff}
    for ch in lc.children:
        _collect_lc_states(ch, eff, out)


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Auditoria estatica Gate 3 de memoria y sectores.")
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--enforce-gate3", action="store_true")
    ap.add_argument("--expect-unpacked", action="store_true")
    args = ap.parse_args(argv)

    scene = bpy.context.scene
    blend_p = Path(bpy.data.filepath) if bpy.data.filepath else None
    blend_mb = round(blend_p.stat().st_size / 1048576.0, 2) if (blend_p and blend_p.is_file()) else 0.0

    # Parse headers of all images
    img_info: dict[str, dict[str, Any]] = {}
    missing_files: list[str] = []
    packed_count = 0
    for im in bpy.data.images:
        if im.name in ("Render Result", "Viewer Node") or im.type == "RENDER_RESULT":
            continue
        info = _parse_image_header(im)
        img_info[im.name] = info
        if info["packed"]:
            packed_count += 1
        if info["missing"]:
            missing_files.append(f"{im.name} -> {im.filepath}")

    # Material -> images, normal images, alpha images, sep_color images
    mat_imgs: dict[str, set[str]] = {}
    all_norm_imgs: set[str] = set()
    all_alpha_imgs: set[str] = set()
    all_sep_color_imgs: set[str] = set()
    for mat in bpy.data.materials:
        s: set[str] = set()
        if mat.use_nodes and mat.node_tree is not None:
            _collect_node_tree_images_and_info(mat.node_tree, s, all_norm_imgs, all_alpha_imgs, set(), all_sep_color_imgs)
        mat_imgs[mat.name] = s

    world_imgs: set[str] = set()
    if scene.world and scene.world.use_nodes and scene.world.node_tree is not None:
        _collect_node_tree_images_and_info(scene.world.node_tree, world_imgs, all_norm_imgs, all_alpha_imgs, set(), all_sep_color_imgs)

    # Diagnostico de max diagonal por material y por imagen (sobre todos los objetos MESH)
    img_max_diag: dict[str, float] = defaultdict(float)
    img_has_mesh: set[str] = set()
    for o in bpy.data.objects:
        if o.type != "MESH" or o.data is None:
            continue
        try:
            mw = o.matrix_world
            pts = [mw @ Vector(c) for c in o.bound_box]
            xs = [p.x for p in pts]
            ys = [p.y for p in pts]
            zs = [p.z for p in pts]
            diag = float(((max(xs) - min(xs)) ** 2 + (max(ys) - min(ys)) ** 2 + (max(zs) - min(zs)) ** 2) ** 0.5)
        except Exception:
            diag = 0.0
        for sl in o.material_slots:
            if sl.material is None:
                continue
            for inm in mat_imgs.get(sl.material.name, ()):
                img_has_mesh.add(inm)
                if diag > img_max_diag[inm]:
                    img_max_diag[inm] = diag

    # View Layer stats
    vl_report: dict[str, dict[str, Any]] = {}
    sec05_col = bpy.data.collections.get(SEC05_NAME)
    respaldo_col = bpy.data.collections.get(RESPALDO_NAME)
    respaldo_obj_names = {o.name for o in respaldo_col.all_objects if not o.hide_render} if respaldo_col else set()

    for vl in scene.view_layers:
        lc_states: dict[str, dict[str, Any]] = {}
        _collect_lc_states(vl.layer_collection, False, lc_states)
        seeds: set[Any] = set()
        for cn, st in lc_states.items():
            if st["effective_exclude"]:
                continue
            col = bpy.data.collections.get(cn)
            if col is None or col.hide_render:
                continue
            for o in col.objects:
                if not o.hide_render:
                    seeds.add(o)
        reach_objs = _expand_reachable_objects(seeds)
        reach_imgs = set(world_imgs)
        direct_imgs = set(world_imgs)
        for o in seeds:
            if o.type == "MESH":
                for sl in o.material_slots:
                    if sl.material is not None:
                        direct_imgs.update(mat_imgs.get(sl.material.name, ()))
        for o in reach_objs:
            if o.type == "MESH":
                for sl in o.material_slots:
                    if sl.material is not None:
                        reach_imgs.update(mat_imgs.get(sl.material.name, ()))
        direct_imgs = {nm for nm in direct_imgs if nm in img_info}
        reach_imgs = {nm for nm in reach_imgs if nm in img_info}
        direct_vram = sum(img_info[nm]["real_vram_mb"] for nm in direct_imgs)
        real_vram = sum(img_info[nm]["real_vram_mb"] for nm in reach_imgs)
        sec05_active = 0
        if sec05_col is not None:
            sec05_active = sum(1 for ch in sec05_col.children if not lc_states.get(ch.name, {}).get("effective_exclude", True))
        fac_active = [fn for fn in FACADE_COLS if not lc_states.get(fn, {}).get("effective_exclude", True)]
        resp_active_count = sum(1 for o in reach_objs if o.name in respaldo_obj_names)
        vl_report[vl.name] = {
            "active_objs": len(seeds),
            "reachable_objs": len(reach_objs),
            "direct_imgs": len(direct_imgs),
            "reach_imgs": len(reach_imgs),
            "direct_vram_mb": round(direct_vram, 2),
            "real_vram_mb": round(real_vram, 2),
            "sec05_effective_exclude": bool(lc_states.get(SEC05_NAME, {}).get("effective_exclude", True)),
            "sec05_active_children": sec05_active,
            "active_facades": fac_active,
            "respaldo_effective_exclude": bool(lc_states.get(RESPALDO_NAME, {}).get("effective_exclude", True)),
            "respaldo_active_objs": resp_active_count,
        }

    # Gate 3 checks
    cfg = json.loads(SECTORES_JSON.read_text(encoding="utf-8")) if SECTORES_JSON.is_file() else {}
    sec05_cfg = cfg.get("sectores", {}).get(SEC05_NAME, {}).get("colecciones", [])
    sec09_cfg = cfg.get("sectores", {}).get(SEC09_NAME, {}).get("colecciones", [])
    root_tpl_bosque = [c.name for c in scene.collection.children if c.name.startswith("_Tpl_Bosque_")]

    small_props_ge_2048: list[dict[str, Any]] = []
    scalar_noncolor_rgb_ge_512: list[dict[str, Any]] = []
    scalar_noncolor_achromatic_rgb_ge_512: list[dict[str, Any]] = []
    exr_32bit: list[dict[str, Any]] = []
    non_hdri_exr: list[dict[str, Any]] = []
    webp_imgs: list[str] = []

    import numpy as np  # type: ignore

    for nm, info in sorted(img_info.items()):
        max_dim = max(info["w"], info["h"])
        if info["fmt"] == "WEBP":
            webp_imgs.append(nm)
        if info["fmt"] == "EXR":
            if info["is_float32"]:
                exr_32bit.append({"name": nm, "w": info["w"], "h": info["h"], "comp": info["exr_compression"]})
            if nm not in world_imgs:
                non_hdri_exr.append({"name": nm, "w": info["w"], "h": info["h"], "depth": info["bit_depth"]})
        if nm in img_has_mesh and img_max_diag[nm] < 1.5 and max_dim >= 2048 and not _is_readable(nm, info["filepath"]):
            small_props_ge_2048.append({"name": nm, "w": info["w"], "h": info["h"], "max_diag_m": round(img_max_diag[nm], 3)})
        if (
            info["colorspace"] != "sRGB"
            and info["fmt"] in ("PNG", "JPEG")
            and max_dim >= 512
            and info["comps"] >= 3
            and nm not in all_norm_imgs
            and nm not in all_alpha_imgs
            and nm not in all_sep_color_imgs
            and not NORMAL_OR_ORM_RE.search(nm)
        ):
            rec = {"name": nm, "fmt": info["fmt"], "comps": info["comps"], "w": info["w"], "h": info["h"]}
            scalar_noncolor_rgb_ge_512.append(rec)
            im_obj = bpy.data.images.get(nm)
            if im_obj is not None and len(im_obj.pixels) > 0:
                arr = np.empty(len(im_obj.pixels), dtype=np.float32)
                im_obj.pixels.foreach_get(arr)
                ch = max(1, int(im_obj.channels))
                p = arr.reshape((-1, ch))[:, :3] * 255.0
                rg = np.abs(p[:, 0] - p[:, 1])
                rb = np.abs(p[:, 0] - p[:, 2])
                mean_rg, mean_rb = float(rg.mean()), float(rb.mean())
                p99_rg, p99_rb = float(np.percentile(rg, 99)), float(np.percentile(rb, 99))
                if mean_rg <= 1.5 and mean_rb <= 1.5 and p99_rg <= 5.0 and p99_rb <= 5.0:
                    rec["mean_diff"] = round(max(mean_rg, mean_rb), 3)
                    rec["p99_diff"] = round(max(p99_rg, p99_rb), 2)
                    scalar_noncolor_achromatic_rgb_ge_512.append(rec)

    subsurf_ge_2 = []
    for o in bpy.data.objects:
        if o.type == "MESH":
            for m in o.modifiers:
                if m.type == "SUBSURF" and int(m.render_levels) >= 2:
                    subsurf_ge_2.append({"obj": o.name, "mod": m.name, "render_levels": int(m.render_levels)})

    isla_z_max = {}
    for o in bpy.data.objects:
        if o.name.startswith("Isla_Central_Cesped") and o.type == "MESH":
            zs = [(o.matrix_world @ Vector(c)).z for c in o.bound_box]
            isla_z_max[o.name] = round(max(zs), 4)

    baer_mat = bpy.data.materials.get("Ext_Acera_Concreto_Losas_BAER_1022")
    baer_map_ok = bool(baer_mat and baer_mat.use_nodes and baer_mat.node_tree.nodes.get("BAER_Losas_Brick_Map_1022"))

    # Verificacion de todos los checks Gate 3
    checks = {
        "vl_app_no_sec05": bool(vl_report.get("VL_Interior_APP", {}).get("sec05_active_children", 99) == 0),
        "vl_app_no_facades": bool(len(vl_report.get("VL_Interior_APP", {}).get("active_facades", ["x"])) == 0),
        "vl_app_imgs_le_250": bool(vl_report.get("VL_Interior_APP", {}).get("reach_imgs", 9999) <= 250),
        "vl_app_vram_le_600": bool(vl_report.get("VL_Interior_APP", {}).get("real_vram_mb", 9999) <= 600.0),
        "vl_pb_no_sec05": bool(vl_report.get("VL_Interior_PB_Ala_Este", {}).get("sec05_active_children", 99) == 0),
        "vl_pb_vram_le_1600": bool(vl_report.get("VL_Interior_PB_Ala_Este", {}).get("real_vram_mb", 9999) <= 1600.0),
        "vl_pa_no_sec05": bool(vl_report.get("VL_Interior_PA", {}).get("sec05_active_children", 99) == 0),
        "vl_pa_vram_le_1150": bool(vl_report.get("VL_Interior_PA", {}).get("real_vram_mb", 9999) <= 1150.0),
        "respaldo_active_ext_aereo": bool(vl_report.get("VL_Exterior_Aereo_50km", {}).get("respaldo_active_objs", 0) == 143),
        "respaldo_active_ext_cercano": bool(vl_report.get("VL_Exterior_Cercano_Fachada", {}).get("respaldo_active_objs", 0) == 143),
        "respaldo_excluded_interiors": all(
            vl_report.get(vn, {}).get("respaldo_effective_exclude", False)
            for vn in ("VL_Interior_APP", "VL_Interior_PB_Ala_Este", "VL_Interior_PA", "VL_Interior_TWR", "VL_Interior_Comedor")
            if vn in vl_report
        ),
        "sec05_has_arff_in_json": "Realismo_Zona_Oeste_ARFF" in sec05_cfg,
        "sec09_has_grass_tpl_in_json": "_Tpl_BAER_Islas_Grass_Patches" in sec09_cfg,
        "root_tpl_bosque_zero": len(root_tpl_bosque) == 0,
        "small_props_ge_2048_zero": len(small_props_ge_2048) == 0,
        "exr_32bit_zero": len(exr_32bit) == 0,
        "non_hdri_exr_zero": len(non_hdri_exr) == 0,
        "subsurf_ge_2_zero": len(subsurf_ge_2) == 0,
        "use_simplify_true": bool(scene.render.use_simplify),
        "webp_zero": len(webp_imgs) == 0,
        "missing_files_zero": len(missing_files) == 0,
        "baer_1022_preserved": baer_map_ok,
        "isla_cesped_z_014": all(abs(z - 0.1400) < 0.005 for z in isla_z_max.values()) if isla_z_max else False,
    }
    if args.expect_unpacked:
        checks["unpacked_size_lt_280mb"] = blend_mb < 280.0
        checks["packed_images_zero"] = packed_count == 0
    checks["scalar_noncolor_achromatic_rgb_ge_512_zero"] = len(scalar_noncolor_achromatic_rgb_ge_512) == 0

    gate3_core_ok = all(checks.values())

    # Calcular estadisticas de formato
    fmt_counts = Counter(f"{d['fmt']}_c{d['comps']}_b{d['bit_depth']}" for d in img_info.values())
    total_vram_mb = round(sum(d["real_vram_mb"] for d in img_info.values()), 2)
    total_disk_mb = round(sum(d["disk_mb"] for d in img_info.values()), 2)

    report = {
        "blend": str(blend_p) if blend_p else "",
        "blend_mb": blend_mb,
        "blender_version": bpy.app.version_string,
        "total_objects": len(bpy.data.objects),
        "total_materials": len(bpy.data.materials),
        "total_images": len(img_info),
        "packed_images": packed_count,
        "missing_files_count": len(missing_files),
        "missing_files_sample": missing_files[:20],
        "total_real_vram_mb": total_vram_mb,
        "total_disk_mb": total_disk_mb,
        "format_histogram": dict(sorted(fmt_counts.items())),
        "view_layers": vl_report,
        "root_tpl_bosque": root_tpl_bosque,
        "small_props_ge_2048": small_props_ge_2048,
        "scalar_noncolor_rgb_ge_512_count": len(scalar_noncolor_rgb_ge_512),
        "scalar_noncolor_rgb_ge_512_sample": scalar_noncolor_rgb_ge_512[:40],
        "scalar_noncolor_achromatic_rgb_ge_512_count": len(scalar_noncolor_achromatic_rgb_ge_512),
        "scalar_noncolor_achromatic_rgb_ge_512_sample": scalar_noncolor_achromatic_rgb_ge_512[:40],
        "exr_32bit": exr_32bit,
        "non_hdri_exr": non_hdri_exr,
        "subsurf_ge_2": subsurf_ge_2,
        "isla_central_cesped_max_z": isla_z_max,
        "baer_1022_map_ok": baer_map_ok,
        "gate3_checks": checks,
        "gate3_pass": gate3_core_ok,
    }

    out_p = Path(args.out_json).resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"[AUDIT_T4] {blend_p.name if blend_p else '?'} ({blend_mb} MB) | imgs={len(img_info)} "
        f"packed={packed_count} missing={len(missing_files)} vram={total_vram_mb}MB | "
        f"APP={vl_report.get('VL_Interior_APP', {}).get('real_vram_mb')}MB/{vl_report.get('VL_Interior_APP', {}).get('reach_imgs')}img | "
        f"PB={vl_report.get('VL_Interior_PB_Ala_Este', {}).get('real_vram_mb')}MB(dir={vl_report.get('VL_Interior_PB_Ala_Este', {}).get('direct_vram_mb')}MB) | "
        f"PA={vl_report.get('VL_Interior_PA', {}).get('real_vram_mb')}MB(dir={vl_report.get('VL_Interior_PA', {}).get('direct_vram_mb')}MB) | "
        f"exr32={len(exr_32bit)} nonhdri_exr={len(non_hdri_exr)} small2k={len(small_props_ge_2048)} "
        f"nc_rgb={len(scalar_noncolor_rgb_ge_512)}(achrom={len(scalar_noncolor_achromatic_rgb_ge_512)}) subsurf>=2={len(subsurf_ge_2)} | GATE3={'PASS' if gate3_core_ok else 'FAIL'}",
        flush=True,
    )
    if args.enforce_gate3 and not gate3_core_ok:
        failed = [k for k, v in checks.items() if not v]
        print(f"[AUDIT_T4] FALLARON CHECKS GATE 3: {failed}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
