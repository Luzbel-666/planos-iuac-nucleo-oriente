"""
scripts/modulos/m4_ecosistema_svbc/descargar_assets_reales_m4.py

Descarga y organiza (de forma reproducible, solo lectura sobre Drive y CC0
sin API key) los assets reales usados por la iteración de realismo del
Módulo M4 (`m4_iter_02`):

1. Biblioteca local del proyecto en Google Drive (`escenas/assets/models/fachada_360/`):
   - car_sedan.blend, car_suv.blend
   - ph_street_lamp_01, ph_fern_02, ph_calathea_orbifolia_01, ph_stone_01
2. Texturas PBR 2K (Poly Haven CC0 + ambientCG CC0) en
   `escenas/assets/textures/m4_svbc/pbr_2k/` (máx. 2048px, cero EXR/4K/8K).
3. Modelos 3D CC0 1K glTF (Poly Haven) en
   `escenas/assets/models/m4_svbc/<asset_id>/` (cero EXR/4K/8K).
4. Manifiesto `escenas/assets/models/m4_svbc/manifest_m4_assets.json`.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
FACHADA_MODELS_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "fachada_360"
M4_MODELS_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "m4_svbc"
M4_PBR_2K_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "m4_svbc" / "pbr_2k"
MANIFEST_PATH = M4_MODELS_DIR / "manifest_m4_assets.json"
M3_TMP_JSON = Path("/tmp/analisis_espacial_m3.json")

HEADERS = {"User-Agent": "PlanosIUAC-M4-Realism/1.0"}

DRIVE_FILES = {
    "car_sedan.blend": "1fg2B-I0Oqri1ze2tI-9bxXKHKBMcPgKg",
    "car_suv.blend": "1SUEWMWjop_OInxPwZUKmjqUB0LmqhS_f",
}
DRIVE_FOLDERS = {
    "ph_street_lamp_01": "1jHjI_FIo67upmSP3BGtT2NBRCSKPmX4d",
    "ph_fern_02": "1bNLjXqGzpDghheCdek9SxHuObY04gbXv",
    "ph_calathea_orbifolia_01": "1e0USFi5byYthPzl7RotqkU-PW2b5QWS-",
    "ph_stone_01": "1rpWxUmAJk8xpMk_6Q-VAgDjFBGkk38lq",
}
M3_DRIVE_JSON_ID = "1EDV7MV3T31pIwSMU1voMqfE9-f9NRSTC"

POLYHAVEN_TEXTURES_2K = [
    ("aerial_asphalt_01", "Asfalto aéreo con grietas reales (pistas)"),
    ("asphalt_pit_lane", "Asfalto oscuro de alto agarre (hombros/pistas)"),
    ("concrete_pavement", "Losas de concreto exterior reales (plataformas)"),
    ("coast_sand_rocks_02", "Suelo/arena costera caribeña (terreno/aduanaseniat)"),
]

AMBIENTCG_TEXTURES_2K = [
    ("Asphalt033", "Asfalto oscuro granular (pistas 15/33 y 02/20)"),
    ("Road013A", "Asfalto gris agrietado (calles de rodaje)"),
    ("Concrete044D", "Concreto desgastado macro (plataformas)"),
]

POLYHAVEN_MODELS_1K = [
    ("concrete_road_barrier", "Barrera New Jersey de concreto"),
    ("painted_wooden_bench", "Banca exterior lado tierra"),
    ("fire_hydrant", "Hidrante contra incendios exterior"),
    ("metal_trash_can", "Papelera metálica exterior"),
    ("exterior_aircon_unit", "Condensadora HVAC exterior"),
    ("power_box_01", "Gabinete eléctrico exterior"),
    ("shrub_03", "Arbusto 3D frondoso"),
    ("grass_medium_01", "Mata de grama 3D"),
]

BLENDERKIT_AVIATION_MODELS = [
    ("bk_cessna_172", "bf57181d-36c4-4da6-bad4-50384eff0f25", "Cessna 172 Skyhawk (aviación general SVBC)"),
    ("bk_exec_jet", "11541973-143e-48b6-9d3a-d7e6d10d98ba", "Jet ejecutivo ligero (hangares SVBC)"),
    ("bk_forklift", "e130bcae-b9cd-43d5-a1ba-46a1654a7749", "Montacargas de carga aérea (ISCAR/Amerijet)"),
    ("bk_cargo_container", "efed37cf-9153-4db6-9598-25207fe9a287", "Contenedor de carga aérea/marítima"),
    ("bk_eur_pallet", "751202c6-5da7-4085-9da0-0550cce6dc9c", "Pallet EUR de carga aérea"),
    ("bk_traffic_cone", "98c5d3fc-2f2e-4f46-9eb2-1abe161462dd", "Cono de seguridad aeronáutica"),
    ("bk_toolbox", "ae3bad25-8841-4644-9333-3097b4aefb19", "Caja de herramientas de taller/hangar"),
]


def _get_json(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_url(url: str, dest: Path) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 0:
        return dest.stat().st_size
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as resp, dest.open("wb") as fh:
        shutil.copyfileobj(resp, fh)
    return dest.stat().st_size


def _gdrive_ls(folder_id: str) -> list[dict[str, Any]]:
    raw = subprocess.check_output(
        ["gdrive", "readonly", "ls", folder_id, "--max", "100", "--json"],
        text=True,
    )
    data = json.loads(raw) if raw.strip() else []
    return data.get("files", data) if isinstance(data, dict) else data


def _gdrive_download_file(file_id: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 0:
        print(f"  [CACHE] {dest.relative_to(PROJECT_ROOT)} ({dest.stat().st_size} B)")
        return
    subprocess.check_call(["gdrive", "readonly", "download", file_id, "-o", str(dest)])
    print(f"  [DRIVE] {dest.relative_to(PROJECT_ROOT)} ({dest.stat().st_size} B)")


def _gdrive_download_folder(folder_id: str, dest_dir: Path) -> list[str]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    collected: list[str] = []
    for item in _gdrive_ls(folder_id):
        name = item["name"]
        mime = item.get("mimeType", "")
        if mime == "application/vnd.google-apps.folder":
            collected.extend(_gdrive_download_folder(item["id"], dest_dir / name))
        else:
            low = name.lower()
            if low.endswith((".exr", ".hdr")):
                print(f"  [SKIP EXR/HDR] {name}")
                continue
            target = dest_dir / name
            _gdrive_download_file(item["id"], target)
            collected.append(str(target.relative_to(PROJECT_ROOT)))
    return collected


def download_drive_library() -> list[dict[str, Any]]:
    print("\n=== 1. Biblioteca local del proyecto en Google Drive ===")
    entries: list[dict[str, Any]] = []
    FACHADA_MODELS_DIR.mkdir(parents=True, exist_ok=True)

    for fname, fid in DRIVE_FILES.items():
        dest = FACHADA_MODELS_DIR / fname
        _gdrive_download_file(fid, dest)
        entries.append(
            {
                "id": fname.removesuffix(".blend"),
                "source": "Google Drive (Planos IUAC/escenas/assets/models/fachada_360)",
                "license": "Proyecto / CC0",
                "type": "model_blend",
                "files": [str(dest.relative_to(PROJECT_ROOT))],
            }
        )

    for folder_name, fid in DRIVE_FOLDERS.items():
        files = _gdrive_download_folder(fid, FACHADA_MODELS_DIR / folder_name)
        entries.append(
            {
                "id": folder_name,
                "source": "Google Drive (Planos IUAC/escenas/assets/models/fachada_360)",
                "license": "Proyecto / Poly Haven CC0",
                "type": "model_folder",
                "files": files,
            }
        )

    if not M3_TMP_JSON.is_file() or M3_TMP_JSON.stat().st_size == 0:
        subprocess.check_call(["gdrive", "readonly", "download", M3_DRIVE_JSON_ID, "-o", str(M3_TMP_JSON)])
        print(f"  [DRIVE] {M3_TMP_JSON} ({M3_TMP_JSON.stat().st_size} B)")
    else:
        print(f"  [CACHE] {M3_TMP_JSON} ({M3_TMP_JSON.stat().st_size} B)")

    return entries


def download_polyhaven_textures_2k() -> list[dict[str, Any]]:
    print("\n=== 2. Poly Haven CC0 — Texturas PBR 2K JPG ===")
    entries: list[dict[str, Any]] = []
    for aid, desc in POLYHAVEN_TEXTURES_2K:
        data = _get_json(f"https://api.polyhaven.com/files/{aid}")
        out_dir = M4_PBR_2K_DIR / aid
        saved: list[str] = []
        for ch, suffix in (("Diffuse", "diff"), ("Rough", "rough"), ("nor_gl", "nor_gl"), ("AO", "ao")):
            node = data.get(ch, {}).get("2k", {})
            if "jpg" not in node:
                continue
            url = node["jpg"]["url"]
            dest = out_dir / f"{aid}_{suffix}_2k.jpg"
            sz = _download_url(url, dest)
            saved.append(str(dest.relative_to(PROJECT_ROOT)))
            print(f"  [PH 2K] {dest.name} ({sz // 1024} KB)")
        entries.append(
            {
                "id": aid,
                "source": f"Poly Haven API (https://polyhaven.com/a/{aid})",
                "license": "CC0",
                "type": "texture_pbr_2k",
                "resolution": "2048px JPG",
                "description": desc,
                "files": saved,
            }
        )
    return entries


def download_ambientcg_textures_2k() -> list[dict[str, Any]]:
    print("\n=== 3. ambientCG CC0 — Texturas PBR 2K-JPG ===")
    entries: list[dict[str, Any]] = []
    for aid, desc in AMBIENTCG_TEXTURES_2K:
        meta = _get_json(f"https://ambientcg.com/api/v2/full_json?id={aid}&include=downloadData")
        assets = meta.get("foundAssets", [])
        if not assets:
            raise RuntimeError(f"ambientCG asset no encontrado: {aid}")
        dls = (
            assets[0]
            .get("downloadFolders", {})
            .get("default", {})
            .get("downloadFiletypeCategories", {})
            .get("zip", {})
            .get("downloads", [])
        )
        z2k = next((d for d in dls if d.get("attribute") == "2K-JPG"), None)
        if z2k is None:
            raise RuntimeError(f"ambientCG 2K-JPG no disponible para {aid}")
        out_dir = M4_PBR_2K_DIR / aid
        out_dir.mkdir(parents=True, exist_ok=True)
        existing = sorted(out_dir.glob(f"{aid}_2K-JPG_*.jpg"))
        if not existing:
            zip_tmp = Path(f"/tmp/{aid}_2K-JPG.zip")
            sz = _download_url(z2k["downloadLink"], zip_tmp)
            print(f"  [ACG ZIP] {zip_tmp.name} ({sz // 1024} KB)")
            keep_suffixes = ("_color.jpg", "_roughness.jpg", "_normalgl.jpg", "_ambientocclusion.jpg")
            with zipfile.ZipFile(zip_tmp, "r") as zf:
                for member in zf.namelist():
                    low = member.lower()
                    if any(low.endswith(s) for s in keep_suffixes):
                        target = out_dir / Path(member).name
                        with zf.open(member) as src, target.open("wb") as dst:
                            shutil.copyfileobj(src, dst)
                        print(f"    -> extracted {target.name} ({target.stat().st_size // 1024} KB)")
            zip_tmp.unlink(missing_ok=True)
            existing = sorted(out_dir.glob(f"{aid}_2K-JPG_*.jpg"))
        else:
            print(f"  [CACHE] {aid} ({len(existing)} jpg)")
        entries.append(
            {
                "id": aid,
                "source": f"ambientCG API (https://ambientcg.com/view?id={aid})",
                "license": "CC0",
                "type": "texture_pbr_2k",
                "resolution": "2048px JPG",
                "description": desc,
                "files": [str(p.relative_to(PROJECT_ROOT)) for p in existing],
            }
        )
    return entries


def download_polyhaven_models_1k() -> list[dict[str, Any]]:
    print("\n=== 4. Poly Haven CC0 — Modelos 3D 1K glTF ===")
    entries: list[dict[str, Any]] = []
    for aid, desc in POLYHAVEN_MODELS_1K:
        data = _get_json(f"https://api.polyhaven.com/files/{aid}")
        g1k = data.get("gltf", {}).get("1k", {}).get("gltf", {})
        if not g1k:
            raise RuntimeError(f"Poly Haven gltf 1k no disponible para {aid}")
        out_dir = M4_MODELS_DIR / aid
        out_dir.mkdir(parents=True, exist_ok=True)
        saved: list[str] = []

        main_url = g1k["url"]
        main_dest = out_dir / Path(main_url).name
        sz = _download_url(main_url, main_dest)
        saved.append(str(main_dest.relative_to(PROJECT_ROOT)))
        for rel, info in g1k.get("include", {}).items():
            low = rel.lower()
            if low.endswith((".exr", ".hdr")):
                continue
            inc_dest = out_dir / rel
            _download_url(info["url"], inc_dest)
            saved.append(str(inc_dest.relative_to(PROJECT_ROOT)))
        print(f"  [PH MODEL 1K] {aid} -> {len(saved)} files (main {sz // 1024} KB)")
        entries.append(
            {
                "id": aid,
                "source": f"Poly Haven API (https://polyhaven.com/a/{aid})",
                "license": "CC0",
                "type": "model_gltf_1k",
                "resolution": "1024px JPG/glTF",
                "description": desc,
                "files": saved,
            }
        )
    return entries


def _convert_glb_webp_to_png(glb_path: Path, max_dim: int = 1024) -> int:
    """Convierte imágenes WebP incrustadas en un GLB a PNG (Blender 3.6.23 no soporta EXT_texture_webp)."""
    import struct
    from io import BytesIO
    from PIL import Image

    data = glb_path.read_bytes()
    magic, version, _ = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67 or version != 2:
        return 0
    j_len, j_type = struct.unpack_from("<II", data, 12)
    if j_type != 0x4E4F534A:
        return 0
    doc = json.loads(data[20 : 20 + j_len].decode("utf-8"))
    b_hdr = 20 + j_len
    b_len, b_type = struct.unpack_from("<II", data, b_hdr)
    if b_type != 0x004E4942:
        return 0
    bin_data = bytearray(data[b_hdr + 8 : b_hdr + 8 + b_len])
    used = doc.get("extensionsUsed", [])
    req = doc.get("extensionsRequired", [])
    has_webp = (
        ("EXT_texture_webp" in used)
        or ("EXT_texture_webp" in req)
        or any(im.get("mimeType") == "image/webp" for im in doc.get("images", []))
    )
    if not has_webp:
        return 0
    bvs = doc.get("bufferViews", [])
    converted = 0
    for im in doc.get("images", []):
        if im.get("mimeType") != "image/webp":
            continue
        bv_idx = im.get("bufferView")
        if bv_idx is None:
            continue
        bv = bvs[bv_idx]
        off = bv.get("byteOffset", 0)
        ln = bv["byteLength"]
        pil = Image.open(BytesIO(bytes(bin_data[off : off + ln])))
        if max(pil.size) > max_dim:
            pil.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        if pil.mode not in ("RGB", "RGBA", "L", "LA"):
            pil = pil.convert("RGBA" if "A" in pil.getbands() else "RGB")
        buf = BytesIO()
        pil.save(buf, format="PNG", optimize=True)
        new_bytes = buf.getvalue()
        while len(bin_data) % 4 != 0:
            bin_data.append(0)
        new_off = len(bin_data)
        bin_data.extend(new_bytes)
        bv["byteOffset"] = new_off
        bv["byteLength"] = len(new_bytes)
        im["mimeType"] = "image/png"
        if "name" in im and im["name"].lower().endswith(".webp"):
            im["name"] = im["name"][:-5] + ".png"
        converted += 1
    for tex in doc.get("textures", []):
        exts = tex.get("extensions")
        if exts and "EXT_texture_webp" in exts:
            src = exts["EXT_texture_webp"].get("source")
            if src is not None:
                tex["source"] = src
            del exts["EXT_texture_webp"]
            if not exts:
                del tex["extensions"]
    for key in ("extensionsUsed", "extensionsRequired"):
        if key in doc:
            doc[key] = [e for e in doc[key] if e != "EXT_texture_webp"]
            if not doc[key]:
                del doc[key]
    while len(bin_data) % 4 != 0:
        bin_data.append(0)
    if doc.get("buffers"):
        doc["buffers"][0]["byteLength"] = len(bin_data)
    j_bytes = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    while len(j_bytes) % 4 != 0:
        j_bytes += b" "
    total_len = 12 + 8 + len(j_bytes) + 8 + len(bin_data)
    out = bytearray()
    out.extend(struct.pack("<III", 0x46546C67, 2, total_len))
    out.extend(struct.pack("<II", len(j_bytes), 0x4E4F534A))
    out.extend(j_bytes)
    out.extend(struct.pack("<II", len(bin_data), 0x004E4942))
    out.extend(bin_data)
    glb_path.write_bytes(out)
    return converted


def download_blenderkit_aviation_models() -> list[dict[str, Any]]:
    print("\n=== 5. BlenderKit Free — Aeronaves y GSE 1K (glTF prioritario) ===")
    entries: list[dict[str, Any]] = []
    for slug, asset_base_id, desc in BLENDERKIT_AVIATION_MODELS:
        out_dir = M4_MODELS_DIR / slug
        out_dir.mkdir(parents=True, exist_ok=True)
        existing = sorted(
            p for p in out_dir.iterdir()
            if p.is_file() and p.suffix.lower() in (".glb", ".gltf", ".blend") and p.stat().st_size > 1000
        )
        if existing:
            if existing[0].suffix.lower() == ".glb":
                conv = _convert_glb_webp_to_png(existing[0], max_dim=1024)
                if conv:
                    print(f"  [WEBP->PNG] {slug}: {conv} texturas convertidas")
            rel_files = [str(p.relative_to(PROJECT_ROOT)) for p in existing]
            print(f"  [CACHE] {slug} -> {rel_files[0]} ({existing[0].stat().st_size // 1024} KB)")
            entries.append(
                {
                    "id": slug,
                    "asset_base_id": asset_base_id,
                    "source": f"BlenderKit API (is_free=true, asset_base_id={asset_base_id})",
                    "license": "BlenderKit Royalty-Free / CC0",
                    "type": "model_blenderkit_free",
                    "description": desc,
                    "files": rel_files,
                }
            )
            continue

        meta = _get_json(f"https://www.blenderkit.com/api/v1/search/?query=asset_base_id:{asset_base_id}")
        results = meta.get("results", [])
        if not results:
            raise RuntimeError(f"BlenderKit asset no encontrado: {slug} ({asset_base_id})")
        item = results[0]
        if not item.get("isFree"):
            raise RuntimeError(f"BlenderKit asset no es gratuito: {slug}")
        files = item.get("files", [])
        by_type = {f.get("fileType"): f for f in files if f.get("downloadUrl")}
        # Prioridad: gltf (universal en Blender 3.6.23), luego resolution_1K, luego blend
        chosen_type = None
        for cand in ("gltf", "resolution_1K", "blend"):
            if cand in by_type:
                chosen_type = cand
                break
        if chosen_type is None:
            raise RuntimeError(f"Sin formato descargable para {slug}: {list(by_type.keys())}")

        dl_meta_url = by_type[chosen_type]["downloadUrl"]
        sep = "&" if "?" in dl_meta_url else "?"
        resolved = _get_json(f"{dl_meta_url}{sep}scene_uuid={uuid.uuid4()}")
        file_url = resolved.get("filePath")
        if not file_url:
            raise RuntimeError(f"BlenderKit no devolvió filePath para {slug} ({chosen_type})")

        raw_name = Path(file_url.split("?")[0]).name
        ext = Path(raw_name).suffix.lower() or (".glb" if chosen_type == "gltf" else ".blend")
        dest = out_dir / f"{slug}{ext}"
        sz = _download_url(file_url, dest)
        print(f"  [BK FREE] {slug} ({chosen_type}) -> {dest.name} ({sz // 1024} KB)")

        saved = [str(dest.relative_to(PROJECT_ROOT))]
        # Si fue .zip (algunos gltf vienen empaquetados), extraer
        if ext == ".zip":
            with zipfile.ZipFile(dest, "r") as zf:
                zf.extractall(out_dir)
                saved = [str((out_dir / m).relative_to(PROJECT_ROOT)) for m in zf.namelist() if not m.endswith("/")]
            dest.unlink(missing_ok=True)
            print(f"    -> extraído zip ({len(saved)} archivos)")
        elif ext == ".glb":
            conv = _convert_glb_webp_to_png(dest, max_dim=1024)
            if conv:
                print(f"    -> convertidas {conv} texturas WebP->PNG ({dest.stat().st_size // 1024} KB)")

        entries.append(
            {
                "id": slug,
                "asset_base_id": asset_base_id,
                "source": f"BlenderKit API (is_free=true, asset_base_id={asset_base_id})",
                "license": "BlenderKit Royalty-Free / CC0",
                "type": f"model_blenderkit_{chosen_type}",
                "description": desc,
                "files": saved,
            }
        )
    return entries


def main() -> None:
    M4_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    M4_PBR_2K_DIR.mkdir(parents=True, exist_ok=True)

    manifest = {
        "modulo": "M4",
        "iteracion": "m4_iter_07",
        "reglas_resolucion": {
            "superficies_protagonistas_max": "2048px (2K JPG)",
            "props_y_vegetacion_max": "1024px (1K JPG)",
            "prohibido": ["4K", "8K", "EXR en props/superficies"],
        },
        "drive_library": download_drive_library(),
        "polyhaven_textures_2k": download_polyhaven_textures_2k(),
        "ambientcg_textures_2k": download_ambientcg_textures_2k(),
        "polyhaven_models_1k": download_polyhaven_models_1k(),
        "blenderkit_aviation_models": download_blenderkit_aviation_models(),
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\n[OK] Manifiesto guardado en: {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
