"""
scripts/modulos/m1_ensamblaje_edificio/optimize_textures_2k.py

Optimización nativa de texturas empaquetadas a máximo 2K (2048 px) dentro del pipeline M1,
preservando 100% geometría, UVs, materiales, nodos de shader, `render_levels` y la
separación exacta de espacio de color (`sRGB` vs `Non-Color`, check V09).

Reglas de compresión:
  - Normal maps (`Non-Color`), imágenes con alfa real, logos/carteles/texto/pantallas y
    texturas pequeñas (<= 32 KB): PNG comprimido (`compress_level=9`, máx. 2048 px, nunca JPEG).
  - Base Color / Albedo opacos (`sRGB`) y Roughness/Metallic/AO opacos (`Non-Color`):
    JPEG calidad 92 (`optimize=True`, máx. 2048 px, nunca upscale; escala de grises `L` si
    todos los canales coinciden en Non-Color).
  - Float / HDR / EXR: intactos sin modificar.
  - Nunca agrandar: si `max(w, h) <= 2048` y los bytes nuevos >= bytes originales, conserva el original.

Uso CLI sobre un `.blend` ya ensamblado (Blender 3.6.23 LTS):
    /home/antigravity/.local/bin/blender -b --factory-startup --python-exit-code 1 \
      escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend \
      --python scripts/modulos/m1_ensamblaje_edificio/optimize_textures_2k.py
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import check_blender_36, module_paths, pack_and_save  # noqa: E402

DEFAULT_AUDIT_OUT = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "9d884f76-d1cc-42ea-a9fd-c208889b3b45/scratch/m1_textures_2k_audit.json"
)

SKIP_FILE_FORMATS = {"OPEN_EXR", "OPEN_EXR_MULTILAYER", "HDR"}

NORMAL_EXACT_TOKENS = {
    "normal",
    "normals",
    "nmap",
    "normalgl",
    "normaldx",
    "nrm",
    "nrm16",
    "nor",
}

SIGN_TEXT_SCREEN_EXACT_TOKENS = {
    "logo",
    "logos",
    "iuac",
    "baer",
    "cartel",
    "carteles",
    "sign",
    "signs",
    "letrero",
    "letreros",
    "aviso",
    "avisos",
    "text",
    "texto",
    "label",
    "labels",
    "etiqueta",
    "etiquetas",
    "pantalla",
    "pantallas",
    "screen",
    "screens",
    "monitor",
    "display",
    "radar",
    "chart",
    "charts",
    "carta",
    "cartas",
    "mapa",
    "mapas",
    "poster",
    "posters",
    "cuadro",
    "cuadros",
    "certif",
    "certificado",
    "certificados",
    "placa",
    "placas",
    "normas",
    "danado",
    "dañado",
    "salida",
    "exit",
    "reloj",
    "clock",
    "ui",
    "hud",
    "decal",
    "decals",
    "sticker",
    "stickers",
    "brand",
    "flag",
    "flags",
    "bandera",
    "banderas",
    "escudo",
    "emblem",
    "titulo",
    "keyboard",
    "tecla",
    "teclas",
    "book",
    "books",
    "libro",
    "libros",
    "cover",
    "portada",
    "page",
    "pagina",
    "doc",
    "docs",
    "documento",
    "documentos",
    "hoja",
    "calen",
    "calendario",
    "pizarra",
    "whiteboard",
}

SIGN_TEXT_PREFIXES = (
    "certif",
    "etiquet",
    "pizarr",
    "letrer",
    "pantall",
    "calend",
    "bander",
    "portad",
    "document",
    "teclad",
)

SIGN_SUBSTR_HINTS = (
    "bano_hoja",
    "bano_cartel",
    "cartelpuerta",
    "control_panel",
    "panel_control",
    "breaker_panel",
    "electrical_panel",
    "instrument_panel",
    "warning_sign",
)

CAMEL_SPLIT_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z0-9]|$)|[A-Z]?[a-z]+|[0-9]+")


def _extract_tokens(*texts: str) -> set[str]:
    tokens: set[str] = set()
    for txt in texts:
        if not txt:
            continue
        for raw_tok in CAMEL_SPLIT_RE.findall(txt):
            tokens.add(raw_tok.lower())
    return tokens


def _matches_sign_or_normal(img: bpy.types.Image) -> tuple[bool, bool]:
    """Devuelve `(is_normal_name, is_sign_text_screen_name)` sin falsos positivos en `texture`/`building`."""
    fname = Path(img.filepath).name if img.filepath else ""
    tokens = _extract_tokens(img.name, fname)
    combined_low = f"{img.name} {fname}".lower()

    is_normal_name = bool(tokens & NORMAL_EXACT_TOKENS) or ("normalgl" in combined_low) or ("normaldx" in combined_low)
    is_sign_name = (
        bool(tokens & SIGN_TEXT_SCREEN_EXACT_TOKENS)
        or any(tok.startswith(SIGN_TEXT_PREFIXES) for tok in tokens)
        or any(hint in combined_low for hint in SIGN_SUBSTR_HINTS)
    )
    return is_normal_name, is_sign_name


def _find_pil_python() -> str:
    """Localiza un intérprete Python del sistema con Pillow instalado (Blender 3.6 Linux no lo incluye)."""
    candidates: list[str] = []
    for cand in ("/usr/bin/python3", "/usr/local/bin/python3", shutil.which("python3")):
        if cand and cand not in candidates and Path(cand).is_file():
            candidates.append(cand)
    for cand in candidates:
        res = subprocess.run(
            [cand, "-c", "import PIL.Image"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            return cand
    raise RuntimeError("No se encontró ningún intérprete python3 con Pillow (PIL) instalado.")


def _collect_shader_image_usages() -> dict[str, dict[str, Any]]:
    """
    Recorre `bpy.data.materials` y `bpy.data.node_groups` siguiendo enlaces desde cada
    `ShaderNodeTexImage` hasta profundidad 8 para clasificar el rol real en el shader.
    """
    usage: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "is_normal_node": False,
            "is_bump_height": False,
            "is_emission_node": False,
            "alpha_socket_linked": False,
            "is_base_color": False,
            "is_scalar_pbr": False,
            "target_sockets": set(),
            "materials": set(),
        }
    )

    def _scan_node_tree(nt: bpy.types.NodeTree | None, owner_label: str) -> None:
        if nt is None:
            return
        adj: dict[str, list[tuple[str, bpy.types.Node, str]]] = defaultdict(list)
        for lk in nt.links:
            if lk.from_node is None or lk.to_node is None:
                continue
            fs = lk.from_socket.name if lk.from_socket else ""
            ts = lk.to_socket.name if lk.to_socket else ""
            adj[lk.from_node.name].append((fs, lk.to_node, ts))

        for node in nt.nodes:
            if node.type != "TEX_IMAGE" or node.image is None:
                continue
            info = usage[node.image.name]
            info["materials"].add(owner_label)

            # BFS downstream from this TexImage node (depth <= 8)
            queue: list[tuple[bpy.types.Node, int, str]] = []
            visited: set[tuple[str, str]] = set()
            for fs, tn, ts in adj.get(node.name, []):
                if fs == "Alpha":
                    info["alpha_socket_linked"] = True
                queue.append((tn, 1, ts))

            while queue:
                cur, depth, in_sock = queue.pop(0)
                in_low = in_sock.lower()
                state_key = (cur.name, in_low)
                if state_key in visited or depth > 8:
                    continue
                visited.add(state_key)

                ctype = cur.type
                if ctype == "NORMAL_MAP":
                    info["is_normal_node"] = True
                elif ctype == "BUMP":
                    if "normal" in in_low:
                        info["is_normal_node"] = True
                    else:
                        info["is_bump_height"] = True
                elif ctype == "EMISSION":
                    info["is_emission_node"] = True
                elif ctype == "MIX_SHADER" and in_low == "fac":
                    info["alpha_socket_linked"] = True
                elif ctype == "GROUP":
                    if "normal" in in_low:
                        info["is_normal_node"] = True
                    if "alpha" in in_low or "opacity" in in_low:
                        info["alpha_socket_linked"] = True
                    if "emiss" in in_low:
                        info["is_emission_node"] = True
                elif ctype == "BSDF_PRINCIPLED":
                    info["target_sockets"].add(in_sock)
                    if "normal" in in_low or "tangent" in in_low:
                        info["is_normal_node"] = True
                    elif "emiss" in in_low:
                        info["is_emission_node"] = True
                    elif "alpha" in in_low:
                        info["alpha_socket_linked"] = True
                    elif "base color" in in_low:
                        info["is_base_color"] = True
                    elif any(k in in_low for k in ("rough", "metal", "spec", "subsurface", "transm", "coat", "aniso", "sheen")):
                        info["is_scalar_pbr"] = True

                for _fs, nxt, nts in adj.get(cur.name, []):
                    queue.append((nxt, depth + 1, nts))

    for mat in bpy.data.materials:
        if mat.use_nodes and mat.node_tree is not None:
            _scan_node_tree(mat.node_tree, f"mat:{mat.name}")
    for ng in bpy.data.node_groups:
        _scan_node_tree(ng, f"ng:{ng.name}")

    return usage


def _free_image_buffer(img: bpy.types.Image) -> None:
    if hasattr(img, "buffers_free"):
        try:
            img.buffers_free()
        except Exception:
            pass


def _free_all_image_buffers() -> None:
    for img in bpy.data.images:
        _free_image_buffer(img)


def _audit_packed_snapshot() -> dict[str, Any]:
    """Snapshot auditable de todas las imágenes FILE empaquetadas actualmente en escena."""
    records: list[dict[str, Any]] = []
    by_cs: dict[str, dict[str, Any]] = {}
    by_fmt: dict[str, dict[str, Any]] = {}
    res_hist: Counter[str] = Counter()
    over_2k_count = 0
    over_2k_bytes = 0
    total_bytes = 0

    for img in bpy.data.images:
        if img.source != "FILE" or img.packed_file is None:
            continue
        raw_len = len(img.packed_file.data)
        if raw_len <= 0:
            continue
        try:
            w, h = int(img.size[0]), int(img.size[1])
            ff = str(img.file_format or "")
            is_float = bool(img.is_float)
        finally:
            _free_image_buffer(img)
        m = max(w, h)
        cs = img.colorspace_settings.name if img.colorspace_settings else ""
        total_bytes += raw_len
        if m > 2048:
            over_2k_count += 1
            over_2k_bytes += raw_len

        if m == 0:
            res_hist["0x0"] += 1
        elif m <= 512:
            res_hist["<=512"] += 1
        elif m <= 1024:
            res_hist["513..1024"] += 1
        elif m <= 2048:
            res_hist["1025..2048"] += 1
        elif m <= 4096:
            res_hist["2049..4096"] += 1
        else:
            res_hist[">4096"] += 1

        by_cs.setdefault(cs, {"count": 0, "bytes": 0})
        by_cs[cs]["count"] += 1
        by_cs[cs]["bytes"] += raw_len

        by_fmt.setdefault(ff, {"count": 0, "bytes": 0})
        by_fmt[ff]["count"] += 1
        by_fmt[ff]["bytes"] += raw_len

        records.append(
            {
                "name": img.name,
                "bytes": raw_len,
                "mb": round(raw_len / (1024 * 1024), 3),
                "width": w,
                "height": h,
                "colorspace": cs,
                "file_format": ff,
                "is_float": is_float,
                "filepath": img.filepath,
            }
        )

    records.sort(key=lambda r: r["bytes"], reverse=True)
    gc.collect()
    return {
        "packed_count": len(records),
        "total_packed_bytes": total_bytes,
        "total_packed_mb": round(total_bytes / (1024 * 1024), 2),
        "over_2k_count": over_2k_count,
        "over_2k_mb": round(over_2k_bytes / (1024 * 1024), 2),
        "resolution_histogram": dict(res_hist),
        "by_colorspace": {
            k: {"count": v["count"], "mb": round(v["bytes"] / (1024 * 1024), 2)} for k, v in sorted(by_cs.items())
        },
        "by_format": {
            k: {"count": v["count"], "mb": round(v["bytes"] / (1024 * 1024), 2)} for k, v in sorted(by_fmt.items())
        },
        "top_40_heaviest": records[:40],
    }


def _deduplicate_packed_images() -> dict[str, Any]:
    """Deduplica imágenes FILE empaquetadas idénticas byte-a-byte (mismo SHA-256 + colorspace)."""
    groups: dict[tuple[str, str], list[bpy.types.Image]] = defaultdict(list)
    for img in bpy.data.images:
        if img.source != "FILE" or img.packed_file is None:
            continue
        data_bytes = bytes(img.packed_file.data)
        if not data_bytes:
            continue
        dig = hashlib.sha256(data_bytes).hexdigest()
        cs = img.colorspace_settings.name if img.colorspace_settings else ""
        groups[(dig, cs)].append(img)

    removed_names: list[str] = []
    saved_bytes = 0

    def _remap_trees(old_img: bpy.types.Image, new_img: bpy.types.Image) -> None:
        for mat in bpy.data.materials:
            if mat.use_nodes and mat.node_tree:
                for n in mat.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image == old_img:
                        n.image = new_img
        for ng in bpy.data.node_groups:
            for n in ng.nodes:
                if n.type == "TEX_IMAGE" and n.image == old_img:
                    n.image = new_img
        for tex in bpy.data.textures:
            if getattr(tex, "image", None) == old_img:
                tex.image = new_img

    for _key, imgs in groups.items():
        if len(imgs) <= 1:
            continue
        imgs_sorted = sorted(
            imgs,
            key=lambda im: (
                1 if len(im.name) > 4 and im.name[-4:].startswith(".") and im.name[-3:].isdigit() else 0,
                len(im.name),
                im.name,
            ),
        )
        canon = imgs_sorted[0]
        for dup in imgs_sorted[1:]:
            dup_bytes = len(dup.packed_file.data) if dup.packed_file is not None else 0
            _remap_trees(dup, canon)
            dup.use_fake_user = False
            dup.user_remap(canon)
            if dup.users == 0:
                saved_bytes += dup_bytes
                removed_names.append(dup.name)
                bpy.data.images.remove(dup, do_unlink=True)

    return {
        "dedup_removed_images": len(removed_names),
        "dedup_saved_mb": round(saved_bytes / (1024 * 1024), 2),
        "sample_removed": removed_names[:15],
    }


_PIL_WORKER_CODE = r"""
import io
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageChops

Image.MAX_IMAGE_PIXELS = None

EXR_MAGIC = b"\x76\x2f\x31\x01"
HDR_MAGICS = (b"#?RADIANCE", b"#?RGBE")


def _check_real_alpha(im: Image.Image) -> bool:
    if im.mode in ("RGBA", "LA"):
        a = im.getchannel("A")
        mn, _mx = a.getextrema()
        return mn < 255
    if im.mode == "PA":
        a = im.convert("RGBA").getchannel("A")
        mn, _mx = a.getextrema()
        return mn < 255
    if im.mode == "P" and "transparency" in im.info:
        rgba = im.convert("RGBA")
        mn, _mx = rgba.getchannel("A").getextrema()
        return mn < 255
    return False


def _is_grayscale_identical(im_rgb: Image.Image) -> bool:
    r, g, b = im_rgb.split()
    if ImageChops.difference(r, g).getbbox() is not None:
        return False
    if ImageChops.difference(r, b).getbbox() is not None:
        return False
    return True


def _normalize_16bit_pil(im: Image.Image) -> Image.Image | None:
    # Only handle single-channel I;16* gracefully if encountered; float HDR stays untouched
    if im.mode in ("I;16", "I;16L", "I;16B", "I;16N"):
        return im.point(lambda x: x >> 8).convert("L")
    return None


def _process_one(item: dict) -> dict:
    idx = item["idx"]
    src_path = Path(item["src_path"])
    out_dir = Path(item["out_dir"])
    max_dim = int(item["max_dim"])
    jpeg_quality = int(item["jpeg_quality"])
    small_png_bytes = int(item["small_png_bytes"])
    raw = src_path.read_bytes()
    orig_bytes = len(raw)

    head = raw[:16]
    if item.get("force_skip_float") or head.startswith(EXR_MAGIC) or any(head.startswith(m) for m in HDR_MAGICS):
        return {"idx": idx, "action": "skip_hdr_exr", "orig_bytes": orig_bytes, "new_bytes": orig_bytes}

    try:
        with Image.open(io.BytesIO(raw)) as opened:
            opened.load()
            orig_mode = opened.mode
            orig_w, orig_h = opened.size
            orig_fmt = (opened.format or "").upper()
            im = opened.copy()
    except Exception as exc:
        return {"idx": idx, "action": f"skip_decode_err:{type(exc).__name__}", "orig_bytes": orig_bytes, "new_bytes": orig_bytes}

    if orig_mode in ("F", "I", "RGB;16", "RGBA;16"):
        return {"idx": idx, "action": f"skip_mode_{orig_mode}", "orig_bytes": orig_bytes, "new_bytes": orig_bytes, "orig_w": orig_w, "orig_h": orig_h}

    if orig_mode.startswith("I;16"):
        conv16 = _normalize_16bit_pil(im)
        if conv16 is None:
            return {"idx": idx, "action": f"skip_mode_{orig_mode}", "orig_bytes": orig_bytes, "new_bytes": orig_bytes, "orig_w": orig_w, "orig_h": orig_h}
        im = conv16

    has_real_alpha = _check_real_alpha(im)
    has_alpha_band = im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)
    must_png = (
        bool(item["is_normal"])
        or bool(item["is_sign_text"])
        or bool(has_real_alpha)
        or (bool(item["alpha_linked"]) and has_alpha_band)
        or (orig_bytes <= small_png_bytes and max(orig_w, orig_h) <= max_dim)
    )

    if orig_bytes <= small_png_bytes and max(orig_w, orig_h) <= max_dim:
        return {
            "idx": idx,
            "action": "kept_small",
            "category": "png_rule" if must_png else "small",
            "orig_bytes": orig_bytes,
            "new_bytes": orig_bytes,
            "orig_w": orig_w,
            "orig_h": orig_h,
            "new_w": orig_w,
            "new_h": orig_h,
            "real_alpha": has_real_alpha,
        }

    # Resize only down (never upscale)
    resized = max(orig_w, orig_h) > max_dim
    new_w, new_h = orig_w, orig_h
    if resized:
        scale = float(max_dim) / float(max(orig_w, orig_h))
        new_w = max(1, int(round(orig_w * scale)))
        new_h = max(1, int(round(orig_h * scale)))
        if im.mode == "P":
            im = im.convert("RGBA" if has_alpha_band else "RGB")
        elif im.mode not in ("L", "LA", "RGB", "RGBA"):
            im = im.convert("RGBA" if has_alpha_band else "RGB")
        im = im.resize((new_w, new_h), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    if must_png:
        if has_real_alpha or (bool(item["alpha_linked"]) and has_alpha_band):
            if im.mode not in ("RGBA", "LA"):
                im = im.convert("RGBA")
        elif im.mode == "L":
            pass
        elif im.mode != "RGB":
            im = im.convert("RGB")
        im.save(buf, format="PNG", compress_level=9, optimize=True)
        target_ext = ".png"
        cat = "normal_png" if item["is_normal"] else ("alpha_png" if (has_real_alpha or item["alpha_linked"]) else "sign_text_png")
    else:
        if im.mode == "L":
            out_im = im
        else:
            rgb_im = im.convert("RGB") if im.mode != "RGB" else im
            if item["colorspace"] == "Non-Color" and _is_grayscale_identical(rgb_im):
                out_im = rgb_im.convert("L")
            else:
                out_im = rgb_im
        out_im.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
        target_ext = ".jpg"
        cat = "noncolor_jpg" if item["colorspace"] == "Non-Color" else "albedo_jpg"

    encoded = buf.getvalue()
    new_bytes = len(encoded)

    # Never grow unless we downscaled >2048 px
    if (not resized) and (new_bytes >= orig_bytes):
        return {
            "idx": idx,
            "action": "kept_orig_smaller",
            "category": cat,
            "orig_fmt": orig_fmt,
            "orig_bytes": orig_bytes,
            "new_bytes": orig_bytes,
            "orig_w": orig_w,
            "orig_h": orig_h,
            "new_w": orig_w,
            "new_h": orig_h,
            "real_alpha": has_real_alpha,
        }

    # Even if resized, if same format and somehow larger, guard when JPEG target vs already PNG wouldn't happen; only skip grow if already same format & smaller wasn't achieved?
    # Note: downscaling >2048px -> 2048px cuts decoded VRAM 4x, which helps T4/VM RAM.
    out_file = out_dir / f"{idx:05d}{target_ext}"
    out_file.write_bytes(encoded)
    return {
        "idx": idx,
        "action": f"{'resized' if resized else 'reencoded'}_{target_ext.lstrip('.')}",
        "category": cat,
        "orig_fmt": orig_fmt,
        "orig_bytes": orig_bytes,
        "new_bytes": new_bytes,
        "orig_w": orig_w,
        "orig_h": orig_h,
        "new_w": new_w,
        "new_h": new_h,
        "real_alpha": has_real_alpha,
        "out_path": str(out_file),
    }


def main() -> int:
    manifest_path = Path(sys.argv[1])
    results_path = Path(sys.argv[2])
    items = json.loads(manifest_path.read_text(encoding="utf-8"))
    workers = min(4, max(2, os.cpu_count() or 4))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(_process_one, items))
    results_path.write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
"""


def optimize_textures_2k(
    stats: dict[str, Any] | None = None,
    *,
    max_dim: int = 2048,
    jpeg_quality: int = 92,
    small_png_bytes: int = 32768,
    dry_run: bool = False,
    audit_out: Path | None = None,
) -> dict[str, Any]:
    """
    Optimiza en memoria todas las texturas empaquetadas de la escena actual a máximo `max_dim`
    conservando `colorspace_settings.name`, `alpha_mode`, geometría y nodos intactos.
    """
    t0 = time.monotonic()
    pil_python = _find_pil_python()
    before_audit = _audit_packed_snapshot()
    usages = _collect_shader_image_usages()

    # Collect target packed images (deterministic ordering)
    target_imgs: list[bpy.types.Image] = []
    for img in bpy.data.images:
        if img.source != "FILE" or img.packed_file is None:
            continue
        if len(getattr(img, "packed_files", [])) > 1:
            continue
        if len(img.packed_file.data) <= 0:
            continue
        target_imgs.append(img)

    tmp_root = Path(tempfile.mkdtemp(prefix="m1_opt2k_"))
    try:
        src_dir = tmp_root / "src"
        out_dir = tmp_root / "out"
        src_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)

        worker_py = tmp_root / "pil_worker.py"
        manifest_path = tmp_root / "manifest.json"
        results_path = tmp_root / "results.json"
        worker_py.write_text(_PIL_WORKER_CODE, encoding="utf-8")

        manifest: list[dict[str, Any]] = []
        for idx, img in enumerate(target_imgs):
            raw = bytes(img.packed_file.data)
            src_file = src_dir / f"{idx:05d}.bin"
            src_file.write_bytes(raw)

            u = usages.get(img.name, {})
            is_norm_name, is_sign_name = _matches_sign_or_normal(img)
            cs = img.colorspace_settings.name if img.colorspace_settings else "sRGB"

            is_normal = bool(u.get("is_normal_node")) or is_norm_name
            is_sign_text = bool(u.get("is_emission_node")) or is_sign_name
            alpha_linked = bool(u.get("alpha_socket_linked"))
            try:
                force_skip_float = bool(img.is_float) or (str(img.file_format or "") in SKIP_FILE_FORMATS)
            finally:
                _free_image_buffer(img)

            manifest.append(
                {
                    "idx": idx,
                    "name": img.name,
                    "colorspace": cs,
                    "src_path": str(src_file),
                    "out_dir": str(out_dir),
                    "max_dim": int(max_dim),
                    "jpeg_quality": int(jpeg_quality),
                    "small_png_bytes": int(small_png_bytes),
                    "is_normal": is_normal,
                    "is_sign_text": is_sign_text,
                    "alpha_linked": alpha_linked,
                    "force_skip_float": force_skip_float,
                }
            )

        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        _free_all_image_buffers()
        gc.collect()
        proc = subprocess.run(
            [pil_python, str(worker_py), str(manifest_path), str(results_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Fallo worker Pillow 2K (rc={proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}"
            )

        results: list[dict[str, Any]] = json.loads(results_path.read_text(encoding="utf-8"))
        by_action: Counter[str] = Counter()
        by_category: Counter[str] = Counter()
        repacked_count = 0
        resized_count = 0
        saved_raw_bytes = 0
        sample_changes: list[dict[str, Any]] = []

        for r in results:
            act = r["action"]
            by_action[act] += 1
            if "category" in r:
                by_category[r["category"]] += 1

            out_path_str = r.get("out_path")
            if not out_path_str:
                continue

            idx = int(r["idx"])
            img = target_imgs[idx]
            new_path = Path(out_path_str)
            assert new_path.is_file() and new_path.stat().st_size > 0, f"Salida 2K faltante: {new_path}"

            orig_cs = img.colorspace_settings.name if img.colorspace_settings else "sRGB"
            orig_alpha = img.alpha_mode

            if not dry_run:
                try:
                    img.unpack(method="REMOVE")
                    img.filepath = str(new_path)
                    img.filepath_raw = str(new_path)
                    img.reload()
                    if img.colorspace_settings is not None:
                        img.colorspace_settings.name = orig_cs
                    img.alpha_mode = orig_alpha
                    img.pack()

                    assert img.packed_file is not None and len(img.packed_file.data) > 0, (
                        f"Imagen sin datos empaquetados tras 2K: {img.name}"
                    )
                    assert img.colorspace_settings.name == orig_cs, (
                        f"Colorspace alterado en {img.name}: {orig_cs} -> {img.colorspace_settings.name}"
                    )
                    w_new, h_new = int(img.size[0]), int(img.size[1])
                    assert w_new > 0 and h_new > 0, f"Resolución inválida en {img.name}: [{w_new}, {h_new}]"
                    assert max(w_new, h_new) <= max_dim, (
                        f"Imagen aún > {max_dim} px tras 2K: {img.name} ([{w_new}, {h_new}])"
                    )
                finally:
                    _free_image_buffer(img)

            repacked_count += 1
            if act.startswith("resized_"):
                resized_count += 1
            saved_raw_bytes += int(r["orig_bytes"]) - int(r["new_bytes"])
            if len(sample_changes) < 35:
                sample_changes.append(
                    {
                        "name": img.name,
                        "action": act,
                        "category": r.get("category", ""),
                        "colorspace": orig_cs,
                        "orig_dim": [r.get("orig_w"), r.get("orig_h")],
                        "new_dim": [r.get("new_w"), r.get("new_h")],
                        "orig_kb": round(r["orig_bytes"] / 1024.0, 1),
                        "new_kb": round(r["new_bytes"] / 1024.0, 1),
                    }
                )

        dedup_info = {"dedup_removed_images": 0, "dedup_saved_mb": 0.0}
        if not dry_run:
            dedup_info = _deduplicate_packed_images()
            for _ in range(3):
                bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

        after_audit = _audit_packed_snapshot() if not dry_run else {}
        _free_all_image_buffers()
        gc.collect()
        summary = {
            "max_dim": max_dim,
            "jpeg_quality": jpeg_quality,
            "dry_run": dry_run,
            "elapsed_seconds": round(time.monotonic() - t0, 2),
            "repacked_count": repacked_count,
            "resized_count": resized_count,
            "saved_raw_mb": round(saved_raw_bytes / (1024 * 1024), 2),
            "actions": dict(by_action),
            "categories": dict(by_category),
            "dedup_post_2k": dedup_info,
            "before": before_audit,
            "after": after_audit,
            "sample_changes": sample_changes,
        }
        if stats is not None:
            stats["textures_2k"] = summary

        if audit_out is not None:
            audit_out.parent.mkdir(parents=True, exist_ok=True)
            audit_out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

        after_mb = after_audit.get("total_packed_mb", round((before_audit["total_packed_bytes"] - saved_raw_bytes) / (1024 * 1024), 2))
        print(
            f"[M1 2K] Texturas optimizadas ({summary['elapsed_seconds']:.1f}s) | "
            f"Before={before_audit['total_packed_mb']:.2f} MB ({before_audit['packed_count']} imgs) -> "
            f"After={after_mb:.2f} MB | repacked={repacked_count}, resized={resized_count}, "
            f"dedup_extra={dedup_info['dedup_removed_images']} | actions={dict(by_action)}"
        )
        return summary
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


def parse_args(argv: list[str]) -> argparse.Namespace:
    args_list = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser(description="Optimiza texturas empaquetadas M1 a máx. 2K.")
    parser.add_argument("--out", default="", help="Ruta .blend de salida (default: sobrescribe escena abierta).")
    parser.add_argument("--max-dim", type=int, default=2048, help="Lado máximo en píxeles (default: 2048).")
    parser.add_argument("--jpeg-quality", type=int, default=92, help="Calidad JPEG opaca (default: 92).")
    parser.add_argument("--dry-run", action="store_true", help="Solo audita sin modificar/guardar.")
    parser.add_argument("--audit-out", default=str(DEFAULT_AUDIT_OUT), help="Ruta JSON de auditoría.")
    return parser.parse_args(args_list)


def main() -> int:
    check_blender_36()
    args = parse_args(sys.argv)
    if not bpy.data.filepath:
        paths = module_paths("M1", ensure_dirs=False)
        bpy.ops.wm.open_mainfile(filepath=str(paths["blend_out"]))

    out_path = Path(args.out).resolve() if args.out.strip() else Path(bpy.data.filepath).resolve()
    before_file_bytes = out_path.stat().st_size if out_path.is_file() else 0

    summary = optimize_textures_2k(
        max_dim=args.max_dim,
        jpeg_quality=args.jpeg_quality,
        dry_run=args.dry_run,
        audit_out=Path(args.audit_out),
    )

    if not args.dry_run:
        tmp_blend = out_path.with_suffix(".tmp_opt2k.blend")
        try:
            pack_and_save(tmp_blend, purge_orphans=True, compress=True)
            assert tmp_blend.is_file() and tmp_blend.stat().st_size > 0
            os.replace(str(tmp_blend), str(out_path))
        finally:
            if tmp_blend.exists():
                tmp_blend.unlink()

        after_file_bytes = out_path.stat().st_size
        still_unpacked = [i.name for i in bpy.data.images if i.source == "FILE" and i.packed_file is None]
        assert not still_unpacked, f"Imágenes sin empaquetar tras guardar 2K: {still_unpacked}"
        print(
            f"[M1 2K] Archivo guardado Zstd -> {out_path} | "
            f"Before={before_file_bytes / (1024 * 1024):.2f} MB -> After={after_file_bytes / (1024 * 1024):.2f} MB "
            f"({after_file_bytes} bytes)"
        )
        summary["blend_before_bytes"] = before_file_bytes
        summary["blend_after_bytes"] = after_file_bytes
        summary["blend_before_mb"] = round(before_file_bytes / (1024 * 1024), 2)
        summary["blend_after_mb"] = round(after_file_bytes / (1024 * 1024), 2)
        Path(args.audit_out).write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
