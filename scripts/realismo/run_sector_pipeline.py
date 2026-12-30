#!/usr/bin/env python3
"""
scripts/realismo/run_sector_pipeline.py

Orquestador declarativo del Flujo Modular v2 (L11+) en 3 fases:
  1) `init-sandbox`:    Gate 0 (validar_spec_recinto.py) + crear_sandbox_recinto.py
  2) `iterate-local`:   Build en sandbox (<30 s) + Gate 3B + Gate 3.5 EEVEE/Cycles CPU (0 CU)
  3) `promote-to-master`: merge atomico -> sectores -> export incremental tex_base_shared
                          -> Gate 2 Vialidad (8/8) -> Gate 3 memoria -> sync delta Drive

Soporta `--dry-run` y escribe trazabilidad JSON en:
  `04_Trabajo en equipo/00_Integracion_Final/trace_sector_<recinto>.json`
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.paths import resolve_blender_bin  # noqa: E402
from iuac_core.sector_spec import load_normalized_spec  # noqa: E402


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _md5_if_exists(path: Path | None) -> str:
    if path is None or not path.is_file():
        return ""
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _run_step(name: str, cmd: list[str], dry_run: bool) -> dict[str, Any]:
    cmd_str = " ".join(f'"{c}"' if " " in c else c for c in cmd)
    print(f"[SECTOR_PIPE] {'[DRY-RUN] ' if dry_run else ''}STEP {name}: {cmd_str}", flush=True)
    if dry_run:
        return {"step": name, "cmd": cmd, "returncode": 0, "elapsed_s": 0.0, "dry_run": True}
    t0 = time.time()
    rc = subprocess.run(cmd).returncode
    dt = round(time.time() - t0, 2)
    print(f"[SECTOR_PIPE] DONE {name}: rc={rc} elapsed={dt}s", flush=True)
    return {"step": name, "cmd": cmd, "returncode": rc, "elapsed_s": dt, "dry_run": False}


def main() -> int:
    ap = argparse.ArgumentParser(description="Runner declarativo del flujo modular v2 por sector.")
    ap.add_argument("--phase", required=True, choices=["init-sandbox", "iterate-local", "promote-to-master"])
    ap.add_argument("--spec", required=True)
    ap.add_argument("--master", default="")
    ap.add_argument("--sandbox-blend", default="")
    ap.add_argument("--sandbox-built", default="")
    ap.add_argument("--build-script", default="")
    ap.add_argument("--release-id", default="")
    ap.add_argument("--output", default="")
    ap.add_argument("--shared-tex-dir", default="escenas/trabajo/00_realismo/render_pkg_t4/tex_base_shared")
    ap.add_argument("--precheck-out-dir", default="")
    ap.add_argument("--sync-drive", action="store_true")
    ap.add_argument("--low-bandwidth-colab", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    spec_path = Path(args.spec).resolve()
    spec = load_normalized_spec(spec_path)
    recinto_id = str(spec["recinto_id"]).lower()
    sandbox_base = Path(args.sandbox_blend) if args.sandbox_blend else (REPO_ROOT / "escenas" / "trabajo" / "01_sandboxes" / f"sandbox_{recinto_id}.blend")
    sandbox_built = Path(args.sandbox_built) if args.sandbox_built else (REPO_ROOT / "escenas" / "trabajo" / "01_sandboxes" / f"sandbox_{recinto_id}_built.blend")
    precheck_dir = Path(args.precheck_out_dir) if args.precheck_out_dir else (REPO_ROOT / "renders" / "trabajo" / "00_realismo_qa" / f"{recinto_id}_precheck_local")
    precheck_json = precheck_dir / "precheck_local_report.json"
    integ_dir = REPO_ROOT / "04_Trabajo en equipo" / "00_Integracion_Final"
    integ_dir.mkdir(parents=True, exist_ok=True)
    trace_path = integ_dir / f"trace_sector_{recinto_id}.json"
    pkg_dir = REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4"
    blender_bin = str(resolve_blender_bin(version="3.6"))
    py = sys.executable

    steps_plan: list[tuple[str, list[str]]] = []
    if args.phase == "init-sandbox":
        if not args.master:
            raise SystemExit("--master es obligatorio para --phase init-sandbox")
        steps_plan = [
            ("gate0_validar_spec", [
                py, str(REPO_ROOT / "scripts" / "realismo" / "validar_spec_recinto.py"),
                "--spec", str(spec_path),
                "--out-json", str(integ_dir / f"gate0_spec_{recinto_id}.json"),
            ]),
            ("crear_sandbox", [
                py, str(REPO_ROOT / "scripts" / "realismo" / "crear_sandbox_recinto.py"),
                "--master", str(Path(args.master)),
                "--spec", str(spec_path),
                "--shared-tex-dir", str(REPO_ROOT / args.shared_tex_dir),
                "--out-blend", str(sandbox_base),
                "--report-json", str(sandbox_base.with_name(f"{sandbox_base.stem}_manifest.json")),
            ]),
        ]
    elif args.phase == "iterate-local":
        if args.build_script:
            steps_plan.append(("build_recinto_en_sandbox", [
                py, str(Path(args.build_script)),
                "--input", str(sandbox_base),
                "--output", str(sandbox_built),
                "--spec", str(spec_path),
            ]))
        target_sb = sandbox_built if args.build_script or sandbox_built.is_file() else sandbox_base
        steps_plan.append(("gate3b_auditar_calidad_recinto", [
            blender_bin, "-b", "--factory-startup", str(target_sb),
            "--python-exit-code", "1",
            "--python", str(REPO_ROOT / "scripts" / "realismo" / "auditar_calidad_recinto.py"),
            "--", "--spec", str(spec_path),
            "--out-json", str(precheck_dir / "gate3b_calidad_recinto.json"),
            "--strict",
        ]))
        steps_plan.append(("gate3_5_precheck_visual_local", [
            py, str(REPO_ROOT / "scripts" / "realismo" / "precheck_visual_local_eevee.py"),
            "--blend", str(target_sb),
            "--spec", str(spec_path),
            "--out-dir", str(precheck_dir),
            "--diagnostic-overlay",
            "--strict",
        ]))
    else:
        if not args.master or not args.output or not args.release_id:
            raise SystemExit("--master, --output y --release-id son obligatorios para --phase promote-to-master")
        out_master = Path(args.output)
        rel_id = str(args.release_id).strip()
        rel_unpacked = pkg_dir / "releases" / f"{rel_id}_UNPACKED.blend"
        steps_plan = [
            ("merge_atomico_al_maestro", [
                py, str(REPO_ROOT / "scripts" / "realismo" / "integrar_modulo_en_maestro.py"),
                "--master", str(Path(args.master)),
                "--sandbox-blend", str(sandbox_built),
                "--spec", str(spec_path),
                "--precheck-json", str(precheck_json),
                "--output", str(out_master),
                "--report-json", str(integ_dir / f"merge_{recinto_id}.json"),
            ]),
            ("organizar_sectores_y_viewlayers", [
                blender_bin, "-b", "--factory-startup", str(out_master),
                "--python-exit-code", "1",
                "--python", str(REPO_ROOT / "scripts" / "realismo" / "organizar_sectores_y_viewlayers_maestro.py"),
                "--", "--input", str(out_master), "--output", str(out_master),
                "--allow-overwrite",
            ]),
            ("exportar_paquete_incremental", [
                py, str(REPO_ROOT / "scripts" / "realismo" / "exportar_paquete_render_t4.py"),
                "--input", str(out_master),
                "--out-dir", str(pkg_dir),
                "--shared-tex-dir", str(REPO_ROOT / args.shared_tex_dir),
                "--release-id", rel_id,
            ]),
            ("gate2_vialidad_8_8", [
                blender_bin, "-b", "--factory-startup", str(rel_unpacked),
                "--python-exit-code", "1",
                "--python", str(REPO_ROOT / "scripts" / "realismo" / "validar_gate_vialidad_svbc.py"),
                "--", "--out-json", str(integ_dir / f"gate2_vialidad_{rel_id}.json"),
                "--out-md", str(integ_dir / f"gate2_vialidad_{rel_id}.md"),
            ]),
            ("gate3_auditar_memoria_t4", [
                blender_bin, "-b", "--factory-startup", str(rel_unpacked),
                "--python-exit-code", "1",
                "--python", str(REPO_ROOT / "scripts" / "realismo" / "auditar_memoria_t4.py"),
                "--", "--expect-unpacked", "--enforce-gate3",
                "--out-json", str(integ_dir / f"gate3_memoria_{rel_id}.json"),
            ]),
        ]
        if args.sync_drive:
            steps_plan.append(("sync_drive_incremental", [
                py, str(REPO_ROOT / "scripts" / "realismo" / "sincronizar_drive_incremental.py"),
                "--targets", "render_pkg_shared,library,qa_reports,ssot",
                "--release-id", rel_id,
                "--verify-hash",
            ]))
            steps_plan.append(("verify_drive_hash_lock", [
                py, str(REPO_ROOT / "scripts" / "realismo" / "colab_drive_bridge.py"),
                "--verify-drive-hash",
                "--release-id", rel_id,
            ]))

    t_all = time.time()
    executed: list[dict[str, Any]] = []
    verdict = "PASS"
    in_md5 = _md5_if_exists(Path(args.master)) if (args.master and not args.dry_run) else ""
    for step_name, cmd in steps_plan:
        res = _run_step(step_name, cmd, dry_run=bool(args.dry_run))
        executed.append(res)
        if res["returncode"] != 0:
            verdict = "FAIL"
            break

    out_md5 = _md5_if_exists(Path(args.output)) if (args.output and not args.dry_run and verdict == "PASS") else ""
    trace = {
        "schema_version": "1.0",
        "recinto_id": recinto_id,
        "phase": args.phase,
        "dry_run": bool(args.dry_run),
        "timestamp_utc": _utc_now_iso(),
        "spec_path": str(spec_path),
        "input_md5": in_md5,
        "output_md5": out_md5,
        "verdict": verdict,
        "total_elapsed_s": round(time.time() - t_all, 2),
        "steps": executed,
    }
    if not args.dry_run:
        trace_path.write_text(json.dumps(trace, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[SECTOR_PIPE] Trace guardado -> {trace_path} | verdict={verdict}", flush=True)
    else:
        print(f"[SECTOR_PIPE] DRY-RUN OK ({len(executed)} pasos) | verdict={verdict}", flush=True)
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
