"""
scripts/video/compilar_videos_finales.py

Compila las secuencias PNG de `renders/video_produccion/` en los 2 MP4 finales
con FFmpeg (`libx264`, CRF 18, `yuv420p`, 24 fps, `+faststart`), incluyendo:
  - Placa institucional de inicio (3.0 s) y cierre (3.5 s):
    `INAC | IUAC — Núcleo Oriente (SVBC)`
  - Rótulos discretos por zona/capítulo (overlays PNG Pillow, sin depender de
    fuentes de FFmpeg drawtext), desactivables con `--no-labels`.
  - Soporte `--allow-gaps` (lista concat), `--no-cards`, y `--audio` opcional.

Salidas por defecto:
  - `01_Entregables y Finales/Videos_Finales/01_IUAC_SVBC_Institucional_720p.mp4`
  - `01_Entregables y Finales/Videos_Finales/02_IUAC_SVBC_Walkthrough_Drone_720p.mp4`
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RENDERS_ROOT = PROJECT_ROOT / "renders" / "video_produccion"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "01_Entregables y Finales" / "Videos_Finales"
FRAME_RE = re.compile(r"^(.*?)(\d+)\.png$", re.IGNORECASE)
CONFLICT_COPY_RE = re.compile(r"\s*\(\d+\)\.png$", re.IGNORECASE)

VIDEO_SPECS: dict[str, dict[str, Any]] = {
    "recorrido_30fps": {
        "subdir": "recorrido_continuo_720p_256_512spp_30fps",
        "output_name": "IUAC_SVBC_Recorrido_Continuo_720p_256_512spp_30fps.mp4",
        "expected_range": (1, 9772),
        "title": "INAC | IUAC — Núcleo Oriente (SVBC)",
        "subtitle": "Recorrido Continuo 30 FPS · Edificio IUAC, Simuladores APP/TWR y Plataforma SVBC",
        "outro_subtitle": "Barcelona, Edo. Anzoátegui · Maqueta Digital 3D Integrada",
        "labels": [
            (1, 182, "Aeropuerto SVBC · Vista Aérea General"),
            (183, 364, "Fachada Principal · Terminal IUAC / BAER"),
            (365, 513, "Fachada Este y Cobertizo Sureste"),
            (514, 648, "Pórtico Principal · Acceso IUAC"),
            (649, 1185, "Ascenso · Escalera Curva Principal"),
            (1186, 1625, "Planta Alta · Aula Bravo"),
            (1626, 2104, "Planta Alta · Aula Alfa"),
            (2105, 2500, "Planta Alta · Coordinación Académica"),
            (2501, 2824, "Planta Alta · Dirección / Jefatura Académica"),
            (2825, 3079, "Planta Alta · Aula Charlie"),
            (3080, 3450, "Planta Alta · Aula Delta"),
            (3451, 3935, "Planta Alta · Aula Eco"),
            (3936, 4160, "Planta Baja · Recepción Principal"),
            (4161, 4445, "Planta Baja · Pasillo Central"),
            (4446, 5009, "Planta Baja · Coordinación Académica"),
            (5010, 5350, "Planta Baja · Dirección Académica (Secretaría)"),
            (5351, 5702, "Planta Baja · Dirección Académica (Despacho)"),
            (5703, 5980, "Planta Baja · Aula India (IT2)"),
            (5981, 6213, "Planta Baja · Aula Mike (IT1)"),
            (6214, 6514, "Planta Baja · Taller Técnico Kilo"),
            (6515, 7166, "Recorrido Dron · Planta Baja y Pórtico"),
            (7167, 7654, "Recorrido Dron · Escalera Curva y Ojo de Buey"),
            (7655, 8269, "Piso 2 · Simulador de Aproximación APP"),
            (8270, 8465, "Piso 3 · Torre de Control TWR — Modo Real"),
            (8466, 8629, "Piso 3 · Torre TWR — Activación Simulador 360°"),
            (8630, 8964, "Piso 3 · Torre TWR — Simulador 360° y Evaluadores"),
            (8965, 9348, "Piso 3 · Balconcillo TWR — Atardecer Dorado"),
            (9349, 9772, "Cierre Aéreo Dorado · Complejo SVBC / IUAC"),
        ],
    },
    "1": {
        "subdir": "video1_institucional",
        "output_name": "01_IUAC_SVBC_Institucional_720p.mp4",
        "expected_range": (1, 1560),
        "title": "INAC | IUAC — Núcleo Oriente (SVBC)",
        "subtitle": "Video Institucional · Aeropuerto Internacional Gral. José Antonio Anzoátegui",
        "outro_subtitle": "Barcelona, Edo. Anzoátegui · Maqueta Digital 3D Integrada",
        "labels": [
            (1, 168, "Aeropuerto SVBC · Vista General"),
            (169, 336, "Acceso Av. Aeropuerto y Fachada Principal"),
            (337, 528, "Planta Baja · Recepción y Vestíbulo RAO"),
            (529, 696, "Planta Alta · Pasillo Principal y Aulas"),
            (697, 888, "Piso 2 · Simulador de Aproximación APP"),
            (889, 1032, "Piso 2 · Mirador Panorámico Airside"),
            (1033, 1139, "Piso 3 · Torre de Control TWR — Modo Real"),
            (1140, 1248, "Piso 3 · Torre de Control TWR — Simulador 360°"),
            (1249, 1416, "Macro-Zona Deportiva y Comedor IUAC"),
            (1417, 1560, "Cierre Orbital · Complejo SVBC / IUAC"),
        ],
    },
    "2": {
        "subdir": "video2_walkthrough",
        "output_name": "02_IUAC_SVBC_Walkthrough_Drone_720p.mp4",
        "expected_range": (2001, 6680),
        "title": "INAC | IUAC — Núcleo Oriente (SVBC)",
        "subtitle": "Recorrido Completo Walking-Drone · Edificio IUAC, Airside y Zona Deportiva",
        "outro_subtitle": "Barcelona, Edo. Anzoátegui · Maqueta Digital 3D Integrada",
        "labels": [
            (2001, 2840, "Cap. 1 · Planta Baja RAO y Auditorio"),
            (2841, 3680, "Cap. 2 · Planta Alta (Alfa, Charlie, Eco)"),
            (3681, 4120, "Cap. 3 · Piso 2 Simulador APP"),
            (4121, 4400, "Cap. 3 · Mirador Panorámico Airside"),
            (4401, 4680, "Cap. 4 · Torre de Control TWR — Modo Real"),
            (4681, 5000, "Cap. 4 · Torre de Control TWR — Simulador 360°"),
            (5001, 5720, "Cap. 5 · Vuelo Dron Airside SVBC"),
            (5721, 6120, "Cap. 6 · FoodKart y Comedor IUAC"),
            (6121, 6440, "Cap. 6 · Cancha FIBA, Gradas y Caney"),
            (6441, 6680, "Cierre Aéreo · Complejo Completo"),
        ],
    },
}


def _load_font(size: int, bold: bool = False):
    from PIL import ImageFont

    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
    )
    for fp in candidates:
        if Path(fp).is_file():
            return ImageFont.truetype(fp, size=size)
    return ImageFont.load_default()


def render_card_png(path: Path, width: int, height: int, title: str, subtitle: str, footer: str) -> None:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (width, height), (11, 24, 46))
    draw = ImageDraw.Draw(img)

    # Gradiente sutil vertical azul institucional
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(10 + 10 * t)
        g = int(22 + 24 * t)
        b = int(44 + 42 * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Líneas doradas aeronáuticas
    gold = (224, 181, 66)
    accent = (42, 130, 201)
    draw.rectangle([0, 0, width, 6], fill=gold)
    draw.rectangle([0, height - 6, width, height], fill=gold)
    draw.rectangle([width // 2 - 140, height // 2 - 16, width // 2 + 140, height // 2 - 13], fill=accent)

    f_title = _load_font(max(24, int(width * 0.036)), bold=True)
    f_sub = _load_font(max(16, int(width * 0.019)), bold=False)
    f_foot = _load_font(max(13, int(width * 0.013)), bold=False)

    tb = draw.textbbox((0, 0), title, font=f_title)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    draw.text(((width - tw) // 2, height // 2 - 36 - th), title, fill=(255, 255, 255), font=f_title)

    sb = draw.textbbox((0, 0), subtitle, font=f_sub)
    sw = sb[2] - sb[0]
    draw.text(((width - sw) // 2, height // 2 + 8), subtitle, fill=(214, 226, 240), font=f_sub)

    fb = draw.textbbox((0, 0), footer, font=f_foot)
    fw = fb[2] - fb[0]
    draw.text(((width - fw) // 2, height - 68), footer, fill=gold, font=f_foot)

    img.save(path, format="PNG")


def render_label_overlay_png(path: Path, width: int, height: int, text: str) -> None:
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    f_lbl = _load_font(max(15, int(height * 0.028)), bold=True)
    bb = draw.textbbox((0, 0), text, font=f_lbl)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad_x, pad_y = 16, 9
    x0 = 28
    y0 = height - 28 - th - 2 * pad_y
    x1 = x0 + tw + 2 * pad_x + 8
    y1 = y0 + th + 2 * pad_y
    draw.rounded_rectangle([x0, y0, x1, y1], radius=6, fill=(10, 22, 42, 185))
    draw.rectangle([x0, y0 + 6, x0 + 4, y1 - 6], fill=(224, 181, 66, 240))
    draw.text((x0 + pad_x + 4, y0 + pad_y - bb[1]), text, fill=(248, 250, 252, 245), font=f_lbl)
    img.save(path, format="PNG")


def collect_frames(input_dir: Path) -> list[tuple[int, Path]]:
    by_num: dict[int, Path] = {}
    for p in sorted(input_dir.rglob("*.png")):
        if not p.is_file():
            continue
        if CONFLICT_COPY_RE.search(p.name):
            continue
        if p.stat().st_size == 0:
            print(f"[AVISO] Ignorando PNG de 0 bytes: {p.name}", file=sys.stderr)
            continue
        m = FRAME_RE.match(p.name)
        if not m:
            continue
        fnum = int(m.group(2))
        prev = by_num.get(fnum)
        if prev is None:
            by_num[fnum] = p
        else:
            canon_prev = bool(re.match(r"^frame_\d{5}\.png$", prev.name, re.IGNORECASE))
            canon_cur = bool(re.match(r"^frame_\d{5}\.png$", p.name, re.IGNORECASE))
            if canon_cur and not canon_prev:
                by_num[fnum] = p
    return sorted(by_num.items(), key=lambda item: item[0])


def probe_image_size(path: Path) -> tuple[int, int]:
    from PIL import Image

    with Image.open(path) as im:
        w, h = im.size
    return w + (w % 2), h + (h % 2)


def run_ffmpeg(cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stderr[-2500:], file=sys.stderr)
        raise RuntimeError(f"FFmpeg falló con código {res.returncode}")


def encode_card_segment(
    ffmpeg_bin: str,
    card_png: Path,
    out_mp4: Path,
    duration_s: float,
    fps: int,
    crf: int,
    preset: str = "fast",
) -> None:
    fade_d = min(0.6, duration_s * 0.25)
    fade_out_start = max(0.0, duration_s - fade_d)
    vf = f"fade=t=in:st=0:d={fade_d:.2f},fade=t=out:st={fade_out_start:.2f}:d={fade_d:.2f},format=yuv420p"
    cmd = [
        ffmpeg_bin,
        "-y",
        "-loop",
        "1",
        "-t",
        f"{duration_s:.2f}",
        "-r",
        str(fps),
        "-i",
        str(card_png),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-profile:v",
        "high",
        "-level",
        "4.1",
        "-crf",
        str(crf),
        "-preset",
        str(preset),
        "-video_track_timescale",
        str(int(fps) * 1000),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    run_ffmpeg(cmd)


def compile_single_video(
    key: str,
    args: argparse.Namespace,
    ffmpeg_bin: str,
) -> Path:
    spec = VIDEO_SPECS[key]
    input_dir = (
        Path(args.input_dir).resolve()
        if args.input_dir
        else (Path(args.renders_root).resolve() / spec["subdir"])
    )
    if not input_dir.is_dir():
        raise FileNotFoundError(f"No existe carpeta de frames para Video {key}: {input_dir}")

    frames = collect_frames(input_dir)
    if not frames:
        raise FileNotFoundError(f"No se encontraron PNGs numerados válidos en {input_dir}")

    nums = [f[0] for f in frames]
    present = set(nums)
    exp_lo, exp_hi = spec.get("expected_range", (min(nums), max(nums)))
    missing = [n for n in range(min(exp_lo, min(nums)), max(exp_hi, max(nums)) + 1) if n not in present]
    if missing and not args.allow_gaps:
        preview = ", ".join(str(x) for x in missing[:10])
        raise RuntimeError(
            f"Faltan {len(missing)} frame(s) en {input_dir} ({preview}...). Usa --allow-gaps si es intencional."
        )
    if missing:
        print(f"[AVISO] Video {key}: compilando con {len(missing)} huecos (--allow-gaps).")

    width, height = probe_image_size(frames[0][1])
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    res_tag = "1080p" if height >= 1000 else "720p"
    out_name = re.sub(r"_720p\.mp4$", f"_{res_tag}.mp4", spec["output_name"])
    output_mp4 = output_dir / out_name
    grain_s = 0 if args.no_grain else max(0, min(12, int(args.grain_strength)))
    grain_filter = f",noise=alls={grain_s}:allf=t+u" if grain_s > 0 else ""

    with tempfile.TemporaryDirectory(prefix=f"iuac_compile_v{key}_") as tmp_str:
        tmp = Path(tmp_str)

        # 1) Secuencia base + rótulos discretos vía FFmpeg filter_complex (sin re-codificar PNGs con Pillow)
        concat_txt = tmp / "frames_concat.txt"
        lines = []
        for _, fp in frames:
            esc = fp.resolve().as_posix().replace("'", "'\\''")
            lines.append(f"file '{esc}'")
            lines.append(f"duration {1.0 / args.fps:.6f}")
        # FFmpeg concat demuxer requiere repetir el último frame para respetar duration
        last_esc = frames[-1][1].resolve().as_posix().replace("'", "'\\''")
        lines.append(f"file '{last_esc}'")
        concat_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")

        ffmpeg_inputs: list[str] = ["-f", "concat", "-safe", "0", "-i", str(concat_txt)]
        filter_args: list[str] = []

        if args.no_labels:
            filter_args = ["-vf", f"scale={width}:{height},fps={args.fps}{grain_filter},format=yuv420p"]
        else:
            # Calcular rangos continuos de índice de salida (0..len(frames)-1) por rótulo
            active_spans: list[tuple[int, int, str]] = []
            for idx, (fnum, _) in enumerate(frames):
                active_label = None
                for ls, le, ltxt in spec["labels"]:
                    if ls <= fnum <= le:
                        active_label = ltxt
                        break
                if active_label is None:
                    continue
                if active_spans and active_spans[-1][2] == active_label and active_spans[-1][1] == idx - 1:
                    s0, _, txt = active_spans[-1]
                    active_spans[-1] = (s0, idx, txt)
                else:
                    active_spans.append((idx, idx, active_label))

            if not active_spans:
                filter_args = ["-vf", f"scale={width}:{height},fps={args.fps}{grain_filter},format=yuv420p"]
            else:
                lbl_idx_map: dict[str, int] = {}
                for _, _, ltxt in active_spans:
                    if ltxt not in lbl_idx_map:
                        inp_idx = 1 + len(lbl_idx_map)
                        lp = tmp / f"lbl_{len(lbl_idx_map):02d}.png"
                        render_label_overlay_png(lp, width, height, ltxt)
                        ffmpeg_inputs.extend(["-i", str(lp)])
                        lbl_idx_map[ltxt] = inp_idx

                fc_parts = [f"[0:v]scale={width}:{height},fps={args.fps}{grain_filter},format=rgba[v0]"]
                cur = "v0"
                for step_i, (s0, s1, ltxt) in enumerate(active_spans, start=1):
                    in_i = lbl_idx_map[ltxt]
                    nxt = f"v{step_i}"
                    fc_parts.append(
                        f"[{cur}][{in_i}:v]overlay=0:0:eof_action=repeat:enable='between(n,{s0},{s1})'[{nxt}]"
                    )
                    cur = nxt
                fc_parts.append(f"[{cur}]format=yuv420p[vout]")
                filter_args = ["-filter_complex", ";".join(fc_parts), "-map", "[vout]"]

        body_mp4 = tmp / "body.mp4"
        run_ffmpeg(
            [
                ffmpeg_bin,
                "-y",
                *ffmpeg_inputs,
                *filter_args,
                "-c:v",
                "libx264",
                "-profile:v",
                "high",
                "-level",
                "4.1",
                "-crf",
                str(args.crf),
                "-preset",
                str(args.preset),
                "-video_track_timescale",
                str(int(args.fps) * 1000),
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(body_mp4),
            ]
        )

        # 2) Placas de inicio/cierre
        segments: list[Path] = []
        if not args.no_cards:
            intro_png = tmp / "intro.png"
            outro_png = tmp / "outro.png"
            render_card_png(
                intro_png,
                width,
                height,
                spec["title"],
                spec["subtitle"],
                "INSTITUTO UNIVERSITARIO DE AERONÁUTICA CIVIL",
            )
            render_card_png(
                outro_png,
                width,
                height,
                spec["title"],
                spec["outro_subtitle"],
                "PRODUCCIÓN DIGITAL 3D · SVBC BARCELONA",
            )
            intro_mp4 = tmp / "intro.mp4"
            outro_mp4 = tmp / "outro.mp4"
            encode_card_segment(ffmpeg_bin, intro_png, intro_mp4, 3.0, args.fps, args.crf, preset=args.preset)
            encode_card_segment(ffmpeg_bin, outro_png, outro_mp4, 3.5, args.fps, args.crf, preset=args.preset)
            segments = [intro_mp4, body_mp4, outro_mp4]
        else:
            segments = [body_mp4]

        # 3) Concatenar segmentos
        merged_mp4 = tmp / "merged.mp4"
        if len(segments) == 1:
            merged_mp4 = segments[0]
        else:
            seg_txt = tmp / "segments.txt"
            seg_lines = [f"file '{s.resolve().as_posix()}'" for s in segments]
            seg_txt.write_text("\n".join(seg_lines) + "\n", encoding="utf-8")
            run_ffmpeg(
                [
                    ffmpeg_bin,
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(seg_txt),
                    "-c",
                    "copy",
                    "-movflags",
                    "+faststart",
                    str(merged_mp4),
                ]
            )

        # 4) Audio opcional con fade-out a la duración exacta del video
        if args.audio:
            audio_path = Path(args.audio).resolve()
            if not audio_path.is_file():
                raise FileNotFoundError(f"No existe el archivo de audio: {audio_path}")
            dur_res = subprocess.run(
                [
                    shutil.which("ffprobe") or "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(merged_mp4),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            dur = float(dur_res.stdout.strip())
            af_out = max(0.0, dur - 2.0)
            run_ffmpeg(
                [
                    ffmpeg_bin,
                    "-y",
                    "-i",
                    str(merged_mp4),
                    "-stream_loop",
                    "-1",
                    "-i",
                    str(audio_path),
                    "-map",
                    "0:v:0",
                    "-map",
                    "1:a:0",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-af",
                    f"afade=t=in:st=0:d=1.0,afade=t=out:st={af_out:.2f}:d=2.0",
                    "-t",
                    f"{dur:.3f}",
                    "-movflags",
                    "+faststart",
                    str(output_mp4),
                ]
            )
        else:
            shutil.copy2(merged_mp4, output_mp4)

    print(f"[compilar_videos] OK -> {output_mp4} ({output_mp4.stat().st_size / 1048576:.2f} MB)")
    return output_mp4


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Compila videos finales IUAC/SVBC con FFmpeg.")
    p.add_argument("--video", choices=["1", "2", "recorrido_30fps", "all"], default="all")
    p.add_argument("--renders-root", default=str(DEFAULT_RENDERS_ROOT))
    p.add_argument("--input-dir", default="", help="Override carpeta PNG (solo cuando --video es 1, 2 o recorrido_30fps).")
    p.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    p.add_argument("--fps", type=int, default=24)
    p.add_argument("--crf", type=int, default=17)
    p.add_argument(
        "--preset",
        choices=["ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow"],
        default="fast",
        help="Preset de compresión x264 (default: fast; usar slow en entrega final).",
    )
    p.add_argument("--grain-strength", type=int, default=3, help="Grano cinematográfico animado post-RIFE (0..12, default: 3).")
    p.add_argument("--no-grain", action="store_true", help="Desactivar grano animado FFmpeg.")
    p.add_argument("--no-labels", action="store_true", help="Omitir rótulos discretos por zona.")
    p.add_argument("--no-cards", action="store_true", help="Omitir placas de inicio y cierre.")
    p.add_argument("--allow-gaps", action="store_true", help="Permitir secuencias incompletas.")
    p.add_argument("--audio", default="", help="Pista de audio opcional (MP3/WAV/AAC).")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        print("[ERROR] No se encontró 'ffmpeg' en PATH.", file=sys.stderr)
        return 1
    if args.input_dir and args.video == "all":
        print("[ERROR] --input-dir solo aplica cuando --video es 1 o 2.", file=sys.stderr)
        return 1

    targets = ["1", "2"] if args.video == "all" else [args.video]
    for key in targets:
        compile_single_video(key, args, ffmpeg_bin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
