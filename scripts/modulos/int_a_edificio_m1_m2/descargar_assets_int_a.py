"""
scripts/modulos/int_a_edificio_m1_m2/descargar_assets_int_a.py

Descarga modelos 3D reales y gratuitos de BlenderKit (`is_free:true`) para reemplazar
los 7 grupos de props procedurales restantes dentro de la cabina TWR integrada en INT_A:
  1. M2_Aire_Acondicionado_Consola  <- Portable Air Conditioner - White
  2. M2_Tablero_Electrico_TWR       <- Electrical control panel
  3. M2_Detector_Humo               <- Smoke detector (Intelbras DFE 521)
  4. M2_Difusor_HVAC_1/2            <- HVAC Vent 3D Scanned (blend 1K)
  5. M2_Letrero_Salida              <- Exit sign (PT/EN)
  6. M2_Sim_Panel_Control_Dual      <- Intercom Hikvision DS-KH7300EY
  7. M2_Silla_Evaluador_Desp/Pleg   <- Folding Chair (black padded seat/backrest)

No modifica M1, M2 ni scripts fuera de `scripts/modulos/int_a_edificio_m1_m2/`.
Guarda binarios en `escenas/assets/models/int_a_m1_m2/` (bloqueado por .gitignore)
y manifiesto en `escenas/assets/models/int_a_m1_m2/manifest_assets_int_a.json`.

Uso:
    python3 scripts/modulos/int_a_edificio_m1_m2/descargar_assets_int_a.py
"""
from __future__ import annotations

import io
import json
import struct
import sys
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODELS_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "int_a_m1_m2"
MANIFEST_PATH = MODELS_DIR / "manifest_assets_int_a.json"
UA = {"User-Agent": "PlanosIUAC-IntA/1.0"}


def fetch_json(url: str, timeout: int = 25) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_url(url: str, dest: Path, timeout: int = 120) -> Path:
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


def convert_glb_webp_to_blender36(src_glb: Path, dst_glb: Path, max_px: int = 1024) -> Path:
    """Convierte imágenes WebP embebidas en GLB (no soportadas por Blender 3.6) a JPEG/PNG <= max_px."""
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
        gltf["bufferViews"].append({"buffer": 0, "byteOffset": new_off, "byteLength": len(new_bytes)})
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
    print(f"  [glb-b36] {dst_glb.name}: {converted} imgs convertidas <= {max_px}px ({dst_glb.stat().st_size / 1024:.1f} KB)")
    return dst_glb


def download_blenderkit_free(
    label: str,
    asset_base_id: str,
    stem: str,
    prefer_gltf: bool = True,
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
        existing = sorted(target_dir.glob("*.blend"))
        if existing:
            print(f"[BlenderKit] Ya existe {label}: {existing[0].name}", flush=True)
            return {
                "source": "blenderkit_free",
                "name": label,
                "asset_base_id": asset_base_id,
                "file_type": "blend",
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
        else ["resolution_1K", "blend", "resolution_2K", "resolution_0_5K"]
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
    download_url(file_url, dest, timeout=180)

    entry_path = dest
    if ext == ".zip":
        with zipfile.ZipFile(dest, "r") as zf:
            zf.extractall(target_dir)
        dest.unlink(missing_ok=True)
        cands = sorted(target_dir.rglob("*.blend")) + sorted(target_dir.rglob("*.gltf")) + sorted(target_dir.rglob("*.glb"))
        if not cands:
            raise RuntimeError(f"Zip de BlenderKit vacío o sin .blend/.gltf/.glb: {label}")
        entry_path = cands[0]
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
    manifest: dict[str, Any] = {"models": {}, "errors": []}

    bk_items = [
        ("Portable Air Conditioner - White", "c73cedc0-5108-49a9-af5b-7ee5af5c9164", "bk_ac_portable", True),
        ("Electrical control panel", "014eedf5-987a-4dd2-952e-ce4822fdf1a9", "bk_elec_panel", True),
        ("Smoke detector Intelbras DFE 521", "20e0256b-adb0-4b05-8c32-b2655ac1006e", "bk_smoke_detector", True),
        ("HVAC Vent 3D Scanned", "29d302a8-4256-4d18-ab8e-b7ec369c291a", "bk_hvac_vent", False),
        ("Exit sign (PT/EN)", "9c290d7c-13db-4770-8a8e-c6a9c0e60bde", "bk_exit_sign", True),
        ("Intercom Hikvision DS-KH7300EY", "53541b8b-d845-471c-ad32-41bcde1c8039", "bk_wall_panel_hik", True),
        ("Folding Chair", "f2501274-3807-465c-a03e-f3a1cd97438e", "bk_folding_chair", True),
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
    print(f"  Modelos: {len(manifest['models'])} | Errores: {len(manifest['errors'])}")
    if manifest["errors"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
