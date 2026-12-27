"""Tests unitarios y de gobernanza para los Planos Técnicos Internos del Modelo 3D.

Verifica:
- Funciones geométricas puras de `extraer_geometria_3d.py` sin requerir Blender.
- Validación de esquema JSON y generación end-to-end (5 PDFs + compilado 5 págs + 5 PNGs + README).
- Coherencia del JSON real extraído (si existe en entorno local).
- Aislamiento estricto: 0 cambios a `03_Recursos y Scripts/Scripts/` o `01_Entregables y Finales/`,
  0 binarios (.pdf/.png/.blend) bajo `scripts/planos_3d_internos/`, y 0 `SyntaxWarning`.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import warnings
from pathlib import Path

import pytest
from PIL import Image

from scripts.planos_3d_internos import (
    BANNER_BOTTOM,
    BANNER_TOP,
    DISCLAIMER_LINE,
    EXPECTED_BLEND_MD5,
    EXPECTED_COMMIT,
    SCHEMA_VERSION,
    validate_extracted_schema,
)
from scripts.planos_3d_internos.extraer_geometria_3d import (
    EAST_NE_MOD_34V_LOCAL_B,
    classify_arch_role,
    extract_top_boundary_segments,
    polygon_area_2d,
    project_orthographic_faces,
    slice_triangles_z,
)
from scripts.planos_3d_internos.generar_planos_modelo_3d import (
    SHEET_FILENAMES,
    generate_all,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PKG_DIR = REPO_ROOT / "scripts" / "planos_3d_internos"
LIVE_JSON_CANDIDATES = (
    Path(os.environ["IUAC_PLANOS_3D_JSON"]) if os.environ.get("IUAC_PLANOS_3D_JSON") else None,
    Path("/home/antigravity/work_vial_w3/planos_3d/output/geometria_3d_extraida.json"),
)


def _make_synthetic_payload() -> dict:
    """Construye un payload JSON mínimo válido para pruebas end-to-end sin Blender."""
    box_view = {
        "view": "sur",
        "u_range": [-10.0, 20.0],
        "v_range": [0.0, 16.5],
        "face_count": 2,
        "polys": [
            {"r": "wall_blue", "p": [[-10.0, 0.0], [20.0, 0.0], [20.0, 4.4], [-10.0, 4.4]]},
            {"r": "glass", "p": [[-4.0, 14.0], [1.0, 14.0], [1.0, 16.0], [-4.0, 16.0]]},
        ],
    }
    return {
        "metadata": {
            "schema_version": SCHEMA_VERSION,
            "source_blend_name": "09_MAESTRO_REALISMO.blend",
            "source_blend_size_bytes": 1435130095,
            "source_blend_md5": EXPECTED_BLEND_MD5,
            "git_commit": EXPECTED_COMMIT,
            "extracted_at_utc": "2026-12-26T22:00:00Z",
            "blender_version": "3.6.23",
            "read_only": True,
            "iuac_root": {
                "object_name": "INT_FINAL_Edificio_IUAC_Root",
                "location_svbc_m": [-47.14, 16.39, 0.105],
                "rotation_z_deg": 100.217,
                "north_azimuth_deg": 349.77,
                "origin_gps": {"lat": 10.107926, "lon": -64.685611, "elev_m": 5.0},
                "anchor_pb_02b_local_b": [3.44, 0.44, 0.0],
            },
        },
        "sheet_01_pb": {
            "coord_frame": "local_b",
            "perimeter_34v": [{"id": pid, "x": x, "y": y} for pid, x, y in EAST_NE_MOD_34V_LOCAL_B],
            "west_outline_edges": [],
            "main_entrance": [8.60, 0.44],
            "bbox_34v_measured": {"x_min": 20.47, "x_max": 42.48, "y_min": -0.47, "y_max": 45.60},
            "auditorio_y_max_measured_m": 34.75,
            "pb_02b_object_count": 10,
            "walls": [[0.0, 0.0, 30.0, 0.0], [30.0, 0.0, 30.0, 6.49]],
            "doors": [[7.4, 0.44, 9.8, 0.44]],
            "windows": [[3.6, 0.44, 7.4, 0.44]],
            "stairs_cols": [],
            "furniture": [],
            "rooms_measured": [
                {"code": "PB-01", "name": "Recepción", "bbox_local_b": [3.44, 12.2, 0.44, 7.6], "area_m2": 62.7},
                {"code": "PB-09", "name": "Auditorio", "bbox_local_b": [0.44, 18.94, 29.44, 34.75], "area_m2": 98.2},
            ],
            "total_measured_useful_area_m2": 160.9,
        },
        "sheet_02_azotea": {
            "coord_frame": "local_b",
            "perimeter_34v": [{"id": pid, "x": x, "y": y} for pid, x, y in EAST_NE_MOD_34V_LOCAL_B],
            "slabs": [
                {"name": "PB_Azotea_Este_Modificada_34v", "bbox": [20.65, 42.36, 0.35, 35.95, 3.45, 3.89], "area_m2": 450.0, "z_top_m": 3.89, "z_min_m": 3.45, "polys": []}
            ],
            "dividing_wall": [{"name": "Azotea_Muro_Divisorio_Airside", "bbox": [20.6, 42.46, 28.4, 28.72, 3.89, 5.2], "area_m2": 7.0, "z_top_m": 5.2, "z_min_m": 3.89, "polys": []}],
            "dividing_wall_x_max_m": 42.46,
            "half_walls": [],
            "eave_se": {"name": "IUAC_Alero_Gris_Volado", "bbox": [24.25, 30.35, -0.62, 1.65, 3.45, 3.9], "area_m2": 13.8, "z_top_m": 3.9, "z_min_m": 3.45, "polys": []},
            "eave_se_x_max_m": 30.35,
            "barandal_posts": [{"x": 30.2, "y": 2.0 + i * 0.5, "z_min": 4.45, "z_max": 5.42} for i in range(46)],
            "barandal_posts_count": 46,
            "barandal_34v_segs": [[30.2, 2.0, 30.2, 6.5]],
            "barandal_other_segs": [],
            "equipment": [{"name": "Azotea_Tanque_Agua_Negro_NE", "bbox": [26.47, 27.83, 26.17, 27.53, 3.89, 5.14], "center": [27.15, 26.85], "label": "Tanque Agua NE"}],
        },
        "sheet_03_pisos_superiores": {
            "coord_frame": "local_b",
            "planta_alta": {"bbox": [-27.9, 4.4, -1.4, 31.5, 4.44, 8.04], "z_floor_m": 4.61, "z_cut_m": 5.60, "envelope_area_m2": 1062.0, "walls": [[-20, 0, 0, 0]], "doors": [], "windows": [], "stairs_cols": [], "furniture": []},
            "piso2_app": {"bbox_xy": [-9.0, 2.5, 18.0, 39.0], "z_floor_m": 8.06, "z_ceiling_m": 11.36, "z_cut_m": 9.10, "app_room_area_m2": 32.9, "walls": [[-5.8, 27.25, -0.2, 27.25]], "doors": [], "windows": [], "stairs_cols": [], "furniture": []},
            "piso3_twr": {"bbox_xy": [-7.0, 1.0, 26.8, 34.2], "z_floor_m": 13.18, "z_ceiling_m": 16.55, "z_cut_m": 14.30, "twr_cabin_area_m2": 15.2, "walls": [[-5.03, 28.37, -1.13, 28.37]], "doors": [], "windows": [], "stairs_cols": [], "furniture": []},
            "levels_summary": [
                {"level": "PB (Ala Este 02B)", "collection": "PB_Ala_Este_02B_Integrada", "z_floor_m": 0.0, "z_top_m": 3.45, "z_cut_m": 1.2},
                {"level": "Planta Alta (PA)", "collection": "M1_PA_Planta_Alta_Integrada", "z_floor_m": 4.61, "z_top_m": 8.04, "z_cut_m": 5.6},
                {"level": "Piso 2 (Sala APP)", "collection": "M5_APP_Simulador_Interior", "z_floor_m": 8.06, "z_top_m": 11.36, "z_cut_m": 9.1},
                {"level": "Piso 3 (Cabina TWR)", "collection": "M2_TWR_Interior_Realista", "z_floor_m": 13.18, "z_top_m": 16.55, "z_cut_m": 14.3},
            ],
        },
        "sheet_04_svbc": {
            "coord_frame": "SVBC_WGS84_ENU_meters",
            "iuac_footprint_enu": [[-50.0, 10.0], [-30.0, 10.0], [-30.0, 35.0], [-50.0, 35.0]],
            "runways_taxiways": [{"name": "SVBC_Pistas_15_33_y_02_20", "polys": [[[-100, -50], [100, -50], [100, -20], [-100, -20]]]}],
            "buildings": [{"name": "SVBC_Terminal", "polys": [[[260, -450], [360, -450], [360, -390], [260, -390]]]}],
            "parking": [],
            "roads_b1": [{"name": "M3_Av_Aeropuerto_Calzada_Norte", "polys": [[[150, 0], [160, 0], [160, 100], [150, 100]]]}],
            "roads_b2": [],
            "roads_b3": [{"name": "B3_SEG09C_CORR06_Loop_Terminal_Asfalto", "polys": [[[320, -400], [330, -400], [330, -350], [320, -350]]]}],
            "medians_curbs": [],
            "fleet_v01_v14": [{"name": f"M3_Vehiculo_Via_{i:02d}", "x": 155.0, "y": 5.0 * i, "z": 0.0, "azimuth_deg": 0.0} for i in range(1, 15)],
        },
        "sheet_05_alzados": {
            "coord_frame": "local_b",
            "z_reference_lines_m": [{"z": 0.0, "label": "PB (+0.00)"}, {"z": 16.55, "label": "Cub. TWR (+16.55)"}],
            "views": {
                "sur": box_view,
                "norte": {**box_view, "view": "norte"},
                "este": {**box_view, "view": "este"},
                "oeste": {**box_view, "view": "oeste"},
            },
            "differences_vs_official": [
                {"elemento": "Perímetro 34v", "plano_oficial": "OSM 36v", "modelo_3d_f5f1b32": "u0..u11", "motivo": "Satélite z=20"}
            ],
        },
    }


def test_geometry_helpers() -> None:
    assert polygon_area_2d([[0, 0], [4, 0], [4, 3], [0, 3]]) == pytest.approx(12.0)

    # Corte horizontal de pared vertical triangularizada (x en [0, 5], y=2, z en [0, 3])
    tris = [
        ((0.0, 2.0, 0.0), (5.0, 2.0, 0.0), (5.0, 2.0, 3.0)),
        ((0.0, 2.0, 0.0), (5.0, 2.0, 3.0), (0.0, 2.0, 3.0)),
    ]
    segs = slice_triangles_z(tris, 1.2)
    assert len(segs) == 2
    assert sum(abs(s[2] - s[0]) for s in segs) == pytest.approx(5.0)
    assert min(min(s[0], s[2]) for s in segs) == pytest.approx(0.0)
    assert max(max(s[0], s[2]) for s in segs) == pytest.approx(5.0)
    assert all(s[1] == pytest.approx(2.0) and s[3] == pytest.approx(2.0) for s in segs)
    assert slice_triangles_z(tris, 5.0) == []

    # Frontera superior de quad plano (2 triángulos comparten diagonal -> deben quedar 4 aristas)
    slab_tris = [
        ((0.0, 0.0, 1.0), (4.0, 0.0, 1.0), (4.0, 3.0, 1.0)),
        ((0.0, 0.0, 1.0), (4.0, 3.0, 1.0), (0.0, 3.0, 1.0)),
    ]
    bsegs = extract_top_boundary_segments(slab_tris, min_nz=0.7)
    assert len(bsegs) == 4

    # Proyección ortográfica sur y clasificación de roles
    faces = [
        ([(0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.0, 0.0, 3.0), (0.0, 0.0, 3.0)], "wall_blue"),
        ([(0.0, 5.0, 0.0), (0.0, 5.0, 3.0), (2.0, 5.0, 3.0), (2.0, 5.0, 0.0)], "wall_white"),
    ]
    proj = project_orthographic_faces(faces, "sur", normal_dot_threshold=0.1)
    assert proj["face_count"] == 1
    assert proj["polys"][0]["r"] == "wall_blue"
    assert classify_arch_role("IUAC_Este_Ventana_Vidrio", "Glass") == "glass"
    assert classify_arch_role("IUAC_34v_Barandal_Azotea", "Rojo_Oxido") == "railing"


def test_schema_and_end_to_end_generation(tmp_path: Path) -> None:
    payload = _make_synthetic_payload()
    assert validate_extracted_schema(payload) == []
    bad = {"metadata": {}}
    assert len(validate_extracted_schema(bad)) >= 5

    json_file = tmp_path / "synthetic_geo.json"
    json_file.write_text(json.dumps(payload), encoding="utf-8")
    out_dir = tmp_path / "out"
    res = generate_all(json_file, out_dir, preview_dpi=100)

    assert len(res["pdfs"]) == 5
    for idx in range(1, 6):
        pdf_p = out_dir / f"{SHEET_FILENAMES[idx]}.pdf"
        png_p = out_dir / "previews_png" / f"{SHEET_FILENAMES[idx]}.png"
        assert pdf_p.exists() and pdf_p.stat().st_size > 10_000
        assert png_p.exists() and png_p.stat().st_size > 10_000
        with Image.open(png_p) as im:
            assert im.width >= 2000

    compiled = Path(res["compiled_pdf"])
    assert compiled.exists() and compiled.stat().st_size > 50_000
    raw_pdf = compiled.read_bytes()
    # Conteo de objetos de página (/Type /Page sin /Pages)
    page_count = len(re.findall(rb"/Type\s*/Page(?!\s*s)\b", raw_pdf))
    assert page_count == 5

    readme = Path(res["readme"]).read_text(encoding="utf-8")
    assert BANNER_TOP in readme
    assert DISCLAIMER_LINE in readme
    assert EXPECTED_BLEND_MD5 in readme


def test_live_extracted_json_if_present() -> None:
    live = next((p for p in LIVE_JSON_CANDIDATES if p is not None and p.exists()), None)
    if live is None:
        pytest.skip("JSON real extraído no presente en este entorno.")
    data = json.loads(live.read_text(encoding="utf-8"))
    assert validate_extracted_schema(data) == []
    assert data["metadata"]["source_blend_name"] == "09_MAESTRO_REALISMO.blend"
    assert data["metadata"]["source_blend_md5"] == EXPECTED_BLEND_MD5
    assert data["metadata"]["git_commit"] == EXPECTED_COMMIT
    assert len(data["sheet_01_pb"]["perimeter_34v"]) == 12
    assert len(data["sheet_01_pb"]["walls"]) > 500
    assert isinstance(data["sheet_01_pb"]["auditorio_y_max_measured_m"], (int, float))
    assert data["sheet_01_pb"]["auditorio_y_max_measured_m"] >= 34.5
    assert data["sheet_02_azotea"]["barandal_posts_count"] == 46
    assert data["sheet_02_azotea"]["dividing_wall_x_max_m"] == pytest.approx(42.46, abs=0.05)
    assert data["sheet_02_azotea"]["eave_se_wall_x_max_m"] == pytest.approx(30.35, abs=0.05)
    assert len(data["sheet_04_svbc"]["fleet_v01_v14"]) == 14
    assert len(data["sheet_04_svbc"]["roads_b3"]) == 4
    for r in data["sheet_04_svbc"]["roads_b3"]:
        assert len(r["polys"]) >= 100
    for vname in ("sur", "norte", "este", "oeste"):
        assert data["sheet_05_alzados"]["views"][vname]["face_count"] > 100


def test_isolation_governance_and_syntax() -> None:
    # 1. Ningún archivo oficial modificado respecto a origin/main
    res = subprocess.run(
        [
            "git", "-C", str(REPO_ROOT), "diff", "--name-only", "origin/main", "--",
            "03_Recursos y Scripts/Scripts/exportar_lamina_*.py",
            "03_Recursos y Scripts/Scripts/generar_todos_los_planos.py",
            "01_Entregables y Finales/Planos_IUAC_*.pdf",
        ],
        capture_output=True, text=True, check=True,
    )
    assert res.stdout.strip() == "", f"Archivos oficiales modificados: {res.stdout}"

    # 2. Cero binarios bajo scripts/planos_3d_internos/
    forbidden = [p for p in PKG_DIR.rglob("*") if p.suffix.lower() in {".pdf", ".png", ".jpg", ".jpeg", ".blend", ".exr"}]
    assert forbidden == [], f"Binarios prohibidos en paquete Git: {forbidden}"

    # 3. Cero SyntaxError / SyntaxWarning en los 4 archivos propios
    py_files = [
        PKG_DIR / "__init__.py",
        PKG_DIR / "extraer_geometria_3d.py",
        PKG_DIR / "generar_planos_modelo_3d.py",
        Path(__file__),
    ]
    with warnings.catch_warnings():
        warnings.simplefilter("error", SyntaxWarning)
        for pf in py_files:
            compile(pf.read_text(encoding="utf-8"), str(pf), "exec")
    assert BANNER_BOTTOM.endswith("AUTORIDADES")
