"""
scripts/compilar_video.py

Compila localmente una secuencia de fotogramas PNG en `renders/final/` a un video
`.mp4` en `video/` usando FFmpeg (`libx264`, CRF 18, `yuv420p`) sin gastar créditos
de Google Colab.

Uso:
    python scripts/compilar_video.py
    python scripts/compilar_video.py --fps 24 --output video/recorrido_final.mp4
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT_DIR = PROJECT_ROOT / "renders" / "final"
DEFAULT_OUTPUT_VIDEO = PROJECT_ROOT / "video" / "render_final.mp4"

FRAME_NAME_RE = re.compile(r"^(.*?)(\d+)\.png$", re.IGNORECASE)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compila una secuencia PNG de renders/final/ en MP4 usando FFmpeg."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=DEFAULT_INPUT_DIR,
        help=f"Carpeta con los PNG renderizados (por defecto: {DEFAULT_INPUT_DIR}).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_VIDEO,
        help=f"Archivo .mp4 de salida (por defecto: {DEFAULT_OUTPUT_VIDEO}).",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=24,
        help="Cuadros por segundo del video final (por defecto: 24).",
    )
    parser.add_argument(
        "--crf",
        type=int,
        default=18,
        help="Factor de calidad constante libx264 (por defecto: 18).",
    )
    parser.add_argument(
        "--allow-gaps",
        action="store_true",
        help="Permite compilar aunque falten frames intermedios (usa lista concat).",
    )
    return parser.parse_args()


def collect_frames(input_dir: Path) -> list[tuple[str, int, int, Path]]:
    """
    Detecta los archivos PNG numerados en `input_dir`.

    Returns:
        Lista ordenada de tuplas `(prefijo, ancho_digitos, numero_frame, path)`.
    """
    frames: list[tuple[str, int, int, Path]] = []
    for path in input_dir.iterdir():
        if not path.is_file() or path.suffix.lower() != ".png":
            continue
        if path.stat().st_size == 0:
            print(f"[AVISO] Ignorando placeholder vacío: {path.name}", file=sys.stderr)
            continue
        match = FRAME_NAME_RE.match(path.name)
        if not match:
            continue
        prefix, num_str = match.group(1), match.group(2)
        frames.append((prefix, len(num_str), int(num_str), path))

    frames.sort(key=lambda item: (item[0], item[2]))
    return frames


def find_missing_frames(frames: list[tuple[str, int, int, Path]]) -> list[int]:
    """Devuelve los números de frame faltantes entre el mínimo y el máximo."""
    if not frames:
        return []
    nums = [item[2] for item in frames]
    present = set(nums)
    return [n for n in range(min(nums), max(nums) + 1) if n not in present]


def build_ffmpeg_command(
    ffmpeg_bin: str,
    input_dir: Path,
    frames: list[tuple[str, int, int, Path]],
    output_video: Path,
    fps: int,
    crf: int,
    use_concat: bool,
) -> tuple[list[str], Path | None]:
    """Construye el comando FFmpeg compatible con Windows sin depender de glob."""
    concat_file: Path | None = None

    if use_concat:
        concat_file = output_video.parent / "_ffmpeg_concat_frames.txt"
        lines = []
        for _, _, _, frame_path in frames:
            escaped = frame_path.resolve().as_posix().replace("'", "'\\''")
            lines.append(f"file '{escaped}'")
        concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        input_args = [
            "-f",
            "concat",
            "-safe",
            "0",
            "-r",
            str(fps),
            "-i",
            str(concat_file),
        ]
    else:
        prefix, width, start_num, _ = frames[0]
        pattern = str(input_dir / f"{prefix}%0{width}d.png")
        input_args = [
            "-framerate",
            str(fps),
            "-start_number",
            str(start_num),
            "-i",
            pattern,
        ]

    cmd = [
        ffmpeg_bin,
        "-y",
        *input_args,
        "-vf",
        "pad=ceil(iw/2)*2:ceil(ih/2)*2",
        "-c:v",
        "libx264",
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output_video),
    ]
    return cmd, concat_file


def main() -> int:
    args = parse_args()
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        print(
            "[ERROR] No se encontró 'ffmpeg' en el PATH del sistema.",
            file=sys.stderr,
        )
        return 1

    input_dir = args.input_dir.resolve()
    if not input_dir.is_dir():
        print(f"[ERROR] No existe la carpeta de entrada: {input_dir}", file=sys.stderr)
        return 1

    frames = collect_frames(input_dir)
    if not frames:
        print(
            f"[ERROR] No se encontraron PNGs numerados válidos en: {input_dir}",
            file=sys.stderr,
        )
        return 1

    prefixes = {item[0] for item in frames}
    widths = {item[1] for item in frames}
    missing = find_missing_frames(frames)

    if missing:
        preview = ", ".join(str(n) for n in missing[:10])
        suffix = "..." if len(missing) > 10 else ""
        print(
            f"[AVISO] Faltan {len(missing)} frame(s) en la secuencia ({preview}{suffix}).",
            file=sys.stderr,
        )
        if not args.allow_gaps:
            print(
                "[ERROR] Secuencia incompleta. Completa los renders en Colab o usa --allow-gaps.",
                file=sys.stderr,
            )
            return 2

    use_concat = args.allow_gaps or len(prefixes) > 1 or len(widths) > 1 or bool(missing)

    output_video = args.output.resolve()
    output_video.parent.mkdir(parents=True, exist_ok=True)

    cmd, concat_file = build_ffmpeg_command(
        ffmpeg_bin=ffmpeg_bin,
        input_dir=input_dir,
        frames=frames,
        output_video=output_video,
        fps=args.fps,
        crf=args.crf,
        use_concat=use_concat,
    )

    print(f"[compilar_video] Frames detectados: {len(frames)} ({frames[0][3].name} .. {frames[-1][3].name})")
    print(f"[compilar_video] Ejecutando: {' '.join(cmd)}")

    try:
        result = subprocess.run(cmd, check=False)
    finally:
        if concat_file is not None and concat_file.exists():
            concat_file.unlink()

    if result.returncode != 0:
        print(f"[ERROR] FFmpeg terminó con código {result.returncode}.", file=sys.stderr)
        return result.returncode

    print(f"[compilar_video] Video final generado: {output_video}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
