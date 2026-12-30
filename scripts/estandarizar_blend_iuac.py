"""
scripts/estandarizar_blend_iuac.py

Filtro Estándar IUAC v2 (no destructivo) para cualquier `.blend` de módulo (M1..M6)
o de la escena maestra completa antes de subirlo a la cola de GPU.

Qué hace (conservando resolución nativa 1920x1080 @ 100% y 0 pérdida de objetos):
  1. Verifica Blender 3.6.x LTS y bloquea sobrescritura del archivo original.
  2. Purga datablocks huérfanos heredados (`orphans_purge` x3) y mallas 0-vértices sin usuarios.
  3. Recorta modificadores `SUBSURF` exagerados (`render_levels <= --max-subsurf`, default 1).
  4. Instancia mallas 100% idénticas (sha256 exacto de vértices, caras, UVs y materiales).
  5. Corrige `colorspace` PBR (`sRGB` <-> `Non-Color`, clonando `_NC` si se comparte),
     incluyendo mapas AO/Mask en `MixRGB`/`Mix` Multiply y cadenas `COMBXYZ`/`Group`.
  6. Deduplica materiales `.001` cuya firma (nodos, enlaces, imágenes y valores BSDF)
     sea 100% idéntica (antes y después de deduplicar imágenes).
  7. Optimiza EXRs nativamente (normales/rough EXR -> PNG 16-bit `Non-Color`; HDRIs World
     32-bit -> EXR 16-bit half-float preservando rango HDR) y convierte ortofotos opacas
     `z18`/`z19` a JPEG q=92 (reversible vía `--keep-ortho-png`), además de tiers por diagonal.
  8. Deduplica imágenes `.NNN` por hash de píxeles decodificados `(pixel_sha256, colorspace)`
     prefiriendo siempre el nombre limpio sin sufijo numérico, y purga huérfanos (x4).
  9. Aplica defaults seguros de render (64 spp / `OPENIMAGEDENOISE` / `RGB_ALBEDO_NORMAL`)
     y guarda atómicamente con `zstd` (`compress=True`).

Uso (desde Python del sistema que tenga Pillow o directamente dentro de Blender 3.6.23):
  python3 scripts/estandarizar_blend_iuac.py \
      --input "ruta/origen.blend" \
      --output "ruta/destino_estandar.blend" \
      --stats-json "ruta/stats.json"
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
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any


def _resolve_default_blender() -> str:
    env_b = os.environ.get("BLENDER_36_EXE", "").strip()
    if env_b and Path(env_b).is_file():
        return env_b
    for cand in (
        shutil.which("blender"),
        "/home/antigravity/tools/blender-3.6.23/blender",
        str(Path.home() / "tools" / "blender-3.6.23" / "blender"),
        str(Path.home() / ".local" / "bin" / "blender"),
        r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe",
    ):
        if cand and Path(cand).is_file():
            return str(cand)
    return "/home/antigravity/tools/blender-3.6.23/blender"


# ---------------------------------------------------------------------------
# Constantes de clasificación (estrictamente por basename)
# ---------------------------------------------------------------------------
DEFAULT_BLENDER = Path(_resolve_default_blender())

READABLE_EXACT_TOKENS = {"sat", "ppi", "tma", "aip"}
READABLE_SUBSTRINGS = (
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
ARCH_HERO_SUBSTRINGS = (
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
SUFFIX_NUM_RE = re.compile(r"\.\d{3}$")

NONCOLOR_CHAIN_TYPES = {
    "NORMAL_MAP",
    "BUMP",
    "MAP_RANGE",
    "VALTORGB",
    "INVERT",
    "MATH",
    "SEPARATE_COLOR",
    "SEPXYZ",
    "SEPRGB",
    "COMBINE_COLOR",
    "COMBXYZ",
    "COMBRGB",
    "GAMMA",
    "BRIGHTCONTRAST",
    "HUE_SAT",
    "BEVEL",
    "MIX_RGB",
    "MIX",
    "CURVE_RGB",
    "VECT_TRANSFORM",
}

AO_MIX_TOKEN_RE = re.compile(
    r"(?:^|[_\-\s.])(ao|ambient[_\-\s]?occlusion|occlusion|cavity|"
    r"rough(?:ness)?|metallic|metalness|normal(?:gl|dx)?|nrm\d*|"
    r"bump|disp(?:lacement)?|height|specular|gloss(?:iness)?|arm|orm)(?:[_\-\s.]|$|\.)",
    re.I,
)
NC_PROTECT_PNG_RE = re.compile(r"(nor|nrm|normal|bump|arm|orm|mask|alpha|opac|disp|height)", re.I)

DIFFUSE_COLOR_TOKEN_RE = re.compile(
    r"(?:^|[_\-\s.])(diffuse|diff|albedo|basecolor|base[_\-\s]?color)(?:[_\-\s.]|$|\.)",
    re.I,
)

NONCOLOR_EXR_TOKEN_RE = re.compile(
    r"(?:^|[_\-\s.])(nor(?:mal)?(?:_?gl|_?dx)?|nrm\d*|rough(?:ness)?|metal(?:lic)?|"
    r"ao|ambient|occlusion|bump|disp(?:lacement)?|height|spec(?:ular)?|arm|orm)(?:[_\-\s.]|$|\.)",
    re.I,
)


# ---------------------------------------------------------------------------
# Utilidades comunes
# ---------------------------------------------------------------------------
def basename_from_blender_path(path_str: str) -> str:
    if not path_str:
        return ""
    return path_str.replace("\\", "/").rsplit("/", 1)[-1]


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


def sanitize_stem(name: str) -> str:
    stem = re.sub(r"\.(png|jpe?g|webp|tiff?|bmp|tga|exr|hdr)(\.\d+)?$", "", name, flags=re.I)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._")
    return stem[:80] or "tex"


def is_ortho_image(name: str, filepath: str) -> bool:
    fp_base = basename_from_blender_path(filepath)
    base_lower = f"{name} {fp_base}".lower()
    return "ortho" in base_lower


def is_readable_image(name: str, filepath: str) -> bool:
    fp_base = basename_from_blender_path(filepath)
    base_lower = f"{name} {fp_base}".lower()
    tokens = {t for t in re.split(r"[^a-z0-9]+", base_lower) if t}
    return bool(tokens & READABLE_EXACT_TOKENS) or any(s in base_lower for s in READABLE_SUBSTRINGS)


def is_arch_hero_image(name: str, filepath: str) -> bool:
    fp_base = basename_from_blender_path(filepath)
    base_lower = f"{name} {fp_base}".lower()
    return any(s in base_lower for s in ARCH_HERO_SUBSTRINGS)


def est_vram_mb(w: int, h: int, fmt: str) -> float:
    if w <= 0 or h <= 0:
        return 0.0
    bpp = 8 if fmt in ("EXR", "HDR") else 4
    return (w * h * bpp) / (1024.0 * 1024.0)


def classify_target_cap(
    name: str,
    filepath: str,
    magic_fmt: str,
    max_diag_m: float,
    has_diag: bool,
) -> tuple[str, int]:
    """Determina la categoría y resolución máxima permitida."""
    fp_base = basename_from_blender_path(filepath)
    base_lower = f"{name} {fp_base}".lower()
    if magic_fmt in ("EXR", "HDR"):
        return "EXR_HDR_KEEP", 0

    if is_ortho_image(name, filepath):
        return "ORTHO_4096", 4096

    if is_readable_image(name, filepath):
        return "READABLE_2048", 2048

    if (has_diag and max_diag_m >= 4.0) or is_arch_hero_image(name, filepath):
        return "HERO_2048", 2048

    if not has_diag:
        # Imagen con usuarios pero sin objeto MESH directo (ej. World/NodeGroup suelto)
        return "LOOSE_USER_1024", 1024

    if max_diag_m < 1.5:
        return "SMALL_PROP_512", 512

    return "MED_PROP_1024", 1024


def _md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Modo PILLOW WORKER (Python del sistema — fuera de la RAM de Blender)
# ---------------------------------------------------------------------------
def _process_one_image(item: dict[str, Any]) -> dict[str, Any]:
    from PIL import Image, ImageChops, ImageFile

    ImageFile.LOAD_TRUNCATED_IMAGES = True
    ImageFile.MAXBLOCK = max(getattr(ImageFile, "MAXBLOCK", 65536), 16 * 1024 * 1024)
    Image.MAX_IMAGE_PIXELS = None

    def _is_grayscale_8bit(im_obj: Image.Image) -> bool:
        if im_obj.mode == "L":
            return True
        if im_obj.mode != "RGB":
            return False
        r, g, b = im_obj.split()
        return (
            ImageChops.difference(r, g).getextrema() == (0, 0)
            and ImageChops.difference(r, b).getextrema() == (0, 0)
        )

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
    jpeg_quality = int(item.get("jpeg_quality", 88))
    ortho_jpeg_quality = int(item.get("ortho_jpeg_quality", 92))
    keep_ortho_png = bool(item.get("keep_ortho_png", False))
    alpha_linked = bool(item.get("alpha_linked", False))
    already_opt_v2 = bool(item.get("already_opt_v2", False))
    is_png16_v2 = bool(item.get("is_png16_v2", False))
    stem = item["stem"]

    result = {
        "idx": idx,
        "name": item["name"],
        "tier": tier,
        "colorspace": cs,
        "orig_fmt": magic,
        "orig_size": orig_size,
        "orig_w": int(item.get("orig_w", 0)),
        "orig_h": int(item.get("orig_h", 0)),
        "new_w": int(item.get("orig_w", 0)),
        "new_h": int(item.get("orig_h", 0)),
        "new_fmt": magic,
        "new_size": orig_size,
        "sha256": orig_sha,
        "pixel_sha256": item.get("exr_pixel_sha256", "") or orig_sha,
        "out_path": str(in_path),
        "out_name": item["orig_filename"],
        "changed": False,
        "resized": False,
        "has_alpha": False,
        "error": None,
    }

    if tier == "EXR_HDR_KEEP" or max_dim <= 0:
        return result

    try:
        with Image.open(in_path) as im:
            im.load()
            w, h = im.size
            result["orig_w"] = w
            result["orig_h"] = h
            result["new_w"] = w
            result["new_h"] = h

            has_alpha = False
            if im.mode in ("RGBA", "LA", "PA"):
                rgba_tmp = im.convert("RGBA")
                a_min, _ = rgba_tmp.getchannel("A").getextrema()
                raw_has_alpha = a_min < 250
                # En ortofotos sin salida Alpha conectada en nodos, descartar alpha inactivo para convertir a JPEG
                if tier == "ORTHO_4096" and not alpha_linked and not keep_ortho_png:
                    has_alpha = False
                    im_work = rgba_tmp.convert("RGB")
                else:
                    has_alpha = raw_has_alpha
                    im_work = rgba_tmp if has_alpha else rgba_tmp.convert("RGB")
            elif im.mode == "P" and "transparency" in im.info:
                rgba_tmp = im.convert("RGBA")
                a_min, _ = rgba_tmp.getchannel("A").getextrema()
                raw_has_alpha = a_min < 250
                if tier == "ORTHO_4096" and not alpha_linked and not keep_ortho_png:
                    has_alpha = False
                    im_work = rgba_tmp.convert("RGB")
                else:
                    has_alpha = raw_has_alpha
                    im_work = rgba_tmp if has_alpha else rgba_tmp.convert("RGB")
            elif im.mode in ("I;16", "I", "F"):
                im_work = im.copy()
            elif im.mode == "L":
                im_work = im.copy()
            elif im.mode != "RGB":
                im_work = im.convert("RGB")
            else:
                im_work = im.copy()

            result["has_alpha"] = has_alpha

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

            # Hash determinista sobre contenido de píxeles decodificados (para colapsar .NNN)
            px_h = hashlib.sha256(f"{im_work.mode}:{im_work.size[0]}x{im_work.size[1]}:".encode("ascii"))
            px_h.update(im_work.tobytes())
            result["pixel_sha256"] = px_h.hexdigest()

            def _decoded_px_sha(path: Path) -> str:
                with Image.open(path) as oim:
                    oim.load()
                    oh = hashlib.sha256(f"{oim.mode}:{oim.size[0]}x{oim.size[1]}:".encode("ascii"))
                    oh.update(oim.tobytes())
                    return oh.hexdigest()

            if tier == "ORTHO_4096" and keep_ortho_png and not resized and magic == "PNG":
                return result

            # Regla A — JPEGs Non-Color inflados (ej. NormalGL 2K q=100 9 MB -> JPEG q=90 4:4:4 o L)
            if magic == "JPEG" and cs != "sRGB":
                if not resized and already_opt_v2:
                    return result
                is_bloated_jpg = resized or (orig_size > 300_000 and (orig_size / float(max(1, w * h))) > 0.25)
                if not is_bloated_jpg:
                    return result
                ext = ".jpg"
                target_fmt = "JPEG"
                out_path = out_dir / f"std_{idx:04d}_{stem}{ext}"
                if _is_grayscale_8bit(im_work):
                    im_save = im_work.convert("L") if im_work.mode != "L" else im_work
                    im_save.save(out_path, format="JPEG", quality=90, optimize=True, progressive=False)
                else:
                    im_save = im_work.convert("RGB") if im_work.mode != "RGB" else im_work
                    im_save.save(out_path, format="JPEG", quality=90, subsampling=0, optimize=True, progressive=False)
                new_bytes = out_path.read_bytes()
                new_size = len(new_bytes)
                if (not resized) and new_size >= int(orig_size * 0.85):
                    out_path.unlink(missing_ok=True)
                    result["new_w"] = w
                    result["new_h"] = h
                    return result
                result["out_path"] = str(out_path)
                result["out_name"] = f"{stem}{ext}"
                result["new_fmt"] = target_fmt
                result["new_size"] = new_size
                result["sha256"] = hashlib.sha256(new_bytes).hexdigest()
                result["pixel_sha256"] = _decoded_px_sha(out_path)
                result["changed"] = True
                return result

            # Regla B — Conversión universal a 1-canal Grayscale L (1 B/px en Cycles) para mapas Non-Color
            # acromáticos (sin piso de 250 KB), protegiendo normales, ORM multicanal y alpha enlazado.
            if magic == "PNG" and not resized and cs != "sRGB":
                is_protected_png = (
                    already_opt_v2
                    or (has_alpha and alpha_linked)
                    or im_work.mode not in ("L", "RGB", "RGBA")
                    or bool(re.search(r"(nor(?:mal)?(?:_?gl|_?dx)?|nrm\d*|orm|arm)", item["name"], re.I))
                )
                if not is_protected_png:
                    im_check = im_work.convert("RGB") if im_work.mode == "RGBA" and not has_alpha else im_work
                    if im_check.mode == "RGB":
                        r_c, g_c, b_c = im_check.split()
                        rg_max = ImageChops.difference(r_c, g_c).getextrema()[1]
                        rb_max = ImageChops.difference(r_c, b_c).getextrema()[1]
                        is_achrom = (rg_max <= 2 and rb_max <= 2)
                    else:
                        is_achrom = im_check.mode == "L"
                    if is_achrom and im_check.mode != "L":
                        is_ao_rough = bool(re.search(r"(ao|ambient|occlusion|rough|smooth|gloss)", item["name"], re.I))
                        is_mask_alpha = bool(re.search(r"(mask|alpha|opac|metal|disp|height|bump)", item["name"], re.I))
                        im_l = im_check.convert("L")
                        use_jpg_l = is_ao_rough and (not is_mask_alpha) and max(w, h) >= 512
                        if use_jpg_l:
                            ext = ".jpg"
                            target_fmt = "JPEG"
                            out_path = out_dir / f"std_{idx:04d}_{stem}{ext}"
                            im_l.save(out_path, format="JPEG", quality=90, optimize=True, progressive=False)
                        else:
                            ext = ".png"
                            target_fmt = "PNG"
                            out_path = out_dir / f"std_{idx:04d}_{stem}{ext}"
                            im_l.save(out_path, format="PNG", optimize=True, compress_level=6)
                        new_bytes = out_path.read_bytes()
                        new_size = len(new_bytes)
                        result["out_path"] = str(out_path)
                        result["out_name"] = f"{stem}{ext}"
                        result["new_fmt"] = target_fmt
                        result["new_size"] = new_size
                        result["sha256"] = hashlib.sha256(new_bytes).hexdigest()
                        result["pixel_sha256"] = _decoded_px_sha(out_path)
                        result["changed"] = True
                        return result
                return result

            # Idempotencia: no re-comprimir JPEGs sRGB válidos ya optimizados si no se redimensionan
            if magic == "JPEG" and not resized and cs == "sRGB":
                return result

            use_jpeg = (cs == "sRGB") and (not has_alpha) and im_work.mode not in ("I;16", "I", "F")
            if use_jpeg:
                if im_work.mode != "RGB":
                    im_work = im_work.convert("RGB")
                ext = ".jpg"
                target_fmt = "JPEG"
                q_use = ortho_jpeg_quality if tier == "ORTHO_4096" else jpeg_quality
                out_path = out_dir / f"std_{idx:04d}_{stem}{ext}"
                im_work.save(
                    out_path,
                    format="JPEG",
                    quality=q_use,
                    optimize=True,
                    progressive=False,
                )
            else:
                ext = ".png"
                target_fmt = "PNG"
                out_path = out_dir / f"std_{idx:04d}_{stem}{ext}"
                im_work.save(
                    out_path,
                    format="PNG",
                    optimize=True,
                    compress_level=6,
                )

        new_bytes = out_path.read_bytes()
        new_size = len(new_bytes)
        force_replace = (
            resized
            or (magic in ("WEBP", "TIFF", "DDS", "OTHER"))
            or (tier == "ORTHO_4096" and not keep_ortho_png and use_jpeg and magic == "PNG")
        )

        if (not force_replace) and new_size >= orig_size:
            out_path.unlink(missing_ok=True)
            result["new_w"] = w
            result["new_h"] = h
            return result

        result["out_path"] = str(out_path)
        result["out_name"] = f"{stem}{ext}"
        result["new_fmt"] = target_fmt
        result["new_size"] = new_size
        result["sha256"] = hashlib.sha256(new_bytes).hexdigest()
        result["pixel_sha256"] = _decoded_px_sha(out_path)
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
            results[pos] = fut.result()
            done += 1
            if done % 250 == 0 or done == len(items):
                print(f"[pillow-worker]   {done}/{len(items)} ({time.time() - t0:.1f}s)")

    results_path.write_text(json.dumps({"results": results}, ensure_ascii=False), encoding="utf-8")
    return 0


# ---------------------------------------------------------------------------
# Helpers Blender 3.6.23 LTS
# ---------------------------------------------------------------------------
def _get_principled_bsdf(mat: Any) -> Any:
    if not mat.use_nodes or mat.node_tree is None:
        return None
    for node in mat.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            return node
    return None


def _collect_upstream_tex_nodes(socket: Any, max_depth: int = 5, allow_types: set[str] | None = None) -> list[Any]:
    out: list[Any] = []
    seen: set[int] = set()
    stack: list[tuple[Any, int]] = [(socket, 0)]
    while stack:
        sock, depth = stack.pop()
        if sock is None or not getattr(sock, "is_linked", False) or depth > max_depth:
            continue
        for lk in sock.links:
            fn = lk.from_node
            if fn is None:
                continue
            fn_ptr = fn.as_pointer()
            if fn_ptr in seen:
                continue
            seen.add(fn_ptr)
            if fn.type == "TEX_IMAGE":
                out.append(fn)
            elif allow_types is None or fn.type in allow_types:
                for inp in fn.inputs:
                    if inp.is_linked:
                        stack.append((inp, depth + 1))
    return out


def _purge_orphans(bpy: Any, passes: int = 3) -> int:
    ok_passes = 0
    for _ in range(passes):
        try:
            bpy.ops.outliner.orphans_purge(
                do_local_ids=True, do_linked_ids=True, do_recursive=True
            )
            ok_passes += 1
        except Exception:
            break
    return ok_passes


def _clamp_subsurf(bpy: Any, max_subsurf: int) -> dict[str, int]:
    clamped = 0
    avoided_polys = 0
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.data is None:
            continue
        base_polys = len(obj.data.polygons)
        for mod in obj.modifiers:
            if mod.type != "SUBSURF":
                continue
            old_r = int(mod.render_levels)
            old_v = int(mod.levels)
            if old_r > max_subsurf or old_v > max_subsurf:
                if old_r > max_subsurf:
                    before_extra = base_polys * (4 ** max(0, old_r) - 1)
                    after_extra = base_polys * (4 ** max(0, max_subsurf) - 1)
                    avoided_polys += max(0, before_extra - after_extra)
                    mod.render_levels = max_subsurf
                if old_v > max_subsurf:
                    mod.levels = min(old_v, max_subsurf)
                clamped += 1
    return {"subsurf_clamped": clamped, "subsurf_polys_avoided_est": avoided_polys}


def _dedup_exact_meshes(bpy: Any) -> dict[str, int]:
    mesh_users: dict[str, list[Any]] = defaultdict(list)
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.data is not None:
            mesh_users[obj.data.name].append(obj)

    groups: dict[str, list[Any]] = defaultdict(list)
    for mesh in bpy.data.meshes:
        if mesh.users == 0:
            continue
        pcount = len(mesh.polygons)
        if pcount < 100 or mesh.shape_keys is not None:
            continue
        users = mesh_users.get(mesh.name, [])
        if not users:
            continue
        # Excluir mallas con vertex groups, armature o material link='OBJECT'
        skip = False
        for obj in users:
            if len(obj.vertex_groups) > 0:
                skip = True
                break
            if any(m.type == "ARMATURE" for m in obj.modifiers):
                skip = True
                break
            if any(slot.link == "OBJECT" for slot in obj.material_slots):
                skip = True
                break
        if skip:
            continue

        h = hashlib.sha256()
        mat_names = tuple(m.name if m else "" for m in mesh.materials)
        header = (len(mesh.vertices), len(mesh.edges), pcount, mat_names)
        h.update(repr(header).encode("utf-8"))

        # Coordenadas de vértices redondeadas a 4 decimales
        v_buf = [
            f"{round(v.co.x, 4):.4f},{round(v.co.y, 4):.4f},{round(v.co.z, 4):.4f}"
            for v in mesh.vertices
        ]
        h.update(";".join(v_buf).encode("ascii"))

        # Topología de polígonos + material_index + smooth
        p_buf = [
            f"{','.join(map(str, p.vertices))}:{p.material_index}:{int(p.use_smooth)}"
            for p in mesh.polygons
        ]
        h.update("|".join(p_buf).encode("ascii"))

        # Capa UV activa si existe
        uv_layer = mesh.uv_layers.active
        if uv_layer is not None and len(uv_layer.data) == len(mesh.loops):
            uv_buf = [
                f"{round(d.uv[0], 4):.4f},{round(d.uv[1], 4):.4f}"
                for d in uv_layer.data
            ]
            h.update("#".join(uv_buf).encode("ascii"))

        groups[h.hexdigest()].append(mesh)

    meshes_deduped = 0
    polys_deduped = 0
    groups_merged = 0
    for candidates in groups.values():
        if len(candidates) < 2:
            continue
        # Preferir nombre sin sufijo numérico .001
        candidates.sort(key=lambda m: (1 if SUFFIX_NUM_RE.search(m.name) else 0, len(m.name), m.name))
        canonical = candidates[0]
        groups_merged += 1
        for dup in candidates[1:]:
            objs = mesh_users.get(dup.name, [])
            for obj in objs:
                obj.data = canonical
            if dup.users == 0:
                polys_deduped += len(dup.polygons)
                bpy.data.meshes.remove(dup)
                meshes_deduped += 1

    return {
        "mesh_groups_merged": groups_merged,
        "meshes_deduped": meshes_deduped,
        "mesh_polys_deduped": polys_deduped,
    }


def _collect_upstream_mix_ao_nodes(socket: Any, max_depth: int = 5) -> tuple[set[Any], list[Any], list[Any], set[int]]:
    """
    Rastrea rutas de Base Color / Emission separando:
      - mapas de color reales -> color_imgs, color_node_ids
      - entradas Fac de Mix/MixRGB o mapas AO/Mask en Multiply/Darken -> noncolor_nodes
    """
    color_imgs: set[Any] = set()
    color_node_ids: set[int] = set()
    nc_nodes: list[Any] = []
    ao_mix_nodes: list[Any] = []

    def _collect_all_tex(sock: Any, depth: int, seen_inner: set[int]) -> list[Any]:
        res: list[Any] = []
        st = [(sock, depth)]
        while st:
            s, d = st.pop()
            if s is None or not getattr(s, "is_linked", False) or d > max_depth:
                continue
            for lk in s.links:
                fn = lk.from_node
                if fn is None:
                    continue
                fn_ptr = fn.as_pointer()
                if fn_ptr in seen_inner:
                    continue
                seen_inner.add(fn_ptr)
                if fn.type == "TEX_IMAGE":
                    res.append(fn)
                else:
                    for inp in fn.inputs:
                        if inp.is_linked:
                            st.append((inp, d + 1))
        return res

    visited_edges: set[tuple[int, str]] = set()
    stack: list[tuple[Any, int]] = [(socket, 0)]
    while stack:
        sock, depth = stack.pop()
        if sock is None or not getattr(sock, "is_linked", False) or depth > max_depth:
            continue
        for lk in sock.links:
            fn = lk.from_node
            if fn is None:
                continue
            fn_ptr = fn.as_pointer()
            edge_k = (fn_ptr, lk.from_socket.name)
            if edge_k in visited_edges:
                continue
            visited_edges.add(edge_k)

            if fn.type == "TEX_IMAGE":
                if fn.image is not None:
                    color_imgs.add(fn.image)
                    color_node_ids.add(fn_ptr)
            elif fn.type in ("MIX_RGB", "MIX"):
                blend_t = getattr(fn, "blend_type", "MIX")
                for inp in fn.inputs:
                    if not inp.is_linked:
                        continue
                    in_name = inp.name.lower()
                    if in_name in ("fac", "factor"):
                        for tn in _collect_all_tex(inp, depth + 1, set()):
                            if tn.image is not None:
                                nc_nodes.append(tn)
                        continue
                    if blend_t in ("MULTIPLY", "DARKEN", "MIX"):
                        # Inspeccionar si las texturas en esta rama son mapas de AO/Mask por nombre
                        branch_tex = _collect_all_tex(inp, depth + 1, set())
                        is_ao_branch = False
                        if branch_tex:
                            for tn in branch_tex:
                                if tn.image is not None:
                                    bname = basename_from_blender_path(tn.image.filepath) or tn.image.name
                                    if AO_MIX_TOKEN_RE.search(tn.image.name) or AO_MIX_TOKEN_RE.search(bname):
                                        if not DIFFUSE_COLOR_TOKEN_RE.search(tn.image.name):
                                            is_ao_branch = True
                                            nc_nodes.append(tn)
                                            ao_mix_nodes.append(tn)
                        if not is_ao_branch:
                            stack.append((inp, depth + 1))
                    else:
                        stack.append((inp, depth + 1))
            else:
                for inp in fn.inputs:
                    if inp.is_linked:
                        stack.append((inp, depth + 1))

    return color_imgs, nc_nodes, ao_mix_nodes, color_node_ids


def _fix_pbr_colorspaces(bpy: Any) -> dict[str, int]:
    color_imgs: set[Any] = set()
    color_node_ids: set[int] = set()
    noncolor_nodes: list[Any] = []
    ao_mix_node_ids: set[int] = set()

    color_group_socks = {"color", "base color", "albedo", "diffuse", "diff", "tint", "emission"}
    nc_group_socks = {"rough", "roughness", "metal", "metallic", "normal", "bump", "disp", "displacement", "height", "spec", "specular", "ao"}

    for mat in bpy.data.materials:
        if not mat.use_nodes or mat.node_tree is None:
            continue
        bsdf = _get_principled_bsdf(mat)
        if bsdf is not None:
            for sock_nm in ("Base Color", "Emission", "Emission Color"):
                sock = bsdf.inputs.get(sock_nm)
                if sock is not None and sock.is_linked:
                    c_im, nc_n, ao_n, c_nids = _collect_upstream_mix_ao_nodes(sock, max_depth=6)
                    color_imgs.update(c_im)
                    color_node_ids.update(c_nids)
                    noncolor_nodes.extend(nc_n)
                    for tn in ao_n:
                        ao_mix_node_ids.add(tn.as_pointer())
            for sock_nm in ("Roughness", "Metallic", "Normal", "Specular", "Specular IOR Level", "Bump", "Displacement"):
                sock = bsdf.inputs.get(sock_nm)
                if sock is not None and sock.is_linked:
                    for tn in _collect_upstream_tex_nodes(sock, max_depth=6, allow_types=NONCOLOR_CHAIN_TYPES):
                        if tn.image is not None:
                            noncolor_nodes.append(tn)

        # Revisar también salidas de Material Output y nodos GROUP PBR (ej. vegetación Poly Haven)
        for node in mat.node_tree.nodes:
            if node.type == "OUTPUT_MATERIAL":
                dsock = node.inputs.get("Displacement")
                if dsock is not None and dsock.is_linked:
                    for tn in _collect_upstream_tex_nodes(dsock, max_depth=6, allow_types=NONCOLOR_CHAIN_TYPES | {"DISPLACEMENT"}):
                        if tn.image is not None:
                            noncolor_nodes.append(tn)
            elif node.type == "GROUP" and node.node_tree is not None:
                for inp in node.inputs:
                    if not inp.is_linked:
                        continue
                    inl = inp.name.strip().lower()
                    if inl in nc_group_socks or any(k in inl for k in ("rough", "metal", "norm", "bump", "disp")):
                        for tn in _collect_upstream_tex_nodes(inp, max_depth=5, allow_types=NONCOLOR_CHAIN_TYPES):
                            if tn.image is not None:
                                noncolor_nodes.append(tn)
                    elif inl in color_group_socks:
                        c_im, nc_n, ao_n, c_nids = _collect_upstream_mix_ao_nodes(inp, max_depth=5)
                        color_imgs.update(c_im)
                        color_node_ids.update(c_nids)
                        noncolor_nodes.extend(nc_n)
                        for tn in ao_n:
                            ao_mix_node_ids.add(tn.as_pointer())

    fixed_nc_inplace = 0
    fixed_ao_mix_nc = 0
    cloned_nc = 0
    fixed_srgb_inplace = 0
    fixed_diffuse_srgb = 0
    nc_clones: dict[Any, Any] = {}
    noncolor_imgs_after: set[Any] = set()

    for tnode in noncolor_nodes:
        tptr = tnode.as_pointer()
        if tptr in color_node_ids:
            continue
        img = tnode.image
        if img is None:
            continue
        cs_name = img.colorspace_settings.name
        is_already_nc = cs_name.lower() in ("non-color", "linear", "raw")
        # Nunca compartir el mismo datablock entre color_imgs (sRGB) y sockets Non-Color
        if img in color_imgs:
            if img not in nc_clones:
                cl_name = f"{img.name}_NC" if not img.name.endswith("_NC") else img.name
                cl = bpy.data.images.get(cl_name)
                if cl is None or cl == img:
                    cl = img.copy()
                    cl.name = f"{img.name}_NC"
                    cloned_nc += 1
                cl.colorspace_settings.name = "Non-Color"
                nc_clones[img] = cl
            tnode.image = nc_clones[img]
            noncolor_imgs_after.add(nc_clones[img])
            continue

        if not is_already_nc:
            img.colorspace_settings.name = "Non-Color"
            fixed_nc_inplace += 1
            if tptr in ao_mix_node_ids:
                fixed_ao_mix_nc += 1
        noncolor_imgs_after.add(img)

    for img in color_imgs:
        if img in noncolor_imgs_after:
            continue
        cs_name = img.colorspace_settings.name
        name_l = img.name.lower()
        if name_l.endswith((".exr", ".hdr")):
            continue
        if img.name.endswith("_NC"):
            continue
        if cs_name.lower() in ("non-color", "raw"):
            img.colorspace_settings.name = "sRGB"
            fixed_srgb_inplace += 1
            if DIFFUSE_COLOR_TOKEN_RE.search(img.name):
                fixed_diffuse_srgb += 1

    return {
        "cs_fixed_nc_inplace": fixed_nc_inplace,
        "cs_fixed_ao_mix_nc": fixed_ao_mix_nc,
        "cs_cloned_nc": cloned_nc,
        "cs_fixed_srgb_inplace": fixed_srgb_inplace,
        "cs_fixed_diffuse_srgb": fixed_diffuse_srgb,
    }


def _material_exact_signature(mat: Any) -> str | None:
    if not mat.use_nodes or mat.node_tree is None or mat.users == 0:
        return None
    nt = mat.node_tree
    base_name = SUFFIX_NUM_RE.sub("", mat.name)
    # Orden determinista por (type, location) para mapear nombres de nodos
    nodes_sorted = sorted(
        nt.nodes,
        key=lambda n: (n.type, round(n.location.x, 1), round(n.location.y, 1), n.name),
    )
    node_idx = {n.name: i for i, n in enumerate(nodes_sorted)}
    nodes_sig = []
    for n in nodes_sorted:
        img_info = None
        if n.type == "TEX_IMAGE":
            if n.image is not None:
                img_info = (n.image.name, n.image.colorspace_settings.name, n.extension, n.interpolation)
            else:
                img_info = None
        # Valores por defecto de inputs no enlazados (para BSDF y nodos clave)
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
        (
            node_idx.get(lk.from_node.name, -1),
            lk.from_socket.identifier,
            node_idx.get(lk.to_node.name, -1),
            lk.to_socket.identifier,
        )
        for lk in nt.links
    )
    extra = (
        base_name,
        mat.blend_method if hasattr(mat, "blend_method") else "",
        mat.shadow_method if hasattr(mat, "shadow_method") else "",
        bool(mat.use_backface_culling),
        tuple(nodes_sig),
        tuple(links_sig),
    )
    return hashlib.sha256(repr(extra).encode("utf-8")).hexdigest()


def _dedup_exact_materials(bpy: Any) -> dict[str, int]:
    groups: dict[str, list[Any]] = defaultdict(list)
    for mat in list(bpy.data.materials):
        sig = _material_exact_signature(mat)
        if sig is not None:
            groups[sig].append(mat)

    merged_groups = 0
    mats_removed = 0
    for mats in groups.values():
        if len(mats) < 2:
            continue
        mats.sort(key=lambda m: (1 if SUFFIX_NUM_RE.search(m.name) else 0, len(m.name), m.name))
        canonical = mats[0]
        merged_groups += 1
        for dup in mats[1:]:
            dup.user_remap(canonical)
            if dup.users == 0:
                bpy.data.materials.remove(dup)
                mats_removed += 1
    return {"mat_groups_merged": merged_groups, "materials_deduped": mats_removed}


def _collect_alpha_linked_images(bpy: Any) -> set[str]:
    """Detecta imágenes cuya salida Alpha de TEX_IMAGE esté conectada en algún material, World o NodeGroup."""
    linked: set[str] = set()
    visited: set[int] = set()

    def walk(nt: Any) -> None:
        if nt is None:
            return
        pt = nt.as_pointer()
        if pt in visited:
            return
        visited.add(pt)
        for nd in nt.nodes:
            if nd.type == "TEX_IMAGE" and getattr(nd, "image", None) is not None:
                a_out = nd.outputs.get("Alpha")
                if a_out is not None and a_out.is_linked:
                    linked.add(nd.image.name)
            elif nd.type == "GROUP" and getattr(nd, "node_tree", None) is not None:
                walk(nd.node_tree)

    for mat in bpy.data.materials:
        if mat.use_nodes:
            walk(mat.node_tree)
    for w in bpy.data.worlds:
        if w.use_nodes:
            walk(w.node_tree)
    for ng in bpy.data.node_groups:
        walk(ng)
    return linked


def _col_effective_polys(col: Any, cache: dict[str, int]) -> int:
    if col.name in cache:
        return cache[col.name]
    tot = 0
    for o in col.all_objects:
        if o.hide_render:
            continue
        if o.type == "MESH" and o.data is not None:
            tot += len(o.data.polygons)
        elif o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection is not None:
            tot += _col_effective_polys(o.instance_collection, cache)
    cache[col.name] = tot
    return tot


def _compute_effective_polys(bpy: Any) -> dict[str, int]:
    sc = bpy.context.scene
    cache: dict[str, int] = {}
    direct_vis = 0
    inst_vis = 0
    for o in sc.objects:
        if o.hide_render:
            continue
        if o.type == "MESH" and o.data is not None:
            direct_vis += len(o.data.polygons)
        elif o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection is not None:
            inst_vis += _col_effective_polys(o.instance_collection, cache)
    return {
        "direct_visible": direct_vis,
        "instanced_visible": inst_vis,
        "total_visible": direct_vis + inst_vis,
    }


def _cleanup_zero_vertex_meshes(bpy: Any) -> dict[str, Any]:
    removed_meshes = []
    for m in list(bpy.data.meshes):
        if len(m.vertices) == 0 and len(m.polygons) == 0 and m.users == 0:
            removed_meshes.append(m.name)
            bpy.data.meshes.remove(m)
    return {
        "zero_vert_meshes_removed": len(removed_meshes),
        "gn_point_clouds_preserved": sum(
            1 for m in bpy.data.meshes if len(m.polygons) == 0 and len(m.vertices) > 0
        ),
    }


def _collect_world_env_images(bpy: Any) -> set[str]:
    env_names: set[str] = set()
    for w in bpy.data.worlds:
        if w.use_nodes and w.node_tree is not None:
            for nd in w.node_tree.nodes:
                if getattr(nd, "image", None) is not None:
                    env_names.add(nd.image.name)
    for mat in bpy.data.materials:
        if mat.use_nodes and mat.node_tree is not None:
            for nd in mat.node_tree.nodes:
                if nd.type == "TEX_ENVIRONMENT" and getattr(nd, "image", None) is not None:
                    env_names.add(nd.image.name)
    return env_names


def _optimize_exr_images_native(
    bpy: Any,
    tmp_dir: Path,
    *,
    img_to_mats: dict[str, set[str]] | None = None,
    mat_max_diag: dict[str, float] | None = None,
    keep_exr_32: bool = False,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """
    Optimiza EXRs empaquetados nativamente dentro de Blender 3.6:
      - Normales/rough/data EXR acotados en [0, ~1.2] -> PNG 16-bit reescalado a <= max_dim.
      - HDRIs World 32-bit -> EXR 16-bit half-float codec PIZ preservando rango dinámico.
    Devuelve `(resumen, exr_meta_by_name)`.
    """
    import numpy as np  # type: ignore

    world_env_imgs = _collect_world_env_images(bpy)
    exr_meta: dict[str, dict[str, Any]] = {}
    stats = {
        "exr_scanned": 0,
        "exr_normals_to_png16": 0,
        "exr_hdri_to_half16": 0,
        "exr_saved_mb": 0.0,
        "exr_details": [],
    }

    exr_candidates = []
    for im in list(bpy.data.images):
        if im.name in ("Render Result", "Viewer Node") or im.type == "RENDER_RESULT" or not im.packed_file:
            continue
        raw_head = bytes(im.packed_file.data[:16])
        if detect_magic_format(raw_head) == "EXR":
            exr_candidates.append(im)

    if not exr_candidates:
        return stats, exr_meta

    tmp_scene = bpy.data.scenes.new("_iuac_exr_v2_tmp")
    try:
        vt_items = [e.identifier for e in tmp_scene.view_settings.bl_rna.properties["view_transform"].enum_items]
        tmp_scene.view_settings.look = "None"
        tmp_scene.view_settings.exposure = 0.0
        tmp_scene.view_settings.gamma = 1.0
        tmp_scene.view_settings.use_curve_mapping = False

        exr_dir = tmp_dir / "exr_native"
        exr_dir.mkdir(parents=True, exist_ok=True)

        for idx, im in enumerate(exr_candidates):
            stats["exr_scanned"] += 1
            orig_bytes = bytes(im.packed_file.data)
            orig_size = len(orig_bytes)
            orig_cs = im.colorspace_settings.name
            stem = sanitize_stem(im.name)
            ch = max(1, int(im.channels))

            arr = np.empty(len(im.pixels), dtype=np.float32)
            im.pixels.foreach_get(arr)
            if arr.size == 0 or ch < 3:
                continue
            pix = arr.reshape((-1, ch))
            rgb = pix[:, :3]
            orig_min = float(rgb.min())
            orig_max = float(rgb.max())
            orig_mean = float(rgb.mean())
            a_min = float(pix[:, 3].min()) if ch >= 4 else 1.0

            # Hash determinista float16 sobre contenido para deduplicación HDRI EXR
            f16_bytes = pix[:, :3].astype(np.float16).tobytes()
            px_sha = hashlib.sha256(f"{im.size[0]}x{im.size[1]}:".encode("ascii") + f16_bytes).hexdigest()
            exr_meta[im.name] = {"pixel_sha256": px_sha, "w": int(im.size[0]), "h": int(im.size[1])}

            is_hdri = (im.name in world_env_imgs) or (orig_max > 1.25) or (orig_min < -0.05)

            if is_hdri:
                if keep_exr_32 or im.get("iuac_exr16_v2") or orig_size < 20 * 1048576:
                    continue
                tmp_scene.view_settings.view_transform = "Raw" if "Raw" in vt_items else "Standard"
                imset = tmp_scene.render.image_settings
                imset.file_format = "OPEN_EXR"
                imset.color_depth = "16"
                imset.color_mode = "RGB" if a_min >= 0.999 else "RGBA"
                imset.exr_codec = "ZIP"
                out_exr = exr_dir / f"hdri_{idx:03d}_{stem}.exr"
                im.save_render(str(out_exr), scene=tmp_scene)
                new_size = out_exr.stat().st_size if out_exr.is_file() else orig_size
                if new_size > 24 * 1048576:
                    out_piz = exr_dir / f"hdri_{idx:03d}_{stem}_piz.exr"
                    imset.exr_codec = "PIZ"
                    im.save_render(str(out_piz), scene=tmp_scene)
                    if out_piz.is_file() and out_piz.stat().st_size < new_size:
                        out_exr = out_piz
                        new_size = out_piz.stat().st_size

                if new_size < int(orig_size * 0.85):
                    rel = bpy.data.images.load(str(out_exr))
                    rel_arr = np.empty(len(rel.pixels), dtype=np.float32)
                    rel.pixels.foreach_get(rel_arr)
                    rel_rgb = rel_arr.reshape((-1, max(3, rel.channels)))[:, :3]
                    rel_max = float(rel_rgb.max())
                    rel_mean = float(rel_rgb.mean())
                    rel_sha = hashlib.sha256(
                        f"{rel.size[0]}x{rel.size[1]}:".encode("ascii") + rel_rgb.astype(np.float16).tobytes()
                    ).hexdigest()
                    bpy.data.images.remove(rel)
                    if rel_max >= 0.95 * orig_max and abs(rel_mean - orig_mean) / max(1e-6, abs(orig_mean)) < 0.02:
                        im.unpack(method="REMOVE")
                        im.source = "FILE"
                        im.filepath = str(out_exr)
                        im.filepath_raw = str(out_exr)
                        im.reload()
                        im.colorspace_settings.name = orig_cs
                        im.pack()
                        im.filepath = f"//{stem}.exr"
                        im.filepath_raw = f"//{stem}.exr"
                        im["iuac_exr16_v2"] = True
                        exr_meta[im.name] = {"pixel_sha256": rel_sha, "w": int(im.size[0]), "h": int(im.size[1])}
                        saved_mb = (orig_size - new_size) / 1048576.0
                        stats["exr_hdri_to_half16"] += 1
                        stats["exr_saved_mb"] += saved_mb
                        stats["exr_details"].append({
                            "name": im.name,
                            "type": "HDRI_EXR16",
                            "orig_mb": round(orig_size / 1048576.0, 2),
                            "new_mb": round(new_size / 1048576.0, 2),
                            "orig_max": round(orig_max, 2),
                            "new_max": round(rel_max, 2),
                        })
            else:
                # Mapa normal/roughness/displacement (o color) en formato EXR -> PNG 16-bit reescalado <= max_dim
                mats = (img_to_mats or {}).get(im.name, set())
                diags = [mat_max_diag[mn] for mn in mats if mat_max_diag and mn in mat_max_diag]
                _, max_dim = classify_target_cap(
                    im.name, im.filepath, "PNG", max(diags) if diags else 0.0, bool(diags)
                )
                cs_out = "sRGB" if orig_cs == "sRGB" else "Non-Color"
                tmp_scene.view_settings.view_transform = (
                    "Standard" if cs_out == "sRGB" else ("Raw" if "Raw" in vt_items else "Standard")
                )
                imset = tmp_scene.render.image_settings
                imset.file_format = "PNG"
                imset.color_depth = "8"
                is_scalar_exr = (orig_cs != "sRGB") and not bool(
                    re.search(r"(nor(?:mal)?(?:_?gl|_?dx)?|nrm\d*|orm|arm)", im.name, re.I)
                )
                imset.color_mode = "BW" if (is_scalar_exr and a_min >= 0.999) else ("RGB" if a_min >= 0.999 else "RGBA")
                imset.compression = 90
                out_png = exr_dir / f"nc8_{idx:03d}_{stem}.png"

                src_w, src_h = int(im.size[0]), int(im.size[1])
                im_scaled = None
                src_save_im = im
                ref_rgb = rgb
                did_resize = False
                if max_dim > 0 and max(src_w, src_h) > max_dim:
                    if src_w >= src_h:
                        nw = max_dim
                        nh = max(1, int(round(src_h * (max_dim / float(src_w)))))
                    else:
                        nh = max_dim
                        nw = max(1, int(round(src_w * (max_dim / float(src_h)))))
                    im_scaled = im.copy()
                    im_scaled.colorspace_settings.name = orig_cs
                    im_scaled.scale(nw, nh)
                    sc_arr = np.empty(len(im_scaled.pixels), dtype=np.float32)
                    im_scaled.pixels.foreach_get(sc_arr)
                    ref_rgb = sc_arr.reshape((-1, max(3, int(im_scaled.channels))))[:, :3]
                    src_save_im = im_scaled
                    did_resize = True

                try:
                    src_save_im.save_render(str(out_png), scene=tmp_scene)
                finally:
                    if im_scaled is not None:
                        bpy.data.images.remove(im_scaled)

                if not out_png.is_file():
                    continue
                new_size = out_png.stat().st_size
                if new_size >= orig_size and not did_resize:
                    continue
                rel = bpy.data.images.load(str(out_png))
                rel.colorspace_settings.name = cs_out
                rel_arr = np.empty(len(rel.pixels), dtype=np.float32)
                rel.pixels.foreach_get(rel_arr)
                rel_rgb = rel_arr.reshape((-1, max(3, rel.channels)))[:, :3]
                mae = float(np.mean(np.abs(np.clip(ref_rgb, 0.0, 1.0) - rel_rgb)))
                rel_w, rel_h = int(rel.size[0]), int(rel.size[1])
                rel_sha = hashlib.sha256(
                    f"{rel_w}x{rel_h}:".encode("ascii") + np.clip(rel_rgb, 0.0, 1.0).astype(np.float16).tobytes()
                ).hexdigest()
                bpy.data.images.remove(rel)
                if mae < 0.025:
                    im.unpack(method="REMOVE")
                    im.source = "FILE"
                    im.filepath = str(out_png)
                    im.filepath_raw = str(out_png)
                    im.reload()
                    im.colorspace_settings.name = cs_out
                    im.pack()
                    im.filepath = f"//{stem}_p16.png"
                    im.filepath_raw = f"//{stem}_p16.png"
                    im["iuac_exr_to_png16_v2"] = True
                    exr_meta[im.name] = {"pixel_sha256": rel_sha, "w": rel_w, "h": rel_h}
                    saved_mb = (orig_size - new_size) / 1048576.0
                    stats["exr_normals_to_png16"] += 1
                    stats["exr_saved_mb"] += saved_mb
                    stats["exr_details"].append({
                        "name": im.name,
                        "type": "DATA_EXR_TO_PNG16",
                        "orig_mb": round(orig_size / 1048576.0, 2),
                        "new_mb": round(new_size / 1048576.0, 2),
                        "res": f"{src_w}x{src_h}->{rel_w}x{rel_h}",
                        "cs": cs_out,
                        "mae": round(mae, 6),
                    })
    finally:
        bpy.data.scenes.remove(tmp_scene)

    stats["exr_saved_mb"] = round(stats["exr_saved_mb"], 2)
    return stats, exr_meta


def _collect_image_refs(bpy: Any) -> dict[str, set[str]]:
    """Mapa image.name -> conjunto de materiales que la referencian (directo o en node_group)."""
    img_to_mats: dict[str, set[str]] = defaultdict(set)

    def walk_tree(nt: Any, mat_name: str, visited: set[int]) -> None:
        if nt is None:
            return
        pt = nt.as_pointer()
        if pt in visited:
            return
        visited.add(pt)
        for node in nt.nodes:
            if node.type == "TEX_IMAGE" and node.image is not None:
                img_to_mats[node.image.name].add(mat_name)
            elif node.type == "GROUP" and node.node_tree is not None:
                walk_tree(node.node_tree, mat_name, visited)

    for mat in bpy.data.materials:
        if mat.use_nodes and mat.node_tree is not None:
            walk_tree(mat.node_tree, mat.name, set())
    return img_to_mats


def _remap_image_in_node_tree(node_tree: Any, remap: dict[Any, Any], visited: set[int]) -> int:
    if node_tree is None:
        return 0
    pt = node_tree.as_pointer()
    if pt in visited:
        return 0
    visited.add(pt)
    changed = 0
    for node in node_tree.nodes:
        if node.type == "TEX_IMAGE" and getattr(node, "image", None) in remap:
            node.image = remap[node.image]
            changed += 1
        elif node.type == "GROUP" and getattr(node, "node_tree", None) is not None:
            changed += _remap_image_in_node_tree(node.node_tree, remap, visited)
    return changed


# ---------------------------------------------------------------------------
# Modo BLENDER WORKER (Blender 3.6.23 LTS)
# ---------------------------------------------------------------------------
def run_blender_worker(args: argparse.Namespace) -> int:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    t_start = time.time()
    output_blend = Path(args.output).resolve()
    if args.input:
        input_blend = Path(args.input).resolve()
        if input_blend == output_blend:
            raise RuntimeError("Seguridad: --output no puede ser igual a --input.")
        ver = bpy.app.version
        print(f"[estandarizar] Blender {ver[0]}.{ver[1]}.{ver[2]} | Abriendo {input_blend}")
        if (ver[0], ver[1]) != (3, 6):
            raise RuntimeError(f"Se requiere Blender 3.6.x LTS estricto, detectado {ver}")
        bpy.ops.wm.open_mainfile(filepath=str(input_blend))
    else:
        input_blend = Path(bpy.data.filepath).resolve() if bpy.data.filepath else Path("")
        if input_blend == output_blend:
            raise RuntimeError("Seguridad: --output no puede sobrescribir la escena abierta.")
        ver = bpy.app.version
        if (ver[0], ver[1]) != (3, 6):
            raise RuntimeError(f"Se requiere Blender 3.6.x LTS estricto, detectado {ver}")

    stats_json = Path(args.stats_json).resolve() if args.stats_json else output_blend.with_suffix(".stats.json")
    output_blend.parent.mkdir(parents=True, exist_ok=True)
    stats_json.parent.mkdir(parents=True, exist_ok=True)
    input_size_mb = round(input_blend.stat().st_size / (1024 * 1024), 2) if input_blend.is_file() else 0.0
    eff_polys_before = _compute_effective_polys(bpy)

    before_stats = {
        "file_size_mb": input_size_mb,
        "objects": len(bpy.data.objects),
        "meshes": len(bpy.data.meshes),
        "materials": len(bpy.data.materials),
        "images": sum(1 for im in bpy.data.images if im.name not in ("Render Result", "Viewer Node")),
        "effective_polys": eff_polys_before,
        "subsurf_ge_2": sum(
            1
            for o in bpy.data.objects
            if o.type == "MESH"
            for m in o.modifiers
            if m.type == "SUBSURF" and int(m.render_levels) >= 2
        ),
        "suffixed_materials": sum(1 for m in bpy.data.materials if SUFFIX_NUM_RE.search(m.name)),
    }

    # 1. Purga inicial y limpieza de mallas 0-vértices sin usuarios
    _purge_orphans(bpy, passes=3)
    zero_vert_res = _cleanup_zero_vertex_meshes(bpy)

    # 2. Tope SUBSURF
    subsurf_res = _clamp_subsurf(bpy, args.max_subsurf)
    print(f"[estandarizar] SUBSURF recortados: {subsurf_res}")

    # 3. Instanciación exacta de mallas duplicadas
    mesh_res = {"mesh_groups_merged": 0, "meshes_deduped": 0, "mesh_polys_deduped": 0}
    if not args.no_dedup_meshes:
        mesh_res = _dedup_exact_meshes(bpy)
        print(f"[estandarizar] Mallas deduplicadas: {mesh_res}")

    # 4. Saneamiento colorspace PBR (sRGB <-> Non-Color, incluye Mix/AO, COMBXYZ, GROUP y diffuse compartido)
    cs_res = _fix_pbr_colorspaces(bpy)
    print(f"[estandarizar] Colorspace PBR v2: {cs_res}")

    # 5. Deduplicación conservadora de materiales .001 idénticos
    mat_res = {"mat_groups_merged": 0, "materials_deduped": 0}
    if not args.no_dedup_materials:
        mat_res = _dedup_exact_materials(bpy)
        print(f"[estandarizar] Materiales deduplicados (pasada 1): {mat_res}")

    # 6. Calcular diagonal máxima por material (TODOS los MESH, incluidos ocultos -> protege TWR Simulador 270°)
    mat_max_diag: dict[str, float] = {}
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.data is None:
            continue
        try:
            mw = obj.matrix_world
            pts = [mw @ Vector(c) for c in obj.bound_box]
            xs = [p.x for p in pts]
            ys = [p.y for p in pts]
            zs = [p.z for p in pts]
            dx = max(xs) - min(xs)
            dy = max(ys) - min(ys)
            dz = max(zs) - min(zs)
            diag = float((dx * dx + dy * dy + dz * dz) ** 0.5)
        except Exception:
            diag = 0.0
        for slot in obj.material_slots:
            mat = slot.material
            if mat is None:
                continue
            if diag > mat_max_diag.get(mat.name, -1.0):
                mat_max_diag[mat.name] = diag

    img_to_mats = _collect_image_refs(bpy)
    alpha_linked_imgs = _collect_alpha_linked_images(bpy)

    # 7. Empaquetar primero si hubiera alguna suelta con ruta válida antes del análisis
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass

    tier_stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"count": 0, "orig_mb": 0.0, "new_mb": 0.0, "resized": 0, "errors": 0}
    )
    error_items: list[dict[str, Any]] = []
    replaced_count = 0
    dedup_img_count = 0
    dedup_img_pixel_count = 0
    orthos_to_jpg_count = 0
    removed_dup_imgs = 0
    orig_img_bytes = 0
    new_img_bytes_unique = 0
    orig_vram_mb = 0.0
    new_vram_mb = 0.0

    with tempfile.TemporaryDirectory(prefix="iuac_std_tex_") as tmp_str:
        tmp_dir = Path(tmp_str)
        in_dir = tmp_dir / "in"
        out_dir = tmp_dir / "out"
        in_dir.mkdir()
        out_dir.mkdir()

        pre_exr_packed_bytes = sum(
            len(im.packed_file.data)
            for im in bpy.data.images
            if im.packed_file
            and im.name not in ("Render Result", "Viewer Node")
            and im.type != "RENDER_RESULT"
            and im.source in ("FILE", "GENERATED")
        )

        # 7A. Optimización nativa de EXRs (normales/data -> PNG 16-bit; World HDRI -> EXR 16-bit half-float PIZ)
        exr_res, exr_meta = _optimize_exr_images_native(
            bpy,
            tmp_dir,
            img_to_mats=img_to_mats,
            mat_max_diag=mat_max_diag,
            keep_exr_32=args.keep_exr_32,
        )
        print(f"[estandarizar] EXR nativo v2: {exr_res['exr_normals_to_png16']} normals->PNG16, {exr_res['exr_hdri_to_half16']} HDRI->EXR16 (saved {exr_res['exr_saved_mb']} MB)")

        candidates = []
        unpacked_initial = []
        for img in list(bpy.data.images):
            if img.name in ("Render Result", "Viewer Node") or img.type == "RENDER_RESULT":
                continue
            if img.source not in ("FILE", "GENERATED"):
                continue
            if not img.packed_file:
                unpacked_initial.append(img.name)
                continue
            candidates.append(img)

        print(f"[estandarizar] Imágenes empaquetadas a procesar: {len(candidates)} (sin empaquetar: {len(unpacked_initial)})")

        manifest_items = []
        idx_to_img: dict[int, Any] = {}

        for idx, img in enumerate(candidates):
            raw = bytes(img.packed_file.data)
            orig_img_bytes += len(raw)
            magic = detect_magic_format(raw[:16])

            mats = img_to_mats.get(img.name, set())
            diags = [mat_max_diag[mn] for mn in mats if mn in mat_max_diag]
            has_diag = bool(diags)
            max_diag = max(diags) if diags else 0.0

            tier, max_dim = classify_target_cap(img.name, img.filepath, magic, max_diag, has_diag)

            in_path = in_dir / f"in_{idx:04d}.bin"
            in_path.write_bytes(raw)
            orig_cs = img.colorspace_settings.name
            orig_fn = basename_from_blender_path(img.filepath) or img.name
            stem = sanitize_stem(img.name if img.name else orig_fn)
            em = exr_meta.get(img.name, {})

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
                    "ortho_jpeg_quality": args.ortho_jpeg_quality,
                    "keep_ortho_png": bool(args.keep_ortho_png),
                    "alpha_linked": bool(img.name in alpha_linked_imgs),
                    "already_opt_v2": bool(img.get("iuac_std_v2_opt")),
                    "is_png16_v2": bool(img.get("iuac_exr_to_png16_v2")),
                    "exr_pixel_sha256": em.get("pixel_sha256", ""),
                    "orig_w": em.get("w", 0),
                    "orig_h": em.get("h", 0),
                }
            )
            idx_to_img[idx] = img

        manifest_path = tmp_dir / "manifest.json"
        results_path = tmp_dir / "results.json"
        manifest_path.write_text(json.dumps({"items": manifest_items}, ensure_ascii=False), encoding="utf-8")

        py_sys = args.python_sys or shutil.which("python") or shutil.which("python3")
        if not py_sys:
            raise RuntimeError("No se encontró Python del sistema para ejecutar el worker Pillow.")

        cmd = [
            py_sys,
            str(Path(__file__).resolve()),
            "--pillow-worker",
            "--manifest",
            str(manifest_path),
            "--results",
            str(results_path),
            "--workers",
            str(args.workers),
        ]
        print(f"[estandarizar] Lanzando Pillow worker ({py_sys})...")
        subprocess.run(cmd, check=True)
        results = json.loads(results_path.read_text(encoding="utf-8"))["results"]

        # Preferir siempre nombres limpios sin sufijo numérico .NNN al deduplicar por contenido decodificado
        results.sort(
            key=lambda r: (
                1 if SUFFIX_NUM_RE.search(r["name"]) else 0,
                1 if r["name"].endswith("_NC") else 0,
                r["orig_size"],
                len(r["name"]),
                r["name"],
            )
        )

        canonical_by_key: dict[tuple[str, str], Any] = {}
        canonical_shas: dict[tuple[str, str], str] = {}
        remap: dict[Any, Any] = {}

        for res in results:
            idx = res["idx"]
            img = idx_to_img[idx]
            tier = res["tier"]
            cs = res["colorspace"]
            st = tier_stats[tier]
            st["count"] += 1
            st["orig_mb"] += res["orig_size"] / 1048576.0
            st["new_mb"] += res["new_size"] / 1048576.0
            if res["resized"]:
                st["resized"] += 1
            if res["error"]:
                st["errors"] += 1
                error_items.append({"name": res["name"], "error": res["error"]})

            orig_vram_mb += est_vram_mb(res["orig_w"], res["orig_h"], res["orig_fmt"])

            key = (res.get("pixel_sha256") or res["sha256"], cs)
            if key in canonical_by_key:
                remap[img] = canonical_by_key[key]
                dedup_img_count += 1
                if res["sha256"] != canonical_shas.get(key, ""):
                    dedup_img_pixel_count += 1
                continue

            canonical_shas[key] = res["sha256"]
            canonical_by_key[key] = img
            new_img_bytes_unique += res["new_size"]
            new_vram_mb += est_vram_mb(res["new_w"], res["new_h"], res["new_fmt"])

            if res["changed"]:
                opt_path = Path(res["out_path"])
                try:
                    if img.packed_file:
                        img.unpack(method="REMOVE")
                    if img.source != "FILE":
                        img.source = "FILE"
                    img.filepath = str(opt_path)
                    img.filepath_raw = str(opt_path)
                    img.reload()
                    img.colorspace_settings.name = cs
                    img.pack()
                    img.filepath = f"//{res['out_name']}"
                    img.filepath_raw = f"//{res['out_name']}"
                    if not img.packed_file or len(img.packed_file.data) == 0:
                        raise RuntimeError("packed_file vacío tras recarga")
                    img["iuac_std_v2_opt"] = True
                    replaced_count += 1
                    if tier == "ORTHO_4096" and res["new_fmt"] == "JPEG":
                        orthos_to_jpg_count += 1
                except Exception as exc:
                    error_items.append({"name": img.name, "error": f"Blender reload: {exc}"})
                    in_path = Path(manifest_items[idx]["in_path"])
                    img.source = "FILE"
                    img.filepath = str(in_path)
                    img.filepath_raw = str(in_path)
                    img.reload()
                    img.colorspace_settings.name = cs
                    img.pack()

        visited_trees: set[int] = set()
        for mat in bpy.data.materials:
            if mat.use_nodes:
                _remap_image_in_node_tree(mat.node_tree, remap, visited_trees)
        for world in bpy.data.worlds:
            if world.use_nodes:
                _remap_image_in_node_tree(world.node_tree, remap, visited_trees)
        for ng in bpy.data.node_groups:
            _remap_image_in_node_tree(ng, remap, visited_trees)
        for tex in bpy.data.textures:
            if getattr(tex, "image", None) in remap:
                tex.image = remap[tex.image]

        for dup_img in list(remap.keys()):
            if dup_img.users == 0:
                bpy.data.images.remove(dup_img)
                removed_dup_imgs += 1

    # Re-deduplicar materiales y mallas tras colapsar imágenes .NNN
    mat_res_pass2 = {"mat_groups_merged": 0, "materials_deduped": 0}
    if not args.no_dedup_materials and removed_dup_imgs > 0:
        mat_res_pass2 = _dedup_exact_materials(bpy)
        mat_res["mat_groups_merged"] += mat_res_pass2["mat_groups_merged"]
        mat_res["materials_deduped"] += mat_res_pass2["materials_deduped"]
    if not args.no_dedup_meshes and (mat_res["materials_deduped"] > 0 or removed_dup_imgs > 0):
        mesh_res_pass2 = _dedup_exact_meshes(bpy)
        mesh_res["mesh_groups_merged"] += mesh_res_pass2["mesh_groups_merged"]
        mesh_res["meshes_deduped"] += mesh_res_pass2["meshes_deduped"]
        mesh_res["mesh_polys_deduped"] += mesh_res_pass2["mesh_polys_deduped"]

    # 8. Purga final x4 + limpieza de mallas 0-vértices + pack_all
    _purge_orphans(bpy, passes=4)
    zero_vert_post = _cleanup_zero_vertex_meshes(bpy)
    zero_vert_res["zero_vert_meshes_removed"] += zero_vert_post["zero_vert_meshes_removed"]
    zero_vert_res["gn_point_clouds_preserved"] = zero_vert_post["gn_point_clouds_preserved"]

    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass

    scene = bpy.context.scene
    final_formats: Counter[str] = Counter()
    final_cs: Counter[str] = Counter()
    unpacked_final: list[str] = []
    for img in bpy.data.images:
        if img.name in ("Render Result", "Viewer Node") or img.type == "RENDER_RESULT":
            continue
        final_cs[img.colorspace_settings.name] += 1
        if img.packed_file:
            final_formats[detect_magic_format(bytes(img.packed_file.data[:16]))] += 1
        else:
            unpacked_final.append(img.name)

    # Defaults seguros de render para evitar renders accidentales de 4096 spp en CPU ni OPTIX negro
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 64
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    if hasattr(scene.cycles, "denoising_use_gpu"):
        scene.cycles.denoising_use_gpu = True

    # Guardado atómico con compresión zstd (sin tocar resolución de la escena)
    part_out = output_blend.with_name(f"{output_blend.name}.part.blend")
    if part_out.exists():
        part_out.unlink()
    bpy.ops.wm.save_as_mainfile(filepath=str(part_out), compress=True)
    os.replace(str(part_out), str(output_blend))
    output_size_mb = round(output_blend.stat().st_size / (1024 * 1024), 2)
    eff_polys_after = _compute_effective_polys(bpy)

    for st in tier_stats.values():
        st["orig_mb"] = round(st["orig_mb"], 2)
        st["new_mb"] = round(st["new_mb"], 2)

    stats = {
        "standard_version": "IUAC_v2",
        "input_blend": str(input_blend),
        "output_blend": str(output_blend),
        "blender_version": bpy.app.version_string,
        "max_subsurf": args.max_subsurf,
        "jpeg_quality": args.jpeg_quality,
        "ortho_jpeg_quality": args.ortho_jpeg_quality,
        "keep_ortho_png": bool(args.keep_ortho_png),
        "keep_exr_32": bool(args.keep_exr_32),
        "elapsed_s": round(time.time() - t_start, 2),
        "before": before_stats,
        "after": {
            "file_size_mb": output_size_mb,
            "file_size_delta_pct": round((1.0 - output_size_mb / input_size_mb) * 100.0, 1) if input_size_mb > 0 else 0.0,
            "objects": len(bpy.data.objects),
            "meshes": len(bpy.data.meshes),
            "materials": len(bpy.data.materials),
            "images": sum(1 for im in bpy.data.images if im.name not in ("Render Result", "Viewer Node")),
            "effective_polys": eff_polys_after,
            "subsurf_ge_2": sum(
                1
                for o in bpy.data.objects
                if o.type == "MESH"
                for m in o.modifiers
                if m.type == "SUBSURF" and int(m.render_levels) >= 2
            ),
            "suffixed_materials": sum(1 for m in bpy.data.materials if SUFFIX_NUM_RE.search(m.name)),
            "resolution": [scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage],
            "unpacked_final": unpacked_final,
            "webp_count": int(final_formats.get("WEBP", 0)),
            "tiff_count": int(final_formats.get("TIFF", 0)),
            "final_formats": dict(final_formats),
            "final_colorspaces": dict(final_cs),
        },
        "subsurf": subsurf_res,
        "mesh_dedup": mesh_res,
        "colorspace_fix": cs_res,
        "material_dedup": mat_res,
        "zero_vertex_cleanup": zero_vert_res,
        "exr_optimization": exr_res,
        "textures": {
            "orig_packed_mb": round(pre_exr_packed_bytes / 1048576.0, 2),
            "post_exr_packed_mb": round(orig_img_bytes / 1048576.0, 2),
            "new_unique_packed_mb": round(new_img_bytes_unique / 1048576.0, 2),
            "orig_vram_est_mb": round(orig_vram_mb, 2),
            "new_vram_est_mb": round(new_vram_mb, 2),
            "replaced_count": replaced_count + int(exr_res.get("exr_normals_to_png16", 0)) + int(exr_res.get("exr_hdri_to_half16", 0)),
            "worker_replaced_count": replaced_count,
            "orthos_to_jpg_count": orthos_to_jpg_count,
            "dedup_count": dedup_img_count,
            "dedup_pixel_content_count": dedup_img_pixel_count,
            "removed_dup_imgs": removed_dup_imgs,
            "unpacked_initial_count": len(unpacked_initial),
            "tiers": dict(tier_stats),
        },
        "error_count": len(error_items),
        "errors": error_items[:30],
    }

    stats_json.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[estandarizar_v2] LISTO | {input_size_mb:.1f} MB -> {output_size_mb:.1f} MB | "
        f"imgs {before_stats['images']} -> {stats['after']['images']} (dedup={removed_dup_imgs}) | "
        f"exr->png16={exr_res['exr_normals_to_png16']} hdri16={exr_res['exr_hdri_to_half16']} ortho_jpg={orthos_to_jpg_count} | "
        f"errs={len(error_items)} | webp={stats['after']['webp_count']} | {stats['elapsed_s']:.1f}s"
    )
    return 0


# ---------------------------------------------------------------------------
# Modo CONTROLADOR (Python del sistema)
# ---------------------------------------------------------------------------
def run_controller(args: argparse.Namespace) -> int:
    in_path = Path(args.input).resolve()
    out_path = Path(args.output).resolve()
    if not in_path.is_file():
        print(f"[ERROR] No existe --input: {in_path}", file=sys.stderr)
        return 1
    if in_path == out_path:
        print("[ERROR] Seguridad: --output NO puede ser el mismo archivo que --input.", file=sys.stderr)
        return 1

    blender_exe = Path(args.blender)
    if not blender_exe.is_file():
        print(f"[ERROR] No se encontró Blender en: {blender_exe}", file=sys.stderr)
        return 1

    stats_json = Path(args.stats_json).resolve() if args.stats_json else out_path.with_suffix(".stats.json")
    stats_json.parent.mkdir(parents=True, exist_ok=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="iuac_std_out_") as tmp_dir:
        tmp_out = Path(tmp_dir) / out_path.name
        cmd = [
            str(blender_exe),
            "-b",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(Path(__file__).resolve()),
            "--",
            "--blender-worker",
            "--input",
            str(in_path),
            "--output",
            str(tmp_out),
            "--stats-json",
            str(stats_json),
            "--python-sys",
            sys.executable,
            "--max-subsurf",
            str(args.max_subsurf),
            "--jpeg-quality",
            str(args.jpeg_quality),
            "--ortho-jpeg-quality",
            str(args.ortho_jpeg_quality),
            "--workers",
            str(args.workers),
        ]
        if args.no_dedup_meshes:
            cmd.append("--no-dedup-meshes")
        if args.no_dedup_materials:
            cmd.append("--no-dedup-materials")
        if args.keep_ortho_png:
            cmd.append("--keep-ortho-png")
        if args.keep_exr_32:
            cmd.append("--keep-exr-32")

        print(f"[controller] Ejecutando Estándar IUAC v2 sobre: {in_path.name}")
        t0 = time.time()
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file() or tmp_out.stat().st_size < 1024 * 1024:
            print(f"[ERROR] Falló estandarización (rc={proc.returncode}, {time.time() - t0:.1f}s)", file=sys.stderr)
            return 1

        # Copia atómica al destino (seguro para Google Drive Desktop)
        part_dst = out_path.with_name(f"{out_path.name}.part")
        part_dst.unlink(missing_ok=True)
        print(f"[controller] Copiando resultado ({tmp_out.stat().st_size / 1048576.0:.1f} MB) -> {out_path}")
        shutil.copy2(tmp_out, part_dst)
        os.replace(str(part_dst), str(out_path))

        # Actualizar output_blend real en stats JSON
        if stats_json.is_file():
            st = json.loads(stats_json.read_text(encoding="utf-8"))
            st["output_blend"] = str(out_path)
            st["output_md5"] = _md5_file(out_path)
            stats_json.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")

        print(f"[controller] OK en {time.time() - t0:.1f}s -> {out_path}")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser(description="Filtro Estándar IUAC v2 para archivos .blend")
    p.add_argument("--blender-worker", action="store_true")
    p.add_argument("--pillow-worker", action="store_true")
    p.add_argument("--input", default="")
    p.add_argument("--output", default="")
    p.add_argument("--stats-json", default="")
    p.add_argument("--python-sys", default="")
    p.add_argument("--manifest", default="")
    p.add_argument("--results", default="")
    p.add_argument("--blender", default=str(DEFAULT_BLENDER))
    p.add_argument("--max-subsurf", type=int, default=1)
    p.add_argument("--jpeg-quality", type=int, default=88)
    p.add_argument("--ortho-jpeg-quality", type=int, default=92)
    p.add_argument("--keep-ortho-png", action="store_true", help="Preserva ortofotos PNG sin convertir a JPEG.")
    p.add_argument("--keep-exr-32", action="store_true", help="Preserva HDRIs EXR 32-bit sin recomprimir a EXR 16-bit.")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--no-dedup-meshes", action="store_true")
    p.add_argument("--no-dedup-materials", action="store_true")
    return p.parse_args(argv)


if __name__ == "__main__":
    parsed = parse_args(sys.argv)
    if parsed.pillow_worker:
        raise SystemExit(run_pillow_worker(Path(parsed.manifest), Path(parsed.results), parsed.workers))
    if parsed.blender_worker or ("bpy" in sys.modules):
        raise SystemExit(run_blender_worker(parsed))
    if not parsed.input or not parsed.output:
        raise SystemExit("Uso: python3 scripts/estandarizar_blend_iuac.py --input <origen.blend> --output <destino.blend>")
    raise SystemExit(run_controller(parsed))
