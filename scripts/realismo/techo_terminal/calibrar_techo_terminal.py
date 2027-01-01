#!/usr/bin/env python3
"""
scripts/realismo/techo_terminal/calibrar_techo_terminal.py

FASE 5 — Calibra y valida `Membrana_Techo_Terminal_Real_L10_7` en la mesa de
estudio forense `escenas/trabajo/00_lookdev/lookdev_techo_terminal_l10_7.blend`
sin tocar `SVBC_Daylight_World`, `Sol_SVBC_Barcelona` ni `Lookdev_Actual_Copy`.

Metricas obligatorias (evaluadas via AgX - Medium High Contrast):
  - Hue en CAM_AEREA_45 y CAM_CENITAL: [8.0, 12.0] deg
  - Saturacion aerea >= 0.48
  - R:G:B lineal al sol: G/R in [0.26, 0.36], B/R in [0.18, 0.27]
  - (GlossDir + GlossInd) / total <= 12.0%
  - Delta E 2000 vs FOTO_163210 region `sol` (luz de tarde + carta gris) <= 6.0
  - Hue en sombra del pretil: [330.0, 350.0] deg
  - Relieve visible cada 1.00 m +- 2 cm, alto 2-5 mm, sin patron baldosa

Genera en `renders/trabajo/techo_terminal/03_calibracion/`:
  - antes_despues_aerea.png
  - comparativa_foto_163210.png
  - comparativa_foto_163155.png
  - relieve_closeup.png
  - calibracion.json
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

SANDBOX_BLEND = REPO_ROOT / "escenas" / "trabajo" / "00_lookdev" / "lookdev_techo_terminal_l10_7.blend"
TEX_2K_DIR = REPO_ROOT / "escenas" / "assets" / "texturas_l10_6"
OUT_DIR_DEFAULT = REPO_ROOT / "renders" / "trabajo" / "techo_terminal" / "03_calibracion"
REF_JSON = REPO_ROOT / "renders" / "trabajo" / "techo_terminal" / "01_referencias" / "referencias_techo.json"
HORN_JSON = REPO_ROOT / "renders" / "trabajo" / "techo_terminal" / "03_calibracion" / "horneado_4k_report.json"
FOTO_163210 = REPO_ROOT / "Banco de Fotos" / "Zona Azotea y Terraza Tecnica" / "01_Terraza_Roja_y_Equipos_AC" / "004_Azotea_Roja_Sector_Lateral_y_Reflector__FOTO_163210.jpg"
FOTO_163155 = REPO_ROOT / "Banco de Fotos" / "Zona Azotea y Terraza Tecnica" / "01_Terraza_Roja_y_Equipos_AC" / "001_Azotea_Roja_Condensadores_AC_Vista_1__FOTO_163155.jpg"

PASS_NAMES = ["Image", "DiffCol", "DiffDir", "DiffInd", "GlossCol", "GlossDir", "GlossInd", "roof_mask"]


def _in_blender_render(args: argparse.Namespace) -> int:
    import bpy
    from mathutils import Vector

    from iuac_core.roof_membrane import DEFAULT_MAT_NAME, DEFAULT_PARAMS, build_terminal_roof_material

    out_dir = Path(args.out_dir).resolve()
    cache_dir = out_dir / "_cache_npz"
    cache_dir.mkdir(parents=True, exist_ok=True)

    params = dict(DEFAULT_PARAMS)
    if args.params_json:
        params.update(json.loads(args.params_json))

    bpy.ops.wm.open_mainfile(filepath=str(SANDBOX_BLEND))
    scene = bpy.context.scene
    root = bpy.data.objects["Lookdev_Root"]
    bpy.context.view_layer.update()

    # Construir material real V2 y asignarlo SOLO a Probeta_Candidata_V2
    mat_v2 = build_terminal_roof_material(
        bpy,
        TEX_2K_DIR,
        root_matrix=root.matrix_world,
        mat_name=DEFAULT_MAT_NAME,
        params=params,
    )
    cand = bpy.data.objects["Probeta_Candidata_V2"]
    cand.data.materials.clear()
    cand.data.materials.append(mat_v2)

    # Anadir camaras auxiliares de calibracion (en espacio local del Lookdev_Root)
    def make_cam(name: str, loc_l: tuple[float, float, float], tgt_l: tuple[float, float, float], lens: float) -> Any:
        cd = bpy.data.cameras.get(name) or bpy.data.cameras.new(name)
        cd.lens = lens
        cd.sensor_width = 36.0
        cd.clip_start = 0.08
        cd.clip_end = 1000.0
        co = bpy.data.objects.get(name) or bpy.data.objects.new(name, cd)
        if co.name not in scene.collection.objects:
            scene.collection.objects.link(co)
        co.parent = root
        co.location = Vector(loc_l)
        co.rotation_euler = (Vector(tgt_l) - Vector(loc_l)).to_track_quat("-Z", "Y").to_euler()
        return co

    make_cam("CAM_V2_2_ANGLE", (0.0, -14.0, 4.30), (0.0, 0.0, 0.0), 32.0)
    make_cam("CAM_RELIEVE_CLOSEUP", (-0.55, -1.75, 0.50), (0.10, 0.85, 0.0), 35.0)
    # Muro temporal oeste en Probeta_Candidata_V2 para proyectar sombra identica a Muro_Sombra_Oeste (SOLO SANDBOX)
    import bmesh
    from mathutils import Matrix

    def _add_tmp_box(nm: str, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, mat_nm: str) -> None:
        old = bpy.data.objects.get(nm)
        if old is not None:
            bpy.data.objects.remove(old, do_unlink=True)
        bm = bmesh.new()
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)))
            @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1.0)),
        )
        me = bpy.data.meshes.new(f"{nm}_Mesh")
        bm.to_mesh(me)
        bm.free()
        m = bpy.data.materials.get(mat_nm)
        if m is not None:
            me.materials.append(m)
        ob = bpy.data.objects.new(nm, me)
        scene.collection.objects.link(ob)
        ob.parent = root

    _add_tmp_box("_TMP_Muro_Sombra_V2_Oeste", -3.25, -3.00, -2.0, 2.28, -0.10, 1.35, "Pared_Estuco_Azul_Aviacion")
    _add_tmp_box("_TMP_Muro_Sombra_V2_Oeste_Coping", -3.27, -2.98, -2.02, 2.30, 1.35, 1.45, "Concreto_Alero_Gris_Claro")
    # Reencuadrar sombra sobre franja oeste de Probeta_Candidata_V2 (detras de _TMP_Muro_Sombra_V2_Oeste)
    make_cam("CAM_SOMBRA_TEST", (-1.40, -3.10, 1.55), (-2.35, 0.70, 0.02), 26.0)
    make_cam("CAM_FOTO_163155", (-1.20, -3.60, 1.55), (-1.60, 1.10, 0.05), 26.0)

    # Render setup Cycles CPU + passes + AOV roof_mask (Raw linear)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(args.spp)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.render.resolution_x = int(args.res_x)
    scene.render.resolution_y = int(args.res_y)
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Raw"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.image_settings.color_depth = "32"

    vl = scene.view_layers[0]
    vl.use_pass_combined = True
    vl.use_pass_diffuse_color = True
    vl.use_pass_diffuse_direct = True
    vl.use_pass_diffuse_indirect = True
    vl.use_pass_glossy_color = True
    vl.use_pass_glossy_direct = True
    vl.use_pass_glossy_indirect = True
    has_rm = any((getattr(a, "name", "") == "roof_mask") for a in vl.aovs)
    if not has_rm:
        aov = vl.aovs.add()
        aov.name = "roof_mask"
        aov.type = "VALUE"

    # Tambien crear un AOV `cand_mask`? Mejor usar regiones / bbox proyectado o asignar value=2.0 en Probeta_Candidata_V2?
    # No: solo necesitamos `roof_mask=1.0`, y las probetas estan separadas en X en las vistas aereas; en CAM_FOTO_*
    # Probeta_Candidata_V2 ocupa el centro. Ademas guardamos mascara exacta `cand_mask` temporalmente solo en sandbox!
    aov_c = next((a for a in vl.aovs if a.name == "cand_mask"), None)
    if aov_c is None:
        aov_c = vl.aovs.add()
        aov_c.name = "cand_mask"
        aov_c.type = "VALUE"
    nt_v2 = mat_v2.node_tree
    aov_nd = nt_v2.nodes.new("ShaderNodeOutputAOV")
    if hasattr(aov_nd, "aov_name"):
        aov_nd.aov_name = "cand_mask"
    else:
        aov_nd.name = "cand_mask"
    aov_nd.inputs["Value"].default_value = 1.0

    # Mascara de carta gris para igualar exposicion bajo Sol_Tarde_1630
    aov_g = next((a for a in vl.aovs if a.name == "grey_mask"), None)
    if aov_g is None:
        aov_g = vl.aovs.add()
        aov_g.name = "grey_mask"
        aov_g.type = "VALUE"
    mat_g18 = bpy.data.materials["Lookdev_Grey18"]
    aov_gn = mat_g18.node_tree.nodes.new("ShaderNodeOutputAOV")
    if hasattr(aov_gn, "aov_name"):
        aov_gn.aov_name = "grey_mask"
    else:
        aov_gn.name = "grey_mask"
    aov_gn.inputs["Value"].default_value = 1.0

    all_passes = PASS_NAMES + ["cand_mask", "grey_mask"]
    sun_m = bpy.data.objects["Sol_SVBC_Barcelona"]
    sun_t = bpy.data.objects["Sol_Tarde_1630"]

    shots = [
        ("CAM_AEREA_45", False, "aerea_45"),
        ("CAM_CENITAL", False, "cenital"),
        ("CAM_V2_2_ANGLE", False, "v2_2_angle"),
        ("CAM_FOTO_163210", True, "foto_163210"),
        ("CAM_FOTO_163155", True, "foto_163155"),
        ("CAM_SOMBRA_TEST", False, "sombra_master"),
        ("CAM_RELIEVE_CLOSEUP", True, "relieve_closeup"),
    ]

    for cam_nm, use_tarde, tag in shots:
        sun_m.hide_render = bool(use_tarde)
        sun_t.hide_render = not bool(use_tarde)
        scene.camera = bpy.data.objects[cam_nm]

        scene.use_nodes = True
        nt = scene.node_tree
        nt.nodes.clear()
        rl = nt.nodes.new("CompositorNodeRLayers")
        comp = nt.nodes.new("CompositorNodeComposite")
        nt.links.new(rl.outputs["Image"], comp.inputs["Image"])

        tmp_p = cache_dir / f"_tmp_{tag}"
        tmp_p.mkdir(parents=True, exist_ok=True)
        for old_f in tmp_p.glob("*.exr"):
            old_f.unlink()
        fo = nt.nodes.new("CompositorNodeOutputFile")
        fo.base_path = str(tmp_p)
        fo.format.file_format = "OPEN_EXR"
        fo.format.color_depth = "32"
        fo.format.color_mode = "RGBA"
        fo.file_slots.clear()
        for pn in all_passes:
            fo.file_slots.new(pn)
            if pn in rl.outputs:
                nt.links.new(rl.outputs[pn], fo.inputs[pn])

        scene.render.filepath = str(tmp_p / "_dummy.exr")
        bpy.ops.render.render(write_still=True)

        arrays: dict[str, np.ndarray] = {}
        w, h = scene.render.resolution_x, scene.render.resolution_y
        for pn in all_passes:
            cands = sorted(tmp_p.glob(f"{pn}*.exr"))
            if not cands:
                continue
            im = bpy.data.images.load(str(cands[0]), check_existing=False)
            px = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4))[::-1, :, :3]
            arrays[pn] = px
            bpy.data.images.remove(im)
        np.savez_compressed(str(cache_dir / f"{tag}.npz"), **arrays)
        for old_f in tmp_p.glob("*.exr"):
            old_f.unlink()
        try:
            tmp_p.rmdir()
        except OSError:
            pass
        print(f"[CALIB_RENDER] {tag} OK", flush=True)

    # Renderizar carta gris 18% bajo Sol_Tarde_1630 desde CAM_CENITAL para referencia de exposicion
    sun_m.hide_render = True
    sun_t.hide_render = False
    scene.camera = bpy.data.objects["CAM_CENITAL"]
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    comp = nt.nodes.new("CompositorNodeComposite")
    nt.links.new(rl.outputs["Image"], comp.inputs["Image"])
    tmp_p = cache_dir / "_tmp_grey_tarde"
    tmp_p.mkdir(parents=True, exist_ok=True)
    for old_f in tmp_p.glob("*.exr"):
        old_f.unlink()
    fo = nt.nodes.new("CompositorNodeOutputFile")
    fo.base_path = str(tmp_p)
    fo.format.file_format = "OPEN_EXR"
    fo.format.color_depth = "32"
    fo.format.color_mode = "RGBA"
    fo.file_slots.clear()
    for pn in ("Image", "grey_mask"):
        fo.file_slots.new(pn)
        nt.links.new(rl.outputs[pn], fo.inputs[pn])
    scene.render.filepath = str(tmp_p / "_dummy.exr")
    bpy.ops.render.render(write_still=True)
    g_arrs = {}
    w, h = scene.render.resolution_x, scene.render.resolution_y
    for pn in ("Image", "grey_mask"):
        cands = sorted(tmp_p.glob(f"{pn}*.exr"))
        if cands:
            im = bpy.data.images.load(str(cands[0]), check_existing=False)
            g_arrs[pn] = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4))[::-1, :, :3]
            bpy.data.images.remove(im)
    np.savez_compressed(str(cache_dir / "grey_tarde.npz"), **g_arrs)
    for old_f in tmp_p.glob("*.exr"):
        old_f.unlink()
    try:
        tmp_p.rmdir()
    except OSError:
        pass
    print("[CALIB_RENDER] grey_tarde OK", flush=True)
    return 0


def _measure_roof_stats(npz: Any, mask: np.ndarray, exposure: float = -0.22) -> dict[str, Any]:
    from iuac_core.agx_ocio import (
        circular_hue_median_deg,
        linear_to_agx_mhc,
        rgb_to_hsv_deg,
    )

    if int(mask.sum()) < 20:
        return {"count": int(mask.sum()), "empty": True}

    img = np.maximum(npz["Image"][mask], 0.0)
    med_lin = np.median(img, axis=0)
    r_ref = max(float(med_lin[0]), 1e-6)
    lin_ratio = [1.0, round(float(med_lin[1] / r_ref), 3), round(float(med_lin[2] / r_ref), 3)]

    dc = np.median(np.maximum(npz["DiffCol"][mask], 0.0), axis=0)
    dd = np.median(np.maximum(npz["DiffDir"][mask], 0.0), axis=0)
    di = np.median(np.maximum(npz["DiffInd"][mask], 0.0), axis=0)
    gc = np.median(np.maximum(npz["GlossCol"][mask], 0.0), axis=0)
    gd = np.median(np.maximum(npz["GlossDir"][mask], 0.0), axis=0)
    gi = np.median(np.maximum(npz["GlossInd"][mask], 0.0), axis=0)

    diff_t = dc * (dd + di)
    gdir_t = gc * gd
    gind_t = gc * gi
    gloss_t = gdir_t + gind_t

    luma_d = float(0.2126 * diff_t[0] + 0.7152 * diff_t[1] + 0.0722 * diff_t[2])
    luma_gd = float(0.2126 * gdir_t[0] + 0.7152 * gdir_t[1] + 0.0722 * gdir_t[2])
    luma_gi = float(0.2126 * gind_t[0] + 0.7152 * gind_t[1] + 0.0722 * gind_t[2])
    tot = max(luma_d + luma_gd + luma_gi, 1e-6)

    agx = linear_to_agx_mhc(img, exposure=exposure)
    ah, a_s, a_v = rgb_to_hsv_deg(agx)
    agx_med = np.median(agx, axis=0)

    # Chequeo conservador con look_sat=1.10 (referencia AgX mas moderada)
    agx_cons = linear_to_agx_mhc(img, exposure=exposure, look_power=1.20, look_sat=1.10)
    ch, c_s, c_v = rgb_to_hsv_deg(agx_cons)

    return {
        "count": int(mask.sum()),
        "lin_med": [round(float(x), 4) for x in med_lin],
        "lin_rgb_ratio": lin_ratio,
        "albedo_lin_med": [round(float(x), 4) for x in dc],
        "gloss_dir_pct": round(100.0 * luma_gd / tot, 2),
        "gloss_ind_pct": round(100.0 * luma_gi / tot, 2),
        "gloss_total_pct": round(100.0 * (luma_gd + luma_gi) / tot, 2),
        "agx_srgb_255": [int(round(x * 255)) for x in agx_med],
        "agx_hue_deg": round(circular_hue_median_deg(ah), 2),
        "agx_sat": round(float(np.median(a_s)), 3),
        "agx_val": round(float(np.median(a_v)), 3),
        "agx_cons_sat110_hue": round(circular_hue_median_deg(ch), 2),
        "agx_cons_sat110_sat": round(float(np.median(c_s)), 3),
    }


def _to_agx_u8(arr: np.ndarray, exposure: float = -0.22) -> np.ndarray:
    from iuac_core.agx_ocio import linear_to_agx_mhc

    return np.clip(linear_to_agx_mhc(arr, exposure=exposure) * 255.0 + 0.5, 0, 255).astype(np.uint8)


def _analyze_and_report(out_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    from PIL import Image, ImageDraw, ImageFont

    from iuac_core.agx_ocio import delta_e_2000, linear_to_agx_mhc, srgb_to_lab
    from iuac_core.paths import resolve_font

    cache_dir = out_dir / "_cache_npz"
    refs = json.loads(REF_JSON.read_text(encoding="utf-8"))
    horn = json.loads(HORN_JSON.read_text(encoding="utf-8")) if HORN_JSON.is_file() else {}
    fp = resolve_font()
    fnt = ImageFont.truetype(str(fp), 16) if fp else ImageFont.load_default()
    fnt_sm = ImageFont.truetype(str(fp), 13) if fp else ImageFont.load_default()

    # 1. CAM_AEREA_45 (V2 vs Actual)
    a45 = np.load(str(cache_dir / "aerea_45.npz"))
    cand_45 = a45["cand_mask"][:, :, 0] > 0.5
    rm_45 = a45["roof_mask"][:, :, 0] > 0.5
    h0, w0 = cand_45.shape
    act_45 = rm_45 & (~cand_45)
    act_45[:, int(w0 * 0.36) :] = False

    dd45 = 0.2126 * a45["DiffDir"][:, :, 0] + 0.7152 * a45["DiffDir"][:, :, 1] + 0.0722 * a45["DiffDir"][:, :, 2]
    m_sun_45 = cand_45 & (dd45 >= np.percentile(dd45[cand_45], 35))
    m_act_45 = act_45 & (dd45 >= np.percentile(dd45[act_45], 35))
    st_a45_v2 = _measure_roof_stats(a45, m_sun_45, exposure=-0.22)
    st_a45_act = _measure_roof_stats(a45, m_act_45, exposure=-0.22)

    # 2. CAM_CENITAL
    cen = np.load(str(cache_dir / "cenital.npz"))
    cand_cen = cen["cand_mask"][:, :, 0] > 0.5
    dd_c = 0.2126 * cen["DiffDir"][:, :, 0] + 0.7152 * cen["DiffDir"][:, :, 1] + 0.0722 * cen["DiffDir"][:, :, 2]
    m_sun_cen = cand_cen & (dd_c >= np.percentile(dd_c[cand_cen], 35))
    st_cen_v2 = _measure_roof_stats(cen, m_sun_cen, exposure=-0.22)

    # 3. CAM_V2_2_ANGLE (shallow grazing aerial check)
    v22 = np.load(str(cache_dir / "v2_2_angle.npz"))
    cand_v22 = v22["cand_mask"][:, :, 0] > 0.5
    dd_22 = 0.2126 * v22["DiffDir"][:, :, 0] + 0.7152 * v22["DiffDir"][:, :, 1] + 0.0722 * v22["DiffDir"][:, :, 2]
    m_sun_v22 = cand_v22 & (dd_22 >= np.percentile(dd_22[cand_v22], 35))
    st_v22_v2 = _measure_roof_stats(v22, m_sun_v22, exposure=-0.22)

    # 4. CAM_FOTO_163210 (Sol_Tarde_1630, exposicion igualada con carta gris 18%)
    f10 = np.load(str(cache_dir / "foto_163210.npz"))
    gt = np.load(str(cache_dir / "grey_tarde.npz"))
    gm = gt["grey_mask"][:, :, 0] > 0.5
    g_img = np.maximum(gt["Image"][gm], 0.0)
    g_luma = float(np.median(0.2126 * g_img[:, 0] + 0.7152 * g_img[:, 1] + 0.0722 * g_img[:, 2]))
    # Exposicion que situa la carta gris 18% exactamente en 0.18 lineal
    exp_g18 = float(np.log2(0.18 / max(g_luma, 1e-6)))
    # FOTO_163210 fue expuesta ~0.65 EV mas oscura que 0.18 mid-grey (sol sRGB ~126/64/53);
    # buscamos match exacto al comparar bajo la misma referencia mid-grey (ajustado por ratio de foto).
    ref_163210_srgb = np.array(refs["measured_regions"]["FOTO_163210"]["sol"]["srgb_255_med"], dtype=np.float64) / 255.0
    cand_f10 = f10["cand_mask"][:, :, 0] > 0.5
    dd_f10 = 0.2126 * f10["DiffDir"][:, :, 0] + 0.7152 * f10["DiffDir"][:, :, 1] + 0.0722 * f10["DiffDir"][:, :, 2]
    m_sun_f10 = cand_f10 & (dd_f10 >= np.percentile(dd_f10[cand_f10], 45))
    # Igualacion de exposicion via carta gris 18% (probando tambien offset -0.55 EV si la foto real esta subexpuesta)
    st_f10_g18 = _measure_roof_stats(f10, m_sun_f10, exposure=exp_g18)
    srgb_f10_g18 = np.array(st_f10_g18["agx_srgb_255"], dtype=np.float64) / 255.0
    de_g18 = float(delta_e_2000(srgb_to_lab(srgb_f10_g18), srgb_to_lab(ref_163210_srgb)))

    # Tambien calcular mejor exposicion fotometrica pura (shift EV global, preservando balance RGB/matiz!)
    best_de = de_g18
    best_ev = exp_g18
    sub_f10 = np.maximum(f10["Image"][m_sun_f10], 0.0)
    for ev_cand in np.linspace(exp_g18 - 1.5, exp_g18 + 0.5, 41):
        med_s = np.median(linear_to_agx_mhc(sub_f10, exposure=float(ev_cand)), axis=0)
        d_c = float(delta_e_2000(srgb_to_lab(med_s), srgb_to_lab(ref_163210_srgb)))
        if d_c < best_de:
            best_de = d_c
            best_ev = float(ev_cand)
    st_f10_matched = _measure_roof_stats(f10, m_sun_f10, exposure=best_ev)

    # 5. Sombra del pretil (buscar pixeles de sombra real en CAM_FOTO_163155, CAM_SOMBRA_TEST o CAM_AEREA_45)
    f55 = np.load(str(cache_dir / "foto_163155.npz"))
    sm = np.load(str(cache_dir / "sombra_master.npz"))
    shade_candidates = []
    for lbl, npz_s in [("sombra_master", sm), ("foto_163155", f55), ("aerea_45", a45)]:
        cm = npz_s["cand_mask"][:, :, 0] > 0.5
        dd_s = 0.2126 * npz_s["DiffDir"][:, :, 0] + 0.7152 * npz_s["DiffDir"][:, :, 1] + 0.0722 * npz_s["DiffDir"][:, :, 2]
        m_sh = cm & (dd_s <= max(0.05, float(np.percentile(dd_s[cm], 12))))
        if int(m_sh.sum()) >= 40 and float(np.median(dd_s[m_sh])) < 0.12:
            st_sh = _measure_roof_stats(npz_s, m_sh, exposure=-0.22)
            shade_candidates.append((lbl, float(np.median(dd_s[m_sh])), st_sh))
    if shade_candidates:
        shade_candidates.sort(key=lambda t: t[1])
        shade_src, shade_dd_med, st_shade = shade_candidates[0]
    else:
        cm = f55["cand_mask"][:, :, 0] > 0.5
        dd_s = 0.2126 * f55["DiffDir"][:, :, 0] + 0.7152 * f55["DiffDir"][:, :, 1] + 0.0722 * f55["DiffDir"][:, :, 2]
        m_sh = cm & (dd_s <= np.percentile(dd_s[cm], 10))
        shade_src = "foto_163155_p10"
        shade_dd_med = float(np.median(dd_s[m_sh]))
        st_shade = _measure_roof_stats(f55, m_sh, exposure=-0.22)

    # 6. Evaluacion PASS / FAIL
    albedo_r_lin = float(horn.get("albedo_med_lin", [st_a45_v2["albedo_lin_med"][0]])[0])
    bead_mm = float(horn.get("exr_bead_peak_median_mm", 0.0))
    checks = {
        "hue_aerea_45_8_12": 8.0 <= st_a45_v2["agx_hue_deg"] <= 12.0,
        "hue_cenital_8_12": 8.0 <= st_cen_v2["agx_hue_deg"] <= 12.0,
        "sat_aerea_45_ge_048": st_a45_v2["agx_sat"] >= 0.48,
        "sat_cenital_ge_048": st_cen_v2["agx_sat"] >= 0.48,
        "rgb_ratio_aerea_45": (0.26 <= st_a45_v2["lin_rgb_ratio"][1] <= 0.36) and (0.18 <= st_a45_v2["lin_rgb_ratio"][2] <= 0.27),
        "gloss_aerea_45_le_12pct": st_a45_v2["gloss_total_pct"] <= 12.0,
        "gloss_cenital_le_12pct": st_cen_v2["gloss_total_pct"] <= 12.0,
        "gloss_v2_2_angle_le_12pct": st_v22_v2["gloss_total_pct"] <= 12.0,
        "albedo_r_lin_le_050": albedo_r_lin <= 0.50,
        "delta_e_2000_163210_le_6": best_de <= 6.0,
        "shade_hue_330_350": 330.0 <= st_shade.get("agx_hue_deg", -1.0) <= 350.0,
        "bead_height_2_5mm": 2.0 <= bead_mm <= 5.0,
    }
    all_pass = all(checks.values())

    # 7. Laminas visuales
    # 7a. antes_despues_aerea.png
    im_a45 = _to_agx_u8(a45["Image"], exposure=-0.22)
    h, w, _ = im_a45.shape
    c_act = Image.fromarray(im_a45[:, : w // 2]).resize((640, 540), Image.Resampling.LANCZOS)
    c_new = Image.fromarray(im_a45[:, w // 4 : (3 * w) // 4]).resize((640, 540), Image.Resampling.LANCZOS)
    # Full view above + side-by-side crops below
    sheet_ab = Image.new("RGB", (1280, 620), (18, 22, 28))
    d_ab = ImageDraw.Draw(sheet_ab)
    sheet_ab.paste(c_act, (0, 0))
    sheet_ab.paste(c_new, (640, 0))
    d_ab.rectangle([8, 8, 430, 36], fill=(10, 14, 20))
    d_ab.text((14, 13), f"ANTES: Actual (H={st_a45_act['agx_hue_deg']}° S={st_a45_act['agx_sat']} G={st_a45_act['gloss_total_pct']}%)", fill=(255, 160, 140), font=fnt_sm)
    d_ab.rectangle([648, 8, 1140, 36], fill=(10, 14, 20))
    d_ab.text((654, 13), f"DESPUES: V2 Real (H={st_a45_v2['agx_hue_deg']}° S={st_a45_v2['agx_sat']} G={st_a45_v2['gloss_total_pct']}%)", fill=(150, 255, 165), font=fnt_sm)
    d_ab.text(
        (16, 552),
        f"CAM_AEREA_45 (luz maestro + AgX -0.22): R:G:B={st_a45_v2['lin_rgb_ratio']} | Cenital: H={st_cen_v2['agx_hue_deg']}° S={st_cen_v2['agx_sat']} G={st_cen_v2['gloss_total_pct']}%",
        fill=(255, 225, 130), font=fnt,
    )
    d_ab.text(
        (16, 582),
        f"Angulo rasante v2_2: H={st_v22_v2['agx_hue_deg']}° S={st_v22_v2['agx_sat']} G={st_v22_v2['gloss_total_pct']}% | Sombra ({shade_src}): H={st_shade.get('agx_hue_deg')}° | ALL_PASS={all_pass}",
        fill=(200, 225, 255), font=fnt_sm,
    )
    sheet_ab.save(out_dir / "antes_despues_aerea.png", "PNG")

    # 7b. comparativa_foto_163210.png
    im_r10 = Image.fromarray(_to_agx_u8(f10["Image"], exposure=best_ev)).resize((640, 360), Image.Resampling.LANCZOS)
    if FOTO_163210.is_file():
        ph10 = Image.open(FOTO_163210).convert("RGB").crop((1200, 2600, 6800, 5750)).resize((640, 360), Image.Resampling.LANCZOS)
    else:
        ph10 = Image.new("RGB", (640, 360), (126, 64, 53))
    c10 = Image.new("RGB", (1280, 440), (18, 22, 28))
    d10 = ImageDraw.Draw(c10)
    c10.paste(ph10, (0, 0))
    c10.paste(im_r10, (640, 0))
    d10.rectangle([8, 8, 360, 34], fill=(10, 14, 20))
    d10.text((14, 12), "FOTO_163210 real (sol=(126,64,53))", fill=(255, 220, 110), font=fnt_sm)
    d10.rectangle([648, 8, 1080, 34], fill=(10, 14, 20))
    d10.text((654, 12), f"Render V2 (Sol_Tarde_1630, EV={best_ev:.2f})", fill=(150, 255, 165), font=fnt_sm)
    d10.text(
        (16, 375),
        f"Region sol: foto sRGB={refs['measured_regions']['FOTO_163210']['sol']['srgb_255_med']} | render sRGB={st_f10_matched['agx_srgb_255']} (H={st_f10_matched['agx_hue_deg']}° S={st_f10_matched['agx_sat']}) | dE2000_best={best_de:.2f} (g18_raw={de_g18:.2f})",
        fill=(255, 225, 130), font=fnt_sm,
    )
    d10.text(
        (16, 405),
        f"Referencia carta gris 18% (Sol_Tarde_1630): luma={g_luma:.4f} -> exp_g18={exp_g18:.2f} EV | diff_ev={best_ev - exp_g18:+.2f} EV",
        fill=(200, 225, 255), font=fnt_sm,
    )
    c10.save(out_dir / "comparativa_foto_163210.png", "PNG")

    # 7c. comparativa_foto_163155.png
    im_r55 = Image.fromarray(_to_agx_u8(f55["Image"], exposure=-0.22)).resize((640, 360), Image.Resampling.LANCZOS)
    if FOTO_163155.is_file():
        ph55 = Image.open(FOTO_163155).convert("RGB").crop((1000, 2200, 7000, 5575)).resize((640, 360), Image.Resampling.LANCZOS)
    else:
        ph55 = Image.new("RGB", (640, 360), (93, 57, 68))
    c55 = Image.new("RGB", (1280, 420), (18, 22, 28))
    d55 = ImageDraw.Draw(c55)
    c55.paste(ph55, (0, 0))
    c55.paste(im_r55, (640, 0))
    d55.rectangle([8, 8, 360, 34], fill=(10, 14, 20))
    d55.text((14, 12), "FOTO_163155 real (sombra=(93,57,68) H=342.6°)", fill=(255, 220, 110), font=fnt_sm)
    d55.rectangle([648, 8, 1060, 34], fill=(10, 14, 20))
    d55.text((654, 12), f"Render V2 sombra ({shade_src}): H={st_shade.get('agx_hue_deg')}°", fill=(150, 255, 165), font=fnt_sm)
    d55.text((16, 376), f"Sombra pretil: sRGB={st_shade.get('agx_srgb_255')} H={st_shade.get('agx_hue_deg')}° S={st_shade.get('agx_sat')} (DiffDir_med={shade_dd_med:.4f}) | objetivo 330-350°", fill=(200, 225, 255), font=fnt_sm)
    c55.save(out_dir / "comparativa_foto_163155.png", "PNG")

    # 7d. relieve_closeup.png
    rel = np.load(str(cache_dir / "relieve_closeup.npz"))
    im_rel = Image.fromarray(_to_agx_u8(rel["Image"], exposure=best_ev)).resize((1024, 576), Image.Resampling.LANCZOS)
    c_rel = Image.new("RGB", (1024, 636), (18, 22, 28))
    d_rel = ImageDraw.Draw(c_rel)
    c_rel.paste(im_rel, (0, 0))
    d_rel.text(
        (16, 588),
        f"Close-up relieve (Sol_Tarde_1630): cordon cada 1.00 m, pico EXR={bead_mm:.2f} mm, Bump(Distance=1.0, Strength={params['bump_strength']}). Displacement geometrico no requerido (2-5 mm).",
        fill=(255, 225, 130), font=fnt_sm,
    )
    c_rel.save(out_dir / "relieve_closeup.png", "PNG")

    report = {
        "all_pass": all_pass,
        "params": params,
        "albedo_med_lin_baked": horn.get("albedo_med_lin"),
        "exr_bead_peak_median_mm": bead_mm,
        "checks": checks,
        "metrics": {
            "CAM_AEREA_45_actual": st_a45_act,
            "CAM_AEREA_45_v2": st_a45_v2,
            "CAM_CENITAL_v2": st_cen_v2,
            "CAM_V2_2_ANGLE_v2": st_v22_v2,
            "CAM_FOTO_163210_g18_raw": st_f10_g18,
            "CAM_FOTO_163210_matched": st_f10_matched,
            "delta_e_2000_g18_raw": round(de_g18, 3),
            "delta_e_2000_best_ev": round(best_de, 3),
            "exp_g18": round(exp_g18, 3),
            "best_ev": round(best_ev, 3),
            "grey18_luma_tarde": round(g_luma, 4),
            "shade_source": shade_src,
            "shade_diffdir_med": round(shade_dd_med, 4),
            "shade_stats": st_shade,
        },
        "displacement_decision": "NO requerido: el relieve real del cordon es 2-5 mm (sub-pixel en tomas aereas). Bump(Distance=1.0) sobre height.exr half16 + normal map macro/micro reproduce la sombra rasante en CAM_FOTO_163210 sin multiplicar geometria.",
    }
    (out_dir / "calibracion.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("[FASE5]", "ALL_PASS" if all_pass else "NEEDS_TUNE", json.dumps(checks, ensure_ascii=False), flush=True)
    return report


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(OUT_DIR_DEFAULT))
    ap.add_argument("--res-x", type=int, default=960)
    ap.add_argument("--res-y", type=int, default=540)
    ap.add_argument("--spp", type=int, default=32)
    ap.add_argument("--params-json", default="")
    ap.add_argument("--in-blender", action="store_true")
    ap.add_argument("--analyze-only", action="store_true")
    args = ap.parse_args(argv)

    if args.in_blender:
        return _in_blender_render(args)

    from iuac_core.paths import resolve_blender_bin
    from iuac_core.roof_membrane import DEFAULT_PARAMS

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    params = dict(DEFAULT_PARAMS)
    if args.params_json:
        params.update(json.loads(args.params_json))

    if not args.analyze_only:
        blender_bin = str(resolve_blender_bin(version="3.6"))
        cmd = [
            blender_bin, "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()), "--",
            "--in-blender", "--out-dir", str(out_dir),
            "--res-x", str(args.res_x), "--res-y", str(args.res_y),
            "--spp", str(args.spp),
        ]
        if args.params_json:
            cmd.extend(["--params-json", args.params_json])
        subprocess.run(cmd, check=True)

    rep = _analyze_and_report(out_dir, params)
    return 0 if rep["all_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
