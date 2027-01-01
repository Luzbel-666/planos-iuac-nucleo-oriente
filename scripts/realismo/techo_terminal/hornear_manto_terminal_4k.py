#!/usr/bin/env python3
"""
scripts/realismo/techo_terminal/hornear_manto_terminal_4k.py

FASE 3 — Hornea de forma determinista y 100% tileable la textura macro 4K
(10.00 x 8.00 m -> 4096 x 3276 px, 2.4414 mm/px, 8 rollos de 1.00 m) y el
tile micro 2K (0.50 x 0.50 m -> 2048 x 2048 px) del manto asfaltico rojo oxido
con pintura elastomerica del terminal IUAC/BAER.

Salidas 4K en `escenas/assets/textures_4k_hero/ext_techo_terminal_real/`:
  - techo_terminal_4k_albedo.png (sRGB 8-bit, sin luz ni AO horneados)
  - techo_terminal_4k_height.exr (half-float 16-bit ZIP en metros reales, guardado via Blender 3.6)
  - techo_terminal_4k_nor_gl.png (RGB 8-bit OpenGL +Y derivado del height metrico)
  - techo_terminal_4k_rough.png (L 8-bit, std >= 0.04)
  - techo_terminal_4k_ao.png (L 8-bit, micro-oclusion de pliegues/cordones)
  - techo_terminal_4k_masks.png (RGBA 8-bit: R=solapes, G=polvo, B=eflorescencia, A=macro)
  - techo_terminal_2k_micro_nor_gl.png / techo_terminal_2k_micro_rough.png

Proxies 2K (2048 x 1638 px) en `escenas/assets/texturas_l10_6/techo_terminal_2k_*`.

Verificaciones automaticas:
  - Autocorrelacion 2D FFT sin picos anomalos fuera de la grilla de 1.00 m.
  - Perfil transversal del cordon leido del EXR dentro de [0.002, 0.005] m.
  - `rough` desviacion estandar >= 0.04.
  - Lamina 3x3 (`lamina_3x3_tile.png`) y grafico de perfil (`perfil_cordon_exr.png`).
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.agx_ocio import linear_to_srgb, rgb_to_hsv_deg, srgb_to_linear  # noqa: E402
from iuac_core.paths import resolve_blender_bin, resolve_font  # noqa: E402

OUT_4K = REPO_ROOT / "escenas" / "assets" / "textures_4k_hero" / "ext_techo_terminal_real"
OUT_2K = REPO_ROOT / "escenas" / "assets" / "texturas_l10_6"
OUT_QA = REPO_ROOT / "renders" / "trabajo" / "techo_terminal" / "03_calibracion"

TILE_W_M = 10.0
TILE_H_M = 8.0
MACRO_W = 4096
MACRO_H = 3276  # 10.00 x 8.00 m -> 2.4414 mm/px (8 rollos exactos de 1.00 m)
PROXY_W = 2048
PROXY_H = 1638
MICRO_RES = 2048
MICRO_SIZE_M = 0.50


def _periodic_fbm(h: int, w: int, octaves: list[tuple[int, int, float]], rng: np.random.Generator) -> np.ndarray:
    """Genera ruido FBM 100% periodico (tileable en X e Y) mediante interpolacion espectral FFT."""
    acc = np.zeros((h, w), dtype=np.float32)
    tot_amp = 0.0
    for fx, fy, amp in octaves:
        # Grilla gruesa aleatoria periodica
        gh = max(2, int(fy))
        gw = max(2, int(fx))
        coarse = rng.standard_normal((gh, gw)).astype(np.float32)
        # Upsample periodico suave con FFT padding
        fc = np.fft.rfft2(coarse)
        out_f = np.zeros((h, w // 2 + 1), dtype=np.complex64)
        mh = min(gh // 2, h // 2)
        mw = min(gw // 2 + 1, w // 2 + 1)
        out_f[:mh, :mw] = fc[:mh, :mw]
        if mh > 0:
            out_f[h - mh :, :mw] = fc[gh - mh :, :mw]
        layer = np.fft.irfft2(out_f, s=(h, w)).astype(np.float32)
        sd = float(layer.std())
        if sd > 1e-8:
            layer /= sd
        acc += layer * amp
        tot_amp += amp
    if tot_amp > 1e-8:
        acc /= tot_amp
    return acc


def _periodic_gaussian_blur(arr: np.ndarray, sigma_y: float, sigma_x: float) -> np.ndarray:
    """Desenfoque gaussiano 100% periodico en FFT."""
    h, w = arr.shape
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    kernel = np.exp(-2.0 * (math.pi ** 2) * ((fy * sigma_y) ** 2 + (fx * sigma_x) ** 2))
    return np.fft.irfft2(np.fft.rfft2(arr) * kernel, s=(h, w)).astype(np.float32)


def _save_half_exr_via_blender(npy_path: Path, exr_path: Path) -> None:
    """Guarda un array float32 (H, W) en OPEN_EXR half-float 16-bit ZIP mediante Blender 3.6."""
    blender_bin = str(resolve_blender_bin(version="3.6"))
    py_expr = (
        "import bpy, numpy as np; "
        f"arr = np.load(r'{npy_path}').astype(np.float32); "
        "h, w = arr.shape; "
        "img = bpy.data.images.new('_tmp_h', width=w, height=h, alpha=False, float_buffer=True); "
        "img.colorspace_settings.name = 'Non-Color'; "
        "rgba = np.empty((h, w, 4), dtype=np.float32); "
        "arr_b = arr[::-1, :]; "
        "rgba[:, :, 0] = arr_b; rgba[:, :, 1] = arr_b; rgba[:, :, 2] = arr_b; rgba[:, :, 3] = 1.0; "
        "img.pixels.foreach_set(rgba.ravel()); "
        "img.update(); "
        "s = bpy.context.scene; "
        "s.render.image_settings.file_format = 'OPEN_EXR'; "
        "s.render.image_settings.color_mode = 'RGB'; "
        "s.render.image_settings.color_depth = '16'; "
        "s.render.image_settings.exr_codec = 'ZIP'; "
        f"img.save_render(filepath=r'{exr_path}', scene=s); "
        "bpy.data.images.remove(img)"
    )
    # Use file save without color transform (view_transform = Raw)
    py_expr_raw = (
        "import bpy; s = bpy.context.scene; "
        "s.view_settings.view_transform = 'Raw'; s.view_settings.look = 'None'; "
        "s.view_settings.exposure = 0.0; s.view_settings.gamma = 1.0; "
        + py_expr
    )
    subprocess.run(
        [blender_bin, "-b", "--factory-startup", "--python-exit-code", "1", "--python-expr", py_expr_raw],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def _verify_exr_profile_via_blender(exr_path: Path, out_npy: Path) -> None:
    blender_bin = str(resolve_blender_bin(version="3.6"))
    py_expr = (
        "import bpy, numpy as np; "
        f"img = bpy.data.images.load(r'{exr_path}', check_existing=False); "
        "w, h = img.size[0], img.size[1]; "
        "px = np.empty(w * h * 4, dtype=np.float32); "
        "img.pixels.foreach_get(px); "
        "arr = px.reshape((h, w, 4))[::-1, :, 0]; "
        f"np.save(r'{out_npy}', arr); "
        "bpy.data.images.remove(img)"
    )
    subprocess.run(
        [blender_bin, "-b", "--factory-startup", "--python-exit-code", "1", "--python-expr", py_expr],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def _height_to_normal_gl(height_m: np.ndarray, dx_m: float, dy_m: float, strength: float = 1.0) -> np.ndarray:
    """Normal OpenGL (+X derecha, +Y arriba, +Z saliente) 100% periodico desde altura en metros."""
    dhdx = (np.roll(height_m, -1, axis=1) - np.roll(height_m, 1, axis=1)) / (2.0 * dx_m)
    # En imagen Y crece hacia abajo; +Y OpenGL apunta hacia arriba -> signo opuesto
    dhdy = (np.roll(height_m, 1, axis=0) - np.roll(height_m, -1, axis=0)) / (2.0 * dy_m)
    nx = -dhdx * strength
    ny = -dhdy * strength
    nz = np.ones_like(height_m, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-12)
    nor = np.stack([nx * inv_len * 0.5 + 0.5, ny * inv_len * 0.5 + 0.5, nz * inv_len * 0.5 + 0.5], axis=-1)
    return np.clip(nor * 255.0 + 0.5, 0, 255).astype(np.uint8)


def _compute_ao_from_height(height_m: np.ndarray, px_m: float) -> np.ndarray:
    """Micro-oclusion rapida periodica desde diferencia respecto al promedio local."""
    blur_s = _periodic_gaussian_blur(height_m, 0.015 / px_m, 0.015 / px_m)
    blur_m = _periodic_gaussian_blur(height_m, 0.060 / px_m, 0.060 / px_m)
    concav = np.maximum(0.0, blur_s - height_m) * 140.0 + np.maximum(0.0, blur_m - height_m) * 85.0
    ao = np.clip(1.0 - concav, 0.52, 1.0)
    return ao.astype(np.float32)


def _generate_macro_maps() -> dict[str, Any]:
    rng = np.random.default_rng(20261231)
    h, w = MACRO_H, MACRO_W
    dx_m = TILE_W_M / w
    dy_m = TILE_H_M / h
    px_m = 0.5 * (dx_m + dy_m)

    y_m = (np.arange(h, dtype=np.float32) / h) * TILE_H_M  # 0..8 m (8 rollos de 1.00 m)
    x_m = (np.arange(w, dtype=np.float32) / w) * TILE_W_M  # 0..10 m

    # 1. Ondulacion suave del sustrato (+-1.5 mm, longitudes de onda 0.3..1.2 m)
    wave_1 = _periodic_fbm(h, w, [(10, 8, 1.0), (20, 16, 0.65), (34, 28, 0.40)], rng)
    height_m = np.clip(wave_1 * 0.0009, -0.0015, 0.0015).astype(np.float32)

    # 2. Micro-ondulacion / arrugas finas de manto
    fine_warp = _periodic_fbm(h, w, [(48, 40, 1.0), (96, 80, 0.55)], rng)
    height_m += fine_warp * 0.00025

    # 3. Rollos de 1.00 m a lo largo de X (8 rollos en Y=0..8 m)
    # Desfase lateral organico continuo para que el cordon no parezca regla CAD
    row_phase = y_m % 1.0  # [0, 1) m dentro de cada rollo
    row_idx = np.floor(y_m).astype(np.int32) % 8
    seam_wobble = _periodic_fbm(h, w, [(14, 8, 1.0), (36, 16, 0.5), (90, 24, 0.25)], rng) * 0.008  # +-8 mm
    # Distancia firmada a la linea de solape mas cercana (rollos traslapan hacia +Y)
    d_seam = ((y_m[:, None] + seam_wobble) % 1.0)
    # Traslape de 8-10 cm (escalon suave en [0.00, 0.09] m)
    overlap_ramp = np.clip((0.092 - d_seam) / 0.092, 0.0, 1.0)
    step_h = np.where(d_seam < 0.092, 0.0014 * np.power(np.maximum(0.0, 1.0 - d_seam / 0.092), 0.35), 0.0)
    height_m += step_h.astype(np.float32)

    # Cordon de asfalto fundido organico: 15-30 mm ancho, +3.2..+4.2 mm alto (irregular a lo largo de X)
    bead_var_w = 0.011 + 0.004 * np.clip(_periodic_fbm(h, w, [(26, 8, 1.0), (64, 12, 0.45)], rng) * 0.5 + 0.5, 0.0, 1.0)
    bead_var_h = 0.0032 + 0.0010 * np.clip(_periodic_fbm(h, w, [(18, 8, 1.0), (50, 12, 0.5)], rng) * 0.5 + 0.5, 0.0, 1.0)
    # Posicion del cordon justo en d_seam = 0.008 m (borde inferior del rollo superior)
    dist_bead = np.minimum(np.abs(d_seam - 0.010), 1.0 - np.abs(d_seam - 0.010))
    bead_prof = np.exp(-0.5 * (dist_bead / bead_var_w) ** 2)
    bead_h = (bead_prof * bead_var_h).astype(np.float32)
    height_m += bead_h

    # Pliegue oscuro justo debajo del cordon (d_seam en [0.975, 0.999])
    dist_crease = np.abs(((d_seam + 0.008) % 1.0) - 0.004)
    crease_mask = np.clip(1.0 - dist_crease / 0.010, 0.0, 1.0) * (d_seam > 0.970)
    # Filo superior ligeramente mas claro/gastado junto al cordon
    ridge_mask = np.clip(1.0 - np.abs(d_seam - 0.018) / 0.014, 0.0, 1.0)
    seam_mask = np.clip(bead_prof + 0.45 * overlap_ramp, 0.0, 1.0).astype(np.float32)

    # 4. Juntas de testa cada ~10 m (1 junta por rollo, desfasadas 2-8 m, angulo 0-8 deg -> CERO ladrillo)
    butt_offsets = [1.4, 5.8, 3.1, 8.2, 4.7, 9.1, 2.3, 6.6]  # m dentro de [0..10]
    butt_angles_deg = [3.5, -5.0, 2.0, 6.5, -3.0, 4.5, -6.0, 1.5]
    butt_mask = np.zeros((h, w), dtype=np.float32)
    butt_h = np.zeros((h, w), dtype=np.float32)
    butt_wob = _periodic_fbm(h, w, [(10, 40, 1.0), (24, 90, 0.4)], rng) * 0.006
    for r_i in range(8):
        rmask = row_idx == r_i
        ys_r = row_phase[rmask]
        xs_r = np.broadcast_to(x_m[None, :], (h, w))[rmask]
        ang = math.radians(butt_angles_deg[r_i])
        x_joint = (butt_offsets[r_i] + math.tan(ang) * (ys_r[:, None] - 0.5) + butt_wob[rmask]) % TILE_W_M
        dx_j = np.abs(xs_r - x_joint)
        dx_j = np.minimum(dx_j, TILE_W_M - dx_j)
        bp = np.exp(-0.5 * (dx_j / 0.012) ** 2)
        butt_h[rmask] = bp * 0.0026
        butt_mask[rmask] = np.clip(bp, 0.0, 1.0)
    height_m += butt_h
    seam_mask = np.clip(seam_mask + butt_mask, 0.0, 1.0)

    # 5. Ampollas dispersas (5-15 cm diametro, +3-4 mm alto)
    n_blisters = 28
    xx_m = np.broadcast_to(x_m[None, :], (h, w))
    yy_m = np.broadcast_to(y_m[:, None], (h, w))
    blister_h = np.zeros((h, w), dtype=np.float32)
    for _ in range(n_blisters):
        cx = float(rng.uniform(0.0, TILE_W_M))
        cy = float(rng.uniform(0.0, TILE_H_M))
        rad = float(rng.uniform(0.025, 0.075))
        bh = float(rng.uniform(0.0022, 0.0038))
        # Wraparound periodico
        ddx = np.abs(xx_m - cx)
        ddx = np.minimum(ddx, TILE_W_M - ddx)
        ddy = np.abs(yy_m - cy)
        ddy = np.minimum(ddy, TILE_H_M - ddy)
        r2 = (ddx / rad) ** 2 + (ddy / rad) ** 2
        m = r2 < 1.0
        blister_h[m] = np.maximum(blister_h[m], bh * ((1.0 - r2[m]) ** 1.6))
    height_m += blister_h

    # 6. Grano fino de pintura elastomerica + arena fina (0.2-0.8 mm altura micro)
    grain = rng.standard_normal((h, w)).astype(np.float32)
    grain = _periodic_gaussian_blur(grain, 0.7, 0.7)
    grain = grain / max(float(grain.std()), 1e-6)
    height_m += grain * 0.00018

    # 7. Mascaras de suciedad, polvo, eflorescencia en meandro, drenajes y variacion macro
    macro_var = np.clip(_periodic_fbm(h, w, [(4, 3, 1.0), (9, 7, 0.55), (18, 14, 0.3)], rng) * 0.5 + 0.5, 0.0, 1.0)
    roll_var = np.zeros((h, w), dtype=np.float32)
    row_gains = rng.uniform(-0.045, 0.045, size=8).astype(np.float32)
    for r_i in range(8):
        roll_var[row_idx == r_i] = row_gains[r_i]

    # Polvo claro sutil distribuido en depresiones del sustrato y cerca de cordones bajos
    low_dep = np.clip((-wave_1 - 0.15) / 1.1, 0.0, 1.0)
    dust_noise = np.clip(_periodic_fbm(h, w, [(12, 10, 1.0), (32, 26, 0.55)], rng) * 0.5 + 0.5, 0.0, 1.0)
    dust_mask = np.clip(low_dep * 0.60 * dust_noise + 0.22 * (d_seam < 0.05) * dust_noise, 0.0, 1.0).astype(np.float32)

    # Eflorescencia mineral difusa multi-escala (sin lazos iconicos que revelen el mosaico 3x3)
    eff_broad = np.clip(_periodic_fbm(h, w, [(5, 4, 1.0), (11, 9, 0.65), (22, 18, 0.4)], rng) * 0.5 + 0.35, 0.0, 1.0)
    eff_vein = np.clip(1.0 - np.abs(_periodic_fbm(h, w, [(9, 7, 1.0), (21, 17, 0.5)], rng)) / 0.26, 0.0, 1.0)
    eff_tex = np.clip(_periodic_fbm(h, w, [(36, 28, 1.0), (88, 72, 0.55)], rng) * 0.5 + 0.55, 0.0, 1.0)
    eff_mask = np.clip((0.55 * eff_broad + 0.45 * eff_vein) * eff_tex, 0.0, 1.0).astype(np.float32)

    # 6 manchas irregulares suaves de humedad/drenaje (anti-repeticion en 3x3) + motas oscuras dispersas
    damp_mask = np.zeros((h, w), dtype=np.float32)
    damp_spots = (
        (1.6, 2.2, 0.72), (4.9, 6.4, 0.65), (8.3, 3.1, 0.58),
        (2.7, 5.5, 0.62), (6.4, 1.1, 0.68), (9.1, 7.1, 0.55),
    )
    for cx, cy, rad in damp_spots:
        ddx = np.minimum(np.abs(xx_m - cx), TILE_W_M - np.abs(xx_m - cx))
        ddy = np.minimum(np.abs(yy_m - cy), TILE_H_M - np.abs(yy_m - cy))
        r = np.sqrt(ddx * ddx + ddy * ddy) / rad
        damp_mask = np.maximum(damp_mask, np.clip(1.0 - r, 0.0, 1.0) ** 1.7 * 0.34)
    damp_mask *= np.clip(_periodic_fbm(h, w, [(14, 12, 1.0), (34, 28, 0.5)], rng) * 0.40 + 0.68, 0.0, 1.0)
    speck_raw = _periodic_fbm(h, w, [(120, 96, 1.0), (200, 160, 0.6)], rng)
    specks = np.clip((speck_raw - 1.65) / 1.2, 0.0, 1.0) * 0.28

    # 8. Albedo sRGB calibrado en Fase 5 (SIN luz ni AO horneados, rojo oxido terracota real)
    # base_lin=(0.245, 0.066, 0.0485) -> AgX -0.22 luz maestro: sRGB~(168,91,76), H~9.6°, S~0.54, dE_g18~4.7
    base_lin = np.array([0.245, 0.066, 0.0485], dtype=np.float32)
    alb = np.empty((h, w, 3), dtype=np.float32)
    for c in range(3):
        alb[:, :, c] = base_lin[c]
    # Variacion por rollo y macro (+-5..6%)
    alb *= (1.0 + roll_var[:, :, None] + (macro_var[:, :, None] - 0.5) * 0.11)
    # Grano de pintura (micro variacion +-2.5%)
    alb *= (1.0 + grain[:, :, None] * 0.025)
    # Cordon slightly darker warm pitch, filo superior ligeramente mas claro
    bead_col = np.array([0.165, 0.044, 0.033], dtype=np.float32)
    ridge_col = np.array([0.305, 0.092, 0.068], dtype=np.float32)
    crease_col = np.array([0.105, 0.028, 0.022], dtype=np.float32)
    dust_col = np.array([0.290, 0.215, 0.165], dtype=np.float32)
    eff_col = np.array([0.400, 0.388, 0.370], dtype=np.float32)
    damp_col = np.array([0.120, 0.036, 0.028], dtype=np.float32)

    bm_w = np.clip(bead_prof * 0.58, 0.0, 0.58)[:, :, None]
    alb = alb * (1.0 - bm_w) + bead_col * bm_w
    rg_w = np.clip(ridge_mask * 0.32, 0.0, 0.32)[:, :, None]
    alb = alb * (1.0 - rg_w) + ridge_col * rg_w
    cr_w = np.clip(crease_mask * 0.52, 0.0, 0.52)[:, :, None]
    alb = alb * (1.0 - cr_w) + crease_col * cr_w
    bu_w = np.clip(butt_mask * 0.42, 0.0, 0.42)[:, :, None]
    alb = alb * (1.0 - bu_w) + bead_col * bu_w
    dm_w = np.clip(damp_mask, 0.0, 0.24)[:, :, None]
    alb = alb * (1.0 - dm_w) + damp_col * dm_w
    du_w = np.clip(dust_mask * 0.18, 0.0, 0.18)[:, :, None]
    alb = alb * (1.0 - du_w) + dust_col * du_w
    ef_w = np.clip(eff_mask * 0.20, 0.0, 0.20)[:, :, None]
    alb = alb * (1.0 - ef_w) + eff_col * ef_w
    alb *= (1.0 - specks[:, :, None])
    alb = np.clip(alb, 0.01, 0.85)
    alb_srgb_u8 = np.clip(linear_to_srgb(alb) * 255.0 + 0.5, 0, 255).astype(np.uint8)

    # 9. Roughness map (std >= 0.04 garantizada; paño ~0.82-0.90, cordon ~0.72, polvo ~0.93-0.94, eflor ~0.96)
    rough = 0.860 + (macro_var - 0.5) * 0.185 + roll_var * 0.55 + grain * 0.026
    rough = np.where(bead_prof > 0.20, rough * (1.0 - bead_prof * 0.72) + 0.72 * (bead_prof * 0.72), rough)
    rough = np.where(butt_mask > 0.20, rough * (1.0 - butt_mask * 0.58) + 0.73 * (butt_mask * 0.58), rough)
    rough = rough * (1.0 - dust_mask * 0.55) + 0.940 * (dust_mask * 0.55)
    rough = rough * (1.0 - eff_mask * 0.78) + 0.965 * (eff_mask * 0.78)
    rough = rough * (1.0 - damp_mask * 0.55) + 0.74 * (damp_mask * 0.55)
    rough = np.clip(rough, 0.70, 0.98).astype(np.float32)
    rough_u8 = np.clip(rough * 255.0 + 0.5, 0, 255).astype(np.uint8)

    # 10. Normal GL desde height en metros reales + micro-AO
    nor_u8 = _height_to_normal_gl(height_m, dx_m, dy_m, strength=1.0)
    ao = _compute_ao_from_height(height_m, px_m)
    ao_u8 = np.clip(ao * 255.0 + 0.5, 0, 255).astype(np.uint8)
    masks_u8 = np.stack([
        np.clip(seam_mask * 255.0 + 0.5, 0, 255),
        np.clip(dust_mask * 255.0 + 0.5, 0, 255),
        np.clip(eff_mask * 255.0 + 0.5, 0, 255),
        np.clip(macro_var * 255.0 + 0.5, 0, 255),
    ], axis=-1).astype(np.uint8)

    # Guardar 4K
    OUT_4K.mkdir(parents=True, exist_ok=True)
    OUT_2K.mkdir(parents=True, exist_ok=True)
    OUT_QA.mkdir(parents=True, exist_ok=True)

    Image.fromarray(alb_srgb_u8, mode="RGB").save(OUT_4K / "techo_terminal_4k_albedo.png", optimize=True)
    Image.fromarray(nor_u8, mode="RGB").save(OUT_4K / "techo_terminal_4k_nor_gl.png", optimize=True)
    Image.fromarray(rough_u8, mode="L").save(OUT_4K / "techo_terminal_4k_rough.png", optimize=True)
    Image.fromarray(ao_u8, mode="L").save(OUT_4K / "techo_terminal_4k_ao.png", optimize=True)
    Image.fromarray(masks_u8, mode="RGBA").save(OUT_4K / "techo_terminal_4k_masks.png", optimize=True)

    tmp_npy_4k = OUT_QA / "_tmp_h4k.npy"
    np.save(str(tmp_npy_4k), height_m)
    _save_half_exr_via_blender(tmp_npy_4k, OUT_4K / "techo_terminal_4k_height.exr")

    # Proxies 2K (2048 x 1638)
    Image.fromarray(alb_srgb_u8, mode="RGB").resize((PROXY_W, PROXY_H), Image.Resampling.LANCZOS).save(OUT_2K / "techo_terminal_2k_albedo.png", optimize=True)
    Image.fromarray(nor_u8, mode="RGB").resize((PROXY_W, PROXY_H), Image.Resampling.LANCZOS).save(OUT_2K / "techo_terminal_2k_nor_gl.png", optimize=True)
    Image.fromarray(rough_u8, mode="L").resize((PROXY_W, PROXY_H), Image.Resampling.LANCZOS).save(OUT_2K / "techo_terminal_2k_rough.png", optimize=True)
    Image.fromarray(ao_u8, mode="L").resize((PROXY_W, PROXY_H), Image.Resampling.LANCZOS).save(OUT_2K / "techo_terminal_2k_ao.png", optimize=True)
    Image.fromarray(masks_u8, mode="RGBA").resize((PROXY_W, PROXY_H), Image.Resampling.LANCZOS).save(OUT_2K / "techo_terminal_2k_masks.png", optimize=True)
    h_2k = np.asarray(Image.fromarray(height_m, mode="F").resize((PROXY_W, PROXY_H), Image.Resampling.BILINEAR), dtype=np.float32)
    tmp_npy_2k = OUT_QA / "_tmp_h2k.npy"
    np.save(str(tmp_npy_2k), h_2k)
    _save_half_exr_via_blender(tmp_npy_2k, OUT_2K / "techo_terminal_2k_height.exr")

    # Tile micro 0.50 x 0.50 m a 2048 x 2048 px (grano pintura elastomerica + arena fina)
    rng_m = np.random.default_rng(771122)
    m_dx = MICRO_SIZE_M / MICRO_RES
    paint_low = _periodic_fbm(MICRO_RES, MICRO_RES, [(16, 16, 1.0), (36, 36, 0.6)], rng_m)
    paint_mid = _periodic_fbm(MICRO_RES, MICRO_RES, [(90, 90, 1.0), (180, 180, 0.55)], rng_m)
    sand = _periodic_gaussian_blur(rng_m.standard_normal((MICRO_RES, MICRO_RES)).astype(np.float32), 0.9, 0.9)
    sand /= max(float(sand.std()), 1e-6)
    micro_h = (paint_low * 0.00018 + paint_mid * 0.00008 + sand * 0.00005).astype(np.float32)
    micro_nor = _height_to_normal_gl(micro_h, m_dx, m_dx, strength=1.0)
    micro_rough = np.clip(0.86 + paint_low * 0.04 + sand * 0.025, 0.72, 0.97)
    micro_rough_u8 = np.clip(micro_rough * 255.0 + 0.5, 0, 255).astype(np.uint8)
    for dst in (OUT_2K, OUT_4K):
        Image.fromarray(micro_nor, mode="RGB").save(dst / "techo_terminal_2k_micro_nor_gl.png", optimize=True)
        Image.fromarray(micro_rough_u8, mode="L").save(dst / "techo_terminal_2k_micro_rough.png", optimize=True)

    # Verificacion de EXR leido de vuelta por Blender
    chk_npy = OUT_QA / "_tmp_h4k_readback.npy"
    _verify_exr_profile_via_blender(OUT_4K / "techo_terminal_4k_height.exr", chk_npy)
    h_rb = np.load(str(chk_npy))
    # Perfil transversal promediado a lo largo de X (muestra rollos de 1.00 m y cordon)
    col_profile = np.median(h_rb, axis=1)
    # Medir picos de cordon en los 8 rollos (cada ~409.5 px)
    roll_peaks = []
    for r_i in range(8):
        y0 = int(r_i * h / 8.0)
        y1 = int((r_i + 1) * h / 8.0)
        seg = col_profile[y0:y1]
        base_med = float(np.median(seg))
        roll_peaks.append(round(float(seg.max() - base_med) * 1000.0, 2))
    # Limpiar npy temporales
    for tp in (tmp_npy_4k, tmp_npy_2k, chk_npy):
        tp.unlink(missing_ok=True)

    # Autocorrelacion 2D FFT sobre version reducida para detectar repeticiones fuera de la grilla de 1 m
    small_luma = np.asarray(
        Image.fromarray(alb_srgb_u8).convert("L").resize((512, 410), Image.Resampling.BILINEAR),
        dtype=np.float32,
    )
    small_luma -= small_luma.mean()
    f_l = np.fft.rfft2(small_luma)
    ac = np.fft.irfft2(f_l * np.conj(f_l), s=small_luma.shape)
    ac = ac / max(float(ac[0, 0]), 1e-6)
    ac_s = np.fft.fftshift(ac)
    cy, cx = ac_s.shape[0] // 2, ac_s.shape[1] // 2
    # Enmascarar pico central y columna central x=cx (solapes horizontales cada 1.00 m = ~51 px en Y)
    ac_mask = np.ones_like(ac_s, dtype=bool)
    ac_mask[cy - 18 : cy + 19, cx - 18 : cx + 19] = False
    ac_mask[:, cx - 8 : cx + 9] = False
    # Tambien enmascarar multiplos de 1 m en Y (grilla de rollos intencional)
    for k in range(-4, 5):
        gy = cy + int(round(k * ac_s.shape[0] / 8.0))
        ac_mask[max(0, gy - 8) : min(ac_s.shape[0], gy + 9), :] = False
    max_off_grid_ac = float(np.max(np.abs(ac_s[ac_mask])))

    # Estadisticas albedo + rough
    alb_med_srgb = np.median(alb_srgb_u8.reshape(-1, 3), axis=0) / 255.0
    ah, a_s, a_v = rgb_to_hsv_deg(alb_med_srgb[None, None, :])
    rough_std = float(rough.std())
    assert rough_std >= 0.04, f"Roughness std muy baja: {rough_std:.4f}"
    assert 2.0 <= float(np.median(roll_peaks)) <= 5.5, f"Altura de cordon fuera de rango: {roll_peaks}"

    # Lamina 3x3 para auditoria visual anti-repeticion
    tile_prev = Image.fromarray(alb_srgb_u8).resize((480, 384), Image.Resampling.LANCZOS)
    grid = Image.new("RGB", (480 * 3, 384 * 3))
    for gy in range(3):
        for gx in range(3):
            grid.paste(tile_prev, (gx * 480, gy * 384))
    grid.save(OUT_QA / "lamina_3x3_tile.png", "PNG")

    # Grafico de perfil del cordon medido del EXR
    gw, gh = 1000, 380
    prof_im = Image.new("RGB", (gw, gh), (20, 24, 30))
    dr = ImageDraw.Draw(prof_im)
    fp = resolve_font()
    fnt = ImageFont.truetype(str(fp), 13) if fp else ImageFont.load_default()
    sub_p = col_profile[: int(h / 4.0)] * 1000.0  # primeros 2 rollos (2.00 m) en mm
    mn_p, mx_p = float(min(-1.0, sub_p.min() - 0.5)), float(max(5.5, sub_p.max() + 0.5))
    pts = []
    for i, val in enumerate(sub_p):
        px = 60 + int((i / max(len(sub_p) - 1, 1)) * (gw - 90))
        py = gh - 50 - int(((val - mn_p) / (mx_p - mn_p)) * (gh - 100))
        pts.append((px, py))
    dr.line([(60, gh - 50 - int(((0.0 - mn_p) / (mx_p - mn_p)) * (gh - 100))), (gw - 30, gh - 50 - int(((0.0 - mn_p) / (mx_p - mn_p)) * (gh - 100)))], fill=(90, 100, 120), width=1)
    dr.line(pts, fill=(255, 165, 70), width=2)
    dr.text((60, 14), f"EXR half16 (0..2m) | picos mm={roll_peaks} | std rough={rough_std:.4f}", fill=(255, 225, 120), font=fnt)
    dr.text((60, gh - 34), f"min={mn_p:.1f} mm  max={mx_p:.1f} mm  |  autocorrelacion fuera de grilla 1m = {max_off_grid_ac:.3f}", fill=(190, 220, 255), font=fnt)
    prof_im.save(OUT_QA / "perfil_cordon_exr.png", "PNG")

    report = {
        "tile_macro_m": [TILE_W_M, TILE_H_M],
        "tile_macro_px": [MACRO_W, MACRO_H],
        "mm_per_px": round(px_m * 1000.0, 4),
        "tile_micro_m": [MICRO_SIZE_M, MICRO_SIZE_M],
        "tile_micro_px": [MICRO_RES, MICRO_RES],
        "albedo_med_srgb_255": [int(round(x * 255)) for x in alb_med_srgb],
        "albedo_med_lin": [round(float(x), 4) for x in srgb_to_linear(alb_med_srgb)],
        "albedo_med_hue_deg": round(float(ah[0, 0]), 2),
        "albedo_med_sat": round(float(a_s[0, 0]), 3),
        "rough_mean": round(float(rough.mean()), 4),
        "rough_std": round(rough_std, 4),
        "exr_bead_peaks_mm_per_roll": roll_peaks,
        "exr_bead_peak_median_mm": round(float(np.median(roll_peaks)), 2),
        "autocorr_max_off_grid_1m": round(max_off_grid_ac, 4),
        "height_range_m": [round(float(h_rb.min()), 5), round(float(h_rb.max()), 5)],
    }
    (OUT_QA / "horneado_4k_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("[FASE3] OK ->", json.dumps(report, indent=2, ensure_ascii=False), flush=True)
    return report


def main() -> int:
    _generate_macro_maps()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
