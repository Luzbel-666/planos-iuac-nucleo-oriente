"""Suite de pruebas unitarias y de gobernanza para Planos IUAC (`iuac_core`, SSOT, notebooks, repo)."""

from __future__ import annotations

import ast
import json
import math
import re
import subprocess
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core import frustum_culling, geo, mesh_ops, paths, render_profile, sectores, texture_swap_4k  # noqa: E402


# ---------------------------------------------------------------------------
# Tests unitarios: iuac_core.geo
# ---------------------------------------------------------------------------
def test_official_origin_matches_ssot() -> None:
    lat, lon, elev = geo.load_official_origin()
    assert lat == pytest.approx(10.107926, abs=1e-7)
    assert lon == pytest.approx(-64.685611, abs=1e-7)
    assert elev == pytest.approx(5.0, abs=1e-6)


@pytest.mark.parametrize(
    "lat,lon,h",
    [
        (10.107926, -64.685611, 5.0),     # Origen IUAC
        (10.1112242, -64.6922752, 5.0),   # Pista 15/33
        (10.1059571, -64.6894906, 5.0),   # Pista 02/20
        (10.1040534, -64.6820979, 5.0),   # Terminal Comercial SVBC
        (10.1195278, -64.6833677, 12.5),  # Av. Paparoni Norte
        (10.1514094, -64.7040361, 45.0),  # CONAS - GAES 52 (~5 km)
    ],
)
def test_wgs84_enu_roundtrip_submillimeter(lat: float, lon: float, h: float) -> None:
    e, n, u = geo.wgs84_to_enu(lat, lon, h)
    lat2, lon2, h2 = geo.enu_to_wgs84(e, n, u)
    e2, n2, u2 = geo.wgs84_to_enu(lat2, lon2, h2)
    err_m = math.sqrt((e2 - e) ** 2 + (n2 - n) ** 2 + (u2 - u) ** 2)
    assert err_m < 1e-4, f"Error ida/vuelta ENU excesivo: {err_m} m"
    assert abs(h2 - h) < 1e-4


def test_wgs84_to_enu_2d_origin_is_zero() -> None:
    e, n = geo.wgs84_to_enu_2d(10.107926, -64.685611)
    assert abs(e) < 1e-6
    assert abs(n) < 1e-6


# ---------------------------------------------------------------------------
# Tests unitarios: iuac_core.paths
# ---------------------------------------------------------------------------
def test_paths_priority_cli_env_auto(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env_dir = tmp_path / "env_root"
    cli_dir = tmp_path / "cli_root"
    env_dir.mkdir()
    cli_dir.mkdir()

    monkeypatch.setenv("IUAC_PROJECT_ROOT", str(env_dir))
    monkeypatch.setenv("IUAC_DRIVE_ROOT", str(env_dir))
    assert paths.resolve_project_root() == env_dir.resolve()
    assert paths.resolve_project_root(cli_dir) == cli_dir.resolve()
    assert paths.resolve_drive_root() == env_dir
    assert paths.resolve_drive_root(cli_dir) == cli_dir

    fake_bl = tmp_path / "fake_blender"
    fake_bl.write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setenv("IUAC_BLENDER_BIN", str(fake_bl))
    assert paths.resolve_blender_bin(version="3.6") == fake_bl


def test_resolve_font_finds_available_font_or_none() -> None:
    font = paths.resolve_font("arialbd.ttf")
    if font is not None:
        assert font.is_file()


# ---------------------------------------------------------------------------
# Tests unitarios: iuac_core.render_profile
# ---------------------------------------------------------------------------
def test_apply_render_profile_forbids_optix_denoiser() -> None:
    with pytest.raises(ValueError, match="OPTIX"):
        render_profile.apply_render_profile(bpy_module=SimpleNamespace(), scene=SimpleNamespace(), denoiser="OPTIX")


def test_verify_rendered_png_detects_black_magenta_overexposed_and_normal(tmp_path: Path) -> None:
    black_p = tmp_path / "black.png"
    Image.new("RGB", (128, 72), (0, 0, 0)).save(black_p)
    r_black = render_profile.verify_rendered_png(black_p)
    assert not r_black["ok"]
    assert "ERR_BLACK_FRAME" in r_black["error_code"]
    assert r_black["elapsed_s"] < 0.2

    white_p = tmp_path / "white.png"
    Image.new("RGB", (128, 72), (255, 255, 255)).save(white_p)
    r_white = render_profile.verify_rendered_png(white_p)
    assert not r_white["ok"]
    assert "ERR_OVEREXPOSED_FRAME" in r_white["error_code"]

    magenta_p = tmp_path / "magenta.png"
    im_mag = Image.new("RGB", (128, 72), (120, 140, 160))
    for x in range(10):
        for y in range(10):
            im_mag.putpixel((x, y), (255, 0, 255))
    im_mag.save(magenta_p)
    r_mag = render_profile.verify_rendered_png(magenta_p)
    assert not r_mag["ok"]
    assert "ERR_MAGENTA_TEXTURE" in r_mag["error_code"]
    assert r_mag["magenta_pct"] > 0.1

    ok_p = tmp_path / "ok.png"
    Image.new("RGB", (128, 72), (110, 130, 145)).save(ok_p)
    r_ok = render_profile.verify_rendered_png(ok_p)
    assert r_ok["ok"]
    assert r_ok["error_code"] == "OK"
    assert r_ok["elapsed_s"] < 0.2

    missing_p = tmp_path / "no_existe.png"
    r_miss = render_profile.verify_rendered_png(missing_p)
    assert not r_miss["ok"]
    assert r_miss["error_code"] == "ERR_MISSING_OR_EMPTY"


# ---------------------------------------------------------------------------
# Tests unitarios: iuac_core.mesh_ops
# ---------------------------------------------------------------------------
class _StubFace:
    def __init__(self, nz: float, cz: float = 0.0) -> None:
        self.normal = SimpleNamespace(z=nz)
        self._cz = cz
        self.flips = 0

    def calc_center_median(self) -> SimpleNamespace:
        return SimpleNamespace(z=self._cz)

    def normal_flip(self) -> None:
        self.normal.z = -self.normal.z
        self.flips += 1


class _StubBMesh:
    def __init__(self, faces: list[_StubFace]) -> None:
        self.faces = faces
        self.updated = 0

    def normal_update(self) -> None:
        self.updated += 1


def test_enforce_up_z_normals_open_strip_and_slab() -> None:
    bm_open = _StubBMesh([_StubFace(-1.0), _StubFace(1.0), _StubFace(-0.8)])
    flipped = mesh_ops.enforce_up_z_normals(bm_open)
    assert flipped == 2
    assert all(f.normal.z > 0 for f in bm_open.faces)

    bm_slab = _StubBMesh([_StubFace(-1.0, cz=1.0), _StubFace(1.0, cz=-1.0), _StubFace(1.0, cz=1.0)])
    flipped_slab = mesh_ops.enforce_up_z_normals(bm_slab, z_mid=0.0)
    assert flipped_slab == 2
    assert bm_slab.faces[0].normal.z > 0
    assert bm_slab.faces[1].normal.z < 0


def test_safe_save_blend_protects_masters_and_saves_atomically(tmp_path: Path) -> None:
    seen: list[tuple[str, bool]] = []

    def _fake_save(filepath: str, compress: bool = True) -> None:
        seen.append((filepath, compress))
        Path(filepath).write_bytes(b"BLENDER_TEST")

    fake_bpy = SimpleNamespace(ops=SimpleNamespace(wm=SimpleNamespace(save_as_mainfile=_fake_save)))

    with pytest.raises(PermissionError):
        mesh_ops.safe_save_blend(fake_bpy, tmp_path / "09_MAESTRO_REALISMO.blend")

    custom_prot = tmp_path / "protegido.blend"
    with pytest.raises(PermissionError):
        mesh_ops.safe_save_blend(fake_bpy, custom_prot, protected_paths=[custom_prot])

    target = tmp_path / "copia_trabajo.blend"
    saved = mesh_ops.safe_save_blend(fake_bpy, target, compress=True)
    assert saved == target.resolve()
    assert target.read_bytes() == b"BLENDER_TEST"
    assert len(seen) == 1
    assert seen[0][0].endswith(".tmp.blend")
    assert seen[0][1] is True


# ---------------------------------------------------------------------------
# Tests de pipeline declarativo
# ---------------------------------------------------------------------------
def test_pipeline_dry_run_succeeds() -> None:
    manifest = REPO_ROOT / "04_Trabajo en equipo" / "pipeline_maestro.json"
    assert manifest.is_file()
    res = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "build_master_pipeline.py"), "--dry-run"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert "[DRY-RUN OK]" in res.stdout
    for stage_id in (
        "09_MAESTRO_VIALIDAD_BASE",
        "integrar_pb_02b_y_fachada_34v",
        "organizar_sectores_y_viewlayers",
        "optimizar_geometria_y_purga",
        "estandarizar_blend_iuac",
        "validar_gate_vialidad_svbc",
    ):
        assert stage_id in res.stdout


# ---------------------------------------------------------------------------
# Tests de gobernanza del repositorio
# ---------------------------------------------------------------------------
def _git_tracked_files() -> list[Path]:
    out = subprocess.check_output(["git", "-C", str(REPO_ROOT), "ls-files"], text=True)
    files = []
    for rel in out.splitlines():
        p = REPO_ROOT / rel
        if p.is_file():
            files.append(p)
    return files


def test_all_team_jsons_are_valid() -> None:
    team_dir = REPO_ROOT / "04_Trabajo en equipo"
    jsons = sorted(team_dir.rglob("*.json"))
    assert len(jsons) >= 10
    for jp in jsons:
        json.loads(jp.read_text(encoding="utf-8"))


def _is_optix_str(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.upper() == "OPTIX"


def _is_denoiser_target(target: ast.AST) -> bool:
    if isinstance(target, ast.Attribute):
        return target.attr.lower() == "denoiser"
    if isinstance(target, ast.Name):
        return target.id.lower() == "denoiser"
    return False


def test_no_active_optix_denoiser_assignments_in_repo() -> None:
    pattern = re.compile(r'denoiser\s*=\s*["\']OPTIX["\']', re.IGNORECASE)
    self_path = Path(__file__).resolve()
    offenders: list[str] = []
    for p in _git_tracked_files():
        suf = p.suffix.lower()
        if suf not in (".py", ".ipynb"):
            continue
        rel = p.relative_to(REPO_ROOT).as_posix()
        txt = p.read_text(encoding="utf-8", errors="replace")
        if suf == ".py":
            if p.resolve() == self_path:
                continue
            tree = ast.parse(txt, filename=rel)
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and _is_optix_str(node.value):
                    if any(_is_denoiser_target(t) for t in node.targets):
                        offenders.append(f"{rel}:{node.lineno}: assign denoiser='OPTIX'")
                elif isinstance(node, ast.AnnAssign) and _is_optix_str(node.value):
                    if _is_denoiser_target(node.target):
                        offenders.append(f"{rel}:{node.lineno}: ann-assign denoiser='OPTIX'")
                elif isinstance(node, ast.Call):
                    for kw in node.keywords:
                        if kw.arg and kw.arg.lower() == "denoiser" and _is_optix_str(kw.value):
                            offenders.append(f"{rel}:{node.lineno}: call denoiser='OPTIX'")
                    if (
                        isinstance(node.func, ast.Name)
                        and node.func.id == "setattr"
                        and len(node.args) >= 3
                        and isinstance(node.args[1], ast.Constant)
                        and str(node.args[1].value).lower() == "denoiser"
                        and _is_optix_str(node.args[2])
                    ):
                        offenders.append(f"{rel}:{node.lineno}: setattr denoiser='OPTIX'")
        else:
            nb = json.loads(txt)
            for c_idx, cell in enumerate(nb.get("cells", [])):
                if cell.get("cell_type") != "code":
                    continue
                for l_idx, line in enumerate("".join(cell.get("source", [])).splitlines(), 1):
                    if line.lstrip().startswith("#"):
                        continue
                    if pattern.search(line):
                        offenders.append(f"{rel}:cell{c_idx}:{l_idx}: {line.strip()}")
    assert not offenders, f"Se encontraron asignaciones activas de OPTIX denoiser: {offenders}"


def test_no_personal_email_or_user_paths_in_active_files() -> None:
    email_pat = re.compile("javiere" + "fermint@" + r"gmail\.com", re.IGNORECASE)
    user_pat = re.compile(r"C:(?:\\\\|\\|/)Users(?:\\\\|\\|/)jav" + "ie", re.IGNORECASE)
    active_roots = (
        "scripts/iuac_core/",
        "scripts/build_master_pipeline.py",
        "scripts/publicar_entregables_limpios.py",
        "scripts/realismo/generar_texturas_senaletica_pil.py",
        "03_Recursos y Scripts/Scripts/enviar_correo.py",
        "colab/",
        "tests/",
        ".github/",
        "README.md",
        "04_Trabajo en equipo/empalme_maestro.json",
        "04_Trabajo en equipo/pipeline_maestro.json",
    )
    offenders: list[str] = []
    for p in _git_tracked_files():
        rel = p.relative_to(REPO_ROOT).as_posix()
        if p.suffix.lower() in (".py", ".md", ".json", ".ipynb", ".yml", ".yaml", ".toml"):
            txt = p.read_text(encoding="utf-8", errors="replace")
            if email_pat.search(txt):
                offenders.append(f"EMAIL in {rel}")
            if any(rel == r or rel.startswith(r) for r in active_roots) and user_pat.search(txt):
                offenders.append(f"USER_PATH in {rel}")
    assert not offenders, f"Hallazgos de privacidad/rutas personales: {offenders}"


def test_no_syntax_error_or_warning_across_all_python_files() -> None:
    py_files = [p for p in _git_tracked_files() if p.suffix == ".py"]
    assert len(py_files) >= 100
    issues: list[str] = []
    for p in py_files:
        src = p.read_bytes()
        rel = p.relative_to(REPO_ROOT).as_posix()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", SyntaxWarning)
            try:
                compile(src, rel, "exec")
            except SyntaxError as exc:
                issues.append(f"{rel}: SyntaxError: {exc}")
            for warn in caught:
                issues.append(f"{rel}:{warn.lineno}: SyntaxWarning: {warn.message}")
    assert not issues, "Errores/warnings de sintaxis detectados:\n" + "\n".join(issues)


def test_migrated_colab_notebooks_are_valid_459_agx_oidn() -> None:
    notebooks = [
        "colab/render_ala_este_planta_baja_colab.ipynb",
        "colab/render_coordinacion_8vistas_colab.ipynb",
        "colab/render_orbital_fachada_colab.ipynb",
        "colab/render_por_modulo.ipynb",
    ]
    for rel in notebooks:
        nb_path = REPO_ROOT / rel
        raw = nb_path.read_text(encoding="utf-8")
        nb = json.loads(raw)
        assert "cells" in nb and len(nb["cells"]) >= 4, f"Notebook inválido: {rel}"
        assert "4.5.9" in raw, f"Falta 4.5.9 en {rel}"
        assert "AgX" in raw, f"Falta AgX en {rel}"
        assert "OPENIMAGEDENOISE" in raw, f"Falta OPENIMAGEDENOISE en {rel}"
        assert not re.search(r'denoiser\s*=\s*["\']OPTIX["\']', raw, re.IGNORECASE), f"denoiser OPTIX en {rel}"


# ---------------------------------------------------------------------------
# Tests L8: sectores sin fuga SEC_05, frustum culling, swap 4K y handoff T4
# ---------------------------------------------------------------------------
def test_sectores_contract_excludes_sec05_in_interiors_and_contains_forest_tpls() -> None:
    cfg = sectores.obtener_sectores(REPO_ROOT / "04_Trabajo en equipo" / "sectores_escena.json")
    assert "SVBC_Pistas_15_33_y_02_20" not in cfg["objetos_protegidos_siempre"]
    assert "SVBC_Pistas_15_33_y_02_20" in cfg["objetos_protegidos_exteriores"]
    sec05_cols = set(cfg["sectores"]["SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves"]["colecciones"])
    assert "Realismo_Zona_Oeste_ARFF" in sec05_cols
    sec09_cols = set(cfg["sectores"]["SEC_09_Plantillas_Tecnicas_Ocultas"]["colecciones"])
    assert {"_Tpl_Bosque_Oeste_Inst", "_Tpl_Bosque_Norte_Inst", "_Tpl_BAER_Islas_Grass_Patches"}.issubset(sec09_cols)
    for vl_int in ("VL_Interior_APP", "VL_Interior_PB_Ala_Este", "VL_Interior_PA", "VL_Interior_Comedor", "VL_Interior_TWR"):
        exc = set(cfg["view_layers"][vl_int]["exclude"])
        assert "07_Respaldo_Interior_Temporal" in exc
        if vl_int != "VL_Interior_TWR":
            assert "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves" in exc
    for vl_ext in ("VL_Exterior_Aereo_50km", "VL_Exterior_Cercano_Fachada"):
        assert "07_Respaldo_Interior_Temporal" not in set(cfg["view_layers"][vl_ext]["exclude"])

    # Verificar _collect_protected_cols diferencia interior vs exterior
    pista_obj = SimpleNamespace(users_collection=[SimpleNamespace(name="02_Pistas_Calles_Plataformas")])
    root_obj = SimpleNamespace(users_collection=[SimpleNamespace(name="00_Slot_Edificio_IUAC_M1_M2")])
    fake_bpy = SimpleNamespace(
        data=SimpleNamespace(objects={"SVBC_Pistas_15_33_y_02_20": pista_obj, "INT_FINAL_Edificio_IUAC_Root": root_obj})
    )
    prot_int = sectores._collect_protected_cols(fake_bpy, cfg, vl_id="VL_Interior_APP")
    prot_ext = sectores._collect_protected_cols(fake_bpy, cfg, vl_id="VL_Exterior_Aereo_50km")
    assert "02_Pistas_Calles_Plataformas" not in prot_int
    assert "02_Pistas_Calles_Plataformas" in prot_ext

    # Verificar _ensure_protected_ancestors_active no reactiva hermanas excluidas
    slot = SimpleNamespace(collection=SimpleNamespace(name="00_Slot_Edificio_IUAC_M1_M2"), children=[], exclude=False)
    fach = SimpleNamespace(collection=SimpleNamespace(name="01_Ext_Ala_Derecha_IUAC"), children=[], exclude=False)
    sec01 = SimpleNamespace(collection=SimpleNamespace(name="SEC_01_Edificio_IUAC_Fachada_y_Estructura"), children=[slot, fach], exclude=True)
    changed: list[str] = []
    sectores._ensure_protected_ancestors_active(sec01, {"00_Slot_Edificio_IUAC_M1_M2"}, {"01_Ext_Ala_Derecha_IUAC"}, changed)
    assert sec01.exclude is False
    assert slot.exclude is False
    assert fach.exclude is True


def test_frustum_culling_three_zone_classification() -> None:
    def _mk_obj(name: str, otype: str, size: float, cols: tuple[str, ...], images: tuple[str, ...] = (), inst_col=None):
        mats = []
        if images:
            nodes = [SimpleNamespace(type="TEX_IMAGE", image=SimpleNamespace(name=im)) for im in images]
            mats.append(SimpleNamespace(material=SimpleNamespace(use_nodes=True, node_tree=SimpleNamespace(nodes=nodes))))
        bb = [(0.0, 0.0, 0.0), (size, size, size)]
        return SimpleNamespace(
            name=name,
            type=otype,
            matrix_world=SimpleNamespace(translation=(0.0, 0.0, 0.0)),
            bound_box=bb,
            users_collection=[SimpleNamespace(name=c) for c in cols],
            material_slots=mats,
            parent=None,
            instance_collection=inst_col,
            modifiers=[],
            use_camera_cull=False,
        )

    hero_in = _mk_obj("Chair_Hero", "MESH", 0.8, ("PB_Ala_Este_02B_Integrada",), ("hero_diff.jpg",))
    struct_out = _mk_obj("Muro_Lateral_Oeste", "MESH", 1.2, ("SEC_01_Edificio_IUAC_Fachada_y_Estructura",), ("wall_diff.jpg",))
    big_out = _mk_obj("Hangar_Fondo", "MESH", 5.0, ("SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves",), ("hangar_diff.jpg",))
    small_out = _mk_obj("Multimeter_Taller", "MESH", 0.25, ("PB_Ala_Este_02B_Integrada",), ("meter_4k.jpg",))
    tpl_obj = _mk_obj("Grass_Tpl", "MESH", 0.3, ("_Tpl_BAER_Islas_Grass_Patches",), ("grass_diff.jpg",))
    tpl_col = SimpleNamespace(name="_Tpl_BAER_Islas_Grass_Patches", children=[], objects=[tpl_obj])
    inst_in = _mk_obj("Grass_Inst_In", "EMPTY", 0.5, ("SEC_06_Vegetacion_y_Suelos_Cercanos",), inst_col=tpl_col)

    removed: list[str] = []
    fake_data = SimpleNamespace(
        objects=[hero_in, struct_out, big_out, small_out, tpl_obj, inst_in],
        images=[
            SimpleNamespace(name="hero_diff.jpg", size=(2048, 2048)),
            SimpleNamespace(name="meter_4k.jpg", size=(4096, 4096)),
            SimpleNamespace(name="wall_diff.jpg", size=(1024, 1024)),
            SimpleNamespace(name="hangar_diff.jpg", size=(1024, 1024)),
            SimpleNamespace(name="grass_diff.jpg", size=(1024, 1024)),
        ],
        batch_remove=lambda objs: removed.extend(o.name for o in objs),
        orphans_purge=lambda **kw: None,
    )
    fake_cam = SimpleNamespace(name="CamTest")
    fake_scene = SimpleNamespace(camera=fake_cam, cycles=SimpleNamespace(use_camera_cull=False, camera_cull_margin=0.0))
    fake_bpy = SimpleNamespace(data=fake_data)

    coords = {
        "Chair_Hero": (0.5, 0.5, 5.0),
        "Muro_Lateral_Oeste": (2.4, 0.5, 10.0),
        "Hangar_Fondo": (-2.8, 0.5, 40.0),
        "Multimeter_Taller": (3.0, 0.5, -12.0),
        "Grass_Tpl": (3.0, 0.5, -15.0),
        "Grass_Inst_In": (0.4, 0.4, 8.0),
    }

    def _w2c(_sc, _cam, pt):
        for o in fake_data.objects:
            if pt == (0.0, 0.0, 0.0):
                continue
        # Usar mapeo por bounding box size unico en el stub
        size_map = {0.8: "Chair_Hero", 1.2: "Muro_Lateral_Oeste", 5.0: "Hangar_Fondo", 0.25: "Multimeter_Taller", 0.3: "Grass_Tpl", 0.5: "Grass_Inst_In"}
        key = size_map.get(pt[0], "Multimeter_Taller")
        return coords[key]

    res = frustum_culling.apply_safe_frustum_culling(fake_bpy, fake_scene, cameras=[fake_cam], margin=0.30, w2c_fn=_w2c)
    assert "Multimeter_Taller" in removed
    assert "Grass_Tpl" not in removed  # protegido via instance_collection de Grass_Inst_In
    assert "Muro_Lateral_Oeste" not in removed
    assert "Hangar_Fondo" not in removed
    assert "hero_diff.jpg" in res["in_frustum_images"]
    assert "wall_diff.jpg" not in res["in_frustum_images"]
    assert res["safe_pruned_count"] == 1
    assert res["est_ram_saved_mb"] == pytest.approx(64.0, abs=0.1)


def test_texture_swap_4k_respects_budget_frustum_and_exclusions(tmp_path: Path) -> None:
    tex4k = tmp_path / "textures_4k_hero"
    (tex4k / "ext_vialidad_asfalto").mkdir(parents=True)
    (tex4k / "ext_vialidad_asfalto" / "diff.jpg").write_bytes(b"DIFF4K")
    (tex4k / "ext_vialidad_asfalto" / "rough.png").write_bytes(b"ROUGH4K")
    (tex4k / "ext_terreno_grama").mkdir(parents=True)
    (tex4k / "ext_terreno_grama" / "diff.jpg").write_bytes(b"GRAMA4K")

    man = {
        "entries": {
            "ext_vialidad_asfalto": {
                "diff": {"file": "ext_vialidad_asfalto/diff.jpg", "w": 4096, "h": 4096, "mode": "RGB", "vram_mb": 64.0},
                "rough": {"file": "ext_vialidad_asfalto/rough.png", "w": 4096, "h": 4096, "mode": "L", "vram_mb": 16.0},
            },
            "ext_terreno_grama": {
                "diff": {"file": "ext_terreno_grama/diff.jpg", "w": 4096, "h": 4096, "mode": "RGB", "vram_mb": 64.0},
            },
        }
    }
    (tex4k / "manifest_4k_hero.json").write_text(json.dumps(man), encoding="utf-8")

    def _mk_img(name: str, cs: str, sz=(1024, 1024)):
        return SimpleNamespace(
            name=name,
            filepath=f"//tex_base/{name}",
            filepath_raw=f"//tex_base/{name}",
            colorspace_settings=SimpleNamespace(name=cs),
            size=sz,
            depth=32,
            packed_file=None,
            source="FILE",
            reload=lambda: None,
        )

    im_diff = _mk_img("asphalt_02_diff.jpg", "sRGB")
    im_rough = _mk_img("asphalt_02_rough.png", "Non-Color")
    im_cesped = _mk_img("aerial_grass_rock_diff.jpg", "sRGB")

    mat_road = SimpleNamespace(name="Ext_Asfalto_Aeropuerto_PBR", use_nodes=True, node_tree=SimpleNamespace(nodes=[
        SimpleNamespace(type="TEX_IMAGE", image=im_diff),
        SimpleNamespace(type="TEX_IMAGE", image=im_rough),
    ]))
    mat_cesped = SimpleNamespace(name="Ext_Cesped_PBR", use_nodes=True, node_tree=SimpleNamespace(nodes=[
        SimpleNamespace(type="TEX_IMAGE", image=im_cesped),
    ]))
    fake_bpy = SimpleNamespace(
        context=SimpleNamespace(scene=SimpleNamespace(world=None)),
        data=SimpleNamespace(images=[im_diff, im_rough, im_cesped], materials=[mat_road, mat_cesped]),
    )

    # Presupuesto solo alcanza para diff (delta 60 MB), no para rough (+15 MB -> 75 > 65)
    rep = texture_swap_4k.apply_hero_4k_swap(
        fake_bpy,
        tex4k_dir=tex4k,
        catalog_path=REPO_ROOT / "04_Trabajo en equipo" / "catalogo_hero_4k.json",
        max_extra_vram_mb=65.0,
        zone="exterior_day",
        in_frustum_images={"asphalt_02_diff.jpg", "asphalt_02_rough.png", "aerial_grass_rock_diff.jpg"},
    )
    assert rep["swapped_count"] == 1
    assert rep["swapped_images"][0]["image"] == "asphalt_02_diff.jpg"
    assert im_diff.colorspace_settings.name == "sRGB"
    assert "asphalt_02_rough.png" in rep["skipped_budget"]
    assert "aerial_grass_rock_diff.jpg" in rep["skipped_excluded"]


def test_t4_two_route_handoff_and_lossless_retry_ladder(tmp_path: Path) -> None:
    # Escalera sin perdida
    assert render_profile.LOSSLESS_T4_RETRY_LADDER == (
        ("OPTIX", None, True),
        ("CUDA", None, True),
        ("CUDA", 256, True),
    )
    assert render_profile.normalize_tex_limit("NONE") == "OFF"
    assert render_profile.normalize_tex_limit(None) == "OFF"

    # Ruta A: cuota / GPU perdida -> SWAP_NEW_T4
    c_quota = render_profile.classify_t4_failure(return_code=1, error_text="CUDA quota exhausted", gpu_healthy=True)
    assert c_quota["action"] == "SWAP_NEW_T4"
    c_lost = render_profile.classify_t4_failure(return_code=1, error_text="err", gpu_healthy=False)
    assert c_lost["action"] == "SWAP_NEW_T4"
    assert c_lost["reason"] == "GPU_LOST"

    # Ruta B: OOM transitorio -> RETRY_LOSSLESS; OOM agotado -> ESCALATE_HIGHER_RAM_GPU
    c_oom1 = render_profile.classify_t4_failure(return_code=-9, error_text="Killed", exhausted_lossless_retries=False)
    assert c_oom1["action"] == "RETRY_LOSSLESS"
    c_oom2 = render_profile.classify_t4_failure(return_code=137, error_text="Out of memory", exhausted_lossless_retries=True)
    assert c_oom2["action"] == "ESCALATE_HIGHER_RAM_GPU"
    assert c_oom2["reason"] == "HARDWARE_RAM_EXCEEDED"

    hp = tmp_path / "T4_HANDOFF_NEEDED.json"
    render_profile.write_t4_handoff_file(
        hp,
        action="ESCALATE_HIGHER_RAM_GPU",
        reason="HARDWARE_RAM_EXCEEDED",
        worker_id="t4_w1",
        completed_items=["C1.png"],
        pending_items=["C5.png"],
        last_error="rc=-9",
        ram_peak_mb=12400.0,
        top_heavy_objects_textures=[{"image": "foo.jpg", "mb": 64.0}],
    )
    data = json.loads(hp.read_text(encoding="utf-8"))
    assert data["status"] == "T4_HANDOFF_REQUIRED"
    assert data["action"] == "ESCALATE_HIGHER_RAM_GPU"
    assert data["recommended_gpu"] == "Colab L4 (53 GB RAM)"
    assert render_profile.clear_t4_handoff_file(hp) is True
    assert not hp.exists()


def test_texture_swap_4k_slot_detection_dedup_maps_and_zone(tmp_path: Path) -> None:
    # 1. _detect_slot no confunde metal_plate_diff con metal.png ni con hash prefijo
    assert texture_swap_4k._detect_slot(
        "metal_plate_diff_2k.jpg", "//tex_base/deadbeef_metal_plate_diff_2k.jpg"
    ) == "diff"
    assert texture_swap_4k._detect_slot(
        "metal_plate_metal_2k.jpg", "//tex_base/deadbeef_metal_plate_metal_2k.jpg"
    ) == "metal"
    assert texture_swap_4k._detect_slot(
        "metal_plate_rough_2k.jpg", "//tex_base/deadbeef_metal_plate_rough_2k.jpg"
    ) == "rough"

    # 2. Preparar pack minimo para dedup + maps + zone
    tex4k = tmp_path / "textures_4k_hero"
    (tex4k / "ext_estuco_azul_aviacion").mkdir(parents=True)
    (tex4k / "ext_estuco_azul_aviacion" / "diff.jpg").write_bytes(b"STUCCO_DIFF")
    (tex4k / "ext_estuco_azul_aviacion" / "nor_gl.jpg").write_bytes(b"STUCCO_NOR")
    (tex4k / "ext_estuco_azul_aviacion" / "rough.jpg").write_bytes(b"STUCCO_ROUGH")
    (tex4k / "ext_vialidad_asfalto").mkdir(parents=True)
    (tex4k / "ext_vialidad_asfalto" / "diff.jpg").write_bytes(b"ASPHALT_DIFF")
    man = {
        "entries": {
            "ext_estuco_azul_aviacion": {
                "diff": {"file": "ext_estuco_azul_aviacion/diff.jpg", "w": 4096, "h": 4096, "mode": "RGB", "vram_mb": 64.0},
                "nor_gl": {"file": "ext_estuco_azul_aviacion/nor_gl.jpg", "w": 4096, "h": 4096, "mode": "RGB", "vram_mb": 64.0},
                "rough": {"file": "ext_estuco_azul_aviacion/rough.jpg", "w": 4096, "h": 4096, "mode": "L", "vram_mb": 16.0},
            },
            "ext_vialidad_asfalto": {
                "diff": {"file": "ext_vialidad_asfalto/diff.jpg", "w": 4096, "h": 4096, "mode": "RGB", "vram_mb": 64.0},
            },
        }
    }
    (tex4k / "manifest_4k_hero.json").write_text(json.dumps(man), encoding="utf-8")

    freed: list[str] = []
    reloaded: list[str] = []

    def _mk_img(name: str, cs: str):
        return SimpleNamespace(
            name=name,
            filepath=f"//tex_base/{name}",
            filepath_raw=f"//tex_base/{name}",
            colorspace_settings=SimpleNamespace(name=cs),
            size=(1024, 1024),
            depth=32,
            packed_file=None,
            source="FILE",
            reload=lambda n=name: reloaded.append(n),
            buffers_free=lambda n=name: freed.append(n),
        )

    # Interior: int_muros_estuco debe ignorar diff (solo nor_gl/rough), dedup duplicados y saltar ext_vialidad_asfalto
    im_b_diff = _mk_img("brushed paint white_BaseColor.jpg", "sRGB")
    im_b_nor1 = _mk_img("brushed paint white_Normal.jpg", "Non-Color")
    im_b_nor2 = _mk_img("brushed paint white_Normal.jpg.001", "Non-Color")
    im_asph = _mk_img("asphalt_02_diff.jpg", "sRGB")
    nd1 = SimpleNamespace(type="TEX_IMAGE", image=im_b_nor1)
    nd2 = SimpleNamespace(type="TEX_IMAGE", image=im_b_nor2)
    mat_wall = SimpleNamespace(name="Pared_Pintura_Blanca_Cepillada", use_nodes=True, node_tree=SimpleNamespace(nodes=[
        SimpleNamespace(type="TEX_IMAGE", image=im_b_diff),
        nd1,
        nd2,
    ]))
    mat_road = SimpleNamespace(name="Ext_Asfalto_Aeropuerto_PBR", use_nodes=True, node_tree=SimpleNamespace(nodes=[
        SimpleNamespace(type="TEX_IMAGE", image=im_asph),
    ]))
    fake_bpy = SimpleNamespace(
        context=SimpleNamespace(scene=SimpleNamespace(world=None)),
        data=SimpleNamespace(images=[im_b_diff, im_b_nor1, im_b_nor2, im_asph], materials=[mat_wall, mat_road]),
    )

    rep = texture_swap_4k.apply_hero_4k_swap(
        fake_bpy,
        tex4k_dir=tex4k,
        catalog_path=REPO_ROOT / "04_Trabajo en equipo" / "catalogo_hero_4k.json",
        max_extra_vram_mb=500.0,
        zone="staircase_pa",
        in_frustum_images={
            "brushed paint white_BaseColor.jpg",
            "brushed paint white_Normal.jpg",
            "brushed paint white_Normal.jpg.001",
            "asphalt_02_diff.jpg",
        },
    )
    assert rep["swapped_count"] == 2
    assert rep["deduped_count"] == 1
    assert im_b_diff.filepath == "//tex_base/brushed paint white_BaseColor.jpg"
    assert im_asph.filepath == "//tex_base/asphalt_02_diff.jpg"
    assert reloaded == ["brushed paint white_Normal.jpg"]
    assert freed == ["brushed paint white_Normal.jpg"]
    assert nd2.image is im_b_nor1
    assert rep["swapped_images"][1]["delta_vram_mb"] == 0.0
    assert rep["swapped_images"][1]["deduped_to"] == "brushed paint white_Normal.jpg"


def test_reception_pb_floor_and_wall_protected_from_4k_swap(tmp_path: Path) -> None:
    tex4k = tmp_path / "textures_4k_hero"
    (tex4k / "int_banos_granito").mkdir(parents=True)
    (tex4k / "int_banos_granito" / "diff.jpg").write_bytes(b"TILES_BEIGE")
    (tex4k / "ext_estuco_azul_aviacion").mkdir(parents=True)
    (tex4k / "ext_estuco_azul_aviacion" / "diff.jpg").write_bytes(b"BLUE_STUCCO")
    man = {
        "entries": {
            "int_banos_granito": {
                "diff": {"file": "int_banos_granito/diff.jpg", "w": 4096, "h": 4096, "mode": "RGB", "vram_mb": 64.0},
            },
            "ext_estuco_azul_aviacion": {
                "diff": {"file": "ext_estuco_azul_aviacion/diff.jpg", "w": 4096, "h": 4096, "mode": "RGB", "vram_mb": 64.0},
            },
        }
    }
    (tex4k / "manifest_4k_hero.json").write_text(json.dumps(man), encoding="utf-8")

    def _mk_img(name: str, cs: str):
        return SimpleNamespace(
            name=name,
            filepath=f"//tex_base/{name}",
            filepath_raw=f"//tex_base/{name}",
            colorspace_settings=SimpleNamespace(name=cs),
            size=(1024, 1024),
            depth=32,
            packed_file=None,
            source="FILE",
            reload=lambda: None,
            buffers_free=lambda: None,
        )

    im_granito = _mk_img("piso_granito_gris_color.png.002", "sRGB")
    im_recp_stucco = _mk_img("Stucco Wall V3_diffuseOriginal.jpg.001", "sRGB")
    mat_floor = SimpleNamespace(
        name="Bano_Piso_Granito_Gris.002",
        use_nodes=True,
        node_tree=SimpleNamespace(nodes=[SimpleNamespace(type="TEX_IMAGE", image=im_granito)]),
    )
    mat_wall = SimpleNamespace(
        name="PB_RecP_Estuco_Pedroso_Renovado",
        use_nodes=True,
        node_tree=SimpleNamespace(nodes=[SimpleNamespace(type="TEX_IMAGE", image=im_recp_stucco)]),
    )
    fake_bpy = SimpleNamespace(
        context=SimpleNamespace(scene=SimpleNamespace(world=None)),
        data=SimpleNamespace(images=[im_granito, im_recp_stucco], materials=[mat_floor, mat_wall]),
    )
    rep_int = texture_swap_4k.apply_hero_4k_swap(
        fake_bpy,
        tex4k_dir=tex4k,
        catalog_path=REPO_ROOT / "04_Trabajo en equipo" / "catalogo_hero_4k.json",
        max_extra_vram_mb=500.0,
        zone="pb_02b",
        in_frustum_images={"piso_granito_gris_color.png.002", "Stucco Wall V3_diffuseOriginal.jpg.001"},
    )
    assert rep_int["swapped_count"] == 0
    assert im_granito.filepath == "//tex_base/piso_granito_gris_color.png.002"
    rep_ext = texture_swap_4k.apply_hero_4k_swap(
        fake_bpy,
        tex4k_dir=tex4k,
        catalog_path=REPO_ROOT / "04_Trabajo en equipo" / "catalogo_hero_4k.json",
        max_extra_vram_mb=500.0,
        zone="exterior_facade",
        in_frustum_images={"piso_granito_gris_color.png.002", "Stucco Wall V3_diffuseOriginal.jpg.001"},
    )
    assert rep_ext["swapped_count"] == 0
    assert "Stucco Wall V3_diffuseOriginal.jpg.001" in rep_ext["skipped_excluded"]
    assert im_recp_stucco.filepath == "//tex_base/Stucco Wall V3_diffuseOriginal.jpg.001"


# ---------------------------------------------------------------------------
# Tests Flujo Modular v2 (L11+): Candados, Gate 0, Gate 3B, Shared Pool y Drive Bridge
# ---------------------------------------------------------------------------
LEGACY_BLENDER_HARDCODE_ALLOWLIST: frozenset[str] = frozenset({
    "scripts/auditoria_mapa_satelital.py",
    "scripts/auditoria_peso_estandar.py",
    "scripts/construir_aeropuerto_svbc_blender.py",
    "scripts/construir_escena_area_deportiva.py",
    "scripts/construir_fachada_360.py",
    "scripts/crear_logos_3d.py",
    "scripts/estandarizar_blend_iuac.py",
    "scripts/generar_comedor_3d.py",
    "scripts/generar_planta_alta_3d.py",
    "scripts/modulos/m2_torre_control_twr/extraer_base_twr_m2.py",
    "scripts/preparar_orbital_dron_fachada.py",
    "scripts/qa_render_area_deportiva.py",
    "scripts/qa_render_comedor.py",
    "scripts/qa_render_fachada_360.py",
    "scripts/qa_render_planta_alta.py",
    "scripts/realismo/agregar_acera_isla_bismarckia.py",
    "scripts/realismo/ajustar_cielo_azul_caribeno_agx.py",
    "scripts/realismo/alinear_losas_plaza_obelisco_baer.py",
    "scripts/realismo/aplicar_ajustes_aerea_4zonas.py",
    "scripts/realismo/aplicar_asfalto_y_autos_estacionamiento.py",
    "scripts/realismo/aplicar_bismarckia_y_suelo_natural.py",
    "scripts/realismo/aplicar_cerros_blenderkit_y_satelite.py",
    "scripts/realismo/aplicar_cielo_caribeno_baer.py",
    "scripts/realismo/aplicar_grama_3d_polyhaven.py",
    "scripts/realismo/aplicar_horizonte_natural_svbc.py",
    "scripts/realismo/aplicar_lookdev_fotorrealista_v1.py",
    "scripts/realismo/aplicar_lookdev_fotorrealista_v2.py",
    "scripts/realismo/aplicar_lookdev_l4_v3.py",
    "scripts/realismo/aplicar_lookdev_postes_y_correcciones.py",
    "scripts/realismo/aplicar_realismo_hangares_pantano_y_garita.py",
    "scripts/realismo/aplicar_suelo_pantanoso_hangares.py",
    "scripts/realismo/aplicar_suelos_polyhaven_y_banquetas.py",
    "scripts/realismo/aplicar_topografia_real_svbc.py",
    "scripts/realismo/construir_cerca_perimetral_hangares.py",
    "scripts/realismo/corregir_estacionamiento_satelital.py",
    "scripts/realismo/mejorar_densidad_grama_3d.py",
    "scripts/realismo/mejorar_grama_polyhaven_islas_centrales.py",
    "scripts/realismo/mejorar_zona_oeste_arff_y_cerca.py",
    "scripts/realismo/optimizar_geometria_y_purga_maestra.py",
    "scripts/realismo/optimizar_instancias_autos_y_arboles.py",
    "scripts/realismo/preparar_cenital_pa_cutaway.py",
    "scripts/realismo/pulir_portada_islas_bismarckia_suv.py",
    "scripts/render_logos_3d.py",
})


def test_default_protected_blends_covers_all_immutable_masters() -> None:
    expected = {
        "09_MAESTRO_REALISMO.blend",
        "10_MAESTRO_REALISMO_L4.blend",
        "10_MAESTRO_REALISMO_L8_OPT.blend",
        "10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend",
        "10_MAESTRO_REALISMO_L10_DESUR_PLC.blend",
        "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend",
        "escena_maestra_svbc_iuac_completa.blend",
        "escena_aeropuerto_svbc.blend",
        "escena_fachada_360.blend",
    }
    assert expected.issubset(set(mesh_ops.DEFAULT_PROTECTED_BLENDS))


def test_safe_save_blend_disables_blend1_and_handles_stub_bpy(tmp_path: Path) -> None:
    observed_save_versions: list[int | None] = []
    filepaths = SimpleNamespace(save_version=2)

    def _save_with_ctx(filepath: str, compress: bool = True) -> None:
        observed_save_versions.append(filepaths.save_version)
        Path(filepath).write_bytes(b"OK_CTX")
        Path(filepath + "1").write_bytes(b"OLD_TMP_B1")

    bpy_with_ctx = SimpleNamespace(
        context=SimpleNamespace(preferences=SimpleNamespace(filepaths=filepaths)),
        ops=SimpleNamespace(wm=SimpleNamespace(save_as_mainfile=_save_with_ctx)),
    )
    dst = tmp_path / "salida.blend"
    dst_b1 = tmp_path / "salida.blend1"
    dst_b1.write_bytes(b"OLD_B1")
    mesh_ops.safe_save_blend(bpy_with_ctx, dst, compress=True)
    assert observed_save_versions == [0]
    assert filepaths.save_version == 2
    assert not dst_b1.exists()
    assert not (tmp_path / "salida.tmp.blend1").exists()

    # Stub sin .context (regresion evitada)
    bpy_no_ctx = SimpleNamespace(
        ops=SimpleNamespace(wm=SimpleNamespace(save_as_mainfile=lambda filepath, compress=True: Path(filepath).write_bytes(b"OK_NOCTX")))
    )
    dst2 = tmp_path / "salida2.blend"
    mesh_ops.safe_save_blend(bpy_no_ctx, dst2, compress=True)
    assert dst2.read_bytes() == b"OK_NOCTX"


def test_no_hardcoded_blender_exe_outside_paths_module() -> None:
    pat = re.compile(r"Program Files\\+Blender Foundation", re.IGNORECASE)
    offenders: list[str] = []
    for base in (REPO_ROOT / "scripts", REPO_ROOT / "colab"):
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.py")):
            rel = p.relative_to(REPO_ROOT).as_posix()
            if rel == "scripts/iuac_core/paths.py" or rel in LEGACY_BLENDER_HARDCODE_ALLOWLIST:
                continue
            txt = p.read_text(encoding="utf-8", errors="replace")
            if pat.search(txt):
                offenders.append(rel)
    assert not offenders, f"Hardcode de Blender Foundation detectado fuera de paths.py: {offenders}"


def test_spec_validator_gate0_aspect_ratio_and_protected_guards() -> None:
    realismo_dir = REPO_ROOT / "scripts" / "realismo"
    if str(realismo_dir) not in sys.path:
        sys.path.insert(0, str(realismo_dir))
    import validar_spec_recinto as gate0  # noqa: E402

    base_spec = {
        "recinto_id": "test_recinto",
        "collection_name": "Realismo_TEST",
        "sector_destino": "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves",
        "poligono_enu_m": [[0, 0], [20, 0], [20, 20], [0, 20]],
        "referencias_verificadas": {
            "satelital": ["ortho.webp"],
            "fotografias": ["foto.jpg"],
            "emblemas_oficiales": [],
        },
        "texturas_2d_nuevas": [
            {
                "archivo": "mural.png",
                "width_px": 2048,
                "height_px": 512,
                "target_quad_w_m": 20.7,
                "target_quad_h_m": 2.76,
            }
        ],
        "z_layers": [
            {"id": "patio", "z_top_m": -0.04, "solapable": True},
            {"id": "rayado", "z_top_m": -0.028, "solapable": True},
        ],
        "assets_3d": [{"asset_id": "veh_ok"}],
        "legacy_cleanup": {"remove": ["M3_Vehiculo_Via_01_SUV_Plata"], "hide": [], "relocate": []},
    }
    cat = {"assets": {"veh_ok": {"verified_visual": True}}}
    r_bad = gate0.validate_spec_dict(base_spec, assets_catalog=cat, check_files=False)
    assert r_bad["verdict"] == "FAIL"
    assert not r_bad["checks"]["textures_2d_aspect"]
    assert not r_bad["checks"]["legacy_cleanup_safe"]

    good_spec = json.loads(json.dumps(base_spec))
    good_spec["texturas_2d_nuevas"][0]["width_px"] = 3840
    good_spec["legacy_cleanup"]["remove"] = ["Legacy_Obj_Viejo"]
    r_good = gate0.validate_spec_dict(good_spec, assets_catalog=cat, check_files=False)
    assert r_good["verdict"] == "PASS", r_good["errors"]


def test_uv_stretch_and_anti_placeholder_pure_math() -> None:
    realismo_dir = REPO_ROOT / "scripts" / "realismo"
    if str(realismo_dir) not in sys.path:
        sys.path.insert(0, str(realismo_dir))
    import auditar_calidad_recinto as gate3b  # noqa: E402

    assert gate3b.is_placeholder_mesh_metrics("DESUR_Veh_Camion", 12, 10.0, 10.5) is True
    assert gate3b.is_placeholder_mesh_metrics("DESUR_Veh_Camion", 500, 10.0, 10.5) is False
    assert gate3b.is_placeholder_mesh_metrics("DESUR_Veh_Camion", 0, 0.0, 0.0, is_instance_empty=True) is False
    assert gate3b.compute_uv_stretch_from_metrics(20.7, 2.76, 1.0, 1.0, 3840, 512) == pytest.approx(1.0, abs=0.02)
    assert gate3b.compute_uv_stretch_from_metrics(20.7, 2.76, 1.0, 1.0, 2048, 512) > 1.80
    assert gate3b.compute_uv_stretch_from_metrics(10.0, 10.0, 1.0, 1.0, 1500, 1000) == pytest.approx(1.50, abs=0.01)

    # Regresion point_in_poly_2d con aristas descendentes (yj < yi)
    from iuac_core.sector_spec import point_in_poly_2d  # noqa: E402
    desur_poly = [(175.0, 14.0), (255.0, 50.0), (245.5, 96.5), (204.5, 72.0), (197.0, 54.0), (171.5, 35.0)]
    assert point_in_poly_2d(171.8, 52.2, desur_poly) is False
    assert point_in_poly_2d(220.0, 58.0, desur_poly) is True


def test_shared_tex_base_incremental_and_pool_worker_no_cache_collision(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    colab_dir = REPO_ROOT / "colab"
    if str(colab_dir) not in sys.path:
        sys.path.insert(0, str(colab_dir))
    import pool_t4_worker  # noqa: E402

    drive_root = tmp_path / "drive"
    cache_root = tmp_path / "colab_cache"
    monkeypatch.setattr(pool_t4_worker, "POOL_CACHE_DIR", cache_root)

    pkg = drive_root / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4"
    shared = pkg / "tex_base_shared"
    rels = pkg / "releases"
    shared.mkdir(parents=True)
    rels.mkdir(parents=True)
    (shared / "aaa_sky.jpg").write_bytes(b"SKY")
    (shared / "bbb_wall.jpg").write_bytes(b"WALL")

    b9 = rels / "10_MAESTRO_L9_UNPACKED.blend"
    b10 = rels / "10_MAESTRO_L10_UNPACKED.blend"
    b9.write_bytes(b"BLEND_L9_DATA")
    b10.write_bytes(b"BLEND_L10_DATA_LONGER")
    import hashlib as _hl

    (rels / "10_MAESTRO_L9_manifest.json").write_text(
        json.dumps({
            "blend_sha256": _hl.sha256(b9.read_bytes()).hexdigest(),
            "view_layer_files": {"VL_Ext": ["aaa_sky.jpg"]},
        }),
        encoding="utf-8",
    )
    (rels / "10_MAESTRO_L10_manifest.json").write_text(
        json.dumps({
            "blend_sha256": _hl.sha256(b10.read_bytes()).hexdigest(),
            "view_layer_files": {"VL_Ext": ["aaa_sky.jpg", "bbb_wall.jpg"]},
        }),
        encoding="utf-8",
    )

    out9 = pool_t4_worker.ensure_local_blend(
        drive_root,
        "escenas/trabajo/00_realismo/render_pkg_t4/releases/10_MAESTRO_L9_UNPACKED.blend",
        view_layer="VL_Ext",
        selective_vl_sync=True,
    )
    assert out9.name == "10_MAESTRO_L9_UNPACKED.blend"
    assert (cache_root / "render_pkg_t4" / "tex_base_shared" / "aaa_sky.jpg").is_file()
    assert not (cache_root / "render_pkg_t4" / "tex_base_shared" / "bbb_wall.jpg").exists()

    out10 = pool_t4_worker.ensure_local_blend(
        drive_root,
        "escenas/trabajo/00_realismo/render_pkg_t4/releases/10_MAESTRO_L10_UNPACKED.blend",
        view_layer="VL_Ext",
        selective_vl_sync=True,
    )
    assert out10.name == "10_MAESTRO_L10_UNPACKED.blend"
    assert out9 != out10 and out9.is_file() and out10.is_file()
    assert (cache_root / "render_pkg_t4" / "tex_base_shared" / "bbb_wall.jpg").is_file()


def test_asset_library_catalog_schema_and_contracts() -> None:
    cat_p = REPO_ROOT / "04_Trabajo en equipo" / "catalogo_assets_3d.json"
    if not cat_p.is_file():
        pytest.skip("catalogo_assets_3d.json aun no generado en Fase 6")
    cat = json.loads(cat_p.read_text(encoding="utf-8"))
    assert "assets" in cat and isinstance(cat["assets"], dict)
    req = ("category", "collection_name", "blend_rel", "dims_m", "front_axis", "z_min_m", "tris", "subsurf_max_level", "verified_visual")
    for aid, meta in cat["assets"].items():
        for k in req:
            assert k in meta, f"Falta '{k}' en {aid}"
        assert meta["front_axis"] == "-Y", aid
        assert abs(float(meta["z_min_m"])) <= 0.005, aid
        assert int(meta["subsurf_max_level"]) <= 1, aid
        assert meta["verified_visual"] is True, f"Asset no verificado visualmente: {aid}"


def test_colab_drive_bridge_hash_lock_and_batch_mode(tmp_path: Path) -> None:
    realismo_dir = REPO_ROOT / "scripts" / "realismo"
    if str(realismo_dir) not in sys.path:
        sys.path.insert(0, str(realismo_dir))
    import colab_drive_bridge as bridge  # noqa: E402

    ok_res = bridge.verify_drive_hash_lock({"a.blend": "abc123"}, {"a.blend": "abc123"})
    assert ok_res["ok"] is True
    bad_res = bridge.verify_drive_hash_lock({"a.blend": "abc123", "b.json": "def456"}, {"a.blend": "999999"})
    assert bad_res["ok"] is False
    assert len(bad_res["mismatched"]) == 1
    assert bad_res["missing_remote"] == ["b.json"]

    cmd = bridge.build_rclone_pull_cmd(
        remote_src="gdrive_iuac:Planos IUAC/tex_base_shared",
        local_dst="/content/pool_cache/render_pkg_t4/tex_base_shared",
        files_from="/tmp/vl.txt",
        transfers=16,
        checkers=16,
    )
    assert "copy" in cmd and "--files-from" in cmd and "--transfers" in cmd

    fl = bridge.build_vl_files_list({"view_layer_files": {"VL_Ext": ["tex_base/a.png", "b.jpg"]}}, view_layer="VL_Ext")
    assert fl == ["a.png", "b.jpg"]

    sp = tmp_path / "spec.json"
    sp.write_text("{}", encoding="utf-8")
    plan = bridge.plan_low_bandwidth_delta(spec_path=sp)
    assert plan["within_budget"] is True
    assert plan["forbids_tar_and_chunks"] is True

    g4_ok = render_profile.evaluate_gate4_shot_checks({
        "tex_limit": "NONE",
        "missing_active_count": 0,
        "view_transform": "AgX",
        "samples": 128,
        "denoiser": "OPENIMAGEDENOISE",
        "ok": True,
        "magenta_pct": 0.0,
        "ram_peak_mb": 7200.0,
        "vram_used_mb": 5400.0,
    })
    assert g4_ok["pass"] is True
    assert g4_ok["normalized_tex_limit"] == "OFF"
    g4_bad = render_profile.evaluate_gate4_shot_checks({
        "tex_limit": "1024",
        "missing_active_count": 2,
        "view_transform": "Filmic",
        "samples": 64,
        "denoiser": "OPENIMAGEDENOISE",
        "ok": True,
        "magenta_pct": 0.0,
    })
    assert g4_bad["pass"] is False
    assert {"tex_limit_off", "missing_active_zero", "view_transform_agx", "samples_match"}.issubset(set(g4_bad["failures"]))


def test_repair_node_group_named_attr_links_rewires_disabled_vector_to_int() -> None:
    realismo_dir = REPO_ROOT / "scripts" / "realismo"
    if str(realismo_dir) not in sys.path:
        sys.path.insert(0, str(realismo_dir))
    import reparar_enlaces_gn_globales_l10_5 as gn_fix  # noqa: E402

    out_vec_disabled = SimpleNamespace(name="Attribute", type="VECTOR", enabled=False)
    out_int_enabled = SimpleNamespace(name="Attribute", type="INT", enabled=True)
    in_idx_enabled = SimpleNamespace(name="Instance Index", type="INT", enabled=True)
    from_node = SimpleNamespace(
        name="Named Attribute.002",
        bl_idname="GeometryNodeInputNamedAttribute",
        data_type="INT",
        inputs=[SimpleNamespace(default_value="inst_idx")],
        outputs=[out_vec_disabled, out_int_enabled],
    )
    to_node = SimpleNamespace(
        name="Instance on Points",
        bl_idname="GeometryNodeInstanceOnPoints",
        inputs=[in_idx_enabled],
    )

    class _FakeLinks(list):
        def remove(self, item):
            super().remove(item)

        def new(self, from_sock, to_sock):
            lk = SimpleNamespace(
                from_node=from_node,
                from_socket=from_sock,
                to_node=to_node,
                to_socket=to_sock,
            )
            self.append(lk)
            return lk

    bad_link = SimpleNamespace(
        from_node=from_node,
        from_socket=out_vec_disabled,
        to_node=to_node,
        to_socket=in_idx_enabled,
    )
    ng = SimpleNamespace(name="GN_Fake", nodes=[from_node, to_node], links=_FakeLinks([bad_link]))

    ch1 = gn_fix.repair_node_group_named_attr_links(ng)
    assert len(ch1) == 1
    assert ch1[0]["attr_name"] == "inst_idx"
    assert ch1[0]["old_from_type"] == "VECTOR"
    assert ch1[0]["old_from_enabled"] is False
    assert ch1[0]["new_from_type"] == "INT"
    assert len(ng.links) == 1
    assert ng.links[0].from_socket is out_int_enabled
    assert ng.links[0].to_socket is in_idx_enabled

    # Segunda pasada: idempotente (0 cambios)
    ch2 = gn_fix.repair_node_group_named_attr_links(ng)
    assert ch2 == []


# ---------------------------------------------------------------------------
# Tests Storyboard 2.0 (4K, tiers 256/384/512, Pool 6x T4 y notebook)
# ---------------------------------------------------------------------------
def test_storyboard_2_0_presets_and_44_shot_tiers() -> None:
    ext = set(render_profile.STORYBOARD_2_0_EXTERIOR_256)
    int_h = set(render_profile.STORYBOARD_2_0_INTERIOR_384)
    flag = set(render_profile.STORYBOARD_2_0_FLAGSHIP_512)
    assert len(ext) == 14
    assert len(int_h) == 20
    assert len(flag) == 10
    assert ext.isdisjoint(int_h) and ext.isdisjoint(flag) and int_h.isdisjoint(flag)
    all_44 = ext | int_h | flag
    assert len(all_44) == 44

    # Presets en PRESETS_T4
    p256 = render_profile.PRESETS_T4["EXTERIOR_HERO_256"]
    p384 = render_profile.PRESETS_T4["INTERIOR_HERO_384"]
    p512 = render_profile.PRESETS_T4["INTERIOR_FLAGSHIP_512"]
    assert (p256["samples"], p256["adaptive_threshold"], p256["adaptive_min_samples"]) == (256, 0.008, 48)
    assert (p384["samples"], p384["adaptive_threshold"], p384["adaptive_min_samples"]) == (384, 0.006, 48)
    assert (p512["samples"], p512["adaptive_threshold"], p512["adaptive_min_samples"]) == (512, 0.005, 64)
    assert p256["texture_limit"] == p384["texture_limit"] == p512["texture_limit"] == "OFF"
    assert p256["denoiser"] == p384["denoiser"] == p512["denoiser"] == "OPENIMAGEDENOISE"
    assert render_profile.PRESETS_T4["HERO_4K_STILL"]["samples"] == 128

    assert render_profile.resolve_storyboard_quality("v2_2", "storyboard_2_0")["samples"] == 256
    assert render_profile.resolve_storyboard_quality("v5_6", "storyboard_2_0")["samples"] == 384
    assert render_profile.resolve_storyboard_quality("v6_4", "storyboard_2_0")["samples"] == 512
    assert render_profile.resolve_storyboard_quality("v6_4", "qa_128")["samples"] == 128

    # Paridad 1:1 con render_storyboard_l4_t4.py y build_storyboard_html.py
    sb_dir = REPO_ROOT / "scripts" / "storyboard"
    if str(sb_dir) not in sys.path:
        sys.path.insert(0, str(sb_dir))
    import build_storyboard_html  # noqa: E402
    import render_storyboard_l4_t4  # noqa: E402

    assert set(render_storyboard_l4_t4.SHOT_ORDER) == all_44
    assert len(render_storyboard_l4_t4.SHOT_ORDER) == 44
    assert set(render_storyboard_l4_t4.SHOT_TO_ZONE.keys()) == all_44
    html_raw_ids = {s["id"] for s in build_storyboard_html.SHOTS if s.get("has_raw")}
    assert html_raw_ids == all_44


def test_pool_manager_enqueue_and_merge_storyboard(tmp_path: Path) -> None:
    colab_dir = REPO_ROOT / "colab"
    if str(colab_dir) not in sys.path:
        sys.path.insert(0, str(colab_dir))
    import pool_t4_manager  # noqa: E402

    # Crear CURRENT.json simulado en tmp_path
    cur_p = tmp_path / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "releases" / "CURRENT.json"
    cur_p.parent.mkdir(parents=True)
    cur_p.write_text(json.dumps({"blend_rel": "escenas/trabajo/00_realismo/render_pkg_t4/releases/TEST_UNPACKED.blend"}), encoding="utf-8")

    ns_enq = SimpleNamespace(
        project_root=str(tmp_path),
        stage_dir="",
        blend_rel="auto",
        quality_tier="storyboard_2_0",
        res="3840x2160",
        hero_4k_shots="",
        out_rel_dir="renders/storyboard_2_0/3d_puro",
        shots="ALL_44",
        priority=10,
        max_retries=2,
        ttl_s=900,
    )
    assert pool_t4_manager.cmd_enqueue_storyboard(ns_enq) == 0

    pend_dir = tmp_path / "renders" / "trabajo" / "_pool_t4" / "pending"
    job_files = sorted(pend_dir.glob("*.json"))
    assert len(job_files) == 44
    jobs = sorted((json.loads(p.read_text(encoding="utf-8")) for p in job_files), key=lambda j: j["priority"])
    assert jobs[0]["shot"] == "v2_6"
    assert jobs[1]["shot"] == "v2_2"
    assert {j["shot"] for j in jobs[:6]} == {"v2_6", "v2_2", "v3_1", "v2_5", "v3_4", "v7_2"}
    assert all(j["kind"] == "storyboard_shot" for j in jobs)
    assert all(j["res"] == "3840x2160" for j in jobs)
    assert all(j["tex_limit"] == "OFF" for j in jobs)
    assert all(j["ttl_s"] == 900 for j in jobs)
    assert all(j["expected_file"] == f"{j['shot']}_raw.png" for j in jobs)
    assert sum(1 for j in jobs if j["samples"] == 256) == 14
    assert sum(1 for j in jobs if j["samples"] == 384) == 20
    assert sum(1 for j in jobs if j["samples"] == 512) == 10

    # Probar merge-storyboard
    out_3d = tmp_path / "renders" / "storyboard_2_0" / "3d_puro"
    out_3d.mkdir(parents=True)
    for sid in ("v1_5", "v2_6"):
        (out_3d / f"shot_{sid}.json").write_text(json.dumps({
            "blend": "TEST_UNPACKED.blend",
            "shots": [{
                "id": sid,
                "zone": pool_t4_manager.STORYBOARD_SHOT_TO_ZONE[sid],
                "preset": "EXTERIOR_HERO_256" if sid == "v1_5" else "INTERIOR_FLAGSHIP_512",
                "blender_version": "4.5.9 LTS",
                "view_transform": "AgX",
                "tex_limit": "OFF",
                "denoiser": "OPENIMAGEDENOISE",
                "magenta_pct": 0.0,
                "ok": True,
                "status": "OK",
                "seconds": 120.5,
                "ram_peak_mb": 7200.0,
                "vram_peak_mb": 5900.0,
                "worker_id": "t4_01",
            }],
        }), encoding="utf-8")
    ns_merge = SimpleNamespace(
        project_root=str(tmp_path),
        out_rel_dir="renders/storyboard_2_0/3d_puro",
        out_dir="",
        report_out="",
    )
    assert pool_t4_manager.cmd_merge_storyboard(ns_merge) == 0
    rep = json.loads((tmp_path / "renders" / "storyboard_2_0" / "reporte_storyboard_2_0.json").read_text(encoding="utf-8"))
    assert rep["total_shots"] == 2
    assert rep["ok_count"] == 2
    assert rep["expected_total"] == 44
    assert len(rep["missing_shots"]) == 42
    assert rep["gate4_failures"] == []
    assert rep["max_ram_peak_mb"] == 7200.0
    assert rep["max_vram_peak_mb"] == 5900.0


def test_pool_worker_storyboard_shot_dispatch_and_repo_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    colab_dir = REPO_ROOT / "colab"
    if str(colab_dir) not in sys.path:
        sys.path.insert(0, str(colab_dir))
    import pool_t4_worker  # noqa: E402

    fake_repo = tmp_path / "repo"
    sb_py = fake_repo / "scripts" / "storyboard" / "render_storyboard_l4_t4.py"
    sb_py.parent.mkdir(parents=True)
    sb_py.write_text("# stub\n", encoding="utf-8")

    fake_blend = tmp_path / "local.blend"
    fake_blend.write_bytes(b"BLD")
    fake_hdri = tmp_path / "golden.exr"
    fake_hdri.write_bytes(b"EXR")

    captured_cmds: list[list[str]] = []

    class _FakePopen:
        def __init__(self, cmd, stdout=None, stderr=None, text=True, bufsize=1):
            captured_cmds.append(list(cmd))
            out_idx = cmd.index("--out-dir") + 1
            rep_idx = cmd.index("--report-name") + 1
            out_dir = Path(cmd[out_idx])
            out_dir.mkdir(parents=True, exist_ok=True)
            img_p = out_dir / "v6_4_raw.png"
            Image.new("RGB", (128, 72), (100, 125, 150)).save(img_p)
            # Agrandar >10KB para _verify_png_quick
            if img_p.stat().st_size <= 10_240:
                import numpy as np

                rng = np.random.default_rng(7)
                arr = rng.integers(70, 180, size=(128, 72, 3), dtype=np.uint8)
                Image.fromarray(arr).save(img_p)
            (out_dir / cmd[rep_idx]).write_text(json.dumps({
                "shots": [{
                    "id": "v6_4",
                    "zone": "twr_transition",
                    "preset": "INTERIOR_FLAGSHIP_512",
                    "samples": 512,
                    "ram_peak_mb": 7400.0,
                    "status": "OK",
                    "ok": True,
                }]
            }), encoding="utf-8")
            self.stdout = iter(["Mem:120.0M (Peak 8100.5M) | Peak:6200.2M\n"])

        def wait(self):
            return 0

    monkeypatch.setattr(pool_t4_worker, "_is_gpu_healthy", lambda: True)
    monkeypatch.setattr(pool_t4_worker, "ensure_local_blend", lambda *a, **kw: fake_blend)
    monkeypatch.setattr(pool_t4_worker, "ensure_local_tex4k", lambda *a, **kw: None)
    monkeypatch.setattr(pool_t4_worker.subprocess, "Popen", _FakePopen)
    monkeypatch.setattr(pool_t4_worker, "_ACTIVE_REPO_DIR", fake_repo)
    monkeypatch.setattr(pool_t4_worker, "POOL_WORK_DIR", tmp_path / "pool_work")

    job = {
        "job_id": "sb2_12_v6_4",
        "kind": "storyboard_shot",
        "shot": "v6_4",
        "zone": "twr_transition",
        "quality_tier": "storyboard_2_0",
        "preset": "INTERIOR_FLAGSHIP_512",
        "samples": 512,
        "adaptive_threshold": 0.005,
        "adaptive_min_samples": 64,
        "res": "3840x2160",
        "tex_limit": "OFF",
        "blend_rel": "auto",
        "out_rel_dir": "renders/storyboard_2_0/3d_puro",
        "expected_file": "v6_4_raw.png",
        "report_file": "shot_v6_4.json",
    }
    res = pool_t4_worker.run_storyboard_shot(tmp_path, job, fake_hdri, repo_dir=fake_repo, worker_id="t4_02")
    assert res["kind"] == "storyboard_shot"
    assert res["shot"] == "v6_4"
    assert res["vram_peak_mb"] == 6200.2
    assert captured_cmds
    cmd = captured_cmds[0]
    for flag in ("--in-blender", "--prune-excluded", "--frustum-cull", "--enable-b45-lookdev", "--output-suffix", "_raw", "--tex-limit", "OFF"):
        assert flag in cmd
    assert str(sb_py) in cmd
    exists, out_p = pool_t4_worker.storyboard_output_exists(tmp_path, job)
    assert exists is True
    assert out_p.name == "v6_4_raw.png"
    assert (tmp_path / "renders" / "storyboard_2_0" / "3d_puro" / "shot_v6_4.json").is_file()


def test_storyboard_2_0_colab_notebook_contract() -> None:
    nb_path = REPO_ROOT / "colab" / "storyboard_2_0_pool_6xT4.ipynb"
    assert nb_path.is_file()
    raw = nb_path.read_text(encoding="utf-8")
    nb = json.loads(raw)
    assert len(nb["cells"]) == 3
    assert "4.5.9" in raw
    assert "AgX" in raw
    assert "OPENIMAGEDENOISE" in raw
    assert "planos-iuac-nucleo-oriente.git" in raw
    assert "--repo-dir" in raw
    assert "runtime.unassign()" in raw
    assert not re.search(r'denoiser\s*=\s*["\']OPTIX["\']', raw, re.IGNORECASE)


def test_build_storyboard_html_v2_clean_and_backward_compatible() -> None:
    sb_dir = REPO_ROOT / "scripts" / "storyboard"
    if str(sb_dir) not in sys.path:
        sys.path.insert(0, str(sb_dir))
    import build_storyboard_html  # noqa: E402

    orig_note = build_storyboard_html.SHOTS[4]["source_note"]
    v2_shots = build_storyboard_html._build_runtime_shots("Storyboard 2.0", None)
    assert len(v2_shots) == 48
    # Global SHOTS no debe mutarse
    assert build_storyboard_html.SHOTS[4]["source_note"] == orig_note
    by_id = {s["id"]: s for s in v2_shots}
    assert by_id["v1_1"]["source_note"] == "Apertura Cielo · Nano Banana 16:9"
    assert by_id["v2_2"]["source_note"] == "Blender 4.5.9 LTS · AgX · 4K · Texturas 4K · 256 spp"
    assert by_id["v5_6"]["source_note"] == "Blender 4.5.9 LTS · AgX · 4K · Texturas 4K · 384 spp"
    assert by_id["v6_4"]["source_note"] == "Blender 4.5.9 LTS · AgX · 4K · Texturas 4K · 512 spp"

    html_v2 = build_storyboard_html.generate_html(
        shots=v2_shots,
        version_label="Storyboard 2.0",
        has_v1=True,
        max_w=3840,
    )
    assert "Storyboard 2.0" in html_v2
    assert "compare-v1" in html_v2
    assert "4K 16:9" in html_v2
    assert 'loading="lazy"' in html_v2
    assert not re.search(r"L10|10_MAESTRO|11_MAESTRO|3D L4", html_v2)

    html_v1 = build_storyboard_html.generate_html()
    assert "Storyboard Técnico y Banco de Imágenes — IUAC" in html_v1
    assert "10_MAESTRO_REALISMO_L4.blend" in html_v1
    assert 'id="modeCompareV1Btn" data-mode="compare-v1" style="display:none;"' in html_v1


def test_frustum_culling_updates_view_layer_and_instanced_empty_bbox() -> None:
    from types import SimpleNamespace

    from iuac_core import frustum_culling

    updated = {"count": 0}

    class _FakeVL:
        def update(self) -> None:
            updated["count"] += 1

    class _FakeMW:
        translation = (10.0, 20.0, 0.0)

        def __matmul__(self, pt: tuple[float, float, float]) -> tuple[float, float, float]:
            return (self.translation[0] + pt[0], self.translation[1] + pt[1], self.translation[2] + pt[2])

    tpl_mesh = SimpleNamespace(
        name="_Tpl_Tree_Mesh",
        type="MESH",
        bound_box=[(-3.0, -3.0, 0.0), (3.0, 3.0, 8.0)],
        matrix_world=SimpleNamespace(translation=(0.0, 0.0, 0.0)),
    )
    tpl_col = SimpleNamespace(name="_Tpl_Tree", objects=[tpl_mesh], children=[])
    inst_empty = SimpleNamespace(
        name="Realismo_Mango_Tree_NE",
        type="EMPTY",
        bound_box=None,
        instance_collection=tpl_col,
        matrix_world=_FakeMW(),
        users_collection=[SimpleNamespace(name="06_Ext_Vialidad_y_Entorno")],
        material_slots=[],
        parent=None,
        modifiers=[],
    )
    small_panel = SimpleNamespace(
        name="Panel_L_PA6_Eco_P1_Difusor",
        type="MESH",
        bound_box=[(-0.2, -0.2, 0.0), (0.2, 0.2, 0.05)],
        matrix_world=_FakeMW(),
        users_collection=[SimpleNamespace(name="M1_PA_Planta_Alta_Integrada")],
        material_slots=[],
        parent=None,
        modifiers=[],
    )
    cam = SimpleNamespace(name="CAM_TEST", type="CAMERA", matrix_world=_FakeMW(), bound_box=None, users_collection=[], material_slots=[], parent=None, modifiers=[])
    fake_bpy = SimpleNamespace(
        data=SimpleNamespace(objects=[inst_empty, small_panel, cam], images=[]),
        context=SimpleNamespace(view_layer=_FakeVL()),
    )
    fake_scene = SimpleNamespace(camera=cam, frame_current=1)
    # Simula que los objetos estan detras de camara; aun asi NO deben podarse por bbox/tokens protegidos
    res = frustum_culling.classify_scene_objects(
        fake_bpy,
        fake_scene,
        [cam],
        w2c_fn=lambda _sc, _c, _pt: (5.0, 5.0, -20.0),
    )
    assert updated["count"] >= 1
    assert res["diags"]["Realismo_Mango_Tree_NE"] > 10.0
    pruned_names = {o.name for o in res["safe_prune"]}
    assert "Realismo_Mango_Tree_NE" not in pruned_names
    assert "Panel_L_PA6_Eco_P1_Difusor" not in pruned_names


def test_storyboard_2_0_l10_6_polish_pipeline_contracts() -> None:
    sb_src = (REPO_ROOT / "scripts" / "storyboard" / "render_storyboard_l4_t4.py").read_text(encoding="utf-8")
    wk_src = (REPO_ROOT / "colab" / "pool_t4_worker.py").read_text(encoding="utf-8")
    assert "evening_road_01_puresky_4k" in sb_src
    assert "evening_road_01_puresky_4k" in wk_src
    assert '"pb_02b_extview"' in sb_src
    assert '"v5_7": "pb_02b_extview"' in sb_src
    polish_src = (REPO_ROOT / "scripts" / "realismo" / "aplicar_ajustes_storyboard_2_0_l10_6.py").read_text(encoding="utf-8")
    assert (
        '"open_double_door": "Int3A_Puerta_Doble_Blanca"' in sb_src
        or ("rig_and_open_all_storyboard_doors" in polish_src and '"close_hinges"' in sb_src)
    )
    assert "bpy.context.view_layer.update()" in sb_src
    # Verificar que no exista asignacion activa denoiser='OPTIX' via AST (ignora docstrings)
    tree = ast.parse(sb_src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if getattr(tgt, "attr", "") == "denoiser" and isinstance(node.value, ast.Constant):
                    assert str(node.value.value).upper() != "OPTIX"
    cat = json.loads((REPO_ROOT / "04_Trabajo en equipo" / "catalogo_hero_4k.json").read_text(encoding="utf-8"))
    by_id = {e["id"]: e for e in cat["entries"]}
    assert by_id["hdri_sky_golden_4k"]["polyhaven_slug"] == "evening_road_01_puresky"
    assert "manto_asfaltico_rojo_" in by_id["ext_azotea_terracota"]["image_prefixes"]


def test_door_rig_specs_and_frustum_protection_and_storyboard_regressions() -> None:
    from iuac_core import door_rig, frustum_culling

    # 1. Proteccion en frustum_culling para pivotes/hojas/herrajes/rejas detras de camara
    for tok in ("hinge_", "hoja_", "tirador", "manilla", "herraje", "reja_"):
        assert tok in frustum_culling.STRUCTURAL_NAME_TOKENS, f"Falta token '{tok}' en STRUCTURAL_NAME_TOKENS"

    class _FakeVL:
        def update(self) -> None:
            pass

    class _FakeMW:
        translation = (0.0, 0.0, 0.0)

        def __matmul__(self, pt: tuple[float, float, float]) -> tuple[float, float, float]:
            return pt

    protected_names = (
        "Hinge_TWR_Puerta",
        "TWR_Puerta_Hoja",
        "Int3A_Puerta_Doble_Blanca_Tirador_1",
        "M5_Arq_PuertaSE_Manilla_00",
        "Puerta_w_coord_s_0_Herraje_Sup_0",
        "Int6_Reja_Roja_Norte",
    )
    objs = [
        SimpleNamespace(
            name=nm,
            type="MESH" if nm != "Hinge_TWR_Puerta" else "EMPTY",
            bound_box=[(-0.2, -0.2, 0.0), (0.2, 0.2, 0.8)] if nm != "Hinge_TWR_Puerta" else None,
            instance_collection=None,
            matrix_world=_FakeMW(),
            users_collection=[SimpleNamespace(name="M5_APP_Reforma_Arquitectonica")],
            material_slots=[],
            parent=None,
            modifiers=[],
        )
        for nm in protected_names
    ]
    cam = SimpleNamespace(
        name="CAM_DOOR_TEST",
        type="CAMERA",
        matrix_world=_FakeMW(),
        bound_box=None,
        users_collection=[],
        material_slots=[],
        parent=None,
        modifiers=[],
    )
    fake_bpy = SimpleNamespace(
        data=SimpleNamespace(objects=objs + [cam], images=[]),
        context=SimpleNamespace(view_layer=_FakeVL()),
    )
    fake_scene = SimpleNamespace(camera=cam, frame_current=1)
    cls_res = frustum_culling.classify_scene_objects(
        fake_bpy,
        fake_scene,
        [cam],
        w2c_fn=lambda _sc, _c, _pt: (5.0, 5.0, -25.0),
    )
    pruned = {o.name for o in cls_res["safe_prune"]}
    for nm in protected_names:
        assert nm not in pruned, f"Objeto de puerta podado por frustum_culling: {nm}"

    # 2. Integridad de door_rig.py sin duplicados y closed_deg=90.0 en Golf y Sec
    all_hinge_specs = (
        list(door_rig.IUAC_MAIN_ENTRANCE_SPECS)
        + list(door_rig.PB_SEGUNDA_ENTRADA_SPECS)
        + list(door_rig.HINGE_DOOR_SPECS)
    )
    seen_hinges: set[str] = set()
    seen_ids: set[str] = set()
    for sp in all_hinge_specs:
        for req in ("door_id", "hinge_name", "collection", "pivot_local", "open_deg", "swing_dir", "children"):
            assert req in sp, f"Falta '{req}' en spec {sp}"
        assert sp["hinge_name"] not in seen_hinges, f"hinge_name duplicado: {sp['hinge_name']}"
        assert sp["door_id"] not in seen_ids, f"door_id duplicado: {sp['door_id']}"
        seen_hinges.add(sp["hinge_name"])
        seen_ids.add(sp["door_id"])
        assert sp["swing_dir"] in (-1, 1)
        assert len(sp["pivot_local"]) == 3
        assert len(sp["children"]) >= 1

    pb_by_name = {}
    for sp in door_rig.PB_EXISTING_HINGE_SPECS:
        for req in ("name", "door_id", "closed_deg", "open_deg", "swing_dir"):
            assert req in sp, f"Falta '{req}' en PB spec {sp}"
        assert sp["name"] not in seen_hinges, f"name duplicado: {sp['name']}"
        assert sp["door_id"] not in seen_ids, f"door_id duplicado: {sp['door_id']}"
        seen_hinges.add(sp["name"])
        seen_ids.add(sp["door_id"])
        pb_by_name[sp["name"]] = sp

    assert pb_by_name["Puerta_w_golf_e_0"]["closed_deg"] == 90.0
    assert pb_by_name["Puerta_w_sec_e_0"]["closed_deg"] == 90.0
    for nm in ("Puerta_w_kilo_s_0", "Puerta_w_nov_n_0", "Puerta_w_caf_e_0", "Puerta_w_caf_s_0"):
        assert pb_by_name[nm]["closed_deg"] == 0.0

    twr_spec = next(sp for sp in all_hinge_specs if sp["hinge_name"] == "Hinge_TWR_Puerta")
    assert "M2_Sim_Cajon_Puerta_Oeste" in twr_spec["children"]

    terr_spec = next(sp for sp in all_hinge_specs if sp["hinge_name"] == "Hinge_PA_Terr_Puerta")
    assert terr_spec.get("start_open", True) is False

    vestn_spec = next(sp for sp in all_hinge_specs if sp["hinge_name"] == "Hinge_VestN_PuertaN")
    assert vestn_spec.get("start_open", True) is False
    assert "VestN_Cartel_Prohibido" in vestn_spec["children"]

    bano_spec = next(sp for sp in all_hinge_specs if sp["hinge_name"] == "Hinge_Int3B_Bano")
    assert "Int3B_Cartel_Bano" in bano_spec["children"]

    # 3. Regresiones de puertas en render_storyboard_l4_t4.py
    sb_src = (REPO_ROOT / "scripts" / "storyboard" / "render_storyboard_l4_t4.py").read_text(encoding="utf-8")

    def _shot_block(sid: str) -> str:
        m = re.search(rf'"{sid}":\s*\{{(.*?)\n        \}},', sb_src, re.DOTALL)
        assert m is not None, f"No se encontro bloque de toma '{sid}' en render_storyboard_l4_t4.py"
        return m.group(1)

    assert "open_double_door" not in _shot_block("v5_9")
    assert "Puerta_w_kilo_s_0" not in _shot_block("v5_5")
    for sid in ("v5_12", "v5_13"):
        assert "M5_Arq_PuertaSE_Hoja" not in _shot_block(sid)
    blk_67 = _shot_block("v6_7")
    assert "TWR_Puerta_Hoja" not in blk_67
    assert "M2_Puerta_Oeste_Hoja" not in blk_67
    for sid in ("v6_3", "v6_4", "v6_5", "v6_6"):
        blk = _shot_block(sid)
        assert '"close_hinges": ["Hinge_TWR_Puerta"]' in blk, f"{sid} debe cerrar Hinge_TWR_Puerta temporalmente"
    assert '"close_hinges": ["Hinge_M5_PuertaD6"]' in _shot_block("v6_1")


def test_storyboard_3_0_pool_16xt4_and_ai_enhanced_html_contracts(tmp_path: Path) -> None:
    # 1. Contrato del notebook 16x T4
    nb_path = REPO_ROOT / "colab" / "storyboard_3_0_pool_16xT4.ipynb"
    assert nb_path.is_file()
    raw = nb_path.read_text(encoding="utf-8")
    nb = json.loads(raw)
    assert len(nb["cells"]) == 3
    for token in ("16x", "4.5.9", "AgX", "OPENIMAGEDENOISE", "planos-iuac-nucleo-oriente.git", "--repo-dir", "runtime.unassign()"):
        assert token in raw, f"Falta '{token}' en storyboard_3_0_pool_16xT4.ipynb"
    assert not re.search(r'denoiser\s*=\s*["\']OPTIX["\']', raw, re.IGNORECASE)

    # 2. Paridad total de zonas entre pool_t4_manager y render_storyboard_l4_t4 (incluida v5_7) + prefijo sb3_
    colab_dir = REPO_ROOT / "colab"
    sb_dir = REPO_ROOT / "scripts" / "storyboard"
    for d in (colab_dir, sb_dir):
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))
    import build_storyboard_html  # noqa: E402
    import pool_t4_manager  # noqa: E402
    import render_storyboard_l4_t4  # noqa: E402

    assert pool_t4_manager.STORYBOARD_SHOT_TO_ZONE == render_storyboard_l4_t4.SHOT_TO_ZONE
    assert pool_t4_manager.STORYBOARD_SHOT_TO_ZONE["v5_7"] == "pb_02b_extview"

    cur_p = tmp_path / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "releases" / "CURRENT.json"
    cur_p.parent.mkdir(parents=True)
    cur_p.write_text(json.dumps({"blend_rel": "escenas/trabajo/00_realismo/render_pkg_t4/releases/TEST_SB3.blend"}), encoding="utf-8")
    ns_enq = SimpleNamespace(
        project_root=str(tmp_path),
        stage_dir="",
        blend_rel="auto",
        quality_tier="storyboard_2_0",
        res="3840x2160",
        hero_4k_shots="",
        out_rel_dir="renders/storyboard_3_0/3d_puro",
        shots="ALL_44",
        priority=10,
        max_retries=2,
        ttl_s=1200,
    )
    assert pool_t4_manager.cmd_enqueue_storyboard(ns_enq) == 0
    jfiles = sorted((tmp_path / "renders" / "trabajo" / "_pool_t4" / "pending").glob("*.json"))
    assert len(jfiles) == 44
    assert all(p.name.startswith("sb3_") for p in jfiles)
    jobs = [json.loads(p.read_text(encoding="utf-8")) for p in jfiles]
    assert all(j["ttl_s"] == 1200 for j in jobs)
    assert next(j for j in jobs if j["shot"] == "v5_7")["zone"] == "pb_02b_extview"

    # 3. Contrato HTML Storyboard 3.0 con --ai-enhanced
    v3_shots = build_storyboard_html._build_runtime_shots("Storyboard 3.0", None, ai_enhanced=True)
    by_id = {s["id"]: s for s in v3_shots}
    assert by_id["v1_1"]["source_note"] == "Apertura Cielo · Nano Banana 16:9"
    assert by_id["v2_2"]["source_note"] == "Blender 4.5.9 LTS · AgX · 4K · 256 spp + Mejora IA Nano Banana"
    assert by_id["v5_6"]["source_note"] == "Blender 4.5.9 LTS · AgX · 4K · 384 spp + Mejora IA Nano Banana"
    assert by_id["v6_4"]["source_note"] == "Blender 4.5.9 LTS · AgX · 4K · 512 spp + Mejora IA Nano Banana"

    html_v3 = build_storyboard_html.generate_html(
        shots=v3_shots,
        version_label="Storyboard 3.0",
        has_v1=False,
        max_w=3840,
        ai_enhanced=True,
    )
    for token in (
        "◀ 3D Puro 4K (AgX)",
        "Final IA 4K (Nano Banana) ▶",
        "Storyboard 3.0 (IA)",
        "3D Puro 4K",
        "3D vs IA",
    ):
        assert token in html_v3, f"Falta '{token}' en HTML Storyboard 3.0"
    assert not re.search(r"L10|10_MAESTRO|11_MAESTRO|3D L4", html_v3)


def test_techo_terminal_real_4k_swap_mapping_and_agx_sanity(tmp_path: Path) -> None:
    from iuac_core import agx_ocio

    # 1. Clasificacion exacta de slots (height EXR != hdri, micro != macro)
    assert texture_swap_4k._detect_slot("techo_terminal_2k_albedo.png") == "diff"
    assert texture_swap_4k._detect_slot("techo_terminal_2k_height.exr") == "height"
    assert texture_swap_4k._detect_slot("techo_terminal_2k_nor_gl.png") == "nor_gl"
    assert texture_swap_4k._detect_slot("techo_terminal_2k_rough.png") == "rough"
    assert texture_swap_4k._detect_slot("techo_terminal_2k_ao.png") == "ao"
    assert texture_swap_4k._detect_slot("techo_terminal_2k_masks.png") == "masks"
    assert texture_swap_4k._detect_slot("techo_terminal_2k_micro_nor_gl.png") == "micro_nor_gl"
    assert texture_swap_4k._detect_slot("techo_terminal_2k_micro_rough.png") == "micro_rough"

    # 2. Swap 2K -> 4K usando catalogo real y manifest temporal
    sub4k = tmp_path / "ext_techo_terminal_real"
    sub4k.mkdir(parents=True)
    files_map = {
        "albedo": ("techo_terminal_4k_albedo.png", "RGB", 4096, 3276, 51.2),
        "height": ("techo_terminal_4k_height.exr", "RGB", 4096, 3276, 102.4),
        "nor_gl": ("techo_terminal_4k_nor_gl.png", "RGB", 4096, 3276, 51.2),
        "rough": ("techo_terminal_4k_rough.png", "L", 4096, 3276, 12.8),
        "ao": ("techo_terminal_4k_ao.png", "L", 4096, 3276, 12.8),
        "masks": ("techo_terminal_4k_masks.png", "RGBA", 4096, 3276, 51.2),
    }
    manifest = {"entries": {"ext_techo_terminal_real": {}}}
    for slot, (fname, mode, w, h, vram) in files_map.items():
        (sub4k / fname).write_bytes(b"ok")
        manifest["entries"]["ext_techo_terminal_real"][slot] = {
            "w": w, "h": h, "mode": mode, "disk_mb": 1.0, "vram_mb": vram, "file": f"ext_techo_terminal_real/{fname}"
        }
    (tmp_path / "manifest_4k_hero.json").write_text(json.dumps(manifest), encoding="utf-8")

    class _FakeImg:
        def __init__(self, name: str, cs: str) -> None:
            self.name = name
            self.filepath = f"/tex/{name}"
            self.filepath_raw = self.filepath
            self.source = "FILE"
            self.packed_file = None
            self.colorspace_settings = SimpleNamespace(name=cs)
            self.size = (2048, 1638)
            self.depth = 32
            self.reloaded = False

        def reload(self) -> None:
            self.reloaded = True

    names_cs = [
        ("techo_terminal_2k_albedo.png", "sRGB"),
        ("techo_terminal_2k_height.exr", "Non-Color"),
        ("techo_terminal_2k_nor_gl.png", "Non-Color"),
        ("techo_terminal_2k_rough.png", "Non-Color"),
        ("techo_terminal_2k_ao.png", "Non-Color"),
        ("techo_terminal_2k_masks.png", "Non-Color"),
        ("techo_terminal_2k_micro_nor_gl.png", "Non-Color"),
        ("techo_terminal_2k_micro_rough.png", "Non-Color"),
        ("manto_asfaltico_rojo_diff.jpg", "sRGB"),
    ]
    imgs = [_FakeImg(n, cs) for n, cs in names_cs]
    by_name = {i.name: i for i in imgs}
    fake_nodes_v2 = [SimpleNamespace(type="TEX_IMAGE", image=i) for i in imgs[:-1]]
    fake_nodes_old = [SimpleNamespace(type="TEX_IMAGE", image=imgs[-1])]
    fake_mats = [
        SimpleNamespace(name="Membrana_Techo_Terminal_Real_L10_7", use_nodes=True, node_tree=SimpleNamespace(nodes=fake_nodes_v2)),
        SimpleNamespace(name="Membrana_Azotea_Rojo_Terracota_PBR", use_nodes=True, node_tree=SimpleNamespace(nodes=fake_nodes_old)),
    ]
    fake_bpy = SimpleNamespace(
        data=SimpleNamespace(images=imgs, materials=fake_mats),
        context=SimpleNamespace(scene=SimpleNamespace(world=None)),
    )
    res = texture_swap_4k.apply_hero_4k_swap(
        fake_bpy, tex4k_dir=tmp_path, zone="exterior", max_extra_vram_mb=1200.0
    )
    assert res["swapped_count"] == 6
    swapped_by_img = {s["image"]: s for s in res["swapped_images"]}
    for slot, (fname, _m, _w, _h, _v) in files_map.items():
        ext = ".exr" if slot == "height" else ".png"
        k2 = f"techo_terminal_2k_{slot}{ext}"
        assert k2 in swapped_by_img
        assert swapped_by_img[k2]["target"] == fname
    assert by_name["techo_terminal_2k_albedo.png"].colorspace_settings.name == "sRGB"
    assert by_name["techo_terminal_2k_height.exr"].colorspace_settings.name == "Non-Color"
    # Micro 2K y material legado intactos
    assert "techo_terminal_2k_micro_nor_gl.png" not in swapped_by_img
    assert "techo_terminal_2k_micro_rough.png" not in swapped_by_img
    assert "manto_asfaltico_rojo_diff.jpg" not in swapped_by_img

    # 3. Sanity de agx_ocio
    import numpy as np
    lin_mid = np.array([0.18, 0.18, 0.18])
    out_agx = agx_ocio.linear_to_agx_mhc(lin_mid, exposure=0.0)
    assert 0.35 <= float(out_agx.mean()) <= 0.55
    assert float(agx_ocio.delta_e_2000(agx_ocio.srgb_to_lab(np.array([0.5, 0.25, 0.2])), agx_ocio.srgb_to_lab(np.array([0.5, 0.25, 0.2])))) == pytest.approx(0.0, abs=1e-6)


def test_video_continuo_auto_queue_contracts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import datetime as _dt

    colab_dir = REPO_ROOT / "colab"
    if str(colab_dir) not in sys.path:
        sys.path.insert(0, str(colab_dir))
    import colab_video_render  # noqa: E402
    import pool_t4_manager  # noqa: E402
    import pool_t4_worker  # noqa: E402

    # 1. Sharding part_XX/frame_XXXXX.png
    assert colab_video_render.frame_rel_path(1, 1000).as_posix() == "part_00/frame_00001.png"
    assert colab_video_render.frame_rel_path(1000, 1000).as_posix() == "part_00/frame_01000.png"
    assert colab_video_render.frame_rel_path(1001, 1000).as_posix() == "part_01/frame_01001.png"
    assert colab_video_render.frame_rel_path(9772, 1000).as_posix() == "part_09/frame_09772.png"
    assert colab_video_render.frame_rel_path(42, 0).as_posix() == "frame_0042.png"
    assert "VIDEO_CONTINUO_AUTO_QUEUE" in colab_video_render.PRESETS

    # 2. Encolado mixto mono-zona (256 spp / 20f vs 512 spp / 10f) + 1 piloto por zona (p10) + resto p20 + ttl=360
    vid_cur = tmp_path / "escenas" / "trabajo" / "00_realismo" / "render_pkg_t4" / "releases" / "VIDEO_CONTINUO_30FPS_CURRENT.json"
    vid_cur.parent.mkdir(parents=True)
    vid_cur.write_text(json.dumps({"blend_rel": "escenas/trabajo/00_realismo/render_pkg_t4/releases/TEST_VID.blend"}), encoding="utf-8")
    meta_p = tmp_path / "meta.json"
    meta_p.write_text(json.dumps({
        "fps": 30,
        "res_x": 1280,
        "res_y": 720,
        "blocks": [
            {"name": "B01_Ext", "zone": "exterior_day", "start": 1, "end": 45, "dark_interior": False},
            {"name": "B04B_Dir", "zone": "pb_02b", "start": 46, "end": 68, "dark_interior": True},
            {"name": "B04C_Ind", "zone": "pb_02b", "start": 69, "end": 100, "dark_interior": False},
            {"name": "B07A_TWR", "zone": "twr_transition", "start": 101, "end": 115, "dark_interior": True},
        ],
    }), encoding="utf-8")
    ns_enq = SimpleNamespace(
        project_root=str(tmp_path),
        stage_dir="",
        preset="VIDEO_CONTINUO_AUTO_QUEUE",
        meta_json=str(meta_p),
        meta_json_rel="renders/trabajo/qa_video_30fps_local/video_continuo_30fps_meta.json",
        frame_start=0,
        frame_end=0,
        chunk_frames=120,
        chunk_frames_256=20,
        chunk_frames_512=10,
        frame_step=1,
        fps=30,
        shutter=0.35,
        samples=0,
        res_x=1280,
        res_y=720,
        tex_limit="",
        shard_size=1000,
        sync_every=4,
        ttl_s=360,
        blend_rel="auto_video",
        out_rel_dir="renders/video_produccion/test_vid",
        priority=20,
        pilot_priority=10,
        max_retries=2,
        clean_video_pending=True,
    )
    assert pool_t4_manager.cmd_enqueue_video(ns_enq) == 0
    pend_dir = tmp_path / "renders" / "trabajo" / "_pool_t4" / "pending"
    jobs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(pend_dir.glob("vid30_*.json"))]
    # B01: 45f/20 -> 3; B04B: 23f/10 -> 3; B04C: 32f/20 -> 2; B07A: 15f/10 -> 2 => 10 chunks
    assert len(jobs) == 10
    assert all(j["ttl_s"] == 360 and j["fps"] == 30 and j["tex_limit"] == "OFF" and j["shard_size"] == 1000 for j in jobs)
    assert all(j["blend_rel"].endswith("TEST_VID.blend") for j in jobs)
    j256 = [j for j in jobs if not j["dark_interior"]]
    j512 = [j for j in jobs if j["dark_interior"]]
    assert len(j256) == 5 and all(j["samples"] == 256 and j["adaptive_threshold"] == 0.010 and (j["frame_end"] - j["frame_start"] + 1) <= 20 for j in j256)
    assert len(j512) == 5 and all(j["samples"] == 512 and j["adaptive_threshold"] == 0.006 and (j["frame_end"] - j["frame_start"] + 1) <= 10 for j in j512)
    pilots = [j for j in jobs if j["priority"] == 10]
    normals = [j for j in jobs if j["priority"] == 20]
    assert {j["zone"] for j in pilots} == {"exterior_day", "pb_02b", "twr_transition"}
    assert len(pilots) == 3 and len(normals) == 7

    # 3. list_pending_jobs agrupa por prioridad ascendente y mezcla dentro de la misma prioridad
    seen_orders = set()
    for _ in range(12):
        ordered = pool_t4_worker.list_pending_jobs(pend_dir, shuffle_within_priority=True)
        prios = [x[2]["priority"] for x in ordered]
        assert prios == sorted(prios)
        seen_orders.add(tuple(x[2]["job_id"] for x in ordered if x[2]["priority"] == 20))
    assert len(seen_orders) >= 2

    # 4. cleanup_stale_locks respeta heartbeat_utc con ttl_s=360
    clmd = tmp_path / "claimed"
    clmd.mkdir()
    now_dt = _dt.datetime(2027, 1, 2, 12, 0, 0, tzinfo=_dt.timezone.utc)
    fresh = clmd / "job_fresh.w1.lock"
    stale = clmd / "job_stale.w2.lock"
    fresh.write_text(json.dumps({"job_id": "job_fresh", "worker_id": "w1", "heartbeat_utc": "2027-01-02T11:57:00Z", "ttl_s": 360}), encoding="utf-8")
    stale.write_text(json.dumps({"job_id": "job_stale", "worker_id": "w2", "heartbeat_utc": "2027-01-02T11:53:00Z", "ttl_s": 360}), encoding="utf-8")
    assert pool_t4_worker.cleanup_stale_locks(clmd, now_dt) == 1
    assert fresh.is_file() and not stale.exists()

    # 5. run_video_chunk agnostico a calidad pasa todos los parametros CLI + skip-existing shardeado
    fake_repo = tmp_path / "repo"
    (fake_repo / "colab").mkdir(parents=True)
    (fake_repo / "colab" / "colab_video_render.py").write_text("# stub\n", encoding="utf-8")
    fake_blend = tmp_path / "TEST_VID.blend"
    fake_blend.write_bytes(b"B")
    fake_hdri = tmp_path / "gold.exr"
    fake_hdri.write_bytes(b"H")
    captured_cmds: list[list[str]] = []

    def _fake_call(cmd: list[str]) -> int:
        captured_cmds.append(list(cmd))
        out_drive = tmp_path / "renders" / "video_produccion" / "test_vid"
        for f in range(46, 56):
            fp = out_drive / colab_video_render.frame_rel_path(f, 1000)
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_bytes(b"PNGDATA" * 2000)
        return 0

    monkeypatch.setattr(pool_t4_worker, "_is_gpu_healthy", lambda: True)
    monkeypatch.setattr(pool_t4_worker, "ensure_local_blend", lambda *a, **kw: fake_blend)
    monkeypatch.setattr(pool_t4_worker, "ensure_local_tex4k", lambda *a, **kw: None)
    monkeypatch.setattr(pool_t4_worker, "POOL_WORK_DIR", tmp_path / "pool_work")
    monkeypatch.setattr(pool_t4_worker.subprocess, "call", _fake_call)

    sample_job = next(j for j in j512 if j["frame_start"] == 46)
    res = pool_t4_worker.run_video_chunk(tmp_path, sample_job, fake_hdri, repo_dir=fake_repo, worker_id="t4_test")
    assert res["frames_expected"] == 10 and res["samples"] == 512 and res["fps"] == 30 and res["shard_size"] == 1000
    cmd = captured_cmds[0]
    for tok in ("--fps", "30", "--samples", "512", "--noise-threshold", "0.006", "--adaptive-min-samples", "64", "--shard-size", "1000", "--sync-drive-dir", "--zone-override", "pb_02b", "--prune-excluded", "--no-placeholder"):
        assert tok in cmd, f"Falta {tok} en cmd video_chunk"
    ok_all, ok_cnt = pool_t4_worker.video_chunk_all_frames_exist(tmp_path, sample_job)
    assert ok_all is True and ok_cnt == 10

    # 6. Contrato del notebook universal 29x T4
    nb_path = REPO_ROOT / "colab" / "video_pool_auto_queue_T4.ipynb"
    assert nb_path.is_file()
    raw_nb = nb_path.read_text(encoding="utf-8")
    nb = json.loads(raw_nb)
    assert len(nb["cells"]) == 3
    for tok in ("29", "4.5.9", "AgX", "OPENIMAGEDENOISE", "VIDEO_CONTINUO_30FPS_CURRENT.json", "--drain-and-exit", "--stagger-max-s", "runtime.unassign()", "planos-iuac-nucleo-oriente.git"):
        assert tok in raw_nb, f"Falta {tok} en video_pool_auto_queue_T4.ipynb"
    assert not re.search(r'denoiser\s*=\s*["\']OPTIX["\']', raw_nb, re.IGNORECASE)

    # 7. exportar_paquete_render_t4 soporta --current-pointer sin sobrescribir CURRENT.json
    exp_src = (REPO_ROOT / "scripts" / "realismo" / "exportar_paquete_render_t4.py").read_text(encoding="utf-8")
    assert "--current-pointer" in exp_src
    assert 'if eff_pointer == "CURRENT.json":' in exp_src

    # 8. Proteccion TWR en frustum_culling + poda exterior blackout en twr_sim/twr_transition
    for tok in ("sb_twr_", "m2_sim_", "m2_eb810e_", "m2_silla_evaluador_"):
        assert tok in frustum_culling.STRUCTURAL_NAME_TOKENS, f"Falta {tok} en STRUCTURAL_NAME_TOKENS"
    cvr_src = (REPO_ROOT / "colab" / "colab_video_render.py").read_text(encoding="utf-8")
    assert "_TWR_BLACKOUT_EXT_EXCLUDES" in cvr_src
    assert "all_blinds_closed" in cvr_src
    assert 'only_zone not in ("twr_transition", "twr_sim")' not in cvr_src


def test_twr_blind_pivot_repair_idempotent() -> None:
    import math as _m

    colab_dir = REPO_ROOT / "colab"
    if str(colab_dir) not in sys.path:
        sys.path.insert(0, str(colab_dir))
    import colab_video_render  # noqa: E402

    # Matriz 4x4 equivalente a INT_FINAL_Edificio_IUAC_Root (t=(-47.14, 16.39, 0.105), rot_z=1.7491)
    rz = 1.7491
    c, s = _m.cos(rz), _m.sin(rz)
    tx, ty, tz = -47.14, 16.39, 0.105
    R = [
        [c, -s, 0.0, tx],
        [s,  c, 0.0, ty],
        [0.0, 0.0, 1.0, tz],
        [0.0, 0.0, 0.0, 1.0],
    ]
    R_inv = [
        [ c, s, 0.0, -(c * tx + s * ty)],
        [-s, c, 0.0, -(-s * tx + c * ty)],
        [0.0, 0.0, 1.0, -tz],
        [0.0, 0.0, 0.0, 1.0],
    ]

    class _V:
        def __init__(self, co: tuple[float, float, float]) -> None:
            self.co = co

    class _Mesh:
        def __init__(self, coords: list[tuple[float, float, float]]) -> None:
            self.vertices = [_V(p) for p in coords]
            self.users = 1
            self.updated = False

        def update(self) -> None:
            self.updated = True

    class _Obj:
        def __init__(self, name: str, ob_type: str, data: Any = None, parent: Any = None, loc: tuple[float, float, float] = (0.0, 0.0, 0.0), mw: Any = None) -> None:
            self.name = name
            self.type = ob_type
            self.data = data
            self.parent = parent
            self.location = loc
            self.matrix_world = mw

    def _corrupt(orig_pts: list[tuple[float, float, float]], z_piv: float) -> list[tuple[float, float, float]]:
        out = []
        for p in orig_pts:
            p_lb = colab_video_render._mat4_apply(R_inv, p)
            out.append((p_lb[0], p_lb[1], p_lb[2] - z_piv))
        return out

    root = _Obj("INT_FINAL_Edificio_IUAC_Root", "EMPTY", mw=R)
    ref = _Obj("TWR_Cristales_Inclinados_360", "MESH", data=_Mesh([(-4.303, 29.495, 15.003)]))
    piv_top = _Obj("SB_TWR_BlindPivot_Top", "EMPTY", parent=root, loc=(0.0, 0.0, 15.812))
    piv_door = _Obj("SB_TWR_DoorBlindPivot", "EMPTY", parent=root, loc=(0.0, 0.0, 14.945))

    orig_centers = {
        "M2_Sim_Pantalla_Oeste":  ([(-4.984, 30.723, 15.812), (-4.984, 30.723, 14.203)], piv_top, 15.812),
        "M2_Sim_Pantalla_Norte":  ([(-3.050, 32.234, 15.812), (-3.050, 32.234, 14.203)], piv_top, 15.812),
        "M2_Sim_Pantalla_Este":   ([(-1.116, 30.320, 15.812), (-1.116, 30.320, 14.203)], piv_top, 15.812),
        "M2_Sim_Blackout_Sur":    ([(-3.050, 28.406, 15.812), (-3.050, 28.406, 14.203)], piv_top, 15.812),
        "M2_Sim_Blackout_Sobrepuerta": ([(-5.038, 28.815, 15.812), (-5.038, 28.815, 14.203)], piv_top, 15.812),
        "M2_Sim_Estor_Puerta_Oeste":   ([(-5.112, 28.790, 14.945), (-5.112, 28.790, 14.190)], piv_door, 14.945),
    }
    objs = {
        root.name: root,
        ref.name: ref,
        piv_top.name: piv_top,
        piv_door.name: piv_door,
    }
    for nm, (pts, piv, zp) in orig_centers.items():
        objs[nm] = _Obj(nm, "MESH", data=_Mesh(_corrupt(pts, zp)), parent=piv)

    fake_bpy = SimpleNamespace(data=SimpleNamespace(objects=objs))
    rep1 = colab_video_render.repair_twr_blind_pivots_if_misplaced(None, bpy_mod=fake_bpy)
    assert len(rep1["repaired"]) == 6
    assert rep1["already_ok"] == []
    assert rep1["skipped"] == []
    for item in rep1["repaired"]:
        assert item["dist_after_m"] < 4.0
        assert item["z_piv_local"][1] == pytest.approx(0.0, abs=1e-4)

    snap = {nm: [v.co for v in objs[nm].data.vertices] for nm in orig_centers}
    rep2 = colab_video_render.repair_twr_blind_pivots_if_misplaced(None, bpy_mod=fake_bpy)
    assert rep2["repaired"] == []
    assert len(rep2["already_ok"]) == 6
    for nm in orig_centers:
        assert [v.co for v in objs[nm].data.vertices] == snap[nm]


def test_compilar_videos_recorrido_30fps_contracts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vid_dir = REPO_ROOT / "scripts" / "video"
    if str(vid_dir) not in sys.path:
        sys.path.insert(0, str(vid_dir))
    import compilar_videos_finales as cvf  # noqa: E402

    # 1. collect_frames recursivo sobre part_00/ y part_01/, ignorando 0 B y copias de conflicto
    p0 = tmp_path / "part_00"
    p1 = tmp_path / "part_01"
    p0.mkdir()
    p1.mkdir()
    (p0 / "frame_00001.png").write_bytes(b"PNGDATA")
    (p0 / "frame_00001 (1).png").write_bytes(b"DUPDATA")
    (p0 / "frame_00002.png").write_bytes(b"")  # 0 B -> ignorado
    (p0 / "frame_00003.png").write_bytes(b"PNGDATA")
    (p1 / "frame_01001.png").write_bytes(b"PNGDATA")
    (p1 / "frame_01002 (2).png").write_bytes(b"DUPDATA")
    got = cvf.collect_frames(tmp_path)
    assert [n for n, _ in got] == [1, 3, 1001]
    assert [p.name for _, p in got] == ["frame_00001.png", "frame_00003.png", "frame_01001.png"]

    # 2. VIDEO_SPECS['recorrido_30fps']: cobertura exacta 1..9772 sin huecos ni solapes + 4 recintos nuevos
    spec = cvf.VIDEO_SPECS["recorrido_30fps"]
    assert spec["expected_range"] == (1, 9772)
    labels = spec["labels"]
    assert labels[0][0] == 1 and labels[-1][1] == 9772
    prev_end = 0
    for lo, hi, txt in labels:
        assert lo == prev_end + 1, f"Hueco/solape en label {txt}: {lo} vs {prev_end}"
        assert hi >= lo and txt.strip()
        prev_end = hi
    all_txt = " | ".join(t for _, _, t in labels)
    for req in (
        "Planta Alta · Coordinación Académica",
        "Planta Alta · Dirección / Jefatura Académica",
        "Planta Baja · Coordinación Académica",
        "Planta Baja · Dirección Académica",
    ):
        assert req in all_txt, f"Falta rótulo requerido: {req}"

    # 3. parse_args soporta --video recorrido_30fps --preset slow --crf 15 --fps 30
    monkeypatch.setattr(
        sys,
        "argv",
        ["compilar_videos_finales.py", "--video", "recorrido_30fps", "--preset", "slow", "--crf", "15", "--fps", "30"],
    )
    args = cvf.parse_args()
    assert args.video == "recorrido_30fps"
    assert args.preset == "slow"
    assert args.crf == 15
    assert args.fps == 30




