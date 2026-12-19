"""
scripts/preparar_senalizacion.py

1. Descarga el asset gratuito de BlenderKit "Metal 3D Bathroom Signage"
   (`asset_base_id: e8b63a0a-8934-41b5-96ab-d55717bda7bf`) en
   `escenas/assets/models/senalizacion/metal_3d_bathroom_signage.blend`.
2. Genera mapas PBR de alta resolución (`_color.png`, `_metallic.png`,
   `_roughness.png`, `_bump.png`) en `escenas/assets/textures/senalizacion/`
   para:
   - 13 placas arquitectónicas de aulas y secciones (aluminio cepillado +
     barra lateral azul IUAC `#1F6A9C` + tipografía limpia).
   - 3 fondos de señalizadores de baños (`bano_damas`, `bano_caballeros`,
     `bano_mixto`) con zona superior despejada para montar las figuras 3D.
3. Genera una hoja de contacto `renders/preview_placas_2d.png` para revisión.

Uso:
    python scripts/preparar_senalizacion.py
"""
from __future__ import annotations

import json
import urllib.request
import uuid
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODEL_DEST = (
    PROJECT_ROOT
    / "escenas"
    / "assets"
    / "models"
    / "senalizacion"
    / "metal_3d_bathroom_signage.blend"
)
TEX_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "senalizacion"
PREVIEW_PATH = PROJECT_ROOT / "renders" / "preview_placas_2d.png"

BK_ASSET_ID = "e8b63a0a-8934-41b5-96ab-d55717bda7bf"
BK_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

# Paleta arquitectónica institucional (sRGB 0..255)
ALU_BASE = (218, 224, 230)
IUAC_BLUE = (31, 106, 156)  # #1F6A9C
TEXT_DARK = (26, 34, 43)    # #1A222B
KICKER_GRAY = (86, 100, 115)  # #566473
RULE_GRAY = (152, 164, 176)   # #98A4B0

FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\bahnschrift.ttf"),
    Path(r"C:\Windows\Fonts\segoeuib.ttf"),
    Path(r"C:\Windows\Fonts\segoeui.ttf"),
    Path(r"C:\Windows\Fonts\arialbd.ttf"),
)

# (id, kicker, title, width_m, height_m)
ROOM_PLAQUES: tuple[tuple[str, str, str, float, float], ...] = (
    ("auditorio", "SALA DE EVENTOS", "AUDITORIO", 0.42, 0.11),
    ("cafeteria", "SERVICIOS", "CAFETERÍA", 0.30, 0.095),
    ("coord_academica", "ADMINISTRACIÓN", "COORDINACIÓN ACADÉMICA", 0.32, 0.10),
    ("dir_academica", "DIRECCIÓN", "DIRECCIÓN ACADÉMICA", 0.32, 0.10),
    ("aula_golf", "AULA", "GOLF", 0.30, 0.095),
    ("aula_india", "AULA", "INDIA", 0.30, 0.095),
    ("aula_hotel", "AULA", "HOTEL", 0.30, 0.095),
    ("aula_november", "AULA", "NOVEMBER", 0.30, 0.095),
    ("aula_juliett", "AULA", "JULIETT", 0.26, 0.095),
    ("aula_kilo", "AULA · TALLER", "KILO", 0.28, 0.095),
    ("aula_lima", "AULA", "LIMA", 0.26, 0.095),
    ("aula_mike", "AULA · COMPUTACIÓN", "MIKE", 0.30, 0.095),
    ("cuarto_servicio", "SERVICIOS", "CUARTO DE SERVICIO", 0.28, 0.095),
)

# (id, label, width_m, height_m, is_mixto)
BATH_PLAQUES: tuple[tuple[str, str, float, float, bool], ...] = (
    ("bano_damas", "DAMAS", 0.18, 0.18, False),
    ("bano_caballeros", "CABALLEROS", 0.18, 0.18, False),
    ("bano_mixto", "BAÑO MIXTO", 0.24, 0.18, True),
)


def download_blenderkit_model(dest: Path, asset_id: str) -> None:
    if dest.exists() and dest.stat().st_size > 10_000:
        print(f"[SKIP] Ya existe {dest.name} ({dest.stat().st_size / 1e3:.1f} KB)")
        return

    dest.parent.mkdir(parents=True, exist_ok=True)
    search_url = (
        f"https://www.blenderkit.com/api/v1/search/"
        f"?query=asset_base_id:{asset_id}&dict_parameters=1"
    )
    with urllib.request.urlopen(
        urllib.request.Request(search_url, headers=BK_HEADERS), timeout=30
    ) as resp:
        results = json.loads(resp.read().decode("utf-8")).get("results", [])

    assert results, f"No se encontró el asset de BlenderKit {asset_id}"
    res = results[0]
    by_type = {f.get("fileType"): f for f in res.get("files", []) if f.get("downloadUrl")}
    entry = by_type.get("blend")
    assert entry is not None, f"El asset {asset_id} no tiene archivo 'blend': {list(by_type)}"

    dl_url = entry["downloadUrl"] + f"?scene_uuid={uuid.uuid4()}"
    with urllib.request.urlopen(
        urllib.request.Request(dl_url, headers=BK_HEADERS), timeout=30
    ) as resp:
        fp = json.loads(resp.read().decode("utf-8")).get("filePath")
    assert fp, "No se obtuvo filePath desde BlenderKit"

    with urllib.request.urlopen(
        urllib.request.Request(fp, headers=BK_HEADERS), timeout=120
    ) as resp, open(dest, "wb") as f:
        while True:
            chunk = resp.read(1024 * 128)
            if not chunk:
                break
            f.write(chunk)

    print(f"[OK] Descargado {dest.name} ({dest.stat().st_size / 1e3:.1f} KB)")


def load_font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def make_brushed_aluminum_maps(
    w: int, h: int, seed: int = 42
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Genera mapas RGB, metallic, roughness y bump deterministas de aluminio cepillado horizontal."""
    rng = np.random.default_rng(seed)
    # Rayas horizontales suaves (1D por fila + leve variación a lo largo de X)
    row_noise = rng.normal(0.0, 1.0, size=(h, 1)).astype(np.float32)
    # Suavizado vertical leve y variación horizontal de baja frecuencia
    fine = rng.normal(0.0, 0.35, size=(h, max(16, w // 16))).astype(np.float32)
    fine_img = Image.fromarray(fine, mode="F").resize((w, h), resample=Image.BILINEAR)
    streak = 0.72 * row_noise + 0.28 * np.asarray(fine_img, dtype=np.float32)
    streak = np.clip(streak, -2.5, 2.5)

    # Gradiente sutil vertical para naturalidad metálica
    v_grad = np.linspace(4.0, -4.0, h, dtype=np.float32)[:, None]

    color = np.zeros((h, w, 3), dtype=np.uint8)
    for c_idx, base_val in enumerate(ALU_BASE):
        ch = np.clip(base_val + streak * 4.5 + v_grad, 0, 255).astype(np.uint8)
        color[:, :, c_idx] = ch

    metallic = np.full((h, w), 215, dtype=np.uint8)
    roughness = np.clip(78.0 - streak * 5.0, 56, 108).astype(np.uint8)
    bump = np.clip(128.0 + streak * 10.0, 60, 200).astype(np.uint8)
    return color, metallic, roughness, bump


def fit_text_size(
    draw: ImageDraw.ImageDraw,
    text: str,
    start_size: int,
    max_width: int,
    min_size: int = 28,
) -> ImageFont.FreeTypeFont:
    size = start_size
    while size >= min_size:
        font = load_font(size)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return font
        size -= 3
    return load_font(min_size)


def draw_tracked_text(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: int | tuple[int, int, int],
    tracking: int = 4,
) -> None:
    cur_x = x
    for ch in text:
        draw.text((cur_x, y), ch, font=font, fill=fill)
        bbox = draw.textbbox((0, 0), ch, font=font)
        adv = max(1, bbox[2] - bbox[0])
        cur_x += adv + tracking + (int(font.size * 0.22) if ch == " " else 0)


def save_pbr_set(
    out_dir: Path,
    stem: str,
    color_arr: np.ndarray,
    metal_arr: np.ndarray,
    rough_arr: np.ndarray,
    bump_arr: np.ndarray,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    color_path = out_dir / f"{stem}_color.png"
    Image.fromarray(color_arr, mode="RGB").save(color_path)
    Image.fromarray(metal_arr, mode="L").save(out_dir / f"{stem}_metallic.png")
    Image.fromarray(rough_arr, mode="L").save(out_dir / f"{stem}_roughness.png")
    Image.fromarray(bump_arr, mode="L").save(out_dir / f"{stem}_bump.png")
    return color_path


def generate_room_plaque(
    stem: str, kicker: str, title: str, width_m: float, height_m: float, seed: int
) -> Path:
    w = 2048
    h = max(480, int(round(w * (height_m / width_m))))
    color_arr, metal_arr, rough_arr, bump_arr = make_brushed_aluminum_maps(w, h, seed=seed)

    im_col = Image.fromarray(color_arr, mode="RGB")
    im_met = Image.fromarray(metal_arr, mode="L")
    im_rgh = Image.fromarray(rough_arr, mode="L")
    im_bmp = Image.fromarray(bump_arr, mode="L")

    d_col = ImageDraw.Draw(im_col)
    d_met = ImageDraw.Draw(im_met)
    d_rgh = ImageDraw.Draw(im_rgh)
    d_bmp = ImageDraw.Draw(im_bmp)

    # Barra lateral azul IUAC (con margen izquierdo y vertical limpio para standoffs)
    bar_x0 = int(w * 0.068)
    bar_x1 = bar_x0 + max(18, int(w * 0.016))
    bar_y0 = int(h * 0.16)
    bar_y1 = int(h * 0.84)
    for d, val in ((d_col, IUAC_BLUE), (d_met, 0), (d_rgh, 128), (d_bmp, 136)):
        d.rectangle([bar_x0, bar_y0, bar_x1, bar_y1], fill=val)

    text_x = bar_x1 + int(w * 0.038)
    right_margin = int(w * 0.075)
    max_text_w = w - text_x - right_margin

    # Kicker discreto arriba + línea fina + título principal
    kicker_font = load_font(max(34, int(h * 0.135)))
    title_font = fit_text_size(d_col, title, start_size=int(h * 0.285), max_width=max_text_w)

    kicker_y = int(h * 0.20)
    rule_y = int(h * 0.425)
    title_bbox = d_col.textbbox((0, 0), title, font=title_font)
    title_h = title_bbox[3] - title_bbox[1]
    title_y = int(h * 0.50) + max(0, (int(h * 0.34) - title_h) // 2) - title_bbox[1]

    draw_tracked_text(d_col, text_x, kicker_y, kicker, kicker_font, KICKER_GRAY, tracking=4)
    draw_tracked_text(d_met, text_x, kicker_y, kicker, kicker_font, 0, tracking=4)
    draw_tracked_text(d_rgh, text_x, kicker_y, kicker, kicker_font, 132, tracking=4)
    draw_tracked_text(d_bmp, text_x, kicker_y, kicker, kicker_font, 120, tracking=4)

    rule_x1 = w - right_margin
    rule_h = max(3, int(h * 0.008))
    d_col.rectangle([text_x, rule_y, rule_x1, rule_y + rule_h], fill=RULE_GRAY)
    d_met.rectangle([text_x, rule_y, rule_x1, rule_y + rule_h], fill=90)
    d_rgh.rectangle([text_x, rule_y, rule_x1, rule_y + rule_h], fill=118)
    d_bmp.rectangle([text_x, rule_y, rule_x1, rule_y + rule_h], fill=118)

    d_col.text((text_x, title_y), title, font=title_font, fill=TEXT_DARK)
    d_met.text((text_x, title_y), title, font=title_font, fill=0)
    d_rgh.text((text_x, title_y), title, font=title_font, fill=135)
    d_bmp.text((text_x, title_y), title, font=title_font, fill=112)

    return save_pbr_set(
        TEX_DIR,
        stem,
        np.asarray(im_col),
        np.asarray(im_met),
        np.asarray(im_rgh),
        np.asarray(im_bmp),
    )


def generate_bath_plaque(
    stem: str, label: str, width_m: float, height_m: float, is_mixto: bool, seed: int
) -> Path:
    h = 1024
    w = int(round(h * (width_m / height_m)))
    color_arr, metal_arr, rough_arr, bump_arr = make_brushed_aluminum_maps(w, h, seed=seed)

    im_col = Image.fromarray(color_arr, mode="RGB")
    im_met = Image.fromarray(metal_arr, mode="L")
    im_rgh = Image.fromarray(rough_arr, mode="L")
    im_bmp = Image.fromarray(bump_arr, mode="L")

    d_col = ImageDraw.Draw(im_col)
    d_met = ImageDraw.Draw(im_met)
    d_rgh = ImageDraw.Draw(im_rgh)
    d_bmp = ImageDraw.Draw(im_bmp)

    # Acento azul inferior sutil
    bar_x0 = int(w * 0.14)
    bar_x1 = int(w * 0.86)
    bar_y0 = int(h * 0.895)
    bar_y1 = int(h * 0.922)
    for d, val in ((d_col, IUAC_BLUE), (d_met, 0), (d_rgh, 128), (d_bmp, 136)):
        d.rectangle([bar_x0, bar_y0, bar_x1, bar_y1], fill=val)

    # Separador vertical sutil entre las figuras 3D en Baño Mixto
    if is_mixto:
        sx0 = w // 2 - 2
        sx1 = w // 2 + 2
        sy0 = int(h * 0.16)
        sy1 = int(h * 0.63)
        for d, val in ((d_col, RULE_GRAY), (d_met, 90), (d_rgh, 118), (d_bmp, 118)):
            d.rectangle([sx0, sy0, sx1, sy1], fill=val)

    # Línea divisoria horizontal bajo la zona de iconos 3D
    rule_y = int(h * 0.705)
    for d, val in ((d_col, RULE_GRAY), (d_met, 90), (d_rgh, 118), (d_bmp, 118)):
        d.rectangle([bar_x0, rule_y, bar_x1, rule_y + 4], fill=val)

    # Etiqueta centrada debajo de la línea
    font = fit_text_size(d_col, label, start_size=92, max_width=int(w * 0.74), min_size=40)
    bbox = d_col.textbbox((0, 0), label, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (w - tw) // 2 - bbox[0]
    ty = int(h * 0.73) + max(0, (int(h * 0.14) - th) // 2) - bbox[1]

    d_col.text((tx, ty), label, font=font, fill=TEXT_DARK)
    d_met.text((tx, ty), label, font=font, fill=0)
    d_rgh.text((tx, ty), label, font=font, fill=135)
    d_bmp.text((tx, ty), label, font=font, fill=112)

    return save_pbr_set(
        TEX_DIR,
        stem,
        np.asarray(im_col),
        np.asarray(im_met),
        np.asarray(im_rgh),
        np.asarray(im_bmp),
    )


def build_contact_sheet(paths: list[Path], dest: Path) -> None:
    cols = 4
    cell_w, cell_h = 460, 175
    pad = 20
    rows = (len(paths) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, rows * cell_h + (rows + 1) * pad), (34, 38, 44))
    for i, p in enumerate(paths):
        r, c = divmod(i, cols)
        im = Image.open(p).convert("RGB")
        im.thumbnail((cell_w, cell_h), Image.LANCZOS)
        x0 = pad + c * (cell_w + pad) + (cell_w - im.width) // 2
        y0 = pad + r * (cell_h + pad) + (cell_h - im.height) // 2
        canvas.paste(im, (x0, y0))
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dest)
    print(f"[OK] Hoja de contacto 2D guardada: {dest}")


def main() -> None:
    download_blenderkit_model(MODEL_DEST, BK_ASSET_ID)

    generated: list[Path] = []
    for idx, (stem, kicker, title, wm, hm) in enumerate(ROOM_PLAQUES, start=10):
        generated.append(generate_room_plaque(stem, kicker, title, wm, hm, seed=100 + idx))
    for idx, (stem, label, wm, hm, is_mixto) in enumerate(BATH_PLAQUES, start=50):
        generated.append(generate_bath_plaque(stem, label, wm, hm, is_mixto, seed=200 + idx))

    build_contact_sheet(generated, PREVIEW_PATH)
    print(f"[OK] Generados {len(generated)} sets PBR (64 mapas PNG) en {TEX_DIR}.")


if __name__ == "__main__":
    main()
