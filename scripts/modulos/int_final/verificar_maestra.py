"""
scripts/modulos/int_final/verificar_maestra.py

Suite de verificación automática (F01..F10) para la misión INT_FINAL:
  - escenas/trabajo/00_integracion_final/escena_edificio_iuac_m1_m2.blend
  - escenas/trabajo/00_integracion_final/escena_maestra_svbc_iuac_completa.blend
  - escenas/trabajo/00_integracion_final/escena_maestra_svbc_iuac_linked.blend

Genera JSON estructurado en:
  04_Trabajo en equipo/00_Integracion_Final/verificacion_maestra.json

Uso:
    blender -b --python-exit-code 1 --python scripts/modulos/int_final/verificar_maestra.py
    blender -b --python-exit-code 1 --python scripts/modulos/int_final/verificar_maestra.py -- --check-drive
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parents[2]
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(SCRIPT_DIR.parent))

INT_A_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_edificio_iuac_m1_m2.blend"
INT_B_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_mapa_svbc_m3_m4.blend"
COMPLETA_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_maestra_svbc_iuac_completa.blend"
LINKED_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_maestra_svbc_iuac_linked.blend"
M1_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M1_ensamblaje_edificio" / "escena_edificio_completo_m1.blend"
M2_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M2_torre_control_twr" / "escena_twr_interior_m2.blend"
M5_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M5_simulador_app_piso2" / "escena_app_simulador_m5.blend"
M5_EXCL_JSON = PROJECT_ROOT / "escenas" / "trabajo" / "M5_simulador_app_piso2" / "excluded_objects_m5.json"
QA_DIR = PROJECT_ROOT / "renders" / "trabajo" / "00_integracion_final"
OUT_JSON = PROJECT_ROOT / "04_Trabajo en equipo" / "00_Integracion_Final" / "verificacion_maestra.json"

EXPECTED_SOURCE_SIZES = {
    "int_b": 807063128,
    "m1": 740098903,
    "m2": 153314423,
    "m5": 151448662,
}

# IDs Drive para --check-drive
DRIVE_INT_FINAL_CHECKS = [
    ("11maXr_nUsXMUfgwHq3KqtR2o5Q1Aqojj", "escena_edificio_iuac_m1_m2.blend"),
    ("11maXr_nUsXMUfgwHq3KqtR2o5Q1Aqojj", "escena_maestra_svbc_iuac_completa.blend"),
    ("11maXr_nUsXMUfgwHq3KqtR2o5Q1Aqojj", "escena_maestra_svbc_iuac_linked.blend"),
    ("1nUl0aH1UgHjr1-VnqN_KciEElCQ6FhkT", "reporte_int_final.md"),
    ("1nUl0aH1UgHjr1-VnqN_KciEElCQ6FhkT", "verificacion_maestra.json"),
    ("1nUl0aH1UgHjr1-VnqN_KciEElCQ6FhkT", "calibracion_int_final.json"),
]


def _parse_args() -> argparse.Namespace:
    args_list = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Verificador INT_FINAL (F01..F10).")
    p.add_argument("--check-drive", action="store_true")
    p.add_argument("--blend", default=str(COMPLETA_BLEND))
    p.add_argument("--skip-linked-open", action="store_true")
    return p.parse_args(args_list)


def _is_zstd_blend(path: Path) -> bool:
    if not path.is_file():
        return False
    hdr = path.read_bytes()[:4]
    return hdr == b"\x28\xb5\x2f\xfd"


def _vm_peak_mb() -> float:
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmPeak:"):
                return round(int(line.split()[1]) / 1024.0, 1)
    except Exception:
        pass
    return -1.0


def _load_m5_excluded() -> list[str]:
    d = json.loads(M5_EXCL_JSON.read_text(encoding="utf-8"))
    s = set()
    for k in ("excluded_window_inexistente_in_fachada360", "excluded_int7_app_legacy_in_fachada360", "m1_objects_to_hide_in_int_a"):
        s.update(d.get(k, []))
    return sorted(s)


def _drive_ls_names(folder_id: str) -> set[str]:
    res = subprocess.run(["gdrive", "readonly", "ls", folder_id], capture_output=True, text=True)
    if res.returncode != 0:
        return set()
    names = set()
    for line in res.stdout.splitlines()[2:]:
        parts = line.split()
        if len(parts) >= 2:
            names.add(parts[1])
    return names


def main() -> None:
    import math
    import bpy
    from mathutils import Vector
    from _common import check_blender_36, get_bsdf

    args = _parse_args()
    ver = check_blender_36()
    completa_path = Path(args.blend).resolve()
    assert completa_path.is_file(), f"Falta {completa_path}"

    checks: list[dict[str, Any]] = []

    def rec(cid: str, title: str, ok: bool, detail: dict[str, Any]) -> None:
        checks.append({"id": cid, "title": title, "pass": bool(ok), "detail": detail})
        print(f"[{cid}] {'PASS' if ok else 'FAIL'} — {title}: {detail}")

    # F01: Entorno, entradas inmutables, resolución nativa 1920x1080, zstd
    src_sizes = {
        "int_b": INT_B_BLEND.stat().st_size if INT_B_BLEND.is_file() else -1,
        "m1": M1_BLEND.stat().st_size if M1_BLEND.is_file() else -1,
        "m2": M2_BLEND.stat().st_size if M2_BLEND.is_file() else -1,
        "m5": M5_BLEND.stat().st_size if M5_BLEND.is_file() else -1,
    }
    sources_ok = all(src_sizes[k] == EXPECTED_SOURCE_SIZES[k] for k in EXPECTED_SOURCE_SIZES)
    zstd_ok = {
        "int_a": _is_zstd_blend(INT_A_BLEND),
        "completa": _is_zstd_blend(completa_path),
        "linked": _is_zstd_blend(LINKED_BLEND),
    }

    bpy.ops.wm.open_mainfile(filepath=str(completa_path), use_scripts=False)
    scn = bpy.context.scene
    res_ok = scn.render.resolution_x == 1920 and scn.render.resolution_y == 1080 and scn.render.resolution_percentage == 100
    f01_ok = ver[:2] == (3, 6) and sources_ok and all(zstd_ok.values()) and res_ok
    rec("F01", "Blender 3.6.23, entradas inmutables, 1080p nativa y zstd", f01_ok, {
        "blender": f"{ver[0]}.{ver[1]}.{ver[2]}",
        "sources_ok": sources_ok,
        "src_sizes": src_sizes,
        "zstd": zstd_ok,
        "res": [scn.render.resolution_x, scn.render.resolution_y, scn.render.resolution_percentage],
        "sizes_mb": {
            "int_a": round(INT_A_BLEND.stat().st_size / (1024 * 1024), 2) if INT_A_BLEND.is_file() else -1,
            "completa": round(completa_path.stat().st_size / (1024 * 1024), 2),
            "linked": round(LINKED_BLEND.stat().st_size / (1024 * 1024), 2) if LINKED_BLEND.is_file() else -1,
        },
    })

    # Transform helpers
    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None, "Falta INT_FINAL_Edificio_IUAC_Root"
    tx, ty, tz = root.location.x, root.location.y, root.location.z
    rot_z_deg = math.degrees(root.rotation_euler.z)

    def svbc_to_f360(sx: float, sy: float) -> tuple[float, float]:
        r = math.radians(-rot_z_deg)
        c, s = math.cos(r), math.sin(r)
        dx, dy = sx - tx, sy - ty
        return c * dx - s * dy, s * dx + c * dy

    def in_building(lx: float, ly: float, margin: float = 0.0) -> bool:
        boxes = [
            (-55.5, 29.8, 0.0, 46.2),
            (-7.0, 0.8, -5.8, 0.5),
            (-27.8, -6.0, -20.6, 0.4),
        ]
        return any((x0 - margin) <= lx <= (x1 + margin) and (y0 - margin) <= ly <= (y1 + margin) for x0, x1, y0, y1 in boxes)

    # F02: 0 árboles/props M4 dentro de INT_A y Terminal_2/Ant_1 ocultos
    intb_hidden_check = {}
    for nm in ("Terminal_2", "Ant_1", "4ltclstr", "4ltclstr_01", "4ltclstr_03", "AM_US_Navy_Flag_01"):
        ob = bpy.data.objects.get(nm)
        intb_hidden_check[nm] = (ob is None) or (ob.hide_render and ob.hide_viewport)
    m4_intrusions = []
    for col_nm in ("M4_SVBC_Vegetacion_Entorno_IUAC", "M4_SVBC_Detalles_Prioritarios"):
        c_m4 = bpy.data.collections.get(col_nm)
        if not c_m4:
            continue
        for ob in c_m4.all_objects:
            if ob.hide_render or ob.name.startswith("M4_Edif_"):
                continue
            p = ob.matrix_world.translation
            lx, ly = svbc_to_f360(p.x, p.y)
            if in_building(lx, ly, margin=1.0):
                m4_intrusions.append(ob.name)
    f02_ok = all(intb_hidden_check.values()) and len(m4_intrusions) == 0
    rec("F02", "0 árboles/props M4 dentro del edificio y Terminal_2/Ant_1 ocultos", f02_ok, {
        "intb_hidden_ok": intb_hidden_check,
        "m4_intrusions": m4_intrusions,
    })

    # F03: 0 Z-fighting suelo/acera/plataforma en zona edificio/estacionamiento
    horz_surfaces = []
    for nm in (
        "M4_Terreno_Ortofoto_IUAC_z19",
        "SVBC_Plataformas_Aprons",
        "Asfalto_Explanada_Frontal_Este",
        "Asfalto_Explanada_Guardia_Oeste",
        "Asfalto_Lotes_Oeste_y_Perimetral",
        "Acera_Frontal_IUAC",
        "Acera_Frontal_Guardia",
        "Acera_Acceso_BAER",
        "INT_FINAL_Zocalo_Fundacion",
    ):
        ob = bpy.data.objects.get(nm)
        if ob is None or ob.hide_render or ob.type != "MESH":
            continue
        cs = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        horz_surfaces.append((nm, max(p.z for p in cs)))
    z_conflicts = []
    for i in range(len(horz_surfaces)):
        for j in range(i + 1, len(horz_surfaces)):
            n1, z1 = horz_surfaces[i]
            n2, z2 = horz_surfaces[j]
            # Acera_Frontal_* son losas paralelas separadas en XY, ignorar entre sí
            if n1.startswith("Acera_") and n2.startswith("Acera_"):
                continue
            if abs(z1 - z2) < 0.0015:
                z_conflicts.append((n1, round(z1, 4), n2, round(z2, 4)))
    rec("F03", "Separación Z sin coplanaridad (0 Z-fighting suelo/acera/apron)", len(z_conflicts) == 0, {
        "surfaces_top_z": {n: round(z, 4) for n, z in horz_surfaces},
        "z_conflicts": z_conflicts,
    })

    # F04: 1 única luz SUN (Sol_SVBC_Barcelona), World INT_B y Fill_Cabina_TWR apagado
    suns = [o.name for o in bpy.data.objects if o.type == "LIGHT" and o.data.type == "SUN" and not o.hide_render]
    lf = bpy.data.objects.get("Fill_Cabina_TWR_Interior")
    lf_off = (lf is None) or (lf.data.energy == 0.0 and lf.hide_render and lf.hide_viewport)
    world_ok = scn.world is not None and scn.world.name == "SVBC_Daylight_World"
    rec("F04", "Sol único, World INT_B y Fill_Cabina_TWR apagado", suns == ["Sol_SVBC_Barcelona"] and world_ok and lf_off, {
        "active_suns": suns,
        "world": scn.world.name if scn.world else None,
        "legacy_twr_fill_off": lf_off,
    })

    # F05: 0 objetos de excluded_objects_m5.json visibles + M5 y M2 íntegros sin clones base
    excl_names = _load_m5_excluded()
    visible_excl = []
    lit_excl = []
    for nm in excl_names:
        ob = bpy.data.objects.get(nm)
        if ob is None:
            continue
        if not ob.hide_render or not ob.hide_viewport:
            visible_excl.append(nm)
        if ob.type == "LIGHT" and ob.data.energy > 0.0:
            lit_excl.append((nm, ob.data.energy))
    m5_arq = bpy.data.collections.get("M5_APP_Reforma_Arquitectonica")
    m5_int = bpy.data.collections.get("M5_APP_Simulador_Interior")
    m5_cam = bpy.data.collections.get("M5_APP_Iluminacion_y_Camaras")
    clones_absent = (
        bpy.data.collections.get("M5_Base_Clonada_Piso2_APP") is None
        and bpy.data.collections.get("M2_Base_Clonada_Fachada360_Piso3_TWR") is None
        and bpy.data.collections.get("M6_Base_Contexto_Fachada_PB") is None
    )
    m6_pb = bpy.data.collections.get("M6_PB_RAO_Corregido")
    m1_pb = bpy.data.collections.get("M1_PB_Ala_Este_Integrada")
    pb_col_name = "M6_PB_RAO_Corregido" if m6_pb is not None else ("M1_PB_Ala_Este_Integrada" if m1_pb is not None else "NONE")
    pb_col_obj = m6_pb if m6_pb is not None else m1_pb
    pb_objs = len(pb_col_obj.all_objects) if pb_col_obj is not None else 0
    f05_ok = (
        len(visible_excl) == 0
        and len(lit_excl) == 0
        and m5_arq is not None and len(m5_arq.all_objects) >= 108
        and m5_int is not None and len(m5_int.all_objects) == 395
        and m5_cam is not None and len(m5_cam.all_objects) == 21
        and clones_absent
        and pb_objs > 0
    )
    rec("F05", "126 excluidos M5 ocultos + colecciones M5/PB completas sin clones", f05_ok, {
        "excl_checked": len(excl_names),
        "visible_excl": visible_excl,
        "lit_excl": lit_excl,
        "m5_counts": [len(m5_arq.all_objects) if m5_arq else -1, len(m5_int.all_objects) if m5_int else -1, len(m5_cam.all_objects) if m5_cam else -1],
        "clones_absent": clones_absent,
        "pb_collection": pb_col_name,
        "pb_objs": pb_objs,
    })

    # F06: Texturas 100% empaquetadas, 0 rotas, 0 WebP, 0 dup (SHA-256, colorspace), PBR 3.6
    unpacked = []
    broken = []
    webp = []
    seen_sha: dict[tuple[str, str], str] = {}
    sha_dups = []
    for img in bpy.data.images:
        if img.source != "FILE":
            continue
        if img.name.lower().endswith(".webp") or img.filepath.lower().endswith(".webp"):
            webp.append(img.name)
        if img.packed_file is None:
            unpacked.append(img.name)
        elif not img.packed_file.data:
            broken.append(img.name)
        else:
            d = hashlib.sha256(img.packed_file.data).hexdigest()
            k = (d, img.colorspace_settings.name)
            if k in seen_sha:
                sha_dups.append((img.name, seen_sha[k]))
            else:
                seen_sha[k] = img.name
    # Revisar colorspace de mapas no-color básicos
    cs_errors = []
    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.node_tree:
            continue
        bsdf = get_bsdf(mat)
        if bsdf is None:
            continue
        for sock_nm in ("Roughness", "Metallic", "Normal"):
            s = bsdf.inputs.get(sock_nm)
            if s and s.is_linked:
                for lk in s.links:
                    if lk.from_node.type == "TEX_IMAGE" and lk.from_node.image and lk.from_node.image.colorspace_settings.name != "Non-Color":
                        cs_errors.append((mat.name, sock_nm, lk.from_node.image.name, lk.from_node.image.colorspace_settings.name))
    f06_ok = not unpacked and not broken and not webp and not sha_dups and not cs_errors
    rec("F06", "PBR 3.6, 0 WebP, 0 rotas/sin empaquetar y 0 dup SHA-256+colorspace", f06_ok, {
        "imgs_total": len(bpy.data.images),
        "unpacked": len(unpacked),
        "broken": len(broken),
        "webp": webp,
        "sha_dups": len(sha_dups),
        "sha_dups_sample": sha_dups[:5],
        "cs_errors": cs_errors[:15],
    })

    # F07: Toggle dual TWR (REAL <-> SIMULADOR) + ventana M5 sellada (raycast)
    from ensamblar_maestra_svbc_iuac import set_modo_simulador
    c_real = bpy.data.collections.get("M2_Sim_Estado_REAL")
    c_sim = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
    set_modo_simulador(scn, False)
    r_ok = (c_real and not c_real.hide_render) and (c_sim and c_sim.hide_render)
    set_modo_simulador(scn, True)
    s_ok = (c_real and c_real.hide_render) and (c_sim and not c_sim.hide_render)
    set_modo_simulador(scn, False)

    # Raycast desde exterior Oeste hacia la ventana sellada M5 (en coordenadas SVBC!)
    mw_root = root.matrix_world
    m5_seal_hits = 0
    patch_obj = bpy.data.objects.get("M5_Parche_Exterior_Ventana_Oeste")
    if patch_obj is not None:
        p_inv = patch_obj.matrix_world.inverted()
        dir_w = (mw_root.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
        dir_loc = (p_inv.to_3x3() @ dir_w).normalized()
        for iy in range(5):
            for iz in range(5):
                yy = 28.95 + (32.55 - 28.95) * (iy + 0.5) / 5.0
                zz = 8.85 + (10.10 - 8.85) * (iz + 0.5) / 5.0
                ori_w = mw_root @ Vector((-7.2, yy, zz))
                ok, *_ = patch_obj.ray_cast(p_inv @ ori_w, dir_loc, distance=3.0)
                if ok:
                    m5_seal_hits += 1
    rec("F07", "Toggle dual TWR funcional y ventana Oeste M5 sellada (25/25)", bool(r_ok and s_ok and m5_seal_hits == 25), {
        "real_ok": bool(r_ok),
        "sim_ok": bool(s_ok),
        "m5_patch_present": patch_obj is not None,
        "m5_seal_raycast_hits": f"{m5_seal_hits}/25",
    })

    # F08: Integridad M3 (m3_iter_24) y M4 dentro de INT_FINAL
    slot_m3 = bpy.data.collections.get("00_Slot_Macro_Zona_Deportiva_M3")
    mg = bpy.data.materials.get("M3_Grama_Silvestre")
    grass_ws_ok = bool(
        mg and mg.use_nodes
        and any(n.type == "NEW_GEOMETRY" for n in mg.node_tree.nodes)
        and any(n.type == "TEX_IMAGE" and n.image and n.image.name == "Grass004_2K-JPG_Color.jpg" for n in mg.node_tree.nodes)
    )
    voley_ok = sum(1 for o in bpy.data.objects if o.name.startswith("M3_Cancha_Voleibol_")) == 8
    h1_ok = bpy.data.objects.get("HANAGARES_1") is not None and not bpy.data.objects["HANAGARES_1"].hide_render
    h2_ok = bpy.data.objects.get("HANAGARES_2") is not None and not bpy.data.objects["HANAGARES_2"].hide_render
    sen_ok = bpy.data.objects.get("aduanaseniat") is not None and not bpy.data.objects["aduanaseniat"].hide_render
    rec("F08", "Integridad M3 (m3_iter_24), pasto PBR 2K WS, voleibol, H1/H2/SENIAT", bool(slot_m3 and len(slot_m3.all_objects) >= 3200 and grass_ws_ok and voley_ok and h1_ok and h2_ok and sen_ok), {
        "m3_objs": len(slot_m3.all_objects) if slot_m3 else -1,
        "grass_ws_ok": grass_ws_ok,
        "voley_ok": voley_ok,
        "h1_h2_seniat": [h1_ok, h2_ok, sen_ok],
    })

    # F09: clip_end >= 2500 m en todas las cámaras + >=9 cámaras en INT_FINAL_Camaras_QA
    cam_col = bpy.data.collections.get("INT_FINAL_Camaras_QA")
    short_cams = [o.name for o in bpy.data.objects if o.type == "CAMERA" and o.data.clip_end < 2500.0]
    qa_cam_cnt = sum(1 for o in cam_col.objects if o.type == "CAMERA") if cam_col else 0
    rec("F09", "clip_end >= 2500 m en todas las cámaras y >=9 cámaras INT_FINAL", not short_cams and qa_cam_cnt >= 9, {
        "qa_cam_count": qa_cam_cnt,
        "short_clip_cams": short_cams,
    })

    # F10: Salud RAM / escala / apertura limpia de linked.blend (+ Drive opcional)
    root_scale = [round(x, 4) for x in root.scale]
    neg_scale = any(c <= 0.0 for c in root_scale)
    linked_ok = False
    linked_libs: list[str] = []
    linked_overrides_ok = True
    if not args.skip_linked_open and LINKED_BLEND.is_file():
        bpy.ops.wm.open_mainfile(filepath=str(LINKED_BLEND), use_scripts=False)
        linked_libs = sorted(l.filepath for l in bpy.data.libraries)
        all_rel = len(linked_libs) == 2 and all(lp.startswith("//") for lp in linked_libs)
        t2_l = bpy.data.objects.get("Terminal_2")
        ant_l = bpy.data.objects.get("Ant_1")
        t2_hid = (t2_l is None) or (t2_l.hide_render and t2_l.hide_viewport)
        ant_hid = (ant_l is None) or (ant_l.hide_render and ant_l.hide_viewport)
        linked_overrides_ok = bool(t2_hid and ant_hid)
        linked_ok = all_rel and (bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root") is not None) and linked_overrides_ok
    else:
        linked_ok = args.skip_linked_open

    drive_missing: list[str] = []
    if args.check_drive:
        cache: dict[str, set[str]] = {}
        for fid, fname in DRIVE_INT_FINAL_CHECKS:
            if fid not in cache:
                cache[fid] = _drive_ls_names(fid)
            if fname not in cache[fid]:
                drive_missing.append(f"{fid}/{fname}")

    f10_ok = (not neg_scale) and linked_ok and (not drive_missing)
    rec("F10", "Escala positiva, apertura linked.blend y respaldo Drive", f10_ok, {
        "vm_peak_mb": _vm_peak_mb(),
        "root_scale": root_scale,
        "linked_ok": linked_ok,
        "linked_libs": linked_libs,
        "linked_overrides_ok": linked_overrides_ok,
        "drive_checked": bool(args.check_drive),
        "drive_missing": drive_missing,
    })

    passed = sum(1 for c in checks if c["pass"])
    out_data = {
        "mision": "INT_FINAL",
        "passed": passed,
        "total": len(checks),
        "all_pass": passed == len(checks),
        "checks": checks,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out_data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[VERIFICAR INT_FINAL] Resultado: {passed}/{len(checks)} PASS | JSON: {OUT_JSON}")
    if passed != len(checks):
        sys.exit(1)


if __name__ == "__main__":
    main()
