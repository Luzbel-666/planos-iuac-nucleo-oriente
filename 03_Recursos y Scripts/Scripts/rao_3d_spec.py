"""
Especificación arquitectónica y de mobiliario 3D (Fuente Única de Verdad)
IUAC Núcleo Oriente — Planta Baja (RAO: Levantamiento Arquitectónico Oficial)

Sistema de coordenadas en metros:
  - X: Oeste (0.00) -> Este (30.00)
  - Y: Sur (0.00, Fachada Principal) -> Norte (31.50, Baños y Duchas)
  - Z: Vertical hacia arriba (0.00 nivel principal; +0.24 m ala sur elevada tras gradas/rampa)

Basado exactamente en:
  - 03_Recursos y Scripts/Scripts/exportar_lamina_rao.py
  - Banco de Fotos/Identidad Visual/00_IDENTIDAD_VISUAL_IUAC.md
  - Banco de Fotos/Propuesta/1..23.png y fotos reales de referencia
"""

from __future__ import annotations
import json
import math
from pathlib import Path
from typing import Any, Dict, List


WALL_H = 3.20          # Altura estándar de los muros interiores y perimetrales
ATRIUM_H = 4.30        # Altura de la nave central/sur con tragaluz sobre el Aula Avión
CEIL_Z = 3.05          # Altura de cielorraso drywall respecto al piso local
ATRIUM_CEIL_Z = 4.15   # Altura de cielorraso/tragaluz en el hall sur
RAISED_Z = 0.24        # Desnivel (+24 cm) del ala sur tras gradas y rampa accesible


def _wall(
    wid: str,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    t: float = 0.15,
    z_base: float = 0.0,
    h: float = WALL_H,
    mat: str = "wall_ivory",
    ext_mat: str | None = None,
    ext_dir: str | None = None,
    openings: List[Dict[str, Any]] | None = None,
    ext1: bool = True,
    ext2: bool = True,
) -> Dict[str, Any]:
    return {
        "id": wid,
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
        "t": t,
        "z_base": z_base,
        "h": h,
        "mat": mat,
        "ext_mat": ext_mat or mat,
        "ext_dir": ext_dir,
        "ext1": ext1,
        "ext2": ext2,
        "openings": openings or [],
    }


def _door(
    s1: float,
    s2: float,
    kind: str = "wood_door",
    z1: float = 0.0,
    z2: float = 2.15,
    hinge: str = "start",
    swing_sign: int = 1,
    open_angle: float = 42.0,
    label: str = "",
    transom_z2: float | None = None,
) -> Dict[str, Any]:
    return {
        "type": "door",
        "kind": kind,  # wood_door, glass_door, double_glass_door, storefront_double_door, closed_door, frosted_door
        "s1": s1,
        "s2": s2,
        "z1": z1,
        "z2": z2,
        "hinge": hinge,
        "swing_sign": swing_sign,
        "open_angle": open_angle,
        "label": label,
        "transom_z2": transom_z2,
    }


def _window(
    s1: float,
    s2: float,
    z1: float = 1.00,
    z2: float = 2.40,
    kind: str = "glass_window",
    mullions: int = 2,
) -> Dict[str, Any]:
    return {
        "type": "window",
        "kind": kind,  # glass_window, pass_through, fuselage_windows, cockpit_window, storefront_glass
        "s1": s1,
        "s2": s2,
        "z1": z1,
        "z2": z2,
        "mullions": mullions,
    }


def build_rao_spec() -> Dict[str, Any]:
    # ------------------------------------------------------------------
    # 1. ZONAS OFICIALES (16 zonas RAO + circulaciones y anexos)
    # ------------------------------------------------------------------
    zones = [
        {
            "id": "1",
            "name": "1. Recepción Principal",
            "dims": "8.75m x 4.50m",
            "area_m2": 39.38,
            "category": "Administración",
            "floor_z": 0.0,
            "bounds": [0.0, 0.0, 8.75, 4.5],
            "center": [4.5, 2.25, 0.0],
            "cam_pos": [7.2, 2.25, 1.70],
            "cam_target": [1.4, 2.45, 1.30],
            "desc": "Mostrador escultural blanco y roble con LED inferior en recepción abierta (8.75 m), logos IUAC/INAC en muro oeste, ventanales con voladizo frontal y pilastras decorativas.",
        },
        {
            "id": "2",
            "name": "2. Aula Foxtrot",
            "dims": "6.50m x 7.50m",
            "area_m2": 48.75,
            "category": "Aulas de Clases",
            "unavailable": True,
            "floor_z": 0.0,
            "bounds": [-3.0, 11.5, 3.5, 19.0],
            "center": [0.25, 15.25, 0.0],
            "cam_pos": [0.25, 12.1, 1.75],
            "cam_target": [0.25, 18.8, 1.30],
            "desc": "Aula de formación ampliada con ventanal corrido al vestíbulo (4.5m), 16 pupitres individuales roble/negro mate, pizarra de vidrio y muro microcemento.",
        },
        {
            "id": "3",
            "name": "3. Cafetería",
            "dims": "4.00m x 4.00m",
            "area_m2": 16.00,
            "category": "Servicios",
            "unavailable": True,
            "floor_z": 0.0,
            "bounds": [-3.0, 20.5, 1.0, 24.5],
            "center": [-1.0, 22.5, 0.0],
            "cam_pos": [0.55, 21.1, 1.65],
            "cam_target": [-2.20, 23.2, 1.25],
            "desc": "Cocina en acero inoxidable ampliada al oeste con campana, fregadero, plancha, barra pasa-platos con 3 taburetes y acceso directo al pasillo ensanchado hacia el Auditorio.",
        },
        {
            "id": "4",
            "name": "4. Coordinación Académica",
            "dims": "7.50m x 6.00m",
            "area_m2": 45.00,
            "category": "Administración",
            "floor_z": 0.0,
            "bounds": [8.0, 17.5, 15.5, 23.5],
            "center": [11.75, 20.5, 0.0],
            "cam_pos": [11.75, 18.60, 1.60],
            "cam_target": [11.75, 23.2, 1.35],
            "desc": "Suite de 4/5 módulos administrativos (Control de Estudio, Evaluación, Control de Horas, Admisión) con pasillo central de espera azul aviación.",
        },
        {
            "id": "5",
            "name": "5. Aula Golf",
            "dims": "7.50m x 3.50m",
            "area_m2": 26.25,
            "category": "Aulas de Clases",
            "floor_z": RAISED_Z,
            "bounds": [8.0, 11.0, 15.5, 14.5],
            "center": [11.75, 12.75, RAISED_Z],
            "cam_pos": [14.7, 12.75, RAISED_Z + 1.60],
            "cam_target": [8.2, 12.75, RAISED_Z + 1.30],
            "desc": "Aula rectangular con 12 pupitres individuales orientados al oeste, muro de pizarra en microcemento con foseado LED y ventanal al hall.",
        },
        {
            "id": "6",
            "name": "6. Secretaría de Jefatura",
            "dims": "4.00m x 4.00m",
            "area_m2": 16.00,
            "category": "Administración",
            "floor_z": RAISED_Z,
            "bounds": [8.0, 7.0, 12.0, 11.0],
            "center": [10.0, 9.0, RAISED_Z],
            "cam_pos": [11.4, 10.3, RAISED_Z + 1.60],
            "cam_target": [9.2, 8.2, RAISED_Z + 1.15],
            "desc": "Antesala administrativa ampliada (4.00m x 4.00m) con escritorio ejecutivo en roble natural, PC, silla visitante, banca de espera, fotografía aeronáutica y planta interior.",
        },
        {
            "id": "7",
            "name": "7. Jefatura",
            "dims": "3.25m / 4.00m x 7.00m",
            "area_m2": 24.25,
            "category": "Administración",
            "floor_z": RAISED_Z,
            "bounds": [8.75, 0.0, 12.0, 7.0],
            "center": [10.38, 3.50, RAISED_Z],
            "cam_pos": [10.38, 6.5, RAISED_Z + 1.65],
            "cam_target": [10.38, 0.5, RAISED_Z + 1.25],
            "desc": "Despacho principal (24.25 m²) alineado a la fachada sur continua (y=0.0m), con escritorio ejecutivo, butacas, librero oeste, banca de espera de 3 puestos, listones de roble, banderas y palma Areca.",
        },
        {
            "id": "8",
            "name": "8. Aula India",
            "dims": "2.00m x 6.50m",
            "area_m2": 13.00,
            "category": "Aulas de Clases",
            "floor_z": RAISED_Z,
            "bounds": [12.0, 0.0, 14.0, 6.5],
            "center": [13.0, 3.25, RAISED_Z],
            "cam_pos": [13.0, 6.1, RAISED_Z + 1.55],
            "cam_target": [13.0, 0.2, RAISED_Z + 1.15],
            "desc": "Laboratorio compacto de 4 estaciones PC en fila única sobre mesón flotante de roble (4.25m) al este con LED inferior, pasillo libre al oeste alineado al acceso, franja azul, pizarra al sur y ventana de cabina al hall.",
        },
        {
            "id": "9",
            "name": "9. Aula Hotel (Aula Avión)",
            "dims": "6.00m x 6.50m",
            "area_m2": 39.00,
            "category": "Aulas de Clases",
            "floor_z": RAISED_Z,
            "bounds": [14.0, 0.0, 20.0, 6.5],
            "center": [17.0, 3.25, RAISED_Z],
            "cam_pos": [19.4, 3.25, RAISED_Z + 1.60],
            "cam_target": [14.2, 3.0, RAISED_Z + 1.35],
            "desc": "Aula temática ampliada con fachada de fuselaje de aeronave, 10 ventanillas tipo avión iluminadas con LED cálido, 16 pupitres individuales (4×4), escritorio docente y pizarra.",
        },
        {
            "id": "10",
            "name": "10. Aula November",
            "dims": "6.50m x 6.50m",
            "area_m2": 42.25,
            "category": "Aulas de Clases",
            "floor_z": 0.06,
            "bounds": [20.0, 0.0, 26.5, 6.5],
            "center": [23.25, 3.25, 0.06],
            "cam_pos": [26.1, 3.25, 0.06 + 1.60],
            "cam_target": [20.2, 3.25, RAISED_Z + 1.25],
            "desc": "Aula de mismo ancho que Aula Hotel (6.50m × 6.50m) con zona de acceso/docente al ras de la puerta (+0.24 m), desnivel de 1 escalón hacia abajo (-18 cm, piso a +0.06 m) en el área de alumnos, pizarra al oeste, escritorio en esquina suroeste y 16 pupitres (4×4).",
        },
        {
            "id": "11",
            "name": "11. Aula Juliett",
            "dims": "7.50m x 3.50m",
            "area_m2": 26.25,
            "category": "Aulas de Clases",
            "floor_z": RAISED_Z,
            "bounds": [22.5, 6.5, 30.0, 10.0],
            "center": [26.25, 8.25, RAISED_Z],
            "cam_pos": [23.1, 8.25, RAISED_Z + 1.60],
            "cam_target": [29.8, 8.25, RAISED_Z + 1.25],
            "desc": "Aula longitudinal de 12 pupitres individuales orientados al este, franja perimetral azul y pizarra en muro de microcemento.",
        },
        {
            "id": "12",
            "name": "12. Baños (Damas y Caballeros)",
            "dims": "6.50m x 4.50m",
            "area_m2": 29.25,
            "category": "Sanitarios",
            "floor_z": 0.0,
            "bounds": [19.25, 10.0, 25.75, 14.5],
            "center": [22.5, 12.25, 0.0],
            "cam_pos": [24.0, 14.1, 1.60],
            "cam_target": [24.2, 10.3, 1.15],
            "desc": "Módulos gemelos con revestimiento azul aviación, listones horizontales de madera, mesón de 3 lavamanos por baño, 3 cabinas WC y urinarios.",
        },
        {
            "id": "13",
            "name": "13. Aula Kilo (Taller)",
            "dims": "5.00m x 4.00m",
            "area_m2": 20.00,
            "category": "Aulas de Clases",
            "floor_z": 0.0,
            "bounds": [21.0, 17.5, 26.0, 20.5],
            "center": [23.5, 19.0, 0.0],
            "cam_pos": [23.2, 16.0, 1.60],
            "cam_target": [23.2, 19.5, 1.30],
            "desc": "Aula taller con fachada vidriada piso-techo en aluminio negro mate al pasillo central, mesa de trabajo central con prensa y herramientas, estación/tablero de herramientas al norte, estantería metálica al este y pizarra al oeste.",
        },
        {
            "id": "14",
            "name": "14. Aula Lima",
            "dims": "4.50m x 8.00m",
            "area_m2": 36.00,
            "category": "Aulas de Clases",
            "floor_z": 0.0,
            "bounds": [16.5, 17.5, 21.0, 25.5],
            "center": [18.75, 21.5, 0.0],
            "cam_pos": [18.75, 18.2, 1.60],
            "cam_target": [18.75, 25.2, 1.35],
            "desc": "Aula amplia con pared acústica de listones de roble al oeste, muro norte de microcemento con pizarra y 12 pupitres individuales.",
        },
        {
            "id": "15",
            "name": "15. Aula Mike (Computación)",
            "dims": "5.00m x 6.00m",
            "area_m2": 30.00,
            "category": "Aulas de Clases",
            "floor_z": 0.0,
            "bounds": [21.0, 20.5, 26.0, 26.5],
            "center": [23.5, 23.5, 0.0],
            "cam_pos": [25.4, 23.5, 1.60],
            "cam_target": [21.2, 23.5, 1.30],
            "desc": "Laboratorio de computación para 12 estaciones PC individuales con muro principal en azul aviación, listones de roble al sur y puerta blanca.",
        },
        {
            "id": "16",
            "name": "16. Cuarto de Servicio",
            "dims": "1.50m x 2.00m",
            "area_m2": 3.00,
            "category": "Servicios",
            "floor_z": 0.0,
            "bounds": [24.5, 14.5, 26.0, 16.5],
            "center": [25.25, 15.5, 0.0],
            "cam_pos": [24.0, 15.0, 1.55],
            "cam_target": [25.7, 15.8, 1.10],
            "desc": "Cuarto técnico de limpieza con batea/fregadero utilitario y estantería metálica.",
        },
        {
            "id": "PC",
            "name": "Pasillo Central y Ala Derecha",
            "dims": "Circulación + Tragaluz",
            "area_m2": 256.75,
            "category": "Circulación",
            "floor_z": 0.0,
            "bounds": [8.0, 6.5, 26.0, 17.5],
            "center": [16.5, 15.8, 0.0],
            "cam_pos": [17.0, 15.8, 1.65],
            "cam_target": [17.0, 6.5, 1.55],
            "desc": "Pasillo central desde Segunda Entrada (puerta doble de vidrio), gradas y rampa accesible al hall elevado del Aula Avión.",
        },
        {
            "id": "BD",
            "name": "Baños y Duchas (Norte)",
            "dims": "3.50m x 7.00m",
            "area_m2": 24.50,
            "category": "Sanitarios",
            "floor_z": 0.0,
            "bounds": [17.0, 28.0, 20.5, 35.0],
            "center": [18.75, 31.50, 0.0],
            "cam_pos": [19.2, 28.6, 1.65],
            "cam_target": [18.7, 34.0, 1.25],
            "desc": "Núcleo sanitario norte con 3 duchas con puertas de vidrio esmerilado, 3 cabinas WC con puertas, cambiador cerrado con banca, banca vestuario y tocador doble de lavamanos.",
        },
        {
            "id": "17",
            "name": "17. Auditorio",
            "dims": "20.00m x 8.00m",
            "area_m2": 160.00,
            "category": "Auditorio",
            "floor_z": 0.0,
            "bounds": [-3.0, 29.0, 17.0, 37.0],
            "center": [7.0, 33.0, 0.0],
            "cam_pos": [-1.8, 33.0, 2.30],
            "cam_target": [16.2, 32.8, 1.45],
            "desc": "Auditorio amplio en el ala norte desplazado (+2.0 m) con 100 butacas (10 filas × 10 puestos), acceso doble desde el pasillo ensanchado y tarima (+65 cm) de lado a lado con 4 peldaños frontales.",
        },
        {
            "id": "18",
            "name": "18. Baños (Cafetería / Auditorio)",
            "dims": "4.00m x 4.50m",
            "area_m2": 18.00,
            "category": "Sanitarios",
            "unavailable": True,
            "floor_z": 0.0,
            "bounds": [-3.0, 24.5, 1.0, 29.0],
            "center": [-1.0, 26.75, 0.0],
            "cam_pos": [0.75, 28.45, 1.85],
            "cam_target": [-2.15, 25.60, 0.90],
            "desc": "Módulo sanitario noroeste alargado (4.00m × 4.50m) junto al pasillo ensanchado, equipado con 3 cabinas WC, tocador triple con espejo y revestimiento cerámico.",
        },
    ]

    # ------------------------------------------------------------------
    # 2. LOSAS DE PISO (Base, Ala Sur Elevada +0.24m, Exteriores, Anexos)
    # ------------------------------------------------------------------
    slabs = [
        # Terreno exterior / acera / brocales frente a fachada (sin áreas verdes extensas)
        {"id": "ext_ground", "x1": -7.0, "y1": -7.0, "x2": 33.5, "y2": 40.5, "z": -0.14, "h": 0.10, "mat": "asphalt"},
        {"id": "ext_sidewalk", "x1": -2.0, "y1": -1.8, "x2": 24.5, "y2": 0.0, "z": -0.04, "h": 0.04, "mat": "concrete_paving"},
        {"id": "ext_walk_center", "x1": 4.10, "y1": -5.5, "x2": 6.22, "y2": -1.8, "z": -0.04, "h": 0.04, "mat": "concrete_paving"},
        {"id": "ext_walk_curb_w", "x1": 3.96, "y1": -2.5, "x2": 4.10, "y2": -0.30, "z": -0.04, "h": 0.09, "mat": "curb_yellow"},
        {"id": "ext_walk_curb_e", "x1": 6.22, "y1": -2.5, "x2": 6.36, "y2": -0.30, "z": -0.04, "h": 0.09, "mat": "curb_yellow"},

        # Nivel Principal (Z = 0.00)
        {"id": "slab_recepcion", "x1": 0.0, "y1": 0.0, "x2": 8.75, "y2": 4.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_vest_rec_e", "x1": 8.0, "y1": 4.5, "x2": 8.75, "y2": 5.0, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_cma", "x1": -3.0, "y1": 4.5, "x2": 3.5, "y2": 11.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_foxtrot", "x1": -3.0, "y1": 11.5, "x2": 3.5, "y2": 19.0, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_vestibulo", "x1": 3.5, "y1": 4.5, "x2": 8.0, "y2": 20.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_paso_caf", "x1": -3.0, "y1": 19.0, "x2": 3.5, "y2": 20.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_cafeteria", "x1": -3.0, "y1": 20.5, "x2": 1.0, "y2": 24.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_patio_caf", "x1": 1.0, "y1": 20.5, "x2": 8.0, "y2": 23.5, "z": -0.15, "h": 0.15, "mat": "concrete_paving"},
        {"id": "slab_inac", "x1": 3.5, "y1": 23.5, "x2": 15.5, "y2": 29.0, "z": -0.15, "h": 0.15, "mat": "annex_floor"},
        {"id": "slab_coord", "x1": 8.0, "y1": 17.5, "x2": 15.5, "y2": 23.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_pasillo_c", "x1": 8.0, "y1": 14.5, "x2": 26.0, "y2": 17.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_paso_steps", "x1": 15.5, "y1": 13.5, "x2": 19.25, "y2": 14.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_ramp_subfloor", "x1": 18.0, "y1": 12.5, "x2": 19.25, "y2": 13.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_banos_dc", "x1": 19.25, "y1": 10.0, "x2": 25.75, "y2": 14.5, "z": -0.15, "h": 0.15, "mat": "tile_bath"},
        {"id": "slab_servicio", "x1": 24.5, "y1": 14.5, "x2": 26.0, "y2": 16.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_corredor_e", "x1": 24.5, "y1": 16.5, "x2": 26.0, "y2": 17.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_kilo", "x1": 21.0, "y1": 17.5, "x2": 26.0, "y2": 20.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_corredor_l1", "x1": 15.5, "y1": 17.5, "x2": 16.5, "y2": 26.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_corredor_l2", "x1": 16.5, "y1": 25.5, "x2": 21.0, "y2": 26.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_lima", "x1": 16.5, "y1": 17.5, "x2": 21.0, "y2": 25.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_mike", "x1": 21.0, "y1": 20.5, "x2": 26.0, "y2": 26.5, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_banos_duchas", "x1": 17.0, "y1": 28.0, "x2": 20.5, "y2": 35.0, "z": -0.15, "h": 0.15, "mat": "tile_bath"},
        {"id": "slab_corredor_bn", "x1": 17.0, "y1": 26.5, "x2": 20.5, "y2": 28.0, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_banos_nw", "x1": -3.0, "y1": 24.5, "x2": 1.0, "y2": 29.0, "z": -0.15, "h": 0.15, "mat": "tile_bath"},
        {"id": "slab_paso_aud_w", "x1": 1.0, "y1": 23.5, "x2": 3.5, "y2": 29.0, "z": -0.15, "h": 0.15, "mat": "concrete_paving"},
        {"id": "slab_corr_n", "x1": 15.5, "y1": 26.5, "x2": 17.0, "y2": 29.0, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        {"id": "slab_auditorio", "x1": -3.0, "y1": 29.0, "x2": 17.0, "y2": 37.0, "z": -0.15, "h": 0.15, "mat": "terrazzo"},
        # Ala Sur Elevada (Z = +0.24 m) alineada al frente continuo y=0.0
        {"id": "slab_golf", "x1": 8.0, "y1": 11.0, "x2": 15.5, "y2": 14.5, "z": 0.0, "h": RAISED_Z, "mat": "terrazzo"},
        {"id": "slab_secretaria", "x1": 8.0, "y1": 7.0, "x2": 12.0, "y2": 11.0, "z": 0.0, "h": RAISED_Z, "mat": "terrazzo"},
        {"id": "slab_jefatura", "x1": 8.75, "y1": 0.0, "x2": 12.0, "y2": 7.0, "z": 0.0, "h": RAISED_Z, "mat": "terrazzo"},
        {"id": "slab_jefatura_n", "x1": 8.0, "y1": 5.0, "x2": 8.75, "y2": 7.0, "z": 0.0, "h": RAISED_Z, "mat": "terrazzo"},
        {"id": "slab_jef_duct", "x1": 7.5, "y1": 5.0, "x2": 8.0, "y2": 7.0, "z": 0.0, "h": RAISED_Z, "mat": "terrazzo"},
        {"id": "slab_hall_sur", "x1": 12.0, "y1": 6.5, "x2": 18.0, "y2": 13.5, "z": 0.0, "h": RAISED_Z, "mat": "terrazzo"},
        {"id": "slab_hall_sur_ramp", "x1": 18.0, "y1": 6.5, "x2": 19.25, "y2": 12.5, "z": 0.0, "h": RAISED_Z, "mat": "terrazzo"},
        {"id": "slab_hall_sur_e", "x1": 19.25, "y1": 6.5, "x2": 22.5, "y2": 10.0, "z": 0.0, "h": RAISED_Z, "mat": "terrazzo"},
        {"id": "slab_india", "x1": 12.0, "y1": 0.0, "x2": 14.0, "y2": 6.5, "z": 0.0, "h": RAISED_Z, "mat": "terrazzo"},
        {"id": "slab_hotel", "x1": 14.0, "y1": 0.0, "x2": 20.0, "y2": 6.5, "z": 0.0, "h": RAISED_Z, "mat": "terrazzo"},
        {"id": "slab_november_high", "x1": 20.0, "y1": 0.0, "x2": 21.40, "y2": 6.5, "z": 0.0, "h": RAISED_Z, "mat": "terrazzo"},
        {"id": "slab_november", "x1": 21.40, "y1": 0.0, "x2": 26.5, "y2": 6.5, "z": -0.15, "h": 0.21, "mat": "terrazzo"},
        {"id": "slab_juliett", "x1": 22.5, "y1": 6.5, "x2": 30.0, "y2": 10.0, "z": 0.0, "h": RAISED_Z, "mat": "terrazzo"},
    ]

    # ------------------------------------------------------------------
    # 3. GRADAS Y RAMPA ACCESIBLE (x=15.5..19.25, y=12.5..14.5)
    # ------------------------------------------------------------------
    stairs_ramps = {
        "steps": [
            # 3 peldaños ascendiendo hacia el sur (y=14.40 -> 13.50) de z=0.00 a z=0.24
            {"x1": 15.50, "x2": 18.00, "y1": 14.10, "y2": 14.40, "z": 0.00, "h": 0.08},
            {"x1": 15.50, "x2": 18.00, "y1": 13.80, "y2": 14.10, "z": 0.00, "h": 0.16},
            {"x1": 15.50, "x2": 18.00, "y1": 13.50, "y2": 13.80, "z": 0.00, "h": 0.24},
        ],
        "ramp": {
            "x1": 18.00,
            "x2": 19.25,
            "y_low": 14.50,
            "y_high": 12.50,
            "z_low": 0.00,
            "z_high": RAISED_Z,
        },
    }

    # ------------------------------------------------------------------
    # 4. MUROS Y VANOS (PUERTAS Y VENTANAS) EXACTOS AL PLANO RAO
    # ------------------------------------------------------------------
    walls: List[Dict[str, Any]] = [
        # --- Fachada Oeste exterior: Recepción en x=0.0 (y=0..4.5) y ala oeste ampliada a x=-3.0 (y=4.5..24.5) ---
        _wall("w_west_ext_s", 0.0, 0.0, 0.0, 4.409, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="-X", ext2=False),
        _wall("w_cma_s", -3.0, 4.5, -0.075, 4.5, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="-Y", ext1=True, ext2=False),
        _wall("w_west_ext_n", -3.0, 4.5, -3.0, 24.5, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="-X"),

        # --- 1. Recepción Principal ---
        _wall(
            "w_rec_s",
            0.0,
            0.0,
            8.75,
            0.0,
            mat="wall_stony",
            ext_mat="blue_aviation",
            ext_dir="-Y",
            ext2=False,
            openings=[
                _window(0.36, 3.96, z1=0.46, z2=2.75, kind="exterior_storefront_glass", mullions=0),
                _door(4.24, 6.08, kind="storefront_double_door", z1=0.0, z2=2.15, open_angle=12.0, transom_z2=2.75),
                _window(6.36, 8.53, z1=0.46, z2=2.75, kind="exterior_storefront_glass", mullions=0),
            ],
        ),
        _wall("w_rec_n_cma", 0.0, 4.5, 3.5, 4.5, mat="wall_stony"),
        _wall("w_rec_e_int", 8.75, 0.075, 8.75, 5.0, h=WALL_H + RAISED_Z, mat="wall_stony", ext_mat="wall_ivory", ext_dir="+X", ext1=False, ext2=False),

        # --- 2. Área Administrativa / Atención (CMA) y Aula Foxtrot ---
        _wall(
            "w_cma_e",
            3.5,
            4.5,
            3.5,
            11.5,
            mat="wall_ivory",
            ext_mat="wall_stony",
            ext_dir="+X",
            ext2=False,
            openings=[
                _window(0.65, 3.35, z1=1.02, z2=2.35, kind="glass_window", mullions=0),
                _window(3.35, 4.35, z1=1.02, z2=2.35, kind="pass_through", mullions=0),
                _door(4.90, 5.80, kind="glass_door", z1=0.0, z2=2.35, hinge="end", swing_sign=-1, open_angle=0.0),
            ],
        ),
        _wall("w_fox_s", -3.0, 11.5, 3.5, 11.5, mat="wall_ivory"),
        _wall("w_fox_n", -3.0, 19.0, 3.5, 19.0, mat="microcement", ext_mat="wall_ivory", ext_dir="+Y"),
        _wall(
            "w_fox_e",
            3.5,
            11.5,
            3.5,
            19.0,
            mat="wall_ivory",
            ext_mat="wall_stony",
            ext_dir="+X",
            ext1=False,
            openings=[
                _door(0.08, 0.98, kind="glass_door", z1=0.0, z2=2.35, hinge="end", swing_sign=-1, open_angle=0.0, label="AULA FOXTROT"),
                _window(2.50, 7.00, z1=0.95, z2=2.35, kind="glass_window", mullions=0),
            ],
        ),

        # --- 3. Cafetería (x=-3.0..1.0, y=20.5..24.5) y Baños NW (x=-3.0..1.0, y=24.5..27.0) con pasillo este de 2.50 m ---
        _wall("w_caf_n", -3.0, 24.5, 1.0, 24.5, mat="wall_ivory", ext_mat="tile_bath", ext_dir="+Y", ext1=False, ext2=False),
        _wall("w_ban_nw_w", -3.0, 24.575, -3.0, 28.925, mat="tile_bath", ext_mat="blue_aviation", ext_dir="-X", ext1=False, ext2=False),
        _wall(
            "w_ban_nw_e",
            1.0,
            24.575,
            1.0,
            28.905,
            mat="tile_bath",
            ext_mat="wall_ivory",
            ext_dir="+X",
            ext1=False,
            ext2=False,
            openings=[_door(2.40, 3.30, kind="wood_door", z1=0.0, z2=2.15, hinge="end", swing_sign=-1, open_angle=0.0)],
        ),
        _wall("w_ban_nw_n", -3.0, 29.0, 1.0, 29.0, mat="tile_bath", ext_mat="wall_ivory", ext_dir="+Y", ext1=True, ext2=False),
        _wall(
            "w_caf_e",
            1.0,
            20.5,
            1.0,
            24.5,
            mat="wall_ivory",
            openings=[_door(3.02, 3.90, kind="wood_door", z1=0.0, z2=2.15, hinge="end", swing_sign=-1, open_angle=0.0)],
        ),
        _wall(
            "w_caf_s",
            -3.0,
            20.5,
            1.0,
            20.5,
            mat="wall_ivory",
            openings=[_door(0.80, 1.65, kind="wood_door", z1=0.0, z2=2.15, hinge="start", swing_sign=1, open_angle=0.0)],
        ),
        # División interior Cafetería (semimuro con ventanilla de despacho en x=-1.0 y muro norte con puerta)
        _wall(
            "w_caf_div_s",
            -1.0,
            20.5,
            -1.0,
            22.5,
            t=0.10,
            mat="wall_ivory",
            ext2=False,
            openings=[_window(0.08, 1.92, z1=1.02, z2=2.25, kind="pass_through", mullions=0)],
        ),
        _wall(
            "w_caf_div_n",
            -1.0,
            22.5,
            -1.0,
            24.5,
            t=0.15,
            mat="wall_ivory",
            ext1=False,
            openings=[],
        ),

        # --- 4. Patio Superior y Recinto Anexo INAC (ampliado al norte hasta y=29.0) ---
        _wall("w_inac_w", 3.5, 23.5, 3.5, 28.909, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="-X", ext2=False),
        _wall("w_inac_n", 3.5, 29.0, 15.5, 29.0, mat="wall_ivory", ext1=False, ext2=False),
        _wall("w_inac_div", 5.2, 23.5, 5.2, 29.0, mat="wall_ivory"),
        _wall(
            "w_inac_s",
            3.5,
            23.5,
            8.0,
            23.5,
            mat="wall_ivory",
            ext2=False,
            openings=[
                _door(0.08, 0.88, kind="closed_door", z1=0.0, z2=2.15),
                _window(0.92, 1.66, z1=1.05, z2=2.15, kind="glass_window", mullions=0),
                _door(3.15, 4.05, kind="closed_door", z1=0.0, z2=2.15),
            ],
        ),

        # --- 5. Coordinación Académica (x=8..15.5, y=17.5..23.5) ---
        _wall("w_coord_w", 8.0, 17.5, 8.0, 23.5, mat="wall_ivory", ext1=False, ext2=False),
        _wall("w_coord_n", 8.0, 23.5, 15.5, 23.5, mat="wall_ivory", ext1=False),
        _wall(
            "w_coord_s",
            8.0,
            17.5,
            15.5,
            17.5,
            mat="wall_ivory",
            openings=[_door(3.30, 4.30, kind="frosted_door", z1=0.0, z2=2.30, hinge="end", swing_sign=1, label="COORDINACIÓN ACADÉMICA")],
        ),
        # Cubículo 1 (NW privado)
        _wall("w_cub1_s", 8.0, 20.5, 10.5, 20.5, mat="wall_ivory"),
        _wall(
            "w_cub1_e",
            10.5,
            20.5,
            10.5,
            23.5,
            mat="wall_ivory",
            openings=[
                _door(0.08, 0.93, kind="glass_door", z1=0.0, z2=2.20, hinge="start", swing_sign=-1),
                _window(1.30, 2.50, z1=0.95, z2=2.20, kind="glass_window", mullions=1),
            ],
        ),
        # Semimuros de Cubículos 2, 3, 4 y 5 (altura 1.15m)
        _wall("w_cub23_sm", 13.0, 21.2, 13.0, 23.5, t=0.10, h=1.15, mat="wall_ivory", ext1=False),
        _wall("w_cub35_sm", 13.0, 20.5, 15.5, 20.5, t=0.10, h=1.15, mat="wall_ivory"),
        _wall("w_cub4_sm1", 10.5, 17.5, 10.5, 18.2, t=0.10, h=1.15, mat="wall_ivory", ext2=False),
        _wall("w_cub4_sm2", 10.5, 19.3, 10.5, 20.425, t=0.10, h=1.15, mat="wall_ivory", ext1=False, ext2=False),
        _wall("w_cub5_sm1", 13.0, 17.5, 13.0, 18.2, t=0.10, h=1.15, mat="wall_ivory", ext2=False),
        _wall("w_cub5_sm2", 13.0, 19.3, 13.0, 20.5, t=0.10, h=1.15, mat="wall_ivory", ext1=False),

        # --- 6. Segunda Entrada al Pasillo Central (x=8.0, y=14.5..17.5) ---
        _wall(
            "w_segunda_ent",
            8.0,
            14.5,
            8.0,
            17.5,
            mat="wall_ivory",
            ext1=False,
            ext2=False,
            openings=[_door(0.50, 2.50, kind="double_glass_door", z1=0.0, z2=2.45, open_angle=30.0)],
        ),

        # --- 7. Aula Golf (x=8.0..15.5, y=11.0..14.5, piso elevado +0.24m) ---
        _wall("w_golf_n", 8.0, 14.5, 15.5, 14.5, h=ATRIUM_H, mat="wall_ivory"),
        _wall("w_golf_w", 8.0, 11.0, 8.0, 14.5, z_base=RAISED_Z, h=WALL_H, mat="microcement", ext_mat="wall_ivory", ext_dir="-X", ext1=False, ext2=False),
        _wall("w_golf_s", 8.0, 11.0, 15.5, 11.0, z_base=RAISED_Z, h=WALL_H, mat="wall_ivory"),
        _wall(
            "w_golf_e",
            15.5,
            11.0,
            15.5,
            14.5,
            z_base=0.0,
            h=ATRIUM_H,
            mat="wall_ivory",
            openings=[
                _door(0.08, 1.00, kind="wood_door", z1=RAISED_Z, z2=RAISED_Z + 2.20, hinge="start", swing_sign=-1, label="AULA GOLF"),
                _window(1.25, 3.25, z1=RAISED_Z + 1.00, z2=RAISED_Z + 2.25, kind="glass_window", mullions=0),
            ],
        ),

        # --- 8 y 9. Secretaría (y=7.0..11.0) y Jefatura (y=1.5..7.0) ---
        _wall("w_sec_w", 8.0, 7.074, 8.0, 11.0, z_base=RAISED_Z, h=WALL_H, mat="wall_ivory", ext1=False, ext2=False),
        _wall(
            "w_sec_e",
            12.0,
            6.425,
            12.0,
            11.0,
            z_base=RAISED_Z,
            h=ATRIUM_H - RAISED_Z,
            mat="wall_ivory",
            ext1=False,
            openings=[_door(3.545, 4.485, kind="wood_door", z1=0.0, z2=2.15, hinge="start", swing_sign=-1)],
        ),
        _wall(
            "w_sec_jef",
            8.0,
            7.0,
            12.0,
            7.0,
            z_base=RAISED_Z,
            h=WALL_H,
            mat="wall_ivory",
            ext2=False,
            openings=[
                _door(1.00, 2.00, kind="wood_door", z1=0.0, z2=2.15, hinge="start", swing_sign=-1),
                _door(2.55, 3.40, kind="wood_door", z1=0.0, z2=2.15, hinge="end", swing_sign=-1),
            ],
        ),
        # Ducto saliente oeste de Jefatura
        _wall("w_jef_duct_w", 7.5, 5.0, 7.5, 7.0, z_base=RAISED_Z, h=WALL_H, mat="wall_ivory"),
        _wall("w_jef_duct_n", 7.5, 7.0, 7.926, 7.0, z_base=RAISED_Z, h=WALL_H, mat="wall_ivory", ext2=False),
        _wall("w_jef_duct_s", 7.5, 5.0, 8.75, 5.0, z_base=RAISED_Z, h=WALL_H, mat="wall_ivory", ext2=True),

        # --- 11. Fachada Sur Continua (Jefatura + India + Hotel + November) y Aulas Sur (y=0.0..6.5) ---
        _wall("w_asur_s", 8.75, 0.0, 26.5, 0.0, z_base=0.0, h=WALL_H + RAISED_Z, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="-Y", ext1=False, ext2=False),
        _wall("w_india_w", 12.0, 0.075, 12.0, 6.426, z_base=RAISED_Z, h=WALL_H, mat="wall_ivory", ext1=False, ext2=False),
        _wall("w_india_hotel", 14.0, 0.075, 14.0, 6.425, z_base=RAISED_Z, h=WALL_H, mat="wall_ivory", ext1=False, ext2=False),
        _wall("w_hotel_nov", 20.0, 0.075, 20.0, 6.425, z_base=RAISED_Z, h=WALL_H, mat="wall_ivory", ext1=False, ext2=False),
        _wall("w_nov_e", 26.5, 0.0, 26.5, 6.409, z_base=0.0, h=WALL_H + RAISED_Z, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="+X", ext1=True, ext2=False),

        # Muro Norte de India / Hotel / November con estética Fuselaje de Avión en y=6.5 (altura total atrio 4.30m)
        _wall(
            "w_india_n",
            12.0,
            6.5,
            14.0,
            6.5,
            z_base=RAISED_Z,
            h=ATRIUM_H - RAISED_Z,
            mat="wall_ivory",
            ext_mat="fuselage",
            ext_dir="+Y",
            ext1=False,
            ext2=False,
            openings=[
                _door(0.08, 0.96, kind="white_door", z1=0.0, z2=2.15, hinge="start", swing_sign=-1),
                _window(1.08, 1.88, z1=1.15, z2=1.80, kind="cockpit_window", mullions=0),
            ],
        ),
        _wall(
            "w_hotel_n",
            14.0,
            6.5,
            20.0,
            6.5,
            z_base=RAISED_Z,
            h=ATRIUM_H - RAISED_Z,
            mat="wall_ivory",
            ext_mat="fuselage",
            ext_dir="+Y",
            ext1=False,
            ext2=False,
            openings=[
                _door(0.08, 1.02, kind="white_door", z1=0.0, z2=2.15, hinge="start", swing_sign=-1, label="AULA HOTEL"),
                _window(1.25, 5.85, z1=1.15, z2=1.78, kind="fuselage_windows", mullions=9),
            ],
        ),
        _wall(
            "w_nov_n",
            20.0,
            6.5,
            22.5,
            6.5,
            z_base=RAISED_Z,
            h=ATRIUM_H - RAISED_Z,
            mat="wall_ivory",
            ext1=False,
            ext2=False,
            openings=[_door(0.08, 1.00, kind="white_door", z1=0.0, z2=2.15, hinge="start", swing_sign=-1)],
        ),

        # --- 13. Aula Juliett (x=22.5..30.0, y=6.5..10.0) ---
        _wall("w_jul_n", 25.75, 10.0, 30.0, 10.0, z_base=RAISED_Z, h=WALL_H, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="+Y", ext1=False),
        _wall("w_jul_e", 30.0, 6.5, 30.0, 10.0, z_base=RAISED_Z, h=WALL_H, mat="microcement", ext_mat="blue_aviation", ext_dir="+X"),
        _wall("w_nov_jul", 22.5, 6.5, 26.5, 6.5, z_base=0.0, h=WALL_H + RAISED_Z, mat="wall_ivory", ext1=False, ext2=False),
        _wall("w_jul_s", 26.5, 6.5, 30.0, 6.5, z_base=RAISED_Z, h=WALL_H, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="-Y", ext1=False),
        _wall(
            "w_jul_w",
            22.5,
            6.5,
            22.5,
            10.0,
            z_base=RAISED_Z,
            h=WALL_H,
            mat="wall_ivory",
            ext2=False,
            openings=[_door(0.08, 1.00, kind="black_door", z1=0.0, z2=2.15, hinge="start", swing_sign=1)],
        ),

        # --- 14. Baños Damas y Caballeros (x=19.25..25.75, y=10.0..14.5) ---
        _wall("w_ban_s", 19.25, 10.0, 25.75, 10.0, h=WALL_H + RAISED_Z, mat="tile_bath", ext_mat="wall_ivory", ext_dir="-Y", ext2=False),
        _wall("w_ban_w", 19.25, 10.0, 19.25, 14.5, h=ATRIUM_H, mat="tile_bath", ext_mat="wall_ivory", ext_dir="-X"),
        _wall("w_ban_e", 25.75, 10.091, 25.75, 14.425, mat="tile_bath", ext_mat="blue_aviation", ext_dir="+X", ext1=False, ext2=False),
        _wall("w_ban_div", 22.5, 10.075, 22.5, 14.425, mat="tile_bath", ext1=False, ext2=False),
        _wall(
            "w_ban_n",
            19.25,
            14.5,
            26.0,
            14.5,
            mat="wall_ivory",
            ext1=False,
            ext2=False,
            openings=[
                _door(2.35, 3.20, kind="wood_door", z1=0.0, z2=2.15, hinge="end", swing_sign=-1, label="DAMAS"),
                _door(3.30, 4.15, kind="wood_door", z1=0.0, z2=2.15, hinge="start", swing_sign=-1, label="CABALLEROS"),
            ],
        ),

        # --- 15. Cuarto de Servicio (x=24.5..26.0, y=14.5..16.5) ---
        _wall("w_serv_n", 24.5, 16.5, 26.0, 16.5, mat="wall_ivory", ext1=False, ext2=False),
        _wall("w_serv_e", 26.0, 14.5, 26.0, 16.5, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="+X", ext1=True, ext2=False),
        _wall(
            "w_serv_w",
            24.5,
            14.5,
            24.5,
            16.5,
            mat="wall_ivory",
            ext1=False,
            ext2=False,
            openings=[_door(0.08, 0.98, kind="wood_door", z1=0.0, z2=2.15, hinge="start", swing_sign=1)],
        ),

        # --- 16. Aula Kilo (x=21.0..26.0, y=17.5..20.5 + escalón) ---
        _wall("w_kilo_n", 21.0, 20.5, 26.0, 20.5, mat="wall_ivory"),
        _wall(
            "w_kilo_s",
            21.0,
            17.5,
            24.5,
            17.5,
            mat="wall_ivory",
            ext1=False,
            openings=[
                _door(1.00, 1.95, kind="glass_door", z1=0.0, z2=2.35, hinge="start", swing_sign=-1, label="AULA KILO"),
                _window(1.95, 3.40, z1=0.05, z2=2.35, kind="storefront_glass", mullions=1),
            ],
        ),
        _wall("w_kilo_step_w", 24.5, 16.5, 24.5, 17.5, mat="wall_ivory", ext1=False),
        _wall("w_kilo_e", 26.0, 16.5, 26.0, 20.5, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="+X", ext1=False, ext2=False),

        # --- 17. Aula Lima (x=16.5..21.0, y=17.5..25.5) ---
        _wall("w_lima_w", 16.5, 17.5, 16.5, 25.5, mat="wall_ivory"),
        _wall("w_lima_n", 16.5, 25.5, 21.0, 25.5, mat="microcement", ext_mat="wall_ivory", ext_dir="+Y"),
        _wall(
            "w_lima_e_km",
            21.0,
            17.5,
            21.0,
            26.5,
            mat="wall_ivory",
            openings=[_door(8.00, 8.92, kind="white_door", z1=0.0, z2=2.20, hinge="end", swing_sign=1)],
        ),
        _wall(
            "w_lima_s",
            16.5,
            17.5,
            21.0,
            17.5,
            mat="wall_ivory",
            ext2=False,
            openings=[_door(1.50, 2.45, kind="black_door", z1=0.0, z2=2.20, hinge="start", swing_sign=1, label="AULA LIMA")],
        ),

        # --- 18. Corredor en L de Lima & Aula Mike ---
        _wall(
            "w_corr_w",
            15.5,
            17.5,
            15.5,
            29.0,
            mat="wall_ivory",
            openings=[_door(10.58, 11.42, kind="wood_door", z1=0.0, z2=2.15, hinge="start", swing_sign=1, open_angle=0.0)],
        ),
        _wall("w_corr_inac_s", 15.5, 28.0, 17.0, 28.0, mat="wall_ivory", ext1=False, ext2=False),
        _wall("w_corr_ne", 20.591, 26.5, 26.0, 26.5, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="+Y", ext1=False),
        _wall("w_mike_e", 26.0, 20.5, 26.0, 26.5, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="+X", ext1=False),

        # --- 19. Baños y Duchas Norte (x=17.0..20.5, y=28.0..35.0) ---
        _wall("w_bd_w", 17.0, 28.0, 17.0, 35.0, mat="tile_bath", ext_mat="wall_ivory", ext_dir="-X"),
        _wall(
            "w_bd_n",
            17.0,
            35.0,
            20.5,
            35.0,
            mat="tile_bath",
            ext_mat="blue_aviation",
            ext_dir="+Y",
            ext1=False,
            openings=[_window(0.30, 3.20, z1=2.10, z2=2.70, kind="glass_window", mullions=2)],
        ),
        _wall("w_bd_e_corr", 20.5, 26.5, 20.5, 28.0, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="+X", ext1=True, ext2=False),
        _wall("w_bd_e", 20.5, 28.0, 20.5, 35.0, mat="tile_bath", ext_mat="blue_aviation", ext_dir="+X", ext1=False),
        _wall(
            "w_bd_s",
            17.0,
            28.0,
            20.5,
            28.0,
            mat="wall_ivory",
            ext1=False,
            openings=[_door(1.35, 2.25, kind="wood_door", z1=0.0, z2=2.15, hinge="start", swing_sign=1)],
        ),

        # --- 20. Auditorio Ala Norte (desplazado proporcionalmente +2.0 m: y=29.0..37.0) ---
        _wall("w_aud_w", -3.0, 29.0, -3.0, 37.0, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="-X", ext1=True, ext2=True),
        _wall("w_aud_n", -3.0, 37.0, 17.0, 37.0, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="+Y", ext1=True, ext2=True),
        _wall("w_aud_e_n", 17.0, 35.091, 17.0, 36.925, mat="wall_ivory", ext_mat="blue_aviation", ext_dir="+X", ext1=False, ext2=False),
        _wall(
            "w_aud_s_ent",
            1.0,
            29.0,
            3.5,
            29.0,
            mat="wall_ivory",
            ext_mat="blue_aviation",
            ext_dir="-Y",
            ext1=False,
            ext2=False,
            openings=[_door(0.35, 2.15, kind="double_glass_door", z1=0.0, z2=2.25, open_angle=35.0)],
        ),
        _wall(
            "w_aud_s_corr",
            15.5,
            29.0,
            17.0,
            29.0,
            mat="wall_ivory",
            ext1=False,
            ext2=False,
        ),
        # Tabiques internos y puertas de Baños y Duchas (3 duchas con puerta esmerilada, 3 cabinas WC con puerta y cambiador)
        _wall("w_bd_sh1", 18.19, 33.87, 18.19, 34.925, t=0.08, h=2.05, mat="tile_bath", ext1=False, ext2=False),
        _wall("w_bd_sh2", 19.33, 33.87, 19.33, 34.925, t=0.08, h=2.05, mat="tile_bath", ext1=False, ext2=False),
        _wall(
            "w_bd_sh_front",
            17.075,
            33.85,
            20.425,
            33.85,
            t=0.04,
            h=2.05,
            mat="partition_gray",
            ext1=False,
            ext2=False,
            openings=[
                _door(0.15, 0.95, kind="frosted_door", z1=0.0, z2=2.00, hinge="start", swing_sign=-1, open_angle=22.0),
                _door(1.26, 2.06, kind="frosted_door", z1=0.0, z2=2.00, hinge="start", swing_sign=-1, open_angle=22.0),
                _door(2.40, 3.20, kind="frosted_door", z1=0.0, z2=2.00, hinge="start", swing_sign=-1, open_angle=22.0),
            ],
        ),
        _wall("w_bd_camb_n", 17.075, 33.15, 18.22, 33.15, t=0.06, h=2.05, mat="partition_gray", ext1=False, ext2=False),
        _wall(
            "w_bd_camb_e",
            18.25,
            31.93,
            18.25,
            33.18,
            t=0.06,
            h=2.05,
            mat="partition_gray",
            ext1=False,
            ext2=False,
            openings=[_door(0.20, 1.00, kind="wood_door", z1=0.0, z2=1.98, hinge="start", swing_sign=-1, open_angle=28.0)],
        ),
        _wall("w_bd_wc3", 17.075, 31.90, 18.22, 31.90, t=0.06, h=2.00, mat="partition_gray", ext1=False, ext2=False),
        _wall("w_bd_wc1", 17.075, 30.60, 18.22, 30.60, t=0.06, h=2.00, mat="partition_gray", ext1=False, ext2=False),
        _wall("w_bd_wc2", 17.075, 29.30, 18.22, 29.30, t=0.06, h=2.00, mat="partition_gray", ext1=False, ext2=False),
        _wall(
            "w_bd_wc_front",
            18.25,
            28.075,
            18.25,
            31.93,
            t=0.06,
            h=2.00,
            mat="partition_gray",
            ext1=False,
            ext2=False,
            openings=[
                _door(0.20, 1.00, kind="wood_door", z1=0.0, z2=1.95, hinge="start", swing_sign=-1, open_angle=10.0),
                _door(1.50, 2.30, kind="wood_door", z1=0.0, z2=1.95, hinge="start", swing_sign=-1, open_angle=10.0),
                _door(2.80, 3.60, kind="wood_door", z1=0.0, z2=1.95, hinge="start", swing_sign=-1, open_angle=10.0),
            ],
        ),
    ]

    # Muro curvo en esquina SE de 6. Secretaría de Jefatura (desde y=7.0 junto a puerta hasta x=12.0)
    _curve_n = 12
    _cx, _cy, _rx, _ry = 12.0, 7.0, 1.80, 1.95
    for _i in range(_curve_n):
        _t1 = math.pi - (_i / _curve_n) * (math.pi / 2.0)
        _t2 = math.pi - ((_i + 1) / _curve_n) * (math.pi / 2.0)
        walls.append(
            _wall(
                f"w_sec_curve_{_i}",
                _cx + _rx * math.cos(_t1),
                _cy + _ry * math.sin(_t1),
                _cx + _rx * math.cos(_t2),
                _cy + _ry * math.sin(_t2),
                z_base=RAISED_Z,
                h=WALL_H,
                mat="wall_ivory",
            )
        )

    # ------------------------------------------------------------------
    # 5. TECHOS / CIELORRASOS Y LUMINARIAS (Toggleables en 3D)
    # ------------------------------------------------------------------
    ceilings = [
        {"id": "c_rec", "x1": 0.0, "y1": 0.0, "x2": 8.75, "y2": 4.5, "z": CEIL_Z, "cove": True},
        {"id": "c_vest", "x1": 3.5, "y1": 4.5, "x2": 8.0, "y2": 20.5, "z": CEIL_Z, "cove": True},
        {"id": "c_cma", "x1": -3.0, "y1": 4.5, "x2": 3.5, "y2": 11.5, "z": CEIL_Z, "cove": True},
        {"id": "c_fox", "x1": -3.0, "y1": 11.5, "x2": 3.5, "y2": 19.0, "z": CEIL_Z, "cove": True},
        {"id": "c_caf", "x1": -3.0, "y1": 20.5, "x2": 1.0, "y2": 24.5, "z": CEIL_Z, "cove": False},
        {"id": "c_coord", "x1": 8.0, "y1": 17.5, "x2": 15.5, "y2": 23.5, "z": CEIL_Z, "cove": True},
        {"id": "c_pasillo", "x1": 8.0, "y1": 14.5, "x2": 26.0, "y2": 17.5, "z": CEIL_Z, "cove": True},
        {"id": "c_golf", "x1": 8.0, "y1": 11.0, "x2": 15.5, "y2": 14.5, "z": CEIL_Z + RAISED_Z, "cove": True},
        {"id": "c_sec", "x1": 8.0, "y1": 7.0, "x2": 12.0, "y2": 11.0, "z": CEIL_Z + RAISED_Z, "cove": True},
        {"id": "c_jef", "x1": 8.75, "y1": 0.0, "x2": 12.0, "y2": 7.0, "z": CEIL_Z + RAISED_Z, "cove": True},
        {"id": "c_jef_n", "x1": 8.0, "y1": 5.0, "x2": 8.75, "y2": 7.0, "z": CEIL_Z + RAISED_Z, "cove": False},
        {"id": "c_hall_sur", "x1": 12.0, "y1": 6.5, "x2": 22.5, "y2": 14.5, "z": ATRIUM_CEIL_Z, "cove": True, "skylight": True},
        {"id": "c_aulas_sur", "x1": 12.0, "y1": 0.0, "x2": 20.0, "y2": 6.5, "z": CEIL_Z + RAISED_Z, "cove": True},
        {"id": "c_november", "x1": 20.0, "y1": 0.0, "x2": 26.5, "y2": 6.5, "z": CEIL_Z + RAISED_Z, "cove": True},
        {"id": "c_jul", "x1": 22.5, "y1": 6.5, "x2": 30.0, "y2": 10.0, "z": CEIL_Z + RAISED_Z, "cove": True},
        {"id": "c_ban", "x1": 19.25, "y1": 10.0, "x2": 25.75, "y2": 14.5, "z": CEIL_Z, "cove": True},
        {"id": "c_kilo", "x1": 21.0, "y1": 17.5, "x2": 26.0, "y2": 20.5, "z": CEIL_Z, "cove": True},
        {"id": "c_lima", "x1": 16.5, "y1": 17.5, "x2": 21.0, "y2": 25.5, "z": CEIL_Z, "cove": True},
        {"id": "c_mike", "x1": 21.0, "y1": 20.5, "x2": 26.0, "y2": 26.5, "z": CEIL_Z, "cove": True},
        {"id": "c_bd", "x1": 17.0, "y1": 28.0, "x2": 20.5, "y2": 35.0, "z": CEIL_Z, "cove": False},
        {"id": "c_corredor_bn", "x1": 17.0, "y1": 26.5, "x2": 20.5, "y2": 28.0, "z": CEIL_Z, "cove": False},
        {"id": "c_ban_nw", "x1": -3.0, "y1": 24.5, "x2": 1.0, "y2": 29.0, "z": CEIL_Z, "cove": False},
        {"id": "c_auditorio", "x1": -3.0, "y1": 29.0, "x2": 17.0, "y2": 37.0, "z": CEIL_Z, "cove": True},
        {"id": "c_corr_n", "x1": 15.5, "y1": 26.5, "x2": 17.0, "y2": 29.0, "z": CEIL_Z, "cove": False},
    ]

    # ------------------------------------------------------------------
    # 6. FACHADA EXTERIOR DEL TERMINAL (Voladizo corto y pilastras decorativas según foto real)
    # ------------------------------------------------------------------
    exterior = {
        "canopy": {
            "x1": -0.09,
            "x2": 8.82,
            "y1": -0.46,
            "y2": -0.08,
            "z": 2.75,
            "h": 0.45,
            "column_r": 0.14,
        },
        "canopy_columns": [
            [0.22, -0.16],
            [4.10, -0.16],
            [6.22, -0.16],
            [8.67, -0.16],
        ],
        "red_banner": None,
        "glass_tower_bay": None,
        "flagpoles": [],
        "exterior_palms": [],
        "exterior_shrubs": [
            [1.15, -0.62, 0.72],
            [2.15, -0.64, 0.66],
            [3.25, -0.62, 0.78],
            [7.15, -0.62, 0.76],
            [8.00, -0.64, 0.64],
        ],
    }

    # ------------------------------------------------------------------
    # 7. MOBILIARIO Y EQUIPAMIENTO DETALLADO POR RECINTO
    # ------------------------------------------------------------------
    furniture: List[Dict[str, Any]] = []

    def add(kind: str, x: float, y: float, z: float = 0.0, rot: float = 0.0, **props: Any):
        furniture.append({"kind": kind, "x": x, "y": y, "z": z, "rot": rot, **props})

    # === 1. RECEPCIÓN PRINCIPAL (z=0.0) ===
    add("reception_counter", 1.80, 2.78, 0.0, rot=0.0, length=3.25, depth=0.65)
    add("pc_unit", 1.80, 2.45, 0.98, rot=0.0)
    add("office_chair", 1.20, 2.45, 0.0, rot=0.0)
    add("waiting_bench", 8.20, 2.30, 0.0, rot=180.0, seats=3)
    add("logo_wall", 0.08, 2.45, 1.85, rot=0.0, logo="IUAC_INAC")

    # === VESTÍBULO (x=3.5..8.0, y=4.5..19.0, z=0.0) ===
    add("waiting_bench", 7.50, 9.05, 0.0, rot=180.0, seats=6)
    add("square_column", 7.67, 11.20, 0.0, w=0.50, d=0.50, h=CEIL_Z)
    add("waiting_bench", 3.95, 16.25, 0.0, rot=0.0, seats=6)
    add("planter", 3.95, 11.0, 0.0, size=1.15)
    add("planter", 7.45, 14.0, 0.0, size=1.10)

    # === ÁREA ADMINISTRATIVA / ATENCIÓN CMA (x=-3.0..3.5, y=4.5..11.5, z=0.0) ===
    add("floating_bench", 3.24, 6.50, 0.98, rot=0.0, length=2.65, depth=0.36)
    add("floating_bench", 3.55, 8.35, 0.99, rot=0.0, length=0.90, depth=0.40)

    # === 2. AULA FOXTROT AMPLIADA (x=-3.0..3.5, y=11.5..19.0, z=0.0) ===
    add("whiteboard", 0.25, 18.90, 1.50, rot=-90.0, w=3.20, h=1.10)
    add("exec_desk", -1.60, 17.55, 0.0, rot=-90.0, w=1.30, d=0.62, guest=False)
    for ry in [13.00, 14.10, 15.20, 16.30]:
        for rx in [-2.00, -0.55, 0.90, 2.35]:
            add("student_desk", rx, ry, 0.0, rot=90.0)  # mira al Norte (+Y)
    add("round_column", 3.45, 13.85, 0.0, r=0.16, h=CEIL_Z)
    add("round_column", 3.45, 18.65, 0.0, r=0.16, h=CEIL_Z)
    add("sign_3d", 3.616, 12.03, 2.60, rot=0.0, text="AULA FOXTROT")

    # === 3. CAFETERÍA DESPLAZADA AL OESTE (x=-3.0..1.0, y=20.5..24.5, z=0.0) ===
    add("kitchen_galley", -2.61, 22.72, 0.0, rot=0.0, length=2.05)
    add("kitchen_back", -2.10, 24.11, 0.0, rot=-90.0, length=1.00)
    add("bar_ledge", -1.00, 21.50, 1.02, rot=0.0, length=1.90)
    add("planter", -1.00, 20.85, 1.05, size=0.42, small=True)
    for sy in [21.10, 21.70, 22.30]:
        add("bar_stool", -0.52, sy, 0.0, rot=180.0)
    add("waiting_bench", 0.55, 22.25, 0.0, rot=180.0, seats=2)
    add("sign_3d", -1.78, 20.40, 2.45, rot=-90.0, text="CAFETERÍA")

    # === 4. COORDINACIÓN ACADÉMICA (x=8.0..15.5, y=17.5..23.5, z=0.0) ===
    # Sala de espera central (bancas espalda con espalda) + dispensador de agua
    add("waiting_bench", 11.42, 20.20, 0.0, rot=180.0, seats=3)
    add("waiting_bench", 12.08, 20.20, 0.0, rot=0.0, seats=3)
    add("water_cooler", 12.60, 17.82, 0.0, rot=90.0)
    # Cubículo 1 (Control de Estudio, NW): escritorio en L con PC doble orientada al usuario y silla centrada
    add("l_desk", 8.55, 22.45, 0.0, rot=0.0)
    add("pc_unit", 8.50, 22.30, 0.75, rot=180.0, dual=True)
    add("bookshelf", 9.38, 20.73, 1.45, rot=90.0, w=1.00)
    add("filing_cabinet", 10.12, 23.12, 0.0, rot=-90.0)
    add("copier", 8.48, 21.05, 0.0, rot=0.0)
    # Área N-Centro (antes Cubículo 2): estación despejada de archivo, impresora y maceta (sin escritorio estorboso)
    add("filing_cabinet", 10.85, 23.15, 0.0, rot=-90.0)
    add("printer_cabinet", 11.65, 23.14, 0.0, rot=90.0)
    add("planter", 12.45, 22.90, 0.0, size=1.05)
    # Cubículo 3 (Control de Horas, NE): repisa en pared norte, archivador e impresora
    add("exec_desk", 14.55, 22.20, 0.0, rot=180.0, w=1.35, d=0.65, guest=False)
    add("pc_unit", 14.55, 22.20, 0.75, rot=180.0)
    add("bookshelf", 14.08, 23.27, 1.45, rot=-90.0, w=1.50)
    add("filing_cabinet", 15.12, 23.12, 0.0, rot=180.0)
    add("printer_cabinet", 15.15, 20.95, 0.0, rot=0.0)
    # Cubículo 4 (SW): escritorio separado de pared oeste (silla sin colisión), repisa en muro norte
    add("exec_desk", 9.05, 19.25, 0.0, rot=0.0, w=1.30, d=0.65, guest=False)
    add("pc_unit", 9.05, 19.25, 0.75, rot=0.0)
    add("bookshelf", 9.45, 20.27, 1.45, rot=-90.0, w=1.40)
    add("filing_cabinet", 8.34, 20.12, 0.0, rot=0.0)
    add("printer_cabinet", 8.35, 17.95, 0.0, rot=180.0)
    # Cubículo 5 (Admisión / Facturación, SE): pizarra lateral, archivador, copiadora e impresora
    add("exec_desk", 14.55, 19.25, 0.0, rot=180.0, w=1.30, d=0.65, guest=False)
    add("pc_unit", 14.55, 19.25, 0.75, rot=180.0)
    add("whiteboard", 13.95, 17.60, 1.50, rot=90.0, w=1.40, h=0.95)
    add("filing_cabinet", 15.12, 20.12, 0.0, rot=180.0)
    add("printer_cabinet", 13.48, 20.12, 0.0, rot=90.0)
    add("copier", 15.08, 17.98, 0.0, rot=180.0)

    # === 5. AULA GOLF (x=8.0..15.5, y=11.0..14.5, z=0.24) ===
    add("whiteboard", 8.10, 12.75, RAISED_Z + 1.50, rot=0.0, w=2.20, h=1.05)
    add("exec_desk", 9.35, 13.75, RAISED_Z, rot=0.0, w=1.15, d=0.58, guest=False)
    for rx in [10.45, 11.55, 12.65, 13.75]:
        for ry in [11.65, 12.75, 13.85]:
            add("student_desk", rx, ry, RAISED_Z, rot=180.0)  # mira al Oeste (-X)
    add("sign_3d", 15.60, 11.75, RAISED_Z + 2.55, rot=0.0, text="AULA GOLF")

    # === 6. SECRETARÍA DE JEFATURA AMPLIADA (x=8.0..12.0, y=7.0..11.0, z=0.24) ===
    add("corner_curved_desk", 8.08, 10.92, RAISED_Z, rot=0.0, radius=1.65, depth=0.62)
    add("pc_unit", 9.03, 9.97, RAISED_Z + 0.77, rot=-45.0)
    add("waiting_bench", 10.45, 10.66, RAISED_Z, rot=-90.0, seats=2)
    add("waiting_bench", 8.34, 8.58, RAISED_Z, rot=0.0, seats=2)
    add("planter", 8.45, 7.50, RAISED_Z, size=1.10)

    # === 7. JEFATURA (x=8.75..12.0 en sur, 8.0..12.0 en norte, y=0.0..7.0, z=0.24) ===
    add("wood_slats", 11.90, 3.50, RAISED_Z + 1.50, rot=180.0, w=6.40, h=3.00)
    add("exec_desk", 10.38, 1.85, RAISED_Z, rot=90.0, w=1.55, d=0.78, guest=2)
    add("pc_unit", 10.13, 1.85, RAISED_Z + 0.75, rot=90.0)
    add("bookshelf", 8.98, 3.20, RAISED_Z + 1.45, rot=0.0, w=1.60)
    add("flag_indoor", 9.20, 0.45, RAISED_Z, flag="venezuela")
    add("flag_indoor", 11.45, 0.45, RAISED_Z, flag="inac")
    add("sofa", 8.48, 6.00, RAISED_Z, rot=0.0, w=1.70, d=0.78)
    add("planter", 11.55, 5.45, RAISED_Z, size=1.15)
    # Baño privado de Jefatura (esquina SE de Secretaría, acceso exclusivo desde Jefatura)
    add("toilet_unit", 11.92, 7.65, RAISED_Z, rot=180.0)
    add("bath_vanity", 11.66, 8.32, RAISED_Z, rot=180.0, length=0.52, basins=1)

    # === 8. AULA INDIA (x=12.0..14.0, y=0.0..6.5, z=0.24) ===
    add("blue_stripe", 12.09, 3.25, RAISED_Z + 1.15, rot=0.0, w=6.20)
    add("blue_stripe", 13.91, 3.25, RAISED_Z + 1.25, rot=180.0, w=6.20)
    add("whiteboard", 13.00, 0.10, RAISED_Z + 1.50, rot=90.0, w=1.50, h=0.95)
    add("floating_bench", 13.67, 2.875, RAISED_Z + 0.75, rot=180.0, length=4.25, depth=0.50)
    for py in [1.30, 2.35, 3.40, 4.45]:
        add("pc_station_compact", 13.65, py, RAISED_Z, rot=0.0)

    # === 9. AULA HOTEL - AULA AVIÓN (x=14.0..20.0, y=0.0..6.5, z=0.24) ===
    add("whiteboard", 14.10, 3.00, RAISED_Z + 1.55, rot=0.0, w=4.20, h=1.40)
    add("exec_desk", 15.05, 1.00, RAISED_Z, rot=0.0, w=1.20, d=0.60, guest=False)
    for rx in [15.95, 17.00, 18.05, 19.10]:
        for ry in [0.95, 2.35, 3.75, 5.15]:
            add("student_desk", rx, ry, RAISED_Z, rot=180.0)  # mira al Oeste (-X)
    add("sign_3d", 14.82, 6.62, RAISED_Z + 2.40, rot=90.0, text="AULA HOTEL")

    # === 10. AULA NOVEMBER (x=20.0..26.5, y=0.0..6.5, acceso a z=0.24 y desnivel de 1 escalón abajo a z=0.06) ===
    add("whiteboard", 20.10, 3.00, RAISED_Z + 1.50, rot=0.0, w=3.20, h=1.15)
    add("exec_desk", 20.82, 0.90, RAISED_Z, rot=0.0, w=1.15, d=0.58, guest=False)
    add("blue_stripe", 23.25, 0.09, 0.06 + 1.15, rot=90.0, w=6.20)
    add("blue_stripe", 23.75, 6.41, 0.06 + 1.15, rot=-90.0, w=5.20)
    for rx in [22.10, 23.25, 24.40, 25.55]:
        for ry in [0.95, 2.35, 3.75, 5.15]:
            add("student_desk", rx, ry, 0.06, rot=180.0)  # mira al Oeste (-X) sobre piso inferior

    # === 11. AULA JULIETT (x=22.5..30.0, y=6.5..10.0, z=0.24) ===
    add("whiteboard", 29.90, 8.25, RAISED_Z + 1.50, rot=180.0, w=2.20, h=1.05)
    add("exec_desk", 28.65, 9.25, RAISED_Z, rot=180.0, w=1.15, d=0.58, guest=False)
    add("blue_stripe", 26.25, 6.59, RAISED_Z + 1.15, rot=90.0, w=7.20)
    add("blue_stripe", 26.25, 9.91, RAISED_Z + 1.15, rot=-90.0, w=7.20)
    for rx in [24.20, 25.30, 26.40, 27.50]:
        for ry in [7.20, 8.25, 9.30]:
            add("student_desk", rx, ry, RAISED_Z, rot=0.0)  # mira al Este (+X)

    # === 12. BAÑOS DAMAS Y CABALLEROS (x=19.25..25.75, y=10.0..14.5, z=0.0) ===
    # Damas (Oeste: x=19.25..22.5)
    add("bath_vanity", 22.12, 12.00, 0.0, rot=180.0, length=2.40, basins=3)
    for cy in [10.85, 11.95, 13.05]:
        add("wc_stall", 19.90, cy, 0.0, rot=0.0)
    # Caballeros (Este: x=22.5..25.75)
    add("bath_vanity", 22.88, 12.00, 0.0, rot=0.0, length=2.40, basins=3)
    for cy in [10.85, 11.95, 13.05]:
        add("wc_stall", 25.10, cy, 0.0, rot=180.0)
    add("urinal", 23.35, 10.22, 0.0, rot=90.0)
    add("urinal", 23.98, 10.22, 0.0, rot=90.0)

    # === 13. AULA KILO - AULA TALLER (x=21.0..26.0, y=17.5..20.5, z=0.0) ===
    add("whiteboard", 21.10, 19.00, 1.50, rot=0.0, w=2.00, h=1.00)
    add("workbench", 23.45, 18.85, 0.0, rot=90.0, length=2.40, depth=0.90)
    for sx in [22.85, 24.05]:
        add("workshop_stool", sx, 18.12, 0.0)
        add("workshop_stool", sx, 19.58, 0.0)
    add("tool_board", 23.50, 20.42, 0.0, rot=-90.0, w=2.60)
    add("metal_rack", 25.68, 18.85, 0.0, rot=180.0)
    add("sign_3d", 22.85, 17.40, 2.60, rot=-90.0, text="AULA KILO")

    # === 14. AULA LIMA (x=16.5..21.0, y=17.5..25.5, z=0.0) ===
    add("wood_slats", 16.59, 21.50, 1.50, rot=0.0, w=6.20, h=3.00)
    add("whiteboard", 18.75, 25.40, 1.50, rot=-90.0, w=2.60, h=1.10)
    add("exec_desk", 17.35, 24.25, 0.0, rot=-90.0, w=1.15, d=0.58, guest=False)
    for rx in [17.35, 18.75, 20.15]:
        for ry in [19.15, 20.35, 21.55, 22.75]:
            add("student_desk", rx, ry, 0.0, rot=90.0)

    # === 15. AULA MIKE - LAB COMPUTACIÓN (x=21.0..26.0, y=20.5..26.5, z=0.0) ===
    add("accent_wall", 21.09, 23.00, 1.52, rot=0.0, w=4.80, h=3.04, mat="blue_aviation")
    add("projection_screen", 21.17, 23.45, 1.65, rot=0.0, w=3.20, h=1.65)
    add("projector", 23.60, 23.45, 2.72, rot=0.0)
    add("wood_slats", 23.50, 20.59, 1.50, rot=90.0, w=4.40, h=3.00)
    # Escritorio del profesor con PC al frente (esquina SW, mirando hacia los estudiantes)
    add("exec_desk", 21.98, 21.25, 0.0, rot=0.0, w=1.20, d=0.58, guest=False)
    add("pc_unit", 22.02, 21.25, 0.75, rot=0.0)
    for rx in [22.90, 24.05, 25.20]:
        for ry in [22.15, 23.22, 24.29, 25.36]:
            add("pc_desk", rx, ry, 0.0, rot=180.0)

    # === 16. CUARTO DE SERVICIO (x=24.5..26.0, y=14.5..16.5, z=0.0) ===
    add("utility_sink", 25.60, 16.05, 0.0, rot=180.0)
    add("metal_rack", 25.68, 15.10, 0.0, rot=180.0)

    # === BAÑOS Y DUCHAS NORTE (x=17.0..20.5, y=28.0..35.0, z=0.0) ===
    for sx in [17.61, 18.76, 19.90]:
        add("shower_set", sx, 34.80, 0.0, rot=-90.0)
    add("toilet_unit", 17.35, 31.25, 0.0, rot=0.0)
    add("toilet_unit", 17.35, 29.95, 0.0, rot=0.0)
    add("toilet_unit", 17.35, 28.65, 0.0, rot=0.0)
    add("bench_simple", 17.32, 32.52, 0.0, w=0.38, d=0.95)
    add("bench_simple", 20.20, 31.65, 0.0, w=0.45, d=2.00)
    add("bath_vanity", 20.16, 29.00, 0.0, rot=180.0, length=1.80, basins=2)

    # === HALL SUR / PASILLO CENTRAL ===
    add("logo_wall", 19.16, 12.25, 2.15, rot=180.0, logo="IUAC", w=2.20, h=1.48)
    add("planter", 12.55, 9.20, RAISED_Z, size=1.10)

    # === 17. AUDITORIO NORTE (desplazado +2.0 m: x=-3.0..17.0, y=29.0..37.0, z=0.0) ===
    # Tarima/escenario de lado a lado (y=29.08..36.92, h=0.65m) y 4 peldaños frontales pegados al muro sur
    add("tarima", 15.39, 33.00, 0.0, rot=0.0, w=3.06, d=7.83, h=0.65)
    add("tarima", 12.87, 29.66, 0.0, rot=0.0, w=0.28, d=1.13, h=0.13)
    add("tarima", 13.15, 29.66, 0.0, rot=0.0, w=0.28, d=1.13, h=0.26)
    add("tarima", 13.43, 29.66, 0.0, rot=0.0, w=0.28, d=1.13, h=0.39)
    add("tarima", 13.71, 29.66, 0.0, rot=0.0, w=0.28, d=1.13, h=0.52)
    # Fondo de escenario al Este: muro azul aviación, pantalla panorámica, banderas y podio
    add("accent_wall", 16.90, 33.00, 1.85, rot=180.0, w=5.60, h=2.40, mat="blue_aviation")
    add("wood_slats", 16.89, 29.64, 1.85, rot=180.0, w=1.08, h=2.40)
    add("wood_slats", 16.89, 36.36, 1.85, rot=180.0, w=1.08, h=2.40)
    add("podium", 14.35, 31.35, 0.65, rot=180.0)
    # 10 filas x 10 butacas (100 puestos) en dos bloques simétricos de 5 con pasillo central (y=33.00)
    for rx in [-1.10, 0.25, 1.60, 2.95, 4.30, 5.65, 7.00, 8.35, 9.70, 11.05]:
        add("auditorium_row", rx, 31.35, 0.0, rot=0.0, seats=5)
        add("auditorium_row", rx, 34.65, 0.0, rot=0.0, seats=5)
    # Listones acústicos en muro norte y oeste del auditorio + señal sobre acceso doble (x=2.25)
    add("wood_slats", 5.00, 36.90, 1.55, rot=-90.0, w=13.80, h=2.90)
    add("wood_slats", -2.90, 33.00, 1.55, rot=0.0, w=6.80, h=2.90)
    add("sign_3d", 2.25, 28.88, 2.55, rot=-90.0, text="AUDITORIO")

    # === 18. BAÑOS NW ALARGADOS JUNTO AL PASILLO ENSANCHADO (x=-3.0..1.0, y=24.5..29.0, z=0.0) ===
    add("wc_stall", -2.30, 25.25, 0.0, rot=0.0)
    add("wc_stall", -2.30, 26.55, 0.0, rot=0.0)
    add("wc_stall", -2.30, 27.85, 0.0, rot=0.0)
    add("bath_vanity", -0.25, 24.85, 0.0, rot=90.0, length=2.10, basins=3)
    add("sign_3d", 1.12, 27.42, 2.42, rot=0.0, text="BAÑOS")

    return {
        "meta": {
            "project": "IUAC Núcleo Oriente - Planta Baja (RAO)",
            "units": "meters",
            "total_area_m2": 576.50,
            "wall_height_m": WALL_H,
            "atrium_height_m": ATRIUM_H,
            "raised_south_z_m": RAISED_Z,
        },
        "zones": zones,
        "slabs": slabs,
        "stairs_ramps": stairs_ramps,
        "walls": walls,
        "ceilings": ceilings,
        "unavailable_roofs": [
            {"id": "unavail_cma_foxtrot", "x1": -3.0, "y1": 4.5, "x2": 3.5, "y2": 19.0, "z": WALL_H + 0.02, "label": ""},
            {"id": "unavail_caf_ban_nw", "x1": -3.0, "y1": 20.5, "x2": 1.0, "y2": 29.0, "z": WALL_H + 0.02, "label": ""},
            {"id": "unavail_inac", "x1": 3.5, "y1": 23.5, "x2": 15.5, "y2": 29.0, "z": WALL_H + 0.02, "label": ""},
            {"id": "unavail_inac_nook", "x1": 15.5, "y1": 28.0, "x2": 17.0, "y2": 29.0, "z": WALL_H + 0.02, "label": ""},
        ],
        "exterior": exterior,
        "furniture": furniture,
    }


def slice_wall_boxes(w: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """
    Convierte un muro con vanos en cajas ortogonales exactas (muros sólidos,
    vidrios, marcos y hojas de puerta) sin superposiciones ni booleanos frágiles.
    """
    import math

    x1, y1, x2, y2 = w["x1"], w["y1"], w["x2"], w["y2"]
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    if L < 1e-6:
        return {"wall_boxes": [], "glass_boxes": [], "frame_boxes": [], "door_leaves": []}

    ux, uy = dx / L, dy / L
    angle_rad = math.atan2(dy, dx)
    t = w["t"]
    zb = w["z_base"]
    h = w["h"]

    # Ordenar vanos por coordenada s a lo largo del muro
    openings = sorted(w.get("openings", []), key=lambda o: o["s1"])

    wall_boxes: List[Dict[str, Any]] = []
    glass_boxes: List[Dict[str, Any]] = []
    frame_boxes: List[Dict[str, Any]] = []
    door_leaves: List[Dict[str, Any]] = []
    oval_windows: List[Dict[str, Any]] = []

    def make_box(s_a: float, s_b: float, z_a: float, z_b: float, thick: float, mat: str) -> Dict[str, Any]:
        sc = 0.5 * (s_a + s_b)
        return {
            "cx": x1 + ux * sc,
            "cy": y1 + uy * sc,
            "cz": zb + 0.5 * (z_a + z_b),
            "length": max(0.01, s_b - s_a),
            "thick": thick,
            "height": max(0.01, z_b - z_a),
            "rot_z": angle_rad,
            "mat": mat,
        }

    # Extensión en extremos del muro para encuentros limpios en esquinas
    s_cursor = -(t / 2.0) if w.get("ext1", True) else 0.0
    s_end_limit = L + (t / 2.0 if w.get("ext2", True) else 0.0)

    for op in openings:
        s1 = max(0.0, op["s1"])
        s2 = min(L, op["s2"])
        z1 = max(0.0, op["z1"])
        z2 = min(h, op["z2"])
        open_top = min(h, op.get("transom_z2") or z2)

        if s1 > s_cursor + 1e-4:
            wall_boxes.append(make_box(s_cursor, s1, 0.0, h, t, w["mat"]))

        # Antepecho bajo vano
        if z1 > 0.02:
            wall_boxes.append(make_box(s1, s2, 0.0, z1, t, w["mat"]))
        # Dintel sobre vano (o sobre montante superior de puerta vidriada)
        if open_top < h - 0.02:
            wall_boxes.append(make_box(s1, s2, open_top, h, t, w["mat"]))

        op_w = s2 - s1
        op_h = z2 - z1

        if op["type"] == "window":
            kind = op["kind"]
            if kind == "pass_through":
                pass
            elif kind == "fuselage_windows":
                # Ventanillas ovaladas tipo avión distribuidas con pilar sólido entre ellas
                n_win = max(2, op.get("mullions", 9) + 1)
                step = op_w / n_win
                win_w = step * 0.64
                ext_mat_w = w.get("ext_mat", w["mat"])
                spandrel_ext_mat = "wall_white_pure" if ext_mat_w == "fuselage" else ext_mat_w
                for i in range(n_win):
                    ws1 = s1 + i * step
                    ws2 = ws1 + win_w
                    if i > 0:
                        wall_boxes.append(make_box(ws1 - (step - win_w), ws1, z1, z2, t, w["mat"]))
                    sm = 0.5 * (ws1 + ws2)
                    oval_windows.append({
                        "cx": x1 + ux * sm,
                        "cy": y1 + uy * sm,
                        "cz": 0.5 * (z1 + z2),
                        "w": win_w,
                        "h": z2 - z1,
                        "thick": t,
                        "rot_z": angle_rad,
                        "mat": w["mat"],
                        "ext_mat": spandrel_ext_mat,
                        "ext_dir": w.get("ext_dir"),
                    })
                last_end = s1 + (n_win - 1) * step + win_w
                if s2 > last_end + 0.01:
                    wall_boxes.append(make_box(last_end, s2, z1, z2, t, w["mat"]))
            else:
                # Ventana estándar o storefront con marco negro mate
                frame_mat = "alu_black"
                frame_boxes.append(make_box(s1, s2, z1, z1 + 0.045, t + 0.01, frame_mat))
                frame_boxes.append(make_box(s1, s2, z2 - 0.045, z2, t + 0.01, frame_mat))
                frame_boxes.append(make_box(s1, s1 + 0.045, z1, z2, t + 0.01, frame_mat))
                frame_boxes.append(make_box(s2 - 0.045, s2, z1, z2, t + 0.01, frame_mat))
                mullions = op.get("mullions", 0)
                for m in range(1, mullions + 1):
                    ms = s1 + m * (op_w / (mullions + 1))
                    frame_boxes.append(make_box(ms - 0.022, ms + 0.022, z1, z2, t + 0.005, frame_mat))
                glass_mat = "glass_storefront" if kind == "exterior_storefront_glass" else "glass_clear"
                glass_boxes.append(make_box(s1 + 0.045, s2 - 0.045, z1 + 0.045, z2 - 0.045, 0.025, glass_mat))

        elif op["type"] == "door":
            kind = op["kind"]
            frame_mat = "alu_black" if kind in ("glass_door", "double_glass_door", "storefront_double_door", "black_door", "frosted_door") else "wood_oak"
            frame_boxes.append(make_box(s1, s1 + 0.045, z1, open_top, t + 0.015, frame_mat))
            frame_boxes.append(make_box(s2 - 0.045, s2, z1, open_top, t + 0.015, frame_mat))
            frame_boxes.append(make_box(s1, s2, open_top - 0.045, open_top, t + 0.015, frame_mat))
            if open_top > z2 + 0.06:
                mid_s = 0.5 * (s1 + s2)
                frame_boxes.append(make_box(s1, s2, z2 - 0.035, z2 + 0.035, t + 0.015, frame_mat))
                frame_boxes.append(make_box(mid_s - 0.022, mid_s + 0.022, z2 + 0.035, open_top - 0.045, t + 0.01, frame_mat))
                glass_boxes.append(make_box(s1 + 0.045, s2 - 0.045, z2 + 0.035, open_top - 0.045, 0.025, "glass_storefront"))

            if kind in ("double_glass_door", "storefront_double_door"):
                half_w = (op_w - 0.09) / 2.0
                leaf_kind = "storefront_door" if kind == "storefront_double_door" else "glass_door"
                for side in (-1, 1):
                    hinge_s = s1 + 0.045 if side == -1 else s2 - 0.045
                    hx = x1 + ux * hinge_s
                    hy = y1 + uy * hinge_s
                    leaf_dir = 1 if side == -1 else -1
                    ang = angle_rad + side * math.radians(op.get("open_angle", 30.0))
                    door_leaves.append({
                        "hx": hx,
                        "hy": hy,
                        "hz": zb + z1,
                        "w": half_w,
                        "h": op_h - 0.05,
                        "t": 0.045,
                        "rot_z": ang,
                        "dir": leaf_dir,
                        "kind": leaf_kind,
                    })
            else:
                hinge_s = s1 + 0.045 if op.get("hinge", "start") == "start" else s2 - 0.045
                leaf_dir = 1 if op.get("hinge", "start") == "start" else -1
                swing_s = op.get("swing_sign", 1)
                oa = 0.0 if kind == "closed_door" else op.get("open_angle", 42.0)
                ang = angle_rad + swing_s * leaf_dir * math.radians(oa)
                door_leaves.append({
                    "hx": x1 + ux * hinge_s,
                    "hy": y1 + uy * hinge_s,
                    "hz": zb + z1,
                    "w": op_w - 0.09,
                    "h": op_h - 0.05,
                    "t": 0.045,
                    "rot_z": ang,
                    "dir": leaf_dir,
                    "kind": kind,
                })

        s_cursor = max(s_cursor, s2)

    if s_end_limit > s_cursor + 1e-4:
        wall_boxes.append(make_box(s_cursor, s_end_limit, 0.0, h, t, w["mat"]))

    # Revestimiento exterior / cara opuesta cuando ext_mat difiere de mat
    ext_boxes: List[Dict[str, Any]] = []
    ext_mat = w.get("ext_mat", w["mat"])
    ext_dir = w.get("ext_dir")
    if ext_mat != w["mat"] and ext_dir:
        dir_map = {"+X": (1.0, 0.0), "-X": (-1.0, 0.0), "+Y": (0.0, 1.0), "-Y": (0.0, -1.0)}
        dx_d, dy_d = dir_map[ext_dir]
        off_mag = t / 2.0 + 0.008
        for wb in wall_boxes:
            if ext_mat == "fuselage":
                wb_bot = wb["cz"] - wb["height"] / 2.0
                wb_top = wb["cz"] + wb["height"] / 2.0
                z_split1 = zb + 0.78
                z_s1a, z_s1b = zb + 0.82, zb + 0.87
                z_s2a, z_s2b = zb + 0.91, zb + 0.96
                z_s3a, z_s3b = zb + 1.00, zb + 1.05
                bands = [
                    (wb_bot, min(wb_top, z_split1), "blue_aviation"),
                    (max(wb_bot, z_split1), min(wb_top, z_s1a), "wall_white_pure"),
                    (max(wb_bot, z_s1a), min(wb_top, z_s1b), "blue_aviation"),
                    (max(wb_bot, z_s1b), min(wb_top, z_s2a), "wall_white_pure"),
                    (max(wb_bot, z_s2a), min(wb_top, z_s2b), "blue_aviation"),
                    (max(wb_bot, z_s2b), min(wb_top, z_s3a), "wall_white_pure"),
                    (max(wb_bot, z_s3a), min(wb_top, z_s3b), "blue_aviation"),
                    (max(wb_bot, z_s3b), wb_top, "wall_white_pure"),
                ]
                for za, zb_s, cmat in bands:
                    if zb_s > za + 0.008:
                        ext_boxes.append({
                            "cx": wb["cx"] + dx_d * off_mag,
                            "cy": wb["cy"] + dy_d * off_mag,
                            "cz": 0.5 * (za + zb_s),
                            "length": wb["length"],
                            "thick": 0.016,
                            "height": zb_s - za,
                            "rot_z": wb["rot_z"],
                            "mat": cmat,
                        })
            else:
                ext_boxes.append({
                    "cx": wb["cx"] + dx_d * off_mag,
                    "cy": wb["cy"] + dy_d * off_mag,
                    "cz": wb["cz"],
                    "length": wb["length"],
                    "thick": 0.016,
                    "height": wb["height"],
                    "rot_z": wb["rot_z"],
                    "mat": ext_mat,
                })

    return {
        "wall_boxes": wall_boxes,
        "ext_boxes": ext_boxes,
        "glass_boxes": glass_boxes,
        "frame_boxes": frame_boxes,
        "door_leaves": door_leaves,
        "oval_windows": oval_windows,
    }


if __name__ == "__main__":
    spec = build_rao_spec()
    out_json = Path(__file__).resolve().parent.parent.parent / "01_Entregables y Finales" / "Vista_3D_RAO" / "rao_3d_spec.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")

    total_wb = total_gb = total_fb = total_dl = 0
    for w in spec["walls"]:
        s = slice_wall_boxes(w)
        total_wb += len(s["wall_boxes"])
        total_gb += len(s["glass_boxes"])
        total_fb += len(s["frame_boxes"])
        total_dl += len(s["door_leaves"])

    print(f"Spec generada: {out_json}")
    print(f"Zonas: {len(spec['zones'])}, Losas: {len(spec['slabs'])}, Muros: {len(spec['walls'])}")
    print(f"Cajas de muro: {total_wb}, Vidrios: {total_gb}, Marcos: {total_fb}, Hojas de puerta: {total_dl}")
    print(f"Elementos de mobiliario: {len(spec['furniture'])}")
