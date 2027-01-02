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
  - Blender 4.5+ (4.5.9 LTS) + AgX - Medium High Contrast + Cycles GPU (OPTIX -> CUDA -> CUDA+tile=256+frustum_cull)
    + OPENIMAGEDENOISE (RGB_ALBEDO_NORMAL, ACCURATE, GPU). Nunca usa denoiser OptiX.
  - Subproceso Blender aislado por trabajo (--prune-excluded + --frustum-cull).
  - PROHIBIDO degradar calidad (nunca bajar de 128 spp, tex_limit=OFF, AgX ni caer a CPU).
  - Protocolo de fallback en dos rutas vía `T4_HANDOFF_NEEDED.json`:
      Ruta A: `SWAP_NEW_T4` (cuota/sesión/GPU perdida).
      Ruta B: `ESCALATE_HIGHER_RAM_GPU` (OOM físico persistente tras intento #3; etiqueta requires_high_ram=True).
  - Solo librería estándar de Python 3.10+.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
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
GOLDEN_HDRI_4K = ASSETS_DIR / "evening_road_01_puresky_4k.exr"
GOLDEN_HDRI_2K = ASSETS_DIR / "evening_road_01_puresky_2k.exr"
POOL_CACHE_DIR = Path("/content/pool_cache")
POOL_WORK_DIR = Path("/content/pool_work")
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
    "C1": "C1_v2_5_fachada_vidrio_2k.png",
    "C2": "C2_v7_2_aerea_golden_2k.png",
    "C3": "C3_v3_4_aula_pa_2k.png",
    "C4": "C4_v4_1_recepcion_pb_2k.png",
    "C5": "C5_v2_5_fachada_4k_stress.png",
}

LOSSLESS_RETRY_LADDER: tuple[tuple[str, int | None, bool], ...] = (
    ("OPTIX", None, True),
    ("CUDA", None, True),
    ("CUDA", 256, True),
)

DEFAULT_LOCK_TTL_S = 360
HEARTBEAT_INTERVAL_S = 20
_SYNCED_TEX4K_ROOTS: set[str] = set()


def _fuse_retry(fn, retries: int = 3, base_delay: float = 0.8):
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            return fn()
        except OSError as exc:
            last_exc = exc
            if attempt + 1 < retries:
                time.sleep(base_delay * (2 ** attempt))
    if last_exc is not None:
        raise last_exc
    return None


def _repo_git_rev(repo_dir: Path) -> str:
    if not (repo_dir / ".git").exists():
        return "unknown"
    try:
        out = subprocess.check_output(
            ["git", "-C", str(repo_dir), "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
        return out.decode("utf-8", errors="ignore").strip() or "unknown"
    except Exception:
        return "unknown"


def _try_git_pull_ff(repo_dir: Path) -> str | None:
    if not (repo_dir / ".git").exists():
        return None
    before = _repo_git_rev(repo_dir)
    try:
        subprocess.run(
            ["git", "-C", str(repo_dir), "pull", "--ff-only", "origin", "main"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
    except Exception:
        return None
    after = _repo_git_rev(repo_dir)
    if after != "unknown" and after != before:
        print(f"[POOL] Auto-pull repo actualizado: {before} -> {after}", flush=True)
        return after
    return None


def _frame_rel_path(frame_num: int, shard_size: int = 0) -> Path:
    f = int(frame_num)
    ss = int(shard_size or 0)
    if ss > 0:
        return Path(f"part_{max(0, (f - 1) // ss):02d}") / f"frame_{f:05d}.png"
    return Path(f"frame_{f:04d}.png")
_SYNCED_SHARED_FULL_ROOTS: set[str] = set()
_ACTIVE_REPO_DIR: Path = REPO_STAGE_DIR


class T4HandoffError(RuntimeError):
    """Error que activa el Protocolo de Fallback en Dos Rutas sin degradar calidad."""

    def __init__(
        self,
        message: str,
        *,
        action: str,
        reason: str,
        ram_peak_mb: float | None = None,
        top_heavy: list[Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.action = action
        self.reason = reason
        self.ram_peak_mb = ram_peak_mb
        self.top_heavy = list(top_heavy or [])


def _host_ram_gb() -> float:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("MemTotal:"):
                return round(int(line.split()[1]) / (1024.0 * 1024.0), 2)
    except Exception:
        pass
    return 12.67


def _is_gpu_healthy() -> bool:
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return res.returncode == 0 and bool(res.stdout.strip())
    except Exception:
        return False


def write_handoff_needed(
    pool_root: Path,
    *,
    action: str,
    reason: str,
    worker_id: str,
    completed_items: list[str],
    pending_items: list[str],
    last_error: str,
    resume_command: str,
    ram_peak_mb: float | None = None,
    top_heavy_objects_textures: list[Any] | None = None,
) -> Path:
    handoff_p = pool_root / "T4_HANDOFF_NEEDED.json"
    payload: dict[str, Any] = {
        "status": "T4_HANDOFF_REQUIRED",
        "action": action,
        "reason": reason,
        "worker_id": worker_id,
        "completed_items": completed_items,
        "pending_items": pending_items,
        "last_error": last_error,
        "timestamp_utc": utc_now_iso(),
        "resume_command": resume_command,
    }
    if action == "ESCALATE_HIGHER_RAM_GPU":
        payload["ram_peak_mb"] = ram_peak_mb
        payload["top_heavy_objects_textures"] = list(top_heavy_objects_textures or [])
        payload["recommended_gpu"] = "Colab L4 (53 GB RAM)"
    safe_write_json(handoff_p, payload)
    return handoff_p


def clear_handoff_if_satisfied(pool_root: Path, host_ram_gb: float) -> bool:
    handoff_p = pool_root / "T4_HANDOFF_NEEDED.json"
    if not handoff_p.is_file():
        return False
    data = safe_read_json(handoff_p) or {}
    if data.get("action") == "ESCALATE_HIGHER_RAM_GPU" and host_ram_gb < 20.0:
        return False
    handoff_p.unlink(missing_ok=True)
    return True


def _verify_png_quick(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size <= 10_240:
        return False
    try:
        import importlib.util

        rp = _ACTIVE_REPO_DIR / "scripts" / "iuac_core" / "render_profile.py"
        if rp.is_file():
            spec = importlib.util.spec_from_file_location("_iuac_rp_chk", str(rp))
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return bool(mod.verify_rendered_png(path).get("ok", False))
    except Exception:
        pass
    return True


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
    def _do() -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)

    _fuse_retry(_do, retries=3, base_delay=0.6)


def safe_read_json(path: Path) -> dict[str, Any] | None:
    try:
        def _do() -> dict[str, Any] | None:
            if not path.is_file():
                return None
            obj = json.loads(path.read_text(encoding="utf-8"))
            return obj if isinstance(obj, dict) else None

        return _fuse_retry(_do, retries=3, base_delay=0.4)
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


def ensure_golden_hdri(tex4k_dir: Path | None = None) -> Path:
    if tex4k_dir is not None:
        for fn in (
            "evening_road_01_puresky_4k_half16_zip.exr",
            "evening_road_01_puresky_4k.exr",
        ):
            cand = tex4k_dir / "hdris" / fn
            if cand.is_file() and cand.stat().st_size > 1_000_000:
                return cand
    cached_hero = POOL_CACHE_DIR / "textures_4k_hero" / "hdris" / "evening_road_01_puresky_4k_half16_zip.exr"
    if cached_hero.is_file() and cached_hero.stat().st_size > 1_000_000:
        return cached_hero
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    if GOLDEN_HDRI_4K.is_file() and GOLDEN_HDRI_4K.stat().st_size > 1_000_000:
        return GOLDEN_HDRI_4K
    try:
        req = urllib.request.Request("https://api.polyhaven.com/files/evening_road_01_puresky", headers=UA)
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
            [project_root / "scripts" / "realismo" / "render_piloto_l4.py", kit_dir / "render_piloto_l4.py"],
            REPO_STAGE_DIR / "scripts" / "realismo" / "render_piloto_l4.py",
        ),
        (
            [project_root / "scripts" / "iuac_core" / "sectores.py", kit_dir / "sectores.py"],
            REPO_STAGE_DIR / "scripts" / "iuac_core" / "sectores.py",
        ),
        (
            [project_root / "scripts" / "iuac_core" / "render_profile.py"],
            REPO_STAGE_DIR / "scripts" / "iuac_core" / "render_profile.py",
        ),
        (
            [project_root / "scripts" / "iuac_core" / "texture_swap_4k.py"],
            REPO_STAGE_DIR / "scripts" / "iuac_core" / "texture_swap_4k.py",
        ),
        (
            [project_root / "scripts" / "iuac_core" / "frustum_culling.py"],
            REPO_STAGE_DIR / "scripts" / "iuac_core" / "frustum_culling.py",
        ),
        (
            [project_root / "scripts" / "iuac_core" / "lookdev_b45_hook.py"],
            REPO_STAGE_DIR / "scripts" / "iuac_core" / "lookdev_b45_hook.py",
        ),
        (
            [project_root / "04_Trabajo en equipo" / "sectores_escena.json", kit_dir / "sectores_escena.json"],
            REPO_STAGE_DIR / "04_Trabajo en equipo" / "sectores_escena.json",
        ),
        (
            [project_root / "04_Trabajo en equipo" / "catalogo_hero_4k.json"],
            REPO_STAGE_DIR / "04_Trabajo en equipo" / "catalogo_hero_4k.json",
        ),
        (
            [project_root / "colab" / "colab_video_render.py"],
            REPO_STAGE_DIR / "colab" / "colab_video_render.py",
        ),
        (
            [project_root / "scripts" / "storyboard" / "render_storyboard_l4_t4.py"],
            REPO_STAGE_DIR / "scripts" / "storyboard" / "render_storyboard_l4_t4.py",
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


def _sync_dir_incremental(
    src_dir: Path,
    dst_dir: Path,
    allowed_rel_files: set[str] | None = None,
) -> int:
    if not src_dir.is_dir():
        return 0
    copied = 0
    if allowed_rel_files is not None:
        candidates = []
        for rel_s in sorted(allowed_rel_files):
            rel_norm = str(rel_s).replace("\\", "/").lstrip("/")
            if rel_norm.startswith("tex_base/"):
                rel_norm = rel_norm[len("tex_base/") :]
            f = src_dir / rel_norm
            if f.is_file():
                candidates.append((Path(rel_norm), f))
    else:
        candidates = [(f.relative_to(src_dir), f) for f in src_dir.rglob("*") if f.is_file()]

    for rel, f in candidates:
        dst = dst_dir / rel
        if dst.is_file() and dst.stat().st_size == f.stat().st_size:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(dst.suffix + ".part")
        shutil.copy2(f, tmp)
        os.replace(tmp, dst)
        copied += 1
    return copied


def _sha256_file_quick(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_local_tex4k(project_root: Path) -> Path | None:
    src = project_root / "escenas" / "assets" / "textures_4k_hero"
    if not src.is_dir():
        return None
    dst = POOL_CACHE_DIR / "textures_4k_hero"
    key = f"{src.resolve()}->{dst.resolve()}"
    if key in _SYNCED_TEX4K_ROOTS and (dst / "manifest_4k_hero.json").is_file():
        return dst
    n = _sync_dir_incremental(src, dst)
    if n:
        print(f"[POOL] textures_4k_hero sincronizado incrementalmente ({n} archivos).", flush=True)
    _SYNCED_TEX4K_ROOTS.add(key)
    return dst


def ensure_local_blend(
    project_root: Path,
    blend_rel: str,
    *,
    view_layer: str | None = None,
    selective_vl_sync: bool = False,
) -> Path:
    eff_rel = str(blend_rel or "").strip()
    if eff_rel.lower() == "auto":
        cur_p = project_root / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "releases" / "CURRENT.json"
        cur_data = safe_read_json(cur_p) or {}
        if not cur_data.get("blend_rel"):
            raise FileNotFoundError(f"No se pudo resolver CURRENT.json en {cur_p}")
        eff_rel = str(cur_data["blend_rel"]).replace("\\", "/")
    elif eff_rel.lower() == "auto_video":
        cur_p = project_root / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "releases" / "VIDEO_CONTINUO_30FPS_CURRENT.json"
        cur_data = safe_read_json(cur_p) or {}
        if not cur_data.get("blend_rel"):
            raise FileNotFoundError(f"No se pudo resolver VIDEO_CONTINUO_30FPS_CURRENT.json en {cur_p}")
        eff_rel = str(cur_data["blend_rel"]).replace("\\", "/")
    src = project_root / Path(eff_rel)
    if not src.is_file():
        raise FileNotFoundError(f"No existe el blend en Drive: {src}")
    POOL_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    is_shared_release = (
        src.parent.name == "releases"
        and (src.parent.parent / "tex_base_shared").is_dir()
    )
    manifest_data: dict[str, Any] = {}
    if is_shared_release:
        rel_stem = src.name.replace("_UNPACKED.blend", "")
        man_cand = src.parent / f"{rel_stem}_manifest.json"
        if man_cand.is_file():
            manifest_data = safe_read_json(man_cand) or {}
        shared_src = src.parent.parent / "tex_base_shared"
        shared_dst = POOL_CACHE_DIR / "render_pkg_t4" / "tex_base_shared"
        allowed: set[str] | None = None
        if selective_vl_sync and view_layer:
            vl_map = manifest_data.get("view_layer_files") or {}
            if isinstance(vl_map, dict) and view_layer in vl_map:
                allowed = {str(x) for x in vl_map[view_layer]}
        s_key = f"{shared_src.resolve()}->{shared_dst.resolve()}"
        if allowed is None and s_key in _SYNCED_SHARED_FULL_ROOTS and shared_dst.is_dir():
            n_tex = 0
        else:
            n_tex = _sync_dir_incremental(shared_src, shared_dst, allowed_rel_files=allowed)
            if allowed is None:
                _SYNCED_SHARED_FULL_ROOTS.add(s_key)
        if n_tex:
            scope = f"VL={view_layer} selectivo" if allowed is not None else "completo"
            print(f"[POOL] tex_base_shared sincronizado ({n_tex} archivos, {scope}).", flush=True)
        dst = POOL_CACHE_DIR / "render_pkg_t4" / "releases" / src.name
    elif "render_pkg_t4" in src.parent.name or src.name == "10_MAESTRO_T4_UNPACKED.blend":
        man_cand = src.parent / "manifest_render_pkg.json"
        if man_cand.is_file():
            manifest_data = safe_read_json(man_cand) or {}
        # Preservar nombre de carpeta padre para evitar colisiones entre render_pkg_t4 / l9 / l10
        pkg_dst = POOL_CACHE_DIR / src.parent.name
        allowed = None
        if selective_vl_sync and view_layer:
            vl_map = manifest_data.get("view_layer_files") or {}
            if isinstance(vl_map, dict) and view_layer in vl_map:
                allowed = {str(x) for x in vl_map[view_layer]}
        n_tex = _sync_dir_incremental(src.parent / "tex_base", pkg_dst / "tex_base", allowed_rel_files=allowed)
        if n_tex:
            print(f"[POOL] {src.parent.name}/tex_base sincronizado incrementalmente ({n_tex} archivos).", flush=True)
        dst = pkg_dst / src.name
    else:
        dst = POOL_CACHE_DIR / src.name

    dst.parent.mkdir(parents=True, exist_ok=True)
    src_sz = src.stat().st_size
    expected_sha = str(manifest_data.get("blend_sha256") or "").strip().lower()
    sidecar = dst.with_suffix(dst.suffix + ".sha256")

    if dst.is_file() and dst.stat().st_size == src_sz:
        if not expected_sha:
            return dst
        if sidecar.is_file() and sidecar.read_text(encoding="utf-8").strip().lower() == expected_sha:
            return dst
        if _sha256_file_quick(dst).lower() == expected_sha:
            sidecar.write_text(expected_sha + "\n", encoding="utf-8")
            return dst

    t0 = time.time()
    print(f"[POOL] Copiando {src.name} ({src_sz / 1048576:.1f} MiB) a SSD local...", flush=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    shutil.copy2(src, tmp)
    if tmp.stat().st_size != src_sz:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Copia incompleta de {src.name}")
    actual_sha = _sha256_file_quick(tmp).lower()
    if expected_sha and actual_sha != expected_sha:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"SHA-256 mismatch al copiar {src.name}: got={actual_sha[:12]} exp={expected_sha[:12]}")
    os.replace(tmp, dst)
    sidecar.write_text(actual_sha + "\n", encoding="utf-8")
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
    try:
        locks = _fuse_retry(lambda: sorted(claimed_dir.glob("*.lock")), retries=3, base_delay=0.5) or []
    except OSError:
        return 0
    for lf in locks:
        data = safe_read_json(lf)
        if data is None:
            continue
        hb = parse_iso_utc(str(data.get("heartbeat_utc") or data.get("claimed_at_utc") or ""))
        ttl = int(data.get("ttl_s", DEFAULT_LOCK_TTL_S))
        if hb is not None and (now_dt - hb).total_seconds() > ttl:
            try:
                _fuse_retry(lambda p=lf: p.unlink(missing_ok=True), retries=3, base_delay=0.4)
                removed += 1
                print(f"[POOL] Lock vencido liberado: {lf.name}", flush=True)
            except Exception:
                pass
    return removed


def list_pending_jobs(
    pending_dir: Path,
    *,
    shuffle_within_priority: bool = True,
) -> list[tuple[tuple[int, str], Path, dict[str, Any]]]:
    groups: dict[int, list[tuple[tuple[int, str], Path, dict[str, Any]]]] = {}
    try:
        jfiles = _fuse_retry(lambda: sorted(pending_dir.glob("*.json")), retries=3, base_delay=0.5) or []
    except OSError:
        return []
    for jf in jfiles:
        if jf.name.endswith(".tmp"):
            continue
        data = safe_read_json(jf)
        if not data:
            continue
        prio = int(data.get("priority", 50))
        jid = str(data.get("job_id") or jf.stem)
        groups.setdefault(prio, []).append(((prio, jid), jf, data))
    out: list[tuple[tuple[int, str], Path, dict[str, Any]]] = []
    for prio in sorted(groups.keys()):
        bucket = groups[prio]
        if shuffle_within_priority and len(bucket) > 1:
            random.shuffle(bucket)
        else:
            bucket.sort(key=lambda x: x[0])
        out.extend(bucket)
    return out


def video_chunk_all_frames_exist(project_root: Path, job: dict[str, Any]) -> tuple[bool, int]:
    out_dir = project_root / Path(job["out_rel_dir"])
    f_start = int(job["frame_start"])
    f_end = int(job["frame_end"])
    f_step = max(1, int(job.get("frame_step", 1)))
    shard_size = max(0, int(job.get("shard_size", 0)))
    frames = list(range(f_start, f_end + 1, f_step))
    ok_cnt = 0
    for f in frames:
        p = out_dir / _frame_rel_path(f, shard_size)
        if p.is_file() and p.stat().st_size > 10_000:
            ok_cnt += 1
    return (len(frames) > 0 and ok_cnt == len(frames)), ok_cnt


def pilot_output_exists(project_root: Path, job: dict[str, Any]) -> tuple[bool, Path]:
    shot = str(job["shot"]).upper()
    out_dir = project_root / Path(job["out_rel_dir"])
    fname = str(job.get("expected_file") or PILOT_EXPECTED_FILES.get(shot) or f"{shot}.png")
    out_p = out_dir / fname
    return _verify_png_quick(out_p), out_p


def storyboard_output_exists(project_root: Path, job: dict[str, Any]) -> tuple[bool, Path]:
    sid = str(job["shot"]).strip().lower()
    out_dir = project_root / Path(job["out_rel_dir"])
    fname = str(job.get("expected_file") or f"{sid}_raw.png")
    rep_name = str(job.get("report_file") or f"shot_{sid}.json")
    out_p = out_dir / fname
    rep_p = out_dir / rep_name
    return (_verify_png_quick(out_p) and rep_p.is_file() and rep_p.stat().st_size > 20), out_p


def _copy_atomic(src: Path, dst: Path) -> None:
    def _do() -> None:
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(dst.suffix + f".{os.getpid()}.part")
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)

    _fuse_retry(_do, retries=3, base_delay=0.8)


def try_claim_job(
    claimed_dir: Path,
    job_id: str,
    worker_id: str,
    ttl_s: int,
    confirm_sleep_range: tuple[float, float] = (2.5, 5.0),
) -> tuple[Path | None, dict[str, Any] | None]:
    try:
        existing = _fuse_retry(lambda: list(claimed_dir.glob(f"{job_id}.*.lock")), retries=3, base_delay=0.5) or []
    except OSError:
        return None, None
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
    try:
        safe_write_json(lock_path, lock_data)
    except OSError:
        return None, None
    # Pausa aleatoria ampliada para evitar estampidas en 29+ montajes Google Drive FUSE
    lo_s, hi_s = confirm_sleep_range
    if hi_s > 0:
        time.sleep(random.uniform(lo_s, hi_s))

    try:
        contenders = sorted(p.name for p in (_fuse_retry(lambda: list(claimed_dir.glob(f"{job_id}.*.lock")), retries=3, base_delay=0.5) or []))
    except OSError:
        try:
            lock_path.unlink(missing_ok=True)
        except Exception:
            pass
        return None, None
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
    spp = int(job.get("spp", 128))
    res = str(job.get("res", "2560x1440"))
    tex_limit = str(job.get("tex_limit", "OFF")).upper()
    if tex_limit in ("", "NONE"):
        tex_limit = "OFF"
    iter_num = int(job.get("iter", 1))
    blend_rel = str(job["blend_rel"])
    out_drive = project_root / Path(job["out_rel_dir"])
    out_drive.mkdir(parents=True, exist_ok=True)

    if not _is_gpu_healthy():
        raise T4HandoffError(
            "GPU perdida antes de iniciar pilot_shot",
            action="SWAP_NEW_T4",
            reason="GPU_LOST",
        )

    local_blend = ensure_local_blend(
        project_root,
        blend_rel,
        view_layer=str(job.get("view_layer") or "") or None,
        selective_vl_sync=bool(job.get("selective_vl_sync", False)),
    )
    tex4k_dir = ensure_local_tex4k(project_root)
    render_script = _ACTIVE_REPO_DIR / "scripts" / "realismo" / "render_piloto_l4.py"
    if not render_script.is_file():
        raise FileNotFoundError(f"Falta render_piloto_l4.py en {render_script}")

    out_local = POOL_WORK_DIR / str(job["job_id"])
    shutil.rmtree(out_local, ignore_errors=True)
    out_local.mkdir(parents=True, exist_ok=True)
    shot_rep = f"pilot_shot_{shot}.json"

    last_rc = -1
    used_backend = "OPTIX"
    used_tile = 0
    t0 = time.time()
    for att_idx, (backend, tile_ov, use_fc) in enumerate(LOSSLESS_RETRY_LADDER):
        if not _is_gpu_healthy():
            raise T4HandoffError(
                f"GPU perdida durante intento {att_idx + 1} en {shot}",
                action="SWAP_NEW_T4",
                reason="GPU_LOST",
            )
        used_backend = backend
        used_tile = int(tile_ov or 0)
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
            "--tex-limit", tex_limit,
            "--backend", backend,
            "--prune-excluded",
            "--enable-b45-lookdev",
            "--report-name", shot_rep,
            "--out-dir", str(out_local),
            "--golden-hdri", str(golden_hdri),
        ]
        if use_fc:
            cmd.append("--frustum-cull")
        if tile_ov is not None:
            cmd.extend(["--tile-size", str(tile_ov)])
        if tex4k_dir is not None and tex4k_dir.is_dir():
            cmd.extend(["--tex4k-dir", str(tex4k_dir)])
        print(
            f"[POOL] Render pilot_shot {shot} (backend={backend}, tile={tile_ov or 'auto'}, fc={use_fc}, "
            f"tex={tex_limit}, spp={spp}, res={res}) intento {att_idx + 1}/{len(LOSSLESS_RETRY_LADDER)}",
            flush=True,
        )
        last_rc = subprocess.call(cmd)
        if last_rc == 0:
            break
        if not _is_gpu_healthy():
            raise T4HandoffError(
                f"GPU perdida tras rc={last_rc} en {shot}",
                action="SWAP_NEW_T4",
                reason="GPU_LOST",
            )
        if att_idx + 1 < len(LOSSLESS_RETRY_LADDER):
            nxt = LOSSLESS_RETRY_LADDER[att_idx + 1]
            print(f"[POOL] Reintento SIN PERDIDA {shot}: rc={last_rc} -> backend={nxt[0]} tile={nxt[1] or 'auto'} fc={nxt[2]}", flush=True)
            continue

    if last_rc != 0:
        if last_rc in (-9, 137):
            raise T4HandoffError(
                f"OOM fisico persistente en {shot} tras escalera sin perdida (rc={last_rc})",
                action="ESCALATE_HIGHER_RAM_GPU",
                reason="HARDWARE_RAM_EXCEEDED",
                ram_peak_mb=None,
                top_heavy=[],
            )
        raise RuntimeError(f"pilot_shot {shot} falló con rc={last_rc} (backend={used_backend}, tex={tex_limit})")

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
        "backend_used": used_backend,
        "tile_size_override": used_tile,
        "tex_limit_used": tex_limit,
        "spp": spp,
        "elapsed_s": round(time.time() - t0, 2),
        "copied_files": copied,
        "shot_meta": shot_meta,
    }


def run_storyboard_shot(
    project_root: Path,
    job: dict[str, Any],
    golden_hdri: Path,
    *,
    repo_dir: Path | None = None,
    worker_id: str = "t4_worker",
) -> dict[str, Any]:
    sid = str(job["shot"]).strip().lower()
    zone = str(job.get("zone") or "").strip().lower()
    q_tier = str(job.get("quality_tier") or "storyboard_2_0").strip().lower()
    spp = int(job.get("samples") or job.get("spp") or 256)
    thr = float(job.get("adaptive_threshold") or 0.008)
    min_spp = int(job.get("adaptive_min_samples") or 48)
    res = str(job.get("res") or "3840x2160")
    tex_limit = str(job.get("tex_limit") or "OFF").upper()
    if tex_limit in ("", "NONE", "0"):
        tex_limit = "OFF"
    blend_rel = str(job.get("blend_rel") or "auto")
    out_drive = project_root / Path(job["out_rel_dir"])
    out_drive.mkdir(parents=True, exist_ok=True)
    expected_png = str(job.get("expected_file") or f"{sid}_raw.png")
    shot_rep = str(job.get("report_file") or f"shot_{sid}.json")

    if not _is_gpu_healthy():
        raise T4HandoffError(
            f"GPU perdida antes de iniciar storyboard_shot {sid}",
            action="SWAP_NEW_T4",
            reason="GPU_LOST",
        )

    eff_repo = Path(repo_dir) if repo_dir is not None else _ACTIVE_REPO_DIR
    sb_script = eff_repo / "scripts" / "storyboard" / "render_storyboard_l4_t4.py"
    if not sb_script.is_file():
        raise FileNotFoundError(f"Falta render_storyboard_l4_t4.py en {sb_script}")

    local_blend = ensure_local_blend(project_root, blend_rel)
    tex4k_dir = ensure_local_tex4k(project_root)
    eff_golden = ensure_golden_hdri(tex4k_dir) if (tex4k_dir is not None and not golden_hdri.is_file()) else golden_hdri

    out_local = POOL_WORK_DIR / str(job["job_id"])
    shutil.rmtree(out_local, ignore_errors=True)
    out_local.mkdir(parents=True, exist_ok=True)

    re_gpu_peak = re.compile(r"Peak:([0-9]+(?:\.[0-9]+)?)M")
    re_mem_peak = re.compile(r"\(Peak ([0-9]+(?:\.[0-9]+)?)M\)")
    last_rc = -1
    used_backend = "OPTIX"
    used_tile = 0
    cycles_vram_peak_mb = 0.0
    cycles_mem_peak_mb = 0.0
    t0 = time.time()

    for att_idx, (backend, tile_ov, use_fc) in enumerate(LOSSLESS_RETRY_LADDER):
        if not _is_gpu_healthy():
            raise T4HandoffError(
                f"GPU perdida durante intento {att_idx + 1} en storyboard_shot {sid}",
                action="SWAP_NEW_T4",
                reason="GPU_LOST",
            )
        used_backend = backend
        used_tile = int(tile_ov or 0)
        cmd = [
            str(B45_BIN), "-b", "--factory-startup",
            str(local_blend),
            "--python-exit-code", "1",
            "--python", str(sb_script),
            "--", "--in-blender",
            "--blend", str(local_blend),
            "--shots", sid,
            "--quality-tier", q_tier,
            "--spp", str(spp),
            "--adaptive-threshold", str(thr),
            "--adaptive-min-samples", str(min_spp),
            "--res", res,
            "--tex-limit", tex_limit,
            "--backend", backend,
            "--prune-excluded",
            "--enable-b45-lookdev",
            "--output-suffix", "_raw",
            "--report-name", shot_rep,
            "--out-dir", str(out_local),
            "--golden-hdri", str(eff_golden),
        ]
        if zone:
            cmd.extend(["--zone-override", zone])
        if use_fc:
            cmd.append("--frustum-cull")
        else:
            cmd.append("--no-frustum-cull")
        if tile_ov is not None:
            cmd.extend(["--tile-size", str(tile_ov)])
        if tex4k_dir is not None and tex4k_dir.is_dir():
            cmd.extend(["--tex4k-dir", str(tex4k_dir)])
        print(
            f"[POOL] Render storyboard_shot {sid} (zone={zone}, tier={q_tier}, spp={spp}, thr={thr}, "
            f"res={res}, bk={backend}, tile={tile_ov or 'auto'}, fc={use_fc}, tex={tex_limit}) "
            f"intento {att_idx + 1}/{len(LOSSLESS_RETRY_LADDER)}",
            flush=True,
        )
        cycles_vram_peak_mb = 0.0
        cycles_mem_peak_mb = 0.0
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        assert proc.stdout is not None
        for line in proc.stdout:
            print(line, end="", flush=True)
            for m in re_gpu_peak.finditer(line):
                cycles_vram_peak_mb = max(cycles_vram_peak_mb, float(m.group(1)))
            for m in re_mem_peak.finditer(line):
                cycles_mem_peak_mb = max(cycles_mem_peak_mb, float(m.group(1)))
        last_rc = int(proc.wait())
        if last_rc == 0:
            break
        if not _is_gpu_healthy():
            raise T4HandoffError(
                f"GPU perdida tras rc={last_rc} en storyboard_shot {sid}",
                action="SWAP_NEW_T4",
                reason="GPU_LOST",
            )
        if att_idx + 1 < len(LOSSLESS_RETRY_LADDER):
            nxt = LOSSLESS_RETRY_LADDER[att_idx + 1]
            print(
                f"[POOL] Reintento SIN PERDIDA {sid}: rc={last_rc} -> "
                f"backend={nxt[0]} tile={nxt[1] or 'auto'} fc={nxt[2]}",
                flush=True,
            )

    if last_rc != 0:
        if last_rc in (-9, 137):
            raise T4HandoffError(
                f"OOM fisico persistente en storyboard_shot {sid} tras escalera sin perdida (rc={last_rc})",
                action="ESCALATE_HIGHER_RAM_GPU",
                reason="HARDWARE_RAM_EXCEEDED",
                ram_peak_mb=cycles_mem_peak_mb or None,
                top_heavy=[],
            )
        raise RuntimeError(f"storyboard_shot {sid} falló con rc={last_rc} (backend={used_backend}, tex={tex_limit})")

    rep_path = out_local / shot_rep
    rep_data = safe_read_json(rep_path) or {}
    shots_info = rep_data.get("shots", [])
    shot_meta = dict(shots_info[0]) if shots_info else {}
    if cycles_vram_peak_mb > 0.0:
        shot_meta["vram_peak_mb"] = round(cycles_vram_peak_mb, 1)
        shot_meta["vram_used_mb"] = round(cycles_vram_peak_mb, 1)
    if cycles_mem_peak_mb > 0.0:
        shot_meta["cycles_mem_peak_mb"] = round(cycles_mem_peak_mb, 1)
    shot_meta["backend_used"] = used_backend
    shot_meta["tile_size_override"] = used_tile
    shot_meta["worker_id"] = worker_id
    if shots_info:
        rep_data["shots"] = [shot_meta]
    else:
        rep_data["shots"] = [shot_meta]
    safe_write_json(rep_path, rep_data)

    status = str(shot_meta.get("status", "UNKNOWN"))
    if status in ("BLACK_FRAME_ALERT", "MAGENTA_TEXTURE_ALERT"):
        raise RuntimeError(f"QA post-render falló en {sid}: {status} {shot_meta}")

    png_local = out_local / expected_png
    if not _verify_png_quick(png_local):
        raise RuntimeError(f"PNG inválido o corrupto en storyboard_shot {sid}: {png_local}")

    copied: list[str] = []
    for fname in (expected_png, shot_rep):
        fp = out_local / fname
        if fp.is_file() and fp.stat().st_size > 0:
            _copy_atomic(fp, out_drive / fname)
            copied.append(fname)

    shutil.rmtree(out_local, ignore_errors=True)
    return {
        "kind": "storyboard_shot",
        "shot": sid,
        "zone": zone,
        "preset": str(shot_meta.get("preset") or job.get("preset") or ""),
        "backend_used": used_backend,
        "tile_size_override": used_tile,
        "tex_limit_used": tex_limit,
        "samples": int(shot_meta.get("samples") or spp),
        "res": res,
        "ram_peak_mb": shot_meta.get("ram_peak_mb"),
        "vram_peak_mb": shot_meta.get("vram_peak_mb"),
        "elapsed_s": round(time.time() - t0, 2),
        "copied_files": copied,
        "shot_meta": shot_meta,
    }


def run_video_chunk(
    project_root: Path,
    job: dict[str, Any],
    golden_hdri: Path | None = None,
    *,
    repo_dir: Path | None = None,
    worker_id: str = "t4_worker",
    hb: HeartbeatLoop | None = None,
) -> dict[str, Any]:
    blend_rel = str(job["blend_rel"])
    out_drive = project_root / Path(job["out_rel_dir"])
    out_drive.mkdir(parents=True, exist_ok=True)
    if not _is_gpu_healthy():
        raise T4HandoffError(
            "GPU perdida antes de iniciar video_chunk",
            action="SWAP_NEW_T4",
            reason="GPU_LOST",
        )
    eff_repo = Path(repo_dir) if repo_dir is not None else _ACTIVE_REPO_DIR
    new_rev = _try_git_pull_ff(eff_repo)
    if new_rev is not None and hb is not None:
        hb.update_state(git_rev=new_rev)
    local_blend = ensure_local_blend(
        project_root,
        blend_rel,
        view_layer=str(job.get("view_layer") or "") or None,
        selective_vl_sync=bool(job.get("selective_vl_sync", False)),
    )
    tex4k_dir = ensure_local_tex4k(project_root)
    eff_golden = golden_hdri if (golden_hdri is not None and golden_hdri.is_file()) else ensure_golden_hdri(tex4k_dir)
    video_script = eff_repo / "colab" / "colab_video_render.py"
    if not video_script.is_file():
        raise FileNotFoundError(f"Falta colab_video_render.py en {video_script}")

    preset = str(job.get("preset", "VIDEO_CONTINUO_AUTO_QUEUE"))
    f_start = int(job["frame_start"])
    f_end = int(job["frame_end"])
    f_step = max(1, int(job.get("frame_step", 1)))
    fps = int(job.get("fps", 30))
    samples = int(job.get("samples", 256))
    noise_thr = float(job.get("adaptive_threshold", 0.010))
    min_spp = int(job.get("adaptive_min_samples", 48))
    shutter = float(job.get("shutter", 0.35))
    zone = str(job.get("zone") or "").strip().lower()
    meta_rel = str(job.get("meta_json_rel") or "").strip()
    shard_size = max(0, int(job.get("shard_size", 0)))
    sync_every = max(1, int(job.get("sync_every", 4)))
    tex_limit = str(job.get("tex_limit", "OFF")).upper()
    if tex_limit in ("", "NONE", "0"):
        tex_limit = "OFF"
    res_x = int(job.get("res_x", 1280))
    res_y = int(job.get("res_y", 720))

    out_local = POOL_WORK_DIR / str(job["job_id"])
    shutil.rmtree(out_local, ignore_errors=True)
    out_local.mkdir(parents=True, exist_ok=True)

    meta_path = (project_root / Path(meta_rel)) if meta_rel else None
    if meta_path is not None and not meta_path.is_file():
        alt_meta = eff_repo / Path(meta_rel)
        meta_path = alt_meta if alt_meta.is_file() else None

    last_rc = -1
    t0 = time.time()
    used_backend = "OPTIX"
    for att_idx, (backend, tile_ov, use_fc) in enumerate(LOSSLESS_RETRY_LADDER):
        if not _is_gpu_healthy():
            raise T4HandoffError(
                f"GPU perdida en intento {att_idx + 1} de video_chunk {job['job_id']}",
                action="SWAP_NEW_T4",
                reason="GPU_LOST",
            )
        used_backend = backend
        cmd = [
            str(B45_BIN), "-b", "--factory-startup",
            str(local_blend),
            "--python-exit-code", "1",
            "--python", str(video_script),
            "--",
            "--preset", preset,
            "--output-dir", str(out_local),
            "--existing-dir", str(out_drive),
            "--sync-drive-dir", str(out_drive),
            "--sync-every", str(sync_every),
            "--shard-size", str(shard_size),
            "--start", str(f_start),
            "--end", str(f_end),
            "--step", str(f_step),
            "--fps", str(fps),
            "--samples", str(samples),
            "--noise-threshold", str(noise_thr),
            "--adaptive-min-samples", str(min_spp),
            "--shutter", str(shutter),
            "--res-x", str(res_x),
            "--res-y", str(res_y),
            "--texture-limit", tex_limit,
            "--backend", backend,
            "--prune-excluded",
            "--no-placeholder",
            "--enable-b45-lookdev",
            "--worker-id", worker_id,
        ]
        if zone:
            cmd.extend(["--zone-override", zone])
        if meta_path is not None:
            cmd.extend(["--meta-json", str(meta_path)])
        if eff_golden is not None and eff_golden.is_file():
            cmd.extend(["--golden-hdri", str(eff_golden)])
        if use_fc:
            cmd.append("--frustum-cull")
        if tile_ov is not None:
            cmd.extend(["--tile-size", str(tile_ov)])
        if tex4k_dir is not None and tex4k_dir.is_dir():
            cmd.extend(["--tex4k-dir", str(tex4k_dir)])
        print(
            f"[POOL] Render video_chunk {job['job_id']} [{f_start}..{f_end} step {f_step}] "
            f"(zone={zone or 'auto'}, bk={backend}, tile={tile_ov or 'auto'}, tex={tex_limit}, "
            f"spp={samples}, thr={noise_thr}, {res_x}x{res_y}@{fps}fps, shard={shard_size})",
            flush=True,
        )
        last_rc = subprocess.call(cmd)
        if last_rc == 0:
            break
        if not _is_gpu_healthy():
            raise T4HandoffError(
                f"GPU perdida en video_chunk {job['job_id']} (rc={last_rc})",
                action="SWAP_NEW_T4",
                reason="GPU_LOST",
            )
    if last_rc != 0:
        if last_rc in (-9, 137):
            raise T4HandoffError(
                f"OOM fisico persistente en video_chunk {job['job_id']} (rc={last_rc})",
                action="ESCALATE_HIGHER_RAM_GPU",
                reason="HARDWARE_RAM_EXCEEDED",
            )
        raise RuntimeError(f"video_chunk {job['job_id']} falló con rc={last_rc} (backend={used_backend})")

    expected_frames = list(range(f_start, f_end + 1, f_step))
    missing_after: list[int] = []
    for f in expected_frames:
        rel_p = _frame_rel_path(f, shard_size)
        dst_p = out_drive / rel_p
        if not (dst_p.is_file() and dst_p.stat().st_size > 10_000):
            src_p = out_local / rel_p
            if src_p.is_file() and src_p.stat().st_size > 10_000:
                _copy_atomic(src_p, dst_p)
            else:
                missing_after.append(f)
    if missing_after:
        raise RuntimeError(f"video_chunk {job['job_id']} incompleto tras sync: faltan {len(missing_after)} frames ({missing_after[:8]})")

    shutil.rmtree(out_local, ignore_errors=True)
    elapsed_s = round(time.time() - t0, 2)
    return {
        "kind": "video_chunk",
        "preset": preset,
        "zone": zone,
        "dark_interior": bool(job.get("dark_interior", False)),
        "frame_start": f_start,
        "frame_end": f_end,
        "frame_step": f_step,
        "frames_expected": len(expected_frames),
        "fps": fps,
        "res_x": res_x,
        "res_y": res_y,
        "samples": samples,
        "shard_size": shard_size,
        "backend_used": used_backend,
        "tex_limit_used": tex_limit,
        "worker_id": worker_id,
        "elapsed_s": elapsed_s,
        "sec_per_frame": round(elapsed_s / max(1, len(expected_frames)), 2),
    }


def main() -> int:
    global _ACTIVE_REPO_DIR
    ap = argparse.ArgumentParser(description="Worker para pool de T4 gratuitas en Google Drive.")
    ap.add_argument("--project-root", required=True)
    ap.add_argument("--repo-dir", default="", help="Repo GitHub clonado local (evita sync_code_from_drive).")
    ap.add_argument("--worker-id", default="auto")
    ap.add_argument("--poll-seconds", type=int, default=10)
    ap.add_argument("--max-idle-minutes", type=float, default=8.0)
    ap.add_argument("--stagger-max-s", type=float, default=4.0)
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
    if not args.once and float(args.stagger_max_s) > 0:
        delay = random.uniform(0.0, float(args.stagger_max_s))
        print(f"[POOL] Arranque escalonado ({delay:.2f}s) para reducir contencion FUSE...", flush=True)
        time.sleep(delay)
    gpu_info = check_gpu(require_gpu=bool(args.require_gpu))
    host_ram_gb = _host_ram_gb()
    clear_handoff_if_satisfied(pool_root, host_ram_gb)
    ensure_blender45()
    if args.repo_dir and (Path(args.repo_dir) / "scripts" / "storyboard" / "render_storyboard_l4_t4.py").is_file():
        _ACTIVE_REPO_DIR = Path(args.repo_dir).resolve()
        print(f"[POOL] Usando repo GitHub local: {_ACTIVE_REPO_DIR} (omitiendo sync_code_from_drive)", flush=True)
    else:
        _ACTIVE_REPO_DIR = REPO_STAGE_DIR
        sync_code_from_drive(project_root)
    golden_hdri = ensure_golden_hdri(project_root / "escenas" / "assets" / "textures_4k_hero")

    worker_file = workers_dir / f"{worker_id}.json"
    w_state: dict[str, Any] = {
        "worker_id": worker_id,
        "git_rev": _repo_git_rev(_ACTIVE_REPO_DIR),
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
                if job.get("requires_high_ram") and host_ram_gb < 20.0:
                    print(f"[POOL] Saltando {job_id} (requires_high_ram=True, host_ram={host_ram_gb} GiB)", flush=True)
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
                    elif kind == "storyboard_shot":
                        exists, out_p = storyboard_output_exists(project_root, job)
                        if exists:
                            print(f"[POOL] Omitido {job_id} (ya existe {out_p.name})", flush=True)
                            result = {"skipped_existing": True, "file": out_p.name}
                        else:
                            result = run_storyboard_shot(
                                project_root,
                                job,
                                golden_hdri,
                                repo_dir=_ACTIVE_REPO_DIR,
                                worker_id=worker_id,
                            )
                    elif kind == "video_chunk":
                        all_ok, ok_cnt = video_chunk_all_frames_exist(project_root, job)
                        if all_ok:
                            print(f"[POOL] Omitido {job_id} ({ok_cnt} frames ya validos en Drive)", flush=True)
                            result = {
                                "skipped_existing": True,
                                "frames_expected": ok_cnt,
                                "samples": int(job.get("samples", 0)),
                                "dark_interior": bool(job.get("dark_interior", False)),
                                "zone": str(job.get("zone") or ""),
                            }
                        else:
                            result = run_video_chunk(
                                project_root,
                                job,
                                golden_hdri,
                                repo_dir=_ACTIVE_REPO_DIR,
                                worker_id=worker_id,
                                hb=hb,
                            )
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
                except T4HandoffError as hf:
                    completed_list = sorted(p.stem for p in done_dir.glob("*.result.json"))
                    pending_list = sorted(p.stem for p in pending_dir.glob("*.json"))
                    if hf.action == "ESCALATE_HIGHER_RAM_GPU":
                        job["requires_high_ram"] = True
                        job["last_error"] = str(hf)
                        job["last_worker"] = worker_id
                        safe_write_json(job_path, job)
                        alert_msg = "[ALERTA_ESCALAR_RAM] NO relevar a otra T4 igual — escalar esta toma a GPU con más RAM (Colab L4 53 GB)"
                    else:
                        job["last_error"] = str(hf)
                        job["last_worker"] = worker_id
                        safe_write_json(job_path, job)
                        alert_msg = "[ALERTA_T4_RELEVO] Se requiere nueva T4 — calidad intacta en 128 spp / 4K / tex=OFF"
                    write_handoff_needed(
                        pool_root,
                        action=hf.action,
                        reason=hf.reason,
                        worker_id=worker_id,
                        completed_items=completed_list,
                        pending_items=pending_list,
                        last_error=str(hf),
                        resume_command=f"python colab/pool_t4_worker.py --project-root '{project_root}' --repo-dir '{_ACTIVE_REPO_DIR}' --require-gpu",
                        ram_peak_mb=hf.ram_peak_mb,
                        top_heavy_objects_textures=hf.top_heavy,
                    )
                    if hf.action == "ESCALATE_HIGHER_RAM_GPU":
                        hb.update_state(state="idle", current_job=None, last_error=str(hf))
                        print(alert_msg + " — continuando con el resto de la cola T4.", flush=True)
                        continue
                    hb.update_state(state="exhausted_needs_new_t4", current_job=None, last_error=str(hf))
                    print(alert_msg, flush=True)
                    return 2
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
