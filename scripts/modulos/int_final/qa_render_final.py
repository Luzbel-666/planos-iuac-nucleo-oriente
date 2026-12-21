"""
scripts/modulos/int_final/qa_render_final.py

Renderizador QA rápido 100% Cycles CPU local para la misión INT_FINAL:
  - 854x480 (16:9), 18 spp (rango obligatorio 16-20), noise_threshold=0.06
  - OPENIMAGEDENOISE (RGB_ALBEDO), use_persistent_data=False
  - 1 cámara por subproceso fresco de Blender para evitar OOM
  - SOLO ajustes en memoria: el `.blend` conserva 1920x1080 nativo y texturas completas

Uso:
    python3 scripts/modulos/int_final/qa_render_final.py --views 1,2,3
    python3 scripts/modulos/int_final/qa_render_final.py --views 4,5,6
    python3 scripts/modulos/int_final/qa_render_final.py --views 7,8,9,10
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SCRIPT_PATH = Path(__file__).resolve()
PROJECT_ROOT = SCRIPT_PATH.parents[3]
DEFAULT_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_maestra_svbc_iuac_completa.blend"
DEFAULT_OUT = PROJECT_ROOT / "renders" / "trabajo" / "00_integracion_final"

# (camera_name, output_png, modo_simulador_twr, is_interior)
VIEWS: list[tuple[str, str, bool, bool]] = [
    ("CAM_INT_FINAL_01_Cenital_Completa", "01_int_final_cenital_completa.png", False, False),
    ("CAM_INT_FINAL_02_Aerea_Fachada_Principal_AvAero", "02_int_final_fachada_principal_avaero.png", False, False),
    ("CAM_INT_FINAL_03_Aerea_Airside_TWR_Hangares", "03_int_final_airside_twr_hangares.png", False, False),
    ("CAM_INT_FINAL_04_Peatonal_Loggia_Vano0", "04_int_final_peatonal_loggia_vano0.png", False, False),
    ("CAM_INT_FINAL_05_TWR_REAL_Pistas_SVBC", "05_int_final_twr_real_pistas_svbc.png", False, True),
    ("CAM_INT_FINAL_06_TWR_SIMULADOR_270", "06_int_final_twr_simulador_270.png", True, True),
    ("CAM_INT_FINAL_07_APP_M5_Interior", "07_int_final_app_m5_interior.png", False, True),
    ("CAM_INT_FINAL_08_Transicion_IUAC_H1_M3", "08_int_final_transicion_iuac_h1_m3.png", False, False),
    ("CAM_INT_FINAL_09_Base_Z_Esquina_Airside", "09_int_final_base_z_esquina_airside.png", False, False),
    ("CAM_INT_FINAL_10_APP_M5_Muro_Oeste", "10_int_final_app_m5_muro_oeste.png", False, True),
]


def _vm_peak_mb() -> float:
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmPeak:"):
                return round(int(line.split()[1]) / 1024.0, 1)
    except Exception:
        pass
    return -1.0


def _parse_args(argv: list[str], inside_blender: bool) -> argparse.Namespace:
    args_list = argv[argv.index("--") + 1 :] if (inside_blender and "--" in argv) else argv[1:]
    p = argparse.ArgumentParser(description="QA Cycles CPU local 480p (1 cámara por subproceso) para INT_FINAL.")
    p.add_argument("--worker", action="store_true")
    p.add_argument("--view", type=int, default=0)
    p.add_argument("--views", type=str, default="")
    p.add_argument("--blend", default=str(DEFAULT_BLEND))
    p.add_argument("--out-dir", default=str(DEFAULT_OUT))
    p.add_argument("--res-x", type=int, default=854)
    p.add_argument("--res-y", type=int, default=480)
    p.add_argument("--samples", type=int, default=18)
    p.add_argument("--noise-threshold", type=float, default=0.06)
    p.add_argument("--texture-limit", choices=["AUTO", "OFF", "512", "1024", "2048"], default="AUTO")
    p.add_argument("--simplify-subdiv", type=int, default=1)
    p.add_argument("--blender-bin", default="")
    return p.parse_args(args_list)


def _resolve_blender(cli_bin: str) -> str:
    if cli_bin.strip():
        return cli_bin.strip()
    lb = Path.home() / ".local" / "bin" / "blender"
    if lb.is_file():
        return str(lb)
    found = shutil.which("blender")
    if found:
        return found
    raise FileNotFoundError("No se encontró Blender 3.6.23 LTS.")


def _merge_summary(out_dir: Path, blend_path: str, args: argparse.Namespace, new_rows: list[dict[str, Any]], total_s: float) -> Path:
    sp = out_dir / "qa_render_summary.json"
    existing: dict[str, dict[str, Any]] = {}
    if sp.is_file():
        try:
            old = json.loads(sp.read_text(encoding="utf-8"))
            for r in old.get("timings", []):
                if r.get("file"):
                    existing[r["file"]] = dict(r)
        except Exception:
            pass
    for r in new_rows:
        existing[r["file"]] = dict(r)
    ordered = [existing[fn] for _, fn, _, _ in VIEWS if fn in existing]
    data = {
        "mision": "INT_FINAL",
        "mode": "CPU_LOCAL_SUBPROCESS_480P",
        "blender_version": "3.6.23",
        "blend_filepath": blend_path,
        "out_dir": str(out_dir),
        "resolution_x": args.res_x,
        "resolution_y": args.res_y,
        "samples": args.samples,
        "noise_threshold": args.noise_threshold,
        "denoiser": "OPENIMAGEDENOISE",
        "denoising_input_passes": "RGB_ALBEDO",
        "use_persistent_data": False,
        "batch_views": len(new_rows),
        "total_views_in_summary": len(ordered),
        "batch_seconds": total_s,
        "rendered_files": [r["file"] for r in new_rows],
        "timings": ordered,
    }
    sp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return sp


def run_orchestrator(args: argparse.Namespace) -> None:
    bb = _resolve_blender(args.blender_bin)
    blend_path = Path(args.blend).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.views.strip():
        idxs = [int(x.strip()) for x in args.views.split(",") if x.strip().isdigit() and 1 <= int(x.strip()) <= len(VIEWS)]
    else:
        idxs = list(range(1, len(VIEWS) + 1))
    assert idxs, "Sin vistas válidas."

    print(
        f"[QA INT_FINAL CPU] {args.res_x}x{args.res_y}@{args.samples}spp noise={args.noise_threshold} "
        f"tex={args.texture_limit} | views={idxs}"
    )
    t_all = time.time()
    rows: list[dict[str, Any]] = []
    for idx in idxs:
        cname, fname, modo_sim, is_int = VIEWS[idx - 1]
        out_p = out_dir / fname
        meta_p = Path(f"/tmp/int_final_view_{idx}.json")
        if meta_p.exists():
            meta_p.unlink()
        cmd = [
            bb, "-b", str(blend_path), "--python-exit-code", "1",
            "--python", str(SCRIPT_PATH), "--",
            "--worker", "--view", str(idx),
            "--out-dir", str(out_dir),
            "--res-x", str(args.res_x), "--res-y", str(args.res_y),
            "--samples", str(args.samples), "--noise-threshold", str(args.noise_threshold),
            "--texture-limit", args.texture_limit, "--simplify-subdiv", str(args.simplify_subdiv),
        ]
        print(f"\n[QA INT_FINAL] >>> Vista {idx}/{len(VIEWS)} [{'SIM' if modo_sim else 'REAL'}] {cname} -> {fname}")
        t0 = time.time()
        proc = subprocess.run(cmd, cwd=str(PROJECT_ROOT))
        dt = round(time.time() - t0, 2)
        if proc.returncode != 0:
            raise RuntimeError(f"Subproceso falló en vista {idx} ({cname}), exit={proc.returncode}")
        sz = out_p.stat().st_size if out_p.is_file() else 0
        vm = -1.0
        if meta_p.is_file():
            try:
                vm = json.loads(meta_p.read_text(encoding="utf-8")).get("vm_peak_mb", -1.0)
            except Exception:
                pass
        print(f"[QA INT_FINAL] <<< OK {fname}: {dt:.2f} s ({sz/1024:.1f} KB, VmPeak={vm:.1f} MB)")
        rows.append({
            "view": idx,
            "camera": cname,
            "file": fname,
            "modo_simulador": modo_sim,
            "is_interior": is_int,
            "seconds": dt,
            "size_bytes": sz,
            "vm_peak_mb": vm,
            "resolution": f"{args.res_x}x{args.res_y}",
            "samples": args.samples,
        })
    total_s = round(time.time() - t_all, 2)
    sp = _merge_summary(out_dir, str(blend_path), args, rows, total_s)
    print(f"\n[QA INT_FINAL] Resumen: {sp} | Tanda: {total_s:.2f} s")


def run_worker(args: argparse.Namespace) -> None:
    import bpy
    sys.path.insert(0, str(SCRIPT_PATH.parent))
    sys.path.insert(0, str(SCRIPT_PATH.parent.parent))
    from _common import check_blender_36
    from ensamblar_maestra_svbc_iuac import set_modo_simulador

    check_blender_36()
    cname, fname, modo_sim, is_int = VIEWS[args.view - 1]
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_png = out_dir / fname

    scene = bpy.context.scene
    cam = bpy.data.objects.get(cname)
    if cam is None:
        raise RuntimeError(f"Cámara faltante: {cname}")

    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "NONE"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "CPU"

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(args.samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = float(args.noise_threshold)
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO"
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transparent_max_bounces = 12
    scene.render.resolution_x = int(args.res_x)
    scene.render.resolution_y = int(args.res_y)
    scene.render.resolution_percentage = 100
    scene.render.use_persistent_data = False
    scene.render.threads_mode = "AUTO"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.use_overwrite = True
    scene.render.use_placeholder = False

    eff_tex = "512" if args.texture_limit == "AUTO" else args.texture_limit
    use_simp = (args.simplify_subdiv >= 0) or (eff_tex != "OFF")
    scene.render.use_simplify = use_simp
    if use_simp and args.simplify_subdiv >= 0:
        scene.render.simplify_subdivision_render = args.simplify_subdiv
    scene.cycles.texture_limit_render = eff_tex
    scene.cycles.debug_use_spatial_splits = False

    set_modo_simulador(scene, modo_sim)
    scene.camera = cam
    scene.render.filepath = str(out_png)

    @bpy.app.handlers.persistent
    def _safeguard(scn: Any, _deps: Any = None) -> None:
        scn.cycles.use_denoising = True
        scn.cycles.denoiser = "OPENIMAGEDENOISE"
        scn.cycles.denoising_input_passes = "RGB_ALBEDO"
        scn.render.use_persistent_data = False
        scn.render.use_simplify = use_simp
        if use_simp and args.simplify_subdiv >= 0:
            scn.render.simplify_subdivision_render = args.simplify_subdiv
        scn.cycles.texture_limit_render = eff_tex

    bpy.app.handlers.render_init.append(_safeguard)
    bpy.app.handlers.render_pre.append(_safeguard)

    bpy.ops.render.render(write_still=True)
    Path(f"/tmp/int_final_view_{args.view}.json").write_text(
        json.dumps({"view": args.view, "file": fname, "vm_peak_mb": _vm_peak_mb()}),
        encoding="utf-8",
    )


def main() -> None:
    try:
        import bpy  # noqa: F401
        in_bl = True
    except ImportError:
        in_bl = False
    args = _parse_args(sys.argv, in_bl)
    if args.worker:
        run_worker(args)
    else:
        run_orchestrator(args)


if __name__ == "__main__":
    main()
