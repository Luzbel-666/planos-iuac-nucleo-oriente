"""
scripts/realismo/aplicar_cerros_blenderkit_y_satelite.py

Reemplaza los cerros falsos/huecos por:
  1. Entorno satelital real ESRI World Imagery (`4096x4096`, `48x48 km`) con
     micro-detalle World Space (`dirt_aerial_02` + `grass_ground`) para evitar
     la franja beige borrosa tras los hangares.
  2. 4 modelos 3D reales y sólidos de cordilleras de BlenderKit (`resolution_2K`,
     SIN `bk_rugged_mountain` que tenía la cara trasera abierta):
       - `bk_mountain_range.blend` (Mountain Range Terrain)
       - `bk_eroded_mountain.blend` (Eroded Mountain Terrain)
       - `bk_green_mountain.blend` (Green Mountain Terrain)
       - `bk_background_mountain.blend` (Background Mountain)
  3. Shader PBR World Space fotorrealista en TODAS las montañas (`aerial_grass_rock`
     + `aerial_rocks_02` doble escala sin estiramiento UV, `AmbientOcclusion` 160m
     para oscurecer quebradas reales, máscara de pendiente `N.z < 0.84` para roca
     expuesta y verdes de bosque montano oscuro fieles al satélite ESRI).
  4. 18 cordones escalonados en 3 capas de profundidad en las ubicaciones y alturas
     reales de Copernicus DEM 90m + satélite ESRI (Valle del Neverí abierto hasta
     16 km; Mar Caribe W–NW con 0 cerros).
  5. Bosque perimetral reforzado (2,000 árboles + 220 palmas) y 180 edificios bajos.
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

ORIGIN_LAT = 10.107926
ORIGIN_LON = -64.685611
R_N = 6379000.0
R_M = 6336000.0
COS_LAT0 = math.cos(math.radians(ORIGIN_LAT))

GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
MASTER_REALISMO = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
BK_DIR = GDRIVE_ROOT / "escenas" / "assets" / "blenderkit_cerros"
DEM_DIR = GDRIVE_ROOT / "escenas" / "assets" / "dem_svbc"
PH_MTN_DIR = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo" / "mountain_terrain"
SAT_4K = DEM_DIR / "svbc_satelite_esri_48km_4k.jpg"
SAT_ANNOT_SRC = Path(r"C:\Users\javie\.gemini\antigravity\brain\193abca3-9d43-4d21-aaa9-e2ab5a9cb788\scratch\svbc_satelite_entorno_real.jpg")
SAT_ANNOT_DST = GDRIVE_ROOT / "03_Recursos y Scripts" / "Cartografia_NextGIS" / "svbc_satelite_entorno_real.jpg"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")
UA = {"User-Agent": "Mozilla/5.0"}

# Solo modelos sólidos cerrados (bk_rugged_mountain eliminado por cara abierta)
BK_ASSETS = [
    ("valley", "866328b6-8354-4f86-be57-e6cde52dfc4a", "bk_mountain_valley.blend"),
    ("rocky", "bfb0b503-5d42-4636-ab33-6c1bf16b0431", "bk_rocky_mountain.blend"),
    ("green", "89f98cdc-491c-4fca-82d8-b6ba4d25a715", "bk_green_mountain.blend"),
    ("bg", "924eaed7-a06b-41ca-976d-498f4353e06b", "bk_background_mountain.blend"),
]

# 18 cordones escalonados en 3 capas de profundidad reales (Copernicus DEM 90m + ESRI)
# (nombre, rumbo_az_deg, dist_km, altura_m, ancho_km, prof_ratio, tpl_pref, rot_offset_deg)
REAL_MOUNTAINS = [
    # --- Capa 1: Estribaciones cercanas (6.8 - 10.5 km) ---
    ("Cerro_El_Morro_Lecheria", 16.0, 10.5, 115.0, 2.5, 0.55, "rocky", 12.0),
    ("Cordon_Venezuela_NE_01", 32.0, 7.6, 155.0, 4.2, 0.65, "valley", 18.0),
    ("Cordon_Pozuelos_NE_02", 41.0, 8.2, 225.0, 4.8, 0.68, "green", -14.0),
    ("Cordon_PuertoLaCruz_NE_03", 50.0, 9.0, 275.0, 5.2, 0.70, "valley", 24.0),
    ("Cordon_Naricual_SE_01", 126.0, 9.4, 240.0, 5.2, 0.68, "rocky", -18.0),
    ("Cordon_ElPilar_SE_02", 136.0, 8.6, 215.0, 4.8, 0.66, "valley", 15.0),
    ("Cordon_Barbacoas_SSE_03", 146.0, 8.0, 165.0, 4.4, 0.64, "green", 32.0),
    # --- Capa 2: Cordones intermedios (11.0 - 15.0 km) ---
    ("Estribacion_Vidono_Mid_01", 58.0, 11.8, 345.0, 6.4, 0.72, "valley", -10.0),
    ("Estribacion_Vidono_Mid_02", 68.0, 13.0, 415.0, 7.2, 0.74, "rocky", 22.0),
    ("Cordon_Naricual_Mid_01", 108.0, 14.2, 295.0, 6.8, 0.70, "valley", 16.0),
    ("Cordon_Naricual_Mid_02", 120.0, 13.8, 345.0, 7.0, 0.72, "bg", -20.0),
    # --- Capa 3: Macizo principal Serranía del Turimiquire & fondo (16.0 - 21.5 km) ---
    ("Serrania_Turimiquire_N_01", 52.0, 16.5, 580.0, 9.2, 0.76, "valley", 8.0),
    ("Serrania_Turimiquire_C_02", 61.0, 17.0, 755.0, 10.5, 0.78, "bg", -12.0),
    ("Serrania_Turimiquire_E_03", 72.0, 17.8, 620.0, 9.8, 0.76, "rocky", 19.0),
    ("Serrania_Turimiquire_EE_04", 82.0, 19.2, 510.0, 8.8, 0.74, "bg", -25.0),
    # Valle del Río Neverí (085-103°): 100% abierto y plano hasta 16 km; solo cordón lejano a 20.5 km
    ("Fondo_Valle_Neveri_E_01", 92.0, 20.5, 430.0, 8.6, 0.70, "valley", 14.0),
    ("Fondo_Valle_Neveri_ESE_02", 101.0, 20.8, 420.0, 8.4, 0.70, "green", -16.0),
    # Cerros hacia Píritu / Clarines (SSW - SW)
    ("Cerro_Piritu_Clarines_SW", 214.0, 17.2, 375.0, 10.0, 0.74, "valley", 10.0),
]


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


def _download_blenderkit_models() -> dict[str, str]:
    BK_DIR.mkdir(parents=True, exist_ok=True)
    ok_map: dict[str, str] = {}
    for key, asset_id, fname in BK_ASSETS:
        dst = BK_DIR / fname
        if dst.is_file() and dst.stat().st_size > 100_000:
            print(f"[bk] CACHE {fname} ({dst.stat().st_size / 1048576.0:.1f} MB)", flush=True)
            ok_map[key] = str(dst)
            continue
        try:
            su = f"https://www.blenderkit.com/api/v1/search/?query=asset_base_id:{asset_id}"
            with urllib.request.urlopen(urllib.request.Request(su, headers=UA), timeout=25) as r:
                res = json.loads(r.read().decode("utf-8"))["results"][0]
            files_all = res.get("files", [])
            b_files = []
            for ftype in ("resolution_2K", "resolution_1K", "blend"):
                b_files = [f for f in files_all if f.get("fileType") == ftype]
                if b_files:
                    break
            if not b_files:
                print(f"[bk] WARN sin archivo blend para {asset_id}", flush=True)
                continue
            tier = b_files[0].get("fileType", "blend")
            dl_api = b_files[0]["downloadUrl"] + "?scene_uuid=00000000-0000-0000-0000-000000000001"
            with urllib.request.urlopen(urllib.request.Request(dl_api, headers=UA), timeout=25) as r2:
                file_url = json.loads(r2.read().decode("utf-8"))["filePath"]
            with urllib.request.urlopen(urllib.request.Request(file_url, headers=UA), timeout=180) as r3:
                data = r3.read()
            sz_mb = len(data) / 1048576.0
            if sz_mb > 220.0:
                print(f"[bk] WARN {fname} ({tier}) muy pesado ({sz_mb:.1f} MB), omitiendo", flush=True)
                continue
            tmp = dst.with_suffix(".blend.part")
            tmp.write_bytes(data)
            os.replace(str(tmp), str(dst))
            print(f"[bk] DL {fname} ({sz_mb:.1f} MB, {tier}) | {res.get('name')}", flush=True)
            ok_map[key] = str(dst)
        except Exception as e:
            print(f"[bk] WARN falló {fname}: {e}", flush=True)

    (BK_DIR / "manifest.json").write_text(json.dumps(ok_map, indent=2), encoding="utf-8")
    return ok_map


def _build_esri_satellite_4k(half_span_m: float = 24000.0, zoom: int = 12, out_size: int = 4096) -> None:
    from PIL import Image  # type: ignore

    if SAT_4K.is_file() and SAT_4K.stat().st_size > 500_000:
        print(f"[sat] CACHE {SAT_4K.name} ({SAT_4K.stat().st_size / 1048576.0:.2f} MB)", flush=True)
        return
    DEM_DIR.mkdir(parents=True, exist_ok=True)
    lat_n, lon_e = enu_to_latlon(half_span_m + 1500.0, half_span_m + 1500.0)
    lat_s, lon_w = enu_to_latlon(-(half_span_m + 1500.0), -(half_span_m + 1500.0))
    tx0f, ty0f = latlon_to_tile(lat_n, lon_w, zoom)
    tx1f, ty1f = latlon_to_tile(lat_s, lon_e, zoom)
    tx_min, tx_max = int(math.floor(tx0f)), int(math.floor(tx1f))
    ty_min, ty_max = int(math.floor(ty0f)), int(math.floor(ty1f))

    ntx = tx_max - tx_min + 1
    nty = ty_max - ty_min + 1
    t_dir = DEM_DIR / f"esri_z{zoom}"
    t_dir.mkdir(parents=True, exist_ok=True)
    canvas = Image.new("RGB", (ntx * 256, nty * 256))
    for tx in range(tx_min, tx_max + 1):
        for ty in range(ty_min, ty_max + 1):
            fp = t_dir / f"{ty}_{tx}.jpg"
            if not fp.is_file() or fp.stat().st_size < 1024:
                url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{zoom}/{ty}/{tx}"
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                    fp.write_bytes(r.read())
            im = Image.open(fp).convert("RGB")
            canvas.paste(im, ((tx - tx_min) * 256, (ty - ty_min) * 256))

    cl_n, cl_e = enu_to_latlon(half_span_m, half_span_m)
    cl_s, cl_w = enu_to_latlon(-half_span_m, -half_span_m)
    cx0, cy0 = latlon_to_tile(cl_n, cl_w, zoom)
    cx1, cy1 = latlon_to_tile(cl_s, cl_e, zoom)
    px0 = int(round((cx0 - tx_min) * 256.0))
    py0 = int(round((cy0 - ty_min) * 256.0))
    px1 = int(round((cx1 - tx_min) * 256.0))
    py1 = int(round((cy1 - ty_min) * 256.0))
    cropped = canvas.crop((px0, py0, px1, py1)).resize((out_size, out_size), Image.Resampling.LANCZOS)
    tmp = SAT_4K.with_suffix(".jpg.part")
    cropped.save(tmp, format="JPEG", quality=92)
    os.replace(str(tmp), str(SAT_4K))
    print(f"[sat] Guardado mapa 4K -> {SAT_4K} ({SAT_4K.stat().st_size / 1048576.0:.2f} MB)", flush=True)


def prepare_assets() -> int:
    t0 = time.time()
    ok_map = _download_blenderkit_models()
    if not ok_map:
        raise RuntimeError("No se pudo descargar ningún modelo de cordillera de BlenderKit.")
    _build_esri_satellite_4k()
    if SAT_ANNOT_SRC.is_file():
        SAT_ANNOT_DST.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SAT_ANNOT_SRC, SAT_ANNOT_DST)
    print(f"[assets] Listo en {time.time() - t0:.1f}s | modelos={list(ok_map.keys())}", flush=True)
    return 0


# ---------------------------------------------------------------------------
# Blender Worker (compatible 3.6.23 LTS y 4.5.9 LTS, idempotente)
# ---------------------------------------------------------------------------

def _spec_input(bsdf: Any) -> Any:
    return bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")


def _smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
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


def _load_and_pack_img(bpy: Any, fp: Path, colorspace: str = "sRGB") -> Any:
    img = bpy.data.images.get(fp.name) or bpy.data.images.load(str(fp), check_existing=True)
    img.colorspace_settings.name = colorspace
    if img.packed_file is None:
        img.pack()
    return img


def _mix_node(nt: Any, data_type: str, blend_type: str = "MIX", loc: tuple[float, float] = (0, 0)) -> tuple[Any, Any, Any, Any, Any]:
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
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "FLOAT"
    n.location = loc
    return n, n.inputs[0], n.inputs[2], n.inputs[3], n.outputs[0]


def _build_realistic_mountain_shader(bpy: Any, mtn_dir: Path) -> Any:
    """
    Shader PBR World Space fotorrealista de Cordillera Tropical (Anzoátegui):
    - Sin estiramiento UV ni lavado pastel menta.
    - Dual-escala 220m / 55m con aerial_grass_rock + aerial_rocks_02.
    - Ambient Occlusion (160 m) oscureciendo quebradas y pliegues reales de la malla.
    - Máscara de pendiente N.z < 0.84 revelando roca gris-ocre en escarpes.
    - Normal Map (1.45) + Bump de copa forestal (0.55).
    """
    mat_nm = "Mat_Cordillera_Real_SVBC"
    mat = bpy.data.materials.get(mat_nm) or bpy.data.materials.new(mat_nm)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    def get_img(fname: str, cs: str) -> Any:
        im = bpy.data.images.get(fname)
        if im is not None:
            im.colorspace_settings.name = cs
            return im
        fp = mtn_dir / fname
        if fp.is_file():
            return _load_and_pack_img(bpy, fp, cs)
        return None

    agr_d = get_img("aerial_grass_rock_diff_2k.jpg", "sRGB")
    agr_n = get_img("aerial_grass_rock_nor_gl_2k.jpg", "Non-Color")
    agr_r = get_img("aerial_grass_rock_rough_2k.jpg", "Non-Color")
    ar2_d = get_img("aerial_rocks_02_diff_2k.jpg", "sRGB")
    ar2_n = get_img("aerial_rocks_02_nor_gl_2k.jpg", "Non-Color")

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1280, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (940, 0)
    bsdf.inputs["Roughness"].default_value = 0.93
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.12
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1680, 0)

    mp_a = nt.nodes.new("ShaderNodeMapping")
    mp_a.location = (-1400, 320)
    mp_a.inputs["Scale"].default_value = (0.0045, 0.0045, 0.0045)
    nt.links.new(geom.outputs["Position"], mp_a.inputs["Vector"])

    mp_b = nt.nodes.new("ShaderNodeMapping")
    mp_b.location = (-1400, 0)
    mp_b.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(37.0))
    mp_b.inputs["Scale"].default_value = (0.018, 0.018, 0.018)
    nt.links.new(geom.outputs["Position"], mp_b.inputs["Vector"])

    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.location = (-1400, -340)
    n_mac.inputs["Scale"].default_value = 0.00065
    n_mac.inputs["Detail"].default_value = 6.0
    n_mac.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    n_det = nt.nodes.new("ShaderNodeTexNoise")
    n_det.location = (-1400, -600)
    n_det.inputs["Scale"].default_value = 0.0032
    n_det.inputs["Detail"].default_value = 7.0
    n_det.inputs["Roughness"].default_value = 0.68
    nt.links.new(geom.outputs["Position"], n_det.inputs["Vector"])

    def dual_ws(img: Any, y: float, fallback: tuple[float, float, float, float]) -> Any:
        if img is None:
            rgb = nt.nodes.new("ShaderNodeRGB")
            rgb.location = (-840, y)
            rgb.outputs[0].default_value = fallback
            return rgb.outputs[0]
        t1 = nt.nodes.new("ShaderNodeTexImage")
        t1.location = (-1120, y + 110)
        t1.image = img
        nt.links.new(mp_a.outputs["Vector"], t1.inputs["Vector"])

        t2 = nt.nodes.new("ShaderNodeTexImage")
        t2.location = (-1120, y - 110)
        t2.image = img
        nt.links.new(mp_b.outputs["Vector"], t2.inputs["Vector"])

        _, mf, m1, m2, mo = _mix_node(nt, "RGBA", "MIX", (-820, y))
        nt.links.new(n_mac.outputs["Fac"], mf)
        nt.links.new(t1.outputs["Color"], m1)
        nt.links.new(t2.outputs["Color"], m2)
        return mo

    col_veg_raw = dual_ws(agr_d, 640, (0.05, 0.08, 0.03, 1.0))
    nor_veg = dual_ws(agr_n, 160, (0.5, 0.5, 1.0, 1.0))
    rgh_veg = dual_ws(agr_r, -200, (0.9, 0.9, 0.9, 1.0))
    col_rk_raw = dual_ws(ar2_d, -580, (0.20, 0.18, 0.14, 1.0))
    nor_rk = dual_ws(ar2_n, -960, (0.5, 0.5, 1.0, 1.0))

    # Bosque tropical montano profundo (fiel al satélite ESRI de Barcelona / Turimiquire)
    _, pf, p1, p2, p_out = _mix_node(nt, "FLOAT", "MIX", (-820, 960))
    pf.default_value = 0.45
    nt.links.new(n_mac.outputs["Fac"], p1)
    nt.links.new(n_det.outputs["Fac"], p2)

    ramp_forest = nt.nodes.new("ShaderNodeValToRGB")
    ramp_forest.location = (-540, 960)
    ramp_forest.color_ramp.elements[0].position = 0.25
    ramp_forest.color_ramp.elements[0].color = (0.022, 0.052, 0.018, 1.0)  # selva/quebrada oscura
    ramp_forest.color_ramp.elements[1].position = 0.78
    ramp_forest.color_ramp.elements[1].color = (0.072, 0.092, 0.036, 1.0)  # ladera verde-oliva soleada
    nt.links.new(p_out, ramp_forest.inputs["Fac"])

    hsv_v = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_v.location = (-540, 640)
    hsv_v.inputs["Saturation"].default_value = 1.10
    hsv_v.inputs["Value"].default_value = 0.62
    nt.links.new(col_veg_raw, hsv_v.inputs["Color"])

    _, vf, v1, v2, v_out = _mix_node(nt, "RGBA", "MULTIPLY", (-240, 740))
    vf.default_value = 0.88
    nt.links.new(hsv_v.outputs["Color"], v1)
    nt.links.new(ramp_forest.outputs["Color"], v2)

    # Máscara de pendiente física (N.z < 0.84 -> roca expuesta en escarpes)
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_n.location = (-540, -340)
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    mr_sl = nt.nodes.new("ShaderNodeMapRange")
    mr_sl.clamp = True
    mr_sl.location = (-320, -340)
    mr_sl.inputs["From Min"].default_value = 0.72
    mr_sl.inputs["From Max"].default_value = 0.88
    mr_sl.inputs["To Min"].default_value = 1.0
    mr_sl.inputs["To Max"].default_value = 0.0
    nt.links.new(sep_n.outputs["Z"], mr_sl.inputs["Value"])

    hsv_rk = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_rk.location = (-320, -580)
    hsv_rk.inputs["Saturation"].default_value = 0.75
    hsv_rk.inputs["Value"].default_value = 0.45
    nt.links.new(col_rk_raw, hsv_rk.inputs["Color"])

    _, rf_c, rc1, rc2, col_slope = _mix_node(nt, "RGBA", "MIX", (80, 520))
    nt.links.new(mr_sl.outputs["Result"], rf_c)
    nt.links.new(v_out, rc1)
    nt.links.new(hsv_rk.outputs["Color"], rc2)

    # Ambient Occlusion (160 m) oscureciendo cañadas y quebradas reales
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.location = (80, 820)
    ao.inputs["Distance"].default_value = 160.0

    mr_ao = nt.nodes.new("ShaderNodeMapRange")
    mr_ao.clamp = True
    mr_ao.location = (300, 820)
    mr_ao.inputs["From Min"].default_value = 0.25
    mr_ao.inputs["From Max"].default_value = 0.95
    mr_ao.inputs["To Min"].default_value = 0.42
    mr_ao.inputs["To Max"].default_value = 1.05
    nt.links.new(ao.outputs["AO"], mr_ao.inputs["Value"])

    _, aof, ao1, ao2, col_final = _mix_node(nt, "RGBA", "MULTIPLY", (580, 560))
    aof.default_value = 0.85
    nt.links.new(col_slope, ao1)
    nt.links.new(mr_ao.outputs["Result"], ao2)
    nt.links.new(col_final, bsdf.inputs["Base Color"])

    # Roughness 0.84..0.96
    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.clamp = True
    mr_r.location = (580, -140)
    mr_r.inputs["To Min"].default_value = 0.84
    mr_r.inputs["To Max"].default_value = 0.96
    nt.links.new(rgh_veg, mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    # Normal Map (1.45) + Bump de grano forestal (0.55)
    _, nf, n1, n2, n_out = _mix_node(nt, "RGBA", "MIX", (120, -480))
    nt.links.new(mr_sl.outputs["Result"], nf)
    nt.links.new(nor_veg, n1)
    nt.links.new(nor_rk, n2)

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (420, -480)
    nmap.inputs["Strength"].default_value = 1.45
    nt.links.new(n_out, nmap.inputs["Color"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.location = (180, -820)
    vor.inputs["Scale"].default_value = 0.042
    nt.links.new(geom.outputs["Position"], vor.inputs["Vector"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (660, -560)
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 3.5
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(nmap.outputs["Normal"], bump.inputs["Normal"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _import_blenderkit_template(bpy: Any, blend_path: Path, tpl_name: str, tpl_col: Any, shared_mat: Any) -> Any:
    from mathutils import Vector  # type: ignore

    try:
        with bpy.data.libraries.load(str(blend_path), link=False) as (data_from, data_to):
            data_to.objects = list(data_from.objects)
    except OSError as e:
        print(f"[bk] WARN omitiendo {blend_path.name} (versión Blender incompatible): {e}", flush=True)
        return None

    mesh_objs = [o for o in data_to.objects if o is not None and o.type == "MESH" and len(o.data.polygons) > 100]
    if not mesh_objs:
        for o in data_to.objects:
            if o is not None:
                bpy.data.objects.remove(o, do_unlink=True)
        return None

    main_obj = max(mesh_objs, key=lambda o: len(o.data.polygons))
    for o in data_to.objects:
        if o is not None and o != main_obj:
            bpy.data.objects.remove(o, do_unlink=True)

    main_obj.name = tpl_name
    tpl_col.objects.link(main_obj)
    main_obj.parent = None
    main_obj.hide_viewport = False
    main_obj.hide_render = False
    bpy.context.view_layer.update()

    if main_obj.modifiers:
        for m in main_obj.modifiers:
            if m.type == "SUBSURF":
                m.levels = min(m.levels, 3)
                m.render_levels = min(m.render_levels, 3)
        deps = bpy.context.evaluated_depsgraph_get()
        eval_obj = main_obj.evaluated_get(deps)
        baked_mesh = bpy.data.meshes.new_from_object(eval_obj, preserve_all_data_layers=True, depsgraph=deps)
        main_obj.modifiers.clear()
        main_obj.data = baked_mesh
        print(f"[bk] Modificadores horneados {tpl_name}: {len(baked_mesh.polygons):,} polys", flush=True)

    n_polys = len(main_obj.data.polygons)
    if n_polys > 70_000:
        mod = main_obj.modifiers.new("Decimate_BK", "DECIMATE")
        mod.ratio = 55_000.0 / float(n_polys)
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        eval_obj = main_obj.evaluated_get(deps)
        dec_mesh = bpy.data.meshes.new_from_object(eval_obj, preserve_all_data_layers=True, depsgraph=deps)
        main_obj.modifiers.clear()
        main_obj.data = dec_mesh
        print(f"[bk] Decimado {tpl_name}: {n_polys:,} -> {len(dec_mesh.polygons):,} polys", flush=True)

    mesh = main_obj.data
    main_obj.location = (0.0, 0.0, 0.0)
    main_obj.rotation_euler = (0.0, 0.0, 0.0)
    main_obj.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()

    xs = [v.co.x for v in mesh.vertices]
    ys = [v.co.y for v in mesh.vertices]
    zs = [v.co.z for v in mesh.vertices]
    cx, cy, z0 = 0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys)), min(zs)
    dx, dy = max(xs) - min(xs), max(ys) - min(ys)
    rx, ry = max(0.5 * dx, 1e-3), max(0.5 * dy, 1e-3)
    # Taper elíptico radial 360°: elimina cortes verticales cuadrados y huecos bajo la base
    for v in mesh.vertices:
        vx = v.co.x - cx
        vy = v.co.y - cy
        vz = v.co.z - z0
        r_norm = math.hypot(vx / rx, vy / ry)
        taper = 1.0 - _smoothstep(0.55, 0.94, r_norm)
        v.co.x = vx
        v.co.y = vy
        v.co.z = vz * taper
    mesh.update()

    zs_new = [v.co.z for v in mesh.vertices]
    dz = max(zs_new) - min(zs_new)
    if dx < 1e-3 or dy < 1e-3 or dz < 1e-3:
        return None

    # Aplicar shader PBR World Space de Cordillera Real
    mesh.materials.clear()
    mesh.materials.append(shared_mat)
    for p in mesh.polygons:
        p.use_smooth = True

    main_obj.hide_render = True
    main_obj.hide_viewport = True
    main_obj.location = Vector((0.0, 0.0, -2000.0))
    print(f"[bk] Plantilla {tpl_name}: {len(mesh.polygons):,} polys | dims=({dx:.1f}, {dy:.1f}, {dz:.1f})", flush=True)
    return (main_obj, dx, dy, dz)


def _build_satellite_ground_plane(bpy: Any, bmesh: Any, col: Any, sat_path: Path) -> None:
    img = _load_and_pack_img(bpy, sat_path, "sRGB")
    mat_nm = "Mat_Horizonte_Satelite_SVBC_48km"
    mat = bpy.data.materials.get(mat_nm) or bpy.data.materials.new(mat_nm)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (820, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (500, 0)
    bsdf.inputs["Roughness"].default_value = 0.92
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.14
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-780, 200)
    ti = nt.nodes.new("ShaderNodeTexImage")
    ti.location = (-480, 200)
    ti.image = img
    ti.extension = "EXTEND"
    nt.links.new(tc.outputs["UV"], ti.inputs["Vector"])

    # Mezclar micro-detalle World Space (35m) para evitar aspecto beige borroso entre 0.7 y 3 km
    img_dirt = bpy.data.images.get("dirt_aerial_02_diff_2k.jpg")
    if img_dirt is not None:
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.location = (-780, -200)
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-560, -200)
        mp.inputs["Scale"].default_value = (0.028, 0.028, 0.028)
        nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])
        td = nt.nodes.new("ShaderNodeTexImage")
        td.location = (-320, -200)
        td.image = img_dirt
        nt.links.new(mp.outputs["Vector"], td.inputs["Vector"])
        _, mf, m1, m2, mo = _mix_node(nt, "RGBA", "OVERLAY", (-20, 120))
        mf.default_value = 0.28
        nt.links.new(ti.outputs["Color"], m1)
        nt.links.new(td.outputs["Color"], m2)
        col_src = mo
    else:
        col_src = ti.outputs["Color"]

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.location = (220, 120)
    hsv.inputs["Saturation"].default_value = 0.92
    hsv.inputs["Value"].default_value = 0.85
    nt.links.new(col_src, hsv.inputs["Color"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

    half = 24000.0
    bm = bmesh.new()
    v0 = bm.verts.new((-half, -half, -0.22))
    v1 = bm.verts.new((half, -half, -0.22))
    v2 = bm.verts.new((half, half, -0.22))
    v3 = bm.verts.new((-half, half, -0.22))
    f = bm.faces.new([v0, v1, v2, v3])
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for loop, uv in zip(f.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        loop[uv_layer].uv = uv
    mesh = bpy.data.meshes.new("Horizonte_Satelite_SVBC_48km_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    mesh.update()
    col.objects.link(bpy.data.objects.new("Horizonte_Satelite_SVBC_48km", mesh))
    print(f"[sat] Plano satelital 48x48 km con micro-detalle creado -> {sat_path.name}", flush=True)


def _create_gn_instance_points(bpy: Any, pts_obj: Any, target_col: Any, smin: float, smax: float, seed: int, ng_name: str) -> None:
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
    n_sc.inputs[2].default_value = smin
    n_sc.inputs[3].default_value = smax
    n_sc.inputs[8].default_value = seed + 17

    n_iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_iop.location = (180, 0)
    ng.links.new(n_in.outputs["Geometry"], n_iop.inputs["Points"])

    n_src = ng.nodes.new("GeometryNodeCollectionInfo")
    n_src.location = (-220, 180)
    n_src.transform_space = "ORIGINAL"
    n_src.inputs["Collection"].default_value = target_col
    n_src.inputs["Separate Children"].default_value = False
    n_src.inputs["Reset Children"].default_value = False
    ng.links.new(n_src.outputs["Instances"], n_iop.inputs["Instance"])

    ng.links.new(n_comb.outputs["Vector"], n_iop.inputs["Rotation"])
    ng.links.new(n_sc.outputs[1], n_iop.inputs["Scale"])
    ng.links.new(n_iop.outputs["Instances"], n_out.inputs["Geometry"])

    mod = pts_obj.modifiers.new(name=ng_name, type="NODES")
    mod.node_group = ng
    mod.show_viewport = False
    mod.show_render = True


def _build_airside_road_exclusion_bvhs(bpy: Any) -> dict[str, Any]:
    """Construye BVHTrees mundiales de plataformas, rodajes, pistas, terminal y vias."""
    from pathlib import Path
    import importlib.util

    sec_path = Path(__file__).resolve().parents[1] / "iuac_core" / "sectores.py"
    if sec_path.is_file():
        spec = importlib.util.spec_from_file_location("iuac_core_sectores_cerros", str(sec_path))
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod.construir_bvhs_exclusion_airside_y_vialidad(bpy)

    from mathutils.bvhtree import BVHTree  # type: ignore

    bvhs: dict[str, Any] = {}
    for nm in (
        "SVBC_Plataformas_Aprons",
        "SVBC_Calles_de_Rodaje",
        "SVBC_Pistas_15_33_y_02_20",
        "SVBC_Terminal",
    ):
        o = bpy.data.objects.get(nm)
        if o is not None and o.type == "MESH" and o.data and len(o.data.polygons) > 0:
            mw = o.matrix_world
            bvhs[nm] = BVHTree.FromPolygons([mw @ v.co for v in o.data.vertices], [p.vertices[:] for p in o.data.polygons])
    for cn in (
        "B1_Vialidad_Reconstruida_WGS84",
        "Realismo_Vialidad_Bloque3_SEG09C",
        "Realismo_Vias_Acceso_Hangares_Oeste",
        "Realismo_Vialidad_Acceso_Terminal",
    ):
        c = bpy.data.collections.get(cn)
        if c is None:
            continue
        for o in c.all_objects:
            if o.type != "MESH" or not o.data or o.hide_render or len(o.data.polygons) == 0:
                continue
            nl = o.name.lower()
            if any(t in nl for t in ("brocal", "acera", "poste", "farola", "linea", "cebra", "flecha", "vehiculo")):
                continue
            if any(t in nl for t in ("asfalto", "calzada", "ramal", "acceso", "retorno", "rampa", "bulevar", "enlac", "conector", "loop", "via_")):
                mw = o.matrix_world
                bvhs[f"ROAD:{o.name}"] = BVHTree.FromPolygons([mw @ v.co for v in o.data.vertices], [p.vertices[:] for p in o.data.polygons])
    return bvhs


def _hits_airside_or_road(px: float, py: float, bvhs: dict[str, Any], margin_m: float = 3.0) -> bool:
    from mathutils import Vector  # type: ignore

    offsets = [(0.0, 0.0)]
    if margin_m > 0.0:
        for k in range(8):
            a = k * math.pi / 4.0
            offsets.append((margin_m * math.cos(a), margin_m * math.sin(a)))
        for k in range(4):
            a = k * math.pi / 2.0 + math.pi / 4.0
            offsets.append((0.5 * margin_m * math.cos(a), 0.5 * margin_m * math.sin(a)))
    direction = Vector((0.0, 0.0, -1.0))
    for dx, dy in offsets:
        origin = Vector((px + dx, py + dy, 50.0))
        for bvh in bvhs.values():
            if bvh.ray_cast(origin, direction, 100.0)[0] is not None:
                return True
    return False


def _build_perimeter_trees_and_city(bpy: Any, bmesh: Any, col: Any) -> None:
    from mathutils import Matrix  # type: ignore

    excl_bvhs = _build_airside_road_exclusion_bvhs(bpy)
    rng = random.Random(2026)
    perim_pts, palm_pts = [], []
    tries = 0
    while len(perim_pts) < 2000 and tries < 40000:
        tries += 1
        r = rng.uniform(440.0, 2350.0)
        ang = rng.uniform(0.0, 2.0 * math.pi)
        px, py = r * math.cos(ang), r * math.sin(ang)
        if not (px > 435.0 or (px > 180.0 and py < -400.0) or (px > -150.0 and py > 560.0)):
            continue
        if excl_bvhs and -1600.0 <= px <= 1600.0 and -1600.0 <= py <= 1600.0:
            if _hits_airside_or_road(px, py, excl_bvhs, margin_m=3.0):
                continue
        perim_pts.append((px, py, -0.15))

    tries = 0
    while len(palm_pts) < 220 and tries < 10000:
        tries += 1
        r = rng.uniform(460.0, 1850.0)
        ang = rng.uniform(0.0, 2.0 * math.pi)
        px, py = r * math.cos(ang), r * math.sin(ang)
        if not (px > 435.0 or (px > 180.0 and py < -400.0) or (px > -150.0 and py > 560.0)):
            continue
        if excl_bvhs and -1600.0 <= px <= 1600.0 and -1600.0 <= py <= 1600.0:
            if _hits_airside_or_road(px, py, excl_bvhs, margin_m=3.0):
                continue
        palm_pts.append((px, py, -0.15))

    tpl_shade = bpy.data.collections.get("_Tpl_shade_tree_a")
    if tpl_shade is not None:
        m_pp = bpy.data.meshes.new("Horizonte_Bosque_Perimetral_Pts_Mesh")
        m_pp.from_pydata(perim_pts, [], [])
        m_pp.update()
        o_pp = bpy.data.objects.new("Horizonte_Bosque_Perimetral", m_pp)
        col.objects.link(o_pp)
        _create_gn_instance_points(bpy, o_pp, tpl_shade, 0.95, 1.75, 811, "GN_Horizonte_Bosque_Perimetral")

    tpl_palm = bpy.data.collections.get("_Tpl_M4_palm_a")
    if tpl_palm is not None:
        m_pm = bpy.data.meshes.new("Horizonte_Palmas_Perimetral_Pts_Mesh")
        m_pm.from_pydata(palm_pts, [], [])
        m_pm.update()
        o_pm = bpy.data.objects.new("Horizonte_Palmas_Perimetral", m_pm)
        col.objects.link(o_pm)
        _create_gn_instance_points(bpy, o_pm, tpl_palm, 0.85, 1.35, 919, "GN_Horizonte_Palmas_Perimetral")

    defs = (
        ("Mat_Horiz_Pared_Crema", (0.50, 0.47, 0.41, 1.0)),
        ("Mat_Horiz_Pared_Gris", (0.40, 0.41, 0.42, 1.0)),
        ("Mat_Horiz_Pared_Ocre", (0.46, 0.38, 0.29, 1.0)),
        ("Mat_Horiz_Techo_Terracota", (0.26, 0.13, 0.09, 1.0)),
        ("Mat_Horiz_Techo_Zinc", (0.22, 0.23, 0.24, 1.0)),
        ("Mat_Horiz_Techo_Concreto", (0.18, 0.18, 0.17, 1.0)),
    )
    urb_mats = []
    for nm, rgba in defs:
        m = bpy.data.materials.get(nm) or bpy.data.materials.new(nm)
        m.use_nodes = True
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Roughness"].default_value = 0.90
            sp = _spec_input(bsdf)
            if sp is not None:
                sp.default_value = 0.14
        urb_mats.append(m)

    bm_u = bmesh.new()
    tall = 0
    for _ in range(180):
        ux, uy = rng.uniform(540.0, 1550.0), rng.uniform(-620.0, 880.0)
        uw, ud = rng.uniform(7.0, 15.0), rng.uniform(6.0, 13.0)
        if ux > 880.0 and tall < 15:
            uh = rng.uniform(9.0, 12.0)
            tall += 1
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
    col.objects.link(bpy.data.objects.new("Horizonte_Silueta_Urbana", m_u))
    print("[horiz] Bosque perimetral (2,000 + 220 palmas) y 180 edificios bajos OK", flush=True)


def run_blender_worker(args: argparse.Namespace) -> int:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()
    bk_dir = Path(args.bk_dir).resolve()
    sat_path = Path(args.sat_jpg).resolve()
    mtn_dir = Path(args.mtn_dir).resolve()

    manifest_p = bk_dir / "manifest.json"
    if not manifest_p.is_file():
        raise FileNotFoundError(f"Falta manifest.json en {bk_dir}")
    bk_manifest: dict[str, str] = json.loads(manifest_p.read_text(encoding="utf-8"))

    print(f"[bk_svbc] Abriendo {in_blend} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    size_before_mb = in_blend.stat().st_size / 1048576.0

    for cam in bpy.data.cameras:
        if cam.clip_end < 30000.0:
            cam.clip_end = 30000.0

    col = _get_or_replace_collection(bpy, "Realismo_Horizonte_SVBC")
    tpl_col = _get_or_replace_collection(bpy, "_Tpl_Horizonte_Assets")
    tpl_col.hide_render = False
    tpl_col.hide_viewport = False

    _build_satellite_ground_plane(bpy, bmesh, col, sat_path)
    shared_mtn_mat = _build_realistic_mountain_shader(bpy, mtn_dir)

    templates: dict[str, tuple[Any, float, float, float]] = {}
    for key, _, fname in BK_ASSETS:
        if key in bk_manifest:
            bp = bk_dir / Path(bk_manifest[key]).name
            if bp.is_file():
                tpl = _import_blenderkit_template(bpy, bp, f"_Tpl_BK_Cerro_{key}", tpl_col, shared_mtn_mat)
                if tpl is not None:
                    templates[key] = tpl

    if not templates:
        raise RuntimeError("No se pudo importar ninguna plantilla sólida de BlenderKit.")
    avail_keys = list(templates.keys())

    placed = 0
    for nm, az_deg, dist_km, height_m, width_km, prof_ratio, pref, rot_off_deg in REAL_MOUNTAINS:
        key = pref if pref in templates else avail_keys[placed % len(avail_keys)]
        tpl_obj, dx, dy, dz = templates[key]
        az_rad = math.radians(az_deg)
        dist_m = dist_km * 1000.0
        px, py = dist_m * math.sin(az_rad), dist_m * math.cos(az_rad)

        inst = bpy.data.objects.new(nm, tpl_obj.data)
        sx = (width_km * 1000.0) / dx
        sy = (width_km * 1000.0 * prof_ratio) / dy
        sz = (height_m + 5.0) / dz
        inst.location = (px, py, -5.0)  # faldas 360° suavizadas se entierran limpias bajo z=-0.22 m
        inst.rotation_euler = (0.0, 0.0, math.radians(-az_deg + rot_off_deg))
        inst.scale = (sx, sy, sz)
        inst.hide_render = False
        inst.hide_viewport = False
        col.objects.link(inst)
        placed += 1
        print(f"[bk_svbc] {nm}: az={az_deg:05.1f}° d={dist_km:4.1f}km h={height_m:5.0f}m w={width_km:4.1f}km tpl={key}", flush=True)

    _build_perimeter_trees_and_city(bpy, bmesh, col)

    # Purgar texturas huérfanas de bk_rugged_mountain anterior
    try:
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    except Exception:
        pass
    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        print(f"[bk_svbc] WARN pack_all: {e}", flush=True)

    unpacked = [img.name for img in bpy.data.images if img.source == "FILE" and img.packed_file is None and img.users > 0]
    webp_imgs = [img.name for img in bpy.data.images if img.name.lower().endswith(".webp") or (img.filepath and img.filepath.lower().endswith(".webp"))]
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    size_after_mb = out_blend.stat().st_size / 1048576.0
    print(f"[bk_svbc] LISTO | {placed} cordones sólidos | {size_before_mb:.1f} -> {size_after_mb:.1f} MB | unpacked={len(unpacked)} | webp={len(webp_imgs)} | {time.time() - t0:.1f}s", flush=True)
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_blend = Path(args.input).resolve() if args.input else MASTER_REALISMO
    bk_dir = Path(args.bk_dir).resolve() if args.bk_dir else BK_DIR
    sat_jpg = Path(args.sat_jpg).resolve() if args.sat_jpg else SAT_4K
    mtn_dir = Path(args.mtn_dir).resolve() if args.mtn_dir else PH_MTN_DIR
    if not (bk_dir / "manifest.json").is_file() or not sat_jpg.is_file():
        prepare_assets()

    with tempfile.TemporaryDirectory(prefix="iuac_bk_") as tmp_dir:
        tmp_out = Path(tmp_dir) / in_blend.name
        cmd = [
            str(DEFAULT_BLENDER), "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--blender-worker",
            "--input", str(in_blend),
            "--output", str(tmp_out),
            "--bk-dir", str(bk_dir),
            "--sat-jpg", str(sat_jpg),
            "--mtn-dir", str(mtn_dir),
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
    p.add_argument("--bk-dir", default=str(BK_DIR))
    p.add_argument("--sat-jpg", default=str(SAT_4K))
    p.add_argument("--mtn-dir", default=str(PH_MTN_DIR))
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.prepare_assets:
        raise SystemExit(prepare_assets())
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller(a))
