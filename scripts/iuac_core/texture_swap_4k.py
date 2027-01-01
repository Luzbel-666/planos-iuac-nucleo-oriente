#!/usr/bin/env python3
"""
scripts/iuac_core/texture_swap_4k.py

Swap dinamico en memoria de texturas Hero 4K (post-poda + frustum culling)
para Google Colab Tesla T4 en Blender 4.5.9 LTS.

Reglas:
  - Jamas guarda cambios en disco (solo opera en memoria durante el render).
  - Respeta presupuesto `max_extra_vram_mb` (default 2800 MB).
  - Prioriza / restringe a `in_frustum_images` cuando se entrega (dejando
    REFLECTION_OR_SHADOW_KEEP en tex_base 1K/2K).
  - Respeta `excluded_materials` (ej. Ext_Cesped_PBR, Mat_BAER_Medium/Bermuda).
  - Preserva exactamente `colorspace_settings.name` de cada datablock.
  - Testeable en pytest mediante mocks ligeros de `bpy`.
"""
from __future__ import annotations

import ctypes
import gc
import json
import re
from pathlib import Path
from typing import Any

DEFAULT_CATALOG_PATH = (
    Path(__file__).resolve().parents[2] / "04_Trabajo en equipo" / "catalogo_hero_4k.json"
)
DEFAULT_EXCLUDED_MATERIALS: frozenset[str] = frozenset({
    "Ext_Cesped_PBR",
    "Mat_BAER_Medium_01_Official",
    "Mat_BAER_Bermuda_01_Official",
})


def _mem_rss_mb() -> float:
    meminfo = Path("/proc/self/status")
    if not meminfo.is_file():
        return -1.0
    try:
        for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024.0, 1)
    except OSError:
        return -1.0
    return -1.0


def _detect_slot(image_name: str, filepath: str = "") -> str | None:
    base = filepath.replace(chr(92), "/").rsplit("/", 1)[-1]
    txt = f"{image_name} {base}".lower()
    if "_micro_" in txt:
        if any(k in txt for k in ("nor_gl", "normalgl", "_normal", "_nor_")):
            return "micro_nor_gl"
        if any(k in txt for k in ("roughness", "_rough", "rough.")):
            return "micro_rough"
        return None
    if any(k in txt for k in ("_height", "height.", "_disp", "displacement")):
        return "height"
    if any(k in txt for k in ("_masks", "masks.", "_mask.")):
        return "masks"
    if txt.endswith(".exr") or "puresky" in txt or "hdri" in txt:
        if "rough" not in txt and "nor" not in txt and "disp" not in txt and "height" not in txt:
            return "hdri"
    if "smoothness" in txt:
        return "smoothness"
    if "gloss" in txt:
        return "gloss"
    if any(k in txt for k in ("nor_gl", "normalgl", "_normal", "nrm16", "_nrm", "normal map", "_nor_")):
        return "nor_gl"
    if any(k in txt for k in ("roughness", "_rough", "rough.")):
        return "rough"
    if re.search(r"(?:^|[_\-\s.])(ao|ambient[_\-\s]?occlusion)(?:[_\-\s.]|$)", txt):
        return "ao"
    if any(k in txt for k in ("diffuse", "_diff", "albedo", "basecolor", "base color", "_col_", "_color")):
        return "diff"
    cleaned = txt.replace("metal_plate", "").replace("metal-plate", "")
    if re.search(r"(?:^|[_\-\s.])(metallic|metal)(?:[_\-\s.]|$)", cleaned):
        return "metal"
    return None


def _est_image_vram_mb(w: int, h: int, slot: str, is_single_channel: bool = False) -> float:
    if w <= 0 or h <= 0:
        return 0.0
    if slot in ("hdri", "height"):
        bpp = 8  # half-float 16-bit EXR
    elif is_single_channel:
        bpp = 1  # 8-bit grayscale L
    else:
        bpp = 4  # 8-bit RGB/RGBA
    return (w * h * bpp) / 1048576.0


def _collect_image_to_materials(bpy_module: Any) -> dict[str, set[str]]:
    mapping: dict[str, set[str]] = {}
    mats = getattr(bpy_module.data, "materials", ())
    for mat in mats:
        if not getattr(mat, "use_nodes", False) or getattr(mat, "node_tree", None) is None:
            continue
        for nd in getattr(mat.node_tree, "nodes", ()):
            if getattr(nd, "type", "") in ("TEX_IMAGE", "TEX_ENVIRONMENT"):
                im = getattr(nd, "image", None)
                if im is not None:
                    mapping.setdefault(im.name, set()).add(mat.name)
    return mapping


def _collect_world_images(bpy_module: Any) -> set[str]:
    out: set[str] = set()
    scene = getattr(getattr(bpy_module, "context", None), "scene", None)
    world = getattr(scene, "world", None) if scene is not None else None
    if world is not None and getattr(world, "use_nodes", False) and getattr(world, "node_tree", None) is not None:
        for nd in getattr(world.node_tree, "nodes", ()):
            if getattr(nd, "type", "") == "TEX_ENVIRONMENT":
                im = getattr(nd, "image", None)
                if im is not None:
                    out.add(im.name)
    return out


def _load_manifest_files(tex4k_dir: Path) -> dict[str, dict[str, dict[str, Any]]]:
    """Lee manifest_4k_hero.json si existe y devuelve entry_id -> slot -> metadata."""
    man_p = tex4k_dir / "manifest_4k_hero.json"
    if not man_p.is_file():
        return {}
    try:
        data = json.loads(man_p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    entries = data.get("entries", {})
    if isinstance(entries, dict):
        return entries
    return {}


def _resolve_target_file(
    tex4k_dir: Path,
    entry: dict[str, Any],
    slot: str,
    manifest_entries: dict[str, dict[str, Any]],
) -> tuple[Path | None, float]:
    """Resuelve ruta 4K y VRAM estimada para `(entry, slot)`."""
    eid = str(entry.get("share_from_id") or entry.get("id") or "")
    man = manifest_entries.get(eid, {})
    slot_key = slot
    invert_map = entry.get("invert_slots", {}) or {}
    if slot in invert_map:
        # Preferir variante invertida si existe (ej. roughness -> smoothness/gloss)
        inv_key = f"{slot}_inv"
        if inv_key in man:
            slot_key = inv_key
        elif invert_map[slot] in man:
            slot_key = invert_map[slot]

    if slot_key in man:
        meta = man[slot_key]
        rel = meta.get("file")
        if rel:
            p = tex4k_dir / rel
            if p.is_file():
                vram = float(meta.get("vram_mb", 0.0))
                if vram <= 0.0:
                    vram = _est_image_vram_mb(
                        int(meta.get("w", 4096)),
                        int(meta.get("h", 4096)),
                        slot,
                        is_single_channel=(str(meta.get("mode", "")).upper() == "L"),
                    )
                return p, vram

    # Fallback determinista por convencion de carpeta `<eid>/<slot>.*`
    if entry.get("asset_type") == "hdri" and entry.get("output_filename"):
        p = tex4k_dir / "hdris" / str(entry["output_filename"])
        if p.is_file():
            return p, 64.0
    sub = tex4k_dir / eid
    if sub.is_dir():
        for ext in (".jpg", ".png", ".exr"):
            cand = sub / f"{slot_key}{ext}"
            if cand.is_file():
                is_l = slot in ("rough", "ao", "metal", "smoothness", "gloss")
                res = 2048 if slot in ("ao", "metal") else 4096
                return cand, _est_image_vram_mb(res, res, slot, is_single_channel=is_l)
        for pf in entry.get("image_prefixes", []):
            for ext in (".jpg", ".png", ".exr"):
                cand = sub / f"{pf}4k_{slot_key}{ext}"
                if cand.is_file():
                    is_l = slot in ("rough", "ao", "metal", "smoothness", "gloss")
                    return cand, _est_image_vram_mb(4096, 4096, slot, is_single_channel=is_l)
    return None, 0.0


def apply_hero_4k_swap(
    bpy_module: Any,
    *,
    tex4k_dir: Path,
    catalog_path: Path | None = None,
    max_extra_vram_mb: float = 2800.0,
    zone: str = "",
    in_frustum_images: set[str] | None = None,
) -> dict[str, Any]:
    """Aplica Swap Dinamico 4K en memoria sobre las imagenes vivas post-poda."""
    tex4k_path = Path(tex4k_dir)
    cat_path = Path(catalog_path) if catalog_path is not None else DEFAULT_CATALOG_PATH
    if not cat_path.is_file():
        raise FileNotFoundError(f"No se encontro catalogo_hero_4k.json en {cat_path}")

    catalog = json.loads(cat_path.read_text(encoding="utf-8"))
    entries = sorted(catalog.get("entries", []), key=lambda e: int(e.get("priority", 99)))
    global_excl = set(DEFAULT_EXCLUDED_MATERIALS) | set(catalog.get("excluded_materials_global", []))
    manifest_entries = _load_manifest_files(tex4k_path)

    img_to_mats = _collect_image_to_materials(bpy_module)
    world_imgs = _collect_world_images(bpy_module)

    swapped: list[dict[str, Any]] = []
    skipped_budget: list[str] = []
    skipped_out_of_frustum: list[str] = []
    skipped_excluded: list[str] = []
    already_swapped: set[str] = set()
    canonical_by_key: dict[tuple[str, str], Any] = {}
    deduped_count = 0
    added_vram_mb = 0.0

    # Mapa de imagenes vivas por nombre
    live_imgs: dict[str, Any] = {}
    for im in getattr(bpy_module.data, "images", ()):
        nm = getattr(im, "name", "")
        if not nm or nm in ("Render Result", "Viewer Node"):
            continue
        live_imgs[nm] = im

    z_low = (zone or "").strip().lower()

    for entry in entries:
        if entry.get("keep_native_only"):
            continue
        entry_zone = str(entry.get("zone", "")).strip().lower()
        entry_id = str(entry.get("id", ""))
        if z_low:
            if z_low.startswith("exterior"):
                if entry_zone not in ("exterior", "world") and entry_id != "int_metal_plate":
                    continue
            elif z_low in ("pb_02b", "staircase_pa", "app_m5") or z_low.startswith("interior"):
                if entry_zone not in ("interior", "world"):
                    continue

        prefixes = [p.lower() for p in entry.get("image_prefixes", [])]
        entry_mats = set(entry.get("materials", []))
        entry_excl = global_excl | set(entry.get("excluded_materials", []))
        in_frustum_only = bool(entry.get("in_frustum_only", False))
        is_world_entry = entry_zone == "world" or entry.get("asset_type") == "hdri"
        entry_maps = set(entry.get("maps", []) or [])
        invert_map = entry.get("invert_slots", {}) or {}
        allowed_slots = entry_maps | {k for k, v in invert_map.items() if v in entry_maps}

        for img_name, im in sorted(live_imgs.items()):
            if img_name in already_swapped:
                continue
            nl = img_name.lower()
            mats = img_to_mats.get(img_name, set())

            # Si pertenece EXCLUSIVAMENTE a materiales excluidos (ej. Ext_Cesped_PBR), jamas tocar
            if mats and mats.issubset(entry_excl):
                if any(nl.startswith(pf) for pf in prefixes) or (mats & entry_mats):
                    skipped_excluded.append(img_name)
                continue

            matched = any(nl.startswith(pf) for pf in prefixes)
            if not matched and not is_world_entry and mats and (mats & entry_mats):
                # Permitir match por material solo si corresponde al prefijo de su pack o es unico
                if not prefixes:
                    matched = True
            if not matched:
                continue

            # Verificar frustum culling (si esta activo)
            if in_frustum_images is not None and (not is_world_entry) and (img_name not in world_imgs):
                if img_name not in in_frustum_images:
                    skipped_out_of_frustum.append(img_name)
                    continue
            elif in_frustum_only and in_frustum_images is not None and img_name not in in_frustum_images:
                skipped_out_of_frustum.append(img_name)
                continue

            slot = "hdri" if is_world_entry else _detect_slot(img_name, getattr(im, "filepath", ""))
            if not slot:
                continue
            if slot == "diff" and "albedo" in allowed_slots and "diff" not in allowed_slots:
                slot = "albedo"
            if allowed_slots and slot not in allowed_slots:
                continue

            target_p, new_vram_mb = _resolve_target_file(tex4k_path, entry, slot, manifest_entries)
            if target_p is None:
                continue

            orig_cs = im.colorspace_settings.name
            key = (str(target_p.resolve()), orig_cs)
            if key in canonical_by_key:
                canon = canonical_by_key[key]
                try:
                    if hasattr(im, "user_remap"):
                        im.user_remap(canon)
                    else:
                        for mat in getattr(bpy_module.data, "materials", ()):
                            if not getattr(mat, "use_nodes", False) or getattr(mat, "node_tree", None) is None:
                                continue
                            for nd in getattr(mat.node_tree, "nodes", ()):
                                if getattr(nd, "type", "") in ("TEX_IMAGE", "TEX_ENVIRONMENT") and getattr(nd, "image", None) is im:
                                    nd.image = canon
                    already_swapped.add(img_name)
                    deduped_count += 1
                    swapped.append({
                        "image": img_name,
                        "entry_id": entry.get("id"),
                        "slot": slot,
                        "target": str(target_p.name),
                        "colorspace": orig_cs,
                        "delta_vram_mb": 0.0,
                        "deduped_to": canon.name,
                    })
                except Exception:
                    continue
                continue

            # Delta VRAM conservador respecto a tamano actual
            sz = getattr(im, "size", (0, 0))
            ow, oh = int(sz[0]) if len(sz) >= 2 else 0, int(sz[1]) if len(sz) >= 2 else 0
            old_vram_mb = _est_image_vram_mb(
                ow, oh, slot, is_single_channel=(slot in ("rough", "ao", "metal") and ow > 0 and getattr(im, "depth", 32) <= 8)
            )
            delta_mb = max(0.0, new_vram_mb - old_vram_mb)
            if added_vram_mb + delta_mb > float(max_extra_vram_mb):
                skipped_budget.append(img_name)
                continue

            try:
                if getattr(im, "packed_file", None) is not None:
                    im.unpack(method="REMOVE")
                if hasattr(im, "source"):
                    im.source = "FILE"
                im.filepath = str(target_p)
                if hasattr(im, "filepath_raw"):
                    im.filepath_raw = str(target_p)
                if hasattr(im, "reload"):
                    im.reload()
                im.colorspace_settings.name = orig_cs
                if hasattr(im, "buffers_free"):
                    im.buffers_free()
                canonical_by_key[key] = im
                already_swapped.add(img_name)
                added_vram_mb += delta_mb
                swapped.append({
                    "image": img_name,
                    "entry_id": entry.get("id"),
                    "slot": slot,
                    "target": str(target_p.name),
                    "colorspace": orig_cs,
                    "delta_vram_mb": round(delta_mb, 2),
                })
            except Exception:
                # Si falla un reload puntual, restaurar sin abortar el resto del lote
                continue

    if deduped_count > 0 and hasattr(bpy_module.data, "orphans_purge"):
        try:
            bpy_module.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            pass
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass

    return {
        "zone": zone,
        "swapped_count": len(swapped),
        "deduped_count": deduped_count,
        "swapped_images": swapped,
        "skipped_budget_count": len(skipped_budget),
        "skipped_budget": skipped_budget,
        "skipped_out_of_frustum_count": len(skipped_out_of_frustum),
        "skipped_out_of_frustum": skipped_out_of_frustum[:60],
        "skipped_excluded": sorted(set(skipped_excluded)),
        "est_added_vram_mb": round(added_vram_mb, 2),
        "max_extra_vram_mb": float(max_extra_vram_mb),
        "rss_mb_after": _mem_rss_mb(),
    }


__all__ = [
    "DEFAULT_CATALOG_PATH",
    "DEFAULT_EXCLUDED_MATERIALS",
    "_detect_slot",
    "apply_hero_4k_swap",
]
