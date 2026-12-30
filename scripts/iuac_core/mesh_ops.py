"""Operaciones seguras de malla y guardado atómico `.blend` (IUAC Core).

- `enforce_up_z_normals`: corrige caras invertidas (`-Z`) en tiras viales/planas abiertas sin
  depender de `recalc_face_normals` (evita inversiones en mallas no cerradas).
- `safe_save_blend`: bloquea sobrescritura accidental de maestros inmutables y guarda de forma
  atómica vía archivo `.tmp` con `compress=True`.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

DEFAULT_PROTECTED_BLENDS: tuple[str, ...] = (
    "09_MAESTRO_REALISMO.blend",
    "10_MAESTRO_REALISMO_L4.blend",
    "10_MAESTRO_REALISMO_L8_OPT.blend",
    "10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend",
    "10_MAESTRO_REALISMO_L10_DESUR_PLC.blend",
    "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend",
    "escena_maestra_svbc_iuac_completa.blend",
    "escena_aeropuerto_svbc.blend",
    "escena_fachada_360.blend",
)


def _enforce_on_bmesh(bm: Any, *, threshold: float, z_mid: float | None) -> int:
    flipped = 0
    if hasattr(bm, "normal_update"):
        bm.normal_update()
    for face in bm.faces:
        nz = float(face.normal.z)
        if z_mid is not None:
            center = face.calc_center_median()
            if center.z >= z_mid and nz < threshold:
                face.normal_flip()
                flipped += 1
            elif center.z < z_mid and nz > abs(threshold):
                face.normal_flip()
                flipped += 1
        elif nz < threshold:
            face.normal_flip()
            flipped += 1
    if flipped and hasattr(bm, "normal_update"):
        bm.normal_update()
    return flipped


def enforce_up_z_normals(
    obj_or_bm: Any,
    *,
    threshold: float = -0.25,
    z_mid: float | None = None,
) -> int:
    """Fuerza normales `+Z` en tiras abiertas o losas (acepta `BMesh` o `bpy.types.Object`).

    Retorna el número de caras invertidas.
    """
    if hasattr(obj_or_bm, "faces") and not hasattr(obj_or_bm, "data"):
        return _enforce_on_bmesh(obj_or_bm, threshold=threshold, z_mid=z_mid)

    # Objeto Blender MESH
    if getattr(obj_or_bm, "type", None) != "MESH" or getattr(obj_or_bm, "data", None) is None:
        raise TypeError("enforce_up_z_normals requiere un BMesh o un objeto MESH de Blender.")

    import bmesh  # type: ignore

    me = obj_or_bm.data
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        flipped = _enforce_on_bmesh(bm, threshold=threshold, z_mid=z_mid)
        if flipped:
            bm.to_mesh(me)
            me.update()
        return flipped
    finally:
        bm.free()


def safe_save_blend(
    bpy_module: Any,
    out_path: str | os.PathLike[str],
    protected_paths: Iterable[str | os.PathLike[str]] = (),
    *,
    compress: bool = True,
    allow_protected_name: bool = False,
    relative_remap: bool = True,
) -> Path:
    """Guarda un `.blend` de forma atómica (`.tmp` -> `replace`) protegiendo maestros inmutables."""
    dest = Path(out_path).expanduser().resolve()
    protected_resolved = {Path(p).expanduser().resolve() for p in protected_paths}
    if dest in protected_resolved:
        raise PermissionError(f"Bloqueado: no se permite sobrescribir ruta protegida: {dest}")
    if not allow_protected_name and dest.name in DEFAULT_PROTECTED_BLENDS:
        raise PermissionError(
            f"Bloqueado: '{dest.name}' es un maestro protegido. Guarda en una copia o usa "
            "allow_protected_name=True explícitamente."
        )

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest.with_name(f"{dest.stem}.tmp{dest.suffix}")
    filepaths = getattr(getattr(getattr(bpy_module, "context", None), "preferences", None), "filepaths", None)
    had_save_ver = filepaths is not None and hasattr(filepaths, "save_version")
    prev_save_ver = getattr(filepaths, "save_version", None) if had_save_ver else None
    try:
        if had_save_ver:
            filepaths.save_version = 0
        if relative_remap:
            bpy_module.ops.wm.save_as_mainfile(filepath=str(tmp_path), compress=bool(compress))
        else:
            bpy_module.ops.wm.save_as_mainfile(
                filepath=str(tmp_path), compress=bool(compress), relative_remap=False
            )
        tmp_path.replace(dest)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise
    finally:
        if had_save_ver and prev_save_ver is not None:
            try:
                filepaths.save_version = prev_save_ver
            except Exception:
                pass
        for leftover in (
            dest.with_suffix(dest.suffix + "1"),
            tmp_path.with_suffix(tmp_path.suffix + "1"),
        ):
            try:
                leftover.unlink(missing_ok=True)
            except OSError:
                pass
    return dest


__all__ = [
    "DEFAULT_PROTECTED_BLENDS",
    "enforce_up_z_normals",
    "safe_save_blend",
]
