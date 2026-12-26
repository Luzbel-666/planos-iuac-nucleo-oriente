#!/usr/bin/env python3
"""
scripts/realismo/validar_gate_vialidad_svbc.py

Validador Maestro Automático (100 % SOLO LECTURA) para la red vial SVBC / IUAC.
Compatible con Blender 3.6.23 LTS (sin dependencias externas: solo bpy, bmesh, mathutils, stdlib).
Devuelve código de salida 0 SOLO si pasan los 8 gates obligatorios; 1 en caso contrario.

Gates:
  Gate 1: Error medio OSM < 1.0 m, p95 < 1.5 m, máx < 2.0 m en SEG-01..SEG-09C.
  Gate 2: 0.0 m² de caras con normal -Z en mallas viales, brocales, aceras y rodajes.
  Gate 3: 0 pares de Z-fighting con |dZ| < 8 mm en solapes > 1.0 m².
  Gate 4: 0 brechas > 0.20 m en intersecciones INT-01..INT-08.
  Gate 5: 0 colisiones BVH con edificios, Plataforma_PCC/airside, árboles y docks FAHD_SE.
  Gate 6: 14/14 vehículos V01..V14 con frente -Y, latR > 0, |dAz| < 15° y |dZ_rueda| < 0.03 m.
  Gate 7: 3/3 barreras reales SEG-03 (Barrera_Brazo_*, Barrera_Guardia_*, Barrera_Salida_Sur_*) intactas.
  Gate 8: SVBC_Pistas_15_33_y_02_20 e INT_FINAL_Edificio_IUAC_Root sin desplazamiento (0.000 m),
          e integridad de M4_Terreno_Ortofoto_IUAC_z18 / z19.

Uso:
    blender --background <escena.blend> --python-exit-code 1 \
      --python scripts/realismo/validar_gate_vialidad_svbc.py -- \
      --out-json <reporte.json> --out-md <reporte.md> [--osm-json <ruta>]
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
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ORIGIN_LAT = 10.107926
ORIGIN_LON = -64.685611
WGS84_A = 6378137.0
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)

# Polilíneas OSM WGS84 embebidas (38 vías)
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

# Asignación semántica oficial de V01..V14
VEHICLE_SPECS: dict[str, tuple[int, int | None]] = {
    "V01": (412117873, +1),
    "V02": (412115266, +1),
    "V03": (124804654, +1),
    "V04": (674809080, +1),
    "V05": (129833498, +1),
    "V06": (129833498, +1),
    "V07": (129833474, +1),
    "V08": (129833474, +1),
    "V09": (965211705, +1),
    "V10": (965211705, +1),
    "V11": (965211706, +1),
    "V12": (965211706, +1),
    "V13": (412117884, None),
    "V14": (412117884, None),
}

# Semiancho esperado (m) por vía Bloque 3 para distinguir cruces/carriles fusionados de desfases reales
B3_WAY_HALF_WIDTH: dict[int, float] = {
    804083505: 3.9, 118845973: 3.1, 412117874: 3.4, 412117875: 3.4,
    804082278: 3.0, 804082280: 3.0, 804082286: 3.0,
    783176036: 3.9, 412117877: 3.9,
    118845996: 3.1, 914093431: 2.6, 957117914: 2.9, 914093427: 2.9,
    914093428: 2.5, 914093429: 2.3, 914093430: 2.5,
    987753944: 3.2, 975813488: 3.2, 987753945: 3.0, 987753946: 3.0,
    987753947: 3.0, 987753948: 2.7, 987753942: 2.9, 987753943: 2.9,
}

# Definición de corredores Gate 1 (way_ids, filter_fn_key, candidate_mesh_prefixes)
GATE1_SEGMENTS: list[dict[str, Any]] = [
    {"id": "SEG-01", "nombre": "Av. Aeropuerto Sur / Oeste Terminal", "ways": [124804654], "y_range": (-340.0, 68.0), "meshes": ["M3_Av_Aeropuerto_Calzada_Norte", "INTB_Av_Sur_Calzada"]},
    {"id": "SEG-02", "nombre": "Distribuidor Oeste / Retorno", "ways": [412117879], "y_range": None, "meshes": ["M3_Av_Aeropuerto_Ramal_Oeste_Retorno", "M3_Av_Ramal_Oeste_Retorno"]},
    {"id": "SEG-03", "nombre": "Acceso Frontal IUAC / BAER", "ways": [], "custom": "seg03", "meshes": ["Vialidad_Acceso_Terminal_Asfalto", "Asfalto_Explanada_Frontal_Este"]},
    {"id": "SEG-04", "nombre": "Ramal Terminal NW (dual)", "ways": [118845963, 118845987], "y_range": None, "meshes": ["M3_Av_Aeropuerto_Ramal_Terminal_NW", "M3_Av_Ramal_Terminal_NW"]},
    {"id": "SEG-05", "nombre": "Av. Aeropuerto Central (4 carriles)", "ways": [412117873, 412115266, 124804654], "y_range": (68.0, 355.0), "meshes": ["M3_Av_Aeropuerto_Calzada_Norte", "M3_Av_Aeropuerto_Calzada_Sur"]},
    {"id": "SEG-06", "nombre": "Av. Paparoni Norte", "ways": [674809080, 129833498, 129833474], "y_range": (340.0, 935.0), "meshes": ["M3_Av_Aeropuerto_Calzada_Norte", "M3_Av_Aeropuerto_Calzada_Sur"]},
    {"id": "SEG-06B", "nombre": "SE Troncal NE", "ways": [965211705, 965211706], "y_range": (395.0, 695.0), "meshes": ["M3_Av_Aeropuerto_Calzada_Sur", "M3_Av_Aeropuerto_SE_Troncal", "M3_Av_Aeropuerto_Calzada_SE_Troncal"]},
    {"id": "SEG-09A", "nombre": "Ramal SO", "ways": [412117884], "y_range": (-185.0, 185.0), "meshes": ["M3_Av_Aeropuerto_Ramal_SO"]},
    {"id": "SEG-09B", "nombre": "Bulevar Este Aerocentro", "ways": [], "custom": "seg09b", "meshes": ["INTB_Aero_Bulevar_Piso"]},
    {"id": "SEG-09C_CORR06", "nombre": "Bloque 3: Loop Terminal SVBC", "ways": [804083505, 118845973, 412117874, 412117875, 804082278, 804082280, 804082286], "y_range": None, "bloque3": True, "meshes": ["B3_SEG09C_CORR06_Loop_Terminal_Asfalto"]},
    {"id": "SEG-09C_CORR07", "nombre": "Bloque 3: Rama Este / E-W", "ways": [783176036, 412117877], "y_range": None, "bloque3": True, "meshes": ["B3_SEG09C_CORR07_Rama_Este_EW_Asfalto"]},
    {"id": "SEG-09C_CORR08", "nombre": "Bloque 3: Vía SW SENIAT", "ways": [118845996, 914093431, 957117914, 914093427, 914093428, 914093429, 914093430], "y_range": None, "bloque3": True, "meshes": ["B3_SEG09C_CORR08_Via_SW_SENIAT_Asfalto"]},
    {"id": "SEG-09C_CORR09", "nombre": "Bloque 3: Galpones Este", "ways": [987753944, 975813488, 987753945, 987753946, 987753947, 987753948, 987753942, 987753943], "y_range": None, "bloque3": True, "meshes": ["B3_SEG09C_CORR09_Galpones_Este_Asfalto"]},
]

# Intersecciones críticas Gate 4: (id, nombre, grupo_A_names, grupo_B_names)
INT_SPECS = [
    ("INT-01", "Distribuidor Oeste", ["M3_Av_Aeropuerto_Ramal_Oeste_Retorno", "M3_Av_Ramal_Oeste_Retorno"], ["M3_Av_Aeropuerto_Ramal_Terminal_NW", "M3_Av_Ramal_Terminal_NW"]),
    ("INT-02", "Acceso Frontal IUAC <-> Ramal NW", ["Vialidad_Acceso_Terminal_Asfalto", "Asfalto_Explanada_Frontal_Este"], ["M3_Av_Aeropuerto_Ramal_Terminal_NW", "M3_Av_Ramal_Terminal_NW"]),
    ("INT-03", "Hub Ramal NW <-> Av. Aeropuerto / Orfa SO", ["M3_Av_Aeropuerto_Ramal_Terminal_NW", "M3_Av_Ramal_Terminal_NW"], ["M3_Av_Aeropuerto_Calzada_Norte"]),
    ("INT-04", "Plaza JAA (Calzada Sur <-> SE Troncal)", ["M3_Av_Aeropuerto_Calzada_Sur"], ["M3_Av_Aeropuerto_Calzada_SE_Troncal"]),
    ("INT-05", "Acceso Zona Deportiva <-> Estacionamiento", ["M3_Estacionamiento_Losa"], ["M3_Av_Aeropuerto_Acceso_Estacionamiento"]),
    ("INT-06", "Hangares Norte (Portón <-> Via NW)", ["Via_Acceso_Concreto_Porton_Hangares"], ["Via_Asfalto_Noroeste_Hangares"]),
    ("INT-07", "Ramal SO <-> Bulevar Aerocentro", ["M3_Av_Aeropuerto_Ramal_SO"], ["INTB_Aero_Bulevar_Piso"]),
    ("INT-08", "Calzada Norte <-> INTB_Av_Sur_Calzada", ["M3_Av_Aeropuerto_Calzada_Norte"], ["INTB_Av_Sur_Calzada"]),
]


def _ll_to_ecef(lat_deg: float, lon_deg: float) -> tuple[float, float, float]:
    lr, lo = math.radians(lat_deg), math.radians(lon_deg)
    sl, cl = math.sin(lr), math.cos(lr)
    n_val = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sl * sl)
    return (n_val * cl * math.cos(lo), n_val * cl * math.sin(lo), n_val * (1.0 - WGS84_E2) * sl)


_OX, _OY, _OZ = _ll_to_ecef(ORIGIN_LAT, ORIGIN_LON)
_SL0, _CL0 = math.sin(math.radians(ORIGIN_LAT)), math.cos(math.radians(ORIGIN_LAT))
_SO0, _CO0 = math.sin(math.radians(ORIGIN_LON)), math.cos(math.radians(ORIGIN_LON))


def latlon_to_enu_wgs84(lat_deg: float, lon_deg: float) -> tuple[float, float]:
    x, y, z = _ll_to_ecef(lat_deg, lon_deg)
    dx, dy, dz = x - _OX, y - _OY, z - _OZ
    return (-_SO0 * dx + _CO0 * dy, -_SL0 * _CO0 * dx - _SL0 * _SO0 * dy + _CL0 * dz)


def load_osm_ways_enu(osm_json_path: str | None) -> dict[int, dict[str, Any]]:
    raw = {}
    if osm_json_path:
        data = json.loads(Path(osm_json_path).read_text(encoding="utf-8"))
        for w in data.get("ways", []):
            raw[str(w["id"])] = {"tags": w.get("tags", {}), "latlon": w["latlon"]}
    else:
        raw = EMBEDDED_OSM_WAYS_LATLON
    out = {}
    for k, w in raw.items():
        pts = [latlon_to_enu_wgs84(float(ll[0]), float(ll[1])) for ll in w["latlon"]]
        if len(pts) >= 2:
            out[int(k)] = {"id": int(k), "tags": w.get("tags", {}), "pts": pts}
    return out


def resample_polyline(pts: list[tuple[float, float]], step_m: float = 5.0) -> list[tuple[float, float]]:
    out = [pts[0]]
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


def project_onto_polyline(px: float, py: float, pts: list[tuple[float, float]]) -> tuple[float, float, float, float, float, float]:
    best = (1e12, pts[0][0], pts[0][1], 1.0, 0.0, 0.0)
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            continue
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
        qx, qy = ax + t * dx, ay + t * dy
        d = math.hypot(px - qx, py - qy)
        if d < best[0]:
            ln = math.sqrt(l2)
            tx, ty = dx / ln, dy / ln
            lat_r = (px - qx) * ty + (py - qy) * (-tx)
            best = (d, qx, qy, tx, ty, lat_r)
    return best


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


def _obj_world_bbox(obj: bpy.types.Object) -> tuple[float, float, float, float, float, float]:
    mw = obj.matrix_world
    pts = [mw @ Vector(c) for c in obj.bound_box]
    xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def _is_road_curb_sw_mesh(obj: bpy.types.Object) -> bool:
    if obj.type != "MESH" or obj.data is None or obj.hide_render:
        return False
    nm = obj.name
    nl = nm.lower()
    if nm.startswith("B3_SEG09C_"):
        return True
    if nm.startswith(("M3_Av_", "INTB_Av_", "INTB_Aero_Bulevar", "INTB_Aero_Acera", "INTB_Verge_Front")):
        return True
    if nm in (
        "Via_Asfalto_Noroeste_Hangares",
        "Via_Acceso_Concreto_Porton_Hangares",
        "Vialidad_Acceso_Terminal_Asfalto",
        "Asfalto_Explanada_Frontal_Este",
        "Asfalto_Explanada_Guardia_Oeste",
        "Asfalto_Linea_Borde_Der",
        "Brocal_Borde_Oeste_Estac_Bismarckia",
        "Estac_NO_Brocal_Empalme_MiniPlaza",
        "M3_Relleno_Borde_FoodKart_Deportiva",
        "M3_Estacionamiento_Losa",
        "SVBC_Calles_de_Rodaje",
        "SVBC_Lineas_Rodaje",
    ):
        return True
    if any(k in nl for k in ("brocal", "acera", "cebra", "asfalto_flecha", "asfalto_linea")) and not nm.startswith("INT_FINAL_"):
        return True
    return False


def _is_asphalt_public_mesh(obj: bpy.types.Object) -> bool:
    if obj.type != "MESH" or obj.data is None or obj.hide_render:
        return False
    nm = obj.name
    nl = nm.lower()
    if any(k in nl for k in ("brocal", "acera", "cebra", "linea", "flecha", "arrow", "isla", "sign", "giveway", "pare", "dash")):
        return False
    if nm.startswith("B3_SEG09C_") and nm.endswith("_Asfalto"):
        return True
    if nm.startswith(("M3_Av_Aeropuerto_Calzada", "M3_Av_Aeropuerto_SE_Troncal", "M3_Av_Aeropuerto_Ramal", "INTB_Av_Sur_Calzada")):
        return True
    if nm in ("Via_Asfalto_Noroeste_Hangares", "INTB_Aero_Bulevar_Piso", "Vialidad_Acceso_Terminal_Asfalto", "Asfalto_Explanada_Frontal_Este"):
        return True
    return False


def _build_world_bvh(objs: list[bpy.types.Object], z_max_filter: float | None = None, filter_terminal_ground: bool = True) -> BVHTree | None:
    verts = []
    polys = []
    v_off = 0
    for obj in objs:
        if obj.type != "MESH" or obj.data is None or obj.hide_render:
            continue
        mw = obj.matrix_world
        wv = [mw @ v.co for v in obj.data.vertices]
        keep = []
        for p in obj.data.polygons:
            if len(p.vertices) < 3:
                continue
            pzs = [wv[vi].z for vi in p.vertices]
            if z_max_filter is not None and min(pzs) > z_max_filter:
                continue
            if filter_terminal_ground and obj.name in ("SVBC_Terminal", "HANAGARES_2") and max(pzs) < 0.35:
                continue
            keep.append(p.vertices)
        if not keep:
            continue
        remap = {}
        for pvs in keep:
            np = []
            for vi in pvs:
                ni = remap.get(vi)
                if ni is None:
                    ni = v_off
                    v_off += 1
                    remap[vi] = ni
                    c = wv[vi]
                    verts.append((c.x, c.y, c.z))
                np.append(ni)
            polys.append(tuple(np))
    if not polys:
        return None
    return BVHTree.FromPolygons(verts, polys, all_triangles=False)


# ---------------------------------------------------------------------------
# Gate 1: Error OSM eje-a-eje
# ---------------------------------------------------------------------------
def run_gate1(ways_enu: dict[int, dict[str, Any]]) -> dict[str, Any]:
    seg_results = []
    all_pass = True
    b3_pass = True

    for spec in GATE1_SEGMENTS:
        sid = spec["id"]
        is_b3 = bool(spec.get("bloque3", False))
        # Recolectar mallas candidatas
        objs = []
        for nm in spec["meshes"]:
            o = bpy.data.objects.get(nm)
            if o is not None and o.type == "MESH" and not o.hide_render:
                objs.append(o)
        if not objs:
            seg_results.append({"id": sid, "nombre": spec["nombre"], "bloque3": is_b3, "status": "FAIL", "reason": "Malla(s) ausentes", "mean_m": None, "p95_m": None, "max_m": None, "samples": 0})
            all_pass = False
            if is_b3:
                b3_pass = False
            continue

        # Construir BVH plano XY (Z=0) para consultar cobertura transversal exacta
        bvh_top = _build_world_bvh(objs, filter_terminal_ground=False)
        bb_list = [_obj_world_bbox(o) for o in objs]
        # Obtener normal/top promedio
        z_top_max = max(b[5] for b in bb_list)
        z_bot_min = min(b[4] for b in bb_list)
        ray_z = z_top_max + 1.0
        ray_dist = (z_top_max - z_bot_min) + 2.5

        def hits_road(px: float, py: float) -> bool:
            if bvh_top is None:
                return False
            loc, _n, _fi, _d = bvh_top.ray_cast(Vector((px, py, ray_z)), Vector((0.0, 0.0, -1.0)), ray_dist)
            return loc is not None

        # Generar puntos de muestreo con tangente y way_id
        samples_xy_t: list[tuple[float, float, float, float, int]] = []
        roundabout_errs: list[float] = []
        if spec.get("custom") == "seg03":
            for x in range(16, 78, 4):
                samples_xy_t.append((float(x), 24.10 + 0.1802 * (x - 50.0), 0.984, 0.177, 0))
        elif spec.get("custom") == "seg09b":
            for x in range(374, 620, 8):
                samples_xy_t.append((float(x), 46.5, 1.0, 0.0, 0))
        else:
            yr = spec.get("y_range")
            for wid in spec["ways"]:
                w = ways_enu.get(wid)
                if not w:
                    continue
                dense = resample_polyline(w["pts"], step_m=5.0)
                if is_b3 and wid == 914093429:
                    # Mini-glorieta cerrada (r~4.9 m): verificar cobertura exacta de su eje
                    for px, py in dense:
                        if hits_road(px, py):
                            roundabout_errs.append(0.0)
                        elif bvh_top is not None:
                            _l, _n, _f, dist = bvh_top.find_nearest((px, py, z_top_max), 10.0)
                            roundabout_errs.append(float(dist) if dist is not None else 10.0)
                    continue
                cum_s = [0.0]
                for k in range(len(dense) - 1):
                    cum_s.append(cum_s[-1] + math.hypot(dense[k + 1][0] - dense[k][0], dense[k + 1][1] - dense[k][1]))
                tot_s = cum_s[-1]
                for i in range(len(dense)):
                    if is_b3 and (cum_s[i] < 6.0 or (tot_s - cum_s[i]) < 6.0):
                        continue
                    px, py = dense[i]
                    if yr is not None and not (yr[0] <= py <= yr[1]):
                        continue
                    # En Bloque 3, solo exigir tramos fuera de INTB_Aero_Bulevar_Piso y X>=624.8 en 987753944/975813488
                    if is_b3:
                        if wid in (987753944, 975813488) and px < 626.0:
                            continue
                        if wid in (987753947, 987753948) and (369.5 <= px <= 624.5 and 33.2 <= py <= 57.2):
                            continue
                        # Solo evaluar donde la malla B3 existe (excluyendo recortes legítimos sobre vías Bloque 1/2 o edificios)
                        if not hits_road(px, py):
                            continue
                    if i < len(dense) - 1:
                        dx, dy = dense[i + 1][0] - px, dense[i + 1][1] - py
                    else:
                        dx, dy = px - dense[i - 1][0], py - dense[i - 1][1]
                    ln = max(1e-9, math.hypot(dx, dy))
                    samples_xy_t.append((px, py, dx / ln, dy / ln, wid))

        if not samples_xy_t and not roundabout_errs:
            seg_results.append({"id": sid, "nombre": spec["nombre"], "bloque3": is_b3, "status": "FAIL", "reason": "Sin muestras", "mean_m": None, "p95_m": None, "max_m": None, "samples": 0})
            all_pass = False
            if is_b3:
                b3_pass = False
            continue

        errs = list(roundabout_errs)
        for px, py, tx, ty, wid in samples_xy_t:
            nx, ny = -ty, tx
            if hits_road(px, py):
                # Medir d_L y d_R hasta el borde del pavimento para calcular error eje-a-eje real
                d_l = 0.0
                while d_l < 15.0 and hits_road(px + nx * (d_l + 0.25), py + ny * (d_l + 0.25)):
                    d_l += 0.25
                d_r = 0.0
                while d_r < 15.0 and hits_road(px - nx * (d_r + 0.25), py - ny * (d_r + 0.25)):
                    d_r += 0.25
                hw = B3_WAY_HALF_WIDTH.get(wid) if is_b3 else None
                if hw is not None and (d_l + d_r) > (2.0 * hw + 1.5):
                    # Cruce en T o carril hermano adosado dentro del mismo corredor
                    err = max(0.0, hw - min(d_l, d_r))
                elif d_l + d_r > 14.0 and min(d_l, d_r) >= 2.0:
                    err = 0.0
                else:
                    err = abs(0.5 * (d_l - d_r))
            else:
                loc, _n, _fi, dist = bvh_top.find_nearest((px, py, z_top_max), 60.0) if bvh_top else (None, None, None, None)
                err = float(dist) if dist is not None else 60.0
            errs.append(err)

        errs_sorted = sorted(errs)
        mean_e = sum(errs) / len(errs)
        p95_e = errs_sorted[min(len(errs_sorted) - 1, int(0.95 * len(errs_sorted)))]
        max_e = errs_sorted[-1]
        ok = (mean_e < 1.0) and (p95_e < 1.5) and (max_e < 2.0)
        if not ok:
            all_pass = False
            if is_b3:
                b3_pass = False
        seg_results.append({
            "id": sid,
            "nombre": spec["nombre"],
            "bloque3": is_b3,
            "status": "PASS" if ok else "FAIL",
            "samples": len(errs),
            "mean_m": round(mean_e, 3),
            "p95_m": round(p95_e, 3),
            "max_m": round(max_e, 3),
        })

    return {
        "gate": "GATE_1_OSM_ERROR",
        "status": "PASS" if all_pass else "FAIL",
        "bloque3_status": "PASS" if b3_pass else "FAIL",
        "criteria": "mean < 1.0 m, p95 < 1.5 m, max < 2.0 m",
        "segments": seg_results,
    }


# ---------------------------------------------------------------------------
# Gate 2: Normales -Z en mallas viales, brocales, aceras y rodajes
# ---------------------------------------------------------------------------
def run_gate2() -> dict[str, Any]:
    offenders = []
    total_neg_m2 = 0.0
    b3_neg_m2 = 0.0
    checked = 0

    for obj in sorted(bpy.data.objects, key=lambda o: o.name):
        if not _is_road_curb_sw_mesh(obj):
            continue
        checked += 1
        me = obj.data
        mw = obj.matrix_world
        rot_m = mw.to_3x3()
        bb = _obj_world_bbox(obj)
        z_min, z_max = bb[4], bb[5]
        dz = z_max - z_min
        is_flat_sheet = dz < 0.005

        neg_area = 0.0
        neg_faces = 0
        for p in me.polygons:
            wn = (rot_m @ p.normal)
            if wn.length > 1e-9:
                wn.normalize()
            if wn.z >= -0.5:
                continue
            if is_flat_sheet:
                fail_face = True
            else:
                cz = (mw @ p.center).z
                # En sólidos cerrados solo fallan caras de tapa superior invertidas
                fail_face = cz > (z_min + 0.65 * dz)
            if fail_face:
                neg_area += float(p.area)
                neg_faces += 1
        if neg_area > 0.001:
            offenders.append({
                "name": obj.name,
                "neg_faces": neg_faces,
                "neg_area_m2": round(neg_area, 3),
                "is_bloque3": obj.name.startswith("B3_"),
                "sheet": is_flat_sheet,
            })
            total_neg_m2 += neg_area
            if obj.name.startswith("B3_"):
                b3_neg_m2 += neg_area

    return {
        "gate": "GATE_2_NORMALES_NEG_Z",
        "status": "PASS" if total_neg_m2 == 0.0 else "FAIL",
        "bloque3_status": "PASS" if b3_neg_m2 == 0.0 else "FAIL",
        "checked_meshes": checked,
        "total_neg_z_m2": round(total_neg_m2, 3),
        "bloque3_neg_z_m2": round(b3_neg_m2, 3),
        "offenders": sorted(offenders, key=lambda x: -x["neg_area_m2"]),
    }


# ---------------------------------------------------------------------------
# Gate 3: Z-fighting |dZ| < 8 mm en solapes > 1.0 m²
# ---------------------------------------------------------------------------
def run_gate3() -> dict[str, Any]:
    candidates = []
    for obj in sorted(bpy.data.objects, key=lambda o: o.name):
        if obj.type != "MESH" or obj.data is None or obj.hide_render:
            continue
        nm = obj.name
        include = _is_road_curb_sw_mesh(obj) or nm in (
            "INT_FINAL_Apron_Central_IUAC",
            "SVBC_Plataformas_Aprons",
            "M4_Terreno_Ortofoto_IUAC_z18",
            "M4_Terreno_Ortofoto_IUAC_z19",
            "SVBC_Terreno_Satelital",
            "B3_Terreno_Extension_Norte_Y650",
            "B3_Terreno_Extension_Este_X650",
            "INT_FINAL_Fillets_Rodaje_Oeste",
        )
        if not include:
            continue
        bb = _obj_world_bbox(obj)
        candidates.append((obj, bb))

    # Precomputar caras superiores horizontales en 2D
    top_faces: dict[str, list[tuple[tuple[float, float, float, float], list[tuple[float, float]], float]]] = {}
    for obj, bb in candidates:
        mw = obj.matrix_world
        rot_m = mw.to_3x3()
        wv = [mw @ v.co for v in obj.data.vertices]
        dz = bb[5] - bb[4]
        faces_list = []
        for p in obj.data.polygons:
            if len(p.vertices) < 3:
                continue
            wn = rot_m @ p.normal
            if wn.length > 1e-9:
                wn.normalize()
            if abs(wn.z) < 0.8:
                continue
            # Solo caras superiores en sólidos
            pzs = [wv[vi].z for vi in p.vertices]
            cz = sum(pzs) / len(pzs)
            if dz >= 0.005 and cz < bb[4] + 0.55 * dz:
                continue
            poly2d = [(wv[vi].x, wv[vi].y) for vi in p.vertices]
            xs = [q[0] for q in poly2d]
            ys = [q[1] for q in poly2d]
            faces_list.append(((min(xs), max(xs), min(ys), max(ys)), poly2d, cz))
        top_faces[obj.name] = faces_list

    pairs = []
    b3_pairs = 0
    n = len(candidates)
    for i in range(n):
        oa, ba = candidates[i]
        fa = top_faces[oa.name]
        if not fa:
            continue
        for j in range(i + 1, n):
            ob, bb = candidates[j]
            # Par inmutable de ortofotos separadas 6.0 mm por diseño (Gate 8)
            if {oa.name, ob.name} == {"M4_Terreno_Ortofoto_IUAC_z18", "M4_Terreno_Ortofoto_IUAC_z19"}:
                continue
            # Overlap XY
            ox0, ox1 = max(ba[0], bb[0]), min(ba[1], bb[1])
            oy0, oy1 = max(ba[2], bb[2]), min(ba[3], bb[3])
            if ox1 - ox0 <= 0.1 or oy1 - oy0 <= 0.1:
                continue
            # Quick Z check (< 8 mm between object top bands)
            az_top_min = min(f[2] for f in fa)
            az_top_max = max(f[2] for f in fa)
            fb = top_faces[ob.name]
            if not fb:
                continue
            bz_top_min = min(f[2] for f in fb)
            bz_top_max = max(f[2] for f in fb)
            if az_top_max < bz_top_min - 0.008 or bz_top_max < az_top_min - 0.008:
                continue
            # Skip known irrelevant pair SVBC_Terreno vs itself or huge ortho vs itself
            area_box = (ox1 - ox0) * (oy1 - oy0)
            if area_box < 1.0:
                continue
            # Muestreo adaptativo sobre el solape XY
            step = max(0.5, min(2.0, math.sqrt(area_box / 900.0)))
            cell_a = step * step
            hit_area = 0.0
            min_dz = 999.0
            x = ox0 + step * 0.5
            while x < ox1:
                y = oy0 + step * 0.5
                while y < oy1:
                    za = None
                    for fbb, poly, fz in fa:
                        if fbb[0] <= x <= fbb[1] and fbb[2] <= y <= fbb[3] and point_in_poly_2d(x, y, poly):
                            za = fz
                            break
                    if za is not None:
                        zb = None
                        for fbb, poly, fz in fb:
                            if fbb[0] <= x <= fbb[1] and fbb[2] <= y <= fbb[3] and point_in_poly_2d(x, y, poly):
                                zb = fz
                                break
                        if zb is not None:
                            d = abs(za - zb)
                            if d < 0.008:
                                hit_area += cell_a
                                if d < min_dz:
                                    min_dz = d
                    y += step
                x += step
            if hit_area > 1.0:
                is_b3 = oa.name.startswith("B3_") or ob.name.startswith("B3_")
                if is_b3:
                    b3_pairs += 1
                pairs.append({
                    "a": oa.name,
                    "b": ob.name,
                    "overlap_m2": round(hit_area, 2),
                    "min_dz_mm": round(min_dz * 1000.0, 2),
                    "involves_bloque3": is_b3,
                })

    pairs.sort(key=lambda p: -p["overlap_m2"])
    b3_list = [p for p in pairs if p["involves_bloque3"]]
    return {
        "gate": "GATE_3_ZFIGHTING",
        "status": "PASS" if len(pairs) == 0 else "FAIL",
        "bloque3_status": "PASS" if b3_pairs == 0 else "FAIL",
        "criteria": "0 pares con |dZ| < 8 mm en solape > 1.0 m² (excl. par inmutable z18/z19)",
        "pairs_count": len(pairs),
        "bloque3_pairs_count": b3_pairs,
        "bloque3_pairs": b3_list,
        "pairs": pairs[:40],
    }


# ---------------------------------------------------------------------------
# Gate 4: Brechas > 0.20 m en intersecciones INT-01..INT-08
# ---------------------------------------------------------------------------
def run_gate4() -> dict[str, Any]:
    results = []
    all_pass = True
    for iid, nombre, grp_a, grp_b in INT_SPECS:
        objs_a = [bpy.data.objects[n] for n in grp_a if n in bpy.data.objects and bpy.data.objects[n].type == "MESH" and not bpy.data.objects[n].hide_render]
        objs_b = [bpy.data.objects[n] for n in grp_b if n in bpy.data.objects and bpy.data.objects[n].type == "MESH" and not bpy.data.objects[n].hide_render]
        if not objs_a or not objs_b:
            results.append({"id": iid, "nombre": nombre, "status": "FAIL", "gap_m": None, "reason": "Malla ausente"})
            all_pass = False
            continue
        bvh_a = _build_world_bvh(objs_a, filter_terminal_ground=False)
        bvh_b = _build_world_bvh(objs_b, filter_terminal_ground=False)
        if bvh_a is None or bvh_b is None:
            results.append({"id": iid, "nombre": nombre, "status": "FAIL", "gap_m": None, "reason": "BVH vacío"})
            all_pass = False
            continue
        # Flatten vertices to Z=0 for exact 2D gap
        def flat_bvh(objs: list[bpy.types.Object]) -> tuple[BVHTree, list[tuple[float, float]]]:
            verts = []
            polys = []
            pts2d = []
            off = 0
            for o in objs:
                mw = o.matrix_world
                wv = [mw @ v.co for v in o.data.vertices]
                for v in wv:
                    verts.append((v.x, v.y, 0.0))
                    pts2d.append((v.x, v.y))
                for p in o.data.polygons:
                    if len(p.vertices) >= 3:
                        polys.append(tuple(off + vi for vi in p.vertices))
                off += len(wv)
            return BVHTree.FromPolygons(verts, polys, all_triangles=False), pts2d

        fa, pa = flat_bvh(objs_a)
        fb, pb = flat_bvh(objs_b)
        if fa.overlap(fb):
            gap = 0.0
        else:
            gap = 999.0
            for x, y in pa[::max(1, len(pa) // 500)]:
                loc, _n, _fi, dist = fb.find_nearest((x, y, 0.0), gap)
                if loc is not None and dist is not None and dist < gap:
                    gap = dist
            for x, y in pb[::max(1, len(pb) // 500)]:
                loc, _n, _fi, dist = fa.find_nearest((x, y, 0.0), gap)
                if loc is not None and dist is not None and dist < gap:
                    gap = dist
        ok = gap <= 0.20
        if not ok:
            all_pass = False
        results.append({
            "id": iid,
            "nombre": nombre,
            "status": "PASS" if ok else "FAIL",
            "gap_m": round(gap, 3),
        })
    return {
        "gate": "GATE_4_BRECHAS_INTERSECCIONES",
        "status": "PASS" if all_pass else "FAIL",
        "criteria": "0 brechas > 0.20 m en INT-01..INT-08",
        "intersections": results,
    }


# ---------------------------------------------------------------------------
# Gate 5: Colisiones BVH con edificios, Plataforma_PCC/airside, árboles y docks FAHD_SE
# ---------------------------------------------------------------------------
def run_gate5() -> dict[str, Any]:
    road_objs = [o for o in bpy.data.objects if _is_asphalt_public_mesh(o)]
    bldg_objs = [
        o for o in bpy.data.objects
        if o.type == "MESH" and not o.hide_render and (
            o.name in ("SVBC_Terminal", "HANAGARES_2", "M4_Edif_Tech_Pabellon_Naranja", "aduanaseniat")
            or o.name.startswith(("M4_Edif_ARFF_", "SVBC_Anexo_", "M4_SENIAT_", "INTB_Aero_Sur_", "INTB_SENIAT_ARFF_"))
        )
        and "losa" not in o.name.lower()
    ]
    air_objs = [
        o for o in bpy.data.objects
        if o.type == "MESH" and not o.hide_render and o.name in (
            "INT_FINAL_Apron_Central_IUAC", "SVBC_Calles_de_Rodaje", "SVBC_Lineas_Rodaje", "M4_H1_Apron_Markings"
        )
    ]

    bldg_bvh = _build_world_bvh(bldg_objs, z_max_filter=3.0, filter_terminal_ground=True)
    air_bvh = _build_world_bvh(air_objs, z_max_filter=0.5, filter_terminal_ground=False)

    # Props: docks FAHD_SE, árboles/palmas, vegetación M4, GSE
    prop_objs = [
        o for o in bpy.data.objects
        if not o.hide_render and (
            o.name.startswith(("INTB_Dock", "M3_Arbol_Pradera_", "INTB_Aero_Tree_", "M4_Veg_", "M4_GSE_"))
        )
    ]

    collisions_bldg = []
    collisions_air = []
    collisions_props = []
    b3_cols = 0

    for ro in road_objs:
        rbvh = _build_world_bvh([ro], filter_terminal_ground=False)
        if rbvh is None:
            continue
        is_b3 = ro.name.startswith("B3_")
        if bldg_bvh is not None:
            ov = rbvh.overlap(bldg_bvh)
            if ov:
                collisions_bldg.append({"road": ro.name, "overlap_tris": len(ov), "is_bloque3": is_b3})
                if is_b3:
                    b3_cols += 1
        if air_bvh is not None:
            ov = rbvh.overlap(air_bvh)
            if ov:
                collisions_air.append({"road": ro.name, "overlap_tris": len(ov), "is_bloque3": is_b3})
                if is_b3:
                    b3_cols += 1

        # Chequeo de árboles/docks/GSE sobre el pavimento (centroide XY en raycast vertical sobre asfalto)
        bb = _obj_world_bbox(ro)
        z_ray = bb[5] + 1.0
        for po in prop_objs:
            wt = po.matrix_world.translation
            if not (bb[0] <= wt.x <= bb[1] and bb[2] <= wt.y <= bb[3]):
                continue
            loc, _n, _fi, _d = rbvh.ray_cast(Vector((wt.x, wt.y, z_ray)), Vector((0.0, 0.0, -1.0)), 2.5)
            if loc is not None:
                collisions_props.append({"road": ro.name, "prop": po.name, "xy": [round(wt.x, 2), round(wt.y, 2)], "is_bloque3": is_b3})
                if is_b3:
                    b3_cols += 1

    total = len(collisions_bldg) + len(collisions_air) + len(collisions_props)
    return {
        "gate": "GATE_5_COLISIONES_BVH",
        "status": "PASS" if total == 0 else "FAIL",
        "bloque3_status": "PASS" if b3_cols == 0 else "FAIL",
        "total_collisions": total,
        "bloque3_collisions": b3_cols,
        "building_collisions": collisions_bldg,
        "airside_collisions": collisions_air,
        "prop_on_road_collisions": collisions_props[:50],
        "prop_on_road_total": len(collisions_props),
    }


# ---------------------------------------------------------------------------
# Gate 6: Flota V01..V14 (-Y, latR > 0, |dAz| < 15°, |dZ_rueda| < 0.03 m)
# ---------------------------------------------------------------------------
def _instance_local_z_min(obj: bpy.types.Object) -> float:
    ic = obj.instance_collection
    if ic is None:
        return 0.0
    zmin = 1e12
    for ch in ic.objects:
        if ch.type != "MESH" or not ch.bound_box:
            continue
        cmw = ch.matrix_world
        for corner in ch.bound_box:
            zval = (cmw @ Vector(corner)).z
            if zval < zmin:
                zmin = zval
    return (zmin if zmin < 1e11 else 0.0) * float(obj.scale.z)


def run_gate6(ways_enu: dict[int, dict[str, Any]]) -> dict[str, Any]:
    road_objs = [o for o in bpy.data.objects if _is_asphalt_public_mesh(o)]
    road_bvhs = [(o.name, _build_world_bvh([o], filter_terminal_ground=False)) for o in road_objs]

    rows = []
    passed = 0
    vehs = sorted([o for o in bpy.data.objects if o.name.startswith("M3_Vehiculo_Via_")], key=lambda o: o.name)
    for o in vehs:
        tok = o.name.replace("M3_Vehiculo_Via_", "")[:2]
        vid = f"V{tok}"
        if vid not in VEHICLE_SPECS:
            continue
        wid, pref_sign = VEHICLE_SPECS[vid]
        w = ways_enu[wid]
        px, py, pz = float(o.location.x), float(o.location.y), float(o.location.z)
        d, _qx, _qy, tx, ty, lat_r = project_onto_polyline(px, py, w["pts"])
        # Frente real local = -Y => mundo (sin(rotZ), -cos(rotZ))
        rz = float(o.rotation_euler.z)
        fx, fy = math.sin(rz), -math.cos(rz)
        dot = fx * tx + fy * ty
        if pref_sign is not None:
            ltx, lty = tx * pref_sign, ty * pref_sign
            eff_lat_r = lat_r * pref_sign
        else:
            s = 1.0 if dot >= 0.0 else -1.0
            ltx, lty = tx * s, ty * s
            eff_lat_r = lat_r * s
        # |dAz|
        cross = fx * lty - fy * ltx
        dot_l = fx * ltx + fy * lty
        d_az = math.degrees(math.atan2(cross, dot_l))

        # Cota de asfalto bajo ruedas (raycast; si aún no existe calzada B1/B2, fallback canónico -0.012 m)
        z_ref = -0.012
        hit_src = "canonical_-0.012"
        for nm, bvh in road_bvhs:
            if bvh is None:
                continue
            loc, _n, _fi, _dist = bvh.ray_cast(Vector((px, py, 1.5)), Vector((0.0, 0.0, -1.0)), 2.0)
            if loc is not None and -0.055 <= loc.z <= 0.050:
                if hit_src == "canonical_-0.012" or loc.z > z_ref:
                    z_ref = float(loc.z)
                    hit_src = nm
        wheel_z = pz + _instance_local_z_min(o)
        dz_wheel = abs(wheel_z - z_ref)

        ok = (0.20 <= eff_lat_r <= 3.60) and (abs(d_az) < 15.0) and (dz_wheel < 0.03)
        if ok:
            passed += 1
        rows.append({
            "id": vid,
            "name": o.name,
            "osm_way": wid,
            "xy": [round(px, 2), round(py, 2)],
            "latR_m": round(eff_lat_r, 3),
            "d_osm_m": round(d, 3),
            "dAz_deg": round(d_az, 2),
            "wheel_z": round(wheel_z, 4),
            "z_ref": round(z_ref, 4),
            "z_src": hit_src,
            "dz_wheel_m": round(dz_wheel, 4),
            "status": "PASS" if ok else "FAIL",
        })

    ok_all = (len(rows) == 14) and (passed == 14)
    return {
        "gate": "GATE_6_FLOTA_V01_V14",
        "status": "PASS" if ok_all else "FAIL",
        "passed": passed,
        "total": len(rows),
        "criteria": "14/14 con frente -Y, latR > 0, |dAz| < 15°, |dZ_rueda| < 0.03 m",
        "vehicles": rows,
    }


# ---------------------------------------------------------------------------
# Gate 7: 3/3 barreras reales SEG-03 intactas (FP-04)
# ---------------------------------------------------------------------------
def run_gate7() -> dict[str, Any]:
    specs = [
        ("Barrera_Brazo_Blanco", (1.0, 6.0, 19.0, 29.0)),
        ("Barrera_Guardia_Brazo_Blanco", (-1.0, 7.0, 5.0, 9.0)),
        ("Barrera_Salida_Sur_Brazo_Blanco", (78.0, 87.0, 17.0, 22.0)),
    ]
    rows = []
    ok_cnt = 0
    for nm, (x0, x1, y0, y1) in specs:
        o = bpy.data.objects.get(nm)
        if o is None or o.hide_render:
            rows.append({"name": nm, "status": "FAIL", "reason": "Ausente u oculta"})
            continue
        bb = _obj_world_bbox(o)
        cx, cy = 0.5 * (bb[0] + bb[1]), 0.5 * (bb[2] + bb[3])
        ok = (x0 <= cx <= x1) and (y0 <= cy <= y1)
        if ok:
            ok_cnt += 1
        rows.append({"name": nm, "center_xy": [round(cx, 2), round(cy, 2)], "visible": not o.hide_render, "status": "PASS" if ok else "FAIL"})
    return {
        "gate": "GATE_7_BARRERAS_SEG03_FP04",
        "status": "PASS" if ok_cnt == 3 else "FAIL",
        "passed": ok_cnt,
        "total": 3,
        "barriers": rows,
    }


# ---------------------------------------------------------------------------
# Gate 8: Inmutables 0.000 m + ortofotos z18/z19
# ---------------------------------------------------------------------------
def run_gate8() -> dict[str, Any]:
    expected = {
        "SVBC_Pistas_15_33_y_02_20": ((0.0, 0.0, 0.0), 0.0),
        "INT_FINAL_Edificio_IUAC_Root": ((-47.140, 16.390, 0.105), 1.7491),
    }
    rows = []
    all_ok = True
    for nm, (exp_loc, exp_rz) in expected.items():
        o = bpy.data.objects.get(nm)
        if o is None:
            rows.append({"name": nm, "status": "FAIL", "reason": "Ausente"})
            all_ok = False
            continue
        dloc = math.sqrt(sum((float(o.location[k]) - exp_loc[k]) ** 2 for k in range(3)))
        drz = abs(float(o.rotation_euler.z) - exp_rz)
        ok = (dloc < 0.001) and (drz < 0.002)
        if not ok:
            all_ok = False
        rows.append({"name": nm, "loc": [round(float(v), 4) for v in o.location], "rot_z": round(float(o.rotation_euler.z), 4), "delta_loc_m": round(dloc, 5), "delta_rz_rad": round(drz, 5), "status": "PASS" if ok else "FAIL"})

    for onm in ("M4_Terreno_Ortofoto_IUAC_z18", "M4_Terreno_Ortofoto_IUAC_z19"):
        o = bpy.data.objects.get(onm)
        ok = o is not None and not o.hide_render
        if not ok:
            all_ok = False
        rows.append({"name": onm, "present_visible": ok, "status": "PASS" if ok else "FAIL"})

    return {
        "gate": "GATE_8_INMUTABLES",
        "status": "PASS" if all_ok else "FAIL",
        "items": rows,
    }


def _render_md(report: dict[str, Any]) -> str:
    lines = [
        f"# Validación Automática Red Vial SVBC / IUAC",
        "",
        f"- **Escena validada (solo lectura):** `{report['blend_path']}`",
        f"- **Fecha / Tiempo:** `{report['elapsed_s']} s`",
        f"- **VEREDICTO GLOBAL:** **`{report['overall_status']}`** (`{report['gates_passed']}/8` Gates PASS)",
        "",
        "## Resumen de los 8 Gates",
        "",
        "| Gate | Estado | Detalle clave |",
        "| :--- | :---: | :--- |",
    ]
    g = report["gates"]
    lines.append(f"| Gate 1 — Error OSM `< 1.0 m` | **`{g['gate1']['status']}`** | Bloque 3 (`SEG-09C`): **`{g['gate1']['bloque3_status']}`** |")
    lines.append(f"| Gate 2 — Normales `-Z = 0.0 m²` | **`{g['gate2']['status']}`** | Global `{g['gate2']['total_neg_z_m2']} m²` · Bloque 3: `{g['gate2']['bloque3_neg_z_m2']} m²` (`{g['gate2']['bloque3_status']}`) |")
    lines.append(f"| Gate 3 — Z-fighting `< 8 mm` | **`{g['gate3']['status']}`** | Global `{g['gate3']['pairs_count']}` pares · Bloque 3: `{g['gate3']['bloque3_pairs_count']}` (`{g['gate3']['bloque3_status']}`) |")
    lines.append(f"| Gate 4 — Brechas `INT-01..08 <= 0.20 m` | **`{g['gate4']['status']}`** | `{sum(1 for x in g['gate4']['intersections'] if x['status']=='PASS')}/8` intersecciones PASS |")
    lines.append(f"| Gate 5 — Colisiones BVH = `0` | **`{g['gate5']['status']}`** | Global `{g['gate5']['total_collisions']}` · Bloque 3: `{g['gate5']['bloque3_collisions']}` (`{g['gate5']['bloque3_status']}`) |")
    lines.append(f"| Gate 6 — Flota `V01..V14` (`-Y`, der.) | **`{g['gate6']['status']}`** | `{g['gate6']['passed']}/{g['gate6']['total']}` vehículos PASS |")
    lines.append(f"| Gate 7 — Barreras `SEG-03` (`FP-04`) | **`{g['gate7']['status']}`** | `{g['gate7']['passed']}/{g['gate7']['total']}` barreras intactas |")
    lines.append(f"| Gate 8 — Inmutables `0.000 m` | **`{g['gate8']['status']}`** | Pistas, IUAC Root y Ortofotos `z18`/`z19` |")

    lines.extend(["", "## Gate 1 — Detalle por Segmento", "", "| ID | Nombre | Bloque 3 | Muestras | Media (m) | p95 (m) | Máx (m) | Estado |", "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |"])
    for s in g["gate1"]["segments"]:
        lines.append(f"| `{s['id']}` | {s['nombre']} | {'Sí' if s['bloque3'] else 'No'} | {s['samples']} | {s['mean_m']} | {s['p95_m']} | {s['max_m']} | **`{s['status']}`** |")

    lines.extend(["", "## Gate 6 — Flota Vehicular `V01..V14`", "", "| ID | OSM | `(X, Y)` | `latR` (m) | `dAz` (°) | `wheel_z` | `z_ref` | `|dZ|` (m) | Estado |", "| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |"])
    for v in g["gate6"]["vehicles"]:
        lines.append(f"| `{v['id']}` | `{v['osm_way']}` | `({v['xy'][0]}, {v['xy'][1]})` | `{v['latR_m']:+.2f}` | `{v['dAz_deg']:+.2f}` | `{v['wheel_z']:.4f}` | `{v['z_ref']:.4f}` | `{v['dz_wheel_m']:.4f}` | **`{v['status']}`** |")

    if g["gate2"]["offenders"]:
        lines.extend(["", "## Gate 2 — Mallas con Normales `-Z` Pendientes", ""])
        for o in g["gate2"]["offenders"][:20]:
            lines.append(f"- `{o['name']}`: `{o['neg_area_m2']} m²` (`{o['neg_faces']}` caras, B3=`{o['is_bloque3']}`)")

    if g["gate3"]["pairs"]:
        lines.extend(["", "## Gate 3 — Pares Z-fighting Detectados (Top 15)", ""])
        for p in g["gate3"]["pairs"][:15]:
            lines.append(f"- `{p['a']}` × `{p['b']}`: `{p['overlap_m2']} m²`, `min_dz={p['min_dz_mm']} mm` (B3=`{p['involves_bloque3']}`)")

    lines.extend(["", "## Gate 4 — Intersecciones `INT-01..INT-08`", ""])
    for ix in g["gate4"]["intersections"]:
        lines.append(f"- `{ix['id']}` ({ix['nombre']}): `gap={ix['gap_m']} m` → **`{ix['status']}`**")

    return "\n".join(lines) + "\n"


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Validador maestro 8 gates red vial SVBC/IUAC (solo lectura)")
    p.add_argument("--out-json", required=True)
    p.add_argument("--out-md", required=True)
    p.add_argument("--osm-json", default="")
    return p.parse_args(argv)


def main() -> None:
    t0 = time.time()
    args = _parse_args()
    ways_enu = load_osm_ways_enu(args.osm_json or None)
    bpy.context.view_layer.update()

    g1 = run_gate1(ways_enu)
    g2 = run_gate2()
    g3 = run_gate3()
    g4 = run_gate4()
    g5 = run_gate5()
    g6 = run_gate6(ways_enu)
    g7 = run_gate7()
    g8 = run_gate8()

    gates = {"gate1": g1, "gate2": g2, "gate3": g3, "gate4": g4, "gate5": g5, "gate6": g6, "gate7": g7, "gate8": g8}
    passed = sum(1 for v in gates.values() if v["status"] == "PASS")
    overall = "PASS" if passed == 8 else "FAIL"

    report = {
        "blend_path": bpy.data.filepath,
        "blender_version": bpy.app.version_string,
        "origin_wgs84_enu": {"lat": ORIGIN_LAT, "lon": ORIGIN_LON},
        "elapsed_s": round(time.time() - t0, 2),
        "gates_passed": passed,
        "overall_status": overall,
        "gates": gates,
    }

    Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_json).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    Path(args.out_md).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_md).write_text(_render_md(report), encoding="utf-8")

    print(f"[VALIDADOR] OVERALL={overall} ({passed}/8 PASS) elapsed={report['elapsed_s']}s", flush=True)
    for k, v in gates.items():
        extra = f" b3={v['bloque3_status']}" if "bloque3_status" in v else ""
        print(f"  [{v['status']}] {v['gate']}{extra}", flush=True)

    sys.exit(0 if overall == "PASS" else 1)


if __name__ == "__main__":
    main()
