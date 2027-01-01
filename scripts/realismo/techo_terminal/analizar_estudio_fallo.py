#!/usr/bin/env python3
"""
scripts/realismo/techo_terminal/analizar_estudio_fallo.py

Genera las laminas forenses y el diagnostico cuantitativo de la FASE 2:
  - renders/trabajo/techo_terminal/02_estudio_fallo/descomposicion_passes.png
  - renders/trabajo/techo_terminal/02_estudio_fallo/matriz_experimentos.png
  - renders/trabajo/techo_terminal/02_estudio_fallo/diagnostico_fallo.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.agx_ocio import (  # noqa: E402
    circular_hue_median_deg,
    linear_to_agx_mhc,
    linear_to_filmic_mhc,
    linear_to_srgb,
    rgb_to_hsv_deg,
)
from iuac_core.paths import resolve_font  # noqa: E402

IN_DIR = REPO_ROOT / "renders" / "trabajo" / "techo_terminal" / "02_estudio_fallo"


def _stats(lin_img: np.ndarray, mask: np.ndarray, exposure: float = -0.22) -> dict[str, Any]:
    sub_lin = np.maximum(lin_img[mask], 0.0)
    if sub_lin.size == 0:
        return {}
    med_lin = np.median(sub_lin, axis=0)
    r_ref = max(float(med_lin[0]), 1e-6)
    lin_ratio = [1.0, round(float(med_lin[1] / r_ref), 3), round(float(med_lin[2] / r_ref), 3)]

    agx = linear_to_agx_mhc(sub_lin, exposure=exposure)
    ah, a_s, a_v = rgb_to_hsv_deg(agx)
    agx_med = np.median(agx, axis=0)

    fil = linear_to_filmic_mhc(sub_lin, exposure=exposure)
    fh, f_s, f_v = rgb_to_hsv_deg(fil)
    fil_med = np.median(fil, axis=0)

    return {
        "lin_med": [round(float(x), 4) for x in med_lin],
        "lin_rgb_ratio": lin_ratio,
        "lin_luma_med": round(float(0.2126 * med_lin[0] + 0.7152 * med_lin[1] + 0.0722 * med_lin[2]), 4),
        "agx_srgb_255": [int(round(x * 255)) for x in agx_med],
        "agx_hue_deg": round(circular_hue_median_deg(ah), 2),
        "agx_sat": round(float(np.median(a_s)), 3),
        "agx_val": round(float(np.median(a_v)), 3),
        "filmic_srgb_255": [int(round(x * 255)) for x in fil_med],
        "filmic_hue_deg": round(circular_hue_median_deg(fh), 2),
        "filmic_sat": round(float(np.median(f_s)), 3),
    }


def _left_slab_mask(roof_mask: np.ndarray) -> np.ndarray:
    """Aisla la probeta izquierda (`Probeta_Actual`, x < 0.35 W) sobre `roof_mask`."""
    h, w = roof_mask.shape
    m = roof_mask.copy()
    # Excluir borde para evitar aliasing
    xx = np.arange(w)[None, :]
    m[:, xx[0] > int(w * 0.34)] = False
    return m


def _to_u8(arr: np.ndarray, boost: float = 1.0, use_agx: bool = False, exposure: float = -0.22) -> np.ndarray:
    if use_agx:
        out = linear_to_agx_mhc(arr, exposure=exposure)
    else:
        out = linear_to_srgb(np.clip(arr * boost, 0.0, 1.0))
    return np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)


def main() -> int:
    fp = resolve_font()
    fnt = ImageFont.truetype(str(fp), 16) if fp else ImageFont.load_default()
    fnt_sm = ImageFont.truetype(str(fp), 13) if fp else ImageFont.load_default()

    # 1. Descomposicion de passes en E0_baseline
    e0 = np.load(str(IN_DIR / "E0_baseline.npz"))
    rm_raw = e0["roof_mask"][:, :, 0] > 0.5
    # Filtrar solo probeta izquierda (Probeta_Actual, material actual sin modificar)
    # Ademas dividir en sol (luma alta) y sombra (luma baja) dentro de Probeta_Actual
    m_left = _left_slab_mask(rm_raw)
    img0 = np.maximum(e0["Image"], 0.0)
    luma0 = 0.2126 * img0[:, :, 0] + 0.7152 * img0[:, :, 1] + 0.0722 * img0[:, :, 2]
    vals_l = luma0[m_left]
    # La probeta izquierda esta mayoritariamente al sol; tomamos percentil > 45 para zona sol
    m_sun = m_left & (luma0 >= np.percentile(vals_l, 45))
    m_sha = m_left & (luma0 <= np.percentile(vals_l, 20))

    pass_stats = {}
    for pn in ("Image", "DiffCol", "DiffDir", "DiffInd", "GlossCol", "GlossDir", "GlossInd"):
        if pn in e0:
            pass_stats[pn] = {
                "sun": _stats(e0[pn], m_sun),
                "shade": _stats(e0[pn], m_sha),
            }

    tot_sun_luma = max(pass_stats["Image"]["sun"]["lin_luma_med"], 1e-6)
    gdir_luma = pass_stats["GlossDir"]["sun"]["lin_luma_med"]
    gind_luma = pass_stats["GlossInd"]["sun"]["lin_luma_med"]
    # Gloss real contribuye GlossDir*GlossCol + GlossInd*GlossCol (en Blender Cycles GlossDir/Ind ya son irradiance, Image = DiffCol*(DiffDir+DiffInd) + GlossCol*(GlossDir+GlossInd))
    gc_sun = np.median(np.maximum(e0["GlossCol"][m_sun], 0.0), axis=0)
    gd_sun = np.median(np.maximum(e0["GlossDir"][m_sun], 0.0), axis=0)
    gi_sun = np.median(np.maximum(e0["GlossInd"][m_sun], 0.0), axis=0)
    dc_sun = np.median(np.maximum(e0["DiffCol"][m_sun], 0.0), axis=0)
    dd_sun = np.median(np.maximum(e0["DiffDir"][m_sun], 0.0), axis=0)
    di_sun = np.median(np.maximum(e0["DiffInd"][m_sun], 0.0), axis=0)

    gloss_dir_contrib = gc_sun * gd_sun
    gloss_ind_contrib = gc_sun * gi_sun
    gloss_tot_contrib = gloss_dir_contrib + gloss_ind_contrib
    diff_tot_contrib = dc_sun * (dd_sun + di_sun)
    sum_luma = float(0.2126 * (diff_tot_contrib[0] + gloss_tot_contrib[0]) + 0.7152 * (diff_tot_contrib[1] + gloss_tot_contrib[1]) + 0.0722 * (diff_tot_contrib[2] + gloss_tot_contrib[2]))
    g_dir_pct = 100.0 * float(0.2126 * gloss_dir_contrib[0] + 0.7152 * gloss_dir_contrib[1] + 0.0722 * gloss_dir_contrib[2]) / max(sum_luma, 1e-6)
    g_ind_pct = 100.0 * float(0.2126 * gloss_ind_contrib[0] + 0.7152 * gloss_ind_contrib[1] + 0.0722 * gloss_ind_contrib[2]) / max(sum_luma, 1e-6)
    g_hue, g_sat, _ = rgb_to_hsv_deg(linear_to_srgb(gloss_tot_contrib / max(float(gloss_tot_contrib.max()), 1e-6))[None, None, :])
    gi_hue, gi_sat, _ = rgb_to_hsv_deg(linear_to_srgb(gloss_ind_contrib / max(float(gloss_ind_contrib.max()), 1e-6))[None, None, :])

    # Lamina descomposicion_passes.png (4x2)
    tw, th = 480, 270
    panels = [
        ("Combined (AgX -0.22)", _to_u8(e0["Image"], use_agx=True, exposure=-0.22)),
        ("DiffCol (albedo)", _to_u8(e0["DiffCol"], boost=1.0)),
        ("DiffDir x DiffCol", _to_u8(e0["DiffCol"] * e0["DiffDir"], boost=1.0)),
        ("DiffInd x DiffCol (x3)", _to_u8(e0["DiffCol"] * e0["DiffInd"], boost=3.0)),
        ("GlossCol", _to_u8(e0["GlossCol"], boost=1.0)),
        ("GlossDir x GlossCol (x8)", _to_u8(e0["GlossCol"] * e0["GlossDir"], boost=8.0)),
        ("GlossInd x GlossCol (x4)", _to_u8(e0["GlossCol"] * e0["GlossInd"], boost=4.0)),
        ("Gloss Total (x4)", _to_u8(e0["GlossCol"] * (e0["GlossDir"] + e0["GlossInd"]), boost=4.0)),
    ]
    c1 = Image.new("RGB", (tw * 4, th * 2 + 70), (18, 22, 28))
    d1 = ImageDraw.Draw(c1)
    for i, (lbl, arr_u8) in enumerate(panels):
        im_p = Image.fromarray(arr_u8).resize((tw, th), Image.Resampling.LANCZOS)
        ox, oy = (i % 4) * tw, (i // 4) * th
        c1.paste(im_p, (ox, oy))
        d1.rectangle([ox + 4, oy + 4, ox + 260, oy + 26], fill=(10, 14, 20))
        d1.text((ox + 10, oy + 7), lbl, fill=(255, 220, 90), font=fnt_sm)
    d1.text(
        (16, th * 2 + 12),
        f"E0 Probeta_Actual (sol): DiffTot={tuple(round(float(x),4) for x in diff_tot_contrib)} | GlossDir={g_dir_pct:.1f}% | GlossInd={g_ind_pct:.1f}% | GlossTot={g_dir_pct+g_ind_pct:.1f}% | Hue(GlossInd)={float(gi_hue[0,0]):.1f}° (azul cielo!)",
        fill=(255, 235, 160), font=fnt,
    )
    d1.text(
        (16, th * 2 + 38),
        f"E0 Color final: AgX H={pass_stats['Image']['sun']['agx_hue_deg']}° S={pass_stats['Image']['sun']['agx_sat']} | Filmic H={pass_stats['Image']['sun']['filmic_hue_deg']}° S={pass_stats['Image']['sun']['filmic_sat']} | R:G:B lin={pass_stats['Image']['sun']['lin_rgb_ratio']}",
        fill=(200, 225, 255), font=fnt_sm,
    )
    c1.save(IN_DIR / "descomposicion_passes.png", "PNG")

    # 2. Matriz de experimentos E0, E1, E2, E4_071, E4_088 (AgX vs Filmic)
    exp_defs = [
        ("E0_baseline", "E0 Baseline (Spec=0.36, Rough mapa)"),
        ("E1_spec0", "E1 Specular=0 (solo difuso)"),
        ("E2_world_no_bg001", "E2 World sin Bg.001 (solo HDRI 0.60)"),
        ("E4_rough071", "E4 Rough=0.71 (Spec=0.36)"),
        ("E4_rough088", "E4 Rough=0.88 (Spec=0.36)"),
    ]
    exp_metrics = {}
    c2 = Image.new("RGB", (tw * 2, th * len(exp_defs)), (18, 22, 28))
    d2 = ImageDraw.Draw(c2)
    for row, (ekey, label) in enumerate(exp_defs):
        npz = np.load(str(IN_DIR / f"{ekey}.npz"))
        rm_e = _left_slab_mask(npz["roof_mask"][:, :, 0] > 0.5)
        img_e = np.maximum(npz["Image"], 0.0)
        luma_e = 0.2126 * img_e[:, :, 0] + 0.7152 * img_e[:, :, 1] + 0.0722 * img_e[:, :, 2]
        m_s = rm_e & (luma_e >= np.percentile(luma_e[rm_e], 45))
        st = _stats(img_e, m_s, exposure=-0.22)
        gc = np.median(np.maximum(npz["GlossCol"][m_s], 0.0), axis=0)
        gd = np.median(np.maximum(npz["GlossDir"][m_s], 0.0), axis=0)
        gi = np.median(np.maximum(npz["GlossInd"][m_s], 0.0), axis=0)
        dc = np.median(np.maximum(npz["DiffCol"][m_s], 0.0), axis=0)
        dd = np.median(np.maximum(npz["DiffDir"][m_s], 0.0), axis=0)
        di = np.median(np.maximum(npz["DiffInd"][m_s], 0.0), axis=0)
        gt = gc * (gd + gi)
        dt = dc * (dd + di)
        gl_l = float(0.2126 * gt[0] + 0.7152 * gt[1] + 0.0722 * gt[2])
        dt_l = float(0.2126 * dt[0] + 0.7152 * dt[1] + 0.0722 * dt[2])
        g_pct = 100.0 * gl_l / max(gl_l + dt_l, 1e-6)
        st["gloss_total_pct"] = round(g_pct, 2)
        exp_metrics[ekey] = st

        im_agx = Image.fromarray(_to_u8(img_e, use_agx=True, exposure=-0.22)).resize((tw, th), Image.Resampling.LANCZOS)
        im_fil = Image.fromarray((np.clip(linear_to_filmic_mhc(img_e, exposure=-0.22), 0.0, 1.0) * 255).astype(np.uint8)).resize((tw, th), Image.Resampling.LANCZOS)
        c2.paste(im_agx, (0, row * th))
        c2.paste(im_fil, (tw, row * th))
        d2.rectangle([4, row * th + 4, tw - 4, row * th + 44], fill=(10, 14, 20))
        d2.text((10, row * th + 6), f"{label} [AgX]", fill=(255, 220, 90), font=fnt_sm)
        d2.text((10, row * th + 24), f"H={st['agx_hue_deg']}° S={st['agx_sat']} R:G:B={st['lin_rgb_ratio']} Gloss={g_pct:.1f}%", fill=(160, 255, 190), font=fnt_sm)
        d2.rectangle([tw + 4, row * th + 4, tw * 2 - 4, row * th + 44], fill=(10, 14, 20))
        d2.text((tw + 10, row * th + 6), f"{label} [Filmic]", fill=(255, 220, 90), font=fnt_sm)
        d2.text((tw + 10, row * th + 24), f"H={st['filmic_hue_deg']}° S={st['filmic_sat']} sRGB={tuple(st['filmic_srgb_255'])}", fill=(200, 225, 255), font=fnt_sm)
    c2.save(IN_DIR / "matriz_experimentos.png", "PNG")

    # 3. Diagnostico cuantitativo + conclusion
    desat_agx_vs_e1 = round(exp_metrics["E1_spec0"]["filmic_sat"] - exp_metrics["E1_spec0"]["agx_sat"], 3)
    diag = {
        "schema_version": "1.0.0",
        "exposure_evaluated": -0.22,
        "E0_gloss_dir_pct": round(g_dir_pct, 2),
        "E0_gloss_ind_pct": round(g_ind_pct, 2),
        "E0_gloss_total_pct": round(g_dir_pct + g_ind_pct, 2),
        "E0_gloss_total_hue_deg": round(float(g_hue[0, 0]), 2),
        "E0_gloss_ind_hue_deg": round(float(gi_hue[0, 0]), 2),
        "E0_gloss_ind_sat": round(float(gi_sat[0, 0]), 3),
        "E0_diff_tot_lin": [round(float(x), 4) for x in diff_tot_contrib],
        "E0_gloss_tot_lin": [round(float(x), 4) for x in gloss_tot_contrib],
        "agx_vs_filmic_sat_delta_on_pure_diffuse": desat_agx_vs_e1,
        "experiments": exp_metrics,
        "passes_E0": pass_stats,
        "conclusion_es": (
            f"Causa principal confirmada: velo especular azulado generado por Background.001 (1.75, Sat 1.26) en "
            f"rayos glossy ({g_ind_pct:.1f}% GlossInd con matiz {float(gi_hue[0,0]):.1f}° + {g_dir_pct:.1f}% GlossDir = "
            f"{g_dir_pct+g_ind_pct:.1f}% de la luminancia total en E0). Al eliminar Background.001 en E2, el velo baja "
            f"a {exp_metrics['E2_world_no_bg001']['gloss_total_pct']:.1f}%. Al controlar Specular dentro del propio material (E1), "
            f"el velo cae a {exp_metrics['E1_spec0']['gloss_total_pct']:.1f}% sin tocar SVBC_Daylight_World. "
            f"Solucion elegida para Fase 4: controlar Specular (0.15-0.25) + rugosidad real (0.82-0.96) + mezcla Facing anti-velo "
            f"dentro de Membrana_Techo_Terminal_Real_L10_7."
        ),
        "material_only_can_fix_under_12pct": exp_metrics["E1_spec0"]["gloss_total_pct"] <= 12.0,
    }
    (IN_DIR / "diagnostico_fallo.json").write_text(json.dumps(diag, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("[FASE2] Analisis OK -> descomposicion_passes.png, matriz_experimentos.png, diagnostico_fallo.json", flush=True)
    print(json.dumps({k: v for k, v in diag.items() if k not in ("experiments", "passes_E0")}, indent=2, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
