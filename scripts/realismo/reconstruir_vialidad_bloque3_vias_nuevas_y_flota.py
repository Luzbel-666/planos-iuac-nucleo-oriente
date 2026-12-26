#!/usr/bin/env python3
"""
scripts/realismo/reconstruir_vialidad_bloque3_vias_nuevas_y_flota.py

Reconstrucción vial modular e idempotente — BLOQUE 3 (VIAL_W3):
  1. Vías faltantes OSM (SEG-09C: CORR_06..CORR_09) en proyección elipsoidal WGS84 ENU exacta.
     - Origen INMUTABLE de la escena maestra 09_MAESTRO_REALISMO.blend:
       ORIGIN_LAT = 10.107926° N, ORIGIN_LON = -64.685611° W, Z0_MSL = 5.0 m.
       (NO usar 10.1072, -64.6892, pues desplazaría ~400 m respecto a pistas y ortofotos.)
     - CORR_06: Loop Terminal Comercial SVBC (respetando SVBC_Terminal, 0 invasiones).
     - CORR_07: Rama Este / E-W (reubicando M4_Veg_* que estorben).
     - CORR_08: Vía SW SENIAT (bordeando HANAGARES_2, SVBC_Terminal, Pabellon_Naranja, ARFF;
                reubicando vegetación y props GSE).
     - CORR_09: Galpones Este / entorno (integrado sin solape con INTB_Aero_Bulevar_Piso ni
                INTB_Aero_Sur_*).
  2. Extensión de cobertura de suelo/terreno donde termina la ortofoto z18 (Y > 650 m y X > 650 m)
     sin tocar ni sobrescribir M4_Terreno_Ortofoto_IUAC_z18 / z19.
  3. Reposicionamiento y orientación de la flota vehicular M3_Vehiculo_Via_01..14 (V01..V14):
     - Frente real local confirmado 3/3 = -Y  =>  rot_z = atan2(tx, -ty).
     - 14/14 en carril derecho (latR > 0), sentido legal oneway (|dAz| < 15°),
       ruedas apoyadas exactamente sobre Z_asfalto.
     - Desempate V11 sobre OSM 965211706 (calzada_se_troncal NE).
  4. Inmutables preservados: SVBC_Pistas_15_33_y_02_20, INT_FINAL_Edificio_IUAC_Root,
     M4_Terreno_Ortofoto_IUAC_z18/z19, y las 3 barreras de SEG-03 (FP-04).

Uso (Blender 3.6.23 LTS, 100 % autocontenido, sin dependencias externas):
    blender --background <in.blend> --python-exit-code 1 \
      --python scripts/realismo/reconstruir_vialidad_bloque3_vias_nuevas_y_flota.py -- \
      --output <out.blend> [--osm-json <ruta>] [--report-json <ruta>]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import bpy
import bmesh
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

# ---------------------------------------------------------------------------
# Constantes geodésicas WGS84 ENU (inmutables — verificadas 3/3 en escena)
# ---------------------------------------------------------------------------
ORIGIN_LAT = 10.107926
ORIGIN_LON = -64.685611
ORIGIN_H_MSL = 5.0
WGS84_A = 6378137.0
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)

COLLECTION_NAME = "Realismo_Vialidad_Bloque3_SEG09C"

# Jerarquía Z estricta (libre de Z-fighting >= 12 mm contra plataformas y ortofotos)
Z_ROAD_TOP = -0.015
Z_ROAD_BOT = -0.036
Z_CURB_TOP = 0.125
Z_CURB_BOT = -0.036
Z_SIDEWALK_TOP = 0.125
Z_SIDEWALK_BOT = -0.036
Z_EXT_TERRAIN_TOP = -0.086  # +14 mm sobre SVBC_Terreno_Satelital (-0.100 m), 0 XY overlap z18/z19
Z_EXT_TERRAIN_BOT = -0.098
Z_CANONICAL_FALLBACK_ROAD = -0.012  # Fallback solo si Bloque 1 aún no reconstruyó calzada

CURB_WIDTH = 0.20
CURB_GAP = 0.01
SIDEWALK_WIDTH = 1.80
BUILDING_MARGIN = 0.30
MAX_LAT_SHIFT_M = 0.90  # Mantiene error medio OSM < 1.0 m

# Límites de ortofotos inmutables (verificados en 09_MAESTRO_REALISMO.blend)
Z18_X_MAX = 650.0
Z18_Y_MAX = 650.0
INTB_BULEVAR_EXCLUSION = (369.9, 624.3, 33.6, 56.8)  # xmin, xmax, ymin, ymax

# ---------------------------------------------------------------------------
# Polilíneas OSM WGS84 embebidas (38 vías — 0 dependencias externas)
# __EMBEDDED_OSM_WAYS_PLACEHOLDER__
# ---------------------------------------------------------------------------
EMBEDDED_OSM_WAYS_LATLON: dict[str, dict[str, Any]] = {
    '118845963': {'tags': {'highway': 'service', 'oneway': 'yes', 'name': 'Avenida Aeropuerto'}, 'closed': False, 'latlon': [[10.1080516, -64.6855735], [10.1080529, -64.6855132], [10.108109, -64.685204], [10.10818, -64.6848676], [10.1081925, -64.6848082], [10.1082041, -64.6847534], [10.108245, -64.6846193], [10.1083757, -64.6842773], [10.108509, -64.683997]]},
    '118845973': {'tags': {'highway': 'service', 'oneway': 'yes'}, 'closed': False, 'latlon': [[10.1047502, -64.6825287], [10.1045999, -64.682427], [10.1044178, -64.6822808], [10.1043015, -64.682188], [10.1040692, -64.6819845], [10.1039395, -64.6818714], [10.1038708, -64.6818231], [10.1038009, -64.681799], [10.1037296, -64.6817976], [10.1036536, -64.6817974]]},
    '118845987': {'tags': {'highway': 'service', 'oneway': 'yes', 'name': 'Avenida Aeropuerto'}, 'closed': False, 'latlon': [[10.1086491, -64.683882], [10.1085407, -64.6840896], [10.1083757, -64.6844611], [10.1082912, -64.6847226], [10.1082682, -64.6848263], [10.1082252, -64.6850203], [10.1081272, -64.68552], [10.1080516, -64.6855735]]},
    '118845996': {'tags': {'highway': 'service'}, 'closed': False, 'latlon': [[10.1022363, -64.6816836], [10.1029578, -64.6822225], [10.1032379, -64.6824317], [10.1032543, -64.682444], [10.1040755, -64.6830905], [10.1043118, -64.6832715], [10.104428, -64.6833922], [10.1045085, -64.6834955], [10.1046604, -64.6836242], [10.1050525, -64.6839353], [10.1055011, -64.6842734], [10.106188, -64.684791], [10.1065202, -64.6850159], [10.1065992, -64.6850694], [10.1068217, -64.6852201], [10.1071386, -64.6854749], [10.1071902, -64.6855365], [10.1072284, -64.6855822]]},
    '124804654': {'tags': {'highway': 'residential', 'oneway': 'yes', 'name': 'Avenida Aeropuerto'}, 'closed': False, 'latlon': [[10.1115698, -64.6820632], [10.1114041, -64.6821916], [10.111293, -64.6822633], [10.1111846, -64.6823138], [10.1111153, -64.6823445], [10.111063, -64.6823677], [10.1108602, -64.6824347], [10.1107146, -64.6824828], [10.1105543, -64.6825235], [10.1104131, -64.682566], [10.1102651, -64.6826084], [10.1100165, -64.6827112], [10.1098069, -64.6828155], [10.1096649, -64.6828921], [10.1095613, -64.6829641], [10.1093957, -64.6830827], [10.1092703, -64.6831853], [10.1091536, -64.6832844], [10.1089985, -64.6834472], [10.108779, -64.6837056], [10.1086491, -64.683882], [10.1085773, -64.6839471], [10.108509, -64.683997], [10.1084059, -64.6840745], [10.1083034, -64.6841503], [10.1082057, -64.6842123], [10.1080812, -64.684282], [10.1080048, -64.6843136], [10.1079408, -64.6843351], [10.1078617, -64.6843536], [10.1077694, -64.6843678], [10.1076893, -64.6843766], [10.1076126, -64.684382], [10.1075255, -64.684382], [10.1074523, -64.6843802], [10.1072815, -64.6843678], [10.1072033, -64.6843609], [10.1071433, -64.6843524], [10.1070841, -64.6843381], [10.1070288, -64.684323], [10.1069325, -64.6842727], [10.1068116, -64.6842095], [10.1066843, -64.6841287], [10.1063507, -64.6838874], [10.1059124, -64.6835513], [10.1049079, -64.6827695], [10.1048227, -64.6826927], [10.1047995, -64.6826776], [10.10449, -64.6824304], [10.1043483, -64.6823243], [10.1041578, -64.6821781]]},
    '129833474': {'tags': {'highway': 'tertiary', 'oneway': 'yes', 'name': 'Avenida Monseñor José Humberto Paparoni'}, 'closed': False, 'latlon': [[10.1119635, -64.6823101], [10.1120785, -64.6823755], [10.1122831, -64.6824386], [10.1141177, -64.682699], [10.1146716, -64.6827657], [10.1151972, -64.6828292], [10.1156147, -64.6828799], [10.1159527, -64.6829269], [10.1167475, -64.6830288], [10.1170354, -64.683069], [10.1170714, -64.6830738], [10.1173945, -64.6831173], [10.1180308, -64.683179], [10.1183371, -64.6832166], [10.1184173, -64.6832269], [10.119048, -64.683308], [10.1191707, -64.6833237], [10.1192093, -64.6833287], [10.1195278, -64.6833677]]},
    '129833498': {'tags': {'highway': 'tertiary', 'oneway': 'yes', 'name': 'Avenida Monseñor José Humberto Paparoni'}, 'closed': False, 'latlon': [[10.1195273, -64.6834226], [10.1192664, -64.6833912], [10.1187781, -64.6833319], [10.1183662, -64.6832809], [10.1182473, -64.6832729], [10.117033, -64.6831262], [10.1169086, -64.6831093], [10.1156653, -64.6829589], [10.1140701, -64.6827472], [10.1123016, -64.6825017], [10.1119741, -64.6824507]]},
    '412115266': {'tags': {'highway': 'residential', 'oneway': 'yes', 'name': 'Avenida Aeropuerto'}, 'closed': False, 'latlon': [[10.1096137, -64.6828381], [10.1098113, -64.6827361], [10.1099869, -64.6826489], [10.1101143, -64.6825902], [10.1102456, -64.6825387], [10.1103874, -64.6824978], [10.110538, -64.6824568], [10.1107323, -64.6824053], [10.1109498, -64.6823335], [10.111051, -64.6822914], [10.1111613, -64.682247], [10.1112594, -64.6822043], [10.1113732, -64.6821349], [10.111528, -64.6820161]]},
    '412117873': {'tags': {'highway': 'residential', 'oneway': 'yes', 'name': 'Avenida Aeropuerto'}, 'closed': False, 'latlon': [[10.108509, -64.683997], [10.1085804, -64.6838548], [10.1086907, -64.6837179], [10.108794, -64.6835773], [10.1088956, -64.6834528], [10.1089937, -64.6833461], [10.1090724, -64.6832714], [10.109181, -64.6831701], [10.1092721, -64.6830954], [10.1093543, -64.6830242], [10.1094384, -64.6829584], [10.1095202, -64.6828989], [10.1096137, -64.6828381]]},
    '412117874': {'tags': {'highway': 'service', 'oneway': 'no', 'name': 'Avenida Aeropuerto'}, 'closed': False, 'latlon': [[10.1050898, -64.6816217], [10.1050975, -64.681663], [10.1051027, -64.681691], [10.105114, -64.6817955], [10.1051087, -64.6818486], [10.1050837, -64.6819126], [10.1047541, -64.6823635]]},
    '412117875': {'tags': {'highway': 'service', 'oneway': 'yes', 'name': 'Avenida Aeropuerto'}, 'closed': False, 'latlon': [[10.1047995, -64.6826776], [10.1047763, -64.682626], [10.104758, -64.6825752], [10.1047502, -64.6825287], [10.1047423, -64.6824822], [10.1047436, -64.6824155], [10.1047541, -64.6823635]]},
    '412117877': {'tags': {'highway': 'residential'}, 'closed': False, 'latlon': [[10.1059124, -64.6835513], [10.1062065, -64.6819156]]},
    '412117879': {'tags': {'highway': 'service'}, 'closed': False, 'latlon': [[10.1075426, -64.6846126], [10.1078846, -64.6846837], [10.1082041, -64.6847534]]},
    '412117880': {'tags': {'highway': 'tertiary', 'oneway': 'yes', 'name': 'Avenida Monseñor José Humberto Paparoni'}, 'closed': False, 'latlon': [[10.1115862, -64.681966], [10.1116302, -64.682015], [10.1117312, -64.6821275], [10.1119635, -64.6823101]]},
    '412117882': {'tags': {'highway': 'tertiary', 'oneway': 'yes', 'name': 'Avenida Monseñor José Humberto Paparoni'}, 'closed': False, 'latlon': [[10.1119741, -64.6824507], [10.1118078, -64.6823313], [10.1115698, -64.6820632], [10.111528, -64.6820161]]},
    '412117884': {'tags': {'highway': 'residential'}, 'closed': False, 'latlon': [[10.1062065, -64.6819156], [10.1071935, -64.6821887], [10.1073005, -64.6822183], [10.107738, -64.6823394], [10.1083014, -64.6825019], [10.1083667, -64.6825196], [10.1090854, -64.6827256], [10.1093533, -64.68279], [10.1095065, -64.6828195], [10.1096137, -64.6828381]]},
    '674809080': {'tags': {'highway': 'tertiary_link', 'oneway': 'yes', 'name': 'Avenida Monseñor José Humberto Paparoni'}, 'closed': False, 'latlon': [[10.1119741, -64.6824507], [10.1116969, -64.6824319], [10.1112599, -64.6824118], [10.1110869, -64.6824064], [10.1108602, -64.6824347]]},
    '783176036': {'tags': {'highway': 'residential'}, 'closed': False, 'latlon': [[10.1050898, -64.6816217], [10.1051918, -64.6816433], [10.1061221, -64.6818931], [10.1062065, -64.6819156]]},
    '804082278': {'tags': {'highway': 'service'}, 'closed': False, 'latlon': [[10.1036055, -64.6816126], [10.1037025, -64.6814751], [10.1037566, -64.6814161], [10.1037877, -64.6814027], [10.1038299, -64.6814013], [10.1039116, -64.6814187], [10.1040531, -64.6814516], [10.1041652, -64.6814751], [10.1043549, -64.6815148], [10.1045719, -64.6815602], [10.104761, -64.681605], [10.1049244, -64.6816434], [10.1049945, -64.6816876], [10.1050274, -64.681746], [10.105036, -64.681803], [10.1050281, -64.6818499], [10.105001, -64.6819076], [10.104737, -64.6822663], [10.104702, -64.6822945], [10.1046822, -64.6822945], [10.1046617, -64.6822871], [10.104549, -64.6822044]]},
    '804082280': {'tags': {'highway': 'service', 'oneway': 'yes'}, 'closed': False, 'latlon': [[10.1047502, -64.6825287], [10.1049509, -64.6822321], [10.1052275, -64.6818446], [10.1052525, -64.6818204], [10.1052849, -64.6818124], [10.1053285, -64.6818218], [10.1053535, -64.6818459], [10.1053575, -64.6818781], [10.1053403, -64.6819223], [10.1048954, -64.6825728], [10.1048227, -64.6826927]]},
    '804082286': {'tags': {'highway': 'service'}, 'closed': False, 'latlon': [[10.1049079, -64.6827695], [10.105042, -64.6825594], [10.105418, -64.6820566], [10.1055516, -64.6818781]]},
    '804083505': {'tags': {'highway': 'residential', 'oneway': 'yes', 'name': 'Avenida Aeropuerto'}, 'closed': False, 'latlon': [[10.1040534, -64.6820979], [10.1038523, -64.6819393], [10.1037262, -64.6818493], [10.1036536, -64.6817974], [10.1035566, -64.6817093], [10.1035135, -64.6816513], [10.103483, -64.6815808], [10.1034858, -64.6815227], [10.1035164, -64.6814476], [10.1035725, -64.6813906], [10.1036353, -64.6813483], [10.1037097, -64.6813314], [10.1038226, -64.6813342], [10.103964, -64.6813578], [10.1040161, -64.6813671], [10.1050898, -64.6816217]]},
    '914093427': {'tags': {'highway': 'service'}, 'closed': False, 'latlon': [[10.1069325, -64.6842727], [10.1068828, -64.6843619], [10.1067729, -64.684559]]},
    '914093428': {'tags': {'highway': 'service'}, 'closed': False, 'latlon': [[10.1055011, -64.6842734], [10.1049366, -64.6850314], [10.1049199, -64.6850556]]},
    '914093429': {'tags': {'highway': 'service'}, 'closed': True, 'latlon': [[10.1049486, -64.6850846], [10.1049422, -64.685072], [10.1049324, -64.685062], [10.1049199, -64.6850556], [10.1049047, -64.6850534], [10.1048896, -64.6850566], [10.1048765, -64.6850648], [10.104867, -64.6850771], [10.1048621, -64.6850919], [10.1048624, -64.6851075], [10.1048679, -64.6851221], [10.104878, -64.6851339], [10.1048914, -64.6851415], [10.1049066, -64.6851441], [10.1049203, -64.6851418], [10.1049327, -64.6851352], [10.1049425, -64.6851252], [10.1049487, -64.6851125], [10.1049508, -64.6850985], [10.1049486, -64.6850846]]},
    '914093430': {'tags': {'highway': 'service'}, 'closed': False, 'latlon': [[10.104867, -64.6850771], [10.1047688, -64.6849711], [10.1047673, -64.6849457], [10.1048583, -64.6848371]]},
    '914093431': {'tags': {'highway': 'service'}, 'closed': False, 'latlon': [[10.1065992, -64.6850694], [10.106631, -64.6851828], [10.1066431, -64.6852907], [10.106627, -64.6854182], [10.1065733, -64.6855217], [10.1064914, -64.6856172], [10.1064217, -64.6857035], [10.1063822, -64.6858206], [10.1063853, -64.6859685], [10.106452, -64.6861318], [10.1064884, -64.6862766]]},
    '957117914': {'tags': {'highway': 'service'}, 'closed': False, 'latlon': [[10.1067729, -64.684559], [10.1065202, -64.6850159]]},
    '965211705': {'tags': {'highway': 'tertiary', 'oneway': 'yes', 'name': 'Avenida Aeropuerto'}, 'closed': False, 'latlon': [[10.1157264, -64.6775011], [10.1156167, -64.6775993], [10.1154996, -64.6777343], [10.1146441, -64.6786791], [10.1143329, -64.6790227], [10.1143048, -64.679054], [10.1141193, -64.6792638], [10.1135702, -64.6798847], [10.1130583, -64.6804635], [10.1118274, -64.6818386], [10.1116915, -64.681966], [10.1116302, -64.682015], [10.1115698, -64.6820632]]},
    '965211706': {'tags': {'highway': 'tertiary', 'oneway': 'yes', 'name': 'Avenida Aeropuerto'}, 'closed': False, 'latlon': [[10.111528, -64.6820161], [10.1115862, -64.681966], [10.1116481, -64.6819126], [10.1117689, -64.6817846], [10.1124763, -64.6809789], [10.1130152, -64.6803887], [10.1135123, -64.6798309], [10.1142552, -64.6789993], [10.1145412, -64.6786727], [10.1154056, -64.677717], [10.1155528, -64.6775518], [10.1156721, -64.6774259]]},
    '975813488': {'tags': {'highway': 'service', 'oneway': 'yes'}, 'closed': False, 'latlon': [[10.1083014, -64.6825019], [10.1082938, -64.6821222], [10.1082921, -64.6820336], [10.1082958, -64.6816675], [10.1082999, -64.6812571], [10.1082979, -64.6809057], [10.1083033, -64.6805852], [10.1083092, -64.6802311], [10.1083117, -64.680081], [10.1083088, -64.6799791], [10.1083091, -64.679912], [10.1083102, -64.6796398], [10.1083111, -64.6794037], [10.1083121, -64.6791623], [10.1083129, -64.6789518]]},
    '987753942': {'tags': {'highway': 'service', 'oneway': 'yes'}, 'closed': False, 'latlon': [[10.1061988, -64.681583], [10.1062857, -64.6815938], [10.1062791, -64.6816423], [10.1062065, -64.6819156]]},
    '987753943': {'tags': {'highway': 'service', 'oneway': 'yes'}, 'closed': False, 'latlon': [[10.1061221, -64.6818931], [10.106188, -64.6817279], [10.1061985, -64.6816233]]},
    '987753944': {'tags': {'highway': 'service', 'oneway': 'yes'}, 'closed': False, 'latlon': [[10.108394, -64.6789545], [10.1083925, -64.6791571], [10.1083906, -64.6794025], [10.1083888, -64.6796359], [10.1083867, -64.679912], [10.1083861, -64.6799804], [10.1083843, -64.6802246], [10.1083815, -64.6805827], [10.108379, -64.6809113], [10.1083764, -64.6812492], [10.1083732, -64.6816702], [10.1083703, -64.6820511], [10.1083697, -64.6821302], [10.1083667, -64.6825196]]},
    '987753945': {'tags': {'highway': 'service', 'oneway': 'yes'}, 'closed': False, 'latlon': [[10.1073737, -64.679882], [10.1073733, -64.6799631], [10.1073695, -64.6801657], [10.1073623, -64.6805519], [10.1073555, -64.6809154], [10.1073481, -64.681315], [10.1073386, -64.6818239], [10.1073378, -64.6818955], [10.1073005, -64.6822183]]},
    '987753946': {'tags': {'highway': 'service', 'oneway': 'yes'}, 'closed': False, 'latlon': [[10.1071935, -64.6821887], [10.1072358, -64.6818687], [10.10724, -64.6818024], [10.1072425, -64.6813148], [10.1072446, -64.6809192], [10.1072465, -64.6805491], [10.1072485, -64.6801682], [10.1072496, -64.679961], [10.1072547, -64.6798782]]},
    '987753947': {'tags': {'highway': 'service', 'oneway': 'yes'}, 'closed': False, 'latlon': [[10.1083697, -64.6821302], [10.1082938, -64.6821222], [10.1077898, -64.6820027], [10.1073378, -64.6818955], [10.1072358, -64.6818687], [10.1062791, -64.6816423], [10.1061985, -64.6816233], [10.1061988, -64.681583], [10.1062001, -64.6813805], [10.1062011, -64.6812223], [10.1062032, -64.6809085], [10.1062056, -64.680545], [10.1062079, -64.680191], [10.1062091, -64.6800086], [10.1062276, -64.6799094], [10.1063121, -64.6798665], [10.106386, -64.6798503], [10.1066288, -64.6798581], [10.106852, -64.6798653], [10.1070632, -64.6798721], [10.1072547, -64.6798782], [10.1073737, -64.679882], [10.1076945, -64.6798923], [10.1083091, -64.679912], [10.1083867, -64.679912]]},
    '987753948': {'tags': {'highway': 'service', 'oneway': 'yes'}, 'closed': False, 'latlon': [[10.1083861, -64.6799804], [10.1083088, -64.6799791], [10.1076929, -64.6799686], [10.1073733, -64.6799631], [10.1072496, -64.679961], [10.1070618, -64.6799541], [10.1068507, -64.6799464], [10.1066182, -64.6799379], [10.106423, -64.6799308], [10.1063491, -64.6799442], [10.1063121, -64.6799871], [10.1063088, -64.6801898], [10.106303, -64.6805412], [10.1062969, -64.68091], [10.1062918, -64.6812198], [10.1062892, -64.681382], [10.1062857, -64.6815938], [10.10724, -64.6818024], [10.1073386, -64.6818239], [10.1078079, -64.6819271], [10.1082921, -64.6820336], [10.1083703, -64.6820511]]},
}

# Definición de corredores SEG-09C asignados al Bloque 3
# (way_id, width_m, add_curb_left, add_curb_right, add_sw_left, add_sw_right, note)
CORRIDOR_SPECS: dict[str, dict[str, Any]] = {
    "CORR_06": {
        "mesh_name": "B3_SEG09C_CORR06_Loop_Terminal_Asfalto",
        "curb_name": "B3_SEG09C_CORR06_Loop_Terminal_Brocales",
        "sw_name": "B3_SEG09C_CORR06_Loop_Terminal_Aceras",
        "ways": [
            (804083505, 7.8, True, True, False, True, "Loop exterior Terminal SVBC"),
            (118845973, 6.2, True, True, False, False, "Acceso sur Terminal SVBC"),
            (412117874, 6.8, True, True, False, False, "Enlace norte loop Terminal"),
            (412117875, 6.8, True, True, False, False, "Acceso oeste loop Terminal"),
            (804082278, 6.0, False, True, False, False, "Circulación interna estacionamiento"),
            (804082280, 6.0, True, False, False, False, "Retorno norte estacionamiento"),
            (804082286, 6.0, False, False, False, False, "Conector NE estacionamiento"),
        ],
    },
    "CORR_07": {
        "mesh_name": "B3_SEG09C_CORR07_Rama_Este_EW_Asfalto",
        "curb_name": "B3_SEG09C_CORR07_Rama_Este_EW_Brocales",
        "sw_name": "",
        "ways": [
            (783176036, 7.8, True, True, False, False, "Rama Este N-S"),
            (412117877, 7.8, True, True, False, False, "Enlace E-W"),
        ],
    },
    "CORR_08": {
        "mesh_name": "B3_SEG09C_CORR08_Via_SW_SENIAT_Asfalto",
        "curb_name": "B3_SEG09C_CORR08_Via_SW_SENIAT_Brocales",
        "sw_name": "",
        "ways": [
            (118845996, 6.2, True, True, False, False, "Vía SW detrás de SENIAT / Hangares 2"),
            (914093431, 5.2, True, True, False, False, "Rama oeste ARFF / Pabellón Naranja"),
            (957117914, 5.8, True, True, False, False, "Conector ARFF-SENIAT"),
            (914093427, 5.8, True, True, False, False, "Acceso SENIAT NE"),
            (914093429, 4.6, False, False, False, False, "Mini-glorieta SW"),
            (914093428, 5.0, True, True, False, False, "Borde sur HANAGARES_2"),
            (914093430, 5.0, True, True, False, False, "Salida sur mini-glorieta"),
        ],
    },
    "CORR_09": {
        "mesh_name": "B3_SEG09C_CORR09_Galpones_Este_Asfalto",
        "curb_name": "B3_SEG09C_CORR09_Galpones_Este_Brocales",
        "sw_name": "B3_SEG09C_CORR09_Galpones_Este_Aceras",
        "ways": [
            (987753944, 6.4, True, False, True, False, "Extensión bulevar norte (solo X>=624.8)"),
            (975813488, 6.4, False, True, False, True, "Extensión bulevar sur (solo X>=624.8)"),
            (987753947, 6.0, True, True, False, False, "Anillo perimetral galpones exterior"),
            (987753948, 5.4, True, True, False, False, "Anillo perimetral galpones interior"),
            (987753945, 6.0, True, False, False, False, "Calle central galpones norte"),
            (987753946, 6.0, False, True, False, False, "Calle central galpones sur"),
            (987753942, 5.8, False, False, False, False, "Conector SO galpones"),
            (987753943, 5.8, False, False, False, False, "Conector SE galpones"),
        ],
    },
}

# Asignación semántica definitiva para V01..V14 (frente real = -Y)
# (vid, osm_way_id, pref_dir_sign_or_None, lat_r_m, override_arc_s_m)
# pref_dir_sign: +1 = seguir sentido digitalización OSM (obligatorio en oneway=yes),
#                -1 = contrario (solo vías bidireccionales oneway!=yes),
#                None = conservar sentido más cercano al rumbo actual del vehículo.
VEHICLE_ASSIGNMENTS: dict[str, tuple[int, int | None, float, float | None]] = {
    "V01": (412117873, +1, 1.65, None),
    "V02": (412115266, +1, 1.65, None),
    "V03": (124804654, +1, 1.65, None),
    "V04": (674809080, +1, 1.75, None),
    "V05": (129833498, +1, 1.75, None),
    "V06": (129833498, +1, 1.75, None),
    "V07": (129833474, +1, 1.75, None),   # FP-05: mantiene rumbo Norte
    "V08": (129833474, +1, 1.75, None),   # FP-05: mantiene rumbo Norte y carril der.
    "V09": (965211705, +1, 1.75, None),
    "V10": (965211705, +1, 1.75, None),
    # Desempate V11: calzada_se_troncal (965211706, NE, oneway=yes), s=42.0 m desde (394.0, 398.4)
    "V11": (965211706, +1, 1.75, 42.0),
    "V12": (965211706, +1, 1.75, None),
    "V13": (412117884, None, 1.85, None), # Bidireccional: conserva rumbo Sur (latR der = oeste)
    "V14": (412117884, None, 1.85, None), # Bidireccional: conserva rumbo Norte (latR der = este)
}


# ---------------------------------------------------------------------------
# Utilidades geodésicas WGS84 ENU exactas
# ---------------------------------------------------------------------------
def _ll_to_ecef(lat_deg: float, lon_deg: float, h_m: float = 0.0) -> tuple[float, float, float]:
    lr = math.radians(lat_deg)
    lo = math.radians(lon_deg)
    sl, cl = math.sin(lr), math.cos(lr)
    n_val = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sl * sl)
    return (
        (n_val + h_m) * cl * math.cos(lo),
        (n_val + h_m) * cl * math.sin(lo),
        (n_val * (1.0 - WGS84_E2) + h_m) * sl,
    )


_OX, _OY, _OZ = _ll_to_ecef(ORIGIN_LAT, ORIGIN_LON, 0.0)
_SL0 = math.sin(math.radians(ORIGIN_LAT))
_CL0 = math.cos(math.radians(ORIGIN_LAT))
_SO0 = math.sin(math.radians(ORIGIN_LON))
_CO0 = math.cos(math.radians(ORIGIN_LON))


def latlon_to_enu_wgs84(lat_deg: float, lon_deg: float) -> tuple[float, float]:
    x, y, z = _ll_to_ecef(lat_deg, lon_deg, 0.0)
    dx, dy, dz = x - _OX, y - _OY, z - _OZ
    east = -_SO0 * dx + _CO0 * dy
    north = -_SL0 * _CO0 * dx - _SL0 * _SO0 * dy + _CL0 * dz
    return east, north


def load_osm_ways_enu(osm_json_path: str | None) -> dict[int, dict[str, Any]]:
    raw: dict[str, dict[str, Any]] = {}
    if osm_json_path:
        p = Path(osm_json_path)
        data = json.loads(p.read_text(encoding="utf-8"))
        for w in data.get("ways", []):
            raw[str(w["id"])] = {
                "tags": w.get("tags", {}),
                "closed": bool(w.get("closed", False)),
                "latlon": w["latlon"],
            }
    else:
        raw = EMBEDDED_OSM_WAYS_LATLON

    ways: dict[int, dict[str, Any]] = {}
    for k, w in raw.items():
        pts = [latlon_to_enu_wgs84(float(ll[0]), float(ll[1])) for ll in w["latlon"]]
        if len(pts) >= 2:
            ways[int(k)] = {
                "id": int(k),
                "tags": dict(w.get("tags", {})),
                "closed": bool(w.get("closed", False)),
                "pts": pts,
            }
    return ways


# ---------------------------------------------------------------------------
# Geometría 2D pura (sin shapely)
# ---------------------------------------------------------------------------
def resample_polyline(pts: list[tuple[float, float]], step_m: float = 2.5) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = [pts[0]]
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        d = math.hypot(bx - ax, by - ay)
        if d < 1e-6:
            continue
        n = max(1, int(math.ceil(d / step_m)))
        for k in range(1, n + 1):
            t = k / n
            out.append((ax + (bx - ax) * t, ay + (by - ay) * t))
    return out


def point_in_poly_2d(px: float, py: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) if abs(yj - yi) > 1e-12 else 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def seg_dist_2d(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def project_onto_polyline(px: float, py: float, pts: list[tuple[float, float]]) -> tuple[float, float, float, float, float, float, float]:
    """Retorna (dist, qx, qy, tx, ty, latR, arc_s)."""
    best = (1e12, pts[0][0], pts[0][1], 1.0, 0.0, 0.0, 0.0)
    cum = 0.0
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        dx, dy = bx - ax, by - ay
        seg_len = math.hypot(dx, dy)
        if seg_len < 1e-9:
            continue
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (seg_len * seg_len)))
        qx, qy = ax + t * dx, ay + t * dy
        d = math.hypot(px - qx, py - qy)
        if d < best[0]:
            tx, ty = dx / seg_len, dy / seg_len
            # Vector unitario derecho respecto a (tx, ty) es (+ty, -tx)
            lat_r = (px - qx) * ty + (py - qy) * (-tx)
            best = (d, qx, qy, tx, ty, lat_r, cum + t * seg_len)
        cum += seg_len
    return best


def sample_polyline_at_s(pts: list[tuple[float, float]], s_m: float) -> tuple[float, float, float, float]:
    cum = 0.0
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        dx, dy = bx - ax, by - ay
        seg_len = math.hypot(dx, dy)
        if seg_len < 1e-9:
            continue
        if cum + seg_len >= s_m or i == len(pts) - 2:
            t = max(0.0, min(1.0, (s_m - cum) / seg_len))
            return ax + t * dx, ay + t * dy, dx / seg_len, dy / seg_len
        cum += seg_len
    dx, dy = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
    ln = max(1e-9, math.hypot(dx, dy))
    return pts[-1][0], pts[-1][1], dx / ln, dy / ln


def _poly_bbox(poly: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), max(xs), min(ys), max(ys)


class SpatialPolyIndex2D:
    """Grilla espacial 2D liviana para consultas de solape rápido entre quads/triángulos."""

    def __init__(self, cell_size: float = 8.0) -> None:
        self.cell = cell_size
        self.polys: list[tuple[tuple[float, float, float, float], list[tuple[float, float]], int]] = []
        self.grid: dict[tuple[int, int], list[int]] = {}

    def add(self, poly: list[tuple[float, float]], tag: int = 0) -> None:
        bb = _poly_bbox(poly)
        idx = len(self.polys)
        self.polys.append((bb, poly, tag))
        x0 = int(math.floor(bb[0] / self.cell))
        x1 = int(math.floor(bb[1] / self.cell))
        y0 = int(math.floor(bb[2] / self.cell))
        y1 = int(math.floor(bb[3] / self.cell))
        for cx in range(x0, x1 + 1):
            for cy in range(y0, y1 + 1):
                self.grid.setdefault((cx, cy), []).append(idx)

    def contains(self, px: float, py: float, ignore_tag: int | None = None, margin: float = 0.0) -> bool:
        x0 = int(math.floor((px - margin) / self.cell))
        x1 = int(math.floor((px + margin) / self.cell))
        y0 = int(math.floor((py - margin) / self.cell))
        y1 = int(math.floor((py + margin) / self.cell))
        seen: set[int] = set()
        for cx in range(x0, x1 + 1):
            for cy in range(y0, y1 + 1):
                for idx in self.grid.get((cx, cy), ()):
                    if idx in seen:
                        continue
                    seen.add(idx)
                    bb, poly, tag = self.polys[idx]
                    if ignore_tag is not None and tag == ignore_tag:
                        continue
                    if px + margin < bb[0] or px - margin > bb[1] or py + margin < bb[2] or py - margin > bb[3]:
                        continue
                    if point_in_poly_2d(px, py, poly):
                        return True
                    if margin > 0.0:
                        n = len(poly)
                        for i in range(n):
                            a = poly[i]
                            b = poly[(i + 1) % n]
                            if seg_dist_2d(px, py, a[0], a[1], b[0], b[1]) <= margin:
                                return True
        return False

    def query_bbox(self, bb: tuple[float, float, float, float], ignore_tag: int | None = None) -> list[list[tuple[float, float]]]:
        x0 = int(math.floor(bb[0] / self.cell))
        x1 = int(math.floor(bb[1] / self.cell))
        y0 = int(math.floor(bb[2] / self.cell))
        y1 = int(math.floor(bb[3] / self.cell))
        seen: set[int] = set()
        out: list[list[tuple[float, float]]] = []
        for cx in range(x0, x1 + 1):
            for cy in range(y0, y1 + 1):
                for idx in self.grid.get((cx, cy), ()):
                    if idx in seen:
                        continue
                    seen.add(idx)
                    pbb, poly, tag = self.polys[idx]
                    if ignore_tag is not None and tag == ignore_tag:
                        continue
                    if pbb[1] <= bb[0] or bb[1] <= pbb[0] or pbb[3] <= bb[2] or bb[3] <= pbb[2]:
                        continue
                    out.append(poly)
        return out


def _poly_area2(poly: list[tuple[float, float]]) -> float:
    n = len(poly)
    if n < 3:
        return 0.0
    return sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1] for i in range(n))


def _clean_poly_2d(poly: list[tuple[float, float]], eps: float = 1e-3) -> list[tuple[float, float]]:
    if len(poly) < 3:
        return []
    out: list[tuple[float, float]] = []
    for p in poly:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > eps:
            out.append(p)
    if len(out) >= 2 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= eps:
        out.pop()
    if len(out) < 3:
        return []
    res: list[tuple[float, float]] = []
    n = len(out)
    for i in range(n):
        a = out[(i - 1) % n]
        b = out[i]
        c = out[(i + 1) % n]
        l1 = math.hypot(b[0] - a[0], b[1] - a[1])
        l2 = math.hypot(c[0] - b[0], c[1] - b[1])
        cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if l1 > eps and l2 > eps and abs(cr) > 1e-5 * l1 * l2:
            res.append(b)
    return res if len(res) >= 3 else []


def _clip_convex_halfplane(
    poly: list[tuple[float, float]],
    ax: float,
    ay: float,
    bx: float,
    by: float,
    keep_left: bool = True,
) -> list[tuple[float, float]]:
    if len(poly) < 3:
        return []
    dx, dy = bx - ax, by - ay
    sign = 1.0 if keep_left else -1.0

    def side(p: tuple[float, float]) -> float:
        return sign * (dx * (p[1] - ay) - dy * (p[0] - ax))

    out: list[tuple[float, float]] = []
    n = len(poly)
    for i in range(n):
        cur = poly[i]
        nxt = poly[(i + 1) % n]
        sc = side(cur)
        sn = side(nxt)
        if sc >= -1e-9:
            out.append(cur)
        if (sc > 1e-9 and sn < -1e-9) or (sc < -1e-9 and sn > 1e-9):
            t = sc / (sc - sn)
            out.append((cur[0] + t * (nxt[0] - cur[0]), cur[1] + t * (nxt[1] - cur[1])))
    return _clean_poly_2d(out)


def _subtract_convex_poly(
    subject: list[tuple[float, float]],
    cutter: list[tuple[float, float]],
    min_area: float = 0.02,
) -> list[list[tuple[float, float]]]:
    """Partición exacta Q \\ P de polígonos convexos CCW en piezas convexas CCW disjuntas."""
    sbb = _poly_bbox(subject)
    cbb = _poly_bbox(cutter)
    if sbb[1] <= cbb[0] + 1e-6 or cbb[1] <= sbb[0] + 1e-6 or sbb[3] <= cbb[2] + 1e-6 or cbb[3] <= sbb[2] + 1e-6:
        return [subject]
    rem = subject
    pieces: list[list[tuple[float, float]]] = []
    m = len(cutter)
    for k in range(m):
        ax, ay = cutter[k]
        bx, by = cutter[(k + 1) % m]
        outside = _clip_convex_halfplane(rem, ax, ay, bx, by, keep_left=False)
        if outside and _poly_area2(outside) * 0.5 >= min_area:
            pieces.append(outside)
        rem = _clip_convex_halfplane(rem, ax, ay, bx, by, keep_left=True)
        if not rem or _poly_area2(rem) * 0.5 < 1e-4:
            # Sin solape real: devolver el polígono original sin fragmentar
            return [subject]
    return pieces


def _subtract_many_convex(
    poly: list[tuple[float, float]],
    cutters: list[list[tuple[float, float]]],
    min_area: float = 0.02,
) -> list[list[tuple[float, float]]]:
    pieces = [poly]
    for c in cutters:
        if not pieces:
            break
        cbb = _poly_bbox(c)
        nxt: list[list[tuple[float, float]]] = []
        for p in pieces:
            pbb = _poly_bbox(p)
            if pbb[1] <= cbb[0] + 1e-6 or cbb[1] <= pbb[0] + 1e-6 or pbb[3] <= cbb[2] + 1e-6 or cbb[3] <= pbb[2] + 1e-6:
                nxt.append(p)
            else:
                nxt.extend(_subtract_convex_poly(p, c, min_area=min_area))
        pieces = nxt
    return pieces


# ---------------------------------------------------------------------------
# Helpers Blender: materiales PBR, normales +Z y BVHTree en mundo
# ---------------------------------------------------------------------------
def _enforce_slab_normals_up_z(bm: bmesh.types.BMesh, z_mid: float) -> None:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    for f in bm.faces:
        c = f.calc_center_median()
        if c.z > z_mid and f.normal.z < -0.25:
            f.normal_flip()
        elif c.z < z_mid and f.normal.z > 0.25:
            f.normal_flip()
    bm.normal_update()


def _verify_material_colorspace(mat: bpy.types.Material | None) -> None:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return
    for n in mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image is not None:
            nl = n.image.name.lower()
            if any(k in nl for k in ("rough", "norm", "nor_", "ao", "metal", "disp", "height", "bump")):
                try:
                    n.image.colorspace_settings.name = "Non-Color"
                except Exception:
                    pass
            elif any(k in nl for k in ("diff", "color", "albedo", "basecolor", "bc")):
                try:
                    n.image.colorspace_settings.name = "sRGB"
                except Exception:
                    pass


def _make_procedural_pbr_mat(
    name: str,
    color_a: tuple[float, float, float],
    color_b: tuple[float, float, float],
    roughness: float,
    noise_scale: float,
    bump_strength: float,
    bump_dist: float = 0.015,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (560, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (240, 0)
    bsdf.inputs["Roughness"].default_value = roughness
    sp = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if sp is not None:
        sp.default_value = 0.35

    texc = nt.nodes.new("ShaderNodeTexCoord")
    texc.location = (-680, 0)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-440, 80)
    noise.inputs["Scale"].default_value = noise_scale
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.62

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.location = (-120, 120)
    mix.inputs[6].default_value = (*color_a, 1.0)
    mix.inputs[7].default_value = (*color_b, 1.0)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-60, -140)
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = bump_dist

    nt.links.new(texc.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], mix.inputs[0])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _get_or_create_materials() -> dict[str, bpy.types.Material]:
    mat_asphalt = bpy.data.materials.get("M3_Asfalto_Vial_PBR")
    if mat_asphalt is None:
        mat_asphalt = _make_procedural_pbr_mat(
            "B3_Asfalto_Vial_PBR",
            (0.055, 0.058, 0.062),
            (0.095, 0.098, 0.104),
            roughness=0.84,
            noise_scale=2.2,
            bump_strength=0.18,
            bump_dist=0.008,
        )
    else:
        _verify_material_colorspace(mat_asphalt)

    mat_curb = bpy.data.materials.get("concrete_road_barrier") or bpy.data.materials.get("Amarillo_Brocal_Vial")
    if mat_curb is None:
        mat_curb = _make_procedural_pbr_mat(
            "B3_Brocal_Concreto_PBR",
            (0.45, 0.44, 0.40),
            (0.58, 0.56, 0.51),
            roughness=0.82,
            noise_scale=1.8,
            bump_strength=0.12,
        )
    else:
        _verify_material_colorspace(mat_curb)

    mat_sw = bpy.data.materials.get("Ext_Acera_Concreto_Losas")
    if mat_sw is None:
        mat_sw = _make_procedural_pbr_mat(
            "B3_Acera_Concreto_PBR",
            (0.48, 0.46, 0.42),
            (0.60, 0.57, 0.52),
            roughness=0.85,
            noise_scale=1.4,
            bump_strength=0.10,
        )
    else:
        _verify_material_colorspace(mat_sw)

    # Tono calibrado al borde norte/este de google_z18_macro.png (sRGB ~(137,118,104) -> lineal ~(0.25,0.18,0.14))
    mat_ext = _make_procedural_pbr_mat(
        "B3_Terreno_Extension_PBR",
        (0.18, 0.16, 0.11),
        (0.27, 0.21, 0.14),
        roughness=0.94,
        noise_scale=0.045,
        bump_strength=0.08,
        bump_dist=0.04,
    )
    return {
        "asphalt": mat_asphalt,
        "curb": mat_curb,
        "sidewalk": mat_sw,
        "ext_terrain": mat_ext,
    }


def _is_building_or_airside_collider(name: str) -> str | None:
    nl = name.lower()
    if name.startswith("B3_"):
        return None
    if name in ("SVBC_Terminal", "HANAGARES_2", "M4_Edif_Tech_Pabellon_Naranja", "aduanaseniat"):
        return "building"
    if any(name.startswith(p) for p in ("M4_Edif_ARFF_", "SVBC_Anexo_", "M4_SENIAT_", "INTB_Aero_Sur_", "INTB_SENIAT_ARFF_")):
        if "losa" in nl or "rampa" in nl or "acceso" in nl or "plataforma" in nl:
            return None
        if "curb" in nl:
            return "building"
        return "building"
    if name in ("INT_FINAL_Apron_Central_IUAC", "SVBC_Calles_de_Rodaje", "SVBC_Lineas_Rodaje", "M4_H1_Apron_Markings"):
        return "airside"
    return None


def _is_existing_public_road(name: str) -> bool:
    if name.startswith("B3_"):
        return False
    nl = name.lower()
    if any(k in nl for k in ("brocal", "acera", "cebra", "linea", "lineas", "flecha", "arrow", "isla", "curb", "dash", "giveway", "sign", "pare", "verde", "verge")):
        return False
    if name == "INTB_Aero_Bulevar_Piso":
        return True
    if name.startswith(("M3_Av_Aeropuerto_", "M3_Av_Ramal_", "INTB_Av_")):
        return True
    if name in ("Via_Asfalto_Noroeste_Hangares", "Via_Acceso_Concreto_Porton_Hangares", "Explanada_Frontal_Este", "Explanada_Guardia_Oeste"):
        return True
    return False


def _is_relocatable_prop(obj: bpy.types.Object) -> float | None:
    """Si es vegetación/GSE/camión reubicable, retorna radio de despeje (m)."""
    nm = obj.name
    if nm.startswith("B3_"):
        return None
    if nm.startswith(("M4_Veg_", "Estac_Arbol_Perimetral_")):
        if "grass" in nm.lower() or "fern" in nm.lower() or "stone" in nm.lower():
            return 0.70
        return 1.25
    if nm.startswith("M4_GSE_"):
        if "cone" in nm.lower():
            return 0.65
        return 2.20
    if nm.startswith("INTB_Inv4am_Truck_"):
        return 2.60
    return None


def _build_world_bvh(objs: list[bpy.types.Object], z_max_filter: float | None = None, z_min_filter: float | None = None) -> tuple[BVHTree | None, int]:
    verts: list[tuple[float, float, float]] = []
    polys: list[tuple[int, ...]] = []
    v_off = 0
    for obj in objs:
        if obj.type != "MESH" or obj.data is None or obj.hide_render:
            continue
        me = obj.data
        mw = obj.matrix_world
        obj_v = [mw @ v.co for v in me.vertices]
        keep_polys = []
        for p in me.polygons:
            if len(p.vertices) < 3:
                continue
            pzs = [obj_v[vi].z for vi in p.vertices]
            if z_max_filter is not None and min(pzs) > z_max_filter:
                continue
            if z_min_filter is not None and max(pzs) < z_min_filter:
                continue
            # En SVBC_Terminal los polígonos planos Z<=0.02 son aceras/pavimento/base bajo el nivel vial,
            # excepto muros/columnas que suben por encima de +0.35 m.
            if obj.name in ("SVBC_Terminal", "HANAGARES_2") and max(pzs) < 0.35:
                continue
            if obj.name == "INTB_Aero_Sur_Zocalo" and max(pzs) < 0.05:
                continue
            keep_polys.append(p.vertices)
        if not keep_polys:
            continue
        # Remap only used vertices for compact BVH
        remap: dict[int, int] = {}
        for pvs in keep_polys:
            new_p = []
            for vi in pvs:
                ni = remap.get(vi)
                if ni is None:
                    ni = v_off
                    v_off += 1
                    remap[vi] = ni
                    co = obj_v[vi]
                    verts.append((co.x, co.y, co.z))
                new_p.append(ni)
            polys.append(tuple(new_p))
    if not polys:
        return None, 0
    return BVHTree.FromPolygons(verts, polys, all_triangles=False), len(polys)


def _add_prism_quad(bm: bmesh.types.BMesh, q_xy: list[tuple[float, float]], z_bot: float, z_top: float) -> None:
    n = len(q_xy)
    if n < 3:
        return
    vb = [bm.verts.new((x, y, z_bot)) for x, y in q_xy]
    vt = [bm.verts.new((x, y, z_top)) for x, y in q_xy]
    try:
        bm.faces.new(vt)  # top (+Z if CCW)
        bm.faces.new(list(reversed(vb)))  # bottom (-Z)
        for i in range(n):
            ni = (i + 1) % n
            bm.faces.new((vb[i], vb[ni], vt[ni], vt[i]))
    except ValueError:
        pass


def _finalize_slab_object(
    name: str,
    bm: bmesh.types.BMesh,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    z_bot: float,
    z_top: float,
    uv_scale: float = 6.0,
) -> bpy.types.Object | None:
    if len(bm.faces) == 0:
        bm.free()
        return None
    _enforce_slab_normals_up_z(bm, 0.5 * (z_bot + z_top))
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        for lp in f.loops:
            co = lp.vert.co
            if abs(f.normal.z) > 0.5:
                lp[uv_layer].uv = (co.x / uv_scale, co.y / uv_scale)
            else:
                lp[uv_layer].uv = ((co.x + co.y) / uv_scale, co.z / max(0.5, z_top - z_bot))
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    me.update()
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def _quad_bvh_clear(q_xy: list[tuple[float, float]], z_bot: float, z_top: float, bvh: BVHTree | None, margin: float = 0.0) -> bool:
    if bvh is None:
        return True
    n = len(q_xy)
    if n < 3:
        return True
    # Check centroid + corners + mid-edges via find_nearest if margin > 0, plus overlap
    pts_3d = [(x, y, z_bot) for x, y in q_xy] + [(x, y, z_top) for x, y in q_xy]
    faces = [
        tuple(range(n, 2 * n)),
        tuple(range(n - 1, -1, -1)),
    ] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    qbvh = BVHTree.FromPolygons(pts_3d, faces, all_triangles=False)
    if bvh.overlap(qbvh):
        return False
    if margin > 0.0:
        cx = sum(x for x, _ in q_xy) / n
        cy = sum(y for _, y in q_xy) / n
        test_pts = list(q_xy) + [(cx, cy)]
        for i in range(n):
            ni = (i + 1) % n
            test_pts.append(((q_xy[i][0] + q_xy[ni][0]) * 0.5, (q_xy[i][1] + q_xy[ni][1]) * 0.5))
        for tx, ty in test_pts:
            loc, _nrm, _idx, dist = bvh.find_nearest((tx, ty, z_top), margin)
            if loc is not None and dist is not None and dist < margin:
                return False
    return True


def _quad_ensure_ccw(q_xy: list[tuple[float, float]]) -> list[tuple[float, float]]:
    n = len(q_xy)
    area2 = 0.0
    for i in range(n):
        ni = (i + 1) % n
        area2 += q_xy[i][0] * q_xy[ni][1] - q_xy[ni][0] * q_xy[i][1]
    return q_xy if area2 >= 0.0 else list(reversed(q_xy))


# ---------------------------------------------------------------------------
# Recorte específico CORR_09 para no invadir INTB_Aero_Bulevar_Piso
# ---------------------------------------------------------------------------
def _clip_way_pts_for_corr09(wid: int, pts: list[tuple[float, float]]) -> list[list[tuple[float, float]]]:
    """Recorta segmentos de CORR_09 (remuestreados primero) fuera de INTB_Aero_Bulevar_Piso (Bloque 2)."""
    bx0, bx1, by0, by1 = INTB_BULEVAR_EXCLUSION
    dense = resample_polyline(pts, step_m=2.0)

    def in_bulevar(x: float, y: float) -> bool:
        return bx0 <= x <= bx1 and by0 <= y <= by1

    if wid in (987753944, 975813488):
        # Solo extensión al ESTE de X = 624.8 m, con interpolación exacta en X = 624.8
        ordered = sorted(dense, key=lambda p: p[0])
        out: list[tuple[float, float]] = []
        for i in range(len(ordered) - 1):
            ax, ay = ordered[i]
            bx, by = ordered[i + 1]
            if bx < 624.8:
                continue
            if ax < 624.8 <= bx:
                t = (624.8 - ax) / max(1e-9, bx - ax)
                out.append((624.8, ay + t * (by - ay)))
            if bx >= 624.8:
                out.append((bx, by))
        return [out] if len(out) >= 2 else []

    if wid in (987753947, 987753948):
        chunks: list[list[tuple[float, float]]] = []
        cur: list[tuple[float, float]] = []
        for x, y in dense:
            if in_bulevar(x, y):
                if len(cur) >= 2:
                    chunks.append(cur)
                cur = []
                continue
            cur.append((x, y))
        if len(cur) >= 2:
            chunks.append(cur)
        return chunks

    return [dense]


def _get_road_way_samples(
    wid: int,
    raw_pts: list[tuple[float, float]],
    width_m: float,
    bldg_bvh: BVHTree | None,
    airside_bvh: BVHTree | None,
) -> list[tuple[float, float, float, float, float, float]]:
    """
    Devuelve lista de muestras (x, y, nx, ny, hw_left, hw_right) ya desplazadas
    suavemente (<= MAX_LAT_SHIFT_M) para esquivar edificios y airside con margen.
    """
    pts = resample_polyline(raw_pts, step_m=2.5)
    n = len(pts)
    if n < 2:
        return []
    out = []
    hw0 = width_m * 0.5
    for i, (px, py) in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - px, pts[1][1] - py
        elif i == n - 1:
            dx, dy = px - pts[i - 1][0], py - pts[i - 1][1]
        else:
            dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        ln = max(1e-9, math.hypot(dx, dy))
        tx, ty = dx / ln, dy / ln
        # normal izquierda = (-ty, tx)
        nx, ny = -ty, tx
        hw_l, hw_r = hw0, hw0
        shift = 0.0

        # Probar pequeños desplazamientos laterales si hay colisión con edificio o airside
        def _side_clearance(cx: float, cy: float, sign: float, hw: float) -> float:
            # Dist mínima en borde y puntos intermedios
            d_min = 999.0
            for frac in (0.5, 1.0):
                sx = cx + nx * sign * hw * frac
                sy = cy + ny * sign * hw * frac
                for bvh in (bldg_bvh, airside_bvh):
                    if bvh is None:
                        continue
                    loc, _n, _fi, dist = bvh.find_nearest((sx, sy, Z_ROAD_TOP), hw + 1.5)
                    if loc is not None and dist is not None:
                        d_min = min(d_min, dist)
            return d_min

        dl = _side_clearance(px, py, +1.0, hw_l)
        dr = _side_clearance(px, py, -1.0, hw_r)
        if dl < BUILDING_MARGIN and dr > BUILDING_MARGIN + 0.35:
            need = min(MAX_LAT_SHIFT_M, (BUILDING_MARGIN + 0.15) - dl, dr - BUILDING_MARGIN - 0.10)
            if need > 0.0:
                shift -= need
        elif dr < BUILDING_MARGIN and dl > BUILDING_MARGIN + 0.35:
            need = min(MAX_LAT_SHIFT_M, (BUILDING_MARGIN + 0.15) - dr, dl - BUILDING_MARGIN - 0.10)
            if need > 0.0:
                shift += need

        cx, cy = px + nx * shift, py + ny * shift
        # Estrechamiento local si aún se acerca al edificio (preservando ancho útil >= 3.2 m)
        for _ in range(6):
            if _side_clearance(cx, cy, +1.0, hw_l) < BUILDING_MARGIN and hw_l > 1.6:
                hw_l -= 0.25
            if _side_clearance(cx, cy, -1.0, hw_r) < BUILDING_MARGIN and hw_r > 1.6:
                hw_r -= 0.25
        out.append((cx, cy, nx, ny, hw_l, hw_r))
    return out


# ---------------------------------------------------------------------------
# Reubicación idempotente de props (vegetación, GSE, camiones)
# ---------------------------------------------------------------------------
def _relocate_obstructing_props(
    road_index: SpatialPolyIndex2D,
    road_way_pts: list[list[tuple[float, float]]],
    bldg_bvh: BVHTree | None,
    airside_bvh: BVHTree | None,
) -> dict[str, Any]:
    # Paso 1: Restaurar ubicaciones originales previas para 100 % idempotencia
    for obj in bpy.data.objects:
        if "b3_orig_loc" in obj:
            orig = obj["b3_orig_loc"]
            obj.location = Vector((float(orig[0]), float(orig[1]), float(orig[2])))

    bpy.context.view_layer.update()
    moved = []
    skipped = []

    for obj in sorted(bpy.data.objects, key=lambda o: o.name):
        radius = _is_relocatable_prop(obj)
        if radius is None:
            continue
        if obj.hide_render:
            continue
        wpos = obj.matrix_world.translation
        px, py, pz = float(wpos.x), float(wpos.y), float(wpos.z)
        if not road_index.contains(px, py, margin=radius):
            continue

        # Encontrar la polilínea B3 más cercana para empujar perpendicularmente
        best_d = 1e12
        best_qx, best_qy, best_tx, best_ty = px, py, 1.0, 0.0
        for pts in road_way_pts:
            d, qx, qy, tx, ty, _lat, _s = project_onto_polyline(px, py, pts)
            if d < best_d:
                best_d, best_qx, best_qy, best_tx, best_ty = d, qx, qy, tx, ty

        nx, ny = -best_ty, best_tx
        vx, vy = px - best_qx, py - best_qy
        pref_sign = 1.0 if (vx * nx + vy * ny) >= 0.0 else -1.0

        found = None
        for step_m in [i * 0.8 for i in range(2, 32)]:
            for sign in (pref_sign, -pref_sign):
                cx = px + nx * sign * step_m
                cy = py + ny * sign * step_m
                if road_index.contains(cx, cy, margin=radius + 0.5):
                    continue
                if bldg_bvh is not None:
                    loc, _n, _fi, dist = bldg_bvh.find_nearest((cx, cy, max(0.2, pz + 0.5)), radius + 0.6)
                    if loc is not None and dist is not None and dist < radius + 0.6:
                        continue
                if airside_bvh is not None:
                    loc, _n, _fi, dist = airside_bvh.find_nearest((cx, cy, -0.02), radius + 0.6)
                    if loc is not None and dist is not None and dist < radius + 0.6:
                        continue
                found = (cx, cy, step_m)
                break
            if found is not None:
                break

        if found is None:
            skipped.append(obj.name)
            continue

        if "b3_orig_loc" not in obj:
            obj["b3_orig_loc"] = [float(obj.location.x), float(obj.location.y), float(obj.location.z)]

        dx, dy = found[0] - px, found[1] - py
        # Aplicar desplazamiento en mundo (respetando parent si existe)
        if obj.parent is not None:
            inv_p = obj.parent.matrix_world.inverted()
            new_w = Vector((found[0], found[1], pz))
            obj.location = inv_p @ new_w
        else:
            obj.location = Vector((obj.location.x + dx, obj.location.y + dy, obj.location.z))
        moved.append({
            "name": obj.name,
            "from": [round(px, 2), round(py, 2)],
            "to": [round(found[0], 2), round(found[1], 2)],
            "shift_m": round(found[2], 2),
        })

    bpy.context.view_layer.update()
    return {"moved_count": len(moved), "skipped": skipped, "moved": moved}


# ---------------------------------------------------------------------------
# Construcción de extensión de terreno (Y > 650 m y X > 650 m)
# ---------------------------------------------------------------------------
def _build_terrain_extensions(col: bpy.types.Collection, mat_ext: bpy.types.Material) -> list[str]:
    specs = [
        ("B3_Terreno_Extension_Norte_Y650", -260.0, 920.0, Z18_Y_MAX + 0.25, 1100.0),
        ("B3_Terreno_Extension_Este_X650", Z18_X_MAX + 0.25, 920.0, -550.0, Z18_Y_MAX + 0.25),
    ]
    created = []
    for name, x0, x1, y0, y1 in specs:
        bm = bmesh.new()
        q = _quad_ensure_ccw([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
        _add_prism_quad(bm, q, Z_EXT_TERRAIN_BOT, Z_EXT_TERRAIN_TOP)
        obj = _finalize_slab_object(name, bm, mat_ext, col, Z_EXT_TERRAIN_BOT, Z_EXT_TERRAIN_TOP, uv_scale=40.0)
        if obj is not None:
            created.append(obj.name)
    return created


# ---------------------------------------------------------------------------
# Reposicionamiento y orientación de flota V01..V14 (frente real local -Y)
# ---------------------------------------------------------------------------
def _get_instance_local_z_min(obj: bpy.types.Object) -> float:
    ic = obj.instance_collection
    if ic is None:
        return 0.0
    zmin = 1e12
    for ch in ic.objects:
        if ch.type != "MESH" or ch.data is None or not ch.bound_box:
            continue
        cmw = ch.matrix_world
        for corner in ch.bound_box:
            zval = (cmw @ Vector(corner)).z
            if zval < zmin:
                zmin = zval
    if zmin > 1e11:
        return 0.0
    return zmin * float(obj.scale.z)


def _raycast_road_z(px: float, py: float, road_bvhs: list[tuple[str, BVHTree]]) -> tuple[float, str]:
    best_z = None
    best_name = "canonical_fallback"
    origin = Vector((px, py, 1.5))
    direction = Vector((0.0, 0.0, -1.0))
    for nm, bvh in road_bvhs:
        loc, _nrm, _idx, _dist = bvh.ray_cast(origin, direction, 2.0)
        if loc is not None and -0.055 <= loc.z <= 0.050:
            if best_z is None or loc.z > best_z:
                best_z = float(loc.z)
                best_name = nm
    if best_z is None:
        return Z_CANONICAL_FALLBACK_ROAD, best_name
    return best_z, best_name


def _reposition_vehicle_fleet(ways_enu: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    # Construir BVHs de calzadas para apoyar ruedas exactamente sobre Z_asfalto
    road_objs = [
        o for o in bpy.data.objects
        if o.type == "MESH" and not o.hide_render and (_is_existing_public_road(o.name) or o.name.startswith("B3_SEG09C_"))
    ]
    road_bvhs: list[tuple[str, BVHTree]] = []
    for o in road_objs:
        if "brocal" in o.name.lower() or "acera" in o.name.lower() or "bulevar" in o.name.lower():
            continue
        bvh, _ = _build_world_bvh([o])
        if bvh is not None:
            road_bvhs.append((o.name, bvh))

    results = []
    vehs = sorted([o for o in bpy.data.objects if o.name.startswith("M3_Vehiculo_Via_")], key=lambda o: o.name)
    for obj in vehs:
        vid = obj.name.replace("M3_Vehiculo_Via_", "")[:3]
        vid_key = f"V{vid[:2]}" if vid[:2].isdigit() else vid
        if vid_key not in VEHICLE_ASSIGNMENTS:
            continue
        wid, pref_sign, lat_r, override_s = VEHICLE_ASSIGNMENTS[vid_key]
        way = ways_enu.get(wid)
        if way is None:
            raise RuntimeError(f"Falta vía OSM {wid} para vehículo {obj.name}")

        if "b3_orig_loc" not in obj:
            obj["b3_orig_loc"] = [float(obj.location.x), float(obj.location.y), float(obj.location.z)]
            obj["b3_orig_rot_z"] = float(obj.rotation_euler.z)

        orig_loc = Vector((float(obj["b3_orig_loc"][0]), float(obj["b3_orig_loc"][1]), float(obj["b3_orig_loc"][2])))
        orig_rz = float(obj.get("b3_orig_rot_z", obj.rotation_euler.z))
        # Frente real local = -Y => en mundo (sin(rotZ), -cos(rotZ))
        cur_fx = math.sin(orig_rz)
        cur_fy = -math.cos(orig_rz)

        pts = way["pts"]
        if override_s is not None:
            qx, qy, tx, ty = sample_polyline_at_s(pts, override_s)
        else:
            _d, qx, qy, tx, ty, _cur_lat, _s = project_onto_polyline(orig_loc.x, orig_loc.y, pts)

        # Orientación legal
        if pref_sign is not None:
            dir_s = float(pref_sign)
        else:
            # Vía bidireccional: conservar sentido actual
            dir_s = 1.0 if (cur_fx * tx + cur_fy * ty) >= 0.0 else -1.0

        ltx, lty = tx * dir_s, ty * dir_s
        # Vector derecho respecto al sentido de circulación (ltx, lty) = (+lty, -ltx)
        rx, ry = lty, -ltx
        px = qx + rx * lat_r
        py = qy + ry * lat_r

        # rot_z tal que frente local -Y = (sin(rz), -cos(rz)) coincida con (ltx, lty)
        rot_z = math.atan2(ltx, -lty)

        z_road, hit_nm = _raycast_road_z(px, py, road_bvhs)
        local_z_min = _get_instance_local_z_min(obj)
        pz = z_road - local_z_min

        obj.location = Vector((px, py, pz))
        obj.rotation_euler = (0.0, 0.0, rot_z)
        obj.hide_render = False
        obj.hide_viewport = False

        az_deg = math.degrees(math.atan2(ltx, lty)) % 360.0
        results.append({
            "id": vid_key,
            "name": obj.name,
            "osm_way": wid,
            "xy_from": [round(orig_loc.x, 2), round(orig_loc.y, 2)],
            "xy_to": [round(px, 2), round(py, 2)],
            "shift_m": round(math.hypot(px - orig_loc.x, py - orig_loc.y), 2),
            "rot_z_deg": round(math.degrees(rot_z), 2),
            "az_front_deg": round(az_deg, 2),
            "latR_m": round(lat_r, 2),
            "z_road": round(z_road, 4),
            "z_hit_obj": hit_nm,
            "local_z_min_scaled": round(local_z_min, 4),
            "loc_z_final": round(pz, 4),
            "wheel_z_final": round(pz + local_z_min, 4),
        })

    bpy.context.view_layer.update()
    return results


# ---------------------------------------------------------------------------
# Snapshots de inmutables
# ---------------------------------------------------------------------------
def _snapshot_immutables() -> dict[str, Any]:
    out = {}
    for nm in (
        "SVBC_Pistas_15_33_y_02_20",
        "INT_FINAL_Edificio_IUAC_Root",
        "M4_Terreno_Ortofoto_IUAC_z18",
        "M4_Terreno_Ortofoto_IUAC_z19",
    ):
        o = bpy.data.objects.get(nm)
        if o is None:
            out[nm] = None
        else:
            out[nm] = {
                "loc": [round(float(v), 6) for v in o.location],
                "rot": [round(float(v), 6) for v in o.rotation_euler],
                "verts": len(o.data.vertices) if o.type == "MESH" and o.data else 0,
            }
    return out


# ---------------------------------------------------------------------------
# Limpieza idempotente de Bloque 3
# ---------------------------------------------------------------------------
def _clean_previous_bloque3() -> bpy.types.Collection:
    col = bpy.data.collections.get(COLLECTION_NAME)
    if col is not None:
        for o in list(col.objects):
            me = o.data if o.type == "MESH" else None
            bpy.data.objects.remove(o, do_unlink=True)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)
    else:
        col = bpy.data.collections.new(COLLECTION_NAME)
        bpy.context.scene.collection.children.link(col)

    for o in list(bpy.data.objects):
        if o.name.startswith("B3_"):
            me = o.data if o.type == "MESH" else None
            bpy.data.objects.remove(o, do_unlink=True)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)
    for me in list(bpy.data.meshes):
        if me.name.startswith("B3_") and me.users == 0:
            bpy.data.meshes.remove(me)
    return col


# ---------------------------------------------------------------------------
# Pipeline principal
# ---------------------------------------------------------------------------
def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Reconstrucción vial Bloque 3 (VIAL_W3) — SEG-09C + Flota V01..V14")
    p.add_argument("--output", required=True, help="Ruta .blend de salida (jamás sobrescribir el maestro)")
    p.add_argument("--osm-json", default="", help="JSON OSM opcional para override de polilíneas embebidas")
    p.add_argument("--report-json", default="", help="Ruta JSON de reporte opcional")
    p.add_argument("--skip-terrain", action="store_true", help="Omitir extensión de terreno Y>650 / X>650")
    return p.parse_args(argv)


def main() -> None:
    t0 = time.time()
    args = _parse_args()
    out_path = Path(args.output).resolve()
    if out_path.name == "09_MAESTRO_REALISMO.blend":
        raise RuntimeError("PROHIBIDO sobrescribir 09_MAESTRO_REALISMO.blend; use una copia de salida.")

    print(f"[B3] Origen WGS84 ENU preservado: ({ORIGIN_LAT}, {ORIGIN_LON}, {ORIGIN_H_MSL} m MSL)", flush=True)
    imm_before = _snapshot_immutables()
    ways_enu = load_osm_ways_enu(args.osm_json or None)
    print(f"[B3] Vías OSM ENU cargadas: {len(ways_enu)}", flush=True)

    col = _clean_previous_bloque3()
    mats = _get_or_create_materials()

    # Construir BVHs de colisión (edificios y airside)
    bldg_objs = [o for o in bpy.data.objects if _is_building_or_airside_collider(o.name) == "building"]
    air_objs = [o for o in bpy.data.objects if _is_building_or_airside_collider(o.name) == "airside"]
    bldg_bvh, nb_polys = _build_world_bvh(bldg_objs, z_max_filter=3.0)
    air_bvh, na_polys = _build_world_bvh(air_objs, z_max_filter=0.5)
    print(f"[B3] BVH edificios={len(bldg_objs)} ({nb_polys} polys), airside={len(air_objs)} ({na_polys} polys)", flush=True)

    # Registrar calzadas existentes en índice espacial 2D para evitar solapes Z-fighting
    exist_road_idx = SpatialPolyIndex2D(cell_size=10.0)
    # Incluir exclusión exacta de INTB_Aero_Bulevar_Piso (Bloque 2)
    bx0, bx1, by0, by1 = INTB_BULEVAR_EXCLUSION
    exist_road_idx.add([(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)], tag=999)
    exist_road_objs = [o for o in bpy.data.objects if _is_existing_public_road(o.name) and not o.hide_render]
    exist_quads = 0
    for o in exist_road_objs:
        if o.type != "MESH" or o.data is None:
            continue
        mw = o.matrix_world
        wv = [mw @ v.co for v in o.data.vertices]
        for p in o.data.polygons:
            if len(p.vertices) < 3:
                continue
            pts_z = [wv[vi].z for vi in p.vertices]
            if max(pts_z) < -0.075 or min(pts_z) > 0.050:
                continue
            poly2d = [(wv[vi].x, wv[vi].y) for vi in p.vertices]
            exist_road_idx.add(poly2d, tag=100)
            exist_quads += 1
    print(f"[B3] Calzadas existentes indexadas: {len(exist_road_objs)} objs ({exist_quads} caras)", flush=True)

    # Índice de todas las vías nuevas B3 (para reubicar props y evitar brocales en cruces)
    b3_road_idx = SpatialPolyIndex2D(cell_size=8.0)
    b3_other_corr_idx = SpatialPolyIndex2D(cell_size=8.0)
    all_b3_centerlines: list[tuple[list[tuple[float, float]], float]] = []
    corr_report: dict[str, Any] = {}
    way_tag_counter = 1
    corr_tag_map = {"CORR_06": 10, "CORR_07": 20, "CORR_08": 30, "CORR_09": 40}

    def _trim_quad_against_other_corr(q_xy: list[tuple[float, float]], cur_ctag: int) -> list[tuple[float, float]] | None:
        hits = [b3_other_corr_idx.contains(px, py, ignore_tag=cur_ctag, margin=0.04) for px, py in q_xy]
        if not any(hits):
            return q_xy
        if all(hits):
            return None
        # Desplazar vértices que caen en otro corredor hacia el centroide libre (bisección 10 pasos)
        free_pts = [q_xy[k] for k in range(4) if not hits[k]]
        anchor_x = sum(p[0] for p in free_pts) / len(free_pts)
        anchor_y = sum(p[1] for p in free_pts) / len(free_pts)
        if b3_other_corr_idx.contains(anchor_x, anchor_y, ignore_tag=cur_ctag, margin=0.02):
            return None
        out_q = list(q_xy)
        for k in range(4):
            if not hits[k]:
                continue
            bx, by = q_xy[k]
            lo, hi = 0.0, 1.0  # lo = libre (anchor), hi = ocupado (corner)
            for _ in range(10):
                mid = 0.5 * (lo + hi)
                mx = anchor_x + (bx - anchor_x) * mid
                my = anchor_y + (by - anchor_y) * mid
                if b3_other_corr_idx.contains(mx, my, ignore_tag=cur_ctag, margin=0.04):
                    hi = mid
                else:
                    lo = mid
            out_q[k] = (anchor_x + (bx - anchor_x) * lo, anchor_y + (by - anchor_y) * lo)
        # Descartar si el área quedó degenerada
        area2 = sum(out_q[i][0] * out_q[(i + 1) % 4][1] - out_q[(i + 1) % 4][0] * out_q[i][1] for i in range(4))
        if abs(area2) * 0.5 < 0.25:
            return None
        return _quad_ensure_ccw(out_q)

    # Emitir vías CORR_06..CORR_09 por orden de prioridad
    for corr_key in ("CORR_06", "CORR_07", "CORR_08", "CORR_09"):
        spec = CORRIDOR_SPECS[corr_key]
        ctag = corr_tag_map[corr_key]
        bm_road = bmesh.new()
        bm_curb = bmesh.new()
        bm_sw = bmesh.new()
        corr_way_stats = []
        curb_candidates = []
        sw_candidates = []
        deferred_other_polys: list[list[tuple[float, float]]] = []

        for wid, width_m, curb_l, curb_r, sw_l, sw_r, note in spec["ways"]:
            w = ways_enu.get(wid)
            if w is None:
                continue
            chunks = _clip_way_pts_for_corr09(wid, w["pts"]) if corr_key == "CORR_09" else [w["pts"]]
            emitted_q = 0
            skipped_exist = 0
            skipped_bvh = 0
            skipped_self = 0

            for chunk in chunks:
                samples = _get_road_way_samples(wid, chunk, width_m, bldg_bvh, air_bvh)
                if len(samples) < 2:
                    continue
                all_b3_centerlines.append(([(s[0], s[1]) for s in samples], width_m * 0.5))
                tag = way_tag_counter
                way_tag_counter += 1

                for i in range(len(samples) - 1):
                    x0, y0, nx0, ny0, hwl0, hwr0 = samples[i]
                    x1, y1, nx1, ny1, hwl1, hwr1 = samples[i + 1]
                    q_xy = _quad_ensure_ccw([
                        (x0 - nx0 * hwr0, y0 - ny0 * hwr0),
                        (x0 + nx0 * hwl0, y0 + ny0 * hwl0),
                        (x1 + nx1 * hwl1, y1 + ny1 * hwl1),
                        (x1 - nx1 * hwr1, y1 - ny1 * hwr1),
                    ])
                    cx = sum(p[0] for p in q_xy) * 0.25
                    cy = sum(p[1] for p in q_xy) * 0.25

                    # Evitar solape Z-fighting con calzadas existentes (Bloque 1/2 o maestro)
                    if exist_road_idx.contains(cx, cy, margin=0.0):
                        skipped_exist += 1
                        continue
                    # Recortar contra otros corredores B3 ya emitidos (0.00 m2 Z-fighting)
                    q_xy = _trim_quad_against_other_corr(q_xy, ctag)
                    if q_xy is None:
                        skipped_self += 1
                        continue
                    cx = sum(p[0] for p in q_xy) * 0.25
                    cy = sum(p[1] for p in q_xy) * 0.25
                    if corr_key == "CORR_06":
                        # Resta convexa exacta intra-CORR_06: evita micro-solapes coplanares en cruces agudos
                        cutters = b3_road_idx.query_bbox(_poly_bbox(q_xy), ignore_tag=tag)
                        pieces = _subtract_many_convex(q_xy, cutters, min_area=0.02)
                        if not pieces:
                            skipped_self += 1
                            continue
                        valid_pieces = []
                        for pc in pieces:
                            pc_ccw = _quad_ensure_ccw(pc)
                            if not _quad_bvh_clear(pc_ccw, Z_ROAD_BOT, Z_ROAD_TOP, bldg_bvh, margin=0.10):
                                continue
                            if not _quad_bvh_clear(pc_ccw, Z_ROAD_BOT, Z_ROAD_TOP, air_bvh, margin=0.15):
                                continue
                            valid_pieces.append(pc_ccw)
                        if not valid_pieces:
                            skipped_bvh += 1
                            continue
                        for pc_ccw in valid_pieces:
                            _add_prism_quad(bm_road, pc_ccw, Z_ROAD_BOT, Z_ROAD_TOP)
                            b3_road_idx.add(pc_ccw, tag=tag)
                            deferred_other_polys.append(pc_ccw)
                            emitted_q += 1
                    else:
                        # Evitar solape con vías B3 ya emitidas del mismo corredor
                        if b3_road_idx.contains(cx, cy, ignore_tag=tag, margin=0.0):
                            skipped_self += 1
                            continue
                        # Evitar cualquier colisión BVH con edificios o airside
                        if not _quad_bvh_clear(q_xy, Z_ROAD_BOT, Z_ROAD_TOP, bldg_bvh, margin=0.10):
                            skipped_bvh += 1
                            continue
                        if not _quad_bvh_clear(q_xy, Z_ROAD_BOT, Z_ROAD_TOP, air_bvh, margin=0.15):
                            skipped_bvh += 1
                            continue

                        _add_prism_quad(bm_road, q_xy, Z_ROAD_BOT, Z_ROAD_TOP)
                        b3_road_idx.add(q_xy, tag=tag)
                        deferred_other_polys.append(q_xy)
                        emitted_q += 1

                    # Candidatos a brocal / acera en bordes exteriores
                    if curb_l:
                        cq_l = _quad_ensure_ccw([
                            (x0 + nx0 * (hwl0 + CURB_GAP), y0 + ny0 * (hwl0 + CURB_GAP)),
                            (x0 + nx0 * (hwl0 + CURB_GAP + CURB_WIDTH), y0 + ny0 * (hwl0 + CURB_GAP + CURB_WIDTH)),
                            (x1 + nx1 * (hwl1 + CURB_GAP + CURB_WIDTH), y1 + ny1 * (hwl1 + CURB_GAP + CURB_WIDTH)),
                            (x1 + nx1 * (hwl1 + CURB_GAP), y1 + ny1 * (hwl1 + CURB_GAP)),
                        ])
                        curb_candidates.append((cq_l, tag))
                    if curb_r:
                        cq_r = _quad_ensure_ccw([
                            (x0 - nx0 * (hwr0 + CURB_GAP + CURB_WIDTH), y0 - ny0 * (hwr0 + CURB_GAP + CURB_WIDTH)),
                            (x0 - nx0 * (hwr0 + CURB_GAP), y0 - ny0 * (hwr0 + CURB_GAP)),
                            (x1 - nx1 * (hwr1 + CURB_GAP), y1 - ny1 * (hwr1 + CURB_GAP)),
                            (x1 - nx1 * (hwr1 + CURB_GAP + CURB_WIDTH), y1 - ny1 * (hwr1 + CURB_GAP + CURB_WIDTH)),
                        ])
                        curb_candidates.append((cq_r, tag))
                    if sw_l:
                        off0 = hwl0 + CURB_GAP + CURB_WIDTH + 0.01
                        off1 = hwl1 + CURB_GAP + CURB_WIDTH + 0.01
                        sq_l = _quad_ensure_ccw([
                            (x0 + nx0 * off0, y0 + ny0 * off0),
                            (x0 + nx0 * (off0 + SIDEWALK_WIDTH), y0 + ny0 * (off0 + SIDEWALK_WIDTH)),
                            (x1 + nx1 * (off1 + SIDEWALK_WIDTH), y1 + ny1 * (off1 + SIDEWALK_WIDTH)),
                            (x1 + nx1 * off1, y1 + ny1 * off1),
                        ])
                        sw_candidates.append((sq_l, tag))
                    if sw_r:
                        off0 = hwr0 + CURB_GAP + CURB_WIDTH + 0.01
                        off1 = hwr1 + CURB_GAP + CURB_WIDTH + 0.01
                        sq_r = _quad_ensure_ccw([
                            (x0 - nx0 * (off0 + SIDEWALK_WIDTH), y0 - ny0 * (off0 + SIDEWALK_WIDTH)),
                            (x0 - nx0 * off0, y0 - ny0 * off0),
                            (x1 - nx1 * off1, y1 - ny1 * off1),
                            (x1 - nx1 * (off1 + SIDEWALK_WIDTH), y1 - ny1 * (off1 + SIDEWALK_WIDTH)),
                        ])
                        sw_candidates.append((sq_r, tag))

            corr_way_stats.append({
                "way_id": wid,
                "width_m": width_m,
                "emitted_quads": emitted_q,
                "skipped_existing_road": skipped_exist,
                "skipped_self_overlap": skipped_self,
                "skipped_bvh": skipped_bvh,
                "note": note,
            })

        for qp in deferred_other_polys:
            b3_other_corr_idx.add(qp, tag=ctag)

        # Almacenar candidatos para filtrarlos una vez creadas todas las calzadas B3
        corr_report[corr_key] = {
            "bm_road": bm_road,
            "bm_curb": bm_curb,
            "bm_sw": bm_sw,
            "curb_candidates": curb_candidates,
            "sw_candidates": sw_candidates,
            "ways": corr_way_stats,
        }

    # Finalizar mallas de calzada y luego filtrar brocales/aceras contra TODA la red vial
    road_objs_created = []
    curb_objs_created = []
    sw_objs_created = []
    final_stats: dict[str, Any] = {}

    # Registrar brocales y aceras emitidos en índice de exclusión de props
    b3_prop_excl_idx = SpatialPolyIndex2D(cell_size=8.0)
    for _bb, _poly, _tag in b3_road_idx.polys:
        b3_prop_excl_idx.add(_poly, tag=_tag)

    for corr_key in ("CORR_06", "CORR_07", "CORR_08", "CORR_09"):
        spec = CORRIDOR_SPECS[corr_key]
        cr = corr_report[corr_key]
        obj_r = _finalize_slab_object(spec["mesh_name"], cr["bm_road"], mats["asphalt"], col, Z_ROAD_BOT, Z_ROAD_TOP, uv_scale=6.0)
        if obj_r is not None:
            road_objs_created.append(obj_r.name)

        n_curb = 0
        for cq, _tag in cr["curb_candidates"]:
            cx = sum(p[0] for p in cq) * 0.25
            cy = sum(p[1] for p in cq) * 0.25
            if exist_road_idx.contains(cx, cy, margin=0.15) or b3_road_idx.contains(cx, cy, margin=0.02):
                continue
            if not _quad_bvh_clear(cq, Z_CURB_BOT, Z_CURB_TOP, bldg_bvh, margin=0.12):
                continue
            if not _quad_bvh_clear(cq, Z_CURB_BOT, Z_CURB_TOP, air_bvh, margin=0.20):
                continue
            _add_prism_quad(cr["bm_curb"], cq, Z_CURB_BOT, Z_CURB_TOP)
            b3_prop_excl_idx.add(cq, tag=_tag)
            n_curb += 1
        obj_c = _finalize_slab_object(spec["curb_name"], cr["bm_curb"], mats["curb"], col, Z_CURB_BOT, Z_CURB_TOP, uv_scale=4.0)
        if obj_c is not None:
            curb_objs_created.append(obj_c.name)

        n_sw = 0
        if spec["sw_name"]:
            for sq, _tag in cr["sw_candidates"]:
                cx = sum(p[0] for p in sq) * 0.25
                cy = sum(p[1] for p in sq) * 0.25
                if exist_road_idx.contains(cx, cy, margin=0.20) or b3_road_idx.contains(cx, cy, margin=0.15):
                    continue
                if not _quad_bvh_clear(sq, Z_SIDEWALK_BOT, Z_SIDEWALK_TOP, bldg_bvh, margin=0.15):
                    continue
                if not _quad_bvh_clear(sq, Z_SIDEWALK_BOT, Z_SIDEWALK_TOP, air_bvh, margin=0.25):
                    continue
                _add_prism_quad(cr["bm_sw"], sq, Z_SIDEWALK_BOT, Z_SIDEWALK_TOP)
                b3_prop_excl_idx.add(sq, tag=_tag)
                n_sw += 1
            obj_s = _finalize_slab_object(spec["sw_name"], cr["bm_sw"], mats["sidewalk"], col, Z_SIDEWALK_BOT, Z_SIDEWALK_TOP, uv_scale=3.0)
            if obj_s is not None:
                sw_objs_created.append(obj_s.name)
        else:
            cr["bm_sw"].free()

        final_stats[corr_key] = {
            "road_mesh": obj_r.name if obj_r else None,
            "curb_mesh": obj_c.name if obj_c else None,
            "sidewalk_mesh": spec["sw_name"] if (spec["sw_name"] and n_sw > 0) else None,
            "curb_quads": n_curb,
            "sidewalk_quads": n_sw,
            "ways": cr["ways"],
        }
        print(f"[B3] {corr_key}: road={obj_r.name if obj_r else None} curbs={n_curb} sw={n_sw}", flush=True)

    # Extensión de terreno Y > 650 m y X > 650 m
    ext_terrain = [] if args.skip_terrain else _build_terrain_extensions(col, mats["ext_terrain"])
    print(f"[B3] Extensión terreno creada: {ext_terrain}", flush=True)

    # Reubicar props que caigan sobre asfalto/brocal/acera B3
    all_cl_pts = [pts for pts, _hw in all_b3_centerlines]
    prop_report = _relocate_obstructing_props(b3_prop_excl_idx, all_cl_pts, bldg_bvh, air_bvh)
    print(f"[B3] Props reubicados={prop_report['moved_count']} skipped={len(prop_report['skipped'])}", flush=True)

    # Reposicionar y orientar flota V01..V14 (frente -Y)
    fleet_report = _reposition_vehicle_fleet(ways_enu)
    print(f"[B3] Flota reposicionada: {len(fleet_report)}/14 vehículos", flush=True)

    # Verificar inmutables
    imm_after = _snapshot_immutables()
    if imm_before != imm_after:
        raise RuntimeError(f"ABORTADO: cambiaron objetos inmutables!\nBEFORE={imm_before}\nAFTER={imm_after}")

    # Guardar con compress=True
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_path), compress=True)
    dt = time.time() - t0
    sz_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"[B3_OK] Saved {out_path} ({sz_mb:.1f} MiB) in {dt:.1f}s", flush=True)

    summary = {
        "worker_id": "VIAL_W3",
        "bloque": "BLOQUE_3",
        "origin_wgs84_enu_preserved": {
            "lat": ORIGIN_LAT,
            "lon": ORIGIN_LON,
            "h_msl_m": ORIGIN_H_MSL,
            "note": "Se preserva 10.107926, -64.685611 de la escena maestra (NO 10.1072, -64.6892).",
        },
        "output_blend": str(out_path),
        "output_size_mib": round(sz_mb, 2),
        "elapsed_s": round(dt, 2),
        "collection": COLLECTION_NAME,
        "road_meshes": road_objs_created,
        "curb_meshes": curb_objs_created,
        "sidewalk_meshes": sw_objs_created,
        "terrain_extensions": ext_terrain,
        "corridors": final_stats,
        "props_relocated": prop_report,
        "fleet_v01_v14": fleet_report,
        "immutables_intact": imm_before == imm_after,
    }
    if args.report_json:
        rp = Path(args.report_json)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
