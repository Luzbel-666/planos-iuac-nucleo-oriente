"""
scripts/estandarizar_blend_iuac.py

Filtro Estándar IUAC (no destructivo) para cualquier `.blend` de módulo (M1..M6)
o de la escena maestra completa antes de subirlo a la cola de GPU.

Qué hace (conservando resolución nativa 1920x1080 @ 100% y 0 pérdida de objetos):
  1. Verifica Blender 3.6.x LTS y bloquea sobrescritura del archivo original.
  2. Purga datablocks huérfanos heredados (`orphans_purge` x3).
  3. Recorta modificadores `SUBSURF` exagerados (`render_levels <= --max-subsurf`, default 1).
  4. Instancia mallas 100% idénticas (sha256 exacto de vértices, caras, UVs y materiales).
  5. Corrige `colorspace` PBR (`sRGB` <-> `Non-Color`, clonando `_NC` si se comparte),
     siempre ubicando `Principled BSDF` por `n.type == 'BSDF_PRINCIPLED'`.
  6. Deduplica materiales `.001` cuya firma (nodos, enlaces, imágenes y valores BSDF)
     sea 100% idéntica.
  7. Optimiza texturas por tamaño real del objeto en mundo (incluyendo objetos ocultos
     para proteger modos duales como TWR REAL / SIMULADOR 270°):
       - `ortho`                         -> hasta 4096 px
       - Legibles / hero (`>= 4.0 m`)    -> hasta 2048 px
       - Props medianos (`1.5..4.0 m`)   -> hasta 1024 px
       - Props pequeños (`< 1.5 m`)      -> hasta 512 px
       - `EXR`/`HDR` con usuarios        -> intactos
       - `0` WebP / `0` TIFF / `0` DDS (sRGB opaco -> JPEG q=88, Non-Color/alfa -> PNG)
  8. Deduplica imágenes por `(sha256, colorspace)` y purga huérfanos (x4).
  9. Empaqueta todo (`pack_all()`), guarda primero en `%TEMP%` local con `zstd`
     (`compress=True`) y mueve atómicamente a `--output`.

Uso (desde PowerShell / terminal con Python del sistema que tenga Pillow):
  python scripts/estandarizar_blend_iuac.py \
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

# ---------------------------------------------------------------------------
# Constantes de clasificación (estrictamente por basename)
# ---------------------------------------------------------------------------
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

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
    "GAMMA",
    "BRIGHTCONTRAST",
    "MIX_RGB",
    "MIX",
    "CURVE_RGB",
    "VECT_TRANSFORM",
}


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
    if (
        magic_fmt in ("EXR", "HDR")
        or re.search(r"\.(exr|hdr)(\.\d+)?$", name.lower())
        or re.search(r"\.(exr|hdr)(\.\d+)?$", fp_base.lower())
    ):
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
    jpeg_quality = int(item.get("jpeg_quality", 88))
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
                has_alpha = a_min < 250
                im_work = rgba_tmp if has_alpha else rgba_tmp.convert("RGB")
            elif im.mode == "P" and "transparency" in im.info:
                rgba_tmp = im.convert("RGBA")
                a_min, _ = rgba_tmp.getchannel("A").getextrema()
                has_alpha = a_min < 250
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

            use_jpeg = (cs == "sRGB") and (not has_alpha) and im_work.mode not in ("I;16", "I", "F")
            if use_jpeg:
                if im_work.mode != "RGB":
                    im_work = im_work.convert("RGB")
                ext = ".jpg"
                target_fmt = "JPEG"
                out_path = out_dir / f"std_{idx:04d}_{stem}{ext}"
                im_work.save(
                    out_path,
                    format="JPEG",
                    quality=jpeg_quality,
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
        force_replace = resized or (magic in ("WEBP", "TIFF", "DDS", "OTHER"))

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
            if fn is None or id(fn) in seen:
                continue
            seen.add(id(fn))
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


def _fix_pbr_colorspaces(bpy: Any) -> dict[str, int]:
    color_imgs: set[Any] = set()
    noncolor_nodes: list[Any] = []

    for mat in bpy.data.materials:
        bsdf = _get_principled_bsdf(mat)
        if bsdf is None:
            continue
        for sock_nm in ("Base Color", "Emission", "Emission Color"):
            sock = bsdf.inputs.get(sock_nm)
            if sock is not None and sock.is_linked:
                for tn in _collect_upstream_tex_nodes(sock, max_depth=5, allow_types=None):
                    if tn.image is not None:
                        color_imgs.add(tn.image)
        for sock_nm in ("Roughness", "Metallic", "Normal", "Specular", "Specular IOR Level", "Bump", "Displacement"):
            sock = bsdf.inputs.get(sock_nm)
            if sock is not None and sock.is_linked:
                for tn in _collect_upstream_tex_nodes(sock, max_depth=5, allow_types=NONCOLOR_CHAIN_TYPES):
                    if tn.image is not None:
                        noncolor_nodes.append(tn)

    # También revisar salidas Displacement del Material Output
    for mat in bpy.data.materials:
        if not mat.use_nodes or mat.node_tree is None:
            continue
        for node in mat.node_tree.nodes:
            if node.type == "OUTPUT_MATERIAL":
                dsock = node.inputs.get("Displacement")
                if dsock is not None and dsock.is_linked:
                    for tn in _collect_upstream_tex_nodes(dsock, max_depth=5, allow_types=NONCOLOR_CHAIN_TYPES | {"DISPLACEMENT"}):
                        if tn.image is not None:
                            noncolor_nodes.append(tn)

    fixed_nc_inplace = 0
    cloned_nc = 0
    fixed_srgb_inplace = 0
    nc_clones: dict[Any, Any] = {}
    noncolor_imgs_after: set[Any] = set()

    for tnode in noncolor_nodes:
        img = tnode.image
        if img is None:
            continue
        cs_name = img.colorspace_settings.name
        if cs_name.lower() == "non-color" or cs_name.lower() == "linear" or cs_name.lower() == "raw":
            noncolor_imgs_after.add(img)
            continue
        if img in color_imgs:
            if img not in nc_clones:
                cl = img.copy()
                cl.name = f"{img.name}_NC"
                cl.colorspace_settings.name = "Non-Color"
                nc_clones[img] = cl
                cloned_nc += 1
            tnode.image = nc_clones[img]
            noncolor_imgs_after.add(nc_clones[img])
        else:
            img.colorspace_settings.name = "Non-Color"
            fixed_nc_inplace += 1
            noncolor_imgs_after.add(img)

    for img in color_imgs:
        if img in noncolor_imgs_after:
            continue
        cs_name = img.colorspace_settings.name
        name_l = img.name.lower()
        if name_l.endswith((".exr", ".hdr")):
            continue
        if cs_name.lower() in ("non-color", "raw"):
            img.colorspace_settings.name = "sRGB"
            fixed_srgb_inplace += 1

    return {
        "cs_fixed_nc_inplace": fixed_nc_inplace,
        "cs_cloned_nc": cloned_nc,
        "cs_fixed_srgb_inplace": fixed_srgb_inplace,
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


def _collect_image_refs(bpy: Any) -> dict[str, set[str]]:
    """Mapa image.name -> conjunto de materiales que la referencian (directo o en node_group)."""
    img_to_mats: dict[str, set[str]] = defaultdict(set)

    def walk_tree(nt: Any, mat_name: str, visited: set[int]) -> None:
        if nt is None or id(nt) in visited:
            return
        visited.add(id(nt))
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


# ---------------------------------------------------------------------------
# Modo BLENDER WORKER (Blender 3.6.23 LTS)
# ---------------------------------------------------------------------------
def run_blender_worker(args: argparse.Namespace) -> int:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    t_start = time.time()
    input_blend = Path(args.input).resolve()
    output_blend = Path(args.output).resolve()
    stats_json = Path(args.stats_json).resolve()
    if input_blend == output_blend:
        raise RuntimeError("Seguridad: --output no puede ser igual a --input.")

    output_blend.parent.mkdir(parents=True, exist_ok=True)
    stats_json.parent.mkdir(parents=True, exist_ok=True)

    ver = bpy.app.version
    print(f"[estandarizar] Blender {ver[0]}.{ver[1]}.{ver[2]} | Abriendo {input_blend}")
    if (ver[0], ver[1]) != (3, 6):
        raise RuntimeError(f"Se requiere Blender 3.6.x LTS estricto, detectado {ver}")

    bpy.ops.wm.open_mainfile(filepath=str(input_blend))
    input_size_mb = round(input_blend.stat().st_size / (1024 * 1024), 2)

    before_stats = {
        "file_size_mb": input_size_mb,
        "objects": len(bpy.data.objects),
        "meshes": len(bpy.data.meshes),
        "materials": len(bpy.data.materials),
        "images": sum(1 for im in bpy.data.images if im.name not in ("Render Result", "Viewer Node")),
        "subsurf_ge_2": sum(
            1
            for o in bpy.data.objects
            if o.type == "MESH"
            for m in o.modifiers
            if m.type == "SUBSURF" and int(m.render_levels) >= 2
        ),
        "suffixed_materials": sum(1 for m in bpy.data.materials if SUFFIX_NUM_RE.search(m.name)),
    }

    # 1. Purga inicial
    _purge_orphans(bpy, passes=3)

    # 2. Tope SUBSURF
    subsurf_res = _clamp_subsurf(bpy, args.max_subsurf)
    print(f"[estandarizar] SUBSURF recortados: {subsurf_res}")

    # 3. Instanciación exacta de mallas duplicadas
    mesh_res = {"mesh_groups_merged": 0, "meshes_deduped": 0, "mesh_polys_deduped": 0}
    if not args.no_dedup_meshes:
        mesh_res = _dedup_exact_meshes(bpy)
        print(f"[estandarizar] Mallas deduplicadas: {mesh_res}")

    # 4. Saneamiento colorspace PBR (sRGB <-> Non-Color)
    cs_res = _fix_pbr_colorspaces(bpy)
    print(f"[estandarizar] Colorspace PBR: {cs_res}")

    # 5. Deduplicación conservadora de materiales .001 idénticos
    mat_res = {"mat_groups_merged": 0, "materials_deduped": 0}
    if not args.no_dedup_materials:
        mat_res = _dedup_exact_materials(bpy)
        print(f"[estandarizar] Materiales deduplicados: {mat_res}")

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

    # 7. Empaquetar primero si hubiera alguna suelta con ruta válida antes del análisis
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass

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

    tier_stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"count": 0, "orig_mb": 0.0, "new_mb": 0.0, "resized": 0, "errors": 0}
    )
    error_items: list[dict[str, Any]] = []
    replaced_count = 0
    dedup_img_count = 0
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

        canonical_by_key: dict[tuple[str, str], Any] = {}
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

            key = (res["sha256"], cs)
            if key in canonical_by_key:
                remap[img] = canonical_by_key[key]
                dedup_img_count += 1
                continue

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
                    replaced_count += 1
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

    # 8. Purga final x4 + pack_all + conservar resolución nativa 1920x1080
    _purge_orphans(bpy, passes=4)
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

    # Defaults seguros de render para evitar renders accidentales de 4096 spp en CPU
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 64
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"

    # Guardado con compresión zstd (sin tocar resolución de la escena)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_blend), compress=True)
    output_size_mb = round(output_blend.stat().st_size / (1024 * 1024), 2)

    for st in tier_stats.values():
        st["orig_mb"] = round(st["orig_mb"], 2)
        st["new_mb"] = round(st["new_mb"], 2)

    stats = {
        "input_blend": str(input_blend),
        "output_blend": str(output_blend),
        "blender_version": bpy.app.version_string,
        "max_subsurf": args.max_subsurf,
        "jpeg_quality": args.jpeg_quality,
        "elapsed_s": round(time.time() - t_start, 2),
        "before": before_stats,
        "after": {
            "file_size_mb": output_size_mb,
            "file_size_delta_pct": round((1.0 - output_size_mb / input_size_mb) * 100.0, 1) if input_size_mb > 0 else 0.0,
            "objects": len(bpy.data.objects),
            "meshes": len(bpy.data.meshes),
            "materials": len(bpy.data.materials),
            "images": sum(1 for im in bpy.data.images if im.name not in ("Render Result", "Viewer Node")),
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
            "final_formats": dict(final_formats),
            "final_colorspaces": dict(final_cs),
        },
        "subsurf": subsurf_res,
        "mesh_dedup": mesh_res,
        "colorspace_fix": cs_res,
        "material_dedup": mat_res,
        "textures": {
            "orig_packed_mb": round(orig_img_bytes / 1048576.0, 2),
            "new_unique_packed_mb": round(new_img_bytes_unique / 1048576.0, 2),
            "orig_vram_est_mb": round(orig_vram_mb, 2),
            "new_vram_est_mb": round(new_vram_mb, 2),
            "replaced_count": replaced_count,
            "dedup_count": dedup_img_count,
            "removed_dup_imgs": removed_dup_imgs,
            "unpacked_initial_count": len(unpacked_initial),
            "tiers": dict(tier_stats),
        },
        "error_count": len(error_items),
        "errors": error_items[:30],
    }

    stats_json.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[estandarizar] LISTO | {input_size_mb:.1f} MB -> {output_size_mb:.1f} MB | "
        f"imgs {before_stats['images']} -> {stats['after']['images']} | "
        f"objs {before_stats['objects']} -> {stats['after']['objects']} | "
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
            "--workers",
            str(args.workers),
        ]
        if args.no_dedup_meshes:
            cmd.append("--no-dedup-meshes")
        if args.no_dedup_materials:
            cmd.append("--no-dedup-materials")

        print(f"[controller] Ejecutando filtro sobre: {in_path.name}")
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
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser(description="Filtro Estándar IUAC para archivos .blend")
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
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--no-dedup-meshes", action="store_true")
    p.add_argument("--no-dedup-materials", action="store_true")
    return p.parse_args(argv)


if __name__ == "__main__":
    parsed = parse_args(sys.argv)
    if parsed.pillow_worker:
        raise SystemExit(run_pillow_worker(Path(parsed.manifest), Path(parsed.results), parsed.workers))
    if parsed.blender_worker:
        raise SystemExit(run_blender_worker(parsed))
    if not parsed.input or not parsed.output:
        raise SystemExit("Uso: python scripts/estandarizar_blend_iuac.py --input <origen.blend> --output <destino.blend>")
    raise SystemExit(run_controller(parsed))
