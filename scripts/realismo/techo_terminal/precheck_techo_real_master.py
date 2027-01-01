#!/usr/bin/env python3
"""
scripts/realismo/techo_terminal/precheck_techo_real_master.py

FASE 7 — Renderiza close-ups de la azotea real sobre el maestro L10.6 y extrae
passes lineales + AOV `roof_mask` de `v2_2` y `v4_3` para:
  1. Medir metricas reales AgX sobre la cubierta del terminal (v2_2 y v4_3).
  2. Medir diferencia absoluta media de pixeles FUERA del techo (~roof_mask
     dilatada 4 px) respecto al precheck anterior (<= 1.0/255).

Guarda en `renders/trabajo/qa_l10_6_local_precheck/qa_techo_terminal/`.
"""
from __future__ import annotations

import argparse
import importlib.util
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

MASTER_BLEND = REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L10_6_SB2_POLISH.blend"
OUT_DIR_DEFAULT = REPO_ROOT / "renders" / "trabajo" / "qa_l10_6_local_precheck" / "qa_techo_terminal"
PREV_V22 = REPO_ROOT / "renders" / "trabajo" / "qa_l10_6_local_precheck" / "qa_airside_y_carro" / "v2_2.png"
PREV_V43 = REPO_ROOT / "renders" / "trabajo" / "qa_l10_6_local_precheck" / "qa_airside_y_carro" / "v4_3.png"
PASS_NAMES = ["Image", "DiffCol", "DiffDir", "DiffInd", "GlossCol", "GlossDir", "GlossInd", "roof_mask"]


def _in_blender(args: argparse.Namespace) -> int:
    import bpy
    from mathutils import Vector

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = out_dir / "_cache_master_npz"
    cache_dir.mkdir(parents=True, exist_ok=True)

    sec_spec = importlib.util.spec_from_file_location("sec_p7", str(SCRIPTS_DIR / "iuac_core" / "sectores.py"))
    sec_mod = importlib.util.module_from_spec(sec_spec)
    sys.modules["sec_p7"] = sec_mod
    sec_spec.loader.exec_module(sec_mod)

    fc_spec = importlib.util.spec_from_file_location("fc_p7", str(SCRIPTS_DIR / "iuac_core" / "frustum_culling.py"))
    fc_mod = importlib.util.module_from_spec(fc_spec)
    sys.modules["fc_p7"] = fc_mod
    fc_spec.loader.exec_module(fc_mod)

    bpy.ops.wm.open_mainfile(filepath=str(MASTER_BLEND))
    scene = bpy.context.scene
    root = bpy.data.objects["INT_FINAL_Edificio_IUAC_Root"]
    R = root.matrix_world.copy()

    def bw(x: float, y: float, z: float) -> Vector:
        return R @ Vector((x, y, z))

    target_vl = scene.view_layers.get("VL_Exterior_Aereo_50km") or scene.view_layers[0]
    for vl in scene.view_layers:
        vl.use = (vl.name == target_vl.name)
    sec_mod.aplicar_perfil_sector(
        scene, target_vl.name, view_layer=target_vl, sync_compositor=True,
        json_path=REPO_ROOT / "04_Trabajo en equipo" / "sectores_escena.json",
    )

    def make_cam(name: str, loc: Vector, tgt: Vector, lens: float) -> Any:
        cd = bpy.data.cameras.get(name) or bpy.data.cameras.new(name)
        cd.lens = lens
        cd.sensor_width = 36.0
        cd.clip_start = 0.08
        cd.clip_end = 60000.0
        co = bpy.data.objects.get(name) or bpy.data.objects.new(name, cd)
        if co.name not in scene.objects:
            scene.collection.objects.link(co)
        co.location = loc
        co.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
        return co

    c_v22 = make_cam("_P7_v2_2", bw(-44.0, -78.0, 28.0), bw(4.0, 8.0, 5.0), 28.0)
    c_v43 = make_cam("_P7_v4_3", bw(-22.0, 74.0, 22.0), bw(16.0, 18.0, 4.5), 24.0)
    c_163155 = make_cam("_P7_163155", bw(11.5, 22.0, 5.85), bw(15.5, 28.0, 4.35), 26.0)

    c_163210_candidates = [
        ("north_airside_wsw", bw(26.5, 30.5, 5.50), bw(8.0, 26.0, 3.90)),
        ("east_terrace_w", bw(26.5, 16.5, 5.50), bw(12.0, 14.5, 3.90)),
        ("north_mid_e", bw(12.0, 29.0, 5.50), bw(26.0, 26.0, 3.90)),
    ]
    dg = bpy.context.evaluated_depsgraph_get()
    chosen_163210 = c_163210_candidates[-1]
    for cname, cloc, ctgt in c_163210_candidates:
        cdir = (ctgt - cloc).normalized()
        hit, hloc, _hnrm, _hidx, hobj, _hmat = scene.ray_cast(dg, cloc, cdir, distance=30.0)
        hdist = float((hloc - cloc).length) if hit else 30.0
        hname = hobj.name if hobj is not None else None
        print(f"[P7] 163210 cand={cname} hit={hit} obj={hname} dist={hdist:.2f}m", flush=True)
        if (not hit) or hdist >= 4.0:
            chosen_163210 = (cname, cloc, ctgt)
            print(f"[P7] 163210 SELECTED={cname} (clear dist={hdist:.2f}m, obj={hname})", flush=True)
            break
    c_163210 = make_cam("_P7_163210", chosen_163210[1], chosen_163210[2], 26.0)
    target_vl.update()
    fc_mod.apply_safe_frustum_culling(bpy, scene, cameras=[c_v22, c_v43, c_163210, c_163155], margin=0.30)

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(args.spp)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.render.resolution_x = int(args.res_x)
    scene.render.resolution_y = int(args.res_y)
    scene.render.resolution_percentage = 100
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = 0
    scene.render.simplify_subdivision_render = 0

    # 1. Close-ups reales en PNG (AgX si existe, sino Filmic MHC)
    scene.use_nodes = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    if "AgX" in [it.identifier for it in scene.view_settings.bl_rna.properties["view_transform"].enum_items]:
        scene.view_settings.view_transform = "AgX"
    else:
        scene.view_settings.view_transform = "Filmic"
        scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = -0.22

    for cam, fname in ((c_163210, "closeup_azotea_163210.png"), (c_163155, "closeup_azotea_163155.png")):
        scene.camera = cam
        scene.render.filepath = str(out_dir / fname)
        bpy.ops.render.render(write_still=True)
        print(f"[P7] Close-up OK -> {fname}", flush=True)

    # 2. Passes lineales + AOV roof_mask para v2_2 y v4_3
    target_vl.use_pass_combined = True
    target_vl.use_pass_diffuse_color = True
    target_vl.use_pass_diffuse_direct = True
    target_vl.use_pass_diffuse_indirect = True
    target_vl.use_pass_glossy_color = True
    target_vl.use_pass_glossy_direct = True
    target_vl.use_pass_glossy_indirect = True
    if not any(a.name == "roof_mask" for a in target_vl.aovs):
        aov = target_vl.aovs.add()
        aov.name = "roof_mask"
        aov.type = "VALUE"
    target_vl.update()

    scene.view_settings.view_transform = "Raw"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.image_settings.color_depth = "32"

    for cam, tag in ((c_v22, "v2_2"), (c_v43, "v4_3")):
        scene.camera = cam
        scene.use_nodes = True
        nt = scene.node_tree
        nt.nodes.clear()
        rl = nt.nodes.new("CompositorNodeRLayers")
        rl.scene = scene
        rl.layer = target_vl.name
        assert "roof_mask" in rl.outputs, f"AOV 'roof_mask' no encontrado en rl.outputs: {list(rl.outputs.keys())}"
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
        for pn in PASS_NAMES:
            fo.file_slots.new(pn)
            if pn in rl.outputs:
                nt.links.new(rl.outputs[pn], fo.inputs[pn])

        scene.render.filepath = str(tmp_p / "_dummy.exr")
        bpy.ops.render.render(write_still=True)

        arrays: dict[str, np.ndarray] = {}
        w, h = scene.render.resolution_x, scene.render.resolution_y
        for pn in PASS_NAMES:
            cands = sorted(tmp_p.glob(f"{pn}*.exr"))
            if not cands:
                continue
            im = bpy.data.images.load(str(cands[0]), check_existing=False)
            arrays[pn] = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4))[::-1, :, :3]
            bpy.data.images.remove(im)
        assert "roof_mask" in arrays and float(arrays["roof_mask"][:, :, 0].max()) > 0.5, (
            f"roof_mask vacio o faltante para {tag}: keys={list(arrays.keys())}"
        )
        np.savez_compressed(str(cache_dir / f"{tag}_passes.npz"), **arrays)
        for old_f in tmp_p.glob("*.exr"):
            old_f.unlink()
        try:
            tmp_p.rmdir()
        except OSError:
            pass
        print(f"[P7] Passes OK -> {tag}_passes.npz", flush=True)
    return 0


def _analyze(out_dir: Path) -> dict[str, Any]:
    from PIL import Image
    from scipy.ndimage import binary_dilation

    from iuac_core.agx_ocio import circular_hue_median_deg, linear_to_agx_mhc, rgb_to_hsv_deg

    cache_dir = out_dir / "_cache_master_npz"
    rep: dict[str, Any] = {"shots": {}, "off_roof_diff": {}}
    for tag, prev_p in (("v2_2", PREV_V22), ("v4_3", PREV_V43)):
        npz = np.load(str(cache_dir / f"{tag}_passes.npz"))
        rm = npz["roof_mask"][:, :, 0] > 0.5
        dd = 0.2126 * npz["DiffDir"][:, :, 0] + 0.7152 * npz["DiffDir"][:, :, 1] + 0.0722 * npz["DiffDir"][:, :, 2]
        m_sun = rm & (dd >= np.percentile(dd[rm], 45))
        img_sun = np.maximum(npz["Image"][m_sun], 0.0)
        med_lin = np.median(img_sun, axis=0)
        ratio = [1.0, round(float(med_lin[1] / max(med_lin[0], 1e-6)), 3), round(float(med_lin[2] / max(med_lin[0], 1e-6)), 3)]
        dc = np.median(np.maximum(npz["DiffCol"][m_sun], 0.0), axis=0)
        dd_v = np.median(np.maximum(npz["DiffDir"][m_sun], 0.0), axis=0)
        di_v = np.median(np.maximum(npz["DiffInd"][m_sun], 0.0), axis=0)
        gc = np.median(np.maximum(npz["GlossCol"][m_sun], 0.0), axis=0)
        gd = np.median(np.maximum(npz["GlossDir"][m_sun], 0.0), axis=0)
        gi = np.median(np.maximum(npz["GlossInd"][m_sun], 0.0), axis=0)
        dt = dc * (dd_v + di_v)
        gt = gc * (gd + gi)
        ld = float(0.2126 * dt[0] + 0.7152 * dt[1] + 0.0722 * dt[2])
        lg = float(0.2126 * gt[0] + 0.7152 * gt[1] + 0.0722 * gt[2])
        agx = linear_to_agx_mhc(img_sun, exposure=-0.22)
        ah, a_s, a_v = rgb_to_hsv_deg(agx)
        hue_deg = round(circular_hue_median_deg(ah), 2)
        sat_val = round(float(np.median(a_s)), 3)
        gloss_pct = round(100.0 * lg / max(ld + lg, 1e-6), 2)
        rep["shots"][tag] = {
            "roof_px": int(rm.sum()),
            "sun_px": int(m_sun.sum()),
            "lin_rgb_ratio": ratio,
            "gloss_total_pct": gloss_pct,
            "agx_srgb_255": [int(round(x * 255)) for x in np.median(agx, axis=0)],
            "agx_hue_deg": hue_deg,
            "agx_sat": sat_val,
            "agx_val": round(float(np.median(a_v)), 3),
            "checks": {
                "hue_8_12": bool(8.0 <= hue_deg <= 12.0),
                "sat_ge_048": bool(sat_val >= 0.48),
                "rgb_ratio_band": bool(0.26 <= ratio[1] <= 0.36 and 0.18 <= ratio[2] <= 0.27),
                "gloss_le_12pct": bool(gloss_pct <= 12.0),
            },
        }

        agx_full = linear_to_agx_mhc(np.maximum(npz["Image"], 0.0), exposure=-0.22)
        Image.fromarray(np.clip(agx_full * 255.0 + 0.5, 0, 255).astype(np.uint8), mode="RGB").save(
            out_dir / f"{tag}_agx_preview.png", "PNG"
        )

        cur_p = out_dir / f"{tag}.png"
        if cur_p.is_file() and prev_p.is_file():
            a = np.asarray(Image.open(cur_p).convert("RGB"), dtype=np.float32)
            b = np.asarray(Image.open(prev_p).convert("RGB"), dtype=np.float32)
            if a.shape == b.shape:
                off = ~binary_dilation(rm, iterations=4)
                diff = np.abs(a - b)[off]
                rep["off_roof_diff"][tag] = {
                    "compared_against": str(prev_p.relative_to(REPO_ROOT).as_posix()),
                    "off_roof_pixels": int(off.sum()),
                    "mean_abs_diff_255": round(float(diff.mean()), 4),
                    "p95_abs_diff_255": round(float(np.percentile(diff, 95)), 4),
                    "pass_le_1_255": bool(float(diff.mean()) <= 1.0),
                }

    # Hoja comparativa lado a lado zoomed del techo v2_2: SB3 AgX vs L10.7 AgX
    sb3_v22 = REPO_ROOT / "renders" / "storyboard_3_0" / "3d_puro" / "v2_2_raw.png"
    new_v22_agx = out_dir / "v2_2_agx_preview.png"
    if sb3_v22.is_file() and new_v22_agx.is_file():
        from PIL import ImageDraw

        im_old = Image.open(sb3_v22).convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS)
        im_new = Image.open(new_v22_agx).convert("RGB")
        # Crop enfocado en la cubierta del terminal IUAC/BAER en v2_2
        crop_box = (0, 150, 960, 620)
        c_old = im_old.crop(crop_box).resize((640, 640), Image.Resampling.LANCZOS)
        c_new = im_new.crop(crop_box).resize((640, 640), Image.Resampling.LANCZOS)
        comp = Image.new("RGB", (1280, 720), (16, 20, 26))
        comp.paste(c_old, (0, 0))
        comp.paste(c_new, (640, 0))
        dr = ImageDraw.Draw(comp)
        dr.rectangle([8, 8, 280, 38], fill=(10, 14, 20))
        dr.text((16, 16), "ANTES SB3 AgX (v2_2_raw)", fill=(255, 165, 140))
        dr.rectangle([648, 8, 950, 38], fill=(10, 14, 20))
        dr.text((656, 16), "DESPUES L10.7 AgX (v2_2)", fill=(150, 255, 165))
        s22 = rep["shots"].get("v2_2", {})
        s43 = rep["shots"].get("v4_3", {})
        dr.text(
            (18, 654),
            f"v2_2 L10.7 AgX (-0.22): sRGB={s22.get('agx_srgb_255')} | H={s22.get('agx_hue_deg')} deg | S={s22.get('agx_sat')} | V={s22.get('agx_val')} | Gloss={s22.get('gloss_total_pct')}%",
            fill=(255, 225, 130),
        )
        dr.text(
            (18, 684),
            f"v4_3 L10.7 AgX (-0.22): sRGB={s43.get('agx_srgb_255')} | H={s43.get('agx_hue_deg')} deg | S={s43.get('agx_sat')} | V={s43.get('agx_val')} | Gloss={s43.get('gloss_total_pct')}%",
            fill=(200, 225, 255),
        )
        comp.save(out_dir / "comparativa_v2_2_antes_despues.png", "PNG")

    out_json = out_dir / "qa_techo_terminal_report.json"
    out_json.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("[P7] Report ->", json.dumps(rep, indent=2, ensure_ascii=False), flush=True)
    return rep


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(OUT_DIR_DEFAULT))
    ap.add_argument("--res-x", type=int, default=1280)
    ap.add_argument("--res-y", type=int, default=720)
    ap.add_argument("--spp", type=int, default=24)
    ap.add_argument("--in-blender", action="store_true")
    ap.add_argument("--analyze-only", action="store_true")
    args = ap.parse_args(argv)

    if args.in_blender:
        return _in_blender(args)

    from iuac_core.paths import resolve_blender_bin

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not args.analyze_only:
        blender_bin = str(resolve_blender_bin(version="3.6"))
        cmd = [
            blender_bin, "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()), "--",
            "--in-blender", "--out-dir", str(out_dir),
            "--res-x", str(args.res_x), "--res-y", str(args.res_y),
            "--spp", str(args.spp),
        ]
        subprocess.run(cmd, check=True)
    _analyze(out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
