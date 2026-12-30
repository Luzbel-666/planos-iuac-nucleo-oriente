#!/usr/bin/env python3
"""
scripts/realismo/sanear_memoria_t4_l8.py

Saneamiento profundo de memoria y formatos (Fase 1.2) sobre un maestro Blender 3.6.23 LTS
SIN modificar geometria, fachadas, TWR dual ni los 9 LOCKED_MATERIALS (nodos/enlaces/valores).

Operaciones exactas:
  1. Organiza sectores SEC_01..SEC_09 (mueve _Tpl_Bosque_* a SEC_09) y regenera los 8 View Layers
     usando `scripts/iuac_core/sectores.py` corregido (SEC_05 excluido en interiores; 07_Respaldo activo
     en exteriores y excluido en interiores).
  2. Snapshots de integridad pre-proceso (fachadas MD5, 9 LOCKED_MATERIALS, matrices de anclajes,
     TWR dual, BAER_Losas_Brick_Map_1022, Isla_Central_Cesped_* Z=0.1400 m).
  3. Purga segura por alcanzabilidad real (ViewLayer + M2_Sim_Estado_SIMULADOR + Empty.instance_collection
     + parent + Geometry Nodes OBJECT/COLLECTION/COLLECTION_INFO/OBJECT_INFO).
  4. Conversion quirurgica fuera de la RAM de Blender (Pillow/numpy multiproceso):
     - HDRIs World 32-bit -> EXR 16-bit Half-Float ZIP (pico solar > 99%).
     - EXRs no-HDRI y PNGs 16-bit -> extraidos en Blender float32 -> uint8 para Pillow worker:
       * asphalt_02_disp_4k.exr -> 2048x2048 PNG 8-bit L (1-canal).
       * grass_medium_01_*_2k.*, grass_bermuda_01_*_2k.*, grass_medium_02_* -> 1024x1024 PNG 8-bit (RGB nor, L rough/alpha).
       * WoodFineVeneerOakLarge001_NRM16_4K.tif* -> 1024x1024 PNG 8-bit RGB.
       * Resto de props 16-bit -> PNG 8-bit (RGB normal, L escalares, <= 1024).
     - Props pequenos (diagonal < 1.5 m, no readable) >= 2048 px -> 512x512 (corrige VideoPhone 4K).
     - asphalt_02_nor_gl_4k.jpg -> JPEG q=92, subsampling=0, optimize=True.
     - Conversion universal a 1-canal L para toda imagen Non-Color acromatica (max(|R-G|,|R-B|)<=2),
       protegiendo normales, ORM multicanal y alpha enlazado real.
  5. Deduplicacion segura de imagenes y materiales exactos (sin tocar los 9 LOCKED_MATERIALS),
     recorte SUBSURF <= 1 (corrige los 5 de PB_RecP_BK_MonitorDell_*), defaults seguros 128 spp + OIDN.
  6. Aserciones de integridad obligatorias + guardado atomico zstd (`safe_save_blend`).

Uso:
  python scripts/realismo/sanear_memoria_t4_l8.py \\
    --input escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L4.blend \\
    --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \\
    --report-json "04_Trabajo en equipo/00_Integracion_Final/reporte_saneamiento_l8.json"
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import DEFAULT_PROTECTED_BLENDS, safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin  # noqa: E402

LOCKED_MATERIALS = (
    "Pared_Estuco_Azul_Aviacion",
    "Int_Terrazzo_PB_Gris",
    "Int_Azul_Liso_PB",
    "Int_Techo_Blanco_Mate",
    "Int_Pared_Blanca_Satin",
    "Int_Zocalo_Gris_Medio",
    "Int_Terrazzo_Escalera_Claro",
    "Int_Gris_Tablero_Medio",
    "Int_Metal_Oscuro",
)
FACADE_COLS = (
    "01_Ext_Ala_Derecha_IUAC",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
    "Fachada_Este_34v_Modificada",
)
READABLE_EXACT_TOKENS = {"sat", "ppi", "tma", "aip"}
READABLE_SUBSTRINGS = (
    "radar", "simulador", "proyeccion", "mural", "mapa", "logo", "iuac", "inac",
    "pizarra", "cartel", "senal", "letrero", "bandera", "seniat", "vccs", "awos",
    "pantalla", "screen", "satel", "faldon", "cancha_fiba", "cebra", "cema",
)
NORMAL_NAME_RE = re.compile(r"(?:^|[_\-\s.])(nor(?:mal)?(?:_?gl|_?dx)?|nrm\d*)(?:[_\-\s.]|$|\d)", re.I)
ORM_NAME_RE = re.compile(r"(?:^|[_\-\s.])(orm|arm)(?:[_\-\s.]|$|\.)", re.I)
SCALAR_PNG_RE = re.compile(r"(mask|alpha|opac|metal|disp|height|bump)", re.I)
AO_ROUGH_RE = re.compile(r"(ao|ambient|occlusion|rough|smooth|gloss)", re.I)
SUFFIX_NUM_RE = re.compile(r"\.\d{3}$")


def detect_magic(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "PNG"
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    if data.startswith(b"v/1\x01"):
        return "EXR"
    if data.startswith(b"#?RADIANCE") or data.startswith(b"#?RGBE"):
        return "HDR"
    if data.startswith(b"II*\x00") or data.startswith(b"MM\x00*"):
        return "TIFF"
    return "OTHER"


def is_png16(data: bytes) -> bool:
    return data.startswith(b"\x89PNG") and len(data) >= 26 and data[24] == 16


def sanitize_stem(name: str) -> str:
    stem = re.sub(r"\.(png|jpe?g|webp|tiff?|bmp|tga|exr|hdr)(\.\d+)?$", "", name, flags=re.I)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._")
    return stem[:80] or "tex"


def is_readable_image(name: str, fp: str) -> bool:
    txt = f"{name} {fp.replace(chr(92), '/').rsplit('/', 1)[-1]}".lower()
    tokens = {t for t in re.split(r"[^a-z0-9]+", txt) if t}
    return bool(tokens & READABLE_EXACT_TOKENS) or any(s in txt for s in READABLE_SUBSTRINGS)


def _md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# PILLOW WORKER (multiproceso fuera de la RAM de Blender)
# ---------------------------------------------------------------------------
def _process_one_image(item: dict[str, Any]) -> dict[str, Any]:
    import numpy as np
    from PIL import Image, ImageFile

    ImageFile.LOAD_TRUNCATED_IMAGES = True
    Image.MAX_IMAGE_PIXELS = None

    idx = item["idx"]
    name = item["name"]
    cs = item["colorspace"]
    in_path = Path(item["in_path"])
    out_dir = Path(item["out_dir"])
    stem = item["stem"]
    magic = item["magic"]
    orig_size = int(item["orig_size"])
    is_normal = bool(item["is_normal"])
    is_orm = bool(item["is_orm"])
    alpha_linked = bool(item["alpha_linked"])
    force_max_dim = int(item.get("force_max_dim", 0))
    force_mode = str(item.get("force_mode", ""))  # "L", "RGB", ""
    force_fmt = str(item.get("force_fmt", ""))    # "PNG", "JPEG", ""
    force_recompress_jpg_q92_444 = bool(item.get("force_recompress_jpg_q92_444", False))
    was_extracted_npy = bool(item.get("is_npy", False))

    out: dict[str, Any] = {
        "idx": idx,
        "name": name,
        "colorspace": cs,
        "changed": False,
        "orig_size": orig_size,
        "new_size": orig_size,
        "orig_w": 0,
        "orig_h": 0,
        "new_w": 0,
        "new_h": 0,
        "new_fmt": magic,
        "new_mode": "",
        "out_path": str(in_path),
        "out_name": item["orig_filename"],
        "pixel_sha256": "",
        "sha256": "",
        "reason": "kept",
        "error": None,
    }

    try:
        if was_extracted_npy:
            arr = np.load(str(in_path))
            if arr.ndim == 2:
                im_work = Image.fromarray(arr, mode="L")
            elif arr.shape[2] == 1:
                im_work = Image.fromarray(arr[:, :, 0], mode="L")
            elif arr.shape[2] == 3:
                im_work = Image.fromarray(arr, mode="RGB")
            else:
                im_work = Image.fromarray(arr[:, :, :4], mode="RGBA")
            w, h = im_work.size
        else:
            with Image.open(in_path) as im:
                im.load()
                w, h = im.size
                if im.mode in ("I;16", "I", "F"):
                    arr = np.asarray(im, dtype=np.float32)
                    if arr.max() > 255.0:
                        arr = np.clip(arr / 65535.0 * 255.0, 0.0, 255.0)
                    elif arr.max() <= 1.0:
                        arr = np.clip(arr * 255.0, 0.0, 255.0)
                    im_work = Image.fromarray(arr.astype(np.uint8), mode="L")
                elif im.mode == "P":
                    im_work = im.convert("RGBA" if "transparency" in im.info else "RGB")
                elif im.mode in ("LA", "PA"):
                    im_work = im.convert("RGBA")
                elif im.mode in ("L", "RGB", "RGBA"):
                    im_work = im.copy()
                else:
                    im_work = im.convert("RGB")

        out["orig_w"], out["orig_h"] = w, h
        has_real_alpha = False
        if im_work.mode == "RGBA":
            a_min, _ = im_work.getchannel("A").getextrema()
            has_real_alpha = a_min < 250
            if not (has_real_alpha and alpha_linked):
                im_work = im_work.convert("RGB")

        # Resize si aplica
        resized = False
        if force_max_dim > 0 and max(w, h) > force_max_dim:
            if w >= h:
                nw = force_max_dim
                nh = max(1, int(round(h * (force_max_dim / float(w)))))
            else:
                nh = force_max_dim
                nw = max(1, int(round(w * (force_max_dim / float(h)))))
            im_work = im_work.resize((nw, nh), Image.Resampling.LANCZOS)
            resized = True
        nw, nh = im_work.size
        out["new_w"], out["new_h"] = nw, nh

        # Verificar si es acromatica en 8-bit RGB (tolerando ruido minimo YCbCr de JPEGs escalares)
        def _is_achromatic(img_obj: Image.Image) -> bool:
            if img_obj.mode == "L":
                return True
            if img_obj.mode != "RGB":
                return False
            arr_c = np.asarray(img_obj, dtype=np.int16)
            rg = np.abs(arr_c[:, :, 0] - arr_c[:, :, 1])
            rb = np.abs(arr_c[:, :, 0] - arr_c[:, :, 2])
            if int(np.max(rg)) <= 2 and int(np.max(rb)) <= 2:
                return True
            return (
                float(np.mean(rg)) <= 1.5
                and float(np.mean(rb)) <= 1.5
                and float(np.percentile(rg, 99)) <= 5.0
                and float(np.percentile(rb, 99)) <= 5.0
                and int(np.max(rg)) <= 16
                and int(np.max(rb)) <= 16
            )

        converted_to_l = False
        target_mode = im_work.mode
        target_fmt = force_fmt or ""
        reason = "kept"

        if force_mode == "L":
            im_work = im_work.convert("L")
            target_mode = "L"
            converted_to_l = True
            reason = "forced_L"
        elif force_mode == "RGB":
            im_work = im_work.convert("RGB")
            target_mode = "RGB"
            reason = "forced_RGB"
        elif cs != "sRGB" and not is_normal and not is_orm and not (has_real_alpha and alpha_linked):
            if im_work.mode == "RGB" and _is_achromatic(im_work):
                im_work = im_work.convert("L")
                target_mode = "L"
                converted_to_l = True
                reason = "scalar_to_L"
            elif im_work.mode == "L":
                target_mode = "L"

        # Hash de pixeles para deduplicacion
        px_h = hashlib.sha256(f"{im_work.mode}:{nw}x{nh}:".encode("ascii"))
        px_h.update(im_work.tobytes())
        out["pixel_sha256"] = px_h.hexdigest()
        out["new_mode"] = target_mode

        need_save = (
            was_extracted_npy
            or resized
            or converted_to_l
            or force_recompress_jpg_q92_444
            or (magic in ("TIFF", "WEBP", "OTHER"))
        )

        if not need_save:
            raw_b = in_path.read_bytes()
            out["sha256"] = hashlib.sha256(raw_b).hexdigest()
            return out

        # Elegir formato final
        if force_recompress_jpg_q92_444:
            ext = ".jpg"
            out_path = out_dir / f"l8_{idx:04d}_{stem}{ext}"
            im_work.convert("RGB").save(out_path, format="JPEG", quality=92, subsampling=0, optimize=True, progressive=False)
            new_fmt = "JPEG"
            reason = "recompress_nor_q92_444"
        elif target_fmt == "PNG":
            ext = ".png"
            out_path = out_dir / f"l8_{idx:04d}_{stem}{ext}"
            im_work.save(out_path, format="PNG", optimize=True, compress_level=6)
            new_fmt = "PNG"
        elif target_fmt == "JPEG":
            ext = ".jpg"
            out_path = out_dir / f"l8_{idx:04d}_{stem}{ext}"
            q_val = 92 if is_normal else 90
            kw = {"quality": q_val, "optimize": True, "progressive": False}
            if im_work.mode == "RGB":
                kw["subsampling"] = 0
            im_work.save(out_path, format="JPEG", **kw)
            new_fmt = "JPEG"
        elif target_mode == "L" and cs != "sRGB":
            # AO / Roughness / Smoothness >= 512 px -> JPEG L q=90 si es mas compacto; mascaras/alpha/metal/disp -> PNG L
            is_mask_like = bool(SCALAR_PNG_RE.search(name))
            is_ao_rough = bool(AO_ROUGH_RE.search(name))
            if is_ao_rough and (not is_mask_like) and max(nw, nh) >= 512:
                png_cand = out_dir / f"l8_{idx:04d}_{stem}_t.png"
                jpg_cand = out_dir / f"l8_{idx:04d}_{stem}.jpg"
                im_work.save(jpg_cand, format="JPEG", quality=90, optimize=True, progressive=False)
                if jpg_cand.stat().st_size < orig_size or was_extracted_npy or resized or converted_to_l:
                    out_path = jpg_cand
                    ext = ".jpg"
                    new_fmt = "JPEG"
                else:
                    jpg_cand.unlink(missing_ok=True)
                    im_work.save(png_cand, format="PNG", optimize=True, compress_level=6)
                    out_path = png_cand
                    ext = ".png"
                    new_fmt = "PNG"
            else:
                ext = ".png"
                out_path = out_dir / f"l8_{idx:04d}_{stem}{ext}"
                im_work.save(out_path, format="PNG", optimize=True, compress_level=6)
                new_fmt = "PNG"
        elif cs == "sRGB" and im_work.mode == "RGB":
            ext = ".jpg"
            out_path = out_dir / f"l8_{idx:04d}_{stem}{ext}"
            im_work.save(out_path, format="JPEG", quality=90, optimize=True, progressive=False)
            new_fmt = "JPEG"
        else:
            ext = ".png"
            out_path = out_dir / f"l8_{idx:04d}_{stem}{ext}"
            im_work.save(out_path, format="PNG", optimize=True, compress_level=6)
            new_fmt = "PNG"

        new_bytes = out_path.read_bytes()
        # Recomprimir un JPG solo cuando baja de tamano salvo resize/npy/conversion L
        if (
            force_recompress_jpg_q92_444
            and (not resized)
            and len(new_bytes) >= orig_size
        ):
            out_path.unlink(missing_ok=True)
            out["sha256"] = hashlib.sha256(in_path.read_bytes()).hexdigest()
            return out

        with Image.open(out_path) as oim:
            oim.load()
            oh = hashlib.sha256(f"{oim.mode}:{oim.size[0]}x{oim.size[1]}:".encode("ascii"))
            oh.update(oim.tobytes())
            out["pixel_sha256"] = oh.hexdigest()
            out["new_mode"] = oim.mode
            out["new_w"], out["new_h"] = oim.size

        out["out_path"] = str(out_path)
        out["out_name"] = f"{stem}{ext}"
        out["new_fmt"] = new_fmt
        out["new_size"] = len(new_bytes)
        out["sha256"] = hashlib.sha256(new_bytes).hexdigest()
        out["changed"] = True
        out["reason"] = reason if not resized else f"{reason}+resize_{nw}x{nh}"
        return out
    except Exception as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"
        return out


def run_pillow_worker(manifest_path: Path, results_path: Path, workers: int) -> int:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = manifest["items"]
    results: list[dict[str, Any]] = [{} for _ in items]
    t0 = time.time()
    n_workers = max(1, min(workers, os.cpu_count() or 2))
    print(f"[l8-pillow] Procesando {len(items)} imagenes con {n_workers} procesos...", flush=True)
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        futs = {pool.submit(_process_one_image, it): pos for pos, it in enumerate(items)}
        done = 0
        for fut in as_completed(futs):
            pos = futs[fut]
            results[pos] = fut.result()
            done += 1
            if done % 250 == 0 or done == len(items):
                print(f"[l8-pillow]   {done}/{len(items)} ({time.time() - t0:.1f}s)", flush=True)
    results_path.write_text(json.dumps({"results": results}, ensure_ascii=False), encoding="utf-8")
    return 0


# ---------------------------------------------------------------------------
# BLENDER 3.6.23 WORKER
# ---------------------------------------------------------------------------
def _load_org_module():
    path = REPO_ROOT / "scripts" / "realismo" / "organizar_sectores_y_viewlayers_maestro.py"
    spec = importlib.util.spec_from_file_location("iuac_org_l8", str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"No se pudo cargar {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["iuac_org_l8"] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_sectores_module():
    path = REPO_ROOT / "scripts" / "iuac_core" / "sectores.py"
    spec = importlib.util.spec_from_file_location("iuac_sec_l8", str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"No se pudo cargar {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["iuac_sec_l8"] = mod
    spec.loader.exec_module(mod)
    return mod


def _facade_fingerprint(bpy: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    for cn in FACADE_COLS:
        col = bpy.data.collections.get(cn)
        if col is None:
            continue
        h = hashlib.md5()
        for o in sorted(col.objects, key=lambda x: x.name):
            if o.type == "MESH" and o.data is not None:
                h.update(f"{o.name}:{len(o.data.vertices)}:{len(o.data.polygons)};".encode("utf-8"))
        out[cn] = h.hexdigest()
    return out


def _snapshot_mat_sig(mat: Any) -> dict[str, Any] | str:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return "MISSING_OR_NO_NODES"
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    binfo: dict[str, Any] = {}
    if bsdf is not None:
        for sn in ("Base Color", "Roughness", "Metallic", "Clearcoat", "Coat Weight", "Normal"):
            s = bsdf.inputs.get(sn)
            if s is None:
                continue
            if s.is_linked:
                lk = s.links[0]
                binfo[sn] = f"LINK:{lk.from_node.name}({lk.from_node.type}).{lk.from_socket.name}"
            elif sn == "Base Color":
                binfo[sn] = [round(float(x), 4) for x in s.default_value]
            elif sn != "Normal":
                binfo[sn] = round(float(s.default_value), 4)
    img_names = sorted(n.image.name for n in nt.nodes if n.type == "TEX_IMAGE" and n.image is not None)
    return {
        "bsdf": binfo,
        "node_count": len(nt.nodes),
        "link_count": len(nt.links),
        "images": img_names,
    }


def _mat_matrix_flat(obj: Any) -> list[float] | None:
    if obj is None:
        return None
    return [float(obj.matrix_world[r][c]) for r in range(4) for c in range(4)]


def _collect_node_tree_img_usage(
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
            co = nd.outputs.get("Color")
            if co is not None and co.is_linked:
                for lk in co.links:
                    if lk.to_node.type == "NORMAL_MAP":
                        norm_imgs.add(nm)
                    elif sep_color_imgs is not None and lk.to_node.type in ("SEPARATE_COLOR", "SEPRGB", "SEPXYZ"):
                        sep_color_imgs.add(nm)
            ao = nd.outputs.get("Alpha")
            if ao is not None and ao.is_linked:
                alpha_imgs.add(nm)
        elif nd.type == "TEX_ENVIRONMENT" and getattr(nd, "image", None) is not None:
            imgs.add(nd.image.name)
        elif nd.type == "GROUP" and getattr(nd, "node_tree", None) is not None:
            _collect_node_tree_img_usage(nd.node_tree, imgs, norm_imgs, alpha_imgs, visited, sep_color_imgs)


def _expand_reachable_objects(bpy: Any, seeds: set[Any]) -> set[Any]:
    reach = set(seeds)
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


def _material_exact_signature_no_locked(mat: Any) -> str | None:
    if not mat.use_nodes or mat.node_tree is None or mat.users == 0:
        return None
    if mat.name in LOCKED_MATERIALS:
        return None
    nt = mat.node_tree
    base_name = SUFFIX_NUM_RE.sub("", mat.name)
    nodes_sorted = sorted(nt.nodes, key=lambda n: (n.type, round(n.location.x, 1), round(n.location.y, 1), n.name))
    node_idx = {n.name: i for i, n in enumerate(nodes_sorted)}
    nodes_sig = []
    for n in nodes_sorted:
        img_info = None
        if n.type == "TEX_IMAGE":
            img_info = (n.image.name, n.image.colorspace_settings.name, n.extension, n.interpolation) if n.image else None
        defaults = []
        for inp in n.inputs:
            if not inp.is_linked and hasattr(inp, "default_value"):
                dv = inp.default_value
                try:
                    if isinstance(dv, (int, float, bool)):
                        defaults.append((inp.identifier, round(float(dv), 4)))
                    elif hasattr(dv, "__len__"):
                        defaults.append((inp.identifier, tuple(round(float(x), 4) for x in dv)))
                    else:
                        defaults.append((inp.identifier, str(dv)))
                except Exception:
                    defaults.append((inp.identifier, str(type(dv).__name__)))
        nodes_sig.append((n.type, n.bl_idname, img_info, tuple(defaults)))
    links_sig = sorted(
        (node_idx.get(lk.from_node.name, -1), lk.from_socket.identifier, node_idx.get(lk.to_node.name, -1), lk.to_socket.identifier)
        for lk in nt.links
    )
    extra = (base_name, getattr(mat, "blend_method", ""), getattr(mat, "shadow_method", ""), bool(mat.use_backface_culling), tuple(nodes_sig), tuple(links_sig))
    return hashlib.sha256(repr(extra).encode("utf-8")).hexdigest()


def _remap_image_in_nt(nt: Any, remap: dict[Any, Any], visited: set[int], locked_mat: bool = False) -> int:
    if nt is None or locked_mat:
        return 0
    pt = nt.as_pointer()
    if pt in visited:
        return 0
    visited.add(pt)
    changed = 0
    for nd in nt.nodes:
        if nd.type == "TEX_IMAGE" and getattr(nd, "image", None) in remap:
            nd.image = remap[nd.image]
            changed += 1
        elif nd.type == "GROUP" and getattr(nd, "node_tree", None) is not None:
            changed += _remap_image_in_nt(nd.node_tree, remap, visited, False)
    return changed


def _surgical_image_rule(name: str) -> dict[str, Any]:
    """Reglas quirurgicas exactas Fase 1.2 para anomalias conocidas."""
    nl = name.lower()
    if nl == "asphalt_02_disp_4k.exr":
        return {"force_max_dim": 2048, "force_mode": "L", "force_fmt": "PNG"}
    if nl == "asphalt_02_nor_gl_4k.jpg":
        return {"force_recompress_jpg_q92_444": True}
    if any(k in nl for k in ("grass_medium_01_nor_gl", "grass_bermuda_01_nor_gl", "grass_medium_02_nor_gl")):
        return {"force_max_dim": 1024, "force_mode": "RGB", "force_fmt": "PNG"}
    if any(
        k in nl
        for k in (
            "grass_medium_01_rough", "grass_medium_01_alpha",
            "grass_bermuda_01_rough", "grass_bermuda_01_alpha",
            "grass_medium_02_rough", "grass_medium_02_alpha",
        )
    ):
        return {"force_max_dim": 1024, "force_mode": "L", "force_fmt": "PNG"}
    if "woodfineveneeroaklarge001_nrm16_4k" in nl:
        return {"force_max_dim": 1024, "force_mode": "RGB", "force_fmt": "PNG"}
    if "videophone_material_" in nl:
        return {"force_max_dim": 512}
    return {}


def run_blender_worker(args: argparse.Namespace) -> int:
    import bpy  # type: ignore
    import numpy as np  # type: ignore
    from mathutils import Vector  # type: ignore

    t0 = time.time()
    in_path = Path(args.input).resolve()
    out_path = Path(args.output).resolve()
    rep_path = Path(args.report_json).resolve()
    if in_path == out_path:
        raise RuntimeError("Seguridad: prohibido sobrescribir --input.")
    if out_path.name in DEFAULT_PROTECTED_BLENDS or out_path.name == "10_MAESTRO_REALISMO_L4.blend":
        raise RuntimeError(f"Seguridad: {out_path.name} es un maestro inmutable.")

    ver = bpy.app.version
    if (ver[0], ver[1]) != (3, 6):
        raise RuntimeError(f"Se requiere Blender 3.6.x LTS para guardar, detectado {ver}")

    print(f"[sanear_l8] Blender {bpy.app.version_string} | Abriendo {in_path.name}...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(in_path))
    scene = bpy.context.scene
    bpy.context.view_layer.update()

    # Snapshots de integridad pre-proceso
    fp_before = _facade_fingerprint(bpy)
    locked_before = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    iuac_root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    pistas_obj = bpy.data.objects.get("SVBC_Pistas_15_33_y_02_20")
    mw_iuac_before = _mat_matrix_flat(iuac_root)
    mw_pistas_before = _mat_matrix_flat(pistas_obj)
    twr_real = bpy.data.collections.get("M2_Sim_Estado_REAL")
    twr_sim = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
    twr_before = {
        "REAL_hr": bool(twr_real.hide_render) if twr_real else None,
        "REAL_hv": bool(twr_real.hide_viewport) if twr_real else None,
        "SIM_hr": bool(twr_sim.hide_render) if twr_sim else None,
        "SIM_hv": bool(twr_sim.hide_viewport) if twr_sim else None,
    }
    imgs_before_count = sum(1 for im in bpy.data.images if im.name not in ("Render Result", "Viewer Node"))

    # 1. Organizar sectores SEC_01..SEC_09 + View Layers (reubica _Tpl_Bosque_* en SEC_09 y corrige SEC_05)
    sec_mod = _load_sectores_module()
    org_mod = _load_org_module()
    cfg = sec_mod.obtener_sectores()
    org_stats = org_mod._organize_collections(scene, cfg)
    vl_stats = org_mod._configure_view_layers(scene, sec_mod, cfg, None)
    bpy.context.view_layer.update()
    print(f"[sanear_l8] Sectores y View Layers actualizados: moved={org_stats['moved_count']} vls={len(scene.view_layers)}", flush=True)

    # 2. Purga segura por alcanzabilidad real (directos + M2_Sim_Estado_SIMULADOR + instance_collection + GN)
    seeds: set[Any] = set()
    vl_master = scene.view_layers.get("ViewLayer") or scene.view_layers[0]
    for o in scene.objects:
        if not o.hide_render:
            seeds.add(o)
    if twr_sim is not None:
        for o in twr_sim.all_objects:
            seeds.add(o)
    # Incluir colecciones de plantillas referenciadas y camaras
    for o in bpy.data.objects:
        if o.type == "CAMERA":
            seeds.add(o)
    reach_objs = _expand_reachable_objects(bpy, seeds)

    reach_mats: set[str] = set()
    for o in reach_objs:
        if o.type == "MESH":
            for sl in o.material_slots:
                if sl.material is not None:
                    reach_mats.add(sl.material.name)
    reach_mats.update(LOCKED_MATERIALS)

    reach_imgs: set[str] = set()
    norm_imgs: set[str] = set()
    alpha_imgs: set[str] = set()
    sep_color_imgs: set[str] = set()
    locked_imgs: set[str] = set()
    for mn in reach_mats:
        mat = bpy.data.materials.get(mn)
        if mat and mat.use_nodes and mat.node_tree:
            mi: set[str] = set()
            _collect_node_tree_img_usage(mat.node_tree, mi, norm_imgs, alpha_imgs, set(), sep_color_imgs)
            reach_imgs.update(mi)
            if mn in LOCKED_MATERIALS:
                locked_imgs.update(mi)
    world_imgs: set[str] = set()
    if scene.world and scene.world.use_nodes and scene.world.node_tree:
        _collect_node_tree_img_usage(scene.world.node_tree, world_imgs, norm_imgs, alpha_imgs, set(), sep_color_imgs)
    reach_imgs.update(world_imgs)

    # Desvincular materiales inalcanzables y purgar imagenes muertas
    unlinked_dead_mats = 0
    for mat in list(bpy.data.materials):
        if mat.name not in reach_mats and mat.users == 0:
            bpy.data.materials.remove(mat)
            unlinked_dead_mats += 1
    purged_unreachable_imgs: list[str] = []
    for im in list(bpy.data.images):
        if im.name in ("Render Result", "Viewer Node") or im.type == "RENDER_RESULT":
            continue
        if im.name not in reach_imgs:
            # Desvincular en materiales no alcanzables antes de borrar
            for mat in bpy.data.materials:
                if mat.name in reach_mats or not mat.use_nodes or not mat.node_tree:
                    continue
                for nd in mat.node_tree.nodes:
                    if nd.type == "TEX_IMAGE" and nd.image == im:
                        nd.image = None
            if im.users == 0:
                purged_unreachable_imgs.append(im.name)
                bpy.data.images.remove(im)
    for _ in range(3):
        try:
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            break
    # Recalcular imagenes alcanzables despues de purga
    print(f"[sanear_l8] Purga alcanzabilidad: unreachable_imgs_removed={len(purged_unreachable_imgs)} dead_mats={unlinked_dead_mats}", flush=True)

    # Mapa image -> materiales y max diagonal (solo sobre objetos MESH alcanzables)
    img_to_mats: dict[str, set[str]] = defaultdict(set)
    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.node_tree:
            continue
        mi = set()
        _collect_node_tree_img_usage(mat.node_tree, mi, norm_imgs, alpha_imgs, set(), sep_color_imgs)
        for inm in mi:
            img_to_mats[inm].add(mat.name)

    mat_max_diag: dict[str, float] = {}
    for o in reach_objs:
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
            mn = sl.material.name
            if diag > mat_max_diag.get(mn, -1.0):
                mat_max_diag[mn] = diag

    # 3. Conversion quirurgica HDRI -> EXR 16-bit Half-Float ZIP + extraccion de EXR/PNG16 no-HDRI
    hdri_stats: list[dict[str, Any]] = []
    replaced_count = 0
    dedup_removed: list[str] = []
    error_items: list[dict[str, Any]] = []
    small_prop_downscaled: list[str] = []

    with tempfile.TemporaryDirectory(prefix="iuac_l8_sanear_") as tmp_str:
        tmp_dir = Path(tmp_str)
        in_dir = tmp_dir / "in"
        out_dir = tmp_dir / "out"
        in_dir.mkdir()
        out_dir.mkdir()

        # 3A. HDRIs World -> EXR 16-bit Half-Float ZIP
        tmp_scene = bpy.data.scenes.new("_iuac_l8_hdri_tmp")
        try:
            vt_items = [e.identifier for e in tmp_scene.view_settings.bl_rna.properties["view_transform"].enum_items]
            tmp_scene.view_settings.view_transform = "Raw" if "Raw" in vt_items else "Standard"
            tmp_scene.view_settings.look = "None"
            tmp_scene.view_settings.exposure = 0.0
            tmp_scene.view_settings.gamma = 1.0
            tmp_scene.view_settings.use_curve_mapping = False
            for idx, im in enumerate(list(bpy.data.images)):
                if im.name not in world_imgs or im.packed_file is None:
                    continue
                raw = bytes(im.packed_file.data)
                if detect_magic(raw[:16]) != "EXR":
                    continue
                orig_sz = len(raw)
                orig_cs = im.colorspace_settings.name
                arr = np.empty(len(im.pixels), dtype=np.float32)
                im.pixels.foreach_get(arr)
                pix = arr.reshape((-1, max(1, im.channels)))[:, :3]
                orig_max = float(np.nanmax(pix))
                orig_max_f16_cap = min(orig_max, 65504.0)
                orig_mean = float(np.nanmean(pix))
                orig_p9999 = float(np.percentile(pix, 99.99))
                imset = tmp_scene.render.image_settings
                imset.file_format = "OPEN_EXR"
                imset.color_depth = "16"
                imset.color_mode = "RGB"
                imset.exr_codec = "ZIP"
                out_exr = out_dir / f"hdri16_zip_{idx:02d}_{sanitize_stem(im.name)}.exr"
                im.save_render(str(out_exr), scene=tmp_scene)
                if not out_exr.is_file():
                    continue
                new_sz = out_exr.stat().st_size
                rel = bpy.data.images.load(str(out_exr))
                rarr = np.empty(len(rel.pixels), dtype=np.float32)
                rel.pixels.foreach_get(rarr)
                rpix = rarr.reshape((-1, max(1, rel.channels)))[:, :3]
                rel_max = float(np.nanmax(rpix))
                rel_mean = float(np.nanmean(rpix))
                rel_p9999 = float(np.percentile(rpix, 99.99))
                bpy.data.images.remove(rel)
                ratio_peak_f16 = rel_max / max(1e-6, orig_max_f16_cap)
                ratio_p9999 = rel_p9999 / max(1e-6, orig_p9999)
                ratio_mean = abs(rel_mean - orig_mean) / max(1e-6, abs(orig_mean))
                if ratio_peak_f16 >= 0.99 and ratio_p9999 >= 0.99 and ratio_mean < 0.01:
                    im.unpack(method="REMOVE")
                    im.source = "FILE"
                    im.filepath = str(out_exr)
                    im.filepath_raw = str(out_exr)
                    im.reload()
                    im.colorspace_settings.name = orig_cs
                    im.pack()
                    im.filepath = f"//{sanitize_stem(im.name)}.exr"
                    im.filepath_raw = im.filepath
                    im["iuac_l8_exr16_zip"] = True
                    hdri_stats.append({
                        "name": im.name,
                        "orig_mb": round(orig_sz / 1048576.0, 2),
                        "new_mb": round(new_sz / 1048576.0, 2),
                        "orig_max": round(orig_max, 2),
                        "new_max": round(rel_max, 2),
                        "peak_ratio_vs_f16_cap": round(ratio_peak_f16, 5),
                        "p9999_ratio": round(ratio_p9999, 5),
                        "mean_rel_diff": round(ratio_mean, 5),
                    })
                    print(
                        f"[sanear_l8] HDRI ZIP16: {im.name} {orig_sz/1048576:.2f} -> {new_sz/1048576:.2f} MB "
                        f"(f16_peak={ratio_peak_f16:.4f} p9999={ratio_p9999:.4f} mean_d={ratio_mean:.5f})",
                        flush=True,
                    )
                else:
                    raise RuntimeError(
                        f"HDRI half16 ZIP perdio precision solar en {im.name}: "
                        f"peak_f16={ratio_peak_f16:.4f} p9999={ratio_p9999:.4f} mean_d={ratio_mean:.5f}"
                    )
        finally:
            bpy.data.scenes.remove(tmp_scene)

        # 3B. Preparar manifiesto para Pillow worker (EXRs no-HDRI y PNG16 extraidos via Blender float32 -> uint8 NPY)
        manifest_items: list[dict[str, Any]] = []
        idx_to_img: dict[int, Any] = {}
        for idx, im in enumerate(list(bpy.data.images)):
            if im.name in ("Render Result", "Viewer Node") or im.type == "RENDER_RESULT" or im.name in world_imgs:
                continue
            if im.source not in ("FILE", "GENERATED") or im.packed_file is None:
                continue
            raw = bytes(im.packed_file.data)
            magic = detect_magic(raw[:16])
            png16 = is_png16(raw[:32])
            if magic == "HDR":
                continue

            mats = img_to_mats.get(im.name, set())
            diags = [mat_max_diag[mn] for mn in mats if mn in mat_max_diag]
            max_diag = max(diags) if diags else 999.0
            is_norm = (im.name in norm_imgs) or bool(NORMAL_NAME_RE.search(im.name))
            is_orm = (
                bool(ORM_NAME_RE.search(im.name))
                or ("metallic" in im.name.lower() and "rough" in im.name.lower())
                or (im.name in sep_color_imgs)
            )
            orig_cs = im.colorspace_settings.name
            orig_fn = (im.filepath or im.name).replace("\\", "/").rsplit("/", 1)[-1] or im.name
            stem = sanitize_stem(im.name or orig_fn)

            rule = _surgical_image_rule(im.name)
            force_max_dim = int(rule.get("force_max_dim", 0))
            force_mode = str(rule.get("force_mode", ""))
            force_fmt = str(rule.get("force_fmt", ""))
            force_q92_444 = bool(rule.get("force_recompress_jpg_q92_444", False))

            # Props pequenos (< 1.5 m) con textura >= 2048 px (salvo readable/logos/pantallas)
            if not is_readable_image(im.name, im.filepath) and diags and max_diag < 1.5:
                if force_max_dim == 0 or force_max_dim > 512:
                    if max(im.size[0], im.size[1]) >= 2048 or "videophone_material_" in im.name.lower():
                        force_max_dim = 512
                        small_prop_downscaled.append(im.name)

            # Extraer EXRs no-HDRI y PNG 16-bit via Blender (evita bugs de Pillow con 16-bit RGB / EXR)
            is_npy = False
            if magic == "EXR" or png16 or magic == "TIFF":
                sw, sh = int(im.size[0]), int(im.size[1])
                ch = max(1, int(im.channels))
                if sw > 0 and sh > 0:
                    arr = np.empty(sw * sh * ch, dtype=np.float32)
                    im.pixels.foreach_get(arr)
                    pix = arr.reshape((sh, sw, ch))[::-1]  # flip Y a top-to-bottom
                    if orig_cs == "sRGB":
                        # Blender im.pixels devuelve linear para sRGB; aplicar OETF sRGB al bajar a 8-bit sRGB
                        rgb = np.clip(pix[:, :, :3], 0.0, 1.0)
                        srgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * (np.power(rgb, 1.0 / 2.4)) - 0.055)
                        out_arr = np.clip(srgb * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
                        if ch >= 4 and im.name in alpha_imgs:
                            a8 = np.clip(pix[:, :, 3:4] * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
                            out_arr = np.concatenate([out_arr, a8], axis=2)
                    else:
                        out_arr = np.clip(pix * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
                    if not force_mode:
                        if is_norm:
                            force_mode = "RGB"
                        elif orig_cs != "sRGB" and not is_orm and im.name not in alpha_imgs:
                            force_mode = "L"
                        elif orig_cs != "sRGB" and "alpha" in im.name.lower():
                            force_mode = "L"
                    if not force_fmt:
                        force_fmt = "PNG"
                    in_path_i = in_dir / f"ex_{idx:04d}.npy"
                    np.save(str(in_path_i), out_arr)
                    is_npy = True
                else:
                    in_path_i = in_dir / f"in_{idx:04d}.bin"
                    in_path_i.write_bytes(raw)
            else:
                in_path_i = in_dir / f"in_{idx:04d}.bin"
                in_path_i.write_bytes(raw)

            manifest_items.append({
                "idx": idx,
                "name": im.name,
                "orig_filename": orig_fn,
                "stem": stem,
                "in_path": str(in_path_i),
                "out_dir": str(out_dir),
                "magic": magic,
                "colorspace": orig_cs,
                "orig_size": len(raw),
                "is_normal": is_norm,
                "is_orm": is_orm,
                "alpha_linked": im.name in alpha_imgs,
                "force_max_dim": force_max_dim,
                "force_mode": force_mode,
                "force_fmt": force_fmt,
                "force_recompress_jpg_q92_444": force_q92_444,
                "is_npy": is_npy,
            })
            idx_to_img[idx] = im

        man_p = tmp_dir / "manifest.json"
        res_p = tmp_dir / "results.json"
        man_p.write_text(json.dumps({"items": manifest_items}, ensure_ascii=False), encoding="utf-8")

        py_sys = args.python_sys or shutil.which("python") or shutil.which("python3")
        subprocess.run(
            [py_sys, str(Path(__file__).resolve()), "--pillow-worker", "--manifest", str(man_p), "--results", str(res_p), "--workers", str(args.workers)],
            check=True,
        )
        results = json.loads(res_p.read_text(encoding="utf-8"))["results"]
        results.sort(
            key=lambda r: (
                0 if r["name"] in locked_imgs else 1,
                1 if SUFFIX_NUM_RE.search(r["name"]) else 0,
                len(r["name"]),
                r["name"],
            )
        )

        canonical_by_key: dict[tuple[str, str], Any] = {}
        remap: dict[Any, Any] = {}
        converted_to_l_count = 0
        for r in results:
            im = idx_to_img[r["idx"]]
            cs = r["colorspace"]
            if r["error"]:
                error_items.append({"name": r["name"], "error": r["error"]})
            if r["changed"]:
                opt_p = Path(r["out_path"])
                try:
                    if im.packed_file:
                        im.unpack(method="REMOVE")
                    im.source = "FILE"
                    im.filepath = str(opt_p)
                    im.filepath_raw = str(opt_p)
                    im.reload()
                    im.colorspace_settings.name = cs
                    im.pack()
                    im.filepath = f"//{r['out_name']}"
                    im.filepath_raw = im.filepath
                    if not im.packed_file or len(im.packed_file.data) == 0:
                        raise RuntimeError("packed_file vacio tras reload")
                    replaced_count += 1
                    if r["new_mode"] == "L":
                        converted_to_l_count += 1
                except Exception as exc:
                    error_items.append({"name": r["name"], "error": f"reload: {exc}"})
                    continue

            # Deduplicacion por (pixel_sha256, colorspace), protegiendo datablocks de LOCKED_MATERIALS
            if r["pixel_sha256"] and im.name not in locked_imgs:
                key = (r["pixel_sha256"], cs)
                if key in canonical_by_key:
                    remap[im] = canonical_by_key[key]
                else:
                    canonical_by_key[key] = im
            elif r["pixel_sha256"]:
                canonical_by_key[(r["pixel_sha256"], cs)] = im

        # Remapear duplicados (nunca dentro de LOCKED_MATERIALS)
        visited_nt: set[int] = set()
        for mat in bpy.data.materials:
            if mat.use_nodes:
                _remap_image_in_nt(mat.node_tree, remap, visited_nt, locked_mat=(mat.name in LOCKED_MATERIALS))
        for w in bpy.data.worlds:
            if w.use_nodes:
                _remap_image_in_nt(w.node_tree, remap, visited_nt, False)
        for ng in bpy.data.node_groups:
            _remap_image_in_nt(ng, remap, visited_nt, False)
        for dup_im in list(remap.keys()):
            if dup_im.users == 0:
                dedup_removed.append(dup_im.name)
                bpy.data.images.remove(dup_im)

    # 4. Deduplicar materiales exactos NO bloqueados
    mat_groups: dict[str, list[Any]] = defaultdict(list)
    for mat in list(bpy.data.materials):
        sig = _material_exact_signature_no_locked(mat)
        if sig is not None:
            mat_groups[sig].append(mat)
    mats_deduped = 0
    for grp in mat_groups.values():
        if len(grp) < 2:
            continue
        grp.sort(key=lambda m: (1 if SUFFIX_NUM_RE.search(m.name) else 0, len(m.name), m.name))
        canon = grp[0]
        for dup in grp[1:]:
            dup.user_remap(canon)
            if dup.users == 0:
                bpy.data.materials.remove(dup)
                mats_deduped += 1

    # 5. Purga final + SUBSURF <= 1 + pack_all + defaults seguros de alta calidad
    for _ in range(3):
        try:
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            break

    subsurf_clamped: list[dict[str, Any]] = []
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        for mod in o.modifiers:
            if mod.type == "SUBSURF" and (int(mod.render_levels) > 1 or int(mod.levels) > 1):
                subsurf_clamped.append({
                    "obj": o.name, "mod": mod.name,
                    "before": [int(mod.levels), int(mod.render_levels)],
                })
                mod.render_levels = min(1, int(mod.render_levels))
                mod.levels = min(1, int(mod.levels))

    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass

    scene.render.engine = "CYCLES"
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = 0
    scene.render.simplify_subdivision_render = 0
    scene.render.use_persistent_data = False
    scene.cycles.samples = 128
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.010
    if hasattr(scene.cycles, "adaptive_min_samples"):
        scene.cycles.adaptive_min_samples = 32
    scene.cycles.sample_clamp_direct = 0.0
    scene.cycles.sample_clamp_indirect = 10.0
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    if hasattr(scene.cycles, "denoising_prefilter"):
        scene.cycles.denoising_prefilter = "ACCURATE"
    if hasattr(scene.cycles, "denoising_use_gpu"):
        scene.cycles.denoising_use_gpu = True

    # 6. Aserciones post-proceso obligatorias (abortar sin guardar si falla cualquiera)
    fp_after = _facade_fingerprint(bpy)
    facade_intact = fp_before == fp_after
    locked_after = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = {nm: {"before": locked_before[nm], "after": locked_after[nm]} for nm in LOCKED_MATERIALS if locked_before[nm] != locked_after[nm]}
    locked_intact = len(locked_diffs) == 0

    mw_iuac_after = _mat_matrix_flat(iuac_root)
    mw_pistas_after = _mat_matrix_flat(pistas_obj)
    d_iuac = max((abs(a - b) for a, b in zip(mw_iuac_before or [], mw_iuac_after or [])), default=0.0)
    d_pistas = max((abs(a - b) for a, b in zip(mw_pistas_before or [], mw_pistas_after or [])), default=0.0)
    max_mat_delta = max(d_iuac, d_pistas)

    twr_after = {
        "REAL_hr": bool(twr_real.hide_render) if twr_real else None,
        "REAL_hv": bool(twr_real.hide_viewport) if twr_real else None,
        "SIM_hr": bool(twr_sim.hide_render) if twr_sim else None,
        "SIM_hv": bool(twr_sim.hide_viewport) if twr_sim else None,
    }
    twr_intact = twr_before == twr_after
    unpacked_after = [
        im.name for im in bpy.data.images
        if im.name not in ("Render Result", "Viewer Node") and im.source == "FILE" and im.packed_file is None
    ]
    diag = sec_mod.diagnosticar_sectores(scene)
    respaldo_col = bpy.data.collections.get("07_Respaldo_Interior_Temporal")
    respaldo_vis_count = sum(1 for o in respaldo_col.all_objects if not o.hide_render) if respaldo_col else 0
    isla_z = {
        o.name: round(max((o.matrix_world @ Vector(c)).z for c in o.bound_box), 4)
        for o in bpy.data.objects
        if o.name.startswith("Isla_Central_Cesped") and o.type == "MESH"
    }
    baer_mat = bpy.data.materials.get("Ext_Acera_Concreto_Losas_BAER_1022")
    baer_map_ok = bool(baer_mat and baer_mat.use_nodes and baer_mat.node_tree.nodes.get("BAER_Losas_Brick_Map_1022"))

    assert facade_intact, f"FACADE_MODIFIED: {fp_before} != {fp_after}"
    assert locked_intact, f"LOCKED_MATERIALS_MODIFIED: {json.dumps(locked_diffs)}"
    assert max_mat_delta < 1e-6, f"ANCHOR_MOVED: max_delta={max_mat_delta}"
    assert twr_intact, f"TWR_DUAL_MODIFIED: {twr_before} != {twr_after}"
    assert len(unpacked_after) == 0, f"UNPACKED_IMAGES: {unpacked_after[:20]}"
    assert diag["todos_interiores_sin_sec05"], f"SEC05_LEAK: {diag['sec05_excluido_en_interiores']}"
    assert diag["view_layers"]["VL_Interior_APP"]["sec05_active_children"] == 0
    assert diag["respaldo_interior_estado"].get("VL_Exterior_Aereo_50km") is True
    assert diag["respaldo_interior_estado"].get("VL_Exterior_Cercano_Fachada") is True
    assert diag["respaldo_interior_estado"].get("VL_Interior_APP") is False
    assert respaldo_vis_count == 143, f"RESPALDO_COUNT: {respaldo_vis_count}"
    assert all(abs(z - 0.1400) < 0.005 for z in isla_z.values()), f"ISLA_Z_BAD: {isla_z}"
    assert baer_map_ok, "BAER_Losas_Brick_Map_1022 missing!"

    # Guardar atomicamente con zstd via safe_save_blend
    saved = safe_save_blend(bpy, out_path, protected_paths=[in_path], compress=True)
    out_mb = round(saved.stat().st_size / 1048576.0, 2)
    imgs_after_count = sum(1 for im in bpy.data.images if im.name not in ("Render Result", "Viewer Node"))

    report = {
        "input_blend": str(in_path),
        "output_blend": str(saved),
        "output_mb": out_mb,
        "output_md5": _md5_file(saved),
        "blender_version": bpy.app.version_string,
        "elapsed_s": round(time.time() - t0, 2),
        "images_before": imgs_before_count,
        "images_after": imgs_after_count,
        "unreachable_imgs_purged_count": len(purged_unreachable_imgs),
        "unreachable_imgs_purged": purged_unreachable_imgs,
        "dead_mats_removed": unlinked_dead_mats,
        "hdri_conversions": hdri_stats,
        "images_replaced_count": replaced_count,
        "images_converted_to_L": converted_to_l_count,
        "images_dedup_removed_count": len(dedup_removed),
        "small_prop_downscaled": small_prop_downscaled,
        "materials_deduped": mats_deduped,
        "subsurf_clamped": subsurf_clamped,
        "errors_count": len(error_items),
        "errors_sample": error_items[:30],
        "integrity": {
            "facade_intact": facade_intact,
            "locked_mats_intact": locked_intact,
            "max_matrix_delta": max_mat_delta,
            "twr_dual_preserved": twr_intact,
            "unpacked_images": len(unpacked_after),
            "respaldo_visible_objs": respaldo_vis_count,
            "isla_central_cesped_max_z": isla_z,
            "baer_1022_map_ok": baer_map_ok,
        },
        "organizacion": org_stats,
        "sectores_diagnostico": diag,
    }
    rep_path.parent.mkdir(parents=True, exist_ok=True)
    rep_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[sanear_l8] OK -> {saved.name} ({out_mb} MB) | imgs {imgs_before_count}->{imgs_after_count} | "
        f"purged={len(purged_unreachable_imgs)} replaced={replaced_count} L={converted_to_l_count} "
        f"dedup_img={len(dedup_removed)} dedup_mat={mats_deduped} subsurf={len(subsurf_clamped)} "
        f"errs={len(error_items)} | elapsed={report['elapsed_s']}s",
        flush=True,
    )
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_path = Path(args.input).resolve()
    out_path = Path(args.output).resolve()
    rep_path = Path(args.report_json).resolve()
    if not in_path.is_file():
        print(f"[ERROR] No existe --input: {in_path}", file=sys.stderr)
        return 1
    if in_path == out_path:
        print("[ERROR] Seguridad: --output no puede ser --input.", file=sys.stderr)
        return 1
    blender_bin = resolve_blender_bin(args.blender or None, version="3.6")
    if not blender_bin.is_file():
        print(f"[ERROR] No se encontro Blender 3.6 en: {blender_bin}", file=sys.stderr)
        return 1
    cmd = [
        str(blender_bin), "-b", "--factory-startup",
        "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()),
        "--", "--blender-worker",
        "--input", str(in_path),
        "--output", str(out_path),
        "--report-json", str(rep_path),
        "--python-sys", sys.executable,
        "--workers", str(args.workers),
    ]
    print(f"[sanear_l8] Lanzando Blender 3.6.23: {in_path.name} -> {out_path.name}", flush=True)
    return subprocess.run(cmd).returncode


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="Saneamiento profundo de memoria T4 L8.")
    ap.add_argument("--blender-worker", action="store_true")
    ap.add_argument("--pillow-worker", action="store_true")
    ap.add_argument("--input", default="")
    ap.add_argument("--output", default="")
    ap.add_argument("--report-json", default="")
    ap.add_argument("--blender", default="")
    ap.add_argument("--python-sys", default="")
    ap.add_argument("--manifest", default="")
    ap.add_argument("--results", default="")
    ap.add_argument("--workers", type=int, default=4)
    return ap.parse_args(argv)


if __name__ == "__main__":
    parsed = parse_args(sys.argv)
    if parsed.pillow_worker:
        raise SystemExit(run_pillow_worker(Path(parsed.manifest), Path(parsed.results), parsed.workers))
    if parsed.blender_worker or ("bpy" in sys.modules):
        raise SystemExit(run_blender_worker(parsed))
    if not parsed.input or not parsed.output or not parsed.report_json:
        raise SystemExit("Uso: python scripts/realismo/sanear_memoria_t4_l8.py --input <in> --output <out> --report-json <json>")
    raise SystemExit(run_controller(parsed))
