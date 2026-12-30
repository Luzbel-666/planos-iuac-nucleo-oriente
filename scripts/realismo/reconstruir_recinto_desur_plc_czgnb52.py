#!/usr/bin/env python3
"""
scripts/realismo/reconstruir_recinto_desur_plc_czgnb52.py

Reconstrucción fiel 1:1 del recinto DESUR Puerto La Cruz (DESUR-PLC / CZGNB-52,
Guardia Nacional Bolivariana) en ENU [221.0, 58.0] sustituyendo el bloque legacy
mal atribuido `M3_Ctx_Galpon_Orfa_SO` y `Realismo_Compuesto_Orfa_SO`.

Modos de ejecución:
  1) Solo texturas PIL (Python del sistema; Blender 3.6.23 no incluye Pillow):
       python scripts/realismo/reconstruir_recinto_desur_plc_czgnb52.py \
         --generate-textures-only \
         --spec "04_Trabajo en equipo/spec_desur_plc_czgnb52.json"

  2) Reconstrucción 3D idempotente en Blender 3.6.23 LTS:
       blender --background \
         "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend" \
         --python-exit-code 1 \
         --python "scripts/realismo/reconstruir_recinto_desur_plc_czgnb52.py" -- \
         --spec "04_Trabajo en equipo/spec_desur_plc_czgnb52.json" \
         --output "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend" \
         --report-json "renders/trabajo/00_realismo_qa/desur_plc_l10/build_desur_report.json"

Reglas inviolables:
  - NO sobrescribe maestros inmutables (safe_save_blend).
  - NO usa prefijo M3_Vehiculo_Via_* (Gate 6 = exactamente 14/14).
  - NO modifica los 9 LOCKED_MATERIALS ni objetos colindantes protegidos.
  - NO usa GeometryNodeRealizeInstances ni SUBSURF >= 2.
  - Aplica enforce_up_z_normals() a patios, brocales, losas, cubiertas y rayados.
  - Empaqueta las 2 texturas PIL en sRGB con extension='CLIP'.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import DEFAULT_PROTECTED_BLENDS, enforce_up_z_normals, safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_font  # noqa: E402

IMMUTABLE_EXTRA_BLENDS = {
    "10_MAESTRO_REALISMO_L4.blend",
    "10_MAESTRO_REALISMO_L8_OPT.blend",
    "10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend",
    "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend",
}

MURAL_REL_PATH = "escenas/assets/textures/desur_plc/mural_muro_nw_desur_plc_czgnb52.png"
PATIO_SIGN_REL_PATH = "escenas/assets/textures/desur_plc/muro_patio_desur_plc_cz52.png"
OFFICIAL_EMBLEMS_REL_DIR = "escenas/assets/textures/desur_plc/official_emblems"
ESCUDOS_SRC_REL_PATH = "escenas/assets/textures/interior_fachada/gnb_escudos_destacamento_521_2k.png"

LOCKED_MATERIALS = {
    "Pared_Estuco_Azul_Aviacion",
    "Int_Terrazzo_PB_Gris",
    "Int_Azul_Liso_PB",
    "Int_Techo_Blanco_Mate",
    "Int_Pared_Blanca_Satin",
    "Int_Zocalo_Gris_Medio",
    "Int_Terrazzo_Escalera_Claro",
    "Int_Gris_Tablero_Medio",
    "Int_Metal_Oscuro",
}


# ---------------------------------------------------------------------------
# Fase 1: Generación determinista de texturas PIL (solo Python del sistema)
# ---------------------------------------------------------------------------
def _load_font_pil(ImageFont: Any, preferred: tuple[str, ...], size: int) -> Any:
    fp = resolve_font(preferred)
    if fp is not None and fp.is_file():
        try:
            return ImageFont.truetype(str(fp), size)
        except Exception:
            pass
    return ImageFont.load_default()


def _extract_crest_rgba(src_img: Any, box_frac: tuple[float, float, float, float], out_size: tuple[int, int]) -> Any:
    """Extrae un escudo heráldico de la lámina 2x2 removiendo el fondo vinotinto plano."""
    from PIL import Image, ImageFilter

    sw, sh = src_img.size
    crop = src_img.crop((
        int(sw * box_frac[0]),
        int(sh * box_frac[1]),
        int(sw * box_frac[2]),
        int(sh * box_frac[3]),
    )).convert("RGBA")
    px = crop.load()
    cw, ch = crop.size
    # Muestrear color de fondo en esquinas interiores del recorte
    bg_samples = [px[4, 4][:3], px[cw - 5, 4][:3], px[4, ch - 5][:3], px[cw - 5, ch - 5][:3]]
    bg_r = sum(c[0] for c in bg_samples) / 4.0
    bg_g = sum(c[1] for c in bg_samples) / 4.0
    bg_b = sum(c[2] for c in bg_samples) / 4.0

    min_x, min_y, max_x, max_y = cw, ch, 0, 0
    # Protect interior of golden ribbon ("GUARDIA NACIONAL" text) from maroon cutout
    for y in range(ch):
        for x in range(cw):
            r, g, b, _ = px[x, y]
            # Remover fondo vinotinto oscuro y bordes grises exteriores de la tarjeta
            dist_bg = math.sqrt((r - bg_r) ** 2 + (g - bg_g) ** 2 + (b - bg_b) ** 2)
            in_ribbon_core = (0.76 * ch <= y <= 0.90 * ch) and (0.16 * cw <= x <= 0.84 * cw)
            is_maroon_bg = (not in_ribbon_core) and (r > g + 18) and (r > b + 16) and (dist_bg < 38.0) and (r < 130)
            is_border_gray = (abs(r - g) < 12 and abs(g - b) < 12 and r > 170 and (x < 18 or x > cw - 19 or y < 18 or y > ch - 19))
            if is_maroon_bg or is_border_gray:
                px[x, y] = (r, g, b, 0)
            else:
                alpha = 255 if (in_ribbon_core or not (r > g + 18 and r > b + 16) or dist_bg > 56.0) else int(255.0 * max(0.0, (dist_bg - 38.0) / 18.0))
                px[x, y] = (r, g, b, alpha)
                if alpha > 40:
                    if x < min_x:
                        min_x = x
                    if y < min_y:
                        min_y = y
                    if x > max_x:
                        max_x = x
                    if y > max_y:
                        max_y = y

    if max_x > min_x and max_y > min_y:
        pad = 6
        crop = crop.crop((
            max(0, min_x - pad),
            max(0, min_y - pad),
            min(cw, max_x + pad),
            min(ch, max_y + pad),
        ))

    # Escalar preservando aspecto dentro de out_size
    tw, th = out_size
    scale = min(tw / max(1, crop.width), th / max(1, crop.height))
    nw, nh = max(1, int(crop.width * scale)), max(1, int(crop.height * scale))
    resized = crop.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    canvas.paste(resized, ((tw - nw) // 2, (th - nh) // 2), resized)
    _ = ImageFilter
    return canvas


def _load_official_emblem_rgba(path: Path, out_size: tuple[int, int]) -> Any:
    """Carga un emblema oficial RGBA (Wikimedia Commons), recorta alpha vacío y escala con LANCZOS."""
    from PIL import Image

    img = Image.open(path).convert("RGBA")
    alpha = img.getchannel("A")
    bbox = alpha.getbbox()
    if bbox is not None:
        img = img.crop(bbox)
    tw, th = out_size
    scale = min(tw / max(1, img.width), th / max(1, img.height))
    nw, nh = max(1, int(img.width * scale)), max(1, int(img.height * scale))
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    canvas.paste(resized, ((tw - nw) // 2, (th - nh) // 2), resized)
    return canvas


def _build_waved_flag_panel(flag_path: Path, size: tuple[int, int]) -> Any:
    """Compone la Bandera oficial de Venezuela con onda pictórica suave para mural pintado."""
    from PIL import Image, ImageChops, ImageEnhance

    tw, th = size
    flag = Image.open(flag_path).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
    # Ligera modulación sinusoidal vertical para simular pliegue/mural real
    shade = Image.new("L", (tw, th), 235)
    sp = shade.load()
    for x in range(tw):
        t = x / max(1.0, float(tw - 1))
        wave_v = int(226 + 22 * math.sin(t * math.pi * 2.6 - 0.6))
        for y in range(th):
            sp[x, y] = wave_v
    flag_s = ImageChops.multiply(flag, shade.convert("RGB"))
    flag_s = ImageEnhance.Color(flag_s).enhance(0.88)
    flag_s = ImageEnhance.Brightness(flag_s).enhance(0.92)
    return flag_s


def _add_wall_weathering(img: Any, seed: int, basal_rgb: tuple[int, int, int], basal_frac: float = 0.22, speck_range: tuple[int, int] = (140, 195)) -> None:
    """Agrega grano de friso/estuco real, decoloración solar suave, escurridos de lluvia y suciedad basal."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    w, h = img.size
    rng = random.Random(seed)

    # Grano de estuco/friso en toda la pared para que no luzca como banner digital plano
    grain = Image.new("L", (w // 2, h // 2), 248)
    gp = grain.load()
    gw, gh = grain.size
    for gy in range(gh):
        for gx in range(gw):
            gp[gx, gy] = rng.randint(233, 255)
    grain_big = grain.resize((w, h), Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(0.8))
    img_rgb = ImageChops.multiply(img.convert("RGB"), grain_big.convert("RGB"))

    # Decoloración solar macro irregular
    macro = Image.new("L", (max(4, w // 48), max(4, h // 24)), 246)
    mp = macro.load()
    for my in range(macro.height):
        for mx in range(macro.width):
            mp[mx, my] = rng.randint(226, 255)
    macro_big = macro.resize((w, h), Image.Resampling.BICUBIC)
    img_rgb = ImageChops.multiply(img_rgb, macro_big.convert("RGB"))
    img.paste(img_rgb)

    px = img.load()
    y_start = int(h * (1.0 - basal_frac))
    for y in range(y_start, h):
        t = (y - y_start) / max(1.0, float(h - y_start))
        t2 = t * t * 0.72 + t * 0.28
        for x in range(w):
            r, g, b = px[x, y]
            mix = 0.56 * t2
            px[x, y] = (
                int(r * (1.0 - mix) + basal_rgb[0] * mix),
                int(g * (1.0 - mix) + basal_rgb[1] * mix),
                int(b * (1.0 - mix) + basal_rgb[2] * mix),
            )

    draw = ImageDraw.Draw(img, "RGBA")
    # Escurridos verticales tenues desde la albardilla superior
    for _ in range(130):
        sx = rng.randint(0, w - 1)
        sw = rng.randint(2, 11)
        sh = rng.randint(int(h * 0.08), int(h * 0.48))
        alpha = rng.randint(10, 26)
        draw.rectangle([sx, 14, sx + sw, 14 + sh], fill=(116, 110, 98, alpha))

    # Moteado fino de estuco y polvo basal
    for _ in range(4200):
        gx = rng.randint(0, w - 1)
        gy = rng.randint(int(h * 0.45), h - 1)
        rad = rng.randint(1, 2)
        c = rng.randint(speck_range[0], speck_range[1])
        draw.ellipse([gx, gy, gx + rad, gy + rad], fill=(c, c - 4, c - 10, rng.randint(18, 44)))


def generate_desur_textures(repo_root: Path) -> dict[str, str]:
    """Genera las 2 texturas PIL con emblemas OFICIALES reales de Wikimedia Commons."""
    from PIL import Image, ImageDraw, ImageFont

    mural_path = repo_root / MURAL_REL_PATH
    patio_path = repo_root / PATIO_SIGN_REL_PATH
    emb_dir = repo_root / OFFICIAL_EMBLEMS_REL_DIR
    mural_path.parent.mkdir(parents=True, exist_ok=True)

    ve_coat_p = emb_dir / "escudo_venezuela_oficial.png"
    gnb_emb_p = emb_dir / "escudo_gnb_oficial.png"
    if not gnb_emb_p.is_file():
        gnb_emb_p = emb_dir / "escudo_gnb_seal_respaldo.png"
    anz_emb_p = emb_dir / "escudo_anzoategui_oficial.png"
    ve_flag_p = emb_dir / "bandera_venezuela_oficial.png"

    missing = [str(p) for p in (ve_coat_p, gnb_emb_p, anz_emb_p, ve_flag_p) if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"Faltan emblemas oficiales descargados de Wikimedia: {missing}")

    # ------------------------------------------------------------------
    # 1) Mural exterior NW `mural_muro_nw_desur_plc_czgnb52.png` (3840x512)
    #    Ratio exacto 7.500:1 identico al quad 3D de 20.70 x 2.76 m (0 deformación 2D/3D).
    # ------------------------------------------------------------------
    w, h = 3840, 512
    base_white = (224, 221, 212)  # #E0DDD4 — encalado mate calibrado bajo AgX
    mural = Image.new("RGB", (w, h), base_white)
    draw = ImageDraw.Draw(mural, "RGBA")

    rng = random.Random(5201)
    for bay in range(3):
        x0 = int(bay * w / 3)
        x1 = int((bay + 1) * w / 3)
        delta = rng.randint(-4, 4)
        draw.rectangle(
            [x0, 16, x1, 464],
            fill=(base_white[0] + delta, base_white[1] + delta, base_white[2] + delta - 1, 255),
        )

    # Franja superior (albardilla) y zócalo vinotinto + filete ocre institucional
    draw.rectangle([0, 0, w, 16], fill=(42, 44, 48, 255))
    draw.rectangle([0, 466, w, h], fill=(92, 20, 26, 255))
    draw.rectangle([0, 454, w, 466], fill=(166, 130, 46, 255))

    font_sans_lg = _load_font_pil(ImageFont, ("arialbd.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf"), 74)
    font_sans_md = _load_font_pil(ImageFont, ("arialbd.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf"), 66)
    font_sans_sm = _load_font_pil(ImageFont, ("arialbd.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf"), 32)
    font_serif_xl = _load_font_pil(ImageFont, ("timesbd.ttf", "georgiab.ttf", "DejaVuSerif-Bold.ttf", "LiberationSerif-Bold.ttf"), 248)

    # Izquierda (este / P2): "DESTACAMENTO DE SEGURIDAD URBANA"
    draw.rectangle([68, 108, 86, 364], fill=(96, 20, 26, 255))
    draw.text((118, 118), "GUARDIA NACIONAL BOLIVARIANA", fill=(96, 20, 26, 255), font=font_sans_sm)
    draw.text((118, 174), "DESTACAMENTO DE", fill=(28, 30, 34, 255), font=font_sans_lg)
    draw.text((118, 258), "SEGURIDAD URBANA", fill=(28, 30, 34, 255), font=font_sans_md)
    draw.text((118, 340), "PUERTO LA CRUZ  ·  EDO. ANZOÁTEGUI", fill=(58, 62, 66, 255), font=font_sans_sm)

    # Centro: rótulo serif vinotinto gigante 'CZGNB-52' + escudo OFICIAL GNB sobre "52"
    cz_text = "CZGNB-52"
    bbox = draw.textbbox((0, 0), cz_text, font=font_serif_xl)
    tw = bbox[2] - bbox[0]
    cx0 = 1030 + max(0, (1530 - tw) // 2)
    draw.text((cx0 + 4, 128), cz_text, fill=(68, 14, 20, 48), font=font_serif_xl)
    draw.text((cx0, 124), cz_text, fill=(96, 18, 24, 255), font=font_serif_xl)

    gnb_mini = _load_official_emblem_rgba(gnb_emb_p, (96, 106))
    mural.paste(gnb_mini, (cx0 + tw - 178, 26), gnb_mini)

    # Línea verde institucional y subtítulo centrado
    draw.rectangle([1056, 382, 2550, 392], fill=(24, 68, 40, 255))
    sub_lbl = "COMANDO DE ZONA N° 52  ·  DESUR-PLC"
    sb = draw.textbbox((0, 0), sub_lbl, font=font_sans_sm)
    draw.text((1803 - (sb[2] - sb[0]) // 2, 404), sub_lbl, fill=(40, 44, 48, 255), font=font_sans_sm)

    # Derecha (oeste / P3): 3 paneles oficiales (Escudo Venezuela, Escudo GNB, Bandera VE + Escudo Anzoátegui)
    plaque_y0, plaque_y1 = 64, 422
    for px0 in (2626, 2948):
        draw.rounded_rectangle(
            [px0, plaque_y0, px0 + 296, plaque_y1],
            radius=18,
            fill=(232, 228, 218, 255),
            outline=(140, 108, 38, 195),
            width=4,
        )

    ve_coat = _load_official_emblem_rgba(ve_coat_p, (268, 314))
    gnb_full = _load_official_emblem_rgba(gnb_emb_p, (268, 314))
    mural.paste(ve_coat, (2640, 86), ve_coat)
    mural.paste(gnb_full, (2962, 86), gnb_full)

    # Panel derecho mural tricolor usando Bandera oficial de Venezuela + Escudo oficial de Anzoátegui
    mx0, my0, mx1, my1 = 3280, 62, 3784, 424
    mw, mh = mx1 - mx0, my1 - my0
    flag_panel = _build_waved_flag_panel(ve_flag_p, (mw - 10, mh - 10))
    draw.rectangle([mx0, my0, mx1, my1], fill=(92, 22, 28, 255))
    mural.paste(flag_panel, (mx0 + 5, my0 + 5))
    # Cartela circular PERFECTA (1:1) + Escudo oficial del Estado Anzoátegui
    anz_coat = _load_official_emblem_rgba(anz_emb_p, (186, 206))
    badge_cx, badge_cy, badge_r = mx0 + mw // 2, my0 + mh // 2 + 16, 118
    draw.ellipse(
        [badge_cx - badge_r, badge_cy - badge_r, badge_cx + badge_r, badge_cy + badge_r],
        fill=(235, 232, 224, 220),
        outline=(92, 22, 28, 235),
        width=5,
    )
    mural.paste(anz_coat, (badge_cx - 93, badge_cy - 103), anz_coat)
    draw.rectangle([mx0 + 5, my0 + 5, mx1 - 5, my0 + 42], fill=(24, 28, 34, 185))
    lbl_anz = "GNB  ·  ESTADO ANZOÁTEGUI"
    f_anz = _load_font_pil(ImageFont, ("arialbd.ttf", "DejaVuSans-Bold.ttf"), 25)
    ab = draw.textbbox((0, 0), lbl_anz, font=f_anz)
    draw.text((mx0 + (mw - (ab[2] - ab[0])) // 2, my0 + 10), lbl_anz, fill=(236, 232, 220, 255), font=f_anz)

    # Intemperismo realista de pintura sobre concreto — conservar 3840x512 (ratio exacto 7.5:1, CERO deformación)
    _add_wall_weathering(mural, seed=5201, basal_rgb=(172, 165, 149), basal_frac=0.22)
    mural.save(mural_path, "PNG", optimize=True)

    # ------------------------------------------------------------------
    # 2) Muro interior vinotinto `muro_patio_desur_plc_cz52.png` (1536x512)
    #    Ratio exacto 3.000:1 identico al quad 3D de 7.20 x 2.40 m (0 deformación 2D/3D).
    # ------------------------------------------------------------------
    pw, ph = 1536, 512
    patio = Image.new("RGB", (pw, ph), (92, 22, 28))  # #5C161C vinotinto institucional
    pd = ImageDraw.Draw(patio, "RGBA")

    pd.rectangle([0, 0, pw, 18], fill=(42, 44, 46, 255))
    pd.rectangle([0, ph - 36, pw, ph], fill=(60, 16, 22, 255))
    pd.rectangle([38, 32, pw - 38, ph - 50], outline=(221, 218, 208, 235), width=6)
    pd.rectangle([54, 46, pw - 54, ph - 64], outline=(194, 158, 62, 190), width=2)

    gnb_patio = _load_official_emblem_rgba(gnb_emb_p, (132, 146))
    patio.paste(gnb_patio, ((pw - 132) // 2, 56), gnb_patio)

    f_p1 = _load_font_pil(ImageFont, ("arialbd.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf"), 72)
    f_p2 = _load_font_pil(ImageFont, ("arialbd.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf"), 60)
    f_p3 = _load_font_pil(ImageFont, ("arialbd.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf"), 29)

    t1 = "COMANDO DE ZONA 52"
    b1 = pd.textbbox((0, 0), t1, font=f_p1)
    pd.text(((pw - (b1[2] - b1[0])) // 2, 214), t1, fill=(228, 225, 216, 255), font=f_p1)

    pd.rectangle([240, 300, pw - 240, 306], fill=(208, 168, 64, 235))

    t2 = "DESUR PUERTO LA CRUZ"
    b2 = pd.textbbox((0, 0), t2, font=f_p2)
    pd.text(((pw - (b2[2] - b2[0])) // 2, 324), t2, fill=(228, 225, 216, 255), font=f_p2)

    t3 = "GUARDIA NACIONAL BOLIVARIANA  ·  SEGURIDAD URBANA"
    b3 = pd.textbbox((0, 0), t3, font=f_p3)
    pd.text(((pw - (b3[2] - b3[0])) // 2, 402), t3, fill=(224, 198, 128, 240), font=f_p3)

    _add_wall_weathering(patio, seed=5202, basal_rgb=(62, 18, 22), basal_frac=0.14, speck_range=(56, 88))
    patio.save(patio_path, "PNG", optimize=True)

    return {
        "mural_muro_nw": str(mural_path),
        "muro_patio_cz52": str(patio_path),
        "official_emblems_used": [p.name for p in (ve_coat_p, gnb_emb_p, anz_emb_p, ve_flag_p)],
    }


# ---------------------------------------------------------------------------
# Utilidades geométricas 2D puras (sin bpy)
# ---------------------------------------------------------------------------
def _point_in_poly_2d(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        dy = yj - yi
        if abs(dy) > 1e-12 and ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / dy + xi):
            inside = not inside
        j = i
    return inside


def _dist_pt_seg_2d(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _dist_to_poly_boundary(px: float, py: float, poly: list[tuple[float, float]]) -> float:
    n = len(poly)
    return min(_dist_pt_seg_2d(px, py, poly[i][0], poly[i][1], poly[(i + 1) % n][0], poly[(i + 1) % n][1]) for i in range(n))


# ---------------------------------------------------------------------------
# Fase 2 & 3 (L10.2 Fotorrealismo): Reconstrucción 3D idempotente Blender 3.6.23
# ---------------------------------------------------------------------------
DESUR_MODEL_REL_DIR = "escenas/assets/models/desur_plc"
DESUR_TPL_ROLES = ("pickup_hilux", "tactical_4x4", "armored_4x4", "apc_ballena", "troop_truck")


def _set_bsdf_input(bsdf: Any, names: tuple[str, ...], val: Any) -> bool:
    for nm in names:
        if nm in bsdf.inputs:
            bsdf.inputs[nm].default_value = val
            return True
    return False


def _make_mix_rgba(
    nt: Any,
    blend_type: str = "MULTIPLY",
    fac: float = 1.0,
    loc: tuple[float, float] = (0.0, 0.0),
) -> tuple[Any, Any, Any, Any, Any]:
    """Crea nodo Mix RGBA compatible con Blender 3.6 y 4.5. Devuelve (node, fac_in, a_in, b_in, res_out)."""
    try:
        nd = nt.nodes.new("ShaderNodeMix")
        nd.data_type = "RGBA"
        nd.blend_type = blend_type
        nd.location = loc
        nd.inputs[0].default_value = fac
        rgba_in = [s for s in nd.inputs if s.type == "RGBA"]
        rgba_out = [s for s in nd.outputs if s.type == "RGBA"]
        return nd, nd.inputs[0], rgba_in[0], rgba_in[1], rgba_out[0]
    except Exception:
        nd = nt.nodes.new("ShaderNodeMixRGB")
        nd.blend_type = blend_type
        nd.location = loc
        nd.inputs["Fac"].default_value = fac
        return nd, nd.inputs["Fac"], nd.inputs["Color1"], nd.inputs["Color2"], nd.outputs["Color"]


def _find_img(bpy: Any, *candidates: str) -> Any | None:
    """Localiza una imagen ya presente en el .blend L9 sin duplicar datablocks (+0 MB VRAM)."""
    for nm in candidates:
        im = bpy.data.images.get(nm)
        if im is not None:
            return im
    low_cands = [c.lower() for c in candidates]
    for im in bpy.data.images:
        il = im.name.lower()
        for lc in low_cands:
            stem = lc.rsplit(".", 1)[0]
            if stem and stem in il:
                return im
    return None


def _get_or_create_mat(bpy: Any, name: str, builder: Callable[[Any], None]) -> Any:
    if name in LOCKED_MATERIALS:
        raise RuntimeError(f"PROHIBIDO modificar LOCKED_MATERIAL: {name}")
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    builder(mat)
    return mat


def _build_desur_materials(bpy: Any, repo_root: Path) -> dict[str, Any]:
    """Construye materiales 100% PBR reales reutilizando mapas 2K/4K ya empaquetados en L9 (+0 MB VRAM)."""
    mats: dict[str, Any] = {}

    def _base_bsdf(
        mat: Any,
        color: tuple[float, float, float],
        rough: float,
        metal: float = 0.0,
        spec: float = 0.45,
        coat: float = 0.0,
        coat_rough: float = 0.14,
    ) -> tuple[Any, Any, Any]:
        nt = mat.node_tree
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (760, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (400, 0)
        bsdf.inputs["Base Color"].default_value = (color[0], color[1], color[2], 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), spec)
        if coat > 0.0:
            _set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), coat)
            _set_bsdf_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), coat_rough)
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        return nt, bsdf, out

    def _uv_mapping(nt: Any, scale_xyz: tuple[float, float, float], loc: tuple[float, float] = (-1180, 0)) -> Any:
        tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (loc[0], loc[1])
        mp = nt.nodes.new("ShaderNodeMapping"); mp.location = (loc[0] + 190, loc[1])
        mp.inputs["Scale"].default_value = scale_xyz
        nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
        return mp.outputs["Vector"]

    def _tex_node(nt: Any, img: Any, vec_out: Any, loc: tuple[float, float], proj: str = "FLAT", ext: str = "REPEAT") -> Any:
        tx = nt.nodes.new("ShaderNodeTexImage"); tx.location = loc
        tx.image = img
        tx.projection = proj
        tx.extension = ext
        if vec_out is not None:
            nt.links.new(vec_out, tx.inputs["Vector"])
        return tx

    def _add_basal_dirt_and_ao(
        nt: Any,
        color_out: Any,
        *,
        z_top: float = 0.55,
        dirt_rgb: tuple[float, float, float] = (0.34, 0.31, 0.25),
        dirt_strength: float = 0.36,
        ao_dist: float = 1.4,
        ao_fac: float = 0.32,
        bevel_r: float = 0.0,
        normal_in: Any = None,
        bsdf: Any = None,
    ) -> Any:
        geom = nt.nodes.new("ShaderNodeNewGeometry"); geom.location = (-680, -480)
        sep = nt.nodes.new("ShaderNodeSeparateXYZ"); sep.location = (-480, -480)
        nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])
        n_d = nt.nodes.new("ShaderNodeTexNoise"); n_d.location = (-480, -640)
        n_d.inputs["Scale"].default_value = 0.65; n_d.inputs["Detail"].default_value = 5.0
        nt.links.new(geom.outputs["Position"], n_d.inputs["Vector"])
        mr_z = nt.nodes.new("ShaderNodeMapRange"); mr_z.location = (-260, -480)
        mr_z.clamp = True
        mr_z.inputs["From Min"].default_value = -0.04
        mr_z.inputs["From Max"].default_value = z_top
        mr_z.inputs["To Min"].default_value = dirt_strength
        mr_z.inputs["To Max"].default_value = 0.0
        nt.links.new(sep.outputs["Z"], mr_z.inputs["Value"])
        mul_d = nt.nodes.new("ShaderNodeMath"); mul_d.operation = "MULTIPLY"; mul_d.location = (-60, -520)
        nt.links.new(mr_z.outputs["Result"], mul_d.inputs[0])
        nt.links.new(n_d.outputs["Fac"], mul_d.inputs[1])
        _, f_in, a_in, b_in, dirt_res = _make_mix_rgba(nt, "MULTIPLY", 0.0, (90, 40))
        nt.links.new(mul_d.outputs["Value"], f_in)
        nt.links.new(color_out, a_in)
        b_in.default_value = (dirt_rgb[0], dirt_rgb[1], dirt_rgb[2], 1.0)

        ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.location = (60, -160)
        ao.samples = 8; ao.inputs["Distance"].default_value = ao_dist
        _, _, a2, b2, ao_res = _make_mix_rgba(nt, "MULTIPLY", ao_fac, (230, 80))
        nt.links.new(dirt_res, a2)
        nt.links.new(ao.outputs["AO"], b2)

        if bsdf is not None:
            if bevel_r > 0.0:
                bv = nt.nodes.new("ShaderNodeBevel"); bv.location = (180, -320)
                bv.samples = 4
                bv.inputs["Radius"].default_value = bevel_r
                if normal_in is not None:
                    nt.links.new(normal_in, bv.inputs["Normal"])
                nt.links.new(bv.outputs["Normal"], bsdf.inputs["Normal"])
            elif normal_in is not None:
                nt.links.new(normal_in, bsdf.inputs["Normal"])
        return ao_res

    def _build_pbr_tinted(
        mat: Any,
        *,
        diff_names: tuple[str, ...],
        rough_names: tuple[str, ...],
        nor_names: tuple[str, ...],
        ao_names: tuple[str, ...],
        tint: tuple[float, float, float],
        tint_mode: str = "MULTIPLY",
        tint_fac: float = 1.0,
        uv_scale: float = 1.0,
        rough_range: tuple[float, float] = (0.62, 0.88),
        nor_strength: float = 0.65,
        metal: float = 0.0,
        spec: float = 0.42,
        basal_z: float = 0.55,
        basal_strength: float = 0.38,
        ao_dist: float = 1.4,
        bevel_r: float = 0.0,
        macro_breakup: bool = True,
        extra_bitumen_fac: float = 0.0,
    ) -> None:
        nt, bsdf, _ = _base_bsdf(mat, tint, 0.5 * (rough_range[0] + rough_range[1]), metal, spec)
        vec = _uv_mapping(nt, (uv_scale, uv_scale, 1.0))

        im_d = _find_img(bpy, *diff_names)
        im_r = _find_img(bpy, *rough_names)
        im_n = _find_img(bpy, *nor_names)
        im_a = _find_img(bpy, *ao_names) if ao_names else None

        if im_d is not None:
            td = _tex_node(nt, im_d, vec, (-760, 260))
            col_cur = td.outputs["Color"]
        else:
            rgb = nt.nodes.new("ShaderNodeRGB"); rgb.location = (-760, 260)
            rgb.outputs[0].default_value = (tint[0], tint[1], tint[2], 1.0)
            col_cur = rgb.outputs[0]

        if tint_fac > 0.0 and im_d is not None:
            _, _, a_t, b_t, r_t = _make_mix_rgba(nt, tint_mode, tint_fac, (-460, 260))
            nt.links.new(col_cur, a_t)
            b_t.default_value = (tint[0], tint[1], tint[2], 1.0)
            col_cur = r_t

        if extra_bitumen_fac > 0.0:
            im_bit = _find_img(bpy, "bitumen_diff_2k.jpg")
            if im_bit is not None:
                v_b = _uv_mapping(nt, (uv_scale * 0.45, uv_scale * 0.45, 1.0), (-1180, 480))
                tb = _tex_node(nt, im_bit, v_b, (-760, 500))
                _, _, ab, bb, rb = _make_mix_rgba(nt, "MULTIPLY", extra_bitumen_fac, (-300, 320))
                nt.links.new(col_cur, ab); nt.links.new(tb.outputs["Color"], bb)
                col_cur = rb

        if im_a is not None:
            ta = _tex_node(nt, im_a, vec, (-760, 10))
            _, _, aa, ba, ra = _make_mix_rgba(nt, "MULTIPLY", 0.55, (-260, 140))
            nt.links.new(col_cur, aa); nt.links.new(ta.outputs["Color"], ba)
            col_cur = ra

        if macro_breakup:
            geom_m = nt.nodes.new("ShaderNodeNewGeometry"); geom_m.location = (-900, 580)
            n_m = nt.nodes.new("ShaderNodeTexNoise"); n_m.location = (-680, 580)
            n_m.inputs["Scale"].default_value = 0.22; n_m.inputs["Detail"].default_value = 5.0; n_m.inputs["Roughness"].default_value = 0.65
            nt.links.new(geom_m.outputs["Position"], n_m.inputs["Vector"])
            rmp = nt.nodes.new("ShaderNodeValToRGB"); rmp.location = (-460, 580)
            rmp.color_ramp.elements[0].position = 0.25; rmp.color_ramp.elements[0].color = (0.76, 0.74, 0.70, 1.0)
            rmp.color_ramp.elements[1].position = 0.80; rmp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
            nt.links.new(n_m.outputs["Fac"], rmp.inputs["Fac"])
            _, _, am, bm, rm = _make_mix_rgba(nt, "MULTIPLY", 0.52, (-120, 260))
            nt.links.new(col_cur, am); nt.links.new(rmp.outputs["Color"], bm)
            col_cur = rm

        # Roughness map -> MapRange
        if im_r is not None:
            tr = _tex_node(nt, im_r, vec, (-760, -220))
            mr = nt.nodes.new("ShaderNodeMapRange"); mr.location = (-260, -220)
            mr.inputs["To Min"].default_value = rough_range[0]
            mr.inputs["To Max"].default_value = rough_range[1]
            nt.links.new(tr.outputs["Color"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

        # Normal map
        nor_out = None
        if im_n is not None:
            tn = _tex_node(nt, im_n, vec, (-760, -450))
            nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (-260, -390)
            nm.inputs["Strength"].default_value = nor_strength
            nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
            nor_out = nm.outputs["Normal"]

        if basal_z > 0.0:
            col_final = _add_basal_dirt_and_ao(
                nt, col_cur,
                z_top=basal_z, dirt_strength=basal_strength,
                ao_dist=ao_dist, ao_fac=0.35, bevel_r=bevel_r,
                normal_in=nor_out, bsdf=bsdf,
            )
        else:
            ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.location = (-40, -80)
            ao.samples = 8; ao.inputs["Distance"].default_value = ao_dist
            _, _, a2, b2, col_final = _make_mix_rgba(nt, "MULTIPLY", 0.32, (160, 120))
            nt.links.new(col_cur, a2); nt.links.new(ao.outputs["AO"], b2)
            if nor_out is not None:
                nt.links.new(nor_out, bsdf.inputs["Normal"])
        nt.links.new(col_final, bsdf.inputs["Base Color"])

    def _build_concreto_patio_sw(mat: Any) -> None:
        nt, bsdf, _ = _base_bsdf(mat, (0.42, 0.40, 0.37), 0.85, 0.0, 0.34)
        v1 = _uv_mapping(nt, (0.14, 0.14, 1.0), (-1240, 120))
        v2 = _uv_mapping(nt, (0.06, 0.06, 1.0), (-1240, -260))
        im_sc_d = _find_img(bpy, "scuffed_cement_diff_2k.jpg")
        im_sc_r = _find_img(bpy, "scuffed_cement_rough_2k.jpg")
        im_sc_n = _find_img(bpy, "scuffed_cement_nor_gl_2k.jpg")
        im_gf_d = _find_img(bpy, "garage_floor_diff_2k.jpg")

        if im_sc_d is not None:
            td1 = _tex_node(nt, im_sc_d, v1, (-780, 260))
            c_cur = td1.outputs["Color"]
        else:
            rgb = nt.nodes.new("ShaderNodeRGB"); rgb.outputs[0].default_value = (0.42, 0.40, 0.37, 1.0)
            c_cur = rgb.outputs[0]

        if im_gf_d is not None:
            td2 = _tex_node(nt, im_gf_d, v2, (-780, 10))
            _, _, a_g, b_g, r_g = _make_mix_rgba(nt, "MIX", 0.36, (-460, 180))
            nt.links.new(c_cur, a_g); nt.links.new(td2.outputs["Color"], b_g)
            c_cur = r_g

        # Aclarar ligeramente concreto para coincidir con patio SW claro en ortho_z19.webp
        hsv = nt.nodes.new("ShaderNodeHueSaturation"); hsv.location = (-260, 180)
        hsv.inputs["Saturation"].default_value = 0.72
        hsv.inputs["Value"].default_value = 1.24
        nt.links.new(c_cur, hsv.inputs["Color"])

        # Juntas de dilatacion grandes de losas de 4.5 x 4.5 m
        tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-1040, -480)
        brk = nt.nodes.new("ShaderNodeTexBrick"); brk.location = (-780, -480)
        brk.offset = 0.0; brk.inputs["Scale"].default_value = 1.0
        brk.inputs["Brick Width"].default_value = 4.5; brk.inputs["Row Height"].default_value = 4.5
        brk.inputs["Mortar Size"].default_value = 0.012; brk.inputs["Mortar Smooth"].default_value = 0.35
        brk.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
        brk.inputs["Color2"].default_value = (0.93, 0.92, 0.90, 1.0)
        brk.inputs["Mortar"].default_value = (0.48, 0.46, 0.43, 1.0)
        nt.links.new(tc.outputs["Object"], brk.inputs["Vector"])

        _, _, aj, bj, rj = _make_mix_rgba(nt, "MULTIPLY", 0.65, (-60, 160))
        nt.links.new(hsv.outputs["Color"], aj); nt.links.new(brk.outputs["Color"], bj)

        ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.location = (-60, -80)
        ao.samples = 8; ao.inputs["Distance"].default_value = 1.8
        _, _, aa, ba, ra = _make_mix_rgba(nt, "MULTIPLY", 0.34, (140, 120))
        nt.links.new(rj, aa); nt.links.new(ao.outputs["AO"], ba)
        nt.links.new(ra, bsdf.inputs["Base Color"])

        if im_sc_r is not None:
            tr = _tex_node(nt, im_sc_r, v1, (-780, -240))
            mr = nt.nodes.new("ShaderNodeMapRange"); mr.location = (-260, -240)
            mr.inputs["To Min"].default_value = 0.72; mr.inputs["To Max"].default_value = 0.94
            nt.links.new(tr.outputs["Color"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

        bmp = nt.nodes.new("ShaderNodeBump"); bmp.location = (120, -260)
        bmp.inputs["Strength"].default_value = 0.14; bmp.inputs["Distance"].default_value = 0.015
        nt.links.new(brk.outputs["Fac"], bmp.inputs["Height"])
        if im_sc_n is not None:
            tn = _tex_node(nt, im_sc_n, v1, (-480, -400))
            nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (-160, -390)
            nm.inputs["Strength"].default_value = 0.55
            nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bmp.inputs["Normal"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    def _build_churuata_palma(mat: Any) -> None:
        nt, bsdf, _ = _base_bsdf(mat, (0.24, 0.18, 0.095), 0.92, 0.0, 0.22)
        im_gd_d = _find_img(bpy, "grass_dirt_grass_path_3_diff_2k.jpg")
        im_gd_n = _find_img(bpy, "grass_dirt_grass_path_3_nor_2k.jpg")
        tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-1040, 0)
        wv = nt.nodes.new("ShaderNodeTexWave"); wv.location = (-740, -120)
        wv.wave_type = "RINGS"; wv.rings_direction = "Z"
        wv.inputs["Scale"].default_value = 18.0; wv.inputs["Distortion"].default_value = 6.5; wv.inputs["Detail"].default_value = 8.0
        nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeValToRGB"); ramp.location = (-440, -120)
        ramp.color_ramp.elements[0].position = 0.20; ramp.color_ramp.elements[0].color = (0.14, 0.105, 0.052, 1.0)
        ramp.color_ramp.elements[1].position = 0.85; ramp.color_ramp.elements[1].color = (0.31, 0.23, 0.115, 1.0)
        nt.links.new(wv.outputs["Fac"], ramp.inputs["Fac"])
        c_cur = ramp.outputs["Color"]
        if im_gd_d is not None:
            td = _tex_node(nt, im_gd_d, tc.outputs["UV"], (-740, 200))
            _, _, a1, b1, r1 = _make_mix_rgba(nt, "MULTIPLY", 0.55, (-160, 120))
            nt.links.new(c_cur, a1); nt.links.new(td.outputs["Color"], b1)
            c_cur = r1
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.location = (-160, -200)
        ao.samples = 8; ao.inputs["Distance"].default_value = 0.9
        _, _, a2, b2, r2 = _make_mix_rgba(nt, "MULTIPLY", 0.45, (140, 80))
        nt.links.new(c_cur, a2); nt.links.new(ao.outputs["AO"], b2)
        nt.links.new(r2, bsdf.inputs["Base Color"])
        bmp = nt.nodes.new("ShaderNodeBump"); bmp.location = (120, -260)
        bmp.inputs["Strength"].default_value = 0.55; bmp.inputs["Distance"].default_value = 0.05
        nt.links.new(wv.outputs["Fac"], bmp.inputs["Height"])
        if im_gd_n is not None:
            tn = _tex_node(nt, im_gd_n, tc.outputs["UV"], (-460, -400))
            nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (-160, -390)
            nm.inputs["Strength"].default_value = 0.50
            nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bmp.inputs["Normal"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    def _build_image_mat(mat: Any, img_path: Path, rough_range: tuple[float, float], mult: float, stucco_scale: tuple[float, float]) -> None:
        nt, bsdf, _ = _base_bsdf(mat, (0.5, 0.5, 0.5), 0.80, 0.0, 0.34)
        if not img_path.is_file():
            raise FileNotFoundError(f"Falta textura PIL: {img_path}. Ejecute primero --generate-textures-only.")
        img = bpy.data.images.load(str(img_path), check_existing=True)
        img.name = img_path.name
        try:
            img.colorspace_settings.name = "sRGB"
        except Exception:
            pass
        if img.packed_file is None:
            img.pack()
        else:
            # Asegurar recarga si el archivo PIL cambio (L10.2 emblemas oficiales)
            try:
                img.unpack(method="REMOVE")
                img.filepath = str(img_path)
                img.reload()
                img.pack()
            except Exception:
                pass
        tx = nt.nodes.new("ShaderNodeTexImage"); tx.location = (-560, 180)
        tx.image = img
        tx.extension = "CLIP"
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.location = (-520, -100)
        ao.samples = 8; ao.inputs["Distance"].default_value = 1.4
        _, _, a_in, b_in, res1 = _make_mix_rgba(nt, "MULTIPLY", 1.0, (-220, 180))
        nt.links.new(tx.outputs["Color"], a_in)
        b_in.default_value = (mult, mult, mult, 1.0)
        _, _, a2, b2, res2 = _make_mix_rgba(nt, "MULTIPLY", 0.24, (60, 120))
        nt.links.new(res1, a2)
        nt.links.new(ao.outputs["AO"], b2)
        nt.links.new(res2, bsdf.inputs["Base Color"])

        # Relieve y rugosidad real de estuco sobre la pintura del mural
        v_st = _uv_mapping(nt, (stucco_scale[0], stucco_scale[1], 1.0), (-1180, -320))
        im_sn = _find_img(bpy, "white_stucco_02_nor_gl_2k.jpg")
        im_sr = _find_img(bpy, "white_stucco_02_rough_2k.jpg")
        if im_sr is not None:
            tr = _tex_node(nt, im_sr, v_st, (-560, -320))
            mr = nt.nodes.new("ShaderNodeMapRange"); mr.location = (-220, -280)
            mr.inputs["To Min"].default_value = rough_range[0]
            mr.inputs["To Max"].default_value = rough_range[1]
            nt.links.new(tr.outputs["Color"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
        if im_sn is not None:
            tn = _tex_node(nt, im_sn, v_st, (-560, -560))
            nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (-200, -480)
            nm.inputs["Strength"].default_value = 0.34
            nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    def _build_vidrio_arquitectonico(mat: Any) -> None:
        nt = mat.node_tree
        out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (640, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (80, 120)
        bsdf.inputs["Base Color"].default_value = (0.025, 0.048, 0.062, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.055
        bsdf.inputs["Metallic"].default_value = 0.12
        _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.85)
        _set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), 0.75)
        _set_bsdf_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.04)
        if "IOR" in bsdf.inputs:
            bsdf.inputs["IOR"].default_value = 1.52
        tr = nt.nodes.new("ShaderNodeBsdfTransparent"); tr.location = (80, -140)
        tr.inputs["Color"].default_value = (0.85, 0.88, 0.90, 1.0)
        lp = nt.nodes.new("ShaderNodeLightPath"); lp.location = (80, 320)
        mx = nt.nodes.new("ShaderNodeMixShader"); mx.location = (380, 40)
        nt.links.new(lp.outputs["Is Shadow Ray"], mx.inputs["Fac"])
        nt.links.new(bsdf.outputs["BSDF"], mx.inputs[1])
        nt.links.new(tr.outputs["BSDF"], mx.inputs[2])
        nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])

    # --- Asignación completa de materiales PBR ---
    mats["muro_blanco"] = _get_or_create_mat(
        bpy, "DESUR_Muro_Blanco_Encalado",
        lambda m: _build_pbr_tinted(
            m,
            diff_names=("white_stucco_02_diff_2k.jpg",),
            rough_names=("white_stucco_02_rough_2k.jpg",),
            nor_names=("white_stucco_02_nor_gl_2k.jpg",),
            ao_names=("white_stucco_02_ao_2k.jpg",),
            tint=(0.94, 0.92, 0.87), tint_mode="MIX", tint_fac=0.58,
            uv_scale=0.85, rough_range=(0.76, 0.92), nor_strength=0.28,
            basal_z=0.62, basal_strength=0.25, ao_dist=1.4, bevel_r=0.008,
        ),
    )
    mats["zocalo_rojo"] = _get_or_create_mat(
        bpy, "DESUR_Zocalo_Rojo_GNB",
        lambda m: _build_pbr_tinted(
            m,
            diff_names=("painted_plaster_wall_diff_2k.jpg",),
            rough_names=("painted_plaster_wall_rough_2k.jpg",),
            nor_names=("painted_plaster_wall_nor_gl_2k.jpg",),
            ao_names=("painted_plaster_wall_ao_2k.jpg",),
            tint=(0.27, 0.024, 0.020), tint_mode="MULTIPLY", tint_fac=0.92,
            uv_scale=0.42, rough_range=(0.66, 0.86), nor_strength=0.62,
            basal_z=0.34, basal_strength=0.36, ao_dist=1.2, bevel_r=0.006,
        ),
    )
    mats["techo_carbon"] = _get_or_create_mat(
        bpy, "DESUR_Techo_Carbon_Negro",
        lambda m: _build_pbr_tinted(
            m,
            diff_names=("corrugated_iron_diff_2k.jpg", "corrugated_iron_diffuse_2k.jpg"),
            rough_names=("corrugated_iron_rough_2k.jpg", "corrugated_iron_rough_2k.jpg.001"),
            nor_names=("corrugated_iron_nor_gl_2k.jpg",),
            ao_names=("corrugated_iron_ao_2k.jpg", "corrugated_iron_ao_2k.jpg.001"),
            tint=(0.13, 0.135, 0.145), tint_mode="MULTIPLY", tint_fac=0.95,
            uv_scale=0.45, rough_range=(0.54, 0.82), nor_strength=0.85,
            metal=0.28, spec=0.48, basal_z=0.0, ao_dist=2.0, extra_bitumen_fac=0.42,
        ),
    )
    mats["techo_gris_sw"] = _get_or_create_mat(
        bpy, "DESUR_Techo_Gris_SW",
        lambda m: _build_pbr_tinted(
            m,
            diff_names=("concrete_wall_008_diffuse_2k.jpg", "concrete_wall_008_diff_2k.jpg"),
            rough_names=("concrete_wall_008_rough_2k.jpg",),
            nor_names=("concrete_wall_008_nor_gl_2k.jpg",),
            ao_names=("concrete_wall_008_ao_2k.jpg",),
            tint=(0.68, 0.66, 0.62), tint_mode="MULTIPLY", tint_fac=0.9,
            uv_scale=0.28, rough_range=(0.74, 0.93), nor_strength=0.58,
            basal_z=0.0, ao_dist=2.5, extra_bitumen_fac=0.32,
        ),
    )
    mats["techo_terracota"] = _get_or_create_mat(
        bpy, "DESUR_Techo_Terracota_PBR",
        lambda m: _build_pbr_tinted(
            m,
            diff_names=("box_profile_metal_sheet_diffuse_2k.jpg", "corrugated_iron_diff_2k.jpg"),
            rough_names=("box_profile_metal_sheet_rough_2k.jpg", "corrugated_iron_rough_2k.jpg"),
            nor_names=("box_profile_metal_sheet_nor_gl_2k.jpg", "corrugated_iron_nor_gl_2k.jpg"),
            ao_names=(),
            tint=(0.48, 0.13, 0.072), tint_mode="MULTIPLY", tint_fac=0.90,
            uv_scale=0.55, rough_range=(0.50, 0.78), nor_strength=0.80,
            metal=0.20, spec=0.45, basal_z=0.0, ao_dist=1.6,
        ),
    )
    mats["brocal_amarillo"] = _get_or_create_mat(
        bpy, "DESUR_Brocal_Amarillo_PBR",
        lambda m: _build_pbr_tinted(
            m,
            diff_names=("painted_concrete_diff_2k.jpg",),
            rough_names=("painted_concrete_rough_2k.jpg.001", "painted_concrete_rough_2k.jpg"),
            nor_names=("painted_concrete_nor_gl_2k.jpg",),
            ao_names=("painted_concrete_ao_2k.jpg.001", "painted_concrete_ao_2k.jpg"),
            tint=(0.48, 0.32, 0.045), tint_mode="MULTIPLY", tint_fac=0.96,
            uv_scale=0.50, rough_range=(0.66, 0.88), nor_strength=0.55,
            basal_z=0.14, basal_strength=0.35, ao_dist=0.8,
        ),
    )
    mats["albardilla"] = _get_or_create_mat(bpy, "DESUR_Albardilla_Oscura", lambda m: _base_bsdf(m, (0.09, 0.095, 0.10), 0.72, 0.12, 0.40))
    mats["porton"] = _get_or_create_mat(bpy, "DESUR_Porton_Antracita", lambda m: _base_bsdf(m, (0.048, 0.052, 0.058), 0.36, 0.74, 0.55))
    mats["metal_galv"] = _get_or_create_mat(bpy, "DESUR_Metal_Galvanizado", lambda m: _base_bsdf(m, (0.42, 0.44, 0.46), 0.38, 0.84, 0.58))
    mats["tanque_azul"] = _get_or_create_mat(bpy, "DESUR_Tanque_Azul", lambda m: _base_bsdf(m, (0.032, 0.095, 0.22), 0.36, 0.0, 0.50, coat=0.28, coat_rough=0.22))
    mats["vidrio"] = _get_or_create_mat(bpy, "DESUR_Vidrio_Reflectivo_Oscuro", _build_vidrio_arquitectonico)
    mats["churuata_palma"] = _get_or_create_mat(bpy, "DESUR_Churuata_Palma_PBR", _build_churuata_palma)
    mats["patio_sw"] = _get_or_create_mat(bpy, "DESUR_Concreto_Patio_SW", _build_concreto_patio_sw)
    mats["mural_nw"] = _get_or_create_mat(bpy, "DESUR_Mural_NW_CZGNB52", lambda m: _build_image_mat(m, repo_root / MURAL_REL_PATH, (0.72, 0.90), 0.88, (8.0, 1.1)))
    mats["muro_patio"] = _get_or_create_mat(bpy, "DESUR_Muro_Patio_CZ52", lambda m: _build_image_mat(m, repo_root / PATIO_SIGN_REL_PATH, (0.72, 0.88), 0.92, (3.2, 1.1)))
    mats["foco_emisor"] = _get_or_create_mat(bpy, "DESUR_Foco_Blanco", lambda m: _base_bsdf(m, (0.75, 0.72, 0.65), 0.25, 0.0, 0.5))

    # Materiales existentes reutilizados directamente (0 MB VRAM extra)
    mats["patio_ne"] = bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR") or bpy.data.materials.get("M3_Asfalto_Vial_PBR")
    mats["asfalto_vial"] = bpy.data.materials.get("M3_Asfalto_Vial_PBR") or mats["patio_ne"]
    mats["acera_ext"] = bpy.data.materials.get("Ext_Acera_Concreto_Losas") or bpy.data.materials.get("Comedor_Acera_Concreto") or mats["patio_sw"]
    mats["brocal_ext"] = bpy.data.materials.get("BAER_Concreto_Lavado_Calido") or mats["acera_ext"]
    mats["tierra_ext"] = _get_or_create_mat(
        bpy, "DESUR_Tierra_Organica_PBR",
        lambda m: _build_pbr_tinted(
            m,
            diff_names=("rocky_trail_02_diff_2k.jpg", "grass_dirt_grass_path_3_diff_2k.jpg"),
            rough_names=("rocky_trail_02_rough_2k.jpg", "grass_dirt_grass_path_3_rough_2k.jpg"),
            nor_names=("rocky_trail_02_nor_gl_2k.jpg", "grass_dirt_grass_path_3_nor_gl_2k.jpg"),
            ao_names=(),
            tint=(0.56, 0.42, 0.30), tint_mode="MULTIPLY", tint_fac=0.85,
            uv_scale=0.35, rough_range=(0.82, 0.96), nor_strength=0.72,
            basal_z=0.0, ao_dist=1.2,
        ),
    )
    mats["madera"] = bpy.data.materials.get("Dep_Madera_Caney") or mats["techo_terracota"]
    mats["pintura_blanca"] = bpy.data.materials.get("M3_Pintura_Blanca") or mats["muro_blanco"]
    mats["gnb_verde"] = bpy.data.materials.get("Franja_GNB_Verde") or mats["zocalo_rojo"]
    mats["bandera_ve"] = bpy.data.materials.get("M4_SENIAT_Bandera_VE") or bpy.data.materials.get("Mat_Bandera_Venezuela")
    return mats


# ---------------------------------------------------------------------------
# Helpers BMesh / Malla y Geometría Exterior
# ---------------------------------------------------------------------------
def _finish_mesh_obj(
    bpy: Any,
    bmesh: Any,
    bm: Any,
    name: str,
    col: Any,
    mats: list[Any],
    *,
    up_z_mid: float | None = None,
    do_up_z: bool = False,
    uv_scale: float | None = 0.25,
) -> Any:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if do_up_z:
        enforce_up_z_normals(bm, z_mid=up_z_mid)
    if uv_scale is not None:
        uv_l = bm.loops.layers.uv.verify()
        for f in bm.faces:
            f.normal_update()
            nrm = f.normal
            for lp in f.loops:
                co = lp.vert.co
                if abs(nrm.z) >= 0.65:
                    lp[uv_l].uv = (co.x * uv_scale, co.y * uv_scale)
                elif abs(nrm.x) >= abs(nrm.y):
                    lp[uv_l].uv = (co.y * uv_scale, co.z * uv_scale)
                else:
                    lp[uv_l].uv = (co.x * uv_scale, co.z * uv_scale)
    bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        if m is not None:
            me.materials.append(m)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def _add_box(bm: Any, bmesh: Any, center: tuple[float, float, float], size: tuple[float, float, float], rot_z: float = 0.0, rot_x: float = 0.0, mat_idx: int = 0) -> None:
    from mathutils import Matrix

    m = Matrix.Translation(center) @ Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Rotation(rot_x, 4, "X") @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx


def _add_oriented_seg_box(
    bm: Any,
    bmesh: Any,
    p0: tuple[float, float],
    p1: tuple[float, float],
    width: float,
    z0: float,
    z1: float,
    mat_idx: int = 0,
    perp_off: float = 0.0,
) -> None:
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    ln = math.hypot(dx, dy)
    if ln < 1e-4:
        return
    ang = math.atan2(dy, dx)
    nx, ny = -dy / ln, dx / ln
    cx = 0.5 * (p0[0] + p1[0]) + nx * perp_off
    cy = 0.5 * (p0[1] + p1[1]) + ny * perp_off
    cz = 0.5 * (z0 + z1)
    _add_box(bm, bmesh, (cx, cy, cz), (ln, width, z1 - z0), rot_z=ang, mat_idx=mat_idx)


def _add_cylinder(bm: Any, bmesh: Any, center: tuple[float, float, float], r_bot: float, r_top: float, height: float, segments: int = 12, mat_idx: int = 0, rot_x: float = 0.0, rot_y: float = 0.0, rot_z: float = 0.0) -> None:
    from mathutils import Matrix

    m = Matrix.Translation(center) @ Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Rotation(rot_y, 4, "Y") @ Matrix.Rotation(rot_x, 4, "X")
    res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segments, radius1=r_bot, radius2=r_top, depth=height, matrix=m)
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx


def _create_slab(bpy: Any, bmesh: Any, col: Any, name: str, poly_xy: list[tuple[float, float]], z_bot: float, z_top: float, mat: Any, uv_scale: float = 0.25) -> Any:
    bm = bmesh.new()
    top_v = [bm.verts.new((float(x), float(y), z_top)) for x, y in poly_xy]
    bot_v = [bm.verts.new((float(x), float(y), z_bot)) for x, y in poly_xy]
    f_top = bm.faces.new(top_v)
    f_bot = bm.faces.new(list(reversed(bot_v)))
    n = len(poly_xy)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot_v[i], bot_v[j], top_v[j], top_v[i]))
    bmesh.ops.triangulate(bm, faces=[f_top, f_bot], quad_method="BEAUTY", ngon_method="EAR_CLIP")
    return _finish_mesh_obj(
        bpy, bmesh, bm, name, col, [mat],
        do_up_z=True, up_z_mid=0.5 * (z_bot + z_top), uv_scale=uv_scale,
    )


def _signed_area_2d(poly_xy: list[tuple[float, float]]) -> float:
    n = len(poly_xy)
    return 0.5 * sum(poly_xy[i][0] * poly_xy[(i + 1) % n][1] - poly_xy[(i + 1) % n][0] * poly_xy[i][1] for i in range(n))


def _create_sloped_slab(
    bpy: Any,
    bmesh: Any,
    col: Any,
    name: str,
    poly_xy: list[tuple[float, float]],
    z_top_fn: Callable[[float, float], float],
    thickness_m: float,
    mat: Any,
    uv_scale: float = 0.25,
    up_z_mid: float | None = None,
) -> Any:
    pts = list(poly_xy)
    if _signed_area_2d(pts) < 0.0:
        pts.reverse()
    bm = bmesh.new()
    top_zs = [float(z_top_fn(float(x), float(y))) for x, y in pts]
    bot_zs = [zt - float(thickness_m) for zt in top_zs]
    top_v = [bm.verts.new((float(x), float(y), zt)) for (x, y), zt in zip(pts, top_zs)]
    bot_v = [bm.verts.new((float(x), float(y), zb)) for (x, y), zb in zip(pts, bot_zs)]
    f_top = bm.faces.new(top_v)
    f_bot = bm.faces.new(list(reversed(bot_v)))
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot_v[i], bot_v[j], top_v[j], top_v[i]))
    bmesh.ops.triangulate(bm, faces=[f_top, f_bot], quad_method="BEAUTY", ngon_method="EAR_CLIP")
    mid_z = up_z_mid if up_z_mid is not None else 0.5 * (max(bot_zs) + min(top_zs))
    return _finish_mesh_obj(
        bpy, bmesh, bm, name, col, [mat],
        do_up_z=True, up_z_mid=mid_z, uv_scale=uv_scale,
    )


def _add_curb_ring_to_bm(
    bm: Any,
    bmesh: Any,
    pts_xy: list[tuple[float, float]],
    closed: bool,
    width: float,
    z_bot: float,
    z_top: float,
    mat_idx: int = 0,
    chamfer: float = 0.0,
) -> None:
    n = len(pts_xy)
    segs = n if closed else n - 1
    for i in range(segs):
        j = (i + 1) % n
        if chamfer > 0.0:
            _add_oriented_seg_box(bm, bmesh, pts_xy[i], pts_xy[j], width, z_bot, z_top - chamfer, mat_idx=mat_idx)
            _add_oriented_seg_box(bm, bmesh, pts_xy[i], pts_xy[j], max(0.06, width - chamfer * 1.4), z_top - chamfer, z_top, mat_idx=mat_idx)
        else:
            _add_oriented_seg_box(bm, bmesh, pts_xy[i], pts_xy[j], width, z_bot, z_top, mat_idx=mat_idx)


def _filter_pointcloud_mesh(bpy: Any, obj: Any, keep_fn: Callable[[Any], bool]) -> int:
    if obj is None or obj.type != "MESH" or obj.data is None:
        return 0
    me = obj.data
    n = len(me.vertices)
    if n == 0 or len(me.polygons) > 0:
        return 0
    mw = obj.matrix_world
    keep_idx = [i for i, v in enumerate(me.vertices) if keep_fn(mw @ v.co)]
    removed = n - len(keep_idx)
    if removed == 0:
        return 0
    coords = [tuple(me.vertices[i].co) for i in keep_idx]
    saved_attrs: list[tuple[str, str, str, list[Any]]] = []
    for attr in me.attributes:
        if attr.domain != "POINT" or attr.name.startswith(".") or attr.name == "position":
            continue
        dt = attr.data_type
        if dt in ("FLOAT", "INT", "INT8", "BOOLEAN"):
            saved_attrs.append((attr.name, dt, "value", [attr.data[i].value for i in keep_idx]))
        elif dt == "FLOAT_VECTOR":
            saved_attrs.append((attr.name, dt, "vector", [c for i in keep_idx for c in tuple(attr.data[i].vector)]))
        elif dt == "FLOAT2":
            saved_attrs.append((attr.name, dt, "vector", [c for i in keep_idx for c in tuple(attr.data[i].vector)[:2]]))
        elif dt in ("FLOAT_COLOR", "BYTE_COLOR"):
            saved_attrs.append((attr.name, dt, "color", [c for i in keep_idx for c in tuple(attr.data[i].color)]))
    mats = list(me.materials)
    me_name = me.name
    old_me = me
    new_me = bpy.data.meshes.new(me_name + "_tmp")
    new_me.from_pydata(coords, [], [])
    for m in mats:
        new_me.materials.append(m)
    for name, dt, prop, vals in saved_attrs:
        na = new_me.attributes.new(name, dt, "POINT")
        if vals:
            na.data.foreach_set(prop, vals)
    new_me.update()
    obj.data = new_me
    if old_me.users == 0:
        bpy.data.meshes.remove(old_me)
    new_me.name = me_name
    return removed


def _link_collection_instance(
    bpy: Any,
    col_target: Any,
    name: str,
    tpl_name: str,
    loc: tuple[float, float, float],
    rot_z_rad: float,
    scale: float | tuple[float, float, float],
) -> Any:
    tpl = bpy.data.collections.get(tpl_name)
    if tpl is None:
        return None
    em = bpy.data.objects.new(name, None)
    em.instance_type = "COLLECTION"
    em.instance_collection = tpl
    em.location = loc
    em.rotation_euler = (0.0, 0.0, rot_z_rad)
    em.scale = (scale, scale, scale) if isinstance(scale, (int, float)) else scale
    col_target.objects.link(em)
    return em


def _build_image_panel_quad(
    bpy: Any,
    bmesh: Any,
    col: Any,
    name: str,
    p_left: tuple[float, float],
    p_right: tuple[float, float],
    z_bot: float,
    z_top: float,
    mat: Any,
) -> tuple[Any, tuple[float, float, float]]:
    bm = bmesh.new()
    v0 = bm.verts.new((p_left[0], p_left[1], z_bot))
    v1 = bm.verts.new((p_right[0], p_right[1], z_bot))
    v2 = bm.verts.new((p_right[0], p_right[1], z_top))
    v3 = bm.verts.new((p_left[0], p_left[1], z_top))
    f = bm.faces.new((v0, v1, v2, v3))
    uv_l = bm.loops.layers.uv.verify()
    for lp, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        lp[uv_l].uv = uv
    f.normal_update()
    nrm = (round(f.normal.x, 4), round(f.normal.y, 4), round(f.normal.z, 4))
    bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj, nrm


def _import_desur_vehicle_templates(bpy: Any, repo_root: Path) -> dict[str, Any]:
    """Importa las 5 plantillas BlenderKit saneadas sin vincularlas a SEC_09 (identico a _Tpl_M3_suv_blanco)."""
    # Limpiar cualquier coleccion legacy _Tpl_DESUR_PLC_Inst o _Tpl_DESUR_<role> previa
    legacy_root = bpy.data.collections.get("_Tpl_DESUR_PLC_Inst")
    if legacy_root is not None:
        for ch in list(legacy_root.children):
            for o in list(ch.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.collections.remove(ch)
        for o in list(legacy_root.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(legacy_root)

    for role in DESUR_TPL_ROLES:
        old_c = bpy.data.collections.get(f"_Tpl_DESUR_{role}")
        if old_c is not None:
            for o in list(old_c.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.collections.remove(old_c)

    loaded: dict[str, Any] = {}
    mdir = repo_root / DESUR_MODEL_REL_DIR
    for role in DESUR_TPL_ROLES:
        bp = mdir / f"desur_tpl_{role}.blend"
        if not bp.is_file():
            continue
        with bpy.data.libraries.load(str(bp), link=False) as (df, dt):
            dt.collections = [c for c in df.collections if c.startswith("TPL_")]
        for col in dt.collections:
            if col is None:
                continue
            col.name = f"_Tpl_DESUR_{role}"
            # Critico: mantener hide_render=False / hide_viewport=False y SIN parent en SEC_09
            # para que Empty.instance_collection emita instancias en depsgraph (igual a _Tpl_M3_suv_blanco).
            col.hide_viewport = False
            col.hide_render = False
            for o in col.objects:
                o.hide_viewport = False
                o.hide_render = False
            loaded[role] = col
    return loaded


def _inset_poly_2d(poly: list[tuple[float, float]], dist: float) -> list[tuple[float, float]]:
    """Inset conservador de un polígono convexo/cuasi-convexo hacia su centroide/normales internas."""
    n = len(poly)
    area2 = sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1] for i in range(n))
    sign = 1.0 if area2 >= 0 else -1.0
    # Desplazar cada arista hacia adentro y hallar intersección de pares consecutivos
    lines = []
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        dx, dy = bx - ax, by - ay
        ln = max(1e-6, math.hypot(dx, dy))
        nx, ny = (-dy / ln) * sign, (dx / ln) * sign
        lines.append((ax + nx * dist, ay + ny * dist, dx / ln, dy / ln))
    out = []
    for i in range(n):
        px, py, vx, vy = lines[(i - 1) % n]
        qx, qy, wx, wy = lines[i]
        det = vx * wy - vy * wx
        if abs(det) < 1e-4:
            out.append((qx, qy))
        else:
            t = ((qx - px) * wy - (qy - py) * wx) / det
            out.append((px + t * vx, py + t * vy))
    return out


# ---------------------------------------------------------------------------
# Sub-módulos arquitectónicos detallados A..G
# ---------------------------------------------------------------------------
def _build_gate_leaves(
    bpy: Any,
    bmesh: Any,
    col: Any,
    name: str,
    p0: tuple[float, float],
    p1: tuple[float, float],
    z_bot: float,
    z_top: float,
    mat_metal: Any,
    mat_pil: Any,
    open_leaf_deg: float = 0.0,
) -> Any:
    """Portón doble industrial antracita con columnas de anclaje, diagonales, zócalo ciego y lamas."""
    from mathutils import Matrix

    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    width = math.hypot(dx, dy)
    ang = math.atan2(dy, dx)
    leaf_w = width * 0.5 - 0.05
    h = z_top - z_bot
    bm = bmesh.new()

    # Columnas reforzadas de anclaje (mat_idx=1)
    for px, py in (p0, p1):
        _add_box(bm, bmesh, (px, py, 0.5 * (z_bot + z_top + 0.14)), (0.42, 0.42, h + 0.18), rot_z=ang, mat_idx=1)
        _add_box(bm, bmesh, (px, py, z_top + 0.16), (0.50, 0.50, 0.09), rot_z=ang, mat_idx=0)
    # Riel guía inferior
    _add_oriented_seg_box(bm, bmesh, p0, p1, 0.10, z_bot - 0.02, z_bot + 0.03, mat_idx=0)

    def _add_leaf(hinge_xy: tuple[float, float], dir_sign: float, extra_rot_rad: float) -> None:
        m_hinge = Matrix.Translation((hinge_xy[0], hinge_xy[1], 0.0)) @ Matrix.Rotation(ang + extra_rot_rad, 4, "Z")
        def _lbox(lx: float, ly: float, lz: float, sx: float, sy: float, sz: float, ry: float = 0.0) -> None:
            m = m_hinge @ Matrix.Translation((lx, ly, lz)) @ Matrix.Rotation(ry, 4, "Y") @ Matrix.Diagonal((sx, sy, sz, 1.0))
            res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
            vs = set(res["verts"])
            for f in bm.faces:
                if all(v in vs for v in f.verts):
                    f.material_index = 0

        # Bastidor + plancha inferior anti-impacto
        for rz in (z_bot + 0.07, z_bot + 0.58, 0.5 * (z_bot + z_top), z_top - 0.07):
            _lbox(dir_sign * leaf_w * 0.5, 0.0, rz, leaf_w, 0.075, 0.07)
        _lbox(dir_sign * leaf_w * 0.5, 0.0, z_bot + 0.32, leaf_w - 0.08, 0.03, 0.46)
        for lx in (0.04, leaf_w - 0.04):
            _lbox(dir_sign * lx, 0.0, 0.5 * (z_bot + z_top), 0.085, 0.085, h)
        # Diagonal de refuerzo
        diag_len = math.hypot(leaf_w - 0.2, h - 0.7)
        diag_ang = math.atan2(h - 0.7, leaf_w - 0.2) * (-dir_sign)
        _lbox(dir_sign * leaf_w * 0.5, 0.0, z_bot + 0.58 + (h - 0.7) * 0.5, diag_len, 0.045, 0.045, ry=diag_ang)
        # Lamas verticales cada 0.13 m
        s = 0.13
        while s < leaf_w - 0.08:
            _lbox(dir_sign * s, 0.0, z_bot + 0.58 + (h - 0.66) * 0.5, 0.028, 0.042, h - 0.68)
            s += 0.13

    _add_leaf(p0, +1.0, 0.0)
    _add_leaf(p1, -1.0, -math.radians(open_leaf_deg))
    return _finish_mesh_obj(bpy, bmesh, bm, name, col, [mat_metal, mat_pil], uv_scale=0.5)


def _build_articulated_building(
    bpy: Any,
    bmesh: Any,
    col: Any,
    name: str,
    verts_xy: list[tuple[float, float]],
    z_floor: float,
    wall_h: float,
    zocalo_h: float,
    fascia_h: float,
    mats: list[Any],  # [0]=muro_blanco, [1]=zocalo_rojo, [2]=fascia_roja, [3]=techo, [4]=metal_galv
    *,
    ridge_boost: float = 0.0,
    overhang_m: float = 0.0,
    parapet_h: float = 0.0,
    add_gutters: bool = True,
) -> Any:
    from mathutils import Vector  # type: ignore
    from mathutils.geometry import tessellate_polygon  # type: ignore

    bm = bmesh.new()
    pts_ccw = [(float(x), float(y)) for x, y in verts_xy]
    n = len(pts_ccw)
    area2 = sum(
        pts_ccw[i][0] * pts_ccw[(i + 1) % n][1] - pts_ccw[(i + 1) % n][0] * pts_ccw[i][1]
        for i in range(n)
    )
    if area2 < 0.0:
        pts_ccw.reverse()

    z_levels = [z_floor - 0.18, z_floor + zocalo_h, z_floor + wall_h - fascia_h, z_floor + wall_h]
    rings = [[bm.verts.new((x, y, z)) for x, y in pts_ccw] for z in z_levels]
    for band, mat_idx in ((0, 1), (1, 0), (2, 2)):
        r0, r1 = rings[band], rings[band + 1]
        for i in range(n):
            j = (i + 1) % n
            f = bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
            f.material_index = mat_idx

    # Triangulacion robusta para poligonos concavos (cero puentes externos ni normales invertidas)
    tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in pts_ccw]])
    for i0, i1, i2 in tris:
        try:
            ft = bm.faces.new((rings[-1][i0], rings[-1][i1], rings[-1][i2]))
            ft.material_index = 3
        except ValueError:
            pass
        try:
            fb = bm.faces.new((rings[0][i0], rings[0][i2], rings[0][i1]))
            fb.material_index = 1
        except ValueError:
            pass

    # Botagua fino sobre zócalo rojo
    for i in range(n):
        j = (i + 1) % n
        _add_oriented_seg_box(bm, bmesh, verts_xy[i], verts_xy[j], 0.06, z_floor + zocalo_h - 0.03, z_floor + zocalo_h + 0.03, mat_idx=0)

    if parapet_h > 0.0:
        for i in range(n):
            j = (i + 1) % n
            _add_oriented_seg_box(bm, bmesh, verts_xy[i], verts_xy[j], 0.24, z_floor + wall_h - 0.02, z_floor + parapet_h, mat_idx=0)
            _add_oriented_seg_box(bm, bmesh, verts_xy[i], verts_xy[j], 0.30, z_floor + parapet_h, z_floor + parapet_h + 0.06, mat_idx=4)

    if overhang_m > 0.0:
        # Fascia proporcionada + botagua metálico galvanizado (sin bloque LEGO rojo grueso)
        for i in range(n):
            j = (i + 1) % n
            _add_oriented_seg_box(bm, bmesh, verts_xy[i], verts_xy[j], overhang_m * 2.0, z_floor + wall_h - 0.14, z_floor + wall_h + 0.04, mat_idx=2)
            _add_oriented_seg_box(bm, bmesh, verts_xy[i], verts_xy[j], overhang_m * 2.0 + 0.08, z_floor + wall_h + 0.04, z_floor + wall_h + 0.09, mat_idx=4)
            if add_gutters and math.hypot(verts_xy[j][0] - verts_xy[i][0], verts_xy[j][1] - verts_xy[i][1]) > 4.0:
                _add_oriented_seg_box(bm, bmesh, verts_xy[i], verts_xy[j], 0.11, z_floor + wall_h - 0.18, z_floor + wall_h - 0.08, mat_idx=4, perp_off=-overhang_m - 0.05)

    # Bajantes pluviales en esquinas principales
    if add_gutters:
        for idx_c in range(0, n, max(1, n // 4)):
            vx, vy = verts_xy[idx_c]
            _add_cylinder(bm, bmesh, (vx, vy, z_floor + wall_h * 0.5), 0.045, 0.045, wall_h, segments=8, mat_idx=4)

    # Cubierta con nervaduras/juntas alzadas 3D reales en chapa carbón
    if ridge_boost > 0.0:
        ang = math.radians(32.3)
        ux, uy = math.cos(ang), math.sin(ang)
        nx, ny = -uy, ux
        cx = sum(p[0] for p in verts_xy) / n
        cy = sum(p[1] for p in verts_xy) / n
        # Cuerpo principal de cubierta baja (2 aguas sutiles)
        c1x, c1y = cx + ux * 4.5, cy + uy * 4.5
        c2x, c2y = cx - ux * 6.5 - nx * 2.8, cy - uy * 6.5 - ny * 2.8
        _add_box(bm, bmesh, (c1x, c1y, z_floor + wall_h + ridge_boost * 0.34), (24.8, 9.2, ridge_boost * 0.68), rot_z=ang, mat_idx=3)
        _add_box(bm, bmesh, (c2x, c2y, z_floor + wall_h + ridge_boost * 0.28), (11.6, 8.8, ridge_boost * 0.56), rot_z=ang, mat_idx=3)
        # Cumbrera metálica + costillas alzadas cada 1.1 m
        _add_box(bm, bmesh, (c1x, c1y, z_floor + wall_h + ridge_boost * 0.69 + 0.03), (24.9, 0.28, 0.08), rot_z=ang, mat_idx=4)
        for s_r in range(-11, 12, 1):
            rx = c1x + ux * (s_r * 1.05)
            ry = c1y + uy * (s_r * 1.05)
            _add_box(bm, bmesh, (rx, ry, z_floor + wall_h + ridge_boost * 0.68 + 0.025), (0.045, 9.1, 0.06), rot_z=ang, mat_idx=3)
        for s_r in range(-5, 6, 1):
            rx = c2x + ux * (s_r * 1.05)
            ry = c2y + uy * (s_r * 1.05)
            _add_box(bm, bmesh, (rx, ry, z_floor + wall_h + ridge_boost * 0.56 + 0.025), (0.045, 8.7, 0.06), rot_z=ang, mat_idx=3)

    # Garantizar normales de cubierta hacia +Z antes de finalizar
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    z_roof_chk = z_floor + wall_h - 0.05
    for f in bm.faces:
        f.normal_update()
        cz = f.calc_center_median().z
        if cz > z_roof_chk and f.normal.z < -0.7:
            f.normal_flip()
        elif cz < z_floor - 0.10 and f.normal.z > 0.7:
            f.normal_flip()
    return _finish_mesh_obj(bpy, bmesh, bm, name, col, mats, uv_scale=0.35)


def _add_detailed_window(
    bm: Any,
    bmesh: Any,
    p_a: tuple[float, float],
    p_b: tuple[float, float],
    t_center: float,
    win_w: float,
    z0: float,
    z1: float,
    out_sign: float = 1.0,
    mat_frame: int = 1,
    mat_glass: int = 2,
    mat_conc: int = 0,
    bar_spacing: float = 0.22,
    add_hood: bool = True,
) -> None:
    dx, dy = p_b[0] - p_a[0], p_b[1] - p_a[1]
    ln = math.hypot(dx, dy)
    if ln < 0.5:
        return
    ux, uy = dx / ln, dy / ln
    nx, ny = (-uy * out_sign, ux * out_sign)
    cx = p_a[0] + dx * t_center
    cy = p_a[1] + dy * t_center
    p0 = (cx - ux * win_w * 0.5, cy - uy * win_w * 0.5)
    p1 = (cx + ux * win_w * 0.5, cy + uy * win_w * 0.5)
    ang = math.atan2(uy, ux)

    # Vidrio oscuro reflectivo + marco aluminio perimetral + parteluz horizontal/vertical
    _add_oriented_seg_box(bm, bmesh, p0, p1, 0.04, z0 + 0.04, z1 - 0.04, mat_idx=mat_glass, perp_off=out_sign * 0.02)
    _add_oriented_seg_box(bm, bmesh, p0, p1, 0.14, z0 - 0.05, z0 + 0.04, mat_idx=mat_conc, perp_off=out_sign * 0.08)  # alfeizar
    _add_oriented_seg_box(bm, bmesh, p0, p1, 0.11, z1 - 0.05, z1 + 0.04, mat_idx=mat_frame, perp_off=out_sign * 0.06)
    _add_oriented_seg_box(bm, bmesh, p0, p1, 0.06, 0.5 * (z0 + z1) - 0.025, 0.5 * (z0 + z1) + 0.025, mat_idx=mat_frame, perp_off=out_sign * 0.045)
    for end_s in (-win_w * 0.5, 0.0, win_w * 0.5):
        _add_box(bm, bmesh, (cx + ux * end_s + nx * 0.055, cy + uy * end_s + ny * 0.055, 0.5 * (z0 + z1)), (0.06, 0.11, z1 - z0 + 0.06), rot_z=ang, mat_idx=mat_frame)
    # Visera / guardapolvo superior de concreto
    if add_hood:
        p0h = (cx - ux * (win_w * 0.5 + 0.12), cy - uy * (win_w * 0.5 + 0.12))
        p1h = (cx + ux * (win_w * 0.5 + 0.12), cy + uy * (win_w * 0.5 + 0.12))
        _add_oriented_seg_box(bm, bmesh, p0h, p1h, 0.34, z1 + 0.05, z1 + 0.14, mat_idx=mat_conc, perp_off=out_sign * 0.18)
    # Reja metálica fina vertical
    s = -win_w * 0.5 + 0.10
    while s <= win_w * 0.5 - 0.08:
        _add_box(bm, bmesh, (cx + ux * s + nx * 0.10, cy + uy * s + ny * 0.10, 0.5 * (z0 + z1)), (0.022, 0.022, z1 - z0 + 0.02), rot_z=ang, mat_idx=mat_frame)
        s += bar_spacing


def _add_water_tank(bm: Any, bmesh: Any, cx: float, cy: float, z_base: float, mat_tank: int, mat_steel: int, radius: float = 0.62, height: float = 1.28) -> None:
    # Base metálica de 4 patas + aro
    leg_h = 0.42
    for dx in (-radius * 0.72, radius * 0.72):
        for dy in (-radius * 0.72, radius * 0.72):
            _add_box(bm, bmesh, (cx + dx, cy + dy, z_base + leg_h * 0.5), (0.06, 0.06, leg_h), mat_idx=mat_steel)
    _add_box(bm, bmesh, (cx, cy, z_base + leg_h), (radius * 1.65, radius * 1.65, 0.06), mat_idx=mat_steel)
    # Tanque cilíndrico con nervaduras y tapa superior
    _add_cylinder(bm, bmesh, (cx, cy, z_base + leg_h + 0.03 + height * 0.5), radius, radius * 0.96, height, segments=16, mat_idx=mat_tank)
    for rz in (0.28, 0.62, 0.96):
        _add_cylinder(bm, bmesh, (cx, cy, z_base + leg_h + 0.03 + rz), radius + 0.025, radius + 0.025, 0.06, segments=16, mat_idx=mat_tank)
    _add_cylinder(bm, bmesh, (cx, cy, z_base + leg_h + 0.03 + height + 0.06), 0.24, 0.22, 0.12, segments=12, mat_idx=mat_steel)


def _build_churuata(
    bpy: Any,
    bmesh: Any,
    col: Any,
    name: str,
    center_xy: tuple[float, float],
    z_ground: float,
    radius: float,
    height: float,
    mats: dict[str, Any],
) -> Any:
    """Churuata realista: base concreto, banco perimetral, 8 troncos, tornapuntas, cabrios y 5 capas escalonadas de palma."""
    from mathutils import Matrix

    bm = bmesh.new()
    # [0]=patio_sw, [1]=madera, [2]=churuata_palma
    cx, cy = center_xy
    _add_cylinder(bm, bmesh, (cx, cy, z_ground + 0.05), radius * 0.98, radius * 0.96, 0.18, segments=20, mat_idx=0)
    # Banco circular bajo de madera/concreto
    post_h = height * 0.54
    for k in range(8):
        ang = k * (math.tau / 8.0)
        ang_n = (k + 1) * (math.tau / 8.0)
        px = cx + (radius * 0.72) * math.cos(ang)
        py = cy + (radius * 0.72) * math.sin(ang)
        # Tronco vertical
        _add_cylinder(bm, bmesh, (px, py, z_ground + 0.12 + post_h * 0.5), 0.085, 0.072, post_h, segments=8, mat_idx=1)
        # Tornapunta diagonal hacia anillo superior
        mid_ang = 0.5 * (ang + ang_n)
        bx0 = cx + (radius * 0.72) * math.cos(ang + 0.18)
        by0 = cy + (radius * 0.72) * math.sin(ang + 0.18)
        _add_oriented_seg_box(bm, bmesh, (px, py), (cx + (radius * 0.72) * math.cos(ang_n), cy + (radius * 0.72) * math.sin(ang_n)), 0.10, z_ground + post_h + 0.02, z_ground + post_h + 0.14, mat_idx=1)
        # Cabrio radial de madera hacia la cúspide
        rx1 = cx + (radius * 1.15) * math.cos(ang)
        ry1 = cy + (radius * 1.15) * math.sin(ang)
        _add_oriented_seg_box(bm, bmesh, (cx, cy), (rx1, ry1), 0.08, z_ground + post_h + 0.25, z_ground + post_h + 0.34, mat_idx=1)
        _ = bx0, by0, mid_ang

    # 5 faldones escalonados de palma con bordes irregulares (ondulación natural de hojas)
    rng = random.Random(5277)
    tiers = [
        (radius * 1.24, radius * 0.80, 0.55, z_ground + post_h + 0.10),
        (radius * 1.06, radius * 0.62, 0.58, z_ground + post_h + 0.44),
        (radius * 0.84, radius * 0.42, 0.56, z_ground + post_h + 0.78),
        (radius * 0.58, radius * 0.20, 0.52, z_ground + post_h + 1.10),
        (radius * 0.30, 0.04, 0.46, z_ground + post_h + 1.38),
    ]
    for r_bot, r_top, th, zc in tiers:
        segs = 28
        res = bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=segs,
            radius1=r_bot, radius2=r_top, depth=th,
            matrix=Matrix.Translation((cx, cy, zc + th * 0.5)),
        )
        vs = set(res["verts"])
        for v in vs:
            if v.co.z < zc + th * 0.35:
                v.co.z += rng.uniform(-0.085, 0.055)
                rad_d = math.hypot(v.co.x - cx, v.co.y - cy)
                if rad_d > 0.1:
                    push = rng.uniform(-0.05, 0.08)
                    v.co.x += (v.co.x - cx) / rad_d * push
                    v.co.y += (v.co.y - cy) / rad_d * push
        for f in bm.faces:
            if all(v in vs for v in f.verts):
                f.material_index = 2
    # Remate cónico trenzado
    _add_cylinder(bm, bmesh, (cx, cy, z_ground + post_h + 1.88), 0.14, 0.04, 0.24, segments=12, mat_idx=1)

    return _finish_mesh_obj(
        bpy, bmesh, bm, name, col,
        [mats["patio_sw"], mats["madera"], mats["churuata_palma"]],
        uv_scale=0.55,
    )


def _build_flagpoles_and_flag(bpy: Any, bmesh: Any, col: Any, mats: dict[str, Any], base_xy: tuple[float, float], z_base: float) -> Any:
    bm = bmesh.new()
    ux, uy = math.cos(math.radians(32.3)), math.sin(math.radians(32.3))
    heights = (6.8, 8.2, 6.8)
    _add_box(bm, bmesh, (base_xy[0], base_xy[1], z_base + 0.14), (3.8, 0.85, 0.28), rot_z=math.radians(32.3), mat_idx=1)
    for idx, h in enumerate(heights):
        off = (idx - 1) * 1.35
        px = base_xy[0] + ux * off
        py = base_xy[1] + uy * off
        _add_cylinder(bm, bmesh, (px, py, z_base + 0.28 + h * 0.5), 0.055, 0.030, h, segments=10, mat_idx=0)
        _add_cylinder(bm, bmesh, (px, py, z_base + 0.28 + h + 0.06), 0.065, 0.065, 0.12, segments=10, mat_idx=2)
    poles = _finish_mesh_obj(bpy, bmesh, bm, "DESUR_Astabandera_VE", col, [mats["muro_blanco"], mats["albardilla"], mats["metal_galv"]], uv_scale=0.5)

    bmf = bmesh.new()
    nx, nz = 10, 5
    flag_l, flag_h = 2.45, 1.50
    z_top = z_base + 0.28 + 8.15
    ang_w = math.radians(212.0)
    grid = []
    for iz in range(nz + 1):
        row = []
        vz = z_top - flag_h * (iz / nz)
        for ix in range(nx + 1):
            t = ix / nx
            wave = 0.14 * t * math.sin(t * math.pi * 2.4)
            vx = base_xy[0] + math.cos(ang_w) * (t * flag_l) - math.sin(ang_w) * wave
            vy = base_xy[1] + math.sin(ang_w) * (t * flag_l) + math.cos(ang_w) * wave
            row.append(bmf.verts.new((vx, vy, vz - 0.10 * t)))
        grid.append(row)
    uv_l = bmf.loops.layers.uv.verify()
    for iz in range(nz):
        for ix in range(nx):
            f = bmf.faces.new((grid[iz][ix], grid[iz][ix + 1], grid[iz + 1][ix + 1], grid[iz + 1][ix]))
            uvs = (
                (ix / nx, 1.0 - iz / nz),
                ((ix + 1) / nx, 1.0 - iz / nz),
                ((ix + 1) / nx, 1.0 - (iz + 1) / nz),
                (ix / nx, 1.0 - (iz + 1) / nz),
            )
            for lp, uv in zip(f.loops, uvs):
                lp[uv_l].uv = uv
    bmf.normal_update()
    me_f = bpy.data.meshes.new("DESUR_Bandera_VE_Mesh")
    bmf.to_mesh(me_f)
    bmf.free()
    if mats["bandera_ve"] is not None:
        me_f.materials.append(mats["bandera_ve"])
    flag_obj = bpy.data.objects.new("DESUR_Bandera_VE", me_f)
    col.objects.link(flag_obj)
    return poles, flag_obj


def _build_exterior_nw_sidewalks(
    bpy: Any,
    bmesh: Any,
    col: Any,
    perim_xy: list[tuple[float, float]],
    mats: dict[str, Any],
) -> list[dict[str, Any]]:
    """Construye aceras, brocales e islas de tierra NW cubriendo los 3 parches beige/salmón."""
    from mathutils import Vector

    _, _, p2, p3, p4, p5 = perim_xy
    road_check_objs = [
        bpy.data.objects[nm] for nm in (
            "M3_Av_Aeropuerto_Calzada_Norte",
            "M3_Av_Interseccion_TermNW_Hub",
            "B1_Orfa_SO_Rampa_Norte",
            "B1_Orfa_SO_Rampa_Acceso",
        )
        if nm in bpy.data.objects and bpy.data.objects[nm].type == "MESH"
    ]

    def _safe_se_pt(pt: tuple[float, float], push_dir: tuple[float, float], min_gap: float = 0.16) -> tuple[float, float]:
        x, y = pt
        ln = max(1e-6, math.hypot(push_dir[0], push_dir[1]))
        dx, dy = push_dir[0] / ln, push_dir[1] / ln
        for _ in range(14):
            too_close = False
            for ro in road_check_objs:
                mw = ro.matrix_world
                inv = mw.inverted()
                ok, loc_l, _, _ = ro.closest_point_on_mesh(inv @ Vector((x, y, -0.01)))
                if ok:
                    pw = mw @ loc_l
                    d_xy = math.hypot(pw.x - x, pw.y - y)
                    if d_xy < min_gap:
                        too_close = True
                        break
            if not too_close:
                break
            x += dx * 0.18
            y += dy * 0.18
        return (x, y)

    # Dirección aproximada SE (desde Av. Aeropuerto hacia muro DESUR)
    se_dir = (0.64, -0.77)

    # --- 1) Tramo NE: acera de 3.2 m junto al muro mural P3->P2 + bahia de asfalto hasta Av. Aeropuerto ---
    # Protege a M3_Vehiculo_Via_01_SUV_Plata en (205.675, 80.982, 0.001) sobre asfalto (Z=-0.025).
    ne_road_pts = [
        (194.95, 74.35),
        (196.70, 77.60),
        (199.40, 83.40),
        (204.45, 87.20),
        (210.45, 91.80),
        (216.65, 96.40),
        (222.50, 101.20),
        (228.05, 105.95),
        (233.75, 110.95),
        (239.45, 115.95),
        (244.80, 120.75),
    ]
    ne_road_safe = [_safe_se_pt(pt, se_dir, 0.18) for pt in ne_road_pts]
    ne_wall_pts = [
        (249.60, 100.20),
        (p2[0] - 0.15, p2[1] - 0.12),
        (p3[0] + 0.10, p3[1] + 0.08),
        (203.90, 63.10),
    ]
    ne_wall_safe = [ne_wall_pts[0], ne_wall_pts[1], ne_wall_pts[2], _safe_se_pt(ne_wall_pts[3], (0.78, 0.62), 0.16)]
    dx_nw, dy_nw = p2[0] - p3[0], p2[1] - p3[1]
    ln_nw = max(1e-6, math.hypot(dx_nw, dy_nw))
    nx_nw, ny_nw = -dy_nw / ln_nw, dx_nw / ln_nw  # (-0.5130, +0.8584) hacia Av. Aeropuerto
    sw_w = 3.20
    p3_out_safe = _safe_se_pt((p3[0] + nx_nw * sw_w, p3[1] + ny_nw * sw_w), (0.78, 0.62), 0.18)
    p2_out_safe = _safe_se_pt((p2[0] + nx_nw * sw_w, p2[1] + ny_nw * sw_w), (-nx_nw, -ny_nw), 0.18)
    p_ne_out = (ne_wall_safe[0][0] + nx_nw * sw_w, ne_wall_safe[0][1] + ny_nw * sw_w)

    ne_sw_poly = [p3_out_safe, p2_out_safe, p_ne_out, ne_wall_safe[0], ne_wall_safe[1], ne_wall_safe[2]]
    _create_slab(bpy, bmesh, col, "DESUR_Acera_Exterior_NE", ne_sw_poly, -0.14, 0.10, mats["acera_ext"], uv_scale=0.32)
    bm_bne = bmesh.new()
    _add_curb_ring_to_bm(bm_bne, bmesh, [p3_out_safe, p2_out_safe, p_ne_out], False, 0.22, -0.16, 0.135, chamfer=0.015)
    _add_curb_ring_to_bm(bm_bne, bmesh, [p3_out_safe, ne_wall_safe[2]], False, 0.20, -0.16, 0.135, chamfer=0.015)
    _finish_mesh_obj(bpy, bmesh, bm_bne, "DESUR_Brocal_Exterior_NE", col, [mats["brocal_ext"]], do_up_z=True, up_z_mid=-0.0125, uv_scale=0.45)

    # Bahia de asfalto entre la acera de 3.2 m y Av. Aeropuerto (Z=-0.025 => 26 mm bajo SUV en Z=0.001)
    ne_bay_poly = ne_road_safe + [p_ne_out, p2_out_safe, p3_out_safe, ne_wall_safe[2], ne_wall_safe[3]]
    _create_slab(bpy, bmesh, col, "DESUR_Bahia_Asfalto_NE", ne_bay_poly, -0.16, -0.025, mats["patio_ne"], uv_scale=0.25)

    # --- 2) Tramo Centro y 3) Tramo SW (L10.3: reemplazar islas de tierra/aceras/brocales por asfalto vial continuo) ---
    # Pendiente suave desde Calzada Norte (Z=-0.020, 10 mm bajo -0.010 y +22 mm sobre hombrillo -0.042)
    # hacia muro/rampas B1 (Z=-0.050, 10 mm bajo patio/rampa -0.040 y +36 mm sobre ortho_z19 -0.086).
    edge_a = (163.67, 46.67)
    edge_b = (190.21, 70.62)
    e_dx, e_dy = edge_b[0] - edge_a[0], edge_b[1] - edge_a[1]
    e_ln = max(1e-6, math.hypot(e_dx, e_dy))
    tx_e, ty_e = e_dx / e_ln, e_dy / e_ln
    sx_in, sy_in = ty_e, -tx_e  # normal hacia SE (muro DESUR)

    def _asphalt_z_top(x: float, y: float) -> float:
        d = (x - edge_a[0]) * sx_in + (y - edge_a[1]) * sy_in
        t = max(0.0, min(1.0, d / 16.0))
        return -0.020 - 0.030 * t

    centro_asphalt_poly = [
        (165.8, 53.5),
        (173.0, 59.0),
        (180.5, 65.0),
        (188.5, 72.5),
        (192.2, 71.8),
        (200.2, 59.0),
        (197.2, 53.8),
        (180.2, 41.2),
        (173.5, 46.2),
    ]
    sw_asphalt_poly = [
        (157.8, 33.8),
        (160.2, 41.5),
        (163.2, 48.2),
        (165.0, 47.6),
        (177.5, 37.8),
        (176.2, 36.2),
        (171.6, 34.8),
        (168.4, 29.2),
        (160.0, 31.2),
    ]
    _create_sloped_slab(
        bpy, bmesh, col, "DESUR_Asfalto_Exterior_Centro",
        centro_asphalt_poly, _asphalt_z_top, 0.12, mats["asfalto_vial"], uv_scale=0.25, up_z_mid=-0.09,
    )
    _create_sloped_slab(
        bpy, bmesh, col, "DESUR_Asfalto_Exterior_SW",
        sw_asphalt_poly, _asphalt_z_top, 0.12, mats["asfalto_vial"], uv_scale=0.25, up_z_mid=-0.09,
    )

    # Apoyar señal de velocidad sobre el nuevo asfalto vial (antes Z=0.10 sobre acera eliminada)
    sp_sign = bpy.data.objects.get("INTB_Sign_sign_speed_07")
    if sp_sign is not None:
        sp_sign.location.z = -0.025

    return [{
        "mode": "L10_3_road_asphalt",
        "centro_asphalt_pts": len(centro_asphalt_poly),
        "sw_asphalt_pts": len(sw_asphalt_poly),
        "island_grass_clumps": 0,
    }]


def _build_desur_scene(spec_path: Path, output_path: Path, report_path: Path, *, sandbox_mode: bool = False) -> int:
    import bmesh  # type: ignore
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    out_resolved = output_path.resolve()
    if out_resolved.name in DEFAULT_PROTECTED_BLENDS or out_resolved.name in IMMUTABLE_EXTRA_BLENDS:
        raise PermissionError(f"BLOQUEADO: no se permite sobrescribir maestro inmutable: {out_resolved.name}")

    inv = spec["inventario_legacy_actual"]
    geo_s = spec["geometria_real_enu"]
    perim_xy = [(float(p[0]), float(p[1])) for p in geo_s["perimetro_recinto_enu"]["vertices_p0_p5"]]

    def _obj_snap(nm: str) -> dict[str, Any] | None:
        o = bpy.data.objects.get(nm)
        if o is None:
            return None
        return {
            "loc": [round(float(v), 5) for v in o.location],
            "rot_z": round(float(o.rotation_euler.z), 5),
            "hide_render": bool(o.hide_render),
        }

    colind_names = [it["nombre"] for it in inv["objetos_protegidos_colindantes"]] + [
        "SVBC_Pistas_15_33_y_02_20",
        "INT_FINAL_Edificio_IUAC_Root",
    ]
    pre_snap = {nm: _obj_snap(nm) for nm in colind_names}
    m3_veh_pre = len([o for o in bpy.data.objects if o.name.startswith("M3_Vehiculo_Via_")])
    if not sandbox_mode:
        assert m3_veh_pre == 14, f"Gate 6 pre-check falló: M3_Vehiculo_Via_* = {m3_veh_pre} (esperado 14)"

    # 1. Limpiar legacy Orfa_SO y props INTB_*
    removed: list[str] = []
    hidden: list[str] = []
    moved: list[str] = []
    for name in inv["objetos_eliminar_o_ocultar_m3"]:
        o = bpy.data.objects.get(name)
        if o is not None:
            bpy.data.objects.remove(o, do_unlink=True)
            removed.append(name)

    old_col_name = inv["objetos_eliminar_coleccion_orfa_legacy"]["coleccion"]
    old_col = bpy.data.collections.get(old_col_name)
    if old_col is not None:
        for o in list(old_col.objects):
            removed.append(o.name)
            bpy.data.objects.remove(o, do_unlink=True)
        old_col.hide_viewport = True
        old_col.hide_render = True

    for item in inv["objetos_reubicar_o_sustituir_intb"]:
        o = bpy.data.objects.get(item["nombre"])
        if o is None:
            continue
        if item["accion"] == "eliminar_o_ocultar":
            o.hide_viewport = True
            o.hide_render = True
            hidden.append(o.name)
        else:
            o.location = Vector(item["nueva_pos_xyz"])
            o.rotation_euler.z = math.radians(float(item.get("rot_z_deg", 0.0)))
            moved.append(o.name)

    weeds_pruned: dict[str, int] = {}
    for vname in ("Veg_EsteTec_Carpet", "Veg_EsteTec_Grama", "Veg_EsteTec_Shrubs"):
        vo = bpy.data.objects.get(vname)
        if vo is not None:
            weeds_pruned[vname] = _filter_pointcloud_mesh(
                bpy, vo, lambda p: not _point_in_poly_2d(p.x, p.y, perim_xy)
            )

    # Recortar poligonos huerfanos de ESE_Via_RedLocal_A1_Asfalto (Z=-0.020) dentro del recinto DESUR
    # para eliminar los cuadros/triangulos negros sobre Patio NE (-0.040) e isla de tierra NW.
    ese_road_clipped = 0
    ese_road = bpy.data.objects.get("ESE_Via_RedLocal_A1_Asfalto")
    if ese_road is not None and ese_road.type == "MESH" and ese_road.data is not None:
        bm_er = bmesh.new()
        bm_er.from_mesh(ese_road.data)
        mw_er = ese_road.matrix_world
        # Caja aproximada de DESUR_Isla_Tierra_NW (centro trapecio entre rampas)
        isla_clip = [(171.5, 44.0), (197.5, 44.0), (197.5, 68.5), (171.5, 68.5)]
        to_del = []
        for f in bm_er.faces:
            cw = mw_er @ f.calc_center_median()
            if _point_in_poly_2d(cw.x, cw.y, perim_xy) or _point_in_poly_2d(cw.x, cw.y, isla_clip):
                to_del.append(f)
        if to_del:
            ese_road_clipped = len(to_del)
            bmesh.ops.delete(bm_er, geom=to_del, context="FACES")
            bm_er.normal_update()
            bm_er.to_mesh(ese_road.data)
            ese_road.data.update()
        bm_er.free()
        print(f"[DESUR_CLIP] ese_road_faces_clipped={ese_road_clipped}", flush=True)

    # 2. Recrear colección Realismo_DESUR_PLC_CZGNB52 de forma idempotente
    col_name = spec["escena_y_salidas"]["coleccion_nueva"]
    col = bpy.data.collections.get(col_name)
    if col is not None:
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        col = bpy.data.collections.new(col_name)
        sec05 = bpy.data.collections.get(spec["escena_y_salidas"]["sector_destino"])
        (sec05 or bpy.context.scene.collection).children.link(col)
    col.hide_viewport = False
    col.hide_render = False

    for ng in list(bpy.data.node_groups):
        if ng.name.startswith("GN_DESUR_"):
            bpy.data.node_groups.remove(ng)

    mats = _build_desur_materials(bpy, REPO_ROOT)
    bk_veh_tpls = _import_desur_vehicle_templates(bpy, REPO_ROOT)

    # ------------------------------------------------------------------
    # MÓDULO A: Muro perimetral blanco H=2.85 m + Seguridad + Mural oficial 3840x512
    # ------------------------------------------------------------------
    p0, p1, p2, p3, p4, p5 = perim_xy
    z_wbot, z_wtop, w_thick = -0.12, 2.85, 0.28

    def _lerp_seg(pa: tuple[float, float], pb: tuple[float, float], s: float) -> tuple[float, float]:
        ln = math.hypot(pb[0] - pa[0], pb[1] - pa[1])
        t = s / ln
        return (pa[0] + (pb[0] - pa[0]) * t, pa[1] + (pb[1] - pa[1]) * t)

    nw_g0, nw_g1 = _lerp_seg(p4, p3, 5.8), _lerp_seg(p4, p3, 12.0)
    sw_g0, sw_g1 = _lerp_seg(p5, p4, 5.0), _lerp_seg(p5, p4, 11.5)

    solid_segs = [
        (p0, p1),
        (p1, p2),
        (p2, p3),
        (p3, nw_g1),
        (nw_g0, p4),
        (p4, sw_g1),
        (sw_g0, p5),
        (p5, p0),
    ]

    bm_wall = bmesh.new()
    bm_cop = bmesh.new()
    bm_pil = bmesh.new()
    bm_sec = bmesh.new()  # brazos de alambre + reflectores mural
    for pa, pb in solid_segs:
        _add_oriented_seg_box(bm_wall, bmesh, pa, pb, w_thick, z_wbot, z_wtop, mat_idx=0)
        # Zócalo fino oscuro exterior/interior para realismo de base
        _add_oriented_seg_box(bm_wall, bmesh, pa, pb, w_thick + 0.04, z_wbot, 0.20, mat_idx=1)
        _add_oriented_seg_box(bm_cop, bmesh, pa, pb, w_thick + 0.12, z_wtop, z_wtop + 0.08, mat_idx=0)
        ln = math.hypot(pb[0] - pa[0], pb[1] - pa[1])
        ang = math.atan2(pb[1] - pa[1], pb[0] - pa[0])
        tx_s, ty_s = (pb[0] - pa[0]) / ln, (pb[1] - pa[1]) / ln
        if (pa, pb) == (p2, p3):
            pil_s = [0.0, 13.1, 34.6, ln]
        else:
            n_bays = max(1, int(round(ln / 6.5)))
            pil_s = [ln * k / n_bays for k in range(n_bays + 1)]
        for s_pil in pil_s:
            t = s_pil / max(1e-6, ln)
            px, py = pa[0] + (pb[0] - pa[0]) * t, pa[1] + (pb[1] - pa[1]) * t
            _add_box(bm_pil, bmesh, (px, py, 0.5 * (z_wbot + z_wtop + 0.05)), (0.40, 0.40, (z_wtop + 0.05) - z_wbot), rot_z=ang, mat_idx=0)
            _add_box(bm_cop, bmesh, (px, py, z_wtop + 0.095), (0.48, 0.48, 0.07), rot_z=ang, mat_idx=0)
            # Brazos de seguridad metálicos en muros laterales y traseros (no en el mural P2->P3)
            if (pa, pb) in ((p0, p1), (p1, p2), (p5, p0)):
                _add_box(bm_sec, bmesh, (px, py, z_wtop + 0.28), (0.045, 0.045, 0.42), rot_z=ang, mat_idx=0)
        if (pa, pb) in ((p0, p1), (p1, p2), (p5, p0)):
            for hz in (z_wtop + 0.22, z_wtop + 0.34, z_wtop + 0.46):
                _add_oriented_seg_box(bm_sec, bmesh, pa, pb, 0.015, hz, hz + 0.015, mat_idx=0)
        _ = tx_s, ty_s

    _finish_mesh_obj(bpy, bmesh, bm_wall, "DESUR_Muro_Perimetral", col, [mats["muro_blanco"], mats["albardilla"]], uv_scale=0.28)
    _finish_mesh_obj(bpy, bmesh, bm_cop, "DESUR_Muro_Albardilla", col, [mats["albardilla"]], do_up_z=True, up_z_mid=z_wtop + 0.04, uv_scale=0.4)
    _finish_mesh_obj(bpy, bmesh, bm_pil, "DESUR_Muro_Pilastras", col, [mats["muro_blanco"]], uv_scale=0.35)

    # Quad exterior del mural NW: 20.70 x 2.76 m (ratio 7.500:1 exacto con PNG 3840x512!)
    dx_m, dy_m = p3[0] - p2[0], p3[1] - p2[1]
    ln_m = math.hypot(dx_m, dy_m)
    tx_m, ty_m = dx_m / ln_m, dy_m / ln_m
    nx_out, ny_out = ty_m, -tx_m
    assert ny_out > 0.5, f"Normal mural NW inesperada: {(nx_out, ny_out)}"
    off_m = w_thick * 0.5 + 0.025
    m_p_left = (p2[0] + tx_m * 13.5 + nx_out * off_m, p2[1] + ty_m * 13.5 + ny_out * off_m)
    m_p_right = (p2[0] + tx_m * 34.2 + nx_out * off_m, p2[1] + ty_m * 34.2 + ny_out * off_m)
    _, mural_nrm = _build_image_panel_quad(bpy, bmesh, col, "DESUR_Mural_Frontal_NW", m_p_left, m_p_right, 0.02, 2.78, mats["mural_nw"])

    # 4 reflectores cuello-de-cisne sobre el mural frontal CZGNB-52
    for s_f in (16.0, 21.2, 26.4, 31.6):
        fx = p2[0] + tx_m * s_f + nx_out * 0.35
        fy = p2[1] + ty_m * s_f + ny_out * 0.35
        _add_oriented_seg_box(bm_sec, bmesh, (p2[0] + tx_m * s_f, p2[1] + ty_m * s_f), (fx, fy), 0.04, z_wtop + 0.02, z_wtop + 0.06, mat_idx=0)
        _add_box(bm_sec, bmesh, (fx, fy, z_wtop + 0.02), (0.28, 0.16, 0.06), rot_z=math.atan2(ty_m, tx_m), mat_idx=1)
    _finish_mesh_obj(bpy, bmesh, bm_sec, "DESUR_Muro_Seguridad_y_Reflectores", col, [mats["metal_galv"], mats["foco_emisor"]], uv_scale=0.5)

    # ------------------------------------------------------------------
    # MÓDULO B: Garita de Prevención realista + 2 Portones Industriales
    # ------------------------------------------------------------------
    g_cfg = geo_s["anexos_nw"]["prevencion_garita"]
    gx, gy = float(g_cfg["center_enu"][0]), float(g_cfg["center_enu"][1])
    g_sx, g_sy, _ = [float(v) for v in g_cfg["size_xyz_m"]]
    g_rz = math.radians(float(g_cfg["rot_z_deg"]))
    bm_g = bmesh.new()
    # [0]=muro_blanco, [1]=zocalo_rojo, [2]=vidrio, [3]=porton_antracita, [4]=techo_carbon, [5]=metal_galv
    _add_box(bm_g, bmesh, (0.0, 0.0, 0.46), (g_sx, g_sy, 1.08), mat_idx=1)
    _add_box(bm_g, bmesh, (0.0, 0.0, 1.85), (g_sx, g_sy, 1.70), mat_idx=0)
    # Visera delgada con plafón oscuro y gotero metálico
    _add_box(bm_g, bmesh, (0.0, 0.0, 2.86), (g_sx + 0.85, g_sy + 0.85, 0.24), mat_idx=1)
    _add_box(bm_g, bmesh, (0.0, 0.0, 3.00), (g_sx + 0.90, g_sy + 0.90, 0.05), mat_idx=5)
    _add_box(bm_g, bmesh, (0.0, 0.0, 2.73), (g_sx + 0.78, g_sy + 0.78, 0.03), mat_idx=4)
    # Mostrador / alféizar perimetral bajo ventanales
    _add_box(bm_g, bmesh, (0.0, g_sy * 0.5 + 0.14, 1.12), (g_sx * 0.78, 0.26, 0.08), mat_idx=0)
    _add_box(bm_g, bmesh, (0.0, g_sy * 0.5 + 0.02, 1.62), (g_sx * 0.72, 0.05, 0.92), mat_idx=2)
    _add_box(bm_g, bmesh, (0.0, -g_sy * 0.5 - 0.02, 1.62), (g_sx * 0.62, 0.05, 0.92), mat_idx=2)
    _add_box(bm_g, bmesh, (g_sx * 0.5 + 0.02, 0.0, 1.62), (0.05, g_sy * 0.68, 0.92), mat_idx=2)
    _add_box(bm_g, bmesh, (-g_sx * 0.5 - 0.02, 0.0, 1.62), (0.05, g_sy * 0.68, 0.92), mat_idx=2)
    for px_m in (-g_sx * 0.36, -g_sx * 0.12, g_sx * 0.12, g_sx * 0.36):
        _add_box(bm_g, bmesh, (px_m, g_sy * 0.5 + 0.04, 1.62), (0.055, 0.07, 0.98), mat_idx=3)
    for py_m in (-g_sy * 0.34, 0.0, g_sy * 0.34):
        _add_box(bm_g, bmesh, (g_sx * 0.5 + 0.04, py_m, 1.62), (0.07, 0.055, 0.98), mat_idx=3)
        _add_box(bm_g, bmesh, (-g_sx * 0.5 - 0.04, py_m, 1.62), (0.07, 0.055, 0.98), mat_idx=3)
    # Escalón de acceso lateral
    _add_box(bm_g, bmesh, (g_sx * 0.5 + 0.35, -g_sy * 0.25, 0.05), (0.65, 1.1, 0.16), mat_idx=0)
    garita = _finish_mesh_obj(
        bpy, bmesh, bm_g, "DESUR_Prevencion_Garita", col,
        [mats["muro_blanco"], mats["zocalo_rojo"], mats["vidrio"], mats["porton"], mats["techo_carbon"], mats["metal_galv"]],
        uv_scale=0.35,
    )
    garita.location = (gx, gy, 0.0)
    garita.rotation_euler = (0.0, 0.0, g_rz)
    _link_collection_instance(bpy, col, "DESUR_Garita_AC", "_Tpl_outdoor_ac_unit", (gx + 1.4, gy - 1.9, 1.75), g_rz + math.pi * 0.5, 0.95)

    _build_gate_leaves(bpy, bmesh, col, "DESUR_Porton_Principal_NW", nw_g0, nw_g1, -0.02, 2.63, mats["porton"], mats["muro_blanco"], open_leaf_deg=25.0)
    _build_gate_leaves(bpy, bmesh, col, "DESUR_Porton_Secundario_SW", sw_g0, sw_g1, -0.02, 2.53, mats["porton"], mats["muro_blanco"], open_leaf_deg=0.0)

    # ------------------------------------------------------------------
    # MÓDULO C: Edificio Principal Este (OSM 953212121) + Detalles 3D + Azotea Real
    # ------------------------------------------------------------------
    ee_cfg = geo_s["edificio_principal_este_osm_953212121"]
    ee_verts = [(float(p[0]), float(p[1])) for p in ee_cfg["vertices_enu"]]
    _build_articulated_building(
        bpy, bmesh, col, "DESUR_Edif_Principal_Este", ee_verts,
        z_floor=0.06, wall_h=3.85, zocalo_h=1.10, fascia_h=0.26,
        mats=[mats["muro_blanco"], mats["zocalo_rojo"], mats["zocalo_rojo"], mats["techo_carbon"], mats["metal_galv"]],
        ridge_boost=0.82, overhang_m=0.18, add_gutters=True,
    )

    # Alero norte terracota delgado corrugado con correas metálicas y pilares tubulares
    bm_ext = bmesh.new()
    # [0]=terracota, [1]=porton_antracita
    _add_box(bm_ext, bmesh, (0.0, 0.0, 0.0), (14.2, 3.2, 0.05), mat_idx=0)
    for py_r in (-1.3, -0.45, 0.45, 1.3):
        _add_box(bm_ext, bmesh, (0.0, py_r, -0.05), (14.0, 0.06, 0.08), mat_idx=1)
    for px_p in (-6.6, -2.2, 2.2, 6.6):
        _add_cylinder(bm_ext, bmesh, (px_p, 1.35, -1.96), 0.055, 0.055, 3.92, segments=10, mat_idx=1)
    ext_n = _finish_mesh_obj(bpy, bmesh, bm_ext, "DESUR_Alero_Norte_Terracota_2026", col, [mats["techo_terracota"], mats["porton"]], uv_scale=0.45)
    ext_n.location = (234.6, 68.4, 3.92)
    ext_n.rotation_euler = (math.radians(-5.0), 0.0, math.radians(32.3))

    bm_det = bmesh.new()
    # [0]=muro_blanco, [1]=porton_antracita, [2]=vidrio, [3]=gnb_verde, [4]=zocalo_rojo, [5]=metal_galv, [6]=tanque_azul
    porch = [(float(p[0]), float(p[1])) for p in ee_cfg["porche_nw_vertices_enu"]]
    for px, py in porch:
        _add_box(bm_det, bmesh, (px, py, 1.98), (0.26, 0.26, 3.88), mat_idx=0)
        _add_box(bm_det, bmesh, (px, py, 0.48), (0.30, 0.30, 0.90), mat_idx=4)  # base roja columna
    pcx = sum(p[0] for p in porch) / 4.0
    pcy = sum(p[1] for p in porch) / 4.0
    ang_ee = math.radians(32.3)
    _add_box(bm_det, bmesh, (pcx, pcy, 3.88), (3.4, 3.2, 0.26), rot_z=ang_ee, mat_idx=4)
    _add_box(bm_det, bmesh, (pcx, pcy, 4.03), (3.5, 3.3, 0.05), rot_z=ang_ee, mat_idx=5)
    # Escalones de acceso y puerta doble metálica
    _add_box(bm_det, bmesh, (pcx, pcy, 0.04), (3.4, 3.2, 0.14), rot_z=ang_ee, mat_idx=0)
    sign_x = pcx - math.sin(ang_ee) * 1.65
    sign_y = pcy + math.cos(ang_ee) * 1.65
    _add_box(bm_det, bmesh, (sign_x, sign_y, 3.34), (2.5, 0.12, 0.56), rot_z=ang_ee, mat_idx=3)
    _add_box(bm_det, bmesh, (sign_x, sign_y, 3.34), (2.58, 0.08, 0.62), rot_z=ang_ee, mat_idx=5)

    # Ventanas detalladas con alféizar, parteluz, reja y visera de concreto
    _add_detailed_window(bm_det, bmesh, ee_verts[7], ee_verts[8], 0.25, 2.4, 1.32, 2.68, out_sign=-1.0)
    _add_detailed_window(bm_det, bmesh, ee_verts[7], ee_verts[8], 0.55, 2.4, 1.32, 2.68, out_sign=-1.0)
    _add_detailed_window(bm_det, bmesh, ee_verts[7], ee_verts[8], 0.82, 2.0, 1.32, 2.68, out_sign=-1.0)
    _add_detailed_window(bm_det, bmesh, ee_verts[11], ee_verts[0], 0.28, 2.1, 1.32, 2.68, out_sign=-1.0)
    _add_detailed_window(bm_det, bmesh, ee_verts[11], ee_verts[0], 0.68, 2.1, 1.32, 2.68, out_sign=-1.0)
    for t_w in (0.25, 0.50, 0.75):
        _add_detailed_window(bm_det, bmesh, ee_verts[5], ee_verts[6], t_w, 1.4, 2.15, 2.85, out_sign=-1.0, bar_spacing=0.16)
    _add_detailed_window(bm_det, bmesh, ee_verts[3], ee_verts[4], 0.50, 1.8, 2.15, 2.85, out_sign=-1.0, bar_spacing=0.16)

    # Claraboyas con brocal metálico + 2 tanques Rotoplas azules + mástil VHF de celosía
    _add_box(bm_det, bmesh, (233.0, 62.5, 4.55), (2.1, 0.24, 0.14), rot_z=math.radians(77.3), mat_idx=5)
    _add_box(bm_det, bmesh, (233.0, 62.5, 4.55), (2.1, 0.24, 0.14), rot_z=math.radians(-12.7), mat_idx=5)
    _add_box(bm_det, bmesh, (221.5, 53.5, 4.48), (1.7, 1.2, 0.22), rot_z=ang_ee, mat_idx=5)
    _add_box(bm_det, bmesh, (221.5, 53.5, 4.60), (1.5, 1.0, 0.05), rot_z=ang_ee, mat_idx=2)
    _add_water_tank(bm_det, bmesh, 224.2, 49.4, 4.35, mat_tank=6, mat_steel=5, radius=0.58, height=1.22)
    _add_water_tank(bm_det, bmesh, 225.7, 50.3, 4.35, mat_tank=6, mat_steel=5, radius=0.58, height=1.22)
    # Mástil radio VHF ligero (3 barras + crucetas)
    mx_v, my_v = 240.2, 69.2
    for ka in range(3):
        ak = ka * (math.tau / 3.0)
        _add_cylinder(bm_det, bmesh, (mx_v + 0.18 * math.cos(ak), my_v + 0.18 * math.sin(ak), 4.4 + 3.0), 0.024, 0.016, 6.0, segments=6, mat_idx=5)
    for hz_m in (5.2, 6.6, 8.0, 9.4):
        _add_cylinder(bm_det, bmesh, (mx_v, my_v, hz_m), 0.20, 0.20, 0.035, segments=6, mat_idx=5)
    _add_cylinder(bm_det, bmesh, (mx_v, my_v, 10.6), 0.014, 0.008, 1.8, segments=6, mat_idx=5)

    _finish_mesh_obj(
        bpy, bmesh, bm_det, "DESUR_Edif_Este_Detalles", col,
        [mats["muro_blanco"], mats["porton"], mats["vidrio"], mats["gnb_verde"], mats["zocalo_rojo"], mats["metal_galv"], mats["tanque_azul"]],
        uv_scale=0.35,
    )

    _link_collection_instance(bpy, col, "DESUR_RoofAC_01", "_Tpl_INTB_BK_Rooftop_AC", (223.8, 56.2, 4.46), ang_ee, 1.45)
    _link_collection_instance(bpy, col, "DESUR_RoofAC_02", "_Tpl_INTB_BK_Rooftop_AC", (229.6, 59.5, 4.50), ang_ee, 1.45)
    _link_collection_instance(bpy, col, "DESUR_RoofAC_03", "_Tpl_INTB_BK_Rooftop_AC", (239.0, 65.5, 4.44), ang_ee, 1.35)
    _link_collection_instance(bpy, col, "DESUR_RoofVent_01", "_Tpl_INTB_BK_Rooftop_Vent", (220.4, 50.0, 4.35), ang_ee, 1.05)
    for idx_ac, (ax_w, ay_w) in enumerate(((218.8, 54.0), (229.4, 65.0), (235.6, 68.8), (242.6, 69.8)), 1):
        _link_collection_instance(bpy, col, f"DESUR_SplitAC_Este_{idx_ac:02d}", "_Tpl_outdoor_ac_unit", (ax_w, ay_w, 2.30), ang_ee + math.pi, 0.95)

    _build_flagpoles_and_flag(bpy, bmesh, col, mats, (230.2, 66.2), 3.85)

    # ------------------------------------------------------------------
    # MÓDULO D: Edificio Secundario SW + Anexo Terracota + Cobertizo Oscuro
    # ------------------------------------------------------------------
    sw_cfg = geo_s["edificio_secundario_sw_osm_953212122"]
    sw_verts = [(float(p[0]), float(p[1])) for p in sw_cfg["vertices_enu"]]
    _build_articulated_building(
        bpy, bmesh, col, "DESUR_Edif_Secundario_SW", sw_verts,
        z_floor=0.06, wall_h=3.35, zocalo_h=1.00, fascia_h=0.22,
        mats=[mats["muro_blanco"], mats["zocalo_rojo"], mats["muro_blanco"], mats["techo_gris_sw"], mats["metal_galv"]],
        parapet_h=3.62, add_gutters=False,
    )
    bm_swd = bmesh.new()
    # [0]=muro_blanco, [1]=porton, [2]=vidrio, [3]=metal_galv, [4]=tanque_azul
    _add_water_tank(bm_swd, bmesh, 206.4, 52.8, 3.42, mat_tank=4, mat_steel=3, radius=0.52, height=1.10)
    _add_detailed_window(bm_swd, bmesh, sw_verts[1], sw_verts[2], 0.32, 1.6, 2.02, 2.75, out_sign=1.0, mat_frame=1, mat_glass=2, mat_conc=0, bar_spacing=0.16)
    _add_detailed_window(bm_swd, bmesh, sw_verts[1], sw_verts[2], 0.72, 1.6, 2.02, 2.75, out_sign=1.0, mat_frame=1, mat_glass=2, mat_conc=0, bar_spacing=0.16)
    _finish_mesh_obj(bpy, bmesh, bm_swd, "DESUR_Edif_SW_Detalles", col, [mats["muro_blanco"], mats["porton"], mats["vidrio"], mats["metal_galv"], mats["tanque_azul"]], uv_scale=0.35)
    _link_collection_instance(bpy, col, "DESUR_RoofAC_SW_01", "_Tpl_INTB_BK_Rooftop_AC", (210.8, 55.1, 3.42), math.radians(30.1), 1.15)

    at_cfg = geo_s["anexos_nw"]["modulo_techo_terracota"]
    bm_at = bmesh.new()
    at_sx, at_sy, at_h = [float(v) for v in at_cfg["size_xyz_m"]]
    _add_box(bm_at, bmesh, (0.0, 0.0, 0.48), (at_sx, at_sy, 1.08), mat_idx=1)
    _add_box(bm_at, bmesh, (0.0, 0.0, 1.88), (at_sx, at_sy, at_h - 1.0), mat_idx=0)
    _add_box(bm_at, bmesh, (0.0, 0.0, at_h + 0.08), (at_sx + 0.48, at_sy + 0.56, 0.05), rot_x=math.radians(-6.0), mat_idx=2)
    for py_a in (-at_sy * 0.4, 0.0, at_sy * 0.4):
        _add_box(bm_at, bmesh, (0.0, py_a, at_h + 0.01), (at_sx + 0.36, 0.06, 0.08), mat_idx=3)
    anexo_t = _finish_mesh_obj(
        bpy, bmesh, bm_at, "DESUR_Anexo_Terracota", col,
        [mats["muro_blanco"], mats["zocalo_rojo"], mats["techo_terracota"], mats["porton"]],
        uv_scale=0.40,
    )
    anexo_t.location = (float(at_cfg["center_enu"][0]), float(at_cfg["center_enu"][1]), 0.0)
    anexo_t.rotation_euler = (0.0, 0.0, math.radians(float(at_cfg["rot_z_deg"])))
    _link_collection_instance(bpy, col, "DESUR_SplitAC_Anexo", "_Tpl_outdoor_ac_unit", (209.6, 56.2, 1.85), math.radians(121.0), 0.90)

    cb_cfg = geo_s["anexos_nw"]["cobertizo_oscuro_sw"]
    bm_cb = bmesh.new()
    cb_sx, cb_sy, cb_h = [float(v) for v in cb_cfg["size_xyz_m"]]
    _add_box(bm_cb, bmesh, (0.0, 0.0, cb_h), (cb_sx + 0.32, cb_sy + 0.32, 0.05), rot_x=math.radians(-4.5), mat_idx=1)
    for py_c in (-cb_sy * 0.42, 0.0, cb_sy * 0.42):
        _add_box(bm_cb, bmesh, (0.0, py_c, cb_h - 0.08), (cb_sx + 0.16, 0.06, 0.09), mat_idx=0)
    for sx in (-cb_sx * 0.45, 0.0, cb_sx * 0.45):
        for sy in (-cb_sy * 0.44, cb_sy * 0.44):
            _add_cylinder(bm_cb, bmesh, (sx, sy, cb_h * 0.5), 0.055, 0.055, cb_h + 0.06, segments=10, mat_idx=0)
    cobertizo = _finish_mesh_obj(bpy, bmesh, bm_cb, "DESUR_Cobertizo_Oscuro_SW", col, [mats["porton"], mats["techo_carbon"]], uv_scale=0.40)
    cobertizo.location = (float(cb_cfg["center_enu"][0]), float(cb_cfg["center_enu"][1]), 0.0)
    cobertizo.rotation_euler = (0.0, 0.0, math.radians(float(cb_cfg["rot_z_deg"])))

    # ------------------------------------------------------------------
    # MÓDULO E: Patios sin solape + Aceras exteriores NW + Brocales + Muro interior 3:1
    # ------------------------------------------------------------------
    patios_cfg = geo_s["losas_patios_sin_solape_enu"]
    sw_poly = [(float(p[0]), float(p[1])) for p in patios_cfg["patio_sw_concreto_poly"]]
    ne_poly = [(float(p[0]), float(p[1])) for p in patios_cfg["patio_ne_asfalto_poly"]]
    _create_slab(bpy, bmesh, col, "DESUR_Patio_SW_Concreto", sw_poly, -0.16, -0.04, mats["patio_sw"], uv_scale=1.0)
    _create_slab(bpy, bmesh, col, "DESUR_Patio_NE_Asfalto", ne_poly, -0.16, -0.04, mats["patio_ne"], uv_scale=0.25)

    ext_sw_stats = _build_exterior_nw_sidewalks(bpy, bmesh, col, perim_xy, mats)

    bm_br = bmesh.new()
    j_nw_0 = (p2[0] + tx_m * 2.5 - nx_out * 2.05, p2[1] + ty_m * 2.5 - ny_out * 2.05)
    j_nw_1 = (p3[0] - tx_m * 2.0 - nx_out * 2.05, p3[1] - ty_m * 2.0 - ny_out * 2.05)
    _add_curb_ring_to_bm(bm_br, bmesh, [j_nw_0, j_nw_1], False, 0.22, -0.12, 0.11, mat_idx=0, chamfer=0.02)
    _add_curb_ring_to_bm(bm_br, bmesh, [(240.2, 73.1), (226.8, 64.6), (224.8, 67.6), (222.5, 66.2), (224.2, 63.4), (214.2, 57.1)], False, 0.22, -0.12, 0.11, mat_idx=0, chamfer=0.02)

    # 4 jardineras amarillas para palmas Bismarckia (retraidas 2.90 m dentro de P2->P3)
    palm_spots = [
        (p2[0] + tx_m * s_p - nx_out * 2.90, p2[1] + ty_m * s_p - ny_out * 2.90)
        for s_p in (5.0, 16.5, 29.5, 41.5)
    ]
    bm_psoil = bmesh.new()
    ux_r, uy_r = math.cos(ang_ee), math.sin(ang_ee)
    nx_r, ny_r = -uy_r, ux_r
    for px_p, py_p in palm_spots:
        rad = 1.02
        ring = [
            (px_p - ux_r * rad - nx_r * rad, py_p - uy_r * rad - ny_r * rad),
            (px_p + ux_r * rad - nx_r * rad, py_p + uy_r * rad - ny_r * rad),
            (px_p + ux_r * rad + nx_r * rad, py_p + uy_r * rad + ny_r * rad),
            (px_p - ux_r * rad + nx_r * rad, py_p - uy_r * rad + ny_r * rad),
        ]
        _add_curb_ring_to_bm(bm_br, bmesh, ring, True, 0.18, -0.12, 0.11, mat_idx=0, chamfer=0.02)
        tv = [bm_psoil.verts.new((q[0], q[1], 0.04)) for q in ring]
        bv = [bm_psoil.verts.new((q[0], q[1], -0.12)) for q in ring]
        ft = bm_psoil.faces.new(tv); fb = bm_psoil.faces.new(list(reversed(bv)))
        for k in range(4):
            kn = (k + 1) % 4
            bm_psoil.faces.new((bv[k], bv[kn], tv[kn], tv[k]))
        bmesh.ops.triangulate(bm_psoil, faces=[ft, fb], quad_method="BEAUTY", ngon_method="EAR_CLIP")
    _finish_mesh_obj(bpy, bmesh, bm_br, "DESUR_Brocal_Amarillo_Patio", col, [mats["brocal_amarillo"]], do_up_z=True, up_z_mid=-0.005, uv_scale=0.5)
    _finish_mesh_obj(bpy, bmesh, bm_psoil, "DESUR_Jardineras_Tierra", col, [mats["tierra_ext"]], do_up_z=True, up_z_mid=-0.04, uv_scale=0.25)

    # Rayado blanco Patio NE (Z=-0.028 => +12 mm sobre patio)
    bm_st = bmesh.new()
    ux_a, uy_a = math.cos(ang_ee), math.sin(ang_ee)
    nx_a, ny_a = -uy_a, ux_a
    half_lw = 0.065
    row1_origin = (218.0, 59.8)
    for k in range(10):
        s_u = k * 2.6
        p0_s = (row1_origin[0] + ux_a * s_u, row1_origin[1] + uy_a * s_u)
        p1_s = (p0_s[0] + nx_a * 5.0, p0_s[1] + ny_a * 5.0)
        bm_st.faces.new((
            bm_st.verts.new((p0_s[0] - ux_a * half_lw, p0_s[1] - uy_a * half_lw, -0.028)),
            bm_st.verts.new((p0_s[0] + ux_a * half_lw, p0_s[1] + uy_a * half_lw, -0.028)),
            bm_st.verts.new((p1_s[0] + ux_a * half_lw, p1_s[1] + uy_a * half_lw, -0.028)),
            bm_st.verts.new((p1_s[0] - ux_a * half_lw, p1_s[1] - uy_a * half_lw, -0.028)),
        ))
    row2_origin = (212.5, 70.0)
    for k in range(7):
        s_u = k * 2.6
        p0_s = (row2_origin[0] + ux_a * s_u, row2_origin[1] + uy_a * s_u)
        p1_s = (p0_s[0] - nx_a * 4.8, p0_s[1] - ny_a * 4.8)
        bm_st.faces.new((
            bm_st.verts.new((p0_s[0] - ux_a * half_lw, p0_s[1] - uy_a * half_lw, -0.028)),
            bm_st.verts.new((p0_s[0] + ux_a * half_lw, p0_s[1] + uy_a * half_lw, -0.028)),
            bm_st.verts.new((p1_s[0] + ux_a * half_lw, p1_s[1] + uy_a * half_lw, -0.028)),
            bm_st.verts.new((p1_s[0] - ux_a * half_lw, p1_s[1] - uy_a * half_lw, -0.028)),
        ))
    _finish_mesh_obj(bpy, bmesh, bm_st, "DESUR_Rayado_PatioNE", col, [mats["pintura_blanca"]], do_up_z=True, up_z_mid=None, uv_scale=0.5)

    # Muro interior vinotinto: exacto 7.20 m x 2.40 m (ratio 3.000:1 identico a PNG 1536x512!)
    dx_e, dy_e = p2[0] - p1[0], p2[1] - p1[1]
    ln_e = math.hypot(dx_e, dy_e)
    tx_e, ty_e = dx_e / ln_e, dy_e / ln_e
    nx_ein, ny_ein = -ty_e, tx_e
    assert nx_ein < -0.5, f"Normal muro interior inesperada: {(nx_ein, ny_ein)}"
    t_mid = 0.575
    t_half = (7.20 * 0.5) / ln_e
    wp_l = (p1[0] + dx_e * (t_mid - t_half) + nx_ein * 0.34, p1[1] + dy_e * (t_mid - t_half) + ny_ein * 0.34)
    wp_r = (p1[0] + dx_e * (t_mid + t_half) + nx_ein * 0.34, p1[1] + dy_e * (t_mid + t_half) + ny_ein * 0.34)
    _, patio_sign_nrm = _build_image_panel_quad(bpy, bmesh, col, "DESUR_Muro_Patio_CZ52", wp_r, wp_l, 0.05, 2.45, mats["muro_patio"])
    bm_mpb = bmesh.new()
    _add_oriented_seg_box(bm_mpb, bmesh, wp_l, wp_r, 0.22, -0.08, 2.52, perp_off=-0.12)
    _finish_mesh_obj(bpy, bmesh, bm_mpb, "DESUR_Muro_Patio_CZ52_Respaldo", col, [mats["zocalo_rojo"]], uv_scale=0.35)

    for idx_l, (lx, ly, lrz) in enumerate(((240.8, 86.2, -145.0), (206.5, 65.0, -58.0), (194.0, 25.0, 122.0)), 1):
        _link_collection_instance(bpy, col, f"DESUR_Poste_Patio_{idx_l:02d}", "_Tpl_Poste_Latigo_Simple_SVBC", (lx, ly, -0.04), math.radians(lrz), 1.0)

    # ------------------------------------------------------------------
    # MÓDULO F: Flota vehicular REAL (Patio NE + 5 vehículos BlenderKit Patio SW)
    # ------------------------------------------------------------------
    ne_tpls = [
        ("_Tpl_M3_suv_blanco", 1.0, -0.029),
        ("_Tpl_M3_auto_plata", 0.92, -0.043),
        ("_Tpl_sedan_plata", 0.84, -0.064),
    ]
    ne_veh_count = 0
    rz_nw = math.atan2(nx_a, -ny_a)
    for slot_i in (0, 1, 3, 4, 6, 8):
        tpl_n, scl, z_off = ne_tpls[ne_veh_count % len(ne_tpls)]
        s_u = (slot_i + 0.5) * 2.6
        vx = row1_origin[0] + ux_a * s_u + nx_a * 2.55
        vy = row1_origin[1] + uy_a * s_u + ny_a * 2.55
        if _link_collection_instance(bpy, col, f"DESUR_Veh_NE_{ne_veh_count + 1:02d}", tpl_n, (vx, vy, z_off), rz_nw, scl):
            ne_veh_count += 1
    rz_se = math.atan2(-nx_a, ny_a)
    for slot_i in (1, 3, 5):
        tpl_n, scl, z_off = ne_tpls[ne_veh_count % len(ne_tpls)]
        s_u = (slot_i + 0.5) * 2.6
        vx = row2_origin[0] + ux_a * s_u - nx_a * 2.45
        vy = row2_origin[1] + uy_a * s_u - ny_a * 2.45
        if _link_collection_instance(bpy, col, f"DESUR_Veh_NE_{ne_veh_count + 1:02d}", tpl_n, (vx, vy, z_off), rz_se, scl):
            ne_veh_count += 1

    # Patio SW táctico: 5 vehículos REALES BlenderKit saneados (cero cajas Minecraft!)
    sw_placements = [
        ("DESUR_Veh_Tropa_01", "troop_truck", (179.4, 22.8, -0.04), 212.3),
        ("DESUR_Veh_Ballena_01", "apc_ballena", (184.2, 29.2, -0.04), 212.3),
        ("DESUR_Veh_VN4_01", "armored_4x4", (189.2, 26.0, -0.04), 212.3),
        ("DESUR_Veh_VN4_02", "tactical_4x4", (194.2, 29.2, -0.04), 212.3),
        ("DESUR_Veh_Hilux_01", "pickup_hilux", (199.0, 32.4, -0.04), 212.3),
    ]
    sw_veh_count = 0
    for vname, role, vloc, vrz in sw_placements:
        if role in bk_veh_tpls:
            _link_collection_instance(bpy, col, vname, bk_veh_tpls[role].name, vloc, math.radians(vrz), 1.0)
            sw_veh_count += 1

    # ------------------------------------------------------------------
    # MÓDULO G: Paisajismo Fotorrealista Completo (0 MB VRAM extra, 0 blobs facetados)
    # ------------------------------------------------------------------
    rng_veg = random.Random(5209)
    for idx_p, (px_p, py_p) in enumerate(palm_spots, 1):
        _link_collection_instance(
            bpy, col, f"DESUR_Palma_Bismarckia_{idx_p:02d}", "_Tpl_Bismarckia_Nobilis_Real",
            (px_p, py_p, 0.04), rng_veg.uniform(0.0, math.tau), rng_veg.uniform(0.62, 0.72),
        )

    ch_cfg = geo_s["anexos_nw"]["churuata_patio"]
    _build_churuata(
        bpy, bmesh, col, "DESUR_Churuata_Patio",
        (float(ch_cfg["center_enu"][0]), float(ch_cfg["center_enu"][1])),
        -0.04, float(ch_cfg["radio_m"]), float(ch_cfg["altura_m"]), mats,
    )
    # Arbustos ornamentales junto a la churuata
    for idx_oc, (ox, oy) in enumerate(((233.4, 82.8), (239.2, 82.6), (239.5, 86.4)), 1):
        _link_collection_instance(bpy, col, f"DESUR_Arbusto_Churuata_{idx_oc:02d}", "_Tpl_INTB_PH_Shrub_B", (ox, oy, -0.04), rng_veg.uniform(0.0, math.tau), rng_veg.uniform(0.55, 0.72))

    # Filtro estricto >= 3.5 m respecto a calzadas/rampas Gate 5
    road_objs = [
        bpy.data.objects[nm] for nm in ("M3_Av_Aeropuerto_Calzada_Norte", "B1_Orfa_SO_Rampa_Acceso", "B1_Orfa_SO_Rampa_Norte")
        if nm in bpy.data.objects and bpy.data.objects[nm].type == "MESH"
    ]
    road_bbs = []
    for ro in road_objs:
        mw = ro.matrix_world
        pts = [mw @ Vector(c) for c in ro.bound_box]
        road_bbs.append((min(p.x for p in pts), max(p.x for p in pts), min(p.y for p in pts), max(p.y for p in pts), ro))

    def _is_clear_for_tree(x: float, y: float, min_dist: float = 3.5) -> bool:
        if _point_in_poly_2d(x, y, perim_xy):
            return False
        if _dist_to_poly_boundary(x, y, perim_xy) < 2.2:
            return False
        for x0, x1, y0, y1, ro in road_bbs:
            if (x0 - min_dist) <= x <= (x1 + min_dist) and (y0 - min_dist) <= y <= (y1 + min_dist):
                mw = ro.matrix_world
                inv = mw.inverted()
                ok, loc_l, _, _ = ro.closest_point_on_mesh(inv @ Vector((x, y, 0.0)))
                if ok:
                    pw = mw @ loc_l
                    if math.hypot(pw.x - x, pw.y - y) < min_dist:
                        return False
        return True

    se_dx, se_dy = p1[0] - p0[0], p1[1] - p0[1]
    se_ln = math.hypot(se_dx, se_dy)
    se_tx, se_ty = se_dx / se_ln, se_dy / se_ln
    se_nx, se_ny = se_ty, -se_tx

    tree_choices = ("_Tpl_shade_tree_a", "_Tpl_Mango_Tree_NE", "_Tpl_shade_tree_a", "_Tpl_Date_Palm_SVBC")
    trees_placed = 0
    shrubs_placed = 0

    # Cortina trasera SE (P0 -> P1) + doble fila densa
    for i in range(18):
        s = 1.0 + i * (se_ln / 17.0)
        off = rng_veg.uniform(3.2, 7.6)
        cx_t = p0[0] + se_tx * s + se_nx * off + rng_veg.uniform(-1.0, 1.0)
        cy_t = p0[1] + se_ty * s + se_ny * off + rng_veg.uniform(-1.0, 1.0)
        if not _is_clear_for_tree(cx_t, cy_t, 3.5):
            continue
        tpl_t = tree_choices[i % len(tree_choices)]
        sc_t = rng_veg.uniform(0.95, 1.25) if "Mango" in tpl_t else rng_veg.uniform(1.00, 1.48)
        _link_collection_instance(bpy, col, f"DESUR_Arbol_SE_{trees_placed + 1:02d}", tpl_t, (cx_t, cy_t, -0.04), rng_veg.uniform(0.0, math.tau), sc_t)
        trees_placed += 1

    # Cortina exterior NE (P1 -> P2)
    ne_nx_out, ne_ny_out = ty_e, -tx_e
    if ne_nx_out < 0.0:
        ne_nx_out, ne_ny_out = -ne_nx_out, -ne_ny_out
    for i in range(8):
        s = 3.0 + i * ((ln_e - 6.0) / 7.0)
        off = rng_veg.uniform(3.4, 6.2)
        cx_t = p1[0] + tx_e * s + ne_nx_out * off
        cy_t = p1[1] + ty_e * s + ne_ny_out * off
        if not _is_clear_for_tree(cx_t, cy_t, 3.5):
            continue
        tpl_t = "_Tpl_shade_tree_a" if (i % 2 == 0) else "_Tpl_Mango_Tree_NE"
        _link_collection_instance(bpy, col, f"DESUR_Arbol_NE_{trees_placed + 1:02d}", tpl_t, (cx_t, cy_t, -0.04), rng_veg.uniform(0.0, math.tau), rng_veg.uniform(0.98, 1.32))
        trees_placed += 1

    # Esquina SO fuera de P0/P5
    for cx_s, cy_s in ((170.0, 12.0), (168.5, 17.5), (167.2, 23.2), (166.4, 29.0), (173.8, 9.5)):
        if _is_clear_for_tree(cx_s, cy_s, 3.5):
            _link_collection_instance(bpy, col, f"DESUR_Arbol_SO_{trees_placed + 1:02d}", "_Tpl_shade_tree_a", (cx_s, cy_s, -0.04), rng_veg.uniform(0.0, math.tau), rng_veg.uniform(1.05, 1.42))
            trees_placed += 1

    shrub_tpls = ("_Tpl_INTB_PH_Shrub_A", "_Tpl_INTB_PH_Shrub_B", "_Tpl_INTB_PH_Shrub_C", "_Tpl_INTB_PH_Shrub_D")
    for i in range(18):
        s = 0.5 + i * (se_ln / 17.0)
        off = rng_veg.uniform(2.5, 4.4)
        sx = p0[0] + se_tx * s + se_nx * off
        sy = p0[1] + se_ty * s + se_ny * off
        if _is_clear_for_tree(sx, sy, 3.5):
            _link_collection_instance(bpy, col, f"DESUR_Arbusto_SE_{shrubs_placed + 1:02d}", shrub_tpls[i % 4], (sx, sy, -0.08), rng_veg.uniform(0.0, math.tau), rng_veg.uniform(0.85, 1.22))
            shrubs_placed += 1

    # ------------------------------------------------------------------
    # Verificaciones e integridad antes de guardar
    # ------------------------------------------------------------------
    bpy.context.view_layer.update()
    m3_veh_post = len([o for o in bpy.data.objects if o.name.startswith("M3_Vehiculo_Via_")])
    if not sandbox_mode:
        assert m3_veh_post == 14, f"Gate 6 violado: M3_Vehiculo_Via_* = {m3_veh_post}"
    for nm, snap0 in pre_snap.items():
        snap1 = _obj_snap(nm)
        assert snap1 == snap0, f"Objeto protegido modificado: {nm} {snap0} -> {snap1}"

    subsurf_bad = [
        f"{o.name}:{m.name}={m.render_levels}"
        for o in col.objects if o.type == "MESH"
        for m in o.modifiers if m.type == "SUBSURF" and int(m.render_levels) >= 2
    ]
    assert not subsurf_bad, f"SUBSURF >= 2 detectado en objetos nuevos: {subsurf_bad}"

    realize_bad = [
        ng.name for ng in bpy.data.node_groups
        if ng.name.startswith("GN_DESUR_") and any(n.type == "REALIZE_INSTANCES" for n in ng.nodes)
    ]
    assert not realize_bad, f"PROHIBIDO RealizeInstances: {realize_bad}"

    for fn in (Path(MURAL_REL_PATH).name, Path(PATIO_SIGN_REL_PATH).name):
        im = bpy.data.images.get(fn)
        assert im is not None and im.packed_file is not None, f"Textura PIL sin empaquetar: {fn}"

    saved_path = safe_save_blend(bpy, output_path, compress=True, relative_remap=(not sandbox_mode))
    report = {
        "blend_output": str(saved_path),
        "blender_version": bpy.app.version_string,
        "collection": col_name,
        "new_objects_count": len(col.objects),
        "legacy_removed": removed,
        "legacy_hidden": hidden,
        "legacy_moved": moved,
        "weeds_pruned_inside_p0_p5": weeds_pruned,
        "mural_nw_normal": mural_nrm,
        "patio_sign_normal": patio_sign_nrm,
        "ext_nw_sidewalk_stats": ext_sw_stats,
        "ne_vehicles_count": ne_veh_count,
        "sw_tactical_vehicles_count": sw_veh_count,
        "sw_tactical_templates_loaded": sorted(bk_veh_tpls.keys()),
        "palms_count": len(palm_spots),
        "trees_count": trees_placed,
        "shrubs_count": shrubs_placed,
        "m3_vehiculo_via_count": m3_veh_post,
        "subsurf_ge2_new": subsurf_bad,
        "realize_instances_new": realize_bad,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[DESUR_L10_2_OK] objs={len(col.objects)} removed={len(removed)} hidden={len(hidden)} "
        f"moved={len(moved)} ne_veh={ne_veh_count} sw_veh={sw_veh_count} trees={trees_placed} "
        f"shrubs={shrubs_placed} M3_Veh={m3_veh_post} -> {saved_path.name}",
        flush=True,
    )
    return 0


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Reconstrucción fiel 1:1 de DESUR-PLC / CZGNB-52 (L10.2)")
    p.add_argument("--generate-textures-only", action="store_true", help="Genera solo las 2 texturas PIL (Python del sistema).")
    p.add_argument("--spec", default="04_Trabajo en equipo/spec_desur_plc_czgnb52.json")
    p.add_argument("--output", default="escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend")
    p.add_argument("--report-json", default="renders/trabajo/00_realismo_qa/desur_plc_l10/build_desur_report.json")
    p.add_argument("--sandbox-mode", action="store_true", help="Permite correr en sandbox ligero sin M3_Vehiculo_Via_* 14/14 y sin relative_remap.")
    return p.parse_args(argv)


def main() -> int:
    args = _parse_args()
    if args.generate_textures_only:
        res = generate_desur_textures(REPO_ROOT)
        print(f"[DESUR_TEX_OK] {json.dumps(res, ensure_ascii=False)}", flush=True)
        return 0
    spec_p = Path(args.spec)
    if not spec_p.is_absolute():
        spec_p = REPO_ROOT / spec_p
    out_p = Path(args.output)
    if not out_p.is_absolute():
        out_p = REPO_ROOT / out_p
    rep_p = Path(args.report_json)
    if not rep_p.is_absolute():
        rep_p = REPO_ROOT / rep_p
    return _build_desur_scene(spec_p, out_p, rep_p, sandbox_mode=bool(args.sandbox_mode))


if __name__ == "__main__":
    raise SystemExit(main())
