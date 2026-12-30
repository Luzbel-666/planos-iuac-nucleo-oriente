#!/usr/bin/env python3
"""
colab/pool_t4_manager.py

Administrador de la cola compartida `_pool_t4/` para GPUs T4 gratuitas en Google Drive.
Solo librería estándar de Python 3.10+.

Subcomandos:
  enqueue-pilot   Encola tomas individuales del piloto (P1..P5, P4B, QA07, etc.)
  enqueue-video   Encola bloques de frames para render de video reanudable
  status          Muestra el estado en vivo de trabajos, workers y T4_HANDOFF_NEEDED.json
  check-handoff   Inspecciona T4_HANDOFF_NEEDED.json diferenciando SWAP_NEW_T4 vs ESCALATE_HIGHER_RAM_GPU
  merge-pilot     Combina pilot_shot_*.json en pilot_l4_report.json
  requeue-failed  Re-encola trabajos en failed/ devolviéndolos a pending/
  stop            Crea STOP_POOL.flag para parada limpia de todos los workers
  resume          Elimina STOP_POOL.flag
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PILOT_EXPECTED_FILES: dict[str, str] = {
    "P1": "P1_v4_2_ext_airside_torre_azotea.png",
    "P2": "P2_v7_2_ext_landside_golden.png",
    "P3": "P3_v3_4_int_pb_puertas_vidrio.png",
    "P4": "P4_v3_2_int_aula_pa_persianas.png",
    "P5": "P5_v5_4_int_taller_kilo_02b.png",
    "P3B": "P3B_v4_1_int_pb_recepcion.png",
    "P4B": "P4B_v5_2_int_aula_it_mike.png",
    "P6": "P6_v6_1_int_app_simulador.png",
    "P7": "P7_v2_5_int_escalera_sol.png",
    "QA07": "QA07_ext_airside_apron_limpio.png",
    "C1": "C1_v2_5_fachada_vidrio_2k.png",
    "C2": "C2_v7_2_aerea_golden_2k.png",
    "C3": "C3_v3_4_aula_pa_2k.png",
    "C4": "C4_v4_1_recepcion_pb_2k.png",
    "C5": "C5_v2_5_fachada_4k_stress.png",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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


def default_project_root() -> Path:
    candidates = [
        Path(os.environ["IUAC_DRIVE_ROOT"]) if os.environ.get("IUAC_DRIVE_ROOT") else None,
        Path("/content/drive/MyDrive/Planos IUAC"),
        Path("G:/Mi unidad/Planos IUAC"),
        Path(__file__).resolve().parents[1],
    ]
    for c in candidates:
        if c is not None and c.is_dir():
            return c
    return Path(__file__).resolve().parents[1]


def pool_dirs(project_root: Path) -> dict[str, Path]:
    root = project_root / "renders" / "trabajo" / "_pool_t4"
    return {
        "root": root,
        "pending": root / "pending",
        "claimed": root / "claimed",
        "done": root / "done",
        "failed": root / "failed",
        "workers": root / "workers",
        "stop_flag": root / "STOP_POOL.flag",
    }


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: Path) -> dict[str, Any] | None:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _is_unpacked_l8_blend(blend_rel: str) -> bool:
    low = (blend_rel or "").lower()
    tokens = ("render_pkg_t4", "_unpacked.blend", "tex_base_shared", "l8_opt", "l9_", "l10_", "l11_")
    return any(t in low for t in tokens)


def _resolve_blend_rel(project_root: Path, blend_rel: str) -> str:
    raw = str(blend_rel or "").strip()
    if raw.lower() != "auto":
        return raw.replace("\\", "/")
    cur_p = project_root / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "releases" / "CURRENT.json"
    if cur_p.is_file():
        data = read_json(cur_p) or {}
        if data.get("blend_rel"):
            return str(data["blend_rel"]).replace("\\", "/")
    return "escenas/trabajo/00_realismo/render_pkg_t4/10_MAESTRO_T4_UNPACKED.blend"


def cmd_enqueue_pilot(args: argparse.Namespace) -> int:
    proj_root = Path(args.project_root)
    target_dir = Path(args.stage_dir) if args.stage_dir else pool_dirs(proj_root)["pending"]
    target_dir.mkdir(parents=True, exist_ok=True)
    shots = [s.strip().upper() for s in args.shots.split(",") if s.strip()]
    eff_blend_rel = _resolve_blend_rel(proj_root, args.blend_rel)
    is_l8 = _is_unpacked_l8_blend(eff_blend_rel)
    eff_tex = str(args.tex_limit) if args.tex_limit else ("OFF" if is_l8 else "1024")
    if eff_tex.upper() == "NONE":
        eff_tex = "OFF"
    eff_spp = int(args.spp) if args.spp > 0 else (128 if is_l8 else 64)
    created: list[str] = []
    for idx, shot in enumerate(shots, start=1):
        jid = f"pilot_iter{args.iter}_{idx:02d}_{shot}"
        job = {
            "job_id": jid,
            "kind": "pilot_shot",
            "priority": int(args.priority) + idx,
            "iter": int(args.iter),
            "shot": shot,
            "expected_file": PILOT_EXPECTED_FILES.get(shot, f"{shot}.png"),
            "spp": eff_spp,
            "res": str(args.res),
            "tex_limit": eff_tex,
            "blend_rel": eff_blend_rel,
            "out_rel_dir": str(args.out_rel_dir).replace("\\", "/"),
            "max_retries": int(args.max_retries),
            "retries": 0,
            "ttl_s": 600,
            "created_at_utc": utc_now_iso(),
        }
        out_p = target_dir / f"{jid}.json"
        write_json(out_p, job)
        created.append(out_p.name)
    print(f"[MANAGER] Encolados {len(created)} trabajos pilot_shot en {target_dir} (spp={eff_spp}, tex={eff_tex}, blend={eff_blend_rel}):")
    for nm in created:
        print(f"  - {nm}")
    return 0


def cmd_enqueue_video(args: argparse.Namespace) -> int:
    proj_root = Path(args.project_root)
    target_dir = Path(args.stage_dir) if args.stage_dir else pool_dirs(proj_root)["pending"]
    target_dir.mkdir(parents=True, exist_ok=True)
    eff_blend_rel = _resolve_blend_rel(proj_root, args.blend_rel)
    is_l8 = _is_unpacked_l8_blend(eff_blend_rel)
    eff_tex = str(args.tex_limit) if args.tex_limit else ("OFF" if is_l8 else "1024")
    if eff_tex.upper() == "NONE":
        eff_tex = "OFF"
    eff_samples = int(args.samples) if args.samples > 0 else (128 if is_l8 else 48)
    created: list[str] = []
    chunk = max(1, int(args.chunk_frames))
    cur = int(args.frame_start)
    end = int(args.frame_end)
    idx = 1
    while cur <= end:
        f_hi = min(end, cur + chunk - 1)
        jid = f"vid_{args.preset.lower()}_{cur:05d}_{f_hi:05d}"
        job = {
            "job_id": jid,
            "kind": "video_chunk",
            "priority": int(args.priority) + idx,
            "preset": str(args.preset),
            "frame_start": cur,
            "frame_end": f_hi,
            "frame_step": int(args.frame_step),
            "samples": eff_samples,
            "res_x": int(args.res_x),
            "res_y": int(args.res_y),
            "tex_limit": eff_tex,
            "blend_rel": eff_blend_rel,
            "out_rel_dir": str(args.out_rel_dir).replace("\\", "/"),
            "max_retries": int(args.max_retries),
            "retries": 0,
            "ttl_s": 1200,
            "created_at_utc": utc_now_iso(),
        }
        out_p = target_dir / f"{jid}.json"
        write_json(out_p, job)
        created.append(out_p.name)
        cur = f_hi + 1
        idx += 1
    print(f"[MANAGER] Encolados {len(created)} bloques video_chunk en {target_dir} (samples={eff_samples}, tex={eff_tex}, blend={eff_blend_rel})")
    return 0


def cmd_check_handoff(args: argparse.Namespace) -> int:
    dirs = pool_dirs(Path(args.project_root))
    hf_p = dirs["root"] / "T4_HANDOFF_NEEDED.json"
    if not hf_p.is_file():
        print("[MANAGER] Sin handoff pendiente (T4_HANDOFF_NEEDED.json no existe).")
        return 0
    data = read_json(hf_p) or {}
    action = str(data.get("action", "UNKNOWN"))
    if action == "SWAP_NEW_T4":
        print(f"[ALERTA_T4_RELEVO] action=SWAP_NEW_T4 | reason={data.get('reason')} | worker={data.get('worker_id')}")
    elif action == "ESCALATE_HIGHER_RAM_GPU":
        print(
            f"[ALERTA_ESCALAR_RAM] action=ESCALATE_HIGHER_RAM_GPU | reason={data.get('reason')} | "
            f"ram_peak_mb={data.get('ram_peak_mb')} | recommended={data.get('recommended_gpu')}"
        )
    else:
        print(f"[MANAGER] Handoff detectado: action={action} reason={data.get('reason')}")
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return 2


def cmd_status(args: argparse.Namespace) -> int:
    dirs = pool_dirs(Path(args.project_root))
    now_dt = datetime.now(timezone.utc)
    if not dirs["root"].is_dir():
        print(f"[MANAGER] Cola no existe aún: {dirs['root']}")
        return 0
    pend = sorted(p.name for p in dirs["pending"].glob("*.json")) if dirs["pending"].is_dir() else []
    clmd = sorted(p.name for p in dirs["claimed"].glob("*.lock")) if dirs["claimed"].is_dir() else []
    done = sorted(p.name for p in dirs["done"].glob("*.json")) if dirs["done"].is_dir() else []
    fail = sorted(p.name for p in dirs["failed"].glob("*.json")) if dirs["failed"].is_dir() else []
    print(f"=== POOL T4 GRATIS: {dirs['root']} ===")
    print(f"STOP_POOL.flag : {'ACTIVO' if dirs['stop_flag'].is_file() else 'inactivo'}")
    hf_p = dirs["root"] / "T4_HANDOFF_NEEDED.json"
    if hf_p.is_file():
        hd = read_json(hf_p) or {}
        act = hd.get("action", "UNKNOWN")
        tag = "[ALERTA_ESCALAR_RAM]" if act == "ESCALATE_HIGHER_RAM_GPU" else "[ALERTA_T4_RELEVO]"
        print(f"{tag} T4_HANDOFF_NEEDED.json: action={act} reason={hd.get('reason')} pending={len(hd.get('pending_items', []))}")
    print(f"pending        : {len(pend)} {pend}")
    print(f"claimed        : {len(clmd)} {clmd}")
    print(f"done           : {len(done)} {done}")
    print(f"failed         : {len(fail)} {fail}")
    if dirs["workers"].is_dir():
        print("workers:")
        for wf in sorted(dirs["workers"].glob("*.json")):
            d = read_json(wf) or {}
            hb = parse_iso_utc(str(d.get("updated_at_utc", "")))
            age_s = int((now_dt - hb).total_seconds()) if hb else -1
            st = str(d.get("state", "?"))
            health = "STOPPED" if st == "stopped" else ("ONLINE" if 0 <= age_s <= args.stale_seconds else "STALE")
            print(
                f"  - {d.get('worker_id', wf.stem):26s} [{health:7s}] state={st:8s} "
                f"job={d.get('current_job')} done={d.get('jobs_done', 0)} fail={d.get('jobs_failed', 0)} age={age_s}s"
            )
    return 0


def cmd_merge_pilot(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir) if args.out_dir else Path(args.project_root) / Path(args.out_rel_dir)
    if not out_dir.is_dir():
        raise FileNotFoundError(f"No existe {out_dir}")
    shots: list[dict[str, Any]] = []
    meta: dict[str, Any] = {}
    for sp in sorted(out_dir.glob("pilot_shot_*.json")):
        d = read_json(sp)
        if not d:
            continue
        meta = {k: v for k, v in d.items() if k != "shots"}
        shots.extend(d.get("shots", []))
    merged = {
        **meta,
        "merged_at_utc": utc_now_iso(),
        "total_shots": len(shots),
        "shots": shots,
    }
    dst = out_dir / "pilot_l4_report.json"
    write_json(dst, merged)
    print(f"[MANAGER] Merged {len(shots)} tomas -> {dst}")
    return 0


def cmd_requeue_failed(args: argparse.Namespace) -> int:
    dirs = pool_dirs(Path(args.project_root))
    dirs["pending"].mkdir(parents=True, exist_ok=True)
    if not dirs["failed"].is_dir():
        print("[MANAGER] No hay trabajos en failed/")
        return 0
    cnt = 0
    for ff in sorted(dirs["failed"].glob("*.failed.json")):
        d = read_json(ff)
        if not d or "job" not in d:
            continue
        job = dict(d["job"])
        job["retries"] = 0
        job["requeued_at_utc"] = utc_now_iso()
        write_json(dirs["pending"] / f"{job['job_id']}.json", job)
        ff.unlink(missing_ok=True)
        cnt += 1
    print(f"[MANAGER] Re-encolados {cnt} trabajos desde failed/ -> pending/")
    return 0


def cmd_stop(args: argparse.Namespace) -> int:
    dirs = pool_dirs(Path(args.project_root))
    dirs["root"].mkdir(parents=True, exist_ok=True)
    dirs["stop_flag"].write_text(f"stopped at {utc_now_iso()}\n", encoding="utf-8")
    print(f"[MANAGER] STOP_POOL.flag creado en {dirs['stop_flag']}")
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    dirs = pool_dirs(Path(args.project_root))
    dirs["stop_flag"].unlink(missing_ok=True)
    print("[MANAGER] STOP_POOL.flag eliminado.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Administrador de pool T4 gratis en Google Drive.")
    ap.add_argument("--project-root", default=str(default_project_root()))
    sub = ap.add_subparsers(dest="cmd", required=True)

    ep = sub.add_parser("enqueue-pilot", help="Encola tomas individuales de piloto")
    ep.add_argument("--iter", type=int, default=1)
    ep.add_argument("--shots", default="C1,C2,C3,C4,C5")
    ep.add_argument("--spp", type=int, default=0, help="0=auto (128 en L8/render_pkg_t4, 64 en L4).")
    ep.add_argument("--res", default="2560x1440")
    ep.add_argument("--tex-limit", default="", help="Vacio=auto (OFF en L8/render_pkg_t4, 1024 en L4).")
    ep.add_argument("--blend-rel", default="auto", help="'auto' resuelve releases/CURRENT.json.")
    ep.add_argument("--out-rel-dir", default="renders/trabajo/00_realismo_qa/validacion_l8_4k_t4")
    ep.add_argument("--priority", type=int, default=10)
    ep.add_argument("--max-retries", type=int, default=2)
    ep.add_argument("--stage-dir", default="")
    ep.set_defaults(func=cmd_enqueue_pilot)

    ev = sub.add_parser("enqueue-video", help="Encola bloques de frames para video")
    ev.add_argument("--preset", default="VIDEO1_INSTITUCIONAL")
    ev.add_argument("--frame-start", type=int, required=True)
    ev.add_argument("--frame-end", type=int, required=True)
    ev.add_argument("--chunk-frames", type=int, default=120)
    ev.add_argument("--frame-step", type=int, default=2)
    ev.add_argument("--samples", type=int, default=0, help="0=auto (128 en L8/render_pkg_t4, 48 en L4).")
    ev.add_argument("--res-x", type=int, default=1920)
    ev.add_argument("--res-y", type=int, default=1080)
    ev.add_argument("--tex-limit", default="", help="Vacio=auto (OFF en L8/render_pkg_t4, 1024 en L4).")
    ev.add_argument("--blend-rel", default="auto", help="'auto' resuelve releases/CURRENT.json.")
    ev.add_argument("--out-rel-dir", required=True)
    ev.add_argument("--priority", type=int, default=50)
    ev.add_argument("--max-retries", type=int, default=2)
    ev.add_argument("--stage-dir", default="")
    ev.set_defaults(func=cmd_enqueue_video)

    st = sub.add_parser("status", help="Estado en vivo de cola y workers")
    st.add_argument("--stale-seconds", type=int, default=180)
    st.set_defaults(func=cmd_status)

    ch = sub.add_parser("check-handoff", help="Verifica T4_HANDOFF_NEEDED.json (SWAP_NEW_T4 vs ESCALATE_HIGHER_RAM_GPU)")
    ch.set_defaults(func=cmd_check_handoff)

    mp = sub.add_parser("merge-pilot", help="Combina pilot_shot_*.json")
    mp.add_argument("--out-rel-dir", default="renders/trabajo/00_realismo_qa/piloto_l4_v3/iter_1")
    mp.add_argument("--out-dir", default="")
    mp.set_defaults(func=cmd_merge_pilot)

    rf = sub.add_parser("requeue-failed", help="Re-encola trabajos fallidos")
    rf.set_defaults(func=cmd_requeue_failed)

    sp = sub.add_parser("stop", help="Activa STOP_POOL.flag")
    sp.set_defaults(func=cmd_stop)

    rs = sub.add_parser("resume", help="Desactiva STOP_POOL.flag")
    rs.set_defaults(func=cmd_resume)

    return ap


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
