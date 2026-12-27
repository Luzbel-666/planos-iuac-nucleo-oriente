#!/usr/bin/env python3
"""
colab/pool_t4_worker.py

Worker autónomo para pool colaborativa de Google Colab con GPUs T4 gratuitas.
Cola compartida en Google Drive: `<project_root>/renders/trabajo/_pool_t4/`
  - pending/   JSONs de trabajos en espera
  - claimed/   locks con lease + heartbeat (<job_id>.<worker_id>.lock)
  - done/      resultados completados (<job_id>.result.json)
  - failed/    fallos tras agotar max_retries (<job_id>.failed.json)
  - workers/   latidos de salud (<worker_id>.json)
  - STOP_POOL.flag  interruptor global de parada limpia

Reglas técnicas:
  - Blender 4.5.9 LTS + AgX - Medium High Contrast + Cycles GPU (CUDA) +
    OPENIMAGEDENOISE (RGB_ALBEDO_NORMAL, ACCURATE, GPU). Nunca usa denoiser OptiX.
  - Subproceso Blender aislado por trabajo (--prune-excluded en pilot_shot).
  - Auto-reintento puntual en tex-limit 512 si un pilot_shot sufre OOM (rc=-9).
  - Solo librería estándar de Python 3.10+.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

B45_DIR = Path("/content/blender45")
B45_BIN = B45_DIR / "blender"
B45_URL = "https://download.blender.org/release/Blender4.5/blender-4.5.9-linux-x64.tar.xz"
ASSETS_DIR = Path("/content/l4_assets")
GOLDEN_HDRI_4K = ASSETS_DIR / "qwantani_late_afternoon_puresky_4k.exr"
GOLDEN_HDRI_2K = ASSETS_DIR / "qwantani_late_afternoon_puresky_2k.exr"
POOL_CACHE_DIR = Path("/content/pool_cache")
REPO_STAGE_DIR = Path("/content/iuac_repo")
UA = {"User-Agent": "Mozilla/5.0"}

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
}

DEFAULT_LOCK_TTL_S = 600
HEARTBEAT_INTERVAL_S = 25


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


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


def safe_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def safe_read_json(path: Path) -> dict[str, Any] | None:
    try:
        if not path.is_file():
            return None
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def check_gpu(require_gpu: bool) -> str:
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        info = res.stdout.strip()
        if res.returncode == 0 and info:
            print(f"[POOL] GPU detectada: {info}", flush=True)
            return info
    except Exception as exc:
        print(f"[POOL] WARN nvidia-smi: {exc}", flush=True)
    if require_gpu:
        raise RuntimeError("No se detectó GPU NVIDIA (activa Entorno -> GPU T4 en Colab).")
    return "CPU"


def ensure_blender45() -> None:
    if not B45_BIN.is_file():
        t0 = time.time()
        print("[POOL] Descargando Blender 4.5.9 LTS...", flush=True)
        tar_p = Path("/content/blender-4.5.9.tar.xz")
        subprocess.run(["wget", "-q", "-O", str(tar_p), B45_URL], check=True)
        B45_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-xf", str(tar_p), "-C", str(B45_DIR), "--strip-components=1"], check=True)
        tar_p.unlink(missing_ok=True)
        print(f"[POOL] Blender 4.5.9 LTS instalado en {time.time() - t0:.1f}s", flush=True)
    ver = subprocess.run([str(B45_BIN), "--version"], capture_output=True, text=True)
    if ver.returncode != 0:
        subprocess.run(["apt-get", "update", "-qq"], check=True)
        subprocess.run(
            [
                "apt-get", "install", "-y", "-qq",
                "libxrender1", "libxi6", "libxxf86vm1", "libxfixes3", "libgl1", "libegl1", "xvfb",
            ],
            check=True,
        )
        ver = subprocess.run([str(B45_BIN), "--version"], capture_output=True, text=True, check=True)
    print("[POOL] " + ver.stdout.splitlines()[0], flush=True)


def ensure_golden_hdri() -> Path:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    if GOLDEN_HDRI_4K.is_file() and GOLDEN_HDRI_4K.stat().st_size > 1_000_000:
        return GOLDEN_HDRI_4K
    try:
        req = urllib.request.Request("https://api.polyhaven.com/files/qwantani_late_afternoon_puresky", headers=UA)
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for res_key, dst in (("4k", GOLDEN_HDRI_4K), ("2k", GOLDEN_HDRI_2K)):
            try:
                url = data["hdri"][res_key]["exr"]["url"]
                print(f"[POOL] Descargando HDRI Golden {res_key}...", flush=True)
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                    dst.write_bytes(r.read())
                print(f"[POOL] HDRI Golden {res_key} OK ({dst.stat().st_size / 1048576:.1f} MB)", flush=True)
                return dst
            except Exception as exc:
                print(f"[POOL] WARN fallo descarga HDRI {res_key}: {exc}", flush=True)
    except Exception as exc:
        print(f"[POOL] WARN Poly Haven no disponible: {exc}", flush=True)
    return GOLDEN_HDRI_2K if GOLDEN_HDRI_2K.is_file() else GOLDEN_HDRI_4K


def sync_code_from_drive(project_root: Path) -> None:
    kit_dir = project_root / "04_Trabajo en equipo" / "Optimizacion_y_Sectores_2026-12-26" / "Piloto_L4_Iter1_Inputs"
    mapping = [
        (
            [kit_dir / "render_piloto_l4.py", project_root / "scripts" / "realismo" / "render_piloto_l4.py"],
            REPO_STAGE_DIR / "scripts" / "realismo" / "render_piloto_l4.py",
        ),
        (
            [kit_dir / "sectores.py", project_root / "scripts" / "iuac_core" / "sectores.py"],
            REPO_STAGE_DIR / "scripts" / "iuac_core" / "sectores.py",
        ),
        (
            [kit_dir / "sectores_escena.json", project_root / "04_Trabajo en equipo" / "sectores_escena.json"],
            REPO_STAGE_DIR / "04_Trabajo en equipo" / "sectores_escena.json",
        ),
        (
            [project_root / "colab" / "colab_video_render.py"],
            REPO_STAGE_DIR / "colab" / "colab_video_render.py",
        ),
    ]
    for sources, dst in mapping:
        src = next((s for s in sources if s.is_file()), None)
        if src is None:
            print(f"[POOL] WARN no se encontró fuente para {dst.name} en Drive", flush=True)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        print(f"[POOL] Synced {dst.name} ({dst.stat().st_size} B) desde {src.parent.name}/", flush=True)


def ensure_local_blend(project_root: Path, blend_rel: str) -> Path:
    src = project_root / Path(blend_rel)
    if not src.is_file():
        raise FileNotFoundError(f"No existe el blend en Drive: {src}")
    POOL_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    dst = POOL_CACHE_DIR / src.name
    src_sz = src.stat().st_size
    if dst.is_file() and dst.stat().st_size == src_sz:
        return dst
    t0 = time.time()
    print(f"[POOL] Copiando {src.name} ({src_sz / 1048576:.1f} MiB) a SSD local...", flush=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    shutil.copy2(src, tmp)
    if tmp.stat().st_size != src_sz:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Copia incompleta de {src.name}")
    os.replace(tmp, dst)
    print(f"[POOL] Cache local lista en {time.time() - t0:.1f}s -> {dst}", flush=True)
    return dst


def make_default_worker_id() -> str:
    host = socket.gethostname().replace(" ", "_")[:16]
    suffix = f"{random.randint(1000, 9999)}"
    return f"t4_{host}_{suffix}"


class HeartbeatLoop:
    def __init__(self, worker_file: Path, worker_state: dict[str, Any], lock_path: Path | None = None):
        self._worker_file = worker_file
        self._worker_state = worker_state
        self._lock_path = lock_path
        self._lock_data: dict[str, Any] = {}
        self._stop = threading.Event()
        self._guard = threading.Lock()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def set_lock(self, lock_path: Path | None, lock_data: dict[str, Any] | None = None) -> None:
        with self._guard:
            self._lock_path = lock_path
            self._lock_data = dict(lock_data) if lock_data else {}

    def update_state(self, **kwargs: Any) -> None:
        with self._guard:
            self._worker_state.update(kwargs)
            self._worker_state["updated_at_utc"] = utc_now_iso()
            snap = dict(self._worker_state)
        try:
            safe_write_json(self._worker_file, snap)
        except Exception:
            pass

    def _run(self) -> None:
        while not self._stop.wait(HEARTBEAT_INTERVAL_S):
            now = utc_now_iso()
            with self._guard:
                self._worker_state["updated_at_utc"] = now
                w_snap = dict(self._worker_state)
                lp = self._lock_path
                l_snap = dict(self._lock_data) if self._lock_data else None
                if l_snap is not None:
                    l_snap["heartbeat_utc"] = now
                    self._lock_data = l_snap
            try:
                safe_write_json(self._worker_file, w_snap)
            except Exception:
                pass
            if lp is not None and l_snap is not None:
                try:
                    safe_write_json(lp, l_snap)
                except Exception:
                    pass

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)


def cleanup_stale_locks(claimed_dir: Path, now_dt: datetime) -> int:
    removed = 0
    for lf in sorted(claimed_dir.glob("*.lock")):
        data = safe_read_json(lf)
        if data is None:
            continue
        hb = parse_iso_utc(str(data.get("heartbeat_utc") or data.get("claimed_at_utc") or ""))
        ttl = int(data.get("ttl_s", DEFAULT_LOCK_TTL_S))
        if hb is not None and (now_dt - hb).total_seconds() > ttl:
            try:
                lf.unlink(missing_ok=True)
                removed += 1
                print(f"[POOL] Lock vencido liberado: {lf.name}", flush=True)
            except Exception:
                pass
    return removed


def list_pending_jobs(pending_dir: Path) -> list[tuple[tuple[int, str], Path, dict[str, Any]]]:
    items: list[tuple[tuple[int, str], Path, dict[str, Any]]] = []
    for jf in sorted(pending_dir.glob("*.json")):
        if jf.name.endswith(".tmp"):
            continue
        data = safe_read_json(jf)
        if not data:
            continue
        prio = int(data.get("priority", 50))
        jid = str(data.get("job_id") or jf.stem)
        items.append(((prio, jid), jf, data))
    items.sort(key=lambda x: x[0])
    return items


def pilot_output_exists(project_root: Path, job: dict[str, Any]) -> tuple[bool, Path]:
    shot = str(job["shot"]).upper()
    out_dir = project_root / Path(job["out_rel_dir"])
    fname = str(job.get("expected_file") or PILOT_EXPECTED_FILES.get(shot) or f"{shot}.png")
    out_p = out_dir / fname
    ok = out_p.is_file() and out_p.stat().st_size > 10_240
    return ok, out_p


def try_claim_job(claimed_dir: Path, job_id: str, worker_id: str, ttl_s: int) -> tuple[Path | None, dict[str, Any] | None]:
    existing = list(claimed_dir.glob(f"{job_id}.*.lock"))
    now_dt = utc_now()
    for lf in existing:
        ld = safe_read_json(lf)
        if ld is None:
            continue
        hb = parse_iso_utc(str(ld.get("heartbeat_utc") or ld.get("claimed_at_utc") or ""))
        lt = int(ld.get("ttl_s", ttl_s))
        if hb is None or (now_dt - hb).total_seconds() <= lt:
            return None, None

    now_iso = utc_now_iso()
    lock_path = claimed_dir / f"{job_id}.{worker_id}.lock"
    lock_data = {
        "job_id": job_id,
        "worker_id": worker_id,
        "claimed_at_utc": now_iso,
        "heartbeat_utc": now_iso,
        "ttl_s": ttl_s,
    }
    safe_write_json(lock_path, lock_data)
    # Pausa aleatoria para evitar colisiones simultáneas en Google Drive FUSE
    time.sleep(random.uniform(1.5, 3.0))

    contenders = sorted(p.name for p in claimed_dir.glob(f"{job_id}.*.lock"))
    if not contenders or contenders[0] != lock_path.name:
        try:
            lock_path.unlink(missing_ok=True)
        except Exception:
            pass
        return None, None
    return lock_path, lock_data


def run_pilot_shot(
    project_root: Path,
    job: dict[str, Any],
    golden_hdri: Path,
) -> dict[str, Any]:
    shot = str(job["shot"]).upper()
    spp = int(job.get("spp", 64))
    res = str(job.get("res", "1920x1080"))
    tex_limit = str(job.get("tex_limit", "1024"))
    iter_num = int(job.get("iter", 1))
    blend_rel = str(job["blend_rel"])
    out_drive = project_root / Path(job["out_rel_dir"])
    out_drive.mkdir(parents=True, exist_ok=True)

    local_blend = ensure_local_blend(project_root, blend_rel)
    render_script = REPO_STAGE_DIR / "scripts" / "realismo" / "render_piloto_l4.py"
    if not render_script.is_file():
        raise FileNotFoundError(f"Falta render_piloto_l4.py en {render_script}")

    out_local = Path(f"/content/pool_work/{job['job_id']}")
    shutil.rmtree(out_local, ignore_errors=True)
    out_local.mkdir(parents=True, exist_ok=True)
    shot_rep = f"pilot_shot_{shot}.json"

    attempts = [tex_limit]
    if tex_limit not in ("512", "256"):
        attempts.append("512")

    last_rc = -1
    used_tex = tex_limit
    t0 = time.time()
    for att_idx, tex in enumerate(attempts):
        used_tex = tex
        cmd = [
            str(B45_BIN), "-b", "--factory-startup",
            str(local_blend),
            "--python-exit-code", "1",
            "--python", str(render_script),
            "--", "--in-blender",
            "--blend", str(local_blend),
            "--iter", str(iter_num),
            "--shots", shot,
            "--spp", str(spp),
            "--res", res,
            "--tex-limit", str(tex),
            "--backend", "CUDA",
            "--prune-excluded",
            "--report-name", shot_rep,
            "--out-dir", str(out_local),
            "--golden-hdri", str(golden_hdri),
        ]
        print(f"[POOL] Render pilot_shot {shot} (tex={tex}, spp={spp}, res={res}) intento {att_idx + 1}/{len(attempts)}", flush=True)
        last_rc = subprocess.call(cmd)
        if last_rc == 0:
            break
        if last_rc in (-9, 137) and att_idx + 1 < len(attempts):
            print(f"[POOL] OOM en {shot} con tex={tex} -> reintentando con tex={attempts[att_idx + 1]}...", flush=True)
            continue
        break

    if last_rc != 0:
        raise RuntimeError(f"pilot_shot {shot} falló con rc={last_rc} (tex={used_tex})")

    copied: list[str] = []
    for f in sorted(out_local.iterdir()):
        if f.is_file() and f.stat().st_size > 0:
            shutil.copy2(f, out_drive / f.name)
            copied.append(f.name)

    rep_data = safe_read_json(out_local / shot_rep) or {}
    shots_info = rep_data.get("shots", [])
    shot_meta = shots_info[0] if shots_info else {}
    status = str(shot_meta.get("status", "UNKNOWN"))
    if status in ("BLACK_FRAME_ALERT", "MAGENTA_TEXTURE_ALERT"):
        raise RuntimeError(f"QA post-render falló en {shot}: {status} {shot_meta}")

    shutil.rmtree(out_local, ignore_errors=True)
    return {
        "kind": "pilot_shot",
        "shot": shot,
        "tex_limit_used": used_tex,
        "elapsed_s": round(time.time() - t0, 2),
        "copied_files": copied,
        "shot_meta": shot_meta,
    }


def run_video_chunk(project_root: Path, job: dict[str, Any]) -> dict[str, Any]:
    blend_rel = str(job["blend_rel"])
    out_drive = project_root / Path(job["out_rel_dir"])
    out_drive.mkdir(parents=True, exist_ok=True)
    local_blend = ensure_local_blend(project_root, blend_rel)
    video_script = REPO_STAGE_DIR / "colab" / "colab_video_render.py"
    if not video_script.is_file():
        raise FileNotFoundError(f"Falta colab_video_render.py en {video_script}")

    preset = str(job.get("preset", "VIDEO1_INSTITUCIONAL"))
    f_start = int(job["frame_start"])
    f_end = int(job["frame_end"])
    f_step = int(job.get("frame_step", 2))
    samples = int(job.get("samples", 48))
    tex_limit = str(job.get("tex_limit", "1024"))
    res_x = int(job.get("res_x", 1920))
    res_y = int(job.get("res_y", 1080))

    cmd = [
        str(B45_BIN), "-b", "--factory-startup",
        str(local_blend),
        "--python-exit-code", "1",
        "--python", str(video_script),
        "--",
        "--preset", preset,
        "--output-dir", str(out_drive),
        "--frame-start", str(f_start),
        "--frame-end", str(f_end),
        "--frame-step", str(f_step),
        "--samples", str(samples),
        "--res-x", str(res_x),
        "--res-y", str(res_y),
        "--texture-limit", tex_limit,
        "--backend", "CUDA",
    ]
    t0 = time.time()
    print(f"[POOL] Render video_chunk {preset} [{f_start}..{f_end} step {f_step}]", flush=True)
    rc = subprocess.call(cmd)
    if rc != 0:
        raise RuntimeError(f"video_chunk {job['job_id']} falló con rc={rc}")
    return {
        "kind": "video_chunk",
        "preset": preset,
        "frame_start": f_start,
        "frame_end": f_end,
        "frame_step": f_step,
        "elapsed_s": round(time.time() - t0, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Worker para pool de T4 gratuitas en Google Drive.")
    ap.add_argument("--project-root", required=True)
    ap.add_argument("--worker-id", default="auto")
    ap.add_argument("--poll-seconds", type=int, default=10)
    ap.add_argument("--max-idle-minutes", type=float, default=8.0)
    ap.add_argument("--drain-and-exit", action="store_true")
    ap.add_argument("--require-gpu", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--max-jobs", type=int, default=0)
    args = ap.parse_args()

    project_root = Path(args.project_root).resolve()
    pool_root = project_root / "renders" / "trabajo" / "_pool_t4"
    pending_dir = pool_root / "pending"
    claimed_dir = pool_root / "claimed"
    done_dir = pool_root / "done"
    failed_dir = pool_root / "failed"
    workers_dir = pool_root / "workers"
    stop_flag = pool_root / "STOP_POOL.flag"
    for d in (pending_dir, claimed_dir, done_dir, failed_dir, workers_dir):
        d.mkdir(parents=True, exist_ok=True)

    worker_id = make_default_worker_id() if str(args.worker_id).lower() in ("", "auto") else str(args.worker_id).strip()
    gpu_info = check_gpu(require_gpu=bool(args.require_gpu))
    ensure_blender45()
    golden_hdri = ensure_golden_hdri()
    sync_code_from_drive(project_root)

    worker_file = workers_dir / f"{worker_id}.json"
    w_state: dict[str, Any] = {
        "worker_id": worker_id,
        "gpu": gpu_info,
        "state": "starting",
        "current_job": None,
        "jobs_done": 0,
        "jobs_failed": 0,
        "started_at_utc": utc_now_iso(),
        "updated_at_utc": utc_now_iso(),
    }
    hb = HeartbeatLoop(worker_file, w_state)
    hb.start()

    done_count = 0
    fail_count = 0
    idle_since = time.time()
    empty_confirmations = 0

    try:
        print(f"[POOL] Worker '{worker_id}' activo | cola={pool_root}", flush=True)
        while True:
            if stop_flag.is_file():
                print("[POOL] STOP_POOL.flag detectado — saliendo limpiamente.", flush=True)
                break
            if args.max_jobs > 0 and done_count >= args.max_jobs:
                print(f"[POOL] Alcanzado max_jobs={args.max_jobs} — saliendo.", flush=True)
                break

            cleanup_stale_locks(claimed_dir, utc_now())
            pending = list_pending_jobs(pending_dir)

            if not pending:
                hb.update_state(state="idle", current_job=None)
                if args.once:
                    break
                if args.drain_and_exit:
                    empty_confirmations += 1
                    if empty_confirmations >= 2:
                        print("[POOL] Cola vacía confirmada (drain-and-exit) — finalizando.", flush=True)
                        break
                elif (time.time() - idle_since) >= args.max_idle_minutes * 60.0:
                    print(f"[POOL] Tiempo máximo inactivo ({args.max_idle_minutes} min) — finalizando.", flush=True)
                    break
                time.sleep(args.poll_seconds)
                continue

            empty_confirmations = 0
            worked_any = False

            for _, job_path, job in pending:
                if stop_flag.is_file():
                    break
                job_id = str(job.get("job_id") or job_path.stem)
                kind = str(job.get("kind") or "pilot_shot")

                # Re-verificar que el archivo siga en pending
                if not job_path.is_file():
                    continue
                if (done_dir / f"{job_id}.result.json").is_file():
                    job_path.unlink(missing_ok=True)
                    continue

                lock_path, lock_data = try_claim_job(claimed_dir, job_id, worker_id, int(job.get("ttl_s", DEFAULT_LOCK_TTL_S)))
                if lock_path is None or lock_data is None:
                    continue

                worked_any = True
                idle_since = time.time()
                hb.set_lock(lock_path, lock_data)
                hb.update_state(state="running", current_job=job_id)

                try:
                    # Omitir si ya existe el PNG de salida (> 10 KB)
                    if kind == "pilot_shot":
                        exists, out_p = pilot_output_exists(project_root, job)
                        if exists:
                            print(f"[POOL] Omitido {job_id} (ya existe {out_p.name})", flush=True)
                            result = {"skipped_existing": True, "file": out_p.name}
                        else:
                            result = run_pilot_shot(project_root, job, golden_hdri)
                    elif kind == "video_chunk":
                        result = run_video_chunk(project_root, job)
                    else:
                        raise ValueError(f"Tipo de trabajo desconocido: {kind}")

                    safe_write_json(
                        done_dir / f"{job_id}.result.json",
                        {
                            "job_id": job_id,
                            "worker_id": worker_id,
                            "status": "DONE",
                            "finished_at_utc": utc_now_iso(),
                            "result": result,
                        },
                    )
                    job_path.unlink(missing_ok=True)
                    done_count += 1
                    hb.update_state(state="idle", current_job=None, jobs_done=done_count)
                    print(f"[POOL] DONE {job_id} por {worker_id}", flush=True)
                except Exception as exc:
                    retries = int(job.get("retries", 0))
                    max_retries = int(job.get("max_retries", 2))
                    fail_count += 1
                    if retries + 1 <= max_retries:
                        job["retries"] = retries + 1
                        job["last_error"] = str(exc)
                        job["last_worker"] = worker_id
                        safe_write_json(job_path, job)
                        print(f"[POOL] RETRY {job_id} ({retries + 1}/{max_retries}): {exc}", flush=True)
                    else:
                        safe_write_json(
                            failed_dir / f"{job_id}.failed.json",
                            {
                                "job_id": job_id,
                                "worker_id": worker_id,
                                "status": "FAILED",
                                "failed_at_utc": utc_now_iso(),
                                "error": str(exc),
                                "job": job,
                            },
                        )
                        job_path.unlink(missing_ok=True)
                        print(f"[POOL] FAILED {job_id}: {exc}", flush=True)
                    hb.update_state(state="idle", current_job=None, jobs_failed=fail_count)
                finally:
                    hb.set_lock(None, None)
                    try:
                        lock_path.unlink(missing_ok=True)
                    except Exception:
                        pass
                break

            if args.once and worked_any:
                break
            if not worked_any:
                time.sleep(args.poll_seconds)
    finally:
        hb.update_state(state="stopped", current_job=None, jobs_done=done_count, jobs_failed=fail_count)
        hb.stop()
        print(f"[POOL] Worker '{worker_id}' detenido | done={done_count} failed={fail_count}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
