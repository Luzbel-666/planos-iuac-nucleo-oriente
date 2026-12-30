#!/usr/bin/env python3
"""
scripts/realismo/fase2_rio_neveri_y_cauces.py

Fase 2B — Rio Neveri 3D especular (OSM waterways en A2, Catmull-Rom,
Mat_Rio_Neveri_PBR procedural 0 texturas) y mascara mask_rio_neveri.npz
(agua + banda riberena 0-55 m para bosque de galeria en Fase 4D) (M03).

Uso:
  python scripts/realismo/fase2_rio_neveri_y_cauces.py \
    --blend escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend \
    --report-json renders/trabajo/00_realismo_qa/entorno_ese_l9/fase2b_rio_report.json
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.geo import enu_to_wgs84, wgs84_to_enu_2d  # noqa: E402
from iuac_core.mesh_ops import enforce_up_z_normals, safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin  # noqa: E402

CACHE_DIR = REPO_ROOT / "escenas" / "assets" / "entorno_50km"
RIVER_CACHE = CACHE_DIR / "osm_rio_neveri_cache.json"
MASK_OUT = CACHE_DIR / "mask_rio_neveri.npz"
A2_BOUNDS = (0.0, 8000.0, -5500.0, 2500.0)
OVERPASS_MIRRORS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
)


def _fetch_overpass(query: str) -> dict[str, Any]:
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    last_err: Exception | None = None
    for backoff in (0, 5, 15, 30):
        if backoff > 0:
            time.sleep(backoff)
        for url in OVERPASS_MIRRORS:
            try:
                req = urllib.request.Request(url, data=data, headers={"User-Agent": "IUAC-SVBC-L9/2.0"})
                with urllib.request.urlopen(req, timeout=90) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                    if "elements" in payload:
                        return payload
            except Exception as exc:
                last_err = exc
    raise RuntimeError(f"Overpass waterways failed: {last_err}")


def _catmull_rom(pts: list[list[float]], samples_per_seg: int = 4) -> list[list[float]]:
    if len(pts) < 4:
        return pts
    arr = [pts[0]] + pts + [pts[-1]]
    out: list[list[float]] = []
    for i in range(1, len(arr) - 2):
        p0, p1, p2, p3 = arr[i - 1], arr[i], arr[i + 1], arr[i + 2]
        for s in range(samples_per_seg):
            t = s / samples_per_seg
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append([x, y])
    out.append(pts[-1])
    return out


def fetch_waterways() -> dict[str, Any]:
    if RIVER_CACHE.is_file() and RIVER_CACHE.stat().st_size > 1_000:
        return json.loads(RIVER_CACHE.read_text(encoding="utf-8"))
    sw = enu_to_wgs84(A2_BOUNDS[0], A2_BOUNDS[2], 0.0)
    ne = enu_to_wgs84(A2_BOUNDS[1], A2_BOUNDS[3], 0.0)
    q = f'[out:json][timeout:60];way["waterway"~"^(river|canal|stream)$"]({sw[0]:.6f},{sw[1]:.6f},{ne[0]:.6f},{ne[1]:.6f});out body geom;'
    raw = _fetch_overpass(q)
    ways = []
    for el in raw.get("elements", []):
        if el.get("type") != "way" or "geometry" not in el:
            continue
        tags = el.get("tags", {})
        ww = tags.get("waterway", "")
        nm = tags.get("name", "")
        pts = [list(wgs84_to_enu_2d(p["lat"], p["lon"])) for p in el["geometry"]]
        if len(pts) < 2:
            continue
        is_neveri = "neveri" in nm.lower() or "neverí" in nm.lower()
        width_m = 36.0 if is_neveri else (28.0 if ww == "river" else (14.0 if ww == "canal" else 8.0))
        ways.append({
            "id": el.get("id"),
            "waterway": ww,
            "name": nm,
            "width_m": width_m,
            "pts": _catmull_rom(pts, samples_per_seg=3 if ww == "river" else 2),
        })
    res = {"ways": ways, "a2_bounds": list(A2_BOUNDS)}
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    RIVER_CACHE.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    print(f"[RIVER] Cached {len(ways)} waterways -> {RIVER_CACHE}", flush=True)
    return res


def build_river_mask(ways: list[dict[str, Any]]) -> dict[str, Any]:
    from PIL import Image, ImageDraw

    x0, x1, y0, y1 = A2_BOUNDS
    res_m = 4.0
    W, H = int(round((x1 - x0) / res_m)), int(round((y1 - y0) / res_m))
    im_w = Image.new("L", (W, H), 0)
    im_r = Image.new("L", (W, H), 0)
    dw = ImageDraw.Draw(im_w)
    dr = ImageDraw.Draw(im_r)
    for w in ways:
        if w["waterway"] not in ("river", "canal") and w["width_m"] < 12.0:
            continue
        coords = [((p[0] - x0) / res_m, (y1 - p[1]) / res_m) for p in w["pts"]]
        ww_px = max(2, int(math.ceil(w["width_m"] / res_m)))
        wr_px = max(6, int(math.ceil((w["width_m"] + 110.0) / res_m)))  # +55 m por ribera
        dw.line(coords, fill=255, width=ww_px, joint="curve")
        dr.line(coords, fill=255, width=wr_px, joint="curve")
    water = np.asarray(im_w, dtype=np.uint8) > 0
    riparian = (np.asarray(im_r, dtype=np.uint8) > 0) & (~water)
    np.savez_compressed(
        MASK_OUT,
        water_mask=water,
        riparian_mask=riparian,
        bounds=np.array(A2_BOUNDS, dtype=np.float64),
        res_m=np.float64(res_m),
    )
    return {
        "mask_file": str(MASK_OUT),
        "water_pct": round(100.0 * float(water.mean()), 3),
        "riparian_pct": round(100.0 * float(riparian.mean()), 3),
    }


def _run_blender_build(args: argparse.Namespace) -> int:
    import bpy
    import bmesh

    t0 = time.time()
    blend_p = Path(args.blend).resolve()
    data = json.loads(RIVER_CACHE.read_text(encoding="utf-8"))
    ways = data["ways"]

    col = bpy.data.collections.get("Realismo_Hidrografia_ESE")
    if col is None:
        col = bpy.data.collections.new("Realismo_Hidrografia_ESE")
        par = bpy.data.collections.get("SEC_07_Entorno_50km_y_Horizonte") or bpy.context.scene.collection
        par.children.link(col)
    for o in list(col.objects):
        d = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if d and getattr(d, "users", 1) == 0 and isinstance(d, bpy.types.Mesh):
            bpy.data.meshes.remove(d)

    # Shader procedural Mat_Rio_Neveri_PBR (0 texturas de imagen)
    mat = bpy.data.materials.get("Mat_Rio_Neveri_PBR") or bpy.data.materials.new("Mat_Rio_Neveri_PBR")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.022, 0.036, 0.025, 1.0)
    bsdf.inputs["IOR"].default_value = 1.333
    sp = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if sp:
        sp.default_value = 0.65
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    ns_r = nt.nodes.new("ShaderNodeTexNoise")
    ns_r.inputs["Scale"].default_value = 0.08
    ns_r.inputs["Detail"].default_value = 5.0
    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.clamp = True
    mr_r.inputs["From Min"].default_value = 0.25
    mr_r.inputs["From Max"].default_value = 0.78
    mr_r.inputs["To Min"].default_value = 0.07
    mr_r.inputs["To Max"].default_value = 0.16
    nt.links.new(geom.outputs["Position"], ns_r.inputs["Vector"])
    nt.links.new(ns_r.outputs["Fac"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    ns_b = nt.nodes.new("ShaderNodeTexNoise")
    ns_b.inputs["Scale"].default_value = 0.35
    ns_b.inputs["Detail"].default_value = 6.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.14
    bump.inputs["Distance"].default_value = 0.18
    nt.links.new(geom.outputs["Position"], ns_b.inputs["Vector"])
    nt.links.new(ns_b.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bm = bmesh.new()
    segs_built = 0
    for w in ways:
        if w["waterway"] not in ("river", "canal") and w["width_m"] < 10.0:
            continue
        pts = w["pts"]
        hw = 0.5 * float(w["width_m"])
        prev_l = prev_r = None
        for i in range(len(pts)):
            px, py = pts[i]
            if i == 0:
                tx, ty = pts[1][0] - px, pts[1][1] - py
            elif i == len(pts) - 1:
                tx, ty = px - pts[i - 1][0], py - pts[i - 1][1]
            else:
                tx, ty = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
            L = math.hypot(tx, ty)
            if L < 1e-4:
                continue
            nx, ny = -ty / L, tx / L
            vl = bm.verts.new((px + nx * hw, py + ny * hw, -0.040))
            vr = bm.verts.new((px - nx * hw, py - ny * hw, -0.040))
            if prev_l is not None and prev_r is not None:
                try:
                    bm.faces.new((prev_l, prev_r, vr, vl))
                    segs_built += 1
                except ValueError:
                    pass
            prev_l, prev_r = vl, vr

    enforce_up_z_normals(bm)
    me = bpy.data.meshes.new("Rio_Neveri_Agua_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.update()
    o = bpy.data.objects.new("Rio_Neveri_Agua", me)
    o.data.materials.append(mat)
    col.objects.link(o)

    safe_save_blend(
        bpy,
        blend_p,
        protected_paths=[
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend",
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L4.blend",
        ],
        compress=True,
    )
    rep_p = Path(args.report_json).resolve()
    prev = json.loads(rep_p.read_text(encoding="utf-8")) if rep_p.is_file() else {}
    prev["blender_build"] = {"segs_built": segs_built, "tris": len(me.polygons) * 2, "elapsed_s": round(time.time() - t0, 2)}
    rep_p.write_text(json.dumps(prev, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[FASE2B_BL_OK] segs={segs_built} tris={len(me.polygons)*2}", flush=True)
    return 0


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Fase 2B: Rio Neveri 3D")
    ap.add_argument("--blend", required=True)
    ap.add_argument("--report-json", required=True)
    ap.add_argument("--in-blender", action="store_true")
    return ap.parse_args(argv)


def main() -> int:
    args = _parse_args()
    if args.in_blender:
        return _run_blender_build(args)
    data = fetch_waterways()
    m_stats = build_river_mask(data["ways"])
    rep_p = Path(args.report_json).resolve()
    rep_p.parent.mkdir(parents=True, exist_ok=True)
    rep_p.write_text(json.dumps({"phase": "2B", "ways": len(data["ways"]), "mask": m_stats}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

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
        raise RuntimeError(f"Blender Fase 2B fallo rc={rc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
