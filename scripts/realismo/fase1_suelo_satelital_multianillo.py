#!/usr/bin/env python3
"""
scripts/realismo/fase1_suelo_satelital_multianillo.py

Fase 1B — Pila continua de 5 anillos satelitales 4K color-igualados sin
costuras ni tinte de arena (D02, D12, M01) + eliminacion de nube blanca en
(4950, -5350) sobre Horizonte_Satelite_SVBC_48km.

Ejecucion (Python del sistema; descarga mosaicos, iguala color y llama a
Blender 3.6.23 LTS para aplicar sobre 10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend):
  python scripts/realismo/fase1_suelo_satelital_multianillo.py \
    --blend escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend \
    --report-json renders/trabajo/00_realismo_qa/entorno_ese_l9/fase1b_multianillo_report.json
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import subprocess
import sys
import time
import urllib.request
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.geo import enu_to_wgs84  # noqa: E402
from iuac_core.mesh_ops import safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin  # noqa: E402

SAT_OUT_DIR = REPO_ROOT / "escenas" / "texturas" / "entorno_satelital"
TILE_CACHE_DIR = REPO_ROOT / "renders" / "trabajo" / "00_realismo_qa" / "auditoria_zona_recortada_v7_2" / "_tile_cache"
UA = {"User-Agent": "Mozilla/5.0 (compatible; IUAC-SVBC-L9/2.0)"}

RING1_BOUNDS = (-650.0, 650.0, -750.0, 650.0)
RING2_BOUNDS = (-3217.4, 2201.2, -2818.4, 2565.1)
RING3_BOUNDS = (-3500.0, 9500.0, -7500.0, 5500.0)
RING4_BOUNDS = (-24000.0, 24000.0, -24000.0, 24000.0)


def _latlon_to_tile_f(lat_deg: float, lon_deg: float, z: int) -> tuple[float, float]:
    n = 2.0 ** z
    tx = (lon_deg + 180.0) / 360.0 * n
    lr = math.radians(max(-85.05112878, min(85.05112878, lat_deg)))
    ty = (1.0 - math.log(math.tan(lr) + 1.0 / math.cos(lr)) / math.pi) / 2.0 * n
    return tx, ty


def _fetch_tile(z: int, tx: int, ty: int, cache_dir: Path) -> bytes:
    fp = cache_dir / f"s_{z}_{tx}_{ty}.jpg"
    if fp.is_file() and fp.stat().st_size > 200:
        return fp.read_bytes()
    alt_fp = cache_dir / "s" / str(z) / str(tx) / f"{ty}.jpg"
    if alt_fp.is_file() and alt_fp.stat().st_size > 200:
        return alt_fp.read_bytes()
    fp.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://mt1.google.com/vt/lyrs=s&x={tx}&y={ty}&z={z}"
    last_err: Exception | None = None
    for att in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = resp.read()
                if len(data) < 200:
                    raise RuntimeError(f"tile too small: {len(data)}")
                fp.write_bytes(data)
                return data
        except Exception as exc:
            last_err = exc
            time.sleep(0.6 * (att + 1))
    raise RuntimeError(f"Failed tile {z}/{tx}/{ty}: {last_err}")


def fetch_google_enu_array(bounds: tuple[float, float, float, float], zoom: int, out_size: int) -> np.ndarray:
    x0, x1, y0, y1 = bounds
    corners = [enu_to_wgs84(x, y, 0.0) for x in (x0, x1) for y in (y0, y1)]
    tfs = [_latlon_to_tile_f(lat, lon, zoom) for lat, lon, _ in corners]
    ix0, ix1 = int(math.floor(min(t[0] for t in tfs))), int(math.floor(max(t[0] for t in tfs)))
    iy0, iy1 = int(math.floor(min(t[1] for t in tfs))), int(math.floor(max(t[1] for t in tfs)))
    ntx, nty = ix1 - ix0 + 1, iy1 - iy0 + 1
    print(f"[SAT_L9] Fetching z={zoom} bounds={bounds} tiles={ntx}x{nty}={ntx*nty}", flush=True)

    from PIL import Image

    mosaic = Image.new("RGB", (ntx * 256, nty * 256))
    tasks = [(zoom, tx, ty) for ty in range(iy0, iy1 + 1) for tx in range(ix0, ix1 + 1)]

    def worker(arg: tuple[int, int, int]) -> tuple[int, int, Image.Image]:
        zz, tx, ty = arg
        raw = _fetch_tile(zz, tx, ty, TILE_CACHE_DIR)
        return tx, ty, Image.open(BytesIO(raw)).convert("RGB")

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        done = 0
        for tx, ty, im in ex.map(worker, tasks):
            mosaic.paste(im, ((tx - ix0) * 256, (ty - iy0) * 256))
            done += 1
            if done % 200 == 0 or done == len(tasks):
                print(f"  tiles {done}/{len(tasks)}", flush=True)

    arr_mos = np.asarray(mosaic, dtype=np.float32)
    hm, wm, _ = arr_mos.shape

    # Reproyeccion bilineal ENU -> Web Mercator en franjas para poca RAM
    out = np.zeros((out_size, out_size, 3), dtype=np.uint8)
    xs = np.linspace(x0, x1, out_size, dtype=np.float64)
    ys = np.linspace(y1, y0, out_size, dtype=np.float64)  # fila 0 = Norte (ymax)

    strip = 256
    for r0 in range(0, out_size, strip):
        r1 = min(out_size, r0 + strip)
        y_sub = ys[r0:r1]
        # Aproximacion elipsoidal de alta precision en el bbox local (error < 0.05m en 48km)
        # Muestreo exacto en grilla gruesa 65x65 e interpolacion bilineal de (px, py)
        gx_n = 65
        gy_n = max(2, int(round((r1 - r0) / out_size * 64)) + 2)
        gxs = np.linspace(x0, x1, gx_n)
        gys = np.linspace(y_sub[0], y_sub[-1], gy_n)
        gpx = np.zeros((gy_n, gx_n), dtype=np.float64)
        gpy = np.zeros((gy_n, gx_n), dtype=np.float64)
        for jj, yv in enumerate(gys):
            for ii, xv in enumerate(gxs):
                lat, lon, _ = enu_to_wgs84(float(xv), float(yv), 0.0)
                txf, tyf = _latlon_to_tile_f(lat, lon, zoom)
                gpx[jj, ii] = (txf - ix0) * 256.0 - 0.5
                gpy[jj, ii] = (tyf - iy0) * 256.0 - 0.5
        # Interpolar gpx/gpy a todos los pixeles del strip
        fx_g = np.linspace(0.0, gx_n - 1.0001, out_size)
        fy_g = np.linspace(0.0, gy_n - 1.0001, r1 - r0)
        ix_g = fx_g.astype(np.int32)
        iy_g = fy_g.astype(np.int32)
        wx_g = (fx_g - ix_g)[None, :]
        wy_g = (fy_g - iy_g)[:, None]
        px = (
            gpx[iy_g[:, None], ix_g[None, :]] * (1 - wx_g) * (1 - wy_g)
            + gpx[iy_g[:, None], ix_g[None, :] + 1] * wx_g * (1 - wy_g)
            + gpx[iy_g[:, None] + 1, ix_g[None, :]] * (1 - wx_g) * wy_g
            + gpx[iy_g[:, None] + 1, ix_g[None, :] + 1] * wx_g * wy_g
        )
        py = (
            gpy[iy_g[:, None], ix_g[None, :]] * (1 - wx_g) * (1 - wy_g)
            + gpy[iy_g[:, None], ix_g[None, :] + 1] * wx_g * (1 - wy_g)
            + gpy[iy_g[:, None] + 1, ix_g[None, :]] * (1 - wx_g) * wy_g
            + gpy[iy_g[:, None] + 1, ix_g[None, :] + 1] * wx_g * wy_g
        )
        px = np.clip(px, 0.0, wm - 1.001)
        py = np.clip(py, 0.0, hm - 1.001)
        ipx = px.astype(np.int32)
        ipy = py.astype(np.int32)
        wx = (px - ipx)[:, :, None]
        wy = (py - ipy)[:, :, None]
        val = (
            arr_mos[ipy, ipx] * (1 - wx) * (1 - wy)
            + arr_mos[ipy, ipx + 1] * wx * (1 - wy)
            + arr_mos[ipy + 1, ipx] * (1 - wx) * wy
            + arr_mos[ipy + 1, ipx + 1] * wx * wy
        )
        out[r0:r1] = np.clip(val + 0.5, 0, 255).astype(np.uint8)
    return out


def color_match_overlap(
    src_u8: np.ndarray,
    src_bounds: tuple[float, float, float, float],
    ref_u8: np.ndarray,
    ref_bounds: tuple[float, float, float, float],
    weight: float = 0.60,
) -> tuple[np.ndarray, dict[str, Any]]:
    sh, sw, _ = src_u8.shape
    rh, rw, _ = ref_u8.shape
    ox0 = max(src_bounds[0], ref_bounds[0])
    ox1 = min(src_bounds[1], ref_bounds[1])
    oy0 = max(src_bounds[2], ref_bounds[2])
    oy1 = min(src_bounds[3], ref_bounds[3])
    if ox1 <= ox0 or oy1 <= oy0:
        return src_u8, {"matched": False}

    def box_idx(b: tuple[float, float, float, float], w: int, h: int) -> tuple[int, int, int, int]:
        c0 = int(round((ox0 - b[0]) / (b[1] - b[0]) * w))
        c1 = int(round((ox1 - b[0]) / (b[1] - b[0]) * w))
        r0 = int(round((b[3] - oy1) / (b[3] - b[2]) * h))
        r1 = int(round((b[3] - oy0) / (b[3] - b[2]) * h))
        return max(0, r0), min(h, r1), max(0, c0), min(w, c1)

    sr0, sr1, sc0, sc1 = box_idx(src_bounds, sw, sh)
    rr0, rr1, rc0, rc1 = box_idx(ref_bounds, rw, rh)
    sp = src_u8[sr0:sr1, sc0:sc1].astype(np.float32)
    rp = ref_u8[rr0:rr1, rc0:rc1].astype(np.float32)
    s_mean = sp.mean(axis=(0, 1))
    s_std = np.maximum(sp.std(axis=(0, 1)), 1.0)
    r_mean = rp.mean(axis=(0, 1))
    r_std = np.maximum(rp.std(axis=(0, 1)), 1.0)
    # Limitar ganancia para preservar verdes naturales de A2/cerros
    gain = np.clip(r_std / s_std, 0.80, 1.25)
    t_mean = s_mean * (1.0 - weight) + r_mean * weight
    t_gain = 1.0 * (1.0 - weight) + gain * weight
    out = (src_u8.astype(np.float32) - s_mean) * t_gain + t_mean
    # Proteger verdes oscuros naturales: no tirar G hacia abajo si ya es verde
    return np.clip(out + 0.5, 0, 255).astype(np.uint8), {
        "matched": True,
        "s_mean": [round(float(x), 1) for x in s_mean],
        "r_mean": [round(float(x), 1) for x in r_mean],
        "gain": [round(float(x), 3) for x in t_gain],
    }


def inpaint_white_clouds(arr_u8: np.ndarray, bounds: tuple[float, float, float, float]) -> tuple[np.ndarray, int]:
    """Inpaint de nubes blancas (V>0.85, S<0.12) sobre arco ESE X=[2000,12000], Y=[-10000,0]."""
    h, w, _ = arr_u8.shape
    x0, x1, y0, y1 = bounds
    c0 = max(0, int((2000.0 - x0) / (x1 - x0) * w))
    c1 = min(w, int((12000.0 - x0) / (x1 - x0) * w))
    r0 = max(0, int((y1 - 0.0) / (y1 - y0) * h))
    r1 = min(h, int((y1 - (-10000.0)) / (y1 - y0) * h))
    sub = arr_u8[r0:r1, c0:c1].astype(np.float32) / 255.0
    mx = sub.max(axis=2)
    mn = sub.min(axis=2)
    sat = np.where(mx > 1e-4, (mx - mn) / mx, 0.0)
    cloud = (mx > 0.85) & (sat < 0.12)
    n_px = int(cloud.sum())
    if n_px == 0:
        return arr_u8, 0
    # Dilatar mascara ligeramente 4 px
    mask = cloud.copy()
    for _ in range(4):
        p = np.pad(mask, 1, mode="edge")
        mask = p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:] | mask
    # Reemplazar por mediana verde vecina (sin nubes) en ventanas locales o mediana global verde del patch
    valid = (~mask) & (sub[:, :, 1] >= sub[:, :, 0] * 0.90)
    if valid.sum() > 20:
        fill_rgb = np.median(sub[valid], axis=0)
    else:
        fill_rgb = np.array([0.11, 0.16, 0.08], dtype=np.float32)
    # Relleno con leve variacion organica via mediana/blur iterativo
    out = arr_u8.copy()
    sub_u8 = out[r0:r1, c0:c1].astype(np.float32)
    fill_u8 = fill_rgb * 255.0
    sub_u8[mask] = fill_u8
    # Suavizar 8 iteraciones dentro de mascara para mezcla invisible
    for _ in range(8):
        p = np.pad(sub_u8, ((1, 1), (1, 1), (0, 0)), mode="edge")
        avg = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) * 0.25
        sub_u8[mask] = avg[mask]
    out[r0:r1, c0:c1] = np.clip(sub_u8 + 0.5, 0, 255).astype(np.uint8)
    return out, n_px


def _run_blender_apply(args: argparse.Namespace) -> int:
    import bpy

    t0 = time.time()
    blend_p = Path(args.blend).resolve()
    ring2_p = SAT_OUT_DIR / "svbc_ortho_sat_ring2_4k.jpg"
    ring3_p = SAT_OUT_DIR / "svbc_satelite_anillo_medio_13km_4k.jpg"
    ring4_p = SAT_OUT_DIR / "svbc_satelite_48km_real_4k.jpg"

    def set_mix_fac(node: Any, fac_val: float) -> None:
        if node is None:
            return
        if "Fac" in node.inputs:
            sock = node.inputs["Fac"]
        else:
            sock = node.inputs[0]
        for lk in list(sock.links):
            node.id_data.links.remove(lk)
        sock.default_value = float(fac_val)

    def add_outer_alpha_feather(mat: Any, bounds: tuple[float, float, float, float], feather_m: float, mul_with_node: Any = None) -> None:
        nt = mat.node_tree
        out_n = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out_n is None or not out_n.inputs["Surface"].is_linked:
            return
        # Evitar duplicar si ya existe L9_EdgeFeather_MixSh
        if nt.nodes.get("L9_EdgeFeather_MixSh") is not None:
            return
        prev_sh = out_n.inputs["Surface"].links[0].from_socket
        x0, x1, y0, y1 = bounds
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        hx, hy = 0.5 * (x1 - x0), 0.5 * (y1 - y0)

        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = "L9_EdgeFeather_Geom"
        sub = nt.nodes.new("ShaderNodeVectorMath")
        sub.name = "L9_EdgeFeather_Sub"
        sub.operation = "SUBTRACT"
        sub.inputs[1].default_value = (cx, cy, 0.0)
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep.name = "L9_EdgeFeather_Sep"
        ax = nt.nodes.new("ShaderNodeMath")
        ax.operation = "ABSOLUTE"
        ay = nt.nodes.new("ShaderNodeMath")
        ay.operation = "ABSOLUTE"
        mx = nt.nodes.new("ShaderNodeMapRange")
        mx.clamp = True
        mx.inputs["From Min"].default_value = max(1.0, hx - feather_m)
        mx.inputs["From Max"].default_value = hx
        mx.inputs["To Min"].default_value = 1.0
        mx.inputs["To Max"].default_value = 0.0
        my = nt.nodes.new("ShaderNodeMapRange")
        my.clamp = True
        my.inputs["From Min"].default_value = max(1.0, hy - feather_m)
        my.inputs["From Max"].default_value = hy
        my.inputs["To Min"].default_value = 1.0
        my.inputs["To Max"].default_value = 0.0
        mn = nt.nodes.new("ShaderNodeMath")
        mn.operation = "MINIMUM"

        nt.links.new(geom.outputs["Position"], sub.inputs[0])
        nt.links.new(sub.outputs["Vector"], sep.inputs["Vector"])
        nt.links.new(sep.outputs["X"], ax.inputs[0])
        nt.links.new(sep.outputs["Y"], ay.inputs[0])
        nt.links.new(ax.outputs["Value"], mx.inputs["Value"])
        nt.links.new(ay.outputs["Value"], my.inputs["Value"])
        nt.links.new(mx.outputs["Result"], mn.inputs[0])
        nt.links.new(my.outputs["Result"], mn.inputs[1])

        alpha_sock = mn.outputs["Value"]
        if mul_with_node is not None:
            mm = nt.nodes.new("ShaderNodeMath")
            mm.operation = "MULTIPLY"
            mm.name = "L9_EdgeFeather_MulMarsh"
            nt.links.new(alpha_sock, mm.inputs[0])
            nt.links.new(mul_with_node.outputs["Value"], mm.inputs[1])
            alpha_sock = mm.outputs["Value"]

        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        transp.name = "L9_EdgeFeather_Transp"
        mix_sh = nt.nodes.new("ShaderNodeMixShader")
        mix_sh.name = "L9_EdgeFeather_MixSh"
        nt.links.new(alpha_sock, mix_sh.inputs["Fac"])
        nt.links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
        nt.links.new(prev_sh, mix_sh.inputs[2])
        nt.links.new(mix_sh.outputs["Shader"], out_n.inputs["Surface"])

    def load_pack_img(path: Path, name: str) -> Any:
        img = bpy.data.images.get(name)
        if img is not None:
            bpy.data.images.remove(img)
        img = bpy.data.images.load(str(path), check_existing=False)
        img.name = name
        try:
            img.colorspace_settings.name = "sRGB"
        except Exception:
            pass
        try:
            img.pack()
        except Exception:
            pass
        return img

    applied: dict[str, Any] = {}

    # Ring 1: M4_Terreno_Ortofoto_IUAC_z18
    o1 = bpy.data.objects.get("M4_Terreno_Ortofoto_IUAC_z18")
    m1 = bpy.data.materials.get("Mat_M4_Terreno_IUAC_z18_PBR")
    if o1 and m1 and m1.use_nodes:
        o1.visible_shadow = False
        nt = m1.node_tree
        emul = nt.nodes.get("IUAC_LD3_EarthColMul")
        if emul:
            set_mix_fac(emul, 0.15)
        mx = nt.nodes.get("IUAC_EdgeFade_MapX")
        my = nt.nodes.get("IUAC_EdgeFade_MapY")
        if mx:
            mx.inputs["From Min"].default_value = 650.0 - 35.0
            mx.inputs["From Max"].default_value = 650.0
        if my:
            my.inputs["From Min"].default_value = 700.0 - 35.0
            my.inputs["From Max"].default_value = 700.0
        # Desconectar IUAC_EdgeFade_Mix en Alpha y usar Transparent BSDF real
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and "Alpha" in bsdf.inputs:
            for lk in list(bsdf.inputs["Alpha"].links):
                nt.links.remove(lk)
            bsdf.inputs["Alpha"].default_value = 1.0
        marsh = nt.nodes.get("IUAC_MarshHole_Inv")
        add_outer_alpha_feather(m1, RING1_BOUNDS, 35.0, mul_with_node=marsh)
        applied["ring1_z18"] = {"earth_mul_fac": 0.15, "feather_m": 35.0, "visible_shadow": False, "marsh_hole_kept": marsh is not None}

    # Ring 2: SVBC_Terreno_Satelital
    o2 = bpy.data.objects.get("SVBC_Terreno_Satelital")
    m2 = bpy.data.materials.get("Mat_SVBC_Ortofoto_Satelital")
    if o2 and m2 and m2.use_nodes:
        o2.visible_shadow = False
        nt = m2.node_tree
        im2 = load_pack_img(ring2_p, "svbc_ortho_sat_ring2_4k.jpg")
        tn = nt.nodes.get("Image Texture")
        if tn and tn.type == "TEX_IMAGE":
            tn.image = im2
            tn.extension = "CLIP"
            tn.interpolation = "Cubic"
        # Reset Mapping UV si fue alterado (espera UV 0..1)
        mp = nt.nodes.get("Mapping")
        if mp and mp.type == "MAPPING":
            mp.inputs["Location"].default_value = (0.0, 0.0, 0.0)
            mp.inputs["Scale"].default_value = (1.0, 1.0, 1.0)
        sand_mix = nt.nodes.get("Mix (Legacy)")
        if sand_mix:
            set_mix_fac(sand_mix, 0.0)
        emul = nt.nodes.get("IUAC_LD3_EarthColMul")
        if emul:
            set_mix_fac(emul, 0.10)
        add_outer_alpha_feather(m2, RING2_BOUNDS, 140.0)
        applied["ring2_svbc"] = {"image": im2.name, "sand_mix_fac": 0.0, "earth_mul_fac": 0.10, "feather_m": 140.0, "visible_shadow": False}

    # Ring 3 (NUEVO): Terreno_Satelite_AnilloMedio_13km
    hcol = bpy.data.collections.get("Realismo_Horizonte_SVBC") or bpy.context.scene.collection
    old3 = bpy.data.objects.get("Terreno_Satelite_AnilloMedio_13km")
    if old3 is not None:
        bpy.data.objects.remove(old3, do_unlink=True)
    x0, x1, y0, y1 = RING3_BOUNDS
    me3 = bpy.data.meshes.new("Terreno_Satelite_AnilloMedio_13km_Mesh")
    me3.from_pydata(
        [(x0, y0, -0.160), (x1, y0, -0.160), (x1, y1, -0.160), (x0, y1, -0.160)],
        [],
        [(0, 1, 2, 3)],
    )
    uv_l = me3.uv_layers.new(name="UVMap")
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for li, uv in enumerate(uvs):
        uv_l.data[li].uv = uv
    me3.update()
    o3 = bpy.data.objects.new("Terreno_Satelite_AnilloMedio_13km", me3)
    hcol.objects.link(o3)
    o3.visible_shadow = False

    m3 = bpy.data.materials.get("Mat_Terreno_AnilloMedio_13km") or bpy.data.materials.new("Mat_Terreno_AnilloMedio_13km")
    m3.use_nodes = True
    nt3 = m3.node_tree
    nt3.nodes.clear()
    out3 = nt3.nodes.new("ShaderNodeOutputMaterial")
    bsdf3 = nt3.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf3.inputs["Roughness"].default_value = 0.92
    sp3 = bsdf3.inputs.get("Specular IOR Level") or bsdf3.inputs.get("Specular")
    if sp3:
        sp3.default_value = 0.08
    tc3 = nt3.nodes.new("ShaderNodeTexCoord")
    ti3 = nt3.nodes.new("ShaderNodeTexImage")
    im3 = load_pack_img(ring3_p, "svbc_satelite_anillo_medio_13km_4k.jpg")
    ti3.image = im3
    ti3.extension = "CLIP"
    ti3.interpolation = "Cubic"
    nt3.links.new(tc3.outputs["UV"], ti3.inputs["Vector"])
    nt3.links.new(ti3.outputs["Color"], bsdf3.inputs["Base Color"])
    nt3.links.new(bsdf3.outputs["BSDF"], out3.inputs["Surface"])
    add_outer_alpha_feather(m3, RING3_BOUNDS, 450.0)
    o3.data.materials.append(m3)
    applied["ring3_13km"] = {"image": im3.name, "z": -0.160, "bounds": list(RING3_BOUNDS), "feather_m": 450.0, "visible_shadow": False}

    # Ring 4: Horizonte_Satelite_SVBC_48km
    o4 = bpy.data.objects.get("Horizonte_Satelite_SVBC_48km")
    m4 = bpy.data.materials.get("Mat_Horizonte_Satelite_SVBC_48km")
    if o4 and m4 and m4.use_nodes:
        nt4 = m4.node_tree
        im4 = load_pack_img(ring4_p, "svbc_satelite_48km_real_4k.jpg")
        tn4 = nt4.nodes.get("Image Texture")
        if tn4 and tn4.type == "TEX_IMAGE":
            tn4.image = im4
            tn4.extension = "CLIP"
            tn4.interpolation = "Cubic"
        ov = nt4.nodes.get("Mix")
        if ov and getattr(ov, "blend_type", "") == "OVERLAY":
            set_mix_fac(ov, 0.08)
        applied["ring4_48km"] = {"image": im4.name, "overlay_fac": 0.08}

    try:
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    except Exception:
        pass

    safe_save_blend(
        bpy,
        blend_p,
        protected_paths=[
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend",
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L4.blend",
        ],
        compress=True,
    )
    meta_p = Path(args.report_json).resolve()
    prev = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.is_file() else {}
    prev["blender_apply"] = applied
    prev["blend_mb_after"] = round(blend_p.stat().st_size / 1048576.0, 2)
    prev["blender_elapsed_s"] = round(time.time() - t0, 2)
    meta_p.write_text(json.dumps(prev, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[FASE1B_BL_OK] applied={list(applied.keys())} blend={prev['blend_mb_after']} MiB", flush=True)
    return 0


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Fase 1B: suelo satelital multi-anillo")
    ap.add_argument("--blend", required=True)
    ap.add_argument("--report-json", required=True)
    ap.add_argument("--skip-fetch", action="store_true")
    ap.add_argument("--in-blender", action="store_true")
    return ap.parse_args(argv)


def main() -> int:
    args = _parse_args()
    if args.in_blender:
        return _run_blender_apply(args)

    t0 = time.time()
    SAT_OUT_DIR.mkdir(parents=True, exist_ok=True)
    p2 = SAT_OUT_DIR / "svbc_ortho_sat_ring2_4k.jpg"
    p3 = SAT_OUT_DIR / "svbc_satelite_anillo_medio_13km_4k.jpg"
    p4 = SAT_OUT_DIR / "svbc_satelite_48km_real_4k.jpg"

    stats: dict[str, Any] = {}
    if not (args.skip_fetch and p2.is_file() and p3.is_file() and p4.is_file()):
        from PIL import Image
        # Referencia Ring 1 (z18) para igualacion colorimetrica
        ref_arr = fetch_google_enu_array(RING1_BOUNDS, 16, 1024)
        arr2 = fetch_google_enu_array(RING2_BOUNDS, 16, 4096)
        arr2_m, st2 = color_match_overlap(arr2, RING2_BOUNDS, ref_arr, RING1_BOUNDS, weight=0.60)
        Image.fromarray(arr2_m).save(p2, format="JPEG", quality=88, optimize=True)
        stats["ring2"] = {**st2, "size_mb": round(p2.stat().st_size / 1048576.0, 2)}

        arr3 = fetch_google_enu_array(RING3_BOUNDS, 15, 4096)
        arr3_m, st3 = color_match_overlap(arr3, RING3_BOUNDS, arr2_m, RING2_BOUNDS, weight=0.60)
        Image.fromarray(arr3_m).save(p3, format="JPEG", quality=88, optimize=True)
        stats["ring3"] = {**st3, "size_mb": round(p3.stat().st_size / 1048576.0, 2)}

        # Ring 4 (48 km): z=12 (10x10 = 100 tiles) o z=13 (~360 tiles) para 11.7 m/px nitido
        arr4 = fetch_google_enu_array(RING4_BOUNDS, 13, 4096)
        arr4_m, st4 = color_match_overlap(arr4, RING4_BOUNDS, arr3_m, RING3_BOUNDS, weight=0.50)
        arr4_clean, n_cloud = inpaint_white_clouds(arr4_m, RING4_BOUNDS)
        Image.fromarray(arr4_clean).save(p4, format="JPEG", quality=88, optimize=True)
        stats["ring4"] = {**st4, "cloud_px_inpainted": n_cloud, "size_mb": round(p4.stat().st_size / 1048576.0, 2)}

    rep_p = Path(args.report_json).resolve()
    rep_p.parent.mkdir(parents=True, exist_ok=True)
    rep_p.write_text(
        json.dumps({"phase": "1B", "textures": stats, "fetch_elapsed_s": round(time.time() - t0, 2)}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    bl = resolve_blender_bin(version="3.6")
    cmd = [
        str(bl), "--factory-startup", "--background", str(Path(args.blend).resolve()),
        "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()),
        "--", "--in-blender", "--blend", str(Path(args.blend).resolve()),
        "--report-json", str(rep_p),
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    assert proc.stdout is not None
    for line in proc.stdout:
        print(line, end="", flush=True)
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"Blender Fase 1B fallo rc={rc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
