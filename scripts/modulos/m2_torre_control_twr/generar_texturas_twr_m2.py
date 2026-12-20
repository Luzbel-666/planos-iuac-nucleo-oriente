"""
scripts/modulos/m2_torre_control_twr/generar_texturas_twr_m2.py

Genera las texturas PBR 2K y pantallas/gráficas aeronáuticas SVBC propias del Módulo M2
dentro de `escenas/assets/textures/m2_twr/` (ruta resuelta por `_common.module_paths("M2")`).

Uso:
    python3 scripts/modulos/m2_torre_control_twr/generar_texturas_twr_m2.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import module_paths


def load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates: list[str] = []
    if mono:
        candidates += [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        ]
    else:
        candidates += [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def gen_ceramic_floor_pbr(out_dir: Path) -> None:
    """2048x2048 tileable 4x4 grid (= 40x40 cm real tiles when UV-tiled at 1.60 m)."""
    rng = np.random.default_rng(202612)
    size = 2048
    n_tiles = 4
    tile = size // n_tiles
    grout = 6  # ~4.7 mm scaled crisp joint

    base = np.zeros((size, size, 3), dtype=np.float32)
    rough = np.zeros((size, size), dtype=np.float32)
    bump = np.full((size, size), 220.0, dtype=np.float32)

    # Multi-scale subtle speckle noise (tileable)
    noise_fine = rng.normal(0.0, 1.0, (size, size)).astype(np.float32)
    specks_dark = rng.random((size, size)) < 0.012
    specks_light = rng.random((size, size)) < 0.010

    yy, xx = np.mgrid[0:size, 0:size]
    tx = xx // tile
    ty = yy // tile
    lx = xx % tile
    ly = yy % tile

    # Subtle per-tile warm light-gray/cream tone shift matching photos 016-038
    tile_tone = rng.uniform(-9.0, 9.0, (n_tiles, n_tiles)).astype(np.float32)
    tile_warm = rng.uniform(-3.0, 4.0, (n_tiles, n_tiles)).astype(np.float32)
    tile_rough = rng.uniform(0.35, 0.44, (n_tiles, n_tiles)).astype(np.float32)

    tone_map = tile_tone[ty, tx]
    warm_map = tile_warm[ty, tx]
    rough_map = tile_rough[ty, tx]

    # Soft blotchy ceramic glaze variation using blurred low-res grid
    low = rng.normal(0.0, 1.0, (64, 64)).astype(np.float32)
    low_img = Image.fromarray(((low * 0.25 + 0.5).clip(0, 1) * 255).astype(np.uint8)).resize((size, size), Image.Resampling.BICUBIC)
    glaze = (np.asarray(low_img, dtype=np.float32) / 255.0 - 0.5) * 18.0

    # Base light warm-gray ceramic albedo
    base[:, :, 0] = 204.0 + tone_map + warm_map + glaze + noise_fine * 3.0
    base[:, :, 1] = 201.0 + tone_map + warm_map * 0.5 + glaze + noise_fine * 3.0
    base[:, :, 2] = 194.0 + tone_map - warm_map * 0.6 + glaze + noise_fine * 3.0

    # Subtle terrazzo mineral flecks
    base[specks_dark] -= rng.uniform(16.0, 34.0, int(specks_dark.sum()))[:, None]
    base[specks_light] += rng.uniform(10.0, 20.0, int(specks_light.sum()))[:, None]

    # Roughness & micro-bump
    rough[:, :] = (rough_map + (glaze / 18.0) * 0.045 + noise_fine * 0.015) * 255.0
    bump[:, :] = 225.0 + glaze * 0.5 + noise_fine * 3.5

    # Distance to tile edge for beveled grout channels
    dist_x = np.minimum(lx, tile - 1 - lx)
    dist_y = np.minimum(ly, tile - 1 - ly)
    dist = np.minimum(dist_x, dist_y)

    bevel_mask = (dist >= grout // 2) & (dist < grout // 2 + 5)
    grout_mask = dist < grout // 2

    # Subtle bevel slope
    bevel_t = (dist[bevel_mask] - grout // 2) / 5.0
    bump[bevel_mask] = 110.0 + bevel_t * 115.0
    base[bevel_mask] *= (0.90 + 0.10 * bevel_t)[:, None]
    rough[bevel_mask] = 145.0 - bevel_t * 45.0

    # Grout line
    grout_n = rng.normal(0.0, 7.0, int(grout_mask.sum()))
    base[grout_mask, 0] = 104.0 + grout_n
    base[grout_mask, 1] = 101.0 + grout_n
    base[grout_mask, 2] = 96.0 + grout_n
    rough[grout_mask] = 224.0 + rng.normal(0.0, 6.0, int(grout_mask.sum()))
    bump[grout_mask] = 35.0 + rng.normal(0.0, 8.0, int(grout_mask.sum()))

    Image.fromarray(base.clip(0, 255).astype(np.uint8), mode="RGB").save(out_dir / "m2_piso_ceramico_diff.png")
    Image.fromarray(rough.clip(0, 255).astype(np.uint8), mode="L").save(out_dir / "m2_piso_ceramico_rough.png")
    Image.fromarray(bump.clip(0, 255).astype(np.uint8), mode="L").save(out_dir / "m2_piso_ceramico_bump.png")


def gen_acoustic_cork_pbr(out_dir: Path) -> None:
    """1024x1024 tileable granular pressed acoustic cork matching photos 012-038."""
    rng = np.random.default_rng(77412)
    size = 1024

    diff = np.zeros((size, size, 3), dtype=np.float32)
    diff[:, :, 0] = 126.0
    diff[:, :, 1] = 89.0
    diff[:, :, 2] = 57.0
    bump = np.full((size, size), 120.0, dtype=np.float32)
    rough = np.full((size, size), 224.0, dtype=np.float32)

    # Layer coarse & fine wrapped cork granules
    img_d = Image.fromarray(diff.astype(np.uint8), mode="RGB")
    img_b = Image.fromarray(bump.astype(np.uint8), mode="L")
    img_r = Image.fromarray(rough.astype(np.uint8), mode="L")
    dd = ImageDraw.Draw(img_d)
    db = ImageDraw.Draw(img_b)
    dr = ImageDraw.Draw(img_r)

    palette = [
        (158, 118, 78), (144, 102, 66), (122, 82, 51), (103, 66, 40),
        (82, 50, 30), (168, 130, 88), (132, 92, 59), (66, 42, 26),
    ]
    for count, rmin, rmax in ((9000, 3, 9), (14000, 1, 4)):
        for _ in range(count):
            cx = int(rng.integers(0, size))
            cy = int(rng.integers(0, size))
            rx = int(rng.integers(rmin, rmax + 1))
            ry = int(rng.integers(rmin, rmax + 1))
            col = palette[int(rng.integers(0, len(palette)))]
            jitter = int(rng.integers(-10, 11))
            rgb = tuple(int(np.clip(c + jitter, 20, 235)) for c in col)
            bv = int(np.clip(95 + (col[0] - 66) * 1.1 + rng.integers(-18, 18), 15, 245))
            rv = int(np.clip(218 + (130 - col[0]) * 0.25 + rng.integers(-10, 10), 198, 248))
            for ox in (-size, 0, size):
                for oy in (-size, 0, size):
                    x0, y0 = cx + ox - rx, cy + oy - ry
                    x1, y1 = cx + ox + rx, cy + oy + ry
                    if x1 < 0 or y1 < 0 or x0 >= size or y0 >= size:
                        continue
                    dd.ellipse([x0, y0, x1, y1], fill=rgb)
                    db.ellipse([x0, y0, x1, y1], fill=bv)
                    dr.ellipse([x0, y0, x1, y1], fill=rv)

    # Fine dark pores
    arr_d = np.asarray(img_d, dtype=np.float32)
    arr_b = np.asarray(img_b, dtype=np.float32)
    arr_r = np.asarray(img_r, dtype=np.float32)
    pores = rng.random((size, size)) < 0.04
    arr_d[pores] *= 0.45
    arr_b[pores] = np.clip(arr_b[pores] - 85.0, 0, 255)
    arr_r[pores] = 248.0

    Image.fromarray(arr_d.clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.3)).save(out_dir / "m2_corcho_acustico_diff.png")
    Image.fromarray(arr_b.clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.5)).save(out_dir / "m2_corcho_acustico_bump.png")
    Image.fromarray(arr_r.clip(0, 255).astype(np.uint8)).save(out_dir / "m2_corcho_acustico_rough.png")


def gen_radar_smr(out_dir: Path) -> None:
    """1920x1080 dark ATC Radar / SMR screen for SVBC."""
    W, H = 1920, 1080
    img = Image.new("RGB", (W, H), (6, 13, 22))
    draw = ImageDraw.Draw(img)
    f_hdr = load_font(24, bold=True, mono=True)
    f_med = load_font(19, bold=True, mono=True)
    f_sm = load_font(16, bold=False, mono=True)
    f_tag = load_font(17, bold=True, mono=True)

    # Top status bar
    draw.rectangle([0, 0, W, 56], fill=(11, 24, 40), outline=(36, 86, 118), width=2)
    draw.text((24, 14), "SVBC TWR / SMR  |  RWY 15 ACTIVE  |  QNH 1013 hPa  |  WIND 070°/11G15KT  |  16:42:18 UTC", fill=(102, 232, 214), font=f_hdr)
    draw.ellipse([W - 44, 16, W - 20, 40], fill=(42, 220, 110))

    # Radar scope center
    cx, cy = 760, 560
    # Subtle grid
    for gx in range(80, 1460, 120):
        draw.line([(gx, 72), (gx, H - 30)], fill=(12, 28, 42), width=1)
    for gy in range(80, H - 30, 120):
        draw.line([(40, gy), (1460, gy)], fill=(12, 28, 42), width=1)

    # Concentric range rings
    for r, label in ((130, "2 NM"), (260, "5 NM"), (390, "10 NM"), (480, "15 NM")):
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(24, 96, 108), width=2)
        draw.text((cx + 8, cy - r + 4), label, fill=(72, 168, 178), font=f_sm)

    # Radial azimuth lines
    for deg in range(0, 360, 30):
        rad = math.radians(deg - 90)
        x1 = cx + 495 * math.cos(rad)
        y1 = cy + 495 * math.sin(rad)
        draw.line([(cx, cy), (x1, y1)], fill=(18, 52, 66), width=1)
        tx = cx + 512 * math.cos(rad) - 16
        ty = cy + 512 * math.sin(rad) - 10
        draw.text((tx, ty), f"{deg:03d}", fill=(88, 152, 172), font=f_sm)

    # SVBC crossed runways (schematic 15/33 and 02/20)
    def rot_pt(dx, dy, ang_deg):
        rad = math.radians(ang_deg)
        return (cx + dx * math.cos(rad) - dy * math.sin(rad), cy + dx * math.sin(rad) + dy * math.cos(rad))

    # RWY 15/33
    r1a, r1b = rot_pt(-140, 0, 60), rot_pt(140, 0, 60)
    draw.line([r1a, r1b], fill=(180, 210, 220), width=12)
    draw.line([r1a, r1b], fill=(20, 34, 48), width=4)
    draw.text((r1a[0] - 28, r1a[1] - 28), "RWY 33", fill=(230, 240, 245), font=f_sm)
    draw.text((r1b[0] + 8, r1b[1] + 6), "RWY 15", fill=(80, 250, 150), font=f_med)

    # RWY 02/20
    r2a, r2b = rot_pt(-115, 0, -70), rot_pt(115, 0, -70)
    draw.line([r2a, r2b], fill=(140, 168, 182), width=10)
    draw.text((r2a[0] - 58, r2a[1] + 4), "20", fill=(190, 210, 220), font=f_sm)
    draw.text((r2b[0] + 8, r2b[1] - 18), "02", fill=(190, 210, 220), font=f_sm)

    # Apron polygon + extended centerline RWY 15
    draw.polygon([(cx + 12, cy - 18), (cx + 58, cy - 42), (cx + 76, cy - 12), (cx + 30, cy + 12)], outline=(90, 180, 210), width=2)
    draw.text((cx + 68, cy - 52), "IUAC / GA", fill=(110, 200, 235), font=f_sm)
    ext_a, ext_b = rot_pt(140, 0, 60), rot_pt(450, 0, 60)
    for t in range(0, 10):
        pa = (ext_a[0] + (ext_b[0] - ext_a[0]) * (t / 10.0), ext_a[1] + (ext_b[1] - ext_a[1]) * (t / 10.0))
        pb = (ext_a[0] + (ext_b[0] - ext_a[0]) * ((t + 0.5) / 10.0), ext_a[1] + (ext_b[1] - ext_a[1]) * ((t + 0.5) / 10.0))
        draw.line([pa, pb], fill=(64, 210, 145), width=2)

    # Aircraft targets
    targets = [
        (cx + 115, cy + 200, "V0412", "A320  045↓", "145KT  FINAL 15", (82, 248, 152), (35, -35), (-18, -32)),
        (cx - 210, cy - 120, "YV2819", "C172  018", "095KT  TFC", (252, 214, 78), (-35, -30), (-150, -56)),
        (cx + 250, cy - 175, "LSR711", "B734  065↓", "210KT  APP", (94, 218, 255), (30, -35), (34, -64)),
        (cx + 42, cy - 22, "AVN304", "E190  GND", "TWY A  HOLD", (255, 168, 72), (35, 32), (38, 18)),
        (cx - 85, cy + 125, "YV104E", "C152  015", "085KT  IUAC", (112, 255, 178), (-42, 26), (-165, 22)),
        (cx + 310, cy + 95, "CON502", "B738  080↑", "245KT  DEP", (255, 218, 92), (32, -28), (36, -56)),
        (cx - 310, cy + 165, "YV218E", "PA28  025", "105KT  S-ZONE", (112, 255, 178), (28, -32), (32, -62)),
        (cx + 15, cy - 335, "INC01", "BE20  095", "230KT  OVERFLT", (150, 215, 255), (26, -24), (30, -48)),
    ]
    for px, py, cs, l2, l3, col, vec, toff in targets:
        # Trail dots
        for k in (1, 2, 3):
            draw.ellipse([px - vec[0] * 0.25 * k - 2, py - vec[1] * 0.25 * k - 2, px - vec[0] * 0.25 * k + 2, py - vec[1] * 0.25 * k + 2], fill=(40, 120, 110))
        # Blip diamond & heading vector
        draw.rectangle([px - 6, py - 6, px + 6, py + 6], outline=col, width=2)
        draw.line([(px, py), (px + vec[0], py + vec[1])], fill=col, width=2)
        bx, by = px + toff[0], py + toff[1]
        draw.line([(px, py), (bx + 10, by + 12)], fill=(65, 140, 150), width=1)
        draw.rectangle([bx - 4, by - 2, bx + 154, by + 56], fill=(8, 22, 34), outline=(45, 120, 140), width=1)
        draw.text((bx + 2, by), cs, fill=col, font=f_tag)
        draw.text((bx + 2, by + 19), l2, fill=(215, 232, 240), font=f_sm)
        draw.text((bx + 2, by + 37), l3, fill=(142, 185, 200), font=f_sm)

    # Right sidebar
    sx0 = 1480
    draw.rectangle([sx0, 72, W - 20, H - 28], fill=(9, 19, 31), outline=(38, 92, 122), width=2)
    draw.text((sx0 + 22, 92), "ACTIVE TRAFFIC", fill=(102, 232, 214), font=f_hdr)
    draw.line([(sx0 + 18, 130), (W - 38, 130)], fill=(38, 92, 122), width=2)
    y_row = 152
    for _, _, cs, l2, l3, col, _, _ in targets:
        draw.rectangle([sx0 + 18, y_row, W - 38, y_row + 74], fill=(14, 30, 46), outline=(36, 78, 102), width=1)
        draw.rectangle([sx0 + 18, y_row, sx0 + 26, y_row + 74], fill=col)
        draw.text((sx0 + 38, y_row + 10), f"{cs:<8} {l2}", fill=(235, 245, 250), font=f_med)
        draw.text((sx0 + 38, y_row + 40), l3, fill=(138, 182, 202), font=f_sm)
        y_row += 86

    draw.rectangle([sx0 + 18, H - 150, W - 38, H - 48], fill=(14, 36, 30), outline=(48, 180, 118), width=2)
    draw.text((sx0 + 36, H - 134), "ATIS INFO  ECHO", fill=(90, 245, 165), font=f_med)
    draw.text((sx0 + 36, H - 102), "SVBC TWR  118.100 MHz", fill=(215, 245, 230), font=f_sm)
    draw.text((sx0 + 36, H - 76), "GND 121.900 | APP 119.500", fill=(165, 215, 195), font=f_sm)

    img.save(out_dir / "m2_pantalla_radar_svbc.png")


def gen_atm_strips_screen(out_dir: Path) -> None:
    """1920x1080 ATM electronic flight progress strip display."""
    W, H = 1920, 1080
    img = Image.new("RGB", (W, H), (11, 18, 28))
    draw = ImageDraw.Draw(img)
    f_hdr = load_font(23, bold=True, mono=False)
    f_col = load_font(20, bold=True, mono=True)
    f_big = load_font(24, bold=True, mono=True)
    f_sm = load_font(17, bold=False, mono=True)

    draw.rectangle([0, 0, W, 62], fill=(16, 32, 54), outline=(56, 118, 168), width=2)
    draw.text((28, 17), "AEROPUERTO INTERNACIONAL G/D JOSÉ ANTONIO ANZOÁTEGUI — SVBC / BLA — TWR", fill=(225, 240, 255), font=f_hdr)
    draw.text((W - 260, 18), "16:42:18 UTC", fill=(255, 196, 86), font=f_col)

    def draw_strip(x, y, w, h, hdr_col, cs, typ, ssr, route, alt, rwy, note):
        draw.rectangle([x, y, x + w, y + h], fill=(22, 34, 48), outline=(72, 98, 122), width=2)
        draw.rectangle([x, y, x + 22, y + h], fill=hdr_col)
        draw.rectangle([x + 22, y, x + 205, y + h], fill=(28, 44, 62), outline=(60, 84, 108), width=1)
        draw.text((x + 36, y + 14), cs, fill=(248, 252, 255), font=f_big)
        draw.text((x + 36, y + 52), typ, fill=(176, 206, 228), font=f_sm)
        draw.text((x + 224, y + 16), f"SSR {ssr}   {route}", fill=(230, 240, 248), font=f_col)
        draw.text((x + 224, y + 52), f"ALT {alt}   RWY {rwy}   {note}", fill=(162, 202, 220), font=f_sm)
        draw.rectangle([x + w - 115, y + 16, x + w - 18, y + h - 16], fill=(16, 28, 40), outline=hdr_col, width=2)
        draw.text((x + w - 98, y + 32), rwy, fill=hdr_col, font=f_col)

    # Left column: Arrivals
    draw.rectangle([28, 86, 940, 134], fill=(18, 56, 84))
    draw.text((46, 98), "LLEGADAS / ARRIVALS  —  RWY 15", fill=(112, 220, 255), font=f_col)
    arr = [
        ("V0412", "A320 / M", "4312", "SVMI -> SVBC", "045↓", "15", "FINAL 6 NM  CLR LAND"),
        ("LSR711", "B734 / M", "4508", "SVVA -> SVBC", "065↓", "15", "EST 16:48Z"),
        ("INC01", "BE20 / L", "2214", "SVMC -> SVBC", "095↓", "15", "ILS/VOR Z 15"),
        ("YV3112", "C208 / L", "1240", "SVPM -> SVBC", "035", "15", "VFR REPORT 5 NM"),
        ("RUT408", "MD83 / M", "4721", "SVMI -> SVBC", "110↓", "15", "EST 16:56Z"),
    ]
    for i, row in enumerate(arr):
        draw_strip(28, 150 + i * 108, 912, 96, (72, 198, 252), *row)

    # Right column: Departures + IUAC training
    draw.rectangle([976, 86, W - 28, 134], fill=(78, 58, 18))
    draw.text((994, 98), "SALIDAS & VUELOS ESCUELA IUAC  —  DEP/TFC", fill=(255, 214, 96), font=f_col)
    dep = [
        ((255, 198, 72), "CON502", "B738 / M", "5104", "SVBC -> SVMI", "080↑", "15", "AIRBORNE 16:39Z"),
        ((255, 198, 72), "AVN304", "E190 / M", "5218", "SVBC -> SVCS", "GND", "15", "TAXI TWY A  HOLD"),
        ((64, 224, 142), "YV104E", "C152 / L", "1200", "LOCAL IUAC", "015", "15", "T&G CIRCUIT #3"),
        ((64, 224, 142), "YV218E", "PA28 / L", "1200", "SOUTH ZONE", "025", "15", "TRAINING OPS"),
        ((64, 224, 142), "YV305E", "C172 / L", "1201", "SVBC -> SVPR", "GND", "15", "APRON STARTUP"),
    ]
    for i, (col, *row) in enumerate(dep):
        draw_strip(976, 150 + i * 108, 916, 96, col, *row)

    # Strip bays summary footer
    draw.rectangle([28, 708, W - 28, 995], fill=(16, 26, 38), outline=(52, 92, 128), width=2)
    draw.text((48, 726), "ESTADO OPERACIONAL DE PISTAS Y AYUDAS  |  SVBC", fill=(102, 232, 214), font=f_col)
    boxes = [
        ("PISTA 15/33", "ACTIVA (15)", "SECA · 3000×45m", (64, 224, 142)),
        ("PISTA 02/20", "DISPONIBLE", "SECA · 2500×45m", (112, 210, 255)),
        ("ILS / VOR-DME", "NORMAL", "BCO 111.3 / 115.9", (64, 224, 142)),
        ("PAPI / LUZ RWY", "PASO 3", "BALIZAS OK", (255, 206, 86)),
        ("SSEI / BOMBEROS", "CAT 7", "LISTO / NORMAL", (64, 224, 142)),
    ]
    bw = 352
    for idx, (t, st, sub, c) in enumerate(boxes):
        bx = 48 + idx * (bw + 16)
        draw.rectangle([bx, 774, bx + bw, 960], fill=(22, 36, 52), outline=c, width=2)
        draw.text((bx + 20, 796), t, fill=(182, 208, 228), font=f_col)
        draw.text((bx + 20, 844), st, fill=c, font=f_big)
        draw.text((bx + 20, 902), sub, fill=(210, 226, 238), font=f_sm)

    draw.rectangle([0, H - 56, W, H], fill=(24, 38, 52), outline=(64, 118, 158), width=2)
    draw.text((28, H - 40), "ALERTAS:  NINGÚN NOTAM DE CIERRE  |  COORDINACIÓN ACTIVA CON APP BARCELONA (119.500)  |  ESCUELA IUAC EN CIRCUITO SUR", fill=(255, 218, 108), font=f_sm)
    img.save(out_dir / "m2_pantalla_atm_vuelos.png")


def gen_meteo_awos(out_dir: Path) -> None:
    """1920x1080 AWOS / METAR weather telemetry display."""
    W, H = 1920, 1080
    img = Image.new("RGB", (W, H), (8, 16, 24))
    draw = ImageDraw.Draw(img)
    f_hdr = load_font(26, bold=True, mono=True)
    f_big = load_font(62, bold=True, mono=True)
    f_med = load_font(28, bold=True, mono=True)
    f_sm = load_font(21, bold=False, mono=True)

    draw.rectangle([0, 0, W, 68], fill=(12, 28, 44), outline=(42, 112, 148), width=2)
    draw.text((28, 18), "AWOS / METEOROLOGÍA AERONÁUTICA  —  SVBC BARCELONA  —  RWY 15", fill=(102, 236, 214), font=f_hdr)
    draw.text((W - 260, 20), "LIVE 16:42Z", fill=(78, 245, 148), font=f_hdr)

    # Large Wind Rose on left
    cx, cy, r = 470, 505, 310
    draw.ellipse([cx - r - 24, cy - r - 24, cx + r + 24, cy + r + 24], fill=(12, 24, 36), outline=(56, 134, 168), width=4)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(38, 110, 132), width=2)
    draw.ellipse([cx - r * 0.65, cy - r * 0.65, cx + r * 0.65, cy + r * 0.65], outline=(26, 72, 88), width=2)
    for deg in range(0, 360, 10):
        rad = math.radians(deg - 90)
        l_in = r - (26 if deg % 30 == 0 else 12)
        draw.line(
            [(cx + l_in * math.cos(rad), cy + l_in * math.sin(rad)), (cx + r * math.cos(rad), cy + r * math.sin(rad))],
            fill=(110, 205, 228) if deg % 30 == 0 else (48, 106, 128),
            width=3 if deg % 30 == 0 else 1,
        )
        if deg % 30 == 0:
            lbl = {0: "N", 90: "E", 180: "S", 270: "W"}.get(deg, f"{deg:03d}")
            tx = cx + (r - 58) * math.cos(rad) - 18
            ty = cy + (r - 58) * math.sin(rad) - 14
            draw.text((tx, ty), lbl, fill=(195, 235, 245), font=f_med)

    # Gust arc 050..090
    draw.arc([cx - r + 14, cy - r + 14, cx + r - 14, cy + r - 14], start=-40, end=0, fill=(255, 198, 66), width=14)
    # Wind arrow 070°
    ang = math.radians(70 - 90)
    ax, ay = cx + (r - 78) * math.cos(ang), cy + (r - 78) * math.sin(ang)
    draw.line([(cx, cy), (ax, ay)], fill=(72, 248, 152), width=10)
    draw.ellipse([cx - 88, cy - 88, cx + 88, cy + 88], fill=(8, 22, 34), outline=(72, 248, 152), width=4)
    draw.text((cx - 58, cy - 42), "070°", fill=(240, 255, 248), font=load_font(42, bold=True, mono=True))
    draw.text((cx - 54, cy + 12), "11 KT", fill=(72, 248, 152), font=load_font(34, bold=True, mono=True))
    draw.text((cx - 125, cy + r + 42), "GUST MAX: 15 KT (050°-090°)", fill=(255, 206, 86), font=f_sm)

    # Metric cards on right
    cards = [
        ("QNH", "1013", "hPa  /  29.92 inHg", (255, 208, 84)),
        ("TEMP / DEW", "30°/23°", "CELSIUS   RH 66%", (106, 224, 255)),
        ("VISIBILITY", "10+ KM", "CAVOK  FEW025", (76, 246, 152)),
        ("RWY 15", "DRY", "HEADWIND 2 KT · XW 11 KT", (76, 246, 152)),
    ]
    for idx, (lbl, val, sub, col) in enumerate(cards):
        rr, cc = divmod(idx, 2)
        x0 = 910 + cc * 490
        y0 = 135 + rr * 345
        draw.rectangle([x0, y0, x0 + 462, y0 + 308], fill=(14, 28, 42), outline=(48, 110, 146), width=3)
        draw.rectangle([x0, y0, x0 + 462, y0 + 54], fill=(20, 42, 64))
        draw.text((x0 + 26, y0 + 12), lbl, fill=(182, 220, 238), font=f_med)
        draw.text((x0 + 26, y0 + 106), val, fill=col, font=f_big)
        draw.text((x0 + 26, y0 + 228), sub, fill=(210, 232, 244), font=f_sm)

    # Bottom METAR bar
    draw.rectangle([38, 876, W - 38, 1028], fill=(14, 28, 40), outline=(66, 184, 148), width=3)
    draw.text((66, 898), "METAR / SPECI VIGENTE (SVBC)", fill=(92, 240, 178), font=f_med)
    draw.text((66, 954), "METAR SVBC 191600Z 07011G15KT 9999 FEW025 30/23 Q1013 NOSIG", fill=(242, 250, 255), font=load_font(34, bold=True, mono=True))
    img.save(out_dir / "m2_pantalla_meteo_awos.png")


def gen_vccs_panel(out_dir: Path) -> None:
    """1024x1024 ATC VCCS touchscreen communications panel."""
    S = 1024
    img = Image.new("RGB", (S, S), (16, 22, 30))
    draw = ImageDraw.Draw(img)
    f_hdr = load_font(28, bold=True, mono=True)
    f_t = load_font(28, bold=True, mono=True)
    f_f = load_font(34, bold=True, mono=True)
    f_s = load_font(20, bold=True, mono=True)

    draw.rectangle([16, 16, S - 16, 92], fill=(24, 38, 54), outline=(68, 128, 172), width=3)
    draw.text((38, 38), "VCCS VHF/UHF  —  SVBC TWR  POS 1", fill=(116, 236, 214), font=f_hdr)
    draw.ellipse([S - 72, 38, S - 36, 74], fill=(64, 242, 122))

    tiles = [
        ("TWR PRI", "118.100", "TX / RX", (26, 92, 62), (82, 250, 148)),
        ("GND CTL", "121.900", "RX ACT", (22, 74, 98), (94, 224, 255)),
        ("APP BLA", "119.500", "STBY", (34, 48, 66), (176, 208, 228)),
        ("ATIS", "127.600", "AUTO TX", (68, 62, 26), (255, 222, 92)),
        ("EMERG", "121.500", "GUARD", (118, 24, 28), (255, 118, 118)),
        ("A/G IUAC", "122.800", "TX / RX", (26, 92, 62), (82, 250, 148)),
        ("BOMBEROS", "HOTLINE", "SSEI", (96, 48, 22), (255, 176, 92)),
        ("PLATAF", "INTERC", "APRON", (34, 48, 66), (176, 208, 228)),
        ("ACC MIQ", "DIRECT", "SECTOR", (34, 48, 66), (176, 208, 228)),
    ]
    tw, th = 310, 214
    for idx, (name, freq, st, bg, accent) in enumerate(tiles):
        r, c = divmod(idx, 3)
        x0 = 28 + c * (tw + 19)
        y0 = 122 + r * (th + 20)
        draw.rectangle([x0, y0, x0 + tw, y0 + th], fill=bg, outline=accent, width=4)
        draw.rectangle([x0 + 16, y0 + 18, x0 + 36, y0 + 38], fill=accent)
        draw.text((x0 + 50, y0 + 14), name, fill=(242, 248, 252), font=f_t)
        draw.text((x0 + 22, y0 + 82), freq, fill=accent, font=f_f)
        draw.text((x0 + 22, y0 + 158), st, fill=(216, 232, 242), font=f_s)

    # Audio bar meter strip
    draw.rectangle([28, 840, S - 28, S - 30], fill=(22, 32, 44), outline=(58, 102, 134), width=3)
    draw.text((48, 862), "MIC TX LEVEL", fill=(182, 212, 232), font=f_s)
    for k in range(28):
        bx = 48 + k * 33
        col = (64, 240, 128) if k < 18 else ((255, 210, 68) if k < 24 else (255, 86, 86))
        if k > 20:
            col = (44, 58, 72)
        draw.rectangle([bx, 902, bx + 24, 956], fill=col)
    img.save(out_dir / "m2_panel_vccs.png")


def gen_overhead_clocks(out_dir: Path) -> None:
    """1280x720 (16:9) crisp overhead TWR Master Clock & ATIS LCD (Vaisala/Frequentis dark-slate UI)."""
    W, H = 1280, 720
    img = Image.new("RGB", (W, H), (10, 16, 24))
    draw = ImageDraw.Draw(img)

    # Subtle background grid feel + border
    draw.rectangle([0, 0, W - 1, H - 1], outline=(38, 54, 72), width=3)
    # Header bar
    draw.rectangle([0, 0, W, 64], fill=(16, 26, 40))
    draw.line([(0, 64), (W, 64)], fill=(54, 96, 132), width=2)
    f_hdr = load_font(22, bold=True)
    f_hdr_r = load_font(20, bold=True, mono=True)
    draw.ellipse([24, 24, 38, 38], fill=(46, 224, 128))
    draw.text((50, 19), "SVBC · BARCELONA TWR — MASTER CLOCK & ATIS", fill=(214, 228, 242), font=f_hdr)
    draw.text((W - 150, 21), "SYNC GNSS", fill=(86, 220, 162), font=f_hdr_r)

    def _card(x0: int, y0: int, x1: int, y1: int, title: str, accent: tuple[int, int, int]) -> None:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=(14, 22, 34), outline=(42, 60, 80), width=2)
        draw.rectangle([x0 + 18, y0 + 16, x0 + 24, y0 + 40], fill=accent)
        draw.text((x0 + 36, y0 + 15), title, fill=(160, 184, 206), font=load_font(22, bold=True))
        draw.line([(x0 + 18, y0 + 52), (x1 - 18, y0 + 52)], fill=(30, 44, 60), width=1)

    # Top row: UTC / ZULU and LOCAL / VET (UTC-4)
    _card(32, 92, 624, 386, "UTC / ZULU", (255, 88, 82))
    f_clk = load_font(98, bold=True, mono=True)
    f_sec = load_font(56, bold=True, mono=True)
    f_sub = load_font(19, bold=True, mono=True)
    draw.text((66, 174), "16:42", fill=(255, 96, 90), font=f_clk)
    draw.text((406, 212), ":18 Z", fill=(255, 138, 130), font=f_sec)
    draw.text((68, 318), "20 DEC 2026 · DAY 354 · GPS LOCKED", fill=(162, 178, 194), font=f_sub)

    _card(656, 92, 1248, 386, "LOCAL / VET (UTC-4)", (68, 218, 255))
    draw.text((690, 174), "12:42", fill=(78, 226, 255), font=f_clk)
    draw.text((1030, 212), ":18", fill=(138, 234, 255), font=f_sec)
    draw.text((692, 318), "BARCELONA, VE · ELEV 30 FT MSL", fill=(162, 178, 194), font=f_sub)

    # Bottom row: PISTA EN USO RWY 15 and ATIS INFO BRAVO
    _card(32, 414, 624, 672, "PISTA EN USO · RWY 15", (52, 226, 132))
    draw.rounded_rectangle([466, 424, 606, 458], radius=6, fill=(22, 92, 54), outline=(56, 226, 136), width=2)
    draw.text((490, 429), "ACTIVE", fill=(168, 255, 200), font=load_font(20, bold=True, mono=True))
    draw.text((64, 488), "RWY 15", fill=(86, 240, 152), font=load_font(62, bold=True, mono=True))
    draw.text((318, 502), "LDA 3000 m", fill=(196, 214, 228), font=load_font(26, bold=True, mono=True))
    draw.text((318, 536), "ILS 111.30 MHz", fill=(140, 210, 250), font=load_font(22, bold=True, mono=True))
    draw.line([(60, 578), (596, 578)], fill=(30, 44, 60), width=1)
    f_kv = load_font(21, bold=True, mono=True)
    f_kv_sm = load_font(19, bold=True, mono=True)
    draw.text((64, 594), "CRS 152° · PAPI 3.0° · ALS STEP 3", fill=(214, 226, 238), font=f_kv)
    draw.text((64, 628), "MINIMA: CAT I (DA 230 FT) · RVR > 1500 m", fill=(154, 178, 198), font=load_font(19, bold=False, mono=True))

    _card(656, 414, 1248, 672, "ATIS INFO BRAVO", (255, 202, 72))
    draw.rounded_rectangle([1072, 424, 1230, 458], radius=6, fill=(78, 58, 18), outline=(255, 202, 72), width=2)
    draw.text((1092, 429), "127.60 MHz", fill=(255, 226, 128), font=load_font(19, bold=True, mono=True))
    draw.text((690, 492), "INFO B", fill=(255, 210, 82), font=load_font(58, bold=True, mono=True))
    draw.text((942, 496), "COND: DRY", fill=(120, 240, 168), font=load_font(28, bold=True, mono=True))
    draw.text((942, 534), "TL: FL050", fill=(214, 226, 238), font=load_font(24, bold=True, mono=True))
    draw.line([(684, 578), (1220, 578)], fill=(30, 44, 60), width=1)
    draw.text((688, 594), "TWR 118.10 · GND 121.90 · APP 119.50", fill=(214, 226, 238), font=f_kv_sm)
    draw.text((688, 628), "ISSUE 1642Z · NO NOTAM CLOSURES", fill=(154, 178, 198), font=load_font(19, bold=False, mono=True))

    img.save(out_dir / "m2_relojes_utc_meteo.png")


def gen_techo_meteo_der(out_dir: Path) -> None:
    """1280x720 (16:9) crisp overhead AWOS live telemetry LCD matching SVBC tower weather console."""
    W, H = 1280, 720
    img = Image.new("RGB", (W, H), (10, 16, 24))
    draw = ImageDraw.Draw(img)

    draw.rectangle([0, 0, W - 1, H - 1], outline=(38, 54, 72), width=3)
    draw.rectangle([0, 0, W, 64], fill=(16, 26, 40))
    draw.line([(0, 64), (W, 64)], fill=(54, 96, 132), width=2)
    draw.ellipse([24, 24, 38, 38], fill=(64, 218, 255))
    draw.text((50, 19), "AWOS / METEOROLOGÍA AERONÁUTICA — SVBC RWY 15 LIVE TELEMETRY", fill=(214, 228, 242), font=load_font(22, bold=True))
    draw.text((W - 150, 21), "LIVE 16:42Z", fill=(96, 236, 162), font=load_font(20, bold=True, mono=True))

    # Left panel: calibrated circular compass wind rose
    draw.rounded_rectangle([32, 92, 544, 618], radius=10, fill=(14, 22, 34), outline=(42, 60, 80), width=2)
    draw.rectangle([50, 108, 56, 132], fill=(64, 238, 148))
    draw.text((68, 107), "SURFACE WIND · RWY 15 ANEMOMETER", fill=(160, 184, 206), font=load_font(20, bold=True))
    draw.line([(50, 144), (526, 144)], fill=(30, 44, 60), width=1)

    cx, cy, r = 288, 356, 158
    for rr in (r, int(r * 0.72), int(r * 0.44)):
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(48, 72, 96), width=2 if rr == r else 1)

    # Runway 15/33 subtle indicator bar inside compass
    ang_rwy = math.radians(152 - 90)
    dx_r, dy_r = math.cos(ang_rwy) * 108, math.sin(ang_rwy) * 108
    draw.line([(cx - dx_r, cy - dy_r), (cx + dx_r, cy + dy_r)], fill=(48, 66, 84), width=14)
    draw.line([(cx - dx_r, cy - dy_r), (cx + dx_r, cy + dy_r)], fill=(120, 142, 162), width=2)

    # Degree ticks
    for deg in range(0, 360, 10):
        a = math.radians(deg - 90)
        in_r = r - (16 if deg % 30 == 0 else 8)
        draw.line(
            [(cx + math.cos(a) * in_r, cy + math.sin(a) * in_r), (cx + math.cos(a) * r, cy + math.sin(a) * r)],
            fill=(152, 182, 208) if deg % 30 == 0 else (66, 88, 112),
            width=3 if deg % 90 == 0 else (2 if deg % 30 == 0 else 1),
        )
    f_card = load_font(20, bold=True, mono=True)
    for deg, lbl in ((0, "N"), (90, "E"), (180, "S"), (270, "W")):
        a = math.radians(deg - 90)
        tx = cx + math.cos(a) * (r + 22) - 7
        ty = cy + math.sin(a) * (r + 22) - 12
        draw.text((tx, ty), lbl, fill=(214, 232, 246), font=f_card)

    # Gust variation arc (050° to 095°)
    draw.arc([cx - r + 8, cy - r + 8, cx + r - 8, cy + r - 8], start=50 - 90, end=95 - 90, fill=(255, 198, 66), width=8)
    # Wind arrow 070°
    aw = math.radians(70 - 90)
    tip = (cx + math.cos(aw) * (r - 18), cy + math.sin(aw) * (r - 18))
    base_l = (cx + math.cos(aw + 0.14) * (r - 58), cy + math.sin(aw + 0.14) * (r - 58))
    base_r = (cx + math.cos(aw - 0.14) * (r - 58), cy + math.sin(aw - 0.14) * (r - 58))
    draw.polygon([tip, base_l, base_r], fill=(64, 246, 148))
    draw.line([(cx + math.cos(aw) * 56, cy + math.sin(aw) * 56), (cx + math.cos(aw) * (r - 48), cy + math.sin(aw) * (r - 48))], fill=(64, 246, 148), width=4)

    # Center readout inside wind rose
    draw.ellipse([cx - 64, cy - 64, cx + 64, cy + 64], fill=(10, 16, 26), outline=(64, 238, 148), width=2)
    draw.text((cx - 34, cy - 40), "070°", fill=(166, 214, 242), font=load_font(26, bold=True, mono=True))
    draw.text((cx - 42, cy - 8), "11 KT", fill=(78, 250, 152), font=load_font(30, bold=True, mono=True))
    draw.text((cx - 26, cy + 28), "G15", fill=(255, 204, 72), font=load_font(22, bold=True, mono=True))

    draw.text((76, 562), "XWIND: 2 KT RIGHT   ·   HWIND: 11 KT", fill=(196, 218, 234), font=load_font(20, bold=True, mono=True))

    # Right 2x2 telemetry cards
    cards = [
        (574, 92, 900, 342, "ALTIMETER · QNH", (255, 202, 72), "1013", "hPa", "29.92 inHg   ·   STD +0"),
        (922, 92, 1248, 342, "FIELD PRESS · QFE", (255, 166, 86), "1012", "hPa", "29.89 inHg   ·   ELEV 30 FT"),
        (574, 368, 900, 618, "TEMP / DEW POINT", (88, 206, 255), "30°/23°", "C", "RH 66%   ·   DA 1,740 FT"),
        (922, 368, 1248, 618, "VIS / CEILING", (92, 240, 168), "10+ KM", "CAV", "FEW025   ·   RVR > 1500 m"),
    ]
    for x0, y0, x1, y1, title, acc, val, unit, foot in cards:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=(14, 22, 34), outline=(42, 60, 80), width=2)
        draw.rectangle([x0 + 18, y0 + 16, x0 + 24, y0 + 40], fill=acc)
        draw.text((x0 + 36, y0 + 16), title, fill=(160, 184, 206), font=load_font(19, bold=True))
        draw.line([(x0 + 18, y0 + 50), (x1 - 18, y0 + 50)], fill=(30, 44, 60), width=1)
        f_v = load_font(54 if len(val) <= 5 else 46, bold=True, mono=True)
        draw.text((x0 + 26, y0 + 96), val, fill=acc, font=f_v)
        draw.text((x1 - 74, y0 + 120), unit, fill=(176, 198, 218), font=load_font(22, bold=True, mono=True))
        draw.line([(x0 + 18, y1 - 54), (x1 - 18, y1 - 54)], fill=(30, 44, 60), width=1)
        draw.text((x0 + 24, y1 - 40), foot, fill=(176, 196, 214), font=load_font(17, bold=False, mono=True))

    # Footer METAR ticker
    draw.rounded_rectangle([32, 640, 1248, 696], radius=8, fill=(12, 20, 32), outline=(48, 86, 120), width=2)
    draw.text((52, 654), "METAR SVBC 201642Z 07011G15KT 9999 FEW025 30/23 Q1013 NOSIG", fill=(142, 232, 255), font=load_font(24, bold=True, mono=True))

    img.save(out_dir / "m2_techo_meteo_der.png")


def gen_paper_flight_strips(out_dir: Path) -> None:
    """1024x512 authentic ICAO paper flight progress strips."""
    W, H = 1024, 512
    img = Image.new("RGB", (W, H), (242, 238, 224))
    draw = ImageDraw.Draw(img)
    f_big = load_font(32, bold=True, mono=True)
    f_md = load_font(22, bold=True, mono=True)
    f_sm = load_font(18, bold=False, mono=True)

    rows = [
        ((212, 232, 246), "V0412", "A320/M", "4312", "SVMI-SVBC", "045", "1645Z", "R15"),
        ((248, 240, 208), "CON502", "B738/M", "5104", "SVBC-SVMI", "F310", "1639Z", "R15"),
        ((218, 242, 222), "YV104E", "C152/L", "1200", "LOCAL IUAC", "015", "T&G", "R15"),
        ((248, 240, 208), "AVN304", "E190/M", "5218", "SVBC-SVCS", "F260", "HOLD", "TWY A"),
    ]
    sh = H // 4
    for i, (bg, cs, typ, ssr, rt, alt, eta, note) in enumerate(rows):
        y0 = i * sh
        draw.rectangle([4, y0 + 4, W - 4, y0 + sh - 4], fill=bg, outline=(72, 76, 82), width=3)
        for vx in (225, 385, 585, 760, 890):
            draw.line([(vx, y0 + 4), (vx, y0 + sh - 4)], fill=(96, 102, 108), width=2)
        draw.line([(225, y0 + sh // 2), (W - 4, y0 + sh // 2)], fill=(120, 126, 132), width=1)
        draw.text((22, y0 + 22), cs, fill=(18, 22, 32), font=f_big)
        draw.text((22, y0 + 68), typ, fill=(44, 52, 66), font=f_sm)
        draw.text((246, y0 + 22), f"A{ssr}", fill=(20, 44, 92), font=f_md)
        draw.text((246, y0 + 72), eta, fill=(140, 28, 28), font=f_md)
        draw.text((406, y0 + 22), rt, fill=(18, 22, 32), font=f_md)
        draw.text((406, y0 + 72), "CLR IFR/VFR", fill=(54, 62, 72), font=f_sm)
        draw.text((612, y0 + 26), alt, fill=(18, 22, 32), font=f_big)
        draw.text((780, y0 + 26), note, fill=(18, 22, 32), font=f_md)
        draw.text((906, y0 + 28), "OK", fill=(18, 98, 42), font=f_md)
    img.save(out_dir / "m2_fichas_vuelo.png")


def gen_cork_bulletin_board(out_dir: Path) -> None:
    """2048x1024 ATC cork bulletin board with pinned charts & memos."""
    W, H = 2048, 1024
    cork = Image.open(out_dir / "m2_corcho_acustico_diff.png").convert("RGB")
    board = Image.new("RGB", (W, H))
    board.paste(cork, (0, 0))
    board.paste(cork, (1024, 0))
    draw = ImageDraw.Draw(board)

    f_hdr = load_font(34, bold=True)
    f_t = load_font(26, bold=True)
    f_b = load_font(21, bold=False, mono=True)

    def pinned_card(x0, y0, x1, y1, bg, pin_col):
        draw.rectangle([x0 + 8, y0 + 10, x1 + 8, y1 + 10], fill=(38, 24, 14))
        draw.rectangle([x0, y0, x1, y1], fill=bg, outline=(160, 158, 150), width=2)
        cx = (x0 + x1) // 2
        draw.ellipse([cx - 12, y0 + 12, cx + 12, y0 + 36], fill=pin_col, outline=(30, 30, 30), width=2)

    # Banner top-left
    pinned_card(70, 62, 740, 500, (248, 247, 242), (200, 32, 32))
    draw.rectangle([70, 62, 740, 130], fill=(16, 48, 96))
    draw.text((100, 78), "IUAC NÚCLEO ORIENTE — SVBC", fill=(250, 250, 255), font=f_hdr)
    lines = [
        "FRECUENCIAS OPERACIONALES:",
        "• TWR BARCELONA : 118.100 MHz",
        "• GROUND / ROD  : 121.900 MHz",
        "• APP BARCELONA : 119.500 MHz",
        "• ATIS          : 127.600 MHz",
        "• EMERGENCIA    : 121.500 MHz",
        "• ESCUELA IUAC  : 122.800 MHz",
    ]
    for i, ln in enumerate(lines):
        draw.text((104, 162 + i * 44), ln, fill=(24, 34, 48), font=f_b)

    # Mini aerodrome chart center
    pinned_card(790, 62, 1380, 720, (242, 246, 250), (36, 108, 200))
    draw.text((826, 98), "CARTA AERÓDROMO SVBC", fill=(16, 48, 96), font=f_t)
    draw.rectangle([824, 146, 1346, 680], fill=(228, 236, 242), outline=(80, 102, 128), width=2)
    draw.line([(920, 210), (1230, 620)], fill=(44, 52, 62), width=24)
    draw.line([(990, 630), (1180, 200)], fill=(64, 74, 86), width=18)
    draw.text((900, 174), "RWY 15", fill=(16, 96, 44), font=f_b)
    draw.text((1205, 628), "RWY 33", fill=(24, 34, 48), font=f_b)
    draw.text((1170, 166), "RWY 02", fill=(24, 34, 48), font=f_b)
    draw.text((930, 636), "RWY 20", fill=(24, 34, 48), font=f_b)
    draw.rectangle([1095, 360, 1185, 430], fill=(255, 212, 92), outline=(140, 92, 20), width=2)
    draw.text((1106, 384), "IUAC", fill=(24, 28, 36), font=f_b)

    # NOTAM card right
    pinned_card(1430, 62, 1980, 560, (255, 248, 205), (218, 152, 18))
    draw.text((1466, 96), "NOTAM ACTIVOS", fill=(140, 48, 14), font=f_hdr)
    notams = [
        "A0412/26 SVBC",
        "RWY 15/33 OPERATIVA",
        "VFR ESCUELA ACTIVO",
        "ZONA SUR 015-035",
        "",
        "A0418/26 SVBC",
        "LUCES PAPI RWY 15",
        "CALIBRADAS OK",
    ]
    for i, ln in enumerate(notams):
        draw.text((1466, 166 + i * 44), ln, fill=(38, 32, 18), font=f_b)

    # Emergency checklist bottom-left
    pinned_card(70, 548, 740, 956, (252, 240, 240), (200, 32, 32))
    draw.rectangle([70, 548, 740, 608], fill=(168, 24, 28))
    draw.text((100, 562), "EMERGENCIA TWR / SSEI", fill=(255, 255, 255), font=f_t)
    em = [
        "1. CONFIRMAR TIPO / POB / COMB",
        "2. ALARMA SSEI BOMBEROS CAT 7",
        "3. DESPEJAR RWY 15/33",
        "4. NOTIFICAR APP 119.500",
        "5. REGISTRAR EN LIBRO NOV.",
    ]
    for i, ln in enumerate(em):
        draw.text((104, 646 + i * 54), ln, fill=(58, 18, 18), font=f_b)

    # Internal phones bottom-right
    pinned_card(1430, 608, 1980, 956, (242, 248, 242), (32, 152, 72))
    draw.text((1466, 642), "TELÉFONOS INTERNOS", fill=(20, 88, 42), font=f_t)
    phones = [
        "JEFE TWR   : EXT 101",
        "APP BLA    : EXT 104",
        "METEO AWOS : EXT 108",
        "SSEI BASE  : EXT 911",
        "TÉCNICO    : EXT 214",
    ]
    for i, ln in enumerate(phones):
        draw.text((1466, 706 + i * 44), ln, fill=(22, 42, 28), font=f_b)

    board.save(out_dir / "m2_cartelera_corcho_atc.png")


def gen_decals_and_keyboard(out_dir: Path) -> None:
    # 1. Green EXIT / SALIDA sign (512x256)
    ex = Image.new("RGB", (512, 256), (12, 128, 62))
    d = ImageDraw.Draw(ex)
    d.rectangle([10, 10, 502, 246], outline=(235, 255, 242), width=10)
    d.text((78, 52), "SALIDA", fill=(246, 255, 248), font=load_font(86, bold=True))
    d.text((178, 156), "EXIT", fill=(225, 255, 232), font=load_font(54, bold=True))
    ex.save(out_dir / "m2_letrero_salida.png")

    # 2. Electrical panel warning & breaker directory (512x512)
    el = Image.new("RGB", (512, 512), (242, 202, 34))
    d = ImageDraw.Draw(el)
    d.rectangle([8, 8, 504, 504], outline=(20, 20, 20), width=10)
    d.polygon([(256, 38), (382, 236), (130, 236)], fill=(242, 202, 34), outline=(18, 18, 18))
    d.line([(256, 38), (382, 236), (130, 236), (256, 38)], fill=(18, 18, 18), width=12)
    d.polygon([(264, 90), (222, 166), (258, 166), (240, 222), (294, 146), (256, 146)], fill=(18, 18, 18))
    d.rectangle([18, 258, 494, 348], fill=(18, 18, 18))
    d.text((98, 266), "PELIGRO 220V", fill=(246, 206, 38), font=load_font(46, bold=True))
    d.text((88, 316), "RIESGO ELÉCTRICO", fill=(255, 255, 255), font=load_font(26, bold=True))
    d.rectangle([28, 368, 484, 482], fill=(245, 245, 242), outline=(20, 20, 20), width=4)
    d.text((48, 382), "TABLERO TWR / UPS-1", fill=(20, 20, 20), font=load_font(30, bold=True))
    d.text((48, 424), "C1: CONSOLA   C2: RADIOS VHF", fill=(40, 40, 40), font=load_font(22, bold=True, mono=True))
    d.text((48, 452), "C3: ILUM.     C4: A/C", fill=(40, 40, 40), font=load_font(22, bold=True, mono=True))
    el.save(out_dir / "m2_tablero_electrico_etiqueta.png")

    # 3. Fire extinguisher CO2 placard (512x512)
    fe = Image.new("RGB", (512, 512), (250, 250, 250))
    d = ImageDraw.Draw(fe)
    d.rectangle([10, 10, 502, 502], fill=(188, 24, 28), outline=(255, 255, 255), width=12)
    d.rectangle([28, 28, 484, 152], fill=(255, 255, 255))
    d.text((82, 54), "EXTINTOR", fill=(188, 24, 28), font=load_font(68, bold=True))
    # Stylized extinguisher icon
    d.rounded_rectangle([196, 210, 316, 400], radius=26, fill=(255, 255, 255))
    d.rectangle([238, 178, 274, 212], fill=(255, 255, 255))
    d.line([(274, 188), (344, 170)], fill=(255, 255, 255), width=12)
    d.polygon([(338, 240), (376, 300), (326, 300)], fill=(255, 255, 255))
    d.line([(238, 188), (190, 200), (190, 278)], fill=(255, 255, 255), width=10)
    d.text((196, 418), "CO₂", fill=(255, 255, 255), font=load_font(64, bold=True))
    fe.save(out_dir / "m2_extintor_senal.png")

    # 4. Mechanical ATC keyboard top layout (1024x384)
    kb = Image.new("RGB", (1024, 384), (24, 27, 32))
    d = ImageDraw.Draw(kb)
    d.rounded_rectangle([12, 12, 1012, 372], radius=16, fill=(30, 34, 40), outline=(58, 64, 72), width=4)
    rows = [
        (16, 30, 48, 42, ["ESC", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", "PRT", "SCR", "PAU"]),
        (15, 88, 54, 46, ["~", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "BS"]),
        (15, 146, 54, 46, ["TAB", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", "\\"]),
        (14, 204, 54, 46, ["CAP", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'", "ENT"]),
        (13, 262, 54, 46, ["SHF", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "SHF"]),
    ]
    fk = load_font(15, bold=True, mono=True)
    for _, ry, kw, kh, keys in rows:
        x = 34
        for k in keys:
            w = kw * (2 if k in ("BS", "ENT", "SHF") else (1.4 if k in ("TAB", "CAP") else 1))
            w = int(w)
            fill = (68, 32, 32) if k == "ESC" else ((28, 66, 86) if k.startswith("F") else (46, 51, 58))
            d.rounded_rectangle([x, ry, x + w, ry + kh], radius=6, fill=fill, outline=(18, 20, 24), width=2)
            d.text((x + 8, ry + 12), k, fill=(224, 232, 238), font=fk)
            x += w + 6
    # Bottom row + spacebar
    x = 34
    for k, w in [("CTL", 70), ("ALT", 66), ("SPACE", 390), ("ALT", 66), ("FN", 62), ("CTL", 70)]:
        d.rounded_rectangle([x, 318, x + w, 358], radius=6, fill=(46, 51, 58), outline=(18, 20, 24), width=2)
        if k != "SPACE":
            d.text((x + 12, 330), k, fill=(224, 232, 238), font=fk)
        x += w + 8
    kb.save(out_dir / "m2_teclado_atc.png")


def _project_world_to_panel(
    pts_w: np.ndarray,
    panel: str,
    width: int,
    height: int,
    eye: np.ndarray,
    h_twr: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Project virtual airport coords (gx, gy, gz) relative to tower base onto a physical cabin screen panel."""
    # Virtual eye is at (0, 0, h_twr); physical eye is `eye`
    rel = pts_w - np.array([0.0, 0.0, h_twr], dtype=np.float64)
    rx, ry, rz = rel[..., 0], rel[..., 1], rel[..., 2]
    z0, z1 = 14.203, 15.812

    if panel == "west":
        # Plane X = -4.981, Y in [29.220, 32.235]
        dx = -4.981 - eye[0]
        valid = rx < -1e-4
        s = np.where(valid, dx / np.where(valid, rx, -1.0), -1.0)
        py_phys = eye[1] + s * ry
        pz_phys = eye[2] + s * rz
        u = (py_phys - 29.220) / (32.235 - 29.220)
    elif panel == "north":
        # Plane Y = 32.231, X in [-4.985, -1.115]
        dy = 32.231 - eye[1]
        valid = ry > 1e-4
        s = np.where(valid, dy / np.where(valid, ry, 1.0), -1.0)
        px_phys = eye[0] + s * rx
        pz_phys = eye[2] + s * rz
        u = (px_phys - (-4.985)) / (-1.115 - (-4.985))
    elif panel == "east":
        # Plane X = -1.119, Y in [32.235 -> 28.405]
        dx = -1.119 - eye[0]
        valid = rx > 1e-4
        s = np.where(valid, dx / np.where(valid, rx, 1.0), -1.0)
        py_phys = eye[1] + s * ry
        pz_phys = eye[2] + s * rz
        u = (32.235 - py_phys) / (32.235 - 28.405)
    else:
        raise ValueError(panel)

    v = (pz_phys - z0) / (z1 - z0)
    px = u * width - 0.5
    py = (1.0 - v) * height - 0.5
    return px, py, valid & (s > 0.0)


def _draw_box_3d(
    draw: ImageDraw.ImageDraw,
    panel: str,
    width: int,
    height: int,
    eye: np.ndarray,
    h_twr: float,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    col_top: tuple[int, int, int],
    col_front: tuple[int, int, int],
    col_side: tuple[int, int, int],
    col_back: tuple[int, int, int] | None = None,
    outline: tuple[int, int, int] | None = None,
    windows: bool = False,
) -> None:
    """Draw a simple distance-culled 3D building/structure box projected accurately onto a screen panel."""
    if col_back is None:
        col_back = col_front
    corners = np.array(
        [
            [x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
            [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1],
        ],
        dtype=np.float64,
    )
    cam = np.array([0.0, 0.0, h_twr], dtype=np.float64)
    faces = [
        ([0, 1, 5, 4], col_front, np.array([0.0, -1.0, 0.0]), "y0"),  # South face (-Y)
        ([2, 3, 7, 6], col_back, np.array([0.0, 1.0, 0.0]), "y1"),    # North face (+Y)
        ([1, 2, 6, 5], col_side, np.array([1.0, 0.0, 0.0]), "x1"),    # East face (+X)
        ([3, 0, 4, 7], col_side, np.array([-1.0, 0.0, 0.0]), "x0"),   # West face (-X)
        ([4, 5, 6, 7], col_top, np.array([0.0, 0.0, 1.0]), "z1"),     # Roof (+Z)
    ]
    visible_faces = []
    for idxs, col, normal, ftag in faces:
        fc = corners[idxs].mean(axis=0)
        to_cam = cam - fc
        if float(np.dot(to_cam, normal)) <= 0.0:
            continue
        dist = float(np.linalg.norm(to_cam))
        visible_faces.append((dist, idxs, col, ftag))
    visible_faces.sort(key=lambda t: -t[0])

    for _dist, idxs, col, ftag in visible_faces:
        px, py, ok = _project_world_to_panel(corners[idxs], panel, width, height, eye, h_twr)
        if not np.all(ok):
            continue
        if np.max(px) < -200 or np.min(px) > width + 200 or np.max(py) < -200 or np.min(py) > height + 200:
            continue
        poly = [(float(a), float(b)) for a, b in zip(px, py)]
        draw.polygon(poly, fill=col, outline=outline)

        if windows and ftag in ("y0", "x0", "x1", "y1"):
            # Continuous recessed horizontal glass ribbon bands on terminal/hangar facades
            for band_z0, band_z1 in ((z0 + (z1 - z0) * 0.24, z0 + (z1 - z0) * 0.46), (z0 + (z1 - z0) * 0.58, z0 + (z1 - z0) * 0.80)):
                if ftag == "y0":
                    pts_b = np.array([[x0, y0 - 0.1, band_z0], [x1, y0 - 0.1, band_z0], [x1, y0 - 0.1, band_z1], [x0, y0 - 0.1, band_z1]])
                elif ftag == "y1":
                    pts_b = np.array([[x1, y1 + 0.1, band_z0], [x0, y1 + 0.1, band_z0], [x0, y1 + 0.1, band_z1], [x1, y1 + 0.1, band_z1]])
                elif ftag == "x1":
                    pts_b = np.array([[x1 + 0.1, y0, band_z0], [x1 + 0.1, y1, band_z0], [x1 + 0.1, y1, band_z1], [x1 + 0.1, y0, band_z1]])
                else:
                    pts_b = np.array([[x0 - 0.1, y1, band_z0], [x0 - 0.1, y0, band_z0], [x0 - 0.1, y0, band_z1], [x0 - 0.1, y1, band_z1]])
                bx, by, bok = _project_world_to_panel(pts_b, panel, width, height, eye, h_twr)
                if np.all(bok):
                    draw.polygon([(float(a), float(b)) for a, b in zip(bx, by)], fill=(58, 92, 122))
                    # Subtle vertical mullions
                    n_mul = 8
                    for k in range(1, n_mul):
                        t = k / float(n_mul)
                        p_bot = pts_b[0] * (1 - t) + pts_b[1] * t
                        p_top = pts_b[3] * (1 - t) + pts_b[2] * t
                        mx, my, mok = _project_world_to_panel(np.array([p_bot, p_top]), panel, width, height, eye, h_twr)
                        if np.all(mok):
                            draw.line([(float(mx[0]), float(my[0])), (float(mx[1]), float(my[1]))], fill=(165, 178, 190), width=1)


def _draw_aircraft_3d(
    draw: ImageDraw.ImageDraw,
    panel: str,
    width: int,
    height: int,
    eye: np.ndarray,
    h_twr: float,
    pos: tuple[float, float, float],
    heading_deg: float,
    pitch_deg: float,
    scale: float,
    livery: tuple[int, int, int],
    belly: tuple[int, int, int],
    landing_lights: bool = False,
    gear_down: bool = True,
) -> None:
    """Draw a stylized high-detail commercial jet projected in exact 3D perspective onto a screen panel."""
    rad_h = math.radians(heading_deg)
    rad_p = math.radians(pitch_deg)
    # Local coords: +X nose, +Y left wing, +Z up
    def local_to_world(pts_l: list[tuple[float, float, float]]) -> np.ndarray:
        arr = np.array(pts_l, dtype=np.float64) * scale
        cp, sp = math.cos(rad_p), math.sin(rad_p)
        ch, sh = math.cos(rad_h), math.sin(rad_h)
        # Pitch around Y
        xp = arr[:, 0] * cp - arr[:, 2] * sp
        yp = arr[:, 1]
        zp = arr[:, 0] * sp + arr[:, 2] * cp
        # Heading around Z (0 deg = +X East)
        wx = pos[0] + xp * ch - yp * sh
        wy = pos[1] + xp * sh + yp * ch
        wz = pos[2] + zp
        return np.stack([wx, wy, wz], axis=-1)

    def proj_poly(pts_l, fill, outline=None):
        px, py, ok = _project_world_to_panel(local_to_world(pts_l), panel, width, height, eye, h_twr)
        if not np.all(ok):
            return False
        if np.max(px) < -150 or np.min(px) > width + 150 or np.max(py) < -150 or np.min(py) > height + 150:
            return False
        draw.polygon([(float(a), float(b)) for a, b in zip(px, py)], fill=fill, outline=outline)
        return True

    def proj_line(pts_l, fill, w=2):
        px, py, ok = _project_world_to_panel(local_to_world(pts_l), panel, width, height, eye, h_twr)
        if not np.all(ok):
            return
        draw.line([(float(a), float(b)) for a, b in zip(px, py)], fill=fill, width=w)

    # Soft ground shadow ONLY when near ground (taxiing), drawn cleanly with RGBA alpha
    if pos[2] < 4.0:
        sh_pts = local_to_world([(18, 0, -pos[2]), (3, 15, -pos[2]), (-10, 12, -pos[2]), (-18, 0, -pos[2]), (-10, -12, -pos[2]), (3, -15, -pos[2])])
        sx, sy, sok = _project_world_to_panel(sh_pts, panel, width, height, eye, h_twr)
        if np.all(sok) and not (np.max(sx) < -150 or np.min(sx) > width + 150):
            draw.polygon([(float(a), float(b)) for a, b in zip(sx, sy)], fill=(46, 50, 54))

    # Main wings
    proj_poly([(3.5, 2.0, 2.8), (-3.8, 17.2, 4.1), (-6.8, 17.2, 4.1), (-4.0, 2.0, 2.8)], (196, 204, 214), (110, 118, 128))
    proj_poly([(3.5, -2.0, 2.8), (-3.8, -17.2, 4.1), (-6.8, -17.2, 4.1), (-4.0, -2.0, 2.8)], (184, 192, 204), (110, 118, 128))
    # Horizontal stabilizer
    proj_poly([(-13.5, 1.0, 3.8), (-17.2, 6.2, 4.4), (-19.2, 6.2, 4.4), (-17.0, 1.0, 3.8)], (190, 198, 208), (110, 118, 128))
    proj_poly([(-13.5, -1.0, 3.8), (-17.2, -6.2, 4.4), (-19.2, -6.2, 4.4), (-17.0, -1.0, 3.8)], (180, 188, 198), (110, 118, 128))
    # Vertical tail fin
    proj_poly([(-11.0, 0.0, 4.6), (-18.2, 0.0, 4.6), (-20.4, 0.0, 11.4), (-17.0, 0.0, 11.4)], livery, (60, 70, 86))
    # Fuselage upper & belly
    proj_poly([(18.8, 0.0, 3.0), (14.6, 0.0, 4.9), (-13.0, 0.0, 4.9), (-19.0, 0.0, 4.4), (-19.0, 0.0, 3.4), (-12.5, 0.0, 2.6), (14.5, 0.0, 2.5)], (232, 236, 240), (120, 128, 138))
    proj_poly([(18.5, 0.0, 2.9), (14.5, 0.0, 2.5), (-12.5, 0.0, 2.6), (-18.5, 0.0, 3.4), (-13.0, 0.0, 3.5), (14.6, 0.0, 3.4)], belly)
    # Cheatline stripe & cockpit windshield
    proj_line([(13.8, -0.5, 3.65), (-15.0, -0.5, 3.85)], livery, w=max(2, int(3 * scale)))
    proj_poly([(16.8, -0.4, 3.9), (15.1, -0.4, 4.55), (13.9, -0.4, 4.55), (15.2, -0.4, 3.9)], (34, 48, 64))
    # Engines under wings
    for ey in (5.6, -5.6):
        proj_poly([(2.8, ey, 1.5), (-1.5, ey, 1.5), (-1.5, ey, 2.85), (2.8, ey, 2.85)], (210, 214, 222), (80, 88, 98))
    # Landing gear struts + wheels
    if gear_down:
        for gx, gy in ((12.5, 0.0), (-1.5, 3.8), (-1.5, -3.8)):
            proj_line([(gx, gy, 2.6), (gx, gy, 0.3)], (55, 60, 68), w=max(2, int(2 * scale)))
            wpx, wpy, wok = _project_world_to_panel(local_to_world([(gx, gy, 0.35)]), panel, width, height, eye, h_twr)
            if np.all(wok):
                rr = max(2, int(3 * scale))
                draw.ellipse([float(wpx[0]) - rr, float(wpy[0]) - rr, float(wpx[0]) + rr, float(wpy[0]) + rr], fill=(24, 26, 30))

    # Navigation & landing lights (subtle realistic scale)
    nav_specs = [
        (((-4.9, 17.2, 4.15)), (255, 72, 72), 2),     # Port red
        (((-4.9, -17.2, 4.15)), (72, 245, 118), 2),   # Starboard green
        (((0.0, 0.0, 5.1)), (255, 84, 52), 2),        # Beacon
    ]
    if landing_lights:
        nav_specs.append(((18.9, 0.0, 2.9), (255, 244, 198), 4))
        nav_specs.append(((3.2, 3.4, 2.6), (255, 240, 188), 3))
        nav_specs.append(((3.2, -3.4, 2.6), (255, 240, 188), 3))
    for lpt, lcol, lrad in nav_specs:
        lpx, lpy, lok = _project_world_to_panel(local_to_world([lpt]), panel, width, height, eye, h_twr)
        if np.all(lok):
            x0, y0 = float(lpx[0]), float(lpy[0])
            draw.ellipse([x0 - lrad * 1.8, y0 - lrad * 1.8, x0 + lrad * 1.8, y0 + lrad * 1.8], fill=lcol)
            draw.ellipse([x0 - lrad, y0 - lrad, x0 + lrad, y0 + lrad], fill=(255, 255, 246))


def gen_sim_airport_panorama_270(out_dir: Path) -> None:
    """Generate 3 perspective-continuous panoramic simulator airport screens (W/N/E).
    Uses photorealistic control-tower photographs in `sim_photo_raw/` when available
    (horizon-aligned exact screen aspect crops + subtle seam luminance match + unsharp mask),
    falling back to procedural 3D raycasting otherwise."""
    raw_dir = out_dir / "sim_photo_raw"
    raw_specs = [
        ("oeste", (0, 113, 930, 609), (1920, 1024), "m2_sim_panoramica_oeste.png"),
        ("norte", (152, 116, 1344, 612), (2048, 852), "m2_sim_panoramica_norte.png"),
        ("este", (164, 122, 1344, 618), (2048, 860), "m2_sim_panoramica_este.png"),
    ]
    if all((raw_dir / f"sim_twr_{side}.jpg").is_file() for side, _, _, _ in raw_specs):
        cropped: list[tuple[np.ndarray, tuple[int, int], str]] = []
        for side, box, target_sz, fname in raw_specs:
            im = Image.open(raw_dir / f"sim_twr_{side}.jpg").convert("RGB").crop(box)
            cropped.append((np.asarray(im, dtype=np.float32), target_sz, fname))

        # Subtle cosine-feathered luminance match at NW (W.right<->N.left) and NE (N.right<->E.left) seams
        def _match_seam(left_arr: np.ndarray, right_arr: np.ndarray, band: int = 64) -> tuple[np.ndarray, np.ndarray]:
            l_mean = left_arr[:, -12:, :].mean(axis=(0, 1))
            r_mean = right_arr[:, :12, :].mean(axis=(0, 1))
            mid = 0.5 * (l_mean + r_mean)
            gain_l = np.clip(mid / np.maximum(l_mean, 1.0), 0.90, 1.12)
            gain_r = np.clip(mid / np.maximum(r_mean, 1.0), 0.90, 1.12)
            b = min(band, left_arr.shape[1], right_arr.shape[1])
            t = 0.5 * (1.0 + np.cos(np.linspace(np.pi, 0.0, b, dtype=np.float32)))  # 0 -> 1 toward right edge
            wl = 1.0 + t[None, :, None] * (gain_l[None, None, :] - 1.0)
            wr = 1.0 + t[None, ::-1, None] * (gain_r[None, None, :] - 1.0)
            out_l = left_arr.copy()
            out_r = right_arr.copy()
            out_l[:, -b:, :] = np.clip(out_l[:, -b:, :] * wl, 0.0, 255.0)
            out_r[:, :b, :] = np.clip(out_r[:, :b, :] * wr, 0.0, 255.0)
            return out_l, out_r

        arr_w, sz_w, fn_w = cropped[0]
        arr_n, sz_n, fn_n = cropped[1]
        arr_e, sz_e, fn_e = cropped[2]
        arr_w, arr_n = _match_seam(arr_w, arr_n, band=64)
        arr_n, arr_e = _match_seam(arr_n, arr_e, band=64)

        for arr, target_sz, fname in ((arr_w, sz_w, fn_w), (arr_n, sz_n, fn_n), (arr_e, sz_e, fn_e)):
            im_out = Image.fromarray(np.round(arr).astype(np.uint8), mode="RGB")
            im_out = im_out.resize(target_sz, Image.Resampling.LANCZOS)
            im_out = im_out.filter(ImageFilter.UnsharpMask(radius=1.0, percent=45, threshold=2))
            im_out.save(out_dir / fname, optimize=True)
        return

    W, H = 2048, 1024
    eye = np.array([-3.05, 30.35, 14.92], dtype=np.float64)
    h_twr = 28.0
    z0, z1 = 14.203, 15.812
    # Sun direction toward WNW low-afternoon sky
    sun_dir = np.array([-0.68, 0.68, 0.27], dtype=np.float64)
    sun_dir /= np.linalg.norm(sun_dir)

    u_1d = (np.arange(W, dtype=np.float64) + 0.5) / W
    v_1d = 1.0 - (np.arange(H, dtype=np.float64) + 0.5) / H
    u, v = np.meshgrid(u_1d, v_1d)
    pz = z0 + v * (z1 - z0)

    panels = [
        ("west", "m2_sim_panoramica_oeste.png"),
        ("north", "m2_sim_panoramica_norte.png"),
        ("east", "m2_sim_panoramica_este.png"),
    ]
    for pkey, fname in panels:
        if pkey == "west":
            px = np.full_like(u, -4.981)
            py = 29.220 + u * (32.235 - 29.220)
        elif pkey == "north":
            px = -4.985 + u * (-1.115 - (-4.985))
            py = np.full_like(u, 32.231)
        else:
            px = np.full_like(u, -1.119)
            py = 32.235 - u * (32.235 - 28.405)

        rx = px - eye[0]
        ry = py - eye[1]
        rz = pz - eye[2]
        norm = np.sqrt(rx * rx + ry * ry + rz * rz)
        dx, dy, dz = rx / norm, ry / norm, rz / norm

        az = np.arctan2(dx, dy)  # 0=North(+Y), -pi/2=West(-X), +pi/2=East(+X)
        el = np.arcsin(np.clip(dz, -1.0, 1.0))

        # --- SKY (continuous in (dx, dy, dz)) ---
        el_pos = np.clip(el / 0.55, 0.0, 1.0)
        sky_r = 166.0 * (1.0 - el_pos) + 48.0 * el_pos
        sky_g = 200.0 * (1.0 - el_pos) + 108.0 * el_pos
        sky_b = 230.0 * (1.0 - el_pos) + 188.0 * el_pos

        # Soft layered stratocumulus clouds (flatter horizontal bands in azimuth & elevation)
        c_u = az * 4.2 + 0.18 * np.sin(az * 9.0)
        c_v = el * 26.0
        cloud = (
            0.46 * np.sin(c_u * 1.1 + 0.35 * np.sin(c_v * 0.7)) * np.cos(c_v * 0.55)
            + 0.28 * np.sin(c_u * 2.5 + 1.4) * np.cos(c_v * 1.1 + 0.5)
            + 0.18 * np.cos(c_u * 5.3 - 0.8) * np.sin(c_v * 1.8)
            + 0.08 * np.sin(c_u * 9.7 + c_v * 2.4)
        )
        c_env = np.clip((el - 0.03) / 0.07, 0.0, 1.0) * np.clip((0.40 - el) / 0.14, 0.0, 1.0)
        c_mask = np.clip((cloud - 0.18) * 1.8, 0.0, 1.0) * c_env * 0.55
        sky_r = sky_r * (1.0 - c_mask) + 236.0 * c_mask
        sky_g = sky_g * (1.0 - c_mask) + 239.0 * c_mask
        sky_b = sky_b * (1.0 - c_mask) + 244.0 * c_mask

        # Warm afternoon sun glow toward WNW (calibrated so it doesn't blow out)
        sun_dot = np.clip(dx * sun_dir[0] + dy * sun_dir[1] + dz * sun_dir[2], 0.0, 1.0)
        glow = (sun_dot ** 34) * 0.28 + (sun_dot ** 260) * 0.42
        sky_r = np.clip(sky_r + 255.0 * glow, 0.0, 252.0)
        sky_g = np.clip(sky_g + 224.0 * glow, 0.0, 248.0)
        sky_b = np.clip(sky_b + 172.0 * glow, 0.0, 242.0)

        # Distant coastal mountain range silhouette along horizon
        mtn_h = (
            0.034
            + 0.016 * np.sin(az * 2.2 + 0.6)
            + 0.010 * np.sin(az * 5.4 - 0.8)
            + 0.005 * np.cos(az * 11.7 + 1.5)
        ) * np.clip(0.85 - 0.30 * np.cos(az - 0.9), 0.35, 1.15)
        mtn_mask = (el >= 0.0) & (el <= mtn_h)
        mtn_t = np.clip(el / np.maximum(mtn_h, 0.005), 0.0, 1.0)
        mtn_r = 96.0 + 38.0 * (1.0 - mtn_t)
        mtn_g = 114.0 + 42.0 * (1.0 - mtn_t)
        mtn_b = 136.0 + 44.0 * (1.0 - mtn_t)

        # Subtle horizon haze band
        haze = np.exp(-((el - 0.004) ** 2) / (0.042 ** 2))
        img_r = np.where(mtn_mask, mtn_r, sky_r)
        img_g = np.where(mtn_mask, mtn_g, sky_g)
        img_b = np.where(mtn_mask, mtn_b, sky_b)
        img_r = img_r * (1.0 - 0.34 * haze) + 196.0 * (0.34 * haze)
        img_g = img_g * (1.0 - 0.34 * haze) + 210.0 * (0.34 * haze)
        img_b = img_b * (1.0 - 0.34 * haze) + 224.0 * (0.34 * haze)

        # --- GROUND PLANE (t = -h_twr / dz) ---
        gmask = dz < -1e-4
        inv_dz = np.where(gmask, -h_twr / np.where(gmask, dz, -1.0), 1e6)
        gx = inv_dz * dx
        gy = inv_dz * dy
        dist = np.sqrt(gx * gx + gy * gy)

        # Natural olive-green airfield grass (fade high-frequency texture with distance to prevent aliasing)
        fade_tex = np.exp(-dist / 420.0)
        g_tex = (
            0.5 * np.sin(gx * 0.045 + gy * 0.030)
            + 0.3 * np.cos(gx * 0.13 - gy * 0.09)
            + 0.2 * np.sin(gx * 0.37 + gy * 0.28)
        ) * fade_tex
        stripe = np.sin(gx * 0.06) * fade_tex * 0.4
        gr = 76.0 + 7.0 * stripe + 9.0 * g_tex
        gg = 100.0 + 8.0 * stripe + 11.0 * g_tex
        gb = 60.0 + 4.0 * stripe + 6.0 * g_tex

        # Distant coastal scrub transition beyond gy=550 or |gx|>950
        far_land = (gy > 520.0) | (dist > 1100.0)
        gr = np.where(far_land, 94.0 + 8.0 * g_tex, gr)
        gg = np.where(far_land, 108.0 + 8.0 * g_tex, gg)
        gb = np.where(far_land, 78.0 + 6.0 * g_tex, gb)

        # Commercial concrete apron (gy in [25, 95], gx in [-420, 420])
        apron = (gy >= 25.0) & (gy <= 95.0) & (gx >= -420.0) & (gx <= 420.0)
        slab_j = ((np.abs(np.mod(gx, 12.0)) < 0.25) | (np.abs(np.mod(gy, 12.0)) < 0.25)) & apron
        gr = np.where(apron, 134.0 + 6.0 * g_tex, gr)
        gg = np.where(apron, 136.0 + 6.0 * g_tex, gg)
        gb = np.where(apron, 138.0 + 6.0 * g_tex, gb)
        gr = np.where(slab_j, gr - 16.0, gr)
        gg = np.where(slab_j, gg - 16.0, gg)
        gb = np.where(slab_j, gb - 16.0, gb)
        # Yellow apron lead-in lines
        apron_ln = apron & ((np.abs(gy - 84.0) < 0.45) | ((np.abs(np.mod(gx + 30.0, 60.0) - 30.0) < 0.45) & (gy < 84.0)))
        gr = np.where(apron_ln, 224.0, gr)
        gg = np.where(apron_ln, 186.0, gg)
        gb = np.where(apron_ln, 44.0, gb)

        # Parallel Taxiway TWY A (gy in [100, 123], gx in [-680, 680]) + 3 connectors
        twy_main = (gy >= 100.0) & (gy <= 123.0) & (gx >= -680.0) & (gx <= 680.0)
        conn_mask = (gy >= 95.0) & (gy <= 186.0) & (
            (np.abs(gx - (-260.0)) <= 11.5) | (np.abs(gx - 0.0) <= 11.5) | (np.abs(gx - 280.0) <= 11.5)
        )
        twy = twy_main | conn_mask
        asph_n = 3.5 * np.sin(gx * 1.1 + gy * 0.8) * fade_tex
        gr = np.where(twy, 70.0 + asph_n, gr)
        gg = np.where(twy, 73.0 + asph_n, gg)
        gb = np.where(twy, 78.0 + asph_n, gb)
        twy_cl = (twy_main & (np.abs(gy - 111.5) < 0.48)) | (conn_mask & (
            (np.abs(gx - (-260.0)) < 0.48) | (np.abs(gx - 0.0) < 0.48) | (np.abs(gx - 280.0) < 0.48)
        ))
        gr = np.where(twy_cl, 232.0, gr)
        gg = np.where(twy_cl, 194.0, gg)
        gb = np.where(twy_cl, 46.0, gb)

        # Runway 09/27 (gy in [185, 230], gx in [-760, 760])
        rwy = (gy >= 185.0) & (gy <= 230.0) & (gx >= -760.0) & (gx <= 760.0)
        rwy_shld = (gy >= 178.0) & (gy <= 237.0) & (gx >= -760.0) & (gx <= 760.0) & (~rwy)
        gr = np.where(rwy_shld, 62.0 + asph_n, gr)
        gg = np.where(rwy_shld, 64.0 + asph_n, gg)
        gb = np.where(rwy_shld, 68.0 + asph_n, gb)
        gr = np.where(rwy, 54.0 + asph_n, gr)
        gg = np.where(rwy, 56.0 + asph_n, gg)
        gb = np.where(rwy, 62.0 + asph_n, gb)

        # Tire rubber touchdown darkening near RWY 09 and 27
        tdz = rwy & (np.abs(gy - 207.5) < 9.0) & ((np.abs(gx + 520.0) < 120.0) | (np.abs(gx - 520.0) < 120.0))
        gr = np.where(tdz, gr - 16.0, gr)
        gg = np.where(tdz, gg - 16.0, gg)
        gb = np.where(tdz, gb - 16.0, gb)

        # White runway markings: edge lines, dashed centerline, threshold piano keys
        rwy_edge = rwy & ((gy < 186.8) | (gy > 228.2))
        rwy_cl = rwy & (np.abs(gy - 207.5) < 0.72) & (np.mod(gx, 46.0) < 26.0) & (np.abs(gx) < 690.0)
        piano = rwy & ((np.abs(gx + 732.0) < 18.0) | (np.abs(gx - 732.0) < 18.0)) & (np.mod(gy - 187.0, 5.2) < 2.8) & (gy > 187.0) & (gy < 228.0)
        aim_bar = rwy & ((np.abs(gx + 630.0) < 22.0) | (np.abs(gx - 630.0) < 22.0)) & ((np.abs(gy - 196.0) < 3.6) | (np.abs(gy - 219.0) < 3.6))
        wmark = rwy_edge | rwy_cl | piano | aim_bar
        gr = np.where(wmark, 232.0, gr)
        gg = np.where(wmark, 232.0, gg)
        gb = np.where(wmark, 226.0, gb)

        # Atmospheric aerial perspective blend into horizon haze
        fog = np.clip(1.0 - np.exp(-dist / 1350.0), 0.0, 0.78)
        gr = gr * (1.0 - fog) + 188.0 * fog
        gg = gg * (1.0 - fog) + 206.0 * fog
        gb = gb * (1.0 - fog) + 222.0 * fog

        img_r = np.where(gmask, gr, img_r)
        img_g = np.where(gmask, gg, img_g)
        img_b = np.where(gmask, gb, img_b)

        # Slight ALR projection-screen calibration (subtle contrast & corner rolloff)
        vig = 1.0 - 0.05 * ((u - 0.5) ** 2 + (v - 0.5) ** 2)
        arr = np.stack([img_r * vig, img_g * vig, img_b * vig], axis=-1).clip(0, 255).astype(np.uint8)
        im = Image.fromarray(arr, mode="RGB")
        draw = ImageDraw.Draw(im)

        # --- RUNWAY & TAXIWAY LIGHTING (exact 3D points) ---
        for lx in range(-720, 740, 48):
            for ly, col_l in ((183.5, (255, 240, 178)), (231.5, (255, 240, 178))):
                lpx, lpy, lok = _project_world_to_panel(np.array([[lx, ly, 0.4]]), pkey, W, H, eye, h_twr)
                if np.all(lok) and 0 <= lpx[0] < W and 0 <= lpy[0] < H:
                    rr = 2 if abs(lx) < 280 else 1
                    draw.ellipse([lpx[0] - rr, lpy[0] - rr, lpx[0] + rr, lpy[0] + rr], fill=col_l)
        # Blue taxiway edge lights along TWY A
        for lx in range(-480, 500, 36):
            for ly in (99.0, 124.0):
                lpx, lpy, lok = _project_world_to_panel(np.array([[lx, ly, 0.5]]), pkey, W, H, eye, h_twr)
                if np.all(lok) and 0 <= lpx[0] < W and 0 <= lpy[0] < H:
                    draw.ellipse([lpx[0] - 2, lpy[0] - 2, lpx[0] + 2, lpy[0] + 2], fill=(64, 152, 255))
        # PAPI 2-white / 2-red lights left of RWY 09 threshold area
        for _idx_p, (py_p, pcol) in enumerate(((173.0, (255, 248, 224)), (170.0, (255, 248, 224)), (167.0, (255, 68, 56)), (164.0, (255, 68, 56)))):
            ppx, ppy, pok = _project_world_to_panel(np.array([[-580.0, py_p, 1.0]]), pkey, W, H, eye, h_twr)
            if np.all(pok) and 0 <= ppx[0] < W and 0 <= ppy[0] < H:
                draw.ellipse([ppx[0] - 4, ppy[0] - 4, ppx[0] + 4, ppy[0] + 4], fill=pcol)

        # --- 3D AIRPORT BUILDINGS (continuous across corners) ---
        # West / NW Terminal building + concourse
        _draw_box_3d(draw, pkey, W, H, eye, h_twr, -255, -135, 58, 92, 0, 14, (168, 174, 180), (192, 198, 204), (156, 164, 174), outline=(92, 102, 114), windows=True)
        _draw_box_3d(draw, pkey, W, H, eye, h_twr, -135, -108, 66, 90, 0, 10, (158, 164, 170), (180, 188, 196), (146, 154, 164), outline=(90, 98, 108), windows=True)
        # Jet bridges projecting toward apron
        for jb_x in (-215, -175):
            _draw_box_3d(draw, pkey, W, H, eye, h_twr, jb_x - 3, jb_x + 3, 44, 58, 4.0, 7.2, (198, 202, 208), (180, 186, 192), (160, 166, 172))
        # East / NE Hangars + maintenance annex with large sliding hangar doors (far-to-near painter's order)
        for x0h, x1h, y0h, y1h, z1h, c_w, c_s, c_r, c_o, dx0, dy0, dy1, dz1 in (
            (184, 240, 66, 95, 13, (138, 148, 158), (182, 188, 194), (148, 156, 166), (86, 94, 104), 183.7, 70, 91, 9.2),
            (118, 172, 62, 92, 15, (148, 156, 164), (194, 198, 202), (162, 168, 176), (88, 96, 104), 117.7, 66, 88, 10.5),
        ):
            _draw_box_3d(draw, pkey, W, H, eye, h_twr, x0h, x1h, y0h, y1h, 0, z1h, c_w, c_s, c_r, outline=c_o, windows=True)
            # Hangar bay door on West-facing wall (visible from tower)
            dpts = np.array([[dx0, dy1, 0.0], [dx0, dy0, 0.0], [dx0, dy0, dz1], [dx0, dy1, dz1]])
            dxp, dyp, dok = _project_world_to_panel(dpts, pkey, W, H, eye, h_twr)
            if np.all(dok) and np.max(dxp) >= 0 and np.min(dxp) < W:
                draw.polygon([(float(a), float(b)) for a, b in zip(dxp, dyp)], fill=(78, 88, 100), outline=(42, 48, 56))
                for k_s in (0.25, 0.50, 0.75):
                    py_s = dy0 + k_s * (dy1 - dy0)
                    spx, spy, sok = _project_world_to_panel(np.array([[dx0 - 0.1, py_s, 0.0], [dx0 - 0.1, py_s, dz1]]), pkey, W, H, eye, h_twr)
                    if np.all(sok):
                        draw.line([(float(spx[0]), float(spy[0])), (float(spx[1]), float(spy[1]))], fill=(138, 146, 156), width=1)
            # Hangar South-facing stripe/signage band
            spts = np.array([[x0h, y0h - 0.3, z1h - 2.6], [x1h, y0h - 0.3, z1h - 2.6], [x1h, y0h - 0.3, z1h - 1.2], [x0h, y0h - 0.3, z1h - 1.2]])
            sxp, syp, sok = _project_world_to_panel(spts, pkey, W, H, eye, h_twr)
            if np.all(sok):
                draw.polygon([(float(a), float(b)) for a, b in zip(sxp, syp)], fill=(28, 74, 132))
        # Fuel tanks far NE
        _draw_box_3d(draw, pkey, W, H, eye, h_twr, 258, 282, 74, 92, 0, 11, (210, 212, 216), (222, 224, 226), (190, 194, 198), outline=(120, 126, 134))
        # Secondary radar tower/radome far NNW
        _draw_box_3d(draw, pkey, W, H, eye, h_twr, -42, -32, 270, 280, 0, 18, (182, 186, 190), (206, 210, 214), (172, 178, 184))
        rdx, rdy, rdok = _project_world_to_panel(np.array([[-37.0, 275.0, 21.5]]), pkey, W, H, eye, h_twr)
        if np.all(rdok) and -40 <= rdx[0] < W + 40 and -40 <= rdy[0] < H + 40:
            draw.ellipse([rdx[0] - 9, rdy[0] - 9, rdx[0] + 9, rdy[0] + 9], fill=(238, 240, 244), outline=(140, 148, 156), width=1)
        # Windsock near midfield (orange/white stripes)
        wpx, wpy, wok = _project_world_to_panel(np.array([[72.0, 158.0, 0.0], [72.0, 158.0, 9.5], [81.0, 158.0, 9.0]]), pkey, W, H, eye, h_twr)
        if np.all(wok) and 0 <= wpx[0] < W:
            draw.line([(wpx[0], wpy[0]), (wpx[1], wpy[1])], fill=(230, 232, 236), width=2)
            draw.line([(wpx[1], wpy[1]), (wpx[2], wpy[2])], fill=(242, 108, 32), width=6)

        # --- 3 COMMERCIAL AIRCRAFT (exact 3D projection) ---
        # 1. A320 approaching RWY 09 (West/NW corner)
        _draw_aircraft_3d(draw, pkey, W, H, eye, h_twr, pos=(-250.0, 207.0, 18.0), heading_deg=0.0, pitch_deg=-3.0, scale=1.18, livery=(24, 92, 178), belly=(162, 172, 186), landing_lights=True, gear_down=True)
        # 2. E190/B738 taxiing Eastbound on TWY A (Center North)
        _draw_aircraft_3d(draw, pkey, W, H, eye, h_twr, pos=(18.0, 112.0, 0.0), heading_deg=0.0, pitch_deg=0.0, scale=1.08, livery=(192, 42, 38), belly=(158, 166, 176), landing_lights=False, gear_down=True)
        # 3. Twinjet departing/climbing East RWY 09 (East screen)
        _draw_aircraft_3d(draw, pkey, W, H, eye, h_twr, pos=(310.0, 207.0, 30.0), heading_deg=0.0, pitch_deg=9.0, scale=1.22, livery=(22, 128, 96), belly=(164, 174, 186), landing_lights=True, gear_down=False)

        im.save(out_dir / fname)


def gen_sim_control_panel(out_dir: Path) -> None:
    """1024x1024 AV touchscreen panel controlling Real vs Simulator 360° dual TWR modes."""
    S = 1024
    img = Image.new("RGB", (S, S), (12, 18, 26))
    draw = ImageDraw.Draw(img)
    f_hdr = load_font(30, bold=True)
    f_btn = load_font(34, bold=True)
    f_sub = load_font(22, bold=True, mono=True)
    f_sm = load_font(20, bold=False, mono=True)

    draw.rectangle([16, 16, S - 16, 110], fill=(20, 36, 56), outline=(66, 132, 184), width=4)
    draw.text((40, 32), "CONTROL DE CABINA DUAL · IUAC TWR", fill=(235, 246, 255), font=f_hdr)
    draw.text((40, 72), "SISTEMA 360° BLACKOUT + 3× EPSON EB-810E", fill=(116, 224, 212), font=f_sm)

    # Two big mode buttons
    draw.rounded_rectangle([38, 148, S - 38, 344], radius=18, fill=(22, 86, 58), outline=(88, 248, 162), width=5)
    draw.ellipse([70, 216, 128, 274], fill=(88, 248, 162))
    draw.text((160, 186), "MODO REAL", fill=(246, 255, 248), font=load_font(44, bold=True))
    draw.text((160, 256), "360° CRISTALES DESPEJADOS · LED 100%", fill=(198, 248, 218), font=f_sub)

    draw.rounded_rectangle([38, 376, S - 38, 572], radius=18, fill=(26, 46, 86), outline=(92, 178, 255), width=5)
    draw.ellipse([70, 444, 128, 502], fill=(92, 178, 255))
    draw.text((160, 414), "MODO SIMULADOR", fill=(242, 248, 255), font=load_font(44, bold=True))
    draw.text((160, 484), "BLACKOUT 360° · 270° LÁSER · LED 5%", fill=(184, 220, 255), font=f_sub)

    # Status cards
    draw.rectangle([38, 608, S - 38, S - 36], fill=(16, 24, 34), outline=(58, 96, 128), width=3)
    draw.text((64, 628), "ESTADO DE SUBSISTEMAS", fill=(166, 206, 232), font=f_sub)
    rows = [
        ("PERSIANA NORTE (ALR 270°)", "LISTA / MOTOR", (88, 248, 162)),
        ("PERSIANA OESTE (ALR 270°)", "LISTA / MOTOR", (88, 248, 162)),
        ("PERSIANA ESTE  (ALR 270°)", "LISTA / MOTOR", (88, 248, 162)),
        ("BLACKOUT SUR + PUERTA O.",  "SELLADO 100%",  (92, 178, 255)),
        ("3× EPSON EB-810E (0.16:1)", "STANDBY LÁSER", (255, 208, 86)),
        ("ATENUACIÓN PLAFONES LED",   "100%  /  5%",   (186, 212, 236)),
    ]
    for i, (lbl, st, col) in enumerate(rows):
        yy = 678 + i * 50
        draw.rectangle([64, yy, S - 64, yy + 40], fill=(22, 34, 48), outline=(44, 70, 96), width=1)
        draw.text((80, yy + 9), lbl, fill=(224, 236, 246), font=f_sm)
        draw.text((S - 270, yy + 9), st, fill=col, font=f_sm)
    img.save(out_dir / "m2_panel_control_sim.png")


def gen_cork_board_sim(out_dir: Path) -> None:
    """1024x1024 populated East cork board with simulator protocol, ILS chart & ATC eval checklist."""
    S = 1024
    cork = Image.open(out_dir / "m2_corcho_acustico_diff.png").convert("RGB").resize((S, S))
    draw = ImageDraw.Draw(cork)
    f_hdr = load_font(22, bold=True)
    f_t = load_font(18, bold=True)
    f_b = load_font(15, bold=False, mono=True)

    def pinned(x0, y0, x1, y1, bg, pin):
        draw.rectangle([x0 + 6, y0 + 8, x1 + 6, y1 + 8], fill=(38, 24, 14))
        draw.rectangle([x0, y0, x1, y1], fill=bg, outline=(156, 152, 146), width=2)
        cx = (x0 + x1) // 2
        draw.ellipse([cx - 9, y0 + 8, cx + 9, y0 + 26], fill=pin, outline=(30, 30, 30), width=2)

    # Top card: Protocolo Modo Simulador 360°
    pinned(42, 40, 982, 390, (248, 249, 252), (32, 108, 204))
    draw.rectangle([42, 40, 982, 96], fill=(18, 52, 104))
    draw.text((68, 56), "PROTOCOLO MODO SIMULADOR 360° — CABINA DUAL TWR", fill=(250, 252, 255), font=f_hdr)
    proto = [
        "1. Verificar puerta Oeste cerrada y área de pantallas despejada.",
        "2. Pulsar 'MODO SIMULADOR' en panel mural AV (pared Oeste).",
        "3. Confirmar descenso blackout Sur + mirilla puerta + 3 pantallas.",
        "4. Encender 3× proyectores Epson EB-810E (proyección 270° continua).",
        "5. Atenuar plafones LED al 5% y desplegar 3 sillas de evaluadores.",
        "6. Al finalizar: pulsar 'MODO REAL' (recoge pantallas y LED 100%).",
    ]
    for i, ln in enumerate(proto):
        draw.text((68, 120 + i * 40), ln, fill=(24, 34, 48), font=f_b)

    # Bottom-left card: Carta ILS/VOR RWY 15 SVBC
    pinned(42, 428, 502, 980, (242, 246, 252), (200, 38, 38))
    draw.rectangle([42, 428, 502, 476], fill=(168, 30, 34))
    draw.text((62, 441), "CARTA ILS/VOR RWY 15 — SVBC", fill=(255, 252, 250), font=f_t)
    draw.rectangle([66, 496, 478, 860], fill=(228, 236, 244), outline=(72, 96, 124), width=2)
    # Approach profile schematic
    draw.line([(96, 560), (350, 760), (446, 760)], fill=(20, 72, 148), width=5)
    draw.line([(96, 760), (446, 760)], fill=(60, 74, 88), width=3)
    draw.line([(350, 760), (350, 520)], fill=(168, 42, 42), width=2)
    draw.text((104, 528), "LOC 111.3 · CRS 152°", fill=(18, 52, 108), font=f_b)
    draw.text((88, 716), "FAF 6.0 NM / 2000 FT", fill=(24, 36, 48), font=f_b)
    draw.text((356, 722), "THR 15", fill=(16, 108, 48), font=f_b)
    draw.text((356, 774), "ELEV 30 FT", fill=(44, 52, 62), font=f_b)
    draw.text((66, 882), "MAPt: DME 1.0  |  DA: 230 FT MSL", fill=(24, 34, 48), font=f_b)
    draw.text((66, 916), "FRUSTRADA: RUMBO 152° -> 3000 FT", fill=(148, 32, 32), font=f_b)

    # Bottom-right card: Lista de Evaluación ATC — IUAC
    pinned(530, 428, 982, 980, (255, 250, 224), (218, 152, 22))
    draw.rectangle([530, 428, 982, 476], fill=(42, 78, 54))
    draw.text((552, 441), "LISTA DE EVALUACIÓN ATC — IUAC", fill=(248, 255, 248), font=f_t)
    items = [
        "[ ] Fraseología OACI Doc 4444",
        "[ ] Autorización puesta en marcha",
        "[ ] Coordinación GND / APP BLA",
        "[ ] Gestión tiras de progreso",
        "[ ] Separación visual RWY 15/33",
        "[ ] Emisión QNH / viento / ATIS",
        "[ ] Manejo contingencia / frustr.",
        "[ ] Registro Libro de Novedades",
    ]
    for i, ln in enumerate(items):
        draw.text((554, 502 + i * 48), ln, fill=(32, 38, 28), font=f_b)
    draw.line([(554, 908), (954, 908)], fill=(86, 84, 72), width=2)
    draw.text((554, 922), "EVALUADOR: _________________  FECHA: ____/26", fill=(60, 56, 48), font=f_b)
    cork.save(out_dir / "m2_cartelera_corcho_sur.png")


def main() -> None:
    paths = module_paths("M2", ensure_dirs=True)
    out_dir = paths["textures_dir"]
    print(f"[generar_texturas_twr_m2] Generando texturas en: {out_dir}")
    gen_ceramic_floor_pbr(out_dir)
    gen_acoustic_cork_pbr(out_dir)
    gen_radar_smr(out_dir)
    gen_atm_strips_screen(out_dir)
    gen_meteo_awos(out_dir)
    gen_vccs_panel(out_dir)
    gen_overhead_clocks(out_dir)
    gen_techo_meteo_der(out_dir)
    gen_paper_flight_strips(out_dir)
    gen_cork_bulletin_board(out_dir)
    gen_decals_and_keyboard(out_dir)
    gen_sim_airport_panorama_270(out_dir)
    gen_sim_control_panel(out_dir)
    gen_cork_board_sim(out_dir)

    expected = [
        "m2_piso_ceramico_diff.png",
        "m2_piso_ceramico_rough.png",
        "m2_piso_ceramico_bump.png",
        "m2_corcho_acustico_diff.png",
        "m2_corcho_acustico_bump.png",
        "m2_corcho_acustico_rough.png",
        "m2_pantalla_radar_svbc.png",
        "m2_pantalla_atm_vuelos.png",
        "m2_pantalla_meteo_awos.png",
        "m2_panel_vccs.png",
        "m2_relojes_utc_meteo.png",
        "m2_techo_meteo_der.png",
        "m2_fichas_vuelo.png",
        "m2_cartelera_corcho_atc.png",
        "m2_letrero_salida.png",
        "m2_tablero_electrico_etiqueta.png",
        "m2_extintor_senal.png",
        "m2_teclado_atc.png",
        "m2_sim_panoramica_oeste.png",
        "m2_sim_panoramica_norte.png",
        "m2_sim_panoramica_este.png",
        "m2_panel_control_sim.png",
        "m2_cartelera_corcho_sur.png",
    ]
    for name in expected:
        p = out_dir / name
        assert p.is_file() and p.stat().st_size > 0, f"Falta textura esperada: {p}"
        print(f"  [OK] {name} ({p.stat().st_size / 1024:.1f} KB)")
    print(f"[DONE] {len(expected)} texturas generadas correctamente.")


if __name__ == "__main__":
    main()
