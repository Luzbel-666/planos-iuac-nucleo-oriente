"""
scripts/modulos/int_b_mapa_m3_m4/descargar_assets_int_b.py

Descarga reproducible de assets 100% gratuitos (ambientCG CC0 2K PBR y
BlenderKit `is_free:true`) para el upgrade de realismo de `INT_B`, aislados
estrictamente en:
    escenas/assets/textures/int_b_m3_m4/
    escenas/assets/models/int_b_m3_m4/

Reglas RAM / Colab T4 / Blender 3.6.23 LTS:
- Superficies protagonistas: máximo 2048px (2K JPG).
- Props 3D: máximo 1024px (1K JPG/PNG), con redimensionado automático en disco.
- Cero archivos 4K/8K/EXR innecesarios.
- Registra fuentes, licencias y tamaños en manifest_int_b_assets.json.

Uso:
    python3 scripts/modulos/int_b_mapa_m3_m4/descargar_assets_int_b.py
"""
from __future__ import annotations

import io
import json
import struct
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[3]
TEX_ROOT = PROJECT_ROOT / "escenas" / "assets" / "textures" / "int_b_m3_m4"
MOD_ROOT = PROJECT_ROOT / "escenas" / "assets" / "models" / "int_b_m3_m4"
MANIFEST_PATH = MOD_ROOT / "manifest_int_b_assets.json"

UA = {"User-Agent": "Mozilla/5.0 Antigravity/1.0 (Planos-IUAC-INTB)"}
SCENE_UUID = "00000000-0000-0000-0000-000000000001"

AMBIENTCG_ASSETS = [
    ("CorrugatedSteel007A", "https://ambientcg.com/get?file=CorrugatedSteel007A_2K-JPG.zip", "Techos metálicos corrugados galvanizados de galpones"),
    ("CorrugatedSteel005", "https://ambientcg.com/get?file=CorrugatedSteel005_2K-JPG.zip", "Portones enrollables y lámina acanalada FoodKart"),
    ("Concrete034", "https://ambientcg.com/get?file=Concrete034_2K-JPG.zip", "Muros industriales de concreto envejecido"),
    ("Asphalt031", "https://ambientcg.com/get?file=Asphalt031_2K-JPG.zip", "Asfalto vial meteorizado Av. Aeropuerto"),
    ("Grass004", "https://ambientcg.com/get?file=Grass004_2K-JPG.zip", "Grama tropical de praderas y medianas"),
    ("Ground037", "https://ambientcg.com/get?file=Ground037_2K-JPG.zip", "Tierra arenosa seca para mezcla tropical"),
    ("Ground109", "https://ambientcg.com/get?file=Ground109_2K-JPG.zip", "Tierra seca arenosa beige costera para mezcla orgánica de pradera"),
]

BLENDERKIT_ASSETS = [
    ("bk_shipping_container", "630a1b69-6897-4b82-8226-7d9e7d62b128", [], "Contenedor marítimo 3D corrugado real (Maersk)"),
    ("bk_rooftop_ac", "527743d1-ffc9-4e17-83e2-7bd125dba3d4", [], "Unidad condensadora AC/HVAC de azotea"),
    ("bk_rooftop_vent", "e4485415-7e27-4e53-b5d3-948df038a2ca", ["29d302a8-4256-4d18-ab8e-b7ec369c291a"], "Extractor / ventilación industrial de azotea"),
    ("bk_box_truck", "55a75e04-d00e-4041-a5f1-a7c0d18df76e", [], "Camión de carga / reparto 3D para patios"),
    ("bk_traffic_sign_giveway", "d24e2e7b-b0f5-4252-a57f-aabf986c8795", [], "Señal vial 3D Ceda el Paso"),
    ("bk_road_sign_speed", "2134750f-42a1-4394-a99d-fda90f363ce0", [], "Señal vial 3D límite de velocidad"),
    ("bk_container_40ft", "0525be46-f7a2-4ab2-bc4c-5d4e7af72330", [], "Contenedor marítimo 40ft corrugado real (patio este)"),
    ("bk_container_20ft", "0a7d8fc7-1944-4384-abed-19bf93eb3c89", [], "Contenedor marítimo 20ft corrugado real (patio este / Drapcom)"),
    ("bk_container_used", "a2b37d7a-b35d-47e1-be1f-f12e059c0753", [], "Contenedor usado corrugado real (patio este)"),
    ("bk_guardhouse", "4eedb817-f47c-4f5d-9067-8ce661edfa0e", [], "Garita moderna de vigilancia (Aerocentro / Drapcom)"),
    ("bk_ibc_tote", "1f24aa24-a313-4d57-9717-652a484af494", [], "Contenedor IBC industrial (patio Drapcom)"),
]

KEEP_TEX_SUFFIXES = ("_Color.jpg", "_Roughness.jpg", "_NormalGL.jpg", "_Metalness.jpg")


def _http_get_bytes(url: str, timeout: int = 90) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _http_get_json(url: str, timeout: int = 25) -> dict[str, Any]:
    return json.loads(_http_get_bytes(url, timeout=timeout).decode("utf-8"))


def _cap_image_file(path: Path, max_dim: int) -> tuple[int, int]:
    with Image.open(path) as im:
        w, h = im.size
        if max(w, h) <= max_dim:
            return (w, h)
        ratio = max_dim / float(max(w, h))
        nw, nh = max(1, int(round(w * ratio))), max(1, int(round(h * ratio)))
        fmt = "JPEG" if path.suffix.lower() in (".jpg", ".jpeg") else "PNG"
        conv = im.convert("RGB") if fmt == "JPEG" else im
        resized = conv.resize((nw, nh), Image.Resampling.LANCZOS)
        if fmt == "JPEG":
            resized.save(path, format="JPEG", quality=88, optimize=True)
        else:
            resized.save(path, format="PNG", optimize=True)
        return (nw, nh)


def _cap_glb_textures(glb_path: Path, max_dim: int = 1024) -> int:
    """Reescala imágenes incrustadas en un GLB binario a max_dim y convierte WebP->JPEG/PNG para Blender 3.6.23."""
    data = glb_path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        return 0
    magic, version, _length = struct.unpack_from("<III", data, 0)
    if version != 2:
        return 0
    json_len, _json_type = struct.unpack_from("<II", data, 12)
    gltf = json.loads(data[20 : 20 + json_len].decode("utf-8"))
    bin_off = 20 + json_len
    if bin_off + 8 > len(data):
        return 0
    bin_len, _bin_type = struct.unpack_from("<II", data, bin_off)
    blob = bytearray(data[bin_off + 8 : bin_off + 8 + bin_len])
    images = gltf.get("images", [])
    buffer_views = gltf.get("bufferViews", [])
    if not images:
        return 0

    changed = 0
    new_blob = bytearray()
    img_bv_idx: dict[int, dict[str, Any]] = {}
    for im_meta in images:
        bv_i = im_meta.get("bufferView")
        if bv_i is not None:
            img_bv_idx[bv_i] = im_meta
        # Normalizar referencias WebP de extensión EXT_texture_webp en textures[]
    for tex in gltf.get("textures", []):
        ext = tex.get("extensions", {})
        if "EXT_texture_webp" in ext:
            src_idx = ext["EXT_texture_webp"].get("source")
            if src_idx is not None:
                tex["source"] = src_idx
            del ext["EXT_texture_webp"]
            changed += 1
            if not ext:
                del tex["extensions"]

    for idx, bv in enumerate(buffer_views):
        off = bv.get("byteOffset", 0)
        ln = bv["byteLength"]
        chunk = bytes(blob[off : off + ln])
        if idx in img_bv_idx:
            im_meta = img_bv_idx[idx]
            try:
                with Image.open(io.BytesIO(chunk)) as im:
                    w, h = im.size
                    orig_mime = im_meta.get("mimeType", "")
                    is_webp = orig_mime == "image/webp" or im.format == "WEBP"
                    needs_resize = max(w, h) > max_dim
                    if is_webp or needs_resize:
                        nw, nh = (w, h)
                        if needs_resize:
                            ratio = max_dim / float(max(w, h))
                            nw, nh = max(1, int(round(w * ratio))), max(1, int(round(h * ratio)))
                        buf = io.BytesIO()
                        has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
                        out_im = im.resize((nw, nh), Image.Resampling.LANCZOS) if needs_resize else im
                        if has_alpha:
                            out_im.convert("RGBA").save(buf, format="PNG", optimize=True)
                            im_meta["mimeType"] = "image/png"
                        else:
                            out_im.convert("RGB").save(buf, format="JPEG", quality=88, optimize=True)
                            im_meta["mimeType"] = "image/jpeg"
                        chunk = buf.getvalue()
                        changed += 1
            except Exception as exc:
                print(f"[GLB WARN] {glb_path.name} bv={idx}: {exc}")
        while len(new_blob) % 4 != 0:
            new_blob.append(0)
        bv["byteOffset"] = len(new_blob)
        bv["byteLength"] = len(chunk)
        new_blob.extend(chunk)
    while len(new_blob) % 4 != 0:
        new_blob.append(0)

    for field in ("extensionsUsed", "extensionsRequired"):
        if field in gltf and "EXT_texture_webp" in gltf[field]:
            gltf[field] = [x for x in gltf[field] if x != "EXT_texture_webp"]
            changed += 1
            if not gltf[field]:
                del gltf[field]

    if changed == 0:
        return 0
    gltf["buffers"][0]["byteLength"] = len(new_blob)
    jbytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(jbytes) % 4 != 0:
        jbytes += b" "
    total_len = 12 + 8 + len(jbytes) + 8 + len(new_blob)
    out = bytearray()
    out.extend(struct.pack("<III", magic, version, total_len))
    out.extend(struct.pack("<II", len(jbytes), 0x4E4F534A))
    out.extend(jbytes)
    out.extend(struct.pack("<II", len(new_blob), 0x004E4942))
    out.extend(new_blob)
    glb_path.write_bytes(bytes(out))
    return changed


def download_ambientcg() -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    TEX_ROOT.mkdir(parents=True, exist_ok=True)
    for aid, url, uso in AMBIENTCG_ASSETS:
        dst_dir = TEX_ROOT / aid
        dst_dir.mkdir(parents=True, exist_ok=True)
        existing = [f for f in dst_dir.iterdir() if f.is_file() and f.name.endswith(KEEP_TEX_SUFFIXES)]
        if len(existing) >= 3:
            sizes = {f.name: list(Image.open(f).size) for f in sorted(existing)}
            print(f"[ACG CACHE] {aid}: {len(existing)} mapas")
            entries.append({"id": aid, "source": "ambientCG CC0 2K-JPG", "url": url, "use": uso, "files": sizes})
            continue
        print(f"[ACG DL] {aid} <- {url}")
        raw = _http_get_bytes(url, timeout=120)
        kept: dict[str, list[int]] = {}
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            for member in zf.namelist():
                base = Path(member).name
                if any(base.endswith(suf) for suf in KEEP_TEX_SUFFIXES):
                    out_f = dst_dir / base
                    out_f.write_bytes(zf.read(member))
                    w, h = _cap_image_file(out_f, 2048)
                    kept[base] = [w, h]
        print(f"[ACG OK] {aid}: {kept}")
        entries.append({"id": aid, "source": "ambientCG CC0 2K-JPG", "url": url, "use": uso, "files": kept})
    return entries


def _download_bk_single(slug: str, asset_base_id: str, uso: str) -> dict[str, Any]:
    dst_dir = MOD_ROOT / slug
    dst_dir.mkdir(parents=True, exist_ok=True)
    # Caché existente
    cached = sorted(p for p in dst_dir.rglob("*") if p.is_file() and p.suffix.lower() in (".glb", ".gltf", ".blend"))
    if cached:
        print(f"[BK CACHE] {slug}: {[p.name for p in cached]}")
        return {
            "id": slug, "assetBaseId": asset_base_id, "source": "BlenderKit free (is_free:true)",
            "use": uso, "model_file": str(cached[0].relative_to(PROJECT_ROOT)),
        }

    meta = _http_get_json(f"https://www.blenderkit.com/api/v1/search/?query=asset_base_id:{asset_base_id}")
    res = meta["results"][0]
    name = res["name"]
    files = res.get("files", [])
    # Prioridad: gltf_godot (si existe), luego resolution_1K, luego blend
    preferred = []
    for want in ("gltf_godot", "resolution_1K", "blend"):
        for f in files:
            if f.get("fileType") == want and f.get("downloadUrl"):
                preferred.append((want, f["downloadUrl"]))
    if not preferred:
        raise RuntimeError(f"Sin downloadUrl compatible para {slug} ({asset_base_id})")

    last_err = None
    for ftype, dl_url in preferred:
        try:
            sep = "&" if "?" in dl_url else "?"
            resolved = _http_get_json(dl_url + f"{sep}scene_uuid={SCENE_UUID}")
            file_url = resolved.get("filePath")
            if not file_url:
                raise RuntimeError("Respuesta sin filePath")
            print(f"[BK DL] {slug} ({name}) [{ftype}]...")
            raw = _http_get_bytes(file_url, timeout=180)
            # Detectar tipo real por magic bytes / URL
            parsed_name = Path(urllib.parse.urlparse(file_url).path).name
            model_file: Path | None = None
            capped_count = 0
            if raw[:4] == b"glTF":
                model_file = dst_dir / f"{slug}.glb"
                model_file.write_bytes(raw)
                capped_count = _cap_glb_textures(model_file, 1024)
            elif raw[:2] == b"PK":
                with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                    zf.extractall(dst_dir)
                for img_f in dst_dir.rglob("*"):
                    if img_f.is_file() and img_f.suffix.lower() in (".jpg", ".jpeg", ".png"):
                        _cap_image_file(img_f, 1024)
                        capped_count += 1
                cands = sorted(p for p in dst_dir.rglob("*") if p.is_file() and p.suffix.lower() in (".glb", ".gltf", ".blend"))
                if cands:
                    model_file = cands[0]
            else:
                ext = ".blend" if (parsed_name.lower().endswith(".blend") or raw[:7] == b"BLENDER") else ".bin"
                model_file = dst_dir / f"{slug}{ext}"
                model_file.write_bytes(raw)

            if model_file is None:
                raise RuntimeError("No se encontró archivo .glb/.gltf/.blend tras descarga")
            sz_kb = model_file.stat().st_size // 1024
            print(f"[BK OK] {slug} -> {model_file.name} ({sz_kb} KB, type={ftype}, tex_capped={capped_count})")
            return {
                "id": slug,
                "name": name,
                "assetBaseId": asset_base_id,
                "fileType": ftype,
                "license": "BlenderKit Royalty-Free (is_free:true)",
                "source": f"https://www.blenderkit.com/get-blenderkit/{asset_base_id}/",
                "use": uso,
                "model_file": str(model_file.relative_to(PROJECT_ROOT)),
                "size_bytes": model_file.stat().st_size,
                "textures_capped_to_1k": capped_count,
            }
        except Exception as exc:
            last_err = exc
            print(f"[BK WARN] {slug} [{ftype}] falló: {exc}")
    raise RuntimeError(f"Fallaron todos los formatos para {slug}: {last_err}")


def download_blenderkit() -> list[dict[str, Any]]:
    MOD_ROOT.mkdir(parents=True, exist_ok=True)
    out: list[dict[str, Any]] = []
    for slug, primary_id, fallbacks, uso in BLENDERKIT_ASSETS:
        ok = False
        for bid in [primary_id] + fallbacks:
            try:
                out.append(_download_bk_single(slug, bid, uso))
                ok = True
                break
            except Exception as exc:
                print(f"[BK FALLBACK] {slug} ({bid}) -> {exc}")
        if not ok:
            raise RuntimeError(f"No se pudo descargar {slug}")
    return out


def main() -> None:
    acg = download_ambientcg()
    bk = download_blenderkit()
    manifest = {
        "mision": "INT_B",
        "reglas_resolucion": {
            "superficies_max_px": 2048,
            "props_max_px": 1024,
            "prohibido": ["4K", "8K", "EXR en props/superficies"],
        },
        "ambientcg_textures": acg,
        "blenderkit_models": bk,
        "local_reused_models": [
            "escenas/assets/models/m4_svbc/bk_cargo_container/bk_cargo_container.glb",
            "escenas/assets/models/m4_svbc/bk_forklift/bk_forklift.glb",
            "escenas/assets/models/m4_svbc/bk_eur_pallet/bk_eur_pallet.glb",
            "escenas/assets/models/m4_svbc/exterior_aircon_unit/exterior_aircon_unit_1k.gltf",
            "escenas/assets/models/m4_svbc/power_box_01/power_box_01_1k.gltf",
            "escenas/assets/models/m4_svbc/concrete_road_barrier/concrete_road_barrier_1k.gltf",
            "escenas/assets/models/m4_svbc/fire_hydrant/fire_hydrant_1k.gltf",
            "escenas/assets/models/fachada_360/ph_shrub_02",
            "escenas/assets/models/fachada_360/ph_grass_bermuda_01",
        ],
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[DL OK] Manifiesto guardado: {MANIFEST_PATH} | ACG={len(acg)} | BK={len(bk)}")


if __name__ == "__main__":
    main()
