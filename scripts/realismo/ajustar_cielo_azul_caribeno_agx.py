"""
scripts/realismo/ajustar_cielo_azul_caribeno_agx.py

Usa las nubes reales 4K de `kloofendal_38d_partly_cloudy_puresky_4k.exr` como
máscara fotográfica sobre un gradiente de azul cobalto caribeño calibrado para
**AgX**, logrando el cielo azul intenso con cúmulos blancos nítidos de la foto
real BAER de Barcelona (sin desaturarse a gris/beige).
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
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")


def rebuild_vivid_sky_world(bpy: Any) -> None:
    scene = bpy.context.scene
    world = scene.world
    if world is None:
        return
    nt = world.node_tree
    img = bpy.data.images.get("kloofendal_38d_partly_cloudy_puresky_4k.exr")
    if img is None:
        for im in bpy.data.images:
            if "puresky" in im.name.lower() or "kloofendal" in im.name.lower():
                img = im
                break
    if img is None:
        raise RuntimeError("No se encontró el HDRI kloofendal_38d_partly_cloudy_puresky_4k.exr")

    nt.nodes.clear()
    n_tc = nt.nodes.new("ShaderNodeTexCoord")
    n_tc.location = (-1320, 0)
    n_map = nt.nodes.new("ShaderNodeMapping")
    n_map.location = (-1120, 0)
    n_map.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(135.0))
    nt.links.new(n_tc.outputs["Generated"], n_map.inputs["Vector"])

    n_env = nt.nodes.new("ShaderNodeTexEnvironment")
    n_env.location = (-880, 120)
    n_env.image = img
    nt.links.new(n_map.outputs["Vector"], n_env.inputs["Vector"])

    # 1. Rama de iluminación física (EXR original + leve refuerzo azul)
    n_bg_lit = nt.nodes.new("ShaderNodeBackground")
    n_bg_lit.location = (-200, 260)
    n_bg_lit.inputs["Strength"].default_value = 1.05
    nt.links.new(n_env.outputs["Color"], n_bg_lit.inputs["Color"])

    # 2. Rama de cámara calibrada para AgX:
    #    - Gradiente azul caribeño intenso (horizonte celeste -> cenit cobalto)
    n_sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    n_sep.location = (-1080, -260)
    nt.links.new(n_tc.outputs["Generated"], n_sep.inputs["Vector"])

    n_blue_ramp = nt.nodes.new("ShaderNodeValToRGB")
    n_blue_ramp.location = (-820, -260)
    e0 = n_blue_ramp.color_ramp.elements[0]
    e0.position = 0.00
    e0.color = (0.16, 0.44, 0.90, 1.0)  # horizonte celeste brillante
    e1 = n_blue_ramp.color_ramp.elements[1]
    e1.position = 0.55
    e1.color = (0.025, 0.14, 0.68, 1.0)  # azul cobalto profundo arriba
    emid = n_blue_ramp.color_ramp.elements.new(0.18)
    emid.color = (0.06, 0.28, 0.85, 1.0)  # azul caribeño medio
    nt.links.new(n_sep.outputs["Z"], n_blue_ramp.inputs["Fac"])

    #    - Extraer máscara real de nubes cúmulos blancas del HDRI 4K
    #      En un cielo azul pálido, las nubes tienen mucha más energía en el canal ROJO
    #      que el cielo azul (R/B alto y R alto -> separación perfecta nube vs cielo!)
    n_sepc = nt.nodes.new("ShaderNodeSeparateColor")
    n_sepc.location = (-620, -20)
    nt.links.new(n_env.outputs["Color"], n_sepc.inputs["Color"])

    # ratio = R / max(B, 0.05) -> ~0.35 en cielo azul, ~0.92-1.05 en nubes blancas
    n_maxb = nt.nodes.new("ShaderNodeMath")
    n_maxb.operation = "MAXIMUM"
    n_maxb.location = (-440, -100)
    n_maxb.inputs[1].default_value = 0.05
    nt.links.new(n_sepc.outputs["Blue"], n_maxb.inputs[0])

    n_div = nt.nodes.new("ShaderNodeMath")
    n_div.operation = "DIVIDE"
    n_div.location = (-280, -40)
    nt.links.new(n_sepc.outputs["Red"], n_div.inputs[0])
    nt.links.new(n_maxb.outputs["Value"], n_div.inputs[1])

    n_cloud_mask = nt.nodes.new("ShaderNodeValToRGB")
    n_cloud_mask.location = (-120, -20)
    n_cloud_mask.color_ramp.elements[0].position = 0.76
    n_cloud_mask.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    n_cloud_mask.color_ramp.elements[1].position = 0.95
    n_cloud_mask.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(n_div.outputs["Value"], n_cloud_mask.inputs["Fac"])

    # Mezclar azul cobalto caribeño + nubes cúmulos blancas puras (con sombreado sutil)
    n_cloud_col = nt.nodes.new("ShaderNodeMixRGB")
    n_cloud_col.location = (-40, -260)
    n_cloud_col.blend_type = "MIX"
    n_cloud_col.inputs[1].default_value = (0.68, 0.78, 0.90, 1.0)  # base gris-azulada de nube
    n_cloud_col.inputs[2].default_value = (1.00, 1.00, 1.00, 1.0)  # cima blanca brillante
    n_cl_lum = nt.nodes.new("ShaderNodeMapRange")
    n_cl_lum.location = (-280, -260)
    n_cl_lum.clamp = True
    n_cl_lum.inputs["From Min"].default_value = 0.40
    n_cl_lum.inputs["From Max"].default_value = 1.60
    nt.links.new(n_sepc.outputs["Green"], n_cl_lum.inputs["Value"])
    nt.links.new(n_cl_lum.outputs["Result"], n_cloud_col.inputs["Fac"])

    n_sky_mix = nt.nodes.new("ShaderNodeMixRGB")
    n_sky_mix.location = (180, -160)
    n_sky_mix.blend_type = "MIX"
    nt.links.new(n_cloud_mask.outputs["Color"], n_sky_mix.inputs["Fac"])
    nt.links.new(n_blue_ramp.outputs["Color"], n_sky_mix.inputs[1])
    nt.links.new(n_cloud_col.outputs["Color"], n_sky_mix.inputs[2])

    n_bg_cam = nt.nodes.new("ShaderNodeBackground")
    n_bg_cam.location = (380, -160)
    n_bg_cam.inputs["Strength"].default_value = 1.15
    nt.links.new(n_sky_mix.outputs["Color"], n_bg_cam.inputs["Color"])

    n_lp = nt.nodes.new("ShaderNodeLightPath")
    n_lp.location = (380, 260)

    n_mix = nt.nodes.new("ShaderNodeMixShader")
    n_mix.location = (600, 60)
    nt.links.new(n_lp.outputs["Is Camera Ray"], n_mix.inputs["Fac"])
    nt.links.new(n_bg_lit.outputs["Background"], n_mix.inputs[1])
    nt.links.new(n_bg_cam.outputs["Background"], n_mix.inputs[2])

    n_out = nt.nodes.new("ShaderNodeOutputWorld")
    n_out.location = (820, 60)
    nt.links.new(n_mix.outputs["Shader"], n_out.inputs["Surface"])

    # Sol más brillante y vivo (día soleado caribeño)
    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun is not None and sun.type == "LIGHT" and sun.data.type == "SUN":
        sun.data.energy = 5.6
        sun.data.color = (1.0, 0.96, 0.90)

    # Reducir ligeramente el máximo del Mist (0.34 -> 0.22) para aire más limpio de día despejado
    if scene.use_nodes and scene.node_tree:
        for n in scene.node_tree.nodes:
            if n.type == "MAP_RANGE":
                n.inputs["To Max"].default_value = 0.22

    print("[sky_vivid] Cielo azul cobalto + máscara real de cúmulos 4K listo (calibrado para AgX).", flush=True)


def run_blender_worker(args: argparse.Namespace) -> int:
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()
    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    rebuild_vivid_sky_world(bpy)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    print(f"[sky_vivid] LISTO | {out_blend.stat().st_size / 1048576:.1f} MB | {time.time() - t0:.1f}s", flush=True)
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_blend = Path(args.input).resolve() if args.input else MASTER_REALISMO
    with tempfile.TemporaryDirectory(prefix="iuac_skyv_") as tmp_dir:
        tmp_out = Path(tmp_dir) / in_blend.name
        cmd = [
            str(DEFAULT_BLENDER), "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--blender-worker", "--input", str(in_blend), "--output", str(tmp_out),
        ]
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file():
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
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller(a))
