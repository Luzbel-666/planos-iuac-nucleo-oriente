#!/usr/bin/env python3
"""
scripts/realismo/inventariar_migracion_assets.py

Auditoria no destructiva de `escenas/assets/models/` y migracion opcional del
nucleo reutilizable a `escenas/assets/library/` (`Asset Ready v1`) sin borrar
archivos legacy.

Uso:
  python scripts/realismo/inventariar_migracion_assets.py [--migrate-core]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
MODELS_DIR = REPO_ROOT / "escenas" / "assets" / "models"
OUT_JSON = REPO_ROOT / "04_Trabajo en equipo" / "00_Integracion_Final" / "inventario_migracion_assets.json"
SANITIZER = REPO_ROOT / "scripts" / "realismo" / "sanear_asset_libreria.py"
UUID_DIR_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)

CORE_MIGRATIONS: list[dict[str, Any]] = [
    {"rel": "desur_plc/desur_tpl_pickup_hilux.blend", "id": "veh_pickup_hilux_gnb", "cat": "vehicles", "len": 5.35, "tris": 70000, "strip": True, "src": "BlenderKit Free — Ford Raptor 2020", "tags": "vehiculo,pickup,gnb,desur"},
    {"rel": "desur_plc/desur_tpl_tactical_4x4.blend", "id": "veh_tactical_4x4_gnb", "cat": "vehicles", "len": 5.25, "tris": 45000, "strip": True, "src": "BlenderKit Free — 1986 Chevy M1009", "tags": "vehiculo,4x4,gnb,desur"},
    {"rel": "desur_plc/desur_tpl_armored_4x4.blend", "id": "veh_armored_4x4_gnb", "cat": "vehicles", "len": 5.55, "tris": 95000, "strip": True, "src": "BlenderKit Free — Off-Road 4x4 armor", "tags": "vehiculo,blindado,gnb,desur"},
    {"rel": "desur_plc/desur_tpl_apc_ballena.blend", "id": "veh_apc_ballena_gnb", "cat": "vehicles", "len": 7.45, "tris": 145000, "strip": True, "src": "BlenderKit Free — Armored APC 8x8", "tags": "vehiculo,apc,ballena,gnb,desur"},
    {"rel": "desur_plc/desur_tpl_troop_truck.blend", "id": "veh_troop_truck_gnb", "cat": "vehicles", "len": 7.79, "tris": 85000, "strip": True, "src": "BlenderKit Free — Freightliner FL70 + box", "tags": "vehiculo,camion,tropa,gnb,desur"},
    {"rel": "planta_alta/outdoor_ac_unit.blend", "id": "hvac_outdoor_split_unit", "cat": "hvac_industrial", "len": 0.92, "tris": 15000, "strip": False, "max_tex": 512, "src": "Local sanitized outdoor AC unit", "tags": "hvac,split,ac"},
    {"rel": "hvac_azotea_l8/bk_chiller_3fan/bk_chiller_3fan.glb", "id": "hvac_chiller_3fan", "cat": "hvac_industrial", "len": 3.20, "tris": 25000, "strip": False, "max_tex": 512, "src": "BlenderKit Free — Industrial 3-fan chiller (L8)", "tags": "hvac,chiller,industrial,azotea"},
    {"rel": "hvac_azotea_l8/bk_vertical_hvac/bk_vertical_hvac.glb", "id": "hvac_vertical_unit", "cat": "hvac_industrial", "len": 1.85, "tris": 25000, "strip": False, "max_tex": 512, "src": "BlenderKit Free — Vertical HVAC unit (L8)", "tags": "hvac,vertical,industrial,azotea"},
    {"rel": "area_deportiva/shade_tree_a_png.glb", "id": "veg_shade_tree_a", "cat": "vegetation_tropical", "len": 8.0, "tris": 45000, "strip": False, "max_tex": 1024, "src": "Poly Haven / local shade tree A", "tags": "arbol,sombra,vegetacion"},
    {"rel": "area_deportiva/palm_tree_a.blend", "id": "veg_palm_tree_a", "cat": "vegetation_tropical", "len": 9.5, "tris": 45000, "strip": False, "max_tex": 1024, "src": "Local palm tree A", "tags": "palma,vegetacion,tropical"},
    {"rel": "area_deportiva/shrub_bush.blend", "id": "veg_shrub_bush", "cat": "vegetation_tropical", "len": 1.6, "tris": 25000, "strip": False, "max_tex": 512, "src": "Local shrub bush", "tags": "arbusto,vegetacion"},
    {"rel": "recepcion_bk/bk_dell_monitor_24.blend", "id": "office_dell_monitor_24", "cat": "interior_office_edu", "len": 0.56, "tris": 12000, "strip": False, "max_tex": 512, "src": "BlenderKit — Dell Monitor 24 (sanitized SUBSURF=0)", "tags": "monitor,oficina,recepcion"},
    {"rel": "recepcion_bk/bk_ip_phone_white_png.glb", "id": "office_ip_phone_white", "cat": "interior_office_edu", "len": 0.22, "tris": 8000, "strip": False, "max_tex": 512, "src": "BlenderKit — IP Phone (sanitized <=512px)", "tags": "telefono,oficina,recepcion"},
]


def scan_models_dir() -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    folders: set[str] = set()
    uuid_dirs: list[str] = []
    total_bytes = 0
    flagged_webp = 0
    flagged_exr = 0
    flagged_raw = 0
    for p in sorted(MODELS_DIR.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(MODELS_DIR).as_posix()
        top_dir = rel.split("/")[0] if "/" in rel else ""
        if top_dir:
            folders.add(top_dir)
        sz = p.stat().st_size
        total_bytes += sz
        issues: list[str] = []
        if UUID_DIR_RE.search(rel):
            issues.append("uuid_folder")
        if "/raw/" in f"/{rel}":
            issues.append("raw_download")
            flagged_raw += 1
        if p.suffix.lower() == ".webp":
            issues.append("webp")
            flagged_webp += 1
        if p.suffix.lower() == ".exr":
            issues.append("exr")
            flagged_exr += 1
        files.append({"rel": rel, "ext": p.suffix.lower(), "bytes": sz, "issues": issues})
    for d in sorted(MODELS_DIR.iterdir()):
        if d.is_dir() and UUID_DIR_RE.search(d.name):
            uuid_dirs.append(d.name)
    return {
        "schema_version": "1.0",
        "fecha": time.strftime("%Y-%m-%d"),
        "models_root": "escenas/assets/models",
        "total_files": len(files),
        "total_mb": round(total_bytes / 1048576.0, 2),
        "top_level_folders_count": len(folders),
        "uuid_folders": uuid_dirs,
        "flagged_counts": {"webp": flagged_webp, "exr": flagged_exr, "raw": flagged_raw},
        "files": files,
    }


def migrate_core_assets(render_previews: bool = True, skip_existing: bool = False) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    lib_root = REPO_ROOT / "escenas" / "assets" / "library"
    for item in CORE_MIGRATIONS:
        src = MODELS_DIR / item["rel"]
        if not src.is_file():
            results.append({"id": item["id"], "status": "MISSING_SOURCE", "src": item["rel"]})
            continue
        dst_blend = lib_root / item["cat"] / f"tpl_{item['id']}.blend"
        if skip_existing and dst_blend.is_file():
            results.append({"id": item["id"], "status": "SKIPPED_EXISTS", "src": item["rel"]})
            continue
        cmd = [
            sys.executable, str(SANITIZER),
            "--input", str(src),
            "--asset-id", item["id"],
            "--category", item["cat"],
            "--target-length-m", str(item["len"]),
            "--max-tris", str(item["tris"]),
            "--source", item["src"],
            "--tags", item["tags"],
            "--register-catalog",
            "--preview-cpu",
        ]
        if item.get("strip"):
            cmd.append("--strip-images")
        if item.get("max_tex"):
            cmd.extend(["--max-tex-px", str(item["max_tex"])])
        if render_previews:
            cmd.append("--render-preview")
        print(f"[MIGRATE_CORE] {item['id']} <- {item['rel']} ...", flush=True)
        res = subprocess.run(cmd)
        results.append({"id": item["id"], "status": "OK" if res.returncode == 0 else f"ERR_{res.returncode}", "src": item["rel"]})
    return results


def main() -> int:
    ap = argparse.ArgumentParser(description="Audita escenas/assets/models y migra nucleo a scenes/assets/library.")
    ap.add_argument("--out-json", default=str(OUT_JSON))
    ap.add_argument("--migrate-core", action="store_true")
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--no-previews", action="store_true")
    args = ap.parse_args()

    inv = scan_models_dir()
    if args.migrate_core:
        inv["core_migration"] = migrate_core_assets(
            render_previews=not args.no_previews,
            skip_existing=bool(args.skip_existing),
        )
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(inv, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[INV_ASSETS] files={inv['total_files']} mb={inv['total_mb']} folders={inv['top_level_folders_count']} uuid={len(inv['uuid_folders'])} -> {out_p.name}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
