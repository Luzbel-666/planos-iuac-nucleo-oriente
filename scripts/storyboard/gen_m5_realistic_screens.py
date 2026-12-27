"""
scripts/storyboard/gen_m5_realistic_screens.py

Genera las 10 pantallas ultra-realistas (estilo Thales TopSky / Indra AirCON /
Frequentis 3020X VCCS) en modo oscuro operacional para el Simulador APP / TRACON
SVBC Barcelona (Módulo M5 — Piso 2). Cero cajas neón tipo caricatura.

Uso:
  python scripts/storyboard/gen_m5_realistic_screens.py --out-dir renders/storyboard/m5_screens_preview
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def load_font(size: int, bold: bool = False, mono: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if mono:
        candidates = (
            [
                "C:/Windows/Fonts/consolab.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
            ]
            if bold
            else [
                "C:/Windows/Fonts/consola.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
            ]
        )
    else:
        candidates = (
            [
                "C:/Windows/Fonts/segoeuib.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            ]
            if bold
            else [
                "C:/Windows/Fonts/segoeui.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            ]
        )
    for p in candidates:
        if Path(p).is_file():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Paleta TopSky / Indra AirCON (sobria, anti-fatiga, profesional)
# ---------------------------------------------------------------------------
BG = (6, 10, 15)
BG_PANEL = (10, 16, 24)
BG_TILE = (20, 29, 41)
BORDER = (34, 50, 68)
BORDER_DIM = (22, 34, 48)
RING = (24, 39, 55)
COAST = (40, 64, 88)
CONTOUR = (22, 35, 48)
SECTOR = (36, 56, 78)
WHITE = (218, 231, 242)
MUTED = (120, 142, 164)
DIM = (76, 96, 118)
CYAN = (104, 188, 224)
CYAN_SOFT = (74, 142, 178)
GREEN_OK = (86, 186, 132)
AMBER = (224, 178, 76)
RED_SOFT = (196, 78, 72)


def _nm_to_px(cx: float, cy: float, px_per_nm: float, east_nm: float, north_nm: float) -> tuple[float, float]:
    return cx + east_nm * px_per_nm, cy - north_nm * px_per_nm


def _draw_dashed_line(d: ImageDraw.ImageDraw, p0, p1, color, width=1, dash=10, gap=7):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    dist = math.hypot(dx, dy)
    if dist < 1:
        return
    ux, uy = dx / dist, dy / dist
    t = 0.0
    while t < dist:
        t2 = min(dist, t + dash)
        d.line([(p0[0] + ux * t, p0[1] + uy * t), (p0[0] + ux * t2, p0[1] + uy * t2)], fill=color, width=width)
        t += dash + gap


def _draw_dashed_poly(d: ImageDraw.ImageDraw, pts, color, width=1, dash=10, gap=7, closed=True):
    n = len(pts)
    for i in range(n if closed else n - 1):
        _draw_dashed_line(d, pts[i], pts[(i + 1) % n], color, width=width, dash=dash, gap=gap)


def _draw_organic_wx_echoes(base: Image.Image, cx: float, cy: float, px_per_nm: float, blobs: list[tuple[float, float, float, float, float]], seed: int = 101):
    """Dibuja ecos meteorológicos radar orgánicos (dBZ verde -> oliva -> ámbar -> núcleo rojo tenue)."""
    W, H = base.size
    rng = np.random.default_rng(seed)
    field = np.zeros((H // 4, W // 4), dtype=np.float32)
    yy, xx = np.mgrid[0 : H // 4, 0 : W // 4]
    for e_nm, n_nm, rx_nm, ry_nm, amp in blobs:
        bx, by = _nm_to_px(cx, cy, px_per_nm, e_nm, n_nm)
        sx, sy = max(2.0, rx_nm * px_per_nm / 4.0), max(2.0, ry_nm * px_per_nm / 4.0)
        dx = (xx - bx / 4.0) / sx
        dy = (yy - by / 4.0) / sy
        field += amp * np.exp(-0.5 * (dx * dx + dy * dy))

    # Ruido multi-escala suavizado (estilo nubes Doppler reales, no polígonos planos)
    n1 = rng.normal(0.0, 1.0, (H // 16, W // 16)).astype(np.float32)
    n2 = rng.normal(0.0, 1.0, (H // 8, W // 8)).astype(np.float32)
    im1 = Image.fromarray(((n1 * 0.25 + 0.5).clip(0, 1) * 255).astype(np.uint8)).resize((W // 4, H // 4), Image.Resampling.BICUBIC)
    im2 = Image.fromarray(((n2 * 0.25 + 0.5).clip(0, 1) * 255).astype(np.uint8)).resize((W // 4, H // 4), Image.Resampling.BICUBIC)
    noise = (np.asarray(im1, dtype=np.float32) / 255.0 - 0.5) * 0.72 + (np.asarray(im2, dtype=np.float32) / 255.0 - 0.5) * 0.34
    density = np.clip(field * (0.85 + noise), 0.0, 1.5)

    # Upsample al tamaño final con ligero tramado radial/punteado de radar real
    dens_full = np.asarray(
        Image.fromarray((np.clip(density / 1.4, 0, 1) * 255).astype(np.uint8)).resize((W, H), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 * 1.4

    stipple = ((np.arange(H)[:, None] % 2 == 0) & (np.arange(W)[None, :] % 2 == 0))
    ov = np.zeros((H, W, 4), dtype=np.uint8)
    m1 = (dens_full > 0.26) & (dens_full <= 0.50) & stipple
    m2 = (dens_full > 0.50) & (dens_full <= 0.78)
    m3 = (dens_full > 0.78) & (dens_full <= 1.02)
    m4 = dens_full > 1.02

    ov[m1] = (18, 62, 34, 155)
    ov[m2] = (36, 92, 34, 130)
    ov[m3] = (118, 92, 24, 155)
    ov[m4] = (132, 42, 32, 175)

    # Borde sutil de lluvia suave para organicidad
    ov_im = Image.fromarray(ov, "RGBA").filter(ImageFilter.GaussianBlur(0.5))
    return Image.alpha_composite(base.convert("RGBA"), ov_im).convert("RGB")


def _draw_geo_svbc(d: ImageDraw.ImageDraw, cx: float, cy: float, px_per_nm: float, show_extended: bool = False):
    """Dibuja costa real de Anzoátegui/Sucre, islas y curvas de relieve interior en líneas finas."""
    # Costa Barcelona -> Pto. La Cruz -> Mochima -> Cumaná / Oeste hacia Píritu-Unare (NM relativos a SVBC)
    coast_main_nm = [
        (-75, 4), (-58, 3), (-42, 0), (-30, -2), (-20, -1.5), (-11, -0.5),
        (-6, 1.5), (-2.5, 4.5), (1.0, 5.2), (5.0, 6.2), (9.5, 8.8), (14.0, 10.5),
        (19.0, 12.2), (24.5, 16.5), (30.0, 19.0), (36.0, 21.0), (44.0, 22.5),
        (55.0, 22.0), (68.0, 20.5), (82.0, 20.0),
    ]
    pts = [_nm_to_px(cx, cy, px_per_nm, e, n) for e, n in coast_main_nm]
    d.line(pts, fill=COAST, width=1)

    # Islas (La Borracha, Chimanas, Caracas)
    islas = [
        [(-3, 12.5), (0.5, 14.0), (1.8, 12.2), (-1.8, 11.2)],
        [(6.5, 13.0), (9.2, 13.8), (9.5, 12.0), (7.0, 11.8)],
        [(13.5, 16.0), (16.5, 16.8), (17.0, 15.2), (14.0, 14.8)],
        [(20.5, 19.2), (23.0, 20.0), (23.5, 18.4), (21.0, 18.2)],
    ]
    if show_extended:
        # Isla de Margarita al Norte (~68 NM NE)
        islas.append([(22, 56), (34, 62), (48, 60), (54, 52), (42, 48), (30, 50), (20, 48)])
        # Península de Araya
        araya = [(44, 29), (56, 30), (68, 31), (82, 32)]
        d.line([_nm_to_px(cx, cy, px_per_nm, e, n) for e, n in araya], fill=COAST, width=1)

    for poly in islas:
        p = [_nm_to_px(cx, cy, px_per_nm, e, n) for e, n in poly]
        d.line(p + [p[0]], fill=COAST, width=1)

    # Curvas suaves de relieve interior (Serranía del Turimiquire SE)
    for offs in (0.0, 4.5, 9.0):
        ridge = [
            (8 + offs * 0.4, -22 - offs * 0.4),
            (18 + offs * 0.5, -18 - offs * 0.3),
            (28 + offs * 0.5, -12 - offs * 0.2),
            (40 + offs * 0.4, -7 - offs * 0.2),
            (54, -4 - offs * 0.2),
        ]
        _draw_dashed_poly(d, [_nm_to_px(cx, cy, px_per_nm, e, n) for e, n in ridge], CONTOUR, width=1, dash=6, gap=6, closed=False)

    # Límites TMA Barcelona (anillo/polígono punteado sutil)
    tma_pts = []
    for deg in range(0, 360, 15):
        r = 35.0 if 110 <= deg <= 250 else 40.0
        a = math.radians(deg)
        tma_pts.append(_nm_to_px(cx, cy, px_per_nm, r * math.sin(a), r * math.cos(a)))
    _draw_dashed_poly(d, tma_pts, SECTOR, width=1, dash=12, gap=9, closed=True)

    # Rutas ATS principales (finitas)
    airways = [
        ((-55, 10), (0, 0), "UG449"),
        ((-32, -26), (0, 0), "UA550"),
        ((0, 0), (34, 48), "UM541"),
        ((0, 0), (54, 16), "UB689"),
        ((0, 0), (46, -24), "UG442"),
        ((0, 0), (4, -45), "UL205"),
    ]
    fa = load_font(11, mono=True)
    for p_from, p_to, aw_lbl in airways:
        a = _nm_to_px(cx, cy, px_per_nm, *p_from)
        b = _nm_to_px(cx, cy, px_per_nm, *p_to)
        d.line([a, b], fill=(24, 38, 52), width=1)
        mx, my = a[0] * 0.65 + b[0] * 0.35, a[1] * 0.65 + b[1] * 0.35
        d.text((mx + 4, my - 12), aw_lbl, fill=(58, 82, 106), font=fa)


def _draw_runways_and_ils(d: ImageDraw.ImageDraw, cx: float, cy: float, px_per_nm: float, show_fin_ticks: bool = True):
    # RWY 15/33 (hdg 143°) y RWY 02/20 (hdg 012°)
    ang15 = math.radians(143.0)
    dx, dy = math.sin(ang15), -math.cos(ang15)  # vector hacia 143° en coords pantalla (+x E, -y N)
    rlen = max(14, px_per_nm * 1.65)
    d.line([(cx - dx * rlen, cy - dy * rlen), (cx + dx * rlen, cy + dy * rlen)], fill=WHITE, width=2)

    ang02 = math.radians(12.5)
    dx2, dy2 = math.sin(ang02), -math.cos(ang02)
    rlen2 = max(12, px_per_nm * 1.55)
    d.line([(cx - dx2 * rlen2, cy - dy2 * rlen2), (cx + dx2 * rlen2, cy + dy2 * rlen2)], fill=(140, 165, 190), width=1)

    # Eje ILS aproximación final RWY 15 (extensión NW rumbo inverso 323°)
    ils_len = 16.0 * px_per_nm
    bx, by = cx - dx * ils_len, cy - dy * ils_len
    _draw_dashed_line(d, (cx - dx * rlen, cy - dy * rlen), (bx, by), (78, 128, 168), width=1, dash=9, gap=6)

    # Pluma localizador ILS (muy sutil)
    perp_x, perp_y = -dy, dx
    cone_w = math.tan(math.radians(2.8)) * ils_len
    d.line([(cx - dx * rlen, cy - dy * rlen), (bx + perp_x * cone_w, by + perp_y * cone_w)], fill=(38, 66, 92), width=1)
    d.line([(cx - dx * rlen, cy - dy * rlen), (bx - perp_x * cone_w, by - perp_y * cone_w)], fill=(38, 66, 92), width=1)

    if show_fin_ticks:
        f_tk = load_font(10, mono=True)
        for nm in (2, 4, 6, 8, 10, 12, 14):
            tx, ty = cx - dx * nm * px_per_nm, cy - dy * nm * px_per_nm
            tl = 5 if nm in (4, 8, 10, 12) else 3
            d.line([(tx - perp_x * tl, ty - perp_y * tl), (tx + perp_x * tl, ty + perp_y * tl)], fill=(78, 126, 162), width=1)
            if nm in (4, 8, 12):
                d.text((tx + perp_x * 9 - 6, ty + perp_y * 9 - 5), f"{nm}", fill=(82, 118, 148), font=f_tk)


def _draw_fixes(d: ImageDraw.ImageDraw, cx: float, cy: float, px_per_nm: float, max_nm: float):
    fixes = [
        ("BLA 115.9", 0.0, 0.0, "VOR"),
        ("MARIP", -16.5, 19.5, "FIX"),
        ("PUERT", -9.5, 11.2, "FIX"),
        ("CAIGU", 12.2, -13.5, "FIX"),
        ("NARIC", 8.0, -7.8, "FIX"),
        ("PIRIT", -26.5, -3.5, "FIX"),
        ("CLARN", -20.5, -18.0, "FIX"),
        ("ANACO", 5.2, -31.0, "FIX"),
        ("CUMAN", 34.5, 15.0, "FIX"),
        ("BERMU", 22.0, 22.5, "FIX"),
        ("LECHE", -4.5, 5.2, "FIX"),
        ("ELTIG", 8.0, -48.0, "FIX"),
        ("SVMG", 32.0, 52.0, "APT"),
        ("SVCU", 41.0, 18.0, "APT"),
        ("SVMT", 72.0, -18.0, "APT"),
    ]
    ff = load_font(11, mono=True)
    for name, e, n, kind in fixes:
        if math.hypot(e, n) > max_nm * 1.15:
            continue
        x, y = _nm_to_px(cx, cy, px_per_nm, e, n)
        if kind == "VOR":
            # Hexágono pequeño VOR
            pts = [(x + 6 * math.cos(math.radians(a)), y + 6 * math.sin(math.radians(a))) for a in range(0, 360, 60)]
            d.polygon(pts, outline=(104, 158, 198))
            d.text((x + 9, y + 7), name, fill=(104, 148, 182), font=ff)
        elif kind == "APT":
            d.ellipse([x - 4, y - 4, x + 4, y + 4], outline=(102, 142, 174), width=1)
            d.text((x + 7, y - 6), name, fill=(104, 138, 168), font=ff)
        else:
            d.polygon([(x, y - 4), (x - 4, y + 3), (x + 4, y + 3)], outline=(82, 118, 148))
            d.text((x + 6, y - 5), name, fill=(84, 112, 138), font=ff)


def _draw_track(
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    px_per_nm: float,
    cs: str,
    l2: str,
    l3: str,
    e_nm: float,
    n_nm: float,
    hdg_deg: float,
    gs_kt: float,
    state: str = "ASSUMED",
    lead_px: tuple[int, int] = (24, -20),
    caution_ring: bool = False,
):
    """Dibuja traza radar realista: símbolo 6px + estela 5 puntos + vector 1-min + etiqueta transparente sin caja."""
    x, y = _nm_to_px(cx, cy, px_per_nm, e_nm, n_nm)
    ang = math.radians(hdg_deg)
    vx, vy = math.sin(ang), -math.cos(ang)

    if state == "ASSUMED":
        col_sym = WHITE
        col_txt = WHITE
        col_sub = (176, 196, 214)
    elif state == "HANDOFF":
        col_sym = CYAN
        col_txt = CYAN
        col_sub = (112, 170, 200)
    elif state == "CAUTION":
        col_sym = AMBER
        col_txt = AMBER
        col_sub = (210, 172, 92)
    else:
        col_sym = (128, 152, 174)
        col_txt = (152, 174, 194)
        col_sub = (110, 130, 150)

    # 5 puntos de estela histórica (decayendo hacia atrás)
    step_nm = (gs_kt / 3600.0) * 6.0  # barrido ~6 s
    for k in range(1, 6):
        hx = x - vx * max(5.5, step_nm * px_per_nm * 2.2) * k
        hy = y - vy * max(5.5, step_nm * px_per_nm * 2.2) * k
        r = 1.6 if k <= 2 else 1.1
        dc = tuple(int(c * (0.68 - 0.10 * k)) for c in col_sym)
        d.ellipse([hx - r, hy - r, hx + r, hy + r], fill=dc)

    # Vector de velocidad (predictivo 1 min)
    vlen = max(14.0, (gs_kt / 60.0) * px_per_nm)
    d.line([(x, y), (x + vx * vlen, y + vy * vlen)], fill=col_sym, width=1)

    if caution_ring:
        # Anillo fino discontinuo MTCD/STCA (NO caja roja neón)
        pts_r = [(x + 28 * math.cos(math.radians(a)), y + 28 * math.sin(math.radians(a))) for a in range(0, 360, 18)]
        _draw_dashed_poly(d, pts_r, AMBER, width=1, dash=5, gap=5, closed=True)

    # Símbolo de posición hueco (cuadrado / rombo)
    if state == "ASSUMED":
        d.rectangle([x - 4, y - 4, x + 4, y + 4], outline=col_sym, width=1)
        d.point((x, y), fill=col_sym)
    else:
        d.polygon([(x, y - 5), (x + 5, y), (x, y + 5), (x - 5, y)], outline=col_sym)

    # Línea guía fina + datablock 100% transparente y SIN BORDE
    lx, ly = x + lead_px[0], y + lead_px[1]
    d.line([(x + (5 if lead_px[0] >= 0 else -5), y + (-5 if lead_px[1] < 0 else 5)), (lx, ly)], fill=(96, 122, 146), width=1)

    f1 = load_font(15, bold=True, mono=True)
    f2 = load_font(13, bold=False, mono=True)
    tx = lx + 4 if lead_px[0] >= 0 else lx - 118
    ty = ly - 10
    d.text((tx, ty), cs, fill=col_txt, font=f1)
    d.text((tx, ty + 16), l2, fill=col_sub, font=f2)
    d.text((tx, ty + 31), l3, fill=(118, 140, 162), font=f2)


def _draw_top_bar(d: ImageDraw.ImageDraw, W: int, sector_title: str, range_nm: int, alert_text: str = ""):
    d.rectangle([0, 0, W, 34], fill=(11, 17, 25))
    d.line([(0, 34), (W, 34)], fill=BORDER, width=1)
    fb = load_font(15, bold=True, mono=True)
    fm = load_font(14, bold=False, mono=True)
    d.text((16, 8), f"TOPSKY-SVBC  |  {sector_title}", fill=WHITE, font=fb)
    info = f"RWY 15 ACTIVE   TL FL055   QNH 1013   RNG {range_nm} NM   MODE S/ADS-B"
    d.text((540 if len(sector_title) > 26 else 430, 9), info, fill=CYAN, font=fm)
    if alert_text:
        d.text((W - 430, 9), alert_text, fill=AMBER, font=fb)
    d.text((W - 148, 8), "18:42:17 UTC", fill=WHITE, font=fb)


def _draw_side_lists(d: ImageDraw.ImageDraw, W: int, H: int, seq_rows: list[tuple[str, str, str]], extra_title: str, extra_rows: list[tuple[str, str]]):
    px0, pw = W - 308, 294
    d.rectangle([px0, 50, px0 + pw, 390], fill=BG_PANEL, outline=BORDER, width=1)
    d.rectangle([px0, 50, px0 + pw, 78], fill=(16, 25, 36))
    d.line([(px0, 78), (px0 + pw, 78)], fill=BORDER, width=1)
    fh = load_font(13, bold=True, mono=True)
    fr = load_font(13, bold=False, mono=True)
    d.text((px0 + 10, 57), "ARR SEQ  RWY 15  (DIST / ETA)", fill=CYAN, font=fh)
    y = 88
    for cs, dist, eta in seq_rows:
        d.text((px0 + 12, y), f"{cs:<8}", fill=WHITE, font=fr)
        d.text((px0 + 102, y), f"{dist:<7}", fill=MUTED, font=fr)
        d.text((px0 + 190, y), f"{eta}", fill=GREEN_OK, font=fr)
        y += 26
        d.line([(px0 + 8, y - 5), (px0 + pw - 8, y - 5)], fill=BORDER_DIM, width=1)

    d.rectangle([px0, 408, px0 + pw, 622], fill=BG_PANEL, outline=BORDER, width=1)
    d.rectangle([px0, 408, px0 + pw, 436], fill=(16, 25, 36))
    d.line([(px0, 436), (px0 + pw, 436)], fill=BORDER, width=1)
    d.text((px0 + 10, 415), extra_title, fill=CYAN, font=fh)
    y = 446
    for k, v in extra_rows:
        d.text((px0 + 12, y), f"{k:<10}", fill=MUTED, font=fr)
        d.text((px0 + 114, y), v, fill=WHITE, font=fr)
        y += 25

    # Mini tarjeta inferior izquierda: estado sistema / ATIS
    d.rectangle([16, H - 118, 378, H - 16], fill=BG_PANEL, outline=BORDER, width=1)
    d.text((28, H - 106), "ATIS SVBC INFO K  •  18:30Z", fill=CYAN, font=fh)
    d.text((28, H - 82), "WIND 120/11KT  VIS 10KM  FEW024", fill=WHITE, font=fr)
    d.text((28, H - 60), "T29 DP23  QNH 1013  TRL 065", fill=MUTED, font=fr)
    d.text((28, H - 38), "RDP-A OK  FDP OK  VCCS OK  SMR OK", fill=GREEN_OK, font=fr)


def _draw_rings_and_compass(d: ImageDraw.ImageDraw, cx: float, cy: float, px_per_nm: float, rings_nm: list[int]):
    f_rg = load_font(11, mono=True)
    for r_nm in rings_nm:
        r = r_nm * px_per_nm
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=RING, width=1)
        d.text((cx + r * 0.707 + 4, cy - r * 0.707 - 12), f"{r_nm}", fill=(62, 84, 106), font=f_rg)

    # Graduación acimutal exterior
    rmax = rings_nm[-1] * px_per_nm
    for deg in range(0, 360, 10):
        a = math.radians(deg)
        sx, sy = math.sin(a), -math.cos(a)
        tl = 10 if deg % 30 == 0 else 5
        d.line([(cx + sx * (rmax - tl), cy + sy * (rmax - tl)), (cx + sx * rmax, cy + sy * rmax)], fill=(52, 74, 98), width=1)
        if deg % 30 == 0:
            d.text((cx + sx * (rmax + 12) - 10, cy + sy * (rmax + 12) - 6), f"{deg:03d}", fill=(82, 108, 134), font=f_rg)


def gen_ppi(out_dir: Path, fname: str, title: str, range_nm: int, rings: list[int], tracks: list[tuple], wx_blobs: list[tuple], seq_rows: list[tuple], alert_text: str = "", seed: int = 101, show_extended: bool = False):
    W, H = 2048, 1440
    img = Image.new("RGB", (W, H), BG)
    cx, cy = (W - 310) * 0.5 + 8, H * 0.51 + 14
    px_per_nm = (min(W - 380, H - 150) * 0.49) / float(range_nm)

    img = _draw_organic_wx_echoes(img, cx, cy, px_per_nm, wx_blobs, seed=seed)
    d = ImageDraw.Draw(img)
    _draw_rings_and_compass(d, cx, cy, px_per_nm, rings)
    _draw_geo_svbc(d, cx, cy, px_per_nm, show_extended=show_extended)
    _draw_runways_and_ils(d, cx, cy, px_per_nm, show_fin_ticks=True)
    _draw_fixes(d, cx, cy, px_per_nm, range_nm)
    for tr in tracks:
        _draw_track(d, cx, cy, px_per_nm, *tr)

    _draw_top_bar(d, W, title, range_nm, alert_text=alert_text)
    _draw_side_lists(
        d, W, H, seq_rows,
        "SYS / HANDOFF STATUS",
        [
            ("BLA VOR", "115.90 OK"),
            ("ILS 15", "109.70 OK"),
            ("APP PRI", "119.500"),
            ("APP SEC", "124.200"),
            ("MTCD", "1 WARN" if alert_text else "CLEAR"),
            ("MSAW", "INHIB RWY"),
            ("RECORDER", "ASTERIX ON"),
        ],
    )
    img.save(out_dir / fname, format="PNG", optimize=True)


def gen_efs(out_dir: Path):
    W, H = 1920, 1080
    img = Image.new("RGB", (W, H), (8, 12, 18))
    d = ImageDraw.Draw(img)
    _draw_top_bar(d, W, "EFS BAY — RWY 15 ELECTRONIC FLIGHT STRIPS", 40)

    cols = [("PENDING / INBOUND", 28, 620, CYAN), ("ASSUMED / APPROACH", 650, 1252, WHITE), ("DEPARTURES / RELEASE", 1282, 1892, GREEN_OK)]
    fh = load_font(15, bold=True, mono=True)
    fm = load_font(16, bold=True, mono=True)
    fs = load_font(13, mono=True)

    data = [
        [
            ("LAS804", "B738/M", "SVMI → SVBC", "MARIP 18:45", "FL110→060", "4112"),
            ("CMP214", "B738/M", "MPTO → SVBC", "PIRIT 18:49", "FL150→090", "3241"),
            ("YV3109", "C550/M", "SVMG → SVBC", "BERMU 18:52", "FL100→050", "5120"),
            ("RUT402", "MD83/M", "SVMC → SVBC", "MARIP 18:57", "FL180→110", "2704"),
            ("VVC108", "A320/M", "SVMI → SVBC", "MARIP 19:01", "FL190→120", "4418"),
        ],
        [
            ("VVC412", "A320/M", "ILS Z 15", "FINAL 5.4NM", "022↓015", "4215"),
            ("AVN301", "B734/M", "ILS Z 15", "BASE 11.8NM", "040↓030", "1632"),
            ("YV2841", "BE20/L", "VOR 15", "NARIC 16NM", "060↓040", "0418"),
            ("TUR518", "B733/M", "STAR MARIP", "HOLD 080", "080  —", "2219"),
        ],
        [
            ("EST702", "B734/M", "SVBC → SVMI", "SID MARIP1", "↑FL240", "6102"),
            ("LAS912", "MD82/M", "SVBC → SVMG", "SID BERMU2", "↑FL160", "5411"),
            ("YV1940", "C208/L", "SVBC → SVMT", "VFR EAST", "↑045", "1204"),
            ("AVN504", "A319/M", "SVBC → MPTO", "TAXI RWY 15", "CLR FL340", "3628"),
        ],
    ]

    for (title, x0, x1, acc), rows in zip(cols, data):
        d.rectangle([x0, 56, x1, H - 30], fill=(11, 17, 25), outline=BORDER, width=1)
        d.rectangle([x0, 56, x1, 90], fill=(16, 25, 36))
        d.line([(x0, 90), (x1, 90)], fill=BORDER, width=1)
        d.rectangle([x0, 56, x0 + 4, 90], fill=acc)
        d.text((x0 + 16, 65), f"{title}  ({len(rows)})", fill=acc, font=fh)
        y = 108
        for cs, ac, route, fix, alt, sq in rows:
            d.rectangle([x0 + 12, y, x1 - 12, y + 104], fill=(18, 27, 39), outline=(42, 60, 82), width=1)
            d.rectangle([x0 + 12, y, x0 + 17, y + 104], fill=acc)
            d.text((x0 + 28, y + 12), cs, fill=WHITE, font=load_font(22, bold=True, mono=True))
            d.text((x0 + 170, y + 16), ac, fill=MUTED, font=fs)
            d.text((x1 - 110, y + 14), f"SQ {sq}", fill=CYAN, font=fs)
            d.line([(x0 + 26, y + 46), (x1 - 26, y + 46)], fill=BORDER_DIM, width=1)
            d.text((x0 + 28, y + 56), route, fill=WHITE, font=fm)
            d.text((x0 + 240, y + 58), fix, fill=MUTED, font=fs)
            d.text((x1 - 148, y + 56), alt, fill=GREEN_OK if "↓" in alt or "↑" in alt else AMBER, font=fm)
            y += 120

    img.save(out_dir / "m5_upper_efs_fichas.png", format="PNG", optimize=True)


def gen_metar_taf(out_dir: Path):
    W, H = 1920, 1080
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    _draw_top_bar(d, W, "AWOS / METAR / TAF — SVBC BARCELONA", 40)

    # Rosa de vientos operacional izquierda
    cx, cy, R = 360, 390, 220
    d.rectangle([36, 62, 684, 700], fill=BG_PANEL, outline=BORDER, width=1)
    d.text((56, 78), "SURFACE WIND  RWY 15 TDZ", fill=CYAN, font=load_font(17, bold=True, mono=True))
    for rr in (75, 150, 220):
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=RING, width=1)
    for deg in range(0, 360, 30):
        a = math.radians(deg)
        d.line([(cx + math.sin(a) * 204, cy - math.cos(a) * 204), (cx + math.sin(a) * 220, cy - math.cos(a) * 220)], fill=MUTED, width=1)
        d.text((cx + math.sin(a) * 242 - 14, cy - math.cos(a) * 242 - 8), f"{deg:03d}", fill=MUTED, font=load_font(14, mono=True))
    # Eje pista 15/33
    a15 = math.radians(143)
    d.line([(cx - math.sin(a15) * 195, cy + math.cos(a15) * 195), (cx + math.sin(a15) * 195, cy - math.cos(a15) * 195)], fill=DIM, width=6)
    # Vector viento actual 120/11 KT
    av = math.radians(120)
    d.line([(cx, cy), (cx + math.sin(av) * 165, cy - math.cos(av) * 165)], fill=GREEN_OK, width=4)
    d.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=GREEN_OK)
    d.text((56, 646), "120° / 11 KT   VAR 090–150°   GUST —", fill=WHITE, font=load_font(20, bold=True, mono=True))

    # Tarjetas métricas derecha
    metrics = [
        ("QNH", "1013 hPa", "29.92 inHg", WHITE),
        ("TEMP / DP", "29° / 23°", "RH 70%", WHITE),
        ("VIS / RVR", "10 KM", "RVR > 2000M", GREEN_OK),
        ("CEILING", "FEW 024", "SCT 090", GREEN_OK),
        ("TRL / TL", "FL065", "TA 055", CYAN),
        ("RWY STATE", "DRY", "RWY 15 IN USE", CYAN),
    ]
    mx0, my0 = 716, 62
    for i, (lbl, val, sub, col) in enumerate(metrics):
        r, c = divmod(i, 3)
        x0 = mx0 + c * 394
        y0 = my0 + r * 190
        d.rectangle([x0, y0, x0 + 374, y0 + 170], fill=BG_PANEL, outline=BORDER, width=1)
        d.rectangle([x0, y0, x0 + 374, y0 + 4], fill=col)
        d.text((x0 + 22, y0 + 20), lbl, fill=MUTED, font=load_font(16, bold=True, mono=True))
        d.text((x0 + 22, y0 + 60), val, fill=col, font=load_font(44, bold=True, mono=True))
        d.text((x0 + 22, y0 + 124), sub, fill=MUTED, font=load_font(18, mono=True))

    # Panel METAR / TAF regional
    d.rectangle([716, 460, 1884, 700], fill=BG_PANEL, outline=BORDER, width=1)
    d.text((740, 480), "METAR / TAF  REGIONAL  (ORIENTE VENEZUELA)", fill=CYAN, font=load_font(17, bold=True, mono=True))
    lines = [
        ("SVBC", "METAR SVBC 271800Z 12011KT 9999 FEW024 SCT090 29/23 Q1013 NOSIG"),
        ("SVBC", "TAF SVBC 271700Z 2718/2818 11012KT 9999 FEW025 SCT080 PROB30 2721/2801 7000 TSRA"),
        ("SVMG", "METAR SVMG 271800Z 09014KT 9999 FEW022 30/24 Q1012 NOSIG"),
        ("SVCU", "METAR SVCU 271800Z 10008KT 9999 FEW026 30/22 Q1013 NOSIG"),
        ("SVMT", "METAR SVMT 271800Z 13010KT 8000 SCT020 BKN090 28/24 Q1013"),
    ]
    y = 524
    for ap, ln in lines:
        d.text((740, y), ln, fill=WHITE if ap == "SVBC" else MUTED, font=load_font(16, mono=True))
        y += 33

    # Barra inferior tendencia QNH/Viento
    d.rectangle([36, 728, 1884, 1044], fill=BG_PANEL, outline=BORDER, width=1)
    d.text((58, 746), "TREND 6H  •  WIND SPEED (KT) & BAROMETRIC QNH (hPa)", fill=CYAN, font=load_font(17, bold=True, mono=True))
    for k in range(5):
        gy = 800 + k * 52
        d.line([(90, gy), (1850, gy)], fill=BORDER_DIM, width=1)
    pts_w = [(90 + i * 55, 960 - int(55 + 28 * math.sin(i * 0.45) + 12 * math.cos(i * 1.1))) for i in range(33)]
    pts_q = [(90 + i * 55, 895 - int(22 * math.cos(i * 0.25))) for i in range(33)]
    d.line(pts_w, fill=GREEN_OK, width=3)
    d.line(pts_q, fill=CYAN, width=2)
    img.save(out_dir / "m5_upper_metar_taf_svbc.png", format="PNG", optimize=True)


def gen_iac_chart(out_dir: Path):
    W, H = 1920, 1080
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    _draw_top_bar(d, W, "IAC DARK PLATE — ILS Z RWY 15  SVBC (BLA)", 20)

    # Planta aproximación (arriba)
    d.rectangle([32, 54, 1280, 680], fill=(8, 13, 20), outline=BORDER, width=1)
    cx, cy = 700, 400
    px_per_nm = 21.0
    _draw_rings_and_compass(d, cx, cy, px_per_nm, [5, 10])
    _draw_geo_svbc(d, cx, cy, px_per_nm, False)
    _draw_runways_and_ils(d, cx, cy, px_per_nm, True)
    _draw_fixes(d, cx, cy, px_per_nm, 16)
    d.text((54, 72), "PLAN VIEW   LOC 109.70  CRS 143°   MSA 5200 FT", fill=CYAN, font=load_font(16, bold=True, mono=True))

    # Perfil vertical (abajo)
    d.rectangle([32, 700, 1280, 1048], fill=(8, 13, 20), outline=BORDER, width=1)
    d.text((54, 718), "VERTICAL PROFILE  GP 3.0°  TCH 50 FT  ELEV 25 FT", fill=CYAN, font=load_font(16, bold=True, mono=True))
    d.line([(90, 990), (1220, 990)], fill=WHITE, width=2)
    # Descenso glide path
    d.line([(200, 795), (560, 795), (1080, 990)], fill=CYAN, width=3)
    d.line([(1080, 990), (1180, 990)], fill=WHITE, width=5)
    for x, lbl, alt in [(200, "IF PUERT", "3000"), (560, "FAF D8.0", "2600"), (820, "D4.0", "1340"), (1080, "RWY 15", "25 FT")]:
        d.line([(x, 770), (x, 1005)], fill=BORDER, width=1)
        d.text((x - 32, 1012), lbl, fill=MUTED, font=load_font(14, mono=True))
        d.text((x - 24, 750), alt, fill=WHITE, font=load_font(14, bold=True, mono=True))

    # Tabla mínimos / frecuencias (derecha)
    d.rectangle([1306, 54, 1888, 1048], fill=BG_PANEL, outline=BORDER, width=1)
    d.text((1330, 76), "SVBC  •  ILS Z RWY 15", fill=WHITE, font=load_font(22, bold=True, mono=True))
    d.line([(1326, 114), (1868, 114)], fill=BORDER, width=1)
    rows = [
        ("ATIS", "127.600"),
        ("APP (BLA)", "119.500"),
        ("APP SEC", "124.200"),
        ("TWR", "118.100"),
        ("GND", "121.900"),
        ("ILS LOC", "109.70  I-BLA"),
        ("VOR/DME", "115.90  BLA"),
        ("DA(H) CAT I", "225 (200 FT)"),
        ("VIS MIN", "800 M"),
        ("MISSED APP", "CLIMB 3000 HDG 143°"),
        ("HOLD", "BLA R-323 / 4000"),
        ("TRANS ALT", "FL055"),
    ]
    y = 140
    for k, v in rows:
        d.text((1330, y), f"{k:<13}", fill=MUTED, font=load_font(17, mono=True))
        d.text((1518, y), v, fill=CYAN if "119" in v or "109" in v else WHITE, font=load_font(17, bold=True, mono=True))
        y += 58
        d.line([(1326, y - 16), (1868, y - 16)], fill=BORDER_DIM, width=1)
    img.save(out_dir / "m5_upper_star_iac_chart.png", format="PNG", optimize=True)


def gen_vccs(out_dir: Path):
    """Panel táctil Frequentis 3020X dark-mode ultra-sobrio (sin colores pastel)."""
    W, H = 1280, 800
    img = Image.new("RGB", (W, H), (9, 13, 19))
    d = ImageDraw.Draw(img)

    # Top bar
    d.rectangle([0, 0, W, 56], fill=(13, 19, 27))
    d.line([(0, 56), (W, 56)], fill=BORDER, width=1)
    d.text((22, 16), "FREQUENTIS 3020X  •  VCCS APP-1", fill=WHITE, font=load_font(20, bold=True, mono=True))
    d.text((640, 18), "HS-1: ON    SPKR: -6 dB    MIC: ACTIVE", fill=GREEN_OK, font=load_font(16, mono=True))
    d.text((W - 170, 16), "18:42:17Z", fill=CYAN, font=load_font(22, bold=True, mono=True))

    # Sección izquierda: RADIO FREQUENCIES (2x4 tiles oscuros con banda fina lateral)
    d.text((24, 72), "RADIO  (RX / TX)", fill=MUTED, font=load_font(15, bold=True, mono=True))
    radios = [
        ("119.500", "SVBC APP PRI", "RX/TX", GREEN_OK, True),
        ("124.200", "SVBC APP SEC", "RX", GREEN_OK, True),
        ("118.100", "SVBC TWR", "RX", CYAN, False),
        ("121.900", "SVBC GND", "STBY", DIM, False),
        ("127.600", "ATIS INFO K", "MON", CYAN_SOFT, False),
        ("126.500", "ACC MAIQUETIA", "RX", CYAN, False),
        ("121.500", "EMERGENCY", "GUARD", RED_SOFT, True),
        ("122.800", "UNICOM / OPS", "STBY", DIM, False),
    ]
    for i, (freq, name, st, acc, active) in enumerate(radios):
        r, c = divmod(i, 2)
        x0, y0 = 24 + c * 308, 102 + r * 136
        x1, y1 = x0 + 292, y0 + 120
        bg_t = (22, 34, 46) if active else BG_TILE
        d.rectangle([x0, y0, x1, y1], fill=bg_t, outline=(52, 74, 96) if active else BORDER, width=1)
        d.rectangle([x0, y0, x0 + 5, y1], fill=acc)
        d.text((x0 + 20, y0 + 16), freq, fill=WHITE, font=load_font(30, bold=True, mono=True))
        d.text((x0 + 20, y0 + 58), name, fill=MUTED, font=load_font(16, mono=True))
        d.text((x0 + 20, y0 + 86), st, fill=acc, font=load_font(15, bold=True, mono=True))
        # Micro indicador LED derecha
        d.ellipse([x1 - 28, y0 + 20, x1 - 14, y0 + 34], fill=acc if active else (36, 48, 62))

    # Sección derecha: DIRECT ACCESS / INTERCOM (3x4 tiles sobrios)
    d.text((664, 72), "TELEPHONY  •  DIRECT ACCESS", fill=MUTED, font=load_font(15, bold=True, mono=True))
    lines = [
        ("SVBC TWR", "HOTLINE", GREEN_OK),
        ("SVMI ACC", "EAST SEC", CYAN),
        ("SVMG APP", "MARGARITA", DIM),
        ("SVCU TWR", "CUMANA", DIM),
        ("SVMT APP", "MATURIN", DIM),
        ("SAR RCC", "RESCUE", AMBER),
        ("METEO", "INAMEH", DIM),
        ("OPS BAER", "APRON", DIM),
        ("ARFF", "CRASH FIRE", RED_SOFT),
        ("SUPERV", "APP SUP", CYAN),
        ("SIM INST", "INSTRUCTOR", GREEN_OK),
        ("PHONE", "DIAL PAD", DIM),
    ]
    for i, (lbl, sub, acc) in enumerate(lines):
        r, c = divmod(i, 3)
        x0, y0 = 664 + c * 198, 102 + r * 136
        x1, y1 = x0 + 186, y0 + 120
        d.rectangle([x0, y0, x1, y1], fill=BG_TILE, outline=BORDER, width=1)
        d.rectangle([x0, y0, x1, y0 + 4], fill=acc)
        d.text((x0 + 14, y0 + 28), lbl, fill=WHITE, font=load_font(20, bold=True, mono=True))
        d.text((x0 + 14, y0 + 68), sub, fill=MUTED, font=load_font(14, mono=True))

    # Bottom control bar
    d.rectangle([0, H - 96, W, H], fill=(13, 19, 27))
    d.line([(0, H - 96), (W, H - 96)], fill=BORDER, width=1)
    btns = [("PTT  LOCK", DIM), ("COUPLE", DIM), ("MUTE ALL", DIM), ("SPLIT", CYAN), ("HOLD", AMBER), ("CLEAR", RED_SOFT)]
    for i, (bt, acc) in enumerate(btns):
        x0 = 24 + i * 206
        d.rectangle([x0, H - 76, x0 + 190, H - 20], fill=(18, 26, 36), outline=BORDER, width=1)
        d.rectangle([x0, H - 76, x0 + 190, H - 73], fill=acc)
        d.text((x0 + 40, H - 56), bt, fill=WHITE, font=load_font(17, bold=True, mono=True))

    img.save(out_dir / "m5_vccs_touch_panel.png", format="PNG", optimize=True)


def gen_instructor_screens(out_dir: Path):
    W, H = 1920, 1080
    # LEFT: Instructor Exercise Control + Overview Map
    img = Image.new("RGB", (W, H), BG)
    cx, cy = 1140, 560
    px_per_nm = 6.2
    img = _draw_organic_wx_echoes(img, cx, cy, px_per_nm, [(22, -16, 16, 10, 0.95), (36, -6, 12, 9, 0.7)], seed=303)
    d = ImageDraw.Draw(img)
    _draw_rings_and_compass(d, cx, cy, px_per_nm, [20, 40, 60])
    _draw_geo_svbc(d, cx, cy, px_per_nm, True)
    _draw_runways_and_ils(d, cx, cy, px_per_nm, False)
    _draw_fixes(d, cx, cy, px_per_nm, 65)
    for tr in [
        ("VVC412", "022↓015 155", "SVBC 15 M", -4.2, 5.1, 143, 155, "ASSUMED", (22, -18), False),
        ("AVN301", "040↓030 185", "SVBC 15 M", -12.0, 14.5, 138, 185, "ASSUMED", (-10, -24), False),
        ("LAS804", "110↓060 265", "SVBC 15 M", -32.0, 22.0, 118, 265, "HANDOFF", (20, -16), False),
        ("CMP214", "150↓090 290", "SVBC 15 M", -45.0, -8.0, 74, 290, "HANDOFF", (18, 12), False),
        ("EST702", "085↑240 270", "SVMI DEP", -24.0, 32.0, 310, 270, "ASSUMED", (20, -12), False),
    ]:
        _draw_track(d, cx, cy, px_per_nm, *tr)
    d.rectangle([20, 52, 620, H - 24], fill=BG_PANEL, outline=BORDER, width=1)
    d.text((40, 72), "EXERCISE: SVBC_APP_PEAK_04", fill=CYAN, font=load_font(18, bold=True, mono=True))
    d.text((40, 108), "SIM TIME  00:24:17  |  SPEED 1.0X  |  RUNNING", fill=GREEN_OK, font=load_font(15, mono=True))
    d.line([(36, 142), (604, 142)], fill=BORDER, width=1)
    items = [
        ("ACTIVE TRACKS", "14 / 18"),
        ("WX CELL SE", "MODERATE CB  150/12"),
        ("WIND 1500FT", "115° / 18 KT"),
        ("QNH TREND", "1013 STEADY"),
        ("EVENT 01", "GO-AROUND VVC412  [ARMED]"),
        ("EVENT 02", "EMERG YV2841 R-ENG [IDLE]"),
        ("EVENT 03", "LOSS COMMS CMP214   [IDLE]"),
    ]
    y = 166
    for k, v in items:
        d.text((40, y), f"{k:<15} {v}", fill=WHITE, font=load_font(16, mono=True))
        y += 46
    _draw_top_bar(d, W, "INSTRUCTOR CONSOLE — SCENARIO & WX CONTROL", 60)
    img.save(out_dir / "m5_instructor_sim_left.png", format="PNG", optimize=True)

    # RIGHT: Pseudo-Pilot Multi-Aircraft Command Console
    img2 = Image.new("RGB", (W, H), BG)
    d2 = ImageDraw.Draw(img2)
    _draw_top_bar(d2, W, "PSEUDO-PILOT CONSOLE — FLIGHT COMMAND TABLE", 40)
    hdr = f"{'CALLSIGN':<10}{'TYPE':<8}{'HDG':<7}{'ALT/LVL':<12}{'SPD':<8}{'STATUS':<18}{'LAST CLEARANCE'}"
    d2.rectangle([24, 54, W - 24, 92], fill=(16, 25, 36), outline=BORDER, width=1)
    d2.text((40, 64), hdr, fill=CYAN, font=load_font(17, bold=True, mono=True))
    rows = [
        ("VVC412", "A320", "143°", "022↓015", "155KT", "ILS Z 15 EST", "CLR ILS Z 15, RPT 4NM"),
        ("AVN301", "B734", "135°", "040↓030", "185KT", "BASE RWY 15", "HDG 135, DESC 3000FT"),
        ("YV2841", "BE20", "295°", "060↓040", "175KT", "INBOUND NARIC", "DESC 4000, QNH 1013"),
        ("TUR518", "B733", "090°", "080", "210KT", "HOLD MARIP", "EXP APP 18:52Z"),
        ("LAS804", "B738", "118°", "110↓060", "250KT", "HANDOFF IN", "DESC FL060, DCT MARIP"),
        ("CMP214", "B738", "074°", "150↓090", "285KT", "DESCENT", "DESC FL090, SPD 250"),
        ("EST702", "B734", "310°", "085↑240", "270KT", "SID MARIP1", "CLB FL240, DCT SVMI"),
        ("LAS912", "MD82", "038°", "065↑160", "255KT", "SID BERMU2", "CLB FL160, CNT SVMG"),
        ("YV3109", "C550", "222°", "100↓050", "235KT", "INBOUND", "DESC 5000, QNH 1013"),
        ("RUT402", "MD83", "112°", "180↓110", "295KT", "ENROUTE", "EXP STAR MARIP1"),
    ]
    y = 112
    for i, (cs, tp, hdg, alt, spd, st, clr) in enumerate(rows):
        d2.rectangle([24, y, W - 24, y + 72], fill=(13, 20, 29) if i % 2 == 0 else (10, 15, 22), outline=BORDER_DIM, width=1)
        row_s = f"{cs:<10}{tp:<8}{hdg:<7}{alt:<12}{spd:<8}{st:<18}{clr}"
        d2.text((40, y + 24), row_s, fill=WHITE if i < 4 else MUTED, font=load_font(17, mono=True))
        y += 82
    img2.save(out_dir / "m5_instructor_sim_right.png", format="PNG", optimize=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. APP-1 (40 NM Primary Approach)
    app1_tracks = [
        ("VVC412", "022↓015 155", "SVBC 15 M 4215", -4.2, 5.1, 143, 155, "ASSUMED", (26, -18), False),
        ("AVN301", "040↓030 185", "SVBC 15 M 1632", -10.8, 13.0, 135, 185, "ASSUMED", (22, -26), False),
        ("YV2841", "055↓040 175", "SVBC 15 L 0418", 8.5, -8.2, 312, 175, "CAUTION", (26, -24), True),
        ("TUR518", "080    210", "SVBC 15 M 2219", -18.5, 19.0, 92, 210, "ASSUMED", (-16, -28), False),
        ("LAS804", "110↓060 250", "SVBC 15 M 4112", -27.5, 12.2, 114, 250, "HANDOFF", (24, 18), False),
        ("CMP214", "145↓090 285", "SVBC 15 M 3241", -25.0, -14.0, 68, 285, "HANDOFF", (22, 14), False),
        ("EST702", "075↑240 270", "SVMI DEP  6102", -15.5, 22.0, 310, 270, "ASSUMED", (24, -18), False),
        ("LAS912", "065↑160 255", "SVMG DEP  5411", 11.2, 18.5, 34, 255, "ASSUMED", (-20, -28), False),
        ("YV3109", "095↓050 230", "SVBC 15 M 5120", 19.5, 21.0, 225, 230, "HANDOFF", (28, 12), False),
    ]
    app1_wx = [(20, -18, 9.0, 5.5, 1.05), (27, -11, 6.0, 4.5, 0.85), (15, -24, 5.0, 4.0, 0.72), (-24, -22, 7.0, 4.0, 0.48)]
    app1_seq = [
        ("VVC412", "5.4 NM", "18:44Z"),
        ("AVN301", "12.8 NM", "18:47Z"),
        ("YV2841", "15.6 NM", "18:49Z"),
        ("TUR518", "24.2 NM", "18:52Z"),
        ("LAS804", "30.1 NM", "18:54Z"),
        ("YV3109", "31.8 NM", "18:55Z"),
        ("CMP214", "34.4 NM", "18:57Z"),
    ]
    gen_ppi(out_dir, "m5_radar_ppi_app1.png", "APP-1  119.500 MHz", 40, [10, 20, 30, 40], app1_tracks, app1_wx, app1_seq, alert_text="MTCD: YV2841 / WX SE", seed=101)

    # 2. APP-2 (60 NM Sector Feeder)
    app2_tracks = [
        ("LAS804", "110↓060 250", "SVBC 15 M 4112", -27.5, 12.2, 114, 250, "ASSUMED", (22, -20), False),
        ("CMP214", "150↓090 285", "SVBC 15 M 3241", -41.0, -14.0, 72, 285, "ASSUMED", (22, 16), False),
        ("RUT402", "180↓110 295", "SVBC 15 M 2704", -48.5, 22.0, 112, 295, "HANDOFF", (22, -20), False),
        ("VVC108", "190↓120 310", "SVBC 15 M 4418", -38.0, 35.0, 130, 310, "HANDOFF", (22, -16), False),
        ("YV3109", "095↓050 230", "SVBC 15 M 5120", 19.5, 21.0, 225, 230, "ASSUMED", (22, 14), False),
        ("AVN504", "240↑340 410", "MPTO OVF  3628", 12.0, -34.0, 292, 410, "ASSUMED", (24, -18), False),
        ("EST702", "130↑240 310", "SVMI DEP  6102", -22.0, 28.0, 310, 310, "ASSUMED", (20, -22), False),
        ("LAS912", "095↑160 275", "SVMG DEP  5411", 22.0, 34.0, 32, 275, "HANDOFF", (22, -18), False),
    ]
    app2_wx = [(24, -20, 14.0, 9.0, 1.0), (42, -10, 10.0, 7.0, 0.78), (-32, -30, 10.0, 6.0, 0.55)]
    app2_seq = [
        ("YV3109", "28.4 NM", "18:54Z"),
        ("LAS804", "30.1 NM", "18:54Z"),
        ("CMP214", "43.5 NM", "18:58Z"),
        ("VVC108", "51.2 NM", "19:01Z"),
        ("RUT402", "53.8 NM", "19:02Z"),
    ]
    gen_ppi(out_dir, "m5_radar_ppi_app2.png", "APP-2  124.200 MHz  (FEEDER)", 60, [15, 30, 45, 60], app2_tracks, app2_wx, app2_seq, seed=202, show_extended=True)

    # 3. APP-3 (20 NM Final Director)
    app3_tracks = [
        ("VVC412", "018↓012 145", "SVBC 15 M 4215", -3.4, 4.3, 143, 145, "ASSUMED", (26, -18), False),
        ("AVN301", "030↓022 170", "SVBC 15 M 1632", -7.8, 9.6, 142, 170, "ASSUMED", (26, -18), False),
        ("YV2841", "042↓030 175", "SVBC 15 L 0418", 5.8, -5.8, 320, 175, "CAUTION", (24, -20), True),
        ("TUR518", "055↓040 190", "SVBC 15 M 2219", -11.5, 11.2, 128, 190, "HANDOFF", (-12, -26), False),
    ]
    app3_wx = [(11, -10, 4.5, 3.2, 0.85), (14, -5, 3.2, 2.5, 0.65)]
    app3_seq = [
        ("VVC412", "5.4 NM", "18:44Z"),
        ("AVN301", "11.8 NM", "18:47Z"),
        ("YV2841", "14.2 NM", "18:48Z"),
        ("TUR518", "16.1 NM", "18:50Z"),
    ]
    gen_ppi(out_dir, "m5_radar_ppi_app3.png", "FIN-1  118.600 MHz  (DIRECTOR)", 20, [5, 10, 15, 20], app3_tracks, app3_wx, app3_seq, alert_text="SPACING: VVC412/AVN301 6.4NM", seed=307)

    # 4. 70" Wall TMA Barcelona (2048x1152)
    W, H = 2048, 1152
    img_w = Image.new("RGB", (W, H), BG)
    cx, cy = W * 0.44, H * 0.54
    px_per_nm = 9.0
    img_w = _draw_organic_wx_echoes(img_w, cx, cy, px_per_nm, [(22, -16, 13, 8, 1.0), (35, -8, 10, 7, 0.72), (-28, -22, 8, 5, 0.48)], seed=707)
    dw = ImageDraw.Draw(img_w)
    _draw_rings_and_compass(dw, cx, cy, px_per_nm, [15, 30, 45])
    _draw_geo_svbc(dw, cx, cy, px_per_nm, True)
    _draw_runways_and_ils(dw, cx, cy, px_per_nm, True)
    _draw_fixes(dw, cx, cy, px_per_nm, 55)
    for tr in app1_tracks:
        _draw_track(dw, cx, cy, px_per_nm, *tr)
    _draw_top_bar(dw, W, "TMA SVBC • ORIENTE", 50, alert_text="SVBC RWY 15 IN USE")
    _draw_side_lists(
        dw, W, H, app1_seq,
        "EAST REGION TRAFFIC",
        [("SVBC", "9 ARR / 2 DEP"), ("SVMG", "4 ARR / 1 DEP"), ("SVCU", "1 ARR / 0 DEP"), ("SVMT", "2 ARR / 1 DEP"), ("TOTAL TMA", "14 ACTIVE"), ("WX STATUS", "CB SE 24NM")],
    )
    img_w.save(out_dir / "m5_wall_tma_barcelona_70in.png", format="PNG", optimize=True)

    # 5..10 Upper, VCCS & Instructor
    gen_efs(out_dir)
    gen_metar_taf(out_dir)
    gen_iac_chart(out_dir)
    gen_vccs(out_dir)
    gen_instructor_screens(out_dir)

    files = sorted(out_dir.glob("*.png"))
    for p in files:
        print(f"  [OK] {p.name:36s} {p.stat().st_size/1024:6.1f} KB")
    print(f"[GEN_M5] {len(files)} pantallas realistas generadas en {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
