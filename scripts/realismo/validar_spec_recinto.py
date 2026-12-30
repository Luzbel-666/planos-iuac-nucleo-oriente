#!/usr/bin/env python3
"""
scripts/realismo/validar_spec_recinto.py

Gate 0 — Validador pre-build de especificacion y referencias de un recinto (`L11+`).
Se ejecuta ANTES de escribir o correr geometria 3D.

Valida:
  1. Contrato de gobernanza (`recinto_id`, `collection_name`, `sector_destino` en
     `sectores_escena.json`, poligono simple de area positiva).
  2. `referencias_verificadas` (satelital + foto local + emblemas oficiales > 5 KB).
  3. Aspect ratio 1:1 en `texturas_2d_nuevas` (distorsion <= 1.08 + cabecera real Pillow).
  4. Separacion vertical `|dZ| >= 0.010 m` en pares solapables de `z_layers`.
  5. `assets_3d` registrados en `catalogo_assets_3d.json` con `verified_visual == True`
     (cero `box_placeholder`).
  6. `legacy_cleanup` nunca toca patrones protegidos (`M3_Vehiculo_Via_*`, `B1_*Rampa`, etc.).

Uso:
  python scripts/realismo/validar_spec_recinto.py \\
    --spec "04_Trabajo en equipo/spec_desur_plc_czgnb52.json" \\
    --out-json "04_Trabajo en equipo/00_Integracion_Final/gate0_spec_desur_plc.json"
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.sector_spec import (  # noqa: E402
    is_protected_object_name,
    is_simple_polygon_2d,
    load_normalized_spec,
    poly_area_signed_2d,
)

DEFAULT_SECTORES_JSON = REPO_ROOT / "04_Trabajo en equipo" / "sectores_escena.json"
DEFAULT_CATALOGO_ASSETS_JSON = REPO_ROOT / "04_Trabajo en equipo" / "catalogo_assets_3d.json"


def compute_aspect_distortion(
    width_px: int,
    height_px: int,
    quad_w_m: float,
    quad_h_m: float,
) -> float:
    """Factor de anamorfosis >= 1.0 entre relacion de pixeles y relacion metrica 3D."""
    if width_px <= 0 or height_px <= 0 or quad_w_m <= 0.0 or quad_h_m <= 0.0:
        return 1.0
    r_img = width_px / float(height_px)
    r_3d = quad_w_m / float(quad_h_m)
    return max(r_img / r_3d, r_3d / r_img)


def validate_spec_dict(
    spec_or_path: dict[str, Any] | str | Path,
    *,
    repo_root: Path = REPO_ROOT,
    sectores_cfg: dict[str, Any] | None = None,
    assets_catalog: dict[str, Any] | None = None,
    check_files: bool = True,
    max_aspect_distortion: float = 1.08,
    min_z_sep_m: float = 0.010,
) -> dict[str, Any]:
    """Ejecuta las 6 validaciones de Gate 0 y devuelve reporte estructurado."""
    nspec = load_normalized_spec(spec_or_path)
    errors: list[str] = []
    warnings: list[str] = []

    if sectores_cfg is None and DEFAULT_SECTORES_JSON.is_file():
        sectores_cfg = json.loads(DEFAULT_SECTORES_JSON.read_text(encoding="utf-8"))
    if assets_catalog is None and DEFAULT_CATALOGO_ASSETS_JSON.is_file():
        try:
            assets_catalog = json.loads(DEFAULT_CATALOGO_ASSETS_JSON.read_text(encoding="utf-8"))
        except Exception:
            assets_catalog = None

    # 1. Gobernanza y poligono
    gov_ok = True
    if not nspec["recinto_id"]:
        errors.append("GOV: falta recinto_id.")
        gov_ok = False
    if not nspec["collection_name"]:
        errors.append("GOV: falta collection_name.")
        gov_ok = False
    sec_map = (sectores_cfg or {}).get("sectores") or {}
    if sec_map and nspec["sector_destino"] not in sec_map:
        errors.append(f"GOV: sector_destino '{nspec['sector_destino']}' no existe en sectores_escena.json.")
        gov_ok = False
    poly = nspec["poligono_enu_m"]
    if len(poly) < 3 or not is_simple_polygon_2d(poly):
        errors.append("GOV: poligono_enu_m invalido (debe tener >=3 vertices, ser simple y de area > 0).")
        gov_ok = False

    # 2. Referencias verificadas
    refs = nspec["referencias_verificadas"]
    refs_ok = True
    sat_refs = list(refs.get("satelital") or [])
    photo_refs = list(refs.get("fotografias") or [])
    emblem_refs = list(refs.get("emblemas_oficiales") or [])
    if not sat_refs:
        errors.append("REFS: falta al menos 1 referencia satelital verificada.")
        refs_ok = False
    if not photo_refs:
        errors.append("REFS: falta al menos 1 fotografia local o fuente documental verificada.")
        refs_ok = False
    if check_files:
        for rel in sat_refs + photo_refs:
            p = Path(rel) if Path(rel).is_absolute() else (repo_root / rel)
            if not p.is_file():
                errors.append(f"REFS: archivo de referencia inexistente: {rel}")
                refs_ok = False
        for rel in emblem_refs:
            p = Path(rel) if Path(rel).is_absolute() else (repo_root / rel)
            if not p.is_file() or p.stat().st_size <= 5120:
                errors.append(f"REFS: emblema oficial faltante o vacio (<=5 KB): {rel}")
                refs_ok = False

    # 3. Texturas 2D: aspecto 1:1 y cabecera real Pillow
    tex_ok = True
    tex_checks: list[dict[str, Any]] = []
    for tx in nspec["texturas_2d_nuevas"]:
        fn = tx["archivo"]
        w, h = int(tx["width_px"]), int(tx["height_px"])
        qw, qh = float(tx["target_quad_w_m"]), float(tx["target_quad_h_m"])
        real_wh: list[int] | None = None
        if check_files and fn:
            tp = Path(fn) if Path(fn).is_absolute() else (repo_root / fn)
            if not tp.is_file():
                warnings.append(f"TEX2D: archivo aun no generado (pre-build): {fn}")
            else:
                try:
                    from PIL import Image

                    with Image.open(tp) as im:
                        real_wh = [int(im.size[0]), int(im.size[1])]
                    if w > 0 and h > 0 and (real_wh[0] != w or real_wh[1] != h):
                        errors.append(
                            f"TEX2D: dimensiones reales de {fn} ({real_wh[0]}x{real_wh[1]}) "
                            f"difieren del spec ({w}x{h})."
                        )
                        tex_ok = False
                    w, h = real_wh[0], real_wh[1]
                except Exception as exc:
                    errors.append(f"TEX2D: no se pudo leer cabecera Pillow de {fn}: {exc}")
                    tex_ok = False
        dist = compute_aspect_distortion(w, h, qw, qh)
        if qw > 0.0 and qh > 0.0 and dist > max_aspect_distortion:
            errors.append(
                f"TEX2D: distorsion excesiva en {fn} ({w}x{h} vs {qw:.2f}x{qh:.2f} m -> "
                f"{dist:.3f}x > {max_aspect_distortion:.2f}x)."
            )
            tex_ok = False
        tex_checks.append(
            {
                "archivo": fn,
                "width_px": w,
                "height_px": h,
                "quad_m": [qw, qh],
                "distortion": round(dist, 4),
                "ok": (qw <= 0.0 or qh <= 0.0 or dist <= max_aspect_distortion),
            }
        )

    # 4. Separacion Z anti-Z-fighting
    z_ok = True
    z_layers = nspec["z_layers"]
    for i in range(len(z_layers)):
        a = z_layers[i]
        for j in range(i + 1, len(z_layers)):
            b = z_layers[j]
            if not (a.get("solapable", False) or b.get("solapable", False)):
                continue
            pair_group_a = a.get("grupo_solape", "")
            pair_group_b = b.get("grupo_solape", "")
            if pair_group_a and pair_group_b and pair_group_a != pair_group_b:
                continue
            dz = abs(float(a["z_top_m"]) - float(b["z_top_m"]))
            if dz < min_z_sep_m - 1e-6:
                errors.append(
                    f"Z_LAYER: separacion insuficiente entre '{a.get('id')}' ({a['z_top_m']}) "
                    f"y '{b.get('id')}' ({b['z_top_m']}): |dZ|={dz*1000:.1f} mm < {min_z_sep_m*1000:.1f} mm."
                )
                z_ok = False

    # 5. Assets 3D contra catalogo y politica cero box_placeholder
    assets_ok = True
    cat_assets = (assets_catalog or {}).get("assets") or {}
    existing_tpls = set(nspec["plantillas_existentes_maestro"])
    for it in nspec["assets_3d"]:
        if isinstance(it, str):
            aid = it
            tipo = "library"
        else:
            aid = str(it.get("asset_id") or it.get("id") or "")
            tipo = str(it.get("tipo") or "library").lower()
        if "box_placeholder" in tipo or "placeholder" in tipo:
            errors.append(f"ASSET3D: prohibido '{tipo}' en '{aid}' (politica Cero Cajas Placeholder).")
            assets_ok = False
            continue
        if aid.startswith(("_Tpl_", "Tpl_")) and aid in existing_tpls:
            continue
        if aid not in cat_assets:
            errors.append(f"ASSET3D: '{aid}' no existe en catalogo_assets_3d.json ni en plantillas_existentes_maestro.")
            assets_ok = False
            continue
        if not bool(cat_assets[aid].get("verified_visual", False)):
            errors.append(f"ASSET3D: '{aid}' no tiene verified_visual=true en catalogo_assets_3d.json.")
            assets_ok = False

    # 6. Proteccion de vecinos en legacy_cleanup
    legacy_ok = True
    lc = nspec["legacy_cleanup"]
    for nm in list(lc["remove"]) + list(lc["hide"]) + [str(r["nombre"]) for r in lc["relocate"]]:
        if is_protected_object_name(nm):
            errors.append(f"PROTECTED: legacy_cleanup referencia objeto protegido '{nm}'.")
            legacy_ok = False

    checks = {
        "governance_and_polygon": gov_ok,
        "references_verified": refs_ok,
        "textures_2d_aspect": tex_ok,
        "z_layers_clearance": z_ok,
        "assets_3d_catalog": assets_ok,
        "legacy_cleanup_safe": legacy_ok,
    }
    passed = all(checks.values()) and not errors
    return {
        "gate": "GATE_0_SPEC",
        "recinto_id": nspec["recinto_id"],
        "collection_name": nspec["collection_name"],
        "sector_destino": nspec["sector_destino"],
        "polygon_area_m2": round(abs(poly_area_signed_2d(poly)), 2),
        "checks": checks,
        "textures_2d_checks": tex_checks,
        "warnings": warnings,
        "errors": errors,
        "verdict": "PASS" if passed else "FAIL",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Gate 0: Validador pre-build de spec_<recinto>.json.")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out-json", default="")
    ap.add_argument("--sectores-json", default="")
    ap.add_argument("--catalog-json", default="")
    ap.add_argument("--skip-file-checks", action="store_true")
    args = ap.parse_args()

    sec_cfg = json.loads(Path(args.sectores_json).read_text(encoding="utf-8")) if args.sectores_json else None
    cat_cfg = json.loads(Path(args.catalog_json).read_text(encoding="utf-8")) if args.catalog_json else None
    rep = validate_spec_dict(
        Path(args.spec),
        repo_root=REPO_ROOT,
        sectores_cfg=sec_cfg,
        assets_catalog=cat_cfg,
        check_files=not args.skip_file_checks,
    )
    if args.out_json:
        out_p = Path(args.out_json)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[GATE0] {rep['recinto_id']} verdict={rep['verdict']} errors={len(rep['errors'])} warnings={len(rep['warnings'])}", flush=True)
    for err in rep["errors"]:
        print(f"  [ERROR] {err}", flush=True)
    for warn in rep["warnings"]:
        print(f"  [WARN] {warn}", flush=True)
    return 0 if rep["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
