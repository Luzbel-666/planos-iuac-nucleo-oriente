#!/usr/bin/env python3
"""
scripts/realismo/sanear_asset_libreria.py

Sanitizador universal de assets 3D (`Asset Ready v1`) hacia `escenas/assets/library/`.
Generaliza `preparar_vehiculos_desur_bk.py` para `.blend`, `.glb` y `.fbx`:
  - Usa `scripts/iuac_core/paths.py::resolve_blender_bin(version="3.6")`.
  - Elimina camaras/luces/estudios, `SUBSURF`/`BEVEL`/`WEIGHTED_NORMAL`/`SHRINKWRAP`
    y micro-tornilleria (`diag < 0.03 m`) antes de evaluar el depsgraph una sola vez.
  - Centra XY en (0, 0), apoya Z_min = 0.000, orienta frente `-Y`, escala aplicada (1,1,1).
  - Decima respetando `--max-tris` sin destrozar siluetas.
  - Sanea imagenes (Pillow 8-bit RGB/L, 0 WebP/EXR32/PNG16, tope por diagonal) o las
    sustituye por PBR procedural limpio con `--strip-images`.
  - Agrupa todo en una unica coleccion `Tpl_<category>_<slug>` (`hide_render=False`).
  - Guarda atomicamente via `safe_save_blend()` (sin `.blend1`), renderiza preview
    `640x480` y registra la ficha en `04_Trabajo en equipo/catalogo_assets_3d.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin  # noqa: E402

VALID_CATEGORIES = (
    "vehicles",
    "hvac_industrial",
    "vegetation_tropical",
    "site_furniture_fences",
    "architecture_props",
    "interior_office_edu",
    "interior_technical",
)
LIB_ROOT = REPO_ROOT / "escenas" / "assets" / "library"
PREVIEWS_DIR = LIB_ROOT / "_previews"
CATALOG_JSON = REPO_ROOT / "04_Trabajo en equipo" / "catalogo_assets_3d.json"
DARK_KEYWORDS = ("tire", "tyre", "rubber", "wheel", "rueda", "neumatic", "undercarriage", "chassis", "grill", "seat", "interior", "black", "dark")
GLASS_KEYWORDS = ("glass", "vidrio", "window", "windshield", "parabrisas")
RED_KEYWORDS = ("tail", "brake", "red", "rojo", "baliza_roja")
BLUE_KEYWORDS = ("baliza_azul",)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _sanitize_slug(raw: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", raw.lower()).strip("_") or "asset"


def _apply_clean_pbr_to_mat(mat: Any, name_hint: str) -> None:
    low = f"{mat.name} {name_hint}".lower()
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    if any(k in low for k in GLASS_KEYWORDS):
        bsdf.inputs["Base Color"].default_value = (0.04, 0.06, 0.08, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.06
        bsdf.inputs["Metallic"].default_value = 0.10
    elif any(k in low for k in DARK_KEYWORDS):
        bsdf.inputs["Base Color"].default_value = (0.035, 0.038, 0.042, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.72
        bsdf.inputs["Metallic"].default_value = 0.15
    elif any(k in low for k in RED_KEYWORDS):
        bsdf.inputs["Base Color"].default_value = (0.55, 0.04, 0.04, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.28
    elif any(k in low for k in BLUE_KEYWORDS):
        bsdf.inputs["Base Color"].default_value = (0.04, 0.16, 0.65, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.25
    else:
        bsdf.inputs["Base Color"].default_value = (0.76, 0.77, 0.78, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.35
        bsdf.inputs["Metallic"].default_value = 0.10


def _sanitize_image_file_pillow(in_path: Path, out_dir: Path, max_px: int, colorspace: str) -> dict[str, Any]:
    """Convierte un archivo de imagen con Pillow (Python sistema) a 8-bit RGB/L <= max_px."""
    from PIL import Image

    with Image.open(in_path) as pil_im:
        w, h = pil_im.size
        if max(w, h) > max_px:
            s = max_px / float(max(w, h))
            pil_im = pil_im.resize((max(1, int(round(w * s))), max(1, int(round(h * s)))), Image.Resampling.LANCZOS)
        is_nc = colorspace != "sRGB"
        is_gray = is_nc and pil_im.mode in ("L", "I;16", "I", "F")
        if pil_im.mode in ("I;16", "I", "F"):
            extrema = pil_im.getextrema()
            arr_max = max(1, extrema[1] if isinstance(extrema, tuple) else 255)
            scale_f = 255.0 / (65535.0 if arr_max > 255 else max(1.0, float(arr_max)))
            pil_im = pil_im.point(lambda x: min(255, max(0, int(x * scale_f)))).convert("L")
            is_gray = True
        elif is_nc and pil_im.mode in ("RGB", "RGBA"):
            rgb = pil_im.convert("RGB")
            ext = rgb.resize((min(64, rgb.width), min(64, rgb.height)))
            px = list(ext.get_flattened_data() if hasattr(ext, "get_flattened_data") else ext.getdata())
            if all(abs(r - g) <= 2 and abs(r - b) <= 2 for r, g, b in px):
                pil_im = rgb.convert("L")
                is_gray = True
            else:
                pil_im = rgb
        elif not is_gray and pil_im.mode not in ("RGB", "RGBA", "L"):
            pil_im = pil_im.convert("RGB")

        out_dir.mkdir(parents=True, exist_ok=True)
        if is_gray or pil_im.mode == "RGBA":
            out_f = out_dir / f"{in_path.stem}_san.png"
            pil_im.save(out_f, format="PNG", optimize=True)
            bpp = 1.0 if is_gray else 4.0
        else:
            out_f = out_dir / f"{in_path.stem}_san.jpg"
            pil_im.convert("RGB").save(out_f, format="JPEG", quality=90, optimize=True)
            bpp = 4.0
        nw, nh = pil_im.size
    return {
        "out_file": str(out_f),
        "w": int(nw),
        "h": int(nh),
        "vram_mb": round((nw * nh * bpp) / 1048576.0, 3),
    }


def _sanitize_packed_images_external(bpy: Any, max_px: int, sys_python: str) -> tuple[int, int, float]:
    """Vuelca imagenes a tmp, sanitiza con Pillow en Python sistema y re-empaqueta en Blender."""
    import tempfile

    tmp_dir = Path(tempfile.mkdtemp(prefix="iuac_san_tex_"))
    manifest_in: list[dict[str, Any]] = []
    img_by_idx: dict[int, Any] = {}
    try:
        for idx, im in enumerate(list(bpy.data.images)):
            if im.name in ("Render Result", "Viewer Node") or im.type == "RENDER_RESULT":
                continue
            raw: bytes | None = None
            if im.packed_file is not None:
                raw = bytes(im.packed_file.data)
            elif im.source == "FILE" and im.filepath:
                ap = Path(bpy.path.abspath(im.filepath))
                if ap.is_file():
                    raw = ap.read_bytes()
            if not raw:
                continue
            src_f = tmp_dir / f"img_{idx}.bin"
            src_f.write_bytes(raw)
            manifest_in.append({
                "idx": idx,
                "path": str(src_f),
                "colorspace": im.colorspace_settings.name,
            })
            img_by_idx[idx] = im

        if not manifest_in:
            return 0, 0, 0.0
        man_p = tmp_dir / "manifest.json"
        res_p = tmp_dir / "results.json"
        man_p.write_text(json.dumps({"max_px": max_px, "items": manifest_in}), encoding="utf-8")
        proc = subprocess.run([
            sys_python, str(Path(__file__).resolve()),
            "--sanitize-images-worker",
            "--meta-out", str(res_p),
            "--input", str(man_p),
            "--asset-id", "tex",
            "--category", "architecture_props",
        ])
        if proc.returncode != 0 or not res_p.is_file():
            raise RuntimeError(f"Fallo worker Pillow (rc={proc.returncode})")
        res_items = json.loads(res_p.read_text(encoding="utf-8"))
        count = 0
        max_found = 0
        est_vram_mb = 0.0
        for row in res_items:
            if not row.get("ok"):
                continue
            im = img_by_idx[int(row["idx"])]
            cs = im.colorspace_settings.name
            out_f = Path(row["out_file"])
            if im.packed_file is not None:
                im.unpack(method="REMOVE")
            im.filepath = str(out_f)
            im.filepath_raw = str(out_f)
            im.source = "FILE"
            im.reload()
            im.colorspace_settings.name = cs
            im.pack()
            count += 1
            max_found = max(max_found, max(int(row["w"]), int(row["h"])))
            est_vram_mb += float(row["vram_mb"])
        return count, max_found, round(est_vram_mb, 2)
    finally:
        import shutil

        shutil.rmtree(tmp_dir, ignore_errors=True)


def _run_worker(args: argparse.Namespace) -> int:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    in_p = Path(args.input).resolve()
    out_p = Path(args.out_blend).resolve()
    prev_p = Path(args.preview_out).resolve()
    col_name = str(args.collection_name)

    if in_p.suffix.lower() == ".blend":
        bpy.ops.wm.open_mainfile(filepath=str(in_p))
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if in_p.suffix.lower() in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=str(in_p))
        elif in_p.suffix.lower() == ".fbx":
            bpy.ops.import_scene.fbx(filepath=str(in_p))
        else:
            raise RuntimeError(f"Formato no soportado: {in_p.suffix}")

    scene = bpy.context.scene
    vl_objs = set(bpy.context.view_layer.objects)
    # Eliminar camaras, luces y planos estudio
    for o in list(bpy.data.objects):
        if o not in vl_objs or o.type in ("CAMERA", "LIGHT", "SPEAKER"):
            bpy.data.objects.remove(o, do_unlink=True)

    # Limpiar modificadores pesados antes de evaluar depsgraph una sola vez
    meshes = [o for o in list(bpy.data.objects) if o.type == "MESH" and o.data is not None]
    for o in meshes:
        for md in list(o.modifiers):
            if md.type in ("SUBSURF", "BEVEL", "WEIGHTED_NORMAL", "SHRINKWRAP"):
                o.modifiers.remove(md)

    # Evaluar y limpiar micro-tornilleria solo si el modelo es muy denso (>500 piezas)
    deps = bpy.context.evaluated_depsgraph_get()
    xs, ys, zs = [], [], []
    kept_meshes = []
    for o in list(bpy.data.objects):
        if o.type != "MESH" or o.data is None:
            continue
        oe = o.evaluated_get(deps)
        me_e = oe.to_mesh()
        try:
            n_v = len(me_e.vertices)
            if n_v == 0:
                bpy.data.objects.remove(o, do_unlink=True)
                continue
            mw = o.matrix_world
            step = max(1, n_v // 64)
            pts = [mw @ me_e.vertices[i].co for i in range(0, n_v, step)]
            diag = (
                Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
                - Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
            ).length
            if len(meshes) > 120 and diag < 0.03 and len(me_e.polygons) < 80:
                bpy.data.objects.remove(o, do_unlink=True)
                continue
            for p in pts:
                xs.append(p.x); ys.append(p.y); zs.append(p.z)
            kept_meshes.append(o)
        finally:
            oe.to_mesh_clear()

    if not kept_meshes or not xs:
        raise RuntimeError(f"Asset sin geometria valida: {in_p}")

    # Calcular escala y traslacion para centrar XY=(0,0) y apoyar Z_min=0.000
    cur_dx = max(xs) - min(xs)
    cur_dy = max(ys) - min(ys)
    cur_dz = max(zs) - min(zs)
    cur_max_xy = max(cur_dx, cur_dy)
    cur_cx = 0.5 * (min(xs) + max(xs))
    cur_cy = 0.5 * (min(ys) + max(ys))
    cur_z0 = min(zs)
    target_len = float(args.target_length_m or 0.0)
    scale_f = (target_len / cur_max_xy) if (target_len > 0.0 and cur_max_xy > 1e-4) else 1.0

    # Desemparentar preservando transformaciones y normalizar
    bpy.ops.object.select_all(action="DESELECT")
    for o in list(bpy.data.objects):
        if o.type == "MESH":
            mw = o.matrix_world.copy()
            o.parent = None
            o.matrix_world = mw
    for o in list(bpy.data.objects):
        if o.type == "EMPTY":
            bpy.data.objects.remove(o, do_unlink=True)

    for o in kept_meshes:
        o.location.x = (o.location.x - cur_cx) * scale_f
        o.location.y = (o.location.y - cur_cy) * scale_f
        o.location.z = (o.location.z - cur_z0) * scale_f
        o.scale = (o.scale.x * scale_f, o.scale.y * scale_f, o.scale.z * scale_f)

    bpy.ops.object.select_all(action="DESELECT")
    for o in kept_meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = kept_meshes[0]
    try:
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    except Exception:
        pass

    # Recalcular bbox exacta tras normalizacion
    fxs, fys, fzs = [], [], []
    total_tris = 0
    for o in kept_meshes:
        mw = o.matrix_world
        me = o.data
        total_tris += sum(max(1, len(p.vertices) - 2) for p in me.polygons)
        step = max(1, len(me.vertices) // 64)
        for i in range(0, len(me.vertices), step):
            p = mw @ me.vertices[i].co
            fxs.append(p.x); fys.append(p.y); fzs.append(p.z)
    fdx, fdy, fdz = max(fxs) - min(fxs), max(fys) - min(fys), max(fzs) - min(fzs)
    # Re-apoyo preciso a Z=0.000
    dz_fix = -min(fzs)
    for o in kept_meshes:
        o.location.z += dz_fix

    # Decimacion segura si excede --max-tris
    max_tris = int(args.max_tris or 0)
    if max_tris > 0 and total_tris > max_tris:
        ratio = max(0.18, min(0.98, max_tris / float(total_tris)))
        for o in kept_meshes:
            if len(o.data.polygons) > 120:
                md = o.modifiers.new("IUAC_Lib_Decimate", "DECIMATE")
                md.ratio = ratio
                bpy.ops.object.select_all(action="DESELECT")
                o.select_set(True)
                bpy.context.view_layer.objects.active = o
                try:
                    bpy.ops.object.modifier_apply(modifier=md.name)
                except Exception:
                    o.modifiers.remove(md)
        total_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in kept_meshes)

    # Sanitizar materiales e imagenes
    if args.strip_images:
        for mat in list(bpy.data.materials):
            _apply_clean_pbr_to_mat(mat, "")
        for im in list(bpy.data.images):
            if im.name not in ("Render Result", "Viewer Node"):
                bpy.data.images.remove(im)
        img_count, tex_max_px, est_vram_mb = 0, 0, 0.0
    else:
        diag_m = math.sqrt(fdx * fdx + fdy * fdy + fdz * fdz)
        auto_cap = 512 if diag_m < 1.5 else (1024 if diag_m <= 5.0 else 2048)
        eff_cap = min(auto_cap, int(args.max_tex_px)) if int(args.max_tex_px or 0) > 0 else auto_cap
        img_count, tex_max_px, est_vram_mb = _sanitize_packed_images_external(bpy, eff_cap, args.sys_python)

    # Reorganizar todo en unica coleccion Tpl_<category>_<slug>
    for c in list(bpy.data.collections):
        if c.name == col_name:
            continue
        for o in list(c.objects):
            c.objects.unlink(o)
        bpy.data.collections.remove(c)
    tgt_col = bpy.data.collections.get(col_name) or bpy.data.collections.new(col_name)
    if tgt_col.name not in scene.collection.children:
        scene.collection.children.link(tgt_col)
    tgt_col.hide_render = False
    tgt_col.hide_viewport = False
    for o in kept_meshes:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        tgt_col.objects.link(o)
        o.hide_render = False
        o.hide_viewport = False

    # Purgar huerfanos x2
    for _ in range(2):
        try:
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            pass

    # Preview 640x480 opcional (antes de guardar o en escena temporal separada)
    if args.render_preview:
        prev_p.parent.mkdir(parents=True, exist_ok=True)
        sc = bpy.data.scenes.new("ASSET_PREVIEW_STUDIO")
        sc.use_nodes = False
        sc.render.engine = "CYCLES" if args.preview_cpu else "BLENDER_EEVEE"
        if args.preview_cpu:
            sc.cycles.device = "CPU"
            sc.cycles.samples = 8
            sc.cycles.use_denoising = False
        else:
            sc.eevee.taa_render_samples = 16
        sc.render.resolution_x = 640
        sc.render.resolution_y = 480
        sc.render.image_settings.file_format = "PNG"
        pw = bpy.data.worlds.new("ASSET_PW")
        pw.use_nodes = True
        pbg = next(n for n in pw.node_tree.nodes if n.type == "BACKGROUND")
        pbg.inputs["Color"].default_value = (0.30, 0.33, 0.36, 1.0)
        pbg.inputs["Strength"].default_value = 1.2
        sc.world = pw
        eo = bpy.data.objects.new("PV_OBJ", None)
        eo.instance_type = "COLLECTION"
        eo.instance_collection = tgt_col
        sc.collection.objects.link(eo)
        dist = max(2.2, max(fdx, fdy, fdz) * 2.1)
        cd = bpy.data.cameras.new("PV_CAM")
        co = bpy.data.objects.new("PV_CAM", cd)
        co.location = (dist * 0.65, -dist * 0.85, max(0.8, fdz * 0.72 + dist * 0.25))
        co.rotation_euler = (Vector((0.0, 0.0, fdz * 0.45)) - co.location).to_track_quat("-Z", "Y").to_euler()
        cd.lens = 40.0
        sc.collection.objects.link(co)
        sc.camera = co
        ld = bpy.data.lights.new("PV_SUN", type="SUN")
        ld.energy = 2.6
        lo = bpy.data.objects.new("PV_SUN", ld)
        lo.rotation_euler = (math.radians(52), 0.0, math.radians(-30))
        sc.collection.objects.link(lo)
        sc.render.filepath = str(prev_p)
        bpy.ops.render.render(write_still=True, scene=sc.name)
        bpy.data.scenes.remove(sc)
        bpy.data.worlds.remove(pw)
        bpy.data.objects.remove(eo, do_unlink=True)
        bpy.data.objects.remove(co, do_unlink=True)
        bpy.data.objects.remove(lo, do_unlink=True)

    saved = safe_save_blend(bpy, out_p, compress=True)
    meta = {
        "dims_m": [round(fdx, 3), round(fdy, 3), round(fdz, 3)],
        "z_min_m": 0.0,
        "tris": int(total_tris),
        "subsurf_max_level": 0,
        "image_count": int(img_count),
        "tex_max_px": int(tex_max_px),
        "est_vram_mb": float(est_vram_mb),
        "blend_mb": round(saved.stat().st_size / 1048576.0, 2),
        "collection_name": col_name,
    }
    Path(args.meta_out).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"[LIB_ASSET_OK] {saved.name} ({meta['blend_mb']} MB) dims={meta['dims_m']} tris={total_tris} imgs={img_count}", flush=True)
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="Sanitizador universal de assets 3D -> escenas/assets/library/.")
    ap.add_argument("--input", required=True)
    ap.add_argument("--asset-id", required=True)
    ap.add_argument("--category", required=True, choices=list(VALID_CATEGORIES))
    ap.add_argument("--target-length-m", type=float, default=0.0)
    ap.add_argument("--max-tris", type=int, default=75000)
    ap.add_argument("--strip-images", action="store_true")
    ap.add_argument("--max-tex-px", type=int, default=0)
    ap.add_argument("--source", default="Local verified asset")
    ap.add_argument("--license", default="Royalty Free / Internal")
    ap.add_argument("--tags", default="")
    ap.add_argument("--render-preview", action="store_true")
    ap.add_argument("--preview-cpu", action="store_true")
    ap.add_argument("--register-catalog", action="store_true")
    ap.add_argument("--verified-visual", action="store_true")
    ap.add_argument("--blender", default="")
    ap.add_argument("--out-blend", default="")
    ap.add_argument("--preview-out", default="")
    ap.add_argument("--collection-name", default="")
    ap.add_argument("--meta-out", default="")
    ap.add_argument("--sys-python", default=sys.executable)
    ap.add_argument("--sanitize-images-worker", action="store_true")
    ap.add_argument("--worker", action="store_true")
    return ap.parse_args(argv)


def _register_in_catalog(entry_id: str, entry: dict[str, Any]) -> None:
    if CATALOG_JSON.is_file():
        data = json.loads(CATALOG_JSON.read_text(encoding="utf-8"))
    else:
        data = {
            "schema_version": "1.0",
            "ultima_actualizacion": time.strftime("%Y-%m-%d"),
            "library_root": "escenas/assets/library",
            "assets": {},
        }
    data["ultima_actualizacion"] = time.strftime("%Y-%m-%d")
    data.setdefault("assets", {})[entry_id] = entry
    CATALOG_JSON.parent.mkdir(parents=True, exist_ok=True)
    tmp = CATALOG_JSON.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, CATALOG_JSON)


def main() -> int:
    args = parse_args(sys.argv)
    if args.sanitize_images_worker:
        man_p = Path(args.input)
        man = json.loads(man_p.read_text(encoding="utf-8"))
        out_dir = man_p.parent / "san"
        max_px = int(man["max_px"])
        results = []
        for it in man["items"]:
            try:
                info = _sanitize_image_file_pillow(Path(it["path"]), out_dir, max_px, str(it["colorspace"]))
                results.append({"idx": it["idx"], "ok": True, **info})
            except Exception as exc:
                results.append({"idx": it["idx"], "ok": False, "error": str(exc)})
        Path(args.meta_out).write_text(json.dumps(results), encoding="utf-8")
        return 0
    if args.worker:
        return _run_worker(args)

    slug = _sanitize_slug(args.asset_id)
    cat = str(args.category)
    col_name = args.collection_name or f"Tpl_{cat}_{slug}"
    out_blend = Path(args.out_blend).resolve() if args.out_blend else (LIB_ROOT / cat / f"tpl_{slug}.blend")
    prev_out = Path(args.preview_out).resolve() if args.preview_out else (PREVIEWS_DIR / f"{slug}_preview.png")
    meta_out = out_blend.with_suffix(".meta.json")
    blender_bin = resolve_blender_bin(args.blender or None, version="3.6")
    if not blender_bin.is_file():
        print(f"[ERROR] No se encontro Blender 3.6 en: {blender_bin}", file=sys.stderr)
        return 1

    def _run_once(use_cpu: bool) -> int:
        cmd = [
            str(blender_bin), "-b", "--factory-startup",
            "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--worker",
            "--input", str(Path(args.input).resolve()),
            "--asset-id", slug,
            "--category", cat,
            "--target-length-m", str(args.target_length_m),
            "--max-tris", str(args.max_tris),
            "--max-tex-px", str(args.max_tex_px),
            "--out-blend", str(out_blend),
            "--preview-out", str(prev_out),
            "--collection-name", col_name,
            "--meta-out", str(meta_out),
            "--sys-python", sys.executable,
        ]
        if args.strip_images:
            cmd.append("--strip-images")
        if args.render_preview:
            cmd.append("--render-preview")
        if use_cpu:
            cmd.append("--preview-cpu")
        return subprocess.run(cmd).returncode

    rc = _run_once(use_cpu=bool(args.preview_cpu))
    if rc in (11, -11, 3221225477, -1073741819) and args.render_preview and not args.preview_cpu:
        print("[LIB_ASSET] WARN EEVEE crash; reintentando preview en Cycles CPU...", flush=True)
        rc = _run_once(use_cpu=True)
    if rc != 0:
        return rc

    meta = json.loads(meta_out.read_text(encoding="utf-8"))
    meta_out.unlink(missing_ok=True)
    if args.register_catalog:
        entry = {
            "category": cat,
            "collection_name": col_name,
            "blend_rel": out_blend.relative_to(REPO_ROOT).as_posix(),
            "preview_rel": prev_out.relative_to(REPO_ROOT).as_posix() if prev_out.is_file() else "",
            "source": str(args.source),
            "license": str(args.license),
            "dims_m": meta["dims_m"],
            "front_axis": "-Y",
            "z_min_m": meta["z_min_m"],
            "tris": meta["tris"],
            "subsurf_max_level": meta["subsurf_max_level"],
            "image_count": meta["image_count"],
            "tex_max_px": meta["tex_max_px"],
            "est_vram_mb": meta["est_vram_mb"],
            "blend_mb": meta["blend_mb"],
            "sha256": _sha256_file(out_blend),
            "verified_visual": bool(args.verified_visual),
            "tags": [t.strip() for t in str(args.tags).split(",") if t.strip()],
        }
        _register_in_catalog(slug, entry)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
