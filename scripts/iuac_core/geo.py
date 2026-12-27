"""Conversión geodésica elipsoidal exacta WGS84 <-> ENU para SVBC / IUAC.

Única implementación oficial (Single Source of Truth) que lee el origen desde
`04_Trabajo en equipo/empalme_maestro.json`:
    lat = 10.107926° N, lon = -64.685611° W, elev_m = 5.0 m MSL.

Solo utiliza biblioteca estándar de Python.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from .paths import resolve_project_root

WGS84_A: float = 6378137.0
WGS84_F: float = 1.0 / 298.257223563
WGS84_B: float = WGS84_A * (1.0 - WGS84_F)
WGS84_E2: float = WGS84_F * (2.0 - WGS84_F)
WGS84_EP2: float = (WGS84_A * WGS84_A - WGS84_B * WGS84_B) / (WGS84_B * WGS84_B)


def load_official_origin(empalme_path: Path | None = None) -> tuple[float, float, float]:
    """Lee `(lat, lon, elev_m)` oficiales desde `04_Trabajo en equipo/empalme_maestro.json`."""
    path = empalme_path if empalme_path is not None else (
        resolve_project_root() / "04_Trabajo en equipo" / "empalme_maestro.json"
    )
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    orig = data["sistema_coordenadas_mapa_svbc"]["origen"]
    return float(orig["lat"]), float(orig["lon"]), float(orig["elev_m"])


def geodetic_to_ecef(lat_deg: float, lon_deg: float, h_m: float = 0.0) -> tuple[float, float, float]:
    """Convierte coordenadas geodésicas WGS84 `(lat, lon, h)` a cartesianas ECEF `(X, Y, Z)`."""
    lat_r = math.radians(lat_deg)
    lon_r = math.radians(lon_deg)
    sin_lat = math.sin(lat_r)
    cos_lat = math.cos(lat_r)
    sin_lon = math.sin(lon_r)
    cos_lon = math.cos(lon_r)
    n_val = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sin_lat * sin_lat)
    x = (n_val + h_m) * cos_lat * cos_lon
    y = (n_val + h_m) * cos_lat * sin_lon
    z = (n_val * (1.0 - WGS84_E2) + h_m) * sin_lat
    return x, y, z


def ecef_to_geodetic(x_m: float, y_m: float, z_m: float) -> tuple[float, float, float]:
    """Convierte ECEF `(X, Y, Z)` a WGS84 `(lat_deg, lon_deg, h_m)` con método exacto de Bowring."""
    lon_r = math.atan2(y_m, x_m)
    p = math.hypot(x_m, y_m)
    if p < 1e-12:
        lat_r = math.copysign(math.pi * 0.5, z_m)
        h_m = abs(z_m) - WGS84_B
        return math.degrees(lat_r), math.degrees(lon_r), h_m

    theta = math.atan2(z_m * WGS84_A, p * WGS84_B)
    sin_t = math.sin(theta)
    cos_t = math.cos(theta)
    lat_r = math.atan2(
        z_m + WGS84_EP2 * WGS84_B * sin_t * sin_t * sin_t,
        p - WGS84_E2 * WGS84_A * cos_t * cos_t * cos_t,
    )
    for _ in range(8):
        sin_lat = math.sin(lat_r)
        cos_lat = math.cos(lat_r)
        n_val = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sin_lat * sin_lat)
        next_lat = math.atan2(z_m + WGS84_E2 * n_val * sin_lat, p)
        if abs(next_lat - lat_r) < 1e-13:
            lat_r = next_lat
            break
        lat_r = next_lat

    sin_lat = math.sin(lat_r)
    cos_lat = math.cos(lat_r)
    n_val = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sin_lat * sin_lat)
    if abs(cos_lat) > 1e-6:
        h_m = p / cos_lat - n_val
    else:
        h_m = abs(z_m) / max(abs(sin_lat), 1e-12) - n_val * (1.0 - WGS84_E2)
    return math.degrees(lat_r), math.degrees(lon_r), h_m


def _resolve_origin(origin: tuple[float, float, float] | None) -> tuple[float, float, float]:
    if origin is not None:
        return float(origin[0]), float(origin[1]), float(origin[2])
    return load_official_origin()


def wgs84_to_enu(
    lat_deg: float,
    lon_deg: float,
    h_m: float | None = None,
    *,
    origin: tuple[float, float, float] | None = None,
) -> tuple[float, float, float]:
    """Convierte `(lat, lon, h)` WGS84 a coordenadas locales `(east_m, north_m, up_m)` ENU."""
    o_lat, o_lon, o_h = _resolve_origin(origin)
    target_h = o_h if h_m is None else float(h_m)

    ox, oy, oz = geodetic_to_ecef(o_lat, o_lon, o_h)
    tx, ty, tz = geodetic_to_ecef(lat_deg, lon_deg, target_h)
    dx, dy, dz = tx - ox, ty - oy, tz - oz

    lat_r = math.radians(o_lat)
    lon_r = math.radians(o_lon)
    sin_lat, cos_lat = math.sin(lat_r), math.cos(lat_r)
    sin_lon, cos_lon = math.sin(lon_r), math.cos(lon_r)

    east = -sin_lon * dx + cos_lon * dy
    north = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
    up = cos_lat * cos_lon * dx + cos_lat * sin_lon * dy + sin_lat * dz
    return east, north, up


def wgs84_to_enu_2d(
    lat_deg: float,
    lon_deg: float,
    *,
    origin: tuple[float, float, float] | None = None,
) -> tuple[float, float]:
    """Atajo 2D `(east_m, north_m)` sobre el plano tangente en la cota de referencia."""
    east, north, _up = wgs84_to_enu(lat_deg, lon_deg, h_m=None, origin=origin)
    return east, north


def enu_to_wgs84(
    east_m: float,
    north_m: float,
    up_m: float = 0.0,
    *,
    origin: tuple[float, float, float] | None = None,
) -> tuple[float, float, float]:
    """Convierte coordenadas locales ENU `(east_m, north_m, up_m)` a WGS84 `(lat, lon, h_m)`."""
    o_lat, o_lon, o_h = _resolve_origin(origin)
    ox, oy, oz = geodetic_to_ecef(o_lat, o_lon, o_h)

    lat_r = math.radians(o_lat)
    lon_r = math.radians(o_lon)
    sin_lat, cos_lat = math.sin(lat_r), math.cos(lat_r)
    sin_lon, cos_lon = math.sin(lon_r), math.cos(lon_r)

    dx = -sin_lon * east_m - sin_lat * cos_lon * north_m + cos_lat * cos_lon * up_m
    dy = cos_lon * east_m - sin_lat * sin_lon * north_m + cos_lat * sin_lon * up_m
    dz = cos_lat * north_m + sin_lat * up_m
    return ecef_to_geodetic(ox + dx, oy + dy, oz + dz)


__all__ = [
    "WGS84_A",
    "WGS84_F",
    "WGS84_B",
    "WGS84_E2",
    "WGS84_EP2",
    "load_official_origin",
    "geodetic_to_ecef",
    "ecef_to_geodetic",
    "wgs84_to_enu",
    "wgs84_to_enu_2d",
    "enu_to_wgs84",
]
