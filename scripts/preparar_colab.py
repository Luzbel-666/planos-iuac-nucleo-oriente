"""
scripts/preparar_colab.py

Prepara y empaqueta una escena de Blender 3.6 LTS en `escenas/escena_ala_este_planta_baja.blend`
para renderizado remoto en GPU en Google Colab (Cycles).

Uso local (siempre headless):
    blender -b escenas/mi_escena.blend --python scripts/preparar_colab.py
    blender -b --python scripts/preparar_colab.py -- --input escenas/mi_escena.blend
    blender -b --python scripts/preparar_colab.py -- --allow-empty
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import bpy


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_BLEND = PROJECT_ROOT / "escenas" / "escena_ala_este_planta_baja.blend"
DEFAULT_FINAL_OUTPUT = "//../renders/final/frame_"

WINDOWS_ABS_PATH_RE = re.compile(r"^(?:[A-Za-z]:[/\\]|\\\\)")
UNPACKABLE_IMAGE_SOURCES = {"FILE", "SEQUENCE", "MOVIE"}
BUILTIN_IMAGE_NAMES = {"Render Result", "Viewer Node"}


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parsea argumentos posteriores a `--` en la CLI de Blender."""
    if "--" in argv:
        script_args = argv[argv.index("--") + 1 :]
    else:
        script_args = []

    parser = argparse.ArgumentParser(
        description="Prepara y empaqueta una escena Blender 3.6 LTS para Google Colab."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Ruta opcional a un archivo .blend de entrada si no se abrió con blender -b <archivo.blend>.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_BLEND,
        help=f"Ruta del entregable empaquetado (por defecto: {DEFAULT_OUTPUT_BLEND}).",
    )
    parser.add_argument(
        "--color-mode",
        choices=("RGB", "RGBA"),
        default="RGBA",
        help="Modo de color PNG para la salida de render (RGB o RGBA).",
    )
    parser.add_argument(
        "--allow-empty",
        action="store_true",
        help="Permite empaquetar la escena actual aunque no provenga de un .blend guardado.",
    )
    return parser.parse_args(script_args)


def is_windows_abs_path(raw_path: str) -> bool:
    """Devuelve True si una ruta parece absoluta de Windows (C:\\..., G:\\..., UNC)."""
    return bool(raw_path and WINDOWS_ABS_PATH_RE.match(raw_path.strip()))


def validate_blender_version() -> None:
    """Verifica que el script corra bajo Blender 3.6.x LTS."""
    major, minor, patch = bpy.app.version
    print(f"[preparar_colab] Blender detectado: {major}.{minor}.{patch}")
    if (major, minor) != (3, 6):
        print(
            f"[AVISO] Se recomienda Blender 3.6.x LTS; versión actual: {major}.{minor}.{patch}",
            file=sys.stderr,
        )


def optimize_viewports_and_simplify(scene: bpy.types.Scene) -> None:
    """Activa Simplify para viewport ligero y evita áreas guardadas en modo RENDERED."""
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = 1

    changed_areas = 0
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            for space in area.spaces:
                if space.type == "VIEW_3D" and space.shading.type == "RENDERED":
                    space.shading.type = "SOLID"
                    changed_areas += 1

    print(
        f"[preparar_colab] Viewport optimizado: use_simplify=True (subdiv=1), "
        f"áreas cambiadas desde RENDERED a SOLID: {changed_areas}"
    )


def configure_cycles_base(scene: bpy.types.Scene, color_mode: str) -> None:
    """Configura Cycles GPU, OpenImageDenoise y salida PNG reanudable."""
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.render.use_persistent_data = True

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = color_mode
    scene.render.use_overwrite = False
    scene.render.use_placeholder = True

    if not scene.render.filepath or is_windows_abs_path(scene.render.filepath):
        scene.render.filepath = DEFAULT_FINAL_OUTPUT

    print(
        "[preparar_colab] Cycles base configurado: GPU, adaptive sampling, "
        f"OPENIMAGEDENOISE (RGB_ALBEDO_NORMAL), use_persistent_data=True, PNG ({color_mode}), "
        "use_overwrite=False, use_placeholder=True."
    )


def pack_and_make_portable(output_blend: Path) -> tuple[list[str], list[str]]:
    """
    Empaqueta recursos externos y convierte rutas a relativas respecto a output_blend.

    Returns:
        (unpacked_images, windows_abs_paths)
    """
    # 1) Si el archivo actual tiene filepath, intentar relativizar antes de empaquetar
    #    y empaquetar mientras las rutas relativas originales sigan resolviendo.
    if bpy.data.filepath:
        try:
            bpy.ops.file.make_paths_relative()
        except RuntimeError as exc:
            print(f"[AVISO] make_paths_relative previo: {exc}")

    try:
        bpy.ops.file.pack_all()
    except RuntimeError as exc:
        print(f"[ERROR] pack_all reportó incidencias: {exc}", file=sys.stderr)

    # 2) Guardar en la ruta destino para fijar la base de rutas relativas en `escenas/`
    output_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_blend), compress=True)

    # 3) Re-ejecutar make_paths_relative ya ubicado en `escenas/escena_ala_este_planta_baja.blend`
    try:
        bpy.ops.file.make_paths_relative()
    except RuntimeError as exc:
        print(f"[AVISO] make_paths_relative final: {exc}")

    # 4) Auditar imágenes externas y nodos de imagen
    unpacked_images: list[str] = []
    windows_abs_paths: list[str] = []

    for img in bpy.data.images:
        if img.name in BUILTIN_IMAGE_NAMES:
            continue

        raw_fp = img.filepath or ""
        if img.source in UNPACKABLE_IMAGE_SOURCES and raw_fp and img.packed_file is None:
            unpacked_images.append(f"{img.name} -> {raw_fp}")

        # Si la imagen ya está empaquetada pero conservó una ruta absoluta de Windows,
        # convertirla a una referencia relativa simbólica segura para Linux.
        if is_windows_abs_path(raw_fp):
            if img.packed_file is not None:
                img.filepath = f"//../assets/{Path(raw_fp).name}"
            else:
                windows_abs_paths.append(f"Image '{img.name}': {raw_fp}")

    for lib in bpy.data.libraries:
        if is_windows_abs_path(lib.filepath):
            windows_abs_paths.append(f"Library '{lib.name}': {lib.filepath}")

    for snd in bpy.data.sounds:
        if is_windows_abs_path(snd.filepath) and snd.packed_file is None:
            windows_abs_paths.append(f"Sound '{snd.name}': {snd.filepath}")

    if is_windows_abs_path(bpy.context.scene.render.filepath):
        bpy.context.scene.render.filepath = DEFAULT_FINAL_OUTPUT

    return unpacked_images, windows_abs_paths


def report_scene_summary(
    output_blend: Path,
    unpacked_images: list[str],
    windows_abs_paths: list[str],
) -> int:
    """Imprime un resumen de empaquetado y retorna código de salida (0 si todo OK)."""
    total_imgs = sum(
        1 for img in bpy.data.images if img.name not in BUILTIN_IMAGE_NAMES
    )
    packed_count = sum(
        1
        for img in bpy.data.images
        if img.name not in BUILTIN_IMAGE_NAMES and img.packed_file is not None
    )

    print(
        f"[preparar_colab] Resumen de imágenes: {packed_count} empaquetada(s) "
        f"({total_imgs} totales, {len(unpacked_images)} sin empaquetar)."
    )

    exit_code = 0
    if unpacked_images:
        exit_code = 2
        print("[ERROR] Imágenes externas que NO pudieron empaquetarse:", file=sys.stderr)
        for item in unpacked_images:
            print(f"  - {item}", file=sys.stderr)

    if windows_abs_paths:
        exit_code = 2
        print("[ERROR] Rutas absolutas de Windows detectadas:", file=sys.stderr)
        for item in windows_abs_paths:
            print(f"  - {item}", file=sys.stderr)

    if exit_code == 0:
        print(f"[preparar_colab] OK -> Entregable listo para Colab: {output_blend}")
    return exit_code


def main() -> int:
    args = parse_args(sys.argv)
    validate_blender_version()

    if args.input is not None:
        input_path = args.input.resolve()
        if not input_path.is_file():
            print(f"[ERROR] No existe el archivo de entrada: {input_path}", file=sys.stderr)
            return 1
        bpy.ops.wm.open_mainfile(filepath=str(input_path))
        print(f"[preparar_colab] Escena cargada: {input_path}")
    elif not bpy.data.filepath and not args.allow_empty:
        print(
            "[ERROR] No hay archivo .blend abierto. Ejecuta:\n"
            "  blender -b escenas/tu_escena.blend --python scripts/preparar_colab.py\n"
            "o pasa --input escenas/tu_escena.blend (o --allow-empty para prueba).",
            file=sys.stderr,
        )
        return 1

    scene = bpy.context.scene
    optimize_viewports_and_simplify(scene)
    configure_cycles_base(scene, args.color_mode)

    output_blend = args.output.resolve()
    unpacked_images, windows_abs_paths = pack_and_make_portable(output_blend)

    # Guardado final con rutas limpias y configuración consolidada
    bpy.ops.wm.save_as_mainfile(filepath=str(output_blend), compress=True)
    return report_scene_summary(output_blend, unpacked_images, windows_abs_paths)


if __name__ == "__main__":
    raise SystemExit(main())
