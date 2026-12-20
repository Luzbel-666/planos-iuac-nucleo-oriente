"""
scripts/modulos/m3_macro_zona_deportiva/descargar_assets_m3.py

Descargador idempotente de assets CC0 de Poly Haven exclusivos para el Módulo M3,
optimizado para Google Colab T4 (12.7 GB RAM):
  - Texturas secundarias/contexto 1K (sin AO): `dry_ground_01`, `aerial_grass_rock`,
    `painted_plaster_wall`, `corrugated_iron` en `textures/m3_macro_deportiva/`.
  - Letreros comerciales locales (512x128 PNG RGB) en `textures/m3_macro_deportiva/`.
  - Modelos 3D GLTF 1K en `models/m3_macro_deportiva/`:
      * `street_lamp_01` conservado en 1K (1024px)
      * 3 props pequeños repetidos (`modular_street_seating`, `metal_trash_can`,
        `grass_bermuda_01`) redimensionados a 512px JPG.

No duplica ni modifica `pbr_fachada/` ni `models/fachada_360/`.
"""
from __future__ import annotations

import json
import struct
import sys
import urllib.request
import uuid
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parents[3]
TEX_M3_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "m3_macro_deportiva"
MOD_M3_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "m3_macro_deportiva"

HEADERS = {"User-Agent": "IUAC-M3-AssetDownloader/1.2 (CC0 PolyHaven)"}

TEXTURES_2K: tuple[str, ...] = ()
TEXTURES_1K: tuple[str, ...] = (
    "dry_ground_01",
    "aerial_grass_rock",
    "painted_plaster_wall",
    "corrugated_iron",
)
TEX_MAP_KEYS: tuple[str, ...] = ("Diffuse", "Rough", "nor_gl")

MODELS_1K_GLTF: tuple[str, ...] = (
    "street_lamp_01",
    "modular_street_seating",
    "metal_trash_can",
    "grass_bermuda_01",
)

SMALL_PROP_SLUGS: tuple[str, ...] = (
    "modular_street_seating",
    "metal_trash_can",
    "grass_bermuda_01",
)
SMALL_PROP_MAX_PX = 512

BK_CAR_ASSET_BASE_ID = "45426156-d211-45e0-9dd9-4f92a2ca2f2c"
BK_CAR_MAX_PX = 512
BK_CAR_DEST = MOD_M3_DIR / "car_coupe_2015" / "car_coupe_2015.glb"
BK_HEADERS = {"User-Agent": "Mozilla/5.0 (IUAC-M3-AssetDownloader/1.1)"}


def _fetch_json(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_file(url: str, dest: Path, expected_size: int = 0) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 0:
        if expected_size <= 0 or dest.stat().st_size == expected_size:
            return dest.stat().st_size
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    if not data:
        raise RuntimeError(f"Descarga vacía desde {url}")
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return len(data)


def _download_texture_res(slug: str, res_label: str) -> list[Path]:
    meta = _fetch_json(f"https://api.polyhaven.com/files/{slug}")
    out_dir = TEX_M3_DIR / slug
    saved: list[Path] = []
    for key in TEX_MAP_KEYS:
        slot = meta.get(key, {}).get(res_label, {})
        info = slot.get("jpg") or slot.get("png")
        if not info or "url" not in info:
            raise RuntimeError(f"Falta mapa {res_label.upper()} '{key}' en textura Poly Haven '{slug}'")
        url = str(info["url"])
        fname = Path(url.split("?", 1)[0]).name
        dest = out_dir / fname
        sz = _download_file(url, dest, expected_size=int(info.get("size", 0)))
        print(f"  [TEX {res_label.upper()}] {slug}/{fname} ({sz / 1024:.1f} KB)")
        saved.append(dest)
    return saved


def download_texture_2k(slug: str) -> list[Path]:
    return _download_texture_res(slug, "2k")


def download_texture_1k(slug: str) -> list[Path]:
    if slug == "dry_ground_01":
        dg_dir = TEX_M3_DIR / slug
        if dg_dir.is_dir():
            for old_2k in sorted(dg_dir.glob("*_2k.jpg")):
                old_2k.unlink()
                print(f"  [CLEAN] Eliminado 2K previo: {slug}/{old_2k.name}")
    return _download_texture_res(slug, "1k")


def download_model_1k_gltf(slug: str, preserve_existing_tex: bool = False) -> list[Path]:
    meta = _fetch_json(f"https://api.polyhaven.com/files/{slug}")
    entry = meta.get("gltf", {}).get("1k", {}).get("gltf")
    if not entry or "url" not in entry:
        raise RuntimeError(f"Falta formato GLTF 1K en modelo Poly Haven '{slug}'")
    out_dir = MOD_M3_DIR / slug
    saved: list[Path] = []

    main_url = str(entry["url"])
    main_name = Path(main_url.split("?", 1)[0]).name
    main_dest = out_dir / main_name
    sz = _download_file(main_url, main_dest, expected_size=int(entry.get("size", 0)))
    print(f"  [GLTF 1K] {slug}/{main_name} ({sz / 1024:.1f} KB)")
    saved.append(main_dest)

    for rel_path, inc_info in sorted(entry.get("include", {}).items()):
        dest = out_dir / rel_path
        if preserve_existing_tex and dest.suffix.lower() in (".jpg", ".jpeg", ".png") and dest.is_file() and dest.stat().st_size > 0:
            saved.append(dest)
            continue
        inc_url = str(inc_info["url"])
        isz = _download_file(inc_url, dest, expected_size=int(inc_info.get("size", 0)))
        print(f"  [GLTF 1K] {slug}/{rel_path} ({isz / 1024:.1f} KB)")
        saved.append(dest)
    return saved


def _resize_small_prop_textures(slugs: tuple[str, ...] = SMALL_PROP_SLUGS, max_px: int = SMALL_PROP_MAX_PX) -> int:
    """Redimensiona de forma idempotente JPG/PNG de props pequeños repetidos a `max_px` (512px)."""
    resized = 0
    for slug in slugs:
        tex_dir = MOD_M3_DIR / slug / "textures"
        if not tex_dir.is_dir():
            continue
        for p in sorted(list(tex_dir.glob("*.jpg")) + list(tex_dir.glob("*.png"))):
            with Image.open(p) as im:
                w, h = im.size
                if max(w, h) <= max_px:
                    continue
                scale = float(max_px) / float(max(w, h))
                nw = max(64, int(round(w * scale)))
                nh = max(64, int(round(h * scale)))
                is_png = p.suffix.lower() == ".png"
                has_alpha = im.mode in ("RGBA", "LA", "PA") or ("transparency" in im.info)
                if is_png and has_alpha:
                    im_src = im.convert("RGBA")
                elif im.mode not in ("RGB", "L"):
                    im_src = im.convert("RGB")
                else:
                    im_src = im.copy()
                im_r = im_src.resize((nw, nh), Image.Resampling.LANCZOS)
            tmp = p.with_suffix(p.suffix + ".tmp")
            if p.suffix.lower() == ".png":
                im_r.save(tmp, format="PNG", optimize=True)
            else:
                im_r.save(tmp, format="JPEG", quality=88, optimize=True)
            tmp.replace(p)
            print(f"  [RESIZE] {slug}/textures/{p.name}: {w}x{h} -> {nw}x{nh} ({p.stat().st_size / 1024:.1f} KB)")
            resized += 1
    return resized


def _audit_resolution_caps() -> float:
    """Verifica topes de resolución y devuelve el total de MB raw RGBA8 excluyendo ortofoto."""
    total_raw_mb = 0.0
    for slug in TEXTURES_2K:
        for p in sorted(list((TEX_M3_DIR / slug).glob("*.jpg")) + list((TEX_M3_DIR / slug).glob("*.png"))):
            with Image.open(p) as im:
                w, h = im.size
            if max(w, h) > 2048:
                raise RuntimeError(f"Tope 2K excedido en {p}: {w}x{h}")
            total_raw_mb += (w * h * 4) / (1024 * 1024)
    for slug in TEXTURES_1K:
        for p in sorted(list((TEX_M3_DIR / slug).glob("*.jpg")) + list((TEX_M3_DIR / slug).glob("*.png"))):
            with Image.open(p) as im:
                w, h = im.size
            if max(w, h) > 1024:
                raise RuntimeError(f"Tope 1K excedido en {p}: {w}x{h}")
            total_raw_mb += (w * h * 4) / (1024 * 1024)
    for slug in MODELS_1K_GLTF:
        cap = SMALL_PROP_MAX_PX if slug in SMALL_PROP_SLUGS else 1024
        for p in sorted(list((MOD_M3_DIR / slug / "textures").glob("*.jpg")) + list((MOD_M3_DIR / slug / "textures").glob("*.png"))):
            with Image.open(p) as im:
                w, h = im.size
            if max(w, h) > cap:
                raise RuntimeError(f"Tope {cap}px excedido en {p}: {w}x{h}")
            total_raw_mb += (w * h * 4) / (1024 * 1024)
    return total_raw_mb


def _convert_glb_webp_and_resize(raw_glb: bytes, max_px: int = BK_CAR_MAX_PX) -> bytes:
    """Convierte imágenes WebP/grandes incrustadas en un GLB v2 a PNG/JPEG <= max_px (compatible Blender 3.6)."""
    if len(raw_glb) < 20:
        raise RuntimeError("GLB inválido o truncado.")
    magic, _ver, _length = struct.unpack_from("<III", raw_glb, 0)
    if magic != 0x46546C67:
        raise RuntimeError("Archivo no es GLB v2 válido.")
    jlen, jtype = struct.unpack_from("<II", raw_glb, 12)
    if jtype != 0x4E4F534A:
        raise RuntimeError("Chunk JSON GLB inesperado.")
    gltf = json.loads(raw_glb[20 : 20 + jlen].decode("utf-8"))
    bin_header_off = 20 + jlen
    blen, btype = struct.unpack_from("<II", raw_glb, bin_header_off)
    if btype != 0x004E4942:
        raise RuntimeError("Chunk BIN GLB inesperado.")
    bin_buf = bytearray(raw_glb[bin_header_off + 8 : bin_header_off + 8 + blen])

    bvs = gltf.get("bufferViews", [])
    for img in gltf.get("images", []):
        bv_idx = img.get("bufferView")
        if bv_idx is None:
            continue
        bv = bvs[bv_idx]
        off = int(bv.get("byteOffset", 0))
        ln = int(bv["byteLength"])
        raw_img = bytes(bin_buf[off : off + ln])
        with Image.open(BytesIO(raw_img)) as im:
            has_alpha = im.mode in ("RGBA", "LA", "PA") or ("transparency" in im.info)
            w, h = im.size
            work = im.convert("RGBA" if has_alpha else "RGB")
            if max(w, h) > max_px:
                sc = float(max_px) / float(max(w, h))
                nw = max(32, int(round(w * sc)))
                nh = max(32, int(round(h * sc)))
                work = work.resize((nw, nh), Image.Resampling.LANCZOS)
        out_io = BytesIO()
        if has_alpha:
            work.save(out_io, format="PNG", optimize=True)
            img["mimeType"] = "image/png"
        else:
            work.save(out_io, format="JPEG", quality=88, optimize=True)
            img["mimeType"] = "image/jpeg"
        enc = out_io.getvalue()
        while len(bin_buf) % 4 != 0:
            bin_buf.append(0)
        new_off = len(bin_buf)
        bin_buf.extend(enc)
        bv["byteOffset"] = new_off
        bv["byteLength"] = len(enc)
        img.pop("uri", None)

    for tex in gltf.get("textures", []):
        ext = tex.get("extensions", {})
        if "EXT_texture_webp" in ext:
            src_idx = ext["EXT_texture_webp"].get("source")
            if src_idx is not None:
                tex["source"] = src_idx
            ext.pop("EXT_texture_webp", None)
            if not ext:
                tex.pop("extensions", None)

    for key_ext in ("extensionsUsed", "extensionsRequired"):
        if key_ext in gltf:
            gltf[key_ext] = [e for e in gltf[key_ext] if e != "EXT_texture_webp"]
            if not gltf[key_ext]:
                gltf.pop(key_ext, None)

    while len(bin_buf) % 4 != 0:
        bin_buf.append(0)
    if gltf.get("buffers"):
        gltf["buffers"][0]["byteLength"] = len(bin_buf)

    new_json = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(new_json) % 4 != 0:
        new_json += b" "

    total = 12 + 8 + len(new_json) + 8 + len(bin_buf)
    out = bytearray()
    out.extend(struct.pack("<III", 0x46546C67, 2, total))
    out.extend(struct.pack("<II", len(new_json), 0x4E4F534A))
    out.extend(new_json)
    out.extend(struct.pack("<II", len(bin_buf), 0x004E4942))
    out.extend(bin_buf)
    return bytes(out)


def download_bk_car_glb(dest: Path = BK_CAR_DEST) -> Path:
    """Descarga y convierte de forma idempotente `Ford Mustang Car 2015` (BlenderKit gratuito) a GLB <= 512px."""
    if dest.is_file() and dest.stat().st_size > 1024:
        raw_existing = dest.read_bytes()
        if b"EXT_texture_webp" not in raw_existing and b"image/webp" not in raw_existing:
            print(f"  [GLB BK] {dest.name} ya existe limpio ({len(raw_existing) / 1024:.1f} KB)")
            return dest

    search_url = f"https://www.blenderkit.com/api/v1/search/?query=asset_base_id:{BK_CAR_ASSET_BASE_ID}&dict_parameters=1"
    req = urllib.request.Request(search_url, headers=BK_HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    results = data.get("results", [])
    if not results:
        raise RuntimeError(f"BlenderKit no devolvió resultados para {BK_CAR_ASSET_BASE_ID}")
    by_type = {f.get("fileType"): f for f in results[0].get("files", []) if f.get("downloadUrl")}
    entry = by_type.get("gltf")
    if not entry:
        raise RuntimeError("Falta archivo GLTF en el vehículo gratuito de BlenderKit.")

    dl_url = f"{entry['downloadUrl']}?scene_uuid={uuid.uuid4()}"
    with urllib.request.urlopen(urllib.request.Request(dl_url, headers=BK_HEADERS), timeout=20) as resp:
        dl_meta = json.loads(resp.read().decode("utf-8"))
    file_path = dl_meta.get("filePath")
    if not file_path:
        raise RuntimeError("BlenderKit no devolvió filePath para descarga GLTF.")

    with urllib.request.urlopen(urllib.request.Request(file_path, headers=BK_HEADERS), timeout=60) as resp:
        raw_glb = resp.read()
    clean_glb = _convert_glb_webp_and_resize(raw_glb, max_px=BK_CAR_MAX_PX)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".glb.tmp")
    tmp.write_bytes(clean_glb)
    tmp.replace(dest)
    print(f"  [GLB BK] {dest.parent.name}/{dest.name}: {len(raw_glb) / 1024:.1f} KB -> {len(clean_glb) / 1024:.1f} KB (<= {BK_CAR_MAX_PX}px sin WebP)")
    return dest


SIGNBOARD_SPECS: tuple[dict[str, Any], ...] = (
    {
        "filename": "sign_erca.png",
        "bg": (15, 107, 102),
        "border": (255, 255, 255),
        "top_band": None,
        "bot_band": None,
        "title": "ERCA RENTA CAR",
        "subtitle": "ALQUILER DE VEHÍCULOS",
        "title_color": (255, 255, 255),
        "sub_color": (212, 245, 242),
    },
    {
        "filename": "sign_rutaca.png",
        "bg": (29, 32, 36),
        "border": (242, 183, 5),
        "top_band": (242, 183, 5),
        "bot_band": (242, 183, 5),
        "title": "RUTACA AIRLINES",
        "subtitle": "OFICINA COMERCIAL · SVBC",
        "title_color": (255, 255, 255),
        "sub_color": (242, 183, 5),
    },
    {
        "filename": "sign_aeroplano.png",
        "bg": (243, 231, 204),
        "border": (74, 46, 27),
        "top_band": (74, 46, 27),
        "bot_band": None,
        "title": "AEROPLANO CAFÉ",
        "subtitle": "CAFETERÍA & ALIMENTOS",
        "title_color": (74, 46, 27),
        "sub_color": (122, 82, 48),
    },
    {
        "filename": "sign_hinoriente.png",
        "bg": (30, 33, 37),
        "border": (234, 179, 8),
        "top_band": (234, 179, 8),
        "bot_band": (234, 179, 8),
        "title": "HINORIENTE, C.A.",
        "subtitle": "OFICINA CORPORATIVA",
        "title_color": (255, 255, 255),
        "sub_color": (234, 179, 8),
    },
    {
        "filename": "sign_servicios.png",
        "bg": (18, 43, 74),
        "border": (220, 232, 248),
        "top_band": (42, 108, 176),
        "bot_band": None,
        "title": "SERVICIOS AEROPORTUARIOS",
        "subtitle": "ATENCIÓN & OPERACIONES",
        "title_color": (255, 255, 255),
        "sub_color": (195, 220, 245),
    },
    {
        "filename": "sign_foodkart.png",
        "bg": (42, 34, 30),
        "border": (235, 165, 52),
        "top_band": None,
        "bot_band": (235, 165, 52),
        "title": "FOOD KART BARCELONA",
        "subtitle": "PLAZA DE CONTENEDORES",
        "title_color": (255, 255, 255),
        "sub_color": (245, 204, 128),
    },
)


def _load_ttf(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ) if bold else (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    )
    for fp in candidates:
        if Path(fp).is_file():
            return ImageFont.truetype(fp, size=size)
    return ImageFont.load_default()


def generate_m3_signboard_textures(out_dir: Path = TEX_M3_DIR) -> list[Path]:
    """Genera 6 letreros RGB 512x128 PNG legibles para la galería comercial y Food Kart."""
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    w, h = 512, 128
    for spec in SIGNBOARD_SPECS:
        im = Image.new("RGB", (w, h), spec["bg"])
        draw = ImageDraw.Draw(im)
        if spec["top_band"] is not None:
            draw.rectangle([0, 0, w, 10], fill=spec["top_band"])
        if spec["bot_band"] is not None:
            draw.rectangle([0, h - 10, w, h], fill=spec["bot_band"])
        draw.rectangle([8, 12, w - 9, h - 13], outline=spec["border"], width=2)

        title = spec["title"]
        sub = spec["subtitle"]
        # Ajustar tamaño para evitar desbordes
        f_size = 38
        while f_size >= 22:
            f_title = _load_ttf(f_size, bold=True)
            tb = draw.textbbox((0, 0), title, font=f_title)
            if (tb[2] - tb[0]) <= w - 40:
                break
            f_size -= 2
        f_sub = _load_ttf(17, bold=False)

        tb = draw.textbbox((0, 0), title, font=f_title)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        sb = draw.textbbox((0, 0), sub, font=f_sub)
        sw, sh = sb[2] - sb[0], sb[3] - sb[1]

        draw.text(((w - tw) / 2, 30 - tb[1] / 2 + 8), title, font=f_title, fill=spec["title_color"])
        draw.text(((w - sw) / 2, 82), sub, font=f_sub, fill=spec["sub_color"])

        dest = out_dir / spec["filename"]
        tmp = dest.with_suffix(".png.tmp")
        im.save(tmp, format="PNG", optimize=True)
        tmp.replace(dest)
        print(f"  [SIGN] {dest.name} ({dest.stat().st_size / 1024:.1f} KB)")
        saved.append(dest)
    return saved


def main() -> int:
    all_files: list[Path] = []
    if TEXTURES_2K:
        print(f"[M3 Assets] Descargando texturas protagonistas 2K -> {TEX_M3_DIR}")
        for slug in TEXTURES_2K:
            all_files.extend(download_texture_2k(slug))

    print(f"[M3 Assets] Descargando texturas secundarias 1K -> {TEX_M3_DIR}")
    for slug in TEXTURES_1K:
        all_files.extend(download_texture_1k(slug))

    print(f"[M3 Assets] Descargando modelos GLTF 1K -> {MOD_M3_DIR}")
    for slug in MODELS_1K_GLTF:
        all_files.extend(download_model_1k_gltf(slug, preserve_existing_tex=(slug in SMALL_PROP_SLUGS)))

    n_resized = _resize_small_prop_textures()
    print(f"[M3 Assets] Texturas de props pequeños redimensionadas a <= {SMALL_PROP_MAX_PX}px: {n_resized}")

    print(f"[M3 Assets] Generando letreros comerciales PNG 512x128 -> {TEX_M3_DIR}")
    sign_files = generate_m3_signboard_textures()
    all_files.extend(sign_files)

    print(f"[M3 Assets] Descargando vehículo ligero BlenderKit GLB -> {BK_CAR_DEST}")
    all_files.append(download_bk_car_glb())

    raw_mb = _audit_resolution_caps()
    for sf in sign_files:
        with Image.open(sf) as im:
            sw, sh = im.size
        raw_mb += (sw * sh * 4) / (1024 * 1024)
    total_bytes = sum(p.stat().st_size for p in all_files if p.is_file())
    total_mb = total_bytes / (1024 * 1024)
    print(f"[OK] {len(all_files)} archivos listos | Disco: {total_mb:.2f} MB (< 35 MB) | Raw RGBA8 (sin ortofoto/GLB): {raw_mb:.1f} MB (< 160 MB)")
    if total_mb >= 35.0:
        print("[ERROR] Excede límite de 35 MB!", file=sys.stderr)
        return 1
    if raw_mb >= 160.0:
        print("[ERROR] Excede límite raw RGBA8 de 160 MB!", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
