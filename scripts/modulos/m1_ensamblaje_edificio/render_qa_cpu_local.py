"""
scripts/modulos/m1_ensamblaje_edificio/render_qa_cpu_local.py

Driver local de renderizado QA por Cycles CPU (modo nocturno autónomo en VM):
invoca UN subproceso fresco de Blender 3.6.23 LTS por cada vista para liberar el 100%
de la RAM entre cámaras y evitar OOM (código 137), sin modificar el `.blend` entregable.

Uso:
    python3 scripts/modulos/m1_ensamblaje_edificio/render_qa_cpu_local.py \
      --views pa_rooms --width 854 --height 480 --samples 18 --noise-threshold 0.06
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent.parent
BLEND_DEFAULT = REPO_ROOT / "escenas" / "trabajo" / "M1_ensamblaje_edificio" / "escena_edificio_completo_m1.blend"
QA_SCRIPT = SCRIPT_DIR / "qa_render_m1.py"
OUT_DIR_DEFAULT = REPO_ROOT / "renders" / "trabajo" / "M1_qa"

VIEW_META: dict[int, tuple[str, str]] = {
    1: ("Cam_M1_QA_01_Corte_Isometrico", "qa_01_corte_isometrico.png"),
    2: ("Cam_M1_QA_02_Seccion_PB_AlaEste", "qa_02_seccion_pb_ala_este.png"),
    3: ("Cam_M1_QA_03_Seccion_PA_Cavidades", "qa_03_seccion_pa_cavidades.png"),
    4: ("Cam_M1_QA_04_Escalera_Curva_INT2_PA", "qa_04_escalera_curva_int2_pa.png"),
    5: ("Cam_M1_QA_05_Escalera_OjoBuey_P2_APP", "qa_05_escalera_ojo_buey_p2_app.png"),
    6: ("Cam_M1_QA_06_Piso2_APP_Bano_Mirador", "qa_06_piso2_app_bano_mirador.png"),
    7: ("Cam_M1_QA_07_Fachada_Sur_Landside", "qa_07_fachada_sur_landside.png"),
    8: ("Cam_M1_QA_08_Fachada_Airside_Oeste", "qa_08_fachada_airside_oeste.png"),
    9: ("Cam_M1_QA_09_Cabina_TWR_Limpia_M2", "qa_09_cabina_twr_limpia_m2.png"),
    10: ("Cam_M1_QA_10_Detalle_Loggia_Vano0_Este", "qa_10_detalle_loggia_vano0_este.png"),
    11: ("Cam_M1_INT_11_Aula_Alfa", "pa_01_aula_alfa.png"),
    12: ("Cam_M1_INT_12_Aula_Bravo", "pa_02_aula_bravo.png"),
    13: ("Cam_M1_INT_13_Aula_Charlie", "pa_03_aula_charlie.png"),
    14: ("Cam_M1_INT_14_Aula_Delta", "pa_04_aula_delta.png"),
    15: ("Cam_M1_INT_15_Aula_Eco_Este", "pa_05_aula_eco_este.png"),
    16: ("Cam_M1_INT_16_Aula_Eco_Oeste", "pa_06_aula_eco_oeste.png"),
    17: ("Cam_M1_INT_17_Pasillo_AB", "pa_07_pasillo_ab.png"),
    18: ("Cam_M1_INT_18_Jefatura", "pa_08_jefatura.png"),
    19: ("Cam_M1_INT_19_Bano_PA", "pa_09_bano_pa.png"),
    20: ("Cam_M1_INT_20_Coordinacion", "pa_10_coordinacion.png"),
    21: ("Cam_M1_INT_21_Zona_Noroeste", "pa_11_zona_noroeste.png"),
    22: ("Cam_M1_INT_22_Deposito_1", "pa_12_deposito_1.png"),
    23: ("Cam_M1_INT_23_Deposito_2", "pa_13_deposito_2.png"),
    24: ("Cam_M1_INT_24_Pasillo_Principal", "pa_14_pasillo_principal_int3b.png"),
    25: ("Cam_M1_INT_25_Galeria_Oeste", "pa_15_galeria_int4.png"),
    26: ("Cam_M1_INT_26_Pasillo_12", "pa_16_pasillo_12_int5a.png"),
    27: ("Cam_M1_INT_27_Pasillo_Banca", "pa_17_pasillo_banca_int5b.png"),
    28: ("Cam_M1_INT_28_Piso2_Sala_APP", "pa_18_piso2_sala_app.png"),
    29: ("Cam_M1_INT_29_Piso2_Bano", "pa_19_piso2_bano.png"),
    30: ("Cam_M1_PB_30_Recepcion", "pb_01_recepcion_principal.png"),
    31: ("Cam_M1_PB_31_DirAcademica", "pb_02_direccion_academica.png"),
    32: ("Cam_M1_PB_32_CoordinacionPB", "pb_03_coordinacion_pb.png"),
    33: ("Cam_M1_PB_33_AulaJuliett", "pb_04_aula_juliett_este.png"),
    34: ("Cam_M1_PB_34_AulaHotel", "pb_05_aula_hotel_sur.png"),
    35: ("Cam_M1_PB_35_TallerKilo", "pb_06_taller_kilo.png"),
    36: ("Cam_M1_PB_36_Auditorio", "pb_07_auditorio.png"),
    37: ("Cam_M1_PB_37_BanosPB", "pb_08_banos_pb.png"),
    38: ("Cam_M1_PB_38_PasilloCentral", "pb_09_pasillo_central_pb.png"),
    39: ("Cam_M1_PB_39_VestibuloPB", "pb_10_vestibulo_pb.png"),
    40: ("Cam_M1_PB_40_AulaFoxtrot", "pb_11_aula_foxtrot.png"),
    41: ("Cam_M1_PB_41_Cafeteria", "pb_12_cafeteria.png"),
    42: ("Cam_M1_PB_42_AulaGolf", "pb_13_aula_golf.png"),
    43: ("Cam_M1_PB_43_JefaturaDespacho", "pb_14_jefatura_despacho.png"),
    44: ("Cam_M1_PB_44_BanoJefatura", "pb_15_bano_jefatura.png"),
    45: ("Cam_M1_PB_45_AulaIndia", "pb_16_aula_india.png"),
    46: ("Cam_M1_PB_46_AulaNovember", "pb_17_aula_november.png"),
    47: ("Cam_M1_PB_47_HallSurAvion", "pb_18_hall_sur_aula_avion.png"),
    48: ("Cam_M1_PB_48_BanoDamas", "pb_19_bano_damas_pb.png"),
    49: ("Cam_M1_PB_49_AulaLima", "pb_20_aula_lima.png"),
    50: ("Cam_M1_PB_50_AulaMikeComp", "pb_21_aula_mike_computacion.png"),
    51: ("Cam_M1_PB_51_CuartoServicio", "pb_22_cuarto_servicio.png"),
    52: ("Cam_M1_PB_52_BanosDuchasNorte", "pb_23_banos_duchas_norte.png"),
    53: ("Cam_M1_PB_53_BanosNWAuditorio", "pb_24_banos_nw_auditorio.png"),
    54: ("Cam_M1_PB_54_HallCafAud", "pb_25_hall_cafeteria_auditorio.png"),
    55: ("Cam_M1_PB_55_CoordOficPriv", "pb_26_coord_oficina_privada.png"),
    56: ("Cam_M1_PB_56_CorredorNorte", "pb_27_corredor_norte_aulas.png"),
    57: ("Cam_M1_PB_57_AreaCMA", "pb_28_area_cma.png"),
}

PRESETS: dict[str, list[int]] = {
    "pa_rooms": list(range(11, 24)),
    "pb_rooms": list(range(30, 58)),
    "pb_new": list(range(40, 58)),
    "facades": [3, 7, 8, 10],
    "core_qa": list(range(1, 11)),
    "all29": list(range(1, 30)),
    "all39": list(range(1, 40)),
    "all57": list(range(1, 58)),
}


def resolve_views(spec: str) -> list[int]:
    out: list[int] = []
    for raw in spec.split(","):
        tok = raw.strip().lower()
        if not tok:
            continue
        if tok in PRESETS:
            for v in PRESETS[tok]:
                if v not in out:
                    out.append(v)
        elif tok == "interiors":
            for v in range(11, 30):
                if v not in out:
                    out.append(v)
        else:
            idx = int(tok)
            if idx not in VIEW_META:
                raise ValueError(f"Vista desconocida: {idx} (válidas 1..57)")
            if idx not in out:
                out.append(idx)
    if not out:
        raise ValueError("No se resolvieron vistas para renderizar.")
    return out


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Renderizado QA local M1 en Cycles CPU (1 vista por subproceso).")
    p.add_argument("--views", default="pa_rooms", help="Lista CSV o preset: pa_rooms, facades, core_qa, all29.")
    p.add_argument("--width", type=int, default=854)
    p.add_argument("--height", type=int, default=480)
    p.add_argument("--samples", type=int, default=18)
    p.add_argument("--noise-threshold", type=float, default=0.06)
    p.add_argument("--skip-existing", action="store_true")
    p.add_argument("--blend", default=str(BLEND_DEFAULT))
    p.add_argument("--out-dir", default=str(OUT_DIR_DEFAULT))
    p.add_argument("--blender-bin", default="blender")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    views = resolve_views(args.views)
    blend_path = Path(args.blend).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    assert blend_path.is_file(), f"No existe blend: {blend_path}"

    summary_path = out_dir / "qa_render_summary.json"
    existing_timings: dict[str, dict[str, Any]] = {}
    if summary_path.is_file():
        try:
            old = json.loads(summary_path.read_text(encoding="utf-8"))
            for item in old.get("timings", []):
                if isinstance(item, dict) and item.get("file"):
                    existing_timings[str(item["file"])] = item
        except Exception:
            existing_timings = {}

    env = os.environ.copy()
    env["IUAC_QA_OUT_DIR"] = str(out_dir)

    print(
        f"[CPU QA] Iniciando {len(views)} vista(s) {views} | "
        f"{args.width}x{args.height} @ {args.samples}s (nt={args.noise_threshold})",
        flush=True,
    )
    t_batch0 = time.monotonic()

    for pos, idx in enumerate(views, start=1):
        cam_name, fname = VIEW_META[idx]
        png_path = out_dir / fname
        if args.skip_existing and png_path.is_file() and png_path.stat().st_size > 0:
            sz = png_path.stat().st_size
            print(f"[CPU QA] ({pos}/{len(views)}) OMITIDA vista {idx:02d} -> {fname} ({sz / 1024:.1f} KB)", flush=True)
            existing_timings[fname] = {
                "camera": cam_name,
                "file": fname,
                "skipped": True,
                "seconds": 0.0,
                "size_bytes": sz,
            }
            continue

        cmd = [
            args.blender_bin,
            "--factory-startup",
            "-b",
            str(blend_path),
            "--python-exit-code",
            "1",
            "--python",
            str(QA_SCRIPT),
            "--",
            "--allow-cpu",
            "--no-summary",
            "--views",
            str(idx),
            "--width",
            str(args.width),
            "--height",
            str(args.height),
            "--samples",
            str(args.samples),
            "--noise-threshold",
            str(args.noise_threshold),
        ]
        print(f"[CPU QA] ({pos}/{len(views)}) Renderizando vista {idx:02d} ({cam_name}) -> {fname} ...", flush=True)
        t0 = time.monotonic()
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, check=False)
        dt = round(time.monotonic() - t0, 2)
        if proc.returncode != 0:
            print(f"[CPU QA] ERROR en vista {idx:02d} ({fname}): exit_code={proc.returncode} tras {dt:.1f}s", flush=True)
            return int(proc.returncode)
        if not png_path.is_file() or png_path.stat().st_size == 0:
            print(f"[CPU QA] ERROR: no se generó PNG válido en {png_path}", flush=True)
            return 2
        sz = png_path.stat().st_size
        print(f"[CPU QA] ({pos}/{len(views)}) OK vista {idx:02d} -> {fname} ({dt:.1f}s, {sz / 1024:.1f} KB)", flush=True)
        existing_timings[fname] = {
            "camera": cam_name,
            "file": fname,
            "skipped": False,
            "seconds": dt,
            "size_bytes": sz,
        }

    timings_list = [existing_timings[k] for k in sorted(existing_timings.keys())]
    summary = {
        "mode": "CPU_LOCAL_SUBPROCESS",
        "module": "M1",
        "backend": "CPU",
        "use_persistent_data": False,
        "blend_filepath": str(blend_path),
        "out_dir": str(out_dir),
        "resolution_x": args.width,
        "resolution_y": args.height,
        "resolution_percentage": 100,
        "samples": args.samples,
        "noise_threshold": args.noise_threshold,
        "camera_count": len(timings_list),
        "total_seconds": round(time.monotonic() - t_batch0, 2),
        "rendered_files": sorted(existing_timings.keys()),
        "timings": timings_list,
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[CPU QA] Lote finalizado en {summary['total_seconds']:.1f}s -> {summary_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
