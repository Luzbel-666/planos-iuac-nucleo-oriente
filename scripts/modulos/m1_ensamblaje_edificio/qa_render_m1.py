"""
scripts/modulos/m1_ensamblaje_edificio/qa_render_m1.py

Script QA Multi-Cámara del Módulo M1 diseñado para ejecutarse en Google Colab (GPU A100)
mediante `colab/render_por_modulo.ipynb` (Celda 5, `MODULO_QA = "M1"`,
`QA_MODO = "SCRIPT_MODULO"`), o vía `colab/colab_qa_multicam.py`.

Reutiliza `configure_cycles_auto()` desde `scripts/modulos/_common.py`, aplica cortes
arquitectónicos temporales en memoria (sin degradar texturas ni modificar el `.blend`)
y guarda las 10 vistas PNG + `qa_render_summary.json` en `renders/trabajo/M1_qa/`.

NOTA: No ejecutar render Cycles en CPU dentro de la VM de Antigravity.

Uso en Colab GPU A100:
    blender -b /content/escena_edificio_completo_m1.blend --python-exit-code 1 \
      --python colab/colab_qa_multicam.py -- --mode SCRIPT_MODULO \
      --script scripts/modulos/m1_ensamblaje_edificio/qa_render_m1.py \
      --out-dir "Planos IUAC/renders/trabajo/M1_qa"
"""
from __future__ import annotations

import argparse
import ctypes
import gc
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import bpy
from bpy.app.handlers import persistent
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import check_blender_36, module_paths  # noqa: E402

try:
    from _common import configure_cycles_auto  # type: ignore  # noqa: E402
except ImportError:
    configure_cycles_auto = None


VIEWS: list[tuple[int, str, str, str]] = [
    (1, "Cam_M1_QA_01_Corte_Isometrico", "qa_01_corte_isometrico.png", "cutaway_building"),
    (2, "Cam_M1_QA_02_Seccion_PB_AlaEste", "qa_02_seccion_pb_ala_este.png", "cutaway_pb"),
    (3, "Cam_M1_QA_03_Seccion_PA_Cavidades", "qa_03_seccion_pa_cavidades.png", "cutaway_pa"),
    (4, "Cam_M1_QA_04_Escalera_Curva_INT2_PA", "qa_04_escalera_curva_int2_pa.png", "none"),
    (5, "Cam_M1_QA_05_Escalera_OjoBuey_P2_APP", "qa_05_escalera_ojo_buey_p2_app.png", "none"),
    (6, "Cam_M1_QA_06_Piso2_APP_Bano_Mirador", "qa_06_piso2_app_bano_mirador.png", "cutaway_p2"),
    (7, "Cam_M1_QA_07_Fachada_Sur_Landside", "qa_07_fachada_sur_landside.png", "none"),
    (8, "Cam_M1_QA_08_Fachada_Airside_Oeste", "qa_08_fachada_airside_oeste.png", "none"),
    (9, "Cam_M1_QA_09_Cabina_TWR_Limpia_M2", "qa_09_cabina_twr_limpia_m2.png", "none"),
    (10, "Cam_M1_QA_10_Detalle_Loggia_Vano0_Este", "qa_10_detalle_loggia_vano0_este.png", "none"),
]

# Vistas interiores efímeras de Planta Alta y zonas cerradas de Piso 2 (índices 11..29;
# no alteran el conteo de 10 cámaras permanentes de V10 ni el modo --views all).
INTERIOR_VIEWS: list[
    tuple[int, str, str, tuple[float, float, float], tuple[float, float, float], float, str | None, bool]
] = [
    (11, "Cam_M1_INT_11_Aula_Alfa", "pa_01_aula_alfa.png", (-14.65, 0.85, 6.05), (-19.50, 0.20, 5.45), 18.0, "PA1", False),
    (12, "Cam_M1_INT_12_Aula_Bravo", "pa_02_aula_bravo.png", (-11.75, 1.60, 6.05), (-6.70, 0.25, 5.45), 18.0, "PA1", False),
    (13, "Cam_M1_INT_13_Aula_Charlie", "pa_03_aula_charlie.png", (3.90, 6.60, 6.05), (-3.40, 6.60, 5.45), 18.0, "PA4", False),
    (14, "Cam_M1_INT_14_Aula_Delta", "pa_04_aula_delta.png", (-5.15, 31.10, 6.15), (-2.55, 27.60, 5.60), 18.0, "PA5B", False),
    (15, "Cam_M1_INT_15_Aula_Eco_Este", "pa_05_aula_eco_este.png", (-12.55, 26.15, 5.95), (-8.35, 29.85, 5.60), 14.5, "PA6", False),
    (16, "Cam_M1_INT_16_Aula_Eco_Oeste", "pa_06_aula_eco_oeste.png", (-19.30, 29.85, 6.00), (-13.22, 26.95, 5.55), 16.0, "PA6", False),
    (17, "Cam_M1_INT_17_Pasillo_AB", "pa_07_pasillo_ab.png", (-12.70, 1.90, 5.92), (-13.45, -1.10, 5.45), 15.5, "PA1", True),
    (18, "Cam_M1_INT_18_Jefatura", "pa_08_jefatura.png", (-25.00, 2.48, 5.90), (-25.60, 0.90, 5.22), 13.5, "PA2", False),
    (19, "Cam_M1_INT_19_Bano_PA", "pa_09_bano_pa.png", (-22.58, 2.46, 5.88), (-22.05, 0.90, 5.25), 15.0, "PA2", True),
    (20, "Cam_M1_INT_20_Coordinacion", "pa_10_coordinacion.png", (-25.10, 4.92, 6.25), (-25.85, 7.55, 5.22), 14.0, "PA3", False),
    (21, "Cam_M1_INT_21_Zona_Noroeste", "pa_11_zona_noroeste.png", (-24.10, 14.80, 6.00), (-26.80, 18.60, 5.20), 16.0, "PA3", False),
    (22, "Cam_M1_INT_22_Deposito_1", "pa_12_deposito_1.png", (-3.55, 19.88, 6.08), (-0.15, 20.42, 5.56), 14.5, "PA5A", True),
    (23, "Cam_M1_INT_23_Deposito_2", "pa_13_deposito_2.png", (-3.52, 22.58, 5.96), (-0.15, 22.18, 5.50), 15.0, "PA5A", True),
    (24, "Cam_M1_INT_24_Pasillo_Principal", "pa_14_pasillo_principal_int3b.png", (-7.20, 3.62, 6.00), (-27.70, 3.62, 5.70), 22.0, "CORR", False),
    (25, "Cam_M1_INT_25_Galeria_Oeste", "pa_15_galeria_int4.png", (-22.75, 5.60, 5.95), (-22.75, 18.80, 5.75), 20.0, "CORR", False),
    (26, "Cam_M1_INT_26_Pasillo_12", "pa_16_pasillo_12_int5a.png", (-4.95, 5.20, 5.95), (-4.95, 23.00, 5.80), 22.0, "CORR", False),
    (27, "Cam_M1_INT_27_Pasillo_Banca", "pa_17_pasillo_banca_int5b.png", (-6.80, 24.50, 6.05), (-19.00, 24.50, 5.80), 22.0, "CORR", False),
    (28, "Cam_M1_INT_28_Piso2_Sala_APP", "pa_18_piso2_sala_app.png", (-0.80, 27.90, 9.65), (-4.20, 32.30, 9.00), 18.0, "P2", False),
    (29, "Cam_M1_INT_29_Piso2_Bano", "pa_19_piso2_bano.png", (-3.95, 26.15, 9.55), (-5.70, 26.65, 8.95), 16.0, "P2", True),
]

# Vistas interiores efímeras de Planta Baja Ala Este (índices 30..57)
PB_INTERIOR_VIEWS: list[
    tuple[int, str, str, tuple[float, float, float], tuple[float, float, float], float, str | None, bool]
] = [
    (30, "Cam_M1_PB_30_Recepcion", "pb_01_recepcion_principal.png", (7.60, 1.40, 1.60), (4.20, 2.40, 1.25), 16.0, "PB", False),
    (31, "Cam_M1_PB_31_DirAcademica", "pb_02_direccion_academica.png", (8.40, 7.20, 1.65), (11.50, 9.80, 1.30), 18.0, "PB", True),
    (32, "Cam_M1_PB_32_CoordinacionPB", "pb_03_coordinacion_pb.png", (11.20, 22.80, 1.70), (14.40, 18.20, 1.15), 18.0, "PB", True),
    (33, "Cam_M1_PB_33_AulaJuliett", "pb_04_aula_juliett_este.png", (24.22, 6.80, 1.75), (28.90, 9.20, 1.35), 18.0, "PB", True),
    (34, "Cam_M1_PB_34_AulaHotel", "pb_05_aula_hotel_sur.png", (15.80, 5.40, 1.75), (18.40, 1.40, 1.30), 18.0, "PB", True),
    (35, "Cam_M1_PB_35_TallerKilo", "pb_06_taller_kilo.png", (21.50, 17.80, 1.75), (25.20, 20.00, 1.25), 18.0, "PB", True),
    (36, "Cam_M1_PB_36_Auditorio", "pb_07_auditorio.png", (11.50, 35.80, 1.95), (1.00, 32.00, 1.20), 20.0, "PB", True),
    (37, "Cam_M1_PB_37_BanosPB", "pb_08_banos_pb.png", (23.60, 10.60, 1.65), (25.40, 13.80, 1.15), 18.0, "PB", True),
    (38, "Cam_M1_PB_38_PasilloCentral", "pb_09_pasillo_central_pb.png", (8.60, 15.80, 1.65), (22.50, 15.80, 1.50), 22.0, "PB", True),
    (39, "Cam_M1_PB_39_VestibuloPB", "pb_10_vestibulo_pb.png", (4.50, 6.80, 1.70), (4.50, 19.00, 1.45), 20.0, "PB", False),
    (40, "Cam_M1_PB_40_AulaFoxtrot", "pb_11_aula_foxtrot.png", (2.85, 12.15, 1.70), (-1.20, 17.80, 1.25), 18.0, "PB", True),
    (41, "Cam_M1_PB_41_Cafeteria", "pb_12_cafeteria.png", (0.60, 21.05, 1.65), (-2.30, 23.30, 1.15), 15.0, "PB", True),
    (42, "Cam_M1_PB_42_AulaGolf", "pb_13_aula_golf.png", (14.85, 11.55, 1.85), (8.50, 13.10, 1.40), 18.0, "PB", True),
    (43, "Cam_M1_PB_43_JefaturaDespacho", "pb_14_jefatura_despacho.png", (10.35, 6.45, 1.85), (10.38, 1.40, 1.25), 18.0, "PB", False),
    (44, "Cam_M1_PB_44_BanoJefatura", "pb_15_bano_jefatura.png", (10.48, 7.45, 1.68), (11.68, 7.95, 1.00), 14.0, "PB", True),
    (45, "Cam_M1_PB_45_AulaIndia", "pb_16_aula_india.png", (12.85, 6.05, 1.78), (13.10, 0.80, 1.20), 16.0, "PB", False),
    (46, "Cam_M1_PB_46_AulaNovember", "pb_17_aula_november.png", (25.85, 5.85, 1.75), (20.60, 2.20, 1.25), 18.0, "PB", True),
    (47, "Cam_M1_PB_47_HallSurAvion", "pb_18_hall_sur_aula_avion.png", (13.65, 10.60, 1.90), (19.60, 6.40, 1.50), 18.0, "PB", True),
    (48, "Cam_M1_PB_48_BanoDamas", "pb_19_bano_damas_pb.png", (21.40, 13.95, 1.65), (20.40, 10.40, 1.15), 16.0, "PB", True),
    (49, "Cam_M1_PB_49_AulaLima", "pb_20_aula_lima.png", (17.10, 18.20, 1.70), (20.10, 24.80, 1.30), 18.0, "PB", True),
    (50, "Cam_M1_PB_50_AulaMikeComp", "pb_21_aula_mike_computacion.png", (25.45, 25.80, 1.70), (21.60, 21.50, 1.20), 18.0, "PB", True),
    (51, "Cam_M1_PB_51_CuartoServicio", "pb_22_cuarto_servicio.png", (24.62, 15.10, 1.62), (25.68, 15.82, 0.98), 14.0, "PB", True),
    (52, "Cam_M1_PB_52_BanosDuchasNorte", "pb_23_banos_duchas_norte.png", (19.60, 28.55, 1.65), (18.30, 33.80, 1.20), 16.0, "PB", True),
    (53, "Cam_M1_PB_53_BanosNWAuditorio", "pb_24_banos_nw_auditorio.png", (0.55, 28.45, 1.75), (-2.30, 25.40, 1.05), 16.0, "PB", True),
    (54, "Cam_M1_PB_54_HallCafAud", "pb_25_hall_cafeteria_auditorio.png", (2.25, 21.10, 1.70), (2.25, 28.60, 1.45), 18.0, "PB", True),
    (55, "Cam_M1_PB_55_CoordOficPriv", "pb_26_coord_oficina_privada.png", (10.15, 21.05, 1.60), (8.45, 22.85, 1.10), 15.0, "PB", True),
    (56, "Cam_M1_PB_56_CorredorNorte", "pb_27_corredor_norte_aulas.png", (16.00, 18.20, 1.65), (16.00, 27.50, 1.45), 20.0, "PB", True),
    (57, "Cam_M1_PB_57_AreaCMA", "pb_28_area_cma.png", (-2.40, 10.75, 1.70), (3.45, 7.20, 1.25), 18.0, "PB", True),
]

PB_ROOM_XY: dict[int, tuple[float, float, float, float]] = {
    30: (-3.5, 9.5, -0.5, 11.0),    # Recepcion + vista Vestibulo Sur
    31: (6.5, 16.5, -0.5, 15.5),    # Direccion Academica + Secretaria
    32: (6.5, 17.5, 15.5, 25.5),    # Coordinacion PB
    33: (20.5, 31.0, 3.0, 14.0),    # Aula Juliett Este
    34: (12.0, 24.0, -0.5, 10.5),   # Aula Hotel Sur
    35: (19.5, 28.5, 16.5, 22.5),   # Taller Kilo (excluye Serv Y<16.5 y Banos)
    36: (-3.5, 16.0, 25.0, 37.8),   # Auditorio
    37: (18.5, 28.0, 9.0, 17.0),    # Banos PB
    38: (4.0, 25.5, 14.0, 17.3),    # Pasillo Central PB (excluye cuartos tras muros)
    39: (-3.5, 7.6, 5.2, 29.5),     # Vestibulo PB (excluye RecP detras de cam y oficinas X>7.6)
    40: (-3.5, 5.5, 10.5, 20.0),    # Aula Foxtrot
    41: (-3.5, 3.5, 19.5, 25.5),    # Cafeteria
    42: (7.5, 16.5, 10.5, 15.5),    # Aula Golf
    43: (7.5, 12.8, -0.5, 9.2),     # Despacho Jefatura / Dir. Academica
    44: (9.5, 12.5, 6.2, 9.8),      # Bano Privado Jefatura
    45: (11.5, 14.5, -0.5, 7.2),    # Aula India
    46: (19.5, 27.0, -0.5, 7.2),    # Aula November
    47: (11.5, 23.5, 5.8, 15.2),    # Hall Sur / Aula Avion
    48: (18.8, 23.0, 9.5, 15.2),    # Bano Damas Central
    49: (16.0, 21.5, 17.0, 26.2),   # Aula Lima
    50: (20.5, 26.5, 20.0, 27.0),   # Aula Mike (Computacion)
    51: (23.5, 26.5, 14.0, 17.2),   # Cuarto de Servicio
    52: (16.5, 21.0, 27.2, 35.6),   # Banos y Duchas Norte
    53: (-3.5, 1.8, 24.0, 29.5),    # Banos Noroeste Auditorio
    54: (-0.5, 8.5, 19.5, 29.8),    # Hall / Pasillo Cafeteria-Auditorio
    55: (7.5, 11.2, 20.0, 24.0),    # Oficina Privada Coordinacion PB
    56: (15.0, 21.5, 16.5, 29.0),   # Corredor Norte Aulas
    57: (-3.5, 4.5, 4.0, 12.0),     # Area CMA
}

PB_STRUCT_PREFIXES: tuple[str, ...] = (
    "Mesh_",
    "Pared",
    "Piso",
    "Muro",
    "Rodapie",
    "Puerta",
    "Luz",
    "Panel",
    "Techo",
    "Recorrido",
)

LOW_RAM_RENDER_ORDER: list[int] = [9, 5, 6, 4, 3, 8, 10, 2, 7, 1]

LOW_RAM_MICRO_PROP_TEMPLATES: set[str] = {
    "Taller_Tpl_multimeter",
    "PA_Tpl_Libros_BK",
    "Coord_Tpl_keyboard_mouse_black",
    "Coord_Tpl_Portalapices_BK",
    "Coord_Tpl_coffee_mug",
    "Taller_Tpl_pcb_board",
    "PA_Tpl_Escoba_Madera",
    "PA_Tpl_Lapicero_BK",
    "PA_Tpl_Cesta_Plastica_BK",
    "PA_Tpl_Escalera_BK",
    "Coord_Tpl_Mueble_Aereo_Norte",
    "Coord_Tpl_trash_bin_office",
    "Coord_Tpl_Cafetera_BK",
    "Coord_Tpl_Microondas_BK",
    "Coord_Tpl_Bandeja_BK",
    "Coord_Tpl_Bandeja_Docs",
    "Coord_Tpl_Folder_BK",
    "PA_Tpl_Carpetas_BK",
    "PA_Tpl_Caja_Almacen_BK",
    "Taller_Tpl_rotary_engine_stand",
    "Taller_Tpl_workbench_station",
    "Taller_Tpl_tool_cart_red",
    "Taller_Tpl_plastic_crate",
    "Taller_Tpl_oscilloscope_rigol",
    "Taller_Tpl_dc_power_supply",
    "Taller_Tpl_first_aid_cabinet",
    "Taller_Tpl_soldering_station",
    "Taller_Tpl_dial_caliper",
    "Taller_Tpl_wrench",
    "Taller_Tpl_toolbox_red",
    "Taller_Tpl_aircraft_model",
    "Taller_Tpl_jet_model",
    "Taller_Tpl_propeller",
    "Taller_Tpl_storage_box",
    "Taller_Tpl_metal_workbench_table",
    "PA_Tpl_Meson_Taller_BK",
    "Template_Printer_Brother",
    "Template_Laptop_14",
    "Coord_Tpl_book_pack",
    "Taller_Tpl_fire_extinguisher",
    "Taller_Tpl_wall_clock",
    "Taller_Tpl_fuel_oil_can",
    "PA_Tpl_BandejaDoc_BK",
    "PA_Tpl_Dispensador_Agua",
    "PA_Tpl_Microondas_Crema_Dep2",
    "PA_Tpl_Laptop_14",
    "PA_Tpl_Outdoor_AC_BK",
    "PA_Tpl_Estante_Madera_BK",
    "Silla_Docente_Aula.001",
    "RecepDir_Tpl_Mesa_Aux_BK",
}


def _read_rss_peak_mb() -> str:
    rss_mb = "?"
    peak_mb = "?"
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("VmRSS:"):
                rss_mb = f"{int(line.split()[1]) / 1024.0:.1f}"
            elif line.startswith("VmPeak:"):
                peak_mb = f"{int(line.split()[1]) / 1024.0:.1f}"
    except Exception:
        pass
    return f"RSS={rss_mb}MB Peak={peak_mb}MB"


def parse_args(argv: list[str]) -> argparse.Namespace:
    args_list = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser(description="Renderizado QA del Módulo M1 (Colab GPU A100).")
    parser.add_argument(
        "--views",
        default="all",
        help="Lista de índices 1-10 separados por coma (ej: 1,4,9) o 'all'.",
    )
    parser.add_argument("--samples", type=int, default=64, help="Muestras máximas Cycles (default: 64).")
    parser.add_argument("--noise-threshold", type=float, default=0.03, help="Adaptive sampling threshold (default: 0.03).")
    parser.add_argument("--width", type=int, default=1920, help="Ancho PNG en píxeles (default: 1920).")
    parser.add_argument("--height", type=int, default=1080, help="Alto PNG en píxeles (default: 1080).")
    parser.add_argument("--res-percent", type=int, default=100, help="Porcentaje resolución (default: 100).")
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        default=os.environ.get("QA_SKIP_EXISTING", "").strip().lower() in ("1", "true", "yes"),
    )
    parser.add_argument(
        "--allow-cpu",
        action="store_true",
        help="Permite fallback CPU explícito (deshabilitado por defecto para proteger la VM).",
    )
    parser.add_argument(
        "--no-summary",
        action="store_true",
        help="Omite sobreescribir qa_render_summary.json (útil al invocar 1 vista por subproceso).",
    )
    return parser.parse_args(args_list)


def is_low_ram_gpu(gpus: list[str]) -> tuple[bool, str]:
    """Detecta GPUs tipo T4/P4/K80/P100 o runtimes con < 24 GiB de RAM de sistema."""
    mem_total_gib: float | None = None
    try:
        meminfo = Path("/proc/meminfo")
        if meminfo.is_file():
            for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    mem_total_gib = kb / (1024.0 * 1024.0)
                    break
    except Exception:
        mem_total_gib = None

    gpu_match = next((g for g in gpus if re.search(r"\b(T4|P4|K80|P100)\b", g, re.I)), None)
    if gpu_match and mem_total_gib is not None and mem_total_gib < 24.0:
        return True, f"GPU={gpu_match}, RAM={mem_total_gib:.1f} GiB"
    if gpu_match:
        return True, f"GPU={gpu_match}"
    if mem_total_gib is not None and mem_total_gib < 24.0:
        return True, f"RAM={mem_total_gib:.1f} GiB < 24 GiB"
    ram_str = f"{mem_total_gib:.1f} GiB" if mem_total_gib is not None else "unknown RAM"
    return False, f"High-RAM ({ram_str})"


def setup_render(scene: bpy.types.Scene, args: argparse.Namespace) -> tuple[str, list[str], bool, str]:
    if configure_cycles_auto is not None:
        backend, gpus = configure_cycles_auto(
            scene,
            samples=args.samples,
            noise_threshold=args.noise_threshold,
            res_x=args.width,
            res_y=args.height,
            res_percent=args.res_percent,
            use_persistent_data=True,
        )
    else:
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = args.samples
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = args.noise_threshold
        scene.cycles.use_denoising = True
        scene.render.resolution_x = args.width
        scene.render.resolution_y = args.height
        scene.render.resolution_percentage = args.res_percent
        scene.render.use_persistent_data = True
        backend, gpus = "CPU", []

    if backend == "CPU" and not args.allow_cpu and os.environ.get("IUAC_COLAB_GPU") != "1":
        raise RuntimeError(
            "Render Cycles CPU bloqueado en la VM de Antigravity. "
            "Ejecuta Celda 5 en Google Colab (GPU A100) con MODULO_QA='M1' y QA_MODO='SCRIPT_MODULO'."
        )

    low_ram, reason = is_low_ram_gpu(gpus)
    if low_ram or backend == "CPU":
        scene.render.use_persistent_data = False
        if hasattr(scene.cycles, "use_auto_tile"):
            scene.cycles.use_auto_tile = True
        if hasattr(scene.cycles, "tile_size"):
            scene.cycles.tile_size = 512

    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO" if backend == "CPU" else "RGB_ALBEDO_NORMAL"

    if backend == "CPU":
        scene.render.threads_mode = "AUTO"
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 3
        scene.cycles.glossy_bounces = 3
        scene.cycles.transmission_bounces = 6
        scene.cycles.transparent_max_bounces = 6
    else:
        scene.cycles.max_bounces = 8
        scene.cycles.diffuse_bounces = 4
        scene.cycles.glossy_bounces = 4
        scene.cycles.transmission_bounces = 8
        scene.cycles.transparent_max_bounces = 8

    print(
        f"[M1 QA] Modo backend={backend}, T4/Low-RAM={low_ram} ({reason}) -> "
        f"denoiser={scene.cycles.denoiser}({scene.cycles.denoising_input_passes}), "
        f"use_persistent_data={scene.render.use_persistent_data} | {_read_rss_peak_mb()}",
        flush=True,
    )

    scene.cycles.sample_clamp_direct = 15.0
    scene.cycles.sample_clamp_indirect = 10.0

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Filmic"
    return backend, gpus, low_ram, reason


def _is_micro_prop(obj: bpy.types.Object) -> bool:
    if obj.name == "gelagua" or obj.name.endswith("_Poceta_flush control"):
        return True
    if obj.instance_type == "COLLECTION" and obj.instance_collection is not None:
        cname = obj.instance_collection.name
        return cname in LOW_RAM_MICRO_PROP_TEMPLATES or cname.startswith("Serv_Tpl_")
    return False


def _fast_world_bbox(obj: bpy.types.Object) -> tuple[float, float, float, float, float, float]:
    if obj.type == "MESH" and obj.bound_box:
        pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        return (
            min(p.x for p in pts),
            max(p.x for p in pts),
            min(p.y for p in pts),
            max(p.y for p in pts),
            min(p.z for p in pts),
            max(p.z for p in pts),
        )
    p = obj.matrix_world.translation
    return (p.x - 0.5, p.x + 0.5, p.y - 0.5, p.y + 0.5, p.z - 0.5, p.z + 0.5)


def _create_temp_camera(
    name: str,
    loc: tuple[float, float, float],
    target: tuple[float, float, float],
    lens_mm: float,
) -> bpy.types.Object:
    cam_data = bpy.data.cameras.new(name=name)
    cam_data.lens = float(lens_mm)
    cam_data.clip_start = 0.08
    cam_data.clip_end = 500.0
    cam_obj = bpy.data.objects.new(name=name, object_data=cam_data)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(cam_obj)
    return cam_obj


def _hide_objects_for_mode(
    mode: str,
    idx: int = 0,
    low_ram: bool = False,
    interior_meta: tuple[str | None, bool] | None = None,
) -> dict[str, bool]:
    """Oculta temporalmente techos/losas de corte y colecciones ocluidas y retorna su estado previo."""
    prev_state: dict[str, bool] = {}

    def hide(obj: bpy.types.Object) -> None:
        if obj.name not in prev_state:
            prev_state[obj.name] = bool(obj.hide_render)
        obj.hide_render = True

    def hide_col(cname: str) -> None:
        col = bpy.data.collections.get(cname)
        if col is not None:
            for o in list(col.all_objects):
                hide(o)

    def hide_micro_props_in_col(cname: str) -> None:
        col = bpy.data.collections.get(cname)
        if col is not None:
            for o in list(col.all_objects):
                if _is_micro_prop(o):
                    hide(o)

    all_objects_snap = list(bpy.data.objects)
    pb_ceilings = {f"Mesh_{i}" for i in (1008, 1016, 1027, 1036, 1045, 1080, 1089, 1102, 1113, 1122, 1162, 1164)}

    roof_prefixes = (
        "PB_Losa_Cubierta_",
        "PB_Azotea_",
        "Azotea_",
        "Nave_Central_",
        "Techo_cl_",
        "RecP_Plafon",
        "Int3A_Vestibulo_Techo",
        "Int3B_Pasillo_Techo",
        "Int3B_Remate_Techo",
        "Int5A_Pasillo12_Techo_",
        "Int5B_Banca_Techo",
        "Int2_Torre_Techo_Atrio",
        "Int6_Esc_Techo",
        "Int7_PasilloP2_Cielo_",
        "Int7_APP_Losa_Sup",
        "Int7_APP_Cielo_",
        "M1_P2_Bano_Techo",
        "PA_Area_Descanso_2_Cubierta",
        "PA_Descanso1_Cubierta",
        "PA_Galeria_Oeste_Cubierta",
        "BAER_Marquesina_",
        "BAER_Portico_Techo_",
    )

    if mode == "cutaway_building":
        keep_building_slabs = {
            "Nave_Central_Cubierta_Nervada_Losa",
            "PB_Azotea_Guardia_Central_Alta",
            "PB_Azotea_Guardia_Frontal_Sur",
            "PB_Azotea_Guardia_Lateral_Oeste",
            "PB_Azotea_Airside_SW_E",
            "PB_Azotea_Airside_SW_W",
        }
        for o in all_objects_snap:
            if o.name not in keep_building_slabs and (o.name in pb_ceilings or o.name.startswith(roof_prefixes)):
                hide(o)
            elif o.type == "MESH" and o.parent and o.parent.name == "02_Techos_LED":
                hide(o)
        for n in ("IUAC_Loggia_Plafon", "IUAC_Pasaje_Plafon_Fondo", "Piso3_Pasarela_Losa", "Piso3_Terraza_Sur"):
            ob = bpy.data.objects.get(n)
            if ob is not None:
                hide(ob)

    elif mode == "cutaway_pb":
        for cname in ("M1_PA_Planta_Alta_Integrada", "M1_Piso2_APP_Integrado"):
            if cname in bpy.data.collections:
                for o in list(bpy.data.collections[cname].objects):
                    hide(o)
        if "M1_Empalmes_y_Huecos" in bpy.data.collections:
            for o in list(bpy.data.collections["M1_Empalmes_y_Huecos"].objects):
                if o.name.startswith("M1_Empalme_"):
                    bb = _fast_world_bbox(o)
                    if bb is not None and bb[4] > 3.5:
                        hide(o)
        for o in all_objects_snap:
            if o.name in pb_ceilings or o.name.startswith(roof_prefixes):
                hide(o)
            elif o.name.startswith(
                (
                    "PA_",
                    "Piso2_",
                    "Piso3_",
                    "TWR_",
                    "Torre_",
                    "IUAC_Frente_Pretil_",
                    "IUAC_Frente_Friso_",
                    "IUAC_Friso_Entrecalle_",
                    "IUAC_Pretil_Coping",
                    "IUAC_Pretil_Zocalo_Rojo",
                    "IUAC_Pasaje_Tuberias_Techo",
                    "IUAC_Bajante_Pluvial_Azul",
                    "IUAC_Loggia_Plafon",
                    "IUAC_Pasaje_Plafon_Fondo",
                    "IUAC_Barandal_Azotea",
                    "Int1_",
                    "Int2_",
                    "Int3",
                    "Int4_",
                    "Int5",
                    "Int6_",
                    "Int7_",
                    "Airside_Friso_",
                    "Airside_Barandal_",
                    "Airside_Entrecalle",
                )
            ):
                hide(o)
            elif o.type == "MESH" and o.parent and o.parent.name == "02_Techos_LED":
                hide(o)

    elif mode == "cutaway_pa":
        if "M1_Piso2_APP_Integrado" in bpy.data.collections:
            for o in list(bpy.data.collections["M1_Piso2_APP_Integrado"].objects):
                hide(o)
        pa_shell_caps = (
            "PA_Central_Superior",
            "PA_Central_Entrecalle_735",
            "PA_Central_Entrecalle_825",
            "PA_Central_Entrecalle_O_735",
            "PA_Central_Entrecalle_O_825",
            "PA_Central_Transicion_Losa",
            "PA_Bloque_Retranqueado_Oeste",
            "PA_Bloque_Oeste_Entrecalle",
            "PA_Bloque_Curvo_Oeste",
            "PA_Bloque_GNB_Norte",
            "PA_Bloque_GNB_NW_Ventanas",
            "PA_Airside_Aula_Eco",
            "PA_Este_Aula_Charlie_Cuerpo",
            "PA_Charlie_Entrecalle_E_7.05",
            "PA_Charlie_Entrecalle_E_8.05",
            "PA_Espina_Central",
            "PA_Espina_Este_Norte_Charlie",
            "Piso2_Base_Bloque",
            "Torre_Antigua_Nucleo_Int",
            "Torre_Antigua_Nucleo_Corb_N",
            "Torre_Antigua_Este_Corb_N",
        )
        for n in pa_shell_caps:
            ob = bpy.data.objects.get(n)
            if ob is not None:
                hide(ob)
        pa_roof_prefixes = (
            "Techo_cl_",
            "Int3A_Vestibulo_Techo",
            "Int3B_Pasillo_Techo",
            "Int3B_Remate_Techo",
            "Int4_Galeria_Techo",
            "Int4_GNB_Corr_Techo",
            "M1_Int4_Vestibulo_Techo",
            "M1_Int4_Vestibulo_Cubierta",
            "M1_Int4_Vestibulo_Fascia",
            "M1_Int4_Vestibulo_LED",
            "M1_Int3B_AccesoAB_Throat_Techo",
            "PA_Oeste_Esquina_Vent_",
            "PA_Ventana_Jefatura_",
            "Int5A_Pasillo12_Techo_",
            "Int5B_Banca_Techo",
            "Int2_Torre_Techo_Atrio",
            "PA_Area_Descanso_2_Cubierta",
            "PA_Descanso1_Cubierta",
            "PA_Galeria_Oeste_Cubierta",
            "Nave_Central_Viga_Inv_",
            "Nave_Central_Tragaluces_",
            "Nave_Central_HVAC_",
            "Nave_Central_Murete_",
            "Nave_Central_Gabinete_",
            "Piso3_",
            "TWR_",
            "Int6_",
            "Int7_",
        )
        for o in all_objects_snap:
            if o.name.startswith(pa_roof_prefixes):
                hide(o)
        if "M1_PA_Planta_Alta_Integrada" in bpy.data.collections:
            for o in list(bpy.data.collections["M1_PA_Planta_Alta_Integrada"].objects):
                if o.type == "MESH" and (o.name.startswith(("Techo_", "Panel_L_")) or o.get("m1_role") == "ceiling"):
                    hide(o)

    elif mode == "cutaway_p2":
        for o in all_objects_snap:
            if o.name.startswith(
                (
                    "Piso3_",
                    "TWR_",
                    "Torre_Antigua_Nucleo_Corb_N",
                    "Torre_Antigua_Este_Corb_N",
                    "Torre_Este_",
                    "Int7_APP_Losa_Sup",
                    "Int7_APP_Cielo_",
                    "Int7_APP_Conduits_",
                    "Int7_APP_LED_",
                    "Int7_APP_Plafones_Caidos",
                    "Int7_PasilloP2_Cielo_",
                    "Int7_PasilloP2_Tubo_",
                    "Int7_PasilloP2_MuroE",
                    "Int7_PasilloP2_MuroN",
                    "Int7_PasilloP2_MuroO",
                    "Int7_APP_Dintel_O_Sup",
                    "Int7_APP_Dintel_Mirador_Sup",
                    "Int7_APP_Blanco_",
                    "Int7_APP_Corcho_E",
                    "Int7_APP_Corcho_S",
                    "Int7_APP_Corcho_S_E",
                    "Int7_APP_Pilastra_Sup",
                    "Int6_Esc_Techo",
                    "Int6_Esc_Muro_",
                    "Int6_LED_",
                    "Int6_Lampara_",
                    "M1_P2_Bano_Techo",
                    "M1_P2_Bano_LED_",
                    "M1_P2_Bano_MuroSup_",
                    "M1_P2_Bano_Zocalo_S",
                    "PA_Airside_Eco_Vent",
                    "PA_Descanso2_Vent_",
                )
            ):
                hide(o)
        for n in ("Torre_Antigua_Nucleo_Int", "Torre_Antigua_Este_OjosBuey_Muro", "PA_Airside_Aula_Eco"):
            ob = bpy.data.objects.get(n)
            if ob is not None:
                hide(ob)

    if mode in ("cutaway_pb", "cutaway_pa", "cutaway_p2"):
        hide_col("06b_Ext_Vehiculos_Estacionamiento")

    # Oclusión física por cámara SOLO en modo T4/Low-RAM (nunca modifica el .blend)
    if low_ram:
        if idx >= 11 and interior_meta is not None:
            keep_pa_wing, hide_ext_env = interior_meta
            if keep_pa_wing == "PB":
                for cname in (
                    "M1_PA_Planta_Alta_Integrada",
                    "M1_Piso2_APP_Integrado",
                    "06b_Ext_Vehiculos_Estacionamiento",
                    "02_Ext_Torre_Vidrio_y_TWR",
                    "03_Ext_Cuerpo_Central_BAER",
                    "04_Ext_Ala_Izquierda_Guardia",
                    "05_Ext_Fachada_Airside",
                ):
                    hide_col(cname)
                if hide_ext_env:
                    hide_col("06_Ext_Vialidad_y_Entorno")
                else:
                    ent_col = bpy.data.collections.get("06_Ext_Vialidad_y_Entorno")
                    if ent_col is not None:
                        for o in list(ent_col.all_objects):
                            bb = _fast_world_bbox(o)
                            if bb[1] < -12.0 or bb[0] > 24.0 or bb[3] < -20.0 or bb[2] > 14.0:
                                hide(o)
                int_col = bpy.data.collections.get("07b_Int_Recorrido_Aeropuerto")
                if int_col is not None:
                    for o in list(int_col.all_objects):
                        if _fast_world_bbox(o)[4] >= 4.0:
                            hide(o)
                if idx in PB_ROOM_XY:
                    x0, x1, y0, y1 = PB_ROOM_XY[idx]
                    pb_col = bpy.data.collections.get("M1_PB_Ala_Este_Integrada")
                    if pb_col is not None:
                        for o in list(pb_col.all_objects):
                            if o.name.startswith(PB_STRUCT_PREFIXES):
                                continue
                            if idx == 38:
                                if o.name.startswith(("Taller_", "Coord_")):
                                    hide(o)
                                    continue
                                if (
                                    o.instance_type == "COLLECTION"
                                    and o.instance_collection is not None
                                    and o.instance_collection.name.startswith(("Taller_Tpl_", "Coord_Tpl_"))
                                ):
                                    hide(o)
                                    continue
                            bb = _fast_world_bbox(o)
                            if bb[1] < x0 or bb[0] > x1 or bb[3] < y0 or bb[2] > y1:
                                hide(o)
            else:
                hide_col("M1_PB_Ala_Este_Integrada")
                hide_col("06b_Ext_Vehiculos_Estacionamiento")
                if keep_pa_wing == "P2":
                    hide_col("M1_PA_Planta_Alta_Integrada")
                elif keep_pa_wing == "CORR":
                    hide_col("M1_Piso2_APP_Integrado")
                    hide_micro_props_in_col("M1_PA_Planta_Alta_Integrada")
                elif keep_pa_wing is not None:
                    hide_col("M1_Piso2_APP_Integrado")
                    pa_col = bpy.data.collections.get("M1_PA_Planta_Alta_Integrada")
                    if pa_col is not None:
                        for o in list(pa_col.all_objects):
                            if o.get("m1_wing") != keep_pa_wing:
                                hide(o)
                if hide_ext_env:
                    hide_col("06_Ext_Vialidad_y_Entorno")
        elif idx in (5, 6, 9):
            hide_col("M1_PB_Ala_Este_Integrada")
            hide_col("M1_PA_Planta_Alta_Integrada")
            hide_col("06b_Ext_Vehiculos_Estacionamiento")
        elif idx == 4:
            hide_col("M1_PB_Ala_Este_Integrada")
            hide_col("06b_Ext_Vehiculos_Estacionamiento")
            hide_micro_props_in_col("M1_PA_Planta_Alta_Integrada")
        elif idx == 3:
            hide_col("M1_PB_Ala_Este_Integrada")
            hide_col("M1_Piso2_APP_Integrado")
            hide_col("06b_Ext_Vehiculos_Estacionamiento")
            hide_micro_props_in_col("M1_PA_Planta_Alta_Integrada")
        elif idx == 8:
            hide_col("M1_PB_Ala_Este_Integrada")
            hide_col("06b_Ext_Vehiculos_Estacionamiento")
            pa_col = bpy.data.collections.get("M1_PA_Planta_Alta_Integrada")
            if pa_col is not None:
                for o in list(pa_col.all_objects):
                    if o.matrix_world.translation.y < 25.0 or _is_micro_prop(o):
                        hide(o)
        elif idx == 10:
            for cname in (
                "M1_PA_Planta_Alta_Integrada",
                "M1_Piso2_APP_Integrado",
                "06b_Ext_Vehiculos_Estacionamiento",
                "03_Ext_Cuerpo_Central_BAER",
                "04_Ext_Ala_Izquierda_Guardia",
                "05_Ext_Fachada_Airside",
            ):
                hide_col(cname)
            pb_col = bpy.data.collections.get("M1_PB_Ala_Este_Integrada")
            if pb_col is not None:
                for o in list(pb_col.all_objects):
                    bb = _fast_world_bbox(o)
                    if bb[0] >= 13.0 or bb[2] >= 6.5 or _is_micro_prop(o):
                        hide(o)
            int_col = bpy.data.collections.get("07b_Int_Recorrido_Aeropuerto")
            if int_col is not None:
                for o in list(int_col.all_objects):
                    if _fast_world_bbox(o)[2] >= 6.0:
                        hide(o)
            ent_col = bpy.data.collections.get("06_Ext_Vialidad_y_Entorno")
            if ent_col is not None:
                for o in list(ent_col.all_objects):
                    bb = _fast_world_bbox(o)
                    if bb[2] >= 15.0 or bb[1] <= -15.0 or bb[3] <= -12.0:
                        hide(o)
            for o in all_objects_snap:
                if o.instance_type == "COLLECTION" and o.instance_collection is not None and o.instance_collection.name == "_Tpl_outdoor_ac_unit":
                    hide(o)
        elif idx == 7:
            hide_col("05_Ext_Fachada_Airside")
            hide_col("M1_Piso2_APP_Integrado")
            pb_col = bpy.data.collections.get("M1_PB_Ala_Este_Integrada")
            if pb_col is not None:
                for o in list(pb_col.all_objects):
                    bb = _fast_world_bbox(o)
                    if bb[2] >= 6.5 or bb[0] >= 13.0 or _is_micro_prop(o):
                        hide(o)
            pa_col = bpy.data.collections.get("M1_PA_Planta_Alta_Integrada")
            if pa_col is not None:
                for o in list(pa_col.all_objects):
                    bb = _fast_world_bbox(o)
                    if o.get("m1_wing") not in ("PA1", "PA2") or bb[2] >= 4.5 or bb[5] <= 5.2 or _is_micro_prop(o):
                        hide(o)
            int_col = bpy.data.collections.get("07b_Int_Recorrido_Aeropuerto")
            if int_col is not None:
                for o in list(int_col.all_objects):
                    if _fast_world_bbox(o)[2] >= 6.5:
                        hide(o)
            ent_col = bpy.data.collections.get("06_Ext_Vialidad_y_Entorno")
            if ent_col is not None:
                for o in list(ent_col.all_objects):
                    bb = _fast_world_bbox(o)
                    if bb[2] >= 35.0 or bb[3] <= -32.0:
                        hide(o)
            for o in all_objects_snap:
                if o.instance_type == "COLLECTION" and o.instance_collection is not None and o.instance_collection.name == "_Tpl_outdoor_ac_unit":
                    hide(o)
        elif idx == 2:
            for cname in (
                "02_Ext_Torre_Vidrio_y_TWR",
                "03_Ext_Cuerpo_Central_BAER",
                "04_Ext_Ala_Izquierda_Guardia",
                "05_Ext_Fachada_Airside",
                "06b_Ext_Vehiculos_Estacionamiento",
                "07b_Int_Recorrido_Aeropuerto",
                "M1_PA_Planta_Alta_Integrada",
                "M1_Piso2_APP_Integrado",
            ):
                hide_col(cname)
            pb_subpixel_tpls_02 = {
                "RecepDir_Tpl_Butaca_BK",
                "Coord_Tpl_monitor_dell_24",
                "Silla_Docente_Aula",
            }
            pb_subpixel_meshes_02 = {"DirAcad_Cuadro_Mapa_Venezuela_Mesh", "Plane.11183", "Mesh_2943"}
            pb_col = bpy.data.collections.get("M1_PB_Ala_Este_Integrada")
            if pb_col is not None:
                for o in list(pb_col.all_objects):
                    if _is_micro_prop(o):
                        hide(o)
                    elif (
                        o.instance_type == "COLLECTION"
                        and o.instance_collection is not None
                        and o.instance_collection.name in pb_subpixel_tpls_02
                    ):
                        hide(o)
                    elif o.name.startswith("RecP_Aplique_Pared_") or o.name in pb_subpixel_meshes_02:
                        hide(o)
            ent_col = bpy.data.collections.get("06_Ext_Vialidad_y_Entorno")
            if ent_col is not None:
                for o in list(ent_col.all_objects):
                    bb = _fast_world_bbox(o)
                    if bb[1] <= -14.0 or bb[2] >= 42.0 or bb[3] <= -25.0:
                        hide(o)
        elif idx == 1:
            hide_col("M1_PA_Planta_Alta_Integrada")
            hide_col("05_Ext_Fachada_Airside")
            hide_col("06b_Ext_Vehiculos_Estacionamiento")
            int_col = bpy.data.collections.get("07b_Int_Recorrido_Aeropuerto")
            if int_col is not None:
                for o in list(int_col.all_objects):
                    if o.name.startswith(("Int2", "Int3", "Int4", "Int5")):
                        hide(o)
            pb_subpixel_tpls = {
                "RecepDir_Tpl_Butaca_BK",
                "Coord_Tpl_monitor_dell_24",
                "Silla_Docente_Aula",
                "Coord_Tpl_Credenza_Estante",
                "Coord_Tpl_chair_exec",
                "Taller_Tpl_pliers",
                "Taller_Tpl_aviation_stool",
            }
            pb_subpixel_meshes = {
                "DirAcad_Cuadro_Mapa_Venezuela_Mesh",
                "Plane.11183",
                "Mesh_2943",
                "RecP_Maceta_Tierra",
            }
            pb_col = bpy.data.collections.get("M1_PB_Ala_Este_Integrada")
            if pb_col is not None:
                for o in list(pb_col.all_objects):
                    if _is_micro_prop(o):
                        hide(o)
                    elif (
                        o.instance_type == "COLLECTION"
                        and o.instance_collection is not None
                        and o.instance_collection.name in pb_subpixel_tpls
                    ):
                        hide(o)
                    elif o.name.startswith(("RecP_Aplique_Pared_", "Senal_")) or o.name in pb_subpixel_meshes:
                        hide(o)
            ent_distant_tpls = {
                "_Tpl_calathea_red",
                "_Tpl_ph_grass_bermuda",
                "_Tpl_waiting_bench_azul",
                "_Tpl_ph_street_lamp",
                "_Tpl_outdoor_ac_unit",
            }
            ent_col = bpy.data.collections.get("06_Ext_Vialidad_y_Entorno")
            if ent_col is not None:
                for o in list(ent_col.all_objects):
                    bb = _fast_world_bbox(o)
                    if bb[1] <= -45.0 or bb[2] >= 55.0 or bb[3] <= -38.0:
                        hide(o)
                    elif (
                        o.instance_type == "COLLECTION"
                        and o.instance_collection is not None
                        and o.instance_collection.name in ent_distant_tpls
                    ):
                        hide(o)
            for o in all_objects_snap:
                if (
                    o.instance_type == "COLLECTION"
                    and o.instance_collection is not None
                    and o.instance_collection.name == "_Tpl_outdoor_ac_unit"
                ):
                    hide(o)

    return prev_state


def _restore_hide_state(prev_state: dict[str, bool]) -> None:
    for name, orig in list(prev_state.items()):
        ob = bpy.data.objects.get(name)
        if ob is not None:
            ob.hide_render = orig


def _free_cpu_image_buffers() -> None:
    """Libera cachés ImBuf decodificados en RAM sin alterar packed_file."""
    for img in list(bpy.data.images):
        if hasattr(img, "buffers_free"):
            try:
                img.buffers_free()
            except Exception:
                pass


def _trim_glibc_heap() -> None:
    """Devuelve páginas libres del heap glibc al sistema operativo tras liberar cachés."""
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass


def main() -> int:
    ver = check_blender_36()
    print(f"[M1 QA] Blender: {ver} | {_read_rss_peak_mb()}", flush=True)
    args = parse_args(sys.argv)
    paths = module_paths("M1", ensure_dirs=False)

    env_out = os.environ.get("IUAC_QA_OUT_DIR", "").strip()
    renders_dir = Path(env_out) if env_out else paths["renders_qa_dir"]
    renders_dir.mkdir(parents=True, exist_ok=True)

    # Reuse already-loaded .blend when executed via Colab SCRIPT_MODULO
    if not bpy.data.filepath:
        env_blend = os.environ.get("IUAC_LOCAL_BLEND", "").strip()
        blend_in = Path(env_blend) if env_blend else paths["blend_out"]
        assert blend_in.is_file(), f"No existe escena ensamblada: {blend_in}"
        bpy.ops.wm.open_mainfile(filepath=str(blend_in))

    req_data: dict[str, Any] = {}
    req_json_path = renders_dir / "render_request.json"
    if req_json_path.is_file():
        try:
            loaded_req = json.loads(req_json_path.read_text(encoding="utf-8"))
            if isinstance(loaded_req, dict):
                req_data = loaded_req
        except Exception:
            req_data = {}

    views_spec = args.views.strip()
    if views_spec.lower() == "all":
        req_views = str(req_data.get("views", "")).strip()
        if req_views:
            views_spec = req_views

    skip_existing = bool(args.skip_existing)
    if not skip_existing and bool(req_data.get("skip_existing", False)):
        skip_existing = True

    argv_tail = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    req_preset = str(req_data.get("res_preset", "")).lower()
    if "--width" not in argv_tail and "--height" not in argv_tail:
        if "720" in req_preset:
            args.width, args.height = 1280, 720
        elif "1080" in req_preset:
            args.width, args.height = 1920, 1080
    if "--res-percent" not in argv_tail and req_data.get("res_percent"):
        args.res_percent = max(1, min(100, int(req_data["res_percent"])))
    if "--samples" not in argv_tail and req_data.get("samples"):
        args.samples = max(1, int(req_data["samples"]))
    if "--noise-threshold" not in argv_tail and req_data.get("noise_threshold"):
        args.noise_threshold = max(0.0001, float(req_data["noise_threshold"]))

    scene = bpy.context.scene
    backend, gpus, low_ram, low_ram_reason = setup_render(scene, args)

    low_ram_handler = None
    if low_ram:
        @persistent
        def _m1_low_ram_handler(sc: Any, depsgraph: Any = None) -> None:
            sc.render.use_persistent_data = False
            if hasattr(sc.cycles, "use_auto_tile"):
                sc.cycles.use_auto_tile = True
            if hasattr(sc.cycles, "tile_size"):
                sc.cycles.tile_size = 512
            sc.cycles.use_denoising = True
            sc.cycles.denoiser = "OPENIMAGEDENOISE"
            sc.cycles.denoising_input_passes = "RGB_ALBEDO" if sc.cycles.device == "CPU" else "RGB_ALBEDO_NORMAL"

        low_ram_handler = _m1_low_ram_handler
        bpy.app.handlers.render_init.append(low_ram_handler)
        bpy.app.handlers.render_pre.append(low_ram_handler)

    orig_camera = scene.camera
    orig_overwrite = scene.render.use_overwrite
    orig_placeholder = scene.render.use_placeholder
    scene.render.use_overwrite = not skip_existing
    scene.render.use_placeholder = False

    view_by_idx: dict[int, tuple[str, Any]] = {v[0]: ("qa", v) for v in VIEWS}
    for iv in INTERIOR_VIEWS:
        view_by_idx[iv[0]] = ("int", iv)
    for pv in PB_INTERIOR_VIEWS:
        view_by_idx[pv[0]] = ("int", pv)

    if views_spec.lower() == "all":
        iter_indices = list(LOW_RAM_RENDER_ORDER) if low_ram else [v[0] for v in VIEWS]
    else:
        iter_indices = []
        for token in views_spec.split(","):
            token = token.strip()
            if not token:
                continue
            if token.lower() == "interiors":
                for iv in INTERIOR_VIEWS:
                    if iv[0] not in iter_indices:
                        iter_indices.append(iv[0])
            elif token.lower() == "pb_rooms":
                for pv in PB_INTERIOR_VIEWS:
                    if pv[0] not in iter_indices:
                        iter_indices.append(pv[0])
            else:
                val = int(token)
                if val in view_by_idx and val not in iter_indices:
                    iter_indices.append(val)

    print(
        f"[M1 QA] Cola views={iter_indices} | skip_existing={skip_existing} | out={renders_dir}",
        flush=True,
    )

    t_all0 = time.monotonic()
    timings: list[dict[str, Any]] = []
    rendered_files: list[str] = []
    total_available = len(view_by_idx)

    try:
        for idx in iter_indices:
            kind, spec = view_by_idx[idx]
            temp_cam: bpy.types.Object | None = None
            interior_meta: tuple[str | None, bool] | None = None
            if kind == "qa":
                _idx, cam_name, filename, mode = spec
                cam = bpy.data.objects.get(cam_name)
                assert cam is not None and cam.type == "CAMERA", f"Cámara faltante: {cam_name}"
            else:
                _idx, cam_name, filename, loc, target, lens_mm, keep_pa_wing, hide_ext_env = spec
                mode = "none"
                interior_meta = (keep_pa_wing, hide_ext_env)
                cam = None

            out_path = renders_dir / filename
            if skip_existing and out_path.is_file() and out_path.stat().st_size > 0:
                print(f"[M1 QA] ({idx:02d}/{total_available}) Omitida (ya existe): {out_path.name}", flush=True)
                rendered_files.append(out_path.name)
                timings.append({"camera": cam_name, "file": out_path.name, "skipped": True, "seconds": 0.0, "size_bytes": out_path.stat().st_size})
                continue

            if kind == "int":
                existing_cam = bpy.data.objects.get(cam_name)
                if existing_cam is not None:
                    bpy.data.objects.remove(existing_cam, do_unlink=True)
                temp_cam = _create_temp_camera(cam_name, loc, target, lens_mm)
                cam = temp_cam
            elif cam is not None and cam.name not in scene.objects:
                scene.collection.objects.link(cam)

            prev = _hide_objects_for_mode(mode, idx=idx, low_ram=low_ram, interior_meta=interior_meta)
            try:
                scene.camera = cam
                scene.render.filepath = str(out_path)
                if low_ram:
                    scene.render.use_persistent_data = False
                scene.cycles.use_denoising = True
                scene.cycles.denoiser = "OPENIMAGEDENOISE"
                scene.cycles.denoising_input_passes = "RGB_ALBEDO" if backend == "CPU" else "RGB_ALBEDO_NORMAL"
                print(
                    f"[M1 QA] ({idx:02d}/{total_available}) INICIO {cam_name} (ocultados={len(prev)}, denoiser={scene.cycles.denoiser}) | {_read_rss_peak_mb()}",
                    flush=True,
                )
                t0 = time.monotonic()
                bpy.ops.render.render(write_still=True)
                dt = round(time.monotonic() - t0, 2)
                sz = out_path.stat().st_size if out_path.is_file() else 0
                print(
                    f"[M1 QA] ({idx:02d}/{total_available}) FIN {cam_name} -> {out_path.name} ({dt:.1f}s, {sz / 1024:.1f} KB) | {_read_rss_peak_mb()}",
                    flush=True,
                )
                rendered_files.append(out_path.name)
                timings.append({"camera": cam_name, "file": out_path.name, "skipped": False, "seconds": dt, "size_bytes": sz})
            finally:
                scene.camera = orig_camera
                if temp_cam is not None:
                    cam_data = temp_cam.data
                    bpy.data.objects.remove(temp_cam, do_unlink=True)
                    if cam_data is not None and cam_data.users == 0:
                        bpy.data.cameras.remove(cam_data, do_unlink=True)
                _restore_hide_state(prev)
                if low_ram:
                    _free_cpu_image_buffers()
                gc.collect()
                if low_ram:
                    _trim_glibc_heap()
    finally:
        if low_ram_handler is not None:
            for hlist in (bpy.app.handlers.render_init, bpy.app.handlers.render_pre):
                if low_ram_handler in hlist:
                    hlist.remove(low_ram_handler)
        scene.camera = orig_camera
        scene.render.use_overwrite = orig_overwrite
        scene.render.use_placeholder = orig_placeholder

    if not args.no_summary:
        summary = {
            "mode": "SCRIPT_MODULO",
            "module": "M1",
            "blender_version": ".".join(map(str, ver)),
            "backend": backend,
            "gpus": gpus,
            "low_ram_mode": low_ram,
            "low_ram_reason": low_ram_reason,
            "use_persistent_data": bool(scene.render.use_persistent_data),
            "blend_filepath": bpy.data.filepath,
            "out_dir": str(renders_dir),
            "resolution_x": scene.render.resolution_x,
            "resolution_y": scene.render.resolution_y,
            "resolution_percentage": scene.render.resolution_percentage,
            "samples": scene.cycles.samples,
            "noise_threshold": scene.cycles.adaptive_threshold,
            "camera_count": len(rendered_files),
            "total_seconds": round(time.monotonic() - t_all0, 2),
            "rendered_files": sorted(rendered_files),
            "timings": timings,
        }
        (renders_dir / "qa_render_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[M1 QA] Resumen guardado en {renders_dir / 'qa_render_summary.json'} | {_read_rss_peak_mb()}", flush=True)
    return 0


if __name__ == "__main__":
    rc = main()
    if rc != 0:
        raise SystemExit(rc)
