"""
scripts/modulos/m2_torre_control_twr/qa_render_m2.py

Script de renderizado QA multi-cámara para el módulo M2 (Cabina TWR - Piso 3),
diseñado para ejecutarse en Google Colab (GPU A100) desde la Celda 5 de
`colab/render_por_modulo.ipynb` (`MODULO_QA="M2"`, `QA_MODO="SCRIPT_MODULO"`),
o directamente con Blender 3.6.23 LTS.

Características:
- Reutiliza `configure_cycles_auto()` desde `scripts/modulos/_common.py` (OPTIX -> CUDA).
- Si Blender ya abrió el `.blend` (`bpy.data.filepath` no vacío), NO lo reabre.
- Renderiza las 10 cámaras QA (`01`..`10`: 6 REAL + 4 SIMULADOR) a 1920x1080@100%, 64 spp por defecto.
- Oculta temporalmente los objetos de techo/plafón/antenas/parasoles/puente solo en
  `02_cenital_planta_sin_techo.png` y los restaura en bloque `finally`.
- Genera `qa_render_summary.json` en el directorio de salida con el mismo esquema
  que `colab/colab_qa_multicam.py`.
- Soporta `--dry-run` para validar cámaras y lista de techo en VM sin renderizar.

Uso directo:
  blender -b escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend \
      --python-exit-code 1 --python scripts/modulos/m2_torre_control_twr/qa_render_m2.py -- --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import check_blender_36, configure_cycles_auto, module_paths

COL_SIM_FIXED = "M2_Sim_Hardware_Fijo"
COL_SIM_REAL = "M2_Sim_Estado_REAL"
COL_SIM_ACTIVE = "M2_Sim_Estado_SIMULADOR"

QA_CAMERAS: list[tuple[str, str, bool]] = [
    ("CAM_M2_QA_01_Puerta_Consola_N", "01_real_puerta_consola_proyectores.png", False),
    ("CAM_M2_QA_02_Cenital_Sin_Techo", "02_real_cenital_planta_sin_techo.png", False),
    ("CAM_M2_QA_03_Detalle_Consola", "03_real_detalle_consola_sillas_bk.png", False),
    ("CAM_M2_QA_04_Muro_Sur_Equipos", "04_real_muro_sur_sillas_plegadas.png", False),
    ("CAM_M2_QA_05_Pasarela_Barandal", "05_real_pasarela_barandal_no.png", False),
    ("CAM_M2_QA_06_Exterior_Cristales_N", "06_real_exterior_cristales_cero_invasiones.png", False),
    ("CAM_M2_QA_07_Sim_Evaluadores_270", "07_sim_vista_evaluadores_270.png", True),
    ("CAM_M2_QA_08_Sim_Diagonal_Inmersion", "08_sim_diagonal_inmersion_270.png", True),
    ("CAM_M2_QA_09_Sim_Detalle_Proyectores_Sillas", "09_sim_detalle_proyectores_sillas_eval.png", True),
    ("CAM_M2_QA_10_Sim_Exterior_Blackout_360", "10_sim_exterior_blackout_360.png", True),
]

ROOF_HIDE_PREFIXES: tuple[str, ...] = (
    "TWR_Techo_",
    "TWR_Cornisa_",
    "TWR_Antenas_",
    "TWR_Balizas_",
    "TWR_Escalera_Marinera",
    "M2_Plafon_",
    "M2_Marcos_LED_",
    "M2_Difusor_HVAC_",
    "M2_Detector_Humo",
    "M2_Altavoz_VHF_",
    "M2_Letrero_Salida",
    "M2_Parasoles_",
    "M2_Puente_Instrumentos_",
    "M2_Techo_Monitor_",
    "M2_Sim_Cajones_",
    "M2_Sim_Barras_Recogidas_",
    "M2_Proyector_EB810E_",
    "M2_EB810E_Optica_",
    "M2_Sim_Blackout_Sobrepuerta",
)


def apply_modo_simulador(scene: bpy.types.Scene, activo: bool) -> None:
    """Alterna la Cabina Dual TWR entre Modo REAL (False) y Modo SIMULADOR 360° (True)."""
    activo = bool(activo)
    scene["twr_modo_simulador"] = activo

    col_fixed = bpy.data.collections.get(COL_SIM_FIXED)
    col_real = bpy.data.collections.get(COL_SIM_REAL)
    col_sim = bpy.data.collections.get(COL_SIM_ACTIVE)
    if col_fixed is not None:
        col_fixed.hide_viewport = False
        col_fixed.hide_render = False
    if col_real is not None:
        col_real.hide_viewport = activo
        col_real.hide_render = activo
    if col_sim is not None:
        col_sim.hide_viewport = not activo
        col_sim.hide_render = not activo

    # Atenuar plafones LED del techo base (4.2 -> 0.21 ~5%)
    led_mat = bpy.data.materials.get("LED_Techo_Cabina_TWR")
    if led_mat is not None and led_mat.use_nodes and led_mat.node_tree is not None:
        bsdf = next((n for n in led_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is not None:
            em_s = bsdf.inputs.get("Emission Strength")
            if em_s is not None:
                em_s.default_value = 0.15 if activo else 4.2

    # Ajustar energías de luces de techo/consola
    light_targets = {
        "M2_Luz_Techo_Norte": 0.5 if activo else 42.0,
        "M2_Luz_Techo_Sur": 0.4 if activo else 36.0,
        "M2_Luz_Consola_O": 1.8 if activo else 6.0,
        "M2_Luz_Consola_E": 1.8 if activo else 6.0,
    }
    for lname, energy in light_targets.items():
        lobj = bpy.data.objects.get(lname)
        if lobj is not None and lobj.type == "LIGHT":
            lobj.data.energy = energy

    scene.view_settings.exposure = 0.12 if activo else 0.0
    bpy.context.view_layer.update()


def parse_args(argv: list[str]) -> argparse.Namespace:
    args_list = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser(description="QA multi-cámara dual M2 (REAL + SIMULADOR) para GPU o CPU nocturno.")
    parser.add_argument("--dry-run", action="store_true", help="Validar cámaras, modos y techo sin renderizar.")
    parser.add_argument("--cpu-nocturno", action="store_true", help="Preset CPU rápido en memoria: 960x540, 24 spp, noise 0.05, OIDN RGB_ALBEDO.")
    parser.add_argument("--cpu-final", action="store_true", help="Preset CPU final en memoria: 1280x720, 32 spp, noise 0.05, OIDN RGB_ALBEDO.")
    parser.add_argument("--view", type=int, default=0, help="Índice 1..10 de una sola cámara por subproceso Blender (0 = todas).")
    parser.add_argument("--samples", type=int, default=64, help="Muestras Cycles (default 64).")
    parser.add_argument("--res-x", type=int, default=1920, help="Ancho en píxeles (default 1920).")
    parser.add_argument("--res-y", type=int, default=1080, help="Alto en píxeles (default 1080).")
    parser.add_argument("--res-percent", type=int, default=100, help="Porcentaje de resolución (default 100).")
    parser.add_argument("--noise-threshold", type=float, default=0.03, help="Umbral adaptativo (default 0.03).")
    parser.add_argument("--only-cam", type=str, default="", help="Substrings separados por coma para filtrar cámaras.")
    parser.add_argument("--out-dir", type=str, default="", help="Directorio de salida opcional para PNG y resumen.")
    return parser.parse_args(args_list)


def resolve_out_dir(cli_out_dir: str) -> Path:
    if cli_out_dir.strip():
        out = Path(cli_out_dir.strip()).resolve()
        out.mkdir(parents=True, exist_ok=True)
        return out
    env_out = os.environ.get("IUAC_QA_OUT_DIR", "").strip()
    if env_out:
        out = Path(env_out).resolve()
        out.mkdir(parents=True, exist_ok=True)
        return out
    return module_paths("M2", ensure_dirs=True)["renders_qa_dir"]


def ensure_blend_open() -> None:
    if bpy.data.filepath:
        print(f"[qa_render_m2] Usando escena ya abierta: {bpy.data.filepath}")
        return
    env_blend = os.environ.get("IUAC_LOCAL_BLEND", "").strip()
    blend_path = Path(env_blend).resolve() if env_blend else module_paths("M2", ensure_dirs=False)["blend_out"]
    if not blend_path.is_file():
        raise FileNotFoundError(f"No se encontró el archivo .blend M2: {blend_path}")
    print(f"[qa_render_m2] Abriendo escena: {blend_path}")
    bpy.ops.wm.open_mainfile(filepath=str(blend_path), use_scripts=False)


def main() -> None:
    ver = check_blender_36()
    args = parse_args(sys.argv)
    print(f"[qa_render_m2] Blender {ver[0]}.{ver[1]}.{ver[2]}")

    ensure_blend_open()
    out_dir = resolve_out_dir(args.out_dir)
    scene = bpy.context.scene

    if args.cpu_final:
        eff_res_x, eff_res_y, eff_samples, eff_noise, denoiser_passes = 1280, 720, 32, 0.05, "RGB_ALBEDO"
    elif args.cpu_nocturno:
        eff_res_x, eff_res_y, eff_samples, eff_noise, denoiser_passes = 960, 540, 24, 0.05, "RGB_ALBEDO"
    else:
        eff_res_x, eff_res_y, eff_samples, eff_noise, denoiser_passes = (
            args.res_x,
            args.res_y,
            args.samples,
            args.noise_threshold,
            "RGB_ALBEDO_NORMAL",
        )

    backend, active_gpus = configure_cycles_auto(
        scene,
        samples=eff_samples,
        noise_threshold=eff_noise,
        res_x=eff_res_x,
        res_y=eff_res_y,
        res_percent=args.res_percent,
        use_persistent_data=False,
    )
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = denoiser_passes
    scene.render.use_persistent_data = False
    scene.render.image_settings.file_format = "PNG"

    # Validar existencia de las 10 cámaras QA y subcolecciones duales
    missing_cams = [cname for cname, _, _ in QA_CAMERAS if bpy.data.objects.get(cname) is None]
    if missing_cams:
        raise RuntimeError(f"Faltan cámaras QA requeridas en la escena: {missing_cams}")
    missing_cols = [c for c in (COL_SIM_FIXED, COL_SIM_REAL, COL_SIM_ACTIVE) if bpy.data.collections.get(c) is None]
    if missing_cols:
        raise RuntimeError(f"Faltan subcolecciones de Cabina Dual: {missing_cols}")

    roof_hide_names = sorted(
        o.name for o in bpy.data.objects if o.name.startswith(ROOF_HIDE_PREFIXES)
    )

    if args.view:
        if not (1 <= args.view <= len(QA_CAMERAS)):
            raise RuntimeError(f"Índice --view={args.view} fuera de rango (1..{len(QA_CAMERAS)}).")
        candidates = [QA_CAMERAS[args.view - 1]]
    else:
        candidates = QA_CAMERAS

    filters = [tok.strip().lower() for tok in args.only_cam.split(",") if tok.strip()]
    selected = [
        (cname, fname, modo_sim)
        for cname, fname, modo_sim in candidates
        if not filters or any(tok in fname.lower() or tok in cname.lower() for tok in filters)
    ]
    if not selected:
        raise RuntimeError(f"Filtro --only-cam='{args.only_cam}' / --view={args.view} no coincidió con ninguna cámara QA.")

    print(
        f"[qa_render_m2] Backend={backend} | GPUs={active_gpus or ['CPU']} | "
        f"Denoiser={scene.cycles.denoiser} ({scene.cycles.denoising_input_passes}) | "
        f"Res={scene.render.resolution_x}x{scene.render.resolution_y}@{scene.render.resolution_percentage}% | "
        f"Samples={scene.cycles.samples} | Noise={scene.cycles.adaptive_threshold} | "
        f"Cámaras={len(selected)}/{len(QA_CAMERAS)} (REAL+SIM) | Out={out_dir}"
    )
    print(f"[qa_render_m2] Objetos de techo a ocultar en cenital ({len(roof_hide_names)}): {roof_hide_names}")

    if args.dry_run:
        for idx, (cname, fname, modo_sim) in enumerate(selected, start=1):
            cam_obj = bpy.data.objects[cname]
            mtag = "[SIM]" if modo_sim else "[REAL]"
            rtag = " (oculta techo)" if "cenital" in fname else ""
            print(f"  [DRY-RUN {idx}/{len(selected)}] {mtag} {cname} ({cam_obj.data.type}) -> {fname}{rtag}")
        print(f"[qa_render_m2] DRY-RUN PASS — {len(selected)}/{len(QA_CAMERAS)} cámaras y modo dual verificadas (0 frames renderizados).")
        return

    orig_camera = scene.camera
    orig_overwrite = scene.render.use_overwrite
    orig_placeholder = scene.render.use_placeholder
    orig_modo_sim = bool(scene.get("twr_modo_simulador", False))
    scene.render.use_overwrite = True
    scene.render.use_placeholder = False

    t_total_0 = time.time()
    timings: list[dict[str, Any]] = []
    rendered_files: list[str] = []

    @bpy.app.handlers.persistent
    def _m2_render_safeguard(scn: Any, _depsgraph: Any = None) -> None:
        scn.cycles.use_denoising = True
        scn.cycles.denoiser = "OPENIMAGEDENOISE"
        scn.cycles.denoising_input_passes = denoiser_passes
        scn.render.use_persistent_data = False

    bpy.app.handlers.render_init.append(_m2_render_safeguard)
    bpy.app.handlers.render_pre.append(_m2_render_safeguard)

    try:
        for idx, (cname, fname, modo_sim) in enumerate(selected, start=1):
            apply_modo_simulador(scene, modo_sim)
            cam_obj = bpy.data.objects[cname]
            if cam_obj.name not in scene.objects:
                scene.collection.objects.link(cam_obj)
            scene.camera = cam_obj
            out_png = out_dir / fname
            scene.render.filepath = str(out_png)

            hidden_prev: dict[str, bool] = {}
            try:
                if "cenital" in fname:
                    for nm in roof_hide_names:
                        ob = bpy.data.objects.get(nm)
                        if ob is not None:
                            hidden_prev[nm] = ob.hide_render
                            ob.hide_render = True

                mtag = "SIMULADOR" if modo_sim else "REAL"
                print(f"[qa_render_m2] [{idx}/{len(selected)}] [{mtag}] Renderizando {cname} -> {out_png.name}...")
                t0 = time.time()
                bpy.ops.render.render(write_still=True)
                dt = round(time.time() - t0, 2)
            finally:
                for nm, prev in hidden_prev.items():
                    ob = bpy.data.objects.get(nm)
                    if ob is not None:
                        ob.hide_render = prev

            if not out_png.is_file() or out_png.stat().st_size == 0:
                raise RuntimeError(f"Render vacío o ausente: {out_png}")
            size_bytes = out_png.stat().st_size
            print(f"[qa_render_m2]   -> OK en {dt:.2f} s ({size_bytes / 1024:.1f} KB)")
            timings.append(
                {
                    "camera": cname,
                    "file": out_png.name,
                    "modo_simulador": modo_sim,
                    "skipped": False,
                    "seconds": dt,
                    "size_bytes": size_bytes,
                }
            )
            rendered_files.append(out_png.name)
    finally:
        for hlist in (bpy.app.handlers.render_init, bpy.app.handlers.render_pre):
            if _m2_render_safeguard in hlist:
                hlist.remove(_m2_render_safeguard)
        apply_modo_simulador(scene, orig_modo_sim)
        scene.camera = orig_camera
        scene.render.use_overwrite = orig_overwrite
        scene.render.use_placeholder = orig_placeholder

    total_seconds = round(time.time() - t_total_0, 2)
    summary = {
        "mode": "SCRIPT_MODULO",
        "module": "M2",
        "script": "scripts/modulos/m2_torre_control_twr/qa_render_m2.py",
        "blender_version": ".".join(str(v) for v in bpy.app.version),
        "backend": backend,
        "gpus": active_gpus,
        "blend_filepath": bpy.data.filepath,
        "out_dir": str(out_dir),
        "resolution_x": scene.render.resolution_x,
        "resolution_y": scene.render.resolution_y,
        "resolution_percentage": scene.render.resolution_percentage,
        "samples": scene.cycles.samples,
        "noise_threshold": scene.cycles.adaptive_threshold,
        "camera_filter": args.only_cam,
        "camera_count": len(selected),
        "total_seconds": total_seconds,
        "rendered_files": rendered_files,
        "timings": timings,
    }
    summary_path = out_dir / "qa_render_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[qa_render_m2] Resumen guardado: {summary_path} | Total: {total_seconds:.2f} s")


if __name__ == "__main__":
    main()
