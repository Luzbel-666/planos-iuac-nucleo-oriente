"""
scripts/modulos/m3_macro_zona_deportiva/flota_vehicular_negy_helper.py

Módulo auxiliar anti-regresión (Bloque 3 / VIAL_W3) para la orientación de
la flota vehicular `M3_Vehiculo_Via_01..14` sin editar directamente
`construir_macro_m3.py` (evita conflictos de parche con Bloque 1).

Causa raíz documentada (consenso 3/3 — Ronda 2):
  En `construir_macro_m3.py:948-994` (`compute_highway_vehicle_placements`,
  referenciado junto con la sección de losas/vehículos ~4592), se asumió que
  el frente de `_Tpl_M3_suv_blanco` y `_Tpl_M3_auto_plata` apunta a `+Y`
  (`rot_z = yaw_deg - 90.0`). La inspección real de vértices (`headlights`,
  `backlights`, `Wheel_front`, `Wheel_back`) demostró que AMBAS plantillas
  tienen su frente real en el eje local **`-Y`**.

Convención correcta verificada (14/14 vehículos en carril derecho, latR > 0):
  - Dado un vector tangente unitario legal `T = (tx, ty)` en ENU (`+X=E, +Y=N`):
      rot_z_rad = math.atan2(tx, -ty)
      rot_z_deg = math.degrees(math.atan2(tx, -ty))
  - Equivalentemente, dado `yaw_deg = degrees(atan2(ty, tx))` (ccw desde +X):
      rot_z_deg = yaw_deg + 90.0
  - El vector derecho perpendicular al avance es `R = (+ty, -tx)`.
  - Posición en carril derecho (`lat_r > 0`): `P = Q + lat_r * R`.
"""
from __future__ import annotations

import math


def yaw_to_rot_z_negy_deg(yaw_deg: float) -> float:
    """Convierte rumbo matemático `yaw_deg` (ccw desde +X) a rotZ para malla cuyo frente es -Y."""
    return ((yaw_deg + 90.0) + 180.0) % 360.0 - 180.0


def tangent_to_rot_z_negy_rad(tx: float, ty: float) -> float:
    """Convierte vector tangente `(tx, ty)` en radianes rotZ para malla cuyo frente es -Y."""
    return math.atan2(tx, -ty)


def right_lane_offset_xy(px: float, py: float, tx: float, ty: float, lat_r_m: float) -> tuple[float, float]:
    """Desplaza `(px, py)` hacia el carril derecho (`lat_r_m > 0`) respecto al avance `(tx, ty)`."""
    ln = max(1e-9, math.hypot(tx, ty))
    ux, uy = tx / ln, ty / ln
    rx, ry = uy, -ux
    return px + rx * lat_r_m, py + ry * lat_r_m
