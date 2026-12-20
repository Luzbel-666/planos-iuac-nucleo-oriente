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


def configure_cycles_auto(
    scene: Any = None,
    *,
    samples: int | None = None,
    noise_threshold: float = 0.03,
    res_x: int = 0,
    res_y: int = 0,
    res_percent: int | None = None,
    use_persistent_data: bool = True,
) -> tuple[str, list[str]]:
    """
    Configura Cycles GPU automáticamente (OPTIX -> CUDA, CPU desactivada si hay GPU).
    Activa OPENIMAGEDENOISE (`RGB_ALBEDO_NORMAL`) y `use_persistent_data`.
    Si no existe GPU NVIDIA disponible, hace fallback a CPU emitiendo un aviso claro.
    """
    import bpy  # type: ignore

    prefs = bpy.context.preferences
    cycles_addon = prefs.addons.get("cycles")
    if cycles_addon is None:
        raise RuntimeError("El addon 'cycles' no está disponible en esta instalación de Blender.")

    cycles_prefs = cycles_addon.preferences
    selected_backend: str | None = None
    active_gpus: list[str] = []

    for backend in ("OPTIX", "CUDA"):
        try:
            cycles_prefs.compute_device_type = backend
            cycles_prefs.get_devices()
        except Exception:
            continue

        gpu_devices = [d for d in cycles_prefs.devices if d.type != "CPU"]
        if not gpu_devices:
            continue

        for device in cycles_prefs.devices:
            if device.type == "CPU":
                device.use = False
            else:
                device.use = True
                active_gpus.append(f"{device.name} ({device.type})")

        selected_backend = backend
        break

    target_scene = scene if scene is not None else bpy.context.scene
    target_scene.render.engine = "CYCLES"

    if selected_backend and active_gpus:
        target_scene.cycles.device = "GPU"
        print(f"[_common] Cycles GPU activo -> {selected_backend}: {', '.join(active_gpus)}")
    else:
        cycles_prefs.compute_device_type = "NONE"
        cycles_prefs.get_devices()
        for device in cycles_prefs.devices:
            device.use = device.type == "CPU"
        target_scene.cycles.device = "CPU"
        print(
            "[AVISO] Sin GPU OPTIX/CUDA detectada; usando CPU. "
            "No renderices escenas pesadas en CPU dentro de la VM: usa Google Colab (GPU A100).",
            file=sys.stderr,
        )
        selected_backend = "CPU"

    if res_x and res_x > 0 and res_y and res_y > 0:
        target_scene.render.resolution_x = int(res_x)
        target_scene.render.resolution_y = int(res_y)
    if res_percent is not None and res_percent > 0:
        target_scene.render.resolution_percentage = max(1, min(100, int(res_percent)))
    if samples is not None and samples > 0:
        target_scene.cycles.samples = max(1, int(samples))

    target_scene.cycles.use_adaptive_sampling = True
    target_scene.cycles.adaptive_threshold = max(0.0001, float(noise_threshold))
    target_scene.cycles.use_denoising = True

    ram_gb: float | None = None
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        try:
            for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("MemTotal:"):
                    parts = line.split()
                    if len(parts) >= 2:
                        ram_gb = round(int(parts[1]) / (1024 * 1024), 2)
                    break
        except Exception:
            ram_gb = None
    low_ram = ram_gb is not None and ram_gb < 20.0

    if selected_backend == "OPTIX" and low_ram:
        try:
            target_scene.cycles.denoiser = "OPTIX"
            target_scene.cycles.denoising_input_passes = "RGB_ALBEDO"
        except Exception:
            target_scene.cycles.denoiser = "OPENIMAGEDENOISE"
            target_scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    else:
        target_scene.cycles.denoiser = "OPENIMAGEDENOISE"
        target_scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"

    target_scene.render.use_persistent_data = False if low_ram else bool(use_persistent_data)
    return selected_backend, active_gpus


def build_colab_qa_request(
    module_id: str,
    request_id: str,
    *,
    qa_modo: str | None = None,
    blend_rel: str = "",
    script_rel: str = "",
    camera_filter: str = "",
    res_preset: str = "Escena nativa (0x0)",
    res_percent: int = 100,
    samples: int = 64,
    noise_threshold: float = 0.03,
    skip_existing: bool = False,
    actualizar_script_github: bool = False,
    min_blend_size_bytes: int = 0,
) -> dict[str, Any]:
    """
    Construye un payload `render_request.json` compatible con la Celda 6
    (Cola Automática / Granja A100) de `colab/render_por_modulo.ipynb`.
    """
    mod_key = module_id.strip().upper()
    if mod_key not in ("M1", "M2", "M3", "M4"):
        raise ValueError(f"Módulo inválido '{module_id}'. Usa 'M1', 'M2', 'M3' o 'M4'.")
    req_id = str(request_id).strip()
    if not req_id:
        raise ValueError("`request_id` no puede estar vacío (ej: 'm2_iter_01').")

    payload: dict[str, Any] = {
        "request_id": req_id,
        "modulo": mod_key,
        "camera_filter": str(camera_filter).strip(),
        "res_preset": str(res_preset).strip() or "Escena nativa (0x0)",
        "res_percent": max(1, min(100, int(res_percent))),
        "samples": max(1, int(samples)),
        "noise_threshold": max(0.0001, float(noise_threshold)),
        "skip_existing": bool(skip_existing),
        "actualizar_script_github": bool(actualizar_script_github),
        "min_blend_size_bytes": max(0, int(min_blend_size_bytes)),
    }
    if qa_modo is not None and str(qa_modo).strip():
        modo = str(qa_modo).strip().upper()
        if modo not in ("AUTO_CAMARAS", "SCRIPT_MODULO"):
            raise ValueError(f"`qa_modo` inválido '{qa_modo}'. Usa 'AUTO_CAMARAS' o 'SCRIPT_MODULO'.")
        payload["qa_modo"] = modo
    if blend_rel.strip():
        payload["blend_rel"] = blend_rel.strip().lstrip("/\\")
    if script_rel.strip():
        payload["script_rel"] = script_rel.strip().lstrip("/\\")
    return payload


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
