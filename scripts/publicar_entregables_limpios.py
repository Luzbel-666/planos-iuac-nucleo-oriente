#!/usr/bin/env python3
"""Publica entregables con nombres claros en `Escenas_3D_Nombres_Claros/` (copy o shortcut).

Lee `04_Trabajo en equipo/catalogo_nombres_claros.json` (100% solo lectura sobre `escenas/trabajo/`).
Soporta:
- `--mode copy`: copia incremental atómica `.tmp` -> destino (comportamiento clásico).
- `--mode shortcut`: evita duplicar ~5.7 GB de `.blend` en Drive creando punteros JSON
  (`.shortcut.json`) y, opcionalmente, accesos directos nativos de Drive vía CLI `gdrive`
  si se pasa `--gdrive-parent-id`.
En ambos modos genera `LEEME_ESCENAS.md` y `releases.json` (con tamaño y MD5).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from iuac_core.paths import resolve_drive_root  # noqa: E402

DEFAULT_CATALOG = REPO_ROOT / "04_Trabajo en equipo" / "catalogo_nombres_claros.json"


def fmt_mtime(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


def compute_md5(path: Path, chunk_size: int = 4 * 1024 * 1024) -> str:
    digest = hashlib.md5()
    with path.open("rb") as fh:
        while True:
            buf = fh.read(chunk_size)
            if not buf:
                break
            digest.update(buf)
    return digest.hexdigest()


def resolve_drive_source(drive_root: Path, rel_str: str) -> Path | None:
    rel = Path(rel_str)
    candidates = [
        drive_root / rel,
        drive_root / rel.parent.with_name(f"{rel.parent.name} (1)") / rel.name,
        drive_root / rel.parent.with_name(f"{rel.parent.name} (2)") / rel.name,
    ]
    existing = [p for p in candidates if p.is_file()]
    if not existing:
        return None
    return max(existing, key=lambda p: p.stat().st_mtime)


def needs_copy(src: Path, dst: Path) -> bool:
    if not dst.is_file():
        return True
    s = src.stat()
    d = dst.stat()
    if s.st_size != d.st_size:
        return True
    return s.st_mtime > d.st_mtime + 1.0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Publica entregables con nombres claros sin tocar escenas/trabajo/."
    )
    parser.add_argument(
        "--drive-root",
        type=Path,
        default=None,
        help="Raíz de Planos IUAC (default: IUAC_DRIVE_ROOT o detección automática).",
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=DEFAULT_CATALOG,
        help="Ruta al archivo catalogo_nombres_claros.json.",
    )
    parser.add_argument(
        "--mode",
        choices=("copy", "shortcut"),
        default="copy",
        help="copy: copia física incremental; shortcut: punteros + releases.json sin duplicar GB.",
    )
    parser.add_argument(
        "--gdrive-parent-id",
        default="",
        help="ID de carpeta Drive opcional para crear accesos directos nativos en modo shortcut.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Muestra acciones sin escribir archivos ni invocar gdrive.",
    )
    args = parser.parse_args()

    drive_root = resolve_drive_root(args.drive_root)
    if not args.catalog.is_file():
        print(f"ERROR: No existe el catálogo: {args.catalog}", file=sys.stderr)
        return 2

    if not drive_root.is_dir():
        print(f"ERROR: No existe la carpeta Drive: {drive_root}", file=sys.stderr)
        return 2

    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    out_dir = drive_root / Path(catalog["carpeta_entregables_limpios"])
    if not args.dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, str]] = []
    releases: list[dict[str, Any]] = []
    processed = 0
    skipped = 0
    missing = 0

    for entry in catalog["entradas"]:
        src = resolve_drive_source(drive_root, entry["ruta_tecnica_blend"])
        dst = out_dir / entry["archivo_limpio"]
        code = entry["codigo_interno"]
        clean_name = entry["archivo_limpio"]

        if src is None:
            missing += 1
            rows.append(
                {
                    "num": entry["numero"],
                    "nombre": entry["nombre_claro"],
                    "codigo": code,
                    "archivo": clean_name,
                    "estado": "EN CURSO",
                    "mb": "-",
                    "fecha": "-",
                    "contenido": entry["que_contiene"],
                }
            )
            releases.append(
                {
                    "numero": entry["numero"],
                    "codigo": code,
                    "archivo": clean_name,
                    "ruta_tecnica": entry["ruta_tecnica_blend"],
                    "modo": args.mode,
                    "estado": "EN CURSO",
                    "size_bytes": None,
                    "size_mb": None,
                    "md5": None,
                    "fecha": None,
                }
            )
            print(f"[EN CURSO] {clean_name} (aún no existe {entry['ruta_tecnica_blend']})")
            continue

        st = src.stat()
        size_mb = f"{st.st_size / (1024 * 1024):.2f}"
        fecha = fmt_mtime(st.st_mtime)
        md5_val = None if args.dry_run else compute_md5(src)

        if args.mode == "copy":
            if needs_copy(src, dst):
                if args.dry_run:
                    print(f"[DRY-RUN COPY] {clean_name} ({size_mb} MB) <- {entry['ruta_tecnica_blend']}")
                else:
                    print(f"[COPIANDO] {clean_name} ({size_mb} MB)...", flush=True)
                    tmp = dst.with_name(dst.name + ".tmp")
                    shutil.copy2(src, tmp)
                    tmp.replace(dst)
                    print(f"[LISTO]    {clean_name} ({size_mb} MB, {fecha})")
                processed += 1
            else:
                skipped += 1
                print(f"[SIN CAMBIOS] {clean_name} ({size_mb} MB, {fecha})")
        else:
            pointer_path = out_dir / f"{clean_name}.shortcut.json"
            pointer_payload = {
                "archivo_limpio": clean_name,
                "codigo_interno": code,
                "ruta_tecnica_blend": entry["ruta_tecnica_blend"],
                "drive_file_id": entry.get("drive_file_id"),
                "size_bytes": st.st_size,
                "md5": md5_val,
                "fecha": fecha,
            }
            if args.dry_run:
                print(f"[DRY-RUN SHORTCUT] {pointer_path.name} -> {entry['ruta_tecnica_blend']} ({size_mb} MB)")
            else:
                pointer_path.write_text(json.dumps(pointer_payload, indent=2, ensure_ascii=False), encoding="utf-8")
                if args.gdrive_parent_id and entry.get("drive_file_id") and shutil.which("gdrive"):
                    subprocess.run(
                        ["gdrive", "mutate", "create-shortcut", str(entry["drive_file_id"]), args.gdrive_parent_id],
                        check=False,
                    )
                print(f"[SHORTCUT] {pointer_path.name} ({size_mb} MB, {fecha})")
            processed += 1

        rows.append(
            {
                "num": entry["numero"],
                "nombre": entry["nombre_claro"],
                "codigo": code,
                "archivo": clean_name,
                "estado": "LISTO",
                "mb": size_mb,
                "fecha": fecha,
                "contenido": entry["que_contiene"],
            }
        )
        releases.append(
            {
                "numero": entry["numero"],
                "codigo": code,
                "archivo": clean_name,
                "ruta_tecnica": entry["ruta_tecnica_blend"],
                "drive_file_id": entry.get("drive_file_id"),
                "modo": args.mode,
                "estado": "LISTO",
                "size_bytes": st.st_size,
                "size_mb": round(st.st_size / (1024 * 1024), 2),
                "md5": md5_val,
                "fecha": fecha,
            }
        )

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    md_lines = [
        "# Escenas 3D — Nombres Claros (Planos IUAC)",
        "",
        f"> Última publicación: **{now_str}** · Modo: **`{args.mode}`**  ",
        "> **NO** borres ni muevas `escenas/trabajo/` — los scripts y agentes siguen usando los nombres técnicos internos.",
        "",
        "## Estado actual",
        "",
        "| # | Nombre claro | Código | Archivo | Estado | MB | Actualizado | Qué contiene |",
        "| :---: | --- | :---: | --- | :---: | ---: | :---: | --- |",
    ]
    for r in rows:
        md_lines.append(
            f"| {r['num']} | {r['nombre']} | `{r['codigo']}` | `{r['archivo']}` | **{r['estado']}** | {r['mb']} | {r['fecha']} | {r['contenido']} |"
        )
    md_lines.extend(
        [
            "",
            "## Regla de oro",
            "",
            catalog.get("regla_de_oro", ""),
            "",
            "Para refrescar esta carpeta después de nuevos avances:",
            "",
            "```bash",
            "python scripts/publicar_entregables_limpios.py --mode shortcut",
            "```",
            "",
        ]
    )

    readme_path = out_dir / "LEEME_ESCENAS.md"
    releases_path = out_dir / "releases.json"
    if not args.dry_run:
        readme_path.write_text("\n".join(md_lines), encoding="utf-8")
        releases_path.write_text(
            json.dumps(
                {
                    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                    "mode": args.mode,
                    "drive_root": str(drive_root),
                    "releases": releases,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        print(f"[INDEX]    {readme_path}")
        print(f"[RELEASES] {releases_path}")

    print(
        f"\nRESUMEN: modo={args.mode} | procesados={processed} | sin_cambios={skipped} | en_curso={missing} | destino={out_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
