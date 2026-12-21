"""
scripts/modulos/m5_simulador_app_piso2/generar_texturas_app_m5.py

Genera todas las texturas PBR y pantallas aeronáuticas/institucionales de alta
resolución (máx. 2048 px, PNG estándar, cero WebP) para el Simulador de Control
de Aproximación APP / TRACON (Módulo M5 — Piso 2, Zona 8).

Salida: escenas/assets/textures/m5_app/

Uso:
  python3 scripts/modulos/m5_simulador_app_piso2/generar_texturas_app_m5.py
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "m5_app"
REFS_DIR = OUT_DIR / "refs"
LOGO_IUAC_PATH = PROJECT_ROOT / "03_Recursos y Scripts" / "Recursos" / "logo_iuac_tight.png"
LOGO_INAC_PATH = REFS_DIR / "logo_inac_500px.png"


def load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if mono:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    for p in candidates:
        if Path(p).is_file():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def save_png(img: Image.Image, name: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    w, h = img.size
    assert max(w, h) <= 2048, f"Textura {name} excede 2048px: {w}x{h}"
    dest = OUT_DIR / name
    img.save(dest, format="PNG", optimize=True)
    print(f"  [tex] {name:38s} {w:4d}x{h:<4d} ({dest.stat().st_size / 1024:.1f} KB)")


# ---------------------------------------------------------------------------
# 1. PBR Porcelanato Técnico Gris Mate 60x60 cm (4x4 = 2.40 m tile)
# ---------------------------------------------------------------------------
def gen_porcelanato_gris() -> None:
    rng = np.random.default_rng(502612)
    size = 2048
    n_tiles = 4
    tile = size // n_tiles
    grout = 5  # ~5.8 mm scaled clean crisp joint

    yy, xx = np.mgrid[0:size, 0:size]
    tx, ty = xx // tile, yy // tile
    lx, ly = xx % tile, yy % tile

    noise_f = rng.normal(0.0, 1.0, (size, size)).astype(np.float32)
    low = rng.normal(0.0, 1.0, (64, 64)).astype(np.float32)
    low_im = Image.fromarray(((low * 0.25 + 0.5).clip(0, 1) * 255).astype(np.uint8)).resize((size, size), Image.Resampling.BICUBIC)
    cloud = (np.asarray(low_im, dtype=np.float32) / 255.0 - 0.5) * 14.0

    t_tone = rng.uniform(-6.0, 6.0, (n_tiles, n_tiles)).astype(np.float32)[ty, tx]
    t_cool = rng.uniform(-2.0, 3.0, (n_tiles, n_tiles)).astype(np.float32)[ty, tx]
    t_rough = rng.uniform(0.46, 0.55, (n_tiles, n_tiles)).astype(np.float32)[ty, tx]

    base = np.zeros((size, size, 3), dtype=np.float32)
    # Gris técnico arquitectónico anti-reflejo (ligeramente frío, fiel a 39496405.jpg pero anti-glare)
    base[:, :, 0] = 148.0 + t_tone + cloud + noise_f * 2.4
    base[:, :, 1] = 152.0 + t_tone + cloud + noise_f * 2.4
    base[:, :, 2] = 158.0 + t_tone + t_cool + cloud + noise_f * 2.6

    specks_d = rng.random((size, size)) < 0.015
    specks_l = rng.random((size, size)) < 0.010
    base[specks_d] -= rng.uniform(10.0, 22.0, int(specks_d.sum()))[:, None]
    base[specks_l] += rng.uniform(8.0, 16.0, int(specks_l.sum()))[:, None]

    rough = (t_rough + (cloud / 14.0) * 0.04 + noise_f * 0.014) * 255.0
    bump = 222.0 + cloud * 0.4 + noise_f * 2.6

    dist = np.minimum(np.minimum(lx, tile - 1 - lx), np.minimum(ly, tile - 1 - ly))
    bevel = (dist >= grout // 2) & (dist < grout // 2 + 4)
    gmask = dist < grout // 2

    bt = (dist[bevel] - grout // 2) / 4.0
    bump[bevel] = 115.0 + bt * 105.0
    base[bevel] *= (0.86 + 0.14 * bt)[:, None]
    rough[bevel] = 185.0 - bt * 45.0

    gn = rng.normal(0.0, 4.0, int(gmask.sum()))
    base[gmask, 0] = 74.0 + gn
    base[gmask, 1] = 78.0 + gn
    base[gmask, 2] = 84.0 + gn
    rough[gmask] = 232.0
    bump[gmask] = 32.0

    save_png(Image.fromarray(base.clip(0, 255).astype(np.uint8), "RGB"), "m5_porcelanato_gris_diff.png")
    save_png(Image.fromarray(rough.clip(0, 255).astype(np.uint8), "L"), "m5_porcelanato_gris_rough.png")
    save_png(Image.fromarray(bump.clip(0, 255).astype(np.uint8), "L"), "m5_porcelanato_gris_bump.png")


# ---------------------------------------------------------------------------
# 2. PBR Paneles Acústicos Perforados Gris Grafito (fiel a 39496405.jpg)
# ---------------------------------------------------------------------------
def gen_panel_acustico_perforado() -> None:
    size = 1024
    rng = np.random.default_rng(509123)
    noise = rng.normal(0.0, 2.2, (size, size)).astype(np.float32)

    diff = np.zeros((size, size, 3), dtype=np.float32)
    diff[:, :, 0] = 92.0 + noise
    diff[:, :, 1] = 96.0 + noise
    diff[:, :, 2] = 102.0 + noise
    rough = np.full((size, size), 192.0, dtype=np.float32) + noise * 2.0
    bump = np.full((size, size), 232.0, dtype=np.float32)

    # Microperforaciones uniformes (32x32)
    n_holes = 32
    step = size // n_holes
    r_hole = 6.2
    r_bevel = 8.4

    yy, xx = np.mgrid[0:size, 0:size]
    cy = ((yy % step) - step * 0.5 + 0.5).astype(np.float32)
    cx = ((xx % step) - step * 0.5 + 0.5).astype(np.float32)
    rad = np.sqrt(cx * cx + cy * cy)

    hole = rad <= r_hole
    ring = (rad > r_hole) & (rad <= r_bevel)
    bt = (rad[ring] - r_hole) / (r_bevel - r_hole)

    diff[ring] *= (0.55 + 0.45 * bt)[:, None]
    bump[ring] = 45.0 + 185.0 * bt
    rough[ring] = 228.0 - 36.0 * bt

    diff[hole, 0] = 18.0
    diff[hole, 1] = 20.0
    diff[hole, 2] = 24.0
    bump[hole] = 8.0
    rough[hole] = 248.0

    # Líneas sutiles de junta metálica en borde de módulo
    border = (xx < 4) | (xx >= size - 4) | (yy < 4) | (yy >= size - 4)
    diff[border] = (52.0, 56.0, 62.0)
    bump[border] = 110.0

    save_png(Image.fromarray(diff.clip(0, 255).astype(np.uint8), "RGB"), "m5_panel_acustico_perf_diff.png")
    save_png(Image.fromarray(rough.clip(0, 255).astype(np.uint8), "L"), "m5_panel_acustico_perf_rough.png")
    save_png(Image.fromarray(bump.clip(0, 255).astype(np.uint8), "L"), "m5_panel_acustico_perf_bump.png")


# ---------------------------------------------------------------------------
# 3. PBR Plafón Acústico Modular 60x60 cm
# ---------------------------------------------------------------------------
def gen_plafon_acustico() -> None:
    size = 1024
    rng = np.random.default_rng(77123)
    noise = rng.normal(0.0, 3.0, (size, size)).astype(np.float32)
    diff = np.zeros((size, size, 3), dtype=np.float32)
    diff[:, :, 0] = 222.0 + noise
    diff[:, :, 1] = 225.0 + noise
    diff[:, :, 2] = 229.0 + noise
    bump = np.full((size, size), 210.0, dtype=np.float32) + noise * 3.0

    pores = rng.random((size, size)) < 0.035
    diff[pores] -= 28.0
    bump[pores] = 95.0

    # Fisuras finas de fibra mineral
    img_d = Image.fromarray(diff.clip(0, 255).astype(np.uint8), "RGB")
    img_b = Image.fromarray(bump.clip(0, 255).astype(np.uint8), "L")
    dd = ImageDraw.Draw(img_d)
    db = ImageDraw.Draw(img_b)
    for _ in range(900):
        x = int(rng.integers(0, size))
        y = int(rng.integers(0, size))
        dx = int(rng.integers(-14, 15))
        dy = int(rng.integers(-4, 5))
        dd.line([(x, y), (x + dx, y + dy)], fill=(192, 195, 200), width=1)
        db.line([(x, y), (x + dx, y + dy)], fill=120, width=1)

    save_png(img_d.filter(ImageFilter.GaussianBlur(0.4)), "m5_plafon_acustico_60_diff.png")
    save_png(img_b.filter(ImageFilter.GaussianBlur(0.4)), "m5_plafon_acustico_60_bump.png")


# ---------------------------------------------------------------------------
# 4. Placa Institucional Metálica Pulida INAC | IUAC (usa logos REALES)
# ---------------------------------------------------------------------------
def _make_brushed_metal_bg(w: int, h: int, base_rgb: tuple[int, int, int] = (212, 218, 226), streak_amp: float = 10.0) -> Image.Image:
    rng = np.random.default_rng(4488)
    row_noise = rng.normal(0.0, streak_amp, (h, 1)).astype(np.float32)
    fine = rng.normal(0.0, 2.5, (h, w)).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    grad = ((xx / float(w) - 0.5) * -18.0 + (yy / float(h) - 0.5) * -14.0).astype(np.float32)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        arr[:, :, c] = base_rgb[c] + row_noise + fine + grad
    return Image.fromarray(arr.clip(0, 255).astype(np.uint8), "RGB")


def _fit_rgba_logo(path: Path, max_w: int, max_h: int) -> Image.Image:
    im = Image.open(path).convert("RGBA")
    # Recortar márgenes transparentes o blancos extremos
    arr = np.asarray(im)
    alpha = arr[:, :, 3]
    lum = arr[:, :, :3].mean(axis=2)
    mask = (alpha > 20) & ~((lum > 246) & (alpha > 240))
    if mask.any():
        ys, xs = np.where(mask)
        im = im.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    # Quitar fondo blanco sólido para compositar limpio sobre acero cepillado
    arr2 = np.asarray(im).copy()
    rgb = arr2[:, :, :3].astype(np.int16)
    is_white = (rgb[:, :, 0] > 238) & (rgb[:, :, 1] > 238) & (rgb[:, :, 2] > 238) & (arr2[:, :, 3] > 200)
    arr2[is_white, 3] = 0
    clean = Image.fromarray(arr2, "RGBA")
    w, h = clean.size
    sc = min(max_w / float(w), max_h / float(h))
    return clean.resize((max(1, round(w * sc)), max(1, round(h * sc))), Image.Resampling.LANCZOS)


def gen_placa_inac_iuac() -> None:
    W, H = 2048, 1248
    img = _make_brushed_metal_bg(W, H, base_rgb=(218, 223, 230), streak_amp=8.0)
    draw = ImageDraw.Draw(img)

    # Borde sutil biselado y orificios de los 4 standoffs
    draw.rectangle([16, 16, W - 17, H - 17], outline=(120, 132, 148), width=6)
    draw.rectangle([28, 28, W - 29, H - 29], outline=(242, 246, 250), width=3)
    for sx, sy in ((84, 84), (W - 84, 84), (84, H - 84), (W - 84, H - 84)):
        draw.ellipse([sx - 26, sy - 26, sx + 26, sy + 26], fill=(165, 173, 184), outline=(92, 100, 112), width=4)

    # Logos reales INAC | IUAC
    if LOGO_INAC_PATH.is_file():
        inac = _fit_rgba_logo(LOGO_INAC_PATH, 780, 440)
        img.paste(inac, (165 + (780 - inac.size[0]) // 2, 195 + (440 - inac.size[1]) // 2), inac)
    if LOGO_IUAC_PATH.is_file():
        iuac = _fit_rgba_logo(LOGO_IUAC_PATH, 760, 440)
        img.paste(iuac, (1105 + (760 - iuac.size[0]) // 2, 195 + (440 - iuac.size[1]) // 2), iuac)

    # Separador vertical institucional
    draw.rectangle([1020, 215, 1028, 625], fill=(28, 52, 86))

    # Línea horizontal y textos principales
    draw.rectangle([150, 715, W - 150, 723], fill=(28, 52, 86))
    f_title = load_font(78, bold=True)
    f_sub = load_font(44, bold=True)
    f_meta = load_font(34, bold=False)

    t1 = "Instituto Universitario de Aeronáutica Civil"
    b1 = draw.textbbox((0, 0), t1, font=f_title)
    draw.text(((W - (b1[2] - b1[0])) // 2, 765), t1, fill=(18, 34, 58), font=f_title)

    t2 = "NÚCLEO ORIENTE — BARCELONA (SVBC)"
    b2 = draw.textbbox((0, 0), t2, font=f_sub)
    draw.text(((W - (b2[2] - b2[0])) // 2, 888), t2, fill=(176, 30, 36), font=f_sub)

    t3 = "CONTROL DE APROXIMACIÓN  •  SIMULADOR APP / TRACON"
    b3 = draw.textbbox((0, 0), t3, font=f_meta)
    draw.text(((W - (b3[2] - b3[0])) // 2, 980), t3, fill=(46, 62, 82), font=f_meta)

    t4 = "Aeropuerto Internacional G/D José Antonio Anzoátegui"
    b4 = draw.textbbox((0, 0), t4, font=load_font(28, bold=False))
    draw.text(((W - (b4[2] - b4[0])) // 2, 1060), t4, fill=(68, 82, 98), font=load_font(28, bold=False))

    save_png(img, "m5_placa_inac_iuac.png")


# ---------------------------------------------------------------------------
# 5. Friso Superior y Señalética Operacional
# ---------------------------------------------------------------------------
def gen_friso_y_senales() -> None:
    # Friso laboratorio
    W, H = 2048, 320
    img = _make_brushed_metal_bg(W, H, base_rgb=(42, 48, 56), streak_amp=5.0)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 12], fill=(185, 36, 40))
    d.rectangle([0, H - 12, W, H], fill=(78, 126, 178))
    d.rectangle([14, 22, W - 15, H - 23], outline=(98, 108, 122), width=3)
    f1 = load_font(62, bold=True)
    f2 = load_font(54, bold=True)
    t1 = "LABORATORIO DE RADARES Y VIGILANCIA AÉREA"
    t2 = "/ SIMULACIÓN AVANZADA — APP SVBC"
    b1 = d.textbbox((0, 0), t1, font=f1)
    b2 = d.textbbox((0, 0), t2, font=f2)
    d.text(((W - (b1[2] - b1[0])) // 2, 72), t1, fill=(242, 246, 250), font=f1)
    d.text(((W - (b2[2] - b2[0])) // 2, 176), t2, fill=(140, 198, 245), font=f2)
    save_png(img, "m5_friso_laboratorio_radares.png")

    # Señal Área Restringida
    W, H = 1024, 640
    img = Image.new("RGB", (W, H), (236, 240, 245))
    d = ImageDraw.Draw(img)
    d.rectangle([18, 18, W - 19, H - 19], outline=(20, 48, 86), width=14)
    d.rectangle([42, 42, W - 43, 190], fill=(182, 32, 38))
    ft = load_font(66, bold=True)
    bt = d.textbbox((0, 0), "ÁREA RESTRINGIDA", font=ft)
    d.text(((W - (bt[2] - bt[0])) // 2, 76), "ÁREA RESTRINGIDA", fill=(255, 255, 255), font=ft)
    fsub = load_font(46, bold=True)
    for txt, yy, col in (
        ("SOLO PERSONAL", 248, (18, 32, 52)),
        ("AUTORIZADO", 312, (18, 32, 52)),
        ("CONTROL DE APROXIMACIÓN", 425, (28, 72, 122)),
        ("APP / TRACON — SVBC", 488, (54, 72, 92)),
    ):
        bb = d.textbbox((0, 0), txt, font=fsub if yy < 400 else load_font(38, bold=True))
        ff = fsub if yy < 400 else load_font(38, bold=True)
        d.text(((W - (bb[2] - bb[0])) // 2, yy), txt, fill=col, font=ff)
    save_png(img, "m5_senal_area_restringida.png")

    # Señal luminosa SALIDA / EXIT
    W, H = 1024, 384
    img = Image.new("RGB", (W, H), (14, 152, 74))
    d = ImageDraw.Draw(img)
    d.rectangle([14, 14, W - 15, H - 15], outline=(235, 255, 242), width=14)
    # Pictograma puerta + flecha izquierda
    d.rectangle([72, 70, 212, 314], fill=(240, 255, 246))
    d.polygon([(142, 120), (96, 192), (142, 264), (142, 222), (192, 222), (192, 162), (142, 162)], fill=(14, 152, 74))
    f_ex = load_font(128, bold=True)
    f_sub = load_font(62, bold=True)
    d.text((280, 68), "SALIDA", fill=(246, 255, 248), font=f_ex)
    d.text((430, 232), "EXIT", fill=(215, 252, 228), font=f_sub)
    save_png(img, "m5_senal_salida_exit.png")

    # Señal Extintor CO2
    W, H = 768, 1024
    img = Image.new("RGB", (W, H), (190, 28, 32))
    d = ImageDraw.Draw(img)
    d.rectangle([20, 20, W - 21, H - 21], outline=(255, 255, 255), width=14)
    # Silueta blanca de extintor CO2
    d.rounded_rectangle([265, 255, 485, 655], radius=60, fill=(255, 255, 255))
    d.rectangle([335, 195, 415, 265], fill=(255, 255, 255))
    d.line([(415, 215), (535, 165)], fill=(255, 255, 255), width=24)
    d.polygon([(520, 240), (620, 280), (620, 390), (505, 330)], fill=(255, 255, 255))
    d.line([(335, 220), (245, 275), (245, 380)], fill=(255, 255, 255), width=18)
    d.rectangle([48, 710, W - 48, 960], fill=(255, 255, 255))
    for txt, yy, sz, col in (
        ("EXTINTOR CO₂", 732, 72, (190, 28, 32)),
        ("FUEGOS CLASE B · C", 826, 38, (28, 36, 46)),
        ("EQUIPO ELÉCTRICO / RADAR", 884, 34, (42, 52, 64)),
    ):
        ff = load_font(sz, bold=True)
        bb = d.textbbox((0, 0), txt, font=ff)
        d.text(((W - (bb[2] - bb[0])) // 2, yy), txt, fill=col, font=ff)
    save_png(img, "m5_senal_extintor_co2.png")

    # Panel regulador iluminación radar
    W, H = 512, 768
    img = Image.new("RGB", (W, H), (34, 38, 44))
    d = ImageDraw.Draw(img)
    d.rectangle([16, 16, W - 17, H - 17], outline=(98, 108, 120), width=6)
    d.text((48, 46), "ILUMINACIÓN APP", fill=(215, 228, 240), font=load_font(40, bold=True))
    d.text((48, 100), "MODO RADAR ACTIVO", fill=(86, 226, 165), font=load_font(28, bold=True))
    labels = [("FOSEADO", 0.30, (82, 188, 255)), ("CONSOLAS", 0.65, (255, 206, 98)), ("ACENTO", 0.50, (120, 232, 175))]
    for i, (lbl, lvl, col) in enumerate(labels):
        y0 = 185 + i * 160
        d.text((48, y0), f"{lbl}  {int(lvl*100)}%", fill=(220, 226, 232), font=load_font(26, bold=True, mono=True))
        d.rounded_rectangle([48, y0 + 48, W - 48, y0 + 88], radius=12, fill=(18, 22, 28), outline=(72, 82, 96), width=3)
        kx = 48 + int((W - 96) * lvl)
        d.rounded_rectangle([48, y0 + 48, kx, y0 + 88], radius=12, fill=col)
        d.ellipse([kx - 20, y0 + 44, kx + 20, y0 + 92], fill=(235, 240, 245))
    d.rounded_rectangle([48, 665, W - 48, 725], radius=10, fill=(24, 92, 68), outline=(88, 235, 168), width=3)
    d.text((112, 678), "ESCENA: NOCHE 25%", fill=(238, 255, 246), font=load_font(28, bold=True, mono=True))
    save_png(img, "m5_panel_dimmer_iluminacion.png")


# ---------------------------------------------------------------------------
# 6. Rack 42U Frontal (Albedo + Emisión sutil LEDs)
# ---------------------------------------------------------------------------
def gen_rack_42u() -> None:
    W, H = 1024, 2048
    img = Image.new("RGB", (W, H), (22, 25, 30))
    emit = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(img)
    de = ImageDraw.Draw(emit)
    rng = np.random.default_rng(42042)

    # Rieles 19"
    d.rectangle([28, 28, 86, H - 28], fill=(42, 46, 54))
    d.rectangle([W - 86, 28, W - 28, H - 28], fill=(42, 46, 54))
    for ry in range(60, H - 60, 44):
        d.rectangle([50, ry, 64, ry + 14], fill=(16, 18, 22))
        d.rectangle([W - 64, ry, W - 50, ry + 14], fill=(16, 18, 22))

    # Header de rack
    d.rectangle([96, 56, W - 96, 150], fill=(32, 38, 48), outline=(68, 78, 92), width=3)
    d.text((130, 82), "SVBC-APP-RACK-01  •  TRACON CORE", fill=(168, 212, 245), font=load_font(34, bold=True, mono=True))

    y = 180
    # Patch panels y switches de red (color coded cables)
    for sw_idx in range(4):
        h_u = 88
        d.rectangle([96, y, W - 96, y + h_u], fill=(36, 40, 48), outline=(62, 68, 78), width=2)
        d.text((112, y + 10), f"SW-ATC-{sw_idx+1:02d}", fill=(185, 195, 210), font=load_font(20, bold=True, mono=True))
        for p in range(24):
            px = 260 + p * 26
            d.rectangle([px, y + 26, px + 18, y + 58], fill=(14, 16, 20), outline=(88, 96, 110), width=1)
            if rng.random() < 0.82:
                lc = (58, 255, 128) if rng.random() < 0.78 else (255, 198, 52)
                d.ellipse([px + 5, y + 14, px + 13, y + 22], fill=lc)
                de.ellipse([px + 4, y + 13, px + 14, y + 23], fill=lc)
        # SFP Uplinks
        d.rectangle([890, y + 20, 912, y + 66], fill=(24, 92, 138))
        de.ellipse([896, y + 12, 906, y + 22], fill=(78, 224, 255))
        y += h_u + 16

    # Servidores 2U de simulación radar & FDP/RDP
    srv_labels = [
        "RDP-SVBC-A  [PRIMARY]", "RDP-SVBC-B  [STANDBY]",
        "FDP-TRACK-01", "SIM-PSEUDO-ENGINE",
        "VCCS-VOIP-GW", "ASTERIX-REC-01",
        "AWOS-MET-NODE", "STOR-NAS-24TB",
    ]
    for idx, lbl in enumerate(srv_labels):
        h_u = 132
        d.rectangle([96, y, W - 96, y + h_u], fill=(28, 32, 38), outline=(58, 64, 74), width=3)
        # Bahías hot-swap
        for b in range(6):
            bx = 116 + b * 102
            d.rounded_rectangle([bx, y + 18, bx + 92, y + h_u - 18], radius=6, fill=(40, 45, 52), outline=(72, 78, 88), width=2)
            for vy in range(y + 34, y + h_u - 30, 10):
                d.line([(bx + 12, vy), (bx + 78, vy)], fill=(18, 20, 24), width=4)
            col_led = (48, 248, 128) if b < 5 or idx != 1 else (62, 198, 255)
            if rng.random() < 0.2:
                col_led = (255, 190, 56)
            d.ellipse([bx + 74, y + 24, bx + 84, y + 34], fill=col_led)
            de.ellipse([bx + 72, y + 22, bx + 86, y + 36], fill=col_led)
        d.text((738, y + 28), lbl.split()[0], fill=(158, 196, 232), font=load_font(20, bold=True, mono=True))
        d.text((738, y + 60), "ONLINE" if idx != 1 else "STANDBY", fill=(72, 235, 138) if idx != 1 else (96, 210, 255), font=load_font(18, bold=True, mono=True))
        d.ellipse([894, y + 60, 912, y + 78], fill=(72, 245, 138) if idx != 1 else (72, 200, 255))
        de.ellipse([892, y + 58, 914, y + 80], fill=(72, 245, 138) if idx != 1 else (72, 200, 255))
        y += h_u + 16

    # UPS Inferior 4U
    d.rectangle([96, H - 250, W - 96, H - 64], fill=(24, 26, 30), outline=(66, 72, 82), width=3)
    for lx in range(126, 660, 18):
        d.line([(lx, H - 220), (lx, H - 94)], fill=(12, 14, 18), width=8)
    d.rectangle([700, H - 210, 886, H - 110], fill=(10, 24, 38), outline=(56, 128, 168), width=3)
    d.text((720, H - 190), "UPS 6kVA", fill=(108, 224, 255), font=load_font(28, bold=True, mono=True))
    d.text((720, H - 148), "LOAD 42%", fill=(82, 245, 148), font=load_font(24, bold=True, mono=True))
    de.rectangle([708, H - 202, 878, H - 118], fill=(16, 56, 82))

    save_png(img, "m5_etiqueta_rack_42u_frontal.png")
    save_png(emit, "m5_rack_42u_leds_emit.png")


# ---------------------------------------------------------------------------
# 7. Pantallas Radar PPI SVBC / TMA Barcelona (APP-1, APP-2, APP-3)
# ---------------------------------------------------------------------------
def _rot_pt(cx: float, cy: float, dx: float, dy: float, deg_cw_from_north: float) -> tuple[float, float]:
    rad = math.radians(deg_cw_from_north)
    # 0 deg = North (-Y), 90 deg = East (+X)
    return (cx + dx * math.cos(rad) + dy * math.sin(rad), cy + dx * math.sin(rad) - dy * math.cos(rad))


def _draw_svbc_radar_base(
    w: int,
    h: int,
    cx: int,
    cy: int,
    nm_radius_px: dict[int, int],
    max_nm: int,
    title: str,
    status_right: str,
) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (w, h), (7, 12, 18))
    d = ImageDraw.Draw(img)

    # Línea de costa esquemática de Barcelona / Anzoátegui (bahía al NW, tierra SE)
    coast = [
        (0, int(cy - 340)),
        (int(cx - 260), int(cy - 220)),
        (int(cx - 110), int(cy - 90)),
        (int(cx - 165), int(cy + 40)),
        (int(cx - 420), int(cy + 145)),
        (int(cx - 720), int(cy + 195)),
    ]
    d.line(coast, fill=(28, 72, 92), width=3)
    # Isla Borracha / Chimana sutil
    d.polygon([(cx - 300, cy - 290), (cx - 262, cy - 312), (cx - 245, cy - 275), (cx - 285, cy - 265)], outline=(28, 72, 92), width=2)
    # Zonas de terreno elevado al SE (TMA)
    d.polygon([(cx + 220, cy + 120), (cx + 520, cy + 60), (cx + 680, cy + 320), (cx + 340, cy + 420)], outline=(44, 58, 42), width=2)
    d.text((cx + 335, cy + 245), "TERRAIN MSA 6500", fill=(78, 108, 76), font=load_font(18, bold=True, mono=True))

    # Grilla sutil y anillos de distancia
    px_per_nm = max(nm_radius_px.values()) / float(max_nm)
    for nm, rad in nm_radius_px.items():
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=(24, 78, 92), width=2)
        d.text((cx + 8, cy - rad + 4), f"{nm} NM", fill=(68, 158, 172), font=load_font(17, bold=True, mono=True))

    for deg in range(0, 360, 30):
        rad = math.radians(deg - 90)
        rm = max(nm_radius_px.values()) + 12
        d.line([(cx, cy), (cx + rm * math.cos(rad), cy + rm * math.sin(rad))], fill=(18, 44, 56), width=1)
        tx = cx + (rm + 18) * math.cos(rad) - 18
        ty = cy + (rm + 18) * math.sin(rad) - 10
        d.text((tx, ty), f"{deg:03d}°", fill=(72, 132, 150), font=load_font(16, bold=True, mono=True))

    # Pistas reales cruzadas SVBC: 15/33 (142.6°) y 02/20 (12.47°)
    r1_len = max(46, 3.8 * px_per_nm)
    r2_len = max(42, 3.6 * px_per_nm)
    p33 = _rot_pt(cx, cy, 0, r1_len, 322.6)
    p15 = _rot_pt(cx, cy, 0, r1_len, 142.6)
    d.line([p33, p15], fill=(195, 224, 232), width=7)
    d.text((p33[0] - 46, p33[1] - 26), "33", fill=(220, 240, 248), font=load_font(18, bold=True, mono=True))
    d.text((p15[0] + 10, p15[1] + 2), "15", fill=(86, 252, 148), font=load_font(20, bold=True, mono=True))

    p02 = _rot_pt(cx, cy, 0, r2_len, 12.47)
    p20 = _rot_pt(cx, cy, 0, r2_len, 192.47)
    d.line([p20, p02], fill=(148, 178, 194), width=5)
    d.text((p02[0] + 8, p02[1] - 20), "02", fill=(185, 212, 225), font=load_font(17, bold=True, mono=True))
    d.text((p20[0] - 32, p20[1] + 4), "20", fill=(185, 212, 225), font=load_font(17, bold=True, mono=True))

    # Eje aproximación final RWY 15 extendido
    ext_a = p33
    ext_b = _rot_pt(cx, cy, 0, min(max(nm_radius_px.values()), 16 * px_per_nm), 322.6)
    for k in range(12):
        t0, t1 = k / 12.0, (k + 0.55) / 12.0
        d.line(
            [
                (ext_a[0] + (ext_b[0] - ext_a[0]) * t0, ext_a[1] + (ext_b[1] - ext_a[1]) * t0),
                (ext_a[0] + (ext_b[0] - ext_a[0]) * t1, ext_a[1] + (ext_b[1] - ext_a[1]) * t1),
            ],
            fill=(62, 220, 146),
            width=2,
        )

    # Símbolo VOR/DME BCN 115.90
    vr = 14
    hx = [(cx + vr * math.cos(math.radians(60 * i)), cy + vr * math.sin(math.radians(60 * i))) for i in range(6)]
    d.polygon(hx, outline=(96, 228, 255), width=2)
    d.text((cx + 18, cy - 22), "BCN 115.9", fill=(116, 232, 255), font=load_font(18, bold=True, mono=True))

    # Barra superior de estado
    d.rectangle([0, 0, w, 68], fill=(12, 24, 38), outline=(42, 92, 126), width=2)
    d.text((26, 18), title, fill=(112, 242, 220), font=load_font(28, bold=True, mono=True))
    fsr = load_font(24, bold=True, mono=True)
    bsr = d.textbbox((0, 0), status_right, font=fsr)
    d.text((w - (bsr[2] - bsr[0]) - 28, 20), status_right, fill=(235, 244, 248), font=fsr)

    return img, d


def _draw_blip(
    d: ImageDraw.ImageDraw,
    x: float,
    y: float,
    vx: float,
    vy: float,
    lines: list[str],
    color: tuple[int, int, int],
    lx_off: int = 34,
    ly_off: int = -48,
    alert: str | None = None,
) -> None:
    # Historial trail dots
    for k in (1, 2, 3):
        tx, ty = x - vx * 0.45 * k, y - vy * 0.45 * k
        d.ellipse([tx - 3, ty - 3, tx + 3, ty + 3], fill=tuple(max(18, int(c * 0.42)) for c in color))
    # Vector velocidad
    d.line([(x, y), (x + vx, y + vy)], fill=color, width=2)
    # Blip diamante/cuadro radar
    d.rectangle([x - 7, y - 7, x + 7, y + 7], outline=color, width=3)
    d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=color)
    # Línea líder y etiqueta
    ex, ey = x + lx_off, y + ly_off
    d.line([(x + (7 if lx_off >= 0 else -7), y), (ex, ey + 16)], fill=color, width=2)
    box_w = 186
    box_h = 26 * len(lines) + (28 if alert else 10)
    d.rectangle([ex - 4, ey - 4, ex + box_w, ey + box_h], fill=(8, 16, 24), outline=alert and (255, 76, 68) or tuple(int(c * 0.55) for c in color), width=2)
    f = load_font(19, bold=True, mono=True)
    cy_t = ey
    if alert:
        d.rectangle([ex - 2, ey - 2, ex + box_w - 2, ey + 24], fill=(208, 36, 36))
        d.text((ex + 6, ey), alert, fill=(255, 255, 255), font=load_font(18, bold=True, mono=True))
        cy_t += 26
    for ln in lines:
        d.text((ex + 6, cy_t), ln, fill=color, font=f)
        cy_t += 25


def gen_radar_ppi_screens() -> None:
    # APP-1 Ejecutivo (2048x1440)
    W, H = 2048, 1440
    cx, cy = 830, 745
    img, d = _draw_svbc_radar_base(
        W, H, cx, cy,
        {5: 105, 10: 210, 20: 420, 30: 610}, 30,
        "APP-1 EJECUTIVO  |  TMA BARCELONA (SVBC)  |  119.50 MHz",
        "RWY 15 ACT  •  QNH 1013  •  18:24:09 UTC",
    )
    # Circuito de espera en fijo BCN
    d.rounded_rectangle([cx - 285, cy - 210, cx - 180, cy - 150], radius=30, outline=(245, 198, 72), width=2)
    d.text((cx - 295, cy - 242), "HOLD BCN FL080", fill=(245, 198, 72), font=load_font(17, bold=True, mono=True))
    # Fijos de ruta
    for fx, fy, fn in ((cx - 320, cy - 350, "D12.4 BCN"), (cx + 260, cy - 320, "DORSA"), (cx + 360, cy + 20, "MIRON"), (cx - 190, cy + 360, "PIPAR")):
        d.polygon([(fx, fy - 8), (fx + 8, fy + 6), (fx - 8, fy + 6)], outline=(105, 198, 224), width=2)
        d.text((fx + 12, fy - 10), fn, fill=(116, 204, 232), font=load_font(16, bold=True, mono=True))

    # Alertas STCA en par conflictivo
    p_stca_a = (cx + 185, cy - 165)
    p_stca_b = (cx + 245, cy - 125)
    d.ellipse([p_stca_a[0] - 46, p_stca_a[1] - 46, p_stca_b[0] + 46, p_stca_b[1] + 46], outline=(255, 68, 62), width=4)

    _draw_blip(d, cx - 145, cy - 185, 28, 34, ["V0412 A320", "FL045↓  210", "SVMI → SVBC"], (84, 250, 148), -330, 18)
    _draw_blip(d, cx - 355, cy - 415, 32, 38, ["LSR711 B734", "FL070↓  240", "SVMC → SVBC"], (98, 220, 255), 34, -44)
    _draw_blip(d, p_stca_a[0], p_stca_a[1], 36, 12, ["CON502 B738", "FL095↑  265", "SVBC → SVMI"], (255, 86, 78), 40, -108, alert="STCA 1.8NM/300FT")
    _draw_blip(d, p_stca_b[0], p_stca_b[1], -28, -22, ["AVN304 E190", "FL098↓  250", "SVPM → SVBC"], (255, 198, 72), 42, 18, alert="STCA CONFLICT")
    _draw_blip(d, cx + 80, cy + 225, 26, 22, ["RUT422 MD82", "FL060↑  235", "SVBC → SVPR"], (108, 252, 178), 32, -26)
    _draw_blip(d, cx - 425, cy + 95, 34, -12, ["YV2819 C172", "A025   095", "IUAC VFR"], (248, 224, 92), -218, 20)
    _draw_blip(d, cx + 390, cy - 305, -24, 22, ["CMP218 B738", "FL140↓  280", "MPTO → SVBC"], (108, 224, 255), 32, -40)
    _draw_blip(d, cx - 95, cy + 315, 22, -28, ["YV104E C152", "A018   082", "TRNG SVBC"], (132, 255, 188), 32, 12)
    _draw_blip(d, cx + 45, cy - 445, -18, 30, ["AOG610 AT72", "FL110↓  210", "SVMG → SVBC"], (98, 220, 255), 34, -22)

    # Panel lateral derecho de telemetría & alertas
    px0 = 1525
    d.rectangle([px0, 84, W - 24, H - 24], fill=(12, 20, 28), outline=(44, 92, 124), width=3)
    d.rectangle([px0 + 18, 108, W - 42, 232], fill=(92, 18, 22), outline=(255, 76, 68), width=3)
    d.text((px0 + 42, 122), "⚠ ALERTAS ACTIVAS", fill=(255, 214, 210), font=load_font(26, bold=True, mono=True))
    d.text((px0 + 42, 162), "STCA: CON502 / AVN304", fill=(255, 255, 255), font=load_font(24, bold=True, mono=True))
    d.text((px0 + 42, 196), "SEP 1.8 NM / 300 FT", fill=(255, 196, 112), font=load_font(21, bold=True, mono=True))

    d.rectangle([px0 + 18, 256, W - 42, 344], fill=(16, 42, 32), outline=(72, 218, 148), width=2)
    d.text((px0 + 42, 274), "MSAW: NORMAL (0 ALERT)", fill=(102, 250, 170), font=load_font(23, bold=True, mono=True))
    d.text((px0 + 42, 308), "RADAR PSR/SSR: ONLINE", fill=(168, 232, 214), font=load_font(20, bold=False, mono=True))

    d.text((px0 + 28, 378), "SECUENCIA LLEGADAS 15", fill=(116, 224, 255), font=load_font(24, bold=True, mono=True))
    d.line([(px0 + 24, 412), (W - 48, 412)], fill=(44, 92, 124), width=2)
    seq = [
        ("1", "V0412", "A320", "045", "6 NM"),
        ("2", "LSR711", "B734", "070", "14 NM"),
        ("3", "AVN304", "E190", "098", "19 NM"),
        ("4", "AOG610", "AT72", "110", "22 NM"),
        ("5", "CMP218", "B738", "140", "27 NM"),
    ]
    yy = 432
    for num, cs, tp, fl, dist in seq:
        d.text((px0 + 28, yy), f"{num}. {cs:6s} {tp} FL{fl} {dist}", fill=(224, 238, 246), font=load_font(21, bold=True, mono=True))
        yy += 42

    d.line([(px0 + 24, 668), (W - 48, 668)], fill=(44, 92, 124), width=2)
    d.text((px0 + 28, 688), "CONDICIONES SVBC", fill=(116, 224, 255), font=load_font(24, bold=True, mono=True))
    for i, ln in enumerate((
        "WIND:  070° / 11G15 KT",
        "VIS:   > 10 KM (FEW025)",
        "TEMP:  29°C / DP 23°C",
        "QNH:   1013 hPa (29.92)",
        "TA:    045  |  TL: FL055",
        "APP:   119.50 MHz TX/RX",
        "TWR:   118.10 MHz",
        "ATIS:  127.80 MHz",
    )):
        d.text((px0 + 28, 738 + i * 44), ln, fill=(192, 222, 238), font=load_font(22, bold=True, mono=True))

    d.rectangle([px0 + 18, 1130, W - 42, 1380], fill=(16, 28, 42), outline=(66, 132, 178), width=2)
    d.text((px0 + 36, 1152), "IUAC / INAC SIMULACIÓN", fill=(142, 206, 252), font=load_font(24, bold=True, mono=True))
    d.text((px0 + 36, 1200), "MODO: ENTRENAMIENTO APP", fill=(238, 244, 248), font=load_font(22, bold=True, mono=True))
    d.text((px0 + 36, 1246), "ESCENARIO: TMA-BCN-04", fill=(248, 212, 92), font=load_font(22, bold=True, mono=True))
    d.text((px0 + 36, 1292), "CONFLICTOS ACT.: 1 STCA", fill=(255, 112, 102), font=load_font(22, bold=True, mono=True))
    d.text((px0 + 36, 1336), "TRÁFICO EN SECTOR: 9", fill=(102, 245, 168), font=load_font(22, bold=True, mono=True))

    save_png(img, "m5_radar_ppi_app1.png")

    # APP-2 Coordinador / Planificador (escala 40 NM + MSAW + clima)
    cx, cy = 830, 745
    img2, d2 = _draw_svbc_radar_base(
        W, H, cx, cy,
        {10: 150, 20: 300, 30: 450, 40: 600}, 40,
        "APP-2 COORDINADOR  |  TMA 40 NM  |  SECUENCIACIÓN & METEO",
        "MSAW SE WARN  •  RWY 15/02  •  18:24:09 UTC",
    )
    # Célula convectiva meteo al SW/W
    d2.polygon([(cx - 490, cy + 120), (cx - 380, cy + 40), (cx - 260, cy + 140), (cx - 310, cy + 280), (cx - 440, cy + 260)], fill=(18, 62, 34), outline=(58, 198, 92), width=2)
    d2.polygon([(cx - 430, cy + 140), (cx - 355, cy + 95), (cx - 305, cy + 170), (cx - 370, cy + 225)], fill=(96, 86, 18), outline=(245, 212, 62), width=2)
    d2.text((cx - 455, cy + 292), "CB FL280 MOV W 08KT", fill=(248, 216, 78), font=load_font(18, bold=True, mono=True))

    _draw_blip(d2, cx + 325, cy + 175, 24, 18, ["YV3320 BE20", "A042↓  165", "SVCB → SVBC"], (255, 168, 56), -40, -110, alert="MSAW TERRAIN")
    _draw_blip(d2, cx - 290, cy - 320, 26, 26, ["V0412 A320", "FL045↓  210", "ARR 15"], (84, 250, 148), 32, -32)
    _draw_blip(d2, cx + 190, cy - 380, -24, 22, ["CMP218 B738", "FL140↓  280", "STAR DORSA"], (98, 220, 255), 32, -26)
    _draw_blip(d2, cx + 445, cy - 60, -32, 8, ["TAO809 B733", "FL160↓  270", "OVERFLIGHT"], (208, 226, 242), -205, -36)
    _draw_blip(d2, cx - 120, cy + 445, 16, -28, ["RUT422 MD82", "FL060↑  235", "SID PIPAR"], (112, 252, 178), 32, -24)

    d2.rectangle([1525, 84, W - 24, H - 24], fill=(12, 20, 28), outline=(44, 92, 124), width=3)
    d2.rectangle([1543, 108, W - 42, 232], fill=(98, 62, 12), outline=(255, 188, 62), width=3)
    d2.text((1567, 124), "⚠ ALERTA MSAW", fill=(255, 224, 152), font=load_font(26, bold=True, mono=True))
    d2.text((1567, 164), "YV3320  ALT 4200 FT", fill=(255, 255, 255), font=load_font(24, bold=True, mono=True))
    d2.text((1567, 198), "MVA SECTOR SE: 5500 FT", fill=(255, 206, 98), font=load_font(21, bold=True, mono=True))
    d2.text((1555, 272), "COORDINACIÓN ACC SVMI", fill=(116, 224, 255), font=load_font(23, bold=True, mono=True))
    for i, ln in enumerate((
        "HO: CMP218 -> EST 18:28",
        "HO: TAO809 -> FL160 OK",
        "EST DEP: CON502 -> 18:25",
        "EST DEP: RUT422 -> 18:26",
        "SLOT RWY15: 3 MIN SEP",
        "FLOW RATE: 12 ARR/HR",
        "WXR: CB SW 24NM FL280",
        "NOTAM: TWY C CLSD MAINT",
    )):
        d2.text((1555, 326 + i * 48), ln, fill=(214, 232, 244), font=load_font(21, bold=True, mono=True))
    save_png(img2, "m5_radar_ppi_app2.png")

    # APP-3 Sector Auxiliar / Salidas & VFR IUAC (escala 15 NM)
    img3, d3 = _draw_svbc_radar_base(
        W, H, cx, cy,
        {3: 130, 6: 260, 10: 430, 15: 610}, 15,
        "APP-3 SECTOR AUXILIAR  |  SALIDAS & ENTRENAMIENTO VFR IUAC",
        "120.40 MHz  •  118.10 TWR  •  18:24:09 UTC",
    )
    # Zonas de entrenamiento IUAC
    d3.polygon([(cx - 480, cy + 40), (cx - 210, cy + 80), (cx - 170, cy + 380), (cx - 470, cy + 340)], outline=(96, 212, 168), width=2)
    d3.text((cx - 430, cy + 195), "AREA IUAC SOUTH", fill=(108, 224, 178), font=load_font(20, bold=True, mono=True))
    d3.text((cx - 420, cy + 225), "GND - 4500 FT", fill=(108, 224, 178), font=load_font(18, bold=False, mono=True))

    _draw_blip(d3, cx - 290, cy + 145, 22, -16, ["YV104E C152", "A018   082", "TOUCH & GO"], (120, 255, 184), 32, -32)
    _draw_blip(d3, cx - 380, cy + 285, -18, -22, ["YV218E PA28", "A025   105", "STEEP TURNS"], (120, 255, 184), 32, 14)
    _draw_blip(d3, cx + 190, cy - 220, 24, -22, ["YV2819 C172", "A030   110", "NAV BCN-R045"], (252, 222, 86), 34, -36)
    _draw_blip(d3, cx + 130, cy + 165, 28, 30, ["CON502 B738", "A055↑  240", "SID BCN 1A"], (98, 220, 255), 34, -26)
    _draw_blip(d3, cx - 120, cy - 150, 26, 30, ["V0412 A320", "A022↓  155", "FINAL RWY15"], (84, 250, 148), -220, -40)

    d3.rectangle([1525, 84, W - 24, H - 24], fill=(12, 20, 28), outline=(44, 92, 124), width=3)
    d3.text((1555, 120), "VFR / INSTRUCCIÓN IUAC", fill=(116, 242, 188), font=load_font(25, bold=True, mono=True))
    for i, ln in enumerate((
        "YV104E  C152  018  SO",
        "YV218E  PA28  025  SO",
        "YV2819  C172  030  NE",
        "CON502  B738  055↑ DEP",
        "V0412   A320  022↓ ARR",
        "----------------------",
        "PISTA 15/33:  SERVICIO",
        "PISTA 02/20:  VFR ACT",
        "TRANSIT VFR:  1500 FT",
        "SQUAWK VFR:   1200",
        "SUPERVISOR:   121.50",
    )):
        d3.text((1555, 186 + i * 48), ln, fill=(214, 236, 226), font=load_font(21, bold=True, mono=True))
    save_png(img3, "m5_radar_ppi_app3.png")


# ---------------------------------------------------------------------------
# 8. Pantallas Secundarias Superiores (EFS, METAR/TAF, STAR/IAC)
# ---------------------------------------------------------------------------
def gen_upper_displays() -> None:
    W, H = 1920, 1080
    # EFS - Fichas Electrónicas de Vuelo
    img = Image.new("RGB", (W, H), (11, 16, 23))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 62], fill=(16, 30, 46))
    d.text((28, 15), "EFS  •  FICHAS ELECTRÓNICAS DE VUELO — SVBC APP  |  18:24:09 UTC", fill=(116, 226, 255), font=load_font(26, bold=True, mono=True))
    cols = [
        ("LLEGADAS (ARR)", 28, (24, 62, 102), [
            ("V0412", "A320/M", "SVMI", "FL045", "18:28", "RWY15 FINAL", (96, 178, 255)),
            ("LSR711", "B734/M", "SVMC", "FL070", "18:33", "ILS 15", (96, 178, 255)),
            ("AVN304", "E190/M", "SVPM", "FL098", "18:38", "STCA REV", (255, 102, 92)),
            ("AOG610", "AT72/M", "SVMG", "FL110", "18:42", "STAR DORSA", (96, 178, 255)),
            ("CMP218", "B738/M", "MPTO", "FL140", "18:47", "ESTIMADO", (96, 178, 255)),
        ]),
        ("SALIDAS (DEP)", 658, (88, 62, 22), [
            ("CON502", "B738/M", "SVMI", "FL095↑", "18:21", "SID BCN 1A", (252, 206, 86)),
            ("RUT422", "MD82/M", "SVPR", "FL060↑", "18:23", "SID PIPAR", (252, 206, 86)),
            ("LAS905", "B734/M", "SVMC", "CLRD", "18:31", "HOLD GND", (224, 198, 120)),
            ("V0418", "A320/M", "SVMI", "PRE-FL", "18:45", "GATE 3", (224, 198, 120)),
        ]),
        ("VFR / IUAC / SOBREVUELO", 1288, (22, 74, 52), [
            ("YV104E", "C152/L", "SVBC", "A018", "LOCAL", "T&G SOUTH", (102, 245, 168)),
            ("YV218E", "PA28/L", "SVBC", "A025", "LOCAL", "STEEP TRN", (102, 245, 168)),
            ("YV2819", "C172/L", "SVBC", "A030", "LOCAL", "NAV R045", (102, 245, 168)),
            ("YV3320", "BE20/L", "SVCB", "A042↓", "18:35", "MSAW WARN", (255, 184, 72)),
            ("TAO809", "B733/M", "SVMI", "FL160", "18:30", "OVERFLIGHT", (196, 224, 240)),
        ]),
    ]
    for title, x0, hdr_col, rows in cols:
        d.rectangle([x0, 86, x0 + 602, H - 30], fill=(16, 22, 30), outline=(44, 68, 92), width=2)
        d.rectangle([x0, 86, x0 + 602, 138], fill=hdr_col)
        d.text((x0 + 22, 98), title, fill=(244, 248, 252), font=load_font(24, bold=True, mono=True))
        yy = 160
        for cs, tp, route, fl, eta, st, sc in rows:
            d.rounded_rectangle([x0 + 16, yy, x0 + 586, yy + 148], radius=8, fill=(22, 30, 40), outline=sc, width=3)
            d.rectangle([x0 + 16, yy, x0 + 32, yy + 148], fill=sc)
            d.text((x0 + 48, yy + 14), f"{cs}   {tp}", fill=(245, 250, 255), font=load_font(28, bold=True, mono=True))
            d.text((x0 + 382, yy + 18), eta, fill=sc, font=load_font(24, bold=True, mono=True))
            d.text((x0 + 48, yy + 62), f"ADEP/ADES: {route}   ALT: {fl}", fill=(196, 214, 228), font=load_font(21, bold=True, mono=True))
            d.text((x0 + 48, yy + 102), f"STATUS: {st}", fill=sc, font=load_font(21, bold=True, mono=True))
            yy += 168
    save_png(img, "m5_upper_efs_fichas.png")

    # METAR / TAF / Estado Radioayudas
    img = Image.new("RGB", (W, H), (10, 16, 24))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 62], fill=(16, 30, 46))
    d.text((28, 15), "METAR / TAF SVBC  •  AWOS & ESTADO DE RADIOAYUDAS  |  18:24 UTC", fill=(116, 242, 200), font=load_font(26, bold=True, mono=True))

    d.rectangle([28, 90, 1180, 430], fill=(15, 24, 34), outline=(44, 92, 124), width=2)
    d.text((52, 110), "METAR SVBC 201800Z 07011G15KT 9999 FEW025 SCT080 29/23 Q1013 NOSIG", fill=(96, 248, 168), font=load_font(23, bold=True, mono=True))
    d.text((52, 168), "TAF SVBC 201700Z 2018/2118 07012KT 9999 FEW025", fill=(214, 232, 244), font=load_font(22, bold=False, mono=True))
    d.text((52, 206), "  TEMPO 2020/2024 06015G25KT 4000 TSRA FEW020CB SCT040", fill=(252, 206, 86), font=load_font(22, bold=True, mono=True))
    d.text((52, 244), "  BECMG 2100/2102 09008KT 9999 FEW025", fill=(214, 232, 244), font=load_font(22, bold=False, mono=True))
    d.text((52, 314), "RVR RWY 15: >2000m   |   CROSSWIND: 9 KT   |   TAILWIND: 0 KT", fill=(138, 212, 245), font=load_font(23, bold=True, mono=True))
    d.text((52, 366), "ALT TRANSICIÓN: 4500 FT   |   DA: 26°C   |   HUM: 72%", fill=(196, 218, 232), font=load_font(22, bold=True, mono=True))

    # Rosa de vientos
    wc_x, wc_y, wr = 1545, 310, 175
    d.ellipse([wc_x - wr, wc_y - wr, wc_x + wr, wc_y + wr], fill=(14, 24, 34), outline=(58, 128, 164), width=3)
    d.line([_rot_pt(wc_x, wc_y, 0, wr - 24, 322.6), _rot_pt(wc_x, wc_y, 0, wr - 24, 142.6)], fill=(190, 214, 226), width=8)
    d.line([_rot_pt(wc_x, wc_y, 0, wr - 34, 12.5), _rot_pt(wc_x, wc_y, 0, wr - 34, 192.5)], fill=(120, 146, 164), width=5)
    wp = _rot_pt(wc_x, wc_y, 0, wr - 16, 70)
    d.line([(wc_x, wc_y), wp], fill=(82, 250, 156), width=6)
    d.ellipse([wp[0] - 9, wp[1] - 9, wp[0] + 9, wp[1] + 9], fill=(82, 250, 156))
    d.text((wc_x - 86, wc_y + wr + 18), "070° / 11G15 KT", fill=(82, 250, 156), font=load_font(24, bold=True, mono=True))

    # Estado Radioayudas
    d.rectangle([28, 466, 1180, H - 36], fill=(15, 24, 34), outline=(44, 92, 124), width=2)
    d.text((52, 488), "ESTADO DE RADIOAYUDAS Y SISTEMAS — SVBC", fill=(116, 224, 255), font=load_font(25, bold=True, mono=True))
    navaids = [
        ("VOR/DME BCN 115.90", "OPERATIVO", (78, 245, 148)),
        ("ILS / LOC RWY 15", "OPERATIVO", (78, 245, 148)),
        ("RADAR PRIMARIO PSR", "OPERATIVO", (78, 245, 148)),
        ("RADAR SECUNDARIO SSR", "OPERATIVO", (78, 245, 148)),
        ("VHF APP 119.50 MHz", "TX/RX OK", (78, 245, 148)),
        ("VHF TWR 118.10 MHz", "TX/RX OK", (78, 245, 148)),
        ("ATIS 127.80 MHz", "EMITIENDO", (78, 245, 148)),
        ("ENLACE ACC SVMI", "OK (18 ms)", (78, 245, 148)),
        ("PAPI RWY 15 / 33", "OPERATIVO", (78, 245, 148)),
        ("AWOS ANEMÓMETRO", "MAINT BKUP", (252, 198, 72)),
    ]
    for i, (nm, st, col) in enumerate(navaids):
        col_i = i % 2
        row_i = i // 2
        bx = 52 + col_i * 555
        by = 556 + row_i * 92
        d.rounded_rectangle([bx, by, bx + 528, by + 72], radius=8, fill=(22, 32, 44), outline=col, width=2)
        d.ellipse([bx + 18, by + 24, bx + 42, by + 48], fill=col)
        d.text((bx + 56, by + 20), nm, fill=(232, 240, 246), font=load_font(21, bold=True, mono=True))
        d.text((bx + 365, by + 20), st, fill=col, font=load_font(20, bold=True, mono=True))

    d.rectangle([1216, 560, W - 28, H - 36], fill=(15, 24, 34), outline=(44, 92, 124), width=2)
    d.text((1250, 588), "RELOJ OPERACIONAL", fill=(116, 224, 255), font=load_font(24, bold=True, mono=True))
    d.text((1250, 650), "18:24:09", fill=(92, 250, 178), font=load_font(96, bold=True, mono=True))
    d.text((1250, 768), "UTC (HLV 14:24:09)", fill=(198, 220, 236), font=load_font(26, bold=True, mono=True))
    d.text((1250, 845), "PRESIÓN ESTACIÓN:", fill=(168, 198, 218), font=load_font(22, bold=False, mono=True))
    d.text((1250, 886), "QNH 1013 hPa / 29.92", fill=(252, 214, 96), font=load_font(28, bold=True, mono=True))
    d.text((1250, 956), "PISTA EN USO: 15 (3012m)", fill=(96, 248, 168), font=load_font(24, bold=True, mono=True))
    save_png(img, "m5_upper_metar_taf_svbc.png")

    # STAR / IAC VOR/DME RWY 15 SVBC (modo nocturno)
    img = Image.new("RGB", (W, H), (10, 14, 20))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 62], fill=(20, 32, 48))
    d.text((28, 15), "IAC  •  SVBC BARCELONA  —  VOR/DME RWY 15  (NOCTURNA)  |  BCN 115.90", fill=(242, 248, 252), font=load_font(26, bold=True, mono=True))
    # Planta aproximación
    d.rectangle([28, 86, 1240, 700], fill=(13, 19, 26), outline=(58, 108, 138), width=2)
    cx, cy = 630, 410
    d.ellipse([cx - 210, cy - 210, cx + 210, cy + 210], outline=(48, 118, 148), width=2)
    d.ellipse([cx - 110, cy - 110, cx + 110, cy + 110], outline=(48, 118, 148), width=2)
    d.line([(cx - 420, cy), (cx + 420, cy)], fill=(36, 72, 92), width=1)
    d.line([(cx, cy - 290), (cx, cy + 260)], fill=(36, 72, 92), width=1)
    p_iaf = _rot_pt(cx, cy, 0, 220, 322.6)
    p_faf = _rot_pt(cx, cy, 0, 115, 322.6)
    p_thr = _rot_pt(cx, cy, 0, 24, 322.6)
    d.line([p_iaf, p_thr], fill=(82, 248, 156), width=5)
    d.line([_rot_pt(cx, cy, 0, 32, 322.6), _rot_pt(cx, cy, 0, 32, 142.6)], fill=(238, 246, 252), width=9)
    d.ellipse([p_iaf[0] - 9, p_iaf[1] - 9, p_iaf[0] + 9, p_iaf[1] + 9], fill=(252, 206, 86))
    d.text((p_iaf[0] - 210, p_iaf[1] - 20), "IAF D12.4 BCN 3000'", fill=(252, 206, 86), font=load_font(20, bold=True, mono=True))
    d.text((p_faf[0] - 190, p_faf[1] + 10), "FAF D6.2 BCN 2000'", fill=(102, 242, 184), font=load_font(20, bold=True, mono=True))
    d.text((cx + 22, cy - 20), "VOR BCN 115.9", fill=(102, 224, 255), font=load_font(20, bold=True, mono=True))

    # Perfil vertical
    d.rectangle([28, 724, 1240, H - 28], fill=(13, 19, 26), outline=(58, 108, 138), width=2)
    d.text((52, 742), "PERFIL VERTICAL — DESCENSO 3.0°  (MDA 520 FT)", fill=(116, 224, 255), font=load_font(22, bold=True, mono=True))
    pts_prof = [(120, 815), (470, 815), (760, 895), (1090, 995), (1180, 995)]
    d.line(pts_prof, fill=(84, 250, 152), width=5)
    d.line([(80, 995), (1200, 995)], fill=(190, 208, 220), width=3)
    for px, py, lbl in ((150, 784, "3000' D12.4"), (455, 784, "2000' D6.2"), (760, 860, "1040' D3.0"), (1025, 962, "MAPt BCN")):
        d.text((px, py), lbl, fill=(242, 248, 252), font=load_font(19, bold=True, mono=True))

    # MSA 25 NM y notas
    d.rectangle([1268, 86, W - 28, H - 28], fill=(13, 19, 26), outline=(58, 108, 138), width=2)
    d.text((1310, 114), "MSA 25 NM BCN VOR", fill=(252, 206, 86), font=load_font(26, bold=True, mono=True))
    mcx, mcy, mr = 1580, 360, 175
    d.ellipse([mcx - mr, mcy - mr, mcx + mr, mcy + mr], outline=(242, 248, 252), width=3)
    d.line([(mcx - mr, mcy), (mcx + mr, mcy)], fill=(242, 248, 252), width=2)
    d.line([(mcx, mcy - mr), (mcx, mcy + mr)], fill=(242, 248, 252), width=2)
    d.text((mcx - 120, mcy - 86), "2800'", fill=(102, 248, 168), font=load_font(34, bold=True, mono=True))
    d.text((mcx + 28, mcy - 86), "3400'", fill=(102, 248, 168), font=load_font(34, bold=True, mono=True))
    d.text((mcx - 120, mcy + 42), "3200'", fill=(252, 214, 96), font=load_font(34, bold=True, mono=True))
    d.text((mcx + 28, mcy + 42), "6500'", fill=(255, 116, 98), font=load_font(34, bold=True, mono=True))
    for i, ln in enumerate((
        "FRECUENCIAS SVBC",
        "APP:   119.50 MHz",
        "TWR:   118.10 MHz",
        "GND:   121.90 MHz",
        "ATIS:  127.80 MHz",
        "EMERG: 121.50 MHz",
        "",
        "APROX. FRUSTRADA:",
        "Subir rumbo 143°",
        "a 3000 FT, virar der.",
        "al VOR BCN para espera.",
    )):
        col = (116, 224, 255) if i in (0, 7) else (220, 234, 244)
        d.text((1306, 592 + i * 38), ln, fill=col, font=load_font(22, bold=True, mono=True))
    save_png(img, "m5_upper_star_iac_chart.png")


# ---------------------------------------------------------------------------
# 9. Panel Táctil VCCS
# ---------------------------------------------------------------------------
def gen_vccs_panel() -> None:
    W, H = 1280, 800
    img = Image.new("RGB", (W, H), (14, 18, 24))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 62], fill=(24, 34, 48))
    d.text((24, 16), "VCCS — SVBC APP POS 1  |  TX/RX: 119.50 MHz  |  18:24:09 UTC", fill=(116, 240, 210), font=load_font(24, bold=True, mono=True))
    d.text((34, 82), "FRECUENCIAS AIRE / TIERRA (VHF)", fill=(168, 198, 224), font=load_font(20, bold=True, mono=True))
    vhf = [
        ("119.50 MHz", "APP MAIN", "TX/RX", (20, 128, 74), (96, 255, 164)),
        ("118.10 MHz", "TWR SVBC", "RX STBY", (26, 62, 102), (120, 208, 255)),
        ("121.90 MHz", "GND SVBC", "MUTE", (34, 42, 52), (156, 174, 192)),
        ("120.40 MHz", "APP AUX", "RX ON", (24, 82, 92), (112, 240, 232)),
        ("127.80 MHz", "ATIS BCN", "MON", (34, 42, 52), (178, 196, 214)),
        ("121.50 MHz", "EMERG", "GUARD", (118, 28, 32), (255, 168, 158)),
    ]
    for i, (freq, lbl, st, bg, fg) in enumerate(vhf):
        bx = 34 + (i % 3) * 408
        by = 122 + (i // 3) * 162
        d.rounded_rectangle([bx, by, bx + 384, by + 138], radius=12, fill=bg, outline=fg, width=3)
        d.text((bx + 24, by + 18), freq, fill=(250, 252, 255), font=load_font(34, bold=True, mono=True))
        d.text((bx + 24, by + 68), lbl, fill=fg, font=load_font(24, bold=True, mono=True))
        d.text((bx + 258, by + 72), st, fill=(255, 255, 255), font=load_font(21, bold=True, mono=True))

    d.text((34, 466), "INTERCOM / COORDINACIÓN DIRECTA", fill=(168, 198, 224), font=load_font(20, bold=True, mono=True))
    ic = [("TWR SVBC", (28, 72, 112)), ("ACC SVMI", (28, 72, 112)), ("SUPERVISOR", (92, 68, 22)), ("INSTRUCTOR", (68, 42, 96)), ("METEO", (34, 48, 58)), ("SAR / RESC", (102, 32, 36))]
    for i, (lbl, bg) in enumerate(ic):
        bx = 34 + (i % 3) * 408
        by = 508 + (i // 3) * 124
        d.rounded_rectangle([bx, by, bx + 384, by + 102], radius=10, fill=bg, outline=(120, 148, 178), width=2)
        d.text((bx + 28, by + 32), lbl, fill=(242, 248, 252), font=load_font(26, bold=True, mono=True))
    save_png(img, "m5_vccs_touch_panel.png")


# ---------------------------------------------------------------------------
# 10. Pantalla Mural 70" Situación Aérea TMA Barcelona
# ---------------------------------------------------------------------------
def gen_wall_tma_70in() -> None:
    W, H = 2048, 1152
    cx, cy = 780, 600
    img, d = _draw_svbc_radar_base(
        W, H, cx, cy,
        {15: 130, 30: 260, 45: 390, 60: 500}, 60,
        "SITUACIÓN AÉREA GLOBAL  •  TMA BARCELONA (SVBC)  —  60 NM",
        "INAC | IUAC  •  SIMULACIÓN APP  •  18:24:09 UTC",
    )
    # Aerovías
    for a, b, nm in (
        ((cx - 480, cy - 350), (cx, cy), "UA301"),
        ((cx + 460, cy - 380), (cx, cy), "G442"),
        ((cx - 420, cy + 360), (cx, cy), "V501"),
        ((cx + 490, cy + 160), (cx, cy), "UA550"),
    ):
        d.line([a, b], fill=(42, 92, 116), width=2)
        d.text(((a[0] + b[0]) // 2 + 10, (a[1] + b[1]) // 2 - 20), nm, fill=(84, 176, 206), font=load_font(17, bold=True, mono=True))

    _draw_blip(d, cx - 190, cy - 160, 26, 24, ["V0412 A320", "FL045↓ ARR15"], (84, 250, 148), 28, -32)
    _draw_blip(d, cx + 220, cy - 180, -24, 22, ["CMP218 B738", "FL140↓ STAR"], (98, 220, 255), 28, -30)
    _draw_blip(d, cx + 125, cy - 90, 28, 12, ["CON502 B738", "FL095↑ STCA"], (255, 86, 78), 32, -88, alert="STCA")
    _draw_blip(d, cx - 320, cy + 220, 24, -18, ["YV2819 C172", "A025 VFR"], (252, 222, 86), 28, 14)
    _draw_blip(d, cx + 260, cy + 115, -24, -12, ["YV3320 BE20", "A042 MSAW"], (255, 176, 62), 28, 18)

    d.rectangle([1445, 82, W - 24, H - 24], fill=(12, 20, 30), outline=(44, 96, 128), width=3)
    d.text((1476, 108), "RESUMEN TÁCTICO TMA", fill=(116, 226, 255), font=load_font(28, bold=True, mono=True))
    d.line([(1468, 152), (W - 48, 152)], fill=(44, 96, 128), width=2)
    stats = [
        ("HORA UTC", "18:24:09", (98, 250, 176)),
        ("PISTA ACTIVA", "RWY 15 (ILS)", (98, 250, 176)),
        ("VIENTO", "070° / 11G15", (214, 232, 244)),
        ("QNH", "1013 hPa", (252, 214, 96)),
        ("TRÁFICO TMA", "9 AERONAVES", (116, 224, 255)),
        ("ALERTAS", "1 STCA / 1 MSAW", (255, 102, 92)),
    ]
    for i, (k, v, c) in enumerate(stats):
        yy = 180 + i * 76
        d.text((1478, yy), k, fill=(148, 178, 202), font=load_font(21, bold=True, mono=True))
        d.text((1478, yy + 28), v, fill=c, font=load_font(28, bold=True, mono=True))
    d.rectangle([1470, 668, W - 48, 1090], fill=(16, 26, 38), outline=(58, 118, 152), width=2)
    d.text((1496, 694), "RADIOAYUDAS SVBC", fill=(116, 226, 255), font=load_font(24, bold=True, mono=True))
    for i, ln in enumerate(("● VOR/DME BCN  115.90  OK", "● ILS RWY 15   110.30  OK", "● PSR / SSR    DUAL    OK", "● VHF APP      119.50  OK", "● VHF TWR      118.10  OK", "● ATIS         127.80  OK", "● ESCENARIO:   TMA-BCN-04")):
        d.text((1496, 744 + i * 48), ln, fill=(102, 245, 168) if i < 6 else (252, 214, 96), font=load_font(22, bold=True, mono=True))
    save_png(img, "m5_wall_tma_barcelona_70in.png")


# ---------------------------------------------------------------------------
# 11. Pizarra Aeronáutica de Procedimientos VOR BCN
# ---------------------------------------------------------------------------
def gen_pizarra_vor() -> None:
    W, H = 2048, 1360
    img = Image.new("RGB", (W, H), (240, 244, 246))
    d = ImageDraw.Draw(img)
    # Cabecera
    d.rectangle([0, 0, W, 92], fill=(22, 48, 82))
    d.text((48, 22), "PROCEDIMIENTOS APP SVBC  —  VOR/DME BCN 115.90 & CIRCUITOS DE ESPERA", fill=(246, 250, 252), font=load_font(36, bold=True))

    # Diagrama VOR/DME estilo aula aeronáutica real
    cx, cy = 760, 720
    d.ellipse([cx - 420, cy - 420, cx + 420, cy + 420], outline=(42, 86, 136), width=5)
    d.ellipse([cx - 210, cy - 210, cx + 210, cy + 210], outline=(62, 118, 168), width=3)
    # Radiales
    for deg, lbl, ox, oy in (
        (270, "R-270", -90, -34),
        (322.6, "R-323 / FINAL 15", -145, -36),
        (142.6, "R-143 / FRUST.", -20, 12),
        (45, "R-045 VFR", -24, -36),
    ):
        pa = _rot_pt(cx, cy, 0, 480, deg)
        d.line([(cx, cy), pa], fill=(32, 72, 118), width=4)
        d.text((pa[0] + ox, pa[1] + oy), lbl, fill=(18, 42, 74), font=load_font(24, bold=True))
    # Circuito de espera estándar sobre BCN
    d.rounded_rectangle([cx - 120, cy - 250, cx + 120, cy - 110], radius=70, outline=(192, 34, 38), width=7)
    d.text((cx - 88, cy - 196), "HOLD 3000'", fill=(182, 28, 32), font=load_font(24, bold=True))
    # Pistas 15/33 y 02/20
    d.line([_rot_pt(cx, cy, 0, 95, 322.6), _rot_pt(cx, cy, 0, 95, 142.6)], fill=(22, 28, 36), width=18)
    d.line([_rot_pt(cx, cy, 0, 82, 12.5), _rot_pt(cx, cy, 0, 82, 192.5)], fill=(78, 86, 98), width=12)
    d.text((cx - 90, cy + 122), "VOR BCN", fill=(22, 48, 82), font=load_font(28, bold=True))
    d.text((cx - 595, cy - 265), "D12.4 BCN — 3000 FT", fill=(182, 28, 32), font=load_font(26, bold=True))
    d.text((cx - 465, cy - 112), "D6.2 BCN — 2000 FT", fill=(22, 92, 58), font=load_font(24, bold=True))

    # Columna derecha de notas/frecuencias
    x0 = 1360
    d.rectangle([x0, 140, W - 48, H - 56], fill=(228, 236, 244), outline=(42, 78, 120), width=4)
    d.text((x0 + 36, 174), "SEPARACIÓN MÍNIMA TMA", fill=(22, 48, 82), font=load_font(30, bold=True))
    notes = [
        "• Radar TMA:     5 NM / 1000 FT",
        "• Final RWY 15:  3 NM (Vortex)",
        "• MSA SE Sector: 6500 FT",
        "• TA: 4500 FT  |  TL: FL055",
        "",
        "FRECUENCIAS OPERACIONALES:",
        "• APP MAIN:   119.50 MHz",
        "• APP AUX:    120.40 MHz",
        "• TWR SVBC:   118.10 MHz",
        "• GND SVBC:   121.90 MHz",
        "• ATIS BCN:   127.80 MHz",
        "• GUARDIA:    121.50 MHz",
        "",
        "BRÚJULA / EMERGENCIA:",
        "• Squawk 7500: Interferencia",
        "• Squawk 7600: Falla COM",
        "• Squawk 7700: Emergencia",
    ]
    for i, ln in enumerate(notes):
        col = (182, 28, 32) if "Squawk" in ln or i == 5 or i == 13 else (28, 42, 58)
        d.text((x0 + 36, 240 + i * 58), ln, fill=col, font=load_font(27, bold=True))
    save_png(img, "m5_pizarra_procedimientos_vor.png")


# ---------------------------------------------------------------------------
# 12. Monitores de Puesto Instructor / Pseudopiloto
# ---------------------------------------------------------------------------
def gen_instructor_screens() -> None:
    W, H = 1920, 1080
    # Izquierdo: Control de Escenario & Inyección de Tráfico
    img = Image.new("RGB", (W, H), (12, 16, 22))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 62], fill=(28, 44, 68))
    d.text((28, 15), "INSTRUCTOR / SIM-CTRL  •  ESCENARIO TMA-BCN-04  •  [EN EJECUCIÓN]", fill=(116, 242, 198), font=load_font(26, bold=True, mono=True))
    d.rectangle([28, 92, 1210, H - 32], fill=(16, 22, 30), outline=(48, 92, 128), width=2)
    d.text((52, 114), "LISTA DE TRÁFICO ACTIVO — INYECCIÓN / COMANDOS", fill=(116, 224, 255), font=load_font(24, bold=True, mono=True))
    rows = [
        ("V0412", "A320", "HDG 143", "A045↓", "210KT", "APP1", (84, 250, 148)),
        ("LSR711", "B734", "HDG 160", "FL070↓", "240KT", "APP1", (98, 220, 255)),
        ("CON502", "B738", "HDG 090", "FL095↑", "265KT", "STCA!", (255, 96, 86)),
        ("AVN304", "E190", "HDG 270", "FL098↓", "250KT", "STCA!", (255, 198, 72)),
        ("RUT422", "MD82", "SID PIP", "FL060↑", "235KT", "APP1", (112, 252, 178)),
        ("YV104E", "C152", "VFR S", "A018", "082KT", "APP3", (132, 255, 188)),
        ("YV218E", "PA28", "VFR S", "A025", "105KT", "APP3", (132, 255, 188)),
        ("YV3320", "BE20", "HDG 310", "A042↓", "165KT", "MSAW!", (255, 168, 56)),
    ]
    yy = 178
    for cs, tp, hdg, alt, spd, pos, col in rows:
        d.rounded_rectangle([48, yy, 1188, yy + 84], radius=6, fill=(22, 32, 44), outline=col, width=2)
        d.text((72, yy + 24), f"{cs:7s} {tp:5s}  {hdg:8s}  {alt:7s}  {spd:6s}  [{pos}]", fill=col, font=load_font(26, bold=True, mono=True))
        yy += 102

    d.rectangle([1242, 92, W - 28, H - 32], fill=(16, 22, 30), outline=(48, 92, 128), width=2)
    d.text((1274, 114), "CONTROLES SIMULADOR", fill=(252, 214, 96), font=load_font(24, bold=True, mono=True))
    btns = [("▶ PLAY / PAUSE", (26, 112, 68)), ("+ INYECTAR TRÁFICO", (28, 76, 122)), ("FREEZE POSICIÓN", (92, 68, 22)), ("↺ REINICIAR T+0", (58, 66, 78)), ("GRABAR EVALUACIÓN", (128, 34, 40))]
    for i, (lbl, bg) in enumerate(btns):
        by = 186 + i * 114
        d.rounded_rectangle([1276, by, W - 64, by + 84], radius=10, fill=bg, outline=(198, 222, 240), width=2)
        d.text((1320, by + 26), lbl, fill=(246, 250, 254), font=load_font(28, bold=True, mono=True))
    d.text((1276, 790), "VELOCIDAD SIM:  1.0x", fill=(102, 245, 168), font=load_font(26, bold=True, mono=True))
    d.text((1276, 845), "VIENTO: 070° / 11G15", fill=(198, 220, 238), font=load_font(24, bold=True, mono=True))
    d.text((1276, 898), "TURBULENCIA: MOD SW", fill=(252, 206, 86), font=load_font(24, bold=True, mono=True))
    d.text((1276, 952), "TIEMPO: 00:24:09", fill=(116, 224, 255), font=load_font(24, bold=True, mono=True))
    save_png(img, "m5_instructor_sim_left.png")

    # Derecho: Inyección de Emergencias & Pseudopiloto
    img = Image.new("RGB", (W, H), (14, 15, 21))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 62], fill=(64, 22, 28))
    d.text((28, 15), "PSEUDOPILOTO  •  INYECCIÓN DE EMERGENCIAS & COMUNICACIONES VHF", fill=(255, 220, 214), font=load_font(26, bold=True, mono=True))
    cards = [
        ("STCA ACTIVO", "CON502 / AVN304", "INYECTADO 18:23", (142, 28, 32)),
        ("MSAW ACTIVO", "YV3320 SE SECTOR", "INYECTADO 18:22", (132, 78, 16)),
        ("SQUAWK 7700", "EMERGENCIA MOTOR", "LISTO PARA INY.", (44, 48, 58)),
        ("GO-AROUND 15", "VIENTO CRUZADO", "LISTO PARA INY.", (44, 48, 58)),
        ("FALLA VOR BCN", "115.90 OFF-AIR", "LISTO PARA INY.", (44, 48, 58)),
        ("SQUAWK 7600", "FALLA COM. VHF", "LISTO PARA INY.", (44, 48, 58)),
    ]
    for i, (t1, t2, t3, bg) in enumerate(cards):
        bx = 34 + (i % 3) * 624
        by = 98 + (i // 3) * 204
        d.rounded_rectangle([bx, by, bx + 596, by + 178], radius=12, fill=bg, outline=(228, 232, 238), width=3)
        d.text((bx + 28, by + 24), t1, fill=(255, 255, 255), font=load_font(34, bold=True, mono=True))
        d.text((bx + 28, by + 80), t2, fill=(255, 224, 168), font=load_font(24, bold=True, mono=True))
        d.text((bx + 28, by + 124), t3, fill=(208, 220, 232), font=load_font(22, bold=False, mono=True))

    d.rectangle([34, 526, W - 34, H - 30], fill=(16, 22, 32), outline=(62, 108, 148), width=3)
    d.text((64, 554), "LOG COMANDOS PSEUDOPILOTO (119.50 MHz)", fill=(116, 226, 255), font=load_font(25, bold=True, mono=True))
    logs = [
        "[18:21:14] APP-1 > CON502 climb FL120, turn right heading 110",
        "[18:21:18] PP    > Climbing FL120, right heading 110, CON502",
        "[18:22:40] APP-1 > V0412 cleared VOR/DME RWY 15, report D6.2",
        "[18:22:45] PP    > Cleared VOR/DME 15, call D6.2, V0412",
        "[18:23:12] SYS   > [AUTO] STCA ALERT triggered CON502 / AVN304",
        "[18:23:48] EVAL  > Observación: tiempo respuesta APP-1 = 4.2 seg",
    ]
    for i, ln in enumerate(logs):
        col = (255, 112, 98) if "STCA" in ln else (112, 245, 178) if "EVAL" in ln else (216, 234, 246)
        d.text((64, 616 + i * 62), ln, fill=col, font=load_font(24, bold=True, mono=True))
    save_png(img, "m5_instructor_sim_right.png")


# ---------------------------------------------------------------------------
# Helpers compartidos para logos y gráficos vectoriales aeronáuticos
# ---------------------------------------------------------------------------
def _paste_logo(canvas: Image.Image, candidates: list[Path], max_w: int, max_h: int, pos: tuple[int, int]) -> int:
    """Pega un logo PNG preservando proporción y canal alfa; retorna ancho usado."""
    for p in candidates:
        if p.is_file():
            lg = Image.open(p).convert("RGBA")
            sc = min(max_w / max(1, lg.width), max_h / max(1, lg.height))
            nw, nh = max(1, int(lg.width * sc)), max(1, int(lg.height * sc))
            lg = lg.resize((nw, nh), Image.Resampling.LANCZOS)
            ox = pos[0] + (max_w - nw) // 2
            oy = pos[1] + (max_h - nh) // 2
            canvas.paste(lg, (ox, oy), lg)
            return nw
    return 0


def _draw_dashed_poly(
    d: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    color: tuple[int, int, int],
    width: int = 3,
    dash: float = 18.0,
    gap: float = 10.0,
    closed: bool = True,
) -> None:
    n = len(pts)
    limit = n if closed else n - 1
    for i in range(limit):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        dist = math.hypot(x1 - x0, y1 - y0)
        if dist < 1e-3:
            continue
        ux, uy = (x1 - x0) / dist, (y1 - y0) / dist
        s = 0.0
        while s < dist:
            e = min(dist, s + dash)
            d.line([(x0 + ux * s, y0 + uy * s), (x0 + ux * e, y0 + uy * e)], fill=color, width=width)
            s += dash + gap


def _draw_vor_symbol(
    d: ImageDraw.ImageDraw,
    x: float, y: float, r: float,
    color: tuple[int, int, int],
    compass_r: float = 0.0,
) -> None:
    if compass_r > 0:
        d.ellipse([x - compass_r, y - compass_r, x + compass_r, y + compass_r], outline=color, width=1)
        for deg in range(0, 360, 10):
            tl = 8 if deg % 30 == 0 else 4
            p0 = _rot_pt(x, y, 0, compass_r, deg)
            p1 = _rot_pt(x, y, 0, compass_r - tl, deg)
            d.line([p0, p1], fill=color, width=1)
    d.rectangle([x - r * 1.15, y - r * 0.9, x + r * 1.15, y + r * 0.9], outline=color, width=2)
    hex_pts = [(x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a))) for a in range(0, 360, 60)]
    d.polygon(hex_pts, outline=color, width=2)
    d.ellipse([x - 2.5, y - 2.5, x + 2.5, y + 2.5], fill=color)


def _draw_fix_triangle(d: ImageDraw.ImageDraw, x: float, y: float, s: float, fill: tuple[int, int, int], outline: tuple[int, int, int] | None = None) -> None:
    pts = [(x, y - s), (x - s * 0.92, y + s * 0.72), (x + s * 0.92, y + s * 0.72)]
    d.polygon(pts, fill=fill, outline=outline or fill)


# ---------------------------------------------------------------------------
# 13. Mapa Gigante AIP de Venezuela — ENR 6.1 · FIR Maiquetía (SVZM)
# ---------------------------------------------------------------------------
def gen_mapa_aip_venezuela() -> None:
    # Prioridad 1: rasterizar la carta vectorial oficial AIP Venezuela (ENR 6.1, A2 AutoCAD)
    pdf_candidates = [
        REFS_DIR / "Venezuela_lower_airspace_chart_2020.pdf",
        Path("/home/antigravity/upload/442f4aad-da74-44d1-9dd1-47354bf862d9/Venezuela_lower_airspace_chart_(2020).pdf"),
    ]
    official_pdf = next((p for p in pdf_candidates if p.is_file()), None)
    if official_pdf is not None:
        import shutil
        import subprocess
        import tempfile
        from PIL import ImageEnhance

        if shutil.which("pdftocairo") is not None:
            print(f"  [aip] Rasterizando PDF oficial: {official_pdf.name} ...")
            with tempfile.TemporaryDirectory(prefix="m5_aip_") as td:
                out_prefix = Path(td) / "aip_raw"
                # A2 (1684x1191 pt): -r 200 produce ~4678x3308 px supersampled nítido
                subprocess.run(
                    ["pdftocairo", "-png", "-r", "200", "-singlefile", str(official_pdf), str(out_prefix)],
                    check=True,
                )
                raw_png = Path(f"{out_prefix}.png")
                im = Image.open(raw_png).convert("RGB")

            # Recortar márgenes blancos exteriores vacíos dejando ~1.2% de margen limpio
            arr = np.asarray(im)
            non_white = np.any(arr < 245, axis=2)
            ys, xs = np.where(non_white)
            if len(xs) > 0 and len(ys) > 0:
                x0, x1 = int(xs.min()), int(xs.max())
                y0, y1 = int(ys.min()), int(ys.max())
                pad_x = max(8, int((x1 - x0) * 0.012))
                pad_y = max(8, int((y1 - y0) * 0.012))
                x0 = max(0, x0 - pad_x)
                y0 = max(0, y0 - pad_y)
                x1 = min(im.width, x1 + pad_x)
                y1 = min(im.height, y1 + pad_y)
                im = im.crop((x0, y0, x1, y1))

            # Escalar lado mayor exactamente a 2048 px (norma <= 2048 px, PNG RGB, 0 WebP)
            scale = 2048.0 / max(im.width, im.height)
            nw = max(1, int(round(im.width * scale)))
            nh = max(1, int(round(im.height * scale)))
            im = im.resize((nw, nh), Image.Resampling.LANCZOS)

            # Realce suave de nitidez y micro-contraste para que las líneas finas azules/rojas se lean limpias
            im = ImageEnhance.Contrast(im).enhance(1.10)
            im = ImageEnhance.Color(im).enhance(1.08)
            im = im.filter(ImageFilter.UnsharpMask(radius=0.8, percent=95, threshold=2))

            save_png(im, "m5_mapa_aip_venezuela.png")
            return

    W, H = 2048, 1246
    # Fondo marfil-océano aeronáutico claro (legible incluso en penumbra TRACON)
    img = Image.new("RGB", (W, H), (206, 226, 240))
    d = ImageDraw.Draw(img)

    # Región del mapa: x[38, 1528], y[108, 1204]
    MX0, MY0, MX1, MY1 = 38, 108, 1528, 1204
    LON_MIN, LON_MAX = -73.8, -58.8   # 15.0°
    LAT_MIN, LAT_MAX = 0.4, 13.0      # 12.6°

    def ll(lon: float, lat: float) -> tuple[float, float]:
        x = MX0 + ((lon - LON_MIN) / (LON_MAX - LON_MIN)) * (MX1 - MX0)
        y = MY1 - ((lat - LAT_MIN) / (LAT_MAX - LAT_MIN)) * (MY1 - MY0)
        return (x, y)

    # Masas de tierra vecinas (fondo cálido neutro)
    colombia = [
        (-73.9, 13.1), (-71.3, 12.3), (-71.9, 11.4), (-72.4, 11.0), (-72.9, 10.6),
        (-73.3, 9.2), (-72.5, 8.6), (-72.4, 7.1), (-70.6, 7.0), (-67.9, 6.2),
        (-67.5, 5.2), (-67.8, 3.8), (-67.0, 2.0), (-66.9, 1.2), (-66.8, 0.2),
        (-73.9, 0.2),
    ]
    brasil = [
        (-66.8, 0.2), (-66.9, 1.2), (-65.6, 1.0), (-64.1, 1.7), (-63.4, 2.6),
        (-64.2, 3.8), (-62.8, 4.1), (-61.6, 4.5), (-60.7, 5.2), (-58.6, 4.5), (-58.6, 0.2),
    ]
    guyana = [
        (-60.7, 5.2), (-61.4, 6.1), (-61.1, 7.0), (-60.2, 7.8), (-59.8, 8.6),
        (-58.6, 7.6), (-58.6, 4.5),
    ]
    d.polygon([ll(*p) for p in colombia], fill=(224, 221, 212), outline=(146, 152, 158))
    d.polygon([ll(*p) for p in brasil], fill=(222, 220, 208), outline=(146, 152, 158))
    d.polygon([ll(*p) for p in guyana], fill=(224, 220, 212), outline=(146, 152, 158))

    # Territorio de Venezuela (silueta geográfica reconocible y fiel)
    ven = [
        # Costa caribeña desde Guajira / Golfo de Venezuela hacia el Este
        (-71.35, 11.88), (-71.90, 11.42), (-71.40, 10.95), (-70.95, 11.02),
        (-70.22, 11.45), (-70.18, 12.16), (-69.80, 12.16), (-69.62, 11.55),
        (-69.10, 11.42), (-68.25, 10.88), (-68.02, 10.50), (-67.42, 10.54),
        (-66.85, 10.62), (-66.12, 10.60), (-65.85, 10.22), (-65.08, 10.12),
        (-64.68, 10.18), (-64.35, 10.35), (-64.15, 10.52), (-63.48, 10.70),
        (-62.55, 10.72), (-61.92, 10.66), (-62.22, 10.42), (-62.60, 10.22),
        # Delta del Orinoco y costa atlántica
        (-62.10, 9.88), (-61.55, 9.82), (-60.95, 9.52), (-60.35, 9.10),
        (-59.82, 8.60), (-60.20, 7.82), (-61.08, 7.02), (-61.38, 6.12),
        # Frontera con Guyana (Esequibo/Bolívar) y Brasil
        (-60.72, 5.20), (-61.62, 4.48), (-62.80, 4.10), (-64.18, 3.82),
        (-63.42, 2.60), (-64.10, 1.72), (-65.62, 1.02), (-66.90, 1.22),
        # Frontera con Colombia (Amazonas -> Apure -> Andes -> Zulia)
        (-67.05, 2.02), (-67.82, 3.78), (-67.50, 5.22), (-67.92, 6.18),
        (-69.50, 6.16), (-70.62, 7.02), (-72.42, 7.12), (-72.48, 8.58),
        (-73.32, 9.22), (-72.92, 10.58), (-72.38, 10.98), (-71.92, 11.42),
    ]
    d.polygon([ll(*p) for p in ven], fill=(244, 240, 228), outline=(72, 92, 110), width=3)

    # Relieve sutil (Andes / Cordillera de la Costa / Gran Sabana)
    d.polygon([ll(*p) for p in [(-72.2, 7.6), (-71.1, 8.2), (-69.8, 9.4), (-69.3, 9.8), (-70.3, 9.5), (-71.7, 8.5)]], fill=(230, 222, 200))
    d.polygon([ll(*p) for p in [(-64.2, 5.8), (-62.2, 5.2), (-61.1, 5.5), (-61.6, 6.6), (-63.4, 6.8)]], fill=(228, 226, 206))
    d.polygon([ll(*p) for p in [(-64.6, 9.9), (-63.3, 10.2), (-63.5, 10.45), (-64.7, 10.12)]], fill=(228, 219, 198))

    # Lago de Maracaibo + Islas Caribeñas (Margarita, Tortuga, Aruba, Curazao, Bonaire, Trinidad)
    lago = [(-71.62, 10.75), (-71.35, 10.62), (-71.08, 10.12), (-71.02, 9.58), (-71.36, 9.08), (-71.88, 9.20), (-72.06, 9.78), (-71.96, 10.42)]
    d.polygon([ll(*p) for p in lago], fill=(190, 218, 238), outline=(92, 134, 166), width=2)
    islands = [
        [(-64.42, 11.02), (-64.08, 11.12), (-63.78, 11.00), (-63.92, 10.88), (-64.35, 10.90)],  # Margarita
        [(-61.92, 10.72), (-61.00, 10.84), (-60.95, 10.12), (-61.82, 10.08)],                  # Trinidad
        [(-69.18, 12.28), (-68.82, 12.16), (-68.76, 12.02), (-69.15, 12.12)],                  # Curazao
        [(-70.06, 12.60), (-69.88, 12.44), (-69.96, 12.40), (-70.08, 12.56)],                  # Aruba
        [(-68.42, 12.30), (-68.20, 12.14), (-68.24, 12.04), (-68.44, 12.20)],                  # Bonaire
    ]
    for isl in islands:
        d.polygon([ll(*p) for p in isl], fill=(240, 236, 224), outline=(88, 108, 124), width=2)

    # Río Orinoco (referencia cartográfica)
    orinoco = [(-66.8, 2.8), (-67.4, 4.4), (-67.6, 5.8), (-66.9, 7.1), (-65.4, 7.7), (-63.55, 8.12), (-62.65, 8.32), (-61.4, 8.85)]
    d.line([ll(*p) for p in orinoco], fill=(138, 182, 214), width=3)

    # Cuadrícula Lat/Lon aeronáutica
    grid_f = load_font(15, bold=True, mono=True)
    for lon in range(-72, -59, 2):
        p0, p1 = ll(lon, LAT_MIN), ll(lon, LAT_MAX)
        d.line([p0, p1], fill=(154, 178, 198), width=1)
        d.text((p0[0] - 20, MY1 - 24), f"{abs(lon):02d}°W", fill=(62, 86, 110), font=grid_f)
    for lat in range(2, 14, 2):
        p0, p1 = ll(LON_MIN, lat), ll(LON_MAX, lat)
        d.line([p0, p1], fill=(154, 178, 198), width=1)
        d.text((MX0 + 8, p0[1] - 18), f"{lat:02d}°N", fill=(62, 86, 110), font=grid_f)

    # Límite FIR MAIQUETÍA (SVZM)
    fir_pts = [
        (-73.1, 12.6), (-71.2, 12.5), (-69.3, 12.5), (-67.2, 12.4), (-65.0, 12.3),
        (-62.5, 11.7), (-61.2, 11.0), (-60.2, 9.8), (-59.4, 8.6), (-60.2, 7.3),
        (-60.8, 5.2), (-62.2, 4.1), (-64.1, 1.8), (-66.8, 1.1), (-67.9, 3.8),
        (-68.0, 6.2), (-70.6, 7.0), (-72.5, 7.2), (-73.2, 9.2), (-72.6, 11.2),
    ]
    _draw_dashed_poly(d, [ll(*p) for p in fir_pts], (18, 86, 168), width=4, dash=22, gap=10, closed=True)
    d.text(ll(-68.1, 12.18), "FIR MAIQUETÍA (SVZM)  •  UNL / GND", fill=(18, 72, 144), font=load_font(18, bold=True, mono=True))

    # TMAs principales (Barcelona SVBC destacada en rojo/cian!)
    tmas = [
        (-66.99, 10.60, 0.95, (32, 108, 178), "TMA MIQ"),
        (-71.73, 10.56, 0.78, (32, 108, 178), "TMA MAR"),
        (-67.93, 10.15, 0.58, (32, 108, 178), "TMA VAL"),
        (-63.97, 10.91, 0.52, (32, 108, 178), "TMA PMV"),
        (-63.15, 9.75, 0.55, (32, 108, 178), "TMA MTN"),
        (-62.76, 8.29, 0.62, (32, 108, 178), "TMA PZO"),
        (-64.69, 10.11, 0.74, (196, 36, 42), "TMA SVBC"),
    ]
    for lon, lat, rad_deg, col, lbl in tmas:
        cx, cy = ll(lon, lat)
        rx = rad_deg * ((MX1 - MX0) / (LON_MAX - LON_MIN))
        ry = rad_deg * ((MY1 - MY0) / (LAT_MAX - LAT_MIN))
        ov_fill = (255, 224, 224) if col[0] > 150 else (216, 232, 248)
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=col, width=4 if col[0] > 150 else 2)
        if col[0] > 150:
            d.ellipse([cx - rx * 0.42, cy - ry * 0.42, cx + rx * 0.42, cy + ry * 0.42], fill=ov_fill, outline=col, width=3)

    # Radioayudas VOR/DME reales de Venezuela
    vors = {
        "MIQ": (-66.99, 10.60, "114.8", (8, -32)),
        "BCN": (-64.69, 10.11, "115.9", (-94, 22)),
        "MAR": (-71.73, 10.56, "115.7", (-92, -28)),
        "PMV": (-63.97, 10.91, "114.1", (16, -26)),
        "PZO": (-62.76, 8.29, "114.7", (14, -18)),
        "MTN": (-63.15, 9.75, "115.3", (16, -4)),
        "CBL": (-63.54, 8.12, "115.1", (-104, 14)),
        "VAL": (-67.93, 10.15, "117.7", (-106, 12)),
        "CUM": (-64.13, 10.45, "113.3", (18, 2)),
        "LSP": (-70.15, 11.78, "112.9", (14, -22)),
        "BQM": (-69.36, 10.04, "112.3", (-104, -16)),
        "SFD": (-67.44, 7.88, "113.8", (-102, 8)),
        "SVZ": (-72.44, 7.81, "114.5", (-88, 12)),
        "PTO": (-67.61, 5.62, "113.1", (16, -10)),
        "SGI": (-64.25, 8.88, "113.5", (-108, -6)),
    }

    # Aerovías ATS reales (líneas azul marino / cian con identificadores)
    airways = [
        ("MAR", "LSP", "UG431"),
        ("LSP", "MIQ", "UA550"),
        ("MAR", "BQM", "UW24"),
        ("BQM", "VAL", "UA550"),
        ("VAL", "MIQ", "UG449"),
        ("MIQ", "BCN", "UA550"),
        ("BCN", "PMV", "UG449"),
        ("BCN", "CUM", "UW3"),
        ("BCN", "MTN", "UB689"),
        ("BCN", "SGI", "UA552"),
        ("SGI", "CBL", "UA552"),
        ("CBL", "PZO", "UG431"),
        ("MTN", "PZO", "UL795"),
        ("MIQ", "SFD", "UM527"),
        ("SFD", "PTO", "UM527"),
        ("SVZ", "BQM", "UG449"),
        ("SVZ", "SFD", "UB689"),
        ("MAR", "MIQ", "UL795"),
    ]
    awy_f = load_font(15, bold=True, mono=True)
    for a, b, code in airways:
        pa = ll(vors[a][0], vors[a][1])
        pb = ll(vors[b][0], vors[b][1])
        is_bcn = ("BCN" in (a, b))
        col = (186, 42, 48) if is_bcn else (28, 88, 142)
        d.line([pa, pb], fill=col, width=4 if is_bcn else 2)
        mx, my = (pa[0] + pb[0]) * 0.5, (pa[1] + pb[1]) * 0.5
        if math.hypot(pb[0] - pa[0], pb[1] - pa[1]) > 105:
            tw = len(code) * 9 + 10
            d.rounded_rectangle([mx - tw / 2, my - 11, mx + tw / 2, my + 11], radius=4, fill=(252, 250, 244), outline=col, width=1)
            d.text((mx - tw / 2 + 5, my - 8), code, fill=col, font=awy_f)

    # Waypoints de notificación obligatoria
    for wlon, wlat, wlbl in [(-68.5, 11.4, "KAROL"), (-65.9, 11.3, "VUMOR"), (-61.9, 11.2, "BIKER"), (-64.8, 7.0, "GURIS"), (-62.1, 6.2, "CANAIMA")]:
        wx, wy = ll(wlon, wlat)
        _draw_fix_triangle(d, wx, wy, 7, (28, 88, 142))
        d.text((wx + 10, wy - 9), wlbl, fill=(24, 62, 102), font=load_font(14, bold=True, mono=True))

    # Dibujar símbolos y rótulos VOR encima de aerovías
    vf = load_font(16, bold=True, mono=True)
    for code, (lon, lat, freq, (ox, oy)) in vors.items():
        vx, vy = ll(lon, lat)
        is_bcn = (code == "BCN")
        col = (196, 28, 36) if is_bcn else (18, 66, 126)
        _draw_vor_symbol(d, vx, vy, 11 if is_bcn else 8, col, compass_r=38 if is_bcn else 0)
        lbl = f"{code} {freq}"
        tw = len(lbl) * 10 + 10
        d.rounded_rectangle([vx + ox - 3, vy + oy - 2, vx + ox + tw, vy + oy + 20], radius=3, fill=(255, 252, 246), outline=col, width=2 if is_bcn else 1)
        d.text((vx + ox + 2, vy + oy), lbl, fill=col, font=vf)

    # Etiquetas de países/mares
    d.text(ll(-69.5, 12.82), "MAR CARIBE", fill=(72, 118, 152), font=load_font(22, bold=True))
    d.text(ll(-72.9, 5.2), "COLOMBIA", fill=(116, 116, 108), font=load_font(24, bold=True))
    d.text(ll(-62.5, 2.5), "BRASIL", fill=(116, 116, 108), font=load_font(24, bold=True))
    d.text(ll(-60.4, 6.2), "GUYANA", fill=(116, 116, 108), font=load_font(20, bold=True))
    d.text(ll(-60.4, 10.6), "OCÉANO\nATLÁNTICO", fill=(72, 118, 152), font=load_font(18, bold=True))
    d.text(ll(-67.2, 6.85), "VENEZUELA", fill=(142, 126, 98), font=load_font(36, bold=True))

    # Destacado de Núcleo Oriente en el Mar Caribe libre (sin tapar aerovías)
    bx, by = ll(-64.69, 10.11)
    cx_tag, cy_tag = ll(-63.4, 11.75)
    d.line([(bx + 18, by - 20), (cx_tag, cy_tag + 18)], fill=(196, 28, 36), width=3)
    d.rounded_rectangle([cx_tag - 14, cy_tag - 18, cx_tag + 232, cy_tag + 20], radius=6, fill=(196, 28, 36))
    d.text((cx_tag - 2, cy_tag - 10), "SVBC · APP BARCELONA", fill=(255, 255, 255), font=load_font(18, bold=True, mono=True))

    # Marco del área de carta
    d.rectangle([MX0, MY0, MX1, MY1], outline=(24, 54, 88), width=4)

    # Panel derecho: Leyenda + Datos FIR + Escala + INAC/IUAC (espaciado calibrado sin solapes)
    PX0, PX1 = 1554, W - 34
    d.rectangle([PX0, MY0, PX1, MY1], fill=(246, 244, 238), outline=(24, 54, 88), width=3)
    d.rectangle([PX0, MY0, PX1, MY0 + 52], fill=(20, 48, 82))
    d.text((PX0 + 22, MY0 + 13), "CARTA ENR 6.1 — LEYENDA", fill=(255, 255, 255), font=load_font(22, bold=True))

    ly = MY0 + 68
    legend_rows = [
        ("fir", "Límite FIR Maiquetía (SVZM)"),
        ("tma", "Área Control Terminal (TMA)"),
        ("bcn", "TMA Barcelona (SVBC) · APP"),
        ("awy", "Aerovía Superior ATS (RNAV)"),
        ("vor", "Radioayuda VOR / DME"),
        ("fix", "Punto Notificación Oblig."),
    ]
    lf = load_font(19, bold=True)
    for kind, label in legend_rows:
        if kind == "fir":
            _draw_dashed_poly(d, [(PX0 + 22, ly + 11), (PX0 + 82, ly + 11)], (18, 86, 168), width=4, dash=12, gap=6, closed=False)
        elif kind == "tma":
            d.ellipse([PX0 + 36, ly - 4, PX0 + 68, ly + 26], outline=(32, 108, 178), width=3)
        elif kind == "bcn":
            d.ellipse([PX0 + 36, ly - 4, PX0 + 68, ly + 26], fill=(255, 224, 224), outline=(196, 36, 42), width=3)
        elif kind == "awy":
            d.line([(PX0 + 22, ly + 11), (PX0 + 82, ly + 11)], fill=(28, 88, 142), width=3)
        elif kind == "vor":
            _draw_vor_symbol(d, PX0 + 52, ly + 11, 8, (18, 66, 126))
        elif kind == "fix":
            _draw_fix_triangle(d, PX0 + 52, ly + 11, 8, (28, 88, 142))
        d.text((PX0 + 98, ly), label, fill=(28, 42, 58), font=lf)
        ly += 42

    d.line([(PX0 + 20, ly + 4), (PX1 - 20, ly + 4)], fill=(156, 172, 188), width=2)
    ly += 16
    d.text((PX0 + 22, ly), "SECTORES ACC / FRECUENCIAS", fill=(20, 48, 82), font=load_font(19, bold=True))
    ly += 30
    for ln in (
        "ACC MAIQUETÍA N:  128.50 MHz",
        "ACC MAIQUETÍA E:  125.90 MHz",
        "ACC ORIENTE:      123.70 MHz",
        "APP BARCELONA:    119.50 MHz",
        "APP MARGARITA:    119.70 MHz",
        "APP MATURÍN:      119.10 MHz",
        "APP PTO. ORDAZ:   119.90 MHz",
        "EMERGENCIA VHF:   121.50 MHz",
    ):
        d.text((PX0 + 22, ly), ln, fill=(196, 28, 36) if "BARCELONA" in ln else (32, 46, 62), font=load_font(18, bold=True, mono=True))
        ly += 29

    d.line([(PX0 + 20, ly + 6), (PX1 - 20, ly + 6)], fill=(156, 172, 188), width=2)
    ly += 18
    d.text((PX0 + 22, ly), "DATOS DE NAVEGACIÓN FIR", fill=(20, 48, 82), font=load_font(19, bold=True))
    ly += 30
    for ln in (
        "DIVISIÓN RVSM:   FL290 – FL410",
        "ALT. TRANSICIÓN: 4500 FT (SVBC)",
        "NIV. TRANSICIÓN: FL055 / FL065",
        "DATUM:           WGS-84",
        "DECL. MAGNÉTICA: 12°W (BCN)",
        "PROYECCIÓN:      CÓNICA LAMBERT",
    ):
        d.text((PX0 + 22, ly), ln, fill=(38, 52, 68), font=load_font(17, bold=True, mono=True))
        ly += 26

    # Escala gráfica NM despejada sobre el cajetín INAC/IUAC
    ly = MY1 - 238
    d.line([(PX0 + 20, ly - 10), (PX1 - 20, ly - 10)], fill=(156, 172, 188), width=2)
    d.text((PX0 + 22, ly), "ESCALA APROX. (MILLAS NÁUTICAS)", fill=(20, 48, 82), font=load_font(17, bold=True))
    ly += 28
    sx0, sy0, seg_px = PX0 + 28, ly, 84
    for i in range(4):
        d.rectangle([sx0 + i * seg_px, sy0, sx0 + (i + 1) * seg_px, sy0 + 14], fill=(20, 48, 82) if i % 2 == 0 else (255, 255, 255), outline=(20, 48, 82), width=2)
        d.text((sx0 + i * seg_px - 8, sy0 + 20), f"{i * 50}", fill=(20, 48, 82), font=load_font(15, bold=True, mono=True))
    d.text((sx0 + 4 * seg_px - 28, sy0 + 20), "200 NM", fill=(20, 48, 82), font=load_font(15, bold=True, mono=True))

    # Cajetín institucional inferior derecho
    d.rectangle([PX0 + 18, MY1 - 144, PX1 - 18, MY1 - 18], fill=(255, 255, 255), outline=(20, 48, 82), width=2)
    _paste_logo(img, [OUT_DIR / "logos" / "logo_inac_oficial.png", LOGO_INAC_PATH], 180, 72, (PX0 + 36, MY1 - 134))
    d.line([(PX0 + 228, MY1 - 128), (PX0 + 228, MY1 - 64)], fill=(160, 172, 184), width=2)
    _paste_logo(img, [OUT_DIR / "logos" / "logo_iuac_nobg.png", LOGO_IUAC_PATH], 170, 72, (PX0 + 240, MY1 - 134))
    d.text((PX0 + 44, MY1 - 50), "INAC · IUAC — NÚCLEO ORIENTE (SVBC)", fill=(20, 48, 82), font=load_font(17, bold=True))

    # Cabecera superior institucional
    d.rectangle([0, 0, W, 86], fill=(18, 42, 74))
    d.rectangle([0, 82, W, 88], fill=(196, 36, 42))
    d.text((38, 16), "AIP VENEZUELA  —  MAPA DE NAVEGACIÓN EN RUTA (ENR 6.1)", fill=(250, 252, 255), font=load_font(34, bold=True))
    d.text((38, 56), "FIR MAIQUETÍA (SVZM)  •  ESPACIO AÉREO SUPERIOR / INFERIOR  •  AEROVÍAS ATS & RADIOAYUDAS VOR/DME", fill=(166, 206, 238), font=load_font(18, bold=True, mono=True))
    d.text((W - 390, 28), "SVZM · AIS / INAC", fill=(252, 214, 96), font=load_font(28, bold=True, mono=True))

    save_png(img, "m5_mapa_aip_venezuela.png")


# ---------------------------------------------------------------------------
# 14. Cartelera Gigante TMA de Barcelona (SVBC) — Muro Oeste
# ---------------------------------------------------------------------------
def gen_cartelera_tma_barcelona() -> None:
    # Prioridad 1: rasterizar la carta de área oficial TMA Barcelona 2023 (AutoCAD PDF)
    pdf_candidates = [
        REFS_DIR / "carta_area_tma_barcelona_2023.pdf",
        Path("/home/antigravity/upload/bb48b36e-e76f-456f-bce2-c3ef19bf4531/pdf-carta-de-area-tma-barcelona-2023_compress.pdf"),
    ]
    official_pdf = next((p for p in pdf_candidates if p.is_file()), None)
    if official_pdf is not None:
        import shutil
        import subprocess
        import tempfile
        from PIL import ImageEnhance

        if shutil.which("pdftocairo") is not None:
            print(f"  [tma] Rasterizando PDF oficial: {official_pdf.name} ...")
            with tempfile.TemporaryDirectory(prefix="m5_tma_") as td:
                out_prefix = Path(td) / "tma_raw"
                subprocess.run(
                    ["pdftocairo", "-png", "-r", "240", "-singlefile", str(official_pdf), str(out_prefix)],
                    check=True,
                )
                raw_png = Path(f"{out_prefix}.png")
                im = Image.open(raw_png).convert("RGB")

            if im.height > im.width:
                im = im.rotate(-90, expand=True)

            arr = np.asarray(im)
            non_white = np.any(arr < 245, axis=2)
            ys, xs = np.where(non_white)
            if len(xs) > 0 and len(ys) > 0:
                x0, x1 = int(xs.min()), int(xs.max())
                y0, y1 = int(ys.min()), int(ys.max())
                pad_x = max(8, int((x1 - x0) * 0.012))
                pad_y = max(8, int((y1 - y0) * 0.012))
                x0 = max(0, x0 - pad_x)
                y0 = max(0, y0 - pad_y)
                x1 = min(im.width, x1 + pad_x)
                y1 = min(im.height, y1 + pad_y)
                im = im.crop((x0, y0, x1, y1))

            scale = 2048.0 / max(im.width, im.height)
            nw = max(1, int(round(im.width * scale)))
            nh = max(1, int(round(im.height * scale)))
            im = im.resize((nw, nh), Image.Resampling.LANCZOS)

            im = ImageEnhance.Contrast(im).enhance(1.08)
            im = ImageEnhance.Color(im).enhance(1.06)
            im = im.filter(ImageFilter.UnsharpMask(radius=0.8, percent=95, threshold=2))

            save_png(im, "m5_cartelera_tma_barcelona.png")
            return

    W, H = 2048, 1372
    img = Image.new("RGB", (W, H), (242, 237, 224))
    d = ImageDraw.Draw(img)

    # Área principal de carta TMA
    CX0, CY0, CX1, CY1 = 38, 114, 1482, 1334
    cx, cy = 760, 724
    nm_px = 14.6  # 35 NM -> 511 px

    # Fondo mar Caribe (norte/oeste) sobre tierra costera de Anzoátegui/Sucre
    d.rectangle([CX0, CY0, CX1, CY1], fill=(242, 237, 224))
    sea_poly = [
        (CX0, CY0), (CX1, CY0), (CX1, CY0 + 365),
        (cx + 560, cy - 300), (cx + 420, cy - 230), (cx + 290, cy - 210),
        (cx + 165, cy - 155), (cx + 92, cy - 108), (cx + 35, cy - 52),
        (cx - 28, cy - 22), (cx - 108, cy + 8), (cx - 245, cy + 48),
        (cx - 420, cy + 92), (cx - 610, cy + 128), (CX0, cy + 150),
    ]
    d.polygon(sea_poly, fill=(202, 224, 240))
    d.line(sea_poly[2:-1], fill=(78, 118, 148), width=4)

    # Islas Borrachas / Chimanas / Mochima
    for ix, iy, rx, ry in [(cx - 88, cy - 142, 26, 15), (cx + 42, cy - 182, 22, 13), (cx + 122, cy - 212, 28, 12), (cx + 245, cy - 275, 34, 16)]:
        d.ellipse([ix - rx, iy - ry, ix + rx, iy + ry], fill=(238, 233, 218), outline=(78, 118, 148), width=2)

    # Curvas de relieve Sierra de Turimiquire / sector SE (explica MSA 6500')
    d.ellipse([cx + 140, cy + 115, cx + 690, cy + 565], fill=(229, 219, 194), outline=(176, 156, 118), width=2)
    d.ellipse([cx + 235, cy + 185, cx + 620, cy + 495], fill=(216, 200, 166), outline=(156, 132, 92), width=2)
    d.text((cx + 370, cy + 355), "SIERRA DE TURIMIQUIRE\nMAX ELEV: 5,240 FT", fill=(116, 88, 52), font=load_font(18, bold=True))

    # Ciudades / referencias locales
    d.text((cx - 188, cy - 22), "BARCELONA", fill=(62, 68, 76), font=load_font(18, bold=True))
    d.rounded_rectangle([cx + 42, cy - 122, cx + 272, cy - 98], radius=4, fill=(242, 237, 224))
    d.text((cx + 48, cy - 119), "PTO. LA CRUZ / LECHERÍA", fill=(62, 68, 76), font=load_font(15, bold=True))
    d.text((cx - 430, cy + 135), "PÍRITU / CLARINES", fill=(82, 86, 92), font=load_font(17, bold=True))
    d.text((cx + 310, cy - 305), "PARQUE MOCHIMA", fill=(54, 102, 132), font=load_font(17, bold=True))
    d.text((cx - 290, cy + 455), "ANACO / EL TIGRE  →", fill=(82, 86, 92), font=load_font(17, bold=True))

    # Anillos de alcance: CTR 10 NM, 20 NM, MSA 25 NM, TMA 35 NM
    for nm, col, dash, w, lbl in [
        (10, (196, 36, 42), 14, 3, "CTR 10 NM (SFC–2500')"),
        (20, (54, 108, 152), 10, 2, "20 NM"),
        (25, (168, 86, 22), 16, 2, "MSA 25 NM"),
        (35, (18, 68, 138), 22, 4, "TMA BARCELONA 35 NM (FL195)"),
    ]:
        r = nm * nm_px
        pts = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in range(0, 360, 4)]
        _draw_dashed_poly(d, pts, col, width=w, dash=dash, gap=8, closed=True)
        lx_t = cx - 140 if nm == 35 else cx + 10
        ly_t = cy - r - 22 if nm == 35 else cy - r + 8
        tw = len(lbl) * 9 + 12
        d.rounded_rectangle([lx_t - 4, ly_t - 2, lx_t + tw, ly_t + 20], radius=3, fill=(248, 246, 240) if nm != 35 else (202, 224, 240))
        d.text((lx_t, ly_t), lbl, fill=col, font=load_font(16 if nm == 35 else 15, bold=True, mono=True))

    # Rosa magnética VOR/DME BCN
    rr = 28 * nm_px
    d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(24, 72, 128), width=2)
    for deg in range(0, 360, 10):
        tlen = 18 if deg % 30 == 0 else 8
        p0 = _rot_pt(cx, cy, 0, rr, deg)
        p1 = _rot_pt(cx, cy, 0, rr - tlen, deg)
        d.line([p0, p1], fill=(24, 72, 128), width=2 if deg % 30 == 0 else 1)
        if deg % 30 == 0:
            lp = _rot_pt(cx, cy, 0, rr + 24, deg)
            d.text((lp[0] - 16, lp[1] - 9), f"{deg:03d}", fill=(20, 58, 106), font=load_font(16, bold=True, mono=True))

    # Radiales y aerovías convergentes
    radials = [
        (15, "R-015  → PMV (UG449)"),
        (72, "R-072  → CUM (UW3)"),
        (125, "R-125  → MTN (UB689)"),
        (143, "R-143  FRUSTRADA 15"),
        (185, "R-185  → CBL (UA552)"),
        (240, "R-240  SALIDA SUR"),
        (295, "R-295  → MIQ (UA550)"),
        (323, "R-323  FINAL ILS 15"),
    ]
    for deg, lbl in radials:
        pa = _rot_pt(cx, cy, 0, 35 * nm_px, deg)
        is_app = deg in (323, 143)
        d.line([(cx, cy), pa], fill=(196, 36, 42) if is_app else (32, 92, 148), width=4 if is_app else 2)
        dist_lbl = 36.2 if deg == 143 else 31.5
        lp = _rot_pt(cx, cy, 0, dist_lbl * nm_px, deg)
        ox = -215 if deg in (240, 295, 323) else -80 if deg == 143 else 10
        d.rounded_rectangle([lp[0] + ox - 4, lp[1] - 12, lp[0] + ox + len(lbl) * 9 + 8, lp[1] + 12], radius=4, fill=(255, 253, 246), outline=(196, 36, 42) if is_app else (32, 92, 148), width=2 if is_app else 1)
        d.text((lp[0] + ox, lp[1] - 9), lbl, fill=(168, 24, 30) if is_app else (20, 62, 108), font=load_font(15, bold=True, mono=True))

    # Cono ILS RWY 15 (IBCN 109.90)
    p_end = _rot_pt(cx, cy, 0, 14 * nm_px, 322.6)
    p_l = _rot_pt(cx, cy, -18, 13.5 * nm_px, 322.6)
    p_r = _rot_pt(cx, cy, 18, 13.5 * nm_px, 322.6)
    d.polygon([(cx, cy), p_l, p_r], fill=(242, 198, 200), outline=(196, 36, 42))
    d.line([(cx, cy), p_end], fill=(182, 24, 30), width=4)

    # Circuitos de espera (HOLD BCN y HOLD DORSA con etiquetas debajo sin solape)
    def _draw_hold(hx: float, hy: float, lbl: str) -> None:
        d.rounded_rectangle([hx - 54, hy - 22, hx + 54, hy + 22], radius=22, outline=(196, 36, 42), width=4)
        tw = len(lbl) * 9 + 8
        d.rounded_rectangle([hx - tw / 2, hy + 26, hx + tw / 2, hy + 48], radius=3, fill=(252, 249, 240))
        d.text((hx - tw / 2 + 4, hy + 29), lbl, fill=(168, 24, 30), font=load_font(14, bold=True, mono=True))

    _draw_hold(cx - 108, cy + 88, "HOLD BCN 3000'")
    pd = _rot_pt(cx, cy, 0, 18.5 * nm_px, 295)
    _draw_hold(pd[0] - 8, pd[1] - 4, "HOLD DORSA 7000'")

    # Puntos fijos de aproximación STAR/IAC
    fixes = [
        ("BAREIA", 295, 25.0, -78, -22),
        ("DORSA", 295, 18.5, 12, -10),
        ("KIKON", 15, 22.0, 12, -10),
        ("MARNA", 72, 21.0, 12, -12),
        ("PUNTA", 125, 20.5, 12, -10),
        ("PIPEM", 185, 22.5, 12, -10),
        ("D12.4 BCN", 322.6, 12.4, 12, -14),
        ("D6.2 BCN", 322.6, 6.2, 12, -14),
    ]
    for nm, deg, dist_nm, ox, oy in fixes:
        fx, fy = _rot_pt(cx, cy, 0, dist_nm * nm_px, deg)
        _draw_fix_triangle(d, fx, fy, 8, (18, 68, 138))
        d.text((fx + ox, fy + oy), nm, fill=(16, 48, 92), font=load_font(16, bold=True, mono=True))

    # Pistas 15/33 y 02/20 en el centro + símbolo VOR/DME
    d.line([_rot_pt(cx, cy, 0, 32, 322.6), _rot_pt(cx, cy, 0, 32, 142.6)], fill=(18, 22, 28), width=11)
    d.line([_rot_pt(cx, cy, 0, 26, 12.5), _rot_pt(cx, cy, 0, 26, 192.5)], fill=(64, 72, 82), width=7)
    _draw_vor_symbol(d, cx, cy, 13, (196, 28, 36))
    d.rounded_rectangle([cx + 22, cy + 14, cx + 132, cy + 56], radius=4, fill=(252, 249, 240), outline=(196, 28, 36), width=1)
    d.text((cx + 28, cy + 17), "BCN 115.90\nCH 106X", fill=(168, 24, 30), font=load_font(15, bold=True, mono=True))

    # Marco del mapa TMA
    d.rectangle([CX0, CY0, CX1, CY1], outline=(20, 48, 82), width=4)

    # Panel derecho: Tablas operacionales SVBC + MSA 25 NM
    PX0, PX1 = 1508, W - 34
    d.rectangle([PX0, CY0, PX1, CY1], fill=(248, 247, 243), outline=(20, 48, 82), width=3)
    d.rectangle([PX0, CY0, PX1, CY0 + 58], fill=(20, 48, 82))
    d.text((PX0 + 24, CY0 + 14), "DATOS OPERACIONALES SVBC", fill=(255, 255, 255), font=load_font(23, bold=True))

    yy = CY0 + 80
    d.text((PX0 + 24, yy), "FRECUENCIAS VHF / COORDINACIÓN", fill=(196, 28, 36), font=load_font(20, bold=True))
    yy += 38
    freqs = [
        ("APP MAIN", "119.50 MHz"),
        ("APP AUX", "120.40 MHz"),
        ("TWR SVBC", "118.10 MHz"),
        ("GND SVBC", "121.90 MHz"),
        ("ATIS BCN", "127.80 MHz"),
        ("ACC SVMI", "128.50 MHz"),
        ("EMERG.", "121.50 MHz"),
    ]
    for k, v in freqs:
        d.rectangle([PX0 + 22, yy - 4, PX1 - 22, yy + 32], fill=(236, 241, 246) if k.startswith("APP") else (248, 247, 243), outline=(188, 200, 212), width=1)
        d.text((PX0 + 34, yy), f"{k:10s}", fill=(20, 48, 82), font=load_font(20, bold=True, mono=True))
        d.text((PX0 + 240, yy), v, fill=(196, 28, 36) if k == "APP MAIN" else (28, 42, 58), font=load_font(21, bold=True, mono=True))
        yy += 42

    yy += 16
    d.text((PX0 + 24, yy), "AERÓDROMO & PISTAS", fill=(196, 28, 36), font=load_font(20, bold=True))
    yy += 36
    for ln in (
        "OACI / IATA: SVBC / BLA",
        "ELEVACIÓN:   26 FT (8 m)",
        "RWY 15/33:   3000 × 45 m",
        "RWY 02/20:   2500 × 45 m",
        "ILS RWY 15:  109.90 (IBCN)",
        "VOR/DME BCN: 115.90 MHz",
        "ALT. TRANS.: 4500 FT",
        "NIV. TRANS.: FL055",
        "SEPARACIÓN:  5 NM / 1000'",
    ):
        d.text((PX0 + 28, yy), ln, fill=(28, 44, 62), font=load_font(19, bold=True, mono=True))
        yy += 34

    yy += 20
    d.line([(PX0 + 20, yy), (PX1 - 20, yy)], fill=(140, 158, 178), width=2)
    yy += 20
    d.text((PX0 + 132, yy), "MSA 25 NM BCN VOR", fill=(20, 48, 82), font=load_font(22, bold=True))
    mcx, mcy, mr = (PX0 + PX1) // 2, yy + 190, 140
    d.ellipse([mcx - mr, mcy - mr, mcx + mr, mcy + mr], fill=(236, 241, 246), outline=(20, 48, 82), width=4)
    d.line([(mcx - mr, mcy), (mcx + mr, mcy)], fill=(20, 48, 82), width=3)
    d.line([(mcx, mcy - mr), (mcx, mcy + mr)], fill=(20, 48, 82), width=3)
    d.text((mcx - 98, mcy - 68), "2800'", fill=(22, 108, 62), font=load_font(28, bold=True, mono=True))
    d.text((mcx + 18, mcy - 68), "3400'", fill=(22, 108, 62), font=load_font(28, bold=True, mono=True))
    d.text((mcx - 98, mcy + 34), "3200'", fill=(168, 104, 18), font=load_font(28, bold=True, mono=True))
    d.text((mcx + 18, mcy + 34), "6500'", fill=(196, 28, 36), font=load_font(28, bold=True, mono=True))

    # Pie institucional derecho
    d.text((PX0 + 44, CY1 - 54), "USO INSTRUCCIÓN — SIMULADOR APP", fill=(78, 92, 108), font=load_font(18, bold=True))
    d.text((PX0 + 62, CY1 - 28), "INAC | IUAC · NÚCLEO ORIENTE", fill=(20, 48, 82), font=load_font(17, bold=True))

    # Cabecera superior institucional con mini logos reales
    d.rectangle([0, 0, W, 94], fill=(18, 42, 74))
    d.rectangle([0, 90, W, 96], fill=(196, 36, 42))
    d.text((38, 16), "CARTELERA AERONÁUTICA  —  TMA BARCELONA (SVBC)", fill=(250, 252, 255), font=load_font(36, bold=True))
    d.text((38, 60), "ÁREA DE CONTROL TERMINAL  •  CONTROL DE APROXIMACIÓN (APP)  •  AEROPUERTO INT. G/D JOSÉ ANTONIO ANZOÁTEGUI", fill=(166, 206, 238), font=load_font(18, bold=True, mono=True))
    d.rounded_rectangle([W - 332, 12, W - 26, 80], radius=8, fill=(248, 250, 252))
    _paste_logo(img, [OUT_DIR / "logos" / "logo_inac_oficial.png", LOGO_INAC_PATH], 130, 56, (W - 318, 18))
    d.line([(W - 178, 20), (W - 178, 72)], fill=(158, 170, 182), width=2)
    _paste_logo(img, [OUT_DIR / "logos" / "logo_iuac_nobg.png", LOGO_IUAC_PATH], 124, 56, (W - 166, 18))

    save_png(img, "m5_cartelera_tma_barcelona.png")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[generar_texturas_app_m5] Generando texturas en {OUT_DIR} ...")
    gen_porcelanato_gris()
    gen_panel_acustico_perforado()
    gen_plafon_acustico()
    gen_placa_inac_iuac()
    gen_friso_y_senales()
    gen_rack_42u()
    gen_radar_ppi_screens()
    gen_upper_displays()
    gen_vccs_panel()
    gen_wall_tma_70in()
    gen_pizarra_vor()
    gen_instructor_screens()
    gen_mapa_aip_venezuela()
    gen_cartelera_tma_barcelona()
    pngs = sorted(OUT_DIR.glob("*.png"))
    print(f"[DONE] {len(pngs)} texturas PNG generadas (0 WebP, máx. 2048 px).")


if __name__ == "__main__":
    main()
