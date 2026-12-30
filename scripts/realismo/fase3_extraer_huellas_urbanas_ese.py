#!/usr/bin/env python3
"""
scripts/realismo/fase3_extraer_huellas_urbanas_ese.py

Fase 3A — Descarga streaming Microsoft Global ML Building Footprints
(quadkey=032320102, 15.3 MB, 2,560 huellas A1 / 24,760 en A2) + fusion OSM
(IoU < 0.25), inferencia deterministica de alturas (properties.height == -1.0
en MS ML), OBB por PCA, muestreo de roof_tint desde B1/B2 y exportacion a
escenas/assets/entorno_50km/ciudad_ese_instancias_v9.npz.

Uso:
  python scripts/realismo/fase3_extraer_huellas_urbanas_ese.py \
    --report-json renders/trabajo/00_realismo_qa/entorno_ese_l9/fase3a_huellas_report.json
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.geo import enu_to_wgs84, wgs84_to_enu_2d  # noqa: E402

CACHE_DIR = REPO_ROOT / "escenas" / "assets" / "entorno_50km"
MS_CACHE = CACHE_DIR / "ms_ml_a2_cache.geojsonl"
OSM_BLD_CACHE = CACHE_DIR / "osm_buildings_a2_cache.json"
OUT_NPZ = CACHE_DIR / "ciudad_ese_instancias_v9.npz"
HERO_JSON = CACHE_DIR / "ciudad_ese_hero_polys.json"

QA_V72_DIR = REPO_ROOT / "renders" / "trabajo" / "00_realismo_qa" / "auditoria_zona_recortada_v7_2"
B1_SAT = QA_V72_DIR / "B1_satelite_google_2km_z17.png"
B2_SAT = QA_V72_DIR / "B2_satelite_google_8km_z15.png"

A1_BOUNDS = (150.0, 2150.0, -1450.0, 550.0)
A2_BOUNDS = (0.0, 8000.0, -5500.0, 2500.0)

MS_URL = (
    "https://minedbuildings.z5.web.core.windows.net/global-buildings/2026-02-03/"
    "global-buildings.geojsonl/RegionName=Venezuela/quadkey=032320102/"
    "part-00109-4feead82-d499-422b-94cb-c036c212127a.c000.csv.gz"
)
OVERPASS_MIRRORS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
)


def _poly_area(pts: np.ndarray) -> float:
    x, y = pts[:, 0], pts[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def poly_obb_pca(pts_xy: np.ndarray) -> tuple[float, float, float, float, float]:
    mean = pts_xy.mean(axis=0)
    centered = pts_xy - mean
    cov = np.cov(centered.T)
    eigvals, eigvecs = np.linalg.eigh(cov)
    major = eigvecs[:, np.argmax(eigvals)]
    minor = np.array([-major[1], major[0]], dtype=np.float64)
    u = centered @ major
    v = centered @ minor
    umin, umax = float(u.min()), float(u.max())
    vmin, vmax = float(v.min()), float(v.max())
    c_local = 0.5 * (umin + umax) * major + 0.5 * (vmin + vmax) * minor
    cx, cy = float(mean[0] + c_local[0]), float(mean[1] + c_local[1])
    length = max(2.5, umax - umin)
    width = max(2.5, vmax - vmin)
    rot_z = math.atan2(float(major[1]), float(major[0]))
    return cx, cy, width, length, rot_z


def fetch_ms_ml_a2() -> list[dict[str, Any]]:
    if MS_CACHE.is_file() and MS_CACHE.stat().st_size > 100_000:
        return [json.loads(line) for line in MS_CACHE.open("r", encoding="utf-8")]
    x0, x1, y0, y1 = A2_BOUNDS
    out: list[dict[str, Any]] = []
    print(f"[MS_ML] Streaming {MS_URL} ...", flush=True)
    req = urllib.request.Request(MS_URL, headers={"User-Agent": "IUAC-Build/2.0"})
    with urllib.request.urlopen(req, timeout=180) as resp, gzip.GzipFile(fileobj=resp) as gz:
        total = 0
        for raw in gz:
            total += 1
            feat = json.loads(raw)
            geom = feat.get("geometry") or {}
            if geom.get("type") != "Polygon":
                continue
            ring = geom["coordinates"][0]
            if len(ring) < 4:
                continue
            lon_c = sum(p[0] for p in ring[:-1]) / (len(ring) - 1)
            lat_c = sum(p[1] for p in ring[:-1]) / (len(ring) - 1)
            if not (10.055 <= lat_c <= 10.135 and -64.690 <= lon_c <= -64.608):
                continue
            pts = np.array([wgs84_to_enu_2d(p[1], p[0]) for p in ring[:-1]], dtype=np.float64)
            cx, cy = float(pts[:, 0].mean()), float(pts[:, 1].mean())
            if x0 <= cx <= x1 and y0 <= cy <= y1 and len(pts) >= 3:
                obx, oby, w, l, rz = poly_obb_pca(pts)
                area = _poly_area(pts)
                if area < 16.0:
                    continue
                out.append({
                    "poly": [[round(float(p[0]), 2), round(float(p[1]), 2)] for p in pts],
                    "cx": round(obx, 2), "cy": round(oby, 2),
                    "w": round(w, 2), "l": round(l, 2), "rot_z": round(rz, 4),
                    "area": round(area, 1), "src": "ms_ml", "tags": {},
                })
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with MS_CACHE.open("w", encoding="utf-8") as fh:
        for rec in out:
            fh.write(json.dumps(rec) + "\n")
    print(f"[MS_ML] Scanned {total}, kept {len(out)} footprints in A2 -> {MS_CACHE}", flush=True)
    return out


def fetch_osm_buildings() -> list[dict[str, Any]]:
    if OSM_BLD_CACHE.is_file() and OSM_BLD_CACHE.stat().st_size > 1_000:
        return json.loads(OSM_BLD_CACHE.read_text(encoding="utf-8"))
    sw = enu_to_wgs84(A2_BOUNDS[0], A2_BOUNDS[2], 0.0)
    ne = enu_to_wgs84(A2_BOUNDS[1], A2_BOUNDS[3], 0.0)
    q = f'[out:json][timeout:60];way["building"]({sw[0]:.6f},{sw[1]:.6f},{ne[0]:.6f},{ne[1]:.6f});out body geom;'
    data = urllib.parse.urlencode({"data": q}).encode("utf-8")
    raw = None
    for backoff in (0, 5, 15):
        if backoff:
            time.sleep(backoff)
        for url in OVERPASS_MIRRORS:
            try:
                req = urllib.request.Request(url, data=data, headers={"User-Agent": "IUAC-Build/2.0"})
                with urllib.request.urlopen(req, timeout=90) as resp:
                    raw = json.loads(resp.read().decode("utf-8"))
                    if "elements" in raw:
                        break
            except Exception as exc:
                print(f"[OSM_BLD] mirror {url} failed: {exc}", flush=True)
        if raw and "elements" in raw:
            break
    out: list[dict[str, Any]] = []
    for el in (raw or {}).get("elements", []):
        if el.get("type") != "way" or "geometry" not in el:
            continue
        pts = np.array([wgs84_to_enu_2d(p["lat"], p["lon"]) for p in el["geometry"][:-1]], dtype=np.float64)
        if len(pts) < 3:
            continue
        obx, oby, w, l, rz = poly_obb_pca(pts)
        area = _poly_area(pts)
        if area < 16.0:
            continue
        tags = el.get("tags", {})
        out.append({
            "poly": [[round(float(p[0]), 2), round(float(p[1]), 2)] for p in pts],
            "cx": round(obx, 2), "cy": round(oby, 2),
            "w": round(w, 2), "l": round(l, 2), "rot_z": round(rz, 4),
            "area": round(area, 1), "src": "osm",
            "tags": {k: tags[k] for k in ("building", "building:levels", "name") if k in tags},
        })
    OSM_BLD_CACHE.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"[OSM_BLD] Cached {len(out)} buildings -> {OSM_BLD_CACHE}", flush=True)
    return out


def _srgb_to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, np.power(np.clip((c + 0.055) / 1.055, 0.0, 1.0), 2.4)).astype(np.float32)


def _sample_roof_rgb(cx: float, cy: float, b1: np.ndarray, b2: np.ndarray) -> np.ndarray:
    if A1_BOUNDS[0] <= cx <= A1_BOUNDS[1] and A1_BOUNDS[2] <= cy <= A1_BOUNDS[3]:
        arr, bnd, rad = b1, A1_BOUNDS, 2
    else:
        arr, bnd, rad = b2, A2_BOUNDS, 1
    h, w, _ = arr.shape
    px = int(round((cx - bnd[0]) / (bnd[1] - bnd[0]) * (w - 1)))
    py = int(round((bnd[3] - cy) / (bnd[3] - bnd[2]) * (h - 1)))
    px = max(rad, min(w - 1 - rad, px))
    py = max(rad, min(h - 1 - rad, py))
    patch = arr[py - rad : py + rad + 1, px - rad : px + rad + 1].reshape(-1, 3).astype(np.float32) / 255.0
    med = np.median(patch, axis=0)
    lin = _srgb_to_linear(med)
    # Clamp anti-palomitas blancas bajo AgX: V in [0.06, 0.58]
    v = float(lin.max())
    if v > 0.58:
        lin *= 0.58 / v
    elif v < 0.06:
        lin = np.maximum(lin, 0.06)
    return lin


def _infer_height_and_type(rec: dict[str, Any], rng: np.random.Generator) -> tuple[float, int, float]:
    """Devuelve (height_m, archetype_idx 0..9, roof_metal)."""
    tags = rec.get("tags") or {}
    area = float(rec["area"])
    w, l = float(rec["w"]), float(rec["l"])
    aspect = max(w, l) / max(1.0, min(w, l))
    btype = str(tags.get("building", "")).lower()
    cx, cy = float(rec["cx"]), float(rec["cy"])
    dist_a1 = not (A1_BOUNDS[0] <= cx <= A1_BOUNDS[1] and A1_BOUNDS[2] <= cy <= A1_BOUNDS[3])
    jitter = float(rng.uniform(0.85, 1.15))

    if "building:levels" in tags:
        try:
            lv = float(str(tags["building:levels"]).split(";")[0])
            h = max(3.2, min(24.0, lv * 3.0 + 0.5))
            if lv >= 3:
                return h, 6, 0.10
            if lv >= 2:
                return h, 3 if aspect < 1.6 else 5, 0.15
        except ValueError:
            pass

    if btype in ("industrial", "warehouse") or (area >= 450.0 and aspect >= 1.5):
        return float(rng.uniform(7.0, 10.5)), 8, 0.75
    if btype in ("commercial", "retail", "office") or (area >= 350.0 and aspect < 1.5):
        return float(rng.uniform(6.5, 11.0)), 7, 0.25
    if btype == "apartments" or (area >= 220.0 and aspect >= 1.4 and cy < -250.0 and cx > 900.0):
        return float(rng.uniform(10.5, 16.0)), 6, 0.12
    # Villas Sucre / Bahia Blanca / El Tamarindo townhouses
    if (800.0 <= cx <= 1150.0 and -250.0 <= cy <= 350.0) or (2600.0 <= cx <= 3600.0 and -1800.0 <= cy <= -600.0):
        if 75.0 <= area <= 190.0:
            return float(rng.uniform(6.0, 6.8)), 5, 0.20

    if dist_a1 and cx > 4000.0 and area < 150.0:
        return float(rng.uniform(3.2, 4.4)) * jitter, 9, 0.55

    # Vivienda compacta: 75% 1P, 25% 2P
    if aspect >= 1.55:
        return float(rng.uniform(3.3, 4.1)) * jitter, 4, 0.45
    if rng.random() < 0.25:
        return float(rng.uniform(5.8, 7.0)) * jitter, 3, 0.18
    r = rng.random()
    if r < 0.45:
        return float(rng.uniform(3.2, 4.0)) * jitter, 0, 0.72
    if r < 0.75:
        return float(rng.uniform(3.3, 4.1)) * jitter, 1, 0.05
    return float(rng.uniform(3.2, 3.9)) * jitter, 2, 0.08


def main() -> int:
    ap = argparse.ArgumentParser(description="Fase 3A: huellas urbanas MS ML + OSM")
    ap.add_argument("--report-json", required=True)
    args = ap.parse_args()
    t0 = time.time()

    ms_recs = fetch_ms_ml_a2()
    osm_recs = fetch_osm_buildings()

    # Fusion espacial rapida por grilla 20m (prioridad OSM tags si bbox IoU >= 0.25)
    grid: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for r in osm_recs:
        gx, gy = int(r["cx"] // 20), int(r["cy"] // 20)
        grid.setdefault((gx, gy), []).append(r)

    merged: list[dict[str, Any]] = list(osm_recs)
    ms_added = 0
    for r in ms_recs:
        gx, gy = int(r["cx"] // 20), int(r["cy"] // 20)
        hit = False
        ax0, ax1 = r["cx"] - 0.5 * r["l"], r["cx"] + 0.5 * r["l"]
        ay0, ay1 = r["cy"] - 0.5 * r["w"], r["cy"] + 0.5 * r["w"]
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for o in grid.get((gx + dx, gy + dy), ()):
                    bx0, bx1 = o["cx"] - 0.5 * o["l"], o["cx"] + 0.5 * o["l"]
                    by0, by1 = o["cy"] - 0.5 * o["w"], o["cy"] + 0.5 * o["w"]
                    iw = max(0.0, min(ax1, bx1) - max(ax0, bx0))
                    ih = max(0.0, min(ay1, by1) - max(ay0, by0))
                    inter = iw * ih
                    if inter > 0.0:
                        ua = (ax1 - ax0) * (ay1 - ay0) + (bx1 - bx0) * (by1 - by0) - inter
                        if ua > 0 and inter / ua >= 0.25:
                            hit = True
                            break
                if hit:
                    break
            if hit:
                break
        if not hit:
            merged.append(r)
            ms_added += 1

    # Cargar mascaras de exclusion
    m_road = np.load(CACHE_DIR / "mask_vialidad_ese.npz")
    rm_a1, rm_a2 = m_road["a1_mask"], m_road["a2_mask"]
    m_riv = np.load(CACHE_DIR / "mask_rio_neveri.npz")
    wm = m_riv["water_mask"]

    def is_excluded(cx: float, cy: float) -> bool:
        # Zona aeropuerto / terminal / pistas / Aerocentro oeste
        if cx < 250.0 and cy > -600.0 and cy < 500.0:
            return True
        if 245.0 <= cx <= 450.0 and -552.0 <= cy <= -254.0:  # SVBC_Terminal + 12 m
            return True
        if 376.0 <= cx <= 626.0 and -22.0 <= cy <= 215.0:  # INTB_Aero / Patio Z2
            return True
        if 315.0 <= cx <= 445.0 and -445.0 <= cy <= -305.0:  # Estacionamiento NE
            return True
        # Rio Neveri agua
        rx = int(round((cx - A2_BOUNDS[0]) / 4.0))
        ry = int(round((A2_BOUNDS[3] - cy) / 4.0))
        if 0 <= ry < wm.shape[0] and 0 <= rx < wm.shape[1] and wm[ry, rx]:
            return True
        # Vialidad
        if A1_BOUNDS[0] <= cx <= A1_BOUNDS[1] and A1_BOUNDS[2] <= cy <= A1_BOUNDS[3]:
            ix = int(round((cx - A1_BOUNDS[0]) / 0.5))
            iy = int(round((A1_BOUNDS[3] - cy) / 0.5))
            if 0 <= iy < rm_a1.shape[0] and 0 <= ix < rm_a1.shape[1] and rm_a1[iy, ix]:
                return True
        else:
            ix = int(round((cx - A2_BOUNDS[0]) / 2.0))
            iy = int(round((A2_BOUNDS[3] - cy) / 2.0))
            if 0 <= iy < rm_a2.shape[0] and 0 <= ix < rm_a2.shape[1] and rm_a2[iy, ix]:
                return True
        return False

    b1_arr = np.asarray(Image.open(B1_SAT).convert("RGB"), dtype=np.uint8)
    b2_arr = np.asarray(Image.open(B2_SAT).convert("RGB"), dtype=np.uint8)
    rng = np.random.default_rng(20261231)

    wall_palette = np.array([
        [0.48, 0.42, 0.32],  # crema
        [0.42, 0.35, 0.27],  # arena
        [0.26, 0.25, 0.24],  # bloque gris
        [0.50, 0.47, 0.43],  # blanco sucio
        [0.38, 0.19, 0.14],  # terracota
    ], dtype=np.float32)

    # Dimensiones base de los 10 arquetipos (W=eje X/largo, L=eje Y/ancho, H=altura)
    base_dims = np.array([
        [8.5, 7.0, 3.4],    # 0 casa zinc 1P
        [9.0, 8.0, 3.6],    # 1 casa teja 1P
        [9.5, 8.5, 3.5],    # 2 platabanda 1P
        [9.5, 8.5, 6.5],    # 3 platabanda 2P
        [12.5, 6.5, 3.5],   # 4 alargada 1P
        [12.0, 6.5, 6.4],   # 5 townhouse 2P
        [22.0, 12.0, 13.5], # 6 bloque res 4P
        [20.0, 18.0, 7.2],  # 7 comercial cuadro
        [26.0, 15.0, 8.0],  # 8 galpon modulo
        [9.5, 8.0, 4.0],    # 9 barrio far
    ], dtype=np.float32)

    hero_polys: list[dict[str, Any]] = []
    inst_xyz: list[list[float]] = []
    inst_rz: list[float] = []
    inst_sc: list[list[float]] = []
    inst_idx: list[int] = []
    inst_roof: list[list[float]] = []
    inst_wall: list[list[float]] = []
    inst_metal: list[float] = []
    rooftop_cands: list[list[float]] = []

    excluded_cnt = 0
    a1_total = 0
    a2_total = 0

    for rec in merged:
        cx, cy = float(rec["cx"]), float(rec["cy"])
        if is_excluded(cx, cy):
            excluded_cnt += 1
            continue
        in_a1 = (A1_BOUNDS[0] <= cx <= A1_BOUNDS[1] and A1_BOUNDS[2] <= cy <= A1_BOUNDS[3])
        h_m, aidx, r_metal = _infer_height_and_type(rec, rng)
        r_rgb = _sample_roof_rgb(cx, cy, b1_arr, b2_arr)
        w_rgb = wall_palette[int(rng.integers(0, len(wall_palette)))]
        # Capa A: extrusiones hero reales 1:1 en A1 (area >= 300 m2)
        if in_a1 and float(rec["area"]) >= 300.0 and len(hero_polys) < 240:
            hero_polys.append({
                "poly": rec["poly"],
                "h_m": round(h_m, 2),
                "roof_rgb": [round(float(x), 4) for x in r_rgb],
                "wall_rgb": [round(float(x), 4) for x in w_rgb],
                "roof_metal": round(r_metal, 3),
                "is_gable": bool(aidx == 8),
                "cx": cx, "cy": cy, "w": float(rec["w"]), "l": float(rec["l"]), "rot_z": float(rec["rot_z"]),
            })
            a1_total += 1
            a2_total += 1
            # Detalles azotea Capa C sobre hero
            n_det = max(1, min(4, int(float(rec["area"]) // 280)))
            for _ in range(n_det):
                rooftop_cands.append([
                    cx + float(rng.uniform(-0.25, 0.25)) * float(rec["l"]),
                    cy + float(rng.uniform(-0.25, 0.25)) * float(rec["w"]),
                    h_m + (0.05 if aidx != 8 else 0.55),
                ])
            continue

        # Capa B: modularizar naves largas en 2..4 modulos contiguos
        l_real, w_real, rz = float(rec["l"]), float(rec["w"]), float(rec["rot_z"])
        n_mods = 1
        if aidx == 8 and l_real > 35.0:
            n_mods = max(2, min(4, int(round(l_real / 26.0))))
        mod_l = l_real / n_mods
        bw, bl, bh = base_dims[aidx]
        ux, uy = math.cos(rz), math.sin(rz)
        for mi in range(n_mods):
            off = (mi + 0.5 - 0.5 * n_mods) * mod_l
            mx, my = cx + ux * off, cy + uy * off
            sx = float(np.clip(mod_l / bw, 0.75, 1.35))
            sy = float(np.clip(w_real / bl, 0.75, 1.35))
            sz = float(np.clip(h_m / bh, 0.85, 1.25))
            inst_xyz.append([mx, my, 0.0])
            inst_rz.append(rz)
            inst_sc.append([sx, sy, sz])
            inst_idx.append(aidx)
            inst_roof.append([float(r_rgb[0]), float(r_rgb[1]), float(r_rgb[2]), 1.0])
            inst_wall.append([float(w_rgb[0]), float(w_rgb[1]), float(w_rgb[2]), 1.0])
            inst_metal.append(r_metal)
            if in_a1 and aidx in (2, 3, 6, 8) and len(rooftop_cands) < 5500:
                rooftop_cands.append([
                    mx + float(rng.uniform(-0.22, 0.22)) * bw * sx,
                    my + float(rng.uniform(-0.22, 0.22)) * bl * sy,
                    bh * sz,
                ])
        if in_a1:
            a1_total += 1
        a2_total += 1

    np.savez_compressed(
        OUT_NPZ,
        pos=np.array(inst_xyz, dtype=np.float32),
        rot_z=np.array(inst_rz, dtype=np.float32),
        scale_xyz=np.array(inst_sc, dtype=np.float32),
        inst_idx=np.array(inst_idx, dtype=np.int32),
        roof_tint=np.array(inst_roof, dtype=np.float32),
        wall_tint=np.array(inst_wall, dtype=np.float32),
        roof_metal=np.array(inst_metal, dtype=np.float32),
        rooftop_pts=np.array(rooftop_cands, dtype=np.float32) if rooftop_cands else np.zeros((0, 3), dtype=np.float32),
        base_dims=base_dims,
    )
    HERO_JSON.write_text(json.dumps(hero_polys, ensure_ascii=False), encoding="utf-8")

    rep = {
        "phase": "3A",
        "ms_ml_raw": len(ms_recs),
        "osm_raw": len(osm_recs),
        "ms_added_after_iou": ms_added,
        "excluded_roads_water_airport": excluded_cnt,
        "hero_capa_a": len(hero_polys),
        "inst_capa_b_modules": len(inst_xyz),
        "rooftop_capa_c_cands": len(rooftop_cands),
        "a1_total_buildings": a1_total,
        "a2_total_buildings": a2_total,
        "out_npz": str(OUT_NPZ),
        "elapsed_s": round(time.time() - t0, 2),
    }
    rp = Path(args.report_json).resolve()
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[FASE3A_OK] A1={a1_total} A2={a2_total} hero={len(hero_polys)} inst={len(inst_xyz)} roof_c={len(rooftop_cands)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
