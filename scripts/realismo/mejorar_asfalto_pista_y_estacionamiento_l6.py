"""Upgrade L6: photorealistic granular asphalt, runway touchdown marks, apron slabs & 3D parking micro-undulations.

Idempotent, Blender 3.6 LTS + 4.5 LTS compatible, atomic save.
- NEVER modifies the 9 locked interior/stucco materials in mats_probe.json.
- NEVER moves SVBC_Pistas_15_33_y_02_20 or INT_FINAL_Edificio_IUAC_Root (Gate 8).
- Generates & packs two 2K deterministic world-space weathering masks in escenas/trabajo/00_realismo/texturas_l6/.
- Reuses existing packed Poly Haven images by basename to prevent duplicate datablock bloat.
- Adds gate-safe 3D micro-undulations (<= +1.2 / -2.2 cm) ONLY to interior top vertices of the 8 parking-lot slabs.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

REPO_ROOT = Path(__file__).resolve().parents[2]
PBR_DIR = REPO_ROOT / "escenas" / "assets" / "textures" / "pbr_fachada"
MASK_DIR = REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "texturas_l6"

PARK_MASK_NAME = "IUAC_Estac_Manchas_Mask_2K.png"
PARK_BOUNDS = (-92.0, 120.0, -110.0, 90.0)  # x0, x1, y0, y1 (212 x 200 m)

RWY_MASK_NAME = "IUAC_Pista_Desgaste_Mask_2K.png"
RWY_BOUNDS = (-1700.0, 260.0, -1780.0, 1620.0)  # x0, x1, y0, y1 (1960 x 3400 m)

RWY_15_33 = ((-1645.1, 1561.2), (184.3, -831.5), 20.0)
RWY_02_20 = ((-761.4, -1738.1), (-89.0, 1302.5), 20.0)

PARKING_MESH_NAMES = (
    "Asfalto_Explanada_Frontal_Este",
    "Asfalto_Explanada_Guardia_Oeste",
    "Asfalto_Lotes_Oeste_y_Perimetral",
    "Asfalto_Bahia_Este_Norte",
    "Asfalto_Bahia_Este_Sur",
    "Asfalto_Bahia_NO_1",
    "Asfalto_Bahia_SO_1_Este",
    "Asfalto_Bahia_SO_1_Oeste",
)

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

MASK_RES = 2048


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", type=str, default="")
    return ap.parse_args(argv)


def set_colorspace(img: bpy.types.Image, is_color: bool) -> None:
    cands = ("sRGB",) if is_color else ("Non-Color", "Linear", "Linear Rec.709")
    for cs in cands:
        try:
            img.colorspace_settings.name = cs
            return
        except Exception:
            continue


def set_bsdf_input(bsdf: bpy.types.Node, names: tuple[str, ...], val: Any) -> str | None:
    for nm in names:
        s = bsdf.inputs.get(nm)
        if s is not None:
            s.default_value = val
            return nm
    return None


def find_sock(node: bpy.types.Node, name: str, stype: str, is_out: bool = False):
    col = node.outputs if is_out else node.inputs
    for s in col:
        if s.name == name and s.type == stype:
            return s
    for s in col:
        if s.type == stype:
            return s
    raise KeyError(f"Socket {name} ({stype}) missing on {node.name} ({node.type})")


def snapshot_mat_sig(mat: bpy.types.Material | None) -> dict[str, Any] | str:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return "MISSING_OR_NO_NODES"
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    binfo: dict[str, Any] = {}
    if bsdf:
        for sn in ("Base Color", "Roughness", "Metallic", "Clearcoat", "Coat Weight", "Normal"):
            s = bsdf.inputs.get(sn)
            if s is None:
                continue
            if s.is_linked:
                lk = s.links[0]
                binfo[sn] = f"LINK:{lk.from_node.name}({lk.from_node.type}).{lk.from_socket.name}"
            elif sn == "Base Color":
                binfo[sn] = [round(float(x), 4) for x in s.default_value]
            elif sn != "Normal":
                binfo[sn] = round(float(s.default_value), 4)
    return {"bsdf": binfo, "node_count": len(nt.nodes), "link_count": len(nt.links)}


def load_packed_image(filename: str, fallback_path: Path | None, is_color: bool, prefer_disk: bool = False) -> bpy.types.Image:
    """Reuse existing packed image datablock by basename (no duplicate bloat)."""
    low = filename.lower()
    if not prefer_disk:
        for im in bpy.data.images:
            if im.name.lower() == low and im.packed_file is not None and tuple(im.size) != (0, 0):
                set_colorspace(im, is_color)
                return im
        for im in bpy.data.images:
            if Path(im.filepath.replace("\\", "/")).name.lower() == low and im.packed_file is not None and tuple(im.size) != (0, 0):
                set_colorspace(im, is_color)
                return im
    if fallback_path is not None and fallback_path.is_file():
        im = bpy.data.images.load(str(fallback_path), check_existing=True)
        set_colorspace(im, is_color)
        if im.packed_file is None:
            im.pack()
        return im
    for im in bpy.data.images:
        if im.name.lower() == low and im.packed_file is not None and tuple(im.size) != (0, 0):
            set_colorspace(im, is_color)
            return im
    raise FileNotFoundError(f"Required texture not packed and not on disk: {filename} ({fallback_path})")


def load_asphalt_02_map(kind: str, is_color: bool) -> tuple[bpy.types.Image, str]:
    """Load Poly Haven 4K asphalt_02 map (with clean 2K fallback if offline)."""
    a2_dir = PBR_DIR / "asphalt_02"
    ext = "exr" if kind == "disp" else "jpg"
    fn_4k = f"asphalt_02_{kind}_4k.{ext}"
    p_4k = a2_dir / fn_4k
    if p_4k.is_file() and p_4k.stat().st_size > 1_000_000:
        return load_packed_image(fn_4k, p_4k, is_color, prefer_disk=True), "4k"
    for im in bpy.data.images:
        if im.name.lower() == fn_4k.lower() and im.packed_file is not None and tuple(im.size) != (0, 0):
            set_colorspace(im, is_color)
            return im, "4k"
    if kind == "disp":
        raise FileNotFoundError(f"Missing required 4K displacement map: {p_4k}")
    fn_2k = f"asphalt_02_{kind}_2k.jpg"
    return load_packed_image(fn_2k, a2_dir / fn_2k, is_color), "2k"


def save_and_pack_mask(name: str, rgb: np.ndarray, out_dir: Path) -> bpy.types.Image:
    """Write float32 RGB [0,1] (H,W,3, row 0 = bottom/y_min) to PNG and pack into Blender."""
    out_dir.mkdir(parents=True, exist_ok=True)
    h, w, _ = rgb.shape
    out_path = out_dir / name

    # Remove stale datablock if re-running so pixels & pack update cleanly
    old = bpy.data.images.get(name)
    if old is not None and old.users == 0:
        bpy.data.images.remove(old)
    img = bpy.data.images.get(name)
    if img is None:
        img = bpy.data.images.new(name=name, width=w, height=h, alpha=False, float_buffer=False)
    else:
        if img.size[0] != w or img.size[1] != h:
            img.scale(w, h)
        if img.packed_file is not None:
            img.unpack(method="REMOVE")

    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = str(out_path)
    img.file_format = "PNG"
    img.save()
    set_colorspace(img, is_color=False)
    img.pack()
    return img


# ---------------------------------------------------------------------------
# Deterministic undulation field & organic fBm noise
# ---------------------------------------------------------------------------
def parking_raw_h_np(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    h = (
        0.0085 * np.sin(2.0 * math.pi * x / 19.0 + 0.4) * np.cos(2.0 * math.pi * y / 17.0 - 0.3)
        + 0.0065 * np.sin(2.0 * math.pi * (0.8 * x + 0.6 * y) / 11.0 + 1.1)
        + 0.0045 * np.cos(2.0 * math.pi * (-0.55 * x + 0.83 * y) / 5.8 - 0.7)
        - 0.0050
    )
    return np.clip(h, -0.022, 0.012)


def parking_raw_h_scalar(x: float, y: float) -> float:
    h = (
        0.0085 * math.sin(2.0 * math.pi * x / 19.0 + 0.4) * math.cos(2.0 * math.pi * y / 17.0 - 0.3)
        + 0.0065 * math.sin(2.0 * math.pi * (0.8 * x + 0.6 * y) / 11.0 + 1.1)
        + 0.0045 * math.cos(2.0 * math.pi * (-0.55 * x + 0.83 * y) / 5.8 - 0.7)
        - 0.0050
    )
    return max(-0.022, min(0.012, h))


def _bilinear_upsample(grid: np.ndarray, out_h: int, out_w: int) -> np.ndarray:
    gh, gw = grid.shape
    ys = np.linspace(0.0, gh - 1.0001, out_h, dtype=np.float32)
    xs = np.linspace(0.0, gw - 1.0001, out_w, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32)
    x0 = np.floor(xs).astype(np.int32)
    wy = (ys - y0)[:, None]
    wx = (xs - x0)[None, :]
    # Smoothstep for organic feel
    wy = wy * wy * (3.0 - 2.0 * wy)
    wx = wx * wx * (3.0 - 2.0 * wx)
    c00 = grid[y0[:, None], x0[None, :]]
    c10 = grid[y0[:, None], x0[None, :] + 1]
    c01 = grid[y0[:, None] + 1, x0[None, :]]
    c11 = grid[y0[:, None] + 1, x0[None, :] + 1]
    return (c00 * (1.0 - wx) + c10 * wx) * (1.0 - wy) + (c01 * (1.0 - wx) + c11 * wx) * wy


def _fbm_2d(h: int, w: int, octaves: list[tuple[int, float]], seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    wtot = 0.0
    for res, weight in octaves:
        g = rng.random((res + 1, res + 1), dtype=np.float32)
        acc += weight * _bilinear_upsample(g, h, w)
        wtot += weight
    return acc / max(wtot, 1e-6)


def _dist_to_segment(px: np.ndarray, py: np.ndarray, ax: float, ay: float, bx: float, by: float):
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = np.clip(((px - ax) * dx + (py - ay) * dy) / max(l2, 1e-9), 0.0, 1.0)
    qx = ax + t * dx
    qy = ay + t * dy
    return np.hypot(px - qx, py - qy), t


def _box_blur_512(a: np.ndarray, passes: int = 4) -> np.ndarray:
    out = a.copy()
    for _ in range(passes):
        p = np.pad(out, 1, mode="edge")
        out = (
            p[:-2, :-2] + p[:-2, 1:-1] + p[:-2, 2:]
            + p[1:-1, :-2] + p[1:-1, 1:-1] + p[1:-1, 2:]
            + p[2:, :-2] + p[2:, 1:-1] + p[2:, 2:]
        ) / 9.0
    return out


# ---------------------------------------------------------------------------
# Mask 1: Front parking lot, oil drips, curved tire scuffs & sandy curb dust
# ---------------------------------------------------------------------------
def build_parking_mask() -> tuple[np.ndarray, dict[str, Any]]:
    x0, x1, y0, y1 = PARK_BOUNDS
    h = w = MASK_RES
    xs_1d = np.linspace(x0, x1, w, dtype=np.float32)
    ys_1d = np.linspace(y0, y1, h, dtype=np.float32)
    X, Y = np.meshgrid(xs_1d, ys_1d)

    fbm_lo = _fbm_2d(h, w, [(14, 0.50), (28, 0.30), (56, 0.20)], seed=601)
    fbm_hi = _fbm_2d(h, w, [(48, 0.45), (96, 0.35), (192, 0.20)], seed=602)
    fbm_chop = _fbm_2d(h, w, [(24, 0.35), (64, 0.35), (160, 0.30)], seed=603)
    chop = np.clip((fbm_chop - 0.22) * 1.55, 0.0, 1.0)

    oil = np.zeros((h, w), dtype=np.float32)
    wear = np.zeros((h, w), dtype=np.float32)
    rng = np.random.default_rng(2026)

    def _stamp_oil_spot(cx: float, cy: float, sx: float, sy: float, strength: float, ang: float = 0.0) -> None:
        pad_r = 3.2 * max(sx, sy)
        ix0 = max(0, int((cx - pad_r - x0) / (x1 - x0) * w))
        ix1 = min(w, int((cx + pad_r - x0) / (x1 - x0) * w) + 1)
        iy0 = max(0, int((cy - pad_r - y0) / (y1 - y0) * h))
        iy1 = min(h, int((cy + pad_r - y0) / (y1 - y0) * h) + 1)
        if ix1 <= ix0 or iy1 <= iy0:
            return
        dx = X[iy0:iy1, ix0:ix1] - cx
        dy = Y[iy0:iy1, ix0:ix1] - cy
        ca, sa = math.cos(ang), math.sin(ang)
        u = ca * dx + sa * dy
        v = -sa * dx + ca * dy
        r2 = (u / sx) ** 2 + (v / sy) ** 2
        n_mod = 0.55 + 0.90 * fbm_hi[iy0:iy1, ix0:ix1]
        spot = strength * np.exp(-0.5 * r2 / np.maximum(n_mod, 0.25))
        oil[iy0:iy1, ix0:ix1] = np.maximum(oil[iy0:iy1, ix0:ix1], spot)

    # 1. Sample every visible Estac_Vehiculo_* inside bounds
    veh_count = 0
    for o in bpy.data.objects:
        if o.hide_render or not o.name.startswith("Estac_Vehiculo_"):
            continue
        wt = o.matrix_world.translation
        if not (x0 + 2.0 <= wt.x <= x1 - 2.0 and y0 + 2.0 <= wt.y <= y1 - 2.0):
            continue
        veh_count += 1
        rz = float(o.rotation_euler.z)
        _stamp_oil_spot(wt.x, wt.y, float(rng.uniform(0.65, 1.00)), float(rng.uniform(0.52, 0.82)), float(rng.uniform(0.58, 0.84)), rz)
        # Secondary smaller drip slightly fore/aft
        off = float(rng.uniform(0.8, 1.35)) * (1.0 if rng.random() > 0.5 else -1.0)
        _stamp_oil_spot(
            wt.x + off * math.cos(rz),
            wt.y + off * math.sin(rz),
            float(rng.uniform(0.30, 0.52)),
            float(rng.uniform(0.25, 0.44)),
            float(rng.uniform(0.38, 0.64)),
            rz,
        )

    # 2. Extra empty-stall strategic oil smudges (organic stains matching Nano Banana v2_5)
    fg_stalls = [
        # Broad oil/moisture puddle in front of curved tower plinth
        (-41.0, 17.4, 1.30, 0.78, 0.88, 0.22),
        (-40.1, 18.7, 0.76, 0.50, 0.72, 0.15),
        # Right-bay oil/water smudge just right of right stall line + soft smudge inside stall
        (-41.4, 24.4, 0.92, 0.58, 0.80, 0.20),
        (-39.2, 21.2, 0.88, 0.54, 0.58, 0.18),
    ]
    for cx, cy, sx, sy, st, ang in fg_stalls:
        _stamp_oil_spot(cx, cy, sx, sy, st, ang)

    extra_bays = [
        ("Asfalto_Bahia_Este_Norte", 6),
        ("Asfalto_Bahia_Este_Sur", 6),
        ("Asfalto_Bahia_NO_1", 7),
        ("Asfalto_Bahia_SO_1_Este", 5),
        ("Asfalto_Bahia_SO_1_Oeste", 5),
    ]
    for bnm, nspots in extra_bays:
        bo = bpy.data.objects.get(bnm)
        if bo is None:
            continue
        mw = bo.matrix_world
        pts = [mw @ Vector(c) for c in bo.bound_box]
        bx0, bx1 = min(p.x for p in pts), max(p.x for p in pts)
        by0, by1 = min(p.y for p in pts), max(p.y for p in pts)
        for _ in range(nspots):
            _stamp_oil_spot(
                float(rng.uniform(bx0 + 1.5, bx1 - 1.5)),
                float(rng.uniform(by0 + 2.5, by1 - 2.5)),
                float(rng.uniform(0.55, 1.05)),
                float(rng.uniform(0.42, 0.80)),
                float(rng.uniform(0.42, 0.78)),
                float(rng.uniform(0.0, math.pi)),
            )

    # 3. Dual curved tire-track scuffs (porte-cochere drive-through, bays, terminal driveway)
    def _stamp_polyline_tracks(pts: list[tuple[float, float]], half_gauge: float, width: float, oil_str: float, wear_str: float) -> None:
        for i in range(len(pts) - 1):
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            dx, dy = bx - ax, by - ay
            ln = max(math.hypot(dx, dy), 1e-6)
            nx, ny = -dy / ln, dx / ln
            d_c, _ = _dist_to_segment(X, Y, ax, ay, bx, by)
            # Broad bleached driving lane wear
            wear[:] = np.maximum(wear, wear_str * np.exp(-0.5 * (d_c / (width * 2.8)) ** 2))
            if half_gauge > 0.0:
                for side in (-1.0, 1.0):
                    d_t, _ = _dist_to_segment(
                        X, Y,
                        ax + side * half_gauge * nx, ay + side * half_gauge * ny,
                        bx + side * half_gauge * nx, by + side * half_gauge * ny,
                    )
                    oil[:] = np.maximum(oil, oil_str * np.exp(-0.5 * (d_t / width) ** 2))
            else:
                oil[:] = np.maximum(oil, oil_str * np.exp(-0.5 * (d_c / width) ** 2))

    # Porte-cochere drive-through lane sweeping across crosswalk (feathered rubber tire wear)
    porte_pts = [
        (-42.0, -8.0), (-39.0, 2.5), (-35.5, 10.5), (-30.5, 14.5), (-22.0, 17.5), (-14.0, 25.0), (-11.0, 42.0), (-13.0, 62.0),
    ]
    _stamp_polyline_tracks(porte_pts, half_gauge=0.82, width=0.52, oil_str=0.52, wear_str=0.65)

    # Secondary soft entry scuff into front bays sweeping past crosswalk & plinth
    bay_turn_pts = [
        (-36.5, 4.0), (-35.2, 10.5), (-37.8, 15.8),
    ]
    _stamp_polyline_tracks(bay_turn_pts, half_gauge=0.78, width=0.42, oil_str=0.46, wear_str=0.56)

    # Faint curved exit tire scuff diagonally across the sunlit right parking bay (v2_5)
    right_exit_pts = [
        (-43.2, 20.6), (-39.8, 22.8), (-36.8, 25.0),
    ]
    _stamp_polyline_tracks(right_exit_pts, half_gauge=0.76, width=0.30, oil_str=0.44, wear_str=0.55)

    # East parking aisle
    east_aisle = [(-24.0, 22.0), (-29.0, 42.0), (-34.0, 66.0)]
    _stamp_polyline_tracks(east_aisle, half_gauge=0.84, width=0.55, oil_str=0.22, wear_str=0.52)
    east_aisle2 = [(-13.5, 28.0), (-17.5, 50.0), (-22.0, 72.0)]
    _stamp_polyline_tracks(east_aisle2, half_gauge=0.84, width=0.55, oil_str=0.20, wear_str=0.48)

    # West/guard plaza aisles
    west_aisle = [(-16.0, -68.0), (-10.0, -35.0), (-4.0, -6.0), (4.0, 16.0)]
    _stamp_polyline_tracks(west_aisle, half_gauge=0.84, width=0.60, oil_str=0.18, wear_str=0.48)
    cross_aisle = [(-58.0, -30.0), (-24.0, -24.0), (8.0, -18.0), (36.0, -12.0)]
    _stamp_polyline_tracks(cross_aisle, half_gauge=0.84, width=0.60, oil_str=0.16, wear_str=0.45)

    # Terminal access driveway (SEG-03)
    seg03_pts = [(float(px), 24.10 + 0.1802 * (float(px) - 50.0)) for px in range(8, 86, 10)]
    _stamp_polyline_tracks(seg03_pts, half_gauge=0.85, width=0.60, oil_str=0.22, wear_str=0.54)

    # 4. Damp/settled grime in negative terrain undulation troughs
    und_h = parking_raw_h_np(X, Y)
    trough = np.clip((-und_h - 0.006) / 0.016, 0.0, 1.0)
    oil = np.maximum(oil, 0.36 * trough * (0.45 + 0.70 * fbm_lo))

    # Break up oil & wear with choppy ragged edges (no smooth painted ribbons)
    oil = np.clip(oil * (0.35 + 0.85 * chop) * (0.70 + 0.50 * fbm_hi), 0.0, 1.0)
    wear = np.clip(wear * (0.45 + 0.90 * fbm_lo) + 0.22 * (fbm_lo - 0.35), 0.0, 1.0)

    # 5. Channel B: Curb, sidewalk, island & building-perimeter sandy ochre dust
    gs = 512
    occ = np.zeros((gs, gs), dtype=np.float32)

    def _raster_rect(rx0: float, rx1: float, ry0: float, ry1: float, val: float = 1.0) -> None:
        ix0 = max(0, int((rx0 - x0) / (x1 - x0) * gs))
        ix1 = min(gs, int((rx1 - x0) / (x1 - x0) * gs) + 1)
        iy0 = max(0, int((ry0 - y0) / (y1 - y0) * gs))
        iy1 = min(gs, int((ry1 - y0) / (y1 - y0) * gs) + 1)
        if ix1 > ix0 and iy1 > iy0:
            occ[iy0:iy1, ix0:ix1] = np.maximum(occ[iy0:iy1, ix0:ix1], val)

    curb_count = 0
    for o in bpy.data.objects:
        if o.hide_render or o.type != "MESH" or not o.data or len(o.data.vertices) == 0:
            continue
        nm = o.name
        if not (nm.startswith(("Acera_", "BAER_Isla_Peatonal_", "Brocal_")) or nm in ("INT_FINAL_Edificio_IUAC_Root",)):
            if not any(nm.startswith(p) for p in ("Acera_", "Brocal_", "M3_Isla_", "INT_FINAL_Planter", "Jardinera_")):
                continue
        mw = o.matrix_world
        pts = [mw @ Vector(c) for c in o.bound_box]
        bx0, bx1 = min(p.x for p in pts), max(p.x for p in pts)
        by0, by1 = min(p.y for p in pts), max(p.y for p in pts)
        bz0, bz1 = min(p.z for p in pts), max(p.z for p in pts)
        if bx1 < x0 or bx0 > x1 or by1 < y0 or by0 > y1 or bz1 < -0.04 or bz0 > 1.5:
            continue
        _raster_rect(bx0, bx1, by0, by1, 1.0)
        curb_count += 1

    # Also rasterize facade building footprint near porte-cochere / front wing (approx world bbox from meshes)
    _raster_rect(-64.0, -45.5, -24.0, 50.0, 0.90)

    # Multi-pass diffusion outward (~0.8-1.8 m halo hugging edges)
    dust_lo = _box_blur_512(occ, passes=6)
    dust_hi = _box_blur_512(occ, passes=2)
    halo_512 = np.clip((dust_lo * 1.85 + dust_hi * 0.65) * (1.0 - 0.35 * occ), 0.0, 1.0)
    dust = _bilinear_upsample(halo_512, h, w)
    dust = np.clip(dust * (0.55 + 0.85 * fbm_lo) * (0.75 + 0.45 * fbm_hi), 0.0, 1.0)

    rgb = np.stack([oil, wear, dust], axis=2).astype(np.float32)
    return rgb, {
        "veh_oil_spots": veh_count,
        "curb_footprints": curb_count,
        "r_mean": round(float(oil.mean()), 4),
        "g_mean": round(float(wear.mean()), 4),
        "b_mean": round(float(dust.mean()), 4),
    }


# ---------------------------------------------------------------------------
# Mask 2: Runways 15/33 & 02/20 rubber touchdown marks, paving lanes & dust
# ---------------------------------------------------------------------------
def build_runway_mask() -> tuple[np.ndarray, dict[str, Any]]:
    x0, x1, y0, y1 = RWY_BOUNDS
    h = w = MASK_RES
    xs_1d = np.linspace(x0, x1, w, dtype=np.float32)
    ys_1d = np.linspace(y0, y1, h, dtype=np.float32)
    X, Y = np.meshgrid(xs_1d, ys_1d)

    fbm = _fbm_2d(h, w, [(18, 0.45), (40, 0.35), (84, 0.20)], seed=707)
    rubber = np.zeros((h, w), dtype=np.float32)
    paving = np.zeros((h, w), dtype=np.float32)
    dust = np.zeros((h, w), dtype=np.float32)

    for (ax, ay), (bx, by), hw in (RWY_15_33, RWY_02_20):
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        tx, ty = dx / L, dy / L
        nx, ny = -ty, tx
        rx = X - ax
        ry = Y - ay
        s = rx * tx + ry * ty
        d_lat = rx * nx + ry * ny
        in_rwy = (s >= -5.0) & (s <= L + 5.0) & (np.abs(d_lat) <= hw + 4.0)
        if not np.any(in_rwy):
            continue
        si = s[in_rwy]
        dl = d_lat[in_rwy]
        ad = np.abs(dl)

        # Touchdown zones: 160..780 m from each threshold
        td_a = np.clip((si - 130.0) / 80.0, 0.0, 1.0) * np.clip((800.0 - si) / 220.0, 0.0, 1.0)
        td_b = np.clip(((L - si) - 130.0) / 80.0, 0.0, 1.0) * np.clip((800.0 - (L - si)) / 220.0, 0.0, 1.0)
        td = np.maximum(td_a, td_b)

        # Distinct wheel-rut streaks parallel to centerline
        rut_lat = (
            0.90 * np.exp(-0.5 * ((ad - 2.0) / 1.15) ** 2)
            + 0.72 * np.exp(-0.5 * ((ad - 4.4) / 1.10) ** 2)
            + 0.45 * np.exp(-0.5 * (ad / 2.2) ** 2)
        )
        # Longitudinal skid variation
        streak = 0.55 + 0.45 * np.sin(si * 0.042 + dl * 0.7) * np.cos(si * 0.013 - dl * 0.4)
        center_wear = 0.34 * np.exp(-0.5 * (ad / 5.5) ** 2)
        rub_val = np.clip((0.92 * td * rut_lat * streak + center_wear) * (0.60 + 0.65 * fbm[in_rwy]), 0.0, 1.0)
        rubber[in_rwy] = np.maximum(rubber[in_rwy], rub_val)

        # Paving lanes (5-6 longitudinal bands across 40 m width)
        lanes = 0.5 + 0.5 * np.cos(dl * (2.0 * math.pi / 7.2))
        pav_val = np.clip((0.55 * lanes + 0.45 * fbm[in_rwy]) * (ad <= hw + 1.0), 0.0, 1.0)
        paving[in_rwy] = np.maximum(paving[in_rwy], pav_val)

        # Dusty shoulders (outer 6 m edges)
        sh = np.clip((ad - (hw - 6.5)) / 5.0, 0.0, 1.0) * np.clip(((hw + 3.5) - ad) / 3.0, 0.0, 1.0)
        dust_val = np.clip(sh * (0.55 + 0.75 * fbm[in_rwy]), 0.0, 1.0)
        dust[in_rwy] = np.maximum(dust[in_rwy], dust_val)

    rgb = np.stack([rubber, paving, dust], axis=2).astype(np.float32)
    return rgb, {
        "r_max": round(float(rubber.max()), 4),
        "r_mean": round(float(rubber.mean()), 4),
        "g_mean": round(float(paving.mean()), 4),
        "b_mean": round(float(dust.mean()), 4),
    }


# ---------------------------------------------------------------------------
# Shader builders (clean, idempotent, Blender 3.6 + 4.5 compatible)
# ---------------------------------------------------------------------------
def _make_world_mask_node(
    nt: bpy.types.NodeTree,
    geom_pos: bpy.types.NodeSocket,
    mask_img: bpy.types.Image,
    bounds: tuple[float, float, float, float],
    loc: tuple[float, float],
    name_prefix: str,
) -> bpy.types.Node:
    x0, x1, y0, y1 = bounds
    sub = nt.nodes.new("ShaderNodeVectorMath")
    sub.name = f"{name_prefix}_Sub"
    sub.operation = "SUBTRACT"
    sub.inputs[1].default_value = (x0, y0, 0.0)
    sub.location = (loc[0] - 420, loc[1])
    nt.links.new(geom_pos, sub.inputs[0])

    mul = nt.nodes.new("ShaderNodeVectorMath")
    mul.name = f"{name_prefix}_Mul"
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = (1.0 / (x1 - x0), 1.0 / (y1 - y0), 0.0)
    mul.location = (loc[0] - 240, loc[1])
    nt.links.new(sub.outputs["Vector"], mul.inputs[0])

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.name = f"{name_prefix}_Tex"
    tex.image = mask_img
    tex.extension = "CLIP"
    tex.location = loc
    nt.links.new(mul.outputs["Vector"], tex.inputs["Vector"])

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.name = f"{name_prefix}_Sep"
    sep.location = (loc[0] + 260, loc[1])
    nt.links.new(tex.outputs["Color"], sep.inputs["Color"])
    return sep


def _new_rgba_mix(
    nt: bpy.types.NodeTree,
    blend_type: str,
    fac: float | bpy.types.NodeSocket,
    a: Any,
    b: Any,
    loc: tuple[float, float],
    name: str,
) -> bpy.types.NodeSocket:
    mx = nt.nodes.new("ShaderNodeMix")
    mx.name = name
    mx.data_type = "RGBA"
    mx.blend_type = blend_type
    mx.clamp_factor = True
    mx.location = loc
    if isinstance(fac, (int, float)):
        mx.inputs[0].default_value = float(fac)
    else:
        nt.links.new(fac, mx.inputs[0])
    a_in = find_sock(mx, "A", "RGBA", False)
    b_in = find_sock(mx, "B", "RGBA", False)
    if isinstance(a, tuple):
        a_in.default_value = a
    else:
        nt.links.new(a, a_in)
    if isinstance(b, tuple):
        b_in.default_value = b
    else:
        nt.links.new(b, b_in)
    return find_sock(mx, "Result", "RGBA", True)


def _new_val_mix(
    nt: bpy.types.NodeTree,
    fac: float | bpy.types.NodeSocket,
    a: float | bpy.types.NodeSocket,
    b: float | bpy.types.NodeSocket,
    loc: tuple[float, float],
    name: str,
) -> bpy.types.NodeSocket:
    mx = nt.nodes.new("ShaderNodeMix")
    mx.name = name
    mx.data_type = "FLOAT"
    mx.clamp_factor = True
    mx.location = loc
    if isinstance(fac, (int, float)):
        mx.inputs[0].default_value = float(fac)
    else:
        nt.links.new(fac, mx.inputs[0])
    a_in = find_sock(mx, "A", "VALUE", False)
    b_in = find_sock(mx, "B", "VALUE", False)
    if isinstance(a, (int, float)):
        a_in.default_value = float(a)
    else:
        nt.links.new(a, a_in)
    if isinstance(b, (int, float)):
        b_in.default_value = float(b)
    else:
        nt.links.new(b, b_in)
    return find_sock(mx, "Result", "VALUE", True)


def _build_granular_parking_asphalt(
    mat_name: str,
    park_mask: bpy.types.Image,
    use_park_mask: bool,
    base_val: float,
    base_sat: float,
    oil_strength: float,
    dust_strength: float,
    crack_strength: float,
    add_taxiway_streaks: bool = False,
) -> str:
    """L6 v6: PURE Poly Haven 4K asphalt_02 (diff/nor_gl/rough/ao/disp.exr), dual-tile anti-tiling, zero Voronoi dots."""
    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        return "MISSING"
    assert mat_name not in LOCKED_MATERIALS
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    im_a2_d, res_d = load_asphalt_02_map("diff", True)
    im_a2_r, _ = load_asphalt_02_map("rough", False)
    im_a2_n, _ = load_asphalt_02_map("nor_gl", False)
    im_a2_a, _ = load_asphalt_02_map("ao", False)
    im_a2_dp, _ = load_asphalt_02_map("disp", False)

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1560, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (1320, 0)
    set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.18)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "IUAC_L6_Geom"
    geom.location = (-2200, 0)

    def _make_mapping(scale: float, rot_z_deg: float, loc: tuple[float, float], nm: str, off: tuple[float, float, float] = (0.0, 0.0, 0.0)):
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.name = nm
        mp.inputs["Location"].default_value = off
        mp.inputs["Scale"].default_value = (scale, scale, scale)
        mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot_z_deg))
        mp.location = loc
        nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])
        return mp.outputs["Vector"]

    def _tex_box(img: bpy.types.Image, vec_out, loc: tuple[float, float], nm: str):
        tx = nt.nodes.new("ShaderNodeTexImage")
        tx.name = nm
        tx.image = img
        tx.projection = "BOX"
        tx.projection_blend = 0.05
        tx.location = loc
        nt.links.new(vec_out, tx.inputs["Vector"])
        return tx.outputs["Color"]

    # Dual-tile anti-tiling at true physical 4K scale (Tile A: 0.38 -> 2.63 m/tile; Tile B: 0.25 rotated 73 deg)
    # Plus Tile C (0.17 rotated 115 deg, crack-clamped!) for screen-resolvable real 4K stone clusters past Nyquist/OIDN.
    mp2a = _make_mapping(0.38, 23.0, (-1920, 260), "IUAC_L6_A2a_Map")
    mp2b = _make_mapping(0.25, 73.0, (-1920, -300), "IUAC_L6_A2b_Map", off=(0.43, 0.61, 0.0))
    mp2c = _make_mapping(0.17, 115.0, (-1920, -860), "IUAC_L6_A2c_Map", off=(0.29, 0.73, 0.0))

    d_a = _tex_box(im_a2_d, mp2a, (-1680, 620), "IUAC_L6_A2a_D")
    d_b = _tex_box(im_a2_d, mp2b, (-1680, 340), "IUAC_L6_A2b_D")
    d_c = _tex_box(im_a2_d, mp2c, (-1680, 900), "IUAC_L6_A2c_D")
    a_a = _tex_box(im_a2_a, mp2a, (-1680, 60), "IUAC_L6_A2a_AO")
    a_b = _tex_box(im_a2_a, mp2b, (-1680, -220), "IUAC_L6_A2b_AO")
    a_c = _tex_box(im_a2_a, mp2c, (-1680, 1160), "IUAC_L6_A2c_AO")
    r_a = _tex_box(im_a2_r, mp2a, (-1680, -500), "IUAC_L6_A2a_R")
    r_b = _tex_box(im_a2_r, mp2b, (-1680, -780), "IUAC_L6_A2b_R")
    dp_a = _tex_box(im_a2_dp, mp2a, (-1680, -1060), "IUAC_L6_A2a_Disp")
    dp_b = _tex_box(im_a2_dp, mp2b, (-1680, -1340), "IUAC_L6_A2b_Disp")
    nm_a = _tex_box(im_a2_n, mp2a, (-1680, -1620), "IUAC_L6_A2a_N")

    # Anti-tiling blend mask shared across diffuse, AO, roughness & displacement
    n_t2 = nt.nodes.new("ShaderNodeTexNoise")
    n_t2.name = "IUAC_L6_TileNoise2"
    n_t2.inputs["Scale"].default_value = 0.20
    n_t2.inputs["Detail"].default_value = 5.0
    n_t2.location = (-1380, 120)
    nt.links.new(geom.outputs["Position"], n_t2.inputs["Vector"])
    mr_t2 = nt.nodes.new("ShaderNodeMapRange")
    mr_t2.clamp = True
    mr_t2.inputs["From Min"].default_value = 0.32
    mr_t2.inputs["From Max"].default_value = 0.68
    mr_t2.location = (-1180, 120)
    nt.links.new(n_t2.outputs["Fac"], mr_t2.inputs["Value"])

    d_a2 = _new_rgba_mix(nt, "MIX", mr_t2.outputs["Result"], d_a, d_b, (-980, 480), "IUAC_L6_A2Mix")
    ao_a2 = _new_val_mix(nt, mr_t2.outputs["Result"], a_a, a_b, (-980, -60), "IUAC_L6_A2AOMix")
    r_a2 = _new_val_mix(nt, mr_t2.outputs["Result"], r_a, r_b, (-980, -620), "IUAC_L6_A2RMix")
    dp_a2 = _new_val_mix(nt, mr_t2.outputs["Result"], dp_a, dp_b, (-980, -1180), "IUAC_L6_A2DispMix")

    # Carve 100% unclipped 4K stone contrast via real asphalt_02_ao_4k (range 0.51..0.84 -> 0.42..1.18, zero clamping!)
    mr_ao2 = nt.nodes.new("ShaderNodeMapRange")
    mr_ao2.clamp = True
    mr_ao2.inputs["From Min"].default_value = 0.45
    mr_ao2.inputs["From Max"].default_value = 0.85
    mr_ao2.inputs["To Min"].default_value = 0.42
    mr_ao2.inputs["To Max"].default_value = 1.18
    mr_ao2.location = (-780, -60)
    nt.links.new(ao_a2, mr_ao2.inputs["Value"])
    d_ao = _new_rgba_mix(nt, "MULTIPLY", 0.92, d_a2, mr_ao2.outputs["Result"], (-720, 480), "IUAC_L6_A2AOMul")

    # Deepen dark bitumen pits WITHOUT clipping bright quartz peaks
    gam = nt.nodes.new("ShaderNodeGamma")
    gam.name = "IUAC_L6_BitumenGamma"
    gam.inputs["Gamma"].default_value = 1.16
    gam.location = (-600, 480)
    nt.links.new(d_ao, gam.inputs["Color"])

    # Crack-clamped real 4K Tile C stone-cluster luminance (survives Nyquist & OIDN at 6-14 m!)
    bw_c = nt.nodes.new("ShaderNodeRGBToBW")
    bw_c.location = (-1380, 900)
    nt.links.new(d_c, bw_c.inputs["Color"])
    mr_c = nt.nodes.new("ShaderNodeMapRange")
    mr_c.clamp = True
    mr_c.inputs["From Min"].default_value = 0.045
    mr_c.inputs["From Max"].default_value = 0.280
    mr_c.inputs["To Min"].default_value = 0.68
    mr_c.inputs["To Max"].default_value = 1.42
    mr_c.location = (-1180, 900)
    nt.links.new(bw_c.outputs["Val"], mr_c.inputs["Value"])
    d_mg = _new_rgba_mix(nt, "MULTIPLY", 0.72, gam.outputs["Color"], mr_c.outputs["Result"], (-500, 480), "IUAC_L6_A2MacroGrit")

    # Warm charcoal-taupe grade directly on unclipped multi-scale 4K stone albedo
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.name = "IUAC_L6_GradeHSV"
    hsv.inputs["Hue"].default_value = 0.500
    hsv.inputs["Saturation"].default_value = base_sat
    hsv.inputs["Value"].default_value = base_val
    hsv.location = (-360, 480)
    nt.links.new(d_mg, hsv.inputs["Color"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.85, hsv.outputs["Color"], (1.18, 0.99, 0.78, 1.0), (-200, 480), "IUAC_L6_WarmTint")

    # Subtle organic multi-octave mineral micro-aggregate (NO Voronoi polka dots!)
    ns_ag1 = nt.nodes.new("ShaderNodeTexNoise")
    ns_ag1.name = "IUAC_L6_AgNoise1"
    ns_ag1.inputs["Scale"].default_value = 14.0
    ns_ag1.inputs["Detail"].default_value = 15.0
    ns_ag1.inputs["Roughness"].default_value = 0.86
    ns_ag1.location = (-980, 1280)
    nt.links.new(geom.outputs["Position"], ns_ag1.inputs["Vector"])
    ns_ag2 = nt.nodes.new("ShaderNodeTexNoise")
    ns_ag2.name = "IUAC_L6_AgNoise2"
    ns_ag2.inputs["Scale"].default_value = 34.0
    ns_ag2.inputs["Detail"].default_value = 12.0
    ns_ag2.inputs["Roughness"].default_value = 0.85
    ns_ag2.location = (-980, 1480)
    nt.links.new(geom.outputs["Position"], ns_ag2.inputs["Vector"])
    ag_comb = _new_val_mix(nt, 0.50, ns_ag1.outputs["Fac"], ns_ag2.outputs["Fac"], (-740, 1360), "IUAC_L6_AgComb")
    mr_ag = nt.nodes.new("ShaderNodeMapRange")
    mr_ag.clamp = True
    mr_ag.inputs["From Min"].default_value = 0.28
    mr_ag.inputs["From Max"].default_value = 0.72
    mr_ag.inputs["To Min"].default_value = 0.72
    mr_ag.inputs["To Max"].default_value = 1.30
    mr_ag.location = (-520, 1360)
    nt.links.new(ag_comb, mr_ag.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.65, col_cur, mr_ag.outputs["Result"], (-60, 480), "IUAC_L6_AggrMul")

    # Meso mottling (2.4) & macro breakup (0.15) preserving 4K micro-detail
    n_meso = nt.nodes.new("ShaderNodeTexNoise")
    n_meso.name = "IUAC_L6_MesoNoise"
    n_meso.inputs["Scale"].default_value = 2.4
    n_meso.inputs["Detail"].default_value = 6.0
    n_meso.inputs["Roughness"].default_value = 0.65
    n_meso.location = (-600, 740)
    nt.links.new(geom.outputs["Position"], n_meso.inputs["Vector"])
    mr_meso = nt.nodes.new("ShaderNodeMapRange")
    mr_meso.clamp = True
    mr_meso.inputs["From Min"].default_value = 0.25
    mr_meso.inputs["From Max"].default_value = 0.75
    mr_meso.inputs["To Min"].default_value = 0.86
    mr_meso.inputs["To Max"].default_value = 1.14
    mr_meso.location = (-400, 740)
    nt.links.new(n_meso.outputs["Fac"], mr_meso.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.55, col_cur, mr_meso.outputs["Result"], (-40, 480), "IUAC_L6_MesoMul")

    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.name = "IUAC_L6_MacroNoise"
    n_mac.inputs["Scale"].default_value = 0.15
    n_mac.inputs["Detail"].default_value = 5.0
    n_mac.inputs["Roughness"].default_value = 0.65
    n_mac.location = (-600, 960)
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])
    mr_mac = nt.nodes.new("ShaderNodeMapRange")
    mr_mac.clamp = True
    mr_mac.inputs["From Min"].default_value = 0.28
    mr_mac.inputs["From Max"].default_value = 0.72
    mr_mac.inputs["To Min"].default_value = 0.84
    mr_mac.inputs["To Max"].default_value = 1.16
    mr_mac.location = (-400, 960)
    nt.links.new(n_mac.outputs["Fac"], mr_mac.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.55, col_cur, mr_mac.outputs["Result"], (140, 480), "IUAC_L6_MacMul")

    # Base roughness directly from 4K asphalt_02_rough (0.62..0.94 so mineral facets glint in sun!)
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.name = "IUAC_L6_RoughMap"
    rr.clamp = True
    rr.inputs["From Min"].default_value = 0.15
    rr.inputs["From Max"].default_value = 0.90
    rr.inputs["To Min"].default_value = 0.62
    rr.inputs["To Max"].default_value = 0.94
    rr.location = (-620, -620)
    nt.links.new(r_a2, rr.inputs["Value"])
    rough_cur = rr.outputs["Result"]

    sep = None
    if use_park_mask:
        sep = _make_world_mask_node(nt, geom.outputs["Position"], park_mask, PARK_BOUNDS, (-760, -340), "IUAC_L6_ParkMask")
        # Channel G: contrast-preserving MULTIPLY tire-bleached driving lanes (keeps 100% 4K stone grain!)
        mr_bl = nt.nodes.new("ShaderNodeMapRange")
        mr_bl.clamp = True
        mr_bl.inputs["From Min"].default_value = 0.15
        mr_bl.inputs["From Max"].default_value = 0.88
        mr_bl.inputs["To Min"].default_value = 0.0
        mr_bl.inputs["To Max"].default_value = 0.55
        mr_bl.location = (-280, -340)
        nt.links.new(sep.outputs["Green"], mr_bl.inputs["Value"])
        col_cur = _new_rgba_mix(nt, "MULTIPLY", mr_bl.outputs["Result"], col_cur, (1.32, 1.26, 1.16, 1.0), (320, 460), "IUAC_L6_BleachMix")
        rough_cur = _new_val_mix(nt, mr_bl.outputs["Result"], rough_cur, 0.93, (-220, -620), "IUAC_L6_BleachRough")

        # Channel B: curb/plinth textured sandy dust ONLY hugging edges (From Min=0.38 keeps open bays crisp!)
        mr_du = nt.nodes.new("ShaderNodeMapRange")
        mr_du.clamp = True
        mr_du.inputs["From Min"].default_value = 0.38
        mr_du.inputs["From Max"].default_value = 0.95
        mr_du.inputs["To Min"].default_value = 0.0
        mr_du.inputs["To Max"].default_value = dust_strength
        mr_du.location = (-80, -340)
        nt.links.new(sep.outputs["Blue"], mr_du.inputs["Value"])
        dust_tex = _new_rgba_mix(nt, "MULTIPLY", 1.0, (0.115, 0.098, 0.072, 1.0), mr_ao2.outputs["Result"], (260, 120), "IUAC_L6_DustTexCol")
        col_cur = _new_rgba_mix(nt, "MIX", mr_du.outputs["Result"], col_cur, dust_tex, (480, 460), "IUAC_L6_DustMix")
        rough_cur = _new_val_mix(nt, mr_du.outputs["Result"], rough_cur, 0.96, (-20, -620), "IUAC_L6_DustRough")

    # Sparse secondary tar-filled cracks (~85% crack-free)
    n_warp = nt.nodes.new("ShaderNodeTexNoise")
    n_warp.inputs["Scale"].default_value = 1.6
    n_warp.inputs["Detail"].default_value = 5.0
    n_warp.location = (-1180, -1900)
    nt.links.new(geom.outputs["Position"], n_warp.inputs["Vector"])
    v_warp = nt.nodes.new("ShaderNodeMix")
    v_warp.data_type = "VECTOR"
    v_warp.inputs[0].default_value = 0.42
    v_warp.location = (-980, -1900)
    nt.links.new(geom.outputs["Position"], find_sock(v_warp, "A", "VECTOR", False))
    nt.links.new(n_warp.outputs["Color"], find_sock(v_warp, "B", "VECTOR", False))
    vor_crk = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_crk.feature = "DISTANCE_TO_EDGE"
    vor_crk.inputs["Scale"].default_value = 0.82
    vor_crk.location = (-780, -1900)
    nt.links.new(find_sock(v_warp, "Result", "VECTOR", True), vor_crk.inputs["Vector"])
    mr_crk_raw = nt.nodes.new("ShaderNodeMapRange")
    mr_crk_raw.clamp = True
    mr_crk_raw.inputs["From Min"].default_value = 0.0
    mr_crk_raw.inputs["From Max"].default_value = 0.012
    mr_crk_raw.inputs["To Min"].default_value = 1.0
    mr_crk_raw.inputs["To Max"].default_value = 0.0
    mr_crk_raw.location = (-580, -1900)
    nt.links.new(vor_crk.outputs["Distance"], mr_crk_raw.inputs["Value"])

    n_patch = nt.nodes.new("ShaderNodeTexNoise")
    n_patch.inputs["Scale"].default_value = 0.11
    n_patch.inputs["Detail"].default_value = 3.0
    n_patch.location = (-980, -2100)
    nt.links.new(geom.outputs["Position"], n_patch.inputs["Vector"])
    mr_patch = nt.nodes.new("ShaderNodeMapRange")
    mr_patch.clamp = True
    mr_patch.inputs["From Min"].default_value = 0.56
    mr_patch.inputs["From Max"].default_value = 0.72
    mr_patch.inputs["To Min"].default_value = 0.0
    mr_patch.inputs["To Max"].default_value = 1.0
    mr_patch.location = (-780, -2100)
    nt.links.new(n_patch.outputs["Fac"], mr_patch.inputs["Value"])

    crk_mask = nt.nodes.new("ShaderNodeMath")
    crk_mask.name = "IUAC_L6_CrackMask"
    crk_mask.operation = "MULTIPLY"
    crk_mask.location = (-380, -1960)
    nt.links.new(mr_crk_raw.outputs["Result"], crk_mask.inputs[0])
    nt.links.new(mr_patch.outputs["Result"], crk_mask.inputs[1])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", crk_mask.outputs["Value"], col_cur, (0.20, 0.19, 0.18, 1.0), (640, 460), "IUAC_L6_CrackMul")

    # Channel R: oil puddles & curved tire scuffs broken by meso-noise so 4K stones show through
    if use_park_mask and sep is not None:
        ns_ob = nt.nodes.new("ShaderNodeTexNoise")
        ns_ob.name = "IUAC_L6_OilBreakNoise"
        ns_ob.inputs["Scale"].default_value = 3.2
        ns_ob.inputs["Detail"].default_value = 6.0
        ns_ob.inputs["Roughness"].default_value = 0.70
        ns_ob.location = (-760, -140)
        nt.links.new(geom.outputs["Position"], ns_ob.inputs["Vector"])
        mr_ob = nt.nodes.new("ShaderNodeMapRange")
        mr_ob.clamp = True
        mr_ob.inputs["From Min"].default_value = 0.25
        mr_ob.inputs["From Max"].default_value = 0.75
        mr_ob.inputs["To Min"].default_value = 0.35
        mr_ob.inputs["To Max"].default_value = 1.0
        mr_ob.location = (-560, -140)
        nt.links.new(ns_ob.outputs["Fac"], mr_ob.inputs["Value"])
        oil_mod = nt.nodes.new("ShaderNodeMath")
        oil_mod.operation = "MULTIPLY"
        oil_mod.location = (-360, -140)
        nt.links.new(sep.outputs["Red"], oil_mod.inputs[0])
        nt.links.new(mr_ob.outputs["Result"], oil_mod.inputs[1])

        mr_oil = nt.nodes.new("ShaderNodeMapRange")
        mr_oil.clamp = True
        mr_oil.inputs["From Min"].default_value = 0.05
        mr_oil.inputs["From Max"].default_value = 0.70
        mr_oil.inputs["To Min"].default_value = 0.0
        mr_oil.inputs["To Max"].default_value = oil_strength
        mr_oil.location = (-160, -140)
        nt.links.new(oil_mod.outputs["Value"], mr_oil.inputs["Value"])
        col_cur = _new_rgba_mix(nt, "MULTIPLY", mr_oil.outputs["Result"], col_cur, (0.24, 0.23, 0.22, 1.0), (800, 460), "IUAC_L6_OilMul")
        rough_cur = _new_val_mix(nt, mr_oil.outputs["Result"], rough_cur, 0.42, (180, -620), "IUAC_L6_OilRough")

    # Tight contact AO (0.85, 0.38)
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.name = "IUAC_L6_AO"
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.85
    ao.location = (800, 680)
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.38, col_cur, ao.outputs["Color"], (960, 460), "IUAC_L6_AOMul")

    if add_taxiway_streaks:
        mp_ts = nt.nodes.new("ShaderNodeMapping")
        mp_ts.inputs["Scale"].default_value = (0.35, 0.05, 0.1)
        mp_ts.location = (340, 760)
        nt.links.new(geom.outputs["Position"], mp_ts.inputs["Vector"])
        ns_ts = nt.nodes.new("ShaderNodeTexNoise")
        ns_ts.inputs["Scale"].default_value = 1.5
        ns_ts.inputs["Detail"].default_value = 6.0
        ns_ts.location = (560, 760)
        nt.links.new(mp_ts.outputs["Vector"], ns_ts.inputs["Vector"])
        mr_ts = nt.nodes.new("ShaderNodeMapRange")
        mr_ts.clamp = True
        mr_ts.inputs["From Min"].default_value = 0.42
        mr_ts.inputs["From Max"].default_value = 0.72
        mr_ts.inputs["To Min"].default_value = 0.0
        mr_ts.inputs["To Max"].default_value = 0.34
        mr_ts.location = (760, 760)
        nt.links.new(ns_ts.outputs["Fac"], mr_ts.inputs["Value"])
        col_cur = _new_rgba_mix(nt, "MULTIPLY", mr_ts.outputs["Result"], col_cur, (0.28, 0.27, 0.25, 1.0), (1120, 420), "IUAC_L6_TaxiStreak")

    nt.links.new(col_cur, bsdf.inputs["Base Color"])

    # Gentle Fresnel roughness (0.92 -> 0.70, fac=0.20)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.25
    lw.location = (220, -820)
    rr_lw = nt.nodes.new("ShaderNodeMapRange")
    rr_lw.clamp = True
    rr_lw.inputs["From Min"].default_value = 0.0
    rr_lw.inputs["From Max"].default_value = 1.0
    rr_lw.inputs["To Min"].default_value = 0.92
    rr_lw.inputs["To Max"].default_value = 0.70
    rr_lw.location = (400, -820)
    nt.links.new(lw.outputs["Facing"], rr_lw.inputs["Value"])
    rough_final = _new_val_mix(nt, 0.20, rough_cur, rr_lw.outputs["Result"], (620, -620), "IUAC_L6_FresnelRough")
    nt.links.new(rough_final, bsdf.inputs["Roughness"])

    # Clean 5-stage relief stack powered by 4K NormalMap + 4K EXR Disp (macro) + 4K AO (ultra-sharp micro-stones!)
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.name = "IUAC_L6_NMap"
    nmap.inputs["Strength"].default_value = 1.40
    nmap.location = (-860, -1620)
    nt.links.new(nm_a, nmap.inputs["Color"])

    b_disp = nt.nodes.new("ShaderNodeBump")
    b_disp.name = "IUAC_L6_DispBump"
    b_disp.inputs["Strength"].default_value = 0.85
    b_disp.inputs["Distance"].default_value = 0.020
    b_disp.location = (-580, -1420)
    nt.links.new(dp_a2, b_disp.inputs["Height"])
    nt.links.new(nmap.outputs["Normal"], b_disp.inputs["Normal"])

    b_ao = nt.nodes.new("ShaderNodeBump")
    b_ao.name = "IUAC_L6_AOMicroBump"
    b_ao.inputs["Strength"].default_value = 0.90
    b_ao.inputs["Distance"].default_value = 0.010
    b_ao.location = (-360, -1420)
    nt.links.new(ao_a2, b_ao.inputs["Height"])
    nt.links.new(b_disp.outputs["Normal"], b_ao.inputs["Normal"])

    b_ag = nt.nodes.new("ShaderNodeBump")
    b_ag.name = "IUAC_L6_AggrBump"
    b_ag.inputs["Strength"].default_value = 0.42
    b_ag.inputs["Distance"].default_value = 0.006
    b_ag.location = (-200, -1420)
    nt.links.new(ag_comb, b_ag.inputs["Height"])
    nt.links.new(b_ao.outputs["Normal"], b_ag.inputs["Normal"])

    b_crk = nt.nodes.new("ShaderNodeBump")
    b_crk.name = "IUAC_L6_CrackBump"
    b_crk.invert = True
    b_crk.inputs["Strength"].default_value = crack_strength
    b_crk.inputs["Distance"].default_value = 0.007
    b_crk.location = (-20, -1420)
    nt.links.new(crk_mask.outputs["Value"], b_crk.inputs["Height"])
    nt.links.new(b_ag.outputs["Normal"], b_crk.inputs["Normal"])

    ns_w = nt.nodes.new("ShaderNodeTexNoise")
    ns_w.name = "IUAC_L6_WaveNoise"
    ns_w.inputs["Scale"].default_value = 0.18
    ns_w.inputs["Detail"].default_value = 3.0
    ns_w.location = (-20, -1660)
    nt.links.new(geom.outputs["Position"], ns_w.inputs["Vector"])
    b_wave = nt.nodes.new("ShaderNodeBump")
    b_wave.name = "IUAC_L6_WaveBump"
    b_wave.inputs["Strength"].default_value = 0.14
    b_wave.inputs["Distance"].default_value = 0.028
    b_wave.location = (180, -1420)
    nt.links.new(ns_w.outputs["Fac"], b_wave.inputs["Height"])
    nt.links.new(b_crk.outputs["Normal"], b_wave.inputs["Normal"])
    nt.links.new(b_wave.outputs["Normal"], bsdf.inputs["Normal"])

    return f"pure_asphalt_02_{res_d}_v6_final(triple_0.38/0.25/0.17,gamma=1.16,aggr_14/34,ao+disp+aggr_bump,spec=0.18,rough=0.62..0.94,val={base_val},sat={base_sat},oil={oil_strength},dust={dust_strength},mask={use_park_mask},taxi={add_taxiway_streaks})"


def _build_runway_asphalt(rwy_mask: bpy.types.Image) -> str:
    mat = bpy.data.materials.get("Mat_Pista_Asfalto_SVBC")
    if mat is None:
        return "MISSING"
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    im_pl_d = load_packed_image("asphalt_pit_lane_diff_2k.jpg", None, True)
    im_pl_r = load_packed_image("asphalt_pit_lane_rough_2k.jpg", None, False)
    im_pl_n = load_packed_image("asphalt_pit_lane_nor_gl_2k.jpg", None, False)
    im_a2_d, _ = load_asphalt_02_map("diff", True)
    im_a2_n, _ = load_asphalt_02_map("nor_gl", False)

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1040, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (740, 0)
    set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.20)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry"); geom.location = (-1700, 0)
    mp_pl = nt.nodes.new("ShaderNodeMapping"); mp_pl.inputs["Scale"].default_value = (0.32, 0.32, 0.32); mp_pl.location = (-1420, 420)
    nt.links.new(geom.outputs["Position"], mp_pl.inputs["Vector"])
    mp_a2 = nt.nodes.new("ShaderNodeMapping"); mp_a2.inputs["Scale"].default_value = (0.55, 0.55, 0.55); mp_a2.location = (-1420, 120)
    nt.links.new(geom.outputs["Position"], mp_a2.inputs["Vector"])

    tx_pl_d = nt.nodes.new("ShaderNodeTexImage"); tx_pl_d.image = im_pl_d; tx_pl_d.location = (-1180, 480); nt.links.new(mp_pl.outputs["Vector"], tx_pl_d.inputs["Vector"])
    tx_pl_r = nt.nodes.new("ShaderNodeTexImage"); tx_pl_r.image = im_pl_r; tx_pl_r.location = (-1180, -260); nt.links.new(mp_pl.outputs["Vector"], tx_pl_r.inputs["Vector"])
    tx_pl_n = nt.nodes.new("ShaderNodeTexImage"); tx_pl_n.image = im_pl_n; tx_pl_n.location = (-1180, -680); nt.links.new(mp_pl.outputs["Vector"], tx_pl_n.inputs["Vector"])
    tx_a2_d = nt.nodes.new("ShaderNodeTexImage"); tx_a2_d.image = im_a2_d; tx_a2_d.location = (-1180, 180); nt.links.new(mp_a2.outputs["Vector"], tx_a2_d.inputs["Vector"])
    tx_a2_n = nt.nodes.new("ShaderNodeTexImage"); tx_a2_n.image = im_a2_n; tx_a2_n.location = (-1180, -960); nt.links.new(mp_a2.outputs["Vector"], tx_a2_n.inputs["Vector"])

    d_base = _new_rgba_mix(nt, "MIX", 0.42, tx_pl_d.outputs["Color"], tx_a2_d.outputs["Color"], (-820, 340), "IUAC_L6_RwyBase")
    hsv = nt.nodes.new("ShaderNodeHueSaturation"); hsv.inputs["Hue"].default_value = 0.495; hsv.inputs["Saturation"].default_value = 0.92; hsv.inputs["Value"].default_value = 0.46; hsv.location = (-640, 340)
    nt.links.new(d_base, hsv.inputs["Color"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.80, hsv.outputs["Color"], (1.10, 0.98, 0.82, 1.0), (-500, 340), "IUAC_L6_RwyWarm")

    # Visible meso-grit (survives aerial distance + OIDN denoising)
    vor_g = nt.nodes.new("ShaderNodeTexVoronoi"); vor_g.feature = "F1"; vor_g.inputs["Scale"].default_value = 24.0; vor_g.location = (-860, -1100); nt.links.new(geom.outputs["Position"], vor_g.inputs["Vector"])
    ns_g = nt.nodes.new("ShaderNodeTexNoise"); ns_g.inputs["Scale"].default_value = 18.0; ns_g.inputs["Detail"].default_value = 8.0; ns_g.inputs["Roughness"].default_value = 0.72; ns_g.location = (-860, -1280); nt.links.new(geom.outputs["Position"], ns_g.inputs["Vector"])
    g_comb = _new_val_mix(nt, 0.50, vor_g.outputs["Distance"], ns_g.outputs["Fac"], (-620, -1160), "IUAC_L6_RwyGrain")
    mr_spk = nt.nodes.new("ShaderNodeMapRange"); mr_spk.clamp = True; mr_spk.inputs["From Min"].default_value = 0.20; mr_spk.inputs["From Max"].default_value = 0.80; mr_spk.inputs["To Min"].default_value = 0.76; mr_spk.inputs["To Max"].default_value = 1.24; mr_spk.location = (-400, -1100); nt.links.new(g_comb, mr_spk.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.58, col_cur, mr_spk.outputs["Result"], (-360, 320), "IUAC_L6_RwySpeckle")

    rr = nt.nodes.new("ShaderNodeMapRange"); rr.clamp = True; rr.inputs["From Min"].default_value = 0.1; rr.inputs["From Max"].default_value = 0.9; rr.inputs["To Min"].default_value = 0.74; rr.inputs["To Max"].default_value = 0.94; rr.location = (-820, -260)
    nt.links.new(tx_pl_r.outputs["Color"], rr.inputs["Value"])
    rough_cur = rr.outputs["Result"]

    # World-space runway touchdown rubber / paving lanes / dusty shoulders
    sep = _make_world_mask_node(nt, geom.outputs["Position"], rwy_mask, RWY_BOUNDS, (-920, -80), "IUAC_L6_RwyMask")
    # Paving lanes (G): +-15%
    mr_pav = nt.nodes.new("ShaderNodeMapRange"); mr_pav.clamp = True; mr_pav.inputs["To Min"].default_value = 0.85; mr_pav.inputs["To Max"].default_value = 1.15; mr_pav.location = (-460, 120)
    nt.links.new(sep.outputs["Green"], mr_pav.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.72, col_cur, mr_pav.outputs["Result"], (-200, 300), "IUAC_L6_RwyPav")
    # Rubber touchdown & centerline tracks (R): multiply (0.26), roughness 0.48
    col_cur = _new_rgba_mix(nt, "MULTIPLY", sep.outputs["Red"], col_cur, (0.26, 0.25, 0.24, 1.0), (0, 300), "IUAC_L6_RwyRub")
    rough_cur = _new_val_mix(nt, sep.outputs["Red"], rough_cur, 0.48, (-340, -240), "IUAC_L6_RwyRubR")
    # Dusty shoulders (B)
    mr_sh = nt.nodes.new("ShaderNodeMapRange"); mr_sh.clamp = True; mr_sh.inputs["To Min"].default_value = 0.0; mr_sh.inputs["To Max"].default_value = 0.35; mr_sh.location = (-260, -80)
    nt.links.new(sep.outputs["Blue"], mr_sh.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MIX", mr_sh.outputs["Result"], col_cur, (0.17, 0.135, 0.095, 1.0), (240, 300), "IUAC_L6_RwySh")
    nt.links.new(col_cur, bsdf.inputs["Base Color"])
    nt.links.new(rough_cur, bsdf.inputs["Roughness"])

    # Normal + fine granular bump + sparse longitudinal tar seams + broad wave
    nm_mix = _new_rgba_mix(nt, "MIX", 0.50, tx_pl_n.outputs["Color"], tx_a2_n.outputs["Color"], (-820, -800), "IUAC_L6_RwyNMix")
    nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.inputs["Strength"].default_value = 0.95; nmap.location = (-580, -800)
    nt.links.new(nm_mix, nmap.inputs["Color"])
    b_g = nt.nodes.new("ShaderNodeBump"); b_g.inputs["Strength"].default_value = 0.34; b_g.inputs["Distance"].default_value = 0.005; b_g.location = (-340, -800)
    nt.links.new(g_comb, b_g.inputs["Height"]); nt.links.new(nmap.outputs["Normal"], b_g.inputs["Normal"])

    vor_c = nt.nodes.new("ShaderNodeTexVoronoi"); vor_c.feature = "DISTANCE_TO_EDGE"; vor_c.inputs["Scale"].default_value = 0.25; vor_c.location = (-860, -1460); nt.links.new(geom.outputs["Position"], vor_c.inputs["Vector"])
    mr_c = nt.nodes.new("ShaderNodeMapRange"); mr_c.clamp = True; mr_c.inputs["From Min"].default_value = 0.0; mr_c.inputs["From Max"].default_value = 0.020; mr_c.inputs["To Min"].default_value = 1.0; mr_c.inputs["To Max"].default_value = 0.0; mr_c.location = (-600, -1460); nt.links.new(vor_c.outputs["Distance"], mr_c.inputs["Value"])
    n_cp = nt.nodes.new("ShaderNodeTexNoise"); n_cp.inputs["Scale"].default_value = 0.04; n_cp.inputs["Detail"].default_value = 3.0; n_cp.location = (-860, -1660); nt.links.new(geom.outputs["Position"], n_cp.inputs["Vector"])
    mr_cp = nt.nodes.new("ShaderNodeMapRange"); mr_cp.clamp = True; mr_cp.inputs["From Min"].default_value = 0.58; mr_cp.inputs["From Max"].default_value = 0.72; mr_cp.inputs["To Min"].default_value = 0.0; mr_cp.inputs["To Max"].default_value = 1.0; mr_cp.location = (-600, -1660); nt.links.new(n_cp.outputs["Fac"], mr_cp.inputs["Value"])
    crk_r = nt.nodes.new("ShaderNodeMath"); crk_r.operation = "MULTIPLY"; crk_r.location = (-340, -1520); nt.links.new(mr_c.outputs["Result"], crk_r.inputs[0]); nt.links.new(mr_cp.outputs["Result"], crk_r.inputs[1])
    b_c = nt.nodes.new("ShaderNodeBump"); b_c.invert = True; b_c.inputs["Strength"].default_value = 0.26; b_c.inputs["Distance"].default_value = 0.007; b_c.location = (-100, -800)
    nt.links.new(crk_r.outputs["Value"], b_c.inputs["Height"]); nt.links.new(b_g.outputs["Normal"], b_c.inputs["Normal"])

    ns_w = nt.nodes.new("ShaderNodeTexNoise"); ns_w.inputs["Scale"].default_value = 0.08; ns_w.inputs["Detail"].default_value = 3.0; ns_w.location = (-580, -1860); nt.links.new(geom.outputs["Position"], ns_w.inputs["Vector"])
    b_w = nt.nodes.new("ShaderNodeBump"); b_w.inputs["Strength"].default_value = 0.12; b_w.inputs["Distance"].default_value = 0.030; b_w.location = (180, -800)
    nt.links.new(ns_w.outputs["Fac"], b_w.inputs["Height"]); nt.links.new(b_c.outputs["Normal"], b_w.inputs["Normal"])
    nt.links.new(b_w.outputs["Normal"], bsdf.inputs["Normal"])

    return "pit_lane+asphalt_02(0.55)+spec(0.20)+hsv(0.46)+warm_mul+meso_grit(24/18)+rwy_mask_2k(rubber0.26+lanes+shoulder)+sparse_cracks(0.26)"


def _build_apron_concrete(mat_name: str, rot_deg: float) -> str:
    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        return "MISSING"
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    im_cp_d = load_packed_image("concrete_pavement_03_diff_2k.jpg", None, True)
    im_cp_r = load_packed_image("concrete_pavement_03_rough_2k.jpg", None, False)
    im_cp_n = load_packed_image("concrete_pavement_03_nor_gl_2k.jpg", None, False)
    im_a2_d, _ = load_asphalt_02_map("diff", True)
    im_a2_n, _ = load_asphalt_02_map("nor_gl", False)

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1040, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (740, 0)
    set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.20)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry"); geom.location = (-1700, 0)
    mp_grid = nt.nodes.new("ShaderNodeMapping"); mp_grid.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(-rot_deg)); mp_grid.location = (-1420, 440)
    nt.links.new(geom.outputs["Position"], mp_grid.inputs["Vector"])

    # Slight wobble on joint coordinates so tar seams look aged, not laser-cut
    n_gw = nt.nodes.new("ShaderNodeTexNoise"); n_gw.inputs["Scale"].default_value = 0.25; n_gw.inputs["Detail"].default_value = 4.0; n_gw.location = (-1420, 680)
    nt.links.new(geom.outputs["Position"], n_gw.inputs["Vector"])
    v_gw = nt.nodes.new("ShaderNodeMix"); v_gw.data_type = "VECTOR"; v_gw.inputs[0].default_value = 0.025; v_gw.location = (-1260, 560)
    nt.links.new(mp_grid.outputs["Vector"], find_sock(v_gw, "A", "VECTOR", False))
    nt.links.new(n_gw.outputs["Color"], find_sock(v_gw, "B", "VECTOR", False))

    # 6.0 x 6.0 m expansion-joint concrete slab grid
    brk = nt.nodes.new("ShaderNodeTexBrick")
    brk.name = "IUAC_L6_ApronGrid"
    brk.offset = 0.0
    brk.inputs["Scale"].default_value = 1.0
    brk.inputs["Brick Width"].default_value = 6.0
    brk.inputs["Row Height"].default_value = 6.0
    brk.inputs["Mortar Size"].default_value = 0.085
    brk.inputs["Mortar Smooth"].default_value = 0.08
    brk.inputs["Color1"].default_value = (0.78, 0.76, 0.72, 1.0)
    brk.inputs["Color2"].default_value = (1.20, 1.15, 1.07, 1.0)
    brk.inputs["Mortar"].default_value = (0.015, 0.014, 0.013, 1.0)
    brk.location = (-1100, 520)
    nt.links.new(find_sock(v_gw, "Result", "VECTOR", True), brk.inputs["Vector"])

    mp_cp = nt.nodes.new("ShaderNodeMapping"); mp_cp.inputs["Scale"].default_value = (0.24, 0.24, 0.24); mp_cp.location = (-1420, 120)
    nt.links.new(geom.outputs["Position"], mp_cp.inputs["Vector"])
    mp_a2 = nt.nodes.new("ShaderNodeMapping"); mp_a2.inputs["Scale"].default_value = (0.60, 0.60, 0.60); mp_a2.location = (-1420, -160)
    nt.links.new(geom.outputs["Position"], mp_a2.inputs["Vector"])

    tx_cp_d = nt.nodes.new("ShaderNodeTexImage"); tx_cp_d.image = im_cp_d; tx_cp_d.location = (-1140, 160); nt.links.new(mp_cp.outputs["Vector"], tx_cp_d.inputs["Vector"])
    tx_cp_r = nt.nodes.new("ShaderNodeTexImage"); tx_cp_r.image = im_cp_r; tx_cp_r.location = (-1140, -320); nt.links.new(mp_cp.outputs["Vector"], tx_cp_r.inputs["Vector"])
    tx_cp_n = nt.nodes.new("ShaderNodeTexImage"); tx_cp_n.image = im_cp_n; tx_cp_n.location = (-1140, -760); nt.links.new(mp_cp.outputs["Vector"], tx_cp_n.inputs["Vector"])
    tx_a2_d = nt.nodes.new("ShaderNodeTexImage"); tx_a2_d.image = im_a2_d; tx_a2_d.location = (-1140, -80); nt.links.new(mp_a2.outputs["Vector"], tx_a2_d.inputs["Vector"])
    tx_a2_n = nt.nodes.new("ShaderNodeTexImage"); tx_a2_n.image = im_a2_n; tx_a2_n.location = (-1140, -1040); nt.links.new(mp_a2.outputs["Vector"], tx_a2_n.inputs["Vector"])

    c_tex = _new_rgba_mix(nt, "MIX", 0.40, tx_cp_d.outputs["Color"], tx_a2_d.outputs["Color"], (-820, 180), "IUAC_L6_ApronTex")
    # Warm ochre-grey weathered tone applied BEFORE joints so dark tar seams stay razor-crisp
    hsv = nt.nodes.new("ShaderNodeHueSaturation"); hsv.inputs["Hue"].default_value = 0.496; hsv.inputs["Saturation"].default_value = 1.05; hsv.inputs["Value"].default_value = 0.46; hsv.location = (-600, 180)
    nt.links.new(c_tex, hsv.inputs["Color"])
    c_warm = _new_rgba_mix(nt, "MIX", 0.24, hsv.outputs["Color"], (0.145, 0.122, 0.095, 1.0), (-400, 260), "IUAC_L6_ApronWarm")
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.95, c_warm, brk.outputs["Color"], (-200, 320), "IUAC_L6_ApronSlab")

    # Visible multi-scale grit (28/36) + meso mottling (5.5) surviving OIDN
    vor_g = nt.nodes.new("ShaderNodeTexVoronoi"); vor_g.feature = "F1"; vor_g.inputs["Scale"].default_value = 28.0; vor_g.location = (-1040, -1220); nt.links.new(geom.outputs["Position"], vor_g.inputs["Vector"])
    ns_g = nt.nodes.new("ShaderNodeTexNoise"); ns_g.inputs["Scale"].default_value = 36.0; ns_g.inputs["Detail"].default_value = 8.0; ns_g.inputs["Roughness"].default_value = 0.72; ns_g.location = (-1040, -1420); nt.links.new(geom.outputs["Position"], ns_g.inputs["Vector"])
    g_comb = _new_val_mix(nt, 0.50, vor_g.outputs["Distance"], ns_g.outputs["Fac"], (-800, -1300), "IUAC_L6_ApronGrain")
    ns_m = nt.nodes.new("ShaderNodeTexNoise"); ns_m.inputs["Scale"].default_value = 5.5; ns_m.inputs["Detail"].default_value = 8.0; ns_m.inputs["Roughness"].default_value = 0.70; ns_m.location = (-1040, -1620); nt.links.new(geom.outputs["Position"], ns_m.inputs["Vector"])
    gm_comb = _new_val_mix(nt, 0.50, g_comb, ns_m.outputs["Fac"], (-600, -1420), "IUAC_L6_ApronGritMeso")
    mr_spk = nt.nodes.new("ShaderNodeMapRange"); mr_spk.clamp = True; mr_spk.inputs["From Min"].default_value = 0.22; mr_spk.inputs["From Max"].default_value = 0.78; mr_spk.inputs["To Min"].default_value = 0.74; mr_spk.inputs["To Max"].default_value = 1.26; mr_spk.location = (-400, -1280); nt.links.new(gm_comb, mr_spk.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.65, col_cur, mr_spk.outputs["Result"], (-60, 320), "IUAC_L6_ApronSpeckle")

    # Longitudinal aircraft tire / jet-exhaust streaks (10:1 along apron axis)
    mp_str = nt.nodes.new("ShaderNodeMapping"); mp_str.inputs["Scale"].default_value = (0.35, 0.035, 0.1); mp_str.location = (-900, 740)
    nt.links.new(mp_grid.outputs["Vector"], mp_str.inputs["Vector"])
    ns_str = nt.nodes.new("ShaderNodeTexNoise"); ns_str.inputs["Scale"].default_value = 1.6; ns_str.inputs["Detail"].default_value = 6.0; ns_str.location = (-660, 740)
    nt.links.new(mp_str.outputs["Vector"], ns_str.inputs["Vector"])
    mr_str = nt.nodes.new("ShaderNodeMapRange"); mr_str.clamp = True; mr_str.inputs["From Min"].default_value = 0.42; mr_str.inputs["From Max"].default_value = 0.72; mr_str.inputs["To Min"].default_value = 0.0; mr_str.inputs["To Max"].default_value = 0.58; mr_str.location = (-420, 740)
    nt.links.new(ns_str.outputs["Fac"], mr_str.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", mr_str.outputs["Result"], col_cur, (0.28, 0.27, 0.26, 1.0), (100, 320), "IUAC_L6_ApronStreak")

    # Oil/fuel stand blotches
    ns_oil = nt.nodes.new("ShaderNodeTexNoise"); ns_oil.inputs["Scale"].default_value = 0.14; ns_oil.inputs["Detail"].default_value = 6.0; ns_oil.location = (-660, 960)
    nt.links.new(geom.outputs["Position"], ns_oil.inputs["Vector"])
    mr_oil = nt.nodes.new("ShaderNodeMapRange"); mr_oil.clamp = True; mr_oil.inputs["From Min"].default_value = 0.56; mr_oil.inputs["From Max"].default_value = 0.74; mr_oil.inputs["To Min"].default_value = 0.0; mr_oil.inputs["To Max"].default_value = 0.56; mr_oil.location = (-420, 960)
    nt.links.new(ns_oil.outputs["Fac"], mr_oil.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", mr_oil.outputs["Result"], col_cur, (0.34, 0.31, 0.28, 1.0), (280, 320), "IUAC_L6_ApronOil")

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.samples = 8; ao.inputs["Distance"].default_value = 2.0; ao.location = (220, 560)
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.42, col_cur, ao.outputs["Color"], (460, 320), "IUAC_L6_ApronAO")
    nt.links.new(col_cur, bsdf.inputs["Base Color"])

    rr = nt.nodes.new("ShaderNodeMapRange"); rr.clamp = True; rr.inputs["From Min"].default_value = 0.15; rr.inputs["From Max"].default_value = 0.9; rr.inputs["To Min"].default_value = 0.76; rr.inputs["To Max"].default_value = 0.95; rr.location = (-540, -300)
    nt.links.new(tx_cp_r.outputs["Color"], rr.inputs["Value"])
    r_oil = _new_val_mix(nt, mr_oil.outputs["Result"], rr.outputs["Result"], 0.44, (-180, -300), "IUAC_L6_ApronOilR")
    nt.links.new(r_oil, bsdf.inputs["Roughness"])

    # Tangent-safe bump stack: NormalMap(0.90) -> TexBump(a2_d) -> GrainBump -> JointBump(6.5cm tar seam)
    nm_mix = _new_rgba_mix(nt, "MIX", 0.40, tx_cp_n.outputs["Color"], tx_a2_n.outputs["Color"], (-820, -860), "IUAC_L6_ApronNMix")
    nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.inputs["Strength"].default_value = 0.90; nmap.location = (-580, -860)
    nt.links.new(nm_mix, nmap.inputs["Color"])
    b_tx = nt.nodes.new("ShaderNodeBump"); b_tx.name = "IUAC_L6_ApronTexBump"; b_tx.inputs["Strength"].default_value = 0.45; b_tx.inputs["Distance"].default_value = 0.008; b_tx.location = (-360, -860)
    nt.links.new(tx_a2_d.outputs["Color"], b_tx.inputs["Height"]); nt.links.new(nmap.outputs["Normal"], b_tx.inputs["Normal"])
    b_g = nt.nodes.new("ShaderNodeBump"); b_g.inputs["Strength"].default_value = 0.42; b_g.inputs["Distance"].default_value = 0.008; b_g.location = (-140, -860)
    nt.links.new(g_comb, b_g.inputs["Height"]); nt.links.new(b_tx.outputs["Normal"], b_g.inputs["Normal"])
    b_j = nt.nodes.new("ShaderNodeBump"); b_j.invert = True; b_j.inputs["Strength"].default_value = 0.70; b_j.inputs["Distance"].default_value = 0.018; b_j.location = (100, -860)
    nt.links.new(brk.outputs["Fac"], b_j.inputs["Height"]); nt.links.new(b_g.outputs["Normal"], b_j.inputs["Normal"])
    nt.links.new(b_j.outputs["Normal"], bsdf.inputs["Normal"])

    return f"6x6m_slabs_v4(rot={rot_deg}deg,mortar=0.085,smooth=0.08,wobble=0.025)+spec(0.20)+concrete_pavement_03(0.24)+asphalt_02(0.60,0.40)+hsv(0.46)+warm_pre_joints+grit_meso+joint_bump(0.70)"


def _cleanup_l6_splices(nt: bpy.types.NodeTree) -> None:
    for nm in ("IUAC_L6_Bump", "IUAC_L6_AO_Mul", "IUAC_L6_WearMix"):
        nd = nt.nodes.get(nm)
        if nd is None:
            continue
        if nd.type == "BUMP":
            in_s, out_s = nd.inputs["Normal"], nd.outputs["Normal"]
        elif nd.type == "MIX" and nd.data_type == "RGBA":
            in_s = find_sock(nd, "A", "RGBA", False)
            out_s = find_sock(nd, "Result", "RGBA", True)
        else:
            continue
        if in_s.is_linked:
            src = in_s.links[0].from_socket
            for lk in list(out_s.links):
                nt.links.new(src, lk.to_socket)
    for nd in list(nt.nodes):
        if nd.name.startswith("IUAC_L6_"):
            nt.nodes.remove(nd)


def _splice_marking_wear(mat_name: str, wear_max: float, bump_str: float) -> str:
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes:
        return "MISSING"
    assert mat_name not in LOCKED_MATERIALS
    nt = mat.node_tree
    _cleanup_l6_splices(nt)
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return "NO_BSDF"

    geom = nt.nodes.new("ShaderNodeNewGeometry"); geom.name = "IUAC_L6_Geom"; geom.location = (bsdf.location.x - 980, bsdf.location.y + 300)
    n1 = nt.nodes.new("ShaderNodeTexNoise"); n1.name = "IUAC_L6_WNoise1"; n1.inputs["Scale"].default_value = 1.8; n1.inputs["Detail"].default_value = 6.0; n1.location = (bsdf.location.x - 760, bsdf.location.y + 420)
    nt.links.new(geom.outputs["Position"], n1.inputs["Vector"])
    n2 = nt.nodes.new("ShaderNodeTexNoise"); n2.name = "IUAC_L6_WNoise2"; n2.inputs["Scale"].default_value = 16.0; n2.inputs["Detail"].default_value = 8.0; n2.location = (bsdf.location.x - 760, bsdf.location.y + 200)
    nt.links.new(geom.outputs["Position"], n2.inputs["Vector"])
    comb = _new_val_mix(nt, 0.45, n1.outputs["Fac"], n2.outputs["Fac"], (bsdf.location.x - 540, bsdf.location.y + 320), "IUAC_L6_WComb")
    mr = nt.nodes.new("ShaderNodeMapRange"); mr.name = "IUAC_L6_WMR"; mr.clamp = True
    mr.inputs["From Min"].default_value = 0.48; mr.inputs["From Max"].default_value = 0.72
    mr.inputs["To Min"].default_value = 0.0; mr.inputs["To Max"].default_value = wear_max
    mr.location = (bsdf.location.x - 340, bsdf.location.y + 320)
    nt.links.new(comb, mr.inputs["Value"])

    # Chipped paint exposing dark warm gritty asphalt
    mx = nt.nodes.new("ShaderNodeMix"); mx.name = "IUAC_L6_WearMix"; mx.data_type = "RGBA"; mx.blend_type = "MIX"; mx.clamp_factor = True
    mx.location = (bsdf.location.x - 160, bsdf.location.y + 220)
    nt.links.new(mr.outputs["Result"], mx.inputs[0])
    a_in = find_sock(mx, "A", "RGBA", False)
    b_in = find_sock(mx, "B", "RGBA", False)
    b_in.default_value = (0.055, 0.048, 0.042, 1.0)
    if bsdf.inputs["Base Color"].is_linked:
        nt.links.new(bsdf.inputs["Base Color"].links[0].from_socket, a_in)
    else:
        a_in.default_value = tuple(bsdf.inputs["Base Color"].default_value)
    nt.links.new(find_sock(mx, "Result", "RGBA", True), bsdf.inputs["Base Color"])

    # Visible granular asphalt bump under paint
    ng = nt.nodes.new("ShaderNodeTexNoise"); ng.name = "IUAC_L6_GNoise"; ng.inputs["Scale"].default_value = 32.0; ng.inputs["Detail"].default_value = 8.0; ng.inputs["Roughness"].default_value = 0.72
    ng.location = (bsdf.location.x - 420, bsdf.location.y - 260)
    nt.links.new(geom.outputs["Position"], ng.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump"); bp.name = "IUAC_L6_Bump"; bp.inputs["Strength"].default_value = bump_str; bp.inputs["Distance"].default_value = 0.005
    bp.location = (bsdf.location.x - 180, bsdf.location.y - 240)
    nt.links.new(ng.outputs["Fac"], bp.inputs["Height"])
    if bsdf.inputs["Normal"].is_linked:
        nt.links.new(bsdf.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return f"chipped_wear(max={wear_max})+grain_bump({bump_str},32)"


def _build_ground_road_marking(mat_name: str, park_mask: bpy.types.Image | None, is_yellow: bool) -> str:
    """Alpha-chipped, tire-worn flat ground paint over 4K asphalt_02 with zero drop shadow & suppressed vertical box edges."""
    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        return "MISSING"
    assert mat_name not in LOCKED_MATERIALS
    mat.use_nodes = True
    mat.blend_method = "BLEND"
    nt = mat.node_tree
    nt.nodes.clear()

    im_a2_d, res_d = load_asphalt_02_map("diff", True)
    im_a2_n, _ = load_asphalt_02_map("nor_gl", False)
    im_a2_dp, _ = load_asphalt_02_map("disp", False)

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1380, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (740, 120)
    set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.18 if is_yellow else 0.16)
    transp = nt.nodes.new("ShaderNodeBsdfTransparent"); transp.location = (740, -180)

    geom = nt.nodes.new("ShaderNodeNewGeometry"); geom.location = (-1680, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.38, 0.38, 0.38)
    mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(23.0))
    mp.location = (-1420, 160)
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

    tx_a2_d = nt.nodes.new("ShaderNodeTexImage"); tx_a2_d.image = im_a2_d; tx_a2_d.projection = "BOX"; tx_a2_d.projection_blend = 0.18; tx_a2_d.location = (-1180, 260)
    nt.links.new(mp.outputs["Vector"], tx_a2_d.inputs["Vector"])
    tx_a2_n = nt.nodes.new("ShaderNodeTexImage"); tx_a2_n.image = im_a2_n; tx_a2_n.projection = "BOX"; tx_a2_n.projection_blend = 0.18; tx_a2_n.location = (-1180, -680)
    nt.links.new(mp.outputs["Vector"], tx_a2_n.inputs["Vector"])
    tx_a2_dp = nt.nodes.new("ShaderNodeTexImage"); tx_a2_dp.image = im_a2_dp; tx_a2_dp.projection = "BOX"; tx_a2_dp.projection_blend = 0.18; tx_a2_dp.location = (-1180, -40)
    nt.links.new(mp.outputs["Vector"], tx_a2_dp.inputs["Vector"])
    bw = nt.nodes.new("ShaderNodeRGBToBW"); bw.location = (-900, 260)
    nt.links.new(tx_a2_d.outputs["Color"], bw.inputs["Color"])

    # Dusty weathered paint base color
    ns_col = nt.nodes.new("ShaderNodeTexNoise")
    ns_col.inputs["Scale"].default_value = 0.85
    ns_col.inputs["Detail"].default_value = 6.0
    ns_col.inputs["Roughness"].default_value = 0.65
    ns_col.location = (-1180, 580)
    nt.links.new(geom.outputs["Position"], ns_col.inputs["Vector"])
    if is_yellow:
        c_lo, c_hi = (0.68, 0.48, 0.04, 1.0), (0.88, 0.62, 0.06, 1.0)
        r_lo, r_hi = 0.76, 0.92
    else:
        c_lo, c_hi = (0.64, 0.62, 0.58, 1.0), (0.86, 0.84, 0.79, 1.0)
        r_lo, r_hi = 0.80, 0.95
    col_cur = _new_rgba_mix(nt, "MIX", ns_col.outputs["Fac"], c_lo, c_hi, (-820, 560), "IUAC_L6_PaintTone")

    mr_a2m = nt.nodes.new("ShaderNodeMapRange"); mr_a2m.clamp = True
    mr_a2m.inputs["From Min"].default_value = 0.03; mr_a2m.inputs["From Max"].default_value = 0.25
    mr_a2m.inputs["To Min"].default_value = 0.72; mr_a2m.inputs["To Max"].default_value = 1.08
    mr_a2m.location = (-660, 280)
    nt.links.new(bw.outputs["Val"], mr_a2m.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.78, col_cur, mr_a2m.outputs["Result"], (-500, 540), "IUAC_L6_PaintGritMul")

    sep = None
    if park_mask is not None and not is_yellow:
        sep = _make_world_mask_node(nt, geom.outputs["Position"], park_mask, PARK_BOUNDS, (-1040, -100), "IUAC_L6_MarkMask")
        # Dark tire scuffing along mask R
        r_fac = nt.nodes.new("ShaderNodeMath"); r_fac.operation = "MULTIPLY"; r_fac.use_clamp = True
        r_fac.inputs[1].default_value = 0.72; r_fac.location = (-560, 40)
        nt.links.new(sep.outputs["Red"], r_fac.inputs[0])
        col_cur = _new_rgba_mix(nt, "MULTIPLY", r_fac.outputs["Value"], col_cur, (0.24, 0.23, 0.21, 1.0), (-300, 540), "IUAC_L6_MarkTireMul")
        # Sandy curb dust along mask B
        b_fac = nt.nodes.new("ShaderNodeMath"); b_fac.operation = "MULTIPLY"; b_fac.use_clamp = True
        b_fac.inputs[1].default_value = 0.48; b_fac.location = (-560, -120)
        nt.links.new(sep.outputs["Blue"], b_fac.inputs[0])
        col_cur = _new_rgba_mix(nt, "MIX", b_fac.outputs["Value"], col_cur, (0.23, 0.20, 0.16, 1.0), (-120, 540), "IUAC_L6_MarkDustMix")

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.samples = 8; ao.inputs["Distance"].default_value = 0.45; ao.location = (-120, 740)
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.28, col_cur, ao.outputs["Color"], (140, 540), "IUAC_L6_MarkAOMul")
    nt.links.new(col_cur, bsdf.inputs["Base Color"])

    rr = nt.nodes.new("ShaderNodeMapRange"); rr.clamp = True
    rr.inputs["From Min"].default_value = 0.03; rr.inputs["From Max"].default_value = 0.24
    rr.inputs["To Min"].default_value = r_hi; rr.inputs["To Max"].default_value = r_lo
    rr.location = (220, 260)
    nt.links.new(bw.outputs["Val"], rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], bsdf.inputs["Roughness"])

    # Multi-scale chipped paint + real 4K asphalt_02_disp stone breakthrough
    ns_f1 = nt.nodes.new("ShaderNodeTexNoise"); ns_f1.inputs["Scale"].default_value = 2.0; ns_f1.inputs["Detail"].default_value = 7.0; ns_f1.inputs["Roughness"].default_value = 0.72
    ns_f1.location = (-1180, -340); nt.links.new(geom.outputs["Position"], ns_f1.inputs["Vector"])
    ns_f2 = nt.nodes.new("ShaderNodeTexNoise"); ns_f2.inputs["Scale"].default_value = 15.0; ns_f2.inputs["Detail"].default_value = 8.0; ns_f2.inputs["Roughness"].default_value = 0.76
    ns_f2.location = (-1180, -520); nt.links.new(geom.outputs["Position"], ns_f2.inputs["Vector"])
    flake_mix = _new_val_mix(nt, 0.45, ns_f1.outputs["Fac"], ns_f2.outputs["Fac"], (-860, -380), "IUAC_L6_FlakeMix")

    ns_chip = nt.nodes.new("ShaderNodeTexNoise"); ns_chip.inputs["Scale"].default_value = 30.0; ns_chip.inputs["Detail"].default_value = 10.0; ns_chip.inputs["Roughness"].default_value = 0.80
    ns_chip.location = (-1180, -940); nt.links.new(geom.outputs["Position"], ns_chip.inputs["Vector"])
    # 4K displacement stone tips poking through worn paint
    mr_bt = nt.nodes.new("ShaderNodeMapRange"); mr_bt.clamp = True
    mr_bt.inputs["From Min"].default_value = 0.26; mr_bt.inputs["From Max"].default_value = 0.68
    mr_bt.inputs["To Min"].default_value = 0.32; mr_bt.inputs["To Max"].default_value = 1.00
    mr_bt.location = (-660, -240); nt.links.new(tx_a2_dp.outputs["Color"], mr_bt.inputs["Value"])
    bt_mix = _new_val_mix(nt, 0.42, flake_mix, ns_chip.outputs["Fac"], (-480, -380), "IUAC_L6_FlakeChipMix")
    cov_base = nt.nodes.new("ShaderNodeMath"); cov_base.operation = "MULTIPLY"; cov_base.use_clamp = True
    cov_base.location = (-280, -340)
    nt.links.new(bt_mix, cov_base.inputs[0]); nt.links.new(mr_bt.outputs["Result"], cov_base.inputs[1])

    # ~20-28% ragged chipped edges & 4K stones poking through (legible crosswalk & stall lines!)
    mr_cov = nt.nodes.new("ShaderNodeMapRange"); mr_cov.clamp = True
    mr_cov.inputs["From Min"].default_value = 0.21 if is_yellow else 0.22
    mr_cov.inputs["From Max"].default_value = 0.43 if is_yellow else 0.44
    mr_cov.inputs["To Min"].default_value = 0.0
    mr_cov.inputs["To Max"].default_value = 0.95
    mr_cov.location = (-80, -340)
    nt.links.new(cov_base.outputs["Value"], mr_cov.inputs["Value"])
    op_cur = mr_cov.outputs["Result"]

    # Tire-lane erosion across crosswalk & parking markings
    if not is_yellow:
        mp_lane = nt.nodes.new("ShaderNodeMapping")
        mp_lane.inputs["Scale"].default_value = (1.20, 0.30, 0.5)
        mp_lane.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(-12.0))
        mp_lane.location = (-1180, -1140)
        nt.links.new(geom.outputs["Position"], mp_lane.inputs["Vector"])
        ns_lane = nt.nodes.new("ShaderNodeTexNoise"); ns_lane.inputs["Scale"].default_value = 1.4; ns_lane.inputs["Detail"].default_value = 6.0; ns_lane.inputs["Roughness"].default_value = 0.68
        ns_lane.location = (-960, -1140); nt.links.new(mp_lane.outputs["Vector"], ns_lane.inputs["Vector"])
        mr_lane = nt.nodes.new("ShaderNodeMapRange"); mr_lane.clamp = True
        mr_lane.inputs["From Min"].default_value = 0.46; mr_lane.inputs["From Max"].default_value = 0.72
        mr_lane.inputs["To Min"].default_value = 0.0; mr_lane.inputs["To Max"].default_value = 0.38
        mr_lane.location = (-740, -1140); nt.links.new(ns_lane.outputs["Fac"], mr_lane.inputs["Value"])
        if sep is not None:
            g_half = nt.nodes.new("ShaderNodeMath"); g_half.operation = "MULTIPLY"; g_half.inputs[1].default_value = 0.5; g_half.location = (-740, -940)
            nt.links.new(sep.outputs["Green"], g_half.inputs[0])
            rg_sum = nt.nodes.new("ShaderNodeMath"); rg_sum.operation = "ADD"; rg_sum.use_clamp = True; rg_sum.location = (-560, -940)
            nt.links.new(sep.outputs["Red"], rg_sum.inputs[0]); nt.links.new(g_half.outputs["Value"], rg_sum.inputs[1])
            rg_scaled = nt.nodes.new("ShaderNodeMath"); rg_scaled.operation = "MULTIPLY"; rg_scaled.use_clamp = True; rg_scaled.inputs[1].default_value = 0.40; rg_scaled.location = (-380, -940)
            nt.links.new(rg_sum.outputs["Value"], rg_scaled.inputs[0])
            wear_sub = nt.nodes.new("ShaderNodeMath"); wear_sub.operation = "MAXIMUM"; wear_sub.use_clamp = True; wear_sub.location = (-180, -1040)
            nt.links.new(mr_lane.outputs["Result"], wear_sub.inputs[0]); nt.links.new(rg_scaled.outputs["Value"], wear_sub.inputs[1])
            wear_src = wear_sub.outputs["Value"]
        else:
            wear_src = mr_lane.outputs["Result"]
        op_sub = nt.nodes.new("ShaderNodeMath"); op_sub.operation = "SUBTRACT"; op_sub.use_clamp = True; op_sub.location = (120, -340)
        nt.links.new(op_cur, op_sub.inputs[0]); nt.links.new(wear_src, op_sub.inputs[1])
        op_cur = op_sub.outputs["Value"]

    # Hide 11 mm vertical side walls of BAER_Paso_Cebra_* boxes cleanly
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ"); sep_n.location = (120, -540)
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])
    mr_nz = nt.nodes.new("ShaderNodeMapRange"); mr_nz.clamp = True
    mr_nz.inputs["From Min"].default_value = 0.40; mr_nz.inputs["From Max"].default_value = 0.60
    mr_nz.inputs["To Min"].default_value = 0.0; mr_nz.inputs["To Max"].default_value = 1.0
    mr_nz.location = (300, -540)
    nt.links.new(sep_n.outputs["Z"], mr_nz.inputs["Value"])
    op_final = nt.nodes.new("ShaderNodeMath"); op_final.operation = "MULTIPLY"; op_final.use_clamp = True; op_final.location = (500, -340)
    nt.links.new(op_cur, op_final.inputs[0]); nt.links.new(mr_nz.outputs["Result"], op_final.inputs[1])

    # Relief: 4K asphalt normal -> 4K disp bump -> paint edge step
    nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.inputs["Strength"].default_value = 1.00; nmap.location = (-820, -680)
    nt.links.new(tx_a2_n.outputs["Color"], nmap.inputs["Color"])
    b_dp = nt.nodes.new("ShaderNodeBump"); b_dp.inputs["Strength"].default_value = 0.65; b_dp.inputs["Distance"].default_value = 0.010; b_dp.location = (-340, -680)
    nt.links.new(tx_a2_dp.outputs["Color"], b_dp.inputs["Height"]); nt.links.new(nmap.outputs["Normal"], b_dp.inputs["Normal"])
    b_e = nt.nodes.new("ShaderNodeBump"); b_e.inputs["Strength"].default_value = 0.28; b_e.inputs["Distance"].default_value = 0.002; b_e.location = (220, -140)
    nt.links.new(op_final.outputs["Value"], b_e.inputs["Height"]); nt.links.new(b_dp.outputs["Normal"], b_e.inputs["Normal"])
    nt.links.new(b_e.outputs["Normal"], bsdf.inputs["Normal"])

    # Zero floating drop shadow: Transparent on Is Shadow Ray, alpha-chipped for camera/bounce rays
    mx_vis = nt.nodes.new("ShaderNodeMixShader"); mx_vis.location = (980, 40)
    nt.links.new(op_final.outputs["Value"], mx_vis.inputs[0])
    nt.links.new(transp.outputs["BSDF"], mx_vis.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mx_vis.inputs[2])

    lp = nt.nodes.new("ShaderNodeLightPath"); lp.location = (940, 260)
    mx_shd = nt.nodes.new("ShaderNodeMixShader"); mx_shd.location = (1180, 40)
    nt.links.new(lp.outputs["Is Shadow Ray"], mx_shd.inputs[0])
    nt.links.new(mx_vis.outputs["Shader"], mx_shd.inputs[1])
    nt.links.new(transp.outputs["BSDF"], mx_shd.inputs[2])
    nt.links.new(mx_shd.outputs["Shader"], out.inputs["Surface"])

    return f"alpha_chipped_ground_paint_v6_{res_d}(yellow={is_yellow},disp_bt,scale=0.38,zero_shadow,nz_gate,mask={park_mask is not None})"


def _build_yellow_curb_and_planter(mat_name: str) -> str:
    """L6 v6: Sun-baked golden traffic yellow concrete with organic grime blotches & chipped grey patches (zero vertical stripes!)."""
    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        return "MISSING"
    assert mat_name not in LOCKED_MATERIALS
    mat.use_nodes = True
    mat.blend_method = "OPAQUE"
    nt = mat.node_tree
    nt.nodes.clear()

    im_ao = load_packed_image("painted_concrete_ao_2k.jpg.001", PBR_DIR / "painted_concrete" / "painted_concrete_ao_2k.jpg", False)
    im_rg = load_packed_image("painted_concrete_rough_2k.jpg.001", PBR_DIR / "painted_concrete" / "painted_concrete_rough_2k.jpg", False)
    im_nm = load_packed_image("painted_concrete_nor_gl_2k.jpg", PBR_DIR / "painted_concrete" / "painted_concrete_nor_gl_2k.jpg", False)

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1380, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (1080, 0)
    set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.22)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry"); geom.location = (-1680, 0)
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.1, 1.1, 1.1); mp.location = (-1420, -260)
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

    tx_ao = nt.nodes.new("ShaderNodeTexImage"); tx_ao.image = im_ao; tx_ao.projection = "BOX"; tx_ao.projection_blend = 0.25; tx_ao.location = (-1180, -80); nt.links.new(mp.outputs["Vector"], tx_ao.inputs["Vector"])
    tx_rg = nt.nodes.new("ShaderNodeTexImage"); tx_rg.image = im_rg; tx_rg.projection = "BOX"; tx_rg.projection_blend = 0.25; tx_rg.location = (-1180, -340); nt.links.new(mp.outputs["Vector"], tx_rg.inputs["Vector"])
    tx_nm = nt.nodes.new("ShaderNodeTexImage"); tx_nm.image = im_nm; tx_nm.projection = "BOX"; tx_nm.projection_blend = 0.25; tx_nm.location = (-1180, -640); nt.links.new(mp.outputs["Vector"], tx_nm.inputs["Vector"])

    # Sun-baked golden traffic yellow (no mustard-olive dullness, no Pointiness washout!)
    ns_y = nt.nodes.new("ShaderNodeTexNoise"); ns_y.inputs["Scale"].default_value = 0.85; ns_y.inputs["Detail"].default_value = 6.0; ns_y.inputs["Roughness"].default_value = 0.62
    ns_y.location = (-1180, 520); nt.links.new(geom.outputs["Position"], ns_y.inputs["Vector"])
    col_cur = _new_rgba_mix(nt, "MIX", ns_y.outputs["Fac"], (0.72, 0.50, 0.05, 1.0), (0.92, 0.65, 0.08, 1.0), (-820, 520), "IUAC_L6_YellowBase")

    mr_ao = nt.nodes.new("ShaderNodeMapRange"); mr_ao.clamp = True
    mr_ao.inputs["From Min"].default_value = 0.15; mr_ao.inputs["From Max"].default_value = 0.95
    mr_ao.inputs["To Min"].default_value = 0.86; mr_ao.inputs["To Max"].default_value = 1.04
    mr_ao.location = (-860, -80); nt.links.new(tx_ao.outputs["Color"], mr_ao.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.85, col_cur, mr_ao.outputs["Result"], (-620, 520), "IUAC_L6_YellowAO")

    rr = nt.nodes.new("ShaderNodeMapRange"); rr.clamp = True
    rr.inputs["From Min"].default_value = 0.10; rr.inputs["From Max"].default_value = 0.90
    rr.inputs["To Min"].default_value = 0.62; rr.inputs["To Max"].default_value = 0.86
    rr.location = (-860, -340); nt.links.new(tx_rg.outputs["Color"], rr.inputs["Value"])
    rough_cur = rr.outputs["Result"]

    # Organic domain-warped irregular concrete grime blotches (NO repeating vertical stripes!)
    ns_gw = nt.nodes.new("ShaderNodeTexNoise"); ns_gw.inputs["Scale"].default_value = 2.4; ns_gw.inputs["Detail"].default_value = 5.0; ns_gw.location = (-1420, 820)
    nt.links.new(geom.outputs["Position"], ns_gw.inputs["Vector"])
    v_gw = nt.nodes.new("ShaderNodeMix"); v_gw.data_type = "VECTOR"; v_gw.inputs[0].default_value = 0.35; v_gw.location = (-1220, 820)
    nt.links.new(geom.outputs["Position"], find_sock(v_gw, "A", "VECTOR", False))
    nt.links.new(ns_gw.outputs["Color"], find_sock(v_gw, "B", "VECTOR", False))

    ns_gr = nt.nodes.new("ShaderNodeTexNoise"); ns_gr.inputs["Scale"].default_value = 1.1; ns_gr.inputs["Detail"].default_value = 7.0; ns_gr.inputs["Roughness"].default_value = 0.70; ns_gr.location = (-1020, 820)
    nt.links.new(find_sock(v_gw, "Result", "VECTOR", True), ns_gr.inputs["Vector"])
    mr_gr = nt.nodes.new("ShaderNodeMapRange"); mr_gr.clamp = True; mr_gr.inputs["From Min"].default_value = 0.50; mr_gr.inputs["From Max"].default_value = 0.72; mr_gr.location = (-820, 820)
    nt.links.new(ns_gr.outputs["Fac"], mr_gr.inputs["Value"])

    ns_gp = nt.nodes.new("ShaderNodeTexNoise"); ns_gp.inputs["Scale"].default_value = 0.55; ns_gp.inputs["Detail"].default_value = 3.0; ns_gp.location = (-1020, 1020)
    nt.links.new(geom.outputs["Position"], ns_gp.inputs["Vector"])
    mr_gp = nt.nodes.new("ShaderNodeMapRange"); mr_gp.clamp = True; mr_gp.inputs["From Min"].default_value = 0.42; mr_gp.inputs["From Max"].default_value = 0.66; mr_gp.location = (-820, 1020)
    nt.links.new(ns_gp.outputs["Fac"], mr_gp.inputs["Value"])

    gr_mask = nt.nodes.new("ShaderNodeMath"); gr_mask.operation = "MULTIPLY"; gr_mask.use_clamp = True; gr_mask.location = (-580, 860)
    nt.links.new(mr_gr.outputs["Result"], gr_mask.inputs[0]); nt.links.new(mr_gp.outputs["Result"], gr_mask.inputs[1])
    gr_fac = nt.nodes.new("ShaderNodeMath"); gr_fac.operation = "MULTIPLY"; gr_fac.use_clamp = True; gr_fac.inputs[1].default_value = 0.62; gr_fac.location = (-380, 860)
    nt.links.new(gr_mask.outputs["Value"], gr_fac.inputs[0])
    col_cur = _new_rgba_mix(nt, "MIX", gr_fac.outputs["Value"], col_cur, (0.17, 0.13, 0.08, 1.0), (-220, 520), "IUAC_L6_YellowGrime")
    rough_cur = _new_val_mix(nt, gr_mask.outputs["Value"], rough_cur, 0.94, (-380, -340), "IUAC_L6_YellowGrimeR")

    # Chipped concrete patches exposing light weathered grey concrete (~18-25%; weighted toward top & lower curb faces, NO Pointiness!)
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ"); sep_n.location = (-1380, 260); nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])
    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ"); sep_p.location = (-1380, 1260); nt.links.new(geom.outputs["Position"], sep_p.inputs["Vector"])

    mr_top_w = nt.nodes.new("ShaderNodeMapRange"); mr_top_w.clamp = True; mr_top_w.inputs["From Min"].default_value = 0.60; mr_top_w.inputs["From Max"].default_value = 0.85; mr_top_w.inputs["To Min"].default_value = 0.0; mr_top_w.inputs["To Max"].default_value = 0.06; mr_top_w.location = (-1140, 260); nt.links.new(sep_n.outputs["Z"], mr_top_w.inputs["Value"])
    mr_low_w = nt.nodes.new("ShaderNodeMapRange"); mr_low_w.clamp = True; mr_low_w.inputs["From Min"].default_value = 0.00; mr_low_w.inputs["From Max"].default_value = 0.16; mr_low_w.inputs["To Min"].default_value = 0.05; mr_low_w.inputs["To Max"].default_value = 0.0; mr_low_w.location = (-1140, 1260); nt.links.new(sep_p.outputs["Z"], mr_low_w.inputs["Value"])
    w_bias = nt.nodes.new("ShaderNodeMath"); w_bias.operation = "MAXIMUM"; w_bias.location = (-920, 1260); nt.links.new(mr_top_w.outputs["Result"], w_bias.inputs[0]); nt.links.new(mr_low_w.outputs["Result"], w_bias.inputs[1])

    ns_c1 = nt.nodes.new("ShaderNodeTexNoise"); ns_c1.inputs["Scale"].default_value = 2.8; ns_c1.inputs["Detail"].default_value = 9.0; ns_c1.inputs["Roughness"].default_value = 0.76; ns_c1.location = (-1180, 1460); nt.links.new(geom.outputs["Position"], ns_c1.inputs["Vector"])
    ns_c2 = nt.nodes.new("ShaderNodeTexNoise"); ns_c2.inputs["Scale"].default_value = 14.0; ns_c2.inputs["Detail"].default_value = 8.0; ns_c2.inputs["Roughness"].default_value = 0.74; ns_c2.location = (-1180, 1660); nt.links.new(geom.outputs["Position"], ns_c2.inputs["Vector"])
    c_avg = _new_val_mix(nt, 0.50, ns_c1.outputs["Fac"], ns_c2.outputs["Fac"], (-900, 1520), "IUAC_L6_ChipAvg")
    c_wt = nt.nodes.new("ShaderNodeMath"); c_wt.operation = "ADD"; c_wt.location = (-740, 1440); nt.links.new(c_avg, c_wt.inputs[0]); nt.links.new(w_bias.outputs["Value"], c_wt.inputs[1])
    chip_mask = nt.nodes.new("ShaderNodeMapRange"); chip_mask.clamp = True; chip_mask.inputs["From Min"].default_value = 0.52; chip_mask.inputs["From Max"].default_value = 0.60; chip_mask.location = (-560, 1440); nt.links.new(c_wt.outputs["Value"], chip_mask.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MIX", chip_mask.outputs["Result"], col_cur, (0.42, 0.40, 0.36, 1.0), (20, 520), "IUAC_L6_YellowChip")
    rough_cur = _new_val_mix(nt, chip_mask.outputs["Result"], rough_cur, 0.95, (-140, -340), "IUAC_L6_YellowChipR")

    # Lower-curb black rubber tire scuffs (Z < 0.14 m, max 0.72)
    mr_z = nt.nodes.new("ShaderNodeMapRange"); mr_z.clamp = True; mr_z.inputs["From Min"].default_value = 0.00; mr_z.inputs["From Max"].default_value = 0.14; mr_z.inputs["To Min"].default_value = 1.0; mr_z.inputs["To Max"].default_value = 0.0; mr_z.location = (-920, 1120); nt.links.new(sep_p.outputs["Z"], mr_z.inputs["Value"])
    ns_ts = nt.nodes.new("ShaderNodeTexNoise"); ns_ts.inputs["Scale"].default_value = 2.4; ns_ts.inputs["Detail"].default_value = 7.0; ns_ts.location = (-1180, 1860); nt.links.new(geom.outputs["Position"], ns_ts.inputs["Vector"])
    mr_ts = nt.nodes.new("ShaderNodeMapRange"); mr_ts.clamp = True; mr_ts.inputs["From Min"].default_value = 0.52; mr_ts.inputs["From Max"].default_value = 0.74; mr_ts.inputs["To Min"].default_value = 0.0; mr_ts.inputs["To Max"].default_value = 0.78; mr_ts.location = (-920, 1860); nt.links.new(ns_ts.outputs["Fac"], mr_ts.inputs["Value"])
    tire_m = nt.nodes.new("ShaderNodeMath"); tire_m.operation = "MULTIPLY"; tire_m.use_clamp = True; tire_m.location = (-660, 1120); nt.links.new(mr_z.outputs["Result"], tire_m.inputs[0]); nt.links.new(mr_ts.outputs["Result"], tire_m.inputs[1])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", tire_m.outputs["Value"], col_cur, (0.18, 0.17, 0.16, 1.0), (240, 520), "IUAC_L6_YellowTire")

    # Warm ground-splash dust near base (Z < 0.22 m, max 0.30)
    mr_dz = nt.nodes.new("ShaderNodeMapRange"); mr_dz.clamp = True; mr_dz.inputs["From Min"].default_value = 0.02; mr_dz.inputs["From Max"].default_value = 0.22; mr_dz.inputs["To Min"].default_value = 0.30; mr_dz.inputs["To Max"].default_value = 0.0; mr_dz.location = (220, 760); nt.links.new(sep_p.outputs["Z"], mr_dz.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MIX", mr_dz.outputs["Result"], col_cur, (0.26, 0.23, 0.18, 1.0), (460, 520), "IUAC_L6_YellowSplash")

    # Tight contact AO (Distance=0.38, fac=0.48)
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.samples = 8; ao.inputs["Distance"].default_value = 0.38; ao.location = (460, 760)
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.48, col_cur, ao.outputs["Color"], (720, 520), "IUAC_L6_YellowAOFinal")
    nt.links.new(col_cur, bsdf.inputs["Base Color"])
    nt.links.new(rough_cur, bsdf.inputs["Roughness"])

    # Relief: NormalMap(0.72) -> ChipStepBump(invert, 0.45/0.004) -> GrainBump(36, 0.30) -> Bevel(0.012)
    nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.inputs["Strength"].default_value = 0.72; nmap.location = (-860, -640); nt.links.new(tx_nm.outputs["Color"], nmap.inputs["Color"])
    b_chip = nt.nodes.new("ShaderNodeBump"); b_chip.invert = True; b_chip.inputs["Strength"].default_value = 0.45; b_chip.inputs["Distance"].default_value = 0.004; b_chip.location = (-580, -640); nt.links.new(chip_mask.outputs["Result"], b_chip.inputs["Height"]); nt.links.new(nmap.outputs["Normal"], b_chip.inputs["Normal"])
    ns_g = nt.nodes.new("ShaderNodeTexNoise"); ns_g.inputs["Scale"].default_value = 36.0; ns_g.inputs["Detail"].default_value = 8.0; ns_g.location = (-580, -880); nt.links.new(geom.outputs["Position"], ns_g.inputs["Vector"])
    b_g = nt.nodes.new("ShaderNodeBump"); b_g.inputs["Strength"].default_value = 0.30; b_g.inputs["Distance"].default_value = 0.004; b_g.location = (-320, -640); nt.links.new(ns_g.outputs["Fac"], b_g.inputs["Height"]); nt.links.new(b_chip.outputs["Normal"], b_g.inputs["Normal"])
    bev = nt.nodes.new("ShaderNodeBevel"); bev.samples = 4; bev.inputs["Radius"].default_value = 0.012; bev.location = (760, -280); nt.links.new(b_g.outputs["Normal"], bev.inputs["Normal"])
    nt.links.new(bev.outputs["Normal"], bsdf.inputs["Normal"])

    return "yellow_curb_v6(box_proj,no_vert_bars,warped_grime,golden_0.76_0.94,light_grey_chips_0.45,tire_0.72,ao=0.38/0.48,bevel=0.012)"


def _build_wheel_stop_concrete(mat_name: str) -> str:
    """Dusty sun-baked light concrete with rubber bumper scuffs & tight AO."""
    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        return "MISSING"
    assert mat_name not in LOCKED_MATERIALS
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    im_d = load_packed_image("concrete_pavers_diff_2k.jpg.001", PBR_DIR / "concrete_pavers" / "concrete_pavers_diff_2k.jpg", True)
    im_a = load_packed_image("concrete_pavers_ao_2k.jpg", PBR_DIR / "concrete_pavers" / "concrete_pavers_ao_2k.jpg", False)
    im_r = load_packed_image("concrete_pavers_rough_2k.jpg.001", PBR_DIR / "concrete_pavers" / "concrete_pavers_rough_2k.jpg", False)
    im_n = load_packed_image("concrete_pavers_nor_gl_2k.jpg", PBR_DIR / "concrete_pavers" / "concrete_pavers_nor_gl_2k.jpg", False)

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (960, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (660, 0)
    set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.22)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry"); geom.location = (-1320, 0)
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.85, 0.85, 0.85); mp.location = (-1080, 0)
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

    tx_d = nt.nodes.new("ShaderNodeTexImage"); tx_d.image = im_d; tx_d.projection = "BOX"; tx_d.projection_blend = 0.25; tx_d.location = (-840, 320); nt.links.new(mp.outputs["Vector"], tx_d.inputs["Vector"])
    tx_a = nt.nodes.new("ShaderNodeTexImage"); tx_a.image = im_a; tx_a.projection = "BOX"; tx_a.projection_blend = 0.25; tx_a.location = (-840, 40); nt.links.new(mp.outputs["Vector"], tx_a.inputs["Vector"])
    tx_r = nt.nodes.new("ShaderNodeTexImage"); tx_r.image = im_r; tx_r.projection = "BOX"; tx_r.projection_blend = 0.25; tx_r.location = (-840, -240); nt.links.new(mp.outputs["Vector"], tx_r.inputs["Vector"])
    tx_n = nt.nodes.new("ShaderNodeTexImage"); tx_n.image = im_n; tx_n.projection = "BOX"; tx_n.projection_blend = 0.25; tx_n.location = (-840, -540); nt.links.new(mp.outputs["Vector"], tx_n.inputs["Vector"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation"); hsv.inputs["Saturation"].default_value = 0.72; hsv.inputs["Value"].default_value = 2.45; hsv.location = (-520, 320)
    nt.links.new(tx_d.outputs["Color"], hsv.inputs["Color"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.85, hsv.outputs["Color"], (1.08, 1.03, 0.93, 1.0), (-340, 320), "IUAC_L6_WSTint")
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.35, col_cur, tx_a.outputs["Color"], (-160, 320), "IUAC_L6_WSTexAO")

    ns_sc = nt.nodes.new("ShaderNodeTexNoise"); ns_sc.inputs["Scale"].default_value = 2.8; ns_sc.inputs["Detail"].default_value = 7.0; ns_sc.location = (-520, 560); nt.links.new(geom.outputs["Position"], ns_sc.inputs["Vector"])
    mr_sc = nt.nodes.new("ShaderNodeMapRange"); mr_sc.clamp = True; mr_sc.inputs["From Min"].default_value = 0.50; mr_sc.inputs["From Max"].default_value = 0.74; mr_sc.inputs["To Min"].default_value = 0.0; mr_sc.inputs["To Max"].default_value = 0.45; mr_sc.location = (-320, 560); nt.links.new(ns_sc.outputs["Fac"], mr_sc.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", mr_sc.outputs["Result"], col_cur, (0.30, 0.28, 0.26, 1.0), (60, 320), "IUAC_L6_WSScuff")

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.samples = 8; ao.inputs["Distance"].default_value = 0.40; ao.location = (60, 560)
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.45, col_cur, ao.outputs["Color"], (320, 320), "IUAC_L6_WSAO")
    nt.links.new(col_cur, bsdf.inputs["Base Color"])

    rr = nt.nodes.new("ShaderNodeMapRange"); rr.clamp = True; rr.inputs["From Min"].default_value = 0.1; rr.inputs["From Max"].default_value = 0.9; rr.inputs["To Min"].default_value = 0.78; rr.inputs["To Max"].default_value = 0.95; rr.location = (-460, -240)
    nt.links.new(tx_r.outputs["Color"], rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], bsdf.inputs["Roughness"])

    nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.inputs["Strength"].default_value = 0.85; nmap.location = (-520, -540); nt.links.new(tx_n.outputs["Color"], nmap.inputs["Color"])
    ns_g = nt.nodes.new("ShaderNodeTexNoise"); ns_g.inputs["Scale"].default_value = 38.0; ns_g.inputs["Detail"].default_value = 8.0; ns_g.location = (-520, -760); nt.links.new(geom.outputs["Position"], ns_g.inputs["Vector"])
    b_g = nt.nodes.new("ShaderNodeBump"); b_g.inputs["Strength"].default_value = 0.36; b_g.inputs["Distance"].default_value = 0.005; b_g.location = (-220, -540); nt.links.new(ns_g.outputs["Fac"], b_g.inputs["Height"]); nt.links.new(nmap.outputs["Normal"], b_g.inputs["Normal"])
    nt.links.new(b_g.outputs["Normal"], bsdf.inputs["Normal"])
    return "wheel_stop_concrete_v5(pavers_0.85,val=1.22,scuffs,ao=0.35/0.48,bump=0.36)"


def _build_sidewalk_concrete(mat_name: str) -> str:
    """Warm dusty light concrete sidewalk with subtle 1.5x1.5m expansion joints & grime."""
    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        return "MISSING"
    assert mat_name not in LOCKED_MATERIALS
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    im_d1 = load_packed_image("concrete_floor_worn_001_diff_2k.jpg", PBR_DIR / "concrete_floor_worn_001" / "concrete_floor_worn_001_diff_2k.jpg", True)
    im_a1 = load_packed_image("concrete_floor_worn_001_ao_2k.jpg", PBR_DIR / "concrete_floor_worn_001" / "concrete_floor_worn_001_ao_2k.jpg", False)
    im_r1 = load_packed_image("concrete_floor_worn_001_rough_2k.jpg", PBR_DIR / "concrete_floor_worn_001" / "concrete_floor_worn_001_rough_2k.jpg", False)
    im_n1 = load_packed_image("concrete_floor_worn_001_nor_gl_2k.jpg", PBR_DIR / "concrete_floor_worn_001" / "concrete_floor_worn_001_nor_gl_2k.jpg", False)
    im_d2 = load_packed_image("concrete_pavement_03_diff_2k.jpg", None, True)

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1120, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (820, 0)
    set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.22)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry"); geom.location = (-1480, 0)
    mp1 = nt.nodes.new("ShaderNodeMapping"); mp1.inputs["Scale"].default_value = (0.65, 0.65, 0.65); mp1.location = (-1220, 180)
    nt.links.new(geom.outputs["Position"], mp1.inputs["Vector"])
    mp2 = nt.nodes.new("ShaderNodeMapping"); mp2.inputs["Scale"].default_value = (0.38, 0.38, 0.38); mp2.location = (-1220, -80)
    nt.links.new(geom.outputs["Position"], mp2.inputs["Vector"])

    tx_d1 = nt.nodes.new("ShaderNodeTexImage"); tx_d1.image = im_d1; tx_d1.projection = "BOX"; tx_d1.projection_blend = 0.25; tx_d1.location = (-960, 320); nt.links.new(mp1.outputs["Vector"], tx_d1.inputs["Vector"])
    tx_d2 = nt.nodes.new("ShaderNodeTexImage"); tx_d2.image = im_d2; tx_d2.projection = "BOX"; tx_d2.projection_blend = 0.25; tx_d2.location = (-960, 40); nt.links.new(mp2.outputs["Vector"], tx_d2.inputs["Vector"])
    tx_a1 = nt.nodes.new("ShaderNodeTexImage"); tx_a1.image = im_a1; tx_a1.projection = "BOX"; tx_a1.projection_blend = 0.25; tx_a1.location = (-960, -240); nt.links.new(mp1.outputs["Vector"], tx_a1.inputs["Vector"])
    tx_r1 = nt.nodes.new("ShaderNodeTexImage"); tx_r1.image = im_r1; tx_r1.projection = "BOX"; tx_r1.projection_blend = 0.25; tx_r1.location = (-960, -500); nt.links.new(mp1.outputs["Vector"], tx_r1.inputs["Vector"])
    tx_n1 = nt.nodes.new("ShaderNodeTexImage"); tx_n1.image = im_n1; tx_n1.projection = "BOX"; tx_n1.projection_blend = 0.25; tx_n1.location = (-960, -780); nt.links.new(mp1.outputs["Vector"], tx_n1.inputs["Vector"])

    c_mix = _new_rgba_mix(nt, "MIX", 0.45, tx_d1.outputs["Color"], tx_d2.outputs["Color"], (-640, 260), "IUAC_L6_SWMix")
    hsv = nt.nodes.new("ShaderNodeHueSaturation"); hsv.inputs["Saturation"].default_value = 0.85; hsv.inputs["Value"].default_value = 1.72; hsv.location = (-460, 260)
    nt.links.new(c_mix, hsv.inputs["Color"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.85, hsv.outputs["Color"], (1.06, 1.02, 0.93, 1.0), (-280, 260), "IUAC_L6_SWTint")
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.30, col_cur, tx_a1.outputs["Color"], (-100, 260), "IUAC_L6_SWTexAO")

    # Subtle 1.5 x 1.5 m expansion joints
    brk = nt.nodes.new("ShaderNodeTexBrick"); brk.offset = 0.0
    brk.inputs["Scale"].default_value = 1.0
    brk.inputs["Brick Width"].default_value = 1.5
    brk.inputs["Row Height"].default_value = 1.5
    brk.inputs["Mortar Size"].default_value = 0.016
    brk.inputs["Mortar Smooth"].default_value = 0.12
    brk.inputs["Color1"].default_value = (0.94, 0.93, 0.90, 1.0)
    brk.inputs["Color2"].default_value = (1.05, 1.03, 0.99, 1.0)
    brk.inputs["Mortar"].default_value = (0.28, 0.26, 0.23, 1.0)
    brk.location = (-460, 560); nt.links.new(geom.outputs["Position"], brk.inputs["Vector"])
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.85, col_cur, brk.outputs["Color"], (80, 260), "IUAC_L6_SWJoints")

    ns_du = nt.nodes.new("ShaderNodeTexNoise"); ns_du.inputs["Scale"].default_value = 0.9; ns_du.inputs["Detail"].default_value = 6.0; ns_du.location = (-120, 560); nt.links.new(geom.outputs["Position"], ns_du.inputs["Vector"])
    mr_du = nt.nodes.new("ShaderNodeMapRange"); mr_du.clamp = True; mr_du.inputs["From Min"].default_value = 0.45; mr_du.inputs["From Max"].default_value = 0.74; mr_du.inputs["To Min"].default_value = 0.0; mr_du.inputs["To Max"].default_value = 0.26; mr_du.location = (80, 560); nt.links.new(ns_du.outputs["Fac"], mr_du.inputs["Value"])
    col_cur = _new_rgba_mix(nt, "MIX", mr_du.outputs["Result"], col_cur, (0.24, 0.21, 0.16, 1.0), (280, 260), "IUAC_L6_SWDust")

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.samples = 8; ao.inputs["Distance"].default_value = 0.45; ao.location = (280, 520)
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.45, col_cur, ao.outputs["Color"], (500, 260), "IUAC_L6_SWAO")
    nt.links.new(col_cur, bsdf.inputs["Base Color"])

    rr = nt.nodes.new("ShaderNodeMapRange"); rr.clamp = True; rr.inputs["From Min"].default_value = 0.1; rr.inputs["From Max"].default_value = 0.9; rr.inputs["To Min"].default_value = 0.76; rr.inputs["To Max"].default_value = 0.95; rr.location = (-460, -500)
    nt.links.new(tx_r1.outputs["Color"], rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], bsdf.inputs["Roughness"])

    nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.inputs["Strength"].default_value = 0.85; nmap.location = (-580, -780); nt.links.new(tx_n1.outputs["Color"], nmap.inputs["Color"])
    ns_g = nt.nodes.new("ShaderNodeTexNoise"); ns_g.inputs["Scale"].default_value = 36.0; ns_g.inputs["Detail"].default_value = 8.0; ns_g.location = (-580, -1000); nt.links.new(geom.outputs["Position"], ns_g.inputs["Vector"])
    b_g = nt.nodes.new("ShaderNodeBump"); b_g.inputs["Strength"].default_value = 0.34; b_g.inputs["Distance"].default_value = 0.005; b_g.location = (-280, -780); nt.links.new(ns_g.outputs["Fac"], b_g.inputs["Height"]); nt.links.new(nmap.outputs["Normal"], b_g.inputs["Normal"])
    b_j = nt.nodes.new("ShaderNodeBump"); b_j.invert = True; b_j.inputs["Strength"].default_value = 0.45; b_j.inputs["Distance"].default_value = 0.008; b_j.location = (-40, -780); nt.links.new(brk.outputs["Fac"], b_j.inputs["Height"]); nt.links.new(b_g.outputs["Normal"], b_j.inputs["Normal"])
    nt.links.new(b_j.outputs["Normal"], bsdf.inputs["Normal"])
    return "sidewalk_concrete_v5(worn001+pav03_45%,1.5m_joints,val=1.28,ao=0.45/0.45,bump=0.34)"


def _build_washed_gravel_concrete(mat_name: str) -> str:
    """Exposed-aggregate tower plinth & porte-cochere island top with dusted top & dark wet base AO."""
    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        return "MISSING"
    assert mat_name not in LOCKED_MATERIALS
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    im_d = load_packed_image("gravel_concrete_03_diff_2k.jpg", PBR_DIR / "gravel_concrete_03" / "gravel_concrete_03_diff_2k.jpg", True)
    im_a = load_packed_image("gravel_concrete_03_ao_2k.jpg", PBR_DIR / "gravel_concrete_03" / "gravel_concrete_03_ao_2k.jpg", False)
    im_r = load_packed_image("gravel_concrete_03_rough_2k.jpg", PBR_DIR / "gravel_concrete_03" / "gravel_concrete_03_rough_2k.jpg", False)
    im_n = load_packed_image("gravel_concrete_03_nor_gl_2k.jpg", PBR_DIR / "gravel_concrete_03" / "gravel_concrete_03_nor_gl_2k.jpg", False)

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (960, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (660, 0)
    set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.22)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry"); geom.location = (-1320, 0)
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.6, 1.6, 1.6); mp.location = (-1080, 0)
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

    tx_d = nt.nodes.new("ShaderNodeTexImage"); tx_d.image = im_d; tx_d.projection = "BOX"; tx_d.projection_blend = 0.25; tx_d.location = (-840, 300); nt.links.new(mp.outputs["Vector"], tx_d.inputs["Vector"])
    tx_a = nt.nodes.new("ShaderNodeTexImage"); tx_a.image = im_a; tx_a.projection = "BOX"; tx_a.projection_blend = 0.25; tx_a.location = (-840, 20); nt.links.new(mp.outputs["Vector"], tx_a.inputs["Vector"])
    tx_r = nt.nodes.new("ShaderNodeTexImage"); tx_r.image = im_r; tx_r.projection = "BOX"; tx_r.projection_blend = 0.25; tx_r.location = (-840, -260); nt.links.new(mp.outputs["Vector"], tx_r.inputs["Vector"])
    tx_n = nt.nodes.new("ShaderNodeTexImage"); tx_n.image = im_n; tx_n.projection = "BOX"; tx_n.projection_blend = 0.25; tx_n.location = (-840, -540); nt.links.new(mp.outputs["Vector"], tx_n.inputs["Vector"])

    # Warm dusted top vs medium weathered vertical rim (box-projected, zero barcode stripes!)
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ"); sep_n.location = (-840, 560); nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])
    mr_top = nt.nodes.new("ShaderNodeMapRange"); mr_top.clamp = True; mr_top.inputs["From Min"].default_value = 0.55; mr_top.inputs["From Max"].default_value = 0.78; mr_top.location = (-620, 560); nt.links.new(sep_n.outputs["Z"], mr_top.inputs["Value"])
    hsv_top = nt.nodes.new("ShaderNodeHueSaturation"); hsv_top.inputs["Saturation"].default_value = 0.85; hsv_top.inputs["Value"].default_value = 1.48; hsv_top.location = (-520, 340); nt.links.new(tx_d.outputs["Color"], hsv_top.inputs["Color"])
    hsv_side = nt.nodes.new("ShaderNodeHueSaturation"); hsv_side.inputs["Saturation"].default_value = 0.88; hsv_side.inputs["Value"].default_value = 1.10; hsv_side.location = (-520, 140); nt.links.new(tx_d.outputs["Color"], hsv_side.inputs["Color"])
    col_cur = _new_rgba_mix(nt, "MIX", mr_top.outputs["Result"], hsv_side.outputs["Color"], hsv_top.outputs["Color"], (-300, 320), "IUAC_L6_WGTop")
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.80, col_cur, (1.06, 1.02, 0.95, 1.0), (-190, 320), "IUAC_L6_WGWarm")
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.35, col_cur, tx_a.outputs["Color"], (-80, 320), "IUAC_L6_WGTexAO")

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.samples = 8; ao.inputs["Distance"].default_value = 0.45; ao.location = (60, 560)
    col_cur = _new_rgba_mix(nt, "MULTIPLY", 0.46, col_cur, ao.outputs["Color"], (320, 320), "IUAC_L6_WGAO")
    nt.links.new(col_cur, bsdf.inputs["Base Color"])

    rr = nt.nodes.new("ShaderNodeMapRange"); rr.clamp = True; rr.inputs["From Min"].default_value = 0.1; rr.inputs["From Max"].default_value = 0.9; rr.inputs["To Min"].default_value = 0.74; rr.inputs["To Max"].default_value = 0.94; rr.location = (-460, -260)
    nt.links.new(tx_r.outputs["Color"], rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], bsdf.inputs["Roughness"])

    nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.inputs["Strength"].default_value = 0.95; nmap.location = (-520, -540); nt.links.new(tx_n.outputs["Color"], nmap.inputs["Color"])
    b_g = nt.nodes.new("ShaderNodeBump"); b_g.inputs["Strength"].default_value = 0.45; b_g.inputs["Distance"].default_value = 0.006; b_g.location = (-220, -540); nt.links.new(tx_d.outputs["Color"], b_g.inputs["Height"]); nt.links.new(nmap.outputs["Normal"], b_g.inputs["Normal"])
    nt.links.new(b_g.outputs["Normal"], bsdf.inputs["Normal"])
    return "washed_gravel_concrete_v5(scale=1.6,top_val=1.12,ao=0.50/0.52,bump=0.45)"


def _splice_curb_or_sidewalk(mat_name: str, ao_dist: float, ao_fac: float, dust_fac: float, bump_str: float) -> str:
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes:
        return "MISSING"
    assert mat_name not in LOCKED_MATERIALS
    nt = mat.node_tree
    _cleanup_l6_splices(nt)
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return "NO_BSDF"

    geom = nt.nodes.new("ShaderNodeNewGeometry"); geom.name = "IUAC_L6_Geom"; geom.location = (bsdf.location.x - 900, bsdf.location.y + 300)
    nw = nt.nodes.new("ShaderNodeTexNoise"); nw.name = "IUAC_L6_WNoise"; nw.inputs["Scale"].default_value = 0.85; nw.inputs["Detail"].default_value = 6.0; nw.location = (bsdf.location.x - 680, bsdf.location.y + 360)
    nt.links.new(geom.outputs["Position"], nw.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange"); mr.name = "IUAC_L6_WMR"; mr.clamp = True; mr.inputs["From Min"].default_value = 0.42; mr.inputs["From Max"].default_value = 0.72; mr.inputs["To Min"].default_value = 0.0; mr.inputs["To Max"].default_value = dust_fac; mr.location = (bsdf.location.x - 480, bsdf.location.y + 360)
    nt.links.new(nw.outputs["Fac"], mr.inputs["Value"])

    # Warm sandy dust / scuff weathering
    mx = nt.nodes.new("ShaderNodeMix"); mx.name = "IUAC_L6_WearMix"; mx.data_type = "RGBA"; mx.blend_type = "MIX"; mx.clamp_factor = True
    mx.location = (bsdf.location.x - 280, bsdf.location.y + 240)
    nt.links.new(mr.outputs["Result"], mx.inputs[0])
    a_in = find_sock(mx, "A", "RGBA", False)
    b_in = find_sock(mx, "B", "RGBA", False)
    b_in.default_value = (0.16, 0.13, 0.095, 1.0)
    if bsdf.inputs["Base Color"].is_linked:
        nt.links.new(bsdf.inputs["Base Color"].links[0].from_socket, a_in)
    else:
        a_in.default_value = tuple(bsdf.inputs["Base Color"].default_value)
    nt.links.new(find_sock(mx, "Result", "RGBA", True), bsdf.inputs["Base Color"])

    # AO crevice grime
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.name = "IUAC_L6_AO"; ao.samples = 8; ao.inputs["Distance"].default_value = ao_dist; ao.location = (bsdf.location.x - 320, bsdf.location.y + 520)
    am = nt.nodes.new("ShaderNodeMix"); am.name = "IUAC_L6_AO_Mul"; am.data_type = "RGBA"; am.blend_type = "MULTIPLY"; am.clamp_factor = True; am.inputs[0].default_value = ao_fac; am.location = (bsdf.location.x - 140, bsdf.location.y + 240)
    nt.links.new(bsdf.inputs["Base Color"].links[0].from_socket, find_sock(am, "A", "RGBA", False))
    nt.links.new(ao.outputs["Color"], find_sock(am, "B", "RGBA", False))
    nt.links.new(find_sock(am, "Result", "RGBA", True), bsdf.inputs["Base Color"])

    # Concrete aggregate micro-bump
    ng = nt.nodes.new("ShaderNodeTexNoise"); ng.name = "IUAC_L6_GNoise"; ng.inputs["Scale"].default_value = 28.0; ng.inputs["Detail"].default_value = 8.0; ng.location = (bsdf.location.x - 420, bsdf.location.y - 240)
    nt.links.new(geom.outputs["Position"], ng.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump"); bp.name = "IUAC_L6_Bump"; bp.inputs["Strength"].default_value = bump_str; bp.inputs["Distance"].default_value = 0.005
    bp.location = (bsdf.location.x - 180, bsdf.location.y - 240)
    nt.links.new(ng.outputs["Fac"], bp.inputs["Height"])
    if bsdf.inputs["Normal"].is_linked:
        nt.links.new(bsdf.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return f"dust({dust_fac})+AO({ao_dist},{ao_fac})+grain_bump({bump_str},28)"


# ---------------------------------------------------------------------------
# Gate-safe 3D micro-undulations on the 8 parking-lot slabs
# ---------------------------------------------------------------------------
def _dist_point_to_box_2d(px: float, py: float, bx: tuple[float, float, float, float]) -> float:
    x0, x1, y0, y1 = bx
    dx = max(x0 - px, 0.0, px - x1)
    dy = max(y0 - py, 0.0, py - y1)
    return math.hypot(dx, dy)


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - edge0) / max(edge1 - edge0, 1e-6)))
    return t * t * (3.0 - 2.0 * t)


def apply_parking_undulations() -> dict[str, Any]:
    # Collect safety boxes in World XY
    overlay_boxes: list[tuple[float, float, float, float]] = []
    curb_boxes: list[tuple[float, float, float, float]] = []
    car_pts: list[tuple[float, float]] = []

    for o in bpy.data.objects:
        if o.hide_render:
            continue
        nm = o.name
        if nm.startswith("Estac_Vehiculo_"):
            wt = o.matrix_world.translation
            if -95 <= wt.x <= 125 and -115 <= wt.y <= 95:
                car_pts.append((float(wt.x), float(wt.y)))
            continue
        if o.type != "MESH" or not o.data or len(o.data.vertices) == 0:
            continue
        mw = o.matrix_world
        pts = [mw @ Vector(c) for c in o.bound_box]
        bx0, bx1 = min(p.x for p in pts), max(p.x for p in pts)
        by0, by1 = min(p.y for p in pts), max(p.y for p in pts)
        bz0, bz1 = min(p.z for p in pts), max(p.z for p in pts)
        if bx1 < -95 or bx0 > 125 or by1 < -115 or by0 > 95:
            continue
        mats = [m.name for m in o.data.materials if m]
        is_overlay = (
            any(m in ("Pintura_Blanca_Vial", "M3_Pintura_Blanca") for m in mats)
            or nm.startswith(("BAER_Paso_Cebra_", "Asfalto_Flecha_", "Asfalto_Linea_", "Asfalto_Paso_"))
        )
        if is_overlay and bz1 <= 0.05 and bz0 >= -0.05:
            overlay_boxes.append((bx0, bx1, by0, by1))
        elif nm == "Vialidad_Acceso_Terminal_Asfalto" or nm.startswith(("Acera_", "Brocal_", "BAER_Isla_")):
            if bz0 <= 0.20 and bz1 >= -0.06:
                curb_boxes.append((bx0, bx1, by0, by1))

    report: dict[str, Any] = {"overlay_boxes": len(overlay_boxes), "curb_boxes": len(curb_boxes), "car_pts": len(car_pts), "meshes": {}}

    for nm in PARKING_MESH_NAMES:
        ob = bpy.data.objects.get(nm)
        if ob is None or ob.type != "MESH":
            continue
        me = ob.data
        mw = ob.matrix_world
        mw_inv = mw.inverted()
        pts = [mw @ Vector(c) for c in ob.bound_box]
        bx0, bx1 = min(p.x for p in pts), max(p.x for p in pts)
        by0, by1 = min(p.y for p in pts), max(p.y for p in pts)

        bm = bmesh.new()
        bm.from_mesh(me)
        bm.normal_update()

        # Idempotent 2.5 m bisect grid in World XY (only once per mesh!)
        if not ob.get("iuac_l6_undul_grid"):
            step = 2.5
            cur_x = math.ceil((bx0 + 0.5) / step) * step
            while cur_x < bx1 - 0.5:
                p_l = mw_inv @ Vector((cur_x, 0.5 * (by0 + by1), -0.05))
                n_l = (mw_inv.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
                bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=p_l, plane_no=n_l)
                cur_x += step
            cur_y = math.ceil((by0 + 0.5) / step) * step
            while cur_y < by1 - 0.5:
                p_l = mw_inv @ Vector((0.5 * (bx0 + bx1), cur_y, -0.05))
                n_l = (mw_inv.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
                bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=p_l, plane_no=n_l)
                cur_y += step
            ob["iuac_l6_undul_grid"] = True

        bm.verts.index_update()
        bm.normal_update()
        rot_m = mw.to_3x3()

        # Lock ALL vertices touching any vertical side face (watertight flush seam!)
        side_verts = set()
        for f in bm.faces:
            wn = (rot_m @ f.normal).normalized()
            if abs(wn.z) < 0.5:
                for v in f.verts:
                    side_verts.add(v)

        # Pre-filter nearby safety boxes for speed
        ov_near = [b for b in overlay_boxes if b[1] >= bx0 - 2.0 and b[0] <= bx1 + 2.0 and b[3] >= by0 - 2.0 and b[2] <= by1 + 2.0]
        cb_near = [b for b in curb_boxes if b[1] >= bx0 - 1.5 and b[0] <= bx1 + 1.5 and b[3] >= by0 - 1.5 and b[2] <= by1 + 1.5]
        cp_near = [c for c in car_pts if bx0 - 2.5 <= c[0] <= bx1 + 2.5 and by0 - 2.5 <= c[1] <= by1 + 2.5]

        z_base = -0.035
        dz_min = 0.0
        dz_max = 0.0
        moved = 0
        for v in bm.verts:
            if v in side_verts:
                continue
            wv = mw @ v.co
            if wv.z <= -0.075:
                continue  # bottom face stays untouched
            px, py = float(wv.x), float(wv.y)
            raw_h = parking_raw_h_scalar(px, py)

            # Fade near overlays (1.2 m margin) and curbs (1.0 m margin)
            w_ov = 1.0
            for b in ov_near:
                d = _dist_point_to_box_2d(px, py, b)
                if d < 1.2:
                    w_ov = min(w_ov, _smoothstep(0.0, 1.2, d))
            w_cb = 1.0
            for b in cb_near:
                d = _dist_point_to_box_2d(px, py, b)
                if d < 1.0:
                    w_cb = min(w_cb, _smoothstep(0.0, 1.0, d))
            fade = min(w_ov, w_cb)
            dz = raw_h * fade
            if w_ov < 0.99 or w_cb < 0.99:
                dz = min(dz, 0.0)  # never rise near overlays/curbs

            # Parked car safety: fade to 0.0 in tire ring [0.85, 1.85 m], subtle sump dish inside r < 0.70
            for cx, cy in cp_near:
                r = math.hypot(px - cx, py - cy)
                if r < 1.85:
                    if r < 0.70:
                        dz = min(dz, -0.012 * (1.0 - _smoothstep(0.0, 0.70, r)))
                    elif r < 0.85:
                        dz = 0.0
                    else:
                        dz *= _smoothstep(0.85, 1.85, r)

            # Floor -0.040 m keeps >= 10.77 mm clearance above SVBC_Plataformas_Aprons (Gate 3 < 8 mm)
            final_z = max(-0.040, min(-0.023, z_base + dz))
            eff_dz = final_z - z_base
            wv_new = Vector((px, py, final_z))
            v.co = mw_inv @ wv_new
            moved += 1
            dz_min = min(dz_min, eff_dz)
            dz_max = max(dz_max, eff_dz)

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.normal_update()
        # Smooth top faces so gentle ripples catch sunlight smoothly
        neg_top = 0
        for f in bm.faces:
            wn = (rot_m @ f.normal).normalized()
            cz = (mw @ f.calc_center_median()).z
            if cz > -0.075:
                if wn.z < -0.5:
                    neg_top += 1
                f.smooth = (wn.z > 0.8)
            else:
                f.smooth = False

        bm.to_mesh(me)
        bm.free()
        if hasattr(me, "use_auto_smooth"):
            me.use_auto_smooth = True
            me.auto_smooth_angle = math.radians(35.0)
        me.update()

        report["meshes"][nm] = {
            "verts": len(me.vertices),
            "polys": len(me.polygons),
            "moved_top_verts": moved,
            "dz_min_mm": round(dz_min * 1000.0, 2),
            "dz_max_mm": round(dz_max * 1000.0, 2),
            "neg_top_faces": neg_top,
        }
        if neg_top > 0:
            raise RuntimeError(f"Inverted top face detected on {nm}: {neg_top}")

    return report


def main() -> int:
    args = parse_args()
    blend_path = Path(bpy.data.filepath)
    if not blend_path.is_file():
        raise RuntimeError(f"Expected open .blend file, got {bpy.data.filepath!r}")
    norm = str(blend_path).replace("\\", "/")
    if "09_MAESTRO_REALISMO.blend" in norm or "11_MAESTRO_STORYBOARD" in norm:
        raise RuntimeError(f"Protected file, aborting: {blend_path}")

    locked_before = {nm: snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}

    # 1. Apply 3D parking-lot undulations first? Order doesn't affect raw_h mask, both use parking_raw_h_np.
    undul_rep = apply_parking_undulations()

    # 2. Generate & pack deterministic 2K world-space masks
    park_rgb, park_stats = build_parking_mask()
    park_img = save_and_pack_mask(PARK_MASK_NAME, park_rgb, MASK_DIR)
    rwy_rgb, rwy_stats = build_runway_mask()
    rwy_img = save_and_pack_mask(RWY_MASK_NAME, rwy_rgb, MASK_DIR)

    # 3. Upgrade pavement, runway, apron, taxiway, hangar access, road markings, yellow curbs & foreground concrete
    mats_rep = {
        "Ext_Asfalto_Aeropuerto_PBR": _build_granular_parking_asphalt(
            "Ext_Asfalto_Aeropuerto_PBR", park_img, True, base_val=0.86, base_sat=0.90, oil_strength=0.88, dust_strength=0.34, crack_strength=0.26
        ),
        "Ext_Asfalto_Bahias_PBR": _build_granular_parking_asphalt(
            "Ext_Asfalto_Bahias_PBR", park_img, True, base_val=0.82, base_sat=0.90, oil_strength=0.88, dust_strength=0.34, crack_strength=0.26
        ),
        "M3_Asfalto_Vial_PBR": _build_granular_parking_asphalt(
            "M3_Asfalto_Vial_PBR", park_img, False, base_val=0.76, base_sat=0.88, oil_strength=0.55, dust_strength=0.26, crack_strength=0.24
        ),
        "Mat_Rodaje_Asfalto_SVBC": _build_granular_parking_asphalt(
            "Mat_Rodaje_Asfalto_SVBC", park_img, False, base_val=0.76, base_sat=0.88, oil_strength=0.55, dust_strength=0.26, crack_strength=0.24, add_taxiway_streaks=True
        ),
        "Mat_Via_Asfalto_NW_Hangares_PBR": _build_granular_parking_asphalt(
            "Mat_Via_Asfalto_NW_Hangares_PBR", park_img, False, base_val=0.76, base_sat=0.88, oil_strength=0.55, dust_strength=0.26, crack_strength=0.24
        ),
        "Mat_Pista_Asfalto_SVBC": _build_runway_asphalt(rwy_img),
        "Mat_INT_FINAL_Apron_Central_Weathered": _build_apron_concrete("Mat_INT_FINAL_Apron_Central_Weathered", rot_deg=12.5),
        "Mat_Plataforma_Concreto_SVBC": _build_apron_concrete("Mat_Plataforma_Concreto_SVBC", rot_deg=12.5),
        "Pintura_Blanca_Vial": _build_ground_road_marking("Pintura_Blanca_Vial", park_img, is_yellow=False),
        "Mat_Linea_Amarilla_Rodaje": _build_ground_road_marking("Mat_Linea_Amarilla_Rodaje", None, is_yellow=True),
        # CRITICAL: M3_Pintura_Blanca has 59 vertical fence posts -> MUST stay 100% opaque!
        "M3_Pintura_Blanca": _splice_marking_wear("M3_Pintura_Blanca", wear_max=0.45, bump_str=0.44),
        "Amarillo_Brocal_Vial": _build_yellow_curb_and_planter("Amarillo_Brocal_Vial"),
        "Ext_Concreto_Patio_Terrazas_PBR": _build_wheel_stop_concrete("Ext_Concreto_Patio_Terrazas_PBR"),
        "Ext_Acera_Concreto_Losas": _build_sidewalk_concrete("Ext_Acera_Concreto_Losas"),
        "Concreto_Lavado_Terrazas_PBR": _build_washed_gravel_concrete("Concreto_Lavado_Terrazas_PBR"),
    }
    m3_white = bpy.data.materials.get("M3_Pintura_Blanca")
    if m3_white and m3_white.use_nodes and m3_white.node_tree:
        hsv_m3 = m3_white.node_tree.nodes.get("IUAC_LD_HSV")
        if hsv_m3 and hsv_m3.type == "HUE_SAT":
            hsv_m3.inputs["Value"].default_value = 0.80
            mats_rep["M3_Pintura_Blanca"] += "+hsv_val=0.80"

    # Purge unreferenced asphalt_02 2K image datablocks to prevent duplicate bloat
    purged_2k = []
    for im in list(bpy.data.images):
        nm_low = im.name.lower()
        if "asphalt_02_" in nm_low and "_2k" in nm_low and im.users == 0:
            purged_2k.append(im.name)
            bpy.data.images.remove(im)
    if purged_2k:
        mats_rep["_purged_asphalt_02_2k"] = ", ".join(purged_2k)

    # 4. Assert locked materials completely untouched & zero unpacked images
    locked_after = {nm: snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = {
        nm: {"before": locked_before[nm], "after": locked_after[nm]}
        for nm in LOCKED_MATERIALS
        if locked_before[nm] != locked_after[nm]
    }
    if locked_diffs:
        raise RuntimeError(f"Locked materials mutated: {json.dumps(locked_diffs)}")

    unpacked = [im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None]

    report: dict[str, Any] = {
        "blend": str(blend_path),
        "blender_version": bpy.app.version_string,
        "dry_run": args.dry_run,
        "masks": {
            PARK_MASK_NAME: {"bytes": (MASK_DIR / PARK_MASK_NAME).stat().st_size, "packed": park_img.packed_file is not None, **park_stats},
            RWY_MASK_NAME: {"bytes": (MASK_DIR / RWY_MASK_NAME).stat().st_size, "packed": rwy_img.packed_file is not None, **rwy_stats},
        },
        "undulations": undul_rep,
        "materials": mats_rep,
        "locked_materials_diffs": locked_diffs,
        "unpacked_file_images": unpacked,
    }

    if not args.dry_run:
        if unpacked:
            raise RuntimeError(f"Refusing to save with unpacked FILE images: {unpacked}")
        tmp_path = blend_path.with_name(blend_path.stem + ".tmp.blend")
        bpy.ops.wm.save_as_mainfile(filepath=str(tmp_path), compress=True)
        sz = tmp_path.stat().st_size
        if sz < 100_000_000:
            raise RuntimeError(f"Saved tmp blend unexpectedly small: {sz}")
        os.replace(tmp_path, blend_path)
        report["saved_bytes"] = blend_path.stat().st_size

    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("L6_REPORT=" + json.dumps(report, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
