#!/usr/bin/env python3
"""Generador vectorial de los 5 Planos Técnicos Internos del Modelo 3D (As-Built 3D).

Uso:
    python3 scripts/planos_3d_internos/generar_planos_modelo_3d.py \
      --input /ruta/geometria_3d_extraida.json \
      --output-dir /ruta/salida

Genera:
  - PLANO_3D_01_Planta_Baja_Ala_Este_02B_y_Perimetro_34v.pdf
  - PLANO_3D_02_Planta_Azotea_y_Cubiertas_34v.pdf
  - PLANO_3D_03_Planta_Alta_y_Pisos_2_3_APP_TWR.pdf
  - PLANO_3D_04_Implantacion_Vialidad_y_Entorno_SVBC.pdf
  - PLANO_3D_05_Alzados_y_Diferencias_vs_Oficial.pdf
  - PLANOS_INTERNOS_MODELO_3D_COMPLETO.pdf (compilado 5 páginas)
  - previews_png/PLANO_3D_0X_*.png (180 DPI)
  - README_PLANOS_MODELO_3D.md

DOCUMENTO DE USO INTERNO — NO SUSTITUYE LOS PLANOS OFICIALES ENTREGADOS A LAS AUTORIDADES.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
from typing import Any

import matplotlib
matplotlib.use("Agg")
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.collections import LineCollection, PolyCollection  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.planos_3d_internos import (  # noqa: E402
    BANNER_BOTTOM,
    BANNER_TOP,
    DISCLAIMER_LINE,
    validate_extracted_schema,
)

# Formato de lámina arquitectónica paisaje (22.0 x 14.5 in = 558.8 x 368.3 mm)
SHEET_W_IN = 22.0
SHEET_H_IN = 14.5
PREVIEW_DPI = 150

# Paleta CAD limpia y de alto contraste
C_NAVY = "#0F172A"
C_SLATE = "#334155"
C_MUTED = "#64748B"
C_GRID = "#CBD5E1"
C_BG_PANEL = "#F8FAFC"
C_BANNER_TOP = "#881337"
C_BANNER_BOT = "#9A3412"
C_WALL = "#1E293B"
C_DOOR_FILL = "#FACC15"
C_DOOR_EDGE = "#B45309"
C_WIN_FILL = "#38BDF8"
C_WIN_EDGE = "#1D4ED8"
C_PERIM_34V = "#EA580C"
C_FURN = "#94A3B8"
C_STAIR = "#475569"
C_ROOF_TERR = "#C25947"
C_ROOF_GRAY = "#94A3B8"
C_ROOF_DARK = "#64748B"
C_DIV_WALL = "#1D4ED8"
C_RAIL = "#DC2626"

ROLE_COLORS = {
    "wall_blue": ("#2C5E9E", "#1E3A5F"),
    "wall_white": ("#F1F5F9", "#475569"),
    "wall_yellow": ("#EAB308", "#A16207"),
    "glass": ("#7DD3FC", "#0369A1"),
    "roof_terracotta": ("#B4533C", "#7C2D12"),
    "metal_dark": ("#334155", "#0F172A"),
    "door_amber": ("#FACC15", "#B45309"),
    "concrete_gray": ("#CBD5E1", "#475569"),
    "railing": ("#DC2626", "#7F1D1D"),
}

SHEET_FILENAMES = {
    1: "PLANO_3D_01_Planta_Baja_Ala_Este_02B_y_Perimetro_34v",
    2: "PLANO_3D_02_Planta_Azotea_y_Cubiertas_34v",
    3: "PLANO_3D_03_Planta_Alta_y_Pisos_2_3_APP_TWR",
    4: "PLANO_3D_04_Implantacion_Vialidad_y_Entorno_SVBC",
    5: "PLANO_3D_05_Alzados_y_Diferencias_vs_Oficial",
}


def _configure_matplotlib() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "axes.edgecolor": C_SLATE,
        "axes.linewidth": 0.9,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })


def _north_vec_local_b(rot_z_deg: float) -> tuple[float, float]:
    """Vector unitario del Norte geográfico real en espacio local-B."""
    rad = math.radians(-rot_z_deg)
    # ENU (0, 1) rotado por -rot_z_deg -> (-sin(rad), cos(rad))
    return (-math.sin(rad), math.cos(rad))


def _create_sheet_frame(
    meta: dict[str, Any],
    code: str,
    title: str,
    subtitle: str,
    scale_text: str,
    north_mode: str = "local_b",
) -> tuple[plt.Figure, Any]:
    """Construye el marco arquitectónico estándar con cintillos de uso interno y cartela."""
    fig = plt.figure(figsize=(SHEET_W_IN, SHEET_H_IN), facecolor="#FFFFFF")

    # Eje invisible de página completa [0..1, 0..1] para marcos, cintillos y cartela
    ax_bg = fig.add_axes([0.0, 0.0, 1.0, 1.0], frameon=False)
    ax_bg.set_xlim(0.0, 1.0)
    ax_bg.set_ylim(0.0, 1.0)
    ax_bg.set_xticks([])
    ax_bg.set_yticks([])

    # Marco exterior doble
    ax_bg.add_patch(Rectangle((0.008, 0.010), 0.984, 0.980, fill=False, ec=C_NAVY, lw=1.6, zorder=1))
    ax_bg.add_patch(Rectangle((0.012, 0.015), 0.976, 0.970, fill=False, ec=C_MUTED, lw=0.6, zorder=1))

    # Cintillo SUPERIOR obligatorio
    ax_bg.add_patch(Rectangle((0.012, 0.946), 0.976, 0.039, fc=C_BANNER_TOP, ec="none", zorder=5))
    ax_bg.text(
        0.50, 0.9655, BANNER_TOP,
        color="#FFFFFF", fontsize=11.0, fontweight="bold",
        ha="center", va="center", zorder=6,
    )

    # Cintillo INFERIOR obligatorio
    ax_bg.add_patch(Rectangle((0.012, 0.015), 0.976, 0.034, fc=C_BANNER_BOT, ec="none", zorder=5))
    ax_bg.text(
        0.50, 0.032, BANNER_BOTTOM,
        color="#FFFFFF", fontsize=10.5, fontweight="bold",
        ha="center", va="center", zorder=6,
    )

    # Columna derecha (cartela + tablas + norte)
    sb_x0, sb_w = 0.772, 0.212
    ax_bg.add_patch(Rectangle((sb_x0, 0.056), sb_w, 0.883, fc=C_BG_PANEL, ec=C_SLATE, lw=0.9, zorder=2))

    # Encabezado de lámina dentro del sidebar
    ax_bg.add_patch(Rectangle((sb_x0, 0.858), sb_w, 0.081, fc=C_NAVY, ec="none", zorder=3))
    ax_bg.add_patch(FancyBboxPatch(
        (sb_x0 + 0.008, 0.896), 0.044, 0.034,
        boxstyle="round,pad=0.002,rounding_size=0.004", fc=C_PERIM_34V, ec="none", zorder=4,
    ))
    ax_bg.text(sb_x0 + 0.030, 0.913, code, color="#FFFFFF", fontsize=11.5, fontweight="bold", ha="center", va="center", zorder=5)
    ax_bg.text(sb_x0 + 0.060, 0.918, "IUAC — NÚCLEO ORIENTE", color="#E2E8F0", fontsize=8.0, fontweight="bold", ha="left", va="center", zorder=4)
    ax_bg.text(sb_x0 + 0.060, 0.900, "SVBC · Barcelona, Anzoátegui", color="#94A3B8", fontsize=6.8, ha="left", va="center", zorder=4)
    ax_bg.text(sb_x0 + 0.008, 0.876, title, color="#FFFFFF", fontsize=8.8, fontweight="bold", ha="left", va="center", zorder=4)
    ax_bg.text(sb_x0 + 0.008, 0.864, subtitle, color="#CBD5E1", fontsize=6.6, ha="left", va="center", zorder=4)

    # Bloque de Norte real (parte inferior del sidebar, encima de cartela técnica)
    rot_z = float(meta["iuac_root"]["rotation_z_deg"])
    az_n = float(meta["iuac_root"].get("north_azimuth_deg", 349.77))
    nc_x, nc_y = sb_x0 + sb_w - 0.038, 0.210
    r_circ = 0.024
    # Compensar relación de aspecto de la hoja para círculo perfecto
    asp = SHEET_W_IN / SHEET_H_IN
    th = np.linspace(0, 2 * math.pi, 64)
    ax_bg.plot(nc_x + (r_circ / asp) * np.cos(th), nc_y + r_circ * np.sin(th), color=C_SLATE, lw=0.9, zorder=4)

    if north_mode == "enu":
        nx_u, ny_u = 0.0, 1.0
        n_caption = "Norte Real (ENU +Y)"
    else:
        nx_u, ny_u = _north_vec_local_b(rot_z)
        n_caption = f"Azimut +X = {az_n:.2f}°"

    tip_x = nc_x + (nx_u * r_circ * 0.82) / asp
    tip_y = nc_y + ny_u * r_circ * 0.82
    base_x = nc_x - (nx_u * r_circ * 0.62) / asp
    base_y = nc_y - ny_u * r_circ * 0.62
    ax_bg.annotate(
        "", xy=(tip_x, tip_y), xytext=(base_x, base_y),
        arrowprops=dict(arrowstyle="-|>", color=C_BANNER_TOP, lw=2.0, mutation_scale=13),
        zorder=5,
    )
    ax_bg.text(
        nc_x + (nx_u * r_circ * 1.18) / asp,
        nc_y + ny_u * r_circ * 1.18,
        "N", fontsize=8.0, fontweight="bold", color=C_BANNER_TOP, ha="center", va="center", zorder=6,
    )
    ax_bg.text(sb_x0 + 0.008, 0.228, "ORIENTACIÓN REAL", fontsize=6.8, fontweight="bold", color=C_NAVY, ha="left", va="center", zorder=4)
    ax_bg.text(sb_x0 + 0.008, 0.212, n_caption, fontsize=6.4, color=C_SLATE, ha="left", va="center", zorder=4)
    ax_bg.text(sb_x0 + 0.008, 0.197, f"Rot. Z en SVBC: {rot_z:+.3f}°", fontsize=6.1, color=C_MUTED, ha="left", va="center", zorder=4)

    # Cartela técnica de trazabilidad (abajo del sidebar, con margen limpio sobre el sello)
    ax_bg.plot([sb_x0, sb_x0 + sb_w], [0.248, 0.248], color=C_SLATE, lw=0.8, zorder=3)
    ax_bg.plot([sb_x0, sb_x0 + sb_w], [0.174, 0.174], color=C_SLATE, lw=0.8, zorder=3)
    gps = meta["iuac_root"]["origin_gps"]
    md5_s = str(meta["source_blend_md5"])
    ext_dt = str(meta.get("extracted_at_utc", ""))[:19].replace("T", " ")
    rows_meta = [
        ("Archivo fuente", str(meta["source_blend_name"])),
        ("Commit Git", str(meta["git_commit"])),
        ("MD5 Maestro", md5_s),
        ("Escala", scale_text),
        ("Origen WGS84", f"{gps['lat']:.6f}°, {gps['lon']:.6f}° ({gps['elev_m']:.1f} m MSL)"),
        ("Extracción UTC", f"{ext_dt} | Blender {meta.get('blender_version', '3.6.23')}"),
    ]
    y_cur = 0.163
    for k, val in rows_meta:
        ax_bg.text(sb_x0 + 0.007, y_cur, f"{k}:", fontsize=5.8, fontweight="bold", color=C_NAVY, ha="left", va="center", zorder=4)
        ax_bg.text(sb_x0 + 0.062, y_cur, val, fontsize=5.55, color=C_SLATE, ha="left", va="center", zorder=4)
        y_cur -= 0.0138

    # Sello rojo compacto dentro de la cartela
    ax_bg.add_patch(Rectangle((sb_x0 + 0.006, 0.059), sb_w - 0.012, 0.016, fc="#FEE2E2", ec=C_BANNER_TOP, lw=0.6, zorder=4))
    ax_bg.text(
        sb_x0 + sb_w * 0.5, 0.067,
        "USO INTERNO — NO OFICIAL",
        fontsize=6.2, fontweight="bold", color=C_BANNER_TOP, ha="center", va="center", zorder=5,
    )

    return fig, ax_bg


def _draw_scale_bar(
    ax: Any,
    x0: float,
    y0: float,
    total_m: float,
    segments: int = 4,
    height_m: float = 0.6,
    fontsize: float = 7.0,
    backdrop: bool = False,
) -> None:
    """Dibuja una barra gráfica métrica real en coordenadas del plano."""
    if backdrop:
        pad_x = total_m * 0.08
        pad_bot = height_m * 2.35
        pad_top = height_m * 3.15
        ax.add_patch(Rectangle(
            (x0 - pad_x, y0 - pad_bot),
            total_m + 2.0 * pad_x,
            height_m + pad_bot + pad_top,
            fc="#FFFFFF", ec="#CBD5E1", lw=0.6, alpha=0.92, zorder=28,
        ))
    step = total_m / float(segments)
    for i in range(segments):
        fc = C_NAVY if i % 2 == 0 else "#FFFFFF"
        ax.add_patch(Rectangle((x0 + i * step, y0), step, height_m, fc=fc, ec=C_NAVY, lw=0.8, zorder=30))
        lbl = f"{int(round(i * step))}" if abs(i * step - round(i * step)) < 1e-6 else f"{i * step:.1f}"
        ax.text(x0 + i * step, y0 - height_m * 0.55, lbl, fontsize=fontsize, color=C_NAVY, ha="center", va="top", zorder=31)
    lbl_end = f"{int(round(total_m))} m" if abs(total_m - round(total_m)) < 1e-6 else f"{total_m:.1f} m"
    ax.text(x0 + total_m, y0 - height_m * 0.55, lbl_end, fontsize=fontsize, fontweight="bold", color=C_NAVY, ha="center", va="top", zorder=31)
    ax.text(x0 + total_m * 0.5, y0 + height_m * 1.40, "ESCALA GRÁFICA (metros)", fontsize=max(4.6, fontsize - 0.5), fontweight="bold", color=C_NAVY, ha="center", va="bottom", zorder=31)


def _draw_segments(ax: Any, segs: list[list[float]], color: str, lw: float, zorder: int = 5, ls: str = "-", alpha: float = 1.0) -> None:
    if not segs:
        return
    arr = [[(s[0], s[1]), (s[2], s[3])] for s in segs]
    lc = LineCollection(arr, colors=color, linewidths=lw, linestyles=ls, alpha=alpha, zorder=zorder, capstyle="round")
    ax.add_collection(lc)


def _draw_polys(ax: Any, polys: list[list[list[float]]], fc: str, ec: str, lw: float = 0.4, alpha: float = 1.0, zorder: int = 3) -> None:
    valid = [np.asarray(p, dtype=float) for p in polys if len(p) >= 3]
    if not valid:
        return
    pc = PolyCollection(valid, facecolors=fc, edgecolors=ec, linewidths=lw, alpha=alpha, zorder=zorder)
    ax.add_collection(pc)


def _draw_dim_line(
    ax: Any,
    p0: tuple[float, float],
    p1: tuple[float, float],
    label: str,
    offset: tuple[float, float] = (0.0, 0.0),
    color: str = C_NAVY,
    fontsize: float = 6.8,
) -> None:
    a = (p0[0] + offset[0], p0[1] + offset[1])
    b = (p1[0] + offset[0], p1[1] + offset[1])
    if offset[0] != 0.0 or offset[1] != 0.0:
        ax.plot([p0[0], a[0]], [p0[1], a[1]], color="#94A3B8", lw=0.55, ls="--", zorder=20)
        ax.plot([p1[0], b[0]], [p1[1], b[1]], color="#94A3B8", lw=0.55, ls="--", zorder=20)
    ax.annotate(
        "", xy=b, xytext=a,
        arrowprops=dict(arrowstyle="<->", color=color, lw=0.85, mutation_scale=8),
        zorder=22,
    )
    mx, my = 0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])
    rot = 90 if abs(p1[1] - p0[1]) > abs(p1[0] - p0[0]) * 1.5 else 0
    ax.text(
        mx, my, label,
        fontsize=fontsize, fontweight="bold", color=color, rotation=rot,
        ha="center", va="center",
        bbox=dict(boxstyle="round,pad=0.14", fc="#FFFFFF", ec="none", alpha=0.88),
        zorder=25,
    )


def _draw_sidebar_table(
    ax_bg: Any,
    x0: float,
    y_top: float,
    width: float,
    heading: str,
    headers: list[str],
    col_fracs: list[float],
    rows: list[list[str]],
    row_h: float = 0.0175,
    fontsize: float = 5.9,
) -> float:
    """Dibuja una tabla limpia dentro del sidebar derecho y retorna la Y final."""
    ax_bg.text(x0, y_top, heading, fontsize=7.0, fontweight="bold", color=C_NAVY, ha="left", va="bottom", zorder=4)
    y = y_top - 0.004
    # Encabezado
    ax_bg.add_patch(Rectangle((x0, y - row_h), width, row_h, fc="#E2E8F0", ec=C_SLATE, lw=0.5, zorder=3))
    cx = x0
    for hdr, frac in zip(headers, col_fracs):
        ax_bg.text(cx + 0.003, y - row_h * 0.5, hdr, fontsize=fontsize, fontweight="bold", color=C_NAVY, ha="left", va="center", zorder=4)
        cx += width * frac
    y -= row_h
    for idx, row in enumerate(rows):
        fc = "#FFFFFF" if idx % 2 == 0 else "#F1F5F9"
        ax_bg.add_patch(Rectangle((x0, y - row_h), width, row_h, fc=fc, ec="#CBD5E1", lw=0.35, zorder=3))
        cx = x0
        for cell, frac in zip(row, col_fracs):
            ax_bg.text(cx + 0.003, y - row_h * 0.5, cell, fontsize=fontsize - 0.2, color=C_SLATE, ha="left", va="center", zorder=4)
            cx += width * frac
        y -= row_h
    return y


def _render_sheet_01(data: dict[str, Any]) -> plt.Figure:
    meta = data["metadata"]
    pb = data["sheet_01_pb"]
    fig, ax_bg = _create_sheet_frame(
        meta, "3D-01",
        "PLANTA BAJA — ALA ESTE 02B",
        "Perímetro calibrado 34v (u0..u11) · Cortes 3D",
        "1:150 (eq. 1:100 en A1) · barra gráfica",
        north_mode="local_b",
    )

    # Eje principal: Ala Este 02B + envolvente 34v completa (local-B)
    ax = fig.add_axes([0.048, 0.095, 0.695, 0.815])
    ax.set_facecolor("#FFFFFF")
    ax.set_xlim(-7.2, 46.2)
    ax.set_ylim(-4.8, 47.8)
    ax.set_aspect("equal", adjustable="box")
    ax.grid(True, color=C_GRID, lw=0.45, ls=":")
    ax.set_xticks(np.arange(-5, 46, 5))
    ax.set_yticks(np.arange(0, 46, 5))
    ax.tick_params(labelsize=7.5, colors=C_SLATE)
    ax.set_xlabel("X local-B (m) — hacia fachada Airside-Norte / azimut 349.77°", fontsize=8.0, color=C_NAVY, labelpad=4)
    ax.set_ylabel("Y local-B (m) — Landside (−Y) → Airside (+Y)", fontsize=8.0, color=C_NAVY, labelpad=4)
    ax.set_title("PLANTA BAJA — ALA ESTE 02B + ENVOLVENTE EXTERIOR 34v (COORDENADAS LOCAL-B, CORTES Z = 1.20 / 2.25 / 2.40 m)", fontsize=9.6, fontweight="bold", color=C_NAVY, pad=8)

    # Sombreado suave de salas medidas
    for rm in pb["rooms_measured"]:
        x0, x1, y0, y1 = rm["bbox_local_b"]
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="#EFF6FF" if "Baño" in rm["name"] else "#F8FAFC", ec="#CBD5E1", lw=0.4, ls=":", zorder=1))

    # Mobiliario y columnas/escaleras
    _draw_segments(ax, pb.get("furniture", []), color=C_FURN, lw=0.45, zorder=3, alpha=0.75)
    _draw_segments(ax, pb.get("stairs_cols", []), color=C_STAIR, lw=1.0, zorder=6)

    # Muros reales extraídos del 3D
    _draw_segments(ax, pb.get("walls", []), color=C_WALL, lw=1.15, zorder=8)

    # Ventanas (azul) y Puertas (amarillo/ámbar) con halo de legibilidad
    _draw_segments(ax, pb.get("windows", []), color=C_WIN_EDGE, lw=2.9, zorder=11)
    _draw_segments(ax, pb.get("windows", []), color=C_WIN_FILL, lw=1.6, zorder=12)
    _draw_segments(ax, pb.get("doors", []), color=C_DOOR_EDGE, lw=3.0, zorder=13)
    _draw_segments(ax, pb.get("doors", []), color=C_DOOR_FILL, lw=1.7, zorder=14)

    # Perímetro calibrado 34v (u0..u11)
    perim = pb["perimeter_34v"]
    pxs = [p["x"] for p in perim]
    pys = [p["y"] for p in perim]
    ax.plot(pxs, pys, color=C_PERIM_34V, lw=2.6, solid_joinstyle="miter", zorder=16, label="Perímetro 34v (u0..u11)")
    # Retorno oeste hacia acceso / Airside para claridad
    ax.plot([20.65, -6.2], [45.60, 45.60], color=C_PERIM_34V, lw=1.4, ls="--", zorder=15)
    ax.plot([30.15, -6.2], [0.00, 0.00], color=C_PERIM_34V, lw=1.2, ls=":", zorder=15)

    # Etiquetas de vértices u0..u11 sin encimar
    u_offsets = {
        "u0": (0.8, -1.0), "u1": (-1.5, -0.9), "u2": (0.9, -0.9), "u3": (0.9, 0.6),
        "u4": (1.0, 0.8), "u5": (-1.5, 0.4), "u6": (0.9, -0.9), "u7": (-1.4, 0.9),
        "u8": (0.9, -0.9), "u9": (0.8, 0.9), "u10": (-1.7, 0.9), "u11": (0.8, 0.6),
    }
    for p in perim:
        ax.scatter([p["x"]], [p["y"]], s=26, c="#FFFFFF", ec=C_PERIM_34V, lw=1.4, zorder=18)
        ox, oy = u_offsets.get(p["id"], (0.7, 0.7))
        ax.text(p["x"] + ox, p["y"] + oy, p["id"], fontsize=6.4, fontweight="bold", color=C_PERIM_34V, ha="center", va="center", zorder=19)

    # Acceso principal (8.60, 0.44)
    mx, my = pb["main_entrance"]
    ax.scatter([mx], [my], s=75, c=C_DOOR_FILL, ec=C_DOOR_EDGE, lw=1.8, marker="^", zorder=22)
    ax.annotate(
        f"ACCESO PRINCIPAL\n({mx:.2f}, {my:.2f}) m",
        xy=(mx, my), xytext=(mx - 2.0, -3.5),
        fontsize=6.6, fontweight="bold", color=C_DOOR_EDGE, ha="center",
        arrowprops=dict(arrowstyle="->", color=C_DOOR_EDGE, lw=1.0),
        bbox=dict(boxstyle="round,pad=0.2", fc="#FEF9C3", ec=C_DOOR_EDGE, lw=0.7),
        zorder=24,
    )

    # Rótulos limpios de ambientes
    label_coords = {
        "PB-01": (7.8, 3.8, "PB-01\nRecepción"),
        "PB-02": (9.2, 10.2, "PB-02\nDirección / Of."),
        "PB-03": (22.6, 3.4, "PB-03\nHotel / Golf / Mike"),
        "PB-04": (29.7, 8.4, "PB-04\nJuliett"),
        "PB-05": (15.1, 20.9, "PB-05\nCoord. Acad."),
        "PB-06": (15.1, 13.2, "PB-06\nFoxtrot"),
        "PB-07": (28.1, 13.4, "PB-07\nBaños + Serv."),
        "PB-08": (27.1, 22.7, "PB-08\nKilo / Lima"),
        "PB-09": (9.8, 32.3, "PB-09\nAUDITORIO\n(Y_esc ≤ 34.75 m)"),
        "PB-10": (22.1, 32.0, "PB-10\nBaño Norte\n6.50×7.30 m"),
    }
    for rm in pb["rooms_measured"]:
        lc = label_coords.get(rm["code"])
        if lc:
            ax.text(
                lc[0], lc[1], lc[2], fontsize=6.0, fontweight="bold", color=C_NAVY,
                ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.15", fc="#FFFFFF", ec="#CBD5E1", lw=0.45, alpha=0.88),
                zorder=17,
            )
    ax.text(
        37.9, 31.5, "Anexo NE 34v\n(env. exterior)",
        fontsize=6.0, fontweight="bold", color=C_PERIM_34V, ha="center", va="center",
        bbox=dict(boxstyle="round,pad=0.16", fc="#FFF7ED", ec=C_PERIM_34V, lw=0.5, alpha=0.9),
        zorder=17,
    )

    # Cotas principales exigidas
    _draw_dim_line(ax, (30.15, 0.00), (42.31, 0.00), "Ext. NE u8-u9: X=42.31 m", offset=(0.0, -1.6), fontsize=6.4)
    _draw_dim_line(ax, (42.31, 27.25), (42.31, 35.78), "8.53 m", offset=(1.9, 0.0), fontsize=6.4)
    _draw_dim_line(ax, (20.65, 35.78), (42.31, 35.78), "Y=35.78 m (BN 35.75..36.05)", offset=(0.0, 2.2), fontsize=6.4)
    _draw_dim_line(ax, (29.15, 19.36), (30.15, 19.36), "+1.00 m", offset=(0.0, -1.2), color=C_PERIM_34V, fontsize=5.8)
    _draw_dim_line(ax, (20.65, 35.78), (20.65, 45.60), "9.82 m", offset=(-1.9, 0.0), fontsize=6.4)

    # Barra gráfica en esquina superior derecha libre
    _draw_scale_bar(ax, 27.5, 42.0, total_m=15.0, segments=3, height_m=0.65, fontsize=6.5, backdrop=True)

    # Leyenda compacta dentro del sidebar
    sb_x0 = 0.779
    sb_w = 0.198
    ax_bg.text(sb_x0, 0.835, "SIMBOLOGÍA PB 3D", fontsize=7.0, fontweight="bold", color=C_NAVY, ha="left", va="bottom", zorder=4)
    leg_items = [
        (C_WALL, "-", "Muros / tabiques (Z=1.20 m)"),
        (C_DOOR_FILL, "-", "Puertas / accesos (amarillo)"),
        (C_WIN_FILL, "-", "Ventanas / ventanales (azul)"),
        (C_PERIM_34V, "-", "Perímetro calibrado 34v (u0..u11)"),
        (C_FURN, "-", "Mobiliario / referencia interior"),
    ]
    ly = 0.818
    for col, ls, txt in leg_items:
        ax_bg.plot([sb_x0, sb_x0 + 0.020], [ly, ly], color=col, lw=3.0, ls=ls, zorder=4)
        ax_bg.text(sb_x0 + 0.025, ly, txt, fontsize=6.1, color=C_SLATE, ha="left", va="center", zorder=4)
        ly -= 0.017

    # Cuadro de áreas útiles medidas (etiquetas limpias sin truncar)
    short_names = {
        "PB-01": "Recepción / Hall",
        "PB-02": "Dirección + Baño Dir.",
        "PB-03": "Aulas Hotel/Golf/Mike",
        "PB-04": "Aula Juliett (SE)",
        "PB-05": "Coord. Académica",
        "PB-06": "Aula Foxtrot",
        "PB-07": "Baños + Servicio",
        "PB-08": "Aulas Kilo / Lima",
        "PB-09": "Auditorio (Y≤34.75)",
        "PB-10": "Baño Norte (6.5×7.3)",
    }
    t_rows = [[r["code"], short_names.get(r["code"], r["name"][:21]), f"{r['area_m2']:.1f} m²"] for r in pb["rooms_measured"]]
    t_rows.append(["TOT.", "Área útil medida ref.", f"{pb['total_measured_useful_area_m2']:.1f} m²"])
    y_after = _draw_sidebar_table(
        ax_bg, sb_x0, 0.715, sb_w,
        "CUADRO DE ÁREAS — PB ALA ESTE 02B",
        ["Cód.", "Ambiente", "Área"],
        [0.16, 0.59, 0.25], t_rows, row_h=0.019, fontsize=5.65,
    )

    # Notas verificadas directamente en 3D
    aud_ym = pb.get("auditorio_y_max_measured_m")
    aud_note = (
        f"• Auditorio Y_max local-B: {aud_ym:.2f} m (Y_esc≈{aud_ym - 0.44:.2f})"
        if isinstance(aud_ym, (int, float))
        else "• Auditorio ref. 02B: Y_esc ≤ 34.75 m"
    )
    notes = [
        f"• Objetos PB 02B activos: {pb.get('pb_02b_object_count', 0)}",
        f"• Anchor 02B local-B: {meta['iuac_root'].get('anchor_pb_02b_local_b')}",
        f"• BBox 34v: X[{pb['bbox_34v_measured']['x_min']}..{pb['bbox_34v_measured']['x_max']}]",
        aud_note,
        "• Extensión Este/pasillos: +1.00 m",
        "• Baño Norte muro N: Y=35.75..36.05 m",
    ]
    ny = y_after - 0.020
    ax_bg.text(sb_x0, ny, "VERIFICACIÓN DIRECTA DEL 3D", fontsize=6.8, fontweight="bold", color=C_NAVY, ha="left", va="bottom", zorder=4)
    ny -= 0.015
    for nt in notes:
        ax_bg.text(sb_x0, ny, nt, fontsize=5.65, color=C_SLATE, ha="left", va="center", zorder=4)
        ny -= 0.015

    return fig


def _render_sheet_02(data: dict[str, Any]) -> plt.Figure:
    meta = data["metadata"]
    az = data["sheet_02_azotea"]
    fig, ax_bg = _create_sheet_frame(
        meta, "3D-02",
        "AZOTEA Y CUBIERTAS 34v",
        "Losas Z=3.89 / 4.20 / 4.45 · Barandal y equipos",
        "1:150 (eq. 1:100 en A1) · barra gráfica",
        north_mode="local_b",
    )

    ax = fig.add_axes([0.048, 0.095, 0.695, 0.815])
    ax.set_facecolor("#FFFFFF")
    ax.set_xlim(-55.0, 46.5)
    ax.set_ylim(-5.0, 50.0)
    ax.set_aspect("equal", adjustable="box")
    ax.grid(True, color=C_GRID, lw=0.45, ls=":")
    ax.set_xticks(np.arange(-50, 46, 10))
    ax.set_yticks(np.arange(0, 50, 5))
    ax.tick_params(labelsize=7.5, colors=C_SLATE)
    ax.set_xlabel("X local-B (m) — Ala Guardia (−X) → Torre (0) → Ala Este 34v (+X)", fontsize=8.0, color=C_NAVY, labelpad=4)
    ax.set_ylabel("Y local-B (m) — Landside (−Y) → Airside (+Y)", fontsize=8.0, color=C_NAVY, labelpad=4)
    ax.set_title("PLANTA DE AZOTEA Y CUBIERTAS — PB_Azotea_Este_Modificada_34v, MURO DIVISORIO, BARANDAL Y EQUIPOS", fontsize=9.8, fontweight="bold", color=C_NAVY, pad=8)

    # Dibujar cubiertas / losas por cota Z
    for slab in az["slabs"]:
        z_top = slab["z_top_m"]
        nm = slab["name"]
        if nm == "PB_Azotea_Este_Modificada_34v":
            fc, ec, alpha, zo = "#DF8A73", "#7C2D12", 0.90, 4
        elif z_top >= 4.40:
            fc, ec, alpha, zo = "#B4533C", "#450A0A", 0.85, 5
        elif z_top >= 4.15:
            fc, ec, alpha, zo = "#E2A38F", "#7C2D12", 0.85, 4
        else:
            fc, ec, alpha, zo = "#F3D3C8", "#9A3412", 0.72, 2
        if slab.get("polys"):
            _draw_polys(ax, slab["polys"], fc=fc, ec=ec, lw=0.55, alpha=alpha, zorder=zo)
        else:
            b = slab["bbox"]
            ax.add_patch(Rectangle((b[0], b[2]), b[1] - b[0], b[3] - b[2], fc=fc, ec=ec, lw=0.55, alpha=alpha, zorder=zo))

    # Alero SE limpio
    eave = az.get("eave_se")
    eave_wall_x = az.get("eave_se_wall_x_max_m", 30.35)
    if eave:
        b = eave["bbox"]
        ax.add_patch(Rectangle((b[0], b[2]), b[1] - b[0], b[3] - b[2], fc="#CBD5E1", ec="#334155", lw=1.1, hatch="///", zorder=8))
        ax.text(0.5 * (b[0] + b[1]), b[2] - 1.5, f"Alero SE (muro X≤{eave_wall_x:.2f} / volado {b[1]:.2f} m)", fontsize=5.6, fontweight="bold", color=C_SLATE, ha="center", va="top", zorder=20)

    # Semimuros / copings / pretil (dibujar polis reales para no cubrir la cubierta terracota)
    for hw in az.get("half_walls", []):
        if hw.get("polys"):
            _draw_polys(ax, hw["polys"], fc="#64748B", ec="#1E293B", lw=0.35, alpha=0.92, zorder=9)
        else:
            b = hw["bbox"]
            if min(b[1] - b[0], b[3] - b[2]) < 1.5:
                ax.add_patch(Rectangle((b[0], b[2]), max(b[1] - b[0], 0.18), max(b[3] - b[2], 0.18), fc="#64748B", ec="#1E293B", lw=0.45, zorder=9))

    # Muro divisorio Airside extendido
    for dw in az.get("dividing_wall", []):
        b = dw["bbox"]
        ax.add_patch(Rectangle((b[0], b[2]), max(b[1] - b[0], 0.25), max(b[3] - b[2], 0.35), fc=C_DIV_WALL, ec="#1E3A8A", lw=0.9, zorder=12))

    # Barandales (líneas + cada poste individual detectado)
    _draw_segments(ax, az.get("barandal_other_segs", []), color="#991B1B", lw=1.0, zorder=13, ls="-", alpha=0.8)
    _draw_segments(ax, az.get("barandal_34v_segs", []), color=C_RAIL, lw=1.35, zorder=14)
    posts = az.get("barandal_posts", [])
    if posts:
        ax.scatter(
            [p["x"] for p in posts], [p["y"] for p in posts],
            s=14, c="#FFFFFF", ec=C_RAIL, lw=0.95, zorder=16,
            label=f"Postes barandal 34v ({len(posts)})",
        )

    # Equipos en azotea (HVAC, tanque, DirecTV, cables, tuberías)
    eq_targets: dict[str, tuple[float, float]] = {}
    for eq in az.get("equipment", []):
        b = eq["bbox"]
        dx_e, dy_e = b[1] - b[0], b[3] - b[2]
        nm_e = eq["name"]
        lbl = eq.get("label", "")
        if "Tuberia" in nm_e or "Tacos" in nm_e:
            if eq.get("polys"):
                _draw_polys(ax, eq["polys"], fc="#475569", ec="#1E293B", lw=0.35, alpha=0.85, zorder=11)
            continue
        if dx_e >= 4.0 or dy_e >= 4.0:
            if eq.get("polys"):
                _draw_polys(ax, eq["polys"], fc="#94A3B8", ec="#334155", lw=0.45, alpha=0.8, zorder=11)
            continue
        if "Tanque" in nm_e:
            fc, ec = "#0F172A", "#000000"
        elif "DirecTV" in nm_e:
            fc, ec = "#0EA5E9", "#0369A1"
        elif "HVAC" in nm_e:
            fc, ec = "#E2E8F0", "#0F172A"
        else:
            fc, ec = "#FDE047", "#854D0E"
        ax.add_patch(Rectangle((b[0], b[2]), max(dx_e, 0.35), max(dy_e, 0.35), fc=fc, ec=ec, lw=0.75, zorder=17))
        if lbl and lbl not in eq_targets:
            eq_targets[lbl] = (eq["center"][0], eq["center"][1])

    # Callouts explícitos sin solapes
    eq_offsets = {
        "Tanque Agua NE": (33.5, 22.8),
        "DirecTV NE": (27.8, 32.0),
        "Caja Cables NE": (22.0, 20.5),
        "DirecTV Patio AC": (4.0, 32.5),
        "HVAC Frontal": (16.5, 1.6),
        "HVAC Paq. 01": (13.6, 36.5),
        "HVAC Paq. 02": (6.2, 35.8),
        "HVAC 01": (16.2, 39.2),
        "HVAC 02": (-28.5, 29.8),
        "HVAC 03": (-43.5, 26.8),
    }
    for lbl, (ex, ey) in eq_targets.items():
        tx, ty = eq_offsets.get(lbl, (ex, ey + 3.2))
        ax.annotate(
            lbl, xy=(ex, ey), xytext=(tx, ty),
            fontsize=5.4, fontweight="bold", color=C_NAVY, ha="center", va="center",
            arrowprops=dict(arrowstyle="->", color=C_SLATE, lw=0.65),
            bbox=dict(boxstyle="round,pad=0.14", fc="#FFFFFF", ec=C_SLATE, lw=0.45, alpha=0.92),
            zorder=24,
        )

    # Etiquetas de zonas de cota Z
    z_labels = [
        (36.0, 14.5, "Cubierta 34v\nZ = 3.89 m", "#7C2D12"),
        (18.0, 9.2, "Plataf. Frontal\nZ = 4.45 m", "#450A0A"),
        (16.0, 25.0, "Canal N-E\nZ = 4.20 m", "#7C2D12"),
        (-16.8, 10.0, "Guardia Central\nZ = 4.45 m", "#450A0A"),
        (-34.0, 4.0, "Guardia Frontal\nZ = 4.45 m", "#450A0A"),
        (-10.0, 38.5, "Airside Norte\nZ = 3.90 m", "#7C2D12"),
    ]
    for lx, ly, ltxt, lcol in z_labels:
        ax.text(lx, ly, ltxt, fontsize=6.2, fontweight="bold", color=lcol, ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.18", fc="#FFFFFF", ec=lcol, lw=0.5, alpha=0.88), zorder=21)

    # Cotas clave exigidas
    dw_x = az.get("dividing_wall_x_max_m", 42.46)
    ax.annotate(
        f"Muro divisorio Airside → X={dw_x:.2f} m",
        xy=(dw_x, 28.55), xytext=(dw_x - 11.0, 43.2),
        fontsize=6.2, fontweight="bold", color=C_DIV_WALL, ha="center",
        arrowprops=dict(arrowstyle="->", color=C_DIV_WALL, lw=1.0),
        bbox=dict(boxstyle="round,pad=0.18", fc="#DBEAFE", ec=C_DIV_WALL, lw=0.6), zorder=25,
    )
    _draw_dim_line(ax, (20.65, 35.78), (42.31, 35.78), "21.66 m", offset=(0.0, 2.3), fontsize=6.3)
    _draw_dim_line(ax, (42.31, 27.25), (42.31, 35.78), "8.53 m", offset=(2.0, 0.0), fontsize=6.3)

    _draw_scale_bar(ax, -51.0, 43.5, total_m=20.0, segments=4, height_m=0.85, fontsize=6.5, backdrop=True)

    # Sidebar: tablas de cubiertas clave (priorizar Z=3.89, 4.20 y 4.45 m)
    sb_x0, sb_w = 0.779, 0.198
    prio_names = [
        "PB_Azotea_Este_Modificada_34v",
        "PB_Losa_Cubierta_Desnivel_Frontal",
        "PB_Azotea_Canal_Norte_Este",
        "PB_Azotea_Airside_Norte",
        "PB_Azotea_Bahia_Oeste_Media",
        "PB_Azotea_Guardia_Central_Alta",
        "PB_Azotea_Guardia_Frontal_Sur",
        "PB_Azotea_Airside_SW_E",
        "PB_Azotea_Airside_SW_W",
        "PB_Azotea_Este_Baja_y_EsquinaDer",
    ]
    slab_map = {s["name"]: s for s in az["slabs"]}
    ordered_slabs = [slab_map[n] for n in prio_names if n in slab_map]
    if len(ordered_slabs) < 10:
        for s in az["slabs"]:
            if s["name"] not in prio_names and len(ordered_slabs) < 10:
                ordered_slabs.append(s)

    slab_rows = []
    for s in ordered_slabs:
        short_nm = s["name"].replace("PB_Azotea_", "").replace("PB_Losa_Cubierta_", "Losa_")[:21]
        slab_rows.append([short_nm, f"{s['z_top_m']:.2f} m", f"{s['area_m2']:.0f} m²"])
    y_after = _draw_sidebar_table(
        ax_bg, sb_x0, 0.822, sb_w,
        "CUBIERTAS Y COTAS Z MEDIDAS",
        ["Elemento", "Z sup", "Área"],
        [0.54, 0.22, 0.24], slab_rows, row_h=0.0185, fontsize=5.65,
    )

    # Resumen barandal / muro divisorio / equipos
    y_cur = y_after - 0.024
    ax_bg.text(sb_x0, y_cur, "VERIFICACIÓN DE DETALLES 34v", fontsize=6.9, fontweight="bold", color=C_NAVY, ha="left", va="bottom", zorder=4)
    y_cur -= 0.016
    det_lines = [
        f"• Barandal 34v postes detectados: {az.get('barandal_posts_count', 0)}",
        f"• Muro divisorio X_max: {dw_x:.3f} m",
        f"• Alero SE: muro X≤{eave_wall_x:.2f} m (volado {az.get('eave_se_x_max_m', 'N/D')} m)",
        f"• Semimuros / copings: {len(az.get('half_walls', []))} piezas",
        f"• Equipos azotea medidos: {len(az.get('equipment', []))}",
    ]
    for dl in det_lines:
        ax_bg.text(sb_x0, y_cur, dl, fontsize=5.65, color=C_SLATE, ha="left", va="center", zorder=4)
        y_cur -= 0.016

    # Simbología compacta
    y_cur -= 0.012
    ax_bg.text(sb_x0, y_cur, "SIMBOLOGÍA AZOTEA", fontsize=6.9, fontweight="bold", color=C_NAVY, ha="left", va="bottom", zorder=4)
    y_cur -= 0.015
    for fc, ec, lbl in (
        ("#DF8A73", "#7C2D12", "Cubierta Este 34v (Z=3.89 m)"),
        ("#B4533C", "#450A0A", "Plataforma frontal / Guardia (4.45 m)"),
        ("#E2A38F", "#7C2D12", "Canal N-E (Z=4.20 m)"),
        (C_DIV_WALL, "#1E3A8A", "Muro divisorio Airside"),
        (C_RAIL, C_RAIL, "Barandal metálico + postes"),
    ):
        ax_bg.add_patch(Rectangle((sb_x0, y_cur - 0.005), 0.018, 0.010, fc=fc, ec=ec, lw=0.6, zorder=4))
        ax_bg.text(sb_x0 + 0.024, y_cur, lbl, fontsize=5.9, color=C_SLATE, ha="left", va="center", zorder=4)
        y_cur -= 0.016

    return fig


def _render_sheet_03(data: dict[str, Any]) -> plt.Figure:
    meta = data["metadata"]
    up = data["sheet_03_pisos_superiores"]
    pa = up["planta_alta"]
    p2 = up["piso2_app"]
    p3 = up["piso3_twr"]

    fig, ax_bg = _create_sheet_frame(
        meta, "3D-03",
        "PA · PISO 2 APP · PISO 3 TWR",
        "Multi-panel derivado del modelo 3D",
        "PA ~1:180 · P2/P3 ~1:65 · barras",
        north_mode="local_b",
    )

    # Panel A (izquierda / arriba grande): Planta Alta M1_PA_Planta_Alta_Integrada
    ax_pa = fig.add_axes([0.045, 0.105, 0.420, 0.790])
    ax_pa.set_facecolor("#FFFFFF")
    b = pa["bbox"]
    ax_pa.set_xlim(b[0] - 2.0, b[1] + 2.5)
    ax_pa.set_ylim(b[2] - 2.5, b[3] + 2.5)
    ax_pa.set_aspect("equal", adjustable="box")
    ax_pa.grid(True, color=C_GRID, lw=0.45, ls=":")
    ax_pa.tick_params(labelsize=7.0, colors=C_SLATE)
    ax_pa.set_xlabel("X local-B (m)", fontsize=7.5, color=C_NAVY)
    ax_pa.set_ylabel("Y local-B (m)", fontsize=7.5, color=C_NAVY)
    ax_pa.set_title(f"A. PLANTA ALTA — M1_PA_Planta_Alta_Integrada (Z piso={pa['z_floor_m']:.2f} m, corte Z={pa['z_cut_m']:.2f} m)", fontsize=8.4, fontweight="bold", color=C_NAVY, pad=6)

    _draw_segments(ax_pa, pa.get("furniture", []), color=C_FURN, lw=0.45, zorder=3)
    _draw_segments(ax_pa, pa.get("stairs_cols", []), color=C_STAIR, lw=0.95, zorder=5)
    _draw_segments(ax_pa, pa.get("walls", []), color=C_WALL, lw=1.2, zorder=7)
    _draw_segments(ax_pa, pa.get("windows", []), color=C_WIN_EDGE, lw=2.6, zorder=10)
    _draw_segments(ax_pa, pa.get("windows", []), color=C_WIN_FILL, lw=1.4, zorder=11)
    _draw_segments(ax_pa, pa.get("doors", []), color=C_DOOR_EDGE, lw=2.6, zorder=12)
    _draw_segments(ax_pa, pa.get("doors", []), color=C_DOOR_FILL, lw=1.4, zorder=13)
    _draw_scale_bar(ax_pa, b[0], b[2] - 1.4, total_m=10.0, segments=2, height_m=0.55, fontsize=6.2)

    pa_labels = [
        (-17.1, 0.4, "Aula Alfa"),
        (-10.5, 0.4, "Aula Bravo"),
        (-22.1, 1.5, "Baño"),
        (1.0, 6.8, "Aula Charlie"),
        (-10.0, 28.0, "Aula Eco"),
        (1.8, 21.5, "Aula Delta"),
        (-9.0, 15.0, "Pasillo Principal"),
    ]
    for lx, ly, lt in pa_labels:
        if b[0] <= lx <= b[1] and b[2] <= ly <= b[3]:
            ax_pa.text(lx, ly, lt, fontsize=5.8, fontweight="bold", color=C_NAVY, ha="center", va="center",
                       bbox=dict(boxstyle="round,pad=0.14", fc="#FFFFFF", ec="#CBD5E1", lw=0.45, alpha=0.88), zorder=18)

    # Panel B (derecha arriba): Piso 2 APP
    ax_p2 = fig.add_axes([0.495, 0.525, 0.250, 0.370])
    ax_p2.set_facecolor("#FFFFFF")
    ax_p2.set_xlim(-7.2, 1.4)
    ax_p2.set_ylim(25.2, 34.8)
    ax_p2.set_aspect("equal", adjustable="box")
    ax_p2.grid(True, color=C_GRID, lw=0.45, ls=":")
    ax_p2.tick_params(labelsize=6.8, colors=C_SLATE)
    ax_p2.set_title(f"B. PISO 2 — SALA APP (Z={p2['z_floor_m']:.2f}..{p2['z_ceiling_m']:.2f} m)", fontsize=8.0, fontweight="bold", color=C_NAVY, pad=5)
    _draw_segments(ax_p2, p2.get("furniture", []), color=C_FURN, lw=0.55, zorder=3)
    _draw_segments(ax_p2, p2.get("stairs_cols", []), color=C_STAIR, lw=1.0, zorder=5)
    _draw_segments(ax_p2, p2.get("walls", []), color=C_WALL, lw=1.35, zorder=7)
    _draw_segments(ax_p2, p2.get("windows", []), color=C_WIN_EDGE, lw=2.8, zorder=10)
    _draw_segments(ax_p2, p2.get("windows", []), color=C_WIN_FILL, lw=1.5, zorder=11)
    _draw_segments(ax_p2, p2.get("doors", []), color=C_DOOR_EDGE, lw=2.8, zorder=12)
    _draw_segments(ax_p2, p2.get("doors", []), color=C_DOOR_FILL, lw=1.5, zorder=13)
    ax_p2.text(-3.0, 30.2, "SALA APP\nSimulador Radar", fontsize=6.1, fontweight="bold", color=C_NAVY, ha="center", va="center",
               bbox=dict(boxstyle="round,pad=0.14", fc="#FFFFFF", ec="#CBD5E1", lw=0.4, alpha=0.86), zorder=18)
    _draw_scale_bar(ax_p2, -6.6, 25.8, total_m=2.0, segments=2, height_m=0.22, fontsize=5.8, backdrop=True)

    # Panel C (derecha abajo): Piso 3 TWR
    ax_p3 = fig.add_axes([0.495, 0.105, 0.250, 0.355])
    ax_p3.set_facecolor("#FFFFFF")
    ax_p3.set_xlim(-6.5, 0.4)
    ax_p3.set_ylim(27.0, 33.8)
    ax_p3.set_aspect("equal", adjustable="box")
    ax_p3.grid(True, color=C_GRID, lw=0.45, ls=":")
    ax_p3.tick_params(labelsize=6.8, colors=C_SLATE)
    ax_p3.set_title(f"C. PISO 3 — CABINA TWR (Z={p3['z_floor_m']:.2f}..{p3['z_ceiling_m']:.2f} m)", fontsize=8.0, fontweight="bold", color=C_NAVY, pad=5)
    _draw_segments(ax_p3, p3.get("furniture", []), color=C_FURN, lw=0.55, zorder=3)
    _draw_segments(ax_p3, p3.get("stairs_cols", []), color=C_STAIR, lw=1.0, zorder=5)
    _draw_segments(ax_p3, p3.get("walls", []), color=C_WALL, lw=1.35, zorder=7)
    _draw_segments(ax_p3, p3.get("windows", []), color=C_WIN_EDGE, lw=2.8, zorder=10)
    _draw_segments(ax_p3, p3.get("windows", []), color=C_WIN_FILL, lw=1.5, zorder=11)
    _draw_segments(ax_p3, p3.get("doors", []), color=C_DOOR_EDGE, lw=2.8, zorder=12)
    _draw_segments(ax_p3, p3.get("doors", []), color=C_DOOR_FILL, lw=1.5, zorder=13)
    ax_p3.text(-3.08, 30.35, "CABINA TWR\n360°", fontsize=6.1, fontweight="bold", color=C_NAVY, ha="center", va="center",
               bbox=dict(boxstyle="round,pad=0.14", fc="#FFFFFF", ec="#CBD5E1", lw=0.4, alpha=0.86), zorder=18)
    _draw_scale_bar(ax_p3, -6.0, 27.45, total_m=2.0, segments=2, height_m=0.20, fontsize=5.8)

    # Sidebar: cuadro maestro de cotas Z
    sb_x0, sb_w = 0.779, 0.198
    lvl_short = {
        "Piso 3 (Cabina TWR)": "Piso 3 (TWR)",
        "Piso 2 (Sala APP)": "Piso 2 (APP)",
        "PB (Ala Este 02B)": "PB (Este 02B)",
        "Azotea Este 34v": "Azotea 34v",
        "Planta Alta (PA)": "Planta Alta (PA)",
    }
    lvl_rows = [
        [lvl_short.get(lv["level"], lv["level"][:18]), f"{lv['z_floor_m']:.2f}", f"{lv['z_top_m']:.2f}"]
        for lv in up["levels_summary"]
    ]
    y_after = _draw_sidebar_table(
        ax_bg, sb_x0, 0.822, sb_w,
        "CUADRO DE NIVELES Y COTAS Z (m)",
        ["Nivel", "Z piso", "Z sup"],
        [0.58, 0.21, 0.21], lvl_rows, row_h=0.022, fontsize=5.8,
    )

    # Diagrama vertical esquemático de elevaciones Z
    ax_sec = fig.add_axes([sb_x0 + 0.010, 0.275, sb_w - 0.020, 0.265])
    ax_sec.set_facecolor("#FFFFFF")
    ax_sec.set_xlim(0.0, 10.0)
    ax_sec.set_ylim(-0.5, 19.0)
    ax_sec.set_xticks([])
    ax_sec.set_yticks([0.0, 3.89, 4.61, 8.06, 13.18, 16.55])
    ax_sec.tick_params(labelsize=5.8, colors=C_NAVY)
    ax_sec.set_title("ESQUEMA DE ALTURAS Z (m)", fontsize=6.6, fontweight="bold", color=C_NAVY, pad=4)
    ax_sec.add_patch(Rectangle((0.8, 0.0), 8.2, 3.89, fc="#E2E8F0", ec=C_SLATE, lw=0.8))
    ax_sec.text(4.9, 1.95, "PB (Ala Este 02B)", fontsize=5.8, ha="center", va="center", color=C_NAVY)
    ax_sec.add_patch(Rectangle((1.2, 4.61), 6.0, 3.45, fc="#DBEAFE", ec="#1D4ED8", lw=0.8))
    ax_sec.text(4.2, 6.33, "Planta Alta (PA)", fontsize=5.8, ha="center", va="center", color=C_NAVY)
    ax_sec.add_patch(Rectangle((2.5, 8.06), 3.6, 3.30, fc="#FEF3C7", ec="#B45309", lw=0.8))
    ax_sec.text(4.3, 9.71, "Piso 2 — APP", fontsize=5.6, ha="center", va="center", color=C_NAVY)
    ax_sec.add_patch(Rectangle((2.8, 13.18), 3.0, 3.37, fc="#DCFCE7", ec="#15803D", lw=0.8))
    ax_sec.text(4.3, 14.86, "Piso 3 — TWR", fontsize=5.6, ha="center", va="center", color=C_NAVY)
    ax_sec.plot([4.3, 4.3], [16.55, 18.2], color=C_RAIL, lw=1.3)

    area_rows = [
        ["PA envolvente", f"{pa.get('envelope_area_m2', 0):.1f} m²"],
        ["Sala APP P2", f"{p2.get('app_room_area_m2', 0):.1f} m²"],
        ["Cabina TWR P3", f"{p3.get('twr_cabin_area_m2', 0):.1f} m²"],
    ]
    _draw_sidebar_table(
        ax_bg, sb_x0, y_after - 0.022, sb_w,
        "SUPERFICIES DE REFERENCIA",
        ["Sector", "Área"], [0.64, 0.36], area_rows, row_h=0.019, fontsize=5.8,
    )

    return fig


def _render_sheet_04(data: dict[str, Any]) -> plt.Figure:
    meta = data["metadata"]
    sv = data["sheet_04_svbc"]
    fig, ax_bg = _create_sheet_frame(
        meta, "3D-04",
        "IMPLANTACIÓN SVBC Y VIALIDAD",
        "WGS84 ENU · Red certificada 8/8 PASS",
        "Zoom 1:2500 · General SVBC (barras)",
        north_mode="enu",
    )

    def _draw_svbc_layers(ax: Any, detail: bool = True) -> None:
        # Pistas, rodajes y plataformas
        for item in sv.get("runways_taxiways", []):
            nm = item.get("name", "")
            if "Pistas" in nm:
                fc, ec, zo = "#475569", "#0F172A", 2
            elif "Rodaje" in nm:
                fc, ec, zo = "#94A3B8", "#475569", 1
            else:
                fc, ec, zo = "#E2E8F0", "#94A3B8", 0
            _draw_polys(ax, item.get("polys", []), fc=fc, ec=ec, lw=0.45 if detail else 0.25, alpha=0.92, zorder=zo)

        # Vialidad certificada B1, B2, B3
        for item in sv.get("roads_b1", []):
            _draw_polys(ax, item.get("polys", []), fc="#1E293B", ec="#0F172A", lw=0.35, zorder=5)
        for item in sv.get("roads_b2", []):
            _draw_polys(ax, item.get("polys", []), fc="#0284C7", ec="#075985", lw=0.35, zorder=6)
        for item in sv.get("roads_b3", []):
            _draw_polys(ax, item.get("polys", []), fc="#7C3AED", ec="#4C1D95", lw=0.35, zorder=6)
        for item in sv.get("medians_curbs", []):
            _draw_polys(ax, item.get("polys", []), fc="#86EFAC", ec="#15803D", lw=0.3, zorder=7)
        for item in sv.get("parking", []):
            _draw_polys(ax, item.get("polys", []), fc="#CBD5E1", ec="#64748B", lw=0.25, alpha=0.85, zorder=4)

        # Edificios
        for bld in sv.get("buildings", []):
            nm = bld.get("name", "")
            if "Deportiva" in nm:
                fc, ec = "#22C55E", "#14532D"
            elif "Comedor" in nm:
                fc, ec = "#F59E0B", "#92400E"
            else:
                fc, ec = "#94A3B8", "#1E293B"
            _draw_polys(ax, bld.get("polys", []), fc=fc, ec=ec, lw=0.6, alpha=0.88, zorder=8)

        # Edificio IUAC destacado en rojo/naranja
        fp = sv.get("iuac_footprint_enu", [])
        if fp:
            ax.add_patch(Polygon(fp, closed=True, fc="#FB923C", ec="#9A3412", lw=1.4, zorder=12))

    # Panel principal (zoom campus IUAC + vialidad B1/B2/B3 + Terminal + Hangares + Deportiva)
    ax_z = fig.add_axes([0.048, 0.095, 0.455, 0.815])
    ax_z.set_facecolor("#F1F5F9")
    ax_z.set_xlim(-145.0, 745.0)
    ax_z.set_ylim(-640.0, 760.0)
    ax_z.set_aspect("equal", adjustable="box")
    ax_z.grid(True, color="#CBD5E1", lw=0.45, ls=":")
    ax_z.tick_params(labelsize=7.0, colors=C_SLATE)
    ax_z.set_xlabel("Este ENU (m) desde 10.107926°N, -64.685611°W", fontsize=7.6, color=C_NAVY)
    ax_z.set_ylabel("Norte ENU (m)", fontsize=7.6, color=C_NAVY)
    ax_z.set_title("DETALLE OPERACIONAL — IUAC, TERMINAL, HANGARES, M3 Y RED VIAL 8/8 PASS", fontsize=8.8, fontweight="bold", color=C_NAVY, pad=6)
    _draw_svbc_layers(ax_z, detail=True)

    # Flota V01..V14
    fleet = sv.get("fleet_v01_v14", [])
    if fleet:
        ax_z.scatter([v["x"] for v in fleet], [v["y"] for v in fleet], s=26, c="#FACC15", ec="#713F12", lw=0.8, zorder=15)

    # Etiquetas principales
    lbls_z = [
        (-47.1, 16.4, "IUAC\n(-47.1, 16.4)\n+100.217°", "#9A3412", (-82.0, -95.0)),
        (335.0, -430.0, "Terminal Comercial\nSVBC", C_NAVY, (530.0, -430.0)),
        (112.0, 244.0, "Hangares Norte\n(HANAGARES_1)", C_NAVY, (35.0, 440.0)),
        (106.0, -268.0, "HANAGARES_2", C_NAVY, (55.0, -440.0)),
        (198.0, -230.0, "SENIAT", C_NAVY, (170.0, -110.0)),
        (274.0, 310.0, "Zona Deportiva\n+ Comedor (M3)", "#14532D", (510.0, 240.0)),
        (580.0, -80.0, "B3 SEG-09C\nGalpones Este", "#4C1D95", (560.0, 120.0)),
    ]
    for tx, ty, text, col, (ox, oy) in lbls_z:
        ax_z.annotate(
            text, xy=(tx, ty), xytext=(ox, oy),
            fontsize=5.8, fontweight="bold", color=col, ha="center", va="center",
            arrowprops=dict(arrowstyle="->", color=col, lw=0.75),
            bbox=dict(boxstyle="round,pad=0.16", fc="#FFFFFF", ec=col, lw=0.5, alpha=0.92),
            zorder=20,
        )
    _draw_scale_bar(ax_z, 470.0, -595.0, total_m=200.0, segments=4, height_m=18.0, fontsize=6.0, backdrop=True)

    # Panel derecho: vista general aeropuerto completo SVBC (pistas 15/33 y 02/20)
    ax_ov = fig.add_axes([0.525, 0.355, 0.222, 0.555])
    ax_ov.set_facecolor("#F1F5F9")
    ax_ov.set_xlim(-1850.0, 820.0)
    ax_ov.set_ylim(-1850.0, 1750.0)
    ax_ov.set_aspect("equal", adjustable="box")
    ax_ov.grid(True, color="#CBD5E1", lw=0.4, ls=":")
    ax_ov.tick_params(labelsize=6.2, colors=C_SLATE)
    ax_ov.set_title("GENERAL SVBC (PISTAS 15/33 Y 02/20)", fontsize=7.6, fontweight="bold", color=C_NAVY, pad=5)
    _draw_svbc_layers(ax_ov, detail=False)
    # Rectángulo del área de zoom
    ax_ov.add_patch(Rectangle((-145.0, -640.0), 890.0, 1400.0, fill=False, ec=C_BANNER_TOP, lw=1.2, ls="--", zorder=18))
    ax_ov.text(-900.0, 300.0, "Pistas\n15/33 · 02/20", fontsize=6.4, fontweight="bold", color="#FFFFFF", ha="center", va="center",
               bbox=dict(boxstyle="round,pad=0.18", fc="#334155", ec="none", alpha=0.8), zorder=20)
    _draw_scale_bar(ax_ov, -1720.0, -1720.0, total_m=800.0, segments=4, height_m=65.0, fontsize=5.6, backdrop=True)

    # Simbología compacta debajo de la vista general
    ax_leg = fig.add_axes([0.525, 0.095, 0.222, 0.225])
    ax_leg.set_xlim(0.0, 1.0)
    ax_leg.set_ylim(0.0, 1.0)
    ax_leg.set_xticks([])
    ax_leg.set_yticks([])
    ax_leg.set_facecolor("#F8FAFC")
    ax_leg.text(0.04, 0.91, "LEYENDA IMPLANTACIÓN SVBC", fontsize=6.8, fontweight="bold", color=C_NAVY, va="center")
    litems = [
        ("#FB923C", "#9A3412", "Edificio IUAC (INT_FINAL_Root)"),
        ("#475569", "#0F172A", "Pistas 15/33 y 02/20"),
        ("#1E293B", "#0F172A", "Vialidad B1 WGS84 (Av. Aeropuerto)"),
        ("#0284C7", "#075985", "Accesos B2 (Terminal / Hangares O.)"),
        ("#7C3AED", "#4C1D95", "Vías B3 SEG-09C (Loop / SENIAT / Este)"),
        ("#22C55E", "#14532D", "Zona Deportiva M3"),
        ("#F59E0B", "#92400E", "Comedor M3"),
        ("#FACC15", "#713F12", f"Flota vehicular ({len(fleet)} uds.)"),
    ]
    ly = 0.78
    for fc, ec, txt in litems:
        ax_leg.add_patch(Rectangle((0.05, ly - 0.032), 0.09, 0.064, fc=fc, ec=ec, lw=0.6))
        ax_leg.text(0.17, ly, txt, fontsize=5.8, color=C_SLATE, va="center")
        ly -= 0.102

    # Sidebar: conteo e hitos
    sb_x0, sb_w = 0.779, 0.198
    rt = meta["iuac_root"]
    rows_sv = [
        ["IUAC Root X,Y", f"({rt['location_svbc_m'][0]:.2f}, {rt['location_svbc_m'][1]:.2f})"],
        ["Cota Z Root", f"+{rt['location_svbc_m'][2]:.3f} m"],
        ["Rotación Z", f"{rt['rotation_z_deg']:+.3f}°"],
        ["Capas B1", f"{len(sv.get('roads_b1', []))} mallas"],
        ["Capas B2", f"{len(sv.get('roads_b2', []))} mallas"],
        ["Capas B3 SEG-09C", f"{len(sv.get('roads_b3', []))} mallas"],
        ["Estacionamiento", f"{len(sv.get('parking', []))} mallas"],
        ["Edificios ctx.", f"{len(sv.get('buildings', []))} elem."],
        ["Flota V01..V14", f"{len(fleet)} vehículos"],
    ]
    y_after = _draw_sidebar_table(
        ax_bg, sb_x0, 0.822, sb_w,
        "RESUMEN GEOMÉTRICO ENU",
        ["Parámetro", "Valor 3D"], [0.52, 0.48], rows_sv, row_h=0.021, fontsize=5.8,
    )

    ny = y_after - 0.026
    ax_bg.text(sb_x0, ny, "CERTIFICACIÓN VIAL INTEGRADA", fontsize=6.8, fontweight="bold", color=C_NAVY, ha="left", va="bottom", zorder=4)
    ny -= 0.017
    for ln in (
        "• Gate Vialidad SVBC: 8/8 PASS",
        "• Error medio OSM: < 1.0 m",
        "• 0 colisiones edificio/airside",
        "• 0 normales -Z / Z-fighting",
        "• Pistas 15/33 y 02/20 intactas",
        "• Frente vehículos V01..14 = -Y",
    ):
        ax_bg.text(sb_x0, ny, ln, fontsize=5.9, color=C_SLATE, ha="left", va="center", zorder=4)
        ny -= 0.017

    return fig


def _render_sheet_05(data: dict[str, Any]) -> plt.Figure:
    meta = data["metadata"]
    el = data["sheet_05_alzados"]
    views = el["views"]
    z_refs = el.get("z_reference_lines_m", [])

    fig, ax_bg = _create_sheet_frame(
        meta, "3D-05",
        "ALZADOS Y DIFERENCIAS",
        "4 fachadas ortográficas 3D vs. oficial",
        "Alzados proporcionales · barras (m)",
        north_mode="local_b",
    )

    view_specs = [
        ("sur", "ALZADO SUR — FACHADA LANDSIDE (mira +Y)", [0.045, 0.562, 0.345, 0.318]),
        ("norte", "ALZADO NORTE — FACHADA AIRSIDE (mira −Y)", [0.408, 0.562, 0.340, 0.318]),
        ("este", "ALZADO ESTE — PERÍMETRO MODIFICADO 34v (mira −X)", [0.045, 0.268, 0.345, 0.236]),
        ("oeste", "ALZADO OESTE — ALA GUARDIA (mira +X)", [0.408, 0.268, 0.340, 0.236]),
    ]
    for vname, vtitle, rect in view_specs:
        ax = fig.add_axes(rect)
        ax.set_facecolor("#F8FAFC")
        vd = views[vname]
        u0, u1 = vd["u_range"]
        v0, v1 = vd["v_range"]
        pad_u = max(2.0, (u1 - u0) * 0.04)
        ax.set_xlim(u0 - pad_u, u1 + pad_u)
        ax.set_ylim(-0.6, max(v1 + 2.4, 22.4))
        ax.set_aspect("auto")
        ax.grid(True, color="#E2E8F0", lw=0.4, ls=":")
        ax.tick_params(labelsize=6.5, colors=C_SLATE)
        ax.set_title(vtitle, fontsize=7.6, fontweight="bold", color=C_NAVY, pad=4)

        # Líneas de cota Z de referencia (separar +3.89 abajo y +4.45 arriba para 0 solape)
        for zr in z_refs:
            zv = float(zr["z"])
            ax.axhline(zv, color="#94A3B8", lw=0.45, ls="--", zorder=1)
            if abs(zv - 3.89) < 0.05:
                y_txt, va_txt = zv - 0.12, "top"
            elif abs(zv - 4.45) < 0.05:
                y_txt, va_txt = zv + 0.14, "bottom"
            else:
                y_txt, va_txt = zv + 0.15, "bottom"
            ax.text(u1 + pad_u * 0.85, y_txt, zr["label"], fontsize=4.8, color=C_MUTED, ha="right", va=va_txt, zorder=15)

        # Agrupar polígonos por orden de profundidad exacto (painter's algorithm)
        polys = vd.get("polys", [])
        if polys:
            verts = [np.asarray(item["p"], dtype=float) for item in polys if len(item["p"]) >= 3]
            fcs = [ROLE_COLORS.get(item["r"], ROLE_COLORS["concrete_gray"])[0] for item in polys if len(item["p"]) >= 3]
            ecs = [ROLE_COLORS.get(item["r"], ROLE_COLORS["concrete_gray"])[1] for item in polys if len(item["p"]) >= 3]
            pc = PolyCollection(verts, facecolors=fcs, edgecolors=ecs, linewidths=0.22, zorder=5)
            ax.add_collection(pc)

        ax.axhline(0.0, color=C_NAVY, lw=1.0, zorder=10)
        _draw_scale_bar(ax, u0 + pad_u * 0.2, 19.6, total_m=20.0 if (u1 - u0) > 65 else 10.0, segments=2, height_m=0.55, fontsize=5.2, backdrop=True)

    # Tabla inferior ancha: Diferencias clave respecto a planos oficiales
    ax_tbl = fig.add_axes([0.045, 0.056, 0.703, 0.174])
    ax_tbl.set_xlim(0.0, 1.0)
    ax_tbl.set_ylim(0.0, 1.0)
    ax_tbl.set_xticks([])
    ax_tbl.set_yticks([])
    ax_tbl.set_facecolor("#FFFFFF")
    ax_tbl.text(0.008, 0.93, "DIFERENCIAS CLAVE RESPECTO A LOS PLANOS OFICIALES ENTREGADOS A AUTORIDADES", fontsize=7.5, fontweight="bold", color=C_BANNER_TOP, va="center")
    diffs = el.get("differences_vs_official", [])
    hdrs = ["Elemento", "Plano Oficial Entregado", "Modelo 3D Actual (f5f1b32)", "Motivo Técnico"]
    fracs = [0.16, 0.26, 0.35, 0.23]
    y_top = 0.855
    rh_hdr = 0.105
    rh = 0.146
    ax_tbl.add_patch(Rectangle((0.0, y_top - rh_hdr), 1.0, rh_hdr, fc="#E2E8F0", ec=C_SLATE, lw=0.6))
    cx = 0.0
    for h, f in zip(hdrs, fracs):
        ax_tbl.text(cx + 0.006, y_top - rh_hdr * 0.5, h, fontsize=5.9, fontweight="bold", color=C_NAVY, va="center")
        cx += f
    y = y_top - rh_hdr
    for idx, d in enumerate(diffs[:5]):
        fc = "#FFFFFF" if idx % 2 == 0 else "#F8FAFC"
        ax_tbl.add_patch(Rectangle((0.0, y - rh), 1.0, rh, fc=fc, ec="#CBD5E1", lw=0.4))
        vals = [d["elemento"], d["plano_oficial"], d["modelo_3d_f5f1b32"], d["motivo"]]
        cx = 0.0
        for val, f in zip(vals, fracs):
            wrapped = _wrap_text(str(val), max_chars=int(f * 155), max_lines=3)
            ax_tbl.text(cx + 0.005, y - rh * 0.5, wrapped, fontsize=4.95, color=C_SLATE, va="center", linespacing=1.18)
            cx += f
        y -= rh

    # Sidebar: paleta de materiales + resumen de caras proyectadas
    sb_x0, sb_w = 0.779, 0.198
    ax_bg.text(sb_x0, 0.822, "MATERIALES / ROLES EN ALZADOS", fontsize=6.9, fontweight="bold", color=C_NAVY, ha="left", va="bottom", zorder=4)
    ly = 0.800
    for rkey, lbl in (
        ("wall_blue", "Estuco azul aviación"),
        ("wall_white", "Entrecalles / muros blancos"),
        ("wall_yellow", "Muro amarillo acceso"),
        ("glass", "Vidrio / ventanales / TWR"),
        ("roof_terracotta", "Membrana azotea terracota"),
        ("railing", "Barandal rojo / carpintería"),
        ("door_amber", "Puertas / accesos"),
        ("metal_dark", "Marcos / aluminio / antenas"),
        ("concrete_gray", "Concreto / zócalos / otros"),
    ):
        fc, ec = ROLE_COLORS[rkey]
        ax_bg.add_patch(Rectangle((sb_x0, ly - 0.005), 0.018, 0.011, fc=fc, ec=ec, lw=0.6, zorder=4))
        ax_bg.text(sb_x0 + 0.024, ly, lbl, fontsize=5.9, color=C_SLATE, ha="left", va="center", zorder=4)
        ly -= 0.018

    vrows = [[vn.upper(), f"{views[vn]['face_count']} caras", f"Z≤{views[vn]['v_range'][1]:.1f} m"] for vn in ("sur", "norte", "este", "oeste")]
    _draw_sidebar_table(
        ax_bg, sb_x0, 0.605, sb_w,
        "ESTADÍSTICAS PROYECCIÓN 3D",
        ["Vista", "Polígonos", "Altura"], [0.28, 0.40, 0.32], vrows, row_h=0.020, fontsize=5.8,
    )

    ax_bg.text(sb_x0, 0.460, "NOTA DE AISLAMIENTO", fontsize=6.9, fontweight="bold", color=C_BANNER_TOP, ha="left", va="bottom", zorder=4)
    ax_bg.text(
        sb_x0, 0.440,
        _wrap_text(
            "Los planos oficiales en 01_Entregables y Finales/Planos_IUAC_*.pdf "
            "fueron entregados a las autoridades y permanecen inalterados. Estas "
            "láminas reflejan únicamente el estado As-Built del modelo 3D maestro "
            "(09_MAESTRO_REALISMO.blend · f5f1b32) para control técnico interno.",
            max_chars=36,
            max_lines=None,
        ),
        fontsize=5.75, color=C_SLATE, ha="left", va="top", linespacing=1.35, zorder=4,
    )

    return fig


def _wrap_text(text: str, max_chars: int = 40, max_lines: int | None = None) -> str:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= max_chars or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if max_lines is not None:
        return "\n".join(lines[:max_lines])
    return "\n".join(lines)


def write_readme(data: dict[str, Any], out_dir: Path) -> Path:
    meta = data["metadata"]
    pb = data["sheet_01_pb"]
    az = data["sheet_02_azotea"]
    sv = data["sheet_04_svbc"]
    now_s = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# Planos Técnicos Internos del Modelo 3D (As-Built 3D)",
        "",
        f"> **ADVERTENCIA:** {BANNER_TOP}.  ",
        f"> **{DISCLAIMER_LINE}.**",
        "",
        "Este juego de láminas se genera de forma **100 % aislada y automática** a partir de la geometría",
        f"real de `{meta['source_blend_name']}` (commit `{meta['git_commit']}`, MD5 `{meta['source_blend_md5']}`).",
        "Los planos oficiales entregados a las autoridades (`01_Entregables y Finales/Planos_IUAC_*.pdf` y",
        "`03_Recursos y Scripts/Scripts/exportar_lamina_*.py`) **no fueron modificados ni reemplazados**.",
        "",
        "## Láminas Incluidas",
        "",
        "| Código | Archivo PDF | Contenido |",
        "| :--- | :--- | :--- |",
        f"| `3D-01` | `{SHEET_FILENAMES[1]}.pdf` | Planta Baja Ala Este `02B` + perímetro `34v` (`u0..u11`), puertas/ventanas, acceso principal `(8.60, 0.44)` y cuadro de áreas. |",
        f"| `3D-02` | `{SHEET_FILENAMES[2]}.pdf` | Azotea y cubiertas `34v` (`Z=3.89 / 4.20 / 4.45 m`), muro divisorio hasta `X={az.get('dividing_wall_x_max_m')}`, barandal ({az.get('barandal_posts_count')} postes), alero SE y equipos. |",
        f"| `3D-03` | `{SHEET_FILENAMES[3]}.pdf` | Multi-panel Planta Alta (`M1`), Piso 2 APP (`M5`) y Piso 3 TWR (`M2`) con cotas `Z` reales. |",
        f"| `3D-04` | `{SHEET_FILENAMES[4]}.pdf` | Implantación SVBC WGS84 ENU, pistas `15/33` y `02/20`, hangares, Zona Deportiva/Comedor `M3`, vialidad `8/8 PASS` y flota ({len(sv.get('fleet_v01_v14', []))} uds.). |",
        f"| `3D-05` | `{SHEET_FILENAMES[5]}.pdf` | 4 alzados ortográficos 2D (Sur, Norte, Este `34v`, Oeste) y tabla de diferencias frente a los planos oficiales. |",
        "| `ALL` | `PLANOS_INTERNOS_MODELO_3D_COMPLETO.pdf` | Compilado único multipágina con las 5 láminas. |",
        "",
        "## Trazabilidad del Modelo Fuente",
        "",
        f"- **Archivo:** `{meta['source_blend_name']}` ({meta.get('source_blend_size_bytes', 0):,} bytes)",
        f"- **MD5:** `{meta['source_blend_md5']}`",
        f"- **Commit Git:** `{meta['git_commit']}`",
        f"- **Blender:** `{meta.get('blender_version', '3.6.23')}` (modo solo lectura)",
        f"- **Fecha extracción:** `{meta.get('extracted_at_utc', '')}` / generación README `{now_s}`",
        f"- **Raíz edificio:** `{meta['iuac_root']['object_name']}` en `{meta['iuac_root']['location_svbc_m']}` rotZ `{meta['iuac_root']['rotation_z_deg']}°`",
        f"- **Área útil PB medida (ref.):** `{pb.get('total_measured_useful_area_m2')} m²`",
        f"- **Postes barandal 34v detectados:** `{az.get('barandal_posts_count')}`",
        "",
        "## Regeneración",
        "",
        "```bash",
        "blender --background 09_MAESTRO_REALISMO.blend \\",
        "  --python scripts/planos_3d_internos/extraer_geometria_3d.py \\",
        "  -- --output /ruta/geometria_3d_extraida.json",
        "",
        "python3 scripts/planos_3d_internos/generar_planos_modelo_3d.py \\",
        "  --input /ruta/geometria_3d_extraida.json \\",
        "  --output-dir /ruta/Planos_Internos_Modelo_3D",
        "```",
        "",
    ]
    readme_path = out_dir / "README_PLANOS_MODELO_3D.md"
    readme_path.write_text("\n".join(lines), encoding="utf-8")
    return readme_path


def generate_all(json_path: Path, out_dir: Path, preview_dpi: int = PREVIEW_DPI) -> dict[str, Any]:
    """Genera los 5 PDFs individuales, el compilado multipágina, 5 PNGs y el README."""
    _configure_matplotlib()
    data = json.loads(json_path.read_text(encoding="utf-8"))
    errors = validate_extracted_schema(data)
    if errors:
        raise ValueError(f"JSON de entrada inválido: {errors}")

    out_dir.mkdir(parents=True, exist_ok=True)
    png_dir = out_dir / "previews_png"
    png_dir.mkdir(parents=True, exist_ok=True)

    compiled_pdf = out_dir / "PLANOS_INTERNOS_MODELO_3D_COMPLETO.pdf"
    renderers = [
        (1, _render_sheet_01),
        (2, _render_sheet_02),
        (3, _render_sheet_03),
        (4, _render_sheet_04),
        (5, _render_sheet_05),
    ]

    pdfs_created: list[str] = []
    pngs_created: list[str] = []

    with PdfPages(str(compiled_pdf)) as pdf_all:
        for idx, fn in renderers:
            base = SHEET_FILENAMES[idx]
            fig = fn(data)
            pdf_out = out_dir / f"{base}.pdf"
            png_out = png_dir / f"{base}.png"
            fig.savefig(str(pdf_out), format="pdf")
            pdf_all.savefig(fig)
            fig.savefig(str(png_out), format="png", dpi=preview_dpi)
            plt.close(fig)
            pdfs_created.append(str(pdf_out))
            pngs_created.append(str(png_out))

    readme_path = write_readme(data, out_dir)
    return {
        "pdfs": pdfs_created,
        "compiled_pdf": str(compiled_pdf),
        "pngs": pngs_created,
        "readme": str(readme_path),
    }


def _parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Genera las 5 láminas internas PDF/PNG desde geometria_3d_extraida.json.")
    ap.add_argument("--input", required=True, help="Ruta a geometria_3d_extraida.json")
    ap.add_argument("--output-dir", required=True, help="Directorio de salida")
    ap.add_argument("--dpi", type=int, default=PREVIEW_DPI, help="DPI para vistas previas PNG (default: 150)")
    return ap.parse_args()


def main() -> None:
    args = _parse_args()
    res = generate_all(Path(args.input), Path(args.output_dir), preview_dpi=args.dpi)
    print(f"[GEN_PLANOS_3D] OK: {len(res['pdfs'])} PDFs + compilado + {len(res['pngs'])} PNGs + README")
    print(f"  Compilado: {res['compiled_pdf']}")


if __name__ == "__main__":  # pragma: no cover
    main()
