"""
scripts/planta_alta_3d_spec.py

Especificación arquitectónica y de mobiliario 3D (Fuente Única de Verdad)
IUAC Núcleo Oriente — Planta Alta del Terminal Nacional (Áreas Recuperadas y Ocupadas)

Sistema de coordenadas idéntico 1:1 a `03_Recursos y Scripts/Scripts/exportar_lamina_planta_alta.py`:
  - X: Oeste (-20.00) -> Este (+9.40)
  - Y: Sur (-8.00, Fachada Aulas Alfa/Bravo y Escalera Principal) -> Norte (+23.0933, Vestíbulo Norte)
  - Z: Vertical hacia arriba (0.00 nivel principal Planta Alta; -2.16 arranque Escalera Principal)
"""
from __future__ import annotations

import math
from typing import Any, Dict, List

W = 0.15               # Espesor estándar de muros interiores y perimetrales
WALL_H = 3.20          # Altura estructural de alas de techo medio (cubierta exterior 3.10..3.24 m)
HIGH_WALL_H = 3.85     # Altura estructural de espina principal alta (cubierta exterior 3.76..3.92 m)
TOWER_STAIR_WALL_H = 4.80  # Altura estructural del cubo de Escalera a Torre Antigua (cubierta 4.66..4.82 m)
CEIL_Z = 3.06          # Referencia heredada
CEIL_HIGH = 3.70       # Escalera Principal, Pasillo Principal, Pasillo Oeste, Coordinación Académica (fotos 05, 17, 19)
CEIL_JEF = 2.32        # Oficina Jefatura de Núcleo — cielorraso modular bajo (foto 03)
CEIL_BANO = 2.95       # Baño de Uso Múltiple — losa lisa (2.60 m cerámica + 0.35 m pintura, foto 20)
CEIL_AB = 2.50         # Aula Alfa, Pasillo A/B y Aula Bravo — cielorraso modular sobre tabique crema (fotos 06–09)
CEIL_CHARLIE = 2.60    # Aula Charlie — cielorraso modular (fotos 10–11)
CEIL_P12 = 2.95        # Pasillo a Torre Antigua — losa lisa escalonada bajo Pasillo Principal (foto 18)
CEIL_DEP1 = 3.05       # Depósito 1 (Sur) — losa lisa alta sin falso techo (foto 21)
CEIL_DEP2 = 2.48       # Depósito 2 (Norte) — cielorraso modular (foto 22)
CEIL_ESC_TORRE = 4.65  # Escalera Intermedia a Torre Antigua — techo sobre tramo superior Z=3.06 m
CEIL_VEST_N = 2.42     # Vestíbulo Norte (Pasillo Delta/Eco) — cielorraso modular bajo (fotos 16, 18)
CEIL_DELTA = 2.68      # Aula Delta — cielorraso modular (fotos 12–13)
CEIL_ECO = 2.46        # Aula Eco — cielorraso modular bajo sobre puerta nogal 2.10 m (fotos 14–15)
DOOR_H = 2.10          # Altura estándar de puertas individuales (holgura limpia bajo 2.32 m y 2.42 m)
DOUBLE_DOOR_H = 2.22   # Altura de puertas dobles de pasillo (holgura limpia bajo Vestíbulo Norte 2.42 m)
Y_VEST_TOP = 19.05 + (12.13 / 3.00)  # 23.093333 m (remate norte del vestíbulo)
PB_Z = -4.48           # Nivel de piso terminado de Planta Baja (arranque Tramo 1 Escalera Principal)
LAND_Z = -2.24         # Nivel del descanso intermedio acristalado Sur de Escalera Principal


def _wall(
    wid: str,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    t: float = W,
    z_base: float = 0.0,
    h: float = WALL_H,
    mat: str = "wall_white",
    openings: List[Dict[str, Any]] | None = None,
    rodapie_left: bool = True,
    rodapie_right: bool = True,
    is_exterior: bool = False,
    ext_side: str | None = None,
    corridor_side: str | None = None,
) -> Dict[str, Any]:
    """
    Define un muro recto a lo largo de su línea central (x1, y1) -> (x2, y2).
    Las aberturas usan distancia longitudinal s1..s2 desde (x1, y1).
    left = normal (+90° desde dirección), right = normal (-90° desde dirección).
    """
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
        "openings": openings or [],
        "rodapie_left": rodapie_left,
        "rodapie_right": rodapie_right,
        "is_exterior": is_exterior,
        "ext_side": ext_side,
        "corridor_side": corridor_side,
    }


def _door(
    s1: float,
    s2: float,
    kind: str = "white",
    z1: float = 0.0,
    z2: float = DOOR_H,
    hinge: str = "start",
    swing_sign: int = 1,
    open_angle: float = 35.0,
    label: str = "",
) -> Dict[str, Any]:
    """
    Puerta individual o cerrada.
    kind: 'wood', 'white', 'dark', 'glass_clear', 'closed_white', 'closed_dark'
    hinge: 'start' (en s1) o 'end' (en s2)
    swing_sign: +1 abre hacia la normal izquierda (+90°), -1 hacia la derecha (-90°)
    """
    return {
        "type": "door",
        "kind": kind,
        "s1": s1,
        "s2": s2,
        "z1": z1,
        "z2": z2,
        "hinge": hinge,
        "swing_sign": swing_sign,
        "open_angle": open_angle,
        "label": label,
    }


def _double_door(
    s1: float,
    s2: float,
    kind: str = "wood",
    z1: float = 0.0,
    z2: float = DOUBLE_DOOR_H,
    swing_sign: int = 1,
    open_angle: float = 78.0,
    label: str = "",
) -> Dict[str, Any]:
    return {
        "type": "double_door",
        "kind": kind,
        "s1": s1,
        "s2": s2,
        "z1": z1,
        "z2": z2,
        "swing_sign": swing_sign,
        "open_angle": open_angle,
        "label": label,
    }


def _window(
    s1: float,
    s2: float,
    z1: float = 1.00,
    z2: float = 2.35,
    kind: str = "glass_clear",
    mullions: int = 2,
) -> Dict[str, Any]:
    return {
        "type": "window",
        "kind": kind,  # 'glass_clear', 'glass_frosted', 'glass_stair_blue'
        "s1": s1,
        "s2": s2,
        "z1": z1,
        "z2": z2,
        "mullions": mullions,
    }


def _louver(
    s1: float,
    s2: float,
    z1: float = 2.34,
    z2: float = 2.80,
    slats: int = 6,
) -> Dict[str, Any]:
    return {
        "type": "louver",
        "s1": s1,
        "s2": s2,
        "z1": z1,
        "z2": z2,
        "slats": slats,
    }


def build_planta_alta_spec() -> Dict[str, Any]:
    # ------------------------------------------------------------------
    # 1. PISOS (losas sin solapamiento coplanar, mapeados según fotos reales)
    # ------------------------------------------------------------------
    floors: List[Dict[str, Any]] = [
        # Pasillos Principales (Terrazo beige-crema, fotos 17, 18, 22)
        {"id": "fl_pasillo_principal", "x1": -20.00, "y1": -3.00, "x2": 4.80,   "y2": 0.00,       "z": 0.00, "thick": 0.22, "mat": "terrazzo_pasillo"},
        {"id": "fl_pasillo_oeste",     "x1": -15.50, "y1": 0.00,  "x2": -14.10, "y2": 13.00,      "z": 0.00, "thick": 0.22, "mat": "terrazzo_pasillo"},
        {"id": "fl_pasillo_12",        "x1": 0.00,   "y1": 0.00,  "x2": 3.00,   "y2": 19.05,      "z": 0.00, "thick": 0.22, "mat": "terrazzo_pasillo"},
        {"id": "fl_depositos",         "x1": 3.00,   "y1": 10.15, "x2": 7.30,   "y2": 15.55,      "z": 0.00, "thick": 0.22, "mat": "terrazzo_pasillo"},
        # Aulas, Oficinas y Vestíbulos interiores (Cerámica beige clara, fotos 03-16)
        {"id": "fl_pasillo_ab",        "x1": -8.15,  "y1": -8.00, "x2": -6.65,  "y2": -3.00,      "z": 0.00, "thick": 0.22, "mat": "ceramica_aula"},
        {"id": "fl_vestibulo_norte",   "x1": 0.00,   "y1": 19.05, "x2": 3.00,   "y2": Y_VEST_TOP, "z": 0.00, "thick": 0.22, "mat": "ceramica_aula"},
        {"id": "fl_jefatura",          "x1": -20.00, "y1": -5.80, "x2": -18.00, "y2": -3.00,      "z": 0.00, "thick": 0.22, "mat": "ceramica_aula"},
        {"id": "fl_coordinacion",      "x1": -20.00, "y1": 0.00,  "x2": -15.50, "y2": 4.00,       "z": 0.00, "thick": 0.22, "mat": "ceramica_aula"},
        {"id": "fl_alfa",              "x1": -13.95, "y1": -8.00, "x2": -8.15,  "y2": -3.00,      "z": 0.00, "thick": 0.22, "mat": "ceramica_aula"},
        {"id": "fl_bravo",             "x1": -6.65,  "y1": -8.00, "x2": -0.15,  "y2": -3.00,      "z": 0.00, "thick": 0.22, "mat": "ceramica_aula"},
        {"id": "fl_charlie",           "x1": 3.00,   "y1": 0.00,  "x2": 9.40,   "y2": 3.60,       "z": 0.00, "thick": 0.22, "mat": "ceramica_aula"},
        {"id": "fl_delta",             "x1": 3.00,   "y1": 19.05, "x2": 6.70,   "y2": 23.00,      "z": 0.00, "thick": 0.22, "mat": "ceramica_aula"},
        {"id": "fl_eco",               "x1": -14.00, "y1": 17.90, "x2": 0.00,   "y2": 23.00,      "z": 0.00, "thick": 0.22, "mat": "ceramica_aula"},
        # Baño de Uso Múltiple (Baldosa rectangular beige-marrón claro, foto 20)
        {"id": "fl_bano",              "x1": -16.50, "y1": -5.80, "x2": -14.60, "y2": -3.00,      "z": 0.00, "thick": 0.22, "mat": "piso_bano"},
        # Escaleras (Granito gris claro, foto 25)
        {"id": "fl_escalera_torre",    "x1": 3.00,   "y1": 15.55, "x2": 6.70,   "y2": 19.05,      "z": 0.00, "thick": 0.22, "mat": "granite"},
        # Áreas de Descanso, Patio Central y Cubiertas Técnicas (Concreto exterior 2K BK)
        {"id": "fl_descanso_1",        "x1": 3.00,   "y1": 3.60,  "x2": 6.20,   "y2": 10.15,      "z": 0.00, "thick": 0.22, "mat": "concreto_ext"},
        {"id": "fl_descanso_2",        "x1": -14.10, "y1": 15.90, "x2": 0.00,   "y2": 17.90,      "z": 0.00, "thick": 0.22, "mat": "concreto_ext"},
        {"id": "fl_zona_noroeste",     "x1": -18.00, "y1": 4.00,  "x2": -15.50, "y2": 13.00,      "z": 0.00, "thick": 0.22, "mat": "concreto_ext"},
        {"id": "fl_patio_central",     "x1": -14.10, "y1": 0.00,  "x2": 0.00,   "y2": 15.90,      "z": -0.35,"thick": 0.25, "mat": "concreto_ext"},
        {"id": "fl_clausurada_se",     "x1": 4.80,   "y1": -3.00, "x2": 9.40,   "y2": 0.00,       "z": 0.00, "thick": 0.22, "mat": "concreto_ext"},
        {"id": "fl_tecnica_este",      "x1": 6.20,   "y1": 3.60,  "x2": 9.40,   "y2": 10.15,      "z": 0.00, "thick": 0.22, "mat": "concreto_ext"},
    ]

    # ------------------------------------------------------------------
    # 2. CIELORRASOS INTERIORES (Alturas diferenciadas medidas de las 25 fotos reales)
    #    Cada losa interior permanece contenida dentro de las líneas centrales de sus muros
    #    para no atravesar fachadas exteriores al bajar por debajo de la cubierta estructural.
    # ------------------------------------------------------------------
    ceilings: List[Dict[str, Any]] = [
        # Espina Principal Alta (losa estructural lisa a Z = 3.70 m)
        {"id": "cl_pasillo_principal", "x1": -20.00, "y1": -3.075, "x2": 3.00,   "y2": 0.075,           "z": CEIL_HIGH,      "mat": "smooth"},
        {"id": "cl_pasillo_princ_e",   "x1": 3.00,   "y1": -3.075, "x2": 4.725,  "y2": -0.075,          "z": CEIL_HIGH,      "mat": "smooth"},
        {"id": "cl_pasillo_oeste",     "x1": -15.50, "y1": 0.075,  "x2": -14.025,"y2": 13.075,          "z": CEIL_HIGH,      "mat": "smooth"},
        {"id": "cl_coordinacion",      "x1": -20.00, "y1": 0.075,  "x2": -15.575,"y2": 4.075,           "z": CEIL_HIGH,      "mat": "smooth"},
        {"id": "cl_escalera_princ",    "x1": -0.075, "y1": -8.00,  "x2": 3.075,  "y2": -3.075,          "z": CEIL_HIGH,      "mat": "smooth"},
        # Alas Sur y Administración (bajo cubierta media 3.10..3.24 m)
        {"id": "cl_jefatura",          "x1": -20.00, "y1": -5.80,  "x2": -17.925,"y2": -3.075,          "z": CEIL_JEF,       "mat": "modular"},
        {"id": "cl_bano",              "x1": -16.575,"y1": -5.80,  "x2": -14.525,"y2": -3.075,          "z": CEIL_BANO,      "mat": "smooth"},
        {"id": "cl_alfa_ab_bravo",     "x1": -13.95, "y1": -8.00,  "x2": -0.075, "y2": -3.075,          "z": CEIL_AB,        "mat": "modular"},
        # Ala Este y Norte (escalonamiento 3.70 -> 2.95 -> 2.42 m, foto 18)
        {"id": "cl_charlie",           "x1": 2.925,  "y1": -0.075, "x2": 9.475,  "y2": 3.675,           "z": CEIL_CHARLIE,   "mat": "modular"},
        {"id": "cl_pasillo_12",        "x1": -0.075, "y1": 0.075,  "x2": 2.925,  "y2": 18.975,          "z": CEIL_P12,       "mat": "smooth"},
        {"id": "cl_deposito_1",        "x1": 2.925,  "y1": 10.075, "x2": 7.375,  "y2": 12.85,           "z": CEIL_DEP1,      "mat": "dark_dep1"},
        {"id": "cl_deposito_2",        "x1": 2.925,  "y1": 12.85,  "x2": 7.375,  "y2": 15.625,          "z": CEIL_DEP2,      "mat": "modular"},
        {"id": "cl_escalera_torre",    "x1": 2.925,  "y1": 15.625, "x2": 6.775,  "y2": 18.975,          "z": CEIL_ESC_TORRE, "mat": "smooth"},
        {"id": "cl_vestibulo_norte",   "x1": -0.075, "y1": 18.975, "x2": 3.075,  "y2": Y_VEST_TOP+0.075,"z": CEIL_VEST_N,    "mat": "modular"},
        {"id": "cl_delta",             "x1": 3.075,  "y1": 18.975, "x2": 6.775,  "y2": 23.075,          "z": CEIL_DELTA,     "mat": "modular"},
        {"id": "cl_eco",               "x1": -14.075,"y1": 17.825, "x2": -0.075, "y2": 23.075,          "z": CEIL_ECO,       "mat": "modular"},
    ]

    # ------------------------------------------------------------------
    # 2B. CUBIERTA EXTERIOR ESTRUCTURAL ESCALONADA (PA_Cubierta_Exterior)
    #     3 niveles reales de azotea apoyados justo sobre el remate de sus muros (cero coplanaridad):
    #       - Espina Principal Alta:  Z = 3.85..3.93 m (+ pretil 0.16 m)
    #       - Alas Medias:            Z = 3.20..3.28 m (+ pretil 0.14 m)
    #       - Cubo Escalera Torre:    Z = 4.80..4.88 m (+ pretil 0.14 m)
    #     Patio Central, Descanso 1, Descanso 2, Zona Noroeste y Técnica Este quedan abiertos al cielo.
    #     parapet_edges: lista de lados ('N','S','E','W') o segmentos ('W', lo, hi) con borde libre exterior.
    # ------------------------------------------------------------------
    exterior_roofs: List[Dict[str, Any]] = [
        # --- NIVEL ALTO (3.85..3.93 m) ---
        {
            "id": "roof_pasillo_princ",
            "x1": -20.15, "y1": -3.15, "x2": 3.00, "y2": 0.15,
            "z_bot": HIGH_WALL_H, "z_top": HIGH_WALL_H + 0.08, "parapet_h": 0.16,
            "parapet_edges": ["W", ("N", -13.95, 3.00), ("S", -20.15, -0.15), ("E", 0.00, 0.15)],
        },
        {
            "id": "roof_pasillo_princ_e",
            "x1": 3.00, "y1": -3.15, "x2": 4.80, "y2": 0.00,
            "z_bot": HIGH_WALL_H, "z_top": HIGH_WALL_H + 0.08, "parapet_h": 0.16,
            "parapet_edges": ["N", "S", "E"],
        },
        {
            "id": "roof_coordinacion",
            "x1": -20.15, "y1": 0.15, "x2": -15.50, "y2": 4.15,
            "z_bot": HIGH_WALL_H, "z_top": HIGH_WALL_H + 0.08, "parapet_h": 0.16,
            "parapet_edges": ["N", "W"],
        },
        {
            "id": "roof_pasillo_oeste",
            "x1": -15.50, "y1": 0.15, "x2": -13.95, "y2": 13.15,
            "z_bot": HIGH_WALL_H, "z_top": HIGH_WALL_H + 0.08, "parapet_h": 0.16,
            "parapet_edges": ["N", "E", ("W", 4.15, 13.15)],
        },
        {
            "id": "roof_escalera_princ",
            "x1": -0.15, "y1": -8.00, "x2": 3.15, "y2": -3.15,
            "z_bot": HIGH_WALL_H, "z_top": HIGH_WALL_H + 0.08, "parapet_h": 0.16,
            "parapet_edges": ["W", "E"],
        },
        # --- NIVEL MEDIO (3.20..3.28 m) ---
        {
            "id": "roof_jefatura_bano",
            "x1": -20.15, "y1": -5.95, "x2": -14.10, "y2": -3.15,
            "z_bot": WALL_H, "z_top": WALL_H + 0.08, "parapet_h": 0.14,
            "parapet_edges": ["S", "W"],
        },
        {
            "id": "roof_alfa_ab_bravo",
            "x1": -14.10, "y1": -8.15, "x2": -0.15, "y2": -3.15,
            "z_bot": WALL_H, "z_top": WALL_H + 0.08, "parapet_h": 0.14,
            "parapet_edges": ["S", ("W", -8.15, -5.95)],
        },
        {
            "id": "roof_clausurada_se",
            "x1": 4.80, "y1": -3.15, "x2": 9.55, "y2": 0.00,
            "z_bot": WALL_H, "z_top": WALL_H + 0.08, "parapet_h": 0.14,
            "parapet_edges": ["S", "E"],
        },
        {
            "id": "roof_charlie",
            "x1": 3.00, "y1": 0.00, "x2": 9.55, "y2": 3.75,
            "z_bot": WALL_H, "z_top": WALL_H + 0.08, "parapet_h": 0.14,
            "parapet_edges": ["N", "E"],
        },
        {
            "id": "roof_pasillo_12",
            "x1": -0.15, "y1": 0.15, "x2": 3.00, "y2": 19.05,
            "z_bot": WALL_H, "z_top": WALL_H + 0.08, "parapet_h": 0.14,
            "parapet_edges": [("W", 0.15, 17.75)],
        },
        {
            "id": "roof_p12_viga_borde",
            "x1": 3.00, "y1": 3.75, "x2": 3.14, "y2": 10.00,
            "z_bot": WALL_H, "z_top": WALL_H + 0.08, "parapet_h": 0.14,
            "parapet_edges": ["E"],
        },
        {
            "id": "roof_depositos",
            "x1": 3.00, "y1": 10.00, "x2": 7.45, "y2": 15.55,
            "z_bot": WALL_H, "z_top": WALL_H + 0.08, "parapet_h": 0.14,
            "parapet_edges": [("S", 3.14, 7.45), "E", ("N", 6.85, 7.45)],
        },
        {
            "id": "roof_vestibulo_norte",
            "x1": -0.15, "y1": 19.05, "x2": 3.15, "y2": Y_VEST_TOP + 0.15,
            "z_bot": WALL_H, "z_top": WALL_H + 0.08, "parapet_h": 0.14,
            "parapet_edges": ["N", ("W", 23.15, Y_VEST_TOP + 0.15), ("E", 23.15, Y_VEST_TOP + 0.15)],
        },
        {
            "id": "roof_delta",
            "x1": 3.15, "y1": 19.05, "x2": 6.85, "y2": 23.15,
            "z_bot": WALL_H, "z_top": WALL_H + 0.08, "parapet_h": 0.14,
            "parapet_edges": ["N", "E"],
        },
        {
            "id": "roof_eco",
            "x1": -14.15, "y1": 17.75, "x2": -0.15, "y2": 23.15,
            "z_bot": WALL_H, "z_top": WALL_H + 0.08, "parapet_h": 0.14,
            "parapet_edges": ["N", "W", "S"],
        },
        # --- NIVEL CUBO ESCALERA TORRE ANTIGUA (4.80..4.88 m) ---
        {
            "id": "roof_escalera_torre",
            "x1": 2.85, "y1": 15.55, "x2": 6.85, "y2": 19.05,
            "z_bot": TOWER_STAIR_WALL_H, "z_top": TOWER_STAIR_WALL_H + 0.08, "parapet_h": 0.14,
            "parapet_edges": ["N", "S", "E", "W"],
        },
    ]

    # ------------------------------------------------------------------
    # 3. MUROS CON VANOS EXACTOS Y MATERIALES REALES POR CARA
    # ------------------------------------------------------------------
    walls: List[Dict[str, Any]] = [
        # --- ZONA 5: COORDINACIÓN ACADÉMICA (X in [-20.00, -15.50], Y in [0.00, 4.00], techo alto 3.70 m) ---
        _wall("w_coord_oeste", -20.075, 0.00, -20.075, 4.15, h=HIGH_WALL_H, is_exterior=True, ext_side="left", rodapie_left=False, rodapie_right=True),
        _wall("w_coord_norte", -20.15, 4.075, -15.50, 4.075, h=HIGH_WALL_H, is_exterior=True, ext_side="left", rodapie_left=False, rodapie_right=True),
        _wall("w_coord_este",  -15.575, 0.15, -15.575, 4.00, h=HIGH_WALL_H, corridor_side="right", rodapie_left=True, rodapie_right=True),
        _wall(
            "w_coord_sur", -20.00, 0.075, -15.50, 0.075, h=HIGH_WALL_H, corridor_side="right",
            openings=[_door(3.50, 4.40, kind="marble", hinge="start", swing_sign=1, open_angle=35.0, label="Coord")],
        ),

        # --- ZONA OESTE EXTERIOR Y PASILLO OESTE (techo alto 3.70 m hasta Y=13.15) ---
        _wall("w_nw_oeste", -18.075, 4.15, -18.075, 13.15, h=WALL_H, is_exterior=True, ext_side="left", rodapie_left=False, rodapie_right=False),
        _wall(
            "w_nw_norte", -18.15, 13.075, -14.10, 13.075, h=HIGH_WALL_H, is_exterior=True, ext_side="left", corridor_side="right",
            rodapie_left=False, rodapie_right=True,
            openings=[
                _door(2.35, 3.15, kind="closed_dark", hinge="start", swing_sign=1, open_angle=0.0, label="CerradaN1"),
                _door(3.25, 4.05, kind="closed_dark", hinge="start", swing_sign=1, open_angle=0.0, label="CerradaN2"),
            ],
        ),
        _wall("w_patio_oeste",   -14.025, 0.00,  -14.025, 13.15, h=HIGH_WALL_H, corridor_side="left", rodapie_left=True, rodapie_right=False),
        _wall("w_patio_oeste_n", -14.025, 13.15, -14.025, 15.90, h=1.15, rodapie_left=False, rodapie_right=False),

        # --- PASILLO PRINCIPAL: MURO NORTE CIEGO HACIA PATIO CENTRAL (techo alto 3.70 m) ---
        _wall("w_pasillo2_norte", -14.10, 0.075, 0.00, 0.075, h=HIGH_WALL_H, corridor_side="right", rodapie_left=False, rodapie_right=True),

        # --- MURO OESTE DIVIDIDO EN JEFATURA (3.20 m) Y PASILLO PRINCIPAL (3.85 m) ---
        _wall("w_jef_oeste", -20.075, -5.95, -20.075, -3.15, h=WALL_H, is_exterior=True, ext_side="left", rodapie_left=False, rodapie_right=True),
        _wall(
            "w_pasillo2_oeste", -20.075, -3.15, -20.075, 0.00, h=HIGH_WALL_H, is_exterior=True, ext_side="left", corridor_side="right",
            rodapie_left=False, rodapie_right=True,
            openings=[
                _door(2.15, 3.05, kind="closed_dark", hinge="start", swing_sign=1, open_angle=0.0, label="CerradaOeste"),
            ],
        ),

        # --- ZONA 3: JEFATURA DE NÚCLEO (X in [-20.00, -18.00], Y in [-5.80, -3.00]) ---
        _wall("w_jef_sur",  -20.15, -5.875, -17.85, -5.875, h=WALL_H, is_exterior=True, ext_side="right", rodapie_left=True, rodapie_right=False),
        _wall("w_jef_este", -17.925, -5.80, -17.925, -3.15, h=WALL_H, rodapie_left=True, rodapie_right=False),
        _wall(
            "w_jef_norte", -20.00, -3.075, -16.50, -3.075, h=HIGH_WALL_H, corridor_side="left",
            rodapie_left=True, rodapie_right=True,
            openings=[
                _door(0.40, 1.25, kind="marble", hinge="start", swing_sign=-1, open_angle=75.0, label="Jefatura"),
            ],
        ),
        _wall(
            "w_bano_norte", -16.50, -3.075, -14.60, -3.075, h=HIGH_WALL_H,
            mat="bath_wall_south", corridor_side="left", rodapie_left=True, rodapie_right=False,
            openings=[
                _door(1.00, 1.80, kind="grey_satin", hinge="start", swing_sign=-1, open_angle=85.0, label="Bano"),
                _louver(1.00, 1.80, z1=2.32, z2=2.76, slats=6),
            ],
        ),
        _wall("w_bano_alfa_norte", -14.60, -3.075, -13.95, -3.075, h=HIGH_WALL_H, corridor_side="left", rodapie_left=True, rodapie_right=False),
        _wall("w_chase1_sur", -17.85, -5.875, -16.65, -5.875, h=WALL_H, is_exterior=True, ext_side="right", rodapie_left=False, rodapie_right=False),
        _wall("w_chase2_sur", -14.45, -5.875, -14.10, -5.875, h=WALL_H, is_exterior=True, ext_side="right", rodapie_left=False, rodapie_right=False),

        # --- ZONA 4: BAÑO DE USO MÚLTIPLE (X in [-16.50, -14.60], Y in [-5.80, -3.00]) ---
        _wall("w_bano_oeste", -16.575, -5.80, -16.575, -3.15, h=WALL_H, mat="bath_wall", rodapie_left=False, rodapie_right=False),
        _wall(
            "w_bano_sur", -16.65, -5.875, -14.45, -5.875, h=WALL_H,
            mat="bath_wall", is_exterior=True, ext_side="right", rodapie_left=False, rodapie_right=False,
            openings=[_window(0.19, 1.33, z1=1.82, z2=2.52, kind="glass_stair_blue", mullions=2)],
        ),
        _wall("w_bano_este", -14.525, -5.80, -14.525, -3.15, h=WALL_H, mat="bath_wall", rodapie_left=False, rodapie_right=False),

        # --- ZONA 6: AULA ALFA (X in [-13.95, -8.15], Y in [-8.00, -3.00], cielorraso 2.50 m) ---
        _wall("w_alfa_oeste", -14.025, -8.15, -14.025, -3.15, h=WALL_H, is_exterior=True, ext_side="left", rodapie_left=False, rodapie_right=True),
        _wall(
            "w_alfa_sur", -14.10, -8.075, -8.15, -8.075, h=WALL_H, is_exterior=True, ext_side="right",
            rodapie_left=True, rodapie_right=False,
            openings=[
                _window(0.95, 2.75, z1=0.92, z2=2.12, kind="glass_clear", mullions=2),
                _window(3.25, 5.05, z1=0.92, z2=2.12, kind="glass_clear", mullions=2),
            ],
        ),
        _wall("w_alfa_norte", -13.95, -3.075, -8.15, -3.075, h=HIGH_WALL_H, corridor_side="left", rodapie_left=True, rodapie_right=True),
        _wall(
            "w_alfa_este", -8.225, -8.00, -8.225, -3.15, h=CEIL_AB, mat="tabique_crema",
            openings=[
                _window(0.40, 3.65, z1=1.00, z2=2.08, kind="glass_clear", mullions=3),
                _door(3.95, 4.80, kind="cream", z2=2.08, hinge="end", swing_sign=1, open_angle=38.0, label="Alfa"),
            ],
        ),

        # --- PASILLO ACCESO ALFA/BRAVO (X in [-8.15, -6.65], Y in [-8.00, -3.00], cielorraso 2.50 m) ---
        _wall(
            "w_pasillo_ab_norte", -8.15, -3.075, -6.65, -3.075, h=HIGH_WALL_H, corridor_side="left",
            openings=[
                _door(0.35, 1.20, kind="marble", hinge="start", swing_sign=-1, open_angle=86.0, label="AccesoAB"),
            ],
        ),
        _wall(
            "w_pasillo_ab_sur", -8.15, -8.075, -6.65, -8.075, h=WALL_H, is_exterior=True, ext_side="right",
            rodapie_left=True, rodapie_right=False,
            openings=[_window(0.35, 1.15, z1=0.92, z2=2.12, kind="glass_clear", mullions=1)],
        ),

        # --- ZONA 7: AULA BRAVO (X in [-6.65, 0.00], Y in [-8.00, -3.00], cielorraso 2.50 m) ---
        _wall("w_bravo_norte", -6.65, -3.075, 0.00, -3.075, h=HIGH_WALL_H, corridor_side="left", rodapie_left=True, rodapie_right=True),
        _wall(
            "w_bravo_sur", -6.65, -8.075, 0.00, -8.075, h=WALL_H, is_exterior=True, ext_side="right",
            rodapie_left=True, rodapie_right=False,
            openings=[_window(0.95, 5.65, z1=0.92, z2=2.12, kind="glass_clear", mullions=4)],
        ),
        _wall(
            "w_bravo_oeste", -6.575, -8.00, -6.575, -3.15, h=CEIL_AB, mat="tabique_crema",
            openings=[
                _door(1.15, 2.00, kind="cream", z2=2.08, hinge="start", swing_sign=-1, open_angle=35.0, label="Bravo"),
                _window(2.30, 4.65, z1=1.00, z2=2.08, kind="glass_clear", mullions=2),
            ],
        ),
        _wall("w_bravo_este", -0.075, -8.05, -0.075, -3.00, z_base=PB_Z, h=HIGH_WALL_H - PB_Z, rodapie_left=True, rodapie_right=False),

        # --- ZONA 1: MURO ESTE DE ESCALERA PRINCIPAL (ventana alta de 3 paños azules, Propuesta/28.png) ---
        _wall(
            "w_esc_princ_este", 3.075, -8.05, 3.075, -3.00,
            z_base=PB_Z, h=HIGH_WALL_H - PB_Z,
            is_exterior=True, ext_side="right",
            rodapie_left=False, rodapie_right=False,
            openings=[_window(1.40, 4.65, z1=1.65, z2=3.20, kind="glass_stair_blue", mullions=3)],
        ),

        # --- CONEXIÓN PASILLO 2 AL ESTE (3.85 m) Y ÁREA CLAUSURADA (3.20 m) ---
        _wall("w_pasillo2_este_sur", 3.00, -3.075, 4.80, -3.075, h=HIGH_WALL_H, is_exterior=True, ext_side="right", corridor_side="left", rodapie_left=True, rodapie_right=False),
        _wall("w_clausurada_sur",    4.80, -3.075, 9.55, -3.075, h=WALL_H,      is_exterior=True, ext_side="right", rodapie_left=False, rodapie_right=False),
        _wall("w_clausurada_este",   9.475, -3.15, 9.475, 0.00,  h=WALL_H,      is_exterior=True, ext_side="right", rodapie_left=False, rodapie_right=False),
        _wall(
            "w_clausurada_div", 4.725, -3.00, 4.725, 0.00, h=HIGH_WALL_H, corridor_side="left",
            rodapie_left=True, rodapie_right=False,
            openings=[
                _door(2.10, 2.95, kind="closed_dark", hinge="start", swing_sign=-1, open_angle=0.0, label="Clausurada"),
            ],
        ),

        # --- PUERTA DOBLE SUR DE PASILLO 12 (escalón 3.70 -> 2.95 m, Y = 0.00) ---
        _wall(
            "w_p12_entrada_sur", 0.00, 0.075, 3.00, 0.075, h=HIGH_WALL_H, corridor_side="both",
            openings=[
                _double_door(0.05, 2.85, kind="grey_satin", z2=DOUBLE_DOOR_H, swing_sign=1, open_angle=88.5, label="DobleSurP12"),
            ],
        ),

        # --- ZONA 8: AULA CHARLIE (X in [3.00, 9.40], Y in [0.00, 3.60]) ---
        _wall("w_charlie_norte", 3.00, 3.675, 9.55, 3.675, h=WALL_H, rodapie_left=False, rodapie_right=True),
        _wall("w_charlie_este",  9.475, 0.00, 9.475, 3.75, h=WALL_H, is_exterior=True, ext_side="right", rodapie_left=True, rodapie_right=False),
        _wall("w_charlie_oeste", 2.925, 0.00, 2.925, 3.60, h=WALL_H, corridor_side="left", rodapie_left=True, rodapie_right=True),
        _wall(
            "w_charlie_sur_p2", 3.00, -0.075, 4.80, -0.075, h=HIGH_WALL_H, corridor_side="right",
            openings=[
                _door(0.05, 0.95, kind="slate_blue", hinge="start", swing_sign=1, open_angle=35.0, label="Charlie"),
            ],
        ),
        _wall("w_charlie_sur_e", 4.80, -0.075, 9.55, -0.075, h=WALL_H, rodapie_left=True, rodapie_right=False),

        # --- VIGA CABEZAL LONGITUDINAL SOBRE COLUMNAS DE PASILLO 12 (foto 18) ---
        _wall("w_p12_viga_cols", 3.00, 3.60, 3.00, 10.15, t=0.28, z_base=2.68, h=WALL_H - 2.68, rodapie_left=False, rodapie_right=False),

        # --- ZONA 13: DESCANSO 1 Y ÁREA TÉCNICA RAYADA ---
        _wall("w_tec_este",  9.475, 3.60, 9.475, 10.15, h=WALL_H, is_exterior=True, ext_side="right", rodapie_left=False, rodapie_right=False),
        _wall("w_desc1_este", 6.275, 3.60, 6.275, 10.00, h=WALL_H, rodapie_left=True, rodapie_right=False),
        _wall("w_desc1_norte", 3.00, 10.075, 9.55, 10.075, h=WALL_H, rodapie_left=True, rodapie_right=False),

        # --- ZONA 9: DEPÓSITOS 1 Y 2 (X in [3.00, 7.30], Y in [10.15, 15.55]) ---
        _wall(
            "w_dep_este", 7.375, 10.15, 7.375, 15.70, h=WALL_H, is_exterior=True, ext_side="right",
            rodapie_left=True, rodapie_right=False,
            openings=[_window(1.05, 1.95, z1=1.65, z2=2.05, kind="glass_clear", mullions=1)],
        ),
        _wall("w_dep_norte",   3.00, 15.625, 6.85, 15.625, h=TOWER_STAIR_WALL_H, rodapie_left=False, rodapie_right=True),
        _wall("w_dep_norte_e", 6.85, 15.625, 7.30, 15.625, h=WALL_H, is_exterior=True, ext_side="left", rodapie_left=False, rodapie_right=True),
        _wall("w_dep_div",     3.00, 12.85,  7.30, 12.85,  h=WALL_H, rodapie_left=True, rodapie_right=True),
        _wall(
            "w_dep_oeste", 2.925, 10.15, 2.925, 15.55, h=WALL_H, corridor_side="left",
            openings=[
                _door(0.45, 1.30, kind="grey_satin", hinge="start", swing_sign=-1, open_angle=25.0, label="Deposito1"),
                _door(3.15, 4.00, kind="grey_satin", hinge="end", swing_sign=-1, open_angle=82.0, label="Deposito2"),
            ],
        ),

        # --- ESCALERA A TORRE ANTIGUA (Cubo elevado 4.80 m sobre tramo superior Z=3.06 m) ---
        _wall("w_esctorre_este",       6.775, 15.55, 6.775, 19.05, h=TOWER_STAIR_WALL_H, is_exterior=True, ext_side="right", rodapie_left=False, rodapie_right=False),
        _wall("w_esctorre_oeste_alto", 2.925, 15.55, 2.925, 19.05, z_base=CEIL_P12, h=TOWER_STAIR_WALL_H - CEIL_P12, rodapie_left=False, rodapie_right=False),

        # --- ZONA 10: AULA DELTA (X in [3.00, 6.70], Y in [19.05, 23.00]) ---
        _wall("w_delta_sur",   3.00, 18.975, 6.85, 18.975, h=TOWER_STAIR_WALL_H, rodapie_left=True, rodapie_right=False),
        _wall("w_delta_este",  6.775, 19.05, 6.775, 23.15, h=WALL_H, is_exterior=True, ext_side="right", rodapie_left=True, rodapie_right=False),
        _wall("w_delta_norte", 3.00, 23.075, 6.85, 23.075, h=WALL_H, is_exterior=True, ext_side="left", rodapie_left=False, rodapie_right=True),
        _wall(
            "w_delta_oeste", 3.075, 19.05, 3.075, 23.00, h=WALL_H,
            openings=[
                _door(1.35, 2.25, kind="marble", hinge="start", swing_sign=-1, open_angle=35.0, label="Delta"),
                _window(2.50, 3.70, z1=1.02, z2=2.10, kind="glass_clear", mullions=1),
            ],
        ),

        # --- ZONA 11: AULA ECO (X in [-14.00, 0.00], Y in [17.90, 23.00]) ---
        _wall("w_eco_oeste", -14.075, 17.90, -14.075, 23.15, is_exterior=True, ext_side="left", rodapie_left=False, rodapie_right=True),
        _wall("w_eco_norte", -14.15, 23.075, 0.00, 23.075, is_exterior=True, ext_side="left", rodapie_left=False, rodapie_right=True),
        _wall("w_eco_sur", -14.00, 17.825, 0.00, 17.825, rodapie_left=True, rodapie_right=False),
        _wall(
            "w_eco_este", -0.075, 17.90, -0.075, 23.00,
            openings=[
                _double_door(3.05, 4.25, kind="eco_biface", z2=DOOR_H, swing_sign=1, open_angle=0.0, label="Eco"),
            ],
        ),
        _wall(
            "w_eco_div_madera", -7.00, 17.90, -7.00, 23.00,
            t=0.10, h=CEIL_ECO, mat="tabique_madera",
            rodapie_left=False, rodapie_right=False,
            openings=[
                _door(0.12, 1.00, kind="dark_wood", z2=DOOR_H, hinge="start", swing_sign=1, open_angle=32.0, label="EcoDiv"),
            ],
        ),

        # --- VESTÍBULO NORTE Y PUERTA DOBLE NORTE DE PASILLO 12 ---
        _wall(
            "w_p12_doble_norte", 0.00, 18.975, 3.00, 18.975, corridor_side="right",
            openings=[
                _double_door(0.40, 2.60, kind="grey_satin", z2=DOUBLE_DOOR_H, swing_sign=1, open_angle=88.5, label="DobleNorteP12"),
            ],
        ),
        _wall("w_vest_oeste_ext", -0.075, 23.00, -0.075, Y_VEST_TOP, is_exterior=True, ext_side="left", rodapie_left=False, rodapie_right=True),
        _wall("w_vest_este_ext",   3.075, 23.00,  3.075, Y_VEST_TOP, is_exterior=True, ext_side="right", rodapie_left=True, rodapie_right=False),
        _wall(
            "w_vest_norte_remate", -0.15, Y_VEST_TOP + 0.075, 3.15, Y_VEST_TOP + 0.075, is_exterior=True, ext_side="left",
            rodapie_left=False, rodapie_right=True,
            openings=[
                _door(1.05, 2.25, kind="marble", hinge="start", swing_sign=1, open_angle=0.0, label="CerradaTorreN"),
            ],
        ),

        # --- ZONA 14: ÁREA DE DESCANSO 2 / BALCÓN (X in [-14.10, 0.00], Y in [15.90, 17.90]) ---
        _wall("w_desc2_antepecho_sur", -14.25, 15.825, 0.00, 15.825, h=1.05, is_exterior=True, ext_side="right", rodapie_left=False, rodapie_right=False),
        _wall("w_desc2_oeste",         -14.175, 15.825, -14.175, 17.90, h=1.05, is_exterior=True, ext_side="left", rodapie_left=False, rodapie_right=False),

        # --- PASILLO 12: MURO OESTE CIEGO HACIA PATIO CENTRAL ---
        _wall("w_p12_oeste", -0.075, 0.00, -0.075, 15.90, corridor_side="right", rodapie_left=False, rodapie_right=True),
    ]

    # ------------------------------------------------------------------
    # 4. COLUMNAS ARQUITECTÓNICAS EN PASILLO 12 / DESCANSO 1 (bajo viga Z=2.68 m, foto 18)
    # ------------------------------------------------------------------
    columns: List[Dict[str, Any]] = [
        {"id": "col_p12_desc1_1", "x": 3.00, "y": 5.20, "r": 0.14, "z1": 0.00, "z2": 2.68},
        {"id": "col_p12_desc1_2", "x": 3.00, "y": 6.88, "r": 0.14, "z1": 0.00, "z2": 2.68},
        {"id": "col_p12_desc1_3", "x": 3.00, "y": 8.55, "r": 0.14, "z1": 0.00, "z2": 2.68},
    ]

    # ------------------------------------------------------------------
    # 5. PLACAS DE SEÑALIZACIÓN ARQUITECTÓNICA (2048px PBR + Standoffs)
    # (id, tex_stem, x, y, z, nx, ny, w, h, kind)
    # kind: 'room' (usa senalizacion_pa) o 'bath_mixto' (usa senalizacion + iconos 3D)
    # ------------------------------------------------------------------
    plaques: List[Dict[str, Any]] = [
        # Pasillo Principal (Y = -3.00 cara norte mirando +Y, Y = 0.00 cara sur mirando -Y)
        {"id": "jefatura_nucleo",    "stem": "jefatura_nucleo",    "pos": (-18.42, -3.00, 1.52), "n": (0.0,  1.0), "w": 0.32, "h": 0.10,  "kind": "room"},
        {"id": "bano_mixto_pa",      "stem": "bano_mixto",         "pos": (-15.88, -3.00, 1.52), "n": (0.0,  1.0), "w": 0.24, "h": 0.18,  "kind": "bath_mixto"},
        {"id": "coord_academica_pa", "stem": "coord_academica_pa", "pos": (-16.95,  0.00, 1.52), "n": (0.0, -1.0), "w": 0.34, "h": 0.10,  "kind": "room"},
        {"id": "aulas_alfa_bravo",   "stem": "aulas_alfa_bravo",   "pos": (-7.375, -3.00, 2.32), "n": (0.0,  1.0), "w": 0.32, "h": 0.095, "kind": "room"},
        # Pasillo de acceso Alfa / Bravo (sobre dintel 2.08 m, bajo cielorraso 2.50 m)
        {"id": "aula_alfa",          "stem": "aula_alfa",          "pos": (-8.15,  -3.625, 2.28), "n": (1.0,  0.0), "w": 0.26, "h": 0.095, "kind": "room"},
        {"id": "aula_bravo",         "stem": "aula_bravo",         "pos": (-6.65,  -6.425, 2.28), "n": (-1.0, 0.0), "w": 0.26, "h": 0.095, "kind": "room"},
        # Aula Charlie (cara sur en Pasillo Principal mirando -Y)
        {"id": "aula_charlie",       "stem": "aula_charlie",       "pos": (4.28,   -0.15, 1.52), "n": (0.0, -1.0), "w": 0.28, "h": 0.095, "kind": "room"},
        # Depósitos 1 y 2 (cara oeste en Pasillo 12 mirando -X)
        {"id": "deposito_1",         "stem": "deposito_1",         "pos": (2.85,   11.82, 1.52), "n": (-1.0, 0.0), "w": 0.26, "h": 0.095, "kind": "room"},
        {"id": "deposito_2",         "stem": "deposito_2",         "pos": (2.85,   14.52, 1.52), "n": (-1.0, 0.0), "w": 0.26, "h": 0.095, "kind": "room"},
        # Vestíbulo Norte: Aula Delta (muro este mirando -X) y Aula Eco (muro oeste mirando +X)
        {"id": "aula_delta",         "stem": "aula_delta",         "pos": (3.00,   20.02, 1.52), "n": (-1.0, 0.0), "w": 0.26, "h": 0.095, "kind": "room"},
        {"id": "aula_eco",           "stem": "aula_eco",           "pos": (0.00,   20.62, 1.52), "n": (1.0,  0.0), "w": 0.26, "h": 0.095, "kind": "room"},
    ]

    # ------------------------------------------------------------------
    # 6. AULAS (Fieles 1:1 al compendio fotográfico de Planta Alta)
    # Convenciones de plantillas PA_Tpl_Pupitre_*:
    #   Origen (0, 0, 0) en el piso al centro de la mesa; frente +Y (silla en -Y).
    #   rot_z = +pi/2 -> mirando Oeste (-X); rot_z = -pi/2 -> mirando Este (+X);
    #   rot_z = pi    -> mirando Sur (-Y);   rot_z = 0.0   -> mirando Norte (+Y).
    # ------------------------------------------------------------------
    def _alfa_desks() -> List[Dict[str, Any]]:
        grey_pts = {(-10.64, -6.44), (-11.62, -7.42)}
        items: List[Dict[str, Any]] = []
        # Fila Norte (4 pupitres)
        for cx in (-12.60, -11.62, -10.64, -9.66):
            items.append({"pos": (cx, -3.60, 0.00), "rot_z": math.pi / 2, "variant": "wood"})
        # Bloque Centro-Sur (4 cols x 3 filas = 12 pupitres)
        for cx in (-12.60, -11.62, -10.64, -9.66):
            for cy in (-7.42, -6.44, -5.46):
                var = "grey" if (cx, cy) in grey_pts else "wood"
                items.append({"pos": (cx, cy, 0.00), "rot_z": math.pi / 2, "variant": var})
        return items

    def _bravo_desks() -> List[Dict[str, Any]]:
        grey_pts = {(-5.15, -4.17), (-4.12, -7.34)}
        white_pts = {(-2.04, -5.08), (-2.04, -7.34)}
        items: List[Dict[str, Any]] = []
        # Banda Norte: 4 filas pareadas (8 pupitres)
        for cx in (-5.15, -4.12, -3.08, -2.04):
            for cy in (-3.55, -4.17):
                var = "grey" if (cx, cy) in grey_pts else ("white" if (cx, cy) in white_pts else "wood")
                items.append({"pos": (cx, cy, 0.00), "rot_z": -math.pi / 2, "variant": var})
        # Banda Central: 3 filas pareadas (6 pupitres, entrada Oeste despejada)
        for cx in (-4.12, -3.08, -2.04):
            for cy in (-5.08, -5.70):
                var = "grey" if (cx, cy) in grey_pts else ("white" if (cx, cy) in white_pts else "wood")
                items.append({"pos": (cx, cy, 0.00), "rot_z": -math.pi / 2, "variant": var})
        # Banda Sur: 3 filas pareadas (6 pupitres)
        for cx in (-4.12, -3.08, -2.04):
            for cy in (-6.72, -7.34):
                var = "grey" if (cx, cy) in grey_pts else ("white" if (cx, cy) in white_pts else "wood")
                items.append({"pos": (cx, cy, 0.00), "rot_z": -math.pi / 2, "variant": var})
        return items

    def _charlie_desks() -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        # 5 filas x 2 bancos pareados (Norte y Sur) con pasillo central, mirando Oeste (-X)
        for cx in (4.86, 5.76, 6.66, 7.56, 8.46):
            for cy in (3.00, 2.38, 1.22, 0.60):
                if (cx, cy) == (5.76, 2.38):
                    var = "white"
                elif (cx, cy) == (5.76, 0.60):
                    var = "grey"
                else:
                    var = "wood"
                items.append({"pos": (cx, cy, 0.00), "rot_z": math.pi / 2, "variant": var})
        return items

    def _delta_desks() -> List[Dict[str, Any]]:
        grey_pts = {(5.66, 21.26), (6.30, 21.26)}
        items: List[Dict[str, Any]] = []
        # Bloque Este 3x3 = 9 pupitres mirando Sur (-Y)
        for cx in (5.02, 5.66, 6.30):
            for cy in (20.32, 21.26, 22.20):
                var = "grey" if (cx, cy) in grey_pts else "wood"
                items.append({"pos": (cx, cy, 0.00), "rot_z": math.pi, "variant": var})
        # Columna Oeste 2 pupitres bajo ventana interior (libres del barrido de puerta)
        for cy in (21.46, 22.34):
            items.append({"pos": (3.76, cy, 0.00), "rot_z": math.pi, "variant": "wood"})
        return items

    def _eco_desks() -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        # Salón Este principal (X in [-6.95, -0.15]): 5 cols x 3 filas = 15 pupitres mirando Sur (-Y) hacia la pizarra Sur
        for cx in (-5.90, -4.98, -4.06, -3.14, -2.22):
            for cy in (19.20, 20.12, 21.04):
                var = "white" if (abs(cx - (-3.14)) < 0.01 and abs(cy - 21.04) < 0.01) else "wood"
                items.append({"pos": (cx, cy, 0.00), "rot_z": math.pi, "variant": var})
        # Salón Oeste anexo post-división de madera (X in [-14.00, -7.05]): 11 pupitres mirando Sur (-Y), puerta SW despejada
        for cx in (-12.70, -11.50, -10.30, -9.10):
            for cy in (19.20, 20.15, 21.10):
                if abs(cx - (-9.10)) < 0.01 and abs(cy - 19.20) < 0.01:
                    continue
                items.append({"pos": (cx, cy, 0.00), "rot_z": math.pi, "variant": "wood"})
        return items

    classrooms: List[Dict[str, Any]] = [
        {
            "id": "Alfa",
            "bounds": (-13.95, -8.00, -8.30, -3.15),
            "board": {"pos": (-13.94, -5.68, 1.54), "rot_z": -math.pi / 2, "w": 1.76, "h": 1.04, "frame": "alu"},
            "ac_units": [{"pos": (-10.95, -7.99, 2.31), "rot_z": 0.0}],
            "desks": _alfa_desks(),
        },
        {
            "id": "Bravo",
            "bounds": (-6.50, -8.00, -0.15, -3.15),
            "board": {"pos": (-0.16, -5.58, 1.56), "rot_z": math.pi / 2, "w": 2.22, "h": 1.12, "frame": "wood"},
            "ac_units": [{"pos": (-3.35, -7.99, 2.31), "rot_z": 0.0}],
            "desks": _bravo_desks(),
        },
        {
            "id": "Charlie",
            "bounds": (3.00, 0.00, 9.40, 3.60),
            "board": {"pos": (3.01, 1.80, 1.55), "rot_z": -math.pi / 2, "w": 1.76, "h": 1.04, "frame": "alu"},
            "ac_units": [{"pos": (9.39, 1.80, 2.34), "rot_z": math.pi / 2}],
            "desks": _charlie_desks(),
        },
        {
            "id": "Delta",
            "bounds": (3.15, 19.05, 6.70, 23.00),
            "board": {"pos": (4.82, 19.06, 1.62), "rot_z": 0.0, "w": 1.24, "h": 1.22, "frame": "wood"},
            "ac_units": [{"pos": (6.69, 21.05, 2.38), "rot_z": math.pi / 2}],
            "desks": _delta_desks(),
        },
        {
            "id": "Eco",
            "bounds": (-14.00, 17.90, -0.15, 23.00),
            "board": {"pos": (-3.60, 17.91, 1.54), "rot_z": 0.0, "w": 2.20, "h": 1.10, "frame": "wood"},
            "ac_units": [
                {"pos": (-4.55, 22.98, 2.24), "rot_z": math.pi},
                {"pos": (-10.50, 22.98, 2.24), "rot_z": math.pi},
            ],
            "desks": _eco_desks(),
        },
    ]

    # ------------------------------------------------------------------
    # 7. ILUMINACIÓN INTERIOR (Luminarias calibradas a cada altura real de techo y fotos)
    #    style: 'panel' | 'linear_tube' | 'round_surface' | 'square_surface'
    # ------------------------------------------------------------------
    lights: List[Dict[str, Any]] = [
        # Pasillo Principal (Zona 2, techo alto 3.70 m)
        {"id": "L_P2_1", "pos": (-17.20, -1.50, CEIL_HIGH - 0.02), "sx": 1.20, "sy": 0.60, "power": 145.0, "temp": "warm", "style": "panel"},
        {"id": "L_P2_2", "pos": (-12.00, -1.50, CEIL_HIGH - 0.02), "sx": 1.20, "sy": 0.60, "power": 145.0, "temp": "warm", "style": "panel"},
        {"id": "L_P2_3", "pos": (-6.80,  -1.50, CEIL_HIGH - 0.02), "sx": 1.20, "sy": 0.60, "power": 145.0, "temp": "warm", "style": "panel"},
        {"id": "L_P2_4", "pos": (-1.50,  -1.50, CEIL_HIGH - 0.02), "sx": 1.20, "sy": 0.60, "power": 145.0, "temp": "warm", "style": "panel"},
        {"id": "L_P2_5", "pos": (2.60,   -1.50, CEIL_HIGH - 0.02), "sx": 1.20, "sy": 0.60, "power": 145.0, "temp": "warm", "style": "panel"},
        # Escalera Principal (Zona 1: doble altura 3.70 m + mirador curvo + vestíbulo PB)
        {"id": "L_Esc1",   "pos": (1.50,   -5.50, CEIL_HIGH - 0.02), "sx": 1.20, "sy": 1.20, "power": 185.0, "temp": "neutral", "style": "panel"},
        {"id": "L_Esc_Mir","pos": (1.50,   -8.90, CEIL_HIGH - 0.02), "sx": 0.80, "sy": 0.80, "power": 150.0, "temp": "neutral", "style": "panel"},
        {"id": "L_Esc_PB", "pos": (2.25,   -1.60, -0.38),            "sx": 0.60, "sy": 0.60, "power": 120.0, "temp": "neutral", "style": "panel"},
        # Pasillo oeste (3.70 m) y Pasillo A/B (2.50 m, 2 tubos LED lineales N-S, foto 09)
        {"id": "L_PO_1", "pos": (-14.80,  3.50, CEIL_HIGH - 0.02), "sx": 0.60, "sy": 1.20, "power": 85.0,  "temp": "warm", "style": "panel"},
        {"id": "L_PO_2", "pos": (-14.80,  9.50, CEIL_HIGH - 0.02), "sx": 0.60, "sy": 1.20, "power": 85.0,  "temp": "warm", "style": "panel"},
        {"id": "L_PAB1", "pos": (-7.40,  -4.45, CEIL_AB - 0.02),   "sx": 0.14, "sy": 1.20, "power": 55.0,  "temp": "neutral", "style": "linear_tube"},
        {"id": "L_PAB2", "pos": (-7.40,  -6.75, CEIL_AB - 0.02),   "sx": 0.14, "sy": 1.20, "power": 55.0,  "temp": "neutral", "style": "linear_tube"},
        # Jefatura (Zona 3, 2.32 m, plafón circular foto 03) y Baño (Zona 4, 2.95 m)
        {"id": "L_Jef",  "pos": (-19.00, -4.48, CEIL_JEF - 0.02),  "sx": 0.28, "sy": 0.28, "power": 65.0,  "temp": "neutral", "style": "round_surface"},
        {"id": "L_Bano", "pos": (-15.55, -4.48, CEIL_BANO - 0.02), "sx": 0.60, "sy": 0.60, "power": 90.0,  "temp": "neutral", "style": "panel"},
        # Coordinación Académica (Zona 5, losa alta 3.70 m)
        {"id": "L_Crd1", "pos": (-18.70,  2.10, CEIL_HIGH - 0.02), "sx": 0.34, "sy": 0.34, "power": 125.0, "temp": "neutral", "style": "round_surface"},
        {"id": "L_Crd2", "pos": (-16.80,  2.10, CEIL_HIGH - 0.02), "sx": 0.34, "sy": 0.34, "power": 125.0, "temp": "neutral", "style": "round_surface"},
        # Aula Alfa (Zona 6, 2.50 m, plafones cuadrados compactos foto 07)
        {"id": "L_Alf1", "pos": (-12.20, -5.58, CEIL_AB - 0.02),   "sx": 0.32, "sy": 0.32, "power": 95.0,  "temp": "neutral", "style": "square_surface"},
        {"id": "L_Alf2", "pos": (-9.90,  -5.58, CEIL_AB - 0.02),   "sx": 0.32, "sy": 0.32, "power": 95.0,  "temp": "neutral", "style": "square_surface"},
        # Aula Bravo (Zona 7, 2.50 m, 2 tubos LED lineales E-W foto 08)
        {"id": "L_Brv1", "pos": (-4.40,  -5.55, CEIL_AB - 0.02),   "sx": 1.20, "sy": 0.14, "power": 95.0,  "temp": "neutral", "style": "linear_tube"},
        {"id": "L_Brv2", "pos": (-2.00,  -5.55, CEIL_AB - 0.02),   "sx": 1.20, "sy": 0.14, "power": 95.0,  "temp": "neutral", "style": "linear_tube"},
        # Aula Charlie (Zona 8, 2.60 m, 2 tubos LED lineales E-W foto 11)
        {"id": "L_Chr1", "pos": (4.95,    1.80, CEIL_CHARLIE - 0.02), "sx": 1.20, "sy": 0.14, "power": 90.0, "temp": "neutral", "style": "linear_tube"},
        {"id": "L_Chr2", "pos": (7.55,    1.80, CEIL_CHARLIE - 0.02), "sx": 1.20, "sy": 0.14, "power": 90.0, "temp": "neutral", "style": "linear_tube"},
        # Pasillo 12 (2.95 m) y Vestíbulo Norte (2.42 m)
        {"id": "L_P12_1","pos": (1.50,    3.50, CEIL_P12 - 0.02),    "sx": 0.60, "sy": 1.20, "power": 100.0, "temp": "warm", "style": "panel"},
        {"id": "L_P12_2","pos": (1.50,    9.50, CEIL_P12 - 0.02),    "sx": 0.60, "sy": 1.20, "power": 100.0, "temp": "warm", "style": "panel"},
        {"id": "L_P12_3","pos": (1.50,   15.50, CEIL_P12 - 0.02),    "sx": 0.60, "sy": 1.20, "power": 100.0, "temp": "warm", "style": "panel"},
        {"id": "L_Vest", "pos": (1.50,   21.10, CEIL_VEST_N - 0.02), "sx": 0.60, "sy": 0.60, "power": 70.0,  "temp": "warm", "style": "panel"},
        # Depósitos 1 (3.05 m) y 2 (2.48 m)
        {"id": "L_Dep1", "pos": (5.15,   11.45, CEIL_DEP1 - 0.02),   "sx": 0.28, "sy": 0.28, "power": 95.0,  "temp": "neutral", "style": "round_surface"},
        {"id": "L_Dep2", "pos": (5.15,   14.20, CEIL_DEP2 - 0.02),   "sx": 0.28, "sy": 0.28, "power": 75.0,  "temp": "neutral", "style": "round_surface"},
        # Aula Delta (Zona 10, 2.68 m, 2 tubos LED lineales N-S foto 12)
        {"id": "L_Dlt1", "pos": (4.85,   20.30, CEIL_DELTA - 0.02),  "sx": 0.14, "sy": 1.20, "power": 75.0,  "temp": "neutral", "style": "linear_tube"},
        {"id": "L_Dlt2", "pos": (4.85,   22.05, CEIL_DELTA - 0.02),  "sx": 0.14, "sy": 1.20, "power": 75.0,  "temp": "neutral", "style": "linear_tube"},
        # Aula Eco (Zona 11, 2.46 m, 4 plafones LED circulares foto 15)
        {"id": "L_Eco1", "pos": (-12.00, 20.45, CEIL_ECO - 0.02),    "sx": 0.28, "sy": 0.28, "power": 115.0, "temp": "neutral", "style": "round_surface"},
        {"id": "L_Eco2", "pos": (-8.65,  20.45, CEIL_ECO - 0.02),    "sx": 0.28, "sy": 0.28, "power": 115.0, "temp": "neutral", "style": "round_surface"},
        {"id": "L_Eco3", "pos": (-5.30,  20.45, CEIL_ECO - 0.02),    "sx": 0.28, "sy": 0.28, "power": 115.0, "temp": "neutral", "style": "round_surface"},
        {"id": "L_Eco4", "pos": (-1.95,  20.45, CEIL_ECO - 0.02),    "sx": 0.28, "sy": 0.28, "power": 115.0, "temp": "neutral", "style": "round_surface"},
    ]

    return {
        "W": W,
        "WALL_H": WALL_H,
        "HIGH_WALL_H": HIGH_WALL_H,
        "TOWER_STAIR_WALL_H": TOWER_STAIR_WALL_H,
        "CEIL_Z": CEIL_Z,
        "CEIL_HIGH": CEIL_HIGH,
        "CEIL_JEF": CEIL_JEF,
        "CEIL_AB": CEIL_AB,
        "CEIL_CHARLIE": CEIL_CHARLIE,
        "CEIL_DELTA": CEIL_DELTA,
        "CEIL_ECO": CEIL_ECO,
        "CEIL_VEST_N": CEIL_VEST_N,
        "CEIL_DEP1": CEIL_DEP1,
        "CEIL_DEP2": CEIL_DEP2,
        "DOOR_H": DOOR_H,
        "DOUBLE_DOOR_H": DOUBLE_DOOR_H,
        "Y_VEST_TOP": Y_VEST_TOP,
        "PB_Z": PB_Z,
        "LAND_Z": LAND_Z,
        "floors": floors,
        "ceilings": ceilings,
        "exterior_roofs": exterior_roofs,
        "walls": walls,
        "columns": columns,
        "plaques": plaques,
        "classrooms": classrooms,
        "lights": lights,
    }


if __name__ == "__main__":
    spec = build_planta_alta_spec()
    print(
        f"[planta_alta_3d_spec] OK: {len(spec['floors'])} losas, {len(spec['walls'])} muros, "
        f"{len(spec['ceilings'])} techos interiores, {len(spec['exterior_roofs'])} cubiertas exteriores, "
        f"{len(spec['classrooms'])} aulas, {len(spec['plaques'])} placas, {len(spec['lights'])} luminarias."
    )
