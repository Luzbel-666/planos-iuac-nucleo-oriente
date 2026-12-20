"""
scripts/modulos/m4_ecosistema_svbc/generar_assets_m4.py

Genera assets propios del módulo M4 en `escenas/assets/textures/m4_svbc/`:
  1. `svbc_iuac_ortho_z18_4k.png` + `svbc_iuac_ortho_z18_bounds.json`
     Ortofoto satelital Google z=18 (4096x4096 RGBA) cubriendo el cuadrante prioritario
     X in [-650, +650] m, Y in [-750, +650] m respecto a ORIGEN_IUAC_TERMINAL2 (0, 0),
     con igualación cromática suave contra `SVBC_ORTHOPHOTO_SAT.png` (z=16) y feather
     cosenoidal alfa en los últimos 95 m de cada borde para fusión invisible.
  2. `touchdown_skid_marks.png` (1024x2048 RGBA)
     Huellas longitudinales de caucho en zona de toque para pistas 15/33 y 02/20.
  3. `rwy_num_15.png`, `rwy_num_33.png`, `rwy_num_02.png`, `rwy_num_20.png` (512x512 RGBA)
     Designadores ICAO blancos desgastados con alfa transparente.

Uso:
    python3 scripts/modulos/m4_ecosistema_svbc/generar_assets_m4.py
"""
from __future__ import annotations

import concurrent.futures
import json
import math
import sys
import time
import urllib.request
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, load_empalme, module_paths

# Constantes WGS84 idénticas a scripts/construir_aeropuerto_svbc_blender.py
_WGS84_A = 6378137.0
_WGS84_E2 = 0.00669437999014

X_MIN, X_MAX = -650.0, 650.0
Y_MIN, Y_MAX = -750.0, 650.0
ORTHO_SIZE = 4096
ORTHO_ZOOM = 18
FEATHER_M = 95.0

HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}


def _radii(origin_lat: float) -> tuple[float, float]:
    phi0 = math.radians(origin_lat)
    s = math.sin(phi0)
    r_n = _WGS84_A / math.sqrt(1.0 - _WGS84_E2 * s * s)
    r_m = _WGS84_A * (1.0 - _WGS84_E2) / ((1.0 - _WGS84_E2 * s * s) ** 1.5)
    return r_n, r_m


def xy_to_latlon(x_m: float, y_m: float, origin_lat: float, origin_lon: float) -> tuple[float, float]:
    r_n, r_m = _radii(origin_lat)
    phi0 = math.radians(origin_lat)
    lat = origin_lat + math.degrees(y_m / r_m)
    lon = origin_lon + math.degrees(x_m / (r_n * math.cos(phi0)))
    return lat, lon


def latlon_to_xy(lat: float, lon: float, origin_lat: float, origin_lon: float) -> tuple[float, float]:
    r_n, r_m = _radii(origin_lat)
    phi0 = math.radians(origin_lat)
    x = math.radians(lon - origin_lon) * r_n * math.cos(phi0)
    y = math.radians(lat - origin_lat) * r_m
    return x, y


def fetch_google_tile(tx: int, ty: int, zoom: int) -> tuple[int, int, Image.Image]:
    url = f"https://mt1.google.com/vt/lyrs=s&x={tx}&y={ty}&z={zoom}"
    last_err = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=25) as resp:
                raw = resp.read()
            im = Image.open(BytesIO(raw)).convert("RGB")
            return tx, ty, im
        except Exception as exc:
            last_err = exc
            time.sleep(0.8 + attempt * 0.8)
    raise RuntimeError(f"Error descargando tile Google z={zoom} ({tx},{ty}): {last_err}")


def color_match_to_base_ortho(
    ortho_rgb: np.ndarray,
    base_ortho_path: Path,
    base_bounds: dict,
    origin_lat: float,
    origin_lon: float,
) -> np.ndarray:
    """Ajuste suave de media/desviación RGB de z=18 hacia el parche equivalente de z=16."""
    if not base_ortho_path.is_file():
        print(f"[AVISO] Ortofoto base no hallada para color-match: {base_ortho_path}")
        return ortho_rgb

    base_im = Image.open(base_ortho_path).convert("RGB")
    bw, bh = base_im.size
    n_lat, s_lat = float(base_bounds["north_lat"]), float(base_bounds["south_lat"])
    w_lon, e_lon = float(base_bounds["west_lon"]), float(base_bounds["east_lon"])

    lat_n, _ = xy_to_latlon(0.0, Y_MAX, origin_lat, origin_lon)
    lat_s, _ = xy_to_latlon(0.0, Y_MIN, origin_lat, origin_lon)
    _, lon_w = xy_to_latlon(X_MIN, 0.0, origin_lat, origin_lon)
    _, lon_e = xy_to_latlon(X_MAX, 0.0, origin_lat, origin_lon)

    u0 = max(0, min(bw - 1, int(round((lon_w - w_lon) / (e_lon - w_lon) * bw))))
    u1 = max(u0 + 1, min(bw, int(round((lon_e - w_lon) / (e_lon - w_lon) * bw))))
    v0 = max(0, min(bh - 1, int(round((n_lat - lat_n) / (n_lat - s_lat) * bh))))
    v1 = max(v0 + 1, min(bh, int(round((n_lat - lat_s) / (n_lat - s_lat) * bh))))

    ref_patch = np.asarray(base_im.crop((u0, v0, u1, v1)), dtype=np.float32)
    src = ortho_rgb.astype(np.float32)

    # Muestrear una banda ancha cerca de los bordes (donde se funde con z=16) y algo del interior
    h, w, _ = src.shape
    ref_resized = np.asarray(
        Image.fromarray(ref_patch.astype(np.uint8)).resize((512, 512), Image.Resampling.BILINEAR),
        dtype=np.float32,
    )
    src_small = np.asarray(
        Image.fromarray(ortho_rgb).resize((512, 512), Image.Resampling.BILINEAR),
        dtype=np.float32,
    )
    mask = np.zeros((512, 512), dtype=bool)
    b = 72
    mask[:b, :] = True
    mask[-b:, :] = True
    mask[:, :b] = True
    mask[:, -b:] = True

    out = src.copy()
    # Blend parcial (0.65) para mantener contraste y riqueza de z=18 evitando saltos de tono
    strength = 0.65
    for c in range(3):
        mu_r = float(ref_resized[:, :, c][mask].mean())
        sd_r = float(ref_resized[:, :, c][mask].std()) + 1e-4
        mu_s = float(src_small[:, :, c][mask].mean())
        sd_s = float(src_small[:, :, c][mask].std()) + 1e-4
        gain = max(0.78, min(1.22, sd_r / sd_s))
        matched = (src[:, :, c] - mu_s) * gain + mu_r
        out[:, :, c] = src[:, :, c] * (1.0 - strength) + matched * strength

    return np.clip(out, 0.0, 255.0).astype(np.uint8)


def build_ortho_z18(out_dir: Path) -> Path:
    ortho_path = out_dir / "svbc_iuac_ortho_z18_4k.png"
    bounds_path = out_dir / "svbc_iuac_ortho_z18_bounds.json"
    if ortho_path.is_file() and ortho_path.stat().st_size > 1_000_000 and bounds_path.is_file():
        print(f"[SKIP] Ya existe {ortho_path.name}")
        return ortho_path

    empalme = load_empalme()
    svbc_cfg = empalme["sistema_coordenadas_mapa_svbc"]
    origin_lat = float(svbc_cfg["origen"]["lat"])
    origin_lon = float(svbc_cfg["origen"]["lon"])

    n_tiles = 2.0 ** ORTHO_ZOOM

    def latlon_to_px_global(lat: float, lon: float) -> tuple[float, float]:
        lr = math.radians(lat)
        gx = (lon + 180.0) / 360.0 * n_tiles * 256.0
        gy = (1.0 - math.asinh(math.tan(lr)) / math.pi) / 2.0 * n_tiles * 256.0
        return gx, gy

    pad = 15.0
    corners = [
        (X_MIN - pad, Y_MIN - pad),
        (X_MAX + pad, Y_MIN - pad),
        (X_MAX + pad, Y_MAX + pad),
        (X_MIN - pad, Y_MAX + pad),
    ]
    gpts = [latlon_to_px_global(*xy_to_latlon(x, y, origin_lat, origin_lon)) for x, y in corners]
    tx0 = int(min(p[0] for p in gpts) // 256)
    tx1 = int(max(p[0] for p in gpts) // 256)
    ty0 = int(min(p[1] for p in gpts) // 256)
    ty1 = int(max(p[1] for p in gpts) // 256)
    nx, ny = tx1 - tx0 + 1, ty1 - ty0 + 1
    print(f"[SAT] Descargando Google Satellite z={ORTHO_ZOOM}: {nx}x{ny} = {nx * ny} teselas...", flush=True)

    mosaic = Image.new("RGB", (nx * 256, ny * 256))
    coords = [(tx, ty) for ty in range(ty0, ty1 + 1) for tx in range(tx0, tx1 + 1)]
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(fetch_google_tile, tx, ty, ORTHO_ZOOM) for tx, ty in coords]
        for fut in concurrent.futures.as_completed(futs):
            tx, ty, tile_im = fut.result()
            mosaic.paste(tile_im, ((tx - tx0) * 256, (ty - ty0) * 256))
            done += 1
            if done % 20 == 0 or done == len(coords):
                print(f"  teselas: {done}/{len(coords)}", flush=True)

    def uv_to_mxy(u: float, v: float) -> tuple[float, float]:
        x_m = X_MIN + (u / ORTHO_SIZE) * (X_MAX - X_MIN)
        y_m = Y_MAX - (v / ORTHO_SIZE) * (Y_MAX - Y_MIN)
        la, lo = xy_to_latlon(x_m, y_m, origin_lat, origin_lon)
        gx, gy = latlon_to_px_global(la, lo)
        return gx - tx0 * 256.0, gy - ty0 * 256.0

    p00 = uv_to_mxy(0.0, 0.0)
    p10 = uv_to_mxy(float(ORTHO_SIZE), 0.0)
    p01 = uv_to_mxy(0.0, float(ORTHO_SIZE))
    coeffs = (
        (p10[0] - p00[0]) / ORTHO_SIZE,
        (p01[0] - p00[0]) / ORTHO_SIZE,
        p00[0],
        (p10[1] - p00[1]) / ORTHO_SIZE,
        (p01[1] - p00[1]) / ORTHO_SIZE,
        p00[1],
    )
    ortho_im = mosaic.transform(
        (ORTHO_SIZE, ORTHO_SIZE),
        Image.Transform.AFFINE,
        coeffs,
        resample=Image.Resampling.BICUBIC,
    )

    rgb = np.asarray(ortho_im, dtype=np.uint8)
    base_ortho_path = PROJECT_ROOT / "assets" / "aeropuerto_svbc_fsx" / "converted" / "textures" / "SVBC_ORTHOPHOTO_SAT.png"
    base_bounds_path = PROJECT_ROOT / "assets" / "aeropuerto_svbc_fsx" / "converted" / "ortho_bounds.json"
    base_bounds = json.loads(base_bounds_path.read_text(encoding="utf-8")) if base_bounds_path.is_file() else svbc_cfg["ortho_bounds"]
    rgb = color_match_to_base_ortho(rgb, base_ortho_path, base_bounds, origin_lat, origin_lon)

    # Feather cosenoidal suave en los últimos FEATHER_M metros de cada borde
    xs = np.linspace(X_MIN, X_MAX, ORTHO_SIZE, dtype=np.float32)
    ys = np.linspace(Y_MAX, Y_MIN, ORTHO_SIZE, dtype=np.float32)
    dx = np.minimum(xs - X_MIN, X_MAX - xs)
    dy = np.minimum(ys - Y_MIN, Y_MAX - ys)
    wx = np.clip(dx / FEATHER_M, 0.0, 1.0)
    wy = np.clip(dy / FEATHER_M, 0.0, 1.0)
    # Suavizado cosenoidal 0.5*(1-cos(pi*t))
    wx = 0.5 * (1.0 - np.cos(np.pi * wx))
    wy = 0.5 * (1.0 - np.cos(np.pi * wy))
    alpha = np.clip(wy[:, None] * wx[None, :] * 255.0, 0.0, 255.0).astype(np.uint8)

    rgba = np.dstack([rgb, alpha])
    Image.fromarray(rgba, mode="RGBA").save(str(ortho_path), "PNG", optimize=True)

    # Miniatura de inspección rápida
    thumb = Image.fromarray(rgb, mode="RGB").resize((1024, 1024), Image.Resampling.LANCZOS)
    thumb.save("/tmp/m4_ortho_z18_thumb.png", "PNG")

    lat_n, lon_w = xy_to_latlon(X_MIN, Y_MAX, origin_lat, origin_lon)
    lat_s, lon_e = xy_to_latlon(X_MAX, Y_MIN, origin_lat, origin_lon)
    meta = {
        "zoom": ORTHO_ZOOM,
        "width_px": ORTHO_SIZE,
        "height_px": ORTHO_SIZE,
        "tiles_fetched": len(coords),
        "x_min_m": X_MIN,
        "x_max_m": X_MAX,
        "y_min_m": Y_MIN,
        "y_max_m": Y_MAX,
        "feather_m": FEATHER_M,
        "m_per_px_x": round((X_MAX - X_MIN) / ORTHO_SIZE, 4),
        "m_per_px_y": round((Y_MAX - Y_MIN) / ORTHO_SIZE, 4),
        "origin_lat": origin_lat,
        "origin_lon": origin_lon,
        "north_lat": lat_n,
        "south_lat": lat_s,
        "west_lon": lon_w,
        "east_lon": lon_e,
    }
    bounds_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] {ortho_path.name} ({ortho_path.stat().st_size / 1e6:.2f} MB, {meta['m_per_px_x']} m/px)")
    return ortho_path


def build_ortho_z19(out_dir: Path, z18_path: Path) -> Path:
    """Ortofoto núcleo IUAC z=19 (4096x4096 RGBA, ~0.15x0.21 m/px) con feather 55 m."""
    ortho_path = out_dir / "svbc_iuac_ortho_z19_4k.png"
    bounds_path = out_dir / "svbc_iuac_ortho_z19_bounds.json"
    if ortho_path.is_file() and ortho_path.stat().st_size > 1_000_000 and bounds_path.is_file():
        print(f"[SKIP] Ya existe {ortho_path.name}")
        return ortho_path

    z19_x0, z19_x1 = -240.0, 380.0
    z19_y0, z19_y1 = -440.0, 420.0
    z19_zoom = 19
    z19_feather = 55.0

    empalme = load_empalme()
    svbc_cfg = empalme["sistema_coordenadas_mapa_svbc"]
    origin_lat = float(svbc_cfg["origen"]["lat"])
    origin_lon = float(svbc_cfg["origen"]["lon"])

    n_tiles = 2.0 ** z19_zoom

    def latlon_to_px_global(lat: float, lon: float) -> tuple[float, float]:
        lr = math.radians(lat)
        gx = (lon + 180.0) / 360.0 * n_tiles * 256.0
        gy = (1.0 - math.asinh(math.tan(lr)) / math.pi) / 2.0 * n_tiles * 256.0
        return gx, gy

    pad = 10.0
    corners = [
        (z19_x0 - pad, z19_y0 - pad),
        (z19_x1 + pad, z19_y0 - pad),
        (z19_x1 + pad, z19_y1 + pad),
        (z19_x0 - pad, z19_y1 + pad),
    ]
    gpts = [latlon_to_px_global(*xy_to_latlon(x, y, origin_lat, origin_lon)) for x, y in corners]
    tx0 = int(min(p[0] for p in gpts) // 256)
    tx1 = int(max(p[0] for p in gpts) // 256)
    ty0 = int(min(p[1] for p in gpts) // 256)
    ty1 = int(max(p[1] for p in gpts) // 256)
    nx, ny = tx1 - tx0 + 1, ty1 - ty0 + 1
    print(f"[SAT] Descargando Google Satellite z={z19_zoom}: {nx}x{ny} = {nx * ny} teselas...", flush=True)

    mosaic = Image.new("RGB", (nx * 256, ny * 256))
    coords = [(tx, ty) for ty in range(ty0, ty1 + 1) for tx in range(tx0, tx1 + 1)]
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(fetch_google_tile, tx, ty, z19_zoom) for tx, ty in coords]
        for fut in concurrent.futures.as_completed(futs):
            tx, ty, tile_im = fut.result()
            mosaic.paste(tile_im, ((tx - tx0) * 256, (ty - ty0) * 256))
            done += 1
            if done % 30 == 0 or done == len(coords):
                print(f"  teselas z19: {done}/{len(coords)}", flush=True)

    def uv_to_mxy(u: float, v: float) -> tuple[float, float]:
        x_m = z19_x0 + (u / ORTHO_SIZE) * (z19_x1 - z19_x0)
        y_m = z19_y1 - (v / ORTHO_SIZE) * (z19_y1 - z19_y0)
        la, lo = xy_to_latlon(x_m, y_m, origin_lat, origin_lon)
        gx, gy = latlon_to_px_global(la, lo)
        return gx - tx0 * 256.0, gy - ty0 * 256.0

    p00 = uv_to_mxy(0.0, 0.0)
    p10 = uv_to_mxy(float(ORTHO_SIZE), 0.0)
    p01 = uv_to_mxy(0.0, float(ORTHO_SIZE))
    coeffs = (
        (p10[0] - p00[0]) / ORTHO_SIZE,
        (p01[0] - p00[0]) / ORTHO_SIZE,
        p00[0],
        (p10[1] - p00[1]) / ORTHO_SIZE,
        (p01[1] - p00[1]) / ORTHO_SIZE,
        p00[1],
    )
    ortho_im = mosaic.transform(
        (ORTHO_SIZE, ORTHO_SIZE),
        Image.Transform.AFFINE,
        coeffs,
        resample=Image.Resampling.BICUBIC,
    )
    rgb = np.asarray(ortho_im, dtype=np.float32)

    # Igualación cromática suave contra el parche correspondiente de z=18
    if z18_path.is_file():
        z18_im = Image.open(z18_path).convert("RGB")
        zw, zh = z18_im.size
        u0 = max(0, min(zw - 1, int(round((z19_x0 - X_MIN) / (X_MAX - X_MIN) * zw))))
        u1 = max(u0 + 1, min(zw, int(round((z19_x1 - X_MIN) / (X_MAX - X_MIN) * zw))))
        v0 = max(0, min(zh - 1, int(round((Y_MAX - z19_y1) / (Y_MAX - Y_MIN) * zh))))
        v1 = max(v0 + 1, min(zh, int(round((Y_MAX - z19_y0) / (Y_MAX - Y_MIN) * zh))))
        ref_small = np.asarray(z18_im.crop((u0, v0, u1, v1)).resize((512, 512), Image.Resampling.BILINEAR), dtype=np.float32)
        src_small = np.asarray(ortho_im.resize((512, 512), Image.Resampling.BILINEAR), dtype=np.float32)
        mask = np.zeros((512, 512), dtype=bool)
        b = 64
        mask[:b, :] = True
        mask[-b:, :] = True
        mask[:, :b] = True
        mask[:, -b:] = True
        out = rgb.copy()
        for c in range(3):
            mu_r = float(ref_small[:, :, c][mask].mean())
            sd_r = float(ref_small[:, :, c][mask].std()) + 1e-4
            mu_s = float(src_small[:, :, c][mask].mean())
            sd_s = float(src_small[:, :, c][mask].std()) + 1e-4
            gain = max(0.84, min(1.18, sd_r / sd_s))
            matched = (rgb[:, :, c] - mu_s) * gain + mu_r
            out[:, :, c] = rgb[:, :, c] * 0.25 + matched * 0.75
        rgb = np.clip(out, 0.0, 255.0)
    rgb_u8 = np.clip(rgb, 0.0, 255.0).astype(np.uint8)

    xs = np.linspace(z19_x0, z19_x1, ORTHO_SIZE, dtype=np.float32)
    ys = np.linspace(z19_y1, z19_y0, ORTHO_SIZE, dtype=np.float32)
    dx = np.minimum(xs - z19_x0, z19_x1 - xs)
    dy = np.minimum(ys - z19_y0, z19_y1 - ys)
    wx = 0.5 * (1.0 - np.cos(np.pi * np.clip(dx / z19_feather, 0.0, 1.0)))
    wy = 0.5 * (1.0 - np.cos(np.pi * np.clip(dy / z19_feather, 0.0, 1.0)))
    alpha = np.clip(wy[:, None] * wx[None, :] * 255.0, 0.0, 255.0).astype(np.uint8)

    rgba = np.dstack([rgb_u8, alpha])
    Image.fromarray(rgba, mode="RGBA").save(str(ortho_path), "PNG", optimize=True)
    Image.fromarray(rgb_u8, mode="RGB").resize((1024, 1024), Image.Resampling.LANCZOS).save("/tmp/m4_ortho_z19_thumb.png", "PNG")

    lat_n, lon_w = xy_to_latlon(z19_x0, z19_y1, origin_lat, origin_lon)
    lat_s, lon_e = xy_to_latlon(z19_x1, z19_y0, origin_lat, origin_lon)
    meta = {
        "zoom": z19_zoom,
        "width_px": ORTHO_SIZE,
        "height_px": ORTHO_SIZE,
        "tiles_fetched": len(coords),
        "x_min_m": z19_x0,
        "x_max_m": z19_x1,
        "y_min_m": z19_y0,
        "y_max_m": z19_y1,
        "feather_m": z19_feather,
        "m_per_px_x": round((z19_x1 - z19_x0) / ORTHO_SIZE, 4),
        "m_per_px_y": round((z19_y1 - z19_y0) / ORTHO_SIZE, 4),
        "origin_lat": origin_lat,
        "origin_lon": origin_lon,
        "north_lat": lat_n,
        "south_lat": lat_s,
        "west_lon": lon_w,
        "east_lon": lon_e,
    }
    bounds_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] {ortho_path.name} ({ortho_path.stat().st_size / 1e6:.2f} MB, {meta['m_per_px_x']}x{meta['m_per_px_y']} m/px)")
    return ortho_path


def build_touchdown_skid_marks(out_dir: Path) -> Path:
    out_path = out_dir / "touchdown_skid_marks.png"
    if out_path.is_file() and out_path.stat().st_size > 10_000:
        print(f"[SKIP] Ya existe {out_path.name}")
        return out_path

    w, h = 1024, 2048
    rng = np.random.default_rng(202604)
    u = np.linspace(-1.0, 1.0, w, dtype=np.float32)  # transversal
    v = np.linspace(0.0, 1.0, h, dtype=np.float32)   # longitudinal (0=inicio touchdown)

    # Perfil transversal: doble lóbulo de tren principal + ligera marca central de tren de nariz
    env_x = (
        np.exp(-((u - 0.19) / 0.19) ** 2)
        + np.exp(-((u + 0.19) / 0.19) ** 2)
        + 0.25 * np.exp(-(u / 0.08) ** 2)
    )
    env_x = np.clip(env_x, 0.0, 1.0)
    # Desvanecimiento suave hacia los bordes laterales
    edge_x = np.clip((1.0 - np.abs(u)) / 0.22, 0.0, 1.0)
    edge_x = 0.5 * (1.0 - np.cos(np.pi * edge_x))
    env_x *= edge_x

    # Perfil longitudinal: fuerte al inicio de la zona de toque, decae hacia el centro de pista
    ramp_in = np.clip(v / 0.12, 0.0, 1.0)
    ramp_in = 0.5 * (1.0 - np.cos(np.pi * ramp_in))
    ramp_out = np.clip((1.0 - v) / 0.45, 0.0, 1.0) ** 1.35
    env_y = ramp_in * ramp_out

    alpha = np.zeros((h, w), dtype=np.float32)
    # Base difusa acumulada
    alpha += 0.34 * env_y[:, None] * env_x[None, :]

    # 180 estrías individuales de neumáticos
    for _ in range(180):
        side = -1.0 if rng.random() < 0.5 else 1.0
        cx = side * rng.normal(0.20, 0.12)
        width = rng.uniform(0.004, 0.015)
        y0 = rng.uniform(0.01, 0.55)
        length = rng.uniform(0.08, 0.48)
        strength = rng.uniform(0.10, 0.32)
        col_prof = np.exp(-((u - cx) / width) ** 2)
        mask_y = np.clip((v - y0) / 0.03, 0.0, 1.0) * np.clip((y0 + length - v) / 0.16, 0.0, 1.0)
        alpha += strength * (mask_y[:, None] * col_prof[None, :])

    # Micro-ruido de desgaste
    noise = rng.normal(1.0, 0.12, (h // 4, w // 4)).astype(np.float32)
    noise_im = Image.fromarray(np.clip(noise * 128.0, 0, 255).astype(np.uint8)).resize((w, h), Image.Resampling.BILINEAR)
    noise_f = np.asarray(noise_im, dtype=np.float32) / 128.0
    alpha = np.clip(alpha * noise_f, 0.0, 0.72)

    # Color caucho aeronáutico oscuro (ligeramente cálido-grisáceo)
    rgb = np.zeros((h, w, 3), dtype=np.uint8)
    tone = rng.integers(14, 28, size=(h, w), dtype=np.uint8)
    rgb[:, :, 0] = tone
    rgb[:, :, 1] = tone
    rgb[:, :, 2] = np.clip(tone.astype(np.int16) + 2, 0, 255).astype(np.uint8)

    rgba = np.dstack([rgb, (alpha * 255.0).astype(np.uint8)])
    im = Image.fromarray(rgba, mode="RGBA").filter(ImageFilter.GaussianBlur(radius=0.8))
    im.save(str(out_path), "PNG", optimize=True)
    print(f"[OK] {out_path.name} ({out_path.stat().st_size / 1e3:.1f} KB)")
    return out_path


def _find_bold_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ]
    for p in candidates:
        if Path(p).is_file():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def build_runway_numbers(out_dir: Path) -> list[Path]:
    rng = np.random.default_rng(4242)
    paths: list[Path] = []
    for num in ("15", "33", "02", "20"):
        out_path = out_dir / f"rwy_num_{num}.png"
        if out_path.is_file() and out_path.stat().st_size > 2_000:
            print(f"[SKIP] Ya existe {out_path.name}")
            paths.append(out_path)
            continue

        sz = 512
        mask = Image.new("L", (sz, sz), 0)
        dr = ImageDraw.Draw(mask)
        font = _find_bold_font(340)
        bbox = dr.textbbox((0, 0), num, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        # Dibujar en lienzo temporal y estirar verticalmente (proporción ICAO alargada)
        tmp = Image.new("L", (tw + 40, th + 40), 0)
        tdr = ImageDraw.Draw(tmp)
        tdr.text((20 - bbox[0], 20 - bbox[1]), num, fill=255, font=font)
        stretched = tmp.resize((int(sz * 0.78), int(sz * 0.90)), Image.Resampling.LANCZOS)
        ox = (sz - stretched.width) // 2
        oy = (sz - stretched.height) // 2
        mask.paste(stretched, (ox, oy))

        m_arr = np.asarray(mask, dtype=np.float32) / 255.0
        # Desgaste sutil por rodadura longitudinal
        streak = rng.uniform(0.76, 1.0, (1, sz // 4)).astype(np.float32)
        streak = np.asarray(
            Image.fromarray((streak * 255).astype(np.uint8)).resize((sz, sz), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
        grit = rng.uniform(0.84, 1.0, (sz // 2, sz // 2)).astype(np.float32)
        grit = np.asarray(
            Image.fromarray((grit * 255).astype(np.uint8)).resize((sz, sz), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
        alpha = np.clip(m_arr * streak * grit * 238.0, 0.0, 255.0).astype(np.uint8)

        rgba = np.zeros((sz, sz, 4), dtype=np.uint8)
        rgba[:, :, 0] = 234
        rgba[:, :, 1] = 233
        rgba[:, :, 2] = 226
        rgba[:, :, 3] = alpha
        Image.fromarray(rgba, mode="RGBA").save(str(out_path), "PNG", optimize=True)
        print(f"[OK] {out_path.name} ({out_path.stat().st_size / 1e3:.1f} KB)")
        paths.append(out_path)
    return paths


def _find_regular_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    ]
    for p in candidates:
        if Path(p).is_file():
            return ImageFont.truetype(p, size=size)
    return _find_bold_font(size)


def _draw_star(dr: ImageDraw.ImageDraw, cx: float, cy: float, r_out: float, fill: tuple[int, ...]) -> None:
    r_in = r_out * 0.40
    pts = []
    for k in range(10):
        ang = -math.pi * 0.5 + k * math.pi / 5.0
        r = r_out if k % 2 == 0 else r_in
        pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
    dr.polygon(pts, fill=fill)


def _draw_vzla_tricolor(
    dr: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    alpha: int = 255,
    star_scale: float = 1.0,
) -> None:
    h = y1 - y0
    y_a = y0 + h // 3
    y_b = y0 + (2 * h) // 3
    dr.rectangle((x0, y0, x1, y_a), fill=(252, 209, 22, alpha))
    dr.rectangle((x0, y_a, x1, y_b), fill=(0, 56, 147, alpha))
    dr.rectangle((x0, y_b, x1, y1), fill=(206, 17, 38, alpha))
    # Arco de 8 estrellas blancas en franja azul
    cx = 0.5 * (x0 + x1)
    cy = y_a + (y_b - y_a) * 0.88
    rad = min((x1 - x0) * 0.24, (y_b - y_a) * 0.80)
    r_star = max(4.0, (y_b - y_a) * 0.145 * star_scale)
    for k in range(8):
        ang = math.radians(196.0 + k * (148.0 / 7.0))
        _draw_star(dr, cx + math.cos(ang) * rad, cy + math.sin(ang) * rad, r_star, (255, 255, 255, alpha))


def _draw_centered_text(
    dr: ImageDraw.ImageDraw,
    xy_box: tuple[int, int, int, int],
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: tuple[int, ...],
) -> None:
    bb = dr.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x0, y0, x1, y1 = xy_box
    x = x0 + (x1 - x0 - tw) * 0.5 - bb[0]
    y = y0 + (y1 - y0 - th) * 0.5 - bb[1]
    dr.text((x, y), text, fill=fill, font=font)


def _save_png(im: Image.Image, path: Path) -> Path:
    im.save(str(path), "PNG", optimize=True)
    print(f"[SIGN] {path.name} ({im.size[0]}x{im.size[1]}, {path.stat().st_size / 1024:.1f} KB)")
    return path


def generar_senaletica_svbc_2k(textures_dir: Path) -> list[Path]:
    """Genera señalética institucional 2K/1K fiel a fotos reales de SENIAT, Hangares 1 y Hangares 2 SVBC."""
    sdir = textures_dir / "signage"
    sdir.mkdir(parents=True, exist_ok=True)
    generated: list[Path] = []

    # 1. SENIAT logo placa institucional (2048x1024)
    im = Image.new("RGB", (2048, 1024), (247, 249, 252))
    dr = ImageDraw.Draw(im)
    dr.rectangle((22, 22, 2026, 1002), outline=(14, 42, 92), width=16)
    dr.rectangle((48, 48, 2000, 62), fill=(150, 22, 42))
    _draw_centered_text(dr, (80, 90, 1968, 185), "REPÚBLICA BOLIVARIANA DE VENEZUELA", _find_bold_font(62), (16, 40, 88))
    # Tricolor detrás de IAT (arco de estrellas limpio abajo a la derecha sin tapar 'A')
    _draw_vzla_tricolor(dr, 960, 215, 1935, 685, alpha=255, star_scale=1.0)
    dr.text((130, 232), "SEN", fill=(10, 42, 112), font=_find_bold_font(380))
    dr.text((1020, 232), "IAT", fill=(255, 255, 255), font=_find_bold_font(380), stroke_width=5, stroke_fill=(12, 34, 78))
    _draw_centered_text(
        dr, (80, 725, 1968, 810),
        "SERVICIO NACIONAL INTEGRADO DE ADMINISTRACIÓN ADUANERA Y TRIBUTARIA",
        _find_bold_font(42), (18, 42, 86),
    )
    _draw_centered_text(
        dr, (80, 825, 1968, 900),
        "ADUANA SUBALTERNA AÉREA DE BARCELONA  ·  RIF: G-20000303-0",
        _find_regular_font(38), (95, 28, 38),
    )
    dr.rectangle((48, 962, 2000, 976), fill=(14, 42, 92))
    generated.append(_save_png(im, sdir / "seniat_logo_2k.png"))

    # 2. SENIAT título lateral / superior SE (2048x512)
    im = Image.new("RGB", (2048, 512), (242, 244, 247))
    dr = ImageDraw.Draw(im)
    dr.rectangle((0, 0, 2048, 28), fill=(116, 18, 36))
    dr.rectangle((0, 484, 2048, 512), fill=(14, 42, 92))
    dr.rectangle((16, 44, 2032, 468), outline=(22, 48, 96), width=8)
    _draw_centered_text(dr, (60, 75, 1988, 265), "ADUANA SUBALTERNA AÉREA", _find_bold_font(112), (12, 36, 86))
    _draw_centered_text(dr, (60, 265, 1988, 385), "DE BARCELONA", _find_bold_font(112), (12, 36, 86))
    _draw_centered_text(dr, (60, 395, 1988, 456), "GERENCIA DE ADUANA PRINCIPAL DE GUANTA · PUERTO LA CRUZ  ·  SVBC", _find_bold_font(32), (118, 22, 38))
    generated.append(_save_png(im, sdir / "seniat_aduana_title_2k.png"))

    # 3. SENIAT gráfica curva sobre muro cortina (2048x640, RGBA transparente)
    im = Image.new("RGBA", (2048, 640), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    _draw_vzla_tricolor(dr, 980, 56, 1955, 428, alpha=245, star_scale=1.05)
    dr.text((115, 58), "SEN", fill=(255, 255, 255, 255), font=_find_bold_font(340), stroke_width=6, stroke_fill=(8, 28, 66, 205))
    dr.text((1045, 58), "IAT", fill=(255, 255, 255, 255), font=_find_bold_font(340), stroke_width=6, stroke_fill=(10, 28, 66, 215))
    dr.rounded_rectangle((78, 466, 1970, 592), radius=14, fill=(10, 30, 66, 185))
    _draw_centered_text(
        dr, (92, 476, 1956, 582),
        "ADUANA SUBALTERNA AÉREA DE BARCELONA",
        _find_bold_font(74), (255, 255, 255, 255),
    )
    generated.append(_save_png(im, sdir / "seniat_curved_banner_2k.png"))

    # 4. Bandera de Venezuela realista (1024x640, tela tejida + vainilla + ojales + costuras)
    import numpy as np
    im = Image.new("RGBA", (1024, 640), (228, 224, 212, 255))
    dr = ImageDraw.Draw(im)
    # Vainilla de lona blanca/crema en el borde del asta (x=0..34)
    dr.rectangle((0, 0, 34, 640), fill=(224, 220, 208, 255))
    # Tricolor con ligera naturalidad textil (comienza en x=34)
    _draw_vzla_tricolor(dr, 34, 0, 1024, 640, alpha=255, star_scale=1.18)
    # Doble costura vertical en la vainilla
    for sx in (29, 32):
        for sy in range(4, 636, 12):
            dr.line((sx, sy, sx, min(sy + 6, 636)), fill=(165, 160, 146, 255), width=1)
    # Costuras horizontales entre franjas (amarillo/azul y azul/rojo)
    for y_join in (213, 427):
        for sx in range(38, 1018, 14):
            dr.line((sx, y_join, min(sx + 8, 1018), y_join), fill=(40, 38, 36, 70), width=1)
    # Dobladillo con costura perimetral (10 px hacia adentro)
    for sx in range(42, 1014, 12):
        dr.line((sx, 10, min(sx + 6, 1014), 10), fill=(55, 48, 20, 80), width=1)
        dr.line((sx, 630, min(sx + 6, 1014), 630), fill=(90, 16, 24, 85), width=1)
    for sy in range(10, 630, 12):
        dr.line((1014, sy, 1014, min(sy + 6, 630)), fill=(42, 36, 36, 75), width=1)
    # Dos ojales metálicos de bronce en la vainilla
    for gy in (36, 604):
        dr.ellipse((17 - 12, gy - 12, 17 + 12, gy + 12), fill=(158, 126, 62, 255), outline=(92, 70, 30, 255), width=2)
        dr.ellipse((17 - 6, gy - 6, 17 + 6, gy + 6), fill=(32, 30, 28, 255))
    # Grano de tejido sarga/lona + leve desgaste solar (determinístico)
    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
    rng_f = np.random.default_rng(202612)
    yy, xx = np.mgrid[0:640, 0:1024]
    weave = (np.sin(xx * (math.pi / 2.0)) * 0.5 + np.sin(yy * (math.pi / 2.0)) * 0.5) * 4.5
    twill = np.sin((xx + yy) * (math.pi / 3.0)) * 2.2
    grain = rng_f.normal(0.0, 3.2, size=(640, 1024))
    # Leve oscurecimiento en bordes (dobladillo/suciedad ambiental) y atenuación de tinte
    edge_x = np.clip((xx - 920.0) / 104.0, 0.0, 1.0) * 14.0
    edge_y = np.clip((np.minimum(yy, 639 - yy) - 0.0) / 28.0, 0.0, 1.0)
    hem_shade = (1.0 - edge_y) * 12.0
    delta = weave + twill + grain - edge_x - hem_shade
    arr = np.clip(arr * 0.94 + delta[:, :, None], 0.0, 255.0).astype(np.uint8)
    generated.append(_save_png(Image.fromarray(arr, mode="RGB"), sdir / "bandera_venezuela_1k.png"))

    # 5. Avior Airlines Hangar #2 (2048x1024)
    im = Image.new("RGB", (2048, 1024), (248, 249, 251))
    dr = ImageDraw.Draw(im)
    dr.rectangle((0, 0, 2048, 44), fill=(196, 22, 34))
    dr.rectangle((0, 960, 2048, 1024), fill=(36, 40, 48))
    dr.polygon([(1420, 180), (1920, 110), (1860, 230), (1380, 270)], fill=(196, 22, 34))
    dr.polygon([(1460, 305), (1880, 255), (1830, 325), (1430, 355)], fill=(54, 58, 66))
    _draw_centered_text(dr, (80, 100, 1520, 500), "Avior", _find_bold_font(360), (196, 22, 34))
    _draw_centered_text(dr, (180, 470, 1860, 725), "Airlines", _find_bold_font(210), (48, 52, 60))
    dr.rectangle((140, 755, 1908, 767), fill=(196, 22, 34))
    _draw_centered_text(
        dr, (100, 790, 1948, 875),
        "BASE DE MANTENIMIENTO  ·  OMAC  ·  HANGAR #2",
        _find_bold_font(56), (26, 32, 42),
    )
    _draw_centered_text(dr, (100, 882, 1948, 945), "RIF: J-30209784-3  ·  BARCELONA (SVBC)", _find_regular_font(42), (76, 80, 88))
    generated.append(_save_png(im, sdir / "logo_avior_2k.png"))

    # 6. ISCAR / Amerijet Banner Hangar #3 (2048x768)
    im = Image.new("RGB", (2048, 768), (234, 238, 244))
    dr = ImageDraw.Draw(im)
    dr.polygon([(0, 0), (1040, 0), (960, 768), (0, 768)], fill=(22, 58, 118))
    dr.polygon([(980, 0), (1065, 0), (985, 768), (900, 768)], fill=(202, 34, 38))
    dr.polygon([(1065, 0), (1105, 0), (1025, 768), (985, 768)], fill=(255, 255, 255))
    dr.rectangle((0, 625, 2048, 768), fill=(18, 30, 52))
    _draw_centered_text(dr, (40, 110, 920, 390), "ISCAR", _find_bold_font(225), (255, 255, 255))
    _draw_centered_text(dr, (40, 380, 920, 515), "GROUND SERVICES C.A.", _find_bold_font(62), (250, 210, 90))
    _draw_centered_text(dr, (1090, 120, 2000, 350), "Amerijet", _find_bold_font(172), (18, 56, 122))
    _draw_centered_text(dr, (1090, 340, 2000, 445), "INTERNATIONAL INC.", _find_bold_font(60), (202, 34, 38))
    _draw_centered_text(dr, (1090, 445, 2000, 520), "CARGO AIRLINE", _find_regular_font(44), (60, 68, 82))
    _draw_centered_text(
        dr, (40, 645, 2008, 748),
        "ZONA DE CARGA  ·  HANGAR #3  ·  AEROPUERTO SVBC BARCELONA",
        _find_bold_font(54), (240, 244, 250),
    )
    generated.append(_save_png(im, sdir / "iscar_amerijet_banner_2k.png"))

    # 7. ISCAR Cargo Wall (2048x1024)
    im = Image.new("RGB", (2048, 1024), (176, 182, 190))
    dr = ImageDraw.Draw(im)
    # Juntas sutiles de paneles metálicos
    for x in range(0, 2048, 128):
        dr.line((x, 0, x, 1024), fill=(154, 160, 168), width=3)
    dr.rectangle((0, 0, 2048, 92), fill=(26, 62, 118))
    dr.rectangle((0, 310, 2048, 395), fill=(22, 62, 124))
    dr.rectangle((0, 395, 2048, 445), fill=(202, 34, 38))
    dr.rectangle((0, 445, 2048, 470), fill=(242, 244, 248))
    _draw_centered_text(
        dr, (60, 145, 1988, 290),
        "ALMACENES GENERALES DE DEPÓSITO ISCAR, C.A.",
        _find_bold_font(68), (18, 38, 78),
    )
    _draw_centered_text(
        dr, (60, 520, 1988, 650),
        "ZONA DE CARGA INTERNACIONAL",
        _find_bold_font(86), (26, 44, 78),
    )
    _draw_centered_text(
        dr, (60, 670, 1988, 770),
        "HANGAR #3  ·  MANEJO DE CARGA Y RAMPAS 24H",
        _find_bold_font(54), (48, 56, 68),
    )
    dr.rectangle((0, 920, 2048, 1024), fill=(62, 68, 76))
    generated.append(_save_png(im, sdir / "iscar_cargo_wall_2k.png"))

    # 8. Rutaca Airlines Hangar #4 (2048x512)
    im = Image.new("RGB", (2048, 512), (16, 44, 98))
    dr = ImageDraw.Draw(im)
    dr.rectangle((0, 0, 2048, 34), fill=(245, 192, 18))
    dr.rectangle((0, 434, 2048, 512), fill=(245, 192, 18))
    dr.polygon([(0, 434), (420, 0), (500, 0), (80, 434)], fill=(26, 68, 138))
    _draw_centered_text(dr, (100, 68, 1948, 275), "RUTACA AIRLINES", _find_bold_font(168), (255, 255, 255))
    _draw_centered_text(dr, (100, 285, 1948, 405), "CARGA Y MANTENIMIENTO  ·  HANGAR #4", _find_bold_font(62), (252, 214, 70))
    _draw_centered_text(dr, (100, 442, 1948, 504), "AEROPUERTO INTERNACIONAL G/D JOSÉ ANTONIO ANZOÁTEGUI · SVBC", _find_bold_font(34), (16, 36, 78))
    generated.append(_save_png(im, sdir / "rutaca_hangar4_2k.png"))

    # 9. Carteles corporativos de HANAGARES_1 (1536x320)
    h1_specs = [
        ("sign_h1_aviatechs.png", (245, 247, 250), (14, 42, 92), (242, 190, 20), "AVIATECH'S, C.A.", "SERVICIOS TÉCNICOS AERONÁUTICOS · OMAC-N 485", "triangle"),
        ("sign_h1_sundance.png", (16, 38, 76), (255, 255, 255), (235, 188, 52), "SUNDANCE AIR VENEZUELA", "OPERACIONES Y MANTENIMIENTO · SVBC", "wing"),
        ("sign_h1_pdvsa.png", (184, 20, 28), (255, 255, 255), (245, 245, 245), "PDVSA AVIACIÓN", "BASE OPERACIONAL ORIENTE · BARCELONA", "bar"),
        ("sign_h1_avior_reg.png", (246, 247, 250), (190, 22, 34), (44, 48, 56), "AVIOR REGIONAL", "MANTENIMIENTO DE LÍNEA · OMAC · SVBC", "wing"),
        ("sign_h1_fbo.png", (16, 62, 82), (255, 255, 255), (178, 202, 214), "FBO EJECUTIVO SVBC", "SERVICIOS EJECUTIVOS · RAMPA VIP · 24H", "wing"),
        ("sign_h1_aeroejecutivos.png", (18, 48, 108), (255, 255, 255), (238, 194, 58), "AEROEJECUTIVOS DE ORIENTE", "CHARTER & RESGUARDO DE AERONAVES", "wing"),
        ("sign_h1_aeroclub.png", (22, 86, 52), (255, 255, 255), (244, 204, 62), "AEROCLUB BARCELONA", "CENTRO DE INSTRUCCIÓN AERONÁUTICA · CIA", "triangle"),
        ("sign_h1_tas.png", (14, 34, 66), (255, 255, 255), (68, 182, 232), "TAS AVIATION HANDLING", "GROUND HANDLING & FBO SUPPORT · SVBC", "bar"),
        ("sign_h1_helisur.png", (20, 44, 82), (255, 255, 255), (242, 118, 24), "HELISUR ORIENTE", "OPERACIONES HELICÓPTEROS & OFFSHORE", "triangle"),
        ("sign_h1_baer.png", (16, 56, 156), (255, 255, 255), (252, 216, 78), "BAER · BOLIVARIANA DE AEROPUERTOS", "PLATAFORMA AVIACIÓN GENERAL · BLA / SVBC", "bar"),
        ("sign_h1_saa.png", (28, 52, 74), (255, 255, 255), (104, 190, 128), "SERVICIOS AÉREOS ANZOÁTEGUI", "MANTENIMIENTO Y SUMINISTRO AERONÁUTICO", "wing"),
        ("sign_h1_inac.png", (245, 247, 250), (14, 52, 112), (204, 28, 36), "INAC · INSPECCIÓN AERONÁUTICA", "OFICINA TÉCNICA ORIENTE · SVBC", "bar"),
    ]
    for fn, bg, fg, acc, title, sub, icon in h1_specs:
        im = Image.new("RGB", (1536, 320), bg)
        dr = ImageDraw.Draw(im)
        dr.rectangle((0, 0, 1536, 22), fill=acc)
        dr.rectangle((0, 298, 1536, 320), fill=acc)
        dr.rectangle((12, 34, 1524, 286), outline=acc, width=4)
        # Emblema geométrico simple a la izquierda
        if icon == "triangle":
            dr.polygon([(52, 232), (122, 78), (192, 232)], outline=acc, width=10)
            dr.polygon([(88, 212), (122, 134), (156, 212)], fill=acc)
        elif icon == "wing":
            dr.polygon([(46, 190), (196, 112), (178, 156), (62, 224)], fill=acc)
            dr.polygon([(70, 228), (198, 168), (186, 202), (82, 244)], fill=fg)
        else:
            dr.rectangle((56, 76, 98, 244), fill=acc)
            dr.rectangle((116, 108, 150, 244), fill=fg)
            dr.rectangle((164, 140, 188, 244), fill=acc)
        _draw_centered_text(dr, (218, 48, 1498, 198), title, _find_bold_font(68 if len(title) < 28 else 54), fg)
        _draw_centered_text(dr, (218, 196, 1498, 276), sub, _find_bold_font(34), acc if bg != (245, 247, 250) and bg != (246, 247, 250) else (56, 62, 74))
        generated.append(_save_png(im, sdir / fn))

    # 10. Franjas de seguridad amarillo/negro para columnas HANAGARES_1 (512x512)
    im = Image.new("RGB", (512, 512), (240, 194, 18))
    dr = ImageDraw.Draw(im)
    step = 96
    for offset in range(-512, 1024, step):
        dr.polygon([(offset, 0), (offset + step // 2, 0), (offset + step // 2 - 512, 512), (offset - 512, 512)], fill=(22, 24, 28))
    generated.append(_save_png(im, sdir / "sign_h1_hazard_stripes.png"))

    print(f"[SIGN] Total generadas en {sdir}: {len(generated)} texturas")
    return generated


def main() -> None:
    paths = module_paths("M4", ensure_dirs=True)
    out_dir = paths["textures_dir"]
    print(f"[M4 ASSETS] Directorio salida: {out_dir}")
    z18_p = build_ortho_z18(out_dir)
    build_ortho_z19(out_dir, z18_p)
    build_touchdown_skid_marks(out_dir)
    build_runway_numbers(out_dir)
    generar_senaletica_svbc_2k(out_dir)
    print("[M4 ASSETS] Generación completada.")


if __name__ == "__main__":
    main()
