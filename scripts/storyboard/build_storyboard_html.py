"""
scripts/storyboard/build_storyboard_html.py

Construye el paquete interactivo 100% autocontenido y portable del
Storyboard Tecnico del IUAC en:
    01_Entregables y Finales/Storyboard_IUAC/index.html

Incluye:
  - 48 fotogramas finales (1.1–1.4 NB + 1.5–7.5 3D L4 + Nano Banana 16:9) en img/final/v{T}_{N}.jpg
  - Renders verídicos base 3D (Colab T4 · Blender 4.5.9 + AgX) en img/raw/v{T}_{N}_raw.jpg
  - Logos reales institucionales (IUAC / INAC) en img/logos/
  - Comparador Antes/Despues interactivo (drag slider), modo Slideshow,
    vista Overlays (logos + lema final), Biblia Visual, Catalogo [ESC-01..07],
    Mapa Maestro de Continuidad, copiado 1-clic de prompts y @media print PDF.

Uso:
    python scripts/storyboard/build_storyboard_html.py
    python scripts/storyboard/build_storyboard_html.py --verify-only
    python scripts/storyboard/build_storyboard_html.py --backup-drive
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parents[2]
_SCRIPTS_DIR = PROJECT_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
RAW_DIR = PROJECT_ROOT / "renders" / "storyboard" / "raw"
FINAL_DIR = PROJECT_ROOT / "renders" / "storyboard" / "final"
OUT_ROOT = PROJECT_ROOT / "01_Entregables y Finales" / "Storyboard_IUAC"
DRIVE_BACKUP = Path(r"G:\Mi unidad\Planos IUAC\01_Entregables y Finales\Storyboard_IUAC")

LOGO_IUAC_SRC = PROJECT_ROOT / "03_Recursos y Scripts" / "Recursos" / "logo_iuac_tight.png"
LOGO_INAC_SRC = PROJECT_ROOT / "renders" / "logos" / "logo_inac_frente_estudio.png"

# ---------------------------------------------------------------------------
# DATOS DEL STORYBOARD (7 Tomas / 48 Vinetas / 4 min 14 s)
# ---------------------------------------------------------------------------
SCENES_CATALOG: list[dict[str, str]] = [
    {
        "code": "ESC-01",
        "title": "Cielo abierto de Anzoátegui y vista satelital 3D",
        "palette": "Azul cielo vibrante, nube blanca definida, sol cenital limpio sobre pista y terminales.",
        "color": "#2563eb",
    },
    {
        "code": "ESC-02",
        "title": "Complejo aeroportuario (Terminal, CEMAE, INAC, IUAC)",
        "palette": "Luz solar diurna de alto contraste, arquitectura blanca/gris y concreto aeronáutico.",
        "color": "#0284c7",
    },
    {
        "code": "ESC-03",
        "title": "Planta Alta IUAC (pasillo principal y aulas)",
        "palette": "Luz natural de ventanales + LED cálido-neutro, pisos pulidos, paredes claras, ambiente activo.",
        "color": "#0d9488",
    },
    {
        "code": "ESC-04",
        "title": "Expansión (Planta Baja Este, Torre y Aproximación)",
        "palette": "Visualización arquitectónica ejecutiva, luz blanca nítida, vidrios limpios y líneas modernas.",
        "color": "#3b82f6",
    },
    {
        "code": "ESC-05",
        "title": "Planta Baja (halls, 2 aulas IT y aula-taller)",
        "palette": "Luz blanca neutra en aulas de cómputo; iluminación industrial con contraste metálico en taller.",
        "color": "#64748b",
    },
    {
        "code": "ESC-06",
        "title": "Simuladores (Aproximación, Torre y balconcillo)",
        "palette": "Interior oscuro controlado, luz ambiental fría azul/cian y brillo nítido en pantallas radar.",
        "color": "#06b6d4",
    },
    {
        "code": "ESC-07",
        "title": "Exterior de Torre y horizonte terrestre de Anzoátegui",
        "palette": "Transición de luz fría interior a hora dorada cálida en cielo despejado, sin mar.",
        "color": "#f59e0b",
    },
]

CONTINUITY_MAP: list[dict[str, Any]] = [
    {"toma": 1, "title": "Apertura: Nube de frente, avión paralelo y zoom satelital", "duration": "10 s (0:00–0:10)", "sec": 10, "vinetas": "1.1 a 1.5 (5)", "move": "Nube de frente (sol 45° izq.) → Avión paralelo destruye nube → Cielo azul → Zoom-in cenital", "esc": "ESC-01", "accent": "#2563eb", "gradient": "linear-gradient(90deg, #1d4ed8, #38bdf8)"},
    {"toma": 2, "title": "Órbita real 270°→90° e ingreso FPV a Planta Alta", "duration": "44 s (0:10–0:54)", "sec": 44, "vinetas": "2.1 a 2.8 (8)", "move": "Órbita 270° (izq.) → 90° (der.) → Ingreso FPV, subida escalera curva y llegada a PA", "esc": "ESC-02", "accent": "#0284c7", "gradient": "linear-gradient(90deg, #0284c7, #38bdf8)"},
    {"toma": 3, "title": "Planta Alta: Evolución 2–3 años", "duration": "30 s (0:54–1:24)", "sec": 30, "vinetas": "3.1 a 3.7 (7)", "move": "Pasillo PA → Aulas Alfa, Bravo, Charlie, Delta y Eco → Descenso a recepción PB", "esc": "ESC-03", "accent": "#0d9488", "gradient": "linear-gradient(90deg, #0d9488, #5eead4)"},
    {"toma": 4, "title": "Propuesta de expansión", "duration": "26 s (1:24–1:50)", "sec": 26, "vinetas": "4.1 a 4.3 (3)", "move": "Segunda entrada PB → Grúa ascendente Torre → Plano ejecutivo", "esc": "ESC-04", "accent": "#3b82f6", "gradient": "linear-gradient(90deg, #2563eb, #93c5fd)"},
    {"toma": 5, "title": "Recorrido Planta Baja (IT, Taller) y dron continuo a APP", "duration": "58 s (1:50–2:48)", "sec": 58, "vinetas": "5.1 a 5.13 (13)", "move": "Steadicam PB → IT1, IT2, Taller Kilo → Dron continuo 8 planos hasta umbral APP", "esc": "ESC-05", "accent": "#64748b", "gradient": "linear-gradient(90deg, #64748b, #94a3b8, #0ea5e9)"},
    {"toma": 6, "title": "Simuladores: APP, transición persianas TWR y Torre", "duration": "48 s (2:48–3:36)", "sec": 48, "vinetas": "6.1 a 6.7 (7)", "move": "Sala APP → Radar → Persianas blackout + proyectores Epson TWR → Balconcillo", "esc": "ESC-06", "accent": "#06b6d4", "gradient": "linear-gradient(90deg, #0f172a, #0891b2, #38bdf8, #f59e0b)"},
    {"toma": 7, "title": "Cierre simétrico: Horizonte y estela", "duration": "38 s (3:36–4:14)", "sec": 38, "vinetas": "7.1 a 7.5 (5)", "move": "Retroceso + giro + tilt up → Dolly out + crane up", "esc": "ESC-07", "accent": "#f59e0b", "gradient": "linear-gradient(90deg, #d97706, #f59e0b, #fde68a)"},
]

TOMAS_META: dict[int, dict[str, str]] = {
    1: {
        "title": "Toma 1 — Apertura: Nube de Frente, Sol Ocluido, Avión Paralelo y Zoom-in Satelital",
        "duration": "10 s (0:00–0:10)",
        "esc": "ESC-01",
        "intent": "Instalar limpieza institucional y el motivo visual maestro (nube monumental de frente + sol a 45° izquierda ocluido + avión paralelo destruyendo la nube). El paso rasante en perfil lateral desgarra la nube, revela el cielo azul radiante y dispara el zoom-in cenital al frente del Terminal que enlaza sin corte con la Toma 2.",
    },
    2: {
        "title": "Toma 2 — Órbita Estratégica y Ecosistema Aeronáutico (CEMAE e INAC)",
        "duration": "44 s (0:10–0:54)",
        "esc": "ESC-02",
        "intent": "Arco orbital real de 270° (izquierda/Oeste) a 90° (derecha/Este) centrado en el Terminal IUAC / BAER protagonista — basado en el Banco de Fotos Reales, con techos terracota, anexo CEMAE y Ala Este INAC — seguido de un recorrido continuo de dron FPV que desciende al portal azul, sube ambos tramos de la escalera curva vidriada y se nivela en el vestíbulo de Planta Alta justo antes de 3.1.",
    },
    3: {
        "title": "Toma 3 — Interior de Planta Alta: Evolución de los Últimos 2 a 3 Años",
        "duration": "30 s (0:54–1:24)",
        "esc": "ESC-03",
        "intent": "Documentar con realismo arquitectónico (sin transición 2D a 3D) el crecimiento real de Planta Alta recorriendo las 5 aulas (Alfa, Bravo, Charlie con estudiantes, Delta y Eco). Cierra entrando por las puertas dobles abiertas hacia la recepción de Planta Baja y mostrando su pasillo principal, enlazando con la segunda entrada de Planta Baja en la Toma 4.",
    },
    4: {
        "title": "Toma 4 — Propuesta de Expansión: Planta Baja Este, Torre y Aproximación",
        "duration": "26 s (1:24–1:50)",
        "esc": "ESC-04",
        "intent": "Abre con la entrada a la segunda entrada de Planta Baja (puertas dobles acristaladas hacia el pasillo del Ala Este) e invita de forma ejecutiva y visual a dimensionar proporciones, volumetría y articulación entre espacios actuales y proyectados.",
    },
    5: {
        "title": "Toma 5 — Recorrido de Planta Baja y Transición Dron Continua a Simuladores",
        "duration": "58 s (1:50–2:48)",
        "esc": "ESC-05",
        "intent": "Exhibir la capacidad operativa y distribución técnica de planta baja (2 aulas IT y aula-taller Kilo) seguida de una secuencia dron continua de 8 planos (5.5–5.12) que cruza Planta Baja, recepción, pórtico/escalera curva, Pasillo 12, escalera Ojo de Buey y reja roja del Piso 2 hasta el umbral azul del Simulador de Aproximación (5.13).",
    },
    6: {
        "title": "Toma 6 — Simuladores: Aproximación y Transición Real → Simulador en Torre",
        "duration": "48 s (2:48–3:36)",
        "esc": "ESC-06",
        "intent": "Posicionar los simuladores como núcleo tecnológico de alta inversión en el oriente del país. Avanza desde la sala de Aproximación (6.1–6.2) hacia la Torre de Control mostrando la transición física de vista real a modo simulador: persianas blackout bajando a media altura (6.3) y proyectores láser Epson del techo encendiéndose sobre las pantallas panorámicas 360° (6.4), cerrando en el balconcillo hacia la Toma 7.",
    },
    7: {
        "title": "Toma 7 — Cierre Simétrico: Horizonte de Anzoátegui, Avión, Estela y Logos",
        "duration": "38 s (3:36–4:14)",
        "esc": "ESC-07",
        "intent": "Cerrar el ciclo en simetría exacta con la Toma 1 sobre el horizonte terrestre de Anzoátegui (sin mar ni costa), culminando con los logos corporativos y el lema \"Formando una generación sin límites\".",
    },
}

SHOTS: list[dict[str, Any]] = [
    # TOMA 1
    {
        "id": "v1_1", "code": "1.1", "toma": 1, "time": "0:00–0:03", "esc": "ESC-01", "has_raw": False, "is_3d_l4": False, "lens": "50 mm",
        "title": "Mega close-up de nubes blanco algodón (sol ocluido)",
        "intent": "Ultra close-up luminoso (high-key) mirando de frente 2 volúmenes gigantes de nube cúmulo blanco algodón puro que llenan el 100% del cuadro (cero cielo azul). Sombras perla ultra suaves y muy bajo contraste (cero gris tormenta); el sol a 45° arriba-izquierda queda ocluido detrás de la curva izquierda.",
        "prompt": "Ultra-photorealistic 16:9 high-key aerial macro close-up photograph looking dead-on at just 1–2 gigantic pillowy pure cotton-white cumulus cloud billows filling 100% of the frame edge-to-edge (zero blue sky). Very low contrast with ultra-soft, lifted pearl-white and pastel shadows (zero dark gray or storm clouds). Bright midday sun occluded softly behind the upper-left cloud curve at 45 degrees casts a silky warm-white halo across the uncluttered luminous white center for logo placement. No aircraft, no land, no ocean, no text, no logos, no watermarks.",
        "source_note": "Nano Banana · Mega close-up high-key (sol 45° izq.)",
        "overlay": "logos_intro",
    },
    {
        "id": "v1_2", "code": "1.2", "toma": 1, "time": "0:03–0:04.5", "esc": "ESC-01", "has_raw": False, "is_3d_l4": False, "lens": "35 mm",
        "title": "Avión en macro extremo volando hacia la derecha",
        "intent": "Continuidad exacta desde 1.1 (mismas nubes blanco algodón de bajo contraste y sol a 45° arriba-izquierda, aún cero azul). El avión comercial blanco sin marcas irrumpe estrictamente de izquierda a derecha en perfil lateral de 90° a 1–2 metros del lente ocupando ~85–90% del encuadre (nariz recortada fuera derecha, cola fuera izquierda, turbina con entrada mirando a la derecha y escape a la izquierda).",
        "prompt": "Ultra-photorealistic 16:9 high-key extreme full-frame macro close-up (camera 1.5–2 meters from fuselage) preserving exact Shot 1.1 cotton-white low-contrast clouds and soft 45-degree upper-left sun glow (zero blue sky yet). Pure white unmarked commercial twin-engine jetliner flies strictly LEFT-TO-RIGHT (heading right) filling 85–90% of the vertical height and 100% of the width in strict 90-degree horizontal side profile: turbofan air intake facing RIGHT, exhaust cone pointing LEFT, swept wing trailing LEFT, nose cropped past right edge, tail cropped past left edge. Silky white vapor wisps whipping leftward off the wing with subtle speed blur, zero red decals, zero text, no logos, no watermarks.",
        "source_note": "Nano Banana · Macro extremo izquierda→derecha desde 1.1",
        "overlay": "",
    },
    {
        "id": "v1_3", "code": "1.3", "toma": 1, "time": "0:04.5–0:06", "esc": "ESC-01", "has_raw": False, "is_3d_l4": False, "lens": "35 mm",
        "title": "Cola macro igual de cerca saliendo hacia la derecha",
        "intent": "0.5 s después de 1.2: volando estrictamente de izquierda a derecha y manteniendo exactamente el mismo diámetro gigante de fuselaje que 1.2. El cono de cola y estabilizador apuntan a la izquierda y la gigantesca aleta vertical se recorta fuera del borde superior, mientras los vórtices desgarran la nube blanca abriendo el cielo azul a la izquierda.",
        "prompt": "Ultra-photorealistic 16:9 high-key extreme macro close-up continuing 0.5 seconds after Shot 1.2 (strict LEFT-TO-RIGHT flight direction, matching exact giant fuselage diameter of Shot 1.2). Colossal pure-white rear fuselage exits past the right edge, tapered tail cone and APU exhaust pointing LEFT, gigantic vertical tail fin heavily cropped past the top border. On the left behind the tail cone, voluminous pure cotton-white swirling vortices tear open the low-contrast white clouds to reveal vibrant daylight blue sky under soft 45-degree upper-left sun glow. Zero dark gray storm clouds, no text, no decals, no logos, no watermarks.",
        "source_note": "Nano Banana · Continuidad macro desde 1.2",
        "overlay": "",
    },
    {
        "id": "v1_4", "code": "1.4", "toma": 1, "time": "0:06–0:07.5", "esc": "ESC-01", "has_raw": False, "is_3d_l4": False, "lens": "28 mm",
        "title": "Dispersión masiva y marcada de nubes hacia el cielo azul",
        "intent": "El avión ya salió por la derecha. Dos enormes vórtices turbulentos contra-rotatorios y masivas oleadas de nube blanco algodón puro se apartan violentamente hacia los bordes superior e inferior, abriendo un amplio corredor central de cielo azul brillante y radiante antes del picado cenital de 1.5.",
        "prompt": "Ultra-photorealistic 16:9 high-key cinema frame just after the giant jetliner exits right (no aircraft in frame). Massive, bold, unmistakable cloud dispersion: huge thick counter-rotating spiral vortex plumes and explosive billows of pure cotton-white vapor violently parted upward and downward, carving a wide vibrant corridor of crystal-clear daylight blue sky (~65–72% clear sky) spanning edge-to-edge. Ultra-soft pearl shadows, zero dark gray storm clouds, warm bright midday sun glowing at 45 degrees upper-left. No land, no ocean, no text, no logos, no watermarks.",
        "source_note": "Nano Banana · Dispersión marcada desde 1.3",
        "overlay": "",
    },
    {
        "id": "v1_5", "code": "1.5", "toma": 1, "time": "0:07.5–0:10", "esc": "ESC-01", "has_raw": True, "is_3d_l4": True, "lens": "28 mm",
        "title": "Satelital cenital desde gran altura (≈620 m) al Terminal SVBC",
        "intent": "Tras abrirse el cielo, descendemos en plano satelital casi cenital (85°–90°) desde mucho más alto (~650 m), mostrando el complejo completo de SVBC con las dos pistas cruzadas en X, plataforma, hangares, anexo CEMAE y trama urbana de Barcelona, manteniendo el frente (landside) del Terminal IUAC / BAER orientado hacia abajo.",
        "prompt": "Ultra-photorealistic 16:9 high-altitude (~650m) nearly straight-down (85–90 degree zenithal) 3D satellite aerial view of General Jose Antonio Anzoategui International Airport (SVBC) in Barcelona, Venezuela. Front landside of the IUAC/BAER Terminal faces the bottom edge (~13% of frame width: terracotta-red roofs, royal-blue walls, red front canopy, semicircular tower, Bismarckia palm plaza, parking, and horizontal Av. Aeropuerto). Full airport scale surrounds it: general aviation apron, intersecting X runways, gray-roofed hangars and CEMAE annex on the right, inland savanna plains and Barcelona urban street grid on all sides. Subtle white cloud wisps clearing strictly at the outermost corners. Strictly inland — zero ocean, no sea, no coastline, no text, no labels, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Cenital SVBC",
        "overlay": "",
    },
    # TOMA 2
    {
        "id": "v2_1", "code": "2.1", "toma": 2, "time": "0:10–0:18", "esc": "ESC-02", "has_raw": True, "is_3d_l4": True, "lens": "28 mm",
        "title": "Órbita 270° (Izquierda / Ala Oeste) y conectividad",
        "intent": "Inicio del arco orbital desde el flanco izquierdo/oeste del Terminal IUAC / BAER protagonista: muestra los estacionamientos techados metálicos reales, el ala oeste con volado gris y franja tricolor (sin texto), techos terracota, marquesina roja, torre semicircular de vidrio y Torre de Control, con plataforma, avionetas y pista atrás.",
        "prompt": "Ultra-photorealistic 16:9 midday aerial drone photograph from the west/left flank (270-degree side arc) looking left-to-right along the hero IUAC/BAER Terminal in Barcelona, Venezuela. Left foreground shows the real metallic covered parking shelters and west wing with gray overhang and clean yellow-blue-red tricolor band (zero text). Center features royal-blue walls with white trim stripes, terracotta-red roofs, and red-framed Control Tower cab; right features the solid-red front canopy (zero text), 3-story semicircular turquoise-blue glass staircase tower, Bismarckia palms, and gatehouse. Active apron with parked light aircraft, runway, inland savanna, and Turimiquire mountains behind under vivid midday blue sky. Strictly inland, no ocean, no sea, no coastline, no text, no logos, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Órbita Oeste 270°",
        "overlay": "connectivity",
    },
    {
        "id": "v2_2", "code": "2.2", "toma": 2, "time": "0:18–0:25", "esc": "ESC-02", "has_raw": True, "is_3d_l4": True, "lens": "28 mm",
        "title": "Órbita frontal (izq.→centro) — Terminal y CEMAE",
        "intent": "Avance horario cruzando el frente del Terminal protagonista con la marquesina roja, torre semicircular de vidrio, techos terracota, isleta real de palmeras Bismarckia, bancas azules, pedestal blanco y barrera/garita abajo; a la derecha se integra el anexo blanco-gris CEMAE y los hangares, con horizonte 100% terrestre interior.",
        "prompt": "Ultra-photorealistic 16:9 midday aerial drone photograph crossing the front of the hero IUAC/BAER Terminal (terracotta-red roofs, royal-blue walls with white stripes, clean tricolor west wing, solid-red front canopy without text, 3-story semicircular turquoise-blue glass tower, red-framed Control Tower cab). Lower foreground shows the real geometric lawn islands, Bismarckia palms, blue benches, white pedestal, and barrier gatehouse. Right third links the white-and-gray CEMAE annex building and gray-roofed hangars directly to the apron and runway behind, backed by inland Barcelona savanna and Turimiquire mountains under a bright midday blue sky. Strictly inland, no ocean, no sea, no coastline, no text, no logos, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Órbita Frontal",
        "overlay": "",
    },
    {
        "id": "v2_3", "code": "2.3", "toma": 2, "time": "0:25–0:32", "esc": "ESC-02", "has_raw": True, "is_3d_l4": True, "lens": "28 mm",
        "title": "Órbita 45° (Frente-Derecha) — Terminal y Ala Este / INAC",
        "intent": "Continuación horaria hacia 45° frente-derecha destacando el Ala Este azul rey (oficina INAC / IUAC): jardineras amarillas reales con arbustos tropicales, columnas cilíndricas grises, ventanales limpios, barandas rojas de azotea y gran árbol verde, manteniendo la torre semicircular de vidrio, marquesina roja, techos terracota y Torre de Control.",
        "prompt": "Ultra-photorealistic 16:9 midday aerial drone photograph at a 45-degree front-right three-quarter angle tightly showcasing the royal-blue East Wing (INAC/IUAC) of the hero Terminal: crisp white horizontal trim stripes, yellow-curbed planters with green tropical shrubs, gray cylindrical columns, dark-glass doors/windows, red rooftop railings, and large corner tree. Keeps the 3-story semicircular turquoise-blue glass tower and solid-red canopy (zero text) on the left, terracotta-red roofs, red-framed Control Tower cab with red exterior stairs, Bismarckia-lined parking lot below, active apron/runway behind, and strictly inland Barcelona plains and Turimiquire mountains. No ocean, no coastline, no text, no logos, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Órbita 45° Ala Este",
        "overlay": "",
    },
    {
        "id": "v2_4", "code": "2.4", "toma": 2, "time": "0:32–0:39", "esc": "ESC-02", "has_raw": True, "is_3d_l4": True, "lens": "26 mm",
        "title": "Órbita 90° (Derecha / Lado Este) — Convergencia del ecosistema",
        "intent": "Cierre de la órbita exterior alcanzando el flanco derecho/este (85°–90°) mirando de derecha a izquierda todo el Terminal protagonista: fachada este azul rey con franjas blancas, brocales amarillos con Ixoras rojas y árbol real, techos terracota, Torre de Control, estacionamiento con palmeras Bismarckia y garita a la izquierda, y jet/hangares/pista atrás.",
        "prompt": "Ultra-photorealistic 16:9 midday aerial drone photograph from the right/east flank (~85–90 degrees) looking right-to-left along the entire hero IUAC/BAER Terminal. Right foreground displays the royal-blue east lateral wall, white trim stripes, yellow curbs with red Ixora bushes, red rooftop railings, and large green tree; center shows terracotta-red roofs and red-framed Control Tower cab; left shows the semicircular turquoise-blue glass staircase tower, solid-red canopy (zero text), Bismarckia palm parking lot, and gatehouse. Behind: concrete apron with parked white business jet, gray-roofed hangars, asphalt runway, and strictly inland Barcelona valley and Turimiquire mountains beneath a clean bright azure upper sky strip. No ocean, no river, no coastline, no text, no logos, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Órbita Este 90°",
        "overlay": "ecosystem",
    },
    {
        "id": "v2_5", "code": "2.5", "toma": 2, "time": "0:39–0:43", "esc": "ESC-02", "has_raw": True, "is_3d_l4": True, "lens": "20 mm",
        "title": "Descenso FPV hacia el acceso azul de escaleras",
        "intent": "El dron FPV desciende a ras de asfalto desde la órbita frontal y vuela directo hacia el portal techado azul rey de acceso a las escaleras: a la izquierda domina la torre semicircular real con ventanales turquesa y el borde de la marquesina roja; a la derecha las jardineras amarillas, columnas grises y ventanales limpios.",
        "prompt": "Ultra-photorealistic 16:9 20mm wide-angle dynamic FPV drone shot skimming low across the weathered asphalt parking lot and flying straight into the covered royal-blue textured entrance portal leading to the interior staircase. Left features the iconic 3-story semicircular royal-blue tower with rectangular turquoise-tinted glass panes and edge of the solid-red canopy; right displays real yellow-curbed planters with green tropical shrubs, round gray concrete columns, and clean dark turquoise glass windows and doors. Crisp bright midday sunlight outside contrasting with cool shadow inside the vestibule. Strictly inland, no ocean, no text, no stickers, no logos, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Portal FPV",
        "overlay": "",
    },
    {
        "id": "v2_6", "code": "2.6", "toma": 2, "time": "0:43–0:47", "esc": "ESC-02", "has_raw": True, "is_3d_l4": True, "lens": "18 mm",
        "title": "Ascenso FPV por 1er tramo de escalera curva (ventanales azules)",
        "intent": "Dentro de la torre semicircular vidriada, el dron FPV planea hacia adelante y arriba sobre el primer tramo de la escalera curva real: escalones de terrazo renovados con cintas antideslizantes amarillas, pasamanos negro, muros dos tonos (gris/blanco) y ventanales turquesa panorámicos con vista real al estacionamiento y palmeras Bismarckia.",
        "prompt": "Ultra-photorealistic 16:9 20mm wide-angle FPV drone interior photograph gliding forward and upward along the first flight of the curved terrazzo staircase inside the 3-story semicircular glass tower. Spotless light-cream terrazzo steps with crisp yellow anti-slip nosing strips, sleek black steel handrail on the right, two-tone slate-gray and white curved walls, double-height turquoise-blue tinted panoramic windows pouring vivid midday daylight across the stairs. Lower-right windows reveal real continuity to the inland airport parking lot and silvery-blue Bismarckia palms. No text, no stickers, no logos, no ocean, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Escalera Curva",
        "overlay": "",
    },
    {
        "id": "v2_7", "code": "2.7", "toma": 2, "time": "0:47–0:51", "esc": "ESC-02", "has_raw": True, "is_3d_l4": True, "lens": "20 mm",
        "title": "Ascenso FPV por 2do tramo rumbo a Planta Alta",
        "intent": "Giro en el descanso y ascenso continuo FPV por el segundo tramo recto de escaleras hacia el acceso superior de Planta Alta: escalones de terrazo limpios con cintas amarillas, muro izquierdo gris/blanco, baranda metálica negra a la derecha, luminarias LED lineales y puertas dobles blancas impecables con muro superior completamente limpio.",
        "prompt": "Ultra-photorealistic 16:9 22mm wide-angle FPV drone interior photograph ascending smoothly up the second flight of stairs toward the Planta Alta landing. Spotless renovated terrazzo steps with yellow anti-slip nosing strips, slate-gray and white two-tone left wall, sleek black steel handrail on the right overlooking the stair atrium, clean linear white ceiling LEDs, white double doors and adjacent gray door frame at the top landing, and a 100% blank spotless white upper wall. Zero signage, zero garland, zero text, zero logos, zero watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Tramo Superior PA",
        "overlay": "",
    },
    {
        "id": "v2_8", "code": "2.8", "toma": 2, "time": "0:51–0:54", "esc": "ESC-02", "has_raw": True, "is_3d_l4": True, "lens": "20 mm",
        "title": "Llegada al vestíbulo de Planta Alta (antes de 3.1)",
        "intent": "El dron FPV se nivela en el vestíbulo superior de Planta Alta marcando con claridad el escenario justo antes de enfilar al pasillo principal (3.1): piso de terrazo beige idéntico a 3.1, muros gris/blanco, remate de baranda negra abajo-derecha, ventanal triple turquesa con vista a la azotea terracota y pista interior, y arranque del pasillo a la izquierda.",
        "prompt": "Ultra-photorealistic 16:9 24mm eye-level architectural interior photograph where the FPV drone levels out in the renovated Planta Alta stair landing and lobby just before entering the main corridor of Shot 3.1. Polished light-beige terrazzo tile floor with black baseboard, spotless two-tone slate-blue-gray and white walls, lower-right black steel stair handrail, gray doorway, and iconic triple rectangular turquoise-blue tinted panoramic window overlooking the terracotta-red rooftop terrace, royal-blue exterior wall, apron light pole, and strictly inland runway/hills. Left side opens seamlessly into the bright linear-LED main Planta Alta corridor. No ocean, no text, no logos, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Vestíbulo PA",
        "overlay": "",
    },
    # TOMA 3
    {
        "id": "v3_1", "code": "3.1", "toma": 3, "time": "0:54–0:58", "esc": "ESC-03", "has_raw": True, "is_3d_l4": True, "lens": "22 mm",
        "title": "Plano 3.1: Pasillo principal de Planta Alta",
        "intent": "Establecer orden, amplitud y profundidad. Travelling frontal estable a altura de la vista (1.60 m, lente 28 mm) en perspectiva central simétrica por el eje del pasillo principal.",
        "prompt": "Cinematic 16:9 architectural interior shot of a wide, modern upper-floor corridor in a civil aviation university institute. Symmetrical one-point perspective, polished light-toned tile floors reflecting linear ceiling LED lights, spotless white walls with subtle navy blue institutional accents, glass and light-wood classroom doors along both sides. Balanced natural and architectural lighting, clean contemporary atmosphere, shot on 28mm lens, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Pasillo PA",
        "overlay": "",
    },
    {
        "id": "v3_2", "code": "3.2", "toma": 3, "time": "0:58–1:02", "esc": "ESC-03", "has_raw": True, "is_3d_l4": True, "lens": "17.5 mm",
        "title": "Plano 3.2: Aula Alfa — Espacios acondicionados",
        "intent": "Mostrar acabados, mobiliario y aprovechamiento espacial. Paneo lateral suave (45°) y ligero push-in entrando a Aula Alfa recién habilitada con luz natural y equipamiento limpio.",
        "prompt": "Cinematic 16:9 medium-wide interior shot of a newly renovated modern university classroom for civil aviation studies. Neatly aligned ergonomic student desks and chairs, clean whiteboard and wall-mounted digital display at the front, glossy light floors, wide windows with blinds admitting warm natural daylight blended with crisp white LED ceiling panels. Contemporary, orderly, bright aesthetic, no readable text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Aula Alfa PA",
        "overlay": "",
    },
    {
        "id": "v3_3", "code": "3.3", "toma": 3, "time": "1:02–1:06", "esc": "ESC-03", "has_raw": True, "is_3d_l4": True, "lens": "17.5 mm",
        "title": "Plano 3.3: Aula Bravo — Ampliación académica",
        "intent": "Mostrar la continuidad de aulas recuperadas en Planta Alta con el Aula Bravo: icónicas persianas verticales azul rey con aire acondicionado split arriba, pizarra de marco de madera, cielo raso acústico con LED lineales y pupitres ordenados sobre piso beige impecable.",
        "prompt": "Ultra-photorealistic 16:9 eye-level 22mm architectural interior photograph of the renovated Aula Bravo classroom on the upper floor of an aviation institute. Modular acoustic drop-ceiling with recessed linear white LED fixtures, spotless white walls, centered wood-framed whiteboard, long row of royal-blue vertical window blinds along the right wall with soft natural daylight filtering through and a clean white split AC unit above, pristine light-beige ceramic tile floor, and orderly rows of light-wood student desks on black steel frames. No text, no logos, no clutter, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Aula Bravo PA",
        "overlay": "",
    },
    {
        "id": "v3_4", "code": "3.4", "toma": 3, "time": "1:06–1:11", "esc": "ESC-03", "has_raw": True, "is_3d_l4": True, "lens": "21 mm",
        "title": "Plano 3.4: Aula Charlie — Incremento de actividad estudiantil",
        "intent": "Evidenciar el crecimiento de matrícula de los últimos 2 a 3 años. Travelling lateral suave dentro de Aula Charlie activa con estudiantes jóvenes en uniforme aeronáutico blanco impecable y un instructor.",
        "prompt": "Cinematic 16:9 documentary-style medium-wide shot inside a bright, modern civil aviation university classroom. An instructor stands at the front explaining while an engaged group of young adult students wearing crisp white aviation uniform shirts with navy blue details sit at their desks taking notes and participating actively. Natural daylight, shallow cinematic depth of field, authentic professional energy, natural faces, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Aula Charlie PA",
        "overlay": "",
    },
    {
        "id": "v3_5", "code": "3.5", "toma": 3, "time": "1:11–1:15", "esc": "ESC-03", "has_raw": True, "is_3d_l4": True, "lens": "18 mm",
        "title": "Plano 3.5: Aula Delta — Espacios modulares acondicionados",
        "intent": "Ingreso por la puerta marmoleada característica (totalmente limpia, sin carteles) al Aula Delta en Planta Alta, destacando piso de terrazo beige pulido, pizarra de marco de madera, split de aire acondicionado y filas ordenadas de pupitres madera/blanco.",
        "prompt": "Ultra-photorealistic 16:9 eye-level 22mm architectural interior photograph stepping into the renovated Aula Delta classroom on the upper floor. Right foreground frames the open clean white-and-gray veined marble door (completely blank, no signs). Spotless white walls, wood-framed whiteboard on the front wall, unbranded white split AC unit high left, modular acoustic drop-ceiling with recessed linear LED lights, pristine light-beige terrazzo tile floor, and neat orderly rows of light-wood and white-topped student desks on black steel frames. No text, no posters, no logos, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Aula Delta PA",
        "overlay": "",
    },
    {
        "id": "v3_6", "code": "3.6", "toma": 3, "time": "1:15–1:19", "esc": "ESC-03", "has_raw": True, "is_3d_l4": True, "lens": "18 mm",
        "title": "Plano 3.6: Aula Eco — Aula amplia y equipamiento docente",
        "intent": "Recorrido amplio por Aula Eco en Planta Alta mostrando iluminación LED circular en techo acústico, pupitres ordenados, escritorio docente junto a la pizarra, puerta doble de madera al fondo, mesón metálico y característico gabinete amarillo limpio.",
        "prompt": "Ultra-photorealistic 16:9 eye-level 20mm architectural interior photograph of the renovated spacious Aula Eco classroom on the upper floor. Modular acoustic drop-ceiling with recessed circular LED downlights, spotless bare white walls, polished light-beige terrazzo tile floor, orderly rows of light-wood student desks on black steel frames, gray teacher desk and black ergonomic swivel chair beside the wood-framed whiteboard on the right, clean brown wood double door on the far wall, stainless-steel work counter with bright yellow wall cabinet back-left, and white split AC unit high left. Zero balloons, zero posters, zero text, zero logos, zero watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Aula Eco PA",
        "overlay": "",
    },
    {
        "id": "v3_7", "code": "3.7", "toma": 3, "time": "1:19–1:24", "esc": "ESC-03", "has_raw": True, "is_3d_l4": True, "lens": "20 mm",
        "title": "Plano 3.7: Cierre entrando a Recepción de Planta Baja y pasillo (Transición a Toma 4)",
        "intent": "Enlazar el recorrido de Planta Alta con Planta Baja: la cámara cruza las puertas dobles acristaladas abiertas entrando directamente a la recepción de Planta Baja, mostrando el mostrador a la izquierda y abriendo en profundidad todo el pasillo de recepción con ventanilla de atención y área de espera.",
        "prompt": "Ultra-photorealistic 16:9 architectural interior shot (24mm eye-level lens) stepping forward across the threshold through wide-open black-framed glass double entrance doors into the bright ground-floor reception of a modern civil aviation university institute. On the immediate left stands the sleek white reception desk with light-oak wooden countertop, warm under-counter LED glow, monitor, desk lamp, and concrete accent wall; opening straight ahead on the center-right is the entire long reception corridor featuring a glazed service window with wood sill on the left, modern ergonomic waiting chairs on the right, potted terracotta plants, linear cove and square ceiling LED lights, polished terrazzo floor, and two light-wood doors at the far end. Crisp balanced architectural lighting, no readable text, no banners, no logos, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Recepción PB",
        "overlay": "",
    },
    # TOMA 4
    {
        "id": "v4_1", "code": "4.1", "toma": 4, "time": "1:24–1:32", "esc": "ESC-04", "has_raw": True, "is_3d_l4": True, "lens": "22 mm",
        "title": "Entrada a la segunda entrada de Planta Baja (Ala Este)",
        "intent": "Abrir la propuesta de expansión franqueando simétricamente las puertas dobles acristaladas de la segunda entrada de Planta Baja, revelando el pasillo modernizado del Ala Este con luz lineal LED y acabados ejecutivos.",
        "prompt": "Cinematic 16:9 symmetrical architectural shot positioned at the threshold of modern double glass doors with sleek metallic frames swinging open toward the bright, newly projected second ground-floor entrance corridor of a civil aviation institute east wing. Polished light terrazzo floors, crisp white walls with linear ceiling LED lighting, dark door frames, and wood doors in the background evoking modernization and forward vision, 24mm cinema lens, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Segunda Entrada PB",
        "overlay": "",
    },
    {
        "id": "v4_2", "code": "4.2", "toma": 4, "time": "1:32–1:41", "esc": "ESC-04", "has_raw": True, "is_3d_l4": True, "lens": "26 mm",
        "title": "Proyección de la Torre de Control",
        "intent": "Destacar el hito vertical del proyecto. Movimiento continuo ascendente (crane-up + tilt-up suave) desde la base hacia la cabina acristalada panorámica de la Torre de Control renovada.",
        "prompt": "Cinematic 16:9 low-angle architectural photograph of a sleek, modernized airport air traffic control tower featuring clean white concrete cladding, refined structural geometry, and a panoramic angled anti-glare glass control cab at the top. Crisp blue daylight sky background, sharp executive sunlight highlighting clean proportions, inland setting without ocean, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Torre Control Real",
        "overlay": "",
    },
    {
        "id": "v4_3", "code": "4.3", "toma": 4, "time": "1:41–1:50", "esc": "ESC-04", "has_raw": True, "is_3d_l4": True, "lens": "24 mm",
        "title": "Zona de Aproximación y conjunto integrado",
        "intent": "Integrar en una sola lectura ejecutiva Planta Baja Este, Torre de Control y Zona de Aproximación. Travelling lateral elevado (20° picado) mostrando la articulación espacial completa.",
        "prompt": "Photorealistic 16:9 elevated architectural wide shot at a 20-degree angle integrating the renovated ground-floor east wing, modernized air traffic control tower, and clear aircraft approach zone of Barcelona airport in Anzoategui, Venezuela. Crisp balanced daylight, clean palette of whites, technical grays, and blue sky, strictly inland terrain with no coastline, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Conjunto Integrado",
        "overlay": "",
    },
    # TOMA 5
    {
        "id": "v5_1", "code": "5.1", "toma": 5, "time": "1:50–1:56", "esc": "ESC-05", "has_raw": True, "is_3d_l4": True, "lens": "22 mm",
        "title": "Halls y pasillos generales de Planta Baja",
        "intent": "Mostrar fluidez de circulación principal. Travelling frontal fluido (steadicam a 1.60 m) recorriendo el hall de planta baja con luz blanca neutra funcional.",
        "prompt": "Cinematic 16:9 wide shot of a spacious, modern ground-floor distribution hall and corridor inside a technical aviation institute. Polished light gray durable flooring, crisp white walls with a subtle aviation blue stripe, wide doors opening to technical labs and classrooms, uniform neutral white functional lighting. Clean, orderly operational environment, unobstructed center, 24mm lens, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Pasillo Central PB 02B",
        "overlay": "",
    },
    {
        "id": "v5_2", "code": "5.2", "toma": 5, "time": "1:56–2:03", "esc": "ESC-05", "has_raw": True, "is_3d_l4": True, "lens": "17.5 mm",
        "title": "Aula de Informática 1",
        "intent": "Pausa dedicada mostrando disposición espacial y estaciones de cómputo. Push-in suave seguido de paneo diagonal (30°) revelando monitores con gráficos técnicos de navegación.",
        "prompt": "Cinematic 16:9 diagonal medium-wide interior shot of a modern university computer lab for aviation training. Three neatly aligned rows of clean desks equipped with modern desktop computers, monitors illuminated with abstract blue-and-white aviation navigation interfaces, dark ergonomic chairs. Bright neutral white functional lighting, spotless polished floors, orderly tech aesthetic, no readable text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Aula Mike IT 02B",
        "overlay": "",
    },
    {
        "id": "v5_3", "code": "5.3", "toma": 5, "time": "2:03–2:10", "esc": "ESC-05", "has_raw": True, "is_3d_l4": True, "lens": "16.5 mm",
        "title": "Aula de Informática 2 (Doble capacidad)",
        "intent": "Confirmar visualmente la existencia de un segundo salón de informática independiente. Contracampo en plano general ligeramente elevado desde la esquina opuesta en travelling lateral lento.",
        "prompt": "Cinematic 16:9 slightly elevated wide shot from the opposite corner of a second spacious, modern university computer classroom. Clean rows of active computer workstations, an instructor console at the front with a bright projection screen, concealed cabling, immaculate modern finishes. Even bright neutral white lighting emphasizing technological capacity, no readable text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Aula India IT 02B",
        "overlay": "",
    },
    {
        "id": "v5_4", "code": "5.4", "toma": 5, "time": "2:10–2:18", "esc": "ESC-05", "has_raw": True, "is_3d_l4": True, "lens": "18 mm",
        "title": "Aula-Taller de Mecánica Aeronáutica",
        "intent": "Contrastar con texturas técnicas y equipamiento práctico. Travelling lateral lento a baja altura mostrando bancos metálicos, herramientas organizadas y motor aeronáutico didáctico.",
        "prompt": "Cinematic 16:9 interior shot of a modern aircraft maintenance and mechanics training workshop. Centered left is a didactic aircraft turbine engine mounted on a heavy-duty steel stand; surrounded by clean metal workbenches, organized red and gray precision tool cabinets, and spotless gray epoxy industrial flooring. Crisp technical industrial lighting with rich contrast on metallic surfaces, rigorous professional atmosphere, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Taller Kilo 02B",
        "overlay": "",
    },
    {
        "id": "v5_5", "code": "5.5", "toma": 5, "time": "2:18–2:21", "esc": "ESC-05", "has_raw": True, "is_3d_l4": True, "lens": "18 mm",
        "title": "Dron 1/8: Salida de Taller Kilo al pasillo PB",
        "intent": "Inicio del recorrido dron continuo: sale del Aula-Taller Kilo hacia el eje del pasillo central de Planta Baja, mostrando los escalones, pasamanos de acero inoxidable e iluminación LED lineal.",
        "prompt": "Photorealistic 16:9 architectural interior drone shot exiting Workshop Kilo into the renovated ground-floor corridor with polished light-beige terrazzo flooring, brushed stainless-steel handrail on left steps, matte white walls, linear/square ceiling LEDs, and distant waiting chairs. No people, no text, no watermarks.",
        "source_note": "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend (Cycles T4) + Nano Banana IA · Dron Salida Kilo",
        "overlay": "",
    },
    {
        "id": "v5_6", "code": "5.6", "toma": 5, "time": "2:21–2:24", "esc": "ESC-05", "has_raw": True, "is_3d_l4": True, "lens": "20 mm",
        "title": "Dron 2/8: Pasillo PB Oeste hacia sala de espera",
        "intent": "Avance fluido por el pasillo de Planta Baja hacia las puertas dobles de vidrio templado abiertas que conectan con la sala de espera y la recepción.",
        "prompt": "Photorealistic 16:9 architectural drone shot moving down the bright ground-floor corridor toward wide-open tempered glass double doors with stainless tubular handles framing the waiting area benches and interior glazed service window. Neutral-white architectural lighting, no people, no text, no watermarks.",
        "source_note": "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend (Cycles T4) + Nano Banana IA · Dron Pasillo PB",
        "overlay": "",
    },
    {
        "id": "v5_7", "code": "5.7", "toma": 5, "time": "2:24–2:27", "esc": "ESC-05", "has_raw": True, "is_3d_l4": True, "lens": "19 mm",
        "title": "Dron 3/8: Cruce de Recepción PB hacia salida exterior",
        "intent": "El dron cruza el hall de recepción entre sillas de espera y mostrador saliendo simétricamente por las puertas dobles acristaladas hacia el estacionamiento con palmeras Bismarckia y hangares.",
        "prompt": "Photorealistic 16:9 eye-level architectural drone shot exiting reception through symmetrical black-framed double glass doors flanked by panoramic windows overlooking the sunlit inland airport parking lot, silvery-blue Bismarckia palms, gray hangars, gatehouse, and inland hills. Strictly inland, zero ocean, no people, no text, no watermarks.",
        "source_note": "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend (Cycles T4) + Nano Banana IA · Dron Recepción Salida",
        "overlay": "",
    },
    {
        "id": "v5_8", "code": "5.8", "toma": 5, "time": "2:27–2:30", "esc": "ESC-05", "has_raw": True, "is_3d_l4": True, "lens": "19 mm",
        "title": "Dron 4/8: Giro por Pórtico y Hall Azul",
        "intent": "Continuidad exterior-interior bajo el pórtico azul rey rumbo a la torre semicircular de escaleras, reflejando el estacionamiento interior en los ventanales turquesa.",
        "prompt": "Photorealistic 16:9 architectural drone shot gliding into the royal-blue textured concrete entrance portal beside the semicircular staircase tower with turquoise-tinted glass windows reflecting the sunlit inland parking lot. Clean light-gray vestibule floor, no people, no signage, no watermarks.",
        "source_note": "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend (Cycles T4) + Nano Banana IA · Dron Pórtico Hall Azul",
        "overlay": "",
    },
    {
        "id": "v5_9", "code": "5.9", "toma": 5, "time": "2:30–2:33", "esc": "ESC-05", "has_raw": True, "is_3d_l4": True, "lens": "18 mm",
        "title": "Dron 5/8: Subida escalera curva a Planta Alta",
        "intent": "Remate del ascenso continuo por la escalera curva nivelándose frente al acceso del corredor de Planta Alta con paredes limpias dos tonos (gris/blanco) y terrazo pulido.",
        "prompt": "Photorealistic 16:9 architectural drone shot leveling out at the Planta Alta landing looking straight into the long two-tone slate-gray and white corridor with linear ceiling LEDs, polished light-beige terrazzo floor, and blank spotless white upper wall. No signage, no people, no text, no watermarks.",
        "source_note": "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend (Cycles T4) + Nano Banana IA · Dron Escalera Curva PA",
        "overlay": "",
    },
    {
        "id": "v5_10", "code": "5.10", "toma": 5, "time": "2:33–2:36", "esc": "ESC-05", "has_raw": True, "is_3d_l4": True, "lens": "20 mm",
        "title": "Dron 6/8: Avance por Pasillo 12 y escalera roja",
        "intent": "Travelling frontal rápido por el Pasillo 12 hacia el norte junto a la característica escalera metálica roja sobre muro azul rey, rumbo a la puerta marmoleada y acceso al Piso 2.",
        "prompt": "Photorealistic 16:9 architectural drone shot flying north along Pasillo 12 featuring two-tone slate-gray and white plaster walls, polished beige terrazzo floor, hanging linear LED light, far veined white-and-gray marble double doors, and iconic crimson-red steel staircase against a royal-blue stairwell wall. No people, no text, no watermarks.",
        "source_note": "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend (Cycles T4) + Nano Banana IA · Dron Pasillo 12",
        "overlay": "",
    },
    {
        "id": "v5_11", "code": "5.11", "toma": 5, "time": "2:36–2:39", "esc": "ESC-05", "has_raw": True, "is_3d_l4": True, "lens": "17 mm",
        "title": "Dron 7/8: Ascenso por escalera Ojo de Buey",
        "intent": "Giro ascendente en el descansillo de la escalera interior con la distintiva ventana circular (ojo de buey) hacia el cielo azul despejado del interior de Anzoátegui.",
        "prompt": "Photorealistic 16:9 architectural drone interior shot ascending through the stairwell turn featuring the circular porthole window framing clear inland blue daylight sky, smooth white and slate-gray plaster walls, and crisp black steel handrail. No ocean, no people, no text, no watermarks.",
        "source_note": "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend (Cycles T4) + Nano Banana IA · Dron Ojo de Buey",
        "overlay": "",
    },
    {
        "id": "v5_12", "code": "5.12", "toma": 5, "time": "2:39–2:42", "esc": "ESC-05", "has_raw": True, "is_3d_l4": True, "lens": "17.5 mm",
        "title": "Dron 8/8: Reja roja Piso 2 hacia Simulador APP",
        "intent": "Llegada al nivel superior junto a la reja metálica roja de seguridad con pestillo de latón, encuadrando el vano oscuro que revela las consolas iluminadas en azul cian del Simulador APP.",
        "prompt": "Photorealistic 16:9 architectural drone shot at the second-floor threshold with crimson-red painted steel security gate bars and brass lock box on the right, clean smooth light-gray institutional plaster walls, framing the open doorway straight into the dark air traffic control approach simulator glowing with cool blue and cyan radar screens. No people, no text, no watermarks.",
        "source_note": "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend (Cycles T4) + Nano Banana IA · Dron Reja Roja Piso 2",
        "overlay": "",
    },
    {
        "id": "v5_13", "code": "5.13", "toma": 5, "time": "2:42–2:48", "esc": "ESC-05", "has_raw": True, "is_3d_l4": True, "lens": "18 mm",
        "title": "Cierre y push-in hacia Salas de Simulación (Transición a Toma 6)",
        "intent": "Preparar el salto lumínico hacia el núcleo de alta tecnología. Push-in frontal continuo sin corte desde el corredor neutro hacia el umbral abierto de las salas de simulación bañadas en brillo azul frío.",
        "prompt": "Cinematic 16:9 symmetrical forward-moving shot along a clean ground-floor corridor approaching the open doorway of a high-tech aviation simulation center. Striking lighting contrast: neutral white functional light in the foreground hallway transitioning smoothly through the threshold into a dark, controlled interior glowing with cool technical blue and cyan light from radar screens. Clean transitional composition, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Acceso Simulador M5",
        "overlay": "",
    },
    # TOMA 6
    {
        "id": "v6_1", "code": "6.1", "toma": 6, "time": "2:48–2:56", "esc": "ESC-06", "has_raw": True, "is_3d_l4": True, "lens": "19 mm",
        "title": "Bloque 1: Inmersión en equipamiento tecnológico crítico",
        "intent": "Generar impacto inmediato por el nivel de infraestructura. Travelling frontal lento (24 mm) entrando a la sala oscura controlada con hileras de consolas y pantallas encendidas.",
        "prompt": "Cinematic 16:9 wide shot inside a state-of-the-art air traffic control simulation center. Dark, light-controlled room bathed in cool technical deep blue and cyan ambient lighting; curved rows of ergonomic ATC consoles featuring multiple glowing radar displays, communication panels, and subtle amber and green backlit controls. High-investment aerospace aesthetic, ultra-sharp detail, no readable text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Sala APP M5",
        "overlay": "",
    },
    {
        "id": "v6_2", "code": "6.2", "toma": 6, "time": "2:56–3:04", "esc": "ESC-06", "has_raw": True, "is_3d_l4": True, "lens": "34 mm",
        "title": "Bloque 2: Detalles del Simulador de Aproximación",
        "intent": "Comunicar precisión operativa. Plano medio-corto en dolly lateral muy lento con rack focus desde controles y micrófono hacia una pantalla de radar de aproximación con anillos concéntricos.",
        "prompt": "Cinematic 16:9 medium close-up inside an approach control radar simulator. Foreground features tactile control panels, professional headset microphone, and backlit technical keyboard; sharp main focus on a wide approach radar screen displaying luminous cyan, green, and amber concentric range rings and aircraft tracks on a dark display. Cool technical lighting, crisp reflections, shallow depth of field, no readable text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Radar/VCCS M5",
        "overlay": "",
    },
    {
        "id": "v6_3", "code": "6.3", "toma": 6, "time": "3:04–3:09", "esc": "ESC-06", "has_raw": True, "is_3d_l4": True, "lens": "17 mm",
        "title": "Transición TWR: Persianas blackout bajando a media altura",
        "intent": "Mostrar la transformación física de la Torre de Control real a modo simulador: persianas enrollables blackout negras opacas descienden hasta mitad de los ventanales panorámicos bajo los proyectores de techo Epson en espera, dejando entrar aún la luz real del aeropuerto interior por la mitad inferior.",
        "prompt": "Photorealistic 16:9 interior shot of the air traffic control tower cab during transition from real view to simulator mode. Matte black opaque roller blackout blinds lowered halfway (~50%) from the upper window rails under ceiling-mounted white Epson ultra-short-throw projectors on standby. Lower half of windows stays transparent showing the crisp sunlit inland Barcelona airport runway, apron, savanna plains, and distant mountains (no ocean). No readable text, no watermarks.",
        "source_note": "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend (Cycles T4) + Nano Banana IA · TWR Persianas",
        "overlay": "",
    },
    {
        "id": "v6_4", "code": "6.4", "toma": 6, "time": "3:09–3:14", "esc": "ESC-06", "has_raw": True, "is_3d_l4": True, "lens": "17 mm",
        "title": "Transición TWR: Proyectores activos y proyección 360°",
        "intent": "Culminación del cambio de modo: las persianas negras cierran completamente la luz exterior y los proyectores láser Epson del techo se encienden emitiendo suaves haces cian sobre las pantallas panorámicas de simulación de pista y torre con aeronave rodando.",
        "prompt": "Photorealistic 16:9 interior shot inside the air traffic control tower simulator in full active mode. Dimmed cool-blue interior, blackout blinds 100% closed, white ceiling-mounted Epson ultra-short-throw laser projectors powered on with glowing cyan lenses casting subtle volumetric projection cones downward onto seamlessly blended panoramic screens displaying a simulated inland airport runway and taxiing white jet (no ocean). No readable text, no watermarks.",
        "source_note": "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend (Cycles T4) + Nano Banana IA · TWR Proyectores",
        "overlay": "",
    },
    {
        "id": "v6_5", "code": "6.5", "toma": 6, "time": "3:14–3:21", "esc": "ESC-06", "has_raw": True, "is_3d_l4": True, "lens": "18 mm",
        "title": "Bloque 3: Transición a puestos de Torre de Control",
        "intent": "Conducir la mirada desde aproximación hacia la simulación visual de torre. Travelling en arco suave (arc shot 45°) revelando consolas de torre frente a pantallas panorámicas de pista.",
        "prompt": "Cinematic 16:9 medium-wide shot inside a modern air traffic control tower simulator. Sleek aviation control consoles with meteorological and communication monitors in the lower foreground, facing massive wrap-around high-definition screens simulating a realistic airport runway and taxiing aircraft. Cool technical interior lighting contrasting with controlled screen glow, elite corporate cinema style, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · TWR Sim 360° M2",
        "overlay": "",
    },
    {
        "id": "v6_6", "code": "6.6", "toma": 6, "time": "3:21–3:28", "esc": "ESC-06", "has_raw": True, "is_3d_l4": True, "lens": "17 mm",
        "title": "Bloque 4: Plano general de centralización tecnológica",
        "intent": "Resaltar la escala e integración de la tecnología en la institución. Plano general abierto en ligero retroceso y elevación interior (dolly-out + micro-crane) abarcando toda la sala.",
        "prompt": "Cinematic 16:9 wide shot from a slightly elevated rear corner of an integrated air traffic control and approach simulator hall. Captures the full array of active control stations, glowing 180-degree panoramic projection screens, cool linear architectural ceiling accents, and immaculate technical layout. Powerful, clean, futuristic aerospace aesthetic, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · TWR Evaluadores 270° M2",
        "overlay": "",
    },
    {
        "id": "v6_7", "code": "6.7", "toma": 6, "time": "3:28–3:36", "esc": "ESC-06", "has_raw": True, "is_3d_l4": True, "lens": "22 mm",
        "title": "Bloque 5 (Cierre): Salida al balconcillo de la Torre de Control",
        "intent": "Integrar la consola de torre con la salida hacia el exterior. Travelling frontal continuo (dolly-in) desde detrás de la consola avanzando hacia el balconcillo abierto donde entra la primera luz cálida de tarde.",
        "prompt": "Cinematic 16:9 forward-looking shot from behind a control tower console moving toward the open exterior catwalk balcony of an air traffic control tower with clean metallic railings. Cool blue-lit technical consoles frame the indoor foreground edges, while warm late-afternoon natural sunlight streams through the open doorway illuminating the airport runway beyond. Clean cinematic bridge shot, no ocean, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · TWR Real → Balcón",
        "overlay": "",
    },
    # TOMA 7
    {
        "id": "v7_1", "code": "7.1", "toma": 7, "time": "3:36–3:43", "esc": "ESC-07", "has_raw": True, "is_3d_l4": True, "lens": "24 mm",
        "title": "Salida del balconcillo y transición luminosa",
        "intent": "Liberar la cámara del interior frío hacia el atardecer cálido. Partiendo del balconcillo, retroceso horizontal (dolly-out aéreo), giro suave hacia el aeropuerto y tilt-up hacia el cielo dorado.",
        "prompt": "Cinematic 16:9 aerial shot pulling smoothly backward horizontally from the exterior catwalk balcony of an airport control tower, framing the glass tower cab in the lower right third reflecting warm golden sunset light as the view opens into a vast, clear sky transitioning from warm gold to soft azure blue. No sea or coastline, inspiring natural golden-hour light, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · TWR Atardecer",
        "overlay": "",
    },
    {
        "id": "v7_2", "code": "7.2", "toma": 7, "time": "3:43–3:51", "esc": "ESC-07", "has_raw": True, "is_3d_l4": True, "lens": "26 mm",
        "title": "Desplazamiento y ascenso hacia el horizonte terrestre",
        "intent": "Proyectar escala regional y horizonte abierto. Movimiento combinado continuo de retroceso y ascenso (dolly-out + crane-up), alejándose de la torre y la pista hacia el relieve terrestre interior.",
        "prompt": "Cinematic 16:9 wide aerial shot pulling back and ascending steadily above the control tower and runway of General Jose Antonio Anzoategui International Airport in Barcelona, Venezuela during a luminous, clear golden sunset. Vast inland horizon of plains, urban fabric, and distant gentle mountains bathed in warm golden light. Strictly inland landscape, no ocean, no sea, vivid clean colors, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · SVBC Dorado",
        "overlay": "",
    },
    {
        "id": "v7_3", "code": "7.3", "toma": 7, "time": "3:51–4:00", "esc": "ESC-07", "has_raw": True, "is_3d_l4": True, "lens": "24 mm",
        "title": "Avión, nube y estela de condensación",
        "intent": "Ejecutar la simetría visual con la Toma 1. Plano general amplísimo del horizonte terrestre en el tercio inferior; a lo lejos reaparece el avión inicial junto a la nube blanca dejando una nítida estela de condensación.",
        "prompt": "Cinematic 16:9 ultra-wide shot with the inland terrain horizon of Anzoategui occupying the lower third under warm golden sunset light and two-thirds clear luminous sky above. In the upper mid-distance, a sleek white commercial aircraft flies past a soft, well-defined white cloud, leaving a crisp, elegant white contrail stretching smoothly across the sky. Strictly inland, no sea, inspiring crystal-clear atmosphere, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Horizonte Turimiquire",
        "overlay": "",
    },
    {
        "id": "v7_4", "code": "7.4", "toma": 7, "time": "4:00–4:08", "esc": "ESC-07", "has_raw": True, "is_3d_l4": True, "lens": "24 mm",
        "title": "Espacio de logos corporativos sobre el horizonte",
        "intent": "Enmarcar la entrada por opacidad de los logos institucionales. Ascenso vertical muy lento (slow crane-up) dejando todo el centro del cielo cálido despejado mientras la estela cruza sutilmente hacia el borde.",
        "prompt": "Cinematic 16:9 wide shot of a serene, clear sunset sky grading smoothly from soft cerulean blue at the top to warm golden tones along a distant low inland horizon at the very bottom edge. A delicate white aircraft contrail and a single soft white cloud drift near the upper right, leaving the entire central sky completely clean and unobstructed for corporate logo overlay. No ocean, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Cielo Logos Dorado",
        "overlay": "logos_outro",
    },
    {
        "id": "v7_5", "code": "7.5", "toma": 7, "time": "4:08–4:14", "esc": "ESC-07", "has_raw": True, "is_3d_l4": True, "lens": "24 mm",
        "title": "Lema final y fundido suave",
        "intent": "Sellar el lema \"Formando una generación sin límites\" bajo los logos. Cámara casi estática con deriva mínima ascendente mientras la estela termina de desvanecerse antes del fundido final.",
        "prompt": "Minimalist cinematic 16:9 wide shot of a tranquil, clear warm golden-hour sky above a faint distant inland horizon at the bottom edge. A soft white contrail gently fades away in the distance beside a light white cloud, leaving the center and lower-middle sky completely clear, luminous, and uncluttered for final institutional tagline overlay before fade-out. No sea, no text, no watermarks.",
        "source_note": "10_MAESTRO_REALISMO_L4.blend (Cycles T4) + Nano Banana IA · Lema Final Dorado",
        "overlay": "tagline_outro",
    },
]


def _build_runtime_shots(
    version_label: str = "",
    report_json: Path | None = None,
    ai_enhanced: bool = False,
) -> list[dict[str, Any]]:
    """Devuelve copias de SHOTS sin mutar el catalogo global."""
    if not version_label:
        return [dict(s) for s in SHOTS]

    samples_by_id: dict[str, int] = {}
    if report_json is not None and report_json.is_file():
        try:
            rep = json.loads(report_json.read_text(encoding="utf-8"))
            for row in rep.get("shots", []):
                sid = str(row.get("id", "")).strip().lower()
                spp = row.get("samples")
                if sid and spp:
                    samples_by_id[sid] = int(spp)
        except Exception:
            samples_by_id = {}

    from iuac_core.render_profile import resolve_storyboard_quality  # noqa: E402

    out: list[dict[str, Any]] = []
    for base in SHOTS:
        s = dict(base)
        if s.get("has_raw"):
            sid = str(s["id"]).strip().lower()
            spp = samples_by_id.get(sid)
            if spp is None:
                spp = int(resolve_storyboard_quality(sid, "storyboard_2_0")["samples"])
            s["samples"] = spp
            if ai_enhanced:
                s["source_note"] = f"Blender 4.5.9 LTS · AgX · 4K · {spp} spp + Mejora IA Nano Banana"
            else:
                s["source_note"] = f"Blender 4.5.9 LTS · AgX · 4K · Texturas 4K · {spp} spp"
        else:
            s["source_note"] = "Apertura Cielo · Nano Banana 16:9"
        out.append(s)
    return out


def _save_jpg(src: Path, dst: Path, max_w: int = 1280, quality: int = 92) -> dict[str, Any]:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = im.convert("RGB")
        w, h = im.size
        ratio = w / float(h)
        if w > max_w:
            nh = int(round(max_w * h / w))
            im = im.resize((max_w, nh), Image.Resampling.LANCZOS)
        im.save(dst, format="JPEG", quality=quality, optimize=True)
    kb = dst.stat().st_size / 1024.0
    return {"w": w, "h": h, "ratio": round(ratio, 3), "kb": round(kb, 1)}


def _build_final_contact_sheet(
    final_dir: Path | None = None,
    shots: list[dict[str, Any]] | None = None,
    version_label: str = "",
    ai_enhanced: bool = False,
) -> Path | None:
    eff_final = final_dir if final_dir is not None else FINAL_DIR
    eff_shots = shots if shots is not None else SHOTS
    cols, tw, th, pad, hh = 5, 384, 216, 10, 48
    rows = (len(eff_shots) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * tw + (cols + 1) * pad, hh + rows * th + (rows + 1) * pad), (10, 15, 26))
    draw = ImageDraw.Draw(canvas)
    try:
        ft = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 22)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 14)
    except Exception:
        ft = ImageFont.load_default()
        fl = ImageFont.load_default()
    if version_label and ai_enhanced:
        header = f"IUAC SVBC {version_label} — {len(eff_shots)} Viñetas (1.1–1.4 Cielo + 1.5–7.5 4K AgX + IA)"
    elif version_label:
        header = f"IUAC SVBC {version_label} — {len(eff_shots)} Viñetas (1.1–1.4 Cielo + 1.5–7.5 3D 4K AgX)"
    else:
        header = f"IUAC SVBC Storyboard — {len(eff_shots)} Viñetas (1.1–1.4 NB + 1.5–7.5 3D L4 + Nano Banana IA 16:9)"
    draw.text((pad, 12), header, fill=(240, 246, 255), font=ft)
    found = 0
    for i, s in enumerate(eff_shots):
        r, c = divmod(i, cols)
        x0 = pad + c * (tw + pad)
        y0 = hh + pad + r * (th + pad)
        p = eff_final / f"{s['id']}.png"
        if p.is_file() and p.stat().st_size > 10_000:
            found += 1
            with Image.open(p).convert("RGB") as im:
                im = im.resize((tw, th), Image.Resampling.LANCZOS)
                canvas.paste(im, (x0, y0))
        else:
            draw.rectangle([x0, y0, x0 + tw, y0 + th], fill=(70, 20, 20))
        draw.rectangle([x0, y0, x0 + 132, y0 + 24], fill=(8, 16, 32))
        if version_label and ai_enhanced:
            tag = f"{s['code']} · {'4K + IA' if s.get('is_3d_l4') else 'Cielo'}"
        elif version_label:
            tag = f"{s['code']} · {'4K AgX' if s.get('is_3d_l4') else 'Cielo'}"
        else:
            tag = f"{s['code']} · {'L4+IA' if s.get('is_3d_l4') else 'NB'}"
        draw.text((x0 + 8, y0 + 4), tag, fill=(250, 204, 21), font=fl)
    if found == 0:
        return None
    out = eff_final / "contact_sheet_final.png"
    canvas.save(out, format="PNG")
    print(f"[HTML] Hoja de contacto final: {out} ({found}/{len(eff_shots)} encontradas)")
    return out


def generate_html(
    shots: list[dict[str, Any]] | None = None,
    version_label: str = "",
    has_v1: bool = False,
    max_w: int = 1280,
    ai_enhanced: bool = False,
) -> str:
    eff_shots = shots if shots is not None else SHOTS
    is_v2 = bool(version_label)
    total_shots = len(eff_shots)
    raw_count = sum(1 for s in eff_shots if s["has_raw"])
    l4_count = sum(1 for s in eff_shots if s.get("is_3d_l4"))
    sky_count = total_shots - raw_count
    mode_btns_display = "" if raw_count > 0 else "display:none;"
    v1_btn_display = "" if has_v1 else "display:none;"

    if is_v2:
        res_tag = "4K" if max_w >= 3840 else "HD"
        page_title = f"{version_label} ({res_tag}) — IUAC Núcleo Oriente (SVBC Barcelona)"
        hero_h1 = f"{version_label} — Banco de Imágenes {res_tag} · IUAC"
        stat_fmt_val = "4K 16:9" if max_w >= 3840 else "16:9"
        btn_compare_v1_label = "v1.0 vs v2.0"
        m_btn_compare_v1 = "v1 vs v2"
        card_tag_sky = "Apertura Cielo"
        compare_v1_left_tag = "◀ Storyboard v1.0"
        if ai_enhanced:
            hero_sub = (
                f"Aeropuerto Internacional G/D José Antonio Anzoátegui (SVBC), Barcelona · "
                f"{raw_count} renders 3D nativos 4K UHD (Blender 4.5.9 LTS · AgX · Texturas 4K · 256/384/512 spp) "
                f"+ Mejora IA Nano Banana + {sky_count} aperturas cielo"
            )
            stat_3d_label = "3D 4K + IA"
            filter_3d_label = f"Solo 3D + IA ({l4_count})"
            btn_final_label = f"{version_label} (IA)"
            btn_raw_label = "3D Puro 4K"
            btn_compare_label = "3D vs IA"
            m_btn_final = f"{version_label} (IA)"
            m_btn_raw = "3D Puro 4K"
            m_btn_compare = "3D vs IA"
            card_tag_3d = "4K AgX + IA"
            compare_left_tag = "◀ 3D Puro 4K (AgX)"
            compare_right_tag = "Final IA 4K (Nano Banana) ▶"
            compare_v1_right_tag = f"{version_label} (IA 4K) ▶"
            footer_pipeline = (
                "Pipeline: Escena Maestra 3D SVBC + IUAC → Blender 4.5.9 LTS "
                "(AgX · Texturas 4K · 256/384/512 spp · OpenImageDenoise GPU) → "
                "Mejora Fotorrealista IA Nano Banana 4K → Entregable interactivo 4K offline "
                "(apertura 1.1–1.4: cielo puro)."
            )
            print_note = f"{version_label} · 4K + IA"
        else:
            hero_sub = (
                f"Aeropuerto Internacional G/D José Antonio Anzoátegui (SVBC), Barcelona · "
                f"{raw_count} renders 3D nativos 4K UHD (Blender 4.5.9 LTS · AgX · Texturas 4K · 256/384/512 spp) "
                f"+ {sky_count} aperturas cielo"
            )
            stat_3d_label = "3D 4K AgX"
            filter_3d_label = f"Solo 3D 4K ({l4_count})"
            btn_final_label = version_label
            btn_raw_label = "3D Puro 4K"
            btn_compare_label = "3D vs Final"
            m_btn_final = version_label
            m_btn_raw = "3D Puro"
            m_btn_compare = "3D vs Final"
            card_tag_3d = "3D 4K AgX"
            compare_left_tag = "◀ 3D Puro 4K (AgX)"
            compare_right_tag = "Final (4K AgX) ▶"
            compare_v1_right_tag = f"{version_label} (4K AgX) ▶"
            footer_pipeline = (
                "Pipeline: Escena Maestra 3D SVBC + IUAC → Blender 4.5.9 LTS "
                "(AgX · Texturas 4K · 256/384/512 spp · OpenImageDenoise GPU) → "
                "Entregable interactivo 4K offline (apertura 1.1–1.4: cielo puro)."
            )
            print_note = f"{version_label} · 4K"
    else:
        page_title = "Storyboard Técnico IUAC — Núcleo Oriente (SVBC Barcelona)"
        hero_h1 = "Storyboard Técnico y Banco de Imágenes — IUAC"
        hero_sub = (
            "Aeropuerto Internacional G/D José Antonio Anzoátegui (SVBC), Barcelona · "
            "Renders verídicos 3D (10_MAESTRO_REALISMO_L4.blend · Colab T4) + Mejoramiento IA Nano Banana (Antes / Después)"
        )
        stat_3d_label = "3D L4 + IA"
        stat_fmt_val = "16:9"
        filter_3d_label = f"Solo 3D L4 + IA ({l4_count})"
        btn_final_label = "Final IA"
        btn_raw_label = "Render 3D L4"
        btn_compare_label = "Antes / Después"
        btn_compare_v1_label = "v1.0 vs v2.0"
        m_btn_final = "Final IA"
        m_btn_raw = "3D L4"
        m_btn_compare = "Comparar"
        m_btn_compare_v1 = "v1 vs v2"
        card_tag_3d = "3D L4 + Nano Banana"
        card_tag_sky = "Nano Banana · Apertura"
        compare_left_tag = "◀ Render 3D L4 (10_MAESTRO)"
        compare_right_tag = "Final IA (Nano Banana) ▶"
        compare_v1_left_tag = "◀ Storyboard v1.0"
        compare_v1_right_tag = "Storyboard 2.0 ▶"
        footer_pipeline = (
            "Pipeline: <code>10_MAESTRO_REALISMO_L4.blend</code> (solo lectura) → "
            "Colab GPU T4 (<code>Blender 4.5.9 + AgX + OIDN</code>) → Mejoramiento IA Nano Banana 16:9 → "
            "HTML interactivo Antes/Después offline (apertura 1.1–1.4: Nano Banana)."
        )
        print_note = ""

    payload_json = json.dumps(
        {
            "scenes": SCENES_CATALOG,
            "continuity": CONTINUITY_MAP,
            "tomas": TOMAS_META,
            "shots": eff_shots,
            "ui": {
                "is_v2": is_v2,
                "ai_enhanced": bool(ai_enhanced),
                "has_v1": bool(has_v1),
                "version_label": version_label,
                "card_tag_3d": card_tag_3d,
                "card_tag_sky": card_tag_sky,
                "compare_left_tag": compare_left_tag,
                "compare_right_tag": compare_right_tag,
                "compare_v1_left_tag": compare_v1_left_tag,
                "compare_v1_right_tag": compare_v1_right_tag,
                "print_note": print_note,
            },
        },
        ensure_ascii=False,
    )
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{page_title}</title>
<style>
  :root {{
    --bg: #07101f;
    --bg-elev: #0e1a30;
    --card: #12213b;
    --card-2: #172a4a;
    --border: rgba(148, 163, 184, 0.22);
    --text: #f1f5f9;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --gold: #f59e0b;
    --green: #10b981;
    --red: #ef4444;
    --radius: 14px;
    --shadow: 0 18px 42px rgba(0, 0, 0, 0.38);
  }}
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{
    margin: 0;
    font-family: "Segoe UI", system-ui, -apple-system, Roboto, sans-serif;
    background: radial-gradient(circle at 20% -10%, #16325f 0%, #07101f 48%, #040a14 100%);
    color: var(--text);
    line-height: 1.5;
    min-height: 100vh;
  }}
  a {{ color: var(--accent); }}

  /* Header */
  .hero {{
    padding: 36px 28px 24px;
    max-width: 1480px;
    margin: 0 auto;
    border-bottom: 1px solid var(--border);
  }}
  .hero-top {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 20px;
  }}
  .brand-row {{
    display: flex;
    align-items: center;
    gap: 16px;
  }}
  .brand-logo-box {{
    background: rgba(255,255,255,0.95);
    border-radius: 10px;
    padding: 7px 12px;
    display: flex;
    align-items: center;
    gap: 12px;
    box-shadow: 0 8px 20px rgba(0,0,0,0.28);
  }}
  .brand-logo-box img {{
    height: 36px;
    width: auto;
    display: block;
    object-fit: contain;
  }}
  h1 {{
    margin: 0;
    font-size: clamp(1.55rem, 2.7vw, 2.3rem);
    letter-spacing: -0.02em;
    line-height: 1.15;
  }}
  .subtitle {{
    margin: 6px 0 0;
    color: var(--muted);
    font-size: 0.95rem;
  }}
  .stats {{
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
  }}
  .stat {{
    background: rgba(18, 33, 59, 0.85);
    border: 1px solid var(--border);
    border-radius: 11px;
    padding: 8px 14px;
    text-align: center;
    min-width: 96px;
  }}
  .stat strong {{
    display: block;
    font-size: 1.12rem;
    color: #fff;
  }}
  .stat span {{
    font-size: 0.72rem;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }}

  /* Light arc bar */
  .arc-wrap {{
    margin-top: 22px;
    background: rgba(14, 26, 48, 0.78);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px 14px;
  }}
  .arc-label {{
    display: flex;
    justify-content: space-between;
    font-size: 0.76rem;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.06em;
    margin-bottom: 8px;
  }}
  .arc-bar {{
    display: flex;
    gap: 4px;
    height: 36px;
    border-radius: 8px;
    overflow: hidden;
  }}
  .arc-seg {{
    border: none;
    cursor: pointer;
    color: #fff;
    font-weight: 700;
    font-size: 0.78rem;
    text-shadow: 0 1px 4px rgba(0,0,0,0.6);
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 5px;
    transition: transform 0.16s, filter 0.16s;
    padding: 0 6px;
    white-space: nowrap;
    overflow: hidden;
  }}
  .arc-seg:hover {{
    filter: brightness(1.16);
    transform: translateY(-1px);
  }}
  .arc-seg small {{
    font-weight: 500;
    opacity: 0.9;
  }}

  /* Sticky toolbar */
  .toolbar {{
    position: sticky;
    top: 0;
    z-index: 60;
    background: rgba(7, 16, 31, 0.92);
    backdrop-filter: blur(14px);
    border-bottom: 1px solid var(--border);
    padding: 10px 28px;
  }}
  .toolbar-inner {{
    max-width: 1480px;
    margin: 0 auto;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }}
  .btn-group {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
  }}
  .btn {{
    background: var(--bg-elev);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 6px 11px;
    font-size: 0.8rem;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.15s;
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }}
  .btn:hover {{ background: var(--card-2); border-color: rgba(56, 189, 248, 0.55); }}
  .btn.active {{
    background: linear-gradient(135deg, #0284c7, #2563eb);
    border-color: #38bdf8;
    color: #fff;
  }}
  .btn.gold {{
    background: linear-gradient(135deg, #b45309, #d97706);
    border-color: #f59e0b;
    color: #fff;
  }}
  .btn.toggle-on {{
    background: linear-gradient(135deg, #047857, #10b981);
    border-color: #34d399;
    color: #fff;
  }}

  /* Main container */
  .main {{
    max-width: 1480px;
    margin: 0 auto;
    padding: 22px 28px 64px;
  }}

  /* Collapsible ref panels */
  .refs-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
    gap: 14px;
    margin-bottom: 24px;
  }}
  details.ref-panel {{
    background: rgba(18, 33, 59, 0.78);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 12px 16px;
  }}
  details.ref-panel[open] {{
    grid-column: 1 / -1;
  }}
  details.ref-panel summary {{
    cursor: pointer;
    font-weight: 700;
    font-size: 0.96rem;
    list-style: none;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }}
  details.ref-panel summary::after {{
    content: "▾";
    color: var(--accent);
    transition: transform 0.2s;
  }}
  details.ref-panel[open] summary::after {{
    transform: rotate(180deg);
  }}
  .ref-body {{
    margin-top: 14px;
    font-size: 0.88rem;
    color: #dbeafe;
  }}
  .bible-list {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 10px;
    margin: 0;
    padding: 0;
    list-style: none;
  }}
  .bible-list li {{
    background: rgba(7, 16, 31, 0.55);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 12px;
  }}
  .bible-list strong {{
    color: #38bdf8;
    display: block;
    margin-bottom: 4px;
  }}
  table.clean {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.84rem;
  }}
  table.clean th, table.clean td {{
    border: 1px solid var(--border);
    padding: 8px 10px;
    text-align: left;
    vertical-align: top;
  }}
  table.clean th {{
    background: rgba(7, 16, 31, 0.72);
    color: #93c5fd;
    font-size: 0.76rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }}
  .esc-pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-family: ui-monospace, Consolas, monospace;
    font-size: 0.76rem;
    padding: 2px 7px;
    border-radius: 6px;
    background: rgba(56, 189, 248, 0.14);
    border: 1px solid rgba(56, 189, 248, 0.38);
    color: #bae6fd;
    white-space: nowrap;
  }}
  .esc-dot {{
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
  }}

  /* Toma section */
  .toma-section {{
    margin-top: 32px;
    scroll-margin-top: 76px;
  }}
  .toma-header {{
    background: linear-gradient(120deg, rgba(18, 33, 59, 0.95), rgba(10, 22, 42, 0.92));
    border: 1px solid var(--border);
    border-left: 5px solid var(--toma-accent, #38bdf8);
    border-radius: 12px;
    padding: 16px 20px;
    margin-bottom: 16px;
  }}
  .toma-header-top {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
  }}
  .toma-header h2 {{
    margin: 0;
    font-size: 1.24rem;
  }}
  .toma-meta {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    font-size: 0.8rem;
  }}
  .toma-intent {{
    margin: 8px 0 0;
    color: #cbd5e1;
    font-size: 0.9rem;
  }}

  /* Shot Grid */
  .shots-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(430px, 1fr));
    gap: 18px;
  }}
  .shot-card {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    overflow: hidden;
    box-shadow: var(--shadow);
    display: flex;
    flex-direction: column;
    transition: border-color 0.2s, transform 0.2s;
  }}
  .shot-card:hover {{
    border-color: rgba(56, 189, 248, 0.48);
  }}
  .shot-card.hidden {{ display: none; }}

  /* Media Viewer (16:9) */
  .media-box {{
    position: relative;
    width: 100%;
    aspect-ratio: 16 / 9;
    background: #020617;
    overflow: hidden;
    user-select: none;
  }}
  .media-box img {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
    pointer-events: none;
  }}
  .media-box img.layer-raw {{
    z-index: 1;
  }}
  .media-box img.layer-final {{
    z-index: 2;
  }}
  .media-box .raw-wrap,
  .media-box .v1-wrap {{
    position: absolute;
    inset: 0;
    z-index: 3;
    overflow: hidden;
    clip-path: inset(0 50% 0 0);
    pointer-events: none;
    display: none;
  }}
  .media-box .raw-wrap img,
  .media-box .v1-wrap img {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
  }}
  .compare-handle,
  .compare-v1-handle {{
    position: absolute;
    top: 0;
    bottom: 0;
    left: 50%;
    width: 3px;
    background: #facc15;
    box-shadow: 0 0 12px rgba(250, 204, 21, 0.9);
    z-index: 5;
    pointer-events: none;
    display: none;
  }}
  .compare-knob {{
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    width: 34px;
    height: 34px;
    border-radius: 50%;
    background: #0f172a;
    border: 2px solid #facc15;
    color: #facc15;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 0.78rem;
    font-weight: 800;
    box-shadow: 0 4px 14px rgba(0,0,0,0.55);
  }}
  .compare-input,
  .compare-v1-input {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    opacity: 0;
    cursor: ew-resize;
    z-index: 6;
    display: none;
    margin: 0;
  }}
  .media-box.mode-compare.has-raw .raw-wrap,
  .media-box.mode-compare.has-raw .compare-handle,
  .media-box.mode-compare.has-raw .compare-input {{
    display: block;
  }}
  .media-box.mode-compare-v1.has-v1 .v1-wrap,
  .media-box.mode-compare-v1.has-v1 .compare-v1-handle,
  .media-box.mode-compare-v1.has-v1 .compare-v1-input {{
    display: block;
  }}
  .media-box.mode-compare.has-raw .layer-raw {{ display: none; }}
  .media-box.mode-compare-v1.has-v1 .layer-raw {{ display: none; }}
  .media-box.mode-raw.has-raw .layer-final {{ display: none; }}
  .media-box.mode-raw.has-raw .raw-wrap {{ display: none; }}
  .media-box.mode-raw.has-raw .layer-raw {{ display: block; z-index: 2; }}
  .media-box.mode-final .layer-raw,
  .media-box.mode-final .raw-wrap,
  .media-box.mode-final .v1-wrap {{ display: none; }}
  .media-box.mode-final .layer-final {{ display: block; }}

  /* Floating media badges */
  .m-badges {{
    position: absolute;
    top: 10px;
    left: 10px;
    right: 10px;
    z-index: 7;
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    pointer-events: none;
    gap: 8px;
  }}
  .badge {{
    background: rgba(7, 16, 31, 0.84);
    backdrop-filter: blur(6px);
    border: 1px solid rgba(255,255,255,0.2);
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 0.72rem;
    font-weight: 700;
    color: #fff;
    letter-spacing: 0.02em;
  }}
  .badge.code {{ background: #facc15; color: #0f172a; border-color: #facc15; }}
  .badge.src-3d {{ background: rgba(16, 185, 129, 0.88); color: #042f2e; border-color: #34d399; }}
  .badge.src-nb {{ background: rgba(56, 189, 248, 0.88); color: #082f49; border-color: #7dd3fc; }}

  .compare-tags,
  .compare-v1-tags {{
    position: absolute;
    bottom: 10px;
    left: 10px;
    right: 10px;
    z-index: 7;
    display: none;
    justify-content: space-between;
    pointer-events: none;
  }}
  .media-box.mode-compare.has-raw .compare-tags {{ display: flex; }}
  .media-box.mode-compare-v1.has-v1 .compare-v1-tags {{ display: flex; }}

  .zoom-btn {{
    position: absolute;
    bottom: 10px;
    right: 10px;
    z-index: 8;
    background: rgba(7,16,31,0.82);
    border: 1px solid rgba(255,255,255,0.25);
    color: #fff;
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 0.72rem;
    cursor: pointer;
  }}
  .zoom-btn:hover {{ background: #0284c7; }}
  .media-box.mode-compare.has-raw .zoom-btn,
  .media-box.mode-compare-v1.has-v1 .zoom-btn {{ bottom: 38px; }}

  /* Overlays preview */
  .overlay-layer {{
    position: absolute;
    inset: 0;
    z-index: 9;
    display: none;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    pointer-events: none;
    padding: 18px;
    text-align: center;
  }}
  body.show-overlays .overlay-layer.active-ov {{
    display: flex;
  }}
  .ov-logos {{
    background: rgba(255,255,255,0.92);
    padding: 10px 18px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    gap: 18px;
    box-shadow: 0 12px 28px rgba(0,0,0,0.35);
  }}
  .ov-logos img {{
    position: static;
    height: 44px;
    width: auto;
    object-fit: contain;
  }}
  .ov-tagline {{
    margin-top: 12px;
    font-size: 1.05rem;
    font-weight: 700;
    color: #fff;
    text-shadow: 0 2px 10px rgba(0,0,0,0.85);
    letter-spacing: 0.04em;
    background: rgba(7,16,31,0.45);
    padding: 6px 16px;
    border-radius: 999px;
    border: 1px solid rgba(255,255,255,0.28);
  }}
  .ov-hud {{
    align-self: flex-start;
    margin-bottom: auto;
    margin-top: 26px;
    background: rgba(7,16,31,0.68);
    border: 1px solid rgba(56,189,248,0.55);
    color: #e0f2fe;
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.04em;
  }}

  /* Card Body */
  .card-body {{
    padding: 14px 16px 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
    flex: 1;
  }}
  .card-head {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 10px;
  }}
  .card-title {{
    margin: 0;
    font-size: 1.02rem;
    line-height: 1.28;
  }}
  .card-meta {{
    font-size: 0.76rem;
    color: var(--muted);
    margin-top: 2px;
  }}
  .card-toggle {{
    flex-shrink: 0;
    display: flex;
    gap: 4px;
  }}
  .card-toggle button {{
    background: rgba(7,16,31,0.65);
    border: 1px solid var(--border);
    color: #cbd5e1;
    border-radius: 6px;
    padding: 3px 7px;
    font-size: 0.7rem;
    font-weight: 700;
    cursor: pointer;
  }}
  .card-toggle button.on {{
    background: #0284c7;
    color: #fff;
    border-color: #38bdf8;
  }}
  .card-intent {{
    margin: 0;
    font-size: 0.85rem;
    color: #dbeafe;
  }}
  .prompt-box {{
    margin-top: auto;
    background: rgba(4, 10, 20, 0.72);
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 9px 11px;
  }}
  .prompt-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 5px;
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #7dd3fc;
    font-weight: 700;
  }}
  .copy-btn {{
    background: rgba(56,189,248,0.16);
    border: 1px solid rgba(56,189,248,0.4);
    color: #e0f2fe;
    border-radius: 5px;
    padding: 2px 8px;
    font-size: 0.68rem;
    font-weight: 700;
    cursor: pointer;
  }}
  .copy-btn:hover {{ background: #0284c7; color: #fff; }}
  .prompt-text {{
    font-family: ui-monospace, Consolas, monospace;
    font-size: 0.74rem;
    color: #cbd5e1;
    line-height: 1.42;
    margin: 0;
  }}

  /* Lightbox / Slideshow */
  .modal {{
    position: fixed;
    inset: 0;
    z-index: 200;
    background: rgba(2, 6, 14, 0.96);
    display: none;
    flex-direction: column;
    padding: 18px 24px;
  }}
  .modal.open {{ display: flex; }}
  .modal-top {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    padding-bottom: 12px;
    border-bottom: 1px solid var(--border);
  }}
  .modal-stage {{
    position: relative;
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    margin: 14px 0;
    min-height: 0;
  }}
  .modal-frame {{
    position: relative;
    height: 100%;
    max-width: 100%;
    aspect-ratio: 16 / 9;
    background: #000;
    border-radius: 12px;
    overflow: hidden;
    border: 1px solid var(--border);
  }}
  .modal-frame .media-box {{
    width: 100%;
    height: 100%;
  }}
  .modal-nav {{
    position: absolute;
    top: 50%;
    transform: translateY(-50%);
    background: rgba(15, 23, 42, 0.8);
    border: 1px solid var(--border);
    color: #fff;
    width: 46px;
    height: 46px;
    border-radius: 50%;
    font-size: 1.3rem;
    cursor: pointer;
    z-index: 20;
  }}
  .modal-nav:hover {{ background: #0284c7; }}
  .modal-nav.prev {{ left: 8px; }}
  .modal-nav.next {{ right: 8px; }}
  .modal-foot {{
    background: rgba(14, 26, 48, 0.88);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 14px;
    font-size: 0.85rem;
    display: flex;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
  }}
  .kbd {{
    background: #1e293b;
    border: 1px solid #475569;
    border-radius: 4px;
    padding: 1px 5px;
    font-size: 0.72rem;
    font-family: ui-monospace, monospace;
  }}

  /* Footer */
  footer {{
    max-width: 1480px;
    margin: 0 auto;
    padding: 18px 28px 36px;
    border-top: 1px solid var(--border);
    color: var(--muted);
    font-size: 0.8rem;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 12px;
  }}

  /* Print / PDF */
  @media print {{
    @page {{ size: A4 landscape; margin: 10mm; }}
    body {{ background: #fff !important; color: #0f172a !important; font-size: 9pt; }}
    .toolbar, .modal, .zoom-btn, .copy-btn, .card-toggle, .arc-wrap {{ display: none !important; }}
    .hero {{ padding: 0 0 8px; border-bottom: 2px solid #0f172a; }}
    .subtitle, .card-meta, footer {{ color: #334155 !important; }}
    .stat {{ background: #f8fafc !important; border-color: #cbd5e1 !important; color: #0f172a !important; }}
    .stat strong {{ color: #0f172a !important; }}
    .toma-section {{ page-break-before: always; margin-top: 0; }}
    .toma-header {{ background: #f1f5f9 !important; border-color: #cbd5e1 !important; color: #0f172a !important; page-break-after: avoid; }}
    .toma-intent {{ color: #334155 !important; }}
    .shots-grid {{ grid-template-columns: 1fr 1fr; gap: 10px; }}
    .shot-card {{ background: #fff !important; border: 1px solid #cbd5e1 !important; box-shadow: none !important; break-inside: avoid; page-break-inside: avoid; }}
    .card-intent {{ color: #1e293b !important; }}
    .prompt-box {{ background: #f8fafc !important; border-color: #cbd5e1 !important; }}
    .prompt-text {{ color: #334155 !important; font-size: 7pt; }}
    .prompt-head {{ color: #0369a1 !important; }}
    .media-box .raw-wrap, .media-box .v1-wrap, .media-box .compare-handle, .media-box .compare-v1-handle, .media-box .compare-input, .media-box .compare-v1-input, .media-box .compare-tags, .media-box .compare-v1-tags {{ display: none !important; }}
    .media-box .layer-final {{ display: block !important; }}
  }}
</style>
</head>
<body>

<header class="hero">
  <div class="hero-top">
    <div>
      <div class="brand-row">
        <div class="brand-logo-box">
          <img src="img/logos/logo_iuac_tight.png" alt="Logo IUAC">
          <img src="img/logos/logo_inac_frente_estudio.png" alt="Logo INAC">
        </div>
        <div>
          <h1>{hero_h1}</h1>
          <p class="subtitle">{hero_sub}</p>
        </div>
      </div>
    </div>
    <div class="stats">
      <div class="stat"><strong>7</strong><span>Tomas</span></div>
      <div class="stat"><strong>{total_shots}</strong><span>Viñetas</span></div>
      <div class="stat"><strong>4:14</strong><span>Duración</span></div>
      <div class="stat"><strong>{l4_count}</strong><span>{stat_3d_label}</span></div>
      <div class="stat"><strong>{stat_fmt_val}</strong><span>Formato</span></div>
    </div>
  </div>

  <div class="arc-wrap">
    <div class="arc-label">
      <span>Arco Lumínico Continuo (clic para saltar)</span>
      <span>Azul Diurno → Arquitectónico → Neutro / Industrial → Frío Radar → Atardecer Dorado</span>
    </div>
    <div class="arc-bar" id="arcBar"></div>
  </div>
</header>

<nav class="toolbar">
  <div class="toolbar-inner">
    <div class="btn-group" id="filterGroup">
      <button class="btn active" data-filter="all">Todas ({total_shots})</button>
      <button class="btn" data-filter="t1">T1</button>
      <button class="btn" data-filter="t2">T2</button>
      <button class="btn" data-filter="t3">T3</button>
      <button class="btn" data-filter="t4">T4</button>
      <button class="btn" data-filter="t5">T5</button>
      <button class="btn" data-filter="t6">T6</button>
      <button class="btn" data-filter="t7">T7</button>
      <button class="btn" data-filter="l4">{filter_3d_label}</button>
    </div>
    <div class="btn-group">
      <button class="btn active" id="modeFinalBtn" data-mode="final" style="{mode_btns_display}">{btn_final_label}</button>
      <button class="btn" id="modeRawBtn" data-mode="raw" style="{mode_btns_display}">{btn_raw_label}</button>
      <button class="btn" id="modeCompareBtn" data-mode="compare" style="{mode_btns_display}">{btn_compare_label}</button>
      <button class="btn" id="modeCompareV1Btn" data-mode="compare-v1" style="{v1_btn_display}">{btn_compare_v1_label}</button>
      <button class="btn" id="overlayBtn">Overlays</button>
      <button class="btn gold" id="slideshowBtn">Presentación</button>
      <button class="btn" onclick="window.print()">Imprimir / PDF</button>
    </div>
  </div>
</nav>

<main class="main">
  <section class="refs-grid">
    <details class="ref-panel">
      <summary>1. Biblia Visual y Candados de Continuidad</summary>
      <div class="ref-body">
        <ul class="bible-list">
          <li><strong>Óptica y formato</strong>Relación de aspecto 16:9 horizontal, fotorrealismo cinematográfico y arquitectónico de alta nitidez (lentes cine de 24 mm a 50 mm, profundidad de campo controlada).</li>
          <li><strong>Color y limpieza</strong>Colores vivos, luminosos y equilibrados; sin sombras sucias, viñeteados oscuros, marcos, textos ni marcas de agua generadas por IA.</li>
          <li><strong>Candado geográfico estricto</strong>Todas las vistas exteriores muestran exclusivamente el paisaje terrestre interior de Barcelona, Anzoátegui (pista, plataforma, trama urbana, sabana y serranía distante). <strong>Nunca incluir mar, playa ni costa.</strong></li>
          <li><strong>Espacio negativo para gráficos</strong>En las viñetas con logos institucionales, overlays de ruta o lema final se reserva espacio limpio; toda tipografía y vectores se montan en postproducción (usa el botón <em>Overlays</em> arriba para previsualizarlos).</li>
          <li><strong>Arco lumínico</strong>Azul diurno brillante (Tomas 1–2) → Luz arquitectónica interior viva (Tomas 3–4) → Luz funcional neutra e industrial (Toma 5) → Luz fría tecnológica con pantallas brillantes (Toma 6) → Atardecer dorado cálido en cielo despejado (Toma 7).</li>
        </ul>
      </div>
    </details>

    <details class="ref-panel">
      <summary>Catálogo de Escenarios Base ([ESC-01] .. [ESC-07])</summary>
      <div class="ref-body">
        <table class="clean">
          <thead><tr><th>Código</th><th>Escenario Base (Scene Ingredients)</th><th>Paleta y Atmósfera</th></tr></thead>
          <tbody id="escTableBody"></tbody>
        </table>
      </div>
    </details>

    <details class="ref-panel">
      <summary>2. Mapa Maestro de Continuidad Visual</summary>
      <div class="ref-body">
        <table class="clean">
          <thead><tr><th>Toma</th><th>Título y Área</th><th>Duración</th><th>Viñetas</th><th>Movimiento Eje de Cámara</th></tr></thead>
          <tbody id="mapTableBody"></tbody>
        </table>
      </div>
    </details>
  </section>

  <div id="tomasContainer"></div>
</main>

<footer>
  <span>IUAC Núcleo Oriente · Aeropuerto Internacional G/D José Antonio Anzoátegui (SVBC), Barcelona, Anzoátegui, Venezuela.</span>
  <span>{footer_pipeline}</span>
</footer>

<div class="modal" id="modal">
  <div class="modal-top">
    <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
      <span class="badge code" id="mCode">1.1</span>
      <strong id="mTitle" style="font-size:1.05rem;"></strong>
      <span class="badge" id="mTime"></span>
      <span class="badge" id="mSrc"></span>
    </div>
    <div class="btn-group">
      <button class="btn" id="mModeFinal" style="{mode_btns_display}">{m_btn_final}</button>
      <button class="btn" id="mModeRaw" style="{mode_btns_display}">{m_btn_raw}</button>
      <button class="btn" id="mModeCompare" style="{mode_btns_display}">{m_btn_compare}</button>
      <button class="btn" id="mModeCompareV1" style="{v1_btn_display}">{m_btn_compare_v1}</button>
      <button class="btn" id="mOverlays">Overlays</button>
      <button class="btn" id="mClose">Cerrar (Esc)</button>
    </div>
  </div>
  <div class="modal-stage">
    <button class="modal-nav prev" id="mPrev" aria-label="Anterior">‹</button>
    <div class="modal-frame" id="mFrame"></div>
    <button class="modal-nav next" id="mNext" aria-label="Siguiente">›</button>
  </div>
  <div class="modal-foot">
    <div style="max-width:74%;">
      <div id="mIntent" style="margin-bottom:4px;color:#e2e8f0;"></div>
      <div id="mPrompt" style="font-family:ui-monospace,Consolas,monospace;font-size:0.74rem;color:#93c5fd;"></div>
    </div>
    <div style="color:#94a3b8;font-size:0.76rem;white-space:nowrap;">
      <span class="kbd">←</span> <span class="kbd">→</span> Navegar · <span class="kbd">C</span> Alternar Final/3D/Comparar · <span class="kbd">O</span> Overlays · <span class="kbd">Esc</span> Salir
    </div>
  </div>
</div>

<script>
const DATA = {payload_json};

let globalMode = "final";
let currentFilter = "all";
let modalIdx = 0;
let modalMode = "compare";

function escHtml(s) {{
  return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}}

function overlayHtml(ov) {{
  if (!ov) return "";
  if (ov === "logos_intro") {{
    return `<div class="overlay-layer active-ov">
      <div class="ov-logos">
        <img src="img/logos/logo_iuac_tight.png" alt="IUAC">
        <img src="img/logos/logo_inac_frente_estudio.png" alt="INAC">
      </div>
      <div class="ov-tagline">INSTITUTO UNIVERSITARIO DE AERONÁUTICA CIVIL · NÚCLEO ORIENTE</div>
    </div>`;
  }}
  if (ov === "logos_outro") {{
    return `<div class="overlay-layer active-ov">
      <div class="ov-logos">
        <img src="img/logos/logo_iuac_tight.png" alt="IUAC">
        <img src="img/logos/logo_inac_frente_estudio.png" alt="INAC">
      </div>
    </div>`;
  }}
  if (ov === "tagline_outro") {{
    return `<div class="overlay-layer active-ov">
      <div class="ov-logos" style="margin-bottom:8px;">
        <img src="img/logos/logo_iuac_tight.png" alt="IUAC">
        <img src="img/logos/logo_inac_frente_estudio.png" alt="INAC">
      </div>
      <div class="ov-tagline" style="font-size:1.12rem;">«Formando una generación sin límites»</div>
    </div>`;
  }}
  if (ov === "connectivity") {{
    return `<div class="overlay-layer active-ov"><div class="ov-hud">SVBC · Conectividad Metropolitana · Nacional · Internacional</div></div>`;
  }}
  if (ov === "ecosystem") {{
    return `<div class="overlay-layer active-ov"><div class="ov-hud">HUB INTEGRADO: Pista SVBC · Terminal · IUAC · CEMAE · INAC</div></div>`;
  }}
  return "";
}}

function buildMediaInner(shot, mode, isModal = false) {{
  const finalSrc = `img/final/${{shot.id}}.jpg`;
  const rawSrc = `img/raw/${{shot.id}}_raw.jpg`;
  const v1Src = `img/v1/${{shot.id}}.jpg`;
  const hasV1 = Boolean(DATA.ui && DATA.ui.has_v1);
  const lazyAttr = isModal ? "" : ' loading="lazy"';
  let effMode = mode;
  if (effMode === "compare-v1" && !hasV1) effMode = "final";
  if ((effMode === "raw" || effMode === "compare") && !shot.has_raw) effMode = "final";
  const badgeTxt = shot.is_3d_l4 ? DATA.ui.card_tag_3d : DATA.ui.card_tag_sky;
  return `
    <div class="media-box mode-${{effMode}} ${{shot.has_raw ? "has-raw" : ""}} ${{hasV1 ? "has-v1" : ""}}" data-shot="${{shot.id}}" data-mode="${{effMode}}">
      <img class="layer-final"${{lazyAttr}} src="${{finalSrc}}" alt="Viñeta ${{shot.code}} Final">
      ${{shot.has_raw ? `
        <img class="layer-raw"${{lazyAttr}} src="${{rawSrc}}" alt="Viñeta ${{shot.code}} Render 3D">
        <div class="raw-wrap"><img${{lazyAttr}} src="${{rawSrc}}" alt="Viñeta ${{shot.code}} Render 3D Comparar"></div>
        <div class="compare-handle"><div class="compare-knob">↔</div></div>
        <input class="compare-input" type="range" min="0" max="100" value="50" aria-label="Comparar Render 3D vs Final">
        <div class="compare-tags">
          <span class="badge">${{escHtml(DATA.ui.compare_left_tag)}}</span>
          <span class="badge">${{escHtml(DATA.ui.compare_right_tag)}}</span>
        </div>
      ` : ""}}
      ${{hasV1 ? `
        <div class="v1-wrap"><img${{lazyAttr}} src="${{v1Src}}" alt="Viñeta ${{shot.code}} Storyboard v1.0"></div>
        <div class="compare-v1-handle"><div class="compare-knob">↔</div></div>
        <input class="compare-v1-input" type="range" min="0" max="100" value="50" aria-label="Comparar v1.0 vs v2.0">
        <div class="compare-v1-tags">
          <span class="badge">${{escHtml(DATA.ui.compare_v1_left_tag)}}</span>
          <span class="badge">${{escHtml(DATA.ui.compare_v1_right_tag)}}</span>
        </div>
      ` : ""}}
      <div class="m-badges">
        <div style="display:flex;gap:6px;align-items:center;">
          <span class="badge code">${{shot.code}}</span>
          <span class="badge">${{shot.time}}</span>
        </div>
        <span class="badge ${{shot.is_3d_l4 ? "src-3d" : "src-nb"}}">${{escHtml(badgeTxt)}}</span>
      </div>
      ${{isModal ? "" : `<button class="zoom-btn" data-open="${{shot.id}}">Ampliar</button>`}}
      ${{overlayHtml(shot.overlay)}}
    </div>
  `;
}}

function bindCompareSliders(scope) {{
  scope.querySelectorAll(".compare-input").forEach(inp => {{
    inp.addEventListener("input", () => {{
      const box = inp.closest(".media-box");
      const v = inp.value;
      const rw = box.querySelector(".raw-wrap");
      const hd = box.querySelector(".compare-handle");
      if (rw) rw.style.clipPath = `inset(0 ${{100 - v}}% 0 0)`;
      if (hd) hd.style.left = `${{v}}%`;
    }});
  }});
  scope.querySelectorAll(".compare-v1-input").forEach(inp => {{
    inp.addEventListener("input", () => {{
      const box = inp.closest(".media-box");
      const v = inp.value;
      const vw = box.querySelector(".v1-wrap");
      const hd = box.querySelector(".compare-v1-handle");
      if (vw) vw.style.clipPath = `inset(0 ${{100 - v}}% 0 0)`;
      if (hd) hd.style.left = `${{v}}%`;
    }});
  }});
}}

function initTablesAndArc() {{
  const totalSec = DATA.continuity.reduce((a, b) => a + b.sec, 0);
  const arcBar = document.getElementById("arcBar");
  arcBar.innerHTML = DATA.continuity.map(c => `
    <button class="arc-seg" style="flex:${{c.sec / totalSec}};background:${{c.gradient}};" data-jump="toma-${{c.toma}}" title="Toma ${{c.toma}}: ${{escHtml(c.title)}} (${{c.duration}})">
      <span>T${{c.toma}}</span><small>${{c.sec}}s</small>
    </button>
  `).join("");
  arcBar.querySelectorAll(".arc-seg").forEach(b => {{
    b.addEventListener("click", () => {{
      const el = document.getElementById(b.dataset.jump);
      if (el) el.scrollIntoView({{ behavior: "smooth" }});
    }});
  }});

  document.getElementById("escTableBody").innerHTML = DATA.scenes.map(s => `
    <tr>
      <td><span class="esc-pill"><span class="esc-dot" style="background:${{s.color}};"></span>[${{s.code}}]</span></td>
      <td>${{escHtml(s.title)}}</td>
      <td>${{escHtml(s.palette)}}</td>
    </tr>
  `).join("");

  document.getElementById("mapTableBody").innerHTML = DATA.continuity.map(c => `
    <tr>
      <td><strong>Toma ${{c.toma}}</strong></td>
      <td>${{escHtml(c.title)}}</td>
      <td>${{escHtml(c.duration)}}</td>
      <td>${{escHtml(c.vinetas)}}</td>
      <td>${{escHtml(c.move)}}</td>
    </tr>
  `).join("");
}}

function renderTomas() {{
  const container = document.getElementById("tomasContainer");
  let html = "";
  for (let t = 1; t <= 7; t++) {{
    const meta = DATA.tomas[String(t)];
    const cont = DATA.continuity.find(c => c.toma === t);
    const list = DATA.shots.filter(s => s.toma === t);
    html += `<section class="toma-section" id="toma-${{t}}" data-toma="${{t}}" style="--toma-accent:${{cont.accent}};">
      <div class="toma-header">
        <div class="toma-header-top">
          <h2>${{escHtml(meta.title)}}</h2>
          <div class="toma-meta">
            <span class="badge">${{escHtml(meta.duration)}}</span>
            <span class="esc-pill"><span class="esc-dot" style="background:${{cont.accent}};"></span>[${{meta.esc}}]</span>
            <span class="badge">${{list.length}} viñetas</span>
          </div>
        </div>
        <p class="toma-intent">${{escHtml(meta.intent)}}</p>
      </div>
      <div class="shots-grid">
        ${{list.map(s => `
          <article class="shot-card" data-toma="${{s.toma}}" data-raw="${{s.has_raw ? "1" : "0"}}" data-l4="${{s.is_3d_l4 ? "1" : "0"}}" data-id="${{s.id}}">
            ${{buildMediaInner(s, globalMode, false)}}
            <div class="card-body">
              <div class="card-head">
                <div>
                  <h3 class="card-title">${{s.code}} — ${{escHtml(s.title)}}</h3>
                  <div class="card-meta">${{escHtml(s.source_note)}} · Lente ${{escHtml(s.lens)}} · [${{s.esc}}]</div>
                </div>
                ${{(s.has_raw || (DATA.ui && DATA.ui.has_v1)) ? `
                  <div class="card-toggle" data-card-toggle="${{s.id}}">
                    <button data-cm="final" class="on">Final</button>
                    ${{s.has_raw ? `<button data-cm="raw">3D</button><button data-cm="compare">↔</button>` : ""}}
                    ${{(DATA.ui && DATA.ui.has_v1) ? `<button data-cm="compare-v1">v1↔v2</button>` : ""}}
                  </div>
                ` : ""}}
              </div>
              <p class="card-intent"><strong>Intención y cámara:</strong> ${{escHtml(s.intent)}}</p>
              <div class="prompt-box">
                <div class="prompt-head">
                  <span>Google Flow Prompt (EN)</span>
                  <button class="copy-btn" data-copy="${{s.id}}">Copiar</button>
                </div>
                <p class="prompt-text">${{escHtml(s.prompt)}}</p>
              </div>
            </div>
          </article>
        `).join("")}}
      </div>
    </section>`;
  }}
  container.innerHTML = html;
  bindCompareSliders(container);

  container.querySelectorAll(".card-toggle button").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const wrap = btn.closest(".card-toggle");
      const card = btn.closest(".shot-card");
      const box = card.querySelector(".media-box");
      const m = btn.dataset.cm;
      wrap.querySelectorAll("button").forEach(b => b.classList.toggle("on", b === btn));
      box.classList.remove("mode-final", "mode-raw", "mode-compare", "mode-compare-v1");
      box.classList.add("mode-" + m);
      box.dataset.mode = m;
    }});
  }});

  container.querySelectorAll(".copy-btn").forEach(btn => {{
    btn.addEventListener("click", async () => {{
      const s = DATA.shots.find(x => x.id === btn.dataset.copy);
      try {{
        await navigator.clipboard.writeText(s.prompt);
      }} catch {{
        const ta = document.createElement("textarea");
        ta.value = s.prompt;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        ta.remove();
      }}
      const old = btn.textContent;
      btn.textContent = "Copiado";
      setTimeout(() => (btn.textContent = old), 1200);
    }});
  }});

  container.querySelectorAll(".zoom-btn").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const idx = DATA.shots.findIndex(x => x.id === btn.dataset.open);
      openModal(idx >= 0 ? idx : 0);
    }});
  }});
}}

function applyGlobalMode(mode) {{
  globalMode = mode;
  document.getElementById("modeFinalBtn").classList.toggle("active", mode === "final");
  document.getElementById("modeRawBtn").classList.toggle("active", mode === "raw");
  document.getElementById("modeCompareBtn").classList.toggle("active", mode === "compare");
  const cv1Btn = document.getElementById("modeCompareV1Btn");
  if (cv1Btn) cv1Btn.classList.toggle("active", mode === "compare-v1");
  const hasV1 = Boolean(DATA.ui && DATA.ui.has_v1);
  document.querySelectorAll(".shot-card").forEach(card => {{
    const hasRaw = card.dataset.raw === "1";
    let eff = mode;
    if (eff === "compare-v1" && !hasV1) eff = "final";
    else if ((eff === "raw" || eff === "compare") && !hasRaw) eff = "final";
    const box = card.querySelector(".media-box");
    box.classList.remove("mode-final", "mode-raw", "mode-compare", "mode-compare-v1");
    box.classList.add("mode-" + eff);
    box.dataset.mode = eff;
    const tog = card.querySelector(".card-toggle");
    if (tog) {{
      tog.querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.cm === eff));
    }}
  }});
}}

function applyFilter(f) {{
  currentFilter = f;
  document.querySelectorAll("#filterGroup .btn").forEach(b => b.classList.toggle("active", b.dataset.filter === f));
  document.querySelectorAll(".shot-card").forEach(card => {{
    let show = true;
    if (f === "raw") show = card.dataset.raw === "1";
    else if (f === "l4") show = card.dataset.l4 === "1";
    else if (f.startsWith("t")) show = card.dataset.toma === f.slice(1);
    card.classList.toggle("hidden", !show);
  }});
  document.querySelectorAll(".toma-section").forEach(sec => {{
    const anyVis = sec.querySelectorAll(".shot-card:not(.hidden)").length > 0;
    sec.style.display = anyVis ? "" : "none";
  }});
}}

function renderModal() {{
  const s = DATA.shots[modalIdx];
  const hasV1 = Boolean(DATA.ui && DATA.ui.has_v1);
  let eff = modalMode;
  if (eff === "compare-v1" && !hasV1) eff = "final";
  else if ((eff === "raw" || eff === "compare") && !s.has_raw) eff = "final";
  document.getElementById("mCode").textContent = s.code;
  document.getElementById("mTitle").textContent = s.title;
  document.getElementById("mTime").textContent = s.time;
  document.getElementById("mSrc").textContent = s.source_note;
  document.getElementById("mIntent").textContent = s.intent;
  document.getElementById("mPrompt").textContent = s.prompt;
  document.getElementById("mModeFinal").classList.toggle("active", eff === "final");
  document.getElementById("mModeRaw").classList.toggle("active", eff === "raw");
  document.getElementById("mModeCompare").classList.toggle("active", eff === "compare");
  const mcv1 = document.getElementById("mModeCompareV1");
  if (mcv1) {{
    mcv1.classList.toggle("active", eff === "compare-v1");
    mcv1.disabled = !hasV1;
  }}
  document.getElementById("mModeRaw").disabled = !s.has_raw;
  document.getElementById("mModeCompare").disabled = !s.has_raw;
  const frame = document.getElementById("mFrame");
  frame.innerHTML = buildMediaInner(s, eff, true);
  bindCompareSliders(frame);
}}

function openModal(idx) {{
  modalIdx = (idx + DATA.shots.length) % DATA.shots.length;
  modalMode = globalMode;
  document.getElementById("modal").classList.add("open");
  renderModal();
}}

function closeModal() {{
  document.getElementById("modal").classList.remove("open");
}}

function toggleOverlays() {{
  const on = document.body.classList.toggle("show-overlays");
  document.getElementById("overlayBtn").classList.toggle("toggle-on", on);
  document.getElementById("mOverlays").classList.toggle("toggle-on", on);
}}

initTablesAndArc();
renderTomas();

document.querySelectorAll("#filterGroup .btn").forEach(b => b.addEventListener("click", () => applyFilter(b.dataset.filter)));
document.getElementById("modeFinalBtn").addEventListener("click", () => applyGlobalMode("final"));
document.getElementById("modeRawBtn").addEventListener("click", () => applyGlobalMode("raw"));
document.getElementById("modeCompareBtn").addEventListener("click", () => applyGlobalMode("compare"));
const _cv1Global = document.getElementById("modeCompareV1Btn");
if (_cv1Global) _cv1Global.addEventListener("click", () => applyGlobalMode("compare-v1"));
document.getElementById("overlayBtn").addEventListener("click", toggleOverlays);
document.getElementById("mOverlays").addEventListener("click", toggleOverlays);
document.getElementById("slideshowBtn").addEventListener("click", () => openModal(0));
document.getElementById("mClose").addEventListener("click", closeModal);
document.getElementById("mPrev").addEventListener("click", () => {{ modalIdx = (modalIdx - 1 + DATA.shots.length) % DATA.shots.length; renderModal(); }});
document.getElementById("mNext").addEventListener("click", () => {{ modalIdx = (modalIdx + 1) % DATA.shots.length; renderModal(); }});
document.getElementById("mModeFinal").addEventListener("click", () => {{ modalMode = "final"; renderModal(); }});
document.getElementById("mModeRaw").addEventListener("click", () => {{ modalMode = "raw"; renderModal(); }});
document.getElementById("mModeCompare").addEventListener("click", () => {{ modalMode = "compare"; renderModal(); }});
const _cv1Modal = document.getElementById("mModeCompareV1");
if (_cv1Modal) _cv1Modal.addEventListener("click", () => {{ modalMode = "compare-v1"; renderModal(); }});

document.addEventListener("keydown", e => {{
  if (!document.getElementById("modal").classList.contains("open")) return;
  if (e.key === "Escape") closeModal();
  else if (e.key === "ArrowRight") {{ modalIdx = (modalIdx + 1) % DATA.shots.length; renderModal(); }}
  else if (e.key === "ArrowLeft") {{ modalIdx = (modalIdx - 1 + DATA.shots.length) % DATA.shots.length; renderModal(); }}
  else if (e.key.toLowerCase() === "o") toggleOverlays();
  else if (e.key.toLowerCase() === "c") {{
    const s = DATA.shots[modalIdx];
    const hasV1 = Boolean(DATA.ui && DATA.ui.has_v1);
    const modes = ["final"];
    if (s.has_raw) modes.push("raw", "compare");
    if (hasV1) modes.push("compare-v1");
    if (modes.length <= 1) return;
    const cur = modes.indexOf(modalMode);
    modalMode = modes[(cur + 1) % modes.length];
    renderModal();
  }}
}});
</script>
</body>
</html>
"""


def verify_output(
    out_root: Path | None = None,
    has_v1: bool = False,
    version_label: str = "",
) -> dict[str, Any]:
    eff_out = out_root if out_root is not None else OUT_ROOT
    errors = []
    final_ok = 0
    raw_ok = 0
    v1_ok = 0
    for s in SHOTS:
        fp = eff_out / "img" / "final" / f"{s['id']}.jpg"
        if not fp.is_file():
            errors.append(f"Falta final: {fp.name}")
        else:
            sz = fp.stat().st_size
            with Image.open(fp) as im:
                im.verify()
            with Image.open(fp) as im:
                w, h = im.size
                ratio = w / float(h)
            if sz < 30_000:
                errors.append(f"Final muy pequeno ({sz}B): {fp.name}")
            if abs(ratio - (16.0 / 9.0)) > 0.04:
                errors.append(f"Ratio no 16:9 ({ratio:.3f}): {fp.name}")
            final_ok += 1
        if s["has_raw"]:
            rp = eff_out / "img" / "raw" / f"{s['id']}_raw.jpg"
            if not rp.is_file():
                errors.append(f"Falta raw: {rp.name}")
            else:
                sz = rp.stat().st_size
                with Image.open(rp) as im:
                    im.verify()
                with Image.open(rp) as im:
                    w, h = im.size
                    ratio = w / float(h)
                if sz < 30_000:
                    errors.append(f"Raw muy pequeno ({sz}B): {rp.name}")
                if abs(ratio - (16.0 / 9.0)) > 0.04:
                    errors.append(f"Ratio raw no 16:9 ({ratio:.3f}): {rp.name}")
                raw_ok += 1
        if has_v1:
            vp = eff_out / "img" / "v1" / f"{s['id']}.jpg"
            if not vp.is_file():
                errors.append(f"Falta v1: {vp.name}")
            else:
                sz = vp.stat().st_size
                with Image.open(vp) as im:
                    im.verify()
                with Image.open(vp) as im:
                    w, h = im.size
                    ratio = w / float(h)
                if sz < 20_000:
                    errors.append(f"v1 muy pequeno ({sz}B): {vp.name}")
                if abs(ratio - (16.0 / 9.0)) > 0.04:
                    errors.append(f"Ratio v1 no 16:9 ({ratio:.3f}): {vp.name}")
                v1_ok += 1

    logos_ok = 0
    for ln in ("logo_iuac_tight.png", "logo_inac_frente_estudio.png"):
        lp = eff_out / "img" / "logos" / ln
        if lp.is_file() and lp.stat().st_size > 1000:
            logos_ok += 1
        else:
            errors.append(f"Falta logo: {ln}")

    html_p = eff_out / "index.html"
    fallback_p = eff_out / "index_v2.html"
    active_html = html_p if (html_p.is_file() and html_p.stat().st_size >= 10_000) else fallback_p
    html_ok = active_html.is_file() and active_html.stat().st_size >= 10_000
    if not html_ok:
        errors.append("index.html ausente o incompleto")
    elif version_label:
        html_txt = active_html.read_text(encoding="utf-8")
        forbidden_hits = re.findall(r"L10|10_MAESTRO|11_MAESTRO|3D L4", html_txt)
        if forbidden_hits:
            errors.append(f"Codigos tecnicos prohibidos en HTML ({len(forbidden_hits)}): {sorted(set(forbidden_hits))}")

    res: dict[str, Any] = {
        "final_ok": final_ok,
        "raw_ok": raw_ok,
        "logos_ok": logos_ok,
        "errors": errors,
        "ok": len(errors) == 0,
    }
    if has_v1:
        res["v1_ok"] = v1_ok
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", default=str(RAW_DIR))
    ap.add_argument("--final-dir", default=str(FINAL_DIR))
    ap.add_argument("--out-dir", default=str(OUT_ROOT))
    ap.add_argument("--max-w", type=int, default=1280)
    ap.add_argument("--jpg-quality", type=int, default=92)
    ap.add_argument("--version-label", default="")
    ap.add_argument("--compare-v1-dir", default="")
    ap.add_argument("--report-json", default="")
    ap.add_argument("--ai-enhanced", action="store_true")
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--backup-drive", action="store_true")
    ap.add_argument("--allow-partial", action="store_true")
    args = ap.parse_args()

    raw_dir = Path(args.raw_dir)
    final_dir = Path(args.final_dir)
    out_root = Path(args.out_dir)
    compare_v1_dir = Path(args.compare_v1_dir) if args.compare_v1_dir else None
    has_v1 = bool(compare_v1_dir is not None)
    report_json = Path(args.report_json) if args.report_json else None
    version_label = str(args.version_label or "").strip()

    if args.verify_only:
        res = verify_output(out_root=out_root, has_v1=has_v1, version_label=version_label)
        return 0 if res["ok"] else 1

    runtime_shots = _build_runtime_shots(
        version_label=version_label,
        report_json=report_json,
        ai_enhanced=bool(args.ai_enhanced),
    )

    (out_root / "img" / "final").mkdir(parents=True, exist_ok=True)
    (out_root / "img" / "raw").mkdir(parents=True, exist_ok=True)
    for stale_raw in (out_root / "img" / "raw").glob("*_raw.jpg"):
        stale_raw.unlink(missing_ok=True)
    (out_root / "img" / "logos").mkdir(parents=True, exist_ok=True)
    if has_v1:
        (out_root / "img" / "v1").mkdir(parents=True, exist_ok=True)
        for stale_v1 in (out_root / "img" / "v1").glob("*.jpg"):
            stale_v1.unlink(missing_ok=True)

    # Logos
    if LOGO_IUAC_SRC.is_file():
        shutil.copy2(LOGO_IUAC_SRC, out_root / "img" / "logos" / "logo_iuac_tight.png")
    if LOGO_INAC_SRC.is_file():
        shutil.copy2(LOGO_INAC_SRC, out_root / "img" / "logos" / "logo_inac_frente_estudio.png")

    # Exportar JPEGs optimizados
    raw_q = min(95, max(85, int(args.jpg_quality) - 2))
    v1_max_w = min(1920, int(args.max_w))
    for s in runtime_shots:
        src_f = final_dir / f"{s['id']}.png"
        dst_f = out_root / "img" / "final" / f"{s['id']}.jpg"
        if src_f.is_file():
            info = _save_jpg(src_f, dst_f, max_w=int(args.max_w), quality=int(args.jpg_quality))
            print(f"[HTML] final {s['id']}: {info}")
        elif not args.allow_partial:
            raise FileNotFoundError(f"Falta imagen final: {src_f}")

        if s["has_raw"]:
            src_r = raw_dir / f"{s['id']}_raw.png"
            dst_r = out_root / "img" / "raw" / f"{s['id']}_raw.jpg"
            if src_r.is_file():
                info = _save_jpg(src_r, dst_r, max_w=int(args.max_w), quality=raw_q)
                print(f"[HTML] raw   {s['id']}: {info}")
            elif not args.allow_partial:
                raise FileNotFoundError(f"Falta render raw: {src_r}")

        if has_v1 and compare_v1_dir is not None:
            src_v1 = compare_v1_dir / f"{s['id']}.png"
            dst_v1 = out_root / "img" / "v1" / f"{s['id']}.jpg"
            if src_v1.is_file():
                info = _save_jpg(src_v1, dst_v1, max_w=v1_max_w, quality=90)
                print(f"[HTML] v1    {s['id']}: {info}")
            elif not args.allow_partial:
                raise FileNotFoundError(f"Falta imagen v1: {src_v1}")

    _build_final_contact_sheet(
        final_dir=final_dir,
        shots=runtime_shots,
        version_label=version_label,
        ai_enhanced=bool(args.ai_enhanced),
    )

    html_p = out_root / "index.html"
    fallback_html = out_root / "index_v2.html"
    tmp_html = out_root / "index.html.tmp"
    tmp_html.write_text(
        generate_html(
            shots=runtime_shots,
            version_label=version_label,
            has_v1=has_v1,
            max_w=int(args.max_w),
            ai_enhanced=bool(args.ai_enhanced),
        ),
        encoding="utf-8",
    )
    used_fallback = False
    try:
        tmp_html.replace(html_p)
        print(f"[HTML] Escrito {html_p} ({html_p.stat().st_size / 1024:.1f} KB)")
    except PermissionError:
        shutil.copy2(tmp_html, fallback_html)
        tmp_html.unlink(missing_ok=True)
        used_fallback = True
        print(f"[HTML] AVISO: index.html bloqueado por navegador abierto; escrito en {fallback_html} ({fallback_html.stat().st_size / 1024:.1f} KB)")

    res = verify_output(out_root=out_root, has_v1=has_v1, version_label=version_label)
    if not res["ok"] and not args.allow_partial:
        return 1

    drive_dst = DRIVE_BACKUP.parent / out_root.name
    if args.backup_drive and drive_dst.parent.is_dir():
        if drive_dst.exists():
            shutil.rmtree(drive_dst)
        shutil.copytree(out_root, drive_dst, ignore=shutil.ignore_patterns("index.html.tmp"))
        if used_fallback or (
            fallback_html.is_file()
            and html_p.is_file()
            and fallback_html.stat().st_mtime > html_p.stat().st_mtime
        ):
            shutil.copy2(fallback_html, drive_dst / "index.html")
            (drive_dst / "index_v2.html").unlink(missing_ok=True)
        print(f"[HTML] Respaldado en Google Drive: {drive_dst}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
