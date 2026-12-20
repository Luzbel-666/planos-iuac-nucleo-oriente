"""
scripts/modulos/int_b_mapa_m3_m4/estudio_satelital_empalme_m3_m4.py

Fase 1 obligatoria de INT_B: Estudio espacial y diagnóstico satelital del
empalme entre M3 (`escena_macro_zona_deportiva_m3.blend`) y M4
(`escena_aeropuerto_svbc_m4.blend`) sobre la ortofoto real z=18 / z=19.

Uso:
    $HOME/.local/bin/blender -b --python scripts/modulos/int_b_mapa_m3_m4/estudio_satelital_empalme_m3_m4.py

Salidas:
    - 04_Trabajo en equipo/00_Integracion_Final/estudio_empalme_m3_m4.json
    - renders/trabajo/00_int_b_m3_m4_qa/00_int_b_estudio_satelital_diagnostico.png
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, check_blender_36, load_empalme

M4_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M4_ecosistema_svbc" / "escena_aeropuerto_svbc_m4.blend"
M3_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M3_macro_zona_deportiva" / "escena_macro_zona_deportiva_m3.blend"
M3_JSON_REPO = PROJECT_ROOT / "04_Trabajo en equipo" / "M3_Macro_Zona_Deportiva_Comedor" / "analisis_espacial_m3.json"
M3_JSON_TMP = Path("/tmp/analisis_espacial_m3.json")
OUT_JSON = PROJECT_ROOT / "04_Trabajo en equipo" / "00_Integracion_Final" / "estudio_empalme_m3_m4.json"
OUT_PNG = PROJECT_ROOT / "renders" / "trabajo" / "00_int_b_m3_m4_qa" / "00_int_b_estudio_satelital_diagnostico.png"
ORTHO_Z18 = PROJECT_ROOT / "escenas" / "assets" / "textures" / "m4_svbc" / "svbc_iuac_ortho_z18_4k.png"
ORTHO_Z19 = PROJECT_ROOT / "escenas" / "assets" / "textures" / "m4_svbc" / "svbc_iuac_ortho_z19_4k.png"

DELTA_Z_M3_TO_SVBC = 0.140
CLIP_RNW_X_MIN = 88.0
CLIP_WPARK_X_MIN = 92.0

EXCLUDED_M3_PREFIXES = (
    "M3_Ctx_Hangar_",
    "M3_Ctx_Plataforma_",
    "M3_Terreno_Contexto_Extendido",
    "M3_Terreno_Ortofoto_Calibrada",
    "CAM_M3_",
)


def _is_excluded_m3(name: str) -> bool:
    return any(name.startswith(p) for p in EXCLUDED_M3_PREFIXES)


def _is_clipped_rnw(name: str) -> bool:
    return name in ("M3_Av_Aeropuerto_Ramal_Terminal_NW", "M3_Av_Hombrillo_Ramal_Terminal_NW") or name.startswith("M3_Av_RNW_")


def _is_clipped_wpark(name: str) -> bool:
    return name in ("M3_Av_Aeropuerto_Ramal_Oeste_Parqueo", "M3_Av_Hombrillo_Ramal_Oeste_Parqueo") or name.startswith("M3_Av_WPark_")


def _pip(x: float, y: float, poly: list[list[float]] | list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _dist_seg(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _dist_poly(px: float, py: float, poly: list[list[float]]) -> float:
    if _pip(px, py, poly):
        return 0.0
    n = len(poly)
    return min(_dist_seg(px, py, poly[i][0], poly[i][1], poly[(i + 1) % n][0], poly[(i + 1) % n][1]) for i in range(n))


def _load_m3_json() -> dict[str, Any]:
    p = M3_JSON_REPO if M3_JSON_REPO.is_file() else M3_JSON_TMP
    if not p.is_file():
        raise FileNotFoundError(f"No se encontró analisis_espacial_m3.json en {M3_JSON_REPO} ni {M3_JSON_TMP}")
    return json.loads(p.read_text(encoding="utf-8"))


def _audit_m3(m_xf: Matrix) -> dict[str, Any]:
    bpy.ops.wm.open_mainfile(filepath=str(M3_BLEND))
    linked: set[str] = set()

    def _walk(c: bpy.types.Collection) -> None:
        linked.add(c.name)
        for ch in c.children:
            _walk(ch)

    _walk(bpy.context.scene.collection)

    col_summary: dict[str, dict[str, Any]] = {}
    excluded_objs: list[str] = []
    kept_objs = 0
    footprint_polys: list[dict[str, Any]] = []
    excluded_hangar_polys: list[list[list[float]]] = []
    clipped_preview_polys: list[dict[str, Any]] = []
    z_samples: dict[str, list[float]] = {
        "M3_Av_Aeropuerto": [],
        "M3_Av_Hombrillo": [],
        "M3_Estacionamiento_Losa": [],
        "M3_Grama_Silvestre": [],
        "Parcela_Cesped_80x40": [],
        "M3_Ctx_Patio_Maersk_Piso": [],
    }

    fp_prefixes = (
        "M3_Av_",
        "M3_Isla_",
        "M3_Ctx_PlazaJAA_Base",
        "M3_Estacionamiento_Losa",
        "M3_Plaza_Transicion",
        "M3_FoodKart_Piso",
        "Parcela_Cesped_80x40",
        "Base_Cimentacion_Comedor",
        "M3_Grama_Silvestre_",
        "M3_Ctx_Galpon_",
        "M3_Ctx_Patio_Maersk_Piso",
        "M3_Local_",
    )

    m3_scatter: list[dict[str, Any]] = []

    for col in bpy.data.collections:
        if col.name not in linked:
            continue
        tcounts: dict[str, int] = {}
        c_kept, c_excl = 0, 0
        for o in col.objects:
            tcounts[o.type] = tcounts.get(o.type, 0) + 1
            if _is_excluded_m3(o.name):
                excluded_objs.append(o.name)
                c_excl += 1
                if o.name.startswith("M3_Ctx_Hangar_") and o.type == "MESH" and ("Techo" in o.name):
                    mw = m_xf @ o.matrix_world
                    pts = [mw @ Vector(c) for c in o.bound_box]
                    xs = [p.x for p in pts]
                    ys = [p.y for p in pts]
                    excluded_hangar_polys.append([[min(xs), min(ys)], [max(xs), min(ys)], [max(xs), max(ys)], [min(xs), max(ys)]])
                continue
            c_kept += 1
            kept_objs += 1

            if o.type == "EMPTY" and any(o.name.startswith(p) for p in ("M3_Arbol_Pradera", "M3_Av_Luminaria", "M3_Vehiculo_Via")):
                wp = m_xf @ o.matrix_world.translation
                m3_scatter.append({"name": o.name, "x": round(wp.x, 2), "y": round(wp.y, 2)})

            if o.type == "MESH" and o.data and len(o.data.vertices) > 0:
                mw = m_xf @ o.matrix_world
                # Sample Z before delta_Z (subtract DELTA_Z_M3_TO_SVBC) and after
                for zk in z_samples:
                    if o.name.startswith(zk):
                        zs_after = [(mw @ v.co).z for v in o.data.vertices]
                        z_samples[zk].extend([min(zs_after), max(zs_after)])

                if any(o.name.startswith(p) for p in fp_prefixes):
                    vs = o.data.vertices
                    cat = "road"
                    if "Isla_" in o.name or "PlazaJAA" in o.name:
                        cat = "island"
                    elif "Grama_Silvestre" in o.name:
                        cat = "meadow"
                    elif "Galpon" in o.name or "Patio_Maersk" in o.name:
                        cat = "galpon"
                    elif any(k in o.name for k in ("Estacionamiento", "Plaza_Transicion", "FoodKart", "Parcela_Cesped", "Base_Cimentacion", "Local_")):
                        cat = "core"
                    is_rnw = _is_clipped_rnw(o.name)
                    is_wpark = _is_clipped_wpark(o.name)
                    for poly in o.data.polygons:
                        wpts = [mw @ vs[vi].co for vi in poly.vertices]
                        if len(wpts) < 3:
                            continue
                        nrm = (wpts[1] - wpts[0]).cross(wpts[2] - wpts[0])
                        if nrm.z <= 0.0:
                            continue
                        pts2 = [[round(p.x, 2), round(p.y, 2)] for p in wpts]
                        cx = sum(p[0] for p in pts2) / len(pts2)
                        if (is_rnw and cx < CLIP_RNW_X_MIN) or (is_wpark and cx < CLIP_WPARK_X_MIN):
                            clipped_preview_polys.append({"name": o.name, "pts": pts2})
                        else:
                            footprint_polys.append({"name": o.name, "cat": cat, "pts": pts2})

        col_summary[col.name] = {"total": len(col.objects), "kept": c_kept, "excluded": c_excl, "types": tcounts}

    unlinked_templates = sorted([c.name for c in bpy.data.collections if c.name not in linked])

    z_table: dict[str, dict[str, float]] = {}
    for zk, vals in z_samples.items():
        if vals:
            mn, mx = min(vals), max(vals)
            z_table[zk] = {
                "m3_local_z_min": round(mn - DELTA_Z_M3_TO_SVBC, 3),
                "m3_local_z_max": round(mx - DELTA_Z_M3_TO_SVBC, 3),
                "svbc_shifted_z_min": round(mn, 3),
                "svbc_shifted_z_max": round(mx, 3),
            }

    return {
        "collections": col_summary,
        "unlinked_templates_count": len(unlinked_templates),
        "unlinked_templates": unlinked_templates,
        "kept_objects_count": kept_objs,
        "excluded_objects_count": len(excluded_objs),
        "excluded_objects": sorted(excluded_objs),
        "z_table": z_table,
        "footprint_polys": footprint_polys,
        "excluded_hangar_polys": excluded_hangar_polys,
        "clipped_preview_polys": clipped_preview_polys,
        "m3_scatter": m3_scatter,
    }


def _audit_m4(m3_data: dict[str, Any], m3_audit: dict[str, Any]) -> dict[str, Any]:
    bpy.ops.wm.open_mainfile(filepath=str(M4_BLEND))
    m3_res_poly = m3_data.get("reserva_para_m4", {}).get("poligono_svbc_m", [])

    surfaces: dict[str, dict[str, float]] = {}
    for nm in ("SVBC_Terreno_Satelital", "M4_Terreno_Ortofoto_IUAC_z18", "M4_Terreno_Ortofoto_IUAC_z19", "SVBC_Plataformas_Aprons", "SVBC_Calles_de_Rodaje", "SVBC_Pistas_15_33_y_02_20"):
        o = bpy.data.objects.get(nm)
        if o and o.type == "MESH" and o.data.vertices:
            zs = [(o.matrix_world @ v.co).z for v in o.data.vertices]
            surfaces[nm] = {"z_min": round(min(zs), 4), "z_max": round(max(zs), 4)}

    key_bbs: dict[str, list[float]] = {}
    for nm in ("Terminal_2", "HANAGARES_1", "HANAGARES_2", "aduanaseniat", "SVBC_Terminal"):
        o = bpy.data.objects.get(nm)
        if o and o.type == "MESH":
            pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
            key_bbs[nm] = [round(min(p.x for p in pts), 2), round(max(p.x for p in pts), 2), round(min(p.y for p in pts), 2), round(max(p.y for p in pts), 2)]

    h1_roof_polys: list[list[list[float]]] = []
    h1 = bpy.data.objects.get("HANAGARES_1")
    if h1:
        mw = h1.matrix_world
        for p in h1.data.polygons:
            wpts = [mw @ h1.data.vertices[vi].co for vi in p.vertices]
            if len(wpts) >= 3 and sum(pt.z for pt in wpts) / len(wpts) > 5.0:
                h1_roof_polys.append([[round(pt.x, 1), round(pt.y, 1)] for pt in wpts])

    apron_polys: list[list[list[float]]] = []
    ap = bpy.data.objects.get("SVBC_Plataformas_Aprons")
    if ap:
        mw = ap.matrix_world
        for p in ap.data.polygons:
            wpts = [mw @ ap.data.vertices[vi].co for vi in p.vertices]
            if any(pt.x > -20 and pt.y > -220 for pt in wpts):
                apron_polys.append([[round(pt.x, 1), round(pt.y, 1)] for pt in wpts])

    # Preparar lista indexada de polígonos M3 conservados
    idx_polys: list[tuple[str, float, float, float, float, list[list[float]]]] = []
    for item in m3_audit["footprint_polys"]:
        pts = item["pts"]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        idx_polys.append((item["name"], min(xs), max(xs), min(ys), max(ys), pts))
    if m3_res_poly:
        xs = [p[0] for p in m3_res_poly]
        ys = [p[1] for p in m3_res_poly]
        idx_polys.append(("reserva_para_m4", min(xs), max(xs), min(ys), max(ys), m3_res_poly))

    def _hit_m3(x: float, y: float, margin: float) -> str | None:
        for nm, x0, x1, y0, y1, poly in idx_polys:
            if x < x0 - margin or x > x1 + margin or y < y0 - margin or y > y1 + margin:
                continue
            if _dist_poly(x, y, poly) <= margin:
                return nm
        return None

    v_col = bpy.data.collections.get("M4_SVBC_Vegetacion_Entorno_IUAC")
    veg_kept: list[list[float]] = []
    veg_removed: list[dict[str, Any]] = []
    if v_col:
        for o in v_col.objects:
            x, y = float(o.matrix_world.translation.x), float(o.matrix_world.translation.y)
            reason = _hit_m3(x, y, 2.5)
            if reason:
                veg_removed.append({"name": o.name, "x": round(x, 2), "y": round(y, 2), "reason": reason})
            else:
                veg_kept.append([round(x, 1), round(y, 1)])

    d_col = bpy.data.collections.get("M4_SVBC_Detalles_Prioritarios")
    prop_kept: list[list[float]] = []
    prop_removed: list[dict[str, Any]] = []
    edif_boxes: list[dict[str, Any]] = []
    edif_hits: list[dict[str, Any]] = []
    if d_col:
        for o in d_col.objects:
            if o.name.startswith("M4_Prop_"):
                x, y = float(o.matrix_world.translation.x), float(o.matrix_world.translation.y)
                reason = _hit_m3(x, y, 2.0)
                if reason:
                    prop_removed.append({"name": o.name, "x": round(x, 2), "y": round(y, 2), "reason": reason})
                else:
                    prop_kept.append([round(x, 1), round(y, 1)])
            elif o.name.startswith("M4_Edif_") and o.type == "MESH":
                pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
                x0, x1 = min(p.x for p in pts), max(p.x for p in pts)
                y0, y1 = min(p.y for p in pts), max(p.y for p in pts)
                edif_boxes.append({"name": o.name, "bb": [round(x0, 2), round(x1, 2), round(y0, 2), round(y1, 2)]})
                for cx in (x0, 0.5 * (x0 + x1), x1):
                    for cy in (y0, 0.5 * (y0 + y1), y1):
                        r = _hit_m3(cx, cy, 2.0)
                        if r:
                            edif_hits.append({"edif": o.name, "reason": r})
                            break
                    else:
                        continue
                    break

    # Scatter de M3 dentro de zona protegida Terminal_2 / HANAGARES_1 / M4_Edif
    m3_scatter_pruned: list[dict[str, Any]] = []
    for sc in m3_audit["m3_scatter"]:
        sx, sy = sc["x"], sc["y"]
        if sx < 88.0 and -110.0 <= sy <= 75.0:
            m3_scatter_pruned.append({**sc, "reason": "Terminal_2_slot"})

    return {
        "surfaces": surfaces,
        "key_bbs": key_bbs,
        "h1_roof_polys": h1_roof_polys,
        "apron_polys": apron_polys,
        "edif_boxes": edif_boxes,
        "edif_hits": edif_hits,
        "veg_total": len(veg_kept) + len(veg_removed),
        "veg_removed": veg_removed,
        "veg_kept_pts": veg_kept,
        "prop_total": len(prop_kept) + len(prop_removed),
        "prop_removed": prop_removed,
        "prop_kept_pts": prop_kept,
        "m3_scatter_pruned": m3_scatter_pruned,
        "slot_m1_m2_empty": len(bpy.data.collections["00_Slot_Edificio_IUAC_M1_M2"].objects) == 0 if "00_Slot_Edificio_IUAC_M1_M2" in bpy.data.collections else False,
    }


def _render_diagnostic_png(payload_path: Path) -> None:
    code = r'''
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
ortho18 = Image.open(sys.argv[2]).convert("RGBA")
ortho19 = Image.open(sys.argv[3]).convert("RGBA")
out_png = Path(sys.argv[4])

xmin, xmax, ymin, ymax = -130.0, 580.0, -260.0, 680.0
W, H = 2048, 2710
def w2p(x, y):
    return ((x - xmin) / (xmax - xmin) * W, (ymax - y) / (ymax - ymin) * H)

canvas = Image.new("RGBA", (W, H), (22, 26, 32, 255))
def paste_ortho(src, ox0, ox1, oy0, oy1):
    sw, sh = src.size
    ix0, ix1, iy0, iy1 = max(xmin, ox0), min(xmax, ox1), max(ymin, oy0), min(ymax, oy1)
    if ix1 <= ix0 or iy1 <= iy0:
        return
    sx0, sx1 = int((ix0 - ox0) / (ox1 - ox0) * sw), int((ix1 - ox0) / (ox1 - ox0) * sw)
    sy0, sy1 = int((oy1 - iy1) / (oy1 - oy0) * sh), int((oy1 - iy0) / (oy1 - oy0) * sh)
    dx0, dy0 = int(w2p(ix0, iy1)[0]), int(w2p(ix0, iy1)[1])
    dx1, dy1 = int(w2p(ix1, iy0)[0]), int(w2p(ix1, iy0)[1])
    if dx1 > dx0 and dy1 > dy0:
        canvas.alpha_composite(src.crop((sx0, sy0, sx1, sy1)).resize((dx1 - dx0, dy1 - dy0), Image.Resampling.BILINEAR), (dx0, dy0))

paste_ortho(ortho18, -650.0, 650.0, -750.0, 650.0)
paste_ortho(ortho19, -240.0, 380.0, -440.0, 420.0)

ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
dr = ImageDraw.Draw(ov)

# M4 Aprons
for poly in payload["apron_polys"]:
    pts = [w2p(p[0], p[1]) for p in poly]
    if len(pts) >= 3:
        dr.polygon(pts, fill=(60, 140, 255, 50), outline=(90, 180, 255, 140))

# Excluded M3 Hangars (dashed-style red tint outline)
for poly in payload["excluded_hangar_polys"]:
    dr.polygon([w2p(p[0], p[1]) for p in poly], fill=(255, 30, 30, 35), outline=(255, 60, 60, 180))

# Kept M4 HANAGARES_1 roofs (bright cyan-blue)
for poly in payload["h1_roof_polys"]:
    dr.polygon([w2p(p[0], p[1]) for p in poly], fill=(0, 185, 255, 115), outline=(0, 230, 255, 230))

# Kept M3 footprint by category
cat_style = {
    "meadow": ((120, 215, 70, 72), (140, 240, 80, 175)),
    "galpon": ((170, 95, 255, 95), (200, 140, 255, 225)),
    "core": ((255, 225, 0, 125), (255, 245, 80, 255)),
    "road": ((255, 0, 210, 130), (255, 110, 240, 245)),
    "island": ((0, 255, 130, 155), (80, 255, 170, 255)),
}
for cat_order in ("meadow", "galpon", "core", "road", "island"):
    fill, outc = cat_style[cat_order]
    for item in payload["footprint_polys"]:
        if item["cat"] == cat_order:
            dr.polygon([w2p(p[0], p[1]) for p in item["pts"]], fill=fill, outline=outc)

# Clipped western road stubs (bright orange-red)
for item in payload["clipped_preview_polys"]:
    dr.polygon([w2p(p[0], p[1]) for p in item["pts"]], fill=(255, 60, 30, 165), outline=(255, 140, 60, 255))

# M4 Terminal_2 & aduanaseniat & M4_Edif_*
for nm, col_f, col_o in [("Terminal_2", (255, 50, 50, 55), (255, 70, 70, 255)), ("aduanaseniat", (255, 185, 0, 80), (255, 220, 0, 255))]:
    bb = payload["key_bbs"].get(nm)
    if bb:
        p0, p1 = w2p(bb[0], bb[3]), w2p(bb[1], bb[2])
        dr.rectangle([p0[0], p0[1], p1[0], p1[1]], fill=col_f, outline=col_o, width=4)
for ed in payload["edif_boxes"]:
    bb = ed["bb"]
    p0, p1 = w2p(bb[0], bb[3]), w2p(bb[1], bb[2])
    dr.rectangle([p0[0], p0[1], p1[0], p1[1]], fill=(255, 150, 0, 130), outline=(255, 220, 40, 255), width=2)

# Clip plane lines X=88 & X=92
for xv, lbl, col in [(88.0, "CLIP RNW X>=88m", (255, 130, 60, 255)), (92.0, "CLIP WPark X>=92m", (255, 80, 50, 255))]:
    p0, p1 = w2p(xv, -135.0), w2p(xv, 95.0)
    dr.line([p0, p1], fill=col, width=3)

# M4 veg kept (small green) vs removed (bright red X)
for x, y in payload["veg_kept_pts"]:
    if xmin <= x <= xmax and ymin <= y <= ymax:
        px, py = w2p(x, y)
        dr.ellipse([px - 3, py - 3, px + 3, py + 3], fill=(40, 240, 80, 220))
for item in payload["veg_removed"]:
    px, py = w2p(item["x"], item["y"])
    dr.line([(px - 6, py - 6), (px + 6, py + 6)], fill=(255, 30, 30, 255), width=3)
    dr.line([(px - 6, py + 6), (px + 6, py - 6)], fill=(255, 30, 30, 255), width=3)
for item in payload["prop_removed"]:
    px, py = w2p(item["x"], item["y"])
    dr.rectangle([px - 7, py - 7, px + 7, py + 7], fill=(255, 255, 0, 255), outline=(200, 0, 0, 255), width=3)

# Title & legend card
def load_font(sz):
    for fp in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if Path(fp).is_file():
            return ImageFont.truetype(fp, sz)
    return ImageFont.load_default()

f_title = load_font(32)
f_txt = load_font(22)
dr.rectangle([28, 28, 930, 390], fill=(16, 20, 28, 225), outline=(210, 220, 235, 220), width=3)
dr.text((50, 44), "INT_B — ESTUDIO SATELITAL EMPALME M3 -> M4 (SVBC)", fill=(245, 248, 255, 255), font=f_title)
dr.text((50, 88), "Ancla M3: (285.67, 362.56, +0.140 m), rot_z=+77.53 deg | Ortofoto z=18 / z=19", fill=(180, 210, 245, 255), font=f_txt)

legend = [
    ((255, 0, 210, 230), "M3 Conservado: Vialidad Av. Aeropuerto / Intersecciones / Acceso"),
    ((0, 255, 130, 230), "M3 Conservado: Islas y Plaza JAA"),
    ((255, 225, 0, 230), "M3 Conservado: Cancha, Comedor, FoodKart, Estac., Locales"),
    ((170, 95, 255, 230), "M3 Conservado: Galpones/Patio contexto Este"),
    ((120, 215, 70, 200), "M3 Conservado: Pradera Silvestre (faldón Z=-0.130 m)"),
    ((0, 185, 255, 230), "M4 Conservado: HANAGARES_1 (M3_Ctx_Hangar EXCLUIDOS)"),
    ((255, 60, 30, 230), "Recorte M3: Ramales oeste (X<88/92 m) para proteger Terminal_2"),
    ((255, 30, 30, 255), f"Veg M4 eliminada (X roja): {len(payload['veg_removed'])} | Props M4 elim.: {len(payload['prop_removed'])}"),
]
yy = 132
for col_b, txt in legend:
    dr.rectangle([50, yy + 4, 80, yy + 26], fill=col_b, outline=(255, 255, 255, 200), width=1)
    dr.text((96, yy), txt, fill=(235, 240, 245, 255), font=f_txt)
    yy += 30

out_png.parent.mkdir(parents=True, exist_ok=True)
Image.alpha_composite(canvas, ov).convert("RGB").save(str(out_png), "PNG", optimize=True)
print(f"[INT_B] Lámina diagnóstica satelital guardada: {out_png}")
'''
    subprocess.run(
        ["python3", "-c", code, str(payload_path), str(ORTHO_Z18), str(ORTHO_Z19), str(OUT_PNG)],
        check=True,
    )


def main() -> None:
    check_blender_36()
    empalme = load_empalme()
    m3_data = _load_m3_json()
    svbc_x = float(m3_data["svbc_x_m"])
    svbc_y = float(m3_data["svbc_y_m"])
    rot_z_deg = float(m3_data["rot_z_deg"])
    m_xf = Matrix.Translation((svbc_x, svbc_y, DELTA_Z_M3_TO_SVBC)) @ Matrix.Rotation(math.radians(rot_z_deg), 4, "Z")

    m3_audit = _audit_m3(m_xf)
    m4_audit = _audit_m4(m3_data, m3_audit)

    # Guardar payload temporal para renderizado PIL
    payload_tmp = Path("/tmp/int_b_estudio_payload.json")
    payload_tmp.write_text(
        json.dumps(
            {
                "footprint_polys": m3_audit["footprint_polys"],
                "excluded_hangar_polys": m3_audit["excluded_hangar_polys"],
                "clipped_preview_polys": m3_audit["clipped_preview_polys"],
                "apron_polys": m4_audit["apron_polys"],
                "h1_roof_polys": m4_audit["h1_roof_polys"],
                "key_bbs": m4_audit["key_bbs"],
                "edif_boxes": m4_audit["edif_boxes"],
                "veg_kept_pts": m4_audit["veg_kept_pts"],
                "veg_removed": m4_audit["veg_removed"],
                "prop_removed": m4_audit["prop_removed"],
            }
        ),
        encoding="utf-8",
    )
    _render_diagnostic_png(payload_tmp)

    report = {
        "schema_version": "1.0",
        "mision": "INT_B",
        "descripcion": "Estudio satelital y matriz de decisiones de fusión M3 dentro de M4 (SVBC)",
        "entradas_solo_lectura": {
            "m4_blend": str(M4_BLEND.relative_to(PROJECT_ROOT)),
            "m3_blend": str(M3_BLEND.relative_to(PROJECT_ROOT)),
            "m3_analisis_json": str((M3_JSON_REPO if M3_JSON_REPO.is_file() else M3_JSON_TMP)),
            "empalme_maestro_json": "04_Trabajo en equipo/empalme_maestro.json",
            "m4_base_origin": empalme["sistema_coordenadas_mapa_svbc"]["origen"],
        },
        "transformacion_m3_a_svbc": {
            "svbc_x_m": svbc_x,
            "svbc_y_m": svbc_y,
            "delta_z_m": DELTA_Z_M3_TO_SVBC,
            "rot_z_deg": rot_z_deg,
            "justificacion_delta_z": (
                "En M3 las vías están en Z=-0.155..-0.153 (hombrillos -0.175, estacionamiento -0.140, "
                "pradera -0.075). En M4 el terreno es z16=-0.100, z18=-0.092, z19=-0.086 y plataformas -0.050..-0.046. "
                "Con delta_Z=+0.140 m las calzadas M3 quedan limpiamente arriba (top Z=-0.015, demarcación Z=0.000, "
                "estacionamiento Z=0.000, hombrillos Z=-0.035) y los faldones inferiores se anclan a Z=-0.130 m "
                "por debajo de z16=-0.100 m sin huecos ni Z-fighting."
            ),
        },
        "recortes_proteccion_terminal2_m1_m2": {
            "ramal_terminal_nw_clip_x_min_m": CLIP_RNW_X_MIN,
            "ramal_oeste_parqueo_clip_x_min_m": CLIP_WPARK_X_MIN,
            "motivo": (
                "Elimina intrusión de 28 vértices en Terminal_2 (T2_small_gray_SE X[20.9,47.9]) "
                "y deja 100% libre el slot 00_Slot_Edificio_IUAC_M1_M2 conservando intacto el "
                "Distribuidor Oeste y el lazo Ramal_Oeste_Retorno."
            ),
            "clipped_polys_preview_count": len(m3_audit["clipped_preview_polys"]),
        },
        "matriz_decisiones": {
            "gana_m3": [
                "M3_Area_Deportiva_Integrada (Cancha FIBA, Caney, Gradas, Parque, Rotonda, Portal)",
                "M3_Comedor_Integrado (Edificio comedor, cocina, baños, mobiliario interior y fachada IUAC)",
                "M3_Estacionamiento_y_Pista_Ovalo (Losa estacionamiento, FoodKart, vehículos, pradera silvestre)",
                "M3_Macro_Terreno_y_Vialidad: Av. Aeropuerto, calzadas N/S/SE, Distribuidor Oeste, Islas, Plaza JAA, galería comercial, galpones contexto este, patio Maersk, luminarias, cercas y cobertizo",
                "M3_Iluminacion_Cancha (6 luces de relleno interiores M3_Fill_* bajo techo)",
            ],
            "gana_m4_excluidos_de_m3": [
                "M3_Ctx_Hangar_* (40 objetos) -> gana HANAGARES_1 de M4 (portones aluminio, 25 carteles SVBC, oficinas, LEDs, flota civil y GSE)",
                "M3_Ctx_Plataforma_* (2 objetos) -> gana SVBC_Plataformas_Aprons de M4 (Concrete044D 2K PBR)",
                "M3_Terreno_Contexto_Extendido (1) y M3_Terreno_Ortofoto_Calibrada (1) -> gana terreno multi-resolución z=16/z=18/z=19 de M4",
                "CAM_M3_* (13 cámaras) -> reemplazadas por INT_B_Camaras_QA",
            ],
        },
        "auditoria_m3": {
            "collections": m3_audit["collections"],
            "kept_objects_count": m3_audit["kept_objects_count"],
            "excluded_objects_count": m3_audit["excluded_objects_count"],
            "unlinked_templates_count": m3_audit["unlinked_templates_count"],
            "z_table": m3_audit["z_table"],
        },
        "auditoria_m4_y_conflictos": {
            "m4_surfaces_z": m4_audit["surfaces"],
            "slot_m1_m2_empty": m4_audit["slot_m1_m2_empty"],
            "m4_edif_count": len(m4_audit["edif_boxes"]),
            "m4_edif_hits_vs_m3": m4_audit["edif_hits"],
            "m4_veg_total": m4_audit["veg_total"],
            "m4_veg_to_remove_count": len(m4_audit["veg_removed"]),
            "m4_veg_to_remove": m4_audit["veg_removed"],
            "m4_prop_total": m4_audit["prop_total"],
            "m4_prop_to_remove_count": len(m4_audit["prop_removed"]),
            "m4_prop_to_remove": m4_audit["prop_removed"],
            "m3_scatter_in_protected_zone": m4_audit["m3_scatter_pruned"],
        },
        "lamina_diagnostica": str(OUT_PNG.relative_to(PROJECT_ROOT)),
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[INT_B ESTUDIO] JSON guardado: {OUT_JSON}")
    print(
        f"[INT_B ESTUDIO] M3 kept={m3_audit['kept_objects_count']} excl={m3_audit['excluded_objects_count']} "
        f"templates={m3_audit['unlinked_templates_count']} | "
        f"M4 veg_rm={len(m4_audit['veg_removed'])} prop_rm={len(m4_audit['prop_removed'])} "
        f"edif_hits={len(m4_audit['edif_hits'])}"
    )


if __name__ == "__main__":
    main()
