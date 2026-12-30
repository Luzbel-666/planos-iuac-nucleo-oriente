#!/usr/bin/env python3
"""
scripts/realismo/integrar_modulo_en_maestro.py

Fusiona de forma atomica y deduplicada la coleccion de un recinto validado en
sandbox dentro de una nueva copia versionada del maestro Blender 3.6.23 LTS.

Salvaguardas obligatorias:
  - Verifica sello criptografico `--precheck-json` (`verdict == "PASS"` y `blend_sha256`).
  - Snapshots pre/post: MD5 fachadas, 9 LOCKED_MATERIALS, `matrix_world` protegidos,
    14/14 `M3_Vehiculo_Via_*`, switch dual TWR y `07_Respaldo_Interior_Temporal`.
  - Nunca importa objetos marcados `iuac_sandbox_ctx=True`.
  - Deduplicacion quirurgica post-append via `user_remap` de materiales `.001/.002`
    e imagenes por `(sha256, colorspace)` o `(filepath_norm, colorspace)`.
  - Guardado atomico con `safe_save_blend()` (sin `.blend1`).

Uso:
  python scripts/realismo/integrar_modulo_en_maestro.py \\
    --master escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend \\
    --sandbox-blend escenas/trabajo/01_sandboxes/sandbox_recinto_built.blend \\
    --spec "04_Trabajo en equipo/spec_recinto.json" \\
    --precheck-json renders/trabajo/00_realismo_qa/recinto_precheck_local/precheck_local_report.json \\
    --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L11_RECINTO.blend \\
    --report-json "04_Trabajo en equipo/00_Integracion_Final/merge_recinto.json"
"""

from __future__ import annotations

import argparse
import hashlib
import json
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
from iuac_core.sector_spec import (  # noqa: E402
    LOCKED_MATERIALS,
    is_protected_object_name,
    load_normalized_spec,
)

FACADE_COLS: tuple[str, ...] = (
    "01_Ext_Ala_Derecha_IUAC",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
)
DUP_SUFFIX_RE = re.compile(r"\.\d{3}$")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _facade_fingerprint(bpy: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    for cn in FACADE_COLS:
        col = bpy.data.collections.get(cn)
        if col is None:
            continue
        h = hashlib.md5()
        for o in sorted(col.objects, key=lambda x: x.name):
            if o.type == "MESH" and o.data is not None:
                h.update(f"{o.name}:{len(o.data.vertices)}:{len(o.data.polygons)};".encode("utf-8"))
        out[cn] = h.hexdigest()
    return out


def _locked_mat_signatures(bpy: Any) -> dict[str, str]:
    sigs: dict[str, str] = {}
    for mn in LOCKED_MATERIALS:
        m = bpy.data.materials.get(mn)
        if m is None:
            sigs[mn] = "MISSING"
            continue
        h = hashlib.md5()
        h.update(f"nodes={int(bool(m.use_nodes))}".encode("utf-8"))
        if m.use_nodes and m.node_tree is not None:
            for nd in sorted(m.node_tree.nodes, key=lambda x: x.name):
                im = getattr(nd, "image", None)
                h.update(f"|{nd.type}:{nd.name}:{im.name if im else ''}".encode("utf-8"))
        sigs[mn] = h.hexdigest()
    return sigs


def _img_content_key(bpy: Any, im: Any) -> tuple[str, str] | None:
    cs = im.colorspace_settings.name if hasattr(im, "colorspace_settings") else ""
    if im.packed_file is not None:
        return (hashlib.sha256(bytes(im.packed_file.data)).hexdigest()[:24], cs)
    if im.source == "FILE" and im.filepath:
        ap = Path(bpy.path.abspath(im.filepath))
        if ap.is_file():
            return (hashlib.sha256(ap.read_bytes()).hexdigest()[:24], cs)
        return (im.filepath.replace("\\", "/").lower(), cs)
    return None


def _run_worker(args: argparse.Namespace) -> int:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    t0 = time.time()
    master_p = Path(args.master).resolve()
    sb_p = Path(args.sandbox_blend).resolve()
    out_p = Path(args.output).resolve()
    rep_p = Path(args.report_json).resolve()
    if out_p.name in DEFAULT_PROTECTED_BLENDS or out_p == master_p:
        raise PermissionError(f"Seguridad: prohibido sobrescribir maestro inmutable {out_p}")
    if (bpy.app.version[0], bpy.app.version[1]) != (3, 6):
        raise RuntimeError(f"Se requiere Blender 3.6.x LTS para merge, detectado {bpy.app.version_string}")

    nspec = load_normalized_spec(Path(args.spec).resolve())
    col_name = nspec["collection_name"]
    sector_destino = nspec["sector_destino"]

    # Verificar sello precheck local salvo --allow-unverified
    precheck_info: dict[str, Any] = {"verified": False, "allow_unverified": bool(args.allow_unverified)}
    sb_sha = _sha256_file(sb_p)
    if not args.allow_unverified:
        if not args.precheck_json or not Path(args.precheck_json).is_file():
            raise RuntimeError("Falta --precheck-json obligatorio (o usa --allow-unverified explícitamente).")
        pc = json.loads(Path(args.precheck_json).read_text(encoding="utf-8"))
        if pc.get("verdict") != "PASS":
            raise RuntimeError(f"Pre-check local bloqueado (verdict={pc.get('verdict')}): {pc.get('blocking_reasons')}")
        if str(pc.get("blend_sha256", "")).lower() != sb_sha.lower():
            raise RuntimeError(
                f"SHA-256 de sandbox no coincide con precheck_local_report.json "
                f"(sandbox={sb_sha[:12]} vs report={str(pc.get('blend_sha256', ''))[:12]})."
            )
        precheck_info["verified"] = True

    bpy.ops.wm.open_mainfile(filepath=str(master_p))

    # Snapshots pre-merge
    fp_before = _facade_fingerprint(bpy)
    locked_before = _locked_mat_signatures(bpy)
    prot_objs = ("INT_FINAL_Edificio_IUAC_Root", "SVBC_Pistas_15_33_y_02_20")
    mw_before = {
        nm: [float(bpy.data.objects[nm].matrix_world[r][c]) for r in range(4) for c in range(4)]
        for nm in prot_objs if nm in bpy.data.objects
    }
    m3_veh_before = sorted(o.name for o in bpy.data.objects if o.name.startswith("M3_Vehiculo_Via_"))
    respaldo_col = bpy.data.collections.get("07_Respaldo_Interior_Temporal")
    respaldo_before = len(respaldo_col.objects) if respaldo_col else 0
    twr_real = bpy.data.collections.get("M2_Sim_Estado_REAL")
    twr_sim = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
    twr_before = (
        bool(twr_real.hide_render) if twr_real else None,
        bool(twr_sim.hide_render) if twr_sim else None,
    )
    existing_mats = set(bpy.data.materials)
    existing_imgs = set(bpy.data.images)
    img_key_map: dict[tuple[str, str], Any] = {}
    for im in existing_imgs:
        k = _img_content_key(bpy, im)
        if k is not None and k not in img_key_map:
            img_key_map[k] = im

    # 1) Limpieza legacy con guardia de nombres protegidos
    removed_legacy: list[str] = []
    hidden_legacy: list[str] = []
    moved_legacy: list[str] = []
    for nm in nspec["legacy_cleanup"]["remove"]:
        if is_protected_object_name(nm):
            raise PermissionError(f"legacy_cleanup.remove intenta borrar objeto protegido: {nm}")
        o = bpy.data.objects.get(nm)
        if o is not None:
            bpy.data.objects.remove(o, do_unlink=True)
            removed_legacy.append(nm)
    for nm in nspec["legacy_cleanup"]["hide"]:
        if is_protected_object_name(nm):
            raise PermissionError(f"legacy_cleanup.hide intenta ocultar objeto protegido: {nm}")
        o = bpy.data.objects.get(nm)
        if o is not None:
            o.hide_viewport = True
            o.hide_render = True
            hidden_legacy.append(nm)
    for it in nspec["legacy_cleanup"]["relocate"]:
        nm = str(it["nombre"])
        if is_protected_object_name(nm):
            raise PermissionError(f"legacy_cleanup.relocate intenta mover objeto protegido: {nm}")
        o = bpy.data.objects.get(nm)
        if o is not None:
            o.location = Vector(it["nueva_pos_xyz"])
            o.rotation_euler.z = __import__("math").radians(float(it.get("rot_z_deg", 0.0)))
            moved_legacy.append(nm)

    # 2) Reemplazo idempotente de coleccion destino
    old_col = bpy.data.collections.get(col_name)
    if old_col is not None:
        for o in list(old_col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old_col)

    # 3) Append exclusivo de la coleccion destino (sin importar `iuac_sandbox_ctx=True`)
    with bpy.data.libraries.load(str(sb_p), link=False) as (df, dt):
        if col_name not in df.collections:
            raise RuntimeError(f"La coleccion '{col_name}' no existe en el sandbox: {sb_p}")
        dt.collections = [col_name]
    appended_col = dt.collections[0]
    for o in list(appended_col.objects):
        if bool(o.get("iuac_sandbox_ctx", False)):
            bpy.data.objects.remove(o, do_unlink=True)

    sec_col = bpy.data.collections.get(sector_destino)
    if sec_col is None:
        raise RuntimeError(f"Sector destino inexistente en el maestro: {sector_destino}")
    sec_col.children.link(appended_col)
    appended_col.hide_viewport = False
    appended_col.hide_render = False

    # Asegurar que plantillas referenciadas por Empty.instance_collection sigan sin vincular a SEC_09 y visibles
    ref_ic_cols: set[Any] = set()
    for o in appended_col.all_objects:
        if o.type == "EMPTY" and getattr(o, "instance_collection", None) is not None:
            ref_ic_cols.add(o.instance_collection)
    for ic in ref_ic_cols:
        ic.hide_render = False
        ic.hide_viewport = False
        for co in ic.objects:
            co.hide_render = False
            co.hide_viewport = False

    # 4) Deduplicacion quirurgica post-append via `user_remap`
    mats_remapped = 0
    for mat in list(bpy.data.materials):
        if mat in existing_mats:
            continue
        base_nm = DUP_SUFFIX_RE.sub("", mat.name)
        target_mat = bpy.data.materials.get(base_nm)
        if target_mat is not None and target_mat in existing_mats and target_mat != mat:
            if base_nm in LOCKED_MATERIALS or base_nm in nspec["materiales_pbr_reutilizados"]:
                mat.user_remap(target_mat)
                bpy.data.materials.remove(mat)
                mats_remapped += 1

    imgs_remapped = 0
    new_unique_imgs = 0
    for im in list(bpy.data.images):
        if im in existing_imgs or im.name in ("Render Result", "Viewer Node"):
            continue
        k = _img_content_key(bpy, im)
        if k is not None and k in img_key_map:
            im.user_remap(img_key_map[k])
            bpy.data.images.remove(im)
            imgs_remapped += 1
        else:
            if k is not None:
                img_key_map[k] = im
            new_unique_imgs += 1

    # Verificar que no queden SUBSURF >= 2 en objetos importados
    bad_subsurf = []
    new_m3_veh = []
    for o in appended_col.all_objects:
        if o.name.startswith("M3_Vehiculo_Via_"):
            new_m3_veh.append(o.name)
        if o.type == "MESH":
            for md in o.modifiers:
                if md.type == "SUBSURF" and getattr(md, "render_levels", 0) >= 2:
                    bad_subsurf.append(f"{o.name}:{md.name}={md.render_levels}")

    # Snapshots y aserciones post-merge
    fp_after = _facade_fingerprint(bpy)
    locked_after = _locked_mat_signatures(bpy)
    max_mw_delta = 0.0
    for nm, m0 in mw_before.items():
        m1 = [float(bpy.data.objects[nm].matrix_world[r][c]) for r in range(4) for c in range(4)]
        for a, b in zip(m0, m1):
            max_mw_delta = max(max_mw_delta, abs(a - b))
    m3_veh_after = sorted(o.name for o in bpy.data.objects if o.name.startswith("M3_Vehiculo_Via_"))
    respaldo_after = len(respaldo_col.objects) if respaldo_col else 0
    twr_after = (
        bool(twr_real.hide_render) if twr_real else None,
        bool(twr_sim.hide_render) if twr_sim else None,
    )

    assert fp_before == fp_after, "ABORTADO: fachadas modificadas durante merge."
    assert locked_before == locked_after, "ABORTADO: LOCKED_MATERIALS modificados durante merge."
    assert max_mw_delta < 1e-6, f"ABORTADO: matrix_world protegida alterada ({max_mw_delta})."
    assert len(m3_veh_after) == len(m3_veh_before) == 14 and not new_m3_veh, f"ABORTADO: M3_Vehiculo_Via_* alterado ({len(m3_veh_after)})."
    assert respaldo_after == respaldo_before, f"ABORTADO: 07_Respaldo_Interior_Temporal alterado ({respaldo_before}->{respaldo_after})."
    assert twr_before == twr_after, "ABORTADO: switch dual TWR alterado."
    assert not bad_subsurf, f"ABORTADO: SUBSURF>=2 importados: {bad_subsurf}"

    saved = safe_save_blend(bpy, out_p, compress=True)
    report = {
        "schema_version": "1.0",
        "recinto_id": nspec["recinto_id"],
        "collection_name": col_name,
        "sector_destino": sector_destino,
        "master_in": str(master_p),
        "sandbox_in": str(sb_p),
        "sandbox_sha256": sb_sha,
        "output_blend": str(saved),
        "output_mb": round(saved.stat().st_size / 1048576.0, 2),
        "precheck": precheck_info,
        "legacy_cleanup": {
            "removed": removed_legacy,
            "hidden": hidden_legacy,
            "moved": moved_legacy,
        },
        "dedup": {
            "materials_remapped": mats_remapped,
            "images_remapped": imgs_remapped,
            "new_unique_images": new_unique_imgs,
        },
        "integrity": {
            "facade_intact": True,
            "locked_mats_intact": True,
            "max_protected_matrix_delta": max_mw_delta,
            "m3_vehiculos_count": len(m3_veh_after),
            "respaldo_count": respaldo_after,
            "twr_dual_preserved": True,
            "bad_subsurf_count": 0,
        },
        "imported_objects_count": len(list(appended_col.all_objects)),
        "elapsed_s": round(time.time() - t0, 2),
    }
    rep_p.parent.mkdir(parents=True, exist_ok=True)
    rep_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[MERGE_OK] {saved.name} ({report['output_mb']} MB) | col={col_name} "
        f"objs={report['imported_objects_count']} | dedup_mats={mats_remapped} dedup_imgs={imgs_remapped} "
        f"new_imgs={new_unique_imgs} | {report['elapsed_s']}s",
        flush=True,
    )
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="Fusiona un sandbox validado en una nueva copia del maestro.")
    ap.add_argument("--master", required=True)
    ap.add_argument("--sandbox-blend", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--precheck-json", default="")
    ap.add_argument("--output", required=True)
    ap.add_argument("--report-json", required=True)
    ap.add_argument("--allow-unverified", action="store_true")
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
        "--sandbox-blend", str(Path(args.sandbox_blend).resolve()),
        "--spec", str(Path(args.spec).resolve()),
        "--output", str(Path(args.output).resolve()),
        "--report-json", str(Path(args.report_json).resolve()),
    ]
    if args.precheck_json:
        cmd.extend(["--precheck-json", str(Path(args.precheck_json).resolve())])
    if args.allow_unverified:
        cmd.append("--allow-unverified")
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    raise SystemExit(main())
