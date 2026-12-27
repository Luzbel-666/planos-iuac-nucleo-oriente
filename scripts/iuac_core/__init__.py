"""Librería compartida del proyecto Planos IUAC — Núcleo Oriente (`scripts/iuac_core`).

Submódulos propios de plataforma (sin dependencias pesadas obligatorias al importar):
- `paths`: resolución multiplataforma de rutas, Blender y fuentes tipográficas.
- `geo`: conversión geodésica elipsoidal exacta WGS84 <-> ENU desde `empalme_maestro.json`.
- `render_profile`: perfil Blender 4.5.9 LTS + AgX + Cycles GPU + OIDN y verificación PNG.
- `mesh_ops`: normales `+Z` en tiras abiertas y guardado atómico protegido `.blend`.
- `sectores` (opcional / lazy): provisto por Worker C cuando se integre su parche.
"""

from __future__ import annotations

import importlib
from typing import Any

from .geo import (
    WGS84_A,
    WGS84_E2,
    WGS84_F,
    ecef_to_geodetic,
    enu_to_wgs84,
    geodetic_to_ecef,
    load_official_origin,
    wgs84_to_enu,
    wgs84_to_enu_2d,
)
from .mesh_ops import DEFAULT_PROTECTED_BLENDS, enforce_up_z_normals, safe_save_blend
from .paths import (
    BLENDER_BIN,
    DRIVE_ROOT,
    PROJECT_ROOT,
    resolve_blender_bin,
    resolve_drive_root,
    resolve_font,
    resolve_project_root,
)
from .render_profile import (
    BLENDER_RENDER_VERSION,
    DENOISER,
    DENOISING_INPUT_PASSES,
    DENOISING_PREFILTER,
    FORBIDDEN_DENOISERS,
    VIEW_LOOK,
    VIEW_TRANSFORM,
    apply_render_profile,
    get_system_ram_gb,
    verify_rendered_png,
)


def __getattr__(name: str) -> Any:
    """Import lazy opcional para `sectores` (propiedad exclusiva de Worker C)."""
    if name == "sectores":
        try:
            mod = importlib.import_module(".sectores", __name__)
        except ModuleNotFoundError:
            return None
        globals()["sectores"] = mod
        return mod
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    # paths
    "PROJECT_ROOT",
    "DRIVE_ROOT",
    "BLENDER_BIN",
    "resolve_project_root",
    "resolve_drive_root",
    "resolve_blender_bin",
    "resolve_font",
    # geo
    "WGS84_A",
    "WGS84_F",
    "WGS84_E2",
    "load_official_origin",
    "geodetic_to_ecef",
    "ecef_to_geodetic",
    "wgs84_to_enu",
    "wgs84_to_enu_2d",
    "enu_to_wgs84",
    # render_profile
    "BLENDER_RENDER_VERSION",
    "VIEW_TRANSFORM",
    "VIEW_LOOK",
    "DENOISER",
    "DENOISING_INPUT_PASSES",
    "DENOISING_PREFILTER",
    "FORBIDDEN_DENOISERS",
    "get_system_ram_gb",
    "apply_render_profile",
    "verify_rendered_png",
    # mesh_ops
    "DEFAULT_PROTECTED_BLENDS",
    "enforce_up_z_normals",
    "safe_save_blend",
    # optional lazy submodule
    "sectores",
]
