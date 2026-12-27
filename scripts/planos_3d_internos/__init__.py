"""Utilidades compartidas para los Planos Técnicos Internos del Modelo 3D (As-Built 3D).

DOCUMENTO DE USO INTERNO — NO SUSTITUYE LOS PLANOS OFICIALES ENTREGADOS A LAS AUTORIDADES.
Todos los scripts de este paquete operan de forma aislada y en modo 100 % solo lectura sobre
``09_MAESTRO_REALISMO.blend`` (commit ``f5f1b32``). No modifican archivos bajo
``03_Recursos y Scripts/Scripts/`` ni ``01_Entregables y Finales/Planos_IUAC_*.pdf``.
"""
from __future__ import annotations

from typing import Any

SCHEMA_VERSION = "1.0.0"
EXPECTED_COMMIT = "f5f1b32"
EXPECTED_BLEND_NAME = "09_MAESTRO_REALISMO.blend"
EXPECTED_BLEND_MD5 = "4cf239131213ee7f5b778ae4324b4a7d"
EXPECTED_BLEND_SIZE_BYTES = 1435130095

BANNER_TOP = (
    "DOCUMENTO DE USO INTERNO — PLANO AS-BUILT DERIVADO DEL MODELO 3D "
    "(09_MAESTRO_REALISMO.blend · f5f1b32)"
)
BANNER_BOTTOM = (
    "USO INTERNO — DERIVADO DEL MODELO 3D · "
    "NO SUSTITUYE LOS PLANOS OFICIALES ENTREGADOS A LAS AUTORIDADES"
)
DISCLAIMER_LINE = "NO SUSTITUYE LOS PLANOS OFICIALES ENTREGADOS A LAS AUTORIDADES"

REQUIRED_TOP_KEYS = (
    "metadata",
    "sheet_01_pb",
    "sheet_02_azotea",
    "sheet_03_pisos_superiores",
    "sheet_04_svbc",
    "sheet_05_alzados",
)


def validate_extracted_schema(data: dict[str, Any]) -> list[str]:
    """Valida la estructura mínima del JSON extraído del modelo 3D.

    Retorna una lista de errores legibles; lista vacía significa esquema válido.
    """
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["El documento raíz debe ser un objeto JSON (dict)."]

    for key in REQUIRED_TOP_KEYS:
        if key not in data:
            errors.append(f"Falta clave obligatoria: '{key}'.")
        elif not isinstance(data[key], dict):
            errors.append(f"La clave '{key}' debe ser un objeto JSON (dict).")

    meta = data.get("metadata", {})
    if isinstance(meta, dict):
        for mkey in (
            "schema_version",
            "source_blend_name",
            "source_blend_md5",
            "git_commit",
            "iuac_root",
        ):
            if mkey not in meta:
                errors.append(f"Falta metadata.{mkey}.")
        root = meta.get("iuac_root", {})
        if isinstance(root, dict):
            for rkey in ("location_svbc_m", "rotation_z_deg", "north_azimuth_deg", "origin_gps"):
                if rkey not in root:
                    errors.append(f"Falta metadata.iuac_root.{rkey}.")

    pb = data.get("sheet_01_pb", {})
    if isinstance(pb, dict):
        for pkey in ("perimeter_34v", "main_entrance", "walls", "doors", "windows", "rooms_measured"):
            if pkey not in pb:
                errors.append(f"Falta sheet_01_pb.{pkey}.")

    az = data.get("sheet_02_azotea", {})
    if isinstance(az, dict):
        for akey in ("slabs", "dividing_wall", "barandal_posts", "equipment"):
            if akey not in az:
                errors.append(f"Falta sheet_02_azotea.{akey}.")

    up = data.get("sheet_03_pisos_superiores", {})
    if isinstance(up, dict):
        for ukey in ("planta_alta", "piso2_app", "piso3_twr", "levels_summary"):
            if ukey not in up:
                errors.append(f"Falta sheet_03_pisos_superiores.{ukey}.")

    sv = data.get("sheet_04_svbc", {})
    if isinstance(sv, dict):
        for skey in ("iuac_footprint_enu", "runways_taxiways", "buildings", "roads_b1", "roads_b3"):
            if skey not in sv:
                errors.append(f"Falta sheet_04_svbc.{skey}.")

    el = data.get("sheet_05_alzados", {})
    if isinstance(el, dict):
        for ekey in ("views", "differences_vs_official"):
            if ekey not in el:
                errors.append(f"Falta sheet_05_alzados.{ekey}.")
        views = el.get("views", {})
        if isinstance(views, dict):
            for vname in ("sur", "norte", "este", "oeste"):
                if vname not in views:
                    errors.append(f"Falta sheet_05_alzados.views.{vname}.")

    return errors


__all__ = [
    "BANNER_BOTTOM",
    "BANNER_TOP",
    "DISCLAIMER_LINE",
    "EXPECTED_BLEND_MD5",
    "EXPECTED_BLEND_NAME",
    "EXPECTED_BLEND_SIZE_BYTES",
    "EXPECTED_COMMIT",
    "REQUIRED_TOP_KEYS",
    "SCHEMA_VERSION",
    "validate_extracted_schema",
]
