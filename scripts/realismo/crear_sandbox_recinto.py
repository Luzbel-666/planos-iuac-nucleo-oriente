#!/usr/bin/env python3
"""
scripts/realismo/crear_sandbox_recinto.py

Extrae un sandbox modular ligero (15-65 MB) alrededor de un recinto objetivo desde
el maestro Blender 3.6.23 LTS vigente, preservando:
  - Iluminacion real (`Sol_SVBC_Barcelona`, `scene.world`) y camaras QA del spec.
  - Contexto colindante de solo lectura (`iuac_sandbox_ctx = True`): ortofotos z18/z19,
    vialidad/rampas/vehiculos `M3_Vehiculo_Via_*` que intersectan el AABB expandido,
    edificios/arboles/props vecinos y objetos legacy listados en `legacy_cleanup`.
  - Coleccion actual del recinto (si ya existe, para pilotos/re-edicion).
  - Plantillas `_Tpl_*` / `Tpl_*` solicitadas (manteniendo las de `Empty.instance_collection`
    sin vincular a `SEC_09` y con `hide_render=False`).
  - Materiales PBR reutilizados (`use_fake_user = True`).
  - Imagenes enlazadas por ruta relativa POSIX a `tex_base_shared/` (por `sha256[:16]`).

Uso:
  python scripts/realismo/crear_sandbox_recinto.py \\
    --master escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend \\
    --spec "04_Trabajo en equipo/spec_desur_plc_czgnb52.json" \\
    --bbox-pad-m 65.0 \\
    --shared-tex-dir escenas/trabajo/00_realismo/render_pkg_t4/tex_base_shared \\
    --out-blend escenas/trabajo/01_sandboxes/sandbox_desur_plc.blend \\
    --report-json escenas/trabajo/01_sandboxes/sandbox_desur_plc_manifest.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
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

from iuac_core.mesh_ops import DEFAULT_PROTECTED_BLENDS, safe_save_blend  # noqa: E402
from iuac_core.paths import resolve_blender_bin  # noqa: E402
from iuac_core.sector_spec import load_normalized_spec, poly_bbox_xy  # noqa: E402

ROAD_KEEP_PREFIXES: tuple[str, ...] = (
    "M3_Av_",
    "B1_",
    "Vialidad_",
    "Asfalto_",
    "M3_Vehiculo_Via_",
    "ESE_Via_",
)
ALWAYS_KEEP_NAMES: tuple[str, ...] = (
    "Sol_SVBC_Barcelona",
    "M4_Terreno_Ortofoto_IUAC_z18",
    "M4_Terreno_Ortofoto_IUAC_z19",
)


def _md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _magic_ext(head: bytes, fallback_name: str) -> str:
    if head.startswith(b"\x89PNG"):
        return ".png"
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith(b"v/1\x01"):
        return ".exr"
    if head.startswith(b"#?RADIANCE") or head.startswith(b"#?RGBE"):
        return ".hdr"
    if head.startswith(b"II*\x00") or head.startswith(b"MM\x00*"):
        return ".tif"
    m = re.search(r"\.(png|jpe?g|exr|hdr|tiff?|bmp|tga)$", fallback_name, re.I)
    return f".{m.group(1).lower()}" if m else ".png"


def _sanitize_stem(name: str) -> str:
    stem = re.sub(r"\.(png|jpe?g|webp|tiff?|bmp|tga|exr|hdr)(\.\d+)?$", "", name, flags=re.I)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._")
    return stem[:64] or "tex"


def _bbox_intersects_xy(obj: Any, x0: float, x1: float, y0: float, y1: float) -> bool:
    from mathutils import Vector  # type: ignore

    try:
        corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        ox0 = min(p.x for p in corners)
        ox1 = max(p.x for p in corners)
        oy0 = min(p.y for p in corners)
        oy1 = max(p.y for p in corners)
        # Ignorar nubes de puntos globales de 50 km que distorsionan el sandbox
        if (ox1 - ox0) > 1200.0 or (oy1 - oy0) > 1200.0:
            return False
        return not (ox1 < x0 or ox0 > x1 or oy1 < y0 or oy0 > y1)
    except Exception:
        loc = obj.matrix_world.translation
        return (x0 <= loc.x <= x1) and (y0 <= loc.y <= y1)


def _expand_templates_from_seeds(bpy: Any, seed_objs: set[Any], seed_cols: set[Any]) -> tuple[set[Any], set[Any]]:
    reach_objs = set(seed_objs)
    tpl_cols = set(seed_cols)
    seen_objs: set[Any] = set()
    seen_cols: set[Any] = set()
    seen_ng: set[Any] = set()

    def _scan_ng(nt: Any) -> None:
        if nt is None or nt in seen_ng:
            return
        seen_ng.add(nt)
        for nd in nt.nodes:
            for attr in ("object", "collection"):
                ref = getattr(nd, attr, None)
                if isinstance(ref, bpy.types.Object):
                    reach_objs.add(ref)
                elif isinstance(ref, bpy.types.Collection):
                    tpl_cols.add(ref)
            for inp in nd.inputs:
                dv = getattr(inp, "default_value", None)
                if isinstance(dv, bpy.types.Object):
                    reach_objs.add(dv)
                elif isinstance(dv, bpy.types.Collection):
                    tpl_cols.add(dv)
            if nd.type == "GROUP" and getattr(nd, "node_tree", None) is not None:
                _scan_ng(nd.node_tree)

    changed = True
    while changed:
        changed = False
        for c in list(tpl_cols):
            if c in seen_cols:
                continue
            seen_cols.add(c)
            changed = True
            for ch in c.children:
                tpl_cols.add(ch)
            for o in c.objects:
                reach_objs.add(o)
        for o in list(reach_objs):
            if o in seen_objs:
                continue
            seen_objs.add(o)
            changed = True
            if o.parent is not None:
                reach_objs.add(o.parent)
            if o.type == "EMPTY" and getattr(o, "instance_collection", None) is not None:
                tpl_cols.add(o.instance_collection)
            for mod in o.modifiers:
                if mod.type == "NODES":
                    for k in mod.keys():
                        val = mod[k]
                        if isinstance(val, bpy.types.Object):
                            reach_objs.add(val)
                        elif isinstance(val, bpy.types.Collection):
                            tpl_cols.add(val)
                    _scan_ng(getattr(mod, "node_group", None))
    return reach_objs, tpl_cols


def _remap_images_to_shared(bpy: Any, out_blend: Path, shared_tex_dir: Path) -> dict[str, int]:
    shared_tex_dir.mkdir(parents=True, exist_ok=True)
    idx_path = shared_tex_dir / "index_tex_base_shared.json"
    idx_data: dict[str, Any] = {}
    if idx_path.is_file():
        try:
            idx_data = json.loads(idx_path.read_text(encoding="utf-8"))
        except Exception:
            idx_data = {}

    entries: dict[str, Any] = dict(idx_data.get("entries") or {})
    rel_prefix = os.path.relpath(shared_tex_dir.resolve(), out_blend.parent.resolve()).replace("\\", "/")
    reused = 0
    added = 0
    for im in bpy.data.images:
        if im.name in ("Render Result", "Viewer Node") or im.type == "RENDER_RESULT":
            continue
        raw: bytes | None = None
        if im.packed_file is not None:
            raw = bytes(im.packed_file.data)
        elif im.source == "FILE":
            ap = Path(bpy.path.abspath(im.filepath))
            if ap.is_file():
                raw = ap.read_bytes()
        if not raw:
            continue
        orig_cs = im.colorspace_settings.name
        sha16 = hashlib.sha256(raw).hexdigest()[:16]
        rel_name = ""
        ent = entries.get(sha16)
        if isinstance(ent, dict) and ent.get("filename"):
            cand = shared_tex_dir / ent["filename"]
            if cand.is_file() and cand.stat().st_size == len(raw):
                rel_name = ent["filename"]
        if not rel_name:
            matches = [m for m in shared_tex_dir.glob(f"{sha16}_*") if m.is_file() and m.stat().st_size == len(raw)]
            if matches:
                rel_name = matches[0].name
        if rel_name:
            reused += 1
        else:
            ext = _magic_ext(raw[:32], im.filepath or im.name)
            stem = _sanitize_stem(im.name or im.filepath)
            rel_name = f"{sha16}_{stem}{ext}"
            dst_p = shared_tex_dir / rel_name
            tmp_p = dst_p.with_name(f"{dst_p.name}.tmp")
            tmp_p.write_bytes(raw)
            os.replace(tmp_p, dst_p)
            added += 1
        if im.packed_file is not None:
            im.unpack(method="REMOVE")
        im.source = "FILE"
        posix_rel = f"//{rel_prefix}/{rel_name}" if rel_prefix and rel_prefix != "." else f"//{rel_name}"
        im.filepath = posix_rel
        im.filepath_raw = posix_rel
        im.colorspace_settings.name = orig_cs
    return {"reused": reused, "added": added}


def _run_worker(args: argparse.Namespace) -> int:
    import bpy  # type: ignore

    t0 = time.time()
    master_p = Path(args.master).resolve()
    out_blend = Path(args.out_blend).resolve()
    rep_p = Path(args.report_json).resolve()
    if out_blend.name in DEFAULT_PROTECTED_BLENDS or out_blend == master_p:
        raise PermissionError(f"Seguridad: destino de sandbox inválido {out_blend}")
    if (bpy.app.version[0], bpy.app.version[1]) != (3, 6):
        raise RuntimeError(f"Se requiere Blender 3.6.x LTS para crear sandboxes, detectado {bpy.app.version_string}")

    nspec = load_normalized_spec(Path(args.spec).resolve())
    poly = nspec["poligono_enu_m"]
    if len(poly) < 3:
        raise RuntimeError("Spec sin poligono_enu_m / bbox_enu_m válido.")
    x0, x1, y0, y1 = poly_bbox_xy(poly, pad_m=float(args.bbox_pad_m))

    bpy.ops.wm.open_mainfile(filepath=str(master_p))
    scene = bpy.context.scene

    # Guardar lista de objetos del recinto (si ya existe en el maestro)
    col_name = nspec["collection_name"]
    target_col = bpy.data.collections.get(col_name)
    target_col_objs: set[Any] = set(target_col.all_objects) if target_col is not None else set()

    # Nombres de objetos legacy
    legacy_names: set[str] = set(nspec["legacy_cleanup"]["remove"]) | set(nspec["legacy_cleanup"]["hide"])
    for it in nspec["legacy_cleanup"]["relocate"]:
        legacy_names.add(str(it["nombre"]))

    # Semillas obligatorias
    seed_objs: set[Any] = set(target_col_objs)
    ctx_objs: set[Any] = set()

    for nm in ALWAYS_KEEP_NAMES:
        o = bpy.data.objects.get(nm)
        if o is not None:
            seed_objs.add(o)
            if nm != "Sol_SVBC_Barcelona":
                ctx_objs.add(o)

    for nm in legacy_names:
        o = bpy.data.objects.get(nm)
        if o is not None:
            seed_objs.add(o)
            ctx_objs.add(o)

    cam_names_keep = {c["id"] for c in nspec["camaras_qa"]} | {"C2_v7_2", "CAM_C2_v7_2"}
    for o in bpy.data.objects:
        if o in seed_objs:
            continue
        if o.type == "CAMERA" and (o.name in cam_names_keep or "C2_v7_2" in o.name):
            seed_objs.add(o)
            ctx_objs.add(o)
            continue
        # Excluir interiores y plantillas globales de la seleccion por bbox
        ucols = [c.name for c in o.users_collection]
        if any(cn.startswith(("SEC_02_", "SEC_04B_", "PB_Ala_Este_", "M1_PA_", "M5_APP_")) for cn in ucols):
            continue
        if o.name.startswith(ROAD_KEEP_PREFIXES) and _bbox_intersects_xy(o, x0, x1, y0, y1):
            seed_objs.add(o)
            ctx_objs.add(o)
            continue
        if not o.hide_render and o.type in ("MESH", "EMPTY") and _bbox_intersects_xy(o, x0, x1, y0, y1):
            # Evitar objetos con plantillas enormes fuera del recinto si son bosques 50km
            if o.name.startswith(("Ent50k_", "CiudadESE_", "BosqueUrbano_", "Horizonte_")):
                continue
            seed_objs.add(o)
            ctx_objs.add(o)

    # Plantillas explícitas declaradas en spec
    seed_cols: set[Any] = set()
    for tname in nspec["plantillas_requeridas"]:
        tc = bpy.data.collections.get(tname)
        if tc is not None:
            seed_cols.add(tc)

    # Expandir instancias y GN recursivamente (sin perder dependencias)
    keep_objs, keep_tpl_cols = _expand_templates_from_seeds(bpy, seed_objs, seed_cols)

    # Marcar contexto como solo lectura (`iuac_sandbox_ctx = True`)
    for o in keep_objs:
        if o in ctx_objs and o not in target_col_objs:
            o["iuac_sandbox_ctx"] = True

    # Garantizar fake_user en materiales PBR reutilizados
    pbr_kept: list[str] = []
    for mname in nspec["materiales_pbr_reutilizados"]:
        m = bpy.data.materials.get(mname)
        if m is not None:
            m.use_fake_user = True
            pbr_kept.append(m.name)

    # Garantizar que plantillas usadas por Empty.instance_collection queden renderizables
    used_ic_cols = {
        o.instance_collection for o in keep_objs
        if o.type == "EMPTY" and getattr(o, "instance_collection", None) is not None
    }
    for ic in used_ic_cols:
        ic.hide_render = False
        ic.hide_viewport = False
        for co in ic.objects:
            co.hide_render = False
            co.hide_viewport = False

    # Eliminar objetos fuera de keep_objs (batch_remove evita O(N^2) en Blender 3.6)
    to_remove = [o for o in bpy.data.objects if o not in keep_objs]
    removed_count = len(to_remove)
    if to_remove:
        if hasattr(bpy.data, "batch_remove"):
            bpy.data.batch_remove(to_remove)
        else:
            for o in to_remove:
                bpy.data.objects.remove(o, do_unlink=True)

    # Preservar al menos un ViewLayer limpio (manteniendo VL_Exterior_Aereo_50km activo si existe)
    vl_ext = scene.view_layers.get("VL_Exterior_Aereo_50km")
    if vl_ext is not None:
        for vl in scene.view_layers:
            vl.use = (vl == vl_ext)
        bpy.context.window.view_layer = vl_ext

    # Purgar huérfanos x2 (API directa de datos, rapida y estable en headless)
    for _ in range(2):
        try:
            bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            pass

    # Desempaquetar / enlazar a tex_base_shared (salvo --pack-minimal)
    tex_stats = {"reused": 0, "added": 0}
    shared_dir_str = str(args.shared_tex_dir or "").strip()
    if shared_dir_str and not args.pack_minimal:
        tex_stats = _remap_images_to_shared(bpy, out_blend, Path(shared_dir_str))
    elif args.pack_minimal:
        try:
            bpy.ops.file.pack_all()
        except Exception:
            pass

    # Desactivar compositor heredado para rapidez en local EEVEE/Cycles
    scene.use_nodes = False
    saved = safe_save_blend(bpy, out_blend, compress=True, relative_remap=False)
    sb_mb = round(saved.stat().st_size / 1048576.0, 2)

    manifest = {
        "schema_version": "1.0",
        "recinto_id": nspec["recinto_id"],
        "collection_name": col_name,
        "master_blend": str(master_p),
        "master_md5": _md5_file(master_p),
        "sandbox_blend": str(saved),
        "sandbox_mb": sb_mb,
        "bbox_xy": [round(x0, 2), round(x1, 2), round(y0, 2), round(y1, 2)],
        "bbox_pad_m": float(args.bbox_pad_m),
        "kept_objects_count": len(bpy.data.objects),
        "removed_objects_count": removed_count,
        "target_col_objects_count": len(target_col_objs),
        "templates_kept_count": len(keep_tpl_cols),
        "pbr_materials_available": sorted(set(pbr_kept)),
        "images_count": len([im for im in bpy.data.images if im.name not in ("Render Result", "Viewer Node")]),
        "shared_tex_stats": tex_stats,
        "blender_version": bpy.app.version_string,
        "elapsed_s": round(time.time() - t0, 2),
    }
    rep_p.parent.mkdir(parents=True, exist_ok=True)
    rep_p.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[SANDBOX_OK] {saved.name} ({sb_mb} MB) | objs={manifest['kept_objects_count']} "
        f"(rm={removed_count}) | imgs={manifest['images_count']} | pbr={len(pbr_kept)} | "
        f"tex_reused={tex_stats['reused']} tex_added={tex_stats['added']} | {manifest['elapsed_s']}s",
        flush=True,
    )
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="Crea un sandbox modular ligero alrededor de un recinto.")
    ap.add_argument("--master", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--bbox-pad-m", type=float, default=65.0)
    ap.add_argument("--shared-tex-dir", default="")
    ap.add_argument("--out-blend", required=True)
    ap.add_argument("--report-json", required=True)
    ap.add_argument("--pack-minimal", action="store_true")
    ap.add_argument("--blender", default="")
    ap.add_argument("--worker", action="store_true")
    return ap.parse_args(argv)


def main() -> int:
    args = parse_args(sys.argv)
    if args.worker:
        return _run_worker(args)
    blender_bin = resolve_blender_bin(args.blender or None, version="3.6")
    if not blender_bin.is_file():
        print(f"[ERROR] No se encontro Blender 3.6 en: {blender_bin}", file=sys.stderr)
        return 1
    cmd = [
        str(blender_bin), "-b", "--factory-startup",
        "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()),
        "--", "--worker",
        "--master", str(Path(args.master).resolve()),
        "--spec", str(Path(args.spec).resolve()),
        "--bbox-pad-m", str(args.bbox_pad_m),
        "--out-blend", str(Path(args.out_blend).resolve()),
        "--report-json", str(Path(args.report_json).resolve()),
    ]
    if args.shared_tex_dir:
        cmd.extend(["--shared-tex-dir", str(Path(args.shared_tex_dir).resolve())])
    if args.pack_minimal:
        cmd.append("--pack-minimal")
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    raise SystemExit(main())
