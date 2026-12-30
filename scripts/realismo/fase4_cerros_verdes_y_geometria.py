#!/usr/bin/env python3
"""
scripts/realismo/fase4_cerros_verdes_y_geometria.py

Fase 4A — Malla continua DEM real AWS Mapzen Terrarium z=12
(Cordillera_DEM_Real_ESE_24km, X=[1500,24000], Y=[-16000,14000]) +
re-ingenieria de Mat_Cordillera_Real_SVBC con paleta verde selva compensada
para sol dorado (1.0, 0.72, 0.42), AO rapido (samples=4, only_local=True) y
ocultamiento de cordones sinteticos ESE (M05).

Uso:
  python scripts/realismo/fase4_cerros_verdes_y_geometria.py \
    --blend escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend \
    --report-json renders/trabajo/00_realismo_qa/entorno_ese_l9/fase4a_cerros_report.json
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
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.geo import enu_to_wgs84  # noqa: E402
from iuac_core.mesh_ops import enforce_up_z_normals, safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin  # noqa: E402

DEM_DIR = REPO_ROOT / "escenas" / "assets" / "dem_svbc" / "z12"
DEM_NPZ = REPO_ROOT / "escenas" / "assets" / "dem_svbc" / "cordillera_dem_ese_24km.npz"

DEM_BOUNDS = (1500.0, 24000.0, -16000.0, 14000.0)
NX, NY = 160, 170
ELEV_AIRPORT = 5.0

SYNTHETIC_CORDONS_TO_CHECK = (
    "Cordon_Barbacoas_SSE_03",
    "Cordon_ElPilar_SE_02",
    "Cordon_Naricual_SE_01",
    "Cordon_Naricual_Mid_01",
    "Cordon_Naricual_Mid_02",
    "Fondo_Valle_Neveri_E_01",
    "Fondo_Valle_Neveri_ESE_02",
    "Serrania_Turimiquire_E_03",
    "Serrania_Turimiquire_EE_04",
    "Serrania_Turimiquire_C_02",
    "Serrania_Turimiquire_N_01",
    "Estribacion_Vidono_Mid_01",
    "Estribacion_Vidono_Mid_02",
    "Cordon_Pozuelos_NE_02",
    "Cordon_PuertoLaCruz_NE_03",
    "Cordon_Venezuela_NE_01",
)
PRESERVED_CERROS = ("Cerro_El_Morro_Lecheria", "Cerro_Piritu_Clarines_SW")


def _latlon_to_tile_f(lat_deg: float, lon_deg: float, z: int) -> tuple[float, float]:
    n = 2.0 ** z
    tx = (lon_deg + 180.0) / 360.0 * n
    lr = math.radians(lat_deg)
    ty = (1.0 - math.asinh(math.tan(lr)) / math.pi) / 2.0 * n
    return tx, ty


def fetch_and_build_dem_npz(z: int = 12) -> dict[str, Any]:
    from PIL import Image

    x0, x1, y0, y1 = DEM_BOUNDS
    corners = [enu_to_wgs84(x, y, 0.0) for x in (x0, x1) for y in (y0, y1)]
    txs = [_latlon_to_tile_f(lat, lon, z)[0] for lat, lon, _ in corners]
    tys = [_latlon_to_tile_f(lat, lon, z)[1] for lat, lon, _ in corners]
    tx0, tx1 = int(math.floor(min(txs))), int(math.floor(max(txs)))
    ty0, ty1 = int(math.floor(min(tys))), int(math.floor(max(tys)))
    DEM_DIR.mkdir(parents=True, exist_ok=True)
    tasks = [(tx, ty) for ty in range(ty0, ty1 + 1) for tx in range(tx0, tx1 + 1)]
    print(f"[DEM] Downloading/loading {len(tasks)} Terrarium z={z} tiles ({tx0}..{tx1}, {ty0}..{ty1})...", flush=True)

    def fetch(pair: tuple[int, int]) -> tuple[int, int, Path]:
        tx, ty = pair
        fp = DEM_DIR / f"{tx}_{ty}.png"
        if not fp.is_file() or fp.stat().st_size < 1000:
            url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{tx}/{ty}.png"
            for att in range(3):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "IUAC-DEM/2.0"})
                    with urllib.request.urlopen(req, timeout=30) as r:
                        fp.write_bytes(r.read())
                    break
                except Exception:
                    if att == 2:
                        raise
                    time.sleep(1.0 + att)
        return tx, ty, fp

    mosaic = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256), dtype=np.float32)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for tx, ty, fp in ex.map(fetch, tasks):
            rgb = np.asarray(Image.open(fp).convert("RGB"), dtype=np.float32)
            elev = (rgb[:, :, 0] * 256.0 + rgb[:, :, 1] + rgb[:, :, 2] / 256.0) - 32768.0
            ry, rx = (ty - ty0) * 256, (tx - tx0) * 256
            mosaic[ry : ry + 256, rx : rx + 256] = elev

    xs = np.linspace(x0, x1, NX, dtype=np.float64)
    ys = np.linspace(y0, y1, NY, dtype=np.float64)
    h_tot, w_tot = mosaic.shape
    zz_raw = np.zeros((NY, NX), dtype=np.float32)
    for j, yv in enumerate(ys):
        for i, xv in enumerate(xs):
            lat, lon, _ = enu_to_wgs84(float(xv), float(yv), 0.0)
            txf, tyf = _latlon_to_tile_f(lat, lon, z)
            px = float(np.clip((txf - tx0) * 256.0 - 0.5, 0.0, w_tot - 1.001))
            py = float(np.clip((tyf - ty0) * 256.0 - 0.5, 0.0, h_tot - 1.001))
            ix, iy = int(px), int(py)
            fx, fy = px - ix, py - iy
            v = (
                mosaic[iy, ix] * (1 - fx) * (1 - fy)
                + mosaic[iy, ix + 1] * fx * (1 - fy)
                + mosaic[iy + 1, ix] * (1 - fx) * fy
                + mosaic[iy + 1, ix + 1] * fx * fy
            )
            zz_raw[j, i] = float(v) - ELEV_AIRPORT

    # Suavizado Laplace ligero sobre zonas elevadas (> 12m) para evitar escalonado 8-bit
    p = np.pad(zz_raw, 1, mode="edge")
    lap = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] + 4.0 * zz_raw) / 8.0
    zz_s = np.where(zz_raw > 12.0, 0.65 * zz_raw + 0.35 * lap, zz_raw)

    # Clamp costero/llanura limpio: rel <= 21.0 -> -10.0 m, 21..38 -> smoothstep (0% clipping en A1/borde oeste A2)
    t = np.clip((zz_s - 21.0) / 17.0, 0.0, 1.0)
    sm = t * t * (3.0 - 2.0 * t)
    zz = np.where(zz_s <= 21.0, -10.0, np.where(zz_s < 38.0, -10.0 + (zz_s + 10.0) * sm, zz_s)).astype(np.float32)

    np.savez_compressed(DEM_NPZ, xs=xs.astype(np.float32), ys=ys.astype(np.float32), zz=zz)
    return {
        "tiles": len(tasks),
        "shape": [NY, NX],
        "elev_rel_min": round(float(zz.min()), 2),
        "elev_rel_p50": round(float(np.median(zz)), 2),
        "elev_rel_max": round(float(zz.max()), 2),
        "dem_npz": str(DEM_NPZ),
    }


def _mix_node(nt: Any, data_type: str = "RGBA", blend: str = "MIX") -> tuple[Any, Any, Any, Any, Any]:
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = data_type
        n.blend_type = blend
        if data_type == "RGBA":
            return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
        return n, n.inputs[0], n.inputs[2], n.inputs[3], n.outputs[0]
    except Exception:
        n = nt.nodes.new("ShaderNodeMixRGB")
        n.blend_type = blend
        return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]


def _rebuild_mat_cordillera(bpy: Any) -> Any:
    mat = bpy.data.materials.get("Mat_Cordillera_Real_SVBC") or bpy.data.materials.new("Mat_Cordillera_Real_SVBC")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.92
    sp = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if sp:
        sp.default_value = 0.08

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.inputs["Scale"].default_value = 0.0008
    n_mac.inputs["Detail"].default_value = 6.0
    n_mac.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    n_det = nt.nodes.new("ShaderNodeTexNoise")
    n_det.inputs["Scale"].default_value = 0.0045
    n_det.inputs["Detail"].default_value = 8.0
    n_det.inputs["Roughness"].default_value = 0.72
    nt.links.new(geom.outputs["Position"], n_det.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "F1"
    vor.inputs["Scale"].default_value = 0.055
    vor.inputs["Randomness"].default_value = 0.92
    nt.links.new(geom.outputs["Position"], vor.inputs["Vector"])

    # Rampa verde selva compensada para sol dorado (1.0, 0.72, 0.42)
    _, pf, p1, p2, p_out = _mix_node(nt, "FLOAT", "MIX")
    pf.default_value = 0.48
    nt.links.new(n_mac.outputs["Fac"], p1)
    nt.links.new(n_det.outputs["Fac"], p2)

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position, cr.elements[0].color = 0.15, (0.009, 0.024, 0.008, 1.0)
    cr.elements[1].position, cr.elements[1].color = 0.95, (0.044, 0.080, 0.025, 1.0)
    cr.elements.new(0.45).color = (0.018, 0.044, 0.013, 1.0)
    cr.elements.new(0.75).color = (0.030, 0.064, 0.019, 1.0)
    nt.links.new(p_out, ramp.inputs["Fac"])

    # Opcional aerial_grass_rock muy sutil (fac=0.18 desaturado)
    agr_img = bpy.data.images.get("aerial_grass_rock_diff_2k.jpg")
    col_veg = ramp.outputs["Color"]
    if agr_img is not None:
        ti = nt.nodes.new("ShaderNodeTexImage")
        ti.image = agr_img
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (0.006, 0.006, 0.006)
        nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], ti.inputs["Vector"])
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = 0.35
        hsv.inputs["Value"].default_value = 0.85
        nt.links.new(ti.outputs["Color"], hsv.inputs["Color"])
        _, vf, v1, v2, col_veg = _mix_node(nt, "RGBA", "MULTIPLY")
        vf.default_value = 0.18
        nt.links.new(ramp.outputs["Color"], v1)
        nt.links.new(hsv.outputs["Color"], v2)

    # Micro-copas Voronoi en Base Color (Multiply fac=0.35)
    mr_vor = nt.nodes.new("ShaderNodeMapRange")
    mr_vor.clamp = True
    mr_vor.inputs["From Min"].default_value = 0.0
    mr_vor.inputs["From Max"].default_value = 0.90
    mr_vor.inputs["To Min"].default_value = 1.15
    mr_vor.inputs["To Max"].default_value = 0.45
    nt.links.new(vor.outputs["Distance"], mr_vor.inputs["Value"])
    _, cf, cc1, cc2, col_mic = _mix_node(nt, "RGBA", "MULTIPLY")
    cf.default_value = 0.35
    nt.links.new(col_veg, cc1)
    nt.links.new(mr_vor.outputs["Result"], cc2)

    # Pendiente de roca SOLO paredes muy verticales 57-69 deg (conserva 55% musgo verde)
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])
    mr_sl = nt.nodes.new("ShaderNodeMapRange")
    mr_sl.clamp = True
    mr_sl.inputs["From Min"].default_value = 0.36
    mr_sl.inputs["From Max"].default_value = 0.54
    mr_sl.inputs["To Min"].default_value = 0.45
    mr_sl.inputs["To Max"].default_value = 0.0
    nt.links.new(sep_n.outputs["Z"], mr_sl.inputs["Value"])

    _, slf, sl1, sl2, col_sl = _mix_node(nt, "RGBA", "MIX")
    nt.links.new(mr_sl.outputs["Result"], slf)
    nt.links.new(col_mic, sl1)
    sl2.default_value = (0.045, 0.052, 0.032, 1.0)  # roca musgosa verde-gris oscuro

    # AO rapido: samples=4, only_local=True, distance=160 m
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 4
    ao.only_local = True
    ao.inputs["Distance"].default_value = 160.0
    mr_ao = nt.nodes.new("ShaderNodeMapRange")
    mr_ao.clamp = True
    mr_ao.inputs["From Min"].default_value = 0.25
    mr_ao.inputs["From Max"].default_value = 0.95
    mr_ao.inputs["To Min"].default_value = 0.48
    mr_ao.inputs["To Max"].default_value = 1.0
    nt.links.new(ao.outputs["AO"], mr_ao.inputs["Value"])

    _, aof, ao1, ao2, col_final = _mix_node(nt, "RGBA", "MULTIPLY")
    aof.default_value = 0.72
    nt.links.new(col_sl, ao1)
    nt.links.new(mr_ao.outputs["Result"], ao2)
    nt.links.new(col_final, bsdf.inputs["Base Color"])

    # Roughness 0.88..0.96
    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.clamp = True
    mr_r.inputs["To Min"].default_value = 0.88
    mr_r.inputs["To Max"].default_value = 0.96
    nt.links.new(n_det.outputs["Fac"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    # Bump micro-copas (Strength=0.90, Distance=8.0 m)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.90
    bump.inputs["Distance"].default_value = 8.0
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _run_blender_build(args: argparse.Namespace) -> int:
    import bpy
    import bmesh
    from mathutils import Vector

    t0 = time.time()
    blend_p = Path(args.blend).resolve()
    d = np.load(DEM_NPZ)
    xs, ys, zz = d["xs"], d["ys"], d["zz"]
    ny, nx = zz.shape

    hcol = bpy.data.collections.get("Realismo_Horizonte_SVBC") or bpy.context.scene.collection
    old = bpy.data.objects.get("Cordillera_DEM_Real_ESE_24km")
    if old is not None:
        me_old = old.data
        bpy.data.objects.remove(old, do_unlink=True)
        if me_old and me_old.users == 0:
            bpy.data.meshes.remove(me_old)

    bm = bmesh.new()
    grid = []
    for j in range(ny):
        row = []
        yv = float(ys[j])
        for i in range(nx):
            row.append(bm.verts.new((float(xs[i]), yv, float(zz[j, i]))))
        grid.append(row)
    for j in range(ny - 1):
        for i in range(nx - 1):
            f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            f.smooth = True
    enforce_up_z_normals(bm)
    me = bpy.data.meshes.new("Cordillera_DEM_Real_ESE_24km_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.update()
    dem_obj = bpy.data.objects.new("Cordillera_DEM_Real_ESE_24km", me)
    hcol.objects.link(dem_obj)

    mat_c = _rebuild_mat_cordillera(bpy)
    dem_obj.data.materials.append(mat_c)

    # Ocultar cordones sinteticos BlenderKit cubiertos por DEM real
    hidden_cordons: list[str] = []
    kept_cordons: list[str] = []
    x0, x1, y0, y1 = DEM_BOUNDS
    for cname in SYNTHETIC_CORDONS_TO_CHECK:
        co = bpy.data.objects.get(cname)
        if co is None or co.type != "MESH":
            continue
        bb = [co.matrix_world @ Vector(c) for c in co.bound_box]
        cx = 0.5 * (min(v.x for v in bb) + max(v.x for v in bb))
        cy = 0.5 * (min(v.y for v in bb) + max(v.y for v in bb))
        # Si es cordon NE exterior, ocultar solo si cae dentro del bbox DEM para no abrir huecos en NE
        is_ne = cname in ("Cordon_Pozuelos_NE_02", "Cordon_PuertoLaCruz_NE_03", "Cordon_Venezuela_NE_01")
        if is_ne and not (x0 - 500 <= cx <= x1 and y0 <= cy <= y1 + 500):
            kept_cordons.append(cname)
            continue
        co.hide_render = True
        co.hide_viewport = True
        hidden_cordons.append(cname)

    preserved_ok = {nm: (bpy.data.objects.get(nm) is not None and not bpy.data.objects.get(nm).hide_render) for nm in PRESERVED_CERROS}

    safe_save_blend(
        bpy,
        blend_p,
        protected_paths=[
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend",
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L4.blend",
        ],
        compress=True,
    )
    rp = Path(args.report_json).resolve()
    prev = json.loads(rp.read_text(encoding="utf-8")) if rp.is_file() else {}
    prev["blender_build"] = {
        "dem_obj": dem_obj.name,
        "verts": len(me.vertices),
        "tris": len(me.polygons) * 2,
        "hidden_cordons": hidden_cordons,
        "kept_ne_cordons": kept_cordons,
        "preserved_cerros": preserved_ok,
        "elapsed_s": round(time.time() - t0, 2),
    }
    rp.write_text(json.dumps(prev, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[FASE4A_BL_OK] dem_tris={len(me.polygons)*2} hidden={len(hidden_cordons)} kept_ne={len(kept_cordons)}", flush=True)
    return 0


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", required=True)
    ap.add_argument("--report-json", required=True)
    ap.add_argument("--in-blender", action="store_true")
    return ap.parse_args(argv)


def main() -> int:
    args = _parse_args()
    if args.in_blender:
        return _run_blender_build(args)
    dem_stats = fetch_and_build_dem_npz(12)
    rp = Path(args.report_json).resolve()
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps({"phase": "4A", "dem": dem_stats}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    bl = resolve_blender_bin(version="3.6")
    cmd = [
        str(bl), "--factory-startup", "--background", str(Path(args.blend).resolve()),
        "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()),
        "--", "--in-blender", "--blend", str(Path(args.blend).resolve()),
        "--report-json", str(rp),
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    assert proc.stdout is not None
    for line in proc.stdout:
        print(line, end="", flush=True)
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"Blender Fase 4A fallo rc={rc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
