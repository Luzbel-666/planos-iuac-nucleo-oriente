#!/usr/bin/env python3
"""Runner CLI declarativo del pipeline maestro IUAC / SVBC (`04_Trabajo en equipo/pipeline_maestro.json`).

Soporta ejecución parcial (`--from-stage`, `--to-stage`), simulación (`--dry-run`) y registro
de trazabilidad MD5 / tamaño / duración por etapa en JSON. Jamás sobrescribe maestros protegidos.

Ejemplos:
    python scripts/build_master_pipeline.py --dry-run
    python scripts/build_master_pipeline.py --input copia_base.blend --output salida_09r.blend \\
        --from-stage integrar_pb_02b_y_fachada_34v --to-stage validar_gate_vialidad_svbc
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from iuac_core.mesh_ops import DEFAULT_PROTECTED_BLENDS  # noqa: E402
from iuac_core.paths import resolve_blender_bin, resolve_project_root  # noqa: E402

DEFAULT_MANIFEST = REPO_ROOT / "04_Trabajo en equipo" / "pipeline_maestro.json"


def compute_md5(path: Path, chunk_size: int = 4 * 1024 * 1024) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        while True:
            buf = fh.read(chunk_size)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def load_manifest(manifest_path: Path) -> dict[str, Any]:
    if not manifest_path.is_file():
        raise FileNotFoundError(f"No existe el manifiesto: {manifest_path}")
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if "etapas" not in data or not isinstance(data["etapas"], list) or not data["etapas"]:
        raise ValueError(f"Manifiesto inválido (falta lista 'etapas'): {manifest_path}")
    return data


def slice_stages(
    stages: list[dict[str, Any]],
    from_stage: str | None,
    to_stage: str | None,
) -> list[dict[str, Any]]:
    ids = [s["id"] for s in stages]
    start_idx = 0
    end_idx = len(stages) - 1
    if from_stage:
        if from_stage not in ids:
            raise ValueError(f"--from-stage '{from_stage}' no existe. Opciones: {', '.join(ids)}")
        start_idx = ids.index(from_stage)
    if to_stage:
        if to_stage not in ids:
            raise ValueError(f"--to-stage '{to_stage}' no existe. Opciones: {', '.join(ids)}")
        end_idx = ids.index(to_stage)
    if start_idx > end_idx:
        raise ValueError(f"Rango inválido: '{from_stage}' está después de '{to_stage}'.")
    return stages[start_idx : end_idx + 1]


def build_stage_command(
    stage: dict[str, Any],
    *,
    project_root: Path,
    blender_bin: Path,
    current_input: Path,
    stage_output: Path | None,
    trace_dir: Path,
) -> list[str]:
    stype = stage["tipo"]
    script_rel = stage.get("script")
    script_path = (project_root / script_rel) if script_rel else None
    fmt_ctx = {
        "input": str(current_input),
        "output": str(stage_output) if stage_output is not None else "",
        "trace_dir": str(trace_dir),
    }
    extra_args = [tok.format(**fmt_ctx) for tok in stage.get("args_template", [])]

    if stype == "copy_input":
        return ["<COPY>", str(current_input), str(stage_output)]
    if stype == "blender_env_workspace":
        assert script_path is not None
        return [
            str(blender_bin),
            "--background",
            str(current_input),
            "--python-exit-code",
            "1",
            "--python",
            str(script_path),
        ]
    if stype in ("blender_cli", "blender_validate"):
        assert script_path is not None
        cmd = [
            str(blender_bin),
            "--background",
            str(current_input),
            "--python-exit-code",
            "1",
            "--python",
            str(script_path),
        ]
        if extra_args:
            cmd.extend(["--", *extra_args])
        return cmd
    if stype == "python_cli":
        assert script_path is not None
        return [sys.executable, str(script_path), *extra_args]
    raise ValueError(f"Tipo de etapa desconocido '{stype}' en '{stage['id']}'.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Ejecuta o simula el pipeline maestro declarativo IUAC / SVBC."
    )
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="Ruta a pipeline_maestro.json.")
    parser.add_argument("--project-root", type=Path, default=None, help="Override de raíz del repo.")
    parser.add_argument("--blender-bin", type=Path, default=None, help="Override de binario Blender 3.6.23 LTS.")
    parser.add_argument("--input", type=Path, default=None, help="Archivo .blend de entrada inicial.")
    parser.add_argument("--output", type=Path, default=None, help="Archivo .blend final de salida.")
    parser.add_argument("--work-dir", type=Path, default=None, help="Directorio temporal para artefactos intermedios.")
    parser.add_argument("--pb-02b", type=Path, default=None, help="Ruta a 02B_PB_Ala_Este_Modificada_Optimizada.blend.")
    parser.add_argument("--from-stage", default=None, help="ID de etapa inicial.")
    parser.add_argument("--to-stage", default=None, help="ID de etapa final.")
    parser.add_argument("--trace-json", type=Path, default=None, help="Salida JSON de trazabilidad.")
    parser.add_argument("--dry-run", action="store_true", help="Muestra las etapas y comandos sin ejecutar.")
    args = parser.parse_args(argv)

    project_root = resolve_project_root(args.project_root)
    blender_bin = resolve_blender_bin(args.blender_bin, version="3.6")
    manifest = load_manifest(args.manifest.expanduser().resolve())
    selected = slice_stages(manifest["etapas"], args.from_stage, args.to_stage)

    if args.output is not None and args.output.name in DEFAULT_PROTECTED_BLENDS:
        print(
            f"[ERROR] Seguridad: --output '{args.output.name}' es un maestro protegido. "
            "Usa una ruta de salida separada.",
            file=sys.stderr,
        )
        return 2

    work_dir = args.work_dir.expanduser().resolve() if args.work_dir else (
        Path(tempfile.gettempdir()) / "iuac_master_pipeline"
    )
    trace_dir = args.trace_json.parent.resolve() if args.trace_json else (work_dir / "trace")
    default_input = project_root / manifest["etapas"][0]["input_default"]
    current_input = args.input.expanduser().resolve() if args.input else default_input

    print(f"=== Pipeline Maestro: {manifest['nombre']} ===")
    print(f"Manifiesto:   {args.manifest}")
    print(f"Project Root: {project_root}")
    print(f"Blender 3.6:  {blender_bin}")
    print(f"Etapas ({len(selected)}): {' -> '.join(s['id'] for s in selected)}")
    print(f"Modo:         {'DRY-RUN' if args.dry_run else 'EJECUCIÓN REAL'}\n")

    last_producing_idx = max(
        (i for i, s in enumerate(selected) if s.get("output_default")),
        default=-1,
    )

    trace_records: list[dict[str, Any]] = []
    if args.dry_run:
        sim_input = current_input
        for idx, stage in enumerate(selected):
            script_rel = stage.get("script")
            script_exists = True if not script_rel else (project_root / script_rel).is_file()
            out_name = stage.get("output_default")
            if out_name:
                if idx == last_producing_idx and args.output is not None:
                    stage_out = args.output.expanduser().resolve()
                else:
                    stage_out = work_dir / out_name
            else:
                stage_out = None

            cmd = build_stage_command(
                stage,
                project_root=project_root,
                blender_bin=blender_bin,
                current_input=sim_input,
                stage_output=stage_out,
                trace_dir=trace_dir,
            )
            status_tag = "OK" if script_exists else ("PENDIENTE_EXT" if stage.get("optional_if_missing") else "FALTA")
            print(f"[{stage['orden']}] {stage['id']} ({stage['tipo']} | owner={stage.get('owner', '-')} | script={status_tag})")
            print(f"    {stage['descripcion']}")
            if cmd[0] == "<COPY>":
                print(f"    cmd: COPY {cmd[1]} -> {cmd[2]}")
            else:
                print(f"    cmd: {shlex.join(cmd)}")
            trace_records.append(
                {
                    "id": stage["id"],
                    "orden": stage["orden"],
                    "script": script_rel,
                    "script_status": status_tag,
                    "command": cmd,
                }
            )
            if stage_out is not None:
                sim_input = stage_out

        if args.trace_json:
            args.trace_json.parent.mkdir(parents=True, exist_ok=True)
            args.trace_json.write_text(
                json.dumps(
                    {
                        "dry_run": True,
                        "manifest": str(args.manifest),
                        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                        "stages": trace_records,
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        print("\n[DRY-RUN OK] Todas las etapas resueltas correctamente.")
        return 0

    work_dir.mkdir(parents=True, exist_ok=True)
    trace_dir.mkdir(parents=True, exist_ok=True)

    for idx, stage in enumerate(selected):
        sid = stage["id"]
        script_rel = stage.get("script")
        script_path = (project_root / script_rel) if script_rel else None
        if script_path is not None and not script_path.is_file():
            if stage.get("optional_if_missing"):
                print(f"[SKIP] {sid}: script opcional aún no integrado ({script_rel}).")
                trace_records.append({"id": sid, "status": "SKIPPED_MISSING_OPTIONAL", "script": script_rel})
                continue
            print(f"[ERROR] Falta script obligatorio para etapa '{sid}': {script_path}", file=sys.stderr)
            return 2

        if not current_input.is_file():
            print(f"[ERROR] No existe entrada '{current_input}' para etapa '{sid}'.", file=sys.stderr)
            return 2

        out_name = stage.get("output_default")
        if out_name:
            if idx == last_producing_idx and args.output is not None:
                stage_out = args.output.expanduser().resolve()
            else:
                stage_out = work_dir / out_name
        else:
            stage_out = None

        t0 = time.perf_counter()
        if stage["tipo"] == "copy_input":
            assert stage_out is not None
            stage_out.parent.mkdir(parents=True, exist_ok=True)
            tmp_copy = stage_out.with_name(f"{stage_out.stem}.tmp{stage_out.suffix}")
            shutil.copy2(current_input, tmp_copy)
            tmp_copy.replace(stage_out)
            rc = 0
        elif stage["tipo"] == "blender_env_workspace":
            assert stage_out is not None and script_path is not None
            with tempfile.TemporaryDirectory(prefix="iuac_envws_") as tmp_ws:
                ws_real = Path(tmp_ws) / "escenas" / "trabajo" / "00_realismo"
                ws_real.mkdir(parents=True, exist_ok=True)
                ws_maestro = ws_real / "09_MAESTRO_REALISMO.blend"
                shutil.copy2(current_input, ws_maestro)
                pb_src = args.pb_02b or (
                    project_root / "escenas" / "trabajo" / "00_realismo" / "02B_PB_Ala_Este_Modificada_Optimizada.blend"
                )
                if pb_src.is_file():
                    shutil.copy2(pb_src, ws_real / "02B_PB_Ala_Este_Modificada_Optimizada.blend")
                else:
                    print(f"[ERROR] Falta 02B requerido para '{sid}': {pb_src}", file=sys.stderr)
                    return 2
                env = os.environ.copy()
                env["IUAC_PROJECT_ROOT"] = str(tmp_ws)
                cmd = build_stage_command(
                    stage,
                    project_root=project_root,
                    blender_bin=blender_bin,
                    current_input=ws_maestro,
                    stage_output=stage_out,
                    trace_dir=trace_dir,
                )
                print(f"[RUN] {sid}: {shlex.join(cmd)}", flush=True)
                rc = subprocess.run(cmd, env=env).returncode
                if rc == 0:
                    stage_out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(ws_maestro), str(stage_out))
        else:
            cmd = build_stage_command(
                stage,
                project_root=project_root,
                blender_bin=blender_bin,
                current_input=current_input,
                stage_output=stage_out,
                trace_dir=trace_dir,
            )
            print(f"[RUN] {sid}: {shlex.join(cmd)}", flush=True)
            rc = subprocess.run(cmd).returncode

        elapsed_s = round(time.perf_counter() - t0, 2)
        rec: dict[str, Any] = {
            "id": sid,
            "orden": stage["orden"],
            "script": script_rel,
            "return_code": rc,
            "elapsed_s": elapsed_s,
            "status": "PASS" if rc == 0 else "FAIL",
        }
        if stage_out is not None and stage_out.is_file():
            sz = stage_out.stat().st_size
            rec["output"] = str(stage_out)
            rec["size_bytes"] = sz
            rec["size_mb"] = round(sz / (1024 * 1024), 2)
            rec["md5"] = compute_md5(stage_out)
            current_input = stage_out
        trace_records.append(rec)

        if rc != 0:
            print(f"[FAIL] Etapa '{sid}' terminó con código {rc} tras {elapsed_s}s.", file=sys.stderr)
            break
        print(f"[OK] {sid} en {elapsed_s}s", flush=True)

    trace_path = args.trace_json or (trace_dir / "pipeline_trace.json")
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    trace_payload = {
        "dry_run": False,
        "manifest": str(args.manifest),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "stages": trace_records,
    }
    trace_path.write_text(json.dumps(trace_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[TRACE] Guardado: {trace_path}")
    return 0 if all(r.get("status") in ("PASS", "SKIPPED_MISSING_OPTIONAL") for r in trace_records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
