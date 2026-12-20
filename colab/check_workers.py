#!/usr/bin/env python3
"""
colab/check_workers.py

Monitor de solo lectura para los workers Colab (Javier / Armando / otros) y el
estado de la cola QA en `renders/trabajo/`.

No modifica ni crea ningún archivo.

Uso:
    python colab/check_workers.py
    python colab/check_workers.py --trabajo-dir "G:\\Mi unidad\\Planos IUAC\\renders\\trabajo"
    python colab/check_workers.py --stale-seconds 180 --json
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MODULES: list[tuple[str, str]] = [
    ("M1", "M1_qa"),
    ("M2", "M2_qa"),
    ("M3", "M3_qa"),
    ("M4", "M4_qa"),
    ("INT_A", "00_int_a_m1_m2_qa"),
    ("INT_B", "00_int_b_m3_m4_qa"),
    ("INT_FINAL", "00_integracion_final"),
]


def parse_iso_utc(raw: str) -> datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def age_seconds(updated_at_utc: str, now_utc: datetime) -> float | None:
    dt = parse_iso_utc(updated_at_utc)
    if dt is None:
        return None
    return max(0.0, (now_utc - dt).total_seconds())


def fmt_age(secs: float | None) -> str:
    if secs is None:
        return "n/a"
    if secs < 60:
        return f"{int(secs)}s"
    if secs < 3600:
        return f"{int(secs // 60)}m{int(secs % 60):02d}s"
    return f"{int(secs // 3600)}h{int((secs % 3600) // 60):02d}m"


def read_json_ro(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def classify_worker(data: dict[str, Any], stale_seconds: int, now_utc: datetime) -> tuple[str, float | None]:
    state = str(data.get("state", "")).strip().lower()
    updated = str(data.get("updated_at_utc", ""))
    age = age_seconds(updated, now_utc)
    if state == "stopped":
        return "STOPPED", age
    if age is not None and age <= stale_seconds:
        return "ONLINE", age
    return "STALE", age


def detect_default_trabajo_dir() -> Path:
    candidates = [
        Path(r"G:\Mi unidad\Planos IUAC\renders\trabajo"),
        Path("/content/drive/MyDrive/Planos IUAC/renders/trabajo"),
        Path(__file__).resolve().parent.parent / "renders" / "trabajo",
    ]
    for cand in candidates:
        if cand.is_dir():
            return cand
    return candidates[0]


def collect_report(trabajo_dir: Path, stale_seconds: int) -> dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    report: dict[str, Any] = {
        "checked_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "trabajo_dir": str(trabajo_dir),
        "exists": trabajo_dir.is_dir(),
        "stale_seconds": stale_seconds,
        "stop_flag": (trabajo_dir / "STOP_A100_WORKER.flag").is_file() if trabajo_dir.is_dir() else False,
        "workers": [],
        "legacy_worker": None,
        "modules": [],
    }
    if not trabajo_dir.is_dir():
        return report

    workers_dir = trabajo_dir / "_workers"
    if workers_dir.is_dir():
        for wf in sorted(workers_dir.glob("*.json")):
            if wf.name.endswith(".tmp"):
                continue
            data = read_json_ro(wf)
            if data is None:
                report["workers"].append({"file": wf.name, "health": "UNREADABLE"})
                continue
            health, age = classify_worker(data, stale_seconds, now_utc)
            report["workers"].append(
                {
                    "file": wf.name,
                    "worker_id": data.get("worker_id", wf.stem),
                    "alias": data.get("alias", ""),
                    "health": health,
                    "state": data.get("state", ""),
                    "age_seconds": round(age, 1) if age is not None else None,
                    "updated_at_utc": data.get("updated_at_utc", ""),
                    "gpu": data.get("gpu", ""),
                    "mount_mode": data.get("mount_mode", ""),
                    "system_ram_gb": data.get("system_ram_gb"),
                    "low_ram_mode": data.get("low_ram_mode"),
                    "max_blend_mb_low_ram": data.get("max_blend_mb_low_ram"),
                    "current_job": data.get("current_job", ""),
                    "jobs_completed": data.get("jobs_completed", 0),
                    "watched_modules": data.get("watched_modules", []),
                }
            )

    legacy = read_json_ro(trabajo_dir / "_colab_a100_worker.json")
    if legacy is not None:
        health, age = classify_worker(legacy, stale_seconds, now_utc)
        report["legacy_worker"] = {
            "worker_id": legacy.get("worker_id", ""),
            "alias": legacy.get("alias", ""),
            "health": health,
            "state": legacy.get("state", ""),
            "age_seconds": round(age, 1) if age is not None else None,
            "updated_at_utc": legacy.get("updated_at_utc", ""),
            "gpu": legacy.get("gpu", ""),
            "current_job": legacy.get("current_job", ""),
            "jobs_completed": legacy.get("jobs_completed", 0),
        }

    for mod_key, subdir in MODULES:
        mdir = trabajo_dir / subdir
        entry: dict[str, Any] = {
            "module": mod_key,
            "subdir": subdir,
            "exists": mdir.is_dir(),
            "queue_state": "missing_dir" if not mdir.is_dir() else "empty",
            "request_id": "",
            "disabled": False,
            "status_state": "",
            "status_worker": "",
            "status_age_s": None,
            "done_status": "",
            "done_req_id": "",
            "done_rc": None,
            "done_elapsed_s": None,
            "done_error": "",
            "conflict_files": [],
        }
        if not mdir.is_dir():
            report["modules"].append(entry)
            continue

        req = read_json_ro(mdir / "render_request.json")
        st = read_json_ro(mdir / "render_status.json")
        dn = read_json_ro(mdir / "render_done.json")

        req_id = ""
        if req is not None:
            req_id = str(req.get("request_id", "")).strip()
            entry["request_id"] = req_id
            entry["disabled"] = bool(req.get("disabled_on_colab_t4", False))

        if st is not None:
            entry["status_state"] = str(st.get("state", ""))
            entry["status_worker"] = str(st.get("worker_id", ""))
            st_age = age_seconds(str(st.get("updated_at_utc", "")), now_utc)
            entry["status_age_s"] = round(st_age, 1) if st_age is not None else None

        done_req_id = ""
        if dn is not None:
            done_req_id = str(dn.get("request_id", "")).strip()
            entry["done_req_id"] = done_req_id
            entry["done_status"] = str(dn.get("status", ""))
            entry["done_rc"] = dn.get("returncode")
            entry["done_elapsed_s"] = dn.get("elapsed_seconds")
            err = str(dn.get("error", "") or "").strip()
            entry["done_error"] = err[:140] + ("..." if len(err) > 140 else "")

        if entry["disabled"]:
            entry["queue_state"] = "disabled"
        elif entry["status_state"] == "rendering":
            entry["queue_state"] = "rendering"
        elif req_id and req_id != done_req_id:
            entry["queue_state"] = "pending"
        elif req_id and req_id == done_req_id:
            entry["queue_state"] = f"done:{entry['done_status'] or 'unknown'}"
        elif dn is not None:
            entry["queue_state"] = f"last:{entry['done_status'] or 'unknown'}"

        try:
            conflicts = sorted(
                p.name
                for p in mdir.glob("render_*.json")
                if " (" in p.name and p.name.endswith(".json")
            )
            entry["conflict_files"] = conflicts
        except OSError:
            pass

        report["modules"].append(entry)

    return report


def print_report(report: dict[str, Any]) -> None:
    print("=" * 78)
    print(f"IUAC Colab Workers Monitor (solo lectura) | {report['checked_at_utc']}")
    print(f"Carpeta: {report['trabajo_dir']}")
    if not report["exists"]:
        print("[ERROR] No existe la carpeta renders/trabajo en esa ruta.")
        print("=" * 78)
        return

    stop_txt = "ACTIVA (!)" if report["stop_flag"] else "no"
    print(f"STOP_A100_WORKER.flag: {stop_txt} | Umbral STALE: {report['stale_seconds']}s")

    workers = report["workers"]
    online_count = sum(1 for w in workers if w.get("health") == "ONLINE")
    print(f"\n--- Workers por-instancia (_workers/): {len(workers)} total | {online_count} ONLINE ---")
    if not workers:
        print("  (sin archivos en _workers/ todavía)")
    for w in workers:
        if w.get("health") == "UNREADABLE":
            print(f"  [UNREADABLE] {w['file']}")
            continue
        alias = w.get("alias") or "-"
        ram = w.get("system_ram_gb")
        ram_txt = f"{ram:.1f}GB" if isinstance(ram, (int, float)) else "n/a"
        mode = w.get("mount_mode") or "-"
        job = w.get("current_job") or "-"
        print(
            f"  [{w['health']:7s}] {w['worker_id']} | alias={alias} | mode={mode} | "
            f"state={w['state']} | age={fmt_age(w.get('age_seconds'))} | "
            f"RAM={ram_txt} | jobs={w.get('jobs_completed', 0)} | job={job} | GPU={w.get('gpu', '')}"
        )

    legacy = report.get("legacy_worker")
    print("\n--- Heartbeat legacy (_colab_a100_worker.json) ---")
    if not legacy:
        print("  (no encontrado)")
    else:
        print(
            f"  [{legacy['health']:7s}] {legacy['worker_id']} | alias={legacy.get('alias') or '-'} | "
            f"state={legacy['state']} | age={fmt_age(legacy.get('age_seconds'))} | "
            f"jobs={legacy['jobs_completed']} | job={legacy['current_job'] or '-'} | GPU={legacy['gpu']}"
        )

    print("\n--- Cola QA por módulo ---")
    for m in report["modules"]:
        parts = [f"  {m['module']:9s} [{m['queue_state']:12s}]"]
        if m["request_id"]:
            parts.append(f"req={m['request_id']}")
        if m["status_state"] == "rendering":
            parts.append(f"owner={m['status_worker']} ({fmt_age(m['status_age_s'])})")
        if m["done_req_id"]:
            rc_txt = f"rc={m['done_rc']}" if m["done_rc"] is not None else "rc=?"
            el_txt = f"{m['done_elapsed_s']}s" if m["done_elapsed_s"] is not None else "-"
            parts.append(f"done={m['done_req_id']}:{m['done_status']}({rc_txt},{el_txt})")
        if m["conflict_files"]:
            parts.append(f"conflictos={len(m['conflict_files'])}")
        print(" | ".join(parts))
        if m["done_error"]:
            print(f"             error: {m['done_error']}")
    print("=" * 78)


def main() -> int:
    parser = argparse.ArgumentParser(description="Monitor de solo lectura de workers Colab IUAC.")
    parser.add_argument("--trabajo-dir", default="", help="Ruta a renders/trabajo.")
    parser.add_argument("--stale-seconds", type=int, default=180, help="Segundos antes de marcar STALE.")
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    args = parser.parse_args()

    trabajo_dir = Path(args.trabajo_dir) if args.trabajo_dir.strip() else detect_default_trabajo_dir()
    report = collect_report(trabajo_dir, max(30, int(args.stale_seconds)))
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_report(report)
    return 0 if report["exists"] else 1


if __name__ == "__main__":
    sys.exit(main())
