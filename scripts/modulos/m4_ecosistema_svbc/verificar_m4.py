"""
scripts/modulos/m4_ecosistema_svbc/verificar_m4.py

Suite de 10 verificaciones automáticas (PASS/FAIL) para el Módulo M4
(`escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend`).

Uso:
    blender -b --python scripts/modulos/m4_ecosistema_svbc/verificar_m4.py
    blender -b --python scripts/modulos/m4_ecosistema_svbc/verificar_m4.py -- --check-drive
"""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, check_blender_36, get_bsdf, load_empalme, module_paths

OUT_JSON = Path("/tmp/verificacion_m4_10pasos.json")
BASE_BLEND = PROJECT_ROOT / "escenas" / "escena_aeropuerto_svbc.blend"
BASE_BLEND_BYTES = 94546536
M3_ANALISIS_JSON = (
    PROJECT_ROOT
    / "04_Trabajo en equipo"
    / "M3_Macro_Zona_Deportiva_Comedor"
    / "analisis_espacial_m3.json"
)
M3_TMP_JSON = Path("/tmp/analisis_espacial_m3.json")
DRIVE_FOLDERS = {
    "blend": ("1UJnAwKHF9V3NhWiSZy7Pqkk4unxoRU6H", ["escena_aeropuerto_svbc_m4.blend"]),
    "textures": (
        "1Takywuymbo0S8SNeoj82ZiBYgsx53sQw",
        [
            "rwy_num_02.png",
            "rwy_num_15.png",
            "rwy_num_20.png",
            "rwy_num_33.png",
            "svbc_iuac_ortho_z18_4k.png",
            "svbc_iuac_ortho_z18_bounds.json",
            "svbc_iuac_ortho_z19_4k.png",
            "svbc_iuac_ortho_z19_bounds.json",
            "touchdown_skid_marks.png",
        ],
    ),
    "qa": (
        "1Kdm9_kces9dhIVzY-riOJNm8ueuJyD5w",
        [
            "00_m4_comparativa_antes_despues.png",
            "01_m4_aerea_general.png",
            "02_m4_terminal2_iuac_plataforma.png",
            "03_m4_hangares1_entorno_norte.png",
            "04_m4_hangares2_aduanaseniat.png",
            "05_m4_rasante_pista_taxiway_pbr.png",
            "06_m4_vegetacion_3d_perimetral_iuac.png",
            "07_m4_interseccion_pistas_holdshort.png",
            "08_m4_seniat_fachada_frontal.png",
            "09_m4_hangares1_interior_aeronaves.png",
        ],
    ),
}
EXPECTED_DDS_FIXED = [
    "Ant_1_mat00_ANT_1_TEXTURE0",
    "as332_pp-mum_no_px_mat30_AS332_PP-MUM_NO_PX__MPAN",
    "as332_pp-mum_no_px_mat31_AS332_PP-MUM_NO_PX__MPAN",
    "as332_pp-mum_no_px_mat32_AS332_PP-MUM_NO_PX_BODEN",
    "ESDG_mat25_SHADOW",
    "Mi8_EVU_mat47_MI8_EVU_BMP",
    "Mi8_EVU_mat67_MI8_EVU_PLYWOOD",
]
_WGS84_A = 6378137.0
_WGS84_E2 = 0.00669437999014


def _latlon_to_xy(lat: float, lon: float, origin_lat: float, origin_lon: float) -> tuple[float, float]:
    phi0 = math.radians(origin_lat)
    s = math.sin(phi0)
    r_n = _WGS84_A / math.sqrt(1.0 - _WGS84_E2 * s * s)
    r_m = _WGS84_A * (1.0 - _WGS84_E2) / ((1.0 - _WGS84_E2 * s * s) ** 1.5)
    return math.radians(lon - origin_lon) * r_n * math.cos(phi0), math.radians(lat - origin_lat) * r_m


def _point_in_tri(px, py, ax, ay, bx, by, cx, cy) -> bool:
    d1 = (px - bx) * (ay - by) - (ax - bx) * (py - by)
    d2 = (px - cx) * (by - cy) - (bx - cx) * (py - cy)
    d3 = (px - ax) * (cy - ay) - (cx - ax) * (py - ay)
    return not (((d1 < 0) or (d2 < 0) or (d3 < 0)) and ((d1 > 0) or (d2 > 0) or (d3 > 0)))


def _dist_to_seg(px, py, ax, ay, bx, by) -> float:
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-6:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _point_in_poly(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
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


def _record(results: list[dict], code: str, title: str, ok: bool, detail: str) -> None:
    results.append({"id": code, "title": title, "status": "PASS" if ok else "FAIL", "detail": detail})
    print(f"[{code}] {'PASS' if ok else 'FAIL'} — {title}: {detail}")


def main() -> None:
    check_drive = "--check-drive" in sys.argv
    empalme = load_empalme()
    paths = module_paths("M4", ensure_dirs=False)
    blend_out = paths["blend_out"]
    qa_dir = paths["renders_qa_dir"]
    tex_dir = paths["textures_dir"]

    results: list[dict] = []

    # V1 — Entorno y Rama Git
    ver = check_blender_36()
    branch = subprocess.check_output(["git", "-C", str(PROJECT_ROOT), "branch", "--show-current"], text=True).strip()
    has_ffmpeg = shutil.which("ffmpeg") is not None
    py_deps_ok = subprocess.run(
        ["python3", "-c", "import numpy, PIL, matplotlib, fitz, reportlab, docx"],
        capture_output=True,
    ).returncode == 0
    v1_ok = (ver == (3, 6, 23)) and (branch == "mod/m4-ecosistema-svbc") and has_ffmpeg and py_deps_ok
    _record(
        results,
        "V1",
        "Entorno y Rama Git",
        v1_ok,
        f"Blender={ver[0]}.{ver[1]}.{ver[2]}, branch={branch}, ffmpeg={has_ffmpeg}, py_deps={py_deps_ok}",
    )

    # V2 — Bases Inmutables y Anti-Colisión
    base_sz = BASE_BLEND.stat().st_size if BASE_BLEND.is_file() else -1
    gs = subprocess.check_output(["git", "-C", str(PROJECT_ROOT), "status", "--porcelain"], text=True)
    bad_git = []
    for line in gs.splitlines():
        path_part = line[3:].strip().strip('"')
        allowed = (
            path_part.startswith("scripts/modulos/m4_ecosistema_svbc/")
            or path_part.startswith("04_Trabajo en equipo/M4_Ecosistema_Mapa_SVBC/")
            or path_part == "04_Trabajo en equipo/estado_modulos.json"
        )
        is_bin = any(path_part.lower().endswith(ext) for ext in (".blend", ".png", ".jpg", ".exr", ".glb", ".dds"))
        if not allowed or is_bin:
            bad_git.append(path_part)
    tracked_bins = subprocess.check_output(["git", "-C", str(PROJECT_ROOT), "ls-files"], text=True).splitlines()
    tracked_m4_bins = [p for p in tracked_bins if "m4" in p.lower() and p.lower().endswith((".blend", ".png", ".jpg", ".exr", ".glb"))]
    v2_ok = (base_sz == BASE_BLEND_BYTES) and (len(bad_git) == 0) and (len(tracked_m4_bins) == 0)
    _record(
        results,
        "V2",
        "Bases Inmutables y Anti-Colisión",
        v2_ok,
        f"base_bytes={base_sz} (esperado {BASE_BLEND_BYTES}), bad_git={bad_git}, tracked_m4_bins={tracked_m4_bins}",
    )

    # Abrir entregable M4
    assert blend_out.is_file(), f"No existe {blend_out}"
    bpy.ops.wm.open_mainfile(filepath=str(blend_out.resolve()))
    scene = bpy.context.scene

    # V3 — Origen (0,0,0) y Terminal_2 Intacto
    eo = bpy.data.objects.get("ORIGEN_IUAC_TERMINAL2")
    t2 = bpy.data.objects.get("Terminal_2")
    eo_ok = (
        eo is not None
        and eo.location.length < 1e-4
        and Vector(eo.rotation_euler).length < 1e-4
        and abs(float(eo.get("origin_lat", 0.0)) - 10.107926) < 1e-6
        and abs(float(eo.get("origin_lon", 0.0)) - (-64.685611)) < 1e-6
    )
    t2_ok = (
        t2 is not None
        and not t2.hide_render
        and not t2.hide_viewport
        and len(t2.data.vertices) == 7673
        and len(t2.data.materials) == 22
    )
    _record(
        results,
        "V3",
        "Origen (0,0,0) y Terminal_2 Intacto",
        eo_ok and t2_ok,
        f"origin_ok={eo_ok}, t2_ok={t2_ok} (verts={len(t2.data.vertices) if t2 else -1}, mats={len(t2.data.materials) if t2 else -1})",
    )

    # V4 — Colecciones Permitidas y Slots Vacíos
    m4_cols = empalme["modulos"]["M4"]["colecciones_propias"]
    cols_ok = all(bpy.data.collections.get(c) is not None and len(bpy.data.collections[c].objects) > 0 for c in m4_cols)
    s1 = bpy.data.collections.get("00_Slot_Edificio_IUAC_M1_M2")
    s2 = bpy.data.collections.get("00_Slot_Macro_Zona_Deportiva_M3")
    slots_ok = (
        s1 is not None and len(s1.objects) == 0 and abs(float(s1.get("rotacion_z_deg", 0.0)) - (-100.217)) < 1e-3
        and s2 is not None and len(s2.objects) == 0 and "analisis_espacial_m3.json" in str(s2.get("pendiente_analisis", ""))
    )
    col_counts = {c: len(bpy.data.collections[c].objects) if c in bpy.data.collections else -1 for c in m4_cols}
    _record(
        results,
        "V4",
        "Colecciones Permitidas y Slots Vacíos",
        cols_ok and slots_ok,
        f"counts={col_counts}, slots_empty={slots_ok}",
    )

    # V5 — Empaquetado, Compresión y 7/7 DDS Reparados
    header = blend_out.read_bytes()[:4]
    is_compressed = header[:4] == b"\x28\xb5\x2f\xfd" or header[:2] == b"\x1f\x8b"
    comp_fmt = "zstd" if header[:4] == b"\x28\xb5\x2f\xfd" else ("gzip" if header[:2] == b"\x1f\x8b" else "raw")
    size_mb = blend_out.stat().st_size / (1024 * 1024)
    imgs = [i for i in bpy.data.images if i.type == "IMAGE"]
    unpacked = [i.name for i in imgs if i.packed_file is None]
    broken = [i.name for i in imgs if i.size[0] == 0]
    missing_dds_not_fixed = []
    for mname in EXPECTED_DDS_FIXED:
        m = bpy.data.materials.get(mname)
        if m is None:
            missing_dds_not_fixed.append(f"{mname}:missing")
        elif any(n.type == "TEX_IMAGE" and (n.image is None or n.image.size[0] == 0) for n in m.node_tree.nodes):
            missing_dds_not_fixed.append(f"{mname}:broken_img")
    subsurf_gt1 = [
        f"{o.name}:{md.name}({md.render_levels})"
        for o in bpy.data.objects
        if o.type == "MESH"
        for md in o.modifiers
        if md.type == "SUBSURF" and md.render_levels > 1
    ]
    seen_sha: set[str] = set()
    sha256_dups = 0
    for i in imgs:
        if i.packed_file is not None:
            dg = hashlib.sha256(bytes(i.packed_file.data)).hexdigest() + "|" + i.colorspace_settings.name
            if dg in seen_sha:
                sha256_dups += 1
            else:
                seen_sha.add(dg)
    v5_ok = (
        is_compressed
        and size_mb < 430.0
        and len(unpacked) == 0
        and len(broken) == 0
        and len(missing_dds_not_fixed) == 0
        and len(subsurf_gt1) == 0
        and sha256_dups == 0
    )
    _record(
        results,
        "V5",
        "Empaquetado, Compresión, RAM y 7/7 DDS",
        v5_ok,
        f"compressed={comp_fmt}, size={size_mb:.2f}MB, imgs={len(imgs)}, unpacked={len(unpacked)}, broken={len(broken)}, subsurf_gt1={len(subsurf_gt1)}, sha_dups={sha256_dups}, dds_bad={missing_dds_not_fixed}",
    )

    # V6 — Cumplimiento PBR Blender 3.6
    pbr_errors = []
    check_mats = [
        "Mat_Pista_Asfalto_SVBC",
        "Mat_Rodaje_Asfalto_SVBC",
        "Mat_Plataforma_Concreto_SVBC",
        "Mat_M4_Hombro_Bitumen_PBR",
        "Mat_M4_Terreno_IUAC_z18_PBR",
        "Mat_M4_Terreno_IUAC_z19_PBR",
        "aduanaseniat_mat01_ADUANASENIAT1",
    ]
    for mn in check_mats:
        m = bpy.data.materials.get(mn)
        if m is None or get_bsdf(m) is None:
            pbr_errors.append(f"{mn}:no_bsdf")
            continue
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                nm = n.image.name.lower()
                cs = n.image.colorspace_settings.name
                if any(k in nm for k in ("_rough", "_nor", "_ao", "_metal")) and cs != "Non-Color":
                    pbr_errors.append(f"{mn}/{n.image.name}:{cs}!=Non-Color")
                if any(k in nm for k in ("_diff", "ortho_z")) and cs != "sRGB":
                    pbr_errors.append(f"{mn}/{n.image.name}:{cs}!=sRGB")

    # Verificar HDRI + LightPath
    w_nodes = scene.world.node_tree.nodes if scene.world and scene.world.use_nodes else []
    has_lp = any(n.type == "LIGHT_PATH" for n in w_nodes)
    hdri_cs_ok = any(n.type == "TEX_ENVIRONMENT" and n.image and n.image.colorspace_settings.name == "Linear" for n in w_nodes)
    # Verificar LIGHTS1 sin emisión
    m_lights = bpy.data.materials.get("4ltclstr_mat02_LIGHTS1")
    emit_ok = True
    if m_lights and get_bsdf(m_lights):
        b = get_bsdf(m_lights)
        if "Emission Strength" in b.inputs and b.inputs["Emission Strength"].default_value > 1e-4:
            emit_ok = False
    # Verificar aduanaseniat_mat01 usando aerial_grass_rock
    m_ad1 = bpy.data.materials.get("aduanaseniat_mat01_ADUANASENIAT1")
    ad1_ok = bool(m_ad1 and any(n.type == "TEX_IMAGE" and n.image and "aerial_grass_rock" in n.image.name.lower() for n in m_ad1.node_tree.nodes))
    v6_ok = len(pbr_errors) == 0 and has_lp and hdri_cs_ok and emit_ok and ad1_ok
    _record(
        results,
        "V6",
        "Cumplimiento PBR Blender 3.6",
        v6_ok,
        f"pbr_errors={pbr_errors}, lightpath={has_lp}, hdri_linear={hdri_cs_ok}, lights1_no_emit={emit_ok}, aduana_grass_pbr={ad1_ok}",
    )

    # V7 — Terreno Multi-Resolución (z16 < z18 < z19 < aprons)
    o_base = bpy.data.objects.get("SVBC_Terreno_Satelital")
    o_z18 = bpy.data.objects.get("M4_Terreno_Ortofoto_IUAC_z18")
    o_z19 = bpy.data.objects.get("M4_Terreno_Ortofoto_IUAC_z19")
    z_ok = False
    shadow_ok = False
    res_ok = False
    if o_base and o_z18 and o_z19:
        zb = min((o_base.matrix_world @ Vector(c)).z for c in o_base.bound_box)
        z18 = min((o_z18.matrix_world @ Vector(c)).z for c in o_z18.bound_box)
        z19 = min((o_z19.matrix_world @ Vector(c)).z for c in o_z19.bound_box)
        z_ok = zb < z18 < z19 < -0.055
        shadow_ok = (not o_z18.visible_shadow) and (not o_z19.visible_shadow)
        im18 = bpy.data.images.get("svbc_iuac_ortho_z18_4k.png")
        im19 = bpy.data.images.get("svbc_iuac_ortho_z19_4k.png")
        res_ok = bool(im18 and tuple(im18.size) == (4096, 4096) and im19 and tuple(im19.size) == (4096, 4096))
    _record(
        results,
        "V7",
        "Terreno Satelital Multi-Resolución",
        z_ok and shadow_ok and res_ok,
        f"z_order_ok={z_ok}, shadow_off={shadow_ok}, ortho_4k_ok={res_ok}",
    )

    # V8 — Pistas, Rodajes, Plataformas PBR y Balizas ICAO
    uv_flat_ok = True
    for mn in ("Mat_Pista_Asfalto_SVBC", "Mat_Rodaje_Asfalto_SVBC", "Mat_Plataforma_Concreto_SVBC"):
        m = bpy.data.materials.get(mn)
        has_nm = bool(m and any(n.type == "NORMAL_MAP" for n in m.node_tree.nodes))
        has_bmp = bool(m and any(n.type == "BUMP" for n in m.node_tree.nodes))
        flat = bool(m and all(n.projection == "FLAT" for n in m.node_tree.nodes if n.type == "TEX_IMAGE"))
        if not (has_nm and has_bmp and flat):
            uv_flat_ok = False
    rwy_nums = sum(1 for n in ("15", "33", "02", "20") if bpy.data.objects.get(f"M4_Pista_Numero_{n}") is not None)
    d_col = bpy.data.collections.get("M4_SVBC_Detalles_Prioritarios")
    n_bal_rwy = sum(1 for o in d_col.objects if o.name.startswith("M4_Baliza_Rwy")) if d_col else 0
    n_bal_thr = sum(1 for o in d_col.objects if o.name.startswith("M4_Baliza_Umbral_")) if d_col else 0
    n_bal_twy = sum(1 for o in d_col.objects if o.name.startswith("M4_Baliza_Twy_")) if d_col else 0
    has_decal_objs = all(
        bpy.data.objects.get(on) is not None
        for on in ("M4_Pistas_Hombros_Bitumen", "M4_Pistas_Huellas_Caucho", "M4_Pistas_Barras_TDZ", "M4_Plataforma_Demarcacion_IUAC")
    )
    v8_ok = uv_flat_ok and rwy_nums == 4 and has_decal_objs and n_bal_rwy >= 180 and n_bal_thr == 32 and n_bal_twy == 8
    _record(
        results,
        "V8",
        "Pistas PBR y Balizas ICAO",
        v8_ok,
        f"uv_flat_nm_bump={uv_flat_ok}, nums={rwy_nums}/4, decals={has_decal_objs}, bal_rwy={n_bal_rwy}, thr_green={n_bal_thr}, twy_blue={n_bal_twy}",
    )

    # V9 — Auditoría Geométrica Vegetación 3D + Reserva M3 (0 colisiones)
    svbc_cfg = empalme["sistema_coordenadas_mapa_svbc"]
    olat, olon = float(svbc_cfg["origen"]["lat"]), float(svbc_cfg["origen"]["lon"])
    rwy_defs = []
    for rw in svbc_cfg["pistas"]:
        cx, cy = _latlon_to_xy(float(rw["lat"]), float(rw["lon"]), olat, olon)
        rad = math.radians(float(rw["hdg_deg"]))
        rwy_defs.append((cx, cy, math.sin(rad), math.cos(rad), float(rw["length_m"]) * 0.5 + 30.0, 44.0))

    pavement_tris = []
    for oname in ("SVBC_Plataformas_Aprons", "SVBC_Calles_de_Rodaje"):
        obj = bpy.data.objects.get(oname)
        if obj and obj.type == "MESH":
            mw = obj.matrix_world
            mesh = obj.data
            mesh.calc_loop_triangles()
            vxy = [(mw @ v.co).xy for v in mesh.vertices]
            for tri in mesh.loop_triangles:
                a, b, c = vxy[tri.vertices[0]], vxy[tri.vertices[1]], vxy[tri.vertices[2]]
                mnx, mxx = min(a[0], b[0], c[0]), max(a[0], b[0], c[0])
                mny, mxy = min(a[1], b[1], c[1]), max(a[1], b[1], c[1])
                if mxx < -400 or mnx > 520 or mxy < -650 or mny > 580:
                    continue
                pavement_tris.append((a[0], a[1], b[0], b[1], c[0], c[1], mnx, mxx, mny, mxy))

    excl_boxes = [
        (-116.0, 112.0, -108.0, 44.0, "Terminal_2_M1M2_Core"),
        (-116.0, 10.0, 40.0, 82.0, "Terminal_2_Ala_Norte"),
    ]
    m3_poly: list[tuple[float, float]] | None = None
    m3_path = M3_ANALISIS_JSON if M3_ANALISIS_JSON.is_file() else (M3_TMP_JSON if M3_TMP_JSON.is_file() else None)
    if m3_path is not None:
        try:
            m3_data = json.loads(m3_path.read_text(encoding="utf-8"))
            raw_poly = (
                m3_data.get("reserva_para_m4", {}).get("poligono_svbc_m")
                or m3_data.get("poligono_macro_svbc_m")
            )
            if raw_poly:
                m3_poly = [(float(p[0]), float(p[1])) for p in raw_poly]
        except Exception:
            m3_poly = None
    if m3_poly is None:
        excl_boxes.append((235.0, 460.0, 105.0, 500.0, "M3_reserva_ovalo_este"))
        excl_boxes.append((55.0, 240.0, -115.0, 65.0, "M3_reserva_estacionamiento_t2"))
    for cname in ("03_Edificios_Terminales_IUAC", "04_Hangares_y_Base_Aerea", "06_Aeronaves_y_Vehiculos"):
        col = bpy.data.collections.get(cname)
        if col is None:
            continue
        pad = 12.5 if cname == "06_Aeronaves_y_Vehiculos" else 6.0
        for o in col.objects:
            if o.type != "MESH" or o.name in ("Terminal_2", "HANAGARES_2", "HANAGARES_1"):
                continue
            pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
            mnx, mxx = min(p.x for p in pts), max(p.x for p in pts)
            mny, mxy = min(p.y for p in pts), max(p.y for p in pts)
            if mxx < -380 or mnx > 520 or mxy < -640 or mny > 560:
                continue
            excl_boxes.append((mnx - pad, mxx + pad, mny - pad, mxy + pad, o.name))

    # Incluir nuevos edificios M4_Edif_* (pad=1.0 m) para garantizar 0 colisiones vegetación <-> edificios
    m4_edif_boxes: list[tuple[float, float, float, float, str]] = []
    if d_col:
        for eo in d_col.objects:
            if eo.type == "MESH" and eo.name.startswith("M4_Edif_"):
                pts = [eo.matrix_world @ Vector(c) for c in eo.bound_box]
                mnx, mxx = min(p.x for p in pts), max(p.x for p in pts)
                mny, mxy = min(p.y for p in pts), max(p.y for p in pts)
                m4_edif_boxes.append((mnx - 1.0, mxx + 1.0, mny - 1.0, mxy + 1.0, eo.name))

    # Grillas XY de geometría real de HANAGARES_2 y HANAGARES_1
    def _build_xy_grid(obj_name: str, min_z: float | None = None) -> list[tuple[float, float]]:
        out: list[tuple[float, float]] = []
        obj = bpy.data.objects.get(obj_name)
        if obj and obj.type == "MESH" and obj.data:
            mw_o = obj.matrix_world
            seen: set[tuple[int, int]] = set()
            for v in obj.data.vertices:
                wp = mw_o @ v.co
                if min_z is not None and wp.z <= min_z:
                    continue
                cell = (int(math.floor(wp.x)), int(math.floor(wp.y)))
                if cell not in seen:
                    seen.add(cell)
                    out.append((float(wp.x), float(wp.y)))
        return out

    h2_pts = _build_xy_grid("HANAGARES_2", min_z=None)
    h1_pts = _build_xy_grid("HANAGARES_1", min_z=0.3)

    def _inst_xy(inst: bpy.types.Object) -> tuple[float, float]:
        if inst.type == "MESH":
            return float(inst.matrix_world.translation.x), float(inst.matrix_world.translation.y)
        x, y = float(inst.matrix_world.translation.x), float(inst.matrix_world.translation.y)
        tc = inst.instance_collection
        if tc and tc.objects:
            pts_w = []
            for sub in tc.objects:
                if sub.type == "MESH" and sub.data and sub.data.vertices:
                    mw_sub = inst.matrix_world @ sub.matrix_world
                    pts_w.extend(mw_sub @ Vector(c) for c in sub.bound_box)
            if pts_w:
                x = sum(p.x for p in pts_w) / len(pts_w)
                y = sum(p.y for p in pts_w) / len(pts_w)
        return x, y

    v_col = bpy.data.collections.get("M4_SVBC_Vegetacion_Entorno_IUAC")
    collisions = []
    banned = []
    veg_total = 0
    if v_col:
        for inst in v_col.objects:
            veg_total += 1
            if "palm_b" in inst.name or "shade_b" in inst.name:
                banned.append(inst.name)
            x, y = _inst_xy(inst)
            hit = None
            for cx, cy, fx, fy, hl, hw in rwy_defs:
                dx, dy = x - cx, y - cy
                if abs(dx * fx + dy * fy) <= hl and abs(dx * fy - dy * fx) <= hw:
                    hit = "runway"
                    break
            if hit is None:
                for mnx, mxx, mny, mxy, lbl in excl_boxes + m4_edif_boxes:
                    if mnx <= x <= mxx and mny <= y <= mxy:
                        hit = lbl
                        break
            if hit is None and h2_pts and any(math.hypot(x - hx, y - hy) < 6.0 for hx, hy in h2_pts):
                hit = "HANAGARES_2_geom"
            if hit is None and h1_pts and any(math.hypot(x - hx, y - hy) < 3.5 for hx, hy in h1_pts):
                hit = "HANAGARES_1_geom"
            if hit is None and m3_poly is not None:
                if _point_in_poly(x, y, m3_poly):
                    hit = "M3_poligono_svbc"
                else:
                    n_m3 = len(m3_poly)
                    for i_m3 in range(n_m3):
                        ax, ay = m3_poly[i_m3]
                        bx, by = m3_poly[(i_m3 + 1) % n_m3]
                        if _dist_to_seg(x, y, ax, ay, bx, by) < 5.0:
                            hit = "M3_margen_5m"
                            break
            if hit is None:
                for ax, ay, bx, by, cx, cy, mnx, mxx, mny, mxy in pavement_tris:
                    if x < mnx - 3.0 or x > mxx + 3.0 or y < mny - 3.0 or y > mxy + 3.0:
                        continue
                    if _point_in_tri(x, y, ax, ay, bx, by, cx, cy):
                        hit = "pavement_tri"
                        break
            if hit is not None:
                collisions.append(f"{inst.name}@{hit}({x:.1f},{y:.1f})")

    # Auditar props reales M4_Prop_* y edificios elevados M4_Edif_* (0 colisiones en pistas/M3/HANAGARES_1/2/cuerpo aduanaseniat)
    prop_total = 0
    edif_total = 0
    prop_bad = []
    if d_col:
        for po in d_col.objects:
            if po.name.startswith("M4_Edif_") and po.type == "MESH":
                edif_total += 1
                ex, ey = float(po.matrix_world.translation.x), float(po.matrix_world.translation.y)
                for cx, cy, fx, fy, hl, hw in rwy_defs:
                    dx, dy = ex - cx, ey - cy
                    if abs(dx * fx + dy * fy) <= hl and abs(dx * fy - dy * fx) <= hw:
                        prop_bad.append(f"{po.name}:runway")
                        break
                if m3_poly is not None and _point_in_poly(ex, ey, m3_poly):
                    prop_bad.append(f"{po.name}:M3")
                continue
            if not po.name.startswith("M4_Prop_"):
                continue
            prop_total += 1
            x, y = float(po.matrix_world.translation.x), float(po.matrix_world.translation.y)
            z_min = min((po.matrix_world @ Vector(c)).z for c in po.bound_box)
            if not (-0.22 <= z_min <= 0.55):
                prop_bad.append(f"{po.name}:z={z_min:.2f}")
            for cx, cy, fx, fy, hl, hw in rwy_defs:
                dx, dy = x - cx, y - cy
                if abs(dx * fx + dy * fy) <= hl and abs(dx * fy - dy * fx) <= hw:
                    prop_bad.append(f"{po.name}:runway")
                    break
            if m3_poly is not None and _point_in_poly(x, y, m3_poly):
                prop_bad.append(f"{po.name}:M3")
            if 185.1 <= x <= 210.9 and -245.9 <= y <= -220.8:
                prop_bad.append(f"{po.name}:aduana_body")
            if h2_pts:
                if any(math.hypot(x - hx, y - hy) < 1.5 for hx, hy in h2_pts):
                    prop_bad.append(f"{po.name}:HANAGARES_2")
            if h1_pts:
                if any(math.hypot(x - hx, y - hy) < 1.5 for hx, hy in h1_pts):
                    prop_bad.append(f"{po.name}:HANAGARES_1")

    # Auditoría SAT 2D edificio-vs-edificio y edificio-vs-obstáculos (convex hull real en espacio mundo, sep >= 0.50 m)
    def _convex_hull_2d(pts_xy: list[tuple[float, float]]) -> list[tuple[float, float]]:
        u = sorted({(round(p[0], 3), round(p[1], 3)) for p in pts_xy})
        if len(u) <= 2:
            return u
        def _cross(o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
            return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
        lo: list[tuple[float, float]] = []
        for p in u:
            while len(lo) >= 2 and _cross(lo[-2], lo[-1], p) <= 0:
                lo.pop()
            lo.append(p)
        hi: list[tuple[float, float]] = []
        for p in reversed(u):
            while len(hi) >= 2 and _cross(hi[-2], hi[-1], p) <= 0:
                hi.pop()
            hi.append(p)
        return lo[:-1] + hi[:-1]

    def _sat_min_sep(pA: list[tuple[float, float]], pB: list[tuple[float, float]]) -> float:
        axes: list[tuple[float, float]] = []
        for poly in (pA, pB):
            n_p = len(poly)
            for i_p in range(n_p):
                a, b = poly[i_p], poly[(i_p + 1) % n_p]
                L = math.hypot(b[0] - a[0], b[1] - a[1])
                if L > 1e-9:
                    axes.append((-(b[1] - a[1]) / L, (b[0] - a[0]) / L))
        max_sep = -1e9
        for ax, ay in axes:
            prA = [q[0] * ax + q[1] * ay for q in pA]
            prB = [q[0] * ax + q[1] * ay for q in pB]
            sep = max(min(prB) - max(prA), min(prA) - max(prB))
            if sep > max_sep:
                max_sep = sep
        return max_sep

    edif_hulls: list[tuple[str, list[tuple[float, float]]]] = []
    if d_col:
        for eo in d_col.objects:
            if eo.name.startswith("M4_Edif_") and eo.type == "MESH" and eo.data and eo.data.vertices:
                mw_e = eo.matrix_world
                pts_e = [((mw_e @ v.co).x, (mw_e @ v.co).y) for v in eo.data.vertices]
                edif_hulls.append((eo.name, _convex_hull_2d(pts_e)))
    obs_hulls: list[tuple[str, list[tuple[float, float]]]] = [
        ("panther", [(-74.2, -122.7), (-67.7, -122.7), (-67.7, -109.7), (-74.2, -109.7)]),
        ("T2_small_gray_SE", [(20.87, -103.25), (47.93, -103.25), (47.93, -74.92), (20.87, -74.92)]),
        ("H1_small_bldg_south", [(76.51, 57.0), (128.67, 57.0), (128.67, 79.73), (76.51, 79.73)]),
    ]
    edif_coll: list[str] = []
    min_sat_sep = 999.0
    for i_e in range(len(edif_hulls)):
        nA, hA = edif_hulls[i_e]
        for j_e in range(i_e + 1, len(edif_hulls)):
            nB, hB = edif_hulls[j_e]
            sep = _sat_min_sep(hA, hB)
            min_sat_sep = min(min_sat_sep, sep)
            if sep < 0.50:
                edif_coll.append(f"{nA}<->{nB}:{sep:+.2f}m")
        for nO, hO in obs_hulls:
            sep = _sat_min_sep(hA, hO)
            min_sat_sep = min(min_sat_sep, sep)
            if sep < 0.50:
                edif_coll.append(f"{nA}<->{nO}:{sep:+.2f}m")

    # Auditar flota civil M4_Aircraft_* (en suelo, 0 colisiones pistas/M3/Terminal_2/pares, sin bk_exec_jet)
    ac_objs = [o for o in d_col.objects if o.name.startswith("M4_Aircraft_") and o.type == "MESH"] if d_col else []
    ac_bad: list[str] = []
    ac_hulls: list[tuple[str, list[tuple[float, float]]]] = []
    for ao in ac_objs:
        mw_a = ao.matrix_world
        z_min_a = min((mw_a @ Vector(c)).z for c in ao.bound_box)
        ax, ay = float(mw_a.translation.x), float(mw_a.translation.y)
        if not (-0.15 <= z_min_a <= 0.35):
            ac_bad.append(f"{ao.name}:z={z_min_a:.2f}")
        for cx, cy, fx, fy, hl, hw in rwy_defs:
            dx, dy = ax - cx, ay - cy
            if abs(dx * fx + dy * fy) <= hl and abs(dx * fy - dy * fx) <= hw:
                ac_bad.append(f"{ao.name}:runway")
                break
        if m3_poly is not None and _point_in_poly(ax, ay, m3_poly):
            ac_bad.append(f"{ao.name}:M3")
        if -116.0 <= ax <= 112.0 and -108.0 <= ay <= 44.0:
            ac_bad.append(f"{ao.name}:Terminal_2")
        if ao.data and ao.data.vertices:
            pts_a = [((mw_a @ v.co).x, (mw_a @ v.co).y) for v in ao.data.vertices]
            ac_hulls.append((ao.name, _convex_hull_2d(pts_a)))
    for i_a in range(len(ac_hulls)):
        nA, hA = ac_hulls[i_a]
        for j_a in range(i_a + 1, len(ac_hulls)):
            nB, hB = ac_hulls[j_a]
            sep_a = _sat_min_sep(hA, hB)
            if sep_a < 0.25:
                ac_bad.append(f"{nA}<->{nB}:{sep_a:+.2f}m")
    mil_leak = [o.name for o in bpy.data.objects if "bk_exec_jet" in o.name.lower()] + [
        im.name for im in bpy.data.images if "bk_exec_jet" in im.name.lower()
    ]
    n_seniat = sum(1 for o in d_col.objects if o.name.startswith("M4_SENIAT_")) if d_col else 0
    n_h1 = sum(1 for o in d_col.objects if o.name.startswith("M4_H1_")) if d_col else 0
    n_h2 = sum(1 for o in d_col.objects if o.name.startswith("M4_H2_")) if d_col else 0
    n_gse = sum(1 for o in d_col.objects if o.name.startswith("M4_GSE_")) if d_col else 0

    # Auditoría BVH 3D exacta en espacio mundo (GSE<->GSE, GSE<->Aircraft, Prop<->Prop)
    def _world_bvh(obj: bpy.types.Object) -> BVHTree:
        bm_b = bmesh.new()
        bm_b.from_mesh(obj.data)
        bmesh.ops.transform(bm_b, matrix=obj.matrix_world, verts=bm_b.verts)
        bmesh.ops.triangulate(bm_b, faces=bm_b.faces)
        bm_b.verts.ensure_lookup_table()
        bm_b.faces.ensure_lookup_table()
        verts_b = [v.co.copy() for v in bm_b.verts]
        polys_b = [tuple(v.index for v in f.verts) for f in bm_b.faces]
        bm_b.free()
        return BVHTree.FromPolygons(verts_b, polys_b)

    def _bbox_w(obj: bpy.types.Object) -> tuple[float, float, float, float, float, float]:
        pts_b = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        return (
            min(p.x for p in pts_b), max(p.x for p in pts_b),
            min(p.y for p in pts_b), max(p.y for p in pts_b),
            min(p.z for p in pts_b), max(p.z for p in pts_b),
        )

    def _aabb_ov(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
        return a[0] < b[1] and a[1] > b[0] and a[2] < b[3] and a[3] > b[2] and a[4] < b[5] and a[5] > b[4]

    bvh_hits: list[str] = []
    gse_objs = sorted([o for o in d_col.objects if o.name.startswith("M4_GSE_") and o.type == "MESH"], key=lambda x: x.name) if d_col else []
    prop_mesh_objs = sorted([o for o in d_col.objects if o.name.startswith("M4_Prop_") and o.type == "MESH"], key=lambda x: x.name) if d_col else []
    bvh_cache: dict[str, BVHTree] = {}
    bb_cache: dict[str, tuple[float, float, float, float, float, float]] = {}

    def _get_bvh_c(o: bpy.types.Object) -> BVHTree:
        if o.name not in bvh_cache:
            bvh_cache[o.name] = _world_bvh(o)
        return bvh_cache[o.name]

    def _get_bb_c(o: bpy.types.Object) -> tuple[float, float, float, float, float, float]:
        if o.name not in bb_cache:
            bb_cache[o.name] = _bbox_w(o)
        return bb_cache[o.name]

    for i_g, g1 in enumerate(gse_objs):
        for g2 in gse_objs[i_g + 1 :]:
            if _aabb_ov(_get_bb_c(g1), _get_bb_c(g2)):
                ov = _get_bvh_c(g1).overlap(_get_bvh_c(g2))
                if ov:
                    bvh_hits.append(f"{g1.name}<->{g2.name}:{len(ov)}")
        for ao in ac_objs:
            if _aabb_ov(_get_bb_c(g1), _get_bb_c(ao)):
                ov = _get_bvh_c(g1).overlap(_get_bvh_c(ao))
                if ov:
                    bvh_hits.append(f"{g1.name}<->{ao.name}:{len(ov)}")

    for i_p, p1 in enumerate(prop_mesh_objs):
        for p2 in prop_mesh_objs[i_p + 1 :]:
            if _aabb_ov(_get_bb_c(p1), _get_bb_c(p2)):
                ov = _get_bvh_c(p1).overlap(_get_bvh_c(p2))
                if ov:
                    bvh_hits.append(f"{p1.name}<->{p2.name}:{len(ov)}")

    # Auditoría exacta por vértice de TODOS los MESH en M4_SVBC_Detalles_Prioritarios vs polígono M3
    m3_vert_hits: list[str] = []
    if d_col and m3_poly is not None:
        for obj_d in d_col.objects:
            if obj_d.type != "MESH" or not obj_d.data or not obj_d.data.vertices:
                continue
            mw_d = obj_d.matrix_world
            n_in = sum(1 for v in obj_d.data.vertices if _point_in_poly((mw_d @ v.co).x, (mw_d @ v.co).y, m3_poly))
            if n_in > 0:
                m3_vert_hits.append(f"{obj_d.name}:{n_in}v")

    v9_ok = (
        veg_total >= 400
        and prop_total >= 35
        and edif_total >= 16
        and len(ac_objs) >= 12
        and len(mil_leak) == 0
        and len(ac_bad) == 0
        and len(banned) == 0
        and len(collisions) == 0
        and len(prop_bad) == 0
        and len(edif_coll) == 0
        and len(bvh_hits) == 0
        and len(m3_vert_hits) == 0
    )
    _record(
        results,
        "V9",
        "Vegetación 3D, Props, Edificios, Hangares/SENIAT y Flota Civil",
        v9_ok,
        (
            f"veg={veg_total}, props={prop_total}, edif={edif_total}, ac={len(ac_objs)}, "
            f"seniat={n_seniat}, h1={n_h1}, h2={n_h2}, gse={n_gse}, "
            f"sat_min={min_sat_sep:+.2f}m, edif_coll={edif_coll[:4]}, ac_bad={ac_bad[:4]}, "
            f"bvh_hits={bvh_hits[:6]}, m3_vert_hits={m3_vert_hits[:4]}, "
            f"mil_leak={mil_leak}, banned={banned}, veg_coll={len(collisions)}, prop_bad={prop_bad[:5]}"
        ),
    )

    # V10 — QA Visual 8 PNGs, Cero Magenta y Entregables Drive
    qa_expected = DRIVE_FOLDERS["qa"][1]
    missing_pngs = [f for f in qa_expected if not (qa_dir / f).is_file()]
    magenta_report = {}
    if not missing_pngs:
        chk_code = r'''
import json, sys, numpy as np
from pathlib import Path
from PIL import Image
qa_dir = Path(sys.argv[1])
files = json.loads(sys.argv[2])
out = {}
for fn in files:
    im = Image.open(qa_dir / fn).convert("RGB")
    arr = np.asarray(im)
    mag = int(((arr[:,:,0] > 220) & (arr[:,:,1] < 40) & (arr[:,:,2] > 220)).sum())
    out[fn] = {"size": list(im.size), "magenta_px": mag}
print(json.dumps(out))
'''
        raw = subprocess.check_output(["python3", "-c", chk_code, str(qa_dir), json.dumps(qa_expected)], text=True)
        magenta_report = json.loads(raw)
    bad_png = [k for k, v in magenta_report.items() if v["magenta_px"] > 10 or (k != "00_m4_comparativa_antes_despues.png" and (v["size"][0] < 1280 or v["size"][1] < 720))]

    drive_missing = []
    if check_drive:
        for grp, (fid, names) in DRIVE_FOLDERS.items():
            raw = subprocess.check_output(["gdrive", "readonly", "ls", fid, "--max", "0", "--json"], text=True)
            data = json.loads(raw) if raw.strip() else []
            items = data["files"] if isinstance(data, dict) and "files" in data else data
            present = {it["name"] for it in items}
            for nm in names:
                if nm not in present:
                    drive_missing.append(f"{grp}/{nm}")

    # Informativo: estado de sincronización remota GitHub
    gh_synced = False
    try:
        local_sha = subprocess.check_output(["git", "-C", str(PROJECT_ROOT), "rev-parse", "HEAD"], text=True).strip()
        rem_out = subprocess.check_output(["git", "-C", str(PROJECT_ROOT), "ls-remote", "origin", "refs/heads/mod/m4-ecosistema-svbc"], text=True).strip()
        rem_sha = rem_out.split()[0] if rem_out else ""
        gh_synced = (local_sha == rem_sha)
    except Exception:
        pass

    v10_ok = len(missing_pngs) == 0 and len(bad_png) == 0 and (not check_drive or len(drive_missing) == 0)
    _record(
        results,
        "V10",
        "QA Visual (0 magenta) y Entregables Drive",
        v10_ok,
        f"missing_pngs={missing_pngs}, bad_png={bad_png}, drive_checked={check_drive}, drive_missing={drive_missing}, github_synced={gh_synced}",
    )

    passed = sum(1 for r in results if r["status"] == "PASS")
    summary = {
        "passed": passed,
        "total": len(results),
        "all_pass": passed == len(results),
        "github_synced": gh_synced,
        "checks": results,
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[VERIFICAR M4] Resultado: {passed}/{len(results)} PASS | JSON: {OUT_JSON}")
    if passed != len(results):
        sys.exit(2)


if __name__ == "__main__":
    main()
