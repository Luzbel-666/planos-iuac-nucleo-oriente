#!/usr/bin/env python3
"""
scripts/realismo/techo_terminal/construir_mesa_estudio.py

FASE 2 — Construye la mesa de estudio forense (sandbox aislado) en:
  escenas/trabajo/00_lookdev/lookdev_techo_terminal_l10_7.blend

Copia por append (SIN tocar el maestro):
  - World `SVBC_Daylight_World` identico
  - Light `Sol_SVBC_Barcelona` identico (5.30, elev 47.9 deg, az -138 deg)
  - Materiales `Membrana_Azotea_Rojo_Terracota_PBR`, `Concreto_Alero_Gris_Claro`, `Pared_Estuco_Azul_Aviacion`

Crea 3 probetas 6x4 m lado a lado (`Probeta_Actual`, `Probeta_Candidata_V2`,
`Probeta_Albedo_Puro`), pretil con albardilla gris y muro azul (generando sombra),
carta gris 18%, ColorChecker 24 parches, esfera cromada, 4 camaras y luz auxiliar
`Sol_Tarde_1630` (oculta por defecto).

Ejecuta tambien los experimentos de aislamiento E0..E4 y exporta passes lineales
(`.exr` multilayer + `.npz` float32) en `renders/trabajo/techo_terminal/02_estudio_fallo/`.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

MASTER_BLEND = REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L10_6_SB2_POLISH.blend"
SANDBOX_BLEND = REPO_ROOT / "escenas" / "trabajo" / "00_lookdev" / "lookdev_techo_terminal_l10_7.blend"
OUT_DIR = REPO_ROOT / "renders" / "trabajo" / "techo_terminal" / "02_estudio_fallo"

# 24 parches ColorChecker Classic (sRGB 0..255)
MACBETH_SRGB = [
    (115, 82, 68), (194, 150, 130), (98, 122, 157), (87, 108, 67), (133, 128, 177), (103, 189, 170),
    (214, 126, 44), (80, 91, 166), (193, 90, 99), (94, 60, 108), (157, 188, 64), (224, 163, 46),
    (56, 61, 150), (70, 148, 73), (175, 54, 60), (231, 199, 31), (187, 86, 149), (8, 133, 161),
    (243, 243, 242), (200, 200, 200), (160, 160, 160), (122, 122, 121), (85, 85, 85), (52, 52, 52),
]


def _srgb_to_lin_scalar(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _set_spec(bsdf: bpy.types.Node, val: float) -> None:
    for nm in ("Specular IOR Level", "Specular"):
        inp = bsdf.inputs.get(nm)
        if inp is not None:
            inp.default_value = val
            return


def _add_aov_mask(mat: bpy.types.Material, name: str = "roof_mask", value: float = 1.0) -> None:
    nt = mat.node_tree
    for n in nt.nodes:
        if n.type == "OUTPUT_AOV" and (getattr(n, "aov_name", None) or n.name) == name:
            n.inputs["Value"].default_value = value
            return
    aov = nt.nodes.new("ShaderNodeOutputAOV")
    if hasattr(aov, "aov_name"):
        aov.aov_name = name
    else:
        aov.name = name
    aov.location = (900, -260)
    aov.inputs["Value"].default_value = value


def _make_box(name: str, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, mat: bpy.types.Material, col: bpy.types.Collection, parent: bpy.types.Object | None = None) -> bpy.types.Object:
    bm = bmesh.new()
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0)))
    uv_l = bm.loops.layers.uv.verify()
    for f in bm.faces:
        f.normal_update()
        n = f.normal
        for lp in f.loops:
            co = lp.vert.co
            if abs(n.z) >= 0.7:
                lp[uv_l].uv = (co.x / 4.0, co.y / 4.0)
            elif abs(n.x) >= 0.7:
                lp[uv_l].uv = (co.y / 4.0, co.z / 4.0)
            else:
                lp[uv_l].uv = (co.x / 4.0, co.z / 4.0)
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def _make_flat_mat(name: str, lin_rgb: tuple[float, float, float], rough: float = 1.0, spec: float = 0.0, met: float = 0.0) -> bpy.types.Material:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bs.inputs["Base Color"].default_value = (*lin_rgb, 1.0)
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = met
    _set_spec(bs, spec)
    nt.links.new(bs.outputs["BSDF"], out.inputs["Surface"])
    return m


def _build_scene() -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    col = scene.collection

    # Append exacto del World, Sol y 3 materiales del maestro (read-only)
    with bpy.data.libraries.load(str(MASTER_BLEND), link=False) as (data_from, data_to):
        data_to.worlds = [w for w in data_from.worlds if w == "SVBC_Daylight_World"]
        data_to.objects = [o for o in data_from.objects if o == "Sol_SVBC_Barcelona"]
        data_to.materials = [
            m for m in data_from.materials
            if m in ("Membrana_Azotea_Rojo_Terracota_PBR", "Concreto_Alero_Gris_Claro", "Pared_Estuco_Azul_Aviacion")
        ]

    world = bpy.data.worlds["SVBC_Daylight_World"]
    scene.world = world
    sun = bpy.data.objects["Sol_SVBC_Barcelona"]
    col.objects.link(sun)

    # Hacer locales imagenes del material para que lookdev sea autocontenido
    for im in bpy.data.images:
        if im.source == "FILE" and im.packed_file is None:
            p = Path(bpy.path.abspath(im.filepath))
            if p.is_file():
                im.filepath = str(p)

    # Copiar material actual para Probeta_Actual (agregando AOV en copia) y Probeta_Albedo_Puro (Spec=0)
    mat_orig = bpy.data.materials["Membrana_Azotea_Rojo_Terracota_PBR"]
    mat_coping = bpy.data.materials["Concreto_Alero_Gris_Claro"]
    mat_azul = bpy.data.materials["Pared_Estuco_Azul_Aviacion"]

    mat_actual = mat_orig.copy()
    mat_actual.name = "Lookdev_Actual_Copy"
    _add_aov_mask(mat_actual, "roof_mask", 1.0)

    mat_cand = mat_orig.copy()
    mat_cand.name = "Lookdev_Candidata_V2_Slot"
    _add_aov_mask(mat_cand, "roof_mask", 1.0)

    mat_pure = mat_orig.copy()
    mat_pure.name = "Lookdev_Albedo_Puro_Spec0"
    bs_p = next(n for n in mat_pure.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    _set_spec(bs_p, 0.0)
    _add_aov_mask(mat_pure, "roof_mask", 1.0)

    # Root dummy orientado exactamente igual que el edificio real (-10.217 deg? rot_z = 100.217 deg en maestro)
    root = bpy.data.objects.new("Lookdev_Root", None)
    col.objects.link(root)
    root.rotation_euler = Euler((0.0, 0.0, math.radians(10.217)), "XYZ")

    # Suelo base neutro para contraste
    mat_ground = _make_flat_mat("Lookdev_Ground", (0.14, 0.13, 0.11), rough=0.95, spec=0.05)
    _make_box("Ground_Base", -24.0, 24.0, -24.0, 24.0, -0.30, -0.10, mat_ground, col, root)

    # 3 probetas 6 x 4 m lado a lado (en coords locales del edificio)
    _make_box("Probeta_Actual", -9.5, -3.5, -2.0, 2.0, -0.10, 0.0, mat_actual, col, root)
    _make_box("Probeta_Candidata_V2", -3.0, 3.0, -2.0, 2.0, -0.10, 0.0, mat_cand, col, root)
    _make_box("Probeta_Albedo_Puro", 3.5, 9.5, -2.0, 2.0, -0.10, 0.0, mat_pure, col, root)

    # Pretil norte + albardilla gris + muro lateral este (proyectando sombra similar a FOTO_163155)
    _make_box("Pretil_Norte_Azul", -9.7, 9.7, 2.0, 2.28, -0.10, 0.92, mat_azul, col, root)
    _make_box("Pretil_Norte_Albardilla", -9.72, 9.72, 1.98, 2.30, 0.92, 1.02, mat_coping, col, root)
    # Muro divisor alto al oeste de Probeta_Actual y este de Probeta_Candidata_V2 para proyectar sombra limpia
    _make_box("Muro_Sombra_Oeste", -9.75, -9.5, -2.0, 2.28, -0.10, 1.55, mat_azul, col, root)
    _make_box("Muro_Sombra_Oeste_Coping", -9.77, -9.48, -2.02, 2.30, 1.55, 1.65, mat_coping, col, root)
    _make_box("Muro_Sombra_V2_Div", 3.0, 3.25, -2.0, 2.28, -0.10, 1.05, mat_azul, col, root)
    _make_box("Muro_Sombra_V2_Coping", 2.98, 3.27, -2.02, 2.30, 1.05, 1.15, mat_coping, col, root)

    # Carta gris 18% plana sobre la probeta central (y otra en la frente para calibrar exposicion)
    mat_g18 = _make_flat_mat("Lookdev_Grey18", (0.18, 0.18, 0.18), rough=1.0, spec=0.0)
    _make_box("Carta_Gris_18_Plana", -0.45, 0.45, -2.85, -2.05, -0.09, 0.005, mat_g18, col, root)

    # ColorChecker procedural de 24 parches (6x4)
    pw, ph = 0.24, 0.24
    ox0, oy0 = -4.2, -3.1
    for idx, rgb in enumerate(MACBETH_SRGB):
        cx = idx % 6
        ry = 3 - (idx // 6)
        lin = tuple(_srgb_to_lin_scalar(c / 255.0) for c in rgb)
        mp = _make_flat_mat(f"Lookdev_CC_{idx:02d}", lin, rough=1.0, spec=0.0)
        _make_box(f"CC_Patch_{idx:02d}", ox0 + cx * pw, ox0 + (cx + 1) * pw - 0.01, oy0 + ry * ph * 0.65, oy0 + (ry + 1) * ph * 0.65 - 0.01, -0.09, 0.006, mp, col, root)

    # Esfera cromada de referencia
    mat_chr = _make_flat_mat("Lookdev_Chrome", (0.95, 0.95, 0.95), rough=0.02, spec=0.5, met=1.0)
    bm_s = bmesh.new()
    bmesh.ops.create_uvsphere(bm_s, u_segments=32, v_segments=16, radius=0.28, matrix=Matrix.Translation((1.35, -2.45, 0.28)))
    for f in bm_s.faces:
        f.smooth = True
    me_s = bpy.data.meshes.new("Esfera_Cromada_Mesh")
    bm_s.to_mesh(me_s)
    bm_s.free()
    me_s.materials.append(mat_chr)
    ob_s = bpy.data.objects.new("Esfera_Cromada", me_s)
    col.objects.link(ob_s)
    ob_s.parent = root

    # Luz auxiliar de tarde (~16:30 en 10.11 N, -64.69 O -> elev ~27 deg, az oeste)
    ld_t = bpy.data.lights.new("Sol_Tarde_1630", type="SUN")
    ld_t.energy = 4.60
    ld_t.color = (1.0, 0.84, 0.65)
    ld_t.angle = math.radians(0.55)
    sun_t = bpy.data.objects.new("Sol_Tarde_1630", ld_t)
    col.objects.link(sun_t)
    # Sol viniendo desde Oeste-Suroeste (-X, -0.25 Y) elev 27 deg -> vector hacia cielo
    s_dir = Vector((-0.86, -0.22, 0.454)).normalized()
    sun_t.rotation_euler = (-s_dir).to_track_quat("-Z", "Y").to_euler()
    sun_t.hide_viewport = True
    sun_t.hide_render = True

    # Camaras (en espacio del root)
    def make_cam(name: str, loc_l: tuple[float, float, float], tgt_l: tuple[float, float, float], lens: float) -> bpy.types.Object:
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        cd.sensor_width = 36.0
        cd.clip_start = 0.08
        cd.clip_end = 1000.0
        co = bpy.data.objects.new(name, cd)
        col.objects.link(co)
        co.parent = root
        co.location = Vector(loc_l)
        co.rotation_euler = (Vector(tgt_l) - Vector(loc_l)).to_track_quat("-Z", "Y").to_euler()
        return co

    make_cam("CAM_AEREA_45", (0.0, -17.5, 16.5), (0.0, 0.0, 0.0), 32.0)
    make_cam("CAM_CENITAL", (0.0, -0.05, 22.0), (0.0, 0.0, 0.0), 34.0)
    make_cam("CAM_FOTO_163210", (-2.2, -3.9, 1.60), (0.6, 1.1, 0.05), 26.0)
    make_cam("CAM_FOTO_163155", (2.6, -3.6, 1.60), (0.0, 1.0, 0.10), 26.0)

    # Render setup + passes + AOV
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 32
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.use_nodes = False

    vl = scene.view_layers[0]
    vl.use_pass_combined = True
    vl.use_pass_diffuse_color = True
    vl.use_pass_diffuse_direct = True
    vl.use_pass_diffuse_indirect = True
    vl.use_pass_glossy_color = True
    vl.use_pass_glossy_direct = True
    vl.use_pass_glossy_indirect = True
    aov = vl.aovs.add()
    aov.name = "roof_mask"
    aov.type = "VALUE"

    scene.camera = bpy.data.objects["CAM_AEREA_45"]
    bpy.context.view_layer.update()

    SANDBOX_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(SANDBOX_BLEND), compress=True)
    print(f"[MESA] Guardada -> {SANDBOX_BLEND}", flush=True)
    return scene


def _render_passes(scene: bpy.types.Scene, cam_name: str, exr_path: Path, npz_path: Path) -> dict[str, np.ndarray]:
    scene.camera = bpy.data.objects[cam_name]
    scene.view_settings.view_transform = "Raw"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.render.image_settings.file_format = "OPEN_EXR_MULTILAYER"
    scene.render.image_settings.color_depth = "32"
    scene.render.filepath = str(exr_path)

    # Captura via compositor File Output en carpeta temporal + render normal
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    comp = nt.nodes.new("CompositorNodeComposite")
    nt.links.new(rl.outputs["Image"], comp.inputs["Image"])

    tmp_dir = exr_path.parent / f"_passes_{exr_path.stem}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    fo = nt.nodes.new("CompositorNodeOutputFile")
    fo.base_path = str(tmp_dir)
    fo.format.file_format = "OPEN_EXR"
    fo.format.color_depth = "32"
    fo.format.color_mode = "RGBA"
    pass_names = ["Image", "DiffCol", "DiffDir", "DiffInd", "GlossCol", "GlossDir", "GlossInd", "roof_mask"]
    fo.file_slots.clear()
    for pn in pass_names:
        fo.file_slots.new(pn)
        if pn in rl.outputs:
            nt.links.new(rl.outputs[pn], fo.inputs[pn])

    bpy.ops.render.render(write_still=True)

    arrays: dict[str, np.ndarray] = {}
    w, h = scene.render.resolution_x, scene.render.resolution_y
    for pn in pass_names:
        cands = sorted(tmp_dir.glob(f"{pn}*.exr"))
        if not cands:
            continue
        im = bpy.data.images.load(str(cands[0]), check_existing=False)
        px = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4))[::-1, :, :3]
        arrays[pn] = px
        bpy.data.images.remove(im)
    np.savez_compressed(str(npz_path), **arrays)
    scene.use_nodes = False
    return arrays


def _run_experiments(scene: bpy.types.Scene) -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    mat_act = bpy.data.materials["Lookdev_Actual_Copy"]
    bs_act = next(n for n in mat_act.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    world = scene.world
    bg_001 = world.node_tree.nodes.get("Background.001")
    mix_sh = world.node_tree.nodes.get("Mix Shader")
    fac_link_from = mix_sh.inputs[0].links[0].from_socket if (mix_sh and mix_sh.inputs[0].is_linked) else None

    exps = {}

    # E0: Baseline (luz maestro + material actual)
    arr0 = _render_passes(scene, "CAM_AEREA_45", OUT_DIR / "E0_baseline.exr", OUT_DIR / "E0_baseline.npz")
    exps["E0_baseline"] = "Luz maestro + material actual (Spec=0.36, Rough~0.71)"

    # E1: Specular = 0 en material actual (aisla aporte glossy exacto)
    bs_act.inputs.get("Specular IOR Level", bs_act.inputs.get("Specular")).default_value = 0.0
    arr1 = _render_passes(scene, "CAM_AEREA_45", OUT_DIR / "E1_spec0.exr", OUT_DIR / "E1_spec0.npz")
    bs_act.inputs.get("Specular IOR Level", bs_act.inputs.get("Specular")).default_value = 0.36
    exps["E1_spec0"] = "Specular=0 en Lookdev_Actual_Copy (aisla velo glossy)"

    # E2: World sin Background.001 (solo HDRI 0.60, SOLO SANDBOX para diagnostico forense)
    if mix_sh and fac_link_from is not None:
        world.node_tree.links.remove(mix_sh.inputs[0].links[0])
        mix_sh.inputs[0].default_value = 0.0
    _render_passes(scene, "CAM_AEREA_45", OUT_DIR / "E2_world_no_bg001.exr", OUT_DIR / "E2_world_no_bg001.npz")
    if mix_sh and fac_link_from is not None:
        world.node_tree.links.new(fac_link_from, mix_sh.inputs[0])
    exps["E2_world_no_bg001"] = "SOLO SANDBOX: World sin Background.001 (HDRI 0.60 uniforme)"

    # E4: Rugosidad fija 0.88 vs ~0.71 actual
    rough_inp = bs_act.inputs["Roughness"]
    prev_r_from = rough_inp.links[0].from_socket if rough_inp.is_linked else None
    if prev_r_from is not None:
        mat_act.node_tree.links.remove(rough_inp.links[0])
    rough_inp.default_value = 0.88
    _render_passes(scene, "CAM_AEREA_45", OUT_DIR / "E4_rough088.exr", OUT_DIR / "E4_rough088.npz")
    rough_inp.default_value = 0.71
    _render_passes(scene, "CAM_AEREA_45", OUT_DIR / "E4_rough071.exr", OUT_DIR / "E4_rough071.npz")
    if prev_r_from is not None:
        mat_act.node_tree.links.new(prev_r_from, rough_inp)
    exps["E4_rough"] = "Comparativa rugosidad fija 0.71 vs 0.88 (Spec=0.36)"

    # E5 (auxiliar): CAM_FOTO_163210 con Sol_Tarde_1630 para validar sombras/relieve
    sun_m = bpy.data.objects["Sol_SVBC_Barcelona"]
    sun_t = bpy.data.objects["Sol_Tarde_1630"]
    sun_m.hide_render = True
    sun_t.hide_render = False
    _render_passes(scene, "CAM_FOTO_163210", OUT_DIR / "AUX_163210_tarde.exr", OUT_DIR / "AUX_163210_tarde.npz")
    sun_m.hide_render = False
    sun_t.hide_render = True

    (OUT_DIR / "experimentos_meta.json").write_text(json.dumps(exps, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("[MESA] Experimentos E0, E1, E2, E4 y AUX_163210 exportados OK.", flush=True)
    return 0


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-experiments", action="store_true")
    args = ap.parse_args(argv)
    scene = _build_scene()
    if not args.skip_experiments:
        return _run_experiments(scene)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
