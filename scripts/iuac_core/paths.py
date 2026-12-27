"""Resolución multiplataforma de rutas, binarios Blender y fuentes tipográficas (IUAC Core).

Prioridad estricta en todos los resolvers:
1. Argumento CLI explícito (`cli_path`).
2. Variable de entorno (`IUAC_PROJECT_ROOT`, `IUAC_DRIVE_ROOT`, `IUAC_BLENDER_BIN` / `IUAC_BLENDER_45_BIN`).
3. Detección automática multiplataforma (Colab, Windows, Linux/macOS, repo local).

Sin dependencias externas obligatorias (solo biblioteca estándar).
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Sequence
from pathlib import Path

_DEFAULT_WIN_DRIVE = Path(r"G:\Mi unidad\Planos IUAC")
_FONT_DIRS: tuple[Path, ...] = (
    Path(r"C:\Windows\Fonts"),
    Path("/usr/share/fonts/truetype/liberation"),
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/share/fonts/truetype/freefont"),
    Path("/usr/share/fonts/truetype"),
    Path("/Library/Fonts"),
    Path("/System/Library/Fonts"),
)
_DEFAULT_FONT_FALLBACKS: tuple[str, ...] = (
    "arialbd.ttf",
    "LiberationSans-Bold.ttf",
    "DejaVuSans-Bold.ttf",
    "arial.ttf",
    "LiberationSans-Regular.ttf",
    "DejaVuSans.ttf",
)


def resolve_project_root(cli_path: str | os.PathLike[str] | None = None) -> Path:
    """Devuelve la raíz del repositorio/proyecto IUAC."""
    if cli_path is not None and str(cli_path).strip():
        return Path(cli_path).expanduser().resolve()
    env_val = os.environ.get("IUAC_PROJECT_ROOT", "").strip()
    if env_val:
        return Path(env_val).expanduser().resolve()
    return Path(__file__).resolve().parents[2]


def resolve_drive_root(cli_path: str | os.PathLike[str] | None = None) -> Path:
    """Devuelve la raíz de `Planos IUAC` en Google Drive (Colab, Windows o Linux/macOS)."""
    if cli_path is not None and str(cli_path).strip():
        return Path(cli_path).expanduser()
    env_val = os.environ.get("IUAC_DRIVE_ROOT", "").strip()
    if env_val:
        return Path(env_val).expanduser()

    candidates: list[Path] = [
        Path("/content/drive/MyDrive/Planos IUAC"),
        Path(r"G:\Mi unidad\Planos IUAC"),
        Path(r"G:\My Drive\Planos IUAC"),
        Path.home() / "Google Drive" / "My Drive" / "Planos IUAC",
    ]
    for cand in candidates:
        if cand.is_dir():
            return cand

    if os.name == "nt":
        return _DEFAULT_WIN_DRIVE
    if Path("/content/drive").is_dir():
        return Path("/content/drive/MyDrive/Planos IUAC")
    return resolve_project_root()


def resolve_blender_bin(
    cli_path: str | os.PathLike[str] | None = None,
    *,
    version: str = "3.6",
) -> Path:
    """Resuelve el ejecutable de Blender para la versión solicitada (`3.6` o `4.5`)."""
    if cli_path is not None and str(cli_path).strip():
        return Path(cli_path).expanduser()

    want_45 = str(version).strip().startswith("4.")
    if want_45:
        env45 = os.environ.get("IUAC_BLENDER_45_BIN", "").strip()
        if env45:
            return Path(env45).expanduser()
    env_bin = os.environ.get("IUAC_BLENDER_BIN", "").strip()
    if env_bin:
        return Path(env_bin).expanduser()

    home = Path.home()
    if want_45:
        candidates = [
            Path("/content/blender45/blender"),
            home / ".local" / "blender-4.5.9" / "blender",
            home / ".local" / "bin" / "blender45",
            Path(r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe"),
        ]
        which_names = ("blender45",)
    else:
        candidates = [
            home / ".local" / "blender-3.6.23" / "blender",
            Path("/content/blender/blender"),
            home / ".local" / "bin" / "blender",
            Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe"),
        ]
        which_names = ("blender",)

    for cand in candidates:
        if cand.is_file():
            return cand
    for name in which_names:
        found = shutil.which(name)
        if found:
            return Path(found)

    # Default determinístico si aún no está instalado localmente
    return candidates[0]


def resolve_font(preferred: str | Sequence[str] = "arialbd.ttf") -> Path | None:
    """Busca una fuente TrueType/OpenType con fallback Windows -> Linux/Colab."""
    names: list[str] = []
    if isinstance(preferred, (str, os.PathLike)):
        pref_str = str(preferred).strip()
        if pref_str:
            p_direct = Path(pref_str).expanduser()
            if p_direct.is_file():
                return p_direct
            names.append(pref_str)
    else:
        for item in preferred:
            item_str = str(item).strip()
            if not item_str:
                continue
            p_direct = Path(item_str).expanduser()
            if p_direct.is_file():
                return p_direct
            names.append(item_str)

    for fb in _DEFAULT_FONT_FALLBACKS:
        if fb not in names:
            names.append(fb)

    for name in names:
        for base in _FONT_DIRS:
            candidate = base / name
            if candidate.is_file():
                return candidate
    return None


PROJECT_ROOT: Path = resolve_project_root()
DRIVE_ROOT: Path = resolve_drive_root()
BLENDER_BIN: Path = resolve_blender_bin(version="3.6")

__all__ = [
    "PROJECT_ROOT",
    "DRIVE_ROOT",
    "BLENDER_BIN",
    "resolve_project_root",
    "resolve_drive_root",
    "resolve_blender_bin",
    "resolve_font",
]
