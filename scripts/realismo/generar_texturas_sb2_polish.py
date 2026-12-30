#!/usr/bin/env python3
"""
scripts/realismo/generar_texturas_sb2_polish.py

Genera de forma reproducible (numpy + Pillow + Blender EXR half16):
  1. Texturas PBR 4K y 2K de manto asfaltico rojo oxido terracota (`manto_asfaltico_rojo`),
     calibradas contra fotos y videos reales (VID03, FOTO_163155, FOTO_163210):
       - Tono rojo oxido / terracota ladrillo (no rosado/malva).
       - Traslapes paralelos de rollos de 1.0 m (4 rollos en baldosa de 4.0 m x 4.0 m)
         con bisel fisico en normal map, sutil cordon asfaltico en roughness y AO.
       - Micro-relieve real del bitumen Poly Haven (respaldado antes de reemplazar).
     Outputs:
       - escenas/assets/textures_4k_hero/ext_azotea_terracota/{diff,nor_gl,rough,ao}.jpg (4K/2K)
       - escenas/assets/texturas_l10_6/manto_asfaltico_rojo_2k_{diff,nor_gl,rough,ao}.jpg
  2. Cartel institucional IUAC 2K (`iuac_cartel_entrada_pa_2k.png`) para v2_7
     a partir de `03_Recursos y Scripts/Recursos/logo_iuac_tight.png`.
  3. Actualiza `escenas/assets/textures_4k_hero/manifest_4k_hero.json`.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[2]
HERO_DIR = REPO_ROOT / "escenas" / "assets" / "textures_4k_hero"
AZOTEA_HERO_DIR = HERO_DIR / "ext_azotea_terracota"
SIGN_HERO_DIR = HERO_DIR / "int_senaletica"
BASE_TEX_DIR = REPO_ROOT / "escenas" / "assets" / "texturas_l10_6"
BITUMEN_BACKUP_DIR = BASE_TEX_DIR / "_polyhaven_bitumen_src"
LOGO_PATH = REPO_ROOT / "03_Recursos y Scripts" / "Recursos" / "logo_iuac_tight.png"
MANIFEST_PATH = HERO_DIR / "manifest_4k_hero.json"


def _tileable_fbm(res: int, seed: int, octaves: list[tuple[int, float]]) -> np.ndarray:
    """Genera ruido FBM perfectamente tileable en [0, 1] mediante upsampling bicubico periodico."""
    rng = np.random.default_rng(seed)
    acc = np.zeros((res, res), dtype=np.float32)
    tot_w = 0.0
    for grid, weight in octaves:
        base = rng.random((grid, grid), dtype=np.float32)
        # Pad periodico para evitar costuras en bordes
        pad = np.pad(base, 2, mode="wrap")
        im = Image.fromarray((pad * 255.0).astype(np.uint8), mode="L")
        up_size = int(round(res * (grid + 4) / grid))
        up = np.asarray(im.resize((up_size, up_size), resample=Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        off = int(round(res * 2 / grid))
        crop = up[off : off + res, off : off + res]
        if crop.shape != (res, res):
            crop = np.asarray(
                Image.fromarray((crop * 255.0).astype(np.uint8)).resize((res, res), resample=Image.Resampling.BILINEAR),
                dtype=np.float32,
            ) / 255.0
        acc += crop * weight
        tot_w += weight
    acc /= max(1e-6, tot_w)
    mn, mx = float(acc.min()), float(acc.max())
    if mx > mn:
        acc = (acc - mn) / (mx - mn)
    return acc


def _ensure_bitumen_source() -> dict[str, Path]:
    """Respalda el bitumen original de Poly Haven la primera vez para idempotencia."""
    BITUMEN_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    slots = {}
    for name in ("diff", "nor_gl", "rough", "ao"):
        bak = BITUMEN_BACKUP_DIR / f"bitumen_{name}.jpg"
        cur = AZOTEA_HERO_DIR / f"{name}.jpg"
        if not bak.is_file() and cur.is_file():
            shutil.copy2(cur, bak)
        if bak.is_file():
            slots[name] = bak
    return slots


def _load_gray_resized(path: Path, size: int) -> np.ndarray:
    im = Image.open(path).convert("L")
    if im.size != (size, size):
        im = im.resize((size, size), resample=Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def _load_normal_height_detail(nor_path: Path, size: int) -> tuple[np.ndarray, np.ndarray]:
    """Extrae componentes XY (dx, dy) en [-1, 1] del normal map OpenGL original."""
    im = Image.open(nor_path).convert("RGB")
    if im.size != (size, size):
        im = im.resize((size, size), resample=Image.Resampling.LANCZOS)
    arr = np.asarray(im, dtype=np.float32) / 255.0
    nx = arr[..., 0] * 2.0 - 1.0
    ny = arr[..., 1] * 2.0 - 1.0
    return nx, ny


def generate_manto_asfaltico_4k() -> dict[str, dict]:
    """Genera el set 4K y 2K de manto asfaltico rojo oxido terracota con traslapes de 1 m."""
    res = 4096
    res2k = 2048
    AZOTEA_HERO_DIR.mkdir(parents=True, exist_ok=True)
    BASE_TEX_DIR.mkdir(parents=True, exist_ok=True)
    srcs = _ensure_bitumen_source()

    # Micro-grain real de bitumen Poly Haven (si existe respaldo)
    if "diff" in srcs:
        b_diff = _load_gray_resized(srcs["diff"], res)
        b_diff = (b_diff - float(b_diff.mean())) / max(0.05, float(b_diff.std()))
        b_diff = np.clip(b_diff * 0.08, -0.22, 0.22)
    else:
        b_diff = (_tileable_fbm(res, 101, [(64, 0.4), (256, 0.35), (512, 0.25)]) - 0.5) * 0.24

    if "rough" in srcs:
        b_rough = _load_gray_resized(srcs["rough"], res)
        b_rough = (b_rough - float(b_rough.mean())) * 0.45
    else:
        b_rough = (_tileable_fbm(res, 102, [(32, 0.5), (128, 0.5)]) - 0.5) * 0.16

    if "nor_gl" in srcs:
        bnx, bny = _load_normal_height_detail(srcs["nor_gl"], res)
    else:
        bnx = np.zeros((res, res), dtype=np.float32)
        bny = np.zeros((res, res), dtype=np.float32)

    # Ruido mineral de baja/media frecuencia (envejecimiento natural, polvo, lluvia)
    macro = _tileable_fbm(res, 701, [(6, 0.45), (16, 0.35), (48, 0.20)])
    # Vetas tenues paralelas al drenaje / aplicacion del rollo
    streak_base = _tileable_fbm(res, 702, [(4, 0.4), (12, 0.4), (32, 0.2)])
    streak = np.asarray(
        Image.fromarray((streak_base * 255).astype(np.uint8)).resize((res, res), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    streak = np.roll(streak, 128, axis=1)
    # Estirar levemente en X (direccion de los rollos)
    streak_row = streak.mean(axis=1, keepdims=True)
    streak_comb = 0.55 * streak + 0.45 * streak_row

    fine_gran = _tileable_fbm(res, 703, [(128, 0.5), (512, 0.35), (1024, 0.15)])

    # 4 rollos horizontales de 1.0 m por baldosa de 4.0 m x 4.0 m (traslapes paralelos eje X)
    yy = np.arange(res, dtype=np.float32)[:, None]
    roll_px = res / 4.0  # 1024 px = 1.0 m
    roll_idx = np.floor(yy / roll_px).astype(np.int32)
    pos_in_roll = (yy % roll_px) / roll_px  # 0..1 dentro del rollo

    # Ligera variacion tonal entre rollos adyacentes (como en FOTO_163210)
    roll_tones = np.array([0.96, 1.02, 0.985, 1.035], dtype=np.float32)[roll_idx[:, 0]][:, None]
    # Leve ondulacion organica del borde del traslape (2-4 px)
    xx = np.arange(res, dtype=np.float32)[None, :]
    wobble = (
        np.sin(xx * (2.0 * np.pi / res) * 3.0 + 0.4) * 0.0022
        + np.sin(xx * (2.0 * np.pi / res) * 7.0 + 1.9) * 0.0012
        + (macro - 0.5) * 0.0030
    )
    d_seam = np.minimum(
        np.abs(pos_in_roll - wobble),
        np.abs(1.0 - pos_in_roll + wobble),
    )
    # Altura del perfil de traslape (escalon real de ~4 mm cada 1.0 m + reborde bitumen)
    # Borde justo en pos_in_roll ~ wobble
    signed_p = (pos_in_roll - wobble) % 1.0
    lap_height = np.where(signed_p < 0.022, signed_p / 0.022, 1.0 - 0.25 * (signed_p - 0.022))
    # Pequeña rebaba / cordon de soplete cerca del borde
    bead = np.exp(-((signed_p - 0.012) / 0.0065) ** 2) * 0.35
    # Ondulacion sutil del manto bajo el sol (igual que FOTO_163210)
    wave_y = 0.06 * np.sin(signed_p * np.pi * 2.0 + macro * 2.2) + 0.04 * (macro - 0.5)
    # Empalme transversal escalonado cada 4 m (muy tenue, desplazado por rollo)
    cross_offsets = np.array([0.18, 0.62, 0.37, 0.85], dtype=np.float32)[roll_idx[:, 0]][:, None]
    pos_x = ((xx / res) - cross_offsets) % 1.0
    cross_bead = np.exp(-((pos_x - 0.006) / 0.004) ** 2) * 0.28
    height_lap = np.broadcast_to(lap_height + bead, (res, res)) + wave_y + cross_bead

    # AO en el borde del traslape
    seam_dark = np.exp(-((signed_p - 0.005) / 0.009) ** 2)
    cross_dark = np.exp(-((pos_x - 0.004) / 0.007) ** 2)
    ao = 1.0 - 0.32 * seam_dark - 0.16 * cross_dark - 0.08 * (1.0 - macro)
    ao = np.clip(ao, 0.52, 1.0)

    # Color calibrado directo a FOTO_163210 & FOTO_163155:
    # rojo oxido / terracota ladrillo profundo (NO rosado/malva!)
    # Base linear sRGB target ~ (148, 66, 48) en sol con variacion (112..168, 48..78, 34..58)
    base_rgb = np.zeros((res, res, 3), dtype=np.float32)
    base_rgb[..., 0] = 148.0 / 255.0
    base_rgb[..., 1] = 66.0 / 255.0
    base_rgb[..., 2] = 48.0 / 255.0

    # Variacion por rollo, macro envejecimiento y micro-grano bitumen
    mod = roll_tones * (0.90 + 0.20 * macro) * (0.94 + 0.12 * streak_comb) * (1.0 + b_diff * 0.55)
    rgb = base_rgb * mod[..., None]

    # Sutil polvo mineral ocre-gris en zonas altas/desgastadas
    dust_mask = np.clip((macro - 0.62) * 1.45, 0.0, 0.28) * (0.5 + 0.5 * fine_gran)
    dust_col = np.array([152.0 / 255.0, 108.0 / 255.0, 86.0 / 255.0], dtype=np.float32)
    rgb = rgb * (1.0 - dust_mask[..., None] * 0.45) + dust_col[None, None, :] * (dust_mask[..., None] * 0.45)

    # Cordon oscuro asfaltico / oxido profundo en traslapes
    bead_col = np.array([76.0 / 255.0, 32.0 / 255.0, 26.0 / 255.0], dtype=np.float32)
    bead_fac = np.clip(0.55 * seam_dark + 0.28 * cross_dark, 0.0, 0.65)
    rgb = rgb * (1.0 - bead_fac[..., None]) + bead_col[None, None, :] * bead_fac[..., None]

    # Calibrar levemente grano fino de pizarra roja
    grain_delta = (fine_gran - 0.5) * 0.045
    rgb = np.clip(rgb + grain_delta[..., None], 0.02, 0.98)

    # Roughness: pizarra granulada mate (0.64..0.82), traslape bituminoso algo mas satinado (~0.48)
    rough = 0.72 + b_rough * 0.55 + (0.5 - macro) * 0.08 + (fine_gran - 0.5) * 0.06
    rough = rough * (1.0 - 0.34 * np.clip(seam_dark + 0.5 * cross_dark, 0.0, 1.0)) + 0.47 * (
        0.34 * np.clip(seam_dark + 0.5 * cross_dark, 0.0, 1.0)
    )
    rough = np.clip(rough, 0.42, 0.90)

    # Normal map OpenGL (X+ derecha, Y+ arriba): gradiente fisico de traslape + micro-relieve bitumen
    dh_dx = (np.roll(height_lap, -1, axis=1) - np.roll(height_lap, 1, axis=1)) * 0.5
    dh_dy = (np.roll(height_lap, -1, axis=0) - np.roll(height_lap, 1, axis=0)) * 0.5
    # Multiplicador para que el escalon de ~4 mm sea legible en v4_3 y v2_3 sin exagerar
    lap_strength = 18.0
    nx = bnx * 0.55 - dh_dx * lap_strength
    ny = bny * 0.55 + dh_dy * lap_strength  # invertido porque fila 0 es arriba en imagen OpenGL
    nz = np.ones((res, res), dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    nor_rgb = np.stack(
        [
            np.clip((nx * inv_len) * 0.5 + 0.5, 0.0, 1.0),
            np.clip((ny * inv_len) * 0.5 + 0.5, 0.0, 1.0),
            np.clip((nz * inv_len) * 0.5 + 0.5, 0.0, 1.0),
        ],
        axis=-1,
    )

    # Guardar 4K en textures_4k_hero/ext_azotea_terracota/
    diff_im = Image.fromarray((rgb * 255.0).astype(np.uint8), mode="RGB")
    nor_im = Image.fromarray((nor_rgb * 255.0).astype(np.uint8), mode="RGB")
    rough_im = Image.fromarray((rough * 255.0).astype(np.uint8), mode="L")
    ao_im = Image.fromarray((ao * 255.0).astype(np.uint8), mode="L")

    diff_p = AZOTEA_HERO_DIR / "diff.jpg"
    nor_p = AZOTEA_HERO_DIR / "nor_gl.jpg"
    rough_p = AZOTEA_HERO_DIR / "rough.jpg"
    ao_p = AZOTEA_HERO_DIR / "ao.jpg"

    diff_im.save(diff_p, "JPEG", quality=92, subsampling=2)
    nor_im.save(nor_p, "JPEG", quality=92, subsampling=0)
    rough_im.save(rough_p, "JPEG", quality=90)
    ao_im.resize((2048, 2048), Image.Resampling.LANCZOS).save(ao_p, "JPEG", quality=90)

    # Guardar bases 2K en texturas_l10_6/ para que el .blend base sea ligero y 100% consistente con 4K
    diff_im.resize((res2k, res2k), Image.Resampling.LANCZOS).save(
        BASE_TEX_DIR / "manto_asfaltico_rojo_2k_diff.jpg", "JPEG", quality=88, subsampling=2
    )
    nor_im.resize((res2k, res2k), Image.Resampling.LANCZOS).save(
        BASE_TEX_DIR / "manto_asfaltico_rojo_2k_nor_gl.jpg", "JPEG", quality=90, subsampling=0
    )
    rough_im.resize((res2k, res2k), Image.Resampling.LANCZOS).save(
        BASE_TEX_DIR / "manto_asfaltico_rojo_2k_rough.jpg", "JPEG", quality=88
    )
    ao_im.resize((1024, 1024), Image.Resampling.LANCZOS).save(
        BASE_TEX_DIR / "manto_asfaltico_rojo_2k_ao.jpg", "JPEG", quality=88
    )

    return {
        "diff": {
            "w": res, "h": res, "mode": "RGB",
            "disk_mb": round(diff_p.stat().st_size / 1048576.0, 2),
            "vram_mb": 64.0,
            "file": "ext_azotea_terracota/diff.jpg",
            "source": "calibrated_svbc_manto_asfaltico:bitumen_4k:vid03_foto163210",
        },
        "nor_gl": {
            "w": res, "h": res, "mode": "RGB",
            "disk_mb": round(nor_p.stat().st_size / 1048576.0, 2),
            "vram_mb": 64.0,
            "file": "ext_azotea_terracota/nor_gl.jpg",
            "source": "calibrated_svbc_manto_asfaltico:bitumen_4k:roll_overlap_1m",
        },
        "rough": {
            "w": res, "h": res, "mode": "L",
            "disk_mb": round(rough_p.stat().st_size / 1048576.0, 2),
            "vram_mb": 16.0,
            "file": "ext_azotea_terracota/rough.jpg",
            "source": "calibrated_svbc_manto_asfaltico:bitumen_4k:matte_granule",
        },
        "ao": {
            "w": 2048, "h": 2048, "mode": "L",
            "disk_mb": round(ao_p.stat().st_size / 1048576.0, 2),
            "vram_mb": 4.0,
            "file": "ext_azotea_terracota/ao.jpg",
            "source": "calibrated_svbc_manto_asfaltico:seam_ao",
        },
    }


def generate_iuac_entrance_sign() -> Path:
    """Genera placa institucional 2K del IUAC sobre la puerta doble de Planta Alta (v2_7)."""
    SIGN_HERO_DIR.mkdir(parents=True, exist_ok=True)
    BASE_TEX_DIR.mkdir(parents=True, exist_ok=True)
    w, h = 2048, 1024
    # Fondo acrilico blanco satinado muy limpio con sutil degradado vertical de estudio
    bg = np.full((h, w, 3), 246, dtype=np.float32)
    grad = np.linspace(1.01, 0.96, h, dtype=np.float32)[:, None, None]
    bg = np.clip(bg * grad, 0, 255).astype(np.uint8)
    canvas = Image.fromarray(bg, mode="RGB")

    # Sutil filete perimetral azul institucional
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([28, 28, w - 28, h - 28], outline=(24, 56, 118), width=6)

    if not LOGO_PATH.is_file():
        raise FileNotFoundError(f"No se encontro logo IUAC en {LOGO_PATH}")
    logo = Image.open(LOGO_PATH).convert("RGBA")
    # Escalar conservando proporcion para ocupar ~78% del ancho o ~76% del alto
    max_w, max_h = int(w * 0.80), int(h * 0.76)
    lw, lh = logo.size
    scale = min(max_w / lw, max_h / lh)
    nw, nh = max(1, int(round(lw * scale))), max(1, int(round(lh * scale)))
    logo_rs = logo.resize((nw, nh), resample=Image.Resampling.LANCZOS)
    px = (w - nw) // 2
    py = (h - nh) // 2
    canvas.paste(logo_rs, (px, py), logo_rs)

    out_hero = SIGN_HERO_DIR / "iuac_cartel_entrada_pa_2k.png"
    out_base = BASE_TEX_DIR / "iuac_cartel_entrada_pa_2k.png"
    canvas.save(out_hero, "PNG", optimize=True)
    canvas.save(out_base, "PNG", optimize=True)
    return out_base


def update_manifest(azotea_entry: dict, sign_path: Path, golden_exr: Path | None) -> None:
    if not MANIFEST_PATH.is_file():
        return
    data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    entries = data.setdefault("entries", {})
    entries["ext_azotea_terracota"] = azotea_entry
    sign_hero = SIGN_HERO_DIR / sign_path.name
    if sign_hero.is_file():
        entries["int_senaletica"] = {
            "diff": {
                "w": 2048, "h": 1024, "mode": "RGB",
                "disk_mb": round(sign_hero.stat().st_size / 1048576.0, 2),
                "vram_mb": 8.0,
                "file": f"int_senaletica/{sign_hero.name}",
                "source": "logo_iuac_tight.png:foto_162942",
            }
        }
    if golden_exr is not None and golden_exr.is_file():
        entries["hdri_sky_golden_4k"] = {
            "hdri": {
                "w": 4096, "h": 2048, "mode": "EXR_HALF16_ZIP",
                "disk_mb": round(golden_exr.stat().st_size / 1048576.0, 2),
                "vram_mb": 64.0,
                "file": f"hdris/{golden_exr.name}",
                "source": "polyhaven:evening_road_01_puresky:4k:exr",
            }
        }
    # Recalcular total_disk_mb
    total_mb = 0.0
    for ent in entries.values():
        if isinstance(ent, dict):
            for slot in ent.values():
                if isinstance(slot, dict):
                    total_mb += float(slot.get("disk_mb", 0.0))
    data["total_disk_mb"] = round(total_mb, 1)
    tmp = MANIFEST_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, MANIFEST_PATH)


def main() -> int:
    print("[TEX_L10_6] Generando manto asfaltico rojo oxido 4K + 2K...", flush=True)
    az_entry = generate_manto_asfaltico_4k()
    print(f"[TEX_L10_6] Azotea OK: {az_entry['diff']['disk_mb']}MB diff, {az_entry['nor_gl']['disk_mb']}MB nor_gl", flush=True)

    print("[TEX_L10_6] Generando cartel institucional IUAC 2K...", flush=True)
    sign_p = generate_iuac_entrance_sign()
    print(f"[TEX_L10_6] Cartel OK: {sign_p} ({sign_p.stat().st_size/1024:.0f} KB)", flush=True)

    golden_half = HERO_DIR / "hdris" / "evening_road_01_puresky_4k_half16_zip.exr"
    update_manifest(az_entry, sign_p, golden_half if golden_half.is_file() else None)
    print("[TEX_L10_6] manifest_4k_hero.json actualizado.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
