"""
scripts/modulos/_common.py

Utilidades compartidas para los 4 módulos de trabajo en equipo (`M1`..`M4`).
Funciona tanto en Python estándar (análisis satelital, validación JSON, scripts CLI)
como dentro de Blender 3.6.23 LTS (`bpy` se importa bajo demanda).

Ejemplo de uso desde `scripts/modulos/m1_ensamblaje_edificio/mi_script.py`:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from _common import PROJECT_ROOT, load_empalme, module_paths, check_blender_36, get_bsdf, make_col, pack_and_save
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]
EMPALME_JSON: Path = PROJECT_ROOT / "04_Trabajo en equipo" / "empalme_maestro.json"
ESTADO_JSON: Path = PROJECT_ROOT / "04_Trabajo en equipo" / "estado_modulos.json"


def load_empalme() -> dict[str, Any]:
    """Carga el contrato maestro de coordenadas y módulos (`empalme_maestro.json`)."""
    if not EMPALME_JSON.is_file():
        raise FileNotFoundError(f"No se encontró el contrato maestro: {EMPALME_JSON}")
    return json.loads(EMPALME_JSON.read_text(encoding="utf-8"))


def module_paths(module_id: str, ensure_dirs: bool = False) -> dict[str, Path]:
    """
    Devuelve las rutas absolutas aisladas asignadas a un módulo (`M1`, `M2`, `M3`, `M4`).
    """
    key = module_id.strip().upper()
    empalme = load_empalme()
    modulos = empalme.get("modulos", {})
    if key not in modulos:
        valid = ", ".join(sorted(modulos.keys()))
        raise KeyError(f"Módulo inválido '{module_id}'. Valores válidos: {valid}")

    spec = modulos[key]
    paths: dict[str, Path] = {
        "project_root": PROJECT_ROOT,
        "scripts_dir": PROJECT_ROOT / spec["carpeta_scripts"],
        "guia_dir": PROJECT_ROOT / spec["carpeta_guia"],
        "blend_out": PROJECT_ROOT / spec["salida_blend"],
        "renders_qa_dir": PROJECT_ROOT / spec["carpeta_renders_qa"],
        "textures_dir": PROJECT_ROOT / spec["carpeta_textures"],
        "models_dir": PROJECT_ROOT / spec["carpeta_models"],
    }
    if "salida_analisis_json" in spec:
        paths["analisis_json"] = PROJECT_ROOT / spec["salida_analisis_json"]

    if ensure_dirs:
        for name in ("scripts_dir", "guia_dir", "renders_qa_dir", "textures_dir", "models_dir"):
            paths[name].mkdir(parents=True, exist_ok=True)
        paths["blend_out"].parent.mkdir(parents=True, exist_ok=True)
        if "analisis_json" in paths:
            paths["analisis_json"].parent.mkdir(parents=True, exist_ok=True)

    return paths


def check_blender_36() -> tuple[int, int, int]:
    """Verifica que el script corra dentro de Blender 3.6.x LTS."""
    import bpy  # type: ignore

    major, minor, patch = bpy.app.version
    if (major, minor) != (3, 6):
        raise RuntimeError(
            f"Este proyecto exige Blender 3.6.x LTS (probado en 3.6.23). "
            f"Versión detectada: {major}.{minor}.{patch}."
        )
    return (major, minor, patch)


def get_bsdf(mat: Any) -> Any:
    """Localiza el nodo Principled BSDF por `type` (seguro en Blender español e inglés)."""
    if mat is None or not getattr(mat, "use_nodes", False) or mat.node_tree is None:
        return None
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def make_col(name: str, parent: Any = None, link_to_scene: bool = True) -> Any:
    """Crea o reutiliza una colección y la vincula a `parent` o a la colección raíz de la escena."""
    import bpy  # type: ignore

    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    target = parent if parent is not None else bpy.context.scene.collection
    if link_to_scene and col.name not in target.children:
        target.children.link(col)
    return col


def pack_and_save(filepath: Path | str, purge_orphans: bool = True, compress: bool = True) -> Path:
    """Empaqueta imágenes externas, purga bloques huérfanos y guarda el `.blend`."""
    import bpy  # type: ignore

    out_path = Path(filepath).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        bpy.ops.file.pack_all()
    except RuntimeError as exc:
        print(f"[AVISO] pack_all omitió algún archivo no crítico: {exc}", file=sys.stderr)
    if purge_orphans:
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_path), compress=compress)
    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"[OK] Escena guardada y empaquetada: {out_path} ({size_mb:.2f} MB)")
    return out_path


if __name__ == "__main__":
    info = load_empalme()
    print(f"Proyecto: {info['proyecto']} | Blender estricto: {info['blender_version_estricta']}")
    for mid in ("M1", "M2", "M3", "M4"):
        p = module_paths(mid, ensure_dirs=False)
        print(f"  [{mid}] -> {p['blend_out'].relative_to(PROJECT_ROOT)}")
