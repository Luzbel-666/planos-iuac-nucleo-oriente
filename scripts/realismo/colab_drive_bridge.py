#!/usr/bin/env python3
"""
scripts/realismo/colab_drive_bridge.py

Puente headless Google Drive <-> Colab via `rclone` (remoto `gdrive_iuac:`),
implementando:
  - `UPLOAD_BEFORE_GPU`: bloquea encender GPU Colab mientras falte paridad nube.
  - `DRIVE_HASH_LOCK`: compara `md5` local vs `rclone md5sum` real en Google Drive.
  - Descarga headless selectiva por View Layer (`--pull-on-colab`, `--transfers 16`).
  - Restauracion / guardado de `_colab_cache/` (Blender 4.5.9 + kernels OptiX `sm_75`).
  - Planificador delta de modo internet lento (`--low-bandwidth-colab`).

Seguridad:
  - NUNCA commitear `rclone.conf`.
  - Si se inyecta config efimera en `/tmp/rclone.conf`, se elimina siempre en `finally`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REMOTE = "gdrive_iuac:Planos IUAC"
DEFAULT_OPTIX_CACHE_NAME = "optix_cache_t4_b459.tar.zst"
DEFAULT_B45_TAR_NAME = "blender-4.5.9-linux-x64.tar.xz"


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def verify_drive_hash_lock(
    local_md5_map: dict[str, str],
    remote_md5_map: dict[str, str],
) -> dict[str, Any]:
    """Compara hashes MD5 locales vs nube (DRIVE_HASH_LOCK). Funcion pura testeable."""
    matched: list[str] = []
    mismatched: list[dict[str, str]] = []
    missing_remote: list[str] = []
    for rel_key, loc_md5 in sorted(local_md5_map.items()):
        norm_key = rel_key.replace("\\", "/").lstrip("/")
        rem_md5 = remote_md5_map.get(norm_key)
        if not rem_md5:
            missing_remote.append(norm_key)
        elif rem_md5.lower() != loc_md5.lower():
            mismatched.append({"path": norm_key, "local_md5": loc_md5.lower(), "remote_md5": rem_md5.lower()})
        else:
            matched.append(norm_key)
    ok = (len(mismatched) == 0) and (len(missing_remote) == 0) and (len(matched) > 0)
    return {
        "ok": ok,
        "policy": "DRIVE_HASH_LOCK",
        "upload_before_gpu_ready": ok,
        "matched_count": len(matched),
        "mismatched": mismatched,
        "missing_remote": missing_remote,
    }


def build_vl_files_list(manifest: dict[str, Any], view_layer: str | None = None) -> list[str]:
    """Extrae lista deduplicada de archivos tex_base_shared requeridos para un View Layer."""
    vl_map = manifest.get("view_layer_files") or {}
    if view_layer and view_layer in vl_map:
        raw_list = vl_map[view_layer]
    else:
        raw_list = manifest.get("all_tex_files") or [x for lst in vl_map.values() for x in lst]
    cleaned: set[str] = set()
    for item in raw_list:
        s = str(item).replace("\\", "/").lstrip("/")
        if s.startswith("tex_base/"):
            s = s[len("tex_base/") :]
        if s:
            cleaned.add(s)
    return sorted(cleaned)


def build_rclone_pull_cmd(
    *,
    remote_src: str,
    local_dst: str | Path,
    files_from: str | Path | None = None,
    rclone_conf: str | Path | None = None,
    transfers: int = 16,
    checkers: int = 16,
    rclone_bin: str = "rclone",
) -> list[str]:
    """Construye comando rclone headless de descarga rapida Drive -> Colab SSD."""
    cmd = [rclone_bin, "copy"]
    if rclone_conf:
        cmd.extend(["--config", str(rclone_conf)])
    cmd.extend([
        "--transfers", str(max(1, int(transfers))),
        "--checkers", str(max(1, int(checkers))),
        "--fast-list",
    ])
    if files_from:
        cmd.extend(["--files-from", str(files_from)])
    cmd.extend([str(remote_src), str(local_dst)])
    return cmd


def plan_low_bandwidth_delta(
    *,
    spec_path: Path,
    build_script_path: Path | None = None,
    sandbox_blend_path: Path | None = None,
    extra_textures: list[Path] | None = None,
    max_delta_mb: float = 65.0,
) -> dict[str, Any]:
    """Calcula el delta minimo para modo `--low-bandwidth-colab` (0 splits, 0 tar)."""
    files: list[dict[str, Any]] = []
    total_bytes = 0
    candidates: list[Path] = [spec_path]
    if build_script_path is not None:
        candidates.append(build_script_path)
    if sandbox_blend_path is not None:
        candidates.append(sandbox_blend_path)
    for tx in extra_textures or []:
        candidates.append(tx)
    for p in candidates:
        if p.is_file():
            sz = p.stat().st_size
            total_bytes += sz
            files.append({"path": str(p), "bytes": sz, "mb": round(sz / 1048576.0, 2)})
    total_mb = round(total_bytes / 1048576.0, 2)
    return {
        "mode": "low_bandwidth_colab",
        "files": files,
        "total_mb": total_mb,
        "max_delta_mb": max_delta_mb,
        "within_budget": total_mb <= max_delta_mb,
        "strategy": "sandbox_merge_on_colab" if sandbox_blend_path else "script_plus_textures_on_colab",
        "forbids_tar_and_chunks": True,
    }


def _parse_rclone_md5sum(stdout: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) == 2 and len(parts[0]) == 32:
            out[parts[1].strip().replace("\\", "/").lstrip("/")] = parts[0].lower()
    return out


def _cmd_verify_drive_hash(args: argparse.Namespace) -> int:
    rclone_bin = shutil.which("rclone")
    if not rclone_bin:
        print("[DRIVE_BRIDGE] ERROR rclone no esta instalado en PATH.", file=sys.stderr)
        return 1
    pkg_dir = REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4"
    rel_dir = pkg_dir / "releases"
    rel_id = str(args.release_id or "").strip()
    if not rel_id:
        cur_p = rel_dir / "CURRENT.json"
        if not cur_p.is_file():
            print("[DRIVE_BRIDGE] ERROR falta CURRENT.json y --release-id.", file=sys.stderr)
            return 1
        rel_id = str(json.loads(cur_p.read_text(encoding="utf-8")).get("release_id", ""))

    local_targets = [
        rel_dir / f"{rel_id}_UNPACKED.blend",
        rel_dir / f"{rel_id}_manifest.json",
        rel_dir / "CURRENT.json",
    ]
    local_map: dict[str, str] = {}
    for p in local_targets:
        if not p.is_file():
            print(f"[DRIVE_BRIDGE] ERROR falta archivo local: {p}", file=sys.stderr)
            return 1
        local_map[p.name] = md5_file(p)

    remote_rel = f"{args.remote_root}/escenas/trabajo/00_realismo/render_pkg_t4/releases"
    cmd = [rclone_bin, "md5sum"]
    if args.rclone_conf:
        cmd.extend(["--config", str(args.rclone_conf)])
    cmd.append(remote_rel)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"[DRIVE_BRIDGE] WARN rclone md5sum rc={proc.returncode}: {proc.stderr.strip()}", file=sys.stderr)
        result = verify_drive_hash_lock(local_map, {})
    else:
        remote_map = _parse_rclone_md5sum(proc.stdout)
        result = verify_drive_hash_lock(local_map, remote_map)
    result["release_id"] = rel_id
    result["remote_rel"] = remote_rel
    print(json.dumps(result, indent=2, ensure_ascii=False), flush=True)
    return 0 if result["ok"] else 2


def _cmd_pull_on_colab(args: argparse.Namespace) -> int:
    rclone_bin = shutil.which("rclone")
    if not rclone_bin:
        print("[DRIVE_BRIDGE] ERROR rclone no disponible.", file=sys.stderr)
        return 1
    tmp_conf: Path | None = None
    conf_path = Path(args.rclone_conf) if args.rclone_conf else None
    try:
        if args.rclone_conf_env and os.environ.get(args.rclone_conf_env):
            fd, nm = tempfile.mkstemp(prefix="rclone_", suffix=".conf", dir="/tmp" if Path("/tmp").is_dir() else None)
            os.close(fd)
            tmp_conf = Path(nm)
            tmp_conf.write_text(os.environ[args.rclone_conf_env], encoding="utf-8")
            conf_path = tmp_conf

        dst_root = Path(args.cache_dir)
        dst_root.mkdir(parents=True, exist_ok=True)
        rel_dst = dst_root / "render_pkg_t4" / "releases"
        rel_dst.mkdir(parents=True, exist_ok=True)
        rem_rel = f"{args.remote_root}/escenas/trabajo/00_realismo/render_pkg_t4/releases"
        rc1 = subprocess.run(build_rclone_pull_cmd(
            remote_src=rem_rel,
            local_dst=rel_dst,
            rclone_conf=conf_path,
            transfers=args.transfers,
            checkers=args.checkers,
            rclone_bin=rclone_bin,
        )).returncode
        if rc1 != 0:
            return rc1

        rel_id = str(args.release_id or "").strip()
        if not rel_id and (rel_dst / "CURRENT.json").is_file():
            rel_id = str(json.loads((rel_dst / "CURRENT.json").read_text(encoding="utf-8")).get("release_id", ""))
        man_p = rel_dst / f"{rel_id}_manifest.json"
        files_from_p: Path | None = None
        if man_p.is_file() and args.view_layer:
            man_data = json.loads(man_p.read_text(encoding="utf-8"))
            flist = build_vl_files_list(man_data, view_layer=args.view_layer)
            files_from_p = dst_root / f"vl_files_{args.view_layer}.txt"
            files_from_p.write_text("\n".join(flist) + "\n", encoding="utf-8")

        shared_dst = dst_root / "render_pkg_t4" / "tex_base_shared"
        shared_dst.mkdir(parents=True, exist_ok=True)
        rem_shared = f"{args.remote_root}/escenas/trabajo/00_realismo/render_pkg_t4/tex_base_shared"
        rc2 = subprocess.run(build_rclone_pull_cmd(
            remote_src=rem_shared,
            local_dst=shared_dst,
            files_from=files_from_p,
            rclone_conf=conf_path,
            transfers=args.transfers,
            checkers=args.checkers,
            rclone_bin=rclone_bin,
        )).returncode
        return rc2
    finally:
        if tmp_conf is not None:
            tmp_conf.unlink(missing_ok=True)


def _cmd_restore_cache(args: argparse.Namespace) -> int:
    rclone_bin = shutil.which("rclone")
    if not rclone_bin:
        print("[DRIVE_BRIDGE] ERROR rclone no disponible.", file=sys.stderr)
        return 1
    cache_dst = Path(args.cache_dir) / "_colab_cache"
    cache_dst.mkdir(parents=True, exist_ok=True)
    rem_cache = f"{args.remote_root}/_colab_cache"
    cmd = build_rclone_pull_cmd(
        remote_src=rem_cache,
        local_dst=cache_dst,
        rclone_conf=args.rclone_conf or None,
        transfers=8,
        checkers=8,
        rclone_bin=rclone_bin,
    )
    rc = subprocess.run(cmd).returncode
    if rc != 0:
        return rc
    optix_tar = cache_dst / DEFAULT_OPTIX_CACHE_NAME
    if optix_tar.is_file():
        subprocess.run(["tar", "-I", "zstd", "-xf", str(optix_tar), "-C", "/"], check=False)
    b45_tar = cache_dst / DEFAULT_B45_TAR_NAME
    if b45_tar.is_file() and not Path("/content/blender45/blender").is_file():
        Path("/content/blender45").mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-xf", str(b45_tar), "-C", "/content/blender45", "--strip-components=1"], check=False)
    return 0


def _cmd_save_cache(args: argparse.Namespace) -> int:
    rclone_bin = shutil.which("rclone")
    if not rclone_bin:
        print("[DRIVE_BRIDGE] ERROR rclone no disponible.", file=sys.stderr)
        return 1
    tmp_tar = Path("/tmp") / DEFAULT_OPTIX_CACHE_NAME if Path("/tmp").is_dir() else Path(DEFAULT_OPTIX_CACHE_NAME)
    sources = [p for p in ("/root/.cache/cycles/kernels", "/root/.nv/ComputeCache") if Path(p).is_dir()]
    if not sources:
        print("[DRIVE_BRIDGE] Sin directorios de cache OptiX para respaldar.", flush=True)
        return 0
    subprocess.run(["tar", "-I", "zstd", "-cf", str(tmp_tar), *sources], check=True)
    cmd = [rclone_bin, "copyto"]
    if args.rclone_conf:
        cmd.extend(["--config", str(args.rclone_conf)])
    cmd.extend([str(tmp_tar), f"{args.remote_root}/_colab_cache/{DEFAULT_OPTIX_CACHE_NAME}"])
    return subprocess.run(cmd).returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Puente headless rclone Google Drive <-> Colab.")
    ap.add_argument("--remote-root", default=DEFAULT_REMOTE)
    ap.add_argument("--rclone-conf", default="")
    ap.add_argument("--rclone-conf-env", default="")
    ap.add_argument("--release-id", default="")
    ap.add_argument("--view-layer", default="")
    ap.add_argument("--cache-dir", default="/content/pool_cache")
    ap.add_argument("--transfers", type=int, default=16)
    ap.add_argument("--checkers", type=int, default=16)
    ap.add_argument("--verify-drive-hash", action="store_true")
    ap.add_argument("--pull-on-colab", action="store_true")
    ap.add_argument("--restore-colab-cache", action="store_true")
    ap.add_argument("--save-colab-cache", action="store_true")
    ap.add_argument("--low-bandwidth-colab", action="store_true")
    ap.add_argument("--spec", default="")
    ap.add_argument("--build-script", default="")
    ap.add_argument("--sandbox-blend", default="")
    args = ap.parse_args()

    if args.verify_drive_hash:
        return _cmd_verify_drive_hash(args)
    if args.pull_on_colab:
        return _cmd_pull_on_colab(args)
    if args.restore_colab_cache:
        return _cmd_restore_cache(args)
    if args.save_colab_cache:
        return _cmd_save_cache(args)
    if args.low_bandwidth_colab:
        plan = plan_low_bandwidth_delta(
            spec_path=Path(args.spec),
            build_script_path=Path(args.build_script) if args.build_script else None,
            sandbox_blend_path=Path(args.sandbox_blend) if args.sandbox_blend else None,
        )
        print(json.dumps(plan, indent=2, ensure_ascii=False), flush=True)
        return 0 if plan["within_budget"] else 1
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
