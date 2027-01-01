"""scripts/iuac_core/agx_ocio.py

Transformaciones de color analiticas puras (NumPy) para evaluar renders lineales
a traves de AgX (- Medium High Contrast) y Filmic (- Medium High Contrast),
ademas de utilidades colorimetricas (sRGB <-> lineal, HSV en grados, CIELAB,
Delta E 2000). Sin dependencias de OpenColorIO ni OpenCV.
"""
from __future__ import annotations

import numpy as np

# Matrices oficiales Blender 4.x AgX (Rec.709 / sRGB linear <-> AgX Log)
# Fuente: Blender OCIO config.ocio (AgX Log inset/rotation + AgX_Base_sRGB outset)
AGX_INSET_MATRIX = np.array(
    [
        [0.842479062253094, 0.0784335999999992, 0.0792237451477643],
        [0.0423282422610123, 0.878468636469772, 0.0791661274605434],
        [0.0423756549057051, 0.0784336, 0.879142973793104],
    ],
    dtype=np.float64,
)

AGX_OUTSET_MATRIX = np.array(
    [
        [1.19687900512017, -0.0980208811401368, -0.0990297440797205],
        [-0.0528968517574562, 1.15190312990417, -0.0989611768448433],
        [-0.0529716355144438, -0.0980434501171241, 1.15107367264116],
    ],
    dtype=np.float64,
)

AGX_MIN_EV = -12.47393
AGX_MAX_EV = 4.026069

# Matriz oficial sRGB/Rec.709 lineal -> XYZ D65
_RGB_TO_XYZ_D65 = np.array(
    [
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ],
    dtype=np.float64,
)
_WHITE_D65 = np.array([0.95047, 1.00000, 1.08883], dtype=np.float64)


def srgb_to_linear(srgb: np.ndarray) -> np.ndarray:
    """Convierte sRGB [0..1] a lineal Rec.709."""
    x = np.clip(np.asarray(srgb, dtype=np.float64), 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4))


def linear_to_srgb(lin: np.ndarray) -> np.ndarray:
    """Convierte lineal Rec.709 a sRGB [0..1]."""
    x = np.clip(np.asarray(lin, dtype=np.float64), 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1.0 / 2.4) - 0.055)


def _agx_default_contrast_approx(x: np.ndarray) -> np.ndarray:
    x2 = x * x
    x4 = x2 * x2
    return (
        15.5 * x4 * x2
        - 40.14 * x4 * x
        + 31.96 * x4
        - 6.868 * x2 * x
        + 0.4298 * x2
        + 0.1191 * x
        - 0.00232
    )


def _apply_cdl_power_sat(val: np.ndarray, slope: float, power: float, sat: float) -> np.ndarray:
    """Aplica Look tipo CDL (slope/power/saturation) tras AgX Base para Medium High Contrast."""
    out = np.power(np.maximum(val * slope, 0.0), power)
    luma = 0.2126 * out[..., 0:1] + 0.7152 * out[..., 1:2] + 0.0722 * out[..., 2:3]
    out = luma + sat * (out - luma)
    return np.maximum(out, 0.0)


def linear_to_agx_mhc(
    linear_rgb: np.ndarray,
    *,
    exposure: float = 0.0,
    look_power: float = 1.20,
    look_sat: float = 1.20,
    base_only: bool = False,
) -> np.ndarray:
    """Aplica AgX (Blender 4.x) con look `Medium High Contrast` a RGB lineal.

    En Blender 4.5, el look `AgX - Medium High Contrast` es equivalente en display
    a un contraste/power ~1.20 y saturacion ~1.20 sobre la imagen base AgX (antes
    del EOTF o en espacio perceptualmente equivalente ~2.2).
    """
    arr = np.maximum(np.asarray(linear_rgb, dtype=np.float64), 0.0)
    if exposure != 0.0:
        arr = arr * (2.0 ** float(exposure))

    shape = arr.shape
    flat = arr.reshape(-1, 3)

    # Inset matrix (Rec.709 -> AgX working)
    val = flat @ AGX_INSET_MATRIX.T
    val = np.maximum(val, 1e-10)

    # Log2 shaper [-12.47393, +4.026069] -> [0, 1]
    val = np.log2(val)
    val = np.clip(val, AGX_MIN_EV, AGX_MAX_EV)
    val = (val - AGX_MIN_EV) / (AGX_MAX_EV - AGX_MIN_EV)

    # Sigmoid AgX Base
    val = np.clip(_agx_default_contrast_approx(val), 0.0, 1.0)

    # Outset matrix (devuelve a espacio display codificado ~gamma 2.2)
    val = val @ AGX_OUTSET_MATRIX.T
    val = np.clip(val, 0.0, 1.0)

    # Look Medium High Contrast (Blender 4.5 config.ocio: power 1.20, sat 1.20 en AgX Base display-linear)
    # Convertimos de display-gamma 2.2 a lineal, aplicamos look, y volvemos a sRGB
    disp_lin = np.power(np.maximum(val, 0.0), 2.2)
    if not base_only:
        disp_lin = _apply_cdl_power_sat(disp_lin, slope=1.0, power=look_power, sat=look_sat)
    out = linear_to_srgb(disp_lin)
    return out.reshape(shape)


def linear_to_filmic_mhc(linear_rgb: np.ndarray, *, exposure: float = 0.0) -> np.ndarray:
    """Aproximacion analitica limpia de Filmic + Medium High Contrast (para comparativa E3)."""
    arr = np.maximum(np.asarray(linear_rgb, dtype=np.float64), 0.0)
    if exposure != 0.0:
        arr = arr * (2.0 ** float(exposure))
    # Desaturacion suave de highlights propia de Filmic + curva log-sigmoid
    shape = arr.shape
    flat = arr.reshape(-1, 3)
    ev = np.log2(np.maximum(flat, 1e-6))
    # Rango tipico Filmic: -10 .. +6.5 EV, middle grey = 0.18 (-2.47 EV -> ~0.46)
    t = np.clip((ev + 10.0) / 16.5, 0.0, 1.0)
    # Curva S con pivote en gris medio
    s = 1.0 / (1.0 + np.exp(-7.2 * (t - 0.48)))
    s_lo = 1.0 / (1.0 + np.exp(-7.2 * (0.0 - 0.48)))
    s_hi = 1.0 / (1.0 + np.exp(-7.2 * (1.0 - 0.48)))
    y = np.clip((s - s_lo) / (s_hi - s_lo), 0.0, 1.0)
    # Filmic desatura menos violentamente en medios pero desatura altas luces
    luma = 0.2126 * y[:, 0:1] + 0.7152 * y[:, 1:2] + 0.0722 * y[:, 2:3]
    hi_fac = np.clip((luma - 0.65) / 0.35, 0.0, 1.0) * 0.55
    y = y * (1.0 - hi_fac) + luma * hi_fac
    # Medium High Contrast punch
    y = np.power(np.clip(y, 0.0, 1.0), 1.15)
    return np.clip(y, 0.0, 1.0).reshape(shape)


def rgb_to_hsv_deg(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Convierte RGB [0..1] a (H_deg [0..360), S [0..1], V [0..1])."""
    arr = np.clip(np.asarray(rgb, dtype=np.float64), 0.0, 1.0)
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin

    h = np.zeros_like(cmax)
    nz = delta > 1e-8
    mr = nz & (cmax == r)
    mg = nz & (cmax == g) & (~mr)
    mb = nz & (~mr) & (~mg)
    h[mr] = (60.0 * ((g[mr] - b[mr]) / delta[mr])) % 360.0
    h[mg] = (60.0 * ((b[mg] - r[mg]) / delta[mg]) + 120.0) % 360.0
    h[mb] = (60.0 * ((r[mb] - g[mb]) / delta[mb]) + 240.0) % 360.0

    s = np.where(cmax > 1e-8, delta / np.maximum(cmax, 1e-8), 0.0)
    return h, s, cmax


def circular_hue_median_deg(h_deg: np.ndarray) -> float:
    """Mediana circular aproximada (media angular en vector unitario o mediana desenvuelta)."""
    ang = np.deg2rad(np.asarray(h_deg, dtype=np.float64).ravel())
    if ang.size == 0:
        return 0.0
    ref = float(np.arctan2(np.mean(np.sin(ang)), np.mean(np.cos(ang))))
    diff = (ang - ref + np.pi) % (2.0 * np.pi) - np.pi
    med = ref + float(np.median(diff))
    return float(np.rad2deg(med) % 360.0)


def linear_rgb_to_lab(lin_rgb: np.ndarray) -> np.ndarray:
    """Convierte RGB lineal Rec.709 a CIELAB (D65)."""
    arr = np.maximum(np.asarray(lin_rgb, dtype=np.float64), 0.0)
    xyz = arr @ _RGB_TO_XYZ_D65.T
    xyz_n = xyz / _WHITE_D65
    eps = 216.0 / 24389.0
    kappa = 24389.0 / 27.0
    f = np.where(xyz_n > eps, np.cbrt(xyz_n), (kappa * xyz_n + 16.0) / 116.0)
    L = 116.0 * f[..., 1] - 16.0
    a = 500.0 * (f[..., 0] - f[..., 1])
    b = 200.0 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def srgb_to_lab(srgb: np.ndarray) -> np.ndarray:
    return linear_rgb_to_lab(srgb_to_linear(srgb))


def delta_e_2000(lab1: np.ndarray, lab2: np.ndarray) -> np.ndarray:
    """Calcula CIEDE2000 (Sharma et al. 2005) entre dos arrays CIELAB."""
    l1, a1, b1 = np.asarray(lab1, dtype=np.float64)[..., 0], np.asarray(lab1, dtype=np.float64)[..., 1], np.asarray(lab1, dtype=np.float64)[..., 2]
    l2, a2, b2 = np.asarray(lab2, dtype=np.float64)[..., 0], np.asarray(lab2, dtype=np.float64)[..., 1], np.asarray(lab2, dtype=np.float64)[..., 2]

    c1 = np.hypot(a1, b1)
    c2 = np.hypot(a2, b2)
    c_bar = 0.5 * (c1 + c2)
    c_bar7 = c_bar ** 7
    g = 0.5 * (1.0 - np.sqrt(c_bar7 / (c_bar7 + 25.0 ** 7)))

    a1p = (1.0 + g) * a1
    a2p = (1.0 + g) * a2
    c1p = np.hypot(a1p, b1)
    c2p = np.hypot(a2p, b2)

    h1p = np.degrees(np.arctan2(b1, a1p)) % 360.0
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360.0

    dl_p = l2 - l1
    dc_p = c2p - c1p

    dh_raw = h2p - h1p
    mask_zero = (c1p * c2p) < 1e-12
    dh_p = np.where(np.abs(dh_raw) <= 180.0, dh_raw, np.where(dh_raw > 180.0, dh_raw - 360.0, dh_raw + 360.0))
    dh_p = np.where(mask_zero, 0.0, dh_p)
    dH_p = 2.0 * np.sqrt(c1p * c2p) * np.sin(np.radians(0.5 * dh_p))

    l_bar_p = 0.5 * (l1 + l2)
    c_bar_p = 0.5 * (c1p + c2p)

    hs_abs = np.abs(h1p - h2p)
    h_sum = h1p + h2p
    h_bar_p = np.where(
        mask_zero,
        h_sum,
        np.where(hs_abs <= 180.0, 0.5 * h_sum, np.where(h_sum < 360.0, 0.5 * (h_sum + 360.0), 0.5 * (h_sum - 360.0))),
    )

    T = (
        1.0
        - 0.17 * np.cos(np.radians(h_bar_p - 30.0))
        + 0.24 * np.cos(np.radians(2.0 * h_bar_p))
        + 0.32 * np.cos(np.radians(3.0 * h_bar_p + 6.0))
        - 0.20 * np.cos(np.radians(4.0 * h_bar_p - 63.0))
    )

    d_theta = 30.0 * np.exp(-(((h_bar_p - 275.0) / 25.0) ** 2))
    c_bar_p7 = c_bar_p ** 7
    r_c = 2.0 * np.sqrt(c_bar_p7 / (c_bar_p7 + 25.0 ** 7))
    s_l = 1.0 + (0.015 * (l_bar_p - 50.0) ** 2) / np.sqrt(20.0 + (l_bar_p - 50.0) ** 2)
    s_c = 1.0 + 0.045 * c_bar_p
    s_h = 1.0 + 0.015 * c_bar_p * T
    r_t = -np.sin(np.radians(2.0 * d_theta)) * r_c

    de = np.sqrt(
        (dl_p / s_l) ** 2
        + (dc_p / s_c) ** 2
        + (dH_p / s_h) ** 2
        + r_t * (dc_p / s_c) * (dH_p / s_h)
    )
    return de


__all__ = [
    "AGX_INSET_MATRIX",
    "AGX_OUTSET_MATRIX",
    "circular_hue_median_deg",
    "delta_e_2000",
    "linear_rgb_to_lab",
    "linear_to_agx_mhc",
    "linear_to_filmic_mhc",
    "linear_to_srgb",
    "rgb_to_hsv_deg",
    "srgb_to_lab",
    "srgb_to_linear",
]
