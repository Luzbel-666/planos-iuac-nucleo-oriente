"""
scripts/realismo/aplicar_cielo_caribeno_baer.py

Aplica cielo azul caribeño intenso con nubes cúmulos blancas (igual a la foto
real BAER de Barcelona) usando `kloofendal_38d_partly_cloudy_puresky_4k.exr`
y corrige la máscara del pase `Mist` en Compositor (`Mist < 0.995`) para que la
bruma atmosférica NUNCA lave ni opaque el cielo ni las nubes.
"""
from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
MASTER_REALISMO = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
DEFAULT_HDRI = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo" / "hdris" / "kloofendal_38d_partly_cloudy_puresky_4k.exr"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")


def apply_caribbean_sky(bpy: Any, hdri_path: Path) -> None:
    scene = bpy.context.scene
    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("World")
        scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    if not hdri_path.is_file():
        raise FileNotFoundError(f"HDRI no encontrado: {hdri_path}")

    cs = "Linear" if bpy.app.version[0] < 4 else "Linear Rec.709"
    img = bpy.data.images.get(hdri_path.name)
    if img is None:
        img = bpy.data.images.load(str(hdri_path), check_existing=True)
        img.name = hdri_path.name
    try:
        img.colorspace_settings.name = cs
    except Exception:
        pass

    n_tc = nt.nodes.new("ShaderNodeTexCoord")
    n_tc.location = (-1040, 0)
    n_map = nt.nodes.new("ShaderNodeMapping")
    n_map.location = (-840, 0)
    n_map.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(-32.0))
    nt.links.new(n_tc.outputs["Generated"], n_map.inputs["Vector"])

    n_env = nt.nodes.new("ShaderNodeTexEnvironment")
    n_env.location = (-600, 0)
    n_env.image = img
    nt.links.new(n_map.outputs["Vector"], n_env.inputs["Vector"])

    # Rama iluminación ambiental (física, azulada limpia)
    n_bg_lit = nt.nodes.new("ShaderNodeBackground")
    n_bg_lit.location = (-160, 120)
    n_bg_lit.inputs["Strength"].default_value = 1.05
    nt.links.new(n_env.outputs["Color"], n_bg_lit.inputs["Color"])

    # Rama cámara (azul cobalto intenso + nubes cúmulos blancas nítidas)
    n_hsv = nt.nodes.new("ShaderNodeHueSaturation")
    n_hsv.location = (-360, -140)
    n_hsv.inputs["Hue"].default_value = 0.50
    n_hsv.inputs["Saturation"].default_value = 1.24
    n_hsv.inputs["Value"].default_value = 1.10
    nt.links.new(n_env.outputs["Color"], n_hsv.inputs["Color"])

    n_bc = nt.nodes.new("ShaderNodeBrightContrast")
    n_bc.location = (-180, -140)
    n_bc.inputs["Bright"].default_value = 0.0
    n_bc.inputs["Contrast"].default_value = 0.08
    nt.links.new(n_hsv.outputs["Color"], n_bc.inputs["Color"])

    n_bg_cam = nt.nodes.new("ShaderNodeBackground")
    n_bg_cam.location = (20, -140)
    n_bg_cam.inputs["Strength"].default_value = 1.32
    nt.links.new(n_bc.outputs["Color"], n_bg_cam.inputs["Color"])

    n_lp = nt.nodes.new("ShaderNodeLightPath")
    n_lp.location = (20, 260)

    n_mix = nt.nodes.new("ShaderNodeMixShader")
    n_mix.location = (240, 0)
    nt.links.new(n_lp.outputs["Is Camera Ray"], n_mix.inputs["Fac"])
    nt.links.new(n_bg_lit.outputs["Background"], n_mix.inputs[1])
    nt.links.new(n_bg_cam.outputs["Background"], n_mix.inputs[2])

    n_out = nt.nodes.new("ShaderNodeOutputWorld")
    n_out.location = (460, 0)
    nt.links.new(n_mix.outputs["Shader"], n_out.inputs["Surface"])

    # Sol de día soleado caribeño (~36° elevación -> rot_x = 54°)
    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun is not None and sun.type == "LIGHT" and sun.data.type == "SUN":
        sun.rotation_euler = (math.radians(54.0), 0.0, math.radians(-52.0))
        sun.data.color = (1.0, 0.95, 0.88)
        sun.data.energy = 5.2
        sun.data.angle = math.radians(0.85)
        sun.hide_render = False
        sun.hide_viewport = False
        print("[sky] Sol ajustado: elev=36°, color=(1.0,0.95,0.88), energy=5.2", flush=True)

    # Mist pass con máscara de cielo (Mist < 0.995) para NO lavar las nubes ni el azul
    scene.view_layers[0].use_pass_mist = True
    world.mist_settings.use_mist = True
    world.mist_settings.start = 45.0
    world.mist_settings.depth = 700.0
    world.mist_settings.falloff = "QUADRATIC"

    scene.use_nodes = True
    cnt = scene.node_tree
    cnt.nodes.clear()

    c_rl = cnt.nodes.new("CompositorNodeRLayers")
    c_rl.location = (-860, 0)

    c_mask = cnt.nodes.new("CompositorNodeMath")
    c_mask.operation = "LESS_THAN"
    c_mask.location = (-600, -340)
    c_mask.inputs[1].default_value = 0.995
    cnt.links.new(c_rl.outputs["Mist"], c_mask.inputs[0])

    c_mr = cnt.nodes.new("CompositorNodeMapRange")
    c_mr.location = (-600, -140)
    c_mr.use_clamp = True
    c_mr.inputs["From Min"].default_value = 0.0
    c_mr.inputs["From Max"].default_value = 1.0
    c_mr.inputs["To Min"].default_value = 0.0
    c_mr.inputs["To Max"].default_value = 0.34
    cnt.links.new(c_rl.outputs["Mist"], c_mr.inputs["Value"])

    c_mul = cnt.nodes.new("CompositorNodeMath")
    c_mul.operation = "MULTIPLY"
    c_mul.location = (-380, -240)
    cnt.links.new(c_mr.outputs["Value"], c_mul.inputs[0])
    cnt.links.new(c_mask.outputs["Value"], c_mul.inputs[1])

    c_mist = cnt.nodes.new("CompositorNodeMixRGB")
    c_mist.location = (-160, 0)
    c_mist.blend_type = "MIX"
    c_mist.inputs[2].default_value = (0.66, 0.81, 0.95, 1.0)
    cnt.links.new(c_mul.outputs["Value"], c_mist.inputs["Fac"])
    cnt.links.new(c_rl.outputs["Image"], c_mist.inputs[1])

    c_glare = cnt.nodes.new("CompositorNodeGlare")
    c_glare.location = (80, 0)
    c_glare.glare_type = "FOG_GLOW"
    c_glare.quality = "HIGH"
    c_glare.threshold = 1.55
    c_glare.mix = -0.86
    c_glare.size = 7
    cnt.links.new(c_mist.outputs["Image"], c_glare.inputs["Image"])

    c_cb = cnt.nodes.new("CompositorNodeColorBalance")
    c_cb.location = (320, 0)
    c_cb.correction_method = "LIFT_GAMMA_GAIN"
    c_cb.lift = (0.992, 0.996, 1.006)
    c_cb.gamma = (1.0, 1.0, 1.0)
    c_cb.gain = (1.015, 1.005, 0.990)
    cnt.links.new(c_glare.outputs["Image"], c_cb.inputs["Image"])

    c_ld = cnt.nodes.new("CompositorNodeLensdist")
    c_ld.location = (560, 0)
    c_ld.use_fit = True
    c_ld.inputs["Distort"].default_value = 0.0
    c_ld.inputs["Dispersion"].default_value = 0.0018
    cnt.links.new(c_cb.outputs["Image"], c_ld.inputs["Image"])

    c_out = cnt.nodes.new("CompositorNodeComposite")
    c_out.location = (800, 0)
    cnt.links.new(c_ld.outputs["Image"], c_out.inputs["Image"])

    print(f"[sky] Cielo caribeño 4K + Mist enmascarado OK: {hdri_path.name}", flush=True)


def run_blender_worker(args: argparse.Namespace) -> int:
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()
    hdri_p = Path(args.hdri).resolve()

    print(f"[sky] Abriendo {in_blend} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    apply_caribbean_sky(bpy, hdri_p)

    # Quitar referencia al HDRI anterior (qwantani) si queda huérfana
    try:
        bpy.ops.file.pack_all()
    except Exception as exc:
        print(f"[pack] WARN: {exc}", flush=True)
    bpy.ops.outliner.orphans_purge(do_recursive=True)

    unpacked = [
        img.name for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None and img.users > 0
    ]
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    print(f"[sky] LISTO | {out_blend.stat().st_size / 1048576:.1f} MB | unpacked={len(unpacked)} | {time.time() - t0:.1f}s", flush=True)
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_blend = Path(args.input).resolve() if args.input else MASTER_REALISMO
    hdri_p = Path(args.hdri).resolve() if args.hdri else DEFAULT_HDRI
    with tempfile.TemporaryDirectory(prefix="iuac_sky_") as tmp_dir:
        tmp_out = Path(tmp_dir) / in_blend.name
        cmd = [
            str(DEFAULT_BLENDER), "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--blender-worker", "--input", str(in_blend), "--output", str(tmp_out),
            "--hdri", str(hdri_p),
        ]
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file():
            print(f"[ERROR] rc={proc.returncode}", file=sys.stderr)
            return 1
        part = in_blend.with_name(f"{in_blend.name}.part")
        part.unlink(missing_ok=True)
        shutil.copy2(tmp_out, part)
        os.replace(str(part), str(in_blend))
        print(f"[controller] Guardado -> {in_blend} ({in_blend.stat().st_size / 1048576:.1f} MB)")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--blender-worker", action="store_true")
    p.add_argument("--input", default="")
    p.add_argument("--output", default="")
    p.add_argument("--hdri", default=str(DEFAULT_HDRI))
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller(a))
