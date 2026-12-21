#!/usr/bin/env python3
"""
scripts/publicar_entregables_limpios.py

Copia incrementalmente (100% SOLO LECTURA sobre escenas/trabajo/) las escenas
.blend disponibles hacia:
    <drive-root>/01_Entregables y Finales/Escenas_3D_Nombres_Claros/
usando nombres claros y descriptivos en español definidos en:
    04_Trabajo en equipo/catalogo_nombres_claros.json

No renombra ni mueve ningún archivo técnico interno (M1..M6, INT_A/B/FINAL).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG = REPO_ROOT / "04_Trabajo en equipo" / "catalogo_nombres_claros.json"
DEFAULT_DRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")


def fmt_mtime(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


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
        description="Publica copias con nombres claros de las escenas .blend sin tocar escenas/trabajo/."
    )
    parser.add_argument(
        "--drive-root",
        type=Path,
        default=DEFAULT_DRIVE_ROOT,
        help="Raíz de Planos IUAC en Google Drive Desktop (default: G:\\Mi unidad\\Planos IUAC).",
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=DEFAULT_CATALOG,
        help="Ruta al archivo catalogo_nombres_claros.json.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Muestra qué se copiaría sin escribir archivos.",
    )
    args = parser.parse_args()

    if not args.catalog.is_file():
        print(f"ERROR: No existe el catálogo: {args.catalog}", file=sys.stderr)
        return 2

    if not args.drive_root.is_dir():
        print(f"ERROR: No existe la carpeta Drive: {args.drive_root}", file=sys.stderr)
        return 2

    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    out_dir = args.drive_root / Path(catalog["carpeta_entregables_limpios"])
    if not args.dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, str]] = []
    copied = 0
    skipped = 0
    missing = 0

    for entry in catalog["entradas"]:
        src = resolve_drive_source(args.drive_root, entry["ruta_tecnica_blend"])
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
            print(f"[EN CURSO] {clean_name} (aún no existe {entry['ruta_tecnica_blend']})")
            continue

        st = src.stat()
        size_mb = f"{st.st_size / (1024 * 1024):.2f}"
        fecha = fmt_mtime(st.st_mtime)

        if needs_copy(src, dst):
            if args.dry_run:
                print(f"[DRY-RUN COPY] {clean_name} ({size_mb} MB) <- {entry['ruta_tecnica_blend']}")
            else:
                print(f"[COPIANDO] {clean_name} ({size_mb} MB)...", flush=True)
                tmp = dst.with_name(dst.name + ".tmp")
                shutil.copy2(src, tmp)
                tmp.replace(dst)
                print(f"[LISTO]    {clean_name} ({size_mb} MB, {fecha})")
            copied += 1
        else:
            skipped += 1
            print(f"[SIN CAMBIOS] {clean_name} ({size_mb} MB, {fecha})")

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

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    md_lines = [
        "# Escenas 3D — Nombres Claros (Planos IUAC)",
        "",
        f"> Última publicación: **{now_str}**  ",
        "> Copias de consulta y entrega con nombres claros. **NO** borres ni muevas `escenas/trabajo/` — los scripts y agentes siguen usando los nombres técnicos internos.",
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
            "```powershell",
            "python scripts/publicar_entregables_limpios.py",
            "```",
            "",
        ]
    )

    readme_path = out_dir / "LEEME_ESCENAS.md"
    if not args.dry_run:
        readme_path.write_text("\n".join(md_lines), encoding="utf-8")
        print(f"[INDEX]    {readme_path}")

    print(
        f"\nRESUMEN: copiados={copied} | sin_cambios={skipped} | en_curso={missing} | destino={out_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
