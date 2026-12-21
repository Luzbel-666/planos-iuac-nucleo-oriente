"""
scripts/modulos/int_b_mapa_m3_m4/verificar_m3_m4.py

Suite de 10 verificaciones automáticas (I1..I10 PASS/FAIL) para INT_B
(`escenas/trabajo/00_integracion_final/escena_mapa_svbc_m3_m4.blend`).

Uso:
    $HOME/.local/bin/blender -b --python scripts/modulos/int_b_mapa_m3_m4/verificar_m3_m4.py
    $HOME/.local/bin/blender -b --python scripts/modulos/int_b_mapa_m3_m4/verificar_m3_m4.py -- --check-drive
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, check_blender_36, get_bsdf

BLEND_INT_B = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_mapa_svbc_m3_m4.blend"
BASE_M4_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M4_ecosistema_svbc" / "escena_aeropuerto_svbc_m4.blend"
BASE_M3_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "M3_macro_zona_deportiva" / "escena_macro_zona_deportiva_m3.blend"
BASE_SVBC_BLEND = PROJECT_ROOT / "escenas" / "escena_aeropuerto_svbc.blend"
INTB_VIALIDAD_BASE_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "int_b_m3_m4" / "int_b_vialidad_y_contexto_base.blend"
QA_DIR = PROJECT_ROOT / "renders" / "trabajo" / "00_int_b_m3_m4_qa"
OUT_JSON = Path("/tmp/verificacion_int_b_m3_m4.json")

M3_JSON_REPO = PROJECT_ROOT / "04_Trabajo en equipo" / "M3_Macro_Zona_Deportiva_Comedor" / "analisis_espacial_m3.json"
M3_JSON_TMP = Path("/tmp/analisis_espacial_m3.json")

# IDs de carpetas Google Drive (se rellenan tras crear las carpetas en Drive)
DRIVE_CHECK_TARGETS: dict[str, tuple[str, list[str]]] = {
    "blend": ("11maXr_nUsXMUfgwHq3KqtR2o5Q1Aqojj", ["escena_mapa_svbc_m3_m4.blend"]),
    "scripts": (
        "1A-2_eXJ3IedpX7t50E3v0f3nokZvGabE",
        [
            "estudio_satelital_empalme_m3_m4.py",
            "calibracion_satelital_int_b.py",
            "extraer_base_vialidad_int_b.py",
            "fusionar_m3_m4.py",
            "descargar_assets_int_b.py",
            "construir_zona_este_int_b.py",
            "enriquecer_realismo_int_b.py",
            "verificar_m3_m4.py",
            "qa_render_m3_m4.py",
        ],
    ),
    "docs": (
        "1nUl0aH1UgHjr1-VnqN_KciEElCQ6FhkT",
        [
            "estudio_empalme_m3_m4.json",
            "calibracion_satelital_int_b.json",
            "auditoria_alineacion_20x.json",
            "reporte_int_b_m3_m4.md",
        ],
    ),
    "qa": (
        "1anPFK1k5CODADSwrJ3JoY5tynMjuVvwg",
        [
            "00_int_b_estudio_satelital_diagnostico.png",
            "01_int_b_cenital_satelital_m3_m4.png",
            "02_int_b_empalme_avaeropuerto_h1.png",
            "03_int_b_macrozona_deportiva_svbc.png",
            "04_int_b_corredor_avaeropuerto_bajo.png",
            "05_int_b_terminal2_seniat_h2.png",
            "06_int_b_distribuidor_oeste_t2.png",
            "07_int_b_validacion_oclusion_15_modelos.png",
            "08_int_b_comparativa_antes_despues_satelital.png",
            "09_int_b_zona_este_aerocentro_drapcom.png",
            "10_int_b_zona_este_contenedores.png",
            "qa_render_summary.json",
        ],
    ),
}

EXCLUDED_M3_PREFIXES = (
    "M3_Ctx_Hangar_",
    "M3_Ctx_Plataforma_",
    "M3_Ctx_Patio_Maersk_Piso",
    "M3_Terreno_Contexto_Extendido",
    "M3_Terreno_Ortofoto_Calibrada",
    "CAM_M3_",
    "M3_Av_Aeropuerto_Ramal_Oeste_Parqueo",
    "M3_Av_Hombrillo_Ramal_Oeste_Parqueo",
    "M3_Av_WPark_",
    "M3_Av_Interseccion_Oeste_Hub",
)

FOOTPRINT_PREFIXES = (
    "M3_Av_",
    "M3_Isla_",
    "M3_Ctx_PlazaJAA_Base",
    "M3_Estacionamiento_Losa",
    "M3_Plaza_Transicion",
    "M3_FoodKart_Piso",
    "Parcela_Cesped_80x40",
    "Base_Cimentacion_Comedor",
    "M3_Grama_Silvestre_",
    "M3_Ctx_Galpon_",
    "M3_Ctx_Patio_Maersk_Piso",
    "M3_Local_",
)

QA_EXPECTED_PNGS = [
    "00_int_b_estudio_satelital_diagnostico.png",
    "01_int_b_cenital_satelital_m3_m4.png",
    "02_int_b_empalme_avaeropuerto_h1.png",
    "03_int_b_macrozona_deportiva_svbc.png",
    "04_int_b_corredor_avaeropuerto_bajo.png",
    "05_int_b_terminal2_seniat_h2.png",
    "06_int_b_distribuidor_oeste_t2.png",
    "07_int_b_validacion_oclusion_15_modelos.png",
    "08_int_b_comparativa_antes_despues_satelital.png",
    "09_int_b_zona_este_aerocentro_drapcom.png",
    "10_int_b_zona_este_contenedores.png",
]

EXPECTED_CAMS = [
    "Cam_INTB_01_Cenital_Satelital_M3_M4",
    "Cam_INTB_02_Empalme_AvAeropuerto_H1",
    "Cam_INTB_03_MacroZona_Deportiva_y_SVBC",
    "Cam_INTB_04_Corredor_AvAeropuerto_NivelBajo",
    "Cam_INTB_05_Terminal2_SENIAT_H2_Integridad",
    "Cam_INTB_06_Distribuidor_Oeste_Empalme_T2",
    "Cam_INTB_07_Zona_Este_Aerocentro_Drapcom",
    "Cam_INTB_08_Zona_Este_Contenedores_Galponcitos",
]


def _rec(results: list[dict[str, Any]], cid: str, name: str, ok: bool, detail: str) -> None:
    st = "PASS" if ok else "FAIL"
    print(f"[{cid}] {st} — {name}: {detail}")
    results.append({"id": cid, "name": name, "status": st, "detail": detail})


def _pip(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _dist_seg(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _dist_poly(px: float, py: float, poly: list[tuple[float, float]]) -> float:
    if _pip(px, py, poly):
        return 0.0
    n = len(poly)
    return min(_dist_seg(px, py, poly[i][0], poly[i][1], poly[(i + 1) % n][0], poly[(i + 1) % n][1]) for i in range(n))


def _world_bvh(obj: bpy.types.Object, min_z: float | None = None) -> BVHTree:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.transform(bm, matrix=obj.matrix_world, verts=bm.verts)
    if min_z is not None:
        to_del = [f for f in bm.faces if max(v.co.z for v in f.verts) <= min_z]
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    verts = [v.co.copy() for v in bm.verts]
    polys = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    return BVHTree.FromPolygons(verts, polys)


def _bbox_w(obj: bpy.types.Object) -> tuple[float, float, float, float, float, float]:
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def _aabb_ov(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    return a[0] < b[1] and a[1] > b[0] and a[2] < b[3] and a[3] > b[2] and a[4] < b[5] and a[5] > b[4]


def main() -> None:
    check_blender_36()
    check_drive = "--check-drive" in sys.argv
    results: list[dict[str, Any]] = []

    # I1 — Entorno y entradas inmutables
    branch = subprocess.check_output(["git", "-C", str(PROJECT_ROOT), "branch", "--show-current"], text=True).strip()
    base_bytes = BASE_SVBC_BLEND.stat().st_size if BASE_SVBC_BLEND.is_file() else 0
    m4_ok = BASE_M4_BLEND.is_file() and BASE_M4_BLEND.stat().st_size == 423521745
    m3_ok = BASE_M3_BLEND.is_file() and BASE_M3_BLEND.stat().st_size == 336203316
    vial_base_ok = INTB_VIALIDAD_BASE_BLEND.is_file() and INTB_VIALIDAD_BASE_BLEND.stat().st_size > 1_000_000
    i1_ok = tuple(bpy.app.version[:3]) == (3, 6, 23) and base_bytes == 94546536 and m4_ok and m3_ok and vial_base_ok and BLEND_INT_B.is_file()
    _rec(
        results, "I1", "Entorno y Entradas Inmutables", i1_ok,
        f"Blender={'.'.join(map(str, bpy.app.version[:3]))}, branch={branch}, base_svbc={base_bytes}, m4_intact={m4_ok}, m3_iter24_intact={m3_ok}, vial_base_ok={vial_base_ok}, int_b_exists={BLEND_INT_B.is_file()}",
    )

    bpy.ops.wm.open_mainfile(filepath=str(BLEND_INT_B))
    scene = bpy.context.scene

    # I2 — Origen (0,0,0), Terminal_2 intacto y slot M1+M2 vacío
    orig_o = bpy.data.objects.get("ORIGEN_IUAC_TERMINAL2")
    t2_o = bpy.data.objects.get("Terminal_2")
    slot_m1m2 = bpy.data.collections.get("00_Slot_Edificio_IUAC_M1_M2")
    orig_ok = orig_o is not None and orig_o.location.length < 1e-4
    t2_ok = t2_o is not None and t2_o.visible_get() and len(t2_o.data.vertices) == 7673
    m1m2_empty = slot_m1m2 is not None and len(slot_m1m2.objects) == 0 and len(slot_m1m2.children) == 0
    _rec(results, "I2", "Origen (0,0,0), Terminal_2 y Slot M1+M2 Libre", orig_ok and t2_ok and m1m2_empty,
         f"origin_ok={orig_ok}, t2_ok={t2_ok}, slot_m1_m2_empty={m1m2_empty}")

    # I3 — Jerarquía M3 en 00_Slot_Macro_Zona_Deportiva_M3 y 0 duplicados/plantillas filtradas
    slot_m3 = bpy.data.collections.get("00_Slot_Macro_Zona_Deportiva_M3")
    req_subcols = {
        "M3_Macro_Terreno_y_Vialidad",
        "M3_Estacionamiento_y_Pista_Ovalo",
        "M3_Area_Deportiva_Integrada",
        "M3_Comedor_Integrado",
        "M3_Iluminacion_Cancha",
        "INT_B_Realismo_BK_PBR",
    }
    present_subcols = {c.name for c in slot_m3.children} if slot_m3 else set()
    missing_sub = sorted(req_subcols - present_subcols)
    excl_leaks = [o.name for o in bpy.data.objects if any(o.name.startswith(p) for p in EXCLUDED_M3_PREFIXES)]
    tpl_leaks = [c.name for c in scene.collection.children if "Tpl_" in c.name]
    m3_all_objs = list(slot_m3.all_objects) if slot_m3 else []
    m3_all_names = {o.name for o in m3_all_objs}
    voley_ok = {"M3_Cancha_Voleibol_Red_Malla", "M3_Cancha_Voleibol_Balon"}.issubset(m3_all_names)
    flat_road_users = [
        o.name
        for o in bpy.data.objects
        if o.type == "MESH" and o.data and any(m and m.name == "M3_Asfalto_Vial_Plano" for m in o.data.materials)
    ]
    real_col = bpy.data.collections.get("INT_B_Realismo_BK_PBR")
    real_inst = (
        sum(1 for o in real_col.objects if o.instance_type == "COLLECTION" and o.instance_collection is not None)
        if real_col else 0
    )
    _rec(
        results, "I3", "Slot M3 Completo, Voleibol, Realismo BK y 0 Duplicados",
        (len(missing_sub) == 0 and len(excl_leaks) == 0 and len(tpl_leaks) == 0 and len(m3_all_objs) >= 1800 and real_inst >= 80 and voley_ok and len(flat_road_users) == 0),
        f"m3_objs={len(m3_all_objs)}, real_inst={real_inst}, voley_ok={voley_ok}, flat_road_users={flat_road_users}, missing_sub={missing_sub}, excl_leaks={excl_leaks[:5]}, tpl_leaks={tpl_leaks}",
    )

    # I4 — Empaquetado, compresión zstd, SHA-256, 0 rotas, 0 SUBSURF > 1, < 950 MB
    with open(BLEND_INT_B, "rb") as fb:
        magic = fb.read(4)
    is_zstd = magic == b"\x28\xb5\x2f\xfd"
    size_mb = BLEND_INT_B.stat().st_size / (1024 * 1024)
    imgs = list(bpy.data.images)
    unpacked = [i.name for i in imgs if i.source == "FILE" and i.packed_file is None]
    broken = [i.name for i in imgs if i.source == "FILE" and i.packed_file is None and not i.has_data]
    seen_sha: set[str] = set()
    sha_dups = 0
    for i in imgs:
        if i.packed_file is not None:
            dg = hashlib.sha256(bytes(i.packed_file.data)).hexdigest() + "|" + i.colorspace_settings.name
            if dg in seen_sha:
                sha_dups += 1
            else:
                seen_sha.add(dg)
    subsurf_gt1 = [
        f"{o.name}:{m.name}"
        for o in bpy.data.objects
        for m in o.modifiers
        if m.type == "SUBSURF" and (m.levels > 1 or m.render_levels > 1)
    ]
    _rec(
        results, "I4", "Empaquetado, zstd, <950MB, 0 Rotas, 0 SHA Dups y RAM",
        is_zstd and size_mb < 950.0 and len(unpacked) == 0 and len(broken) == 0 and sha_dups == 0 and len(subsurf_gt1) == 0,
        f"zstd={is_zstd}, size={size_mb:.2f}MB, imgs={len(imgs)}, unpacked={len(unpacked)}, broken={len(broken)}, sha_dups={sha_dups}, subsurf_gt1={len(subsurf_gt1)}",
    )

    # I5 — Cumplimiento PBR Blender 3.6 + World M4 + Pasto World Space M3 iter_24
    pbr_errors: list[str] = []
    for mn in (
        "Mat_Pista_Asfalto_SVBC",
        "Mat_Plataforma_Concreto_SVBC",
        "Mat_M4_Terreno_IUAC_z19_PBR",
        "aduanaseniat_mat01_ADUANASENIAT1",
        "Mat_INTB_Galpon_Techo_Corrugado_2K",
        "Mat_INTB_Galpon_Muro_Concreto_2K",
        "M3_Grama_Silvestre",
        "M3_Asfalto_Vial_PBR",
        "M3_Asfalto_Interseccion_PBR",
    ):
        m = bpy.data.materials.get(mn)
        if m is None or get_bsdf(m) is None:
            pbr_errors.append(f"{mn}:no_bsdf")
            continue
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                nm = n.image.name.lower()
                cs = n.image.colorspace_settings.name
                if any(k in nm for k in ("_rough", "_nor", "_ao", "_metal")) and cs != "Non-Color":
                    pbr_errors.append(f"{mn}/{n.image.name}:{cs}")
                if any(k in nm for k in ("_diff", "_color", "ortho_z")) and cs != "sRGB":
                    pbr_errors.append(f"{mn}/{n.image.name}:{cs}")
    mg = bpy.data.materials.get("M3_Grama_Silvestre")
    mg_ws_ok = bool(
        mg is not None
        and mg.use_nodes
        and any(n.type == "NEW_GEOMETRY" for n in mg.node_tree.nodes)
        and any(n.type == "TEX_IMAGE" and n.image and n.image.name == "Grass004_2K-JPG_Color.jpg" for n in mg.node_tree.nodes)
    )
    pc = bpy.data.objects.get("Parcela_Cesped_80x40")
    pc_grass_ok = bool(pc is not None and pc.data and any(m and m.name == "M3_Grama_Silvestre" for m in pc.data.materials))
    w_nodes = scene.world.node_tree.nodes if scene.world and scene.world.use_nodes else []
    has_lp = any(n.type == "LIGHT_PATH" for n in w_nodes)
    hdri_lin = any(n.type == "TEX_ENVIRONMENT" and n.image and n.image.colorspace_settings.name == "Linear" for n in w_nodes)
    m_lights = bpy.data.materials.get("4ltclstr_mat02_LIGHTS1")
    lights_no_emit = True
    if m_lights and get_bsdf(m_lights):
        b = get_bsdf(m_lights)
        if "Emission Strength" in b.inputs and b.inputs["Emission Strength"].default_value > 1e-4:
            lights_no_emit = False
    _rec(results, "I5", "Cumplimiento PBR Blender 3.6, World M4 y Pasto M3 WS",
         len(pbr_errors) == 0 and has_lp and hdri_lin and lights_no_emit and mg_ws_ok and pc_grass_ok,
         f"pbr_errors={pbr_errors}, lightpath={has_lp}, hdri_linear={hdri_lin}, lights1_no_emit={lights_no_emit}, m3_grass_ws={mg_ws_ok}, parcela_grass_ok={pc_grass_ok}")

    # I6 — Anclaje exacto M3->SVBC y cotas Z sin Z-fighting
    a_area = bpy.data.objects.get("M3_Anchor_Area_Deportiva")
    a_com = bpy.data.objects.get("M3_Anchor_Comedor")
    road_n = bpy.data.objects.get("M3_Av_Aeropuerto_Calzada_Norte")
    g_est = bpy.data.objects.get("M3_Grama_Silvestre_Este")
    err_area = (a_area.matrix_world.translation - Vector((284.91, 266.46, 0.14))).length if a_area else 999.0
    err_com = (a_com.matrix_world.translation - Vector((220.41, 229.51, 0.14))).length if a_com else 999.0
    road_zs = [(road_n.matrix_world @ v.co).z for v in road_n.data.vertices] if road_n else []
    road_top = max(road_zs) if road_zs else -999.0
    skirt_min = min((g_est.matrix_world @ v.co).z for v in g_est.data.vertices) if g_est else 999.0
    aud_p = PROJECT_ROOT / "04_Trabajo en equipo" / "00_Integracion_Final" / "auditoria_alineacion_20x.json"
    aud_ok = False
    aud_msg = "missing"
    if aud_p.is_file():
        ad = json.loads(aud_p.read_text(encoding="utf-8"))
        aud_ok = (
            ad.get("passes_completed") == 20
            and float(ad.get("min_jacobian_det", 0.0)) >= 0.45
            and float(ad.get("mean_alignment_pct_after", 0.0)) >= 98.0
        )
        aud_msg = f"passes={ad.get('passes_completed')}, detJ=[{ad.get('min_jacobian_det')},{ad.get('max_jacobian_det')}], mean={ad.get('mean_alignment_pct_after')}%"
    i6_ok = err_area < 0.05 and err_com < 0.05 and (-0.03 <= road_top <= 0.02) and skirt_min <= -0.105 and aud_ok
    _rec(results, "I6", "Anclaje Exacto M3->SVBC, Cotas Z y Alineación 20x", i6_ok,
         f"err_area={err_area:.4f}m, err_com={err_com:.4f}m, road_top_z={road_top:.3f}m, skirt_min_z={skirt_min:.3f}m, {aud_msg}")

    # I7 — Preservación M4 + 0 intrusiones de veg/props M4 en huella M3
    d_col = bpy.data.collections.get("M4_SVBC_Detalles_Prioritarios")
    v_col = bpy.data.collections.get("M4_SVBC_Vegetacion_Entorno_IUAC")
    n_edif = sum(1 for o in d_col.objects if o.name.startswith("M4_Edif_")) if d_col else 0
    n_ac = sum(1 for o in d_col.objects if o.name.startswith("M4_Aircraft_")) if d_col else 0
    n_gse = sum(1 for o in d_col.objects if o.name.startswith("M4_GSE_")) if d_col else 0
    n_bal = sum(1 for o in d_col.objects if o.name.startswith("M4_Baliza_")) if d_col else 0

    m3_fp_polys: list[tuple[str, float, float, float, float, list[tuple[float, float]]]] = []
    for o in m3_all_objs:
        if o.type != "MESH" or not any(o.name.startswith(p) for p in FOOTPRINT_PREFIXES):
            continue
        mw = o.matrix_world
        vs = o.data.vertices
        for poly in o.data.polygons:
            wpts = [mw @ vs[vi].co for vi in poly.vertices]
            if len(wpts) < 3:
                continue
            nrm = (wpts[1] - wpts[0]).cross(wpts[2] - wpts[0])
            if nrm.z <= 0.0:
                continue
            pts2 = [(p.x, p.y) for p in wpts]
            xs = [p[0] for p in pts2]
            ys = [p[1] for p in pts2]
            m3_fp_polys.append((o.name, min(xs), max(xs), min(ys), max(ys), pts2))

    def _hit_fp(x: float, y: float, margin: float) -> bool:
        for _nm, x0, x1, y0, y1, poly in m3_fp_polys:
            if x < x0 - margin or x > x1 + margin or y < y0 - margin or y > y1 + margin:
                continue
            if _dist_poly(x, y, poly) <= margin:
                return True
        return False

    veg_in_m3 = [o.name for o in (v_col.objects if v_col else []) if _hit_fp(o.matrix_world.translation.x, o.matrix_world.translation.y, 2.0)]
    prop_in_m3 = [o.name for o in (d_col.objects if d_col else []) if o.name.startswith("M4_Prop_") and _hit_fp(o.matrix_world.translation.x, o.matrix_world.translation.y, 1.8)]
    i7_ok = n_edif == 16 and n_ac == 18 and n_gse == 39 and n_bal == 244 and len(veg_in_m3) == 0 and len(prop_in_m3) == 0
    _rec(
        results, "I7", "Integridad M4 y 0 Intrusiones Veg/Props en M3", i7_ok,
        f"edif={n_edif}, ac={n_ac}, gse={n_gse}, bal={n_bal}, veg_in_m3={len(veg_in_m3)}, prop_in_m3={len(prop_in_m3)}",
    )

    # I8 — Auditoría BVH 3D exacta (M3 vías/estructuras vs Terminal_2, HANAGARES_1/2, aduanaseniat, M4_Edif, M4_Aircraft)
    m4_targets: list[tuple[str, tuple[float, ...], BVHTree]] = []
    for tnm, mz in (("Terminal_2", 0.25), ("HANAGARES_1", 0.25), ("HANAGARES_2", 0.25), ("aduanaseniat", 0.25)):
        ob = bpy.data.objects.get(tnm)
        if ob and ob.type == "MESH":
            m4_targets.append((tnm, _bbox_w(ob), _world_bvh(ob, min_z=mz)))
    if d_col:
        for ob in d_col.objects:
            if ob.type == "MESH" and (ob.name.startswith("M4_Edif_") or ob.name.startswith("M4_Aircraft_")):
                m4_targets.append((ob.name, _bbox_w(ob), _world_bvh(ob)))

    m3_m4_bvh_hits: list[str] = []
    check_m3_prefixes = ("M3_Av_Aeropuerto_", "M3_Av_Hombrillo_", "M3_Av_Interseccion_", "M3_Isla_", "M3_Local_", "M3_Ctx_Galpon_", "Base_Cimentacion_Comedor", "Cancha_Columnas_Pedestales", "M3_Estacionamiento_Losa")
    for mo in m3_all_objs:
        if mo.type != "MESH" or not mo.data or len(mo.data.vertices) == 0:
            continue
        if not any(mo.name.startswith(p) for p in check_m3_prefixes):
            continue
        mbb = _bbox_w(mo)
        mbvh: BVHTree | None = None
        for tnm, tbb, tbvh in m4_targets:
            if _aabb_ov(mbb, tbb):
                if mbvh is None:
                    mbvh = _world_bvh(mo)
                ov = mbvh.overlap(tbvh)
                if ov:
                    m3_m4_bvh_hits.append(f"{mo.name}<->{tnm}:{len(ov)}")

    # Además verificar instancias reales de suelo INT_B_Realismo_BK_PBR contra m4_targets
    if real_col:
        tpl_local_bb: dict[str, tuple[float, float, float, float, float, float]] = {}

        def _chain_local_mat(ob: bpy.types.Object) -> Any:
            m = ob.matrix_basis.copy()
            p = ob.parent
            while p is not None:
                m = p.matrix_basis @ m
                p = p.parent
            return m

        def _get_tpl_bb(tc: bpy.types.Collection) -> tuple[float, float, float, float, float, float] | None:
            if tc.name in tpl_local_bb:
                return tpl_local_bb[tc.name]
            pts_l: list[Vector] = []
            for ch in tc.all_objects:
                if ch.type == "MESH" and ch.data and len(ch.data.vertices) > 0:
                    cm = _chain_local_mat(ch)
                    for c in ch.bound_box:
                        pts_l.append(cm @ Vector(c))
            if not pts_l:
                return None
            bb = (
                min(p.x for p in pts_l), max(p.x for p in pts_l),
                min(p.y for p in pts_l), max(p.y for p in pts_l),
                min(p.z for p in pts_l), max(p.z for p in pts_l),
            )
            tpl_local_bb[tc.name] = bb
            return bb

        box_faces = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (0, 3, 7, 4), (1, 2, 6, 5)]
        ground_prefixes = (
            "INTB_Maersk_Cont_Real_",
            "INTB_Cont_",
            "INTB_Truck_Real_",
            "INTB_Inv4am_Truck_",
            "INTB_Drapcom_Truck_",
            "INTB_Drapcom_IBC_",
            "INTB_Aero_Sur_Truck_",
            "INTB_Guardhouse_",
            "INTB_Forklift_Real_",
            "INTB_Pallet_Real_",
            "INTB_Sign_",
            "INTB_Barrier_",
            "INTB_PowerBox_",
            "INTB_Hydrant_",
        )
        for inst in real_col.objects:
            if inst.instance_type != "COLLECTION" or inst.instance_collection is None:
                continue
            if not inst.name.startswith(ground_prefixes):
                continue
            lbb = _get_tpl_bb(inst.instance_collection)
            if lbb is None:
                continue
            x0, x1, y0, y1, z0, z1 = lbb
            corners_l = [
                Vector((x0, y0, z0)), Vector((x1, y0, z0)), Vector((x1, y1, z0)), Vector((x0, y1, z0)),
                Vector((x0, y0, z1)), Vector((x1, y0, z1)), Vector((x1, y1, z1)), Vector((x0, y1, z1)),
            ]
            corners_w = [inst.matrix_world @ c for c in corners_l]
            ibb = (
                min(p.x for p in corners_w), max(p.x for p in corners_w),
                min(p.y for p in corners_w), max(p.y for p in corners_w),
                min(p.z for p in corners_w), max(p.z for p in corners_w),
            )
            ibvh: BVHTree | None = None
            for tnm, tbb, tbvh in m4_targets:
                if _aabb_ov(ibb, tbb):
                    if ibvh is None:
                        ibvh = BVHTree.FromPolygons(corners_w, box_faces)
                    ov = ibvh.overlap(tbvh)
                    if ov:
                        m3_m4_bvh_hits.append(f"{inst.name}<->{tnm}:{len(ov)}")

    # Además confirmar 0 colisiones internas M4 (GSE/Aircraft/Props)
    m4_int_hits: list[str] = []
    gse_objs = sorted([o for o in (d_col.objects if d_col else []) if o.name.startswith("M4_GSE_") and o.type == "MESH"], key=lambda x: x.name)
    prop_objs = sorted([o for o in (d_col.objects if d_col else []) if o.name.startswith("M4_Prop_") and o.type == "MESH"], key=lambda x: x.name)
    ac_objs = sorted([o for o in (d_col.objects if d_col else []) if o.name.startswith("M4_Aircraft_") and o.type == "MESH"], key=lambda x: x.name)
    cache_b: dict[str, BVHTree] = {}
    cache_bb: dict[str, tuple[float, ...]] = {}
    def _gb(o: bpy.types.Object) -> BVHTree:
        if o.name not in cache_b: cache_b[o.name] = _world_bvh(o)
        return cache_b[o.name]
    def _gbb(o: bpy.types.Object) -> tuple[float, ...]:
        if o.name not in cache_bb: cache_bb[o.name] = _bbox_w(o)
        return cache_bb[o.name]
    for i_g, g1 in enumerate(gse_objs):
        for g2 in gse_objs[i_g + 1 :]:
            if _aabb_ov(_gbb(g1), _gbb(g2)) and _gb(g1).overlap(_gb(g2)):
                m4_int_hits.append(f"{g1.name}<->{g2.name}")
        for ao in ac_objs:
            if _aabb_ov(_gbb(g1), _gbb(ao)) and _gb(g1).overlap(_gb(ao)):
                m4_int_hits.append(f"{g1.name}<->{ao.name}")
    for i_p, p1 in enumerate(prop_objs):
        for p2 in prop_objs[i_p + 1 :]:
            if _aabb_ov(_gbb(p1), _gbb(p2)) and _gb(p1).overlap(_gb(p2)):
                m4_int_hits.append(f"{p1.name}<->{p2.name}")

    _rec(results, "I8", "Auditoría BVH 3D (M3↔M4 y M4 interno)",
         len(m3_m4_bvh_hits) == 0 and len(m4_int_hits) == 0,
         f"m3_m4_hits={m3_m4_bvh_hits[:6]}, m4_int_hits={m4_int_hits[:6]}")

    # I9 — Cámaras QA INT_B
    missing_cams = [c for c in EXPECTED_CAMS if bpy.data.objects.get(c) is None]
    _rec(results, "I9", "Cámaras QA INT_B Presentes", len(missing_cams) == 0, f"cams={len(EXPECTED_CAMS) - len(missing_cams)}/{len(EXPECTED_CAMS)}, missing={missing_cams}")

    # I10 — PNGs QA (0 magenta) y entregables Drive
    missing_pngs = [f for f in QA_EXPECTED_PNGS if not (QA_DIR / f).is_file()]
    bad_png: list[str] = []
    if not missing_pngs:
        chk = r'''
import json, sys, numpy as np
from pathlib import Path
from PIL import Image
qd = Path(sys.argv[1]); files = json.loads(sys.argv[2])
out = {}
for fn in files:
    im = Image.open(qd / fn).convert("RGB")
    arr = np.asarray(im)
    mag = int(((arr[:,:,0] > 220) & (arr[:,:,1] < 40) & (arr[:,:,2] > 220)).sum())
    out[fn] = {"size": list(im.size), "magenta_px": mag}
print(json.dumps(out))
'''
        rep = json.loads(subprocess.check_output(["python3", "-c", chk, str(QA_DIR), json.dumps(QA_EXPECTED_PNGS)], text=True))
        bad_png = [
            k for k, v in rep.items()
            if (not k.startswith(("00_", "07_", "08_")) and (v["magenta_px"] > 10 or v["size"][0] < 960 or v["size"][1] < 540))
        ]

    drive_missing: list[str] = []
    if check_drive:
        for grp, (fid, names) in DRIVE_CHECK_TARGETS.items():
            if not fid:
                drive_missing.append(f"{grp}:NO_FOLDER_ID")
                continue
            raw = subprocess.check_output(["gdrive", "readonly", "ls", fid, "--max", "0", "--json"], text=True)
            data = json.loads(raw) if raw.strip() else []
            items = data["files"] if isinstance(data, dict) and "files" in data else data
            present = {it["name"] for it in items}
            for nm in names:
                if nm not in present:
                    drive_missing.append(f"{grp}/{nm}")

    i10_ok = len(missing_pngs) == 0 and len(bad_png) == 0 and (not check_drive or len(drive_missing) == 0)
    _rec(results, "I10", "QA Visual (0 magenta) y Respaldo Drive", i10_ok,
         f"missing_pngs={missing_pngs}, bad_png={bad_png}, drive_checked={check_drive}, drive_missing={drive_missing}")

    passed = sum(1 for r in results if r["status"] == "PASS")
    summary = {"mision": "INT_B", "passed": passed, "total": len(results), "all_pass": passed == len(results), "checks": results}
    OUT_JSON.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[VERIFICAR INT_B] Resultado: {passed}/{len(results)} PASS | JSON: {OUT_JSON}")
    if passed != len(results):
        sys.exit(2)


if __name__ == "__main__":
    main()
