#!/usr/bin/env python3
"""
scripts/realismo/analizar_bosque_norte_satelital.py

Analiza satelitalmente (Google Satellite z=16 y z=15, calibrado ENU WGS84 SVBC)
la cobertura arborea real al Norte del aeropuerto SVBC (Barcelona, Venezuela):
  - Canal de Alivio (ambas riberas, excluyendo cauce y lagunas de oxidacion NO)
  - Bosque de galeria y meandros gigantes del Rio Neveri (corredor Norte 4+ km)
  - Cerro arbolado urbano Norte, bosque exterior NO y estribaciones arboladas NE
  - Setos y bermas cercanas al Norte de Hangares Norte, Av. Paparoni y cabecera 20

Genera candidatos estratificados (hex-grid con jitter) y tintes `canopy_tint`
lineales calibrados para AgX en:
  escenas/assets/entorno_50km/bosque_norte_satelital_candidates.npz

Ejecutar con Python del sistema (requiere numpy, Pillow).
"""
from __future__ import annotations

import concurrent.futures
import json
import math
import urllib.request
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SAT_DIR = REPO_ROOT / "escenas" / "assets" / "entorno_50km" / "sat_norte_svbc"
OUT_NPZ = REPO_ROOT / "escenas" / "assets" / "entorno_50km" / "bosque_norte_satelital_candidates.npz"
OUT_META = REPO_ROOT / "escenas" / "assets" / "entorno_50km" / "bosque_norte_satelital_meta.json"

ORIGIN_LAT = 10.107926
ORIGIN_LON = -64.685611
WGS84_A = 6378137.0
WGS84_E2 = 0.00669437999014
_PHI0 = math.radians(ORIGIN_LAT)
_S0 = math.sin(_PHI0)
_RN = WGS84_A / math.sqrt(1.0 - WGS84_E2 * _S0 * _S0)
_RM = WGS84_A * (1.0 - WGS84_E2) / ((1.0 - WGS84_E2 * _S0 * _S0) ** 1.5)
_COS0 = math.cos(_PHI0)

Z15_BOUNDS = (-4000.0, 4500.0, -500.0, 7000.0)
Z16_BOUNDS = (-2600.0, 2400.0, 0.0, 3200.0)


def _xy_to_ll(x: float, y: float) -> tuple[float, float]:
    return (ORIGIN_LAT + math.degrees(y / _RM), ORIGIN_LON + math.degrees(x / (_RN * _COS0)))


def _ll_to_tile_f(lat: float, lon: float, z: int) -> tuple[float, float]:
    n = 2.0 ** z
    tx = (lon + 180.0) / 360.0 * n
    lr = math.radians(lat)
    ty = (1.0 - math.log(math.tan(lr) + 1.0 / math.cos(lr)) / math.pi) / 2.0 * n
    return tx, ty


def _download_mosaic_if_missing(bounds: tuple[float, float, float, float], z: int, out_path: Path) -> Path:
    if out_path.is_file() and out_path.stat().st_size > 50_000:
        return out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    x0, x1, y0, y1 = bounds
    lat_s, lon_w = _xy_to_ll(x0, y0)
    lat_n, lon_e = _xy_to_ll(x1, y1)
    tx0_f, ty0_f = _ll_to_tile_f(lat_n, lon_w, z)
    tx1_f, ty1_f = _ll_to_tile_f(lat_s, lon_e, z)
    ix0, ix1 = int(math.floor(tx0_f)), int(math.floor(tx1_f))
    iy0, iy1 = int(math.floor(ty0_f)), int(math.floor(ty1_f))
    tasks = [(z, tx, ty) for ty in range(iy0, iy1 + 1) for tx in range(ix0, ix1 + 1)]

    def fetch(args: tuple[int, int, int]) -> tuple[int, int, Image.Image]:
        zz, tx, ty = args
        url = f"https://mt1.google.com/vt/lyrs=s&x={tx}&y={ty}&z={zz}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return tx, ty, Image.open(BytesIO(resp.read())).convert("RGB")

    canvas = Image.new("RGB", ((ix1 - ix0 + 1) * 256, (iy1 - iy0 + 1) * 256))
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for tx, ty, tile in ex.map(fetch, tasks):
            canvas.paste(tile, ((tx - ix0) * 256, (ty - iy0) * 256))

    c_l = int(round((tx0_f - ix0) * 256))
    c_t = int(round((ty0_f - iy0) * 256))
    c_r = int(round((tx1_f - ix0) * 256))
    c_b = int(round((ty1_f - iy0) * 256))
    canvas.crop((c_l, c_t, c_r, c_b)).save(out_path)
    return out_path


def _srgb_to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, np.power(np.clip((c + 0.055) / 1.055, 0.0, 1.0), 2.4)).astype(np.float32)


def classify_canopy_v3(arr_u8: np.ndarray, bounds: tuple[float, float, float, float]) -> tuple[np.ndarray, np.ndarray]:
    """Devuelve (canopy_mask[H,W], water_mask[H,W]) calibrado contra bruma costera tropical."""
    rgb = arr_u8.astype(np.float32) / 255.0
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    g_r = g - r
    b_g = b - g

    lp = np.pad(lum, 1, mode="edge")
    m1 = np.zeros_like(lum)
    m2 = np.zeros_like(lum)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            sl = lp[1 + dy : 1 + dy + lum.shape[0], 1 + dx : 1 + dx + lum.shape[1]]
            m1 += sl
            m2 += sl * sl
    m1 /= 9.0
    std_l = np.sqrt(np.maximum(0.0, m2 / 9.0 - m1 * m1))

    is_water = (
        (b_g > 0.024)
        | ((b_g > 0.008) & (std_l < 0.015) & (lum < 0.22))
        | ((lum < 0.14) & (std_l < 0.009))
    )
    is_algae = (lum > 0.36) & (g_r > 0.02) & (std_l < 0.035)

    forest = (
        (lum >= 0.06) & (lum <= 0.345)
        & (g_r >= 0.004)
        & (b_g <= 0.022)
        & (~is_water)
        & (~is_algae)
    )
    lush = (
        (lum > 0.345) & (lum <= 0.41)
        & (g_r >= 0.024)
        & (g - b >= 0.018)
        & (std_l >= 0.016)
        & (~is_water)
        & (~is_algae)
    )
    m = forest | lush

    def maj3(bm: np.ndarray, thr: int) -> np.ndarray:
        p = np.pad(bm.astype(np.int32), 1, mode="constant")
        cnt = np.zeros(bm.shape, dtype=np.int32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                cnt += p[1 + dy : 1 + dy + bm.shape[0], 1 + dx : 1 + dx + bm.shape[1]]
        return cnt >= thr

    m = m & maj3(m, 4)
    m = maj3(m, 5)

    h, w = arr_u8.shape[:2]
    x0, x1, y0, y1 = bounds
    xs = x0 + (np.arange(w, dtype=np.float32) + 0.5) / w * (x1 - x0)
    ys = y1 - (np.arange(h, dtype=np.float32) + 0.5) / h * (y1 - y0)
    xx, yy = np.meshgrid(xs, ys)

    # Costa Caribe al Oeste (estricta)
    coast_x = np.interp(
        yy,
        [-500, 1500, 2700, 4500, 6200, 7000],
        [-4500, -3950, -3350, -2850, -2100, -1850],
    )
    m &= (xx > coast_x)
    # Exclusion explicita de las 2 lagunas de oxidacion NW dentro del perimetro del aeropuerto
    in_pond1 = (xx >= -1560) & (xx <= -1200) & (yy >= 1650) & (yy <= 2000)
    in_pond2 = (xx >= -1390) & (xx <= -1160) & (yy >= 1430) & (yy <= 1630)
    # Exclusion estuario Norte (agua/boca Rio Neveri > Y=6200)
    in_estuary = (yy > 6200) & (xx > -2100) & (xx < -950) & (std_l < 0.025)
    m &= (~in_pond1) & (~in_pond2) & (~in_estuary) & (yy <= 6750.0)
    return m, is_water


def jittered_hex_grid(
    x0: float, x1: float, y0: float, y1: float,
    spacing: float, jitter: float, rng: np.random.Generator,
) -> np.ndarray:
    dy = spacing * math.sqrt(3.0) * 0.5
    ys = np.arange(y0, y1, dy, dtype=np.float32)
    xs_base = np.arange(x0, x1, spacing, dtype=np.float32)
    rows = []
    for ri, yv in enumerate(ys):
        off = 0.5 * spacing if (ri % 2 == 1) else 0.0
        xr = xs_base + off
        yr = np.full_like(xr, yv)
        rows.append(np.column_stack([xr, yr]))
    if not rows:
        return np.zeros((0, 2), dtype=np.float32)
    pts = np.vstack(rows)
    pts[:, 0] += rng.uniform(-jitter, jitter, size=len(pts)).astype(np.float32)
    pts[:, 1] += rng.uniform(-jitter, jitter, size=len(pts)).astype(np.float32)
    return pts


def sample_candidates(
    xy: np.ndarray,
    arr_u8: np.ndarray,
    canopy_mask: np.ndarray,
    water_mask: np.ndarray,
    bounds: tuple[float, float, float, float],
) -> tuple[np.ndarray, np.ndarray]:
    if len(xy) == 0:
        return np.zeros((0, 2), dtype=np.float32), np.zeros((0, 3), dtype=np.float32)
    x0, x1, y0, y1 = bounds
    h, w = arr_u8.shape[:2]
    u = (xy[:, 0] - x0) / (x1 - x0)
    v = (y1 - xy[:, 1]) / (y1 - y0)  # image row 0 = North (y1)
    valid = (u >= 0.002) & (u <= 0.998) & (v >= 0.002) & (v <= 0.998)
    idx = np.flatnonzero(valid)
    if len(idx) == 0:
        return np.zeros((0, 2), dtype=np.float32), np.zeros((0, 3), dtype=np.float32)

    cx = np.clip((u[idx] * (w - 1)).astype(np.int32), 1, w - 2)
    cy = np.clip((v[idx] * (h - 1)).astype(np.int32), 1, h - 2)

    canopy_hits = np.zeros(len(idx), dtype=np.int32)
    water_hits = np.zeros(len(idx), dtype=np.int32)
    sum_rgb = np.zeros((len(idx), 3), dtype=np.float32)
    rgb_f = arr_u8.astype(np.float32) / 255.0

    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            canopy_hits += canopy_mask[cy + dy, cx + dx].astype(np.int32)
            water_hits += water_mask[cy + dy, cx + dx].astype(np.int32)
            sum_rgb += rgb_f[cy + dy, cx + dx]

    passed = (canopy_hits >= 5) & (water_hits == 0)
    sel_xy = xy[idx[passed]].astype(np.float32)
    mean_rgb = (sum_rgb[passed] / 9.0) if passed.any() else np.zeros((0, 3), dtype=np.float32)

    lin = _srgb_to_linear(np.clip(mean_rgb, 0.0, 1.0))
    if len(lin) > 0:
        luma = np.maximum(0.2126 * lin[:, 0] + 0.7152 * lin[:, 1] + 0.0722 * lin[:, 2], 1e-4)
        target_luma = np.clip(luma * 1.25, 0.045, 0.145)
        lin = lin * (target_luma / luma)[:, None]
        # Sesgo verde oliva/esmeralda natural para evitar negros empastados bajo AgX
        lin[:, 1] = np.clip(lin[:, 1] * 1.15, 0.032, 0.20)
        lin[:, 0] = np.clip(lin[:, 0] * 0.90, 0.015, 0.14)
        lin[:, 2] = np.clip(lin[:, 2] * 0.74, 0.008, 0.068)

    return sel_xy, lin.astype(np.float32)


def main() -> int:
    p15 = _download_mosaic_if_missing(Z15_BOUNDS, 15, SAT_DIR / "google_north_z15_raw.png")
    p16 = _download_mosaic_if_missing(Z16_BOUNDS, 16, SAT_DIR / "google_north_z16_raw.png")

    arr16 = np.asarray(Image.open(p16).convert("RGB"))
    arr15 = np.asarray(Image.open(p15).convert("RGB"))

    mask16, water16 = classify_canopy_v3(arr16, Z16_BOUNDS)
    mask15, water15 = classify_canopy_v3(arr15, Z15_BOUNDS)

    rng = np.random.default_rng(20261228)

    # Tier 1: Cercano al aeropuerto Norte (Hangares Norte, Av. Paparoni, cabecera 20, ribera Sur Canal)
    grid_near = jittered_hex_grid(-1800.0, 800.0, 150.0, 1680.0, spacing=12.5, jitter=4.0, rng=rng)
    near_xy, near_tint = sample_candidates(grid_near, arr16, mask16, water16, Z16_BOUNDS)

    # Tier 2A: z16 Meandros del Rio Neveri, Canal de Alivio ribera Norte y bosque NO
    grid_far_a = jittered_hex_grid(-2600.0, 2400.0, 200.0, 3200.0, spacing=15.5, jitter=5.2, rng=rng)
    far_a_xy, far_a_tint = sample_candidates(grid_far_a, arr16, mask16, water16, Z16_BOUNDS)

    # Tier 2B: z15 estrictamente fuera de z16 (mas Y > 3180)
    grid_b1 = jittered_hex_grid(-3800.0, 4500.0, 1200.0, 4600.0, spacing=22.0, jitter=7.0, rng=rng)
    grid_b2 = jittered_hex_grid(-3800.0, 4500.0, 4600.0, 6750.0, spacing=30.0, jitter=9.6, rng=rng)
    grid_far_b = np.vstack([grid_b1, grid_b2])
    in_z16 = (
        (grid_far_b[:, 0] >= Z16_BOUNDS[0] + 10.0)
        & (grid_far_b[:, 0] <= Z16_BOUNDS[1] - 10.0)
        & (grid_far_b[:, 1] >= Z16_BOUNDS[2] + 10.0)
        & (grid_far_b[:, 1] <= 3180.0)
    )
    grid_far_b = grid_far_b[~in_z16]
    far_b_xy, far_b_tint = sample_candidates(grid_far_b, arr15, mask15, water15, Z15_BOUNDS)

    # Guardar NPZ + JSON resumen
    OUT_NPZ.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        str(OUT_NPZ),
        near_xy=near_xy,
        near_tint=near_tint,
        far_a_xy=far_a_xy,
        far_a_tint=far_a_tint,
        far_b_xy=far_b_xy,
        far_b_tint=far_b_tint,
        z15_bounds=np.asarray(Z15_BOUNDS, dtype=np.float32),
        z16_bounds=np.asarray(Z16_BOUNDS, dtype=np.float32),
    )

    meta = {
        "z15_file": str(p15),
        "z16_file": str(p16),
        "z15_shape": list(arr15.shape[:2]),
        "z16_shape": list(arr16.shape[:2]),
        "z15_canopy_pct": round(100.0 * float(mask15.mean()), 2),
        "z16_canopy_pct": round(100.0 * float(mask16.mean()), 2),
        "near_candidates": int(len(near_xy)),
        "far_a_candidates": int(len(far_a_xy)),
        "far_b_candidates": int(len(far_b_xy)),
        "total_candidates": int(len(near_xy) + len(far_a_xy) + len(far_b_xy)),
        "npz_path": str(OUT_NPZ),
        "npz_bytes": int(OUT_NPZ.stat().st_size),
    }
    OUT_META.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print("[ANALISIS_NORTE_DONE]", json.dumps(meta, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
