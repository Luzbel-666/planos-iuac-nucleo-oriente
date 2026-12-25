"""
scripts/realismo/aplicar_topografia_real_svbc.py

Reemplaza el anillo procedural liso (`Horizonte_Cerros_SVBC`) en
`09_MAESTRO_REALISMO.blend` (compatible Blender 3.6.23 LTS y 4.5.9 LTS) por:
  1. Topografía real SRTM/Copernicus DEM (AWS Terrarium z=12, fallback z=11)
     alrededor de SVBC Barcelona, Venezuela (10.107926°N, -64.685611°W, 5.0 m MSL).
  2. Plano del Mar Caribe en la Bahía de Barcelona (W–NW–N donde elev <= 1.2 m).
  3. Material PBR montañoso (`aerial_grass_rock` + `aerial_rocks_02` 2K empacados)
     con anti-tiling World Space doble escala, biomas por altitud, exposición
     de roca por pendiente y relieve normal + bump granular de copa forestal.
  4. Árboles 3D instanciados con Geometry Nodes (~0 MB extra RAM):
       - `Horizonte_Bosque_Cerros_DEM`: ~3,800 árboles en laderas visibles.
       - `Horizonte_Bosque_Perimetral`: ~1,200 árboles + ~150 palmas en perímetro.
  5. Silueta urbana realista de Barcelona (~180 edificaciones bajas con paredes
     apagadas y techos más oscuros, sin cubos gigantes tipo juguete).
  6. Perspectiva aérea (`Mist`) lineal calibrada (`start=300`, `depth=26000`,
     `power=0.85`, tope `0.56`, máscara de cielo `Mist < 0.995`).

Modos de uso:
  - Preparar DEM y texturas (Python del sistema con SSL):
      C:\\Python314\\python.exe scripts/realismo/aplicar_topografia_real_svbc.py --prepare-assets
  - Aplicar sobre `09_MAESTRO_REALISMO.blend` (controlador local atómico):
      C:\\Python314\\python.exe scripts/realismo/aplicar_topografia_real_svbc.py
  - Worker directo dentro de Blender:
      blender -b --factory-startup --python-exit-code 1 --python ... -- --blender-worker ...
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

# Geodesia exacta de 09_MAESTRO_REALISMO.blend (ENU tangente puro, sin rotación)
ORIGIN_LAT = 10.107926
ORIGIN_LON = -64.685611
AIRPORT_ELEV_M = 5.0
R_N = 6379000.0
R_M = 6336000.0
COS_LAT0 = math.cos(math.radians(ORIGIN_LAT))

GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
MASTER_REALISMO = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
DEM_DIR = GDRIVE_ROOT / "escenas" / "assets" / "dem_svbc"
DEM_JSON_DEFAULT = DEM_DIR / "svbc_dem_polar_z12.json"
PH_MTN_DIR = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo" / "mountain_terrain"
REPORT_MD = GDRIVE_ROOT / "03_Recursos y Scripts" / "Cartografia_NextGIS" / "topografia_dem_svbc.md"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

R_IN = 1900.0
R_OUT = 24000.0
N_ANG = 360
N_RAD = 72
UA = {"User-Agent": "Mozilla/5.0"}

MTN_TEX_FILES = {
    "agr_diff": "aerial_grass_rock_diff_2k.jpg",
    "agr_nor": "aerial_grass_rock_nor_gl_2k.jpg",
    "agr_rough": "aerial_grass_rock_rough_2k.jpg",
    "ar2_diff": "aerial_rocks_02_diff_2k.jpg",
    "ar2_nor": "aerial_rocks_02_nor_gl_2k.jpg",
    "ar2_rough": "aerial_rocks_02_rough_2k.jpg",
}


# ---------------------------------------------------------------------------
# Utilidades geodésicas y descarga de DEM / Poly Haven (host Python)
# ---------------------------------------------------------------------------

def latlon_to_tile(lat_deg: float, lon_deg: float, zoom: int) -> tuple[float, float]:
    n = 2.0 ** zoom
    tx = (lon_deg + 180.0) / 360.0 * n
    lat_rad = math.radians(lat_deg)
    ty = (1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n
    return tx, ty


def enu_to_latlon(x_m: float, y_m: float) -> tuple[float, float]:
    lat = ORIGIN_LAT + math.degrees(y_m / R_M)
    lon = ORIGIN_LON + math.degrees(x_m / (R_N * COS_LAT0))
    return lat, lon


def _download_file(url: str, dst: Path, min_bytes: int = 1024, timeout: int = 60) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_file() and dst.stat().st_size >= min_bytes:
        return
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    if len(data) < min_bytes:
        raise RuntimeError(f"Descarga demasiado pequeña ({len(data)} B): {url}")
    tmp = dst.with_suffix(dst.suffix + ".part")
    tmp.write_bytes(data)
    os.replace(str(tmp), str(dst))
    print(f"[assets] DL {dst.name} ({len(data) / 1024.0:.1f} KB)", flush=True)


def _landmark_for_bearing(az_deg: float) -> str:
    if az_deg >= 345 or az_deg < 10:
        return "Llanura costera Norte / Mar Caribe"
    if 10 <= az_deg < 38:
        return "Cerro El Morro / Lechería / Bahía Pozuelos"
    if 38 <= az_deg < 55:
        return "Cerros de Puerto La Cruz / Guanta"
    if 55 <= az_deg < 72:
        return "Vidoño / Serranía del Turimiquire (macizo mayor)"
    if 72 <= az_deg < 84:
        return "Estribaciones de Vidoño / Quebrada Seca"
    if 84 <= az_deg < 102:
        return "Valle del Río Neverí / Naricual bajo"
    if 102 <= az_deg < 142:
        return "Cerros de Naricual / El Pilar / Barbacoas"
    if 142 <= az_deg < 190:
        return "Llanura / lomas suaves hacia el Sur"
    if 190 <= az_deg < 245:
        return "Cerros hacia Píritu / Clarines"
    return "Bahía de Barcelona / Mar Caribe"


def _fetch_dem_zoom(zoom: int, span_m: float = 25000.0) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    from PIL import Image  # type: ignore

    lat_s, lon_w = enu_to_latlon(-span_m, -span_m)
    lat_n, lon_e = enu_to_latlon(span_m, span_m)
    tx0f, ty0f = latlon_to_tile(lat_n, lon_w, zoom)
    tx1f, ty1f = latlon_to_tile(lat_s, lon_e, zoom)
    tx_min, tx_max = int(math.floor(tx0f)), int(math.floor(tx1f))
    ty_min, ty_max = int(math.floor(ty0f)), int(math.floor(ty1f))

    z_dir = DEM_DIR / f"z{zoom}"
    z_dir.mkdir(parents=True, exist_ok=True)
    ntx = tx_max - tx_min + 1
    nty = ty_max - ty_min + 1
    print(f"[dem] zoom={zoom} | rango tx=[{tx_min}..{tx_max}] ({ntx}), ty=[{ty_min}..{ty_max}] ({nty}) = {ntx * nty} tiles", flush=True)

    tiles: dict[tuple[int, int], list[float]] = {}
    for tx in range(tx_min, tx_max + 1):
        for ty in range(ty_min, ty_max + 1):
            fp = z_dir / f"{tx}_{ty}.png"
            url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{zoom}/{tx}/{ty}.png"
            _download_file(url, fp, min_bytes=512, timeout=45)
            im = Image.open(fp).convert("RGB")
            raw = im.tobytes()
            w, h = im.size
            if w != 256 or h != 256:
                raise RuntimeError(f"Tile inesperado {fp}: {w}x{h}")
            # Decodificar Terrarium: elev_m = (R*256 + G + B/256) - 32768
            arr = [0.0] * (256 * 256)
            for i in range(256 * 256):
                j = i * 3
                arr[i] = (raw[j] * 256.0 + raw[j + 1] + raw[j + 2] / 256.0) - 32768.0
            tiles[(tx, ty)] = arr

    def sample_elev(lat_deg: float, lon_deg: float) -> float:
        txf, tyf = latlon_to_tile(lat_deg, lon_deg, zoom)
        px = (txf - tx_min) * 256.0 - 0.5
        py = (tyf - ty_min) * 256.0 - 0.5
        w_tot = ntx * 256
        h_tot = nty * 256
        px = max(0.0, min(w_tot - 1.001, px))
        py = max(0.0, min(h_tot - 1.001, py))
        ix0, iy0 = int(px), int(py)
        fx, fy = px - ix0, py - iy0

        def px_val(ix: int, iy: int) -> float:
            ix = max(0, min(w_tot - 1, ix))
            iy = max(0, min(h_tot - 1, iy))
            t_x, l_x = ix // 256, ix % 256
            t_y, l_y = iy // 256, iy % 256
            return tiles[(tx_min + t_x, ty_min + t_y)][l_y * 256 + l_x]

        v00 = px_val(ix0, iy0)
        v10 = px_val(ix0 + 1, iy0)
        v01 = px_val(ix0, iy0 + 1)
        v11 = px_val(ix0 + 1, iy0 + 1)
        top = v00 * (1.0 - fx) + v10 * fx
        bot = v01 * (1.0 - fx) + v11 * fx
        return top * (1.0 - fy) + bot * fy

    radii = [
        round(R_IN * ((R_OUT / R_IN) ** (ir / (N_RAD - 1))), 2)
        for ir in range(N_RAD)
    ]
    elev_grid: list[list[float]] = []
    max_ene = -999.0
    max_all = -999.0
    min_all = 9999.0

    for ir, r in enumerate(radii):
        ring: list[float] = []
        for ia in range(N_ANG):
            ang = 2.0 * math.pi * ia / N_ANG
            x = r * math.cos(ang)
            y = r * math.sin(ang)
            lat, lon = enu_to_latlon(x, y)
            ev = sample_elev(lat, lon)
            ring.append(round(ev, 2))
            if ev > max_all:
                max_all = ev
            if ev < min_all:
                min_all = ev
            az = (math.degrees(math.atan2(x, y)) + 360.0) % 360.0
            if 45.0 <= az <= 75.0 and ev > max_ene:
                max_ene = ev
        elev_grid.append(ring)

    # Resumen por rumbo cada 15° (0° = N, 90° = E, 180° = S, 270° = W)
    summary_rows: list[dict[str, Any]] = []
    for az in range(0, 360, 15):
        az_rad = math.radians(az)
        best_h = -999.0
        best_r = 0.0
        best_ang = -90.0
        samples_km: dict[str, float] = {}
        for km in (4, 6, 8, 12, 16, 22):
            rr = km * 1000.0
            x = rr * math.sin(az_rad)
            y = rr * math.cos(az_rad)
            lat, lon = enu_to_latlon(x, y)
            ev = sample_elev(lat, lon)
            samples_km[f"{km}km"] = round(ev, 1)
            if ev > best_h:
                best_h = ev
                best_r = rr
            elev_deg = math.degrees(math.atan2(ev - AIRPORT_ELEV_M, rr))
            if elev_deg > best_ang:
                best_ang = elev_deg
        # Barrido fino cada 500m para pico real del rumbo
        for rr in range(2000, 24001, 500):
            x = rr * math.sin(az_rad)
            y = rr * math.cos(az_rad)
            lat, lon = enu_to_latlon(x, y)
            ev = sample_elev(lat, lon)
            if ev > best_h:
                best_h = ev
                best_r = float(rr)
            elev_deg = math.degrees(math.atan2(ev - AIRPORT_ELEV_M, float(rr)))
            if elev_deg > best_ang:
                best_ang = elev_deg
        summary_rows.append({
            "azimuth_deg": az,
            "cardinal": ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"][int(round(az / 22.5)) % 16],
            "max_elev_m": round(best_h, 1),
            "dist_max_km": round(best_r / 1000.0, 1),
            "max_angle_deg": round(best_ang, 2),
            "samples": samples_km,
            "landmark": _landmark_for_bearing(float(az)),
        })

    payload = {
        "source": f"AWS Terrarium DEM z={zoom} (SRTM/Copernicus)",
        "zoom": zoom,
        "origin_lat": ORIGIN_LAT,
        "origin_lon": ORIGIN_LON,
        "airport_elev_m": AIRPORT_ELEV_M,
        "r_in": R_IN,
        "r_out": R_OUT,
        "n_ang": N_ANG,
        "n_rad": N_RAD,
        "radii_m": radii,
        "min_elev_m": round(min_all, 2),
        "max_elev_m": round(max_all, 2),
        "max_ene_elev_m": round(max_ene, 2),
        "elev_m": elev_grid,
        "summary_by_azimuth": summary_rows,
    }
    return payload, summary_rows


def _download_mountain_textures() -> None:
    PH_MTN_DIR.mkdir(parents=True, exist_ok=True)
    for asset_id, prefix in (("aerial_grass_rock", "agr"), ("aerial_rocks_02", "ar2")):
        with urllib.request.urlopen(urllib.request.Request(f"https://api.polyhaven.com/files/{asset_id}", headers=UA), timeout=30) as r:
            meta = json.loads(r.read().decode("utf-8"))
        for key, suffix in (("Diffuse", "diff"), ("nor_gl", "nor"), ("Rough", "rough")):
            url = meta[key]["2k"]["jpg"]["url"]
            dst = PH_MTN_DIR / MTN_TEX_FILES[f"{prefix}_{suffix}"]
            _download_file(url, dst, min_bytes=20_000, timeout=90)


def _write_topography_report(payload: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    REPORT_MD.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Topografía Real DEM — Aeropuerto Internacional SVBC (Barcelona, Venezuela)",
        "",
        f"- **Fuente:** {payload['source']}",
        f"- **Origen ENU (`0,0,0` en Blender):** `{ORIGIN_LAT}°N, {ORIGIN_LON}°W`, cota aeropuerto `{AIRPORT_ELEV_M:.1f} m` MSL (`+X = Este`, `+Y = Norte`, `+Z = elev_m - 5.0`).",
        f"- **Cobertura radial:** `{R_IN:.0f} m` a `{R_OUT:.0f} m` (`{N_ANG}` ángulos × `{N_RAD}` anillos logarítmicos).",
        f"- **Rango de elevación real:** `{payload['min_elev_m']:.1f} m` a **`{payload['max_elev_m']:.1f} m`** (máximo ENE 45°–75°: **`{payload['max_ene_elev_m']:.1f} m`**).",
        "",
        "| Rumbo | Sector | Pico máx. (m) | Dist. pico (km) | Ángulo hor. (°) | 6 km | 12 km | 16 km | Referencia geográfica |",
        "|---:|:---:|---:|---:|---:|---:|---:|---:|:---|",
    ]
    for r in rows:
        s = r["samples"]
        lines.append(
            f"| {r['azimuth_deg']:03d}° | {r['cardinal']} | {r['max_elev_m']:.1f} | {r['dist_max_km']:.1f} | "
            f"{r['max_angle_deg']:.2f}° | {s['6km']:.0f} m | {s['12km']:.0f} m | {s['16km']:.0f} m | {r['landmark']} |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[dem] Reporte topográfico guardado -> {REPORT_MD}", flush=True)


def prepare_assets() -> int:
    t0 = time.time()
    payload = None
    rows: list[dict[str, Any]] = []
    for zoom in (12, 11):
        try:
            cand, cand_rows = _fetch_dem_zoom(zoom)
            if cand["max_ene_elev_m"] > 600.0:
                payload, rows = cand, cand_rows
                break
            print(f"[dem] WARN zoom={zoom} max_ene={cand['max_ene_elev_m']:.1f}m <= 600m, probando fallback", flush=True)
        except Exception as e:
            print(f"[dem] WARN zoom={zoom} falló: {e}", flush=True)
    if payload is None:
        raise RuntimeError("No se pudo obtener DEM válido en z=12 ni z=11.")

    DEM_JSON_DEFAULT.parent.mkdir(parents=True, exist_ok=True)
    DEM_JSON_DEFAULT.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(f"[dem] JSON polar guardado -> {DEM_JSON_DEFAULT} ({DEM_JSON_DEFAULT.stat().st_size / 1024.0:.1f} KB)", flush=True)
    _write_topography_report(payload, rows)
    _download_mountain_textures()
    print(f"[assets] Preparación completa en {time.time() - t0:.1f}s | max_elev={payload['max_elev_m']:.1f}m | max_ene={payload['max_ene_elev_m']:.1f}m", flush=True)
    return 0


# ---------------------------------------------------------------------------
# Worker Blender (compatible 3.6.23 LTS y 4.5.9 LTS, estrictamente idempotente)
# ---------------------------------------------------------------------------

def _spec_input(bsdf: Any) -> Any:
    return bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def _ensure_gn_io(ng: Any, name: str, socket_type: str, in_out: str) -> None:
    if hasattr(ng, "interface"):
        for item in ng.interface.items_tree:
            if item.item_type == "SOCKET" and item.in_out == in_out and item.name == name:
                return
        ng.interface.new_socket(name=name, in_out=in_out, socket_type=socket_type)
    else:
        col = ng.inputs if in_out == "INPUT" else ng.outputs
        if name not in col:
            col.new(socket_type, name)


def _get_or_replace_collection(bpy: Any, name: str) -> Any:
    col = bpy.data.collections.get(name)
    if col is not None:
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def _load_and_pack_image(bpy: Any, path: Path, colorspace: str) -> Any:
    existing = bpy.data.images.get(path.name)
    if existing is not None:
        img = existing
    else:
        img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = colorspace
    if img.packed_file is None:
        img.pack()
    return img


def _mix_node(nt: Any, data_type: str, blend_type: str = "MIX", loc: tuple[float, float] = (0, 0)) -> tuple[Any, Any, Any, Any, Any]:
    """Crea nodo Mix compatible Blender 3.6/4.5 y devuelve (node, fac, in1, in2, out)."""
    if data_type == "RGBA":
        try:
            n = nt.nodes.new("ShaderNodeMix")
            n.data_type = "RGBA"
            n.blend_type = blend_type
            n.location = loc
            return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
        except Exception:
            n = nt.nodes.new("ShaderNodeMixRGB")
            n.blend_type = blend_type
            n.location = loc
            return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]
    else:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "FLOAT"
        n.location = loc
        return n, n.inputs[0], n.inputs[2], n.inputs[3], n.outputs[0]


def _fade_z18_ortho_edges(bpy: Any) -> bool:
    """Suaviza bordes de z18 de forma estrictamente idempotente (sin IndexError al re-ejecutar)."""
    mat = bpy.data.materials.get("Mat_M4_Terreno_IUAC_z18_PBR")
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return False

    orig_sock = None
    old_mix = nt.nodes.get("IUAC_EdgeFade_Mix")
    if old_mix is not None:
        # En MixRGB Color1 es index 1; en ShaderNodeMix RGBA A es index 6
        for idx in (1, 6):
            if idx < len(old_mix.inputs) and old_mix.inputs[idx].is_linked:
                orig_sock = old_mix.inputs[idx].links[0].from_socket
                break
    if orig_sock is None and bsdf.inputs["Base Color"].is_linked:
        cand = bsdf.inputs["Base Color"].links[0].from_socket
        if not cand.node.name.startswith("IUAC_EdgeFade_"):
            orig_sock = cand

    for n in list(nt.nodes):
        if n.name.startswith("IUAC_EdgeFade_"):
            nt.nodes.remove(n)

    if orig_sock is None:
        print("[horizonte] WARN: No se encontró socket original en Mat_M4_Terreno_IUAC_z18_PBR", flush=True)
        return False

    bx, by = bsdf.location.x, bsdf.location.y

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "IUAC_EdgeFade_Geom"
    geom.location = (bx - 920, by + 560)

    vsub = nt.nodes.new("ShaderNodeVectorMath")
    vsub.name = "IUAC_EdgeFade_Sub"
    vsub.operation = "SUBTRACT"
    vsub.location = (bx - 740, by + 560)
    vsub.inputs[1].default_value = (0.0, -50.0, 0.0)
    nt.links.new(geom.outputs["Position"], vsub.inputs[0])

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.name = "IUAC_EdgeFade_Sep"
    sep.location = (bx - 560, by + 560)
    nt.links.new(vsub.outputs["Vector"], sep.inputs["Vector"])

    absx = nt.nodes.new("ShaderNodeMath")
    absx.name = "IUAC_EdgeFade_AbsX"
    absx.operation = "ABSOLUTE"
    absx.location = (bx - 380, by + 640)
    nt.links.new(sep.outputs["X"], absx.inputs[0])

    absy = nt.nodes.new("ShaderNodeMath")
    absy.name = "IUAC_EdgeFade_AbsY"
    absy.operation = "ABSOLUTE"
    absy.location = (bx - 380, by + 480)
    nt.links.new(sep.outputs["Y"], absy.inputs[0])

    nx = nt.nodes.new("ShaderNodeMapRange")
    nx.name = "IUAC_EdgeFade_MapX"
    nx.clamp = True
    nx.location = (bx - 200, by + 640)
    nx.inputs["From Min"].default_value = 530.0
    nx.inputs["From Max"].default_value = 648.0
    nx.inputs["To Min"].default_value = 0.0
    nx.inputs["To Max"].default_value = 1.0
    nt.links.new(absx.outputs["Value"], nx.inputs["Value"])

    ny = nt.nodes.new("ShaderNodeMapRange")
    ny.name = "IUAC_EdgeFade_MapY"
    ny.clamp = True
    ny.location = (bx - 200, by + 480)
    ny.inputs["From Min"].default_value = 580.0
    ny.inputs["From Max"].default_value = 698.0
    ny.inputs["To Min"].default_value = 0.0
    ny.inputs["To Max"].default_value = 1.0
    nt.links.new(absy.outputs["Value"], ny.inputs["Value"])

    mx_e = nt.nodes.new("ShaderNodeMath")
    mx_e.name = "IUAC_EdgeFade_Max"
    mx_e.operation = "MAXIMUM"
    mx_e.location = (bx - 20, by + 560)
    nt.links.new(nx.outputs["Result"], mx_e.inputs[0])
    nt.links.new(ny.outputs["Result"], mx_e.inputs[1])

    mix_col = nt.nodes.new("ShaderNodeMixRGB")
    mix_col.name = "IUAC_EdgeFade_Mix"
    mix_col.blend_type = "MIX"
    mix_col.location = (bx + 140, by + 320)
    mix_col.inputs[2].default_value = (0.16, 0.145, 0.105, 1.0)
    nt.links.new(mx_e.outputs["Value"], mix_col.inputs["Fac"])
    nt.links.new(orig_sock, mix_col.inputs[1])
    nt.links.new(mix_col.outputs["Color"], bsdf.inputs["Base Color"])
    print("[horizonte] Borde radial suavizado (idempotente) en Mat_M4_Terreno_IUAC_z18_PBR", flush=True)
    return True


def _build_terrain_extension_material(bpy: Any) -> Any:
    mat_nm = "Mat_Horizonte_Terreno_Ext"
    mat = bpy.data.materials.get(mat_nm) or bpy.data.materials.new(mat_nm)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    bsdf.inputs["Roughness"].default_value = 0.94
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.12
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-920, 0)
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.location = (-680, 120)
    n_mac.inputs["Scale"].default_value = 0.008
    n_mac.inputs["Detail"].default_value = 6.0
    n_mac.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    img_dirt = bpy.data.images.get("dirt_aerial_02_diff_2k.jpg")
    img_gg = bpy.data.images.get("grass_ground_diff_2k.jpg")
    if img_dirt is not None and img_gg is not None:
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-680, -180)
        mp.inputs["Scale"].default_value = (0.04, 0.04, 0.04)
        nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

        t1 = nt.nodes.new("ShaderNodeTexImage")
        t1.location = (-440, -100)
        t1.image = img_dirt
        nt.links.new(mp.outputs["Vector"], t1.inputs["Vector"])

        t2 = nt.nodes.new("ShaderNodeTexImage")
        t2.location = (-440, -340)
        t2.image = img_gg
        nt.links.new(mp.outputs["Vector"], t2.inputs["Vector"])

        _, m_fac, m_a, m_b, m_out = _mix_node(nt, "RGBA", "MIX", (-160, -80))
        nt.links.new(n_mac.outputs["Fac"], m_fac)
        nt.links.new(t1.outputs["Color"], m_a)
        nt.links.new(t2.outputs["Color"], m_b)

        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.location = (20, 0)
        hsv.inputs["Saturation"].default_value = 0.65
        hsv.inputs["Value"].default_value = 0.72
        nt.links.new(m_out, hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (-280, 100)
        ramp.color_ramp.elements[0].color = (0.14, 0.13, 0.09, 1.0)
        ramp.color_ramp.elements[1].color = (0.24, 0.21, 0.15, 1.0)
        nt.links.new(n_mac.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _build_sea_material(bpy: Any) -> Any:
    mat_nm = "Mat_Mar_Caribe_SVBC"
    mat = bpy.data.materials.get(mat_nm) or bpy.data.materials.new(mat_nm)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    bsdf.inputs["Base Color"].default_value = (0.015, 0.068, 0.145, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.16
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.55
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-520, -140)
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.location = (-300, -140)
    nz.inputs["Scale"].default_value = 0.06
    nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Roughness"].default_value = 0.55
    nt.links.new(geom.outputs["Position"], nz.inputs["Vector"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-80, -140)
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.6
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _build_topography_material(bpy: Any, assets_dir: Path) -> Any:
    mat_nm = "Mat_Topografia_Real_SVBC"
    mat = bpy.data.materials.get(mat_nm) or bpy.data.materials.new(mat_nm)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    imgs = {}
    for key, fname in MTN_TEX_FILES.items():
        fp = assets_dir / fname
        if not fp.is_file():
            raise FileNotFoundError(f"Falta textura de montaña: {fp}")
        cs = "sRGB" if key.endswith("_diff") else "Non-Color"
        imgs[key] = _load_and_pack_image(bpy, fp, cs)

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1150, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (820, 0)
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.14
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1650, 0)

    # Anti-tiling World Space doble escala
    mp_a = nt.nodes.new("ShaderNodeMapping")
    mp_a.location = (-1400, 260)
    mp_a.inputs["Scale"].default_value = (0.0045, 0.0045, 0.0045)
    nt.links.new(geom.outputs["Position"], mp_a.inputs["Vector"])

    mp_b = nt.nodes.new("ShaderNodeMapping")
    mp_b.location = (-1400, -40)
    mp_b.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(37.0))
    mp_b.inputs["Scale"].default_value = (0.018, 0.018, 0.018)
    nt.links.new(geom.outputs["Position"], mp_b.inputs["Vector"])

    n_tile = nt.nodes.new("ShaderNodeTexNoise")
    n_tile.location = (-1400, -340)
    n_tile.inputs["Scale"].default_value = 0.0007
    n_tile.inputs["Detail"].default_value = 5.0
    n_tile.inputs["Roughness"].default_value = 0.62
    nt.links.new(geom.outputs["Position"], n_tile.inputs["Vector"])

    def dual_tex(img_key: str, y_off: float) -> Any:
        t_a = nt.nodes.new("ShaderNodeTexImage")
        t_a.location = (-1140, y_off + 120)
        t_a.image = imgs[img_key]
        nt.links.new(mp_a.outputs["Vector"], t_a.inputs["Vector"])

        t_b = nt.nodes.new("ShaderNodeTexImage")
        t_b.location = (-1140, y_off - 120)
        t_b.image = imgs[img_key]
        nt.links.new(mp_b.outputs["Vector"], t_b.inputs["Vector"])

        _, m_f, m_1, m_2, m_o = _mix_node(nt, "RGBA", "MIX", (-840, y_off))
        nt.links.new(n_tile.outputs["Fac"], m_f)
        nt.links.new(t_a.outputs["Color"], m_1)
        nt.links.new(t_b.outputs["Color"], m_2)
        return m_o

    agr_diff = dual_tex("agr_diff", 580)
    agr_nor = dual_tex("agr_nor", 220)
    agr_rough = dual_tex("agr_rough", -120)
    ar2_diff = dual_tex("ar2_diff", -480)
    ar2_nor = dual_tex("ar2_nor", -820)
    ar2_rough = dual_tex("ar2_rough", -1140)

    # Biomas por elevación (Z) + ruido orgánico macro
    sep_pos = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_pos.location = (-1140, 960)
    nt.links.new(geom.outputs["Position"], sep_pos.inputs["Vector"])

    n_bio1 = nt.nodes.new("ShaderNodeTexNoise")
    n_bio1.location = (-1140, 1220)
    n_bio1.inputs["Scale"].default_value = 0.00055
    n_bio1.inputs["Detail"].default_value = 6.0
    n_bio1.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_bio1.inputs["Vector"])

    n_bio2 = nt.nodes.new("ShaderNodeTexNoise")
    n_bio2.location = (-1140, 1440)
    n_bio2.inputs["Scale"].default_value = 0.0022
    n_bio2.inputs["Detail"].default_value = 5.0
    n_bio2.inputs["Roughness"].default_value = 0.60
    nt.links.new(geom.outputs["Position"], n_bio2.inputs["Vector"])

    _, patch_f, patch_1, patch_2, patch_out = _mix_node(nt, "FLOAT", "MIX", (-880, 1300))
    patch_f.default_value = 0.42
    nt.links.new(n_bio1.outputs["Fac"], patch_1)
    nt.links.new(n_bio2.outputs["Fac"], patch_2)

    # Máscara altitud: 0 (<14m llanura), 0.5 (~120m bosque seco), 1 (>220m bosque montano)
    mr_mid = nt.nodes.new("ShaderNodeMapRange")
    mr_mid.clamp = True
    mr_mid.location = (-880, 960)
    mr_mid.inputs["From Min"].default_value = 10.0
    mr_mid.inputs["From Max"].default_value = 65.0
    nt.links.new(sep_pos.outputs["Z"], mr_mid.inputs["Value"])

    mr_high = nt.nodes.new("ShaderNodeMapRange")
    mr_high.clamp = True
    mr_high.location = (-880, 740)
    mr_high.inputs["From Min"].default_value = 130.0
    mr_high.inputs["From Max"].default_value = 340.0
    nt.links.new(sep_pos.outputs["Z"], mr_high.inputs["Value"])

    # Color bosque seco tropical (verde oliva profundo / sabana seca parcheada)
    hsv_dry = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_dry.location = (-560, 620)
    hsv_dry.inputs["Hue"].default_value = 0.51
    hsv_dry.inputs["Saturation"].default_value = 1.05
    hsv_dry.inputs["Value"].default_value = 0.46
    nt.links.new(agr_diff, hsv_dry.inputs["Color"])

    ramp_sav = nt.nodes.new("ShaderNodeValToRGB")
    ramp_sav.location = (-560, 860)
    ramp_sav.color_ramp.elements[0].position = 0.30
    ramp_sav.color_ramp.elements[0].color = (0.028, 0.058, 0.020, 1.0)  # quebrada verde profundo
    ramp_sav.color_ramp.elements[1].position = 0.72
    ramp_sav.color_ramp.elements[1].color = (0.135, 0.115, 0.058, 1.0)  # loma sabana ocre-oliva
    nt.links.new(patch_out, ramp_sav.inputs["Fac"])

    _, fd_f, fd_1, fd_2, fd_out = _mix_node(nt, "RGBA", "MULTIPLY", (-280, 680))
    fd_f.default_value = 0.72
    nt.links.new(hsv_dry.outputs["Color"], fd_1)
    nt.links.new(ramp_sav.outputs["Color"], fd_2)

    # Color bosque húmedo montano (Serranía del Turimiquire)
    hsv_mtn = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_mtn.location = (-280, 440)
    hsv_mtn.inputs["Hue"].default_value = 0.53
    hsv_mtn.inputs["Saturation"].default_value = 1.15
    hsv_mtn.inputs["Value"].default_value = 0.30
    nt.links.new(agr_diff, hsv_mtn.inputs["Color"])

    # Mezcla bosque seco -> montano por altitud
    _, bm_f, bm_1, bm_2, bm_out = _mix_node(nt, "RGBA", "MIX", (-40, 560))
    nt.links.new(mr_high.outputs["Result"], bm_f)
    nt.links.new(fd_out, bm_1)
    nt.links.new(hsv_mtn.outputs["Color"], bm_2)

    # Color llanura costera (<14 m) empatando Horizonte_Terreno_Extension
    hsv_low = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_low.location = (-280, 960)
    hsv_low.inputs["Saturation"].default_value = 0.62
    hsv_low.inputs["Value"].default_value = 0.68
    nt.links.new(agr_diff, hsv_low.inputs["Color"])

    _, al_f, al_1, al_2, al_out = _mix_node(nt, "RGBA", "MIX", (200, 620))
    nt.links.new(mr_mid.outputs["Result"], al_f)
    nt.links.new(hsv_low.outputs["Color"], al_1)
    nt.links.new(bm_out, al_2)

    # Exposición física de roca en pendientes pronunciadas (Normal.Z 0.78..0.94 -> 1..0)
    sep_nor = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_nor.location = (-560, -280)
    nt.links.new(geom.outputs["Normal"], sep_nor.inputs["Vector"])

    mr_slope = nt.nodes.new("ShaderNodeMapRange")
    mr_slope.clamp = True
    mr_slope.location = (-320, -280)
    mr_slope.inputs["From Min"].default_value = 0.78
    mr_slope.inputs["From Max"].default_value = 0.94
    mr_slope.inputs["To Min"].default_value = 1.0
    mr_slope.inputs["To Max"].default_value = 0.0
    nt.links.new(sep_nor.outputs["Z"], mr_slope.inputs["Value"])

    mul_rock = nt.nodes.new("ShaderNodeMath")
    mul_rock.operation = "MULTIPLY"
    mul_rock.use_clamp = True
    mul_rock.location = (-80, -280)
    nt.links.new(mr_slope.outputs["Result"], mul_rock.inputs[0])
    nt.links.new(patch_out, mul_rock.inputs[1])

    ramp_rock = nt.nodes.new("ShaderNodeValToRGB")
    ramp_rock.location = (100, -280)
    ramp_rock.color_ramp.elements[0].position = 0.14
    ramp_rock.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_rock.color_ramp.elements[1].position = 0.42
    ramp_rock.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(mul_rock.outputs["Value"], ramp_rock.inputs["Fac"])

    hsv_rk = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_rk.location = (-280, -520)
    hsv_rk.inputs["Saturation"].default_value = 0.78
    hsv_rk.inputs["Value"].default_value = 0.72
    nt.links.new(ar2_diff, hsv_rk.inputs["Color"])

    _, col_f, col_1, col_2, col_out = _mix_node(nt, "RGBA", "MIX", (480, 420))
    nt.links.new(ramp_rock.outputs["Color"], col_f)
    nt.links.new(al_out, col_1)
    nt.links.new(hsv_rk.outputs["Color"], col_2)
    nt.links.new(col_out, bsdf.inputs["Base Color"])

    # Roughness 0.82..0.96
    _, rgh_f, rgh_1, rgh_2, rgh_out = _mix_node(nt, "RGBA", "MIX", (280, -100))
    nt.links.new(ramp_rock.outputs["Color"], rgh_f)
    nt.links.new(agr_rough, rgh_1)
    nt.links.new(ar2_rough, rgh_2)

    mr_rgh = nt.nodes.new("ShaderNodeMapRange")
    mr_rgh.clamp = True
    mr_rgh.location = (520, -100)
    mr_rgh.inputs["From Min"].default_value = 0.0
    mr_rgh.inputs["From Max"].default_value = 1.0
    mr_rgh.inputs["To Min"].default_value = 0.82
    mr_rgh.inputs["To Max"].default_value = 0.96
    nt.links.new(rgh_out, mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    # Relieve fuerte: Normal Map (1.25) + Bump granular de copa forestal (0.55)
    _, nor_f, nor_1, nor_2, nor_out = _mix_node(nt, "RGBA", "MIX", (280, -560))
    nt.links.new(ramp_rock.outputs["Color"], nor_f)
    nt.links.new(agr_nor, nor_1)
    nt.links.new(ar2_nor, nor_2)

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (480, -560)
    nmap.inputs["Strength"].default_value = 1.45
    nt.links.new(nor_out, nmap.inputs["Color"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.location = (180, -900)
    vor.inputs["Scale"].default_value = 0.045
    nt.links.new(geom.outputs["Position"], vor.inputs["Vector"])

    n_can = nt.nodes.new("ShaderNodeTexNoise")
    n_can.location = (180, -1120)
    n_can.inputs["Scale"].default_value = 0.045
    n_can.inputs["Detail"].default_value = 8.0
    n_can.inputs["Roughness"].default_value = 0.72
    nt.links.new(geom.outputs["Position"], n_can.inputs["Vector"])

    _, bp_f, bp_1, bp_2, bp_out = _mix_node(nt, "FLOAT", "MIX", (420, -980))
    bp_f.default_value = 0.55
    nt.links.new(vor.outputs["Distance"], bp_1)
    nt.links.new(n_can.outputs["Fac"], bp_2)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (620, -680)
    bump.inputs["Strength"].default_value = 0.70
    bump.inputs["Distance"].default_value = 4.5
    nt.links.new(bp_out, bump.inputs["Height"])
    nt.links.new(nmap.outputs["Normal"], bump.inputs["Normal"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _build_hill_tree_template(bpy: Any, bmesh: Any) -> Any:
    """Plantilla liviana de árbol tropical de cerro (~140 tris) en `_Tpl_Horizonte_Assets`."""
    from mathutils import Matrix  # type: ignore

    tpl_col = _get_or_replace_collection(bpy, "_Tpl_Horizonte_Assets")
    tpl_col.hide_render = False
    tpl_col.hide_viewport = False

    # Material tronco
    m_tr = bpy.data.materials.get("Mat_Arbol_Cerro_Tronco") or bpy.data.materials.new("Mat_Arbol_Cerro_Tronco")
    m_tr.use_nodes = True
    bsdf_t = next((n for n in m_tr.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf_t:
        bsdf_t.inputs["Base Color"].default_value = (0.09, 0.065, 0.042, 1.0)
        bsdf_t.inputs["Roughness"].default_value = 0.92

    # Material copa con variación orgánica por instancia
    m_lv = bpy.data.materials.get("Mat_Arbol_Cerro_SVBC") or bpy.data.materials.new("Mat_Arbol_Cerro_SVBC")
    m_lv.use_nodes = True
    nt = m_lv.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (560, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    bsdf.inputs["Roughness"].default_value = 0.80
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.16
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    oi = nt.nodes.new("ShaderNodeObjectInfo")
    oi.location = (-620, 180)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-620, -80)
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.location = (-400, -80)
    nz.inputs["Scale"].default_value = 0.18
    nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Roughness"].default_value = 0.68
    nt.links.new(geom.outputs["Position"], nz.inputs["Vector"])

    _, mf, m1, m2, mo = _mix_node(nt, "FLOAT", "MIX", (-180, 120))
    mf.default_value = 0.45
    nt.links.new(oi.outputs["Random"], m1)
    nt.links.new(nz.outputs["Fac"], m2)

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-20, 140)
    ramp.color_ramp.elements[0].position = 0.18
    ramp.color_ramp.elements[0].color = (0.022, 0.052, 0.016, 1.0)
    ramp.color_ramp.elements[1].position = 0.82
    ramp.color_ramp.elements[1].color = (0.068, 0.095, 0.032, 1.0)
    mid = ramp.color_ramp.elements.new(0.52)
    mid.color = (0.038, 0.072, 0.022, 1.0)
    nt.links.new(mo, ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (40, -140)
    bump.inputs["Strength"].default_value = 0.42
    bump.inputs["Distance"].default_value = 0.6
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bm = bmesh.new()
    # Tronco (6 lados)
    res_t = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=6,
        radius1=0.62, radius2=0.32, depth=5.2,
        matrix=Matrix.Translation((0.0, 0.0, 2.4)),
    )
    for v in res_t["verts"]:
        for f in v.link_faces:
            f.material_index = 0
            f.smooth = True

    # 4 lóbulos irregulares de copa frondosa (icosphere subd=1 -> muy liviana)
    rng = random.Random(42)
    lobes = [
        ((0.0, 0.0, 6.2), (5.2, 4.8, 3.3)),
        ((-2.6, 1.8, 5.4), (3.8, 3.5, 2.6)),
        ((2.7, -1.5, 5.6), (3.6, 3.9, 2.7)),
        ((0.6, 2.2, 7.6), (3.4, 3.1, 2.4)),
    ]
    for (lx, ly, lz), (sx, sy, sz) in lobes:
        xf = Matrix.Translation((lx, ly, lz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
        res_l = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0, matrix=xf)
        for v in res_l["verts"]:
            v.co.x += rng.uniform(-0.35, 0.35)
            v.co.y += rng.uniform(-0.35, 0.35)
            v.co.z += rng.uniform(-0.25, 0.25)
            for f in v.link_faces:
                f.material_index = 1
                f.smooth = True

    mesh = bpy.data.meshes.new("_Tpl_Arbol_Cerro_SVBC_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(m_tr)
    mesh.materials.append(m_lv)
    mesh.update()

    obj = bpy.data.objects.new("_Tpl_Arbol_Cerro_SVBC", mesh)
    obj.location = (0.0, 0.0, -500.0)
    obj.hide_render = True
    obj.hide_viewport = True
    tpl_col.objects.link(obj)
    return obj


def _create_gn_instance_points(
    bpy: Any,
    pts_obj: Any,
    target_obj_or_col: Any,
    is_collection: bool,
    scale_min: float,
    scale_max: float,
    seed: int,
    ng_name: str,
) -> None:
    ng = bpy.data.node_groups.get(ng_name)
    if ng is not None:
        bpy.data.node_groups.remove(ng, do_unlink=True)
    ng = bpy.data.node_groups.new(ng_name, "GeometryNodeTree")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "INPUT")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "OUTPUT")

    n_in = ng.nodes.new("NodeGroupInput")
    n_in.location = (-680, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (460, 0)

    n_rz = ng.nodes.new("FunctionNodeRandomValue")
    n_rz.data_type = "FLOAT"
    n_rz.location = (-440, -180)
    n_rz.inputs[2].default_value = 0.0
    n_rz.inputs[3].default_value = 2.0 * math.pi
    n_rz.inputs[8].default_value = seed

    n_comb = ng.nodes.new("ShaderNodeCombineXYZ")
    n_comb.location = (-220, -180)
    ng.links.new(n_rz.outputs[1], n_comb.inputs["Z"])

    n_sc = ng.nodes.new("FunctionNodeRandomValue")
    n_sc.data_type = "FLOAT"
    n_sc.location = (-440, -380)
    n_sc.inputs[2].default_value = scale_min
    n_sc.inputs[3].default_value = scale_max
    n_sc.inputs[8].default_value = seed + 17

    n_iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_iop.location = (180, 0)
    ng.links.new(n_in.outputs["Geometry"], n_iop.inputs["Points"])

    if is_collection:
        n_src = ng.nodes.new("GeometryNodeCollectionInfo")
        n_src.location = (-220, 180)
        n_src.transform_space = "ORIGINAL"
        n_src.inputs["Collection"].default_value = target_obj_or_col
        n_src.inputs["Separate Children"].default_value = False
        n_src.inputs["Reset Children"].default_value = False
        ng.links.new(n_src.outputs["Instances"], n_iop.inputs["Instance"])
    else:
        n_src = ng.nodes.new("GeometryNodeObjectInfo")
        n_src.location = (-220, 180)
        n_src.transform_space = "ORIGINAL"
        n_src.inputs["Object"].default_value = target_obj_or_col
        ng.links.new(n_src.outputs["Geometry"], n_iop.inputs["Instance"])

    ng.links.new(n_comb.outputs["Vector"], n_iop.inputs["Rotation"])
    ng.links.new(n_sc.outputs[1], n_iop.inputs["Scale"])
    ng.links.new(n_iop.outputs["Instances"], n_out.inputs["Geometry"])

    mod = pts_obj.modifiers.new(name=ng_name, type="NODES")
    mod.node_group = ng
    mod.show_viewport = False
    mod.show_render = True


def _build_real_horizon_geometry(bpy: Any, bmesh: Any, col: Any, dem: dict[str, Any], mtn_assets: Path) -> None:
    from mathutils import Matrix, Vector, noise  # type: ignore

    # 1. Extensión plana costera r=2600 m en (0, 0)
    mat_ext = _build_terrain_extension_material(bpy)
    bm_d = bmesh.new()
    bmesh.ops.create_circle(bm_d, cap_ends=True, radius=2600.0, segments=96, matrix=Matrix.Translation((0.0, 0.0, -0.18)))
    m_d = bpy.data.meshes.new("Horizonte_Terreno_Extension_Mesh")
    bm_d.to_mesh(m_d)
    bm_d.free()
    m_d.materials.append(mat_ext)
    m_d.update()
    o_d = bpy.data.objects.new("Horizonte_Terreno_Extension", m_d)
    col.objects.link(o_d)

    # 2. Plano del Mar Caribe (Bahía de Barcelona W-NW-N, z=-0.45 m)
    mat_sea = _build_sea_material(bpy)
    bm_s = bmesh.new()
    r_si, r_so, n_sa = 2200.0, 25000.0, 96
    ring_in = [bm_s.verts.new((r_si * math.cos(2 * math.pi * i / n_sa), r_si * math.sin(2 * math.pi * i / n_sa), -0.45)) for i in range(n_sa)]
    ring_out = [bm_s.verts.new((r_so * math.cos(2 * math.pi * i / n_sa), r_so * math.sin(2 * math.pi * i / n_sa), -0.45)) for i in range(n_sa)]
    for i in range(n_sa):
        inext = (i + 1) % n_sa
        f = bm_s.faces.new([ring_in[i], ring_out[i], ring_out[inext], ring_in[inext]])
        f.smooth = True
    m_s = bpy.data.meshes.new("Horizonte_Mar_Caribe_SVBC_Mesh")
    bm_s.to_mesh(m_s)
    bm_s.free()
    m_s.materials.append(mat_sea)
    m_s.update()
    o_s = bpy.data.objects.new("Horizonte_Mar_Caribe_SVBC", m_s)
    col.objects.link(o_s)

    # 3. Malla 3D Topográfica Real DEM (360 x 72)
    radii: list[float] = dem["radii_m"]
    elev_grid: list[list[float]] = dem["elev_m"]
    n_rad = len(radii)
    n_ang = len(elev_grid[0])

    bm_t = bmesh.new()
    vgrid = []
    min_z = 9999.0
    max_z = -9999.0
    for ir in range(n_rad):
        r = radii[ir]
        blend = _smoothstep(1900.0, 2600.0, r)
        ring = []
        for ia in range(n_ang):
            ang = 2.0 * math.pi * ia / n_ang
            x = r * math.cos(ang)
            y = r * math.sin(ang)
            ev = elev_grid[ir][ia]
            if ev <= 1.2:
                z = -0.80 * blend - 0.18 * (1.0 - blend)
            else:
                raw_z = ev - AIRPORT_ELEV_M
                z = max(-0.20, raw_z * blend - 0.18 * (1.0 - blend))
            if z < min_z:
                min_z = z
            if z > max_z:
                max_z = z
            ring.append(bm_t.verts.new((x, y, z)))
        vgrid.append(ring)

    faces_grid: list[list[Any]] = []
    for ir in range(n_rad - 1):
        frow = []
        for ia in range(n_ang):
            ian = (ia + 1) % n_ang
            f = bm_t.faces.new([vgrid[ir][ia], vgrid[ir + 1][ia], vgrid[ir + 1][ian], vgrid[ir][ian]])
            f.smooth = True
            frow.append(f)
        faces_grid.append(frow)

    bm_t.normal_update()
    # Garantizar normales apuntando hacia +Z (arriba) para shader de pendiente y árboles
    for f in bm_t.faces:
        if f.normal.z < 0.0:
            f.normal_flip()
    bm_t.normal_update()
    # Candidatos válidos para bosque en cerros (r=2050..11500m, elev >= 12m, normal.z >= 0.84, sectores NNE..SSE y SW)
    rng = random.Random(2026)
    hill_pts: list[tuple[float, float, float]] = []
    cand_faces = []
    for ir in range(n_rad - 1):
        r_mid = 0.5 * (radii[ir] + radii[ir + 1])
        if r_mid < 2050.0 or r_mid > 11500.0:
            continue
        for ia in range(n_ang):
            f = faces_grid[ir][ia]
            if f.normal.z < 0.84:
                continue
            ctr = f.calc_center_median()
            elev_approx = ctr.z + AIRPORT_ELEV_M
            if elev_approx < 12.0:
                continue
            az = (math.degrees(math.atan2(ctr.x, ctr.y)) + 360.0) % 360.0
            in_sector = (12.0 <= az <= 170.0) or (195.0 <= az <= 245.0)
            if not in_sector:
                continue
            # Mayor peso en laderas cercanas 2..7.5 km + agrupación orgánica en quebradas/crestas
            w = 1.6 if r_mid < 7500.0 else 0.75
            if 35.0 <= az <= 135.0:
                w *= 1.35
            nv = 0.5 + 0.5 * noise.noise(Vector((ctr.x * 0.0012, ctr.y * 0.0012, 2.3)))
            if nv < 0.36:
                continue
            w *= (nv ** 2.2) * 3.2
            cand_faces.append((f, w))

    target_hill_trees = 14000
    if cand_faces:
        faces_only = [c[0] for c in cand_faces]
        weights = [c[1] for c in cand_faces]
        chosen = rng.choices(faces_only, weights=weights, k=target_hill_trees)
        for f in chosen:
            vs = f.verts
            u = rng.random()
            v = rng.random()
            if u + v > 1.0:
                u = 1.0 - u
                v = 1.0 - v
            p0, p1, p2 = vs[0].co, vs[1].co, vs[2].co
            if rng.random() < 0.5:
                p0, p1, p2 = vs[0].co, vs[2].co, vs[3].co
            px = p0.x + u * (p1.x - p0.x) + v * (p2.x - p0.x)
            py = p0.y + u * (p1.y - p0.y) + v * (p2.y - p0.y)
            pz = p0.z + u * (p1.z - p0.z) + v * (p2.z - p0.z) - 0.6
            hill_pts.append((px, py, pz))

    mat_topo = _build_topography_material(bpy, mtn_assets)
    m_t = bpy.data.meshes.new("Horizonte_Topografia_Real_SVBC_Mesh")
    bm_t.to_mesh(m_t)
    bm_t.free()
    m_t.materials.append(mat_topo)
    m_t.update()
    o_t = bpy.data.objects.new("Horizonte_Topografia_Real_SVBC", m_t)
    col.objects.link(o_t)
    print(
        f"[topo] Malla DEM creada: {len(m_t.vertices):,} verts | {len(m_t.polygons):,} polys | "
        f"z=[{min_z:.1f}, {max_z:.1f}] m",
        flush=True,
    )

    # 4. Bosque en cerros DEM (Geometry Nodes)
    tpl_hill_tree = _build_hill_tree_template(bpy, bmesh)
    m_hp = bpy.data.meshes.new("Horizonte_Bosque_Cerros_Pts_Mesh")
    m_hp.from_pydata(hill_pts, [], [])
    m_hp.update()
    o_hp = bpy.data.objects.new("Horizonte_Bosque_Cerros_DEM", m_hp)
    col.objects.link(o_hp)
    _create_gn_instance_points(
        bpy, o_hp, tpl_hill_tree, is_collection=False,
        scale_min=0.95, scale_max=1.85, seed=701,
        ng_name="GN_Horizonte_Bosque_Cerros_DEM",
    )
    print(f"[topo] Bosque cerros DEM: {len(hill_pts):,} instancias GN (_Tpl_Arbol_Cerro_SVBC)", flush=True)

    # 5. Bosque perimetral / urbano (1,200 árboles _Tpl_shade_tree_a + 150 palmas _Tpl_M4_palm_a)
    perim_pts: list[tuple[float, float, float]] = []
    palm_pts: list[tuple[float, float, float]] = []
    tries = 0
    while len(perim_pts) < 1200 and tries < 25000:
        tries += 1
        r = rng.uniform(450.0, 2100.0)
        ang = rng.uniform(0.0, 2.0 * math.pi)
        px = r * math.cos(ang)
        py = r * math.sin(ang)
        if not (px > 440.0 or (px > 180.0 and py < -400.0) or (px > -150.0 and py > 560.0)):
            continue
        perim_pts.append((px, py, -0.15))

    tries = 0
    while len(palm_pts) < 150 and tries < 5000:
        tries += 1
        r = rng.uniform(460.0, 1650.0)
        ang = rng.uniform(0.0, 2.0 * math.pi)
        px = r * math.cos(ang)
        py = r * math.sin(ang)
        if not (px > 440.0 or (px > 180.0 and py < -400.0) or (px > -150.0 and py > 560.0)):
            continue
        palm_pts.append((px, py, -0.15))

    tpl_shade = bpy.data.collections.get("_Tpl_shade_tree_a")
    if tpl_shade is not None:
        m_pp = bpy.data.meshes.new("Horizonte_Bosque_Perimetral_Pts_Mesh")
        m_pp.from_pydata(perim_pts, [], [])
        m_pp.update()
        o_pp = bpy.data.objects.new("Horizonte_Bosque_Perimetral", m_pp)
        col.objects.link(o_pp)
        _create_gn_instance_points(
            bpy, o_pp, tpl_shade, is_collection=True,
            scale_min=0.95, scale_max=1.65, seed=811,
            ng_name="GN_Horizonte_Bosque_Perimetral",
        )
        print(f"[topo] Bosque perimetral: {len(perim_pts):,} instancias GN (_Tpl_shade_tree_a)", flush=True)

    tpl_palm = bpy.data.collections.get("_Tpl_M4_palm_a")
    if tpl_palm is not None:
        m_pm = bpy.data.meshes.new("Horizonte_Palmas_Perimetral_Pts_Mesh")
        m_pm.from_pydata(palm_pts, [], [])
        m_pm.update()
        o_pm = bpy.data.objects.new("Horizonte_Palmas_Perimetral", m_pm)
        col.objects.link(o_pm)
        _create_gn_instance_points(
            bpy, o_pm, tpl_palm, is_collection=True,
            scale_min=0.85, scale_max=1.35, seed=919,
            ng_name="GN_Horizonte_Palmas_Perimetral",
        )
        print(f"[topo] Palmas perimetrales: {len(palm_pts):,} instancias GN (_Tpl_M4_palm_a)", flush=True)

    # 6. Silueta urbana refinada de Barcelona (180 edificios bajos, paredes apagadas + techos oscuros)
    wall_defs = (
        ("Mat_Horiz_Pared_Crema", (0.52, 0.49, 0.43, 1.0)),
        ("Mat_Horiz_Pared_Gris", (0.42, 0.43, 0.44, 1.0)),
        ("Mat_Horiz_Pared_Ocre", (0.48, 0.40, 0.31, 1.0)),
    )
    roof_defs = (
        ("Mat_Horiz_Techo_Terracota", (0.28, 0.14, 0.10, 1.0)),
        ("Mat_Horiz_Techo_Zinc", (0.24, 0.25, 0.26, 1.0)),
        ("Mat_Horiz_Techo_Concreto", (0.19, 0.19, 0.18, 1.0)),
    )
    urb_mats = []
    for nm, rgba in wall_defs + roof_defs:
        m = bpy.data.materials.get(nm) or bpy.data.materials.new(nm)
        m.use_nodes = True
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Roughness"].default_value = 0.90
            sp = _spec_input(bsdf)
            if sp is not None:
                sp.default_value = 0.16
        urb_mats.append(m)

    bm_u = bmesh.new()
    tall_placed = 0
    for i in range(180):
        ux = rng.uniform(540.0, 1500.0)
        uy = rng.uniform(-620.0, 880.0)
        uw = rng.uniform(7.0, 15.0)
        ud = rng.uniform(6.0, 13.0)
        if ux > 880.0 and tall_placed < 15:
            uh = rng.uniform(9.0, 12.0)
            tall_placed += 1
        else:
            uh = rng.uniform(3.2, 6.8)
        rz = rng.uniform(-0.22, 0.22) + (math.pi * 0.5 if rng.random() < 0.5 else 0.0)
        xf = Matrix.Translation((ux, uy, uh * 0.5 - 0.15)) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Diagonal((uw, ud, uh, 1.0))
        res = bmesh.ops.create_cube(bm_u, size=1.0, matrix=xf)
        w_idx = rng.choices([0, 1, 2], weights=[0.48, 0.34, 0.18])[0]
        r_idx = rng.choices([3, 4, 5], weights=[0.42, 0.33, 0.25])[0]
        for v in res["verts"]:
            for f in v.link_faces:
                f.normal_update()
                f.material_index = r_idx if f.normal.z > 0.7 else w_idx

    m_u = bpy.data.meshes.new("Horizonte_Silueta_Urbana_Mesh")
    bm_u.to_mesh(m_u)
    bm_u.free()
    for m in urb_mats:
        m_u.materials.append(m)
    m_u.update()
    o_u = bpy.data.objects.new("Horizonte_Silueta_Urbana", m_u)
    col.objects.link(o_u)
    print(f"[topo] Silueta urbana refinada: 180 edificios bajos (15 medios 9-12m en X>880m)", flush=True)


def _setup_calibrated_mist_compositor(bpy: Any) -> None:
    scene = bpy.context.scene
    world = scene.world
    if world is None:
        return
    scene.view_layers[0].use_pass_mist = True
    world.mist_settings.use_mist = True
    world.mist_settings.start = 300.0
    world.mist_settings.depth = 26000.0
    world.mist_settings.falloff = "LINEAR"

    scene.use_nodes = True
    cnt = scene.node_tree
    cnt.nodes.clear()

    c_rl = cnt.nodes.new("CompositorNodeRLayers")
    c_rl.location = (-1040, 0)

    c_mask = cnt.nodes.new("CompositorNodeMath")
    c_mask.operation = "LESS_THAN"
    c_mask.location = (-780, -360)
    c_mask.inputs[1].default_value = 0.995
    cnt.links.new(c_rl.outputs["Mist"], c_mask.inputs[0])

    c_pow = cnt.nodes.new("CompositorNodeMath")
    c_pow.operation = "POWER"
    c_pow.use_clamp = True
    c_pow.location = (-780, -140)
    c_pow.inputs[1].default_value = 0.85
    cnt.links.new(c_rl.outputs["Mist"], c_pow.inputs[0])

    c_mr = cnt.nodes.new("CompositorNodeMapRange")
    c_mr.location = (-560, -140)
    c_mr.use_clamp = True
    c_mr.inputs["From Min"].default_value = 0.0
    c_mr.inputs["From Max"].default_value = 1.0
    c_mr.inputs["To Min"].default_value = 0.0
    c_mr.inputs["To Max"].default_value = 0.56
    cnt.links.new(c_pow.outputs["Value"], c_mr.inputs["Value"])

    c_mul = cnt.nodes.new("CompositorNodeMath")
    c_mul.operation = "MULTIPLY"
    c_mul.location = (-340, -240)
    cnt.links.new(c_mr.outputs["Value"], c_mul.inputs[0])
    cnt.links.new(c_mask.outputs["Value"], c_mul.inputs[1])

    c_mist = cnt.nodes.new("CompositorNodeMixRGB")
    c_mist.location = (-120, 0)
    c_mist.blend_type = "MIX"
    c_mist.inputs[2].default_value = (0.52, 0.72, 0.92, 1.0)
    cnt.links.new(c_mul.outputs["Value"], c_mist.inputs["Fac"])
    cnt.links.new(c_rl.outputs["Image"], c_mist.inputs[1])

    c_glare = cnt.nodes.new("CompositorNodeGlare")
    c_glare.location = (120, 0)
    c_glare.glare_type = "FOG_GLOW"
    c_glare.quality = "HIGH"
    c_glare.threshold = 1.55
    c_glare.mix = -0.86
    c_glare.size = 7
    cnt.links.new(c_mist.outputs["Image"], c_glare.inputs["Image"])

    c_cb = cnt.nodes.new("CompositorNodeColorBalance")
    c_cb.location = (360, 0)
    c_cb.correction_method = "LIFT_GAMMA_GAIN"
    c_cb.lift = (0.992, 0.996, 1.006)
    c_cb.gamma = (1.0, 1.0, 1.0)
    c_cb.gain = (1.015, 1.005, 0.990)
    cnt.links.new(c_glare.outputs["Image"], c_cb.inputs["Image"])

    c_ld = cnt.nodes.new("CompositorNodeLensdist")
    c_ld.location = (600, 0)
    c_ld.use_fit = True
    inp_dist = c_ld.inputs.get("Distort") or c_ld.inputs.get("Distortion")
    if inp_dist is not None:
        inp_dist.default_value = 0.0
    inp_disp = c_ld.inputs.get("Dispersion")
    if inp_disp is not None:
        inp_disp.default_value = 0.0018
    cnt.links.new(c_cb.outputs["Image"], c_ld.inputs["Image"])

    c_out = cnt.nodes.new("CompositorNodeComposite")
    c_out.location = (840, 0)
    cnt.links.new(c_ld.outputs["Image"], c_out.inputs["Image"])
    print("[mist] Mist lineal calibrado (start=300, depth=26000, power=0.85, max=0.56) OK", flush=True)


def run_blender_worker(args: argparse.Namespace) -> int:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()
    dem_json = Path(args.dem_json).resolve()
    assets_dir = Path(args.assets_dir).resolve()

    dem = json.loads(dem_json.read_text(encoding="utf-8"))
    print(f"[topo] Abriendo {in_blend} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    size_before_mb = round(in_blend.stat().st_size / 1048576.0, 2)

    has_acera = bpy.data.objects.get("Acera_Perimetral_Isla_Bismarckia") is not None
    print(f"[topo] Acera_Perimetral_Isla_Bismarckia presente: {has_acera}", flush=True)

    # 1. Subir clip_end a 30,000 m en todas las cámaras
    for cam in bpy.data.cameras:
        if cam.clip_end < 30000.0:
            cam.clip_end = 30000.0
    print(f"[topo] clip_end=30000.0 m aplicado en {len(bpy.data.cameras)} cámaras", flush=True)

    # 2. Reconstruir horizonte con DEM real + texturas + árboles + ciudad baja
    col = _get_or_replace_collection(bpy, "Realismo_Horizonte_SVBC")
    _fade_z18_ortho_edges(bpy)
    _build_real_horizon_geometry(bpy, bmesh, col, dem, assets_dir)

    # 3. Mist atmosférico calibrado
    _setup_calibrated_mist_compositor(bpy)

    # 4. Empacar todo y auditar
    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        print(f"[topo] WARN pack_all: {e}", flush=True)

    unpacked = [
        img.name for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None and img.users > 0
    ]
    webp_imgs = [
        img.name for img in bpy.data.images
        if img.name.lower().endswith(".webp") or (img.filepath and img.filepath.lower().endswith(".webp"))
    ]
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    size_after_mb = round(out_blend.stat().st_size / 1048576.0, 2)
    print(
        f"[topo] LISTO | {size_before_mb:.1f} -> {size_after_mb:.1f} MB | "
        f"unpacked={len(unpacked)} | webp={len(webp_imgs)} | {time.time() - t0:.1f}s",
        flush=True,
    )
    if unpacked:
        print(f"[topo] WARN unpacked={unpacked}", flush=True)
    if webp_imgs:
        print(f"[topo] WARN webp={webp_imgs}", flush=True)
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_blend = Path(args.input).resolve() if args.input else MASTER_REALISMO
    dem_json = Path(args.dem_json).resolve() if args.dem_json else DEM_JSON_DEFAULT
    assets_dir = Path(args.assets_dir).resolve() if args.assets_dir else PH_MTN_DIR
    if not dem_json.is_file():
        print("[controller] Falta DEM JSON; ejecutando --prepare-assets primero...", flush=True)
        prepare_assets()

    with tempfile.TemporaryDirectory(prefix="iuac_topo_") as tmp_dir:
        tmp_out = Path(tmp_dir) / in_blend.name
        cmd = [
            str(DEFAULT_BLENDER), "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--blender-worker",
            "--input", str(in_blend),
            "--output", str(tmp_out),
            "--dem-json", str(dem_json),
            "--assets-dir", str(assets_dir),
        ]
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file():
            return 1
        part = in_blend.with_name(f"{in_blend.name}.part")
        part.unlink(missing_ok=True)
        shutil.copy2(tmp_out, part)
        os.replace(str(part), str(in_blend))
        print(f"[controller] Guardado atómico -> {in_blend} ({in_blend.stat().st_size / 1048576.0:.1f} MB)", flush=True)
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--prepare-assets", action="store_true")
    p.add_argument("--blender-worker", action="store_true")
    p.add_argument("--input", default="")
    p.add_argument("--output", default="")
    p.add_argument("--dem-json", default=str(DEM_JSON_DEFAULT))
    p.add_argument("--assets-dir", default=str(PH_MTN_DIR))
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.prepare_assets:
        raise SystemExit(prepare_assets())
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller(a))
