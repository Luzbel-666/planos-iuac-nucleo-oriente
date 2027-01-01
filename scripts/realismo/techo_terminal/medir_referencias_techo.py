#!/usr/bin/env python3
"""
scripts/realismo/techo_terminal/medir_referencias_techo.py

FASE 1 — Mediciones colorimetricas forenses y metrologia de relieve sobre las
fotos reales 8000x6000 (`FOTO_163155`, `FOTO_163210`) y frames nitidos de video
(`VID01_002.0s`, `VID01_055.0s`, `VID03_005.0s`, `VID04_006.0s`).

Salidas en `renders/trabajo/techo_terminal/01_referencias/`:
  - referencias_techo.json
  - lamina_referencias.png (con recuadros de muestreo y tabla de metricas)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.signal import find_peaks

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.agx_ocio import circular_hue_median_deg, rgb_to_hsv_deg, srgb_to_linear  # noqa: E402
from iuac_core.paths import resolve_font  # noqa: E402

REF_PHOTOS_DIR = REPO_ROOT / "Banco de Fotos" / "Zona Azotea y Terraza Tecnica" / "01_Terraza_Roja_y_Equipos_AC"
FRAMES_DIR = REPO_ROOT / "renders" / "trabajo" / "techo_terminal" / "01_referencias" / "frames"
OUT_DIR = REPO_ROOT / "renders" / "trabajo" / "techo_terminal" / "01_referencias"

SAMPLES: dict[str, dict[str, Any]] = {
    "FOTO_163210": {
        "path": REF_PHOTOS_DIR / "004_Azotea_Roja_Sector_Lateral_y_Reflector__FOTO_163210.jpg",
        "boxes": {
            "sol": [0.65, 0.65, 0.78, 0.72],
            "sol_fg": [0.56, 0.82, 0.70, 0.90],
            "solape": [0.58, 0.72, 0.78, 0.74],
            "sombra": [0.04, 0.75, 0.11, 0.82],
            "rasante": [0.055, 0.695, 0.105, 0.73],
            "pretil_gris": [0.68, 0.50, 0.84, 0.54],
            "pretil_gris_fg": [0.30, 0.80, 0.42, 0.86],
            "muro_azul": [0.22, 0.48, 0.36, 0.52],
        },
    },
    "FOTO_163155": {
        "path": REF_PHOTOS_DIR / "001_Azotea_Roja_Condensadores_AC_Vista_1__FOTO_163155.jpg",
        "boxes": {
            "sombra": [0.42, 0.53, 0.56, 0.59],
            "eflorescencia": [0.28, 0.655, 0.40, 0.68],
            "sol": [0.86, 0.58, 0.96, 0.63],
            "rasante": [0.66, 0.50, 0.70, 0.545],
            "pretil_gris": [0.28, 0.72, 0.60, 0.79],
            "muro_azul": [0.25, 0.47, 0.32, 0.54],
        },
    },
    "VID01_002.0s": {
        "path": FRAMES_DIR / "VID01_002.0s.jpg",
        "boxes": {
            "sol": [0.36, 0.55, 0.54, 0.62],
            "sombra": [0.08, 0.45, 0.22, 0.52],
            "pretil_gris": [0.76, 0.32, 0.88, 0.37],
            "muro_azul": [0.03, 0.27, 0.18, 0.32],
        },
    },
    "VID01_055.0s": {
        "path": FRAMES_DIR / "VID01_055.0s.jpg",
        "boxes": {
            "sol": [0.58, 0.38, 0.76, 0.44],
            "sombra": [0.42, 0.56, 0.62, 0.62],
            "eflorescencia": [0.46, 0.365, 0.58, 0.39],
            "pretil_gris": [0.08, 0.65, 0.24, 0.78],
        },
    },
}

COLOR_MAP = {
    "sol": (255, 190, 40),
    "sol_fg": (255, 130, 40),
    "solape": (255, 70, 220),
    "sombra": (80, 220, 255),
    "rasante": (255, 255, 80),
    "eflorescencia": (240, 240, 240),
    "pretil_gris": (120, 255, 120),
    "pretil_gris_fg": (40, 200, 120),
    "muro_azul": (80, 140, 255),
}


def _measure_box(im_srgb: np.ndarray, box: list[float]) -> dict[str, Any]:
    h, w, _ = im_srgb.shape
    x0, y0, x1, y1 = int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)
    patch = im_srgb[y0:y1, x0:x1]
    flat = patch.reshape(-1, 3)
    med_srgb = np.median(flat, axis=0)
    std_srgb = np.std(flat, axis=0)
    lin = srgb_to_linear(flat)
    med_lin = np.median(lin, axis=0)
    hsv_h, hsv_s, hsv_v = rgb_to_hsv_deg(flat)
    r_ref = max(float(med_lin[0]), 1e-6)
    ratio = [1.0, round(float(med_lin[1] / r_ref), 3), round(float(med_lin[2] / r_ref), 3)]
    return {
        "px_box": [x0, y0, x1, y1],
        "srgb_255_med": [int(round(v * 255)) for v in med_srgb],
        "srgb_std_255": [round(float(v * 255), 1) for v in std_srgb],
        "lin_med": [round(float(v), 4) for v in med_lin],
        "rgb_lin_ratio": ratio,
        "hue_deg_med": round(circular_hue_median_deg(hsv_h), 2),
        "sat_med": round(float(np.median(hsv_s)), 3),
        "val_med": round(float(np.median(hsv_v)), 3),
    }


def _measure_seam_metrology_163210(im_srgb: np.ndarray) -> dict[str, Any]:
    """Detecta picos de cordones de solape longitudinal sobre columna sunlit angosta en FOTO_163210."""
    h, w, _ = im_srgb.shape
    # Franja angosta (120 px) para que la ligera inclinacion de los rollos no emborrone el cordon
    x0, x1 = int(0.715 * w), int(0.730 * w)
    y0, y1 = int(0.56 * h), int(0.96 * h)
    strip = im_srgb[y0:y1, x0:x1]
    luma = (0.299 * strip[:, :, 0] + 0.587 * strip[:, :, 1] + 0.114 * strip[:, :, 2]).mean(axis=1)
    # Quitar tendencia suave (iluminacion) para aislar cordones
    k_bg = 121
    bg = np.convolve(np.pad(luma, k_bg // 2, mode="edge"), np.ones(k_bg) / k_bg, mode="valid")
    hp = luma - bg
    grad = np.abs(np.diff(hp, prepend=hp[0]))
    smooth_g = np.convolve(grad, np.ones(9) / 9.0, mode="same")
    peaks, _ = find_peaks(smooth_g, distance=130, prominence=0.0025)
    ys_abs = [int(y0 + p) for p in peaks]
    bead_px_widths = []
    for p in peaks[:8]:
        lo = max(0, p - 45)
        hi = min(len(smooth_g), p + 45)
        seg = smooth_g[lo:hi]
        half = float(seg.max()) * 0.45
        bead_px_widths.append(int((seg >= half).sum()))
    diffs = [ys_abs[i + 1] - ys_abs[i] for i in range(len(ys_abs) - 1)]
    ref_step_px = float(np.median(diffs)) if diffs else 0.0
    est_bead_mm = [round((bp / ref_step_px) * 1000.0, 1) for bp in bead_px_widths] if ref_step_px > 0 else []
    return {
        "image": "FOTO_163210",
        "strip_xy": [x0, y0, x1, y1],
        "detected_seam_ys_px": ys_abs,
        "seam_spacings_px": diffs,
        "bead_widths_px": bead_px_widths,
        "est_bead_width_mm_assuming_1m_pitch": est_bead_mm,
        "roll_axis_in_building_local": "X (Este-Oeste, paralelo al borde largo del edificio, -10.22 deg mundo)",
        "butt_joint_frequency_note": "Solo 0-1 junta transversal visible por cada ~10 m de rollo en FOTO_163210 / VID01_055.0s (sin aparejo ladrillo).",
        "efflorescence_note": "Meandros blancos irregulares visibles en FOTO_163155 (~0.2-0.6 m ancho) y parches de polvo claro en VID01_055.0s.",
    }


def _estimate_wb_albedo(measured: dict[str, dict[str, Any]], ref_grey_lin: float = 0.35) -> dict[str, Any]:
    out = {}
    for tag, m in measured.items():
        if "pretil_gris" not in m or "sol" not in m:
            continue
        g_lin = np.array(m["pretil_gris"]["lin_med"], dtype=np.float64)
        # Ganancia WB por canal para que pretil gris sea neutro ref_grey_lin
        gain = ref_grey_lin / np.maximum(g_lin, 1e-4)
        sol_lin = np.array(m["sol"]["lin_med"], dtype=np.float64)
        est_lin = np.clip(sol_lin * gain, 0.0, 1.0)
        est_srgb = np.where(est_lin <= 0.0031308, est_lin * 12.92, 1.055 * np.power(est_lin, 1.0 / 2.4) - 0.055)
        h, s, v = rgb_to_hsv_deg(est_srgb[None, None, :])
        r_ref = max(float(est_lin[0]), 1e-6)
        ctrl = {}
        if "muro_azul" in m:
            az_lin = np.array(m["muro_azul"]["lin_med"], dtype=np.float64)
            az_wb = np.clip(az_lin * gain, 0.0, 1.0)
            az_srgb = np.where(az_wb <= 0.0031308, az_wb * 12.92, 1.055 * np.power(az_wb, 1.0 / 2.4) - 0.055)
            ah, a_s, a_v = rgb_to_hsv_deg(az_srgb[None, None, :])
            ctrl["muro_azul_wb_srgb_255"] = [int(round(x * 255)) for x in az_srgb]
            ctrl["muro_azul_wb_hsv"] = [round(float(ah[0, 0]), 1), round(float(a_s[0, 0]), 3), round(float(a_v[0, 0]), 3)]
        out[tag] = {
            "pretil_gris_lin": [round(float(x), 4) for x in g_lin],
            "wb_gain": [round(float(x), 3) for x in gain],
            "est_albedo_lin": [round(float(x), 4) for x in est_lin],
            "est_albedo_srgb_255": [int(round(x * 255)) for x in est_srgb],
            "est_albedo_ratio": [1.0, round(float(est_lin[1] / r_ref), 3), round(float(est_lin[2] / r_ref), 3)],
            "est_albedo_hue_deg": round(float(h[0, 0]), 2),
            "est_albedo_sat": round(float(s[0, 0]), 3),
            "est_albedo_val": round(float(v[0, 0]), 3),
            "control": ctrl,
        }
    return out


def _compose_sheet(measured: dict[str, dict[str, Any]], wb: dict[str, Any], out_path: Path) -> None:
    tw, th = 720, 540
    canvas = Image.new("RGB", (tw * 2, th * 2 + 170), (20, 24, 30))
    draw = ImageDraw.Draw(canvas)
    fp = resolve_font()
    fnt = ImageFont.truetype(str(fp), 16) if fp else ImageFont.load_default()
    fnt_sm = ImageFont.truetype(str(fp), 13) if fp else ImageFont.load_default()

    tags = ["FOTO_163210", "FOTO_163155", "VID01_002.0s", "VID01_055.0s"]
    for idx, tag in enumerate(tags):
        p = SAMPLES[tag]["path"]
        im = Image.open(p).convert("RGB")
        ow, oh = im.size
        # Letterbox preserve aspect
        sc = min(tw / ow, th / oh)
        nw, nh = int(ow * sc), int(oh * sc)
        im_r = im.resize((nw, nh), Image.Resampling.LANCZOS)
        ox = (idx % 2) * tw + (tw - nw) // 2
        oy = (idx // 2) * th + (th - nh) // 2
        canvas.paste(im_r, (ox, oy))
        draw.rectangle([ox + 4, oy + 4, ox + 210, oy + 28], fill=(10, 12, 18))
        draw.text((ox + 10, oy + 7), tag, fill=(255, 220, 90), font=fnt)

        for rname, box in SAMPLES[tag]["boxes"].items():
            col = COLOR_MAP.get(rname, (255, 255, 255))
            bx0 = ox + int(box[0] * nw)
            by0 = oy + int(box[1] * nh)
            bx1 = ox + int(box[2] * nw)
            by1 = oy + int(box[3] * nh)
            draw.rectangle([bx0, by0, bx1, by1], outline=col, width=3)
            draw.text((bx0 + 2, max(oy, by0 - 15)), rname, fill=col, font=fnt_sm)

    # Resumen numerico abajo
    yy = th * 2 + 12
    draw.text((16, yy), "Resumen forense (mediana sRGB / Matiz / Sat / R:G:B lineal) y Albedo estimado WB (pretil_gris = 0.35 lin):", fill=(255, 220, 90), font=fnt)
    yy += 26
    for tag in tags:
        m = measured[tag]
        parts = [f"{tag}:"]
        for rn in ("sol", "sombra", "rasante", "eflorescencia"):
            if rn in m:
                d = m[rn]
                parts.append(f"{rn}={tuple(d['srgb_255_med'])} H={d['hue_deg_med']}° S={d['sat_med']} R:G:B={d['rgb_lin_ratio']}")
        draw.text((16, yy), " | ".join(parts), fill=(225, 232, 240), font=fnt_sm)
        yy += 18
        if tag in wb:
            wbi = wb[tag]
            draw.text(
                (34, yy),
                f"WB est_albedo={tuple(wbi['est_albedo_srgb_255'])} H={wbi['est_albedo_hue_deg']}° S={wbi['est_albedo_sat']} lin={wbi['est_albedo_lin']} ratio={wbi['est_albedo_ratio']}",
                fill=(130, 255, 160),
                font=fnt_sm,
            )
            yy += 19
    canvas.save(out_path, "PNG")


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    measured: dict[str, dict[str, Any]] = {}
    for tag, spec in SAMPLES.items():
        p = spec["path"]
        assert p.is_file(), f"No existe referencia: {p}"
        im = np.asarray(Image.open(p).convert("RGB"), dtype=np.float64) / 255.0
        measured[tag] = {rn: _measure_box(im, box) for rn, box in spec["boxes"].items()}
        if tag == "FOTO_163210":
            metrology = _measure_seam_metrology_163210(im)

    wb = _estimate_wb_albedo(measured, ref_grey_lin=0.35)
    payload = {
        "schema_version": "1.0.0",
        "reference_grey_linear": 0.35,
        "measured_regions": measured,
        "wb_albedo_estimates": wb,
        "metrology": metrology,
        "roll_orientation_confirmed": "Eje X local de INT_FINAL_Edificio_IUAC_Root (-10.22 deg mundo)",
    }
    json_p = OUT_DIR / "referencias_techo.json"
    json_p.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    sheet_p = OUT_DIR / "lamina_referencias.png"
    _compose_sheet(measured, wb, sheet_p)
    print(f"[FASE1] OK -> {json_p.name}, {sheet_p.name}", flush=True)
    print(json.dumps(wb, indent=2, ensure_ascii=False), flush=True)
    print(json.dumps(metrology, indent=2, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
