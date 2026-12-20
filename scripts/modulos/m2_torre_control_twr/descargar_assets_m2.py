"""
scripts/modulos/m2_torre_control_twr/descargar_assets_m2.py

Descarga modelos 3D reales y texturas PBR CC0/gratuitas (máx. 2K protagonistas, 1K props)
para el módulo M2 (Cabina TWR - Piso 3) respetando las prioridades del equipo:
  1a. Biblioteca local del proyecto en Google Drive (via `gdrive` CLI)
  1b. Poly Haven API (CC0, glTF 1K con JPG, cero EXR 4K/8K)
  1c. ambientCG API (CC0, paquetes 1K-JPG / 2K-JPG, solo Color/Roughness/Metalness/NormalGL)
  1d. BlenderKit gratuito (`is_free:true`, sin API key, prefiriendo glTF/GLB)

Todos los binarios se guardan de forma aislada en:
  - escenas/assets/models/m2_twr/
  - escenas/assets/textures/m2_twr/pbr_cc0/
y se documentan en `escenas/assets/models/m2_twr/manifest_assets_m2.json`.

Uso:
  python3 scripts/modulos/m2_torre_control_twr/descargar_assets_m2.py
"""
from __future__ import annotations

import hashlib
import io
import json
import struct
import subprocess
import sys
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODELS_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "m2_twr"
PBR_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "m2_twr" / "pbr_cc0"
MANIFEST_PATH = MODELS_DIR / "manifest_assets_m2.json"

UA = {"User-Agent": "PlanosIUAC-M2/1.0"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_json(url: str, timeout: int = 25) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_url(url: str, dest: Path, timeout: int = 90) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 0:
        return dest
    req = urllib.request.Request(url, headers=UA)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(req, timeout=timeout) as resp, tmp.open("wb") as out:
        while True:
            chunk = resp.read(1 << 16)
            if not chunk:
                break
            out.write(chunk)
    tmp.replace(dest)
    return dest


def download_drive_file(file_id: str, dest: Path) -> dict[str, Any]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not (dest.is_file() and dest.stat().st_size > 0):
        print(f"[Drive] Descargando {dest.name} ({file_id})...", flush=True)
        subprocess.run(
            ["gdrive", "readonly", "download", file_id, "--out", str(dest)],
            check=True,
        )
    else:
        print(f"[Drive] Ya existe {dest.name} ({dest.stat().st_size / 1024:.1f} KB)", flush=True)
    return {
        "source": "drive_proyecto",
        "drive_id": file_id,
        "path": str(dest.relative_to(PROJECT_ROOT)),
        "size_bytes": dest.stat().st_size,
        "sha256": sha256_file(dest),
    }


def download_polyhaven_gltf_model(asset_id: str, res: str = "1k") -> dict[str, Any]:
    out_dir = MODELS_DIR / f"ph_{asset_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = fetch_json(f"https://api.polyhaven.com/files/{asset_id}")
    entry = meta["gltf"][res]["gltf"]
    main_url = entry["url"]
    main_name = Path(urllib.parse.urlparse(main_url).path).name
    main_path = out_dir / main_name
    print(f"[PolyHaven] Modelo {asset_id} ({res} gltf)...", flush=True)
    download_url(main_url, main_path)

    downloaded = [str(main_path.relative_to(PROJECT_ROOT))]
    for rel_inc, inc_info in entry.get("include", {}).items():
        inc_dest = out_dir / rel_inc
        download_url(inc_info["url"], inc_dest)
        downloaded.append(str(inc_dest.relative_to(PROJECT_ROOT)))

    return {
        "source": "polyhaven_cc0",
        "asset_id": asset_id,
        "format": f"gltf_{res}",
        "entry": str(main_path.relative_to(PROJECT_ROOT)),
        "files_count": len(downloaded),
        "total_bytes": sum((PROJECT_ROOT / p).stat().st_size for p in downloaded),
    }


def download_polyhaven_texture(asset_id: str, res: str = "2k") -> dict[str, Any]:
    out_dir = PBR_DIR / asset_id
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = fetch_json(f"https://api.polyhaven.com/files/{asset_id}")
    print(f"[PolyHaven] Textura {asset_id} ({res} jpg)...", flush=True)
    maps: dict[str, str] = {}
    for map_key in ("Diffuse", "Rough", "nor_gl"):
        if map_key not in meta:
            continue
        fmt_info = meta[map_key].get(res, {}).get("jpg")
        if not fmt_info:
            continue
        fname = Path(urllib.parse.urlparse(fmt_info["url"]).path).name
        dest = out_dir / fname
        download_url(fmt_info["url"], dest)
        maps[map_key] = str(dest.relative_to(PROJECT_ROOT))
    return {
        "source": "polyhaven_cc0",
        "asset_id": asset_id,
        "resolution": res,
        "maps": maps,
    }


def download_ambientcg_texture(asset_id: str, attr_target: str) -> dict[str, Any]:
    out_dir = PBR_DIR / asset_id
    out_dir.mkdir(parents=True, exist_ok=True)
    # Reutilizar si ya hay mapas extraídos
    existing_jpgs = sorted(out_dir.glob("*.jpg"))
    if existing_jpgs:
        print(f"[ambientCG] Ya existe {asset_id} ({len(existing_jpgs)} JPGs)", flush=True)
        return {
            "source": "ambientcg_cc0",
            "asset_id": asset_id,
            "attribute": attr_target,
            "maps": {p.name: str(p.relative_to(PROJECT_ROOT)) for p in existing_jpgs},
        }

    meta = fetch_json(f"https://ambientcg.com/api/v2/full_json?id={asset_id}&include=downloadData")
    found = meta.get("foundAssets", [])
    if not found:
        raise RuntimeError(f"ambientCG asset no encontrado: {asset_id}")
    downloads = (
        found[0]
        .get("downloadFolders", {})
        .get("default", {})
        .get("downloadFiletypeCategories", {})
        .get("zip", {})
        .get("downloads", [])
    )
    chosen = next((d for d in downloads if d.get("attribute") == attr_target), None)
    if chosen is None:
        raise RuntimeError(f"ambientCG {asset_id} sin atributo '{attr_target}'")

    zip_path = out_dir / f"{asset_id}_{attr_target}.zip"
    print(f"[ambientCG] Descargando {asset_id} ({attr_target})...", flush=True)
    download_url(chosen["downloadLink"], zip_path, timeout=120)

    keep_tokens = ("_Color.", "_Roughness.", "_Metalness.", "_NormalGL.")
    kept: dict[str, str] = {}
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.namelist():
            bname = Path(member).name
            if not bname.lower().endswith(".jpg"):
                continue
            if any(tok in bname for tok in keep_tokens):
                target = out_dir / bname
                with zf.open(member) as src, target.open("wb") as dst:
                    dst.write(src.read())
                kept[bname] = str(target.relative_to(PROJECT_ROOT))
    zip_path.unlink(missing_ok=True)
    print(f"  -> Extraídos {len(kept)} mapas JPG (zip eliminado): {list(kept.keys())}", flush=True)
    return {
        "source": "ambientcg_cc0",
        "asset_id": asset_id,
        "attribute": attr_target,
        "maps": kept,
    }


def convert_glb_webp_to_blender36(src_glb: Path, dst_glb: Path, max_px: int = 1024) -> Path:
    """Convierte imágenes embedded WebP (>max_px o no) dentro de un GLB a JPEG/PNG estándar para Blender 3.6.23 LTS."""
    from PIL import Image

    raw = src_glb.read_bytes()
    magic, _version, _total_len = struct.unpack_from("<III", raw, 0)
    if magic != 0x46546C67:
        raise RuntimeError(f"Archivo GLB inválido (magic={hex(magic)}): {src_glb}")
    jlen, jtype = struct.unpack_from("<II", raw, 12)
    if jtype != 0x4E4F534A:
        raise RuntimeError(f"Chunk JSON inesperado en GLB: {hex(jtype)}")
    gltf = json.loads(raw[20 : 20 + jlen].decode("utf-8"))
    bin_off = 20 + jlen
    blen, btype = struct.unpack_from("<II", raw, bin_off)
    if btype != 0x004E4942:
        raise RuntimeError(f"Chunk BIN inesperado en GLB: {hex(btype)}")
    bin_data = raw[bin_off + 8 : bin_off + 8 + blen]

    out_bin = bytearray(bin_data)

    def pad4(buf: bytearray) -> None:
        rem = len(buf) % 4
        if rem:
            buf.extend(b"\x00" * (4 - rem))

    converted = 0
    for im in gltf.get("images", []):
        if "bufferView" not in im:
            continue
        mime = (im.get("mimeType") or "").lower()
        bv = gltf["bufferViews"][im["bufferView"]]
        offset = bv.get("byteOffset", 0)
        length = bv["byteLength"]
        img_bytes = bin_data[offset : offset + length]
        pil_im = Image.open(io.BytesIO(img_bytes))
        w, h = pil_im.size
        needs_resize = max(w, h) > max_px
        needs_mime = "webp" in mime
        if not (needs_resize or needs_mime):
            continue
        if needs_resize:
            s = max_px / float(max(w, h))
            pil_im = pil_im.resize((max(1, round(w * s)), max(1, round(h * s))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        has_alpha = pil_im.mode in ("RGBA", "LA") and pil_im.getextrema()[-1][0] < 255
        if has_alpha:
            pil_im.save(buf, format="PNG", optimize=True)
            im["mimeType"] = "image/png"
        else:
            pil_im.convert("RGB").save(buf, format="JPEG", quality=92, optimize=True)
            im["mimeType"] = "image/jpeg"
        new_bytes = buf.getvalue()
        pad4(out_bin)
        new_off = len(out_bin)
        out_bin.extend(new_bytes)
        new_bv_idx = len(gltf["bufferViews"])
        gltf["bufferViews"].append(
            {"buffer": 0, "byteOffset": new_off, "byteLength": len(new_bytes)}
        )
        im["bufferView"] = new_bv_idx
        converted += 1

    for tex in gltf.get("textures", []):
        exts = tex.get("extensions") or {}
        if "EXT_texture_webp" in exts:
            webp_ext = exts.pop("EXT_texture_webp")
            if "source" in webp_ext and "source" not in tex:
                tex["source"] = webp_ext["source"]
            if not exts:
                tex.pop("extensions", None)

    for key in ("extensionsUsed", "extensionsRequired"):
        if key in gltf:
            gltf[key] = [e for e in gltf[key] if e != "EXT_texture_webp"]
            if not gltf[key]:
                gltf.pop(key)

    pad4(out_bin)
    gltf["buffers"][0]["byteLength"] = len(out_bin)

    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4:
        json_bytes += b" "

    total = 12 + 8 + len(json_bytes) + 8 + len(out_bin)
    dst_glb.parent.mkdir(parents=True, exist_ok=True)
    with dst_glb.open("wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
        f.write(json_bytes)
        f.write(struct.pack("<II", len(out_bin), 0x004E4942))
        f.write(out_bin)
    print(f"  [glb-b36] {dst_glb.name}: {converted} imgs convertidas/redimensionadas <= {max_px}px ({dst_glb.stat().st_size / 1024:.1f} KB)")
    return dst_glb


def download_blenderkit_free(
    label: str,
    asset_base_id: str,
    stem: str,
    prefer_gltf: bool = False,
    max_tex_px: int = 1024,
) -> dict[str, Any]:
    target_dir = MODELS_DIR / stem
    target_dir.mkdir(parents=True, exist_ok=True)
    if prefer_gltf:
        converted_glb = target_dir / f"{stem}_b36.glb"
        if converted_glb.is_file() and converted_glb.stat().st_size > 0:
            print(f"[BlenderKit] Ya existe {label}: {converted_glb.name}", flush=True)
            return {
                "source": "blenderkit_free",
                "name": label,
                "asset_base_id": asset_base_id,
                "file_type": "gltf_b36",
                "entry": str(converted_glb.relative_to(PROJECT_ROOT)),
                "size_bytes": converted_glb.stat().st_size,
            }
    else:
        # Comprobar si ya existe modelo .blend descargado (ignorar .glb con EXT_texture_webp)
        existing = list(target_dir.glob("*.blend"))
        if existing:
            print(f"[BlenderKit] Ya existe {label}: {existing[0].name}", flush=True)
            return {
                "source": "blenderkit_free",
                "asset_base_id": asset_base_id,
                "entry": str(existing[0].relative_to(PROJECT_ROOT)),
                "size_bytes": existing[0].stat().st_size,
            }

    q = urllib.parse.quote(f"asset_base_id:{asset_base_id}")
    data = fetch_json(f"https://www.blenderkit.com/api/v1/search/?query={q}&page_size=2")
    results = data.get("results", [])
    if not results:
        raise RuntimeError(f"BlenderKit no encontró asset_base_id={asset_base_id} ({label})")
    asset = results[0]
    if not asset.get("isFree"):
        raise RuntimeError(f"BlenderKit asset no es gratuito: {label}")

    files = asset.get("files", [])
    preferred_order = (
        ["gltf", "gltf_godot", "blend"]
        if prefer_gltf
        else ["blend", "resolution_1K", "resolution_2K", "resolution_0_5K"]
    )
    chosen = None
    for ftype in preferred_order:
        chosen = next((fi for fi in files if fi.get("fileType") == ftype and fi.get("downloadUrl")), None)
        if chosen is not None:
            break
    if chosen is None:
        raise RuntimeError(f"BlenderKit sin descarga compatible para {label}: {[f.get('fileType') for f in files]}")

    scene_uuid = str(uuid.uuid4())
    dl_meta = fetch_json(chosen["downloadUrl"] + f"?scene_uuid={scene_uuid}")
    file_url = dl_meta.get("filePath")
    if not file_url:
        raise RuntimeError(f"BlenderKit no devolvió filePath para {label}: {dl_meta}")

    url_path = urllib.parse.urlparse(file_url).path
    ext = Path(url_path).suffix.lower() or ".bin"
    dest = target_dir / f"{stem}_raw{ext}" if prefer_gltf and ext == ".glb" else target_dir / f"{stem}{ext}"
    print(f"[BlenderKit] Descargando {label} ({chosen['fileType']} -> {dest.name})...", flush=True)
    download_url(file_url, dest, timeout=120)

    entry_path = dest
    if ext == ".zip":
        with zipfile.ZipFile(dest, "r") as zf:
            zf.extractall(target_dir)
        dest.unlink(missing_ok=True)
        gltfs = sorted(target_dir.rglob("*.gltf")) + sorted(target_dir.rglob("*.glb")) + sorted(target_dir.rglob("*.blend"))
        if not gltfs:
            raise RuntimeError(f"Zip de BlenderKit vacío o sin .gltf/.glb/.blend: {label}")
        entry_path = gltfs[0]
    elif prefer_gltf and ext == ".glb":
        converted_glb = target_dir / f"{stem}_b36.glb"
        convert_glb_webp_to_blender36(dest, converted_glb, max_px=max_tex_px)
        dest.unlink(missing_ok=True)
        entry_path = converted_glb

    size_bytes = sum(p.stat().st_size for p in target_dir.rglob("*") if p.is_file())
    print(f"  -> OK {entry_path.name} (total {size_bytes / 1024:.1f} KB)", flush=True)
    return {
        "source": "blenderkit_free",
        "name": asset.get("name"),
        "asset_base_id": asset_base_id,
        "file_type": "gltf_b36" if (prefer_gltf and entry_path.name.endswith("_b36.glb")) else chosen["fileType"],
        "entry": str(entry_path.relative_to(PROJECT_ROOT)),
        "size_bytes": size_bytes,
    }


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    PBR_DIR.mkdir(parents=True, exist_ok=True)

    manifest: dict[str, Any] = {"models": {}, "textures": {}, "errors": []}

    # 1a. Biblioteca local del proyecto en Drive (office_chair_drive reemplazada por BlenderKit)
    drive_models = [
        ("trash_bin_office", "1GEvnrie1pQUAu73agsAjIk1OHTWYqGL3", MODELS_DIR / "trash_bin_office.blend"),
        ("folder_documents", "1cYfPP2aNZc-MpcK6rUt2P37QT5sq_Mhw", MODELS_DIR / "folder_documents.glb"),
    ]
    for key, fid, dest in drive_models:
        try:
            manifest["models"][key] = download_drive_file(fid, dest)
        except Exception as exc:
            manifest["errors"].append(f"drive:{key}: {exc}")
            print(f"[WARN] drive:{key} -> {exc}", file=sys.stderr)

    # 1b. Poly Haven CC0 (1k glTF modelos + 2k JPG white_plaster_02)
    for aid in ("binoculars", "binder_notebook", "clipboard", "korean_fire_extinguisher_01"):
        try:
            manifest["models"][f"ph_{aid}"] = download_polyhaven_gltf_model(aid, res="1k")
        except Exception as exc:
            manifest["errors"].append(f"polyhaven:{aid}: {exc}")
            print(f"[WARN] polyhaven:{aid} -> {exc}", file=sys.stderr)

    try:
        manifest["textures"]["white_plaster_02"] = download_polyhaven_texture("white_plaster_02", res="2k")
    except Exception as exc:
        manifest["errors"].append(f"polyhaven:white_plaster_02: {exc}")
        print(f"[WARN] polyhaven:white_plaster_02 -> {exc}", file=sys.stderr)

    # 1c. ambientCG CC0 (JPG 1K/2K)
    for aid, attr in (
        ("Wood095", "2K-JPG"),
        ("Metal049A", "1K-JPG"),
        ("Metal046B", "1K-JPG"),
        ("Plastic012A", "1K-JPG"),
    ):
        try:
            manifest["textures"][aid] = download_ambientcg_texture(aid, attr)
        except Exception as exc:
            manifest["errors"].append(f"ambientcg:{aid}: {exc}")
            print(f"[WARN] ambientcg:{aid} -> {exc}", file=sys.stderr)

    # 1d. BlenderKit Free (is_free:true, compatible Blender 3.6.23 LTS)
    bk_items = [
        ("Coffee Mug", "d1613979-5178-48c6-9184-8b6de5d56976", "bk_coffee_mug", False),
        ("Modern Ergonomic ATC Chair", "0a3ef22a-d4c6-45fb-bb53-af7ae5bff1e6", "bk_atc_chair", True),
        ("Dell Monitor 24 inch S2421HN", "a89acc61-5bdd-4909-b60f-5c653e3ab24b", "bk_dell_monitor", True),
        ("Keyboard and Mouse Black", "5c4b5e9a-289a-489d-98fa-deffb441e5ee", "bk_kb_mouse", True),
        ("Generic Headset with Stand Black", "16e04b0a-d0e8-4855-9140-9705d9902496", "bk_headset_stand", True),
        ("Blue Yeti Microphone", "4b5d1cc0-b2ff-4ccd-9244-7427ca58827b", "bk_mic_yeti", True),
        ("IPad Tablet on Stand", "8f15145b-5150-4535-a6c1-37589abad213", "bk_ipad_stand", True),
        ("Yealink T58 Pro Video Phone", "9a818aa3-51d1-4673-9fe5-d162dfa811be", "bk_yealink_phone", True),
        ("Desktop Office Computer", "18f33c6b-9e9c-4259-96fd-eb6df7d83b6b", "bk_pc_office", True),
    ]
    for label, aid, stem, prefer_gltf in bk_items:
        try:
            manifest["models"][stem] = download_blenderkit_free(
                label, aid, stem, prefer_gltf=prefer_gltf, max_tex_px=1024
            )
        except Exception as exc:
            manifest["errors"].append(f"blenderkit:{stem}: {exc}")
            print(f"[WARN] blenderkit:{stem} -> {exc}", file=sys.stderr)

    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[DONE] Manifest guardado: {MANIFEST_PATH}")
    print(f"  Modelos: {len(manifest['models'])} | Texturas: {len(manifest['textures'])} | Errores: {len(manifest['errors'])}")
    if manifest["errors"]:
        for e in manifest["errors"]:
            print(f"  ERR: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
