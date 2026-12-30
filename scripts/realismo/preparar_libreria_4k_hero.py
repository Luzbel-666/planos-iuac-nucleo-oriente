#!/usr/bin/env python3
"""
scripts/realismo/preparar_libreria_4k_hero.py

Construye `escenas/assets/textures_4k_hero/` + `manifest_4k_hero.json` a partir
de `04_Trabajo en equipo/catalogo_hero_4k.json`:
  1. Consulta dinamicamente Poly Haven API (`?t=textures` / `?t=hdris`) para
     verificar cada slug y elegir alternativa 4K valida si cambio de nombre.
  2. Respaldo CC0 automatico con ambientCG 4K (`https://ambientcg.com/api/v2/full_json`)
     cuando un slug no existe en Poly Haven o no ofrece 4K.
  3. Codificacion estricta de memoria T4:
     - diff:  4096x4096 JPEG q=90 optimize=True progressive=False (64 MB VRAM)
     - nor_gl: 4096x4096 o 2048x2048 JPEG q=92 subsampling=0 (64 / 16 MB VRAM)
     - rough: 4096x4096 1-canal L JPEG q=90 (16 MB VRAM) + variante _inv para smoothness/gloss
     - ao:    2048x2048 1-canal L JPEG q=90 (4 MB VRAM)
     - metal: 2048x2048 1-canal L PNG optimize=True (4 MB VRAM)
     - hdri:  4096x2048 EXR 16-bit Half-Float ZIP via Blender 3.6 (64 MB VRAM)

Uso:
  python scripts/realismo/preparar_libreria_4k_hero.py \\
    --catalog "04_Trabajo en equipo/catalogo_hero_4k.json" \\
    --out-dir "escenas/assets/textures_4k_hero"
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageChops, ImageFile, ImageOps

ImageFile.MAXBLOCK = 8 * 1024 * 1024
ImageFile.LOAD_TRUNCATED_IMAGES = True
Image.MAX_IMAGE_PIXELS = None

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.paths import resolve_blender_bin  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (PlanosIUAC-4K-Builder/1.0)"}


def _http_get_json(url: str, timeout: int = 30) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_download_bytes(url: str, timeout: int = 180) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _resize_square_or_max(im: Image.Image, target: int) -> Image.Image:
    w, h = im.size
    if max(w, h) == target:
        return im
    if w >= h:
        nw = target
        nh = max(1, int(round(h * (target / float(w)))))
    else:
        nh = target
        nw = max(1, int(round(w * (target / float(h)))))
    return im.resize((nw, nh), Image.Resampling.LANCZOS)


def _save_jpeg_safe(im: Image.Image, dst: Path, **kw: Any) -> None:
    try:
        im.save(dst, format="JPEG", optimize=True, progressive=False, **kw)
    except OSError:
        # Fallback sin optimize para imagenes 4K de muy alta entropia (evita 'Suspension not allowed here')
        im.save(dst, format="JPEG", optimize=False, progressive=False, **kw)


def _save_encoded(im: Image.Image, dst: Path, slot: str, nor_res: int) -> dict[str, Any]:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if slot == "diff":
        work = _resize_square_or_max(im.convert("RGB"), 4096)
        _save_jpeg_safe(work, dst, quality=90)
        mode, bpp = "RGB", 4
    elif slot == "nor_gl":
        work = _resize_square_or_max(im.convert("RGB"), nor_res)
        _save_jpeg_safe(work, dst, quality=92, subsampling=0)
        mode, bpp = "RGB", 4
    elif slot == "rough":
        work = _resize_square_or_max(im.convert("L"), 4096)
        _save_jpeg_safe(work, dst, quality=90)
        mode, bpp = "L", 1
    elif slot == "ao":
        work = _resize_square_or_max(im.convert("L"), 2048)
        _save_jpeg_safe(work, dst, quality=90)
        mode, bpp = "L", 1
    elif slot == "metal":
        work = _resize_square_or_max(im.convert("L"), 2048)
        work.save(dst, format="PNG", optimize=True, compress_level=6)
        mode, bpp = "L", 1
    else:
        raise ValueError(f"Slot desconocido: {slot}")
    w, h = work.size
    return {
        "w": w,
        "h": h,
        "mode": mode,
        "disk_mb": round(dst.stat().st_size / 1048576.0, 2),
        "vram_mb": round((w * h * bpp) / 1048576.0, 2),
    }


def _open_map_image(raw: bytes, blender_bin: Path, is_exr: bool) -> Image.Image:
    if not is_exr:
        im = Image.open(io.BytesIO(raw))
        im.load()
        if im.mode in ("I;16", "I", "F"):
            arr = np.asarray(im, dtype=np.float32)
            if arr.max() > 255.0:
                arr = np.clip(arr / 65535.0 * 255.0, 0.0, 255.0)
            return Image.fromarray(arr.astype(np.uint8), mode="L")
        return im
    # Extraer EXR via Blender 3.6 a PNG 8-bit lossless temporal
    with tempfile.TemporaryDirectory(prefix="iuac_exr_dl_") as td:
        exr_p = Path(td) / "in.exr"
        png_p = Path(td) / "out.png"
        exr_p.write_bytes(raw)
        expr = (
            "import bpy; "
            f"im=bpy.data.images.load(r'{exr_p}'); "
            "sc=bpy.context.scene; sc.view_settings.view_transform='Raw'; sc.view_settings.look='None'; "
            "sc.render.image_settings.file_format='PNG'; sc.render.image_settings.color_depth='8'; "
            "sc.render.image_settings.color_mode='RGB'; "
            f"im.save_render(r'{png_p}', scene=sc)"
        )
        subprocess.run([str(blender_bin), "-b", "--factory-startup", "--python-expr", expr], check=True)
        out = Image.open(png_p)
        out.load()
        return out.copy()


def _convert_hdri_to_half16_zip(src_exr: Path, dst_exr: Path, blender_bin: Path) -> dict[str, Any]:
    dst_exr.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="iuac_hdri_zip_") as td:
        rep_p = Path(td) / "rep.json"
        expr = (
            "import bpy, json, numpy as np; "
            f"im=bpy.data.images.load(r'{src_exr}'); "
            "a=np.empty(len(im.pixels), dtype=np.float32); im.pixels.foreach_get(a); "
            "p=a.reshape((-1, im.channels))[:,:3]; omax=float(np.nanmax(p)); omean=float(np.nanmean(p)); op99=float(np.percentile(p,99.99)); "
            "sc=bpy.context.scene; "
            "vt=[e.identifier for e in sc.view_settings.bl_rna.properties['view_transform'].enum_items]; "
            "sc.view_settings.view_transform='Raw' if 'Raw' in vt else 'Standard'; "
            "sc.view_settings.look='None'; sc.view_settings.exposure=0.0; sc.view_settings.gamma=1.0; "
            "sc.view_settings.use_curve_mapping=False; "
            "is_=sc.render.image_settings; is_.file_format='OPEN_EXR'; is_.color_depth='16'; "
            "is_.color_mode='RGB'; is_.exr_codec='ZIP'; "
            f"im.save_render(r'{dst_exr}', scene=sc); "
            f"r=bpy.data.images.load(r'{dst_exr}'); "
            "ra=np.empty(len(r.pixels), dtype=np.float32); r.pixels.foreach_get(ra); "
            "rp=ra.reshape((-1, r.channels))[:,:3]; rmax=float(np.nanmax(rp)); rmean=float(np.nanmean(rp)); rp99=float(np.percentile(rp,99.99)); "
            "res={'w':int(r.size[0]),'h':int(r.size[1]),'orig_max':omax,'new_max':rmax,'peak_ratio_f16':rmax/max(1e-6,min(omax,65504.0)),'p9999_ratio':rp99/max(1e-6,op99),'mean_diff':abs(rmean-omean)/max(1e-6,abs(omean))}; "
            f"open(r'{rep_p}','w').write(json.dumps(res))"
        )
        subprocess.run([str(blender_bin), "-b", "--factory-startup", "--python-expr", expr], check=True)
        rep = json.loads(rep_p.read_text(encoding="utf-8"))
        rep["disk_mb"] = round(dst_exr.stat().st_size / 1048576.0, 2)
        rep["vram_mb"] = round((rep["w"] * rep["h"] * 8) / 1048576.0, 2)
        return rep


def _download_polyhaven_texture(
    slug: str,
    wanted_maps: list[str],
    out_sub: Path,
    nor_res: int,
    invert_slots: dict[str, str],
    blender_bin: Path,
) -> dict[str, dict[str, Any]]:
    data = _http_get_json(f"https://api.polyhaven.com/files/{slug}", timeout=30)
    ph_key_map = {
        "diff": ("Diffuse", "diff", "col", "albedo"),
        "nor_gl": ("nor_gl", "Normal"),
        "rough": ("Rough", "rough"),
        "ao": ("AO", "ao"),
        "metal": ("Metal", "metal"),
    }
    saved: dict[str, dict[str, Any]] = {}
    for slot in wanted_maps:
        candidates = ph_key_map.get(slot, (slot,))
        found_key = next((k for k in candidates if k in data), None)
        if not found_key:
            continue
        res_dict = data[found_key]
        res_pick = "4k" if (slot in ("diff", "rough") or (slot == "nor_gl" and nor_res >= 4096)) else "2k"
        if res_pick not in res_dict:
            res_pick = "4k" if "4k" in res_dict else ("2k" if "2k" in res_dict else next(iter(res_dict.keys()), ""))
        if not res_pick or res_pick not in res_dict:
            continue
        fmts = res_dict[res_pick]
        fmt_pick = "jpg" if "jpg" in fmts else ("png" if "png" in fmts else ("exr" if "exr" in fmts else ""))
        if not fmt_pick:
            continue
        url = fmts[fmt_pick]["url"]
        print(f"    [PH] {slug} {slot} ({res_pick} {fmt_pick})...", flush=True)
        raw = _http_download_bytes(url, timeout=180)
        im = _open_map_image(raw, blender_bin, is_exr=(fmt_pick == "exr"))
        ext = ".png" if slot == "metal" else ".jpg"
        dst = out_sub / f"{slot}{ext}"
        meta = _save_encoded(im, dst, slot, nor_res)
        meta["file"] = f"{out_sub.name}/{dst.name}"
        meta["source"] = f"polyhaven:{slug}:{res_pick}:{fmt_pick}"
        saved[slot] = meta
        if slot == "rough" and invert_slots:
            for inv_name, src_slot in invert_slots.items():
                if src_slot == "rough":
                    inv_im = ImageOps.invert(im.convert("L"))
                    inv_dst = out_sub / f"{inv_name}_inv.jpg"
                    inv_meta = _save_encoded(inv_im, inv_dst, "rough", nor_res)
                    inv_meta["file"] = f"{out_sub.name}/{inv_dst.name}"
                    inv_meta["source"] = f"polyhaven:{slug}:inverted_from_rough"
                    saved[f"{inv_name}_inv"] = inv_meta
    return saved


def _download_ambientcg_4k(
    asset_id: str,
    wanted_maps: list[str],
    out_sub: Path,
    nor_res: int,
    invert_slots: dict[str, str],
) -> dict[str, dict[str, Any]]:
    data = _http_get_json(f"https://ambientcg.com/api/v2/full_json?id={asset_id}&include=downloadData", timeout=30)
    assets = data.get("foundAssets", [])
    if not assets:
        return {}
    dl_cats = assets[0].get("downloadFolders", {}).get("default", {}).get("downloadFiletypeCategories", {})
    jpg_dls = dl_cats.get("zip", {}).get("downloads", [])
    chosen = next((d for d in jpg_dls if "4K-JPG" in str(d.get("attribute", ""))), None)
    if chosen is None:
        chosen = next((d for d in jpg_dls if "4K-PNG" in str(d.get("attribute", ""))), None)
    if chosen is None:
        return {}
    url = chosen["downloadLink"]
    print(f"    [ACG] Descargando {asset_id} ({chosen.get('attribute')})...", flush=True)
    zbytes = _http_download_bytes(url, timeout=240)
    saved: dict[str, dict[str, Any]] = {}
    match_tokens = {
        "diff": ("_Color.",),
        "nor_gl": ("_NormalGL.",),
        "rough": ("_Roughness.",),
        "ao": ("_AmbientOcclusion.",),
        "metal": ("_Metalness.",),
    }
    with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
        names = zf.namelist()
        for slot in wanted_maps:
            toks = match_tokens.get(slot, ())
            hit = next((nm for nm in names if any(t in nm for t in toks)), None)
            if not hit:
                continue
            im = Image.open(io.BytesIO(zf.read(hit)))
            im.load()
            ext = ".png" if slot == "metal" else ".jpg"
            dst = out_sub / f"{slot}{ext}"
            meta = _save_encoded(im, dst, slot, nor_res)
            meta["file"] = f"{out_sub.name}/{dst.name}"
            meta["source"] = f"ambientcg:{asset_id}:{chosen.get('attribute')}"
            saved[slot] = meta
            if slot == "rough" and invert_slots:
                for inv_name, src_slot in invert_slots.items():
                    if src_slot == "rough":
                        inv_im = ImageOps.invert(im.convert("L"))
                        inv_dst = out_sub / f"{inv_name}_inv.jpg"
                        inv_meta = _save_encoded(inv_im, inv_dst, "rough", nor_res)
                        inv_meta["file"] = f"{out_sub.name}/{inv_dst.name}"
                        inv_meta["source"] = f"ambientcg:{asset_id}:inverted_from_rough"
                        saved[f"{inv_name}_inv"] = inv_meta
    return saved


def main() -> int:
    ap = argparse.ArgumentParser(description="Prepara libreria selectiva Hero 4K (Poly Haven + respaldo ambientCG).")
    ap.add_argument("--catalog", default=str(REPO_ROOT / "04_Trabajo en equipo" / "catalogo_hero_4k.json"))
    ap.add_argument("--out-dir", default=str(REPO_ROOT / "escenas" / "assets" / "textures_4k_hero"))
    ap.add_argument("--blender", default="")
    ap.add_argument("--skip-existing", action="store_true", default=True)
    args = ap.parse_args()

    cat_p = Path(args.catalog).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    blender_bin = resolve_blender_bin(args.blender or None, version="3.6")
    catalog = json.loads(cat_p.read_text(encoding="utf-8"))

    print("[HERO_4K] Consultando indice oficial de Poly Haven...", flush=True)
    ph_textures: set[str] = set()
    ph_hdris: set[str] = set()
    try:
        ph_textures = set(_http_get_json("https://api.polyhaven.com/assets?t=textures", timeout=30).keys())
        ph_hdris = set(_http_get_json("https://api.polyhaven.com/assets?t=hdris", timeout=30).keys())
        print(f"[HERO_4K] Poly Haven index: textures={len(ph_textures)} hdris={len(ph_hdris)}", flush=True)
    except Exception as exc:
        print(f"[HERO_4K] WARN fallo consulta indice Poly Haven ({exc}); continuando con slugs declarados.", flush=True)

    man_p = out_dir / "manifest_4k_hero.json"
    existing_man = json.loads(man_p.read_text(encoding="utf-8")) if man_p.is_file() else {}
    entries_out: dict[str, dict[str, Any]] = dict(existing_man.get("entries", {}))
    summary: list[dict[str, Any]] = []

    for entry in sorted(catalog.get("entries", []), key=lambda e: int(e.get("priority", 99))):
        eid = str(entry["id"])
        if entry.get("keep_native_only"):
            summary.append({"id": eid, "status": "native_4k_kept"})
            continue
        if entry.get("share_from_id"):
            summary.append({"id": eid, "status": f"shared_from:{entry['share_from_id']}"})
            continue

        if entry.get("asset_type") == "hdri":
            hdris_dir = out_dir / "hdris"
            out_name = str(entry["output_filename"])
            dst_exr = hdris_dir / out_name
            if args.skip_existing and dst_exr.is_file() and dst_exr.stat().st_size > 1_000_000 and eid in entries_out:
                print(f"[HERO_4K] SKIP {eid} (ya existe {out_name})", flush=True)
                summary.append({"id": eid, "status": "cached_hdri", "file": out_name})
                continue
            src_local = REPO_ROOT / str(entry.get("local_source", ""))
            tmp_dl = None
            try:
                if not src_local.is_file():
                    slug = str(entry["polyhaven_slug"])
                    if ph_hdris and slug not in ph_hdris:
                        raise RuntimeError(f"HDRI slug no encontrado: {slug}")
                    fdata = _http_get_json(f"https://api.polyhaven.com/files/{slug}", timeout=30)
                    url = fdata["hdri"]["4k"]["exr"]["url"]
                    tmp_dl = hdris_dir / f"_dl_{slug}_4k.exr"
                    hdris_dir.mkdir(parents=True, exist_ok=True)
                    print(f"[HERO_4K] Descargando HDRI 4K {slug}...", flush=True)
                    tmp_dl.write_bytes(_http_download_bytes(url, timeout=240))
                    src_local = tmp_dl
                print(f"[HERO_4K] Convirtiendo HDRI -> 16-bit Half-Float ZIP: {out_name}", flush=True)
                rep = _convert_hdri_to_half16_zip(src_local, dst_exr, blender_bin)
                entries_out[eid] = {"hdri": {"file": f"hdris/{out_name}", **rep, "source": f"polyhaven:{entry['polyhaven_slug']}"}}
                summary.append({"id": eid, "status": "ok_hdri", **rep})
            finally:
                if tmp_dl is not None:
                    tmp_dl.unlink(missing_ok=True)
            continue

        out_sub = out_dir / eid
        wanted_maps = list(entry.get("maps", ["diff", "nor_gl", "rough"]))
        nor_res = int(entry.get("nor_res", 2048))
        invert_slots = dict(entry.get("invert_slots", {}) or {})

        if args.skip_existing and eid in entries_out and len(entries_out[eid]) >= len(wanted_maps):
            all_ok = all((out_dir / entries_out[eid][k]["file"]).is_file() for k in entries_out[eid])
            if all_ok:
                print(f"[HERO_4K] SKIP {eid} (ya existe en cache)", flush=True)
                summary.append({"id": eid, "status": "cached", "maps": sorted(entries_out[eid].keys())})
                continue

        print(f"[HERO_4K] #{entry['priority']:02d} {eid} ...", flush=True)
        slug_cands = [entry.get("polyhaven_slug", "")] + list(entry.get("polyhaven_alt_slugs", []))
        slug_cands = [s for s in slug_cands if s]
        picked_slug = next((s for s in slug_cands if (not ph_textures) or (s in ph_textures)), None)
        saved_maps: dict[str, dict[str, Any]] = {}
        if picked_slug is not None:
            try:
                saved_maps = _download_polyhaven_texture(picked_slug, wanted_maps, out_sub, nor_res, invert_slots, blender_bin)
            except Exception as exc:
                print(f"    [WARN] Poly Haven fallo ({picked_slug}): {exc}", flush=True)

        # Respaldo CC0 con ambientCG 4K si faltan mapas
        acg_id = str(entry.get("ambientcg_fallback_id") or "")
        missing = [m for m in wanted_maps if m not in saved_maps]
        if missing and acg_id:
            try:
                acg_maps = _download_ambientcg_4k(acg_id, missing, out_sub, nor_res, invert_slots)
                saved_maps.update(acg_maps)
            except Exception as exc:
                print(f"    [WARN] ambientCG fallo ({acg_id}): {exc}", flush=True)

        if saved_maps:
            entries_out[eid] = saved_maps
            summary.append({"id": eid, "status": "ok", "slug": picked_slug or acg_id, "maps": sorted(saved_maps.keys())})
        else:
            summary.append({"id": eid, "status": "failed", "slug": picked_slug})

        # Guardar progreso incremental tras cada set
        total_disk = sum(m.get("disk_mb", 0.0) for ent in entries_out.values() for m in ent.values())
        man_p.write_text(
            json.dumps({"total_disk_mb": round(total_disk, 2), "entries": entries_out, "summary": summary}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    total_disk = sum(m.get("disk_mb", 0.0) for ent in entries_out.values() for m in ent.values())
    man_p.write_text(
        json.dumps({"total_disk_mb": round(total_disk, 2), "entries": entries_out, "summary": summary}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    failed = [s["id"] for s in summary if s.get("status") == "failed"]
    print(f"[HERO_4K] LISTO | sets={len(entries_out)} | total_disk={total_disk:.1f} MB | failed={failed}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
