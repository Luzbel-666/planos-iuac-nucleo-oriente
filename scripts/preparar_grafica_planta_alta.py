"""
scripts/preparar_grafica_planta_alta.py

Genera las 9 texturas gráficas institucionales y técnicas en alta resolución (sRGB PNG)
en `escenas/assets/textures/grafica_pa/` basadas en las fotografías reales de Planta Alta:
  1. poster_jefatura_iuac.png      (03_jefatura_2.jpeg)
  2. pizarra_notas_jefatura.png    (03_jefatura_2.jpeg)
  3. cartelera_pasillo_ab.png      (09_pasillo_alfa_bravo.jpeg)
  4. pizarra_tripode_ab.png        (09_pasillo_alfa_bravo.jpeg)
  5. banner_iuac_cuadrado.png      (15_aula_eco_2.jpg)
  6. lamina_amarilla_eco.png       (15_aula_eco_2.jpg)
  7. aviso_alto_voltaje.png        (11_aula_charlie_2.jpeg)
  8. salida_emergencia_verde.png   (17_pasillo_1_principal.jpg, 19_bano_1.jpeg)
  9. gnb_prohibiciones_pasillo.png (18_pasillo_2_torre_antigua.jpeg)
"""
from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "grafica_pa"
LOGO_IUAC_PATHS = [
    PROJECT_ROOT / "03_Recursos y Scripts" / "Recursos" / "logo_iuac.png",
    PROJECT_ROOT / "01_Entregables y Finales" / "Vista_3D_RAO" / "assets" / "logo_iuac.png",
]


def load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/calibrib.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/impact.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/calibri.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
        ]
    )
    for fp in candidates:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def find_logo() -> Path | None:
    for p in LOGO_IUAC_PATHS:
        if p.exists():
            return p
    return None


def draw_centered_text(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    text: str,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int] | tuple[int, int, int, int],
) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    draw.text((cx - tw / 2, cy - th / 2 - bbox[1]), text, font=font, fill=fill)


def draw_star(draw: ImageDraw.ImageDraw, cx: float, cy: float, r_out: float, fill: tuple[int, int, int]) -> None:
    pts = []
    r_in = r_out * 0.42
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        r = r_out if i % 2 == 0 else r_in
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    draw.polygon(pts, fill=fill)


def gen_poster_jefatura_iuac() -> Path:
    """1. Afiche vertical aeronáutico tricolor IUAC / IMA / ICA / CTA / ETA (03_jefatura_2.jpeg)."""
    w, h = 1024, 1480
    img = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(img)

    # Franjas tricolor Venezuela: amarillo superior, azul central, rojo inferior
    y1 = int(h * 0.34)
    y2 = int(h * 0.68)
    d.rectangle([0, 0, w, y1], fill=(242, 198, 22))
    d.rectangle([0, y1, w, y2], fill=(16, 52, 138))
    d.rectangle([0, y2, w, h], fill=(190, 24, 34))

    # Borde blanco/gris muy delgado
    d.rectangle([12, 12, w - 12, h - 12], outline=(245, 245, 240), width=6)

    # Título IUAC en rojo con contorno blanco/azul
    f_iuac = load_font(220, bold=True)
    for ox, oy in ((-5, -5), (5, -5), (-5, 5), (5, 5), (0, 6)):
        draw_centered_text(d, w / 2 + ox, 165 + oy, "IUAC", f_iuac, (255, 250, 220))
    draw_centered_text(d, w / 2, 165, "IUAC", f_iuac, (198, 20, 28))

    f_sub = load_font(34, bold=True)
    draw_centered_text(d, w / 2, 310, "INSTITUTO UNIVERSITARIO DE AERONÁUTICA CIVIL", f_sub, (22, 38, 86))

    # Arco de 8 estrellas blancas en franja azul
    for i in range(8):
        ang = math.radians(212 + i * 16.5)
        sx = w / 2 + 370 * math.cos(ang)
        sy = y1 + 310 + 185 * math.sin(ang)
        draw_star(d, sx, sy, 22, (250, 250, 252))

    # 4 recuadros institucionales: IMA, ICA, CTA, ETA
    badges = [
        (75, 420, 395, 575, "IMA", "Mantenimiento"),
        (629, 420, 949, 575, "ICA", "Control Aéreo"),
        (75, 920, 395, 1075, "CTA", "Tránsito Aéreo"),
        (629, 920, 949, 1075, "ETA", "Electrónica"),
    ]
    f_badge = load_font(96, bold=True)
    f_bsub = load_font(26, bold=True)
    for bx1, by1, bx2, by2, code, desc in badges:
        d.rounded_rectangle([bx1, by1, bx2, by2], radius=16, fill=(246, 248, 252), outline=(22, 42, 92), width=8)
        draw_centered_text(d, 0.5 * (bx1 + bx2), by1 + 60, code, f_badge, (16, 42, 108))
        draw_centered_text(d, 0.5 * (bx1 + bx2), by2 - 30, desc, f_bsub, (175, 24, 34))

    # Silueta cenital blanca de avión comercial en eje central
    cx = w / 2
    plane_color = (248, 250, 252)
    plane_outline = (40, 56, 92)
    # Fuselaje
    fus = [
        (cx, 370),
        (cx + 38, 430),
        (cx + 46, 560),
        (cx + 42, 1180),
        (cx + 16, 1345),
        (cx, 1375),
        (cx - 16, 1345),
        (cx - 42, 1180),
        (cx - 46, 560),
        (cx - 38, 430),
    ]
    # Alas principales en flecha
    wings = [
        (cx - 42, 650),
        (cx - 430, 845),
        (cx - 430, 905),
        (cx - 42, 795),
        (cx + 42, 795),
        (cx + 430, 905),
        (cx + 430, 845),
        (cx + 42, 650),
    ]
    # Estabilizadores de cola
    tail = [
        (cx - 22, 1210),
        (cx - 185, 1310),
        (cx - 185, 1345),
        (cx - 12, 1300),
        (cx + 12, 1300),
        (cx + 185, 1345),
        (cx + 185, 1310),
        (cx + 22, 1210),
    ]
    # Motores bajo alas
    for ex in (-185, 185):
        d.rounded_rectangle([cx + ex - 22, 720, cx + ex + 22, 835], radius=14, fill=(228, 232, 240), outline=plane_outline, width=4)
    d.polygon(wings, fill=plane_color, outline=plane_outline)
    d.polygon(tail, fill=plane_color, outline=plane_outline)
    d.polygon(fus, fill=plane_color, outline=plane_outline)
    # Parabrisas cabina
    d.polygon([(cx - 24, 445), (cx, 420), (cx + 24, 445), (cx + 18, 462), (cx - 18, 462)], fill=(25, 42, 84))

    f_foot = load_font(34, bold=True)
    draw_centered_text(d, w / 2, h - 55, "NÚCLEO ORIENTE · ANZOÁTEGUI", f_foot, (255, 242, 200))

    out = OUT_DIR / "poster_jefatura_iuac.png"
    img.save(out)
    return out


def gen_pizarra_notas_jefatura() -> Path:
    """2. Pizarra acrílica blanca con diagramas y anotaciones en marcador negro (03_jefatura_2.jpeg)."""
    w, h = 1600, 1100
    img = Image.new("RGB", (w, h), (244, 246, 248))
    d = ImageDraw.Draw(img)

    # Sutil degradado de brillo acrílico
    for y in range(0, h, 4):
        shade = int(242 + 6 * math.sin(y / h * math.pi))
        d.line([(0, y), (w, y)], fill=(shade, shade + 1, shade + 2), width=4)

    ink = (44, 48, 56)
    ink_light = (86, 92, 102)
    blue_ink = (38, 72, 135)
    f_hdr = load_font(32, bold=True)
    f_txt = load_font(24, bold=False)
    f_sm = load_font(20, bold=False)

    d.text((80, 75), "PLANIFICACIÓN ACADÉMICA · NÚCLEO ORIENTE", font=f_hdr, fill=ink)
    d.line([(80, 118), (780, 118)], fill=ink, width=3)

    # Organigrama izquierdo (flechas y nodos como en foto 03)
    d.rounded_rectangle([120, 175, 430, 245], radius=10, outline=ink, width=3)
    d.text((155, 196), "Jefatura de Núcleo", font=f_txt, fill=ink)
    d.line([(275, 245), (275, 340)], fill=ink, width=3)
    d.line([(150, 340), (490, 340)], fill=ink, width=3)
    for nx, lbl in ((150, "Docencia"), (320, "Control Est."), (490, "Aulas A-E")):
        d.line([(nx, 340), (nx, 390)], fill=ink, width=3)
        d.rounded_rectangle([nx - 75, 390, nx + 75, 445], radius=8, outline=ink_light, width=2)
        draw_centered_text(d, nx, 417, lbl, f_sm, ink)

    # Mapa conceptual central/derecho
    d.ellipse([740, 210, 1090, 330], outline=blue_ink, width=3)
    draw_centered_text(d, 915, 270, "Recuperación Planta Alta", f_txt, blue_ink)
    notes_r = [
        "• Aulas Alfa, Bravo, Charlie, Delta, Eco",
        "• Coordinación Académica (Docencia)",
        "• Horarios de Prácticas CTA / IMA / ICA",
        "• Registro de Matrícula y Asistencia",
        "• Coordinación BAER / INAC Anzoátegui",
    ]
    for i, line in enumerate(notes_r):
        d.text((730, 390 + i * 54), line, font=f_txt, fill=ink)

    # Cuadro inferior resumen
    d.rectangle([100, 620, 630, 940], outline=ink_light, width=2)
    d.text((125, 642), "DISTRIBUCIÓN DE ESPACIOS", font=f_txt, fill=ink)
    d.line([(125, 678), (600, 678)], fill=ink_light, width=2)
    rows = [
        "ALFA  : 16 puestos   |  BRAVO  : 20 puestos",
        "CHARLIE: 20 puestos  |  DELTA  : 11 puestos",
        "ECO   : 26 puestos   |  DEPÓSITOS 1 y 2",
        "OFICINAS: Jefatura + Coordinación Acad.",
    ]
    for i, r in enumerate(rows):
        d.text((125, 706 + i * 52), r, font=f_sm, fill=ink_light)

    # Lista inferior derecha
    d.rectangle([730, 700, 1480, 960], outline=ink_light, width=2)
    d.text((755, 720), "PENDIENTES OPERATIVOS:", font=f_txt, fill=ink)
    for i, txt in enumerate([
        "1. Verificación climatización A/C en aulas",
        "2. Inventario mobiliario y señalización",
        "3. Cronograma evaluaciones semestre actual",
    ]):
        d.text((755, 770 + i * 52), txt, font=f_sm, fill=ink)

    out = OUT_DIR / "pizarra_notas_jefatura.png"
    img.save(out)
    return out


def gen_cartelera_pasillo_ab() -> Path:
    """3. Cartelera institucional IUAC NÚCLEO ORIENTE (09_pasillo_alfa_bravo.jpeg)."""
    w, h = 1600, 1100
    img = Image.new("RGB", (w, h), (242, 244, 248))
    d = ImageDraw.Draw(img)

    # Marco azul marino con acento rojo lateral como en foto 09
    d.rectangle([0, 0, w, h], fill=(18, 52, 128))
    d.rectangle([28, 28, w - 28, h - 28], fill=(248, 249, 252))
    # Esquinas/bandas rojas
    d.rectangle([28, 28, w - 28, 175], fill=(192, 26, 36))
    d.rectangle([28, 175, w - 28, 192], fill=(18, 52, 128))
    d.rectangle([28, h - 68, w - 28, h - 28], fill=(18, 52, 128))

    f_hdr = load_font(86, bold=True)
    draw_centered_text(d, w / 2, 100, "IUAC — NÚCLEO ORIENTE", f_hdr, (255, 255, 255))

    # Hojas blancas de horarios y avisos fijadas con chinchetas
    sheets = [
        (75, 235, 510, 585, "HORARIOS AULA ALFA", ["07:30 - 09:00  Legislación Aérea", "09:15 - 10:45  Meteorología I", "11:00 - 12:30  Aerodinámica", "14:00 - 15:30  Inglés Técnico"]),
        (560, 235, 1035, 610, "HORARIOS AULA BRAVO", ["07:30 - 09:00  Navegación Aérea", "09:15 - 10:45  Tránsito Aéreo II", "11:00 - 12:30  Comunicaciones", "14:00 - 15:30  Sistemas Aeronave"]),
        (1085, 235, 1525, 575, "AVISO IMPORTANTE", ["Uso obligatorio de uniforme", "institucional en aulas y", "pasillos de Planta Alta.", "Coord. Académica IUAC"]),
        (95, 625, 615, 995, "CRONOGRAMA DE EXÁMENES", ["Semana 1: Parcial I (CTA / IMA)", "Semana 2: Parcial I (ICA / ETA)", "Semana 3: Prácticas Laboratorio", "Publicación de actas en Coord."]),
        (675, 645, 1135, 995, "NORMAS DE CONVIVENCIA", ["• Mantener aulas ordenadas", "• Cuidar pupitres y pizarras", "• Apagar A/C al salir", "• Reportar novedades"]),
        (1175, 615, 1515, 995, "CALENDARIO", ["Período Académico Vigente", "Inscripciones Regular", "Entrega de Notas", "Consejo de Núcleo"]),
    ]
    f_sh = load_font(28, bold=True)
    f_sl = load_font(22, bold=False)
    for x1, y1, x2, y2, title, lines in sheets:
        # Sombra sutil
        d.rectangle([x1 + 8, y1 + 8, x2 + 8, y2 + 8], fill=(210, 214, 222))
        d.rectangle([x1, y1, x2, y2], fill=(255, 255, 255), outline=(170, 178, 190), width=2)
        d.rectangle([x1, y1, x2, y1 + 52], fill=(232, 238, 248))
        draw_centered_text(d, 0.5 * (x1 + x2), y1 + 26, title, f_sh, (18, 46, 112))
        # Chinchetas rojas/azules
        d.ellipse([x1 + 14, y1 + 12, x1 + 30, y1 + 28], fill=(205, 32, 38))
        d.ellipse([x2 - 30, y1 + 12, x2 - 14, y1 + 28], fill=(205, 32, 38))
        for idx, ln in enumerate(lines):
            d.text((x1 + 24, y1 + 76 + idx * 54), ln, font=f_sl, fill=(45, 50, 60))

    f_ft = load_font(26, bold=True)
    draw_centered_text(d, w / 2, h - 48, "CARTELERA INFORMATIVA · COORDINACIÓN ACADÉMICA · ANZOÁTEGUI", f_ft, (240, 245, 255))

    out = OUT_DIR / "cartelera_pasillo_ab.png"
    img.save(out)
    return out


def gen_pizarra_tripode_ab() -> Path:
    """4. Cuadro de horarios sobre pizarra de trípode al fondo Sur de Pasillo AB (09_pasillo_alfa_bravo.jpeg)."""
    w, h = 1200, 850
    img = Image.new("RGB", (w, h), (245, 246, 248))
    d = ImageDraw.Draw(img)

    f_hdr = load_font(42, bold=True)
    f_col = load_font(26, bold=True)
    f_cell = load_font(22, bold=False)

    d.rectangle([0, 0, w, 105], fill=(24, 52, 108))
    draw_centered_text(d, w / 2, 52, "DISTRIBUCIÓN DIARIA DE AULAS — IUAC", f_hdr, (255, 255, 255))

    # Tabla de horarios
    x0, y0, x1, y1 = 50, 140, w - 50, h - 55
    cols = ["HORA", "ALFA", "BRAVO", "CHARLIE", "DELTA", "ECO"]
    n_cols = len(cols)
    cw = (x1 - x0) / n_cols
    rows = [
        ("07:30", "CTA-I", "IMA-II", "ICA-I", "ETA-I", "Práctica"),
        ("09:15", "Meteor.", "Nav. I", "Legisl.", "Inglés", "Cartogr."),
        ("11:00", "Aerod.", "Comun.", "Sist. A.", "Física", "Taller"),
        ("14:00", "CTA-II", "IMA-III", "ICA-II", "Tutoría", "Simulac."),
        ("15:45", "Semin.", "Segur.", "Operac.", "Repaso", "Reunión"),
    ]
    rh = (y1 - y0) / (len(rows) + 1)

    d.rectangle([x0, y0, x1, y0 + rh], fill=(224, 232, 244))
    for ci, cname in enumerate(cols):
        cx = x0 + (ci + 0.5) * cw
        draw_centered_text(d, cx, y0 + rh / 2, cname, f_col, (20, 42, 92))
        d.line([(x0 + ci * cw, y0), (x0 + ci * cw, y1)], fill=(120, 128, 140), width=2)
    d.line([(x1, y0), (x1, y1)], fill=(120, 128, 140), width=2)

    for ri, rvals in enumerate(rows):
        ry = y0 + (ri + 1) * rh
        d.line([(x0, ry), (x1, ry)], fill=(140, 146, 156), width=2)
        for ci, val in enumerate(rvals):
            cx = x0 + (ci + 0.5) * cw
            draw_centered_text(d, cx, ry + rh / 2, val, f_cell, (42, 48, 58))
    d.rectangle([x0, y0, x1, y1], outline=(50, 58, 72), width=3)

    out = OUT_DIR / "pizarra_tripode_ab.png"
    img.save(out)
    return out


def gen_banner_iuac_cuadrado() -> Path:
    """5. Pendón cuadrado blanco con logo IUAC y borde azul (15_aula_eco_2.jpg)."""
    w, h = 1024, 1024
    img = Image.new("RGB", (w, h), (250, 251, 253))
    d = ImageDraw.Draw(img)

    d.rectangle([24, 24, w - 24, h - 24], outline=(24, 54, 128), width=16)
    d.rectangle([48, 48, w - 48, h - 48], outline=(190, 28, 36), width=5)

    logo_p = find_logo()
    if logo_p is not None:
        logo = Image.open(logo_p).convert("RGBA")
        max_w, max_h = 820, 620
        ratio = min(max_w / logo.width, max_h / logo.height)
        nw, nh = int(logo.width * ratio), int(logo.height * ratio)
        logo = logo.resize((nw, nh), Image.Resampling.LANCZOS)
        img.paste(logo, ((w - nw) // 2, (h - nh) // 2 - 40), logo)
    else:
        f_big = load_font(220, bold=True)
        draw_centered_text(d, w / 2, h / 2 - 40, "IUAC", f_big, (198, 22, 32))

    f_ft = load_font(42, bold=True)
    draw_centered_text(d, w / 2, h - 130, "NÚCLEO ORIENTE · ANZOÁTEGUI", f_ft, (20, 44, 102))

    out = OUT_DIR / "banner_iuac_cuadrado.png"
    img.save(out)
    return out


def gen_lamina_amarilla_eco() -> Path:
    """6. Lámina didáctica aeronáutica vertical amarilla (15_aula_eco_2.jpg)."""
    w, h = 1024, 1400
    img = Image.new("RGB", (w, h), (242, 226, 152))
    d = ImageDraw.Draw(img)

    d.rectangle([28, 28, w - 28, h - 28], outline=(110, 64, 48), width=10)
    d.rectangle([28, 28, w - 28, 190], fill=(164, 42, 54))
    f_hdr = load_font(60, bold=True)
    draw_centered_text(d, w / 2, 108, "ALFABETO FONÉTICO Y SEÑALES", f_hdr, (255, 248, 220))

    # Dos columnas didácticas con tablas y gráficos técnicos
    f_sec = load_font(34, bold=True)
    f_txt = load_font(26, bold=False)
    items_l = [
        "A - ALFA", "B - BRAVO", "C - CHARLIE", "D - DELTA",
        "E - ECO", "F - FOXTROT", "G - GOLF", "H - HOTEL",
        "I - INDIA", "J - JULIETT", "K - KILO", "L - LIMA", "M - MIKE",
    ]
    items_r = [
        "N - NOVEMBER", "O - OSCAR", "P - PAPA", "Q - QUEBEC",
        "R - ROMEO", "S - SIERRA", "T - TANGO", "U - UNIFORM",
        "V - VICTOR", "W - WHISKEY", "X - X-RAY", "Y - YANKEE", "Z - ZULU",
    ]
    d.rectangle([64, 228, 492, 910], fill=(252, 245, 204), outline=(140, 118, 68), width=3)
    d.rectangle([532, 228, 960, 910], fill=(252, 245, 204), outline=(140, 118, 68), width=3)
    for i, it in enumerate(items_l):
        d.text((92, 252 + i * 48), it, font=f_txt, fill=(42, 40, 36))
    for i, it in enumerate(items_r):
        d.text((560, 252 + i * 48), it, font=f_txt, fill=(42, 40, 36))

    # Sección inferior: rosa de los vientos y pistas SVBC
    d.rectangle([64, 945, 960, 1330], fill=(252, 248, 220), outline=(140, 118, 68), width=3)
    d.text((95, 970), "CIRCUITO DE TRÁNSITO Y ORIENTACIÓN MAGNÉTICA", font=f_sec, fill=(140, 36, 44))
    cx, cy, r = 270, 1165, 115
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(36, 56, 108), width=4)
    d.line([(cx - r - 15, cy), (cx + r + 15, cy)], fill=(36, 56, 108), width=3)
    d.line([(cx, cy - r - 15), (cx, cy + r + 15)], fill=(36, 56, 108), width=3)
    for ang_deg in range(0, 360, 30):
        a = math.radians(ang_deg)
        d.line([(cx + (r - 12) * math.cos(a), cy + (r - 12) * math.sin(a)),
                (cx + r * math.cos(a), cy + r * math.sin(a))], fill=(36, 56, 108), width=3)
    # Diagrama de pistas SVBC (02/20 y 15/33)
    d.line([(520, 1265), (640, 1055)], fill=(48, 52, 60), width=18)
    d.line([(560, 1065), (860, 1245)], fill=(48, 52, 60), width=18)
    d.text((665, 1045), "RWY 02/20 · 15/33", font=f_txt, fill=(28, 42, 86))
    d.text((665, 1095), "SVBC BARCELONA", font=f_txt, fill=(140, 36, 44))
    d.text((665, 1145), "ELEV 26 FT · TWR 118.1", font=f_txt, fill=(45, 50, 58))

    out = OUT_DIR / "lamina_amarilla_eco.png"
    img.save(out)
    return out


def gen_aviso_alto_voltaje() -> Path:
    """7. Señal triangular amarilla de peligro eléctrico (11_aula_charlie_2.jpeg)."""
    w, h = 512, 512
    img = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(img)

    tri_out = [(256, 36), (476, 456), (36, 456)]
    tri_in = [(256, 80), (436, 430), (76, 430)]
    d.polygon(tri_out, fill=(20, 20, 22))
    d.polygon(tri_in, fill=(246, 206, 18))

    # Rayo eléctrico negro
    bolt = [
        (268, 152),
        (212, 286),
        (262, 286),
        (236, 398),
        (316, 254),
        (264, 254),
        (298, 152),
    ]
    d.polygon(bolt, fill=(18, 18, 20))

    out = OUT_DIR / "aviso_alto_voltaje.png"
    img.save(out)
    return out


def gen_salida_emergencia_verde() -> Path:
    """8. Señal verde ISO salida de emergencia con flecha (17_pasillo_1_principal.jpg, 19_bano_1.jpeg)."""
    w, h = 512, 512
    img = Image.new("RGB", (w, h), (16, 134, 68))
    d = ImageDraw.Draw(img)

    d.rectangle([16, 16, w - 16, h - 16], outline=(248, 252, 248), width=12)

    # Puerta blanca a la izquierda
    d.rectangle([58, 76, 190, 412], fill=(248, 252, 248))
    # Flecha blanca a la derecha superior
    d.polygon([(340, 122), (432, 122), (432, 156), (340, 156)], fill=(248, 252, 248))
    d.polygon([(346, 94), (274, 139), (346, 184)], fill=(248, 252, 248))

    # Figura humana corriendo hacia la puerta (verde sobre blanco y blanco sobre verde)
    # Cabeza
    d.ellipse([215, 138, 265, 188], fill=(248, 252, 248))
    # Torso inclinado
    d.polygon([(218, 204), (254, 214), (232, 314), (194, 304)], fill=(248, 252, 248))
    # Brazo izquierdo hacia puerta
    d.line([(215, 224), (150, 244), (124, 212)], fill=(16, 134, 68), width=22)
    d.line([(235, 224), (310, 264), (350, 240)], fill=(248, 252, 248), width=24)
    # Pierna izquierda hacia puerta
    d.line([(204, 306), (146, 368), (108, 392)], fill=(16, 134, 68), width=26)
    # Pierna derecha atrás
    d.line([(226, 308), (288, 356), (318, 414)], fill=(248, 252, 248), width=28)

    f_txt = load_font(44, bold=True)
    draw_centered_text(d, w / 2, 456, "SALIDA", f_txt, (248, 252, 248))

    out = OUT_DIR / "salida_emergencia_verde.png"
    img.save(out)
    return out


def gen_gnb_prohibiciones_pasillo() -> Path:
    """9. Placa vinotinto '<- GNB' + 4 pictogramas de prohibición 2x2 (18_pasillo_2_torre_antigua.jpeg)."""
    w, h = 900, 1050
    img = Image.new("RGB", (w, h), (238, 240, 242))
    d = ImageDraw.Draw(img)

    # Placa superior vinotinto GNB
    d.rectangle([20, 20, w - 20, 340], fill=(118, 22, 32), outline=(60, 12, 18), width=8)
    # Flecha verde apuntando a la izquierda
    d.polygon([(95, 180), (265, 85), (265, 132), (805, 132), (805, 228), (265, 228), (265, 275)], fill=(24, 148, 64))
    f_gnb = load_font(104, bold=True)
    draw_centered_text(d, 510, 180, "GNB", f_gnb, (252, 246, 198))

    # Cuadrícula 2x2 de prohibiciones debajo
    d.rectangle([30, 385, w - 30, h - 25], fill=(250, 251, 252), outline=(180, 184, 190), width=4)
    centers = [
        (250, 550, "NO ARMAS"),
        (650, 550, "NO FUMAR"),
        (250, 845, "NO CELULAR"),
        (650, 845, "NO COMER"),
    ]
    f_lbl = load_font(28, bold=True)
    for cx, cy, lbl in centers:
        r = 105
        # Icono negro interior simplificado
        d.rectangle([cx - 48, cy - 16, cx + 48, cy + 16], fill=(32, 34, 38))
        d.ellipse([cx - 22, cy - 36, cx + 22, cy + 36], fill=(42, 44, 48))
        # Círculo rojo + diagonal de prohibición
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(204, 24, 30), width=22)
        d.line([(cx - 72, cy - 72), (cx + 72, cy + 72)], fill=(204, 24, 30), width=22)
        draw_centered_text(d, cx, cy + 132, lbl, f_lbl, (38, 42, 48))

    out = OUT_DIR / "gnb_prohibiciones_pasillo.png"
    img.save(out)
    return out


def gen_cuadro_iuac_escalera() -> Path:
    """10. Letrero grande IUAC con subtítulo 'May. (Av) Miguel Rodríguez' (18_pasillo_2_torre_antigua.jpeg)."""
    w, h = 1600, 1020
    img = Image.new("RGB", (w, h), (244, 246, 248))
    d = ImageDraw.Draw(img)

    # Doble borde azul marino oscuro como en foto 18
    d.rectangle([10, 10, w - 10, h - 10], outline=(18, 32, 58), width=20)
    d.rectangle([38, 38, w - 38, h - 38], outline=(28, 48, 84), width=5)

    logo_p = find_logo()
    if logo_p is not None:
        logo = Image.open(logo_p).convert("RGBA")
        max_w, max_h = 1340, 720
        ratio = min(max_w / logo.width, max_h / logo.height)
        nw, nh = int(logo.width * ratio), int(logo.height * ratio)
        logo = logo.resize((nw, nh), Image.Resampling.LANCZOS)
        img.paste(logo, ((w - nw) // 2, 78), logo)
    else:
        f_big = load_font(310, bold=True)
        draw_centered_text(d, w / 2, 340, "IUAC", f_big, (192, 24, 32))
        f_sub = load_font(76, bold=True)
        draw_centered_text(d, w / 2, 600, "Instituto Universitario de Aeronáutica Civil", f_sub, (18, 40, 88))

    f_mig = load_font(54, bold=True)
    draw_centered_text(d, w / 2, h - 110, '“May. (Av) Miguel Rodríguez”', f_mig, (22, 38, 72))

    # 4 tornillos / tapas oscuras de fijación en las esquinas
    for sx in (76, w - 76):
        for sy in (76, h - 76):
            d.ellipse([sx - 18, sy - 18, sx + 18, sy + 18], fill=(32, 38, 46), outline=(140, 148, 156), width=3)

    out = OUT_DIR / "cuadro_iuac_escalera.png"
    img.save(out)
    return out


def gen_retrato_institucional_pasillo() -> Path:
    """11. Retrato enmarcado sobre fondo azul en muro Pasillo Principal (17_pasillo_1_principal.jpg)."""
    w, h = 600, 760
    img = Image.new("RGB", (w, h), (38, 118, 184))
    d = ImageDraw.Draw(img)

    # Degradado cielo institucional + suave halo central
    for y in range(h):
        f = y / h
        r = int(28 + 38 * (1.0 - f))
        g = int(96 + 56 * (1.0 - f))
        b = int(168 + 44 * (1.0 - f))
        d.line([(0, y), (w, y)], fill=(r, g, b))

    # Busto ceremonial (hombros oscuros, banda tricolor diagonal, cuello y rostro estilizado)
    cx = w // 2
    # Torso uniforme azul oscuro / negro
    d.polygon([(70, h), (115, 515), (cx - 65, 455), (cx + 65, 455), (485, 515), (530, h)], fill=(22, 32, 54))
    # Charreteras doradas
    d.rounded_rectangle([118, 495, 215, 535], radius=10, fill=(214, 174, 48), outline=(138, 102, 20), width=4)
    d.rounded_rectangle([385, 495, 482, 535], radius=10, fill=(214, 174, 48), outline=(138, 102, 20), width=4)
    # Banda tricolor Venezuela diagonal
    d.polygon([(195, 470), (240, 470), (445, h), (395, h)], fill=(232, 186, 22))
    d.polygon([(228, 470), (268, 470), (470, h), (430, h)], fill=(22, 62, 148))
    d.polygon([(260, 470), (296, 470), (496, h), (462, h)], fill=(184, 28, 36))
    # Cuello y cabeza
    d.rectangle([cx - 38, 385, cx + 38, 475], fill=(198, 152, 118))
    d.ellipse([cx - 88, 195, cx + 88, 415], fill=(208, 162, 128), outline=(145, 104, 78), width=3)
    # Cabello oscuro
    d.pieslice([cx - 92, 185, cx + 92, 345], start=180, end=360, fill=(36, 28, 24))
    # Borde interior blanco passe-partout
    d.rectangle([16, 16, w - 16, h - 16], outline=(242, 242, 238), width=14)

    out = OUT_DIR / "retrato_institucional_pasillo.png"
    img.save(out)
    return out


def _gen_cartel_puerta(filename: str, line1: str, line2: str = "", footer: str = "NÚCLEO ORIENTE") -> Path:
    """Genera cartel laminado blanco de puerta con flechas rojas verticales e insignia IUAC/INAC (fotos 04, 06, 09, 10, 12)."""
    w, h = 900, 640
    img = Image.new("RGB", (w, h), (248, 249, 251))
    d = ImageDraw.Draw(img)

    # Marco azul exterior del cartel laminado
    d.rounded_rectangle([26, 24, w - 26, h - 24], radius=24, fill=(250, 251, 253), outline=(28, 56, 128), width=10)

    # Dos flechas verticales rojas en los bordes laterales con punta de avión (rasgo exacto de fotos 04, 06, 10, 12)
    for ax in (88, w - 88):
        d.line([(ax, 100), (ax, h - 72)], fill=(182, 26, 36), width=10)
        d.polygon([(ax, 66), (ax - 22, 116), (ax, 104), (ax + 22, 116)], fill=(182, 26, 36))
        # Pequeñas alas laterales de la flecha
        d.polygon([(ax - 24, 134), (ax + 24, 134), (ax, 114)], fill=(182, 26, 36))

    # Mini texto INAC arriba izquierda
    f_inac = load_font(26, bold=True)
    d.text((126, 56), "INAC", font=f_inac, fill=(22, 68, 146))

    # Logo IUAC centrado en la franja superior
    logo_p = find_logo()
    if logo_p is not None:
        logo = Image.open(logo_p).convert("RGBA")
        max_w, max_h = 340, 150
        ratio = min(max_w / logo.width, max_h / logo.height)
        nw, nh = int(logo.width * ratio), int(logo.height * ratio)
        logo = logo.resize((nw, nh), Image.Resampling.LANCZOS)
        img.paste(logo, ((w - nw) // 2, 54), logo)
    else:
        f_iu = load_font(92, bold=True)
        draw_centered_text(d, w / 2, 125, "IUAC", f_iu, (186, 24, 34))

    # Texto principal del recinto
    if line2:
        f_m1 = load_font(84 if len(line1) <= 12 else 62, bold=True)
        f_m2 = load_font(74 if len(line2) <= 12 else 50, bold=True)
        draw_centered_text(d, w / 2, 315, line1, f_m1, (18, 34, 72))
        draw_centered_text(d, w / 2, 425, line2, f_m2, (28, 68, 142))
    else:
        f_m1 = load_font(104 if len(line1) <= 10 else 72, bold=True)
        draw_centered_text(d, w / 2, 355, line1, f_m1, (18, 34, 72))

    # Pie institucional en rojo
    f_ft = load_font(34, bold=True)
    draw_centered_text(d, w / 2, h - 68, footer, f_ft, (182, 26, 36))

    out = OUT_DIR / filename
    img.save(out)
    return out


def gen_cartel_puerta_restringido() -> Path:
    """18. Cartel 'SOLO PERSONAL AUTORIZADO' con icono de mano en puerta Norte Vestíbulo Norte (16_pasillo_delta_eco.jpeg)."""
    w, h = 800, 560
    img = Image.new("RGB", (w, h), (248, 249, 251))
    d = ImageDraw.Draw(img)

    d.rounded_rectangle([20, 20, w - 20, h - 20], radius=16, fill=(250, 251, 253), outline=(172, 28, 36), width=8)
    # Icono circular de prohibición izquierdo
    cx, cy, r = 185, 205, 92
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(196, 24, 32), width=18)
    d.rectangle([cx - 28, cy - 36, cx + 28, cy + 38], fill=(38, 42, 48))
    d.line([(cx - 64, cy - 64), (cx + 64, cy + 64)], fill=(196, 24, 32), width=16)

    f_iu = load_font(56, bold=True)
    f_t1 = load_font(52, bold=True)
    f_t2 = load_font(44, bold=True)
    draw_centered_text(d, 520, 155, "IUAC", f_iu, (186, 24, 34))
    draw_centered_text(d, 520, 235, "ACCESO RESTRINGIDO", load_font(34, bold=True), (24, 42, 86))
    draw_centered_text(d, w / 2, 375, "SOLO PERSONAL", f_t1, (176, 24, 32))
    draw_centered_text(d, w / 2, 445, "AUTORIZADO", f_t2, (24, 36, 62))

    out = OUT_DIR / "cartel_puerta_restringido.png"
    img.save(out)
    return out


def gen_aviso_vestibulo_norte() -> Path:
    """19. Hoja 'Aviso' en mocheta derecha de acceso a Vestíbulo Norte (16_pasillo_delta_eco.jpeg)."""
    w, h = 760, 960
    img = Image.new("RGB", (w, h), (246, 248, 251))
    d = ImageDraw.Draw(img)

    d.rectangle([28, 28, w - 28, h - 28], outline=(38, 62, 118), width=10)
    d.rectangle([50, 50, w - 50, h - 50], outline=(160, 172, 192), width=3)

    f_hdr = load_font(96, bold=True)
    draw_centered_text(d, w / 2, 155, "Aviso", f_hdr, (24, 42, 86))
    d.line([(120, 228), (w - 120, 228)], fill=(38, 62, 118), width=5)

    f_body = load_font(40, bold=False)
    lines = [
        "Se informa a los estudiantes",
        "y personal docente que las",
        "Aulas DELTA y ECO deben",
        "mantenerse cerradas y",
        "ordenadas al finalizar",
        "cada jornada académica.",
        "",
        "Coordinación Académica",
        "IUAC — Núcleo Oriente",
    ]
    for idx, ln in enumerate(lines):
        draw_centered_text(d, w / 2, 315 + idx * 62, ln, f_body, (38, 44, 56))

    out = OUT_DIR / "aviso_vestibulo_norte.png"
    img.save(out)
    return out


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    outputs = [
        gen_poster_jefatura_iuac(),
        gen_pizarra_notas_jefatura(),
        gen_cartelera_pasillo_ab(),
        gen_pizarra_tripode_ab(),
        gen_banner_iuac_cuadrado(),
        gen_lamina_amarilla_eco(),
        gen_aviso_alto_voltaje(),
        gen_salida_emergencia_verde(),
        gen_gnb_prohibiciones_pasillo(),
        gen_cuadro_iuac_escalera(),
        gen_retrato_institucional_pasillo(),
        _gen_cartel_puerta("cartel_puerta_coord.png", "DOCENCIA Y", "CONTROL DE ESTUDIOS", "NÚCLEO ORIENTE"),
        _gen_cartel_puerta("cartel_puerta_ab.png", "NÚCLEO ORIENTE", "BARCELONA", "AULAS ALFA · BRAVO"),
        _gen_cartel_puerta("cartel_puerta_alfa.png", "AULA", "ALFA", "NÚCLEO ORIENTE"),
        _gen_cartel_puerta("cartel_puerta_bravo.png", "AULA", "BRAVO", "NÚCLEO ORIENTE"),
        _gen_cartel_puerta("cartel_puerta_charlie.png", "AULA", "CHARLIE", "NÚCLEO ORIENTE"),
        _gen_cartel_puerta("cartel_puerta_delta.png", "AULA", "DELTA", "NÚCLEO ORIENTE"),
        gen_cartel_puerta_restringido(),
        gen_aviso_vestibulo_norte(),
    ]
    for p in outputs:
        assert p.exists() and p.stat().st_size > 1024, f"Textura inválida: {p}"
    print(f"[OK] Generadas {len(outputs)} texturas gráficas en: {OUT_DIR}")


if __name__ == "__main__":
    main()
