"""
scripts/modulos/int_a_edificio_m1_m2/qa_render_m1_m2.py

Orquestador + worker de renders QA nocturnos 100% autónomos para INT_A (M2 -> M1).
Ejecuta OBLIGATORIAMENTE 1 cámara por subproceso fresco de Blender para liberar
el 100% de la RAM entre vistas y evitar OOM en escenas grandes (~1.3 GB).

Uso (orquestador en Python estándar — sin bpy):
    python3 scripts/modulos/int_a_edificio_m1_m2/qa_render_m1_m2.py --dry-run
    python3 scripts/modulos/int_a_edificio_m1_m2/qa_render_m1_m2.py --res-x 960 --res-y 540 --samples 24 --noise-threshold 0.05
    python3 scripts/modulos/int_a_edificio_m1_m2/qa_render_m1_m2.py --res-x 1280 --res-y 720 --samples 32 --noise-threshold 0.05

Uso interno (worker dentro de Blender 3.6.23 LTS):
    blender -b escena_edificio_iuac_m1_m2.blend --python-exit-code 1 --python qa_render_m1_m2.py -- --worker --view 1
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SCRIPT_PATH = Path(__file__).resolve()
PROJECT_ROOT = SCRIPT_PATH.parents[3]
DEFAULT_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_integracion_final" / "escena_edificio_iuac_m1_m2.blend"
DEFAULT_OUT_DIR = PROJECT_ROOT / "renders" / "trabajo" / "00_int_a_m1_m2_qa"

COL_SIM_FIXED = "M2_Sim_Hardware_Fijo"
COL_SIM_REAL = "M2_Sim_Estado_REAL"
COL_SIM_ACTIVE = "M2_Sim_Estado_SIMULADOR"
LEGACY_TWR_FILL_LIGHT = "Fill_Cabina_TWR_Interior"

QA_VIEWS: list[tuple[str, str, bool]] = [
    ("CAM_INT_A_01_Ext_Edificio_M1_TWR_REAL", "01_inta_ext_edificio_m1_twr_real.png", False),
    ("CAM_INT_A_02_Int_TWR_REAL_Vistas_M1", "02_inta_int_twr_real_vistas_m1.png", False),
    ("CAM_INT_A_03_Int_TWR_Simulador_270", "03_inta_int_twr_simulador_270.png", True),
    ("CAM_INT_A_04_Ext_TWR_Simulador_Blackout", "04_inta_ext_twr_simulador_blackout.png", True),
    ("CAM_INT_A_05_Empalme_Puerta_Pasarela_Esc", "05_inta_empalme_puerta_pasarela_escalera.png", False),
    ("CAM_INT_A_06_Ext_Airside_Norte_TWR_REAL", "06_inta_ext_airside_norte_twr_real.png", False),
]

V360_VIEWS: list[tuple[str, str, bool]] = [
    ("CAM_360_01_Ext_N_000", "01_360_ext_n_000.png", False),
    ("CAM_360_02_Ext_NE_045", "02_360_ext_ne_045.png", False),
    ("CAM_360_03_Ext_E_090", "03_360_ext_e_090.png", False),
    ("CAM_360_04_Ext_SE_135", "04_360_ext_se_135.png", False),
    ("CAM_360_05_Ext_S_180", "05_360_ext_s_180.png", False),
    ("CAM_360_06_Ext_SW_225", "06_360_ext_sw_225.png", False),
    ("CAM_360_07_Ext_W_270", "07_360_ext_w_270.png", False),
    ("CAM_360_08_Ext_NW_315", "08_360_ext_nw_315.png", False),
    ("CAM_360_09_Int_Este_AC_Corcho", "09_360_int_este_ac_corcho.png", False),
    ("CAM_360_10_Int_Sur_Evaluadores_Puerta", "10_360_int_sur_evaluadores_puerta.png", False),
    ("CAM_360_11_Int_Techo_Proyectores", "11_360_int_techo_proyectores.png", False),
    ("CAM_360_12_Int_SIM_Sur_Puerta_Blackout", "12_360_int_sim_sur_puerta_blackout.png", True),
]


def _suite_config(suite: str, cli_out_dir: str) -> tuple[list[tuple[str, str, bool]], Path, str, set[int]]:
    if suite == "360":
        out_dir = Path(cli_out_dir).resolve() if cli_out_dir.strip() else (DEFAULT_OUT_DIR / "360_auditoria")
        return V360_VIEWS, out_dir, "360_render_summary.json", {9, 10, 11, 12}
    out_dir = Path(cli_out_dir).resolve() if cli_out_dir.strip() else DEFAULT_OUT_DIR
    return QA_VIEWS, out_dir, "qa_render_summary.json", {2, 3}


def vm_peak_mb() -> float:
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmPeak:"):
                return round(int(line.split()[1]) / 1024.0, 1)
    except Exception:
        pass
    return -1.0


def parse_args(argv: list[str], inside_blender: bool) -> argparse.Namespace:
    args_list = argv[argv.index("--") + 1 :] if (inside_blender and "--" in argv) else argv[1:]
    parser = argparse.ArgumentParser(description="QA nocturno 1-cámara-por-subproceso para INT_A (M2 -> M1).")
    parser.add_argument("--suite", type=str, default="qa", choices=["qa", "360"], help="Conjunto de cámaras: qa (6 vistas) o 360 (12 vistas).")
    parser.add_argument("--worker", action="store_true", help="Ejecución interna dentro de Blender para 1 vista.")
    parser.add_argument("--view", type=int, default=0, help="Índice 1..N (solo --worker).")
    parser.add_argument("--views", type=str, default="", help="Lista de índices 1..N separados por coma (orquestador).")
    parser.add_argument("--blend", type=str, default=str(DEFAULT_BLEND), help="Ruta al .blend INT_A.")
    parser.add_argument("--out-dir", type=str, default="", help="Carpeta de salida (vacío usa default por suite).")
    parser.add_argument("--res-x", type=int, default=960, help="Ancho en píxeles (solo en memoria).")
    parser.add_argument("--res-y", type=int, default=540, help="Alto en píxeles (solo en memoria).")
    parser.add_argument("--samples", type=int, default=24, help="Muestras Cycles (solo en memoria).")
    parser.add_argument("--noise-threshold", type=float, default=0.05, help="Umbral adaptativo.")
    parser.add_argument("--dry-run", action="store_true", help="Solo planificar sin renderizar.")
    parser.add_argument("--texture-limit", type=str, default="AUTO", choices=["AUTO", "OFF", "128", "256", "512", "1024", "2048", "4096", "8192"], help="Límite texture_limit_render solo en memoria (AUTO: CPU interior 1024 / exterior 512; GPU OFF).")
    parser.add_argument("--simplify-subdiv", type=int, default=1, help="Límite simplify_subdivision_render solo en memoria (-1 desactiva).")
    parser.add_argument("--blender-bin", type=str, default="", help="Ruta explícita al ejecutable Blender 3.6.23 LTS.")
    return parser.parse_args(args_list)


def resolve_blender_bin(cli_bin: str) -> str:
    if cli_bin.strip():
        return cli_bin.strip()
    local_bin = Path.home() / ".local" / "bin" / "blender"
    if local_bin.is_file():
        return str(local_bin)
    found = shutil.which("blender")
    if found:
        return found
    raise FileNotFoundError("No se encontró el binario de Blender 3.6.23 LTS.")


def run_worker(args: argparse.Namespace) -> None:
    import bpy  # type: ignore

    sys.path.insert(0, str(SCRIPT_PATH.parent.parent))
    from _common import check_blender_36, configure_cycles_auto, get_bsdf

    ver = check_blender_36()
    views, out_dir, _sum_name, interior_idxs = _suite_config(args.suite, args.out_dir)
    if not (1 <= args.view <= len(views)):
        raise RuntimeError(f"Índice --view={args.view} inválido para suite '{args.suite}' (rango 1..{len(views)}).")

    cname, fname, modo_sim = views[args.view - 1]
    out_dir.mkdir(parents=True, exist_ok=True)
    out_png = out_dir / fname

    scene = bpy.context.scene
    cam_obj = bpy.data.objects.get(cname)
    if cam_obj is None:
        raise RuntimeError(f"Cámara faltante en escena: {cname}")

    backend, active_gpus = configure_cycles_auto(
        scene,
        samples=args.samples,
        noise_threshold=args.noise_threshold,
        res_x=args.res_x,
        res_y=args.res_y,
        res_percent=100,
        use_persistent_data=False,
    )
    denoiser_passes = "RGB_ALBEDO" if backend == "CPU" else "RGB_ALBEDO_NORMAL"
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = denoiser_passes
    scene.render.use_persistent_data = False
    if args.texture_limit == "AUTO":
        if backend == "CPU":
            eff_tex_limit = "1024" if args.view in interior_idxs else "512"
            eff_subdiv = args.simplify_subdiv
            use_simplify = (eff_subdiv >= 0) or (eff_tex_limit != "OFF")
        else:
            eff_tex_limit = "OFF"
            eff_subdiv = -1
            use_simplify = False
    else:
        eff_tex_limit = args.texture_limit
        eff_subdiv = args.simplify_subdiv
        use_simplify = (eff_subdiv >= 0) or (eff_tex_limit != "OFF")

    scene.render.use_simplify = use_simplify
    if use_simplify and eff_subdiv >= 0:
        scene.render.simplify_subdivision_render = eff_subdiv
    scene.cycles.texture_limit_render = eff_tex_limit
    scene.cycles.debug_use_spatial_splits = False
    scene.render.threads_mode = "AUTO"
    scene.render.image_settings.file_format = "PNG"
    scene.render.use_overwrite = True
    scene.render.use_placeholder = False

    # Aplicar modo dual exacto (incluyendo Fill_Cabina_TWR_Interior OFF)
    scene["twr_modo_simulador"] = bool(modo_sim)
    cf = bpy.data.collections.get(COL_SIM_FIXED)
    cr = bpy.data.collections.get(COL_SIM_REAL)
    cs = bpy.data.collections.get(COL_SIM_ACTIVE)
    if cf:
        cf.hide_viewport = False
        cf.hide_render = False
    if cr:
        cr.hide_viewport = bool(modo_sim)
        cr.hide_render = bool(modo_sim)
    if cs:
        cs.hide_viewport = not bool(modo_sim)
        cs.hide_render = not bool(modo_sim)
    led_mat = bpy.data.materials.get("LED_Techo_Cabina_TWR")
    if led_mat:
        bsdf = get_bsdf(led_mat)
        if bsdf and bsdf.inputs.get("Emission Strength"):
            bsdf.inputs["Emission Strength"].default_value = 0.15 if modo_sim else 4.2
    for lname, energy in (
        ("M2_Luz_Techo_Norte", 0.5 if modo_sim else 42.0),
        ("M2_Luz_Techo_Sur", 0.4 if modo_sim else 36.0),
        ("M2_Luz_Consola_O", 1.8 if modo_sim else 6.0),
        ("M2_Luz_Consola_E", 1.8 if modo_sim else 6.0),
    ):
        lo = bpy.data.objects.get(lname)
        if lo and lo.type == "LIGHT":
            lo.data.energy = energy
    lf = bpy.data.objects.get(LEGACY_TWR_FILL_LIGHT)
    if lf and lf.type == "LIGHT":
        lf.data.energy = 0.0
        lf.hide_render = True
        lf.hide_viewport = True

    scene.camera = cam_obj
    scene.render.filepath = str(out_png)

    @bpy.app.handlers.persistent
    def _inta_safeguard(scn: Any, _depsgraph: Any = None) -> None:
        scn.cycles.use_denoising = True
        scn.cycles.denoiser = "OPENIMAGEDENOISE"
        scn.cycles.denoising_input_passes = denoiser_passes
        scn.render.use_persistent_data = False
        scn.render.use_simplify = use_simplify
        if use_simplify and eff_subdiv >= 0:
            scn.render.simplify_subdivision_render = eff_subdiv
        scn.cycles.texture_limit_render = eff_tex_limit

    bpy.app.handlers.render_init.append(_inta_safeguard)
    bpy.app.handlers.render_pre.append(_inta_safeguard)

    mtag = "SIMULADOR" if modo_sim else "REAL"
    print(
        f"[qa_render_m1_m2][{args.suite} worker {args.view}/{len(views)}] Blender {ver[0]}.{ver[1]}.{ver[2]} | "
        f"{backend} ({denoiser_passes}) | {args.res_x}x{args.res_y}@{args.samples} spp (noise={args.noise_threshold}) | "
        f"simplify={use_simplify} subdiv={eff_subdiv} tex_limit={eff_tex_limit} | "
        f"[{mtag}] {cname} -> {out_png.name}"
    )

    tmp_meta = Path(f"/tmp/int_a_{args.suite}_view_{args.view}.json")
    if args.dry_run:
        meta = {
            "suite": args.suite,
            "view": args.view,
            "camera": cname,
            "file": fname,
            "modo_simulador": modo_sim,
            "backend": backend,
            "dry_run": True,
            "seconds": 0.0,
            "size_bytes": 0,
            "vm_peak_mb": vm_peak_mb(),
        }
        tmp_meta.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        print(f"[qa_render_m1_m2][{args.suite} worker {args.view}/{len(views)}] DRY-RUN OK.")
        return

    t0 = time.time()
    try:
        bpy.ops.render.render(write_still=True)
    finally:
        for hlist in (bpy.app.handlers.render_init, bpy.app.handlers.render_pre):
            if _inta_safeguard in hlist:
                hlist.remove(_inta_safeguard)
    dt = round(time.time() - t0, 2)

    if not out_png.is_file() or out_png.stat().st_size == 0:
        raise RuntimeError(f"Render vacío o ausente: {out_png}")

    size_b = out_png.stat().st_size
    peak = vm_peak_mb()
    print(f"[qa_render_m1_m2][{args.suite} worker {args.view}/{len(views)}] OK en {dt:.2f} s ({size_b / 1024:.1f} KB) | VmPeak={peak:.1f} MB")
    meta = {
        "suite": args.suite,
        "view": args.view,
        "camera": cname,
        "file": fname,
        "modo_simulador": modo_sim,
        "backend": backend,
        "gpus": active_gpus,
        "denoiser": "OPENIMAGEDENOISE",
        "denoising_input_passes": denoiser_passes,
        "res_x": args.res_x,
        "res_y": args.res_y,
        "samples": args.samples,
        "noise_threshold": args.noise_threshold,
        "texture_limit_render": eff_tex_limit,
        "simplify_subdivision_render": eff_subdiv,
        "seconds": dt,
        "size_bytes": size_b,
        "vm_peak_mb": peak,
    }
    tmp_meta.write_text(json.dumps(meta, indent=2), encoding="utf-8")


def run_orchestrator(args: argparse.Namespace) -> None:
    blend_path = Path(args.blend).resolve()
    views, out_dir, sum_name, _interior_idxs = _suite_config(args.suite, args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    assert blend_path.is_file(), f"No existe .blend INT_A: {blend_path}"

    blender_bin = resolve_blender_bin(args.blender_bin)
    if args.views.strip():
        indices = [int(tok.strip()) for tok in args.views.split(",") if tok.strip()]
    else:
        indices = list(range(1, len(views) + 1))

    for idx in indices:
        if not (1 <= idx <= len(views)):
            raise ValueError(f"Índice --views fuera de rango para suite '{args.suite}' (1..{len(views)}): {idx}")

    print(f"[qa_render_m1_m2] Orquestador suite='{args.suite}' (1-cámara-por-subproceso) | Blender={blender_bin}")
    print(f"[qa_render_m1_m2] Blend={blend_path} ({blend_path.stat().st_size / (1024 * 1024):.2f} MB)")
    print(
        f"[qa_render_m1_m2] Config={args.res_x}x{args.res_y}@{args.samples} spp "
        f"(noise={args.noise_threshold}, tex_limit={args.texture_limit}, subdiv={args.simplify_subdiv}) | "
        f"Views={indices} | out={out_dir} | dry_run={args.dry_run}"
    )

    if args.dry_run:
        for idx in indices:
            cname, fname, modo_sim = views[idx - 1]
            mtag = "[SIM]" if modo_sim else "[REAL]"
            print(f"  [DRY-RUN {idx}/{len(views)}] {mtag} {cname} -> {out_dir / fname}")
        print("[qa_render_m1_m2] DRY-RUN PASS.")
        return

    t_all = time.time()
    timings: list[dict[str, Any]] = []

    for idx in indices:
        cname, fname, modo_sim = views[idx - 1]
        tmp_meta = Path(f"/tmp/int_a_{args.suite}_view_{idx}.json")
        if tmp_meta.exists():
            tmp_meta.unlink()
        cmd = [
            blender_bin,
            "-b",
            str(blend_path),
            "--python-exit-code",
            "1",
            "--python",
            str(SCRIPT_PATH),
            "--",
            "--suite",
            args.suite,
            "--worker",
            "--view",
            str(idx),
            "--out-dir",
            str(out_dir),
            "--res-x",
            str(args.res_x),
            "--res-y",
            str(args.res_y),
            "--samples",
            str(args.samples),
            "--noise-threshold",
            str(args.noise_threshold),
            "--texture-limit",
            str(args.texture_limit),
            "--simplify-subdiv",
            str(args.simplify_subdiv),
        ]
        print(f"\n[qa_render_m1_m2] Lanzando subproceso {args.suite} vista {idx}/{len(views)}: {fname}...")
        res = subprocess.run(cmd, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"Subproceso falló en vista {idx} ({cname}) con código {res.returncode}")
        if not tmp_meta.is_file():
            raise RuntimeError(f"No se generó metadata de vista {idx}: {tmp_meta}")
        meta = json.loads(tmp_meta.read_text(encoding="utf-8"))
        timings.append(meta)
        print(f"  -> Completado {meta['file']}: {meta['seconds']:.2f} s | {meta['size_bytes'] / 1024:.1f} KB | VmPeak={meta['vm_peak_mb']:.1f} MB")

    sum_path = out_dir / sum_name
    merged_by_view: dict[int, dict[str, Any]] = {}
    if args.views.strip() and sum_path.is_file():
        try:
            prev = json.loads(sum_path.read_text(encoding="utf-8"))
            if (
                prev.get("res_x") == args.res_x
                and prev.get("res_y") == args.res_y
                and prev.get("samples") == args.samples
                and isinstance(prev.get("timings"), list)
            ):
                for entry in prev["timings"]:
                    if isinstance(entry, dict) and "view" in entry:
                        merged_by_view[int(entry["view"])] = entry
        except Exception as exc:
            print(f"[AVISO] No se pudo fusionar resumen previo ({sum_path}): {exc}", file=sys.stderr)

    for entry in timings:
        merged_by_view[int(entry["view"])] = entry

    final_timings = [merged_by_view[k] for k in sorted(merged_by_view)]
    final_files = [t["file"] for t in final_timings]
    total_s = round(sum(float(t.get("seconds", 0.0)) for t in final_timings), 2)
    batch_s = round(time.time() - t_all, 2)
    max_vm = max((float(t.get("vm_peak_mb", -1.0)) for t in final_timings), default=-1.0)
    summary = {
        "module": "INT_A_M1_M2",
        "suite": args.suite,
        "blend_filepath": str(blend_path),
        "out_dir": str(out_dir),
        "res_x": args.res_x,
        "res_y": args.res_y,
        "samples": args.samples,
        "noise_threshold": args.noise_threshold,
        "views_rendered": len(final_files),
        "total_seconds": total_s,
        "last_batch_seconds": batch_s,
        "max_vm_peak_mb": max_vm,
        "rendered_files": final_files,
        "timings": final_timings,
    }
    sum_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[qa_render_m1_m2] RESUMEN ({args.suite}): {sum_path} | Vistas={len(final_files)} | Total={total_s:.2f} s | Lote={batch_s:.2f} s | Max VmPeak={max_vm:.1f} MB")


def main() -> None:
    inside_blender = "bpy" in sys.modules or any(Path(a).name.startswith("blender") for a in sys.argv[:1])
    args = parse_args(sys.argv, inside_blender=inside_blender)
    if args.worker:
        run_worker(args)
    else:
        run_orchestrator(args)


if __name__ == "__main__":
    main()
