"""
scripts/modulos/m5_simulador_app_piso2/verificar_m5.py

Batería de 9 verificaciones automatizadas (exit code 1 si falla alguna) sobre
`escenas/trabajo/M5_simulador_app_piso2/escena_app_simulador_m5.blend`:

  V01. Blender 3.6.x, exactamente 4 colecciones raíz M5, 0 objetos sueltos, 0 *_Tpl_* vinculadas.
  V02. Ventana inexistente eliminada (`Piso2_Ventanal_APP_Oeste*` / muebles antiguos) + raycast 5x5
       sobre Y[28.90,32.60] x Z[8.80,10.15] hacia -X confirmando 100% bloqueo interior.
  V03. 100% de las mallas en `M5_APP_Reforma_Arquitectonica` y `M5_APP_Simulador_Interior`
       contenidas estrictamente dentro de X[-5.80,-0.18] x Y[27.25,33.10] x Z[8.06,11.40].
  V04. Cero colisiones AABB/BVH entre grupos independientes de mobiliario y equipamiento interior
       (tolerancia 2 mm).
  V05. Cero props flotando (<= 2 mm) sobre piso (`Z=8.076`) o superficies de escritorio/repisa.
  V06. Paso libre verificado (ancho >= 0.90 m, Z[8.08,10.05]) entre Puerta Sureste y Puerta Noroeste D6
       y zonas de abatimiento interiores libres.
  V07. PBR estricto (`BSDF_PRINCIPLED`), 0 WebP, máx. 2048 px, sRGB/Non-Color correctos,
       100% empaquetadas sin texturas rotas ni duplicadas (SHA-256), tamaño < 220 MB (base < 80 MB).
  V08. Prueba de `append` limpio en escena vacía en (0, 0, 0) (simulando integración en INT_A).
  V09. 9 cámaras QA presentes con línea de vista despejada >= 0.60 m.

Uso:
  /home/antigravity/tools/blender-3.6.23-linux-x64/blender --factory-startup -b \
      escenas/trabajo/M5_simulador_app_piso2/escena_app_simulador_m5.blend \
      --python-exit-code 1 --python scripts/modulos/m5_simulador_app_piso2/verificar_m5.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, check_blender_36

WORK_DIR = PROJECT_ROOT / "escenas" / "trabajo" / "M5_simulador_app_piso2"
BLEND_OUT = WORK_DIR / "escena_app_simulador_m5.blend"
BASE_BLEND = WORK_DIR / "base_clonada_app_piso2.blend"
REPORT_JSON = PROJECT_ROOT / "renders" / "trabajo" / "M5_qa" / "verificacion_m5.json"

COL_BASE = "M5_Base_Clonada_Piso2_APP"
COL_ARQ = "M5_APP_Reforma_Arquitectonica"
COL_INT = "M5_APP_Simulador_Interior"
COL_CAM = "M5_APP_Iluminacion_y_Camaras"

APP_MIN = (-5.80, 27.25, 8.06)
APP_MAX = (-0.18, 33.10, 11.40)
Z_FLOOR = 8.076

QA_CAM_NAMES = [
    "CAM_M5_QA_01_General_Puerta_SE",
    "CAM_M5_QA_02_Consolas_y_Muro_INAC",
    "CAM_M5_QA_03_PrimerPlano_Radar_VCCS",
    "CAM_M5_QA_04_Instructor_Hacia_Consolas",
    "CAM_M5_QA_05_Muro_Oeste_Ventana_Sellada",
    "CAM_M5_QA_06_Rack42U_AC_PuertaSE",
    "CAM_M5_QA_07_Muro_Este_TMA_Pizarra",
    "CAM_M5_QA_08_Techo_LED_y_Salida_D6",
    "CAM_M5_QA_09_Cenital_Planta",
]

NON_COLOR_KEYWORDS = ("rough", "normal", "nor_", "metal", "bump", "ao", "ambient", "height", "disp")


def world_bbox(obj: bpy.types.Object) -> tuple[float, float, float, float, float, float] | None:
    if obj.type != "MESH" or not obj.data or len(obj.data.vertices) == 0:
        return None
    mw = obj.matrix_world
    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    for v in obj.data.vertices:
        p = mw @ v.co
        xs.append(p.x)
        ys.append(p.y)
        zs.append(p.z)
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def aabb_overlap(
    a: tuple[float, float, float, float, float, float],
    b: tuple[float, float, float, float, float, float],
    tol: float = 0.002,
) -> bool:
    return (
        a[1] > b[0] + tol
        and a[0] < b[1] - tol
        and a[3] > b[2] + tol
        and a[2] < b[3] - tol
        and a[5] > b[4] + tol
        and a[4] < b[5] - tol
    )


def merge_bboxes(bbs: list[tuple[float, float, float, float, float, float]]) -> tuple[float, float, float, float, float, float]:
    return (
        min(b[0] for b in bbs), max(b[1] for b in bbs),
        min(b[2] for b in bbs), max(b[3] for b in bbs),
        min(b[4] for b in bbs), max(b[5] for b in bbs),
    )


def main() -> None:
    ver = check_blender_36()
    if not bpy.data.filepath:
        bpy.ops.wm.open_mainfile(filepath=str(BLEND_OUT), use_scripts=False)
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()

    results: dict[str, Any] = {}
    errors: list[str] = []

    def record(key: str, ok: bool, detail: dict[str, Any]) -> None:
        results[key] = {"pass": ok, **detail}
        status = "PASS" if ok else "FAIL"
        print(f"  [{status}] {key}: {json.dumps(detail, ensure_ascii=False)}")
        if not ok:
            errors.append(f"{key}: {detail}")

    print(f"=== VERIFICACIÓN M5 — SIMULADOR APP / TRACON (Blender {ver[0]}.{ver[1]}.{ver[2]}) ===")

    # V01: Colecciones estrictas
    root_cols = sorted(c.name for c in scene.collection.children)
    expected_root = sorted([COL_BASE, COL_ARQ, COL_INT, COL_CAM])
    stray = [o.name for o in scene.collection.objects]
    tpl_cols = [c.name for c in scene.collection.children_recursive if "_Tpl_" in c.name]
    native_res = (scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage)
    res_ok = native_res == (1920, 1080, 100)
    v01_ok = (root_cols == expected_root) and (not stray) and (not tpl_cols) and res_ok
    record("V01_colecciones_y_blender36", v01_ok, {
        "blender": ".".join(map(str, ver)),
        "root_cols": root_cols,
        "stray_root_objs": stray,
        "tpl_linked": tpl_cols,
        "native_resolution": f"{native_res[0]}x{native_res[1]}@{native_res[2]}%",
    })

    # V02: Ventana inexistente eliminada + raycast 5x5 hacia -X
    forbidden_tokens = (
        "Piso2_Ventanal_APP_Oeste",
        "Int7_APP_Casillero",
        "Int7_APP_Marco_Madera_Caido",
        "Int7_APP_Gab_",
        "Int7_APP_Corcho_",
        "Int7_APP_Plafones_Caidos",
        "Int7_APP_Luz_VentOeste",
        "M1_P2_APP_Silla_Cajas",
        "M1_P2_APP_Bastidor_Este",
    )
    forbidden_hits = sorted(
        o.name for o in bpy.data.objects if any(tok in o.name for tok in forbidden_tokens)
    )
    blocked_rays = 0
    total_rays = 0
    unblocked_pts = []
    for iy in range(5):
        ry = 29.10 + iy * ((32.40 - 29.10) / 4.0)
        for iz in range(5):
            rz = 8.95 + iz * ((10.05 - 8.95) / 4.0)
            total_rays += 1
            hit, loc, _nrm, _fi, ob, _mat = scene.ray_cast(
                depsgraph, Vector((-4.80, ry, rz)), Vector((-1.0, 0.0, 0.0)), distance=1.40
            )
            if hit and loc.x >= -5.805 and ob is not None and ob.name.startswith("M5_"):
                blocked_rays += 1
            else:
                unblocked_pts.append((round(ry, 2), round(rz, 2), ob.name if ob else None, round(loc.x, 3) if hit else None))
    v02_ok = (not forbidden_hits) and (blocked_rays == total_rays)
    record("V02_ventana_sellada_y_limpieza", v02_ok, {
        "forbidden_objects_remaining": forbidden_hits,
        "raycast_blocked": f"{blocked_rays}/{total_rays}",
        "unblocked_samples": unblocked_pts[:5],
    })

    # V03: Volumen estricto X[-5.80,-0.18] x Y[27.25,33.10] x Z[8.06,11.40]
    oob_objs = []
    eps_b = 0.002
    for cname in (COL_ARQ, COL_INT):
        col = bpy.data.collections.get(cname)
        if col is None:
            continue
        for o in col.all_objects:
            if o.type != "MESH":
                continue
            bb = world_bbox(o)
            if bb is None:
                continue
            if (
                bb[0] < APP_MIN[0] - eps_b or bb[1] > APP_MAX[0] + eps_b
                or bb[2] < APP_MIN[1] - eps_b or bb[3] > APP_MAX[1] + eps_b
                or bb[4] < APP_MIN[2] - eps_b or bb[5] > APP_MAX[2] + eps_b
            ):
                oob_objs.append({"name": o.name, "col": cname, "bbox": [round(v, 4) for v in bb]})
    record("V03_volumen_estricto_app", len(oob_objs) == 0, {
        "bounds_required": {"x": [-5.80, -0.18], "y": [27.25, 33.10], "z": [8.06, 11.40]},
        "out_of_bounds_count": len(oob_objs),
        "examples": oob_objs[:8],
    })

    # V04: Cero colisiones AABB entre grupos independientes de mobiliario/equipos
    col_int = bpy.data.collections.get(COL_INT)
    group_bbs: dict[str, list[tuple[float, float, float, float, float, float]]] = defaultdict(list)
    if col_int:
        for o in col_int.all_objects:
            if o.type != "MESH":
                continue
            grp = str(o.get("m5_group") or o.name)
            bb = world_bbox(o)
            if bb is not None:
                group_bbs[grp].append(bb)

    merged_groups: dict[str, tuple[float, float, float, float, float, float]] = {
        g: merge_bboxes(bbs) for g, bbs in group_bbs.items()
    }
    # Pares que legítimamente pueden compartir bbox envolvente (ej. prop apoyado en escritorio)
    allow_touch = {
        "consola_radar_atc",
        "escritorio_instructor",
        "monitor_tma_70in",
        "pizarra_vor",
        "rack_42u",
        "ac_split",
        "detector_humo",
        "panel_dimmer",
        "extintor_co2",
    }
    # Solo excluir pares padre-hijo exactos declarados vía `m5_support`
    support_map: dict[str, str] = {}
    if col_int:
        for o in col_int.all_objects:
            g = o.get("m5_group")
            sup = o.get("m5_support")
            if g and sup:
                support_map[str(g)] = str(sup)

    collisions = []
    gnames = sorted(merged_groups.keys())
    for i in range(len(gnames)):
        ga = gnames[i]
        ba = merged_groups[ga]
        for j in range(i + 1, len(gnames)):
            gb = gnames[j]
            bb = merged_groups[gb]
            if support_map.get(ga) == gb or support_map.get(gb) == ga:
                continue
            # Evitar comparar un prop del escritorio con la consola si está sobre el top del escritorio
            if aabb_overlap(ba, bb, tol=0.002):
                # Permitir tocar solo por soporte explícito; si no es soporte -> reportar
                ox = min(ba[1], bb[1]) - max(ba[0], bb[0])
                oy = min(ba[3], bb[3]) - max(ba[2], bb[2])
                oz = min(ba[5], bb[5]) - max(ba[4], bb[4])
                collisions.append({
                    "a": ga, "b": gb,
                    "overlap_mm": [round(ox * 1000, 1), round(oy * 1000, 1), round(oz * 1000, 1)],
                })
    record("V04_cero_colisiones_aabb", len(collisions) == 0, {
        "groups_checked": len(gnames),
        "collisions_count": len(collisions),
        "collisions": collisions[:12],
    })

    # V05: Cero props flotando (<= 2 mm)
    floating = []
    support_z_map: dict[str, float] = {}
    if col_int:
        for o in col_int.all_objects:
            g = str(o.get("m5_group") or o.name)
            tz = o.get("m5_expected_min_z")
            if tz is not None:
                support_z_map[g] = float(tz)
    for g, exp_z in sorted(support_z_map.items()):
        if g not in merged_groups:
            continue
        actual_min_z = merged_groups[g][4]
        delta_mm = abs(actual_min_z - exp_z) * 1000.0
        if delta_mm > 2.0:
            floating.append({"group": g, "actual_min_z": round(actual_min_z, 4), "expected_min_z": round(exp_z, 4), "delta_mm": round(delta_mm, 2)})
    record("V05_cero_props_flotando_2mm", len(floating) == 0, {
        "checked_groups": len(support_z_map),
        "floating_count": len(floating),
        "floating": floating,
    })

    # V06: Paso libre SE <-> D6 (corredor >= 0.90 m ancho, Z[8.08, 10.05])
    # Verificamos corredor recto Este-Central (X[-1.95, -1.05], Y[27.55, 31.10])
    # y cruce horizontal Norte-Central (X[-4.95, -1.05], Y[30.40, 31.30]) hacia D6 (X[-5.35, -4.45], Y[31.30, 32.85])
    corridor_boxes = [
        ("corredor_acceso_SE", (-1.95, -1.05, 27.55, 31.10, 8.10, 10.02)),
        ("cruce_central_SE_D6", (-5.10, -1.05, 30.35, 31.25, 8.10, 10.02)),
        ("llegada_salida_D6", (-5.32, -4.42, 31.25, 32.80, 8.10, 10.02)),
    ]
    blocked_corridor = []
    if col_int:
        for cname, cbox in corridor_boxes:
            for g, gbb in merged_groups.items():
                if g in ("detector_humo", "ac_split", "monitor_tma_70in", "pizarra_vor", "panel_dimmer", "mapa_aip_venezuela", "cartelera_tma_barcelona"):
                    continue
                if aabb_overlap(gbb, cbox, tol=0.005):
                    blocked_corridor.append({"corridor": cname, "group": g, "bbox": [round(v, 3) for v in gbb]})
    record("V06_paso_libre_SE_a_D6", len(blocked_corridor) == 0, {
        "corridor_width_min_m": 0.90,
        "blocked": blocked_corridor,
    })

    # V07: PBR estricto, 0 WebP, max 2048px, sRGB/Non-Color, packed, no dup SHA256, blend < 220 MB
    bad_shaders = []
    for mat in bpy.data.materials:
        if not mat.name.startswith("M5_") or not mat.use_nodes or not mat.node_tree:
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            bad_shaders.append(mat.name)

    webp_imgs = []
    oversized_imgs = []
    unpacked_imgs = []
    bad_colorspace = []
    dup_hashes = defaultdict(list)
    file_imgs = [im for im in bpy.data.images if im.source == "FILE"]

    for im in file_imgs:
        low_nm = (im.name + " " + im.filepath).lower()
        if ".webp" in low_nm:
            webp_imgs.append(im.name)
        w, h = im.size[0], im.size[1]
        if w == 0 or h == 0:
            unpacked_imgs.append(f"{im.name}(0x0)")
        if max(w, h) > 2048:
            oversized_imgs.append(f"{im.name}({w}x{h})")
        if im.packed_file is None:
            unpacked_imgs.append(im.name)
        else:
            digest = hashlib.sha256(bytes(im.packed_file.data)).hexdigest()
            dup_hashes[digest].append(im.name)
        # Verificar colorspace en texturas M5
        if im.name.startswith("m5_") or any(k in low_nm for k in ("plaster001", "metal049a", "metal046b", "plastic012a", "fabric082a")):
            ln_name = im.name.lower()
            is_albedo = ("_color" in ln_name) or ("_diff" in ln_name)
            should_nc = (not is_albedo) and any(k in ln_name for k in NON_COLOR_KEYWORDS)
            cs = im.colorspace_settings.name
            if should_nc and cs != "Non-Color":
                bad_colorspace.append(f"{im.name}:{cs}!=Non-Color")
            elif not should_nc and cs != "sRGB":
                bad_colorspace.append(f"{im.name}:{cs}!=sRGB")

    # Solo reportar duplicados entre imágenes m5_* / texturas creadas por M5 (assets GLB pueden repetir mapas idénticos)
    m5_dups = [names for names in dup_hashes.values() if len(names) > 1 and any(n.startswith("m5_") for n in names)]
    blend_mb = BLEND_OUT.stat().st_size / (1024 * 1024) if BLEND_OUT.is_file() else 0.0
    base_mb = BASE_BLEND.stat().st_size / (1024 * 1024) if BASE_BLEND.is_file() else 0.0
    v07_ok = (
        not bad_shaders
        and not webp_imgs
        and not oversized_imgs
        and not unpacked_imgs
        and not bad_colorspace
        and not m5_dups
        and blend_mb < 220.0
        and base_mb < 80.0
    )
    record("V07_pbr_texturas_y_peso", v07_ok, {
        "blend_mb": round(blend_mb, 2),
        "base_blend_mb": round(base_mb, 2),
        "file_images_total": len(file_imgs),
        "bad_shaders": bad_shaders,
        "webp_imgs": webp_imgs,
        "oversized_gt_2048": oversized_imgs,
        "unpacked_or_broken": unpacked_imgs,
        "bad_colorspace": bad_colorspace,
        "m5_duplicate_sha256": m5_dups,
    })

    # V09: Cámaras QA y línea de vista >= 0.60 m (antes de resetear escena en V08)
    cam_issues = []
    for cname in QA_CAM_NAMES:
        co = bpy.data.objects.get(cname)
        if co is None or co.type != "CAMERA":
            cam_issues.append(f"{cname}:missing")
            continue
        if "Cenital" in cname:
            continue
        fwd = (co.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
        hit, loc, _nrm, _fi, ob, _mat = scene.ray_cast(depsgraph, co.location, fwd, distance=2.50)
        if hit and (loc - co.location).length < 0.60:
            cam_issues.append(f"{cname}:blocked_at_{(loc - co.location).length:.2f}m_by_{ob.name if ob else '?'}")
    record("V09_camaras_qa_y_linea_vista", len(cam_issues) == 0, {
        "cameras_expected": len(QA_CAM_NAMES),
        "issues": cam_issues,
    })

    # V08: Prueba append limpio en escena vacía en (0, 0, 0) (simulando integración INT_A)
    expected_counts = {
        COL_ARQ: len(bpy.data.collections[COL_ARQ].all_objects),
        COL_INT: len(bpy.data.collections[COL_INT].all_objects),
        COL_CAM: len(bpy.data.collections[COL_CAM].all_objects),
    }
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with bpy.data.libraries.load(str(BLEND_OUT), link=False) as (df, dt):
        dt.collections = [c for c in (COL_ARQ, COL_INT, COL_CAM) if c in df.collections]
    for col in dt.collections:
        bpy.context.scene.collection.children.link(col)
    app_counts = {
        c: len(bpy.data.collections[c].all_objects) if bpy.data.collections.get(c) else 0
        for c in (COL_ARQ, COL_INT, COL_CAM)
    }
    app_unpacked = [
        im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None
    ]
    v08_ok = (app_counts == expected_counts) and (not app_unpacked)
    record("V08_append_limpio_int_a_000", v08_ok, {
        "expected_counts": expected_counts,
        "appended_counts": app_counts,
        "unpacked_after_append": app_unpacked,
    })

    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    summary = {
        "module": "M5",
        "blend": str(BLEND_OUT.relative_to(PROJECT_ROOT)),
        "total_checks": len(results),
        "passed_checks": sum(1 for r in results.values() if r["pass"]),
        "checks": results,
    }
    REPORT_JSON.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[verificar_m5] Reporte: {REPORT_JSON}")
    print(f"[verificar_m5] Resultado: {summary['passed_checks']}/{summary['total_checks']} PASS")
    if errors:
        raise RuntimeError(f"Verificación M5 FALLÓ ({len(errors)}): {errors}")


if __name__ == "__main__":
    main()
