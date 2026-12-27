r"""
scripts/realismo/generar_texturas_senaletica_pil.py

Genera 9 texturas 1K nitidas de senaletica real SVBC / IUAC con Pillow
en `escenas/assets/textures/overnight_signs/` para empaquetar dentro de
`09_MAESTRO_REALISMO.blend` (evitando depender de PIL dentro de Blender).

Ejecutar con el Python de sistema:
    python scripts/realismo/generar_texturas_senaletica_pil.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

try:
    from iuac_core.paths import resolve_drive_root, resolve_font
except ImportError:
    resolve_drive_root = None  # type: ignore[assignment]
    resolve_font = None  # type: ignore[assignment]

_DEFAULT_DRIVE = resolve_drive_root() if resolve_drive_root is not None else Path(r"G:\Mi unidad\Planos IUAC")
OUT_DIR = _DEFAULT_DRIVE / "escenas" / "assets" / "textures" / "overnight_signs"
WIN_FONTS = Path(r"C:\Windows\Fonts")


def _font(names: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if resolve_font is not None:
        resolved = resolve_font(names)
        if resolved is not None:
            try:
                return ImageFont.truetype(str(resolved), size)
            except Exception:
                pass
    for nm in names:
        for base in (WIN_FONTS, Path("/usr/share/fonts/truetype/dejavu"), Path("/usr/share/fonts/truetype/liberation")):
            p = base / nm
            if p.is_file():
                try:
                    return ImageFont.truetype(str(p), size)
                except Exception:
                    pass
    return ImageFont.load_default()


def _bold(size: int):
    return _font(["arialbd.ttf", "segoeuib.ttf", "calibrib.ttf", "verdanab.ttf", "DejaVuSans-Bold.ttf"], size)


def _reg(size: int):
    return _font(["arial.ttf", "segoeui.ttf", "calibri.ttf", "verdana.ttf", "DejaVuSans.ttf"], size)


def _italic_bold(size: int):
    return _font(["georgiab.ttf", "georgiaz.ttf", "timesbi.ttf", "arialbi.ttf", "DejaVuSerif-BoldItalic.ttf"], size)


def gen_placa_gnb_conas(out_dir: Path) -> Path:
    W, H = 800, 1000
    img = Image.new("RGB", (W, H), (18, 56, 36))
    dr = ImageDraw.Draw(img)
    gold = (218, 184, 64)
    gold_lt = (242, 214, 108)
    cream = (244, 242, 234)
    muted = (205, 220, 209)

    dr.rectangle([20, 20, W - 20, H - 20], outline=gold, width=10)
    dr.rectangle([38, 38, W - 38, H - 38], outline=gold_lt, width=3)
    dr.rectangle([52, 52, W - 52, 205], fill=gold)
    dr.text((W // 2, 128), "GNB · SVBC", fill=(16, 48, 30), font=_bold(68), anchor="mm")

    # Escudo estilizado
    cx, cy = W // 2, 315
    dr.polygon([(cx, cy - 68), (cx + 62, cy - 42), (cx + 50, cy + 32), (cx, cy + 72), (cx - 50, cy + 32), (cx - 62, cy - 42)], fill=(26, 76, 48), outline=gold, width=6)
    dr.line([(cx - 32, cy - 22), (cx + 32, cy + 28)], fill=gold, width=5)
    dr.line([(cx + 32, cy - 22), (cx - 32, cy + 28)], fill=gold, width=5)
    dr.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=gold)

    dr.text((W // 2, 445), "DESTACAMENTO", fill=cream, font=_bold(50), anchor="mm")
    dr.text((W // 2, 520), "N.° 521", fill=gold_lt, font=_bold(66), anchor="mm")
    dr.line([(105, 585), (W - 105, 585)], fill=gold, width=5)
    dr.text((W // 2, 650), "ENLACE", fill=cream, font=_reg(38), anchor="mm")
    dr.text((W // 2, 725), "CONAS - GAES 52", fill=gold, font=_bold(54), anchor="mm")
    dr.line([(160, 792), (W - 160, 792)], fill=gold_lt, width=2)
    dr.text((W // 2, 845), "Sede: Nueva Barcelona", fill=muted, font=_reg(32), anchor="mm")
    dr.text((W // 2, 892), "(5.2 km NNW · Barcelona)", fill=muted, font=_reg(28), anchor="mm")

    p = out_dir / "Placa_GNB_CONAS_GAES52.png"
    img.save(p)
    return p


def gen_cema_ventana(out_dir: Path) -> Path:
    W, H = 1200, 720
    img = Image.new("RGB", (W, H), (22, 30, 38))
    dr = ImageDraw.Draw(img)
    # Leve gradiente de vidrio tintado oscuro reflejante
    for y in range(H):
        t = y / H
        c = (int(18 + 16 * (1 - t)), int(28 + 20 * (1 - t)), int(38 + 24 * (1 - t)))
        dr.line([(0, y), (W, y)], fill=c)

    # Franja institucional tricolor/aviacion
    dr.rectangle([0, 0, W, 24], fill=(24, 92, 168))
    dr.rectangle([0, 24, W, 38], fill=(30, 146, 86))
    dr.rectangle([0, 38, W, 50], fill=(186, 36, 36))
    dr.rectangle([0, H - 44, W, H], fill=(18, 72, 134))
    dr.rectangle([0, H - 56, W, H - 44], fill=(224, 184, 52))

    # Emblema circular aeronautico medico (cruz + alas)
    cx, cy = 225, 345
    dr.ellipse([cx - 122, cy - 122, cx + 122, cy + 122], fill=(238, 243, 248), outline=(34, 118, 196), width=10)
    dr.ellipse([cx - 98, cy - 98, cx + 98, cy + 98], outline=(30, 146, 86), width=5)
    # Cruz medica verde/roja
    dr.rectangle([cx - 24, cy - 68, cx + 24, cy + 68], fill=(182, 34, 34))
    dr.rectangle([cx - 68, cy - 24, cx + 68, cy + 24], fill=(182, 34, 34))
    # Alas laterales blancas sobre la cruz
    dr.polygon([(cx - 148, cy - 16), (cx - 46, cy - 8), (cx - 46, cy + 18), (cx - 126, cy + 18)], fill=(235, 240, 245))
    dr.polygon([(cx + 148, cy - 16), (cx + 46, cy - 8), (cx + 46, cy + 18), (cx + 126, cy + 18)], fill=(235, 240, 245))

    # Texto principal
    dr.text((400, 232), "INAC · VENEZUELA", fill=(165, 206, 242), font=_bold(36), anchor="lm")
    dr.text((400, 325), "CEMA ORIENTE", fill=(248, 250, 252), font=_bold(92), anchor="lm")
    dr.line([(400, 386), (1125, 386)], fill=(60, 168, 98), width=6)
    dr.text((400, 442), "Centro de Evaluación Médica", fill=(224, 234, 244), font=_reg(42), anchor="lm")
    dr.text((400, 496), "Aeronáutica · Núcleo Oriente", fill=(224, 234, 244), font=_reg(40), anchor="lm")
    dr.text((W // 2, H - 22), "AEROPUERTO INTERNACIONAL G/D JOSÉ ANTONIO ANZOÁTEGUI — SVBC", fill=(236, 242, 248), font=_bold(22), anchor="mm")

    p = out_dir / "CEMA_Oriente_Ventana.png"
    img.save(p)
    return p


def gen_cema_banner(out_dir: Path) -> Path:
    W, H = 640, 1400
    img = Image.new("RGB", (W, H), (246, 248, 251))
    dr = ImageDraw.Draw(img)
    navy = (16, 54, 108)
    blue = (28, 98, 178)
    green = (28, 138, 78)
    red = (182, 34, 34)
    gold = (224, 182, 48)

    # Franja superior azul aviacion + curvas
    dr.rectangle([0, 0, W, 210], fill=navy)
    dr.rectangle([0, 210, W, 228], fill=gold)
    dr.rectangle([0, 228, W, 244], fill=red)
    dr.text((W // 2, 86), "INAC", fill=(255, 255, 255), font=_bold(84), anchor="mm")
    dr.text((W // 2, 162), "INSTITUTO NACIONAL DE AERONÁUTICA CIVIL", fill=(212, 228, 248), font=_bold(21), anchor="mm")

    # Emblema central
    cx, cy = W // 2, 470
    dr.ellipse([cx - 140, cy - 140, cx + 140, cy + 140], fill=(232, 241, 250), outline=blue, width=12)
    dr.ellipse([cx - 114, cy - 114, cx + 114, cy + 114], outline=green, width=6)
    dr.polygon([(cx - 178, cy - 18), (cx - 56, cy - 8), (cx - 56, cy + 20), (cx - 146, cy + 24)], fill=navy)
    dr.polygon([(cx + 178, cy - 18), (cx + 56, cy - 8), (cx + 56, cy + 20), (cx + 146, cy + 24)], fill=navy)
    dr.rectangle([cx - 26, cy - 78, cx + 26, cy + 78], fill=red)
    dr.rectangle([cx - 78, cy - 26, cx + 78, cy + 26], fill=red)

    dr.text((W // 2, 705), "CEMA", fill=navy, font=_bold(110), anchor="mm")
    dr.text((W // 2, 808), "ORIENTE", fill=green, font=_bold(78), anchor="mm")
    dr.line([(95, 875), (W - 95, 875)], fill=blue, width=6)

    dr.text((W // 2, 945), "Evaluación Médica", fill=(32, 42, 54), font=_bold(42), anchor="mm")
    dr.text((W // 2, 1002), "Aeronáutica", fill=(32, 42, 54), font=_bold(42), anchor="mm")
    dr.text((W // 2, 1068), "Núcleo Oriente · Barcelona", fill=(78, 92, 108), font=_reg(30), anchor="mm")

    dr.rectangle([0, H - 185, W, H], fill=navy)
    dr.rectangle([0, H - 202, W, H - 185], fill=green)
    dr.text((W // 2, H - 120), "ATENCIÓN AL PERSONAL", fill=(246, 248, 250), font=_bold(30), anchor="mm")
    dr.text((W // 2, H - 72), "AERONÁUTICO · SVBC", fill=gold, font=_bold(32), anchor="mm")

    p = out_dir / "CEMA_Oriente_Banner.png"
    img.save(p)
    return p


def gen_placa_jamba(out_dir: Path) -> Path:
    W, H = 512, 640
    img = Image.new("RGB", (W, H), (248, 249, 250))
    dr = ImageDraw.Draw(img)
    dr.rectangle([16, 16, W - 16, H - 16], outline=(24, 82, 148), width=12)
    dr.rectangle([34, 34, W - 34, 146], fill=(24, 82, 148))
    dr.rectangle([34, 146, W - 34, 162], fill=(186, 36, 36))
    dr.text((W // 2, 92), "AVISO", fill=(255, 255, 255), font=_bold(58), anchor="mm")
    dr.text((W // 2, 260), "MANTENGA", fill=(20, 32, 48), font=_bold(50), anchor="mm")
    dr.text((W // 2, 328), "LIMPIAS", fill=(24, 82, 148), font=_bold(56), anchor="mm")
    dr.text((W // 2, 405), "ESTAS", fill=(20, 32, 48), font=_bold(46), anchor="mm")
    dr.text((W // 2, 466), "INSTALACIONES", fill=(20, 32, 48), font=_bold(44), anchor="mm")
    dr.line([(72, 526), (W - 72, 526)], fill=(186, 36, 36), width=5)
    dr.text((W // 2, 568), "IUAC · INAC", fill=(24, 82, 148), font=_bold(34), anchor="mm")

    p = out_dir / "Placa_Jamba_Recepcion.png"
    img.save(p)
    return p


def gen_libre_de_humo(out_dir: Path) -> Path:
    W, H = 800, 640
    img = Image.new("RGB", (W, H), (250, 250, 248))
    dr = ImageDraw.Draw(img)
    red = (202, 26, 26)
    blk = (20, 20, 22)

    dr.rectangle([16, 16, W - 16, H - 16], outline=red, width=16)

    # Icono grande prohibido fumar
    cx, cy, r = W // 2, 215, 132
    # Cigarrillo
    dr.rectangle([cx - 88, cy + 4, cx + 62, cy + 36], fill=(242, 242, 240), outline=blk, width=4)
    dr.rectangle([cx + 22, cy + 4, cx + 62, cy + 36], fill=(214, 136, 48), outline=blk, width=4)
    dr.rectangle([cx - 98, cy + 4, cx - 82, cy + 36], fill=(120, 120, 124))
    # Humo estilizado
    dr.arc([cx - 108, cy - 58, cx - 64, cy + 4], 90, 270, fill=(130, 130, 136), width=7)
    dr.arc([cx - 102, cy - 92, cx - 58, cy - 30], 270, 90, fill=(130, 130, 136), width=7)
    # Circulo y diagonal roja
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], outline=red, width=26)
    d = int(r * 0.707)
    dr.line([(cx - d, cy - d), (cx + d, cy + d)], fill=red, width=26)

    dr.text((W // 2, 412), "ESTE ES UN AMBIENTE", fill=blk, font=_bold(48), anchor="mm")
    dr.text((W // 2, 482), "100% LIBRE DE HUMO", fill=red, font=_bold(54), anchor="mm")
    dr.text((W // 2, 550), "DE TABACO", fill=blk, font=_bold(52), anchor="mm")

    p = out_dir / "Cartel_Libre_De_Humo.png"
    img.save(p)
    return p


def gen_emblema_alado(out_dir: Path) -> Path:
    W, H = 1200, 600
    img = Image.new("RGB", (W, H), (242, 242, 238))
    dr = ImageDraw.Draw(img)
    navy = (18, 52, 98)
    steel = (118, 132, 148)
    steel_lt = (176, 188, 200)
    gold = (212, 172, 54)

    cx, cy = W // 2, 265
    # Alas simetricas estilizadas (4 plumas por lado)
    for side in (-1, 1):
        feathers = [
            [(cx + side * 95, cy - 58), (cx + side * 525, cy - 118), (cx + side * 490, cy - 58), (cx + side * 110, cy - 12)],
            [(cx + side * 105, cy - 8), (cx + side * 465, cy - 42), (cx + side * 425, cy + 12), (cx + side * 108, cy + 28)],
            [(cx + side * 100, cy + 32), (cx + side * 385, cy + 28), (cx + side * 340, cy + 72), (cx + side * 96, cy + 68)],
            [(cx + side * 88, cy + 72), (cx + side * 285, cy + 84), (cx + side * 245, cy + 118), (cx + side * 80, cy + 104)],
        ]
        colors = [navy, steel, steel_lt, navy]
        for poly, col in zip(feathers, colors):
            dr.polygon(poly, fill=col, outline=(72, 82, 94))

    # Escudo central circular con anillos dorados y azul
    dr.ellipse([cx - 122, cy - 122, cx + 122, cy + 122], fill=gold, outline=navy, width=10)
    dr.ellipse([cx - 102, cy - 102, cx + 102, cy + 102], fill=navy, outline=(245, 246, 248), width=5)
    # Silueta avion estilizado
    dr.polygon([(cx, cy - 66), (cx + 12, cy - 18), (cx + 68, cy + 8), (cx + 68, cy + 22), (cx + 12, cy + 14), (cx + 10, cy + 52), (cx + 30, cy + 66), (cx + 30, cy + 74), (cx, cy + 66), (cx - 30, cy + 74), (cx - 30, cy + 66), (cx - 10, cy + 52), (cx - 12, cy + 14), (cx - 68, cy + 22), (cx - 68, cy + 8), (cx - 12, cy - 18)], fill=(242, 244, 248))

    # Texto institucional inferior
    dr.text((W // 2, 466), "IUAC", fill=navy, font=_bold(78), anchor="mm")
    dr.line([(360, 514), (840, 514)], fill=gold, width=5)
    dr.text((W // 2, 552), "NÚCLEO ORIENTE · BARCELONA", fill=(54, 68, 86), font=_bold(32), anchor="mm")

    p = out_dir / "Emblema_Alado_IUAC.png"
    img.save(p)
    return p


def gen_cocacola_cooler(out_dir: Path) -> Path:
    W, H = 640, 1280
    img = Image.new("RGB", (W, H), (22, 24, 28))
    dr = ImageDraw.Draw(img)
    coke_red = (206, 18, 28)

    # Marquee white swoosh cleanly clipped inside marquee
    dr.rectangle([16, 16, W - 16, 200], fill=coke_red)
    dr.arc([16, 152, W - 16, 240], 185, 355, fill=(250, 248, 248), width=9)
    dr.text((W // 2, 102), "Coca-Cola", fill=(255, 255, 255), font=_italic_bold(94), anchor="mm")

    # Interior vitrina iluminada
    dr.rectangle([42, 224, W - 42, 1075], fill=(228, 236, 242), outline=(14, 16, 18), width=10)
    # Manilla lateral vertical negra/plata
    dr.rectangle([W - 76, 480, W - 54, 780], fill=(38, 42, 48), outline=(170, 176, 182), width=3)

    # 5 estantes con botellas de colores (Coca-Cola rojo, Frescolita/Sprite verde, agua azul, Malta oscura)
    shelf_ys = [392, 558, 724, 890, 1054]
    shelf_palettes = [
        [(202, 20, 30), (202, 20, 30), (202, 20, 30), (202, 20, 30), (202, 20, 30), (202, 20, 30)],
        [(202, 20, 30), (202, 20, 30), (202, 20, 30), (28, 128, 62), (28, 128, 62), (28, 128, 62)],
        [(232, 118, 24), (232, 118, 24), (232, 118, 24), (192, 34, 42), (192, 34, 42), (192, 34, 42)],
        [(62, 152, 214), (62, 152, 214), (62, 152, 214), (140, 204, 238), (140, 204, 238), (140, 204, 238)],
        [(68, 44, 30), (68, 44, 30), (68, 44, 30), (20, 22, 24), (20, 22, 24), (20, 22, 24)],
    ]
    for sy, cols in zip(shelf_ys, shelf_palettes):
        # Sombra y repisa metalica
        dr.rectangle([48, sy - 10, W - 48, sy + 6], fill=(162, 168, 174))
        dr.rectangle([48, sy + 6, W - 48, sy + 12], fill=(96, 102, 108))
        bx0 = 76
        bw = 62
        gap = 18
        for i, bcol in enumerate(cols):
            x = bx0 + i * (bw + gap)
            # Cuerpo botella
            dr.rounded_rectangle([x, sy - 102, x + bw, sy - 10], radius=12, fill=bcol, outline=(36, 38, 42), width=2)
            # Cuello y tapa
            dr.rectangle([x + 18, sy - 128, x + bw - 18, sy - 100], fill=bcol)
            dr.rectangle([x + 16, sy - 138, x + bw - 16, sy - 126], fill=(220, 32, 32) if i < 3 else (240, 240, 242))
            # Brillo especular primero (debajo de etiqueta)
            dr.rectangle([x + 8, sy - 96, x + 15, sy - 16], fill=(255, 255, 255))
            # Etiqueta central blanca brillante encima
            dr.rectangle([x + 3, sy - 68, x + bw - 3, sy - 42], fill=(246, 246, 244))
            dr.rectangle([x + 8, sy - 60, x + bw - 8, sy - 50], fill=bcol)

    # Rejilla inferior ventilacion negra + logo pequeno
    dr.rectangle([16, 1094, W - 16, H - 16], fill=(28, 30, 34))
    for gy in range(1122, H - 30, 22):
        dr.rectangle([44, gy, W - 44, gy + 10], fill=(12, 14, 16))
    dr.rectangle([W - 190, 1140, W - 56, 1192], fill=coke_red)
    dr.text((W - 123, 1166), "Coca-Cola", fill=(255, 255, 255), font=_italic_bold(24), anchor="mm")

    p = out_dir / "CocaCola_Cooler_Front.png"
    img.save(p)
    return p


def gen_carta_aeronautica_svbc(out_dir: Path) -> Path:
    W, H = 900, 1200
    img = Image.new("RGB", (W, H), (244, 243, 236))
    dr = ImageDraw.Draw(img)
    ink = (26, 36, 48)
    blue = (24, 78, 144)
    mag = (164, 34, 96)
    green = (196, 214, 186)
    sea = (198, 220, 236)

    # Borde y encabezado Jeppesen/AIP Venezuela
    dr.rectangle([22, 22, W - 22, H - 22], outline=ink, width=5)
    dr.rectangle([22, 22, W - 22, 118], fill=ink)
    dr.text((46, 56), "INAC · AIP VENEZUELA", fill=(214, 226, 242), font=_bold(24), anchor="lm")
    dr.text((46, 92), "BARCELONA / SVBC", fill=(255, 255, 255), font=_bold(36), anchor="lm")
    dr.text((W - 46, 56), "VOR / DME", fill=(238, 198, 72), font=_bold(28), anchor="rm")
    dr.text((W - 46, 92), "RWY 15 / 33", fill=(255, 255, 255), font=_bold(32), anchor="rm")

    # Banda info frecuencias
    dr.rectangle([22, 118, W - 22, 174], fill=(228, 232, 236), outline=ink, width=2)
    dr.text((44, 146), "BCN TWR 118.1   APP 119.7   VOR/DME BCN 115.9 (Ch 106X)   ELEV 26 FT", fill=ink, font=_bold(19), anchor="lm")

    # Mapa de aproximacion (costa del Caribe + terreno sur + pistas + radiales)
    mx0, my0, mx1, my1 = 38, 190, W - 38, 790
    dr.rectangle([mx0, my0, mx1, my1], fill=green, outline=ink, width=3)
    # Mar Caribe al NW
    coast = [(mx0, my0), (mx1 - 120, my0), (mx1 - 185, my0 + 130), (mx0 + 470, my0 + 230), (mx0 + 310, my0 + 290), (mx0 + 190, my0 + 390), (mx0, my0 + 460)]
    dr.polygon(coast, fill=sea)
    dr.line(coast[1:], fill=blue, width=4)
    dr.text((mx0 + 140, my0 + 80), "MAR CARIBE", fill=blue, font=_italic_bold(26), anchor="mm")

    # Rosa de los vientos centrada en VOR BCN
    vx, vy = 470, 495
    for rr in (100, 190, 265):
        dr.ellipse([vx - rr, vy - rr, vx + rr, vy + rr], outline=(98, 112, 128), width=2)
    for deg in range(0, 360, 30):
        ar = math.radians(deg - 90)
        dr.line([(vx + 100 * math.cos(ar), vy + 100 * math.sin(ar)), (vx + 265 * math.cos(ar), vy + 265 * math.sin(ar))], fill=(120, 134, 148), width=1)
        if deg % 90 == 0:
            dr.text((vx + 245 * math.cos(ar), vy + 245 * math.sin(ar)), f"{deg:03d}°", fill=ink, font=_bold(18), anchor="mm")

    # Simbolo pistas SVBC (RWY 15/33 y 02/20)
    dr.line([(vx - 30, vy - 55), (vx + 36, vy + 66)], fill=ink, width=10)
    dr.line([(vx - 26, vy + 46), (vx + 22, vy - 38)], fill=ink, width=6)
    dr.text((vx + 56, vy + 76), "15/33", fill=ink, font=_bold(18), anchor="lm")
    # Curso de aproximacion final magenta
    dr.line([(vx - 140, vy - 256), (vx + 62, vy + 114)], fill=mag, width=5)
    dr.text((vx - 122, vy - 220), "R-332  IAF 3000'", fill=mag, font=_bold(18), anchor="lm")
    dr.text((vx - 62, vy - 115), "FAF 1800'", fill=mag, font=_bold(17), anchor="lm")

    # Caja MSA arriba derecha con etiqueta sobre fondo claro
    dr.ellipse([mx1 - 165, my0 + 28, mx1 - 25, my0 + 168], fill=(244, 243, 236), outline=ink, width=3)
    dr.line([(mx1 - 95, my0 + 28), (mx1 - 95, my0 + 168)], fill=ink, width=2)
    dr.line([(mx1 - 165, my0 + 98), (mx1 - 25, my0 + 98)], fill=ink, width=2)
    dr.rectangle([mx1 - 162, my0 + 6, mx1 - 28, my0 + 26], fill=(244, 243, 236))
    dr.text((mx1 - 95, my0 + 16), "MSA 25 NM BCN", fill=ink, font=_bold(13), anchor="mm")
    dr.text((mx1 - 128, my0 + 66), "2200", fill=ink, font=_bold(18), anchor="mm")
    dr.text((mx1 - 62, my0 + 66), "4800", fill=ink, font=_bold(18), anchor="mm")
    dr.text((mx1 - 128, my0 + 130), "3100", fill=ink, font=_bold(18), anchor="mm")
    dr.text((mx1 - 62, my0 + 130), "5200", fill=ink, font=_bold(18), anchor="mm")

    # Perfil vertical de descenso sin solapar etiquetas
    px0, py0, px1, py1 = 38, 808, W - 38, 1020
    dr.rectangle([px0, py0, px1, py1], fill=(250, 249, 245), outline=ink, width=3)
    dr.line([(px0 + 40, py1 - 32), (px1 - 40, py1 - 32)], fill=ink, width=4)
    dr.line([(px0 + 70, py0 + 82), (px0 + 340, py0 + 82), (px0 + 660, py1 - 36)], fill=mag, width=6)
    dr.text((px0 + 16, py0 + 22), "PERFIL VERTICAL — GP 3.0°", fill=blue, font=_bold(18), anchor="lm")
    dr.text((px0 + 205, py0 + 62), "3000 FT (12.0 NM)", fill=ink, font=_bold(18), anchor="mm")
    dr.text((px0 + 375, py0 + 66), "FAF D5.4  1800 FT", fill=mag, font=_bold(18), anchor="lm")
    dr.text((px0 + 665, py1 - 54), "MAP / RWY 15", fill=ink, font=_bold(18), anchor="lm")

    # Tabla de minimos inferior
    tx0, ty0, tx1, ty1 = 38, 1036, W - 38, H - 36
    dr.rectangle([tx0, ty0, tx1, ty1], fill=(236, 239, 242), outline=ink, width=3)
    dr.rectangle([tx0, ty0, tx1, ty0 + 38], fill=blue)
    dr.text(((tx0 + tx1) // 2, ty0 + 19), "MÍNIMOS DE ATERRIZAJE (MDA / VIS)", fill=(255, 255, 255), font=_bold(19), anchor="mm")
    cats = ["CAT A", "CAT B", "CAT C", "CAT D"]
    vals = ["480' / 1.6 km", "480' / 1.6 km", "520' / 2.4 km", "560' / 2.8 km"]
    cw = (tx1 - tx0) // 4
    for i, (ct, vl) in enumerate(zip(cats, vals)):
        x = tx0 + i * cw
        if i > 0:
            dr.line([(x, ty0 + 38), (x, ty1)], fill=ink, width=2)
        dr.text((x + cw // 2, ty0 + 62), ct, fill=ink, font=_bold(20), anchor="mm")
        dr.text((x + cw // 2, ty0 + 96), vl, fill=mag, font=_bold(19), anchor="mm")

    p = out_dir / "Carta_Aeronautica_SVBC_Delta.png"
    img.save(p)
    return p


def gen_prohibido_el_paso(out_dir: Path) -> Path:
    W, H = 700, 520
    img = Image.new("RGB", (W, H), (249, 249, 247))
    dr = ImageDraw.Draw(img)
    red = (198, 28, 28)
    blk = (22, 24, 28)

    dr.rectangle([14, 14, W - 14, H - 14], outline=red, width=12)
    dr.rectangle([26, 26, W - 26, 140], fill=red)
    dr.text((W // 2, 83), "PROHIBIDO EL PASO", fill=(255, 255, 255), font=_bold(54), anchor="mm")

    # Icono circular rojo de alto
    cx, cy, r = W // 2, 258, 78
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=red, outline=(120, 14, 14), width=5)
    dr.rectangle([cx - 50, cy - 14, cx + 50, cy + 14], fill=(255, 255, 255))

    dr.text((W // 2, 386), "SOLO PERSONAL AUTORIZADO", fill=blk, font=_bold(38), anchor="mm")
    dr.text((W // 2, 444), "TORRE DE CONTROL · SVBC", fill=red, font=_bold(34), anchor="mm")

    p = out_dir / "Prohibido_El_Paso_PA.png"
    img.save(p)
    return p


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    files = [
        gen_placa_gnb_conas(OUT_DIR),
        gen_cema_ventana(OUT_DIR),
        gen_cema_banner(OUT_DIR),
        gen_placa_jamba(OUT_DIR),
        gen_libre_de_humo(OUT_DIR),
        gen_emblema_alado(OUT_DIR),
        gen_cocacola_cooler(OUT_DIR),
        gen_carta_aeronautica_svbc(OUT_DIR),
        gen_prohibido_el_paso(OUT_DIR),
    ]
    for f in files:
        print(f"[PIL] OK {f.name} ({f.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
