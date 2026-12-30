#!/usr/bin/env python3
"""
scripts/realismo/precheck_visual_local_eevee.py

Gate 3.5 — Compuerta visual preventiva local (`0 CU` Colab) sobre sandbox ligero.
Genera automaticamente 4 entregables:
  1. `contact_sheet_textures_2d.png` (aspect ratio real 1:1 de texturas 2D nuevas)
  2. `contact_sheet_assets_3d.png` (estudio 3/4 de plantillas nuevas en escena)
  3. `precheck_contact_sheet_eevee.png` + `ab_cenital_vs_ortho_local.png`
     (+ `precheck_ground_coverage_diag.png` con `--diagnostic-overlay`)
  4. `precheck_local_report.json` (sello `blend_sha256` + `verify_rendered_png` + Gate 3B)

Cascada anti-crash local (Intel OpenGL `ig75icd64.dll`):
  - Intento 1: `BLENDER_EEVEE` (1280x720, 32 spp, use_gtao=True, use_persistent_data=True)
  - Fallback automatico si EEVEE crashea (`rc in (11, -11, 3221225477)`):
    `CYCLES_CPU_FAST` (CPU, 8 spp, max_bounces=2, tex_limit=512, 1024x576)

Uso:
  python scripts/realismo/precheck_visual_local_eevee.py \\
    --blend escenas/trabajo/01_sandboxes/sandbox_desur_plc.blend \\
    --spec "04_Trabajo en equipo/spec_desur_plc_czgnb52.json" \\
    --out-dir renders/trabajo/00_realismo_qa/piloto_flujo_v2_precheck_local \\
    --diagnostic-overlay --strict
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.paths import resolve_blender_bin, resolve_font  # noqa: E402
from iuac_core.render_profile import verify_rendered_png  # noqa: E402
from iuac_core.sector_spec import load_normalized_spec, poly_bbox_xy  # noqa: E402

CRASH_CODES = {11, -11, 3221225477, -1073741819}
ORTHO_Z19 = REPO_ROOT / "auditoria_mapa_satelital" / "assets" / "ortho_z19.webp"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_font(sz: int):
    from PIL import ImageFont

    fp = resolve_font("arialbd.ttf")
    if fp is not None:
        try:
            return ImageFont.truetype(str(fp), sz)
        except Exception:
            pass
    return ImageFont.load_default()


def _build_textures_2d_sheet(nspec: dict[str, Any], out_path: Path) -> tuple[bool, list[str]]:
    from PIL import Image, ImageDraw

    texs = nspec["texturas_2d_nuevas"]
    errors: list[str] = []
    if not texs:
        im = Image.new("RGB", (900, 140), (22, 24, 28))
        dr = ImageDraw.Draw(im)
        dr.text((24, 52), "Sin texturas_2d_nuevas declaradas en spec.", fill=(220, 224, 230), font=_load_font(20))
        im.save(out_path, "PNG", optimize=True)
        return True, errors

    panel_w = 1360
    pad = 24
    hdr = 42
    rendered_panels: list[tuple[Image.Image, str, bool]] = []
    for tx in texs:
        rel = tx["archivo"]
        tp = Path(rel) if Path(rel).is_absolute() else (REPO_ROOT / rel)
        qw, qh = float(tx["target_quad_w_m"]), float(tx["target_quad_h_m"])
        if not tp.is_file():
            errors.append(f"TEX2D faltante: {rel}")
            stub = Image.new("RGB", (panel_w, 160), (65, 22, 22))
            rendered_panels.append((stub, f"MISSING: {tp.name}", False))
            continue
        with Image.open(tp) as src:
            iw, ih = src.size
            rgb = src.convert("RGB")
        r_img = iw / max(1, ih)
        r_3d = (qw / qh) if (qw > 0 and qh > 0) else r_img
        dist = max(r_img / r_3d, r_3d / r_img) if r_3d > 0 else 1.0
        delta_pct = (dist - 1.0) * 100.0
        ok = (min(iw, ih) >= 256) and (dist <= 1.08)
        if not ok:
            errors.append(f"TEX2D FAIL {tp.name}: {iw}x{ih}, dist={dist:.3f}x")
        scale = min(panel_w / iw, 460.0 / ih)
        nw, nh = max(1, int(round(iw * scale))), max(1, int(round(ih * scale)))
        resized = rgb.resize((nw, nh), Image.Resampling.LANCZOS)
        lbl = f"{tp.name} | {iw}x{ih} px | ratio_img={r_img:.2f} | ratio_3d={r_3d:.2f} | delta={delta_pct:.1f}% | {'PASS' if ok else 'FAIL'}"
        rendered_panels.append((resized, lbl, ok))

    total_h = pad + sum(hdr + im.height + pad for im, _, _ in rendered_panels)
    canvas = Image.new("RGB", (panel_w + pad * 2, max(200, total_h)), (18, 20, 24))
    dr = ImageDraw.Draw(canvas)
    f = _load_font(20)
    y = pad
    for im, lbl, ok in rendered_panels:
        color = (120, 238, 155) if ok else (255, 105, 105)
        dr.text((pad, y + 6), lbl, fill=color, font=f)
        x_off = pad + (panel_w - im.width) // 2
        canvas.paste(im, (x_off, y + hdr))
        y += hdr + im.height + pad
    canvas.save(out_path, "PNG", optimize=True)
    return len(errors) == 0, errors


def _fit_tile(im_path: Path, tw: int, th: int):
    from PIL import Image

    with Image.open(im_path) as im:
        rgb = im.convert("RGB")
        s = min(tw / rgb.width, th / rgb.height)
        nw, nh = max(1, int(rgb.width * s)), max(1, int(rgb.height * s))
        rs = rgb.resize((nw, nh), Image.Resampling.LANCZOS)
        bg = Image.new("RGB", (tw, th), (20, 22, 26))
        bg.paste(rs, ((tw - nw) // 2, (th - nh) // 2))
        return bg


def _compose_eevee_sheet(shot_paths: list[tuple[str, Path]], out_path: Path) -> None:
    from PIL import Image, ImageDraw

    if not shot_paths:
        return
    cols = 2
    rows = (len(shot_paths) + 1) // 2
    tw, th, pad, hdr = 800, 450, 14, 34
    sheet = Image.new("RGB", (tw * cols + pad * (cols + 1), (th + hdr) * rows + pad * (rows + 1)), (16, 18, 22))
    dr = ImageDraw.Draw(sheet)
    f = _load_font(18)
    for idx, (lbl, sp) in enumerate(shot_paths):
        r, c = divmod(idx, cols)
        x0 = pad + c * (tw + pad)
        y0 = pad + r * (th + hdr + pad)
        dr.text((x0 + 4, y0 + 6), lbl, fill=(238, 240, 232), font=f)
        if sp.is_file():
            sheet.paste(_fit_tile(sp, tw, th), (x0, y0 + hdr))
    sheet.save(out_path, "PNG", optimize=True)


def _build_ab_cenital(cenital_png: Path, ortho_bbox: list[float] | None, cam_cfg: dict[str, Any] | None, out_path: Path) -> None:
    from PIL import Image, ImageDraw

    if not cenital_png.is_file() or not ORTHO_Z19.is_file():
        return
    with Image.open(ORTHO_Z19) as oz:
        ow, oh = oz.size
        crop = None
        if ortho_bbox and cam_cfg:
            ox0, ox1, oy0, oy1 = ortho_bbox
            cx, cy, cz = cam_cfg["loc_enu"]
            lens = float(cam_cfg.get("lens_mm", 50.0))
            half_w = abs(cz) * (18.0 / max(1.0, lens))
            half_h = half_w * (9.0 / 16.0)
            u0 = (cx - half_w - ox0) / max(1e-6, ox1 - ox0)
            u1 = (cx + half_w - ox0) / max(1e-6, ox1 - ox0)
            v0 = (oy1 - (cy + half_h)) / max(1e-6, oy1 - oy0)
            v1 = (oy1 - (cy - half_h)) / max(1e-6, oy1 - oy0)
            px0 = max(0, min(ow - 10, int(round(u0 * ow))))
            px1 = max(px0 + 10, min(ow, int(round(u1 * ow))))
            py0 = max(0, min(oh - 10, int(round(v0 * oh))))
            py1 = max(py0 + 10, min(oh, int(round(v1 * oh))))
            crop = oz.crop((px0, py0, px1, py1)).convert("RGB")
        if crop is None:
            crop = oz.convert("RGB")

    tw, th, pad, hdr = 820, 462, 16, 40
    canvas = Image.new("RGB", (tw * 2 + pad * 3, th + hdr + pad * 2), (16, 18, 22))
    dr = ImageDraw.Draw(canvas)
    f = _load_font(20)
    s = min(tw / crop.width, th / crop.height)
    cr = crop.resize((max(1, int(crop.width * s)), max(1, int(crop.height * s))), Image.Resampling.LANCZOS)
    canvas.paste(cr, (pad + (tw - cr.width) // 2, hdr + pad + (th - cr.height) // 2))
    canvas.paste(_fit_tile(cenital_png, tw, th), (tw + pad * 2, hdr + pad))
    dr.text((pad, 10), "SATELITE ortho_z19.webp (ENU calibrado)", fill=(240, 240, 232), font=f)
    dr.text((tw + pad * 2, 10), "PRE-CHECK LOCAL (0 CU)", fill=(130, 235, 165), font=f)
    canvas.save(out_path, "PNG", optimize=True)


def _run_blender_worker(args: argparse.Namespace) -> int:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    nspec = load_normalized_spec(Path(args.spec).resolve())
    col_name = nspec["collection_name"]
    poly = nspec["poligono_enu_m"]
    x0, x1, y0, y1 = poly_bbox_xy(poly, pad_m=65.0) if len(poly) >= 3 else (-500, 500, -500, 500)

    scene = bpy.context.scene
    vl = scene.view_layers.get("VL_Exterior_Aereo_50km")
    if vl is not None:
        for v in scene.view_layers:
            v.use = (v == vl)
        bpy.context.window.view_layer = vl

    # Registrar bbox real de ortho_z19 para crop ENU exacto
    ortho_bbox = None
    z19 = bpy.data.objects.get("M4_Terreno_Ortofoto_IUAC_z19")
    if z19 is not None and z19.type == "MESH":
        cs = [z19.matrix_world @ Vector(c) for c in z19.bound_box]
        ortho_bbox = [min(p.x for p in cs), max(p.x for p in cs), min(p.y for p in cs), max(p.y for p in cs)]

    # Podar en memoria cualquier geometria lejana (> ROI) para evitar carga 50 km
    target_col = bpy.data.collections.get(col_name)
    target_objs = set(target_col.all_objects) if target_col else set()
    for o in list(bpy.data.objects):
        if o.type in ("CAMERA", "LIGHT") or o in target_objs:
            continue
        if o.name in ("M4_Terreno_Ortofoto_IUAC_z18", "M4_Terreno_Ortofoto_IUAC_z19", "Sol_SVBC_Barcelona"):
            continue
        if any(c.name.startswith(("_Tpl_", "Tpl_", "SEC_09")) for c in o.users_collection):
            continue
        if o.name.startswith(("Ent50k_", "CiudadESE_", "BosqueUrbano_", "Horizonte_", "Terreno_Satelite_")):
            o.hide_render = True
            continue
        try:
            cs = [o.matrix_world @ Vector(c) for c in o.bound_box]
            if max(p.x for p in cs) < x0 or min(p.x for p in cs) > x1 or max(p.y for p in cs) < y0 or min(p.y for p in cs) > y1:
                o.hide_render = True
        except Exception:
            pass

    # Configurar motor local segun intento (EEVEE vs CYCLES_CPU_FAST)
    scene.use_nodes = False
    scene.render.film_transparent = False
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.0

    res_x, res_y = [int(v) for v in args.res.lower().split("x")]
    if args.engine == "CYCLES_CPU_FAST":
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = 8
        scene.cycles.use_adaptive_sampling = False
        scene.cycles.max_bounces = 2
        scene.cycles.diffuse_bounces = 1
        scene.cycles.glossy_bounces = 1
        scene.cycles.transmission_bounces = 2
        scene.cycles.transparent_max_bounces = 6
        scene.cycles.use_denoising = False
        scene.cycles.texture_limit_render = "512"
        scene.render.resolution_x = 1024
        scene.render.resolution_y = 576
    else:
        scene.render.engine = "BLENDER_EEVEE"
        scene.eevee.taa_render_samples = int(args.eevee_samples)
        scene.eevee.use_gtao = True
        scene.eevee.shadow_cascade_size = "2048"
        scene.render.resolution_x = res_x
        scene.render.resolution_y = res_y

    # Cielo ligero diurno (sin coste HDRI 4K) + Sol SVBC
    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun is not None and sun.type == "LIGHT":
        el, az = math.radians(42.0), math.radians(310.0)
        sun_from = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
        sun.rotation_euler = (-sun_from).normalized().to_track_quat("-Z", "Y").to_euler()
        sun.data.energy = 3.2
    w = bpy.data.worlds.new("PRECHECK_SKY_FAST")
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.58, 0.72, 0.90, 1.0)
    bg.inputs["Strength"].default_value = 0.90
    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])
    scene.world = w

    cams = nspec["camaras_qa"][:4]
    # Asegurar que exista la toma cenital primero si esta en spec
    cen_cams = [c for c in nspec["camaras_qa"] if "cenital" in c["id"].lower()]
    if cen_cams and cen_cams[0] not in cams:
        cams = [cen_cams[0]] + cams[:3]
    rendered: list[dict[str, Any]] = []
    cen_info: dict[str, Any] | None = None
    for cfg in cams:
        sid = cfg["id"]
        cd = bpy.data.cameras.new(f"PRE_{sid}")
        co = bpy.data.objects.new(f"PRE_{sid}", cd)
        scene.collection.objects.link(co)
        co.location = Vector(cfg["loc_enu"])
        cd.lens = float(cfg["lens_mm"])
        cd.sensor_width = 36.0
        cd.clip_start = 0.2
        cd.clip_end = 5000.0
        if "cenital" in sid.lower():
            co.rotation_euler = (0.0, 0.0, 0.0)
            cen_info = cfg
        else:
            co.rotation_euler = (Vector(cfg["tgt_enu"]) - Vector(cfg["loc_enu"])).to_track_quat("-Z", "Y").to_euler()
        scene.camera = co
        out_p = out_dir / f"precheck_{sid}.png"
        scene.render.filepath = str(out_p)
        bpy.ops.render.render(write_still=True)
        rendered.append({"id": sid, "path": str(out_p)})

    # Mapa falso-color de cobertura de suelo (`--diagnostic-overlay`)
    diag_png_str = ""
    if args.diagnostic_overlay and cen_info is not None:
        def _flat_mat(name: str, rgba: tuple[float, float, float, float]):
            m = bpy.data.materials.new(name)
            m.use_nodes = True
            m.node_tree.nodes.clear()
            em = m.node_tree.nodes.new("ShaderNodeEmission")
            em.inputs["Color"].default_value = rgba
            om = m.node_tree.nodes.new("ShaderNodeOutputMaterial")
            m.node_tree.links.new(em.outputs["Emission"], om.inputs["Surface"])
            return m

        m_green = _flat_mat("_Diag_Recinto_Ground", (0.08, 0.78, 0.22, 1.0))
        m_blue = _flat_mat("_Diag_Public_Road", (0.12, 0.36, 0.92, 1.0))
        m_red = _flat_mat("_Diag_Exposed_Ortho", (0.95, 0.08, 0.08, 1.0))
        m_orange = _flat_mat("_Diag_Exposed_Hombrillo", (0.98, 0.52, 0.04, 1.0))

        saved_mats: list[tuple[Any, list[Any]]] = []
        for o in bpy.data.objects:
            if o.type != "MESH" or o.hide_render or o.data is None:
                continue
            ov_mat = None
            if o in target_objs and any(t in o.name.lower() for t in ("patio", "acera", "brocal", "isla", "verge", "bahia", "rayado")):
                ov_mat = m_green
            elif o.name.startswith(("M3_Av_Aeropuerto_Calzada_", "B1_Orfa_SO_Rampa_", "M3_Av_Interseccion_")):
                ov_mat = m_blue
            elif o.name.startswith("M4_Terreno_Ortofoto_"):
                ov_mat = m_red
            elif o.name.startswith("M3_Av_Hombrillo_"):
                ov_mat = m_orange
            if ov_mat is not None:
                saved_mats.append((o, list(o.data.materials)))
                o.data.materials.clear()
                o.data.materials.append(ov_mat)

        cd_d = bpy.data.cameras.new("PRE_DIAG_CENITAL")
        co_d = bpy.data.objects.new("PRE_DIAG_CENITAL", cd_d)
        scene.collection.objects.link(co_d)
        co_d.location = Vector(cen_info["loc_enu"])
        co_d.rotation_euler = (0.0, 0.0, 0.0)
        cd_d.lens = float(cen_info["lens_mm"])
        cd_d.sensor_width = 36.0
        scene.camera = co_d
        if args.engine != "CYCLES_CPU_FAST":
            scene.eevee.taa_render_samples = 4
        else:
            scene.cycles.samples = 1
        diag_p = out_dir / "precheck_ground_coverage_diag.png"
        scene.render.filepath = str(diag_p)
        bpy.ops.render.render(write_still=True)
        diag_png_str = str(diag_p)
        for o, orig_m in saved_mats:
            o.data.materials.clear()
            for mm in orig_m:
                o.data.materials.append(mm)

    # Studio 3/4 contact sheet para plantillas nuevas (`Tpl_*` / `_Tpl_*` referenciadas por la coleccion)
    assets_sheet_str = ""
    tpl_cols = sorted(
        {
            o.instance_collection for o in target_objs
            if o.type == "EMPTY" and getattr(o, "instance_collection", None) is not None
        },
        key=lambda c: c.name,
    )
    if tpl_cols:
        st_scene = bpy.data.scenes.new("PRECHECK_ASSETS_STUDIO")
        st_scene.use_nodes = False
        st_scene.render.engine = scene.render.engine
        if st_scene.render.engine == "CYCLES":
            st_scene.cycles.device = "CPU"
            st_scene.cycles.samples = 4
            st_scene.cycles.use_denoising = False
        else:
            st_scene.eevee.taa_render_samples = 8
        st_scene.render.resolution_x = 1280
        st_scene.render.resolution_y = 640
        st_scene.render.image_settings.file_format = "PNG"
        sw = bpy.data.worlds.new("STUDIO_W")
        sw.use_nodes = True
        sbg = next(n for n in sw.node_tree.nodes if n.type == "BACKGROUND")
        sbg.inputs["Color"].default_value = (0.28, 0.30, 0.33, 1.0)
        sbg.inputs["Strength"].default_value = 1.2
        st_scene.world = sw
        spacing = 8.5
        start_x = -0.5 * spacing * (min(len(tpl_cols), 6) - 1)
        for idx_t, tc in enumerate(tpl_cols[:6]):
            eo = bpy.data.objects.new(f"ST_{tc.name}", None)
            eo.instance_type = "COLLECTION"
            eo.instance_collection = tc
            eo.location = (start_x + idx_t * spacing, 0.0, 0.0)
            st_scene.collection.objects.link(eo)
        scd = bpy.data.cameras.new("ST_CAM")
        sco = bpy.data.objects.new("ST_CAM", scd)
        st_scene.collection.objects.link(sco)
        sco.location = (0.0, -max(18.0, len(tpl_cols[:6]) * 4.8), 9.0)
        sco.rotation_euler = (Vector((0.0, 0.0, 1.6)) - sco.location).to_track_quat("-Z", "Y").to_euler()
        scd.lens = 35.0
        st_scene.camera = sco
        sun_d = bpy.data.lights.new("ST_SUN", type="SUN")
        sun_d.energy = 2.8
        sun_o = bpy.data.objects.new("ST_SUN", sun_d)
        sun_o.rotation_euler = (math.radians(52), 0.0, math.radians(-30))
        st_scene.collection.objects.link(sun_o)
        assets_p = out_dir / "contact_sheet_assets_3d.png"
        st_scene.render.filepath = str(assets_p)
        bpy.ops.render.render(write_still=True, scene=st_scene.name)
        assets_sheet_str = str(assets_p)

    meta_p = out_dir / "_worker_render_meta.json"
    meta_p.write_text(
        json.dumps(
            {
                "engine": args.engine,
                "ortho_bbox": ortho_bbox,
                "cenital_cfg": cen_info,
                "rendered": rendered,
                "diag_png": diag_png_str,
                "assets_sheet": assets_sheet_str,
                "templates_shown": [c.name for c in tpl_cols[:6]],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[PRECHECK_WORKER_OK] engine={args.engine} views={len(rendered)} diag={bool(diag_png_str)} assets={bool(assets_sheet_str)}", flush=True)
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="Gate 3.5: pre-check visual local EEVEE/Cycles CPU (0 CU).")
    ap.add_argument("--blend", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--res", default="1280x720")
    ap.add_argument("--eevee-samples", type=int, default=32)
    ap.add_argument("--diagnostic-overlay", action="store_true")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--blender", default="")
    ap.add_argument("--engine", default="BLENDER_EEVEE")
    ap.add_argument("--worker", action="store_true")
    return ap.parse_args(argv)


def main() -> int:
    args = parse_args(sys.argv)
    if args.worker:
        return _run_blender_worker(args)

    t0 = time.time()
    blend_p = Path(args.blend).resolve()
    spec_p = Path(args.spec).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    blender_bin = resolve_blender_bin(args.blender or None, version="3.6")
    if not blender_bin.is_file():
        print(f"[ERROR] No se encontro Blender 3.6 en: {blender_bin}", file=sys.stderr)
        return 1

    nspec = load_normalized_spec(spec_p)
    blocking: list[str] = []

    # 1) Contact sheet 2D de texturas nuevas
    tex2d_p = out_dir / "contact_sheet_textures_2d.png"
    tex2d_ok, tex2d_errs = _build_textures_2d_sheet(nspec, tex2d_p)
    if not tex2d_ok:
        blocking.extend(tex2d_errs)

    # 2) Cascada EEVEE -> CYCLES_CPU_FAST en un solo proceso Blender
    engine_used = "BLENDER_EEVEE"
    for attempt_eng in ("BLENDER_EEVEE", "CYCLES_CPU_FAST"):
        cmd = [
            str(blender_bin), "-b", "--factory-startup", str(blend_p),
            "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--worker",
            "--blend", str(blend_p),
            "--spec", str(spec_p),
            "--out-dir", str(out_dir),
            "--res", str(args.res),
            "--eevee-samples", str(args.eevee_samples),
            "--engine", attempt_eng,
        ]
        if args.diagnostic_overlay:
            cmd.append("--diagnostic-overlay")
        res = subprocess.run(cmd)
        if res.returncode == 0:
            engine_used = attempt_eng
            break
        if attempt_eng == "BLENDER_EEVEE" and res.returncode in CRASH_CODES:
            print(f"[PRECHECK] WARN EEVEE OpenGL crash (rc={res.returncode}); fallback automatico a CYCLES_CPU_FAST.", flush=True)
            continue
        blocking.append(f"Pre-check Blender fallo ({attempt_eng} rc={res.returncode}).")
        break

    # 3) Componer hojas y verificar PNGs
    worker_meta_p = out_dir / "_worker_render_meta.json"
    rendered_views: list[dict[str, Any]] = []
    png_checks: dict[str, Any] = {}
    artifacts: list[str] = [str(tex2d_p)]
    if worker_meta_p.is_file():
        wm = json.loads(worker_meta_p.read_text(encoding="utf-8"))
        rendered_views = wm.get("rendered") or []
        sheet_items = [(rv["id"], Path(rv["path"])) for rv in rendered_views]
        sheet_p = out_dir / "precheck_contact_sheet_eevee.png"
        _compose_eevee_sheet(sheet_items, sheet_p)
        artifacts.append(str(sheet_p))
        for rv in rendered_views:
            vp = verify_rendered_png(rv["path"])
            png_checks[rv["id"]] = vp
            if not vp["ok"]:
                blocking.append(f"PNG_FAIL {rv['id']}: {vp['errors']}")
        if wm.get("cenital_cfg"):
            cen_id = wm["cenital_cfg"]["id"]
            cen_png = out_dir / f"precheck_{cen_id}.png"
            ab_p = out_dir / "ab_cenital_vs_ortho_local.png"
            _build_ab_cenital(cen_png, wm.get("ortho_bbox"), wm.get("cenital_cfg"), ab_p)
            if ab_p.is_file():
                artifacts.append(str(ab_p))
        if wm.get("diag_png"):
            artifacts.append(str(wm["diag_png"]))
        if wm.get("assets_sheet"):
            artifacts.append(str(wm["assets_sheet"]))

    # 4) Embeber Gate 3B (`auditar_calidad_recinto.py`)
    g3b_p = out_dir / "gate3b_calidad_recinto.json"
    g3b_script = REPO_ROOT / "scripts" / "realismo" / "auditar_calidad_recinto.py"
    g3b_cmd = [
        str(blender_bin), "-b", "--factory-startup", str(blend_p),
        "--python-exit-code", "1",
        "--python", str(g3b_script),
        "--", "--spec", str(spec_p), "--out-json", str(g3b_p),
    ]
    subprocess.run(g3b_cmd)
    g3b_rep = json.loads(g3b_p.read_text(encoding="utf-8")) if g3b_p.is_file() else {"verdict": "FAIL"}
    if g3b_rep.get("verdict") != "PASS":
        blocking.append(f"Gate 3B FAIL: {g3b_rep.get('guards')}")

    elapsed_s = round(time.time() - t0, 2)
    verdict = "PASS" if not blocking else "BLOCKED"
    report = {
        "gate": "GATE_3_5_PRECHECK_LOCAL",
        "recinto_id": nspec["recinto_id"],
        "blend": str(blend_p),
        "blend_sha256": _sha256_file(blend_p),
        "engine_used": engine_used,
        "elapsed_s": elapsed_s,
        "verdict": verdict,
        "blocking_reasons": blocking,
        "png_checks": png_checks,
        "gate3b": g3b_rep,
        "artifacts": artifacts,
    }
    rep_p = out_dir / "precheck_local_report.json"
    rep_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[PRECHECK_LOCAL] verdict={verdict} engine={engine_used} elapsed={elapsed_s}s blocking={len(blocking)} -> {rep_p.name}", flush=True)
    if args.strict and verdict != "PASS":
        for b in blocking:
            print(f"  [BLOCK] {b}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
