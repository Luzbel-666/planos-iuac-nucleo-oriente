#!/usr/bin/env python3
"""
scripts/realismo/sincronizar_drive_incremental.py

Sincronizacion delta atomica Local -> Google Drive (sin `.tar` monoliticos ni
sobrescrituras innecesarias) + limpieza segura de legado (`--cleanup-legacy`,
`--dry-run` por defecto, requiere `--apply`).

Targets soportados en `--targets`:
  - `render_pkg_shared`  (tex_base_shared/ + releases/CURRENT.json + release indicada)
  - `textures_4k_hero`   (escenas/assets/textures_4k_hero/)
  - `library`            (escenas/assets/library/)
  - `qa_reports`         (04_Trabajo en equipo/00_Integracion_Final/ + renders/trabajo/00_realismo_qa/piloto_flujo_v2_precheck_local/)
  - `ssot`               (04_Trabajo en equipo/*.json + README_EQUIPO.md)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.paths import resolve_drive_root  # noqa: E402


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _copy_atomic(src: Path, dst: Path) -> int:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    shutil.copy2(src, tmp)
    if tmp.stat().st_size != src.stat().st_size:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Copia incompleta: {src} -> {dst}")
    os.replace(tmp, dst)
    return src.stat().st_size


def _needs_sync(src: Path, dst: Path, verify_hash: bool) -> bool:
    if not dst.is_file():
        return True
    if dst.stat().st_size != src.stat().st_size:
        return True
    if verify_hash and src.suffix.lower() in (".blend", ".json"):
        return _sha256_file(src) != _sha256_file(dst)
    return False


def _iter_target_files(repo_root: Path, target: str, release_id: str) -> list[Path]:
    t = target.strip()
    out: list[Path] = []
    if t == "render_pkg_shared":
        pkg_root = repo_root / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4"
        shared_dir = pkg_root / "tex_base_shared"
        if shared_dir.is_dir():
            out.extend(sorted(p for p in shared_dir.rglob("*") if p.is_file()))
        rel_dir = pkg_root / "releases"
        if rel_dir.is_dir():
            cur = rel_dir / "CURRENT.json"
            if cur.is_file():
                out.append(cur)
            if release_id:
                for nm in (f"{release_id}_UNPACKED.blend", f"{release_id}_manifest.json"):
                    p = rel_dir / nm
                    if p.is_file():
                        out.append(p)
            else:
                out.extend(sorted(p for p in rel_dir.glob("*") if p.is_file()))
        man = pkg_root / "manifest_render_pkg.json"
        if man.is_file():
            out.append(man)
    elif t == "textures_4k_hero":
        d = repo_root / "escenas" / "assets" / "textures_4k_hero"
        if d.is_dir():
            out.extend(sorted(p for p in d.rglob("*") if p.is_file()))
    elif t == "library":
        d = repo_root / "escenas" / "assets" / "library"
        if d.is_dir():
            out.extend(sorted(p for p in d.rglob("*") if p.is_file()))
    elif t == "qa_reports":
        for d in (
            repo_root / "04_Trabajo en equipo" / "00_Integracion_Final",
            repo_root / "renders" / "trabajo" / "00_realismo_qa" / "piloto_flujo_v2_precheck_local",
        ):
            if d.is_dir():
                out.extend(sorted(p for p in d.rglob("*") if p.is_file()))
    elif t == "ssot":
        d = repo_root / "04_Trabajo en equipo"
        if d.is_dir():
            out.extend(sorted(p for p in d.glob("*.json") if p.is_file()))
            rm = d / "README_EQUIPO.md"
            if rm.is_file():
                out.append(rm)
    elif t == "video_queue":
        qa_dir = repo_root / "renders" / "trabajo" / "qa_video_30fps_local"
        for nm in ("video_continuo_30fps_meta.json", "auditoria_ruta_30fps.json"):
            p = qa_dir / nm
            if p.is_file():
                out.append(p)
        pend_dir = repo_root / "renders" / "trabajo" / "_pool_t4" / "pending"
        if pend_dir.is_dir():
            out.extend(sorted(p for p in pend_dir.glob("vid30_*.json") if p.is_file()))
    else:
        raise ValueError(f"Target desconocido: {t!r}")
    return out


def _sync_targets(
    repo_root: Path,
    drive_root: Path,
    targets: list[str],
    release_id: str,
    verify_hash: bool,
    dry_run: bool,
) -> dict[str, Any]:
    copied_files: list[str] = []
    skipped_same = 0
    copied_bytes = 0
    seen: set[Path] = set()

    for t in targets:
        for src in _iter_target_files(repo_root, t, release_id):
            if src in seen:
                continue
            seen.add(src)
            rel = src.relative_to(repo_root)
            dst = drive_root / rel
            if not _needs_sync(src, dst, verify_hash=verify_hash):
                skipped_same += 1
                continue
            copied_files.append(rel.as_posix())
            sz = src.stat().st_size
            if not dry_run:
                _copy_atomic(src, dst)
            copied_bytes += sz

    return {
        "mode": "DRY-RUN" if dry_run else "APPLIED",
        "drive_root": str(drive_root),
        "targets": targets,
        "release_id": release_id,
        "verify_hash": verify_hash,
        "copied_count": len(copied_files),
        "copied_mb": round(copied_bytes / 1048576.0, 2),
        "skipped_unchanged": skipped_same,
        "sample_files": copied_files[:30],
    }


def _releases_verified(base_root: Path) -> tuple[bool, list[str]]:
    rel_dir = base_root / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "releases"
    shared_dir = base_root / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "tex_base_shared"
    if not rel_dir.is_dir() or not shared_dir.is_dir():
        return False, ["Falta releases/ o tex_base_shared/"]
    manifests = sorted(rel_dir.glob("*_manifest.json"))
    if not manifests:
        return False, ["Sin *_manifest.json en releases/"]
    issues: list[str] = []
    for mf in manifests:
        data = json.loads(mf.read_text(encoding="utf-8"))
        bname = str(data.get("unpacked_blend") or "")
        bp = rel_dir / bname
        if not bp.is_file() or bp.stat().st_size <= 0:
            issues.append(f"Falta blend {bp}")
            continue
        if int(data.get("blend_bytes", 0)) and bp.stat().st_size != int(data["blend_bytes"]):
            issues.append(f"Tamano mismatch en {bp}")
        for nm in (data.get("all_tex_files") or []):
            tp = shared_dir / Path(str(nm)).name
            if not tp.is_file():
                issues.append(f"Falta tex compartida {tp.name} para {mf.name}")
                if len(issues) >= 10:
                    return False, issues
    return len(issues) == 0, issues


def _dir_size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    if not path.is_dir():
        return 0
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def _cleanup_legacy(repo_root: Path, drive_root: Path | None, apply_delete: bool) -> dict[str, Any]:
    local_ok, local_issues = _releases_verified(repo_root)
    drive_ok = False
    drive_issues: list[str] = []
    if drive_root is not None and drive_root.is_dir():
        drive_ok, drive_issues = _releases_verified(drive_root)
    else:
        drive_issues = ["drive_root no disponible"]

    blend1_targets = sorted((repo_root / "escenas" / "trabajo" / "00_realismo").glob("*.blend1"))
    dup_dirs_local: list[Path] = []
    dup_dirs_drive: list[Path] = []
    if local_ok:
        for nm in ("render_pkg_t4_l9", "render_pkg_t4_l10"):
            d = repo_root / "escenas" / "trabajo" / "00_realismo" / nm
            if d.is_dir():
                dup_dirs_local.append(d)
        old_tb = repo_root / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "tex_base"
        if old_tb.is_dir():
            dup_dirs_local.append(old_tb)
    if drive_ok and drive_root is not None:
        for nm in ("render_pkg_t4_l9", "render_pkg_t4_l10"):
            d = drive_root / "escenas" / "trabajo" / "00_realismo" / nm
            if d.is_dir():
                dup_dirs_drive.append(d)
        old_tb_d = drive_root / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "tex_base"
        if old_tb_d.is_dir():
            dup_dirs_drive.append(old_tb_d)

    local_bytes = sum(p.stat().st_size for p in blend1_targets) + sum(_dir_size(d) for d in dup_dirs_local)
    drive_bytes = sum(_dir_size(d) for d in dup_dirs_drive)

    if apply_delete:
        for p in blend1_targets:
            p.unlink(missing_ok=True)
        for d in dup_dirs_local:
            shutil.rmtree(d, ignore_errors=True)
        for d in dup_dirs_drive:
            shutil.rmtree(d, ignore_errors=True)

    return {
        "mode": "APPLIED" if apply_delete else "DRY-RUN",
        "local_releases_verified": local_ok,
        "local_issues": local_issues,
        "drive_releases_verified": drive_ok,
        "drive_issues": drive_issues,
        "blend1_files": [{"path": str(p), "mb": round(p.stat().st_size / 1048576.0, 2) if p.exists() else 0.0} for p in blend1_targets],
        "local_dup_dirs": [str(d) for d in dup_dirs_local],
        "drive_dup_dirs": [str(d) for d in dup_dirs_drive],
        "reclaimed_local_mb": round(local_bytes / 1048576.0, 2),
        "reclaimed_drive_mb": round(drive_bytes / 1048576.0, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Sincronizacion incremental a Google Drive y limpieza segura de legado.")
    ap.add_argument("--targets", default="", help="Lista separada por comas: render_pkg_shared,textures_4k_hero,library,qa_reports,ssot,video_queue")
    ap.add_argument("--release-id", default="")
    ap.add_argument("--drive-root", default="")
    ap.add_argument("--verify-hash", action="store_true")
    ap.add_argument("--cleanup-legacy", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--out-json", default="")
    args = ap.parse_args()

    drive_root = resolve_drive_root(args.drive_root or None)
    report: dict[str, Any] = {}

    if args.targets:
        if drive_root is None or not drive_root.is_dir():
            print(f"[ERROR] Drive root no disponible: {drive_root}", file=sys.stderr)
            return 1
        targets = [t.strip() for t in args.targets.split(",") if t.strip()]
        sync_rep = _sync_targets(
            REPO_ROOT,
            drive_root,
            targets,
            release_id=str(args.release_id or ""),
            verify_hash=bool(args.verify_hash),
            dry_run=bool(args.dry_run),
        )
        report["sync"] = sync_rep
        print(
            f"[SYNC_DRIVE] {sync_rep['mode']} copied={sync_rep['copied_count']} ({sync_rep['copied_mb']} MB) "
            f"unchanged={sync_rep['skipped_unchanged']} -> {drive_root}",
            flush=True,
        )

    if args.cleanup_legacy:
        cln_rep = _cleanup_legacy(REPO_ROOT, drive_root, apply_delete=bool(args.apply))
        report["cleanup_legacy"] = cln_rep
        print(
            f"[CLEANUP_LEGACY] {cln_rep['mode']} local_ok={cln_rep['local_releases_verified']} "
            f"drive_ok={cln_rep['drive_releases_verified']} "
            f"local_mb={cln_rep['reclaimed_local_mb']} drive_mb={cln_rep['reclaimed_drive_mb']}",
            flush=True,
        )
        print(json.dumps(cln_rep, indent=2, ensure_ascii=False), flush=True)

    if args.out_json:
        out_p = Path(args.out_json)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
