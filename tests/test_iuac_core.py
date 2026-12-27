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

from iuac_core import geo, mesh_ops, paths, render_profile  # noqa: E402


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
