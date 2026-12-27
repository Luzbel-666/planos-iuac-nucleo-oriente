"""
scripts/video/preparar_escena_video.py

Optimiza de forma no destructiva la escena maestra SVBC + IUAC para producción
de video en Google Colab T4 (12.7 GB RAM), reduciendo el `.blend` por debajo de
750 MB sin tocar el archivo fuente ni los HDRI `.exr`/`.hdr`.

Arquitectura:
  - Blender 3.6.23 LTS NO incluye Pillow (`PIL`), mientras que `python3` del
    sistema sí. Por ello, Blender vuelca los `packed_file.data` a un directorio
    temporal y delega el redimensionamiento/compresión en paralelo a un worker
    `python3 --pillow-worker <manifest.json>`.
  - Clasificación de Tiers estrictamente sobre basename (`img.name` y
    `Path(img.filepath).name`) con matching por tokens para palabras cortas
    (`sat`, `ppi`, `tma`, `aip`) evitando falsos positivos del path del repo.
  - Preserva `colorspace_settings.name`, guarda `sRGB` opaco en JPEG (q=85),
    `Non-Color`/alfa real en PNG (0 WebP), deduplica por `(sha256, colorspace)`
    y purga huérfanos.

Uso:
  $HOME/.local/bin/blender -b --python-exit-code 1 \
      --python scripts/video/preparar_escena_video.py -- \
      --input escenas/trabajo/00_realismo/09_MAESTRO_REALISMO.blend \
      --output escenas/trabajo/00_video_produccion/09_MAESTRO_VIDEO_T4.blend \
      --stats-json escenas/trabajo/00_video_produccion/09_maestro_video_stats.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Clasificación de Tiers (ESTRICTAMENTE por basename)
# ---------------------------------------------------------------------------
TIER_A_EXACT_TOKENS = {"sat", "ppi", "tma", "aip"}
TIER_A_SUBSTRINGS = (
    "ortho",
    "radar",
    "simulador",
    "proyeccion",
    "mural",
    "mapa",
    "logo",
    "iuac",
    "inac",
    "pizarra",
    "cartel",
    "senal",
    "letrero",
    "bandera",
    "seniat",
    "vccs",
    "awos",
    "pantalla",
    "screen",
    "satel",
)
TIER_B_SUBSTRINGS = (
    "grass",
    "ground",
    "asphalt",
    "pavement",
    "road",
    "concrete",
    "plaster",
    "tile",
    "floor",
    "wall",
    "brick",
    "wood",
    "terrazzo",
    "marmol",
    "granito",
    "techo",
    "cielo",
    "cancha",
    "fiba",
    "estuco",
    "fachada",
)

TIER_MAX_DIM = {
    "TIER_A_2048": 2048,
    "TIER_B_1024": 1024,
    "TIER_C_512": 512,
}


def detect_magic_format(data: bytes) -> str:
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
    if data.startswith(b"DDS "):
        return "DDS"
    return "OTHER"


def basename_from_blender_path(path_str: str) -> str:
    if not path_str:
        return ""
    norm = path_str.replace("\\", "/")
    return norm.rsplit("/", 1)[-1]


def classify_image(name: str, filepath: str, magic_fmt: str) -> tuple[str, int]:
    """Clasifica usando solo el basename (sin carpetas padre como planos-iuac)."""
    fp_base = basename_from_blender_path(filepath)
    base_lower = f"{name} {fp_base}".lower()
    if (
        magic_fmt in ("EXR", "HDR")
        or re.search(r"\.(exr|hdr)(\.\d+)?$", name.lower())
        or re.search(r"\.(exr|hdr)(\.\d+)?$", fp_base.lower())
    ):
        return "EXR_HDR", 0

    tokens = {t for t in re.split(r"[^a-z0-9]+", base_lower) if t}
    if (tokens & TIER_A_EXACT_TOKENS) or any(sub in base_lower for sub in TIER_A_SUBSTRINGS):
        return "TIER_A_2048", 2048
    if any(sub in base_lower for sub in TIER_B_SUBSTRINGS):
        return "TIER_B_1024", 1024
    return "TIER_C_512", 512


def sanitize_stem(name: str) -> str:
    stem = re.sub(r"\.(png|jpe?g|webp|tiff?|bmp|tga|exr|hdr)(\.\d+)?$", "", name, flags=re.I)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._")
    return stem[:80] or "tex"


# ---------------------------------------------------------------------------
# Worker Pillow (ejecutado con `python3` del sistema, fuera de Blender RAM)
# ---------------------------------------------------------------------------
def _process_one_image(item: dict[str, Any]) -> dict[str, Any]:
    from PIL import Image, ImageFile

    ImageFile.LOAD_TRUNCATED_IMAGES = True
    Image.MAX_IMAGE_PIXELS = None

    idx = item["idx"]
    in_path = Path(item["in_path"])
    out_dir = Path(item["out_dir"])
    orig_bytes = in_path.read_bytes()
    orig_size = len(orig_bytes)
    orig_sha = hashlib.sha256(orig_bytes).hexdigest()
    magic = item["magic_fmt"]
    tier = item["tier"]
    max_dim = int(item["max_dim"])
    cs = item["colorspace"]
    jpeg_quality = int(item.get("jpeg_quality", 85))
    stem = item["stem"]

    result = {
        "idx": idx,
        "name": item["name"],
        "tier": tier,
        "colorspace": cs,
        "orig_fmt": magic,
        "orig_size": orig_size,
        "orig_w": 0,
        "orig_h": 0,
        "new_w": 0,
        "new_h": 0,
        "new_fmt": magic,
        "new_size": orig_size,
        "sha256": orig_sha,
        "out_path": str(in_path),
        "out_name": item["orig_filename"],
        "changed": False,
        "resized": False,
        "has_alpha": False,
        "error": None,
    }

    if tier == "EXR_HDR" or max_dim <= 0:
        return result

    try:
        with Image.open(in_path) as im:
            im.load()
            w, h = im.size
            result["orig_w"] = w
            result["orig_h"] = h
            result["new_w"] = w
            result["new_h"] = h

            # Detectar alfa real antes de convertir
            has_alpha = False
            if im.mode in ("RGBA", "LA", "PA"):
                rgba_tmp = im.convert("RGBA")
                a_min, _ = rgba_tmp.getchannel("A").getextrema()
                has_alpha = a_min < 250
                im_work = rgba_tmp if has_alpha else rgba_tmp.convert("RGB")
            elif im.mode == "P" and "transparency" in im.info:
                rgba_tmp = im.convert("RGBA")
                a_min, _ = rgba_tmp.getchannel("A").getextrema()
                has_alpha = a_min < 250
                im_work = rgba_tmp if has_alpha else rgba_tmp.convert("RGB")
            elif im.mode in ("I;16", "I", "F"):
                # Mapas 16-bit/float (p. ej. roughness/displacement): preservar escala PNG
                im_work = im.copy()
            elif im.mode == "L":
                im_work = im.copy()
            elif im.mode != "RGB":
                im_work = im.convert("RGB")
            else:
                im_work = im.copy()

            result["has_alpha"] = has_alpha

            # Redimensionar solo si excede el máximo de su tier
            resized = False
            if max(w, h) > max_dim:
                if w >= h:
                    nw = max_dim
                    nh = max(1, int(round(h * (max_dim / float(w)))))
                else:
                    nh = max_dim
                    nw = max(1, int(round(w * (max_dim / float(h)))))
                im_work = im_work.resize((nw, nh), Image.Resampling.LANCZOS)
                result["new_w"] = nw
                result["new_h"] = nh
                resized = True
            result["resized"] = resized

            # Determinar formato destino: sRGB opaco -> JPEG; Non-Color / Linear / alfa -> PNG
            use_jpeg = (cs == "sRGB") and (not has_alpha) and im_work.mode not in ("I;16", "I", "F")
            if use_jpeg:
                if im_work.mode != "RGB":
                    im_work = im_work.convert("RGB")
                ext = ".jpg"
                target_fmt = "JPEG"
                out_path = out_dir / f"opt_{idx:04d}_{stem}{ext}"
                im_work.save(
                    out_path,
                    format="JPEG",
                    quality=jpeg_quality,
                    optimize=True,
                    progressive=False,
                )
            else:
                if im_work.mode == "RGB" and cs != "sRGB":
                    # Si todos los canales son idénticos en mapas lineales, L reduce peso sin pérdida
                    pass
                ext = ".png"
                target_fmt = "PNG"
                out_path = out_dir / f"opt_{idx:04d}_{stem}{ext}"
                im_work.save(
                    out_path,
                    format="PNG",
                    optimize=True,
                    compress_level=6,
                )

        new_bytes = out_path.read_bytes()
        new_size = len(new_bytes)
        force_replace = resized or (magic in ("WEBP", "TIFF", "DDS", "OTHER"))

        # Si NO se redimensionó ni se convirtió de formato no deseado, y pesa más, conservar original
        if (not force_replace) and new_size >= orig_size:
            out_path.unlink(missing_ok=True)
            result["new_w"] = w
            result["new_h"] = h
            return result

        # Si era JPEG opaco y se redimensionó pero JPEG quedó ligeramente mayor, conservar original solo si <= max_dim
        if (not force_replace) and (new_size == orig_size):
            out_path.unlink(missing_ok=True)
            return result

        result["out_path"] = str(out_path)
        result["out_name"] = f"{stem}{ext}"
        result["new_fmt"] = target_fmt
        result["new_size"] = new_size
        result["sha256"] = hashlib.sha256(new_bytes).hexdigest()
        result["changed"] = True
        return result
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        return result


def run_pillow_worker(manifest_path: Path, results_path: Path, workers: int) -> int:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = manifest["items"]
    results: list[dict[str, Any]] = [{} for _ in items]
    t0 = time.time()
    n_workers = max(1, min(workers, os.cpu_count() or 2))
    print(f"[pillow-worker] Procesando {len(items)} imágenes con {n_workers} procesos...")

    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        futs = {pool.submit(_process_one_image, it): pos for pos, it in enumerate(items)}
        done = 0
        for fut in as_completed(futs):
            pos = futs[fut]
            res = fut.result()
            results[pos] = res
            done += 1
            if done % 250 == 0 or done == len(items):
                print(f"[pillow-worker]   {done}/{len(items)} ({time.time() - t0:.1f}s)")

    results_path.write_text(json.dumps({"results": results}, ensure_ascii=False), encoding="utf-8")
    return 0


# ---------------------------------------------------------------------------
# Ejecución principal dentro de Blender 3.6.23 LTS
# ---------------------------------------------------------------------------
def _remap_image_in_node_tree(node_tree, remap: dict, visited: set[int]) -> int:
    if node_tree is None or id(node_tree) in visited:
        return 0
    visited.add(id(node_tree))
    changed = 0
    for node in node_tree.nodes:
        if node.type == "TEX_IMAGE" and getattr(node, "image", None) in remap:
            node.image = remap[node.image]
            changed += 1
        elif node.type == "GROUP" and getattr(node, "node_tree", None) is not None:
            changed += _remap_image_in_node_tree(node.node_tree, remap, visited)
    return changed


def _md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run_blender(args: argparse.Namespace) -> int:
    import bpy

    t_start = time.time()
    input_blend = Path(args.input).resolve()
    output_blend = Path(args.output).resolve()
    stats_json = Path(args.stats_json).resolve()
    output_blend.parent.mkdir(parents=True, exist_ok=True)
    stats_json.parent.mkdir(parents=True, exist_ok=True)

    ver = bpy.app.version
    print(f"[preparar_video] Blender {ver[0]}.{ver[1]}.{ver[2]} | Abriendo {input_blend}")
    if (ver[0], ver[1]) != (3, 6):
        raise RuntimeError(f"Se requiere Blender 3.6.23 LTS estricto, detectado {ver}")

    bpy.ops.wm.open_mainfile(filepath=str(input_blend))

    # Asegurar que cualquier imagen suelta se considere solo si está empaquetada
    candidates = []
    unpacked_initial = []
    for img in list(bpy.data.images):
        if img.name in ("Render Result", "Viewer Node"):
            continue
        if img.source not in ("FILE", "GENERATED"):
            continue
        if not img.packed_file:
            unpacked_initial.append(img.name)
            continue
        candidates.append(img)

    print(f"[preparar_video] Imágenes empaquetadas detectadas: {len(candidates)} (sin empaquetar: {len(unpacked_initial)})")

    with tempfile.TemporaryDirectory(prefix="iuac_vid_opt_") as tmp_str:
        tmp_dir = Path(tmp_str)
        in_dir = tmp_dir / "in"
        out_dir = tmp_dir / "out"
        in_dir.mkdir()
        out_dir.mkdir()

        manifest_items = []
        idx_to_img: dict[int, Any] = {}
        orig_tier_stats = defaultdict(lambda: {"count": 0, "orig_mb": 0.0, "new_mb": 0.0, "resized": 0, "errors": 0})
        orig_total_bytes = 0

        for idx, img in enumerate(candidates):
            raw = bytes(img.packed_file.data)
            orig_total_bytes += len(raw)
            magic = detect_magic_format(raw[:16])
            tier, max_dim = classify_image(img.name, img.filepath, magic)
            in_path = in_dir / f"in_{idx:04d}.bin"
            in_path.write_bytes(raw)
            orig_cs = img.colorspace_settings.name
            orig_fn = basename_from_blender_path(img.filepath) or img.name
            stem = sanitize_stem(img.name if img.name else orig_fn)

            manifest_items.append(
                {
                    "idx": idx,
                    "name": img.name,
                    "orig_filename": orig_fn,
                    "stem": stem,
                    "in_path": str(in_path),
                    "out_dir": str(out_dir),
                    "tier": tier,
                    "max_dim": max_dim,
                    "magic_fmt": magic,
                    "colorspace": orig_cs,
                    "jpeg_quality": args.jpeg_quality,
                }
            )
            idx_to_img[idx] = img

        manifest_path = tmp_dir / "manifest.json"
        results_path = tmp_dir / "results.json"
        manifest_path.write_text(json.dumps({"items": manifest_items}, ensure_ascii=False), encoding="utf-8")

        py_sys = shutil.which("python3") or "/usr/bin/python3"
        cmd = [
            py_sys,
            str(Path(__file__).resolve()),
            "--pillow-worker",
            str(manifest_path),
            "--results",
            str(results_path),
            "--workers",
            str(args.workers),
        ]
        print(f"[preparar_video] Lanzando Pillow worker: {' '.join(cmd)}")
        subprocess.run(cmd, check=True)

        results = json.loads(results_path.read_text(encoding="utf-8"))["results"]

        # Reemplazar buffers empaquetados + deduplicar por (sha256, colorspace)
        canonical_by_key: dict[tuple[str, str], Any] = {}
        remap: dict[Any, Any] = {}
        dedup_count = 0
        replaced_count = 0
        error_items: list[dict[str, Any]] = []
        new_unique_bytes = 0
        new_total_bytes_pre_dedup = 0

        for res in results:
            idx = res["idx"]
            img = idx_to_img[idx]
            tier = res["tier"]
            cs = res["colorspace"]
            st = orig_tier_stats[tier]
            st["count"] += 1
            st["orig_mb"] += res["orig_size"] / 1048576.0
            st["new_mb"] += res["new_size"] / 1048576.0
            if res["resized"]:
                st["resized"] += 1
            if res["error"]:
                st["errors"] += 1
                error_items.append({"name": res["name"], "error": res["error"]})
            new_total_bytes_pre_dedup += res["new_size"]

            key = (res["sha256"], cs)
            if key in canonical_by_key:
                remap[img] = canonical_by_key[key]
                dedup_count += 1
                continue

            canonical_by_key[key] = img
            new_unique_bytes += res["new_size"]

            if res["changed"]:
                opt_path = Path(res["out_path"])
                try:
                    # Remover empaquetado previo y recargar limpio desde opt_path
                    if img.packed_file:
                        img.unpack(method="REMOVE")
                    if img.source != "FILE":
                        img.source = "FILE"
                    img.filepath = str(opt_path)
                    img.filepath_raw = str(opt_path)
                    img.reload()
                    img.colorspace_settings.name = cs
                    img.pack()
                    # Actualizar referencia nominal (sin depender del tmp dir)
                    img.filepath = f"//{res['out_name']}"
                    img.filepath_raw = f"//{res['out_name']}"
                    # Verificar integridad del packed_file
                    if not img.packed_file or len(img.packed_file.data) == 0:
                        raise RuntimeError("packed_file vacío tras recarga")
                    replaced_count += 1
                except Exception as exc:
                    error_items.append({"name": img.name, "error": f"Blender reload: {exc}"})
                    # Fallback de seguridad: recargar original
                    in_path = Path(manifest_items[idx]["in_path"])
                    img.source = "FILE"
                    img.filepath = str(in_path)
                    img.filepath_raw = str(in_path)
                    img.reload()
                    img.colorspace_settings.name = cs
                    img.pack()

        # Reapuntar todas las referencias a imágenes deduplicadas
        visited_trees: set[int] = set()
        remapped_nodes = 0
        for mat in bpy.data.materials:
            if mat.use_nodes:
                remapped_nodes += _remap_image_in_node_tree(mat.node_tree, remap, visited_trees)
        for world in bpy.data.worlds:
            if world.use_nodes:
                remapped_nodes += _remap_image_in_node_tree(world.node_tree, remap, visited_trees)
        for ng in bpy.data.node_groups:
            remapped_nodes += _remap_image_in_node_tree(ng, remap, visited_trees)
        remapped_tex = 0
        for tex in bpy.data.textures:
            if getattr(tex, "image", None) in remap:
                tex.image = remap[tex.image]
                remapped_tex += 1

        # Eliminar imágenes duplicadas ahora sin uso
        removed_dups = 0
        for dup_img in list(remap.keys()):
            if dup_img.users == 0:
                bpy.data.images.remove(dup_img)
                removed_dups += 1

        print(
            f"[preparar_video] Reemplazadas={replaced_count} | Deduplicadas={dedup_count} "
            f"(removidas={removed_dups}, nodos={remapped_nodes}, tex={remapped_tex}) | Errores={len(error_items)}"
        )

    # Purgar huérfanos en varias pasadas
    purged_passes = []
    for _ in range(4):
        try:
            bpy.ops.outliner.orphans_purge(
                do_local_ids=True, do_linked_ids=True, do_recursive=True
            )
            purged_passes.append("ok")
        except Exception as exc:
            purged_passes.append(str(exc))
            break

    # Configurar escena para producción de video T4 (1920x1080 @ 24 fps, AgX en 4.x, OIDN, Cycles+EEVEE calibrados)
    scene = bpy.context.scene
    scene.render.resolution_x = int(args.res_x)
    scene.render.resolution_y = int(args.res_y)
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.render.fps_base = 1.0
    scene.render.image_settings.file_format = "PNG"
    if bpy.app.version >= (4, 0, 0):
        try:
            scene.view_settings.view_transform = "AgX"
            try:
                scene.view_settings.look = "AgX - Medium High Contrast"
            except Exception:
                scene.view_settings.look = "None"
        except Exception:
            scene.view_settings.view_transform = "Filmic"
            scene.view_settings.look = "None"
    else:
        scene.view_settings.view_transform = "Filmic"
        try:
            scene.view_settings.look = "Medium High Contrast"
        except Exception:
            scene.view_settings.look = "None"
    scene.view_settings.gamma = 1.0
    scene.render.use_persistent_data = True
    scene.cycles.use_auto_tile = True
    scene.cycles.tile_size = 512
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        if hasattr(scene.cycles, "denoising_prefilter"):
            scene.cycles.denoising_prefilter = "ACCURATE"
    except Exception:
        pass
    if hasattr(scene.cycles, "pixel_filter_type"):
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    if hasattr(scene.cycles, "filter_width"):
        scene.cycles.filter_width = float(args.filter_width)
    scene.cycles.use_animated_seed = True
    if hasattr(scene.cycles, "adaptive_min_samples"):
        scene.cycles.adaptive_min_samples = 16
    # EEVEE calibrado
    scene.eevee.use_gtao = True
    scene.eevee.use_ssr = True
    scene.eevee.use_soft_shadows = True
    scene.eevee.taa_render_samples = 32

    # Verificar pack_all y conteo final antes de guardar
    bpy.ops.file.pack_all()

    final_img_count = 0
    final_img_bytes = 0
    final_unpacked = []
    final_formats = defaultdict(int)
    final_colorspaces = defaultdict(int)
    kloofendal_info = None
    for img in bpy.data.images:
        if img.name in ("Render Result", "Viewer Node"):
            continue
        if img.source not in ("FILE", "GENERATED"):
            continue
        if not img.packed_file:
            final_unpacked.append(img.name)
            continue
        data = bytes(img.packed_file.data)
        fmt = detect_magic_format(data[:16])
        final_img_count += 1
        final_img_bytes += len(data)
        final_formats[fmt] += 1
        final_colorspaces[img.colorspace_settings.name] += 1
        if "kloofendal" in img.name.lower() or "kloofendal" in img.filepath.lower():
            kloofendal_info = {
                "name": img.name,
                "filepath": img.filepath,
                "format": fmt,
                "size_mb": round(len(data) / 1048576.0, 3),
                "colorspace": img.colorspace_settings.name,
                "sha256": hashlib.sha256(data).hexdigest(),
            }

    # Verificar también que no haya WebP
    webp_count = final_formats.get("WEBP", 0)

    print(f"[preparar_video] Guardando {output_blend} (compress=True zstd)...")
    bpy.ops.wm.save_as_mainfile(filepath=str(output_blend), compress=True)
    blend_size_bytes = output_blend.stat().st_size
    blend_size_mb = blend_size_bytes / 1048576.0

    tier_summary = {
        k: {
            "count": v["count"],
            "orig_mb": round(v["orig_mb"], 2),
            "new_mb": round(v["new_mb"], 2),
            "resized": v["resized"],
            "errors": v["errors"],
        }
        for k, v in sorted(orig_tier_stats.items())
    }

    stats = {
        "input_blend": str(input_blend),
        "input_size_mb": round(input_blend.stat().st_size / 1048576.0, 2),
        "output_blend": str(output_blend),
        "output_size_bytes": blend_size_bytes,
        "output_size_mb": round(blend_size_mb, 2),
        "target_under_750_mb": blend_size_mb < 750.0,
        "blender_version": f"{ver[0]}.{ver[1]}.{ver[2]}",
        "jpeg_quality": args.jpeg_quality,
        "images_before_count": len(candidates),
        "images_before_mb": round(orig_total_bytes / 1048576.0, 2),
        "images_after_pre_dedup_mb": round(new_total_bytes_pre_dedup / 1048576.0, 2),
        "images_after_unique_count": final_img_count,
        "images_after_unique_mb": round(final_img_bytes / 1048576.0, 2),
        "images_replaced": replaced_count,
        "images_deduplicated": dedup_count,
        "images_removed_dups": removed_dups,
        "images_unpacked_initial": len(unpacked_initial),
        "images_unpacked_final": final_unpacked,
        "webp_count": webp_count,
        "final_formats": dict(final_formats),
        "final_colorspaces": dict(final_colorspaces),
        "kloofendal_hdri": kloofendal_info,
        "tiers": tier_summary,
        "errors": error_items[:30],
        "error_count": len(error_items),
        "render_config": {
            "resolution": [scene.render.resolution_x, scene.render.resolution_y],
            "resolution_percentage": scene.render.resolution_percentage,
            "fps": scene.render.fps,
            "view_transform": scene.view_settings.view_transform,
            "look": scene.view_settings.look,
            "color_management_target": "AgX / AgX - Medium High Contrast",
            "denoiser": getattr(scene.cycles, "denoiser", "OPENIMAGEDENOISE"),
            "denoising_input_passes": getattr(scene.cycles, "denoising_input_passes", "RGB_ALBEDO_NORMAL"),
            "filter_width": round(float(getattr(scene.cycles, "filter_width", 1.5)), 3),
            "use_animated_seed": bool(getattr(scene.cycles, "use_animated_seed", False)),
            "use_persistent_data": scene.render.use_persistent_data,
            "cycles_use_auto_tile": scene.cycles.use_auto_tile,
            "cycles_tile_size": scene.cycles.tile_size,
            "eevee_gtao": scene.eevee.use_gtao,
            "eevee_ssr": scene.eevee.use_ssr,
            "eevee_soft_shadows": scene.eevee.use_soft_shadows,
            "eevee_taa_render_samples": scene.eevee.taa_render_samples,
        },
        "elapsed_s": round(time.time() - t_start, 2),
    }

    stats_json.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(stats, indent=2, ensure_ascii=False))
    return 0


def parse_args() -> argparse.Namespace:
    if "--pillow-worker" in sys.argv:
        p = argparse.ArgumentParser()
        p.add_argument("--pillow-worker", required=True)
        p.add_argument("--results", required=True)
        p.add_argument("--workers", type=int, default=4)
        return p.parse_args()

    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Optimiza escena maestra para video en Colab T4.")
    p.add_argument(
        "--input",
        default="escenas/trabajo/00_realismo/09_MAESTRO_REALISMO.blend",
    )
    p.add_argument(
        "--output",
        default="escenas/trabajo/00_video_produccion/09_MAESTRO_VIDEO_T4.blend",
    )
    p.add_argument(
        "--stats-json",
        default="escenas/trabajo/00_video_produccion/09_maestro_video_stats.json",
    )
    p.add_argument("--jpeg-quality", type=int, default=85)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--res-x", type=int, default=1920)
    p.add_argument("--res-y", type=int, default=1080)
    p.add_argument("--filter-width", type=float, default=1.12)
    return p.parse_args(argv)


if __name__ == "__main__":
    args = parse_args()
    if hasattr(args, "pillow_worker"):
        sys.exit(run_pillow_worker(Path(args.pillow_worker), Path(args.results), args.workers))
    sys.exit(run_blender(args))
