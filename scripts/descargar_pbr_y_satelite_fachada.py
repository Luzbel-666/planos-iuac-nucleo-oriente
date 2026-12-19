"""
scripts/descargar_pbr_y_satelite_fachada.py

Descarga y prepara de forma idempotente todos los activos reales para
`escenas/escena_fachada_360.blend`:
  1. Ortofotos satelitales Google (`mt1.google.com/vt/lyrs=s`) calibradas por
     mínimos cuadrados (< 7 mm error) al sistema métrico (X_ext, Y_ext):
       - z=20 4K: escenas/assets/textures/fachada/ortofoto_google_estacionamiento_z20_4k.png
       - z=18 4K: escenas/assets/textures/fachada/ortofoto_google_svbc_contexto_z18_4k.png
       - Lámina métrica: 03_Recursos y Scripts/Recursos/Investigacion_Fachada/lamina_04_estacionamiento_satelital_google_z20.png
  2. 13 paquetes PBR 2K CC0 de Poly Haven (`escenas/assets/textures/pbr_fachada/<slug>/`)
     + HDRI diurno 2K `kloofendal_48d_partly_cloudy_puresky_2k.exr`.
  3. Modelos 3D fotorrealistas compatibles con Blender 3.6 LTS (`escenas/assets/models/fachada_360/`):
       - Poly Haven 3D glTF 2K: shrub_02, calathea_orbifolia_01, fern_02,
         grass_bermuda_01, stone_01, street_lamp_01
       - BlenderKit gratuitos (preferencia resolution_1K/2K o GLB convertido WebP->PNG):
         livistona_fan_palm, areca_palm_225, car_suv, car_sedan, car_compact, street_pole_bk

Uso:
    python "scripts/descargar_pbr_y_satelite_fachada.py"
"""
from __future__ import annotations

import concurrent.futures
import json
import math
import struct
import sys
import time
import urllib.request
import uuid
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SPEC_JSON = (
    PROJECT_ROOT
    / "03_Recursos y Scripts"
    / "Recursos"
    / "Investigacion_Fachada"
    / "especificacion_fachada_completa_iuac.json"
)
TEX_FACHADA = PROJECT_ROOT / "escenas" / "assets" / "textures" / "fachada"
PBR_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "pbr_fachada"
HDRI_DIR = PROJECT_ROOT / "escenas" / "assets" / "hdri"
MOD_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "fachada_360"
LAMINA_OUT = (
    PROJECT_ROOT
    / "03_Recursos y Scripts"
    / "Recursos"
    / "Investigacion_Fachada"
    / "lamina_04_estacionamiento_satelital_google_z20.png"
)

HEADERS_PH = {"User-Agent": "IUAC-ArchFachada/1.0 (academic)"}
HEADERS_WEB = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

POLYHAVEN_TEXTURES = [
    "asphalt_02",
    "asphalt_04",
    "bitumen",
    "gravel_concrete_03",
    "concrete_pavers",
    "concrete_floor_worn_001",
    "painted_concrete",
    "painted_plaster_wall",
    "metal_plate",
    "corrugated_iron",
    "aerial_grass_rock",
    "forrest_ground_01",
    "river_small_rocks",
]

POLYHAVEN_MODELS = [
    "shrub_02",
    "calathea_orbifolia_01",
    "fern_02",
    "grass_bermuda_01",
    "stone_01",
    "street_lamp_01",
]

BLENDERKIT_MODELS: list[tuple[str, list[str], tuple[str, ...]]] = [
    (
        "livistona_fan_palm",
        [
            "e59564e9-12ef-4ca9-a9be-e75716f34def",  # Livistona chinensis (v3.6.0)
            "1b97ee3e-3074-4468-af60-2046c9671359",  # Artificial palm Livistona 160 cm (v3.2.0)
        ],
        ("resolution_1K", "resolution_2K", "blend"),
    ),
    (
        "areca_palm_225",
        [
            "77b24a92-cf53-4b59-ac68-240343b880d1",  # Artificial palm Areca 225 cm (v3.2.0)
            "4591eadd-c17e-4832-a218-bb47159ee974",  # Artificial palm Areca 180 cm (v3.2.0)
        ],
        ("resolution_1K", "resolution_2K", "blend"),
    ),
    (
        "car_suv",
        [
            "b6b859bd-dc4b-4700-990e-0a95115cffca",  # 2020 Audi Q3 Sportback (v2.83.5)
            "d3613434-6921-4062-b469-441363eba17d",  # Toyota Land Cruiser 200 (v3.6.0)
        ],
        ("resolution_1K", "blend", "resolution_2K"),
    ),
    (
        "car_sedan",
        [
            "d3d94329-838b-46c3-9cc1-1e07c4c7b705",  # Generic Sport Sedan 2022 PL (v3.0.0)
            "2dc512b1-e1f3-4e2c-8e94-bd90eecb35d9",  # 2004 Chevrolet Lumina SS PL (v2.90.1)
        ],
        ("resolution_1K", "resolution_2K", "blend"),
    ),
    (
        "car_compact",
        [
            "81a4efb3-80cc-429b-8d7d-12433d235ccd",  # Suzuki Alto (v4.2.1 -> gltf->png)
            "a2b60a4a-a28a-468a-b824-74365f02047a",  # Low Poly Car (v4.3.2 -> gltf->png)
        ],
        ("resolution_1K", "blend"),
    ),
    (
        "street_pole_bk",
        [
            "299a16dc-078d-4420-afa0-5eb9714367aa",  # Street pole (v3.4.1)
        ],
        ("resolution_1K", "resolution_2K", "blend"),
    ),
]


def fetch_json(url: str, headers: dict[str, str] = HEADERS_PH, retries: int = 3) -> dict:
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            last_err = exc
            time.sleep(1.0 + attempt)
    raise RuntimeError(f"Error JSON {url}: {last_err}")


def download_file(url: str, dest: Path, headers: dict[str, str] = HEADERS_PH, retries: int = 3) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 1024:
        return dest
    last_err = None
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as f:
                while True:
                    chunk = resp.read(1024 * 128)
                    if not chunk:
                        break
                    f.write(chunk)
            if tmp.stat().st_size < 512:
                raise RuntimeError(f"Archivo demasiado pequeño ({tmp.stat().st_size} B)")
            tmp.replace(dest)
            return dest
        except Exception as exc:
            last_err = exc
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
            time.sleep(1.0 + attempt)
    raise RuntimeError(f"Error descargando {url}: {last_err}")


# =============================================================================
# 1. ORTOFOTOS SATELITALES GOOGLE GEORREFERENCIADAS (Z=20 Y Z=18)
# =============================================================================
def fit_affine_transform():
    spec = json.loads(SPEC_JSON.read_text(encoding="utf-8"))
    verts = spec["poligono_exterior_36_vertices"]
    A = np.array([[v["lat"], v["lon"], 1.0] for v in verts], dtype=np.float64)
    Bx = np.array([v["x_ext_m"] for v in verts], dtype=np.float64)
    By = np.array([v["y_ext_m"] for v in verts], dtype=np.float64)
    cx, *_ = np.linalg.lstsq(A, Bx, rcond=None)
    cy, *_ = np.linalg.lstsq(A, By, rcond=None)
    err_x = float(np.max(np.abs(A @ cx - Bx)))
    err_y = float(np.max(np.abs(A @ cy - By)))
    assert err_x < 0.02 and err_y < 0.02, f"Error afín alto: dx={err_x}, dy={err_y}"
    M = np.array([[cx[0], cx[1]], [cy[0], cy[1]]], dtype=np.float64)
    Minv = np.linalg.inv(M)

    def ext_to_latlon(x: float, y: float) -> tuple[float, float]:
        ll = Minv @ np.array([x - cx[2], y - cy[2]], dtype=np.float64)
        return float(ll[0]), float(ll[1])

    return verts, ext_to_latlon, err_x, err_y


def fetch_google_tile(tx: int, ty: int, z: int) -> tuple[int, int, Image.Image]:
    # Alternar servidores mt0..mt3 para rapidez y estabilidad
    srv = (tx + ty) % 4
    url = f"https://mt{srv}.google.com/vt/lyrs=s&x={tx}&y={ty}&z={z}"
    last_err = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=HEADERS_WEB)
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read()
            im = Image.open(BytesIO(raw)).convert("RGB")
            return tx, ty, im
        except Exception as exc:
            last_err = exc
            time.sleep(0.6 * (attempt + 1))
    raise RuntimeError(f"Tile Google z={z} ({tx},{ty}) falló: {last_err}")


def build_google_ortho(
    out_path: Path,
    zoom: int,
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    out_w: int,
    out_h: int,
    ext_to_latlon,
) -> Path:
    if out_path.exists() and out_path.stat().st_size > 200_000:
        im = Image.open(str(out_path))
        if im.size == (out_w, out_h):
            print(f"[CACHE] {out_path.relative_to(PROJECT_ROOT)} ({out_w}x{out_h})")
            return out_path

    n_tiles = 2.0 ** zoom

    def latlon_to_px_global(lat: float, lon: float) -> tuple[float, float]:
        lr = math.radians(lat)
        gx = (lon + 180.0) / 360.0 * n_tiles * 256.0
        gy = (1.0 - math.asinh(math.tan(lr)) / math.pi) / 2.0 * n_tiles * 256.0
        return gx, gy

    pad = 8.0
    corners = [
        (x_min - pad, y_min - pad),
        (x_max + pad, y_min - pad),
        (x_max + pad, y_max + pad),
        (x_min - pad, y_max + pad),
    ]
    gpts = [latlon_to_px_global(*ext_to_latlon(x, y)) for x, y in corners]
    tx0 = int(min(p[0] for p in gpts) // 256)
    tx1 = int(max(p[0] for p in gpts) // 256)
    ty0 = int(min(p[1] for p in gpts) // 256)
    ty1 = int(max(p[1] for p in gpts) // 256)
    nx, ny = tx1 - tx0 + 1, ty1 - ty0 + 1
    print(f"[SAT] Google z={zoom}: {nx}x{ny} = {nx*ny} teselas -> {out_path.name} ({out_w}x{out_h})")

    mosaic = Image.new("RGB", (nx * 256, ny * 256))
    coords = [(tx, ty) for ty in range(ty0, ty1 + 1) for tx in range(tx0, tx1 + 1)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(fetch_google_tile, tx, ty, zoom) for tx, ty in coords]
        for fut in concurrent.futures.as_completed(futs):
            tx, ty, tile_im = fut.result()
            mosaic.paste(tile_im, ((tx - tx0) * 256, (ty - ty0) * 256))

    # Mapeo afín exacto: píxel destino (u, v) -> píxel mosaico (mx, my)
    # u=0 -> x_min, u=out_w -> x_max; v=0 -> y_max (arriba=+Y Airside), v=out_h -> y_min (abajo=-Y Estacionamiento)
    def uv_to_mxy(u: float, v: float) -> tuple[float, float]:
        xe = x_min + (u / out_w) * (x_max - x_min)
        ye = y_max - (v / out_h) * (y_max - y_min)
        la, lo = ext_to_latlon(xe, ye)
        gx, gy = latlon_to_px_global(la, lo)
        return gx - tx0 * 256.0, gy - ty0 * 256.0

    p00 = uv_to_mxy(0.0, 0.0)
    p10 = uv_to_mxy(float(out_w), 0.0)
    p01 = uv_to_mxy(0.0, float(out_h))
    a = (p10[0] - p00[0]) / out_w
    b = (p01[0] - p00[0]) / out_h
    c = p00[0]
    d = (p10[1] - p00[1]) / out_w
    e = (p01[1] - p00[1]) / out_h
    f = p00[1]

    ortho = mosaic.transform(
        (out_w, out_h),
        Image.Transform.AFFINE,
        (a, b, c, d, e, f),
        resample=Image.Resampling.BICUBIC,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ortho.save(str(out_path), "PNG", optimize=True)
    print(f"[OK] {out_path.relative_to(PROJECT_ROOT)} ({out_w}x{out_h}, {out_path.stat().st_size / 1e6:.2f} MB)")
    return out_path


def build_lamina_satelital_metrica(ortho_z20_path: Path, verts: list[dict]) -> Path:
    im = Image.open(str(ortho_z20_path)).convert("RGB")
    # Recortar a X in [-130, +130], Y in [-210, +70] desde [-180..180] x [-250..110]
    W_full, H_full = im.size
    x0_f, x1_f, y0_f, y1_f = -180.0, 180.0, -250.0, 110.0
    xa, xb, ya, yb = -130.0, 130.0, -210.0, 70.0
    u0 = int(round((xa - x0_f) / (x1_f - x0_f) * W_full))
    u1 = int(round((xb - x0_f) / (x1_f - x0_f) * W_full))
    v0 = int(round((y1_f - yb) / (y1_f - y0_f) * H_full))
    v1 = int(round((y1_f - ya) / (y1_f - y0_f) * H_full))
    cr = im.crop((u0, v0, u1, v1)).resize((1560, 1680), Image.Resampling.LANCZOS)

    dr = ImageDraw.Draw(cr)
    font_p = Path(r"C:\Windows\Fonts\arialbd.ttf")
    font = ImageFont.truetype(str(font_p), 16) if font_p.exists() else ImageFont.load_default()
    font_title = ImageFont.truetype(str(font_p), 24) if font_p.exists() else ImageFont.load_default()

    def ext_to_uv(xe: float, ye: float) -> tuple[float, float]:
        return (xe - xa) / (xb - xa) * cr.width, (yb - ye) / (yb - ya) * cr.height

    for xe in range(-120, 121, 10):
        col = (255, 255, 0) if xe == 0 else ((255, 200, 70) if xe % 20 == 0 else (180, 180, 180))
        dr.line([ext_to_uv(xe, ya), ext_to_uv(xe, yb)], fill=col, width=2 if xe % 20 == 0 else 1)
        if xe % 20 == 0:
            ux, _ = ext_to_uv(xe, 0)
            dr.text((ux + 3, 44), f"X={xe}m", fill=(255, 255, 0), font=font)
            dr.text((ux + 3, cr.height - 24), f"X={xe}m", fill=(255, 255, 0), font=font)

    for ye in range(-200, 61, 10):
        col = (0, 255, 255) if ye == 0 else ((80, 220, 255) if ye % 20 == 0 else (180, 180, 180))
        dr.line([ext_to_uv(xa, ye), ext_to_uv(xb, ye)], fill=col, width=2 if ye % 20 == 0 else 1)
        if ye % 20 == 0:
            _, vy = ext_to_uv(0, ye)
            dr.text((6, vy + 3), f"Y={ye}m", fill=(0, 255, 255), font=font)

    bpts = [ext_to_uv(v["x_ext_m"], v["y_ext_m"]) for v in verts]
    dr.line(bpts + [bpts[0]], fill=(255, 45, 45), width=3)

    # Banner superior
    dr.rectangle([0, 0, cr.width, 40], fill=(14, 34, 68))
    dr.text(
        (16, 7),
        "LAMINA 04 — ORTOFOTO GOOGLE SATELLITE Z=20 CALIBRADA (X_ext, Y_ext) · ESTACIONAMIENTO REAL SVBC",
        fill=(255, 255, 255),
        font=font_title,
    )
    LAMINA_OUT.parent.mkdir(parents=True, exist_ok=True)
    cr.save(str(LAMINA_OUT), "PNG")
    print(f"[OK] {LAMINA_OUT.relative_to(PROJECT_ROOT)} ({cr.width}x{cr.height})")
    return LAMINA_OUT


# =============================================================================
# 2. POLY HAVEN PBR 2K TEXTURES + HDRI + 3D GLTF MODELS
# =============================================================================
def download_polyhaven_texture(slug: str) -> dict:
    dst = PBR_DIR / slug
    dst.mkdir(parents=True, exist_ok=True)
    meta = fetch_json(f"https://api.polyhaven.com/files/{slug}", headers=HEADERS_PH)
    wanted = {
        "diff": ("Diffuse",),
        "rough": ("Rough", "rough_ao"),
        "nor_gl": ("nor_gl",),
        "ao": ("AO",),
        "metal": ("Metal",),
    }
    saved = {}
    for short_k, api_keys in wanted.items():
        for ak in api_keys:
            node = meta.get(ak)
            if not isinstance(node, dict):
                continue
            res_block = node.get("2k") or node.get("1k")
            if not isinstance(res_block, dict):
                continue
            fmt_block = res_block.get("jpg") or res_block.get("png")
            if not isinstance(fmt_block, dict) or not fmt_block.get("url"):
                continue
            url = fmt_block["url"]
            ext = Path(url).suffix or ".jpg"
            out_f = dst / f"{slug}_{short_k}_2k{ext}"
            download_file(url, out_f, headers=HEADERS_PH)
            saved[short_k] = str(out_f.relative_to(PROJECT_ROOT))
            break
    assert "diff" in saved and "nor_gl" in saved, f"Faltan mapas esenciales en Poly Haven {slug}: {saved}"
    print(f"[OK] PBR 2K {slug:26s} -> {list(saved.keys())}")
    return saved


def download_polyhaven_hdri(slug: str) -> Path:
    HDRI_DIR.mkdir(parents=True, exist_ok=True)
    out_f = HDRI_DIR / f"{slug}_2k.exr"
    if out_f.exists() and out_f.stat().st_size > 200_000:
        print(f"[CACHE] HDRI {out_f.relative_to(PROJECT_ROOT)}")
        return out_f
    meta = fetch_json(f"https://api.polyhaven.com/files/{slug}", headers=HEADERS_PH)
    url = meta["hdri"]["2k"]["exr"]["url"]
    download_file(url, out_f, headers=HEADERS_PH)
    print(f"[OK] HDRI {out_f.relative_to(PROJECT_ROOT)} ({out_f.stat().st_size / 1e6:.2f} MB)")
    return out_f


def download_polyhaven_model_gltf(slug: str) -> Path:
    dst = MOD_DIR / f"ph_{slug}"
    dst.mkdir(parents=True, exist_ok=True)
    meta = fetch_json(f"https://api.polyhaven.com/files/{slug}", headers=HEADERS_PH)
    gltf_block = meta["gltf"].get("2k") or meta["gltf"].get("1k")
    entry = gltf_block["gltf"]
    main_url = entry["url"]
    main_path = dst / Path(main_url).name
    download_file(main_url, main_path, headers=HEADERS_PH)
    includes = entry.get("include", {})
    for rel_name, inc_info in includes.items():
        inc_url = inc_info["url"]
        inc_dest = dst / rel_name
        download_file(inc_url, inc_dest, headers=HEADERS_PH)
    print(f"[OK] PH 3D {slug:24s} -> {main_path.relative_to(PROJECT_ROOT)} (+{len(includes)} archivos)")
    return main_path


# =============================================================================
# 3. BLENDERKIT MODELOS 3D (COMPATIBLE BLENDER 3.6 LTS)
# =============================================================================
def parse_major_version(ver_str: str | None) -> int:
    if not ver_str:
        return 3
    try:
        return int(str(ver_str).strip().split(".")[0])
    except Exception:
        return 3


def convert_glb_webp_to_png(src_glb: Path) -> Path:
    out_glb = src_glb.with_name(src_glb.stem + "_png.glb")
    if out_glb.exists() and out_glb.stat().st_size > 1024:
        return out_glb
    data = src_glb.read_bytes()
    if len(data) < 12:
        return src_glb
    magic, _ver, _total_len = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67:
        return src_glb
    pos = 12
    json_bytes = b""
    bin_bytes = b""
    while pos < len(data):
        clen, ctype = struct.unpack_from("<II", data, pos)
        pos += 8
        chunk = data[pos : pos + clen]
        pos += clen
        if ctype == 0x4E4F534A:
            json_bytes = chunk
        elif ctype == 0x004E4942:
            bin_bytes = chunk
    gltf = json.loads(json_bytes.decode("utf-8"))
    used = gltf.get("extensionsUsed", [])
    req = gltf.get("extensionsRequired", [])
    imgs = gltf.get("images", [])
    has_webp = ("EXT_texture_webp" in used) or ("EXT_texture_webp" in req) or any(
        im.get("mimeType") == "image/webp" for im in imgs
    )
    if not has_webp:
        return src_glb

    bin_buf = bytearray(bin_bytes)
    bvs = gltf.get("bufferViews", [])
    for img in imgs:
        is_webp = img.get("mimeType") == "image/webp"
        bv_idx = img.get("bufferView")
        if bv_idx is not None:
            bv = bvs[bv_idx]
            off = bv.get("byteOffset", 0)
            ln = bv["byteLength"]
            raw = bytes(bin_buf[off : off + ln])
            if is_webp or raw[:4] == b"RIFF":
                im = Image.open(BytesIO(raw))
                out_io = BytesIO()
                im.save(out_io, format="PNG")
                png_bytes = out_io.getvalue()
                while len(bin_buf) % 4 != 0:
                    bin_buf.append(0)
                new_off = len(bin_buf)
                bin_buf.extend(png_bytes)
                bv["byteOffset"] = new_off
                bv["byteLength"] = len(png_bytes)
                img["mimeType"] = "image/png"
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
    if gltf.get("buffers"):
        gltf["buffers"][0]["byteLength"] = len(bin_buf)

    new_json = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(new_json) % 4 != 0:
        new_json += b" "
    while len(bin_buf) % 4 != 0:
        bin_buf.append(0)

    total = 12 + 8 + len(new_json) + 8 + len(bin_buf)
    out = bytearray()
    out.extend(struct.pack("<III", 0x46546C67, 2, total))
    out.extend(struct.pack("<II", len(new_json), 0x4E4F534A))
    out.extend(new_json)
    out.extend(struct.pack("<II", len(bin_buf), 0x004E4942))
    out.extend(bin_buf)
    out_glb.write_bytes(bytes(out))
    return out_glb


def download_bk_model(key: str, candidate_ids: list[str], blend_prefs: tuple[str, ...]) -> dict:
    MOD_DIR.mkdir(parents=True, exist_ok=True)
    last_err = None
    for aid in candidate_ids:
        try:
            url = f"https://www.blenderkit.com/api/v1/search/?query=asset_base_id:{aid}&dict_parameters=1"
            data = fetch_json(url, headers=HEADERS_WEB)
            results = data.get("results", [])
            if not results:
                raise RuntimeError(f"Sin resultados para {aid}")
            res = results[0]
            files = res.get("files", [])
            by_type = {f.get("fileType"): f for f in files if f.get("downloadUrl")}
            ver_str = str(res.get("sourceAppVersion") or "")
            major = parse_major_version(ver_str)

            blend_entry = next((by_type[p] for p in blend_prefs if p in by_type), None)
            gltf_entry = by_type.get("gltf")

            info = {
                "key": key,
                "assetBaseId": aid,
                "name": res.get("name"),
                "sourceAppVersion": ver_str,
                "path": None,
                "format": None,
            }

            def fetch_bk_entry(entry: dict, dest: Path) -> Path:
                if not (dest.exists() and dest.stat().st_size > 1024):
                    dl_info = fetch_json(entry["downloadUrl"] + f"?scene_uuid={uuid.uuid4()}", headers=HEADERS_WEB)
                    fp = dl_info.get("filePath")
                    if not fp:
                        raise RuntimeError(f"Sin filePath en {entry.get('fileType')}")
                    download_file(fp, dest, headers=HEADERS_WEB)
                if dest.suffix.lower() == ".glb":
                    return convert_glb_webp_to_png(dest)
                return dest

            if major < 4 and blend_entry:
                dest_b = MOD_DIR / f"{key}.blend"
                final_b = fetch_bk_entry(blend_entry, dest_b)
                info["path"] = str(final_b.relative_to(PROJECT_ROOT))
                info["format"] = "blend"
            elif gltf_entry:
                dest_g = MOD_DIR / f"{key}.glb"
                final_g = fetch_bk_entry(gltf_entry, dest_g)
                info["path"] = str(final_g.relative_to(PROJECT_ROOT))
                info["format"] = "glb"
            elif blend_entry:
                dest_b = MOD_DIR / f"{key}.blend"
                final_b = fetch_bk_entry(blend_entry, dest_b)
                info["path"] = str(final_b.relative_to(PROJECT_ROOT))
                info["format"] = "blend"
            else:
                raise RuntimeError("Sin formato descargable")

            sz_mb = (PROJECT_ROOT / info["path"]).stat().st_size / 1e6
            print(f"[OK] BK 3D {key:20s} | v={ver_str:6s} | {info['format']:5s} | {sz_mb:5.2f} MB | {info['name']}")
            return info
        except Exception as exc:
            last_err = str(exc)
            print(f"[WARN] BK {key} ({aid}) falló: {exc}")
    raise RuntimeError(f"Todos los candidatos fallaron para {key}: {last_err}")


def main() -> None:
    TEX_FACHADA.mkdir(parents=True, exist_ok=True)
    PBR_DIR.mkdir(parents=True, exist_ok=True)
    HDRI_DIR.mkdir(parents=True, exist_ok=True)
    MOD_DIR.mkdir(parents=True, exist_ok=True)

    print("=== [1/4] ORTOFOTOS SATELITALES GOOGLE CALIBRADAS ===")
    verts, ext_to_latlon, ex, ey = fit_affine_transform()
    print(f"[OK] Ajuste afín 36 vértices GPS -> (X_ext, Y_ext): max_dx={ex:.4f} m, max_dy={ey:.4f} m")
    p_z20 = build_google_ortho(
        TEX_FACHADA / "ortofoto_google_estacionamiento_z20_4k.png",
        zoom=20,
        x_min=-180.0,
        x_max=180.0,
        y_min=-250.0,
        y_max=110.0,
        out_w=4096,
        out_h=4096,
        ext_to_latlon=ext_to_latlon,
    )
    p_z18 = build_google_ortho(
        TEX_FACHADA / "ortofoto_google_svbc_contexto_z18_4k.png",
        zoom=18,
        x_min=-850.0,
        x_max=850.0,
        y_min=-850.0,
        y_max=850.0,
        out_w=4096,
        out_h=4096,
        ext_to_latlon=ext_to_latlon,
    )
    build_lamina_satelital_metrica(p_z20, verts)

    print("\n=== [2/4] TEXTURAS PBR 2K CC0 Y HDRI REAL (POLY HAVEN) ===")
    pbr_manifest: dict[str, dict] = {}
    for slug in POLYHAVEN_TEXTURES:
        pbr_manifest[slug] = download_polyhaven_texture(slug)
    hdri_p = download_polyhaven_hdri("kloofendal_48d_partly_cloudy_puresky")

    print("\n=== [3/4] MODELOS 3D BOTÁNICOS Y MOBILIARIO (POLY HAVEN GLTF 2K) ===")
    ph_models: dict[str, str] = {}
    for slug in POLYHAVEN_MODELS:
        mp = download_polyhaven_model_gltf(slug)
        ph_models[slug] = str(mp.relative_to(PROJECT_ROOT))

    print("\n=== [4/4] MODELOS 3D PALMAS Y VEHÍCULOS (BLENDERKIT 3.6) ===")
    bk_models: dict[str, dict] = {}
    for key, cands, prefs in BLENDERKIT_MODELS:
        bk_models[key] = download_bk_model(key, cands, prefs)

    manifest = {
        "ortofoto_z20": str(p_z20.relative_to(PROJECT_ROOT)),
        "ortofoto_z18": str(p_z18.relative_to(PROJECT_ROOT)),
        "lamina_04": str(LAMINA_OUT.relative_to(PROJECT_ROOT)),
        "hdri": str(hdri_p.relative_to(PROJECT_ROOT)),
        "pbr_textures": pbr_manifest,
        "polyhaven_models": ph_models,
        "blenderkit_models": bk_models,
    }
    manifest_p = MOD_DIR / "manifest_pbr_fachada.json"
    manifest_p.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[OK] Descarga completa y manifest guardado en {manifest_p.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
