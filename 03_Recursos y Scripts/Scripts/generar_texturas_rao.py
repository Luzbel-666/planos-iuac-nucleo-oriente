"""
Genera texturas PBR/UI de alta fidelidad para Blender y el Visor Three.js (data URI JS).
"""
from pathlib import Path
import base64
import json
import math
import random
from PIL import Image, ImageDraw, ImageFont

ASSETS_DIR = Path(__file__).resolve().parent.parent.parent / "01_Entregables y Finales" / "Vista_3D_RAO" / "assets"
ASSETS_DIR.mkdir(parents=True, exist_ok=True)


def get_font(size: int, bold: bool = True):
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/calibrib.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def gen_terrazzo():
    size = 1024
    img = Image.new("RGB", (size, size), (222, 219, 212))
    draw = ImageDraw.Draw(img)
    rng = random.Random(42)
    # Grano de terrazo fino
    palette = [
        (198, 194, 186),
        (170, 166, 158),
        (236, 234, 228),
        (145, 142, 136),
        (210, 204, 192),
    ]
    for _ in range(7500):
        x = rng.randint(0, size - 1)
        y = rng.randint(0, size - 1)
        r = rng.randint(1, 5)
        col = rng.choice(palette)
        draw.polygon(
            [(x + rng.randint(-r, r), y + rng.randint(-r, r)) for _ in range(4)],
            fill=col,
        )
    # Juntas de porcelanato/terrazo 2x2 por baldosa (cada tile = 1.2m)
    for g in (0, size // 2):
        draw.line([(g, 0), (g, size)], fill=(155, 152, 146), width=3)
        draw.line([(0, g), (size, g)], fill=(155, 152, 146), width=3)
    img.save(ASSETS_DIR / "terrazzo_tile.png")


def gen_stony_wall():
    size = 512
    img = Image.new("RGB", (size, size), (242, 237, 226))
    draw = ImageDraw.Draw(img)
    rng = random.Random(77)
    for _ in range(9000):
        x = rng.randint(0, size - 1)
        y = rng.randint(0, size - 1)
        d = rng.randint(-12, 10)
        c = (240 + d, 235 + d, 224 + d)
        draw.ellipse((x, y, x + rng.randint(1, 3), y + rng.randint(1, 3)), fill=c)
    img.save(ASSETS_DIR / "stony_wall.png")


def gen_banner_baer():
    w, h = 1600, 260
    img = Image.new("RGB", (w, h), (195, 28, 36))
    draw = ImageDraw.Draw(img)
    # Borde sutil
    draw.rectangle([6, 6, w - 7, h - 7], outline=(235, 195, 195), width=2)
    f_big = get_font(62, True)
    f_med = get_font(34, True)
    f_sm = get_font(20, True)

    # Logo BAER a la izquierda
    draw.polygon([(70, 95), (155, 55), (130, 125)], fill=(255, 255, 255))
    draw.text((175, 58), "BAER", fill=(255, 255, 255), font=f_big)
    draw.text((85, 145), "BOLIVARIANA DE AEROPUERTOS", fill=(255, 255, 255), font=f_sm)

    # Divisor
    draw.line([(485, 38), (485, h - 38)], fill=(255, 255, 255), width=3)

    # Texto derecho
    draw.text((530, 42), "AEROPUERTO INTERNACIONAL", fill=(255, 255, 255), font=f_med)
    draw.text((530, 102), "G/D. JOSÉ ANTONIO ANZOÁTEGUI", fill=(255, 255, 255), font=get_font(42, True))
    draw.text((530, 172), "TERMINAL DE AVIACIÓN GENERAL", fill=(255, 232, 150), font=get_font(30, True))
    img.save(ASSETS_DIR / "banner_baer.png")


def gen_flag_venezuela():
    w, h = 600, 400
    img = Image.new("RGB", (w, h), (255, 204, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, w, h // 3], fill=(252, 209, 22))
    draw.rectangle([0, h // 3, w, 2 * h // 3], fill=(0, 56, 147))
    draw.rectangle([0, 2 * h // 3, w, h], fill=(206, 17, 38))
    # Arco de 8 estrellas blancas
    cx, cy, rad = w // 2, int(h * 0.60), int(h * 0.22)
    for i in range(8):
        ang = math.radians(155 - i * (130 / 7))
        sx = cx + rad * math.cos(ang)
        sy = cy - rad * math.sin(ang)
        draw.ellipse((sx - 7, sy - 7, sx + 7, sy + 7), fill=(255, 255, 255))
    img.save(ASSETS_DIR / "flag_venezuela.png")


def gen_flag_inac():
    w, h = 600, 400
    img = Image.new("RGB", (w, h), (248, 250, 252))
    inac_path = ASSETS_DIR / "logo_inac.png"
    if inac_path.exists():
        lg = Image.open(inac_path).convert("RGBA")
        lg.thumbnail((int(w * 0.78), int(h * 0.78)))
        px = (w - lg.width) // 2
        py = (h - lg.height) // 2
        img.paste(lg, (px, py), lg)
    img.save(ASSETS_DIR / "flag_inac.png")


def gen_combined_logo():
    w, h = 1024, 420
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    p_iuac = ASSETS_DIR / "logo_iuac.png"
    p_inac = ASSETS_DIR / "logo_inac.png"
    if p_iuac.exists():
        a = Image.open(p_iuac).convert("RGBA")
        a.thumbnail((440, 360))
        img.paste(a, (35, (h - a.height) // 2), a)
    if p_inac.exists():
        b = Image.open(p_inac).convert("RGBA")
        b.thumbnail((440, 320))
        img.paste(b, (535, (h - b.height) // 2), b)
    img.save(ASSETS_DIR / "logo_iuac_inac.png")


def gen_artwork():
    w, h = 640, 480
    img = Image.new("RGB", (w, h), (240, 240, 240))
    draw = ImageDraw.Draw(img)
    # Silueta minimalista de pista + aeronave en B&W
    for y in range(h):
        shade = int(215 - 80 * (y / h))
        draw.line([(0, y), (w, y)], fill=(shade, shade, shade))
    draw.polygon([(0, h), (w, h), (w // 2 + 65, 250), (w // 2 - 65, 250)], fill=(65, 65, 68))
    draw.line([(w // 2, 255), (w // 2, h)], fill=(230, 230, 230), width=4)
    # Silueta avión despegando
    draw.polygon([(250, 175), (390, 145), (350, 168), (380, 195)], fill=(35, 35, 38))
    draw.polygon([(295, 165), (345, 118), (332, 165)], fill=(45, 45, 48))
    img.save(ASSETS_DIR / "artwork_aero.png")


def export_js_bundle():
    files = [
        "terrazzo_tile.png",
        "stony_wall.png",
        "banner_baer.png",
        "flag_venezuela.png",
        "flag_inac.png",
        "logo_iuac.png",
        "logo_inac.png",
        "logo_iuac_inac.png",
        "artwork_aero.png",
    ]
    bundle = {}
    for fname in files:
        p = ASSETS_DIR / fname
        if p.exists():
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            bundle[fname] = f"data:image/png;base64,{b64}"
    out = ASSETS_DIR / "rao_textures.js"
    out.write_text("window.RAO_TEXTURES = " + json.dumps(bundle) + ";\n", encoding="utf-8")
    print(f"Texturas generadas en {ASSETS_DIR} ({len(bundle)} imagenes, bundle {out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    gen_terrazzo()
    gen_stony_wall()
    gen_banner_baer()
    gen_flag_venezuela()
    gen_flag_inac()
    gen_combined_logo()
    gen_artwork()
    export_js_bundle()
