"""Normalizador compartido de especificaciones de recintos (`spec_*.json`).

Soporta de forma transparente tanto el esquema legado (`spec_desur_plc_czgnb52.json`)
como el esquema Flujo Modular v2 (`L11+`) sin romper compatibilidad hacia atrás.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

PROTECTED_NAME_PATTERNS: tuple[str, ...] = (
    r"^M3_Vehiculo_Via_",
    r"^B1_.*Rampa",
    r"^M3_Av_",
    r"^M4_Terreno_Ortofoto_",
    r"^SVBC_Pistas_",
    r"^INT_FINAL_",
    r"^0[1-5]_Ext_",
    r"^Fachada_Este_34v",
)

LOCKED_MATERIALS: tuple[str, ...] = (
    "Pared_Estuco_Azul_Aviacion",
    "Int_Terrazzo_PB_Gris",
    "Int_Azul_Liso_PB",
    "Int_Techo_Blanco_Mate",
    "Int_Pared_Blanca_Satin",
    "Int_Zocalo_Gris_Medio",
    "Int_Terrazzo_Escalera_Claro",
    "Int_Gris_Tablero_Medio",
    "Int_Metal_Oscuro",
)

DEFAULT_SHARED_PBR_MATERIALS: tuple[str, ...] = (
    "Ext_Acera_Concreto_Losas",
    "BAER_Concreto_Lavado_Calido",
    "Ext_Asfalto_Aeropuerto_PBR",
    "M3_Asfalto_Vial_PBR",
    "Dep_Madera_Caney",
    "M3_Pintura_Blanca",
    "M3_Pintura_Amarilla",
    "Friso_GNB_Vinotinto",
    "Franja_GNB_Verde",
    "Rojo_Institucional_BAER_TWR",
    "Techo_Corrugado_Naranja_PBR",
    "M4_SENIAT_Bandera_VE",
    "Comedor_Acera_Concreto",
    "Concreto_Alero_Gris_Claro",
    "Amarillo_Brocal_Vial",
    "Membrana_Azotea_Rojo_Terracota_PBR",
    "Techo_Corrugado_Hangares_PBR",
    "Mat_INTB_Galpon_Muro_Concreto_2K",
    "Mat_INTB_Galpon_Techo_Corrugado_2K",
    "Mat_Suelo_Terroso_PolyHaven_SVBC",
)


def is_protected_object_name(name: str) -> bool:
    """True si el nombre coincide con cualquier patrón protegido del proyecto."""
    return any(re.search(pat, str(name)) for pat in PROTECTED_NAME_PATTERNS)


def poly_area_signed_2d(poly: list[tuple[float, float]]) -> float:
    n = len(poly)
    if n < 3:
        return 0.0
    return 0.5 * sum(
        poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1]
        for i in range(n)
    )


def _segments_intersect(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
    d: tuple[float, float],
) -> bool:
    def _ccw(p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float]) -> float:
        return (p3[1] - p1[1]) * (p2[0] - p1[0]) - (p2[1] - p1[1]) * (p3[0] - p1[0])

    d1 = _ccw(a, c, d)
    d2 = _ccw(b, c, d)
    d3 = _ccw(a, b, c)
    d4 = _ccw(a, b, d)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0))


def is_simple_polygon_2d(poly: list[tuple[float, float]]) -> bool:
    n = len(poly)
    if n < 3 or abs(poly_area_signed_2d(poly)) < 1e-4:
        return False
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = poly[j], poly[(j + 1) % n]
            if _segments_intersect(a, b, c, d):
                return False
    return True


def point_in_poly_2d(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            denom = yj - yi
            if abs(denom) > 1e-12 and x < (xj - xi) * (y - yi) / denom + xi:
                inside = not inside
        j = i
    return inside


def poly_bbox_xy(poly: list[tuple[float, float]], pad_m: float = 0.0) -> tuple[float, float, float, float]:
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return (min(xs) - pad_m, max(xs) + pad_m, min(ys) - pad_m, max(ys) + pad_m)


def _slug_from_spec(raw: dict[str, Any], spec_path: Path | None) -> str:
    rid = str(raw.get("recinto_id") or "").strip()
    if rid:
        return re.sub(r"[^a-z0-9_]+", "_", rid.lower()).strip("_")
    col = str((raw.get("escena_y_salidas") or {}).get("coleccion_nueva") or raw.get("collection_name") or "").strip()
    if col:
        clean = re.sub(r"^Realismo_", "", col, flags=re.I)
        return re.sub(r"[^a-z0-9_]+", "_", clean.lower()).strip("_")
    if spec_path is not None:
        return re.sub(r"^spec_", "", spec_path.stem.lower()).strip("_")
    return "recinto"


def load_normalized_spec(spec_or_path: dict[str, Any] | str | Path) -> dict[str, Any]:
    """Devuelve un diccionario normalizado compatible con v1 (DESUR-PLC) y v2 (`L11+`)."""
    spec_path: Path | None = None
    if isinstance(spec_or_path, (str, Path)):
        spec_path = Path(spec_or_path).resolve()
        raw = json.loads(spec_path.read_text(encoding="utf-8"))
    else:
        raw = spec_or_path

    es = raw.get("escena_y_salidas") or {}
    geo = raw.get("geometria_real_enu") or {}
    perim_raw = (
        raw.get("poligono_enu_m")
        or (geo.get("perimetro_recinto_enu") or {}).get("vertices_p0_p5")
        or []
    )
    poly = [(float(p[0]), float(p[1])) for p in perim_raw]
    if not poly and raw.get("bbox_enu_m"):
        x0, x1, y0, y1 = [float(v) for v in raw["bbox_enu_m"]]
        poly = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

    recinto_id = _slug_from_spec(raw, spec_path)
    collection_name = str(raw.get("collection_name") or es.get("coleccion_nueva") or f"Realismo_{recinto_id.upper()}")
    sector_destino = str(
        raw.get("sector_destino")
        or es.get("sector_destino")
        or "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves"
    )

    # Cámaras QA
    cams_src = raw.get("camaras_qa") or raw.get("camaras_qa_recomendadas") or []
    camaras_qa: list[dict[str, Any]] = []
    for c in cams_src:
        res = c.get("resolucion_px") or [1280, 720]
        camaras_qa.append(
            {
                "id": str(c["id"]),
                "loc_enu": [float(v) for v in c["loc_enu"]],
                "tgt_enu": [float(v) for v in c["tgt_enu"]],
                "lens_mm": float(c.get("lens_mm", 35.0)),
                "resolucion_px": [int(res[0]), int(res[1])],
                "proposito": str(c.get("proposito", "")),
            }
        )

    # Texturas 2D nuevas
    tex2d_raw = raw.get("texturas_2d_nuevas") or raw.get("texturas_nuevas_pil") or []
    texturas_2d: list[dict[str, Any]] = []
    for tx in tex2d_raw:
        res = tx.get("resolucion_px") or [tx.get("width_px", 0), tx.get("height_px", 0)]
        item = {
            "archivo": str(tx.get("archivo") or ""),
            "width_px": int(tx.get("width_px") or res[0] or 0),
            "height_px": int(tx.get("height_px") or res[1] or 0),
            "target_quad_w_m": float(tx.get("target_quad_w_m") or 0.0),
            "target_quad_h_m": float(tx.get("target_quad_h_m") or 0.0),
            "colorspace": str(tx.get("colorspace") or "sRGB"),
        }
        texturas_2d.append(item)

    # Legacy cleanup
    inv = raw.get("inventario_legacy_actual") or {}
    lc_raw = raw.get("legacy_cleanup") or {}
    remove_list = list(lc_raw.get("remove") or [])
    hide_list = list(lc_raw.get("hide") or [])
    relocate_list = list(lc_raw.get("relocate") or [])
    if not lc_raw and inv:
        remove_list.extend(str(x) for x in inv.get("objetos_eliminar_o_ocultar_m3", []))
        orfa = inv.get("objetos_eliminar_coleccion_orfa_legacy") or {}
        remove_list.extend(str(x) for x in orfa.get("objetos", []))
        for it in inv.get("objetos_reubicar_o_sustituir_intb", []):
            if it.get("accion") == "eliminar_o_ocultar":
                hide_list.append(str(it["nombre"]))
            else:
                relocate_list.append(
                    {
                        "nombre": str(it["nombre"]),
                        "nueva_pos_xyz": [float(v) for v in it["nueva_pos_xyz"]],
                        "rot_z_deg": float(it.get("rot_z_deg", 0.0)),
                    }
                )

    # Referencias verificadas
    refs = raw.get("referencias_verificadas")
    if refs is None:
        ev = raw.get("evidencia_local_repo") or []
        sat = [str(e["ruta"]) for e in ev if "ortho_" in str(e.get("ruta", "")).lower()]
        photos = [
            str(e["ruta"])
            for e in ev
            if "ortho_" not in str(e.get("ruta", "")).lower() and str(e.get("ruta", ""))
        ]
        emblems = [str(p) for p in raw.get("emblemas_oficiales", [])]
        refs = {"satelital": sat, "fotografias": photos, "emblemas_oficiales": emblems}

    # Assets 3D y plantillas
    tpls = list(raw.get("plantillas_requeridas") or [])
    if not tpls:
        ass_ex = raw.get("assets_existentes_reutilizables") or {}
        for k in ("vehiculos_patio_ne", "props_azotea_y_luminarias"):
            tpls.extend(str(x) for x in ass_ex.get(k, []) if isinstance(x, str) and x.startswith(("_Tpl_", "Tpl_")))
        veg = ass_ex.get("vegetacion") or {}
        if isinstance(veg.get("palmas_interiores"), str):
            tpls.append(veg["palmas_interiores"])
        for x in veg.get("cinturon_arboreo_se_so", []):
            if isinstance(x, str) and x.startswith(("_Tpl_", "Tpl_")):
                tpls.append(x)
        vp = ass_ex.get("vehiculos_patio_sw_tacticos") or {}
        for x in vp.get("instancias_existentes", []):
            if isinstance(x, str) and x.startswith(("_Tpl_", "Tpl_")):
                tpls.append(x)
    tpls = list(dict.fromkeys(tpls))

    pbr_mats = list(raw.get("materiales_pbr_reutilizados") or [])
    if not pbr_mats:
        pbr_mats = list(
            dict.fromkeys(
                list((raw.get("assets_existentes_reutilizables") or {}).get("materiales_e_imagenes_existentes", []))
                + list(DEFAULT_SHARED_PBR_MATERIALS)
            )
        )

    # Franja frontal acera / cobertura
    franja_raw = raw.get("franja_acera_cobertura_enu") or []
    franja_poly = [(float(p[0]), float(p[1])) for p in franja_raw]

    return {
        "raw": raw,
        "spec_path": str(spec_path) if spec_path else "",
        "recinto_id": recinto_id,
        "collection_name": collection_name,
        "sector_destino": sector_destino,
        "poligono_enu_m": poly,
        "franja_acera_cobertura_enu": franja_poly,
        "camaras_qa": camaras_qa,
        "texturas_2d_nuevas": texturas_2d,
        "referencias_verificadas": refs,
        "z_layers": list(raw.get("z_layers") or []),
        "assets_3d": list(raw.get("assets_3d") or []),
        "plantillas_existentes_maestro": list(raw.get("plantillas_existentes_maestro") or tpls),
        "plantillas_requeridas": tpls,
        "materiales_pbr_reutilizados": pbr_mats,
        "legacy_cleanup": {
            "remove": remove_list,
            "hide": hide_list,
            "relocate": relocate_list,
        },
        "presupuesto": dict(raw.get("presupuesto") or {}),
        "patio_z_m": float(
            raw.get("patio_z_m")
            if raw.get("patio_z_m") is not None
            else (geo.get("cotas_z_contrato") or {}).get("patio_ne_asfalto_top_m", -0.04)
        ),
    }


def polygon_edge_distance_2d(px: float, py: float, poly: list[tuple[float, float]]) -> float:
    n = len(poly)
    best = math.inf
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        vx, vy = bx - ax, by - ay
        denom = vx * vx + vy * vy
        t = 0.0 if denom < 1e-12 else max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / denom))
        dx = px - (ax + t * vx)
        dy = py - (ay + t * vy)
        best = min(best, math.hypot(dx, dy))
    return best


__all__ = [
    "PROTECTED_NAME_PATTERNS",
    "LOCKED_MATERIALS",
    "DEFAULT_SHARED_PBR_MATERIALS",
    "is_protected_object_name",
    "poly_area_signed_2d",
    "is_simple_polygon_2d",
    "point_in_poly_2d",
    "poly_bbox_xy",
    "polygon_edge_distance_2d",
    "load_normalized_spec",
]
