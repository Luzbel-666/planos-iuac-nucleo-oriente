#!/usr/bin/env python3
"""
scripts/realismo/fase1_saneamiento_ese_y_fsx.py

Fase 1A — Saneamiento quirurgico ESE, limpieza FSX, rematerializacion de
SVBC_Terminal (slots 0..10), estilizado de torres LightTower/meteo y poda de
arboles invasores en A1 (D01, D04, D05, D07, D08, D09, M04).

Uso:
  blender --factory-startup --background <input.blend> --python-exit-code 1 \
    --python scripts/realismo/fase1_saneamiento_ese_y_fsx.py -- \
    --input escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \
    --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend \
    --report-json renders/trabajo/00_realismo_qa/entorno_ese_l9/fase1a_saneamiento_report.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import safe_save_blend  # noqa: E402


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Fase 1A: saneamiento ESE y FSX")
    ap.add_argument("--input", default="")
    ap.add_argument("--output", required=True)
    ap.add_argument("--report-json", required=True)
    return ap.parse_args(argv)


def filter_point_cloud_preserve_attrs(bpy: Any, obj: Any, keep_mask: np.ndarray) -> tuple[int, int]:
    """Filtra vertices de una nube GN conservando TODOS los atributos POINT."""
    me = obj.data
    n = len(me.vertices)
    if n == 0 or len(keep_mask) != n:
        return n, n
    keep = np.asarray(keep_mask, dtype=bool)
    n_new = int(keep.sum())
    if n_new == n:
        return n, n_new
    co = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    xyz = co.reshape(n, 3)[keep]

    saved: list[tuple[str, str, str, np.ndarray]] = []
    for attr in me.attributes:
        if attr.domain != "POINT" or attr.name == "position":
            continue
        dt = attr.data_type
        if dt == "FLOAT":
            arr = np.empty(n, dtype=np.float32)
            attr.data.foreach_get("value", arr)
            saved.append((attr.name, dt, "value", arr[keep]))
        elif dt == "INT":
            arr = np.empty(n, dtype=np.int32)
            attr.data.foreach_get("value", arr)
            saved.append((attr.name, dt, "value", arr[keep]))
        elif dt == "BOOLEAN":
            arr = np.empty(n, dtype=bool)
            attr.data.foreach_get("value", arr)
            saved.append((attr.name, dt, "value", arr[keep]))
        elif dt == "FLOAT_VECTOR":
            arr = np.empty(n * 3, dtype=np.float32)
            attr.data.foreach_get("vector", arr)
            saved.append((attr.name, dt, "vector", arr.reshape(n, 3)[keep].ravel()))
        elif dt in ("FLOAT_COLOR", "BYTE_COLOR"):
            arr = np.empty(n * 4, dtype=np.float32)
            attr.data.foreach_get("color", arr)
            saved.append((attr.name, dt, "color", arr.reshape(n, 4)[keep].ravel()))

    me_new = bpy.data.meshes.new(f"{me.name}_filtered")
    me_new.from_pydata(xyz.tolist(), [], [])
    for name, dt, field, vals in saved:
        a = me_new.attributes.new(name=name, type=dt, domain="POINT")
        a.data.foreach_set(field, vals)
    me_new.update()
    old = obj.data
    old_name = old.name
    obj.data = me_new
    if old.users == 0:
        bpy.data.meshes.remove(old)
    me_new.name = old_name
    return n, n_new


def _world_xy_array(obj: Any) -> np.ndarray:
    me = obj.data
    n = len(me.vertices)
    if n == 0:
        return np.zeros((0, 2), dtype=np.float64)
    co = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    pts = co.reshape(n, 3).astype(np.float64)
    mat = np.array(obj.matrix_world, dtype=np.float64)
    pts_w = pts @ mat[:3, :3].T + mat[:3, 3]
    return pts_w[:, :2]


def _remove_object_and_orphans(bpy: Any, name: str, extra_mats: list[str] | None = None) -> bool:
    obj = bpy.data.objects.get(name)
    if obj is None:
        return False
    data = obj.data
    mats = list(data.materials) if (data is not None and hasattr(data, "materials")) else []
    bpy.data.objects.remove(obj, do_unlink=True)
    if data is not None and getattr(data, "users", 1) == 0:
        if isinstance(data, bpy.types.Mesh):
            bpy.data.meshes.remove(data)
    for m in mats:
        if m is not None and m.users == 0:
            bpy.data.materials.remove(m)
    for mname in (extra_mats or []):
        m = bpy.data.materials.get(mname)
        if m is not None and m.users == 0:
            bpy.data.materials.remove(m)
    return True


def _set_spec(bsdf: Any, val: float) -> None:
    sock = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if sock is not None:
        sock.default_value = val


def _mix_rgba_node(nt: Any, blend_type: str = "MULTIPLY") -> tuple[Any, Any, Any, Any, Any]:
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = blend_type
        return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
    except Exception:
        n = nt.nodes.new("ShaderNodeMixRGB")
        n.blend_type = blend_type
        return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]


def _rematerialize_svbc_terminal(bpy: Any) -> list[str]:
    term = bpy.data.objects.get("SVBC_Terminal")
    if term is None or term.type != "MESH":
        return []
    specs: dict[int, dict[str, Any]] = {
        0: {"color": (0.025, 0.026, 0.028, 1.0), "metallic": 0.40, "roughness": 0.55},
        1: {"color": (0.11, 0.145, 0.175, 1.0), "metallic": 0.68, "roughness": 0.44, "noise_wear": True},
        2: {"color": (0.08, 0.085, 0.09, 1.0), "metallic": 0.35, "roughness": 0.58},
        3: {"color": (0.05, 0.09, 0.095, 1.0), "metallic": 0.15, "roughness": 0.16, "spec": 0.55},
        4: {"color": (0.18, 0.185, 0.19, 1.0), "metallic": 0.0, "roughness": 0.72, "ao_dist": 2.5},
        5: {"color": (0.055, 0.105, 0.175, 1.0), "metallic": 0.25, "roughness": 0.14},
        6: {"color": (0.48, 0.49, 0.50, 1.0), "metallic": 0.78, "roughness": 0.36},
        7: {"color": (0.46, 0.34, 0.11, 1.0), "metallic": 0.0, "roughness": 0.56},
        8: {"color": (0.58, 0.56, 0.52, 1.0), "metallic": 0.0, "roughness": 0.54, "ao_dist": 3.0},
        9: {"color": (0.52, 0.39, 0.13, 1.0), "metallic": 0.0, "roughness": 0.56},
        10: {"color": (0.58, 0.56, 0.52, 1.0), "metallic": 0.0, "roughness": 0.54, "ao_dist": 3.0},
    }
    updated: list[str] = []
    for idx, cfg in specs.items():
        if idx >= len(term.data.materials):
            continue
        mat = term.data.materials[idx]
        if mat is None:
            continue
        # Seguridad: preservar cualquier material con textura de imagen
        if mat.use_nodes and mat.node_tree:
            if any(n.type == "TEX_IMAGE" and n.image is not None for n in mat.node_tree.nodes):
                continue
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = cfg["color"]
        bsdf.inputs["Metallic"].default_value = float(cfg["metallic"])
        bsdf.inputs["Roughness"].default_value = float(cfg["roughness"])
        if "spec" in cfg:
            _set_spec(bsdf, float(cfg["spec"]))
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        if cfg.get("noise_wear"):
            geom = nt.nodes.new("ShaderNodeNewGeometry")
            ns = nt.nodes.new("ShaderNodeTexNoise")
            ns.inputs["Scale"].default_value = 0.8
            ns.inputs["Detail"].default_value = 6.0
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.clamp = True
            mr.inputs["From Min"].default_value = 0.30
            mr.inputs["From Max"].default_value = 0.72
            mr.inputs["To Min"].default_value = 0.34
            mr.inputs["To Max"].default_value = 0.58
            nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
            nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

            mr_c = nt.nodes.new("ShaderNodeMapRange")
            mr_c.clamp = True
            mr_c.inputs["From Min"].default_value = 0.25
            mr_c.inputs["From Max"].default_value = 0.75
            mr_c.inputs["To Min"].default_value = 0.78
            mr_c.inputs["To Max"].default_value = 1.08
            nt.links.new(ns.outputs["Fac"], mr_c.inputs["Value"])
            _, fac_s, c1, c2, mout = _mix_rgba_node(nt, "MULTIPLY")
            fac_s.default_value = 0.45
            c1.default_value = cfg["color"]
            nt.links.new(mr_c.outputs["Result"], c2)
            nt.links.new(mout, bsdf.inputs["Base Color"])

        if "ao_dist" in cfg:
            ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
            ao.samples = 4
            ao.only_local = True
            ao.inputs["Distance"].default_value = float(cfg["ao_dist"])
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.clamp = True
            mr.inputs["From Min"].default_value = 0.15
            mr.inputs["From Max"].default_value = 0.95
            mr.inputs["To Min"].default_value = 0.62
            mr.inputs["To Max"].default_value = 1.0
            nt.links.new(ao.outputs["AO"], mr.inputs["Value"])
            _, fac_s, c1, c2, mout = _mix_rgba_node(nt, "MULTIPLY")
            fac_s.default_value = 0.75
            c1.default_value = cfg["color"]
            nt.links.new(mr.outputs["Result"], c2)
            nt.links.new(mout, bsdf.inputs["Base Color"])

        updated.append(mat.name)
    return updated


def _style_towers_fsx(bpy: Any) -> list[dict[str, Any]]:
    from mathutils import Vector

    def scale_from_base(obj: Any, target_h: float, xy_mul: float) -> dict[str, Any]:
        bb_w = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        z_min = min(v.z for v in bb_w)
        z_max = max(v.z for v in bb_w)
        h_cur = max(0.01, z_max - z_min)
        sz_mul = target_h / h_cur
        # Escalar desde base manteniendo el pivote Z_min en su cota exacta
        cx = 0.5 * (min(v.x for v in bb_w) + max(v.x for v in bb_w))
        cy = 0.5 * (min(v.y for v in bb_w) + max(v.y for v in bb_w))
        dx0 = obj.location.x - cx
        dy0 = obj.location.y - cy
        dz0 = obj.location.z - z_min
        obj.scale.x *= xy_mul
        obj.scale.y *= xy_mul
        obj.scale.z *= sz_mul
        obj.location.x = cx + dx0 * xy_mul
        obj.location.y = cy + dy0 * xy_mul
        obj.location.z = z_min + dz0 * sz_mul
        desat_mats = []
        if obj.type == "MESH" and obj.data is not None:
            for mat in obj.data.materials:
                if mat is None or not mat.use_nodes or not mat.node_tree:
                    continue
                bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf is None:
                    continue
                bc = bsdf.inputs.get("Base Color")
                if bc is None or bc.is_linked:
                    continue
                r, g, b, _a = bc.default_value
                if r > 0.65 and g < 0.25 and b < 0.25:
                    bc.default_value = (0.36, 0.055, 0.045, 1.0)
                    bsdf.inputs["Roughness"].default_value = 0.50
                    desat_mats.append(mat.name)
                elif r > 0.78 and g > 0.78 and b > 0.78:
                    bc.default_value = (0.58, 0.57, 0.55, 1.0)
                    bsdf.inputs["Roughness"].default_value = 0.50
                    desat_mats.append(mat.name)
        return {
            "obj": obj.name,
            "h_before": round(h_cur, 2),
            "h_after": round(target_h, 2),
            "xy_mul": xy_mul,
            "desat_mats": desat_mats,
        }

    out: list[dict[str, Any]] = []
    for obj in sorted(bpy.data.objects, key=lambda o: o.name):
        if obj.name.startswith("LightTower") and obj.type == "MESH":
            out.append(scale_from_base(obj, 16.5, 0.72))
    meteo = bpy.data.objects.get("cellAndWeatherTowerFinal_01")
    if meteo is not None and meteo.type == "MESH":
        out.append(scale_from_base(meteo, 19.0, 0.85))
    return out


def _organic_noise_2d(xy: np.ndarray) -> np.ndarray:
    x = xy[:, 0]
    y = xy[:, 1]
    return (
        160.0 * np.sin(0.0021 * x + 0.0014 * y + 0.7)
        + 95.0 * np.cos(0.0049 * x - 0.0033 * y + 1.9)
        + 55.0 * np.sin(0.0097 * x + 0.0071 * y + 2.4)
    )


def main() -> int:
    import bpy

    t0 = time.time()
    args = _parse_args()
    if args.input and Path(args.input).resolve() != Path(bpy.data.filepath).resolve():
        bpy.ops.wm.open_mainfile(filepath=str(Path(args.input).resolve()))

    # 1. Eliminacion permanente de objetos FSX/placeholder
    deleted: list[str] = []
    for nm, extra_m in (
        ("AM_US_Navy_Flag", None),
        ("Ant_1_01", ["Ant_1_mat00_ANT_1_TEXTURE0"]),
        ("B3_Terreno_Extension_Este_X650", None),
    ):
        if _remove_object_and_orphans(bpy, nm, extra_mats=extra_m):
            deleted.append(nm)

    sil_names = [o.name for o in list(bpy.data.objects) if o.name.startswith("Horizonte_Silueta_Urbana")]
    for nm in sil_names:
        if _remove_object_and_orphans(bpy, nm):
            deleted.append(nm)

    # Confirmar B3_Terreno_Extension_Norte_Y650 preservado
    norte_ok = bpy.data.objects.get("B3_Terreno_Extension_Norte_Y650") is not None

    # 2. Rematerializacion PBR SVBC_Terminal (slots 0..10)
    term_mats_updated = _rematerialize_svbc_terminal(bpy)

    # 3. Estilizado torres FSX
    towers_updated = _style_towers_fsx(bpy)

    # 4. Poda D05 + suavizado M04
    pruned_stats: dict[str, dict[str, int]] = {}
    for nm in ("BosqueOeste_Cercano_Pts", "BosqueOeste_Fondo_Pts"):
        obj = bpy.data.objects.get(nm)
        if obj is not None and obj.type == "MESH":
            xy = _world_xy_array(obj)
            keep = xy[:, 0] <= 160.0
            n0, n1 = filter_point_cloud_preserve_attrs(bpy, obj, keep)
            pruned_stats[nm] = {"before": n0, "after": n1, "removed": n0 - n1}

    for nm in (
        "Horizonte_Bosque_Perimetral",
        "Horizonte_Palmas_Perimetral",
        "Ent50k_Bosque_Cerca_Broadleaf_Pts",
        "Ent50k_Bosque_Cerca_Palmas_Pts",
    ):
        obj = bpy.data.objects.get(nm)
        if obj is not None and obj.type == "MESH":
            xy = _world_xy_array(obj)
            in_a1 = (xy[:, 0] >= 150.0) & (xy[:, 0] <= 2150.0) & (xy[:, 1] >= -1450.0) & (xy[:, 1] <= 550.0)
            n0, n1 = filter_point_cloud_preserve_attrs(bpy, obj, ~in_a1)
            pruned_stats[nm] = {"before": n0, "after": n1, "removed": n0 - n1}

    bn = bpy.data.objects.get("BosqueNorte_Gigante_Pts")
    if bn is not None and bn.type == "MESH":
        xy = _world_xy_array(bn)
        nz = _organic_noise_2d(xy)
        rng = np.random.default_rng(20261229)
        u = rng.random(len(xy))
        # Borde suave organico en X>3600 (rampa 3250..3950) y Y<750 (rampa 450..1050)
        x_eff = xy[:, 0] + nz
        y_eff = xy[:, 1] + 0.7 * nz
        p_x = np.clip((3950.0 - x_eff) / 700.0, 0.0, 1.0)
        p_y = np.clip((y_eff - 450.0) / 600.0, 0.0, 1.0)
        # Mantener al 100% dentro de zona segura X<3250 y Y>1050; desvanecer hacia afuera
        prob = np.where((x_eff <= 3250.0) & (y_eff >= 1050.0), 1.0, p_x * p_y)
        keep = u < prob
        n0, n1 = filter_point_cloud_preserve_attrs(bpy, bn, keep)
        pruned_stats["BosqueNorte_Gigante_Pts"] = {"before": n0, "after": n1, "removed": n0 - n1}

    try:
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    except Exception:
        pass

    out_p = Path(args.output).resolve()
    safe_save_blend(
        bpy,
        out_p,
        protected_paths=[
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend",
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L4.blend",
            REPO_ROOT / "escenas/trabajo/00_realismo/11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend",
        ],
        compress=True,
    )

    rep = {
        "phase": "1A",
        "output_blend": str(out_p),
        "output_mb": round(out_p.stat().st_size / 1048576.0, 2),
        "deleted_objects": deleted,
        "b3_norte_y650_preserved": norte_ok,
        "svbc_terminal_mats_updated": term_mats_updated,
        "towers_styled": towers_updated,
        "pruned_point_clouds": pruned_stats,
        "elapsed_s": round(time.time() - t0, 2),
    }
    rep_p = Path(args.report_json).resolve()
    rep_p.parent.mkdir(parents=True, exist_ok=True)
    rep_p.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[FASE1A_OK] deleted={len(deleted)} term_mats={len(term_mats_updated)} towers={len(towers_updated)} saved={out_p.name} ({rep['output_mb']} MiB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
