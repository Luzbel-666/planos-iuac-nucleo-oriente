"""
scripts/preparar_texturas_interior_fachada.py

Genera las texturas PBR 2K (Base Color, Roughness, Bump) y señalética / afiches /
carteleras institucionales calibradas fotogramétricamente a partir del Banco de Fotos
2026 (`Banco de Fotos`) para el modelado interior a puerta cerrada
de `escenas/escena_fachada_360.blend`.

Salida: `escenas/assets/textures/interior_fachada/`
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "interior_fachada"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            r"C:\Windows\Fonts\arialbd.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\calibrib.ttf",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\calibri.ttf",
        ]
    )
    for fp in candidates:
        p = Path(fp)
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _tileable_fbm(res: int, rng: np.random.Generator, octaves: list[tuple[int, float]]) -> np.ndarray:
    """Genera ruido Perlin-like 100% tileable en [0, 1] por upsampling bicúbico periódico."""
    acc = np.zeros((res, res), dtype=np.float32)
    w_sum = 0.0
    for grid, weight in octaves:
        base = rng.random((grid, grid), dtype=np.float32)
        # Padding periódico antes de interpolar para costura perfecta
        padded = np.pad(base, 1, mode="wrap")
        img = Image.fromarray((padded * 255.0).astype(np.uint8), mode="L")
        scale = res / grid
        up_size = int(round((grid + 2) * scale))
        up = img.resize((up_size, up_size), resample=Image.BICUBIC)
        arr = np.asarray(up, dtype=np.float32) / 255.0
        off = int(round(scale))
        crop = arr[off : off + res, off : off + res]
        if crop.shape != (res, res):
            crop = np.asarray(
                Image.fromarray((crop * 255.0).astype(np.uint8)).resize((res, res), Image.BICUBIC),
                dtype=np.float32,
            ) / 255.0
        acc += crop * weight
        w_sum += weight
    acc /= max(w_sum, 1e-6)
    acc = (acc - acc.min()) / max(acc.max() - acc.min(), 1e-6)
    return acc


def _save_rgb(arr: np.ndarray, filename: str) -> None:
    u8 = np.clip(arr, 0, 255).astype(np.uint8)
    Image.fromarray(u8, mode="RGB").save(OUT_DIR / filename, optimize=False)


def _save_l(arr: np.ndarray, filename: str) -> None:
    u8 = np.clip(arr, 0, 255).astype(np.uint8)
    Image.fromarray(u8, mode="L").save(OUT_DIR / filename, optimize=False)


def _make_terrazzo_set(
    prefix: str,
    res: int,
    tiles: int,
    base_rgb: tuple[float, float, float],
    grout_rgb: tuple[float, float, float],
    chip_palette: list[tuple[float, float, float]],
    grout_px: int,
    chip_count: int,
    rough_base: float,
    rough_grout: float,
    seed: int,
    tile_var: float = 7.0,
) -> None:
    rng = np.random.default_rng(seed)
    n1 = _tileable_fbm(res, rng, [(4, 0.45), (12, 0.30), (32, 0.15), (96, 0.10)])
    n2 = _tileable_fbm(res, rng, [(8, 0.5), (24, 0.3), (72, 0.2)])

    col = np.zeros((res, res, 3), dtype=np.float32)
    for c in range(3):
        col[:, :, c] = base_rgb[c] + (n1 - 0.5) * 18.0 + (n2 - 0.5) * 10.0

    # Variación sutil tonal por baldosa
    step = res // tiles
    for ty in range(tiles):
        for tx in range(tiles):
            dv = rng.uniform(-tile_var, tile_var)
            y0, y1 = ty * step, (ty + 1) * step if ty < tiles - 1 else res
            x0, x1 = tx * step, (tx + 1) * step if tx < tiles - 1 else res
            col[y0:y1, x0:x1, :] += dv

    # Grano / chips de terrazo (dibujados con wrap periódico)
    chip_img = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(chip_img)
    bump_chips = np.zeros((res, res), dtype=np.float32)
    bump_img = Image.fromarray((bump_chips * 255).astype(np.uint8), mode="L")
    bdraw = ImageDraw.Draw(bump_img)

    n_pal = len(chip_palette)
    for _ in range(chip_count):
        cx = int(rng.integers(0, res))
        cy = int(rng.integers(0, res))
        r_min = int(rng.integers(1, 3))
        r_max = int(rng.integers(r_min + 1, 7 if res >= 1536 else 5))
        n_pts = int(rng.integers(4, 7))
        ang0 = rng.uniform(0, 2 * math.pi)
        pts = []
        for k in range(n_pts):
            a = ang0 + 2 * math.pi * k / n_pts + rng.uniform(-0.35, 0.35)
            rad = rng.uniform(r_min, r_max)
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
        pcol = chip_palette[int(rng.integers(0, n_pal))]
        jitter = rng.uniform(-10.0, 10.0)
        rgb = tuple(int(np.clip(ch + jitter, 0, 255)) for ch in pcol)
        bval = int(rng.integers(118, 148))
        # Wrap en bordes si se acerca a 0 o res
        offsets = [(0, 0)]
        if cx < 10:
            offsets.append((res, 0))
        elif cx > res - 10:
            offsets.append((-res, 0))
        if cy < 10:
            offsets.append((0, res))
        elif cy > res - 10:
            offsets.append((0, -res))
        for ox, oy in offsets:
            shifted = [(x + ox, y + oy) for x, y in pts]
            draw.polygon(shifted, fill=rgb)
            bdraw.polygon(shifted, fill=bval)

    col = np.asarray(chip_img, dtype=np.float32)
    # Suavizado ligero para evitar pixelado duro
    chip_bump = np.asarray(bump_img, dtype=np.float32) / 255.0

    # Micro speckles finos
    speck = rng.normal(0.0, 4.5, (res, res, 1)).astype(np.float32)
    col += speck

    # Juntas de cemento / lechada (omitir si grout_px <= 0 para terrazo monolítico de escalones)
    grout_mask = np.zeros((res, res), dtype=np.float32)
    if grout_px > 0:
        half = max(1, grout_px // 2)
        for t in range(tiles):
            pos = t * step
            for d in range(-half, half + 1):
                idx = (pos + d) % res
                grout_mask[idx, :] = 1.0
                grout_mask[:, idx] = 1.0
        # Sombra ligera en borde de junta
        grout_soft = np.asarray(
            Image.fromarray((grout_mask * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.4)),
            dtype=np.float32,
        ) / 255.0
        for c in range(3):
            col[:, :, c] = col[:, :, c] * (1.0 - grout_mask) + (grout_rgb[c] + (n2 - 0.5) * 14.0) * grout_mask
    else:
        grout_soft = np.zeros((res, res), dtype=np.float32)

    rough = np.full((res, res), rough_base, dtype=np.float32)
    rough += (n1 - 0.5) * 0.14 + (n2 - 0.5) * 0.08
    rough = rough * (1.0 - grout_mask) + (rough_grout + (n2 - 0.5) * 0.08) * grout_mask
    rough = np.clip(rough * 255.0, 0, 255)

    bump = np.full((res, res), 0.56, dtype=np.float32)
    bump += (n2 - 0.5) * 0.08 + (chip_bump - 0.5) * 0.12
    bump -= grout_soft * 0.42
    bump = np.clip(bump * 255.0, 0, 255)

    _save_rgb(col, f"{prefix}_2k.png")
    _save_l(rough, f"{prefix}_rough.png")
    _save_l(bump, f"{prefix}_bump.png")


def _make_ceramic_set(
    prefix: str,
    res: int,
    tiles: int,
    base_rgb: tuple[float, float, float],
    grout_rgb: tuple[float, float, float],
    grout_px: int,
    rough_base: float,
    rough_grout: float,
    seed: int,
    tile_var: float = 5.5,
    wear_amount: float = 0.0,
) -> None:
    rng = np.random.default_rng(seed)
    n1 = _tileable_fbm(res, rng, [(4, 0.45), (10, 0.35), (28, 0.20)])
    n2 = _tileable_fbm(res, rng, [(16, 0.5), (48, 0.3), (112, 0.2)])

    col = np.zeros((res, res, 3), dtype=np.float32)
    for c in range(3):
        col[:, :, c] = base_rgb[c] + (n1 - 0.5) * 14.0 + (n2 - 0.5) * 8.0

    step = res // tiles
    for ty in range(tiles):
        for tx in range(tiles):
            dv = rng.uniform(-tile_var, tile_var)
            warm = rng.uniform(-2.5, 2.5)
            y0, y1 = ty * step, (ty + 1) * step if ty < tiles - 1 else res
            x0, x1 = tx * step, (tx + 1) * step if tx < tiles - 1 else res
            col[y0:y1, x0:x1, 0] += dv + warm
            col[y0:y1, x0:x1, 1] += dv
            col[y0:y1, x0:x1, 2] += dv - warm * 0.8

    if wear_amount > 0.0:
        wear = np.clip((n1 - 0.56) * 2.4, 0.0, 1.0) * wear_amount
        col[:, :, 0] -= wear * 28.0
        col[:, :, 1] -= wear * 30.0
        col[:, :, 2] -= wear * 34.0

    grout_mask = np.zeros((res, res), dtype=np.float32)
    half = max(1, grout_px // 2)
    for t in range(tiles):
        pos = t * step
        for d in range(-half, half + 1):
            idx = (pos + d) % res
            grout_mask[idx, :] = 1.0
            grout_mask[:, idx] = 1.0
    grout_soft = np.asarray(
        Image.fromarray((grout_mask * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.0)),
        dtype=np.float32,
    ) / 255.0

    for c in range(3):
        col[:, :, c] = col[:, :, c] * (1.0 - grout_mask) + (grout_rgb[c] + (n2 - 0.5) * 12.0) * grout_mask

    rough = np.full((res, res), rough_base, dtype=np.float32) + (n1 - 0.5) * 0.12 + wear_amount * (n1 - 0.4) * 0.18
    rough = rough * (1.0 - grout_mask) + rough_grout * grout_mask
    bump = np.full((res, res), 0.58, dtype=np.float32) + (n2 - 0.5) * 0.05 - grout_soft * 0.46

    _save_rgb(col, f"{prefix}_2k.png")
    _save_l(np.clip(rough * 255.0, 0, 255), f"{prefix}_rough.png")
    _save_l(np.clip(bump * 255.0, 0, 255), f"{prefix}_bump.png")


def make_cork_app(res: int = 2048) -> None:
    rng = np.random.default_rng(104)
    n_lo = _tileable_fbm(res, rng, [(6, 0.45), (18, 0.35), (54, 0.20)])
    n_hi = _tileable_fbm(res, rng, [(64, 0.45), (128, 0.35), (256, 0.20)])
    fine = rng.normal(0.0, 1.0, (res, res)).astype(np.float32)
    fine_s = np.asarray(
        Image.fromarray(np.clip(128 + fine * 35, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)),
        dtype=np.float32,
    ) / 255.0

    # Color calibrado VID02_00m57s06/00m59s17/01m01s28: corcho marrón acústico cálido con poros y gránulos claros
    col = np.zeros((res, res, 3), dtype=np.float32)
    col[:, :, 0] = 148.0 + (n_lo - 0.5) * 36.0 + (n_hi - 0.5) * 28.0 + (fine_s - 0.5) * 22.0
    col[:, :, 1] = 114.0 + (n_lo - 0.5) * 28.0 + (n_hi - 0.5) * 22.0 + (fine_s - 0.5) * 16.0
    col[:, :, 2] = 90.0 + (n_lo - 0.5) * 22.0 + (n_hi - 0.5) * 16.0 + (fine_s - 0.5) * 12.0

    # Poros oscuros y gránulos claros de corcho natural
    pores = (n_hi * 0.65 + fine_s * 0.35) < 0.34
    col[pores] *= 0.48
    bright = (n_hi * 0.55 + fine_s * 0.45) > 0.72
    col[bright, 0] += 38.0
    col[bright, 1] += 30.0
    col[bright, 2] += 22.0

    # Juntas sutiles de paneles acústicos 2x2
    step = res // 2
    for pos in (0, step):
        for d in range(-2, 3):
            idx = (pos + d) % res
            col[idx, :, :] *= 0.62
            col[:, idx, :] *= 0.62

    bump = 0.52 + (n_hi - 0.5) * 0.35 + (fine_s - 0.5) * 0.25
    bump[pores] -= 0.30
    bump[bright] += 0.14
    for pos in (0, step):
        for d in range(-2, 3):
            idx = (pos + d) % res
            bump[idx, :] = 0.12
            bump[:, idx] = 0.12

    _save_rgb(col, "corcho_app_2k.png")
    _save_l(np.clip(bump * 255.0, 0, 255), "corcho_app_bump.png")


def make_marble_door(res: int = 2048) -> None:
    rng = np.random.default_rng(205)
    n1 = _tileable_fbm(res, rng, [(4, 0.5), (12, 0.3), (36, 0.2)])
    n2 = _tileable_fbm(res, rng, [(8, 0.45), (24, 0.35), (80, 0.20)])
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32) / res
    vein = np.abs(np.sin((xx * 3.8 + yy * 1.9 + n1 * 2.2) * math.pi))
    vein = np.power(1.0 - vein, 5.0)
    vein2 = np.abs(np.sin((xx * 7.0 - yy * 3.0 + n2 * 1.8) * math.pi))
    vein2 = np.power(1.0 - vein2, 7.0)

    col = np.zeros((res, res, 3), dtype=np.float32)
    col[:, :, 0] = 228.0 + (n1 - 0.5) * 18.0 - vein * 72.0 - vein2 * 40.0
    col[:, :, 1] = 227.0 + (n1 - 0.5) * 18.0 - vein * 70.0 - vein2 * 38.0
    col[:, :, 2] = 224.0 + (n1 - 0.5) * 16.0 - vein * 65.0 - vein2 * 34.0
    _save_rgb(col, "puerta_marmol_pa_2k.png")


def make_peeling_plaster(res: int = 2048) -> None:
    rng = np.random.default_rng(306)
    n_lo = _tileable_fbm(res, rng, [(4, 0.45), (10, 0.35), (28, 0.20)])
    n_hi = _tileable_fbm(res, rng, [(20, 0.45), (56, 0.35), (128, 0.20)])
    # Estuco blanco descascarado sobre base terracota/ocre rojiza (fiel a VID02_00m57s06)
    col = np.zeros((res, res, 3), dtype=np.float32)
    col[:, :, 0] = 218.0 + (n_lo - 0.5) * 20.0 + (n_hi - 0.5) * 14.0
    col[:, :, 1] = 214.0 + (n_lo - 0.5) * 20.0 + (n_hi - 0.5) * 14.0
    col[:, :, 2] = 204.0 + (n_lo - 0.5) * 18.0 + (n_hi - 0.5) * 12.0

    # Capa ocre/arena expuesta alrededor de las escamas
    ochre = (n_lo * 0.72 + n_hi * 0.28) > 0.50
    col[ochre, 0] = 178.0 + (n_hi[ochre] - 0.5) * 28.0
    col[ochre, 1] = 136.0 + (n_hi[ochre] - 0.5) * 24.0
    col[ochre, 2] = 96.0 + (n_hi[ochre] - 0.5) * 18.0

    # Base terracota/rojo ladrillo en las zonas más descascaradas
    peel = (n_lo * 0.72 + n_hi * 0.28) > 0.57
    col[peel, 0] = 148.0 + (n_hi[peel] - 0.5) * 32.0
    col[peel, 1] = 74.0 + (n_hi[peel] - 0.5) * 24.0
    col[peel, 2] = 48.0 + (n_hi[peel] - 0.5) * 18.0

    # Manchas de humedad y gris verdoso en zonas superiores/bordes
    stain = np.clip((0.40 - n_lo) * 2.4, 0.0, 1.0)
    col[:, :, 0] -= stain * 48.0
    col[:, :, 1] -= stain * 44.0
    col[:, :, 2] -= stain * 46.0
    _save_rgb(col, "yeso_descascarado_app_2k.png")


def make_gnb_shields_2k() -> None:
    """Cuadrícula 2×2 de 4 escudos GNB Destacamento 521 sobre fondo vinotinto #6B1A26 + barra verde #1B7D3A."""
    W, H = 2048, 1024
    img = Image.new("RGB", (W, H), (107, 26, 38))
    d = ImageDraw.Draw(img)

    # Gradiente radial suave dentro de cada panel para realismo fotográfico
    arr = np.asarray(img, dtype=np.float32)
    for gy in range(2):
        for gx in range(2):
            y0, y1 = gy * 512, (gy + 1) * 512
            x0, x1 = gx * 1024, (gx + 1) * 1024
            yy, xx = np.mgrid[0:512, 0:1024].astype(np.float32)
            dist = np.sqrt(((xx - 512.0) / 512.0) ** 2 + ((yy - 230.0) / 300.0) ** 2)
            glow = np.clip(1.0 - dist * 0.45, 0.55, 1.12)
            arr[y0:y1, x0:x1, 0] *= glow
            arr[y0:y1, x0:x1, 1] *= glow * 0.96
            arr[y0:y1, x0:x1, 2] *= glow * 0.96
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    d = ImageDraw.Draw(img)

    # Barra verde inferior en la fila de abajo con texto amarillo GNB (fiel a VID04)
    for gx in range(2):
        x0 = gx * 1024
        d.rectangle([x0 + 18, 926, x0 + 1006, 996], fill=(27, 125, 58))
        # Recorte central vinotinto bajo texto GNB
        d.rectangle([x0 + 365, 922, x0 + 659, 1002], fill=(107, 26, 38))
        f_gnb = _load_font(84, bold=True)
        d.text((x0 + 512, 962), "GNB", fill=(238, 214, 52), font=f_gnb, anchor="mm")

    # 1. Arriba-Izq: Escudo Nacional de Venezuela (estilizado nítido)
    cx, cy = 512, 245
    d.arc([cx - 190, cy - 170, cx + 190, cy + 170], 115, 250, fill=(52, 130, 56), width=26)
    d.arc([cx - 190, cy - 170, cx + 190, cy + 170], -70, 65, fill=(214, 178, 52), width=26)
    d.polygon(
        [(cx - 125, cy - 120), (cx + 125, cy - 120), (cx + 125, cy + 35), (cx, cy + 148), (cx - 125, cy + 35)],
        fill=(228, 224, 212),
        outline=(210, 175, 55),
        width=10,
    )
    d.rectangle([cx - 115, cy - 110, cx, cy - 2], fill=(178, 34, 42))
    d.rectangle([cx, cy - 110, cx + 115, cy - 2], fill=(232, 194, 46))
    d.polygon([(cx - 115, cy + 2), (cx + 115, cy + 2), (cx + 115, cy + 34), (cx, cy + 136), (cx - 115, cy + 34)], fill=(28, 66, 148))
    d.ellipse([cx - 48, cy + 24, cx + 48, cy + 88], fill=(242, 242, 240))
    d.ellipse([cx - 110, cy - 148, cx - 22, cy - 102], fill=(218, 178, 52))
    d.ellipse([cx + 22, cy - 148, cx + 110, cy - 102], fill=(218, 178, 52))
    # Cinta tricolor inferior
    d.rectangle([cx - 150, cy + 148, cx + 150, cy + 162], fill=(232, 194, 46))
    d.rectangle([cx - 150, cy + 162, cx + 150, cy + 176], fill=(28, 66, 148))
    d.rectangle([cx - 150, cy + 176, cx + 150, cy + 190], fill=(178, 34, 42))

    # 2. Arriba-Der: Escudo heráldico GNB con corona dorada y fusiles cruzados
    cx, cy = 1536, 260
    # Corona dorada
    d.polygon(
        [(cx - 95, cy - 118), (cx - 112, cy - 178), (cx - 45, cy - 145), (cx, cy - 188),
         (cx + 45, cy - 145), (cx + 112, cy - 178), (cx + 95, cy - 118)],
        fill=(226, 186, 62),
        outline=(118, 86, 22),
        width=6,
    )
    d.polygon(
        [(cx - 118, cy - 106), (cx + 118, cy - 106), (cx + 118, cy + 38), (cx, cy + 146), (cx - 118, cy + 38)],
        fill=(128, 34, 38),
        outline=(226, 186, 62),
        width=12,
    )
    # Fusiles / espadas cruzadas
    d.line([cx - 72, cy - 60, cx + 72, cy + 68], fill=(238, 226, 182), width=12)
    d.line([cx + 72, cy - 60, cx - 72, cy + 68], fill=(238, 226, 182), width=12)
    d.ellipse([cx - 26, cy - 26, cx + 26, cy + 26], fill=(226, 186, 62))
    # Cinta dorada inferior
    d.polygon([(cx - 165, cy + 128), (cx + 165, cy + 128), (cx + 140, cy + 168), (cx - 140, cy + 168)], fill=(226, 186, 62))
    d.text((cx, cy + 148), "GUARDIA NACIONAL", fill=(86, 22, 26), font=_load_font(22, bold=True), anchor="mm")

    # 3. Abajo-Izq: Sol Radiante Comando de Zona / GNB
    cx, cy = 512, 720
    rays = []
    for k in range(32):
        a = 2 * math.pi * k / 32.0
        r = 178 if k % 2 == 0 else 108
        rays.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon(rays, fill=(228, 192, 66), outline=(128, 92, 24), width=4)
    d.ellipse([cx - 86, cy - 86, cx + 86, cy + 86], fill=(107, 26, 38), outline=(228, 192, 66), width=10)
    d.ellipse([cx - 60, cy - 60, cx + 60, cy + 60], fill=(28, 66, 148), outline=(235, 235, 235), width=6)
    d.ellipse([cx - 32, cy - 32, cx + 32, cy + 32], fill=(226, 186, 62))
    d.polygon([(cx - 24, cy + 12), (cx, cy - 26), (cx + 24, cy + 12)], fill=(178, 34, 42))

    # 4. Abajo-Der: Estrella Roja / Emblema Destacamento 521
    cx, cy = 1536, 720
    star = []
    for k in range(10):
        a = -math.pi / 2 + 2 * math.pi * k / 10.0
        r = 176 if k % 2 == 0 else 76
        star.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon(star, fill=(148, 22, 34), outline=(236, 206, 86), width=8)
    d.ellipse([cx - 78, cy - 78, cx + 78, cy + 78], fill=(28, 98, 138), outline=(236, 206, 86), width=8)
    # Silueta paisaje costero/pista dentro del círculo
    d.pieslice([cx - 72, cy - 72, cx + 72, cy + 72], 0, 180, fill=(46, 136, 68))
    d.polygon([(cx - 62, cy + 6), (cx - 12, cy - 34), (cx + 26, cy + 6)], fill=(168, 142, 92))
    d.rectangle([cx - 146, cy + 76, cx + 146, cy + 116], fill=(168, 28, 38), outline=(236, 206, 86), width=4)
    d.text((cx, cy + 96), "DESTACAMENTO 521", fill=(246, 232, 168), font=_load_font(26, bold=True), anchor="mm")

    # Marcos divisorios blancos y filete interior gris aluminio
    d.rectangle([0, 0, W - 1, H - 1], outline=(228, 230, 234), width=22)
    d.rectangle([1008, 0, 1040, H - 1], fill=(228, 230, 234))
    d.rectangle([0, 496, W - 1, 528], fill=(228, 230, 234))
    d.rectangle([1021, 0, 1027, H - 1], fill=(145, 150, 158))
    d.rectangle([0, 509, W - 1, 515], fill=(145, 150, 158))

    img.save(OUT_DIR / "gnb_escudos_destacamento_521_2k.png", optimize=False)


def make_afiche_iuac_pasillo12() -> None:
    """Afiche vertical tricolor IUAC visto en VID02 Pasillo 12 (amarillo/azul/rojo)."""
    W, H = 1024, 1536
    img = Image.new("RGB", (W, H), (240, 240, 240))
    d = ImageDraw.Draw(img)

    # Franjas tricolor verticales
    d.rectangle([0, 0, W, 505], fill=(242, 206, 46))
    d.rectangle([0, 505, W, 1030], fill=(22, 74, 158))
    d.rectangle([0, 1030, W, H], fill=(192, 34, 42))

    # Brillo diagonal suave
    d.polygon([(0, 0), (W, 0), (W, 180), (0, 320)], fill=(250, 220, 74))

    # Franja amarilla: IUAC + subtítulo
    d.text((W // 2, 210), "IUAC", fill=(20, 48, 102), font=_load_font(220, bold=True), anchor="mm")
    d.text((W // 2, 365), "INSTITUTO UNIVERSITARIO", fill=(24, 52, 104), font=_load_font(44, bold=True), anchor="mm")
    d.text((W // 2, 422), "DE AERONÁUTICA CIVIL", fill=(24, 52, 104), font=_load_font(44, bold=True), anchor="mm")

    # Franja azul: silueta de avión blanco estilizado + carreras IMA / IC / CTA
    cx, cy = W // 2, 680
    d.ellipse([cx - 210, cy - 125, cx + 210, cy + 125], outline=(255, 255, 255), width=8)
    plane = [
        (cx - 175, cy + 12), (cx - 42, cy - 18), (cx - 8, cy - 125), (cx + 22, cy - 125),
        (cx + 12, cy - 18), (cx + 148, cy - 8), (cx + 188, cy - 42), (cx + 206, cy - 42),
        (cx + 182, cy + 6), (cx + 206, cy + 36), (cx + 188, cy + 36), (cx + 148, cy + 18),
        (cx + 12, cy + 28), (cx + 22, cy + 125), (cx - 8, cy + 125), (cx - 42, cy + 28),
        (cx - 175, cy + 22),
    ]
    d.polygon(plane, fill=(246, 248, 252))
    d.text((W // 2, 915), "IMA   •   IC   •   CTA", fill=(252, 232, 92), font=_load_font(62, bold=True), anchor="mm")

    # Franja roja: arco estrellas blancas + Núcleo Oriente
    for k in range(8):
        ang = math.radians(-155 + k * (130.0 / 7.0))
        sx = W // 2 + 300 * math.cos(ang)
        sy = 1235 + 135 * math.sin(ang)
        d.ellipse([sx - 12, sy - 12, sx + 12, sy + 12], fill=(250, 248, 244))
    d.text((W // 2, 1250), "NÚCLEO ORIENTE", fill=(250, 248, 244), font=_load_font(68, bold=True), anchor="mm")
    d.text((W // 2, 1345), "FORMANDO EXCELENCIA AERONÁUTICA", fill=(246, 224, 180), font=_load_font(34, bold=True), anchor="mm")

    d.rectangle([0, 0, W - 1, H - 1], outline=(232, 234, 238), width=18)
    img.save(OUT_DIR / "afiche_iuac_pasillo12_2k.png", optimize=False)


def make_cartelera_informativa_iuac() -> None:
    W, H = 1024, 1024
    img = Image.new("RGB", (W, H), (242, 240, 235))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W - 1, H - 1], outline=(188, 192, 198), width=20)
    d.rectangle([38, 38, W - 38, 148], fill=(242, 242, 240), outline=(140, 148, 158), width=3)
    d.text((W // 2 - 48, 93), "CARTELERA INFORMATIVA", fill=(32, 42, 62), font=_load_font(46, bold=True), anchor="mm")
    d.rectangle([W - 180, 56, W - 58, 130], fill=(22, 62, 138))
    d.text((W - 119, 93), "IUAC", fill=(248, 212, 52), font=_load_font(36, bold=True), anchor="mm")

    # Hojas / avisos clavados
    rng = np.random.default_rng(701)
    sheets = [
        (72, 190, 340, 510, (252, 252, 250), "HORARIOS"),
        (372, 196, 650, 495, (246, 248, 252), "AVISO"),
        (686, 188, 950, 520, (252, 249, 232), "CRONOGRAMA"),
        (82, 558, 380, 915, (250, 250, 248), "COMUNICADO"),
        (415, 540, 680, 880, (244, 246, 248), "NORMATIVA"),
        (714, 565, 945, 910, (252, 246, 246), "SEGURIDAD"),
    ]
    for x0, y0, x1, y1, bg, title in sheets:
        d.rectangle([x0 + 6, y0 + 6, x1 + 6, y1 + 6], fill=(210, 210, 206))
        d.rectangle([x0, y0, x1, y1], fill=bg, outline=(190, 192, 195), width=2)
        d.rectangle([x0 + 18, y0 + 18, x1 - 18, y0 + 54], fill=(28, 72, 142) if title != "SEGURIDAD" else (168, 38, 42))
        d.text(((x0 + x1) // 2, y0 + 36), title, fill=(250, 250, 250), font=_load_font(22, bold=True), anchor="mm")
        for ly in range(y0 + 78, y1 - 24, 22):
            lw = int(rng.integers(int((x1 - x0) * 0.45), int((x1 - x0) * 0.80)))
            d.rectangle([x0 + 22, ly, x0 + 22 + lw, ly + 8], fill=(120, 126, 134))
        # Chincheta
        d.ellipse([(x0 + x1) // 2 - 7, y0 + 4, (x0 + x1) // 2 + 7, y0 + 18], fill=(195, 42, 46))

    img.save(OUT_DIR / "cartelera_informativa_iuac_2k.png", optimize=False)


def make_cartelera_inac_nucleo_oriente() -> None:
    W, H = 1024, 1280
    img = Image.new("RGB", (W, H), (242, 242, 240))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W - 1, H - 1], outline=(196, 200, 204), width=24)
    d.text((W // 2, 118), "CARTELERA INFORMATIVA", fill=(42, 48, 58), font=_load_font(48, bold=True), anchor="mm")
    d.rectangle([110, 165, W - 110, 173], fill=(24, 72, 152))

    # Emblema grande central estilo "INAC"
    d.polygon([(200, 740), (350, 390), (520, 390), (410, 740)], fill=(190, 194, 200))
    d.polygon([(350, 760), (540, 420), (830, 340), (560, 560)], fill=(146, 52, 60))
    d.text((W // 2 + 30, 625), "INAC", fill=(104, 108, 114), font=_load_font(200, bold=True), anchor="mm")
    d.text((W // 2, 835), "INSTITUTO NACIONAL DE AERONÁUTICA CIVIL", fill=(68, 72, 80), font=_load_font(28, bold=True), anchor="mm")

    d.rectangle([120, 960, W - 120, 1080], fill=(24, 72, 152))
    d.text((W // 2, 1020), "NÚCLEO ORIENTE", fill=(246, 248, 252), font=_load_font(62, bold=True), anchor="mm")
    d.text((W // 2, 1145), "AEROPUERTO INTERNACIONAL G/D JOSÉ ANTONIO ANZOÁTEGUI", fill=(80, 86, 94), font=_load_font(22, bold=True), anchor="mm")
    img.save(OUT_DIR / "cartelera_inac_nucleo_oriente_2k.png", optimize=False)


def make_aviso_bano_pa() -> None:
    """Cartel institucional sobrio para puerta BAÑO (sin decoración navideña)."""
    W, H = 512, 640
    img = Image.new("RGB", (W, H), (242, 244, 246))
    d = ImageDraw.Draw(img)
    d.rectangle([16, 16, W - 16, H - 16], outline=(34, 68, 128), width=10)
    d.rectangle([28, 28, W - 28, 148], fill=(34, 68, 128))
    d.text((W // 2, 88), "BAÑO", fill=(250, 250, 250), font=_load_font(74, bold=True), anchor="mm")
    # Pictogramas sencillos
    for cx, skirt in ((170, False), (342, True)):
        d.ellipse([cx - 26, 210, cx + 26, 262], fill=(42, 52, 68))
        if skirt:
            d.polygon([(cx, 272), (cx - 46, 396), (cx + 46, 396)], fill=(42, 52, 68))
        else:
            d.rectangle([cx - 34, 274, cx + 34, 392], fill=(42, 52, 68))
        d.rectangle([cx - 26, 392, cx - 6, 466], fill=(42, 52, 68))
        d.rectangle([cx + 6, 392, cx + 26, 466], fill=(42, 52, 68))
    d.rectangle([254, 206, 258, 466], fill=(140, 148, 160))
    d.rectangle([58, 512, W - 58, 586], fill=(226, 232, 240))
    d.text((W // 2, 549), "USO DEL PERSONAL · IUAC", fill=(36, 48, 70), font=_load_font(26, bold=True), anchor="mm")
    img.save(OUT_DIR / "aviso_puerta_bano_pa.png", optimize=False)


def make_aviso_limpieza_inac() -> None:
    W, H = 512, 640
    img = Image.new("RGB", (W, H), (244, 245, 246))
    d = ImageDraw.Draw(img)
    d.rectangle([18, 18, W - 18, H - 18], outline=(28, 72, 142), width=10)
    d.rectangle([28, 28, W - 28, 128], fill=(28, 72, 142))
    d.text((W // 2, 78), "AVISO · INAC", fill=(248, 248, 248), font=_load_font(48, bold=True), anchor="mm")
    d.text((W // 2, 225), "MANTENGA", fill=(34, 42, 58), font=_load_font(54, bold=True), anchor="mm")
    d.text((W // 2, 295), "ESTA ÁREA", fill=(34, 42, 58), font=_load_font(54, bold=True), anchor="mm")
    d.text((W // 2, 365), "LIMPIA", fill=(182, 38, 42), font=_load_font(62, bold=True), anchor="mm")
    d.rectangle([76, 430, W - 76, 438], fill=(28, 72, 142))
    d.text((W // 2, 495), "GRACIAS POR SU", fill=(54, 62, 74), font=_load_font(32, bold=True), anchor="mm")
    d.text((W // 2, 540), "COLABORACIÓN", fill=(54, 62, 74), font=_load_font(32, bold=True), anchor="mm")
    img.save(OUT_DIR / "aviso_limpieza_inac.png", optimize=False)


def main() -> None:
    print(f"[TEXTURAS] Generando set PBR interior 2K en {OUT_DIR}...")

    # 1. Terrazo PB gris moteado (P01): 2x2 losas en 1.70 m -> 0.85 m/losa
    _make_terrazzo_set(
        prefix="terrazzo_pb_gris",
        res=2048,
        tiles=2,
        base_rgb=(132, 144, 158),
        grout_rgb=(74, 80, 88),
        chip_palette=[(92, 98, 108), (168, 174, 182), (62, 68, 76), (192, 196, 200), (112, 118, 126)],
        grout_px=6,
        chip_count=26000,
        rough_base=0.34,
        rough_grout=0.82,
        seed=11,
        tile_var=7.5,
    )

    # 2. Terrazo PA crema/beige cálido (P22): 3x3 losas en 1.80 m -> 0.60 m/losa
    _make_terrazzo_set(
        prefix="terrazzo_pa_crema",
        res=2048,
        tiles=3,
        base_rgb=(176, 160, 122),
        grout_rgb=(104, 92, 68),
        chip_palette=[(142, 124, 92), (206, 194, 158), (112, 96, 68), (222, 212, 182), (164, 146, 112)],
        grout_px=6,
        chip_count=30000,
        rough_base=0.28,
        rough_grout=0.80,
        seed=22,
        tile_var=8.0,
    )

    # 2b. Terrazo granito claro monolítico para escalones (P07, P16, P18): sin juntas oscuras
    _make_terrazzo_set(
        prefix="terrazzo_escalera_claro",
        res=2048,
        tiles=1,
        base_rgb=(202, 198, 184),
        grout_rgb=(202, 198, 184),
        chip_palette=[(220, 216, 204), (142, 141, 134), (178, 169, 148), (85, 85, 80), (164, 161, 150), (116, 114, 108)],
        grout_px=0,
        chip_count=52000,
        rough_base=0.52,
        rough_grout=0.52,
        seed=27,
        tile_var=0.0,
    )

    # 3. Cerámica Piso 2 ocre/beige desgastada (VID02 Pasillo/Baño P2): 4x4 losas en 1.20 m -> 0.30 m/losa
    _make_ceramic_set(
        prefix="ceramica_p2_ocre",
        res=2048,
        tiles=4,
        base_rgb=(172, 150, 108),
        grout_rgb=(88, 76, 56),
        grout_px=8,
        rough_base=0.44,
        rough_grout=0.88,
        seed=33,
        tile_var=9.0,
        wear_amount=0.55,
    )

    # 4. Cerámica Sala APP blanca marfil brillante (VID02 Sala APP): 4x4 losas en 1.60 m -> 0.40 m/losa
    _make_ceramic_set(
        prefix="ceramica_app_blanca",
        res=2048,
        tiles=4,
        base_rgb=(210, 214, 216),
        grout_rgb=(112, 116, 118),
        grout_px=7,
        rough_base=0.24,
        rough_grout=0.84,
        seed=44,
        tile_var=5.0,
        wear_amount=0.20,
    )

    # 5. Corcho acústico, puerta mármol y yeso descascarado
    make_cork_app(2048)
    make_marble_door(2048)
    make_peeling_plaster(2048)

    # 6. Señalética y carteleras
    make_gnb_shields_2k()
    make_afiche_iuac_pasillo12()
    make_cartelera_informativa_iuac()
    make_cartelera_inac_nucleo_oriente()
    make_aviso_bano_pa()
    make_aviso_limpieza_inac()

    pngs = sorted(OUT_DIR.glob("*.png"))
    for p in pngs:
        kb = p.stat().st_size / 1024.0
        assert kb > 5.0, f"Textura sospechosamente pequeña: {p.name} ({kb:.1f} KB)"
    print(f"[OK] {len(pngs)} texturas generadas y verificadas en {OUT_DIR}:")
    for p in pngs:
        print(f"     - {p.name} ({p.stat().st_size / 1024.0:.1f} KB)")


if __name__ == "__main__":
    main()
