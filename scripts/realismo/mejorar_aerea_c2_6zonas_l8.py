#!/usr/bin/env python3
"""
scripts/realismo/mejorar_aerea_c2_6zonas_l8.py

Aplica de forma idempotente las 6 mejoras visuales solicitadas por el usuario
sobre `C2_v7_2_aerea_golden_2k.png` en `10_MAESTRO_REALISMO_L8_OPT.blend`
(edicion y guardado exclusivamente en Blender 3.6.23 LTS, 0 CU):

  1. Isla Distribuidor Oeste (`M3_Isla_Distribuidor_Oeste_Base`): reemplaza la
     alfombra verde (`M3_Cesped_Cuidado_PolyHaven`) por tierra natural SVBC y
     poda solo los vertices de `Realismo_Grama3D_Puntos_Hero` dentro de sus
     triangulos superiores reales (+0.15 m).
  2. Zona Tecnica / Combustible SVBC (`ZonaTech_Z1`): oculta los 3 volúmenes
     placeholder crudos (`M4_Edif_Tech_Planta_Nervada`, `Anexo_Rojo`,
     `Subestacion`) y reconstruye en 3D la Planta de Almacenamiento Jet A-1
     (PDVSA Aviacion, OSM ways 914093423/914093425/914093426, rot_z=+35 deg)
     con diques de concreto, 5+2+2 tanques horizontales blancos con casquetes,
     pasarelas amarillas, skid de filtrado, rack aereo de tuberias, edificios
     de operaciones/bombas/valvulas, subestacion con transformadores y garita.
  3. Porton `ZonaTech_Porton_Entrada_*`: cierra completamente la hoja corrediza
     (98.5% del vano entre `gw_pt` y `ge_pt`) con franja amarilla continua.
  4-5. Cercas del Estacionamiento + GSE Sur + Guardia SW: oculta las 5 cercas
     grises antiguas (10 objs) y construye el estandar galvanizado SVBC
     (`ARFF_Cerca_*`) en `Realismo_Cerca_Estacionamiento_SVBC` (SEC_03).
  6. HVAC de Azotea (`Nave_Central_HVAC_Sur_*`, `Gabinete_Negro_Sur`): oculta
     los 5 primitivos y coloca modelos reales gratuitos de BlenderKit
     (`bk_chiller_3fan` CC0 + `bk_vertical_hvac`) en `Realismo_HVAC_Azotea_Hero`
     (SEC_01, excluido de todos los `VL_Interior_*`), con bastidor galvanizado,
     ducteria con bridas, lineas Armaflex y tablero NEMA-4, saneando todas las
     imagenes importadas (`<= 1024 px`, 1-canal L, empaquetadas).

Uso:
  python scripts/realismo/mejorar_aerea_c2_6zonas_l8.py \\
    --input escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \\
    --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \\
    --report-json "04_Trabajo en equipo/00_Integracion_Final/reporte_mejoras_c2_6zonas_l8.json"
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin, resolve_project_root  # noqa: E402

PROJECT_ROOT = resolve_project_root()
MODELS_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "hvac_azotea_l8"
MANIFEST_PATH = MODELS_DIR / "manifest_hvac_azotea_l8.json"
SECTORES_JSON = PROJECT_ROOT / "04_Trabajo en equipo" / "sectores_escena.json"

UA = {"User-Agent": "Mozilla/5.0 Antigravity/1.0 (Planos-IUAC-HVAC-L8)"}
SCENE_UUID = "00000000-0000-0000-0000-000000000001"

BLENDERKIT_HVAC_ASSETS = [
    (
        "bk_chiller_3fan",
        "4fef73c7-443c-4114-b2a2-931374e4bdcb",
        "Commercial Air Conditioning Unit (CC0, 3 fans + copper coils)",
    ),
    (
        "bk_vertical_hvac",
        "dfb4077d-3647-440f-8d6a-cd8c7049b36c",
        "Vertical Top-Discharge HVAC Heat Pump (free royalty_free)",
    ),
]

LOCKED_MATERIALS = (
    "Pared_Estuco_Azul_Aviacion",
    "Int_Terrazzo_PB_Gris",
    "Int_Azul_Liso_PB",
    "Int_Techo_Blanco_Mate",
    "Int_Pared_Blanca_Satin",
    "Int_Zocalo_Gris_Medio",
    "Int_Terrazzo_Escalera_Claro",
    "Int_Gris_Tablero_Medio",
    "Int_Metal_Oscuro",
)

# --- Polilíneas exactas de las 5 cercas a reemplazar ---
FENCE_COL_NAME = "Realismo_Cerca_Estacionamiento_SVBC"
FENCE_PARENT_SEC = "SEC_03_Vialidad_Estacionamiento_y_Accesos"
OLD_FENCE_OBJECTS = (
    "Estac_Oeste_Cerca_Perimetral_Malla_Ciclon",
    "Estac_Oeste_Cerca_Perimetral_Postes_Rieles",
    "Estac_Oeste_Cerca_Este_Norte_Malla_Ciclon",
    "Estac_Oeste_Cerca_Este_Norte_Postes_Rieles",
    "Estac_Oeste_Cerca_Empalme_MiniPlaza_Malla",
    "Estac_Oeste_Cerca_Empalme_MiniPlaza_Postes",
    "Estac_Oeste_Cerca_GSE_Sur_Malla_Ciclon",
    "Estac_Oeste_Cerca_GSE_Sur_Postes_Rieles",
    "Estac_Oeste_Cerca_Guardia_SW_Malla_Ciclon",
    "Estac_Oeste_Cerca_Guardia_SW_Postes_Rieles",
)

# Estándar SVBC (idéntico a mejorar_zona_oeste_arff_y_cerca.py / ARFF_Cerca_*)
RAIL_Z = (0.365, 1.350, 2.445)
POST_TOP_Z = 2.520
MESH_BOT_Z = 0.080
MESH_TOP_Z = 2.445
ARM_LEN = 0.46
BARB_FRACS = (0.33, 0.67, 1.00)

FENCE_SPECS: list[dict[str, Any]] = [
    {
        "id": "Estac_SVBC_Cerca_Empalme_MiniPlaza",
        "pts": [(-15.260, -13.280), (-15.333, -18.014)],
        "curb_z": (0.04, 0.22),
        "ground_z": 0.12,
        "barb_side": 1.0,
        "skip_start": False,
        "skip_end": True,
    },
    {
        "id": "Estac_SVBC_Cerca_Perimetral",
        "pts": [
            (-15.333, -18.014),
            (-6.908, -64.761),
            (-4.982, -68.681),
            (-1.694, -71.137),
            (2.768, -71.654),
            (91.430, -56.182),
            (95.646, -54.203),
            (98.593, -50.826),
            (100.148, -46.482),
            (100.038, -41.929),
            (88.526, 21.942),
            (85.574, 21.410),
        ],
        "curb_z": (0.04, 0.22),
        "ground_z": 0.12,
        "barb_side": 1.0,
        "skip_start": False,
        "skip_end": False,
    },
    {
        "id": "Estac_SVBC_Cerca_Este_Norte",
        "pts": [(75.044, 19.512), (10.120, 7.808)],
        "curb_z": (0.04, 0.22),
        "ground_z": 0.12,
        "barb_side": 1.0,
        "skip_start": False,
        "skip_end": False,
    },
    {
        "id": "Estac_SVBC_Cerca_GSE_Sur",
        "pts": [
            (-17.407, -75.290),
            (-21.552, -66.384),
            (-25.242, -45.914),
            (-30.654, -46.889),
        ],
        "curb_z": (-0.04, 0.18),
        "ground_z": -0.02,
        "barb_side": 1.0,
        "skip_start": True,
        "skip_end": False,
    },
    {
        "id": "Estac_SVBC_Cerca_Guardia_SW",
        "pts": [
            (-32.778, -37.924),
            (-47.639, -40.602),
            (-47.816, -39.618),
        ],
        "curb_z": (-0.04, 0.18),
        "ground_z": -0.02,
        "barb_side": 1.0,
        "skip_start": False,
        "skip_end": False,
    },
]

# --- HVAC Azotea ---
HVAC_COL_NAME = "Realismo_HVAC_Azotea_Hero"
HVAC_PARENT_SEC = "SEC_01_Edificio_IUAC_Fachada_y_Estructura"
OLD_HVAC_OBJECTS = (
    "Nave_Central_HVAC_Sur_Base",
    "Nave_Central_HVAC_Sur_Plenum",
    "Nave_Central_HVAC_Sur_Caja_O",
    "Nave_Central_HVAC_Sur_Ducto_E",
    "Nave_Central_Gabinete_Negro_Sur",
)

# --- ZonaTech Z1 ---
ZTECH_COL_NAME = "Realismo_Zona_Tecnica_Subestacion"
ZTECH_PARENT_SEC = "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves"
OLD_Z1_PLACEHOLDERS = (
    "M4_Edif_Tech_Planta_Nervada",
    "M4_Edif_Tech_Anexo_Rojo",
    "M4_Edif_Tech_Subestacion",
)
REBUILD_Z1_PREFIXES = (
    "ZonaTech_Z1_Terreno_3D",
    "ZonaTech_Z1_Patios_Concreto",
    "ZonaTech_Z1_Losa_Elevada",
    "ZonaTech_Z1_Equipos_3D",
    "ZonaTech_Z1_Dique_",
    "ZonaTech_Z1_Edificios_",
    "ZonaTech_Porton_Entrada_",
)

ZONE1_POLY: list[tuple[float, float]] = [
    (23.2, -85.8),
    (29.5, -80.0),
    (44.0, -76.5),
    (64.0, -73.0),
    (86.0, -70.0),
    (106.0, -68.5),
    (120.0, -75.0),
    (122.0, -96.0),
    (116.5, -114.5),
    (101.0, -127.0),
    (88.0, -138.0),
    (71.5, -143.0),
    (56.5, -129.0),
    (44.0, -112.5),
    (32.5, -97.5),
]
ZONE2_POLY: list[tuple[float, float]] = [
    (-3.5, -88.5),
    (12.2, -90.5),
    (24.5, -106.5),
    (35.5, -121.0),
    (44.0, -135.5),
    (22.0, -138.5),
    (-3.5, -124.0),
]

ASPHALT_GUARD_NAMES = (
    "B3_SEG09C_CORR08_Via_SW_SENIAT_Asfalto",
    "Asfalto_Lotes_Oeste_y_Perimetral",
    "Asfalto_Explanada_Guardia_Oeste",
    "INTB_SENIAT_ARFF_Losa",
    "M3_Av_Aeropuerto_Calzada_Norte",
    "M3_Av_Aeropuerto_Calzada_Sur",
    "M3_Av_Aeropuerto_Ramal_SO",
)

NORMAL_OR_ORM_RE = re.compile(
    r"(?:^|[_\-\s.])(nor(?:m(?:al)?)?(?:_?gl|_?dx)?|nrm\d*|orm|arm)(?:[_\-\s.]|$|\d)|roughn.*metal|metal.*roughn",
    re.I,
)


# ==============================================================================
# FASE A — Descarga y Saneamiento BlenderKit (Python del sistema)
# ==============================================================================
def _http_get_bytes(url: str, timeout: int = 120) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _http_get_json(url: str, timeout: int = 30) -> dict[str, Any]:
    return json.loads(_http_get_bytes(url, timeout=timeout).decode("utf-8"))


def _cap_image_file(path: Path, max_dim: int = 1024) -> tuple[int, int]:
    from PIL import Image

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
    """Reescala imágenes incrustadas a <= max_dim y convierte WebP->JPEG/PNG (Blender 3.6.23)."""
    import struct
    from PIL import Image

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
    img_bv_idx: dict[int, dict[str, Any]] = {}
    for im_meta in images:
        bv_i = im_meta.get("bufferView")
        if bv_i is not None:
            img_bv_idx[bv_i] = im_meta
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

    new_blob = bytearray()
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
                print(f"[HVAC_DL WARN] {glb_path.name} bv={idx}: {exc}", flush=True)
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


def download_blenderkit_hvac_assets() -> list[dict[str, Any]]:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, Any]] = []
    for slug, asset_base_id, uso in BLENDERKIT_HVAC_ASSETS:
        dst_dir = MODELS_DIR / slug
        dst_dir.mkdir(parents=True, exist_ok=True)
        cached = sorted(
            p for p in dst_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in (".glb", ".gltf", ".blend")
        )
        if cached:
            mf = cached[0]
            print(f"[BK CACHE] {slug}: {mf.name} ({mf.stat().st_size // 1024} KB)", flush=True)
            entries.append({
                "id": slug,
                "assetBaseId": asset_base_id,
                "use": uso,
                "model_file": str(mf.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                "size_bytes": mf.stat().st_size,
                "cached": True,
            })
            continue

        meta = _http_get_json(f"https://www.blenderkit.com/api/v1/search/?query=asset_base_id:{asset_base_id}")
        results = meta.get("results", [])
        if not results:
            raise RuntimeError(f"BlenderKit sin resultados para {slug} ({asset_base_id})")
        res = results[0]
        name = res.get("name", slug)
        files = res.get("files", [])
        preferred: list[tuple[str, str]] = []
        for want in ("gltf_godot", "gltf", "resolution_1K", "blend"):
            for f in files:
                if f.get("fileType") == want and f.get("downloadUrl"):
                    preferred.append((want, f["downloadUrl"]))
        if not preferred:
            raise RuntimeError(f"Sin downloadUrl compatible para {slug} ({asset_base_id})")

        last_err: Exception | None = None
        got: dict[str, Any] | None = None
        for ftype, dl_url in preferred:
            try:
                sep = "&" if "?" in dl_url else "?"
                resolved = _http_get_json(dl_url + f"{sep}scene_uuid={SCENE_UUID}")
                file_url = resolved.get("filePath")
                if not file_url:
                    raise RuntimeError("Respuesta sin filePath")
                print(f"[BK DL] {slug} ({name}) [{ftype}]...", flush=True)
                raw = _http_get_bytes(file_url, timeout=180)
                parsed_name = Path(urllib.parse.urlparse(file_url).path).name
                model_file: Path | None = None
                capped = 0
                if raw[:4] == b"glTF":
                    model_file = dst_dir / f"{slug}.glb"
                    model_file.write_bytes(raw)
                    capped = _cap_glb_textures(model_file, 1024)
                elif raw[:2] == b"PK":
                    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                        zf.extractall(dst_dir)
                    for img_f in dst_dir.rglob("*"):
                        if img_f.is_file() and img_f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                            _cap_image_file(img_f, 1024)
                            capped += 1
                    cands = sorted(
                        p for p in dst_dir.rglob("*")
                        if p.is_file() and p.suffix.lower() in (".glb", ".gltf", ".blend")
                    )
                    if cands:
                        model_file = cands[0]
                else:
                    ext = ".blend" if (parsed_name.lower().endswith(".blend") or raw[:7] == b"BLENDER") else ".bin"
                    model_file = dst_dir / f"{slug}{ext}"
                    model_file.write_bytes(raw)
                if model_file is None or model_file.stat().st_size < 1024:
                    raise RuntimeError("Archivo descargado invalido o vacio")
                got = {
                    "id": slug,
                    "name": name,
                    "assetBaseId": asset_base_id,
                    "fileType": ftype,
                    "license": res.get("license", "free"),
                    "source": f"https://www.blenderkit.com/get-blenderkit/{asset_base_id}/",
                    "use": uso,
                    "model_file": str(model_file.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                    "size_bytes": model_file.stat().st_size,
                    "textures_capped_to_1k": capped,
                    "cached": False,
                }
                print(
                    f"[BK OK] {slug} -> {model_file.name} ({model_file.stat().st_size // 1024} KB, "
                    f"type={ftype}, tex_capped={capped})",
                    flush=True,
                )
                break
            except Exception as exc:
                last_err = exc
                print(f"[BK WARN] {slug} [{ftype}] fallo: {exc}", flush=True)
        if got is None:
            raise RuntimeError(f"Fallaron todos los formatos para {slug}: {last_err}")
        entries.append(got)

    manifest = {
        "schema": "hvac_azotea_l8_v1",
        "max_tex_px": 1024,
        "assets": entries,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return entries


# ==============================================================================
# UTILIDADES GEOMETRICAS Y DE INTEGRIDAD (DENTRO DE BLENDER)
# ==============================================================================
def _point_in_poly_2d(px: float, py: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) if abs(yj - yi) > 1e-12 else 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _point_in_tri_2d_margin(
    px: float,
    py: float,
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
    margin: float = 0.15,
) -> bool:
    # Prueba punto-en-triangulo expandiendo ligeramente el triangulo desde su centroide
    cx = (a[0] + b[0] + c[0]) / 3.0
    cy = (a[1] + b[1] + c[1]) / 3.0

    def _expand(p: tuple[float, float]) -> tuple[float, float]:
        dx, dy = p[0] - cx, p[1] - cy
        d = math.hypot(dx, dy)
        if d < 1e-6:
            return p
        return (p[0] + dx / d * margin, p[1] + dy / d * margin)

    ea, eb, ec = _expand(a), _expand(b), _expand(c)
    d1 = (px - eb[0]) * (ea[1] - eb[1]) - (ea[0] - eb[0]) * (py - eb[1])
    d2 = (px - ec[0]) * (eb[1] - ec[1]) - (eb[0] - ec[0]) * (py - ec[1])
    d3 = (px - ea[0]) * (ec[1] - ea[1]) - (ec[0] - ea[0]) * (py - ea[1])
    has_neg = (d1 < 0) or (d2 < 0) or (d3 < 0)
    has_pos = (d1 > 0) or (d2 > 0) or (d3 > 0)
    return not (has_neg and has_pos)


def _centroid(poly: list[tuple[float, float]]) -> tuple[float, float]:
    n = float(len(poly))
    return (sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n)


def _pseudo_noise(x: float, y: float) -> float:
    return (
        0.50 * math.sin(x * 0.14 + y * 0.11)
        + 0.30 * math.cos(x * 0.29 - y * 0.23)
        + 0.20 * math.sin(x * 0.53 + y * 0.47)
    )


def _build_bvh_from_objects(objs: list[Any]) -> tuple[Any, int]:
    from mathutils.bvhtree import BVHTree

    verts: list[Any] = []
    polys: list[tuple[int, int, int]] = []
    off = 0
    for o in objs:
        if o is None or o.type != "MESH" or not o.data or len(o.data.vertices) == 0:
            continue
        mw = o.matrix_world
        me = o.data
        for v in me.vertices:
            verts.append(mw @ v.co)
        for p in me.polygons:
            vs = [off + vi for vi in p.vertices]
            if len(vs) == 3:
                polys.append((vs[0], vs[1], vs[2]))
            elif len(vs) > 3:
                for k in range(1, len(vs) - 1):
                    polys.append((vs[0], vs[k], vs[k + 1]))
        off += len(me.vertices)
    if not polys:
        return None, 0
    return BVHTree.FromPolygons(verts, polys), len(polys)


def _hits_bvh_xy(bvh: Any, x: float, y: float, radius: float = 0.0) -> bool:
    from mathutils import Vector

    if bvh is None:
        return False
    down = Vector((0.0, 0.0, -1.0))
    offsets = [(0.0, 0.0)]
    if radius > 0.0:
        offsets += [
            (radius, 0.0), (-radius, 0.0), (0.0, radius), (0.0, -radius),
            (radius * 0.707, radius * 0.707), (-radius * 0.707, radius * 0.707),
            (radius * 0.707, -radius * 0.707), (-radius * 0.707, -radius * 0.707),
        ]
    for dx, dy in offsets:
        loc, _norm, _idx, _dist = bvh.ray_cast(Vector((x + dx, y + dy, 10.0)), down, 15.0)
        if loc is not None:
            return True
    return False


def _retract_from_asphalt(
    pt: tuple[float, float],
    target_xy: tuple[float, float],
    asphalt_bvh: Any,
    min_clr: float = 0.65,
    step_m: float = 0.5,
    max_steps: int = 16,
) -> tuple[float, float]:
    px, py = pt
    if asphalt_bvh is None or not _hits_bvh_xy(asphalt_bvh, px, py, radius=min_clr):
        return (px, py)
    dx, dy = target_xy[0] - px, target_xy[1] - py
    dist = math.hypot(dx, dy)
    if dist < 1e-3:
        return (px, py)
    ux, uy = dx / dist, dy / dist
    for step in range(1, max_steps + 1):
        cx, cy = px + ux * (step * step_m), py + uy * (step * step_m)
        if not _hits_bvh_xy(asphalt_bvh, cx, cy, radius=min_clr):
            return (round(cx, 3), round(cy, 3))
    return (px, py)


def _ensure_collection_single_parent(bpy: Any, col_name: str, parent_name: str, clear_existing: bool = True) -> Any:
    parent = bpy.data.collections.get(parent_name) or bpy.context.scene.collection
    col = bpy.data.collections.get(col_name)
    if col is None:
        col = bpy.data.collections.new(col_name)
    elif clear_existing:
        for o in list(col.objects):
            data = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if data is not None and data.users == 0 and isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
    if col.name not in parent.children:
        parent.children.link(col)
    for par in [bpy.context.scene.collection] + list(bpy.data.collections):
        if par != parent and par != col and col.name in par.children:
            par.children.unlink(col)
    col.hide_viewport = False
    col.hide_render = False
    return col


def _get_or_make_pbr(
    bpy: Any,
    name: str,
    rgba: tuple[float, float, float, float],
    rough: float = 0.45,
    met: float = 0.0,
    spec: float = 0.5,
) -> Any:
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = met
    sp = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if sp is not None:
        sp.default_value = spec
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _make_chainlink_mat(bpy: Any) -> Any:
    mat = bpy.data.materials.get("Mat_Cerca_Airside_Malla_Ciclon")
    if mat is not None:
        if hasattr(mat, "blend_method"):
            mat.blend_method = "CLIP"
        return mat
    mat = bpy.data.materials.new("Mat_Cerca_Airside_Malla_Ciclon")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    bsdf.inputs["Base Color"].default_value = (0.18, 0.19, 0.20, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.52
    bsdf.inputs["Roughness"].default_value = 0.48
    uv = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(45.0))
    mp.inputs["Scale"].default_value = (9.5, 9.5, 1.0)
    brk = nt.nodes.new("ShaderNodeTexBrick")
    brk.offset = 0.0
    brk.inputs["Scale"].default_value = 1.0
    brk.inputs["Brick Width"].default_value = 0.85
    brk.inputs["Row Height"].default_value = 0.85
    brk.inputs["Mortar Size"].default_value = 0.048
    brk.inputs["Mortar Smooth"].default_value = 0.01
    brk.inputs["Color1"].default_value = (0.0, 0.0, 0.0, 1.0)
    brk.inputs["Color2"].default_value = (0.0, 0.0, 0.0, 1.0)
    brk.inputs["Mortar"].default_value = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], brk.inputs["Vector"])
    nt.links.new(brk.outputs["Fac"], bsdf.inputs["Alpha"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    if hasattr(mat, "blend_method"):
        mat.blend_method = "CLIP"
    return mat


def _add_tube(bm: Any, p_a: tuple[float, float, float], p_b: tuple[float, float, float], radius: float, segs: int = 8, mat_idx: int = 0) -> None:
    import bmesh
    from mathutils import Matrix, Vector, Vector

    va, vb = Vector(p_a), Vector(p_b)
    dv = vb - va
    length = dv.length
    if length < 1e-4:
        return
    mid = (va + vb) * 0.5
    rot = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized()).to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=length
    )
    bmesh.ops.transform(bm, matrix=Matrix.Translation(mid) @ rot, verts=ret["verts"])
    vset = set(ret["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx


def _add_box_xf(bm: Any, cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, xf: Any | None = None, mat_idx: int = 0) -> None:
    import bmesh
    from mathutils import Matrix, Vector

    ret = bmesh.ops.create_cube(bm, size=1.0)
    m = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
    if xf is not None:
        m = xf @ m
    bmesh.ops.transform(bm, matrix=m, verts=ret["verts"])
    vset = set(ret["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx


def _add_box_seg(bm: Any, ax: float, ay: float, bx: float, by: float, hw: float, z0: float, z1: float, mat_idx: int = 0) -> None:
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    if length < 1e-4:
        return
    nx, ny = -dy / length * hw, dx / length * hw
    pts = [
        (ax - nx, ay - ny, z0), (ax + nx, ay + ny, z0), (bx + nx, by + ny, z0), (bx - nx, by - ny, z0),
        (ax - nx, ay - ny, z1), (ax + nx, ay + ny, z1), (bx + nx, by + ny, z1), (bx - nx, by - ny, z1),
    ]
    vs = [bm.verts.new(p) for p in pts]
    for fi in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        f = bm.faces.new([vs[k] for k in fi])
        f.material_index = mat_idx


def _add_chainlink_panel(bm: Any, uv_layer: Any, ax: float, ay: float, bx: float, by: float, z0: float, z1: float, u_start: float) -> float:
    length = math.hypot(bx - ax, by - ay)
    if length < 1e-4:
        return u_start
    h = z1 - z0
    v0 = bm.verts.new((ax, ay, z0))
    v1 = bm.verts.new((bx, by, z0))
    v2 = bm.verts.new((bx, by, z1))
    v3 = bm.verts.new((ax, ay, z1))
    f = bm.faces.new((v0, v1, v2, v3))
    for lp, uv in zip(f.loops, ((u_start, 0.0), (u_start + length, 0.0), (u_start + length, h), (u_start, h))):
        lp[uv_layer].uv = uv
    return u_start + length


def _finalize_bm(bpy: Any, col: Any, name: str, bm: Any, mats: list[Any], recalc: bool = True) -> Any:
    import bmesh

    if recalc and len(bm.faces) > 0:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        if m is not None:
            me.materials.append(m)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def _snapshot_mat_sig(mat: Any) -> str:
    if mat is None or not mat.use_nodes or not mat.node_tree:
        return "MISSING"
    nt = mat.node_tree
    nodes = sorted(
        (n.name, n.bl_idname, getattr(getattr(n, "image", None), "name", None))
        for n in nt.nodes
    )
    links = sorted(
        (lk.from_node.name, lk.from_socket.name, lk.to_node.name, lk.to_socket.name)
        for lk in nt.links
    )
    return json.dumps({"nodes": nodes, "links": links}, sort_keys=True)


def _mat_matrix_flat(obj: Any) -> list[float] | None:
    if obj is None:
        return None
    return [float(v) for row in obj.matrix_world for v in row]


# ==============================================================================
# 1. COMENTARIO 1 (IMAGEN 0): Isla Distribuidor Oeste -> Tierra natural
# ==============================================================================
def aplicar_isla_distribuidor_tierra(bpy: Any) -> dict[str, Any]:
    import bmesh

    isla = bpy.data.objects.get("M3_Isla_Distribuidor_Oeste_Base")
    if isla is None or isla.type != "MESH":
        raise RuntimeError("No se encontro M3_Isla_Distribuidor_Oeste_Base")

    base_mat = (
        bpy.data.materials.get("Mat_Suelo_Terroso_PolyHaven_SVBC")
        or bpy.data.materials.get("Mat_ARFF_Suelo_Compuesto_PH2K")
    )
    mat_name = "Mat_Isla_Distribuidor_Tierra_SVBC"
    old = bpy.data.materials.get(mat_name)
    if old is not None:
        bpy.data.materials.remove(old, do_unlink=True)
    if base_mat is not None:
        mat_soil = base_mat.copy()
        mat_soil.name = mat_name
        # Suavizar repeticion con escala world ligeramente mas amplia si tiene Mapping
        if mat_soil.use_nodes and mat_soil.node_tree:
            for n in mat_soil.node_tree.nodes:
                if n.type == "MAPPING":
                    sx, sy, sz = n.inputs["Scale"].default_value
                    # Mantener escala equilibrada sin franjas de alfombra
                    if max(abs(sx), abs(sy)) > 0.45:
                        n.inputs["Scale"].default_value = (0.18, 0.18, 0.18)
                elif n.type == "BSDF_PRINCIPLED":
                    n.inputs["Roughness"].default_value = max(0.84, float(n.inputs["Roughness"].default_value))
    else:
        mat_soil = _get_or_make_pbr(bpy, mat_name, (0.31, 0.21, 0.12, 1.0), rough=0.92, met=0.0, spec=0.25)

    # Reescribir UVs planares en escala mundo (0.22 m^-1) sobre la malla
    me = isla.data
    mw = isla.matrix_world
    bm = bmesh.new()
    bm.from_mesh(me)
    uv_layer = bm.loops.layers.uv.active or bm.loops.layers.uv.new("UVMap")
    top_tris: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float]]] = []
    for f in bm.faces:
        for lp in f.loops:
            wp = mw @ lp.vert.co
            lp[uv_layer].uv = (wp.x * 0.22, wp.y * 0.22)
        if f.normal.z > 0.5 and len(f.verts) >= 3:
            pts = [( (mw @ v.co).x, (mw @ v.co).y ) for v in f.verts]
            for k in range(1, len(pts) - 1):
                top_tris.append((pts[0], pts[k], pts[k + 1]))
    bm.to_mesh(me)
    bm.free()
    me.update()

    isla.data.materials.clear()
    isla.data.materials.append(mat_soil)

    # Podar SOLO los vertices de Realismo_Grama3D_Puntos_Hero dentro de los triangulos reales (+0.15 m)
    pruned_pts = 0
    grama_pts = bpy.data.objects.get("Realismo_Grama3D_Puntos_Hero")
    if grama_pts is not None and grama_pts.type == "MESH" and top_tris:
        gmw = grama_pts.matrix_world
        gbm = bmesh.new()
        gbm.from_mesh(grama_pts.data)
        to_del = []
        for v in gbm.verts:
            wp = gmw @ v.co
            if 103.5 <= wp.x <= 145.0 and -35.0 <= wp.y <= 29.0:
                if any(_point_in_tri_2d_margin(wp.x, wp.y, a, b, c, margin=0.15) for a, b, c in top_tris):
                    to_del.append(v)
        pruned_pts = len(to_del)
        if to_del:
            bmesh.ops.delete(gbm, geom=to_del, context="VERTS")
            gbm.to_mesh(grama_pts.data)
            grama_pts.data.update()
        gbm.free()

    print(
        f"[C2_Z1_ISLA] mat={mat_soil.name} tris={len(top_tris)} grama3d_pts_pruned={pruned_pts}",
        flush=True,
    )
    return {
        "object": isla.name,
        "material": mat_soil.name,
        "top_tris": len(top_tris),
        "grama3d_pts_pruned": pruned_pts,
    }


# ==============================================================================
# 2 & 3. COMENTARIOS 2 Y 3 (IMAGENES 1 Y 2): Planta Jet A-1 PDVSA + Subestacion
#        y cierre total del porton ZonaTech_Porton_Entrada_*
# ==============================================================================
def _add_horizontal_tank_local(
    bm_body: Any,
    bm_trim: Any,
    bm_saddle: Any,
    cx: float,
    cy: float,
    z_axis: float,
    cyl_len: float,
    radius: float,
    xf: Any,
    *,
    body_mat: int = 0,
    stripe_mat: int = 1,
    trim_mat: int = 0,
    sad_mat: int = 0,
    cap_mat: int = 0,
    add_manway: bool = True,
    add_vent: bool = True,
) -> None:
    """Tanque horizontal cilíndrico con casquetes semielípticos, cunas, franja y boca de visita."""
    import bmesh
    from mathutils import Matrix, Vector

    # Cilindro horizontal alineado a eje local X (length along X)
    rot_x = Matrix.Rotation(math.radians(90.0), 4, "Y")
    ret = bmesh.ops.create_cone(
        bm_body, cap_ends=False, cap_tris=False, segments=20,
        radius1=radius, radius2=radius, depth=cyl_len,
    )
    bmesh.ops.transform(bm_body, matrix=xf @ Matrix.Translation((cx, cy, z_axis)) @ rot_x, verts=ret["verts"])
    vset = set(ret["verts"])
    for f in bm_body.faces:
        if all(v in vset for v in f.verts):
            f.material_index = body_mat

    # Casquetes semielípticos en ambos extremos
    head_len = radius * 0.58
    for sgn in (-1.0, 1.0):
        ret_h = bmesh.ops.create_uvsphere(bm_body, u_segments=16, v_segments=8, radius=1.0)
        bmesh.ops.transform(
            bm_body,
            matrix=xf @ Matrix.Translation((cx + sgn * cyl_len * 0.5, cy, z_axis)) @ Matrix.Diagonal((head_len, radius, radius, 1.0)),
            verts=ret_h["verts"],
        )
        vh = set(ret_h["verts"])
        for f in bm_body.faces:
            if all(v in vh for v in f.verts):
                f.material_index = cap_mat

    # Franja institucional roja/azul en el tercio medio
    ret_st = bmesh.ops.create_cone(
        bm_body, cap_ends=False, cap_tris=False, segments=20,
        radius1=radius + 0.015, radius2=radius + 0.015, depth=cyl_len * 0.14,
    )
    bmesh.ops.transform(bm_body, matrix=xf @ Matrix.Translation((cx, cy, z_axis)) @ rot_x, verts=ret_st["verts"])
    vs = set(ret_st["verts"])
    for f in bm_body.faces:
        if all(v in vs for v in f.verts):
            f.material_index = stripe_mat

    # 2 Cunas de concreto armado apoyadas en piso local Z=0.0
    for sx_off in (-cyl_len * 0.30, cyl_len * 0.30):
        _add_box_xf(bm_saddle, cx + sx_off, cy, 0.5 * (z_axis - radius * 0.58), 0.65, radius * 1.92, max(0.35, z_axis - radius * 0.58), xf=xf, mat_idx=sad_mat)

    if add_manway:
        mw_x = cx - cyl_len * 0.18
        ret_m = bmesh.ops.create_cone(
            bm_trim, cap_ends=True, cap_tris=False, segments=12,
            radius1=0.34, radius2=0.34, depth=0.36,
        )
        bmesh.ops.transform(bm_trim, matrix=xf @ Matrix.Translation((mw_x, cy, z_axis + radius + 0.10)), verts=ret_m["verts"])
        vm = set(ret_m["verts"])
        for f in bm_trim.faces:
            if all(v in vm for v in f.verts):
                f.material_index = trim_mat
    if add_vent:
        vx = cx + cyl_len * 0.32
        p0 = xf @ Vector((vx, cy, z_axis + radius - 0.05))
        p1 = xf @ Vector((vx, cy, z_axis + radius + 1.05))
        _add_tube(bm_trim, (p0.x, p0.y, p0.z), (p1.x, p1.y, p1.z), 0.045, segs=8, mat_idx=trim_mat)


def _add_dike_enclosure(
    bm_conc: Any,
    bm_yel: Any,
    bm_galv: Any,
    w_x: float,
    w_y: float,
    wall_h: float,
    xf: Any,
    floor_z: float = 0.04,
) -> None:
    """Dique de contención de concreto armado con albardilla y escalera metálica de sobrepaso."""
    from mathutils import Vector

    t = 0.32
    # Piso interno de concreto (evita Z-fighting: floor_z >= 0.04 sobre losa operativa Z=0.12 -> Z=0.16!)
    _add_box_xf(bm_conc, 0.0, 0.0, floor_z * 0.5, w_x, w_y, floor_z, xf=xf, mat_idx=0)
    # 4 muros perimetrales + albardilla superior
    _add_box_xf(bm_conc, 0.0, -w_y * 0.5 + t * 0.5, wall_h * 0.5, w_x, t, wall_h, xf=xf, mat_idx=0)
    _add_box_xf(bm_conc, 0.0, w_y * 0.5 - t * 0.5, wall_h * 0.5, w_x, t, wall_h, xf=xf, mat_idx=0)
    _add_box_xf(bm_conc, -w_x * 0.5 + t * 0.5, 0.0, wall_h * 0.5, t, w_y - 2 * t, wall_h, xf=xf, mat_idx=0)
    _add_box_xf(bm_conc, w_x * 0.5 - t * 0.5, 0.0, wall_h * 0.5, t, w_y - 2 * t, wall_h, xf=xf, mat_idx=0)
    # Albardilla/borde superior ligeramente más ancho
    _add_box_xf(bm_conc, 0.0, -w_y * 0.5 + t * 0.5, wall_h + 0.04, w_x + 0.08, t + 0.08, 0.08, xf=xf, mat_idx=0)
    _add_box_xf(bm_conc, 0.0, w_y * 0.5 - t * 0.5, wall_h + 0.04, w_x + 0.08, t + 0.08, 0.08, xf=xf, mat_idx=0)
    _add_box_xf(bm_conc, -w_x * 0.5 + t * 0.5, 0.0, wall_h + 0.04, t + 0.08, w_y + 0.08, 0.08, xf=xf, mat_idx=0)
    _add_box_xf(bm_conc, w_x * 0.5 - t * 0.5, 0.0, wall_h + 0.04, t + 0.08, w_y + 0.08, 0.08, xf=xf, mat_idx=0)

    # Escalera metálica de sobrepaso en lado -Y (con barandas amarillas)
    for sx_off in (-0.42, 0.42):
        # Lado exterior
        p0 = xf @ Vector((sx_off, -w_y * 0.5 - 1.15, 0.0))
        p1 = xf @ Vector((sx_off, -w_y * 0.5 + 0.05, wall_h + 0.08))
        p2 = xf @ Vector((sx_off, -w_y * 0.5 + 0.35, wall_h + 0.08))
        p3 = xf @ Vector((sx_off, -w_y * 0.5 + 1.45, floor_z))
        _add_tube(bm_galv, (p0.x, p0.y, p0.z), (p1.x, p1.y, p1.z), 0.032, segs=6)
        _add_tube(bm_galv, (p1.x, p1.y, p1.z), (p2.x, p2.y, p2.z), 0.032, segs=6)
        _add_tube(bm_galv, (p2.x, p2.y, p2.z), (p3.x, p3.y, p3.z), 0.032, segs=6)
        # Baranda amarilla superior
        h0 = xf @ Vector((sx_off, -w_y * 0.5 - 1.15, 0.96))
        h1 = xf @ Vector((sx_off, -w_y * 0.5 + 0.05, wall_h + 1.04))
        h2 = xf @ Vector((sx_off, -w_y * 0.5 + 0.35, wall_h + 1.04))
        h3 = xf @ Vector((sx_off, -w_y * 0.5 + 1.45, floor_z + 0.96))
        _add_tube(bm_yel, (h0.x, h0.y, h0.z), (h1.x, h1.y, h1.z), 0.020, segs=6)
        _add_tube(bm_yel, (h1.x, h1.y, h1.z), (h2.x, h2.y, h2.z), 0.020, segs=6)
        _add_tube(bm_yel, (h2.x, h2.y, h2.z), (h3.x, h3.y, h3.z), 0.020, segs=6)
        for p_bot, p_top in ((p0, h0), (p1, h1), (p2, h2), (p3, h3)):
            _add_tube(bm_yel, (p_bot.x, p_bot.y, p_bot.z), (p_top.x, p_top.y, p_top.z), 0.018, segs=6)
    for k in range(1, 6):
        t_s = k / 6.0
        sy_out = (-w_y * 0.5 - 1.15) + t_s * 1.20
        sy_in = (-w_y * 0.5 + 0.35) + t_s * 1.10
        sz_out = t_s * (wall_h + 0.08)
        sz_in = (wall_h + 0.08) - t_s * (wall_h + 0.08 - floor_z)
        _add_box_xf(bm_galv, 0.0, sy_out, sz_out, 0.84, 0.22, 0.035, xf=xf)
        _add_box_xf(bm_galv, 0.0, sy_in, sz_in, 0.84, 0.22, 0.035, xf=xf)


def _add_building_box_detailed(
    bm_wall: Any,
    bm_roof: Any,
    bm_trim: Any,
    bm_glass: Any,
    w_x: float,
    w_y: float,
    h: float,
    xf: Any,
    *,
    gabled_ridge_h: float = 0.0,
    zocalo_h: float = 0.55,
    roof_mat_idx: int = 0,
    parapet_h: float = 0.26,
) -> None:
    """Edificio industrial realista con zócalo, muros, ventanas con marco/alfeizar, puerta y techo."""
    # Zócalo inferior oscuro
    _add_box_xf(bm_trim, 0.0, 0.0, zocalo_h * 0.5, w_x + 0.04, w_y + 0.04, zocalo_h, xf=xf, mat_idx=1)
    # Cuerpo principal
    _add_box_xf(bm_wall, 0.0, 0.0, zocalo_h + (h - zocalo_h) * 0.5, w_x, w_y, h - zocalo_h, xf=xf, mat_idx=0)
    if gabled_ridge_h > 0.05:
        from mathutils import Vector
        # Techo a dos aguas con alero de 0.35 m
        ox, oy = w_x * 0.5 + 0.35, w_y * 0.5 + 0.35
        pts = [
            (-ox, -oy, h), (ox, -oy, h), (ox, oy, h), (-ox, oy, h),
            (-ox, 0.0, h + gabled_ridge_h), (ox, 0.0, h + gabled_ridge_h),
        ]
        vs = [bm_roof.verts.new(xf @ Vector(p)) for p in pts]
        for fi in ((0, 1, 5, 4), (4, 5, 2, 3), (0, 4, 3), (1, 2, 5), (0, 3, 2, 1)):
            f = bm_roof.faces.new([vs[k] for k in fi])
            f.material_index = roof_mat_idx
        # Caballete galvanizado
        _add_box_xf(bm_trim, 0.0, 0.0, h + gabled_ridge_h + 0.04, w_x + 0.74, 0.28, 0.10, xf=xf, mat_idx=0)
    else:
        # Losa superior + pretil + albardilla galvanizada
        _add_box_xf(bm_roof, 0.0, 0.0, h + 0.05, w_x + 0.12, w_y + 0.12, 0.10, xf=xf, mat_idx=roof_mat_idx)
        pt = 0.20
        _add_box_xf(bm_wall, 0.0, -w_y * 0.5 + pt * 0.5, h + 0.10 + parapet_h * 0.5, w_x, pt, parapet_h, xf=xf, mat_idx=0)
        _add_box_xf(bm_wall, 0.0, w_y * 0.5 - pt * 0.5, h + 0.10 + parapet_h * 0.5, w_x, pt, parapet_h, xf=xf, mat_idx=0)
        _add_box_xf(bm_wall, -w_x * 0.5 + pt * 0.5, 0.0, h + 0.10 + parapet_h * 0.5, pt, w_y - 2 * pt, parapet_h, xf=xf, mat_idx=0)
        _add_box_xf(bm_wall, w_x * 0.5 - pt * 0.5, 0.0, h + 0.10 + parapet_h * 0.5, pt, w_y - 2 * pt, parapet_h, xf=xf, mat_idx=0)
        _add_box_xf(bm_trim, 0.0, -w_y * 0.5 + pt * 0.5, h + 0.12 + parapet_h, w_x + 0.06, pt + 0.06, 0.06, xf=xf, mat_idx=0)
        _add_box_xf(bm_trim, 0.0, w_y * 0.5 - pt * 0.5, h + 0.12 + parapet_h, w_x + 0.06, pt + 0.06, 0.06, xf=xf, mat_idx=0)
        _add_box_xf(bm_trim, -w_x * 0.5 + pt * 0.5, 0.0, h + 0.12 + parapet_h, pt + 0.06, w_y + 0.06, 0.06, xf=xf, mat_idx=0)
        _add_box_xf(bm_trim, w_x * 0.5 - pt * 0.5, 0.0, h + 0.12 + parapet_h, pt + 0.06, w_y + 0.06, 0.06, xf=xf, mat_idx=0)

    # Ventanas con marco de aluminio + visera en fachadas ±Y
    n_win = max(1, int(w_x // 3.4))
    for sgn_y in (-1.0, 1.0):
        fy = sgn_y * (w_y * 0.5 + 0.02)
        for iw in range(n_win):
            wx_c = -w_x * 0.5 + (iw + 0.5) * (w_x / n_win)
            if sgn_y < 0 and iw == 0 and w_x >= 4.5:
                # Puerta metálica doble + marquesina
                _add_box_xf(bm_trim, wx_c, fy, 1.12, 1.55, 0.10, 2.24, xf=xf, mat_idx=1)
                _add_box_xf(bm_trim, wx_c, fy - 0.55, 2.38, 1.95, 1.10, 0.08, xf=xf, mat_idx=0)
                continue
            ww = min(1.85, (w_x / n_win) * 0.52)
            _add_box_xf(bm_glass, wx_c, fy, 1.65, ww, 0.06, 1.08, xf=xf, mat_idx=0)
            _add_box_xf(bm_trim, wx_c, fy + sgn_y * 0.04, 2.23, ww + 0.14, 0.14, 0.08, xf=xf, mat_idx=1)
            _add_box_xf(bm_trim, wx_c, fy + sgn_y * 0.04, 1.07, ww + 0.14, 0.14, 0.08, xf=xf, mat_idx=1)
            _add_box_xf(bm_trim, wx_c, fy + sgn_y * 0.08, 2.30, ww + 0.24, 0.24, 0.05, xf=xf, mat_idx=0)


def _build_poly_surface(
    bpy: Any,
    col: Any,
    name: str,
    poly: list[tuple[float, float]],
    step_m: float,
    z_func: Any,
    z_skirt: float,
    uv_scale: float,
    mat: Any,
    asphalt_bvh: Any | None = None,
    clip_bbox: tuple[float, float, float, float] | None = None,
) -> int:
    import bmesh

    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    x0 = max(min(xs), clip_bbox[0]) if clip_bbox else min(xs)
    x1 = min(max(xs), clip_bbox[1]) if clip_bbox else max(xs)
    y0 = max(min(ys), clip_bbox[2]) if clip_bbox else min(ys)
    y1 = min(max(ys), clip_bbox[3]) if clip_bbox else max(ys)
    nx = max(1, int(math.ceil((x1 - x0) / step_m)))
    ny = max(1, int(math.ceil((y1 - y0) / step_m)))
    dx = (x1 - x0) / nx
    dy = (y1 - y0) / ny

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    v_cache: dict[tuple[int, int], Any] = {}
    faces_added = 0

    def get_v(ix: int, iy: int) -> Any:
        key = (ix, iy)
        if key not in v_cache:
            x = x0 + ix * dx
            y = y0 + iy * dy
            v_cache[key] = bm.verts.new((x, y, float(z_func(x, y))))
        return v_cache[key]

    for iy in range(ny):
        for ix in range(nx):
            cx = x0 + (ix + 0.5) * dx
            cy = y0 + (iy + 0.5) * dy
            if not _point_in_poly_2d(cx, cy, poly):
                continue
            if asphalt_bvh is not None and _hits_bvh_xy(asphalt_bvh, cx, cy, radius=0.45):
                continue
            v00 = get_v(ix, iy)
            v10 = get_v(ix + 1, iy)
            v11 = get_v(ix + 1, iy + 1)
            v01 = get_v(ix, iy + 1)
            f = bm.faces.new((v00, v10, v11, v01))
            for lp in f.loops:
                lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)
            faces_added += 1

    for f in list(bm.faces):
        for e in f.edges:
            if len(e.link_faces) == 1:
                va, vb = e.verts[0], e.verts[1]
                va_b = bm.verts.new((va.co.x, va.co.y, z_skirt))
                vb_b = bm.verts.new((vb.co.x, vb.co.y, z_skirt))
                sf = bm.faces.new((va, vb, vb_b, va_b))
                for lp in sf.loops:
                    lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)

    _finalize_bm(bpy, col, name, bm, [mat], recalc=True)
    return faces_added


def reconstruir_zonatech_y_cerrar_porton(bpy: Any) -> dict[str, Any]:
    import bmesh
    from mathutils import Euler, Matrix, Vector

    col = bpy.data.collections.get(ZTECH_COL_NAME)
    if col is None:
        col = _ensure_collection_single_parent(bpy, ZTECH_COL_NAME, ZTECH_PARENT_SEC, clear_existing=False)

    # Ocultar los 3 placeholders crudos dentro de Z1 (NUNCA tocar Pabellon_Naranja ni Servicios_Oeste)
    hidden_placeholders: list[str] = []
    for pnm in OLD_Z1_PLACEHOLDERS:
        po = bpy.data.objects.get(pnm)
        if po is not None:
            po.hide_render = True
            po.hide_viewport = True
            hidden_placeholders.append(pnm)

    # Limpiar solo objetos internos de Z1 y el porton (preservar cercas Z1/Z2 y patio Z2)
    removed_prev = 0
    for o in list(col.objects):
        if any(o.name.startswith(pref) for pref in REBUILD_Z1_PREFIXES):
            data = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if data is not None and data.users == 0 and isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
            removed_prev += 1

    # Materiales (reutilizando suites Poly Haven 2K ya empaquetadas + PBR limpios sin texturas pesadas)
    mat_soil = (
        bpy.data.materials.get("Mat_ARFF_Suelo_Compuesto_PH2K")
        or bpy.data.materials.get("Mat_Suelo_Terroso_PolyHaven_SVBC")
        or _get_or_make_pbr(bpy, "Mat_ZTech_Tierra_Compactada", (0.34, 0.25, 0.16, 1.0), rough=0.92)
    )
    mat_conc = (
        bpy.data.materials.get("Mat_ARFF_Concreto_Losa_PH2K")
        or bpy.data.materials.get("Ext_Concreto_Patio_Terrazas_PBR")
        or _get_or_make_pbr(bpy, "Mat_ZTech_Concreto", (0.48, 0.47, 0.44, 1.0), rough=0.80)
    )
    mat_wall = (
        bpy.data.materials.get("Mat_ARFF_Muro_Concreto")
        or _get_or_make_pbr(bpy, "Mat_ZTech_Muro_Claro", (0.76, 0.74, 0.70, 1.0), rough=0.72)
    )
    mat_roof_orange = (
        bpy.data.materials.get("Mat_ARFF_Techo_Naranja_Metal")
        or _get_or_make_pbr(bpy, "Mat_ZTech_Techo_Terracota", (0.64, 0.23, 0.11, 1.0), rough=0.45, met=0.25)
    )
    mat_roof_gray = (
        bpy.data.materials.get("Mat_ARFF_Techo_Gris_Metal")
        or _get_or_make_pbr(bpy, "Mat_ZTech_Techo_Gris", (0.28, 0.30, 0.32, 1.0), rough=0.48, met=0.55)
    )
    mat_galv = (
        bpy.data.materials.get("Mat_Cerca_Airside_Acero_Galv")
        or _get_or_make_pbr(bpy, "Mat_Cerca_Airside_Acero_Galv", (0.56, 0.58, 0.60, 1.0), rough=0.38, met=0.78)
    )
    mat_dark = (
        bpy.data.materials.get("Mat_ARFF_Aluminio_Oscuro")
        or _get_or_make_pbr(bpy, "Aluminio_Anodizado_Negro", (0.07, 0.08, 0.09, 1.0), rough=0.35, met=0.78)
    )
    mat_glass = (
        bpy.data.materials.get("Mat_ARFF_Vidrio_Oscuro")
        or _get_or_make_pbr(bpy, "Mat_ZTech_Vidrio_Oscuro", (0.04, 0.06, 0.08, 1.0), rough=0.08, met=0.1, spec=0.85)
    )
    mat_tank_white = _get_or_make_pbr(bpy, "Mat_ZTech_Epoxico_Blanco_Tanque", (0.86, 0.87, 0.88, 1.0), rough=0.28, met=0.12, spec=0.55)
    mat_stripe_red = _get_or_make_pbr(bpy, "Mat_ZTech_Rojo_ContraIncendio", (0.68, 0.08, 0.07, 1.0), rough=0.32, met=0.10, spec=0.52)
    mat_stripe_navy = _get_or_make_pbr(bpy, "Mat_ZTech_Azul_Industrial", (0.08, 0.22, 0.44, 1.0), rough=0.36, met=0.20, spec=0.52)
    mat_yellow = (
        bpy.data.materials.get("Amarillo_Brocal_Vial")
        or _get_or_make_pbr(bpy, "Amarillo_Brocal_Vial", (0.88, 0.64, 0.04, 1.0), rough=0.40, met=0.05)
    )
    mat_porcelain = _get_or_make_pbr(bpy, "Mat_ZTech_Porcelana_HV", (0.42, 0.24, 0.16, 1.0), rough=0.20, met=0.05, spec=0.70)
    mat_gate_w = _get_or_make_pbr(bpy, "Mat_Porton_Airside_Blanco", (0.86, 0.87, 0.88, 1.0), rough=0.34, met=0.22)
    mat_roof_white = (
        bpy.data.materials.get("Mat_ARFF_Techo_Losa_Blanca")
        or _get_or_make_pbr(bpy, "Mat_ZTech_Losa_Blanca", (0.78, 0.77, 0.74, 1.0), rough=0.76)
    )

    asphalt_objs = [bpy.data.objects.get(nm) for nm in ASPHALT_GUARD_NAMES]
    asphalt_objs = [o for o in asphalt_objs if o is not None and o.type == "MESH" and o.data]
    asphalt_bvh, _ = _build_bvh_from_objects(asphalt_objs)

    c1 = _centroid(ZONE1_POLY)
    c2 = _centroid(ZONE2_POLY)
    z1_pts = [_retract_from_asphalt(p, c1, asphalt_bvh, min_clr=0.65) for p in ZONE1_POLY]
    z2_pts = [_retract_from_asphalt(p, c2, asphalt_bvh, min_clr=0.65) for p in ZONE2_POLY]

    # 1. Terreno limpio Z1 (Z = 0.04..0.07, faldon -0.08 -> >= 126 mm sobre z19 -0.086 m)
    z1_soil_faces = _build_poly_surface(
        bpy, col, "ZonaTech_Z1_Terreno_3D", z1_pts, step_m=3.0,
        z_func=lambda x, y: 0.055 + 0.015 * _pseudo_noise(x, y),
        z_skirt=-0.08, uv_scale=0.16, mat=mat_soil, asphalt_bvh=asphalt_bvh,
    )

    # 2. Losa operativa de concreto Z1 (Z = 0.12, faldon 0.02 -> >= 50 mm sobre terreno)
    z1_yard_faces = _build_poly_surface(
        bpy, col, "ZonaTech_Z1_Patios_Concreto", z1_pts, step_m=2.5,
        z_func=lambda _x, _y: 0.12, z_skirt=0.02, uv_scale=0.22,
        mat=mat_conc, asphalt_bvh=asphalt_bvh, clip_bbox=(28.0, 114.0, -138.0, -76.0),
    )

    def _xf(wx: float, wy: float, wz: float = 0.12, rot_deg: float = 35.0) -> Any:
        return Matrix.Translation((wx, wy, wz)) @ Euler((0.0, 0.0, math.radians(rot_deg)), "XYZ").to_matrix().to_4x4()

    # --- 3. ZonaTech_Z1_Dique_Principal (5 tanques Jet A-1 PDVSA Aviación) ---
    bm_d1_conc = bmesh.new()
    bm_d1_tank = bmesh.new()
    bm_d1_trim = bmesh.new()
    bm_d1_yel = bmesh.new()

    xf_d1 = _xf(58.5, -99.5, 0.12, 35.0)
    _add_dike_enclosure(bm_d1_conc, bm_d1_yel, bm_d1_trim, 13.8, 24.4, 1.55, xf_d1, floor_z=0.04)

    # 5 tanques paralelos (ejes Y en [-8.70, -4.35, 0.0, +4.35, +8.70])
    for ty_l in (-8.70, -4.35, 0.0, 4.35, 8.70):
        _add_horizontal_tank_local(
            bm_d1_tank, bm_d1_trim, bm_d1_conc,
            0.0, ty_l, 1.95, 10.6, 1.325, xf_d1,
            body_mat=0, stripe_mat=1 if (abs(ty_l) < 5.0) else 2,
            trim_mat=0, sad_mat=0, cap_mat=0,
        )
    # Pasarela superior galvanizada uniendo los 5 tanques + barandas amarillas + escalera vertical con jaula
    _add_box_xf(bm_d1_trim, -2.0, 0.0, 3.42, 1.15, 20.6, 0.07, xf=xf_d1, mat_idx=0)
    for sx_r in (-2.55, -1.45):
        p0 = xf_d1 @ Vector((sx_r, -10.3, 4.40))
        p1 = xf_d1 @ Vector((sx_r, 10.3, 4.40))
        _add_tube(bm_d1_yel, (p0.x, p0.y, p0.z), (p1.x, p1.y, p1.z), 0.024, segs=6)
        m0 = xf_d1 @ Vector((sx_r, -10.3, 3.92))
        m1 = xf_d1 @ Vector((sx_r, 10.3, 3.92))
        _add_tube(bm_d1_yel, (m0.x, m0.y, m0.z), (m1.x, m1.y, m1.z), 0.018, segs=6)
        for py_p in (-10.3, -6.2, -2.1, 2.1, 6.2, 10.3):
            pb = xf_d1 @ Vector((sx_r, py_p, 3.42))
            pt = xf_d1 @ Vector((sx_r, py_p, 4.40))
            _add_tube(bm_d1_yel, (pb.x, pb.y, pb.z), (pt.x, pt.y, pt.z), 0.022, segs=6)
    # Escalera vertical con aros de seguridad en extremo -Y
    for lx_l in (-2.28, -1.72):
        lb = xf_d1 @ Vector((lx_l, -10.65, 0.04))
        lt = xf_d1 @ Vector((lx_l, -10.65, 4.35))
        _add_tube(bm_d1_yel, (lb.x, lb.y, lb.z), (lt.x, lt.y, lt.z), 0.026, segs=6)
    for rz_l in [0.45 + i * 0.35 for i in range(10)]:
        _add_box_xf(bm_d1_yel, -2.0, -10.65, rz_l, 0.56, 0.04, 0.04, xf=xf_d1)
    # Múltiple de despacho (blanco/amarillo) + anillo rojo de espuma contra incendio
    pm0 = xf_d1 @ Vector((5.85, -10.2, 0.72))
    pm1 = xf_d1 @ Vector((5.85, 10.2, 0.72))
    _add_tube(bm_d1_tank, (pm0.x, pm0.y, pm0.z), (pm1.x, pm1.y, pm1.z), 0.14, segs=10, mat_idx=0)
    pf0 = xf_d1 @ Vector((-5.85, -11.4, 1.32))
    pf1 = xf_d1 @ Vector((-5.85, 11.4, 1.32))
    _add_tube(bm_d1_tank, (pf0.x, pf0.y, pf0.z), (pf1.x, pf1.y, pf1.z), 0.09, segs=8, mat_idx=1)
    for fy_v in (-8.70, -4.35, 0.0, 4.35, 8.70):
        pa = xf_d1 @ Vector((5.30, fy_v, 0.72))
        pb = xf_d1 @ Vector((5.85, fy_v, 0.72))
        _add_tube(bm_d1_yel, (pa.x, pa.y, pa.z), (pb.x, pb.y, pb.z), 0.08, segs=8)

    _finalize_bm(bpy, col, "ZonaTech_Z1_Dique_Principal_Concreto", bm_d1_conc, [mat_conc])
    _finalize_bm(bpy, col, "ZonaTech_Z1_Dique_Principal_Tanques", bm_d1_tank, [mat_tank_white, mat_stripe_red, mat_stripe_navy])
    _finalize_bm(bpy, col, "ZonaTech_Z1_Dique_Principal_Acero", bm_d1_trim, [mat_galv])
    _finalize_bm(bpy, col, "ZonaTech_Z1_Dique_Principal_Amarillo", bm_d1_yel, [mat_yellow])

    # --- 4. ZonaTech_Z1_Dique_Secundario_y_Skid ---
    bm_d2_conc = bmesh.new()
    bm_d2_tank = bmesh.new()
    bm_d2_trim = bmesh.new()
    bm_d2_yel = bmesh.new()

    # Dique secundario SO (2 tanques horizontales + pórtico carga cisternas)
    xf_d2 = _xf(65.5, -125.5, 0.12, 35.0)
    _add_dike_enclosure(bm_d2_conc, bm_d2_yel, bm_d2_trim, 11.5, 10.5, 1.35, xf_d2, floor_z=0.04)
    for ty_l in (-2.45, 2.45):
        _add_horizontal_tank_local(
            bm_d2_tank, bm_d2_trim, bm_d2_conc,
            0.0, ty_l, 1.75, 8.6, 1.175, xf_d2,
            body_mat=0, stripe_mat=1, trim_mat=0, sad_mat=0, cap_mat=0,
        )
    # Pasarela sobre los 2 tanques
    _add_box_xf(bm_d2_trim, -1.5, 0.0, 3.05, 1.05, 7.6, 0.07, xf=xf_d2)
    for sx_r in (-2.0, -1.0):
        pa = xf_d2 @ Vector((sx_r, -3.8, 4.02))
        pb = xf_d2 @ Vector((sx_r, 3.8, 4.02))
        _add_tube(bm_d2_yel, (pa.x, pa.y, pa.z), (pb.x, pb.y, pb.z), 0.022, segs=6)
    # Pórtico metálico de carga de cisternas (loading rack) junto al lado -Y
    for px_r in (-2.6, 2.6):
        c0 = xf_d2 @ Vector((px_r, -6.2, 0.0))
        c1 = xf_d2 @ Vector((px_r, -6.2, 4.35))
        _add_tube(bm_d2_trim, (c0.x, c0.y, c0.z), (c1.x, c1.y, c1.z), 0.10, segs=8)
    _add_box_xf(bm_d2_trim, 0.0, -6.2, 4.35, 6.2, 3.2, 0.14, xf=xf_d2)
    _add_box_xf(bm_d2_yel, 0.0, -6.2, 0.85, 4.8, 0.12, 0.12, xf=xf_d2)

    # Skid abierto de bombeo y filtrado NE (79.5, -117.5)
    xf_sk = _xf(79.5, -117.5, 0.12, 35.0)
    _add_dike_enclosure(bm_d2_conc, bm_d2_yel, bm_d2_trim, 12.5, 11.0, 1.05, xf_sk, floor_z=0.04)
    # 3 recipientes horizontales filtro-separadores en acero galvanizado/inox
    for fx_l in (-3.2, 0.0, 3.2):
        _add_horizontal_tank_local(
            bm_d2_tank, bm_d2_trim, bm_d2_conc,
            fx_l, 2.2, 1.38, 3.2, 0.56, xf_sk,
            body_mat=3, stripe_mat=2, trim_mat=0, sad_mat=0, cap_mat=3, add_vent=False,
        )
    # Rack elevado de tuberías codificadas (blanco/amarillo/rojo) + 2 tableros eléctricos
    for rx_p in (-4.8, -1.6, 1.6, 4.8):
        p0 = xf_sk @ Vector((rx_p, -2.5, 0.04))
        p1 = xf_sk @ Vector((rx_p, -2.5, 2.45))
        _add_tube(bm_d2_trim, (p0.x, p0.y, p0.z), (p1.x, p1.y, p1.z), 0.06, segs=6)
    for mat_i, py_off, pz_off in ((0, -2.5, 2.15), (1, -2.1, 2.15), (2, -2.9, 2.15)):
        pa = xf_sk @ Vector((-5.2, py_off, pz_off))
        pb = xf_sk @ Vector((5.2, py_off, pz_off))
        _add_tube(bm_d2_tank, (pa.x, pa.y, pa.z), (pb.x, pb.y, pb.z), 0.11, segs=8, mat_idx=mat_i)
    for ex_c in (-3.5, -1.8):
        _add_box_xf(bm_d2_trim, ex_c, -4.0, 1.15, 1.10, 0.55, 2.05, xf=xf_sk, mat_idx=0)
    # Válvulas/bombas en el piso del skid
    for bx_p in (-2.5, 0.0, 2.5):
        _add_box_xf(bm_d2_tank, bx_p, -0.4, 0.45, 0.85, 0.65, 0.72, xf=xf_sk, mat_idx=2)

    _finalize_bm(bpy, col, "ZonaTech_Z1_Dique_Secundario_Concreto", bm_d2_conc, [mat_conc])
    _finalize_bm(bpy, col, "ZonaTech_Z1_Dique_Secundario_Equipos", bm_d2_tank, [mat_tank_white, mat_stripe_red, mat_stripe_navy, mat_galv])
    _finalize_bm(bpy, col, "ZonaTech_Z1_Dique_Secundario_Acero", bm_d2_trim, [mat_galv])
    _finalize_bm(bpy, col, "ZonaTech_Z1_Dique_Secundario_Amarillo", bm_d2_yel, [mat_yellow])

    # --- 5. ZonaTech_Z1_Edificios_Ops_y_Anexos ---
    bm_ew = bmesh.new()       # muros claros
    bm_er = bmesh.new()       # techos [0=blanco, 1=terracota, 2=gris, 3=azul]
    bm_et = bmesh.new()       # trims [0=galv, 1=dark]
    bm_eg = bmesh.new()       # vidrios
    bm_ep = bmesh.new()       # extra [0=blanco tanque, 1=rojo, 2=amarillo, 3=porcelana]

    # A. Edificio de Operaciones / Control NO (37.5, -88.5), 11.5 x 8.0 x 3.6 m
    _add_building_box_detailed(bm_ew, bm_er, bm_et, bm_eg, 11.5, 8.0, 3.6, _xf(37.5, -88.5, 0.12, 35.0), roof_mat_idx=0)
    # Escalón superior / cuarto HVAC en techo de Operaciones
    _add_box_xf(bm_ew, -2.5, 1.0, 4.15, 3.8, 3.0, 1.0, xf=_xf(37.5, -88.5, 0.12, 35.0), mat_idx=0)
    _add_box_xf(bm_et, 2.2, -0.5, 4.10, 1.4, 1.1, 0.85, xf=_xf(37.5, -88.5, 0.12, 35.0), mat_idx=0)

    # B. Caseta de Bombas y Medición SO (46.5, -109.0), 9.0 x 5.2 x 3.2 m + anexo espuma 4.6 x 3.8 x 2.7 m
    xf_bm = _xf(46.5, -109.0, 0.12, 35.0)
    _add_building_box_detailed(bm_ew, bm_er, bm_et, bm_eg, 9.0, 5.2, 3.2, xf_bm, roof_mat_idx=2)
    _add_building_box_detailed(bm_ew, bm_er, bm_et, bm_eg, 4.6, 3.8, 2.7, _xf(42.5, -114.2, 0.12, 35.0), roof_mat_idx=2)

    # C. Caseta Roja de Válvulas / Contra Incendios NE (65.0, -93.0), techo a dos aguas terracota
    _add_building_box_detailed(
        bm_ew, bm_er, bm_et, bm_eg, 5.2, 4.2, 2.7, _xf(65.0, -93.0, 0.12, 35.0),
        gabled_ridge_h=0.95, roof_mat_idx=1,
    )

    # D. 2 Tanques horizontales auxiliares blancos (74.5, -85.5) y (72.5, -89.5)
    for tx_a, ty_a in ((74.5, -85.5), (72.5, -89.5)):
        xf_ta = _xf(tx_a, ty_a, 0.12, 35.0)
        _add_horizontal_tank_local(
            bm_ep, bm_et, bm_ew,
            0.0, 0.0, 1.35, 5.4, 0.90, xf_ta,
            body_mat=0, stripe_mat=1, trim_mat=0, sad_mat=0, cap_mat=0,
        )

    # E. Rack Aéreo de Tuberías Norte (78,-82) -> (101,-94) sobre marcos H galvanizados (Z=2.6 m)
    p_ra = Vector((78.0, -82.0, 2.60))
    p_rb = Vector((101.0, -94.0, 2.60))
    n_fr = 6
    d_rab = p_rb - p_ra
    perp = Vector((-d_rab.y, d_rab.x, 0.0)).normalized() * 0.65
    for kf in range(n_fr + 1):
        t = kf / n_fr
        pm = p_ra.lerp(p_rb, t)
        for sgn in (-1.0, 1.0):
            base_p = Vector((pm.x + perp.x * sgn, pm.y + perp.y * sgn, 0.06))
            top_p = Vector((pm.x + perp.x * sgn, pm.y + perp.y * sgn, 2.75))
            _add_tube(bm_et, (base_p.x, base_p.y, base_p.z), (top_p.x, top_p.y, top_p.z), 0.065, segs=6, mat_idx=0)
        b_l = pm - perp
        b_r = pm + perp
        _add_tube(bm_et, (b_l.x, b_l.y, 2.55), (b_r.x, b_r.y, 2.55), 0.06, segs=6, mat_idx=0)
    for m_off, mat_i in ((-0.38, 0), (0.0, 2), (0.38, 1)):
        o_v = perp.normalized() * m_off
        _add_tube(bm_ep, (p_ra.x + o_v.x, p_ra.y + o_v.y, 2.70), (p_rb.x + o_v.x, p_rb.y + o_v.y, 2.70), 0.11, segs=8, mat_idx=mat_i)

    # F. Subestación Eléctrica Este: 2 casetas + 2 transformadores HV con radiadores y aisladores + bolardos
    for sx_e, sy_e in ((101.0, -96.5), (104.5, -101.5)):
        _add_building_box_detailed(bm_ew, bm_er, bm_et, bm_eg, 4.8, 4.6, 3.1, _xf(sx_e, sy_e, 0.12, 35.0), roof_mat_idx=0)
    for tx_e, ty_e in ((96.5, -101.5), (99.5, -105.8)):
        xf_tr = _xf(tx_e, ty_e, 0.12, 35.0)
        _add_box_xf(bm_ew, 0.0, 0.0, 0.12, 2.9, 2.6, 0.24, xf=xf_tr, mat_idx=0)
        _add_box_xf(bm_et, 0.0, 0.0, 1.15, 2.0, 1.5, 1.85, xf=xf_tr, mat_idx=1)
        for fi in (-0.72, -0.36, 0.0, 0.36, 0.72):
            _add_box_xf(bm_et, fi, 0.0, 1.08, 0.06, 1.98, 1.45, xf=xf_tr, mat_idx=0)
        for bx_o in (-0.52, 0.0, 0.52):
            pb = xf_tr @ Vector((bx_o, 0.0, 2.08))
            pt = xf_tr @ Vector((bx_o, 0.0, 2.70))
            _add_tube(bm_ep, (pb.x, pb.y, pb.z), (pt.x, pt.y, pt.z), 0.09, segs=8, mat_idx=3)
        for bx_s in (-1.35, 1.35):
            for by_s in (-1.20, 1.20):
                pb = xf_tr @ Vector((bx_s, by_s, 0.0))
                pt = xf_tr @ Vector((bx_s, by_s, 0.95))
                _add_tube(bm_ep, (pb.x, pb.y, pb.z), (pt.x, pt.y, pt.z), 0.08, segs=8, mat_idx=2)

    # G. Garita SE con Marquesina Azul (105.0, -123.5)
    xf_gr = _xf(105.0, -123.5, 0.12, 35.0)
    _add_building_box_detailed(bm_ew, bm_er, bm_et, bm_eg, 4.8, 3.8, 2.9, xf_gr, roof_mat_idx=2)
    _add_box_xf(bm_er, 0.0, -3.1, 2.98, 5.5, 2.8, 0.16, xf=xf_gr, mat_idx=3)
    for cx_g in (-2.4, 2.4):
        pb = xf_gr @ Vector((cx_g, -4.2, 0.0))
        pt = xf_gr @ Vector((cx_g, -4.2, 2.95))
        _add_tube(bm_et, (pb.x, pb.y, pb.z), (pt.x, pt.y, pt.z), 0.08, segs=8, mat_idx=0)

    # H. 4 mástiles de reflectores de patio y bolardos de esquina
    for mx, my in ((48.0, -83.5), (72.5, -108.5), (56.0, -124.0), (92.0, -113.0)):
        _add_tube(bm_et, (mx, my, 0.12), (mx, my, 8.60), 0.095, segs=8, mat_idx=0)
        _add_box_xf(bm_et, mx, my, 8.65, 1.35, 0.32, 0.24, xf=Matrix.Rotation(math.radians(35.0), 4, "Z"), mat_idx=1)

    _finalize_bm(bpy, col, "ZonaTech_Z1_Edificios_Muros", bm_ew, [mat_wall])
    _finalize_bm(bpy, col, "ZonaTech_Z1_Edificios_Techos", bm_er, [mat_roof_white, mat_roof_orange, mat_roof_gray, mat_stripe_navy])
    _finalize_bm(bpy, col, "ZonaTech_Z1_Edificios_Metal", bm_et, [mat_galv, mat_dark])
    _finalize_bm(bpy, col, "ZonaTech_Z1_Edificios_Vidrios", bm_eg, [mat_glass])
    _finalize_bm(bpy, col, "ZonaTech_Z1_Edificios_Accesorios", bm_ep, [mat_tank_white, mat_stripe_red, mat_yellow, mat_porcelain])

    # Ocultar arbustos/matas que intersecten directamente los edificios/diques nuevos dentro de Z1
    hidden_veg = []
    clear_boxes_world = [
        (30.0, 45.0, -96.0, -81.0),    # Edif Ops NO
        (40.0, 74.0, -116.0, -84.0),   # Dique principal + bombas + caseta roja
        (58.0, 88.0, -133.0, -110.0),  # Dique secundario + skid
        (93.0, 110.0, -108.0, -93.0),  # Subestacion
        (100.0, 111.0, -129.0, -118.0),# Garita SE
    ]
    for o in bpy.data.objects:
        if o.hide_render or not o.name.startswith(("M4_Veg_shrub_", "M4_Veg_ph_shrub_", "M4_Veg_ph_grass_", "M4_Veg_grass_")):
            continue
        p = o.matrix_world.translation
        if any(x0 <= p.x <= x1 and y0 <= p.y <= y1 for x0, x1, y0, y1 in clear_boxes_world):
            o.hide_render = True
            o.hide_viewport = True
            hidden_veg.append(o.name)

    # --- 6. COMENTARIO 3: Reconstruir ZonaTech_Porton_Entrada_* CERRADO (98.5%) ---
    gw_pt = z2_pts[1]
    ge_pt = z1_pts[0]
    gdx, gdy = ge_pt[0] - gw_pt[0], ge_pt[1] - gw_pt[1]
    g_len = math.hypot(gdx, gdy)
    bm_gw = bmesh.new()
    bm_gy = bmesh.new()
    _add_tube(bm_gw, (gw_pt[0], gw_pt[1], -0.10), (gw_pt[0], gw_pt[1], 4.20), 0.075, segs=12)
    _add_tube(bm_gw, (ge_pt[0], ge_pt[1], -0.10), (ge_pt[0], ge_pt[1], 4.20), 0.075, segs=12)
    _add_tube(bm_gw, (gw_pt[0], gw_pt[1], 3.95), (ge_pt[0], ge_pt[1], 3.95), 0.055, segs=8)
    _add_tube(bm_gw, (gw_pt[0], gw_pt[1], 4.18), (ge_pt[0], ge_pt[1], 4.18), 0.036, segs=8)
    n_truss = max(6, int(round(g_len / 1.1)))
    for k in range(1, n_truss):
        t = k / n_truss
        sx, sy = gw_pt[0] + gdx * t, gw_pt[1] + gdy * t
        _add_tube(bm_gw, (sx, sy, 3.95), (sx, sy, 4.18), 0.020, segs=6)

    la_x, la_y = ge_pt[0] - gdx * 0.985, ge_pt[1] - gdy * 0.985
    mid_gx, mid_gy = 0.5 * (la_x + ge_pt[0]), 0.5 * (la_y + ge_pt[1])
    for zb in (0.18, 1.25, 2.35):
        _add_tube(bm_gw, (la_x, la_y, zb), (ge_pt[0], ge_pt[1], zb), 0.038, segs=8)
    _add_tube(bm_gw, (la_x, la_y, 0.18), (la_x, la_y, 2.35), 0.042, segs=8)
    _add_tube(bm_gw, (mid_gx, mid_gy, 0.18), (mid_gx, mid_gy, 2.35), 0.040, segs=8)
    n_pk = max(24, int(round(g_len * 0.985 / 0.22)))
    for k in range(1, n_pk):
        t = k / n_pk
        px = la_x + (ge_pt[0] - la_x) * t
        py = la_y + (ge_pt[1] - la_y) * t
        _add_tube(bm_gw, (px, py, 0.18), (px, py, 2.35), 0.015, segs=5)
    _add_box_seg(bm_gw, gw_pt[0], gw_pt[1], la_x, la_y, 0.055, 0.18, 2.35)
    _add_box_seg(bm_gy, la_x, la_y, ge_pt[0], ge_pt[1], 0.075, 0.14, 0.34)
    _add_box_seg(bm_gy, gw_pt[0], gw_pt[1], gw_pt[0] + gdx * 0.08, gw_pt[1] + gdy * 0.08, 0.12, -0.04, 0.18)
    _add_box_seg(bm_gy, ge_pt[0] - gdx * 0.08, ge_pt[1] - gdy * 0.08, ge_pt[0], ge_pt[1], 0.12, -0.04, 0.18)

    _finalize_bm(bpy, col, "ZonaTech_Porton_Entrada_Estructura", bm_gw, [mat_gate_w])
    _finalize_bm(bpy, col, "ZonaTech_Porton_Entrada_Amarillo", bm_gy, [mat_yellow])

    gate_hits = sum(1 for pt in (gw_pt, ge_pt) if _hits_bvh_xy(asphalt_bvh, pt[0], pt[1], radius=0.05))
    print(
        f"[C2_Z2_Z3] hidden_placeholders={hidden_placeholders} removed_prev={removed_prev} "
        f"z1_soil={z1_soil_faces} z1_yard={z1_yard_faces} hidden_veg={len(hidden_veg)} "
        f"gate_closed_pct=98.5 gate_span={g_len:.2f}m gate_post_hits={gate_hits}",
        flush=True,
    )
    return {
        "hidden_placeholders": hidden_placeholders,
        "removed_prev": removed_prev,
        "z1_soil_faces": z1_soil_faces,
        "z1_yard_faces": z1_yard_faces,
        "hidden_veg": hidden_veg,
        "gate_west_xy": [round(gw_pt[0], 3), round(gw_pt[1], 3)],
        "gate_east_xy": [round(ge_pt[0], 3), round(ge_pt[1], 3)],
        "gate_span_m": round(g_len, 2),
        "gate_closed_frac": 0.985,
        "gate_post_asphalt_hits": gate_hits,
    }


# ==============================================================================
# 4 & 5. COMENTARIOS 4 Y 5 (IMAGENES 3 Y 4): Cercas SVBC unificadas
# ==============================================================================
def unificar_cercas_estacionamiento_svbc(bpy: Any) -> dict[str, Any]:
    import bmesh

    hidden_old: list[str] = []
    for nm in OLD_FENCE_OBJECTS:
        o = bpy.data.objects.get(nm)
        if o is not None:
            o.hide_render = True
            o.hide_viewport = True
            hidden_old.append(nm)

    col = _ensure_collection_single_parent(bpy, FENCE_COL_NAME, FENCE_PARENT_SEC, clear_existing=True)

    mat_galv = (
        bpy.data.materials.get("Mat_Cerca_Airside_Acero_Galv")
        or _get_or_make_pbr(bpy, "Mat_Cerca_Airside_Acero_Galv", (0.56, 0.58, 0.60, 1.0), 0.36, 0.78)
    )
    mat_curb = (
        bpy.data.materials.get("Mat_Cerca_Airside_Zocalo_Concreto")
        or _get_or_make_pbr(bpy, "Mat_Cerca_Airside_Zocalo_Concreto", (0.38, 0.37, 0.34, 1.0), 0.88, 0.0)
    )
    mat_barb = (
        bpy.data.materials.get("Mat_Cerca_Airside_Alambre_Puas")
        or _get_or_make_pbr(bpy, "Mat_Cerca_Airside_Alambre_Puas", (0.30, 0.32, 0.34, 1.0), 0.35, 0.88)
    )
    mat_malla = _make_chainlink_mat(bpy)

    bm_steel = bmesh.new()
    bm_malla = bmesh.new()
    uv_malla = bm_malla.loops.layers.uv.new("UVMap")
    bm_curb = bmesh.new()
    bm_barb = bmesh.new()

    u_acc = 0.0
    total_posts = 0
    total_len = 0.0
    spacing = 3.05

    road_guard_objs = [
        bpy.data.objects.get(nm) for nm in (
            "B3_SEG09C_CORR06_Loop_Terminal_Asfalto",
            "B3_SEG09C_CORR07_Rama_Este_EW_Asfalto",
            "B3_SEG09C_CORR08_Via_SW_SENIAT_Asfalto",
            "M3_Av_Aeropuerto_Calzada_Norte",
            "M3_Av_Aeropuerto_Calzada_Sur",
        )
    ]
    road_bvh, _ = _build_bvh_from_objects([o for o in road_guard_objs if o is not None])
    posts_on_roads = 0

    for spec in FENCE_SPECS:
        pts: list[tuple[float, float]] = spec["pts"]
        cz0, cz1 = spec["curb_z"]
        gz = float(spec["ground_z"])
        barb_side = float(spec["barb_side"])
        n_seg = len(pts) - 1
        for si in range(n_seg):
            ax, ay = pts[si]
            bx, by = pts[si + 1]
            dx, dy = bx - ax, by - ay
            L = math.hypot(dx, dy)
            if L < 0.05:
                continue
            total_len += L
            ux, uy = dx / L, dy / L
            nx, ny = (uy * barb_side, -ux * barb_side)
            n_sp = max(2, int(round(L / spacing)))
            skip_s = (si > 0) or bool(spec["skip_start"])
            skip_e = bool(spec["skip_end"]) and (si == n_seg - 1)
            for k in range(n_sp + 1):
                t = k / n_sp
                px, py = ax + dx * t, ay + dy * t
                if (skip_s and k == 0) or (skip_e and k == n_sp):
                    continue
                is_corner = (k == 0 or k == n_sp)
                rad = 0.050 if is_corner else 0.036
                _add_tube(bm_steel, (px, py, cz0 - 0.08), (px, py, POST_TOP_Z), rad, segs=10)
                _add_tube(bm_steel, (px, py, POST_TOP_Z), (px, py, POST_TOP_Z + 0.035), rad * 1.18, segs=10)
                _add_box_seg(bm_curb, px - ux * 0.11, py - uy * 0.11, px + ux * 0.11, py + uy * 0.11, 0.11, cz0 - 0.06, cz1 + 0.02)
                total_posts += 1
                if road_bvh is not None and _hits_bvh_xy(road_bvh, px, py, radius=0.04):
                    posts_on_roads += 1
            _add_box_seg(bm_curb, ax, ay, bx, by, 0.09, cz0, cz1)
            for rz in RAIL_Z:
                _add_tube(bm_steel, (ax, ay, rz), (bx, by, rz), 0.025, segs=8)
            u_acc = _add_chainlink_panel(bm_malla, uv_malla, ax, ay, bx, by, max(MESH_BOT_Z, gz + 0.06), MESH_TOP_Z, u_acc)

            arm_dx = nx * (ARM_LEN * 0.7071)
            arm_dy = ny * (ARM_LEN * 0.7071)
            arm_dz = ARM_LEN * 0.7071
            for k in range(n_sp + 1):
                t = k / n_sp
                px, py = ax + dx * t, ay + dy * t
                _add_tube(bm_steel, (px, py, POST_TOP_Z - 0.04), (px + arm_dx, py + arm_dy, POST_TOP_Z + arm_dz), 0.022, segs=6)
            for bf in BARB_FRACS:
                ox, oy, oz = arm_dx * bf, arm_dy * bf, POST_TOP_Z + arm_dz * bf
                _add_tube(bm_barb, (ax + ox, ay + oy, oz), (bx + ox, by + oy, oz), 0.0085, segs=4)

    _finalize_bm(bpy, col, "Estac_SVBC_Cerca_Postes_Rieles", bm_steel, [mat_galv])
    _finalize_bm(bpy, col, "Estac_SVBC_Cerca_Malla_Ciclon", bm_malla, [mat_malla])
    _finalize_bm(bpy, col, "Estac_SVBC_Cerca_Zocalo_Concreto", bm_curb, [mat_curb])
    _finalize_bm(bpy, col, "Estac_SVBC_Cerca_Alambre_Puas", bm_barb, [mat_barb])

    print(
        f"[C2_Z4_Z5_CERCA] hidden_old={len(hidden_old)} len={total_len:.1f}m "
        f"posts={total_posts} posts_on_roads={posts_on_roads}",
        flush=True,
    )
    return {
        "collection": FENCE_COL_NAME,
        "hidden_old": hidden_old,
        "total_length_m": round(total_len, 2),
        "total_posts": total_posts,
        "posts_on_roads": posts_on_roads,
    }


# ==============================================================================
# 6. COMENTARIO 6 (IMAGEN 5): HVAC Azotea Realistas (BlenderKit) + saneamiento
# ==============================================================================
def _write_gray_png_stdlib(path: Path, gray_u8: Any) -> None:
    """Escribe PNG 8-bit 1-canal Grayscale (color_type=0) sin dependencias externas."""
    import struct
    import zlib

    h, w = int(gray_u8.shape[0]), int(gray_u8.shape[1])
    raw_rows = b"".join(b"\x00" + gray_u8[y].tobytes() for y in range(h))

    def _chunk(ctype: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    idat = zlib.compress(raw_rows, level=6)
    data = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    path.write_bytes(data)


def _sanitize_imported_images_and_pack(bpy: Any, new_img_names: set[str]) -> dict[str, Any]:
    """Asegura <= 1024 px, 0 WebP, 1-canal L para Non-Color escalar acromatico, y pack()."""
    import shutil
    import numpy as np

    norm_or_orm_imgs: set[str] = set()
    alpha_imgs: set[str] = set()
    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.node_tree:
            continue
        for nd in mat.node_tree.nodes:
            if nd.type == "TEX_IMAGE" and getattr(nd, "image", None) is not None:
                inm = nd.image.name
                co = nd.outputs.get("Color")
                if co and co.is_linked:
                    for lk in co.links:
                        if lk.to_node.type in ("NORMAL_MAP", "SEPARATE_COLOR", "SEPRGB", "SEPXYZ"):
                            norm_or_orm_imgs.add(inm)
                ao = nd.outputs.get("Alpha")
                if ao and ao.is_linked:
                    alpha_imgs.add(inm)

    resized = 0
    to_l = 0
    packed = 0
    tmp_dir = Path(tempfile.mkdtemp(prefix="iuac_hvac_san_"))
    try:
        for nm in sorted(new_img_names):
            im = bpy.data.images.get(nm)
            if im is None:
                continue
            w, h = int(im.size[0]), int(im.size[1])
            if w <= 0 or h <= 0:
                continue
            cs = im.colorspace_settings.name
            is_srgb = (cs == "sRGB")

            if max(w, h) > 1024:
                ratio = 1024.0 / float(max(w, h))
                nw, nh = max(1, int(round(w * ratio))), max(1, int(round(h * ratio)))
                im.scale(nw, nh)
                w, h = nw, nh
                resized += 1

            arr = np.empty(len(im.pixels), dtype=np.float32)
            im.pixels.foreach_get(arr)
            ch = max(1, int(im.channels))
            px = np.clip(arr.reshape((h, w, ch)), 0.0, 1.0)
            # Blender almacena filas de abajo hacia arriba -> flip vertical para PNG
            px = np.flipud(px)
            u8 = np.rint(px * 255.0).astype(np.uint8)

            convert_to_l = False
            if (
                not is_srgb
                and u8.shape[2] >= 3
                and nm not in norm_or_orm_imgs
                and nm not in alpha_imgs
                and not NORMAL_OR_ORM_RE.search(nm)
            ):
                rg = np.abs(u8[:, :, 0].astype(np.int16) - u8[:, :, 1].astype(np.int16))
                rb = np.abs(u8[:, :, 0].astype(np.int16) - u8[:, :, 2].astype(np.int16))
                if float(rg.mean()) <= 1.5 and float(rb.mean()) <= 1.5 and float(np.percentile(rg, 99)) <= 5.0 and float(np.percentile(rb, 99)) <= 5.0:
                    convert_to_l = True

            if convert_to_l:
                safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(nm).stem)[:60] or "hvac_tex"
                out_p = tmp_dir / f"{safe_stem}_L.png"
                _write_gray_png_stdlib(out_p, u8[:, :, 0])
                if im.packed_file is not None:
                    im.unpack(method="REMOVE")
                im.filepath = str(out_p)
                im.filepath_raw = str(out_p)
                im.reload()
                im.colorspace_settings.name = cs
                im.pack()
                to_l += 1
                packed += 1
            elif im.packed_file is None:
                im.pack()
                packed += 1
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    return {"checked": len(new_img_names), "resized_to_1k": resized, "converted_to_L": to_l, "packed": packed}


def _import_and_place_hvac_glb(
    bpy: Any,
    col: Any,
    glb_path: Path,
    obj_name: str,
    target_size_xyz: tuple[float, float, float],
    local_center_xy: tuple[float, float],
    local_z_bottom: float,
    root_mw: Any,
    yaw_deg: float = 0.0,
) -> tuple[Any, set[str]]:
    from mathutils import Euler, Matrix, Vector

    before_objs = {o.name for o in bpy.data.objects}
    before_imgs = {im.name for im in bpy.data.images}

    if glb_path.suffix.lower() in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(glb_path))
    else:
        raise RuntimeError(f"Formato no soportado para HVAC import: {glb_path}")

    new_objs = [o for o in bpy.data.objects if o.name not in before_objs]
    new_obj_names = [o.name for o in new_objs]
    new_imgs = {im.name for im in bpy.data.images if im.name not in before_imgs}
    new_meshes = [o for o in new_objs if o.type == "MESH"]
    if not new_meshes:
        raise RuntimeError(f"No se importaron mallas desde {glb_path}")

    # Desemparentar manteniendo transformaciones y unir en un solo objeto limpio
    bpy.ops.object.select_all(action="DESELECT")
    for o in new_meshes:
        mw_save = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw_save
        o.select_set(True)
    bpy.context.view_layer.objects.active = new_meshes[0]
    if len(new_meshes) > 1:
        bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = obj_name

    # Remover empties/auxiliares sobrantes (por nombre, evitando StructRNA invalidado tras join)
    for onm in new_obj_names:
        rem = bpy.data.objects.get(onm)
        if rem is not None and rem != joined:
            bpy.data.objects.remove(rem, do_unlink=True)

    # Limitar SUBSURF si viniera alguno
    for m in joined.modifiers:
        if m.type == "SUBSURF" and int(m.render_levels) > 1:
            m.render_levels = 1
            m.levels = min(1, int(m.levels))

    # Mover a coleccion destino
    for c in list(joined.users_collection):
        c.objects.unlink(joined)
    col.objects.link(joined)

    # Aplicar transformaciones e igualar bbox con pivote en base central
    bpy.ops.object.select_all(action="DESELECT")
    joined.select_set(True)
    bpy.context.view_layer.objects.active = joined
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    pts = [v.co for v in joined.data.vertices]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    sz = mx - mn
    cx, cy = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y)
    # Centrar XY y apoyar min Z en 0 en espacio local
    for v in joined.data.vertices:
        v.co.x -= cx
        v.co.y -= cy
        v.co.z -= mn.z
    joined.data.update()

    # Escala proporcional ajustada al nicho (mantener proporcion real sin deformar)
    ratios = [
        target_size_xyz[i] / max(0.05, float(sz[i]))
        for i in range(3)
    ]
    # Permitir ajuste leve si el modelo es mucho mas largo que ancho
    if abs(yaw_deg) in (90.0, 270.0):
        ratios = [
            target_size_xyz[1] / max(0.05, float(sz.x)),
            target_size_xyz[0] / max(0.05, float(sz.y)),
            target_size_xyz[2] / max(0.05, float(sz.z)),
        ]
    uni_s = min(ratios)
    local_xf = (
        Matrix.Translation((local_center_xy[0], local_center_xy[1], local_z_bottom))
        @ Euler((0.0, 0.0, math.radians(yaw_deg)), "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((uni_s, uni_s, uni_s, 1.0))
    )
    joined.matrix_world = root_mw @ local_xf
    return joined, new_imgs


def reemplazar_hvac_azotea_hero(bpy: Any, assets_manifest: dict[str, Any]) -> dict[str, Any]:
    import bmesh
    from mathutils import Vector

    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    if root is None:
        raise RuntimeError("Falta INT_FINAL_Edificio_IUAC_Root")
    root_mw = root.matrix_world.copy()

    hidden_old: list[str] = []
    for nm in OLD_HVAC_OBJECTS:
        o = bpy.data.objects.get(nm)
        if o is not None:
            o.hide_render = True
            o.hide_viewport = True
            hidden_old.append(nm)

    col = _ensure_collection_single_parent(bpy, HVAC_COL_NAME, HVAC_PARENT_SEC, clear_existing=True)

    by_id = {a["id"]: PROJECT_ROOT / a["model_file"] for a in assets_manifest.get("assets", [])}
    chiller_p = by_id.get("bk_chiller_3fan")
    vert_p = by_id.get("bk_vertical_hvac")
    if not chiller_p or not chiller_p.is_file():
        raise FileNotFoundError(f"Falta modelo bk_chiller_3fan: {chiller_p}")
    if not vert_p or not vert_p.is_file():
        raise FileNotFoundError(f"Falta modelo bk_vertical_hvac: {vert_p}")

    # Nicho exacto en coordenadas locales de INT_FINAL_Edificio_IUAC_Root:
    # X in [-11.50, -7.00], Y in [3.95, 5.50], losa Z = 8.80, tope <= 10.05
    all_new_imgs: set[str] = set()
    chiller_obj, imgs1 = _import_and_place_hvac_glb(
        bpy, col, chiller_p, "HVAC_Hero_Chiller_3Fan",
        target_size_xyz=(2.45, 1.38, 1.05),
        local_center_xy=(-9.95, 4.72),
        local_z_bottom=8.90,
        root_mw=root_mw,
        yaw_deg=0.0,
    )
    all_new_imgs.update(imgs1)

    vert_obj, imgs2 = _import_and_place_hvac_glb(
        bpy, col, vert_p, "HVAC_Hero_Condensadora_Vert",
        target_size_xyz=(0.85, 0.80, 1.15),
        local_center_xy=(-8.05, 4.72),
        local_z_bottom=8.90,
        root_mw=root_mw,
        yaw_deg=90.0,
    )
    all_new_imgs.update(imgs2)

    img_san_stats = _sanitize_imported_images_and_pack(bpy, all_new_imgs)

    # Bastidor galvanizado + neopreno + ducteria con bridas + tuberias Armaflex + tablero NEMA-4
    mat_galv = (
        bpy.data.materials.get("Aluminio_Ducto_HVAC")
        or bpy.data.materials.get("Mat_Cerca_Airside_Acero_Galv")
        or _get_or_make_pbr(bpy, "Mat_HVAC_Galvanizado_L8", (0.58, 0.60, 0.62, 1.0), rough=0.34, met=0.82)
    )
    mat_dark = (
        bpy.data.materials.get("Aluminio_Anodizado_Negro")
        or _get_or_make_pbr(bpy, "Mat_HVAC_Armaflex_Negro", (0.04, 0.045, 0.05, 1.0), rough=0.72, met=0.05)
    )
    mat_nema = (
        bpy.data.materials.get("Gris_Industrial_Azotea")
        or _get_or_make_pbr(bpy, "Mat_HVAC_NEMA4_Gris", (0.42, 0.44, 0.46, 1.0), rough=0.40, met=0.38)
    )
    mat_red_sw = _get_or_make_pbr(bpy, "Mat_HVAC_Switch_Rojo", (0.72, 0.08, 0.07, 1.0), rough=0.36, met=0.10)

    bm_frame = bmesh.new()
    bm_neo = bmesh.new()
    bm_nema = bmesh.new()
    bm_sw = bmesh.new()

    # 1. Almohadillas antivibratorias neopreno + vigas unistrut galvanizadas (Z=8.80..8.90)
    for lx_s in (-11.05, -9.95, -8.85, -8.32, -7.78):
        _add_box_xf(bm_neo, lx_s, 4.22, 8.818, 0.16, 0.16, 0.036, xf=root_mw)
        _add_box_xf(bm_neo, lx_s, 5.22, 8.818, 0.16, 0.16, 0.036, xf=root_mw)
        _add_box_xf(bm_frame, lx_s, 4.72, 8.868, 0.08, 1.24, 0.068, xf=root_mw)
    for ly_s in (4.22, 5.22):
        _add_box_xf(bm_frame, -9.40, ly_s, 8.868, 3.60, 0.07, 0.068, xf=root_mw)

    # 2. Ducteria galvanizada con bridas perimetrales y codo a brocal de losa
    # Lado oeste (-11.35..-11.15)
    _add_box_xf(bm_frame, -11.24, 4.72, 9.24, 0.24, 0.62, 0.42, xf=root_mw)
    _add_box_xf(bm_frame, -11.35, 4.72, 9.02, 0.20, 0.62, 0.44, xf=root_mw)
    for fx_b in (-11.12, -11.26, -11.35):
        _add_box_xf(bm_frame, fx_b, 4.72, 9.24, 0.025, 0.68, 0.48, xf=root_mw)
    # Ducto conector entre chiller y unidad vertical (-8.72..-8.44)
    _add_box_xf(bm_frame, -8.58, 4.92, 9.26, 0.34, 0.46, 0.38, xf=root_mw)
    _add_box_xf(bm_frame, -8.58, 4.92, 9.02, 0.30, 0.42, 0.42, xf=root_mw)
    for fx_b in (-8.74, -8.42):
        _add_box_xf(bm_frame, fx_b, 4.92, 9.26, 0.025, 0.52, 0.44, xf=root_mw)

    # 3. Tuberias de refrigerante con aislamiento negro Armaflex + abrazaderas
    for py_r, pz_r in ((4.36, 9.10), (4.48, 9.18)):
        p0 = root_mw @ Vector((-9.00, py_r, pz_r))
        p1 = root_mw @ Vector((-7.38, py_r, pz_r))
        _add_tube(bm_neo, (p0.x, p0.y, p0.z), (p1.x, p1.y, p1.z), 0.030, segs=8)
    for sx_c in (-8.65, -7.85):
        _add_box_xf(bm_frame, sx_c, 4.42, 9.02, 0.04, 0.24, 0.36, xf=root_mw)

    # 4. Tablero electrico NEMA-4 + interruptor rojo + conduit EMT en (-7.25, 4.78, 8.80..9.95)
    _add_box_xf(bm_nema, -7.25, 4.78, 9.38, 0.42, 0.58, 0.92, xf=root_mw)
    _add_box_xf(bm_frame, -7.25, 4.78, 8.88, 0.34, 0.50, 0.16, xf=root_mw)
    _add_box_xf(bm_sw, -7.02, 4.94, 9.48, 0.05, 0.08, 0.14, xf=root_mw)
    pc0 = root_mw @ Vector((-7.25, 4.52, 9.78))
    pc1 = root_mw @ Vector((-7.25, 4.52, 8.80))
    _add_tube(bm_frame, (pc0.x, pc0.y, pc0.z), (pc1.x, pc1.y, pc1.z), 0.022, segs=6)

    _finalize_bm(bpy, col, "HVAC_Hero_Bastidor_y_Ductos", bm_frame, [mat_galv])
    _finalize_bm(bpy, col, "HVAC_Hero_Neopreno_y_Armaflex", bm_neo, [mat_dark])
    _finalize_bm(bpy, col, "HVAC_Hero_Tablero_NEMA4", bm_nema, [mat_nema])
    _finalize_bm(bpy, col, "HVAC_Hero_Switch_Desconexion", bm_sw, [mat_red_sw])

    print(
        f"[C2_Z6_HVAC] hidden_old={len(hidden_old)} chiller={chiller_obj.name} "
        f"vert={vert_obj.name} imgs={img_san_stats}",
        flush=True,
    )
    return {
        "collection": HVAC_COL_NAME,
        "hidden_old": hidden_old,
        "placed": [chiller_obj.name, vert_obj.name],
        "images_sanitized": img_san_stats,
    }


# ==============================================================================
# IN-BLENDER MAIN
# ==============================================================================
def _run_in_blender(args: argparse.Namespace) -> int:
    import bpy
    from mathutils import Vector

    t0 = time.time()
    in_path = Path(args.input).resolve()
    out_path = Path(args.output).resolve()
    manifest_p = Path(args.manifest).resolve()
    assets_manifest = json.loads(manifest_p.read_text(encoding="utf-8"))

    # Cargar sectores.py para sincronizar VLs
    spec_s = importlib.util.spec_from_file_location("iuac_sectores_c2", str(SCRIPTS_DIR / "iuac_core" / "sectores.py"))
    assert spec_s and spec_s.loader
    sec_mod = importlib.util.module_from_spec(spec_s)
    spec_s.loader.exec_module(sec_mod)

    # Snapshots de integridad pre-proceso
    locked_before = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    iuac_root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    pistas_obj = bpy.data.objects.get("SVBC_Pistas_15_33_y_02_20")
    mw_iuac_before = _mat_matrix_flat(iuac_root)
    mw_pistas_before = _mat_matrix_flat(pistas_obj)
    twr_real = bpy.data.collections.get("M2_Sim_Estado_REAL")
    twr_sim = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
    twr_before = {
        "REAL_hr": bool(twr_real.hide_render) if twr_real else None,
        "REAL_hv": bool(twr_real.hide_viewport) if twr_real else None,
        "SIM_hr": bool(twr_sim.hide_render) if twr_sim else None,
        "SIM_hv": bool(twr_sim.hide_viewport) if twr_sim else None,
    }

    # Ejecutar las 6 mejoras
    res_isla = aplicar_isla_distribuidor_tierra(bpy)
    res_ztech = reconstruir_zonatech_y_cerrar_porton(bpy)
    res_cerca = unificar_cercas_estacionamiento_svbc(bpy)
    res_hvac = reemplazar_hvac_azotea_hero(bpy, assets_manifest)

    # Re-aplicar todos los View Layers desde sectores_escena.json actualizado
    scene = bpy.context.scene
    for vl in scene.view_layers:
        if vl.name == "ViewLayer" or vl.name.startswith("VL_"):
            sec_mod.aplicar_perfil_sector(scene, vl.name, view_layer=vl, sync_compositor=False, json_path=SECTORES_JSON)

    # Purga de huerfanos + pack_all + SUBSURF <= 1
    for _ in range(2):
        try:
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            break
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass
    for o in bpy.data.objects:
        if o.type == "MESH":
            for m in o.modifiers:
                if m.type == "SUBSURF" and (int(m.render_levels) > 1 or int(m.levels) > 1):
                    m.render_levels = min(1, int(m.render_levels))
                    m.levels = min(1, int(m.levels))

    # Aserciones de integridad obligatorias
    locked_after = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = [nm for nm in LOCKED_MATERIALS if locked_before[nm] != locked_after[nm]]
    d_iuac = max((abs(a - b) for a, b in zip(mw_iuac_before or [], _mat_matrix_flat(iuac_root) or [])), default=0.0)
    d_pistas = max((abs(a - b) for a, b in zip(mw_pistas_before or [], _mat_matrix_flat(pistas_obj) or [])), default=0.0)
    max_mat_delta = max(d_iuac, d_pistas)
    twr_after = {
        "REAL_hr": bool(twr_real.hide_render) if twr_real else None,
        "REAL_hv": bool(twr_real.hide_viewport) if twr_real else None,
        "SIM_hr": bool(twr_sim.hide_render) if twr_sim else None,
        "SIM_hv": bool(twr_sim.hide_viewport) if twr_sim else None,
    }
    unpacked_after = [
        im.name for im in bpy.data.images
        if im.name not in ("Render Result", "Viewer Node") and im.source == "FILE" and im.packed_file is None
    ]
    respaldo_col = bpy.data.collections.get("07_Respaldo_Interior_Temporal")
    respaldo_vis = sum(1 for o in respaldo_col.all_objects if not o.hide_render) if respaldo_col else 0
    isla_z = {
        o.name: round(max((o.matrix_world @ Vector(c)).z for c in o.bound_box), 4)
        for o in bpy.data.objects
        if o.name.startswith("Isla_Central_Cesped") and o.type == "MESH"
    }
    baer_mat = bpy.data.materials.get("Ext_Acera_Concreto_Losas_BAER_1022")
    baer_map_ok = bool(baer_mat and baer_mat.use_nodes and baer_mat.node_tree.nodes.get("BAER_Losas_Brick_Map_1022"))
    diag = sec_mod.diagnosticar_sectores(scene, json_path=SECTORES_JSON)

    # Verificar que Realismo_HVAC_Azotea_Hero este excluido en todos los VL_Interior_*
    hvac_exc_interiors: dict[str, bool] = {}
    for vn in ("VL_Interior_APP", "VL_Interior_PB_Ala_Este", "VL_Interior_PA", "VL_Interior_Comedor", "VL_Interior_TWR"):
        vl = scene.view_layers.get(vn)
        if vl is None:
            continue
        lc_h = sec_mod._find_lc_by_name(vl.layer_collection, HVAC_COL_NAME)
        hvac_exc_interiors[vn] = bool(lc_h is None or lc_h.exclude)

    assert not locked_diffs, f"LOCKED_MATERIALS_MODIFIED: {locked_diffs}"
    assert max_mat_delta < 1e-6, f"ANCHOR_MOVED: {max_mat_delta}"
    assert twr_before == twr_after, f"TWR_DUAL_MODIFIED: {twr_before} != {twr_after}"
    assert not unpacked_after, f"UNPACKED_IMAGES: {unpacked_after[:20]}"
    assert respaldo_vis == 143, f"RESPALDO_COUNT: {respaldo_vis}"
    assert all(abs(z - 0.1400) < 0.005 for z in isla_z.values()), f"ISLA_Z_BAD: {isla_z}"
    assert baer_map_ok, "BAER_Losas_Brick_Map_1022 missing!"
    assert diag["todos_interiores_sin_sec05"], f"SEC05_LEAK: {diag['sec05_excluido_en_interiores']}"
    assert all(hvac_exc_interiors.values()), f"HVAC_LEAK_INTERIORS: {hvac_exc_interiors}"

    saved = safe_save_blend(bpy, out_path, compress=True)
    out_mb = round(saved.stat().st_size / 1048576.0, 2)

    report = {
        "input_blend": str(in_path),
        "output_blend": str(saved),
        "output_mb": out_mb,
        "blender_version": bpy.app.version_string,
        "elapsed_s": round(time.time() - t0, 2),
        "comment1_isla_tierra": res_isla,
        "comment2_3_zonatech_y_porton": res_ztech,
        "comment4_5_cercas_svbc": res_cerca,
        "comment6_hvac_azotea": res_hvac,
        "integrity": {
            "locked_mats_intact": len(locked_diffs) == 0,
            "max_matrix_delta": max_mat_delta,
            "twr_dual_preserved": twr_before == twr_after,
            "unpacked_images": len(unpacked_after),
            "respaldo_visible_objs": respaldo_vis,
            "isla_central_cesped_max_z": isla_z,
            "baer_1022_map_ok": baer_map_ok,
            "sec05_excluded_interiors": diag["sec05_excluido_en_interiores"],
            "hvac_excluded_interiors": hvac_exc_interiors,
        },
    }
    if args.report_json:
        rp = Path(args.report_json).resolve()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[C2_6ZONAS_OK] saved={saved.name} ({out_mb} MB) elapsed={report['elapsed_s']}s", flush=True)
    return 0


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Aplica las 6 mejoras visuales en vista aerea C2 (Blender 3.6.23 LTS)")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--report-json", default="")
    p.add_argument("--manifest", default=str(MANIFEST_PATH))
    p.add_argument("--blender-bin", default="")
    p.add_argument("--in-blender", action="store_true")
    return p.parse_args(argv)


def main() -> int:
    args = _parse_args()
    if args.in_blender:
        return _run_in_blender(args)

    # Fase A: descargar y sanear modelos BlenderKit en Python del sistema
    download_blenderkit_hvac_assets()

    blender_bin = resolve_blender_bin(args.blender_bin or None, version="3.6")
    if not blender_bin.is_file():
        raise FileNotFoundError(f"Blender 3.6 no encontrado en: {blender_bin}")
    cmd = [
        str(blender_bin),
        "-b",
        "--factory-startup",
        str(Path(args.input).resolve()),
        "--python-exit-code",
        "1",
        "--python",
        str(Path(__file__).resolve()),
        "--",
        "--in-blender",
        "--input",
        str(Path(args.input).resolve()),
        "--output",
        str(Path(args.output).resolve()),
        "--manifest",
        str(MANIFEST_PATH.resolve()),
    ]
    if args.report_json:
        cmd.extend(["--report-json", str(Path(args.report_json).resolve())])
    print(f"[C2_6ZONAS] Lanzando Blender 3.6: {' '.join(cmd)}", flush=True)
    res = subprocess.run(cmd)
    return int(res.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
