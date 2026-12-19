"""
scripts/preparar_texturas_fachada_360.py

Genera las texturas institucionales de alta resolución (4K / 2K) para la
fachada 360° del Terminal de Aviación General (IUAC Núcleo Oriente · SVBC / BLA)
en `escenas/assets/textures/fachada/`:
  1. faldon_baer_frontal_4k.png   (4096 x 608 px)  - Faldón rojo BAER frontal sin barra divisoria
  2. faldon_baer_lateral_4k.png   (4096 x 288 px)  - Faldón lateral BAER (21.06 m x 1.45 m)
  3. letrero_guardia_2k.png       (2048 x 320 px)  - Rótulo caseta GUARDIA
  4. puerta_logos_inac_iuac_2k.png(2048 x 1024 px) - Calcomanías RGBA legibles sobre vidrio oscuro
  5. valla_tricolor_azotea_2k.png (2048 x 512 px)  - Valla tricolor azotea Oeste
  6. fascia_industrial_izq_2k.png (2048 x 320 px)  - Franja gris BAER | CONSTRUYENDO EL SOCIALISMO AEROPORTUARIO
  6. bandera_venezuela_2k.png     (2048 x 1365 px) - Bandera Venezuela con 8 estrellas 5 puntas + Escudo
  7. bandera_inac_2k.png          (2048 x 1365 px) - Bandera oficial INAC nítida sobre tela blanca
  8. fascia_airside_barcelona_4k.png (4096 x 384 px) - Rotulación monumental Airside BARCELONA
  9. placa_simulador_twr_2k.png   (2048 x 820 px)  - Placa IUAC/INAC Simulador Aeródromo Barcelona
 10. senal_evacuacion_pasaje_512.png (512 x 256 px) - Señalización direccional pilar acceso Planta Alta

Uso:
    python "scripts/preparar_texturas_fachada_360.py"
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "fachada"
VISTA_ASSETS = PROJECT_ROOT / "01_Entregables y Finales" / "Vista_3D_RAO" / "assets"
REC_ASSETS = PROJECT_ROOT / "03_Recursos y Scripts" / "Recursos"
FACHADA_PROP = PROJECT_ROOT / "Banco de Fotos" / "1. Fachada de la Entrada del Aeropuerto"

FONT_ARIAL_BD = Path(r"C:\Windows\Fonts\arialbd.ttf")
FONT_ARIAL_NB = Path(r"C:\Windows\Fonts\ARIALNB.TTF")
FONT_ARIAL = Path(r"C:\Windows\Fonts\arial.ttf")


def load_font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    for candidate in (path, FONT_ARIAL_BD, FONT_ARIAL):
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size=size)
    return ImageFont.load_default()


def draw_star(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r_outer: float,
    r_inner: float,
    fill: tuple[int, int, int, int] | tuple[int, int, int],
    rot_deg: float = -90.0,
) -> None:
    pts = []
    for i in range(10):
        ang = math.radians(rot_deg + i * 36.0)
        r = r_outer if i % 2 == 0 else r_inner
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    draw.polygon(pts, fill=fill)


def add_subtle_fabric_weave(img: Image.Image, strength: int = 5) -> Image.Image:
    """Agrega una micro-trama textil discreta para dar realismo a las banderas."""
    w, h = img.size
    overlay = Image.new("RGB", (w, h), (128, 128, 128))
    dr = ImageDraw.Draw(overlay)
    step = 6
    for y in range(0, h, step):
        dr.line([(0, y), (w, y)], fill=(128 + strength, 128 + strength, 128 + strength), width=1)
    for x in range(0, w, step):
        dr.line([(x, 0), (x, h)], fill=(128 - strength, 128 - strength, 128 - strength), width=1)
    # Mezcla sutil sobre la imagen
    base_px = img.load()
    ov_px = overlay.load()
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            r, g, b = base_px[x, y]
            d = ov_px[x, y][0] - 128
            base_px[x, y] = (
                max(0, min(255, r + d)),
                max(0, min(255, g + d)),
                max(0, min(255, b + d)),
            )
    return img


def _load_baer_logo_white(target_h: int) -> Image.Image:
    """Carga el logo oficial BAER convertido a blanco nítido con calado entre los tres trazos del ala delta."""
    logo_path = OUT_DIR / "logo_baer_oficial_rgba.png"
    assert logo_path.exists(), f"Falta logo oficial BAER: {logo_path}"
    raw = Image.open(str(logo_path)).convert("RGBA")
    bbox = raw.getchannel("A").getbbox()
    if bbox:
        raw = raw.crop(bbox)

    rw, rh = raw.size
    px = raw.load()
    blue_mask = Image.new("L", (rw, rh), 0)
    red_mask = Image.new("L", (rw, rh), 0)
    eff_alpha = [[0] * rw for _ in range(rh)]
    bm_px = blue_mask.load()
    rm_px = red_mask.load()
    for yy in range(rh):
        row_a = eff_alpha[yy]
        for xx in range(rw):
            r, g, b, a = px[xx, yy]
            if a == 0:
                continue
            non_white = 255 - min(r, g, b)
            ea = min(a, min(255, int(non_white * 1.6)))
            if ea < 12:
                continue
            row_a[xx] = ea
            if ea > 120:
                if b > r + 35 and b > g + 25 and (xx > int(rw * 0.44) or (xx > int(rw * 0.18) and yy > int(rh * 0.28))):
                    bm_px[xx, yy] = 255
                elif r > g + 45 and r > b + 45:
                    rm_px[xx, yy] = 255

    dil_blue = blue_mask.filter(ImageFilter.MaxFilter(13))
    dil_red = red_mask.filter(ImageFilter.MaxFilter(9))
    db_px = dil_blue.load()
    dr_px = dil_red.load()

    white_logo = Image.new("RGBA", (rw, rh), (252, 252, 252, 0))
    wl_px = white_logo.load()
    for yy in range(rh):
        row_a = eff_alpha[yy]
        for xx in range(rw):
            ea = row_a[xx]
            if ea == 0:
                continue
            in_blue = bm_px[xx, yy] > 0
            in_red = rm_px[xx, yy] > 0
            if (db_px[xx, yy] > 0 and not in_blue) or (dr_px[xx, yy] > 0 and not in_red and not in_blue):
                continue
            wl_px[xx, yy] = (252, 252, 252, ea)

    target_w = max(1, int(round(rw * (target_h / rh))))
    return white_logo.resize((target_w, target_h), Image.Resampling.LANCZOS)


def _load_baer_logo_color(target_h: int) -> Image.Image:
    """Carga el logo oficial BAER a color original recortado sobre fondo transparente."""
    logo_path = OUT_DIR / "logo_baer_oficial_rgba.png"
    assert logo_path.exists(), f"Falta logo oficial BAER: {logo_path}"
    raw = Image.open(str(logo_path)).convert("RGBA")
    bbox = raw.getchannel("A").getbbox()
    if bbox:
        raw = raw.crop(bbox)
    rw, rh = raw.size
    target_w = max(1, int(round(rw * (target_h / rh))))
    return raw.resize((target_w, target_h), Image.Resampling.LANCZOS)


def build_faldon_baer_4k() -> Path:
    """
    Faldón frontal rojo BAER (9.88 m x 1.45 m -> 4096 x 608 px).
    """
    W, H = 4096, 608
    bg_red = (196, 28, 36)  # #C41C24
    white = (252, 252, 252)

    img = Image.new("RGB", (W, H), bg_red)
    draw = ImageDraw.Draw(img)
    draw.rectangle([4, 4, W - 5, H - 5], outline=(162, 20, 26), width=4)

    white_logo = _load_baer_logo_white(target_h=490)
    img.paste(white_logo, (85, (H - white_logo.height) // 2), white_logo)

    # Bloque derecho SIN barra divisoria: 3 líneas ocupando x in [1120 .. 3990]
    cx_r = (1120 + 3990) // 2
    f_l1 = load_font(FONT_ARIAL_BD, 110)
    f_l2 = load_font(FONT_ARIAL_BD, 142)
    f_l3 = load_font(FONT_ARIAL_BD, 86)

    lines = [
        ("AEROPUERTO INTERNACIONAL", f_l1, 130),
        ("G/D. JOSÉ ANTONIO ANZOÁTEGUI", f_l2, 292),
        ("TERMINAL DE AVIACIÓN GENERAL", f_l3, 464),
    ]
    for txt, font, cy in lines:
        bb = draw.textbbox((0, 0), txt, font=font)
        tw = bb[2] - bb[0]
        th = bb[3] - bb[1]
        draw.text((cx_r - tw // 2, cy - th // 2 - bb[1]), txt, fill=white, font=font)

    out_path = OUT_DIR / "faldon_baer_frontal_4k.png"
    img.save(str(out_path), "PNG")
    return out_path


def build_faldon_baer_lateral_4k() -> Path:
    """
    Faldón lateral rojo BAER (21.06 m x 1.45 m -> 4096 x 288 px), fiel a 17_baer_lateral_rotulo_VID05.jpg.
    """
    W, H = 4096, 288
    bg_red = (196, 28, 36)
    white = (252, 252, 252)

    img = Image.new("RGB", (W, H), bg_red)
    draw = ImageDraw.Draw(img)
    draw.rectangle([4, 4, W - 5, H - 5], outline=(162, 20, 26), width=4)
    for x_seam in range(512, W, 512):
        draw.line([(x_seam, 8), (x_seam, H - 8)], fill=(172, 22, 28), width=2)

    white_logo = _load_baer_logo_white(target_h=210)
    img.paste(white_logo, (1040, (H - white_logo.height) // 2), white_logo)

    cx_r = (1480 + 3060) // 2
    f_l1 = load_font(FONT_ARIAL_BD, 54)
    f_l2 = load_font(FONT_ARIAL_BD, 70)
    f_l3 = load_font(FONT_ARIAL_BD, 44)
    for txt, font, cy in (
        ("AEROPUERTO INTERNACIONAL", f_l1, 64),
        ("G/D. JOSÉ ANTONIO ANZOÁTEGUI", f_l2, 144),
        ("TERMINAL DE AVIACIÓN GENERAL", f_l3, 224),
    ):
        bb = draw.textbbox((0, 0), txt, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        draw.text((cx_r - tw // 2, cy - th // 2 - bb[1]), txt, fill=white, font=font)

    out_path = OUT_DIR / "faldon_baer_lateral_4k.png"
    img.save(str(out_path), "PNG")
    return out_path


def build_letrero_guardia_2k() -> Path:
    W, H = 2048, 320
    img = Image.new("RGB", (W, H), (44, 50, 56))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, W - 1, H - 1], outline=(28, 33, 38), width=8)
    f_g = load_font(FONT_ARIAL_BD, 195)
    txt = "GUARDIA"
    bb = draw.textbbox((0, 0), txt, font=f_g)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.text(((W - tw) // 2, (H - th) // 2 - bb[1]), txt, fill=(246, 190, 8), font=f_g)

    out_path = OUT_DIR / "letrero_guardia_2k.png"
    img.save(str(out_path), "PNG")
    return out_path


def strip_white_bg_to_alpha(src_img: Image.Image, thresh: int = 238) -> Image.Image:
    rgba = src_img.convert("RGBA")
    px = rgba.load()
    w, h = rgba.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            lum = min(r, g, b)
            if lum >= thresh:
                px[x, y] = (r, g, b, 0)
            elif lum >= thresh - 25:
                alpha_new = int(a * (thresh - lum) / 25.0)
                px[x, y] = (r, g, b, alpha_new)
    return rgba


def enhance_dark_glass_logo(im: Image.Image, make_dark_blue_light: bool = True, boost_arc_alpha: bool = False) -> Image.Image:
    """
    Mejora la legibilidad de logos con texto azul marino oscuro sobre puertas de vidrio oscuro:
      - Opcionalmente convierte texto azul marino oscuro (bajo rojo/verde) en blanco/plata limpio
      - Opcionalmente refuerza la opacidad del arco inferior desvanecido del logo IUAC
      - Agrega un halo claro muy sutil para nitidez contra el reflejo del vidrio
    """
    im = im.convert("RGBA")
    w, h = im.size
    px = im.load()
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a < 12:
                continue
            # Reforzar alfa del arco inferior si está semi-transparente en la parte izquierda/baja
            if boost_arc_alpha and x < int(w * 0.48) and y > int(h * 0.55) and a > 22:
                a = min(255, int(a * 1.9 + 55))
            # En IUAC: convertir las 3 líneas de subtítulo (zona inferior derecha, azul muy oscuro) a blanco brillante
            if make_dark_blue_light and y > int(h * 0.64) and x > int(w * 0.36):
                if r < 95 and g < 115 and b < 155:
                    px[x, y] = (242, 246, 252, min(255, int(a * 1.15)))
                    continue
            # En INAC: levantar ligeramente el azul marino muy oscuro a azul celeste metálico/claro legible
            if not make_dark_blue_light:
                # Si es azul marino del texto INAC (b > r + 15 y r < 70)
                if b > r + 12 and r < 75 and g < 95:
                    # En la zona de subtítulos inferiores (a la derecha del ala) hacer el texto claro
                    if y > int(h * 0.62) and x > int(w * 0.25):
                        px[x, y] = (218, 232, 250, a)
                    else:
                        px[x, y] = (46, 108, 198, a)
                    continue
            px[x, y] = (r, g, b, a)
    return im


def build_puerta_logos_2k() -> Path:
    """
    Textura RGBA transparente (2048 x 1024) para las hojas de la puerta doble de vidrio:
      - Mitad izquierda: logo INAC (hoja puerta izquierda)
      - Mitad derecha: logo IUAC completo con subtítulos blancos nítidos (hoja puerta derecha)
    """
    W, H = 2048, 1024
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    inac_clean = FACHADA_PROP / "Edicion Fachada" / "500px-Logo_Instituto_Nacional_de_Aeronáutica_Civil__Venezuela__2021-removebg-preview.png"
    iuac_clean = FACHADA_PROP / "logo_del_iuac-removebg-preview.png"
    inac_path = inac_clean if inac_clean.exists() else (VISTA_ASSETS / "logo_inac.png")
    iuac_path = iuac_clean if iuac_clean.exists() else (REC_ASSETS / "logo_iuac_tight.png")

    assert inac_path.exists(), f"Falta {inac_path}"
    assert iuac_path.exists(), f"Falta {iuac_path}"

    def fit_paste(logo_p: Path, box_cx: int, box_cy: int, max_w: int, max_h: int, is_iuac: bool) -> None:
        im = Image.open(str(logo_p)).convert("RGBA")
        extrema = im.getchannel("A").getextrema()
        if extrema[0] > 240:
            im = strip_white_bg_to_alpha(im, thresh=236)
        bbox = im.getbbox()
        if bbox:
            im = im.crop(bbox)
        im = enhance_dark_glass_logo(im, make_dark_blue_light=is_iuac, boost_arc_alpha=is_iuac)
        scale = min(max_w / im.width, max_h / im.height)
        nw = max(1, int(round(im.width * scale)))
        nh = max(1, int(round(im.height * scale)))
        im = im.resize((nw, nh), Image.Resampling.LANCZOS)
        canvas.alpha_composite(im, (box_cx - nw // 2, box_cy - nh // 2))

    fit_paste(inac_path, W // 4, H // 2, 760, 560, is_iuac=False)
    fit_paste(iuac_path, (3 * W) // 4, H // 2, 760, 580, is_iuac=True)

    out_path = OUT_DIR / "puerta_logos_inac_iuac_2k.png"
    canvas.save(str(out_path), "PNG")
    return out_path


def draw_venezuela_coat_of_arms(draw: ImageDraw.ImageDraw, cx: float, cy: float, size: float) -> None:
    """Dibuja el Escudo Nacional de Venezuela heráldico limpio (sin aro oscuro artificial)."""
    s = size
    # Ramas laterales de olivo (izq) y palma (der) en verde hoja vivo con folíolos sutiles
    green_l = (42, 138, 52)
    draw.arc([cx - s * 0.56, cy - s * 0.40, cx - s * 0.02, cy + s * 0.54], 112, 248, fill=green_l, width=max(5, int(s * 0.055)))
    draw.arc([cx + s * 0.02, cy - s * 0.40, cx + s * 0.56, cy + s * 0.54], -68, 68, fill=green_l, width=max(5, int(s * 0.055)))

    # Cornucopias doradas superiores suaves sin contorno oscuro grueso
    draw.ellipse([cx - s * 0.44, cy - s * 0.56, cx - s * 0.02, cy - s * 0.34], fill=(224, 178, 42))
    draw.ellipse([cx + s * 0.02, cy - s * 0.56, cx + s * 0.44, cy - s * 0.34], fill=(224, 178, 42))
    draw.ellipse([cx - s * 0.14, cy - s * 0.54, cx + s * 0.14, cy - s * 0.35], fill=(208, 46, 42))

    # Escudo (3 cuarteles heráldicos nítidos)
    x0, x1 = cx - s * 0.36, cx + s * 0.36
    y0, ym, y1 = cy - s * 0.34, cy + s * 0.04, cy + s * 0.46
    draw.rectangle([x0, y0, cx, ym], fill=(204, 24, 34), outline=(228, 184, 36), width=3)
    draw.polygon([(cx - s * 0.23, ym - 4), (cx - s * 0.13, ym - 4), (cx - s * 0.09, y0 + 8), (cx - s * 0.27, y0 + 8)], fill=(246, 206, 48))
    draw.rectangle([cx, y0, x1, ym], fill=(246, 204, 24), outline=(228, 184, 36), width=3)
    draw.line([(cx + 6, y0 + 8), (x1 - 8, ym - 8)], fill=(192, 32, 36), width=max(3, int(s * 0.036)))
    draw.line([(x1 - 8, y0 + 8), (cx + 6, ym - 8)], fill=(20, 68, 158), width=max(3, int(s * 0.036)))
    shield_bot = [(x0, ym), (x1, ym), (x1 - s * 0.06, y1 - s * 0.16), (cx, y1), (x0 + s * 0.06, y1 - s * 0.16)]
    draw.polygon(shield_bot, fill=(14, 62, 152), outline=(228, 184, 36))
    horse = [
        (cx - s * 0.18, ym + s * 0.12),
        (cx - s * 0.06, ym + s * 0.08),
        (cx + s * 0.14, ym + s * 0.14),
        (cx + s * 0.18, ym + s * 0.24),
        (cx + s * 0.06, ym + s * 0.28),
        (cx - s * 0.14, ym + s * 0.26),
        (cx - s * 0.22, ym + s * 0.20),
    ]
    draw.polygon(horse, fill=(252, 252, 252))

    # Cinta tricolor azul/dorada en la base
    draw.rectangle([cx - s * 0.40, y1 + 3, cx + s * 0.40, y1 + s * 0.15], fill=(16, 62, 152), outline=(238, 198, 36), width=2)


def build_bandera_venezuela_2k() -> Path:
    """Bandera oficial de Venezuela (2048 x 1365) con 8 estrellas de 5 puntas y Escudo Nacional."""
    W, H = 2048, 1365
    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    h3 = H // 3
    draw.rectangle([0, 0, W, h3], fill=(244, 200, 14))          # Amarillo
    draw.rectangle([0, h3, W, 2 * h3], fill=(14, 58, 144))      # Azul
    draw.rectangle([0, 2 * h3, W, H], fill=(204, 24, 36))       # Rojo

    # Escudo de Venezuela en la franja amarilla (esquina superior izquierda)
    draw_venezuela_coat_of_arms(draw, cx=W * 0.145, cy=h3 * 0.50, size=h3 * 0.62)

    # Arco de 8 estrellas blancas de 5 puntas centradas en la franja azul
    cx, cy = W * 0.50, h3 * 1.98
    rad_x, rad_y = W * 0.255, h3 * 0.72
    for i in range(8):
        ang = math.radians(-152.0 + i * (124.0 / 7.0))
        sx = cx + rad_x * math.cos(ang)
        sy = cy + rad_y * math.sin(ang)
        # Rotar ligeramente siguiendo la normal del arco
        draw_star(draw, sx, sy, 48.0, 19.5, (252, 252, 252), rot_deg=-90.0 + (i - 3.5) * 14.0)

    img = add_subtle_fabric_weave(img, strength=4)
    out_path = OUT_DIR / "bandera_venezuela_2k.png"
    img.save(str(out_path), "PNG")
    return out_path


def build_bandera_inac_2k() -> Path:
    """Bandera oficial blanca del INAC (2048 x 1365) con logotipo limpio en alta nitidez."""
    W, H = 2048, 1365
    img = Image.new("RGBA", (W, H), (246, 248, 251, 255))

    inac_clean = FACHADA_PROP / "Edicion Fachada" / "500px-Logo_Instituto_Nacional_de_Aeronáutica_Civil__Venezuela__2021-removebg-preview.png"
    src_p = inac_clean if inac_clean.exists() else (VISTA_ASSETS / "flag_inac.png")
    assert src_p.exists(), f"Falta {src_p}"

    logo = Image.open(str(src_p)).convert("RGBA")
    extrema = logo.getchannel("A").getextrema()
    if extrema[0] > 240:
        logo = strip_white_bg_to_alpha(logo, thresh=236)
    bbox = logo.getbbox()
    if bbox:
        logo = logo.crop(bbox)

    max_w, max_h = int(W * 0.84), int(H * 0.68)
    scale = min(max_w / logo.width, max_h / logo.height)
    nw = max(1, int(round(logo.width * scale)))
    nh = max(1, int(round(logo.height * scale)))
    logo = logo.resize((nw, nh), Image.Resampling.LANCZOS)
    # Reforzar saturación y nitidez de texto azul marino INAC sobre el paño blanco
    px_i = logo.load()
    for y_i in range(nh):
        for x_i in range(nw):
            r, g, b, a = px_i[x_i, y_i]
            if a > 30 and b > r + 10 and r < 85 and g < 110:
                px_i[x_i, y_i] = (max(0, int(r * 0.78)), max(0, int(g * 0.80)), min(255, int(b * 1.05)), min(255, int(a * 1.12)))
    img.alpha_composite(logo, ((W - nw) // 2, (H - nh) // 2))

    rgb = add_subtle_fabric_weave(img.convert("RGB"), strength=3)
    out_path = OUT_DIR / "bandera_inac_2k.png"
    rgb.save(str(out_path), "PNG")
    return out_path


def build_valla_tricolor_2k() -> Path:
    """Valla institucional tricolor venezolana delgada en 2do piso volado Ala Izquierda (15.14 m x 0.65 m -> 3072 x 240)."""
    W, H = 3072, 240
    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    h3 = H // 3
    draw.rectangle([0, 0, W, h3], fill=(232, 198, 56))           # Amarillo mate cálido
    draw.rectangle([0, h3, W, 2 * h3], fill=(26, 46, 94))        # Azul marino oscuro
    draw.rectangle([0, 2 * h3, W, H], fill=(186, 36, 54))        # Rojo carmesí mate

    # 8 estrellas blancas en fila estrictamente horizontal centradas en la franja azul (fiel a P34/VID08)
    x_start, x_end = W * 0.10, W * 0.90
    y_mid = h3 * 1.50
    for i in range(8):
        t = i / 7.0
        sx = x_start + t * (x_end - x_start)
        draw_star(draw, sx, y_mid, 24.0, 10.0, (248, 250, 252), rot_deg=-90.0)

    # Junta fina superior e inferior sin marco negro grueso
    draw.line([(0, 1), (W - 1, 1)], fill=(64, 68, 74), width=3)
    draw.line([(0, H - 2), (W - 1, H - 2)], fill=(48, 52, 58), width=3)
    out_path = OUT_DIR / "valla_tricolor_azotea_2k.png"
    img.save(str(out_path), "PNG")
    return out_path


def build_fascia_industrial_izq_2k() -> Path:
    """
    Banda acristalada/vinilada gris-blanco esmerilado frío del 2do piso volado Ala Izquierda (3584 x 224):
      14 módulos exactos (macro_04_P34) divididos por 13 montantes negros encima del texto:
        - Mód 1: vacío gris esmerilado
        - Mód 2: 'BAER' + 'BOLIVARIANA DE / AEROPUERTOS' en negro (sin ala de colores)
        - Mód 3..13 (11 módulos): 'CONSTRUYENDO EL SOCIALISMO AEROPORTUARIO' (~56% altura panel)
        - Mód 14: vacío gris esmerilado
    """
    W, H = 3584, 224
    n_mods = 14
    mod_w = W // n_mods  # 256 px
    img = Image.new("RGB", (W, H), (198, 204, 210))
    draw = ImageDraw.Draw(img)

    for m in range(n_mods):
        mx0 = m * mod_w
        tone_shift = 4 if m % 2 == 0 else -3
        draw.rectangle(
            [mx0, 10, mx0 + mod_w, H - 10],
            fill=(198 + tone_shift, 204 + tone_shift, 210 + tone_shift),
        )
        draw.rectangle([mx0 + 18, 14, mx0 + 44, H - 14], fill=(208, 213, 218))

    text_col = (22, 26, 32)

    # Módulo 2 (x = 256..512): BAER + BOLIVARIANA DE / AEROPUERTOS en negro plano
    cx_baer = mod_w + mod_w // 2
    f_baer = load_font(FONT_ARIAL_BD, 70)
    bb_b = draw.textbbox((0, 0), "BAER", font=f_baer)
    bw_b, bh_b = bb_b[2] - bb_b[0], bb_b[3] - bb_b[1]
    draw.text((cx_baer - bw_b // 2, 82 - bh_b // 2 - bb_b[1]), "BAER", fill=text_col, font=f_baer)

    f_sub = load_font(FONT_ARIAL_BD, 16)
    for sub_txt, sy in (("BOLIVARIANA DE", 136), ("AEROPUERTOS", 156)):
        bb_s = draw.textbbox((0, 0), sub_txt, font=f_sub)
        sw_s, sh_s = bb_s[2] - bb_s[0], bb_s[3] - bb_s[1]
        draw.text((cx_baer - sw_s // 2, sy - sh_s // 2 - bb_s[1]), sub_txt, fill=text_col, font=f_sub)

    # Módulos 3..13 (x = 512..3328): CONSTRUYENDO EL SOCIALISMO AEROPORTUARIO (~56% altura = ~125 px max)
    txt = "CONSTRUYENDO EL SOCIALISMO AEROPORTUARIO"
    zone_x0 = 2 * mod_w + 22
    zone_x1 = 13 * mod_w - 22
    avail_w = zone_x1 - zone_x0
    target_h = int(H * 0.54)
    f_size = 112
    f_txt = load_font(FONT_ARIAL_BD, f_size)
    bb = draw.textbbox((0, 0), txt, font=f_txt)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    scale_f = min(avail_w / max(1, tw), target_h / max(1, th))
    if abs(scale_f - 1.0) > 0.02:
        f_size = max(48, int(round(f_size * scale_f)))
        f_txt = load_font(FONT_ARIAL_BD, f_size)
        bb = draw.textbbox((0, 0), txt, font=f_txt)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.text((zone_x0 + (avail_w - tw) // 2 - bb[0], (H - th) // 2 - bb[1]), txt, fill=text_col, font=f_txt)

    # 13 montantes verticales negros ENCIMA del texto + marcos superior/inferior (10 px)
    for k in range(1, n_mods):
        mx = k * mod_w
        draw.rectangle([mx - 4, 0, mx + 4, H - 1], fill=(22, 26, 32))
    draw.rectangle([0, 0, W - 1, 9], fill=(20, 24, 30))
    draw.rectangle([0, H - 10, W - 1, H - 1], fill=(20, 24, 30))
    draw.rectangle([0, 0, 8, H - 1], fill=(20, 24, 30))
    draw.rectangle([W - 9, 0, W - 1, H - 1], fill=(20, 24, 30))

    out_path = OUT_DIR / "fascia_industrial_izq_2k.png"
    img.save(str(out_path), "PNG")
    return out_path


def build_fascia_airside_barcelona_4k() -> Path:
    """
    Rotulación monumental del friso/marquesina Airside mirando a plataforma (4096 x 384 px).
    Basada en la composición fotográfica real de TERMINAL2.png adaptada al Azul Aviación renovado:
      - Izquierda/Centro: AEROPUERTO INTERNACIONAL / "G/D. JOSÉ ANTONIO ANZOÁTEGUI"
      - Derecha: BARCELONA (tipografía monumental espaciada)
    """
    W, H = 4096, 384
    base_blue = (13, 56, 120)  # #0D3878 Azul Aviación Institucional
    white = (248, 250, 253)
    shadow = (6, 24, 58)

    img = Image.new("RGB", (W, H), base_blue)
    # Micro-grano sutil de friso acrílico sobre el fondo azul
    noise_l = Image.effect_noise((W, H), 16).convert("RGB")
    img = Image.blend(img, noise_l, 0.055)
    draw = ImageDraw.Draw(img)

    # Juntas verticales discretas de panel cada 256 px y molduras horizontales sutiles
    for x in range(256, W, 256):
        draw.line([(x, 18), (x, H - 18)], fill=(10, 44, 96), width=2)
    draw.rectangle([0, 0, W - 1, 16], fill=(196, 212, 232))
    draw.rectangle([0, 17, W - 1, 22], fill=(7, 30, 68))
    draw.rectangle([0, H - 22, W - 1, H - 17], fill=(7, 30, 68))
    draw.rectangle([0, H - 16, W - 1, H - 1], fill=(196, 212, 232))

    # Bloque izquierdo/centro (x = 160..2480): 2 líneas institucionales
    cx_l = (160 + 2480) // 2
    f_top = load_font(FONT_ARIAL_BD, 92)
    f_bot = load_font(FONT_ARIAL_BD, 114)
    for txt, font, cy in (
        ("AEROPUERTO INTERNACIONAL", f_top, 122),
        ('"G/D. JOSÉ ANTONIO ANZOÁTEGUI"', f_bot, 256),
    ):
        bb = draw.textbbox((0, 0), txt, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        tx, ty = cx_l - tw // 2, cy - th // 2 - bb[1]
        draw.text((tx + 4, ty + 4), txt, fill=shadow, font=font)
        draw.text((tx, ty), txt, fill=white, font=font)

    # Separador discreto tipo rombo aeronáutico entre bloque de título y BARCELONA
    dx_sep, dy_sep = 2565, H // 2
    draw.polygon(
        [(dx_sep, dy_sep - 16), (dx_sep + 16, dy_sep), (dx_sep, dy_sep + 16), (dx_sep - 16, dy_sep)],
        fill=(220, 232, 246),
    )

    # Bloque derecho (x = 2660..3940): BARCELONA en letras monumentales espaciadas
    f_city = load_font(FONT_ARIAL_BD, 156)
    letters = list("BARCELONA")
    widths = [draw.textbbox((0, 0), ch, font=f_city)[2] - draw.textbbox((0, 0), ch, font=f_city)[0] for ch in letters]
    tracking = 24
    total_w = sum(widths) + tracking * (len(letters) - 1)
    cur_x = (2660 + 3940 - total_w) // 2
    bb_ref = draw.textbbox((0, 0), "BARCELONA", font=f_city)
    th_city = bb_ref[3] - bb_ref[1]
    ty_city = (H - th_city) // 2 - bb_ref[1]
    for ch, cw in zip(letters, widths):
        draw.text((cur_x + 5, ty_city + 5), ch, fill=shadow, font=f_city)
        draw.text((cur_x, ty_city), ch, fill=white, font=f_city)
        cur_x += cw + tracking

    out_path = OUT_DIR / "fascia_airside_barcelona_4k.png"
    img.save(str(out_path), "PNG")
    return out_path


def build_placa_simulador_twr_2k() -> Path:
    """
    Placa institucional metálica/concreto claro montada en el muro frontal de la pasarela Piso 3
    junto a la escalera metálica (2048 x 820 px), fiel a Propuesta/30.png:
      - Logos IUAC (izquierda) e INAC (derecha) a todo color
      - Subtítulo azul marino profundo: 'Simulador Aeródromo Barcelona'
    """
    W, H = 2048, 820
    bg = Image.new("RGB", (W, H), (196, 200, 204))
    noise_l = Image.effect_noise((W, H), 12).convert("RGB")
    bg = Image.blend(bg, noise_l, 0.06)
    draw = ImageDraw.Draw(bg)

    # Micro-cepillado horizontal discreto + marco biselado perimetral
    for y in range(6, H - 6, 4):
        tone = 192 + ((y // 4) % 3) * 3
        draw.line([(8, y), (W - 9, y)], fill=(tone, tone + 3, tone + 6), width=1)
    draw.rectangle([0, 0, W - 1, H - 1], outline=(112, 118, 126), width=8)
    draw.rectangle([10, 10, W - 11, H - 11], outline=(224, 228, 232), width=3)

    # 4 pernos metálicos esquineros discretos
    for bx, by in ((34, 34), (W - 34, 34), (34, H - 34), (W - 34, H - 34)):
        draw.ellipse([bx - 10, by - 10, bx + 10, by + 10], fill=(120, 126, 134), outline=(72, 76, 82), width=2)

    canvas = bg.convert("RGBA")
    inac_clean = FACHADA_PROP / "Edicion Fachada" / "500px-Logo_Instituto_Nacional_de_Aeronáutica_Civil__Venezuela__2021-removebg-preview.png"
    iuac_clean = FACHADA_PROP / "logo_del_iuac-removebg-preview.png"
    inac_path = inac_clean if inac_clean.exists() else (VISTA_ASSETS / "logo_inac.png")
    iuac_path = iuac_clean if iuac_clean.exists() else (REC_ASSETS / "logo_iuac_tight.png")
    assert inac_path.exists() and iuac_path.exists(), "Faltan logos IUAC/INAC para placa TWR"

    def paste_color_logo(logo_p: Path, cx: int, cy: int, max_w: int, max_h: int) -> None:
        im = Image.open(str(logo_p)).convert("RGBA")
        if im.getchannel("A").getextrema()[0] > 240:
            im = strip_white_bg_to_alpha(im, thresh=236)
        bbox = im.getbbox()
        if bbox:
            im = im.crop(bbox)
        scale = min(max_w / im.width, max_h / im.height)
        nw, nh = max(1, int(round(im.width * scale))), max(1, int(round(im.height * scale)))
        im = im.resize((nw, nh), Image.Resampling.LANCZOS)
        canvas.alpha_composite(im, (cx - nw // 2, cy - nh // 2))

    paste_color_logo(iuac_path, 600, 290, 840, 460)
    paste_color_logo(inac_path, 1460, 290, 800, 440)

    rgb = canvas.convert("RGB")
    dr = ImageDraw.Draw(rgb)
    dr.line([(96, 566), (W - 96, 566)], fill=(132, 138, 146), width=4)

    f_sub = load_font(FONT_ARIAL_BD, 108)
    txt = "Simulador Aeródromo Barcelona"
    bb = dr.textbbox((0, 0), txt, font=f_sub)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    dr.text(((W - tw) // 2, 686 - th // 2 - bb[1]), txt, fill=(14, 38, 82), font=f_sub)

    out_path = OUT_DIR / "placa_simulador_twr_2k.png"
    rgb.save(str(out_path), "PNG")
    return out_path


def build_senal_pasaje_iuac_512() -> Path:
    """Señalización direccional pequeña en el pilar izquierdo junto al pasaje de escalera (24_entrada_planta_alta_1.png)."""
    W, H = 512, 256
    img = Image.new("RGB", (W, H), (146, 22, 28))
    draw = ImageDraw.Draw(img)
    draw.rectangle([4, 4, W - 5, H - 5], outline=(232, 236, 240), width=8)
    # Flecha verde-blanca direccional hacia la derecha (escalera Planta Alta)
    draw.rectangle([52, 54, 460, 148], fill=(20, 128, 62), outline=(245, 248, 250), width=4)
    draw.polygon(
        [(130, 84), (310, 84), (310, 66), (402, 101), (310, 136), (310, 118), (130, 118)],
        fill=(250, 252, 254),
    )
    f_t = load_font(FONT_ARIAL_BD, 38)
    txt = "ACCESO PLANTA ALTA"
    bb = draw.textbbox((0, 0), txt, font=f_t)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.text(((W - tw) // 2, 198 - th // 2 - bb[1]), txt, fill=(250, 250, 250), font=f_t)

    out_path = OUT_DIR / "senal_evacuacion_pasaje_512.png"
    img.save(str(out_path), "PNG")
    return out_path


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    outputs = [
        build_faldon_baer_4k(),
        build_faldon_baer_lateral_4k(),
        build_letrero_guardia_2k(),
        build_puerta_logos_2k(),
        build_valla_tricolor_2k(),
        build_fascia_industrial_izq_2k(),
        build_bandera_venezuela_2k(),
        build_bandera_inac_2k(),
        build_fascia_airside_barcelona_4k(),
        build_placa_simulador_twr_2k(),
        build_senal_pasaje_iuac_512(),
    ]

    for p in outputs:
        im = Image.open(str(p))
        assert im.size[0] > 0 and im.size[1] > 0, f"Imagen vacía: {p}"
        print(f"[OK] {p.relative_to(PROJECT_ROOT)} ({im.size[0]}x{im.size[1]}, {im.mode})")


if __name__ == "__main__":
    main()
