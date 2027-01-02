#!/usr/bin/env python3
"""
scripts/realismo/exportar_paquete_render_t4.py

Exporta el paquete desempaquetado ligero para Google Colab T4 desde el maestro
Blender 3.6.23 LTS.

Layout incremental v2 (default cuando se pasa `--release-id` sin `--legacy-layout`):
  - `<out-dir>/tex_base_shared/<sha16>_<stem>.<ext>` (pool único append-only)
  - `<out-dir>/tex_base_shared/index_tex_base_shared.json`
  - `<out-dir>/releases/<release_id>_UNPACKED.blend` (~240-270 MB, zstd, 0 packed)
  - `<out-dir>/releases/<release_id>_manifest.json`
  - `<out-dir>/releases/CURRENT.json`
  - `<out-dir>/manifest_render_pkg.json` (copia del manifest activo)

Layout legacy (`--legacy-layout` o sin `--release-id`):
  - `<out-dir>/10_MAESTRO_T4_UNPACKED.blend`
  - `<out-dir>/tex_base/<sha16>_<stem>.<ext>`
  - `<out-dir>/manifest_render_pkg.json`

Reabre el `.blend` exportado en un subproceso Blender 3.6.23 de solo lectura y
verifica obligatoriamente `packed == 0` y `missing == 0`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import DEFAULT_PROTECTED_BLENDS, safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin  # noqa: E402


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _magic_ext(head: bytes, fallback_name: str) -> str:
    if head.startswith(b"\x89PNG"):
        return ".png"
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith(b"v/1\x01"):
        return ".exr"
    if head.startswith(b"#?RADIANCE") or head.startswith(b"#?RGBE"):
        return ".hdr"
    if head.startswith(b"II*\x00") or head.startswith(b"MM\x00*"):
        return ".tif"
    m = re.search(r"\.(png|jpe?g|exr|hdr|tiff?|bmp|tga)$", fallback_name, re.I)
    return f".{m.group(1).lower()}" if m else ".png"


def _sanitize_stem(name: str) -> str:
    stem = re.sub(r"\.(png|jpe?g|webp|tiff?|bmp|tga|exr|hdr)(\.\d+)?$", "", name, flags=re.I)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._")
    return stem[:64] or "tex"


def _md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write_bytes(dest: Path, data: bytes) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + f".{os.getpid()}.part")
    tmp.write_bytes(data)
    os.replace(tmp, dest)


def _atomic_write_json(dest: Path, payload: dict[str, Any]) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, dest)


def _save_blend_no_backup(bpy: Any, out_blend: Path) -> Path:
    filepaths = getattr(getattr(getattr(bpy, "context", None), "preferences", None), "filepaths", None)
    prev_save_ver = getattr(filepaths, "save_version", None) if filepaths is not None else None
    if filepaths is not None and hasattr(filepaths, "save_version"):
        filepaths.save_version = 0
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    tmp_blend = out_blend.with_name(f"{out_blend.stem}.tmp.blend")
    try:
        bpy.ops.wm.save_as_mainfile(filepath=str(tmp_blend), compress=True, relative_remap=False)
        os.replace(tmp_blend, out_blend)
    finally:
        if filepaths is not None and prev_save_ver is not None:
            filepaths.save_version = prev_save_ver
        for leftover in (
            tmp_blend,
            out_blend.with_suffix(out_blend.suffix + "1"),
            tmp_blend.with_suffix(tmp_blend.suffix + "1"),
        ):
            try:
                leftover.unlink(missing_ok=True)
            except OSError:
                pass
    return out_blend.resolve()


def _load_shared_index(shared_dir: Path) -> dict[str, Any]:
    idx_p = shared_dir / "index_tex_base_shared.json"
    if idx_p.is_file():
        try:
            data = json.loads(idx_p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("entries"), dict):
                return data
        except Exception:
            pass
    return {"schema_version": "1.0", "updated_at": _utc_now_iso(), "entries": {}}


def _run_gc_unused(out_dir: Path, shared_dir: Path, apply_delete: bool) -> int:
    releases_dir = out_dir / "releases"
    if not shared_dir.is_dir():
        print(f"[GC_SHARED] No existe {shared_dir}", flush=True)
        return 0
    used_files: set[str] = {"index_tex_base_shared.json"}
    manifests = sorted(releases_dir.glob("*_manifest.json")) if releases_dir.is_dir() else []
    if not manifests:
        print("[GC_SHARED] Sin *_manifest.json en releases/ — abortando por seguridad.", file=sys.stderr, flush=True)
        return 1
    for mf in manifests:
        data = json.loads(mf.read_text(encoding="utf-8"))
        for flist in (data.get("view_layer_files") or {}).values():
            for rel in flist:
                used_files.add(Path(str(rel)).name)
        for nm in data.get("all_tex_files") or []:
            used_files.add(Path(str(nm)).name)
    unused: list[Path] = []
    unused_bytes = 0
    for f in sorted(shared_dir.iterdir()):
        if f.is_file() and f.name not in used_files:
            unused.append(f)
            unused_bytes += f.stat().st_size
    print(
        f"[GC_SHARED] manifests={len(manifests)} used={len(used_files) - 1} unused={len(unused)} "
        f"({unused_bytes / 1048576.0:.2f} MiB) mode={'APPLY' if apply_delete else 'DRY-RUN'}",
        flush=True,
    )
    for f in unused[:30]:
        print(f"  - {f.name} ({f.stat().st_size} B)", flush=True)
    if len(unused) > 30:
        print(f"  ... y {len(unused) - 30} archivos mas", flush=True)
    if apply_delete:
        idx_data = _load_shared_index(shared_dir)
        entries = idx_data.get("entries", {})
        unused_names = {f.name for f in unused}
        for f in unused:
            f.unlink(missing_ok=True)
        idx_data["entries"] = {k: v for k, v in entries.items() if str(v.get("filename", "")) not in unused_names}
        idx_data["updated_at"] = _utc_now_iso()
        _atomic_write_json(shared_dir / "index_tex_base_shared.json", idx_data)
        print(f"[GC_SHARED] Eliminados {len(unused)} archivos huerfanos.", flush=True)
    return 0


def _run_verify_worker(blend_path: Path) -> int:
    import bpy  # type: ignore

    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    missing: list[str] = []
    packed: list[str] = []
    checked = 0
    for im in bpy.data.images:
        if im.name in ("Render Result", "Viewer Node") or im.type == "RENDER_RESULT":
            continue
        if im.packed_file is not None:
            packed.append(im.name)
        if im.source != "FILE":
            continue
        checked += 1
        abs_p = Path(bpy.path.abspath(im.filepath))
        if not abs_p.is_file() or abs_p.stat().st_size == 0:
            missing.append(f"{im.name} -> {im.filepath} (abs={abs_p})")

    print(
        f"[VERIFY_PKG] checked={checked} packed={len(packed)} missing={len(missing)}",
        flush=True,
    )
    if packed:
        print(f"[VERIFY_PKG] ERROR imagenes aun empaquetadas: {packed[:15]}", file=sys.stderr, flush=True)
        return 1
    if missing:
        print(f"[VERIFY_PKG] ERROR rutas faltantes: {missing[:20]}", file=sys.stderr, flush=True)
        return 1
    return 0


def _collect_nt_imgs(nt: Any, out: set[str], visited: set[int]) -> None:
    if nt is None:
        return
    pt = nt.as_pointer()
    if pt in visited:
        return
    visited.add(pt)
    for nd in nt.nodes:
        if nd.type in ("TEX_IMAGE", "TEX_ENVIRONMENT") and getattr(nd, "image", None) is not None:
            out.add(nd.image.name)
        elif nd.type == "GROUP" and getattr(nd, "node_tree", None) is not None:
            _collect_nt_imgs(nd.node_tree, out, visited)


def _expand_reach(bpy: Any, seeds: set[Any]) -> set[Any]:
    reach = set(seeds)
    seen_o: set[Any] = set()
    seen_c: set[Any] = set()
    seen_ng: set[Any] = set()
    tpl_cols: set[Any] = set()

    def _scan_ng(nt: Any) -> None:
        if nt is None or nt in seen_ng:
            return
        seen_ng.add(nt)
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
            if c in seen_c:
                continue
            seen_c.add(c)
            changed = True
            for ch in c.children:
                tpl_cols.add(ch)
            for o in c.objects:
                reach.add(o)
        for o in list(reach):
            if o in seen_o:
                continue
            seen_o.add(o)
            changed = True
            if o.parent is not None:
                reach.add(o.parent)
            if o.type == "EMPTY" and getattr(o, "instance_collection", None) is not None:
                tpl_cols.add(o.instance_collection)
            for mod in o.modifiers:
                if mod.type == "NODES":
                    for k in mod.keys():
                        val = mod[k]
                        if isinstance(val, bpy.types.Object):
                            reach.add(val)
                        elif isinstance(val, bpy.types.Collection):
                            tpl_cols.add(val)
                    _scan_ng(getattr(mod, "node_group", None))
    return reach


def _run_export_worker(
    in_path: Path,
    out_dir: Path,
    *,
    release_id: str = "",
    shared_tex_dir: Path | None = None,
    legacy_layout: bool = False,
    current_pointer: str = "CURRENT.json",
) -> int:
    import bpy  # type: ignore

    t0 = time.time()
    use_shared = bool(not legacy_layout and (release_id or shared_tex_dir is not None))
    if use_shared:
        eff_release_id = release_id.strip() or in_path.stem
        tex_dir = shared_tex_dir.resolve() if shared_tex_dir is not None else (out_dir / "tex_base_shared").resolve()
        releases_dir = (out_dir / "releases").resolve()
        releases_dir.mkdir(parents=True, exist_ok=True)
        out_blend = releases_dir / f"{eff_release_id}_UNPACKED.blend"
        rel_prefix_posix = os.path.relpath(tex_dir, out_blend.parent).replace("\\", "/")
    else:
        eff_release_id = ""
        tex_dir = (out_dir / "tex_base").resolve()
        out_blend = (out_dir / "10_MAESTRO_T4_UNPACKED.blend").resolve()
        rel_prefix_posix = "tex_base"

    if out_blend.name in DEFAULT_PROTECTED_BLENDS or out_blend.resolve() == in_path.resolve():
        raise RuntimeError(f"Seguridad: destino invalido {out_blend}")
    if (bpy.app.version[0], bpy.app.version[1]) != (3, 6):
        raise RuntimeError(f"Se requiere Blender 3.6.x LTS para exportar, detectado {bpy.app.version}")

    bpy.ops.wm.open_mainfile(filepath=str(in_path))
    tex_dir.mkdir(parents=True, exist_ok=True)

    idx_data = _load_shared_index(tex_dir) if use_shared else {"entries": {}}
    idx_entries: dict[str, Any] = idx_data.setdefault("entries", {})

    hash_to_rel: dict[str, str] = {}
    img_to_rel: dict[str, str] = {}
    used_files_in_release: set[str] = set()
    total_tex_bytes = 0
    reused_textures_count = 0
    new_textures_added = 0
    new_textures_bytes = 0

    for im in bpy.data.images:
        if im.name in ("Render Result", "Viewer Node") or im.type == "RENDER_RESULT":
            continue
        raw: bytes | None = None
        if im.packed_file is not None:
            raw = bytes(im.packed_file.data)
        elif im.source == "FILE":
            ap = Path(bpy.path.abspath(im.filepath))
            if ap.is_file():
                raw = ap.read_bytes()
        if raw is None or len(raw) == 0:
            raise RuntimeError(f"Imagen sin datos para desempaquetar: {im.name} (fp={im.filepath})")

        orig_cs = im.colorspace_settings.name
        sha16 = hashlib.sha256(raw).hexdigest()[:16]

        if sha16 in hash_to_rel:
            rel_name = hash_to_rel[sha16]
        else:
            existing_name: str | None = None
            if use_shared:
                entry = idx_entries.get(sha16)
                if isinstance(entry, dict):
                    cand_nm = str(entry.get("filename", ""))
                    cand_p = tex_dir / cand_nm
                    if cand_nm and cand_p.is_file() and cand_p.stat().st_size == len(raw):
                        existing_name = cand_nm
                if existing_name is None:
                    for match_p in sorted(tex_dir.glob(f"{sha16}_*")):
                        if match_p.is_file() and match_p.stat().st_size == len(raw):
                            existing_name = match_p.name
                            break

            if existing_name is not None:
                rel_name = existing_name
                reused_textures_count += 1
            else:
                ext = _magic_ext(raw[:32], im.filepath or im.name)
                stem = _sanitize_stem(im.name or im.filepath)
                rel_name = f"{sha16}_{stem}{ext}"
                dst_p = tex_dir / rel_name
                if use_shared:
                    _atomic_write_bytes(dst_p, raw)
                    new_textures_added += 1
                    new_textures_bytes += len(raw)
                else:
                    if not dst_p.is_file() or dst_p.stat().st_size != len(raw):
                        _atomic_write_bytes(dst_p, raw)
                        new_textures_added += 1
                        new_textures_bytes += len(raw)
                    else:
                        reused_textures_count += 1

            hash_to_rel[sha16] = rel_name
            used_files_in_release.add(rel_name)
            total_tex_bytes += len(raw)

            if use_shared:
                dims = list(im.size) if hasattr(im, "size") and len(im.size) >= 2 else [0, 0]
                prev_e = idx_entries.get(sha16) if isinstance(idx_entries.get(sha16), dict) else {}
                rels = list(prev_e.get("releases") or [])
                if eff_release_id not in rels:
                    rels.append(eff_release_id)
                idx_entries[sha16] = {
                    "filename": rel_name,
                    "bytes": len(raw),
                    "dims": [int(dims[0]), int(dims[1])],
                    "first_release": prev_e.get("first_release") or eff_release_id,
                    "releases": sorted(rels),
                }

        img_to_rel[im.name] = rel_name if use_shared else f"tex_base/{rel_name}"
        if im.packed_file is not None:
            im.unpack(method="REMOVE")
        im.source = "FILE"
        posix_rel = f"//{rel_prefix_posix}/{rel_name}"
        im.filepath = posix_rel
        im.filepath_raw = posix_rel
        im.colorspace_settings.name = orig_cs

    # Mapa view_layer -> archivos requeridos (relativos a shared_tex_dir en v2 o a out_dir en legacy)
    scene = bpy.context.scene
    mat_imgs: dict[str, set[str]] = {}
    for mat in bpy.data.materials:
        s: set[str] = set()
        if mat.use_nodes and mat.node_tree is not None:
            _collect_nt_imgs(mat.node_tree, s, set())
        mat_imgs[mat.name] = s
    world_imgs: set[str] = set()
    if scene.world and scene.world.use_nodes and scene.world.node_tree is not None:
        _collect_nt_imgs(scene.world.node_tree, world_imgs, set())

    vl_files: dict[str, list[str]] = {}
    for vl in scene.view_layers:
        active_cols: set[str] = set()

        def _walk(lc: Any, parent_ex: bool) -> None:
            eff = parent_ex or bool(lc.exclude)
            if not eff:
                active_cols.add(lc.collection.name)
            for ch in lc.children:
                _walk(ch, eff)

        _walk(vl.layer_collection, False)
        seeds: set[Any] = set()
        for cn in active_cols:
            col = bpy.data.collections.get(cn)
            if col is None or col.hide_render:
                continue
            for o in col.objects:
                if not o.hide_render:
                    seeds.add(o)
        reach = _expand_reach(bpy, seeds)
        needed: set[str] = {img_to_rel[nm] for nm in world_imgs if nm in img_to_rel}
        for o in reach:
            if o.type == "MESH":
                for sl in o.material_slots:
                    if sl.material is not None:
                        for inm in mat_imgs.get(sl.material.name, ()):
                            if inm in img_to_rel:
                                needed.add(img_to_rel[inm])
        vl_files[vl.name] = sorted(needed)

    if not use_shared:
        # Legacy: limpiar huerfanos en tex_base exclusivo
        for f in tex_dir.iterdir():
            if f.is_file() and f.name not in used_files_in_release:
                f.unlink(missing_ok=True)
    else:
        idx_data["updated_at"] = _utc_now_iso()
        _atomic_write_json(tex_dir / "index_tex_base_shared.json", idx_data)

    saved = _save_blend_no_backup(bpy, out_blend)
    blend_mb = round(saved.stat().st_size / 1048576.0, 2)
    tex_mb = round(total_tex_bytes / 1048576.0, 2)
    blend_sha256 = _sha256_file(saved)
    blend_md5 = _md5_file(saved)

    if use_shared:
        try:
            shared_rel = tex_dir.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            shared_rel = os.path.relpath(tex_dir, out_dir).replace("\\", "/")
        try:
            blend_rel = saved.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            blend_rel = f"releases/{saved.name}"
        manifest: dict[str, Any] = {
            "schema_version": "2.0",
            "layout": "shared_releases",
            "release_id": eff_release_id,
            "created_at_utc": _utc_now_iso(),
            "source_blend": str(in_path),
            "source_md5": _md5_file(in_path),
            "unpacked_blend": saved.name,
            "blend_rel": blend_rel,
            "blend_mb": blend_mb,
            "blend_bytes": saved.stat().st_size,
            "blend_sha256": blend_sha256,
            "blend_md5": blend_md5,
            "shared_tex_dir_rel": shared_rel,
            "tex_base_count": len(used_files_in_release),
            "total_unique_textures": len(idx_entries),
            "reused_textures_count": reused_textures_count,
            "new_textures_added": new_textures_added,
            "new_textures_mb": round(new_textures_bytes / 1048576.0, 2),
            "tex_base_mb": tex_mb,
            "total_pkg_mb": round(blend_mb + tex_mb, 2),
            "all_tex_files": sorted(used_files_in_release),
            "blender_version": bpy.app.version_string,
            "elapsed_s": round(time.time() - t0, 2),
            "view_layer_files": vl_files,
        }
        man_rel_p = out_dir / "releases" / f"{eff_release_id}_manifest.json"
        _atomic_write_json(man_rel_p, manifest)
        try:
            man_rel_str = man_rel_p.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            man_rel_str = f"releases/{man_rel_p.name}"
        current_payload = {
            "schema_version": "2.0",
            "release_id": eff_release_id,
            "blend_rel": blend_rel,
            "blend_filename": saved.name,
            "blend_bytes": saved.stat().st_size,
            "blend_sha256": blend_sha256,
            "blend_md5": blend_md5,
            "manifest_rel": man_rel_str,
            "shared_tex_dir_rel": shared_rel,
            "updated_at_utc": _utc_now_iso(),
        }
        eff_pointer = Path(str(current_pointer or "CURRENT.json").strip() or "CURRENT.json").name
        _atomic_write_json(out_dir / "releases" / eff_pointer, current_payload)
        if eff_pointer == "CURRENT.json":
            _atomic_write_json(out_dir / "manifest_render_pkg.json", manifest)
        print(
            f"[EXPORT_PKG_V2] OK {saved.name} ({blend_mb} MB) | pointer={eff_pointer} | reused={reused_textures_count} "
            f"new={new_textures_added} ({manifest['new_textures_mb']} MB) unique_pool={len(idx_entries)} "
            f"| elapsed={manifest['elapsed_s']}s",
            flush=True,
        )
    else:
        manifest = {
            "schema_version": "1.0",
            "layout": "legacy_tex_base",
            "source_blend": str(in_path),
            "source_md5": _md5_file(in_path),
            "unpacked_blend": saved.name,
            "blend_mb": blend_mb,
            "blend_bytes": saved.stat().st_size,
            "blend_sha256": blend_sha256,
            "blend_md5": blend_md5,
            "tex_base_count": len(used_files_in_release),
            "tex_base_mb": tex_mb,
            "total_pkg_mb": round(blend_mb + tex_mb, 2),
            "blender_version": bpy.app.version_string,
            "elapsed_s": round(time.time() - t0, 2),
            "view_layer_files": vl_files,
        }
        _atomic_write_json(out_dir / "manifest_render_pkg.json", manifest)
        print(
            f"[EXPORT_PKG] OK {saved.name} ({blend_mb} MB) + tex_base ({len(used_files_in_release)} archivos, {tex_mb} MB) "
            f"| elapsed={manifest['elapsed_s']}s",
            flush=True,
        )
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="Exporta paquete desempaquetado render_pkg_t4 (legacy o shared_releases).")
    ap.add_argument("--input", default="")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--shared-tex-dir", default="")
    ap.add_argument("--release-id", default="")
    ap.add_argument("--current-pointer", default="CURRENT.json")
    ap.add_argument("--legacy-layout", action="store_true")
    ap.add_argument("--gc-unused", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--blender", default="")
    ap.add_argument("--export-worker", action="store_true")
    ap.add_argument("--verify-worker", action="store_true")
    return ap.parse_args(argv)


def main() -> int:
    args = parse_args(sys.argv)
    if args.export_worker:
        st_dir = Path(args.shared_tex_dir).resolve() if args.shared_tex_dir else None
        return _run_export_worker(
            Path(args.input).resolve(),
            Path(args.out_dir).resolve(),
            release_id=str(args.release_id or ""),
            shared_tex_dir=st_dir,
            legacy_layout=bool(args.legacy_layout),
            current_pointer=str(args.current_pointer or "CURRENT.json"),
        )
    if args.verify_worker:
        return _run_verify_worker(Path(args.input).resolve())

    if args.gc_unused:
        out_dir = Path(args.out_dir or (REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4")).resolve()
        st_dir = Path(args.shared_tex_dir).resolve() if args.shared_tex_dir else (out_dir / "tex_base_shared").resolve()
        return _run_gc_unused(out_dir, st_dir, apply_delete=bool(args.apply))

    if not args.input or not args.out_dir:
        raise SystemExit(
            "Uso: python scripts/realismo/exportar_paquete_render_t4.py --input <in.blend> --out-dir <dir> "
            "[--release-id <id> --shared-tex-dir <dir>] [--legacy-layout]"
        )
    in_path = Path(args.input).resolve()
    out_dir = Path(args.out_dir).resolve()
    if not in_path.is_file():
        print(f"[ERROR] No existe --input: {in_path}", file=sys.stderr)
        return 1
    blender_bin = resolve_blender_bin(args.blender or None, version="3.6")
    if not blender_bin.is_file():
        print(f"[ERROR] No se encontro Blender 3.6 en: {blender_bin}", file=sys.stderr)
        return 1

    worker_cmd = [
        str(blender_bin), "-b", "--factory-startup",
        "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()),
        "--", "--export-worker",
        "--input", str(in_path),
        "--out-dir", str(out_dir),
    ]
    if args.release_id:
        worker_cmd.extend(["--release-id", str(args.release_id)])
    if args.current_pointer:
        worker_cmd.extend(["--current-pointer", str(args.current_pointer)])
    if args.shared_tex_dir:
        worker_cmd.extend(["--shared-tex-dir", str(args.shared_tex_dir)])
    if args.legacy_layout:
        worker_cmd.append("--legacy-layout")

    rc1 = subprocess.run(worker_cmd).returncode
    if rc1 != 0:
        return rc1

    use_shared = bool(not args.legacy_layout and (args.release_id or args.shared_tex_dir))
    if use_shared:
        eff_id = str(args.release_id).strip() or in_path.stem
        out_blend = out_dir / "releases" / f"{eff_id}_UNPACKED.blend"
    else:
        out_blend = out_dir / "10_MAESTRO_T4_UNPACKED.blend"

    rc2 = subprocess.run([
        str(blender_bin), "-b", "--factory-startup",
        "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()),
        "--", "--verify-worker",
        "--input", str(out_blend),
    ]).returncode
    return rc2


if __name__ == "__main__":
    raise SystemExit(main())
