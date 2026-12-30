#!/usr/bin/env python3
"""
scripts/realismo/mejorar_iluminacion_interiores_l8.py

Iluminacion fisica de alta calidad (GI/MIS, Light Portals reales, spread/IES,
contraste termico, visible_glossy=False en rellenos) y micro-desorden
determinista anti-clonacion en aulas PA (random.Random(20261229)).

Idempotente, compatible con Blender 3.6.23 LTS y 4.5.9 LTS. Respeta los 9
LOCKED_MATERIALS, fachadas y switch dual TWR.

Uso:
  blender -b --factory-startup <in.blend> --python-exit-code 1 \
    --python scripts/realismo/mejorar_iluminacion_interiores_l8.py -- \
    --output <out.blend> --report-json <json>
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path
from typing import Any

import bpy
from mathutils import Euler, Matrix, Vector

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import safe_save_blend  # noqa: E402

LOCKED_MATERIALS = frozenset({
    "Pared_Estuco_Azul_Aviacion",
    "Int_Terrazzo_PB_Gris",
    "Int_Azul_Liso_PB",
    "Int_Techo_Blanco_Mate",
    "Int_Pared_Blanca_Satin",
    "Int_Zocalo_Gris_Medio",
    "Int_Terrazzo_Escalera_Claro",
    "Int_Gris_Tablero_Medio",
    "Int_Metal_Oscuro",
})
INT_COLS = (
    "M1_PA_Planta_Alta_Integrada",
    "PB_Ala_Este_02B_Integrada",
    "M3_Comedor_Integrado",
    "07b_Int_Recorrido_Aeropuerto",
)


def _set_portal_flag(light_data: Any) -> bool:
    applied = False
    if hasattr(light_data, "is_portal"):
        light_data.is_portal = True
        applied = True
    cyc = getattr(light_data, "cycles", None)
    if cyc is not None and hasattr(cyc, "is_portal"):
        cyc.is_portal = True
        applied = True
    return applied


def _enable_mis(light_data: Any) -> bool:
    applied = False
    if hasattr(light_data, "use_multiple_importance_sampling"):
        light_data.use_multiple_importance_sampling = True
        applied = True
    cyc = getattr(light_data, "cycles", None)
    if cyc is not None and hasattr(cyc, "use_multiple_importance_sampling"):
        cyc.use_multiple_importance_sampling = True
        applied = True
    return applied


def _is_portal(light_data: Any) -> bool:
    if getattr(light_data, "is_portal", False):
        return True
    cyc = getattr(light_data, "cycles", None)
    return bool(cyc is not None and getattr(cyc, "is_portal", False))


def _upgrade_world_and_sun() -> dict[str, Any]:
    sc = bpy.context.scene
    res: dict[str, Any] = {"world_mis": False, "bg_diff": None, "sun_angle_deg": 0.53, "sun_mis": False}
    world = sc.world
    if world is not None:
        if hasattr(world, "cycles"):
            if hasattr(world.cycles, "sampling_method"):
                world.cycles.sampling_method = "MANUAL"
            if hasattr(world.cycles, "sample_map_resolution"):
                world.cycles.sample_map_resolution = 2048
            res["world_mis"] = True
        if world.use_nodes and world.node_tree:
            for nd in world.node_tree.nodes:
                if nd.type == "BACKGROUND":
                    ci = nd.inputs.get("Color")
                    if ci and ci.is_linked and ci.links[0].from_node.type == "TEX_ENVIRONMENT":
                        nd.inputs["Strength"].default_value = 0.72
                        res["bg_diff"] = 0.72
    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun is not None and sun.type == "LIGHT" and sun.data.type == "SUN":
        sun.data.angle = math.radians(0.53)
        res["sun_mis"] = _enable_mis(sun.data)
    return res


def _fix_and_complete_portals() -> dict[str, Any]:
    sc = bpy.context.scene
    col = bpy.data.collections.get("Realismo_Light_Portals")
    if col is None:
        col = bpy.data.collections.new("Realismo_Light_Portals")
        sec1 = bpy.data.collections.get("SEC_01_Edificio_IUAC_Fachada_y_Estructura")
        (sec1 if sec1 is not None else sc.collection).children.link(col)

    fixed_existing = 0
    for o in col.all_objects:
        if o.type == "LIGHT" and o.data.type == "AREA":
            if _set_portal_flag(o.data):
                fixed_existing += 1
            _enable_mis(o.data)

    # Portales adicionales PA (Alfa, Bravo, Charlie, Delta, Eco, Coord, Jefatura), PB (Pasillo 1) y Comedor
    root_b = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    mat_b = root_b.matrix_world.copy() if root_b is not None else Matrix.Identity(4)
    extra_specs = [
        ("Portal_L8_PA_Alfa_Sur", (-17.5, -1.65, 5.95), (90.0, 0.0, 0.0), 4.6, 1.8),
        ("Portal_L8_PA_Bravo_Sur", (-9.0, -1.65, 5.95), (90.0, 0.0, 0.0), 4.6, 1.8),
        ("Portal_L8_PA_Charlie_Sur", (1.2, 5.80, 5.95), (90.0, 0.0, 90.0), 4.0, 1.8),
        ("Portal_L8_PA_Delta_Norte", (-2.6, 32.15, 5.95), (90.0, 0.0, 180.0), 3.6, 1.8),
        ("Portal_L8_PA_Eco_Norte", (-10.6, 31.85, 5.95), (90.0, 0.0, 180.0), 4.2, 1.8),
        ("Portal_L8_PA_Coord_Sur", (-20.0, 6.20, 5.95), (90.0, 0.0, 0.0), 3.8, 1.7),
        ("Portal_L8_PA_Jefatura_Sur", (-25.2, -1.65, 5.95), (90.0, 0.0, 0.0), 2.8, 1.7),
        ("Portal_L8_PB_Pasillo1_Este", (29.8, 15.95, 1.90), (90.0, 0.0, -90.0), 3.2, 2.2),
    ]
    created = 0
    for name, lloc, lrot_deg, sx, sy in extra_specs:
        existing = bpy.data.objects.get(name)
        if existing is not None:
            if existing.type == "LIGHT" and existing.data.type == "AREA":
                _set_portal_flag(existing.data)
            continue
        ld = bpy.data.lights.new(name, type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        _set_portal_flag(ld)
        _enable_mis(ld)
        lo = bpy.data.objects.new(name, ld)
        rot_m = Euler(tuple(math.radians(a) for a in lrot_deg), "XYZ").to_matrix().to_4x4()
        lo.matrix_world = mat_b @ Matrix.Translation(Vector(lloc)) @ rot_m
        col.objects.link(lo)
        created += 1

    return {"fixed_existing": fixed_existing, "created_new": created}


def _upgrade_interior_area_lights() -> dict[str, int]:
    spread_upd = 0
    mis_upd = 0
    temp_upd = 0
    glossy_off = 0

    for cn in INT_COLS:
        col = bpy.data.collections.get(cn)
        if col is None:
            continue
        for o in col.all_objects:
            if o.type != "LIGHT":
                continue
            ld = o.data
            if _enable_mis(ld):
                mis_upd += 1
            if ld.type != "AREA" or _is_portal(ld):
                continue
            if hasattr(ld, "spread"):
                cur_deg = math.degrees(float(ld.spread))
                if cur_deg > 112.0 or cur_deg < 85.0:
                    ld.spread = math.radians(100.0)
                    spread_upd += 1
            nl = o.name.lower()
            # Contraste termico: acentos calidos 3300K en recepcion/auditorio/foseado vs 4000K en aulas/pasillos
            if any(k in nl for k in ("recep", "recp", "auditorio", "foseado", "vestn", "aplique")):
                ld.color = (1.0, 0.88, 0.74)
                temp_upd += 1
            elif any(k in nl for k in ("panel_", "alfa", "bravo", "charlie", "chr", "delta", "eco", "pas", "coord", "jef", "bano")):
                ld.color = (1.0, 0.94, 0.86)
                temp_upd += 1
            # Desactivar visible_glossy en luces de relleno auxiliares para evitar rectangulos falsos en pisos/vidrios
            if any(k in nl for k in ("relleno", "fill", "aux", "panel_l_", "vestn_light", "luz_auditorio")):
                if hasattr(o, "visible_glossy"):
                    o.visible_glossy = False
                    glossy_off += 1

    return {"spread_updated": spread_upd, "mis_enabled": mis_upd, "thermal_updated": temp_upd, "visible_glossy_disabled": glossy_off}


def _apply_pa_micro_disorder() -> dict[str, Any]:
    rng = random.Random(20261229)
    pa_col = bpy.data.collections.get("M1_PA_Planta_Alta_Integrada")
    jittered = 0
    if pa_col is not None:
        for o in sorted(pa_col.all_objects, key=lambda x: x.name):
            if o.get("iuac_l8_jittered"):
                continue
            if o.animation_data and o.animation_data.action:
                continue
            nm = o.name
            nl = nm.lower()
            is_desk_or_chair_root = (
                ("pupitre" in nl or ("silla" in nl and o.type == "EMPTY"))
                and any(aula in nl for aula in ("alfa", "bravo", "charlie", "delta", "eco", "chr"))
            )
            if not is_desk_or_chair_root:
                continue
            o.rotation_euler.z += math.radians(rng.uniform(-2.5, 2.5))
            o.location.x += rng.uniform(-0.015, 0.015)
            o.location.y += rng.uniform(-0.015, 0.015)
            o["iuac_l8_jittered"] = True
            jittered += 1

    # Variacion Object Info -> Random (HSV Value 0.94..1.06, Sat 0.92..1.08) en maderas/tapices de pupitres PA
    mats_varied: list[str] = []
    for mat in bpy.data.materials:
        if mat.name in LOCKED_MATERIALS or not mat.use_nodes or not mat.node_tree:
            continue
        nl = mat.name.lower()
        if not any(k in nl for k in ("pa_madera_pupitre", "pa_tope_pupitre", "pa_silla", "pupitre")):
            continue
        nt = mat.node_tree
        if nt.nodes.get("IUAC_L8_DeskRndHSV") is not None:
            continue
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        bx, by = bsdf.location.x, bsdf.location.y
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        oi.name = "IUAC_L8_DeskObjInfo"
        oi.location = (bx - 660, by + 320)
        mr_v = nt.nodes.new("ShaderNodeMapRange")
        mr_v.name = "IUAC_L8_DeskRndV"
        mr_v.clamp = True
        mr_v.inputs["To Min"].default_value = 0.94
        mr_v.inputs["To Max"].default_value = 1.06
        mr_v.location = (bx - 460, by + 380)
        mr_s = nt.nodes.new("ShaderNodeMapRange")
        mr_s.name = "IUAC_L8_DeskRndS"
        mr_s.clamp = True
        mr_s.inputs["To Min"].default_value = 0.92
        mr_s.inputs["To Max"].default_value = 1.08
        mr_s.location = (bx - 460, by + 220)
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.name = "IUAC_L8_DeskRndHSV"
        hsv.location = (bx - 240, by + 300)
        bc_in = bsdf.inputs["Base Color"]
        if bc_in.is_linked:
            nt.links.new(bc_in.links[0].from_socket, hsv.inputs["Color"])
        else:
            hsv.inputs["Color"].default_value = tuple(bc_in.default_value)
        nt.links.new(oi.outputs["Random"], mr_v.inputs["Value"])
        nt.links.new(oi.outputs["Random"], mr_s.inputs["Value"])
        nt.links.new(mr_v.outputs["Result"], hsv.inputs["Value"])
        nt.links.new(mr_s.outputs["Result"], hsv.inputs["Saturation"])
        nt.links.new(hsv.outputs["Color"], bc_in)
        mats_varied.append(mat.name)

    return {"pa_desks_jittered": jittered, "mats_varied": mats_varied}


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Iluminacion fisica y micro-desorden PA L8.")
    ap.add_argument("--output", default="")
    ap.add_argument("--report-json", default="")
    args = ap.parse_args(argv)

    t0 = time.time()
    in_path = Path(bpy.data.filepath).resolve() if bpy.data.filepath else None
    out_path = Path(args.output).resolve() if args.output else in_path
    if out_path is None:
        raise RuntimeError("Se requiere --output o un archivo .blend abierto.")

    w_res = _upgrade_world_and_sun()
    p_res = _fix_and_complete_portals()
    l_res = _upgrade_interior_area_lights()
    d_res = _apply_pa_micro_disorder()

    saved = safe_save_blend(bpy, out_path, compress=True)
    rep = {
        "output_blend": str(saved),
        "blender_version": bpy.app.version_string,
        "elapsed_s": round(time.time() - t0, 2),
        "world_and_sun": w_res,
        "portals": p_res,
        "interior_lights": l_res,
        "pa_micro_disorder": d_res,
    }
    if args.report_json:
        rp = Path(args.report_json).resolve()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[L8_LIGHT] OK -> {saved.name} | portals_fixed={p_res['fixed_existing']} "
        f"new={p_res['created_new']} | spread={l_res['spread_updated']} mis={l_res['mis_enabled']} "
        f"pa_jitter={d_res['pa_desks_jittered']} | {rep['elapsed_s']}s",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
